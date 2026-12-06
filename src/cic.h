// SPDX-License-Identifier: GPL-3.0-or-later
//
// Complex CIC decimator, order 4, integer arithmetic (wraps correctly mod 2^64).
// Cheap first stage for a high input rate: 8 adds and 8 subtracts per output
// pair, no multiplies. For a narrow passband (ALE: +-1.5 kHz) at an output rate
// of tens of kHz, droop is a fraction of a dB and alias rejection is ~100 dB.

#pragma once

#include <cmath>
#include <complex>
#include <cstdint>

namespace gale {

class CicDecim {
public:
    static constexpr int ORDER = 4;  // process() is written out for 4
    static constexpr double IN_SCALE = 1 << 20;  // float input +-1 -> integer

    explicit CicDecim(unsigned m) : m_(m) {
        // Gain m^ORDER; scale the output back to the input level.
        out_scale_ = 1.0 / (IN_SCALE * std::pow(static_cast<double>(m), ORDER));
    }

    size_t process(const std::complex<float>* in, size_t n, std::complex<float>* out) {
        size_t produced = 0;
        const float* f = reinterpret_cast<const float*>(in);
        const float sc = static_cast<float>(IN_SCALE);
        // State in locals (unsigned: wraps mod 2^64 by definition) so it stays in
        // registers; members would be reloaded every sample for aliasing reasons.
        uint64_t a0 = ii_[0], a1 = ii_[1], a2 = ii_[2], a3 = ii_[3];
        uint64_t b0 = iq_[0], b1 = iq_[1], b2 = iq_[2], b3 = iq_[3];
        unsigned count = count_;
        for (size_t k = 0; k < n; ++k) {
            // Truncating conversion (one instruction); its bias is far below the noise.
            uint64_t xi = static_cast<uint64_t>(static_cast<int64_t>(f[2 * k] * sc));
            uint64_t xq = static_cast<uint64_t>(static_cast<int64_t>(f[2 * k + 1] * sc));
            a0 += xi; a1 += a0; a2 += a1; a3 += a2;
            b0 += xq; b1 += b0; b2 += b1; b3 += b2;
            if (++count == m_) {
                count = 0;
                uint64_t yi = a3, yq = b3, t;
                for (int s = 0; s < ORDER; ++s) {
                    t = yi; yi -= static_cast<uint64_t>(ci_[s]); ci_[s] = static_cast<int64_t>(t);
                    t = yq; yq -= static_cast<uint64_t>(cq_[s]); cq_[s] = static_cast<int64_t>(t);
                }
                out[produced++] = std::complex<float>(static_cast<float>(static_cast<int64_t>(yi) * out_scale_),
                                                      static_cast<float>(static_cast<int64_t>(yq) * out_scale_));
            }
        }
        ii_[0] = static_cast<int64_t>(a0); ii_[1] = static_cast<int64_t>(a1);
        ii_[2] = static_cast<int64_t>(a2); ii_[3] = static_cast<int64_t>(a3);
        iq_[0] = static_cast<int64_t>(b0); iq_[1] = static_cast<int64_t>(b1);
        iq_[2] = static_cast<int64_t>(b2); iq_[3] = static_cast<int64_t>(b3);
        count_ = count;
        return produced;
    }

    unsigned factor() const { return m_; }
    // Group delay in input samples: ORDER * (m - 1) / 2.
    double delay() const { return ORDER * (m_ - 1) / 2.0; }

private:
    unsigned m_;
    unsigned count_ = 0;
    double out_scale_;
    int64_t ii_[ORDER] = {}, iq_[ORDER] = {}, ci_[ORDER] = {}, cq_[ORDER] = {};
};

}  // namespace gale
