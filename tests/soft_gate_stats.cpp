// SPDX-License-Identifier: GPL-3.0-or-later
//
// Soft-decision Golay statistics, for designing the soft quality gate.
//
//   soft_gate_stats [--step N] [--chase P] WAV [TRUTH]
//
// Runs the receiver's candidate generation without its grid logic: the nine
// frequency-shifted branches (ale_receiver.h), the demodulator's Goertzel tone
// powers and hard symbols (ale2g_modem.cpp), and ALEDecoder::decode with soft
// combining on and the gate open, at every word-end position that is a multiple of
// --step (default 16, the acquisition step), plus every multiple of 4 within one
// symbol of a true word end. TRUTH is make_ale_wav --truth output.
//
// One line per candidate that decodes to acceptable characters:
//   label offset_hz end_sample word votes hard_ok hard_fec dA rA tA fA dB rB tB fB mt mf as cap
// label T = the word sent there (end within one symbol), N = another word within one
// symbol of a true word end, F = anywhere else. d = soft distance of the chosen
// codeword, r = runner-up's, t = total |likelihood|, f = hard bits changed, per half;
// mt, mf, as: whole-word features, see below; cap = SoftQuality::capture, the term
// the gate uses.

#include "freq_shift.h"
#include "Codec/ale_decoder.h"
#include "Codec/ale_encoder.h"
#include "FSK/ale_waveform.h"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <map>
#include <vector>

using namespace ale;

namespace {

constexpr uint32_t SPS = SAMPLES_PER_SYMBOL;            // 64
constexpr uint32_t WORD = SYMBOLS_PER_WORD * SPS;       // 3136

// Same arithmetic as Demodulator::goertzel_power.
float goertzel(const int16_t* block, float freq_hz) {
    const float w = 2.0f * static_cast<float>(M_PI) * freq_hz / 8000.0f;
    const float coeff = 2.0f * std::cos(w);
    float q1 = 0.0f, q2 = 0.0f;
    for (uint32_t n = 0; n < SPS; ++n) {
        const float q0 = coeff * q1 - q2 + static_cast<float>(block[n]);
        q2 = q1; q1 = q0;
    }
    return q1 * q1 + q2 * q2 - coeff * q1 * q2;
}

bool read_wav(const char* path, std::vector<int16_t>& pcm) {
    FILE* f = std::fopen(path, "rb");
    if (!f) return false;
    unsigned char h[12];
    if (std::fread(h, 1, 12, f) != 12) return false;
    for (;;) {
        unsigned char c[8];
        if (std::fread(c, 1, 8, f) != 8) return false;
        uint32_t len = c[4] | c[5] << 8 | c[6] << 16 | (uint32_t)c[7] << 24;
        if (!std::memcmp(c, "data", 4)) {
            pcm.resize(len / 2);
            size_t got = std::fread(pcm.data(), 2, pcm.size(), f);
            pcm.resize(got);
            std::fclose(f);
            return true;
        }
        std::fseek(f, len + (len & 1), SEEK_CUR);
    }
}

}  // namespace

int main(int argc, char** argv) {
    uint32_t step = 16;
    int chase = ALEDecoder::soft_chase_bits();
    int a = 1;
    for (; a + 1 < argc && !std::strncmp(argv[a], "--", 2); a += 2) {
        if (!std::strcmp(argv[a], "--step")) step = std::atoi(argv[a + 1]);
        else if (!std::strcmp(argv[a], "--chase")) chase = std::atoi(argv[a + 1]);
    }
    if (argc - a < 1 || argc - a > 2 || step % 4) {
        std::fprintf(stderr, "usage: soft_gate_stats [--step N] [--chase P] WAV [TRUTH]\n");
        return 2;
    }
    std::vector<int16_t> pcm;
    if (!read_wav(argv[a], pcm)) { std::fprintf(stderr, "cannot read %s\n", argv[a]); return 1; }
    std::map<int64_t, uint32_t> truth;   // end sample -> word
    if (argc - a == 2) {
        FILE* t = std::fopen(argv[a + 1], "r");
        if (!t) return 1;
        long long e; unsigned w;
        while (std::fscanf(t, "%lld %x", &e, &w) == 2) truth[e] = w;
        std::fclose(t);
    }
    ALEDecoder::set_soft_combining(true);
    ALEDecoder::set_soft_params(chase, 1e9f, -1e30f, -1e30f);   // gate open: measure all

    const double offsets[] = {0, -125, 125, -250, 250, -375, 375, -500, 500};
    const uint32_t n = static_cast<uint32_t>(pcm.size());
    std::vector<int16_t> sh(n);
    // tone powers (indexed by symbol value) and hard symbol per block start / 4
    std::vector<float> pw;
    std::vector<uint8_t> sy;
    for (double off : offsets) {
        gale::FreqShift fs(-off, 8000);
        fs.process(pcm.data(), sh.data(), n);
        const uint32_t nb = n / 4;
        pw.assign(static_cast<size_t>(nb) * 8, 0.0f);
        sy.assign(nb, 0);
        std::vector<bool> have(nb, false);
        auto block = [&](uint32_t s) {   // s: block start sample, multiple of 4
            const uint32_t b = s / 4;
            if (have[b]) return;
            have[b] = true;
            float best = -1.0f;
            uint8_t rank = 0;
            for (uint8_t r = 0; r < NUM_TONES; ++r) {
                const float p = goertzel(sh.data() + s, static_cast<float>(TONE_FREQS_HZ[r]));
                pw[static_cast<size_t>(b) * 8 + FREQ_TO_SYMBOL[r]] = p;
                if (p > best) { best = p; rank = r; }
            }
            sy[b] = FREQ_TO_SYMBOL[rank];
        };
        auto candidate = [&](uint32_t end) {   // end: samples pushed into the branch
            const uint32_t base = end - WORD;
            uint8_t sym[SYMBOLS_PER_WORD];
            float p[SYMBOLS_PER_WORD * 8];
            for (uint32_t k = 0; k < SYMBOLS_PER_WORD; ++k) {
                const uint32_t s = base + k * SPS;
                block(s);
                sym[k] = sy[s / 4];
                std::memcpy(p + k * 8, &pw[static_cast<size_t>(s / 4) * 8], 8 * sizeof(float));
            }
            ALEWord w;
            Golay::DecodeResult fec;
            uint8_t votes = 0;
            SoftQuality q;
            if (!ALEDecoder::decode(sym, w, fec, &votes, GolayMode::Mode3_4, p, &q)) return;
            ALEWord hw;
            Golay::DecodeResult hf;
            const bool hard_ok = ALEDecoder::decode(sym, hw, hf, nullptr, GolayMode::Mode3_4, nullptr);
            const uint32_t word = (static_cast<uint32_t>(w.type) & 7u) << 21 | (w.raw_payload & 0x1FFFFFu);
            // Whole-word features of the chosen word, re-encoded to its 49 symbols:
            // mt = SoftQuality::matched (matched-tone power over the mean of the other
            // 7 tones); mf = matched share of all tone power; as = hard symbols equal
            // to the word's.
            const auto tsym = ALEEncoder::encode_tx49(w.encode());
            double matched = 0, others = 0;
            uint32_t agree_syms = 0;
            for (uint32_t k = 0; k < SYMBOLS_PER_WORD; ++k) {
                const float* pk = p + k * 8;
                double all = 0;
                for (int t = 0; t < 8; ++t) all += pk[t];
                matched += pk[tsym[k]];
                others  += (all - pk[tsym[k]]) / 7.0;
                agree_syms += sym[k] == tsym[k];
            }
            const double mt = q.matched;
            const double mf = matched / std::max(matched + 7.0 * others, 1e-9);
            const int64_t e = static_cast<int64_t>(end) - gale::FreqShift::DELAY;
            char label = 'F';
            auto it = truth.lower_bound(e - SPS);
            if (it != truth.end() && it->first <= e + SPS) label = it->second == word ? 'T' : 'N';
            std::printf("%c %.0f %lld %06x %u %d %u %.3f %.3f %.3f %u %.3f %.3f %.3f %u"
                        " %.4f %.4f %u %.4f\n",
                        label, off, static_cast<long long>(e), word, votes, hard_ok ? 1 : 0,
                        hard_ok ? hf.errors_corrected : 0,
                        q.dist[0], q.runner[0], q.total[0], q.flips[0],
                        q.dist[1], q.runner[1], q.total[1], q.flips[1],
                        mt, mf, agree_syms, q.capture);
        };
        std::vector<bool> done(n / 4 + 1, false);
        for (uint32_t end = step; end <= n; end += step) {
            if (end < WORD) continue;
            done[end / 4] = true;
            candidate(end);
        }
        for (auto& [te, w] : truth) {
            (void)w;
            const int64_t c = te + gale::FreqShift::DELAY;
            for (int64_t end = (c - SPS) / 4 * 4; end <= c + SPS; end += 4) {
                if (end < WORD || end > n || done[end / 4]) continue;
                done[end / 4] = true;
                candidate(static_cast<uint32_t>(end));
            }
        }
    }
    return 0;
}
