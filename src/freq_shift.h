// SPDX-License-Identifier: GPL-3.0-or-later
//
// Single-sideband frequency shift of real audio: moves every component up by
// shift_hz (negative moves down). Hilbert FIR builds the analytic signal, a
// complex oscillator mixes it, and the real part is the shifted audio.
// Delay: (TAPS-1)/2 samples.

#pragma once

#include <cmath>
#include <cstdint>
#include <vector>

namespace gale {

class FreqShift {
public:
    static constexpr int TAPS = 127;  // odd; flat to ~100 Hz at 8 kHz
    static constexpr int DELAY = (TAPS - 1) / 2;

    FreqShift(double shift_hz, double rate_hz)
        : step_(2.0 * M_PI * shift_hz / rate_hz), hist_(TAPS, 0.0f), taps_(TAPS, 0.0f) {
        for (int i = 0; i < TAPS; ++i) {
            int n = i - DELAY;
            if (n % 2 == 0) continue;  // even taps of an ideal Hilbert are zero
            double w = 0.42 - 0.5 * std::cos(2 * M_PI * i / (TAPS - 1)) +
                       0.08 * std::cos(4 * M_PI * i / (TAPS - 1));  // Blackman
            taps_[i] = static_cast<float>(2.0 / (M_PI * n) * w);
        }
    }

    // In-place is allowed (out may equal in).
    void process(const int16_t* in, int16_t* out, uint32_t n) {
        for (uint32_t k = 0; k < n; ++k) {
            hist_[pos_] = in[k];
            // Hilbert output for the sample DELAY ago
            float q = 0.0f;
            int idx = pos_;
            for (int i = 0; i < TAPS; ++i) {  // taps_[i] pairs with sample i back... reversed
                q += taps_[i] * hist_[idx];
                idx = idx == 0 ? TAPS - 1 : idx - 1;
            }
            int d = pos_ - DELAY;
            if (d < 0) d += TAPS;
            float i_ = hist_[d];
            double c = std::cos(phase_), s = std::sin(phase_);
            double y = i_ * c - q * s;
            phase_ += step_;
            if (phase_ > M_PI) phase_ -= 2 * M_PI;
            if (phase_ < -M_PI) phase_ += 2 * M_PI;
            if (y > 32767) y = 32767;
            if (y < -32768) y = -32768;
            out[k] = static_cast<int16_t>(std::lrint(y));
            pos_ = pos_ + 1 == TAPS ? 0 : pos_ + 1;
        }
    }

private:
    double step_;
    double phase_ = 0.0;
    std::vector<float> hist_;
    std::vector<float> taps_;
    int pos_ = 0;
};

}  // namespace gale
