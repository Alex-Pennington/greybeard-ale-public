// SPDX-License-Identifier: GPL-3.0-or-later
// Long-interleaver WID 0, 1 and 10 BER fixture, adapted from Sindri's wid0_bench.cpp.
// The transmitter and receiver share the waveform tables. Keep independent
// interoperability testing alongside this synthetic performance fixture.
#include "channel/appe_channel.h"
#include "m110d/appd_rx.h"
#include "io/wav_file.h"

#include <cstdlib>
#include <cstring>
#include <stdexcept>
#include <limits>
#include <fstream>
#include <string>

using namespace m110d;

namespace {

constexpr int kSampleRate = 9600;
constexpr int kLongInterleaver = 3;
constexpr int kPreambleFrames = 20;

void append_field(std::vector<cplx>& chips, const int* pn, int value, int n) {
    std::vector<int> dibits(n);
    for (int i = 0; i < n; ++i) dibits[i] = (value >> (2 * (n - 1 - i))) & 3;
    const auto section = walsh_section(pn, dibits.data(), n, true);
    for (int chip : section) chips.push_back(psk8(chip));
}

int preamble_count(int count) {
    for (int b = count; b < 256; b += 32) {
        int decoded = -1;
        if (count_from_bits(b, decoded) && decoded == count) return b;
    }
    std::abort();
}

int wid_field(int wid, int interleaver) {
    for (int b = 0; b < 1024; ++b) {
        const auto w = wid_from_bits(b);
        if (w.waveform == wid && w.interleaver == interleaver && w.constraint == 7 && w.checksum_ok) return b;
    }
    std::abort();
}

std::vector<m110a::sample_t> burst(const std::string& payload, int wid) {
    constexpr int sps = kSampleRate / 2400;
    std::vector<cplx> chips;
    for (int count = kPreambleFrames - 1; count >= 0; --count) {
        const auto fixed = walsh_section(kFixedPN, kFixedNine, 9, true);
        for (int chip : fixed) chips.push_back(psk8(chip));
        append_field(chips, kCountPN, preamble_count(count), kCountSyms);
        append_field(chips, kWidPN, wid_field(wid, kLongInterleaver), kWidSyms);
    }
    std::vector<int> bits;
    for (unsigned char byte : payload)
        for (int i = 7; i >= 0; --i) bits.push_back((byte >> i) & 1);
    for (int i = 31; i >= 0; --i) bits.push_back((kEOM >> i) & 1);
    const auto& p = *interleaver_params(wid, kLongInterleaver);
    while (bits.size() % p.input_bits) bits.push_back(0);
    const auto code = ConvCode::make(false);
    const auto& wp = *waveform_params(wid);
    const auto probe = mini_probe(wp.K, false);
    const auto boundary = mini_probe(wp.K, true);
    if (wp.bits_per_sym != 0) chips.insert(chips.end(), probe.begin(), probe.end());
    const int puncture_period = (int)std::strlen(wp.punct_t1);
    for (size_t block = 0; block < bits.size(); block += p.input_bits) {
        auto bit = [&](int i) { return bits[block + (i + p.input_bits) % p.input_bits]; };
        std::vector<int> symbols(p.bits);
        int coded_bits = 0;
        auto write_bit = [&](int b) {
            if (coded_bits >= p.bits) throw std::logic_error("interleaver bit count exceeded");
            symbols[((long)coded_bits++ * p.increment) % p.bits] = b;
        };
        for (int j = 0; j < p.input_bits; ++j) {
            int history = 0;
            for (int delay = 1; delay <= 6; ++delay)
                history |= bit(j + 6 - delay) << (delay - 1);
            const int pair = code.out(history, bit(j + 6));
            for (int rep = 0; rep < wp.repeats; ++rep) {
                const int column = (j * wp.repeats + rep) % puncture_period;
                if (wp.punct_t1[column] == '1') write_bit(pair & 1);
                if (wp.punct_t2[column] == '1') write_bit((pair >> 1) & 1);
            }
        }
        if (coded_bits != p.bits) throw std::logic_error("interleaver bit count mismatch");
        if (wid == 0) {
            for (int j = 0; j < p.bits / 2; ++j) {
                const int dibit = 2 * symbols[2 * j] + symbols[2 * j + 1];
                for (int c = 0; c < kWalshLen; ++c) {
                    const int pn = walsh_scrambler()[(j * kWalshLen + c) % kWalshScrLen];
                    chips.push_back(psk8((pn + walsh_chip(dibit, j == p.bits / 2 - 1, c)) % 8));
                }
            }
        } else {
            for (int frame = 0; frame < p.frames; ++frame) {
                DataScrambler scr;
                for (int i = 0; i < wp.U; ++i) {
                    if (wp.bits_per_sym == 1) {
                        chips.push_back(psk8(scr.value3() + 4 * symbols[frame * wp.U + i]));
                        scr.shift(3);
                    } else {
                        int value = 0;
                        const int first_bit = (frame * wp.U + i) * wp.bits_per_sym;
                        for (int b = 0; b < wp.bits_per_sym; ++b)
                            value = (value << 1) | symbols[first_bit + b];
                        chips.push_back(data_point(wp.bits_per_sym, value, scr.reg & ((1u << wp.bits_per_sym) - 1)));
                        scr.shift(wp.bits_per_sym);
                    }
                }
                const auto& after = frame + 1 == p.frames ? boundary : probe;
                chips.insert(chips.end(), after.begin(), after.end());
            }
        }
    }
    const auto taps = srrc_taps(sps, 8, kRolloff);
    constexpr size_t lead = kSampleRate / 5;
    std::vector<cplx> bb(2 * lead + chips.size() * sps);
    for (size_t i = 0; i < chips.size(); ++i) {
        const size_t start = lead + i * sps - taps.size() / 2;
        const cplx point = chips[i];
        for (size_t j = 0; j < taps.size(); ++j) bb[start + j] += point * taps[j];
    }
    std::vector<m110a::sample_t> audio(bb.size());
    double peak = 0;
    for (size_t i = 0; i < bb.size(); ++i) {
        const double phase = 2.0 * M_PI * kCarrierHz * (i % kSampleRate) / kSampleRate;
        audio[i] = (bb[i] * std::polar(1.0, phase)).real();
        peak = std::max(peak, std::abs(double(audio[i])));
    }
    for (auto& value : audio) value *= 0.9 / peak;
    return audio;
}

}  // namespace

int main(int argc, char** argv) {
    if (argc != 5 && (argc != 7 || std::string(argv[5]) != "--wid")) {
        std::fprintf(stderr, "usage: wid0_ber_fixture PAYLOAD_BYTES SEED CLEAN_WAV REFERENCE_RAW [--wid 0|1|10]\n");
        return 2;
    }
    try {
        const std::size_t bytes = std::stoull(argv[1]);
        const auto seed = std::stoull(argv[2]);
        const std::string mode = argc == 7 ? argv[6] : "0";
        if (mode != "0" && mode != "1" && mode != "10") {
            std::fprintf(stderr, "fixture supports WID 0, 1 and 10\n");
            return 2;
        }
        const int wid = std::stoi(mode);
        const auto& interleaver = *interleaver_params(wid, kLongInterleaver);
        constexpr int chips_per_frame = (9 + kCountSyms + kWidSyms) * kWalshLen;
        constexpr int sps = kSampleRate / 2400;
        constexpr auto overhead_samples = 2 * (kSampleRate / 5) + kPreambleFrames * chips_per_frame * sps;
        constexpr auto max_samples = (std::numeric_limits<uint32_t>::max() - sizeof(m110a::WavHeader)) / 2;
        const auto& waveform = *waveform_params(wid);
        const auto block_chips = wid == 0 ? interleaver.bits / 2 * kWalshLen :
                                            interleaver.frames * (waveform.U + waveform.K);
        const auto first_probe_samples = wid == 0 ? 0 : waveform.K * sps;
        const auto max_blocks = (max_samples - overhead_samples - first_probe_samples) / (block_chips * sps);
        const auto max_bytes = (max_blocks * interleaver.input_bits - 32) / 8;
        if (bytes == 0 || bytes > max_bytes) {
            std::fprintf(stderr, "payload length is outside the PCM WAV limit\n");
            return 2;
        }
        appe::Rng rng(seed, 13);
        std::string payload(bytes, '\0');
        for (char& byte : payload) byte = static_cast<char>(rng.uniform() * 256);
        const auto audio = burst(payload, wid);
        if (!m110a::write_wav_file(argv[3], audio, kSampleRate)) return 1;
        std::ofstream reference(argv[4], std::ios::binary);
        reference.write(payload.data(), payload.size());
        reference.close();
        return reference ? 0 : 1;
    } catch (const std::exception& error) {
        std::fprintf(stderr, "%s\n", error.what());
        return 2;
    }
}
