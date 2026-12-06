// SPDX-License-Identifier: GPL-3.0-or-later
//
// Cut one channel out of a wideband CS16 file with the scanner's own channel path
// (gale::Channel: mix, CIC, FIRs, AGC) and write it as 8 kHz 16-bit mono WAV: the audio
// ale-scan sends to the engine for that channel. For measuring interface 1 (channel
// audio) with the modems (tests/cutter_modems.py).
//
//   channel_cut IN.cs16 RATE CENTER_HZ DIAL_HZ OUT.wav [BLOCK]
//
// BLOCK: complex samples per process() call (default 65536, about what ale-scan reads).
#include "channelizer.h"

#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>

namespace {
void le32(unsigned char* p, uint32_t v) { p[0] = v; p[1] = v >> 8; p[2] = v >> 16; p[3] = v >> 24; }

bool write_wav(const char* path, const std::vector<int16_t>& a) {
    FILE* f = std::fopen(path, "wb");
    if (!f) return false;
    uint32_t data = static_cast<uint32_t>(a.size() * 2);
    unsigned char h[44] = {};
    std::memcpy(h, "RIFF", 4); le32(h + 4, 36 + data); std::memcpy(h + 8, "WAVEfmt ", 8);
    le32(h + 16, 16); h[20] = 1; h[22] = 1; le32(h + 24, 8000); le32(h + 28, 16000);
    h[32] = 2; h[34] = 16; std::memcpy(h + 36, "data", 4); le32(h + 40, data);
    bool ok = std::fwrite(h, 1, 44, f) == 44 && std::fwrite(a.data(), 2, a.size(), f) == a.size();
    return std::fclose(f) == 0 && ok;
}
}  // namespace

int main(int argc, char** argv) {
    if (argc < 6) {
        std::fprintf(stderr, "usage: channel_cut IN.cs16 RATE CENTER_HZ DIAL_HZ OUT.wav [BLOCK]\n");
        return 2;
    }
    const double rate = std::atof(argv[2]), center = std::atof(argv[3]), dial = std::atof(argv[4]);
    const size_t block = argc > 6 ? static_cast<size_t>(std::atol(argv[6])) : 65536;
    FILE* in = std::fopen(argv[1], "rb");
    if (!in) { std::perror(argv[1]); return 1; }
    gale::Channel ch(rate, center, dial);
    std::vector<int16_t> raw(2 * block), audio;
    std::vector<gale::cf> iq(block);
    size_t n;
    while ((n = std::fread(raw.data(), 4, block, in)) > 0) {
        for (size_t i = 0; i < n; ++i) iq[i] = gale::cf(raw[2 * i] / 32768.f, raw[2 * i + 1] / 32768.f);
        ch.process(iq.data(), n, audio);
    }
    std::fclose(in);
    if (!write_wav(argv[5], audio)) { std::perror(argv[5]); return 1; }
    std::fprintf(stderr, "channel_cut: %zu audio samples (%s)\n", audio.size(), ch.describe().c_str());
    return 0;
}
