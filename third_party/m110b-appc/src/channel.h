// Watterson HF channel simulator (test use only): two independently Rayleigh-fading paths with
// Gaussian Doppler spectra, plus frequency offset, sample-clock offset and AWGN in a 3 kHz band.
#pragma once
#include <cstdint>
#include <string>
#include <vector>

#include "dsp.h"

namespace appc {

struct ChannelConfig {
  std::string name = "awgn";  // awgn | good | moderate | poor | flutter? (see channel.cpp)
  double delay_ms = 0;        // second path delay
  double spread_hz = 0;       // two-sigma Doppler spread per path
  bool fading = false;
  double snr_db = 30;         // average signal power / noise power in 3 kHz
  double freq_offset_hz = 0;
  double clock_ppm = 0;       // receiver sample clock error
  uint64_t seed = 1;
};

// CCIR/ITU presets: "awgn", "good" (0.5 ms, 0.1 Hz), "moderate" (1 ms, 0.5 Hz), "poor" (2 ms, 1 Hz).
bool channel_preset(const std::string& name, ChannelConfig& c);

// Apply the channel to complex baseband at fs (9600) and return real passband on the 1800 Hz
// carrier with noise added. `active_from/to` mark the samples used to measure signal power.
std::vector<float> apply_channel(const std::vector<cf>& bb, double fs, const ChannelConfig& c, double level,
                                 size_t active_from, size_t active_to);

}  // namespace appc
