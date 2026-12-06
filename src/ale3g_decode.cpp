// SPDX-License-Identifier: GPL-3.0-or-later
//
// ale3g-decode: find the 3G ALE bursts in a WAV file (ale3g-detect's detector), then
// demodulate and decode each one and check it (STANAG 4538 Edition 1, Annex C [1]).
// Offline, like ale3g-detect; not wired into the live scanner (integration plan, stage 9,
// step 2). Method and measurements: src/ale3g_decode.h and docs/ale3g.md.
//
//   ale3g-decode [--accept X] [--anchor X] [--symbols] [--bw0-no-tlc] FILE.wav|-
//
// One JSON line per burst on stdout, in time order: the detector's fields, then
//   "check":   what the burst is checked by (e.g. "CRC-8"), or "none" where the standard
//              gives the type no check (BW4);
//   "verdict": "pass"     every check passed: the decode counts;
//              "partial"  BW2: some packets passed their CRC (they count), others did not;
//              "fail"     demodulated and decoded, but the check failed: nothing in it counts;
//              "no_check" decoded, but there is no check to pass (BW4): it does not count;
//              "not_decoded" the type or its parameters are not decodable here (reason);
//   "crc_pass", "crc_total": checks passed and made (BW2: one per packet);
//   "pdu":     the decoded fields, only where the check passed (or, for BW4, "inferred");
//   "bits":    the decoded payload bits (BW0, BW1, BW4, BW5), whatever the verdict;
//   "snr_db":  error-vector SNR on the known (and decided) symbols, a quality figure;
//   "data_share": BW0, BW1: the mean share of each data word's energy in its strongest Walsh
//              word (1 clean, about 0.08 on noise, 0 on silence). Below 0.14 the verdict is
//              "fail": the data carries no signal, and nothing decodes to the all-zero PDU;
//   "variant": which edition or variant the decode followed, where more than one exists;
//   "symbols": with --symbols, the hard 8-PSK decision (tribit, 0..7) on every symbol of the
//              burst from its first, as the decoder's final equaliser leaves it (BW0, BW1, BW2,
//              BW3, BW5). tests/ale3g_gen_score.py compares it with the generator's symbols.
// Exit 0 when the file was read, 2 otherwise.
//
// [1] NATO, "Technical Standards for an Automatic Radio Control System (ARCS) for HF
//     Communication Links," STANAG 4538, Ed. 1, Annex C.

#include "ale3g_decode.h"

#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <map>
#include <sstream>
#include <string>
#include <vector>

using namespace ale3g;

namespace {

// ---- WAV input (as ale3g-detect) --------------------------------------------------------

uint32_t le32(const unsigned char* p) { return p[0] | p[1] << 8 | p[2] << 16 | uint32_t(p[3]) << 24; }
uint16_t le16(const unsigned char* p) { return uint16_t(p[0] | p[1] << 8); }

bool read_wav(const char* path, std::vector<float>& x, int& fs) {
    FILE* f = std::strcmp(path, "-") == 0 ? stdin : std::fopen(path, "rb");
    if (!f) { std::fprintf(stderr, "ale3g-decode: cannot open the input file\n"); return false; }
    unsigned char h[12];
    if (std::fread(h, 1, 12, f) != 12 || std::memcmp(h, "RIFF", 4) || std::memcmp(h + 8, "WAVE", 4)) {
        std::fprintf(stderr, "ale3g-decode: not a RIFF/WAVE file\n");
        if (f != stdin) std::fclose(f);
        return false;
    }
    int fmt = 0, ch = 0, bits = 0;
    fs = 0;
    bool ok = false;
    unsigned char c[8];
    const uint32_t riff_size = le32(h + 4);
    uint64_t remaining = riff_size >= 4 ? riff_size - 4 : 0;
    while ((f != stdin || remaining >= sizeof c) && std::fread(c, 1, sizeof c, f) == sizeof c) {
        const uint32_t len = le32(c + 4);
        const uint64_t padded = uint64_t(len) + (len & 1);
        if (f == stdin) {
            if (padded + sizeof c > remaining) break;
            remaining -= padded + sizeof c;
        }
        if (!std::memcmp(c, "fmt ", 4)) {
            std::vector<unsigned char> b(len);
            if (std::fread(b.data(), 1, len, f) != len || len < 16) break;
            fmt = le16(&b[0]); ch = le16(&b[2]); fs = int(le32(&b[4])); bits = le16(&b[14]);
            if (fmt == 0xFFFE && len >= 26) fmt = le16(&b[24]);
            if (len & 1) std::fgetc(f);
        } else if (!std::memcmp(c, "data", 4)) {
            if (!fs || !ch || !(fmt == 1 || fmt == 3) || bits % 8 || bits < 8 || bits > 32) break;
            const int bps = bits / 8, frame = bps * ch;
            std::vector<unsigned char> d(len);
            size_t got = std::fread(d.data(), 1, len, f);
            if (f == stdin && got != len) break;
            size_t n = got / frame;
            x.resize(n);
            for (size_t i = 0; i < n; ++i) {
                const unsigned char* p = &d[i * frame];
                float v;
                if (fmt == 3 && bits == 32) { float t; std::memcpy(&t, p, 4); v = t * 32768.f; }
                else if (bits == 8) v = (float(p[0]) - 128.f) * 256.f;
                else if (bits == 16) v = float(int16_t(le16(p)));
                else if (bits == 24) v = float(int32_t(uint32_t(p[0]) << 8 | uint32_t(p[1]) << 16 | uint32_t(p[2]) << 24) >> 8) / 256.f;
                else v = float(int32_t(le32(p))) / 65536.f;
                x[i] = v;
            }
            ok = fmt == 1 || bits == 32;
            break;
        } else if (f != stdin) {
            if (std::fseek(f, long(padded), SEEK_CUR)) break;
        } else {
            unsigned char discard[4096];
            uint64_t left = padded;
            while (left) {
                const size_t count = std::min<uint64_t>(left, sizeof discard);
                const size_t got = std::fread(discard, 1, count, f);
                left -= got;
                if (got != count) break;
            }
            if (left) break;
        }
    }
    if (f != stdin) std::fclose(f);
    if (!ok) std::fprintf(stderr, "ale3g-decode: unsupported or damaged WAV file\n");
    return ok;
}

// ---- JSON helpers -----------------------------------------------------------------------

std::string q(const std::string& s) {
    std::string o = "\"";
    for (char c : s) {
        if (c == '"' || c == '\\') { o += '\\'; o += c; }
        else if (uint8_t(c) < 0x20) { char b[8]; std::snprintf(b, sizeof b, "\\u%04x", c); o += b; }
        else o += c;
    }
    return o + "\"";
}
std::string bitstr(const Bits& b, size_t n0 = 0, size_t n1 = size_t(-1)) {
    std::string s;
    for (size_t i = n0; i < b.size() && i < n1; ++i) s += char('0' + b[i]);
    return s;
}
uint32_t field(const Bits& b, int at, int n) { return bits_value(b.data() + at, n); }
std::string hexbytes(const Bits& b, int at, int nbytes) {
    static const char* H = "0123456789abcdef";
    std::string s;
    for (int i = 0; i < nbytes; ++i) {
        uint32_t v = field(b, at + 8 * i, 8);
        s += H[v >> 4]; s += H[v & 15];
    }
    return s;
}

// The 17-bit Sequence Number field of an HDL or LDL data packet (Tables 7.1.4.1-2, 7.2.4.1-2).
std::string seq_json(uint32_t seq) {
    int eom = (seq >> 16) & 1, som = (seq >> 15) & 1, cnt = int((seq >> 6) & 511) + 1, num = int(seq & 63);
    std::ostringstream o;
    if (eom && som) o << "\"packet\": \"only\", \"user_bytes\": " << cnt;
    else if (eom) o << "\"packet\": \"last\", \"user_bytes\": " << cnt << ", \"packet_number\": " << num;
    else if (som) o << "\"packet\": \"first\"";
    else o << "\"packet\": \"interior\", \"user_bytes\": " << cnt << ", \"packet_number\": " << num;
    return o.str();
}

struct Result {
    std::string check = "none", verdict = "not_decoded", reason, variant, pdu, bits, syms;
    int crc_pass = 0, crc_total = 0;
    double snr = 0;
    bool have_snr = false;
    std::string share;  // BW0, BW1: the data's mean Walsh share, the signal-evidence check
};

// Hard 8-PSK decisions of equalised symbols, one digit per symbol.
std::string hard(const std::vector<cf>& y) {
    std::string s(y.size(), '0');
    for (size_t k = 0; k < y.size(); ++k) s[k] = char('0' + (int(std::lround(std::arg(y[k]) / (M_PI / 4))) & 7));
    return s;
}

// ---- names (Table 4.6.1-2, 5.3-1, 5.4-2, 6.9.4-2) ------------------------------------

std::string traffic_type(int v) {
    static const char* N[] = {"NO TRAFFIC TO SEND", "ANLG VOICE", "DGTL VOICE", "ANDVT", "S-4285 2400 long",
                              "S-4285 2400 short", "S-4285 1200 long", "S-4285 1200 short", "S-4285 600 long",
                              "S-4285 600 short", "S-4285 300 long", "S-4285 300 short", "S-4285 150 long",
                              "S-4285 150 short", "S-4285 75 long", "S-4285 75 short", "S-4415", "S-4539 HDR",
                              "SER 110B", "HDL 24", "HDL 12", "HDL 6", "HDL 3"};
    if (v >= 0 && v <= 22) return N[v];
    if (v >= 23 && v <= 38) return "LDL " + std::to_string(32 * (v - 22));
    if (v == 63) return "TOD";
    if (v >= 51 && v <= 62) return "vendor";
    return "reserved";
}
std::string reason_name(int v) {
    static const char* N[] = {"ABORT", "RELINK", "SIGNOFF", "UNLINK", "UNL_ACK", "UNL_NAK", "SUSPEND",
                              "STATION NOT AVAILABLE", "END OF TRAFFIC"};
    return v >= 0 && v <= 8 ? N[v] : "reserved";
}

// ---- Walsh-64 bursts: BW0, BW1, BW5 -----------------------------------------------------

struct WalshType {
    const uint8_t* pre;
    int npre, ndata, K, nbits;
    const std::vector<uint32_t>* code;
    const Interleaver* il;
};

// Demodulates the data of a TLC + preamble + Walsh-64 burst and returns the 4 soft bits of
// each 64-symbol word in fetch order. Decided words are fed back as known symbols, 512 at a
// time, so the equaliser and the timing follow the burst to its end.
// The share of a 64-symbol word's energy in its strongest Walsh word, phase-blind: 1 for a
// clean word, about 0.05 for noise (the largest of 16 shares of 1/64), 0 where there is no
// energy (docs/ale3g.md, the signal-evidence check).
double walsh64_share(const std::vector<cf>& y, int at, const uint8_t* pn, int i0) {
    cf a[16] = {};
    double e = 0;
    for (int rep = 0; rep < 4; ++rep)
        for (int j = 0; j < 16; ++j) {
            int i = i0 + rep * 16 + j;
            a[j] += y[at + rep * 16 + j] * std::conj(phasor(pn[i % 256]));
            e += std::norm(y[at + rep * 16 + j]);
        }
    for (int h = 1; h < 16; h <<= 1)
        for (int i = 0; i < 16; i += 2 * h)
            for (int j = i; j < i + h; ++j) { cf u = a[j], v = a[j + h]; a[j] = u + v; a[j + h] = u - v; }
    double m = 0;
    for (int k = 0; k < 16; ++k) m = std::max(m, double(std::norm(a[k])));
    return e > 1e-20 ? m / (64 * e) : 0.0;
}

std::vector<float> walsh64_soft(const std::vector<cf>& r, const Burst& b, const WalshType& w, const uint8_t* pn, double* snr,
                                std::string* syms, double* share = nullptr) {
    const int guard = b.no_tlc ? 0 : 256;
    const int n0 = guard + w.npre, nsym = n0 + w.ndata, nblk = w.ndata / 64;
    std::vector<Known> base;
    for (int k = 32; k < guard; ++k) base.push_back({k, TLC[k]});
    for (int k = 0; k < w.npre; ++k) base.push_back({guard + k, w.pre[k]});
    CoherentOpts o;
    std::vector<cf> y = coherent(r, base, b.t0, b.sps, nsym, o, snr);
    std::vector<int> word(nblk, 0);
    auto decide = [&](int blk) {
        cf acc[16] = {};
        for (int rep = 0; rep < 4; ++rep)
            for (int j = 0; j < 16; ++j) {
                int i = blk * 64 + rep * 16 + j;
                acc[j] += y[n0 + i] * std::conj(phasor(pn[i % 256]));
            }
        auto m = walsh_metrics(acc);
        return int(std::max_element(m.begin(), m.end()) - m.begin());
    };
    for (int upto = 8; ; upto += 8) {
        int lim = std::min(upto, nblk);
        std::vector<Known> kn = base;
        for (int blk = 0; blk < lim; ++blk) {
            word[blk] = decide(blk);
            for (int i = 0; i < 64; ++i) {
                int k = blk * 64 + i;
                kn.push_back({n0 + k, uint8_t((pn[k % 256] + walsh_chip(word[blk], i % 16)) & 7)});
            }
        }
        y = coherent(r, kn, b.t0, b.sps, nsym, o, snr);
        if (lim == nblk) break;
    }
    std::vector<float> soft(size_t(nblk) * 4);
    for (int blk = 0; blk < nblk; ++blk) {
        cf acc[16] = {};
        for (int rep = 0; rep < 4; ++rep)
            for (int j = 0; j < 16; ++j) {
                int i = blk * 64 + rep * 16 + j;
                acc[j] += y[n0 + i] * std::conj(phasor(pn[i % 256]));
            }
        walsh_llr(walsh_metrics(acc), &soft[size_t(blk) * 4]);
    }
    if (share) {  // on the final equaliser's output, the one the soft bits come from
        *share = 0;
        for (int blk = 0; blk < nblk; ++blk) *share += walsh64_share(y, n0 + blk * 64, pn, blk * 64) / nblk;
    }
    *syms = hard(y);
    return soft;
}

// Fetch-ordered soft bits -> payload bits (tail-biting Viterbi). agree: coded bits that
// re-encode to the hard decisions, of total.
Bits walsh64_decode(const std::vector<float>& fetched, const WalshType& w, int* agree, int* total) {
    std::vector<int> ord = fetch_order(*w.il);
    std::vector<float> coded(fetched.size());
    for (size_t f = 0; f < fetched.size(); ++f) coded[size_t(ord[f])] = fetched[f];
    double mean = 0;
    for (float v : coded) mean += std::fabs(v);
    mean = mean / coded.size() + 1e-12;
    for (float& v : coded) v = float(v / mean);
    *total = int(coded.size());
    return viterbi(coded, w.nbits, *w.code, w.K, true, nullptr, agree);
}

// The signal-evidence check of BW0 and BW1 (docs/ale3g.md). Every CRC starts at zero (13.3),
// and soft values that carry nothing decode to the all-zero payload, which for these two is
// a PDU: the RLSU_Handshake on Link ID 0 (6.3.2) and the all-NAK HDL_ACK (7.1.5.2). So a
// decode counts only when its data words carry signal: their mean Walsh share (walsh64_share)
// is at least WALSH64_DATA_MIN. Measured on the generator: a real BW0 or BW1 that decodes
// right gives 0.18 or more (white noise to -7 dB, CCIR good, moderate and poor); noise,
// silence or a recording cut short gives at most 0.10.
constexpr double WALSH64_DATA_MIN = 0.14;

bool no_evidence(double share, Result& res) {
    char t[40];
    std::snprintf(t, sizeof t, "%.3f", share);
    res.share = t;
    if (share >= WALSH64_DATA_MIN) return false;
    res.verdict = "fail";
    res.pdu.clear();
    res.crc_pass = 0;
    res.reason = std::string("no signal in the data: its mean Walsh share is ") + t + ", below " +
                 std::to_string(WALSH64_DATA_MIN).substr(0, 4) +
                 ". Soft values that carry nothing decode to the all-zero payload, which passes the CRC (13.3)";
    return true;
}

void decode_bw5(const std::vector<cf>& r, const Burst& b, Result& res) {
    static const WalshType W{BW1_PRE, 576, 1600, 7, 50, &CODE_K7, &IL_BW5};
    std::vector<float> s = walsh64_soft(r, b, W, BW1_PN, &res.snr, &res.syms);
    res.have_snr = true;
    int agree, total;
    Bits p = walsh64_decode(s, W, &agree, &total);
    res.bits = bitstr(p);
    res.check = "CRC-8";
    res.crc_total = 1;
    res.variant = "Ed.1";
    if (!crc_ok(p, 42, CRC8_POLY, 8)) {
        res.verdict = "fail";
        res.reason = "CRC-8 fails. The first two bits go unscrambled under linking protection (9.4.1); "
                     "the other 48 may be scrambled, and without the key that is not determinable";
        return;
    }
    // The CRC register starts at zero (13.3), so the all-zero PDU passes its CRC-8, and the
    // decoder gives it on soft values that carry nothing (every Viterbi tie goes to 0). No
    // FLSU or FTM PDU is all zero: the Protocol field is 001 or 100, both "(fixed)" (5.3,
    // Table 5.3-1). Under linking protection the last 48 bits are scrambled (9.4.1), and an
    // all-zero scrambled PDU is one in 2^48. So it never counts.
    if (std::none_of(p.begin(), p.end(), [](uint8_t v) { return v != 0; })) {
        res.verdict = "fail";
        res.reason = "all-zero PDU: it passes the CRC-8 because the register starts at zero (13.3), and no "
                     "FLSU or FTM PDU has Protocol 000 (5.3)";
        return;
    }
    res.verdict = "pass";
    res.crc_pass = 1;
    int proto = int(field(p, 0, 3)), type = int(field(p, 27, 3)), a1 = int(field(p, 30, 6)), a2 = int(field(p, 36, 6));
    static const char* TY[] = {"REQUEST_2Way", "CONFIRM", "TERM", "FLSU_Async_REQUEST", "REQUEST_1Way", "TOD_Response",
                               "reserved", "reserved"};
    std::ostringstream o;
    o << "{\"protocol\": " << q(proto == 1 ? "FLSU" : proto == 4 ? "FTM" : "unknown") << ", \"priority\": " << field(p, 3, 2)
      << ", \"dest\": " << field(p, 5, 10) << ", \"src\": " << field(p, 15, 10) << ", \"addr_type\": "
      << q(field(p, 25, 1) ? "point-to-multipoint" : "point-to-point") << ", \"xn\": " << field(p, 26, 1)
      << ", \"type\": " << q(TY[type]);
    if (type == 5) o << ", \"tod_minutes\": " << a1 << ", \"tod_seconds\": " << a2;
    else if (type == 2) o << ", \"arg1\": " << a1 << ", \"reason\": " << q(reason_name(a2));
    else if (proto == 1) o << ", \"channel\": " << a1 << (a1 == 63 ? ", \"channel_note\": \"calling channel\"" : "")
                           << ", \"traffic\": " << q(traffic_type(a2));
    else o << ", \"duration\": " << a1 << ", \"traffic\": " << q(traffic_type(a2));
    o << "}";
    res.pdu = o.str();
}

void decode_bw1(const std::vector<cf>& r, const Burst& b, Result& res) {
    static const WalshType W{BW1_PRE, 576, 2304, 9, 48, &CODE_K9, &IL_BW1};
    double share = 0;
    std::vector<float> s = walsh64_soft(r, b, W, BW1_PN, &res.snr, &res.syms, &share);
    res.have_snr = true;
    int agree, total;
    Bits p = walsh64_decode(s, W, &agree, &total);
    res.bits = bitstr(p);
    res.crc_total = 1;
    res.variant = "Ed.1";
    int proto = int(field(p, 0, 3));
    std::ostringstream o;
    if (proto == 0 && p[3] == 0) {  // HDL_ACK (7.1.4.2)
        res.check = "CRC-16";
        // "computed across the values of the Type and Ack Bit-Mask fields": read both ways.
        Bits tm(p.begin() + 3, p.begin() + 4);
        tm.insert(tm.end(), p.begin() + 8, p.begin() + 32);
        bool all = crc_ok(p, 32, CRC16_POLY, 16);
        bool tmo = crc(tm.data(), int(tm.size()), CRC16_POLY, 16) == field(p, 32, 16);
        if (all || tmo) {
            o << "{\"pdu\": \"HDL_ACK\", \"ack_mask\": " << q(bitstr(p, 8, 32)) << ", \"crc_over\": "
              << q(all ? "first 32 bits" : "Type and Ack Bit-Mask") << "}";
        }
    } else if (proto == 0 && p[3] == 1) {  // HDL_EOT (7.1.4.3): the check is the pattern
        res.check = "HDL_EOT pattern";
        uint64_t v = 0;
        for (int i = 4; i < 48; ++i) v = (v << 1) | p[size_t(i)];
        if (v == 0xA5A5A5A5A5AULL) o << "{\"pdu\": \"HDL_EOT\", \"case\": \"EOM\"}";
        if (v == 0x5A5A5A5A5A5ULL) o << "{\"pdu\": \"HDL_EOT\", \"case\": \"ABORT\"}";
    } else if (proto == 1) {  // TM (6.9.4)
        res.check = "CRC-12";
        if (crc_ok(p, 36, CRC12_POLY, 12)) {
            static const char* TY[] = {"TM_REQUEST", "TM_CONFIRM", "TM_TERM", "reserved", "reserved", "reserved", "reserved", "reserved"};
            int type = int(field(p, 27, 3)), arg = int(field(p, 30, 6));
            o << "{\"pdu\": \"TM\", \"priority\": " << field(p, 3, 2) << ", \"dest\": " << field(p, 5, 10)
              << ", \"dest_type\": " << q(field(p, 15, 1) ? "PTM" : "PTP") << ", \"src\": " << field(p, 16, 10)
              << ", \"external_net\": " << field(p, 26, 1) << ", \"type\": " << q(TY[type]) << ", "
              << (type == 2 ? "\"reason\": " + q(reason_name(arg)) : "\"traffic\": " + q(traffic_type(arg))) << "}";
        }
    } else {
        res.check = "CRC (by protocol)";
    }
    res.pdu = o.str();
    if (!res.pdu.empty()) { res.verdict = "pass"; res.crc_pass = 1; }
    else {
        res.verdict = "fail";
        res.check = "by protocol field: CRC-16, EOT pattern or CRC-12 (7.1.4, 6.9.4)";
        res.reason = "no BW1 PDU of 7.1.4 or 6.9.4 checks. BW1 PDUs are scrambled whole under linking "
                     "protection (9.4.3); without the key that is not determinable";
    }
    no_evidence(share, res);
}

void decode_bw0(const std::vector<cf>& r, const Burst& b, Result& res) {
    static const WalshType W{BW0_PRE, 384, 832, 7, 26, &CODE_K7, &IL_BW0};
    double share = 0;
    std::vector<float> s = walsh64_soft(r, b, W, BW1_PN, &res.snr, &res.syms, &share);  // BW0 PN = BW1 PN (13.4.6-1)
    res.have_snr = true;
    int agree, total;
    Bits p = walsh64_decode(s, W, &agree, &total);
    res.bits = bitstr(p);
    res.variant = "Ed.1 (never measured: no BW0 recording)";
    res.crc_total = 1;
    std::ostringstream o;
    int h2 = int(field(p, 0, 2));
    if (h2 == 0) {
        res.check = "CRC-8";
        if (crc_ok(p, 18, CRC8_POLY, 8))
            o << "{\"pdu\": \"RLSU_Handshake\", \"link_id\": " << field(p, 2, 6) << ", \"command\": " << field(p, 8, 3)
              << ", \"argument\": " << field(p, 11, 7) << "}";
    } else if (h2 == 1 && field(p, 2, 3) == 6) {
        res.check = "CRC-8";
        if (crc_ok(p, 18, CRC8_POLY, 8))
            o << "{\"pdu\": \"RLSU_Broadcast\", \"countdown\": " << field(p, 5, 3) << ", \"call_type\": " << field(p, 8, 3)
              << ", \"channel\": " << field(p, 11, 7) << "}";
    } else if (h2 == 1 && field(p, 2, 3) == 7) {
        res.check = "CRC-8";
        if (crc_ok(p, 18, CRC8_POLY, 8))
            o << "{\"pdu\": \"RLSU_Scanning_Call\", \"called_member\": " << field(p, 8, 6) << ", \"called_group\": "
              << field(p, 14, 4) << ", \"called_address\": " << field(p, 7, 11) << "}";
    } else if (h2 == 2 && field(p, 2, 6) < 60) {
        // MIL-STD-188-141B Notice 1, Figure C-17 and §C.5.2.2.6.
        res.check = "CRC-4";
        if (crc_ok(p, 22, CRC4_POLY, 4))
            o << "{\"pdu\": \"RLSU_Call\", \"called_member\": " << field(p, 2, 6) << ", \"call_type\": "
              << field(p, 8, 3) << ", \"caller_member\": " << field(p, 11, 6) << ", \"caller_group\": "
              << field(p, 17, 5) << "}";
    } else if (h2 == 2 && field(p, 2, 6) == 63) {
        res.check = "CRC-4";
        if (crc_ok(p, 22, CRC4_POLY, 4))
            o << "{\"pdu\": \"RLSU_Notification\", \"caller_status\": " << field(p, 8, 3) << ", \"caller_member\": "
              << field(p, 11, 6) << ", \"caller_group\": " << field(p, 17, 4) << ", \"xn\": " << field(p, 21, 1) << "}";
    } else {
        res.check = "not determinable";
        res.verdict = "fail";
        res.reason = "unsupported BW0 PDU encoding";
        no_evidence(share, res);
        return;
    }
    res.pdu = o.str();
    if (!res.pdu.empty()) { res.verdict = "pass"; res.crc_pass = 1; }
    else { res.verdict = "fail"; res.reason = "CRC fails; BW0 PDUs are scrambled under linking protection (9.4.2)"; }
    no_evidence(share, res);
}

// The CRC-32 of a BW2 or BW3 packet: n data bits, then the CRC. The register starts at zero
// (13.3), so the all-zero packet carries an all-zero CRC and passes whatever was received. A
// decoder that tries many sizes, interleavers, blocks and combinations reaches it on noise
// (measured: one all-zero BW3 "pass" in the retransmission sweep at -3 dB), so it never counts.
// The cost: a real packet of all zeros (one zero byte, Sequence Number 0, Control 0) is refused.
bool crc32_pass(const Bits& u, int n) {
    if (!crc_ok(u, n, CRC32_POLY, 32)) return false;
    return std::any_of(u.begin(), u.begin() + n, [](uint8_t v) { return v != 0; });
}

// One coded block alone is a rate-1 code, so whether it was EBlk b or another block is not
// in the signal: when another block's polynomial divides the packet, the same channel bits are
// that block's codeword for a second packet, whose CRC-32 also checks (about 1 packet in 64
// for BW3's K=7 code, 1 in 128 per block for BW2's K=8). Under noise the wrong block's decode
// then removes the channel errors that fail the right one (measured: 24 of 1500 random packets
// at n = 512 passed with the wrong block, all with the wrong content). So a packet decoded from
// one block is ambiguous, and does not count, when its re-encoded block reads as a CRC-valid
// packet under any other block in `code`. Combining transmissions settles it.
bool rate1_ambiguous(const Bits& u, int L, int ndata, const std::vector<uint32_t>& code, int K, int blk) {
    std::vector<float> h(static_cast<size_t>(L));
    uint32_t sr = 0;
    const uint32_t m = (1u << K) - 1;
    for (int i = 0; i < L; ++i) {
        sr = ((sr << 1) | u[size_t(i)]) & m;
        h[size_t(i)] = parity(sr & code[size_t(blk)]) ? -1.f : 1.f;
    }
    for (int b = 0; b < int(code.size()); ++b) {
        if (b == blk) continue;
        Bits w = viterbi(h, L, {code[size_t(b)]}, K, false);
        if (crc32_pass(w, ndata) && w != u) return true;
    }
    return false;
}

// ---- BW2 --------------------------------------------------------------------------------
//
// Combining (13.6.5, 7.1.5.2). Each Forward Transmission sends one of the four Encoded Blocks
// of the rate 1/4 code, EBlk(FTcount mod 4), "providing the decoder at the remote station with
// additional information" on each retransmission (13.6.5). A retransmitted packet "is always
// placed in the same packet position" it held before, and packet positions the datagram does
// not fill carry repetitions of its packets (7.1.5.2, S:HDL_DATA). So a packet that fails its
// CRC-32 alone is decoded again with:
//   1. the other positions of the same transmission that carry the same coded bits (their
//      hard decisions agree far above chance), the soft values summed;
//   2. the same position in the earlier transmissions of the datagram, each block's soft values
//      in its own place of the rate 1/4 code (one block: rate 1; two: rate 1/2; a repeated
//      block is summed);
//   3. both.
// Soft values are scaled by the packet's noise variance measured on its known symbols, so a
// weak transmission weighs less. A packet counts only on its CRC-32, as before.

// One transmission's soft values for one packet position: the block they belong to.
constexpr double BW2_SAME = 0.65;  // fraction of hard decisions two positions share to be combined
constexpr int BW3_WIN = 120, BW3_STEP = 48;  // BW3 equaliser: trained per 48 symbols on the knowns within +-120
constexpr int BW3_DD = 256;                  // BW3 decision-directed tracking: symbols added per pass
constexpr double BW3_WALSH_MIN = 0.35;      // BW3 Walsh-16 share under the right PN (noise: about 0.21)
constexpr double BW3_DATA_MIN = 0.27;       // BW3: mean share over 2048 symbols that says the data goes on

struct Bw2Ev {
    int block;
    std::vector<float> llr;  // 1920, > 0 favours a 0
};

// The datagram being received: the transmissions of one HDL data transfer, in order. A burst
// continues it when it has the same NumPKTs and a higher FTcount, at most 3 on (FTcount is
// reset only for the first Forward Transmission of a datagram, 13.6).
struct Bw2State {
    int npk = 0, ft = -1;
    double end_s = -1e9;
    std::vector<std::vector<Bw2Ev>> hist;  // per position: the earlier transmissions since it last passed
};

// The packet from a set of soft values (13.6.5: EBlk k is the output of polynomial k).
Bits bw2_combined(const std::vector<Bw2Ev>& ev) {
    std::array<std::vector<float>, 4> sum;
    for (const Bw2Ev& e : ev) {
        auto& s = sum[size_t(e.block)];
        if (s.empty()) s.assign(1920, 0.f);
        for (size_t i = 0; i < 1920; ++i) s[i] += e.llr[i];
    }
    std::vector<uint32_t> polys;
    std::vector<int> blocks;
    for (int k = 0; k < 4; ++k)
        if (!sum[size_t(k)].empty()) { polys.push_back(CODE_K8[size_t(k)]); blocks.push_back(k); }
    const size_t n = polys.size();
    std::vector<float> L(1920 * n);
    for (size_t t = 0; t < 1920; ++t)
        for (size_t i = 0; i < n; ++i) L[t * n + i] = sum[size_t(blocks[i])][t];
    return viterbi(L, 1920, polys, 8, false);
}

void decode_bw2(const std::vector<cf>& r, const Burst& b, Result& res, Bw2State& st) {
    const int ft = b.ftcount;
    // NumPKTs is 3, 6, 12 or 24 (13.6): the one nearest the frames the detector followed
    const double frames = ((b.end_s - b.start_s) * BAUD - 304) / 48;
    int npk = 0;
    for (int c : {3, 6, 12, 24})
        if (!npk || std::fabs(frames - 20 * c) < std::fabs(frames - 20 * npk)) npk = c;
    if (std::fabs(frames - 20 * npk) > 10) npk = 0;
    res.check = "CRC-32 per packet";
    if (ft < 0 || npk < 1) { res.reason = "no packet frames measured"; return; }
    std::vector<uint8_t> pn = bw2_pn(ft, 64 + 960 * npk);
    std::vector<Known> kn;
    for (int k = 32; k < 240; ++k) kn.push_back({k, TLC[k]});
    for (int k = 0; k < 64; ++k) kn.push_back({240 + k, pn[k]});
    for (int f = 0; f < 20 * npk; ++f)
        for (int j = 32; j < 48; ++j) kn.push_back({304 + 48 * f + j, pn[64 + 48 * f + j]});
    CoherentOpts o;
    o.win = 240;
    o.step = 48;
    const int nsym = 304 + 960 * npk;
    std::vector<cf> y = coherent(r, kn, b.t0, b.sps, nsym, o, &res.snr);
    res.have_snr = true;
    {   // one decision-directed pass: the 8-PSK decisions on the unknown symbols join the training
        std::vector<Known> all;
        size_t i = 0;
        for (int k = 32; k < nsym; ++k) {
            while (i < kn.size() && kn[i].k < k) ++i;
            if (i < kn.size() && kn[i].k == k) all.push_back(kn[i]);
            else if (k >= 304) all.push_back({k, uint8_t(std::lround(std::arg(y[k]) / (M_PI / 4)) & 7)});
        }
        double s2;
        y = coherent(r, all, b.t0, b.sps, nsym, o, &s2);
    }
    res.syms = hard(y);
    // de-spread unknown symbols; distances to the 8 points
    std::vector<std::array<float, 8>> met(size_t(npk) * 640);
    for (int f = 0; f < 20 * npk; ++f)
        for (int j = 0; j < 32; ++j) {
            cf u = y[304 + 48 * f + j] * std::conj(phasor(pn[64 + 48 * f + j]));
            auto& m = met[size_t(f) * 32 + j];
            for (int g = 0; g < 8; ++g) m[g] = -std::norm(u - phasor(g));
        }
    // noise variance per packet, on the 320 known symbols of its 20 frames
    std::vector<double> nvar(static_cast<size_t>(npk));
    for (int p = 0; p < npk; ++p) {
        double e = 0;
        for (int f = 20 * p; f < 20 * (p + 1); ++f)
            for (int j = 32; j < 48; ++j) e += std::norm(y[304 + 48 * f + j] - phasor(pn[64 + 48 * f + j]));
        nvar[size_t(p)] = std::max(e / 320, 1e-4);
    }
    // max-log soft values of the 1920 coded bits of packet pk, undoing rotation rot (13.6.6),
    // scaled by 1 / noise variance (a uniform scale does not change a decode alone)
    auto soft = [&](int pk, int rot) {
        std::vector<float> L(1920);
        const float sc = float(1.0 / nvar[size_t(pk)]);
        for (int i = 0; i < 640; ++i) {
            const auto& m = met[size_t(pk) * 640 + i];
            for (int bi = 0; bi < 3; ++bi) {
                int bit = 2 - bi;  // first bit of the three is the most significant
                float a0 = -1e30f, a1 = -1e30f;
                for (int g = 0; g < 8; ++g) {
                    int M = BW2_GRAY_TO_MOD[g];  // gray-coded value -> modulation symbol (13.6.6-1)
                    for (int k = 0; k < rot; ++k) M = ((M << 1) | (M >> 2)) & 7;  // undo rotation toward the LSB
                    if ((M >> bit) & 1) a1 = std::max(a1, m[g]);
                    else a0 = std::max(a0, m[g]);
                }
                L[size_t(i) * 3 + bi] = (a0 - a1) * sc;
            }
        }
        return L;
    };
    // The coded block and rotation are FTcount mod 4 and mod 3 (13.6.5, 13.6.6). The T9
    // recordings do not all follow that (docs/ale3g.md), so the others are tried after it:
    // a packet counts only on its CRC-32.
    std::vector<std::pair<int, int>> combos = {{ft % 4, ft % 3}};
    for (int blk = 0; blk < 4; ++blk)
        for (int rot = 0; rot < 3; ++rot)
            if (!(blk == ft % 4 && rot == ft % 3)) combos.push_back({blk, rot});
    std::ostringstream pk;
    pk << "{\"ftcount_pn\": " << ft << ", \"num_packets\": " << npk << ", \"packets\": [";
    std::vector<Bits> got(static_cast<size_t>(npk));
    std::vector<std::pair<int, int>> how(size_t(npk), {-1, -1});
    for (int p = 0; p < npk; ++p)
        for (auto [blk, rot] : combos) {
            Bits bits = viterbi(soft(p, rot), 1920, {CODE_K8[size_t(blk)]}, 8, false);
            if (!crc32_pass(bits, 1881)) continue;
            // a block other than the one FTcount names counts only when no other block reads it
            if (!(blk == ft % 4 && rot == ft % 3) && rate1_ambiguous(bits, 1920, 1881, CODE_K8, 8, blk)) continue;
            got[size_t(p)] = bits; how[size_t(p)] = {blk, rot}; break;
        }
    // Combining. The block and rotation of this transmission: the ones its passing packets
    // used (the most of them). When none passed, Edition 1's first, then the other eleven, as
    // for a packet alone (the T9 BW2 file uses block 0 and rotation 0 at FTcount 39).
    std::map<std::pair<int, int>, int> votes;
    for (int p = 0; p < npk; ++p)
        if (how[size_t(p)].first >= 0) votes[how[size_t(p)]]++;
    std::vector<std::pair<int, int>> cands;
    if (votes.empty()) cands = combos;
    else {
        std::pair<int, int> v = votes.begin()->first;
        for (auto& [k, n] : votes)
            if (n > votes[v]) v = k;
        cands = {v};
    }
    std::pair<int, int> tx = cands[0];
    std::vector<std::vector<float>> L(static_cast<size_t>(npk));
    // positions carrying the same coded bits: hard decisions agreeing on BW2_SAME of the 1920
    // (two different packets agree on about half)
    auto same = [&](int p, int q) {
        int a = 0;
        for (size_t i = 0; i < 1920; ++i) a += (L[size_t(p)][i] > 0) == (L[size_t(q)][i] > 0);
        return a >= BW2_SAME * 1920;
    };
    const bool cont = st.npk == npk && ft > st.ft && ft - st.ft <= 3 && b.start_s - st.end_s < 30;
    if (!cont) st.hist.assign(size_t(npk), {});
    std::vector<int> comb_tx(size_t(npk), 0), comb_pos(size_t(npk), 0);
    for (const auto& cand : cands) {
        tx = cand;
        for (int p = 0; p < npk; ++p) L[size_t(p)] = soft(p, tx.second);
        bool any = false;
        for (int p = 0; p < npk; ++p) {
            if (how[size_t(p)].first >= 0) continue;
            std::vector<int> grp = {p};
            for (int q = 0; q < npk; ++q)
                if (q != p && same(p, q)) grp.push_back(q);
            auto attempt = [&](bool group, bool hist) {
                std::vector<Bw2Ev> ev;
                int ntx = 1;
                for (int q : grp) {
                    if (q != p && !group) continue;
                    ev.push_back({tx.first, L[size_t(q)]});
                    if (hist) {
                        for (const Bw2Ev& e : st.hist[size_t(q)]) ev.push_back(e);
                        ntx = std::max(ntx, 1 + int(st.hist[size_t(q)].size()));
                    }
                }
                if (ev.size() < 2) return false;
                Bits bits = bw2_combined(ev);
                if (!crc32_pass(bits, 1881)) return false;
                const bool one_block = std::all_of(ev.begin(), ev.end(), [&](const Bw2Ev& e) { return e.block == ev[0].block; });
                if (one_block && !(ev[0].block == ft % 4 && tx.second == ft % 3) &&
                    rate1_ambiguous(bits, 1920, 1881, CODE_K8, 8, ev[0].block))
                    return false;
                got[size_t(p)] = bits;
                how[size_t(p)] = tx;
                comb_tx[size_t(p)] = ntx;
                comb_pos[size_t(p)] = group ? int(grp.size()) : 1;
                return true;
            };
            if (attempt(true, false) || attempt(false, true) || attempt(true, true)) any = true;
        }
        if (any) break;
    }
    if (std::none_of(how.begin(), how.end(), [](const std::pair<int, int>& h) { return h.first >= 0; }) && tx != cands[0]) {
        tx = cands[0];  // nothing passed: the history keeps Edition 1's block and rotation
        for (int p = 0; p < npk; ++p) L[size_t(p)] = soft(p, tx.second);
    }
    for (int p = 0; p < npk; ++p) {
        if (how[size_t(p)].first >= 0) st.hist[size_t(p)].clear();  // passed: the position takes a new packet next
        else {
            st.hist[size_t(p)].push_back({tx.first, L[size_t(p)]});
            if (st.hist[size_t(p)].size() > 8) st.hist[size_t(p)].erase(st.hist[size_t(p)].begin());
        }
    }
    st.npk = npk;
    st.ft = ft;
    st.end_s = b.end_s;
    std::map<std::string, int> used;
    for (int p = 0; p < npk; ++p) {
        bool ok = how[size_t(p)].first >= 0;
        const Bits& bits = got[size_t(p)];
        ++res.crc_total;
        if (p) pk << ", ";
        pk << "{\"index\": " << p << ", \"crc\": " << q(ok ? "pass" : "fail");
        if (ok) {
            ++res.crc_pass;
            used[std::to_string(how[size_t(p)].first) + "/" + std::to_string(how[size_t(p)].second)]++;
            uint32_t seq = field(bits, 1864, 17);
            pk << ", \"coded_block\": " << how[size_t(p)].first << ", \"rotation\": " << how[size_t(p)].second;
            if (comb_tx[size_t(p)])
                pk << ", \"combined\": {\"transmissions\": " << comb_tx[size_t(p)] << ", \"positions\": " << comb_pos[size_t(p)] << "}";
            pk << ", " << seq_json(seq) << ", \"payload_hex\": " << q(hexbytes(bits, 0, 233));
        }
        pk << "}";
    }
    pk << "]}";
    res.pdu = pk.str();
    std::string v = "Ed.1";
    for (auto& [k, n] : used)
        if (k != std::to_string(ft % 4) + "/" + std::to_string(ft % 3))
            v = "coded block/rotation " + k + " where Ed.1 gives " + std::to_string(ft % 4) + "/" + std::to_string(ft % 3) +
                " for the FTcount the spreading carries";
    res.variant = v;
    res.verdict = res.crc_pass == res.crc_total ? "pass" : res.crc_pass ? "partial" : "fail";
    if (res.verdict == "fail") res.reason = "no packet passes its CRC-32";
}

// ---- BW3 --------------------------------------------------------------------------------

// The BW3 transmissions of one LDL packet that failed alone, kept to combine (13.7.3).
struct Bw3State {
    int n = 0;
    const Bw3Variant* variant = nullptr;
    double end_s = -1e9;
    std::vector<std::vector<float>> hist;  // fetch-ordered soft values, scaled by the SNR
};

void decode_bw3(const std::vector<cf>& r, const Burst& b, Result& res, Bw3State& st) {
    res.check = "CRC-32";
    // n from the measured length, to the nearest LDL packet size (a multiple of 32, 7.2.4.1).
    // Under fading the energy can fall well before the end, so the length is measured again
    // below on the Walsh words themselves.
    const int dsym = int(std::lround((b.end_s - b.start_s) * BAUD)) - 640 - 256;
    const int n_e = 32 * std::max(1, int(std::lround(dsym / 1024.0)));
    const int nd_e = 32 * n_e + 256;
    // the most data the recording holds after the preamble, at most n = 512's (13.7)
    const int nd_cap = std::max(nd_e, std::min(32 * 512 + 256, (int(double(long(r.size()) - 8 - long(b.t0)) / b.sps) - 640) / 16 * 16));
    const int nsym = 640 + nd_cap;
    std::vector<Known> base;
    for (int k = 32; k < 640; ++k) base.push_back({k, BW3_PRE[k]});
    CoherentOpts o;
    std::vector<cf> y = coherent(r, base, b.t0, b.sps, nsym, o, &res.snr);
    res.have_snr = true;
    // Chip j of a block carries Walsh position j (Ed.1) or BW3_REV4[j] (the T9 test-file variant).
    auto pos = [](const Bw3Variant& V, int j) { return V.reversed ? BW3_REV4[j] : j; };
    // A block's Walsh-16 share: the best word's energy, |correlation|^2 so the phase does not
    // matter, as a share of the block's energy: about 3.4/16 on noise or under the wrong PN, near
    // 1 under the right one (13.7.5, 13.7.6).
    auto share = [&](const Bw3Variant& V, int blk) {
        cf a[16];
        double e = 0;
        for (int j = 0; j < 16; ++j) {
            int k = blk * 16 + j;
            a[pos(V, j)] = y[640 + k] * std::conj(phasor(V.pn[k % 32]));
            e += std::norm(y[640 + k]);
        }
        for (int h = 1; h < 16; h <<= 1)
            for (int i = 0; i < 16; i += 2 * h)
                for (int j = i; j < i + h; ++j) { cf u = a[j], w = a[j + h]; a[j] = u + w; a[j + h] = u - w; }
        double m = 0;
        for (int w = 0; w < 16; ++w) m = std::max(m, double(std::norm(a[w])));
        return e > 1e-20 ? m / (16 * e) : 0.0;
    };
    // Which variant: the one whose PN leaves Walsh-16 words in the first 32 blocks.
    const Bw3Variant* vs[2] = {&BW3_ED1, &BW3_T9F};
    int best = -1;
    double bestm = 0;
    for (int v = 0; v < 2; ++v) {
        double sc = 0;
        for (int blk = 0; blk < 32; ++blk) sc += share(*vs[v], blk) / 32;
        if (sc > bestm) { bestm = sc; best = v; }
    }
    if (bestm < BW3_WALSH_MIN) {
        res.syms = hard(std::vector<cf>(y.begin(), y.begin() + std::min(nsym, 640 + nd_e)));
        res.reason = "the data follows neither known BW3 spreading sequence";
        return;
    }
    const Bw3Variant& V = *vs[best];
    res.variant = V.name;
    res.pdu.clear();
    // Decision-directed tracking, BW3_DD symbols at a time: each block's Walsh word is decided
    // (13.7.5: a block is one of 16 words over the PN), and its 16 symbols join the known ones.
    // The equaliser is retrained per BW3_STEP symbols on the known symbols within +-BW3_WIN, so
    // it follows a fading channel over a burst of up to 7 s. Past the length measured by energy
    // it goes on while the next 2048 symbols (0.85 s, longer than a fade of the CCIR poor
    // channel) still carry Walsh words: a mean share of BW3_DATA_MIN, against about 0.21 on noise.
    o.win = BW3_WIN;
    o.step = BW3_STEP;
    o.nearest = true;
    auto ahead = [&](int from) {
        int b0 = from / 16, b1 = std::min(nd_cap, from + 2048) / 16;
        if (b1 <= b0) return 0.0;
        double sc = 0;
        for (int blk = b0; blk < b1; ++blk) sc += share(V, blk);
        return sc / (b1 - b0);
    };
    int lim = 0;
    std::vector<int> ns;
    int n = n_e;
    // One run of the tracking: the word decided coherently (real part of the correlation), or
    // with blind set by |correlation|^2, right whatever the phase. The coherent decision is the
    // better one at low SNR (measured: 29/30 against 23/30 at 0 dB); the blind one keeps the
    // labels right through a fade that turns the phase, so the equaliser can relearn the
    // channel after it (CCIR poor). A burst that fails coherent is run again blind.
    auto track = [&](bool blind) {
        lim = 0;
        y = coherent(r, base, b.t0, b.sps, nsym, CoherentOpts{}, &res.snr);
        for (;;) {
            lim = std::min(lim + BW3_DD, nd_cap);
            std::vector<Known> kn = base;
            for (int blk = 0; blk < lim / 16; ++blk) {
                cf a[16];
                for (int j = 0; j < 16; ++j) {
                    int k = blk * 16 + j;
                    a[pos(V, j)] = y[640 + k] * std::conj(phasor(V.pn[k % 32]));
                }
                auto m = walsh_metrics(a);
                int w = int(std::max_element(m.begin(), m.end()) - m.begin());
                if (blind) {
                    for (int h = 1; h < 16; h <<= 1)
                        for (int i = 0; i < 16; i += 2 * h)
                            for (int j = i; j < i + h; ++j) { cf u = a[j], v = a[j + h]; a[j] = u + v; a[j + h] = u - v; }
                    w = 0;
                    for (int i = 1; i < 16; ++i)
                        if (std::norm(a[i]) > std::norm(a[w])) w = i;
                }
                for (int j = 0; j < 16; ++j) {
                    int k = blk * 16 + j;
                    kn.push_back({640 + k, uint8_t((V.pn[k % 32] + walsh_chip(w, pos(V, j))) & 7)});
                }
            }
            y = coherent(r, kn, b.t0, b.sps, nsym, o, &res.snr);
            if (lim >= nd_cap || (lim >= nd_e && ahead(lim) < BW3_DATA_MIN)) break;
        }
        // The data length: the end of the last run of 8 blocks whose mean share is BW3_WALSH_MIN.
        int nd_w = 0;
        for (int blk = 0; blk + 8 <= lim / 16; ++blk) {
            double sc = 0;
            for (int j = 0; j < 8; ++j) sc += share(V, blk + j) / 8;
            if (sc >= BW3_WALSH_MIN) nd_w = 16 * (blk + 8);
        }
        const int n_w = 32 * std::max(1, int(std::lround((nd_w - 256) / 1024.0)));
        // Sizes to try: the one measured on the Walsh words, its neighbours, and the energy's.
        ns.clear();
        for (int c : {n_w, n_w - 32, n_w + 32, n_e})
            if (c >= 32 && 32 * c + 256 <= lim && std::find(ns.begin(), ns.end(), c) == ns.end()) ns.push_back(c);
        if (ns.empty()) ns.push_back(n_e);
        n = ns[0];
    };
    auto finish = [&](int nn) {
        n = nn;
        res.syms = hard(std::vector<cf>(y.begin(), y.begin() + std::min(nsym, 640 + 32 * nn + 256)));
    };
    // Walsh-16 soft bits of the first nd data symbols, in fetch order
    auto soft_bits = [&](int nd) {
        std::vector<float> f(size_t(nd / 16) * 4);
        for (int blk = 0; blk < nd / 16; ++blk) {
            cf a[16];
            for (int j = 0; j < 16; ++j) {
                int k = blk * 16 + j;
                a[pos(V, j)] = y[640 + k] * std::conj(phasor(V.pn[k % 32]));
            }
            walsh_llr(walsh_metrics(a), &f[size_t(blk) * 4]);
        }
        return f;
    };
    auto passed = [&](const Interleaver& il, const Bits& u, int blk, int ntx) {
        res.crc_pass = 1;
        res.verdict = "pass";
        uint32_t seq = field(u, 8 * n, 17);
        std::ostringstream p;
        p << "{\"n\": " << n << ", \"interleaver\": \"" << il.R << "x" << il.C << ", fetch column delta " << il.dicf
          << "\", \"coded_block\": " << blk;
        if (ntx > 1) p << ", \"combined\": {\"transmissions\": " << ntx << "}";
        p << ", " << seq_json(seq) << ", \"control\": " << field(u, 8 * n + 17, 8)
          << ", \"payload_hex\": " << q(hexbytes(u, 0, n)) << "}";
        res.pdu = p.str();
    };
    bool any_il = false, ambiguous = false;
    // one coded block per transmission: EBlk(FTcount mod 2) (13.7.3); FTcount is not sent
    auto alone = [&]() {
        for (int nn : ns) {
            std::vector<Interleaver> ils = bw3_interleavers(nn);
            if (ils.empty()) continue;
            any_il = true;
            std::vector<float> fetched = soft_bits(32 * nn + 256);
            double mean = 0;
            for (float v : fetched) mean += std::fabs(v);
            mean = mean / fetched.size() + 1e-12;
            for (const Interleaver& il : ils) {
                std::vector<int> ord = fetch_order(il);
                std::vector<float> coded(fetched.size());
                for (size_t f = 0; f < fetched.size(); ++f) coded[size_t(ord[f])] = float(fetched[f] / mean);
                for (int blk = 0; blk < 2; ++blk) {
                    Bits u = viterbi(coded, 8 * nn + 64, {CODE_K7[size_t(blk)]}, 7, false);
                    if (!crc32_pass(u, 8 * nn + 25)) continue;
                    if (rate1_ambiguous(u, 8 * nn + 64, 8 * nn + 25, CODE_K7, 7, blk)) { ambiguous = true; continue; }
                    finish(nn);
                    res.crc_total = 1;
                    passed(il, u, blk, 1);
                    st.hist.clear();
                    st.n = nn; st.variant = &V; st.end_s = b.start_s + double(640 + 32 * nn + 256) / BAUD;
                    return true;
                }
            }
        }
        return false;
    };
    track(false);
    if (alone()) return;
    {
        const std::vector<cf> y0 = y;
        const std::vector<int> ns0 = ns;
        const double snr0 = res.snr;
        const int lim0 = lim, n0 = n;
        track(true);
        if (alone()) return;
        if (snr0 >= res.snr) { y = y0; ns = ns0; res.snr = snr0; lim = lim0; n = n0; }  // keep the better run
    }
    finish(ns[0]);
    // Combining (13.7.3, 7.2.5.2). The block not sent is "retained to possibly be transmitted
    // in one or more subsequent forward transmissions", and LDL sends the packet in TxFrameBuf
    // again until it is acknowledged; FTcount goes up by one each time, so the blocks
    // alternate. The earlier transmissions of this n and variant that failed since the last
    // pass are combined with this one, for either block of this one, each scaled by its
    // measured SNR. The CRC-32 decides.
    const bool cont = st.n == n && st.variant == &V && b.start_s - st.end_s < 60;
    if (!cont) st.hist.clear();
    st.n = n;
    st.variant = &V;
    st.end_s = b.start_s + double(640 + 32 * n + 256) / BAUD;
    std::vector<Interleaver> ils = bw3_interleavers(n);
    const float sc = float(std::pow(10.0, res.snr / 10.0));
    std::vector<float> mine = soft_bits(32 * n + 256);
    for (float& v : mine) v *= sc;
    if (!st.hist.empty()) {
        for (const Interleaver& il : ils) {
            std::vector<int> ord = fetch_order(il);
            for (int blk = 0; blk < 2; ++blk) {
                std::array<std::vector<float>, 2> sum;
                const int T = int(st.hist.size()) + 1;
                for (int t = 0; t < T; ++t) {  // t = 0: this transmission; t = 1: the one before it
                    const std::vector<float>& f = t == 0 ? mine : st.hist[st.hist.size() - size_t(t)];
                    auto& d = sum[size_t((blk + t) % 2)];
                    if (d.empty()) d.assign(f.size(), 0.f);
                    for (size_t i = 0; i < f.size(); ++i) d[size_t(ord[i])] += f[i];
                }
                for (auto& d : sum)
                    if (d.empty()) d.assign(mine.size(), 0.f);
                std::vector<float> L(mine.size() * 2);
                for (size_t i = 0; i < mine.size(); ++i) { L[2 * i] = sum[0][i]; L[2 * i + 1] = sum[1][i]; }
                Bits u = viterbi(L, 8 * n + 64, CODE_K7, 7, false);
                if (!crc32_pass(u, 8 * n + 25)) continue;
                res.crc_total = 1;
                passed(il, u, blk, T);
                st.hist.clear();
                return;
            }
        }
    }
    st.hist.push_back(mine);
    if (st.hist.size() > 3) st.hist.erase(st.hist.begin());
    if (!any_il) { res.reason = "no interleaver for n = " + std::to_string(n); return; }
    res.crc_total = 1;
    if (ambiguous) {
        res.verdict = "fail";
        res.reason = "the coded block reads as a packet passing its CRC-32 under either block, and FTcount, which "
                     "names the block, is not sent (13.7.3): ambiguous until a retransmission is combined";
    } else if (n == 480 || n == 512) {  // sizes whose interleaver T9 measured: a failure is the check's
        res.verdict = "fail";
        res.reason = "CRC-32 fails with either coded block";
    } else {
        res.crc_total = 0;
        res.reason = "no interleaver candidate for n = " + std::to_string(n) +
                     " passes the CRC-32 with either coded block: the interleaver is not determinable here";
    }
}

// ---- BW4 --------------------------------------------------------------------------------

// Two bits, no check (13.8). The Ed.1 PN (Table 13.8.3-1) is tried, then the BW2 register
// (bw2_pn) at every seed: the on-air BW4 bursts in T9 are spread by that register
// (measured). The payload is the Walsh-4 word that leaves a spreading sequence one of those
// generators makes; it is "inferred", and never counts as decoded.
void decode_bw4(const std::vector<cf>& r, const Burst& b, Result& res) {
    res.check = "none";
    std::vector<Known> base;
    for (int k = 32; k < 256; ++k) base.push_back({k, TLC[k]});
    CoherentOpts o;
    std::vector<cf> y = coherent(r, base, b.t0, b.sps, 256 + 1280, o, &res.snr);
    res.have_snr = true;
    std::vector<int> d(1280);
    for (int k = 0; k < 1280; ++k) d[size_t(k)] = int(std::lround(std::arg(y[256 + k]) / (M_PI / 4))) & 7;
    static const int W4[4][4] = {{0, 0, 0, 0}, {0, 4, 0, 4}, {0, 0, 4, 4}, {0, 4, 4, 0}};
    int bestp = -1, bestn = 0, seed = -1;
    std::string gen;
    for (int p = 0; p < 4; ++p) {
        int m = 0;
        for (int k = 0; k < 1280; ++k) m += ((d[size_t(k)] - W4[p][k % 4] - BW4_PN[k]) & 7) == 0;
        if (m > bestn) { bestn = m; bestp = p; gen = "Ed.1 Table 13.8.3-1"; seed = -1; }
    }
    // BW2 register: its state is found from 12 symbols in a row (at a few starting points,
    // so one wrong symbol does not lose it), then checked from there to the end; the seed is
    // the state stepped back to symbol 0.
    auto clock = [](uint32_t& reg) { uint32_t fb = (reg ^ (reg >> 5) ^ (reg >> 14) ^ (reg >> 15)) & 1u; reg = (reg >> 1) | (fb << 15); };
    auto unclock = [](uint32_t& reg) {
        uint32_t fb = (reg >> 15) & 1u, b5 = (reg >> 4) & 1u, b14 = (reg >> 13) & 1u, b15 = (reg >> 14) & 1u;
        reg = ((reg << 1) & 0xFFFFu) | (fb ^ b5 ^ b14 ^ b15);
    };
    for (int k0 : {0, 100, 300, 600}) {
        for (int p = 0; p < 4; ++p) {
            for (uint32_t s0 = 0; s0 < 65536; ++s0) {
                uint32_t reg = s0;
                int k = 0;
                for (; k < 12; ++k) {
                    clock(reg); clock(reg); clock(reg);
                    if (int(reg & 7) != ((d[size_t(k0 + k)] - W4[p][(k0 + k) % 4]) & 7)) break;
                }
                if (k < 12) continue;
                reg = s0;
                int m = 0;
                for (int i = k0; i < 1280; ++i) {
                    clock(reg); clock(reg); clock(reg);
                    m += int(reg & 7) == ((d[size_t(i)] - W4[p][i % 4]) & 7);
                }
                m += k0;  // symbols before k0 are not counted against it
                if (m > bestn) {
                    uint32_t sd = s0;
                    for (int i = 0; i < 3 * k0; ++i) unclock(sd);
                    bestn = m; bestp = p; gen = "BW2 register (13.6.8), not Ed.1's BW4 table"; seed = int(sd);
                }
            }
        }
        if (bestn >= 1280 * 0.7) break;
    }
    if (bestn < 1280 * 0.7) {
        res.reason = "neither the Ed.1 BW4 sequence nor the BW2 register spreads this burst (best " + std::to_string(bestn) + "/1280 symbols)";
        return;
    }
    res.verdict = "no_check";
    res.variant = gen;
    Bits bits = {uint8_t(bestp >> 1), uint8_t(bestp & 1)};  // b1 first (13.8.2)
    res.bits = bitstr(bits);
    // 7.2.4.2: Bit 1 is sent first; ACK = (Bit0 0, Bit1 1), NAK = (0, 0), EOM = (1, 1), ABORT = (1, 0)
    int bit1 = bits[0], bit0 = bits[1];
    const char* name = bit0 == 0 ? (bit1 ? "LDL_ACK(ack)" : "LDL_ACK(nak)") : (bit1 ? "LDL_EOM" : "LDL_ABORT");
    std::ostringstream p;
    p << "{\"inferred\": " << q(name) << ", \"symbols_matching\": " << bestn;
    if (seed >= 0) p << ", \"seed_offset\": " << ((seed - 0xAB91) & 0xFFFF);
    p << "}";
    res.pdu = p.str();
    res.reason = "BW4 has no check in the standard: the payload is inferred, not counted as decoded";
}

void emit(const Burst& b, const Result& res, bool symbols, int stream_rate = 0) {
    std::printf("{\"waveform\": \"3G-ALE\", \"mode\": \"%s\", \"start_s\": %.2f, \"end_s\": %.2f, \"confidence\": %.2f, "
                "\"offset_hz\": %.1f, \"check\": %s, \"verdict\": %s, \"crc_pass\": %d, \"crc_total\": %d",
                b.type.c_str(), b.start_s, b.end_s, b.confidence, b.offset_hz, q(res.check).c_str(),
                q(res.verdict).c_str(), res.crc_pass, res.crc_total);
    if (stream_rate)
        std::printf(", \"start_sample\": %lld, \"end_sample\": %lld",
                    std::llround(b.start_s * stream_rate), std::llround(b.end_s * stream_rate));
    if (res.have_snr) std::printf(", \"snr_db\": %.1f", res.snr);
    if (!res.variant.empty()) std::printf(", \"variant\": %s", q(res.variant).c_str());
    if (!res.pdu.empty()) std::printf(", \"pdu\": %s", res.pdu.c_str());
    if (!res.bits.empty()) std::printf(", \"bits\": %s", q(res.bits).c_str());
    if (!res.share.empty()) std::printf(", \"data_share\": %s", res.share.c_str());
    if (!res.reason.empty()) std::printf(", \"reason\": %s", q(res.reason).c_str());
    if (symbols && !res.syms.empty()) std::printf(", \"symbols\": \"%s\"", res.syms.c_str());
    std::printf("}\n");
    std::fflush(stdout);
}

// Read the same signed little-endian mono PCM that live_110a cat
// sends to the 2G link process. Keep just enough overlap to decode a BW0 PDU
// across arbitrary read boundaries. Sample positions share the stream's origin.
int stream_bw0(Params p, int fs, bool symbols, bool levels) {
    const size_t block_samples = fs / 25;
    const size_t window_samples = fs * 4 / 5;
    std::vector<unsigned char> block(block_samples * 2);
    std::vector<float> window;
    window.reserve(window_samples + block_samples);
    size_t first_sample = 0;
    double last_end = 0;
    p.bw0_no_tlc = true;
    Detector detector(p);
    for (;;) {
        const size_t bytes = std::fread(block.data(), 1, block.size(), stdin);
        if (bytes % 2 || std::ferror(stdin)) return 2;
        if (!bytes) return 0;
        double energy = 0;
        for (size_t i = 0; i < bytes; i += 2) {
            const int word = block[i] | (int(block[i + 1]) << 8);
            const float sample = (word >= 32768 ? word - 65536 : word) / 32768.0f;
            window.push_back(sample);
            energy += sample * sample;
        }
        if (window.size() > window_samples) {
            const size_t expired = window.size() - window_samples;
            window.erase(window.begin(), window.begin() + expired);
            first_sample += expired;
        }
        if (levels) {
            const double db = 10 * std::log10(std::max(energy / (bytes / 2), 1e-12));
            std::printf("{\"level_dbfs\": %.1f, \"end_sample\": %zu, \"samples\": %zu}\n",
                        db, first_sample + window.size(), bytes / 2);
            std::fflush(stdout);
        }
        if (window.size() < size_t(fs * 1216 / 2400)) continue;
        auto bursts = detector.run(window, fs);
        const double origin = double(first_sample) / fs;
        for (auto& burst : bursts) {
            if (origin + burst.start_s < last_end - 0.01) continue;
            Result result;
            decode_bw0(detector.signal(), burst, result);
            if (result.verdict != "pass") continue;
            burst.start_s += origin;
            burst.end_s += origin;
            last_end = burst.end_s;
            emit(burst, result, symbols, fs);
        }
    }
}

}  // namespace

int main(int argc, char** argv) {
    Params p;
    const char* path = nullptr;
    bool symbols = false;
    int stream_rate = 0;
    bool levels = false;
    for (int i = 1; i < argc; ++i) {
        if (!std::strcmp(argv[i], "--accept") && i + 1 < argc) p.accept_min = std::atof(argv[++i]);
        else if (!std::strcmp(argv[i], "--anchor") && i + 1 < argc) p.anchor_min = std::atof(argv[++i]);
        else if (!std::strcmp(argv[i], "--symbols")) symbols = true;
        else if (!std::strcmp(argv[i], "--bw0-no-tlc")) p.bw0_no_tlc = true;
        else if (!std::strcmp(argv[i], "--bw0-levels")) levels = true;
        else if (!std::strcmp(argv[i], "--bw0-stream") && i + 1 < argc) {
            const std::string rate = argv[++i];
            if (rate == "8000") stream_rate = 8000;
            else if (rate == "48000") stream_rate = 48000;
            else { std::fprintf(stderr, "--bw0-stream takes 8000 or 48000\n"); return 2; }
        }
        else if (argv[i][0] == '-' && argv[i][1]) {
            std::fprintf(stderr, "usage: ale3g-decode [--accept X] [--anchor X] [--symbols] [--bw0-no-tlc] FILE.wav|-\n       ale3g-decode --bw0-stream 8000|48000\n");
            return 2;
        } else if (!path) path = argv[i];
        else { std::fprintf(stderr, "usage: ale3g-decode [--accept X] [--anchor X] [--symbols] [--bw0-no-tlc] FILE.wav|-\n       ale3g-decode --bw0-stream 8000|48000\n"); return 2; }
    }
    if (stream_rate) {
        if (path) { std::fprintf(stderr, "--bw0-stream reads raw PCM from stdin\n"); return 2; }
        return stream_bw0(p, stream_rate, symbols, levels);
    }
    if (!path) { std::fprintf(stderr, "usage: ale3g-decode [--accept X] [--anchor X] [--symbols] [--bw0-no-tlc] FILE.wav|-\n       ale3g-decode --bw0-stream 8000|48000\n"); return 2; }
    std::vector<float> x;
    int fs = 0;
    if (!read_wav(path, x, fs)) return 2;
    Detector det(p);
    std::vector<Burst> bursts = det.run(x, fs);
    const std::vector<cf>& r = det.signal();
    Bw2State bw2;  // BW2 transmissions of one datagram, combined (13.6.5)
    Bw3State bw3;  // BW3 transmissions of one LDL packet, combined (13.7.3)
    for (const Burst& b : bursts) {
        Result res;
        if (b.type == "BW5") decode_bw5(r, b, res);
        else if (b.type == "BW1") decode_bw1(r, b, res);
        else if (b.type == "BW0") decode_bw0(r, b, res);
        else if (b.type == "BW2") decode_bw2(r, b, res, bw2);
        else if (b.type == "BW3") decode_bw3(r, b, res, bw3);
        else if (b.type == "BW4") decode_bw4(r, b, res);
        else { res.check = "none"; res.reason = "BW6 is not in Ed.1: no coding to decode it by"; }
        emit(b, res, symbols);
    }
    return 0;
}
