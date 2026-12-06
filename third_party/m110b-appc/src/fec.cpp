#include "fec.h"

#include <algorithm>
#include <cmath>
#include <limits>

namespace appc {

// Generator polynomials (as in MIL-STD-188-110A/B section 5.3.2.3), octal 133 (T1, output first)
// and 171 (T2), read with the most significant bit on the current input bit.
// Register bit k holds the input bit from k steps ago (bit 0 = current input), so the taps are:
//   T1: delays 0,2,3,5,6 (0x6D)    T2: delays 0,1,2,3,6 (0x4F)
// Measured on real air: the two T8 recordings (3200L and 3200VL) re-encode with no mismatch under
// these taps and puncture mask 111001, and with 1.6-2% mismatch under every other order and mask.
// The earlier reading put x^k on delay k (0x5B / 0x79), the same code mirrored in time, which never
// decodes a real transmission.
static constexpr unsigned kT1 = 0x6D;
static constexpr unsigned kT2 = 0x4F;

static inline int parity(unsigned v) { return __builtin_parity(v); }

// Puncture mask over (T1(k),T2(k),T1(k+1),T2(k+1),T1(k+2),T2(k+2)): 1 1 1 0 0 1.
static constexpr int kPunctA[6] = {1, 1, 1, 0, 0, 1};
static constexpr int kPunctB[6] = {1, 1, 1, 0, 1, 0};
static const int* punct(bool alt) { return alt ? kPunctB : kPunctA; }

int coded_len_r34(int nbits) {
  int full = (nbits / 3) * 4;
  int rem = nbits % 3;  // blocks are always multiples of 3 in this waveform
  int extra = 0;
  for (int i = 0; i < rem * 2; ++i) extra += kPunctA[i];
  return full + extra;
}

// Tail-biting: the register is preloaded with the first six input bits; output starts when the
// seventh bit is shifted in, and the six saved bits are shifted in again after the last bit.
// So output pair j corresponds to input bit (j + 6) mod N.
std::vector<uint8_t> conv_encode_tb_r12(const std::vector<uint8_t>& in, bool swap) {
  int n = int(in.size());
  std::vector<uint8_t> out(2 * n);
  unsigned s = 0;  // bit k-1 = input k steps ago
  // preload: after shifting in bits 0..5, bit0 of s = in[5], ..., bit5 = in[0]
  for (int i = 0; i < 6; ++i) s = ((s << 1) | (in[i % n] & 1)) & 0x3F;
  for (int j = 0; j < n; ++j) {
    unsigned b = in[(j + 6) % n] & 1;
    unsigned r = b | (s << 1);
    out[2 * j + (swap ? 1 : 0)] = uint8_t(parity(r & kT1));
    out[2 * j + (swap ? 0 : 1)] = uint8_t(parity(r & kT2));
    s = r & 0x3F;
  }
  return out;
}

std::vector<uint8_t> conv_encode_tb_r34(const std::vector<uint8_t>& in, FecOpts o) {
  auto r12 = conv_encode_tb_r12(in, o.swap_outputs);
  const int* kPunct = punct(o.alt_puncture);
  std::vector<uint8_t> out;
  out.reserve(coded_len_r34(int(in.size())));
  for (size_t i = 0; i < r12.size(); ++i)
    if (kPunct[i % 6]) out.push_back(r12[i]);
  return out;
}

std::vector<uint8_t> viterbi_tb_r12(const std::vector<float>& llr2, int n, bool swap) {
  // Circular Viterbi: decode an extended sequence (wrap W steps on each side) from flat metrics.
  const int W = std::min(n, 144);
  const int total = n + 2 * W;
  std::vector<uint64_t> dec(total);
  float pm[64], nm[64];
  for (int i = 0; i < 64; ++i) pm[i] = 0;
  // branch outputs per (state', oldbit)
  static int out1[128], out2[128];
  static bool init = false;
  if (!init) {
    for (unsigned r = 0; r < 128; ++r) {
      out1[r] = parity(r & kT1);
      out2[r] = parity(r & kT2);
    }
    init = true;
  }
  for (int t = 0; t < total; ++t) {
    int j = ((t - W) % n + n) % n;
    float l1 = llr2[2 * j + (swap ? 1 : 0)], l2 = llr2[2 * j + (swap ? 0 : 1)];
    uint64_t d = 0;
    float best = -std::numeric_limits<float>::infinity();
    for (unsigned sp = 0; sp < 64; ++sp) {
      // register r = b | (s<<1) with s' = r & 0x3F, so r = sp | (oldbit<<6)
      unsigned r0 = sp, r1 = sp | 64;
      unsigned s0 = sp >> 1, s1 = (sp >> 1) | 32;
      float m0 = pm[s0] + (out1[r0] ? -l1 : l1) + (out2[r0] ? -l2 : l2);
      float m1 = pm[s1] + (out1[r1] ? -l1 : l1) + (out2[r1] ? -l2 : l2);
      if (m1 > m0) {
        nm[sp] = m1;
        d |= (1ULL << sp);
      } else {
        nm[sp] = m0;
      }
      best = std::max(best, nm[sp]);
    }
    for (int i = 0; i < 64; ++i) pm[i] = nm[i] - best;
    dec[t] = d;
  }
  unsigned s = 0;
  for (unsigned i = 1; i < 64; ++i)
    if (pm[i] > pm[s]) s = i;
  std::vector<uint8_t> u(n);
  for (int t = total - 1; t >= 0; --t) {
    unsigned b = s & 1;
    if (t >= W && t < W + n) u[t - W] = uint8_t(b);
    unsigned old = (dec[t] >> s) & 1ULL;
    s = (s >> 1) | (old << 5);
  }
  // u[j] is input bit (j+6) mod n
  std::vector<uint8_t> out(n);
  for (int j = 0; j < n; ++j) out[(j + 6) % n] = u[j];
  return out;
}

std::vector<uint8_t> conv_decode_tb_r34(const std::vector<float>& llr, int nbits, FecOpts o) {
  const int* kPunct = punct(o.alt_puncture);
  std::vector<float> l2(2 * nbits, 0.f);
  size_t k = 0;
  for (int i = 0; i < 2 * nbits; ++i)
    if (kPunct[i % 6]) l2[i] = (k < llr.size()) ? llr[k++] : 0.f;
  return viterbi_tb_r12(l2, nbits, o.swap_outputs);
}

std::vector<int> interleave_map(int size, int inc) {
  std::vector<int> m(size);
  for (long long n = 0; n < size; ++n) m[n] = int((n * inc) % size);
  return m;
}

}  // namespace appc
