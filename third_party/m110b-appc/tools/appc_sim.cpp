// appc_sim: loopback / channel-simulator trials. For each trial a random payload is sent through
// the test transmitter, the channel simulator and the receiver; the decoded bytes are compared.
// Prints one JSON line per (mode, channel, snr) point.
#include <atomic>
#include <cstdio>
#include <cstdlib>
#include <mutex>
#include <sstream>
#include <string>
#include <thread>
#include <vector>

#include "appc_rx.h"
#include "appc_tx.h"
#include "channel.h"

using namespace appc;

struct Point {
  int trials = 0, detected = 0, exact = 0, clean = 0, clean_exact = 0, wrong_pass = 0, mode_ok = 0;
  long bit_err = 0, bit_tot = 0;
  double raw_ber_ok_max = 0, raw_ber_bad_min = 1;  // for gate calibration
  std::vector<double> raw_ok, raw_bad;
};

static std::vector<std::string> split(const std::string& s) {
  std::vector<std::string> v;
  std::stringstream ss(s);
  std::string t;
  while (std::getline(ss, t, ',')) v.push_back(t);
  return v;
}

int main(int argc, char** argv) {
  std::string modes = "3200L", chans = "awgn", snrs = "20";
  int trials = 20, bytes = -1, threads = 4, agc = 0;
  uint64_t seed0 = 1000;
  double freq = 0, ppm = 0, out_rate = 9600;
  bool dump_raw = false, verbose = false, records = false;
  int tx_variant = 0;
  RxConfig rc;
  for (int i = 1; i < argc; ++i) {
    std::string a = argv[i];
    auto need = [&]() -> std::string { return i + 1 < argc ? argv[++i] : ""; };
    if (a == "--modes") modes = need();
    else if (a == "--channels") chans = need();
    else if (a == "--snr") snrs = need();
    else if (a == "--trials") trials = std::atoi(need().c_str());
    else if (a == "--bytes") bytes = std::atoi(need().c_str());
    else if (a == "--seed") seed0 = std::strtoull(need().c_str(), nullptr, 10);
    else if (a == "--threads") threads = std::atoi(need().c_str());
    else if (a == "--freq") freq = std::atof(need().c_str());
    else if (a == "--ppm") ppm = std::atof(need().c_str());
    else if (a == "--agc") agc = std::atoi(need().c_str());
    else if (a == "--out-rate") out_rate = std::atof(need().c_str());
    else if (a == "--lambda") rc.lambda = std::atof(need().c_str());
    else if (a == "--one-pass") rc.two_pass = false;
    else if (a == "--iters") rc.second_pass_iters = std::atoi(need().c_str());
    else if (a == "--linear") rc.cubic_interp = false;
    else if (a == "--rls-q") rc.rls_q = std::atof(need().c_str());
    else if (a == "--pll-alpha") rc.pll_alpha = std::atof(need().c_str());
    else if (a == "--pll-beta") rc.pll_beta = std::atof(need().c_str());
    else if (a == "--ffe") rc.ffe_pre = rc.ffe_post = std::atoi(need().c_str());
    else if (a == "--fb") rc.fb_taps = std::atoi(need().c_str());
    else if (a == "--tx-variant") tx_variant = std::atoi(need().c_str());
    else if (a == "--rx-variant") rc.variant = std::atoi(need().c_str());
    else if (a == "--gate") rc.clean_max_raw_ber = std::atof(need().c_str());
    else if (a == "--dump-raw") dump_raw = true;
    else if (a == "--verbose") verbose = true;
    else if (a == "--records") records = true;
    else {
      std::fprintf(stderr, "unknown option %s\n", a.c_str());
      return 2;
    }
  }
  for (auto& ms : split(modes)) {
    size_t p = 0;
    while (p < ms.size() && isdigit((unsigned char)ms[p])) ++p;
    Mode m;
    if (!parse_rate(ms.substr(0, p), m.rate) || !parse_intlv(ms.substr(p), m.intlv) || !mode_valid(m)) {
      std::fprintf(stderr, "bad mode %s\n", ms.c_str());
      return 2;
    }
    for (auto& ch : split(chans))
      for (auto& sn : split(snrs)) {
        Point pt;
        std::mutex mu;
        std::atomic<int> next(0);
        auto worker = [&]() {
          for (;;) {
            int t = next++;
            if (t >= trials) break;
            uint64_t seed = seed0 + uint64_t(t);
            Rng r(seed * 7919 + 17);
            TxConfig tc;
            tc.mode = m;
            tc.agc_blocks = agc;
            tc.scram = variant_scram(tx_variant);
            tc.fec = variant_fec(tx_variant);
            int nb = bytes;
            if (nb < 0) {
              // about 1.5 interleaver blocks so every trial spans a block boundary
              int ib = info_bits_per_block(m);
              nb = std::max(1, (ib * 3 / 2 - 32) / 8);
              nb = int(nb * (0.8 + 0.4 * r.uniform()));
            }
            std::vector<uint8_t> pay(static_cast<size_t>(nb));
            for (auto& b : pay) b = uint8_t(r.next_u32());
            auto bb = tx_baseband(tc, pay);
            ChannelConfig cc;
            channel_preset(ch, cc);
            cc.snr_db = std::atof(sn.c_str());
            cc.freq_offset_hz = freq;
            cc.clock_ppm = ppm;
            cc.seed = seed;
            size_t lead = size_t(tc.lead_silence_s * kTxRate);
            auto pb = apply_channel(bb, kTxRate, cc, tc.level, lead, bb.size() - size_t(tc.tail_silence_s * kTxRate));
            if (out_rate != kTxRate) pb = resample(pb, kTxRate, out_rate);
            auto bursts = decode_audio(pb, out_rate, rc);
            std::lock_guard<std::mutex> lk(mu);
            ++pt.trials;
            if (bursts.empty()) {
              pt.bit_tot += long(pay.size()) * 8;
              pt.bit_err += long(pay.size()) * 4;
              continue;
            }
            ++pt.detected;
            const auto& b = bursts[0];
            if (b.mode.rate == m.rate && b.mode.intlv == m.intlv) ++pt.mode_ok;
            bool ex = b.eom_seen && b.bytes == pay;
            long be = 0;
            for (size_t i = 0; i < pay.size() * 8; ++i) {
              int tx = (pay[i / 8] >> (i % 8)) & 1;
              int rx = (i < b.bits.size()) ? b.bits[i] : !tx;
              be += tx != rx;
            }
            pt.bit_err += be;
            pt.bit_tot += long(pay.size()) * 8;
            if (verbose && !ex)
              std::fprintf(stderr, "seed %llu len %zu: %s\n", (unsigned long long)seed, pay.size(),
                           burst_json(b, 0, "").c_str());
            if (ex) ++pt.exact;
            if (b.clean) ++pt.clean;
            if (b.clean && ex) ++pt.clean_exact;
            if (b.clean && !ex) ++pt.wrong_pass;
            double worst = 0, minsnr = 99, wsoft = 0;
            for (auto& bl : b.blocks) {
              worst = std::max(worst, bl.raw_ber);
              minsnr = std::min(minsnr, bl.snr_db);
              wsoft = std::max(wsoft, bl.soft_ber);
            }
            if (records)
              std::fprintf(stderr,
                           "{\"rec\":1,\"mode\":\"%s\",\"channel\":\"%s\",\"snr\":%s,\"seed\":%llu,\"exact\":%d,"
                           "\"eom\":%d,\"min_snr\":%.2f,\"max_raw\":%.5f,\"max_soft\":%.6f,\"pass2\":%d,\"probe_err\":%d,\"probes\":%d,\"blocks\":%zu,\"clean\":%d,\"variant\":%d,\"settled\":%d}\n",
                           ms.c_str(), ch.c_str(), sn.c_str(), (unsigned long long)seed, int(ex), int(b.eom_seen), minsnr,
                           worst, wsoft, int(b.second_pass), b.probe_sign_errors, b.probes, b.blocks.size(), int(b.clean), b.variant, int(b.variant_settled));
            if (ex) pt.raw_ok.push_back(worst);
            else pt.raw_bad.push_back(worst);
          }
        };
        std::vector<std::thread> th;
        for (int i = 0; i < threads; ++i) th.emplace_back(worker);
        for (auto& t : th) t.join();
        double ok_max = 0, bad_min = 1;
        for (double v : pt.raw_ok) ok_max = std::max(ok_max, v);
        for (double v : pt.raw_bad) bad_min = std::min(bad_min, v);
        std::printf(
            "{\"mode\":\"%s\",\"channel\":\"%s\",\"snr_db\":%s,\"trials\":%d,\"detected\":%d,\"mode_ok\":%d,"
            "\"exact\":%d,\"clean\":%d,\"clean_exact\":%d,\"wrong_pass\":%d,\"exact_per_1000\":%.1f,"
            "\"wrong_pass_per_1000\":%.1f,\"payload_ber\":%.2e,\"worst_raw_ber_exact\":%.4f,\"best_raw_ber_failed\":%.4f,"
            "\"seeds\":\"%llu-%llu\"}\n",
            ms.c_str(), ch.c_str(), sn.c_str(), pt.trials, pt.detected, pt.mode_ok, pt.exact, pt.clean,
            pt.clean_exact, pt.wrong_pass, 1000.0 * pt.exact / std::max(1, pt.trials),
            1000.0 * pt.wrong_pass / std::max(1, pt.trials), pt.bit_tot ? double(pt.bit_err) / pt.bit_tot : 0.0,
            ok_max, bad_min, (unsigned long long)seed0, (unsigned long long)(seed0 + trials - 1));
        if (dump_raw) {
          std::printf("#raw_ok");
          for (double v : pt.raw_ok) std::printf(" %.4f", v);
          std::printf("\n#raw_bad");
          for (double v : pt.raw_bad) std::printf(" %.4f", v);
          std::printf("\n");
        }
        std::fflush(stdout);
      }
  }
  return 0;
}
