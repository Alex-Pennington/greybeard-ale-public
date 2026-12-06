// Waveform constants for MIL-STD-188-110B Appendix C / STANAG 4539 (ITU-R F.763-5 Annex 6).
#pragma once
#include <array>
#include <complex>
#include <cstdint>
#include <string>
#include <vector>

namespace appc {

constexpr double kSymbolRate = 2400.0;
constexpr double kCarrierHz = 1800.0;
constexpr int kDataLen = 256;      // data symbols per frame
constexpr int kProbeLen = 31;      // mini-probe symbols
constexpr int kFrameLen = kDataLen + kProbeLen;  // 287
constexpr int kSyncLen = 184;      // fixed sync symbols in the initial preamble
constexpr int kModeBlockLen = 103; // known block carrying rate/interleaver (also reinserted)
constexpr int kReinsertLen = 72;   // reinserted preamble after every 72 frames
constexpr int kFramesPerSuper = 72;
constexpr uint32_t kEom = 0x4B65A5B2u;

enum class Rate : int { R3200 = 1, R4800 = 2, R6400 = 3, R8000 = 4, R9600 = 5, R12800 = 6 };
enum class Intlv : int { US = 1, VS = 2, S = 3, M = 4, L = 5, VL = 6 };  // 1,3,9,18,36,72 frames

struct Mode {
  Rate rate = Rate::R3200;
  Intlv intlv = Intlv::L;
};

int rate_bps(Rate r);
int intlv_frames(Intlv i);            // 1,3,9,18,36,72
const char* intlv_name(Intlv i);      // "US","VS","S","M","L","VL"
int bits_per_symbol(Rate r);          // 2,3,4,5,6,6
bool mode_valid(const Mode& m);       // 12800 only with US ("no interleaving")
bool parse_rate(const std::string& s, Rate& r);
bool parse_intlv(const std::string& s, Intlv& i);
std::string mode_name(const Mode& m); // e.g. "3200L"

int info_bits_per_block(const Mode& m);   // Table 14 (12800: 1536 per frame, uncoded)
int intlv_size(const Mode& m);            // Table 15 (12800: 1536 per frame)
int intlv_increment(const Mode& m);       // Table 16 (12800: 1 = none)

// Known symbol sequences as 8-PSK numbers 0..7.
extern const std::array<uint8_t, kSyncLen> kSyncSyms;
extern const std::array<uint8_t, kProbeLen> kProbePlus;
std::array<uint8_t, 3> d_values(const Mode& m);              // D0,D1,D2 (Table 10)
std::vector<uint8_t> mode_block(const Mode& m);              // 103 symbols
// Sign (+1/-1) of mini-probe k (0..72) for the given mode.
int probe_sign(const Mode& m, int k);

// Constellations (8-PSK numbers map onto the unit circle).
std::complex<float> psk8(int n);
// Points for a data constellation indexed by symbol number (size 4, 8, 16, 32 or 64).
// For QPSK/8PSK the index is the bit group and the value is the (unscrambled) 8-PSK number.
const std::vector<std::complex<float>>& qam_points(Rate r);  // 16/32/64-QAM tables
int qpsk_map(int dibit);    // Table 5
int psk8_map(int tribit);   // Table 6

// Data scrambler: x^9 + x^4 + 1, reset to 1 at each data frame. The text we could read does not
// give the register form; FiboRight matches all 256 values of a real frame (T8 3200VL, its
// zero-filled last block), and the receiver's variant 0 uses it. The other two stay as variants.
enum class ScramForm : int { GaloisLeft = 0, FiboLeft = 1, FiboRight = 2 };
// Scrambling values for one data frame (256 entries), each `nbits` wide.
std::vector<uint8_t> scrambler_frame(int nbits, ScramForm f);

}  // namespace appc
