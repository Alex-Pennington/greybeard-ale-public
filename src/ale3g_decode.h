// SPDX-License-Identifier: GPL-3.0-or-later
//
// 3G ALE burst decoding (stage 9, step 2): demodulates and decodes the payload of each burst
// that ale3g::Detector found, per STANAG 4538 Edition 1, Annex C, section 13 [1], and checks
// it. docs/ale3g.md says what was measured on the T9 recordings and what is inferred.
//
// Front end (every type): the detector's symbol timing, tracked over every run of known
// symbols; the carrier phase per run, with the offset removed first; a fractionally spaced
// least-squares equaliser trained on the known symbols. Where a type has no known symbols
// after its preamble (BW0, BW1, BW3, BW5), decided data symbols are added to the training
// set in steps (decision-directed), so timing and phase are tracked to the burst's end.
//
// What each type yields, and its check:
//   BW0  26 bits: rate 1/2 K=7 tail-biting code, 4x13 interleaver, Walsh-16 x 4 (13.4).
//        RLSU PDU (6.3): CRC-8 or CRC-4 where the layout is legible in our copy.
//   BW1  48 bits: rate 1/3 K=9 tail-biting code, 16x9 interleaver, Walsh-16 x 4 (13.5).
//        HDL_ACK (CRC-16), HDL_EOT (fixed check pattern), TM PDU (CRC-12): 7.1.4, 6.9.4.
//   BW2  NumPKTs data packets of 1881 bits, each with a CRC-32: one rate 1/4 K=8 coded
//        block per transmission, Gray-coded 8-PSK, BW2 LFSR spreading (13.6). HDL_DATA (7.1.4).
//   BW3  one data packet of 8n+25 bits with a CRC-32: rate 1/2 K=7 code (one coded block
//        per transmission), interleaver, Walsh-16, period-32 PN (13.7). LDL_DATA (7.2.4).
//   BW5  50 bits: rate 1/2 K=7 tail-biting code, 10x10 interleaver, Walsh-16 x 4 (13.9).
//        FLSU/FTM PDU (5.3) with its CRC-8.
//   BW4  2 bits, no check in the standard (13.8). BW6: not in Edition 1. See ale3g_decode.cpp.
//
// [1] NATO, "Technical Standards for an Automatic Radio Control System (ARCS) for HF
//     Communication Links," STANAG 4538, Ed. 1, Annex C.

#pragma once

#include "ale3g.h"

#include <algorithm>
#include <array>
#include <cmath>
#include <complex>
#include <cstdint>
#include <string>
#include <vector>

namespace ale3g {

using Bits = std::vector<uint8_t>;

// ---- CRC (13.3) ------------------------------------------------------------------------

// Shift register initialised to zero; each bit is applied at the input adder; the K-bit
// CRC is read out C(K-1) first. poly holds the coefficients g0..g(K-1) (g_K implied).
inline uint32_t crc(const uint8_t* b, int n, uint32_t poly, int K) {
    const uint32_t mask = K == 32 ? 0xFFFFFFFFu : ((1u << K) - 1);
    uint32_t r = 0;
    for (int i = 0; i < n; ++i) {
        uint32_t fb = ((r >> (K - 1)) & 1u) ^ (b[i] & 1u);
        r = (r << 1) & mask;
        if (fb) r ^= poly & mask;
    }
    return r;
}

inline uint32_t bits_value(const uint8_t* b, int n) {
    uint32_t v = 0;
    for (int i = 0; i < n; ++i) v = (v << 1) | (b[i] & 1u);
    return v;
}

// True when the K bits after the first n equal the CRC of the first n.
inline bool crc_ok(const Bits& b, int n, uint32_t poly, int K) {
    if (int(b.size()) < n + K) return false;
    return crc(b.data(), n, poly, K) == bits_value(b.data() + n, K);
}

inline uint32_t poly_of(std::initializer_list<int> exps) {
    uint32_t p = 0;
    for (int e : exps)
        if (e < 32) p |= 1u << e;
    return p;
}
inline const uint32_t CRC32_POLY = poly_of({32, 26, 23, 22, 16, 12, 11, 10, 8, 7, 5, 4, 2, 1, 0});  // 13.6.3, 13.7.2
inline const uint32_t CRC16_POLY = poly_of({16, 15, 11, 8, 6, 5, 4, 3, 1, 0});   // HDL_ACK, 7.1.4.2
inline const uint32_t CRC12_POLY = poly_of({12, 11, 9, 8, 7, 6, 3, 2, 1, 0});    // TM PDU, 6.9.4
inline const uint32_t CRC8_POLY = poly_of({8, 7, 4, 3, 1, 0});                   // FLSU 5.3, RLSU 6.3.6
inline const uint32_t CRC4_POLY = poly_of({4, 3, 1, 0});                         // RLSU 6.3.6

// ---- convolutional codes ---------------------------------------------------------------
//
// A code is given by delay masks: bit d of a mask is the input d steps ago (bit 0 the
// newest). The standard writes them as polynomials in x1..x(K-1) and 1, x(K-1) being the
// most recent input bit, so x^e is delay K-1-e and "1" is delay K-1.
//   K=7 (BW0, BW3, BW5): b0 = x6+x4+x3+x1+1, b1 = x6+x5+x4+x3+1
//   K=9 (BW1): x8+x7+x6+x3+1, x8+x7+x5+x4+x1+1, x8+x6+x5+x3+x2+x1+1
//   K=8 (BW2): X7+X4+X3+X2+1, X7+X5+X4+X3+X2+1, X7+X6+X3+X1+1, X7+X6+X5+X3+X2+X1+1
inline const std::vector<uint32_t> CODE_K7 = {0x6D, 0x4F};
inline const std::vector<uint32_t> CODE_K9 = {0x127, 0x19B, 0x1ED};
inline const std::vector<uint32_t> CODE_K8 = {0xB9, 0xBD, 0xD3, 0xF7};

inline int parity(uint32_t v) { return __builtin_parity(v); }

// Soft Viterbi, rate 1/n. llr[t*n + i]: > 0 favours a 0 for output i of step t. When
// tailbiting, every start state is tried and the path must end where it began (13.4.3,
// 13.5.3, 13.9.3); otherwise the encoder starts and ends in state 0 (flush bits). metric
// gets the best path metric, agree the number of hard decisions the path re-encodes to.
inline Bits viterbi(const std::vector<float>& llr, int N, const std::vector<uint32_t>& polys, int K, bool tailbiting,
                    double* metric = nullptr, int* agree = nullptr) {
    const int n = int(polys.size()), S = 1 << (K - 1);
    std::vector<int> par(size_t(2 * S) * n);
    for (int w = 0; w < 2 * S; ++w)
        for (int i = 0; i < n; ++i) par[size_t(w) * n + i] = parity(uint32_t(w) & polys[i]);
    std::vector<float> m(S), nm(S);
    std::vector<uint8_t> ch(size_t(N) * S);
    Bits best;
    double bestm = -1e300;
    const int starts = tailbiting ? S : 1;
    for (int s0 = 0; s0 < starts; ++s0) {
        std::fill(m.begin(), m.end(), -1e30f);
        m[s0] = 0;
        for (int t = 0; t < N; ++t) {
            const float* L = &llr[size_t(t) * n];
            for (int ns = 0; ns < S; ++ns) {
                int u = ns & 1, pa = ns >> 1, pb = pa | (S >> 1);
                int wa = (pa << 1) | u, wb = (pb << 1) | u;
                float va = m[pa], vb = m[pb];
                for (int i = 0; i < n; ++i) {
                    va += par[size_t(wa) * n + i] ? -L[i] : L[i];
                    vb += par[size_t(wb) * n + i] ? -L[i] : L[i];
                }
                bool c = vb > va;
                ch[size_t(t) * S + ns] = c;
                nm[ns] = c ? vb : va;
            }
            std::swap(m, nm);
        }
        const int end = s0;  // tail-biting: back where it started; flushed: state 0
        if (m[end] > bestm) {
            bestm = m[end];
            Bits b(N);
            int s = end;
            for (int t = N - 1; t >= 0; --t) {
                b[t] = uint8_t(s & 1);
                s = (s >> 1) | (ch[size_t(t) * S + s] ? (S >> 1) : 0);
            }
            best = b;
        }
    }
    if (metric) *metric = bestm;
    if (agree) {
        int a = 0;
        for (int t = 0; t < N; ++t) {
            uint32_t w = 0;
            for (int d = 0; d < K; ++d) {
                int i = t - d;
                uint32_t bit = i >= 0 ? best[size_t(i)] : (tailbiting ? best[size_t(i + N)] : 0u);
                w |= bit << d;
            }
            for (int i = 0; i < n; ++i) a += (parity(w & polys[i]) == 0) == (llr[size_t(t) * n + i] > 0);
        }
        *agree = a;
    }
    return best;
}

// ---- block interleaver (13.2) ----------------------------------------------------------

struct Interleaver {
    int R, C, irs, ics, dirs, dics, irf, icf, dirf, dicf;
};
inline const Interleaver IL_BW0{4, 13, 0, 1, 1, 0, 1, 0, 0, 1};   // Table 13.4.4-1
inline const Interleaver IL_BW1{16, 9, 0, 1, 1, 0, 1, 0, 0, 1};   // Table 13.5.4-1
inline const Interleaver IL_BW5{10, 10, 0, 1, 1, 0, 1, 0, 0, 1};  // Table 13.9.4-1

// order[f] = index of the stuffed (coded) bit that is fetched f-th; empty when the
// parameters do not make a permutation. Stuffing: after each bit, the column moves by ics
// (plus dics when the count is a multiple of R), the row by irs (plus dirs when the count
// is a multiple of C). Fetching likewise with the f parameters.
inline std::vector<int> fetch_order(const Interleaver& p) {
    const int N = p.R * p.C;
    auto md = [](int a, int m) { return ((a % m) + m) % m; };
    std::vector<int> at(N, -1), order;
    int r = 0, c = 0;
    for (int s = 0; s < N; ++s) {
        if (at[r * p.C + c] >= 0) return {};
        at[r * p.C + c] = s;
        int s1 = s + 1;
        c = md(c + p.ics + (s1 % p.R == 0 ? p.dics : 0), p.C);
        r = md(r + p.irs + (s1 % p.C == 0 ? p.dirs : 0), p.R);
    }
    std::vector<uint8_t> seen(N, 0);
    r = c = 0;
    for (int f = 0; f < N; ++f) {
        if (seen[r * p.C + c]) return {};
        seen[r * p.C + c] = 1;
        order.push_back(at[r * p.C + c]);
        int f1 = f + 1;
        c = md(c + p.icf + (f1 % p.R == 0 ? p.dicf : 0), p.C);
        r = md(r + p.irf + (f1 % p.C == 0 ? p.dirf : 0), p.R);
    }
    return order;
}

// ---- coherent demodulation -------------------------------------------------------------

inline cf interp(const std::vector<cf>& r, double pos) {
    long i = long(std::floor(pos));
    float f = float(pos - double(i));
    if (i < 1 || i + 2 >= long(r.size())) return cf(0, 0);
    cf p0 = r[i - 1], p1 = r[i], p2 = r[i + 1], p3 = r[i + 2];
    return p1 + 0.5f * f * (p2 - p0 + f * (2.f * p0 - 5.f * p1 + 4.f * p2 - p3 + f * (3.f * (p1 - p2) + p3 - p0)));
}

// Solves (A + ridge I) x = b for a small Hermitian A (Gaussian elimination, partial pivot).
inline std::vector<std::complex<double>> solve(std::vector<std::complex<double>> A, std::vector<std::complex<double>> b, int n) {
    double tr = 0;
    for (int i = 0; i < n; ++i) tr += A[i * n + i].real();
    for (int i = 0; i < n; ++i) A[i * n + i] += 1e-6 * tr / n + 1e-30;
    for (int k = 0; k < n; ++k) {
        int p = k;
        for (int i = k + 1; i < n; ++i)
            if (std::abs(A[i * n + k]) > std::abs(A[p * n + k])) p = i;
        if (p != k) {
            for (int j = 0; j < n; ++j) std::swap(A[k * n + j], A[p * n + j]);
            std::swap(b[k], b[p]);
        }
        for (int i = k + 1; i < n; ++i) {
            auto f = A[i * n + k] / A[k * n + k];
            for (int j = k; j < n; ++j) A[i * n + j] -= f * A[k * n + j];
            b[i] -= f * b[k];
        }
    }
    std::vector<std::complex<double>> x(n);
    for (int i = n - 1; i >= 0; --i) {
        auto s = b[i];
        for (int j = i + 1; j < n; ++j) s -= A[i * n + j] * x[j];
        x[i] = s / A[i * n + i];
    }
    return x;
}

// A known symbol: index (0 = the first symbol of the burst) and tribit value.
struct Known {
    int k;
    uint8_t v;
};

struct CoherentOpts {
    int ntaps = 7;      // taps each side, half a symbol apart (15 in all)
    int win = 0;        // > 0: re-train per `step` symbols on the knowns within +-win symbols
    int step = 48;
    // win > 0 only: a window with fewer than 3 x 15 known symbols is trained on the 2 x win
    // known symbols nearest it (else on all of them), and the normal equations are kept as
    // running sums as the window slides (BW3, docs/ale3g.md)
    bool nearest = false;
};

// Equalised symbols 0..nsym-1 of a burst, rotated so a tribit v sits at phase v*pi/4.
// Known symbols must be in increasing order; runs of 16 consecutive ones steer timing and
// phase. snr gets the error-vector SNR on the known symbols (dB); slope the samples per
// symbol of the timing law.
inline std::vector<cf> coherent(const std::vector<cf>& r, const std::vector<Known>& kn, double t0, double sps, int nsym,
                                const CoherentOpts& o, double* snr = nullptr, double* slope = nullptr) {
    // runs of 16
    std::vector<int> runs;  // index into kn of each run's first symbol
    for (size_t i = 0; i + 16 <= kn.size();) {
        if (kn[i + 15].k - kn[i].k == 15) { runs.push_back(int(i)); i += 16; }
        else ++i;
    }
    // timing: per-run slip around a running line fit
    std::vector<double> xs, ys, ws;
    double ct0 = t0, csps = sps;
    for (int ri : runs) {
        double best = -1, bd = 0;
        for (double d = -2; d <= 2.0001; d += 0.05) {
            cf c(0, 0);
            double e = 0;
            for (int j = 0; j < 16; ++j) {
                cf x = interp(r, ct0 + d + kn[ri + j].k * csps);
                c += x * std::conj(phasor(kn[ri + j].v));
                e += std::abs(x);
            }
            double v = e > 1e-30 ? std::abs(c) / e : 0;
            if (v > best) { best = v; bd = d; }
        }
        if (best <= 0.5) continue;
        double xm = kn[ri].k + 7.5;
        xs.push_back(xm); ys.push_back(ct0 + bd + xm * csps); ws.push_back(best * best);
        if (xs.size() >= 6) {
            size_t a0 = xs.size() > 40 ? xs.size() - 40 : 0;
            double sw = 0, sx = 0, sy = 0, sxx = 0, sxy = 0;
            for (size_t i = a0; i < xs.size(); ++i) {
                double w = std::sqrt(ws[i]);
                sw += w; sx += w * xs[i]; sy += w * ys[i]; sxx += w * xs[i] * xs[i]; sxy += w * xs[i] * ys[i];
            }
            double den = sw * sxx - sx * sx;
            if (den > 0) {
                double a = (sw * sxy - sx * sy) / den, b = (sy - a * sx) / sw;
                if (std::fabs(a / SPS - 1) < 0.01) { csps = a; ct0 = b; }
            }
        }
    }
    double la = sps, lb = t0;
    std::vector<double> res;
    if (xs.size() >= 2) {
        double sw = 0, sx = 0, sy = 0, sxx = 0, sxy = 0;
        for (size_t i = 0; i < xs.size(); ++i) { sw += 1; sx += xs[i]; sy += ys[i]; sxx += xs[i] * xs[i]; sxy += xs[i] * ys[i]; }
        double den = sw * sxx - sx * sx;
        if (den > 0) { la = (sw * sxy - sx * sy) / den; lb = (sy - la * sx) / sw; }
        std::vector<double> raw(xs.size());
        for (size_t i = 0; i < xs.size(); ++i) raw[i] = ys[i] - (lb + la * xs[i]);
        res.resize(raw.size());
        for (long i = 0; i < long(raw.size()); ++i) {  // 9-point moving average, edges held
            double s = 0;
            for (long j = i - 4; j <= i + 4; ++j) s += raw[size_t(std::clamp(j, 0L, long(raw.size()) - 1))];
            res[size_t(i)] = raw.size() > 9 ? s / 9 : raw[size_t(i)];
        }
    }
    auto lerp = [](const std::vector<double>& x, const std::vector<double>& y, double k) {
        if (x.empty()) return 0.0;
        if (k <= x.front()) return y.front();
        if (k >= x.back()) return y.back();
        size_t j = size_t(std::upper_bound(x.begin(), x.end(), k) - x.begin());
        double f = (k - x[j - 1]) / (x[j] - x[j - 1]);
        return y[j - 1] + f * (y[j] - y[j - 1]);
    };
    auto tpos = [&](double k) { return lb + la * k + lerp(xs, res, k); };
    if (slope) *slope = la;
    const int NT = 2 * o.ntaps + 1;
    std::vector<cf> X(size_t(nsym) * NT);
    for (int k = 0; k < nsym; ++k) {
        double p = tpos(k);
        for (int j = 0; j < NT; ++j) X[size_t(k) * NT + j] = interp(r, p + (j - o.ntaps) * 0.5 * SPS);
    }
    // carrier: offset from the first contiguous runs, then the phase of every run
    std::vector<double> pk, pv;
    for (int ri : runs) {
        cf c(0, 0);
        for (int j = 0; j < 16; ++j) c += X[size_t(kn[ri + j].k) * NT + o.ntaps] * std::conj(phasor(kn[ri + j].v));
        pk.push_back(kn[ri].k + 7.5);
        pv.push_back(std::arg(c));
    }
    double w0 = 0;
    {
        size_t run = 1;
        while (run < pk.size() && pk[run] - pk[run - 1] == 16) ++run;
        if (run >= 3) {
            std::vector<double> u(run);
            u[0] = pv[0];
            for (size_t i = 1; i < run; ++i) {
                double d = pv[i] - pv[i - 1];
                d -= 2 * M_PI * std::round(d / (2 * M_PI));
                u[i] = u[i - 1] + d;
            }
            double sx = 0, sy = 0, sxx = 0, sxy = 0;
            for (size_t i = 0; i < run; ++i) { sx += pk[i]; sy += u[i]; sxx += pk[i] * pk[i]; sxy += pk[i] * u[i]; }
            w0 = (run * sxy - sx * sy) / (run * sxx - sx * sx);
        }
    }
    std::vector<double> pr(pv.size());  // phase less the offset, unwrapped
    for (size_t i = 0; i < pv.size(); ++i) {
        double v = pv[i] - w0 * pk[i];
        if (i) { double d = v - pr[i - 1]; d -= 2 * M_PI * std::round(d / (2 * M_PI)); v = pr[i - 1] + d; }
        pr[i] = v;
    }
    for (int k = 0; k < nsym; ++k) {
        double ph = lerp(pk, pr, k) + w0 * k;
        cf rot(float(std::cos(ph)), float(-std::sin(ph)));
        for (int j = 0; j < NT; ++j) X[size_t(k) * NT + j] *= rot;
    }
    // least squares
    auto train = [&](size_t lo, size_t hi) {
        std::vector<std::complex<double>> A(size_t(NT) * NT), b(NT);
        for (size_t i = lo; i < hi; ++i) {
            const cf* x = &X[size_t(kn[i].k) * NT];
            std::complex<double> t = phasor(kn[i].v);
            for (int a = 0; a < NT; ++a) {
                std::complex<double> xa = std::conj(std::complex<double>(x[a]));
                b[a] += xa * t;
                for (int c = 0; c < NT; ++c) A[size_t(a) * NT + c] += xa * std::complex<double>(x[c]);
            }
        }
        return solve(A, b, NT);
    };
    std::vector<cf> y(nsym);
    auto apply = [&](const std::vector<std::complex<double>>& w, int k0, int k1) {
        for (int k = k0; k < k1 && k < nsym; ++k) {
            std::complex<double> s = 0;
            for (int j = 0; j < NT; ++j) s += std::complex<double>(X[size_t(k) * NT + j]) * w[j];
            y[k] = cf(float(s.real()), float(s.imag()));
        }
    };
    if (o.win <= 0) {
        apply(train(0, kn.size()), 0, nsym);
    } else if (!o.nearest) {
        for (int b0 = 0; b0 < nsym; b0 += o.step) {
            double c = b0 + o.step / 2.0;
            size_t lo = size_t(std::lower_bound(kn.begin(), kn.end(), c - o.win, [](const Known& a, double v) { return a.k < v; }) - kn.begin());
            size_t hi = size_t(std::upper_bound(kn.begin(), kn.end(), c + o.win, [](double v, const Known& a) { return v < a.k; }) - kn.begin());
            if (hi - lo < size_t(3 * NT)) { lo = 0; hi = kn.size(); }
            apply(train(lo, hi), b0, b0 + o.step);
        }
    } else {
        std::vector<std::complex<double>> A(size_t(NT) * NT), bb(NT);
        auto acc = [&](size_t i, double sgn) {
            const cf* x = &X[size_t(kn[i].k) * NT];
            std::complex<double> t = phasor(kn[i].v);
            for (int a = 0; a < NT; ++a) {
                std::complex<double> xa = std::conj(std::complex<double>(x[a])) * sgn;
                bb[a] += xa * t;
                for (int c = 0; c < NT; ++c) A[size_t(a) * NT + c] += xa * std::complex<double>(x[c]);
            }
        };
        size_t clo = 0, chi = 0;
        const size_t want = std::min(kn.size(), size_t(2 * o.win));
        for (int b0 = 0; b0 < nsym; b0 += o.step) {
            double c = b0 + o.step / 2.0;
            size_t lo = size_t(std::lower_bound(kn.begin(), kn.end(), c - o.win, [](const Known& a, double v) { return a.k < v; }) - kn.begin());
            size_t hi = size_t(std::upper_bound(kn.begin(), kn.end(), c + o.win, [](double v, const Known& a) { return v < a.k; }) - kn.begin());
            if (hi - lo < size_t(3 * NT)) {  // the 2 x win known symbols nearest the window
                size_t mid = size_t(std::lower_bound(kn.begin(), kn.end(), c, [](const Known& a, double v) { return a.k < v; }) - kn.begin());
                lo = mid > want / 2 ? mid - want / 2 : 0;
                hi = std::min(kn.size(), lo + want);
                lo = hi > want ? hi - want : 0;
            }
            if (lo >= chi || hi <= clo || lo < clo || hi < chi) {  // not a forward slide: start again
                std::fill(A.begin(), A.end(), 0.0);
                std::fill(bb.begin(), bb.end(), 0.0);
                for (size_t i = lo; i < hi; ++i) acc(i, 1.0);
            } else {
                for (size_t i = chi; i < hi; ++i) acc(i, 1.0);
                for (size_t i = clo; i < lo; ++i) acc(i, -1.0);
            }
            clo = lo;
            chi = hi;
            apply(solve(A, bb, NT), b0, b0 + o.step);
        }
    }
    // residual phase per run on the output
    std::vector<double> qk, qv;
    for (int ri : runs) {
        cf c(0, 0);
        for (int j = 0; j < 16; ++j) c += y[kn[ri + j].k] * std::conj(phasor(kn[ri + j].v));
        qk.push_back(kn[ri].k + 7.5);
        double v = std::arg(c);
        if (!qv.empty()) { double d = v - qv.back(); d -= 2 * M_PI * std::round(d / (2 * M_PI)); v = qv.back() + d; }
        qv.push_back(v);
    }
    for (int k = 0; k < nsym; ++k) {
        double ph = lerp(qk, qv, k);
        y[k] *= cf(float(std::cos(ph)), float(-std::sin(ph)));
    }
    if (snr) {
        double e = 0;
        for (const Known& q : kn) e += std::norm(y[q.k] - phasor(q.v));
        *snr = kn.empty() ? 0 : 10 * std::log10(double(kn.size()) / std::max(e, 1e-12));
    }
    return y;
}

// ---- Walsh-16 symbols ------------------------------------------------------------------

// Chip j of Walsh word w is 0 or 4 (13.5.5-1): 4 when popcount(j & w) is odd.
inline int walsh_chip(int w, int j) { return __builtin_popcount(unsigned(w & j)) & 1 ? 4 : 0; }

// Metrics of the 16 words for one 16-chip group (already de-spread; may be summed over
// repeats): real part of the correlation with +-1 chips.
inline std::array<double, 16> walsh_metrics(const cf* y) {
    std::array<double, 16> m{};
    cf a[16];
    for (int j = 0; j < 16; ++j) a[j] = y[j];
    for (int h = 1; h < 16; h <<= 1)
        for (int i = 0; i < 16; i += 2 * h)
            for (int j = i; j < i + h; ++j) { cf u = a[j], v = a[j + h]; a[j] = u + v; a[j + h] = u - v; }
    for (int w = 0; w < 16; ++w) m[w] = a[w].real();
    return m;
}

// Four soft bits b3 b2 b1 b0 (b3 first, as fetched) from word metrics, max-log.
inline void walsh_llr(const std::array<double, 16>& m, float* out) {
    for (int bi = 0; bi < 4; ++bi) {
        int bit = 3 - bi;
        double a0 = -1e300, a1 = -1e300;
        for (int w = 0; w < 16; ++w) {
            if ((w >> bit) & 1) a1 = std::max(a1, m[w]);
            else a0 = std::max(a0, m[w]);
        }
        out[bi] = float(a0 - a1);
    }
}

// ---- tables shared with the encoder (src/ale3g_encode.h) --------------------------------

// BW2 Gray coding, Table 13.6.6-1, inverted: BW2_GRAY_TO_MOD[g] is the modulation symbol
// whose Gray code is g.
inline constexpr int BW2_GRAY_TO_MOD[8] = {0, 1, 3, 2, 6, 7, 5, 4};

// Two BW3 variants are seen in T9 (docs/ale3g.md): Edition 1's (on-air) and the one in the
// type-named test files, whose PN differs and whose four coded bits map to the Walsh word
// in the reverse order (b0 first). Both are measured, each by its CRC-32.
struct Bw3Variant {
    const char* name;
    uint8_t pn[32];
    bool reversed;
};
inline const Bw3Variant BW3_ED1 = [] {
    Bw3Variant v{"Ed.1", {}, false};
    std::copy(BW3_PN, BW3_PN + 32, v.pn);
    return v;
}();
inline const Bw3Variant BW3_T9F{"T9 test-file generator (not Ed.1: other PN, coded bits b0 first)",
                                {0, 7, 1, 1, 3, 1, 6, 4, 2, 5, 4, 3, 3, 5, 0, 6, 6, 2, 0, 1, 6, 6, 0, 1, 3, 6, 7, 2, 7, 5, 3, 2},
                                true};
// The reversed variant: chip j of a block carries Walsh position BW3_REV4[j].
inline constexpr int BW3_REV4[16] = {0, 8, 4, 12, 2, 10, 6, 14, 1, 9, 5, 13, 3, 11, 7, 15};

// Table 13.7.4-1: n (payload bytes), rows R, columns C. Its other entries are the same for
// every n: stuff row step 7, column step 0, deltas 0 and 1; fetch row step 1, column step
// -7, deltas 0 and -7.
inline constexpr int BW3_TABLE[4][3] = {{64, 24, 24}, {128, 32, 34}, {256, 44, 48}, {512, 64, 65}};

// The measured fetch rule for an R x C BW3 interleaver: the table's stuff and fetch steps,
// with the delta column increment of the fetch set so that each R fetches end one column
// on, -7R + delta = 1 (mod C). It gives -6 for 64x65 and -20 for 61x64, the values all four
// n = 512 bursts and the n = 480 burst in T9 pass their CRC-32 with (measured;
// docs/ale3g.md). It is inferred for other sizes.
inline Interleaver bw3_rule_interleaver(int R, int C) {
    int d = ((1 + 7 * R) % C + C) % C;
    if (d > C / 2) d -= C;
    return Interleaver{R, C, 7, 0, 0, 1, 1, -7, 0, d};
}

// Interleaver candidates for n, the CRC-32 deciding among them:
//  1. Table 13.7.4-1 as printed, where it lists n (64, 128, 256, 512) and makes a permutation.
//     For 256 and 512 it does not: its delta column increment of the fetch (-7) revisits cells.
//  2. The fetch rule above on every R x C split of 8n + 64 bits with R prime to 7.
inline std::vector<Interleaver> bw3_interleavers(int n) {
    std::vector<Interleaver> out;
    const int N = 8 * n + 64;
    for (auto& t : BW3_TABLE)
        if (t[0] == n) {
            Interleaver il{t[1], t[2], 7, 0, 0, 1, 1, -7, 0, -7};
            if (!fetch_order(il).empty()) out.push_back(il);
        }
    for (int R = 8; R * R <= 25 * N; ++R) {
        if (N % R || R % 7 == 0) continue;
        int C = N / R;
        if (5 * R < C) continue;
        Interleaver il = bw3_rule_interleaver(R, C);
        if (!fetch_order(il).empty()) out.push_back(il);
    }
    return out;
}

}  // namespace ale3g
