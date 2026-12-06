// SPDX-License-Identifier: GPL-3.0-or-later
#include "ale_receiver.h"
#include <cstdio>
#include <string_view>

namespace {

void append_word(std::vector<int16_t>& samples, ale::PreambleType type, int interference) {
    ale::ALE2GModem::Modulator mod;
    mod.enqueue_word(ale::WordParser::make_word(type, "ABC"));
    uint8_t symbols[ale::SYMBOLS_PER_WORD];
    mod.pull_symbol_frame(symbols);
    constexpr double radians_per_bin = 2 * 3.14159265358979323846 / ale::SAMPLES_PER_SYMBOL;
    for (uint8_t symbol : symbols) {
        const unsigned bin = ale::SYMBOL_TO_FREQ[symbol] / 125;
        for (unsigned i = 0; i < ale::SAMPLES_PER_SYMBOL; ++i) {
            // Bin 4 is orthogonal to all ALE tones and represents distortion.
            const double x = 10000 * std::sin(bin * radians_per_bin * i)
                             + interference * std::sin(4 * radians_per_bin * i);
            samples.push_back(static_cast<int16_t>(std::lround(x)));
        }
    }
}

bool receive(bool leading_quiet, int first, int last, uint8_t expected, bool sound = false) {
    using ale::PreambleType;
    std::vector<int16_t> samples(leading_quiet ? 1600 : 0);
    append_word(samples, sound ? PreambleType::TWAS : PreambleType::TO, first);
    append_word(samples, sound ? PreambleType::TWAS : PreambleType::TIS, last);
    append_word(samples, sound ? PreambleType::TWAS : PreambleType::DATA, last);
    samples.resize(samples.size() + 1600);

    std::vector<uint8_t> scores;
    gale::AleReceiver rx({0}, 3, [&](const ale::ALEWord& w, uint64_t, double) {
        scores.push_back(w.signal_sinad_score);
    });
    for (size_t i = 0; i < samples.size(); i += 64)
        rx.push(samples.data() + i, std::min<size_t>(64, samples.size() - i));
    rx.finish();
    if (scores == std::vector<uint8_t>{31, 31, expected}) return true;
    for (auto score : scores) std::fprintf(stderr, "score %u\n", score);
    return false;
}

}  // namespace

int main(int argc, char** argv) {
    if (argc != 2) return 2;
    const std::string_view which = argv[1];
    // Whole-frame energy ratio: 1 + 3 * 10000^2 / (5000^2 + 2 * 1000^2).
    if (which == "whole-signal") return receive(true, 5000, 1000, 11) ? 0 : 1;
    if (which == "lower-clamp") return gale::signal_sinad_score(1, 2) == 0 ? 0 : 1;
    if (which == "upper-clamp") return receive(true, 0, 0, 30) ? 0 : 1;
    if (which == "scanning-sound") return receive(true, 5000, 1000, 11, true) ? 0 : 1;
    if (which == "invalid") return receive(false, 5000, 1000, 31) ? 0 : 1;
    return 2;
}
