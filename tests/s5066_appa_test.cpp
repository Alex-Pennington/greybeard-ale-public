// SPDX-License-Identifier: GPL-3.0-or-later
// The MIL-STD-188-110D Appendix A DTE (src/s5066_appa.h) against byte vectors written out by
// hand from the appendix (Figures A-1 to A-8, Tables A-I to A-VI, A.5.3), and its state
// machine (A.5.1.2.1 to A.5.1.2.5, Figure A-9) against a scripted modem.
// The CRCs in the vectors were computed with a bit-at-a-time port of the A.5.3 C listing, not
// with the code under test; that listing also gives 0x1E5F for the STANAG 5066 Annex C worked
// example (same polynomial and register rule).
//   cmake --build build --target s5066_appa_test && build/s5066_appa_test
#include "s5066_appa.h"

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

namespace appa = gale::appa;
using appa::Bytes;
using appa::Ms;

static appa::TimePoint T0{};

static Bytes cmd(std::initializer_list<uint8_t> p) { return appa::packet(appa::DATA, Bytes(p)); }

static Bytes status(uint8_t state) {
    Bytes p{appa::TX_STATUS, state};
    appa::put32(p, 1 << 20);  // FIFO space
    appa::put32(p, 0);
    appa::put32(p, 0);
    appa::put32(p, 0);
    return appa::packet(appa::DATA, p);
}

static Bytes carrier(bool on, uint32_t rate, uint32_t bf) {
    Bytes p{appa::CARRIER_DETECT, uint8_t(on)};
    appa::put32(p, rate);
    appa::put32(p, bf);
    return appa::packet(appa::DATA, p);
}

static void feed(appa::Dte& d, const Bytes& b, appa::TimePoint t) { d.feed(b.data(), b.size(), t); }

// All packets in a byte string, in order.
static std::vector<appa::Packet> packets(const Bytes& b) {
    appa::Parser p;
    p.feed(b.data(), b.size());
    std::vector<appa::Packet> out;
    while (auto k = p.next()) out.push_back(*k);
    return out;
}

static void vectors() {
    const uint8_t annex_c[] = {0xF0, 0x00, 0x00, 0x47, 0x05, 0x64, 0x02};
    CHECK("A.5.3 CRC on the 5066 Annex C example is 0x1E5F", appa::crc16(annex_c, 7) == 0x1E5F);
    // CONNECT, version 12: preamble, type 01, size 0001, header CRC 5709 (MSB first), payload
    // 0C, payload CRC 4DD8. Figure A-1, A-2, A.5.1.1.2, A.5.3.
    CHECK("CONNECT v12", appa::packet(appa::CONNECT, {12}) ==
                             (Bytes{0x49, 0x50, 0x55, 0x01, 0x00, 0x01, 0x57, 0x09, 0x0C, 0x4D, 0xD8}));
    // Keep-alive: a DATA packet with no payload and so no payload CRC (A.5.1.1.3, A.5.1.2.2).
    CHECK("keep-alive", appa::packet(appa::DATA, {}) == (Bytes{0x49, 0x50, 0x55, 0x00, 0x00, 0x00, 0x36, 0xC2}));
    CHECK("TRANSMIT_ARM", cmd({appa::TRANSMIT_ARM}) ==
                              (Bytes{0x49, 0x50, 0x55, 0x00, 0x00, 0x01, 0x38, 0x10, 0x01, 0x0E, 0xD2}));
    // Data Transfer: command, order, 12-byte packet ID, data (Figure A-3).
    const uint8_t d[2] = {0xAB, 0xCD};
    auto dt = appa::data_transfer(appa::FIRST_AND_LAST, 0x0102030405060708ull, d, 2);
    CHECK("Data Transfer length", dt.size() == 8 + 16 + 2);
    CHECK("Data Transfer payload size", dt[4] == 0 && dt[5] == 16);
    const Bytes want_payload{0x00, 0x02, 0, 0, 0, 0, 1, 2, 3, 4, 5, 6, 7, 8, 0xAB, 0xCD};
    CHECK("Data Transfer payload", Bytes(dt.begin() + 8, dt.begin() + 24) == want_payload);
    CHECK("oversize payload refused", appa::packet(appa::DATA, Bytes(appa::MAX_PAYLOAD + 1)).empty());

    // Parser: garbage, a false preamble, a packet with a bad payload CRC, then a good one.
    Bytes s{0x00, 0x49, 0x50, 0x55, 0x49};
    Bytes bad = cmd({appa::REQUEST_TX_STATUS});
    bad.back() ^= 1;
    s.insert(s.end(), bad.begin(), bad.end());
    auto good = carrier(true, 600, 360);
    s.insert(s.end(), good.begin(), good.end());
    appa::Parser p;
    for (uint8_t b : s) p.feed(&b, 1);  // one byte at a time
    auto k = p.next();
    CHECK("parser finds the good packet", k && k->payload.size() == 10 && k->payload[0] == appa::CARRIER_DETECT);
    CHECK("parser drops the bad CRC", p.crc_drops() >= 1 && !p.next());
}

// The modem's half of A.5.1.2.1, as m110_lan sends it.
static void bring_up(appa::Dte& d) {
    d.connected(T0);
    auto out = packets(d.take_output());
    CHECK("DTE sends CONNECT first", out.size() == 1 && out[0].type == appa::CONNECT && out[0].payload == Bytes{12});
    feed(d, appa::packet(appa::CONNECT, {12}), T0);
    out = packets(d.take_output());
    CHECK("CONNECT answered with CONNECT_ACK", out.size() == 1 && out[0].type == appa::CONNECT_ACK);
    feed(d, appa::packet(appa::CONNECT_ACK, {12}), T0);
    feed(d, cmd({appa::CONNECTION_PROBE}), T0);
    out = packets(d.take_output());
    CHECK("probe echoed", out.size() == 1 && out[0].payload == Bytes{appa::CONNECTION_PROBE});
    Bytes is{appa::INITIAL_SETUP};
    appa::put32(is, 3);
    appa::put32(is, 100);
    appa::put32(is, 5000);
    is.insert(is.end(), {0, 3, 0, 0, 1});
    feed(d, appa::packet(appa::DATA, is), T0);
    Bytes ts{appa::TRANSMIT_SETUP};
    appa::put32(ts, 600);
    appa::put32(ts, 360);
    feed(d, appa::packet(appa::DATA, ts), T0);
    feed(d, status(appa::FLUSHED), T0);
    CHECK("not up before Carrier Detect", !d.up());
    feed(d, carrier(false, 0, 0), T0);
    auto ev = d.take_events();
    CHECK("established", d.up() && ev.size() == 1 && ev[0].kind == appa::Event::ESTABLISHED);
    CHECK("rate, blocking factor, RTT", ev.size() == 1 && ev[0].rate == 600 && ev[0].bf == 360 && ev[0].rtt_ms == 3);
    CHECK("ready", d.ready());
}

static void handshake_and_transmit() {
    appa::Dte d;
    bring_up(d);
    // A.5.1.2.5: ARM, then on ARMED_READY the data and START, then STARTED, DRAINING_OK, FLUSHED.
    Bytes data(9000);
    for (size_t i = 0; i < data.size(); ++i) data[i] = uint8_t(i * 7);
    CHECK("transmit accepted", d.transmit(data, T0));
    CHECK("not ready while transmitting", !d.ready() && d.transmitting());
    auto out = packets(d.take_output());
    CHECK("ARM", out.size() == 1 && out[0].payload == Bytes{appa::TRANSMIT_ARM});
    feed(d, status(appa::ARMED_READY), T0);
    out = packets(d.take_output());
    CHECK("three data packets and START", out.size() == 4);
    if (out.size() == 4) {
        CHECK("FIRST_ONLY 4072", out[0].payload[1] == appa::FIRST_ONLY && out[0].payload.size() == 14 + 4072);
        CHECK("CONTINUATION 4072", out[1].payload[1] == appa::CONTINUATION && out[1].payload.size() == 14 + 4072);
        CHECK("LAST 856", out[2].payload[1] == appa::LAST && out[2].payload.size() == 14 + 856);
        Bytes back;
        for (int i = 0; i < 3; ++i) back.insert(back.end(), out[i].payload.begin() + 14, out[i].payload.end());
        CHECK("data byte-exact", back == data);
        CHECK("packet IDs differ", Bytes(out[0].payload.begin() + 2, out[0].payload.begin() + 14) !=
                                       Bytes(out[1].payload.begin() + 2, out[1].payload.begin() + 14));
        CHECK("START", out[3].payload == Bytes{appa::TRANSMIT_START});
    }
    // The ARMED_READY answers m110_lan sends for each data packet come before STARTED.
    feed(d, status(appa::ARMED_READY), T0);
    d.tick(T0 + Ms(600));  // no STARTED yet: START again (step 7)
    out = packets(d.take_output());
    CHECK("START repeated", out.size() == 1 && out[0].payload == Bytes{appa::TRANSMIT_START});
    feed(d, status(appa::STARTED), T0 + Ms(600));
    feed(d, status(appa::DRAINING_OK), T0 + Ms(600));
    CHECK("no event before FLUSHED", d.take_events().empty());
    feed(d, status(appa::FLUSHED), T0 + Ms(1000));
    auto ev = d.take_events();
    CHECK("TX_DONE on FLUSHED", ev.size() == 1 && ev[0].kind == appa::Event::TX_DONE);
    CHECK("ready again", d.ready());

    // Receive: CARRIER DETECTED, data, NO CARRIER (A.5.1.2.6, Figure A-10).
    feed(d, carrier(true, 600, 360), T0 + Ms(1100));
    const uint8_t rx[3] = {1, 2, 3};
    feed(d, appa::data_transfer(appa::FIRST_ONLY, 1, rx, 3), T0 + Ms(1100));
    feed(d, appa::data_transfer(appa::LAST, 2, rx, 0), T0 + Ms(1100));
    feed(d, carrier(false, 0, 0), T0 + Ms(1100));
    ev = d.take_events();
    CHECK("carrier, data, no carrier", ev.size() == 3 && ev[0].kind == appa::Event::CARRIER_ON &&
                                           ev[1].kind == appa::Event::RX_DATA && ev[1].data == Bytes(rx, rx + 3) &&
                                           ev[2].kind == appa::Event::CARRIER_OFF);

    // Keep-alive after 2 s with nothing sent (A.5.1.2.2).
    d.take_output();
    d.tick(T0 + Ms(3200));
    out = packets(d.take_output());
    CHECK("keep-alive", out.size() == 1 && out[0].type == appa::DATA && out[0].payload.empty());
    // 30 s without a DATA packet from the modem closes the connection.
    d.tick(T0 + Ms(1100 + 30000));
    ev = d.take_events();
    CHECK("30 s silence closes", !ev.empty() && ev.back().kind == appa::Event::CLOSE && !d.up());
}

static void refusals() {
    {
        appa::Dte d;
        d.connected(T0);
        feed(d, appa::packet(appa::CONNECT, {11}), T0);
        auto ev = d.take_events();
        CHECK("version 11 closes", ev.size() == 1 && ev[0].kind == appa::Event::CLOSE);
    }
    {
        appa::Dte d;
        d.connected(T0);
        d.tick(T0 + Ms(3001));
        auto ev = d.take_events();
        CHECK("no CONNECT in 3 s closes", ev.size() == 1 && ev[0].kind == appa::Event::CLOSE);
    }
    {
        appa::Dte d;
        d.connected(T0);
        d.take_output();
        feed(d, cmd({appa::TX_STATUS}), T0);  // a payload before the connection is made
        auto out = packets(d.take_output());
        CHECK("payload before connection: ERROR", out.size() == 1 && out[0].type == appa::ERROR);
    }
    {
        appa::Dte d;
        bring_up(d);
        d.take_output();
        feed(d, cmd({0x07}), T0);  // reserved command (Table A-II)
        auto out = packets(d.take_output());
        auto ev = d.take_events();
        CHECK("reserved command: ERROR and close", out.size() == 1 && out[0].type == appa::ERROR && !ev.empty() &&
                                                       ev.back().kind == appa::Event::CLOSE);
    }
    {
        appa::Dte d;
        bring_up(d);
        d.transmit(Bytes{1, 2, 3}, T0);
        feed(d, status(appa::ARMED_READY), T0);
        Bytes nak{appa::TX_DATA_NAK, 2};
        nak.resize(14, 0);
        feed(d, appa::packet(appa::DATA, nak), T0);
        auto ev = d.take_events();
        CHECK("NACK: transmission failed, connection closed",
              ev.size() == 2 && ev[0].kind == appa::Event::TX_FAILED && ev[1].kind == appa::Event::CLOSE);
    }
    {
        appa::Dte d;
        bring_up(d);
        feed(d, appa::packet(appa::ERROR, {}), T0);
        auto ev = d.take_events();
        CHECK("ERROR from the modem closes", ev.size() == 1 && ev[0].kind == appa::Event::CLOSE);
    }
}

int main() {
    vectors();
    handshake_and_transmit();
    refusals();
    if (fails) {
        std::printf("s5066_appa_test: %d of %d checks failed\n", fails, checks);
        return 1;
    }
    std::printf("s5066_appa_test: all %d checks passed\n", checks);
    return 0;
}
