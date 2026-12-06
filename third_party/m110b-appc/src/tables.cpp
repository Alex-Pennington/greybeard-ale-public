#include "tables.h"

#include <cmath>

namespace appc {

int rate_bps(Rate r) {
  static const int v[] = {0, 3200, 4800, 6400, 8000, 9600, 12800};
  return v[int(r)];
}
int intlv_frames(Intlv i) {
  static const int v[] = {0, 1, 3, 9, 18, 36, 72};
  return v[int(i)];
}
const char* intlv_name(Intlv i) {
  static const char* v[] = {"?", "US", "VS", "S", "M", "L", "VL"};
  return v[int(i)];
}
int bits_per_symbol(Rate r) {
  static const int v[] = {0, 2, 3, 4, 5, 6, 6};
  return v[int(r)];
}
bool mode_valid(const Mode& m) {
  int r = int(m.rate), i = int(m.intlv);
  if (r < 1 || r > 6 || i < 1 || i > 6) return false;
  if (m.rate == Rate::R12800) return m.intlv == Intlv::US;
  return true;
}
bool parse_rate(const std::string& s, Rate& r) {
  for (int k = 1; k <= 6; ++k)
    if (s == std::to_string(rate_bps(Rate(k)))) {
      r = Rate(k);
      return true;
    }
  return false;
}
bool parse_intlv(const std::string& s, Intlv& i) {
  for (int k = 1; k <= 6; ++k)
    if (s == intlv_name(Intlv(k)) || s == std::to_string(intlv_frames(Intlv(k)))) {
      i = Intlv(k);
      return true;
    }
  return false;
}
std::string mode_name(const Mode& m) { return std::to_string(rate_bps(m.rate)) + intlv_name(m.intlv); }

// Table 14 (input data bits per interleaver block) = bps * 0.12 s * frames.
int info_bits_per_block(const Mode& m) {
  if (m.rate == Rate::R12800) return 1536;
  return rate_bps(m.rate) * 12 / 100 * intlv_frames(m.intlv);
}
// Table 15: interleaver size = 256 * bits/symbol * frames.
int intlv_size(const Mode& m) { return kDataLen * bits_per_symbol(m.rate) * intlv_frames(m.intlv); }
// Table 16.
int intlv_increment(const Mode& m) {
  static const int inc[6][6] = {
      {97, 229, 805, 1393, 3281, 6985},        // 3200
      {145, 361, 1045, 2089, 5137, 10273},     // 4800
      {189, 481, 1393, 3281, 6985, 11141},     // 6400
      {201, 601, 1741, 3481, 8561, 14441},     // 8000
      {229, 805, 2089, 5137, 10273, 17329},    // 9600
      {1, 1, 1, 1, 1, 1},                      // 12800: no interleaving
  };
  return inc[int(m.rate) - 1][int(m.intlv) - 1];
}

const std::array<uint8_t, kSyncLen> kSyncSyms = {
    1, 5, 1, 3, 6, 1, 3, 1, 1, 6, 3, 7, 7, 3, 5, 4, 3, 6, 6, 4, 5, 4, 0,
    2, 2, 2, 6, 0, 7, 5, 7, 4, 0, 7, 5, 7, 1, 6, 1, 0, 5, 2, 2, 6, 2, 3,
    6, 0, 0, 5, 1, 4, 2, 2, 2, 3, 4, 0, 6, 2, 7, 4, 3, 3, 7, 2, 0, 2, 6,
    4, 4, 1, 7, 6, 2, 0, 6, 2, 3, 6, 7, 4, 3, 6, 1, 3, 7, 4, 6, 5, 7, 2,
    0, 1, 1, 1, 4, 4, 0, 0, 5, 7, 7, 4, 7, 3, 5, 4, 1, 6, 5, 6, 6, 4, 6,
    3, 4, 3, 0, 7, 1, 3, 4, 7, 0, 1, 4, 3, 3, 3, 5, 1, 1, 1, 4, 6, 1, 0,
    6, 0, 1, 3, 1, 4, 1, 7, 7, 6, 3, 0, 0, 7, 2, 7, 2, 0, 2, 6, 1, 1, 1,
    2, 7, 7, 5, 3, 3, 6, 0, 5, 3, 3, 1, 0, 7, 1, 1, 0, 3, 0, 4, 0, 7, 3,
};

const std::array<uint8_t, kProbeLen> kProbePlus = {0, 0, 0, 0, 0, 2, 4, 6, 0, 4, 0, 4, 0, 6, 4, 2,
                                                   0, 0, 0, 0, 0, 2, 4, 6, 0, 4, 0, 4, 0, 6, 4};

int qpsk_map(int dibit) {
  static const int m[4] = {0, 2, 6, 4};  // 00->0, 01->2, 10->6, 11->4
  return m[dibit & 3];
}
int psk8_map(int tribit) {
  static const int m[8] = {1, 0, 2, 3, 6, 7, 5, 4};
  return m[tribit & 7];
}

static int rate_code(Rate r) { return int(r); }      // 001..110
static int intlv_code(Intlv i) { return int(i); }    // 001..110

std::array<uint8_t, 3> d_values(const Mode& m) {
  int rc = rate_code(m.rate), ic = intlv_code(m.intlv);
  std::array<uint8_t, 3> d{};
  for (int i = 0; i < 3; ++i) {
    int rb = (rc >> (2 - i)) & 1, ib = (ic >> (2 - i)) & 1;
    d[i] = uint8_t(qpsk_map((rb << 1) | ib));
  }
  return d;
}

std::vector<uint8_t> mode_block(const Mode& m) {
  static const int barker[13] = {0, 4, 0, 4, 0, 0, 4, 4, 0, 0, 0, 0, 0};
  std::vector<uint8_t> v;
  v.reserve(kModeBlockLen);
  for (int i = 0; i < 31; ++i) v.push_back(kProbePlus[i]);
  v.push_back(2);  // 32nd symbol of the extended "+" probe
  auto d = d_values(m);
  for (int b = 0; b < 3; ++b)
    for (int i = 0; i < 13; ++i) v.push_back(uint8_t((d[b] + barker[i]) & 7));
  v.push_back(6);  // first symbol of the extended "-" probe
  for (int i = 0; i < 31; ++i) v.push_back(uint8_t((kProbePlus[i] + 4) & 7));
  return v;
}

int probe_sign(const Mode& m, int k) {
  if (k <= 0) return -1;
  if (k >= 72) return +1;
  int g = (k - 1) / 18, p = (k - 1) % 18;  // p = 0..17 within the group
  if (p < 7) return -1;
  if (p == 7 || p == 17) return +1;
  int sidx = p - 8;  // S0..S8
  int code;
  if (sidx < 3)
    code = (rate_code(m.rate) >> (2 - sidx)) & 1;
  else if (sidx < 6)
    code = (intlv_code(m.intlv) >> (5 - sidx)) & 1;
  else
    code = ((g + 1) >> (8 - sidx)) & 1;
  return code ? -1 : +1;
}

std::complex<float> psk8(int n) {
  static const float c = 0.70710678f;
  static const std::complex<float> p[8] = {{1, 0}, {c, c}, {0, 1}, {-c, c}, {-1, 0}, {-c, -c}, {0, -1}, {c, -c}};
  return p[n & 7];
}

const std::vector<std::complex<float>>& qam_points(Rate r) {
  static const std::vector<std::complex<float>> q16 = {
      {0.866025f, 0.500000f},  {0.500000f, 0.866025f},  {1.000000f, 0.000000f},  {0.258819f, 0.258819f},
      {-0.500000f, 0.866025f}, {0.000000f, 1.000000f},  {-0.866025f, 0.500000f}, {-0.258819f, 0.258819f},
      {0.500000f, -0.866025f}, {0.000000f, -1.000000f}, {0.866025f, -0.500000f}, {0.258819f, -0.258819f},
      {-0.866025f, -0.500000f}, {-0.500000f, -0.866025f}, {-1.000000f, 0.000000f}, {-0.258819f, -0.258819f},
  };
  static const std::vector<std::complex<float>> q32 = [] {
    const float a[16][2] = {{0.866380f, 0.499386f}, {0.984849f, 0.173415f}, {0.499386f, 0.866380f},
                            {0.173415f, 0.984849f}, {0.520246f, 0.520246f}, {0.520246f, 0.173415f},
                            {0.173415f, 0.520246f}, {0.173415f, 0.173415f}, {-0.866380f, 0.499386f},
                            {-0.984849f, 0.173415f}, {-0.499386f, 0.866380f}, {-0.173415f, 0.984849f},
                            {-0.520246f, 0.520246f}, {-0.520246f, 0.173415f}, {-0.173415f, 0.520246f},
                            {-0.173415f, 0.173415f}};
    std::vector<std::complex<float>> v(32);
    for (int i = 0; i < 16; ++i) {
      v[i] = {a[i][0], a[i][1]};
      v[i + 16] = {a[i][0], -a[i][1]};  // symbols 16..31 mirror in Q
    }
    return v;
  }();
  static const std::vector<std::complex<float>> q64 = [] {
    const float a[32][2] = {
        {1.000000f, 0.000000f},  {0.822878f, 0.568218f},  {0.821137f, 0.152996f},  {0.932897f, 0.360142f},
        {0.000000f, -1.000000f}, {0.822878f, -0.568218f}, {0.821137f, -0.152996f}, {0.932897f, -0.360142f},
        {0.568218f, 0.822878f},  {0.588429f, 0.588429f},  {0.588429f, 0.117686f},  {0.588429f, 0.353057f},
        {0.568218f, -0.822878f}, {0.588429f, -0.588429f}, {0.588429f, -0.117686f}, {0.588429f, -0.353057f},
        {0.152996f, 0.821137f},  {0.117686f, 0.588429f},  {0.117686f, 0.117686f},  {0.117686f, 0.353057f},
        {0.152996f, -0.821137f}, {0.117686f, -0.588429f}, {0.117686f, -0.117686f}, {0.117686f, -0.353057f},
        {0.360142f, 0.932897f},  {0.353057f, 0.588429f},  {0.353057f, 0.117686f},  {0.353057f, 0.353057f},
        {0.360142f, -0.932897f}, {0.353057f, -0.588429f}, {0.353057f, -0.117686f}, {0.353057f, -0.353057f}};
    const float b[32][2] = {
        {0.000000f, 1.000000f},   {-0.822878f, 0.568218f},  {-0.821137f, 0.152996f},  {-0.932897f, 0.360142f},
        {-1.000000f, 0.000000f},  {-0.822878f, -0.568218f}, {-0.821137f, -0.152996f}, {-0.932897f, -0.360142f},
        {-0.568218f, 0.822878f},  {-0.588429f, 0.588429f},  {-0.588429f, 0.117686f},  {-0.588429f, 0.353057f},
        {-0.568218f, -0.822878f}, {-0.588429f, -0.588429f}, {-0.588429f, -0.117686f}, {-0.588429f, -0.353057f},
        {-0.152996f, 0.821137f},  {-0.117686f, 0.588429f},  {-0.117686f, 0.117686f},  {-0.117686f, 0.353057f},
        {-0.152996f, -0.821137f}, {-0.117686f, -0.588429f}, {-0.117686f, -0.117686f}, {-0.117686f, -0.353057f},
        {-0.360142f, 0.932897f},  {-0.353057f, 0.588429f},  {-0.353057f, 0.117686f},  {-0.353057f, 0.353057f},
        {-0.360142f, -0.932897f}, {-0.353057f, -0.588429f}, {-0.353057f, -0.117686f}, {-0.353057f, -0.353057f}};
    std::vector<std::complex<float>> v(64);
    for (int i = 0; i < 32; ++i) {
      v[i] = {a[i][0], a[i][1]};
      v[i + 32] = {b[i][0], b[i][1]};
    }
    return v;
  }();
  static const std::vector<std::complex<float>> none;
  switch (r) {
    case Rate::R6400: return q16;
    case Rate::R8000: return q32;
    case Rate::R9600:
    case Rate::R12800: return q64;
    default: return none;
  }
}

std::vector<uint8_t> scrambler_frame(int nbits, ScramForm f) {
  std::vector<uint8_t> out(kDataLen);
  unsigned s = 1;
  unsigned mask = (1u << nbits) - 1;
  for (int i = 0; i < kDataLen; ++i) {
    out[i] = uint8_t(s & mask);
    for (int k = 0; k < nbits; ++k) {
      switch (f) {
        case ScramForm::GaloisLeft: {
          unsigned carry = (s >> 8) & 1;
          s = (s << 1) & 0x1FF;
          if (carry) s ^= 0x011;
          break;
        }
        case ScramForm::FiboLeft: {
          unsigned fb = ((s >> 8) ^ (s >> 3)) & 1;
          s = ((s << 1) | fb) & 0x1FF;
          break;
        }
        case ScramForm::FiboRight: {
          unsigned fb = (s ^ (s >> 4)) & 1;
          s = (s >> 1) | (fb << 8);
          break;
        }
      }
    }
  }
  return out;
}

}  // namespace appc
