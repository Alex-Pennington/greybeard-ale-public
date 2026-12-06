// SPDX-License-Identifier: GPL-3.0-or-later
//
// 3G ALE burst recognition: finds STANAG 4538 burst waveforms (BW0..BW6) in channel audio
// and types each one. No decoding. docs/ale3g.md says what is measured and what is inferred.
//
// Every burst is 8-PSK at 2400 symbols/s on an 1800 Hz carrier (STANAG 4538 Annex C 13.10).
// What tells them apart (symbols, at 2400/s):
//   BW0  TLC 256, BW0 preamble 384, Walsh data 832                     613.3 ms
//   BW1  TLC 256, BW1 preamble 576, Walsh data 2304                   1306.7 ms
//   BW5  TLC 256, BW1 preamble 576 (the same table), Walsh data 1600  1013.3 ms
//   BW4  TLC 256, 1280 data: one of 4 Walsh words x 80, BW4 PN         640.0 ms
//   BW2  TLC 240, 64 preamble from a 16-bit LFSR seeded 0xAB91 + FTcount, then frames
//        of 32 unknown + 16 known symbols (the same LFSR), 960 per packet
//   BW3  BW3 preamble 640 (no TLC), data 32n + 256
//   BW6  not in Edition 1. From the T9 recording: TLC 192, BW1 preamble 192, Walsh data
//        over the BW1 PN, about 0.39 s in all.
//
// Method. The audio is resampled to 9600 Hz, moved to baseband and low-pass filtered (the
// filter is also the matched filter), so a symbol is 4 samples. Two anchors are searched
// over the whole file: the first 192 TLC symbols (every type but BW3) and the first 192 BW3
// preamble symbols. Each is cut into 16-symbol segments; a segment's correlation is
// normalised to 0..1 (|sum conj(a) r|^2 / (16 sum |r|^2)), so it ignores level, and a
// segment is short enough (6.7 ms) to ignore a carrier offset of tens of Hz. Each segment
// may slip a few samples (sound-card clocks: the T9 files run up to 0.5 % off), and the
// anchor score is the mean of the segments. At an anchor peak the symbol timing is fitted,
// and each type is scored over the symbols only it has (after the shared TLC), as the mean
// segment correlation: that mean is the burst's confidence. BW1 and BW5 share every known
// symbol, so the Walsh data decides: BW1's runs on past BW5's end.

#pragma once

#include "ale3g_tables.h"

#include <algorithm>
#include <cmath>
#include <complex>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <numeric>
#include <string>
#include <vector>

namespace ale3g {

using cf = std::complex<float>;
constexpr int FB = 9600;         // working sample rate: 4 samples per symbol
constexpr int SPS = 4;
constexpr double BAUD = 2400.0;
constexpr double CARRIER = 1800.0;
constexpr int SEG = 16;          // symbols per correlation segment
constexpr int ANCHOR_SYMS = 192; // symbols per anchor (12 segments)
constexpr int BW6_SYMS = 928;    // BW6 length, measured on the T9 recording (not in Edition 1)
constexpr int WALSH64_DMAX = 24;       // Walsh-64 timing search, samples at FB (+-6 symbols: the CCIR poor channel's 2 ms is 4.8)
constexpr int WALSH64_STEP = 6;        // Walsh-64 timing followed word to word, samples at FB
constexpr double WALSH64_HIT = 0.25;   // a Walsh-64 word found (no Walsh data: 0.20 at most, measured)
constexpr double TYPE_UNDER_TLC = 0.25; // a type's own symbols, under a whole TLC (a wrong type: 0.18 at most)

struct Burst {
    std::string type;            // "BW0" .. "BW6"
    double start_s = 0, end_s = 0;
    double confidence = 0;       // mean normalised segment correlation over the type's own symbols
    double offset_hz = 0;        // carrier offset from 1800 Hz, from the preamble phases
    // For the decoder (src/ale3g_decode.h): sample position at FB of symbol 0 (the first TLC
    // symbol; BW3: the first preamble symbol), samples per symbol, and for BW2 the FTcount
    // whose spreading sequence matched.
    double t0 = 0, sps = SPS;
    int ftcount = -1;
    bool no_tlc = false;       // t0 is the preamble even if a preceding guard was found
};

struct Params {
    double anchor_min = 0.30;    // anchor score that is looked at
    double accept_min = 0.40;    // type score that makes a burst
    bool bw0_no_tlc = false;    // search only for asynchronous BW0 continuations
    bool debug = false;          // per-candidate scores on stderr
};

// ---- front end ---------------------------------------------------------------------

// Hamming-windowed sinc low-pass, unity gain at DC.
inline std::vector<double> lowpass(int ntaps, double cutoff, double fs) {
    std::vector<double> h(ntaps);
    double c = cutoff / fs, s = 0;
    for (int i = 0; i < ntaps; ++i) {
        double m = i - (ntaps - 1) / 2.0;
        double v = m == 0 ? 2 * c : std::sin(2 * M_PI * c * m) / (M_PI * m);
        h[i] = v * (0.54 - 0.46 * std::cos(2 * M_PI * i / (ntaps - 1)));
        s += h[i];
    }
    for (auto& v : h) v /= s;
    return h;
}

// Rational resampling to FB (polyphase, windowed sinc, 32 taps per phase).
inline std::vector<float> resample(const std::vector<float>& x, int fs_in) {
    if (fs_in == FB) return x;
    int g = std::gcd(fs_in, FB);
    long L = FB / g, M = fs_in / g;
    const int K = 32;
    double cutoff = 0.45 * std::min(fs_in, FB);
    std::vector<double> h = lowpass(int(K * L), cutoff, double(fs_in) * L);
    for (auto& v : h) v *= L;
    long nout = long(double(x.size()) * L / M);
    std::vector<float> y(nout);
    for (long n = 0; n < nout; ++n) {
        long num = n * M;
        long i = num / L, ph = num % L;
        double acc = 0;
        for (int k = 0; k < K; ++k) {
            long xi = i - k + K / 2;
            if (xi >= 0 && xi < long(x.size())) acc += h[ph + k * L] * x[xi];
        }
        y[n] = float(acc);
    }
    return y;
}

// Complex baseband at FB: mixed down by the carrier and filtered (channel and matched filter).
inline std::vector<cf> baseband(const std::vector<float>& y) {
    std::vector<double> h = lowpass(65, 1300.0, FB);
    const int D = int(h.size()) / 2;
    std::vector<cf> m(y.size()), r(y.size());
    for (size_t n = 0; n < y.size(); ++n) {
        double ph = -2 * M_PI * CARRIER * double(n % 16) / FB;  // 1800/9600 = 3/16: period 16
        m[n] = cf(float(y[n] * std::cos(ph)), float(y[n] * std::sin(ph)));
    }
    for (long n = 0; n < long(y.size()); ++n) {
        double re = 0, im = 0;
        for (int k = 0; k < int(h.size()); ++k) {
            long i = n + D - k;
            if (i >= 0 && i < long(y.size())) { re += h[k] * m[i].real(); im += h[k] * m[i].imag(); }
        }
        r[n] = cf(float(re), float(im));
    }
    return r;
}

// ---- symbols and sequences -----------------------------------------------------------

inline cf phasor(int tribit) {
    static const cf P[8] = {{1, 0}, {float(M_SQRT1_2), float(M_SQRT1_2)}, {0, 1},
                            {float(-M_SQRT1_2), float(M_SQRT1_2)}, {-1, 0},
                            {float(-M_SQRT1_2), float(-M_SQRT1_2)}, {0, -1},
                            {float(M_SQRT1_2), float(-M_SQRT1_2)}};
    return P[tribit & 7];
}

// BW2 PN (13.6.8): 16-bit maximal-length generator seeded (0xAB91 + FTcount) mod 0x10000,
// clocked three times per symbol; the symbol is the register's three low bits. The figure
// of the generator is blank in the copy of the standard we hold: the taps (feedback from
// bits 0, 5, 14, 15, shifting right) were found from the T9 BW2 recording (docs/ale3g.md).
inline std::vector<uint8_t> bw2_pn(int ftcount, int n) {
    uint32_t r = (0xAB91u + uint32_t(ftcount)) & 0xFFFFu;
    std::vector<uint8_t> out(n);
    for (int i = 0; i < n; ++i) {
        for (int c = 0; c < 3; ++c) {
            uint32_t fb = (r ^ (r >> 5) ^ (r >> 14) ^ (r >> 15)) & 1u;
            r = (r >> 1) | (fb << 15);
        }
        out[i] = uint8_t(r & 7);
    }
    return out;
}

// ---- the detector --------------------------------------------------------------------

class Detector {
public:
    explicit Detector(Params p = {}) : p_(p) {}

    // The baseband signal of the last run (at FB, mixed down and filtered).
    const std::vector<cf>& signal() const { return r_; }

    // audio: one channel at fs Hz. Returns the bursts in time order.
    std::vector<Burst> run(const std::vector<float>& audio, int fs) {
        r_ = baseband(resample(audio, fs));
        n_ = long(r_.size());
        std::vector<Cand> cands;
        if (p_.bw0_no_tlc) {
            find_anchor(BW0_PRE, 0, cands);
        } else {
            find_anchor(TLC, 0, cands);
            find_anchor(BW3_PRE, 1, cands);
        }
        std::sort(cands.begin(), cands.end(), [](const Cand& a, const Cand& b) { return a.m > b.m; });
        std::vector<Burst> out;
        for (const Cand& c : cands) {
            Burst b;
            if (!(p_.bw0_no_tlc ? classify_bw0_no_tlc(c, b) : classify(c, b))) continue;
            bool overlap = false;
            for (const Burst& o : out)
                if (b.start_s < o.end_s - 0.1 && b.end_s > o.start_s + 0.1) { overlap = true; break; }
            if (!overlap) out.push_back(b);
        }
        std::sort(out.begin(), out.end(), [](const Burst& a, const Burst& b) { return a.start_s < b.start_s; });
        return out;
    }

private:
    struct Cand { long t; float m; int anchor; };
    struct Timing { double t0, sps; };           // sample position of symbol i: t0 + i*sps
    struct Seg { double v; cf c; double d; };    // score, correlation, timing slip in samples

    Params p_;
    std::vector<cf> r_;
    long n_ = 0;

    // Anchor score at every sample; peaks at least anchor_min, one per 0.15 s.
    void find_anchor(const uint8_t* sym, int which, std::vector<Cand>& cands) {
        const int K = ANCHOR_SYMS / SEG, span = ANCHOR_SYMS * SPS;
        if (n_ < span + 64) return;
        const long N = n_ - span;
        std::vector<float> M(N, 0.f);
        // r split into real and imaginary parts, with PAD zeros at each end so the inner
        // loops need no bounds checks; pre[] gives sum |r|^2 over 16 symbol-spaced samples.
        const long PAD = 256;
        std::vector<float> rr(n_ + 2 * PAD, 0.f), ri(n_ + 2 * PAD, 0.f);
        for (long i = 0; i < n_; ++i) { rr[i + PAD] = r_[i].real(); ri[i + PAD] = r_[i].imag(); }
        std::vector<double> pre(n_ + 2 * PAD + SPS, 0.0);
        for (long i = 0; i < n_ + 2 * PAD; ++i)
            pre[i + SPS] = pre[i] + double(rr[i]) * rr[i] + double(ri[i]) * ri[i];
        auto e16 = [&](long u) { return pre[u + PAD + SEG * SPS] - pre[u + PAD]; };  // u: unpadded
        const long C = 1 << 15;
        std::vector<float> cre(C + 64), cim(C + 64), v(C + 64);
        for (int k = 0; k < K; ++k) {
            const int w = 2 + int(std::ceil(0.006 * k * SEG * SPS));
            float ar[SEG], ai[SEG];
            for (int j = 0; j < SEG; ++j) { cf a = phasor(sym[k * SEG + j]); ar[j] = a.real(); ai[j] = a.imag(); }
            for (long t0 = 0; t0 < N; t0 += C) {
                // segment k evaluated at u = t + k*64 + d, t in [t0, t0+C), |d| <= w
                const long u0 = t0 + long(k) * SEG * SPS - w;
                const long len = std::min(C, N - t0) + 2 * w;
                std::fill(cre.begin(), cre.begin() + len, 0.f);
                std::fill(cim.begin(), cim.begin() + len, 0.f);
                for (int j = 0; j < SEG; ++j) {
                    const float a = ar[j], b = ai[j];
                    const float* xr = &rr[u0 + j * SPS + PAD];
                    const float* xi = &ri[u0 + j * SPS + PAD];
                    float* pr = cre.data();
                    float* pi = cim.data();
                    for (long i = 0; i < len; ++i) {
                        pr[i] += a * xr[i] + b * xi[i];
                        pi[i] += a * xi[i] - b * xr[i];
                    }
                }
                for (long i = 0; i < len; ++i) {
                    double e = e16(u0 + i);
                    v[i] = e > 1e-20 ? float((double(cre[i]) * cre[i] + double(cim[i]) * cim[i]) / (SEG * e)) : 0.f;
                }
                long nout = std::min(C, N - t0);
                for (long i = 0; i < nout; ++i) {
                    float mx = 0;
                    for (int d = 0; d <= 2 * w; ++d) mx = std::max(mx, v[i + d]);
                    M[t0 + i] += mx / K;
                }
            }
        }
        const long sep = long(0.15 * FB);
        for (long t = 0; t < N; ++t) {
            if (M[t] < p_.anchor_min) continue;
            bool peak = true;
            for (long u = std::max(0L, t - sep); u <= std::min(N - 1, t + sep) && peak; ++u)
                if (M[u] > M[t] || (M[u] == M[t] && u < t)) peak = false;
            if (peak) cands.push_back({t, M[t], which});
        }
    }

    // r at a fractional sample position (cubic interpolation).
    cf at(double pos) const {
        long i = long(std::floor(pos));
        float f = float(pos - double(i));
        if (i < 1 || i + 2 >= n_) return cf(0, 0);
        cf p0 = r_[i - 1], p1 = r_[i], p2 = r_[i + 1], p3 = r_[i + 2];
        return p1 + 0.5f * f * (p2 - p0 + f * (2.f * p0 - 5.f * p1 + 4.f * p2 - p3 + f * (3.f * (p1 - p2) + p3 - p0)));
    }

    // One 16-symbol segment at symbol index s0, best over timing slips d in [-dmax, dmax].
    Seg seg(const Timing& tm, double s0, const uint8_t* a, double dmax = 1.5, double step = 0.5) const {
        Seg best{0, cf(0, 0), 0};
        for (double d = -dmax; d <= dmax + 1e-9; d += step) {
            cf c(0, 0);
            double e = 0;
            for (int j = 0; j < SEG; ++j) {
                double pos = tm.t0 + (s0 + j) * tm.sps + d;
                if (pos < 1 || pos + 2 >= n_) return best;
                cf x = at(pos);
                c += std::conj(phasor(a[j])) * x;
                e += std::norm(x);
            }
            double v = e > 1e-20 ? std::norm(c) / (SEG * e) : 0.0;
            if (v > best.v) best = {v, c, d};
        }
        return best;
    }

    // Mean segment score of a known run of n symbols starting at symbol index s0.
    double run_score(const Timing& tm, double s0, const uint8_t* a, int n, std::vector<Seg>* segs = nullptr) const {
        double s = 0;
        int k = 0;
        for (; k < n / SEG; ++k) {
            Seg g = seg(tm, s0 + k * SEG, a + k * SEG);
            s += g.v;
            if (segs) segs->push_back(g);
        }
        return k ? s / k : 0.0;
    }

    // Symbol timing from the anchor run: per-segment slip, then a weighted line fit.
    Timing fit(const Cand& c, const uint8_t* sym) const {
        const int K = ANCHOR_SYMS / SEG;
        double sw = 0, sx = 0, sy = 0, sxx = 0, sxy = 0;
        int good = 0;
        for (int k = 0; k < K; ++k) {
            int w = 2 + int(std::ceil(0.006 * k * SEG * SPS));
            Timing nom{double(c.t), double(SPS)};
            Seg g = seg(nom, k * SEG, sym + k * SEG, w, 0.25);
            if (g.v < 0.25) continue;
            double x = k * SEG, y = c.t + x * SPS + g.d, wt = g.v;
            sw += wt; sx += wt * x; sy += wt * y; sxx += wt * x * x; sxy += wt * x * y;
            ++good;
        }
        if (good < 4) return {double(c.t), double(SPS)};
        double den = sw * sxx - sx * sx;
        double sps = (sw * sxy - sx * sy) / den;
        double t0 = (sy - sps * sx) / sw;
        if (sps < SPS * 0.99 || sps > SPS * 1.01) return {double(c.t), double(SPS)};
        return {t0, sps};
    }

    // The timing refitted over a longer known run a (n symbols from symbol 0): the segments in
    // order, each searched within +-3 samples of the line so far, and the line refitted (weighted
    // least squares) after each. Over the 192-symbol anchor alone a fading channel can leave the
    // slope 0.5 % out (measured), 15 samples by the end of BW1's preamble.
    Timing refine(const Timing& tm0, const uint8_t* a, int n) const {
        Timing cur = tm0;
        double sw = 0, sx = 0, sy = 0, sxx = 0, sxy = 0;
        int good = 0;
        for (int k = 0; k + 1 <= n / SEG; ++k) {
            Seg g = seg(cur, k * SEG, a + k * SEG, 3.0, 0.25);
            if (g.v < 0.25) continue;
            double x = k * SEG, y = cur.t0 + x * cur.sps + g.d, wt = g.v;
            sw += wt; sx += wt * x; sy += wt * y; sxx += wt * x * x; sxy += wt * x * y;
            if (++good < 4) continue;
            double den = sw * sxx - sx * sx;
            if (den <= 0) continue;
            double sps = (sw * sxy - sx * sy) / den;
            if (sps < SPS * 0.99 || sps > SPS * 1.01) continue;
            cur = {(sy - sps * sx) / sw, sps};
        }
        return good >= 8 ? cur : tm0;
    }

    // Walsh data block (16 symbols at symbol index s0, PN pn[pn0 + j]): best of the 16 Walsh
    // words (rows of the order-16 Hadamard matrix, 0 -> +1, 4 -> -1), normalised to 0..1.
    double walsh_block(Timing& tm, double s0, const uint8_t* pn, int period, int pn0) const {
        double best = 0, bestd = 0;
        for (double d = -1.0; d <= 1.0 + 1e-9; d += 0.5) {
            cf y[SEG];
            double e = 0;
            for (int j = 0; j < SEG; ++j) {
                double pos = tm.t0 + (s0 + j) * tm.sps + d;
                if (pos < 1 || pos + 2 >= n_) return best;
                cf x = at(pos);
                y[j] = x * std::conj(phasor(pn[(pn0 + j) % period]));
                e += std::norm(x);
            }
            for (int h = 1; h < SEG; h <<= 1)  // fast Walsh-Hadamard transform
                for (int i = 0; i < SEG; i += 2 * h)
                    for (int j = i; j < i + h; ++j) { cf a = y[j], b = y[j + h]; y[j] = a + b; y[j + h] = a - b; }
            for (int i = 0; i < SEG; ++i) {
                double v = e > 1e-20 ? std::norm(y[i]) / (SEG * e) : 0.0;
                if (v > best) { best = v; bestd = d; }
            }
        }
        if (best > 0.4) tm.t0 += 0.5 * bestd;  // follow the timing on a clear block
        return best;
    }

    // Count Walsh data blocks from symbol s0 until three in a row fall below 0.4.
    int walsh_run(Timing tm, double s0, const uint8_t* pn, int period, int maxblocks) const {
        int last = -1, miss = 0;
        for (int b = 0; b < maxblocks; ++b) {
            double v = walsh_block(tm, s0 + b * SEG, pn, period, (b * SEG) % period);
            if (v >= 0.4) { last = b; miss = 0; }
            else if (++miss >= 3) break;
        }
        return last + 1;
    }

    // Mean Walsh score over data blocks [b0, b1) from symbol s0.
    double walsh_mean(Timing tm, double s0, const uint8_t* pn, int period, int b0, int b1) const {
        double s = 0;
        for (int b = 0; b < b1; ++b) {
            double v = walsh_block(tm, s0 + b * SEG, pn, period, (b * SEG) % period);
            if (b >= b0) s += v;
        }
        return s / (b1 - b0);
    }

    // Walsh-64 word scores over data words [w0, w1) from symbol s0 (BW0, BW1, BW5: 13.4.5,
    // 13.5.5, 13.9.5). A word is one 16-chip Walsh word sent 4 times over the PN, so the 64
    // de-spread symbols are summed coherently, after the carrier offset off_hz is removed;
    // the best of the 16 words, normalised to 0..1 (|sum|^2 / (64 sum |r|^2)). On noise a
    // word scores 1/64 on average; one clear path of a word scores near 1.
    // Timing: the anchor's line can be off by 0.5 % under fading (measured), 50 samples by
    // BW1's end, so the words from word 1 on are followed: each is searched within +-WALSH64_STEP
    // samples of the last word found (score WALSH64_HIT), and the words in [w0, w1) within
    // +-dmax of that, which finds the strongest path when a fading channel moves it.
    double walsh64_word(const Timing& tm, double s0, double off_hz, const uint8_t* pn, int period, int w, int d) const {
        cf a[SEG] = {};
        double e = 0;
        for (int i = 0; i < 4 * SEG; ++i) {
            const int k = w * 4 * SEG + i;  // data symbol index
            double pos = tm.t0 + (s0 + k) * tm.sps + d;
            if (pos < 1 || pos + 2 >= n_) return -1;
            cf x = at(pos);
            double ph = -2 * M_PI * off_hz * (s0 + k) / BAUD;
            a[i % SEG] += x * std::conj(phasor(pn[k % period])) * cf(float(std::cos(ph)), float(std::sin(ph)));
            e += std::norm(x);
        }
        for (int h = 1; h < SEG; h <<= 1)
            for (int i = 0; i < SEG; i += 2 * h)
                for (int j = i; j < i + h; ++j) { cf u = a[j], v = a[j + h]; a[j] = u + v; a[j + h] = u - v; }
        double best = 0;
        for (int i = 0; i < SEG; ++i)
            if (e > 1e-20) best = std::max(best, std::norm(a[i]) / (4 * SEG * e));
        return best;
    }
    void walsh64_words(const Timing& tm, double s0, double off_hz, const uint8_t* pn, int period, int w0, int w1,
                       int dmax, std::vector<double>& out) const {
        out.clear();
        int doff = 0;
        for (int w = 1; w < w1; ++w) {
            const int span = w >= w0 ? dmax : WALSH64_STEP;
            double best = 0;
            int bd = doff;
            for (int d = doff - span; d <= doff + span; ++d) {
                double v = walsh64_word(tm, s0, off_hz, pn, period, w, d);
                if (v < 0) { if (w >= w0) out.push_back(best); return; }
                if (v > best) { best = v; bd = d; }
            }
            if (w < w0 && best >= WALSH64_HIT) doff = bd;
            if (w >= w0) out.push_back(best);
        }
    }

    // Carrier offset from the phases of a run's segment correlations.
    static double offset_hz(const std::vector<Seg>& segs, double s0) {
        double sw = 0, sx = 0, sy = 0, sxx = 0, sxy = 0, prev = 0;
        bool have = false;
        for (size_t k = 0; k < segs.size(); ++k) {
            if (segs[k].v < 0.3) continue;
            double ph = std::arg(segs[k].c);
            if (have) { while (ph - prev > M_PI) ph -= 2 * M_PI; while (ph - prev < -M_PI) ph += 2 * M_PI; }
            prev = ph; have = true;
            double x = (s0 + k * SEG + SEG / 2.0) / BAUD;
            sw += 1; sx += x; sy += ph; sxx += x * x; sxy += x * ph;
        }
        if (sw < 3) return 0.0;
        return (sw * sxy - sx * sy) / (sw * sxx - sx * sx) / (2 * M_PI);
    }

    // Burst end, by energy: the first of 6 blocks of 16 symbols in a row under the midpoint
    // (in dB) between the burst's level over symbols [ref0, ref1) and the noise floor (10th
    // percentile) of the 2 s before it, searched from symbol `from` up to `maxsym`. Symbol index of the end.
    double energy_end_sym(const Timing& tm, int ref0, int ref1, int from, int maxsym) const {
        auto blk = [&](double s) {
            double e = 0;
            for (int j = 0; j < SEG; ++j) e += std::norm(at(tm.t0 + (s + j) * tm.sps));
            return e / SEG;
        };
        std::vector<double> sig, noise;
        for (int s = ref0; s + SEG <= ref1; s += SEG) sig.push_back(blk(s));
        for (int k = 1; k <= 300; ++k) {
            double s = -k * SEG - 32;
            if (tm.t0 + s * tm.sps < 2) break;
            noise.push_back(blk(s));
        }
        auto pct = [](std::vector<double> v, double q) {
            size_t k = size_t(q * (v.size() - 1));
            std::nth_element(v.begin(), v.begin() + k, v.end());
            return v[k];
        };
        double S = pct(sig, 0.5);
        double Nl = noise.size() >= 6 ? pct(noise, 0.1) : S * 1e-3;  // low: other bursts may be in it
        double thr = std::sqrt(S * std::max(Nl, S * 1e-6));
        int below = 0;
        for (int s = from; s < maxsym; s += SEG) {
            if (tm.t0 + (s + SEG) * tm.sps + 3 >= n_) return s;
            if (blk(s) < thr) { if (++below >= 6) return s - (below - 1) * SEG; }
            else below = 0;
        }
        return maxsym;
    }

    bool classify_bw0_no_tlc(const Cand& c, Burst& b) const {
        // 141B Notice 1 §C.5.2.4.2.2: continuations start at the BW0 preamble.
        constexpr int preamble = 384, data = 832;
        Timing tm = fit(c, BW0_PRE);
        const double end = tm.t0 + (preamble + data) * tm.sps;
        if (end > n_) return false;
        std::vector<Seg> segments;
        const double score = run_score(tm, 0, BW0_PRE, preamble, &segments);
        if (score < p_.accept_min) return false;
        double start = tm.t0;
        const double guard_start = tm.t0 - 256 * tm.sps;
        if (guard_start >= 0 && run_score({guard_start, tm.sps}, 0, TLC, 256) >= p_.accept_min)
            start = guard_start;
        b = {"BW0", start / FB, end / FB, score, offset_hz(segments, 0), tm.t0, tm.sps, -1, true};
        return true;
    }

    bool classify(const Cand& c, Burst& b) const {
        const uint8_t* anchor = c.anchor == 0 ? TLC : BW3_PRE;
        Timing tm = fit(c, anchor);
        struct Hyp { const char* type; double score; };
        std::vector<Hyp> h;
        std::vector<Seg> segs_best;
        double s0_best = 0;
        auto consider = [&](const char* type, double score, std::vector<Seg>& segs, double s0) {
            h.push_back({type, score});
            if (h.size() == 1 || score > std::max_element(h.begin(), h.end() - 1, [](const Hyp& x, const Hyp& y) { return x.score < y.score; })->score) {
                segs_best = segs; s0_best = s0;
            }
        };
        if (c.anchor == 1) {
            std::vector<Seg> sg;
            consider("BW3", run_score(tm, 0, BW3_PRE, 640, &sg), sg, 0);
        } else {
            std::vector<Seg> sg;
            consider("BW0", run_score(tm, 256, BW0_PRE, 384, &sg), sg, 256);
            sg.clear();
            consider("BW1/5", run_score(tm, 256, BW1_PRE, 576, &sg), sg, 256);
            sg.clear();
            consider("BW6", run_score(tm, 192, BW1_PRE, 192, &sg), sg, 192);
            // BW4: the four payloads; Walsh word p (13.8.2-1) repeated, plus the BW4 PN.
            static const uint8_t W4[4][4] = {{0, 0, 0, 0}, {0, 4, 0, 4}, {0, 0, 4, 4}, {0, 4, 4, 0}};
            double b4 = 0;
            std::vector<Seg> sg4;
            for (int p = 0; p < 4; ++p) {
                uint8_t d[512];
                for (int i = 0; i < 512; ++i) d[i] = uint8_t((W4[p][i % 4] + BW4_PN[i]) & 7);
                sg.clear();
                double s = run_score(tm, 256, d, 512, &sg);
                if (s > b4) { b4 = s; sg4 = sg; }
            }
            consider("BW4", b4, sg4, 256);
            // BW2: preamble (64) and the known runs of the first 10 frames, over FTcount 0..255.
            double b2 = 0;
            int ft2 = 0;
            std::vector<Seg> sg2;
            for (int ft = 0; ft < 256; ++ft) {
                std::vector<uint8_t> pn = bw2_pn(ft, 64 + 48 * 10);
                sg.clear();
                double s = 0;
                int k = 0;
                for (; k < 4; ++k) { Seg g = seg(tm, 240 + k * SEG, &pn[k * SEG]); s += g.v; sg.push_back(g); }
                for (int f = 0; f < 10; ++f, ++k) s += seg(tm, 240 + 64 + 48 * f + 32, &pn[64 + 48 * f + 32]).v;
                s /= k;
                if (s > b2) { b2 = s; ft2 = ft; sg2 = sg; }
            }
            consider("BW2", b2, sg2, 240);
            auto best = std::max_element(h.begin(), h.end(), [](const Hyp& x, const Hyp& y) { return x.score < y.score; });
            std::string t;
            double score = best->score, end_sym = 0;
            if (best->score >= p_.accept_min) {
                t = best->type;
            } else {
                std::vector<Seg> st;
                double tlc = run_score(tm, 0, TLC, 256, &st);
                double tail = run_score(tm, 192, TLC + 192, 64);
                const std::string bt = best->type;
                if (tlc >= p_.accept_min && (bt == "BW0" || bt == "BW1/5") && best->score < TYPE_UNDER_TLC) {
                    // the timing refitted over TLC and that type's preamble, and the type scored again
                    const uint8_t* pre = bt == "BW0" ? BW0_PRE : BW1_PRE;
                    const int npre = bt == "BW0" ? 384 : 576;
                    std::vector<uint8_t> kn(TLC, TLC + 256);
                    kn.insert(kn.end(), pre, pre + npre);
                    Timing t2 = refine(tm, kn.data(), int(kn.size()));
                    std::vector<Seg> sg2;
                    double s2 = run_score(t2, 256, pre, npre, &sg2);
                    if (s2 > best->score) { best->score = s2; tm = t2; segs_best = sg2; s0_best = 256; score = s2; }
                }
                if (tlc >= p_.accept_min && best->score >= TYPE_UNDER_TLC) {
                    // A whole TLC, and one type's own known symbols clearly there, though under
                    // accept_min (a fade, or multipath the 16-symbol segments do not undo). A
                    // wrong type scores 0.18 at most (measured: T9 and the generator sweep), so
                    // the burst is that type. Without this a BW0 went to BW4 by structure below:
                    // its 1472 symbols fall within BW4's 1536 +- 160.
                    t = best->type;
                } else if (tlc >= p_.accept_min && tail >= p_.accept_min) {
                    // BW4 by its structure: the whole 256-symbol TLC, then no preamble any type
                    // has, and 640 ms of signal. In Edition 1 only BW4 is a TLC with nothing known
                    // after it; the T9 BW4 bursts do not follow its Table 13.8.3-1 PN (docs/ale3g.md).
                    double e = energy_end_sym(tm, 64, 256, 256, 2400);
                    if (p_.debug) std::fprintf(stderr, "  BW4 structure: TLC %.2f tail %.2f length %.0f symbols\n", tlc, tail, e);
                    if (std::fabs(e - 1536) <= 160) { t = "BW4"; score = tlc; segs_best = st; s0_best = 0; }
                }
            }
            if (t == "BW1/5" || t == "BW0") {
                // TLC and preamble: 832 known symbols (BW1, BW5) or 640 (BW0), 13.4.2, 13.5.2
                const uint8_t* pre = t == "BW0" ? BW0_PRE : BW1_PRE;
                const int npre = t == "BW0" ? 384 : 576;
                std::vector<uint8_t> kn(TLC, TLC + 256);
                kn.insert(kn.end(), pre, pre + npre);
                tm = refine(tm, kn.data(), int(kn.size()));
            }
            if (t == "BW1/5") {
                // BW5 data is 25 Walsh-64 words (13.9.5), BW1's 36 (13.5.5), over the same PN.
                // The burst is BW1 when Walsh words are found where only BW1 has them: words
                // 26 to 35 (word 25 is skipped, so a timing search near BW5's end cannot reach
                // back into its last word). A word counts when it scores WALSH64_HIT. Where
                // there is no Walsh data (2650 words after generated BW5s, AWGN and Watterson;
                // T9's BW5s, the next burst's TLC included) no word reached 0.21 (measured,
                // docs/ale3g.md). Two of the ten make BW1, so a fade over most of BW1's last
                // 0.27 s still leaves it BW1.
                const double off = offset_hz(segs_best, s0_best);
                std::vector<double> late;
                walsh64_words(tm, 832, off, BW1_PN, 256, 26, 36, WALSH64_DMAX, late);
                int hits = 0;
                for (double v : late) hits += v >= WALSH64_HIT;
                t = hits >= 2 ? "BW1" : "BW5";
                end_sym = t == "BW1" ? 256 + 576 + 2304 : 256 + 576 + 1600;
                if (p_.debug) {
                    std::vector<double> early;
                    walsh64_words(tm, 832, off, BW1_PN, 256, 1, 24, WALSH64_DMAX, early);
                    double em = 0;
                    for (double v : early) em += v / early.size();
                    std::fprintf(stderr, "  walsh64 early mean %.2f late hits %d:", em, hits);
                    for (double v : late) std::fprintf(stderr, " %.2f", v);
                    std::fprintf(stderr, "\n");
                }
            } else if (t == "BW0") {
                end_sym = 256 + 384 + 832;
            } else if (t == "BW4") {
                end_sym = 256 + 1280;
            } else if (t == "BW6") {
                // Not in Edition 1: the length is the one measured on the T9 BW6 recording.
                end_sym = BW6_SYMS;
                if (p_.debug) std::fprintf(stderr, "  BW6 Walsh blocks %d\n", walsh_run(tm, 384, BW1_PN, 256, 48));
            } else if (t == "BW2") {
                std::vector<uint8_t> pn = bw2_pn(ft2, 64 + 960 * 24);
                Timing tt = tm;
                int last = -1, miss = 0;
                for (int f = 0; f < 20 * 24; ++f) {
                    Seg g = seg(tt, 240 + 64 + 48 * f + 32, &pn[64 + 48 * f + 32]);
                    if (g.v >= 0.4) { last = f; miss = 0; tt.t0 += 0.5 * g.d; }
                    else if (++miss >= 3) break;
                }
                end_sym = 240 + 64 + 48 * (last + 1);
                if (p_.debug) std::fprintf(stderr, "  BW2 FTcount %d frames %d\n", ft2, last + 1);
            }
            if (!t.empty()) {
                b = {t, tm.t0 / FB, (tm.t0 + end_sym * tm.sps) / FB, score, offset_hz(segs_best, s0_best)};
                b.t0 = tm.t0; b.sps = tm.sps;
                if (t == "BW2") b.ftcount = ft2;
            }
        }
        if (c.anchor == 1 && h[0].score >= p_.accept_min)
            b = {"BW3", tm.t0 / FB, (tm.t0 + energy_end_sym(tm, 0, 640, 640, 640 + 32 * 512 + 256 + 64) * tm.sps) / FB,
                 h[0].score, offset_hz(segs_best, s0_best)};
        if (b.type == "BW3") { b.t0 = tm.t0; b.sps = tm.sps; }
        if (p_.debug) {
            std::fprintf(stderr, "cand %.3f s anchor %s %.2f sps %.4f:", c.t / double(FB), c.anchor ? "BW3" : "TLC", c.m, tm.sps);
            for (const Hyp& x : h) std::fprintf(stderr, " %s %.2f", x.type, x.score);
            std::fprintf(stderr, "\n");
        }
        return !b.type.empty();
    }
};

}  // namespace ale3g
