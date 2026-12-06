// SPDX-License-Identifier: GPL-3.0-or-later
//
// MIL-STD-188-110D Appendix A, the TCP data socket (A.5.1), seen from the DTE: the s5066-node
// drives a modem through it (docs/s5066-node.md, "The modem back end"). No socket and no clock
// here: the node feeds the bytes it reads and the time, and sends what take_output() returns.
//
// Every layout and rule cites the appendix: MIL-STD-188-110D, Appendix A, as held in the modem
// repo (pennington_m110a_demod docs/standards/MIL-STD-188-110D.pdf, printed pages 41-78). The
// pages cited here were read from the PDF, the scanned ones as images: Figures A-1 to A-9,
// Tables A-I to A-VI, A.5.1.2.1 to A.5.1.2.5, A.5.3.
//
// Only the TCP data socket is used. The UDP data socket (A.5.2) adds an RS erasure code for a
// lossy LAN, which a node on the modem's own host does not need.
#ifndef GALE_S5066_APPA_H
#define GALE_S5066_APPA_H

#include <algorithm>
#include <chrono>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <optional>
#include <string>
#include <vector>

namespace gale::appa {

using Bytes = std::vector<uint8_t>;
using Clock = std::chrono::steady_clock;
using TimePoint = Clock::time_point;
using Ms = std::chrono::milliseconds;

// ---------------------------------------------------------------- packets (A.5.1.1)

constexpr uint8_t PREAMBLE[3] = {0x49, 0x50, 0x55};  // A.5.1.1.1, Figure A-2
constexpr size_t HEADER = 8;                          // preamble 3, type 1, size 2, CRC 2
constexpr size_t MAX_PAYLOAD = 4086;                  // A.5.1.1, Figure A-1
constexpr size_t MAX_DATA = 4072;                     // A.5.1.1.5: 4086 - 14
constexpr uint8_t VERSION = 12;                       // A.5.1.1.2

enum Type : uint8_t { DATA = 0x00, CONNECT = 0x01, CONNECT_ACK = 0x02, ERROR = 0xFF };  // Table A-I

enum Cmd : uint8_t {  // Table A-II
    DATA_TRANSFER = 0x00,
    TRANSMIT_ARM = 0x01,
    TRANSMIT_START = 0x02,
    REQUEST_TX_STATUS = 0x03,
    TX_DATA_NAK = 0x04,
    TX_STATUS = 0x05,
    ABORT_RECEPTION = 0x06,
    CARRIER_DETECT = 0x08,
    TRANSMIT_SETUP = 0x09,
    INITIAL_SETUP = 0x0A,
    CONNECTION_PROBE = 0x0B,
};

enum Order : uint8_t { FIRST_ONLY = 1, FIRST_AND_LAST = 2, CONTINUATION = 3, LAST = 4 };  // Table A-III

enum TxState : uint8_t {  // Table A-V
    FLUSHED = 1,
    ARMED_NOT_READY = 2,
    ARMED_READY = 3,
    STARTED = 4,
    DRAINING_OK = 5,
    DRAINING_FORCED = 6,
};

// A.5.3: x^16 + x^15 + x^12 + x^11 + x^8 + x^6 + x^3 + 1, register 0, least significant bit of
// each byte first, sent most significant byte first. The polynomial and the register rule are
// those of the STANAG 5066 D_PDU header CRC (0x19949, reflected 0x9299; src/s5066_dts.h); only
// the byte order on the wire differs.
inline uint16_t crc16(const uint8_t* p, size_t n) {
    uint16_t crc = 0;
    while (n--) {
        crc ^= *p++;
        for (int i = 0; i < 8; ++i) crc = (crc & 1) ? uint16_t((crc >> 1) ^ 0x9299) : uint16_t(crc >> 1);
    }
    return crc;
}

inline void put16(Bytes& b, uint32_t v) {
    b.push_back(uint8_t(v >> 8));
    b.push_back(uint8_t(v));
}
inline void put32(Bytes& b, uint32_t v) {
    put16(b, v >> 16);
    put16(b, v & 0xFFFF);
}
inline uint32_t get16(const uint8_t* p) { return uint32_t(p[0]) << 8 | p[1]; }
inline uint32_t get32(const uint8_t* p) { return get16(p) << 16 | get16(p + 2); }

// Figure A-1, A-2: header, then the payload and its CRC when the payload is not empty
// (A.5.1.1.3). Payloads over MAX_PAYLOAD are the caller's error: an empty result.
inline Bytes packet(uint8_t type, const Bytes& payload) {
    if (payload.size() > MAX_PAYLOAD) return {};
    Bytes b(PREAMBLE, PREAMBLE + 3);
    b.push_back(type);
    put16(b, uint32_t(payload.size()));
    put16(b, crc16(b.data(), 6));  // over the 6 preceding header bytes (A.5.1.1.1)
    if (!payload.empty()) {
        b.insert(b.end(), payload.begin(), payload.end());
        put16(b, crc16(payload.data(), payload.size()));
    }
    return b;
}

// Figure A-3. The packet ID is a 12-byte counter, most significant byte first (A.5.1.1.5.2
// asks only that it be unique).
inline Bytes data_transfer(uint8_t order, uint64_t id, const uint8_t* d, size_t n) {
    Bytes p{DATA_TRANSFER, order};
    for (int i = 11; i >= 0; --i) p.push_back(i < 8 ? uint8_t(id >> (8 * i)) : 0);
    p.insert(p.end(), d, d + n);
    return packet(DATA, p);
}

struct Packet {
    uint8_t type = 0;
    Bytes payload;
};

// Finds packets in the byte stream. A packet that fails either CRC is dropped silently
// (A.5.1.2.3); the search goes on one byte later.
class Parser {
public:
    void feed(const uint8_t* p, size_t n) { buf_.insert(buf_.end(), p, p + n); }
    std::optional<Packet> next() {
        for (;;) {
            size_t i = 0;
            while (i + 3 <= buf_.size() && std::memcmp(&buf_[i], PREAMBLE, 3) != 0) ++i;
            if (i + 3 > buf_.size()) i = buf_.size() > 2 ? buf_.size() - 2 : 0;
            skipped_ += i;
            buf_.erase(buf_.begin(), buf_.begin() + long(i));
            if (buf_.size() < HEADER) return std::nullopt;
            const size_t len = get16(&buf_[4]);
            if (crc16(buf_.data(), 6) != get16(&buf_[6]) || len > MAX_PAYLOAD) {
                drop1();
                continue;
            }
            const size_t total = HEADER + (len ? len + 2 : 0);
            if (buf_.size() < total) return std::nullopt;
            if (len && crc16(&buf_[HEADER], len) != get16(&buf_[HEADER + len])) {
                drop1();
                continue;
            }
            Packet pk;
            pk.type = buf_[3];
            pk.payload.assign(buf_.begin() + HEADER, buf_.begin() + long(HEADER + len));
            buf_.erase(buf_.begin(), buf_.begin() + long(total));
            return pk;
        }
    }
    size_t crc_drops() const { return crc_drops_; }
    size_t skipped() const { return skipped_; }
    void reset() { buf_.clear(); }

private:
    void drop1() {
        ++crc_drops_;
        ++skipped_;
        buf_.erase(buf_.begin());
    }
    Bytes buf_;
    size_t crc_drops_ = 0, skipped_ = 0;
};

// ---------------------------------------------------------------- the DTE (A.5.1.2)

struct Event {
    enum Kind {
        ESTABLISHED,  // the initial connection is complete (A.5.1.2.1); rate, bf, rtt_ms set
        CARRIER_ON,   // Carrier Detect, CARRIER DETECTED (Table A-VI); rate, bf set
        RX_DATA,      // received over-the-air bytes (Data Transfer from the modem)
        CARRIER_OFF,  // Carrier Detect, NO CARRIER
        TX_DONE,      // our transmission went STARTED or DRAINING, then FLUSHED (Figure A-9)
        TX_FAILED,    // our transmission was refused (Tx_Data_NAK); the connection is closed
        CLOSE,        // close the TCP connection: why says what happened
    } kind;
    Bytes data;
    uint32_t rate = 0, bf = 0, rtt_ms = 0;
    std::string why;
};

class Dte {
public:
    // The TCP connection is up: our CONNECT goes first (A.5.1.2.1).
    void connected(TimePoint now) {
        *this = Dte();
        phase_ = Phase::CONNECTING;
        deadline_ = now + Ms(3000);
        send(packet(CONNECT, {VERSION}), now);
    }

    void feed(const uint8_t* p, size_t n, TimePoint now) {
        rd_.feed(p, n);
        while (phase_ != Phase::CLOSED) {
            auto pk = rd_.next();
            if (!pk) break;
            on_packet(*pk, now);
        }
    }

    // Keep-alive (A.5.1.2.2), the handshake and inactivity limits, and a TRANSMIT_START that
    // did not take (A.5.1.2.5 step 7).
    void tick(TimePoint now) {
        if (phase_ == Phase::CLOSED || phase_ == Phase::IDLE_SOCKET) return;
        if (phase_ != Phase::UP) {
            if (now >= deadline_) close("initial connection not completed in time (A.5.1.2.1)");
            return;
        }
        if (now - last_rx_data_ >= Ms(30000)) return close("30 s without a DATA packet from the modem (A.5.1.2.2)");
        if (tx_ == Tx::STARTING && now >= start_retry_) {
            send(packet(DATA, {TRANSMIT_START}), now);
            start_retry_ = now + Ms(500);
        }
        if (tx_ != Tx::IDLE && now >= tx_deadline_) return close("transmission not finished in time");
        if (now - last_tx_ >= Ms(2000)) send(packet(DATA, {}), now);  // keep-alive
    }

    std::optional<TimePoint> next_deadline() const {
        if (phase_ == Phase::CLOSED || phase_ == Phase::IDLE_SOCKET) return std::nullopt;
        if (phase_ != Phase::UP) return deadline_;
        TimePoint t = last_tx_ + Ms(2000);
        if (last_rx_data_ + Ms(30000) < t) t = last_rx_data_ + Ms(30000);
        if (tx_ == Tx::STARTING && start_retry_ < t) t = start_retry_;
        if (tx_ != Tx::IDLE && tx_deadline_ < t) t = tx_deadline_;
        return t;
    }

    bool up() const { return phase_ == Phase::UP; }
    // A transmission can be handed over: connected, the modem FLUSHED (Figure A-9 step 1), and
    // none of ours under way.
    bool ready() const { return phase_ == Phase::UP && tx_ == Tx::IDLE && modem_tx_ == FLUSHED; }
    bool transmitting() const { return tx_ != Tx::IDLE; }
    uint32_t tx_rate() const { return tx_rate_; }
    uint32_t tx_bf() const { return tx_bf_; }

    // One over-the-air transmission (A.5.1.2.5): TRANSMIT_ARM now; the data and TRANSMIT_START
    // once the modem reports QUEUES ARMED AND PORT READY.
    bool transmit(const Bytes& data, TimePoint now) {
        if (!ready() || data.empty()) return false;
        txdata_ = data;
        tx_ = Tx::ARMING;
        // A generous bound: the air time at the modem's rate, three times over, plus a minute.
        const uint64_t air_ms = tx_rate_ ? uint64_t(data.size()) * 8000 / tx_rate_ : 0;
        tx_deadline_ = now + Ms(60000 + 3 * air_ms);
        send(packet(DATA, {TRANSMIT_ARM}), now);
        return true;
    }

    Bytes take_output() {
        Bytes o;
        o.swap(out_);
        return o;
    }
    std::vector<Event> take_events() {
        std::vector<Event> e;
        e.swap(events_);
        return e;
    }
    void lost() { phase_ = Phase::IDLE_SOCKET; }  // the socket closed under us
    size_t crc_drops() const { return rd_.crc_drops(); }
    uint64_t nacks() const { return nacks_; }

private:
    enum class Phase { IDLE_SOCKET, CONNECTING, PROBE, SETUP, UP, CLOSED };
    enum class Tx { IDLE, ARMING, STARTING, ACTIVE };

    void send(const Bytes& b, TimePoint now) {
        out_.insert(out_.end(), b.begin(), b.end());
        last_tx_ = now;
    }

    void close(const std::string& why, bool error_packet = false) {
        if (phase_ == Phase::CLOSED) return;
        if (error_packet) {  // A.5.1.2.3: ERROR, then close
            const Bytes e = packet(ERROR, {});
            out_.insert(out_.end(), e.begin(), e.end());
        }
        phase_ = Phase::CLOSED;
        if (tx_ != Tx::IDLE) events_.push_back({Event::TX_FAILED, {}, 0, 0, 0, why});
        tx_ = Tx::IDLE;
        if (carrier_) events_.push_back({Event::CARRIER_OFF, {}, 0, 0, 0, ""});
        carrier_ = false;
        events_.push_back({Event::CLOSE, {}, 0, 0, 0, why});
    }

    void on_packet(const Packet& pk, TimePoint now) {
        if (pk.type == ERROR) return close("ERROR packet from the modem");
        if (phase_ == Phase::CONNECTING) {
            if (pk.type == CONNECT || pk.type == CONNECT_ACK) {
                if (pk.payload.size() != 1 || pk.payload[0] != VERSION)
                    return close("modem's version is not 12 (A.5.1.1.2)");
                if (pk.type == CONNECT) {
                    got_connect_ = true;
                    send(packet(CONNECT_ACK, {VERSION}), now);
                } else {
                    got_ack_ = true;
                }
                if (got_connect_ && got_ack_) {
                    phase_ = Phase::PROBE;
                    deadline_ = now + Ms(10000);
                }
                return;
            }
            if (pk.type == DATA && pk.payload.empty()) return;
            return close("payload before the initial connection (A.5.1.2.3)", true);
        }
        if (pk.type != DATA) return close("CONNECT after the initial connection (A.5.1.2.3)", true);
        if (phase_ == Phase::UP) last_rx_data_ = now;  // A.5.1.2.2: any DATA packet
        if (pk.payload.empty()) return;                // keep-alive
        const Bytes& p = pk.payload;
        switch (p[0]) {
            case CONNECTION_PROBE:
                // The DTE answers at once (A.5.1.2.1). We never send one of our own, so an
                // answer cannot start an exchange that does not end.
                if (p.size() != 1) break;
                send(packet(DATA, {CONNECTION_PROBE}), now);
                if (phase_ == Phase::PROBE) phase_ = Phase::SETUP;
                return;
            case INITIAL_SETUP:  // Figure A-8: command, RTT 4, latencies 4 + 4, sync, 4 async
                if (p.size() != 18) break;
                rtt_ms_ = get32(&p[1]);
                got_setup_ |= 1;
                return check_up(now);
            case TRANSMIT_SETUP:  // Figure A-7
                if (p.size() != 9) break;
                tx_rate_ = get32(&p[1]);
                tx_bf_ = get32(&p[5]);
                got_setup_ |= 2;
                return check_up(now);
            case TX_STATUS:  // Figure A-5
                if (p.size() != 18) break;
                got_setup_ |= 4;
                on_status(p[1], get32(&p[2]), now);
                return check_up(now);
            case CARRIER_DETECT:  // Figure A-6, Table A-VI
                if (p.size() != 10) break;
                got_setup_ |= 8;
                on_carrier(p[1] != 0, get32(&p[2]), get32(&p[6]));
                return check_up(now);
            case DATA_TRANSFER:  // Figure A-3, from the modem: received over-the-air bytes
                if (p.size() < 14 || p[1] < FIRST_ONLY || p[1] > LAST) break;
                if (p.size() > 14) events_.push_back({Event::RX_DATA, Bytes(p.begin() + 14, p.end()), 0, 0, 0, ""});
                return;
            case TX_DATA_NAK:  // Figure A-4: our data was refused, so the modem's transmit
                               // state is not ours to know; a new connection resets it
                               // (Figure A-9, Disconnect).
                if (p.size() != 14) break;
                ++nacks_;
                return close("Tx_Data_NAK, cause " + std::to_string(p[1]) + " (Table A-IV)");
            default:
                break;
        }
        close("unexpected or malformed payload command " + std::to_string(p[0]) + " (A.5.1.2.3)", true);
    }

    // A.5.1.2.1: after the probe, Initial Setup, Transmit Setup, Tx Status and Carrier Detect.
    void check_up(TimePoint now) {
        if (phase_ != Phase::SETUP || got_setup_ != 15) return;
        phase_ = Phase::UP;
        last_rx_data_ = now;
        events_.push_back({Event::ESTABLISHED, {}, tx_rate_, tx_bf_, rtt_ms_, ""});
    }

    void on_carrier(bool on, uint32_t rate, uint32_t bf) {
        if (phase_ != Phase::UP && !on) return;  // item 4 of the set-up: idle receiver
        if (on == carrier_) return;
        carrier_ = on;
        events_.push_back({on ? Event::CARRIER_ON : Event::CARRIER_OFF, {}, rate, bf, 0, ""});
    }

    void on_status(uint8_t state, uint32_t space, TimePoint now) {
        modem_tx_ = state;
        switch (tx_) {
            case Tx::IDLE:
                return;
            case Tx::ARMING:
                // Step 3: armed and ready. NOT READY (a receiver-master modem busy receiving)
                // waits for READY; anything else is an answer to an ARM the modem did not take,
                // so arm again (step 3, "otherwise, repeat from step 1").
                if (state == ARMED_READY) {
                    if (space < txdata_.size()) {
                        // Step 10 would block the socket; the transmissions this node makes
                        // are far smaller than a modem queue, so this is not expected.
                        return close("modem transmit queue smaller than one transmission");
                    }
                    send_data(now);
                    tx_ = Tx::STARTING;
                    start_retry_ = now + Ms(500);
                    send(packet(DATA, {TRANSMIT_START}), now);  // step 5
                } else if (state == FLUSHED) {
                    send(packet(DATA, {TRANSMIT_ARM}), now);
                }
                return;
            case Tx::STARTING:
            case Tx::ACTIVE:
                if (state == STARTED || state == DRAINING_OK || state == DRAINING_FORCED) {
                    tx_ = Tx::ACTIVE;  // steps 6, 12
                } else if (state == FLUSHED && tx_ == Tx::ACTIVE) {
                    tx_ = Tx::IDLE;  // step 13
                    txdata_.clear();
                    events_.push_back({Event::TX_DONE, {}, 0, 0, 0, ""});
                }
                return;
        }
    }

    // Step 4: the pre-fill. The whole transmission goes at once: FIRST AND LAST when it fits
    // one packet, else FIRST ONLY, CONTINUATION and LAST (Table A-III).
    void send_data(TimePoint now) {
        const size_t n = txdata_.size();
        for (size_t off = 0; off < n; off += MAX_DATA) {
            const size_t len = std::min(MAX_DATA, n - off);
            const bool first = off == 0, last = off + len >= n;
            const uint8_t order = first && last ? FIRST_AND_LAST : first ? FIRST_ONLY : last ? LAST : CONTINUATION;
            send(data_transfer(order, ++packet_id_, txdata_.data() + off, len), now);
        }
    }

    Phase phase_ = Phase::IDLE_SOCKET;
    Tx tx_ = Tx::IDLE;
    Parser rd_;
    Bytes out_, txdata_;
    std::vector<Event> events_;
    TimePoint deadline_{}, last_tx_{}, last_rx_data_{}, start_retry_{}, tx_deadline_{};
    bool got_connect_ = false, got_ack_ = false, carrier_ = false;
    unsigned got_setup_ = 0;
    uint8_t modem_tx_ = 0;
    uint32_t tx_rate_ = 0, tx_bf_ = 0, rtt_ms_ = 0;
    uint64_t packet_id_ = 0, nacks_ = 0;
};

}  // namespace gale::appa

#endif
