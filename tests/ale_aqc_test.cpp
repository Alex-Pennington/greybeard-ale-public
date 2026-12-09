// SPDX-License-Identifier: GPL-3.0-or-later
#include "ale_aqc.h"

#include <array>
#include <cstdint>
#include <iostream>
#include <string>
#include <string_view>
#include <vector>

using namespace gale::alelink::aqc;

int main() {
    unsigned failures = 0;
    auto check = [&](bool passed, std::string_view description) {
        if (!passed) {
            std::cerr << description << '\n';
            ++failures;
        }
    };

    // Appendix A Table A-XXXVI and its worked ABC example.
    check(pack_triplet("ABC") == 21375, "ABC packed address");
    check(pack_triplet("000") == 1641, "000 packed address");
    check(pack_triplet("ZZZ") == 62358, "ZZZ packed address");
    check(!pack_triplet("AB") && !pack_triplet("aBc") && !pack_triplet("A!C"), "invalid packed triplet");
    // Table A-XXXVI row by row: "*" 0, "0" to "9" 1 to 10, "?" 11, "@" 12, "A" to "Z" 13 to 38, "_" 39.
    auto ordinal = [](char c) { return pack_triplet(std::string{'*', '*', c}); };
    check(ordinal('*') == 0u && ordinal('?') == 11u && ordinal('@') == 12u && ordinal('_') == 39u,
          "Table A-XXXVI punctuation ordinals");
    for (char c = '0'; c <= '9'; ++c) check(ordinal(c) == unsigned(c - '0' + 1), "Table A-XXXVI digit ordinal");
    for (char c = 'A'; c <= 'Z'; ++c) check(ordinal(c) == unsigned(c - 'A' + 13), "Table A-XXXVI letter ordinal");
    // A.5.8.1.4.4 and A.5.8.1.4.5: the global AllCall (@?@) and AnyCall (@@?) triplets, by the same arithmetic.
    check(pack_triplet("@?@") == 12u * 1600 + 11u * 40 + 12u && pack_triplet("@@?") == 12u * 1600 + 12u * 40 + 11u,
          "AllCall and AnyCall triplets");
    // A.5.8.1.3.2: station addresses use the ASCII-38 set; "*" and "_" are outside it (Table A-XXXVI note).
    check(!make_address(Type::to, "A*", 0, 0) && !make_address(Type::to, "A_", 0, 0), "address outside ASCII-38");

    // Figure A-52. The copied high bit of ZZZ sets the differentiation flag.
    const auto address = make_address(Type::to, "ABCZZZ", 5, 9);
    check(address && *address == std::array<std::uint32_t, 2>{0x4537f5, 0x9f3969},
          "two-word address layout");
    if (address) {
        const auto decoded = read_address((*address)[0], (*address)[1]);
        check(decoded && decoded->type == Type::to && decoded->address == "ABCZZZ" &&
              decoded->first_data == 5 && decoded->second_data == 9, "decode both address words");
        check(!read_address((*address)[0], (*address)[1] ^ 0x100000), "reject a mismatched differentiation bit");
        check(!read_address((*address)[0], (*address)[1] ^ 0x400000), "reject a second word other than PART2");
    }

    const auto short_address = make_address(Type::tis, "A", 0, 0);
    check(short_address && *short_address == std::array<std::uint32_t, 2>{0xa532c0, 0x84cec0},
          "pad each address to six characters with @");
    if (short_address) {
        const auto decoded = read_address((*short_address)[0], (*short_address)[1]);
        check(decoded && decoded->type == Type::tis && decoded->address == "A", "remove only trailing stuffing");
    }

    check(!make_address(Type::to, "A@B", 0, 0) && !make_address(Type::to, "ABCDEFG", 0, 0) &&
          !make_address(Type::to, "ABC", 16, 0), "invalid full address or data");
    // A baseline 2G TO payload with the standard seven-bit ABC characters.
    check(!read_address((2u << 21) | (65u << 14) | (66u << 7) | 67u, 0x84cec0),
          "baseline TO cannot start an AQC address");
    // Figure A-53 and DE(1)/DE(2): a scanning call counts down to
    // the final TO, the response uses zero, and the acknowledgement has no TO.
    const auto early = *make_address(Type::to, "TARGET", 2, 0);
    const auto target = *make_address(Type::to, "TARGET", 1, 0);
    const auto caller = *make_address(Type::tis, "SOURCE", 15, 0);
    auto probe = std::vector<std::uint32_t>{early[0], early[1], target[0], target[1], caller[0], caller[1]};
    const auto call = read_unit_frame(probe);
    check(call && call->kind == UnitKind::call && call->destination->address == "TARGET" &&
          call->source.address == "SOURCE", "unit call with a scanning cycle");
    probe.erase(probe.begin());
    check(read_unit_frame(probe).has_value(), "scanning receiver may join on PART2");
    probe[1] ^= 1u;
    check(!read_unit_frame(probe), "reject a false final countdown");

    const auto response_to = *make_address(Type::to, "SOURCE", 0, 0);
    const auto response_from = *make_address(Type::tis, "TARGET", 15, 15);
    const auto response = read_unit_frame({response_to[0], response_to[1], response_from[0], response_from[1]});
    check(response && response->kind == UnitKind::response && response->source.address == "TARGET",
          "unit response with a single TO");
    const auto conclusion = read_unit_frame({response_from[0], response_from[1]});
    check(conclusion && conclusion->kind == UnitKind::conclusion && !conclusion->destination,
          "unit acknowledgement is a bare conclusion");
    const auto outbound = make_unit_call("TARGET", "SOURCE", 17, 0, 15);
    check(outbound && outbound->size() == 38 &&
          ((*outbound)[0] & 15) == 15 && ((*outbound)[6] & 15) == 15 &&
          ((*outbound)[8] & 15) == 14 && ((*outbound)[34] & 15) == 1,
          "inclusive countdown saturates at fifteen");
    if (outbound) {
        const auto decoded = read_unit_frame(*outbound);
        check(decoded && decoded->kind == UnitKind::call && decoded->source.second_data == 15,
              "call without noise data uses the defined sentinel");
    }
    const auto inbound = make_unit_response("SOURCE", "TARGET", 0, 15, 15);
    check(inbound && read_unit_frame(*inbound) && read_unit_frame(*inbound)->kind == UnitKind::response, "response builder");
    const auto final = make_unit_ack("SOURCE", 15, 15);
    check(final && final->size() == 2 && read_unit_frame(*final) && read_unit_frame(*final)->kind == UnitKind::conclusion,
          "ack builder sends only the conclusion");
    check(!make_unit_call("TARGET", "SOURCE", 0, 3, 15), "reserved resource is refused");
    // Figure A-61 with synthetic wire units. The CRC is over the
    // three complete CMD/DATA/REP words, including their preambles.
    const std::array<std::uint32_t, 4> meetme{0xc10010, 0x000001, 0xe00002, 0xde2d79};
    check(make_meetme(1, 2, false, true) == meetme, "temporary channel encoding");
    const auto channel = read_meetme(meetme);
    check(channel && channel->receive_units == 1 && channel->transmit_units == 2 &&
          !channel->receive_lsb && channel->transmit_lsb, "recover dials and emission modes");
    for (std::size_t index = 0; index < meetme.size(); ++index) {
        auto corrupt = meetme;
        corrupt[index] ^= 1;
        check(!read_meetme(corrupt), "reject a corrupted command");
    }
    check(!make_meetme(1u << 21, 2, false, true), "reject a dial beyond the wire field");
    return failures != 0;
}
