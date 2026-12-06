#include "dsp.h"

#include <algorithm>
#include <cmath>

namespace appc {

std::vector<float> rrc_taps(double sps, double alpha, int span) {
  int n = int(std::lround(2 * span * sps)) + 1;
  std::vector<float> h(n);
  double mid = (n - 1) / 2.0, e = 0;
  for (int i = 0; i < n; ++i) {
    double t = (i - mid) / sps;
    double v;
    if (std::fabs(t) < 1e-9) {
      v = 1.0 - alpha + 4 * alpha / kPi;
    } else if (alpha > 0 && std::fabs(std::fabs(4 * alpha * t) - 1.0) < 1e-9) {
      v = alpha / std::sqrt(2.0) *
          ((1 + 2 / kPi) * std::sin(kPi / (4 * alpha)) + (1 - 2 / kPi) * std::cos(kPi / (4 * alpha)));
    } else {
      v = (std::sin(kPi * t * (1 - alpha)) + 4 * alpha * t * std::cos(kPi * t * (1 + alpha))) /
          (kPi * t * (1 - (4 * alpha * t) * (4 * alpha * t)));
    }
    h[i] = float(v);
    e += v * v;
  }
  for (auto& v : h) v = float(v / std::sqrt(e));
  return h;
}

template <typename T>
static std::vector<T> fir_same_t(const std::vector<T>& x, const std::vector<float>& h) {
  int n = int(x.size()), m = int(h.size()), d = (m - 1) / 2;
  std::vector<T> y(n, T(0));
  for (int i = 0; i < n; ++i) {
    T acc(0);
    int k0 = std::max(0, i + d - (n - 1)), k1 = std::min(m - 1, i + d);
    for (int k = k0; k <= k1; ++k) acc += x[i + d - k] * h[k];
    y[i] = acc;
  }
  return y;
}

std::vector<cf> fir_same(const std::vector<cf>& x, const std::vector<float>& h) { return fir_same_t(x, h); }
std::vector<float> fir_same(const std::vector<float>& x, const std::vector<float>& h) { return fir_same_t(x, h); }

std::vector<float> lowpass_taps(double fc, int ntaps) {
  std::vector<float> h(ntaps);
  double mid = (ntaps - 1) / 2.0, s = 0;
  for (int i = 0; i < ntaps; ++i) {
    double t = i - mid;
    double v = (std::fabs(t) < 1e-9) ? 2 * fc : std::sin(2 * kPi * fc * t) / (kPi * t);
    double w = 0.42 - 0.5 * std::cos(2 * kPi * i / (ntaps - 1)) + 0.08 * std::cos(4 * kPi * i / (ntaps - 1));
    h[i] = float(v * w);
    s += v * w;
  }
  for (auto& v : h) v = float(v / s);
  return h;
}

std::vector<float> resample(const std::vector<float>& x, double in_rate, double out_rate) {
  if (std::fabs(in_rate - out_rate) < 1e-6) return x;
  double ratio = out_rate / in_rate;
  double fc = 0.5 * std::min(1.0, ratio) * 0.9;  // cutoff relative to input rate
  const int half = 32;                             // taps each side at the narrower rate
  double scale = std::min(1.0, ratio);
  int hw = int(std::ceil(half / scale));
  size_t nout = size_t(std::floor(x.size() * ratio));
  std::vector<float> y(nout);
  for (size_t j = 0; j < nout; ++j) {
    double t = j / ratio;  // position in input samples
    long c = long(std::floor(t));
    double acc = 0, ws = 0;
    for (long k = c - hw + 1; k <= c + hw; ++k) {
      if (k < 0 || k >= long(x.size())) continue;
      double d = t - k;
      double sinc = (std::fabs(d) < 1e-12) ? 2 * fc : std::sin(2 * kPi * fc * d) / (kPi * d);
      double u = d / hw;
      double w = (std::fabs(u) >= 1) ? 0 : 0.5 * (1 + std::cos(kPi * u));
      acc += x[k] * sinc * w;
      ws += sinc * w;
    }
    y[j] = float(ws != 0 ? acc / ws : 0);
  }
  return y;
}

static uint64_t splitmix(uint64_t& z) {
  z += 0x9e3779b97f4a7c15ULL;
  uint64_t r = z;
  r = (r ^ (r >> 30)) * 0xbf58476d1ce4e5b9ULL;
  r = (r ^ (r >> 27)) * 0x94d049bb133111ebULL;
  return r ^ (r >> 31);
}

Rng::Rng(uint64_t seed) {
  uint64_t z = seed;
  s_[0] = splitmix(z);
  s_[1] = splitmix(z);
}

uint32_t Rng::next_u32() {
  uint64_t s1 = s_[0];
  const uint64_t s0 = s_[1];
  uint64_t r = s0 + s1;
  s_[0] = s0;
  s1 ^= s1 << 23;
  s_[1] = s1 ^ s0 ^ (s1 >> 18) ^ (s0 >> 5);
  return uint32_t(r >> 32);
}

double Rng::uniform() { return (next_u32() + 0.5) / 4294967296.0; }

double Rng::gauss() {
  if (have_spare_) {
    have_spare_ = false;
    return spare_;
  }
  double u, v, s;
  do {
    u = 2 * uniform() - 1;
    v = 2 * uniform() - 1;
    s = u * u + v * v;
  } while (s >= 1 || s == 0);
  double m = std::sqrt(-2 * std::log(s) / s);
  spare_ = v * m;
  have_spare_ = true;
  return u * m;
}

}  // namespace appc
