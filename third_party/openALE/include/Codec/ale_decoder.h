/**
 * \file Codec/ale_decoder.h
 * \brief ALE 2G word decoder: 49 FSK symbol values → ALEWord.
 *
 * Decoding pipeline (A.5.2.2.4 / A.5.2.6.3 / MIL-STD-188-141B).  The step names
 * mirror the standard's word-synchronisation criteria (A.5.2.6.3):
 *
 *   symbols[49] → 2/3 majority voter      → tx49 (49-bit) + unanimous-vote count
 *   tx49        → deinterleave + Golay FEC → word24   (successful "A"/"B" decode)
 *   word24      → parse_from_bits          → ALEWord  (acceptable character bits)
 *
 * Triple redundancy (A.5.2.2.4): each of the 49 transmitted-word bits is carried
 * three times WITHIN the single 49-symbol word — the three copies of bit i sit at
 * on-air bit positions i, i+49 and i+98 of the 147-bit stream those 49 symbols
 * carry (3 bits/symbol, MSB first).  The 2/3 majority voter recovers tx49 and
 * counts the UNANIMOUS positions (all three copies agree).
 *
 * unanimous_votes (A.5.2.6.3 "threshold of unanimous votes in the 2/3 majority
 * voter decoder"): 0..48 (bits 0..47 only; bit 48 / S49 excluded per A.5.2.2.4);
 * a clean, correctly-phased word scores 48.  It is the
 * standard's primary signal-quality / BER and triple-redundant-phase
 * discriminator.  decode() only computes and reports it (and stores it in the
 * ALEWord); the acceptance threshold is applied by the caller (the modem's
 * word-acquisition / grid-lock logic).
 *
 * Both methods are stateless and thread-safe.
 */

#pragma once

#include "FSK/ale_waveform.h"
#include "FEC/golay.h"
#include "Word/ale_word.h"
#include <cstdint>

namespace ale {

/// greybeard-ale: soft-decision quality of one decode (soft path only), per Golay
/// half (0 = coder A, 1 = coder B). Distances are sums of |summed likelihood| over
/// the bits where a codeword disagrees with the hard word, in units of the word's
/// noise power.
struct SoftQuality {
    float   dist[2]   = {0, 0};  ///< chosen codeword
    float   runner[2] = {0, 0};  ///< nearest other codeword found (total if none)
    float   total[2]  = {0, 0};  ///< sum of |likelihood| over the 24 bits
    uint8_t flips[2]  = {0, 0};  ///< hard bits the chosen codeword changed
    float   matched   = 0;       ///< chosen word's tone power over the other tones' mean
                                 ///< (reported, not gated: it grows with signal strength)
    float   capture   = 0;       ///< least over the three bit-copy regions of the chosen
                                 ///< word's tone power over the strongest tone's (0..1)
    bool    found     = false;   ///< both halves reached a codeword
    bool    pass      = false;   ///< soft quality gate passed
    bool    hard      = false;   ///< gate failed; the hard 2/3-majority decode was taken
                                 ///< (the caller's unanimous-vote threshold applies)
};

class ALEDecoder {
public:
    /**
     * Decode 49 received 8-FSK symbol values (0–7) to an ALE word.
     *
     * \param symbols_49          Pointer to 49 symbol values from Goertzel detection.
     * \param out                 [out] Decoded ALE word on success; its
     *                            unanimous_votes and fec_errors fields are always set.
     * \param fec                 [out] Combined Golay decode result (worst of A/B halves).
     * \param unanimous_votes_out [out, optional] Unanimous 2/3-vote count (0..48,
     *                            bits 0..47; S49 excluded); 48 = clean word (A.5.2.6.3).
     * \param golay_mode          Golay correction power (A.5.2.6.3); default Mode3_4.
     *
     * \return true if Golay produced DECODE_OK or DECODE_CORRECTED AND
     *         WordParser accepted the resulting 24-bit word.
     */
    static bool decode(const uint8_t* symbols_49,
                       ALEWord& out,
                       Golay::DecodeResult& fec,
                       uint8_t* unanimous_votes_out = nullptr,
                       GolayMode golay_mode = GolayMode::Mode3_4,
                       const float* tone_powers_49x8 = nullptr,
                       SoftQuality* soft_out = nullptr,
                       bool (*alternate_word)(uint32_t) = nullptr);

    /// greybeard-ale: combine the three copies of each bit by summed log-likelihood
    /// from the tone powers (tone_powers_49x8 given) instead of the 2/3 vote.
    /// Unanimous votes are still counted on the hard symbols. Off by default.
    ///
    /// greybeard-ale: with soft combining on and tone powers given, each Golay half is
    /// also decoded by soft decision (Chase: flip every combination of the
    /// chase-bits least reliable bits, table-decode each, keep the codeword nearest
    /// in soft distance), and the soft quality gate decides success in place of
    /// Golay's detected-error flag; the caller's unanimous-vote threshold no longer
    /// applies. fec.errors_corrected is the number of hard bits the chosen codewords
    /// changed, both halves together. When the gate fails, the 2/3-majority word is
    /// Golay-decoded in golay_mode instead and taken at up to MAX_GOLAY_ERRORS
    /// corrections (SoftQuality::hard); the vote threshold then applies again.
    static void set_soft_combining(bool on);
    static bool soft_combining();

    /// greybeard-ale: soft quality gate: on both halves dist / total at most
    /// max_share and (runner - dist) at least min_gap, and in each of the three
    /// bit-copy regions the re-encoded word's tones hold at least min_capture of the
    /// strongest tone's power (SoftQuality::capture). Defaults come from measured
    /// distributions of true words against false candidates (README.md). Settable
    /// for tests/soft_gate_stats.cpp.
    static void set_soft_params(int chase_bits, float max_share, float min_gap,
                                float min_capture);
    static int   soft_chase_bits();
    static float soft_max_share();
    static float soft_min_gap();
    static float soft_min_capture();
};

} // namespace ale
