#include "channel.h"

#include <cmath>

#include "tables.h"

namespace appc {

bool channel_preset(const std::string& name, ChannelConfig& c) {
  c.name = name;
  if (name == "awgn") {
    c.fading = false;
    c.delay_ms = 0;
    c.spread_hz = 0;
  } else if (name == "good") {
    c.fading = true;
    c.delay_ms = 0.5;
    c.spread_hz = 0.1;
  } else if (name == "moderate") {
    c.fading = true;
    c.delay_ms = 1.0;
    c.spread_hz = 0.5;
  } else if (name == "static2") {  // two paths 1 ms apart, essentially frozen (diagnostic)
    c.fading = true;
    c.delay_ms = 1.0;
    c.spread_hz = 0.001;
  } else if (name == "poor") {
    c.fading = true;
    c.delay_ms = 2.0;
    c.spread_hz = 1.0;
  } else {
    return false;
  }
  return true;
}

// Complex Gaussian process with Gaussian power spectrum (std = spread/2), unit mean power,
// sampled at fs over n samples.
static std::vector<cd> fading_process(size_t n, double fs, double spread_hz, Rng& rng) {
  double sig_f = spread_hz / 2.0;
  double ftap = std::max(20.0, 20.0 * spread_hz);
  // a Gaussian filter of time std s_t gives a power spectrum of std 1/(2*sqrt(2)*pi*s_t)
  double sig_t = 1.0 / (2 * std::sqrt(2.0) * kPi * sig_f) * ftap;  // in tap samples
  int half = int(std::ceil(4 * sig_t));
  std::vector<double> h(2 * half + 1);
  double e = 0;
  for (int i = -half; i <= half; ++i) {
    double v = std::exp(-0.5 * (i / sig_t) * (i / sig_t));
    h[i + half] = v;
    e += v * v;
  }
  for (auto& v : h) v /= std::sqrt(e);
  size_t nt = size_t(double(n) / fs * ftap) + 3;
  std::vector<cd> white(nt + h.size());
  for (auto& w : white) w = cd(rng.gauss(), rng.gauss()) / std::sqrt(2.0);
  std::vector<cd> g(nt);
  for (size_t t = 0; t < nt; ++t) {
    cd acc(0);
    for (size_t j = 0; j < h.size(); ++j) acc += white[t + j] * h[j];
    g[t] = acc;
  }
  std::vector<cd> out(n);
  for (size_t i = 0; i < n; ++i) {
    double tt = double(i) / fs * ftap;
    size_t a = size_t(tt);
    double fr = tt - double(a);
    out[i] = g[a] * (1 - fr) + g[a + 1] * fr;
  }
  return out;
}

std::vector<float> apply_channel(const std::vector<cf>& bb, double fs, const ChannelConfig& c, double level,
                                 size_t af, size_t at) {
  Rng rng(c.seed * 0x9E3779B97F4A7C15ULL + 12345);
  size_t n = bb.size();
  std::vector<cd> y(n);
  if (c.fading) {
    auto g1 = fading_process(n, fs, c.spread_hz, rng);
    auto g2 = fading_process(n, fs, c.spread_hz, rng);
    double dly = c.delay_ms * 1e-3 * fs;
    long di = long(std::floor(dly));
    double df = dly - di;
    for (size_t i = 0; i < n; ++i) {
      cd p2(0);
      long j = long(i) - di;
      if (j >= 1 && j < long(n)) p2 = cd(bb[j]) * (1 - df) + cd(bb[j - 1]) * df;
      else if (j == 0) p2 = cd(bb[0]) * (1 - df);
      y[i] = (cd(bb[i]) * g1[i] + p2 * g2[i]) / std::sqrt(2.0);
    }
  } else {
    for (size_t i = 0; i < n; ++i) y[i] = cd(bb[i]);
  }
  // frequency offset + carrier, then real passband
  std::vector<double> pb(n);
  const double w = 2 * kPi * (kCarrierHz + c.freq_offset_hz) / fs;
  for (size_t i = 0; i < n; ++i) {
    double ph = w * double(i);
    pb[i] = level * (y[i].real() * std::cos(ph) - y[i].imag() * std::sin(ph));
  }
  // signal power over the active part. For fading, use the expected (unfaded) power so that SNR is
  // the average SNR, as the CCIR tests define it.
  double ps = 0;
  if (at > af) {
    for (size_t i = af; i < at && i < n; ++i) {
      double v = level * std::abs(bb[i]);
      ps += 0.5 * v * v;  // mean of cos^2
    }
    ps /= double(std::min(at, n) - af);
  }
  double noise_in_3k = ps / std::pow(10.0, c.snr_db / 10.0);
  double sig2 = noise_in_3k / (3000.0 / (fs / 2));
  double sn = std::sqrt(sig2);
  for (auto& v : pb) v += sn * rng.gauss();
  // receiver clock error: resample by (1 + ppm)
  std::vector<float> out(pb.begin(), pb.end());
  if (c.clock_ppm != 0) out = resample(out, fs, fs * (1 + c.clock_ppm * 1e-6));
  return out;
}

}  // namespace appc
