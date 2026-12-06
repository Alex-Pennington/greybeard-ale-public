#include "wav.h"

#include <cmath>
#include <cstdint>
#include <algorithm>
#include <cstring>
#include <fstream>

namespace appc {

static uint32_t rd32(const unsigned char* p) { return p[0] | (p[1] << 8) | (p[2] << 16) | (uint32_t(p[3]) << 24); }
static uint16_t rd16(const unsigned char* p) { return uint16_t(p[0] | (p[1] << 8)); }

bool read_wav(const std::string& path, Wav& out, std::string* err) {
  auto fail = [&](const char* m) {
    if (err) *err = m;
    return false;
  };
  std::ifstream f(path, std::ios::binary);
  if (!f) return fail("cannot open file");
  std::vector<unsigned char> d((std::istreambuf_iterator<char>(f)), std::istreambuf_iterator<char>());
  if (d.size() < 12 || std::memcmp(d.data(), "RIFF", 4) || std::memcmp(d.data() + 8, "WAVE", 4))
    return fail("not a RIFF/WAVE file");
  size_t pos = 12;
  int fmt = 0, ch = 0, bits = 0;
  uint32_t rate = 0;
  const unsigned char* data = nullptr;
  size_t dlen = 0;
  while (pos + 8 <= d.size()) {
    uint32_t len = rd32(&d[pos + 4]);
    const unsigned char* body = &d[pos + 8];
    size_t avail = d.size() - (pos + 8);
    if (!std::memcmp(&d[pos], "fmt ", 4) && len >= 16) {
      fmt = rd16(body);
      ch = rd16(body + 2);
      rate = rd32(body + 4);
      bits = rd16(body + 14);
      if (fmt == 0xFFFE && len >= 26) fmt = rd16(body + 24);  // WAVE_FORMAT_EXTENSIBLE subformat
    } else if (!std::memcmp(&d[pos], "data", 4)) {
      data = body;
      dlen = std::min<size_t>(len, avail);  // tolerate truncated/streamed files
    }
    pos += 8 + len + (len & 1);
  }
  if (!fmt || !data || ch <= 0 || rate == 0) return fail("missing fmt or data chunk");
  int bps = bits / 8;
  if (bps <= 0) return fail("bad bits per sample");
  size_t frames = dlen / (size_t(bps) * ch);
  out.rate = rate;
  out.samples.assign(frames, 0.f);
  for (size_t i = 0; i < frames; ++i) {
    double acc = 0;
    for (int c = 0; c < ch; ++c) {
      const unsigned char* p = data + (i * ch + c) * bps;
      double v;
      if (fmt == 3 && bits == 32) {
        float fv;
        std::memcpy(&fv, p, 4);
        v = fv;
      } else if (fmt == 3 && bits == 64) {
        double dv;
        std::memcpy(&dv, p, 8);
        v = dv;
      } else if (fmt == 1 && bits == 8) {
        v = (p[0] - 128) / 128.0;
      } else if (fmt == 1 && bits == 16) {
        v = int16_t(rd16(p)) / 32768.0;
      } else if (fmt == 1 && bits == 24) {
        int32_t s = (p[0] << 8) | (p[1] << 16) | (p[2] << 24);
        v = (s >> 8) / 8388608.0;
      } else if (fmt == 1 && bits == 32) {
        v = int32_t(rd32(p)) / 2147483648.0;
      } else {
        return fail("unsupported sample format");
      }
      acc += v;
    }
    out.samples[i] = float(acc / ch);
  }
  return true;
}

bool write_wav16(const std::string& path, const std::vector<float>& x, double rate, std::string* err) {
  std::ofstream f(path, std::ios::binary);
  if (!f) {
    if (err) *err = "cannot create file";
    return false;
  }
  auto w32 = [&](uint32_t v) { f.put(char(v)).put(char(v >> 8)).put(char(v >> 16)).put(char(v >> 24)); };
  auto w16 = [&](uint16_t v) { f.put(char(v)).put(char(v >> 8)); };
  uint32_t r = uint32_t(std::lround(rate));
  uint32_t dbytes = uint32_t(x.size() * 2);
  f.write("RIFF", 4);
  w32(36 + dbytes);
  f.write("WAVEfmt ", 8);
  w32(16);
  w16(1);
  w16(1);
  w32(r);
  w32(r * 2);
  w16(2);
  w16(16);
  f.write("data", 4);
  w32(dbytes);
  for (float v : x) {
    long s = std::lround(v * 32767.0);
    if (s > 32767) s = 32767;
    if (s < -32768) s = -32768;
    w16(uint16_t(int16_t(s)));
  }
  return bool(f);
}

}  // namespace appc
