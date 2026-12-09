/**
 * \file Codec/ale_decoder.cpp
 *
 * Changed by greybeard-ale (marked "greybeard-ale:"): optional soft combining of the
 * three copies of each bit, and with it soft-decision (Chase) Golay decoding and a
 * soft quality gate.
 */

#include "Codec/ale_decoder.h"
#include "Codec/ale_encoder.h"
#include "FEC/ale_fec_codec.h"

#include <algorithm>
#include <atomic>
#include <cmath>

namespace ale {

static std::atomic<bool> g_soft{false};
void ALEDecoder::set_soft_combining(bool on) { g_soft = on; }
bool ALEDecoder::soft_combining() { return g_soft; }

// greybeard-ale: soft-decision parameters. See README.md for the measurements behind
// the gate.
static std::atomic<int>   g_chase_bits{6};
static std::atomic<float> g_max_share{0.04f};
static std::atomic<float> g_min_gap{4.0f};
static std::atomic<float> g_min_capture{0.75f};
void ALEDecoder::set_soft_params(int chase_bits, float max_share, float min_gap,
                                 float min_capture)
{
    g_chase_bits  = std::clamp(chase_bits, 0, 12);
    g_max_share   = max_share;
    g_min_gap     = min_gap;
    g_min_capture = min_capture;
}
int   ALEDecoder::soft_chase_bits()  { return g_chase_bits; }
float ALEDecoder::soft_max_share()   { return g_max_share; }
float ALEDecoder::soft_min_gap()     { return g_min_gap; }
float ALEDecoder::soft_min_capture() { return g_min_capture; }

namespace {

// greybeard-ale: Chase decoding of one Golay (24,12) half. L[i] is the summed
// likelihood of codeword bit i (natural form, coder B's check bits already
// un-inverted; > 0 means 1). Returns false if no test pattern reached a codeword.
bool chase_half(const float* L, int chase_bits, uint16_t& info_out,
                float& dist, float& runner, float& total, uint8_t& flips)
{
    uint32_t hard = 0;
    float a[24];
    total = 0;
    for (int i = 0; i < 24; ++i) {
        a[i] = std::fabs(L[i]);
        total += a[i];
        if (L[i] > 0) hard |= 1u << i;
    }
    int idx[24];
    for (int i = 0; i < 24; ++i) idx[i] = i;
    std::partial_sort(idx, idx + chase_bits, idx + 24,
                      [&](int x, int y) { return a[x] < a[y]; });

    const float none = 1e30f;
    float    best = none, second = none;
    uint32_t best_cw = 0;
    for (uint32_t m = 0; m < (1u << chase_bits); ++m) {
        uint32_t y = hard;
        for (int j = 0; j < chase_bits; ++j)
            if ((m >> j) & 1u) y ^= 1u << idx[j];
        uint16_t info = 0;
        const Golay::DecodeResult r = Golay::decode(y, info, GolayMode::Mode3_4);
        if (r.flag != Golay::DECODE_OK && r.flag != Golay::DECODE_CORRECTED) continue;
        const uint32_t cw = Golay::encode(info);
        if (best < none && cw == best_cw) continue;
        float d = 0;
        for (uint32_t diff = cw ^ hard; diff; diff &= diff - 1)
            d += a[__builtin_ctz(diff)];
        if (d < best) {
            if (best < none) second = best;
            best = d;
            best_cw = cw;
        } else if (d < second) {
            second = d;   // a codeword other than best_cw (equal ones were skipped)
        }
    }
    if (best == none) return false;
    info_out = static_cast<uint16_t>(best_cw >> 12);
    dist     = best;
    runner   = second < none ? second : total;
    flips    = static_cast<uint8_t>(__builtin_popcount(best_cw ^ hard));
    return true;
}

}  // namespace

bool ALEDecoder::decode(const uint8_t* symbols_49,
                        ALEWord& out,
                        Golay::DecodeResult& fec,
                        uint8_t* unanimous_votes_out,
                        GolayMode golay_mode,
                        const float* pw,
                        SoftQuality* soft_out,
                        bool (*alternate_word)(uint32_t))
{
    out.alternate_format = false;
    // greybeard-ale: per on-air bit, max-log likelihood from the 8 tone powers of its
    // symbol, (max over tones with the bit 1 - max over tones with it 0), scaled by the
    // word's noise power: the mean of the 7 losing tones over the 49 symbols.
    float llr[SYMBOLS_PER_WORD * BITS_PER_SYMBOL];
    if (pw) {
        double noise = 0;
        for (uint32_t k = 0; k < SYMBOLS_PER_WORD; ++k) {
            const float* p = pw + k * 8;
            float mx = *std::max_element(p, p + 8), sum = 0;
            for (int t = 0; t < 8; ++t) sum += p[t];
            noise += (sum - mx) / 7.0;
        }
        noise = std::max(noise / SYMBOLS_PER_WORD, 1e-9);
        for (uint32_t pbit = 0; pbit < SYMBOLS_PER_WORD * BITS_PER_SYMBOL; ++pbit) {
            const float* p = pw + (pbit / BITS_PER_SYMBOL) * 8;
            const uint32_t lane = BITS_PER_SYMBOL - 1u - pbit % BITS_PER_SYMBOL;
            float m1 = 0, m0 = 0;
            for (uint32_t s = 0; s < 8; ++s) {
                if ((s >> lane) & 1u) m1 = std::max(m1, p[s]);
                else                  m0 = std::max(m0, p[s]);
            }
            llr[pbit] = static_cast<float>((m1 - m0) / noise);
        }
    }

    // ── 2/3 majority voter + unanimous-vote count (A.5.2.6.3) ───────────────
    // Triple redundancy (A.5.2.2.4): each of the 49 transmitted-word bits is
    // carried 3× within the single 49-symbol word. The 3 copies of bit `b`
    // occupy on-air bit positions b, b+49, b+98 of the 147-bit stream those
    // 49 symbols carry (BITS_PER_SYMBOL bits/symbol, MSB first): on-air bit
    // position p lives in symbol p/BITS_PER_SYMBOL, sub-bit lane
    // (BITS_PER_SYMBOL - 1 - p % BITS_PER_SYMBOL).
    //
    // For bits 0..47 take the 2/3 majority and tally the UNANIMOUS positions
    // (all 3 copies agree) — the standard's "threshold of unanimous votes in
    // the 2/3 majority voter decoder" quality/triple-redundant-phase metric.
    // Bit 48 (S49, stuff bit) is not voted: stays 0, excluded from the
    // unanimous count per A.5.2.2.4 ("48 possible votes").
    uint64_t tx49            = 0;
    uint64_t hard49          = 0;   // greybeard-ale: 2/3 majority, for the soft fallback
    uint8_t  unanimous_votes = 0;
    float    lsum[SYMBOLS_PER_WORD - 1];   // greybeard-ale: summed likelihood per bit
    for (uint32_t bit = 0; bit < SYMBOLS_PER_WORD - 1u; ++bit) {
        uint8_t ones = 0;   // number of '1's among this bit's three copies
        for (uint32_t copy = 0; copy < SYMBOL_REPETITION; ++copy) {
            const uint32_t p    = bit + copy * SYMBOLS_PER_WORD;        // 0..146
            const uint8_t  cbit = (symbols_49[p / BITS_PER_SYMBOL]
                                   >> (BITS_PER_SYMBOL - 1u - p % BITS_PER_SYMBOL)) & 1u;
            ones = static_cast<uint8_t>(ones + cbit);
        }
        if (ones == 0u || ones == SYMBOL_REPETITION)   // all three copies agree
            ++unanimous_votes;
        if (ones * 2u > SYMBOL_REPETITION)
            hard49 |= (1ULL << bit);
        if (pw) {                                      // soft: summed likelihood
            float l = 0;
            for (uint32_t copy = 0; copy < SYMBOL_REPETITION; ++copy)
                l += llr[bit + copy * SYMBOLS_PER_WORD];
            lsum[bit] = l;
            if (l > 0) tx49 |= (1ULL << bit);
        } else if (ones * 2u > SYMBOL_REPETITION)      // 2/3 majority → bit is 1
            tx49 |= (1ULL << bit);
    }
    out.unanimous_votes = unanimous_votes;
    if (unanimous_votes_out)
        *unanimous_votes_out = unanimous_votes;

    uint32_t word24 = 0;
    if (pw && soft_combining()) {
        // greybeard-ale: soft-decision Golay. Transmitted bit 2k carries coder A's
        // codeword bit 23-k, bit 2k+1 coder B's (word_interleaver.cpp); coder B's
        // check bits (codeword bits 11..0) are sent inverted, so their likelihoods
        // change sign (ale_fec_codec.cpp, flip_coder_b_check_bits).
        float la[24], lb[24];
        for (int k = 0; k < 24; ++k) {
            la[23 - k] = lsum[2 * k];
            lb[23 - k] = (23 - k) < 12 ? -lsum[2 * k + 1] : lsum[2 * k + 1];
        }
        SoftQuality q;
        uint16_t upper = 0, lower = 0;
        const int cb = soft_chase_bits();
        const bool fa = chase_half(la, cb, upper, q.dist[0], q.runner[0], q.total[0], q.flips[0]);
        const bool fb = chase_half(lb, cb, lower, q.dist[1], q.runner[1], q.total[1], q.flips[1]);
        q.found = fa && fb;
        word24 = (static_cast<uint32_t>(upper) << 12) | lower;
        if (q.found) {
            // Re-encode the chosen word to its 49 symbols. matched (reported only):
            // power in those tones over the mean of the other seven, whole word.
            // capture (gated): per bit-copy region, the chosen tones' power over the
            // strongest tone's power in the same symbols; the least of the three.
            // Copy c of every bit is on-air bits 49c..49c+48, symbols 49c/3 to
            // (49c+48)/3 (the two boundary symbols carry two copies each).
            // capture is a ratio of powers in the same symbols and at most 1, so it
            // does not grow with signal strength; taken per region, a window that
            // holds signal in one copy and noise in another fails on the noise one,
            // where a strong copy would otherwise outweigh two weak ones.
            const auto tsym = ALEEncoder::encode_tx49(
                ALEFECCodec::interleave_word(ALEFECCodec::encode_word(word24)));
            double matched = 0, others = 0;
            double rm[SYMBOL_REPETITION] = {}, rx[SYMBOL_REPETITION] = {};
            for (uint32_t k = 0; k < SYMBOLS_PER_WORD; ++k) {
                const float* p = pw + k * 8;
                float all = 0, mx = 0;
                for (int t = 0; t < 8; ++t) { all += p[t]; mx = std::max(mx, p[t]); }
                matched += p[tsym[k]];
                others  += (all - p[tsym[k]]) / 7.0;
                for (uint32_t c = 0; c < SYMBOL_REPETITION; ++c) {
                    const uint32_t lo = c * SYMBOLS_PER_WORD / BITS_PER_SYMBOL;
                    const uint32_t hi = (c * SYMBOLS_PER_WORD + SYMBOLS_PER_WORD - 1)
                                        / BITS_PER_SYMBOL;
                    if (k >= lo && k <= hi) { rm[c] += p[tsym[k]]; rx[c] += mx; }
                }
            }
            q.matched = static_cast<float>(matched / std::max(others, 1e-9));
            q.capture = 1.0f;
            for (uint32_t c = 0; c < SYMBOL_REPETITION; ++c)
                q.capture = std::min(q.capture,
                                     static_cast<float>(rm[c] / std::max(rx[c], 1e-9)));
        }
        const float share = soft_max_share(), gap = soft_min_gap();
        q.pass = q.found && q.capture >= soft_min_capture();
        for (int h = 0; h < 2 && q.pass; ++h)
            q.pass = q.dist[h] <= share * q.total[h] && q.runner[h] - q.dist[h] >= gap;
        const uint8_t flips = static_cast<uint8_t>(q.flips[0] + q.flips[1]);
        if (!q.pass)       fec = { Golay::DECODE_DETECTED, 0 };
        else if (flips)    fec = { Golay::DECODE_CORRECTED, flips };
        else               fec = { Golay::DECODE_OK, 0 };

        // greybeard-ale: the soft gate never vetoes a word the hard decoder takes. On a
        // gate failure, decode the 2/3-majority word as hard decoding does (golay_mode,
        // at most MAX_GOLAY_ERRORS corrections); q.hard tells the caller to apply its
        // unanimous-vote threshold to it.
        if (!q.pass) {
            Golay::DecodeResult h;
            const uint32_t w = ALEFECCodec::deinterleave_word(hard49, h, golay_mode);
            q.hard = (h.flag == Golay::DECODE_OK || h.flag == Golay::DECODE_CORRECTED)
                     && h.errors_corrected <= MAX_GOLAY_ERRORS;
            if (q.hard) { word24 = w; fec = h; }
        }
        if (soft_out) *soft_out = q;
    } else {
        // ── Successful Golay decode of the "A"/"B" word bits (A.5.2.6.3) ────────
        // Deinterleave the 2 Golay channels (A.5.2.2.3), FEC-decode both halves.
        // DECODE_DETECTED on either half = uncorrectable error → not a successful
        // decode; DECODE_OK / DECODE_CORRECTED = errors within the code's power.
        word24 = ALEFECCodec::deinterleave_word(tx49, fec, golay_mode);
    }
    out.fec_errors = fec.errors_corrected;
    out.golay_uncorrectable = (fec.flag != Golay::DECODE_OK
                               && fec.flag != Golay::DECODE_CORRECTED);
    if (out.golay_uncorrectable)
        return false;

    // ── Acceptable character bits (A.5.2.6.3) ───────────────────────────────
    // parse_from_bits validates each of the 3 characters against the word's
    // ASCII subset (Basic 38 for address words, Expanded 64 for DATA/REP).
    WordParser parser;
    if (parser.parse_from_bits(word24, out)) return true;
    if (!alternate_word || !alternate_word(word24)) return false;
    out.alternate_format = true;
    out.valid = true;
    return true;
}

} // namespace ale
