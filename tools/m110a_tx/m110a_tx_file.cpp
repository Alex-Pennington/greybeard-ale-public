// SPDX-License-Identifier: GPL-3.0-or-later
//
// m110a_tx_file — modulate a binary file as MIL-STD-188-110A serial tone, using
// Alex's pennington_m110a_demod transmitter (api/modem.h), to 48 kHz int16 LE PCM.
// For end-to-end tests of the receive chain: MELPe bits -> 110A audio -> m110a_rx
// -> MELPe decode. Built against the modem repo out of its tree, see build.sh.
//
//   m110a_tx_file MODE IN.bin OUT.pcm      (MODE e.g. 2400S, 600L, 75S)
//   m110a_tx_file --ending                 prints "eom+flush": how each message ends
//
// The message is the preamble, then IN.bin's bytes LSB first, then the 110A message end
// that ModemTX sends (include_eom): the EOM 4B65A5B2, the 144-bit flush, and zeros to the
// end of the interleaver block (at 4800S, to the end of the data segment). The caller
// gives the payload only: an EOM in IN.bin would end the message there.
//
// 75S and 75L (modem d787ae9 or later): ModemTX sends them through m75::encode_symbols,
// the 75 bps Walsh sets with no probes, and include_eom ends them the same way: the EOM,
// the 144-bit flush and zeros to the end of the 10x9 / 20x36 interleaver block. The data
// symbols are the modem's m110a_tx --mode 75S/75L's own. Against an older modem, ModemTX
// refuses 75 bps and this program exits 1 with its message.

#include "api/modem.h"

#include <cstdio>
#include <fstream>
#include <iostream>
#include <iterator>
#include <string>
#include <vector>

// The standard message end came into the modem's master in the same merge as the 48 kHz
// rule (6014ff1): m110a::api::SAMPLE_RATE_RULE. Before it, include_eom sent a symbol
// tail of the modem's own instead of the EOM bits. Unqualified lookup inside m110a::api
// finds the api constant when the headers have it, and this fallback otherwise.
namespace m110a {
inline constexpr const char* SAMPLE_RATE_RULE = nullptr;
namespace api {
inline constexpr bool kStandardMessageEnd = SAMPLE_RATE_RULE != nullptr;
}  // namespace api
}  // namespace m110a
static_assert(m110a::api::kStandardMessageEnd,
              "m110a_tx_file needs pennington_m110a_demod 6014ff1 or later (ModemTX sends the "
              "110A EOM 4B65A5B2 and the 144-bit flush)");

using namespace m110a::api;

// Older external modem trees can still build the data transmitter.
template<typename M>
auto digital_voice_mode(const std::string& name, int) -> decltype(M::M1200_VOICE) {
    if (name == "600V") return M::M600_VOICE;
    if (name == "1200V") return M::M1200_VOICE;
    if (name == "2400V") return M::M2400_VOICE;
    return M::AUTO;
}

template<typename M>
M digital_voice_mode(const std::string&, long) {
    return M::AUTO;
}

int main(int argc, char** argv) {
    if (argc == 2 && std::string(argv[1]) == "--ending") {
        std::printf("eom+flush\n");
        return 0;
    }
    if (argc != 4) {
        std::cerr << "usage: m110a_tx_file MODE IN.bin OUT.pcm | m110a_tx_file --ending\n";
        return 2;
    }
    Mode mode = Mode::AUTO;
    for (int m = 1; m <= static_cast<int>(Mode::M4800_LONG); m++)
        if (mode_name(static_cast<Mode>(m)) == argv[1]) mode = static_cast<Mode>(m);
    if (mode == Mode::AUTO) mode = digital_voice_mode<Mode>(argv[1], 0);
    if (mode == Mode::AUTO) {
        std::cerr << "unknown mode " << argv[1] << "\n";
        return 2;
    }
    std::ifstream in(argv[2], std::ios::binary);
    std::vector<uint8_t> data((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
    TxConfig cfg;
    cfg.mode = mode;
    cfg.sample_rate = 48000;  // the only rate ModemTX takes (INVALID_SAMPLE_RATE otherwise)
    cfg.include_eom = true;   // the one message end: EOM 4B65A5B2 and the 144-bit flush
    ModemTX tx(cfg);
    auto r = tx.encode(data);
    if (!r.ok()) {
        std::cerr << "encode failed: " << r.error().message << "\n";
        return 1;
    }
    const auto& s = r.value();
    std::vector<int16_t> o(s.size());
    for (size_t i = 0; i < s.size(); i++) {
        float v = s[i] * 32767.0f;
        o[i] = static_cast<int16_t>(v > 32767 ? 32767 : v < -32768 ? -32768 : v);
    }
    std::ofstream(argv[3], std::ios::binary).write(reinterpret_cast<const char*>(o.data()), o.size() * 2);
    std::printf("%s: %zu bytes as %s, %zu samples (%.2f s at 48 kHz)\n", argv[3], data.size(), argv[1], o.size(),
                o.size() / 48000.0);
    return 0;
}
