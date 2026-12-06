// SPDX-License-Identifier: GPL-3.0-or-later
// STANAG 5066 SIS codec (src/s5066_sis.h) against byte vectors written out by hand from the
// layouts in Wireshark's packet-s5066sis.c (WS) and the NC3A sis5066.h (NC3A), both under
// sources/external/. docs/s5066-node.md has the field table these follow.
//   cmake --build build --target s5066_sis_test && build/s5066_sis_test
#include "s5066_sis.h"

#include <cstdio>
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

namespace s = gale::s5066;
using Bytes = std::vector<uint8_t>;

static Bytes hi() { return Bytes{'h', 'i'}; }

// Decode a whole frame: header checked here, body through s::decode.
static std::optional<s::Primitive> dec(const Bytes& f, std::string* err = nullptr) {
    if (f.size() < s::HEADER || f[0] != 0x90 || f[1] != 0xEB || f[2] != 0x00) return {};
    if (size_t(f[3] << 8 | f[4]) != f.size() - s::HEADER) return {};
    return s::decode(f.data() + s::HEADER, f.size() - s::HEADER, err);
}

static void bind_primitives() {
    // S_BIND_REQUEST, SAP 3 (HMTP) rank 0, ARQ (0x1 in 0xF0), node delivery confirmation
    // (0x1 in 0x0C), in order, no extension; retransmissions 0 in the next byte's 0xF0,
    // whose 0x0F is unused. WS:528-537, WS:1075-1089, WS:1107-1115.
    s::BindRequest b;
    b.sap = 3;
    b.st.tx_mode = 1;
    b.st.confirm = 1;
    const Bytes want{0x90, 0xEB, 0x00, 0x00, 0x04, 0x01, 0x30, 0x14, 0x00};
    CHECK("bind request encodes", s::encode(b) == want);
    auto d = dec(want);
    auto* br = d ? std::get_if<s::BindRequest>(&*d) : nullptr;
    CHECK("bind request decodes", br && br->sap == 3 && br->rank == 0 && br->st == b.st);

    // Every field at its maximum: SAP 15 rank 15, tx mode 2, confirmation 3, as-they-arrive,
    // extended, 10 retransmissions.
    s::BindRequest m;
    m.sap = 15;
    m.rank = 15;
    m.st = {2, 3, 1, 1, 10};
    const Bytes wm{0x90, 0xEB, 0x00, 0x00, 0x04, 0x01, 0xFF, 0x2F, 0xA0};
    CHECK("bind request, all fields set, encodes", s::encode(m) == wm);
    d = dec(wm);
    br = d ? std::get_if<s::BindRequest>(&*d) : nullptr;
    CHECK("bind request, all fields set, decodes",
          br && br->sap == 15 && br->rank == 15 && br->st == m.st);
    // Unused low nibble set by a client: ignored on decode.
    d = dec(Bytes{0x90, 0xEB, 0x00, 0x00, 0x04, 0x01, 0x30, 0x14, 0x0F});
    br = d ? std::get_if<s::BindRequest>(&*d) : nullptr;
    CHECK("bind request ignores the unused nibble", br && br->st.retx == 0);

    // S_UNBIND_REQUEST: the type byte alone. WS:225-226.
    const Bytes wu{0x90, 0xEB, 0x00, 0x00, 0x01, 0x02};
    CHECK("unbind request encodes", s::encode(s::UnbindRequest{}) == wu);
    d = dec(wu);
    CHECK("unbind request decodes", d && std::holds_alternative<s::UnbindRequest>(*d));

    // S_BIND_ACCEPTED, SAP 3 in 0xF0, MTU 2048 = 0x0800. WS:550-556, WS:1119-1127.
    const Bytes wa{0x90, 0xEB, 0x00, 0x00, 0x04, 0x03, 0x30, 0x08, 0x00};
    CHECK("bind accepted encodes", s::encode(s::BindAccepted{3, 2048}) == wa);
    d = dec(wa);
    auto* ba = d ? std::get_if<s::BindAccepted>(&*d) : nullptr;
    CHECK("bind accepted decodes", ba && ba->sap == 3 && ba->mtu == 2048);

    // S_BIND_REJECTED, reason 3 "Sap ID already allocated" as a whole byte. WS:235-242,
    // WS:560-564, WS:1129-1131 (mask 0x0).
    const Bytes wr{0x90, 0xEB, 0x00, 0x00, 0x02, 0x04, 0x03};
    CHECK("bind rejected encodes", s::encode(s::BindRejected{s::BIND_REJ_SAP_ALLOCATED}) == wr);
    d = dec(wr);
    auto* bj = d ? std::get_if<s::BindRejected>(&*d) : nullptr;
    CHECK("bind rejected decodes", bj && bj->reason == 3);

    // S_UNBIND_INDICATION, reason 1. WS:246-254, WS:568-572.
    const Bytes wi{0x90, 0xEB, 0x00, 0x00, 0x02, 0x05, 0x01};
    CHECK("unbind indication encodes", s::encode(s::UnbindIndication{1}) == wi);
    d = dec(wi);
    auto* ui = d ? std::get_if<s::UnbindIndication>(&*d) : nullptr;
    CHECK("unbind indication decodes", ui && ui->reason == 1);

    // S_KEEP_ALIVE, type 17 alone. WS:111, WS:364-365.
    const Bytes wk{0x90, 0xEB, 0x00, 0x00, 0x01, 0x11};
    CHECK("keep alive encodes", s::encode(s::KeepAlive{}) == wk);
    d = dec(wk);
    CHECK("keep alive decodes", d && std::holds_alternative<s::KeepAlive>(*d));
}

static void unidata_primitives() {
    // S_UNIDATA_REQUEST: priority 2 (0xF0) dest SAP 3 (0x0F); address 0x00000102; service
    // type byte 0x14 (ARQ, node confirmation); next byte retransmissions 5 in 0xF0 and TTL
    // bits 19-16 (0xA) in 0x0F; TTL bits 15-0 0xBCDE; size 2; "hi". Body 14 bytes.
    // WS:725-738 with WS:495 (service type takes one byte), WS:1251-1262 (TTL 0x0FFFFF over
    // three bytes), NC3A:547-578.
    s::UnidataRequest u;
    u.priority = 2;
    u.dest_sap = 3;
    u.dest_addr = 0x102;
    u.st = {1, 1, 0, 0, 5};
    u.ttl = 0xABCDE;
    u.updu = hi();
    const Bytes want{0x90, 0xEB, 0x00, 0x00, 0x0E, 0x14, 0x23, 0x00, 0x00, 0x01, 0x02,
                     0x14, 0x5A, 0xBC, 0xDE, 0x00, 0x02, 'h',  'i'};
    CHECK("unidata request encodes", s::encode(u) == want);
    auto d = dec(want);
    auto* r = d ? std::get_if<s::UnidataRequest>(&*d) : nullptr;
    CHECK("unidata request decodes",
          r && r->priority == 2 && r->dest_sap == 3 && r->dest_addr == 0x102 && r->st == u.st &&
              r->ttl == 0xABCDE && r->updu == hi());

    // U_PDU size field disagrees with the frame: refused (open5066 sis.c:291-296).
    Bytes bad = want;
    bad[16] = 0x03;
    std::string err;
    CHECK("unidata request with wrong U_PDU size refused", !dec(bad, &err) && !err.empty());
    // Too short for the 12-byte header.
    CHECK("short unidata request refused",
          !dec(Bytes{0x90, 0xEB, 0x00, 0x00, 0x03, 0x14, 0x23, 0x00}));

    // Address field: size bits 0xE0 and group bit 0x10 ride in the raw field; the node's
    // 29-bit address is the low 29 bits (WS:479).
    s::UnidataRequest g = u;
    g.dest_addr = 0xF0000102;
    const auto gf = s::encode(g);
    CHECK("raw address field kept on encode",
          gf.size() > 10 && gf[7] == 0xF0 && gf[8] == 0x00 && gf[9] == 0x01 && gf[10] == 0x02);
    CHECK("29-bit address keeps the group bit", (g.dest_addr & s::ADDR_MASK) == 0x10000102);

    // Largest U_PDU that fits the 16-bit frame size: 65535 - 12 header bytes.
    s::UnidataRequest big;
    big.updu.assign(65535 - 12, 0x55);
    CHECK("largest unidata request frames", s::encode(big).size() == 65535 + s::HEADER);
    big.updu.push_back(0x55);
    CHECK("one byte more does not frame", s::encode(big).empty());

    // S_UNIDATA_INDICATION: priority 2 dest SAP 3; dest 0x102; tx mode ARQ (0xF0) source
    // SAP 3 (0x0F); source 0x101; size 2; "hi". WS:742-795, WS:1264-1278, NC3A:586-611.
    s::UnidataIndication ind{2, 3, 0x102, 1, 3, 0x101, hi()};
    const Bytes wi{0x90, 0xEB, 0x00, 0x00, 0x0F, 0x15, 0x23, 0x00, 0x00, 0x01, 0x02,
                   0x13, 0x00, 0x00, 0x01, 0x01, 0x00, 0x02, 'h',  'i'};
    CHECK("unidata indication encodes", s::encode(ind) == wi);
    d = dec(wi);
    auto* id = d ? std::get_if<s::UnidataIndication>(&*d) : nullptr;
    CHECK("unidata indication decodes",
          id && id->priority == 2 && id->dest_sap == 3 && id->dest_addr == 0x102 &&
              id->tx_mode == 1 && id->src_sap == 3 && id->src_addr == 0x101 && id->updu == hi());
    // Tx mode 3 carries block lists (WS:779-792): not handled, refused.
    Bytes m3 = wi;
    m3[11] = 0x33;
    CHECK("unidata indication with tx mode 3 refused", !dec(m3));

    // S_UNIDATA_REQUEST_CONFIRM: unused 0xF0, dest SAP 3; dest 0x102; size 2; the
    // confirmed data. WS:799-813, WS:1298-1309, NC3A:649-660.
    const Bytes wc{0x90, 0xEB, 0x00, 0x00, 0x0A, 0x16, 0x03, 0x00, 0x00,
                   0x01, 0x02, 0x00, 0x02, 'h',  'i'};
    CHECK("unidata confirm encodes", s::encode(s::UnidataConfirm{3, 0x102, hi()}) == wc);
    d = dec(wc);
    auto* c = d ? std::get_if<s::UnidataConfirm>(&*d) : nullptr;
    CHECK("unidata confirm decodes",
          c && c->dest_sap == 3 && c->dest_addr == 0x102 && c->data == hi());

    // S_UNIDATA_REQUEST_REJECTED: reason 4 "U_PDU larger than MTU" in 0xF0, dest SAP 3 in
    // 0x0F; dest 0x102; size 2; the rejected data. WS:403-411, WS:817-831, WS:1311-1322,
    // NC3A:668-686.
    const Bytes wj{0x90, 0xEB, 0x00, 0x00, 0x0A, 0x17, 0x43, 0x00, 0x00,
                   0x01, 0x02, 0x00, 0x02, 'h',  'i'};
    CHECK("unidata rejected encodes",
          s::encode(s::UnidataRejected{s::UD_REJ_TOO_LARGE, 3, 0x102, hi()}) == wj);
    d = dec(wj);
    auto* j = d ? std::get_if<s::UnidataRejected>(&*d) : nullptr;
    CHECK("unidata rejected decodes",
          j && j->reason == 4 && j->dest_sap == 3 && j->dest_addr == 0x102 && j->data == hi());

    // Type codes the node does not handle are refused with a reason.
    err.clear();
    CHECK("hard link establish refused",
          !s::decode(Bytes{0x06, 0x00, 0, 0, 0, 0}.data(), 6, &err) && !err.empty());
    CHECK("bind request of the wrong length refused",
          !dec(Bytes{0x90, 0xEB, 0x00, 0x00, 0x03, 0x01, 0x30, 0x14}));
}

static void framing() {
    s::UnidataRequest u;
    u.dest_sap = 3;
    u.st.tx_mode = 1;
    u.updu = hi();
    const Bytes a = s::encode(s::BindRequest{3, 0, {1, 0, 0, 0, 0}});
    const Bytes b = s::encode(u);
    Bytes stream = a;
    stream.insert(stream.end(), b.begin(), b.end());

    // One byte at a time: two bodies, nothing early.
    s::FrameReader r;
    std::vector<Bytes> got;
    for (uint8_t x : stream) {
        r.feed(&x, 1);
        while (auto body = r.next()) got.push_back(*body);
    }
    CHECK("byte-at-a-time stream gives two primitives", got.size() == 2);
    CHECK("first is the bind", got.size() == 2 && got[0] == Bytes(a.begin() + 5, a.end()));
    CHECK("second is the unidata", got.size() == 2 && got[1] == Bytes(b.begin() + 5, b.end()));
    CHECK("nothing skipped", r.skipped() == 0 && r.pending() == 0);

    // Garbage, a false sync (0x90 0xEB with version 0x01), and a zero-size header before a
    // good frame: all skipped, the frame found.
    s::FrameReader g;
    Bytes junk{'x', 'y', 0x90, 0xEB, 0x01, 0x90, 0xEB, 0x00, 0x00, 0x00};
    junk.insert(junk.end(), a.begin(), a.end());
    g.feed(junk.data(), junk.size());
    auto body = g.next();
    CHECK("frame found after garbage", body && *body == Bytes(a.begin() + 5, a.end()));
    CHECK("garbage counted", g.skipped() == 10);
    CHECK("nothing left", !g.next() && g.pending() == 0);

    // A header alone waits for its body.
    s::FrameReader h;
    h.feed(b.data(), 7);
    CHECK("partial frame waits", !h.next() && h.pending() == 7);
    h.feed(b.data() + 7, b.size() - 7);
    CHECK("partial frame completes", h.next().has_value());
}

int main() {
    bind_primitives();
    unidata_primitives();
    framing();
    if (fails) {
        std::printf("s5066_sis_test: %d of %d checks failed\n", fails, checks);
        return 1;
    }
    std::printf("s5066_sis_test: all %d checks passed\n", checks);
    return 0;
}
