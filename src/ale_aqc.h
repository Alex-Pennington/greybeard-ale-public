// SPDX-License-Identifier: GPL-3.0-or-later
// MIL-STD-188-141B Appendix A, A.5.8.1.1–A.5.8.1.3.
// Individual address words only. Frame order, Data Exchange semantics and timing
// belong to the AQC protocol controller.
#pragma once

#include <algorithm>
#include <array>
#include <cstdint>
#include <optional>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

namespace gale::alelink::aqc {

enum class Type : unsigned { inlink = 1, to = 2, twas = 3, part2 = 4, tis = 5 };

constexpr std::string_view address_ordinals = "*0123456789?@ABCDEFGHIJKLMNOPQRSTUVWXYZ_";
constexpr unsigned radix = 40;

inline std::optional<unsigned> pack_triplet(std::string_view text) {
    if (text.size() != 3) return std::nullopt;
    unsigned result = 0;
    for (char character : text) {
        const auto ordinal = address_ordinals.find(character);
        if (ordinal == std::string_view::npos) return std::nullopt;
        result = result * radix + static_cast<unsigned>(ordinal);
    }
    return result;
}

inline bool starts_address(Type type) {
    return type == Type::to || type == Type::tis || type == Type::twas || type == Type::inlink;
}

inline bool address_character(char c) {
    return (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '?';
}

inline bool address_word(std::uint32_t word) {
    const auto type = static_cast<Type>(word >> 21);
    if (!starts_address(type) && type != Type::part2) return false;
    const auto packed = (word >> 4) & 0xffffu;
    if (((word >> 20) & 1u) != packed >> 15 || packed >= radix * radix * radix)
        return false;
    for (auto divisor : {radix * radix, radix, 1u}) {
        const auto c = address_ordinals[packed / divisor % radix];
        if (!address_character(c) && c != '@') return false;
    }
    return true;
}

inline std::optional<std::array<std::uint32_t, 2>> make_address(
    Type type, std::string_view text, unsigned first_data, unsigned second_data) {
    if (!starts_address(type) || text.empty() || text.size() > 6 || first_data > 15 || second_data > 15)
        return std::nullopt;
    for (char c : text) {
        if (!address_character(c)) return std::nullopt;
    }
    std::string padded(text);
    padded.resize(6, '@');
    auto word = [](Type preamble, std::string_view triplet, unsigned data) {
        const auto address = *pack_triplet(triplet); // validated address characters or stuffing
        return (static_cast<std::uint32_t>(preamble) << 21) |
               ((address & 0x8000u) << 5) | (address << 4) | data;
    };
    const std::string_view view(padded);
    return std::array<std::uint32_t, 2>{word(type, view.substr(0, 3), first_data),
                                        word(Type::part2, view.substr(3), second_data)};
}

struct Address {
    Type type;
    std::string address;
    unsigned first_data;
    unsigned second_data;
};

inline std::optional<Address> read_address(std::uint32_t first, std::uint32_t second) {
    if (first > 0xffffffu || second > 0xffffffu) return std::nullopt;
    const auto type = static_cast<Type>(first >> 21);
    if (!starts_address(type) || second >> 21 != static_cast<unsigned>(Type::part2)) return std::nullopt;
    std::string text;
    for (auto word : {first, second}) {
        const auto packed = (word >> 4) & 0xffffu;
        if (!address_word(word)) return std::nullopt;
        text += address_ordinals[packed / (radix * radix)];
        text += address_ordinals[packed / radix % radix];
        text += address_ordinals[packed % radix];
    }
    while (!text.empty() && text.back() == '@') text.pop_back();
    if (text.empty()) return std::nullopt;
    for (char c : text) {
        if (!address_character(c)) return std::nullopt;
    }
    return Address{type, std::move(text), first & 15u, second & 15u};
}

enum class UnitKind { call, response, conclusion, departure, channel_definition, inlink_ack, inlink_nak };

struct UnitFrame {
    UnitKind kind;
    std::optional<Address> destination;
    Address source;
};

// Appendix A A.5.8.2.1–2 and Fig. A-53. Only frames of one-to-one
// setup, without an alternate inlink-event third leg, are parsed here.
// The state machine must still validate the peer and exchange phase.
inline std::optional<UnitFrame> read_unit_frame(const std::vector<std::uint32_t>& words) {
    if (words.size() < 2) return std::nullopt;
    auto source = read_address(words[words.size() - 2], words.back());
    // A.5.8.1.5.8–9, Table A-XLIV and Figure A-58: directed
    // termination has an address section, no command and no ACK request.
    if (source && source->type == Type::inlink && words.size() == 4 &&
        source->first_data == 0 && source->second_data == 4) {
        auto target = read_address(words[0], words[1]);
        if (target && target->type == Type::to && target->first_data == 0 && target->second_data == 15)
            return UnitFrame{UnitKind::departure, std::move(target), std::move(*source)};
    }
    if (source && source->type == Type::inlink && words.size() == 2 && source->first_data == 0) {
        if (source->second_data == 10)
            return UnitFrame{UnitKind::inlink_ack, std::nullopt, std::move(*source)};
        if (source->second_data == 11)
            return UnitFrame{UnitKind::inlink_nak, std::nullopt, std::move(*source)};
    }
    if (!source || (source->type != Type::tis && source->type != Type::twas)) return std::nullopt;
    if (words.size() == 2) return UnitFrame{UnitKind::conclusion, std::nullopt, std::move(*source)};

    const auto leading = words.size() - 2;
    const auto start = leading % 2;
    if (leading - start < 2) return std::nullopt;
    auto destination = read_address(words[start], words[start + 1]);
    if (!destination || destination->type != Type::to) return std::nullopt;
    if (destination->first_data == 0) {
        if (leading != 2) return std::nullopt;
        return UnitFrame{UnitKind::response, std::move(destination), std::move(*source)};
    }

    // DE(2) is inclusive and saturates at fifteen. A receiver can have
    // joined the scan on PART2, which must agree with the repeated TO.
    if (start != 0 && words.front() != words[start + 1]) return std::nullopt;
    if (source->type != Type::tis || source->first_data != 15) return std::nullopt;
    for (auto i = start; i < leading; i += 2) {
        const auto next = read_address(words[i], words[i + 1]);
        const auto remaining = std::min<std::size_t>((leading - i) / 2, 15);
        if (!next || next->type != Type::to || next->address != destination->address ||
            next->first_data != remaining || next->second_data != destination->second_data)
            return std::nullopt;
    }
    return UnitFrame{UnitKind::call, std::move(destination), std::move(*source)};
}

// Table A-XXXIX. Station policy chooses which of these resources it can
// offer. This check only excludes encodings reserved by the standard.
inline bool valid_resource(unsigned resource) {
    return resource <= 15 && resource != 3 && resource != 6 && resource != 7 &&
           resource != 13 && resource != 14;
}

constexpr unsigned undeclared_resource = 15;

inline bool supports_resource(std::uint16_t supported, unsigned resource) {
    return valid_resource(resource) && (supported & (1u << resource));
}

inline std::optional<unsigned> select_resource(unsigned requested, std::uint16_t supported) {
    // Table A-XXXIX, with the listed alternatives in preference order.
    constexpr unsigned none = 16;
    constexpr std::array<std::array<unsigned, 4>, 16> alternate{{
        {15, none, none, none}, {0, none, none, none}, {1, 0, none, none}, {none, none, none, none},
        {2, 1, 0, none}, {4, 2, 1, 0}, {none, none, none, none}, {none, none, none, none},
        {15, none, none, none}, {0, 15, none, none}, {0, 15, none, none}, {9, 8, 0, none},
        {9, none, none, none}, {none, none, none, none}, {none, none, none, none}, {none, none, none, none},
    }};
    if (!valid_resource(requested)) return std::nullopt;
    if (supports_resource(supported, requested)) return requested;
    for (auto candidate : alternate[requested])
        if (supports_resource(supported, candidate)) return candidate;
    return std::nullopt;
}

inline std::optional<std::vector<std::uint32_t>> make_unit_call(
    std::string_view peer, std::string_view self, unsigned scan_pairs, unsigned resource, unsigned noise) {
    // A.5.8.2.1 permits rounding up to a complete address pair. A
    // maximum 50 s scan needs at most 64 pairs of two 392 ms words.
    if (scan_pairs > 64 || !valid_resource(resource)) return std::nullopt;
    const auto to = make_address(Type::to, peer, 1, resource);
    const auto from = make_address(Type::tis, self, 15, noise);
    if (!to || !from) return std::nullopt;
    std::vector<std::uint32_t> words;
    words.reserve(2 * (scan_pairs + 2));
    for (auto remaining = scan_pairs + 1; remaining != 0; --remaining) {
        words.push_back(((*to)[0] & ~15u) | std::min(remaining, 15u));
        words.push_back((*to)[1]);
    }
    words.insert(words.end(), from->begin(), from->end());
    return words;
}

inline std::optional<std::vector<std::uint32_t>> make_unit_response(
    std::string_view peer, std::string_view self, unsigned resource, unsigned variation, unsigned quality,
    Type conclusion = Type::tis) {
    if (!valid_resource(resource) || (conclusion != Type::tis && conclusion != Type::twas)) return std::nullopt;
    const auto to = make_address(Type::to, peer, 0, resource);
    const auto from = make_address(conclusion, self, variation, quality);
    if (!to || !from) return std::nullopt;
    return std::vector<std::uint32_t>{(*to)[0], (*to)[1], (*from)[0], (*from)[1]};
}

inline std::optional<std::vector<std::uint32_t>> make_unit_ack(
    std::string_view self, unsigned variation, unsigned quality) {
    const auto from = make_address(Type::tis, self, variation, quality);
    if (!from) return std::nullopt;
    return std::vector<std::uint32_t>{(*from)[0], (*from)[1]};
}

inline std::optional<std::vector<std::uint32_t>> make_unit_departure(
    std::string_view peer, std::string_view self) {
    const auto to = make_address(Type::to, peer, 0, 15);
    const auto source = make_address(Type::inlink, self, 0, 4);
    if (!to || !source) return std::nullopt;
    return std::vector<std::uint32_t>{(*to)[0], (*to)[1], (*source)[0], (*source)[1]};
}

// Appendix A A.5.8.3.2.2, Figure A-61: temporary channel (index zero).
// These are wire units, leaving service and channel checks to the controller.
struct MeetMe {
    std::uint32_t receive_units;
    std::uint32_t transmit_units;
    bool receive_lsb;
    bool transmit_lsb;
};

constexpr std::uint32_t meetme_command = 0xc10000;
constexpr std::uint32_t frequency_mask = 0x1fffff;
constexpr std::uint32_t repeat_preamble = 0xe00000;
constexpr std::uint32_t crc_command = 0xde0000;

inline std::uint32_t meetme_crc_word(const std::array<std::uint32_t, 4>& words) {
    // A.5.8.2.7.2 and A.5.6.1: check the full command words in W1–W24 order.
    std::uint16_t crc = 0xffff;
    for (std::size_t i = 0; i < 3; ++i) {
        for (int bit = 23; bit >= 0; --bit) {
            const bool feedback = ((crc >> 15) ^ (words[i] >> bit)) & 1u;
            crc = static_cast<std::uint16_t>(crc << 1);
            if (feedback) crc ^= 0x1021;
        }
    }
    return crc_command | (crc ^ 0xffffu);
}

inline std::optional<std::array<std::uint32_t, 4>> make_meetme(
    std::uint32_t receive, std::uint32_t transmit, bool receive_lsb, bool transmit_lsb) {
    if (receive > frequency_mask || transmit > frequency_mask) return std::nullopt;
    std::array<std::uint32_t, 4> words{
        meetme_command | (std::uint32_t(receive_lsb) << 6) | (std::uint32_t(transmit_lsb) << 4),
        receive, repeat_preamble | transmit, 0,
    };
    words[3] = meetme_crc_word(words);
    return words;
}

inline std::optional<MeetMe> read_meetme(const std::array<std::uint32_t, 4>& words) {
    constexpr std::uint32_t supported_mode_bits = 0x50;
    if ((words[0] & ~supported_mode_bits) != meetme_command ||
        words[1] > frequency_mask || (words[2] & ~frequency_mask) != repeat_preamble ||
        words[3] != meetme_crc_word(words)) return std::nullopt;
    return MeetMe{words[1], words[2] & frequency_mask, bool(words[0] & 0x40), bool(words[0] & 0x10)};
}

// A.5.8.2.7.4 and Figure A-58: a single directed command with ACK
// requested, and a bare INLINK response from its recipient.
inline std::optional<std::vector<std::uint32_t>> make_channel_definition(
    std::string_view peer, std::string_view self, const MeetMe& channel) {
    const auto target = make_address(Type::to, peer, 1, 15);
    const auto source = make_address(Type::inlink, self, 9, 14);
    const auto command = make_meetme(channel.receive_units, channel.transmit_units,
                                     channel.receive_lsb, channel.transmit_lsb);
    if (!target || !source || !command) return std::nullopt;
    std::vector<std::uint32_t> words{(*target)[0], (*target)[1], (*source)[0], (*source)[1]};
    words.insert(words.end(), command->begin(), command->end());
    return words;
}

inline std::optional<std::array<std::uint32_t, 2>> make_inlink_reply(std::string_view self, bool accepted) {
    return make_address(Type::inlink, self, 0, accepted ? 10 : 11);
}

inline bool receive_word(std::uint32_t word) {
    const unsigned preamble = word >> 21;
    return address_word(word) || preamble == 0 || preamble == 7 ||
           (word & ~0x50u) == meetme_command || (word & 0xff0000u) == crc_command;
}

} // namespace gale::alelink::aqc
