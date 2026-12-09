// m110d_tx: one MIL-STD-188-110D Appendix D (3 kHz) transmission to a WAV file.
//
// Usage: m110d_tx --wid N --interleaver us|s|m|l [options] -o OUT.wav|-
//   --wid N              Waveform ID 0..13 (Table D-XV; data rates 75 to 16000 bit/s)
//   --interleaver IL     us (ultra-short), s (short), m (medium) or l (long); WID 0 has no us
//   --superframes M      preamble super-frames, 1..32 (default 3)
//   --tlc N              TLC blocks before them, 0..255 (default 4)
//   --single-fixed       single-symbol fixed subsection (D.5.2.1.3); needs --superframes 1
//   --pn restart|continuous  preamble PN alignment per Walsh symbol (default) or across the
//                        subsection (the STD-AMB-001 reading)
//   --no-eom             no end of message (D.5.4.3)
//   --text STR           the message; else --in FILE; else stdin
//   --in FILE            read the message from FILE
//   --rate FS            output rate: 8000 or a multiple of 2400 Hz (default 48000)
//   --peak X             peak level, fraction of full scale (default 0.5, -6 dBFS)
//   --lead S, --tail S   silence before and after the burst, seconds (default 0 and 0)
//   -o OUT               WAV file, or - for stdout
//
// 16-bit PCM mono. The message is sent byte by byte, MSB first. Exit 0 written, 2 refused.
// docs/110d-appd-tx.md describes what is implemented and how it was checked.
#include "m110d/appd_tx.h"

#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <iterator>
#include <string>
#include <vector>

static void usage(const char* why) {
    std::fprintf(stderr, "m110d_tx: %s\n", why);
    std::fprintf(stderr,
                 "usage: m110d_tx --wid N --interleaver us|s|m|l [--superframes M] [--tlc N] [--single-fixed]\n"
                 "                [--pn restart|continuous] [--no-eom] [--text STR | --in FILE] [--rate FS]\n"
                 "                [--peak X] [--lead S] [--tail S] -o OUT.wav|-\n");
    std::exit(2);
}

static void put16(std::string& b, int v) { b.push_back((char)(v & 255)); b.push_back((char)((v >> 8) & 255)); }
static void put32(std::string& b, uint32_t v) { for (int i = 0; i < 4; i++) b.push_back((char)((v >> (8 * i)) & 255)); }

int main(int argc, char** argv) {
    m110d::TxConfig c;
    c.wid = -1;
    c.interleaver = -1;
    std::string text, in_path, out_path;
    bool have_text = false;
    int fs = 48000;
    double peak = 0.5, lead = 0, tail = 0;
    for (int i = 1; i < argc; i++) {
        std::string a = argv[i];
        auto val = [&]() -> std::string {
            if (i + 1 >= argc) usage(("missing value for " + a).c_str());
            return argv[++i];
        };
        if (a == "--wid") c.wid = std::atoi(val().c_str());
        else if (a == "--interleaver" || a == "--il") c.interleaver = m110d::interleaver_from_name(val());
        else if (a == "--superframes") c.superframes = std::atoi(val().c_str());
        else if (a == "--tlc") c.tlc_blocks = std::atoi(val().c_str());
        else if (a == "--single-fixed") c.single_fixed = true;
        else if (a == "--pn") {
            std::string v = val();
            if (v == "restart") c.pn_restart = true;
            else if (v == "continuous") c.pn_restart = false;
            else usage("--pn takes restart or continuous");
        } else if (a == "--no-eom") c.eom = false;
        else if (a == "--text") { text = val(); have_text = true; }
        else if (a == "--in") in_path = val();
        else if (a == "--rate") fs = std::atoi(val().c_str());
        else if (a == "--peak") peak = std::atof(val().c_str());
        else if (a == "--lead") lead = std::atof(val().c_str());
        else if (a == "--tail") tail = std::atof(val().c_str());
        else if (a == "-o") out_path = val();
        else if (a == "-h" || a == "--help") usage("help");
        else usage(("unknown argument " + a).c_str());
    }
    if (c.wid < 0) usage("--wid is required");
    if (c.interleaver < 0) usage("--interleaver is required (us, s, m or l)");
    if (out_path.empty()) usage("-o is required");
    if (!(peak > 0 && peak <= 1)) usage("--peak must be in (0, 1]");
    if (lead < 0 || tail < 0 || lead > 60 || tail > 60) usage("--lead and --tail must be 0..60 s");
    if (!have_text) {
        if (!in_path.empty()) {
            std::ifstream f(in_path, std::ios::binary);
            if (!f) usage("cannot read --in file");
            text.assign(std::istreambuf_iterator<char>(f), std::istreambuf_iterator<char>());
        } else {
            text.assign(std::istreambuf_iterator<char>(std::cin), std::istreambuf_iterator<char>());
        }
    }
    std::vector<uint8_t> msg(text.begin(), text.end());
    std::string err;
    std::vector<double> x = m110d::tx_audio(c, msg, fs, peak, err);
    if (x.empty()) usage(err.c_str());

    const size_t nlead = (size_t)(lead * fs + 0.5), ntail = (size_t)(tail * fs + 0.5);
    const size_t n = nlead + x.size() + ntail;
    std::string b;
    b.reserve(44 + 2 * n);
    b += "RIFF";
    put32(b, (uint32_t)(36 + 2 * n));
    b += "WAVEfmt ";
    put32(b, 16);
    put16(b, 1);
    put16(b, 1);
    put32(b, (uint32_t)fs);
    put32(b, (uint32_t)fs * 2);
    put16(b, 2);
    put16(b, 16);
    b += "data";
    put32(b, (uint32_t)(2 * n));
    for (size_t i = 0; i < nlead; i++) put16(b, 0);
    for (double v : x) put16(b, (int)std::lround(std::max(-1.0, std::min(1.0, v)) * 32767.0));
    for (size_t i = 0; i < ntail; i++) put16(b, 0);
    if (out_path == "-") {
        std::fwrite(b.data(), 1, b.size(), stdout);
        std::fflush(stdout);
    } else {
        std::ofstream f(out_path, std::ios::binary);
        if (!f.write(b.data(), (std::streamsize)b.size())) usage("cannot write the output file");
    }
    std::fprintf(stderr, "m110d_tx: WID %d (%d bit/s) %s, %zu message bytes, %.2f s of audio at %d Hz\n", c.wid,
                 m110d::wid_data_rate(c.wid), m110d::interleaver_name(c.interleaver), msg.size(), (double)n / fs, fs);
    return 0;
}
