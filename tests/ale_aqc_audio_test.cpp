// SPDX-License-Identifier: GPL-3.0-or-later
#include "ale_aqc.h"
#include "ale3g_encode.h"
#include "ale_link.h"

#include <array>
#include <cstdint>
#include <iostream>
#include <vector>

namespace al = gale::alelink;
namespace aqc = al::aqc;

// The optional phase displacement is accepted only for an AQC word
// after an AQC PART2 anchor, including when Golay corrects the next word.
bool corrected_after_psk(bool alternate) {
    ale::ALE2GModem::WordGridTracker tracker;
    unsigned emitted = 0;
    tracker.set_word_callback([&](const ale::ALEWord& word) {
        if (word.valid) ++emitted;
    });
    constexpr auto symbol = ale::SAMPLES_PER_SYMBOL;
    constexpr auto slot = ale::SYMBOLS_PER_WORD * symbol;
    ale::ALE2GModem::DecodedCandidate anchor{};
    anchor.decoded_ok = true;
    anchor.word.valid = true;
    anchor.word.alternate_format = alternate;
    anchor.word.type = ale::PreambleType::FROM; // AQC PART2 uses the same preamble bits.
    anchor.unanimous_votes = 48;
    anchor.fec.flag = ale::Golay::DECODE_OK;
    tracker.process_candidate(anchor, slot);
    tracker.process_candidate({}, slot + symbol);

    auto corrected = anchor;
    corrected.word.type = ale::PreambleType::TIS;
    corrected.word.fec_errors = 1;
    corrected.fec.flag = ale::Golay::DECODE_CORRECTED;
    tracker.process_candidate(corrected, 2 * slot + 7 * symbol);
    tracker.process_candidate({}, 2 * slot + 10 * symbol);
    return emitted == 2;
}

al::Frame receive_aqc(const std::vector<std::uint32_t>& words) {
    double phase = 0;
    auto audio = al::modulate(words, 8000, 8000, phase);
    audio.resize(audio.size() + 1600);
    std::vector<al::RxWord> received;
    al::Rx rx({0.0}, 3, [&](const al::RxWord& word) { received.push_back(word); }, true);
    for (std::size_t i = 0; i < audio.size(); i += 80) {
        const auto count = std::min<std::size_t>(80, audio.size() - i);
        rx.push(audio.data() + i, count, (i + count) / 8.0);
    }
    return al::parse_aqc_frame(received);
}

al::Frame receive_channel_definition(bool corrupt_crc) {
    auto words = *aqc::make_channel_definition("TARGET", "SOURCE", {1, 2, false, true});
    if (corrupt_crc) words.back() ^= 1u;
    return receive_aqc(words);
}

int main() {
    const auto target = *aqc::make_address(aqc::Type::to, "TARGET", 1, 0);
    const auto source = *aqc::make_address(aqc::Type::tis, "SOURCE", 15, 0);
    const std::vector<std::uint32_t> expected{target[0], target[1], source[0], source[1]};
    double phase = 0;
    auto audio = al::modulate(expected, 8000, 8000, phase);
    // A.5.8.1.6.1–2: 8 ms guard, 64 BW2 PSK symbols and the trailing
    // guard, occupying seven FSK symbol periods after PART2.
    const auto psk = ale3g::modulate(ale3g::bw2_pn(0, 64), 8000);
    std::vector<std::int16_t> insertion(7 * ale::SAMPLES_PER_SYMBOL);
    const auto start = 64 - ale3g::modulate_lead(8000);
    for (std::size_t i = 0; i < psk.size(); ++i)
        insertion[start + i] = static_cast<std::int16_t>(std::lround(6000 * psk[i]));
    const auto after_part2 = 2 * ale::SYMBOLS_PER_WORD * ale::SAMPLES_PER_SYMBOL;
    audio.insert(audio.begin() + after_part2, insertion.begin(), insertion.end());
    audio.resize(audio.size() + 8000);
    const std::uint32_t ordinary_to = (2u << 21) | (65u << 14) | (66u << 7) | 67u;
    auto baseline_audio = al::modulate({ordinary_to}, 8000, 8000, phase);
    audio.insert(audio.end(), baseline_audio.begin(), baseline_audio.end());
    audio.resize(audio.size() + 1600);
    std::vector<std::uint32_t> received;
    unsigned baseline_words = 0, baseline_in_optional = 0;
    al::Rx baseline({0.0}, 3, [&](const al::RxWord& w) { if (w.valid) ++baseline_words; });
    al::Rx optional({0.0}, 3, [&](const al::RxWord& w) {
        if (!w.valid) return;
        if (w.aqc) received.push_back((static_cast<unsigned>(w.type) << 21) | w.payload);
        else ++baseline_in_optional;
    }, true);
    for (std::size_t i = 0; i < audio.size(); i += 80) {
        const auto count = std::min<std::size_t>(80, audio.size() - i);
        baseline.push(audio.data() + i, count, (i + count) / 8.0);
        optional.push(audio.data() + i, count, (i + count) / 8.0);
    }
    const auto frame = aqc::read_unit_frame(received);
    if (baseline_words != 1 || baseline_in_optional != 1 || received != expected || !frame || frame->kind != aqc::UnitKind::call) {
        std::cerr << "baseline accepted " << baseline_words << " words; AQC recovered "
                  << received.size() << " of " << expected.size() << '\n';
        return 1;
    }
    if (!corrected_after_psk(true) || corrected_after_psk(false)) {
        std::cerr << "corrected-word acceptance after a PSK insertion did not distinguish AQC from baseline\n";
        return 1;
    }
    const auto channel = receive_channel_definition(false);
    const auto damaged = receive_channel_definition(true);
    if (channel.from != "SOURCE" || channel.to != std::vector<std::string>{"TARGET"} ||
        channel.valid_words != 8 || !channel.aqc_channel ||
        channel.aqc_channel->receive_units != 1 || channel.aqc_channel->transmit_units != 2 ||
        channel.aqc_channel->receive_lsb || !channel.aqc_channel->transmit_lsb ||
        damaged.aqc_channel || damaged.aqc_kind != aqc::UnitKind::channel_definition ||
        damaged.from != "SOURCE" || damaged.to != std::vector<std::string>{"TARGET"}) {
        std::cerr << "directed channel definition or restricted corrupt-frame metadata missing\n";
        return 1;
    }
    // Appendix A Table A-XLIV and A.5.8.2.7.4: single-peer replies
    // start directly with INLINK and keep the link established.
    for (unsigned code : {2u, 3u}) {
        const auto reply = *aqc::make_address(aqc::Type::inlink, "TARGET", 0, 8 | code);
        if (aqc::make_inlink_reply("TARGET", code == 2) != reply) return 1;
        const auto decoded = receive_aqc({reply[0], reply[1]});
        const auto expected_kind = code == 2 ? aqc::UnitKind::inlink_ack : aqc::UnitKind::inlink_nak;
        if (decoded.valid_words != 2 || decoded.from != "TARGET" || !decoded.to.empty() ||
            decoded.aqc_kind != expected_kind) {
            std::cerr << "in-link acknowledgment reply did not decode\n";
            return 1;
        }
    }
    return 0;
}
