// K=7 rate 1/2 convolutional code, punctured to rate 3/4, tail-biting per interleaver block,
// plus the block interleaver (load at n*increment mod size, fetch linear).
#pragma once
#include <cstdint>
#include <vector>

namespace appc {

// Encode one block of input bits (0/1) tail-biting: the register is preloaded with the last
// six bits... (see fec.cpp for the exact convention). Output is the punctured rate 3/4 stream.
// Options for points the published text leaves open (see docs/SPEC-NOTES.md):
//  alt_puncture: keep T1(k+2) instead of T2(k+2) (the text's worked example) instead of mask 111001.
//  swap_outputs: send T2 before T1.
struct FecOpts {
  bool alt_puncture = false;
  bool swap_outputs = false;
};

std::vector<uint8_t> conv_encode_tb_r34(const std::vector<uint8_t>& in, FecOpts o = {});

// Soft decode. llr > 0 means bit 0 more likely. llr.size() must equal coded length of nbits.
std::vector<uint8_t> conv_decode_tb_r34(const std::vector<float>& llr, int nbits, FecOpts o = {});

// Rate 1/2 helpers (unpunctured), exposed for tests.
std::vector<uint8_t> conv_encode_tb_r12(const std::vector<uint8_t>& in, bool swap = false);
std::vector<uint8_t> viterbi_tb_r12(const std::vector<float>& llr2, int nbits, bool swap = false);

int coded_len_r34(int nbits);

// Interleaver: position of input bit n in the interleaver array.
std::vector<int> interleave_map(int size, int increment);
template <typename T>
std::vector<T> interleave(const std::vector<T>& in, int increment) {
  std::vector<T> out(in.size());
  long long sz = (long long)in.size();
  for (long long n = 0; n < sz; ++n) out[(n * increment) % sz] = in[n];
  return out;
}
template <typename T>
std::vector<T> deinterleave(const std::vector<T>& in, int increment) {
  std::vector<T> out(in.size());
  long long sz = (long long)in.size();
  for (long long n = 0; n < sz; ++n) out[n] = in[(n * increment) % sz];
  return out;
}

}  // namespace appc
