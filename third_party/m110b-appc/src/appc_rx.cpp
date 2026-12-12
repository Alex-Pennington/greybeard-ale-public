#include "appc_rx.h"

#include <map>

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <limits>
#include <sstream>

#include "appc_tx.h"
#include <cstdlib>

namespace appc {

namespace {

constexpr double kFs = 9600.0;
constexpr int kSps = 4;  // front-end samples per symbol

// ---------------------------------------------------------------------------------------------
// Variants for the points the published text leaves open.
//   bit 0..1: scrambler register form (0 = FiboRight, confirmed on real air; 1, 2 = other readings)
//   bit 2   : alternative puncture (text's worked example)
//   bit 3   : T2 sent before T1
// Encoded as v = scram + 3 * (alt + 2 * swap).
// ---------------------------------------------------------------------------------------------
}  // namespace

// v % 3 == 0 is the scrambler form confirmed on real air (FiboRight); 1 and 2 are the other readings.
ScramForm variant_scram(int v) {
  static const ScramForm order[3] = {ScramForm::FiboRight, ScramForm::GaloisLeft, ScramForm::FiboLeft};
  return order[((v % 3) + 3) % 3];
}
FecOpts variant_fec(int v) {
  FecOpts o;
  o.alt_puncture = ((v / 3) & 1) != 0;
  o.swap_outputs = ((v / 6) & 1) != 0;
  return o;
}
std::string variant_name(int v) {
  static const char* sf[] = {"fibo-right", "galois-left", "fibo-left"};
  auto o = variant_fec(v);
  std::string s = std::string("scram=") + sf[v % 3];
  s += o.alt_puncture ? ",punct=111010" : ",punct=111001";
  s += o.swap_outputs ? ",T2-first" : ",T1-first";
  return s;
}

namespace {

// ---------------------------------------------------------------------------------------------
// Fractionally spaced DFE with RLS adaptation and a second-order phase loop.
// ---------------------------------------------------------------------------------------------
struct Eq {
  int nf = 0, nb = 0, n = 0, pre = 0;
  double lambda = 0.99;
  double q = 0;           // >0: random-walk (Kalman) tracking instead of exponential forgetting
  std::vector<cd> w;      // nf feedforward then nb feedback
  std::vector<cd> P;      // n x n
  std::vector<cd> past;   // last nb decisions, past[0] = most recent
  double phase = 0, freq = 0;
  double alpha = 0.01, beta = 0.0002;
  int off = 0;            // timing adjustment in T/2 samples

  void init(int pre_, int post_, int nb_, double lam, double a, double b) {
    pre = pre_;
    nf = pre_ + post_ + 1;
    nb = nb_;
    n = nf + nb;
    lambda = lam;
    alpha = a;
    beta = b;
    w.assign(n, cd(0));
    w[pre] = cd(1);
    P.assign(size_t(n) * n, cd(0));
    for (int i = 0; i < n; ++i) P[size_t(i) * n + i] = cd(20.0);
    past.assign(nb, cd(0));
  }

  // Build the regression vector for symbol k from the 2-sps stream r (index 2k + off is the
  // reference sample).
  void regressor(const std::vector<cf>& r, long k, std::vector<cd>& u) const {
    u.resize(n);
    long c = 2 * k + off;
    cd rot = std::polar(1.0, -phase);
    for (int i = 0; i < nf; ++i) {
      long idx = c - pre + i;
      cd v = (idx >= 0 && idx < long(r.size())) ? cd(r[idx]) : cd(0);
      u[i] = v * rot;
    }
    for (int i = 0; i < nb; ++i) u[nf + i] = past[i];
  }

  cd output(const std::vector<cd>& u) const {
    cd y(0);
    for (int i = 0; i < n; ++i) y += std::conj(w[i]) * u[i];
    // feedback taps subtract by convention (sign absorbed in the weights)
    return y;
  }

  // Update with desired symbol d, given regressor u and a-priori output y.
  void reset_P() {
    std::fill(P.begin(), P.end(), cd(0));
    for (int i = 0; i < n; ++i) P[size_t(i) * n + i] = cd(20.0);
  }

  void update(const std::vector<cd>& u, cd y, cd d, bool adapt = true) {
    cd e = d - y;
    if (adapt) {
      std::vector<cd> pi(n);
      for (int i = 0; i < n; ++i) {
        cd s(0);
        const cd* row = &P[size_t(i) * n];
        for (int j = 0; j < n; ++j) s += row[j] * u[j];
        pi[i] = s;
      }
      // Exponential forgetting divides P by lambda every step, so P grows without limit in tap
      // directions the signal never excites (a fractionally spaced FFE has a whole out-of-band
      // subspace); clamping that by rescaling all of P cancels the forgetting everywhere and the
      // equalizer stops tracking. The random-walk form (lambda = 1, P += q I) grows only linearly.
      const double lam = (q > 0) ? 1.0 : lambda;
      cd den(lam);
      for (int i = 0; i < n; ++i) den += std::conj(u[i]) * pi[i];
      double dr = den.real();
      if (dr < 1e-9) dr = 1e-9;
      std::vector<cd> kg(n);
      for (int i = 0; i < n; ++i) kg[i] = pi[i] / dr;
      for (int i = 0; i < n; ++i) w[i] += kg[i] * std::conj(e);
      double il = 1.0 / lam;
      // update the upper triangle and mirror it, so P stays Hermitian (plain RLS drifts and
      // diverges on very clean signals); a little diagonal loading keeps it well conditioned
      for (int i = 0; i < n; ++i) {
        cd* row = &P[size_t(i) * n];
        for (int j = i; j < n; ++j) {
          cd v = (row[j] - kg[i] * std::conj(pi[j])) * il;
          row[j] = v;
          if (j != i) P[size_t(j) * n + i] = std::conj(v);
        }
        row[i] = cd(row[i].real() + (q > 0 ? q : 1e-5), 0.0);
      }
      // keep P bounded (no excitation in some directions, e.g. silence before the burst, makes
      // it grow by 1/lambda each step)
      double mx = 0;
      for (int i = 0; i < n; ++i) mx = std::max(mx, P[size_t(i) * n + i].real());
      const double bound = (q > 0) ? 1e5 : 1e3;
      if (!(mx < bound)) {
        double sc = (mx > 0 && std::isfinite(mx)) ? bound / mx : 0;
        if (sc == 0) {
          std::fill(P.begin(), P.end(), cd(0));
          for (int i = 0; i < n; ++i) P[size_t(i) * n + i] = cd(20.0);
        } else {
          for (auto& v : P) v *= sc;
        }
      }
    }
    // phase loop on the decision-directed error (only on decisions we trust)
    if (adapt && std::abs(d) > 1e-6 && std::abs(y) > 1e-6) {
      // amplitude-weighted detector: inner QAM points (noisy phase) count less
      double pe = (y * std::conj(d)).imag();
      freq += beta * pe;
      phase += alpha * pe + freq;
    }
    for (int i = nb - 1; i > 0; --i) past[i] = past[i - 1];
    if (nb > 0) past[0] = d;
  }

  // Keep the FFE centred: if its energy drifts more than one T/2 sample, move the window.
  void recentre() {
    double num = 0, den = 0;
    for (int i = 0; i < nf; ++i) {
      double e = std::norm(w[i]);
      num += e * (i - pre);
      den += e;
    }
    if (den <= 0) return;
    double c = num / den;
    int sh = 0;
    if (c > 1.2) sh = 1;
    if (c < -1.2) sh = -1;
    if (!sh) return;
    off += sh;
    // tap i now sees the sample tap i+sh used to see
    std::vector<cd> nw(w);
    for (int i = 0; i < nf; ++i) {
      int j = i + sh;
      nw[i] = (j >= 0 && j < nf) ? w[j] : cd(0);
    }
    std::vector<cd> nP(P.size(), cd(0));
    for (int i = 0; i < n; ++i)
      for (int j = 0; j < n; ++j) {
        int si = (i < nf) ? i + sh : i, sj = (j < nf) ? j + sh : j;
        bool okI = (i >= nf) || (si >= 0 && si < nf), okJ = (j >= nf) || (sj >= 0 && sj < nf);
        if (okI && okJ) nP[size_t(i) * n + j] = P[size_t(si) * n + sj];
        else if (i == j) nP[size_t(i) * n + j] = cd(20.0);
      }
    w = nw;
    P = nP;
  }
};

// Run the equalizer over known symbols (training). Returns sum of a-priori |e|^2.
double train(Eq& eq, const std::vector<cf>& r, long k0, const std::vector<cd>& known) {
  std::vector<cd> u;
  double err = 0;
  for (size_t i = 0; i < known.size(); ++i) {
    eq.regressor(r, k0 + long(i), u);
    cd y = eq.output(u);
    err += std::norm(known[i] - y);
    eq.update(u, y, known[i]);
  }
  return err;
}

std::vector<cd> psk_seq(const std::vector<uint8_t>& s) {
  std::vector<cd> v(s.size());
  for (size_t i = 0; i < s.size(); ++i) v[i] = cd(psk8(s[i]));
  return v;
}

std::vector<cd> probe_seq(int sign) {
  std::vector<cd> v(kProbeLen);
  for (int i = 0; i < kProbeLen; ++i) v[i] = cd(psk8(kProbePlus[i] + (sign < 0 ? 4 : 0)));
  return v;
}

// Nearest decision for a data symbol.
cd decide(Rate r, cd y, int qpsk_parity /* -1 unknown */) {
  if (r == Rate::R3200 || r == Rate::R4800) {
    double a = std::arg(y);
    int k = int(std::lround(a / (kPi / 4)));
    k = ((k % 8) + 8) % 8;
    if (r == Rate::R3200 && qpsk_parity >= 0 && (k & 1) != qpsk_parity) {
      // pick the better of the two neighbours with the right parity
      int k1 = (k + 1) & 7, k2 = (k + 7) & 7;
      k = (std::norm(y - cd(psk8(k1))) < std::norm(y - cd(psk8(k2)))) ? k1 : k2;
    }
    return cd(psk8(k));
  }
  const auto& pts = qam_points(r);
  double best = 1e30;
  cd bp;
  for (auto& p : pts) {
    double d = std::norm(y - cd(p));
    if (d < best) {
      best = d;
      bp = cd(p);
    }
  }
  return bp;
}

// Minimum distance between the points a data decision can take.
double decision_dmin(Rate r) {
  if (r == Rate::R3200) return std::sqrt(2.0);          // QPSK subset of 8PSK
  if (r == Rate::R4800) return 2 * std::sin(kPi / 8);  // 8PSK
  const auto& pts = qam_points(r);
  double best = 1e30;
  for (size_t i = 0; i < pts.size(); ++i)
    for (size_t j = i + 1; j < pts.size(); ++j) best = std::min(best, double(std::norm(pts[i] - pts[j])));
  return std::sqrt(best);
}

// Max-log LLRs (llr > 0 means bit 0) for one received data symbol.
void symbol_llrs(Rate r, cd y, int scr, double sigma2, float* out) {
  const int bps = bits_per_symbol(r);
  const int M = 1 << bps;
  double d[64];
  for (int v = 0; v < M; ++v) d[v] = std::norm(y - cd(map_symbol(r, v, scr)));
  double inv = 1.0 / std::max(sigma2, 1e-4);
  for (int b = 0; b < bps; ++b) {
    int mask = 1 << (bps - 1 - b);
    double m0 = 1e30, m1 = 1e30;
    for (int v = 0; v < M; ++v) {
      if (v & mask) m1 = std::min(m1, d[v]);
      else m0 = std::min(m0, d[v]);
    }
    double l = (m1 - m0) * inv;
    if (l > 50) l = 50;
    if (l < -50) l = -50;
    out[b] = float(l);
  }
}

struct FrameRec {
  std::vector<cd> y;      // 256 equalizer outputs
  double sigma2 = 1;      // noise variance for the LLRs (whole frame)
  std::vector<float> s2;  // per-symbol noise variance (second pass); overrides sigma2 when set
  // first-pass bookkeeping for the second pass
  long k0 = 0;            // symbol index of the first data symbol
  int base = 0;           // timing reference (T/2 samples) the first pass used for this frame
  std::vector<cd> dec;    // first-pass decisions
  bool lost = false;      // first pass had lost the channel during this frame
  long pk = 0;            // symbol index of the known symbols after the data
  int pbase = 0;          // timing reference (T/2 samples) of those known symbols
  std::vector<cd> probe;  // those known symbols (mini-probe, or mini-probe 72 + mode block)
  std::vector<uint8_t> erased;  // per data symbol: lost in a gap in the recording (empty = none)
  bool slipped = false;   // the recording's timing moved inside this frame (base != pbase)
  // A gap's place in the frame (data symbol where it starts): ya/da hold the frame equalized at the
  // timing before the gap, yb/db at the timing after it; gap_lost symbols are missing from the
  // recording, and the equalizer spans gap_before/gap_after symbols either side of it.
  std::vector<cd> ya, yb, da, db;
  int gap_at = 0, gap_lost = 0, gap_before = 0, gap_after = 0;
};

// Put the gap of a slipped frame at data symbol g: symbols before it from the old timing, after it
// from the new one, and erase what the gap took and the equalizer span across it.
void place_gap(FrameRec& fr, int g) {
  fr.gap_at = g;
  fr.erased.assign(kDataLen, 0);
  for (int s = 0; s < kDataLen; ++s) {
    const bool old_side = s < g;
    fr.y[size_t(s)] = old_side ? fr.ya[size_t(s)] : fr.yb[size_t(s)];
    fr.dec[size_t(s)] = old_side ? fr.da[size_t(s)] : fr.db[size_t(s)];
    if (s >= g - fr.gap_before && s < g + fr.gap_lost + fr.gap_after) fr.erased[size_t(s)] = 1;
  }
}

struct BlockDecode {
  std::vector<uint8_t> bits;
  double raw_ber = -1;
  double soft_ber = -1;  // share of total |LLR| on coded bits the decoded codeword disagrees with
  long errors = 0;       // hard decisions that disagree with re-encoding
  long nbits = 0;        // coded bits the two BERs are counted over (erasures left out)
};

BlockDecode decode_block_raw(const Mode& m, const std::vector<FrameRec>& frames, size_t f0, int variant) {
  const int bps = bits_per_symbol(m.rate);
  const int fpb = intlv_frames(m.intlv);
  const int scr_bits = (m.rate == Rate::R3200 || m.rate == Rate::R4800) ? 3 : bps;
  const auto scr = scrambler_frame(scr_bits, variant_scram(variant));
  const int N = intlv_size(m);
  std::vector<float> llr(static_cast<size_t>(N));
  for (int f = 0; f < fpb; ++f) {
    const auto& fr = frames[f0 + f];
    for (int s = 0; s < kDataLen; ++s) {
      float* o = &llr[(size_t(f) * kDataLen + s) * bps];
      if (!fr.erased.empty() && fr.erased[size_t(s)]) {
        std::fill(o, o + bps, 0.f);  // erasure: no information either way
        continue;
      }
      symbol_llrs(m.rate, fr.y[s], scr[s], fr.s2.empty() ? fr.sigma2 : double(fr.s2[size_t(s)]), o);
    }
  }
  BlockDecode out;
  if (m.rate == Rate::R12800) {
    out.bits.resize(llr.size());
    for (size_t i = 0; i < llr.size(); ++i) out.bits[i] = llr[i] < 0;
    return out;
  }
  auto dl = deinterleave(llr, intlv_increment(m));
  const int nb = info_bits_per_block(m);
  auto fo = variant_fec(variant);
  out.bits = conv_decode_tb_r34(dl, nb, fo);
  auto re = conv_encode_tb_r34(out.bits, fo);
  long bad = 0, tot = 0;
  double sbad = 0, stot = 0;
  for (size_t i = 0; i < re.size() && i < dl.size(); ++i) {
    if (dl[i] == 0) continue;
    ++tot;
    double a = std::fabs(dl[i]);
    stot += a;
    if ((dl[i] < 0) != (re[i] != 0)) {
      ++bad;
      sbad += a;
    }
  }
  out.raw_ber = tot ? double(bad) / tot : 1.0;
  out.errors = bad;
  out.nbits = tot;
  out.soft_ber = stot > 0 ? sbad / stot : 1.0;
  return out;
}

// Decode one interleaver block. A frame a gap in the recording runs through holds valid symbols on
// both sides of the gap at either timing (the samples are still symbols, just later ones), so where
// the gap sits is not in the symbols; it is in the code. Each such frame gets the gap place at which
// the block re-encodes best (soft BER), searched coarse to fine; the place is kept in `frames`.
BlockDecode decode_block(const Mode& m, std::vector<FrameRec>& frames, size_t f0, int variant) {
  const int fpb = intlv_frames(m.intlv);
  for (int f = 0; f < fpb && m.rate != Rate::R12800; ++f) {
    FrameRec& fr = frames[f0 + size_t(f)];
    if (!fr.slipped || fr.ya.empty()) continue;
    const int gmax = kDataLen - fr.gap_lost;
    std::map<int, double> cost;
    auto at = [&](int g) {
      g = std::min(std::max(g, 0), gmax);
      auto it = cost.find(g);
      if (it != cost.end()) return it->second;
      place_gap(fr, g);
      double c = decode_block_raw(m, frames, f0, variant).soft_ber;
      cost[g] = c;
      return c;
    };
    int best = fr.gap_at;
    double bc = at(best);
    for (int step : {16, 4, 1}) {
      const int lo = (step == 16) ? 0 : best - 4 * step, hi = (step == 16) ? gmax : best + 4 * step;
      for (int g = lo; g <= hi; g += step) {
        double c = at(g);
        if (c < bc) {
          bc = c;
          best = std::min(std::max(g, 0), gmax);
        }
      }
    }
    place_gap(fr, best);
    if (std::getenv("APPC_DEBUG"))
      std::fprintf(stderr, "gap settled at data symbol %d (%zu places tried, soft BER %.6f)\n", best, cost.size(), bc);
  }
  return decode_block_raw(m, frames, f0, variant);
}

// --variant auto: the variant a block was sent with, or -1 when the block does not say. Decoded under
// the wrong variant, a block re-encodes with raw BER 0.07-0.09 at any SNR (the floor of a code that
// does not fit); under the right one it falls below that only once the block decodes (3200L: 0.035 at
// 9 dB, but 0.08 at 3-6 dB, inside the floor). So the lowest BER alone picks a variant at random at low
// SNR, and the old lock test (raw BER < 0.12) sat above the floor and never refused. The winner must
// beat the second best by kVariantGapSigma binomial standard deviations (at the median BER over the
// block's coded bits). On simulated blocks with no decodable signal (-3 and 0 dB, every rate, 379
// blocks) the gap never exceeded 2.3; with signal, every block past 4 named the variant sent (seeds
// 1-8 of the tuning range; docs/RESULTS.md).
constexpr double kVariantGapSigma = 4.0;
int clear_variant(const std::vector<BlockDecode>& all) {
  if (all.size() < 2) return all.empty() ? -1 : 0;
  std::vector<int> o(all.size());
  for (size_t i = 0; i < o.size(); ++i) o[i] = int(i);
  std::sort(o.begin(), o.end(), [&](int a, int b) { return all[size_t(a)].raw_ber < all[size_t(b)].raw_ber; });
  std::vector<double> r;
  for (const auto& b : all) r.push_back(b.raw_ber);
  std::nth_element(r.begin(), r.begin() + long(r.size() / 2), r.end());
  const double med = r[r.size() / 2];
  const long n = all[size_t(o[0])].nbits;
  if (n <= 0 || med <= 0) return -1;
  const double sigma = std::sqrt(med * (1 - med) / double(n));
  return (all[size_t(o[1])].raw_ber - all[size_t(o[0])].raw_ber >= kVariantGapSigma * sigma) ? o[0] : -1;
}

// Search for EOM (MSB first) in bits starting at `from`; returns index of EOM start or -1.
long find_eom(const std::vector<uint8_t>& bits, long from) {
  if (from < 0) from = 0;
  uint32_t reg = 0;
  long start = std::max(0L, from - 31);
  for (long i = start; i < long(bits.size()); ++i) {
    reg = (reg << 1) | (bits[i] & 1);
    if (i - start >= 31 && reg == kEom && i - 31 >= from - 31) return i - 31;
  }
  return -1;
}


// ---------------------------------------------------------------------------------------------
// Second pass: probe-anchored channel estimates and an MMSE-DFE designed from them.
//
// The first pass (adaptive DFE above) gives tentative decisions. Around every block of known
// symbols (preamble tail, each mini-probe, each reinserted mode block) the channel impulse
// response is estimated by least squares from the known symbols plus the first-pass decisions on
// either side. Each data frame is then equalized again with an MMSE-DFE whose taps are computed
// from the channel interpolated between the probe before and the probe after it, every
// kSegLen symbols. The design also gives the post-equalizer noise variance per symbol, which
// scales the LLRs, so symbols in a fade are trusted less.
// ---------------------------------------------------------------------------------------------
constexpr int kG = 14;               // CIR half-span in T/2 samples (+-3.5 symbols around the centroid... and paths up to ~3 ms apart)
constexpr int kNg = 2 * kG + 1;
constexpr int kD = kG + 2;           // FFE half-span in T/2 samples
constexpr int kNf = 2 * kD + 1;
constexpr int kNb = (kG + kD) / 2 + 1;  // feedback taps: every post-cursor the FFE window sees
constexpr int kSegLen = 32;

struct Cir {
  int base = 0;              // r[n] ~ sum_k s_k g[n - 2k - base + kG]
  std::vector<cd> g;         // kNg taps
  double nvar = 1e-2;        // noise variance per sample at the matched-filter output
  double kc = 0;             // symbol index the estimate is centred on
  bool ok = false;
};

// Solve A x = b for Hermitian positive definite A (n x n, row-major) in place. False if singular.
bool solve_hpd(std::vector<cd>& A, std::vector<cd>& b, int n) {
  for (int j = 0; j < n; ++j) {
    double d = A[size_t(j) * n + j].real();
    for (int k = 0; k < j; ++k) d -= std::norm(A[size_t(j) * n + k]);
    if (!(d > 1e-12)) return false;
    d = std::sqrt(d);
    A[size_t(j) * n + j] = cd(d);
    for (int i = j + 1; i < n; ++i) {
      cd v = A[size_t(i) * n + j];
      for (int k = 0; k < j; ++k) v -= A[size_t(i) * n + k] * std::conj(A[size_t(j) * n + k]);
      A[size_t(i) * n + j] = v / d;
    }
  }
  for (int i = 0; i < n; ++i) {  // L y = b
    cd v = b[size_t(i)];
    for (int k = 0; k < i; ++k) v -= A[size_t(i) * n + k] * b[size_t(k)];
    b[size_t(i)] = v / A[size_t(i) * n + i].real();
  }
  for (int i = n - 1; i >= 0; --i) {  // L^H x = y
    cd v = b[size_t(i)];
    for (int k = i + 1; k < n; ++k) v -= std::conj(A[size_t(k) * n + i]) * b[size_t(k)];
    b[size_t(i)] = v / A[size_t(i) * n + i].real();
  }
  return true;
}

// Re-express a CIR on another timing base.
std::vector<cd> cir_at_base(const Cir& c, int base) {
  std::vector<cd> g(kNg, cd(0));
  int sh = base - c.base;  // new offset o' corresponds to old offset o' + sh
  for (int i = 0; i < kNg; ++i) {
    int j = i + sh;
    if (j >= 0 && j < kNg) g[size_t(i)] = c.g[size_t(j)];
  }
  return g;
}

// Least-squares CIR from symbols known or decided over [ka, ka + syms.size()); `valid` marks
// usable entries. A ridge term pulls towards `prior` (when given) where the data say little.
Cir estimate_cir(const std::vector<cf>& r, int base, long ka, const std::vector<cd>& syms,
                 const std::vector<uint8_t>& valid, const Cir* prior, double kc) {
  Cir out;
  out.base = base;
  out.kc = kc;
  out.g.assign(kNg, cd(0));
  const long kb = ka + long(syms.size());
  std::vector<cd> AtA(size_t(kNg) * kNg, cd(0)), Atr(kNg, cd(0));
  std::vector<std::pair<int, cd>> row;
  long neq = 0;
  std::vector<std::vector<std::pair<int, cd>>> rows;
  std::vector<cd> rhs;
  for (long n = 2 * ka + base + kG; n <= 2 * (kb - 1) + base - kG; ++n) {
    if (n < 0 || n >= long(r.size())) continue;
    row.clear();
    bool good = true;
    for (int i = 0; i < kNg && good; ++i) {
      long t = n - base - (i - kG);  // = 2k
      if (t & 1) continue;
      long kk = t / 2;
      if (kk < ka || kk >= kb) {
        good = false;
        break;
      }
      size_t idx = size_t(kk - ka);
      if (!valid[idx]) {
        good = false;
        break;
      }
      row.emplace_back(i, syms[idx]);
    }
    if (!good) continue;
    cd rv(r[size_t(n)]);
    for (auto& a : row) {
      Atr[size_t(a.first)] += std::conj(a.second) * rv;
      for (auto& b2 : row) AtA[size_t(a.first) * kNg + b2.first] += std::conj(a.second) * b2.second;
    }
    rows.push_back(row);
    rhs.push_back(rv);
    ++neq;
  }
  if (neq < 8) return out;
  const double mu = prior && prior->ok ? 2.0 : 0.05;
  std::vector<cd> pg = prior && prior->ok ? cir_at_base(*prior, base) : std::vector<cd>(kNg, cd(0));
  for (int i = 0; i < kNg; ++i) {
    AtA[size_t(i) * kNg + i] += mu;
    Atr[size_t(i)] += mu * pg[size_t(i)];
  }
  std::vector<cd> A2 = AtA, x = Atr;
  if (!solve_hpd(A2, x, kNg)) return out;
  out.g = x;
  double res = 0;
  for (size_t e = 0; e < rows.size(); ++e) {
    cd p(0);
    for (auto& a : rows[e]) p += a.second * x[size_t(a.first)];
    res += std::norm(rhs[e] - p);
  }
  double dof = double(neq) - 0.7 * kNg;
  out.nvar = std::max(res / std::max(dof, 4.0), 1e-5);
  if (prior && prior->ok && neq < kNg) out.nvar = std::max(out.nvar, prior->nvar);
  out.ok = true;
  return out;
}

// Normalised autocorrelation of the matched-filter output noise at T/2 lags.
const std::vector<double>& mf_noise_acf() {
  static std::vector<double> acf = [] {
    auto h = rrc_taps(kSps, 0.35, 8);
    std::vector<double> a(kNf + 1, 0.0);
    double e0 = 0;
    for (float v : h) e0 += double(v) * v;
    for (int l = 0; l <= kNf; ++l) {
      double acc = 0;
      for (size_t i = 0; i + size_t(2 * l) < h.size(); ++i) acc += double(h[i]) * h[i + size_t(2 * l)];
      a[size_t(l)] = acc / e0;
    }
    return a;
  }();
  return acf;
}

struct DfeDesign {
  std::vector<cd> f;   // kNf FFE taps (applied as f^H r)
  std::vector<cd> b;   // kNb feedback taps (b[m-1] multiplies s_{k-m})
  double beta = 0;     // f^H c_0 (bias), sigma2 of the unbiased output = (1-beta)/beta
  bool ok = false;
};

DfeDesign design_dfe(const std::vector<cd>& g, double nvar) {
  DfeDesign d;
  // column for symbol k-m: c_m[dd] = g[dd + 2m] (dd in -kD..kD)
  auto col = [&](int m, std::vector<cd>& c) {
    c.assign(kNf, cd(0));
    for (int i = 0; i < kNf; ++i) {
      int o = (i - kD) + 2 * m;
      if (o >= -kG && o <= kG) c[size_t(i)] = g[size_t(o + kG)];
    }
  };
  const auto& acf = mf_noise_acf();
  std::vector<cd> R(size_t(kNf) * kNf, cd(0));
  for (int i = 0; i < kNf; ++i)
    for (int j = 0; j < kNf; ++j) {
      int l = std::abs(i - j);
      R[size_t(i) * kNf + j] = cd(nvar * (l < int(acf.size()) ? acf[size_t(l)] : 0.0));
    }
  // Both the signal and the matched-filtered noise are band-limited at T/2 sampling, so R is
  // nearly singular out of band and the exact solution puts large taps there, which amplify
  // anything the model misses. A white floor keeps the taps small out of band.
  for (int i = 0; i < kNf; ++i) R[size_t(i) * kNf + i] += cd(0.1 * nvar + 1e-4);
  std::vector<cd> c;
  const int mlo = -((kG + kD) / 2) - 1;
  for (int m = mlo; m <= 0; ++m) {  // current and future symbols are interference/target
    col(m, c);
    for (int i = 0; i < kNf; ++i) {
      if (c[size_t(i)] == cd(0)) continue;
      for (int j = 0; j < kNf; ++j) R[size_t(i) * kNf + j] += c[size_t(i)] * std::conj(c[size_t(j)]);
    }
  }
  std::vector<cd> c0;
  col(0, c0);
  std::vector<cd> f = c0;
  if (!solve_hpd(R, f, kNf)) return d;
  cd bt(0);
  for (int i = 0; i < kNf; ++i) bt += std::conj(f[size_t(i)]) * c0[size_t(i)];
  d.beta = std::min(std::max(bt.real(), 1e-4), 0.99999);
  d.f = f;
  d.b.assign(kNb, cd(0));
  for (int m = 1; m <= kNb; ++m) {
    col(m, c);
    cd v(0);
    for (int i = 0; i < kNf; ++i) v += std::conj(f[size_t(i)]) * c[size_t(i)];
    d.b[size_t(m - 1)] = v;
  }
  d.ok = true;
  return d;
}

// Interpolate between two CIRs (both re-expressed on `base`), following their common rotation.
std::vector<cd> cir_interp(const Cir& a, const Cir& b, int base, double t) {
  auto ga = cir_at_base(a, base), gb = cir_at_base(b, base);
  cd x(0);
  for (int i = 0; i < kNg; ++i) x += gb[size_t(i)] * std::conj(ga[size_t(i)]);
  double th = std::arg(x);
  std::vector<cd> g(kNg);
  cd rb = std::polar(1.0, -th), rt = std::polar(1.0, th * t);
  for (int i = 0; i < kNg; ++i) g[size_t(i)] = ((1 - t) * ga[size_t(i)] + t * gb[size_t(i)] * rb) * rt;
  return g;
}

// 4-point Lagrange interpolation of the CIR at symbol position kq from estimates p0..p3 (any may be
// missing: falls back to the rotation-following linear interpolation between p1 and p2).
std::vector<cd> cir_at(const std::vector<Cir>& est, size_t j, int base, double kq) {
  const Cir& a = est[j];
  const Cir& b = est[j + 1];
  // across a gap in the recording the estimates sit on timing bases far apart; only the two nearest
  // are then on this frame's base
  auto near = [&](const Cir& c) { return std::abs(c.base - base) <= kG / 2; };
  bool cubic = j >= 1 && j + 2 < est.size() && est[j - 1].ok && est[j + 2].ok && near(est[j - 1]) && near(a) &&
               near(b) && near(est[j + 2]);
  if (!cubic) {
    double t = (b.kc > a.kc) ? (kq - a.kc) / (b.kc - a.kc) : 0.5;
    return cir_interp(a, b, base, std::min(1.0, std::max(0.0, t)));
  }
  const Cir* c[4] = {&est[j - 1], &a, &b, &est[j + 2]};
  std::vector<cd> g(kNg, cd(0));
  for (int i = 0; i < 4; ++i) {
    double w = 1;
    for (int q = 0; q < 4; ++q)
      if (q != i) w *= (kq - c[q]->kc) / (c[i]->kc - c[q]->kc);
    auto gi = cir_at_base(*c[i], base);
    for (int t = 0; t < kNg; ++t) g[size_t(t)] += w * gi[size_t(t)];
  }
  return g;
}

// Each equalizer pass stays two frames behind its input: cubic interpolation
// for frame j uses the CIR at j+2, which uses decisions from frame j+2.
class SecondPass {
 public:
  SecondPass(const std::vector<cf>& r_, const Mode& m, long sync, int base, bool debug, bool cubic)
      : r(r_), rate(m.rate), k_sync(sync), base0(base), dbg(debug), cubic_ok(cubic) {
    auto sy = psk_seq(std::vector<uint8_t>(kSyncSyms.begin(), kSyncSyms.end()));
    auto mb = psk_seq(mode_block(m));
    pre = sy;
    pre.insert(pre.end(), mb.begin(), mb.end());
    for (size_t i = 0; i < pre.size(); ++i) hat[k_sync + long(i)] = pre[i];
  }

  void append(const FrameRec& frame) {
    frames.push_back(frame);
    const size_t n = frames.size();
    estimate(n - 1);
    if (n >= 3) equalize(n - 3);
  }

  size_t available() const { return finished ? frames.size() : frames.size() - std::min(size_t(2), frames.size()); }

  void finish() {
    const size_t from = available();
    if (!frames.empty()) estimate(frames.size());
    for (size_t j = from; j < frames.size(); ++j) equalize(j);
    finished = true;
  }

  std::vector<FrameRec> frames;

 private:
  void estimate(size_t p) {
    const size_t F = frames.size();
    const long ext = 32;
    auto window = [&](long ka, long kb, const std::vector<std::pair<long, const std::vector<cd>*>>& known,
                      std::vector<cd>& syms, std::vector<uint8_t>& valid) {
      syms.assign(size_t(kb - ka), cd(0));
      valid.assign(size_t(kb - ka), 0);
      for (auto& kn : known) {
        for (size_t i = 0; i < kn.second->size(); ++i) {
          long kk = kn.first + long(i);
          if (kk >= ka && kk < kb) {
            syms[size_t(kk - ka)] = (*kn.second)[i];
            valid[size_t(kk - ka)] = 1;
          }
        }
      }
    };
    est.emplace_back();
    long ka, kb;
    std::vector<std::pair<long, const std::vector<cd>*>> known;
    int base;
    if (p == 0) {
      long kend = k_sync + long(pre.size());
      ka = kend - 80;
      kb = kend + ext;
      known.push_back({k_sync, &pre});
      base = base0;
    } else {
      const FrameRec& fr = frames[p - 1];
      ka = fr.pk - ext;
      kb = fr.pk + long(fr.probe.size()) + ext;
      known.push_back({fr.pk, &fr.probe});
      base = (p < F) ? frames[p].base : fr.pbase;
      if (!fr.lost) known.push_back({fr.k0, &fr.dec});
    }
    if (p < F && !frames[p].lost) known.push_back({frames[p].k0, &frames[p].dec});
    std::vector<cd> syms;
    std::vector<uint8_t> valid;
    window(ka, kb, known, syms, valid);
    // the known block itself must count even if a neighbouring frame was dropped
    // no prior across a gap in the recording: re-expressed on the new base it would be all zeros
    const Cir* prior = (p > 0 && est[p - 1].ok && std::abs(est[p - 1].base - base) <= kG / 2) ? &est[p - 1] : nullptr;
    long kc = (p == 0) ? (k_sync + long(pre.size()) - 16) : (frames[p - 1].pk + long(frames[p - 1].probe.size()) / 2);
    est[p] = estimate_cir(r, base, ka, syms, valid, prior, double(kc));
    if (!est[p].ok && prior) {
      est[p] = *prior;
      est[p].kc = double(kc);
    }
    if (dbg && est[p].ok) {
      double e = 0;
      for (auto& v : est[p].g) e += std::norm(v);
      std::fprintf(stderr, "cir %zu base %d energy %.3f nvar %.5f\n", p, base, e, est[p].nvar);
    }
  }

  void equalize(size_t j) {
    FrameRec& fr = frames[j];
    hat.erase(hat.begin(), hat.lower_bound(fr.k0 - kNb));
    if (j > 0) {
      const FrameRec& pf = frames[j - 1];
      for (size_t i = 0; i < pf.probe.size(); ++i) hat[pf.pk + long(i)] = pf.probe[i];
    }
    const Cir& a = est[j];
    const Cir& b = est[j + 1];
    if (!a.ok || !b.ok || fr.slipped) return;  // keep the first-pass output
    double amse = 0;
    for (int s2i = 0; s2i < kDataLen; ++s2i) amse += std::norm(fr.y[size_t(s2i)] - fr.dec[size_t(s2i)]) / kDataLen;
    if (dbg && j < 4) std::fprintf(stderr, "A frame %zu dd-mse %.5f\n", j, amse);
    if (dbg && j == 0) {
      // model residual over the data with first-pass decisions, using the interpolated CIR
      std::map<long, cd> tru = hat;
      for (int s2i = 0; s2i < kDataLen; ++s2i) tru[fr.k0 + s2i] = fr.dec[size_t(s2i)];
      for (size_t i = 0; i < fr.probe.size(); ++i) tru[fr.pk + long(i)] = fr.probe[i];
      std::fprintf(stderr, "model residual per segment:");
      for (int s0 = 0; s0 < kDataLen; s0 += kSegLen) {
        double kcen = double(fr.k0 + s0) + kSegLen / 2.0;
        double t = (b.kc > a.kc) ? (kcen - a.kc) / (b.kc - a.kc) : 0.5;
        t = std::min(1.0, std::max(0.0, t));
        auto g = cir_interp(a, b, fr.base, t);
        double res = 0;
        int cnt = 0;
        for (int s = s0; s < s0 + kSegLen; ++s)
          for (int ph = 0; ph < 2; ++ph) {
            long n = 2 * (fr.k0 + s) + fr.base + ph;
            cd pred(0);
            for (int i = 0; i < kNg; ++i) {
              long tt = n - fr.base - (i - kG);
              if (tt & 1) continue;
              auto it = tru.find(tt / 2);
              if (it != tru.end()) pred += g[size_t(i)] * it->second;
            }
            res += std::norm(cd(r[size_t(n)]) - pred);
            ++cnt;
          }
        std::fprintf(stderr, " %.5f", res / cnt);
      }
      std::fprintf(stderr, "  (t0=%.2f)\n", (double(fr.k0) - a.kc) / (b.kc - a.kc));
    }
    fr.s2.assign(kDataLen, 1.f);
    double s2sum = 0;
    std::vector<double> segmse(kDataLen / kSegLen + 1, 0.0);
    for (int s0 = 0; s0 < kDataLen; s0 += kSegLen) {
      double kcen = double(fr.k0 + s0) + kSegLen / 2.0;
      double t = (b.kc > a.kc) ? (kcen - a.kc) / (b.kc - a.kc) : 0.5;
      t = std::min(1.0, std::max(0.0, t));
      auto g = cubic_ok ? cir_at(est, j, fr.base, kcen) : cir_interp(a, b, fr.base, t);
      double nv = (1 - t) * a.nvar + t * b.nvar;
      DfeDesign dz = design_dfe(g, nv);
      if (!dz.ok) continue;
      double sig2 = (1 - dz.beta) / dz.beta;
      for (int s = s0; s < std::min(kDataLen, s0 + kSegLen); ++s) {
        long kk = fr.k0 + s;
        long c = 2 * kk + fr.base;
        cd z(0);
        for (int i = 0; i < kNf; ++i) {
          long idx = c + (i - kD);
          if (idx >= 0 && idx < long(r.size())) z += std::conj(dz.f[size_t(i)]) * cd(r[size_t(idx)]);
        }
        for (int mm = 1; mm <= kNb; ++mm) {
          auto it = hat.find(kk - mm);
          if (it != hat.end()) z -= dz.b[size_t(mm - 1)] * it->second;
        }
        cd y = z / dz.beta;
        fr.y[size_t(s)] = y;
        fr.s2[size_t(s)] = float(sig2);
        hat[kk] = decide(rate, y, -1);
        fr.dec[size_t(s)] = hat[kk];  // for the next iteration's channel estimates
        s2sum += sig2;
        if (dbg && j == 0) segmse[size_t(s0 / kSegLen)] += std::norm(y - hat[kk]) / kSegLen;
      }
    }
    fr.sigma2 = s2sum / kDataLen;
    fr.lost = fr.sigma2 > 0.5;
    if (dbg && j == 0) {
      std::fprintf(stderr, "B frame 0 segment mse:");
      for (double v : segmse) std::fprintf(stderr, " %.5f", v);
      std::fprintf(stderr, "\n");
    }
    if (dbg && j < 4) {
      double mse = 0, mseA = 0;
      for (int s2i = 0; s2i < kDataLen; ++s2i) {
        mse += std::norm(fr.y[size_t(s2i)] - decide(rate, fr.y[size_t(s2i)], -1));
        mseA += std::norm(fr.dec[size_t(s2i)] - decide(rate, fr.y[size_t(s2i)], -1)) > 1e-9 ? 1 : 0;
      }
      std::fprintf(stderr, "B frame %zu dd-mse %.5f predicted %.5f decisions differing from A %.0f\n", j, mse / kDataLen, fr.sigma2, mseA);
    }
  }

  const std::vector<cf>& r;
  Rate rate;
  long k_sync;
  int base0;
  bool dbg, cubic_ok;
  bool finished = false;
  std::vector<cd> pre;
  std::vector<Cir> est;
  std::map<long, cd> hat;
};

// Share of the input energy over one block of known symbols that a short least-squares channel
// (13 taps at T/2, +-3 symbols) explains. It does not depend on the adaptive equalizer, so it tells
// a burst the equalizer has lost apart from a burst that has ended. Noise alone gives about 0.26
// (13 unknowns over about 50 equations); a probe at 0 dB SNR about 0.6.
double probe_fit(const std::vector<cf>& r, long pk, int base, const std::vector<cd>& known,
                 std::vector<cd>* taps = nullptr) {
  constexpr int G = 6, Ng = 2 * G + 1;
  const long kb = pk + long(known.size());
  std::vector<cd> AtA(size_t(Ng) * Ng, cd(0)), Atr(Ng, cd(0));
  std::vector<std::vector<std::pair<int, cd>>> rows;
  std::vector<cd> rhs;
  double tot = 0;
  for (long n = 2 * pk + base + G; n <= 2 * (kb - 1) + base - G; ++n) {
    if (n < 0 || n >= long(r.size())) continue;
    std::vector<std::pair<int, cd>> row;
    for (int i = 0; i < Ng; ++i) {
      long t = n - base - (i - G);
      if (t & 1) continue;
      long kk = t / 2;
      if (kk < pk || kk >= kb) continue;
      row.emplace_back(i, known[size_t(kk - pk)]);
    }
    cd rv(r[size_t(n)]);
    for (auto& a : row) {
      Atr[size_t(a.first)] += std::conj(a.second) * rv;
      for (auto& b : row) AtA[size_t(a.first) * Ng + b.first] += std::conj(a.second) * b.second;
    }
    rows.push_back(std::move(row));
    rhs.push_back(rv);
    tot += std::norm(rv);
  }
  if (rows.size() < size_t(2 * Ng) || tot <= 0) return 0;
  for (int i = 0; i < Ng; ++i) AtA[size_t(i) * Ng + i] += 1e-6 * tot / double(rows.size());
  if (!solve_hpd(AtA, Atr, Ng)) return 0;
  double res = 0;
  for (size_t e = 0; e < rows.size(); ++e) {
    cd pr(0);
    for (auto& a : rows[e]) pr += a.second * Atr[size_t(a.first)];
    res += std::norm(rhs[e] - pr);
  }
  if (taps) *taps = Atr;
  return std::max(0.0, 1.0 - res / tot);
}

// How well a known channel (13 taps at T/2, as probe_fit returns them for timing `gbase`) explains the
// known symbols at pk on timing `base`, up to one complex gain: returns the normalised match (1 = all
// of the input) and the gain in *gain. One unknown instead of 13, so it is sharp in timing.
double template_fit(const std::vector<cf>& r, long pk, int base, const std::vector<cd>& known,
                    const std::vector<cd>& g, cd* gain) {
  constexpr int G = 6, Ng = 2 * G + 1;
  const long kb = pk + long(known.size());
  cd pr(0);
  double pp = 0, rr = 0;
  for (long n = 2 * pk + base + G; n <= 2 * (kb - 1) + base - G; ++n) {
    if (n < 0 || n >= long(r.size())) continue;
    cd pred(0);
    for (int i = 0; i < Ng && i < int(g.size()); ++i) {
      long t = n - base - (i - G);
      if (t & 1) continue;
      long kk = t / 2;
      if (kk < pk || kk >= kb) continue;
      pred += g[size_t(i)] * known[size_t(kk - pk)];
    }
    cd rv(r[size_t(n)]);
    pr += std::conj(pred) * rv;
    pp += std::norm(pred);
    rr += std::norm(rv);
  }
  if (pp <= 0 || rr <= 0) return 0;
  if (gain) *gain = pr / pp;
  return std::norm(pr) / (pp * rr);
}

// A gap in the recording: samples lost (or added) between two probes move every later probe by the
// same whole number of T/2 samples, which the adaptive equalizer cannot follow (its span is +-10).
// When the probe at pk is not at the frame timing `base` and neither is the next one, look for it
// within +-max_syms symbols and return the move in T/2 samples; 0 when there is none, or when the
// next probe is not at the same place too. Moves within +-20 T/2 are left to the equalizer: a path
// can lie up to kG (14) T/2 from the timing reference and the short fit below reaches 6 either side
// of where it is put, so within that a fade of one path looks like a move (on the CCIR poor channel,
// 2 ms between paths, +-12 took fades for moves of 13 T/2).
int find_slip(const std::vector<cf>& r, long pk, int base, bool is_super, int max_syms) {
  static const std::vector<cd> p31 = probe_seq(+1);  // the fit takes any phase: + and - alike
  constexpr double kAbsent = 0.45, kPresent = 0.6;    // noise alone fits about 0.26
  constexpr int kNear = kG + 6;
  if (probe_fit(r, pk, base, p31) >= kAbsent) return 0;
  const long pk2 = pk + (is_super ? kModeBlockLen : kProbeLen) + kDataLen;
  if (probe_fit(r, pk2, base, p31) >= kAbsent) return 0;
  // whole symbols first (the 13-tap fit covers +-1 T/2 either way), then the T/2 step
  int best = 0;
  double bf = kPresent;
  for (int d = -2 * max_syms; d <= 2 * max_syms; d += 2) {
    if (std::abs(d) <= kNear) continue;
    double f = probe_fit(r, pk, base + d, p31);
    if (f > bf) {
      bf = f;
      best = d;
    }
  }
  if (!best) return 0;
  for (int d = best - 1; d <= best + 1; d += 2) {
    double f = probe_fit(r, pk, base + d, p31);
    if (f > bf) {
      bf = f;
      best = d;
    }
  }
  return probe_fit(r, pk2, base + best, p31) >= kPresent ? best : 0;
}

struct KnownSpan {
  long pk = 0;            // symbol index of the first known symbol
  int base = 0;           // timing it was received on
  std::vector<cd> known;  // the symbols (31: a probe)
};

// Re-equalize a frame a gap in the recording runs through, given an equalizer from before the gap
// (its phase is for symbol e_in_k) and the move the search found (T/2 samples). Before the gap the
// data symbols sit at the old timing, after it at the new. The frame is equalized at both, with the
// taps frozen (the ones learned inside the frame learned the gap); decode_block later puts the gap
// where the code fits best and erases the symbols it took and those whose equalizer span reaches
// across it. *out gets the equalizer at the end of the frame on the new timing.
//
// A gap also turns the carrier: D seconds of lost samples rotate the baseband by 2 pi 1800 D, and the
// part of D finer than T/2 is not known. The short fit that found the move is flat over a few T/2,
// and a frozen fractionally spaced equalizer is not (T8 3200L: the search said 99; the 48 symbols lost
// are 96). Both are settled with the channel fitted on a probe before the gap as a template, slid
// over the probe after it: the best match gives the move, its gain the turn. `slip` comes back as
// settled.
//
// The move is taken only when the template fits its own probe (>= 0.6) and matches the new one
// (>= 0.5); otherwise this returns false and changes nothing. *cut_in_last_probe says the probe just
// before the frame fits badly where the one before it fits well: the cut is in that probe.
bool resync_frame(const Eq& e_in, long e_in_k, const std::vector<cf>& r, FrameRec& fr, Rate rate, int& slip,
                  const std::vector<KnownSpan>& before, const std::vector<cd>& known_new, Eq* out,
                  bool* cut_in_last_probe) {
  // e_in's phase is for symbol e_in_k; bring it to the start of this frame
  Eq e0 = e_in;
  e0.phase += e0.freq * double(fr.k0 - e_in_k);
  // feedback history: the known symbols just before the frame, whatever timing they arrived on
  if (!before.empty())
    for (int i = 0; i < e0.nb && i < int(before[0].known.size()); ++i)
      e0.past[size_t(i)] = before[0].known[before[0].known.size() - 1 - size_t(i)];
  Eq a = e0, b = e0;
  {
    // the channel on a probe before the gap, at the old timing, slid over the probe after it. A cut
    // can fall inside the probe just before the frame: the probe that fits best is the template.
    std::vector<cd> g_old;
    long p_t = 0;
    double self = 0;
    std::vector<double> fits;
    for (const auto& kn : before) {
      std::vector<cd> g;
      double f = probe_fit(r, kn.pk, kn.base, kn.known, &g);
      fits.push_back(f);
      if (f > self) {
        self = f;
        g_old = g;
        p_t = kn.pk;
      }
    }
    const long pk_new = fr.k0 + kDataLen;
    if (self < 0.6) return false;
    *cut_in_last_probe = fits.size() >= 2 && fits[0] < 0.6 && fits[1] >= 0.6;
    {
      double bs = -1;
      cd bg(1);
      int bd = slip;
      for (int d = slip - 8; d <= slip + 8; ++d) {
        cd gn;
        double sc = template_fit(r, pk_new, e0.off + d, known_new, g_old, &gn);
        if (sc > bs) {
          bs = sc;
          bg = gn;
          bd = d;
        }
      }
      if (std::getenv("APPC_DEBUG"))
        std::fprintf(stderr, "resync: move %d T/2 (search said %d), template fit %.3f, match %.3f, turn %.3f rad\n", bd, slip,
                     self, bs, std::arg(bg));
      if (bs < 0.5) return false;
      slip = bd;
      // less the turn the phase loop would have made anyway between the two
      b.phase += std::arg(bg) - e0.freq * double(pk_new - p_t);
    }
  }
  b.off += slip;
  const int lost = std::max(0, int(std::lround(-slip / 2.0)));  // symbols the recording does not hold
  std::vector<cd> u, ya(kDataLen), yb(kDataLen), da(kDataLen), db(kDataLen);
  std::vector<double> ca(kDataLen + 1, 0.0), cb(kDataLen + 1, 0.0);  // cumulative decision error
  auto run = [&](Eq& e, std::vector<cd>& ys, std::vector<cd>& ds, std::vector<double>& cum) {
    for (int s = 0; s < kDataLen; ++s) {
      e.regressor(r, fr.k0 + s, u);
      cd y = e.output(u);
      cd d = decide(rate, y, -1);
      e.update(u, y, d, false);  // taps frozen
      e.phase += e.freq;         // the phase loop still turns at the rate it had
      ys[size_t(s)] = y;
      ds[size_t(s)] = d;
      cum[size_t(s) + 1] = cum[size_t(s)] + std::min(std::norm(y - d), 1.0);
    }
  };
  run(a, ya, da, ca);
  run(b, yb, db, cb);
  int g = 0;
  double bc = 1e30;
  for (int t = 0; t + lost <= kDataLen; ++t) {
    double c = ca[size_t(t)] + (cb[kDataLen] - cb[size_t(t + lost)]);
    if (c < bc) {
      bc = c;
      g = t;
    }
  }
  fr.ya = ya;
  fr.yb = yb;
  fr.da = da;
  fr.db = db;
  fr.gap_lost = lost;
  fr.gap_before = e0.pre / 2 + 1;                                 // symbols whose FFE window reaches past the gap
  fr.gap_after = std::max(e0.nf - e0.pre, 2 * e0.nb) / 2 + 1;     // FFE window, and feedback on old decisions
  // first guess only (decisions fit at both timings); decode_block settles it from the code
  place_gap(fr, g);
  fr.lost = true;     // its decisions do not go into the second pass's channel estimates
  fr.slipped = true;  // and the second pass keeps this output
  *out = b;
  return true;
}

int count_erased(const std::vector<FrameRec>& frames, size_t f0, int fpb) {
  int n = 0;
  for (int i = 0; i < fpb && f0 + size_t(i) < frames.size(); ++i)
    for (uint8_t e : frames[f0 + size_t(i)].erased) n += e;
  return n;
}

// Are the mini-probes of a burst where a detection's timing puts them? The channel is fitted on the
// 184 sync symbols, then each of the first `nprobes` mini-probes is matched against it with one
// complex gain (template_fit), best of +-2 T/2 for clock drift. Returns the mean match. One unknown per
// probe, so noise barely fits it, where the differential sync metric of noise reaches that of a burst
// at 2-3 dB (docs/RESULTS.md, "Detection below the sync threshold").
double probe_presence(const std::vector<cf>& r, long k_sync, int base, int nprobes,
                      const Mode* header_mode = nullptr, double min_header = 0) {
  if (!nprobes) return 0;
  static const std::vector<cd> sync = psk_seq(std::vector<uint8_t>(kSyncSyms.begin(), kSyncSyms.end()));
  static const std::vector<cd> p31 = probe_seq(+1);  // the gain takes the sign
  std::vector<cd> g;
  if (probe_fit(r, k_sync, base, sync, &g) <= 0) return 0;
  if (header_mode) {
    const auto header = psk_seq(mode_block(*header_mode));
    double best = 0;
    for (int d = -2; d <= 2; ++d)
      best = std::max(best, template_fit(r, k_sync + kSyncLen, base + d, header, g, nullptr));
    if (best < min_header) return 0;
  }
  double sum = 0;
  for (int j = 1; j <= nprobes; ++j) {
    const long pk = k_sync + kSyncLen + kModeBlockLen + long(j) * kDataLen + long(j - 1) * kProbeLen;
    double best = 0;
    for (int d = -2; d <= 2; ++d) best = std::max(best, template_fit(r, pk, base + d, p31, g, nullptr));
    sum += best;
  }
  return sum / nprobes;
}

struct Detection {
  long n = 0;       // 4-sps index of first sync symbol
  double metric = 0;
  double freq = 0;  // Hz
};

// Matched-filtered samples. Only the stream reader appends to the buffer.
using ReadBaseband = std::function<bool(std::vector<cf>&)>;

std::vector<Detection> find_detections(const std::vector<cf>& bb, long begin, long end,
                                       const std::vector<cf>& wdiff, const RxConfig& cfg) {
  const long L = long(kSyncLen - 1) * kSps;
  const long win = 40 * kSps;
  const long left = std::max(0L, begin - win);
  const long N = std::min(long(bb.size()) - left, end - left + win + L);
  if (N <= L) return {};
  std::vector<cf> d(N, cf(0));
  for (long n = 0; n + kSps < N; ++n) d[n] = bb[left + n + kSps] * std::conj(bb[left + n]);
  std::vector<double> pref(N + 1, 0.0);  // stride-4 prefix sums of |d|^2
  for (long n = 0; n < N; ++n) pref[n + 1] = std::norm(d[n]) + (n >= kSps ? pref[n + 1 - kSps] : 0.0);
  auto energy = [&](long n) {
    long last = n + L - kSps;
    double hi = pref[last + 1];
    double lo = (n >= kSps) ? pref[n - kSps + 1] : 0.0;
    return hi - lo;
  };
  std::vector<float> metric(N, 0.f);
  std::vector<cf> cval(N, cf(0));
  for (long n = 0; n + L < N; ++n) {
    cf acc(0);
    const cf* dp = &d[n];
    for (int k = 0; k < kSyncLen - 1; ++k) acc += dp[k * kSps] * wdiff[k];
    double e = energy(n);
    cval[n] = acc;
    // Cauchy-Schwarz normalisation: 1.0 only when every term lines up with the reference
    metric[n] = e > 1e-20 ? float(std::abs(acc) / std::sqrt(e * double(kSyncLen - 1))) : 0.f;
  }
  std::vector<Detection> dets;
  for (long n = begin - left; n < end - left && n + L < N; ++n) {
    if (metric[n] < std::min(cfg.detect_threshold, cfg.detect_floor)) continue;
    bool peak = true;
    for (long j = std::max(0L, n - win); j <= std::min(N - 1, n + win) && peak; ++j)
      if (metric[j] > metric[n] || (metric[j] == metric[n] && j < n)) peak = false;
    if (!peak) continue;
    Detection dt;
    dt.n = left + n;
    dt.metric = metric[n];
    dt.freq = std::arg(cval[n]) * kSymbolRate / (2 * kPi);
    if (std::fabs(dt.freq) > cfg.max_freq_offset_hz) continue;
    dets.push_back(dt);
  }

  return dets;
}

void decode_baseband(std::vector<cf> bb, const ReadBaseband& read, double rate,
                     const RxConfig& cfg, const BurstSink& emit) {
  bool eof = !read;
  auto ensure = [&](long need) {
    while (long(bb.size()) < need && !eof) eof = !read(bb);
    return long(bb.size());
  };
  if (ensure(2000) < 2000) return;
  std::vector<cf> sync(kSyncLen), wdiff(kSyncLen - 1);
  for (int i = 0; i < kSyncLen; ++i) sync[i] = psk8(kSyncSyms[i]);
  for (int i = 1; i < kSyncLen; ++i) wdiff[i - 1] = std::conj(sync[i] * std::conj(sync[i - 1]));
  static const bool dbg = std::getenv("APPC_DEBUG") != nullptr;
  const long lookahead = long(kSyncLen - 1 + 40) * kSps;
  long scan = 0, busy_until = 0, origin = 0;
  size_t index = 0;
  bool after_eom = false;
  std::vector<Detection> dets;
  size_t candidate = 0;
  while (read || index < size_t(cfg.max_bursts)) {
    if (candidate == dets.size()) {
      scan = std::max(scan, busy_until);
      // Keep the peak window and enough pre-sync samples for channel and timing fit.
      if (read && scan >= 2 * long(kFs)) {
        const long discard = std::min(scan - 128 * kSps, long(bb.size())) / kSps * kSps;
        bb.erase(bb.begin(), bb.begin() + discard);
        origin += discard;
        scan -= discard;
        busy_until -= discard;
      }
      const long target = read ? scan + long(kFs) / 4 : long(bb.size());
      const long end = std::min(target, ensure(target + lookahead) - long(kSyncLen - 1) * kSps);
      if (end <= scan) break;
      dets = find_detections(bb, scan, end, wdiff, cfg);
      scan = end;
      candidate = 0;
      continue;
    }
    const Detection dt = dets[candidate++];
    if (dt.n < busy_until) continue;
    if (dbg) std::fprintf(stderr, "det n=%ld metric=%.3f f=%.2f\n", origin + dt.n, dt.metric, dt.freq);
    ensure(dt.n + long(kSyncLen + kModeBlockLen + 96) * kSps);

    // ---- refine timing and frequency coherently ----
    double f = dt.freq;
    long n0 = dt.n;
    auto coh = [&](long n, double fhz, cd* halfA, cd* halfB) {
      cd A(0), B(0);
      for (int k = 0; k < kSyncLen; ++k) {
        long idx = n + long(k) * kSps;
        if (idx < 0 || idx >= long(bb.size())) continue;
        cd v = cd(bb[idx]) * std::polar(1.0, -2 * kPi * fhz * double(idx) / kFs) * std::conj(cd(sync[k]));
        (k < kSyncLen / 2 ? A : B) += v;
      }
      if (halfA) *halfA = A;
      if (halfB) *halfB = B;
      return std::abs(A + B);
    };
    // Multipath-tolerant refinement: for each trial frequency, correlate the sync at every lag a
    // channel of up to ~2.5 ms could put a path at, and sum the energy. A single-path template
    // fails when two paths of similar strength cancel near the band centre (the coherent sum then
    // nearly vanishes and its phase gives a wrong frequency).
    const long lag_lo = -12, lag_hi = 24;  // 4-sps samples around the detection
    auto lag_energy = [&](long n, double fhz, std::vector<cd>* cs) {
      double e = 0;
      if (cs) cs->clear();
      for (long lg = lag_lo; lg <= lag_hi; lg += 2) {
        cd A2, B2;
        coh(n + lg, fhz, &A2, &B2);
        cd c = A2 + B2;
        e += std::norm(c);
        if (cs) cs->push_back(c);
      }
      return e;
    };
    {
      double best = -1, bf = f;
      for (double df = -50; df <= 50; df += 2) {
        double e = lag_energy(n0, f + df, nullptr);
        if (e > best) {
          best = e;
          bf = f + df;
        }
      }
      double f2 = bf;
      for (double df = -2; df <= 2; df += 0.25) {
        double e = lag_energy(n0, bf + df, nullptr);
        if (e > best) {
          best = e;
          f2 = bf + df;
        }
      }
      f = f2;
    }
    std::vector<cd> cs;
    double etot = lag_energy(n0, f, &cs);
    {
      // reference timing: energy centroid of the channel (keeps every path inside the FFE span)
      double num = 0, den = 0;
      for (size_t i = 0; i < cs.size(); ++i) {
        double w = std::norm(cs[i]);
        num += w * double(lag_lo + 2 * long(i));
        den += w;
      }
      long c = den > 0 ? long(std::lround(num / den)) : 0;
      n0 += c;
    }
    cd A, B;
    coh(n0, f, &A, &B);
    double gain = std::sqrt(etot) / kSyncLen;  // rms amplitude of a unit symbol through the channel
    if (gain <= 1e-9) continue;
    double ph0 = std::arg(A + B);

    // ---- 2-sps stream from the first sync symbol, frequency/phase/gain corrected ----
    long start2 = n0 - 64 * kSps;  // keep some history before the preamble
    if (start2 < 0) start2 = n0 % 2;
    std::vector<cf> r;
    auto extend_r = [&](long upto) {  // fill r from start2 up to input sample `upto`
      upto = std::min(upto, ensure(upto));
      for (long idx = start2 + 2 * long(r.size()); idx < upto; idx += 2) {
        cd v = cd(bb[idx]) * std::polar(1.0 / gain, -2 * kPi * f * double(idx) / kFs - ph0);
        r.push_back(cf(v));
      }
    };
    const long k_sync = (n0 - start2) / kSps;  // symbol index of first sync symbol in r (2k = sample)
    // (n0 - start2) is a multiple of 2*... make sure sample index 2*k_sync == (n0-start2)/2
    long ref_off = (n0 - start2) / 2 - 2 * k_sync;  // 0 or 1 depending on parity
    if (after_eom) {
      extend_r(n0 + long(kSyncLen + kModeBlockLen + 64) * kSps);
    } else if (dt.metric < cfg.detect_threshold) {
      // under the sync threshold: only a burst whose probes are there. The check needs the preamble
      // and 12 frames only; the whole stream is built for the bursts that pass (a long recording
      // gives thousands of candidates under the threshold).
      extend_r(n0 + long(kSyncLen + kModeBlockLen + 13 * kFrameLen + 64) * kSps);
      const double pp = probe_presence(r, k_sync, int(ref_off), 12);
      if (dbg || std::getenv("APPC_PRESENCE"))
        std::fprintf(stderr, "presence n0=%ld metric=%.3f probes=%.4f\n", n0, dt.metric, pp);
      if (pp < cfg.probe_presence_min) continue;
    }
    if (!after_eom) extend_r(long(bb.size()));

    Mode override_mode;
    bool have_override = false;
  restart_burst:
    Eq eq;
    eq.init(cfg.ffe_pre, cfg.ffe_post, cfg.fb_taps, cfg.lambda, cfg.pll_alpha, cfg.pll_beta);
    eq.q = cfg.rls_q;
    eq.off = int(ref_off);
    long k = k_sync;
    // reference input power over the sync preamble, for the signal-lost test
    long slip_t2 = 0;  // T/2 samples the recording's timing has moved by at gaps in it
    auto span_pow = [&](long ks, long ke) {
      double acc = 0;
      long cnt = 0;
      for (long i = 2 * ks + slip_t2; i < 2 * ke + slip_t2 && i < long(r.size()); ++i, ++cnt)
        if (i >= 0) acc += std::norm(r[size_t(i)]);
      return cnt ? acc / double(cnt) : 0.0;
    };
    const double ref_pow = std::max(span_pow(k_sync, k_sync + kSyncLen), 1e-12);
    double esync = train(eq, r, k, psk_seq(std::vector<uint8_t>(kSyncSyms.begin(), kSyncSyms.end())));
    if (dbg) std::fprintf(stderr, "n0=%ld f=%.3f gain=%.3f off=%ld sync_mse=%.4f\n", n0, f, gain, ref_off, esync / kSyncLen);
    k += kSyncLen;
    // first 32 symbols of the mode block are fixed
    {
      std::vector<uint8_t> head(kProbePlus.begin(), kProbePlus.end());
      head.push_back(2);
      train(eq, r, k, psk_seq(head));
      k += 32;
    }
    // D0, D1, D2: pick the best of four candidates per 13-symbol block
    static const int barker[13] = {0, 4, 0, 4, 0, 0, 4, 4, 0, 0, 0, 0, 0};
    int dv[3];
    double dmargin = 1e30;
    for (int b = 0; b < 3; ++b) {
      double best = 1e30, second = 1e30;
      Eq beq;
      int bd = 0;
      for (int cand = 0; cand < 8; cand += 2) {
        Eq t = eq;
        std::vector<uint8_t> s(13);
        for (int i = 0; i < 13; ++i) s[i] = uint8_t((cand + barker[i]) & 7);
        double e = train(t, r, k, psk_seq(s));
        if (e < best) {
          second = best;
          best = e;
          beq = t;
          bd = cand;
        } else if (e < second) {
          second = e;
        }
      }
      dv[b] = bd;
      if (dbg) std::fprintf(stderr, "D%d=%d best=%.3f second=%.3f\n", b, bd, best, second);
      dmargin = std::min(dmargin, second - best);
      eq = beq;
      k += 13;
    }
    {
      std::vector<uint8_t> tail;
      tail.push_back(6);
      for (int i = 0; i < kProbeLen; ++i) tail.push_back(uint8_t((kProbePlus[i] + 4) & 7));
      double e = train(eq, r, k, psk_seq(tail));
      (void)e;
      k += 32;
    }
    auto inv_q = [](int s) { return s == 0 ? 0 : s == 2 ? 1 : s == 4 ? 3 : 2; };
    int rc = 0, ic = 0;
    for (int b = 0; b < 3; ++b) {
      int di = inv_q(dv[b]);
      rc = (rc << 1) | (di >> 1);
      ic = (ic << 1) | (di & 1);
    }
    Mode m;
    m.rate = Rate(rc);
    m.intlv = Intlv(ic);
    bool from_header = true;
    if (cfg.force_mode) {
      m = cfg.mode;
      from_header = false;
    } else if (have_override) {
      m = override_mode;  // header disagreed with the probes' mode code
      from_header = false;
    } else if (!mode_valid(m)) {
      // not a usable header: treat as a false detection
      continue;
    }

    Burst bu;
    bu.mode = m;
    bu.mode_from_header = from_header;
    bu.detect_metric = dt.metric;
    bu.freq_offset_hz = f;
    {
      double t_s = double(origin + n0) / kFs;
      bu.start_s = t_s;
      bu.start_sample = long(std::llround(t_s * rate));
    }

    // ---- data frames ----
    std::vector<FrameRec> frames;
    std::vector<uint8_t> all_bits;
    int locked = cfg.variant;  // -1 until chosen
    std::vector<std::vector<uint8_t>> uncoded_streams(3);
    if (after_eom && !have_override) {
      // A high sync peak alone cannot establish a new burst after a
      // completed message. Cross-check this header and its own early probes
      // against the channel fitted independently on this candidate's sync.
      // US and other short interleavers need only their first block. Near
      // EOF only count probes that are fully present.
      const int wanted = std::min(12, intlv_frames(m.intlv));
      const long header_end = n0 + long(kSyncLen + kModeBlockLen) * kSps;
      const long after_header = ensure(header_end + long(wanted * kFrameLen) * kSps) - header_end;
      const int available = int(std::max(0L, after_header) / (kFrameLen * kSps));
      const int nprobes = std::min({12, intlv_frames(m.intlv), available});
      extend_r(n0 + long(kSyncLen + kModeBlockLen + nprobes * kFrameLen + 4) * kSps);
      const double match = probe_presence(r, k_sync, int(ref_off), nprobes, &m, cfg.probe_presence_min);
      if (match < cfg.probe_presence_min) continue;
      extend_r(long(bb.size()));
    }

    const int fpb = intlv_frames(m.intlv);
    std::vector<SecondPass> passes;
    if (cfg.two_pass && m.rate != Rate::R12800)
      for (int it = 0; it < std::max(1, cfg.second_pass_iters); ++it)
        passes.emplace_back(r, m, k_sync, int(ref_off), dbg && it == 0, cfg.cubic_interp);
    auto advance_passes = [&](bool finish) {
      const std::vector<FrameRec>* input = &frames;
      size_t available = frames.size();
      for (auto& pass : passes) {
        while (pass.frames.size() < available) pass.append((*input)[pass.frames.size()]);
        if (finish) pass.finish();
        input = &pass.frames;
        available = pass.available();
      }
    };
    std::vector<BlockReport> blocksB;
    std::vector<uint8_t> bitsB;
    long eomB = -1;
    int vB = cfg.variant;
    auto decode_second_blocks = [&] {
      if (passes.empty()) return;
      auto& fb = passes.back().frames;
      const size_t nblk = passes.back().available() / size_t(fpb);
      for (size_t bi = blocksB.size(); bi < nblk && eomB < 0; ++bi) {
        size_t f0 = bi * size_t(fpb);
        BlockDecode bd;
        if (vB < 0) {
          std::vector<BlockDecode> all;
          for (int v = 0; v < kNumVariants; ++v) all.push_back(decode_block(m, fb, f0, v));
          vB = clear_variant(all);
          if (vB > 0 && bi > 0) {  // named late: decode the blocks before it again with it
            blocksB.clear();
            bitsB.clear();
            bi = size_t(-1);
            continue;
          }
          bd = std::move(all[size_t(vB >= 0 ? vB : 0)]);
        } else {
          bd = decode_block(m, fb, f0, vB);
        }
        BlockReport br;
        br.index = int(bi);
        double ssum = 0;
        for (int i = 0; i < fpb; ++i) ssum += fb[f0 + size_t(i)].sigma2;
        br.snr_db = 10 * std::log10(1.0 / std::max(ssum / fpb, 1e-6));
        br.raw_ber = bd.raw_ber;
        br.soft_ber = bd.soft_ber;
        br.reencode_errors = bd.errors;
        br.reencode_compared = bd.nbits;
        br.erased = count_erased(fb, f0, fpb);
        blocksB.push_back(br);
        long from = long(bitsB.size());
        bitsB.insert(bitsB.end(), bd.bits.begin(), bd.bits.end());
        long e = find_eom(bitsB, from);
        if (e >= 0) {
          eomB = e;
        }
      }
    };
    double prev_sigma2 = -1;
    int frame_in_super = 0;
    int bad_probes = 0, low_pow = 0;
    long eom_at = -1;
    std::string end_reason = "end_of_input";
    std::vector<cd> u;
    std::vector<int> obs_sign(size_t(kFramesPerSuper + 1), 0);
    const double dd_gate2 = std::pow(0.35 * decision_dmin(m.rate), 2);
    bool dd_frozen = false;
    double last_perr = 0;
    std::vector<double> probe_sig;  // sigma2 per probe
    bool pending_end = false;
    Eq eq_good;            // the equalizer after the last probe that trained well
    long eq_good_k = 0;    // the symbol it was left at
    bool have_good = false;

    for (;;) {
      // Slip detection confirms the timing with the following probe. Keep that
      // lookahead, including a possible reinserted preamble, before deciding.
      if (read) {
        long look = 2 * kFrameLen + kModeBlockLen + cfg.slip_search_syms + 32;
        extend_r(start2 + (k + look) * kSps + 2 * std::max(eq.off, 0));
      }
      if (k + kFrameLen + 12 >= long(r.size()) / 2) {
        end_reason = "end_of_input";
        break;
      }
      ++frame_in_super;
      FrameRec fr;
      fr.y.resize(kDataLen);
      fr.dec.resize(kDataLen);
      fr.k0 = k;
      fr.base = eq.off;
      fr.lost = dd_frozen;
      int qpar_scr_known = (locked >= 0 && m.rate == Rate::R3200);
      std::vector<uint8_t> scr_lock;
      if (qpar_scr_known) scr_lock = scrambler_frame(3, variant_scram(locked));
      const Eq eq_start = eq;  // for re-equalizing this frame if the recording has a gap in it
      for (int s = 0; s < kDataLen; ++s) {
        eq.regressor(r, k, u);
        cd y = eq.output(u);
        fr.y[s] = y;
        int par = qpar_scr_known ? (scr_lock[s] & 1) : -1;
        cd dd = decide(m.rate, y, par);
        fr.dec[s] = dd;
        // decision-directed adaptation only on decisions well inside their region, and not at all
        // while the last probe says the equalizer has lost the channel: wrong decisions would
        // undo what the probe training recovered
        bool rel = !dd_frozen && std::norm(y - dd) < dd_gate2;
        eq.update(u, y, dd, rel);
        ++k;
      }
      // probe (or mode block at the superframe boundary)
      std::vector<cd> known;
      bool is_super = (frame_in_super == kFramesPerSuper);
      if (cfg.slip_search_syms > 0) {
        int slip = find_slip(r, k, eq.off, is_super, cfg.slip_search_syms);
        if (slip != 0) {
          if (dbg) std::fprintf(stderr, "frame %d: gap in the recording, timing moves %d T/2\n", bu.frames + 1, slip);
          // the 31 symbols before every frame are a probe: a mini-probe, or the - probe that ends the
          // mode block (initial or reinserted)
          std::vector<KnownSpan> before;
          for (size_t back = 0; back < 2; ++back) {
            KnownSpan kn;
            if (frames.size() > back) {
              const FrameRec& pf = frames[frames.size() - 1 - back];
              kn.pk = pf.pk + long(pf.probe.size()) - kProbeLen;
              kn.base = pf.pbase;
              kn.known.assign(pf.probe.end() - kProbeLen, pf.probe.end());
            } else {
              kn.pk = k_sync + kSyncLen + kModeBlockLen - kProbeLen;  // the - probe ending the preamble
              kn.base = int(ref_off);
              kn.known = probe_seq(-1);
            }
            before.push_back(std::move(kn));
            if (frames.size() <= back) break;
          }
          // the taps as the last probe that trained well left them: a cut just before this frame
          // spoils the probe there and what the equalizer learned from it
          const bool prev_bad = last_perr > 0.25 && have_good;
          bool cut_in_probe = false;
          if (resync_frame(prev_bad ? eq_good : eq_start, prev_bad ? eq_good_k : fr.k0, r, fr, m.rate, slip, before,
                           probe_seq(is_super ? +1 : probe_sign(m, frame_in_super)), &eq, &cut_in_probe)) {
            ++bu.slips;
            slip_t2 += slip;
            if (cut_in_probe && frames.size() >= 2) {
              // that probe's error measured the cut, not the noise: the frame before it keeps the
              // noise the probe before it measured
              frames.back().sigma2 = frames[frames.size() - 2].sigma2;
              prev_sigma2 = frames.back().sigma2;
            }
          } else if (dbg) {
            std::fprintf(stderr, "  not taken: no channel to line it up with\n");
          }
        }
      }
      fr.pbase = eq.off;
      double perr;
      if (last_perr > 0.25) eq.reset_P();  // lost: let the probe pull the taps back quickly
      if (is_super) {
        // mini-probe 72 ("+") first: it is the quality reference for this frame. The remaining 72
        // symbols of the reinserted preamble only follow if the transmission continues.
        known = psk_seq(mode_block(m));
        std::vector<cd> mp72(known.begin(), known.begin() + kProbeLen), rest(known.begin() + kProbeLen, known.end());
        fr.pk = k;
        fr.probe = mp72;
        perr = train(eq, r, k, mp72) / double(kProbeLen);
        k += kProbeLen;
        Eq t = eq;
        double er = train(t, r, k, rest) / double(rest.size());
        if (er < 0.8) {
          eq = t;
          k += long(rest.size());
          fr.probe = known;
        } else {
          pending_end = true;  // burst ended after mini-probe 72
        }
        frame_in_super = 0;
      } else {
        int expect = probe_sign(m, frame_in_super);
        Eq tp = eq, tm = eq;
        double ep = train(tp, r, k, probe_seq(+1));
        double em = train(tm, r, k, probe_seq(-1));
        int got = (ep <= em) ? +1 : -1;
        ++bu.probes;
        if (got != expect) ++bu.probe_sign_errors;
        if (frame_in_super < int(obs_sign.size())) obs_sign[size_t(frame_in_super)] = got;
        fr.pk = k;
        fr.probe = probe_seq(expect);
        // train on the sign the mode says the probe carries: following the observed sign would let
        // a half-turn phase slip become permanent
        eq = (expect > 0) ? tp : tm;
        perr = ((expect > 0) ? ep : em) / kProbeLen;
        k += kProbeLen;
        // cross-check the header against the rate/interleaver code the probes carry (S0..S5 on
        // mini-probes 9..14 of each 18-frame group). A header read in a fade can be wrong; if the
        // probes clearly name another mode, start the burst again with that mode.
        if (!cfg.force_mode && !have_override && bu.frames + 1 == 14) {
          auto mism = [&](const Mode& mm) {
            int c = 0;
            for (int i = 9; i <= 14; ++i) c += obs_sign[size_t(i)] != probe_sign(mm, i);
            return c;
          };
          int cur = mism(m), best = 99, nbest = 0;
          Mode bm;
          for (int rr = 1; rr <= 6; ++rr)
            for (int ii = 1; ii <= 6; ++ii) {
              Mode mm{Rate(rr), Intlv(ii)};
              if (!mode_valid(mm)) continue;
              int c = mism(mm);
              if (c < best) {
                best = c;
                bm = mm;
                nbest = 1;
              } else if (c == best) {
                ++nbest;
              }
            }
          if (dbg) std::fprintf(stderr, "probe mode check: header %s mism %d, best %s mism %d (%d)\n", mode_name(m).c_str(), cur, mode_name(bm).c_str(), best, nbest);
          if (cur >= 2 && best == 0 && nbest == 1) {
            override_mode = bm;
            have_override = true;
            goto restart_burst;
          }
        }
      }
      eq.recentre();
      last_perr = std::isfinite(perr) ? perr : 10.0;
      if (last_perr < 0.25) {
        eq_good = eq;
        eq_good_k = k;
        have_good = true;
      }
      dd_frozen = last_perr > 0.25;
      if (dbg) std::fprintf(stderr, "frame %d perr=%.5f off=%d phase=%.3f freq=%.6f\n", bu.frames + 1, perr, eq.off, eq.phase, eq.freq);
      probe_sig.push_back(perr);
      if (!std::isfinite(perr)) perr = 10.0;
      fr.sigma2 = (prev_sigma2 > 0) ? 0.5 * (prev_sigma2 + perr) : perr;
      prev_sigma2 = perr;
      frames.push_back(std::move(fr));
      ++bu.frames;

      // signal lost? Either the input power has fallen well below the preamble's for two frames
      // running, or the probes have been unusable for about a second (deep fades on a poor
      // channel can wipe out a frame or two without the burst having ended).
      {
        double fp = span_pow(k - kFrameLen, k);
        if (dbg) std::fprintf(stderr, "  pow %.3f bad %d\n", fp / ref_pow, bad_probes);
        if (fp < 0.05 * ref_pow) ++low_pow;
        else low_pow = 0;
        if (perr > 0.8) ++bad_probes;
        else bad_probes = 0;
        // a slow fade can take the power down 15 dB while the probes stay clean, so low power only
        // counts together with unusable probes
        bool lost = (low_pow >= 2 && perr > 0.5) || bad_probes >= 12;
        if (lost && bad_probes >= 12 && low_pow < 2) {
          // Twelve bad probes at full power: the adaptive equalizer may have lost a burst that is
          // still there (at low SNR its probe error stays near 1 while the probes are plainly in
          // the input). Fit the last twelve probes directly, at the timing that fits them best
          // within +-10 T/2 samples (a lost equalizer's own timing wanders); if they are still
          // there, go on.
          double fit = 0;
          for (int db = -10; db <= 10; ++db) {
            double f2 = 0;
            for (size_t i = frames.size() - 12; i < frames.size(); ++i)
              f2 += probe_fit(r, frames[i].pk, eq.off + db, frames[i].probe) / 12.0;
            fit = std::max(fit, f2);
          }
          if (dbg) std::fprintf(stderr, "  probe fit over the last 12: %.3f\n", fit);
          if (fit > cfg.probe_present_fit) {
            lost = false;
            bad_probes = 0;
          }
        }
        if (lost && bad_probes < 12) {
          // If the power comes back within ~1.5 s this was a fade.
          for (int a = 1; a <= 12 && lost; ++a) {
            const long end = k + long(a) * kFrameLen;
            if (read) extend_r(start2 + end * kSps + 2 * std::max(slip_t2, 0L));
            if (span_pow(end - kFrameLen, end) > 0.25 * ref_pow) lost = false;
          }
        }
        if (lost) {
          end_reason = "signal_lost";
          break;
        }
      }

      if (int(frames.size()) % fpb != 0) {
        if (pending_end) {
          end_reason = "signal_lost";
          break;
        }
        continue;
      }
      // ---- a full interleaver block is in: decode it ----
      size_t f0 = frames.size() - size_t(fpb);
      BlockReport br;
      br.index = int(bu.blocks.size());
      double ssum = 0;
      for (int i = 0; i < fpb; ++i) ssum += frames[f0 + i].sigma2;
      br.snr_db = 10 * std::log10(1.0 / std::max(ssum / fpb, 1e-6));
      if (m.rate == Rate::R12800) {
        for (int sf = 0; sf < 3; ++sf) {
          auto bd = decode_block(m, frames, f0, sf);
          auto& st = uncoded_streams[sf];
          long from = long(st.size());
          st.insert(st.end(), bd.bits.begin(), bd.bits.end());
          if (eom_at < 0 && (locked < 0 || locked == sf)) {
            long e = find_eom(st, from);
            if (e >= 0) {
              eom_at = e;
              locked = sf;
            }
          }
        }
        br.erased = count_erased(frames, f0, fpb);
        bu.blocks.push_back(br);
        if (eom_at >= 0) {
          end_reason = "eom";
          break;
        }
        if (pending_end) {
          end_reason = "signal_lost";
          break;
        }
        continue;
      }
      BlockDecode bd;
      if (locked >= 0) {
        bd = decode_block(m, frames, f0, locked);
      } else {
        std::vector<BlockDecode> all;
        for (int v = 0; v < kNumVariants; ++v) all.push_back(decode_block(m, frames, f0, v));
        const int w = clear_variant(all);
        if (dbg) {
          std::fprintf(stderr, "variant raw (block %zu) %s n %ld:", bu.blocks.size(), mode_name(m).c_str(), all[0].nbits);
          for (const auto& t : all) std::fprintf(stderr, " %.4f", t.raw_ber);
          std::fprintf(stderr, " -> %d\n", w);
        }
        // until a block names the variant, decode with variant 0 (the reading measured on the air);
        // once one does, the blocks before it are decoded again with it
        bd = std::move(all[size_t(w >= 0 ? w : 0)]);
        if (w >= 0) {
          locked = w;
          if (w != 0 && !bu.blocks.empty()) {
            all_bits.clear();
            for (size_t b = 0; b < bu.blocks.size(); ++b) {
              auto t = decode_block(m, frames, b * size_t(fpb), w);
              bu.blocks[b].raw_ber = t.raw_ber;
              bu.blocks[b].soft_ber = t.soft_ber;
              bu.blocks[b].reencode_errors = t.errors;
              bu.blocks[b].reencode_compared = t.nbits;
              bu.blocks[b].erased = count_erased(frames, b * size_t(fpb), fpb);
              all_bits.insert(all_bits.end(), t.bits.begin(), t.bits.end());
            }
            long e0 = find_eom(all_bits, 0);
            if (e0 >= 0) {
              eom_at = e0;
              end_reason = "eom";
              bd = BlockDecode();  // the EOM was in an earlier block: this one is past the end
              break;
            }
          }
        }
      }
      // A timing-slip frame's erasure positions are settled by the block decoder.
      // Ordinary blocks can enter the probe-anchored passes as soon as that happens.
      advance_passes(false);
      if (cfg.variant >= 0) decode_second_blocks();
      br.raw_ber = bd.raw_ber;
      br.soft_ber = bd.soft_ber;
      br.reencode_errors = bd.errors;
      br.reencode_compared = bd.nbits;
      br.erased = count_erased(frames, f0, fpb);
      bu.blocks.push_back(br);
      long from = long(all_bits.size());
      all_bits.insert(all_bits.end(), bd.bits.begin(), bd.bits.end());
      long e = find_eom(all_bits, from);
      if (e >= 0) {
        eom_at = e;
        end_reason = "eom";
        break;
      }
      if (pending_end) {
        end_reason = "signal_lost";
        break;
      }
    }

    // ---- second pass (probe-anchored channel estimates + MMSE-DFE); keep it if it decodes better ----
    if (!passes.empty() && int(frames.size()) >= fpb) {
      advance_passes(true);
      if (cfg.variant < 0) vB = locked;
      decode_second_blocks();
      auto worst = [](const std::vector<BlockReport>& bl) {
        double w = 0;
        for (auto& b : bl) w = std::max(w, b.raw_ber);
        return bl.empty() ? 1.0 : w;
      };
      bool takeB = !blocksB.empty() &&
                   ((eomB >= 0 && eom_at < 0) || ((eomB >= 0) == (eom_at >= 0) && worst(blocksB) <= worst(bu.blocks)));
      if (dbg)
        std::fprintf(stderr, "pass A worst raw %.4f eom %d | pass B worst raw %.4f eom %d -> %s\n", worst(bu.blocks),
                     int(eom_at >= 0), worst(blocksB), int(eomB >= 0), takeB ? "B" : "A");
      if (takeB) {
        bu.blocks = blocksB;
        all_bits = bitsB;
        eom_at = eomB;
        if (eomB >= 0) end_reason = "eom";
        locked = vB;
        bu.second_pass = true;
      }
    }

    if (m.rate == Rate::R12800) {
      int sf = locked >= 0 ? locked : 0;
      all_bits = uncoded_streams[sf];
      bu.variant = sf;
      bu.variant_settled = locked >= 0;
    } else {
      bu.variant = locked >= 0 ? locked : 0;
      bu.variant_settled = locked >= 0;
    }
    bu.eom_seen = eom_at >= 0;
    bu.end_reason = end_reason;
    if (eom_at >= 0) all_bits.resize(size_t(eom_at));
    bu.bits = all_bits;
    bu.bytes = bits_to_bytes(bu.bits, cfg.msb_first);
    // end time: k symbols after the first sync symbol
    double end_samples4 = double(origin + n0) + double(k - k_sync) * kSps + 2.0 * double(slip_t2);
    bu.end_s = end_samples4 / kFs;

    // ---- quality gate ----
    bool ok = bu.eom_seen && !bu.blocks.empty();
    if (m.rate == Rate::R12800) {
      for (auto& b : bu.blocks) ok = ok && b.snr_db >= cfg.clean_min_snr_db_uncoded && b.erased == 0;  // no FEC
    } else {
      int ri = int(m.rate) - 1;
      for (auto& b : bu.blocks)
        ok = ok && b.raw_ber >= 0 && b.raw_ber <= cfg.clean_max_raw_ber && b.snr_db >= cfg.clean_min_snr_db[ri] &&
             b.erased <= cfg.clean_max_erased_frac * double(fpb * kDataLen) &&
             b.soft_ber >= 0 && b.soft_ber <= cfg.clean_max_soft_ber[ri];
    }
    if (bu.probes > 0 && bu.probe_sign_errors * 100 > cfg.max_probe_sign_errors_frac_pct * bu.probes) ok = false;
    bu.clean = ok;
    after_eom = bu.eom_seen;
    emit(std::move(bu), index++);
    busy_until = n0 + (k - k_sync) * kSps + 2 * slip_t2;
  }
}

std::vector<cf> mix_audio(const std::vector<float>& x, long origin) {
  std::vector<cf> bb(x.size());
  const double w = 2 * kPi * kCarrierHz / kFs;
  for (size_t n = 0; n < x.size(); ++n) {
    double ph = w * double(origin + long(n));
    bb[n] = cf(float(2 * x[n] * std::cos(ph)), float(-2 * x[n] * std::sin(ph)));
  }
  return bb;
}

}  // namespace

std::vector<Burst> decode_audio(const std::vector<float>& x, double rate, const RxConfig& cfg) {
  auto bb = fir_same(mix_audio(resample(x, rate, kFs), 0), rrc_taps(kSps, 0.35, 8));
  std::vector<Burst> bursts;
  decode_baseband(std::move(bb), {}, rate, cfg, [&](Burst&& burst, size_t) {
    bursts.push_back(std::move(burst));
  });
  return bursts;
}

void decode_stream_48k(const AudioSource& source, const RxConfig& cfg, const BurstSink& sink) {
  constexpr int rate = 48000, decimation = rate / int(kFs);
  // The resampler uses 32 samples on either side at 9600 Hz and the
  // matched filter another 32. Process only the interior of each chunk.
  constexpr long overlap = 64 * decimation;
  const auto taps = rrc_taps(kSps, 0.35, 8);
  std::vector<float> history, chunk;
  long raw_origin = 0, next = 0;
  bool eof = false;
  auto read = [&](std::vector<cf>& bb) {
    if (eof) return false;
    chunk.clear();
    eof = !source(chunk);
    history.insert(history.end(), chunk.begin(), chunk.end());
    const long end = raw_origin + long(history.size());
    const long stop = end / decimation - (eof ? 0 : overlap / decimation);
    if (stop <= next) return !eof;
    auto filtered = fir_same(mix_audio(resample(history, rate, kFs), raw_origin / decimation), taps);
    bb.insert(bb.end(), filtered.begin() + (next - raw_origin / decimation),
              filtered.begin() + (stop - raw_origin / decimation));
    next = stop;
    const long discard = std::max(0L, next * decimation - raw_origin - overlap);
    history.erase(history.begin(), history.begin() + discard);
    raw_origin += discard;
    return true;
  };
  decode_baseband({}, read, rate, cfg, sink);
}

std::string burst_json(const Burst& b, int index, const std::string& payload_path) {
  std::ostringstream o;
  o.setf(std::ios::fixed);
  o.precision(3);
  o << "{\"type\":\"burst\",\"index\":" << index << ",\"waveform\":\"110B-AppC\""
    << ",\"mode\":\"" << mode_name(b.mode) << "\",\"bps\":" << rate_bps(b.mode.rate)
    << ",\"interleaver\":\"" << intlv_name(b.mode.intlv) << "\",\"interleaver_frames\":" << intlv_frames(b.mode.intlv)
    << ",\"mode_from_header\":" << (b.mode_from_header ? "true" : "false") << ",\"start_s\":" << b.start_s
    << ",\"end_s\":" << b.end_s << ",\"start_sample\":" << b.start_sample << ",\"freq_offset_hz\":";
  o.precision(2);
  o << b.freq_offset_hz << ",\"detect_metric\":" << b.detect_metric << ",\"frames\":" << b.frames
    << ",\"probes\":" << b.probes << ",\"probe_sign_errors\":" << b.probe_sign_errors << ",\"slips\":" << b.slips
    << ",\"block_erased\":[";
  for (size_t i = 0; i < b.blocks.size(); ++i) o << (i ? "," : "") << b.blocks[i].erased;
  o << "],\"block_snr_db\":[";
  for (size_t i = 0; i < b.blocks.size(); ++i) o << (i ? "," : "") << b.blocks[i].snr_db;
  o << "],\"block_raw_ber\":[";
  o.precision(4);
  for (size_t i = 0; i < b.blocks.size(); ++i) o << (i ? "," : "") << b.blocks[i].raw_ber;
  o << "],\"block_soft_ber\":[";
  o.precision(6);
  for (size_t i = 0; i < b.blocks.size(); ++i) o << (i ? "," : "") << b.blocks[i].soft_ber;
  long reencode_errors = 0, reencode_compared = 0;
  for (const auto& block : b.blocks) {
    reencode_errors += block.reencode_errors;
    reencode_compared += block.reencode_compared;
  }
  o << "],\"reencode_errors\":" << reencode_errors << ",\"reencode_compared\":" << reencode_compared
    << ",\"bytes\":" << b.bytes.size() << ",\"bits\":" << b.bits.size()
    << ",\"eom\":" << (b.eom_seen ? "true" : "false") << ",\"end_reason\":\"" << b.end_reason << "\""
    << ",\"variant\":" << b.variant << ",\"variant_settled\":" << (b.variant_settled ? "true" : "false")
    << ",\"variant_name\":\"" << variant_name(b.variant) << "\""
    << ",\"second_pass\":" << (b.second_pass ? "true" : "false")
    << ",\"clean\":" << (b.clean ? "true" : "false");
  if (!payload_path.empty()) o << ",\"payload_file\":\"" << payload_path << "\"";
  o << "}";
  return o.str();
}

}  // namespace appc
