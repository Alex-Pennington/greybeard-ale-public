// SPDX-License-Identifier: GPL-3.0-or-later
//
// 3G ALE burst encoding (stage 9, step 3): PDU fields to channel tribits, and tribits to
// 8 kHz audio, per STANAG 4538 Edition 1, Annex C, section 13 [1]. Every table, code,
// interleaver and spreading sequence is the decoder's own (src/ale3g_tables.h,
// src/ale3g.h, src/ale3g_decode.h): each step here is the inverse of the step the decoder
// undoes, so encoder and decoder have one source of truth. docs/ale3g.md says what was
// measured against the T9 recordings and what is inferred.
//
//   BW0  26 bits: RLSU PDU (6.3) with its CRC-8 or CRC-4; tail-biting K=7 code, 4x13
//        interleaver, Walsh-16 x 4 over the BW1 PN; TLC 256 + BW0 preamble 384 + 832.
//   BW1  48 bits: HDL_ACK, HDL_EOT (7.1.4) or TM (6.9.4); tail-biting K=9 code, 16x9
//        interleaver, Walsh-16 x 4; TLC 256 + BW1 preamble 576 + 2304.
//   BW2  NumPKTs packets of 1881 bits, each with a CRC-32 and 7 flush bits; one rate-1/4
//        K=8 coded block per transmission, rotation, Gray coding, frames of 32 + 16 known,
//        BW2 register spreading; TLC 240 + 64 + 960 per packet (13.6).
//   BW3  one packet of 8n + 25 bits with a CRC-32 and 7 flush bits; one K=7 coded block,
//        interleaver, Walsh-16 over a period-32 PN; BW3 preamble 640 + 32n + 256 (13.7).
//   BW5  50 bits: FLSU/FTM PDU (5.3) with its CRC-8; tail-biting K=7 code, 10x10
//        interleaver, Walsh-16 x 4; TLC 256 + BW1 preamble 576 + 1600 (13.9).
//
// [1] NATO, "Technical Standards for an Automatic Radio Control System (ARCS) for HF
//     Communication Links," STANAG 4538, Ed. 1, Annex C.

#pragma once

#include "ale3g_decode.h"

#include <string>
#include <vector>

namespace ale3g {

using Syms = std::vector<uint8_t>;

// ---- bits --------------------------------------------------------------------------------

inline void put_bits(Bits& b, uint32_t v, int n) {  // most significant bit first
    for (int i = n - 1; i >= 0; --i) b.push_back(uint8_t((v >> i) & 1u));
}

// Appends the K-bit CRC of b (13.3: register from zero, sent C(K-1) first).
inline void append_crc(Bits& b, uint32_t poly, int K) {
    put_bits(b, crc(b.data(), int(b.size()), poly, K), K);
}

// ---- convolutional encoder ----------------------------------------------------------------
//
// The inverse of viterbi(): the same delay masks (bit d of a mask is the input d steps ago),
// output i of step t at index t*n + i. Tail-biting starts the register in the state the last
// K-1 inputs leave it in, so it ends where it began; otherwise it starts at zero and the
// caller has appended the flush bits.
inline Bits conv_encode(const Bits& u, const std::vector<uint32_t>& polys, int K, bool tailbiting) {
    const uint32_t smask = (1u << (K - 1)) - 1, wmask = (1u << K) - 1;
    const int N = int(u.size());
    uint32_t st = 0;
    if (tailbiting)
        for (int d = 0; d < K - 1 && d < N; ++d) st |= uint32_t(u[size_t(N - 1 - d)] & 1u) << d;
    Bits out;
    out.reserve(size_t(N) * polys.size());
    for (int t = 0; t < N; ++t) {
        uint32_t w = ((st << 1) | (u[size_t(t)] & 1u)) & wmask;
        for (uint32_t p : polys) out.push_back(uint8_t(parity(w & p)));
        st = w & smask;
    }
    return out;
}

// Block interleaver (13.2): the f-th bit fetched is coded bit fetch_order(il)[f]. Empty when
// the parameters make no permutation or do not fit the block.
inline Bits interleave(const Bits& coded, const Interleaver& il) {
    std::vector<int> ord = fetch_order(il);
    if (ord.size() != coded.size()) return {};
    Bits f(coded.size());
    for (size_t i = 0; i < ord.size(); ++i) f[i] = coded[size_t(ord[i])];
    return f;
}

// Walsh word of four fetched bits, b3 first (13.5.5).
inline int walsh_word(const uint8_t* f) { return (f[0] << 3) | (f[1] << 2) | (f[2] << 1) | f[3]; }

// ---- Walsh-64 bursts: BW0, BW1, BW5 -------------------------------------------------------

struct WalshSpec {
    const uint8_t* pre;
    int npre, nbits, K;
    const std::vector<uint32_t>* code;
    const Interleaver* il;
};
inline const WalshSpec SPEC_BW0{BW0_PRE, 384, 26, 7, &CODE_K7, &IL_BW0};  // 13.4
inline const WalshSpec SPEC_BW1{BW1_PRE, 576, 48, 9, &CODE_K9, &IL_BW1};  // 13.5
inline const WalshSpec SPEC_BW5{BW1_PRE, 576, 50, 7, &CODE_K7, &IL_BW5};  // 13.9: BW5 tables = BW1's

// TLC 256, the preamble, then each 4 fetched bits as one Walsh-16 word sent 4 times (64
// symbols), each chip added to the BW1 PN (period 256; BW0's and BW5's equal it, 13.4.6,
// 13.9.6). Empty when the payload is not nbits long.
inline Syms walsh64_burst(const Bits& payload, const WalshSpec& w, bool with_tlc = true) {
    if (int(payload.size()) != w.nbits) return {};
    Bits f = interleave(conv_encode(payload, *w.code, w.K, true), *w.il);
    if (f.empty()) return {};
    Syms s;
    if (with_tlc) s.insert(s.end(), TLC, TLC + 256);
    s.insert(s.end(), w.pre, w.pre + w.npre);
    for (size_t blk = 0; blk * 4 < f.size(); ++blk) {
        int word = walsh_word(&f[blk * 4]);
        for (int i = 0; i < 64; ++i) {
            size_t k = blk * 64 + size_t(i);
            s.push_back(uint8_t((BW1_PN[k % 256] + walsh_chip(word, i % 16)) & 7));
        }
    }
    return s;
}

// ---- BW2 (13.6) ----------------------------------------------------------------------------

// One forward transmission. packets: NumPKTs (3, 6, 12 or 24) data packets of 1881 bits
// (Payload 1864 + Sequence Number 17, Table 7.1.4.1-1). Each gets its CRC-32 and 7 flush
// bits (13.6.3, 13.6.4); coded block `block` of the rate 1/4 K=8 code (13.6.5); three bits
// per symbol, first bit most significant; rotated `rot` times toward the LSB and Gray-coded
// (13.6.6); frames of 32 data + 16 zero symbols (13.6.7); the BW2 register seeded by
// FTcount spreads the 64-zero preamble and every frame (13.6.8). Edition 1 sets block =
// FTcount mod 4 and rot = FTcount mod 3. Empty on a bad argument.
inline Syms bw2_burst(const std::vector<Bits>& packets, int ftcount, int block, int rot) {
    const int npk = int(packets.size());
    if (!(npk == 3 || npk == 6 || npk == 12 || npk == 24) || block < 0 || block > 3 || rot < 0 || rot > 2 || ftcount < 0)
        return {};
    int mod_to_gray[8];
    for (int g = 0; g < 8; ++g) mod_to_gray[BW2_GRAY_TO_MOD[g]] = g;
    std::vector<uint8_t> pn = bw2_pn(ftcount, 64 + 960 * npk);
    Syms s(TLC, TLC + 240);
    for (int k = 0; k < 64; ++k) s.push_back(pn[size_t(k)]);
    for (int p = 0; p < npk; ++p) {
        Bits e = packets[size_t(p)];
        if (e.size() != 1881) return {};
        append_crc(e, CRC32_POLY, 32);
        e.insert(e.end(), 7, 0);
        Bits c = conv_encode(e, {CODE_K8[size_t(block)]}, 8, false);  // 1920 coded bits
        for (int f = 0; f < 20; ++f)
            for (int j = 0; j < 48; ++j) {
                int v = 0;
                if (j < 32) {
                    size_t i = size_t(f * 32 + j) * 3;
                    int M = (c[i] << 2) | (c[i + 1] << 1) | c[i + 2];
                    for (int r = 0; r < rot; ++r) M = ((M >> 1) | (M << 2)) & 7;  // M2M1M0 -> M0M2M1
                    v = mod_to_gray[M];
                }
                s.push_back(uint8_t((v + pn[size_t(64 + 48 * (20 * p + f) + j)]) & 7));
            }
    }
    return s;
}

// ---- BW3 (13.7) ----------------------------------------------------------------------------

// The interleaver the generator sends for n payload bytes, and where it comes from. The
// decoder tries this among its candidates (bw3_interleavers). Table 13.7.4-1 as printed
// where it makes a permutation (n = 64, 128: never measured); else the table's dimensions
// with the measured fetch rule (n = 512 measured, 256 inferred); n = 480 at 61x64 with the
// rule (measured). Every other n is not determinable here: false.
inline bool bw3_tx_interleaver(int n, Interleaver& il, std::string& source) {
    for (auto& t : BW3_TABLE)
        if (t[0] == n) {
            Interleaver tab{t[1], t[2], 7, 0, 0, 1, 1, -7, 0, -7};
            if (!fetch_order(tab).empty()) { il = tab; source = "Table 13.7.4-1 (not measured)"; }
            else {
                il = bw3_rule_interleaver(t[1], t[2]);
                source = n == 512 ? "Table 13.7.4-1 size, measured fetch rule (measured at n = 512)"
                                  : "Table 13.7.4-1 size, measured fetch rule (inferred at this n)";
            }
            return true;
        }
    if (n == 480) { il = bw3_rule_interleaver(61, 64); source = "61x64, measured fetch rule (measured at n = 480)"; return true; }
    return false;
}

// One LDL_DATA PDU: info is the 8n + 25 bits (Payload, Sequence Number 17, Control 8: Table
// 7.2.4.1-1). CRC-32 and 7 flush bits; coded block `block` of the K=7 code (EBlk(FTcount
// mod 2), 13.7.3); interleaved; each 4 fetched bits one Walsh-16 word (16 chips) added to
// the variant's period-32 PN (13.7.5, 13.7.6); after the 640-symbol preamble. Empty on a bad
// argument.
inline Syms bw3_burst(const Bits& info, int n, int block, const Interleaver& il, const Bw3Variant& v) {
    if (int(info.size()) != 8 * n + 25 || block < 0 || block > 1 || il.R * il.C != 8 * n + 64) return {};
    Bits e = info;
    append_crc(e, CRC32_POLY, 32);
    e.insert(e.end(), 7, 0);
    Bits f = interleave(conv_encode(e, {CODE_K7[size_t(block)]}, 7, false), il);
    if (f.empty()) return {};
    Syms s(BW3_PRE, BW3_PRE + 640);
    for (size_t blk = 0; blk * 4 < f.size(); ++blk) {
        int word = walsh_word(&f[blk * 4]);
        for (int j = 0; j < 16; ++j) {
            size_t k = blk * 16 + size_t(j);
            s.push_back(uint8_t((v.pn[k % 32] + walsh_chip(word, v.reversed ? BW3_REV4[j] : j)) & 7));
        }
    }
    return s;
}

// ---- audio ---------------------------------------------------------------------------------
//
// 13.10 gives the tribit-to-phase map (phasor()) and an 1800 Hz carrier at 2400 symbols/s;
// it names "equivalent low pass filters" without giving them. The generator uses a raised
// cosine pulse, roll-off 0.25 (300 to 3300 Hz), truncated at +-8 symbols under a cos^2
// window, evaluated at each output sample (no resampling). That filter is our choice
// (inferred to be acceptable: the standard does not specify one).
inline std::vector<double> modulate(const Syms& s, int fs, double carrier = CARRIER, double rolloff = 0.25, int span = 8) {
    auto pulse = [&](double t) {  // t in symbols
        if (std::fabs(t) >= span) return 0.0;
        double win = std::cos(M_PI * t / (2.0 * span));
        win *= win;
        double sinc = std::fabs(t) < 1e-9 ? 1.0 : std::sin(M_PI * t) / (M_PI * t);
        double x = 2 * rolloff * t, den = 1 - x * x;
        double c = std::fabs(den) < 1e-9 ? M_PI / 4 : std::cos(M_PI * rolloff * t) / den;
        if (std::fabs(den) < 1e-9) sinc = std::sin(M_PI / (2 * rolloff)) / (M_PI / (2 * rolloff));
        return sinc * c * win;
    };
    const double T = 1.0 / BAUD;
    const long n0 = long(std::ceil(span * T * fs));  // ringing before symbol 0
    const long n = long(std::ceil((double(s.size()) - 1 + span) * T * fs)) + n0 + 1;
    std::vector<double> y(size_t(n), 0.0);
    for (long i = 0; i < n; ++i) {
        double tau = double(i - n0) / fs;  // seconds from symbol 0
        double ts = tau / T;
        long k0 = std::max(0L, long(std::ceil(ts - span))), k1 = std::min(long(s.size()) - 1, long(std::floor(ts + span)));
        double re = 0, im = 0;
        for (long k = k0; k <= k1; ++k) {
            double p = pulse(ts - double(k));
            cf a = phasor(s[size_t(k)]);
            re += p * a.real();
            im += p * a.imag();
        }
        double ph = 2 * M_PI * carrier * tau;
        y[size_t(i)] = re * std::cos(ph) - im * std::sin(ph);
    }
    return y;
}

// Samples of ringing modulate() puts before symbol 0.
inline long modulate_lead(int fs, int span = 8) { return long(std::ceil(span * fs / BAUD)); }

}  // namespace ale3g
