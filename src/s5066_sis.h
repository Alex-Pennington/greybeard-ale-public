// SPDX-License-Identifier: GPL-3.0-or-later
//
// STANAG 5066 Annex A, Subnetwork Interface Sublayer (SIS): framing and the S_ primitives
// s5066-node serves. Encode and decode only; no sockets, so tests/s5066_sis_test.cpp can
// test it alone.
//
// Layouts are taken from two sources, kept under sources/external/ (docs/s5066-node.md has
// the full field table):
//   WS  = sources/external/wireshark__s5066sis/packet-s5066sis.c (Wireshark's dissector)
//   NC3A = sources/external/Rhizomatica__open5066/sis5066.h (the NATO C3 Agency's header,
//          as carried in open5066)
// Every multi-byte field is big-endian (WS reads them with ENC_BIG_ENDIAN / tvb_get_ntohs).
//
// Frame: 0x90 0xEB, version 0x00, size (2 bytes) = bytes after the size field, then the
// primitive: one type byte and its fields. WS:85-91, WS:949-952, WS:964-966.

#pragma once

#include <cstddef>
#include <cstdint>
#include <optional>
#include <string>
#include <variant>
#include <vector>

namespace gale::s5066 {

constexpr uint8_t SYNC0 = 0x90;   // WS:964, NC3A "PREAMBLE 0x90eb"
constexpr uint8_t SYNC1 = 0xEB;   // WS:965
constexpr uint8_t VERSION = 0x00; // WS:966 ("Right now only 0x00 is defined"), NC3A VERS_FLD
constexpr size_t HEADER = 5;      // sync 2 + version 1 + size 2: WS:81
constexpr size_t MAX_BODY = 0xFFFF;

// Primitive type codes: WS:94-123, NC3A:101-127.
enum Type : uint8_t {
    S_BIND_REQUEST = 1,
    S_UNBIND_REQUEST = 2,
    S_BIND_ACCEPTED = 3,
    S_BIND_REJECTED = 4,
    S_UNBIND_INDICATION = 5,
    S_KEEP_ALIVE = 17,
    S_UNIDATA_REQUEST = 20,
    S_UNIDATA_INDICATION = 21,
    S_UNIDATA_REQUEST_CONFIRM = 22,
    S_UNIDATA_REQUEST_REJECTED = 23,
};

// S_BIND_REJECTED reasons: WS:235-242, NC3A:255-258.
enum BindReject : uint8_t {
    BIND_REJ_UNKNOWN = 0,
    BIND_REJ_NO_RESOURCES = 1,
    BIND_REJ_INVALID_SAP = 2,
    BIND_REJ_SAP_ALLOCATED = 3,
    BIND_REJ_ARQ_DURING_BROADCAST = 4,
};

// S_UNBIND_INDICATION reasons: WS:246-254, NC3A:271-275.
enum UnbindReason : uint8_t {
    UNBIND_UNKNOWN = 0,
    UNBIND_PREEMPTED = 1,
    UNBIND_KEEPALIVE = 2,
    UNBIND_TOO_MANY_INVALID = 3,
    UNBIND_TOO_MANY_EXPEDITED = 4,
    UNBIND_ARQ_DURING_BROADCAST = 5,
};

// S_UNIDATA_REQUEST_REJECTED reasons (4 bits): WS:403-411, NC3A:670-674.
enum UnidataReject : uint8_t {
    UD_REJ_UNKNOWN = 0,
    UD_REJ_TTL_EXPIRED = 1,
    UD_REJ_SAP_NOT_BOUND = 2,
    UD_REJ_NODE_NOT_RESPONDING = 3,
    UD_REJ_TOO_LARGE = 4,
    UD_REJ_NO_TX_MODE = 5,
};

// Transmission mode values: WS:136-154, NC3A:160-163 and 597-601.
enum TxMode : uint8_t {
    TX_IGNORE = 0,  // "Ignore service type field": use the mode given at bind
    TX_ARQ = 1,
    TX_NON_ARQ = 2,
    TX_NON_ARQ_ERRORS = 3,
};

// The 4-byte address field: size 0xE0 and group 0x10 in the first byte (WS:1066-1069,
// NC3A:148-150); s5066-node treats the low 29 bits as one opaque address, as WS:479 does.
constexpr uint32_t ADDR_MASK = 0x1FFFFFFF;

// Service type, first byte: tx mode 0xF0, delivery confirmation 0x0C, delivery order 0x02,
// extended field 0x01 (WS:1075-1086, NC3A:158-192). Second nibble field: minimum number of
// retransmissions, 0xF0 of the next byte (WS:1087-1089, NC3A:181).
struct ServiceType {
    uint8_t tx_mode = 0;   // 4 bits
    uint8_t confirm = 0;   // 2 bits
    uint8_t order = 0;     // 1 bit
    uint8_t extended = 0;  // 1 bit
    uint8_t retx = 0;      // 4 bits
    bool operator==(const ServiceType& o) const {
        return tx_mode == o.tx_mode && confirm == o.confirm && order == o.order &&
               extended == o.extended && retx == o.retx;
    }
};

// Type 1. [sap:4|rank:4] [service type byte] [retx:4|unused:4]: WS:528-537, WS:1107-1115,
// NC3A:204-214.
struct BindRequest {
    uint8_t sap = 0, rank = 0;
    ServiceType st;
};
// Type 2. No fields: WS:225-226, NC3A:223-225.
struct UnbindRequest {};
// Type 3. [sap:4|unused:4] [mtu:16]: WS:550-556, WS:1119-1127, NC3A:234-244.
struct BindAccepted {
    uint8_t sap = 0;
    uint16_t mtu = 0;
};
// Type 4. [reason:8]: WS:560-564, WS:1129-1131, NC3A:253-260.
struct BindRejected {
    uint8_t reason = 0;
};
// Type 5. [reason:8]: WS:568-572, WS:1133-1135, NC3A:269-277.
struct UnbindIndication {
    uint8_t reason = 0;
};
// Type 17. No fields: WS:364-365.
struct KeepAlive {};
// Type 20. [prio:4|dest sap:4] [addr:32] [service type byte] [retx:4|ttl 19..16]
// [ttl 15..0] [size:16] [U_PDU]: WS:725-738 (the service type takes one byte there:
// WS:495 advances once), WS:1251-1262, NC3A:547-578 (NC3A:561: "The STANAG defines ttl as
// an 20 bit").
struct UnidataRequest {
    uint8_t priority = 0, dest_sap = 0;
    uint32_t dest_addr = 0;  // the raw 4-byte field
    ServiceType st;
    uint32_t ttl = 0;        // 20 bits
    std::vector<uint8_t> updu;
};
// Type 21. [prio:4|dest sap:4] [dest addr:32] [tx mode:4|src sap:4] [src addr:32] [size:16]
// [U_PDU]: WS:742-795, WS:1264-1278, NC3A:586-611. Tx mode 3 (non-ARQ with errors) adds
// error and non-received block lists (WS:779-792); s5066-node never sends mode 3, and
// decode() refuses it.
struct UnidataIndication {
    uint8_t priority = 0, dest_sap = 0;
    uint32_t dest_addr = 0;
    uint8_t tx_mode = 0, src_sap = 0;
    uint32_t src_addr = 0;
    std::vector<uint8_t> updu;
};
// Type 22. [unused:4|dest sap:4] [dest addr:32] [size:16] [data]: WS:799-813,
// WS:1298-1309, NC3A:649-660. Size counts the data bytes that follow, which are the
// confirmed U_PDU or part of it ("(Part of) Confirmed data", WS:1308).
struct UnidataConfirm {
    uint8_t dest_sap = 0;
    uint32_t dest_addr = 0;
    std::vector<uint8_t> data;
};
// Type 23. [reason:4|dest sap:4] [dest addr:32] [size:16] [data]: WS:817-831,
// WS:1311-1322, NC3A:668-686.
struct UnidataRejected {
    uint8_t reason = 0, dest_sap = 0;
    uint32_t dest_addr = 0;
    std::vector<uint8_t> data;
};

using Primitive = std::variant<BindRequest, UnbindRequest, BindAccepted, BindRejected,
                               UnbindIndication, KeepAlive, UnidataRequest, UnidataIndication,
                               UnidataConfirm, UnidataRejected>;

inline const char* type_name(uint8_t t) {
    switch (t) {
    case S_BIND_REQUEST: return "S_BIND_REQUEST";
    case S_UNBIND_REQUEST: return "S_UNBIND_REQUEST";
    case S_BIND_ACCEPTED: return "S_BIND_ACCEPTED";
    case S_BIND_REJECTED: return "S_BIND_REJECTED";
    case S_UNBIND_INDICATION: return "S_UNBIND_INDICATION";
    case S_KEEP_ALIVE: return "S_KEEP_ALIVE";
    case S_UNIDATA_REQUEST: return "S_UNIDATA_REQUEST";
    case S_UNIDATA_INDICATION: return "S_UNIDATA_INDICATION";
    case S_UNIDATA_REQUEST_CONFIRM: return "S_UNIDATA_REQUEST_CONFIRM";
    case S_UNIDATA_REQUEST_REJECTED: return "S_UNIDATA_REQUEST_REJECTED";
    default: return "unknown";
    }
}

// ---------------------------------------------------------------- encode

namespace detail {
inline void put16(std::vector<uint8_t>& b, uint16_t v) {
    b.push_back(uint8_t(v >> 8));
    b.push_back(uint8_t(v));
}
inline void put32(std::vector<uint8_t>& b, uint32_t v) {
    put16(b, uint16_t(v >> 16));
    put16(b, uint16_t(v));
}
inline uint8_t st_byte(const ServiceType& s) {
    return uint8_t((s.tx_mode & 0x0F) << 4 | (s.confirm & 0x03) << 2 | (s.order & 1) << 1 |
                   (s.extended & 1));
}
inline ServiceType st_from(uint8_t b, uint8_t retx_byte) {
    ServiceType s;
    s.tx_mode = b >> 4;
    s.confirm = (b >> 2) & 3;
    s.order = (b >> 1) & 1;
    s.extended = b & 1;
    s.retx = retx_byte >> 4;
    return s;
}
inline uint16_t get16(const uint8_t* p) { return uint16_t(p[0] << 8 | p[1]); }
inline uint32_t get32(const uint8_t* p) {
    return uint32_t(p[0]) << 24 | uint32_t(p[1]) << 16 | uint32_t(p[2]) << 8 | p[3];
}

struct Body {
    std::vector<uint8_t> b;
    void operator()(const BindRequest& p) {
        b.push_back(S_BIND_REQUEST);
        b.push_back(uint8_t((p.sap & 0x0F) << 4 | (p.rank & 0x0F)));
        b.push_back(st_byte(p.st));
        b.push_back(uint8_t((p.st.retx & 0x0F) << 4));
    }
    void operator()(const UnbindRequest&) { b.push_back(S_UNBIND_REQUEST); }
    void operator()(const BindAccepted& p) {
        b.push_back(S_BIND_ACCEPTED);
        b.push_back(uint8_t((p.sap & 0x0F) << 4));
        put16(b, p.mtu);
    }
    void operator()(const BindRejected& p) {
        b.push_back(S_BIND_REJECTED);
        b.push_back(p.reason);
    }
    void operator()(const UnbindIndication& p) {
        b.push_back(S_UNBIND_INDICATION);
        b.push_back(p.reason);
    }
    void operator()(const KeepAlive&) { b.push_back(S_KEEP_ALIVE); }
    void operator()(const UnidataRequest& p) {
        b.push_back(S_UNIDATA_REQUEST);
        b.push_back(uint8_t((p.priority & 0x0F) << 4 | (p.dest_sap & 0x0F)));
        put32(b, p.dest_addr);
        b.push_back(st_byte(p.st));
        b.push_back(uint8_t((p.st.retx & 0x0F) << 4 | ((p.ttl >> 16) & 0x0F)));
        put16(b, uint16_t(p.ttl));
        put16(b, uint16_t(p.updu.size()));
        b.insert(b.end(), p.updu.begin(), p.updu.end());
    }
    void operator()(const UnidataIndication& p) {
        b.push_back(S_UNIDATA_INDICATION);
        b.push_back(uint8_t((p.priority & 0x0F) << 4 | (p.dest_sap & 0x0F)));
        put32(b, p.dest_addr);
        b.push_back(uint8_t((p.tx_mode & 0x0F) << 4 | (p.src_sap & 0x0F)));
        put32(b, p.src_addr);
        put16(b, uint16_t(p.updu.size()));
        b.insert(b.end(), p.updu.begin(), p.updu.end());
    }
    void operator()(const UnidataConfirm& p) {
        b.push_back(S_UNIDATA_REQUEST_CONFIRM);
        b.push_back(uint8_t(p.dest_sap & 0x0F));
        put32(b, p.dest_addr);
        put16(b, uint16_t(p.data.size()));
        b.insert(b.end(), p.data.begin(), p.data.end());
    }
    void operator()(const UnidataRejected& p) {
        b.push_back(S_UNIDATA_REQUEST_REJECTED);
        b.push_back(uint8_t((p.reason & 0x0F) << 4 | (p.dest_sap & 0x0F)));
        put32(b, p.dest_addr);
        put16(b, uint16_t(p.data.size()));
        b.insert(b.end(), p.data.begin(), p.data.end());
    }
};
}  // namespace detail

// The whole frame, header included. Empty when the primitive does not fit the 16-bit size
// field (a U_PDU or echo longer than 65535 bytes less its fields).
inline std::vector<uint8_t> encode(const Primitive& p) {
    detail::Body body;
    std::visit(body, p);
    if (body.b.size() > MAX_BODY) return {};
    std::vector<uint8_t> f{SYNC0, SYNC1, VERSION};
    detail::put16(f, uint16_t(body.b.size()));
    f.insert(f.end(), body.b.begin(), body.b.end());
    return f;
}

// ---------------------------------------------------------------- decode

// Decode one primitive body (type byte first). Sets *err and returns nothing when the
// type is not one this node handles or the length does not match the layout.
inline std::optional<Primitive> decode(const uint8_t* p, size_t n, std::string* err = nullptr) {
    using namespace detail;
    auto fail = [&](const char* why) -> std::optional<Primitive> {
        if (err) *err = why;
        return std::nullopt;
    };
    if (n < 1) return fail("empty primitive");
    const uint8_t t = p[0];
    const uint8_t* f = p + 1;
    const size_t m = n - 1;
    switch (t) {
    case S_BIND_REQUEST: {
        if (m != 3) return fail("S_BIND_REQUEST: length is not 4");
        BindRequest r;
        r.sap = f[0] >> 4;
        r.rank = f[0] & 0x0F;
        r.st = st_from(f[1], f[2]);
        return r;
    }
    case S_UNBIND_REQUEST:
        if (m != 0) return fail("S_UNBIND_REQUEST: length is not 1");
        return UnbindRequest{};
    case S_BIND_ACCEPTED: {
        if (m != 3) return fail("S_BIND_ACCEPTED: length is not 4");
        return BindAccepted{uint8_t(f[0] >> 4), get16(f + 1)};
    }
    case S_BIND_REJECTED:
        if (m != 1) return fail("S_BIND_REJECTED: length is not 2");
        return BindRejected{f[0]};
    case S_UNBIND_INDICATION:
        if (m != 1) return fail("S_UNBIND_INDICATION: length is not 2");
        return UnbindIndication{f[0]};
    case S_KEEP_ALIVE:
        if (m != 0) return fail("S_KEEP_ALIVE: length is not 1");
        return KeepAlive{};
    case S_UNIDATA_REQUEST: {
        if (m < 11) return fail("S_UNIDATA_REQUEST: shorter than its 12-byte header");
        UnidataRequest r;
        r.priority = f[0] >> 4;
        r.dest_sap = f[0] & 0x0F;
        r.dest_addr = get32(f + 1);
        r.st = st_from(f[5], f[6]);
        r.ttl = uint32_t(f[6] & 0x0F) << 16 | get16(f + 7);
        const size_t sz = get16(f + 9);
        // The U_PDU size must account for every byte that follows (open5066 sis.c:291-296
        // makes the same check).
        if (sz != m - 11) return fail("S_UNIDATA_REQUEST: U_PDU size disagrees with frame size");
        r.updu.assign(f + 11, f + 11 + sz);
        return r;
    }
    case S_UNIDATA_INDICATION: {
        if (m < 12) return fail("S_UNIDATA_INDICATION: shorter than its 13-byte header");
        UnidataIndication r;
        r.priority = f[0] >> 4;
        r.dest_sap = f[0] & 0x0F;
        r.dest_addr = get32(f + 1);
        r.tx_mode = f[5] >> 4;
        r.src_sap = f[5] & 0x0F;
        r.src_addr = get32(f + 6);
        if (r.tx_mode == TX_NON_ARQ_ERRORS)
            return fail("S_UNIDATA_INDICATION: tx mode 3 (block lists) not handled");
        const size_t sz = get16(f + 10);
        if (sz != m - 12) return fail("S_UNIDATA_INDICATION: U_PDU size disagrees with frame size");
        r.updu.assign(f + 12, f + 12 + sz);
        return r;
    }
    case S_UNIDATA_REQUEST_CONFIRM:
    case S_UNIDATA_REQUEST_REJECTED: {
        if (m < 7) return fail("unidata confirm/reject: shorter than its 8-byte header");
        const size_t sz = get16(f + 5);
        if (sz != m - 7) return fail("unidata confirm/reject: size disagrees with frame size");
        std::vector<uint8_t> d(f + 7, f + 7 + sz);
        if (t == S_UNIDATA_REQUEST_CONFIRM)
            return UnidataConfirm{uint8_t(f[0] & 0x0F), get32(f + 1), std::move(d)};
        return UnidataRejected{uint8_t(f[0] >> 4), uint8_t(f[0] & 0x0F), get32(f + 1),
                               std::move(d)};
    }
    default:
        return fail("primitive type not handled by s5066-node");
    }
}

// ---------------------------------------------------------------- stream framing

// Splits a TCP byte stream into primitive bodies. Bytes before a 0x90 0xEB 0x00 header are
// skipped and counted (resynchronisation), as is a header whose size is 0.
class FrameReader {
public:
    void feed(const uint8_t* p, size_t n) { buf_.insert(buf_.end(), p, p + n); }

    // Next complete body (type byte first), or nothing until more bytes arrive.
    std::optional<std::vector<uint8_t>> next() {
        for (;;) {
            size_t i = 0;
            while (i < buf_.size() && !header_at(i)) ++i;
            if (i) {
                skipped_ += i;
                buf_.erase(buf_.begin(), buf_.begin() + long(i));
            }
            if (buf_.size() < HEADER) return std::nullopt;
            const size_t sz = size_t(buf_[3]) << 8 | buf_[4];
            if (sz == 0) {  // a header with no primitive: skip its sync byte and resync
                skipped_ += 1;
                buf_.erase(buf_.begin());
                continue;
            }
            if (buf_.size() < HEADER + sz) return std::nullopt;
            std::vector<uint8_t> body(buf_.begin() + HEADER, buf_.begin() + long(HEADER + sz));
            buf_.erase(buf_.begin(), buf_.begin() + long(HEADER + sz));
            return body;
        }
    }

    size_t skipped() const { return skipped_; }
    size_t pending() const { return buf_.size(); }

private:
    // A possible header start: the sync and version bytes that are present match.
    bool header_at(size_t i) const {
        const uint8_t want[3] = {SYNC0, SYNC1, VERSION};
        for (size_t k = 0; k < 3 && i + k < buf_.size(); ++k)
            if (buf_[i + k] != want[k]) return false;
        return true;
    }
    std::vector<uint8_t> buf_;
    size_t skipped_ = 0;
};

}  // namespace gale::s5066
