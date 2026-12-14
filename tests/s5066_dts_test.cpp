// SPDX-License-Identifier: GPL-3.0-or-later
// STANAG 5066 D_PDU, C_PDU and S_PDU codec (src/s5066_dts.h) against byte vectors, and the
// CAS-1 link layer with the ARQ engine under it (src/s5066_cas.h, src/s5066_arq.h) driven in
// virtual time over a lossy half-duplex channel: link set-up, tear-down, a restart at either
// end, crossed requests, fades.
//   cmake --build build --target s5066_dts_test && build/s5066_dts_test
//
// Byte vectors are the M0LTE/s5066-conformance corpus cases named beside each one
// (sources/external/M0LTE__s5066-conformance/corpus/t1/), which encode the layouts of
// Edition 4 Figures C-2, C-9, C-11, C-17, C-24 and the worked CRC examples of C.4.2.8 and
// C.4.2.11. The same layouts are in Wireshark's packet-s5066dts.c (WS), which tests/
// test_s5066_arq.py checks the node's own frames against.
#include "s5066_arq.h"
#include "s5066_cas.h"
#include "s5066_dts.h"

#include <algorithm>
#include <cstdio>
#include <functional>
#include <map>
#include <memory>
#include <optional>
#include <set>
#include <random>
#include <string>
#include <vector>

static int fails = 0;
static int checks = 0;
#define CHECK(what, cond)                                                   \
    do {                                                                    \
        ++checks;                                                           \
        if (!(cond)) {                                                      \
            std::printf("FAIL %s (%s:%d)\n", what, __FILE__, __LINE__);     \
            ++fails;                                                        \
        }                                                                   \
    } while (0)

namespace d = gale::s5066::dts;
namespace a = gale::s5066::arq;
namespace c = gale::s5066::cas;
using Bytes = std::vector<uint8_t>;

static Bytes hex(const std::string& s) {
    Bytes b;
    for (size_t i = 0; i + 1 < s.size(); i += 2) b.push_back(uint8_t(std::stoi(s.substr(i, 2), nullptr, 16)));
    return b;
}
static std::string tohex(const Bytes& b) {
    std::string s;
    char t[3];
    for (auto x : b) {
        std::snprintf(t, sizeof t, "%02x", x);
        s += t;
    }
    return s;
}

// Encode d and compare with the vector, then decode the vector and compare with d.
static void both(const char* name, const d::Dpdu& want, const std::string& vec) {
    const Bytes v = hex(vec);
    const Bytes got = d::encode(want);
    if (got != v) std::printf("  %s: encoded %s\n  %*s  wanted  %s\n", name, tohex(got).c_str(), int(std::string(name).size()), "", vec.c_str());
    CHECK(name, got == v);
    d::Status st;
    std::string err;
    auto back = d::decode(v, &st, &err);
    CHECK(name, back && st == d::Status::OK);
    if (!back) {
        std::printf("  %s: decode failed: %s\n", name, err.c_str());
        return;
    }
    CHECK(name, d::encode(*back) == v);
    CHECK(name, back->type == want.type && back->dst == want.dst && back->src == want.src &&
                    back->eow == want.eow && back->eot == want.eot && back->fsn == want.fsn &&
                    back->rx_lwe == want.rx_lwe && back->acks == want.acks &&
                    back->segment == want.segment && back->start == want.start &&
                    back->end == want.end && back->in_order == want.in_order &&
                    back->drop == want.drop && back->tx_uwe == want.tx_uwe &&
                    back->tx_lwe == want.tx_lwe && back->cpdu_id == want.cpdu_id &&
                    back->group == want.group && back->cpdu_size == want.cpdu_size &&
                    back->seg_offset == want.seg_offset && back->rx_window == want.rx_window &&
                    back->full_reset == want.full_reset && back->reset_tx_win_rqst == want.reset_tx_win_rqst &&
                    back->reset_rx_win_cmnd == want.reset_rx_win_cmnd && back->reset_ack == want.reset_ack &&
                    back->new_rx_lwe == want.new_rx_lwe && back->reset_frame_id == want.reset_frame_id &&
                    back->warn_frame_type == want.warn_frame_type && back->warn_reason == want.warn_reason);
}

static d::Dpdu base(uint8_t type) {
    d::Dpdu x;
    x.type = type;
    x.dst = 5;    // 0.0.0.5
    x.src = 100;  // 0.0.0.100
    x.addr_nibbles = 2;
    return x;
}

static void crcs() {
    // Ed4 C.4.2.8 worked example (MX C-0147): header bytes F0 00 00 47 05 64 02 give 0x1E5F,
    // sent 5F 1E. corpus annex-c-examples.jsonl "crc16-annex-c-example".
    const Bytes h = hex("f0000047056402");
    CHECK("CRC-16 worked example", d::crc16(h.data(), h.size()) == 0x1E5F);
    // Ed4 C.4.2.11 (MX C-0164): the same bytes through the 32-bit CRC give 0xF4178F95, sent
    // 95 8F 17 F4. "crc32-annex-c-example".
    CHECK("CRC-32 worked example", d::crc32(h.data(), h.size()) == 0xF4178F95u);
    // The whole WARNING D_PDU of that example: "dpdu-annex-c-warning-example".
    d::Dpdu w = base(d::WARNING);
    w.warn_frame_type = 0;
    w.warn_reason = 2;
    both("WARNING worked example", w, "90ebf00000470564025f1e");
}

static void addresses() {
    // corpus dpdu-address.jsonl, cases addr-m1-0 to addr-m7-21: m, destination, source, field.
    struct V {
        uint8_t m;
        uint32_t dst, src;
        const char* field;
    } vs[] = {
        {1, 0x3, 0xa, "3a"}, {1, 0x0, 0x0, "00"}, {1, 0xf, 0xf, "ff"},
        {2, 0x5, 0x64, "0564"}, {2, 0xff, 0x0, "ff00"}, {2, 0x0, 0xff, "00ff"},
        {3, 0x1, 0x2, "001002"}, {3, 0xfff, 0xfff, "ffffff"}, {3, 0x102, 0x304, "102304"},
        {4, 0x101, 0x102, "01010102"}, {4, 0xffff, 0xffff, "ffffffff"}, {4, 0x1, 0x0, "00010000"},
        {5, 0xfffff, 0x1, "fffff00001"}, {5, 0x10203, 0x40506, "1020340506"},
        {6, 0x10203, 0x40506, "010203040506"}, {6, 0xffffff, 0xffffff, "ffffffffffff"},
        {6, 0x0, 0x1, "000000000001"}, {7, 0x101, 0x102, "00001010000102"},
        {7, 0xfffffff, 0xfffffff, "ffffffffffffff"}, {7, 0x1020304, 0x5060708, "10203045060708"},
        {7, 0x8000000, 0x7ffffff, "80000007ffffff"}, {7, 0x0, 0x0, "00000000000000"},
    };
    for (const auto& v : vs) {
        Bytes b;
        d::put_addresses(b, v.dst, v.src, v.m);
        CHECK("address field encodes", tohex(b) == v.field);
        uint32_t dd = 0, ss = 0;
        d::get_addresses(hex(v.field).data(), v.m, &dd, &ss);
        CHECK("address field decodes", dd == v.dst && ss == v.src);
    }
    // The fewest nibbles: node addresses 0x101 and 0x102 take 3 (m = 3, "102304"-style).
    d::Dpdu x = base(d::ACK_ONLY);
    x.addr_nibbles = 0;
    x.dst = 0x101;
    x.src = 0x102;
    const Bytes f = d::encode(x);
    CHECK("smallest address size chosen", f.size() > 5 && (f[5] >> 5) == 3);
    // A 29-bit address cannot be sent (28 bits at most: MX C-0118).
    x.dst = 0x10000000;
    CHECK("address over 28 bits refused", d::encode(x).empty());
}

static void data_only() {
    // corpus dpdu-types.jsonl. Figure C-9, WS:538-550.
    d::Dpdu x = base(d::DATA_ONLY);
    both("DATA-ONLY dpdu-t0-minimal", x, "90eb0000004905640000006d1300000000");
    x = base(d::DATA_ONLY);
    x.start = x.end = true;
    x.fsn = 17;
    x.segment = Bytes{'H', 'e', 'l', 'l', 'o'};
    both("DATA-ONLY dpdu-t0-start-end", x, "90eb000000490564c005112c0448656c6c6f3ccf3de6");
    x = base(d::DATA_ONLY);
    x.start = x.end = x.in_order = x.drop = x.tx_uwe = x.tx_lwe = true;
    x.fsn = 255;
    both("DATA-ONLY dpdu-t0-all-flags", x, "90eb000000490564fc00ff530900000000");
    x = base(d::DATA_ONLY);
    x.eot = 40;
    x.fsn = 128;
    for (int i = 1; i <= 32; ++i) x.segment.push_back(uint8_t(i));
    both("DATA-ONLY dpdu-t0-middle-segment", x,
         "90eb000028490564002080a8a10102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f2055c96068");
    x = base(d::DATA_ONLY);
    x.tx_uwe = true;
    x.fsn = 1;
    x.segment = {0xaa};
    both("DATA-ONLY dpdu-t0-uwe-only", x, "90eb000000490564080101e4b3aa6c736bba");
    x = base(d::DATA_ONLY);
    x.tx_lwe = true;
    x.fsn = 2;
    x.segment = {0x55, 0x55};
    both("DATA-ONLY dpdu-t0-lwe-only", x, "90eb00000049056404020221c15555e6ef7402");
    x = base(d::DATA_ONLY);
    x.in_order = true;
    x.fsn = 3;
    x.segment = {0x01};
    both("DATA-ONLY dpdu-t0-order-only", x, "90eb000000490564200103a9e701ce95aace");
    x = base(d::DATA_ONLY);
    x.drop = true;
    x.fsn = 4;
    both("DATA-ONLY dpdu-t0-drop-only", x, "90eb0000004905641000041f0700000000");
    x = base(d::DATA_ONLY);
    x.eow = 4095;
    x.eot = 255;
    x.fsn = 5;
    x.segment = {0x42};
    both("DATA-ONLY dpdu-t0-eow-eot-max", x, "90eb0fffff4905640001052a6c429593ce03");

    // Bad segment CRC: the header is still decoded (MX C-0141). "dpdu-t0-crc-bad-decode".
    d::Status st;
    auto bad = d::decode(hex("90eb000000490564400306106610203000000000"), &st);
    CHECK("DATA-ONLY bad segment CRC decodes its header",
          bad && st == d::Status::BAD_DATA_CRC && bad->end && bad->fsn == 6 &&
              bad->segment == Bytes({0x10, 0x20, 0x30}));
    // Largest segment, 1023 bytes: the size field's 10 bits are full (MX C-0154).
    x = base(d::DATA_ONLY);
    x.segment.assign(1023, 0x5a);
    const Bytes big = d::encode(x);
    CHECK("DATA-ONLY 1023-byte segment", big.size() == 2 + 9 + 2 + 1023 + 4 && (big[8] & 3) == 3 && big[9] == 0xFF);
    x.segment.assign(1024, 0);
    CHECK("DATA-ONLY 1024-byte segment refused", d::encode(x).empty());
}

static void ack_only() {
    // Figure C-11, WS:553-565.
    d::Dpdu x = base(d::ACK_ONLY);
    both("ACK-ONLY dpdu-t1-no-acks", x, "90eb10000047056400b78d");
    x = base(d::ACK_ONLY);
    x.rx_lwe = 33;
    x.acks = {0x0b};
    both("ACK-ONLY dpdu-t1-one-ack-byte", x, "90eb100000480564210b2617");
    x = base(d::ACK_ONLY);
    x.eow = 341;
    x.eot = 3;
    x.rx_lwe = 255;
    for (int i = 0xf0; i <= 0xff; ++i) x.acks.push_back(uint8_t(i));
    both("ACK-ONLY dpdu-t1-max-acks", x, "90eb115503570564fff0f1f2f3f4f5f6f7f8f9fafbfcfdfeff1576");
    x = base(d::ACK_ONLY);
    x.addr_nibbles = 1;
    x.dst = 1;
    x.src = 2;
    x.rx_lwe = 7;
    x.acks = {0xff, 0x00};
    both("ACK-ONLY dpdu-t1-addr-1", x, "90eb100000291207ff00dff3");
    x.acks.assign(17, 0);
    CHECK("ACK-ONLY 17 ack bytes refused", d::encode(x).empty());
}

static void data_ack() {
    // Figure C-17, WS:568-588.
    d::Dpdu x = base(d::DATA_ACK);
    x.start = x.end = true;
    x.fsn = 10;
    x.rx_lwe = 3;
    x.segment = {0xca, 0xfe};
    both("DATA-ACK dpdu-t2-no-acks", x, "90eb2000004a0564c0020a03996fcafed676dbc4");
    x = base(d::DATA_ACK);
    x.eow = 2748;
    x.end = x.in_order = x.tx_uwe = x.tx_lwe = true;
    x.fsn = 255;
    x.rx_lwe = 255;
    for (int i = 1; i <= 16; ++i) x.acks.push_back(uint8_t(i));
    x.segment = {0x00};
    both("DATA-ACK dpdu-t2-max-acks", x, "90eb2abc005a05646c01ffff0102030405060708090a0b0c0d0e0f10d4010000000000");
    x = base(d::DATA_ACK);
    x.drop = true;
    x.acks = {0xf0};
    both("DATA-ACK dpdu-t2-drop", x, "90eb2000004b056410000000f0adcc00000000");
}

static void non_arq() {
    // Figure C-24, WS:692-704.
    d::Dpdu x = base(d::NON_ARQ_DATA);
    both("NON-ARQ-DATA dpdu-t7-minimal", x, "90eb7000004f05640000000000000000004dfe00000000");
    x = base(d::NON_ARQ_DATA);
    x.eot = 6;
    x.cpdu_id = 1;
    x.cpdu_size = 5;
    x.rx_window = 100;
    x.segment = Bytes{'H', 'e', 'l', 'l', 'o'};
    both("NON-ARQ-DATA dpdu-t7-small", x, "90eb7000064f05640005010005000000640e4848656c6c6f3ccf3de6");
    x = base(d::NON_ARQ_DATA);
    x.eow = 4095;
    x.eot = 255;
    x.cpdu_id = 4095;
    x.cpdu_size = 65535;
    x.seg_offset = 65534;
    x.rx_window = 65535;
    x.segment = {1, 2};
    both("NON-ARQ-DATA dpdu-t7-id-max", x, "90eb7fffff4f0564f002fffffffffeffff13fa010242b1bb71");
    x = base(d::NON_ARQ_DATA);
    x.cpdu_id = 2048;
    x.in_order = x.group = true;
    x.cpdu_size = 1;
    x.rx_window = 1;
    x.segment = {0x55};
    both("NON-ARQ-DATA dpdu-t7-dio-and-group", x, "90eb7000004f05648c01000001000000016c3d55b6b9355d");
    x = base(d::NON_ARQ_DATA);
    x.cpdu_id = 3;
    x.cpdu_size = 258;
    x.seg_offset = 772;
    x.rx_window = 1286;
    x.segment = {0x09};
    both("NON-ARQ-DATA dpdu-t7-offset-0102", x, "90eb7000004f0564000103010203040506c84d099bdb90c1");
}

static void reset_win_resync() {
    // corpus dpdu-types.jsonl, type 3. Figure C-19, WS:591-601, MX C-0251.
    d::Dpdu x = base(d::RESET_WIN_RESYNC);
    both("RESET dpdu-t3-none", x, "90eb300000490564000000d3cd");
    x = base(d::RESET_WIN_RESYNC);
    x.full_reset = true;
    x.reset_frame_id = 1;
    both("RESET dpdu-t3-full-reset", x, "90eb3000004905640800019cd4");
    x = base(d::RESET_WIN_RESYNC);
    x.reset_tx_win_rqst = true;
    x.reset_frame_id = 2;
    both("RESET dpdu-t3-tx-win-rqst", x, "90eb3000004905640400022049");
    x = base(d::RESET_WIN_RESYNC);
    x.reset_rx_win_cmnd = true;
    x.new_rx_lwe = 200;
    x.reset_frame_id = 3;
    both("RESET dpdu-t3-rx-win-cmnd", x, "90eb30000049056402c8031ce9");
    x = base(d::RESET_WIN_RESYNC);
    x.reset_ack = true;
    x.reset_frame_id = 255;
    both("RESET dpdu-t3-ack", x, "90eb3000004905640100ff7ba7");
    x = base(d::RESET_WIN_RESYNC);
    x.eow = 2047;
    x.eot = 2;
    x.full_reset = x.reset_tx_win_rqst = x.reset_rx_win_cmnd = x.reset_ack = true;
    x.new_rx_lwe = 255;
    x.reset_frame_id = 128;
    both("RESET dpdu-t3-all", x, "90eb37ff024905640fff801838");
    x = base(d::RESET_WIN_RESYNC);
    x.addr_nibbles = 1;
    x.dst = 3;
    x.src = 4;
    x.reset_rx_win_cmnd = x.reset_ack = true;
    x.new_rx_lwe = 17;
    x.reset_frame_id = 4;
    both("RESET dpdu-t3-ack-and-cmnd", x, "90eb300000293403110444e9");
}

static void expedited_non_arq() {
    // corpus dpdu-types.jsonl, type 8: the type 7 layout with type 8 (MX C-0358, WS:707-718).
    d::Dpdu x = base(d::EXP_NON_ARQ_DATA);
    both("EXP-NON-ARQ dpdu-t8-minimal", x, "90eb8000004f0564000000000000000000217600000000");
    x = base(d::EXP_NON_ARQ_DATA);
    x.eot = 6;
    x.cpdu_id = 1;
    x.cpdu_size = 5;
    x.rx_window = 100;
    x.segment = Bytes{'H', 'e', 'l', 'l', 'o'};
    both("EXP-NON-ARQ dpdu-t8-small", x, "90eb8000064f056400050100050000006462c048656c6c6f3ccf3de6");
    x = base(d::EXP_NON_ARQ_DATA);
    x.eow = 4095;
    x.eot = 255;
    x.cpdu_id = 4095;
    x.cpdu_size = 65535;
    x.seg_offset = 65534;
    x.rx_window = 65535;
    x.segment = {1, 2};
    both("EXP-NON-ARQ dpdu-t8-id-max", x, "90eb8fffff4f0564f002fffffffffeffff7f72010242b1bb71");
    x = base(d::EXP_NON_ARQ_DATA);
    x.cpdu_id = 77;
    x.group = true;
    x.cpdu_size = 3;
    x.rx_window = 20;
    x.segment = {1, 2, 3};
    both("EXP-NON-ARQ dpdu-t8-group", x, "90eb8000004f056404034d00030000001406ed010203d75c09b7");
    x = base(d::EXP_NON_ARQ_DATA);
    x.cpdu_id = 300;
    x.in_order = true;
    x.cpdu_size = 4;
    x.rx_window = 30;
    x.segment = {1, 2, 3, 4};
    both("EXP-NON-ARQ dpdu-t8-deliver-in-order", x, "90eb8000004f056418042c00040000001efe8a01020304fd760320");
    d::Status st;
    auto bad = d::decode(hex("90eb8000004f056400040c00040000000a7aa50102030400000000"), &st);
    CHECK("EXP-NON-ARQ dpdu-t8-crc-bad-decode keeps its header",
          bad && st == d::Status::BAD_DATA_CRC && bad->cpdu_id == 12 && bad->cpdu_size == 4 && bad->rx_window == 10);
}

static void cas_cpdus() {
    // corpus cpdu-codec.jsonl, C_PDU types 1 to 5 (Annex B Figures B-2 to B-6).
    struct V {
        const char* id;
        uint8_t type;
        bool shrt, ed4, link;
        uint8_t reason;
        const char* bytes;
        bool encode;  // "dir": "both"
    } vs[] = {
        {"cpdu-link-request-plain", 1, false, false, false, 0, "10", true},
        {"cpdu-link-request-ed4", 1, false, true, false, 0, "12", true},
        {"cpdu-link-request-ed4-short", 1, true, true, false, 0, "16", true},
        {"cpdu-link-request-link-bit", 1, false, true, true, 0, "13", false},
        {"cpdu-link-request-short-without-ed4", 1, true, false, false, 0, "14", false},
        {"cpdu-link-request-unused-bit3", 1, false, true, false, 0, "1a", false},
        {"cpdu-link-accepted-plain", 2, false, false, false, 0, "20", true},
        {"cpdu-link-accepted-ed4", 2, false, true, false, 0, "22", true},
        {"cpdu-link-accepted-ed4-short", 2, true, true, false, 0, "26", true},
        {"cpdu-link-accepted-unused-bit3", 2, true, true, false, 0, "2e", false},
        {"cpdu-link-accepted-link-bit", 2, false, true, true, 0, "23", false},
        {"cpdu-link-rejected-0-unknown", 3, false, false, false, 0, "30", true},
        {"cpdu-link-rejected-4-too-many-links", 3, false, false, false, 4, "34", true},
        {"cpdu-link-rejected-5-exclusive-links-unsupported", 3, false, false, false, 5, "35", true},
        {"cpdu-link-rejected-15-unspecified", 3, false, false, false, 15, "3f", false},
        {"cpdu-link-break-0-unknown", 4, false, false, false, 0, "40", true},
        {"cpdu-link-break-4-no-more-data", 4, false, false, false, 4, "44", true},
        {"cpdu-link-break-6-operator", 4, false, false, false, 6, "46", true},
        {"cpdu-link-break-15-unspecified", 4, false, false, false, 15, "4f", false},
        {"cpdu-link-break-confirm", 5, false, false, false, 0, "50", true},
        {"cpdu-link-break-confirm-unused-nibble", 5, false, false, false, 0, "5f", false},
    };
    for (const auto& v : vs) {
        d::CasPdu want;
        want.type = v.type;
        want.shrt = v.shrt;
        want.ed4 = v.ed4;
        want.link = v.link;
        want.reason = v.reason;
        if (v.encode) CHECK(v.id, tohex(d::encode_cas(want)) == v.bytes);
        auto got = d::decode_cas(hex(v.bytes));
        CHECK(v.id, got && got->type == v.type && got->shrt == v.shrt && got->ed4 == v.ed4 &&
                        got->link == v.link && got->reason == v.reason);
    }
    // Refused: trailing bytes, empty, and types this Edition 3 node does not handle
    // (cpdu-err-*-trailing, cpdu-err-empty, cpdu-resume, cpdu-err-undefined-type-11).
    for (const char* bad : {"1200", "2200", "3100", "4400", "5000", "", "6109", "70", "a0", "b0", "f0"})
        CHECK(bad, !d::decode_cas(hex(bad)));
}

static void errors() {
    // corpus dpdu-errors.jsonl.
    d::Status st;
    CHECK("dpdu-err-header-crc", !d::decode(hex("90ebf00000470564025f1f"), &st));
    CHECK("dpdu-err-truncated-header", !d::decode(hex("90ebf00000470564025f"), &st));
    CHECK("dpdu-err-bad-sync", !d::decode(hex("90eaf00000470564025f1e"), &st));
}

static void deframer() {
    // Noise, a false sync, a frame with a broken header, a good frame split byte by byte,
    // then a frame with a bad segment CRC.
    d::Dpdu x = base(d::DATA_ONLY);
    x.start = x.end = true;
    x.fsn = 9;
    x.segment = Bytes(40, 0x33);
    const Bytes good = d::encode(x);
    Bytes broken = good;
    broken[4] ^= 0x01;  // EOT bit: header CRC fails
    Bytes baddata = good;
    baddata[20] ^= 0x80;
    Bytes stream = {0x00, 0x90, 0x12, 0x90, 0xEB, 0x00};
    stream.insert(stream.end(), broken.begin(), broken.end());
    const size_t good_at = stream.size();
    stream.insert(stream.end(), good.begin(), good.end());
    stream.insert(stream.end(), baddata.begin(), baddata.end());
    d::Deframer df;
    std::vector<d::Deframer::Frame> got;
    for (size_t i = 0; i < stream.size(); ++i) {
        df.feed(&stream[i], 1);
        while (auto f = df.next()) got.push_back(std::move(*f));
    }
    CHECK("deframer finds two frames", got.size() == 2);
    CHECK("deframer: good frame", got.size() > 0 && got[0].status == d::Status::OK && got[0].d.fsn == 9 &&
                                     got[0].d.segment == x.segment);
    CHECK("deframer: bad segment CRC kept with its header",
          got.size() > 1 && got[1].status == d::Status::BAD_DATA_CRC && got[1].d.fsn == 9);
    CHECK("deframer counted bad headers", df.bad_headers() >= 1);
    (void)good_at;
}

static void spdu_cpdu() {
    // corpus spdu-codec.jsonl and cpdu-codec.jsonl. Annex A Figures A-3, A-4, A-6, A-8;
    // Annex B Figure B-1. The C_PDU is one 0x00 byte then the S_PDU (MX B-0111).
    d::Spdu s;
    s.prio_or_reason = 5;
    s.src_sap = 3;
    s.dst_sap = 7;
    s.updu = hex("deadbeef");
    CHECK("C_PDU spdu-data-no-ttd", tohex(d::encode_cpdu(s)) == "00" "053700deadbeef");
    s.client_confirm = true;
    CHECK("C_PDU spdu-data-no-ttd-confirm", tohex(d::encode_cpdu(s)) == "00" "053780deadbeef");
    s.client_confirm = false;
    s.valid_ttd = true;
    s.ttd_day = 10;
    s.ttd_half_seconds = 4660;
    CHECK("C_PDU spdu-data-ttd", tohex(d::encode_cpdu(s)) == "00" "05374a1234deadbeef");
    auto back = d::decode_cpdu(hex("0005374a1234deadbeef"));
    CHECK("C_PDU spdu-data-ttd decodes", back && back->valid_ttd && back->ttd_day == 10 &&
                                             back->ttd_half_seconds == 4660 && back->updu == hex("deadbeef"));
    d::Spdu m;
    m.prio_or_reason = 15;
    m.src_sap = 15;
    m.client_confirm = m.valid_ttd = true;
    m.ttd_day = 15;
    m.ttd_half_seconds = 43199;
    m.updu = {0};
    CHECK("C_PDU spdu-data-ttd-confirm-max", tohex(d::encode_cpdu(m)) == "00" "0ff0cfa8bf00");
    d::Spdu c;
    c.type = d::SPDU_CONFIRM;
    c.prio_or_reason = 5;
    c.src_sap = 3;
    c.dst_sap = 7;
    c.updu = hex("deadbeef");
    CHECK("C_PDU spdu-confirm-basic", tohex(d::encode_cpdu(c)) == "00" "1537deadbeef");
    d::Spdu f;
    f.type = d::SPDU_FAIL;
    f.prio_or_reason = 1;
    f.src_sap = 3;
    f.dst_sap = 7;
    f.updu = hex("deadbeef");
    CHECK("C_PDU spdu-fail-not-bound", tohex(d::encode_cpdu(f)) == "00" "2137deadbeef");
    auto rf = d::decode_cpdu(hex("002137deadbeef"));
    CHECK("C_PDU spdu-fail-not-bound decodes",
          rf && rf->type == d::SPDU_FAIL && rf->prio_or_reason == 1 && rf->src_sap == 3 && rf->dst_sap == 7);
    // Reserved bits set on receipt are ignored (spdu-data-reserved-bits-set, cpdu-data-unused-nibble-set).
    auto rr = d::decode_cpdu(hex("08" "053730deadbeef"));
    CHECK("C_PDU unused nibble and reserved S_PCI bits ignored",
          rr && !rr->client_confirm && !rr->valid_ttd && rr->updu == hex("deadbeef"));
    CHECK("C_PDU too short refused", !d::decode_cpdu(hex("00")));
    CHECK("C_PDU of another type refused", !d::decode_cpdu(hex("44")));
}

// ---------------------------------------------------------------- the ARQ engine

// Two nodes (CAS-1 over the DTS) on a half-duplex channel in virtual time: a transmission
// takes turnaround + bytes * 8 / rate, reaches the far side after `delay`, and each D_PDU in
// it is lost with probability `loss`, or whole when it overlaps a fade. A node never receives
// while it transmits. restart() replaces a node with a fresh one, as a crash and restart
// would, cutting off its transmission on the air.
struct Sim {
    a::Config acfg[2];
    c::Config ccfg[2];
    std::unique_ptr<c::Cas> n[2];
    a::TimePoint t{};
    struct Tx {
        int from;
        a::TimePoint start, end;
        std::vector<std::pair<a::TimePoint, Bytes>> frames;  // arrival time at the far side
        bool carrier_on_sent = false, carrier_off_sent = false, done_sent = false;
        size_t next = 0;
    };
    std::vector<Tx> air;
    std::mt19937 rng;
    double loss;
    int rate, delay_ms, turn_ms;
    uint64_t lost = 0, frames = 0, faded = 0;
    std::vector<std::pair<a::TimePoint, a::TimePoint>> fades;  // every D_PDU overlapping one is lost
    std::map<int, int> sent_types[2], sent_cas[2];             // D_PDU types, and CAS C_PDU types in type 8
    std::vector<a::Delivered> got[2];
    std::vector<a::Done> done[2];
    d::Deframer df[2];
    std::function<void(int)> on_tx;      // node i starts a transmission
    std::optional<a::TimePoint> extra;   // a test's own next event, so step() stops there

    Sim(a::Config c0, a::Config c1, double loss_, unsigned seed, int rate_ = 600, int delay = 20, int turn = 200,
        c::Config cc0 = {}, c::Config cc1 = {})
        : acfg{c0, c1}, ccfg{cc0, cc1}, rng(seed), loss(loss_), rate(rate_), delay_ms(delay), turn_ms(turn) {
        for (int i = 0; i < 2; ++i) n[i] = std::make_unique<c::Cas>(acfg[i], ccfg[i]);
    }

    void restart(int i) {
        for (auto& x : air) {
            if (x.from != i) continue;
            while (x.frames.size() > x.next && x.frames.back().first > t) x.frames.pop_back();
            x.end = std::min(x.end, t);
            x.done_sent = true;  // the old process is gone
        }
        n[i] = std::make_unique<c::Cas>(acfg[i], ccfg[i]);
        df[i].reset();
    }

    bool in_fade(a::TimePoint from, a::TimePoint to) const {
        for (const auto& [s, e] : fades)
            if (from < e && to > s) return true;
        return false;
    }

    // A Gilbert-Elliott-style fade schedule: good and bad spells with exponential lengths of
    // the given means, starting good, for `span` from now.
    void make_fades(double good_s, double bad_s, unsigned seed, std::chrono::seconds span) {
        std::mt19937 r(seed);
        std::exponential_distribution<double> g(1.0 / good_s), b(1.0 / bad_s);
        auto at = t;
        while (at < t + span) {
            at += std::chrono::duration_cast<a::TimePoint::duration>(std::chrono::duration<double>(g(r)));
            const auto end = at + std::chrono::duration_cast<a::TimePoint::duration>(std::chrono::duration<double>(b(r)));
            fades.push_back({at, end});
            at = end;
        }
    }

    bool busy(int i) const {  // node i transmitting
        for (const auto& x : air)
            if (x.from == i && !x.done_sent) return true;
        return false;
    }

    void step() {
        engines();
        // Next event time: the earliest pending channel event or engine deadline.
        a::TimePoint next = t + std::chrono::hours(1);
        for (const auto& x : air) {
            const auto on = x.start + a::Ms(delay_ms);
            const auto off = x.end + a::Ms(delay_ms);
            if (!x.carrier_on_sent) next = std::min(next, on);
            if (x.next < x.frames.size()) next = std::min(next, x.frames[x.next].first);
            if (!x.carrier_off_sent) next = std::min(next, off);
            if (!x.done_sent) next = std::min(next, x.end);
        }
        for (auto& e : n)
            if (auto dl = e->next_deadline()) next = std::min(next, *dl);
        if (extra) next = std::min(next, *extra);
        t = std::max(t, next);
        for (auto& x : air) {
            const int to = 1 - x.from;
            if (!x.carrier_on_sent && t >= x.start + a::Ms(delay_ms)) {
                x.carrier_on_sent = true;
                n[to]->on_carrier(true, t);
            }
            while (x.next < x.frames.size() && x.frames[x.next].first <= t) {
                const auto arrive = x.frames[x.next].first;
                const Bytes& f = x.frames[x.next++].second;
                ++frames;
                const auto air_time = a::Ms(int64_t(f.size()) * 8 * 1000 / rate);
                if (in_fade(arrive - a::Ms(delay_ms) - air_time, arrive - a::Ms(delay_ms))) {
                    ++faded;
                    ++lost;
                    continue;
                }
                if (std::uniform_real_distribution<double>(0, 1)(rng) < loss || busy(to)) {
                    ++lost;
                    continue;
                }
                df[to].feed(f);
                while (auto fr = df[to].next()) n[to]->on_frame(fr->d, fr->status == d::Status::OK, t);
            }
            if (!x.carrier_off_sent && t >= x.end + a::Ms(delay_ms)) {
                x.carrier_off_sent = true;
                df[to].reset();
                n[to]->on_carrier(false, t);
            }
            if (!x.done_sent && t >= x.end) {
                x.done_sent = true;
                n[x.from]->on_tx_done(t);
            }
        }
        air.erase(std::remove_if(air.begin(), air.end(), [](const Tx& x) { return x.carrier_off_sent && x.done_sent; }),
                  air.end());
        engines();
    }

    void engines() {
        for (int i = 0; i < 2; ++i) {
            n[i]->tick(t);
            for (auto& x : n[i]->take_delivered()) got[i].push_back(std::move(x));
            for (auto& x : n[i]->take_done()) done[i].push_back(x);
            n[i]->take_notes();
            auto fr = n[i]->poll_transmission(t);
            if (fr.empty()) continue;
            if (on_tx) on_tx(i);
            for (const auto& f : fr) {
                d::Status st;
                if (auto dp = d::decode(f, &st)) {
                    ++sent_types[i][dp->type];
                    if (dp->type == d::EXP_NON_ARQ_DATA && !dp->segment.empty()) ++sent_cas[i][dp->segment[0] >> 4];
                }
            }
            Tx x;
            x.from = i;
            x.start = t + a::Ms(turn_ms);
            auto at = x.start;
            for (auto& f : fr) {
                at += a::Ms(int64_t(f.size()) * 8 * 1000 / rate);
                x.frames.push_back({at + a::Ms(delay_ms), std::move(f)});
            }
            x.end = at;
            air.push_back(std::move(x));
        }
    }

    void run_until(const std::function<bool()>& stop, a::TimePoint limit) {
        while (!stop() && t < limit) step();
    }
};

static a::Config cfg(uint32_t addr) {
    a::Config c;
    c.address = addr;
    return c;
}

static void arq_transfer(double loss, unsigned seed) {
    Sim s(cfg(0x101), cfg(0x102), loss, seed);
    Bytes msg(2054);
    for (size_t i = 0; i < msg.size(); ++i) msg[i] = uint8_t(i * 7 + 3);
    const auto t0 = s.t;
    const uint64_t h = s.n[0]->submit(0x102, msg, true, true, t0 + std::chrono::hours(1));
    s.run_until([&] { return !s.done[0].empty(); }, t0 + std::chrono::minutes(30));
    char name[96];
    std::snprintf(name, sizeof name, "ARQ 2054 bytes at %.0f%% loss arrives exact", loss * 100);
    CHECK(name, s.got[1].size() == 1 && s.got[1][0].cpdu == msg && s.got[1][0].src == 0x101 && s.got[1][0].arq);
    std::snprintf(name, sizeof name, "ARQ at %.0f%% loss confirmed", loss * 100);
    CHECK(name, s.done[0].size() == 1 && s.done[0][0].handle == h && s.done[0][0].ok);
    const auto& st = s.n[0]->stats();
    std::printf("  engine, %.0f%% loss: %.1f s, %llu new + %llu retransmitted D_PDUs, %llu transmissions, "
                "%llu of %llu frames lost\n",
                loss * 100, std::chrono::duration<double>(s.t - t0).count(),
                (unsigned long long)st.data_new, (unsigned long long)st.data_retx,
                (unsigned long long)st.transmissions, (unsigned long long)s.lost,
                (unsigned long long)s.frames);
    if (loss == 0) CHECK("no retransmission without loss", st.data_retx == 0);
}

static void arq_slow_modes() {
    for (unsigned rate : {75u, 150u}) {
        auto ca = cfg(0x101), cb = cfg(0x102);
        ca.max_tx_ms = cb.max_tx_ms = 20000;
        Sim s(ca, cb, 0, 1, rate);
        for (auto& node : s.n) node->set_fixed_tx_mode(rate, true, s.t);
        const Bytes msg(600, 42);
        s.n[0]->submit(cb.address, msg, true, true, s.t + std::chrono::hours(1));
        const auto limit = s.t + std::chrono::minutes(10);
        while (s.done[0].empty() && s.t < limit) {
            s.step();
            for (const auto& tx : s.air) {
                size_t bytes = 0;
                for (const auto& f : tx.frames) bytes += f.second.size();
                CHECK("slow ARQ transmission fits max_tx_ms", bytes * 8000 <= rate * ca.max_tx_ms);
                if (rate == 75) {
                    const size_t blocks = (bytes * 8 + 32 + 144 + 359) / 360;
                    CHECK("75L preamble and whole blocks fit the service key", (1 + blocks) * 4800 <= 30000);
                }
            }
        }
        CHECK("slow ARQ confirmed", s.done[0].size() == 1 && s.done[0][0].ok);
        CHECK("slow ARQ complete", s.got[1].size() == 1 && s.got[1][0].cpdu == msg);
    }
}

static void arq_75_ack_wait(bool drop = false) {
    auto ca = cfg(0x101), cb = cfg(0x102);
    ca.max_tx_ms = cb.max_tx_ms = 20000;
    ca.ack_wait_ms = cb.ack_wait_ms = 9000;
    ca.link_timeout_ms = cb.link_timeout_ms = 120000;
    ca.rx_guard_ms = cb.rx_guard_ms = 1500;
    Sim s(ca, cb, 0, 1, 75);
    for (auto& node : s.n) node->set_fixed_tx_mode(75, true, s.t);
    // Reproduce the measured key-end to ACK carrier, including both channel
    // delays and the receiver guard. Only data incurred the long turnaround.
    s.on_tx = [&](int i) {
        s.turn_ms = i == 1 && s.n[0]->stats().data_new ? 9405 - 2 * s.delay_ms - cb.rx_guard_ms : 200;
    };
    const Bytes msg(600, 42);
    const auto limit = s.t + a::Ms(480000);
    s.n[0]->submit(cb.address, msg, true, true, limit);
    if (drop) {
        s.run_until([&] { return s.n[0]->stats().data_new >= 3; }, limit);
        CHECK("75L two ACK bursts before FSN 2", s.n[1]->stats().ack_only == 2 * cb.ack_repeats);
        auto sending_two = [&] {
            if (s.air.empty() || s.air.back().from != 0 || s.air.back().frames.size() != 1) return false;
            d::Status st;
            auto dp = d::decode(s.air.back().frames.front().second, &st);
            return dp && dp->type == d::DATA_ONLY && dp->fsn == 2;
        };
        CHECK("75L FSN 2 alone", sending_two());
        if (!sending_two()) return;
        auto& tx = s.air.back();
        // Whole 75L key, including preamble and interleaver blocks. Lose
        // its only D_PDU after carrier detection, like data3 at the gate.
        const auto blocks = (tx.frames[0].second.size() * 8 + 32 + 144 + 359) / 360;
        const auto end = tx.end = tx.start + a::Ms((1 + blocks) * 4800);
        tx.frames.clear();
        s.run_until([&] { return s.n[0]->stats().data_retx; }, limit);
        const auto quiet = std::chrono::duration_cast<a::Ms>(s.t - end);
        std::printf("  75L FSN 2 lost: %lld ms quiet before resend\n", (long long)quiet.count());
        CHECK("75L no third ACK before retry", s.n[1]->stats().ack_only == 2 * cb.ack_repeats);
        CHECK("75L quiet exceeds typical Twa", quiet > a::Ms(30000) && quiet < a::Ms(ca.link_timeout_ms));
        CHECK("75L timed out once and resent 2", s.n[0]->stats().ack_timeouts == 1 && sending_two());
        s.run_until([&] { return !s.done[0].empty(); }, limit);
    } else {
        s.run_until([&] { return !s.done[0].empty() || s.n[0]->stats().ack_timeouts; }, limit);
        CHECK("75L no premature ACK timeout", s.n[0]->stats().ack_timeouts == 0);
        CHECK("75L no resend", s.n[0]->stats().data_retx == 0);
    }
    CHECK("75L confirmed within the leg", s.t <= limit && s.done[0].size() == 1 && s.done[0][0].ok);
    CHECK("75L delivered once", s.got[1].size() == 1 && s.got[1][0].cpdu == msg);
}

static void arq_in_order_and_window() {
    // 100 C_PDUs of 600 bytes (300 segments of 200) through a window of 16: the window fills
    // and drains, sequence numbers wrap past 255, and in-order delivery holds at 30% loss.
    a::Config c0 = cfg(0x101), c1 = cfg(0x102);
    c0.max_window = c1.max_window = 16;
    Sim s(c0, c1, 0.3, 77);
    std::vector<Bytes> sent;
    for (int k = 0; k < 100; ++k) {
        Bytes m(600, uint8_t(k));
        sent.push_back(m);
        s.n[0]->submit(0x102, m, true, true, s.t + std::chrono::hours(2));
    }
    s.run_until([&] { return s.done[0].size() == 100; }, s.t + std::chrono::hours(6));
    bool ordered = s.got[1].size() == 100;
    for (size_t k = 0; ordered && k < 100; ++k) ordered = s.got[1][k].cpdu == sent[k];
    CHECK("100 C_PDUs through a 16-frame window, in order, at 30% loss", ordered);
    bool all_ok = s.done[0].size() == 100;
    for (auto& x : s.done[0]) all_ok = all_ok && x.ok;
    CHECK("all 100 confirmed", all_ok);
    CHECK("sequence numbers wrapped", s.n[0]->stats().data_new == 300);
    std::printf("  engine, window 16, 30%% loss: 300 D_PDUs, %llu retransmitted, %llu of %llu frames lost\n",
                (unsigned long long)s.n[0]->stats().data_retx, (unsigned long long)s.lost,
                (unsigned long long)s.frames);
}

static void arq_both_ways() {
    // Data both ways at once: acknowledgements ride on DATA-ACK.
    Sim s(cfg(0x101), cfg(0x102), 0.1, 5);
    Bytes m0(900, 0xA0), m1(700, 0xB1);
    s.n[0]->submit(0x102, m0, true, false, s.t + std::chrono::hours(1));
    // B's data arrives while A's data transmission is on the air: at its end B owes an
    // acknowledgement and has data, so it sends DATA-ACK (MX C-0238).
    s.run_until([&] { return s.n[0]->transmitting() && s.n[0]->stats().data_new > 0; }, s.t + std::chrono::minutes(1));
    s.step();
    s.n[1]->submit(0x101, m1, true, false, s.t + std::chrono::hours(1));
    s.run_until([&] { return !s.done[0].empty() && !s.done[1].empty(); }, s.t + std::chrono::minutes(30));
    CHECK("both directions delivered", s.got[1].size() == 1 && s.got[1][0].cpdu == m0 &&
                                           s.got[0].size() == 1 && s.got[0][0].cpdu == m1);
    CHECK("DATA-ACK used", s.n[0]->stats().data_ack + s.n[1]->stats().data_ack > 0);
}

static void arq_ttl_and_dead_peer() {
    // Time to die passes during the transfer: rejected with reason 1, the rest dropped. The
    // link is made first, so the time to die falls in the data, not in the set-up.
    {
        Sim s(cfg(0x101), cfg(0x102), 0.3, 9);
        s.n[0]->submit(0x102, Bytes(20, 0x10), true, false, s.t + std::chrono::hours(1));
        s.run_until([&] { return !s.done[0].empty(); }, s.t + std::chrono::minutes(5));
        s.done[0].clear();
        Bytes m(2054, 0x11);
        s.n[0]->submit(0x102, m, true, false, s.t + std::chrono::seconds(5));
        s.run_until([&] { return !s.done[0].empty(); }, s.t + std::chrono::minutes(5));
        CHECK("TTD passes: rejected, reason 1",
              s.done[0].size() == 1 && !s.done[0][0].ok && s.done[0][0].reason == 1);
        // The windows stay in step: a second C_PDU still gets through.
        Bytes m2(300, 0x22);
        const auto t1 = s.t;
        s.n[0]->submit(0x102, m2, true, false, t1 + std::chrono::hours(1));
        s.run_until([&] { return s.done[0].size() == 2; }, t1 + std::chrono::minutes(30));
        bool got2 = false;
        for (auto& g : s.got[1]) got2 |= g.cpdu == m2;
        CHECK("after a drop, the next C_PDU arrives", got2 && s.done[0].size() == 2 && s.done[0][1].ok);
        CHECK("DROP PDUs were sent", s.n[0]->stats().drop_sent > 0);
    }
    // No answer at all: the link is never made, reason 3.
    {
        a::Config c0 = cfg(0x101);
        c0.ack_wait_ms = 1000;
        c0.link_timeout_ms = 5000;
        Sim s(c0, cfg(0x777), 0, 1);  // node 1 has another address: nobody answers 0x103
        s.n[0]->submit(0x103, Bytes(50, 1), true, false, s.t + std::chrono::hours(1));
        s.run_until([&] { return !s.done[0].empty(); }, s.t + std::chrono::minutes(5));
        CHECK("no answer: rejected, reason 3",
              s.done[0].size() == 1 && !s.done[0][0].ok && s.done[0][0].reason == 3);
        CHECK("no answer: the link failed, no data sent",
              s.n[0]->cas_stats().links_failed == 1 && s.n[0]->state(0x103) == c::State::IDLE &&
                  s.n[0]->stats().data_new == 0 && s.sent_cas[0][d::CAS_LINK_REQUEST] >= 2);
    }
}

static void nonarq_transfer() {
    Sim s(cfg(0x101), cfg(0x102), 0, 3);
    Bytes m(500, 0x44);
    s.n[0]->submit(0x102, m, false, false, s.t + std::chrono::hours(1), 2);
    s.run_until([&] { return !s.got[1].empty() && !s.n[0]->transmitting(); }, s.t + std::chrono::minutes(2));
    for (int k = 0; k < 50; ++k) s.step();
    CHECK("non-ARQ delivered once from two copies", s.got[1].size() == 1 && s.got[1][0].cpdu == m && !s.got[1][0].arq);
    CHECK("non-ARQ needs no link (MX C-0575)", s.n[0]->state(0x102) == c::State::IDLE && s.sent_cas[0].empty());
}

// ---------------------------------------------------------------- the link

static Bytes pattern(size_t n, uint8_t k) {
    Bytes m(n);
    for (size_t i = 0; i < n; ++i) m[i] = uint8_t(i * 13 + k);
    return m;
}

static bool has(const std::vector<a::Delivered>& v, const Bytes& m) {
    for (const auto& x : v)
        if (x.cpdu == m) return true;
    return false;
}

static void link_setup() {
    // Clean channel: REQUEST, ACCEPTED, FULL RESET CMD, FULL RESET ACK, then data.
    {
        Sim s(cfg(0x101), cfg(0x102), 0, 1);
        const Bytes m = pattern(300, 1);
        const auto t0 = s.t;
        s.n[0]->submit(0x102, m, true, false, t0 + std::chrono::hours(1));
        s.run_until([&] { return !s.done[0].empty(); }, t0 + std::chrono::minutes(5));
        CHECK("set-up: delivered and confirmed", s.got[1].size() == 1 && s.got[1][0].cpdu == m &&
                                                    s.done[0].size() == 1 && s.done[0][0].ok);
        CHECK("set-up: one REQUEST, one ACCEPTED",
              s.sent_cas[0][d::CAS_LINK_REQUEST] == 1 && s.sent_cas[1][d::CAS_LINK_ACCEPTED] == 1 &&
                  s.sent_cas[0].size() == 1 && s.sent_cas[1].size() == 1);
        CHECK("set-up: one FULL RESET CMD from the caller, one ACK from the called node",
              s.n[0]->stats().reset_cmds_sent == 1 && s.n[1]->stats().reset_acks_sent == 1 &&
                  s.n[1]->stats().reset_cmds_sent == 0 && s.n[0]->stats().reset_acks_sent == 0);
        CHECK("set-up: both ends made the link, A as caller",
              s.n[0]->state(0x102) == c::State::MADE && s.n[1]->state(0x101) == c::State::MADE &&
                  s.n[0]->cas_stats().links_made == 1 && s.n[1]->cas_stats().links_made == 1);
        CHECK("set-up: no data before the reset, none received during it",
              s.n[1]->stats().rx_during_reset == 0 && s.n[1]->stats().rx_unconnected == 0 && s.n[0]->stats().data_retx == 0);
        std::printf("  link set-up, clean: 300 bytes confirmed in %.1f s\n",
                    std::chrono::duration<double>(s.t - t0).count());
    }
    // 30 % loss: the REQUEST, ACCEPTED and reset are repeated until they get through.
    {
        Sim s(cfg(0x101), cfg(0x102), 0.3, 11);
        const Bytes m = pattern(300, 2);
        const auto t0 = s.t;
        s.n[0]->submit(0x102, m, true, false, t0 + std::chrono::hours(1));
        s.run_until([&] { return !s.done[0].empty(); }, t0 + std::chrono::minutes(10));
        CHECK("set-up at 30% loss: delivered and confirmed",
              s.got[1].size() == 1 && s.got[1][0].cpdu == m && s.done[0].size() == 1 && s.done[0][0].ok);
        std::printf("  link set-up, 30%% loss: 300 bytes confirmed in %.1f s; %d REQUEST, %d ACCEPTED, "
                    "%llu FULL RESET CMD\n",
                    std::chrono::duration<double>(s.t - t0).count(), s.sent_cas[0][d::CAS_LINK_REQUEST],
                    s.sent_cas[1][d::CAS_LINK_ACCEPTED], (unsigned long long)s.n[0]->stats().reset_cmds_sent);
    }
}

static void link_teardown() {
    // The caller breaks a link idle for link_idle_ms; the next C_PDU makes a new link.
    c::Config idle;
    idle.link_idle_ms = 5000;
    Sim s(cfg(0x101), cfg(0x102), 0, 2, 600, 20, 200, idle, idle);
    const Bytes m1 = pattern(200, 3), m2 = pattern(200, 4);
    s.n[0]->submit(0x102, m1, true, false, s.t + std::chrono::hours(1));
    s.run_until([&] { return !s.done[0].empty(); }, s.t + std::chrono::minutes(5));
    const auto t_done = s.t;
    s.run_until([&] { return s.n[0]->state(0x102) == c::State::IDLE && s.n[1]->state(0x101) == c::State::IDLE; },
                s.t + std::chrono::minutes(2));
    const double idle_s = std::chrono::duration<double>(s.t - t_done).count();
    CHECK("tear-down: BREAK reason 4 from the caller, BREAK CONFIRM from the called node",
          s.sent_cas[0][d::CAS_LINK_BREAK] == 1 && s.sent_cas[1][d::CAS_LINK_BREAK_CONFIRM] == 1 &&
              s.sent_cas[1][d::CAS_LINK_BREAK] == 0);
    CHECK("tear-down: both ends broken", s.n[0]->cas_stats().links_broken == 1 && s.n[1]->cas_stats().links_broken == 1 &&
                                             !s.n[0]->dts().connected(0x102) && !s.n[1]->dts().connected(0x101));
    CHECK("tear-down: after link_idle_ms", idle_s >= 5.0 && idle_s < 15.0);
    s.n[0]->submit(0x102, m2, true, false, s.t + std::chrono::hours(1));
    s.run_until([&] { return s.done[0].size() == 2; }, s.t + std::chrono::minutes(5));
    CHECK("tear-down: the next C_PDU makes a new link and arrives",
          s.got[1].size() == 2 && s.got[1][1].cpdu == m2 && s.done[0][1].ok &&
              s.sent_cas[0][d::CAS_LINK_REQUEST] == 2 && s.n[1]->cas_stats().links_made == 2);
    std::printf("  link tear-down: broken %.1f s after the last confirm (link_idle_ms 5000), made again on demand\n",
                idle_s);

    // A lost BREAK CONFIRM: the BREAK is repeated, then the link is declared broken anyway
    // (MX B-0288). Node B gone entirely: nothing answers.
    c::Config brk;
    brk.link_idle_ms = 3000;
    brk.break_tries = 2;
    Sim s2(cfg(0x101), cfg(0x102), 0, 3, 600, 20, 200, brk, brk);
    s2.n[0]->submit(0x102, pattern(50, 5), true, false, s2.t + std::chrono::hours(1));
    s2.run_until([&] { return !s2.done[0].empty(); }, s2.t + std::chrono::minutes(5));
    s2.acfg[1].address = 0x777;  // B comes back as someone else: nobody answers for 0x102
    s2.restart(1);
    s2.run_until([&] { return s2.n[0]->state(0x102) == c::State::IDLE; }, s2.t + std::chrono::minutes(2));
    CHECK("tear-down, no BREAK CONFIRM: BREAK sent break_tries times, then broken",
          s2.sent_cas[0][d::CAS_LINK_BREAK] == 2 && s2.n[0]->cas_stats().links_broken == 1);
}

// The channel under the link goes (the ALE link ended at each end): broken locally, nothing on
// the air, queued data rejected; BREAK reason 1 on request; the next C_PDU makes a new link.
static void link_below() {
    c::Config keep;
    keep.link_idle_ms = 0;  // the ALE link owns the physical link's life: no idle BREAK of the node's own
    {
        Sim s(cfg(0x101), cfg(0x102), 0, 5, 600, 20, 200, keep, keep);
        s.n[0]->submit(0x102, pattern(200, 8), true, false, s.t + std::chrono::hours(1));
        s.run_until([&] { return !s.done[0].empty(); }, s.t + std::chrono::minutes(5));
        for (int k = 0; k < 200; ++k) s.step();
        CHECK("below: made at both ends first", s.n[0]->state(0x102) == c::State::MADE &&
                                                     s.n[1]->state(0x101) == c::State::MADE);
        const auto before0 = s.sent_types[0], before1 = s.sent_types[1];
        const bool a_was = s.n[0]->lower_link_lost(0x102, "test"), b_was = s.n[1]->lower_link_lost(0x101, "test");
        s.run_until([] { return false; }, s.t + std::chrono::minutes(2));
        CHECK("below: both ends broken at once, each counted once",
              a_was && b_was && s.n[0]->state(0x102) == c::State::IDLE && s.n[1]->state(0x101) == c::State::IDLE &&
                  s.n[0]->cas_stats().links_broken == 1 && s.n[1]->cas_stats().links_broken == 1 &&
                  !s.n[0]->dts().connected(0x102) && !s.n[1]->dts().connected(0x101));
        CHECK("below: nothing on the air after it, from either end (no BREAK, no idle BREAK)",
              s.sent_types[0] == before0 && s.sent_types[1] == before1 && s.sent_cas[0][d::CAS_LINK_BREAK] == 0);
        CHECK("below: a second local break is no link ended", !s.n[0]->lower_link_lost(0x102, "again"));
        s.n[0]->submit(0x102, pattern(200, 9), true, false, s.t + std::chrono::hours(1));
        s.run_until([&] { return s.done[0].size() == 2; }, s.t + std::chrono::minutes(5));
        CHECK("below: the next C_PDU makes a new link and arrives",
              s.done[0].size() == 2 && s.done[0][1].ok && s.sent_cas[0][d::CAS_LINK_REQUEST] == 2);
    }
    {
        // Data under way when the channel goes: rejected, reason 3; nothing more keyed.
        Sim s(cfg(0x101), cfg(0x102), 0, 6, 600, 20, 200, keep, keep);
        const uint64_t h = s.n[0]->submit(0x102, pattern(1500, 10), true, false, s.t + std::chrono::hours(1));
        s.run_until([&] { return s.n[0]->stats().data_new >= 2 && !s.n[0]->transmitting(); }, s.t + std::chrono::minutes(5));
        s.n[0]->lower_link_lost(0x102, "test");
        s.n[1]->lower_link_lost(0x101, "test");
        const auto before = s.sent_types[0];
        s.run_until([&] { return !s.done[0].empty(); }, s.t + std::chrono::minutes(1));
        s.run_until([] { return false; }, s.t + std::chrono::minutes(1));
        CHECK("below, data under way: rejected, reason 3",
              s.done[0].size() == 1 && s.done[0][0].handle == h && !s.done[0][0].ok && s.done[0][0].reason == 3);
        CHECK("below, data under way: nothing keyed after", s.sent_types[0] == before);
    }
    {
        // The station ends the ALE link: BREAK reason 1 first, its CONFIRM, both ends idle.
        Sim s(cfg(0x101), cfg(0x102), 0, 7, 600, 20, 200, keep, keep);
        CHECK("break_link: no link made, nothing to break", !s.n[0]->break_link(0x102, 1));
        s.n[0]->submit(0x102, pattern(200, 11), true, false, s.t + std::chrono::hours(1));
        s.run_until([&] { return !s.done[0].empty(); }, s.t + std::chrono::minutes(5));
        for (int k = 0; k < 200; ++k) s.step();
        CHECK("break_link: a link made is broken by request", s.n[0]->break_link(0x102, 1));
        s.run_until([&] { return s.n[0]->state(0x102) == c::State::IDLE && s.n[1]->state(0x101) == c::State::IDLE; },
                    s.t + std::chrono::minutes(1));
        CHECK("break_link: BREAK from the caller, BREAK CONFIRM from the called node, both idle",
              s.sent_cas[0][d::CAS_LINK_BREAK] == 1 && s.sent_cas[1][d::CAS_LINK_BREAK_CONFIRM] == 1 &&
                  s.n[0]->state(0x102) == c::State::IDLE && s.n[1]->state(0x101) == c::State::IDLE);
    }
    std::printf("  below: the ALE link's end breaks the physical link locally at each end, nothing on the air\n");
}

static void restart_receiver() {
    // B restarts while A is sending: A's next data draws a WARNING (reason 1) from the new B;
    // A ends the link, rejects the partly sent C_PDU (reason 3) and, with data still queued,
    // makes a new link at once. The C_PDU sent again arrives whole and only once.
    a::Config ca = cfg(0x101);
    ca.max_tx_ms = 8000;  // several transmissions per C_PDU, so the restart falls between them
    Sim s(ca, cfg(0x102), 0, 4);
    const Bytes m1 = pattern(2054, 6), m2 = pattern(400, 7);
    const auto t0 = s.t;
    const uint64_t h1 = s.n[0]->submit(0x102, m1, true, false, t0 + std::chrono::hours(1));
    s.run_until([&] { return s.n[0]->stats().data_new >= 4 && !s.n[0]->transmitting() && s.n[0]->stats().data_new < 11; },
                t0 + std::chrono::minutes(5));
    CHECK("restart B: mid-transfer", s.got[1].empty() && s.n[0]->stats().data_new < 11);
    s.restart(1);
    const uint64_t h2 = s.n[0]->submit(0x102, m2, true, false, s.t + std::chrono::hours(1));
    s.run_until([&] { return s.done[0].size() >= 1; }, s.t + std::chrono::minutes(5));
    CHECK("restart B: the partly sent C_PDU rejected, reason 3",
          s.done[0].size() == 1 && s.done[0][0].handle == h1 && !s.done[0][0].ok && s.done[0][0].reason == 3);
    CHECK("restart B: the new B sent WARNING reason 1", s.sent_types[1][d::WARNING] >= 1 &&
                                                         s.n[0]->cas_stats().warnings_acted == 1);
    // The client sends it again; the queued C_PDU goes on the new link as well.
    const uint64_t h3 = s.n[0]->submit(0x102, m1, true, false, s.t + std::chrono::hours(1));
    s.run_until([&] { return s.done[0].size() == 3; }, s.t + std::chrono::minutes(10));
    bool ok2 = false, ok3 = false;
    for (auto& x : s.done[0]) {
        ok2 |= x.handle == h2 && x.ok;
        ok3 |= x.handle == h3 && x.ok;
    }
    CHECK("restart B: the queued and the re-sent C_PDU confirmed on a new link",
          ok2 && ok3 && s.n[0]->cas_stats().links_made == 2 && s.n[1]->cas_stats().links_made == 1);
    int n1 = 0;
    for (auto& x : s.got[1]) n1 += x.cpdu == m1;
    CHECK("restart B: the new B has both, each once, whole", s.got[1].size() == 2 && n1 == 1 && has(s.got[1], m2));
    std::printf("  restart of the receiver: link made again; 2054 + 400 bytes confirmed %.1f s after the first request\n",
                std::chrono::duration<double>(s.t - t0).count());
}

static void restart_sender() {
    // A restarts mid-transfer; B still holds A's partial C_PDU and believes the link exists.
    // The new A's REQUEST is ACCEPTED again (MX B-0214) and its FULL RESET CMD flushes B's
    // stale state, so the new C_PDU arrives and the old part is never delivered.
    a::Config ca = cfg(0x101);
    ca.max_tx_ms = 8000;
    Sim s(ca, cfg(0x102), 0, 5);
    const Bytes old = pattern(2054, 8), m = pattern(600, 9);
    const auto t0 = s.t;
    s.n[0]->submit(0x102, old, true, false, t0 + std::chrono::hours(1));
    s.run_until([&] { return s.n[0]->stats().data_new >= 4 && s.n[0]->stats().data_new < 11 && !s.n[0]->transmitting(); },
                t0 + std::chrono::minutes(5));
    s.restart(0);
    s.done[0].clear();
    s.n[0]->submit(0x102, m, true, false, s.t + std::chrono::hours(1));
    s.run_until([&] { return !s.done[0].empty(); }, s.t + std::chrono::minutes(5));
    CHECK("restart A: the new C_PDU confirmed", s.done[0].size() == 1 && s.done[0][0].ok);
    CHECK("restart A: B delivered it alone, never the old part", s.got[1].size() == 1 && s.got[1][0].cpdu == m);
    CHECK("restart A: B reset its ARQ state", s.n[1]->stats().full_resets >= 2);
    std::printf("  restart of the sender: B's stale state reset; 600 bytes confirmed; B sent %d ACCEPTED, "
                "%d WARNING\n",
                s.sent_cas[1][d::CAS_LINK_ACCEPTED], s.sent_types[1][d::WARNING]);
}

static void crossed_requests() {
    // Both nodes call at once (Annex B does not say what to do: conformance row B-0405). The
    // lower address keeps its call; the higher withdraws its own REQUEST and answers ACCEPTED.
    // One link, one caller, one FULL RESET, both C_PDUs delivered and confirmed, nothing
    // rejected. Two timings: both REQUESTs on the air at once (the higher's already sent),
    // and the higher's REQUEST still queued when the lower's arrives (taken back unsent).
    for (int late = 0; late < 2; ++late) {
        Sim s(cfg(0x101), cfg(0x102), 0, 6);
        const Bytes m0 = pattern(500, 10), m1 = pattern(500, 11);
        s.n[0]->submit(0x102, m0, true, false, s.t + std::chrono::hours(1));
        if (late) s.run_until([&] { return s.n[0]->transmitting(); }, s.t + std::chrono::minutes(1));
        s.n[1]->submit(0x101, m1, true, false, s.t + std::chrono::hours(1));
        s.run_until([&] { return !s.done[0].empty() && !s.done[1].empty(); }, s.t + std::chrono::minutes(10));
        const char* how = late ? "crossed REQUESTs, B's still queued" : "crossed REQUESTs, both sent";
        auto ok = [&](int i) { return s.done[i].size() == 1 && s.done[i][0].ok; };
        const auto& ca = s.n[0]->cas_stats();
        const auto& cb = s.n[1]->cas_stats();
        char b[160];
        std::snprintf(b, sizeof b, "%s: both delivered and confirmed, nothing rejected", how);
        CHECK(b, s.got[1].size() == 1 && s.got[1][0].cpdu == m0 && s.got[0].size() == 1 &&
                     s.got[0][0].cpdu == m1 && ok(0) && ok(1));
        std::snprintf(b, sizeof b, "%s: one link each end, A the caller", how);
        CHECK(b, ca.links_made == 1 && cb.links_made == 1 && s.n[0]->state(0x102) == c::State::MADE &&
                     s.n[1]->state(0x101) == c::State::MADE);
        std::snprintf(b, sizeof b, "%s: A kept its call, B withdrew", how);
        CHECK(b, ca.crossed_withdrawn == 0 && cb.crossed_withdrawn == 1 && cb.crossed_kept == 0 &&
                     (late ? true : ca.crossed_kept == 1));
        std::snprintf(b, sizeof b, "%s: one FULL RESET CMD, from A", how);
        CHECK(b, s.n[0]->stats().reset_cmds_sent == 1 && s.n[1]->stats().reset_cmds_sent == 0);
        if (late) {
            std::snprintf(b, sizeof b, "%s: B's REQUEST never went out", how);
            CHECK(b, s.sent_cas[1][d::CAS_LINK_REQUEST] == 0);
        }
        std::printf("  %s: A sent %d REQUEST, %d ACCEPTED; B sent %d REQUEST, %d ACCEPTED; A kept %llu, B withdrew "
                    "%llu; resets A/B %llu/%llu\n",
                    how, s.sent_cas[0][d::CAS_LINK_REQUEST], s.sent_cas[0][d::CAS_LINK_ACCEPTED],
                    s.sent_cas[1][d::CAS_LINK_REQUEST], s.sent_cas[1][d::CAS_LINK_ACCEPTED],
                    (unsigned long long)ca.crossed_kept, (unsigned long long)cb.crossed_withdrawn,
                    (unsigned long long)s.n[0]->stats().reset_cmds_sent,
                    (unsigned long long)s.n[1]->stats().reset_cmds_sent);
    }
}

static void called_has_data() {
    // The called node already has data for the caller when the REQUEST arrives (it asked for
    // the link too, or got data just then). Its data waits for the caller's FULL RESET, which
    // would otherwise reject it at the called end (MX C-0826): both delivered, nothing rejected.
    Sim s(cfg(0x101), cfg(0x102), 0, 7);
    const Bytes m0 = pattern(500, 12), m1 = pattern(300, 13);
    s.n[0]->submit(0x102, m0, true, false, s.t + std::chrono::hours(1));
    s.run_until([&] { return s.n[0]->transmitting(); }, s.t + std::chrono::minutes(1));
    // B's C_PDU, with the link made by A: B does not call, it is the called end.
    s.run_until([&] { return s.n[1]->state(0x101) == c::State::MADE; }, s.t + std::chrono::minutes(1));
    s.n[1]->submit(0x101, m1, true, false, s.t + std::chrono::hours(1));
    s.run_until([&] { return !s.done[0].empty() && !s.done[1].empty(); }, s.t + std::chrono::minutes(10));
    CHECK("called end with data: both delivered and confirmed, nothing rejected",
          s.got[1].size() == 1 && s.got[1][0].cpdu == m0 && s.got[0].size() == 1 && s.got[0][0].cpdu == m1 &&
              s.done[0].size() == 1 && s.done[0][0].ok && s.done[1].size() == 1 && s.done[1][0].ok);
    CHECK("called end with data: one link, one reset", s.n[0]->cas_stats().links_made == 1 &&
                                                            s.n[1]->cas_stats().links_made == 1 &&
                                                            s.n[0]->stats().reset_cmds_sent == 1 &&
                                                            s.n[1]->stats().reset_cmds_sent == 0);
}

static void fades() {
    // Burst loss: Gilbert-Elliott-style fades, good spells of mean 20 s and bad of mean 4 s,
    // in which every D_PDU is lost; 10 % independent loss besides.
    for (unsigned seed : {21u, 22u, 23u}) {
        Sim s(cfg(0x101), cfg(0x102), 0.1, seed);
        s.make_fades(20, 4, seed, std::chrono::minutes(30));
        const Bytes m = pattern(2054, uint8_t(seed));
        const auto t0 = s.t;
        s.n[0]->submit(0x102, m, true, false, t0 + std::chrono::hours(1));
        s.run_until([&] { return !s.done[0].empty(); }, t0 + std::chrono::minutes(30));
        CHECK("fades: 2054 bytes arrive exact", s.got[1].size() == 1 && s.got[1][0].cpdu == m &&
                                                    s.done[0].size() == 1 && s.done[0][0].ok);
        std::printf("  engine, fades 20 s / 4 s + 10%% loss, seed %u: %.1f s, %llu retransmitted, %llu of %llu "
                    "frames lost (%llu in fades)\n",
                    seed, std::chrono::duration<double>(s.t - t0).count(),
                    (unsigned long long)s.n[0]->stats().data_retx, (unsigned long long)s.lost,
                    (unsigned long long)s.frames, (unsigned long long)s.faded);
    }
}

// ---------------------------------------------------------------- channel access per peer

// s5066-node with ALE and a modem (docs/ale-link.md): gated, nothing goes to a peer while its
// gate is closed. A stand-in for the ALE link: asked for when a node holds D_PDUs, made 6 s
// later. It drops mid-transfer (after A's first data transmission, max_tx_ms 8000, so the
// transfer spans several); the first new link fails and both nodes drop what waits
// (discard), the second is made, and the transfer must still complete exact.
static void gated() {
    a::Config c0 = cfg(0x101), c1 = cfg(0x102);
    c0.max_tx_ms = c1.max_tx_ms = 8000;
    Sim s(c0, c1, 0, 4);
    for (auto& e : s.n) e->set_gated(true);
    bool linked = false, broke = false;
    int asked = 0;
    size_t outside = 0, dropped = 0, held_b = 0;
    std::optional<a::TimePoint> link_at;
    std::vector<double> asks;
    s.on_tx = [&](int) {
        if (!linked) ++outside;
    };
    auto set = [&](bool on) {
        linked = on;
        s.n[0]->open(0x102, on);
        s.n[1]->open(0x101, on);
    };
    const Bytes msg = pattern(2054, 5);
    const auto t0 = s.t;
    auto sec = [&] { return std::chrono::duration<double>(s.t - t0).count(); };
    const uint64_t h = s.n[0]->submit(0x102, msg, true, false, t0 + std::chrono::hours(1));
    CHECK("gated: nothing to send before the link", s.n[0]->poll_transmission(s.t).empty() &&
                                                        s.n[0]->held() == std::set<uint32_t>{0x102});
    while (s.done[0].empty() && s.t < t0 + std::chrono::minutes(30)) {
        const bool want = !s.n[0]->held().empty() || !s.n[1]->held().empty();
        if (!linked && !link_at && want) {
            link_at = s.t + std::chrono::seconds(6);
            ++asked;
            asks.push_back(sec());
        }
        if (link_at && s.t >= *link_at && !s.n[0]->transmitting() && !s.n[1]->transmitting()) {
            link_at.reset();
            if (asked == 2) {  // this link fails: each node drops what waits for the other
                dropped += s.n[0]->discard(0x102, s.t) + s.n[1]->discard(0x101, s.t);
            } else {
                set(true);
            }
        }
        if (linked && !broke && s.n[0]->stats().data_new > 0 && !s.n[0]->transmitting()) {
            set(false);  // the link drops mid-transfer
            broke = true;
        }
        if (!linked && s.n[1]->held().count(0x101)) ++held_b;
        s.extra = link_at;
        s.step();
    }
    CHECK("gated: no transmission while the link is down", outside == 0);
    CHECK("gated: B's answer held while the link was down", held_b > 0);
    CHECK("gated: the failed link dropped what waited", dropped > 0 &&
                                                         s.n[0]->stats().discarded + s.n[1]->stats().discarded == dropped);
    CHECK("gated: three links asked for (first, after the drop, after the failure)", asked == 3);
    CHECK("gated: the transfer completes exact after a new link",
          s.got[1].size() == 1 && s.got[1][0].cpdu == msg && s.done[0].size() == 1 && s.done[0][0].handle == h &&
              s.done[0][0].ok);
    std::printf("  gated: links asked at %.1f, %.1f, %.1f s; %zu D_PDUs dropped on the failed link; confirmed at "
                "%.1f s; %llu new + %llu retransmitted D_PDUs\n",
                asks.size() > 0 ? asks[0] : -1, asks.size() > 1 ? asks[1] : -1, asks.size() > 2 ? asks[2] : -1,
                dropped, sec(), (unsigned long long)s.n[0]->stats().data_new,
                (unsigned long long)s.n[0]->stats().data_retx);
}

static void drc_eow() {
    // Annex C Figures C-37 to C-39 and C-41.
    auto req = d::decode_drc_request(0x12a);
    CHECK("DRC advisory: 300 bps, long, independent", req && req->rate == 2 &&
          req->interleaving == 2 && req->other == 2);
    auto resp = d::decode_drc_response(0x222);
    CHECK("DRC response: refuse, cannot change rate", resp && resp->response == 1 && resp->reason == 2);
    CHECK("DRC confirmation", d::encode_drc_response({3, 0}) == 0x260);
    CHECK("DRC request: 2400 bps, short, equal Tx/Rx", d::encode_drc_request({5, 1, 1}) == 0x155);
    CHECK("DRC reserved rate and interleaver",
          !d::decode_drc_request(0x1c4) && !d::decode_drc_request(0x12c));
    CHECK("DRC reserved response and reason",
          !d::decode_drc_response(0x280) && !d::decode_drc_response(0x206));
    CHECK("DRC wrong type", !d::decode_drc_request(0x204) && !d::decode_drc_response(0x100));
    CHECK("DRC invalid encoding fields",
          !d::encode_drc_request({12, 1, 0}) && !d::encode_drc_request({0, 3, 0}) &&
          !d::encode_drc_request({0, 1, 4}) &&
          !d::encode_drc_response({4, 0}) && !d::encode_drc_response({0, 6}));
    const auto caps = d::encode_capability_advertisement(d::CAP_DRC | d::CAP_110A);
    CHECK("DRC and 110A capability bits", caps == 0x4a0 &&
          d::decode_capability_advertisement(caps) == 0xa0 &&
          !d::decode_capability_advertisement(0x200));

    d::Dpdu frame;
    frame.type = d::ACK_ONLY;
    frame.eow = d::encode_drc_request({2, 2, 2}).value();
    const auto wire = d::encode(frame);
    CHECK("DRC advisory occupies the ACK D_PDU EOW field",
          wire.size() > 3 && wire[2] == 0x11 && wire[3] == 0x2a);
    d::Status status;
    const auto decoded = d::decode(wire, &status);
    CHECK("DRC advisory survives D_PDU framing", decoded && decoded->eow == 0x12a &&
          d::decode_drc_request(decoded->eow).has_value());
}

static void management_codec() {
    // Annex C v1.2 §C.3.9 Figure C-17, with one byte of addresses.
    auto frame = [](const std::string& header) {
        auto wire = hex(header);
        const auto crc = d::crc16(wire.data() + 2, wire.size() - 2);
        wire.push_back(uint8_t(crc));
        wire.push_back(uint8_t(crc >> 8));
        return wire;
    };
    const auto request = frame("90eb612400281202ff");
    const auto extended = frame("90eb6124002a120700abcd");
    const auto ack = frame("90eb60000028120100");
    d::Status status;
    for (const auto& wire : {request, extended, ack}) {
        const auto decoded = d::decode(wire, &status);
        CHECK("MANAGEMENT wire round trip", decoded && status == d::Status::OK &&
              d::encode(*decoded) == wire);
    }
    CHECK("MANAGEMENT requires frame ID", !d::decode(frame("90eb600000271201"), &status));
    CHECK("MANAGEMENT requires extension flag", !d::decode(frame("90eb61240029120200ab"), &status));
    CHECK("MANAGEMENT requires extension bytes", !d::decode(frame("90eb61240028120600"), &status));
    CHECK("MANAGEMENT without a valid message must ACK", !d::decode(frame("90eb60000028120000"), &status));
}

static void drc_exchange() {
    namespace r = gale::s5066::drc;
    unsigned high = 0;
    CHECK("weak 600S advises one step down", r::advise(3, 6.99, false, high) == 2);
    CHECK("sync without delivery advises one step down", r::advise(2, {}, true, high) == 1);
    CHECK("no rate below 75", !r::advise(0, {}, true, high));
    for (int n = 0; n < 2; ++n)
        CHECK("up requires three good bursts", !r::advise(3, 14.0, false, high));
    CHECK("a lower score resets the streak", !r::advise(3, 13.99, false, high) && high == 0);
    for (int n = 0; n < 2; ++n)
        CHECK("up requires three consecutive good bursts", !r::advise(3, 14.0, false, high));
    CHECK("up advises exactly one step", r::advise(3, 14.0, false, high) == 4);

    // §C.6.4.3 Figure C-52: a refusal is acknowledged in CANCEL, and
    // both ends retain the old mode through loss of the final DT_ACK.
    r::Exchange requesting, refusing;
    auto transfer = [](r::Exchange& to, const r::Exchange::Message& message, bool enabled) {
        d::Dpdu frame;
        frame.management_frame_id = message.id;
        frame.management_valid = message.eow != 0;
        frame.management_ack = message.ack;
        frame.eow = message.eow;
        to.receive(frame, enabled);
    };
    requesting.accept_advice({2, 1, 2});
    transfer(refusing, *requesting.pending, false);
    CHECK("DRC disabled refuses a management request", refusing.phase == r::Exchange::REFUSE);
    transfer(requesting, *refusing.pending, true);
    CHECK("refusal is acknowledged with cancel", requesting.phase == r::Exchange::CANCEL &&
                                               requesting.pending->ack);
    transfer(refusing, *requesting.pending, false);
    CHECK("slave returns to data after cancel", refusing.phase == r::Exchange::IDLE && refusing.null_data);
    refusing.reply.reset();  // lost ACK
    transfer(refusing, *requesting.pending, false);
    CHECK("duplicate cancel recovers the ACK", refusing.reply && refusing.reply->ack);
    if (refusing.reply) transfer(requesting, *refusing.reply, true);
    CHECK("cancel leaves both rates unchanged", requesting.phase == r::Exchange::IDLE &&
                                               requesting.tx == r::initial && refusing.rx == r::initial);
    requesting.accept_advice({2, 1, 2});
    CHECK("modem capability refusal suppresses further rate changes", !requesting.active());

    r::Exchange extended;
    d::Dpdu extension;
    extension.management_valid = true;
    extension.eow = *d::encode_drc_request({2, 1, 0});
    extension.management_extension = {0xff};
    extended.receive(extension, true);
    CHECK("extended management is acknowledged without interpreting its EOW as DRC",
          extended.phase == r::Exchange::IDLE && extended.reply && extended.reply->ack);

    // Drop each leg of Figure C-50 once. All retries must finish, and the
    // other direction stays at 600S. Drop all requests to exercise link loss.
    for (int drop = 0; drop <= 7; ++drop) {
        a::Config ac, bc;
        ac.address = 1;
        bc.address = 2;
        ac.ack_wait_ms = bc.ack_wait_ms = 120;
        ac.drc_enabled = true;
        bc.drc_enabled = drop != 6;
        a::Dts master(ac), slave(bc);
        a::TimePoint t{};
        master.connection_made(2, true);
        slave.connection_made(1, false);
        auto air = [&](a::Dts& tx, a::Dts& rx, int leg, bool lost = false) {
            const auto frames = tx.poll_transmission(t);
            if (frames.empty()) return false;
            rx.on_carrier(true, t);
            t += a::Ms(20);
            tx.on_tx_done(t);
            std::optional<uint8_t> management_id;
            uint8_t preceding_eot = 255;
            for (const auto& bytes : frames) {
                d::Status st;
                const auto frame = d::decode(bytes, &st);
                CHECK("DRC exchange emits valid D_PDUs", frame && st == d::Status::OK);
                if (!frame) continue;
                if (leg && leg <= 4) CHECK("management has precedence over queued data", frame->type == d::MANAGEMENT);
                if (frame->type == d::MANAGEMENT) {
                    if (management_id) CHECK("packed repetitions reuse the management ID",
                                             frame->management_frame_id == *management_id);
                    CHECK("management EOT counts down to the end of the burst",
                          frame->eot > 0 && frame->eot <= preceding_eot);
                    management_id = frame->management_frame_id;
                    preceding_eot = frame->eot;
                }
                if (!lost) rx.on_frame(*frame, true, t);
            }
            rx.on_carrier(false, t);
            return true;
        };
        CHECK("send reset at 600S", air(master, slave, 0) && master.transmit_mode().first == 600);
        CHECK("send reset acknowledgement at 600S", air(slave, master, 0) && slave.transmit_mode().first == 600);
        CHECK("queue first data", master.submit(2, {1, 2}, true, false, t + a::Ms(5000)));
        CHECK("send data at 600S", air(master, slave, 0) && master.transmit_mode().first == 600);
        slave.burst_quality(1, 600, 6.0, false);
        CHECK("send ACK with advisory when both support DRC", air(slave, master, 0));
        if (drop == 6) {
            CHECK("legacy peer causes no change", !master.would_transmit(t));
            continue;
        }
        CHECK("queue during MANAGEMENT", master.submit(2, {3}, true, false, t + a::Ms(5000)));
        if (drop == 7) {
            master.set_fixed_tx_mode(600, true, t);
            const auto burst = master.poll_transmission(t);
            CHECK("fixed mode uses the selected rate and interleaver",
                  master.transmit_mode() == std::make_pair(600u, true));
            d::Status st;
            const auto frame = burst.empty() ? std::nullopt : d::decode(burst.front(), &st);
            CHECK("fixed mode discards a pending DRC exchange and sends queued data",
                  frame && frame->type == d::DATA_ONLY);
            CHECK("fixed mode does not advertise DRC",
                  frame && d::decode_capability_advertisement(frame->eow) == d::CAP_110A);
            continue;
        }
        if (drop == 5) {
            for (int n = 0; n < 4; ++n) {
                CHECK("management request sent or retried", air(master, slave, 1, true));
                t += a::Ms(150);
                master.tick(t);
            }
            auto events = master.take_events();
            CHECK("DRC timeout reports connection lost after three retries",
                  events.size() == 1 && events[0].kind == a::Event::CONNECTION_LOST);
            continue;
        }
        if (drop == 1) {
            CHECK("lost request", air(master, slave, 1, true));
            t += a::Ms(150);
            master.tick(t);
        }
        CHECK("request at old rate", air(master, slave, 1) && master.transmit_mode().first == 600);
        if (drop == 2) {
            CHECK("lost accept", air(slave, master, 2, true));
            t += a::Ms(150);
            slave.tick(t);
        }
        CHECK("accept at old rate", air(slave, master, 2) && slave.transmit_mode().first == 600);
        if (drop == 3) {
            CHECK("lost DT_ACK after accept", air(master, slave, 3, true));
            t += a::Ms(150);
            slave.tick(t);
            CHECK("slave repeats accept", air(slave, master, 2));
        }
        CHECK("DT_ACK after accept uses old mode", air(master, slave, 3) && master.transmit_mode().first == 600);
        if (drop == 4) {
            CHECK("lost confirm", air(slave, master, 4, true));
            t += a::Ms(150);
            slave.tick(t);
        }
        CHECK("slave confirms without changing independent TX", air(slave, master, 4) && slave.transmit_mode().first == 600);
        CHECK("lost final DT_ACK", air(master, slave, 0, true) && master.transmit_mode().first == 300);
        t += a::Ms(150);
        slave.tick(t);
        CHECK("slave repeats confirm", air(slave, master, 4));
        CHECK("master repeats final DT_ACK", air(master, slave, 0) && master.transmit_mode().first == 300);
        CHECK("slave resumes with required null DATA", air(slave, master, 0));
        CHECK("master sends queued data at new mode", air(master, slave, 0) && master.transmit_mode().first == 300);
        auto got = slave.take_delivered();
        CHECK("only real data reaches CAS", got.size() == 2 && got.back().cpdu == d::Bytes{3});
    }
}

int main() {
    drc_eow();
    management_codec();
    drc_exchange();
    crcs();
    addresses();
    data_only();
    ack_only();
    data_ack();
    non_arq();
    errors();
    deframer();
    spdu_cpdu();
    reset_win_resync();
    expedited_non_arq();
    cas_cpdus();
    arq_transfer(0, 1);
    arq_transfer(0.1, 7);
    arq_transfer(0.3, 3);
    arq_slow_modes();
    arq_75_ack_wait();
    arq_75_ack_wait(true);
    arq_in_order_and_window();
    arq_both_ways();
    arq_ttl_and_dead_peer();
    nonarq_transfer();
    link_setup();
    link_teardown();
    link_below();
    restart_receiver();
    restart_sender();
    crossed_requests();
    called_has_data();
    fades();
    gated();
    std::printf("%d checks, %d failed\n", checks, fails);
    return fails ? 1 : 0;
}
