// SPDX-License-Identifier: GPL-3.0-or-later
//
// ale-link: a 2G ALE link controller (MIL-STD-188-141 Appendix A) on audio in and audio out.
// It calls a station, answers calls to its own address, completes the three-way handshake
// with LQA, keeps the linked state with its wait-for-activity timer, and ends links with
// TWAS. No radio control: the audio goes to and from whatever stands in for the radio.
// docs/ale-link.md describes it; the protocol is src/ale_link.h.
//
//   ale-link --self ADDR [--control IPv4:PORT] [--rate 8000|48000] [OPTIONS] < rx.raw > tx.raw
//
// Audio: raw s16le mono. Receive audio is read from stdin continuously. Transmit audio is
// written to stdout only while transmitting, and nothing between transmissions, so whatever
// reads it sees a transmission as the span in which audio arrives (as with m110_lan's
// --tx-out -). A frame is rendered whole before it is keyed and written in one go: when
// stdout is a pipe it is grown to hold a whole frame (up to the system's pipe-max-size), so
// that a stall of this process while it transmits cannot leave a gap in the audio. The end
// of a transmission is the pipe's content at the last write, played out at the audio rate.
//
// Control: a TCP server (default 127.0.0.1:4790). One line per message, either way:
//   LINK LIST [SCAN MS] [TWAS | AMD TEXT]  comma-separated individual addresses or
//     A.5.2.4.7-.8 selectors. TWAS ends the AllCall or the slotted ACK.
//   LINK ADDR [SCAN MS] [AMD TEXT]  ask for a link to ADDR; SCAN: ADDR may be scanning, so the call
//                         opens with a scanning call MS long (Tsc, MIL-STD-188-141B A.5.5.3.1; at most
//                         Ts max, 50 s) and waits Twr + Tt for the response; AMD: a message in the call
//   RELEASE ADDR          end the link to ADDR (a TWAS frame)
//   ACTIVITY ADDR [MS]    traffic with ADDR: restart Twa, optionally with a longer preset
//   SPECTRUM ON|OFF       subscribe to this channel’s audio spectrum on this connection
//   STATUS                answered by one STATUS line
//   HOLD                  the station's modem wants the radio: answered HELD once nothing of
//                         ours is on the air, no handshake of ours is under way and the
//                         channel is clear (no level over the floor, no frame arriving); until
//                         UNHOLD (or the client goes) no frame goes out and no call is answered
//   UNHOLD                the modem's audio has left the air: the hold ends
//   TXDONE N [end=S]      (--tx-dir) frame N was keyed and its key has ended; end: the player's start
//                         plus the frame's length, in Unix seconds (gale-key's played_end), taken as the
//                         frame's end in place of the moment TXDONE arrives
//   TXFAIL N REASON       (--tx-dir) frame N was not keyed: its handshake fails
// and, to every client:
//   LINKED ADDR caller|called rx=BER/SINAD tx=BER/SINAD   (rx: our measurement of ADDR;
//                                                          tx: ADDR's of us; 31 = none)
//          and, as the caller: reply=MS twr=MS unmeasured=TERM,...  where ADDR's response
//          started, MS after our call left the air; Twr; and the terms not in it, as named in
//          docs/ale-link.md, "The reply's start" (rx_path, tx_tail; decoder_refine when the
//          first word needed Golay corrections; first_word_lost when it was not the response's first)
//   FAILED ADDR REASON    a link asked for could not be made, or a handshake failed
//   UNLINKED ADDR REASON  a link ended
//   CALLED ADDR to=SELF end=S  an individual call from ADDR to our own address SELF, being answered; S: its
//                         end as decoded here (its last valid word's decode), on the wall clock in Unix seconds
//   AMD ADDR TEXT         an AMD message from ADDR
//   ERROR TEXT            a command not understood
// and, to a client that sent HOLD:
//   HELD                  the hold is granted
// and, with --tx-dir, to every client:
//   TX N STATE PEER FILE MS at=S  frame N (STATE calling, acknowledging, responding or terminating,
//                         to PEER) is the WAV FILE, MS long: key it, then answer TXDONE or TXFAIL; S: when
//                         it was announced, on the wall clock in Unix seconds
//
// Options:
//   --rate HZ          audio sample rate, 8000 or 48000 (default 48000)
//   --amplitude N      transmit peak, s16 (default 9900: RMS 7000/32768 of full scale)
//   --offsets LIST     frequency offsets to search, Hz (default 0)
//   --soft             soft decisions in the decoder (ale-rx --soft)
//   --max-fec N        Golay corrections allowed per word (default 3)
//   --twr-ms MS        wait for reply (default 1306.7, 10 Tw)
//   --tt-ms MS         tune time Tt a scanning call adds to its wait (Twrt; default 1045.3, 8 Tw)
//   --twt-ms MS        listen before transmit (default 2000)
//   --twa-ms MS        wait for activity while linked, 0 off (default 30000)
//   --tries N          calls without a response before a link attempt fails (default 2)
//   --retry-jitter-ms MS  a repeated call waits a random 0 to MS more (default 2000)
//   --busy-max-ms MS   a call that finds the channel busy this long fails (default 60000)
//   --busy-db DB       level over the noise floor that marks the channel busy, 0 off (default 4)
//   --out-latency-ms MS  audio held after our stdout pipe (the sound card's buffer, or the test
//                      relay's 20 ms): a transmission ends this long after the pipe has drained
//                      (default 30)
//   --lqa-poll         enable individual POLL and request LQA in its response
//   --no-lqa           no CMD LQA in calls and acknowledgments
//   --no-phase         replies start when ready, not at the received word phase
//   --tx-dir DIR       each frame is written whole as a WAV in DIR and announced (TX), never to
//                      stdout: the station controller keys it, and its key's end (TXDONE) is the
//                      frame's end for every timer (docs/station-controller.md, "ALE link control")
//   --tx-wait-ms MS    with --tx-dir: a frame with no TXDONE or TXFAIL this long after its own
//                      length is taken as not keyed (default 30000)
//   -v                 log every word decoded

#include <charconv>
#include "ale_link.h"
#include "ale_receiver.h"
#include "Codec/ale_decoder.h"

#include <arpa/inet.h>
#include <fcntl.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <poll.h>
#include <signal.h>
#include <sys/ioctl.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <unistd.h>

#include <cctype>
#include <cmath>
#include <fstream>
#include <cerrno>
#include <chrono>
#include <cstdarg>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <iomanip>
#include <map>
#include <set>
#include <sstream>
#include <string>
#include <vector>

namespace al = gale::alelink;

namespace {

volatile sig_atomic_t g_stop = 0;
void on_signal(int) { g_stop = 1; }

double mono_ms() {
    return std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now().time_since_epoch()).count();
}
double wall_s() {
    return std::chrono::duration<double>(std::chrono::system_clock::now().time_since_epoch()).count();
}

void logf(const char* fmt, ...) {
    va_list ap;
    va_start(ap, fmt);
    std::fprintf(stderr, "ale-link: %.3f ", wall_s());
    std::vfprintf(stderr, fmt, ap);
    std::fputc('\n', stderr);
    va_end(ap);
}

[[noreturn]] void die(const char* fmt, ...) {
    va_list ap;
    va_start(ap, fmt);
    std::fprintf(stderr, "ale-link: ");
    std::vfprintf(stderr, fmt, ap);
    std::fputc('\n', stderr);
    va_end(ap);
    std::exit(2);
}

std::optional<unsigned> aqc_resource(std::string_view text) {
    if (text.empty() || text.size() > 2) return std::nullopt;
    unsigned value = 0;
    for (char digit : text) {
        if (digit < '0' || digit > '9') return std::nullopt;
        value = 10 * value + unsigned(digit - '0');
    }
    if (!al::aqc::valid_resource(value)) return std::nullopt;
    return value;
}

void usage() {
    std::fprintf(stderr,
                 "usage: ale-link --self ADDR [--control IPv4:PORT] [--rate 8000|48000] [--amplitude N]\n"
                 "                [--channel-hz HZ] [--offsets LIST] [--soft] [--max-fec N] [--twr-ms MS] [--tt-ms MS] [--twt-ms MS]\n"
                 "                [--twa-ms MS] [--tries N] [--retry-jitter-ms MS] [--busy-max-ms MS]\n"
                 "                [--busy-db DB] [--out-latency-ms MS] [--no-lqa|--lqa-poll]\n"
                 "                [--ignore-allcall] [--ignore-anycall]\n"
                 "                [--aqc-resource N]... [--no-phase] [--tx-dir DIR [--tx-wait-ms MS]] [-v]\n"
                 "2G ALE link controller on raw s16le audio: receive on stdin, transmit on stdout\n"
                 "(docs/ale-link.md).\n");
}

struct Client {
    int fd = -1;
    std::string in, out;
    bool dead = false;
    bool local_tx = false;
};

std::string lqa_text(const al::Lqa& q) { return std::to_string(q.ber) + "/" + std::to_string(q.sinad); }

// A frame as a WAV file: RIFF, PCM, mono, 16-bit, at rate. Written to a temporary name and
// renamed, so whoever is told of it reads it whole. False when it cannot be written.
bool write_wav(const std::string& path, const std::vector<int16_t>& x, unsigned rate) {
    const std::string tmp = path + ".part";
    {
        std::ofstream f(tmp, std::ios::binary | std::ios::trunc);
        if (!f) return false;
        auto u32 = [&](uint32_t v) { for (int i = 0; i < 4; ++i) f.put(char((v >> (8 * i)) & 0xFF)); };
        auto u16 = [&](uint16_t v) { f.put(char(v & 0xFF)); f.put(char(v >> 8)); };
        const uint32_t data = uint32_t(x.size() * 2);
        f.write("RIFF", 4); u32(36 + data); f.write("WAVE", 4);
        f.write("fmt ", 4); u32(16); u16(1); u16(1); u32(rate); u32(rate * 2); u16(2); u16(16);
        f.write("data", 4); u32(data);
        for (int16_t v : x) u16(uint16_t(v));
        if (!f.good()) return false;
    }
    if (std::rename(tmp.c_str(), path.c_str()) != 0) {
        std::remove(tmp.c_str());
        return false;
    }
    return true;
}

}  // namespace

int main(int argc, char** argv) {
    al::Config cfg;
    std::string control = "127.0.0.1:4790";
    unsigned channel_hz = 0;
    unsigned rate = 48000, max_fec = 3;
    double amplitude = 9900, busy_db = 4, out_latency_ms = 30, tx_wait_ms = 30000;
    std::string tx_dir;
    std::vector<double> offsets = {0};
    bool verbose = false;
    auto num = [&](int& i, double lo, double hi) {
        if (i + 1 >= argc) die("%s needs a value", argv[i]);
        char* end = nullptr;
        const double v = std::strtod(argv[++i], &end);
        if (*end || v < lo || v > hi) die("%s must be %g to %g", argv[i - 1], lo, hi);
        return v;
    };
    for (int i = 1; i < argc; ++i) {
        const std::string a = argv[i];
        if (a == "--self" && i + 1 < argc) cfg.self = argv[++i];
        else if (a == "--control" && i + 1 < argc) control = argv[++i];
        else if (a == "--channel-hz") {
            const double hz = num(i, 1, 4294967295.0);
            if (!std::isfinite(hz) || hz != std::floor(hz)) die("--channel-hz needs whole Hz");
            channel_hz = unsigned(hz);
        }
        else if (a == "--rate") rate = unsigned(num(i, 8000, 48000));
        else if (a == "--amplitude") amplitude = num(i, 1, 32767);
        else if (a == "--offsets" && i + 1 < argc) {
            if (!gale::parse_offsets(argv[++i], offsets)) die("--offsets: comma-separated Hz, each within 1500");
        } else if (a == "--soft") ale::ALEDecoder::set_soft_combining(true);
        else if (a == "--max-fec") max_fec = unsigned(num(i, 0, 24));
        else if (a == "--twr-ms") cfg.twr_ms = num(i, 1, 600000);
        else if (a == "--tt-ms") cfg.tt_ms = num(i, 0, 60000);
        else if (a == "--twt-ms") cfg.twt_ms = num(i, 0, 600000);
        else if (a == "--retry-jitter-ms") cfg.retry_jitter_ms = num(i, 0, 600000);
        else if (a == "--twa-ms") cfg.twa_ms = num(i, 0, 86400000);
        else if (a == "--tries") cfg.call_tries = unsigned(num(i, 1, 100));
        else if (a == "--busy-max-ms") cfg.busy_max_ms = num(i, 0, 86400000);
        else if (a == "--busy-db") busy_db = num(i, 0, 60);
        else if (a == "--out-latency-ms") out_latency_ms = num(i, 0, 10000);
        else if (a == "--tx-dir" && i + 1 < argc) tx_dir = argv[++i];
        else if (a == "--tx-wait-ms") tx_wait_ms = num(i, 1000, 600000);
        else if (a == "--aqc-resource") {
            const auto resource = i + 1 < argc ? aqc_resource(argv[++i]) : std::nullopt;
            if (!resource) die("--aqc-resource requires a defined Appendix A resource code");
            if (!cfg.aqc_enabled) cfg.aqc_resources = 0;
            cfg.aqc_enabled = true;
            cfg.aqc_resources |= 1u << *resource;
        } else if (a == "--no-lqa") cfg.lqa = false;
        else if (a == "--ignore-allcall") cfg.accept_all = false;
        else if (a == "--ignore-anycall") cfg.accept_any = false;
        else if (a == "--lqa-poll") cfg.poll_lqa = true;
        else if (a == "--no-phase") cfg.phase = false;
        else if (a == "-v") verbose = true;
        else if (a == "-h" || a == "--help") {
            usage();
            return 0;
        } else {
            usage();
            return 2;
        }
    }
    if (!al::valid_address(cfg.self)) die("--self: 1 to 15 characters, A-Z 0-9 ? (A.5.2.4.4)");
    if (cfg.aqc_enabled && !al::aqc::make_address(al::aqc::Type::tis, cfg.self, 0, 0))
        die("--self must be a valid 1 to 6 character address for AQC");
    if (rate != 8000 && rate != 48000) die("--rate: 8000 or 48000");

    // Control socket.
    sockaddr_in sa{};
    {
        const auto colon = control.rfind(':');
        if (colon == std::string::npos) die("--control: want IPv4:PORT");
        sa.sin_family = AF_INET;
        sa.sin_port = htons(uint16_t(std::atoi(control.c_str() + colon + 1)));
        if (inet_pton(AF_INET, control.substr(0, colon).c_str(), &sa.sin_addr) != 1) die("--control: want IPv4:PORT");
    }
    const int lfd = socket(AF_INET, SOCK_STREAM | SOCK_NONBLOCK | SOCK_CLOEXEC, 0);
    int one = 1;
    setsockopt(lfd, SOL_SOCKET, SO_REUSEADDR, &one, sizeof one);
    if (bind(lfd, (sockaddr*)&sa, sizeof sa) < 0) die("bind %s: %s", control.c_str(), std::strerror(errno));
    if (listen(lfd, 8) < 0) die("listen: %s", std::strerror(errno));

    // Audio.
    fcntl(0, F_SETFL, fcntl(0, F_GETFL) | O_NONBLOCK);
    fcntl(1, F_SETFL, fcntl(1, F_GETFL) | O_NONBLOCK);
    struct stat st {};
    int pipe_bytes = -1;
    if (fstat(1, &st) == 0 && S_ISFIFO(st.st_mode)) {
        // Room for a whole frame, so that the audio of one is written before it is on the air:
        // a frame of the longest AMD is about 13 s (1.3 MB at 48 kHz); a call, a response or an
        // acknowledgment with LQA is 1.57 s (150 kB). The kernel caps it at pipe-max-size.
        for (int want = 4 << 20; want >= 4096; want /= 2)
            if ((pipe_bytes = fcntl(1, F_SETPIPE_SZ, want)) > 0) break;
    }

    struct sigaction sig {};
    sig.sa_handler = on_signal;
    sigaction(SIGINT, &sig, nullptr);
    sigaction(SIGTERM, &sig, nullptr);
    signal(SIGPIPE, SIG_IGN);

    const double t_start = mono_ms();
    al::Decimator dec(rate / 8000);
    cfg.rx_lag_ms = dec.delay_ms();
    al::Controller ctl(cfg, t_start);
    double now = t_start;
    uint64_t words_rx = 0, frames_tx = 0;
    al::Rx rx(offsets, max_fec, [&](const al::RxWord& w) {
        ++words_rx;
        if (verbose)
            logf("word %s %s%s fec %u votes %u sinad %.1f offset %.0f", ale::WordParser::word_type_name(w.type),
                 (w.aqc ? std::string("[AQC]") : al::payload_chars(w.payload)).c_str(), w.valid ? "" : " (not valid)", w.fec, w.unanimous, w.sinad_db,
                 w.offset_hz);
        ctl.on_word(w, w.t_end);
    }, cfg.aqc_enabled);
    al::Level level(busy_db);
    ctl.diagnostic = [&](const std::string& line, bool include_level) {
        if (include_level) logf("%s %s", line.c_str(), level.readings().c_str());
        else logf("%s", line.c_str());
    };
    double hold_start = 0;

    logf("self %s, control %s, audio %u Hz, peak %.0f; Twr %.1f ms, Twt %.0f ms, Twa %.0f ms, %u tries, LQA %s, "
         "word phase %s, busy at %.1f dB over the floor",
         cfg.self.c_str(), control.c_str(), rate, amplitude, cfg.twr_ms, cfg.twt_ms, cfg.twa_ms, cfg.call_tries,
         cfg.lqa ? "on" : "off", cfg.phase ? "kept" : "not kept", busy_db);
    if (!tx_dir.empty()) {
        struct stat ds {};
        if (stat(tx_dir.c_str(), &ds) != 0 || !S_ISDIR(ds.st_mode)) die("--tx-dir: %s is not a directory", tx_dir.c_str());
    }
    if (pipe_bytes > 0 && tx_dir.empty())
        logf("audio out: a pipe of %d bytes, %.2f s of audio", pipe_bytes, pipe_bytes / 2.0 / rate);

    std::map<int, Client> clients;
    std::set<int> holders;  // clients holding the radio for the station's modem (HOLD)
    std::vector<uint8_t> inbuf;
    std::vector<int16_t> in16, d8;
    std::vector<uint8_t> txbuf;
    size_t txoff = 0;
    double tx_phase = 0;
    bool tx_draining = false;   // all written; waiting for it to leave the air
    double tx_end_at = 0;
    bool eof = false;
    // --tx-dir: the frame handed to the station controller and not yet answered.
    unsigned long tx_seq = 0, tx_waiting = 0;
    double tx_wait_until = 0;
    std::string tx_file;

    auto broadcast = [&](const std::string& line) {
        for (auto& [fd, c] : clients) c.out += line + "\n";
    };

    // The analyser calls back synchronously at its own cadence. Format once
    // and skip rows for lagging clients so display traffic stays bounded.
    std::set<int> subscribers;
    auto spectrum = [&](const float* bins, size_t count, float hz_per_bin) {
        std::ostringstream row;
        row << "SPECTRUM channel_hz=" << channel_hz << " at=" << std::fixed << std::setprecision(3)
            << wall_s() << " unit=dBFS count=" << count << " hz_per_bin=" << std::setprecision(6)
            << hz_per_bin << " bins=" << std::setprecision(1);
        for (size_t i = 0; i < count; ++i) row << (i ? "," : "") << bins[i];
        row << '\n';
        const auto line = row.str();
        for (int fd : subscribers) {
            auto& out = clients.at(fd).out;
            if (out.size() < 16384) out += line;
        }
    };
    auto unsubscribe = [&](int fd) {
        if (subscribers.erase(fd) && subscribers.empty()) rx.set_spectrum_callback(nullptr);
    };

    auto handle_events = [&]() {
        for (auto& e : ctl.take_events()) {
            switch (e.kind) {
                case al::Event::LINKED: {
                    std::string reply;
                    const auto lk = ctl.links().find(e.peer);
                    if (e.caller && lk != ctl.links().end() && lk->second.reply) {
                        const al::ReplyStart& r = *lk->second.reply;
                        char b[160];
                        // early: the most the start can read early, or unbounded when the call's end was
                        // the key's (tx_tail).
                        char early[32];
                        if (r.call_end_played) std::snprintf(early, sizeof early, "%.1f", al::DECODE_EARLY_MS);
                        else std::snprintf(early, sizeof early, "unbounded");
                        std::snprintf(b, sizeof b, " reply=%.1f twr=%.1f early=%s unmeasured=rx_path,%s%s%s", r.ms,
                                      cfg.twr_ms, early, r.call_end_played ? "tx_start" : "tx_tail",
                                      r.fec ? ",decoder_refine" : "", r.first_lost ? ",first_word_lost" : "");
                        reply = std::string(b) + " tune=" + std::to_string(r.tune_ms);
                        logf("reply start from %s: %.1f ms after our call's end: its first word decoded at +%.1f ms, "
                             "less Trw %.0f ms and the known lag %.1f ms (decimator %.1f ms, demodulator %.0f ms; the "
                             "word took %u Golay corrections); Twr %.1f ms; the call's end %s; not in it: the receive "
                             "path%s%s",
                             e.peer.c_str(), r.ms, r.decoded_ms, al::TRW, r.lag_ms, cfg.rx_lag_ms,
                             r.fec ? 0.0 : al::DEMOD_COMMIT_MS, r.fec, cfg.twr_ms,
                             r.call_end_played ? "its player's start plus its length (reads late by the player's start-up)"
                                               : "the key's end (reads early by the key's tail, not bounded)",
                             r.fec ? ", the demodulator's lag on a corrected word" : "",
                             r.first_lost ? ", and the response's first word was not decoded (late by Trw a word)" : "");
                    }
                    if (lk != ctl.links().end() && lk->second.broadcast) reply += " call=allcall";
                    if (lk != ctl.links().end() && lk->second.aqc)
                        reply += " aqc_resource=" + std::to_string(lk->second.aqc_resource);
                    logf("LINKED %s %s rx=%s tx=%s%s", e.peer.c_str(), e.text.c_str(), lqa_text(e.rx).c_str(),
                         lqa_text(e.tx).c_str(), reply.c_str());
                    broadcast("LINKED " + e.peer + " " + e.text + " rx=" + lqa_text(e.rx) + " tx=" + lqa_text(e.tx) + reply);
                    break;
                }
                case al::Event::CHANNEL_REFUSED:
                    logf("CHANNEL_REFUSED %s", e.text.c_str());
                    break;
                case al::Event::CHANNEL_OFFER:
                    logf("CHANNEL_OFFER peer_length=%zu", e.peer.size());
                    broadcast("CHANNEL_OFFER " + e.peer + " " + e.text);
                    break;
                case al::Event::POLLED: {
                    const std::string report = "POLLED " + e.peer + " " + e.text +
                        " rx=" + lqa_text(e.rx) + " tx=" + lqa_text(e.tx);
                    logf("%s", report.c_str());
                    broadcast(report);
                    break;
                }
                case al::Event::FAILED:
                case al::Event::UNLINKED:
                case al::Event::SILENT:
                case al::Event::AMD:
                case al::Event::CHANNEL_RESULT:
                    if (e.kind == al::Event::CHANNEL_RESULT)
                        logf("CHANNEL_RESULT peer_length=%zu %s", e.peer.size(), e.text.c_str());
                    else
                        logf("%s %s %s", al::kind_name(e.kind), e.peer.c_str(), e.text.c_str());
                    broadcast(std::string(al::kind_name(e.kind)) + " " + e.peer + " " + e.text);
                    break;
                case al::Event::CALLED: {
                    // end: the call's end as decoded here (e.t, on the monotonic clock), on the wall clock, so
                    // the station controller can time its answer from it (docs/ale-link.md, "The answer's timing").
                    const double ago = mono_ms() - e.t;
                    char end[48];
                    std::snprintf(end, sizeof end, " end=%.3f", wall_s() - ago / 1000.0);
                    logf("CALLED %s %s (its end decoded %.1f ms ago)", e.peer.c_str(), e.text.c_str(), ago);
                    broadcast("CALLED " + e.peer + " to=" + cfg.self + end);
                    break;
                }
                case al::Event::FRAME: {
                    logf("frame from %s: %s", e.peer.empty() ? "-" : e.peer.c_str(), e.text.c_str());
                    // How far over the floor the far station's frame read, as the busy test compares them: a
                    // frame under --busy-db would read clear, and our own key could go over it (docs/ale-link.md,
                    // "Listen before transmit and the floor"). The far station's 110A comes from the same radio.
                    if (const auto s = level.span(e.t_from, e.t); s && !e.peer.empty()) {
                        char b[160];
                        std::snprintf(b, sizeof b, "over=%.1f level=%.1f floor=%.1f busy_db=%.1f blocks=%d at=%.3f",
                                      s->over_db, s->level_db, s->floor_db, busy_db, s->blocks,
                                      wall_s() - (mono_ms() - e.t) / 1000.0);
                        logf("level of the frame from %s: %s", e.peer.c_str(), b);
                        broadcast("LEVEL " + e.peer + " " + b);
                    }
                    break;
                }
                case al::Event::STATE:
                    logf("state %s%s%s", e.text.c_str(), e.peer.empty() ? "" : " ", e.peer.c_str());
                    break;
                case al::Event::TX_START:
                case al::Event::TX_END:
                    break;  // logged where the audio is written
                case al::Event::HELD:
                    logf("held for the modem");
                    for (int fd : holders) {
                        auto it = clients.find(fd);
                        if (it != clients.end()) it->second.out += "HELD\n";
                    }
                    break;
            }
        }
    };

    auto command = [&](Client& c, const std::string& line) {
        std::istringstream is(line);
        std::string verb, addr;
        is >> verb >> addr;
        for (auto& ch : verb) ch = char(std::toupper(ch));
        if (verb == "SPECTRUM") {
            std::string extra;
            if ((addr != "ON" && addr != "OFF") || is >> extra) {
                c.out += "ERROR SPECTRUM expects ON or OFF\n";
                return;
            }
            if (addr == "OFF") {
                unsubscribe(c.fd);
            } else {
                if (!channel_hz || (subscribers.empty() && !rx.set_spectrum_callback(spectrum))) {
                    c.out += "ERROR SPECTRUM needs --channel-hz and a zero offset\n";
                    return;
                }
                subscribers.insert(c.fd);
            }
            c.out += "OK SPECTRUM " + addr + "\n";
            return;
        }
        if (verb == "STATUS") {
            std::string links;
            for (auto& [p, l] : ctl.links()) links += (links.empty() ? "" : ",") + p + (l.caller ? "(caller)" : "(called)");
            c.out += "STATUS " + std::string(al::Controller::hs_name(ctl.state())) + " links=" +
                     (links.empty() ? "-" : links) + (ctl.held() ? " held" : ctl.hold_asked() ? " hold-asked" : "") +
                     (ctl.hold_asked() ? std::string(" wait=") +
                         (ctl.transmitting() ? "tx" : !level.observed_since(hold_start) ? "audio" :
                          level.busy(now) ? "busy" : "frame-or-handshake") : "") + "\n";
            return;
        }
        if (verb == "DIAL-CHANGED") {
            ctl.dial_changed();
            return;
        }
        if (verb == "LOCAL-TX" && (addr == "ON" || addr == "OFF")) {
            c.local_tx = addr == "ON";
            return;
        }
        if (verb == "HOLD") {
            const bool first = holders.empty();
            holders.insert(c.fd);
            if (first && !ctl.held()) logf("command HOLD%s", ctl.transmitting() ? " (waiting for our transmission)" : "");
            if (first) {
                hold_start = now;
                if (!level.observed_since(now)) ctl.set_busy(true, now);
            }
            ctl.hold(now);
            return;
        }
        if (verb == "UNHOLD") {
            holders.erase(c.fd);
            if (holders.empty() && (ctl.held() || ctl.hold_asked())) {
                logf("command UNHOLD");
                ctl.unhold(now);
            }
            return;
        }
        if (verb == "TXDONE" || verb == "TXFAIL") {
            const unsigned long n = std::strtoul(addr.c_str(), nullptr, 10);
            if (tx_dir.empty() || n == 0 || n != tx_waiting) {
                c.out += "ERROR no frame " + addr + " waits\n";
                return;
            }
            tx_waiting = 0;
            if (verb == "TXDONE") {
                // end=S: when the frame's audio had played, on the wall clock, at or before the audio's
                // end. Taken on our monotonic clock as now less its age. Missing, in the future or over
                // a minute old: the key's end (now), and the reply's start can read early (tx_tail).
                std::string kv;
                is >> kv;
                double age = -1;
                if (kv.rfind("end=", 0) == 0) {
                    char* e = nullptr;
                    const double end = std::strtod(kv.c_str() + 4, &e);
                    if (e && !*e && std::isfinite(end)) age = (wall_s() - end) * 1000.0;
                }
                if (age >= 0 && age <= 60000) {
                    logf("tx end: frame %lu keyed; its audio had played %.1f ms before TXDONE", n, age);
                    ctl.on_tx_done(now - age, true);
                } else {
                    logf("tx end: frame %lu keyed%s", n, kv.empty() ? "" : " (end= not usable: the key's end taken)");
                    ctl.on_tx_done(now);
                }
            } else {
                std::string why;
                std::getline(is, why);
                while (!why.empty() && why[0] == ' ') why.erase(0, 1);
                logf("tx not keyed: frame %lu: %s", n, why.c_str());
                ctl.on_tx_failed(now, why.empty() ? "refused" : why);
            }
            return;
        }
        const bool many = (verb == "LINK" || verb == "RELEASE") && addr.find_first_of(",@") != std::string::npos;
        if (!many && !al::valid_address(addr)) {
            c.out += "ERROR bad address '" + addr + "'\n";
            return;
        }
        if (verb == "LINK" || verb == "POLL") {
            std::string rest, amd;
            double scan_ms = 0;
            is >> rest;
            for (auto& ch : rest) ch = char(std::toupper(ch));
            if (rest == "SCAN") {
                std::string ms;
                is >> ms;
                char* end = nullptr;
                scan_ms = std::strtod(ms.c_str(), &end);
                if (ms.empty() || *end || !std::isfinite(scan_ms) || scan_ms < 0 || scan_ms > al::TS_MAX) {
                    c.out += "ERROR SCAN is 0 to 50000 ms (Ts max)\n";
                    return;
                }
                rest.clear();
                is >> rest;
                for (auto& ch : rest) ch = char(std::toupper(ch));
            }
            if (verb == "POLL" && (!rest.empty() || !cfg.poll_lqa || !cfg.lqa)) {
                c.out += "ERROR POLL requires enabled LQA polling and accepts only SCAN\n";
                return;
            }
            std::optional<unsigned> resource;
            const bool return_scan = many && rest == "TWAS";
            if (return_scan) {
                std::string extra;
                if (is >> extra) {
                    c.out += "ERROR trailing TWAS arguments\n";
                    return;
                }
            } else if (rest == "AMD") {
                std::getline(is, amd);
                if (!amd.empty() && amd[0] == ' ') amd.erase(0, 1);
            } else if (rest == "AQC") {
                std::string number, extra;
                is >> number;
                resource = aqc_resource(number);
                if (!cfg.aqc_enabled || !resource || (is >> extra)) {
                    c.out += "ERROR AQC requires an enabled resource and no trailing arguments\n";
                    return;
                }
            } else if (!rest.empty()) {
                c.out += "ERROR LINK expects SCAN, AMD or AQC\n";
                return;
            }
            if (many) {
                if (resource || !ctl.link_many(addr, now, scan_ms, amd, return_scan))
                    c.out += "ERROR invalid collective call\n";
                return;
            }
            logf("command %s %s%s%s", verb.c_str(), addr.c_str(), scan_ms > 0 ? " (scanning call)" : "", amd.empty() ? "" : " (with AMD)");
            ctl.link(addr, now, amd, scan_ms, resource.has_value(), resource.value_or(al::aqc::undeclared_resource),
                     verb == "POLL");
        } else if (verb == "CHANNEL") {
            std::string receive, transmit, rx_mode, tx_mode, extra;
            al::aqc::MeetMe channel{};
            const auto units = [](std::string_view text, std::uint32_t& value) {
                const auto end = text.data() + text.size();
                const auto result = std::from_chars(text.data(), end, value);
                return result.ec == std::errc{} && result.ptr == end &&
                       value != 0 && value <= al::aqc::frequency_mask;
            };
            if (!(is >> receive >> transmit >> rx_mode >> tx_mode) || (is >> extra) ||
                !units(receive, channel.receive_units) || !units(transmit, channel.transmit_units) ||
                (rx_mode != "USB" && rx_mode != "LSB") || (tx_mode != "USB" && tx_mode != "LSB")) {
                c.out += "ERROR CHANNEL expects PEER RX_UNITS TX_UNITS RX_MODE TX_MODE\n";
                return;
            }
            channel.receive_lsb = rx_mode == "LSB";
            channel.transmit_lsb = tx_mode == "LSB";
            if (!ctl.offer_channel(addr, channel, now))
                c.out += "ERROR CHANNEL requires an idle caller on an AQC link\n";
        } else if (verb == "CHANNEL-REPLY") {
            std::string result, extra;
            if (!(is >> result) || (is >> extra) || (result != "ACK" && result != "NAK")) {
                c.out += "ERROR CHANNEL-REPLY expects PEER ACK or NAK\n";
                return;
            }
            if (!ctl.reply_channel(addr, result == "ACK", now))
                c.out += "ERROR CHANNEL-REPLY has no pending offer from that peer\n";
        } else if (verb == "RELEASE") {
            logf("command RELEASE %s", addr.c_str());
            ctl.release(addr, now);
        } else if (verb == "ACTIVITY") {
            int ms = 0;
            std::string extra;
            is >> std::ws;
            if (!is.eof() && (!(is >> ms) || ms <= 0 || (is >> extra))) {
                c.out += "ERROR ACTIVITY expects PEER and optional positive Twa in ms\n";
                return;
            }
            ctl.activity(addr, now, ms);
        } else {
            c.out += "ERROR unknown command '" + verb + "'\n";
        }
    };

    while (!g_stop) {
        now = mono_ms();
        std::vector<pollfd> pf;
        pf.push_back({0, short(eof ? 0 : POLLIN), 0});
        pf.push_back({1, short(txoff < txbuf.size() ? POLLOUT : 0), 0});
        pf.push_back({lfd, POLLIN, 0});
        std::vector<int> ids;
        for (auto& [fd, c] : clients) {
            pf.push_back({fd, short(POLLIN | (c.out.empty() ? 0 : POLLOUT)), 0});
            ids.push_back(fd);
        }
        double wait = 20;
        if (auto d = ctl.next_deadline()) wait = std::min(wait, *d - now);
        if (tx_draining) wait = std::min(wait, tx_end_at - now);
        if (eof && txoff >= txbuf.size() && !tx_draining && !ctl.transmitting()) break;
        const int rc = poll(pf.data(), pf.size(), int(std::max(0.0, std::ceil(wait))));
        if (rc < 0 && errno != EINTR) die("poll: %s", std::strerror(errno));
        now = mono_ms();

        // Receive audio.
        if (pf[0].revents & (POLLIN | POLLHUP)) {
            uint8_t buf[16384];
            for (;;) {
                const ssize_t n = read(0, buf, sizeof buf);
                if (n > 0) {
                    inbuf.insert(inbuf.end(), buf, buf + n);
                    continue;
                }
                if (n == 0) eof = true;
                break;
            }
            const size_t ns = inbuf.size() / 2;
            in16.resize(ns);
            for (size_t i = 0; i < ns; ++i) in16[i] = int16_t(inbuf[2 * i] | inbuf[2 * i + 1] << 8);
            inbuf.erase(inbuf.begin(), inbuf.begin() + long(2 * ns));
            d8.clear();
            dec.process(in16.data(), ns, d8);
            // The last sample arrived now; earlier ones earlier, at the audio rate.
            for (size_t off = 0; off < d8.size(); off += 80) {
                const size_t n = std::min<size_t>(80, d8.size() - off);
                const double t = now - double(d8.size() - off - n) / 8.0;
                rx.push(d8.data() + off, n, t);
                level.push(d8.data() + off, n, t);
            }
            // A frame ends on the audio's time, not the clock's: a feed held upstream delivers its words late,
            // and they are still the frame's (docs/ale-link.md, "The protocol as built", "A frame's end").
            if (!d8.empty()) ctl.heard(now);
        }
        ctl.set_busy(level.busy(now) || (ctl.hold_asked() && !level.observed_since(hold_start)), now);

        // Control clients.
        if (pf[2].revents & POLLIN) {
            for (;;) {
                const int fd = accept4(lfd, nullptr, nullptr, SOCK_NONBLOCK | SOCK_CLOEXEC);
                if (fd < 0) break;
                setsockopt(fd, IPPROTO_TCP, TCP_NODELAY, &one, sizeof one);
                clients[fd].fd = fd;
                logf("control client connected");
            }
        }
        for (size_t i = 3; i < pf.size(); ++i) {
            auto it = clients.find(ids[i - 3]);
            if (it == clients.end()) continue;
            Client& c = it->second;
            if (pf[i].revents & (POLLIN | POLLHUP | POLLERR)) {
                char buf[4096];
                for (;;) {
                    const ssize_t n = recv(c.fd, buf, sizeof buf, 0);
                    if (n > 0) {
                        c.in.append(buf, size_t(n));
                        continue;
                    }
                    if (n == 0 || (errno != EAGAIN && errno != EWOULDBLOCK && errno != EINTR)) c.dead = true;
                    break;
                }
                size_t nl;
                while ((nl = c.in.find('\n')) != std::string::npos) {
                    std::string line = c.in.substr(0, nl);
                    c.in.erase(0, nl + 1);
                    if (!line.empty() && line.back() == '\r') line.pop_back();
                    if (!line.empty()) command(c, line);
                }
            }
        }

        // The protocol.
        if (tx_draining && now >= tx_end_at) {
            tx_draining = false;
            ctl.on_tx_done(tx_end_at);
            logf("tx end");
        }
        if (tx_waiting && now >= tx_wait_until) {
            logf("tx not keyed: frame %lu: no answer from the station controller", tx_waiting);
            tx_waiting = 0;
            ctl.on_tx_failed(now, "the station controller did not answer");
        }
        ctl.tick(now);
        const std::string tx_state = al::Controller::hs_name(ctl.state()), tx_peer = ctl.hs_peer();
        // Never present a slotted reply as an individual answer under the standing grant.
        std::string order_peer = tx_peer;
        if (ctl.slotted_reply()) {
            const double end = wall_s() - (mono_ms() - ctl.response_epoch()) / 1000.0;
            order_peer = "slotted/" + tx_peer + "/" + ctl.response_order() + "/" + std::to_string(end);
        }
        if (auto w = ctl.take_tx(now)) {
            const auto audio = al::modulate(*w, rate, amplitude, tx_phase);
            if (!tx_dir.empty()) {
                ++frames_tx;
                const unsigned long n = ++tx_seq;
                tx_file = tx_dir + "/ale-" + std::to_string(getpid()) + "-" + std::to_string(n) + ".wav";
                const double ms = audio.size() * 1000.0 / rate;
                logf("tx frame %lu: %zu words, %.0f ms, %s %s", n, w->size(), ms, tx_state.c_str(), tx_peer.c_str());
                if (!write_wav(tx_file, audio, rate)) {
                    logf("tx not keyed: frame %lu: %s cannot be written", n, tx_file.c_str());
                    ctl.on_tx_failed(now, "the frame could not be written");
                } else {
                    tx_waiting = n;
                    tx_wait_until = now + ms + tx_wait_ms;
                    char b[64];
                    std::snprintf(b, sizeof b, " %.0f at=%.3f", ms, wall_s());
                    broadcast("TX " + std::to_string(n) + " " + tx_state + " " + (order_peer.empty() ? "-" : order_peer) +
                              " " + tx_file + b);
                }
            } else {
                txbuf.resize(audio.size() * 2);
                for (size_t i = 0; i < audio.size(); ++i) {
                    txbuf[2 * i] = uint8_t(audio[i] & 0xFF);
                    txbuf[2 * i + 1] = uint8_t((uint16_t(audio[i]) >> 8) & 0xFF);
                }
                txoff = 0;
                ++frames_tx;
                std::string ws;
                for (uint32_t x : *w)
                    ws += std::string(ws.empty() ? "" : " ") + ale::WordParser::word_type_name(al::PreambleType(x >> 21)) +
                          ":" + (al::aqc::address_word(x) ? std::string("[AQC]") :
                                 (x >> 21 == 6 && ((x >> 14) & 0x7F) == 'a' ? std::string("LQA") : al::payload_chars(x)));
                logf("tx start: %zu words, %.0f ms: %s", w->size(), audio.size() * 1000.0 / rate, ws.c_str());
            }
        }
        // Sample after both TXDONE and take_tx, before the next batch of receive audio.
        level.local_tx(std::any_of(clients.begin(), clients.end(), [](const auto& item) {
            return !item.second.dead && item.second.local_tx;
        }), now, ctl.transmitting());
        handle_events();
        if (txoff < txbuf.size()) {
            for (;;) {
                const ssize_t n = write(1, txbuf.data() + txoff, txbuf.size() - txoff);
                if (n > 0) {
                    txoff += size_t(n);
                    if (txoff < txbuf.size()) continue;
                } else if (n < 0 && errno != EAGAIN && errno != EWOULDBLOCK && errno != EINTR) {
                    die("audio out: %s", std::strerror(errno));
                }
                break;
            }
            if (txoff >= txbuf.size()) {
                // All written: what is still in the pipe plays out at the audio rate.
                int queued = 0;
                if (ioctl(1, FIONREAD, &queued) < 0) queued = 0;
                txbuf.clear();
                txoff = 0;
                tx_draining = true;
                tx_end_at = mono_ms() + queued / 2 * 1000.0 / rate + out_latency_ms;
            }
        }
        for (auto& [fd, c] : clients) {
            while (!c.out.empty() && !c.dead) {
                const ssize_t n = send(fd, c.out.data(), c.out.size(), MSG_NOSIGNAL);
                if (n > 0) c.out.erase(0, size_t(n));
                else {
                    if (n < 0 && errno != EAGAIN && errno != EWOULDBLOCK && errno != EINTR) c.dead = true;
                    break;
                }
            }
        }
        for (auto it = clients.begin(); it != clients.end();) {
            if (it->second.dead) {
                unsubscribe(it->first);
                close(it->first);
                logf("control client gone");
                if (holders.erase(it->first) && holders.empty()) {
                    logf("hold ended: its client is gone");
                    ctl.unhold(mono_ms());
                }
                it = clients.erase(it);
            } else {
                ++it;
            }
        }
    }
    logf("stopping: %llu words decoded, %llu frames sent, %zu link(s) up%s", (unsigned long long)words_rx,
         (unsigned long long)frames_tx, ctl.links().size(), eof ? " (audio input ended)" : "");
    return 0;
}
