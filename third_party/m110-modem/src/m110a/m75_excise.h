// m75_excise.h - narrowband interference excision in front of the 75 bps receiver.
//
// Copyright (C) the pennington_m110a_demod authors.
// Licensed under the GNU General Public License v3.0, the same as this repository's
// LICENSE file. SPDX-License-Identifier: GPL-3.0-only
//
// STANAG 4415 asks a 75 bps receiver to work through narrowband interference: up to 4
// tones, a swept CW, FSK and SSB voice, 20 to 40 dB above the wanted signal (secondary
// sources: docs/m110a-75bps.md). The 75 bps signal spreads its power over about 2.4 kHz,
// so an interferer that is strong in a few frequency bins can be cut out there at a small
// cost to the wanted signal. Design:
//
//  - Weighted overlap-add with periodic Hann analysis and synthesis. At 48 kHz
//    a 4096-point transform follows changes in speech over 85 ms. Quarter-window
//    hops give four overlapping squared Hann windows summing to 3/2. Tapering
//    the inverse transform limits leakage from frame edges.
//  - Floor: median bin power over carrier +/- 1000 Hz (the flat part of the
//    RRC spectrum) pooled over the frames 32 either side, divided by ln 2 (the median of an
//    exponential is ln 2 times its mean). At 48 kHz this covers about 1.4 s.
//  - Detection: a frame is hit when any bin within carrier +/- 1650 Hz (the signal's band)
//    holds more than `detect_db` (20 dB) over its floor. Noise and the 75 bps signal give
//    exponential bin powers: exceeding 100 times the mean has probability e^-100, so a
//    signal with no narrowband interference is never touched, and the receiver sees the
//    input itself, sample for sample.
//  - Weighting: in a hit frame and the frames either side, each in-band bin with local power above `keep`
//    (0.5) times the floor is scaled in amplitude by keep x floor / power. That is about the
//    weight a combiner gives a bin whose interference outweighs the signal (weight in
//    proportion to S / (S + I) on amplitude): a tone 50 dB up is left at -50 dB, a bin a
//    little over the floor loses little. Tones and sweeps are cut where they are; the
//    harmonics of a voice are cut harmonic by harmonic. FSK's keying splatters across the
//    band, which this cannot clear: cm_cancel below takes it.

#ifndef M110A_M75_EXCISE_H
#define M110A_M75_EXCISE_H

#include "m110a/m75_parallel.h"
#include <algorithm>
#include <array>
#include <cmath>
#include <complex>
#include <vector>

namespace m110a {
namespace m75 {

struct ExciseTuning {
    double detect_db = 20.0;     // a frame is hit when a bin holds this much over the floor
    double keep = 0.5;           // in hit frames, a bin of power p above keep x floor is scaled to (keep x floor)^2 / p
    double band_hz = 1650.0;     // excision band: carrier +/- this
    double floor_band_hz = 1000.0;  // floor estimated over carrier +/- this
    int floor_frames = 32;       // floor pooled over this many frames either side
    double window_s = 0.08;      // analysis window, rounded up to a power of two
};

/// The excision constants ModemRX's 75 bps path uses. A test tool may change them; ModemRX
/// itself never does.
inline ExciseTuning& default_excise_tuning() {
    static ExciseTuning t;
    return t;
}

struct ExciseStats {
    long frames = 0, hit_frames = 0;
    double cut_share = 0.0;      // share of in-band bin-frames scaled down
};

namespace detail {

inline void fft_inplace(std::vector<std::complex<float>>& a, bool inverse) {
    const size_t n = a.size();
    for (size_t i = 1, j = 0; i < n; i++) {
        size_t bit = n >> 1;
        for (; j & bit; bit >>= 1) j ^= bit;
        j ^= bit;
        if (i < j) std::swap(a[i], a[j]);
    }
    for (size_t len = 2; len <= n; len <<= 1) {
        const double ang = 2.0 * M_PI / static_cast<double>(len) * (inverse ? 1 : -1);
        const std::complex<double> wl(std::cos(ang), std::sin(ang));
        for (size_t i = 0; i < n; i += len) {
            std::complex<double> w(1.0, 0.0);
            for (size_t j = 0; j < len / 2; j++) {
                const std::complex<float> u = a[i + j];
                const std::complex<float> v = a[i + j + len / 2] * std::complex<float>(w);
                a[i + j] = u + v;
                a[i + j + len / 2] = u - v;
                w *= wl;
            }
        }
    }
    if (inverse)
        for (auto& v : a) v /= static_cast<float>(n);
}

}  // namespace detail

// Complete spectra, floors and overlap-add frames have different lookahead.
struct ExciseState {
    std::vector<float> pw;
    std::vector<double> fl;
    std::vector<char> hit;
    long spectra = 0, floors = 0, summed = 0;
    long nhit = 0, cut = 0, inb = 0;
    size_t ready = 0;
};

/**
 * Excise narrowband interference from rf (real passband, sample rate fs, 75 bps carrier at
 * `carrier`). Returns true and fills `out` when any frame was hit; returns false and leaves
 * `out` untouched when nothing was found (the caller then uses rf as it is).
 */
inline bool excise(const std::vector<float>& rf, float fs, float carrier, std::vector<float>& out,
                   ExciseStats* stats = nullptr, const ExciseTuning& t = default_excise_tuning(),
                   ExciseState* stream = nullptr, bool eof = true) {
    ExciseState local;
    auto& state = stream ? *stream : local;
    size_t N = 1;
    while (N < static_cast<size_t>(t.window_s * fs)) N <<= 1;
    const size_t H = N / 4;
    if (!H) return false;
    if (rf.size() < N) return false;
    const double df = fs / static_cast<double>(N);
    const long k_lo = std::max(1L, static_cast<long>(std::floor((carrier - t.band_hz) / df)));
    const long k_hi = std::min(static_cast<long>(N / 2) - 1, static_cast<long>(std::ceil((carrier + t.band_hz) / df)));
    const long f_lo = std::max(k_lo, static_cast<long>(std::floor((carrier - t.floor_band_hz) / df)));
    const long f_hi = std::min(k_hi, static_cast<long>(std::ceil((carrier + t.floor_band_hz) / df)));
    if (k_hi <= k_lo || f_hi <= f_lo) return false;
    const long nb = k_hi - k_lo + 1;

    std::vector<float> win(N);
    for (size_t i = 0; i < N; i++) win[i] = static_cast<float>(0.5 - 0.5 * std::cos(2.0 * M_PI * i / N));  // periodic Hann
    // Frames start at -3H so the first sample also has full coverage.
    const long nf = static_cast<long>(rf.size() / H) + (eof ? 4 : 0);
    if (!eof && nf == state.spectra) return state.nhit > 0;
    auto& pw = state.pw;
    pw.resize(static_cast<size_t>(nf) * nb);
    std::vector<std::complex<float>> buf(N);
    auto frame = [&](long f) {
        const long s0 = (f - 3) * static_cast<long>(H);
        for (size_t i = 0; i < N; i++) {
            const long s = s0 + static_cast<long>(i);
            buf[i] = (s >= 0 && s < static_cast<long>(rf.size())) ? std::complex<float>(rf[s] * win[i], 0.0f)
                                                                  : std::complex<float>(0.0f, 0.0f);
        }
        detail::fft_inplace(buf, false);
    };
    for (long f = state.spectra; f < nf; f++) {
        frame(f);
        for (long k = 0; k < nb; k++) {
            pw[f * nb + k] = std::norm(buf[k_lo + k]);
        }
    }
    // floor per frame: pooled median over the floor band, frames f +/- floor_frames
    state.spectra = nf;
    const long floors = eof ? nf : std::max(0L, nf - t.floor_frames);
    auto& fl = state.fl;
    fl.resize(floors);
    std::vector<float> pool;
    const long fb0 = f_lo - k_lo, fb1 = f_hi - k_lo;
    for (long f = state.floors; f < floors; f++) {
        pool.clear();
        for (long g = std::max(0L, f - t.floor_frames); g <= std::min(nf - 1, f + t.floor_frames); g++)
            for (long k = fb0; k <= fb1; k++) pool.push_back(pw[g * nb + k]);
        std::nth_element(pool.begin(), pool.begin() + pool.size() / 2, pool.end());
        fl[f] = pool[pool.size() / 2] / std::log(2.0);
    }
    const double det = std::pow(10.0, t.detect_db / 10.0);
    auto& hit = state.hit;
    hit.resize(floors);
    long& nhit = state.nhit;
    for (long f = state.floors; f < floors; f++) {
        if (fl[f] <= 0.0) continue;
        // A broadband burst can raise even the pooled median and mask
        // further hits. After detecting interference, limit the rise to twice the recent
        // RMS (four times the power). A clean onset still uses its own floor.
        if (t.floor_frames > 0 && f >= 2 * t.floor_frames && nhit > 0) {
            pool.assign(fl.begin() + f - 2 * t.floor_frames, fl.begin() + f);
            auto mid = pool.begin() + t.floor_frames;
            std::nth_element(pool.begin(), mid, pool.end());
            if (*mid > 0) fl[f] = std::min(fl[f], 4.0 * *mid);
        }
        for (long k = 0; k < nb && !hit[f]; k++)
            if (pw[f * nb + k] > det * fl[f]) hit[f] = 1;
        nhit += hit[f];
    }
    if (stats) { stats->frames = nf; stats->hit_frames = nhit; stats->cut_share = 0.0; }
    state.floors = floors;
    if (nhit == 0 && eof) return false;

    // weight the bins of hit frames and their neighbours; resynthesise every frame
    // Even a late hit selects the resynthesised audio from the beginning.
    const long summed = eof ? nf : std::max(0L, floors - 1);
    if (!stream) out.clear();
    out.resize(eof ? rf.size() : summed * H, 0.0f);
    long& cut = state.cut;
    long& inb = state.inb;
    for (long f = state.summed; f < summed; f++) {
        const bool w = hit[f] || (f > 0 && hit[f - 1]) || (f + 1 < nf && hit[f + 1]);
        frame(f);
        if (w) {
            const double th = t.keep * fl[f];
            for (long k = 0; k < nb; k++) {
                // Average over the Hann main lobe (first nulls at +/-2 bins).
                // A single low periodogram sample inside a band of speech
                // is poor evidence of a gap in the interference.
                const long lo = std::max(0L, k - 2), hi = std::min(nb - 1, k + 2);
                double p = 0;
                for (long j = lo; j <= hi; ++j) p += pw[f * nb + j];
                p /= hi - lo + 1;
                inb++;
                if (p > th && p > 0.0) {
                    const float g = static_cast<float>(th / p);
                    buf[k_lo + k] *= g;
                    buf[N - (k_lo + k)] *= g;  // the conjugate bin, so the frame stays real
                    cut++;
                }
            }
        }
        detail::fft_inplace(buf, true);
        const long s0 = (f - 3) * static_cast<long>(H);
        for (size_t i = 0; i < N; i++) {
            const long s = s0 + static_cast<long>(i);
            if (s >= 0 && s < static_cast<long>(out.size())) out[s] += buf[i].real() * win[i] * (2.0f / 3.0f);
        }
    }
    state.summed = summed;
    state.ready = eof ? rf.size() : std::max(0L, summed - 3) * H;
    if (stats) stats->cut_share = inb ? static_cast<double>(cut) / inb : 0.0;
    return nhit > 0;
}

// The global band mask couples even the first sample to the last. Stream the
// bit reversal and first butterflies as their second operands arrive. Crossing
// a power of two changes the pairing, so restart at the new half-length.
struct CmStream {
    using C = std::complex<float>;
    std::vector<C> z, roots;
    size_t fed = 0;

    void push(const std::vector<float>& rf, bool pad = false) {
        size_t n = 2;
        while (n < rf.size()) n *= 2;
        if (n != z.size()) {
            z.resize(n);
            fed = n / 2;

            // Same double recurrence and float conversion as fft_inplace.
            for (size_t h = std::max<size_t>(1, roots.size()); h < n; h *= 2) {
                roots.resize(h * 2);
                const double ang = -M_PI / h;
                const std::complex<double> wl(std::cos(ang), std::sin(ang));
                std::complex<double> w(1, 0);
                for (size_t j = 0; j < h; j++, w *= wl) roots[h + j] = C(w);
            }
        }
        // Low input bits become high output bits. Each stride therefore
        // owns complete subtransforms even when EOF supplies a long zero pad.
        const size_t stride = pad && n >= 8192 ? 8 : 1;
        const size_t end = pad ? n : rf.size();
        auto pairs = [&](long begin, long stop) {
            for (long lane = begin; lane < stop; lane++) {
                size_t reversed = 0;
                for (size_t i = fed + lane, bit = 1; bit < n / 2; bit *= 2)
                    reversed = 2 * reversed + !!(i & bit);
                reversed *= 2;
                for (size_t i = fed + lane; i < end; i += stride) {
                    const C u(rf[i - n / 2], 0);
                    const C v = C(i < rf.size() ? rf[i] : 0, 0) * roots[1];
                    z[reversed] = u + v;
                    z[reversed + 1] = u - v;
                    for (size_t h = 2; h < 1024 && (reversed & h); h *= 2)
                        stage(h, reversed + 2 - 2 * h, 0, h, false);
                    size_t bit = n / (2 * stride);
                    while (reversed & bit) { reversed ^= bit; bit /= 2; }
                    reversed ^= bit;
                }
            }
        };
        if (stride > 1) detail::ranges(0, stride, pairs);
        else pairs(0, 1);
        fed = end;
    }

    void stage(size_t h, size_t base, size_t from, size_t to, bool inverse) {
        for (size_t j = from; j < to; j++) {
            const C u = z[base + j], w = roots[h + j];
            const C v = z[base + j + h] * (inverse ? std::conj(w) : w);
            z[base + j] = u + v;
            z[base + j + h] = u - v;
        }
    }

    void transform(bool inverse) {
        const size_t n = z.size();
        if (inverse) {
            const size_t block = std::min<size_t>(1024, n);
            detail::ranges(0, n / block, [&](size_t begin, size_t end) {
                for (size_t b = begin; b < end; b++)
                    for (size_t h = 1; h < block; h *= 2)
                        for (size_t i = 0; i < block; i += 2 * h)
                            stage(h, b * block + i, 0, h, true);
            });
        }
        for (size_t h = 1024; h < n; h *= 2) {
            detail::ranges(0, n / 2, [&](size_t begin, size_t end) {
                while (begin < end) {
                    const size_t j = begin % h, count = std::min(h - j, end - begin);
                    stage(h, 2 * (begin - j), j, j + count, inverse);
                    begin += count;
                }
            });
        }
    }
};

struct CmTuning {
    double band_hz = 1650.0;   // the analytic signal is kept to carrier +/- this
    double window_s = 0.5;     // envelope steadiness judged per window
    double max_cov = 0.2;      // a window is constant-envelope when std / mean of |z| is below this
    double min_share = 0.25;   // ... and the canceller runs when this share of windows is
    double amp_s = 0.01;       // the interferer's amplitude: |z| averaged over this
};

/**
 * Constant-modulus cancellation, for an interferer far stronger than the 75 bps signal
 * whose envelope is constant (FSK, CW, a swept CW). On the analytic signal z = I + w kept
 * to the signal's band, with I = A e^{j theta} and |w| << A, z - A z / |z| leaves
 * e^{j theta} Re(w e^{-j theta}) = (w + e^{2 j theta} w*) / 2: half of the signal and of the
 * noise, plus their conjugate image moved by twice the interferer's phase, which the
 * scrambled Walsh demodulator sees as noise. The interferer itself is gone whatever its
 * frequency does, where bin weighting leaves FSK's keying splatter across the band.
 * A is |z| averaged over amp_s. Applied in the windows where |z| is steady (std / mean
 * below max_cov; the 75 bps signal alone or noise give about 0.5); returns false and
 * leaves `out` untouched when fewer than min_share of the windows are.
 */
inline bool cm_cancel(const std::vector<float>& rf, float fs, float carrier, std::vector<float>& out,
                      double* share = nullptr, const CmTuning& t = CmTuning(), CmStream* stream = nullptr) {
    const size_t n = rf.size();
    if (n < static_cast<size_t>(2 * t.window_s * fs)) return false;
    size_t N = 1;
    while (N < n) N <<= 1;
    std::vector<std::complex<float>> z(N);
    if (stream) {
        stream->push(rf, true);
        stream->transform(false);
    } else {
        for (size_t i = 0; i < n; i++) z[i] = rf[i];
        detail::fft_inplace(z, false);
    }
    const double df = fs / static_cast<double>(N);
    auto mask = [&](size_t begin, size_t end) {
        size_t j = 0;
        for (size_t bit = 1; bit < N; bit *= 2) j = 2 * j + !!(begin & bit);
        for (size_t k = begin; k < end; k++) {
            const double f = k < N / 2 ? k * df : -1.0;
            const float gain = (f >= carrier - t.band_hz && f <= carrier + t.band_hz) ? 2.0f : 0.0f;
            if (stream) {
                z[j] = stream->z[k] * gain;
                size_t bit = N / 2;
                while (j & bit) { j ^= bit; bit /= 2; }
                j ^= bit;
            } else z[k] *= gain;
        }
    };
    if (stream) detail::ranges(0, N, mask);
    else mask(0, N);
    if (stream) {
        z.swap(stream->z);
        stream->transform(true);
        z.swap(stream->z);
        for (auto& v : z) v /= static_cast<float>(N);
    } else detail::fft_inplace(z, true);
    z.resize(n);
    std::vector<float> env(n);
    for (size_t i = 0; i < n; i++) env[i] = std::abs(z[i]);
    const size_t W = static_cast<size_t>(t.window_s * fs);
    const size_t nw = n / W;
    std::vector<char> cm(nw + 1, 0);
    size_t ncm = 0;
    for (size_t w = 0; w < nw; w++) {
        double s = 0.0, s2 = 0.0;
        for (size_t i = w * W; i < (w + 1) * W; i++) { s += env[i]; s2 += double(env[i]) * env[i]; }
        const double m = s / W, v = std::max(0.0, s2 / W - m * m);
        cm[w] = m > 0.0 && std::sqrt(v) / m < t.max_cov;
        ncm += cm[w];
    }
    if (share) *share = nw ? static_cast<double>(ncm) / nw : 0.0;
    if (nw == 0 || ncm < t.min_share * nw) return false;
    cm[nw] = nw ? cm[nw - 1] : 0;  // the tail follows the last whole window
    // A: running mean of |z| over amp_s, centred
    const size_t L = std::max<size_t>(1, static_cast<size_t>(t.amp_s * fs));
    std::vector<double> cs(n + 1, 0.0);
    for (size_t i = 0; i < n; i++) cs[i + 1] = cs[i] + env[i];
    out.assign(n, 0.0f);
    for (size_t i = 0; i < n; i++) {
        if (!cm[std::min(nw, i / W)] || env[i] <= 0.0f) { out[i] = z[i].real(); continue; }
        const size_t a = i >= L / 2 ? i - L / 2 : 0, b = std::min(n, i + L / 2 + 1);
        const double A = (cs[b] - cs[a]) / static_cast<double>(b - a);
        out[i] = static_cast<float>(z[i].real() * (1.0 - A / env[i]));
    }
    return true;
}

}  // namespace m75
}  // namespace m110a

#endif  // M110A_M75_EXCISE_H
