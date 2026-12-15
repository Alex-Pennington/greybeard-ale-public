// SPDX-License-Identifier: GPL-3.0-or-later
//
// One ALE channel's receiver: 8 kHz audio in, decoded words out.
//
// Runs one openALE demodulator per frequency-offset hypothesis, each on the audio
// SSB-shifted by -offset, and keeps the best word per word slot.

#pragma once

#include "freq_shift.h"
#include "Modem/ale2g_modem.h"
#include "Word/ale_word.h"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <functional>
#include <memory>
#include <vector>

namespace gale {

constexpr uint32_t AUDIO_RATE = 8000;
constexpr uint32_t WORD_SAMPLES = 3136;  // 49 symbols x 64 samples

// MIL-STD-188-141B A.4.1.5 and A.5.4.2.2.
inline uint8_t signal_sinad_score(double total, double residual) {
    if (!std::isfinite(total) || !std::isfinite(residual) || total <= 0 || residual < 0) return 31;
    if (residual == 0) return 30;
    return static_cast<uint8_t>(std::round(std::clamp(10.0 * std::log10(total / residual), 0.0, 30.0)));
}

inline const std::vector<double>& default_offsets() {
    static const std::vector<double> v = {0, -125, 125, -250, 250, -375, 375, -500, 500};
    return v;
}

class AleReceiver {
public:
    // sample: audio sample (8 kHz, from the first sample pushed) at which the word
    // ended, corrected for the frequency shifter's delay.
    using WordCallback = std::function<void(const ale::ALEWord&, uint64_t sample, double offset_hz)>;

    AleReceiver(const std::vector<double>& offsets, unsigned max_fec, WordCallback cb)
        : max_fec_(max_fec), cb_(std::move(cb)) {
        for (double off : offsets) branches_.push_back(std::make_unique<Branch>(off));
        for (auto& b : branches_) {
            Branch* bp = b.get();
            bp->demod.set_word_callback([this, bp](const ale::ALEWord& w) {
                const uint64_t end = pos_ - (static_cast<uint32_t>(pos_) - w.audio_end_sample);
                add(w, pos_, bp->offset_hz, end);
            });
            // Stage-1 detector: 8-FSK tones seen on this channel (fires within ~30 ms of traffic).
            bp->demod.set_ale_energy_callback([this] { last_activity_ = pos_; any_activity_ = true; });
        }
    }

    // openALE's stage-1 scan squelch on every branch (third_party/openALE Demodulator::set_scan_squelch_enabled):
    // a tonal block counts toward the 8-FSK detector only when its tone stands margin_db above the noise floor the
    // decoder learned from its own non-tonal blocks. margin_db < 0: off (openALE's default). It gates the stage-1
    // detection (the scan's "ALE activity" hold) and nothing else: the word decoder never sees it.
    void set_scan_squelch(double margin_db) {
        for (auto& b : branches_) {
            b->demod.set_scan_squelch_enabled(margin_db >= 0);
            if (margin_db >= 0) b->demod.set_scan_detect_margin_db(static_cast<float>(margin_db));
        }
    }

    // The next samples contain transport padding, which cannot establish an edge.
    void mark_input_loss(uint32_t n) {
        complete_start_ = false;
        last_gap_end_ = std::max(last_gap_end_, pos_ + n);
        quiet_begin_ = last_gap_end_;
    }

    void push(const int16_t* audio, uint32_t n) {
        track_quiet(audio, n);
        shifted_.resize(n);
        pos_ += n;
        for (auto& b : branches_) {
            b->shift.process(audio, shifted_.data(), n);
            b->demod.push_samples(shifted_.data(), n);
        }
        flush(pos_);
    }

    // Print every pending word (end of input).
    void finish() { flush(UINT64_MAX); }

    // Audio sample of the last sign of ALE traffic: tones detected, a word
    // decoded (pending or not), or a branch holding word sync. false if none yet.
    bool last_activity(uint64_t& sample) const {
        uint64_t a = any_activity_ ? last_activity_ : 0;
        bool any = any_activity_;
        for (auto& b : branches_)
            if (b->demod.is_word_locked()) { a = pos_; any = true; }
        sample = a;
        return any;
    }

    // Audio sample of the last word sync: a valid word decoded (pending or not), or a branch
    // holding word sync. Unlike last_activity, neither the stage-1 tone detector nor a
    // candidate that failed FEC counts. false if none yet.
    bool last_sync(uint64_t& sample) const {
        uint64_t a = any_sync_ ? last_sync_ : 0;
        bool any = any_sync_;
        for (auto& b : branches_)
            if (b->demod.is_word_locked()) { a = pos_; any = true; }
        sample = a;
        return any;
    }

private:
    struct Branch {
        double offset_hz;
        FreqShift shift;
        ale::ALE2GModem::Demodulator demod;
        explicit Branch(double off) : offset_hz(off), shift(-off, AUDIO_RATE) {}
    };
    struct Pending {
        ale::ALEWord word;
        uint64_t sample;
        double offset_hz;
        uint64_t end;
    };
    struct Quiet { uint64_t begin, end; };
    static constexpr uint64_t QUIET_SAMPLES = AUDIO_RATE / 10;
    static constexpr uint64_t EDGE_TOLERANCE = ale::SAMPLES_PER_SYMBOL / 2;
    std::vector<Quiet> quiet_;
    uint64_t quiet_begin_ = 0;
    uint64_t last_gap_end_ = 0;
    double signal_energy_ = 0, residual_energy_ = 0;
    uint64_t last_end_ = 0;
    bool complete_start_ = false;
    bool sound_ = false;
    ale::PreambleType terminator_ = ale::PreambleType::UNKNOWN;
    std::array<uint32_t, 5> sound_address_{};
    unsigned sound_address_length_ = 0;
    unsigned conclusion_words_ = 0;

    void track_quiet(const int16_t* audio, uint32_t n) {
        const uint64_t first = std::max(pos_, last_gap_end_);
        for (uint64_t at = first; at < pos_ + n; ++at) {
            const int16_t sample = audio[at - pos_];
            if (sample <= -200 || sample >= 200) {
                if (at - quiet_begin_ >= QUIET_SAMPLES) quiet_.push_back({quiet_begin_, at});
                quiet_begin_ = at + 1;
            }
        }
    }

    static bool near_edge(uint64_t a, uint64_t b) {
        return (a > b ? a - b : b - a) <= EDGE_TOLERANCE;
    }

    bool quiet_before(uint64_t start) const {
        return std::any_of(quiet_.begin(), quiet_.end(), [start](const Quiet& q) {
            return near_edge(q.end, start);
        });
    }

    bool quiet_after(uint64_t end) const {
        if (pos_ >= quiet_begin_ + QUIET_SAMPLES && near_edge(quiet_begin_, end)) return true;
        return std::any_of(quiet_.begin(), quiet_.end(), [end](const Quiet& q) {
            return near_edge(q.begin, end);
        });
    }

    // Finalize on the last word only. The earlier words keep their normal
    // delivery times, including the TO used by the capture controller.
    void measure_signal(Pending& p) {
        using ale::PreambleType;
        const uint64_t end = p.end > FreqShift::DELAY ? p.end - FreqShift::DELAY : 0;
        const uint64_t start = end > WORD_SAMPLES ? end - WORD_SAMPLES : 0;
        const auto type = p.word.type;
        const bool terminator = type == PreambleType::TIS || type == PreambleType::TWAS;
        if (!last_end_ || !near_edge(last_end_, start)) {
            const bool opening_word = type == PreambleType::TO || type == PreambleType::THRU || terminator;
            complete_start_ = opening_word && start >= last_gap_end_ && quiet_before(start);
            signal_energy_ = residual_energy_ = 0;
            sound_ = terminator;
            terminator_ = PreambleType::UNKNOWN;
            conclusion_words_ = 0;
            sound_address_length_ = 0;
        }
        if (conclusion_words_) {
            // A scanning sound can repeat its whole transmitter address.
            if (sound_ && type == terminator_ && p.word.raw_payload == sound_address_[0]) {
                if (sound_address_length_ && conclusion_words_ != sound_address_length_)
                    complete_start_ = false;
                sound_address_length_ = conclusion_words_;
                conclusion_words_ = 1;
            } else {
                const auto extension = conclusion_words_ % 2 ? PreambleType::DATA : PreambleType::REP;
                if (type != extension || conclusion_words_ >= sound_address_.size()) {
                    complete_start_ = false;
                } else if (sound_) {
                    if (!sound_address_length_) sound_address_[conclusion_words_] = p.word.raw_payload;
                    else if (conclusion_words_ >= sound_address_length_ ||
                             sound_address_[conclusion_words_] != p.word.raw_payload)
                        complete_start_ = false;
                }
                if (conclusion_words_ <= sound_address_.size()) ++conclusion_words_;
            }
        } else if (terminator) {
            terminator_ = type;
            conclusion_words_ = 1;
            if (sound_) sound_address_[0] = p.word.raw_payload;
        }
        last_end_ = end;
        signal_energy_ += p.word.audio_energy;
        residual_energy_ += p.word.residual_energy;
        if (p.word.audio_energy <= 0) complete_start_ = false;
        if (!quiet_after(end)) return;
        const bool complete_conclusion = conclusion_words_ &&
                                         (!sound_address_length_ || conclusion_words_ == sound_address_length_);
        if (complete_start_ && complete_conclusion)
            p.word.signal_sinad_score = signal_sinad_score(signal_energy_, residual_energy_);
        last_end_ = 0;
    }

    static constexpr uint64_t SAME_SLOT = WORD_SAMPLES / 2;  // same word if closer than this
    static constexpr uint64_t HOLD = WORD_SAMPLES;           // wait one word for other branches

    // Golay corrections summed over both halves above max_fec_ are mostly
    // miscorrections, so those words never enter a slot.
    void add(const ale::ALEWord& w, uint64_t sample, double offset_hz, uint64_t end) {
        if (w.fec_errors > max_fec_) return;
        last_activity_ = sample;
        any_activity_ = true;
        // The tracker also reports on-grid windows that failed Golay, the soft gate or
        // the character set (valid false). Such a report carries no word: one that
        // failed FEC keeps its defaults, type UNKNOWN and payload 0, which word24()
        // prints as e00000. It is traffic, not a word, so it never enters a slot.
        if (!w.valid) return;
        last_sync_ = sample;
        any_sync_ = true;
        for (auto& p : pending_) {
            uint64_t d = p.end > end ? p.end - end : end - p.end;
            if (d < SAME_SLOT) {
                if (better(w, offset_hz, p.word, p.offset_hz)) p = {w, sample, offset_hz, end};
                return;
            }
        }
        pending_.push_back({w, sample, offset_hz, end});
    }

    void flush(uint64_t now) {
        std::sort(pending_.begin(), pending_.end(),
                  [](const Pending& a, const Pending& b) { return a.end < b.end; });
        size_t k = 0;
        for (; k < pending_.size(); ++k) {
            Pending& p = pending_[k];
            if (now != UINT64_MAX && p.sample + HOLD > now) break;
            uint64_t s = p.sample > FreqShift::DELAY ? p.sample - FreqShift::DELAY : 0;
            measure_signal(p);
            cb_(p.word, s, p.offset_hz);
        }
        pending_.erase(pending_.begin(), pending_.begin() + k);
        // A pending word can still refer to a quiet interval before its start.
        const uint64_t retain = HOLD + 2 * WORD_SAMPLES + EDGE_TOLERANCE;
        quiet_.erase(std::remove_if(quiet_.begin(), quiet_.end(), [this, retain](const Quiet& q) {
            return pos_ - q.end > retain;
        }), quiet_.end());
    }

    static bool better(const ale::ALEWord& a, double ao, const ale::ALEWord& b, double bo) {
        if (a.golay_uncorrectable != b.golay_uncorrectable) return !a.golay_uncorrectable;
        if (a.unanimous_votes != b.unanimous_votes) return a.unanimous_votes > b.unanimous_votes;
        if (a.fec_errors != b.fec_errors) return a.fec_errors < b.fec_errors;
        return std::fabs(ao) < std::fabs(bo);
    }

    unsigned max_fec_;
    WordCallback cb_;
    std::vector<std::unique_ptr<Branch>> branches_;
    std::vector<Pending> pending_;
    std::vector<int16_t> shifted_;
    uint64_t pos_ = 0;
    uint64_t last_activity_ = 0;
    bool any_activity_ = false;
    uint64_t last_sync_ = 0;
    bool any_sync_ = false;
};

// Comma-separated list of offsets in Hz, each within +-1500.
inline bool parse_offsets(const char* s, std::vector<double>& out) {
    out.clear();
    std::string str(s);
    size_t start = 0;
    for (;;) {
        size_t comma = str.find(',', start);
        std::string tok = str.substr(start, comma == std::string::npos ? std::string::npos : comma - start);
        char* end = nullptr;
        double v = std::strtod(tok.c_str(), &end);
        if (tok.empty() || *end != '\0' || std::fabs(v) > 1500) return false;
        out.push_back(v);
        if (comma == std::string::npos) break;
        start = comma + 1;
    }
    return !out.empty();
}

// JSON-escape up to three word characters.
inline std::string json_chars(const ale::ALEWord& w) {
    std::string chars;
    for (int i = 0; i < 3 && w.address[i]; ++i) {
        char ch = w.address[i];
        if (ch == '"' || ch == '\\') chars += '\\';
        if (static_cast<unsigned char>(ch) < 0x20) {
            char esc[8];
            std::snprintf(esc, sizeof esc, "\\u%04x", ch);
            chars += esc;
        } else {
            chars += ch;
        }
    }
    return chars;
}

inline uint32_t word24(const ale::ALEWord& w) {
    return (static_cast<uint32_t>(w.type) & 7u) << 21 | (w.raw_payload & 0x1FFFFFu);
}

}  // namespace gale
