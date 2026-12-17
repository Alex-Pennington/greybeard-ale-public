/**
 * \file Modem/word_grid_tracker.cpp
 * greybeard-ale: 64-bit sample positions from upstream 45a5c61 (#251).
 * \brief A.5.2.6.3 grid-lock state machine — WordGridTracker implementation.
 *
 * Logic extracted verbatim from ALE2GModem::Demodulator. Mechanical changes:
 *   - write_pos passed as explicit param (was write_pos_ member)
 *   - gate_word_() takes DecodedCandidate instead of 3 separate out-params
 *   - try_emit_decoded_()/try_emit_uncorrectable_() receive write_pos explicitly
 *
 * Changed by greybeard-ale (marked "greybeard-ale:"): DATA/REP/CMD may cold-lock on a
 * clean decode; refinement window stays open
 * up to three symbols until a clean candidate is found, and candidates are ranked by
 * decode quality before energy; a cold-lock on a corrected word is taken over by a clean
 * decode inside its min-spacing window.
 */

#include "Modem/word_grid_tracker.h"
#include "Word/ale_word.h"

namespace ale {
namespace ALE2GModem {

void WordGridTracker::reset()
{
    grid_locked_   = false;
    grid_anchor_   = 0;
    anchor_aqc_part2_ = false;
    anchor_aqc_command_intro_ = false;
    aqc_command_words_left_ = 0;
    anchor_weak_   = false;
    uncorr_anchor_ = 0;
    ref_.reset();
    op_.restore_base();
}

void WordGridTracker::process_candidate(const DecodedCandidate& c, uint64_t write_pos)
{
    // Boundary refinement: REFINE_SAMPLES past first passing candidate, the true
    // boundary is bracketed — commit best candidate.
    // greybeard-ale: was one symbol. A window starting two symbols early can still
    // pass Golay with 4 corrections and win, anchoring the grid early and
    // blocking the real first word (vector sound_tis_dl1abc).
    // Once the best candidate decodes with no Golay corrections, the window closes
    // one symbol after it, as upstream; a clean word is not anchored late. Until
    // then it stays open up to REFINE_SAMPLES after the first candidate.
    if (ref_.active && ((ref_.best_word.fec_errors == 0
                         && (write_pos - ref_.best_pos) >= SAMPLES_PER_SYMBOL)
                        || (write_pos - ref_.first_pos) >= REFINE_SAMPLES))
        commit_refined_word_();

    // Grid-loss timeout: no re-anchor within GRID_TIMEOUT_SAMPLES → tx ended
    // or faded past recovery. Release lock here (not just via on_silence_gap())
    // so the grid also drops on the same channel once tx stops.
    if (grid_locked_ && !ref_.active
        && (write_pos - grid_anchor_) > GRID_TIMEOUT_SAMPLES) {
        on_silence_gap();
    }

    if (c.decoded_ok && gate_word_(c, write_pos))
        try_emit_decoded_(c.word, c.word_energy, c.unanimous_votes, write_pos);
    else if (!c.decoded_ok && !ref_.active && grid_locked_
             && c.unanimous_votes >= op_.min_unanimous
             && (c.word.golay_uncorrectable || !c.word.valid))
        try_emit_uncorrectable_(c.word, write_pos);
}

void WordGridTracker::on_silence_gap()
{
    // Tx ended: flush pending boundary refinement (best candidate is a fully
    // gated word — don't lose it), release grid, return to base (acquisition)
    // operating point so next tx re-acquires with full tolerance.
    if (ref_.active) commit_refined_word_();
    if (grid_locked_) op_.restore_base();
    grid_locked_ = false;
    anchor_aqc_command_intro_ = false;
    aqc_command_words_left_ = 0;
}

bool WordGridTracker::gate_word_(const DecodedCandidate& c, uint64_t write_pos) const
{
    // A.5.2.6.3 criterion 1: unanimous-vote threshold
    // greybeard-ale: a soft decode has passed the decoder's soft quality gate
    // instead (ALEDecoder::decode), so the vote threshold does not apply to it.
    if (!c.soft && c.unanimous_votes < op_.min_unanimous)
        return false;

    const bool clean_decode = (c.fec.flag == Golay::DECODE_OK);

    // Packed AQC command and payload words have no ASCII redundancy.
    // Accept them only in an established slot after an address anchor.
    if (c.word.alternate_format && (c.word.type == PreambleType::DATA ||
        c.word.type == PreambleType::REP || c.word.type == PreambleType::CMD)) {
        if (!grid_locked_ || aqc_command_words_left_ == 0) return false;
        const auto distance = write_pos - grid_anchor_;
        const auto on_slot = [distance](uint32_t slot) {
            return distance + SAMPLES_PER_SYMBOL >= slot && distance <= slot + SAMPLES_PER_SYMBOL;
        };
        return on_slot(WORD_SAMPLES) ||
               (anchor_aqc_part2_ && on_slot(WORD_SAMPLES + 7 * SAMPLES_PER_SYMBOL));
    }

    // Initial acquisition: only address-opening preambles cold-lock the grid.
    // DATA/REP are extension words (a DATA cold-lock would offset the grid by
    // one Trw); CMD has no char-set gate, unreliable anchor under noise;
    // THRU only appears mid-rotation in group scanning calls.
    // greybeard-ale: a scanning receiver often arrives mid-call, in an AMD message or
    // the DATA/REP tail of an address. Those words may also cold-lock, but only on a
    // decode no noise reaches: no Golay corrections and near-unanimous votes.
    if (!grid_locked_) {
        if (c.word.type == PreambleType::TO || c.word.type == PreambleType::TIS
            || c.word.type == PreambleType::TWAS || c.word.type == PreambleType::FROM)
            return true;
        // Unlike baseline THRU, a bare AQC INLINK can start a response
        // (141B Appendix A A.5.8.2.7.4). Its address pair is checked above the demodulator.
        const bool aqc_inlink = c.word.alternate_format && c.word.type == PreambleType::THRU &&
                               (c.word.raw_payload & 15u) == 0;
        return (aqc_inlink || c.word.type == PreambleType::DATA || c.word.type == PreambleType::REP
                || c.word.type == PreambleType::CMD)
            && clean_decode && c.word.fec_errors == 0 && c.unanimous_votes >= MIDCALL_MIN_VOTES;
    }

    // Continuing sync: ignore candidates within ~1 full word of the previous
    // committed word boundary.
    const uint64_t samples_since = write_pos - grid_anchor_;
    const uint32_t min_spacing   = WORD_SAMPLES - SAMPLES_PER_SYMBOL;
    // greybeard-ale: after a silence gap, a window straddling the gap noise and the
    // first symbols of the next transmission can pass as an address word with Golay
    // corrections and cold-lock the grid a few symbols early; the true first word
    // then falls inside the min-spacing window and is lost. Two real words cannot
    // overlap, so a clean, near-unanimous decode there proves the corrected anchor
    // false and takes the grid over (vector handshake in tests/replay_lost_word.py).
    if (samples_since < min_spacing)
        return anchor_weak_ && samples_since > SAMPLES_PER_SYMBOL
            && clean_decode && c.word.fec_errors == 0 && c.unanimous_votes >= MIDCALL_MIN_VOTES;

    if (clean_decode)
        return true;

    // FEC-corrected decode: accept only on-grid (within 1 symbol of an
    // expected boundary — A.5.2.6.3 criterion 9).
    const uint32_t phase = static_cast<uint32_t>(samples_since % WORD_SAMPLES);
    // Appendix A A.5.8.1.6.1 puts a seven-symbol PSK segment only
    // after AQC PART2 (baseline FROM's preamble value). Each accepted
    // word reanchors the grid, so the displaced slot does not persist.
    constexpr uint32_t psk = 7 * SAMPLES_PER_SYMBOL;
    if (anchor_aqc_part2_ && c.word.alternate_format &&
        phase >= psk - SAMPLES_PER_SYMBOL && phase <= psk + SAMPLES_PER_SYMBOL)
        return true;
    return (phase <= SAMPLES_PER_SYMBOL) ||
           (phase >= WORD_SAMPLES - SAMPLES_PER_SYMBOL);
}

void WordGridTracker::try_emit_decoded_(const ALEWord& word, float word_energy,
                                        uint8_t unanimous_votes, uint64_t write_pos)
{
    // Do NOT accept the first passing offset: decode is shift-tolerant to
    // ~half a symbol, so the earliest offset precedes the true word boundary
    // and would poison the SINAD measurement. Track the candidate whose
    // summed winning-tone energy peaks at the true boundary;
    // commit_refined_word_() emits the best one after one symbol.
    if (!ref_.active) {
        ref_.active      = true;
        ref_.first_pos   = write_pos;
        ref_.best_energy = -1.0f;
    }
    // greybeard-ale: rank by decode quality first (fewer Golay corrections, then
    // more unanimous votes); energy only breaks ties between equally good
    // decodes, which is where it finds the exact boundary.
    bool better;
    if (ref_.best_energy < 0.0f)                         better = true;
    else if (word.fec_errors != ref_.best_word.fec_errors) better = word.fec_errors < ref_.best_word.fec_errors;
    else if (unanimous_votes != ref_.best_votes)         better = unanimous_votes > ref_.best_votes;
    else                                                 better = word_energy > ref_.best_energy;
    if (better) {
        ref_.best_energy = word_energy;
        ref_.best_pos    = write_pos;
        ref_.best_votes  = unanimous_votes;
        ref_.best_word   = word;
    }
}

void WordGridTracker::try_emit_uncorrectable_(const ALEWord& word, uint64_t write_pos)
{
    // Grid-locked, quality-thresholded NON-decoded word: report via word_cb_
    // with word.valid=false so downstream sees every on-grid word. Fire only
    // at phase==0 (exact grid slot) — straddles at phase 4 / WORD_SAMPLES-4
    // are Golay-uncorrectable mashes of two adjacent words, not real words,
    // and would inflate BER by 48 per spurious fire (A.5.4.1.1).
    const uint64_t samples_since = write_pos - grid_anchor_;
    const uint32_t min_sp        = WORD_SAMPLES - SAMPLES_PER_SYMBOL;
    if (samples_since < min_sp) return;
    const uint32_t phase = static_cast<uint32_t>(samples_since % WORD_SAMPLES);
    if ((phase == 0u) && (write_pos - uncorr_anchor_ >= min_sp)) {
        uncorr_anchor_ = write_pos;
        if (word_cb_) word_cb_(word);
    }
}

void WordGridTracker::commit_refined_word_()
{
    // Anchor grid at the best-aligned candidate so next word's decode window
    // and per-symbol SINAD line up with true symbol boundaries.
    // greybeard-ale: a cold-lock on a corrected word stays open to a clean takeover.
    anchor_weak_ = !grid_locked_ && ref_.best_word.fec_errors > 0;
    grid_locked_ = true;
    grid_anchor_ = ref_.best_pos;
    const auto& word = ref_.best_word;
    anchor_aqc_part2_ = word.alternate_format && word.type == PreambleType::FROM;
    // DE(8)=9 and DE(9)=14 introduce a single directed AQC control
    // command that requests acknowledgment (141B Table A-XLIV).
    if (anchor_aqc_command_intro_ && anchor_aqc_part2_ && (word.raw_payload & 15u) == 14)
        aqc_command_words_left_ = 4;
    else if (aqc_command_words_left_ &&
             (word.type == PreambleType::CMD || word.type == PreambleType::DATA || word.type == PreambleType::REP))
        --aqc_command_words_left_;
    else
        aqc_command_words_left_ = 0;
    anchor_aqc_command_intro_ = word.alternate_format && word.type == PreambleType::THRU &&
                                (word.raw_payload & 15u) == 9;
    ref_.active  = false;

    // A.5.2.6.3 "DO": fold committed word's quality into adaptive estimate,
    // update operating point.
    if (op_.adaptive) {
        op_.afec.observe(ref_.best_votes);
        op_.mode          = op_.afec.mode();
        op_.min_unanimous = op_.afec.threshold();
    }
    if (word_cb_) word_cb_(ref_.best_word);
}

} // namespace ALE2GModem
} // namespace ale
