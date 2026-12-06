// appc_tx: write a 110B Appendix C test WAV (optionally through the channel simulator).
// Test use only: it writes a file and never touches a radio or sound device.
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <iterator>
#include <string>

#include "appc_rx.h"
#include "appc_tx.h"
#include "channel.h"
#include "wav.h"

using namespace appc;

static void usage() {
  std::fprintf(stderr,
               "usage: appc_tx --mode 3200L --out file.wav [--in payload.bin | --random N] [options]\n"
               "  --seed S          payload RNG seed (with --random)\n"
               "  --agc N           AGC preamble blocks 0..7 (default 0)\n"
               "  --no-eom          do not append EOM\n"
               "  --msb-first       bytes go out MSB first (default LSB first)\n"
               "  --variant N       open-point variant 0..11 for the transmitter (default 0)\n"
               "  --out-rate HZ     output sample rate (default 9600)\n"
               "  --channel NAME    awgn|good|moderate|poor (default: none, clean)\n"
               "  --snr DB --freq HZ --ppm PPM --chseed S\n"
               "  --pad-s S         silence before and after (default 0.25)\n");
}

int main(int argc, char** argv) {
  TxConfig tc;
  std::string mode_s, out, in;
  int nrandom = -1;
  uint64_t seed = 1;
  double out_rate = 9600;
  std::string chan;
  ChannelConfig cc;
  for (int i = 1; i < argc; ++i) {
    std::string a = argv[i];
    auto need = [&]() -> std::string {
      if (i + 1 >= argc) {
        usage();
        std::exit(2);
      }
      return argv[++i];
    };
    if (a == "--mode") mode_s = need();
    else if (a == "--out") out = need();
    else if (a == "--in") in = need();
    else if (a == "--random") nrandom = std::atoi(need().c_str());
    else if (a == "--seed") seed = std::strtoull(need().c_str(), nullptr, 10);
    else if (a == "--agc") tc.agc_blocks = std::atoi(need().c_str());
    else if (a == "--no-eom") tc.send_eom = false;
    else if (a == "--msb-first") tc.msb_first = true;
    else if (a == "--variant") {
      int v = std::atoi(need().c_str());
      tc.scram = variant_scram(v);  // the receiver's numbering (variant 0 = confirmed reading)
      tc.fec = variant_fec(v);
    } else if (a == "--out-rate") out_rate = std::atof(need().c_str());
    else if (a == "--channel") chan = need();
    else if (a == "--snr") cc.snr_db = std::atof(need().c_str());
    else if (a == "--freq") cc.freq_offset_hz = std::atof(need().c_str());
    else if (a == "--ppm") cc.clock_ppm = std::atof(need().c_str());
    else if (a == "--chseed") cc.seed = std::strtoull(need().c_str(), nullptr, 10);
    else if (a == "--pad-s") tc.lead_silence_s = tc.tail_silence_s = std::atof(need().c_str());
    else {
      usage();
      return 2;
    }
  }
  // parse mode like 3200L / 9600VS / 12800US
  size_t p = 0;
  while (p < mode_s.size() && isdigit((unsigned char)mode_s[p])) ++p;
  if (!parse_rate(mode_s.substr(0, p), tc.mode.rate) ||
      !parse_intlv(mode_s.substr(p).empty() ? "L" : mode_s.substr(p), tc.mode.intlv) || !mode_valid(tc.mode) ||
      out.empty()) {
    usage();
    return 2;
  }
  std::vector<uint8_t> payload;
  if (!in.empty()) {
    std::ifstream f(in, std::ios::binary);
    payload.assign(std::istreambuf_iterator<char>(f), std::istreambuf_iterator<char>());
  } else if (nrandom >= 0) {
    Rng r(seed);
    payload.resize(size_t(nrandom));
    for (auto& b : payload) b = uint8_t(r.next_u32());
  }
  auto bb = tx_baseband(tc, payload);
  std::vector<float> pb;
  if (chan.empty()) {
    pb = upconvert(bb, tc.level);
  } else {
    if (!channel_preset(chan, cc)) {
      usage();
      return 2;
    }
    size_t lead = size_t(tc.lead_silence_s * kTxRate);
    pb = apply_channel(bb, kTxRate, cc, tc.level, lead, bb.size() - size_t(tc.tail_silence_s * kTxRate));
  }
  if (out_rate != kTxRate) pb = resample(pb, kTxRate, out_rate);
  std::string err;
  if (!write_wav16(out, pb, out_rate, &err)) {
    std::fprintf(stderr, "%s\n", err.c_str());
    return 1;
  }
  std::printf("{\"type\":\"tx\",\"mode\":\"%s\",\"bytes\":%zu,\"seconds\":%.3f,\"file\":\"%s\"}\n",
              mode_name(tc.mode).c_str(), payload.size(), pb.size() / out_rate, out.c_str());
  return 0;
}
