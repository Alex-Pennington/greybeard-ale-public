// SPDX-License-Identifier: GPL-3.0-or-later
// Synthetic 2G ALE in white noise, for SNR sweeps of the receiver.
//   make_ale_wav [OPTIONS] OUT.wav SNR_DB N_TX SEED
// N_TX transmissions, each TO x2 then TIS x2 with random Basic-38 addresses,
// back to back, 0.5-1.5 s of noise between them. 8-FSK, 125 baud, 8 kHz, phase
// continuous, modulated with openALE's own Modulator. SNR is in 3 kHz.
// Prints the transmitted 24-bit words (hex, as ale-rx reports them), one per line.
// Options:
//   --truth FILE      also write "END_SAMPLE WORD" per word: the sample after its last
//   --carrier HZ      add a steady carrier at HZ (repeatable)
//   --carrier-db DB   carrier power over the noise power in 3 kHz (default 10)
//   --pad SECS        extra seconds of noise at the end (N_TX 0 = noise alone)
//   --sound ADDR      one sounding by ADDR in place of the random transmissions: its address
//                     field as ale-link sends it (TIS, then DATA, REP, ..., src/ale_link.h
//                     address_words, A.5.2.4.4), N_TX times back to back, with 0.2 s of
//                     silence before and after; the 1 s lead and tail and the gaps are not added
// Without options the output is the same as before they existed.
#include "Modem/ale2g_modem.h"
#include "FSK/ale_waveform.h"
#include "Word/ale_word.h"
#include "ale_link.h"

#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <random>
#include <string>
#include <vector>

using namespace ale;

static const char BASIC38[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789@?";

int main(int argc, char** argv) {
    const char* truth_path = nullptr;
    std::vector<double> carriers;
    double carrier_db = 10, pad = 0;
    std::string sound_addr;
    bool sound = false;
    int a = 1;
    for (; a + 1 < argc && !std::strncmp(argv[a], "--", 2); a += 2) {
        if (!std::strcmp(argv[a], "--truth")) truth_path = argv[a + 1];
        else if (!std::strcmp(argv[a], "--carrier")) carriers.push_back(std::atof(argv[a + 1]));
        else if (!std::strcmp(argv[a], "--carrier-db")) carrier_db = std::atof(argv[a + 1]);
        else if (!std::strcmp(argv[a], "--pad")) pad = std::atof(argv[a + 1]);
        else if (!std::strcmp(argv[a], "--sound")) sound = true, sound_addr = argv[a + 1];
        else break;
    }
    if (argc - a != 4) {
        std::fprintf(stderr, "usage: make_ale_wav [--truth FILE] [--carrier HZ] [--carrier-db DB] "
                             "[--pad SECS] [--sound ADDR] OUT.wav SNR_DB N_TX SEED\n");
        return 2;
    }
    char** pos = argv + a;
    const double snr_db = std::atof(pos[1]);
    const int ntx = std::atoi(pos[2]);
    std::mt19937 rng(std::atoi(pos[3]));
    const double fs = 8000, A = 8000;
    const double sigma = std::sqrt(A * A / 2 / std::pow(10, snr_db / 10) / 0.75);
    std::normal_distribution<double> noise(0, sigma);
    std::uniform_int_distribution<int> ch(0, 37);
    std::uniform_real_distribution<double> gap(0.5, 1.5);
    std::vector<double> y;
    std::vector<std::pair<size_t, uint32_t>> truth;
    double phase = 0;
    auto silence = [&](double secs) { for (int i = 0; i < secs * fs; ++i) y.push_back(0); };
    if (sound && !gale::alelink::valid_address(sound_addr)) {
        std::fprintf(stderr, "make_ale_wav: --sound: 1 to 15 characters, A-Z 0-9 ?\n");
        return 2;
    }
    silence(sound ? 0.2 : 1.0);
    if (sound) {
        ALE2GModem::Modulator mod;
        std::vector<uint32_t> words;
        for (int t = 0; t < ntx; ++t)
            for (uint32_t w : gale::alelink::address_words(PreambleType::TIS, sound_addr)) words.push_back(w);
        for (uint32_t w24 : words) {
            ALEWord w;
            w.type = PreambleType((w24 >> 21) & 7);
            w.raw_payload = w24 & 0x1FFFFF;
            mod.enqueue_word(w);
            std::printf("%06x\n", w24);
        }
        uint8_t sym[49];
        size_t k = 0;
        while (mod.pull_symbol_frame(sym)) {
            for (int s = 0; s < 49; ++s) {
                const double f = SYMBOL_TO_FREQ[sym[s]];
                for (int i = 0; i < 64; ++i) {
                    y.push_back(A * std::sin(phase));
                    phase += 2 * M_PI * f / fs;
                }
            }
            if (k < words.size()) truth.push_back({y.size(), words[k++]});
        }
    }
    for (int t = 0; !sound && t < ntx; ++t) {
        ALE2GModem::Modulator mod;
        uint32_t addr[2];
        for (auto& ad : addr) ad = (uint32_t(BASIC38[ch(rng)]) << 14) | (uint32_t(BASIC38[ch(rng)]) << 7) | BASIC38[ch(rng)];
        const PreambleType types[4] = {PreambleType::TO, PreambleType::TO, PreambleType::TIS, PreambleType::TIS};
        uint32_t sent[4];
        for (int k = 0; k < 4; ++k) {
            ALEWord w;
            w.type = types[k];
            w.raw_payload = addr[k / 2];
            mod.enqueue_word(w);
            sent[k] = (uint32_t(w.type) << 21) | w.raw_payload;
            std::printf("%06x\n", sent[k]);
        }
        uint8_t sym[49];
        int k = 0;
        while (mod.pull_symbol_frame(sym)) {
            for (int s = 0; s < 49; ++s) {
                const double f = SYMBOL_TO_FREQ[sym[s]];
                for (int i = 0; i < 64; ++i) {
                    y.push_back(A * std::sin(phase));
                    phase += 2 * M_PI * f / fs;
                }
            }
            if (k < 4) truth.push_back({y.size(), sent[k++]});
        }
        silence(gap(rng));
    }
    silence(sound ? 0.2 : 1.0);
    silence(pad);
    // Carrier power carrier_db over the noise power in 3 kHz (sigma^2 * 0.75).
    const double ac = std::sqrt(2 * 0.75 * sigma * sigma * std::pow(10, carrier_db / 10));
    for (double fc : carriers)
        for (size_t i = 0; i < y.size(); ++i) y[i] += ac * std::sin(2 * M_PI * fc * i / fs);
    std::vector<int16_t> pcm(y.size());
    for (size_t i = 0; i < y.size(); ++i) {
        double v = y[i] + noise(rng);
        pcm[i] = static_cast<int16_t>(std::max(-32767.0, std::min(32767.0, v)));
    }
    if (truth_path) {
        FILE* t = std::fopen(truth_path, "w");
        if (!t) return 1;
        for (auto& [end, w] : truth) std::fprintf(t, "%zu %06x\n", end, w);
        std::fclose(t);
    }
    FILE* f = std::fopen(pos[0], "wb");
    if (!f) return 1;
    auto u32 = [&](uint32_t v) { std::fwrite(&v, 4, 1, f); };
    auto u16 = [&](uint16_t v) { std::fwrite(&v, 2, 1, f); };
    const uint32_t bytes = pcm.size() * 2;
    std::fwrite("RIFF", 1, 4, f); u32(36 + bytes); std::fwrite("WAVEfmt ", 1, 8, f);
    u32(16); u16(1); u16(1); u32(8000); u32(16000); u16(2); u16(16);
    std::fwrite("data", 1, 4, f); u32(bytes);
    std::fwrite(pcm.data(), 2, pcm.size(), f);
    std::fclose(f);
}
