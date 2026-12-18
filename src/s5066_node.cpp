// SPDX-License-Identifier: GPL-3.0-or-later
//
// s5066-node: a STANAG 5066 node. Its Subnetwork Interface Sublayer (SIS) serves clients over
// TCP; its data transfer sublayer (DTS) sends their data to other nodes over a channel, with
// selective-repeat ARQ. docs/s5066-node.md describes it.
//
//   s5066-node --config FILE [--listen HOST:PORT] [-v]
//
// Clients connect over TCP (default 127.0.0.1:5066), bind a SAP and exchange S_ primitives
// framed as STANAG 5066 Annex A gives them (src/s5066_sis.h). A U_PDU for another node goes
// into a DATA S_PDU (Annex A) in a DATA C_PDU (Annex B), and the DTS (src/s5066_arq.h) sends
// that as D_PDUs (Annex C, src/s5066_dts.h) on the channel: either a TCP link to
// s5066-channel, standing in for the radio and modem, or a modem driven as its DTE through
// MIL-STD-188-110D Appendix A (src/s5066_appa.h). An ARQ request is confirmed once the far node
// reports, with a DATA DELIVERY CONFIRM S_PDU, that it handed the U_PDU to its client.
//
// Config file, one "key = value" per line, # starts a comment:
//   address = 0x101            this node's address, at most 0x0FFFFFFF (28 bits on the air)
//   listen = 127.0.0.1:5066    SIS server
//   mtu = 2048                 largest U_PDU accepted, advertised in S_BIND_ACCEPTED
//   channel = 127.0.0.1:15066  s5066-channel side this node is connected to
//   modem = 127.0.0.1:3000     or: a modem's Appendix A TCP data socket (not both)
//   peer = 0x102               another node reachable on the channel (repeatable)
//   data_rate = 600            channel user data rate, bps: for EOT and transmission length
//   max_segment = 200          bytes of C_PDU per D_PDU (1 to 1023)
//   max_window = 128           D_PDUs outstanding per peer (1 to 128)
//   ack_wait_ms = 3000         quiet-channel wait for an acknowledgement
//   ack_wait_tx_pct = 0        add this % of our last transmission's length to that wait
//   link_timeout_ms = 60000    no answer for this long: requests to the peer rejected (reason 3)
//   ack_repeats = 2            acknowledgement copies per transmission
//   max_tx_ms = 127500         longest transmission
//   confirm_wait_ms = 60000    after the far node acknowledges every D_PDU, wait this long
//                              for its DATA DELIVERY CONFIRM; then reject, reason 3
//   default_ttl_s = 1296000    time to live for a request with TTL 0 (15 days)
//   confirm_copy = 8           bytes of the U_PDU echoed in DATA DELIVERY CONFIRM and FAIL
//   rx_guard_ms = 0            after the channel goes quiet (every NO CARRIER), wait this long
//                              before keying: the DTS's transmissions and ale-link's (LINK,
//                              RELEASE) both wait. With a modem the default is 1500: a modem
//                              that drops carrier at the EOM, as m110_lan does, does so while
//                              the far transmitter may still be keyed through its 1 s tail
//   link_wait_ms = 0           quiet-channel wait for an answer to PHYSICAL LINK REQUEST or
//                              BREAK; 0: ack_wait_ms
//   link_tries = 10            REQUEST sends without an answer before the link fails
//   break_tries = 3            BREAK sends without an answer before it is declared broken
//   link_idle_ms = 30000       a link this node made, idle this long, is broken; 0: never
//   shutdown_wait_ms = 3000    on SIGINT or SIGTERM, how long to wait for BREAK CONFIRMs
//   ale = 127.0.0.1:4790       channel access through our 2G ALE: ale-link's control socket
//                              (docs/ale-link.md). Data for a peer waits for an ALE link to it;
//                              with a modem, every D_PDU to a peer does
//   ale_peer = 0x102 TSB       the peer's ALE address (one per peer; required with ale)
//   ale_release_ms = 0         a link this node asked for is released this long after the
//                              CAS-1 link to the peer has gone and nothing is left to send
//   ale_tx_tail_ms = 1000      after the modem reports a transmission finished, the node asks
//                              ale-link to key (LINK, RELEASE) only this long after, and holds
//                              the radio (HOLD) until then: the modem's audio may still be
//                              playing (m110_lan: up to 0.68 s)
//   link_records = 0           1: the channel's controller owns the links' lives (gale-rx,
//                              tools/arq_ctl.py). It sends L (the ALE link under the physical
//                              link to a peer has ended: broken here, nothing on the air) and
//                              B (break the link made, PHYSICAL LINK BREAK reason 1), each
//                              with the peer's 4-byte address; the node sends S (the peer's
//                              4-byte address and its CAS-1 state: 0 idle, 1 calling, 2 made,
//                              3 breaking) at each change. Channel back end only
//   ale_called_wait_ms = 3000  with a modem: on an ALE link the far station made, the node
//                              keys nothing to it until a D_PDU from it has arrived, or this
//                              long with no carrier: the caller transmits first

#include "s5066_appa.h"
#include "s5066_cas.h"
#include "s5066_sis.h"

#include <arpa/inet.h>
#include <fcntl.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <poll.h>
#include <signal.h>
#include <sys/socket.h>
#include <unistd.h>

#include <algorithm>
#include <cerrno>
#include <chrono>
#include <cstdarg>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <fstream>
#include <map>
#include <optional>
#include <set>
#include <sstream>
#include <string>
#include <vector>

namespace s = gale::s5066;
namespace dts = gale::s5066::dts;
namespace arq = gale::s5066::arq;
namespace cas = gale::s5066::cas;
namespace appa = gale::appa;
using Clock = std::chrono::steady_clock;

namespace {

volatile sig_atomic_t g_stop = 0;
bool g_verbose = false;

void logf(const char* fmt, ...) {
    va_list ap;
    va_start(ap, fmt);
    std::fprintf(stderr, "s5066-node: ");
    std::vfprintf(stderr, fmt, ap);
    std::fputc('\n', stderr);
    va_end(ap);
}

[[noreturn]] void die(const char* fmt, ...) {
    va_list ap;
    va_start(ap, fmt);
    std::fprintf(stderr, "s5066-node: ");
    std::vfprintf(stderr, fmt, ap);
    std::fputc('\n', stderr);
    va_end(ap);
    std::exit(2);
}

// ---------------------------------------------------------------- config

struct Endpoint {
    std::string host;
    uint16_t port = 0;
    sockaddr_in sa{};
};

bool parse_endpoint(const std::string& text, Endpoint* ep) {
    const auto colon = text.rfind(':');
    if (colon == std::string::npos) return false;
    ep->host = text.substr(0, colon);
    char* end = nullptr;
    const unsigned long port = std::strtoul(text.c_str() + colon + 1, &end, 10);
    if (*end || port > 65535 || colon + 1 == text.size()) return false;
    ep->port = uint16_t(port);
    ep->sa = {};
    ep->sa.sin_family = AF_INET;
    ep->sa.sin_port = htons(ep->port);
    return inet_pton(AF_INET, ep->host.c_str(), &ep->sa.sin_addr) == 1;
}

bool parse_address(const std::string& text, uint32_t* out) {
    char* end = nullptr;
    errno = 0;
    const unsigned long long v = std::strtoull(text.c_str(), &end, 0);
    if (errno || end == text.c_str() || *end || v > dts::MAX_UNICAST) return false;
    *out = uint32_t(v);
    return true;
}

struct Config {
    bool have_address = false;
    uint32_t address = 0;
    Endpoint listen;
    std::set<in_addr_t> sis_clients;
    uint16_t mtu = 2048;
    bool have_channel = false;
    Endpoint channel;
    bool have_modem = false;  // the back end is a modem (Appendix A), not s5066-channel
    bool have_rx_guard = false;  // rx_guard_ms given in the file
    Endpoint modem;
    std::set<uint32_t> peers;
    arq::Config dts;
    cas::Config cas;
    int shutdown_wait_ms = 3000;
    int confirm_wait_ms = 60000;
    long default_ttl_s = 1296000;  // 648000 x 2 s, the TTL field's largest value (MX S-0116)
    size_t confirm_copy = 8;
    bool have_ale = false;  // channel access through ale-link (docs/ale-link.md)
    Endpoint ale;
    std::map<uint32_t, std::string> ale_peer;  // 5066 address -> ALE address
    int ale_release_ms = 0;
    int ale_tx_tail_ms = 1000;
    int ale_called_wait_ms = 3000;
    bool link_records = false;  // L, B in and S out on the channel (gale-rx's controller)
};

std::string trim(const std::string& x) {
    const auto a = x.find_first_not_of(" \t\r");
    if (a == std::string::npos) return "";
    return x.substr(a, x.find_last_not_of(" \t\r") - a + 1);
}

Config load_config(const char* path) {
    Config c;
    parse_endpoint("127.0.0.1:5066", &c.listen);
    std::ifstream in(path);
    if (!in) die("cannot read config %s", path);
    std::string line;
    int n = 0;
    while (std::getline(in, line)) {
        ++n;
        const auto hash = line.find('#');
        if (hash != std::string::npos) line.resize(hash);
        line = trim(line);
        if (line.empty()) continue;
        const auto eq = line.find('=');
        if (eq == std::string::npos) die("%s:%d: expected key = value", path, n);
        const std::string key = trim(line.substr(0, eq)), val = trim(line.substr(eq + 1));
        auto integer = [&](long lo, long hi) {
            char* end = nullptr;
            const long v = std::strtol(val.c_str(), &end, 10);
            if (*end || end == val.c_str() || v < lo || v > hi)
                die("%s:%d: %s must be %ld to %ld", path, n, key.c_str(), lo, hi);
            return v;
        };
        if (key == "address") {
            if (!parse_address(val, &c.address))
                die("%s:%d: address must be 0 to 0x0FFFFFFF (28 bits: Annex C addresses)", path, n);
            c.have_address = true;
        } else if (key == "listen") {
            if (!parse_endpoint(val, &c.listen)) die("%s:%d: listen: want IPv4:PORT", path, n);
        } else if (key == "sis_client") {
            in_addr ip{};
            if (inet_pton(AF_INET, val.c_str(), &ip) != 1 || ip.s_addr == INADDR_ANY)
                die("%s:%d: sis_client: want one IPv4 host", path, n);
            c.sis_clients.insert(ip.s_addr);
        } else if (key == "mtu") {
            c.mtu = uint16_t(integer(1, 65535 - 13));
        } else if (key == "channel") {
            if (!parse_endpoint(val, &c.channel)) die("%s:%d: channel: want IPv4:PORT", path, n);
            c.have_channel = true;
        } else if (key == "modem") {
            if (!parse_endpoint(val, &c.modem)) die("%s:%d: modem: want IPv4:PORT", path, n);
            c.have_modem = true;
        } else if (key == "peer") {
            uint32_t a = 0;
            if (!parse_address(val, &a)) die("%s:%d: peer: want an address, 0 to 0x0FFFFFFF", path, n);
            c.peers.insert(a);
        } else if (key == "data_rate") {
            c.dts.data_rate_bps = unsigned(integer(1, 100000000));
        } else if (key == "drc_enabled") {
            c.dts.drc_enabled = integer(0, 1) == 1;
        } else if (key == "drc_retries") {
            c.dts.drc_retries = unsigned(integer(0, 100));
        } else if (key == "max_segment") {
            c.dts.max_segment = size_t(integer(1, long(dts::MAX_SEGMENT)));
        } else if (key == "max_window") {
            c.dts.max_window = unsigned(integer(1, 128));
        } else if (key == "ack_wait_ms") {
            c.dts.ack_wait_ms = int(integer(1, 3600000));
        } else if (key == "ack_wait_tx_pct") {
            c.dts.ack_wait_tx_pct = int(integer(0, 1000));
        } else if (key == "link_timeout_ms") {
            c.dts.link_timeout_ms = int(integer(1, 86400000));
        } else if (key == "ack_repeats") {
            c.dts.ack_repeats = unsigned(integer(1, 8));
        } else if (key == "max_tx_ms") {
            c.dts.max_tx_ms = int(integer(1, arq::EOT_MAX_MS));
        } else if (key == "confirm_wait_ms") {
            c.confirm_wait_ms = int(integer(1, 86400000));
        } else if (key == "default_ttl_s") {
            c.default_ttl_s = integer(1, 1296000);
        } else if (key == "confirm_copy") {
            c.confirm_copy = size_t(integer(0, 65535));
        } else if (key == "rx_guard_ms") {
            c.dts.rx_guard_ms = int(integer(0, 60000));
            c.have_rx_guard = true;
        } else if (key == "link_wait_ms") {
            c.cas.link_wait_ms = int(integer(0, 3600000));
        } else if (key == "link_tries") {
            c.cas.link_tries = unsigned(integer(1, 100));
        } else if (key == "break_tries") {
            c.cas.break_tries = unsigned(integer(1, 100));
        } else if (key == "link_idle_ms") {
            c.cas.link_idle_ms = int(integer(0, 86400000));
        } else if (key == "shutdown_wait_ms") {
            c.shutdown_wait_ms = int(integer(0, 60000));
        } else if (key == "ale") {
            if (!parse_endpoint(val, &c.ale)) die("%s:%d: ale: want IPv4:PORT", path, n);
            c.have_ale = true;
        } else if (key == "ale_peer") {
            std::istringstream is(val);
            std::string a, name;
            uint32_t addr = 0;
            is >> a >> name;
            bool ok = parse_address(a, &addr) && !name.empty() && name.size() <= 15;
            for (char& ch : name) {
                if (ch >= 'a' && ch <= 'z') ch = char(ch - 'a' + 'A');
                if (!((ch >= 'A' && ch <= 'Z') || (ch >= '0' && ch <= '9') || ch == '?')) ok = false;
            }
            if (!ok) die("%s:%d: ale_peer: want ADDRESS ALE-ADDRESS (1 to 15 of A-Z 0-9 ?)", path, n);
            c.ale_peer[addr] = name;
        } else if (key == "ale_release_ms") {
            c.ale_release_ms = int(integer(0, 86400000));
        } else if (key == "ale_tx_tail_ms") {
            c.ale_tx_tail_ms = int(integer(0, 60000));
        } else if (key == "ale_called_wait_ms") {
            c.ale_called_wait_ms = int(integer(0, 600000));
        } else if (key == "link_records") {
            c.link_records = integer(0, 1) == 1;
        } else {
            die("%s:%d: unknown key '%s'", path, n, key.c_str());
        }
    }
    if (!c.have_address) die("%s: no address", path);
    if (c.have_channel && c.have_modem) die("%s: channel and modem are two back ends: give one", path);
    if (c.link_records && (c.have_modem || c.have_ale)) die("%s: link_records needs the channel back end, without ale", path);
    if (c.dts.drc_enabled && (!c.link_records || c.dts.data_rate_bps != 600))
        die("%s: DRC needs the radio controller interface and data_rate = 600", path);
    if (c.have_modem) {
        c.channel = c.modem;  // one link, either kind
        c.have_channel = true;
        // m110_lan drops carrier 0.5 s (--rx-gap) after the audio that decided the EOM, while
        // the far transmitter may still be sending its flush bits and its 1 s tail of silence;
        // after a burst lost part-way, 1.1 s after the signal went. Keying sooner than the far
        // station unkeys is not heard (docs/s5066-node.md, "Timers on this path").
        if (!c.have_rx_guard) c.dts.rx_guard_ms = 1500;
    }
    if (!c.peers.empty() && !c.have_channel) die("%s: peers need a channel or a modem", path);
    if (c.have_ale)
        for (uint32_t p : c.peers)
            if (!c.ale_peer.count(p)) die("%s: peer 0x%x has no ale_peer: with ale, every peer needs one", path, p);
    c.dts.address = c.address;
    // Every U_PDU up to the MTU must fit the window as one C_PDU: C_PCI 1 + S_PCI 6 + MTU.
    const size_t largest = size_t(c.mtu) + 7;
    const size_t nseg = (largest + c.dts.max_segment - 1) / c.dts.max_segment;
    if (nseg > c.dts.max_window)
        die("%s: an MTU-sized C_PDU needs %zu segments of %zu bytes, more than max_window %u", path,
            nseg, c.dts.max_segment, c.dts.max_window);
    return c;
}

// ---------------------------------------------------------------- time to die
//
// The TTD in a DATA S_PDU: Julian day of the year modulo 16, and seconds since 00:00 UTC
// divided by 2 (MX A-0161 to A-0163, A-0166). TTL is in units of 2 s and 0 means the
// default (MX S-0116, A-0086, A-0091); larger than 648000 is taken as 648000 (MX S-0121).

struct Ttd {
    std::chrono::system_clock::time_point utc;
    Clock::time_point mono;
};

Ttd ttd_from_ttl(uint32_t ttl, long default_s) {
    long secs = ttl ? long(std::min<uint32_t>(ttl, 648000)) * 2 : default_s;
    Ttd t;
    t.utc = std::chrono::system_clock::now() + std::chrono::seconds(secs);
    t.mono = Clock::now() + std::chrono::seconds(secs);
    return t;
}

void ttd_fields(std::chrono::system_clock::time_point utc, uint8_t* day, uint16_t* half_s) {
    const std::time_t tt = std::chrono::system_clock::to_time_t(utc);
    std::tm g{};
    gmtime_r(&tt, &g);
    *day = uint8_t((g.tm_yday + 1) % 16);
    *half_s = uint16_t((g.tm_hour * 3600 + g.tm_min * 60 + g.tm_sec) / 2);
}

// Resolve a received TTD to the earliest instant T with now - 1 day < T <= now + 15 days
// whose day of the year modulo 16 matches (MX A-0167). Days -1 and +15 share a value
// modulo 16; the window keeps only one. Nothing matches: treated as not yet due.
std::chrono::system_clock::time_point ttd_resolve(uint8_t day, uint16_t half_s) {
    using namespace std::chrono;
    const auto now = system_clock::now();
    const std::time_t tt = system_clock::to_time_t(now);
    std::tm g{};
    gmtime_r(&tt, &g);
    const auto midnight = time_point_cast<seconds>(now) - seconds(g.tm_hour * 3600 + g.tm_min * 60 + g.tm_sec);
    for (int d = -1; d <= 15; ++d) {
        const auto m = midnight + hours(24 * d);
        const std::time_t mt = system_clock::to_time_t(m);
        std::tm gm{};
        gmtime_r(&mt, &gm);
        if ((gm.tm_yday + 1) % 16 != day) continue;
        const auto t = m + seconds(2 * long(half_s));
        if (t > now - hours(24) && t <= now + hours(24 * 15)) return t;
    }
    return now + hours(24);
}

// ---------------------------------------------------------------- channel link
//
// Records to and from s5066-channel: type (1), length (4, big-endian), payload. See
// src/s5066_channel.cpp.

void put_record(std::vector<uint8_t>& out, uint8_t type, const std::vector<uint8_t>& p) {
    out.push_back(type);
    const uint32_t n = uint32_t(p.size());
    for (int sh = 24; sh >= 0; sh -= 8) out.push_back(uint8_t(n >> sh));
    out.insert(out.end(), p.begin(), p.end());
}

// ---------------------------------------------------------------- node

struct Client {
    int fd = -1;
    uint64_t id = 0;
    s::FrameReader rd;
    std::vector<uint8_t> out;
    int sap = -1;
    uint8_t rank = 0;
    s::ServiceType st;
    bool dead = false;
};

// An ARQ request waiting for its outcome.
struct Pending {
    uint64_t client = 0;
    uint32_t peer = 0;
    uint8_t src_sap = 0, dest_sap = 0;
    uint32_t dest_field = 0;
    std::vector<uint8_t> updu;
    bool dts_done = false, confirmed = false;
    Clock::time_point confirm_deadline;
};

constexpr size_t MAX_OUT = 4u << 20;  // a client this far behind is dropped

// Channel access through our ALE, per peer: no link, asked for, up, being released.
enum class AleState { DOWN, ASKED, UP, RELEASING };
struct AleHeld {
    uint64_t client = 0;
    s::UnidataRequest u;
};
struct AlePeer {
    AleState st = AleState::DOWN;
    bool caller = false;  // our LINK made it
    bool drop = false;    // the link failed: drop the D_PDUs waiting for the peer (modem back end)
    // A link the peer made (modem back end): the caller transmits first. Until a D_PDU from
    // the peer arrives, or `first_by` passes with no carrier, nothing is keyed to it.
    bool await_first = false;
    Clock::time_point first_by{};
    std::vector<AleHeld> held;
    Clock::time_point asked_at{}, last_activity{};
    std::optional<Clock::time_point> quiet_since;  // the CAS-1 link gone and nothing to send, since
};

class Node {
public:
    explicit Node(Config c) : cfg_(std::move(c)), dts_(cfg_.dts, cfg_.cas) {
        // With ALE and a modem, a transmission carries D_PDUs only for peers with an ALE link.
        gate_ = cfg_.have_ale && cfg_.have_modem;
        dts_.set_gated(gate_);
    }

    void open() {
        lfd_ = socket(AF_INET, SOCK_STREAM | SOCK_NONBLOCK | SOCK_CLOEXEC, 0);
        if (lfd_ < 0) die("socket: %s", std::strerror(errno));
        int one = 1;
        setsockopt(lfd_, SOL_SOCKET, SO_REUSEADDR, &one, sizeof one);
        if (bind(lfd_, (sockaddr*)&cfg_.listen.sa, sizeof cfg_.listen.sa) < 0)
            die("bind %s:%u: %s", cfg_.listen.host.c_str(), cfg_.listen.port,
                std::strerror(errno));
        if (listen(lfd_, 8) < 0) die("listen: %s", std::strerror(errno));
        logf("address 0x%07x, SIS on %s:%u, MTU %u, %s %s, %zu peer(s); DTS: %u bps, "
             "segment %zu, window %u, ack wait %d ms; CAS-1: link wait %d ms, %u tries, idle %d ms",
             cfg_.address, cfg_.listen.host.c_str(), cfg_.listen.port, cfg_.mtu,
             cfg_.have_modem ? "modem (Appendix A)" : "channel",
             cfg_.have_channel ? (cfg_.channel.host + ":" + std::to_string(cfg_.channel.port)).c_str()
                               : "none",
             cfg_.peers.size(), cfg_.dts.data_rate_bps, cfg_.dts.max_segment, cfg_.dts.max_window,
             cfg_.dts.ack_wait_ms, dts_.cas_config().link_wait_ms, dts_.cas_config().link_tries,
             dts_.cas_config().link_idle_ms);
        if (cfg_.have_ale)
            logf("channel access through ALE: controller %s:%u, %zu peer address(es), release %d ms after the "
                 "CAS-1 link has gone; modem: tail %d ms, the called side waits up to %d ms for the caller",
                 cfg_.ale.host.c_str(), cfg_.ale.port, cfg_.ale_peer.size(), cfg_.ale_release_ms,
                 cfg_.ale_tx_tail_ms, cfg_.ale_called_wait_ms);
    }

    void run() {
        bool& stopping = stopping_;
        for (;;) {
            const auto now = Clock::now();
            // On SIGINT or SIGTERM, break every link first (PHYSICAL LINK BREAK, reason 6), for
            // up to shutdown_wait_ms, so the peers do not keep a link to a node that is gone.
            if (g_stop && !stopping) {
                stopping = true;
                stop_by_ = now + std::chrono::milliseconds(cfg_.shutdown_wait_ms);
                if (cfd_ < 0 || connecting_ || (cfg_.have_modem && !dte_.up()) || !dts_.shutdown()) break;
                logf("breaking links before stopping");
            }
            if (stopping && (!dts_.breaking() || now >= stop_by_ || cfd_ < 0)) {
                if (dts_.breaking()) logf("stopping with a link not confirmed broken");
                break;
            }
            if (cfg_.have_channel && cfd_ < 0 && now >= next_connect_) connect_channel();
            if (cfg_.have_ale && afd_ < 0 && now >= ale_next_connect_) connect_ale();
            std::vector<pollfd> pf;
            pf.push_back({lfd_, POLLIN, 0});
            int ci = -1, ai = -1;
            if (cfd_ >= 0) {
                ci = int(pf.size());
                pf.push_back({cfd_, short(POLLIN | (cout_.empty() && !connecting_ ? 0 : POLLOUT)), 0});
            }
            if (afd_ >= 0) {
                ai = int(pf.size());
                pf.push_back({afd_, short(POLLIN | (aout_.empty() && !ale_connecting_ ? 0 : POLLOUT)), 0});
            }
            const size_t first = pf.size();
            std::vector<uint64_t> ids;
            for (auto& [id, c] : clients_) {
                pf.push_back({c.fd, short(POLLIN | (c.out.empty() ? 0 : POLLOUT)), 0});
                ids.push_back(id);
            }
            const int rc = poll(pf.data(), pf.size(), next_timeout_ms());
            if (rc < 0) {
                if (errno == EINTR) continue;
                die("poll: %s", std::strerror(errno));
            }
            if (pf[0].revents & POLLIN) accept_clients();
            if (ci >= 0) {
                if (pf[ci].revents & POLLOUT) channel_writable();
                if (cfd_ >= 0 && (pf[ci].revents & (POLLIN | POLLHUP | POLLERR))) read_channel();
            }
            if (ai >= 0) {
                if (pf[ai].revents & POLLOUT) ale_writable();
                if (afd_ >= 0 && (pf[ai].revents & (POLLIN | POLLHUP | POLLERR))) read_ale();
            }
            for (size_t i = first; i < pf.size(); ++i) {
                auto it = clients_.find(ids[i - first]);
                if (it == clients_.end()) continue;
                if (pf[i].revents & (POLLIN | POLLHUP | POLLERR)) read_client(it->second);
                if (!it->second.dead && (pf[i].revents & POLLOUT)) flush(it->second);
            }
            service_dts();
            reap();
        }
        if (cfg_.have_ale && afd_ >= 0 && !ale_connecting_) {
            // The ALE links this node asked for end with it (A.5.5.3.5.1, manual termination).
            for (auto& [peer, a] : ale_)
                if (a.st == AleState::UP && a.caller) ale_send("RELEASE " + cfg_.ale_peer[peer]);
            const auto by = Clock::now() + std::chrono::milliseconds(500);
            while (!aout_.empty() && afd_ >= 0 && Clock::now() < by) {
                pollfd q{afd_, POLLOUT, 0};
                poll(&q, 1, 50);
                ale_writable();
            }
        }
        const auto& cs = dts_.cas_stats();
        logf("CAS-1: %llu links made, %llu failed, %llu broken, %llu lost; %llu REQUEST, %llu "
             "ACCEPTED, %llu BREAK, %llu BREAK CONFIRM sent",
             (unsigned long long)cs.links_made, (unsigned long long)cs.links_failed,
             (unsigned long long)cs.links_broken, (unsigned long long)cs.links_lost,
             (unsigned long long)cs.requests_sent, (unsigned long long)cs.accepts_sent,
             (unsigned long long)cs.breaks_sent, (unsigned long long)cs.confirms_sent);
        const auto& st = dts_.stats();
        logf("DTS: %llu transmissions, %llu D_PDUs sent (%llu new data, %llu retransmitted, %llu "
             "ACK-ONLY, %llu DATA-ACK, %llu NON-ARQ, %llu DROP); %llu received (%llu bad segment "
             "CRC, %llu duplicate); %llu answer waits expired, %llu links lost; %llu FULL RESET CMD, "
             "%llu FULL RESET ACK, %llu WARNING sent, %llu WARNING received; %llu dropped unsent (no ALE link)",
             (unsigned long long)st.transmissions, (unsigned long long)st.frames_sent,
             (unsigned long long)st.data_new, (unsigned long long)st.data_retx,
             (unsigned long long)st.ack_only, (unsigned long long)st.data_ack,
             (unsigned long long)st.nonarq_sent, (unsigned long long)st.drop_sent,
             (unsigned long long)st.frames_rx, (unsigned long long)st.rx_bad_data,
             (unsigned long long)st.rx_dup, (unsigned long long)st.ack_timeouts,
             (unsigned long long)st.links_lost, (unsigned long long)st.reset_cmds_sent,
             (unsigned long long)st.reset_acks_sent, (unsigned long long)st.warnings_sent,
             (unsigned long long)st.warnings_rx, (unsigned long long)st.discarded);
        if (cfg_.have_modem)
            logf("modem: %llu transmissions handed over, %llu bytes; %llu receptions (%llu lost: no "
                 "D_PDU), %llu bytes; %zu packets with a bad CRC, %llu Tx_Data_NAK",
                 (unsigned long long)modem_tx_, (unsigned long long)modem_tx_bytes_,
                 (unsigned long long)modem_rx_, (unsigned long long)modem_lost_,
                 (unsigned long long)modem_rx_bytes_, dte_.crc_drops(),
                 (unsigned long long)dte_.nacks());
        logf("stopping");
    }

private:
    // ---- clients

    void accept_clients() {
        for (;;) {
            sockaddr_in peer{};
            socklen_t len = sizeof peer;
            const int fd = accept4(lfd_, (sockaddr*)&peer, &len, SOCK_NONBLOCK | SOCK_CLOEXEC);
            if (fd < 0) return;
            if (!cfg_.sis_clients.empty() && !cfg_.sis_clients.count(peer.sin_addr.s_addr)) {
                close(fd);
                continue;
            }
            int one = 1;
            setsockopt(fd, IPPROTO_TCP, TCP_NODELAY, &one, sizeof one);
            Client c;
            c.fd = fd;
            c.id = ++next_client_;
            clients_.emplace(c.id, std::move(c));
            logf("client %llu connected", (unsigned long long)next_client_);
        }
    }

    void read_client(Client& c) {
        uint8_t buf[8192];
        for (;;) {
            const ssize_t n = recv(c.fd, buf, sizeof buf, 0);
            if (n > 0) {
                c.rd.feed(buf, size_t(n));
                continue;
            }
            if (n < 0 && (errno == EAGAIN || errno == EWOULDBLOCK)) break;
            if (n < 0 && errno == EINTR) continue;
            c.dead = true;  // EOF or error
            break;
        }
        const size_t skipped_before = c.rd.skipped();
        while (auto body = c.rd.next()) handle(c, *body);
        if (c.rd.skipped() != skipped_before)
            logf("client %llu: skipped %zu bytes outside SIS frames", (unsigned long long)c.id,
                 c.rd.skipped() - skipped_before);
    }

    void send_to(Client& c, const s::Primitive& p) {
        const auto f = s::encode(p);
        if (f.empty()) {
            logf("client %llu: primitive too large to frame, not sent", (unsigned long long)c.id);
            return;
        }
        if (g_verbose)
            logf("client %llu <- %s (%zu bytes)", (unsigned long long)c.id, s::type_name(f[5]),
                 f.size());
        c.out.insert(c.out.end(), f.begin(), f.end());
        flush(c);
    }

    void flush(Client& c) {
        while (!c.out.empty()) {
            const ssize_t n = send(c.fd, c.out.data(), c.out.size(), MSG_NOSIGNAL);
            if (n > 0) {
                c.out.erase(c.out.begin(), c.out.begin() + n);
                continue;
            }
            if (n < 0 && (errno == EAGAIN || errno == EWOULDBLOCK)) break;
            if (n < 0 && errno == EINTR) continue;
            c.dead = true;
            return;
        }
        if (c.out.size() > MAX_OUT) {
            logf("client %llu: %zu bytes unread, dropped", (unsigned long long)c.id,
                 c.out.size());
            c.dead = true;
        }
    }

    void reap() {
        for (auto it = clients_.begin(); it != clients_.end();) {
            if (!it->second.dead) {
                ++it;
                continue;
            }
            Client& c = it->second;
            if (c.sap >= 0 && sap_owner_[c.sap] == c.id) sap_owner_[c.sap] = 0;
            logf("client %llu gone%s", (unsigned long long)c.id,
                 c.sap >= 0 ? (", SAP " + std::to_string(c.sap) + " released").c_str() : "");
            close(c.fd);
            it = clients_.erase(it);
        }
    }

    Client* owner_of(uint8_t sap) {
        const uint64_t id = sap_owner_[sap & 0x0F];
        if (!id) return nullptr;
        auto it = clients_.find(id);
        return it == clients_.end() || it->second.dead ? nullptr : &it->second;
    }

    // ---- primitives from a client

    void handle(Client& c, const std::vector<uint8_t>& body) {
        std::string err;
        auto p = s::decode(body.data(), body.size(), &err);
        if (!p) {
            logf("client %llu: %s (type %u, %zu bytes), ignored", (unsigned long long)c.id,
                 err.c_str(), body.empty() ? 0u : body[0], body.size());
            return;
        }
        if (g_verbose)
            logf("client %llu -> %s (%zu bytes)", (unsigned long long)c.id,
                 s::type_name(body[0]), body.size() + s::HEADER);
        if (auto* b = std::get_if<s::BindRequest>(&*p)) return on_bind(c, *b);
        if (std::holds_alternative<s::UnbindRequest>(*p)) return on_unbind(c);
        if (auto* u = std::get_if<s::UnidataRequest>(&*p)) return on_unidata(c, *u);
        if (std::holds_alternative<s::KeepAlive>(*p)) return;  // not answered: see the doc
        logf("client %llu: %s is a node-to-client primitive, ignored", (unsigned long long)c.id,
             s::type_name(body[0]));
    }

    void on_bind(Client& c, const s::BindRequest& b) {
        if (c.sap >= 0) {
            // One SAP per connection: a second bind on a bound connection is refused.
            logf("client %llu: bind SAP %u refused, already bound to SAP %d",
                 (unsigned long long)c.id, b.sap, c.sap);
            send_to(c, s::BindRejected{b.sap == c.sap ? uint8_t(s::BIND_REJ_SAP_ALLOCATED)
                                                      : uint8_t(s::BIND_REJ_UNKNOWN)});
            return;
        }
        if (owner_of(b.sap)) {
            logf("client %llu: bind SAP %u refused, SAP already allocated",
                 (unsigned long long)c.id, b.sap);
            send_to(c, s::BindRejected{s::BIND_REJ_SAP_ALLOCATED});
            return;
        }
        c.sap = b.sap;
        c.rank = b.rank;
        c.st = b.st;
        sap_owner_[b.sap] = c.id;
        logf("client %llu bound SAP %u, rank %u, tx mode %u", (unsigned long long)c.id, b.sap,
             b.rank, b.st.tx_mode);
        send_to(c, s::BindAccepted{b.sap, cfg_.mtu});
    }

    void on_unbind(Client& c) {
        if (c.sap < 0) {
            logf("client %llu: unbind while not bound, ignored", (unsigned long long)c.id);
            return;
        }
        if (sap_owner_[c.sap] == c.id) sap_owner_[c.sap] = 0;
        logf("client %llu unbound SAP %d", (unsigned long long)c.id, c.sap);
        c.sap = -1;
    }

    void reject(Client& c, const s::UnidataRequest& u, uint8_t reason, const char* why) {
        logf("client %llu: S_UNIDATA_REQUEST to 0x%07x SAP %u rejected (%u: %s)",
             (unsigned long long)c.id, u.dest_addr & s::ADDR_MASK, u.dest_sap, reason, why);
        s::UnidataRejected r{reason, u.dest_sap, u.dest_addr, u.updu};
        send_to(c, r);
    }

    void on_unidata(Client& c, const s::UnidataRequest& u) {
        if (c.sap < 0) return reject(c, u, s::UD_REJ_UNKNOWN, "client not bound");
        // Delivery mode 0 means the service type given at bind (MX A-0068).
        const s::ServiceType st = u.st.tx_mode ? u.st : c.st;
        const uint8_t mode = st.tx_mode;
        if (mode == s::TX_IGNORE) return reject(c, u, s::UD_REJ_NO_TX_MODE, "no tx mode");
        if (u.updu.size() > cfg_.mtu) return reject(c, u, s::UD_REJ_TOO_LARGE, "larger than MTU");
        const uint32_t dest = u.dest_addr & s::ADDR_MASK;
        // Indication tx mode: mode 3 would need block lists (see the doc), so non-ARQ
        // traffic is reported as mode 2.
        const uint8_t ind_mode = mode == s::TX_ARQ ? uint8_t(s::TX_ARQ) : uint8_t(s::TX_NON_ARQ);

        if (dest == cfg_.address) {  // to this node: delivered here, nothing on the air
            const bool ok = deliver(u.priority, u.dest_sap, u.dest_addr, ind_mode, uint8_t(c.sap),
                                    cfg_.address, u.updu);
            if (mode != s::TX_ARQ) return;
            if (ok) return send_to(c, s::UnidataConfirm{u.dest_sap, u.dest_addr, u.updu});
            return reject(c, u, s::UD_REJ_SAP_NOT_BOUND, "destination SAP not bound");
        }
        if (!cfg_.peers.count(dest)) return reject(c, u, s::UD_REJ_NODE_NOT_RESPONDING, "no route to node");
        // Channel access: data for a peer goes on the air only over an ALE link to it.
        if (cfg_.have_ale && ale_[dest].st != AleState::UP) return ale_hold(c, u, dest);

        const Ttd ttd = ttd_from_ttl(u.ttl, cfg_.default_ttl_s);
        dts::Spdu sp;
        sp.type = dts::SPDU_DATA;
        sp.prio_or_reason = u.priority;
        sp.src_sap = uint8_t(c.sap);
        sp.dst_sap = u.dest_sap;
        // ARQ: client delivery confirmation, so the confirm means the far client has it
        // (docs/s5066-node.md, choice 2).
        sp.client_confirm = mode == s::TX_ARQ;
        sp.valid_ttd = true;  // MX A-0168
        ttd_fields(ttd.utc, &sp.ttd_day, &sp.ttd_half_seconds);
        sp.updu = u.updu;
        const bool arq_mode = mode == s::TX_ARQ;
        // Delivery order bit 0 asks for in-order delivery (WS sis:166-167); non-ARQ never
        // uses it (MX A-0078, C-0538).
        const bool in_order = arq_mode && st.order == 0;
        const uint64_t h = dts_.submit(dest, dts::encode_cpdu(sp), arq_mode, in_order, ttd.mono,
                                       arq_mode ? 1u : 1u + st.retx);
        if (!h) return reject(c, u, s::UD_REJ_TOO_LARGE, "C_PDU does not fit the window");
        if (!arq_mode) return;
        Pending p;
        p.client = c.id;
        p.peer = dest;
        p.src_sap = uint8_t(c.sap);
        p.dest_sap = u.dest_sap;
        p.dest_field = u.dest_addr;
        p.updu = u.updu;
        pending_.emplace(h, std::move(p));
        if (g_verbose)
            logf("client %llu: %zu-byte U_PDU for 0x%07x SAP %u queued (request %llu)",
                 (unsigned long long)c.id, u.updu.size(), dest, u.dest_sap, (unsigned long long)h);
    }

    // Hand a U_PDU to the client bound to dest_sap. False when no client is bound there.
    bool deliver(uint8_t prio, uint8_t dest_sap, uint32_t dest_field, uint8_t mode,
                 uint8_t src_sap, uint32_t src_addr, const std::vector<uint8_t>& updu) {
        Client* to = owner_of(dest_sap);
        if (!to) {
            logf("U_PDU from 0x%07x SAP %u for SAP %u: no client bound, dropped", src_addr,
                 src_sap, dest_sap);
            return false;
        }
        s::UnidataIndication ind{prio, dest_sap, dest_field, mode, src_sap, src_addr, updu};
        send_to(*to, ind);
        return true;
    }

    // ---- results back to the requesting client

    void finish(uint64_t h, bool ok, uint8_t reason, const char* why) {
        auto it = pending_.find(h);
        if (it == pending_.end()) return;
        Pending p = std::move(it->second);
        pending_.erase(it);
        auto ct = clients_.find(p.client);
        if (ct == clients_.end() || ct->second.dead) return;
        if (ok) {
            send_to(ct->second, s::UnidataConfirm{p.dest_sap, p.dest_field, p.updu});
            return;
        }
        s::UnidataRequest u;
        u.dest_sap = p.dest_sap;
        u.dest_addr = p.dest_field;
        u.updu = std::move(p.updu);
        reject(ct->second, u, reason, why);
    }

    // ---- the DTS

    void service_dts() {
        const auto now = Clock::now();
        dts_.tick(now);
        const auto timed_out = dts_.take_ack_timeouts();
        if (cfg_.link_records && cfd_ >= 0 && !connecting_ && !timed_out.empty()) {
            put_record(cout_, 'A', timed_out);
            channel_writable();
        }
        log_notes();
        for (auto& d : dts_.take_delivered()) on_cpdu(d);
        for (auto& d : dts_.take_done()) {
            auto it = pending_.find(d.handle);
            if (it == pending_.end()) continue;  // non-ARQ
            if (!d.ok) {
                finish(d.handle, false, d.reason, d.reason == s::UD_REJ_TTL_EXPIRED ? "time to live expired"
                                                                                    : "destination node not responding");
                continue;
            }
            // Every D_PDU acknowledged: the far node has the C_PDU. Confirm once its client
            // has the U_PDU too (MX A-0227).
            it->second.dts_done = true;
            if (it->second.confirmed) finish(d.handle, true, 0, "");
            else {
                it->second.confirm_deadline = now + std::chrono::milliseconds(cfg_.confirm_wait_ms);
                // R record (link_records): this request now awaits the far client's confirmation; its U_PDU's first bytes name it.
                if (cfg_.link_records && cfd_ >= 0 && !connecting_) {
                    const auto& u = it->second.updu;
                    put_record(cout_, 'R', std::vector<uint8_t>(u.begin(), u.begin() + std::min<size_t>(u.size(), 16)));
                    channel_writable();
                }
            }
        }
        for (auto it = pending_.begin(); it != pending_.end();) {
            const uint64_t h = it->first;
            const bool late = it->second.dts_done && !it->second.confirmed && it->second.confirm_deadline <= now;
            ++it;
            if (late) finish(h, false, s::UD_REJ_NODE_NOT_RESPONDING, "no delivery confirmation");
        }
        if (cfg_.have_ale) ale_service(now);
        report_links();
        if (cfg_.have_modem) {
            modem_service(now);
        } else if (cfd_ >= 0 && !connecting_) {
            auto frames = dts_.poll_transmission(now);
            if (!frames.empty()) {
                std::vector<uint8_t> p;
                for (auto& f : frames) {
                    p.push_back(uint8_t(f.size() >> 8));
                    p.push_back(uint8_t(f.size()));
                    p.insert(p.end(), f.begin(), f.end());
                }
                if (g_verbose) logf("channel <- transmission of %zu D_PDUs, %zu bytes", frames.size(), p.size());
                if (cfg_.have_ale) ale_tx_activity(now);
                if (cfg_.dts.drc_enabled) {
                    const auto [rate, long_il] = dts_.dts().transmit_mode();
                    p.insert(p.begin(), {uint8_t(rate >> 8), uint8_t(rate), uint8_t(long_il)});
                    put_record(cout_, 'M', p); // Local mode and T payload, in the same record.
                } else {
                    put_record(cout_, 'T', p);
                }
                channel_writable();
            }
        }
        log_notes();
    }

    // S records (link_records): each peer's CAS-1 state, once at each change.
    void report_links() {
        if (!cfg_.link_records || cfd_ < 0 || connecting_) return;
        bool any = false;
        for (uint32_t p : cfg_.peers) {
            const uint8_t st = uint8_t(dts_.state(p));
            auto it = reported_.find(p);
            if (it != reported_.end() && it->second == st) continue;
            reported_[p] = st;
            put_record(cout_, 'S', {uint8_t(p >> 24), uint8_t(p >> 16), uint8_t(p >> 8), uint8_t(p), st});
            any = true;
        }
        if (any) channel_writable();
    }

    void log_notes() {
        for (const auto& n : dts_.take_notes()) logf("link %s", n.c_str());
    }

    // A C_PDU from the DTS: a DATA C_PDU holding a DATA, DATA DELIVERY CONFIRM or FAIL
    // S_PDU (MX B-0298, A-0233 to A-0239).
    void on_cpdu(const arq::Delivered& d) {
        std::string err;
        auto sp = dts::decode_cpdu(d.cpdu, &err);
        if (!sp) {
            logf("C_PDU from 0x%07x dropped: %s", d.src, err.c_str());
            return;
        }
        if (sp->type == dts::SPDU_DATA) {
            if (sp->valid_ttd && ttd_resolve(sp->ttd_day, sp->ttd_half_seconds) < std::chrono::system_clock::now()) {
                // Past its time to die: not delivered and not answered (MX A-0164, A-0241).
                logf("U_PDU from 0x%07x SAP %u for SAP %u: time to die passed, discarded", d.src,
                     sp->src_sap, sp->dst_sap);
                return;
            }
            const uint8_t mode = d.arq ? uint8_t(s::TX_ARQ) : uint8_t(s::TX_NON_ARQ);
            const bool ok = deliver(sp->prio_or_reason, sp->dst_sap, cfg_.address, mode, sp->src_sap,
                                    d.src, sp->updu);
            if (!sp->client_confirm) return;
            // DATA DELIVERY CONFIRM or FAIL back to the sender, by ARQ, with a copy of the first
            // confirm_copy bytes (MX A-0169 to A-0183, A-0341, A-0344).
            dts::Spdu r;
            r.type = ok ? dts::SPDU_CONFIRM : dts::SPDU_FAIL;
            r.prio_or_reason = ok ? sp->prio_or_reason : 1;
            r.src_sap = sp->src_sap;
            r.dst_sap = sp->dst_sap;
            r.updu.assign(sp->updu.begin(), sp->updu.begin() + long(std::min(cfg_.confirm_copy, sp->updu.size())));
            const Ttd ttd = ttd_from_ttl(0, cfg_.default_ttl_s);
            dts_.submit(d.src, dts::encode_cpdu(r), d.arq, false, ttd.mono);
            return;
        }
        // A CONFIRM or FAIL answers the oldest request to that node with the same SAPs whose
        // U_PDU starts with the returned copy (MX A-0343).
        for (auto& [h, p] : pending_) {
            if (p.confirmed || p.peer != d.src || p.src_sap != sp->src_sap || p.dest_sap != sp->dst_sap) continue;
            if (sp->updu.size() > p.updu.size() || !std::equal(sp->updu.begin(), sp->updu.end(), p.updu.begin()))
                continue;
            const uint64_t handle = h;
            if (sp->type == dts::SPDU_FAIL) {
                // FAIL reason 1 maps to reject reason 2 (MX A-0185).
                finish(handle, false, sp->prio_or_reason == 1 ? s::UD_REJ_SAP_NOT_BOUND : s::UD_REJ_UNKNOWN,
                       "destination SAP not bound");
                return;
            }
            p.confirmed = true;
            if (p.dts_done) finish(handle, true, 0, "");
            return;
        }
        logf("DATA DELIVERY %s from 0x%07x matches no request, ignored",
             sp->type == dts::SPDU_FAIL ? "FAIL" : "CONFIRM", d.src);
    }

    // ---- channel link

    void connect_channel() {
        next_connect_ = Clock::now() + std::chrono::seconds(1);
        cfd_ = socket(AF_INET, SOCK_STREAM | SOCK_NONBLOCK | SOCK_CLOEXEC, 0);
        if (cfd_ < 0) return;
        int one = 1;
        setsockopt(cfd_, IPPROTO_TCP, TCP_NODELAY, &one, sizeof one);
        const int rc = connect(cfd_, (const sockaddr*)&cfg_.channel.sa, sizeof cfg_.channel.sa);
        if (rc == 0) {
            connecting_ = false;
            logf("channel %s:%u connected", cfg_.channel.host.c_str(), cfg_.channel.port);
            link_up();
        } else if (errno == EINPROGRESS) {
            connecting_ = true;
        } else {
            close(cfd_);
            cfd_ = -1;
        }
    }

    void channel_lost(const char* why) {
        if (!connecting_) logf("channel lost: %s", why);
        if (hold_ != Hold::NONE) hold_end();
        close(cfd_);
        cfd_ = -1;
        connecting_ = false;
        cin_.clear();
        cout_.clear();
        reported_.clear();  // the next channel hears every peer's state again
        rx_.reset();
        dte_.lost();
        const auto now = Clock::now();
        dts_.on_carrier(false, now);
        if (dts_.transmitting()) dts_.on_tx_done(now);
    }

    void channel_writable() {
        if (cfd_ < 0) return;
        if (connecting_) {
            int err = 0;
            socklen_t len = sizeof err;
            getsockopt(cfd_, SOL_SOCKET, SO_ERROR, &err, &len);
            if (err) return channel_lost(std::strerror(err));
            connecting_ = false;
            logf("channel %s:%u connected", cfg_.channel.host.c_str(), cfg_.channel.port);
            link_up();
        }
        while (!cout_.empty()) {
            const ssize_t n = send(cfd_, cout_.data(), cout_.size(), MSG_NOSIGNAL);
            if (n > 0) {
                cout_.erase(cout_.begin(), cout_.begin() + n);
                continue;
            }
            if (n < 0 && (errno == EAGAIN || errno == EWOULDBLOCK)) return;
            if (n < 0 && errno == EINTR) continue;
            return channel_lost(std::strerror(errno));
        }
    }

    void read_channel() {
        if (connecting_) {
            channel_writable();
            if (cfd_ < 0 || connecting_) return;
        }
        uint8_t buf[65536];
        for (;;) {
            const ssize_t n = recv(cfd_, buf, sizeof buf, 0);
            if (n > 0) {
                cin_.insert(cin_.end(), buf, buf + n);
                continue;
            }
            if (n < 0 && (errno == EAGAIN || errno == EWOULDBLOCK)) break;
            if (n < 0 && errno == EINTR) continue;
            return channel_lost(n == 0 ? "closed" : std::strerror(errno));
        }
        if (cfg_.have_modem) {
            const auto now = Clock::now();
            dte_.feed(cin_.data(), cin_.size(), now);
            cin_.clear();
            return modem_events(now);
        }
        while (cin_.size() >= 5) {
            const uint32_t len = uint32_t(cin_[1]) << 24 | uint32_t(cin_[2]) << 16 | uint32_t(cin_[3]) << 8 | cin_[4];
            if (len > (1u << 20)) return channel_lost("oversized record");
            if (cin_.size() < 5 + size_t(len)) break;
            const uint8_t type = cin_[0];
            const auto now = Clock::now();
            if (type == 'F') {
                feed_dpdus(cin_.data() + 5, len, now);
            } else if (type == 'C') {
                dts_.on_carrier(true, now);
            } else if (type == 'c') {
                rx_.reset();  // a partial D_PDU cannot be completed now
                dts_.on_carrier(false, now);
                carrier_off_at_ = now;
            } else if (type == 'X' && cfg_.link_records && len == 3) {
                // Local controller's fixed 110A transmit mode. A zero rate clears it.
                const unsigned rate = unsigned(cin_[5]) << 8 | cin_[6];
                if (cin_[7] <= 1 && (rate == 0 || std::find(s::drc::rates.begin(), s::drc::rates.end(), rate) != s::drc::rates.end()))
                    dts_.set_fixed_tx_mode(rate, cin_[7] != 0, now);
            } else if (type == 'Q' && cfg_.dts.drc_enabled && len == 9) {
                // Local radio-controller observation: peer, decoded bit rate,
                // failure flag, and signed quality in hundredths of a dB.
                const auto* p = cin_.data() + 5;
                const uint32_t peer = uint32_t(p[0]) << 24 | uint32_t(p[1]) << 16 | uint32_t(p[2]) << 8 | p[3];
                const unsigned rate = unsigned(p[4]) << 8 | p[5];
                const int quality = int(p[7]) << 8 | p[8];
                dts_.burst_quality(peer, rate,
                    quality == 32768 ? std::nullopt : std::optional<double>((quality < 32768 ? quality : quality - 65536) / 100.0),
                    p[6] != 0);
            } else if (type == 'D') {
                dts_.on_tx_done(now);
            } else if ((type == 'L' || type == 'B') && cfg_.link_records && len == 4) {
                const uint32_t peer = uint32_t(cin_[5]) << 24 | uint32_t(cin_[6]) << 16 | uint32_t(cin_[7]) << 8 | cin_[8];
                if (type == 'L') dts_.lower_link_lost(peer, "the ALE link under it has ended");
                else if (!dts_.break_link(peer, 1)) logf("link 0x%07x: no link made to break", peer);
                log_notes();
                report_links();
            }
            cin_.erase(cin_.begin(), cin_.begin() + 5 + len);
        }
    }

    void feed_dpdus(const uint8_t* p, size_t n, Clock::time_point now) {
        rx_.feed(p, n);
        while (auto f = rx_.next()) {
            ++burst_frames_;
            if (g_verbose)
                logf("channel -> %s FSN %u from 0x%07x to 0x%07x%s", dts::type_name(f->d.type), f->d.fsn,
                     f->d.src, f->d.dst, f->status == dts::Status::OK ? "" : " (bad segment CRC)");
            dts_.on_frame(f->d, f->status == dts::Status::OK, now);
            if (cfg_.have_ale) {
                auto it = ale_.find(f->d.src);
                if (it != ale_.end() && it->second.await_first) {
                    it->second.await_first = false;
                    logf("ALE: 0x%07x: the caller has transmitted; our turn follows", f->d.src);
                }
                ale_activity(f->d.src, now);
            }
        }
        log_notes();
    }

    // ---- the modem back end (Appendix A, src/s5066_appa.h)
    //
    // The DTE's events stand in for the channel's records: CARRIER DETECTED and NO CARRIER for
    // C and c, received Data Transfer bytes for F (the deframer finds the D_PDUs in them), and
    // our transmission going FLUSHED for D. The modem holds carrier from preamble sync through
    // the decode and the delivery (Table A-VI), so the waits pause and the node does not key
    // while a burst is arriving or being decoded. A carrier that falls with no D_PDU found in
    // it is a lost burst: the waits it held end now (docs/s5066-node.md, "Carrier on this path").

    void link_up() {
        if (!cfg_.have_modem) return;
        dte_.connected(Clock::now());
        modem_flush();
    }

    void modem_flush() {
        auto o = dte_.take_output();
        if (o.empty() || cfd_ < 0) return;
        cout_.insert(cout_.end(), o.begin(), o.end());
        channel_writable();
    }

    void modem_service(Clock::time_point now) {
        if (cfd_ < 0 || connecting_) return;
        dte_.tick(now);
        modem_events(now);
        if (cfd_ < 0 || !dte_.ready()) return;
        // With ALE, the modem keys only while ale-link holds off (HOLD, HELD): the two share
        // the radio. The hold ends ale_tx_tail_ms after the modem's last transmission, when
        // nothing more is ready to go.
        const bool ordered = gate_ && afd_ >= 0 && !ale_connecting_ && !hold_unsupported_;
        if (ordered && hold_ != Hold::HELD) {
            if (hold_ == Hold::NONE && dts_.would_transmit(now)) {
                hold_ = Hold::ASKED;
                hold_asked_at_ = now;
                if (g_verbose) logf("ALE: holding the radio for the modem (HOLD)");
                ale_send("HOLD");
            }
            return;
        }
        auto frames = dts_.poll_transmission(now);
        if (frames.empty()) {
            if (ordered && modem_quiet(now)) hold_end();
            return;
        }
        // Appendix A carries bytes, not records: the D_PDUs go back to back, and the far
        // node's deframer finds them by their sync and header CRC.
        appa::Bytes p;
        for (auto& f : frames) p.insert(p.end(), f.begin(), f.end());
        if (g_verbose) logf("modem <- transmission of %zu D_PDUs, %zu bytes", frames.size(), p.size());
        if (cfg_.have_ale) ale_tx_activity(now);
        if (dte_.transmit(p, now)) {
            ++modem_tx_;
            modem_tx_bytes_ += p.size();
        } else {
            dts_.on_tx_done(now);  // not expected: ready() was checked
        }
        modem_flush();
    }

    void modem_events(Clock::time_point now) {
        modem_flush();
        auto events = dte_.take_events();
        for (size_t i = 0; i < events.size(); ++i) {
            auto& e = events[i];
            switch (e.kind) {
                case appa::Event::ESTABLISHED:
                    logf("modem: Appendix A connection up: transmit %u bps, blocking factor %u bits, "
                         "round trip %u ms",
                         e.rate, e.bf, e.rtt_ms);
                    if (e.rate != cfg_.dts.data_rate_bps)
                        logf("modem: it transmits at %u bps and data_rate is %u: EOT and the "
                             "transmission length follow data_rate",
                             e.rate, cfg_.dts.data_rate_bps);
                    break;
                case appa::Event::CARRIER_ON:
                    if (g_verbose) logf("modem: carrier detected, %u bps", e.rate);
                    ++modem_rx_;
                    burst_frames_ = 0;
                    dts_.on_carrier(true, now);
                    break;
                case appa::Event::RX_DATA:
                    modem_rx_bytes_ += e.data.size();
                    feed_dpdus(e.data.data(), e.data.size(), now);
                    break;
                case appa::Event::CARRIER_OFF: {
                    if (g_verbose) logf("modem: no carrier");
                    rx_.reset();  // a partial D_PDU cannot be completed now
                    dts_.on_carrier(false, now);
                    carrier_off_at_ = now;
                    // The DTE drops carrier itself when the connection closes (CLOSE follows):
                    // that is no burst.
                    const bool closing = i + 1 < events.size() && events[i + 1].kind == appa::Event::CLOSE;
                    if (!closing && burst_frames_ == 0) {
                        ++modem_lost_;
                        const int n = dts_.on_burst_lost(now);
                        logf("modem: burst lost: carrier fell with no D_PDU; %d wait(s) end now", n);
                    }
                    break;
                }
                case appa::Event::TX_DONE:
                    if (g_verbose) logf("modem: transmission finished (FLUSHED)");
                    dts_.on_tx_done(now);
                    modem_done_at_ = now;
                    break;
                case appa::Event::TX_FAILED:
                    logf("modem: transmission failed: %s", e.why.c_str());
                    if (dts_.transmitting()) dts_.on_tx_done(now);
                    modem_done_at_ = now;
                    break;
                case appa::Event::CLOSE:
                    logf("modem: closing the connection: %s", e.why.c_str());
                    if (cfd_ >= 0 && !cout_.empty()) {
                        (void)!send(cfd_, cout_.data(), cout_.size(), MSG_NOSIGNAL);  // ERROR
                    }
                    channel_lost("closed by the node");
                    return;
            }
        }
    }


    // ---- channel access through our ALE (ale-link's control socket, docs/ale-link.md)
    //
    // An S_UNIDATA_REQUEST for a peer with no ALE link waits here; the node asks ale-link for
    // a link (LINK). On LINKED it goes on as any other request, and the CAS-1 link and the
    // data follow over the modem. On FAILED every request waiting for that peer is rejected,
    // reason 3, "destination node not responding". A link this node asked for is released
    // (RELEASE: ale-link sends TWAS) once the CAS-1 link to the peer has gone, nothing is left
    // to send, and the channel has been quiet for ale_release_ms. Traffic with a peer is
    // reported (ACTIVITY), at most once a second, so ale-link's wait for activity (Twa) does not
    // end a link in use. A link the peer made (we were called) is the peer's to release.
    //
    // With the modem back end every D_PDU to a peer needs the link, not only client data
    // (gate_): the DTS puts in a transmission only D_PDUs for peers whose ALE link is up. A
    // D_PDU for a peer with none (CAS-1 answers, FULL RESET ACKs, acknowledgements, DATA
    // DELIVERY CONFIRMs, BREAKs) waits, and the node asks for a link. On LINKED it goes; on
    // FAILED it is dropped as a transmission lost on the air would be, and the 5066 timers
    // recover. The link is kept up (ACTIVITY) while anything with the peer is in hand.

    void ale_hold(Client& c, const s::UnidataRequest& u, uint32_t dest) {
        if (afd_ < 0 || ale_connecting_)
            return reject(c, u, s::UD_REJ_NODE_NOT_RESPONDING, "no ALE controller connected");
        AlePeer& a = ale_[dest];
        a.held.push_back({c.id, u});
        // With the modem, not while it transmits: ale-link would key over it (ale_service asks).
        if (a.st == AleState::DOWN && !(gate_ && !radio_clear(Clock::now()))) ale_ask(dest, "client data");
    }

    // The modem is not transmitting, and its last transmission's audio has had ale_tx_tail_ms
    // to leave the air: m110_lan reports FLUSHED once the audio is written, up to one pipe
    // (0.68 s at 48 kHz) before it has played out (docs/s5066-node.md, "The audio path").
    bool modem_quiet(Clock::time_point now) const {
        if (dts_.transmitting()) return false;
        return !cfg_.have_modem || now >= modem_done_at_ + std::chrono::milliseconds(cfg_.ale_tx_tail_ms);
    }

    // The far station has been off the air for rx_guard_ms: no carrier now, and none for that
    // long. The DTS holds its own transmissions the same way (arq::Dts::would_transmit); this
    // holds what ale-link keys for the node (LINK: a call, RELEASE: a TWAS).
    bool rx_guard_passed(Clock::time_point now) const {
        if (dts_.dts().carrier()) return false;
        return now >= carrier_off_at_ + std::chrono::milliseconds(cfg_.dts.rx_guard_ms);
    }

    // ale-link may key now: our modem is done and the far station is off the air.
    bool radio_clear(Clock::time_point now) const { return modem_quiet(now) && rx_guard_passed(now); }

    void ale_ask(uint32_t dest, const char* what) {
        AlePeer& a = ale_[dest];
        a.st = AleState::ASKED;
        a.asked_at = Clock::now();
        logf("ALE: 0x%07x (%s): no link; asking for one (%s)", dest, cfg_.ale_peer[dest].c_str(), what);
        ale_send("LINK " + cfg_.ale_peer[dest]);
    }

    void ale_send(const std::string& line) {
        if (afd_ < 0) return;
        aout_ += line + "\n";
        ale_writable();
    }

    void connect_ale() {
        ale_next_connect_ = Clock::now() + std::chrono::seconds(1);
        afd_ = socket(AF_INET, SOCK_STREAM | SOCK_NONBLOCK | SOCK_CLOEXEC, 0);
        if (afd_ < 0) return;
        int one = 1;
        setsockopt(afd_, IPPROTO_TCP, TCP_NODELAY, &one, sizeof one);
        const int rc = connect(afd_, (const sockaddr*)&cfg_.ale.sa, sizeof cfg_.ale.sa);
        if (rc == 0) {
            ale_connecting_ = false;
            logf("ALE: controller %s:%u connected", cfg_.ale.host.c_str(), cfg_.ale.port);
        } else if (errno == EINPROGRESS) {
            ale_connecting_ = true;
        } else {
            close(afd_);
            afd_ = -1;
        }
    }

    void ale_lost(const char* why) {
        if (!ale_connecting_) logf("ALE: controller lost: %s", why);
        close(afd_);
        afd_ = -1;
        ale_connecting_ = false;
        ain_.clear();
        aout_.clear();
        hold_ = Hold::NONE;  // ale-link ends a hold whose client has gone
        for (auto& [peer, a] : ale_) {
            fail_held(peer, a, "ALE controller lost");
            a = AlePeer{};
        }
    }

    void ale_writable() {
        if (afd_ < 0) return;
        if (ale_connecting_) {
            int err = 0;
            socklen_t len = sizeof err;
            getsockopt(afd_, SOL_SOCKET, SO_ERROR, &err, &len);
            if (err) return ale_lost(std::strerror(err));
            ale_connecting_ = false;
            logf("ALE: controller %s:%u connected", cfg_.ale.host.c_str(), cfg_.ale.port);
        }
        while (!aout_.empty()) {
            const ssize_t n = send(afd_, aout_.data(), aout_.size(), MSG_NOSIGNAL);
            if (n > 0) {
                aout_.erase(0, size_t(n));
                continue;
            }
            if (n < 0 && (errno == EAGAIN || errno == EWOULDBLOCK)) return;
            if (n < 0 && errno == EINTR) continue;
            return ale_lost(std::strerror(errno));
        }
    }

    void read_ale() {
        if (ale_connecting_) {
            ale_writable();
            if (afd_ < 0 || ale_connecting_) return;
        }
        char buf[4096];
        for (;;) {
            const ssize_t n = recv(afd_, buf, sizeof buf, 0);
            if (n > 0) {
                ain_.append(buf, size_t(n));
                continue;
            }
            if (n < 0 && (errno == EAGAIN || errno == EWOULDBLOCK)) break;
            if (n < 0 && errno == EINTR) continue;
            return ale_lost(n == 0 ? "closed" : std::strerror(errno));
        }
        size_t nl;
        while ((nl = ain_.find('\n')) != std::string::npos) {
            const std::string line = ain_.substr(0, nl);
            ain_.erase(0, nl + 1);
            on_ale_line(line);
        }
    }

    bool ale_peer_of(const std::string& name, uint32_t* out) const {
        for (const auto& [a, n] : cfg_.ale_peer)
            if (n == name) {
                *out = a;
                return true;
            }
        return false;
    }

    void fail_held(uint32_t peer, AlePeer& a, const std::string& why) {
        auto held = std::move(a.held);
        a.held.clear();
        for (auto& h : held) {
            auto it = clients_.find(h.client);
            if (it == clients_.end() || it->second.dead) continue;
            reject(it->second, h.u, s::UD_REJ_NODE_NOT_RESPONDING, why.c_str());
        }
        (void)peer;
    }

    void on_ale_line(const std::string& line) {
        std::istringstream is(line);
        std::string verb, name, rest;
        is >> verb >> name;
        std::getline(is, rest);
        if (!rest.empty() && rest[0] == ' ') rest.erase(0, 1);
        uint32_t peer = 0;
        const bool known = ale_peer_of(name, &peer);
        if (verb == "LINKED") {
            if (!known) return (void)logf("ALE: linked to %s, which is no peer of ours", name.c_str());
            AlePeer& a = ale_[peer];
            const bool asked = a.st == AleState::ASKED;
            const bool again = a.st == AleState::UP;  // reported again (a LINK while it was made)
            a.st = AleState::UP;
            a.drop = false;
            a.caller = rest.rfind("caller", 0) == 0;
            a.quiet_since.reset();
            a.last_activity = Clock::now();
            // The caller transmits first (docs/ale-link.md, "Who keys first after LINKED"): the far
            // station was told of the link when its acknowledgment left the air, about 0.5 s
            // before we were, and keys at once; our modem may not have found its carrier yet.
            if (!again) {
                a.await_first = gate_ && !a.caller && cfg_.ale_called_wait_ms > 0;
                a.first_by = Clock::now() + std::chrono::milliseconds(cfg_.ale_called_wait_ms);
            }
            if (a.await_first && !again)
                logf("ALE: 0x%07x (%s): called: keying nothing to it until it has transmitted, or %d ms",
                     peer, name.c_str(), cfg_.ale_called_wait_ms);
            if (asked)
                logf("ALE: 0x%07x (%s): link up in %.0f ms (%s)", peer, name.c_str(),
                     std::chrono::duration<double, std::milli>(Clock::now() - a.asked_at).count(), rest.c_str());
            else
                logf("ALE: 0x%07x (%s): link up (%s)", peer, name.c_str(), rest.c_str());
            auto held = std::move(a.held);
            a.held.clear();
            for (auto& h : held) {
                auto it = clients_.find(h.client);
                if (it == clients_.end() || it->second.dead) continue;
                on_unidata(it->second, h.u);
            }
        } else if (verb == "FAILED") {
            if (!known) return (void)logf("ALE: %s", line.c_str());
            AlePeer& a = ale_[peer];
            logf("ALE: 0x%07x (%s): link failed: %s", peer, name.c_str(), rest.c_str());
            if (a.st != AleState::ASKED) return;  // a handshake we answered: nothing waits on it
            a.st = AleState::DOWN;
            a.drop = gate_;  // the D_PDUs waiting for it go too (ale_service)
            fail_held(peer, a, "ALE link failed: " + rest);
        } else if (verb == "UNLINKED") {
            if (!known) return (void)logf("ALE: %s", line.c_str());
            AlePeer& a = ale_[peer];
            logf("ALE: 0x%07x (%s): link down: %s", peer, name.c_str(), rest.c_str());
            const bool again = !a.held.empty();
            a.st = AleState::DOWN;
            a.caller = false;
            a.await_first = false;
            a.quiet_since.reset();
            // Data arrived while it was being released: ask again (with the modem, once it is
            // not transmitting, and for any D_PDU waiting too: ale_service).
            if (again && !(gate_ && !radio_clear(Clock::now()))) ale_ask(peer, "client data");
        } else if (verb == "CALLED" || verb == "AMD") {
            logf("ALE: %s", line.c_str());
        } else if (verb == "HELD") {
            if (hold_ != Hold::ASKED) return;
            hold_ = Hold::HELD;
            if (g_verbose)
                logf("ALE: radio held for the modem (HELD) in %.0f ms",
                     std::chrono::duration<double, std::milli>(Clock::now() - hold_asked_at_).count());
        } else if (verb == "ERROR") {
            logf("ALE: controller says: %s", line.c_str());
            if (line.find("'HOLD'") != std::string::npos && !hold_unsupported_) {
                // An ale-link without HOLD: the modem keys as before, unordered against it.
                hold_unsupported_ = true;
                hold_ = Hold::NONE;
                logf("ALE: the controller has no HOLD: modem transmissions are not ordered against its own");
            }
        }
    }

    void ale_activity(uint32_t peer, Clock::time_point now) {
        auto it = ale_.find(peer);
        if (it == ale_.end() || it->second.st != AleState::UP) return;
        if (now - it->second.last_activity < std::chrono::seconds(1)) return;
        it->second.last_activity = now;
        ale_send("ACTIVITY " + cfg_.ale_peer[peer]);
    }

    // A transmission is going out: activity with every linked peer that has anything in hand.
    void ale_tx_activity(Clock::time_point now) {
        for (auto& [peer, a] : ale_)
            if (a.st == AleState::UP && (!dts_.dts().idle(peer) || dts_.state(peer) != cas::State::IDLE))
                ale_activity(peer, now);
    }

    void ale_service(Clock::time_point now) {
        if (gate_) ale_gate(now);
        for (auto& [peer, a] : ale_) {
            if (a.st != AleState::UP) continue;
            // Traffic in hand (data or acknowledgements in flight, a transmission going out, a
            // burst arriving) is activity for as long as it lasts: a 32 s transmission and the
            // far decode after it would otherwise outlast Twa. With the modem, so is any D_PDU
            // waiting to go to the peer and any answer awaited from it (dts_.busy).
            const bool in_hand = gate_ ? dts_.busy(peer) : !dts_.dts().idle(peer);
            if (in_hand || dts_.transmitting() || dts_.dts().carrier()) ale_activity(peer, now);
            if (!a.caller) continue;
            const bool quiet = dts_.state(peer) == cas::State::IDLE && dts_.dts().idle(peer) &&
                               !dts_.dts().has_arq_work(peer) && radio_clear(now) &&
                               a.held.empty() && !(gate_ && dts_.busy(peer));
            if (!quiet) {
                a.quiet_since.reset();
                continue;
            }
            if (!a.quiet_since) a.quiet_since = now;
            if (now - *a.quiet_since < std::chrono::milliseconds(cfg_.ale_release_ms)) continue;
            a.quiet_since.reset();
            a.st = AleState::RELEASING;
            logf("ALE: 0x%07x (%s): CAS-1 link gone and nothing to send: releasing", peer,
                 cfg_.ale_peer[peer].c_str());
            ale_send("RELEASE " + cfg_.ale_peer[peer]);
        }
    }

    // The modem back end: open the DTS to the peers with an ALE link up; for each peer with
    // D_PDUs waiting and no link, ask for one, or drop them when the link has failed, no
    // controller is connected, or the peer has no ALE address. Never while a transmission is
    // going out: ale-link would key over the modem, and a drop stands for a transmission.
    void ale_gate(Clock::time_point now) {
        for (auto& [peer, a] : ale_) {
            if (a.await_first && now >= a.first_by && !dts_.dts().carrier()) {
                a.await_first = false;
                logf("ALE: 0x%07x (%s): nothing from the caller in %d ms; our turn", peer,
                     cfg_.ale_peer[peer].c_str(), cfg_.ale_called_wait_ms);
            }
            dts_.open(peer, a.st == AleState::UP && !a.await_first);
        }
        if (dts_.transmitting()) return;
        auto dropped = [&](uint32_t peer, size_t n, const char* why) {
            if (n)
                logf("ALE: 0x%07x (%s): %s: %zu D_PDU(s) dropped unsent; the 5066 timers recover", peer,
                     cfg_.ale_peer.count(peer) ? cfg_.ale_peer.at(peer).c_str() : "-", why, n);
        };
        for (auto& [peer, a] : ale_) {
            if (!a.drop) continue;
            a.drop = false;
            dropped(peer, dts_.discard(peer, now), "ALE link failed");
        }
        const bool controller = afd_ >= 0 && !ale_connecting_;
        for (uint32_t peer : dts_.held()) {
            if (!cfg_.ale_peer.count(peer)) {
                dropped(peer, dts_.discard(peer, now), "no ALE address");
                continue;
            }
            if (!controller) {
                dropped(peer, dts_.discard(peer, now), "no ALE controller connected");
                continue;
            }
            AlePeer& a = ale_[peer];
            if (a.st == AleState::DOWN && !stopping_ && radio_clear(now)) ale_ask(peer, "D_PDUs waiting");
        }
        for (auto& [peer, a] : ale_)  // client data held over a transmission
            if (a.st == AleState::DOWN && !a.held.empty() && controller && radio_clear(now))
                ale_ask(peer, "client data");
    }

    int next_timeout_ms() const {
        auto soonest = Clock::now() + std::chrono::seconds(1);
        if (auto t = dts_.next_deadline()) soonest = std::min(soonest, *t);
        if (cfg_.have_modem)
            if (auto t = dte_.next_deadline()) soonest = std::min(soonest, *t);
        for (const auto& [h, p] : pending_)
            if (p.dts_done) soonest = std::min(soonest, p.confirm_deadline);
        if (cfg_.have_channel && cfd_ < 0) soonest = std::min(soonest, next_connect_);
        if (cfg_.have_ale && afd_ < 0) soonest = std::min(soonest, ale_next_connect_);
        if (cfg_.have_ale && cfg_.have_modem && !dts_.transmitting()) {
            const auto t = modem_done_at_ + std::chrono::milliseconds(cfg_.ale_tx_tail_ms);
            if (t > Clock::now()) soonest = std::min(soonest, t);
        }
        if (cfg_.have_ale) {  // the end of the guard after the far station's carrier fell
            const auto t = carrier_off_at_ + std::chrono::milliseconds(cfg_.dts.rx_guard_ms);
            if (t > Clock::now()) soonest = std::min(soonest, t);
        }
        for (const auto& [peer, a] : ale_) {
            if (a.quiet_since) soonest = std::min(soonest, *a.quiet_since + std::chrono::milliseconds(cfg_.ale_release_ms));
            if (a.await_first) soonest = std::min(soonest, std::max(a.first_by, Clock::now()));
        }
        if (g_stop) soonest = std::min(soonest, stop_by_);
        const auto ms =
            std::chrono::duration_cast<std::chrono::milliseconds>(soonest - Clock::now()).count();
        return ms < 0 ? 0 : int(std::min<long long>(ms + 1, 1000));
    }

    Config cfg_;
    cas::Cas dts_;  // the CAS-1 sublayer, wrapping the DTS
    std::map<uint32_t, uint8_t> reported_;  // link_records: each peer's state last sent (S)
    Clock::time_point stop_by_{};
    int lfd_ = -1, cfd_ = -1;
    bool connecting_ = false;
    Clock::time_point next_connect_{};
    std::vector<uint8_t> cin_, cout_;
    dts::Deframer rx_;
    appa::Dte dte_;
    uint64_t modem_tx_ = 0, modem_tx_bytes_ = 0, modem_rx_ = 0, modem_rx_bytes_ = 0, modem_lost_ = 0;
    uint64_t burst_frames_ = 0;  // D_PDUs found since the modem's carrier last rose
    std::map<uint64_t, Client> clients_;
    uint64_t next_client_ = 0;
    uint64_t sap_owner_[16] = {};
    std::map<uint64_t, Pending> pending_;
    // Channel access through ale-link.
    int afd_ = -1;
    bool ale_connecting_ = false;
    Clock::time_point ale_next_connect_{};
    std::string ain_, aout_;
    std::map<uint32_t, AlePeer> ale_;
    bool gate_ = false;      // ALE with the modem back end: every D_PDU to a peer needs its link
    bool stopping_ = false;  // SIGINT or SIGTERM: breaking links before stopping
    Clock::time_point carrier_off_at_{};  // the far station's carrier last fell (NO CARRIER)
    Clock::time_point modem_done_at_{};  // the modem's last transmission reported finished
    // The radio held for the modem against ale-link (HOLD, HELD, UNHOLD).
    enum class Hold { NONE, ASKED, HELD };
    Hold hold_ = Hold::NONE;
    bool hold_unsupported_ = false;
    Clock::time_point hold_asked_at_{};

    void hold_end() {
        if (hold_ == Hold::NONE) return;
        hold_ = Hold::NONE;
        if (g_verbose) logf("ALE: the modem is quiet; radio released (UNHOLD)");
        ale_send("UNHOLD");
    }
};

void on_signal(int) { g_stop = 1; }

void usage() {
    std::fprintf(stderr,
                 "usage: s5066-node --config FILE [--listen IPv4:PORT] [-v]\n"
                 "STANAG 5066 node: SIS server and ARQ data transfer over s5066-channel, or\n"
                 "over a modem driven through MIL-STD-188-110D Appendix A\n"
                 "(docs/s5066-node.md).\n");
}

}  // namespace

int main(int argc, char** argv) {
    const char* config = nullptr;
    const char* listen_override = nullptr;
    for (int i = 1; i < argc; ++i) {
        const std::string a = argv[i];
        if (a == "--config" && i + 1 < argc) config = argv[++i];
        else if (a == "--listen" && i + 1 < argc) listen_override = argv[++i];
        else if (a == "-v") g_verbose = true;
        else if (a == "-h" || a == "--help") {
            usage();
            return 0;
        } else {
            usage();
            return 2;
        }
    }
    if (!config) {
        usage();
        return 2;
    }
    Config cfg = load_config(config);
    if (listen_override && !parse_endpoint(listen_override, &cfg.listen))
        die("--listen: want IPv4:PORT");

    struct sigaction sa {};
    sa.sa_handler = on_signal;
    sigaction(SIGINT, &sa, nullptr);
    sigaction(SIGTERM, &sa, nullptr);
    signal(SIGPIPE, SIG_IGN);

    Node node(std::move(cfg));
    node.open();
    node.run();
    return 0;
}
