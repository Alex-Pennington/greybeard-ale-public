// SPDX-License-Identifier: GPL-3.0-or-later
//
// One USB channel out of a wideband complex I/Q stream, as 8 kHz real audio.
//
//   I/Q at in_rate, tuner at center_hz
//   -> mix so the channel's 300..3300 Hz audio band sits at -1.5..+1.5 kHz
//   -> decimating low-pass FIR stages (each factor <= 10) down to 8 kHz
//   -> a sharp +-1.5 kHz low-pass at 8 kHz: the sideband filter
//   -> mix up by 1.8 kHz, take the real part: USB audio, 300..3300 Hz
//   -> slow AGC to int16
//
// The audio for dial frequency D carries RF D+f at audio frequency f, as a USB
// receiver tuned to D would. The real part folds RF D-f onto audio f too, so the
// sideband filter is what keeps the lower sideband out: before it (a +-1.4 kHz pass
// around 1.5 kHz, with no sharp edge), RF up to 2 kHz below the dial came through
// 0.4 to 1.7 dB down, about 2-3 dB more noise in the band, and 110A 2400L and 600L
// lost their messages at the chain test's SNR (tests/cutter_modems.py).

#pragma once

#include "cic.h"

#include <cmath>
#include <complex>
#include <cstdint>
#include <memory>
#include <stdexcept>
#include <string>
#include <vector>

namespace gale {

using cf = std::complex<float>;

// Complex oscillator e^{j 2 pi f n / rate}, phase kept in double.
class Nco {
public:
    Nco(double freq_hz, double rate_hz) : step_(2.0 * M_PI * freq_hz / rate_hz) {}
    // Multiply x[0..n) by the oscillator, in place.
    void mix(cf* x, size_t n) {
        // Float rotator, restarted from the double phase every SEG samples so its
        // error never builds up. Plain float arithmetic: std::complex multiply
        // goes through the slow NaN-checking path without -ffast-math.
        constexpr size_t SEG = 1024;
        const float sr = static_cast<float>(std::cos(step_)), si = static_cast<float>(std::sin(step_));
        float* p = reinterpret_cast<float*>(x);
        for (size_t s = 0; s < n; s += SEG) {
            double ph = std::fmod(phase_ + step_ * static_cast<double>(s), 2.0 * M_PI);
            float rr = static_cast<float>(std::cos(ph)), ri = static_cast<float>(std::sin(ph));
            size_t e = std::min(n, s + SEG);
            for (size_t i = s; i < e; ++i) {
                float xr = p[2 * i], xi = p[2 * i + 1];
                p[2 * i] = xr * rr - xi * ri;
                p[2 * i + 1] = xr * ri + xi * rr;
                float nr = rr * sr - ri * si;
                ri = rr * si + ri * sr;
                rr = nr;
            }
        }
        phase_ = std::fmod(phase_ + step_ * static_cast<double>(n), 2.0 * M_PI);
    }
    // Run on n samples without mixing any: the phase a mix() of n would leave.
    void advance(size_t n) { phase_ = std::fmod(phase_ + step_ * static_cast<double>(n), 2.0 * M_PI); }

private:
    double step_;
    double phase_ = 0.0;
};

// Decimate-by-m FIR low-pass (Blackman-windowed sinc), complex data, real taps.
class DecimFir {
public:
    DecimFir(double in_rate, unsigned m, double pass_hz, double stop_hz) : m_(m) {
        double trans = stop_hz - pass_hz;
        if (trans <= 0) throw std::runtime_error("FIR stop edge below pass edge");
        int taps = static_cast<int>(std::ceil(5.5 * in_rate / trans)) | 1;
        double fc = (pass_hz + stop_hz) / 2.0 / in_rate;  // cycles/sample
        h_.resize(taps);
        double sum = 0;
        for (int i = 0; i < taps; ++i) {
            double n = i - (taps - 1) / 2.0;
            double sinc = n == 0 ? 2 * fc : std::sin(2 * M_PI * fc * n) / (M_PI * n);
            double w = 0.42 - 0.5 * std::cos(2 * M_PI * i / (taps - 1)) +
                       0.08 * std::cos(4 * M_PI * i / (taps - 1));
            h_[i] = static_cast<float>(sinc * w);
            sum += h_[i];
        }
        for (auto& t : h_) t = static_cast<float>(t / sum);
        hist_.assign(taps - 1, cf(0, 0));
    }

    // Append in[0..n) and write every m-th filtered sample to out. Returns count.
    size_t process(const cf* in, size_t n, cf* out) {
        const size_t taps = h_.size();
        buf_.resize(hist_.size() + n);
        std::copy(hist_.begin(), hist_.end(), buf_.begin());
        std::copy(in, in + n, buf_.begin() + hist_.size());
        size_t produced = 0;
        // Output k uses buf_[start .. start+taps), newest sample last.
        size_t start = phase_;
        for (; start + taps <= buf_.size(); start += m_) {
            float re = 0, im = 0;
            const cf* x = &buf_[start];
            for (size_t i = 0; i < taps; ++i) {
                re += h_[taps - 1 - i] * x[i].real();
                im += h_[taps - 1 - i] * x[i].imag();
            }
            out[produced++] = cf(re, im);
        }
        phase_ = start - (buf_.size() - (taps - 1));
        std::copy(buf_.end() - (taps - 1), buf_.end(), hist_.begin());
        return produced;
    }

    unsigned factor() const { return m_; }
    // Group delay in input samples.
    double delay() const { return (h_.size() - 1) / 2.0; }
    size_t taps() const { return h_.size(); }

private:
    unsigned m_;
    std::vector<float> h_;
    std::vector<cf> hist_, buf_;
    size_t phase_ = 0;
};

// Wideband I/Q decimated for wwv_live: keeps +-150 kHz (WWV sits at +100 kHz),
// int16 I/Q in and out at the same level (filter DC gain 1), so wwv_live's -g
// scaling matches a native-rate stream.
class WwvDecimator {
public:
    static constexpr double PASS_HZ = 150e3;

    WwvDecimator(double in_rate, double out_rate) {
        double ratio = in_rate / out_rate;
        long total = std::lround(ratio);
        if (std::fabs(ratio - total) > 1e-9 || total < 1)
            throw std::runtime_error("WWV rate must divide the input rate");
        std::vector<unsigned> f;
        long d = total;
        for (unsigned p : {8u, 5u, 4u, 2u, 3u, 7u, 10u})
            while (d % p == 0 && d > 1) { f.push_back(p); d /= p; }
        if (d != 1) throw std::runtime_error("WWV decimation has a prime factor > 10");
        double r = in_rate;
        for (unsigned m : f) {
            double r_out = r / m;
            stages_.emplace_back(r, m, PASS_HZ, r_out - PASS_HZ);
            r = r_out;
        }
        double scale = 1;
        for (auto& s : stages_) { delay_in_ += s.delay() * scale; scale *= s.factor(); }
    }

    // in: interleaved int16 I/Q. Appends decimated interleaved int16 I/Q to out.
    void process(const std::vector<int16_t>& in, std::vector<int16_t>& out) {
        size_t n = in.size() / 2;
        a_.resize(n);
        const float k = 1.0f / 32768.0f;
        for (size_t i = 0; i < n; ++i) a_[i] = cf(in[2 * i] * k, in[2 * i + 1] * k);
        size_t m = n;
        for (auto& s : stages_) {
            b_.resize(m / s.factor() + 2);
            m = s.process(a_.data(), m, b_.data());
            a_.swap(b_);
        }
        for (size_t i = 0; i < m; ++i) {
            out.push_back(clip(a_[i].real() * 32768.0f));
            out.push_back(clip(a_[i].imag() * 32768.0f));
        }
    }

    double delay_in() const { return delay_in_; }

private:
    static int16_t clip(float v) {
        if (v > 32767.f) v = 32767.f;
        if (v < -32768.f) v = -32768.f;
        return static_cast<int16_t>(std::lrint(v));
    }
    std::vector<DecimFir> stages_;
    std::vector<cf> a_, b_;
    double delay_in_ = 0;
};

class Channel {
public:
    static constexpr double OUT_RATE = 8000.0;
    // Audio 300..3300 Hz (serial-tone modems; ALE's 750..2500 Hz inside it) sits at
    // -1.5..+1.5 kHz around CENTER_HZ. The decimating stages only keep aliases out of
    // +-DECIM_PASS_HZ; the sideband filter (+-SB_PASS_HZ, stop from SB_STOP_HZ) then
    // rejects the lower sideband from audio 300 Hz up (its image sits at -2.1 kHz).
    static constexpr double CENTER_HZ = 1800.0;
    static constexpr double SB_PASS_HZ = 1500.0, SB_STOP_HZ = 2100.0;
    static constexpr double DECIM_PASS_HZ = SB_STOP_HZ;

    Channel(double in_rate, double center_hz, double dial_hz)
        : dial_hz_(dial_hz),
          down_(-(dial_hz + CENTER_HZ - center_hz), in_rate),
          up_(CENTER_HZ, OUT_RATE),
          sideband_(OUT_RATE, 1, SB_PASS_HZ, SB_STOP_HZ) {
        double ratio = in_rate / OUT_RATE;
        long total = std::lround(ratio);
        if (std::fabs(ratio - total) > 1e-9 || total < 1)
            throw std::runtime_error("input rate must be a whole multiple of 8000");
        if (std::fabs(dial_hz + CENTER_HZ - center_hz) + 3000.0 > in_rate / 2.0)
            throw std::runtime_error("channel " + std::to_string(dial_hz / 1e3) + " kHz is outside the captured span");
        // At high input rates a CIC does the first big reduction (no multiplies);
        // FIR stages finish to 8 kHz. Pick the largest CIC factor <= 125 that
        // leaves at least x10 for the FIRs.
        long d = total;
        if (total >= 100) {
            for (long m = 125; m >= 10; --m) {
                if (total % m || total / m < 10) continue;
                long r = total / m;
                for (long p : {10L, 8L, 5L, 4L, 2L, 3L, 7L})
                    while (r % p == 0 && r > 1) r /= p;
                if (r != 1) continue;
                cic_ = std::make_unique<CicDecim>(static_cast<unsigned>(m));
                d = total / m;
                break;
            }
        }
        // Factor the rest into FIR stages of at most 10, largest last (cheapest).
        std::vector<unsigned> f;
        for (unsigned p : {10u, 8u, 5u, 4u, 2u, 3u, 7u})
            while (d % p == 0 && d > 1) { f.push_back(p); d /= p; }
        if (d != 1) throw std::runtime_error("decimation " + std::to_string(total) + " has a prime factor > 10");
        // Do the big early reductions with the short filters: order stages so the
        // final (narrowest, longest) filter runs at the lowest rate.
        double r = cic_ ? in_rate / cic_->factor() : in_rate;
        for (size_t i = f.size(); i-- > 0;) {
            unsigned m = f[i];
            double r_out = r / m;
            stages_.emplace_back(r, m, DECIM_PASS_HZ, r_out - DECIM_PASS_HZ);
            r = r_out;
        }
        double delay = 0, scale = 1;
        if (cic_) { delay = cic_->delay(); scale = cic_->factor(); }
        for (auto& s : stages_) { delay += s.delay() * scale; scale *= s.factor(); }
        delay += sideband_.delay() * scale;
        delay_in_ = delay;
        decim_ = static_cast<unsigned>(total);
    }

    // Feed n complex input samples (already scaled to +-1). Appends audio to out.
    void process(const cf* iq, size_t n, std::vector<int16_t>& out) {
        a_.assign(iq, iq + n);
        down_.mix(a_.data(), n);
        size_t m = n;
        if (cic_) {
            b_.resize(m / cic_->factor() + 2);
            m = cic_->process(a_.data(), m, b_.data());
            a_.swap(b_);
        }
        for (auto& s : stages_) {
            b_.resize(m / s.factor() + 2);
            m = s.process(a_.data(), m, b_.data());
            a_.swap(b_);
        }
        b_.resize(m + 1);
        m = sideband_.process(a_.data(), m, b_.data());
        a_.swap(b_);
        up_.mix(a_.data(), m);
        for (size_t i = 0; i < m; ++i) out.push_back(agc(a_[i].real()));
    }

    // n input samples that are all zero fill for lost ones: append the n / decimation()
    // audio samples they stand for, as zeros, without filtering them (a reader that has
    // fallen behind gets through fill at once). The oscillators run on, and n a whole
    // number of decimations leaves every stage's phase where it was. False (and nothing
    // done) when n is not.
    bool skip(size_t n, std::vector<int16_t>& out) {
        if (n % decim_) return false;
        down_.advance(n);
        up_.advance(n / decim_);
        out.insert(out.end(), n / decim_, 0);
        return true;
    }

    double dial_hz() const { return dial_hz_; }
    // Input samples between an input sample and the audio sample it becomes.
    double delay_in() const { return delay_in_; }
    unsigned decimation() const { return decim_; }
    float level_db() const { return 10.0f * std::log10(power_ + 1e-30f); }
    std::string describe() const {
        std::string s;
        if (cic_) s = "/" + std::to_string(cic_->factor()) + "(cic4)";
        for (auto& st : stages_) s += (s.empty() ? "" : " ") + std::string("/") + std::to_string(st.factor()) + "(" + std::to_string(st.taps()) + "t)";
        return s + " sb(" + std::to_string(sideband_.taps()) + "t)";
    }

private:
    // Slow AGC: tracks mean power (fast up, slow down) and scales it to a
    // fixed RMS, so noise sits well above openALE's 200-count silence gate
    // and strong signals do not clip.
    int16_t agc(float x) {
        float p = x * x;
        float a = p > power_ ? ATTACK : RELEASE;
        power_ += a * (p - power_);
        float g = TARGET_RMS / std::sqrt(power_ + 1e-20f);
        if (g > MAX_GAIN) g = MAX_GAIN;
        float y = x * g;
        if (y > 32767.f) y = 32767.f;
        if (y < -32768.f) y = -32768.f;
        return static_cast<int16_t>(std::lrint(y));
    }
    static constexpr float TARGET_RMS = 4000.0f;
    static constexpr float ATTACK = 1.0f / (0.05f * 8000.0f);   // 50 ms
    static constexpr float RELEASE = 1.0f / (2.0f * 8000.0f);   // 2 s
    static constexpr float MAX_GAIN = 1e7f;

    double dial_hz_;
    Nco down_, up_;
    DecimFir sideband_;
    std::unique_ptr<CicDecim> cic_;
    std::vector<DecimFir> stages_;
    std::vector<cf> a_, b_;
    double delay_in_ = 0;
    unsigned decim_ = 1;
    float power_ = 1e-6f;
};

}  // namespace gale
