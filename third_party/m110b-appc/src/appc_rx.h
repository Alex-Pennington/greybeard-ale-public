// MIL-STD-188-110B Appendix C / STANAG 4539 receiver (modem layer only).
//
// Offline, whole-buffer API: give it mono audio at any rate; it finds every burst, equalizes,
// decodes and reports each one. Payloads are returned as bytes and are never interpreted.
#pragma once
#include <cstdint>
#include <functional>
#include <string>
#include <vector>

#include "dsp.h"
#include "fec.h"
#include "tables.h"

namespace appc {

struct RxConfig {
  // Acquisition
  double detect_threshold = 0.30;  // normalized differential correlation of the 184-symbol sync
  // Below detect_threshold, down to detect_floor, a detection is taken only when the first 12
  // mini-probes are there: their mean one-gain match to the channel fitted on the sync is at least
  // probe_presence_min. Noise reaches 0.20, unexplained real-air candidates 0.35; the FT-897D copy of
  // the 2026-11-25 net burst (sync metric 0.25) reads 0.54 (docs/RESULTS.md).
  double detect_floor = 0.20;
  double probe_presence_min = 0.40;
  double max_freq_offset_hz = 200; // reject detections whose estimate is beyond this
  // Equalizer (fractionally spaced DFE, RLS adaptation, trained on preamble and mini-probes)
  int ffe_pre = 10;       // T/2 taps before the reference sample
  int ffe_post = 10;      // T/2 taps after it
  int fb_taps = 10;       // symbol-spaced feedback taps
  double lambda = 0.99;   // RLS forgetting factor (used when rls_q == 0)
  double rls_q = 0.01;    // >0: random-walk RLS (lambda = 1, P += rls_q * I per symbol)
  bool two_pass = true;   // second pass: probe-anchored channel estimates + MMSE-DFE
  int second_pass_iters = 3;  // re-estimate the channel from the second pass's own decisions
  bool cubic_interp = true;   // 4-probe cubic channel interpolation (else linear)
  double pll_alpha = 0.01, pll_beta = 0.0002;
  // Decoding
  int variant = 0;        // open-point variant (0..11, 0 = the standard as read); -1: each block until one names it
  bool msb_first = false; // byte bit order of the delivered payload
  bool force_mode = false;
  Mode mode;              // used when force_mode (ignore the header's D symbols)
  // Quality gate (calibrated on simulated data only; see docs/RESULTS.md)
  double clean_max_raw_ber = 0.06;   // worst block re-encode disagreement allowed for "clean"
  // Per rate (3200, 4800, 6400, 8000, 9600): every block needs SNR >= min and soft BER <= max.
  // Zero-wrong-pass edge on tuning seeds 1-30 (awgn/good/moderate/poor, 3-33 dB), then 1 dB and half the
  // soft BER of margin after the first held-out run found 4 wrong passes in 20000; see docs/RESULTS.md.
  double clean_min_snr_db[5] = {10.5, 16.0, 17.0, 23.5, 23.5};
  double clean_max_soft_ber[5] = {0.0005, 0.001, 0.00015, 0.0005, 0.00015};
  double clean_min_snr_db_uncoded = 25.0;  // 12800 (no FEC to check against)
  int max_probe_sign_errors_frac_pct = 10; // mini-probe sign mismatches allowed, % of probes
  // End of burst: twelve bad probes at full input power end the burst only when a direct
  // least-squares fit of those probes explains at most this share of the input (noise ~0.26).
  double probe_present_fit = 0.40;
  // Gap in the recording (samples lost or added): when the probe is not where the frame timing puts
  // it, look for it within +-slip_search_syms and take the new timing only when the next probe is at
  // the same place too. The symbols the gap took are erased (zero LLR). 0 turns the search off.
  int slip_search_syms = 140;
  // A block with more than this share of its data symbols erased is never clean: with too many
  // erasures the code has codewords to spare and a wrong one fits the rest (see docs/RESULTS.md).
  double clean_max_erased_frac = 0.05;
  int max_bursts = 1000;
};

struct BlockReport {
  int index = 0;
  double snr_db = 0;      // post-equalizer SNR (probe errors, or the second pass's MMSE design), block mean
  double raw_ber = -1;    // hard-decision vs re-encoded disagreement (-1 when uncoded)
  double soft_ber = -1;   // share of |LLR| mass the decoded codeword disagrees with (-1 when uncoded)
  long reencode_errors = 0;    // disagreeing hard decisions
  long reencode_compared = 0;  // compared coded bits, excluding erasures
  int erased = 0;             // data symbols erased (lost in a gap in the recording)
};

struct Burst {
  Mode mode;
  bool mode_from_header = true;
  long start_sample = 0;      // at the input sample rate: first sync symbol
  double start_s = 0;
  double end_s = 0;
  double freq_offset_hz = 0;  // initial estimate (receiver also tracks drift)
  double detect_metric = 0;
  int frames = 0;
  int probes = 0, probe_sign_errors = 0;
  int slips = 0;              // gaps in the recording the frame timing was found again after
  std::vector<BlockReport> blocks;
  bool eom_seen = false;
  bool clean = false;
  std::string end_reason;     // "eom", "signal_lost", "end_of_input"
  int variant = 0;            // which open-point variant decoded (see variant_name)
  bool variant_settled = true;  // --variant auto: a block named it (false: none did; variant 0 was used)
  bool second_pass = false;   // the second (probe-anchored) equalizer pass produced the output
  std::vector<uint8_t> bits;  // payload bits (before EOM if seen)
  std::vector<uint8_t> bytes; // bits packed with the configured bit order (whole bytes only)
};

std::string variant_name(int v);
FecOpts variant_fec(int v);
ScramForm variant_scram(int v);
constexpr int kNumVariants = 12;

// Decode every burst in a mono buffer.
std::vector<Burst> decode_audio(const std::vector<float>& x, double rate, const RxConfig& cfg);

// Read the next chunk of 48 kHz mono audio. Return false on the final chunk
// (which may be empty). The sink runs as each burst is decoded.
using AudioSource = std::function<bool(std::vector<float>&)>;
using BurstSink = std::function<void(Burst&&, size_t)>;
void decode_stream_48k(const AudioSource& source, const RxConfig& cfg, const BurstSink& sink);

// JSON line for one burst (no payload bytes; those go to files).
std::string burst_json(const Burst& b, int index, const std::string& payload_path);

}  // namespace appc
