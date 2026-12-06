// Small DSP helpers shared by the transmitter, receiver and channel simulator.
#pragma once
#include <complex>
#include <cstdint>
#include <vector>

namespace appc {

using cf = std::complex<float>;
using cd = std::complex<double>;

constexpr double kPi = 3.14159265358979323846;

// Root-raised-cosine taps, unit energy, span in symbols each side.
std::vector<float> rrc_taps(double sps, double alpha, int span_symbols);

// Direct-form FIR over a whole buffer (output same length as input, delay = (ntaps-1)/2 removed).
std::vector<cf> fir_same(const std::vector<cf>& x, const std::vector<float>& h);
std::vector<float> fir_same(const std::vector<float>& x, const std::vector<float>& h);

// Windowed-sinc arbitrary-ratio resampler for real signals (offline, whole buffer).
std::vector<float> resample(const std::vector<float>& x, double in_rate, double out_rate);

// Low-pass windowed-sinc design (cutoff as fraction of sample rate, 0..0.5).
std::vector<float> lowpass_taps(double cutoff, int ntaps);

// Simple deterministic RNG (xoshiro128+ style) so tests are reproducible across platforms.
class Rng {
 public:
  explicit Rng(uint64_t seed);
  uint32_t next_u32();
  double uniform();           // [0,1)
  double gauss();             // N(0,1)
 private:
  uint64_t s_[2];
  bool have_spare_ = false;
  double spare_ = 0;
};

}  // namespace appc
