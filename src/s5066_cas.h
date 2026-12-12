// SPDX-License-Identifier: GPL-3.0-or-later
//
// STANAG 5066 Annex B channel access sublayer for s5066-node: the CAS-1 linking protocol
// without ALE (MX B-0091), which makes and breaks the physical link that ARQ data needs
// (MX B-0005: "a logical link between two nodes that share consistent ARQ state"). It wraps
// the DTS of src/s5066_arq.h and has the same calls, so the node and the tests drive one
// object. Like the DTS it has no sockets and no clock of its own.
//
// Edition 3 throughout: the 8-bit D_PDU family, PHYSICAL LINK REQUEST and ACCEPTED with the
// Ed4 bit clear (an Edition 4 caller reads that as "not Edition 4", MX B-0228), and no type 6
// BREAK REQUEST or clean close, which are never used with Edition 3 peers (MX B-0169, B-0240).
//
//   make    caller: PHYSICAL LINK REQUEST (type 1), repeated each link_wait_ms of quiet
//           channel until answered, link_tries sends or link_timeout_ms (MX B-0202 to
//           B-0204, B-0221 to B-0223). Called: PHYSICAL LINK ACCEPTED (type 2), every time,
//           also to a REQUEST on a link already made (MX B-0192, B-0211, B-0214).
//           On ACCEPTED the caller makes the connection and sends a FULL RESET CMD; ARQ data
//           flows after its ACK (MX B-0219, C-0795, C.7.4). This is what recovers a peer
//           that kept old ARQ state across our restart.
//   break   PHYSICAL LINK BREAK (type 4) and BREAK CONFIRM (type 5), with repeats
//           (MX B-0282 to B-0288). The caller breaks a link idle for link_idle_ms, reason 4
//           "No More Data" (MX B-0157); shutdown() breaks every link, reason 6 "Operator
//           request".
//   lost    a WARNING reason 1 from the peer (it has no connection: it restarted, or broke
//           the link) ends ours and, with data still queued, makes a new one (MX B-0092,
//           C-0578). D_CONNECTION_LOST from the DTS ends it too (MX B-0276, B-0277).
//   below   the channel under the physical link has gone (lower_link_lost: the ALE link it
//           rode has ended, at either end): the link is declared broken here and now, with
//           nothing on the air, its CAS C_PDUs not yet sent are withdrawn, and every ARQ C_PDU
//           for the peer is rejected, reason 3, since no channel reaches it. Annex B's break
//           protocol (B.3.2.2) needs the channel; with the channel gone there is no peer to
//           confirm. break_link() asks for a BREAK on a link made, with the reason given
//           (1, Higher-Layer-Request, when the station ends the ALE link).
//
// All CAS C_PDUs go in EXPEDITED-NON-ARQ-DATA (MX B-0191).

#pragma once

#include "s5066_arq.h"

#include <cstdio>
#include <map>
#include <set>
#include <string>
#include <vector>

namespace gale::s5066::cas {

using arq::Bytes;
using arq::Ms;
using arq::TimePoint;

struct Config {
    int link_wait_ms = 0;      // quiet-channel wait for an answer to REQUEST or BREAK; 0: ack_wait_ms (MX B-0203, B-0204, B-0283)
    // REQUEST sends without an answer before the link fails (MX B-0222, no value given). A try
    // needs the REQUEST and the ACCEPTED both through: at 30 % D_PDU loss 0.49, so 5 tries all
    // fail about 3.5 % of the time and 10 about 0.1 %. link_timeout_ms caps it in time.
    unsigned link_tries = 10;
    unsigned break_tries = 3;  // BREAK sends without an answer before the link is declared broken (MX B-0288)
    int link_idle_ms = 30000;  // the caller breaks a link with nothing in flight for this long; 0: never
};

struct Stats {
    uint64_t requests_sent = 0, accepts_sent = 0, rejects_sent = 0, breaks_sent = 0, confirms_sent = 0;
    uint64_t links_made = 0, links_failed = 0, links_broken = 0, links_lost = 0, warnings_acted = 0;
    uint64_t cas_rx_bad = 0;
    uint64_t crossed_kept = 0, crossed_withdrawn = 0;  // crossed calls: ours stood, ours withdrawn
};

enum class State { IDLE, CALLING, MADE, BREAKING };

inline const char* state_name(State s) {
    switch (s) {
        case State::IDLE: return "idle";
        case State::CALLING: return "calling";
        case State::MADE: return "made";
        case State::BREAKING: return "breaking";
    }
    return "?";
}

class Cas {
public:
    Cas(arq::Config dc, Config cc) : dts_(dc), cfg_(cc) {
        if (cfg_.link_wait_ms <= 0) cfg_.link_wait_ms = dc.ack_wait_ms;
        if (!cfg_.link_tries) cfg_.link_tries = 1;
        if (!cfg_.break_tries) cfg_.break_tries = 1;
    }
    explicit Cas(arq::Config dc) : Cas(dc, Config{}) {}

    const arq::Config& config() const { return dts_.config(); }
    const Config& cas_config() const { return cfg_; }
    const arq::Stats& stats() const { return dts_.stats(); }
    const Stats& cas_stats() const { return stats_; }
    const arq::Dts& dts() const { return dts_; }

    State state(uint32_t peer) const {
        auto it = links_.find(peer);
        return it == links_.end() ? State::IDLE : it->second.st;
    }
    bool breaking() const {
        for (const auto& [a, l] : links_)
            if (l.st == State::BREAKING) return true;
        return false;
    }

    // As arq::Dts::submit. An ARQ C_PDU for a peer with no link starts one (MX B-0196).
    uint64_t submit(uint32_t dst, Bytes cpdu, bool arq, bool in_order, TimePoint ttd, unsigned copies = 1) {
        const uint64_t h = dts_.submit(dst, std::move(cpdu), arq, in_order, ttd, copies);
        if (h && arq) {
            Link& l = links_[dst];
            if (l.st == State::IDLE) call(dst, l);
            else if (l.st == State::BREAKING) l.relink = true;
        }
        return h;
    }

    void on_carrier(bool on, TimePoint now) {
        dts_.on_carrier(on, now);
        for (auto& [a, l] : links_) l.wait.pause(on, now);
    }

    // As arq::Dts::on_burst_lost, for the REQUEST and BREAK waits too: a wait already running
    // when the carrier rose ends now. Only the modem back end calls it. Returns the waits ended.
    int on_burst_lost(TimePoint now) {
        int n = dts_.on_burst_lost(now);
        if (dts_.carrier()) return n;
        for (auto& [a, l] : links_) {
            if (l.waiting && l.wait.started <= dts_.carrier_since()) {
                l.wait.cut(now);
                ++n;
            }
        }
        return n;
    }

    void set_fixed_tx_mode(unsigned rate, bool long_il, TimePoint now) {
        dts_.set_fixed_tx_mode(rate, long_il, now);
    }

    void burst_quality(uint32_t addr, unsigned rate, std::optional<double> quality, bool failed) {
        dts_.burst_quality(addr, rate, quality, failed);
    }

    void on_frame(const dts::Dpdu& d, bool data_ok, TimePoint now) {
        dts_.on_frame(d, data_ok, now);
        pump(now);
    }

    // The REQUEST or BREAK placed in the transmission that has just ended now waits for its
    // answer (MX B-0203, B-0283).
    void on_tx_done(TimePoint now) {
        dts_.on_tx_done(now);
        for (auto& [a, l] : links_) {
            if (!l.placed) continue;
            l.placed = false;
            l.waiting = true;
            l.wait.start(now, Ms(cfg_.link_wait_ms));
            if (!l.first_sent) l.first_sent = now;
        }
        pump(now);
    }

    void tick(TimePoint now) {
        dts_.tick(now);
        pump(now);
        const bool carrier = dts_.carrier();
        for (auto& [a, l] : links_) {
            if (l.waiting && l.wait.expired(carrier, now)) {
                l.waiting = false;
                if (l.req_outstanding) {
                    const bool timed_out = l.first_sent && now - *l.first_sent >= Ms(dts_.config().link_timeout_ms);
                    if (l.tries >= cfg_.link_tries || timed_out) {
                        l.req_outstanding = false;
                        if (l.st == State::CALLING) fail(a, l, "no answer to PHYSICAL LINK REQUEST");
                    } else {
                        ++l.tries;
                        send(a, l, request(dts::CAS_LINK_REQUEST), true);
                    }
                } else if (l.st == State::BREAKING) {
                    if (l.tries >= cfg_.break_tries) {
                        broken(a, l, "no BREAK CONFIRM: declared broken");  // MX B-0288
                    } else {
                        ++l.tries;
                        send(a, l, brk(l.break_reason), true);
                    }
                }
            }
            // An idle link the caller made is broken, reason 4 "No More Data".
            if (l.st == State::MADE && l.caller && !l.req_outstanding && cfg_.link_idle_ms > 0 && dts_.idle(a)) {
                if (!l.idle_since) l.idle_since = now;
                else if (now - *l.idle_since >= Ms(cfg_.link_idle_ms)) start_break(a, l, 4);
            } else {
                l.idle_since.reset();
            }
        }
    }

    std::optional<TimePoint> next_deadline() const {
        auto t = dts_.next_deadline();
        auto take = [&](TimePoint x) {
            if (!t || x < *t) t = x;
        };
        for (const auto& [a, l] : links_) {
            if (l.waiting && !dts_.carrier()) take(l.wait.deadline);
            if (l.idle_since) take(*l.idle_since + Ms(cfg_.link_idle_ms));
        }
        return t;
    }

    bool transmitting() const { return dts_.transmitting(); }
    bool would_transmit(TimePoint now) const { return dts_.would_transmit(now); }

    // Channel access per peer, as arq::Dts (s5066-node with ALE).
    void set_gated(bool on) { dts_.set_gated(on); }
    void open(uint32_t a, bool on) { dts_.open(a, on); }
    std::set<uint32_t> held() const { return dts_.held(); }

    // Anything in hand with `a`: a D_PDU waiting to go to it (CAS ones included), or an answer
    // awaited from it (data, a reset, a REQUEST or a BREAK), or a C_PDU being reassembled.
    bool busy(uint32_t a) const {
        if (!dts_.idle(a) || dts_.has_to_send(a)) return true;
        auto it = links_.find(a);
        if (it == links_.end()) return false;
        const Link& l = it->second;
        return l.st == State::CALLING || l.st == State::BREAKING || l.req_outstanding || l.placed || l.waiting;
    }

    // As arq::Dts::discard, and a REQUEST or BREAK dropped waits for its answer from now, as
    // one sent would (MX B-0203, B-0283): its repeats and link_tries recover, or end, the link.
    size_t discard(uint32_t a, TimePoint now) {
        const size_t n = dts_.discard(a, now);
        sort_done();
        auto it = links_.find(a);
        if (it != links_.end() && it->second.placed) {
            Link& l = it->second;
            l.placed = false;
            l.waiting = true;
            l.wait.start(now, Ms(cfg_.link_wait_ms));
            if (!l.first_sent) l.first_sent = now;
        }
        pump(now);
        return n;
    }

    std::vector<Bytes> poll_transmission(TimePoint now) {
        auto frames = dts_.poll_transmission(now);
        pump(now);
        return frames;
    }

    std::vector<arq::Delivered> take_delivered() { return std::exchange(delivered_, {}); }
    std::vector<arq::Done> take_done() {
        sort_done();
        return std::exchange(done_, {});
    }
    // One line per link event, for the node's log.
    std::vector<uint8_t> take_ack_timeouts() { return dts_.take_ack_timeouts(); }
    std::vector<std::string> take_notes() { return std::exchange(notes_, {}); }

    // A PHYSICAL LINK BREAK on the link made to `peer`, with `reason` (Annex B B.3.1.5: 1,
    // Higher-Layer-Request), its wait and repeats as any BREAK's. False when no link is made.
    bool break_link(uint32_t peer, uint8_t reason) {
        auto it = links_.find(peer);
        if (it == links_.end() || it->second.st != State::MADE) return false;
        start_break(peer, it->second, reason);
        return true;
    }

    // The channel under the link to `peer` has gone (the module's comment, "below"): broken
    // here and now, nothing on the air. True when a link (made, calling or breaking) ended.
    bool lower_link_lost(uint32_t peer, const std::string& why) {
        for (auto it = mine_.begin(); it != mine_.end();) {
            if (it->second == peer) {
                dts_.cancel_expedited(it->first);
                it = mine_.erase(it);
            } else {
                ++it;
            }
        }
        for (auto it = others_.begin(); it != others_.end();) {
            if (it->second == peer) {
                dts_.cancel_expedited(it->first);
                it = others_.erase(it);
            } else {
                ++it;
            }
        }
        dts_.connection_terminated(peer, true);
        sort_done();
        auto it = links_.find(peer);
        if (it == links_.end()) return false;
        const bool was = it->second.st != State::IDLE;
        it->second = Link{};
        if (was) {
            ++stats_.links_broken;
            note(peer, "link broken locally: " + why);
        }
        return was;
    }

    // Break every link made, reason 6 "Operator request"; give up any being called. True
    // while a BREAK awaits its CONFIRM.
    bool shutdown() {
        for (auto& [a, l] : links_) {
            l.req_outstanding = false;
            if (l.st == State::MADE) start_break(a, l, 6);
            else if (l.st == State::CALLING) l.st = State::IDLE;
            l.relink = false;
        }
        return breaking();
    }

private:
    struct QuietTimer {
        TimePoint deadline{}, started{};
        Ms left{0};
        void start(TimePoint now, Ms ms) {
            left = ms;
            deadline = now + ms;
            started = now;
        }
        void pause(bool carrier_on, TimePoint now) {
            if (carrier_on) left = std::max(Ms(0), std::chrono::duration_cast<Ms>(deadline - now));
            else deadline = now + left;
        }
        void cut(TimePoint now) {  // the wait ends now (a lost burst)
            left = Ms(0);
            deadline = now;
        }
        bool expired(bool carrier, TimePoint now) const { return !carrier && now >= deadline; }
    };
    struct Link {
        State st = State::IDLE;
        bool caller = false;           // this node's REQUEST made the link
        bool req_outstanding = false;  // our REQUEST awaits ACCEPTED or REJECTED
        unsigned tries = 0;
        uint8_t break_reason = 0;
        bool relink = false;           // ARQ data arrived while breaking: call again after
        bool placed = false, waiting = false;
        QuietTimer wait;
        std::optional<TimePoint> first_sent, idle_since;
    };

    static dts::CasPdu request(uint8_t type) {
        dts::CasPdu c;
        c.type = type;  // Ed4, Short and LINK all clear (MX B-0121, B-0137, B-0139)
        return c;
    }
    static dts::CasPdu brk(uint8_t reason) {
        dts::CasPdu c;
        c.type = dts::CAS_LINK_BREAK;
        c.reason = reason;
        return c;
    }

    void note(uint32_t peer, const std::string& text) {
        char b[24];
        std::snprintf(b, sizeof b, "0x%07x: ", peer);
        notes_.push_back(b + text);
    }

    // Queue a CAS C_PDU. `answered`: a REQUEST or BREAK, whose wait starts once it is sent.
    void send(uint32_t peer, Link& l, const dts::CasPdu& c, bool answered) {
        const uint64_t h = dts_.submit_expedited(peer, dts::encode_cas(c));
        if (answered) mine_[h] = peer;
        else others_[h] = peer;
        (void)l;
        switch (c.type) {
            case dts::CAS_LINK_REQUEST: ++stats_.requests_sent; break;
            case dts::CAS_LINK_ACCEPTED: ++stats_.accepts_sent; break;
            case dts::CAS_LINK_REJECTED: ++stats_.rejects_sent; break;
            case dts::CAS_LINK_BREAK: ++stats_.breaks_sent; break;
            case dts::CAS_LINK_BREAK_CONFIRM: ++stats_.confirms_sent; break;
        }
    }

    void call(uint32_t peer, Link& l) {
        l.st = State::CALLING;
        l.req_outstanding = true;
        l.tries = 1;
        l.first_sent.reset();
        l.waiting = l.placed = false;
        note(peer, "calling: PHYSICAL LINK REQUEST");
        send(peer, l, request(dts::CAS_LINK_REQUEST), true);
    }

    // The link could not be made: every ARQ C_PDU for the peer is rejected, reason 3
    // (MX B-0220, B-0223; the SIS maps it to "destination node not responding").
    void fail(uint32_t peer, Link& l, const char* why) {
        ++stats_.links_failed;
        l.st = State::IDLE;
        l.waiting = l.placed = false;
        dts_.connection_terminated(peer, true);
        note(peer, std::string("link failed: ") + why);
    }

    void start_break(uint32_t peer, Link& l, uint8_t reason) {
        l.st = State::BREAKING;
        l.req_outstanding = false;
        l.tries = 1;
        l.break_reason = reason;
        l.waiting = l.placed = false;
        l.idle_since.reset();
        dts_.hold(peer);
        char b[64];
        std::snprintf(b, sizeof b, "breaking: PHYSICAL LINK BREAK, reason %u", reason);
        note(peer, b);
        send(peer, l, brk(reason), true);
    }

    // The link is gone (MX B-0284 to B-0288): D_CONNECTION_TERMINATED to the DTS. With ARQ
    // data still queued for the peer, call again at once.
    void broken(uint32_t peer, Link& l, const std::string& why) {
        ++stats_.links_broken;
        dts_.connection_terminated(peer, false);
        l.st = State::IDLE;
        l.caller = l.req_outstanding = l.waiting = l.placed = false;
        l.idle_since.reset();
        note(peer, "link broken: " + why);
        const bool again = l.relink || dts_.has_arq_work(peer);
        l.relink = false;
        if (again) call(peer, l);
    }

    // Once per link: the DTS is told of the connection once, and only the caller resets it.
    void made(uint32_t peer, Link& l, bool as_caller) {
        if (l.st == State::MADE) return;
        ++stats_.links_made;
        l.st = State::MADE;
        l.caller = as_caller;
        l.idle_since.reset();
        dts_.connection_made(peer, as_caller);
        note(peer, as_caller ? "link made (caller): FULL RESET CMD" : "link made (called): PHYSICAL LINK ACCEPTED");
    }

    // Crossed calls: our own REQUEST is taken back. One not yet in a transmission is removed
    // from the DTS; one already sent reaches the peer, which keeps its own call and ignores it.
    void withdraw(uint32_t peer, Link& l) {
        for (auto it = mine_.begin(); it != mine_.end();) {
            if (it->second == peer && dts_.cancel_expedited(it->first)) it = mine_.erase(it);
            else ++it;
        }
        l.req_outstanding = false;
        l.waiting = l.placed = false;
        l.st = State::IDLE;
    }

    void on_cas(uint32_t peer, const Bytes& c) {
        std::string err;
        auto p = dts::decode_cas(c, &err);
        if (!p) {
            ++stats_.cas_rx_bad;  // MX B-0305: discarded, no answer
            note(peer, "C_PDU discarded: " + err);
            return;
        }
        Link& l = links_[peer];
        switch (p->type) {
            case dts::CAS_LINK_REQUEST: {
                if (p->link) {  // hard links are not supported: reason 5 (MX B-0128)
                    dts::CasPdu r;
                    r.type = dts::CAS_LINK_REJECTED;
                    r.reason = 5;
                    send(peer, l, r, false);
                    note(peer, "PHYSICAL LINK REQUEST with LINK set: REJECTED, reason 5");
                    return;
                }
                if (l.st == State::CALLING && l.req_outstanding) {
                    // Crossed calls: a REQUEST from the node we are calling. Annex B does not
                    // say what to do (Ed4 B.7.2.1, pp. B-26 to B-28: the M0LTE conformance matrix,
                    // row B-0405, "NOT STATED"). A fixed tie-break, so that one link with one
                    // caller is made and only that caller resets it: the node with the lower
                    // address keeps its call and does not answer; the higher withdraws its own
                    // REQUEST and answers ACCEPTED (docs/s5066-node.md, "Crossed requests").
                    if (dts_.config().address < peer) {
                        ++stats_.crossed_kept;
                        note(peer, "crossed PHYSICAL LINK REQUEST: our address is lower; our call stands");
                        return;
                    }
                    ++stats_.crossed_withdrawn;
                    withdraw(peer, l);
                    note(peer, "crossed PHYSICAL LINK REQUEST: our address is higher; our call withdrawn");
                }
                send(peer, l, request(dts::CAS_LINK_ACCEPTED), false);
                if (l.st == State::MADE) {
                    dts_.new_reset_sequence(peer);
                    note(peer, "PHYSICAL LINK REQUEST on a link made: ACCEPTED again");  // MX B-0214
                    return;
                }
                if (l.st == State::BREAKING) {  // the peer wants a link: our break is moot
                    dts_.connection_terminated(peer, false);
                    l.st = State::IDLE;
                    l.waiting = l.placed = false;
                }
                made(peer, l, false);
                return;
            }
            case dts::CAS_LINK_ACCEPTED:
                if (!l.req_outstanding) return;  // an answer to a REQUEST already answered
                l.req_outstanding = false;
                l.waiting = l.placed = false;
                if (l.st == State::MADE) {  // made already, as called: one link, one reset
                    note(peer, "PHYSICAL LINK ACCEPTED on a link made: the link stands as it is");
                    return;
                }
                made(peer, l, true);
                return;
            case dts::CAS_LINK_REJECTED:
                if (!l.req_outstanding) return;
                l.req_outstanding = false;
                if (l.st == State::CALLING) {
                    char b[48];
                    std::snprintf(b, sizeof b, "PHYSICAL LINK REJECTED, reason %u", p->reason);
                    fail(peer, l, b);
                }
                return;
            case dts::CAS_LINK_BREAK: {
                send(peer, l, request(dts::CAS_LINK_BREAK_CONFIRM), false);  // MX B-0159, B-0284
                if (l.st == State::IDLE) return;
                char b[48];
                std::snprintf(b, sizeof b, "PHYSICAL LINK BREAK from peer, reason %u", p->reason);
                broken(peer, l, b);
                return;
            }
            case dts::CAS_LINK_BREAK_CONFIRM:
                if (l.st == State::BREAKING) broken(peer, l, "BREAK CONFIRM");  // MX B-0286
                return;
        }
    }

    void pump(TimePoint now) {
        (void)now;
        sort_done();
        for (auto& d : dts_.take_delivered()) {
            if (d.expedited) on_cas(d.src, d.cpdu);
            else delivered_.push_back(std::move(d));
        }
        for (const auto& e : dts_.take_events()) {
            Link& l = links_[e.peer];
            if (e.kind == arq::Event::CONNECTION_LOST) {
                ++stats_.links_lost;
                l.st = State::IDLE;
                l.caller = l.req_outstanding = l.waiting = l.placed = false;
                note(e.peer, "link lost: no answer for link_timeout_ms");
                continue;
            }
            char b[80];
            std::snprintf(b, sizeof b, "WARNING from peer, reason %u, D_PDU type %u", e.reason, e.frame_type);
            if (e.reason != 1 || l.st != State::MADE) {
                note(e.peer, std::string(b) + ": ignored");
                continue;
            }
            ++stats_.warnings_acted;
            broken(e.peer, l, std::string(b) + " (peer has no connection)");
        }
        sort_done();
    }

    // Results from the DTS: those of our own C_PDUs mark them sent; the rest are the caller's.
    void sort_done() {
        for (auto& d : dts_.take_done()) {
            auto it = mine_.find(d.handle);
            if (it != mine_.end()) {
                links_[it->second].placed = true;
                mine_.erase(it);
            } else if (!others_.erase(d.handle)) {
                done_.push_back(d);
            }
        }
    }

    arq::Dts dts_;
    Config cfg_;
    Stats stats_;
    std::map<uint32_t, Link> links_;
    std::map<uint64_t, uint32_t> mine_;  // REQUEST and BREAK handles, by peer
    std::map<uint64_t, uint32_t> others_;  // ACCEPTED, REJECTED, BREAK CONFIRM handles, by peer
    std::vector<arq::Delivered> delivered_;
    std::vector<arq::Done> done_;
    std::vector<std::string> notes_;
};

}  // namespace gale::s5066::cas
