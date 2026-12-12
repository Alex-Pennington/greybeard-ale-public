// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include "s5066_dts.h"
#include <array>
#include <cmath>

namespace gale::s5066::drc {

// §C.6.4.1 footnote 5: 110A detects coding and interleaving automatically.
constexpr uint8_t initial = 3;
constexpr std::array<unsigned, 6> rates{75, 150, 300, 600, 1200, 2400};

// Tyr's §C.6.4.2 policy uses MIL-STD-188-110B Table XX fading-channel figures.
// Modem quality is measured on equalized probes (coded-bit mismatch odds at
// 75 bps). Table XX note 2 measures signal and noise powers over 3 kHz.
inline std::optional<uint8_t> advise(uint8_t rate, std::optional<double> quality,
                                    bool failed, unsigned& high) {
    constexpr std::array<double, 6> threshold{2, 5, 7, 7, 11, 18};
    const bool measured = quality && std::isfinite(*quality);
    if (failed || (measured && *quality < threshold[rate])) {
        high = 0;
        if (rate > 0) return rate - 1;
    } else if (size_t(rate) + 1 < rates.size() && measured && *quality >= threshold[rate + 1] + 3) {
        if (high < 3) ++high;
        if (high == 3) return rate + 1;
    } else {
        high = 0;
    }
    return {};
}

// §C.3.9 stop-and-wait and §C.6.4.2 Figure C-50, using independent RX/TX.
// The receiver recognizes each burst's mode and keeps the negotiated RX rate
// for advice. A duplicate valid message replays its acknowledgement.
struct Exchange {
    enum Phase { IDLE, REQUEST, ACCEPT, REFUSE, CONFIRM, WAIT_CONFIRM, CANCEL };
    Phase phase = IDLE;
    uint8_t tx = initial, rx = initial, target = initial;
    uint8_t tx_il = 1, rx_il = 1, target_il = 1;
    bool coupled = false;
    bool rate_refused = false, il_refused = false;
    unsigned high = 0;
    bool capable = false, heard_capability = false, advertised = false, null_data = false;
    std::optional<uint8_t> advice;
    uint8_t next_id = 0;
    int last_rx = 256;
    struct Message {
        uint16_t eow;
        uint8_t id;
        bool ack;
        uint8_t rate, il;
    };
    std::optional<Message> pending, reply, last_reply;
    bool ready = false;
    unsigned retries = 0;

    bool active() const { return phase != IDLE || reply.has_value(); }

    Message message(uint16_t eow, bool ack) { return {eow, next_id++, ack, tx, tx_il}; }

    void send(Phase next, uint16_t eow, bool ack = false) {
        phase = next;
        advice.reset();
        high = 0;
        pending = message(eow, ack);
        if (ack) last_reply = pending;
        ready = true;
        retries = 0;
    }

    void ack() {
        reply = message(0, true);
        last_reply = reply;
    }

    void accept_advice(dts::DrcRequest d) {
        if (active() || rate_refused || (il_refused && d.interleaving != tx_il) ||
            d.rate >= rates.size() || d.interleaving == 0 ||
            std::abs(int(d.rate) - int(tx)) != 1) return;
        target = d.rate;
        target_il = d.interleaving;
        coupled = d.other == 3;
        d.other = 0;
        send(REQUEST, *dts::encode_drc_request(d));
    }

    void finish(bool probe = false) {
        phase = IDLE;
        pending.reset();
        ready = false;
        null_data = probe;
        high = 0;
        advice.reset();
    }

    void receive(const dts::Dpdu& d, bool enabled) {
        if (last_rx == d.management_frame_id) {
            if (d.management_valid && last_reply) {
                if (pending && pending->id == last_reply->id) ready = true;
                else reply = last_reply;
            }
            return;
        }
        last_rx = d.management_frame_id;
        last_reply.reset();
        if (!d.management_valid) {
            if (!d.management_ack) return;
            if (phase == ACCEPT) {
                rx = target;
                rx_il = target_il;
                if (coupled) { tx = target; tx_il = target_il; }
                send(CONFIRM, *dts::encode_drc_response({3, 0}));
            } else if (phase == CONFIRM || phase == CANCEL) {
                finish(phase == CONFIRM);
            }
            return;
        }
        if (!d.management_extension.empty()) {
            ack();
            return;
        }
        if (auto req = dts::decode_drc_request(d.eow); req && req->other < 2) {
            if (phase != IDLE) {
                ack();
                return;
            }
            target = req->rate;
            target_il = req->interleaving;
            coupled = req->other == 1;
            const uint8_t refusal = !enabled ? 4 : target >= rates.size() ? 2 : !target_il ? 3 : 0;
            send(refusal ? REFUSE : ACCEPT, *dts::encode_drc_response(
                     {uint8_t(refusal ? 1 : 0), refusal}), true);
            return;
        }
        if (auto resp = dts::decode_drc_response(d.eow)) {
            if (phase == REQUEST && resp->response == 0) {
                ack(); // §C.6.4.2 [4] uses the old transmit settings.
                tx = target;
                tx_il = target_il;
                if (coupled || resp->reason == 1) { rx = target; rx_il = target_il; }
                phase = WAIT_CONFIRM;
                pending.reset();
                ready = false;
                return;
            }
            if (phase == REQUEST && resp->response == 1) {
                // §C.6.4.2: capability refusals stop attempts to change
                // that parameter for the remainder of this connection.
                rate_refused |= resp->reason == 2 || resp->reason == 4;
                il_refused |= resp->reason == 3 || resp->reason == 4;
                send(CANCEL, *dts::encode_drc_response({2, 0}), true);
                return;
            }
            if (phase == REFUSE && resp->response == 2) finish(true);
            if (phase == WAIT_CONFIRM && resp->response == 3) finish();
        }
        ack();
    }
};

} // namespace gale::s5066::drc
