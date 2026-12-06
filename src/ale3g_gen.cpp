// SPDX-License-Identifier: GPL-3.0-or-later
//
// ale3g-gen: one 3G ALE burst (STANAG 4538 Edition 1, Annex C [1]) as 8 kHz audio. Stage 9,
// step 3 (transmit), without a radio: it writes a WAV file and nothing else. No radio is
// keyed and no audio device is opened. The encoding is src/ale3g_encode.h; docs/ale3g.md
// says what was measured and what is inferred.
//
//   ale3g-gen TYPE [KEY=VALUE ...] [--out BURST.wav] [--level-dbfs -6] [--lead-ms 200] [--no-tlc]
//             [--tail-ms 200] [--symbols]
//
// TYPE and its keys (numbers decimal, or hex with 0x):
//   BW5  FLSU/FTM PDU (5.3): protocol=flsu|ftm priority=0..3 dest=0..1023 src=0..1023
//        addr_type=0|1 xn=0|1 type=0..7 arg1=0..63 arg2=0..63 (defaults: flsu, 3, 0, 0, 0,
//        0, 0, 0, 0); or bits=<42 bits> (the CRC-8 is appended).
//   BW1  pdu=eot case=eom|abort  (HDL_EOT, 7.1.4.3)
//        pdu=ack mask=<24 bits> [crc=type_mask|first32]  (HDL_ACK, 7.1.4.2; the CRC-16 over
//            "the Type and Ack Bit-Mask fields" by default, or over the first 32 bits: the
//            standard's wording allows both and no real HDL_ACK has been seen to pass)
//        pdu=tm priority dest dest_type=0|1 src external=0|1 type=0..7 arg=0..63  (TM, 6.9.4)
//   BW0  pdu=handshake link_id=0..63 command=0..7 argument=0..127
//        pdu=broadcast countdown=0..7 call_type=0..7 channel=0..127
//        pdu=scanning member=0..63 group=0..15
//        pdu=notification status=0..7 member=0..63 group=0..15 xn=0|1  (RLSU, 6.3)
//        pdu=call called_member=0..59 call_type=0..7 caller_member=0..63 caller_group=0..31
//   BW2  ftcount=F [block=B] [rotation=R] [packets=3|6|12|24] and the data, either
//        text=STRING or hex=HEX (one datagram, cut into 233-byte packets with the Sequence
//        Numbers of Table 7.1.4.1-2), or packet=HEX:SEQ once per packet (SEQ the 17-bit
//        Sequence Number, hex). block and rotation default to Edition 1's FTcount mod 4
//        and mod 3. packets defaults to the fewest that hold the data; slots the datagram
//        does not fill repeat its packets from the first.
//   BW3  n=64|128|256|480|512 [block=0|1 | ftcount=F] [variant=ed1|t9file] and text=STRING or
//        hex=HEX (at most n bytes, zero-filled) [seq=HEX17] [control=0..255]. The default
//        Sequence Number is "only packet" with the byte count (Table 7.2.4.1-2). Other n
//        are refused: their interleaver is not determinable here.
//
// On success: exit 0 and one JSON line on stdout, as gale-tx gives,
//   {"out": ..., "mode": "BW5", "symbols_n": N, "seconds": S, "sha256": "<of the WAV>",
//    "bits": "<the PDU with its check>", ...}; with --symbols, "symbols": the channel tribits.
// Without --out no WAV is written (for --symbols). The WAV is 8000 Hz mono 16-bit PCM: lead
// silence, the burst (its first symbol at --lead-ms), tail silence, peak at --level-dbfs.
// On failure: a message on stderr and no output file. Exit 2 for a refused request, 1 when
// the file cannot be written.
//
// [1] NATO, "Technical Standards for an Automatic Radio Control System (ARCS) for HF
//     Communication Links," STANAG 4538, Ed. 1, Annex C.

#include "ale3g_encode.h"

#include <cctype>
#include <cerrno>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <map>
#include <stdexcept>
#include <string>
#include <unistd.h>
#include <utility>
#include <vector>

using namespace ale3g;

namespace {

constexpr int RATE = 8000;

struct Refused : std::runtime_error {
    using std::runtime_error::runtime_error;
};

// ---- arguments ---------------------------------------------------------------------------

struct Args {
    std::string type, out;
    double level_dbfs = -6, lead_ms = 200, tail_ms = 200;
    bool no_tlc = false;
    bool symbols = false;
    std::map<std::string, std::string> kv;
    std::vector<std::string> packets;  // BW2 packet=HEX:SEQ, in order
    std::map<std::string, bool> used;
};

long num(const std::string& s, const std::string& key) {
    char* e = nullptr;
    errno = 0;
    long v = std::strtol(s.c_str(), &e, 0);
    if (s.empty() || *e || errno) throw Refused(key + "=" + s + " is not a number");
    return v;
}

double numf(const std::string& s, const std::string& key) {
    char* e = nullptr;
    errno = 0;
    double v = std::strtod(s.c_str(), &e);
    if (s.empty() || *e || errno || !std::isfinite(v)) throw Refused(key + " " + s + " is not a number");
    return v;
}

long get(Args& a, const std::string& key, long lo, long hi, long def, bool required = false) {
    auto it = a.kv.find(key);
    if (it == a.kv.end()) {
        if (required) throw Refused(a.type + " needs " + key + "=");
        return def;
    }
    a.used[key] = true;
    long v = num(it->second, key);
    if (v < lo || v > hi) throw Refused(key + "=" + it->second + " is outside " + std::to_string(lo) + ".." + std::to_string(hi));
    return v;
}

std::string gets(Args& a, const std::string& key, const std::string& def = "") {
    auto it = a.kv.find(key);
    if (it == a.kv.end()) return def;
    a.used[key] = true;
    return it->second;
}

bool has(const Args& a, const std::string& key) { return a.kv.count(key) > 0; }

Bits bitstring(const std::string& s, size_t n, const std::string& key) {
    if (s.size() != n) throw Refused(key + " needs exactly " + std::to_string(n) + " bits");
    Bits b;
    for (char c : s) {
        if (c != '0' && c != '1') throw Refused(key + " takes only 0 and 1");
        b.push_back(uint8_t(c - '0'));
    }
    return b;
}

std::vector<uint8_t> hexbytes(const std::string& s, const std::string& key) {
    if (s.size() % 2) throw Refused(key + " needs an even number of hex digits");
    std::vector<uint8_t> v;
    for (size_t i = 0; i < s.size(); i += 2) {
        char h[3] = {s[i], s[i + 1], 0};
        char* e = nullptr;
        long x = std::strtol(h, &e, 16);
        if (*e || !std::isxdigit(uint8_t(s[i])) || !std::isxdigit(uint8_t(s[i + 1]))) throw Refused(key + " is not hex");
        v.push_back(uint8_t(x));
    }
    return v;
}

// The datagram bytes from text= or hex=.
std::vector<uint8_t> datagram(Args& a) {
    if (has(a, "text") && has(a, "hex")) throw Refused("give text= or hex=, not both");
    if (has(a, "text")) {
        std::string t = gets(a, "text");
        return std::vector<uint8_t>(t.begin(), t.end());
    }
    if (has(a, "hex")) return hexbytes(gets(a, "hex"), "hex");
    return {};
}

// ---- PDUs ----------------------------------------------------------------------------------

Bits pdu_bw5(Args& a) {
    Bits b;
    if (has(a, "bits")) {
        b = bitstring(gets(a, "bits"), 42, "bits");
    } else {
        std::string proto = gets(a, "protocol", "flsu");
        if (proto != "flsu" && proto != "ftm") throw Refused("protocol=flsu or ftm");
        put_bits(b, proto == "flsu" ? 1 : 4, 3);  // 001 FLSU, 100 FTM (Table 5.3-1)
        put_bits(b, uint32_t(get(a, "priority", 0, 3, 3)), 2);
        put_bits(b, uint32_t(get(a, "dest", 0, 1023, 0)), 10);
        put_bits(b, uint32_t(get(a, "src", 0, 1023, 0)), 10);
        put_bits(b, uint32_t(get(a, "addr_type", 0, 1, 0)), 1);
        put_bits(b, uint32_t(get(a, "xn", 0, 1, 0)), 1);
        put_bits(b, uint32_t(get(a, "type", 0, 7, 0)), 3);
        put_bits(b, uint32_t(get(a, "arg1", 0, 63, 0)), 6);
        put_bits(b, uint32_t(get(a, "arg2", 0, 63, 0)), 6);
    }
    append_crc(b, CRC8_POLY, 8);  // 5.3
    return b;
}

Bits pdu_bw1(Args& a) {
    std::string pdu = gets(a, "pdu");
    Bits b;
    if (pdu == "eot") {  // 7.1.4.3: Protocol 000, Type 1, Check 0xA5A..A5A (EOM) or 0x5A5..5A5 (ABORT)
        std::string c = gets(a, "case", "eom");
        if (c != "eom" && c != "abort") throw Refused("case=eom or abort");
        put_bits(b, 0, 3);
        put_bits(b, 1, 1);
        uint64_t v = c == "eom" ? 0xA5A5A5A5A5AULL : 0x5A5A5A5A5A5ULL;
        for (int i = 43; i >= 0; --i) b.push_back(uint8_t((v >> i) & 1u));
    } else if (pdu == "ack") {  // 7.1.4.2: Protocol 000, Type 0, Reserved 0000, mask 24, CRC-16
        put_bits(b, 0, 3);
        put_bits(b, 0, 1);
        put_bits(b, 0, 4);
        Bits m = bitstring(gets(a, "mask"), 24, "mask");
        b.insert(b.end(), m.begin(), m.end());
        std::string over = gets(a, "crc", "type_mask");
        uint32_t c;
        if (over == "first32") c = crc(b.data(), 32, CRC16_POLY, 16);
        else if (over == "type_mask") {
            Bits tm(b.begin() + 3, b.begin() + 4);
            tm.insert(tm.end(), b.begin() + 8, b.begin() + 32);
            c = crc(tm.data(), int(tm.size()), CRC16_POLY, 16);
        } else throw Refused("crc=type_mask or first32");
        put_bits(b, c, 16);
    } else if (pdu == "tm") {  // 6.9.4: Table 6.9.4-1, CRC-12
        put_bits(b, 1, 3);
        put_bits(b, uint32_t(get(a, "priority", 0, 3, 3)), 2);
        put_bits(b, uint32_t(get(a, "dest", 0, 1023, 0)), 10);
        put_bits(b, uint32_t(get(a, "dest_type", 0, 1, 0)), 1);
        put_bits(b, uint32_t(get(a, "src", 0, 1023, 0)), 10);
        put_bits(b, uint32_t(get(a, "external", 0, 1, 0)), 1);
        put_bits(b, uint32_t(get(a, "type", 0, 7, 0)), 3);
        put_bits(b, uint32_t(get(a, "arg", 0, 63, 0)), 6);
        append_crc(b, CRC12_POLY, 12);
    } else {
        throw Refused("BW1 needs pdu=eot, ack or tm");
    }
    return b;
}

Bits pdu_bw0(Args& a) {
    std::string pdu = gets(a, "pdu");
    Bits b;
    if (pdu == "handshake") {
        put_bits(b, 0, 2);
        put_bits(b, uint32_t(get(a, "link_id", 0, 63, 0)), 6);
        put_bits(b, uint32_t(get(a, "command", 0, 7, 0)), 3);
        put_bits(b, uint32_t(get(a, "argument", 0, 127, 0)), 7);
        append_crc(b, CRC8_POLY, 8);
    } else if (pdu == "broadcast") {
        put_bits(b, 1, 2);
        put_bits(b, 6, 3);
        put_bits(b, uint32_t(get(a, "countdown", 0, 7, 0)), 3);
        put_bits(b, uint32_t(get(a, "call_type", 0, 7, 0)), 3);
        put_bits(b, uint32_t(get(a, "channel", 0, 127, 0)), 7);
        append_crc(b, CRC8_POLY, 8);
    } else if (pdu == "scanning") {
        put_bits(b, 1, 2);
        put_bits(b, 7, 3);
        put_bits(b, 7, 3);
        put_bits(b, uint32_t(get(a, "member", 0, 63, 0)), 6);
        put_bits(b, uint32_t(get(a, "group", 0, 15, 0)), 4);
        append_crc(b, CRC8_POLY, 8);
    } else if (pdu == "notification") {
        put_bits(b, 2, 2);
        put_bits(b, 63, 6);
        put_bits(b, uint32_t(get(a, "status", 0, 7, 0)), 3);
        put_bits(b, uint32_t(get(a, "member", 0, 63, 0)), 6);
        put_bits(b, uint32_t(get(a, "group", 0, 15, 0)), 4);
        put_bits(b, uint32_t(get(a, "xn", 0, 1, 0)), 1);
        append_crc(b, CRC4_POLY, 4);
    } else if (pdu == "call") {
        // MIL-STD-188-141B Notice 1, Figure C-17 and §C.5.2.2.6.
        put_bits(b, 2, 2);
        put_bits(b, uint32_t(get(a, "called_member", 0, 59, 0)), 6);
        put_bits(b, uint32_t(get(a, "call_type", 0, 7, 0)), 3);
        put_bits(b, uint32_t(get(a, "caller_member", 0, 63, 0)), 6);
        put_bits(b, uint32_t(get(a, "caller_group", 0, 31, 0)), 5);
        append_crc(b, CRC4_POLY, 4);
    } else {
        throw Refused("BW0 needs pdu=call, handshake, broadcast, scanning or notification");
    }
    return b;
}

Syms burst_bw0(Args& a, const Bits& call) {
    if (!a.kv.count("channels")) return walsh64_burst(call, SPEC_BW0, !a.no_tlc);
    if (a.no_tlc || gets(a, "pdu") != "call")
        throw Refused("channels= requires a BW0 call with the initial TLC guard");
    const int channels = get(a, "channels", 1, 128, 1);
    const int group = get(a, "called_group", 0, 31, 0);
    const int member = get(a, "called_member", 0, 59, 0);
    // 141B Notice 1 Figure C-17 and §C.5.2.4.2.2. Use the
    // default scan multiplier, 1.3, with integer ceiling.
    const int repetitions = (13 * channels + 9) / 10;
    Bits scanning;
    put_bits(scanning, 0x3f, 7);
    put_bits(scanning, uint32_t(member * 32 + group), 11);
    append_crc(scanning, CRC8_POLY, 8);
    Syms sequence = walsh64_burst(scanning, SPEC_BW0);
    const Syms continuation = walsh64_burst(scanning, SPEC_BW0, false);
    for (int i = 1; i < repetitions; ++i)
        sequence.insert(sequence.end(), continuation.begin(), continuation.end());
    const Syms final = walsh64_burst(call, SPEC_BW0, false);
    sequence.insert(sequence.end(), final.begin(), final.end());
    return sequence;
}

// Payload bytes, zero-filled to nbytes, then the 17-bit Sequence Number.
Bits packet_bits(const std::vector<uint8_t>& payload, size_t nbytes, uint32_t seq) {
    Bits b;
    for (size_t i = 0; i < nbytes; ++i) put_bits(b, i < payload.size() ? payload[i] : 0, 8);
    put_bits(b, seq, 17);
    return b;
}

// {"seq": S, "payload_hex": "..."} of a packet's bits: nbytes payload bytes, then 17 bits.
std::string packet_json(const Bits& b, size_t nbytes) {
    static const char* H = "0123456789abcdef";
    std::string h;
    for (size_t i = 0; i < nbytes; ++i) {
        uint32_t v = bits_value(&b[8 * i], 8);
        h += H[v >> 4];
        h += H[v & 15];
    }
    return "{\"seq\": " + std::to_string(bits_value(&b[8 * nbytes], 17)) + ", \"payload_hex\": \"" + h + "\"}";
}

// Table 7.1.4.1-2 / 7.2.4.1-2: EOM bit 16, SOM bit 15, byte count - 1 in bits 14-6, packet
// number in bits 5-0.
uint32_t seq_field(bool eom, bool som, int bytes, int number) {
    return (uint32_t(eom) << 16) | (uint32_t(som) << 15) | (uint32_t(bytes - 1) << 6) | uint32_t(number & 63);
}

Syms burst_bw2(Args& a, std::string& extra) {
    const int ft = int(get(a, "ftcount", 0, 0xFFFF, 0));
    const int block = int(get(a, "block", 0, 3, ft % 4)), rot = int(get(a, "rotation", 0, 2, ft % 3));
    std::vector<Bits> pk;
    if (!a.packets.empty()) {
        if (has(a, "text") || has(a, "hex")) throw Refused("give packet= or text=/hex=, not both");
        for (const std::string& p : a.packets) {
            size_t c = p.find(':');
            if (c == std::string::npos) throw Refused("packet=HEX:SEQ");
            std::vector<uint8_t> d = hexbytes(p.substr(0, c), "packet");
            if (d.size() > 233) throw Refused("a packet holds at most 233 bytes");
            long seq = num("0x" + p.substr(c + 1), "packet SEQ");
            if (seq < 0 || seq > 0x1FFFF) throw Refused("packet SEQ is 17 bits");
            pk.push_back(packet_bits(d, 233, uint32_t(seq)));
        }
    } else {
        std::vector<uint8_t> d = datagram(a);
        if (d.empty()) throw Refused("BW2 needs text=, hex= or packet=");
        const size_t n = (d.size() + 232) / 233;
        if (n > 24) throw Refused("a BW2 transmission holds at most 24 packets of 233 bytes");
        for (size_t i = 0; i < n; ++i) {
            std::vector<uint8_t> part(d.begin() + long(i * 233), d.begin() + long(std::min(d.size(), (i + 1) * 233)));
            uint32_t seq;
            // The packet number of interior and last packets counts from the first packet as 0
            // (inferred: the table says "counts up from zero").
            if (n == 1) seq = seq_field(true, true, int(part.size()), 0);
            else if (i == 0) seq = 1u << 15;
            else seq = seq_field(i + 1 == n, false, int(part.size()), int(i));
            pk.push_back(packet_bits(part, 233, seq));
        }
    }
    int npk = int(get(a, "packets", 1, 24, 0));
    if (!npk) {
        for (int c : {3, 6, 12, 24})
            if (c >= int(pk.size())) { npk = c; break; }
    }
    if (!(npk == 3 || npk == 6 || npk == 12 || npk == 24)) throw Refused("packets=3, 6, 12 or 24 (NumPKTs, 13.6)");
    if (int(pk.size()) > npk) throw Refused("more packets than packets=" + std::to_string(npk));
    if (!a.packets.empty() && int(pk.size()) != npk) throw Refused("give one packet= per packet (" + std::to_string(npk) + ")");
    for (size_t i = 0, n = pk.size(); int(pk.size()) < npk; ++i) pk.push_back(pk[i % n]);
    extra = ", \"ftcount\": " + std::to_string(ft) + ", \"num_packets\": " + std::to_string(npk) +
            ", \"coded_block\": " + std::to_string(block) + ", \"rotation\": " + std::to_string(rot) + ", \"packets\": [";
    for (size_t i = 0; i < pk.size(); ++i) extra += (i ? ", " : "") + packet_json(pk[i], 233);
    extra += "]";
    return bw2_burst(pk, ft, block, rot);
}

Syms burst_bw3(Args& a, std::string& extra) {
    const int n = int(get(a, "n", 1, 4096, 0, true));
    Interleaver il{};
    std::string source;
    if (!bw3_tx_interleaver(n, il, source))
        throw Refused("n=" + std::to_string(n) + ": its BW3 interleaver is not determinable here (n = 64, 128, 256, 480 or 512)");
    if (has(a, "block") && has(a, "ftcount")) throw Refused("give block= or ftcount=, not both");
    const int block = has(a, "ftcount") ? int(get(a, "ftcount", 0, 0xFFFF, 0) % 2) : int(get(a, "block", 0, 1, 0));
    std::string vn = gets(a, "variant", "ed1");
    if (vn != "ed1" && vn != "t9file") throw Refused("variant=ed1 or t9file");
    const Bw3Variant& v = vn == "ed1" ? BW3_ED1 : BW3_T9F;
    std::vector<uint8_t> d = datagram(a);
    if (d.empty()) throw Refused("BW3 needs text= or hex=");
    if (int(d.size()) > n) throw Refused("the data is longer than n=" + std::to_string(n) + " bytes");
    uint32_t seq = has(a, "seq") ? uint32_t(get(a, "seq", 0, 0x1FFFF, 0)) : seq_field(true, true, int(d.size()), 0);
    Bits info = packet_bits(d, size_t(n), seq);
    put_bits(info, uint32_t(get(a, "control", 0, 255, 0)), 8);
    extra = ", \"n\": " + std::to_string(n) + ", \"coded_block\": " + std::to_string(block) + ", \"variant\": \"" + vn +
            "\", \"interleaver\": \"" + std::to_string(il.R) + "x" + std::to_string(il.C) + ", fetch column delta " +
            std::to_string(il.dicf) + "\", \"interleaver_source\": \"" + source + "\", \"packet\": " + packet_json(info, size_t(n)) +
            ", \"control\": " + std::to_string(bits_value(&info[8 * size_t(n) + 17], 8));
    return bw3_burst(info, n, block, il, v);
}

// ---- output --------------------------------------------------------------------------------

// SHA-256 (FIPS 180-4), for the JSON line, as gale-tx reports it.
std::string sha256_hex(const std::vector<uint8_t>& m) {
    static const uint32_t K[64] = {
        0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5, 0xd807aa98,
        0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174, 0xe49b69c1, 0xefbe4786,
        0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da, 0x983e5152, 0xa831c66d, 0xb00327c8,
        0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967, 0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13,
        0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85, 0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819,
        0xd6990624, 0xf40e3585, 0x106aa070, 0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a,
        0x5b9cca4f, 0x682e6ff3, 0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7,
        0xc67178f2};
    uint32_t h[8] = {0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19};
    std::vector<uint8_t> d = m;
    uint64_t bits = uint64_t(m.size()) * 8;
    d.push_back(0x80);
    while (d.size() % 64 != 56) d.push_back(0);
    for (int i = 7; i >= 0; --i) d.push_back(uint8_t(bits >> (8 * i)));
    auto rotr = [](uint32_t x, int r) { return (x >> r) | (x << (32 - r)); };
    for (size_t o = 0; o < d.size(); o += 64) {
        uint32_t w[64];
        for (int i = 0; i < 16; ++i)
            w[i] = uint32_t(d[o + 4 * i]) << 24 | uint32_t(d[o + 4 * i + 1]) << 16 | uint32_t(d[o + 4 * i + 2]) << 8 | d[o + 4 * i + 3];
        for (int i = 16; i < 64; ++i) {
            uint32_t s0 = rotr(w[i - 15], 7) ^ rotr(w[i - 15], 18) ^ (w[i - 15] >> 3);
            uint32_t s1 = rotr(w[i - 2], 17) ^ rotr(w[i - 2], 19) ^ (w[i - 2] >> 10);
            w[i] = w[i - 16] + s0 + w[i - 7] + s1;
        }
        uint32_t A = h[0], B = h[1], C = h[2], D = h[3], E = h[4], F = h[5], G = h[6], H = h[7];
        for (int i = 0; i < 64; ++i) {
            uint32_t t1 = H + (rotr(E, 6) ^ rotr(E, 11) ^ rotr(E, 25)) + ((E & F) ^ (~E & G)) + K[i] + w[i];
            uint32_t t2 = (rotr(A, 2) ^ rotr(A, 13) ^ rotr(A, 22)) + ((A & B) ^ (A & C) ^ (B & C));
            H = G; G = F; F = E; E = D + t1; D = C; C = B; B = A; A = t1 + t2;
        }
        h[0] += A; h[1] += B; h[2] += C; h[3] += D; h[4] += E; h[5] += F; h[6] += G; h[7] += H;
    }
    char out[65];
    for (int i = 0; i < 8; ++i) std::snprintf(out + 8 * i, 9, "%08x", h[i]);
    return std::string(out, 64);
}

void le(std::vector<uint8_t>& v, uint32_t x, int n) {
    for (int i = 0; i < n; ++i) v.push_back(uint8_t(x >> (8 * i)));
}

// 8000 Hz mono 16-bit PCM, written beside the target and renamed into place.
std::vector<uint8_t> wav_bytes(const std::vector<int16_t>& pcm) {
    std::vector<uint8_t> v;
    const uint32_t data = uint32_t(pcm.size() * 2);
    v.insert(v.end(), {'R', 'I', 'F', 'F'});
    le(v, 36 + data, 4);
    v.insert(v.end(), {'W', 'A', 'V', 'E', 'f', 'm', 't', ' '});
    le(v, 16, 4); le(v, 1, 2); le(v, 1, 2); le(v, RATE, 4); le(v, RATE * 2, 4); le(v, 2, 2); le(v, 16, 2);
    v.insert(v.end(), {'d', 'a', 't', 'a'});
    le(v, data, 4);
    for (int16_t s : pcm) le(v, uint16_t(s), 2);
    return v;
}

std::string jq(const std::string& s) {  // a JSON string
    std::string o = "\"";
    for (char c : s) {
        if (c == '"' || c == '\\') { o += '\\'; o += c; }
        else if (uint8_t(c) < 0x20) { char b[8]; std::snprintf(b, sizeof b, "\\u%04x", c); o += b; }
        else o += c;
    }
    return o + "\"";
}

std::string bitstr(const Bits& b) {
    std::string s;
    for (uint8_t x : b) s += char('0' + x);
    return s;
}

const char* USAGE =
    "usage: ale3g-gen BW0|BW1|BW2|BW3|BW5 [KEY=VALUE ...] [--out BURST.wav] [--level-dbfs -6] [--lead-ms 200] [--no-tlc]\n"
    "                 [--tail-ms 200] [--symbols]   (the keys: see the head of src/ale3g_gen.cpp)\n";

int run(int argc, char** argv) {
    Args a;
    for (int i = 1; i < argc; ++i) {
        std::string s = argv[i];
        auto val = [&]() -> std::string {
            if (i + 1 >= argc) throw Refused(s + " needs a value");
            return argv[++i];
        };
        if (s == "--out") a.out = val();
        else if (s == "--level-dbfs") a.level_dbfs = numf(val(), s);
        else if (s == "--lead-ms") a.lead_ms = numf(val(), s);
        else if (s == "--tail-ms") a.tail_ms = numf(val(), s);
        else if (s == "--symbols") a.symbols = true;
        else if (s == "--no-tlc") a.no_tlc = true;
        else if (s == "-h" || s == "--help") { std::fputs(USAGE, stdout); return 0; }
        else if (s.size() > 1 && s[0] == '-') throw Refused("unknown option " + s);
        else if (a.type.empty() && s.find('=') == std::string::npos) a.type = s;
        else {
            size_t e = s.find('=');
            if (e == std::string::npos || e == 0) throw Refused("expected KEY=VALUE, got " + s);
            std::string k = s.substr(0, e);
            if (k == "packet") a.packets.push_back(s.substr(e + 1));
            else if (a.kv.count(k)) throw Refused(k + "= given twice");
            else a.kv[k] = s.substr(e + 1);
        }
    }
    if (a.type.empty()) throw Refused("no burst type");
    if (a.no_tlc && a.type != "BW0") throw Refused("--no-tlc requires BW0");
    if (a.out.empty() && !a.symbols) throw Refused("give --out or --symbols");
    if (a.level_dbfs < -60 || a.level_dbfs > 0) throw Refused("--level-dbfs is outside -60..0");
    if (a.lead_ms < 10 || a.lead_ms > 60000 || a.tail_ms < 10 || a.tail_ms > 60000)
        throw Refused("--lead-ms and --tail-ms must be 10..60000 (the pulse rings 3.3 ms either side)");

    Syms s;
    Bits pdu;
    std::string extra;
    if (a.type == "BW5") { pdu = pdu_bw5(a); s = walsh64_burst(pdu, SPEC_BW5); }
    else if (a.type == "BW1") { pdu = pdu_bw1(a); s = walsh64_burst(pdu, SPEC_BW1); }
    else if (a.type == "BW0") { pdu = pdu_bw0(a); s = burst_bw0(a, pdu); }
    else if (a.type == "BW2") s = burst_bw2(a, extra);
    else if (a.type == "BW3") s = burst_bw3(a, extra);
    else if (a.type == "BW4") throw Refused("BW4 is not generated: the T9 BW4 bursts do not follow Edition 1's BW4 PN (docs/ale3g.md)");
    else if (a.type == "BW6") throw Refused("BW6 is not in Edition 1: nothing defines its coding");
    else throw Refused("unknown burst type " + a.type);
    for (auto& [k, v] : a.kv)
        if (!a.used.count(k)) throw Refused("key " + k + "= does not apply to " + a.type);
    if (s.empty()) throw Refused("the arguments do not make a burst");

    std::string json = "{";
    double seconds = double(s.size()) / BAUD;
    if (!a.out.empty()) {
        std::vector<double> y = modulate(s, RATE);
        double peak = 0;
        for (double v : y) peak = std::max(peak, std::fabs(v));
        const double g = std::pow(10.0, a.level_dbfs / 20) / peak;
        const long lead = long(std::lround(a.lead_ms * RATE / 1000)) - modulate_lead(RATE);
        const long tail = long(std::lround(a.tail_ms * RATE / 1000));
        std::vector<int16_t> pcm(size_t(lead), 0);
        for (double v : y) pcm.push_back(int16_t(std::clamp(std::lround(v * g * 32767), -32768L, 32767L)));
        pcm.insert(pcm.end(), size_t(tail), 0);
        std::vector<uint8_t> w = wav_bytes(pcm);
        std::string tmp = a.out + ".part";
        FILE* f = std::fopen(tmp.c_str(), "wb");
        if (!f) throw std::runtime_error("cannot write " + tmp + ": " + std::strerror(errno));
        bool ok = std::fwrite(w.data(), 1, w.size(), f) == w.size();
        ok = std::fclose(f) == 0 && ok;
        if (!ok || std::rename(tmp.c_str(), a.out.c_str())) {
            std::remove(tmp.c_str());
            throw std::runtime_error("cannot write " + a.out);
        }
        seconds = double(pcm.size()) / RATE;
        char b[96];
        std::snprintf(b, sizeof b, ", \"seconds\": %.3f, \"start_s\": %.3f", seconds, a.lead_ms / 1000);
        json += "\"out\": " + jq(a.out) + ", \"mode\": \"" + a.type + "\", \"symbols_n\": " + std::to_string(s.size()) + b +
                ", \"sha256\": \"" + sha256_hex(w) + "\"";
    } else {
        json += "\"mode\": \"" + a.type + "\", \"symbols_n\": " + std::to_string(s.size());
    }
    if (!pdu.empty()) json += ", \"bits\": \"" + bitstr(pdu) + "\"";
    json += extra;
    if (a.symbols) {
        std::string t;
        for (uint8_t x : s) t += char('0' + x);
        json += ", \"symbols\": \"" + t + "\"";
    }
    std::printf("%s}\n", json.c_str());
    return 0;
}

}  // namespace

int main(int argc, char** argv) {
    try {
        return run(argc, argv);
    } catch (const Refused& e) {
        std::fprintf(stderr, "ale3g-gen: %s\n%s", e.what(), USAGE);
        return 2;
    } catch (const std::exception& e) {
        std::fprintf(stderr, "ale3g-gen: %s\n", e.what());
        return 1;
    }
}
