// m75_rx.h - MIL-STD-188-110A serial tone 75 bps (75S, 75L) receiver.
//
// Copyright (C) the pennington_m110a_demod authors.
// Licensed under the GNU General Public License v3.0, the same as this repository's
// LICENSE file. SPDX-License-Identifier: GPL-3.0-only
//
// The waveform is MIL-STD-188-110D 5.3.2 at 75 bps (src/m110a/m75_codec.h). This file is
// the demodulator; the standard leaves its design open. Design (docs/m110a-75bps.md):
//
//  - m75::acquire (src/m110a/m75_acq.h) finds the end of the preamble, the carrier
//    offset and D1/D2 by integrating whole preamble frames, well below the SNR where the
//    shared BrainDecoder acquisition gives out. The data starts at the end of the preamble.
//  - Each set of 32 symbols carries one of four orthogonal Walsh words, scrambled. The
//    matched-filter output is descrambled and correlated with the four words at every
//    tap of a delay window (a quarter symbol apart, +/-6 ms about the preamble timing);
//    each word's metric is its correlation energy summed over the taps, weighted by the
//    channel's power-delay profile less the noise floor. That is a non-coherent RAKE:
//    the phase may wander from set to set (fading, residual offset) and every path's
//    energy counts.
//  - The profile starts from the last preamble frame (known symbols) and follows the
//    winning word's tap energies; the noise floor follows the losing words'. The window
//    re-centres on the profile, so clock drift over a long message is followed.
//  - Soft bits per set come from the four metrics through Table IX (max-log), then
//    deinterleave and K=7 Viterbi (m75::decode_soft). The message ends at the EOM, or
//    without it at the last interleaver block the signal covers.
//  - success: the decoded bits, coded again, agree with the hard channel decisions on
//    all but a fraction p of the message's coded bits, quality_db = 10 log10((1-p)/p) at
//    least 10.5 dB; on the worst interleaver block at least 6.5 dB (75L) or 7.0 dB (75S)
//    (a fade longer than the 0.6 s interleaver decodes wrong while the message as a whole
//    still agrees well); and the decoded path clear of its runner-ups: the sum over the
//    message's bits of exp(-|L| / 8), L the max-log reliability (m75::bit_reliability), at
//    most 0.07. That sum grows with the message's length, so a long message needs more
//    margin than a short one, which p alone does not ask (docs/m110a-75bps.md, "Success").

#ifndef M110A_M75_RX_H
#define M110A_M75_RX_H

#include "api/modem_rx.h"
#include "dsp/fir_filter.h"
#include "m110a/brain_preamble.h"
#include "m110a/m75_acq.h"
#include "m110a/m75_codec.h"
#include "m110a/m75_excise.h"
#include "m110a/mode_config.h"

#include <algorithm>
#include <array>
#include <cmath>
#include <complex>
#include <cstdio>
#include <iostream>
#include <memory>
#include <numeric>
#include <string>
#include <vector>

namespace m110a {
namespace m75 {

/// Receiver constants. Chosen and checked on the AWGN and Watterson sweeps of
/// test/m75/m75_sweep.py (docs/m110a-75bps.md).
struct RxTuning {
    double window_ms = 12.0;        // delay window either side of the preamble timing (FFI: spreads to 12 ms)
    double profile_alpha = 0.03;    // per-set update of the tap energy profile (the mean
                                    // power-delay profile weighs square-law combining)
    double weight_floor = 2.0;      // tap weight = profile - weight_floor x noise floor, >= 0
    double noise_beta = 0.02;       // per-set update of the noise floor
    double soft_scale = 16.0;       // soft bit = scale * (sqrt M0 - sqrt M1) / sqrt(noise)
    double min_quality_db = 10.5;   // success: quality_db = 10 log10((1 - p) / p) at least this
    double min_block_quality_db = 6.5;  // ... and the same over the worst interleaver block (75L)
    double min_block_quality_db_75s = 7.0;  // ... (75S: a 90-bit block of 14-18% channel errors
                                            //  is where a 75S decode goes wrong unseen)
    double max_unreliable = 0.07;   // ... and sum over the message's bits of exp(-|L| / reliability_scale)
    double reliability_scale = 8.0; //     at most this (|L|: max-log reliability, m75::bit_reliability)
    double signal_ratio = 2.0;      // a set carries signal when (Mwin - Mlose) / noise >= this
    bool excise = true;             // narrowband interference excision (m75_excise.h) in front
    double alt_profile_alpha = 0.01;  // a second decode with this profile update when the first
                                      // is not clean; the better kept (0: none)
    double max_drift_ppm = 0.0;     // window re-centring at most this clock error (0: no limit)
    double alt_max_drift_ppm = 200.0;  // ... in the second decode: under slow fading the profile's
                                       // centroid swings between the paths, which is not drift
    double centre_alpha = 0.02;     // per-set update of the profile the window centres on
    double alt_centre_alpha = 0.002;  // ... in the second decode (about 13 s: the mean profile)
    double alt_window_ms = 16.0;    // the second decode's delay window, either side
    bool per_tap_noise = false;     // tap weights over the losing words' energy at the tap
    bool alt_per_tap_noise = true;  // ... in the second decode
};

/// The tuning ModemRX's 75 bps path uses. A test tool may change it (m75_ber --no-excise);
/// ModemRX itself never does.
inline RxTuning& default_tuning() {
    static RxTuning t;
    return t;
}

/// Success needs quality_db at or above this
inline float quality_threshold_db(const RxTuning& t) { return static_cast<float>(t.min_quality_db); }

/**
 * Per-set Walsh demodulator over matched-filter output y (complex baseband, one sample
 * per input sample, already shifted to the carrier found).
 */
class WalshRake {
public:
    WalshRake(const std::vector<std::complex<float>>& y, int sps, long data_start, ModeId mode,
              const RxTuning& t)
        : y_(y), sps_(sps), data_start_(data_start), per_block_(sets_per_block(mode)), t_(t) {
        step_ = sps_ % 4 == 0 ? sps_ / 4 : (sps_ % 2 == 0 ? sps_ / 2 : 1);
        half_ = static_cast<int>(std::ceil(t_.window_ms * 1e-3 * 2400.0 * sps_ / step_));
        ntaps_ = 2 * half_ + 1;
        prof_.assign(ntaps_, 0.0);
        slow_.assign(ntaps_, 0.0);
        const DataScramblerFixed scr;
        for (int i = 0; i < SCRAMBLER_PERIOD; i++) scr_[i] = std::conj(psk8(scr.at(i)));
    }

    /// Start the profile and noise floor from the 480 known symbols of the last preamble
    /// frame, which ends where the data starts.
    void init_from_preamble(const std::vector<std::complex<float>>& last_frame) {
        const long f0 = data_start_ - static_cast<long>(last_frame.size()) * sps_;
        const int chunks = static_cast<int>(last_frame.size()) / SET_SYMBOLS;
        double noise = 0.0;
        long nn = 0;
        for (int j = 0; j < ntaps_; j++) {
            double e = 0.0;
            int n = 0;
            for (int q = 0; q < chunks; q++) {
                std::complex<double> c(0, 0), w(0, 0);
                bool ok = true;
                for (int i = 0; i < SET_SYMBOLS && ok; i++) {
                    const long idx = f0 + tap_offset(j) + static_cast<long>(q * SET_SYMBOLS + i) * sps_;
                    if (idx < 0 || idx >= static_cast<long>(y_.size())) { ok = false; break; }
                    const std::complex<double> u = std::complex<double>(y_[idx]) *
                                                   std::conj(std::complex<double>(last_frame[q * SET_SYMBOLS + i]));
                    c += u;
                    w += (i & 1) ? -u : u;  // an orthogonal word: noise and leakage only
                }
                if (!ok) continue;
                e += std::norm(c);
                noise += std::norm(w);
                n++;
                nn++;
            }
            prof_[j] = n ? e / n : 0.0;
        }
        noise_ = nn ? noise / nn : 1e-12;
        lose_.assign(ntaps_, noise_);
        for (int j = 0; j < ntaps_; j++) slow_[j] = std::max(0.0, prof_[j] - noise_);
        centre0_ = centroid();
    }

    /// True when set k lies inside the buffer
    bool available(long k) const {
        const long last = base(k) + tap_offset(ntaps_ - 1) + static_cast<long>(SET_SYMBOLS - 1) * sps_;
        return base(k) + tap_offset(0) >= 0 && last < static_cast<long>(y_.size());
    }

    struct SetOut {
        double m[4];      // weighted metrics of the four words
        double noise_m;   // noise expectation of a metric (noise floor x sum of weights)
        int win;
        double ratio;     // (M_win - mean M_lose) / noise_m
        double lose_m;    // mean of the three losing metrics
        double kappa;     // sum w^2 / (sum w * max w): the weighted taps' share of a peak tap
    };

    using Words = std::array<std::complex<float>, 4>;

    /// Demodulate set k (the sets must come in order: the profile follows them)
    SetOut demod(long k, Words* single_tap = nullptr) {
        const bool ex = exceptional_set(k, per_block_);
        std::vector<double> wgt(ntaps_);
        double wsum = 0.0;
        // the floor under a tap: the noise floor, or (per_tap_noise) the losing words' energy
        // at that tap, which also holds any other Walsh-word signal there (a co-channel 75 bps
        // signal whose scrambler lines up with ours at that delay)
        for (int j = 0; j < ntaps_; j++) {
            const double f = t_.per_tap_noise ? std::max(noise_, lose_[j]) : noise_;
            wgt[j] = std::max(0.0, prof_[j] - t_.weight_floor * f);
            wsum += wgt[j];
        }
        if (wsum <= 0.0) {  // no profile above the floor: weigh every tap alike
            for (int j = 0; j < ntaps_; j++) wgt[j] = 1.0;
            wsum = ntaps_;
        }
        // signs of the four words (tribit 0 -> +1, 4 -> -1)
        float sg[SET_SYMBOLS][4];
        for (int v = 0; v < 4; v++)
            for (int i = 0; i < SET_SYMBOLS; i++) sg[i][v] = tribit(v, ex, i) ? -1 : 1;
        std::vector<double> e(4 * ntaps_);
        const long b = base(k);
        const int s0 = static_cast<int>((k * SET_SYMBOLS) % SCRAMBLER_PERIOD);
        for (int j = 0; j < ntaps_; j++) {
            std::complex<float> u[SET_SYMBOLS];
            const long t0 = b + tap_offset(j);
            for (int i = 0; i < SET_SYMBOLS; i++)
                u[i] = y_[t0 + static_cast<long>(i) * sps_] * scr_[(s0 + i) % SCRAMBLER_PERIOD];
            float re[4] = {}, im[4] = {};
            for (int i = 0; i < SET_SYMBOLS; i++)
                for (int v = 0; v < 4; v++) {
                    re[v] += sg[i][v] * u[i].real();
                    im[v] += sg[i][v] * u[i].imag();
                }
            for (int v = 0; v < 4; v++) {
                const std::complex<float> c(re[v], im[v]);
                e[v * ntaps_ + j] = std::norm(c);
                if (single_tap) (*single_tap)[v] = c;
            }
        }
        SetOut o{};
        for (int v = 0; v < 4; v++) {
            double m = 0.0;
            for (int j = 0; j < ntaps_; j++) m += wgt[j] * e[v * ntaps_ + j];
            o.m[v] = m;
        }
        o.win = static_cast<int>(std::max_element(o.m, o.m + 4) - o.m);
        o.noise_m = noise_ * wsum;
        double lose = 0.0;
        for (int v = 0; v < 4; v++) if (v != o.win) lose += o.m[v];
        lose /= 3.0;
        o.lose_m = lose;
        double w2 = 0.0, wmax = 0.0;
        for (int j = 0; j < ntaps_; j++) { w2 += wgt[j] * wgt[j]; wmax = std::max(wmax, wgt[j]); }
        o.kappa = wmax > 0.0 ? w2 / (wsum * wmax) : 0.0;
        o.ratio = o.noise_m > 0.0 ? (o.m[o.win] - lose) / o.noise_m : 0.0;

        // follow the channel: winner's tap energies into the profile, losers' into the floor
        double fl = 0.0;
        for (int j = 0; j < ntaps_; j++) {
            prof_[j] += t_.profile_alpha * (e[o.win * ntaps_ + j] - prof_[j]);
            for (int v = 0; v < 4; v++) if (v != o.win) fl += e[v * ntaps_ + j];
        }
        noise_ += t_.noise_beta * (fl / (3.0 * ntaps_) - noise_);
        if (t_.per_tap_noise)
            for (int j = 0; j < ntaps_; j++) {
                double l = 0.0;
                for (int v = 0; v < 4; v++) if (v != o.win) l += e[v * ntaps_ + j];
                lose_[j] += t_.noise_beta * (l / 3.0 - lose_[j]);
            }
        for (int j = 0; j < ntaps_; j++) slow_[j] += t_.centre_alpha * (std::max(0.0, prof_[j] - noise_) - slow_[j]);
        recentre();
        return o;
    }

    double noise() const { return noise_; }
    long shift() const { return shift_; }

private:
    const std::vector<std::complex<float>>& y_;
    int sps_;
    long data_start_;
    int per_block_;
    RxTuning t_;
    int step_ = 1, half_ = 0, ntaps_ = 1;
    std::vector<double> prof_, slow_;
    double noise_ = 1e-12;
    std::vector<double> lose_;  // per tap: the losing words' mean energy
    double centre0_ = 0.0;
    long shift_ = 0;
    long sets_ = 0, last_move_ = 0;
    std::complex<float> scr_[SCRAMBLER_PERIOD];

    long tap_offset(int j) const { return static_cast<long>(j - half_) * step_; }
    long base(long k) const { return data_start_ + k * SET_SYMBOLS * sps_ + shift_; }

    double centroid() const {
        double s = 0.0, w = 0.0;
        for (int j = 0; j < ntaps_; j++) { s += j * slow_[j]; w += slow_[j]; }
        return w > 0.0 ? s / w : half_;
    }

    // Move the window one tap when the slow profile's centroid has moved a tap or more
    // (clock drift); the profiles move with it, so the channel stays where it was.
    void recentre() {
        sets_++;
        const double c = centroid();
        int d = 0;
        if (c - centre0_ >= 1.0) d = 1;
        else if (c - centre0_ <= -1.0) d = -1;
        if (d == 0) return;
        // at most max_drift_ppm: one tap (step_ samples) per step_ / (ppm 1e-6 x 32 sps) sets
        if (t_.max_drift_ppm > 0.0 &&
            static_cast<double>(sets_ - last_move_) * t_.max_drift_ppm * 1e-6 * SET_SYMBOLS * sps_ < step_)
            return;
        last_move_ = sets_;
        shift_ += d * step_;
        auto mv = [&](std::vector<double>& p) {
            if (d > 0) { std::rotate(p.begin(), p.begin() + 1, p.end()); p.back() = 0.0; }
            else { std::rotate(p.rbegin(), p.rbegin() + 1, p.rend()); p.front() = 0.0; }
        };
        mv(prof_);
        mv(slow_);
        mv(lose_);
        prof_[d > 0 ? ntaps_ - 1 : 0] = noise_;
        lose_[d > 0 ? ntaps_ - 1 : 0] = noise_;
    }
};

/// Matched-filter output of rf at carrier `fc` (the offset found included), the same
/// filter and alignment as BrainDecoder (RRC alpha 0.35, 6 symbols each side, centred).
/// Computed only from sample lo on (the last preamble frame and the data).
inline void matched_filter(const std::vector<float>& rf, float fs, double fc, int sps, long lo,
                           std::vector<std::complex<float>>& y, size_t count, bool eof, bool parallel = false) {
    const auto taps = generate_srrc_taps(0.35f, 6, static_cast<float>(sps));
    const long half = static_cast<long>(taps.size() / 2);
    const long n = static_cast<long>(count);
    const long stop = eof ? n : std::max(0L, n - half);
    lo = std::max(lo, static_cast<long>(y.size()));
    const long from = std::max(0L, lo - half);
    std::vector<std::complex<float>> bb(std::max(0L, n - from));
    const double w = 2.0 * M_PI * fc / fs;
    auto mix = [&](long begin, long end) {
        for (long i = begin; i < end; i++) {
            const double ph = std::fmod(w * static_cast<double>(i), 2.0 * M_PI);
            bb[i - from] = std::complex<float>(static_cast<float>(rf[i] * std::cos(ph)), static_cast<float>(-rf[i] * std::sin(ph)));
        }
    };
    if (parallel) detail::ranges(from, n, mix);
    else mix(from, n);
    y.resize(stop);
    auto filter = [&](long begin, long end) {
        long i = begin;
        for (; i < end; i++) {
            const long j0 = std::max(0L, half - i), j1 = std::min<long>(static_cast<long>(taps.size()), n - i + half);
            // Independent outputs, always add taps in the same order.
            if (parallel && i + 8 <= end && i >= half && i + 7 + half < n) {
                std::complex<float> acc[8] = {};
                for (long j = j0; j < j1; j++)
                    for (long k = 0; k < 8; k++) acc[k] += bb[i + k - half + j - from] * taps[j];
                std::copy_n(acc, 8, y.begin() + i);
                i += 7;
            } else {
                std::complex<float> acc(0, 0);
                for (long j = j0; j < j1; j++) acc += bb[i - half + j - from] * taps[j];
                y[i] = acc;
            }
        }
    };
    if (parallel) detail::ranges(lo, stop, filter);
    else filter(lo, stop);
}

/// Internal result of a 75 bps receive
struct RxOut {
    bool preamble = false;
    Acquisition acq;
    std::vector<uint8_t> data;
    long eom_bit = -1;
    long sets = 0, signal_sets = 0, blocks = 0;
    double p = 0.5;           // channel bit disagreement over the message
    double p_block = 0.5;     // the same over the worst interleaver block of it
    std::vector<double> p_blocks;  // the same per interleaver block
    std::vector<size_t> block_fec_mismatches;
    double unreliable = 1e9;  // sum of exp(-|L| / reliability_scale) over the bits scored
    double snr_db = 0.0;      // estimated, 3 kHz noise bandwidth
    bool cm_tried = false;
    long excised_frames = 0;  // excision frames hit (0: the input went in untouched)
    std::string error;
    std::vector<soft_bit_t> code;  // the soft bits the message was scored over, in code order
    std::vector<int> re;           // the decoded bits coded again, the same span
};

/// The last RxOut decode() produced on this thread (for test tools: m75_ber --trace)
inline RxOut& last_rx() {
    thread_local RxOut r;
    return r;
}

/// Max-log soft bits of one set (+ = 0, the Viterbi convention), Table IX inverted
inline void soft_bits(const WalshRake::SetOut& o, double scale, soft_bit_t& first, soft_bit_t& last, bool coherent = false) {
    double b0[2] = {-INFINITY, -INFINITY}, b1[2] = {-INFINITY, -INFINITY};
    for (int v = 0; v < 4; v++) {
        int f, l;
        mgd_inverse(v, f, l);
        const double s = coherent ? o.m[v] : std::sqrt(std::max(0.0, o.m[v]));
        double* bf = f ? &b1[0] : &b0[0];
        double* bl = l ? &b1[1] : &b0[1];
        *bf = std::max(*bf, s);
        *bl = std::max(*bl, s);
    }
    const double den = std::sqrt(std::max(1e-30, o.noise_m));
    auto clip = [](double x) { return static_cast<soft_bit_t>(std::max(-127.0, std::min(127.0, std::round(x)))); };
    first = clip(scale * (b0[0] - b1[0]) / den);
    last = clip(scale * (b0[1] - b1[1]) / den);
}

/// Acquisition of the last buffer acquire_cached() was asked about: ModemRX's AUTO pass
/// asks whether a 75 bps preamble is there (find_low_snr) and then decodes the same audio.
/// Keyed on the audio itself (length, settings and 9 samples spread over it).
inline Acquisition acquire_cached(const std::vector<float>& rf, float fs, float carrier, float frange) {
    using Key = std::array<double, 13>;
    thread_local Key key{};
    thread_local Acquisition last;
    Key k{};
    k[0] = static_cast<double>(rf.size()); k[1] = fs; k[2] = carrier; k[3] = frange;
    for (int i = 0; i < 9; i++) k[4 + i] = rf.empty() ? 0.0 : rf[(rf.size() - 1) * i / 8];
    if (k == key) return last;
    last = acquire(rf, fs, carrier, frange);
    key = k;
    return last;
}

/// rf with narrowband interference excised (m75_excise.h), or rf itself when the excision
/// found none: then the receiver sees its input sample for sample. Cached like
/// acquire_cached, since the AUTO pass and the decode look at the same audio. `hit` (if
/// given) receives the excision's statistics.
inline const std::vector<float>& excised(const std::vector<float>& rf, float fs, float carrier,
                                         ExciseStats* hit = nullptr) {
    using Key = std::array<double, 12>;
    thread_local Key key{};
    thread_local bool cut = false;
    thread_local std::vector<float> out;
    thread_local ExciseStats st;
    Key k{};
    k[0] = static_cast<double>(rf.size()); k[1] = fs; k[2] = carrier;
    for (int i = 0; i < 9; i++) k[3 + i] = rf.empty() ? 0.0 : rf[(rf.size() - 1) * i / 8];
    if (!(k == key)) {
        st = ExciseStats();
        cut = excise(rf, fs, carrier, out, &st);
        if (!cut) { out.clear(); out.shrink_to_fit(); }
        key = k;
    }
    if (hit) *hit = st;
    return cut ? out : rf;
}

/// The audio ModemRX hands the 75 bps path: `cut` (its buffer from its first preamble cut
/// on) with up to 5 s of `buffer` before it put back. At low SNR first_preamble_cut fires
/// on whichever preamble frame first crosses its threshold, which can be inside a 75 bps
/// preamble (24 frames, 4.8 s for 75L); acquisition wants all of it.
inline std::vector<float> lead_in(const std::vector<float>& buffer, const std::vector<float>& cut, float fs) {
    const size_t at = buffer.size() >= cut.size() ? buffer.size() - cut.size() : 0;
    const size_t back = std::min(at, static_cast<size_t>(5.0 * fs));
    return std::vector<float>(buffer.begin() + static_cast<long>(at - back), buffer.end());
}

/// D1/D2 read clearly: the best defined code's energy at least `ratio` times the
/// runner-up's. 1.25 for refusing a forced mode; 1.1 for taking the mode in AUTO, where a
/// wrong reading cannot pass the decode gate (a 150S read as 75S decodes to garbage).
inline bool clear_d(const Acquisition& a, double ratio = 1.25) { return a.pair_ratio >= ratio; }

/// AUTO takes a found preamble as 75 bps: D1/D2 read best as 7,5 or 5,5, and either clearly
/// (clear_d 1.1) or with the countdown they name (75S 3 frames, 75L 24). A 75S preamble
/// gives D1 and D2 three segments each: at -9 dB one digit can sit near its runner-up while
/// the other is clear, and the best pair then leads a pair sharing the clear digit by under
/// 1.1 (measured: 2 of 24 at -9 dB, ratios 1.003 and 1.068, D1/D2 read right, 3 frames).
inline bool takes_75(const Acquisition& a) {
    if (!a.found || !a.is_75) return false;
    return clear_d(a, 1.1) || a.frames == (a.mode == ModeId::M75NS ? 3 : 24);
}

// One profile per RAKE. Keep the trellis open across interleaver boundaries.
// Only the last, partially covered block can be dropped by the no-EOM rule.
struct Profile {
    WalshRake rake;
    RxTuning t;
    int S;
    long signal = 0;
    std::vector<soft_bit_t> soft, coded;
    std::vector<double> ratio, win_ex, lose, kappa;
    MultiModeInterleaver il;
    ViterbiDecoder vit;
    std::vector<uint8_t> decoded;

    Profile(const std::vector<std::complex<float>>& y, int sps, long start, ModeId mode,
            const std::vector<std::complex<float>>& last, const RxTuning& tuning)
        : rake(y, sps, start, mode, tuning), t(tuning), S(sets_per_block(mode)),
          il(ModeDatabase::get(mode).interleaver) {
        rake.init_from_preamble(last);
    }

    // On a stationary path the sum of the four complex Walsh correlations
    // contains the same carrier regardless of the transmitted dibit. Estimate
    // its phase and residual frequency over one interleaver block. Zero-pad
    // to at least four FFT bins per cycle of phase drift across the block.
    std::vector<WalshRake::Words> words;
    void coherent_bits(size_t first) {
        size_t n = 1;
        while (n < 4u * S) n *= 2;
        std::vector<std::complex<float>> pilot(n);
        double noise = 0;
        for (int j = 0; j < S; ++j) {
            double total = 0, peak = 0;
            for (auto c : words[first + j]) {
                pilot[j] += c;
                const double power = std::norm(c);
                total += power;
                peak = std::max(peak, power);
            }
            noise += (total - peak) / (3 * S);
        }
        detail::fft_inplace(pilot, false);
        const auto bin = std::max_element(pilot.begin(), pilot.end(),
            [](auto a, auto b) { return std::norm(a) < std::norm(b); });
        const double step = 2 * M_PI * (bin - pilot.begin()) / n;
        for (int j = 0; j < S; ++j) {
            const auto rot = std::polar(1.f, static_cast<float>(-std::arg(*bin) - j * step));
            WalshRake::SetOut o{};
            o.noise_m = noise;
            for (int v = 0; v < 4; ++v) o.m[v] = (words[first + j][v] * rot).real();
            const size_t b = 2 * (first + j);
            soft_bits(o, t.soft_scale, soft[b], soft[b + 1], true);
        }
    }

    std::vector<soft_bit_t> block(size_t from) {
        if (!words.empty()) coherent_bits(from / 2);
        return il.deinterleave(std::vector<soft_bit_t>(soft.begin() + from, soft.begin() + from + 2 * S));
    }

    void advance() {
        for (long k = static_cast<long>(ratio.size()); rake.available(k); k++) {
            const auto o = rake.demod(k, t.window_ms == 0 ? &words.emplace_back() : nullptr);
            soft_bit_t a, b;
            soft_bits(o, t.soft_scale, a, b);
            soft.push_back(a);
            soft.push_back(b);
            ratio.push_back(o.ratio);
            win_ex.push_back(o.m[o.win] - o.lose_m);
            lose.push_back(o.lose_m);
            kappa.push_back(o.kappa);
            // Last set with signal (a fade inside the message does not end it).
            double sum = 0.0;
            const long first = std::max(0L, k - 8);
            for (long q = first; q <= k; q++) sum += ratio[q];
            if (ratio[k] >= t.signal_ratio && sum / (k - first + 1) >= t.signal_ratio) signal = k + 1;
        }
        const long whole = std::min(static_cast<long>(ratio.size()) / S, (signal + S / 9) / S);
        while (coded.size() < static_cast<size_t>(whole * S * 2)) {
            const auto d = block(coded.size());
            coded.insert(coded.end(), d.begin(), d.end());
            vit.decode_block(d, decoded, false);
        }
    }

    std::vector<uint8_t> flushed(long blocks, std::vector<soft_bit_t>& code) {
        auto end = vit;
        auto info = decoded;
        code = coded;
        std::vector<soft_bit_t> tail;
        if (coded.size() < static_cast<size_t>(blocks * S * 2)) {
            tail = block(coded.size());
            code.insert(code.end(), tail.begin(), tail.end());
        }
        end.decode_block(tail, info, true);
        return info;
    }

    long finish(RxOut& r);
};

inline long Profile::finish(RxOut& r) {
    r.sets = static_cast<long>(ratio.size());
    r.signal_sets = signal;
    // Decode every block the signal reaches into, and look for the EOM
    const long avail_blocks = r.sets / S;
    long blocks = std::min(avail_blocks, (r.signal_sets + S - 1) / S);
    std::vector<soft_bit_t> code;
    auto info = flushed(blocks, code);
    r.eom_bit = find_eom(info);
    if (r.eom_bit < 0) r.eom_bit = find_eom_tolerant(info);
    size_t info_end;  // information bits the message is scored over
    if (r.eom_bit >= 0) {
        r.data = bits_to_bytes(info, static_cast<size_t>(r.eom_bit));
        info_end = std::min(info.size(), static_cast<size_t>(r.eom_bit) + 32 + FLUSH_BITS);
    } else {
        // Without the EOM: the whole blocks the signal covers, to within S/9 sets of the end
        // (a partial block cannot be trusted: its missing part is spread over all of it)
        blocks = std::min(avail_blocks, (r.signal_sets + S / 9) / S);
        info = flushed(blocks, code);
        info_end = info.size() > 6 ? info.size() - 6 : 0;
        r.data = bits_to_bytes(info, info_end);
    }
    r.blocks = blocks;

    // Agreement of the decoded bits, coded again, with the hard channel bits
    const auto re = reencode(std::vector<uint8_t>(info.begin(), info.begin() + info_end));
    double dis = 0.0;
    const size_t n = std::min(re.size(), code.size());
    for (size_t i = 0; i < n; i++) {
        const int hard = code[i] < 0 ? 1 : 0;
        dis += code[i] == 0 ? 0.5 : (hard != re[i] ? 1.0 : 0.0);
    }
    r.p = n ? dis / n : 0.5;
    r.code.assign(code.begin(), code.begin() + static_cast<long>(n));
    r.re.assign(re.begin(), re.begin() + static_cast<long>(n));
    // ... and block by block (code order is block by block after deinterleaving): a fade
    // longer than the interleaver leaves one block's errors to the code, which may decode
    // them wrong while the whole message still agrees well
    const size_t B = static_cast<size_t>(2 * S);
    r.p_block = 0.0;
    for (size_t b0 = 0; b0 < n; b0 += B) {
        const size_t b1 = std::min(n, b0 + B);
        size_t mismatches = 0;
        double d = 0.0;
        for (size_t i = b0; i < b1; i++) {
            const int hard = code[i] < 0 ? 1 : 0;
            const bool mismatch = code[i] != 0 && hard != re[i];
            mismatches += mismatch;
            d += code[i] == 0 ? 0.5 : (mismatch ? 1.0 : 0.0);
        }
        r.block_fec_mismatches.push_back(mismatches);
        if (b1 - b0 < B / 4) continue;
        r.p_block = std::max(r.p_block, d / (b1 - b0));
        r.p_blocks.push_back(d / (b1 - b0));
    }
    if (n == 0) r.p_block = 0.5;
    // How close the decoded path came to another: per information bit, how far the best path
    // with that bit flipped lies behind it (max-log). A Viterbi error event is a runner-up
    // that won; the sum below is about the number of bits whose runner-up came near, and it
    // grows with the message's length, which a fraction such as p does not.
    {
        const auto rel = bit_reliability(std::vector<soft_bit_t>(code.begin(), code.begin() + static_cast<long>(n)),
                                         r.eom_bit >= 0);
        double u = 0.0;
        for (double x : rel) u += std::exp(-x / t.reliability_scale);
        r.unreliable = n ? u : 1e9;
    }

    // SNR: the weights sit on the channel's taps, where the losing words see noise (and
    // multipath leakage) only: with w_j proportional to a tap's signal energy, M_win - M_lose
    // = 32^2 S sum w_j g_j and M_lose = 32 sigma^2 sum w_j (g_j the tap's share of the peak
    // energy), so S / sigma^2 = (M_win - M_lose) / M_lose / (32 kappa), kappa = sum w g / sum w.
    // S / sigma^2 is Es/N0 at the matched filter; the standard counts noise in 3 kHz.
    if (r.signal_sets > 0) {
        double a = 0.0, b = 0.0, kp = 0.0;
        for (long k = 0; k < r.signal_sets; k++) { a += win_ex[k]; b += lose[k]; kp += kappa[k]; }
        kp /= r.signal_sets;
        const double es_n0 = b > 0.0 && kp > 0.0 ? a / b / (SET_SYMBOLS * kp) : 1e4;
        r.snr_db = es_n0 > 0 ? std::min(40.0, 10.0 * std::log10(es_n0 * 2400.0 / 3000.0)) : -99.0;
    }
    return rake.shift();
}

inline bool gate_passes(const RxOut&, ModeId, const RxTuning&, double*, double*);

/// Demodulate and decode the data of a preamble r.acq found in `in`: fills r as
/// demod_decode does, from the decode kept; alt: the second decode was kept. Returns the
/// window shift, or the fixed timing offset of a coherent 75L retry.
///
/// Two profile time constants: the RAKE's weights follow the channel's power-delay
/// profile, at t.profile_alpha per set and, when that decode is not clean, again at
/// t.alt_profile_alpha (slower: under slow fading the fast profile chases each fade and
/// decision errors in a fade pull the weights off the paths), with the window's
/// re-centring limited to t.alt_max_drift_ppm and centred on a profile averaged over about
/// 13 s, in a window of +/- t.alt_window_ms (the profile's centroid swings between the
/// paths as they fade, which the first decode follows as drift: a path 10 ms off can
/// leave its +/- 12 ms window), and each tap weighed over its own losing words' energy
/// (a co-channel 75 bps signal lined up with our scrambler at some delay fills the losing
/// words there, where a path of ours leaves them at the noise). The decode whose channel
/// bits agree better with it (lower p) is kept; a tie keeps the first.
/// A coherent retry may replace this result on a stationary channel.
struct DataState {
    std::vector<std::complex<float>> y;
    std::unique_ptr<Profile> first, second;
};

inline long receive_data(const std::vector<float>& in, ModeId mode, float fs, float carrier, const RxTuning& t,
                         RxOut& r, bool& alt, DataState* stream = nullptr, size_t count = 0, bool eof = true, bool parallel = false) {
    DataState local;
    auto& state = stream ? *stream : local;
    const int sps = static_cast<int>(std::lround(fs / 2400.0f));
    const long data_start = r.acq.data_start;
    const long lo = data_start - static_cast<long>(brain::P_FRAME_LENGTH + 64) * sps;
    matched_filter(in, fs, carrier + r.acq.freq_offset_hz, sps, lo, state.y, stream ? count : in.size(), eof, parallel);
    // The outermost tap must see the entire last preamble frame before initialisation.
    const double window = std::max(t.window_ms, t.alt_window_ms);
    if (!eof && state.y.size() < data_start + std::ceil(window * fs / 1000) + sps) return 0;
    auto advance = [&](std::unique_ptr<Profile>& profile, const RxTuning& tuning) {
        if (!profile) {
            auto pre = BrainPreambleEncoder().encode(mode == ModeId::M75NS ? 0 : 1, mode == ModeId::M75NL);
            std::vector<std::complex<float>> last(pre.end() - brain::P_FRAME_LENGTH, pre.end());
            profile = std::make_unique<Profile>(state.y, sps, data_start, mode, last, tuning);
        }
        profile->advance();
    };
    std::future<void> other;
    auto alternate = [&] {
        RxTuning t2 = t;
        t2.profile_alpha = t.alt_profile_alpha;
        t2.max_drift_ppm = t.alt_max_drift_ppm;
        t2.centre_alpha = t.alt_centre_alpha;
        t2.window_ms = t.alt_window_ms;
        t2.per_tap_noise = t.alt_per_tap_noise;
        advance(state.second, t2);
    };
    if (parallel && t.alt_profile_alpha > 0.0) other = std::async(alternate);
    advance(state.first, t);
    long shift = eof ? state.first->finish(r) : 0;
    alt = false;
    // The choice depends on the entire message. Follow both profiles live.
    if (t.alt_profile_alpha > 0.0 && (!eof || r.p > 0.0)) {
        if (other.valid()) other.get();
        else alternate();
        if (!eof) return 0;
        RxOut r2 = r;
        const long shift2 = state.second->finish(r2);
        if (r2.p < r.p) { r = r2; shift = shift2; alt = true; }
    }
    // A stronger signal can agree with its own code yet lack our EOM.
    // Retry 75L at fixed timings spanning the acquisition grid. Reuse the
    // matched samples and require the same EOM and quality as the RAKE.
    if (eof && mode == ModeId::M75NL && r.p > 0 && r.blocks > 0) {
        RxTuning fixed = t;
        fixed.window_ms = 0;
        auto complete = [&](const RxOut& x) {
            return x.eom_bit >= 0 && gate_passes(x, mode, t, nullptr, nullptr);
        };
        const int half = sps / 2, step = std::max(1, sps / 4);
        const auto pre = BrainPreambleEncoder().encode(1, true);
        const std::vector<std::complex<float>> last(pre.end() - brain::P_FRAME_LENGTH, pre.end());
        for (int offset = -half; offset <= half; offset += step) {
            Profile profile(state.y, sps, data_start + offset, mode, last, fixed);
            profile.advance();
            RxOut candidate;
            candidate.acq = r.acq;
            candidate.preamble = r.preamble;
            candidate.excised_frames = r.excised_frames;
            profile.finish(candidate);
            if (complete(candidate) && (!complete(r) || candidate.p < r.p)) {
                r = std::move(candidate);
                shift = offset;
                alt = false;
            }
        }
    }
    return shift;
}

inline RxOut finish_receive(const std::vector<float>& rf, ModeId mode, float fs, float carrier, float frange,
                            const RxTuning& t, const ExciseStats& ex, RxOut r, long shift, bool alt, CmStream* stream = nullptr) {
    bool cm = false;
    r.excised_frames = ex.hit_frames;
    // A strong constant-envelope interferer (FSK, CW, a swept CW) that the bin weighting
    // found but could not clear: decode again after constant-modulus cancellation of the
    // input (m75_excise.h cm_cancel), and keep the decode that agrees better (lower p).
    std::vector<float> cmo;
    if (t.excise && ex.hit_frames > 0 && (!r.preamble || r.p > 0.0) && cm_cancel(rf, fs, carrier, cmo, nullptr, {}, stream)) {
        RxOut r2;
        r2.excised_frames = r.excised_frames;
        r2.acq = acquire(cmo, fs, carrier, frange, {}, nullptr, stream != nullptr);
        if (r2.acq.found) {
            r2.preamble = true;
            bool alt2 = false;
            const long shift2 = receive_data(cmo, mode, fs, carrier, t, r2, alt2, nullptr, 0, true, stream != nullptr);
            if (!r.preamble || r2.p < r.p) { r = r2; shift = shift2; alt = alt2; cm = true; }
        }
        r.cm_tried = true;
    }
    if (!r.preamble) {
        char buf[120];
        snprintf(buf, sizeof buf, "75 bps: no preamble found (significance %.1f)", r.acq.z);
        r.error = buf;
        return r;
    }
    const long data_start = r.acq.data_start;
    char buf[320];
    snprintf(buf, sizeof buf,
             "[RX M75] acq z=%.1f frames=%d foff=%+.1f Hz D1,D2=%d,%d (pair ratio %.2f) data_start=%ld "
             "sets=%ld signal_sets=%ld blocks=%ld eom_bit=%ld p=%.4f p_block=%.4f unreliable=%.3g snr=%.1f dB shift=%ld",
             r.acq.z, r.acq.frames, r.acq.freq_offset_hz, r.acq.d1, r.acq.d2, r.acq.pair_ratio, data_start, r.sets, r.signal_sets, r.blocks, r.eom_bit, r.p, r.p_block, r.unreliable, r.snr_db,
             shift);
    std::cout << buf;
    if (alt) std::cout << " profile_alpha=" << t.alt_profile_alpha;
    if (cm) std::cout << " cm_cancel=1";
    if (r.excised_frames > 0) std::cout << " excised_frames=" << r.excised_frames << " cut=" << ex.cut_share;
    std::cout << std::endl;
    return r;
}

/**
 * Receive one 75 bps message from rf (a real passband buffer holding its preamble within
 * its first 15 s). mode: the mode to decode as.
 */
inline RxOut receive(const std::vector<float>& rf, ModeId mode, float fs, float carrier, float frange,
                     const RxTuning& t = RxTuning()) {
    RxOut r;
    ExciseStats ex;
    const std::vector<float>& in = t.excise ? excised(rf, fs, carrier, &ex) : rf;
    r.excised_frames = ex.hit_frames;
    r.acq = acquire_cached(in, fs, carrier, frange);
    long shift = 0;
    bool alt = false;
    if (r.acq.found) {
        r.preamble = true;
        shift = receive_data(in, mode, fs, carrier, t, r, alt);
    }
    return finish_receive(rf, mode, fs, carrier, frange, t, ex, std::move(r), shift, alt);
}

/// The quality gate on a receive in `mode` (docs/m110a-75bps.md, "Success"): message
/// quality, worst interleaver block, the decoded path clear of its runner-ups, and some
/// bytes or an EOM. quality_db and q_block (if given) receive the two qualities.
inline bool gate_passes(const RxOut& r, ModeId mode, const RxTuning& t, double* quality_db = nullptr,
                        double* q_block = nullptr) {
    const double q = 10.0 * std::log10((1.0 - r.p) / std::max(r.p, 1e-4));
    const double qb = 10.0 * std::log10((1.0 - r.p_block) / std::max(r.p_block, 1e-4));
    if (quality_db) *quality_db = q;
    if (q_block) *q_block = qb;
    const double min_block = mode == ModeId::M75NS ? t.min_block_quality_db_75s : t.min_block_quality_db;
    return r.preamble && static_cast<float>(q) >= quality_threshold_db(t) && qb >= min_block &&
           r.unreliable <= t.max_unreliable && (r.eom_bit >= 0 || r.blocks > 0);
}

/// In a forced mode, the Table XI data mode a clearly read D1/D2 names instead, or ""
/// (as ModemRXImpl::preamble_contradicts does for the other modes). ratio: clear_d's.
inline std::string preamble_contradicts(const Acquisition& a, ModeId forced, double ratio = 1.25) {
    static const struct { int d1, d2; const char* name; } KNOWN[] = {
        {7, 5, "75S"}, {5, 5, "75L"}, {7, 4, "150S"}, {5, 4, "150L"}, {6, 7, "300S"}, {4, 7, "300L"},
        {6, 6, "600S"}, {4, 6, "600L"}, {6, 5, "1200S"}, {4, 5, "1200L"}, {6, 4, "2400S"}, {4, 4, "2400L"},
        {7, 6, "4800S"}};
    if (!clear_d(a, ratio)) return "";
    for (const auto& k : KNOWN)
        if (k.d1 == a.d1 && k.d2 == a.d2) {
            const bool same = (forced == ModeId::M75NS && k.d1 == 7 && k.d2 == 5) ||
                              (forced == ModeId::M75NL && k.d1 == 5 && k.d2 == 5);
            return same ? "" : k.name;
        }
    return "";
}

/// D1/D2 pair ratio (clear_d) from which AUTO takes the 75 bps acquisition's reading of
/// another Table XI code as saying the transmission is not 75 bps (auto_contradicts): 1.1,
/// the clarity at which AUTO takes a 75 bps reading (takes_75). No genuine 75 bps decode read
/// another code at any ratio (1520 calibration decodes); 150S read as 75S read 7,4 at 1.17-1.84
/// (docs/m110a-75bps.md, "AUTO: a decode the preamble says is not 75 bps").
constexpr double AUTO_CONTRA_RATIO = 1.1;

/// In AUTO, what the 75 bps acquisition, reading the whole preamble, says the transmission
/// is instead of `mode`, or "": D1/D2 read clearly as another Table XI code, or a countdown
/// of the other length (75S counts 3 frames, 75L 24). The mode in AUTO comes from one
/// preamble frame (the shared acquisition) or from D1 alone (find_low_snr), and a fade or
/// noise can misread that; the decode does not tell: a 150S or 1200L signal decoded as 75S
/// passed the success gate (docs/m110a-75bps.md, "AUTO: a decode the preamble says is
/// not 75 bps").
inline std::string auto_contradicts(const Acquisition& a, ModeId mode, double ratio = AUTO_CONTRA_RATIO) {
    const std::string other = preamble_contradicts(a, mode, ratio);
    if (!other.empty()) return "D1/D2 " + other;
    const int frames = mode == ModeId::M75NS ? 3 : 24;
    if (a.frames != frames) return "a " + std::to_string(a.frames) + "-frame countdown";
    return "";
}

inline bool d1_only(const Acquisition& a, ModeId& m) {
    if (!a.found || a.d1_e < 2.0 * a.d1_e2) return false;
    if (a.frames == 3 && a.d1_top == 7) m = ModeId::M75NS;
    else if (a.frames == 24 && a.d1_top == 5) m = ModeId::M75NL;
    else return false;
    return auto_contradicts(a, m).empty();
}

/// ModemRX's AUTO pass, when the shared acquisition found no preamble: is there a 75 bps
/// one, found and with D1/D2 read clearly as 7,5 or 5,5? Its mode in `mode`.
///
/// When D2 does not read 5 but D1 reads clearly as 7 with a 3-frame countdown (or as 5 with
/// 24 frames), the audio is received as 75S (75L), and taken as that only when the decode
/// passes the success gate: D2's three 75S segments misread at -9 dB while D1 read clearly
/// (measured 2 of 48: D2 read 6 and 7, D1 at 6 and 2.5 times its runner-up). Not when D1/D2
/// read clearly as another code (auto_contradicts): a 150S preamble with D1 clearly 7 and D2
/// clearly 4 was received as 75S and passed the gate. Otherwise the answer is no, as before,
/// so a 150S or 4800S preamble below the shared acquisition still reads "Mode detection
/// failed".
inline bool find_low_snr(const std::vector<float>& rf, const api::RxConfig& cfg, ModeId& mode) {
    const std::vector<float>& in = default_tuning().excise ? excised(rf, cfg.sample_rate, cfg.carrier_freq) : rf;
    const Acquisition a = acquire_cached(in, cfg.sample_rate, cfg.carrier_freq, cfg.coarse_search_range);
    if (takes_75(a)) {
        mode = a.mode;
        return true;
    }
    ModeId m;
    if (!d1_only(a, m)) return false;
    const RxTuning& t = default_tuning();
    if (!gate_passes(receive(rf, m, cfg.sample_rate, cfg.carrier_freq, cfg.coarse_search_range, t), m, t)) return false;
    mode = m;
    return true;
}

inline api::DecodeResult verdict(const RxOut& r, ModeId mode, api::DecodeResult res, bool forced,
                                 const RxTuning& t) {
    res.mode = mode == ModeId::M75NS ? api::Mode::M75_SHORT : api::Mode::M75_LONG;
    if (r.preamble) {  // as the 75 bps acquisition read them: the frame locked onto is the last
        res.d1 = r.acq.d1;
        res.d2 = r.acq.d2;
        res.countdown = 0;
    }
    if (!r.preamble) {
        res.success = false;
        res.error = api::Error(api::ErrorCode::RX_NO_SIGNAL, r.error);
        return res;
    }
    res.data = r.data;
    res.eom_sequence = r.eom_bit >= 0;
    res.eom_detected = res.eom_sequence;
    res.freq_offset_hz = r.acq.freq_offset_hz;
    res.snr_db = static_cast<float>(r.snr_db);
    res.ber_estimate = static_cast<float>(r.p);
    res.block_fec_mismatches = r.block_fec_mismatches;
    double quality = 0.0, q_block = 0.0;
    const bool pass = gate_passes(r, mode, t, &quality, &q_block);
    res.quality_db = static_cast<float>(quality);
    res.quality_threshold_db = quality_threshold_db(t);
    for (double pb : r.p_blocks) {
        const auto quality_db = static_cast<float>(10.0 * std::log10((1.0 - pb) / std::max(pb, 1e-4)));
        res.block_quality_db.push_back(quality_db);
        res.block_fec_quality_db.push_back(quality_db);
    }
    res.block_fec_quality_db.resize(res.block_fec_mismatches.size());
    res.block_quality_min_db = res.block_quality_db.empty()
                                   ? res.quality_db
                                   : *std::min_element(res.block_quality_db.begin(), res.block_quality_db.end());
    const double min_block = mode == ModeId::M75NS ? t.min_block_quality_db_75s : t.min_block_quality_db;
    res.block_quality_threshold_db = static_cast<float>(min_block);
    // Whole blocks can support AUTO acquisition, but only the EOM completes
    // a message (MIL-STD-188-110D §5.3.2.3.1).
    res.success = pass && res.eom_sequence;
    if (!res.success) {
        char buf[200];
        if (r.eom_bit < 0 && r.blocks == 0)
            snprintf(buf, sizeof buf, "Signal covers 0 whole 75 bps interleaver blocks; no bytes reported");
        else if (!res.eom_sequence)
            snprintf(buf, sizeof buf, "Missing 75 bps EOM; message incomplete");
        else if (res.quality_db >= res.quality_threshold_db && q_block >= min_block)
            snprintf(buf, sizeof buf,
                     "Decoded path within reach of others: unreliability %.2f above %.2f; bytes not trusted",
                     r.unreliable, t.max_unreliable);
        else if (res.quality_db >= res.quality_threshold_db)
            snprintf(buf, sizeof buf,
                     "Worst interleaver block quality %.1f dB below %.1f dB (channel bits %.1f%% off the decoded "
                     "path there); bytes not trusted",
                     q_block, min_block, 100.0 * r.p_block);
        else
            snprintf(buf, sizeof buf,
                     "Decode quality %.1f dB below %.1f dB (channel bits %.1f%% off the decoded path); bytes not trusted",
                     res.quality_db, res.quality_threshold_db, 100.0 * r.p);
        res.error = api::Error(api::ErrorCode::RX_DECODE_FAILED, buf);
    }
    const std::string other = forced ? preamble_contradicts(r.acq, mode) : "";
    if (res.success && !other.empty()) {
        res.success = false;
        res.error = api::Error(api::ErrorCode::RX_DECODE_FAILED,
                               "Preamble D1/D2 read " + other + ", not the forced mode; bytes not trusted");
    }
    const std::string instead = forced ? "" : auto_contradicts(r.acq, mode);
    if (res.success && !instead.empty()) {
        res.success = false;
        res.error = api::Error(api::ErrorCode::RX_DECODE_FAILED,
                               "Preamble read over its whole countdown gives " + instead + ", not " +
                                   (mode == ModeId::M75NS ? "75S" : "75L") + "; bytes not trusted");
    }
    return res;
}

/**
 * ModemRX's 75 bps path: fill `res` (which carries what the AUTO pass read) from a
 * receive of `rf` in `mode`. forced: the mode was given, not read from the preamble.
 */
inline api::DecodeResult decode(const std::vector<float>& rf, const api::RxConfig& cfg, ModeId mode,
                                api::DecodeResult res, bool forced, const RxTuning& t = default_tuning()) {
    // AUTO: the mode D1/D2 name, read over the whole preamble, when they name a 75 bps one
    if (!forced) {
        const std::vector<float>& in = t.excise ? excised(rf, cfg.sample_rate, cfg.carrier_freq) : rf;
        const Acquisition a = acquire_cached(in, cfg.sample_rate, cfg.carrier_freq, cfg.coarse_search_range);
        if (takes_75(a)) mode = a.mode;
    }
    const RxOut& r = last_rx() = receive(rf, mode, cfg.sample_rate, cfg.carrier_freq, cfg.coarse_search_range, t);
    return verdict(r, mode, std::move(res), forced, t);
}

// Follow one possible input to receive_data. A later preamble can still win
// acquire()'s search. Only a change of timing, carrier or mode invalidates data.
struct Track {
    std::unique_ptr<SlidingAcq> search;
    size_t fed = 0;
    CoarsePeak peak;
    ModeId previous = ModeId::M2400S;
    RxOut rx;
    ModeId mode = ModeId::M75NS;
    DataState data;
    bool alt = false;
    long shift = 0;

    void advance(const std::vector<float>& in, size_t count, const api::RxConfig& cfg,
                 ModeId requested, bool eof) {
        const float fs = cfg.sample_rate, fc = cfg.carrier_freq, range = cfg.coarse_search_range;
        const AcqTuning t;
        const size_t limit = static_cast<size_t>((t.max_start_s + 24 * 0.2 + 0.2) * fs);
        if (!search) search = std::make_unique<SlidingAcq>(fs, fc, range, 0, t.coarse_step_hz, true);
        const size_t n = std::min(count, limit);
        if (fed < n) {
            search->push(in.data() + fed, n - fed);
            fed = n;
            if (n == limit) search->finish();
        }
        if (eof && n < limit) search->finish();
        const auto& best = search->peak();
        // Wait for the fine search's neighbouring samples and for a possible
        // long countdown to finish before decoding a forced long burst.
        if (!eof && (count < fs * (requested == ModeId::M75NL ? 4.8 : 0.6) ||
                     !search->fine_ready())) return;
        if (requested != previous || best.z != peak.z || best.end != peak.end ||
            best.hz != peak.hz || best.frames != peak.frames) {
            previous = requested;
            peak = best;
            // The fine search can lift a coarse peak over the threshold.
            Acquisition a = acquire(in, fs, fc, range, t, &peak);
            ModeId next = requested;
            if (cfg.mode == api::Mode::AUTO) {
                if (takes_75(a)) next = a.mode;
                else if (!is_m75(next)) next = a.frames == 24 ? ModeId::M75NL : ModeId::M75NS;
            }
            if (next != mode || rx.acq.data_start != a.data_start || rx.acq.freq_offset_hz != a.freq_offset_hz)
                data = DataState();
            mode = next;
            rx.acq = a;
        }
        rx.preamble = rx.acq.found;
        if (!rx.preamble) return;
        shift = receive_data(in, mode, fs, fc, default_tuning(), rx, alt, &data, count, eof);
    }
};

struct Stream {
    ExciseState excision;
    ExciseStats stats;
    std::vector<float> filtered;
    Track raw, clean;
    CmStream cm;

    Track& advance(const std::vector<float>& rf, const api::RxConfig& cfg, ModeId mode, bool eof) {
        // One hit anywhere selects overlap-add for the entire burst. Until
        // then either branch can win, even if the last frame is the first hit.
        bool hit = false;
        if (default_tuning().excise) {
            hit = excise(rf, cfg.sample_rate, cfg.carrier_freq, filtered, &stats,
                         default_excise_tuning(), &excision, eof);
            if (hit && !eof) cm.push(rf);
            if (excision.ready && (hit || !eof))
                clean.advance(filtered, excision.ready, cfg, mode, eof);
        }
        if (!hit) raw.advance(rf, rf.size(), cfg, mode, eof);
        return hit ? clean : raw;
    }
};

}  // namespace m75
}  // namespace m110a

#endif  // M110A_M75_RX_H
