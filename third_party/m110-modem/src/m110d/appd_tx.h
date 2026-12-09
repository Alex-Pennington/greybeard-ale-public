// MIL-STD-188-110D Appendix D, 3 kHz single serial tone: transmitter.
//
// The mirror of appd_rx.h and appd_walsh.h, built on the same tables (appd_tables.h,
// appd_constellations.h). Sections implemented:
//
//   D.5.2.1.2    TLC section: N blocks of 32 8PSK symbols, each the complex conjugate of the
//                Table D-XVIII sequence (see tx_tlc_chip for the reading)
//   D.5.2.1.3    super-frame repeated M times: fixed subsection (nine di-bits, or the single
//                di-bit 3 with M = 1), down-count c3..c0 from M-1 with parity (D.5.2.1.3.1),
//                Waveform ID w4..w0 with checksum (D.5.2.1.3.2)
//   D.5.2.1.1    4-ary Walsh modulation of the preamble, Table D-XIV, scrambled mod 8 by Tables
//                D-XVIII, D-XIX and D-XX (PN restart per Walsh symbol, or continuous across the
//                subsection: the STD-AMB-001 reading)
//   D.5.2, D.5.2.2  WID 1-13: a mini-probe ends the preamble, then frames of U data symbols and
//                a K-symbol mini-probe; the cyclically shifted probe follows the second to last
//                data frame of every long-interleaver period
//   D.5.1.2, D.5.1.3  transcoding (Tables D-III to D-X) and data scrambling (x^9+x^4+1, reset to
//                1 at each data frame; mod 8 add for PSK, XOR for QAM)
//   D.5.1.2.3.1, D.5.1.4  WID 0: di-bit Walsh symbols (alternate set for the last di-bit of each
//                interleaver block), trinomial (159, 31) scrambling, reset at each block
//   D.5.3.2      full-tail-biting K=7 rate-1/2 code, repetition and puncturing (Table D-L)
//   D.5.3.3      block interleaver: punctured bit n is loaded at (n * increment) mod size
//                (Table D-LI), fetched in order
//   D.5.4.3      EOM 4B65A5B2 after the last data bit (configurable), zero fill to the block
//   D.5.4.4      the transmission ends with the final data frame and its mini-probe
//   D.5.1.5      SRRC modulation filter, 35% roll-off, on the 1800 Hz sub-carrier
//
// Not implemented: K=9 coding (the receiver does not decode it either), the optional EOT
// marker of D.5.4.4, and the wider bandwidths (3 kHz only, like the receiver).
#ifndef M110D_APPD_TX_H
#define M110D_APPD_TX_H

// appd_rx.h brings the tables, the QAM points (appd_qam.h), the Walsh scrambler
// (appd_walsh.h), srrc_taps(), walsh_section() and ConvCode, so both ends share one copy.
#include "m110d/appd_rx.h"

#include <algorithm>
#include <cmath>
#include <cstring>
#include <string>
#include <vector>

namespace m110d {

struct TxConfig {
    int wid = 3;             // Waveform ID, 0..13 (Table D-XV)
    int interleaver = 1;     // 0 ultra-short, 1 short, 2 medium, 3 long (Table D-XVI)
    int superframes = 3;     // M, 1..32 (D.5.2.1.3.1: 5-bit down-count from M-1)
    int tlc_blocks = 4;      // N, 0..255 (D.5.2.1.2)
    bool single_fixed = false;  // D.5.2.1.3: single-symbol fixed subsection (forces M = 1)
    bool pn_restart = true;  // preamble PN restarts per Walsh symbol; false: continuous (STD-AMB-001)
    bool eom = true;         // D.5.4.3: append the EOM
};

// Table D-XVI interleaver names as the command lines take them.
inline int interleaver_from_name(const std::string& s) {
    if (s == "us" || s == "ultra-short" || s == "ushort") return 0;
    if (s == "s" || s == "short") return 1;
    if (s == "m" || s == "medium") return 2;
    if (s == "l" || s == "long") return 3;
    return -1;
}

// Table D-XLIX, 3 kHz: user data rate of each Waveform ID in bit/s.
inline int wid_data_rate(int wid) {
    static const int r[14] = {75, 150, 300, 600, 1200, 1600, 3200, 4800, 6400, 8000, 9600, 12000, 16000, 2400};
    return (wid >= 0 && wid <= 13) ? r[wid] : 0;
}

inline bool tx_check(const TxConfig& c, std::string& err) {
    if (!waveform_params(c.wid)) { err = "WID must be 0..13"; return false; }
    if (!interleaver_params(c.wid, c.interleaver)) {
        err = "interleaver not defined for this WID at 3 kHz (WID 0 has no ultra-short)";
        return false;
    }
    if (c.superframes < 1 || c.superframes > 32) { err = "super-frames must be 1..32"; return false; }
    if (c.single_fixed && c.superframes != 1) { err = "the single-symbol fixed subsection is sent with M = 1"; return false; }
    if (c.tlc_blocks < 0 || c.tlc_blocks > 255) { err = "TLC blocks must be 0..255"; return false; }
    return true;
}

// D.5.2.1.3.1: the down-count byte b7..b0 for count (b4..b0) with its parity bits.
inline int count_byte(int count) {
    auto bit = [&](int i) { return (count >> i) & 1; };
    int b7 = bit(1) ^ bit(2) ^ bit(3), b6 = bit(2) ^ bit(3) ^ bit(4), b5 = bit(0) ^ bit(1) ^ bit(2);
    return (b7 << 7) | (b6 << 6) | (b5 << 5) | (count & 31);
}

// D.5.2.1.3.2 with Tables D-XV to D-XVII: the 10-bit WID field d9..d0 (K=7: d3 = 0).
inline int wid_field(int wid, int il) {
    int d = ((wid & 15) << 6) | ((il & 3) << 4);
    auto bit = [&](int i) { return (d >> i) & 1; };
    d |= (bit(9) ^ bit(8) ^ bit(7)) << 2;
    d |= (bit(7) ^ bit(6) ^ bit(5)) << 1;
    d |= (bit(5) ^ bit(4) ^ bit(3));
    return d;
}

// D.5.2.1.2: TLC chip j (0..31) of block b. "The complex conjugate of the symbols of the
// sequence specified for the Fixed section in Table D-XVIII": 8PSK symbol k conjugated is
// symbol (8 - k) mod 8. The section does not say which 32 of the 256 entries a block takes;
// this reads it as the first 32, the same in every block (each block is one preamble channel
// symbol long, Table D-XIII). docs/110d-appd-tx.md records the check against the interop set.
inline int tx_tlc_chip(int /*block*/, int j) { return (8 - kFixedPN[j % kWalshLen]) % 8; }

inline void tx_walsh_section(std::vector<cplx>& out, const int* pn, const int* dibits, int n, bool restart) {
    std::vector<int> c = walsh_section(pn, dibits, n, restart);
    for (int v : c) out.push_back(psk8(v));
}

// The synchronisation preamble (D.5.2.1): TLC, then M super-frames.
inline std::vector<cplx> tx_preamble(const TxConfig& c) {
    std::vector<cplx> s;
    for (int b = 0; b < c.tlc_blocks; b++)
        for (int j = 0; j < kWalshLen; j++) s.push_back(psk8(tx_tlc_chip(b, j)));
    const int wf = wid_field(c.wid, c.interleaver);
    int wd[kWidSyms];
    for (int i = 0; i < kWidSyms; i++) wd[i] = (wf >> (2 * (kWidSyms - 1 - i))) & 3;  // w4 first
    for (int m = 0; m < c.superframes; m++) {
        if (c.single_fixed) tx_walsh_section(s, kFixedPN, kFixedSingle, 1, c.pn_restart);
        else tx_walsh_section(s, kFixedPN, kFixedNine, 9, c.pn_restart);
        const int cb = count_byte(c.superframes - 1 - m);
        int cd[kCountSyms];
        for (int i = 0; i < kCountSyms; i++) cd[i] = (cb >> (2 * (kCountSyms - 1 - i))) & 3;  // c3 first
        tx_walsh_section(s, kCountPN, cd, kCountSyms, c.pn_restart);
        tx_walsh_section(s, kWidPN, wd, kWidSyms, c.pn_restart);
    }
    return s;
}

// D.5.4.3: the message as input bits (MSB of each byte first), the EOM when selected, zero
// fill to a whole number of interleaver blocks. Returns the bits; nblocks gets the count.
inline std::vector<int> tx_input_bits(const std::vector<uint8_t>& msg, bool eom, int input_bits, int& nblocks) {
    std::vector<int> b;
    b.reserve(msg.size() * 8 + 32 + (size_t)input_bits);
    for (uint8_t v : msg)
        for (int k = 7; k >= 0; k--) b.push_back((v >> k) & 1);
    if (eom)
        for (int k = 31; k >= 0; k--) b.push_back((int)((kEOM >> k) & 1u));
    nblocks = std::max(1, (int)((b.size() + (size_t)input_bits - 1) / (size_t)input_bits));
    b.resize((size_t)nblocks * input_bits, 0);
    return b;
}

// D.5.3.2: one block of input bits -> coded, repeated, punctured and interleaved bits, in the
// order they are fetched from the interleaver (D.5.3.3). Empty on a length mismatch.
inline std::vector<int> tx_encode_block(const int* u, const WaveformParams& wp, const InterleaverParams& ip) {
    const int N = ip.input_bits;
    const ConvCode code = ConvCode::make(false);
    // Full tail-biting: pair j carries input bit (j + 6) mod N as its newest bit, the six before
    // it in the register (the convention viterbi_tb() decodes).
    std::vector<int> t1(N), t2(N);
    for (int j = 0; j < N; j++) {
        int state = 0;
        for (int d = 1; d <= 6; d++) state |= u[((j + 6 - d) % N + N) % N] << (d - 1);
        const int o = code.out(state, u[(j + 6) % N]);
        t1[j] = o & 1;
        t2[j] = (o >> 1) & 1;
    }
    // D.5.3.2.4: pairs numbered over the repeated stream, pattern column per pair (depuncture()).
    const int P = (int)std::strlen(wp.punct_t1);
    std::vector<int> coded;
    coded.reserve(ip.bits);
    for (int pair = 0; pair < N * wp.repeats; pair++) {
        const int k = pair / wp.repeats, col = pair % P;
        if (wp.punct_t1[col] == '1') coded.push_back(t1[k]);
        if (wp.punct_t2[col] == '1') coded.push_back(t2[k]);
    }
    if ((int)coded.size() != ip.bits) return {};
    std::vector<int> blk(ip.bits);
    for (int n = 0; n < ip.bits; n++) blk[(size_t)(((long)n * ip.increment) % ip.bits)] = coded[n];
    return blk;
}

// D.5.1.2, D.5.1.3: one data frame of U symbols from `bits` (bits_per_sym * U of them).
inline void tx_data_frame(const int* bits, const WaveformParams& wp, std::vector<cplx>& out) {
    const int nb = wp.bits_per_sym;
    DataScrambler scr;  // reset to 1 at the start of each data frame
    const unsigned mask = nb <= 3 ? 7u : (unsigned)((1 << nb) - 1);
    const int shifts = nb <= 3 ? 3 : nb;
    for (int i = 0; i < wp.U; i++) {
        int v = 0;
        for (int k = 0; k < nb; k++) v = (v << 1) | bits[i * nb + k];  // leftmost bit oldest
        const int s = (int)(scr.reg & mask);
        scr.shift(shifts);
        if (nb == 1) out.push_back(psk8(4 * v + s));  // Table D-III: 0 -> 0, 1 -> 4
        else out.push_back(data_point(nb, v, s));
    }
}

// The whole transmission as 2400 Bd channel symbols.
inline std::vector<cplx> tx_symbols(const TxConfig& c, const std::vector<uint8_t>& msg) {
    const WaveformParams& wp = *waveform_params(c.wid);
    const InterleaverParams& ip = *interleaver_params(c.wid, c.interleaver);
    std::vector<cplx> s = tx_preamble(c);
    int nblocks = 0;
    const std::vector<int> in = tx_input_bits(msg, c.eom, ip.input_bits, nblocks);
    if (wp.bits_per_sym == 0) {  // WID 0: Walsh data, no frames and no probes
        const auto& scr = walsh_scrambler();
        const int nsym = ip.bits / 2;
        for (int b = 0; b < nblocks; b++) {
            const std::vector<int> blk = tx_encode_block(&in[(size_t)b * ip.input_bits], wp, ip);
            if (blk.empty()) return {};
            for (int i = 0; i < nsym; i++) {
                const int d = (blk[2 * i] << 1) | blk[2 * i + 1];  // first fetched bit the MSB
                const bool alt = i == nsym - 1;
                const int off = (int)(((long)i * kWalshLen) % kWalshScrLen);
                for (int j = 0; j < kWalshLen; j++)
                    s.push_back(psk8(scr[(off + j) % kWalshScrLen] + walsh_chip(d, alt, j)));
            }
        }
        return s;
    }
    const int K = wp.K;
    const std::vector<cplx> probe = mini_probe(K, false), probe_b = mini_probe(K, true);
    const int long_frames = interleaver_params(c.wid, 3)->frames;
    s.insert(s.end(), probe.begin(), probe.end());  // D.5.2.2: a mini-probe ends the preamble
    const int fbits = wp.U * wp.bits_per_sym;
    long frame = 0;
    for (int b = 0; b < nblocks; b++) {
        const std::vector<int> blk = tx_encode_block(&in[(size_t)b * ip.input_bits], wp, ip);
        if (blk.empty() || (int)blk.size() != ip.frames * fbits) return {};
        for (int f = 0; f < ip.frames; f++, frame++) {
            tx_data_frame(&blk[(size_t)f * fbits], wp, s);
            const bool bnd = frame % long_frames == long_frames - 2;
            const std::vector<cplx>& p = bnd ? probe_b : probe;
            s.insert(s.end(), p.begin(), p.end());
        }
    }
    return s;
}

// D.5.1.5: SRRC pulses at 2400 Bd on the 1800 Hz sub-carrier, s(t) = Re{x(t) e^{jwt}} (the
// in-phase carrier cos, the quadrature -sin, as to_baseband() assumes). fs is a multiple of
// 2400 Hz. The output carries the filter's full tails; peak scaled to `peak`.
inline std::vector<double> tx_modulate(const std::vector<cplx>& sym, int fs, double peak) {
    const int sps = fs / (int)kSymbolRate;
    const std::vector<double> h = srrc_taps(sps, 8, kRolloff);
    const int L = (int)h.size();
    const size_t n = sym.size() * (size_t)sps + (size_t)L - 1;
    std::vector<cplx> bb(n, 0.0);
    for (size_t k = 0; k < sym.size(); k++)
        for (int t = 0; t < L; t++) bb[k * (size_t)sps + (size_t)t] += sym[k] * h[(size_t)t];
    std::vector<double> x(n);
    const double w = 2 * M_PI * kCarrierHz / fs;
    double mx = 0;
    for (size_t i = 0; i < n; i++) {
        x[i] = std::real(bb[i] * std::polar(1.0, w * (double)(i % (size_t)fs)));
        mx = std::max(mx, std::fabs(x[i]));
    }
    if (mx > 0)
        for (double& v : x) v *= peak / mx;
    return x;
}

// 48000 Hz -> 8000 Hz: windowed-sinc low-pass (cut-off 3600 Hz, Blackman, 241 taps), every
// sixth sample. The signal occupies 450-3150 Hz.
inline std::vector<double> tx_decimate6(const std::vector<double>& x) {
    const int L = 241, half = L / 2;
    std::vector<double> h(L);
    const double fc = 3600.0 / 48000.0;
    double sum = 0;
    for (int i = 0; i < L; i++) {
        const double t = i - half;
        const double sinc = t == 0 ? 2 * fc : std::sin(2 * M_PI * fc * t) / (M_PI * t);
        const double wdw = 0.42 - 0.5 * std::cos(2 * M_PI * i / (L - 1)) + 0.08 * std::cos(4 * M_PI * i / (L - 1));
        h[i] = sinc * wdw;
        sum += h[i];
    }
    for (double& v : h) v /= sum;
    std::vector<double> y;
    y.reserve(x.size() / 6 + 1);
    for (size_t i = 0; i < x.size(); i += 6) {
        double acc = 0;
        for (int k = 0; k < L; k++) {
            const long j = (long)i + half - k;
            if (j >= 0 && j < (long)x.size()) acc += h[k] * x[(size_t)j];
        }
        y.push_back(acc);
    }
    return y;
}

// The transmission as audio at fs (a multiple of 2400 Hz, or 8000 Hz), peak `peak` of full
// scale. Empty with err set when the configuration is refused.
inline std::vector<double> tx_audio(const TxConfig& c, const std::vector<uint8_t>& msg, int fs, double peak,
                                    std::string& err) {
    if (!tx_check(c, err)) return {};
    const std::vector<cplx> sym = tx_symbols(c, msg);
    if (sym.empty()) { err = "block length mismatch"; return {}; }
    if (fs == 8000) {
        std::vector<double> y = tx_decimate6(tx_modulate(sym, 48000, 1.0));
        double mx = 0;
        for (double v : y) mx = std::max(mx, std::fabs(v));
        if (mx > 0)
            for (double& v : y) v *= peak / mx;
        return y;
    }
    if (fs < 4800 || fs % (int)kSymbolRate != 0) { err = "sample rate must be 8000 or a multiple of 2400 Hz"; return {}; }
    return tx_modulate(sym, fs, peak);
}

}  // namespace m110d

#endif
