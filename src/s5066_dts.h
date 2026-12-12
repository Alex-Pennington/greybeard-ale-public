// SPDX-License-Identifier: GPL-3.0-or-later
//
// STANAG 5066 Annex C D_PDUs, with the Annex B DATA C_PDU and the Annex A S_PDUs they
// carry. Encode and decode only; no sockets and no clock, so tests/s5066_dts_test.cpp tests
// it alone. src/s5066_arq.h runs the ARQ protocol on top of it.
//
// Sources, under sources/external/ (docs/s5066-node.md has the field table):
//   WS   = wireshark__s5066dts/packet-s5066dts.c (Wireshark's DTS dissector)
//   WSC  = wireshark__s5066dts/crc16.c, crc32.c (the CRCs the dissector checks with)
//   O5   = Rhizomatica__open5066/dts.c (open5066's partial Annex C code)
//   MX   = M0LTE__s5066-conformance/matrix/{A,B,C,S}.tsv rows, which paraphrase Edition 4
//          and cite its section and page (no public text of the standard was found)
//
// D_PDU (WS:845-886, MX C-0080): sync 0x90 0xEB; type:4|EOW 11..8; EOW 7..0; EOT; m:3|h:5;
// m bytes of addresses; the type's own header; a 2-byte header CRC. h counts every header
// byte after the sync, CRC included (MX C-0111, WS:748). Types 0, 2, 4, 7 and 8 then carry
// a segment of up to 1023 bytes and a 4-byte CRC on it (WS:750-756, MX C-0072).

#pragma once

#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <optional>
#include <string>
#include <vector>

namespace gale::s5066::dts {

using Bytes = std::vector<uint8_t>;

constexpr uint8_t SYNC0 = 0x90, SYNC1 = 0xEB;  // WS:740-743, O5:443
constexpr size_t MAX_SEGMENT = 1023;           // 10-bit size: WS:754 (mask 0x03FF), MX C-0154
constexpr uint32_t MAX_UNICAST = 0x0FFFFFFF;   // 28-bit address, 7 nibbles: MX C-0118, C-0121

// D_PDU types: WS:38-47, O5 s5066.h:57-67.
enum Type : uint8_t {
    DATA_ONLY = 0,
    ACK_ONLY = 1,
    DATA_ACK = 2,
    RESET_WIN_RESYNC = 3,
    EXP_DATA_ONLY = 4,
    EXP_ACK_ONLY = 5,
    MANAGEMENT = 6,
    NON_ARQ_DATA = 7,
    EXP_NON_ARQ_DATA = 8,
    WARNING = 15,
};

inline const char* type_name(uint8_t t) {
    switch (t) {
        case DATA_ONLY: return "DATA-ONLY";
        case ACK_ONLY: return "ACK-ONLY";
        case DATA_ACK: return "DATA-ACK";
        case RESET_WIN_RESYNC: return "RESET/WIN-RESYNC";
        case EXP_DATA_ONLY: return "EXPEDITED-DATA-ONLY";
        case EXP_ACK_ONLY: return "EXPEDITED-ACK-ONLY";
        case MANAGEMENT: return "MANAGEMENT";
        case NON_ARQ_DATA: return "NON-ARQ-DATA";
        case EXP_NON_ARQ_DATA: return "EXPEDITED-NON-ARQ-DATA";
        case WARNING: return "WARNING";
        default: return "unknown";
    }
}

// Types that carry a segment and a 32-bit CRC after the header: WS:750-756, WS:877-885.
inline bool has_segment(uint8_t t) {
    return t == DATA_ONLY || t == DATA_ACK || t == EXP_DATA_ONLY || t == NON_ARQ_DATA ||
           t == EXP_NON_ARQ_DATA;
}

// ---------------------------------------------------------------- CRCs
//
// Header CRC: polynomial 0x19949, register starts at zero, no final XOR, computed LSB first
// over every header byte after the sync (MX C-0138 to C-0140). Bit-reversed that is 0x9299:
// O5:28-37 shifts right with 0x9299; WSC crc16.c:208-209 and :389-403 build the same
// reflected table from 0x9949. Sent low byte first (MX C-0142, C-0145; WS:509 reads it with
// tvb_get_letohs). O5:142-145 writes it high byte first; we follow WS and MX.
inline uint16_t crc16(const uint8_t* p, size_t n, uint16_t crc = 0) {
    while (n--) {
        crc ^= *p++;
        for (int i = 0; i < 8; ++i) crc = (crc & 1) ? uint16_t((crc >> 1) ^ 0x9299) : uint16_t(crc >> 1);
    }
    return crc;
}

// Segment CRC: polynomial 0x10AA725CF, register starts at zero, no final XOR, LSB first
// (MX C-0158, C-0160 to C-0162). Bit-reversed: 0xF3A4E550 (O5:50-58, MX C-0162); WSC
// crc32.c:219-220 and :491-499 is the reflected table form. Sent least significant byte
// first (MX C-0163; WS:528 reads it with tvb_get_letohl). O5:142-145 writes it high byte
// first; we follow WS and MX.
inline uint32_t crc32(const uint8_t* p, size_t n, uint32_t crc = 0) {
    while (n--) {
        crc ^= *p++;
        for (int i = 0; i < 8; ++i) crc = (crc & 1) ? (crc >> 1) ^ 0xF3A4E550u : crc >> 1;
    }
    return crc;
}

// ---------------------------------------------------------------- EOW (Annex C v1.2 §C.5)

// §C.5.1, Figure C-38: fields use the wire codes from Tables C-5, C-6 and C-7.
struct DrcRequest {
    uint8_t rate, interleaving, other;
};

inline std::optional<uint16_t> encode_drc_request(DrcRequest request) {
    if (request.rate > 11 || request.interleaving > 2 || request.other > 3) return std::nullopt;
    return 0x100 | (request.rate << 4) | (request.interleaving << 2) | request.other;
}

inline std::optional<DrcRequest> decode_drc_request(uint16_t eow) {
    if ((eow >> 8) != 1) return std::nullopt;
    DrcRequest request{uint8_t((eow >> 4) & 0x0f), uint8_t((eow >> 2) & 3), uint8_t(eow & 3)};
    if (!encode_drc_request(request)) return std::nullopt;
    return request;
}

// §C.5.2, Figure C-39: response and reason use the wire codes from Tables C-7 and C-8.
struct DrcResponse {
    uint8_t response, reason;
};

inline std::optional<uint16_t> encode_drc_response(DrcResponse response) {
    if (response.response > 3 || response.reason > 5) return std::nullopt;
    return 0x200 | (response.response << 5) | response.reason;
}

inline std::optional<DrcResponse> decode_drc_response(uint16_t eow) {
    if ((eow >> 8) != 2) return std::nullopt;
    DrcResponse response{uint8_t((eow >> 5) & 7), uint8_t(eow & 0x1f)};
    if (!encode_drc_response(response)) return std::nullopt;
    return response;
}

// §C.5.4, Figure C-41 and Table C-9: capability flags relevant to 110A DRC.
constexpr uint8_t CAP_DRC = 0x80, CAP_110A = 0x20;

inline uint16_t encode_capability_advertisement(uint8_t capabilities) {
    return 0x400 | capabilities;
}

inline std::optional<uint8_t> decode_capability_advertisement(uint16_t eow) {
    if ((eow >> 8) != 4) return std::nullopt;
    return uint8_t(eow);
}

// ---------------------------------------------------------------- D_PDU

struct Dpdu {
    uint8_t type = DATA_ONLY;
    uint16_t eow = 0;  // §C.5 Figure C-37: type 11..8, contents 7..0. Type 0 is reserved, all bits zero.
    uint8_t eot = 0;   // half seconds left in the transmission (MX C-0104)
    uint32_t dst = 0, src = 0;
    uint8_t addr_nibbles = 0;  // m: each address takes m nibbles. 0 on encode: the fewest that hold both

    // DATA-ONLY, DATA-ACK flags: WS:540-545 with masks WS:1089-1105 and WS:1123-1139.
    bool start = false, end = false, in_order = false, drop = false, tx_uwe = false, tx_lwe = false;
    uint8_t fsn = 0;  // TX frame sequence number: WS:547, WS:581

    // ACK-ONLY, DATA-ACK: RX LWE and the selective-ack bitmap (WS:557-562, WS:572-585).
    uint8_t rx_lwe = 0;
    Bytes acks;

    // NON-ARQ-DATA (WS:692-704, masks WS:1243-1266, MX C-0322).
    uint16_t cpdu_id = 0;  // 12 bits
    bool group = false;
    uint16_t cpdu_size = 0, seg_offset = 0, rx_window = 0;

    // RESET/WIN-RESYNC (WS:591-601, masks WS:1155-1176; MX C-0251): flags in the low nibble
    // of the first byte, then NEW RX LWE and RESET FRAME ID NUMBER.
    bool full_reset = false, reset_tx_win_rqst = false, reset_rx_win_cmnd = false, reset_ack = false;
    uint8_t new_rx_lwe = 0, reset_frame_id = 0;

    // MANAGEMENT (§C.3.9 Figure C-17). A nonempty extension sets the Extended Message flag.
    bool management_valid = false, management_ack = false;
    uint8_t management_frame_id = 0;
    Bytes management_extension;

    // WARNING (WS:722-728, masks WS:1299-1302).
    uint8_t warn_frame_type = 0, warn_reason = 0;

    // The segment (types with has_segment()). On decode, segment_ok is the CRC result; a bad
    // segment CRC still leaves every header field usable (MX C-0141).
    Bytes segment;
    bool segment_ok = true;
};

// Number of nibbles needed to hold v (at least 1).
inline uint8_t nibbles_for(uint32_t v) {
    uint8_t n = 1;
    while (n < 8 && (v >> (4 * n))) ++n;
    return n;
}

// Address field: m bytes = 2m nibbles; the destination takes the first m nibbles, the source
// the next m, each most significant nibble first (WS:461-497, MX C-0114 to C-0117, C-0127).
// So m is both the field's byte count and each address's nibble count. We send the fewest
// nibbles that hold both addresses (MX C-0133; O5:73-96 does the same with its dts_enc_two_addr).
inline void put_addresses(Bytes& b, uint32_t dst, uint32_t src, uint8_t m) {
    const size_t base = b.size();
    b.resize(base + m, 0);
    auto nib = [&](size_t i, uint8_t v) {
        b[base + i / 2] |= uint8_t((i % 2) ? (v & 0x0F) : (v & 0x0F) << 4);
    };
    for (uint8_t i = 0; i < m; ++i) {
        nib(i, uint8_t(dst >> (4 * (m - 1 - i))));
        nib(m + i, uint8_t(src >> (4 * (m - 1 - i))));
    }
}

inline void get_addresses(const uint8_t* p, uint8_t m, uint32_t* dst, uint32_t* src) {
    auto nib = [&](size_t i) -> uint32_t { return (i % 2) ? (p[i / 2] & 0x0F) : (p[i / 2] >> 4); };
    *dst = *src = 0;
    for (uint8_t i = 0; i < m; ++i) {
        *dst = *dst << 4 | nib(i);
        *src = *src << 4 | nib(m + i);
    }
}

// Encode one D_PDU, sync to segment CRC. Empty when a field does not fit (an address over
// 28 bits, a segment over 1023 bytes, or a header over 31 bytes).
inline Bytes encode(const Dpdu& d) {
    uint8_t m = d.addr_nibbles;
    if (!m) m = std::max(nibbles_for(d.dst), nibbles_for(d.src));
    if (m > 7 || d.dst >= (1u << (4 * m)) || d.src >= (1u << (4 * m))) return {};
    const bool seg = has_segment(d.type);
    if (seg && d.segment.size() > MAX_SEGMENT) return {};

    Bytes b{SYNC0, SYNC1, uint8_t(d.type << 4 | ((d.eow >> 8) & 0x0F)), uint8_t(d.eow), d.eot, 0};
    put_addresses(b, d.dst, d.src, m);
    const uint16_t n = uint16_t(d.segment.size());
    auto flags = [&](uint8_t low_bits) {
        return uint8_t((d.start ? 0x80 : 0) | (d.end ? 0x40 : 0) | (d.in_order ? 0x20 : 0) |
                       (d.drop ? 0x10 : 0) | (d.tx_uwe ? 0x08 : 0) | (d.tx_lwe ? 0x04 : 0) |
                       (low_bits & 0x03));
    };
    switch (d.type) {
        case DATA_ONLY:  // WS:538-550, MX C-0170: flags|size 9..8, size 7..0, TX FSN. h = 9
            b.push_back(flags(uint8_t(n >> 8)));
            b.push_back(uint8_t(n));
            b.push_back(d.fsn);
            break;
        case ACK_ONLY:  // WS:553-565, MX C-0194: RX LWE, then 0 to 16 ack bytes. h = 7 + acks
            if (d.acks.size() > 16) return {};
            b.push_back(d.rx_lwe);
            b.insert(b.end(), d.acks.begin(), d.acks.end());
            break;
        case DATA_ACK:  // WS:568-588, MX C-0236: as DATA-ONLY, then RX LWE and acks. h = 10 + acks
            if (d.acks.size() > 16) return {};
            b.push_back(flags(uint8_t(n >> 8)));
            b.push_back(uint8_t(n));
            b.push_back(d.fsn);
            b.push_back(d.rx_lwe);
            b.insert(b.end(), d.acks.begin(), d.acks.end());
            break;
        case RESET_WIN_RESYNC:  // WS:591-601, MX C-0251: flags 0x0F, NEW RX LWE, FRAME ID. h = 9
            b.push_back(uint8_t((d.full_reset ? 0x08 : 0) | (d.reset_tx_win_rqst ? 0x04 : 0) |
                                (d.reset_rx_win_cmnd ? 0x02 : 0) | (d.reset_ack ? 0x01 : 0)));
            b.push_back(d.new_rx_lwe);
            b.push_back(d.reset_frame_id);
            break;
        case MANAGEMENT:  // §C.3.9 Figure C-17: flags, frame ID, optional extension.
            if ((!d.management_valid && !d.management_ack) || d.management_extension.size() > 23)
                return {};
            b.push_back(uint8_t((d.management_extension.empty() ? 0 : 0x04) |
                                (d.management_valid ? 0x02 : 0) | (d.management_ack ? 0x01 : 0)));
            b.push_back(d.management_frame_id);
            b.insert(b.end(), d.management_extension.begin(), d.management_extension.end());
            break;
        case NON_ARQ_DATA:      // WS:692-704, MX C-0322. h = 15
        case EXP_NON_ARQ_DATA:  // the same layout, type 8 (WS:707-718, MX C-0358)
            b.push_back(uint8_t(((d.cpdu_id >> 8) & 0x0F) << 4 | (d.in_order ? 0x08 : 0) |
                                (d.group ? 0x04 : 0) | ((n >> 8) & 0x03)));
            b.push_back(uint8_t(n));
            b.push_back(uint8_t(d.cpdu_id));
            b.push_back(uint8_t(d.cpdu_size >> 8));
            b.push_back(uint8_t(d.cpdu_size));
            b.push_back(uint8_t(d.seg_offset >> 8));
            b.push_back(uint8_t(d.seg_offset));
            b.push_back(uint8_t(d.rx_window >> 8));
            b.push_back(uint8_t(d.rx_window));
            break;
        case WARNING:  // WS:722-728: received frame type 0xF0, reason 0x0F. h = 7
            b.push_back(uint8_t(d.warn_frame_type << 4 | (d.warn_reason & 0x0F)));
            break;
        default:
            return {};  // not sent by this node
    }
    const size_t h = b.size() - 2 - m + 2;  // after the sync, minus addresses, plus the CRC
    if (h > 31) return {};
    b[5] = uint8_t(m << 5 | h);
    const uint16_t hc = crc16(b.data() + 2, b.size() - 2);
    b.push_back(uint8_t(hc));
    b.push_back(uint8_t(hc >> 8));
    if (seg) {
        b.insert(b.end(), d.segment.begin(), d.segment.end());
        const uint32_t dc = crc32(d.segment.data(), d.segment.size());
        for (int i = 0; i < 4; ++i) b.push_back(uint8_t(dc >> (8 * i)));
    }
    return b;
}

enum class Status {
    OK,
    BAD_DATA_CRC,  // header good, segment CRC wrong: header fields valid, segment not
};

// Length of the whole D_PDU that starts at p, once its first 6 bytes are known; 0 when the
// header is too short to be one (m = 0: MX C-0110). WS:730-758.
inline size_t frame_length(const uint8_t* p) {
    const uint8_t m = p[5] >> 5, h = p[5] & 0x1F;
    if (m == 0 || h < 6) return 0;
    size_t len = 2 + size_t(m) + h;
    if (has_segment(p[2] >> 4)) {
        if (h < 8) return 0;  // flags and size bytes at least
        const size_t n = size_t(p[6 + m] & 0x03) << 8 | p[7 + m];  // WS:754, WS:881
        len += n + 4;
    }
    return len;
}

// Decode the D_PDU at p (n bytes, exactly frame_length(p) of them; the header CRC already
// checked). Returns nothing when the type's own header does not match h.
inline std::optional<Dpdu> decode_checked(const uint8_t* p, size_t n, Status* st,
                                          std::string* err = nullptr) {
    auto fail = [&](const char* why) -> std::optional<Dpdu> {
        if (err) *err = why;
        return std::nullopt;
    };
    Dpdu d;
    d.type = p[2] >> 4;
    d.eow = uint16_t((p[2] & 0x0F) << 8 | p[3]);
    d.eot = p[4];
    const uint8_t m = p[5] >> 5, h = p[5] & 0x1F;
    d.addr_nibbles = m;
    get_addresses(p + 6, m, &d.dst, &d.src);
    const uint8_t* t = p + 6 + m;           // type-specific header
    const size_t th = size_t(h) - 4 - 2;    // its length: h minus 4 fixed bytes and the CRC
    auto flags = [&](uint8_t f) {
        d.start = f & 0x80;
        d.end = f & 0x40;
        d.in_order = f & 0x20;
        d.drop = f & 0x10;
        d.tx_uwe = f & 0x08;
        d.tx_lwe = f & 0x04;
    };
    switch (d.type) {
        case DATA_ONLY:
            if (th != 3) return fail("DATA-ONLY header size");
            flags(t[0]);
            d.fsn = t[2];
            break;
        case ACK_ONLY:
            if (th < 1 || th > 17) return fail("ACK-ONLY header size");
            d.rx_lwe = t[0];
            d.acks.assign(t + 1, t + th);
            break;
        case DATA_ACK:
            if (th < 4 || th > 20) return fail("DATA-ACK header size");
            flags(t[0]);
            d.fsn = t[2];
            d.rx_lwe = t[3];
            d.acks.assign(t + 4, t + th);
            break;
        case RESET_WIN_RESYNC:
            if (th != 3) return fail("RESET/WIN-RESYNC header size");
            d.full_reset = t[0] & 0x08;
            d.reset_tx_win_rqst = t[0] & 0x04;
            d.reset_rx_win_cmnd = t[0] & 0x02;
            d.reset_ack = t[0] & 0x01;
            d.new_rx_lwe = t[1];
            d.reset_frame_id = t[2];
            break;
        case MANAGEMENT:  // §C.3.9: without a valid message this frame is ACK-only.
            if (th < 2 || th > 25) return fail("MANAGEMENT header size");
            if (bool(t[0] & 0x04) != (th > 2)) return fail("MANAGEMENT extension flag");
            d.management_valid = t[0] & 0x02;
            d.management_ack = t[0] & 0x01;
            if (!d.management_valid && !d.management_ack) return fail("MANAGEMENT without message or ACK");
            d.management_frame_id = t[1];
            d.management_extension.assign(t + 2, t + th);
            break;
        case NON_ARQ_DATA:
        case EXP_NON_ARQ_DATA:
            if (th != 9) return fail("NON-ARQ-DATA header size");
            d.cpdu_id = uint16_t((t[0] >> 4) << 8 | t[2]);
            d.in_order = t[0] & 0x08;
            d.group = t[0] & 0x04;
            d.cpdu_size = uint16_t(t[3] << 8 | t[4]);
            d.seg_offset = uint16_t(t[5] << 8 | t[6]);
            d.rx_window = uint16_t(t[7] << 8 | t[8]);
            break;
        case WARNING:
            if (th != 1) return fail("WARNING header size");
            d.warn_frame_type = t[0] >> 4;
            d.warn_reason = t[0] & 0x0F;
            break;
        default:
            break;  // header-only view of other types: common fields only
    }
    *st = Status::OK;
    if (has_segment(d.type)) {
        const uint8_t* s = p + 2 + m + h;
        const size_t len = n - (2 + m + h) - 4;
        d.segment.assign(s, s + len);
        const uint32_t got = uint32_t(s[len]) | uint32_t(s[len + 1]) << 8 |
                             uint32_t(s[len + 2]) << 16 | uint32_t(s[len + 3]) << 24;
        d.segment_ok = got == crc32(s, len);
        if (!d.segment_ok) *st = Status::BAD_DATA_CRC;
    }
    return d;
}

// Decode one whole D_PDU held in a buffer of exactly its length.
inline std::optional<Dpdu> decode(const Bytes& f, Status* st, std::string* err = nullptr) {
    if (f.size() < 6 || f[0] != SYNC0 || f[1] != SYNC1) {
        if (err) *err = "no sync";
        return std::nullopt;
    }
    const size_t len = frame_length(f.data());
    if (!len || len != f.size()) {
        if (err) *err = "length";
        return std::nullopt;
    }
    const uint8_t m = f[5] >> 5, h = f[5] & 0x1F;
    const size_t hc_at = 2 + m + h - 2;
    if (crc16(f.data() + 2, hc_at - 2) != uint16_t(f[hc_at] | f[hc_at + 1] << 8)) {
        if (err) *err = "header CRC";
        return std::nullopt;
    }
    return decode_checked(f.data(), f.size(), st, err);
}

// Finds D_PDUs in a byte stream that may hold noise, corrupted frames and gaps: search for
// the sync, check the header CRC, and resynchronise one byte on when it fails. A segment
// CRC failure keeps the frame (Status::BAD_DATA_CRC) and goes on after it. O5:440-447
// closes the connection instead of searching; MX C-0141 asks for the header to be used.
class Deframer {
public:
    struct Frame {
        Dpdu d;
        Status status;
    };
    void feed(const uint8_t* p, size_t n) { buf_.insert(buf_.end(), p, p + n); }
    void feed(const Bytes& b) { feed(b.data(), b.size()); }

    std::optional<Frame> next() {
        for (;;) {
            size_t i = 0;
            while (i + 1 < buf_.size() && !(buf_[i] == SYNC0 && buf_[i + 1] == SYNC1)) ++i;
            if (i) {
                skipped_ += i;
                drop(i);
            }
            if (buf_.size() < 6) return std::nullopt;
            const uint8_t m = buf_[5] >> 5, h = buf_[5] & 0x1F;
            if (m == 0 || h < 6) {
                drop(1);
                ++bad_headers_;
                continue;
            }
            const size_t hlen = 2 + size_t(m) + h;
            if (buf_.size() < hlen) return std::nullopt;
            if (crc16(buf_.data() + 2, hlen - 4) != uint16_t(buf_[hlen - 2] | buf_[hlen - 1] << 8)) {
                drop(1);
                ++bad_headers_;
                continue;
            }
            const size_t len = frame_length(buf_.data());
            if (!len) {
                drop(1);
                ++bad_headers_;
                continue;
            }
            if (buf_.size() < len) return std::nullopt;
            Status st;
            auto d = decode_checked(buf_.data(), len, &st);
            if (!d) {  // CRC good but the type's header is inconsistent: skip the header
                drop(hlen);
                ++bad_headers_;
                continue;
            }
            drop(len);
            if (st == Status::BAD_DATA_CRC) ++bad_data_;
            return Frame{std::move(*d), st};
        }
    }

    // Forget a partial frame (carrier dropped before it was complete).
    void reset() {
        skipped_ += buf_.size();
        buf_.clear();
    }
    size_t skipped() const { return skipped_; }  // bytes outside any frame
    size_t bad_headers() const { return bad_headers_; }
    size_t bad_data() const { return bad_data_; }

private:
    void drop(size_t n) { buf_.erase(buf_.begin(), buf_.begin() + long(n)); }
    Bytes buf_;
    size_t skipped_ = 0, bad_headers_ = 0, bad_data_ = 0;
};

// ---------------------------------------------------------------- C_PDU and S_PDU

// DATA C_PDU (Annex B): one byte, type 0 in bits 7..4 and bits 3..0 unused (sent 0,
// ignored on receipt), then the S_PDU (MX B-0111, B-0114, B-0306; O5:299 and :309 write a
// 0x00 C_PCI).
constexpr uint8_t CPDU_DATA = 0;

// CAS-1 link C_PDUs (Annex B, MX B-0103): one octet each, type in bits 7..4 (MX B-0105).
// They go only in EXPEDITED-NON-ARQ-DATA D_PDUs (MX B-0191). Types 6 to 10 are Edition 4
// or ALE only and never sent to or by an Edition 3 node (MX B-0169, B-0291, B-0267).
enum CasType : uint8_t {
    CAS_LINK_REQUEST = 1,        // bit 2 Short, bit 1 Ed4, bit 0 LINK (MX B-0117)
    CAS_LINK_ACCEPTED = 2,       // the same bits (MX B-0131)
    CAS_LINK_REJECTED = 3,       // reason in bits 3..0 (MX B-0144, B-0148)
    CAS_LINK_BREAK = 4,          // reason in bits 3..0 (MX B-0153, B-0157)
    CAS_LINK_BREAK_CONFIRM = 5,  // bits 3..0 unused (MX B-0161)
};

struct CasPdu {
    uint8_t type = CAS_LINK_REQUEST;
    bool shrt = false, ed4 = false, link = false;  // REQUEST and ACCEPTED
    uint8_t reason = 0;                            // REJECTED and BREAK
};

inline const char* cas_name(uint8_t t) {
    switch (t) {
        case CAS_LINK_REQUEST: return "PHYSICAL LINK REQUEST";
        case CAS_LINK_ACCEPTED: return "PHYSICAL LINK ACCEPTED";
        case CAS_LINK_REJECTED: return "PHYSICAL LINK REJECTED";
        case CAS_LINK_BREAK: return "PHYSICAL LINK BREAK";
        case CAS_LINK_BREAK_CONFIRM: return "PHYSICAL LINK BREAK CONFIRM";
        default: return "C_PDU";
    }
}

// Encode: unused bits sent as 0 (MX B-0121, B-0135). Empty for a type this node never sends.
inline Bytes encode_cas(const CasPdu& c) {
    switch (c.type) {
        case CAS_LINK_REQUEST:
        case CAS_LINK_ACCEPTED:
            return {uint8_t(c.type << 4 | (c.shrt ? 0x04 : 0) | (c.ed4 ? 0x02 : 0) | (c.link ? 0x01 : 0))};
        case CAS_LINK_REJECTED:
        case CAS_LINK_BREAK:
            return {uint8_t(c.type << 4 | (c.reason & 0x0F))};
        case CAS_LINK_BREAK_CONFIRM:
            return {uint8_t(c.type << 4)};
        default:
            return {};
    }
}

// Decode a C_PDU of types 1 to 5. Bit 3 of REQUEST and ACCEPTED and the low nibble of BREAK
// CONFIRM are ignored on receipt (MX B-0306); a second octet is refused (corpus
// cpdu-err-break-trailing). Other types: nothing (MX B-0305).
inline std::optional<CasPdu> decode_cas(const Bytes& c, std::string* err = nullptr) {
    auto fail = [&](const char* why) -> std::optional<CasPdu> {
        if (err) *err = why;
        return std::nullopt;
    };
    if (c.empty()) return fail("empty C_PDU");
    CasPdu p;
    p.type = c[0] >> 4;
    if (p.type < CAS_LINK_REQUEST || p.type > CAS_LINK_BREAK_CONFIRM) return fail("C_PDU type not handled");
    if (c.size() != 1) return fail("trailing bytes");
    if (p.type == CAS_LINK_REQUEST || p.type == CAS_LINK_ACCEPTED) {
        p.shrt = c[0] & 0x04;
        p.ed4 = c[0] & 0x02;
        p.link = c[0] & 0x01;
    } else if (p.type != CAS_LINK_BREAK_CONFIRM) {
        p.reason = c[0] & 0x0F;
    }
    return p;
}

// S_PDU types (Annex A): 0 DATA, 1 DATA DELIVERY CONFIRM, 2 DATA DELIVERY FAIL (MX A-0139;
// O5 s5066.h:75-77).
enum SpduType : uint8_t { SPDU_DATA = 0, SPDU_CONFIRM = 1, SPDU_FAIL = 2 };

struct Spdu {
    uint8_t type = SPDU_DATA;
    uint8_t prio_or_reason = 0;  // priority (DATA, CONFIRM) or reason (FAIL): MX A-0147, A-0181
    uint8_t src_sap = 0, dst_sap = 0;
    // DATA only (MX A-0153 to A-0163): client delivery confirm required (byte 2 bit 7), valid
    // TTD (bit 6), TTD = Julian day mod 16 (bits 3..0) and GMT seconds / 2 (bytes 3-4).
    bool client_confirm = false, valid_ttd = false;
    uint8_t ttd_day = 0;
    uint16_t ttd_half_seconds = 0;
    Bytes updu;  // the U_PDU, or the (partial) copy in CONFIRM and FAIL (MX A-0172, A-0179)
};

inline Bytes encode_cpdu(const Spdu& s) {
    Bytes b{uint8_t(CPDU_DATA << 4), uint8_t(s.type << 4 | (s.prio_or_reason & 0x0F)),
            uint8_t(s.src_sap << 4 | (s.dst_sap & 0x0F))};
    if (s.type == SPDU_DATA) {
        b.push_back(uint8_t((s.client_confirm ? 0x80 : 0) | (s.valid_ttd ? 0x40 : 0) |
                            (s.valid_ttd ? (s.ttd_day & 0x0F) : 0)));
        if (s.valid_ttd) {
            b.push_back(uint8_t(s.ttd_half_seconds >> 8));
            b.push_back(uint8_t(s.ttd_half_seconds));
        }
    }
    b.insert(b.end(), s.updu.begin(), s.updu.end());
    return b;
}

inline std::optional<Spdu> decode_cpdu(const Bytes& c, std::string* err = nullptr) {
    auto fail = [&](const char* why) -> std::optional<Spdu> {
        if (err) *err = why;
        return std::nullopt;
    };
    if (c.size() < 3) return fail("C_PDU too short");
    if ((c[0] >> 4) != CPDU_DATA) return fail("not a DATA C_PDU");
    Spdu s;
    s.type = c[1] >> 4;
    s.prio_or_reason = c[1] & 0x0F;
    s.src_sap = c[2] >> 4;
    s.dst_sap = c[2] & 0x0F;
    size_t at = 3;
    if (s.type == SPDU_DATA) {
        if (c.size() < 4) return fail("DATA S_PDU too short");
        s.client_confirm = c[3] & 0x80;
        s.valid_ttd = c[3] & 0x40;
        at = 4;
        if (s.valid_ttd) {
            if (c.size() < 6) return fail("DATA S_PDU TTD truncated");
            s.ttd_day = c[3] & 0x0F;
            s.ttd_half_seconds = uint16_t(c[4] << 8 | c[5]);
            at = 6;
        }
    } else if (s.type != SPDU_CONFIRM && s.type != SPDU_FAIL) {
        return fail("S_PDU type not handled");
    }
    s.updu.assign(c.begin() + long(at), c.end());
    return s;
}

}  // namespace gale::s5066::dts
