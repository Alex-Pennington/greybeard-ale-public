// SPDX-License-Identifier: GPL-3.0-or-later
//
// ale3g-detect: find and type the 3G ALE bursts (STANAG 4538 BW0..BW6) in a WAV file.
// Recognition only: nothing is decoded. Not wired into the live scanner (integration plan,
// stage 9, step 1). Method and measurements: src/ale3g.h and docs/ale3g.md.
//
//   ale3g-detect [--accept X] [--anchor X] [--debug] FILE.wav
//
// FILE is PCM (8, 16, 24 or 32-bit integer, or 32-bit float), any sample rate (channel
// audio is 8 kHz; the T9 set holds 8000, 9600 and 11025 Hz files), first channel used.
// One JSON line per burst on stdout, in time order:
//   {"waveform": "3G-ALE", "mode": "BW5", "start_s": 0.68, "end_s": 1.69,
//    "confidence": 0.81, "offset_hz": -2.1}
// start_s is the first symbol of the TLC/AGC guard sequence (the preamble for BW3); end_s
// is the burst's nominal end for BW0, BW1, BW4 and BW5, and the measured end for BW2, BW3
// and BW6. Times are given to 10 ms. confidence is the mean normalised correlation (0..1)
// over the symbols that only that type carries; a burst is reported at --accept (0.40) and
// above. Exit 0 when the file was read (with or without bursts), 2 otherwise.

#include "ale3g.h"

#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

namespace {

void usage() {
    std::fprintf(stderr,
                 "usage: ale3g-detect [--accept X] [--anchor X] [--debug] FILE.wav\n"
                 "  --accept X   least type score that makes a burst (default 0.40)\n"
                 "  --anchor X   least anchor score that is examined (default 0.30)\n"
                 "  --debug      every candidate's scores on stderr\n");
}

uint32_t le32(const unsigned char* p) { return p[0] | p[1] << 8 | p[2] << 16 | uint32_t(p[3]) << 24; }
uint16_t le16(const unsigned char* p) { return uint16_t(p[0] | p[1] << 8); }

// Reads the first channel of a RIFF/WAVE file. Walks every chunk (the T9 files carry LIST
// chunks), takes "fmt " and "data".
bool read_wav(const char* path, std::vector<float>& x, int& fs) {
    FILE* f = std::fopen(path, "rb");
    if (!f) { std::fprintf(stderr, "ale3g-detect: cannot open the input file\n"); return false; }
    unsigned char h[12];
    if (std::fread(h, 1, 12, f) != 12 || std::memcmp(h, "RIFF", 4) || std::memcmp(h + 8, "WAVE", 4)) {
        std::fprintf(stderr, "ale3g-detect: not a RIFF/WAVE file\n");
        std::fclose(f);
        return false;
    }
    int fmt = 0, ch = 0, bits = 0;
    fs = 0;
    bool ok = false;
    unsigned char c[8];
    while (std::fread(c, 1, 8, f) == 8) {
        uint32_t len = le32(c + 4);
        if (!std::memcmp(c, "fmt ", 4)) {
            std::vector<unsigned char> b(len);
            if (std::fread(b.data(), 1, len, f) != len || len < 16) break;
            fmt = le16(&b[0]); ch = le16(&b[2]); fs = int(le32(&b[4])); bits = le16(&b[14]);
            if (fmt == 0xFFFE && len >= 26) fmt = le16(&b[24]);  // WAVE_FORMAT_EXTENSIBLE: sub-format
            if (len & 1) std::fgetc(f);
        } else if (!std::memcmp(c, "data", 4)) {
            if (!fs || !ch || !(fmt == 1 || fmt == 3) || bits % 8 || bits < 8 || bits > 32) break;
            const int bps = bits / 8, frame = bps * ch;
            std::vector<unsigned char> d(len);
            size_t got = std::fread(d.data(), 1, len, f);  // a short file keeps what it has
            size_t n = got / frame;
            x.resize(n);
            for (size_t i = 0; i < n; ++i) {
                const unsigned char* p = &d[i * frame];
                float v;
                if (fmt == 3 && bits == 32) { float t; std::memcpy(&t, p, 4); v = t * 32768.f; }
                else if (bits == 8) v = (float(p[0]) - 128.f) * 256.f;
                else if (bits == 16) v = float(int16_t(le16(p)));
                else if (bits == 24) v = float(int32_t(uint32_t(p[0]) << 8 | uint32_t(p[1]) << 16 | uint32_t(p[2]) << 24) >> 8) / 256.f;
                else v = float(int32_t(le32(p))) / 65536.f;
                x[i] = v;
            }
            ok = fmt == 1 || bits == 32;
            break;
        } else {
            if (std::fseek(f, long(len + (len & 1)), SEEK_CUR)) break;
        }
    }
    std::fclose(f);
    if (!ok) std::fprintf(stderr, "ale3g-detect: unsupported or damaged WAV file\n");
    return ok;
}

}  // namespace

int main(int argc, char** argv) {
    ale3g::Params p;
    const char* path = nullptr;
    for (int i = 1; i < argc; ++i) {
        if (!std::strcmp(argv[i], "--accept") && i + 1 < argc) p.accept_min = std::atof(argv[++i]);
        else if (!std::strcmp(argv[i], "--anchor") && i + 1 < argc) p.anchor_min = std::atof(argv[++i]);
        else if (!std::strcmp(argv[i], "--debug")) p.debug = true;
        else if (argv[i][0] == '-' && argv[i][1]) { usage(); return 2; }
        else if (!path) path = argv[i];
        else { usage(); return 2; }
    }
    if (!path) { usage(); return 2; }
    std::vector<float> x;
    int fs = 0;
    if (!read_wav(path, x, fs)) return 2;
    ale3g::Detector det(p);
    for (const ale3g::Burst& b : det.run(x, fs))
        std::printf("{\"waveform\": \"3G-ALE\", \"mode\": \"%s\", \"start_s\": %.2f, \"end_s\": %.2f, "
                    "\"confidence\": %.2f, \"offset_hz\": %.1f}\n",
                    b.type.c_str(), b.start_s, b.end_s, b.confidence, b.offset_hz);
    return 0;
}
