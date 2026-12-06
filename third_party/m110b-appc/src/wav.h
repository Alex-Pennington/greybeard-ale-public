// Minimal mono WAV reader/writer (PCM 8/16/24/32-bit and IEEE float; multi-channel input is mixed to mono).
#pragma once
#include <string>
#include <vector>

namespace appc {

struct Wav {
  double rate = 0;
  std::vector<float> samples;  // mono, nominal full scale +-1
};

bool read_wav(const std::string& path, Wav& out, std::string* err = nullptr);
bool write_wav16(const std::string& path, const std::vector<float>& x, double rate, std::string* err = nullptr);

}  // namespace appc
