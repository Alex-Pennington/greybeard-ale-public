// SPDX-License-Identifier: GPL-3.0-or-later
//
// STANAG 5066 Annex C data transfer sublayer (DTS) for s5066-node: selective-repeat ARQ
// with the Edition 3 D_PDU family (8-bit sequence numbers: DATA-ONLY, ACK-ONLY, DATA-ACK,
// RESET/WIN-RESYNC), non-ARQ delivery (NON-ARQ-DATA, and EXPEDITED-NON-ARQ-DATA for the
// CAS), WARNING, C_PDU segmentation and reassembly. No sockets and no clock of its own: the
// caller passes the time in, so it can be driven by tests as well as by the node.
// docs/s5066-node.md describes the protocol choices; the rule each part follows is cited as
// an MX row (M0LTE__s5066-conformance/matrix/C.tsv, paraphrasing Edition 4 with section and
// page) or a line of the sources named in src/s5066_dts.h.
//
// ARQ runs per peer, and only on a connection: src/s5066_cas.h makes the physical link
// (Annex B CAS-1) and tells the DTS with connection_made() and connection_terminated(), the
// D_CONNECTION_MADE and D_CONNECTION_TERMINATED of MX C-0041. Without one, ARQ C_PDUs wait in
// the queue and ARQ D_PDUs from the peer draw a WARNING (MX C-0578 to C-0581).
//
// The channel is half duplex. The caller reports carrier (a transmission from another node
// is arriving), each D_PDU received, and the end of each of our own transmissions; it asks
// poll_transmission() whether to start one. One transmission is a list of D_PDUs sent back
// to back.

#pragma once

#include "s5066_dts.h"
#include "s5066_drc.h"

#include <algorithm>
#include <chrono>
#include <cstdint>
#include <deque>
#include <map>
#include <optional>
#include <set>
#include <utility>
#include <vector>

namespace gale::s5066::arq {

using Clock = std::chrono::steady_clock;
using TimePoint = Clock::time_point;
using Ms = std::chrono::milliseconds;
using dts::Bytes;

// STANAG 5066 Annex C v1.2, C.3.2.3 End Of Transmission (EOT):
// "The 8-bit EOT field shall (1) provide an approximation of the time remaining in the
// current transmission interval specified by the transmitting node."
// "The number in this field shall (2) be a binary number expressing the number of half
// (1/2) second intervals remaining in the current transmission from the beginning of the
// current D_PDU including sync bytes."
// 8 bits of half-seconds: at most 255 x 0.5 s = 127.5 s.
// "... within the maximum EOT value of 127.5 seconds ..."
constexpr int EOT_MAX_MS = 127500;

struct Config {
    uint32_t address = 0;          // this node, at most dts::MAX_UNICAST
    size_t max_segment = 200;      // bytes of C_PDU per D_PDU, 1 to 1023 (MX C-0503, C-0520)
    unsigned max_window = 128;     // D_PDUs outstanding per peer, 1 to 128 (MX C-0771 to C-0774)
    int ack_wait_ms = 3000;        // quiet-channel wait for an acknowledgement (MX C-1120)
    int ack_wait_tx_pct = 0;       // added to that wait: this % of our last transmission's length,
                                   // hand-over to end (a far modem that decodes a burst only after
                                   // it ends answers later the longer the burst: docs/s5066-node.md)
    int link_timeout_ms = 60000;   // no answer for this long while one is awaited: link lost (MX C-1250)
    unsigned ack_repeats = 2;      // acknowledgement copies per transmission (MX C-0214)
    unsigned data_rate_bps = 600;  // the channel's user data rate, for EOT and the length limit
    int max_tx_ms = EOT_MAX_MS;    // longest transmission (MX C-0106, C-0784)
    bool drc_enabled = false;
    unsigned drc_retries = 3; // §C.6.4.2
    int rx_guard_ms = 0;           // wait after the channel goes quiet before transmitting
    int nonarq_hold_s = 10;        // reception window margin for NON-ARQ-DATA (MX C-1077)
};

struct Delivered {
    uint32_t src = 0;
    Bytes cpdu;
    bool arq = false;
    bool expedited = false;  // came in EXPEDITED-NON-ARQ-DATA: a CAS C_PDU
};

// The end of a submitted C_PDU. ARQ: ok once every segment is acknowledged (MX C-1130), or a
// reason: 1 its time to die passed (MX C-0859, C-1124), 3 the connection ended or the link
// was lost before it was (MX C-1250, C-0826, C-1251). Non-ARQ: ok once its last copy is
// sent, or reason 1.
struct Done {
    uint64_t handle = 0;
    bool ok = false;
    uint8_t reason = 0;
};

// What the DTS tells the CAS (MX C-0041): the link was lost (D_CONNECTION_LOST, MX C-0739),
// or a WARNING arrived (D_WARNING_RECEIVED, MX C-0589).
struct Event {
    enum Kind { CONNECTION_LOST, WARNING_RECEIVED } kind;
    uint32_t peer = 0;
    uint8_t reason = 0, frame_type = 0;  // WARNING only
};

struct Stats {
    uint64_t transmissions = 0, frames_sent = 0, bytes_sent = 0;
    uint64_t data_new = 0, data_retx = 0, ack_only = 0, data_ack = 0, nonarq_sent = 0, drop_sent = 0;
    uint64_t expedited_sent = 0, warnings_sent = 0, reset_cmds_sent = 0, reset_acks_sent = 0;
    uint64_t frames_rx = 0, rx_bad_data = 0, rx_not_for_us = 0, rx_dup = 0, rx_out_of_window = 0;
    uint64_t rx_unconnected = 0, rx_during_reset = 0, warnings_rx = 0, resync_ignored = 0;
    uint64_t ack_timeouts = 0, links_lost = 0, full_resets = 0;
    uint64_t discarded = 0;  // D_PDUs dropped unsent: no channel access to the peer (discard())
};

class Dts {
public:
    explicit Dts(Config c) : cfg_(c), rng_(c.address * 2654435761u + 1) {
        cfg_.max_window = std::clamp(cfg_.max_window, 1u, 128u);
        cfg_.max_segment = std::clamp<size_t>(cfg_.max_segment, 1, dts::MAX_SEGMENT);
        if (!cfg_.ack_repeats) cfg_.ack_repeats = 1;
    }

    const Config& config() const { return cfg_; }
    const Stats& stats() const { return stats_; }

    // Queue a C_PDU for dst. ARQ: segments of at most max_segment bytes with consecutive
    // sequence numbers (MX C-0505 to C-0510), sent once a connection to dst exists. Non-ARQ:
    // sent `copies` times (MX A-0081), connection or not (MX C-0575). The C_PDU is dropped
    // and rejected with reason 1 when ttd passes first (MX C-0857, C-0859). Returns 0 when it
    // can never be sent (more segments than the window).
    uint64_t submit(uint32_t dst, Bytes cpdu, bool arq, bool in_order, TimePoint ttd,
                    unsigned copies = 1) {
        if (arq) {
            const size_t segment = arq_segment(dst);
            if (cpdu.size() > segment * cfg_.max_window) return 0;
        }
        if (!arq && cpdu.size() > 0xFFFF) return 0;
        Cpdu c;
        c.handle = ++next_handle_;
        c.data = std::move(cpdu);
        c.in_order = in_order;
        c.ttd = ttd;
        c.copies = std::max(1u, copies);
        if (arq) peer(dst).queue.push_back(std::move(c));
        else nonarq_.push_back({dst, std::move(c)});
        return next_handle_;
    }

    // A C_PDU for the CAS, sent once in EXPEDITED-NON-ARQ-DATA (MX B-0191), ahead of all
    // other data in the next transmission. Its own C_PDU ID space (MX C-0359).
    uint64_t submit_expedited(uint32_t dst, Bytes cpdu) {
        Cpdu c;
        c.handle = ++next_handle_;
        c.data = std::move(cpdu);
        c.expedited = true;
        expedited_.push_back({dst, std::move(c)});
        return next_handle_;
    }

    // Take back an expedited C_PDU not yet placed in a transmission (the CAS withdrawing its
    // own REQUEST in crossed calls). False when it has already gone or is unknown.
    bool cancel_expedited(uint64_t handle) {
        for (auto it = expedited_.begin(); it != expedited_.end(); ++it)
            if (it->second.handle == handle) {
                expedited_.erase(it);
                return true;
            }
        return false;
    }

    // ---- connections (D_CONNECTION_MADE and D_CONNECTION_TERMINATED, MX C-0041)

    // A physical link to `a` exists. A new connection starts its ARQ state afresh (MX C-0571);
    // one that already exists is left as it is (MX C-0651). With full_reset, a FULL RESET CMD
    // goes to the peer first and no ARQ data flows until its FULL RESET ACK (MX C-0257,
    // C-0795, C-0804): that brings a peer whose state outlived ours back into step.
    // Without full_reset (the called end), no ARQ data goes to the peer until the caller's
    // FULL RESET CMD, or a regular ARQ D_PDU of the caller's, has arrived: data sent before
    // it would be rejected at our end by that reset (MX C-0826), as it was when the called
    // node's data rode with its PHYSICAL LINK ACCEPTED (docs/s5066-node.md, "The link").
    void connection_made(uint32_t a, bool full_reset) {
        Peer& p = peer(a);
        p.held = false;
        if (!p.connected) {
            clear_arq(p);
            p.drc = {};
            p.drc_waiting = p.drc_placed = false;
            p.connected = true;
            p.reset = Reset::NONE;
            p.reset_id = 0;      // MX C-1173: each connection starts the sequence at 0
            p.last_reset_rx = -1;
            p.reset_ack_owed = false;
            p.await_caller = !full_reset;
        }
        if (full_reset) p.await_caller = false;
        if (full_reset && p.reset == Reset::NONE) p.reset = Reset::QUEUED;
    }

    // The link to `a` is gone (MX C-0652): ARQ stops and its state resets. Every C_PDU partly
    // sent is rejected with reason 3 (MX C-0826, C-1251); one not yet started stays queued
    // for the next connection unless reject_queued.
    void connection_terminated(uint32_t a, bool reject_queued) {
        auto it = peers_.find(a);
        if (it == peers_.end()) return;
        Peer& p = it->second;
        reject_active(p, 3);
        if (reject_queued) {
            for (auto& c : p.queue) done_.push_back({c.handle, false, 3});
            p.queue.clear();
        }
        clear_arq(p);
        p.connected = false;
        p.drc = {};
        p.drc_waiting = p.drc_placed = false;
        p.held = false;
        p.await_caller = false;
        p.reset = Reset::NONE;
        p.reset_ack_owed = false;
        p.warn_owed = false;
    }

    // The CAS is breaking the link to `a`: no more ARQ D_PDUs go to it (its PHYSICAL LINK
    // BREAK goes first in the transmission, MX B-0280, and a peer that acts on it would
    // answer anything after with a WARNING). Lifted when the connection ends or is made.
    void hold(uint32_t a) {
        auto& p = peer(a);
        p.held = true;
        p.drc.finish();
        p.drc.reply.reset();
        p.drc_waiting = p.drc_placed = false;
    }

    // The caller has started over on a link we still hold (it sent PHYSICAL LINK REQUEST
    // again, MX B-0214): its next FULL RESET CMD starts a new FRAME ID sequence at 0
    // (MX C-1173), so the last FRAME ID received is forgotten and that command is acted on,
    // not taken for a copy. Without this a caller that restarted could never reset us.
    void new_reset_sequence(uint32_t a) {
        auto it = peers_.find(a);
        if (it == peers_.end()) return;
        it->second.last_reset_rx = -1;
        it->second.await_caller = true;  // its FULL RESET CMD follows
    }

    // ---- channel access per peer (s5066-node with ALE, docs/ale-link.md)
    //
    // Gated, a transmission carries D_PDUs only for peers whose gate is open (the node opens
    // it while an ALE link to the peer is up). D_PDUs for a closed peer wait in their queues,
    // and no wait starts for them, until the gate opens or discard() drops them.

    void set_gated(bool on) { gated_ = on; }
    void open(uint32_t a, bool on) {
        if (on) open_.insert(a);
        else open_.erase(a);
    }
    bool is_open(uint32_t a) const { return !gated_ || open_.count(a) > 0; }

    // A D_PDU is waiting to go to `a`, gate or not.
    bool has_to_send(uint32_t a) const {
        for (const auto& [d, c] : nonarq_)
            if (d == a) return true;
        for (const auto& [d, c] : expedited_)
            if (d == a) return true;
        auto it = peers_.find(a);
        return it != peers_.end() && peer_wants(a, it->second);
    }

    // The peers with a closed gate and a D_PDU waiting for them.
    std::set<uint32_t> held() const {
        std::set<uint32_t> s;
        if (!gated_) return s;
        for (const auto& [d, c] : nonarq_)
            if (!is_open(d)) s.insert(d);
        for (const auto& [d, c] : expedited_)
            if (!is_open(d)) s.insert(d);
        for (const auto& [a, p] : peers_)
            if (!is_open(a) && peer_wants(a, p)) s.insert(a);
        return s;
    }

    // Drop every D_PDU waiting for `a`, as though it had gone out in a transmission that
    // ended now and never arrived: ARQ segments become outstanding and their answer wait
    // starts, a FULL RESET CMD waits for its ACK, acknowledgements and FULL RESET ACKs owed are
    // forgotten (the peer's own waits bring them back), a WARNING owed is forgotten, CAS
    // C_PDUs are reported sent (so the CAS starts its own waits), and non-ARQ C_PDUs end
    // with reason 3. Recovery is then the protocol's own: retransmission, the reset and
    // CAS repeats, link_timeout_ms. Call it with no transmission going out. Returns the
    // D_PDUs dropped.
    size_t discard(uint32_t a, TimePoint now) {
        size_t n = 0;
        for (int k = 0; k < 64 && has_to_send(a); ++k) {
            const auto out = place(now, true, a);
            if (out.empty()) break;
            n += out.size();
            auto it = peers_.find(a);
            if (it == peers_.end()) continue;
            Peer& p = it->second;
            if (p.sent_data) {  // as on_tx_done, for this peer alone
                p.sent_data = false;
                p.awaiting = true;
                p.ack_wait.start(now, wait_ms());
                p.wait_from = now;
            }
            if (p.reset == Reset::PLACED) {
                p.reset = Reset::WAITING;
                p.reset_wait.start(now, wait_ms());
                p.wait_from = now;
            }
        }
        stats_.discarded += n;
        return n;
    }

    bool connected(uint32_t a) const {
        auto it = peers_.find(a);
        return it != peers_.end() && it->second.connected;
    }
    // ARQ C_PDUs for `a` that need a connection: queued or partly sent.
    bool has_arq_work(uint32_t a) const {
        auto it = peers_.find(a);
        return it != peers_.end() && (!it->second.queue.empty() || !it->second.active.empty());
    }
    // Nothing in flight with `a` in either direction: the clean state of MX B-0236, and no
    // reset exchange or acknowledgement pending.
    bool idle(uint32_t a) const {
        auto it = peers_.find(a);
        if (it == peers_.end()) return true;
        const Peer& p = it->second;
        return p.queue.empty() && p.active.empty() && p.tx.empty() && p.rx.empty() && !p.ack_owed &&
               !p.awaiting && p.reset == Reset::NONE && !p.reset_ack_owed &&
               !in_management(a) && !p.drc.advice && !p.drc.null_data;
    }

    // ---- events from the channel

    void on_carrier(bool on, TimePoint now) {
        if (on == carrier_) return;
        carrier_ = on;
        for (auto& [a, p] : peers_) {
            p.ack_wait.pause(on, now);
            p.reset_wait.pause(on, now);
            if (p.drc_waiting) p.drc_wait.pause(on, now);
        }
        if (on) carrier_since_ = now;
        else quiet_since_ = now;
    }

    // The carrier that has just fallen brought no D_PDU at all: the modem synchronised on a
    // preamble and could not decode what followed. Taken as a lost burst: every answer and
    // reset wait that was already running when that carrier rose ends now, as if it had
    // expired, instead of running on for an answer that came and was lost. Only the modem back
    // end calls it (docs/s5066-node.md, "Carrier on this path"); s5066-channel's carrier is not
    // read this way. Returns the number of waits ended.
    int on_burst_lost(TimePoint now) {
        if (carrier_) return 0;
        int n = 0;
        for (auto& [a, p] : peers_) {
            if (p.awaiting && p.ack_wait.started <= carrier_since_) {
                p.ack_wait.cut(now);
                ++n;
            }
            if (p.reset == Reset::WAITING && p.reset_wait.started <= carrier_since_) {
                p.reset_wait.cut(now);
                ++n;
            }
        }
        return n;
    }
    TimePoint carrier_since() const { return carrier_since_; }

    void set_fixed_tx_mode(unsigned rate, bool long_il, TimePoint now) {
        if (fixed_tx_rate_ == rate && fixed_tx_long_ == long_il) return;
        fixed_tx_rate_ = rate;
        fixed_tx_long_ = long_il;
        if (!rate) return;
        management_ack_peer_.reset();
        for (auto& [addr, p] : peers_) {
            if (p.drc.active() && p.awaiting) {
                p.ack_wait.start(now, wait_ms());
                if (carrier_) p.ack_wait.pause(true, now);
                p.wait_from = now;
            }
            const uint8_t next_id = p.drc.next_id;
            const bool heard = p.drc.heard_capability;
            const bool capable = p.drc.capable;
            p.drc = {};
            p.drc.next_id = next_id;
            p.drc.heard_capability = heard;
            p.drc.capable = capable;
            p.drc_waiting = p.drc_placed = false;
        }
    }

    void burst_quality(uint32_t addr, unsigned rate, std::optional<double> quality, bool failed) {
        auto it = peers_.find(addr);
        if (it == peers_.end()) return;
        auto& p = it->second;
        auto& x = p.drc;
        if (fixed_tx_rate_ || !cfg_.drc_enabled || !p.connected || !x.capable || x.active() ||
            (rate && rate != drc::rates[x.rx])) return;
        x.advice = drc::advise(x.rx, quality, failed, x.high);
    }

    std::pair<unsigned, bool> transmit_mode() const { return {tx_rate_, tx_il_ == 2}; }

    void on_frame(const dts::Dpdu& d, bool data_ok, TimePoint now) {
        ++stats_.frames_rx;
        if (!data_ok) ++stats_.rx_bad_data;
        if (d.dst != cfg_.address || d.src == cfg_.address) {
            ++stats_.rx_not_for_us;
            return;
        }
        auto existing = peers_.find(d.src);
        if (existing != peers_.end() && existing->second.connected) {
            auto& p = existing->second;
            auto& x = p.drc;
            if (d.type == dts::MANAGEMENT) {
                if (fixed_tx_rate_ || p.held) return;
                const auto phase = x.phase;
                x.receive(d, cfg_.drc_enabled && x.capable);
                if (phase != x.phase) {
                    p.drc_waiting = false;
                    if (x.phase == drc::Exchange::IDLE && p.awaiting) {
                        p.ack_wait.start(now, wait_ms());
                        p.wait_from = now;
                    }
                    if (x.phase == drc::Exchange::WAIT_CONFIRM)
                        p.drc_wait.start(now, wait_ms() * (cfg_.drc_retries + 2));
                }
                return;
            }
            if (auto cap = dts::decode_capability_advertisement(d.eow)) {
                x.heard_capability = (*cap & dts::CAP_DRC) != 0;
                x.capable = (*cap & (dts::CAP_DRC | dts::CAP_110A)) == (dts::CAP_DRC | dts::CAP_110A);
            }
            if (!fixed_tx_rate_ && cfg_.drc_enabled && x.capable && p.reset == Reset::NONE) {
                if (auto req = dts::decode_drc_request(d.eow); req && req->other >= 2)
                    x.accept_advice(*req);
            }
            // §C.6.1.1.8: regular DATA/ACK still update the windows. Reset
            // and expedited ACK are invalid while MANAGEMENT is in progress.
            if (in_management(d.src) && (d.type == dts::RESET_WIN_RESYNC || d.type == dts::EXP_ACK_ONLY)) {
                p.warn_owed = true;
                p.warn_frame_type = d.type;
                p.warn_reason = 3;
                return;
            }
        }
        switch (d.type) {
            case dts::NON_ARQ_DATA:
            case dts::EXP_NON_ARQ_DATA:
                if (data_ok) on_nonarq(d, now);
                return;
            case dts::WARNING:
                ++stats_.warnings_rx;
                events_.push_back({Event::WARNING_RECEIVED, d.src, d.warn_reason, d.warn_frame_type});
                return;
            case dts::DATA_ONLY:
            case dts::ACK_ONLY:
            case dts::DATA_ACK:
            case dts::RESET_WIN_RESYNC:
                break;
            default:
                return;  // types this node neither sends nor handles
        }
        Peer& p = peer(d.src);
        if (!p.connected) {
            // Connection-related D_PDU while unconnected: WARNING, reason 1 (MX C-0578 to
            // C-0581), one per transmission.
            ++stats_.rx_unconnected;
            if (!p.warn_owed) {
                p.warn_owed = true;
                p.warn_frame_type = d.type;
                p.warn_reason = 1;
            }
            return;
        }
        if (d.type == dts::RESET_WIN_RESYNC) return on_reset(p, d);
        p.await_caller = false;  // a regular ARQ D_PDU from the caller: it has not reset us
        if (p.reset != Reset::NONE) {
            // Our FULL RESET CMD awaits its ACK: the windows these would be judged against
            // are about to change, so they are not used (MX C-1175).
            ++stats_.rx_during_reset;
            return;
        }
        if (d.type == dts::ACK_ONLY || d.type == dts::DATA_ACK) {
            // The acknowledgement lies wholly in the header, so it is used even when the
            // segment CRC fails (MX C-0141, C-1133).
            on_ack(p, d.rx_lwe, d.acks);
        }
        if (d.type != dts::ACK_ONLY) on_data(p, d, data_ok);
    }

    // Our transmission has left the antenna: acknowledgement waits start now (MX C-1120), and
    // so do waits for a RESET ACK (MX C-1172).
    void on_tx_done(TimePoint now) {
        transmitting_ = false;
        last_tx_len_ = std::chrono::duration_cast<Ms>(now - tx_from_);
        for (auto& [a, p] : peers_) {
            if (p.drc_placed) {
                p.drc_placed = false;
                p.drc_waiting = p.drc.pending.has_value();
                p.drc_wait.start(now, wait_ms());
            }
            if (a == management_ack_peer_) {
                if (p.drc.phase == drc::Exchange::WAIT_CONFIRM) {
                    p.drc_waiting = true;
                    p.drc_wait.start(now, wait_ms() * (cfg_.drc_retries + 2));
                } else if (!p.drc.active() && p.awaiting) {
                    p.ack_wait.start(now, wait_ms());
                    p.wait_from = now;
                }
            }
            if (p.sent_data) {
                p.sent_data = false;
                p.awaiting = true;
                p.ack_wait.start(now, wait_ms(true));
                p.wait_from = now;
            }
            if (p.reset == Reset::PLACED) {
                p.reset = Reset::WAITING;
                p.reset_wait.start(now, wait_ms());
                p.wait_from = now;
            }
        }
    }

    // Timers: acknowledgement and reset waits, link loss, time to die, non-ARQ reassembly.
    void tick(TimePoint now) {
        for (auto& [a, p] : peers_) {
            if (p.drc_waiting && p.drc_wait.expired(carrier_, now)) {
                p.drc_waiting = false;
                if (p.drc.pending && p.drc.retries++ < cfg_.drc_retries)
                    p.drc.ready = true;
                else
                    lose_link(a, p); // §C.6.4.2: timeout exits only via D_CONNECTION_LOST.
            }
            if (in_management(a)) {
                expire_arq(p, now);
                continue;
            }
            bool expired = false;
            if (p.awaiting && p.ack_wait.expired(carrier_, now)) {
                ++stats_.ack_timeouts;
                p.awaiting = false;
                expired = true;
                for (auto& [abs, s] : p.tx) {
                    if (s.state != Seg::OUTSTANDING) continue;
                    s.state = Seg::FAILED;  // MX C-1120
                    timed_out_.push_back(uint8_t(abs));
                }
            }
            if (p.reset == Reset::WAITING && p.reset_wait.expired(carrier_, now)) {
                p.reset = Reset::QUEUED;  // the same D_PDU again, same FRAME ID (MX C-1172)
                expired = true;
            }
            // Link loss counts only the time spent waiting for answers that did not come, not
            // our own transmissions between them: MX C-1250 reads it as a number of answer
            // waits, and a 30 s transmission is not 10 answer waits.
            if (expired) {
                p.unanswered += std::chrono::duration_cast<Ms>(now - p.wait_from);
                if (p.connected && p.unanswered >= Ms(cfg_.link_timeout_ms)) lose_link(a, p);
            }
            expire_arq(p, now);
        }
        for (auto it = nonarq_.begin(); it != nonarq_.end();) {
            if (it->second.ttd <= now) {
                done_.push_back({it->second.handle, false, 1});  // MX C-0864
                it = nonarq_.erase(it);
            } else {
                ++it;
            }
        }
        for (auto it = rx_nonarq_.begin(); it != rx_nonarq_.end();)
            it = it->second.deadline <= now ? rx_nonarq_.erase(it) : std::next(it);
        for (auto it = rx_nonarq_done_.begin(); it != rx_nonarq_done_.end();)
            it = it->second <= now ? rx_nonarq_done_.erase(it) : std::next(it);
    }

    std::optional<TimePoint> next_deadline() const {
        std::optional<TimePoint> t;
        auto take = [&](TimePoint x) {
            if (!t || x < *t) t = x;
        };
        for (const auto& [a, p] : peers_) {
            if (p.drc_waiting && !carrier_) take(p.drc_wait.deadline);
            if (!in_management(a) && !carrier_) {
                if (p.awaiting) take(p.ack_wait.deadline);
                if (p.reset == Reset::WAITING) take(p.reset_wait.deadline);
            }
            for (const auto& c : p.queue) take(c.ttd);
            for (const auto& [h, c] : p.active)
                if (!c.rejected) take(c.ttd);
        }
        for (const auto& [d, c] : nonarq_) take(c.ttd);
        for (const auto& [k, r] : rx_nonarq_) take(r.deadline);
        if (!carrier_ && !transmitting_ && cfg_.rx_guard_ms > 0 && wants_to_send())
            take(quiet_since_ + Ms(cfg_.rx_guard_ms));
        return t;
    }

    bool transmitting() const { return transmitting_; }
    bool carrier() const { return carrier_; }

    // poll_transmission() would start a transmission now: the channel is free and a D_PDU
    // waits for an open peer. The node asks ale-link for the radio (HOLD) on it.
    bool would_transmit(TimePoint now) const {
        if (transmitting_ || carrier_) return false;
        if (cfg_.rx_guard_ms > 0 && now < quiet_since_ + Ms(cfg_.rx_guard_ms)) return false;
        return wants_to_send();
    }

    // Build the next transmission, if one should start now. Order: WARNING, then
    // RESET/WIN-RESYNC (MX C-1174), then EXPEDITED-NON-ARQ-DATA (the CAS, MX B-0280), then
    // ACK-ONLY, then for each peer retransmissions before first transmissions (MX C-0852,
    // C-0905), oldest first (MX C-0853), then non-ARQ (MX C-1041). Bounded by max_tx_ms, but
    // one D_PDU always goes (MX C-0551). Empty when there is nothing to send or the channel
    // is not free.
    std::vector<Bytes> poll_transmission(TimePoint now) {
        if (transmitting_ || carrier_) return {};
        if (cfg_.rx_guard_ms > 0 && now < quiet_since_ + Ms(cfg_.rx_guard_ms)) return {};
        if (!wants_to_send()) return {};

        tx_rate_ = fixed_tx_rate_ ? fixed_tx_rate_ : cfg_.data_rate_bps;
        tx_il_ = fixed_tx_rate_ && fixed_tx_long_ ? 2 : 1;
        management_ack_peer_.reset();
        const bool drc_enabled = !fixed_tx_rate_ && cfg_.drc_enabled;
        std::vector<dts::Dpdu> out;
        for (auto& [addr, p] : peers_) {
            auto& x = p.drc;
            if (!p.connected || p.held || !is_open(addr) || (!x.reply && !x.ready)) continue;
            const bool reply = x.reply.has_value();
            auto msg = reply ? *x.reply : *x.pending;
            if (reply) {
                x.reply.reset();
                management_ack_peer_ = addr;
                if (x.phase == drc::Exchange::WAIT_CONFIRM) p.drc_waiting = false;
            } else {
                x.ready = false;
                p.drc_placed = true;
                p.drc_waiting = false;
            }
            tx_rate_ = drc::rates[msg.rate];
            tx_il_ = msg.il;
            auto d = header(dts::MANAGEMENT, addr);
            d.eow = msg.eow;
            d.management_valid = msg.eow != 0;
            d.management_ack = msg.ack;
            d.management_frame_id = msg.id;
            // §C.6.4.2 Table C-26 implementation note: pack 110A blocks,
            // accounting for the 64-bit EOM and flush.
            const size_t block = tx_rate_ * (tx_il_ == 2 ? 48 : 6) / 10;
            const size_t bits = wire_size(d) * 8;
            const size_t copies = std::max<size_t>(1, block > 64 ? (block - 64) / bits : 0);
            out.assign(d.management_valid ? copies : 1, d);
            break;
        }
        if (out.empty()) {
            std::optional<uint32_t> only;
            if (drc_enabled) {
                for (const auto& [a, p] : peers_)
                    if (is_open(a) && peer_wants(a, p)) { only = a; break; }
                if (!only)
                    for (const auto& [a, c] : expedited_)
                        if (is_open(a) && !in_management(a)) { only = a; break; }
                if (!only)
                    for (const auto& [a, c] : nonarq_)
                        if (is_open(a) && !in_management(a)) { only = a; break; }
                if (only) {
                    auto it = peers_.find(*only);
                    if (it != peers_.end() && it->second.connected) {
                        tx_rate_ = drc::rates[it->second.drc.tx];
                        tx_il_ = it->second.drc.tx_il;
                    }
                }
            }
            out = place(now, false, only);
            for (auto& d : out) {
                auto it = peers_.find(d.dst);
                if (it == peers_.end() || !it->second.connected) continue;
                auto& x = it->second.drc;
                if (drc_enabled && x.advertised && x.advice && (d.type == dts::ACK_ONLY || d.type == dts::DATA_ACK || d.type == dts::DATA_ONLY)) {
                    d.eow = *dts::encode_drc_request({*x.advice, x.rx_il, 2});
                    x.advice.reset();
                } else if (drc_enabled || x.heard_capability) {
                    d.eow = dts::encode_capability_advertisement(dts::CAP_110A |
                                                               (drc_enabled ? dts::CAP_DRC : 0));
                    x.advertised = true;
                }
            }
        }
        if (out.empty()) return {};

        // EOT: half seconds from the start of each D_PDU to the end of the transmission,
        // rounded up, at most 255 (MX C-0104, C-0106). NON-ARQ-DATA reception window: that,
        // plus nonarq_hold_s (MX C-1077).
        std::vector<size_t> sizes;
        size_t total = 0;
        for (auto& d : out) total += sizes.emplace_back(wire_size(d));
        std::vector<Bytes> frames;
        uint64_t trailing_bits = 0;
        if (out.front().type == dts::MANAGEMENT) {
            const uint64_t block = tx_rate_ * (tx_il_ == 2 ? 48 : 6) / 10;
            const uint64_t bits = uint64_t(total) * 8;
            trailing_bits = ((bits + 64 + block - 1) / block) * block - bits;
        }
        size_t left = total;
        for (size_t i = 0; i < out.size(); ++i) {
            const uint64_t half_s = ((uint64_t(left) * 8 + trailing_bits) * 2 + tx_rate_ - 1) / tx_rate_;
            out[i].eot = uint8_t(std::min<uint64_t>(255, half_s));
            if (out[i].type == dts::NON_ARQ_DATA || out[i].type == dts::EXP_NON_ARQ_DATA)
                out[i].rx_window = uint16_t(std::min<uint64_t>(0xFFFF, half_s + 2u * unsigned(cfg_.nonarq_hold_s)));
            frames.push_back(dts::encode(out[i]));
            left -= sizes[i];
            count_sent(out[i], frames.back().size());
        }
        ++stats_.transmissions;
        transmitting_ = true;
        tx_from_ = now;
        return frames;
    }

    std::vector<Delivered> take_delivered() { return std::exchange(delivered_, {}); }
    std::vector<uint8_t> take_ack_timeouts() { return std::exchange(timed_out_, {}); }
    std::vector<Done> take_done() { return std::exchange(done_, {}); }
    std::vector<Event> take_events() { return std::exchange(events_, {}); }

    // For logs: outstanding and queued per peer.
    struct PeerView {
        uint32_t address;
        size_t queued, outstanding;
        uint8_t tx_lwe, tx_next, rx_lwe;
        bool awaiting, connected;
    };
    std::vector<PeerView> peers() const {
        std::vector<PeerView> v;
        for (const auto& [a, p] : peers_)
            v.push_back({a, p.queue.size(), outstanding(p), uint8_t(p.tx_lwe), uint8_t(p.tx_next),
                         uint8_t(p.rx_base), p.awaiting, p.connected});
        return v;
    }

private:
    // The D_PDUs of the next transmission, placed: to every peer whose gate is open, or, for
    // discard(), to `only` alone (`dropping`: nothing goes on the air). The state they leave
    // behind is that of D_PDUs sent.
    std::vector<dts::Dpdu> place(TimePoint now, bool dropping, std::optional<uint32_t> only) {
        (void)now;
        auto sel = [&](uint32_t a) { return (!only || a == *only) && (dropping || is_open(a)); };
        const size_t budget = size_t(uint64_t(cfg_.max_tx_ms) * (dropping ? cfg_.data_rate_bps : tx_rate_) / 8000);
        std::vector<dts::Dpdu> ctrl, out;
        size_t used = 0, placed = 0;
        // The first D_PDU always fits; every later one within the budget. Counted over every
        // D_PDU placed, the peer's own still held apart in `mine` included.
        auto fits = [&](size_t n) { return placed == 0 || used + n <= budget; };
        auto take = [&](size_t n) {
            used += n;
            ++placed;
        };

        // WARNING, reason 1, for each peer that sent us connection-related D_PDUs while we
        // had no connection to it (MX C-0578 to C-0581, C-0381).
        for (auto& [addr, p] : peers_) {
            if (!p.warn_owed || !sel(addr)) continue;
            dts::Dpdu w = header(dts::WARNING, addr);
            w.warn_frame_type = p.warn_frame_type;
            w.warn_reason = p.warn_reason;
            take(wire_size(w));
            ctrl.push_back(std::move(w));
            p.warn_owed = false;
        }
        // RESET/WIN-RESYNC: FULL RESET ACKs owed, then our FULL RESET CMDs (MX C-0804 to
        // C-0809, C-0815 to C-0818).
        for (auto& [addr, p] : peers_) {
            if (!p.connected || p.held || p.drc.active() || !sel(addr)) continue;
            if (p.reset_ack_owed) {
                dts::Dpdu r = header(dts::RESET_WIN_RESYNC, addr);
                r.reset_ack = true;  // NEW RX LWE and RESET FRAME ID 0 (MX C-0817, C-1173)
                take(wire_size(r));
                ctrl.push_back(std::move(r));
                p.reset_ack_owed = false;
            }
            if (p.reset == Reset::QUEUED) {
                dts::Dpdu r = header(dts::RESET_WIN_RESYNC, addr);
                r.full_reset = true;  // NEW RX LWE 0, the other flags 0 (MX C-0805 to C-0809)
                r.reset_frame_id = p.reset_id;
                take(wire_size(r));
                ctrl.push_back(std::move(r));
                p.reset = Reset::PLACED;
            }
        }
        // CAS C_PDUs, each whole, in EXPEDITED-NON-ARQ-DATA.
        for (auto it = expedited_.begin(); it != expedited_.end();) {
            if (!sel(it->first) || (!dropping && in_management(it->first))) {
                ++it;
                continue;
            }
            auto segs = nonarq_segments(it->first, it->second, dts::EXP_NON_ARQ_DATA, exp_id_);
            size_t n = 0;
            for (auto& d : segs) n += wire_size(d);
            if (!fits(n)) {
                ++it;
                continue;
            }
            take(n);
            for (auto& d : segs) ctrl.push_back(std::move(d));
            done_.push_back({it->second.handle, true, 0});
            it = expedited_.erase(it);
        }

        for (auto& [addr, p] : peers_) {
            if (!p.connected || p.held || p.reset != Reset::NONE || p.await_caller || p.drc.active() || !sel(addr))
                continue;  // MX C-0257, C-0573
            const bool ack = p.ack_owed || (p.awaiting && p.drc.advice);
            uint8_t rx_lwe = 0;
            Bytes acks;
            if (ack) ack_fields(p, &rx_lwe, &acks);
            size_t data_frames = 0;
            std::vector<dts::Dpdu> mine;
            auto data_pdu = [&](Seg& s) {
                const bool with_ack = ack && s.handle != 0;
                dts::Dpdu d = header(with_ack ? dts::DATA_ACK : dts::DATA_ONLY, addr);
                d.start = s.start;
                d.end = s.end;
                d.in_order = s.in_order;
                d.drop = s.drop;
                d.fsn = uint8_t(s.abs);
                if (!s.drop) d.segment = s.data;  // a DROP PDU carries no segment (MX C-0182)
                if (with_ack) {
                    d.rx_lwe = rx_lwe;
                    d.acks = acks;
                }
                return d;
            };
            if (!p.awaiting) {
                // §C.6.4.2: a slave with no queued traffic sends an empty
                // DATA after confirm/cancel. A failed burst can also need a
                // carrier for an advisory when there is no ACK to send.
                if ((p.drc.null_data || (p.drc.advice && !ack)) && p.queue.empty() &&
                    p.tx.empty()) {
                    Seg s;
                    s.abs = p.tx_next++;
                    s.start = s.end = true;
                    p.tx.emplace(s.abs, std::move(s));
                }
                p.drc.null_data = false;
                // Retransmissions, then segments placed earlier and not yet sent.
                for (int pass = 0; pass < 2; ++pass) {
                    for (auto& [abs, s] : p.tx) {
                        if (s.state != (pass == 0 ? Seg::FAILED : Seg::UNSENT)) continue;
                        auto d = data_pdu(s);
                        const size_t n = wire_size(d);
                        if (!fits(n)) continue;
                        take(n);
                        s.state = Seg::PLACED;
                        mine.push_back(std::move(d));
                        if (mine.back().type == dts::DATA_ACK) ++data_frames;
                    }
                }
                // New C_PDUs, whole, while the window has room (MX C-0775, C-1127).
                while (!p.queue.empty()) {
                    Cpdu& c = p.queue.front();
                    const size_t segment = arq_segment(addr);
                    const size_t nseg = std::max<size_t>(1, (c.data.size() + segment - 1) / segment);
                    if (outstanding(p) + nseg > cfg_.max_window) break;
                    // Segment now: consecutive sequence numbers (MX C-0510, C-0850).
                    for (size_t i = 0; i < nseg; ++i) {
                        Seg s;
                        s.handle = c.handle;
                        s.abs = p.tx_next++;
                        s.start = i == 0;
                        s.end = i + 1 == nseg;
                        s.in_order = c.in_order;
                        const size_t off = i * segment;
                        // Constructed, not assign()ed: GCC 13 at -O3 warns (-Wnonnull) on the
                        // assign() of a fresh Seg's empty vector once place() has two callers.
                        s.data = Bytes(c.data.begin() + long(off),
                                       c.data.begin() + long(std::min(c.data.size(), off + segment)));
                        p.tx.emplace(s.abs, std::move(s));
                    }
                    c.nseg = nseg;
                    p.active.emplace(c.handle, std::move(c));
                    p.queue.pop_front();
                    // Place as many of them as fit; the rest go in later transmissions.
                    bool full = false;
                    for (auto& [abs, s] : p.tx) {
                        if (s.state != Seg::UNSENT || s.handle != p.active.rbegin()->first) continue;
                        auto d = data_pdu(s);
                        const size_t n = wire_size(d);
                        if (!fits(n)) {
                            full = true;
                            break;
                        }
                        take(n);
                        s.state = Seg::PLACED;
                        mine.push_back(std::move(d));
                        if (mine.back().type == dts::DATA_ACK) ++data_frames;
                    }
                    if (full) break;  // no sequence numbers for C_PDUs this transmission cannot carry
                }
            }
            // TX WIN UWE and LWE as the window stands once this transmission's sequence
            // numbers are given (MX C-0185, C-0186, C-1122).
            for (auto& d : mine) {
                d.tx_uwe = (d.fsn == uint8_t(p.tx_next - 1));
                d.tx_lwe = (d.fsn == uint8_t(p.tx_lwe));
            }
            if (ack) {
                // Acknowledgement copies: each DATA-ACK carries one; ACK-ONLY makes up the rest.
                const size_t extra = data_frames >= cfg_.ack_repeats ? 0 : cfg_.ack_repeats - data_frames;
                for (size_t i = 0; i < extra; ++i) {
                    dts::Dpdu a = header(dts::ACK_ONLY, addr);
                    a.rx_lwe = rx_lwe;
                    a.acks = acks;
                    const size_t n = wire_size(a);
                    if (!fits(n) && i > 0) break;
                    take(n);
                    out.insert(out.begin(), std::move(a));
                }
                p.ack_owed = false;
            }
            for (auto& d : mine) {
                out.push_back(std::move(d));
                if (out.back().type != dts::ACK_ONLY) p.sent_data = true;
            }
        }

        // Non-ARQ C_PDUs, whole, each copy after the other (MX C-0522 to C-0529).
        for (auto it = nonarq_.begin(); it != nonarq_.end();) {
            if (!sel(it->first) || (!dropping && in_management(it->first))) {
                ++it;
                continue;
            }
            auto segs = nonarq_segments(it->first, it->second, dts::NON_ARQ_DATA, nonarq_id_);
            size_t n = 0;
            for (auto& d : segs) n += wire_size(d);
            if (!fits(n)) {
                ++it;
                continue;
            }
            take(n);
            for (auto& d : segs) out.push_back(std::move(d));
            // Dropped, a non-ARQ C_PDU did not go: it ends as the link lost (reason 3).
            done_.push_back(dropping ? Done{it->second.handle, false, 3} : Done{it->second.handle, true, 0});
            it = nonarq_.erase(it);
        }
        out.insert(out.begin(), std::make_move_iterator(ctrl.begin()), std::make_move_iterator(ctrl.end()));
        // Mark what went: placed segments are now outstanding. A dropped segment was never on
        // the air: its next send is still its first.
        for (auto& [addr, p] : peers_)
            for (auto& [abs, s] : p.tx)
                if (s.state == Seg::PLACED) {
                    if (!dropping) {
                        if (s.sends++) ++stats_.data_retx;
                        else ++stats_.data_new;
                    }
                    s.state = Seg::OUTSTANDING;
                }
        return out;
    }

    struct Cpdu {
        uint64_t handle = 0;
        Bytes data;
        bool in_order = false, expedited = false;
        TimePoint ttd;
        unsigned copies = 1;
        size_t nseg = 0, acked = 0;
        bool rejected = false;
    };
    struct Seg {
        enum State { UNSENT, PLACED, OUTSTANDING, FAILED, ACKED } state = UNSENT;
        uint64_t handle = 0;
        uint64_t abs = 0;  // sequence number without wrap; the D_PDU carries abs mod 256
        bool start = false, end = false, in_order = false, drop = false;
        Bytes data;
        unsigned sends = 0;
    };
    struct RxSeg {
        bool start = false, end = false, in_order = false, drop = false;
        Bytes data;
    };
    // A wait that runs only while the channel is quiet (MX C-1120).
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
    // Our FULL RESET CMD to a peer: queued, placed in the transmission being sent, or sent
    // and awaiting its ACK.
    enum class Reset { NONE, QUEUED, PLACED, WAITING };
    struct Peer {
        drc::Exchange drc;
        QuietTimer drc_wait;
        bool drc_placed = false, drc_waiting = false;
        bool connected = false;
        bool held = false;  // the link is being broken: no ARQ D_PDUs to this peer
        bool await_caller = false;  // called end: no ARQ data until the caller's reset arrives
        // Transmit side (MX C-0765 to C-0775). tx_lwe and tx_next count without wrap.
        std::deque<Cpdu> queue;           // not yet segmented
        std::map<uint64_t, Cpdu> active;  // segmented, by handle
        std::map<uint64_t, Seg> tx;       // by abs sequence number
        uint64_t tx_lwe = 0, tx_next = 0;
        bool sent_data = false, awaiting = false;
        QuietTimer ack_wait;
        Ms unanswered{0};   // answer waits expired since the peer last answered (MX C-1250)
        TimePoint wait_from{};
        // Receive side (MX C-0776 to C-0779). rx_base is RX LWE without wrap.
        uint64_t rx_base = 0;
        std::set<uint64_t> got;           // received sequence numbers at or after rx_base
        std::map<uint64_t, RxSeg> rx;     // segments not yet part of a delivered C_PDU
        bool ack_owed = false;
        // RESET/WIN-RESYNC (MX C-0253 to C-0272, C.7.4).
        Reset reset = Reset::NONE;
        QuietTimer reset_wait;
        uint8_t reset_id = 0;    // FRAME ID of our current or next command (MX C-1173)
        int last_reset_rx = -1;  // FRAME ID of the last command acted on; -1: none
        bool reset_ack_owed = false;
        // WARNING owed to this peer.
        bool warn_owed = false;
        uint8_t warn_frame_type = 0, warn_reason = 1;
    };
    struct RxNonArq {
        Bytes data;
        std::vector<bool> have;
        size_t count = 0;
        TimePoint deadline;
    };

    Peer& peer(uint32_t a) { return peers_[a]; }

    static size_t outstanding(const Peer& p) { return size_t(p.tx_next - p.tx_lwe); }

    Ms wait_ms(bool data = false) {
        // Ed4 C.7.5.6 leaves the interval open (MX C-0911, C-1120). At 75S/L
        // ModemRX falls back to whole-burst decode at finish(). Allow one
        // transmission for that work (docs/s5066-node.md, Timers on this path).
        const bool whole = data && (fixed_tx_rate_ || cfg_.drc_enabled) && tx_rate_ == 75;
        const int pct = whole ? std::max(100, cfg_.ack_wait_tx_pct) : cfg_.ack_wait_tx_pct;
        const int jitter = int(next_rand() % unsigned(cfg_.ack_wait_ms / 8 + 1));
        const long long extra = last_tx_len_.count() * pct / 100;
        return Ms(cfg_.ack_wait_ms + jitter + extra);
    }

    dts::Dpdu header(uint8_t type, uint32_t dst) const {
        dts::Dpdu d;
        d.type = type;
        d.dst = dst;
        d.src = cfg_.address;
        return d;
    }

    static size_t wire_size(const dts::Dpdu& d) {
        const uint8_t m = std::max(dts::nibbles_for(d.dst), dts::nibbles_for(d.src));
        size_t h = 6;
        switch (d.type) {
            case dts::DATA_ONLY: h += 3; break;
            case dts::ACK_ONLY: h += 1 + d.acks.size(); break;
            case dts::DATA_ACK: h += 4 + d.acks.size(); break;
            case dts::RESET_WIN_RESYNC: h += 3; break;
            case dts::MANAGEMENT: h += 2 + d.management_extension.size(); break;
            case dts::NON_ARQ_DATA:
            case dts::EXP_NON_ARQ_DATA: h += 9; break;
            default: h += 1; break;
        }
        return 2 + m + h + (dts::has_segment(d.type) ? d.segment.size() + 4 : 0);
    }

    // Size before assigning sequence numbers: the first D_PDU always goes (MX C-0551).
    // A retry can carry RX LWE and the full selective ACK bitmap (MX C-0194).
    size_t arq_segment(uint32_t dst) const {
        unsigned rate = fixed_tx_rate_ ? fixed_tx_rate_ : cfg_.data_rate_bps;
        if (!fixed_tx_rate_ && cfg_.drc_enabled) {
            auto it = peers_.find(dst);
            if (it != peers_.end() && it->second.connected) rate = drc::rates[it->second.drc.tx];
        }
        const size_t budget = size_t(uint64_t(cfg_.max_tx_ms) * rate / 8000);
        const size_t overhead = wire_size(header(dts::DATA_ACK, dst)) + 16;
        return std::min(cfg_.max_segment, budget > overhead ? budget - overhead : size_t(1));
    }

    void count_sent(const dts::Dpdu& d, size_t bytes) {
        ++stats_.frames_sent;
        stats_.bytes_sent += bytes;
        switch (d.type) {
            case dts::ACK_ONLY: ++stats_.ack_only; break;
            case dts::DATA_ACK: ++stats_.data_ack; break;
            case dts::NON_ARQ_DATA: ++stats_.nonarq_sent; break;
            case dts::EXP_NON_ARQ_DATA: ++stats_.expedited_sent; break;
            case dts::WARNING: ++stats_.warnings_sent; break;
            case dts::RESET_WIN_RESYNC:
                if (d.full_reset) ++stats_.reset_cmds_sent;
                else ++stats_.reset_acks_sent;
                break;
            default: break;
        }
        if (d.drop) ++stats_.drop_sent;
    }

    // Segments of a non-ARQ C_PDU, every copy: the same 12-bit C_PDU ID and their byte
    // offsets (MX C-0322, C-0526 to C-0529, C-1040).
    std::vector<dts::Dpdu> nonarq_segments(uint32_t dst, const Cpdu& c, uint8_t type, uint32_t& id_counter) {
        std::vector<dts::Dpdu> segs;
        const uint16_t id = uint16_t(id_counter++ & 0x0FFF);
        for (unsigned k = 0; k < c.copies; ++k) {
            size_t off = 0;
            do {
                dts::Dpdu d = header(type, dst);
                d.cpdu_id = id;
                d.cpdu_size = uint16_t(c.data.size());
                d.seg_offset = uint16_t(off);
                const size_t n = std::min(cfg_.max_segment, c.data.size() - off);
                d.segment.assign(c.data.begin() + long(off), c.data.begin() + long(off + n));
                segs.push_back(std::move(d));
                off += n;
            } while (off < c.data.size());
        }
        return segs;
    }

    bool in_management(uint32_t addr) const {
        if (transmitting_ && management_ack_peer_ == addr) return true;
        auto it = peers_.find(addr);
        return it != peers_.end() && it->second.drc.active();
    }

    bool wants_to_send() const {
        for (const auto& [d, c] : nonarq_)
            if (is_open(d) && !in_management(d)) return true;
        for (const auto& [d, c] : expedited_)
            if (is_open(d) && !in_management(d)) return true;
        for (const auto& [a, p] : peers_)
            if (is_open(a) && peer_wants(a, p)) return true;
        return false;
    }

    // A D_PDU of the peer's own state is due: a WARNING, a reset D_PDU, an acknowledgement,
    // or ARQ data (non-ARQ and CAS C_PDUs are queued apart).
    bool peer_wants(uint32_t addr, const Peer& p) const {
        if (p.warn_owed) return true;
        if (!p.connected || p.held) return false;
        if (p.drc.active()) return p.drc.ready || p.drc.reply.has_value();
        if (p.reset_ack_owed || p.reset == Reset::QUEUED) return true;
        if (p.reset != Reset::NONE || p.await_caller) return false;
        if (p.ack_owed || p.drc.advice) return true;
        if (p.awaiting) return false;
        if (p.drc.null_data) return true;
        for (const auto& [abs, s] : p.tx)
            if (s.state == Seg::FAILED || s.state == Seg::UNSENT) return true;
        if (!p.queue.empty()) {
            const auto& c = p.queue.front();
            const size_t segment = arq_segment(addr);
            const size_t nseg = std::max<size_t>(1, (c.data.size() + segment - 1) / segment);
            if (outstanding(p) + nseg <= cfg_.max_window) return true;
        }
        return false;
    }

    // RX LWE and the SELECTIVE ACKS bitmap: bit 0 of the first byte is RX LWE + 1, then
    // upward, through RX UWE, padded with zeros (MX C-0201, C-0207 to C-0211, C-1190).
    static void ack_fields(const Peer& p, uint8_t* rx_lwe, Bytes* acks) {
        *rx_lwe = uint8_t(p.rx_base);
        acks->clear();
        if (p.got.empty()) return;
        const uint64_t uwe = *p.got.rbegin();
        if (uwe <= p.rx_base) return;
        const size_t bits = size_t(uwe - p.rx_base);
        acks->assign((bits + 7) / 8, 0);
        for (uint64_t a : p.got)
            if (a > p.rx_base) {
                const size_t k = size_t(a - p.rx_base - 1);
                (*acks)[k / 8] |= uint8_t(1u << (k % 8));
            }
    }

    // ---- connection state

    // Every C_PDU partly sent (at least one segment given a sequence number, MX C-1176) and
    // not yet finished is rejected.
    void reject_active(Peer& p, uint8_t reason) {
        for (auto& [h, c] : p.active)
            if (!c.rejected) done_.push_back({h, false, reason});
        p.active.clear();
    }

    // ARQ variables to their initial values (MX C-0571, C-0812 to C-0814): both windows at 0,
    // nothing outstanding, nothing held for reassembly.
    static void clear_arq(Peer& p) {
        p.tx.clear();
        p.tx_lwe = p.tx_next = 0;
        p.rx_base = 0;
        p.got.clear();
        p.rx.clear();
        p.sent_data = p.awaiting = p.ack_owed = false;
        p.unanswered = Ms(0);
    }

    // FULL RESET, at either end (MX C-0812 to C-0814, C-0822 to C-0824): partly completed
    // C_PDUs rejected (MX C-0826, C-1176), windows to their initial values, receive buffers
    // flushed. C_PDUs not yet started stay queued.
    void full_reset(Peer& p) {
        ++stats_.full_resets;
        reject_active(p, 3);
        clear_arq(p);
    }

    // A RESET/WIN-RESYNC on a connection (MX C-1179): RESET ACK first, then FULL RESET CMD.
    // RESET TX WIN RQST and RESET RX WIN CMND are not implemented: this node never sends them,
    // and one received is counted and not answered.
    void on_reset(Peer& p, const dts::Dpdu& d) {
        p.unanswered = Ms(0);
        if (d.reset_ack && (p.reset == Reset::PLACED || p.reset == Reset::WAITING)) {
            full_reset(p);  // the initiator, on the ACK (MX C-0821 to C-0824)
            p.reset = Reset::NONE;
            ++p.reset_id;   // the next command takes the next value (MX C-0272, C-1173)
        }
        if (d.full_reset) {
            p.await_caller = false;  // the caller's reset: our ARQ data may go after it
            // A copy of the command acted on last is acknowledged again, not acted on again
            // (MX C-0271, C-1173). A pending command of ours stays pending (MX C-1175).
            if (p.last_reset_rx != d.reset_frame_id) {
                p.last_reset_rx = d.reset_frame_id;
                full_reset(p);
            }
            p.reset_ack_owed = true;  // MX C-0815, C-0256
            return;
        }
        if (d.reset_tx_win_rqst || d.reset_rx_win_cmnd) ++stats_.resync_ignored;
    }

    // No answer for link_timeout_ms (MX C-1250): D_CONNECTION_LOST to the CAS first, then the
    // connection ends and every C_PDU to the peer is rejected with reason 3 (MX C-0739, C-1251).
    void lose_link(uint32_t a, Peer& p) {
        ++stats_.links_lost;
        events_.push_back({Event::CONNECTION_LOST, a, 0, 0});
        reject_active(p, 3);
        for (auto& c : p.queue) done_.push_back({c.handle, false, 3});
        p.queue.clear();
        clear_arq(p);
        p.connected = false;
        p.drc = {};
        p.drc_waiting = p.drc_placed = false;
        p.reset = Reset::NONE;
        p.reset_ack_owed = false;
    }

    // ---- transmit side

    void on_ack(Peer& p, uint8_t rx_lwe, const Bytes& acks) {
        // RX LWE must lie within what we have sent: TX LWE to TX UWE + 1 (MX C-0780, C-0786).
        const uint64_t dist = uint8_t(rx_lwe - uint8_t(p.tx_lwe));
        if (dist > outstanding(p)) return;
        const uint64_t lwe = p.tx_lwe + dist;
        p.awaiting = false;
        p.unanswered = Ms(0);
        // Everything below RX LWE is acknowledged (MX C-0780, C-0781).
        for (uint64_t a = p.tx_lwe; a < lwe; ++a) ack_seg(p, a);
        // Set bits are positive acks (MX C-0202); every other D_PDU we sent and have no ack
        // for has failed, half duplex (MX C-0205, C-0908, C-0910, C-1121).
        for (size_t k = 0; k < acks.size() * 8; ++k) {
            const uint64_t a = lwe + 1 + k;
            if (a >= p.tx_next) break;
            if (acks[k / 8] & (1u << (k % 8))) ack_seg(p, a);
        }
        for (auto& [abs, s] : p.tx)
            if (s.state == Seg::OUTSTANDING) s.state = Seg::FAILED;
        p.tx_lwe = lwe;
        // Forget acknowledged segments below the new TX LWE.
        for (auto it = p.tx.begin(); it != p.tx.end() && it->first < p.tx_lwe;)
            it = p.tx.erase(it);
    }

    void ack_seg(Peer& p, uint64_t a) {
        auto it = p.tx.find(a);
        if (it == p.tx.end() || it->second.state == Seg::ACKED) return;
        it->second.state = Seg::ACKED;
        auto ct = p.active.find(it->second.handle);
        if (ct == p.active.end()) return;
        if (++ct->second.acked == ct->second.nseg) {
            if (!ct->second.rejected) done_.push_back({ct->first, true, 0});
            p.active.erase(ct);
        }
    }

    // Time to die (MX C-0857, C-0859, C-1124): a C_PDU not yet segmented is removed; one
    // already segmented is rejected at once, and its unacknowledged segments go as DROP PDUs.
    void expire_arq(Peer& p, TimePoint now) {
        for (auto it = p.queue.begin(); it != p.queue.end();) {
            if (it->ttd <= now) {
                done_.push_back({it->handle, false, 1});
                it = p.queue.erase(it);
            } else {
                ++it;
            }
        }
        for (auto& [h, c] : p.active) {
            if (c.rejected || c.ttd > now) continue;
            c.rejected = true;
            done_.push_back({h, false, 1});
            drop_segments(p, h);
        }
    }

    void drop_segments(Peer& p, uint64_t handle) {
        for (auto& [abs, s] : p.tx)
            if (s.handle == handle && s.state != Seg::ACKED) {
                s.drop = true;
                s.data.clear();
            }
    }

    // ---- receive side

    void on_data(Peer& p, const dts::Dpdu& d, bool data_ok) {
        p.ack_owed = true;  // every DATA-ONLY and DATA-ACK is acknowledged (MX C-0174, C-1126)
        p.unanswered = Ms(0);  // data from the peer is an answer (MX C-1250)
        if (!data_ok && !d.drop) return;  // positive ack only on a good segment CRC (MX C-0203, C-0204)
        const uint64_t dist = uint8_t(d.fsn - uint8_t(p.rx_base));
        if (dist >= 128) {  // behind RX LWE, or beyond the largest window (MX C-0777, C-0779)
            ++stats_.rx_dup;
            return;
        }
        const uint64_t a = p.rx_base + dist;
        if (!p.got.insert(a).second) {
            ++stats_.rx_dup;
            return;
        }
        RxSeg s;
        s.start = d.start;
        s.end = d.end;
        s.in_order = d.in_order;
        s.drop = d.drop;
        if (!d.drop) s.data = d.segment;
        p.rx.emplace(a, std::move(s));
        while (p.got.count(p.rx_base)) p.got.erase(p.rx_base++);  // MX C-0776
        reassemble(p, d.src);
    }

    // Join runs START..END of consecutive sequence numbers (MX C-0512 to C-0516). A run with
    // a DROP PDU is discarded (MX C-0184, C-1125). Without DELIVER IN ORDER a C_PDU goes up
    // when complete; with it, once RX LWE has passed its last segment, in sequence order
    // (MX C-0178, C-0179, C-1123).
    void reassemble(Peer& p, uint32_t src) {
        for (auto it = p.rx.begin(); it != p.rx.end();) {
            if (!it->second.start) {
                // A segment with no START before it: only possible behind RX LWE once its
                // C_PDU's start was lost to a discard; drop it.
                if (it->first < p.rx_base && (it == p.rx.begin())) {
                    it = p.rx.erase(it);
                    continue;
                }
                ++it;
                continue;
            }
            auto end = it;
            bool complete = false, drop = false;
            for (uint64_t a = it->first;; ++a) {
                if (end == p.rx.end() || end->first != a) break;
                drop |= end->second.drop;
                if (end->second.end) {
                    complete = true;
                    break;
                }
                ++end;
            }
            if (!complete) {
                ++it;
                continue;
            }
            const bool in_order = it->second.in_order;
            if (in_order && end->first >= p.rx_base) {
                ++it;
                continue;
            }
            Bytes c;
            for (auto k = it; k != std::next(end); ++k) c.insert(c.end(), k->second.data.begin(), k->second.data.end());
            it = p.rx.erase(it, std::next(end));
            if (!drop && !c.empty()) delivered_.push_back({src, std::move(c), true, false});
        }
    }

    // Non-ARQ reassembly keyed by type, source, C_PDU ID and size (MX C-0531, C-1076; types
    // 7 and 8 have separate ID spaces, MX C-0328, C-0359); copies of a C_PDU already
    // delivered are dropped until its window ends (MX C-1078).
    void on_nonarq(const dts::Dpdu& d, TimePoint now) {
        const bool exp = d.type == dts::EXP_NON_ARQ_DATA;
        const uint64_t key = (exp ? 1ull << 63 : 0) | uint64_t(d.src) << 32 | uint64_t(d.cpdu_id) << 16 | d.cpdu_size;
        if (rx_nonarq_done_.count(key)) return;
        if (size_t(d.seg_offset) + d.segment.size() > d.cpdu_size) return;
        auto& r = rx_nonarq_[key];
        if (r.have.empty()) {
            r.data.assign(d.cpdu_size, 0);
            r.have.assign(d.cpdu_size, false);
        }
        r.deadline = now + Ms(500) * std::max<int>(1, d.rx_window);
        for (size_t i = 0; i < d.segment.size(); ++i) {
            const size_t at = d.seg_offset + i;
            r.data[at] = d.segment[i];
            if (!r.have[at]) {
                r.have[at] = true;
                ++r.count;
            }
        }
        if (r.count == d.cpdu_size) {
            delivered_.push_back({d.src, std::move(r.data), false, exp});
            rx_nonarq_done_[key] = r.deadline;
            rx_nonarq_.erase(key);
        }
    }

    unsigned next_rand() {
        rng_ ^= rng_ << 13;
        rng_ ^= rng_ >> 17;
        rng_ ^= rng_ << 5;
        return rng_;
    }

    Config cfg_;
    Stats stats_;
    std::map<uint32_t, Peer> peers_;
    std::vector<std::pair<uint32_t, Cpdu>> nonarq_, expedited_;
    std::map<uint64_t, RxNonArq> rx_nonarq_;
    std::map<uint64_t, TimePoint> rx_nonarq_done_;
    std::vector<Delivered> delivered_;
    std::vector<Done> done_;
    std::vector<Event> events_;
    std::vector<uint8_t> timed_out_;
    uint64_t next_handle_ = 0;
    uint32_t nonarq_id_ = 0, exp_id_ = 0;
    unsigned fixed_tx_rate_ = 0;
    bool fixed_tx_long_ = false;
    unsigned tx_rate_ = 600;
    uint8_t tx_il_ = 1;
    std::optional<uint32_t> management_ack_peer_;
    bool carrier_ = false, transmitting_ = false;
    bool gated_ = false;          // channel access per peer: only open peers go in a transmission
    std::set<uint32_t> open_;
    TimePoint tx_from_{};
    Ms last_tx_len_{0};
    TimePoint quiet_since_{}, carrier_since_{};
    unsigned rng_;
};

}  // namespace gale::s5066::arq
