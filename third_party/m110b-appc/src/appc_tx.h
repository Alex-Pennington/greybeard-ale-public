// Test-signal generator for the 110B Appendix C waveform. It only produces sample buffers / WAV
// files for loopback and channel-simulator tests; nothing here keys a radio.
#pragma once
#include <cstdint>
#include <vector>

#include "dsp.h"
#include "fec.h"
#include "tables.h"

namespace appc {

constexpr double kTxRate = 9600.0;  // 4 samples per symbol

struct TxConfig {
  Mode mode;
  int agc_blocks = 0;          // optional 184-symbol AGC blocks ahead of the preamble (0..7)
  bool send_eom = true;
  bool msb_first = false;      // byte -> bit order of the serial stream (default LSB first)
  ScramForm scram = ScramForm::FiboRight;  // variant 0 (confirmed on real air)
  FecOpts fec;
  double level = 0.35;         // passband peak-ish level (RMS of 8-PSK parts ~ level/sqrt(2))
  double lead_silence_s = 0.25;
  double tail_silence_s = 0.25;
};

// Bytes -> bit stream (0/1) using the configured bit order.
std::vector<uint8_t> bytes_to_bits(const std::vector<uint8_t>& bytes, bool msb_first);
std::vector<uint8_t> bits_to_bytes(const std::vector<uint8_t>& bits, bool msb_first);

// Symbol stream (complex, unit-scale constellation points) for a burst.
std::vector<cf> tx_symbols(const TxConfig& cfg, const std::vector<uint8_t>& payload);
// Complex baseband at 9600 Hz (RRC shaped, no carrier), with leading/trailing silence.
std::vector<cf> tx_baseband(const TxConfig& cfg, const std::vector<uint8_t>& payload);
// Real passband at 9600 Hz on the 1800 Hz carrier.
std::vector<float> tx_passband(const TxConfig& cfg, const std::vector<uint8_t>& payload);
std::vector<float> upconvert(const std::vector<cf>& bb, double level);

// Shared mapping helpers (used by the receiver too).
// Map one group of `bps` bits (as a number, first bit = MSB) to its transmitted point for the given
// rate and scrambler value.
cf map_symbol(Rate r, int value, int scr);

}  // namespace appc
