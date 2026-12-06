// SPDX-License-Identifier: GPL-3.0-or-later
//
// s5066-channel: a two-way simulated HF channel between two s5066-node instances, standing
// in for two radios and their modems. docs/s5066-node.md describes it.
//
//   s5066-channel --a IPv4:PORT --b IPv4:PORT [--rate BPS] [--delay-ms MS]
//                 [--turnaround-ms MS] [--rx-turnaround-ms MS] [--loss P] [--ber P]
//                 [--ge-good-ms MS --ge-bad-ms MS [--ge-bad-loss P]] [--seed N]
//                 [--pcap FILE] [--stats FILE] [-v]
//
// Each node connects over TCP to its side's port. The link between a node and the channel
// carries records: type (1 byte), length (4 bytes, big-endian), payload.
//   node -> channel  'T'  one transmission: D_PDUs, each as length (2 bytes) then its bytes
//   channel -> node  'C'  carrier on: a transmission from the other side starts arriving
//                    'F'  one D_PDU received (perhaps with bit errors)
//                    'c'  carrier off: that transmission has ended
//                    'D'  this node's own transmission has finished on the air
//
// The channel is half duplex, like one HF frequency. A transmission keyed at time k goes on
// the air at k + turnaround, and each byte takes 8 / rate seconds. The far side hears the
// carrier and each D_PDU `delay` later, when its last bit arrives. Each D_PDU is lost whole
// with probability `loss`; each bit of one that survives is flipped with probability `ber`.
// A node hears nothing while its own transmitter is keyed, nor for --rx-turnaround-ms after
// it unkeys (the radio's switch back to receive and the modem finding the signal again). A
// transmission sent while the node's previous one is still on the air waits for it.
//
// Fades (--ge-good-ms and --ge-bad-ms, both > 0): a Gilbert-Elliott-style two-state channel
// in time. Good and bad spells alternate, starting good, each as long as an exponential draw
// with that mean. A D_PDU whose time on the air overlaps a bad spell is lost with probability
// --ge-bad-loss (default 1); --loss still applies in both states. One spell timeline serves
// both directions, as one frequency fades for both ends, and it is drawn from its own
// generator (seeded from --seed), so the traffic does not change where the fades fall.
//
// --pcap writes every D_PDU as sent, before loss and errors, with link type 237
// (STANAG 5066 D_PDU, Wireshark's WTAP_ENCAP_STANAG_5066_D_PDU), for the s5066dts dissector.
// --stats writes counts as JSON when the channel stops (SIGINT or SIGTERM).

#include "s5066_dts.h"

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
#include <map>
#include <random>
#include <string>
#include <vector>

using Clock = std::chrono::steady_clock;
using Ms = std::chrono::duration<double, std::milli>;
namespace dts = gale::s5066::dts;

namespace {

volatile sig_atomic_t g_stop = 0;
bool g_verbose = false;

void logf(const char* fmt, ...) {
    va_list ap;
    va_start(ap, fmt);
    std::fprintf(stderr, "s5066-channel: ");
    std::vfprintf(stderr, fmt, ap);
    std::fputc('\n', stderr);
    va_end(ap);
}

[[noreturn]] void die(const char* fmt, ...) {
    va_list ap;
    va_start(ap, fmt);
    std::fprintf(stderr, "s5066-channel: ");
    std::vfprintf(stderr, fmt, ap);
    std::fputc('\n', stderr);
    va_end(ap);
    std::exit(2);
}

bool parse_endpoint(const std::string& text, sockaddr_in* sa) {
    const auto colon = text.rfind(':');
    if (colon == std::string::npos) return false;
    char* end = nullptr;
    const unsigned long port = std::strtoul(text.c_str() + colon + 1, &end, 10);
    if (*end || port > 65535 || colon + 1 == text.size()) return false;
    *sa = {};
    sa->sin_family = AF_INET;
    sa->sin_port = htons(uint16_t(port));
    return inet_pton(AF_INET, text.substr(0, colon).c_str(), &sa->sin_addr) == 1;
}

struct Options {
    sockaddr_in side[2]{};
    double rate = 600, delay_ms = 0, turnaround_ms = 0, rx_turnaround_ms = 0, loss = 0, ber = 0;
    double ge_good_ms = 0, ge_bad_ms = 0, ge_bad_loss = 1;
    unsigned seed = 1;
    std::string pcap, stats;
};

struct DirStats {
    uint64_t transmissions = 0, frames = 0, bytes = 0, lost = 0, corrupted = 0, bit_errors = 0;
    uint64_t collided = 0, deaf = 0, faded = 0, delivered = 0, undeliverable = 0;
    double air_ms = 0;
    std::map<int, uint64_t> by_type;
};

struct Side {
    int lfd = -1, fd = -1;
    std::vector<uint8_t> in, out;
    Clock::time_point busy_until{};  // own transmitter keyed until then
    Clock::time_point keyed_from{};
};

enum class Ev { CARRIER_ON, FRAME, CARRIER_OFF, TX_DONE };
struct Event {
    Ev kind;
    int to;  // side that gets it
    std::vector<uint8_t> frame;
};

class Channel {
public:
    explicit Channel(Options o)
        : o_(std::move(o)), rng_(o_.seed), fade_rng_(uint64_t(o_.seed) * 0x9E3779B97F4A7C15ull + 1) {}

    bool fading() const { return o_.ge_good_ms > 0 && o_.ge_bad_ms > 0; }

    void open() {
        for (int s = 0; s < 2; ++s) {
            auto& sd = side_[s];
            sd.lfd = socket(AF_INET, SOCK_STREAM | SOCK_NONBLOCK | SOCK_CLOEXEC, 0);
            int one = 1;
            setsockopt(sd.lfd, SOL_SOCKET, SO_REUSEADDR, &one, sizeof one);
            if (bind(sd.lfd, (sockaddr*)&o_.side[s], sizeof o_.side[s]) < 0)
                die("bind side %c: %s", 'A' + s, std::strerror(errno));
            if (listen(sd.lfd, 2) < 0) die("listen: %s", std::strerror(errno));
        }
        if (!o_.pcap.empty()) {
            pcap_ = std::fopen(o_.pcap.c_str(), "wb");
            if (!pcap_) die("cannot write %s", o_.pcap.c_str());
            // Classic pcap header, link type 237 = LINKTYPE_STANAG_5066_D_PDU.
            const uint32_t magic = 0xA1B2C3D4, snap = 65535, link = 237;
            const uint16_t vmaj = 2, vmin = 4;
            const int32_t zone = 0;
            const uint32_t sig = 0;
            std::fwrite(&magic, 4, 1, pcap_);
            std::fwrite(&vmaj, 2, 1, pcap_);
            std::fwrite(&vmin, 2, 1, pcap_);
            std::fwrite(&zone, 4, 1, pcap_);
            std::fwrite(&sig, 4, 1, pcap_);
            std::fwrite(&snap, 4, 1, pcap_);
            std::fwrite(&link, 4, 1, pcap_);
        }
        start_ = Clock::now();
        fade_to_ = start_;
        logf("rate %.0f bps, delay %.0f ms, turnaround %.0f ms, rx turnaround %.0f ms, D_PDU loss %.3f, "
             "BER %.2g, seed %u",
             o_.rate, o_.delay_ms, o_.turnaround_ms, o_.rx_turnaround_ms, o_.loss, o_.ber, o_.seed);
        if (fading())
            logf("fades: good spells %.0f ms, bad spells %.0f ms (exponential means), D_PDU loss in a "
                 "bad spell %.3f",
                 o_.ge_good_ms, o_.ge_bad_ms, o_.ge_bad_loss);
    }

    void run() {
        while (!g_stop) {
            std::vector<pollfd> pf;
            int idx[2][2] = {{-1, -1}, {-1, -1}};
            for (int s = 0; s < 2; ++s) {
                auto& sd = side_[s];
                if (sd.fd < 0) {
                    idx[s][0] = int(pf.size());
                    pf.push_back({sd.lfd, POLLIN, 0});
                } else {
                    idx[s][1] = int(pf.size());
                    pf.push_back({sd.fd, short(POLLIN | (sd.out.empty() ? 0 : POLLOUT)), 0});
                }
            }
            int timeout = 1000;
            if (!events_.empty()) {
                const auto dt = std::chrono::duration_cast<std::chrono::milliseconds>(
                                    events_.begin()->first - Clock::now()).count();
                timeout = int(std::clamp<long long>(dt, 0, 1000));
            }
            const int rc = poll(pf.data(), pf.size(), timeout);
            if (rc < 0 && errno != EINTR) die("poll: %s", std::strerror(errno));
            for (int s = 0; s < 2; ++s) {
                if (idx[s][0] >= 0 && (pf[idx[s][0]].revents & POLLIN)) accept_side(s);
                if (idx[s][1] >= 0) {
                    if (pf[idx[s][1]].revents & (POLLIN | POLLHUP | POLLERR)) read_side(s);
                    if (side_[s].fd >= 0 && (pf[idx[s][1]].revents & POLLOUT)) flush(s);
                }
            }
            fire_due();
        }
        logf("stopping");
        if (pcap_) std::fclose(pcap_);
        write_stats();
    }

private:
    void accept_side(int s) {
        const int fd = accept4(side_[s].lfd, nullptr, nullptr, SOCK_NONBLOCK | SOCK_CLOEXEC);
        if (fd < 0) return;
        int one = 1;
        setsockopt(fd, IPPROTO_TCP, TCP_NODELAY, &one, sizeof one);
        side_[s].fd = fd;
        side_[s].in.clear();
        side_[s].out.clear();
        logf("side %c connected", 'A' + s);
        // A node that connects while the other side's transmission is arriving hears its
        // carrier at once, as a receiver switched on mid-transmission would; its carrier-off
        // record comes when that transmission ends.
        const auto now = Clock::now();
        for (const auto& [a, b] : tx_windows_[1 - s])
            if (now >= after(after(a, o_.turnaround_ms), o_.delay_ms) && now < after(b, o_.delay_ms)) {
                send_record(s, 'C', {});
                break;
            }
    }

    void drop_side(int s) {
        close(side_[s].fd);
        side_[s].fd = -1;
        side_[s].in.clear();
        side_[s].out.clear();
        logf("side %c disconnected", 'A' + s);
    }

    void read_side(int s) {
        auto& sd = side_[s];
        uint8_t buf[65536];
        for (;;) {
            const ssize_t n = recv(sd.fd, buf, sizeof buf, 0);
            if (n > 0) {
                sd.in.insert(sd.in.end(), buf, buf + n);
                continue;
            }
            if (n < 0 && (errno == EAGAIN || errno == EWOULDBLOCK)) break;
            if (n < 0 && errno == EINTR) continue;
            drop_side(s);
            return;
        }
        while (sd.in.size() >= 5) {
            const uint32_t len = uint32_t(sd.in[1]) << 24 | uint32_t(sd.in[2]) << 16 |
                                 uint32_t(sd.in[3]) << 8 | sd.in[4];
            if (len > (16u << 20)) {
                logf("side %c: record of %u bytes, dropping the connection", 'A' + s, len);
                drop_side(s);
                return;
            }
            if (sd.in.size() < 5 + size_t(len)) break;
            const uint8_t type = sd.in[0];
            std::vector<uint8_t> payload(sd.in.begin() + 5, sd.in.begin() + 5 + len);
            sd.in.erase(sd.in.begin(), sd.in.begin() + 5 + len);
            if (type == 'T') transmit(s, payload);
            else logf("side %c: record type 0x%02x ignored", 'A' + s, type);
        }
    }

    void send_record(int s, uint8_t type, const std::vector<uint8_t>& payload) {
        auto& sd = side_[s];
        if (sd.fd < 0) return;
        const uint32_t n = uint32_t(payload.size());
        sd.out.push_back(type);
        for (int sh = 24; sh >= 0; sh -= 8) sd.out.push_back(uint8_t(n >> sh));
        sd.out.insert(sd.out.end(), payload.begin(), payload.end());
        flush(s);
    }

    void flush(int s) {
        auto& sd = side_[s];
        while (!sd.out.empty()) {
            const ssize_t n = send(sd.fd, sd.out.data(), sd.out.size(), MSG_NOSIGNAL);
            if (n > 0) {
                sd.out.erase(sd.out.begin(), sd.out.begin() + n);
                continue;
            }
            if (n < 0 && (errno == EAGAIN || errno == EWOULDBLOCK)) return;
            if (n < 0 && errno == EINTR) continue;
            drop_side(s);
            return;
        }
    }

    Clock::time_point after(Clock::time_point t, double ms) {
        return t + std::chrono::duration_cast<Clock::duration>(Ms(ms));
    }

    // Schedule one transmission from side s.
    void transmit(int s, const std::vector<uint8_t>& p) {
        std::vector<std::vector<uint8_t>> frames;
        for (size_t at = 0; at + 2 <= p.size();) {
            const size_t n = size_t(p[at]) << 8 | p[at + 1];
            if (at + 2 + n > p.size()) break;
            frames.emplace_back(p.begin() + long(at + 2), p.begin() + long(at + 2 + n));
            at += 2 + n;
        }
        if (frames.empty()) return;
        auto& sd = side_[s];
        auto& st = stats_[s];
        const int to = 1 - s;
        const auto now = Clock::now();
        const auto key = std::max(now, sd.busy_until);
        const auto on_air = after(key, o_.turnaround_ms);
        auto t = on_air;
        size_t bytes = 0;
        for (auto& f : frames) bytes += f.size();
        const auto end = after(on_air, double(bytes) * 8000.0 / o_.rate);
        if (sd.busy_until <= now) sd.keyed_from = key;
        sd.busy_until = end;
        tx_windows_[s].push_back({key, end});
        ++st.transmissions;
        st.air_ms += Ms(end - key).count();
        events_.insert({after(on_air, o_.delay_ms), Event{Ev::CARRIER_ON, to, {}}});
        for (auto& f : frames) {
            t = after(t, double(f.size()) * 8000.0 / o_.rate);
            ++st.frames;
            st.bytes += f.size();
            if (f.size() >= 3 && f[0] == dts::SYNC0 && f[1] == dts::SYNC1) ++st.by_type[f[2] >> 4];
            pcap_write(t, f);
            events_.insert({after(t, o_.delay_ms), Event{Ev::FRAME, to, std::move(f)}});
        }
        events_.insert({after(end, o_.delay_ms), Event{Ev::CARRIER_OFF, to, {}}});
        events_.insert({end, Event{Ev::TX_DONE, s, {}}});
        if (g_verbose)
            logf("side %c keys: %zu D_PDUs, %zu bytes, %.0f ms on air", 'A' + s, frames.size(), bytes,
                 Ms(end - on_air).count());
    }

    // Was side s's transmitter keyed at time t?
    bool keyed(int s, Clock::time_point t) {
        auto& w = tx_windows_[s];
        while (!w.empty() && w.front().second < t - std::chrono::seconds(600)) w.erase(w.begin());
        for (const auto& [a, b] : w)
            if (t >= a && t <= b) return true;
        return false;
    }

    // Is side s's receiver still coming back from its own transmission at time t (the radio
    // switching to receive, the modem finding the signal)? True for rx_turnaround_ms after
    // each unkey.
    bool deaf(int s, Clock::time_point t) {
        if (o_.rx_turnaround_ms <= 0) return false;
        for (const auto& [a, b] : tx_windows_[s])
            if (t > b && t <= after(b, o_.rx_turnaround_ms)) return true;
        return false;
    }

    // Extend the fade timeline to cover `until`: good spell, bad spell, and so on.
    void extend_fades(Clock::time_point until) {
        std::exponential_distribution<double> good(1.0 / o_.ge_good_ms), bad(1.0 / o_.ge_bad_ms);
        while (fade_to_ <= until) {
            const auto b0 = after(fade_to_, good(fade_rng_));
            const auto b1 = after(b0, bad(fade_rng_));
            bad_spells_.push_back({b0, b1});
            fade_to_ = b1;
        }
    }

    bool in_fade(Clock::time_point from, Clock::time_point to) {
        if (!fading()) return false;
        extend_fades(to);
        for (const auto& [a, b] : bad_spells_)
            if (from < b && to > a) return true;
        return false;
    }

    void fire_due() {
        const auto now = Clock::now();
        while (!events_.empty() && events_.begin()->first <= now) {
            auto node = events_.extract(events_.begin());
            const auto when = node.key();
            Event& e = node.mapped();
            const int from = 1 - e.to;
            auto& st = stats_[from];
            switch (e.kind) {
                case Ev::CARRIER_ON: send_record(e.to, 'C', {}); break;
                case Ev::CARRIER_OFF: send_record(e.to, 'c', {}); break;
                case Ev::TX_DONE: send_record(e.to, 'D', {}); break;
                case Ev::FRAME: {
                    if (keyed(e.to, when)) {
                        ++st.collided;
                        break;
                    }
                    if (deaf(e.to, when)) {
                        ++st.deaf;
                        break;
                    }
                    // The D_PDU's time on the air, as it arrives.
                    const auto from = when - std::chrono::duration_cast<Clock::duration>(
                                                 Ms(double(e.frame.size()) * 8000.0 / o_.rate));
                    if (in_fade(from, when) && (o_.ge_bad_loss >= 1 || unif_(rng_) < o_.ge_bad_loss)) {
                        ++st.faded;
                        ++st.lost;
                        break;
                    }
                    if (o_.loss > 0 && unif_(rng_) < o_.loss) {
                        ++st.lost;
                        break;
                    }
                    if (o_.ber > 0) {
                        uint64_t flips = 0;
                        for (auto& b : e.frame)
                            for (int bit = 0; bit < 8; ++bit)
                                if (unif_(rng_) < o_.ber) {
                                    b ^= uint8_t(1u << bit);
                                    ++flips;
                                }
                        if (flips) {
                            ++st.corrupted;
                            st.bit_errors += flips;
                        }
                    }
                    if (side_[e.to].fd < 0) {
                        ++st.undeliverable;
                        break;
                    }
                    ++st.delivered;
                    send_record(e.to, 'F', e.frame);
                    break;
                }
            }
        }
    }

    void pcap_write(Clock::time_point t, const std::vector<uint8_t>& f) {
        if (!pcap_) return;
        const auto wall = std::chrono::system_clock::now() +
                          std::chrono::duration_cast<std::chrono::system_clock::duration>(t - Clock::now());
        const auto us = std::chrono::duration_cast<std::chrono::microseconds>(wall.time_since_epoch()).count();
        const uint32_t rec[4] = {uint32_t(us / 1000000), uint32_t(us % 1000000), uint32_t(f.size()),
                                 uint32_t(f.size())};
        std::fwrite(rec, 4, 4, pcap_);
        std::fwrite(f.data(), 1, f.size(), pcap_);
        std::fflush(pcap_);
    }

    void write_stats() {
        if (o_.stats.empty()) return;
        FILE* f = std::fopen(o_.stats.c_str(), "w");
        if (!f) {
            logf("cannot write %s", o_.stats.c_str());
            return;
        }
        std::fprintf(f, "{\"rate\": %.0f, \"delay_ms\": %.1f, \"turnaround_ms\": %.1f, "
                        "\"rx_turnaround_ms\": %.1f, \"loss\": %.4f, \"ber\": %.3g, \"seed\": %u",
                     o_.rate, o_.delay_ms, o_.turnaround_ms, o_.rx_turnaround_ms, o_.loss, o_.ber, o_.seed);
        if (fading()) {
            // Spells up to now: how many bad spells began, and the share of time in them.
            const auto now = Clock::now();
            extend_fades(now);
            double bad_ms = 0;
            uint64_t spells = 0;
            for (const auto& [a, b] : bad_spells_) {
                if (a >= now) break;
                ++spells;
                bad_ms += Ms(std::min(b, now) - a).count();
            }
            const double run_ms = Ms(now - start_).count();
            std::fprintf(f, ",\n \"fades\": {\"good_ms\": %.0f, \"bad_ms\": %.0f, \"bad_loss\": %.3f, "
                            "\"bad_spells\": %llu, \"bad_time_ms\": %.0f, \"run_ms\": %.0f}",
                         o_.ge_good_ms, o_.ge_bad_ms, o_.ge_bad_loss, (unsigned long long)spells, bad_ms, run_ms);
        }
        for (int s = 0; s < 2; ++s) {
            const auto& st = stats_[s];
            std::fprintf(f, ",\n \"%s\": {\"transmissions\": %llu, \"frames\": %llu, \"bytes\": %llu, "
                            "\"air_ms\": %.0f, \"lost\": %llu, \"corrupted\": %llu, \"bit_errors\": %llu, "
                            "\"collided\": %llu, \"deaf\": %llu, \"faded\": %llu, \"delivered\": %llu, "
                            "\"undeliverable\": %llu, \"by_type\": {",
                         s ? "b_to_a" : "a_to_b", (unsigned long long)st.transmissions,
                         (unsigned long long)st.frames, (unsigned long long)st.bytes, st.air_ms,
                         (unsigned long long)st.lost, (unsigned long long)st.corrupted,
                         (unsigned long long)st.bit_errors, (unsigned long long)st.collided,
                         (unsigned long long)st.deaf, (unsigned long long)st.faded,
                         (unsigned long long)st.delivered, (unsigned long long)st.undeliverable);
            bool first = true;
            for (const auto& [t, n] : st.by_type) {
                std::fprintf(f, "%s\"%s\": %llu", first ? "" : ", ", dts::type_name(uint8_t(t)),
                             (unsigned long long)n);
                first = false;
            }
            std::fprintf(f, "}}");
        }
        std::fprintf(f, "\n}\n");
        std::fclose(f);
    }

    Options o_;
    Side side_[2];
    DirStats stats_[2];
    std::vector<std::pair<Clock::time_point, Clock::time_point>> tx_windows_[2];
    std::multimap<Clock::time_point, Event> events_;
    std::mt19937_64 rng_, fade_rng_;
    std::uniform_real_distribution<double> unif_{0.0, 1.0};
    Clock::time_point start_{}, fade_to_{};
    std::vector<std::pair<Clock::time_point, Clock::time_point>> bad_spells_;
    FILE* pcap_ = nullptr;
};

void on_signal(int) { g_stop = 1; }

void usage() {
    std::fprintf(stderr,
                 "usage: s5066-channel --a IPv4:PORT --b IPv4:PORT [--rate BPS] [--delay-ms MS]\n"
                 "                     [--turnaround-ms MS] [--rx-turnaround-ms MS] [--loss P] [--ber P]\n"
                 "                     [--ge-good-ms MS --ge-bad-ms MS [--ge-bad-loss P]] [--seed N]\n"
                 "                     [--pcap FILE] [--stats FILE] [-v]\n"
                 "Two-way simulated HF channel between two s5066-node instances (docs/s5066-node.md).\n");
}

double num(const char* flag, const char* v, double lo, double hi) {
    char* end = nullptr;
    const double x = std::strtod(v, &end);
    if (*end || !(x >= lo && x <= hi)) die("%s: want a number from %g to %g", flag, lo, hi);
    return x;
}

}  // namespace

int main(int argc, char** argv) {
    Options o;
    bool have[2] = {false, false};
    for (int i = 1; i < argc; ++i) {
        const std::string a = argv[i];
        auto val = [&]() -> const char* {
            if (i + 1 >= argc) {
                usage();
                std::exit(2);
            }
            return argv[++i];
        };
        if (a == "--a" || a == "--b") {
            const int s = a == "--b";
            if (!parse_endpoint(val(), &o.side[s])) die("%s: want IPv4:PORT", a.c_str());
            have[s] = true;
        } else if (a == "--rate") o.rate = num("--rate", val(), 1, 1e9);
        else if (a == "--delay-ms") o.delay_ms = num("--delay-ms", val(), 0, 60000);
        else if (a == "--turnaround-ms") o.turnaround_ms = num("--turnaround-ms", val(), 0, 60000);
        else if (a == "--rx-turnaround-ms") o.rx_turnaround_ms = num("--rx-turnaround-ms", val(), 0, 60000);
        else if (a == "--ge-good-ms") o.ge_good_ms = num("--ge-good-ms", val(), 0, 86400000);
        else if (a == "--ge-bad-ms") o.ge_bad_ms = num("--ge-bad-ms", val(), 0, 86400000);
        else if (a == "--ge-bad-loss") o.ge_bad_loss = num("--ge-bad-loss", val(), 0, 1);
        else if (a == "--loss") o.loss = num("--loss", val(), 0, 1);
        else if (a == "--ber") o.ber = num("--ber", val(), 0, 0.5);
        else if (a == "--seed") o.seed = unsigned(num("--seed", val(), 0, 4294967295.0));
        else if (a == "--pcap") o.pcap = val();
        else if (a == "--stats") o.stats = val();
        else if (a == "-v") g_verbose = true;
        else if (a == "-h" || a == "--help") {
            usage();
            return 0;
        } else {
            usage();
            return 2;
        }
    }
    if (!have[0] || !have[1]) {
        usage();
        return 2;
    }
    if ((o.ge_good_ms > 0) != (o.ge_bad_ms > 0)) die("--ge-good-ms and --ge-bad-ms go together");
    struct sigaction sa {};
    sa.sa_handler = on_signal;
    sigaction(SIGINT, &sa, nullptr);
    sigaction(SIGTERM, &sa, nullptr);
    signal(SIGPIPE, SIG_IGN);

    Channel ch(std::move(o));
    ch.open();
    ch.run();
    return 0;
}
