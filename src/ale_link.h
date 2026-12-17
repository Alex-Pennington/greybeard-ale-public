// SPDX-License-Identifier: GPL-3.0-or-later
//
// 2G ALE link controller, MIL-STD-188-141 Appendix A (141B, as held in 141D Appendix A): the
// single-channel individual call, its three-way handshake (call, response, acknowledgment),
// the linked state with its wait-for-activity timer, and link termination by TWAS. LQA (the
// CMD LQA word, A.5.4.2) rides in the handshake; AMD (A.5.7.2) can ride in a call.
// docs/ale-link.md describes it and cites the sections.
//
// No sockets, no clock, no radio: the driver passes the time in (milliseconds on any
// monotonic scale), hands over decoded words, says when the channel is busy and when our own
// transmission has left the air, and takes the frames to transmit. src/ale_link.cpp drives it
// on audio; tests/ale_link_test.cpp drives two of them in virtual time.
//
// Pieces:
//   Tx         words -> 8-FSK audio, phase continuous, at 8 or 48 kHz (openALE's Modulator
//              for the symbols: Golay, interleave, triple redundancy).
//   Rx         audio -> words with the time each ended (openALE's Demodulator, one per
//              frequency offset searched; 48 kHz is decimated to 8 kHz first).
//   Level      a channel-busy detector on level (listen before transmit, A.5.4.7).
//   Controller the protocol.

#pragma once

#include "ale_aqc.h"
#include "freq_shift.h"
#include "Modem/ale2g_modem.h"
#include "FSK/ale_waveform.h"
#include "Word/ale_word.h"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <deque>
#include <functional>
#include <map>
#include <memory>
#include <optional>
#include <string>
#include <utility>
#include <vector>

namespace gale::alelink {

// ---------------------------------------------------------------- timing (Table A-XV)

constexpr double TW = 392.0 / 3.0;  // on-air word, 130.67 ms
constexpr double TRW = 392.0;       // redundant word: one 49-symbol frame (3 Tw)
constexpr double TLWW = TRW;        // last word wait
constexpr double AQC_PSK_TAIL_MS = 56;  // optional post-PART2 sequence and guards, A.5.8.1.6.1
constexpr double TDRW = 2 * TRW;    // detect redundant word period, 784 ms
constexpr double TS_MAX = 50000;     // maximum scan period Ts max, 50 s (Table A-XV): the longest scanning call
// A frame is over when its audio has gone Tlww plus end_ms past its last word (docs/ale-link.md, "The
// protocol as built", "A frame's end"). When the driver reports the audio it has heard (Controller::heard),
// that is read on the audio's own time, so a receive feed held upstream does not end a frame its next word
// is still in. When no audio comes at all, the clock ends the frame this much later: the receive feed has
// stopped. Our choice: longer than any hold of a working feed, and the frame's words are kept.
constexpr double FEED_STALL_MS = 1000;

// The demodulator's own lag, known from its code: openALE's WordGridTracker reports a word that
// needed no Golay correction once the decode one symbol (64 samples at 8 kHz, 8 ms) past its
// best-aligned candidate has run (third_party/openALE/src/Modem/word_grid_tracker.cpp,
// process_candidate). A corrected word waits up to three symbols from its first candidate, which
// is not a fixed time after its end. docs/ale-link.md, "The reply's start".
constexpr double DEMOD_COMMIT_MS = 8.0;
// The most a word's decode can come early of its end: the tracker's best candidate is the one that
// decodes best, and a decode is shift-tolerant to about half a symbol (32 samples at 8 kHz, 4 ms),
// so its window can end up to that much before the word does (word_grid_tracker.cpp,
// try_emit_decoded_). The only term that makes the reply's start read early once the call's end is
// the player's (docs/ale-link.md, "The reply's start").
constexpr double DECODE_EARLY_MS = 4.0;

// Word types (Table A-II), as openALE numbers them.
using ale::PreambleType;

// ---------------------------------------------------------------- addresses

inline bool basic38(char c) { return (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '@' || c == '?'; }

// An individual address: 1 to 15 Basic-38 characters, no '@' (the stuffing character,
// A.5.2.4.4). Upper-cased.
inline bool valid_address(std::string& a) {
    if (a.empty() || a.size() > 15) return false;
    for (char& c : a) {
        if (c >= 'a' && c <= 'z') c = char(c - 'a' + 'A');
        if (!basic38(c) || c == '@') return false;
    }
    return true;
}

inline uint32_t chars21(const char* c) {
    return (uint32_t(uint8_t(c[0]) & 0x7F) << 14) | (uint32_t(uint8_t(c[1]) & 0x7F) << 7) | (uint8_t(c[2]) & 0x7F);
}

inline std::string payload_chars(uint32_t p) {
    std::string s;
    s += char((p >> 14) & 0x7F);
    s += char((p >> 7) & 0x7F);
    s += char(p & 0x7F);
    return s;
}

// A word as 24 bits: preamble in 23..21, payload in 20..0.
inline uint32_t word24(PreambleType t, uint32_t payload) { return (uint32_t(t) & 7u) << 21 | (payload & 0x1FFFFF); }

// The address field (A.5.2.4.4): the first word carries `first` and three characters; the
// rest go in DATA, REP, DATA, REP words, the last padded with '@'.
inline std::vector<uint32_t> address_words(PreambleType first, const std::string& addr) {
    std::string a = addr;
    while (a.size() % 3) a += '@';
    std::vector<uint32_t> w;
    for (size_t i = 0; i < a.size(); i += 3) {
        PreambleType t = i == 0 ? first : ((i / 3) % 2 == 1 ? PreambleType::DATA : PreambleType::REP);
        w.push_back(word24(t, chars21(a.data() + i)));
    }
    return w;
}

// MIL-STD-188-141B A.5.2.4.4, .7, .8 and A.5.5.4.3-.5.
// Keep special addresses intact, including the significant trailing @.
enum class CallKind { individual, group, all, any, invalid };
using Members = std::vector<std::string>;

inline bool individual(const std::string& a) {
    return !a.empty() && a.size() <= 15 &&
           a.find_first_not_of("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789") == std::string::npos;
}

inline CallKind special(const std::string& a) {
    if (a.size() != 3 || a.front() != '@') return CallKind::invalid;
    if (a == "@?@" || (a.back() == '@' && individual(a.substr(1, 1)))) return CallKind::all;
    if (a == "@@?" || individual(a.substr(a[1] == '@' ? 2 : 1))) return CallKind::any;
    return CallKind::invalid;
}

inline bool selects(const std::string& a, const std::string& self) {
    if (a == "@?@" || a == "@@?") return true;
    const auto suffix = a.back() == '@' ? a.substr(1, 1) : a.substr(a[1] == '@' ? 2 : 1);
    return self.size() >= suffix.size() && self.compare(self.size() - suffix.size(), suffix.size(), suffix) == 0;
}

inline size_t address_length(const std::string& a) { return (a.size() + 2) / 3; }

// A.5.5.4.3.1-.2, .4 and .5. Global selectors stand alone.
inline CallKind collective(const Members& members) {
    if (members.empty()) return CallKind::invalid;
    const auto kind = individual(members.front()) ? CallKind::group : special(members.front());
    if (kind == CallKind::invalid || (kind == CallKind::group && members.size() == 1)) return CallKind::invalid;
    Members first;
    size_t words = 0;
    for (const auto& a : members) {
        if (kind == CallKind::group ? !individual(a) : special(a) != kind) return CallKind::invalid;
        if (members.size() > 1 && (a == "@?@" || a == "@@?")) return CallKind::invalid;
        words += address_length(a);
        auto prefix = a.substr(0, 3);
        if (std::find(first.begin(), first.end(), prefix) == first.end()) first.push_back(prefix);
    }
    return words <= 12 && first.size() <= 5 ? kind : CallKind::invalid;
}

// A.5.5.4.3.1-.2, .3.6, .4-.5. Single addresses use the individual TO cycle.
inline std::vector<uint32_t> calling_cycle(const Members& members, double scan_ms = 0) {
    using P = PreambleType;
    std::vector<uint32_t> w, first;
    for (const auto& a : members) {
        auto p = address_words(P::TO, a).front() & 0x1fffff;
        if (std::find(first.begin(), first.end(), p) == first.end()) first.push_back(p);
    }
    // Annex B: Tsc = n Tc1 >= Ts. Finish a whole rotation.
    const size_t count = first.size() * size_t(std::ceil(scan_ms / (first.size()*TRW)));
    for (size_t i = 0; i < count; ++i)
        w.push_back(word24(members.size() == 1 ? P::TO : i % 2 ? P::REP : P::THRU, first[i % first.size()]));
    bool after_to = false;
    for (int repeat = 0; repeat < 2; ++repeat) {
        for (const auto& a : members) {
            auto words = address_words(after_to ? P::REP : P::TO, a);
            w.insert(w.end(), words.begin(), words.end());
            after_to = members.size() > 1 && (words.back() >> 21) == unsigned(P::TO);
        }
    }
    return w;
}

// A.5.5.4.1.2-.3, .3.4-.5 and .5. Boundaries in ms from the call end.
// Index zero is tuning. The final boundary is Twrn. Twan adds two Trw.
inline std::vector<double> slot_edges(CallKind kind, const Members& members,
                                      const std::string& caller, bool lqa) {
    std::vector<double> edges{0};
    if (kind == CallKind::any) {
        for (int i = 1; i <= 17; ++i) edges.push_back(i * (lqa ? 23 : 20) * TW);
    } else {
        const int base = 5 + 6 * int(address_length(caller)) + (lqa ? 3 : 0);
        int ticks = base + 3 * int(address_length(caller));
        edges.push_back(ticks * TW);
        for (auto i = members.rbegin(); i != members.rend(); ++i) {
            ticks += base + 3 * int(address_length(*i));
            edges.push_back(ticks * TW);
        }
    }
    return edges;
}

// ---------------------------------------------------------------- LQA (A.5.4.1, A.5.4.2)

struct Lqa {
    uint8_t ber = 31;    // 0-30 (Table A-XIII), 31 no value
    uint8_t sinad = 31;  // dB 0-30, 31 no value
    uint8_t mp = 7;      // 7 not measured (A.5.4.2.3)
    bool valid() const { return ber != 31 || sinad != 31; }
};

// CMD LQA (Table A-XIV): CMD preamble, 'a', KA1, MP (3), SINAD (5), BER (5), W1 first.
inline uint32_t lqa_word(const Lqa& q, bool ka1) {
    return word24(PreambleType::CMD, (uint32_t('a') << 14) | (ka1 ? 1u << 13 : 0u) | (uint32_t(q.mp & 7) << 10) |
                                         (uint32_t(q.sinad & 31) << 5) | (q.ber & 31u));
}

// Per-frame measurement: BER as the mean count of non-unanimous votes per word, 48 for a word
// with an uncorrectable half (A.5.4.1.1), as a code capped at 30 (Table A-XIII is held only as
// an image here; the cap follows the openALE fork's reading of it, see docs/ale-link.md);
// SINAD as the mean of the words' SINAD (A.5.4.1.2), 0 to 30 dB.
struct LqaMeter {
    double votes = 0, sinad = 0;
    int words = 0, sinad_n = 0;
    void add(bool decoded, unsigned unanimous, double sinad_db) {
        ++words;
        votes += decoded ? 48.0 - std::min(48u, unanimous) : 48.0;
        if (decoded) {
            sinad += sinad_db;
            ++sinad_n;
        }
    }
    Lqa result() const {
        Lqa q;
        if (!words) return q;
        q.ber = uint8_t(std::min(30.0, std::round(votes / words)));
        if (sinad_n) q.sinad = uint8_t(std::clamp(std::round(sinad / sinad_n), 0.0, 30.0));
        return q;
    }
};

// ---------------------------------------------------------------- transmit audio

// One frame of words as audio: 49 symbols of 8 ms per word (one Trw), 8-FSK, phase continuous.
// `amplitude` is the peak, in s16 units.
inline std::vector<int16_t> modulate(const std::vector<uint32_t>& words, unsigned rate, double amplitude,
                                     double& phase) {
    ale::ALE2GModem::Modulator mod;
    for (uint32_t w24 : words) {
        ale::ALEWord w;
        w.type = PreambleType((w24 >> 21) & 7);
        w.raw_payload = w24 & 0x1FFFFF;
        mod.enqueue_word(w);
    }
    const unsigned per_sym = rate / 125;
    std::vector<int16_t> out;
    out.reserve(words.size() * 49 * per_sym);
    uint8_t sym[49];
    while (mod.pull_symbol_frame(sym)) {
        for (int s = 0; s < 49; ++s) {
            const double f = ale::SYMBOL_TO_FREQ[sym[s]];
            for (unsigned i = 0; i < per_sym; ++i) {
                out.push_back(int16_t(std::lround(amplitude * std::sin(phase))));
                phase += 2 * M_PI * f / rate;
                if (phase > 2 * M_PI) phase -= 2 * M_PI;
            }
        }
    }
    return out;
}

// ---------------------------------------------------------------- receive

struct RxWord {
    PreambleType type = PreambleType::UNKNOWN;
    uint32_t payload = 0;
    bool valid = false;      // passed FEC, the vote or soft gate, and the character set
    bool uncorrectable = false;
    unsigned unanimous = 0;  // of 48
    unsigned fec = 0;
    double sinad_db = 0;
    double t_end = 0;        // ms, when the word ended (to the chunk the driver pushed)
    double offset_hz = 0;
    bool aqc = false;
};

// 48 kHz to 8 kHz: windowed-sinc low-pass at 3.4 kHz, then every sixth sample.
class Decimator {
public:
    explicit Decimator(unsigned factor) : m_(factor) {
        if (m_ <= 1) return;
        const int n = 16 * int(m_) + 1;
        const double fc = 3400.0 / (8000.0 * m_);  // cycles per input sample
        h_.resize(n);
        double sum = 0;
        for (int i = 0; i < n; ++i) {
            const double x = i - (n - 1) / 2.0;
            const double sinc = x == 0 ? 2 * fc : std::sin(2 * M_PI * fc * x) / (M_PI * x);
            const double w = 0.42 - 0.5 * std::cos(2 * M_PI * i / (n - 1)) + 0.08 * std::cos(4 * M_PI * i / (n - 1));
            h_[i] = sinc * w;
            sum += h_[i];
        }
        for (auto& v : h_) v /= sum;
        hist_.assign(n, 0.0);
    }
    // The filter's delay: a symmetric FIR of 16 m + 1 taps delays by 8 m input samples, 1 ms;
    // none at 8 kHz (no filter).
    double delay_ms() const { return m_ <= 1 ? 0.0 : (h_.size() - 1) / 2.0 * 1000.0 / (8000.0 * m_); }

    // Appends the output samples for `n` input samples to `out`.
    void process(const int16_t* in, size_t n, std::vector<int16_t>& out) {
        if (m_ <= 1) {
            out.insert(out.end(), in, in + n);
            return;
        }
        const size_t len = h_.size();
        for (size_t k = 0; k < n; ++k) {
            hist_[pos_] = in[k];
            pos_ = (pos_ + 1) % len;
            if (++phase_ < m_) continue;
            phase_ = 0;
            double acc = 0;
            for (size_t i = 0; i < len; ++i) acc += h_[i] * hist_[(pos_ + i) % len];
            out.push_back(int16_t(std::clamp(std::lround(acc), -32768L, 32767L)));
        }
    }

private:
    unsigned m_;
    std::vector<double> h_, hist_;
    size_t pos_ = 0;
    unsigned phase_ = 0;
};

// One demodulator per frequency offset; a word is reported once per word slot, by the first
// branch to decode it. max_fec: words needing more Golay corrections than this, both halves
// together, are reported as not valid (ale-rx's default is 3).
class Rx {
public:
    using Callback = std::function<void(const RxWord&)>;

    Rx(const std::vector<double>& offsets, unsigned max_fec, Callback cb, bool aqc_enabled = false)
        : max_fec_(max_fec), cb_(std::move(cb)) {
        for (double off : offsets) branches_.push_back(std::make_unique<Branch>(off));
        for (auto& b : branches_) {
            Branch* bp = b.get();
            if (aqc_enabled) bp->demod.set_alternate_word_validator(aqc::receive_word);
            bp->demod.set_word_callback([this, bp](const ale::ALEWord& w) { word(w, bp->offset_hz); });
        }
    }

    // Use one unshifted branch even when several offsets are searched.
    bool set_spectrum_callback(ale::ALE2GModem::Demodulator::SpectrumCallback cb) {
        for (auto& b : branches_) {
            if (b->offset_hz != 0) continue;
            b->demod.set_spectrum_callback(std::move(cb));
            return true;
        }
        return false;
    }

    // 8 kHz samples; `t_end` is the time of the last of them (ms).
    void push(const int16_t* x, size_t n, double t_end) {
        t_ = t_end;
        shifted_.resize(n);
        for (auto& b : branches_) {
            if (b->offset_hz == 0) {
                b->demod.push_samples(x, uint32_t(n));
            } else {
                b->shift.process(x, shifted_.data(), uint32_t(n));
                b->demod.push_samples(shifted_.data(), uint32_t(n));
            }
        }
    }

private:
    struct Branch {
        double offset_hz;
        FreqShift shift;
        ale::ALE2GModem::Demodulator demod;
        explicit Branch(double off) : offset_hz(off), shift(-off, 8000) {}
    };

    void word(const ale::ALEWord& w, double off) {
        // The same slot from another branch (within half a word): already reported.
        const bool clean_aqc_takeover = w.alternate_format && w.fec_errors == 0 && last_valid_corrected_;
        if (t_ - last_valid_t_ < TRW / 2 && w.valid && !clean_aqc_takeover) return;
        RxWord r;
        r.type = w.type;
        r.payload = w.raw_payload & 0x1FFFFF;
        r.valid = w.valid && w.fec_errors <= max_fec_;
        r.uncorrectable = w.golay_uncorrectable;
        r.unanimous = w.unanimous_votes;
        r.fec = w.fec_errors;
        r.sinad_db = w.sinad_db;
        r.t_end = t_;
        r.offset_hz = off;
        r.aqc = w.alternate_format;
        if (r.valid) {
            last_valid_t_ = t_;
            last_valid_corrected_ = r.fec > 0;
        } else if (t_ - last_any_t_ < TRW / 2) return;
        last_any_t_ = t_;
        cb_(r);
    }

    unsigned max_fec_;
    Callback cb_;
    std::vector<std::unique_ptr<Branch>> branches_;
    std::vector<int16_t> shifted_;
    double t_ = 0, last_valid_t_ = -1e18, last_any_t_ = -1e18;
    bool last_valid_corrected_ = false;
};

// Channel busy on level (listen before transmit, A.5.4.7): the power of each block of
// `block_ms`, against a noise floor. Busy while a block is more than `margin_db` over the floor,
// and `hang_ms` after. A block holding digital silence (our own transmission: the receiver is
// muted), even in part, is skipped. The floor goes down only to the median block of the last
// `settle_ms` of blocks in a row with none skipped, so most of that stretch must be quieter
// before the floor follows it; otherwise it rises 0.5 dB a second. A muted span (3 blocks in a
// row) starts the run over. One low block, or a few, cannot drag the floor down: the 1 to 3 blocks at our own
// key's onset read 6 to 14 dB under the channel's noise with too few zero samples to be
// skipped, and when the floor followed them down at once, plain noise read busy for up to
// 21 s after our key (choice 6, 2026-12-01, docs/ale-link.md "Listen before transmit and the
// floor"). margin_db <= 0 turns it off.
class Level {
public:
    Level(double margin_db, double block_ms = 100, double hang_ms = 300, double settle_ms = 1000)
        : margin_(std::pow(10.0, margin_db / 10.0)), on_(margin_db > 0), block_(size_t(8 * block_ms)),
          hang_ms_(hang_ms), settle_(std::max<size_t>(1, size_t(std::lround(settle_ms / block_ms)))) {}

    // LOCAL-TX can end before TXDONE. Freeze learning through both, then allow
    // 250 ms for measured RX recovery. Keep checking for peers during the guard.
    void local_tx(bool active, double now, bool transmitting = false) {
        const bool freeze = active || transmitting;
        if (freeze != frozen_) {
            frozen_ = freeze;
            if (!freeze) resume_at_ = now + 250;
            run_.clear();
        }
        if (local_tx_ == active) return;
        local_tx_ = active;
        acc_ = 0;
        count_ = zeros_ = muted_run_ = 0;
    }

    void push(const int16_t* x, size_t n, double t_end) {
        if (!on_ || local_tx_) return;
        for (size_t i = 0; i < n; ++i) {
            acc_ += double(x[i]) * x[i];
            if (std::abs(int(x[i])) < 2) ++zeros_;
            if (++count_ < block_) continue;
            const double p = acc_ / count_;
            const double t = t_end - double(n - 1 - i) / 8.0;
            const bool muted = zeros_ > block_ / 100;
            acc_ = 0;
            count_ = 0;
            zeros_ = 0;
            const double floor_before = floor_;
            hist_.push_back({t, p, floor_before, muted});
            while (hist_.size() > HIST_BLOCKS) hist_.pop_front();
            if (muted) {
                // A muted span (our key) starts the run over; a lone block of quiet noise that only
                // reads muted is skipped and the run goes on.
                if (++muted_run_ >= MUTED_SPAN) run_.clear();
                continue;
            }
            muted_run_ = 0;
            // Use block start so queued audio and a block straddling recovery cannot seed the median.
            if (!frozen_ && t - block_ / 8.0 >= resume_at_) learn(p);
            last_p_ = p;
            if (floor_ > 0 && p > floor_ * margin_) busy_until_ = t + hang_ms_;
        }
    }
    bool busy(double now) const { return on_ && now < busy_until_; }
    // A HOLD can arrive just as the far station keys. Require a whole detector
    // block received since the request before trusting a quiet reading.
    bool observed_since(double t) const {
        return !on_ || (!hist_.empty() && hist_.back().t - block_ / 8.0 >= t);
    }
    double floor_db() const { return floor_ > 0 ? 10 * std::log10(floor_) : -999; }
    double last_db() const { return last_p_ > 0 ? 10 * std::log10(last_p_) : -999; }

    std::string readings() const {
        char b[128];
        std::snprintf(b, sizeof b, "level=%.1f floor=%.1f over=%.1f busy_db=%.1f",
                      last_db(), floor_db(), last_db() - floor_db(), 10 * std::log10(margin_));
        return b;
    }

    // What the detector read over a span heard (a received frame, t0 to t1 on the push clock):
    // the mean power of the blocks wholly inside it, none muted, against the floor before the
    // first of them, as the busy test compares them. Nothing when no such block is kept (the
    // last 30 s are).
    struct Span {
        double level_db, floor_db, over_db;
        int blocks;
    };
    std::optional<Span> span(double t0, double t1) const {
        const double len = block_ / 8.0;
        double sum = 0, fl = 0;
        int n = 0;
        for (const auto& b : hist_) {
            if (b.t - len < t0 || b.t > t1 || b.muted) continue;
            if (n == 0) fl = b.floor_before;
            sum += b.p;
            ++n;
        }
        if (n == 0 || fl <= 0 || sum <= 0) return std::nullopt;
        const double lv = 10 * std::log10(sum / n), f = 10 * std::log10(fl);
        return Span{lv, f, lv - f, n};
    }

private:
    void learn(double p) {
        run_.push_back(p);
        if (run_.size() > settle_) run_.pop_front();
        double low = 0;
        if (run_.size() == settle_) {
            std::vector<double> m(run_.begin(), run_.end());
            std::nth_element(m.begin(), m.begin() + long(m.size() / 2), m.end());
            low = m[m.size() / 2];
        }
        if (floor_ <= 0) floor_ = p;  // the first block heard
        else if (low > 0 && low < floor_) floor_ = low;
        else floor_ *= std::pow(10.0, 0.05 * block_ / 8000.0);  // +0.5 dB/s
    }

    struct Block {
        double t, p, floor_before;
        bool muted;
    };
    static constexpr size_t HIST_BLOCKS = 300;
    static constexpr size_t MUTED_SPAN = 3;  // muted blocks in a row that start the run over
    double margin_;
    bool on_;
    bool local_tx_ = false, frozen_ = false;
    double resume_at_ = -1e18;
    size_t block_, count_ = 0, zeros_ = 0;
    double hang_ms_;
    size_t settle_, muted_run_ = 0;
    std::deque<double> run_;  // the last settle_ blocks' power, none skipped between them
    std::deque<Block> hist_;  // every block of the last HIST_BLOCKS, for span()
    double acc_ = 0, floor_ = 0, last_p_ = 0, busy_until_ = -1e18;
};

// ---------------------------------------------------------------- a received frame

// The words of one transmission, read as calling cycle (TO), message (CMD with DATA/REP)
// and conclusion (TIS or TWAS) (A.5.2.5, A.5.2.4.4).
struct Frame {
    std::vector<std::string> to;  // addresses in the calling cycle (distinct)
    Members leading;  // in wire order, including repeats (A.5.5.4.3.4)
    bool group_scan = false, group_rep = false;
    PreambleType concl = PreambleType::UNKNOWN;  // TIS or TWAS, UNKNOWN when none
    std::string from;             // the conclusion's address
    bool has_lqa = false, lqa_ka1 = false;
    Lqa their_lqa;                // the CMD LQA the frame carried
    std::string amd;              // AMD text, if any
    Lqa measured;                 // our measurement of the frame
    double t_first_end = 0, t_last_end = 0;
    unsigned first_fec = 0;       // Golay corrections of the first valid word
    int lead_slots = -1;          // word slots from the first valid word to the first that is not in
                                  // its calling cycle (CMD, TIS, TWAS); -1 when the first valid word
                                  // is not a TO word, or no such word follows
    int words = 0, valid_words = 0;
    std::optional<aqc::UnitKind> aqc_kind;
    unsigned aqc_resource = 15;
    std::optional<aqc::MeetMe> aqc_channel;
};

inline Frame parse_frame(const std::vector<RxWord>& ws) {
    Frame f;
    LqaMeter meter;
    std::string addr;
    enum { NONE, TO, CONCL, AMD } cur = NONE;
    auto close_addr = [&]() {
        if (addr.empty() || addr.front() != '@')
            while (!addr.empty() && addr.back() == '@') addr.pop_back();
        if (cur == TO && !addr.empty()) f.leading.push_back(addr);
        if (cur == TO && !addr.empty() && std::find(f.to.begin(), f.to.end(), addr) == f.to.end()) f.to.push_back(addr);
        if (cur == CONCL) f.from = addr;
        addr.clear();
    };
    for (const auto& w : ws) {
        ++f.words;
        meter.add(w.valid && !w.uncorrectable, w.unanimous, w.sinad_db);
        if (!w.valid) continue;
        if (!f.valid_words) {
            f.t_first_end = w.t_end;
            f.first_fec = w.fec;
            if (w.type == PreambleType::TO) f.lead_slots = 0;
        } else if (f.lead_slots == 0 && cur == TO &&
                   (w.type == PreambleType::CMD || w.type == PreambleType::TIS || w.type == PreambleType::TWAS)) {
            f.lead_slots = int(std::lround((w.t_end - f.t_first_end) / TRW));
            if (f.lead_slots == 0) f.lead_slots = -1;  // two words in one slot: not read
        }
        f.t_last_end = w.t_end;
        ++f.valid_words;
        const std::string c = payload_chars(w.payload);
        switch (w.type) {
            case PreambleType::THRU:
                f.group_scan = true;
                break;
            case PreambleType::FROM:
                close_addr();
                cur = NONE;
                break;
            case PreambleType::TO:
                close_addr();
                cur = TO;
                addr = c;
                break;
            case PreambleType::TIS:
            case PreambleType::TWAS:
                close_addr();
                cur = CONCL;
                f.concl = w.type;
                addr = c;
                break;
            case PreambleType::DATA:
            case PreambleType::REP:
                // A.5.5.4.3.4: late entry can start on the substituted
                // TO. A following THRU instead identifies scan rotation.
                if (f.valid_words == 1 && w.type == PreambleType::REP &&
                    ws.size() > 1 && ws[1].type != PreambleType::THRU) {
                    cur = TO;
                    f.group_rep = true;
                }
                // A.5.5.4.3.2: REP immediately after TO starts the next
                // address. REP after DATA still extends a long address.
                if (cur == TO && w.type == PreambleType::REP && addr.size() == 3) {
                    close_addr();
                    f.group_rep = true;
                }
                if (cur == TO || cur == CONCL) addr += c;
                else if (cur == AMD) f.amd += c;
                break;
            case PreambleType::CMD: {
                close_addr();
                const unsigned c1 = (w.payload >> 14) & 0x7F;
                if (c1 == 'a') {  // LQA (A.5.4.2)
                    f.has_lqa = true;
                    f.lqa_ka1 = (w.payload >> 13) & 1;
                    f.their_lqa.mp = (w.payload >> 10) & 7;
                    f.their_lqa.sinad = (w.payload >> 5) & 31;
                    f.their_lqa.ber = w.payload & 31;
                    cur = NONE;
                } else if (c1 >= 0x20 && c1 <= 0x5F) {  // AMD: Expanded-64 characters (A.5.7.2.3)
                    cur = AMD;
                    if (!f.amd.empty()) f.amd += '\n';
                    f.amd += c;
                } else {
                    cur = NONE;  // other commands: not read here
                }
                break;
            }
            default:
                break;
        }
    }
    close_addr();
    while (!f.amd.empty() && f.amd.back() == ' ') f.amd.pop_back();
    f.measured = meter.result();
    return f;
}

inline Frame parse_aqc_frame(const std::vector<RxWord>& words) {
    Frame frame;
    LqaMeter meter;
    std::vector<std::uint32_t> raw;
    bool baseline_command_word = false;
    for (const auto& word : words) {
        ++frame.words;
        meter.add(word.valid && !word.uncorrectable, word.unanimous, word.sinad_db);
        if (!word.valid) continue;
        if (!word.aqc) {
            if (raw.size() < 4) return {};
            baseline_command_word = true;
        }
        if (!frame.valid_words) {
            frame.t_first_end = word.t_end;
            frame.first_fec = word.fec;
        }
        frame.t_last_end = word.t_end;
        ++frame.valid_words;
        raw.push_back((static_cast<unsigned>(word.type) << 21) | word.payload);
    }
    if (raw.size() == 8) {
        const auto target = aqc::read_address(raw[0], raw[1]);
        const auto source = aqc::read_address(raw[2], raw[3]);
        if (target && target->type == aqc::Type::to && target->first_data == 1 &&
            target->second_data == 15 && source && source->type == aqc::Type::inlink &&
            source->first_data == 9 && source->second_data == 14) {
            frame.aqc_channel = aqc::read_meetme({raw[4], raw[5], raw[6], raw[7]});
            // The validated envelope can be rejected without accepting
            // any dial or mode from a failed command section.
            frame.aqc_kind = aqc::UnitKind::channel_definition;
            frame.to.push_back(target->address);
            frame.from = source->address;
            frame.measured = meter.result();
            return frame;
        }
    }
    if (baseline_command_word) return {};
    const auto decoded = aqc::read_unit_frame(raw);
    if (!decoded) return {};
    frame.aqc_kind = decoded->kind;
    frame.from = decoded->source.address;
    if (decoded->source.type == aqc::Type::tis) frame.concl = PreambleType::TIS;
    if (decoded->source.type == aqc::Type::twas) frame.concl = PreambleType::TWAS;
    if (decoded->destination) {
        frame.to.push_back(decoded->destination->address);
        frame.aqc_resource = decoded->destination->second_data;
    }
    frame.measured = meter.result();
    return frame;
}

// ---------------------------------------------------------------- the controller

struct Config {
    std::string self;               // own address
    double twr_ms = 10 * TW;        // wait for reply: 10 Tw, Annex B's largest ("slower equipment, if not first")
    double twt_ms = 2000;           // listen before transmit (A.5.4.7.1: at least 2 s on a channel not only ALE)
    double twa_ms = 30000;          // wait for activity, linked (Table A-XV typical); 0: off
    unsigned call_tries = 2;        // calls without a response before the attempt fails
    double busy_max_ms = 60000;     // a call that finds the channel busy this long fails
    double retry_jitter_ms = 2000;  // a repeated call waits a random 0 to this long more, so two
                                    // stations whose calls crossed do not cross again (our choice)
    double end_ms = 150;            // after the last word plus Tlww: decode allowance before a frame is over
    bool aqc_enabled = false;      // accept individual AQC setup frames as well as baseline
    std::uint16_t aqc_resources = 1u << aqc::undeclared_resource;
    bool poll_lqa = false;           // opt in to the individual poll and its response request
    bool lqa = true;                // calls ask for LQA (KA1 = 1); acknowledgments carry ours
    bool twas_on_twa = true;        // Twa expiry sends a TWAS (A.5.5.3.5.2, recommended)
    bool phase = true;              // replies keep the received redundant word phase (Trwp, Annex B)
    double tt_ms = 8 * TW;          // tune time Tt of a scanning called station: a scanning call waits
                                    // Twrt = Twr + Tt for the response (A.5.5.3.1; Annex B, "first try
                                    // default value shall be 8 Tw")
    bool accept_all = true, accept_any = true;  // A.5.5.4.4-.5
    double rx_lag_ms = 0;           // the driver's known delay before the decoder (the decimator's)
};

// Where the reply to our call started, measured at the caller after the call's end
// (docs/ale-link.md, "The reply's start"): the reply's first valid word was decoded `decoded_ms`
// after our call left the air; less that word's length on the air (Trw) and the lag this code
// knows (`lag_ms`: the driver's rx_lag_ms, and DEMOD_COMMIT_MS when the word needed no Golay
// correction), it started `ms` after the call's end. `fec`: that word's corrections; with any,
// the demodulator's lag is not a fixed time and is not taken off.
// `first_lost`: the response's calling cycle (our address twice, Tlc = 2 Tc) holds fewer word
// slots from its first valid word than it should, so that word is not the response's first: the
// start reads late by Trw for each word lost, and it is not moved earlier.
// `call_end_played`: the call's end was the player's start plus the frame's length (TXDONE with
// end=), never later than the audio's end; else it was the key's end (TXDONE) or, on stdout, the pipe
// drained plus --out-latency-ms, either of which can come after the audio's end by an amount not
// bounded here, so the start can read early by that much (tx_tail).
struct ReplyStart {
    double ms = 0, decoded_ms = 0, lag_ms = 0, tune_ms = 0;
    unsigned fec = 0;
    bool first_lost = false;
    bool call_end_played = false;
};

struct Event {
    enum Kind { LINKED, FAILED, UNLINKED, CALLED, SILENT, AMD, TX_START, TX_END, FRAME, STATE, HELD, CHANNEL_OFFER, CHANNEL_REFUSED, CHANNEL_RESULT, POLLED } kind;
    std::string peer;
    std::string text;  // reason, AMD text, or detail
    bool caller = false;
    Lqa rx, tx;        // LINKED: our measurement of the peer, and the peer's of us
    double t = 0;
    double t_from = 0;  // FRAME: its first word's start, on the same clock as t
};

inline const char* kind_name(Event::Kind k) {
    switch (k) {
        case Event::LINKED: return "LINKED";
        case Event::FAILED: return "FAILED";
        case Event::UNLINKED: return "UNLINKED";
        case Event::CALLED: return "CALLED";
        case Event::SILENT: return "SILENT";
        case Event::AMD: return "AMD";
        case Event::TX_START: return "TX";
        case Event::TX_END: return "TXEND";
        case Event::FRAME: return "FRAME";
        case Event::STATE: return "STATE";
        case Event::HELD: return "HELD";
        case Event::CHANNEL_OFFER: return "CHANNEL_OFFER";
        case Event::CHANNEL_REFUSED: return "CHANNEL_REFUSED";
        case Event::CHANNEL_RESULT: return "CHANNEL_RESULT";
        case Event::POLLED: return "POLLED";
    }
    return "?";
}

class Controller {
public:
    enum class Hs { NONE, LBT, CALL_TX, WAIT_RESPONSE, ACK_TX, RESPOND_TX, WAIT_ACK, TERM_TX, CHANNEL_TX, CHANNEL_WAIT, CHANNEL_DECIDE, CHANNEL_REPLY_TX };

    static const char* hs_name(Hs h) {
        switch (h) {
            case Hs::NONE: return "available";
            case Hs::LBT: return "listening";
            case Hs::CALL_TX: return "calling";
            case Hs::WAIT_RESPONSE: return "awaiting response";
            case Hs::ACK_TX: return "acknowledging";
            case Hs::RESPOND_TX: return "responding";
            case Hs::WAIT_ACK: return "awaiting acknowledgment";
            case Hs::TERM_TX: return "terminating";
            case Hs::CHANNEL_TX: return "channel-offer";
            case Hs::CHANNEL_WAIT: return "channel-wait";
            case Hs::CHANNEL_DECIDE: return "channel-decide";
            case Hs::CHANNEL_REPLY_TX: return "channel-reply";
        }
        return "?";
    }

    struct Link {
        bool broadcast = false;
        bool caller = false;
        bool aqc = false;
        unsigned aqc_resource = aqc::undeclared_resource;
        double since = 0, last_activity = 0, twa_ms = 0;
        Lqa rx, tx;
        std::optional<ReplyStart> reply;  // a link we called: where the response started
    };

    struct TxFrame {
        std::vector<uint32_t> words;
        double not_before = 0;
        std::optional<double> deferred_since = std::nullopt;
    };

    void dial_changed() const {
        if (diagnostic) diagnostic("dial changed", true);
    }

    std::function<void(const std::string&, bool include_level)> diagnostic;

    explicit Controller(Config c, double now = 0) : cfg_(std::move(c)), last_busy_(now) {
        for (char ch : cfg_.self) seed_ = seed_ * 131 + uint8_t(ch);
    }

    const Config& config() const { return cfg_; }
    Hs state() const { return hs_; }
    const std::string& hs_peer() const { return hs_peer_; }
    const std::map<std::string, Link>& links() const { return links_; }
    bool linked(const std::string& a) const { return links_.count(a) > 0; }
    bool transmitting() const { return tx_out_; }
    bool held() const { return held_; }
    bool hold_asked() const { return hold_asked_; }

    // ---- commands

    // The station's other transmitter (the 5066 node's modem) wants the radio. The hold is
    // granted (Event::HELD) once nothing of ours is on the air, no handshake or termination
    // of ours is under way, and the channel is clear to our receiver: no level over the floor
    // and no frame being received. At once when idle or only listening before a call on a
    // quiet channel, else when the handshake, the TWAS or the far station's frame ends. The
    // node cannot hear ALE signalling: its modem reports only 110A carrier, so a far TWAS
    // keyed just after the node's own reception ends would otherwise be keyed over. While asked for or granted, no new work starts and no call
    // is answered; while granted, no frame goes out (a TWAS after Twa, or a RELEASE, waits),
    // and the channel counts as busy, so a call waits Twt after the hold ends (A.5.4.7: our
    // receiver heard nothing while our own transmitter was keyed).
    void hold(double now) {
        if (held_) {
            push({Event::HELD, "", "", false, {}, {}, now});
            return;
        }
        hold_asked_ = true;
        try_grant(now);
    }

    // The other transmitter's audio has left the air: the hold ends.
    void unhold(double now) {
        if (!held_ && !hold_asked_) return;
        held_ = hold_asked_ = false;
        last_busy_ = std::max(last_busy_, now);
        start_next(now);
    }

    bool scan_paused() const {
        return !links_.empty() || hs_ != Hs::NONE || (!frame_.empty() && !scan_.skip);
    }

    // Only a decoded, addressed TIS in receive_collective sets these fields.
    const std::string& response_order() const { return response_order_; }
    double response_epoch() const { return response_epoch_; }
    bool slotted_reply() const { return hs_ == Hs::RESPOND_TX && kind_ != CallKind::individual; }

    bool link_many(const std::string& peer, double now, double scan_ms = 0,
                   const std::string& amd = "", bool return_scan = false) {
        Members list;
        for (size_t pos = 0; ; ) {
            auto comma = peer.find(',', pos);
            list.push_back(peer.substr(pos, comma - pos));
            if (comma == std::string::npos) break;
            pos = comma + 1;
        }
        const auto kind = collective(list);
        if (kind == CallKind::invalid || !individual(cfg_.self) ||
            (kind == CallKind::any && address_length(cfg_.self) > 2) ||
            !(scan_ms >= 0 && scan_ms <= TS_MAX)) return false;
        for (auto& r : requests_) if (r.peer == peer) return true;
        requests_.push_back({peer, amd, now, scan_ms, false, aqc::undeclared_resource, false, list, return_scan});
        start_next(now);
        return true;
    }

    // Ask for a link to `peer`, optionally with an AMD message in the call. A link already
    // made is reported again at once. scan_ms above 0: `peer` may be scanning, so the call opens
    // with a scanning call of that length (Tsc, A.5.5.3.1), at most Ts max (Table A-XV), and waits
    // Twrt = Twr + Tt for the response; 0: a single-channel call (Tsc = 0, Annex B).
    void link(const std::string& peer, double now, const std::string& amd = "", double scan_ms = 0,
              bool use_aqc = false, unsigned resource = aqc::undeclared_resource,
              bool poll = false) {
        if (peer.find_first_of(",@") != std::string::npos) {
            if (use_aqc || poll || !link_many(peer, now, scan_ms, amd)) fail(peer, "invalid collective call", now);
            return;
        }
        if (use_aqc && !aqc::supports_resource(cfg_.aqc_resources, resource)) {
            fail(peer, "requested AQC resource is unavailable locally", now);
            return;
        }
        if (use_aqc && (!cfg_.aqc_enabled || !amd.empty() ||
                        !aqc::make_address(aqc::Type::tis, cfg_.self, 0, 0) ||
                        !aqc::make_address(aqc::Type::to, peer, 0, 0))) {
            fail(peer, "AQC requires enabled setup, individual AQC addresses and no inline AMD", now);
            return;
        }
        if (poll && (!cfg_.poll_lqa || !cfg_.lqa || !amd.empty() || use_aqc || links_.count(peer))) {
            fail(peer, "an LQA poll needs polling enabled and no existing link, AMD or AQC", now);
            return;
        }
        if (links_.count(peer)) {
            emit_linked(peer, now);
            return;
        }
        for (auto& r : requests_)
            if (r.peer == peer) return;  // already asked
        requests_.push_back({peer, amd, now, std::clamp(scan_ms, 0.0, TS_MAX), use_aqc, resource, poll});
        start_next(now);
    }

    bool offer_channel(const std::string& peer, const aqc::MeetMe& channel, double now) {
        const auto link = links_.find(peer);
        if (hs_ != Hs::NONE || tx_ || tx_out_ || held_ || hold_asked_ || link == links_.end() ||
            !link->second.aqc || !link->second.caller) return false;
        auto words = aqc::make_channel_definition(peer, cfg_.self, channel);
        if (!words) return false;
        hs_peer_ = peer;
        hs_caller_ = true;
        deadline_ = now + cfg_.busy_max_ms;
        set_hs(Hs::CHANNEL_TX, now);
        tx_ = TxFrame{std::move(*words), now};
        return true;
    }

    bool reply_channel(const std::string& peer, bool accepted, double now) {
        if (hs_ != Hs::CHANNEL_DECIDE || hs_peer_ != peer || !linked(peer) || now >= deadline_)
            return false;
        const auto words = aqc::make_inlink_reply(cfg_.self, accepted);
        if (!words) return false;
        channel_reply_accepted_ = accepted;
        set_hs(Hs::CHANNEL_REPLY_TX, now);
        // MIL-STD-188-141B A.5.8.3.2.2. Keep phase when possible, but
        // don't queue an authorized reply past the end of its own window.
        const double phased = reply_time(channel_offer_end_, now);
        tx_ = TxFrame{{words->begin(), words->end()}, phased < deadline_ ? phased : now};
        return true;
    }

    // End the link to `peer` with a TWAS frame (A.5.5.3.5). Not linked: reported as such.
    void release(const std::string& peer, double now) {
        for (auto it = requests_.begin(); it != requests_.end(); ++it) {
            if (it->peer == peer) {
                requests_.erase(it);
                fail(peer, "released before linking", now);
                return;
            }
        }
        if (!links_.count(peer)) {
            if (hs_ != Hs::NONE && hs_peer_ == peer && hs_caller_) {
                abort_hs("released while linking", now);
                return;
            }
            push({Event::UNLINKED, peer, "not linked", false, {}, {}, now});
            return;
        }
        if (hs_peer_ == peer && !tx_out_ && (hs_ == Hs::CHANNEL_WAIT || hs_ == Hs::CHANNEL_DECIDE ||
                hs_ == Hs::CHANNEL_TX || hs_ == Hs::CHANNEL_REPLY_TX))
            channel_result("released", now);
        if (links_.at(peer).broadcast) {
            links_.erase(peer);
            push({Event::UNLINKED, peer, "released", false, {}, {}, now});
            return;
        }
        terms_.push_back({peer, links_.at(peer).aqc, false});
        start_next(now);
    }

    // Traffic with `peer` (data, voice or control from the station's other parts): the wait
    // for activity starts over (A.5.5.3.5.2).
    // A slower service may supply its preset for this interval only (Table A-XV).
    void activity(const std::string& peer, double now, double twa_ms = 0) {
        auto it = links_.find(peer);
        if (it == links_.end()) return;
        it->second.last_activity = now;
        it->second.twa_ms = twa_ms;
    }

    // ---- inputs from the driver

    // A word decoded, valid or not (an on-grid word that failed is counted for BER only).
    void on_word(const RxWord& w, double now) {
        // The tracker can replace a weak cold-lock anchor. When the
        // earlier candidate overlaps the clean AQC word, discard it
        // before classifying the frame.
        if (w.valid && w.aqc && w.fec == 0 && frame_.size() == 1 &&
            frame_.front().valid && frame_.front().fec > 0 &&
            w.t_end - last_valid_end_ < TRW - ale::TTONE_MS) {
            frame_.clear();
            held_invalid_.clear();
        }
        if (frame_.empty() || (w.valid && last_valid_end_ >= 0 && w.t_end - last_valid_end_ > 1.5 * TRW)) {
            if (!frame_.empty()) finish_frame(now);
        }
        if (!w.valid) {
            if (!frame_.empty()) held_invalid_.push_back(w);  // counted only if the frame goes on
            return;
        }
        for (auto& x : held_invalid_) frame_.push_back(x);
        held_invalid_.clear();
        if (frame_.empty()) scan_ = {};
        scan_.observe(w, cfg_);
        frame_.push_back(w);
        last_valid_end_ = w.t_end;
        // AQC's fixed address form can complete a frame without waiting
        // Tlww. Only a successfully parsed, complete transaction qualifies.
        complete_aqc_ = cfg_.aqc_enabled &&
                        ((w.aqc && w.type == PreambleType::FROM) || w.type == PreambleType::CMD) &&
                        parse_aqc_frame(frame_).aqc_kind.has_value();
        last_busy_ = std::max(last_busy_, w.t_end);
    }

    // The audio heard so far: the time of the newest sample given to the receiver, on this clock. A driver
    // that reports it has a frame end on the audio's time (FEED_STALL_MS); one that never does, on the clock.
    void heard(double t) { heard_ = std::max(heard_, t); }

    // The level detector's verdict.
    void set_busy(bool busy, double now) {
        level_busy_ = busy;
        if (busy) last_busy_ = now;
    }

    // Our transmission has left the air at `t_end`. `played`: t_end is the player's start plus the
    // frame's length, at or before the audio's end, not the key's end (docs/ale-link.md, "The reply's
    // start").
    void on_tx_done(double t_end, bool played = false) {
        if (!tx_out_) return;
        tx_out_ = false;
        last_tx_end_ = t_end;
        last_tx_played_ = played;
        last_busy_ = std::max(last_busy_, t_end);
        push({Event::TX_END, hs_peer_, hs_name(hs_), false, {}, {}, t_end});
        switch (hs_) {
            case Hs::CALL_TX:
                if (kind_ == CallKind::all) {
                    drop_request(hs_peer_);
                    set_hs(Hs::NONE, t_end);
                    break;
                }
                set_hs(Hs::WAIT_RESPONSE, t_end);
                if (kind_ != CallKind::individual) {
                    edges_ = slot_edges(kind_, members_, cfg_.self, cfg_.lqa);
                    deadline_ = t_end + edges_.back();
                    break;
                }
                // A scanning call waits Twrt = Twr + Tt: the called station may tune after the call
                // (A.5.5.3.1, "In the multi-channel case"; Annex B, Twrt). The reply's start is still
                // reported against Twr.
                deadline_ = t_end + cfg_.twr_ms + (hs_scan_ms_ > 0 ? cfg_.tt_ms : 0.0) + TDRW + cfg_.end_ms;
                break;
            case Hs::RESPOND_TX:
                if (hs_aqc_ && hs_aqc_refused_) {
                    set_hs(Hs::NONE, t_end);
                    break;
                }
                set_hs(Hs::WAIT_ACK, t_end);
                if (kind_ == CallKind::individual) deadline_ = t_end + cfg_.twr_ms + TDRW + cfg_.end_ms;
                break;
            case Hs::ACK_TX: {
                if (kind_ != CallKind::individual) {
                    if (!return_scan_) for (const auto& p : members_) {
                        Link l;
                        l.caller = true;
                        l.since = l.last_activity = t_end;
                        for (const auto& [slot, f] : replies_) if (f.from == p) {
                            l.rx = f.measured;
                            l.tx = f.their_lqa;
                        }
                        links_[p] = l;
                        emit_linked(p, t_end);
                    }
                    drop_request(hs_peer_);
                    set_hs(Hs::NONE, t_end);
                    break;
                }
                if (hs_poll_) {
                    const std::string p = hs_peer_;
                    if (hs_poll_reply_ && peer_lqa_rx_.ber != 31 && peer_lqa_tx_.ber != 31)
                        push({Event::POLLED, p, "caller", true, peer_lqa_rx_, peer_lqa_tx_, t_end});
                    else
                        fail(p, "poll response did not request and supply LQA", t_end);
                    set_hs(Hs::NONE, t_end);
                    drop_request(p);
                    break;
                }
                Link& l = links_[hs_peer_];
                l.caller = true;
                l.aqc = hs_aqc_;
                l.aqc_resource = hs_aqc_resource_;
                l.since = l.last_activity = t_end;
                l.rx = peer_lqa_rx_;
                l.tx = peer_lqa_tx_;
                l.reply = reply_;
                const std::string p = hs_peer_;
                set_hs(Hs::NONE, t_end);
                emit_linked(p, t_end);
                drop_request(p);
                break;
            }
            case Hs::CHANNEL_TX:
                set_hs(Hs::CHANNEL_WAIT, t_end);
                deadline_ = t_end + cfg_.twr_ms + TDRW + cfg_.end_ms;
                break;
            case Hs::CHANNEL_REPLY_TX:
                channel_result(channel_reply_accepted_ ? "reply sent" : "rejection sent", t_end);
                break;
            case Hs::TERM_TX: {
                const std::string p = hs_peer_;
                links_.erase(p);
                set_hs(Hs::NONE, t_end);
                if (!term_reason_.empty()) push({Event::UNLINKED, p, term_reason_, false, {}, {}, t_end});
                break;
            }
            default:
                break;
        }
        try_grant(t_end);
        start_next(t_end);
    }

    // Our frame was not keyed (the station controller's gates refused it, or it did not
    // answer): nothing of it went on the air. The handshake it belonged to fails at once and is
    // not tried again: the reason is the station's, not the channel's. A TWAS not keyed still
    // ends the link at our end; the far station's Twa ends it at its end.
    void on_tx_failed(double now, const std::string& why) {
        if (!tx_out_) return;
        tx_out_ = false;
        last_busy_ = std::max(last_busy_, now);
        const std::string p = hs_peer_;
        push({Event::TX_END, p, std::string(hs_name(hs_)) + " (not keyed)", false, {}, {}, now});
        switch (hs_) {
            case Hs::CALL_TX:
            case Hs::ACK_TX:
                set_hs(Hs::NONE, now);
                drop_request(p);
                fail(p, "not keyed: " + why, now);
                break;
            case Hs::RESPOND_TX:
                set_hs(Hs::NONE, now);
                fail(p, "not keyed: " + why, now);
                break;
            case Hs::CHANNEL_TX:
            case Hs::CHANNEL_REPLY_TX:
                channel_result("not keyed: " + why, now);
                break;
            case Hs::TERM_TX: {
                links_.erase(p);
                set_hs(Hs::NONE, now);
                if (!term_reason_.empty())
                    push({Event::UNLINKED, p, term_reason_ + (hs_aqc_ ? " (INLINK not keyed: " : " (TWAS not keyed: ") + why + ")", false, {}, {}, now});
                break;
            }
            default:
                break;
        }
        try_grant(now);
        start_next(now);
    }

    void tick(double now) {
        try_grant(now);
        if (busy(now)) last_busy_ = now;
        if (!frame_.empty() && frame_over(now)) finish_frame(now);
        // Wait for activity (A.5.5.3.5.2).
        if (cfg_.twa_ms > 0) {
            for (auto it = links_.begin(); it != links_.end();) {
                if (now - it->second.last_activity >= std::max(cfg_.twa_ms, it->second.twa_ms) &&
                    !(hs_ == Hs::TERM_TX && hs_peer_ == it->first)) {
                    const std::string p = it->first;
                    const bool aqc = it->second.aqc;
                    const bool broadcast = it->second.broadcast;
                    it = links_.erase(it);
                    push({Event::UNLINKED, p, "no activity for Twa", false, {}, {}, now});
                    if (cfg_.twas_on_twa && !broadcast) {
                        terms_.push_back({p, aqc, true});
                    }
                } else {
                    ++it;
                }
            }
        }
        switch (hs_) {
            case Hs::LBT:
                if (now - lbt_start_ >= cfg_.busy_max_ms) {
                    const std::string p = hs_peer_;
                    set_hs(Hs::NONE, now);
                    drop_request(p);
                    fail(p, "channel busy", now);
                } else if (!busy(now) && now - last_busy_ >= cfg_.twt_ms && now >= lbt_not_before_) {
                    send_call(now);
                }
                break;
            case Hs::CHANNEL_WAIT:
                if (!linked(hs_peer_) || (!channel_reply_pending() && now >= receive_deadline(deadline_)))
                    channel_result("no reply", now);
                break;
            case Hs::CHANNEL_DECIDE:
            case Hs::CHANNEL_TX:
            case Hs::CHANNEL_REPLY_TX:
                if (!tx_out_ && (!linked(hs_peer_) || now >= deadline_))
                    channel_result(!linked(hs_peer_) ? "expired: link ended" :
                                   hs_ == Hs::CHANNEL_DECIDE ? "expired: no controller decision" :
                                   busy(now) ? "expired: radio busy" : "expired: transmit window missed", now);
                break;
            case Hs::WAIT_RESPONSE:
            case Hs::WAIT_ACK:
                if (now >= receive_deadline(deadline_)) {
                    // A frame that began in time is read to its end.
                    if (!frame_.empty() && first_valid_end() <= deadline_) break;
                    on_wait_expired(now);
                }
                break;
            default:
                break;
        }
        start_next(now);
    }

    // The frame to transmit now, if any. The driver transmits it and calls on_tx_done().
    std::optional<std::vector<uint32_t>> take_tx(double now) {
        // Observe a busy offer before the quiet-time guard masks it. Include
        // the final quiet interval in the time spent waiting to hand it off.
        if (diagnostic && tx_ && !tx_->deferred_since && now >= tx_->not_before &&
            (hs_ == Hs::CHANNEL_TX || hs_ == Hs::CHANNEL_REPLY_TX) && busy(now)) {
            tx_->deferred_since = now;
            char b[160];
            std::snprintf(b, sizeof b, "tx deferred state=%s level_busy=%d frame=%d tx_out=%d held=%d",
                          hs_name(hs_), level_busy_, !frame_.empty(), tx_out_, held_);
            diagnostic(b, true);
        }
        if (!tx_ || tx_out_ || held_ || now < tx_->not_before) return std::nullopt;
        if (slotted_reply() && now + tx_->words.size()*TRW > slot_end_) {
            abort_hs("response slot missed", now);
            return std::nullopt;
        }
        if (hs_ == Hs::CHANNEL_TX && now < last_busy_ + cfg_.twt_ms) return std::nullopt;
        if ((hs_ == Hs::CHANNEL_TX || hs_ == Hs::CHANNEL_REPLY_TX) &&
            (busy(now) || now >= deadline_)) return std::nullopt;
        end_deferral("keyed", now);
        auto w = std::move(tx_->words);
        tx_.reset();
        tx_out_ = true;
        push({Event::TX_START, hs_peer_, hs_name(hs_), false, {}, {}, now});
        return w;
    }

    std::optional<double> next_deadline() const {
        std::optional<double> t;
        auto take = [&](double x) {
            if (!t || x < *t) t = x;
        };
        if (!frame_.empty()) take(receive_deadline(frame_end()));
        if (tx_ && !tx_out_ && !held_) {
            if (hs_ == Hs::CHANNEL_TX) {
                if (!level_busy_ && frame_.empty()) take(std::max(tx_->not_before, last_busy_ + cfg_.twt_ms));
            } else if (hs_ != Hs::CHANNEL_REPLY_TX || (!level_busy_ && frame_.empty())) {
                take(tx_->not_before);
            }
        }
        if (hs_ == Hs::LBT) take(std::max(last_busy_ + cfg_.twt_ms, lbt_not_before_));
        if ((hs_ == Hs::WAIT_RESPONSE || hs_ == Hs::WAIT_ACK) &&
            (frame_.empty() || first_valid_end() > deadline_))
            take(receive_deadline(deadline_));
        if (hs_ == Hs::CHANNEL_WAIT && !channel_reply_pending()) take(receive_deadline(deadline_));
        if (hs_ == Hs::CHANNEL_DECIDE ||
            (!tx_out_ && (hs_ == Hs::CHANNEL_TX || hs_ == Hs::CHANNEL_REPLY_TX)))
            take(deadline_);
        if (cfg_.twa_ms > 0)
            for (const auto& [p, l] : links_) take(l.last_activity + std::max(cfg_.twa_ms, l.twa_ms));
        return t;
    }

    std::vector<Event> take_events() { return std::exchange(events_, {}); }

    // The time the last frame we heard ended, and our last transmission's end (for tests).
    double last_tx_end() const { return last_tx_end_; }

private:
    struct Request {
        std::string peer, amd;
        double t;
        double scan_ms = 0;  // the scanning call's length, Tsc; 0: single channel
        bool use_aqc = false;
        unsigned resource = aqc::undeclared_resource;
        bool poll = false;
        Members members{};
        bool return_scan = false;
    };

    bool busy(double) const { return level_busy_ || !frame_.empty() || tx_out_ || held_; }

    void try_grant(double now) {
        if (!hold_asked_ || held_ || tx_out_) return;
        if (hs_ != Hs::NONE && hs_ != Hs::LBT) return;
        if (level_busy_ || !frame_.empty()) return;  // someone is on the air
        hold_asked_ = false;
        held_ = true;
        last_busy_ = std::max(last_busy_, now);
        push({Event::HELD, "", "", false, {}, {}, now});
    }

    // Wait for a trailing PSK sequence where AQC identifies the last
    // word. Incomplete and baseline frames keep the normal Tlww.
    double frame_end() const {
        return last_valid_end_ + (complete_aqc_ ? AQC_PSK_TAIL_MS : TLWW) + cfg_.end_ms;
    }

    // A driver that reports audio may catch up before the clock backstop.
    // The frame and reply still have to meet their original sample-time limits.
    double receive_deadline(double end) const {
        return heard_ < 0 || heard_ >= end ? end : end + FEED_STALL_MS;
    }

    // A complete INLINK reply may still be waiting out the PSK tail and
    // decoder allowance. finish_frame checks the original last-word deadline.
    bool channel_reply_pending() const {
        return complete_aqc_ && last_valid_end_ <= deadline_;
    }

    bool frame_over(double now) const { return now >= receive_deadline(frame_end()); }

    double first_valid_end() const {
        for (const auto& w : frame_)
            if (w.valid) return w.t_end;
        return last_valid_end_;
    }

    void push(Event e) { events_.push_back(std::move(e)); }

    void set_hs(Hs h, double now) {
        if (h == hs_) return;
        hs_ = h;
        push({Event::STATE, hs_peer_, hs_name(h), hs_caller_, {}, {}, now});
        if (h == Hs::NONE) {
            kind_ = CallKind::individual;
            replies_.clear();
            hs_peer_.clear();
            hs_caller_ = false;
        }
    }

    void end_deferral(const char* outcome, double now) {
        if (!diagnostic || !tx_ || !tx_->deferred_since) return;
        char b[128];
        std::snprintf(b, sizeof b, "tx deferral ended state=%s outcome=%s duration_ms=%.1f",
                      hs_name(hs_), outcome, now - *tx_->deferred_since);
        diagnostic(b, false);
    }

    void channel_result(const std::string& result, double now) {
        end_deferral(result == "released" ? "released" : "expired", now);
        push({Event::CHANNEL_RESULT, hs_peer_, result, hs_caller_, {}, {}, now});
        tx_.reset();
        set_hs(Hs::NONE, now);
    }

    void fail(const std::string& peer, const std::string& why, double now) {
        push({Event::FAILED, peer, why, false, {}, {}, now});
    }

    void emit_linked(const std::string& p, double now) {
        const Link& l = links_[p];
        push({Event::LINKED, p, l.caller ? "caller" : "called", l.caller, l.rx, l.tx, now});
    }

    void drop_request(const std::string& p) {
        for (auto it = requests_.begin(); it != requests_.end();)
            it = it->peer == p ? requests_.erase(it) : std::next(it);
    }

    // Start the next queued work when the controller is free: a termination first, then a call.
    void start_next(double now) {
        if (hs_ != Hs::NONE || tx_ || tx_out_ || hold_asked_) return;
        while (!terms_.empty()) {
            auto term = std::move(terms_.front());
            terms_.pop_front();
            const auto& p = term.peer;
            const bool twa = term.expired;
            if (!twa && !links_.count(p)) continue;
            hs_peer_ = p;
            hs_caller_ = true;
            hs_aqc_ = term.aqc;
            term_reason_ = twa ? "" : "released";
            set_hs(Hs::TERM_TX, now);
            if (hs_aqc_) {
                auto words = aqc::make_unit_departure(p, cfg_.self);
                tx_ = TxFrame{std::move(*words), now};
                return;
            }
            // "TO JOE, TO JOE, TWAS SAM" (A.5.5.3.5).
            std::vector<uint32_t> w = leading_call(p);
            auto c = address_words(PreambleType::TWAS, cfg_.self);
            w.insert(w.end(), c.begin(), c.end());
            tx_ = TxFrame{w, now};
            return;
        }
        if (requests_.empty()) return;
        // A request for a peer we are already linked to (it called us meanwhile) is done.
        while (!requests_.empty() && links_.count(requests_.front().peer)) {
            if (requests_.front().poll) fail(requests_.front().peer, "already linked: no LQA poll", now);
            else emit_linked(requests_.front().peer, now);
            requests_.pop_front();
        }
        if (requests_.empty()) return;
        hs_peer_ = requests_.front().peer;
        hs_caller_ = true;
        members_ = requests_.front().members;
        return_scan_ = requests_.front().return_scan;
        kind_ = members_.empty() ? CallKind::individual : collective(members_);
        hs_amd_ = requests_.front().amd;
        hs_poll_ = requests_.front().poll;
        hs_poll_reply_ = false;
        hs_scan_ms_ = requests_.front().scan_ms;
        hs_aqc_ = requests_.front().use_aqc;
        hs_aqc_resource_ = requests_.front().resource;
        tries_ = 0;
        lbt_start_ = now;
        lbt_not_before_ = now;
        set_hs(Hs::LBT, now);
    }

    std::vector<uint32_t> leading_call(const std::string& to) const {
        // Leading call: the whole address twice, Tlc = 2 Tc (Table A-XV); single channel, no
        // scanning call (Tsc = 0, Annex B).
        auto a = address_words(PreambleType::TO, to);
        std::vector<uint32_t> w = a;
        w.insert(w.end(), a.begin(), a.end());
        return w;
    }

    // The scanning call (A.5.2.5.1, A.5.5.3.1, Figure A-29 lower frame): only the first word of the
    // called address, with a TO preamble, repeated to fill Tsc, one word each Trw. Whole words: the
    // count is rounded up, so the call is never shorter than asked.
    std::vector<uint32_t> scanning_call(const std::string& to, double tsc_ms) const {
        if (tsc_ms <= 0) return {};
        const uint32_t first = address_words(PreambleType::TO, to).front();
        return std::vector<uint32_t>(size_t(std::ceil(tsc_ms / TRW - 1e-9)), first);
    }

    std::vector<uint32_t> amd_words(const std::string& text) const {
        std::string t;
        for (char c : text) {
            char u = (c >= 'a' && c <= 'z') ? char(c - 'a' + 'A') : c;
            if (u >= 0x20 && u <= 0x5F) t += u;
        }
        t = t.substr(0, 90);  // Tm max AMD: 30 words, 90 characters (A.5.7.2.3)
        while (t.size() % 3) t += ' ';
        std::vector<uint32_t> w;
        for (size_t i = 0; i < t.size(); i += 3) {
            PreambleType ty = i == 0 ? PreambleType::CMD : ((i / 3) % 2 == 1 ? PreambleType::DATA : PreambleType::REP);
            w.push_back(word24(ty, chars21(t.data() + i)));
        }
        return w;
    }

    void send_call(double now) {
        ++tries_;
        if (hs_aqc_) {
            const auto pairs = static_cast<unsigned>(std::ceil(hs_scan_ms_ / (2 * TRW)));
            auto words = aqc::make_unit_call(hs_peer_, cfg_.self, pairs, hs_aqc_resource_, 15);
            peer_lqa_rx_ = peer_lqa_tx_ = Lqa{};
            reply_.reset();
            set_hs(Hs::CALL_TX, now);
            tx_ = TxFrame{std::move(*words), now};
            return;
        }
        // [TO JO, TO JO, ...,] TO JOE, TO JOE, [CMD LQA], [CMD AMD...], TIS SAM (A.5.5.3, Figure A-29):
        // a scanning call first when the called station may be scanning (Tcc = Tsc + Tlc, Table A-XV).
        std::vector<uint32_t> w;
        if (kind_ == CallKind::individual) {
            w = scanning_call(hs_peer_, hs_scan_ms_);
            auto lead = leading_call(hs_peer_);
            w.insert(w.end(), lead.begin(), lead.end());
        } else w = calling_cycle(members_, hs_scan_ms_);
        if (cfg_.lqa && kind_ != CallKind::all) w.push_back(lqa_word(Lqa{}, true));
        if (!hs_amd_.empty()) {
            auto a = amd_words(hs_amd_);
            w.insert(w.end(), a.begin(), a.end());
        }
        auto c = address_words(kind_ == CallKind::all && return_scan_ ? PreambleType::TWAS : PreambleType::TIS, cfg_.self);
        w.insert(w.end(), c.begin(), c.end());
        peer_lqa_rx_ = peer_lqa_tx_ = Lqa{};
        reply_.reset();
        set_hs(Hs::CALL_TX, now);
        tx_ = TxFrame{w, now};
    }

    // When to start a reply: as soon as it can, or, keeping redundant word phase, at the next
    // multiple of Trw after the end of the frame it answers (Trwp, Annex B).
    double reply_time(double frame_end, double now) const {
        if (!cfg_.phase) return now;
        const double k = std::max(1.0, std::ceil((now - frame_end) / TRW - 1e-9));
        return frame_end + k * TRW;
    }

    void on_wait_expired(double now) {
        if (hs_ == Hs::WAIT_RESPONSE && kind_ != CallKind::individual) {
            acknowledge_replies(now);
            return;
        }
        if (hs_ == Hs::WAIT_RESPONSE) {
            if (tries_ < cfg_.call_tries) {
                // Try again: listen before transmit, then call (A.5.5.3.1).
                lbt_start_ = now;
                lbt_not_before_ = now + cfg_.retry_jitter_ms * double(rng() % 1000) / 1000.0;
                set_hs(Hs::LBT, now);
                return;
            }
            const std::string p = hs_peer_;
            set_hs(Hs::NONE, now);
            drop_request(p);
            char b[64];
            std::snprintf(b, sizeof b, "no response (%u call%s)", tries_, tries_ == 1 ? "" : "s");
            fail(p, b, now);
            return;
        }
        // The called station: no acknowledgment within Twr. Back to the previous state, and the
        // controller is told (A.5.5.3.4).
        const std::string p = hs_peer_;
        set_hs(Hs::NONE, now);
        fail(p, "no acknowledgment", now);
    }

    // Where the response started, after our call's end (last_tx_end_), from its first valid word.
    ReplyStart reply_start(const Frame& f) const {
        ReplyStart r;
        r.fec = f.first_fec;
        r.tune_ms = hs_scan_ms_ > 0 ? cfg_.tt_ms : 0;
        r.decoded_ms = f.t_first_end - last_tx_end_;
        r.lag_ms = cfg_.rx_lag_ms + (f.first_fec == 0 ? DEMOD_COMMIT_MS : 0.0);
        r.ms = r.decoded_ms - TRW - r.lag_ms;
        r.first_lost = !f.aqc_kind && (f.lead_slots < 0 || size_t(f.lead_slots) < leading_call(cfg_.self).size());
        r.call_end_played = last_tx_played_;
        return r;
    }

    void abort_hs(const std::string& why, double now) {
        const std::string p = hs_peer_;
        if (tx_out_ || tx_) {
            // A frame already handed over goes out; its end is ignored.
        }
        tx_.reset();
        set_hs(Hs::NONE, now);
        drop_request(p);
        fail(p, why, now);
    }

    // A.5.5.4.3.4: stay for a matching first word. A duplicate or five
    // distinct misses release the scanner. A.5.5.4.4-.5 use the same
    // bounds for both broadcast types, including quick ID and AMD.
    struct ScanWatch {
        Members prefixes;
        bool matched = false, skip = false, leading = false;
        enum Section { cycle, quick, message, conclusion } section = cycle;
        double limit = 0;

        void observe(const RxWord& w, const Config& cfg) {
            using P = PreambleType;
            if (skip || w.aqc) return;
            if (!limit) {
                // Annex B Tcc = Tsc + Tlc, up to five words per scan
                // rotation and 24 in the leading call (A.5.5.4.3.2).
                limit = w.t_end - TRW + (std::ceil(TS_MAX/(5*TRW))*5 + 24)*TRW;
            }
            if (w.t_end - TRW >= limit) skip = true;
            if (w.type == P::FROM && section == cycle) {
                section = quick;
                limit = w.t_end + 4*TRW;  // A.5.5.4.4: 5 Trw including FROM
            } else if (w.type == P::CMD && section < message) {
                section = message;
                limit = w.t_end + 58*TRW;  // Annex B: Tm max including AMD, 59 Trw
            } else if ((w.type == P::TIS || w.type == P::TWAS) && section != conclusion) {
                if (section == quick) skip = true;  // CMD required after quick ID
                section = conclusion;
                limit = w.t_end + 4*TRW;  // Annex B: Tx max = 5 Trw
            }
            if (section != cycle || matched) return;
            if (w.type == P::TO) leading = true;
            if (leading || (w.type != P::THRU && w.type != P::REP)) return;
            auto prefix = payload_chars(w.payload);
            auto kind = special(prefix);
            if (kind == CallKind::all || kind == CallKind::any) {
                matched = (kind == CallKind::all ? cfg.accept_all : cfg.accept_any) && selects(prefix, cfg.self);
            } else {
                matched = prefix == (cfg.self + "@@").substr(0, 3);
            }
            if (matched) return;
            if (std::find(prefixes.begin(), prefixes.end(), prefix) != prefixes.end()) skip = true;
            prefixes.push_back(prefix);
            if (prefixes.size() == 5) skip = true;
        }
    } scan_;

    // A.5.5.4.1.1-.3, .3.5 and .5. A collision may yield no decode or
    // several candidates. Keep the best decoded response in each slot.
    void collect_response(const Frame& f) {
        if (f.leading != Members{cfg_.self, cfg_.self} || f.concl != PreambleType::TIS || !individual(f.from) ||
            f.has_lqa != cfg_.lqa || f.from == cfg_.self) return;
        const double start = f.t_first_end - TRW - last_tx_end_ - cfg_.rx_lag_ms;
        for (size_t n = 1; n + 1 < edges_.size(); ++n) {
            if (start + DECODE_EARLY_MS < edges_[n] || f.t_last_end - last_tx_end_ > edges_[n+1]) continue;
            if (kind_ == CallKind::group) {
                if (members_[members_.size()-n] != f.from) return;
            } else if (2 * address_length(cfg_.self) + address_length(f.from) > 5 ||
                       !std::any_of(members_.begin(), members_.end(),
                                    [&](const auto& a) { return selects(a, f.from); })) return;
            auto it = replies_.find(n);
            if (it == replies_.end() || f.first_fec < it->second.first_fec ||
                (f.first_fec == it->second.first_fec && f.measured.ber < it->second.measured.ber))
                replies_[n] = f;
            return;
        }
    }

    // A.5.5.4.3.6 and .5: ACK a subset that fits the leading call.
    void acknowledge_replies(double now) {
        Members heard;
        for (auto& [slot, f] : replies_) {
            if (std::find(heard.begin(), heard.end(), f.from) != heard.end()) continue;
            heard.push_back(f.from);
            if (heard.size() > 1 && collective(heard) != CallKind::group) heard.pop_back();
        }
        if (heard.empty()) {
            abort_hs("no slotted response", now);
            return;
        }
        members_ = heard;
        auto w = calling_cycle(heard);
        auto c = address_words(return_scan_ ? PreambleType::TWAS : PreambleType::TIS, cfg_.self);
        w.insert(w.end(), c.begin(), c.end());
        set_hs(Hs::ACK_TX, now);
        tx_ = TxFrame{std::move(w), now};
    }

    // A.5.5.4.3.4: the last occurrence determines the slot even when
    // reception began partway through Tlc. Only two equal halves prove size.
    void receive_collective(const Frame& f, double now) {
        if ((hs_ != Hs::NONE && hs_ != Hs::LBT) || held_ || hold_asked_ || tx_out_ ||
            !individual(f.from) || f.from == cfg_.self || !individual(cfg_.self)) return;
        Members list = f.leading;
        if (list.empty() || (f.group_scan && (list.front() == "@?@" || list.front() == "@@?"))) return;
        const bool complete = list.size() % 2 == 0 &&
            std::equal(list.begin(), list.begin() + list.size()/2, list.begin() + list.size()/2);
        if (f.to.size() == 1 && !f.group_rep && !f.group_scan) list = f.to;
        else if (complete) list.resize(list.size()/2);
        else {
            auto prev = std::find(list.rbegin() + 1, list.rend(), list.back());
            if (prev != list.rend()) list.erase(list.begin(), prev.base());
        }
        auto kind = collective(list);
        if (list.size() == 1 && (f.group_scan || f.group_rep) && individual(list.front())) kind = CallKind::group;
        if (kind == CallKind::invalid || (kind == CallKind::all && !cfg_.accept_all) ||
            (kind == CallKind::any && !cfg_.accept_any)) return;
        auto me = std::find_if(list.rbegin(), list.rend(), [&](const auto& a) {
            return kind == CallKind::group ? a == cfg_.self : selects(a, cfg_.self);
        });
        if (me == list.rend()) return;
        const double end = f.t_last_end;
        if (!f.amd.empty()) push({Event::AMD, f.from, f.amd, false, {}, {}, end});
        if (f.concl != PreambleType::TIS) return;
        if (kind == CallKind::all) {
            // A.5.5.4.4: LINKED alerts the operator and starts Twa. No reply.
            Link l;
            l.broadcast = true;
            l.since = l.last_activity = end;
            l.rx = f.measured;
            links_[f.from] = l;
            emit_linked(f.from, now);
            return;
        }
        // A.5.5.4.5: at most five address words, including both TOs.
        if (kind == CallKind::any && 2*address_length(f.from) + address_length(cfg_.self) > 5) {
            push({Event::SILENT, f.from, "anycall", false, {}, {}, end});
            return;
        }
        const bool lqa = f.has_lqa && f.lqa_ka1;
        const size_t slot = kind == CallKind::any ? 1 + rng() % 16 : 1 + (me - list.rbegin());
        auto edges = slot_edges(kind, list, f.from, lqa);
        // A.5.5.4.3.4, Annex B Twan max for a late arrival.
        deadline_ = end + (kind == CallKind::group && !complete ?
            107*TW + (27*address_length(f.from) + (lqa ? 13 : 0))*TRW : edges.back() + TDRW);
        auto w = leading_call(f.from);
        if (lqa) w.push_back(lqa_word(f.measured, false));
        auto c = address_words(PreambleType::TIS, cfg_.self);
        w.insert(w.end(), c.begin(), c.end());
        kind_ = kind;
        hs_peer_ = f.from;
        hs_caller_ = hs_poll_reply_ = hs_aqc_ = false;
        peer_lqa_tx_ = {};
        set_hs(Hs::RESPOND_TX, now);
        tx_ = TxFrame{std::move(w), end + edges[slot]};
        slot_end_ = end + edges[slot+1];
        response_epoch_ = end;
        response_order_ = kind == CallKind::any ? "anycall/" : "group/";
        response_order_ += std::to_string(slot) + (lqa ? "/1/" : "/0/");
        for (size_t i = 0; i < list.size(); ++i)
            response_order_ += (i ? "," : "") + list[i];
    }

    void finish_frame(double now) {
        std::vector<RxWord> ws = std::move(frame_);
        frame_.clear();
        held_invalid_.clear();
        const double last = last_valid_end_;
        last_valid_end_ = -1;
        complete_aqc_ = false;
        const bool has_aqc = std::any_of(ws.begin(), ws.end(), [](const RxWord& word) {
            return word.valid && word.aqc;
        });
        if (has_aqc && !cfg_.aqc_enabled) return;
        Frame f = has_aqc ? parse_aqc_frame(ws) : parse_frame(ws);
        if (!f.valid_words) return;
        {
            std::string to;
            for (auto& a : f.to) to += (to.empty() ? "" : ",") + a;
            char b[200];
            std::snprintf(b, sizeof b, "to=%s %s=%s words=%d/%d ber=%u sinad=%u%s%s", to.empty() ? "-" : to.c_str(),
                          f.concl == PreambleType::TIS ? "tis" : f.concl == PreambleType::TWAS ? "twas" : "concl",
                          f.from.empty() ? "-" : f.from.c_str(), f.valid_words, f.words, f.measured.ber,
                          f.measured.sinad, f.has_lqa ? " lqa" : "", f.amd.empty() ? "" : " amd");
            push({Event::FRAME, f.from, b, false, {}, {}, last, f.t_first_end - TRW});
        }
        if (f.aqc_kind == aqc::UnitKind::channel_definition) {
            const auto link = links_.find(f.from);
            // MIL-STD-188-141B A.5.8.3.2.2, Figure A-61. Report local
            // refusals without disclosing either endpoint or the proposed dial.
            if (f.to.front() != cfg_.self) {
                push({Event::CHANNEL_REFUSED, {}, "addressee mismatch", false, {}, {}, last});
            } else if (link == links_.end() || !link->second.aqc || link->second.caller) {
                push({Event::CHANNEL_REFUSED, {}, "no matching called AQC link", false, {}, {}, last});
            } else if (hs_ != Hs::NONE || held_ || hold_asked_) {
                push({Event::CHANNEL_REFUSED, {}, "controller busy or held", false, {}, {}, last});
            } else {
                hs_peer_ = f.from;
                channel_offer_end_ = last;
                deadline_ = last + cfg_.twr_ms;
                activity(f.from, last);
                set_hs(Hs::CHANNEL_DECIDE, now);
                std::string offer = "invalid-command";
                if (f.aqc_channel) {
                    const auto& channel = *f.aqc_channel;
                    offer = std::to_string(channel.receive_units) + " " + std::to_string(channel.transmit_units) +
                            (channel.receive_lsb ? " LSB" : " USB") + (channel.transmit_lsb ? " LSB" : " USB");
                }
                push({Event::CHANNEL_OFFER, f.from, std::move(offer), false, {}, {}, last});
            }
            return;
        }
        if (f.aqc_kind == aqc::UnitKind::inlink_ack || f.aqc_kind == aqc::UnitKind::inlink_nak) {
            if (hs_ == Hs::CHANNEL_WAIT && hs_peer_ == f.from && linked(f.from) &&
                f.t_first_end > last_tx_end_ && last <= deadline_) {
                activity(f.from, last);
                channel_result(f.aqc_kind == aqc::UnitKind::inlink_ack ? "accepted" : "rejected", now);
            }
            return;
        }
        if (f.aqc_kind == aqc::UnitKind::departure) {
            const auto link = links_.find(f.from);
            if (link != links_.end() && link->second.aqc && f.to.size() == 1 && f.to.front() == cfg_.self) {
                links_.erase(link);
                push({Event::UNLINKED, f.from, "terminated by peer (AQC INLINK)", false, {}, {}, now});
            }
            return;
        }
        if (f.concl == PreambleType::UNKNOWN || f.from.empty()) return;  // no conclusion: not acted on
        if (hs_ == Hs::WAIT_RESPONSE && kind_ != CallKind::individual) {
            if (!has_aqc) collect_response(f);
            return;
        }
        const bool to_me = std::find(f.to.begin(), f.to.end(), cfg_.self) != f.to.end();
        if (!has_aqc && hs_ == Hs::WAIT_ACK && kind_ != CallKind::individual) {
            if (f.from != hs_peer_ || f.t_first_end > deadline_ || f.to.empty() ||
                !std::all_of(f.to.begin(), f.to.end(), individual)) return;
            if (!to_me || f.concl == PreambleType::TWAS) {
                abort_hs("not linked by group acknowledgment", now);
                return;
            }
        } else if (!has_aqc && (f.group_rep || f.group_scan ||
                   std::any_of(f.to.begin(), f.to.end(), [](const auto& a){ return a.front() == '@'; }) ||
                   (f.to.size() > 1 && !(f.to.size() == 2 && f.to[0].size() == 3 &&
                                         f.to[1].substr(0, 3) == f.to[0])))) {
            if (!scan_.skip) receive_collective(f, now);
            return;
        }
        if (!f.from.empty()) {
            auto it = links_.find(f.from);
            if (it != links_.end() && last >= it->second.last_activity) activity(f.from, last);
        }
        if (has_aqc) {
            if (f.aqc_kind == aqc::UnitKind::conclusion) {
                if (hs_ != Hs::WAIT_ACK || !hs_aqc_ || f.from != hs_peer_) return;
            } else if (!to_me || !aqc::valid_resource(f.aqc_resource)) {
                return;
            }
        } else if (!to_me) {
            return;
        }
        if (!f.amd.empty()) push({Event::AMD, f.from, f.amd, false, {}, {}, last});

        // The handshake under way.
        if (hs_ == Hs::WAIT_RESPONSE && f.from == hs_peer_ && has_aqc == hs_aqc_ &&
            (!has_aqc || f.aqc_kind == aqc::UnitKind::response)) {
            if (f.t_first_end > deadline_) return;  // too late
            if (f.concl == PreambleType::TWAS) {  // the called station refused (A.5.5.3.3)
                const std::string p = hs_peer_;
                set_hs(Hs::NONE, now);
                drop_request(p);
                fail(p, "rejected (TWAS)", now);
                return;
            }
            peer_lqa_rx_ = f.measured;
            if (f.has_lqa) peer_lqa_tx_ = f.their_lqa;
            hs_poll_reply_ = f.has_lqa && f.lqa_ka1;
            reply_ = reply_start(f);
            if (has_aqc) {
                const auto selected = static_cast<std::uint16_t>(1u << f.aqc_resource);
                if (!aqc::supports_resource(cfg_.aqc_resources, f.aqc_resource) ||
                    !aqc::select_resource(hs_aqc_resource_, selected)) {
                    const auto peer = hs_peer_;
                    set_hs(Hs::NONE, now);
                    drop_request(peer);
                    fail(peer, "unsupported AQC response resource", now);
                    return;
                }
                hs_aqc_resource_ = f.aqc_resource;
                auto ack = aqc::make_unit_ack(cfg_.self, 15, 15);
                set_hs(Hs::ACK_TX, now);
                tx_ = TxFrame{std::move(*ack), reply_time(last, now)};
                return;
            }
            // Acknowledgment: TO JOE, TO JOE, [CMD LQA], TIS SAM (A.5.5.3.4, Figure A-31).
            std::vector<uint32_t> w = leading_call(hs_peer_);
            if (cfg_.lqa) w.push_back(lqa_word(f.measured, false));
            auto c = address_words(hs_poll_ ? PreambleType::TWAS : PreambleType::TIS, cfg_.self);
            w.insert(w.end(), c.begin(), c.end());
            set_hs(Hs::ACK_TX, now);
            tx_ = TxFrame{w, reply_time(last, now)};
            return;
        }
        if (hs_ == Hs::WAIT_ACK && f.from == hs_peer_ && has_aqc == hs_aqc_ &&
            (!has_aqc || f.aqc_kind == aqc::UnitKind::conclusion)) {
            if (f.t_first_end <= deadline_) {
                const std::string p = hs_peer_;
                if (f.concl == PreambleType::TWAS) {
                    if (hs_poll_reply_ && f.has_lqa && !f.lqa_ka1 && f.their_lqa.ber != 31 && peer_lqa_rx_.ber != 31)
                        push({Event::POLLED, p, "called", false, peer_lqa_rx_, f.their_lqa, now});
                    else
                        fail(p, "acknowledgment ended with TWAS", now);
                    set_hs(Hs::NONE, now);
                    start_next(now);
                    return;
                }
                Link& l = links_[p];
                l.caller = false;
                l.aqc = hs_aqc_;
                l.aqc_resource = hs_aqc_resource_;
                l.since = l.last_activity = last;
                l.rx = f.measured;
                if (f.has_lqa) l.tx = f.their_lqa;
                else l.tx = peer_lqa_tx_;
                set_hs(Hs::NONE, now);
                emit_linked(p, now);
                drop_request(p);
                start_next(now);
                return;
            }
            // Late: a new call (A.5.5.3.4 NOTE 1), read below.
        }
        if (has_aqc && f.aqc_kind != aqc::UnitKind::call) return;
        // Termination by the peer (A.5.5.3.5).
        if (f.concl == PreambleType::TWAS) {
            const auto link = links_.find(f.from);
            if (link != links_.end() && !link->second.aqc) {
                links_.erase(link);
                push({Event::UNLINKED, f.from, "terminated by peer (TWAS)", false, {}, {}, now});
            }
            return;
        }
        // A new individual call to us (A.5.5.3.2): answer it, unless a handshake of our own
        // is past listening. A call heard while we only listen to call out comes first.
        if (hs_ != Hs::NONE && hs_ != Hs::LBT && hs_ != Hs::WAIT_ACK && hs_ != Hs::WAIT_RESPONSE) return;
        if ((hs_ == Hs::WAIT_ACK || hs_ == Hs::WAIT_RESPONSE) && f.from != hs_peer_) return;
        if (tx_out_) return;
        if (held_ || hold_asked_) {
            // Our station's other transmitter has the radio: a reply now would key over it,
            // and one after it would be late. Not answered; the caller calls again.
            push({Event::STATE, f.from, "call not answered: the station's modem holds the radio", false, {}, {}, now});
            return;
        }
        if (hs_ == Hs::LBT || hs_ == Hs::WAIT_RESPONSE) {
            // Our own call waits (it stays queued); this call is answered first. A call from
            // the very station we were calling makes the link we wanted.
        }
        kind_ = CallKind::individual;
        links_.erase(f.from);  // a call from a linked station starts the link again
        // t: the call's end as decoded here, its last valid word's t_end (the word phase counts from it).
        push({Event::CALLED, f.from, f.has_lqa && f.lqa_ka1 ? "lqa asked" : "", false, {}, {}, last});
        hs_peer_ = f.from;
        hs_caller_ = false;
        hs_aqc_ = has_aqc;
        peer_lqa_rx_ = f.measured;
        peer_lqa_tx_ = Lqa{};
        if (has_aqc) {
            const auto selected = aqc::select_resource(f.aqc_resource, cfg_.aqc_resources);
            hs_aqc_refused_ = !selected;
            hs_aqc_resource_ = selected.value_or(f.aqc_resource);
            auto words = aqc::make_unit_response(f.from, cfg_.self, hs_aqc_resource_, 15, 15,
                selected ? aqc::Type::tis : aqc::Type::twas);
            if (!words) {
                set_hs(Hs::NONE, now);
                fail(f.from, "the local address cannot answer AQC", now);
                return;
            }
            set_hs(Hs::RESPOND_TX, now);
            tx_ = TxFrame{std::move(*words), reply_time(last, now)};
            return;
        }
        // Response: TO SAM, TO SAM, [CMD LQA], TIS JOE (A.5.5.3.3, Figure A-30).
        std::vector<uint32_t> w = leading_call(f.from);
        hs_poll_reply_ = cfg_.lqa && cfg_.poll_lqa && f.has_lqa && f.lqa_ka1;
        if (f.has_lqa && f.lqa_ka1) w.push_back(lqa_word(f.measured, hs_poll_reply_));
        auto c = address_words(PreambleType::TIS, cfg_.self);
        w.insert(w.end(), c.begin(), c.end());
        set_hs(Hs::RESPOND_TX, now);
        tx_ = TxFrame{w, reply_time(last, now)};
    }

    CallKind kind_ = CallKind::individual;
    Members members_;
    std::vector<double> edges_;
    std::map<size_t, Frame> replies_;
    double slot_end_ = 0, response_epoch_ = 0;
    std::string response_order_;
    bool return_scan_ = false;
    Config cfg_;
    Hs hs_ = Hs::NONE;
    std::string hs_peer_, hs_amd_, term_reason_;
    double hs_scan_ms_ = 0;  // the call under way's scanning call, Tsc (0: single channel)
    bool hs_caller_ = false;
    bool hs_aqc_ = false;
    bool hs_aqc_refused_ = false;
    unsigned hs_aqc_resource_ = aqc::undeclared_resource;
    bool hs_poll_ = false, hs_poll_reply_ = false;
    unsigned tries_ = 0;
    double lbt_start_ = 0, lbt_not_before_ = 0, deadline_ = 0, last_tx_end_ = -1e18;
    std::optional<ReplyStart> reply_;  // the response to the call under way: where it started
    bool last_tx_played_ = false;      // last_tx_end_ is the player's start plus the frame's length
    uint32_t seed_ = 2166136261u;
    uint32_t rng() {  // xorshift: a repeatable jitter per station
        seed_ ^= seed_ << 13;
        seed_ ^= seed_ >> 17;
        seed_ ^= seed_ << 5;
        return seed_;
    }
    double last_busy_;
    bool level_busy_ = false;
    std::optional<TxFrame> tx_;
    bool tx_out_ = false;
    bool held_ = false, hold_asked_ = false;  // the station's modem holds the radio, or asks to
    std::vector<RxWord> frame_, held_invalid_;
    double last_valid_end_ = -1;
    double channel_offer_end_ = 0;
    bool channel_reply_accepted_ = false;
    bool complete_aqc_ = false;
    double heard_ = -1;  // the newest sample heard (heard()); -1: the driver does not report it
    Lqa peer_lqa_rx_, peer_lqa_tx_;
    std::deque<Request> requests_;
    struct Termination {
        std::string peer;
        bool aqc;
        bool expired;
    };
    std::deque<Termination> terms_;
    std::map<std::string, Link> links_;
    std::vector<Event> events_;
};

}  // namespace gale::alelink
