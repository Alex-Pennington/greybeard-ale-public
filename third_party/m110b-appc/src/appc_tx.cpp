#include "appc_tx.h"

#include <cmath>

namespace appc {

std::vector<uint8_t> bytes_to_bits(const std::vector<uint8_t>& bytes, bool msb_first) {
  std::vector<uint8_t> b;
  b.reserve(bytes.size() * 8);
  for (uint8_t v : bytes)
    for (int i = 0; i < 8; ++i) b.push_back(uint8_t(msb_first ? (v >> (7 - i)) & 1 : (v >> i) & 1));
  return b;
}

std::vector<uint8_t> bits_to_bytes(const std::vector<uint8_t>& bits, bool msb_first) {
  std::vector<uint8_t> out(bits.size() / 8, 0);
  for (size_t i = 0; i < out.size() * 8; ++i)
    if (bits[i]) out[i / 8] |= uint8_t(msb_first ? 0x80 >> (i % 8) : 1 << (i % 8));
  return out;
}

cf map_symbol(Rate r, int value, int scr) {
  switch (r) {
    case Rate::R3200: return psk8(qpsk_map(value) + scr);
    case Rate::R4800: return psk8(psk8_map(value) + scr);
    default: return qam_points(r)[size_t(value ^ scr)];
  }
}

std::vector<cf> tx_symbols(const TxConfig& cfg, const std::vector<uint8_t>& payload) {
  const Mode& m = cfg.mode;
  std::vector<cf> out;
  // AGC blocks: complex conjugate of the first 184 sync symbols.
  for (int b = 0; b < cfg.agc_blocks; ++b)
    for (int i = 0; i < kSyncLen; ++i) out.push_back(std::conj(psk8(kSyncSyms[i])));
  for (int i = 0; i < kSyncLen; ++i) out.push_back(psk8(kSyncSyms[i]));
  const auto mb = mode_block(m);
  for (uint8_t s : mb) out.push_back(psk8(s));

  // Data bits with EOM and zero fill to a whole number of interleaver blocks.
  auto bits = bytes_to_bits(payload, cfg.msb_first);
  if (cfg.send_eom)
    for (int i = 31; i >= 0; --i) bits.push_back(uint8_t((kEom >> i) & 1));
  const int ib = info_bits_per_block(m);
  int nblocks = int((bits.size() + ib - 1) / ib);
  if (nblocks == 0) nblocks = 1;
  bits.resize(size_t(nblocks) * ib, 0);

  const bool coded = m.rate != Rate::R12800;
  const int bps = bits_per_symbol(m.rate);
  const int fpb = intlv_frames(m.intlv);
  const int scr_bits = (m.rate == Rate::R3200 || m.rate == Rate::R4800) ? 3 : bps;
  const auto scr = scrambler_frame(scr_bits, cfg.scram);
  int frame_in_super = 0;  // 1..72
  for (int blk = 0; blk < nblocks; ++blk) {
    std::vector<uint8_t> in(bits.begin() + size_t(blk) * ib, bits.begin() + size_t(blk + 1) * ib);
    std::vector<uint8_t> chan;
    if (coded) {
      auto c = conv_encode_tb_r34(in, cfg.fec);
      chan = interleave(c, intlv_increment(m));
    } else {
      chan = in;
    }
    for (int f = 0; f < fpb; ++f) {
      ++frame_in_super;
      for (int s = 0; s < kDataLen; ++s) {
        int v = 0;
        size_t base = (size_t(f) * kDataLen + s) * bps;
        for (int k = 0; k < bps; ++k) v = (v << 1) | chan[base + k];
        out.push_back(map_symbol(m.rate, v, scr[s]));
      }
      if (frame_in_super == kFramesPerSuper) {
        // mini-probe 72 + reinserted preamble = the 103-symbol mode block
        bool last = (blk == nblocks - 1) && (f == fpb - 1);
        int n = last ? kProbeLen : kModeBlockLen;
        for (int i = 0; i < n; ++i) out.push_back(psk8(mb[i]));
        frame_in_super = 0;
      } else {
        int sg = probe_sign(m, frame_in_super);
        for (int i = 0; i < kProbeLen; ++i) out.push_back(psk8(kProbePlus[i] + (sg < 0 ? 4 : 0)));
      }
    }
  }
  return out;
}

std::vector<cf> tx_baseband(const TxConfig& cfg, const std::vector<uint8_t>& payload) {
  auto sym = tx_symbols(cfg, payload);
  const int sps = 4;
  auto h = rrc_taps(sps, 0.35, 8);
  int lead = int(cfg.lead_silence_s * kTxRate), tail = int(cfg.tail_silence_s * kTxRate);
  std::vector<cf> up(size_t(lead) + sym.size() * sps + h.size() + tail, cf(0));
  for (size_t i = 0; i < sym.size(); ++i) up[lead + i * sps] = sym[i] * float(sps);
  auto bb = fir_same(up, h);
  // fir_same centres the filter, so symbol i peaks at lead + i*sps.
  float g = 1.f / std::sqrt(float(sps));
  for (auto& v : bb) v *= g;
  return bb;
}

std::vector<float> upconvert(const std::vector<cf>& bb, double level) {
  std::vector<float> y(bb.size());
  const double w = 2 * kPi * kCarrierHz / kTxRate;
  for (size_t n = 0; n < bb.size(); ++n) {
    double ph = w * double(n);
    y[n] = float(level * (bb[n].real() * std::cos(ph) - bb[n].imag() * std::sin(ph)));
  }
  return y;
}

std::vector<float> tx_passband(const TxConfig& cfg, const std::vector<uint8_t>& payload) {
  return upconvert(tx_baseband(cfg, payload), cfg.level);
}

}  // namespace appc
