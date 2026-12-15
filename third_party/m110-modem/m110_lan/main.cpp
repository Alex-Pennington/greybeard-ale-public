// m110_lan - MIL-STD-188-110D Appendix A LAN interface in front of the 110A modem.
//
// A DTE connects over TCP (A.5.1, the TCP data socket) or over the UDP data socket (A.5.2),
// which needs a TCP control connection first (A.5.2.1). One DTE at a time (A.4.1).
// Transmit: data from the DTE -> ModemTX (110A) or m110d::tx_audio (110D, --mode D<wid><U|S|M|L>)
// -> audio to a WAV file or raw s16le on stdout.
// Receive: audio from a WAV/raw file or stdin -> bursts found by preamble -> 110A receiver
// (AUTO) -> data to the DTE. 75 bps bursts are found by the 75 bps acquisition, which
// integrates the whole preamble (src/m110a/m75_acq.h), and end at their EOM. With a 110D --mode
// the same audio also goes to the Appendix D streaming receiver (rx_d110). Audio is read
// on its own thread, so a decode never stalls it.
// There is no radio. docs/110d-appa-lan.md lists what is implemented and what is not.

#include "api/modem.h"
#include "dsp/fir_filter.h"
#include "m110_lan/appa_proto.h"
#include "m110_lan/async_serial.h"
#include "m110a/brain_preamble.h"
#include "m110a/m75_rx.h"
#include "m110d/appd_stream.h"
#include "m110d/appd_tx.h"
#include "sync/preamble_acq.h"

#include <arpa/inet.h>
#include <fcntl.h>
#include <pthread.h>
#include <sys/stat.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <poll.h>
#include <signal.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <sys/time.h>
#include <unistd.h>

#include <algorithm>
#include <array>
#include <atomic>
#include <chrono>
#include <cmath>
#include <condition_variable>
#include <cstdarg>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <deque>
#include <fstream>
#include <map>
#include <memory>
#include <mutex>
#include <optional>
#include <random>
#include <string>
#include <thread>
#include <vector>

using namespace m110a::api;
using m110a::PreambleCorrelator;
using m110a::generate_srrc_taps;
using Clock = std::chrono::steady_clock;
constexpr auto kSinkLead = std::chrono::milliseconds(60);
namespace tcp = appa::tcp;
namespace udp = appa::udp;

namespace {

// ---------------------------------------------------------------------------------------------
// configuration
// ---------------------------------------------------------------------------------------------
enum class Duplex { FULL, HALF_TX_MASTER, HALF_RX_MASTER };

struct Config {
    std::string bind = "0.0.0.0";
    int tcp_port = 3000;  // A.4.2: configurable, 3000 suggested
    int rci_port = 3001;  // A.5.2.1 control connection for the UDP data socket
    int udp_port = 3002;
    std::string mode_name = "600S";
    std::string mode_file;
    std::string activity_feed, radio;
    bool local_tx_mode = false;
    Mode mode = Mode::M600_SHORT;
    std::string tx_out;   // file (may hold %d) or "-" for stdout
    std::string tx_format;  // wav | raw
    double tx_lead = 0.5, tx_tail = 1.0;
    std::string rx_in;    // file or "-" for stdin
    double rx_gap = 0.5;  // seconds below the burst's own end level that end a burst
    double rx_max = 120.0;  // longest burst, seconds
    double rx_threshold = 0.45;  // preamble correlation metric that starts a burst (0..1)
    bool rx_low_quality = false;  // deliver bytes the decoder scores below its quality gate
    bool rx_110d = false;       // also run the 110D receiver
    int rx_verdict_fd = -1;     // private socket to the local receive process
    bool rx_realtime = true;   // pace delivery at the over-the-air rate
    Duplex duplex = Duplex::FULL;
    uint32_t min_latency_ms = 100, max_latency_ms = 5000;  // Figure A-8, modem configuration
    tcp::InitialSetup socket_setup;
    appa::AsyncSerial serial;
    bool serial_framed() const { return socket_setup.sync == tcp::ASYNCHRONOUS && socket_setup.mode == tcp::STANDARD; }
    unsigned tx_byte_bits() const { return serial_framed() ? serial.width() : 8; }
    size_t tx_queue = 1 << 20;
    size_t rx_queue = 1 << 20;  // UDP decoded bytes awaiting delivery per reception
    double udp_set_timeout = 2.0;
    bool verbose = false;
};
Config cfg;

// The transmit waveform is a 110D one (see Wave): its audio is made whole, never live.
std::atomic<bool> g_tx_d110{false};

bool live_audio_sink() {
    return cfg.tx_out == "-" && cfg.tx_format == "raw" && !g_tx_d110.load();
}

void logf(const char* fmt, ...) {
    va_list ap;
    va_start(ap, fmt);
    fprintf(stderr, "m110_lan: ");
    vfprintf(stderr, fmt, ap);
    fprintf(stderr, "\n");
    va_end(ap);
}

// 110A modes with a data path in this repo (75 bps: docs/m110a-75bps.md). 4800L is not a 110A
// mode (ModemTX maps it to 4800S).
const std::map<std::string, Mode> kModes = {
    {"75S", Mode::M75_SHORT}, {"75L", Mode::M75_LONG}, {"150S", Mode::M150_SHORT}, {"150L", Mode::M150_LONG}, {"300S", Mode::M300_SHORT},
    {"300L", Mode::M300_LONG}, {"600S", Mode::M600_SHORT}, {"600L", Mode::M600_LONG},
    {"1200S", Mode::M1200_SHORT}, {"1200L", Mode::M1200_LONG}, {"2400S", Mode::M2400_SHORT},
    {"2400L", Mode::M2400_LONG}, {"4800S", Mode::M4800_SHORT}};

// A transmit waveform: a 110A mode, or a MIL-STD-188-110D Appendix D waveform (WID 0-13 at 3 kHz
// with one of its interleavers). Named on the command line as D<wid><U|S|M|L>: D3S is WID 3 with
// the short interleaver (docs/110d-appa-lan.md).
struct Wave {
    Mode a = Mode::M600_SHORT;
    int wid = -1;  // >= 0: a 110D waveform, and `a` is not used
    int il = 1;    // Table D-XVI: 0 ultra-short, 1 short, 2 medium, 3 long
    bool d() const { return wid >= 0; }
    bool operator==(const Wave& o) const { return d() ? o.wid == wid && o.il == il : !o.d() && o.a == a; }
};

std::optional<Wave> parse_wave(const std::string& name) {
    const auto found = kModes.find(name);
    Wave w;
    if (found != kModes.end()) { w.a = found->second; return w; }
    if (name.size() < 3 || name[0] != 'D') return std::nullopt;
    const char il = name.back();
    const std::string num = name.substr(1, name.size() - 2);
    if (num.empty() || num.size() > 2 || num.find_first_not_of("0123456789") != std::string::npos) return std::nullopt;
    const int wid = atoi(num.c_str());
    const int idx = il == 'U' ? 0 : il == 'S' ? 1 : il == 'M' ? 2 : il == 'L' ? 3 : -1;
    if (idx < 0 || !m110d::interleaver_params(wid, idx)) return std::nullopt;
    w.wid = wid;
    w.il = idx;
    return w;
}

std::string wave_name(const Wave& w) {
    if (!w.d()) return mode_name(w.a);
    return "D" + std::to_string(w.wid) + "USML"[w.il];
}

std::optional<Wave> load_tx_mode(const std::string& path) {
    std::ifstream file(path);
    std::string name, extra;
    if (!(file >> name) || file >> extra) return std::nullopt;
    return parse_wave(name);
}

// Blocking factor (A.5.1.1.9 / A.5.1.1.8): user bits per 110A interleaver block, the data rate
// times the interleaver span, 0.6 s short and 4.8 s long (MIL-STD-188-110 Table XII). 75S: 45
// bits, 75L: 360 bits.
uint32_t blocking_factor(Mode m) {
    double span = mode_is_long(m) ? 4.8 : 0.6;
    return uint32_t(std::lround(mode_bitrate(m) * span));
}

// 110D: the data rate of the WID (Table D-XLIX) and the interleaver's input bits (Table D-XVII),
// the user bits one interleaver block carries.
uint32_t wave_rate(const Wave& w) { return w.d() ? uint32_t(m110d::wid_data_rate(w.wid)) : uint32_t(mode_bitrate(w.a)); }
uint32_t wave_bf(const Wave& w) {
    return w.d() ? uint32_t(m110d::interleaver_params(w.wid, w.il)->input_bits) : blocking_factor(w.a);
}
// One blocking factor of the waveform on the air, milliseconds
int64_t wave_span_ms(const Wave& w) {
    if (w.d()) return int64_t(std::lround(1000.0 * double(wave_bf(w)) / double(wave_rate(w))));
    return mode_is_long(w.a) ? 4800 : 600;
}

// Table A-XVII by data rate.
void fec_nk(uint32_t rate, int& n, int& k) {
    if (rate <= 2400) { n = 6; k = 2; }
    else if (rate <= 28800) { n = 7; k = 4; }
    else { n = 8; k = 5; }
}

// A.5.2.4.2 timestamp, as the appendix's code computes it
uint32_t udp_timestamp() {
    struct timeval tv;
    gettimeofday(&tv, nullptr);
    return uint32_t((tv.tv_sec % 3600) * 1000000u + tv.tv_usec);
}

bool send_all(int fd, const std::vector<uint8_t>& b) {
    size_t off = 0;
    while (off < b.size()) {
        ssize_t n = ::send(fd, b.data() + off, b.size() - off, MSG_NOSIGNAL);
        if (n <= 0) return false;
        off += size_t(n);
    }
    return true;
}

// ---------------------------------------------------------------------------------------------
// audio sink (transmit) and source (receive)
// ---------------------------------------------------------------------------------------------
int g_audio_out_fd = -1;  // the original stdout; fd 1 is pointed at stderr for library prints
int g_tx_count = 0;

std::vector<int16_t> to_pcm(const std::vector<float>& sig) {
    double e = 0;
    for (float v : sig) e += double(v) * v;
    double rms = std::sqrt(e / std::max<size_t>(1, sig.size()));
    float g = rms > 0 ? float((7000.0 / 32768.0) / rms) : 0.f;  // MS-DMT reference level
    std::vector<int16_t> out(size_t(cfg.tx_lead * 48000), 0);
    for (float v : sig) {
        long s = std::lround(v * g * 32767.0f);
        out.push_back(int16_t(std::max(-32768L, std::min(32767L, s))));
    }
    out.resize(out.size() + size_t(cfg.tx_tail * 48000), 0);
    return out;
}

bool write_audio(const std::vector<int16_t>& pcm) {
    g_tx_count++;
    std::vector<uint8_t> b;
    bool wav = cfg.tx_format == "wav";
    if (wav) {
        auto u32 = [&](uint32_t v) { for (int i = 0; i < 4; i++) b.push_back(uint8_t(v >> (8 * i))); };
        auto u16 = [&](uint16_t v) { b.push_back(uint8_t(v)); b.push_back(uint8_t(v >> 8)); };
        uint32_t data = uint32_t(pcm.size() * 2);
        b.insert(b.end(), {'R', 'I', 'F', 'F'}); u32(36 + data); b.insert(b.end(), {'W', 'A', 'V', 'E'});
        b.insert(b.end(), {'f', 'm', 't', ' '}); u32(16); u16(1); u16(1); u32(48000); u32(96000); u16(2); u16(16);
        b.insert(b.end(), {'d', 'a', 't', 'a'}); u32(data);
    }
    for (int16_t s : pcm) { b.push_back(uint8_t(s)); b.push_back(uint8_t(uint16_t(s) >> 8)); }
    if (cfg.tx_out == "-") {
        size_t off = 0;
        while (off < b.size()) {
            ssize_t n = ::write(g_audio_out_fd, b.data() + off, b.size() - off);
            if (n <= 0) return false;
            off += size_t(n);
        }
        return true;
    }
    std::string path = cfg.tx_out;
    size_t p = path.find("%d");
    if (p != std::string::npos) path.replace(p, 2, std::to_string(g_tx_count));
    std::string tmp = path + ".part";
    FILE* f = fopen(tmp.c_str(), "wb");
    if (!f) return false;
    bool ok = fwrite(b.data(), 1, b.size(), f) == b.size();
    ok = (fclose(f) == 0) && ok;
    // written whole, then renamed, so a reader never sees a partial file
    return ok && rename(tmp.c_str(), path.c_str()) == 0;
}

// ---------------------------------------------------------------------------------------------
// the modem
// ---------------------------------------------------------------------------------------------
enum class TxSt { FLUSHED, ARMED_NOT_READY, ARMED_READY, STARTED, DRAINING_OK, DRAINING_FORCED };
enum class RxSt { NO_CARRIER, CARRIER_DETECTED, RECEIVING };

uint8_t tcp_tx_state(TxSt s) {  // Table A-V
    switch (s) {
        case TxSt::FLUSHED: return tcp::FLUSHED;
        case TxSt::ARMED_NOT_READY: return tcp::ARMED_NOT_READY;
        case TxSt::ARMED_READY: return tcp::ARMED_READY;
        case TxSt::STARTED: return tcp::STARTED;
        case TxSt::DRAINING_OK: return tcp::DRAINING_OK;
        default: return tcp::DRAINING_FORCED;
    }
}
uint8_t udp_tx_state(TxSt s) {  // Table A-XIV
    switch (s) {
        case TxSt::FLUSHED: return udp::TX_FLUSHED;
        case TxSt::ARMED_NOT_READY: case TxSt::ARMED_READY: return udp::TX_QUEUEING;
        case TxSt::STARTED: return udp::TX_STARTED;
        default: return udp::TX_DRAINING;
    }
}

// One burst from the air, from preamble sync until its data is delivered and the burst is
// over, or it is dropped. Its bytes arrive block by block as the streaming decoder decodes them
// (DECODING, data growing); READY once no more will come; FAILED with none. The carrier stays
// up until the burst is also over on the air (air_done): the data can be complete, at the EOM,
// while the far transmitter is still sending its flush bits and tail.
enum class RxVerdict : uint8_t { ACCEPTED = 1, QUALITY_REJECTED = 2, DECODE_FAILED = 3, ABORTED = 4, NO_EOM = 5 };

struct Reception {
    uint64_t id = 0;  // the scanner's burst number; 0 for none
    Mode mode = Mode::AUTO;
    std::string label;            // a 110D reception's waveform name (mode is not used)
    long long appd_start = 0;     // preamble, in input samples
    uint32_t rate = 0, bf = 0;
    uint32_t pk = 0;              // bits of one TCP data packet when bf is too many for one; 0 is bf
    Clock::time_point sync_at;  // when the preamble was synchronised
    enum St { DECODING, READY, FAILED } st = DECODING;
    bool air_done = false;         // the burst has ended and its decode is over
    bool data_started = false;
    std::vector<uint8_t> data;
    std::optional<float> quality_db;  // weakest delivered block, or the whole-burst score
    bool cut = false;              // delivery ended at a block below the quality gate
    appa::AsyncSerialReader serial_reader;
    tcp::PacketId last_tcp_id{};
    RxVerdict verdict = RxVerdict::DECODE_FAILED;
    bool last_sent = false;        // the TCP packet with LAST (or FIRST_AND_LAST) has gone
    Clock::time_point first_sent;  // when the first data packet went
};

std::string rx_name(const Reception& r) { return r.label.empty() ? mode_name(r.mode) : r.label; }

struct InSet {  // one interleaver set of an inbound UDP transfer
    std::vector<std::vector<uint8_t>> pk;
    std::vector<bool> have;
    size_t per = 0;
    int n = 0, k = 0;
    bool last = false;
    Clock::time_point first_seen;
};

class Modem {
public:
    std::mutex mu;
    std::condition_variable cv;
    std::atomic<bool> stop{false};

    // ---- DTE ownership (A.4.1: one DTE at a time) ----
    int tcp_fd = -1;
    bool tcp_established = false;
    Clock::time_point tcp_last_sent, tcp_last_rx_data, tcp_last_status;
    uint64_t pkt_id_counter = 0;

    int rci_fd = -1;
    bool udp_have_dte = false;
    sockaddr_in udp_dte{};
    bool in_control = false;
    int udp_fd = -1;
    uint32_t session = 0;
    bool session_adopted = false;
    std::optional<uint32_t> previous_reload_session;
    bool awaiting_reload_session = false;
    uint16_t status_seq = 0;
    Clock::time_point udp_last_status, udp_last_ping_sent, udp_last_ping_reply;
    bool udp_ping_timeout = false;
    uint8_t udp_error = 0;
    std::vector<uint8_t> last_status_fields;
    // inbound UDP transfer (DTE -> modem)
    bool in_active = false;
    uint16_t in_tid = 0;
    bool have_done_tid = false;
    uint16_t done_tid = 0;
    std::map<uint32_t, InSet> in_sets;
    uint32_t in_next_set = 0;
    std::vector<uint8_t> in_stream;
    bool in_holdoff = false;
    uint16_t in_dropped = 0;
    std::deque<double> jitter_win;
    bool cmd_seq_seen = false;
    uint16_t last_cmd_seq = 0;
    // outbound UDP transfer (modem -> DTE)
    uint16_t out_tid = 0;

    // ---- transmitter ----
    TxSt tx = TxSt::FLUSHED;
    Wave tx_wave;
    bool tx_output_active = false;
    std::vector<uint8_t> txq;
    bool have_first = false, got_last = false;
    uint64_t tx_generation = 0;
    bool tx_live = false;
    size_t tx_residual_bits = 0;
    Clock::time_point tx_audio_end;
    uint16_t tx_tid = 0;  // UDP current transfer id reported in status

    // ---- receiver ----
    RxSt rx = RxSt::NO_CARRIER;
    std::deque<Reception> rx_pending;
    Reception cur;
    size_t deliver_off = 0;
    int deliver_idx = 0;
    Clock::time_point next_deliver;
    // UDP delivery: whole sets precomputed
    std::vector<uint8_t> out_stream;  // the data so far; framed (EOM, padding) once complete
    bool out_framed = false;
    size_t out_set_bytes = 0, out_per = 0, out_sets_sent = 0;
    int out_n = 0, out_k = 0;
    uint16_t out_seq = 0;

    bool dte() const { return tcp_established || udp_have_dte; }
    bool dte_busy() const { return tcp_fd >= 0 || rci_fd >= 0; }

    // ======================= TCP =======================
    void tcp_send(const std::vector<uint8_t>& b) {
        if (tcp_fd < 0) return;
        if (send_all(tcp_fd, b)) tcp_last_sent = Clock::now();
        else ::shutdown(tcp_fd, SHUT_RDWR);
    }
    void tcp_status() {
        uint32_t critical_ms = 0, critical_bytes = 0;
        if (tx_live && tx == TxSt::STARTED) {
            const auto block_bits = wave_bf(tx_wave);
            const auto width = cfg.tx_byte_bits();
            const size_t bits = txq.size() * width + tx_residual_bits;
            const auto buffered_ms = (bits / block_bits) * wave_span_ms(tx_wave);
            const auto audio_ms = std::chrono::duration_cast<std::chrono::milliseconds>(
                tx_audio_end - Clock::now() - kSinkLead).count();
            critical_ms = uint32_t(std::max<int64_t>(1, audio_ms + int64_t(buffered_ms)));
            critical_bytes = uint32_t((block_bits - bits % block_bits + width - 1) / width);
        }
        tcp_send(tcp::tx_status(tcp_tx_state(tx), uint32_t(cfg.tx_queue - txq.size()),
                               uint32_t(txq.size()), critical_ms, critical_bytes));
        tcp_last_status = Clock::now();
    }
    tcp::PacketId next_pid() {
        tcp::PacketId id{};
        uint64_t c = ++pkt_id_counter;
        for (int i = 0; i < 8; i++) id[11 - i] = uint8_t(c >> (8 * i));
        return id;
    }
    void carrier_packet() {
        if (!tcp_established) return;
        if (rx == RxSt::NO_CARRIER) tcp_send(tcp::carrier_detect(tcp::NO_CARRIER, 0, 0));
        else tcp_send(tcp::carrier_detect(tcp::CARRIER_DETECTED, cur.rate, cur.bf));
    }

    // ======================= transmitter (both interfaces) =======================
    void status_changed() {
        if (tcp_established) tcp_status();
        if (udp_have_dte) udp_status(false);
    }
    void tx_reset() {
        tx = TxSt::FLUSHED;
        ++tx_generation;
        tx_live = false;
        tx_residual_bits = 0;
        txq.clear();
        have_first = got_last = false;
    }
    void change_tx_mode(Wave mode) {
        if (mode == tx_wave) return;
        tx_wave = mode;
        g_tx_d110 = mode.d();
        tx_reset();
        if (tcp_established) {
            tcp_established = false;
            ::shutdown(tcp_fd, SHUT_RDWR);
        }
        if (udp_have_dte) {
            previous_reload_session = session;
            awaiting_reload_session = true;
            session = (session + 1) & 0x00ffffff;
            session_adopted = true;
            in_active = false;
            in_holdoff = false;
            have_done_tid = false;
            in_sets.clear();
            in_stream.clear();
            in_dropped = 0;
            jitter_win.clear();
            cmd_seq_seen = false;
            udp_ping_timeout = false;
            udp_last_ping_reply = Clock::now();
            udp_status(true);
        }
        cv.notify_all();
    }

    // 141B Appendix A, A.5.5.3.5.2: data sent or received. Report progress on
    // gale-rx's live socket under mu, never waiting for a reader or an answer.
    Clock::time_point next_activity{};
    void activity(const char* direction) {
        if (cfg.activity_feed.empty() || Clock::now() < next_activity) return;
        next_activity = Clock::now() + std::chrono::seconds(1);
        sockaddr_un addr{};
        addr.sun_family = AF_UNIX;
        std::strcpy(addr.sun_path, cfg.activity_feed.c_str());
        int fd = ::socket(AF_UNIX, SOCK_SEQPACKET | SOCK_NONBLOCK | SOCK_CLOEXEC, 0);
        if (fd < 0) return;
        if (::connect(fd, reinterpret_cast<sockaddr*>(&addr), sizeof addr) == 0) {
            std::string msg = "{\"radio\":\"" + cfg.radio + "\",\"appa_activity\":\"" + direction + "\"}";
            ::send(fd, msg.data(), msg.size(), MSG_NOSIGNAL);
        }
        ::close(fd);
    }

    void enter_started() {
        if (!txq.empty() || !in_stream.empty()) activity("tx");
        tx = TxSt::STARTED;
        // A.5.1.2.7.1: half-duplex transmitter master aborts a reception in progress
        if (cfg.duplex == Duplex::HALF_TX_MASTER && rx != RxSt::NO_CARRIER) abort_reception();
        if (cfg.duplex != Duplex::FULL) rx_pending.clear();
    }
    void enter_draining() {
        tx = TxSt::DRAINING_OK;
        cv.notify_all();  // wakes the encoder
    }
    // Rx master: an armed transmitter waits for the receiver (A.5.1.2.7.2)
    void rx_went_idle() {
        if (cfg.duplex == Duplex::HALF_RX_MASTER && tx == TxSt::ARMED_NOT_READY) {
            tx = TxSt::ARMED_READY;
            status_changed();
        }
        if (cfg.duplex == Duplex::HALF_RX_MASTER) udp_try_start();
    }

    // A.5.1.2.5 step 1-3
    void tcp_arm() {
        if (tx != TxSt::FLUSHED) { tcp_status(); return; }
        bool busy_rx = cfg.duplex == Duplex::HALF_RX_MASTER && rx != RxSt::NO_CARRIER;
        tx = busy_rx ? TxSt::ARMED_NOT_READY : TxSt::ARMED_READY;
        have_first = got_last = false;
        txq.clear();
        tcp_status();
    }
    // A.5.1.2.5 steps 5-6, A.5.1.2.7.2
    void tcp_start() {
        if (tx == TxSt::ARMED_READY) {
            enter_started();
            tx_live = live_audio_sink();
            tx_audio_end = Clock::now() + std::chrono::milliseconds(
                int64_t(cfg.tx_lead * 1000) + wave_span_ms(tx_wave));
            cv.notify_all();
            tcp_status();
            if (got_last) { enter_draining(); tcp_status(); }
        } else {
            tcp_status();
        }
    }
    // A.5.1.1.5, A.5.1.1.6, A.5.1.2.5 steps 4, 10, 12. Returns false when the session closed
    // while waiting for queue space.
    bool tcp_data(std::unique_lock<std::mutex>& lk, const std::vector<uint8_t>& p) {
        uint8_t order = p[1];
        tcp::PacketId id;
        std::memcpy(id.data(), &p[2], 12);
        size_t n = p.size() - 14;
        if (tx_live && tx == TxSt::DRAINING_FORCED) {
            tcp_send(tcp::nack(tcp::UNDERRUN, id));
            return true;
        }
        bool armed = tx == TxSt::ARMED_READY || tx == TxSt::ARMED_NOT_READY || tx == TxSt::STARTED;
        if (!armed) { tcp_send(tcp::nack(tcp::NOT_ARMED, id)); return true; }
        bool first = order == tcp::FIRST_ONLY || order == tcp::FIRST_AND_LAST;
        bool last = order == tcp::FIRST_AND_LAST || order == tcp::LAST;
        if (first && have_first) { tcp_send(tcp::nack(tcp::MULTIPLE_FIRST, id)); return true; }
        if (!first && !have_first) { tcp_send(tcp::nack(tcp::MISSING_FIRST, id)); return true; }
        if (got_last) { tcp_send(tcp::nack(tcp::MISSING_FIRST, id)); return true; }
        // step 10: never insert while the free space is below the maximum packet data size;
        // the reader stops reading, so the DTE's socket blocks
        int fd = tcp_fd;
        cv.wait(lk, [&] { return stop || !tcp_established || tcp_fd != fd || cfg.tx_queue - txq.size() >= tcp::kMaxData; });
        if (stop || !tcp_established || tcp_fd != fd) return false;
        if (!(tx == TxSt::ARMED_READY || tx == TxSt::ARMED_NOT_READY || tx == TxSt::STARTED)) {
            tcp_send(tcp::nack(tcp::NOT_ARMED, id));
            return true;
        }
        if (first) have_first = true;
        txq.insert(txq.end(), p.begin() + 14, p.begin() + 14 + n);
        cv.notify_all();
        if (n && tx == TxSt::STARTED) activity("tx");
        if (last) got_last = true;
        if (got_last && tx == TxSt::STARTED) enter_draining();
        tcp_status();  // A.5.1.1.7: unsolicited when the queues change
        return true;
    }

    // ======================= receiver =======================
    void rx_tcp_data(uint8_t order, const uint8_t* data, size_t size) {
        cur.last_tcp_id = next_pid();
        tcp_send(tcp::data_transfer(order, cur.last_tcp_id, data, size));
    }

    void rx_tcp_verdict(RxVerdict verdict) {
        if (!tcp_established || cfg.rx_verdict_fd < 0 || cur.last_tcp_id == tcp::PacketId{}) return;
        // The private record uses the last packet's Appendix A ID. Write it before NO CARRIER
        // so the DTE can look it up immediately. A full or closed socket must never stall RX.
        std::array<char, 64> record{};
        std::copy(cur.last_tcp_id.begin(), cur.last_tcp_id.end(), record.begin());
        record[12] = static_cast<char>(verdict);
        size_t size = 13;
        if (verdict == RxVerdict::ACCEPTED && cur.quality_db) {
            const int n = snprintf(record.data() + size, record.size() - size, "%.6g", *cur.quality_db);
            if (n > 0 && static_cast<size_t>(n) < record.size() - size) size += n;
        }
        if (!cur.label.empty()) {
            const int n = snprintf(record.data() + size, record.size() - size, " %s %lld",
                                   cur.label.c_str(), cur.appd_start);
            if (n > 0 && static_cast<size_t>(n) < record.size() - size) size += n;
        } else if (cur.mode == Mode::M600_HARRIS || cur.mode == Mode::M1200_HARRIS) {
            // Carrier Detect gives these preambles the same rate and span as short data.
            const int n = snprintf(record.data() + size, record.size() - size, " %s", mode_name(cur.mode).c_str());
            if (n > 0 && static_cast<size_t>(n) < record.size() - size) size += n;
        }
        if (::send(cfg.rx_verdict_fd, record.data(), size, MSG_DONTWAIT | MSG_NOSIGNAL)
                != static_cast<ssize_t>(size))
            logf("rx: could not report the local decode verdict");
    }

    void abort_reception() {
        if (rx == RxSt::NO_CARRIER) return;
        if (tcp_established) {
            // A.5.1.2.6 step 6: a LAST packet, then NO_CARRIER
            rx_tcp_data(deliver_idx == 0 ? tcp::FIRST_AND_LAST : tcp::LAST, nullptr, 0);
        }
        if (udp_have_dte) {
            // Table A-XVI: issue a LAST packet. The rest of the stream is replaced by one
            // interleaver set holding the EOM, flagged as the last set.
            std::vector<uint8_t> done(out_stream.begin(), out_stream.begin() + std::min(out_stream.size(), out_sets_sent * out_set_bytes));
            std::vector<uint8_t> eom = appa::rs::frame_stream({}, out_set_bytes);
            done.insert(done.end(), eom.begin(), eom.end());
            out_stream = done;
            out_framed = true;
            udp_send_set();
        }
        rx_tcp_verdict(RxVerdict::ABORTED);
        cur = Reception{};  // its decode result, when it comes, is dropped
        rx = RxSt::NO_CARRIER;
        carrier_packet();
        if (udp_have_dte) udp_status(true);
        rx_went_idle();
    }
    // The scanner has synchronised on a preamble and read the mode from it. Returns false when
    // the burst is not taken (no DTE; or half duplex with the transmitter on, A.5.1.2.7).
    bool rx_sync(Reception r) {
        if (!dte()) {
            logf("rx: %s preamble, no DTE: burst dropped", rx_name(r).c_str());
            return false;
        }
        if (cfg.duplex != Duplex::FULL &&
            (tx == TxSt::STARTED || tx == TxSt::DRAINING_OK || tx == TxSt::DRAINING_FORCED)) {
            logf("rx: transmitter active in half duplex, burst dropped");
            return false;
        }
        rx_pending.push_back(std::move(r));
        deliver_tick();  // CARRIER DETECTED now if the receiver is idle, not on the next tick
        return true;
    }
    // The reception of burst id, while it is held; null when it is not (aborted, its DTE gone)
    Reception* held(uint64_t id) {
        if (rx != RxSt::NO_CARRIER && cur.id == id) return &cur;
        for (auto& p : rx_pending) if (p.id == id) return &p;
        return nullptr;
    }
    bool udp_rx_room(Reception& reception, size_t added) {
        if (!udp_have_dte) return true;
        const size_t delivered = &reception == &cur ? out_sets_sent * out_set_bytes : 0;
        const size_t queued = reception.data.size() - std::min(delivered, reception.data.size());
        if (added <= cfg.rx_queue - std::min(queued, cfg.rx_queue)) return true;
        udp_error |= udp::kErrRxOverrun;
        reception.st = Reception::FAILED;
        reception.cut = true;
        reception.verdict = RxVerdict::DECODE_FAILED;
        udp_status(true);
        return false;
    }
    // The decoder's verdict on burst id (a whole-burst decode). A burst no longer held is ignored.
    void rx_result(uint64_t id, bool ok, std::vector<uint8_t> data,
                   std::optional<float> quality = {}, bool no_eom = false) {
        Reception* r = held(id);
        if (!r) return;
        if (!udp_rx_room(*r, data.size())) {
            r->air_done = true;
            deliver_tick();
            return;
        }
        r->st = ok ? Reception::READY : Reception::FAILED;
        r->verdict = no_eom ? RxVerdict::NO_EOM : ok ? RxVerdict::ACCEPTED : RxVerdict::DECODE_FAILED;
        if (ok && quality && std::isfinite(*quality)) r->quality_db = *quality;
        if (ok && cfg.serial_framed()) {
            ok = r->serial_reader.append(cfg.serial, data, r->data) && r->serial_reader.complete();
            if (!ok) {
                logf("rx: asynchronous framing error");
                r->verdict = RxVerdict::DECODE_FAILED;
                r->st = r->data.empty() ? Reception::FAILED : Reception::READY;
            }
        } else {
            r->data = std::move(data);
        }
        r->air_done = true;  // decoded whole, after the burst ended
        deliver_tick();
    }
    // One decoded interleaver block of burst id: its bytes, and whether it is the last
    void rx_block(uint64_t id, const std::vector<uint8_t>& bytes, bool last, float quality) {
        Reception* r = held(id);
        if (!r || r->st != Reception::DECODING) return;
        if (!udp_rx_room(*r, bytes.size())) return;
        if (!bytes.empty() && std::isfinite(quality) && (!r->quality_db || quality < *r->quality_db))
            r->quality_db = quality;
        if (cfg.serial_framed()) {
            if (!r->serial_reader.append(cfg.serial, bytes, r->data) || (last && !r->serial_reader.complete())) {
                logf("rx: asynchronous framing error");
                rx_cut(id, false);
                return;
            }
        } else {
            r->data.insert(r->data.end(), bytes.begin(), bytes.end());
        }
        if (last) r->st = r->data.empty() ? Reception::FAILED : Reception::READY;
        deliver_tick();
    }
    // A block of burst id fell below the quality gate: what was received before it is all
    // that is delivered (the delivery ends after it with LAST, A.5.1.2.6 step 6; NO CARRIER
    // follows once the burst is over)
    void rx_cut(uint64_t id, bool below_quality) {
        Reception* r = held(id);
        if (!r || r->st != Reception::DECODING) return;
        r->cut = true;
        r->verdict = below_quality ? RxVerdict::QUALITY_REJECTED : RxVerdict::DECODE_FAILED;
        r->st = r->data.empty() ? Reception::FAILED : Reception::READY;
        deliver_tick();
    }
    // The burst id is over on the air and its decode is done: whatever is not yet complete
    // ends here, and NO CARRIER can follow the last packet
    void rx_end(uint64_t id, bool ok) {
        Reception* r = held(id);
        if (!r) return;
        if (cfg.serial_framed() && !r->serial_reader.complete()) ok = false;
        if (!r->cut) r->verdict = ok ? RxVerdict::ACCEPTED : RxVerdict::DECODE_FAILED;
        if (r->st == Reception::DECODING)
            r->st = r->data.empty() && !r->data_started ? Reception::FAILED : Reception::READY;
        r->air_done = true;
        deliver_tick();
    }
    void start_reception(Reception r) {
        cur = std::move(r);
        rx = RxSt::CARRIER_DETECTED;  // A.5.1.2.6 step 2: the preamble is read
        deliver_off = 0;
        deliver_idx = 0;
        carrier_packet();
        if (udp_have_dte) {
            fec_nk(cur.rate, out_n, out_k);
            out_per = appa::rs::bytes_per_packet(cur.bf, out_k);
            out_set_bytes = appa::rs::user_bytes_per_set(out_per, out_k);
            out_stream.clear();  // framed once the data is complete
            out_framed = false;
            out_sets_sent = 0;
            out_seq = 0;
            out_tid = uint16_t(out_tid + 1);
            udp_status(true);
        }
        logf("rx: carrier detected, %s %u bps, blocking factor %u", rx_name(cur).c_str(), cur.rate, cur.bf);
    }
    void end_reception() {
        rx_tcp_verdict(cur.verdict);
        rx = RxSt::NO_CARRIER;  // A.5.1.2.6 step 7
        cur = Reception{};
        carrier_packet();
        if (udp_have_dte) udp_status(true);
        rx_went_idle();
    }
    // Called from the timer thread, and on sync and decode results. Carrier stays up from preamble
    // sync through the decode ("processing data from the air", Table A-VI) and the delivery.
    //
    // The data goes one blocking factor at a time as the decoder delivers it: a chunk once its
    // bytes are all decoded (and, before the last block, at least one byte after it is known
    // to follow, so it is not the last), the last chunk with LAST once the decoder says no
    // more will come. Paced at the air rate: chunk i (i >= 1) no sooner than i - 1 blocking
    // factors after the first went (--rx-fast: no pacing). A stream fed in real time delivers
    // each chunk as it decodes; a whole-burst decode, or input faster than the air, delivers
    // the first two at once and then one per blocking factor.
    void deliver_tick() {
        if (rx == RxSt::NO_CARRIER) {
            if (rx_pending.empty() || !dte()) return;
            Reception r = std::move(rx_pending.front());
            rx_pending.pop_front();
            start_reception(std::move(r));
        }
        if (cur.st == Reception::FAILED || (cur.st == Reception::READY && cur.data.empty() && !cur.data_started)) {
            if (cur.air_done) {
                // Give the private capture client an ID for an empty Appendix D reception.
                if (!cur.label.empty() && tcp_established && cfg.rx_verdict_fd >= 0)
                    rx_tcp_data(tcp::FIRST_AND_LAST, nullptr, 0);
                end_reception();
            }
            return;
        }
        const bool complete = cur.st == Reception::READY;
        if (!complete && (cur.data.empty() || cfg.socket_setup.sync == tcp::SYNCHRONOUS)) return;
        if (cur.last_sent || (udp_have_dte && !tcp_established && out_framed &&
                              out_sets_sent * out_set_bytes >= out_stream.size())) {
            if (cur.air_done) end_reception();  // all delivered: NO CARRIER once the burst is over
            return;
        }
        if (!cur.data_started) {
            cur.data_started = true;
            logf("rx: %s %u bps, first data", rx_name(cur).c_str(), cur.rate);
        }
        if (cfg.rx_realtime && deliver_idx > 0 && Clock::now() < next_deliver) return;
        const uint32_t chunk_bits = cur.pk ? cur.pk : cur.bf;  // one data packet's bits
        const double block_s = double(chunk_bits) / double(cur.rate);
        bool sent = false, done = false;
        if (tcp_established) {
            // One packet per blocking factor (A.5.1.1.8: "data chunks equal to this value", in
            // bits), and packets carry whole bytes (A.5.1.2.8.2: "8-bit byte alignment"). The
            // appendix does not say how to frame a chunk that is not a whole number of bytes
            // (75S: 45 bits, 150S: 90, 300S: 180). Chunk i carries the bytes that end inside it:
            // bytes floor(bf*i/8) to floor(bf*(i+1)/8). So the delivery rate is the air rate,
            // and a whole-byte blocking factor gives bf/8 bytes per packet, as before.
            const size_t total = cur.data.size();
            const unsigned dte_byte_bits = cfg.serial_framed() ? cfg.serial.width() : 8;
            auto upto = [&](size_t i) { return std::min(total, size_t(uint64_t(chunk_bits) * i / dte_byte_bits)); };
            const size_t i = size_t(deliver_idx);
            size_t end;
            bool last;
            if (complete) {
                const size_t npk = std::max<size_t>(1, (total * dte_byte_bits + chunk_bits - 1) / chunk_bits);
                if (i >= npk) {
                    // every byte went in packets that were not marked last (the delivery was
                    // cut at a block below the quality gate): end it with an empty LAST
                    rx_tcp_data(i == 0 ? tcp::FIRST_AND_LAST : tcp::LAST, nullptr, 0);
                    cur.last_sent = true;
                    if (cur.air_done) end_reception();
                    return;
                }
                end = i + 1 >= npk ? total : upto(i + 1);
                last = i + 1 >= npk;
            } else {
                // a chunk not yet whole waits; a whole one before the last block is not the last
                const size_t want = size_t(uint64_t(chunk_bits) * (i + 1) / dte_byte_bits);
                if (total < want) return;
                end = want;
                last = false;
            }
            deliver_off = upto(i);
            size_t len = end - deliver_off;
            uint8_t order = i == 0 ? (last ? tcp::FIRST_AND_LAST : tcp::FIRST_ONLY)
                                   : (last ? tcp::LAST : tcp::CONTINUATION);
            rx_tcp_data(order, cur.data.data() + deliver_off, len);
            deliver_off += len;
            deliver_idx++;
            cur.last_sent = last;
            sent = true;
            done = last;
        } else if (udp_have_dte) {
            if (complete && !out_framed) {
                out_stream = appa::rs::frame_stream(cur.data, out_set_bytes);
                out_framed = true;
            } else if (!out_framed) {
                out_stream = cur.data;
            }
            const size_t s0 = out_sets_sent;
            if (out_framed || (s0 + 1) * out_set_bytes <= out_stream.size()) {
                udp_send_set();
                sent = out_sets_sent > s0;
                if (sent) deliver_idx++;
            }
            if (!sent && !out_framed && out_sets_sent && cfg.rx_realtime) {
                // Allow one delivery interval for decode and scheduler jitter.
                const auto grace = std::chrono::microseconds(
                    int64_t(out_set_bytes * 8000000.0 / cur.rate));
                if (Clock::now() >= next_deliver + grace && !(udp_error & udp::kErrRxUnderrun)) {
                    udp_error |= udp::kErrRxUnderrun;
                    udp_status(true);
                }
            }
            done = out_framed && out_sets_sent * out_set_bytes >= out_stream.size();
        } else {
            done = complete;
            if (done) cur.last_sent = true;
        }
        if (sent) {
            if (udp_have_dte && (udp_error & (udp::kErrRxUnderrun | udp::kErrRxOverrun))) {
                udp_error &= uint8_t(~(udp::kErrRxUnderrun | udp::kErrRxOverrun));
                udp_status(true);
            }
            if (!cur.data.empty()) activity("rx");
            rx = RxSt::RECEIVING;  // the receive interleaver has filled
            if (deliver_idx == 1) cur.first_sent = Clock::now();
            double per = udp_have_dte && !tcp_established ? double(out_set_bytes * 8) / double(cur.rate) : block_s;
            // chunk deliver_idx no sooner than deliver_idx - 1 chunks after the first
            next_deliver = cur.first_sent + std::chrono::microseconds(long(per * 1e6 * double(deliver_idx - 1)));
        }
        if (done && cur.air_done) end_reception();
    }

    // ======================= UDP =======================
    void udp_send(uint8_t type, const std::vector<uint8_t>& payload) {
        if (!udp_have_dte || udp_fd < 0) return;
        auto b = udp::packet(type, session, payload);
        ::sendto(udp_fd, b.data(), b.size(), 0, reinterpret_cast<sockaddr*>(&udp_dte), sizeof udp_dte);
    }
    void udp_send_set() {
        size_t s = out_sets_sent;
        if (s * out_set_bytes >= out_stream.size()) return;
        bool first = s == 0, last = out_framed && (s + 1) * out_set_bytes >= out_stream.size();
        auto pk = appa::rs::encode_set(&out_stream[s * out_set_bytes], out_per, out_n, out_k);
        for (int j = 0; j < out_n; j++) {
            udp::DataHeader h;
            h.transfer_id = out_tid;
            h.seq = out_seq++;
            h.control = uint8_t((first ? udp::kCvFirstSet : 0) | (last ? udp::kCvLastSet : 0));
            h.n = uint8_t(out_n);
            h.k = uint8_t(out_k);
            h.rate = cur.rate;
            h.bf = cur.bf;
            h.timestamp = udp_timestamp();
            // A.5.2.6.6 step 3: the first interleaver set as ENHANCED ENCODED DATA
            udp_send(first ? udp::ENHANCED_ENCODED_DATA : udp::ENCODED_DATA,
                     udp::data_payload(first, h, pk[j].data(), pk[j].size()));
        }
        out_sets_sent++;
    }
    std::vector<uint8_t> status_fields() {
        udp::StatusReply s;
        s.transfer_id = tx_tid;
        s.error = udp_error;
        bool cd = rx != RxSt::NO_CARRIER;
        s.status = udp::status_vector(rx == RxSt::NO_CARRIER ? udp::RX_FLUSHED : udp::RX_STARTED, cd, udp_tx_state(tx), in_control);
        s.dropped = in_dropped;
        double jit = 0;
        if (jitter_win.size() > 1) {
            double m = 0, v = 0;
            for (double d : jitter_win) m += d;
            m /= double(jitter_win.size());
            for (double d : jitter_win) v += (d - m) * (d - m);
            jit = std::sqrt(v / double(jitter_win.size()));
        }
        s.jitter = uint16_t(std::min(65535.0, jit));
        size_t fill = udp_tx_fill();  // A.5.2.6.5 step 5
        s.tx_fill = uint32_t(fill);
        s.tx_space = uint32_t(cfg.tx_queue > fill ? cfg.tx_queue - fill : 0);
        if (rx != RxSt::NO_CARRIER) { s.rx_rate = cur.rate; s.rx_bf = cur.bf; }
        s.tx_rate = wave_rate(tx_wave);
        s.tx_bf = wave_bf(tx_wave);
        return udp::status_payload(s);
    }
    // A.5.2.4.1: on any field change, or 500 ms since the last
    void udp_status(bool force) {
        if (!udp_have_dte) return;
        auto f = status_fields();
        std::vector<uint8_t> cmp(f.begin() + 2, f.end());  // without the sequence number
        bool due = Clock::now() - udp_last_status >= std::chrono::milliseconds(500);
        if (!force && !due && cmp == last_status_fields) return;
        uint16_t seq = status_seq++;
        f[0] = uint8_t(seq >> 8); f[1] = uint8_t(seq);
        last_status_fields = cmp;
        udp_send(udp::STATUS_REPLY, f);
        udp_last_status = Clock::now();
    }
    void udp_try_start() {
        // A.5.2.6.5 step 3: start once a set is buffered and the holdoff flag is clear
        if (tx != TxSt::ARMED_READY && tx != TxSt::ARMED_NOT_READY) return;
        if (in_stream.empty() && in_next_set == 0) return;
        if (in_holdoff) return;
        if (cfg.duplex == Duplex::HALF_RX_MASTER && rx != RxSt::NO_CARRIER) { tx = TxSt::ARMED_NOT_READY; return; }
        enter_started();
        tx_live = live_audio_sink();
        cv.notify_all();
        udp_status(true);
    }
    void udp_clear_transfer() {
        in_stream.clear();
        in_sets.clear();
        in_active = false;
        have_done_tid = true;
        done_tid = in_tid;
    }
    void udp_transfer_end(bool ok) {
        if (ok && !appa::rs::strip_eom(in_stream)) logf("udp: last set has no EOM; sending the data as received");
        txq.insert(txq.end(), in_stream.begin(), in_stream.end());
        udp_clear_transfer();
        if (tx == TxSt::FLUSHED || tx == TxSt::ARMED_READY || tx == TxSt::ARMED_NOT_READY) {
            enter_started();
            tx_live = live_audio_sink();
        }
        tx = ok ? TxSt::DRAINING_OK : TxSt::DRAINING_FORCED;
        cv.notify_all();
        udp_status(true);
    }
    void udp_release_decoded() {
        // A terminal EOM can start in this set and finish in the following
        // one. Keep only a possible marker prefix until the next set arrives.
        size_t keep = std::min(in_stream.size(), sizeof(appa::rs::kEom));
        while (keep && !std::equal(in_stream.end() - keep, in_stream.end(), appa::rs::kEom)) --keep;
        const auto end = in_stream.end() - keep;
        txq.insert(txq.end(), in_stream.begin(), end);
        in_stream.erase(in_stream.begin(), end);
        cv.notify_all();
    }
    size_t udp_tx_fill() const {
        return txq.size() + in_stream.size() + 1200 * in_sets.size();
    }
    void udp_tx_overrun() {
        udp_clear_transfer();
        tx_reset();
        udp_error |= udp::kErrTxOverrun;
        cv.notify_all();
        udp_status(true);
    }
    void udp_try_decode(bool timer) {
        if (!in_active) return;
        auto now = Clock::now();
        while (in_active) {
            auto it = in_sets.find(in_next_set);
            bool later = !in_sets.empty() && in_sets.rbegin()->first > in_next_set;
            if (it == in_sets.end()) {
                // a whole set missing: give up once a later set has waited out the timeout
                if (later && timer) {
                    auto l = in_sets.upper_bound(in_next_set);
                    if (now - l->second.first_seen > std::chrono::duration<double>(cfg.udp_set_timeout)) {
                        logf("udp: set %u lost", in_next_set);
                        udp_transfer_end(false);
                    }
                }
                return;
            }
            InSet& s = it->second;
            int have = 0;
            for (bool h : s.have) have += h;
            bool complete = have == s.n;
            bool expired = now - s.first_seen > std::chrono::duration<double>(cfg.udp_set_timeout);
            bool overtaken = in_sets.size() > 1 && in_sets.rbegin()->first >= in_next_set + 2;
            if (!complete && !expired && !overtaken) return;
            std::vector<uint8_t> user;
            in_dropped = uint16_t(in_dropped + (s.n - have));
            if (!appa::rs::decode_set(s.pk, s.have, s.per, s.n, s.k, user)) {
                logf("udp: set %u undecodable (%d of %d packets)", in_next_set, have, s.n);
                udp_transfer_end(false);  // A.5.2.6.3: end of message, DRAINING
                return;
            }
            bool last = s.last;
            in_sets.erase(it);
            if (user.size() + udp_tx_fill() > cfg.tx_queue) {
                udp_tx_overrun();
                return;
            }
            if (!user.empty() && tx == TxSt::STARTED) activity("tx");
            in_stream.insert(in_stream.end(), user.begin(), user.end());
            in_next_set++;
            if (last) { udp_transfer_end(true); return; }
            if (live_audio_sink()) udp_release_decoded();
            udp_try_start();
        }
    }
    void udp_data(const udp::Packet& pk, const sockaddr_in&) {
        if (!in_control) {  // Table A-XI bit 4
            udp_error |= udp::kErrNotInControl;
            udp_status(false);
            return;
        }
        if (udp_ping_timeout) return;  // A.5.2.6.2
        udp::DataHeader h = udp::parse_data_header(pk);
        if (h.fec_type != udp::kFecTypeRsErasures || h.il_type != udp::kInterleaverStd) return;  // A.5.2.4.2
        if (h.n < 2 || h.n > 15 || h.k < 1 || h.k >= h.n) return;
        size_t len = udp::data_len(pk);
        if (len == 0) return;
        if (!in_active || h.transfer_id != in_tid) {
            // the previous transfer is still on the air, or this is a late packet of a finished one
            if (tx == TxSt::STARTED || tx == TxSt::DRAINING_OK || tx == TxSt::DRAINING_FORCED) return;
            if (have_done_tid && h.transfer_id == done_tid) return;
            // a new transfer
            in_active = true;
            in_tid = h.transfer_id;
            tx_tid = h.transfer_id;
            in_sets.clear();
            in_next_set = 0;
            in_stream.clear();
            in_dropped = 0;
            jitter_win.clear();
            udp_error &= uint8_t(~(udp::kErrNotInControl | udp::kErrTxOverrun | udp::kErrTxUnderrun));
            txq.clear();
            if (tx == TxSt::FLUSHED) {
                // A.5.2.6.5 step 2: QUEUEING when data starts to arrive
                tx = (cfg.duplex == Duplex::HALF_RX_MASTER && rx != RxSt::NO_CARRIER) ? TxSt::ARMED_NOT_READY : TxSt::ARMED_READY;
            }
        }
        uint32_t set = h.seq / h.n;
        int j = h.seq % h.n;
        if (set < in_next_set) return;  // late: the set is decoded (A.5.2.6.3)
        if (!in_sets.count(set) && udp_tx_fill() + 1200 > cfg.tx_queue) {
            udp_tx_overrun();
            return;
        }
        InSet& s = in_sets[set];
        if (s.pk.empty()) {
            s.n = h.n; s.k = h.k; s.per = len;
            s.pk.assign(h.n, std::vector<uint8_t>(len, 0));
            s.have.assign(h.n, false);
            s.first_seen = Clock::now();
        }
        if (s.n != h.n || s.k != h.k || s.per != len) return;  // incorrect format
        if (s.have[j]) return;  // duplicate (A.5.2.6.3)
        std::memcpy(s.pk[j].data(), udp::data_bytes(pk), len);
        s.have[j] = true;
        if (h.control & udp::kCvLastSet) s.last = true;
        in_holdoff = (h.control & udp::kCvHoldoff) != 0;
        // jitter: arrival minus timestamp, standard deviation over 100 packets (A.5.2.4.1)
        constexpr int64_t hour_us = 3600000000LL;
        int64_t delta = (int64_t(udp_timestamp()) - int64_t(h.timestamp)) % hour_us;
        // Keep small negative offsets negative, including across the top of the hour.
        if (delta < -hour_us / 2) delta += hour_us;
        if (delta > hour_us / 2) delta -= hour_us;
        jitter_win.push_back(double(delta) / 1000.0);
        if (jitter_win.size() > 100) jitter_win.pop_front();
        udp_try_decode(false);
        udp_try_start();
        udp_status(false);
    }
    void udp_command(const udp::Packet& pk) {
        uint16_t seq = uint16_t(appa::get16(pk.payload.data()));
        uint8_t cmd = pk.payload[2];
        if (cmd != udp::kCmdAbortReception) return;  // A.5.2.4.4: ignore unsupported commands
        bool repeat = cmd_seq_seen && seq == last_cmd_seq;
        if (!repeat) abort_reception();
        cmd_seq_seen = true;
        last_cmd_seq = seq;
        std::vector<uint8_t> ack;
        appa::put16(ack, seq);
        appa::put16(ack, 0);
        udp_send(udp::MODEM_COMMAND_ACK, ack);  // A.5.2.4.5
    }
    void udp_packet(const uint8_t* b, size_t n, const sockaddr_in& from) {
        if (!udp_have_dte) return;
        // A.5.2.6.1: data only from the DTE that holds the control connection
        if (from.sin_addr.s_addr != udp_dte.sin_addr.s_addr || from.sin_port != udp_dte.sin_port) return;
        auto pk = udp::parse(b, n);
        if (!pk) return;  // A.5.2.6.3
        if ((previous_reload_session && pk->session == *previous_reload_session) ||
            (awaiting_reload_session && pk->session != session)) return;
        awaiting_reload_session = false;
        if (!session_adopted || pk->session != session) {
            // A.5.2.3: the DTE's session id; a new one forces a resynchronisation
            if (session_adopted) {
                logf("udp: new session %06x", pk->session);
                in_active = false;
                in_sets.clear();
                in_stream.clear();
                if (tx == TxSt::ARMED_READY || tx == TxSt::ARMED_NOT_READY) tx_reset();
            }
            session = pk->session;
            session_adopted = true;
            udp_ping_timeout = false;
            udp_last_ping_reply = Clock::now();
        }
        switch (pk->type) {
            case udp::PING_REQUEST: udp_send(udp::PING_REPLY, {}); break;
            case udp::PING_REPLY:
                udp_last_ping_reply = Clock::now();
                udp_ping_timeout = false;
                break;
            case udp::STATUS_REQUEST: udp_status(true); break;
            case udp::ENCODED_DATA: udp_data(*pk, from); break;
            case udp::MODEM_COMMAND_REQUEST: udp_command(*pk); break;
            default: break;  // modem-to-DTE types from the DTE: incorrect, ignored
        }
    }

    // ======================= timers =======================
    void tick() {
        auto now = Clock::now();
        if (tcp_established) {
            if (now - tcp_last_rx_data >= std::chrono::seconds(30)) {  // A.5.1.2.2
                logf("tcp: 30 s without a DATA packet, closing");
                ::shutdown(tcp_fd, SHUT_RDWR);
            } else {
                if ((tx == TxSt::STARTED || tx == TxSt::DRAINING_OK || tx == TxSt::DRAINING_FORCED) &&
                    now - tcp_last_status >= std::chrono::seconds(1))
                    tcp_status();  // A.5.1.2.5 step 8: at least every 2 s
                if (now - tcp_last_sent >= std::chrono::seconds(2)) tcp_send(tcp::keepalive());
            }
        }
        if (udp_have_dte) {
            if (now - udp_last_ping_sent >= std::chrono::seconds(5)) {  // A.5.2.6.2
                udp_send(udp::PING_REQUEST, {});
                udp_last_ping_sent = now;
            }
            if (!udp_ping_timeout && now - udp_last_ping_reply >= std::chrono::seconds(30)) {
                logf("udp: 30 s without a PING REPLY, ignoring DTE data");
                udp_ping_timeout = true;
                if (in_active) { in_active = false; in_sets.clear(); in_stream.clear(); }
                if (tx == TxSt::ARMED_READY || tx == TxSt::ARMED_NOT_READY) tx_reset();
            }
            udp_try_decode(true);
            udp_status(false);
        }
        deliver_tick();
    }

    // ======================= session ends =======================
    void tcp_closed() {
        tcp_established = false;
        tcp_fd = -1;
        if (tx != TxSt::DRAINING_OK && tx != TxSt::DRAINING_FORCED) tx_reset();  // DISCONNECTED
        rx = RxSt::NO_CARRIER;
        cur = Reception{};
        rx_pending.clear();
        cv.notify_all();
    }
    void rci_closed() {
        rci_fd = -1;
        udp_have_dte = false;
        in_control = false;
        session_adopted = false;
        previous_reload_session.reset();
        awaiting_reload_session = false;
        in_active = false;
        in_sets.clear();
        in_stream.clear();
        if (tx != TxSt::DRAINING_OK && tx != TxSt::DRAINING_FORCED) tx_reset();
        rx = RxSt::NO_CARRIER;
        cur = Reception{};
        rx_pending.clear();
        cv.notify_all();
    }
};
Modem M;

// ---------------------------------------------------------------------------------------------
// TCP data socket session (A.5.1.2)
// ---------------------------------------------------------------------------------------------
// Reads until a packet arrives or the deadline passes. Returns false on timeout or close.
bool read_packet(int fd, tcp::Parser& ps, tcp::Packet& out, Clock::time_point deadline) {
    for (;;) {
        if (auto p = ps.take()) { out = std::move(*p); return true; }
        int ms = int(std::chrono::duration_cast<std::chrono::milliseconds>(deadline - Clock::now()).count());
        if (ms <= 0) return false;
        pollfd pf{fd, POLLIN, 0};
        int r = ::poll(&pf, 1, ms);
        if (r <= 0) return false;
        uint8_t buf[4096];
        ssize_t n = ::recv(fd, buf, sizeof buf, 0);
        if (n <= 0) return false;
        ps.feed(buf, size_t(n));
    }
}

void protocol_error(int fd, const char* why) {
    logf("tcp: protocol error (%s): ERROR and close", why);
    send_all(fd, tcp::packet(tcp::ERROR, {}));
}

void tcp_session(int fd) {
    tcp::Parser ps;
    tcp::Packet pk;
    auto t0 = Clock::now();
    bool ok = true;
    {
        std::lock_guard<std::mutex> lk(M.mu);
        M.tcp_send(tcp::connect(tcp::CONNECT));  // A.5.1.2.1
    }
    // CONNECT from the DTE and CONNECT_ACK to ours, each within 3 s
    bool got_connect = false, got_ack = false;
    while (ok && !(got_connect && got_ack)) {
        if (!read_packet(fd, ps, pk, t0 + std::chrono::seconds(3))) { logf("tcp: handshake timeout"); ok = false; break; }
        if (pk.type == tcp::CONNECT || pk.type == tcp::CONNECT_ACK) {
            if (pk.payload.size() != 1 || pk.payload[0] != tcp::kVersion) { logf("tcp: version is not 12, closing"); ok = false; break; }
            if (pk.type == tcp::CONNECT) {
                got_connect = true;
                std::lock_guard<std::mutex> lk(M.mu);
                M.tcp_send(tcp::connect(tcp::CONNECT_ACK));
            } else {
                got_ack = true;
            }
        } else if (pk.type == tcp::DATA && pk.payload.empty()) {
            // a keep-alive before the connection is up carries nothing; ignore it
        } else {
            protocol_error(fd, "packet before the initial connection");  // A.5.1.2.3
            ok = false;
        }
    }
    uint32_t rtt = 0;
    if (ok) {
        auto tp = Clock::now();
        {
            std::lock_guard<std::mutex> lk(M.mu);
            M.tcp_send(tcp::command(tcp::CONNECTION_PROBE));
        }
        bool got_probe = false;
        while (ok && !got_probe) {
            if (!read_packet(fd, ps, pk, tp + std::chrono::seconds(6))) { logf("tcp: no CONNECTION_PROBE in 6 s"); ok = false; break; }
            if (pk.type == tcp::DATA && pk.payload.size() == 1 && pk.payload[0] == tcp::CONNECTION_PROBE) got_probe = true;
            else if (pk.type == tcp::DATA && pk.payload.empty()) continue;
            else { protocol_error(fd, "expected CONNECTION_PROBE"); ok = false; }
        }
        rtt = uint32_t(std::chrono::duration_cast<std::chrono::milliseconds>(Clock::now() - tp).count());
        if (ok && rtt > cfg.max_latency_ms) { logf("tcp: round trip %u ms above the maximum socket latency", rtt); ok = false; }
    }
    if (ok) {
        std::lock_guard<std::mutex> lk(M.mu);
        tcp::InitialSetup s = cfg.socket_setup;
        s.rtt_ms = rtt;
        s.min_latency_ms = cfg.min_latency_ms;
        s.max_latency_ms = cfg.max_latency_ms;
        M.tcp_send(tcp::initial_setup(s));                                                   // 1
        M.tcp_send(tcp::transmit_setup(wave_rate(M.tx_wave), wave_bf(M.tx_wave)));  // 2
        M.tx_reset();
        M.tcp_send(tcp::tx_status(tcp::FLUSHED, uint32_t(cfg.tx_queue), 0, 0, 0));          // 3
        M.tcp_established = true;
        M.carrier_packet();                                                                   // 4
        M.tcp_last_rx_data = Clock::now();
        M.tcp_last_status = Clock::now();
        logf("tcp: DTE connected, round trip %u ms", rtt);
    }
    // established: this thread blocks only on socket input (A.4.3)
    while (ok) {
        if (auto p = ps.take()) {
            pk = std::move(*p);
        } else {
            uint8_t buf[4096];
            ssize_t n = ::recv(fd, buf, sizeof buf, 0);
            if (n <= 0) break;
            ps.feed(buf, size_t(n));
            continue;
        }
        std::unique_lock<std::mutex> lk(M.mu);
        if (M.tcp_fd != fd || !M.tcp_established) break;
        if (pk.type == tcp::ERROR) { logf("tcp: ERROR from the DTE"); break; }
        if (pk.type != tcp::DATA) { protocol_error(fd, "CONNECT after the connection is up, or an unused type"); break; }
        M.tcp_last_rx_data = Clock::now();  // A.5.1.2.2: any DATA packet resets the timer
        if (pk.payload.empty()) continue;   // keep-alive
        const auto& p = pk.payload;
        uint8_t cmd = p[0];
        bool fail = false;
        switch (cmd) {
            case 0x80: {  // Local modem control for Annex C §C.6.4, never sent over the air.
                if (!cfg.local_tx_mode || p.size() < 4 || p.size() > 6) { fail = true; break; }
                const auto mode = parse_wave(std::string(p.begin() + 1, p.end()));
                if (!mode || mode->d() || wave_rate(*mode) > 2400) { fail = true; break; }
                // Return the current setup even if busy so the local DTE can retry.
                if (M.tx == TxSt::FLUSHED && !M.tx_output_active && M.rx == RxSt::NO_CARRIER) {
                    M.tx_wave = *mode;
                    g_tx_d110 = false;
                }
                M.tcp_send(tcp::transmit_setup(wave_rate(M.tx_wave), wave_bf(M.tx_wave)));
                break;
            }
            case tcp::DATA_TRANSFER:
                if (p.size() < 14 || p[1] < tcp::FIRST_ONLY || p[1] > tcp::LAST) { fail = true; break; }
                if (!M.tcp_data(lk, p)) ok = false;
                break;
            case tcp::TRANSMIT_ARM: if (p.size() != 1) fail = true; else M.tcp_arm(); break;
            case tcp::TRANSMIT_START: if (p.size() != 1) fail = true; else M.tcp_start(); break;
            case tcp::REQUEST_TX_STATUS: if (p.size() != 1) fail = true; else M.tcp_status(); break;
            case tcp::ABORT_RECEPTION: if (p.size() != 1) fail = true; else M.abort_reception(); break;
            case tcp::CONNECTION_PROBE: if (p.size() != 1) fail = true; else M.tcp_send(tcp::command(tcp::CONNECTION_PROBE)); break;
            default: fail = true;  // A.5.1.1.4: unused, or sent by the modem only
        }
        if (fail) { protocol_error(fd, "bad or unimplemented payload command"); break; }
    }
    std::lock_guard<std::mutex> lk(M.mu);
    if (M.tcp_fd == fd) M.tcp_closed();
    ::close(fd);
    logf("tcp: DTE disconnected");
}

// ---------------------------------------------------------------------------------------------
// control connection for the UDP data socket (A.5.2.1). Its protocol is outside the appendix;
// this one is line-based text:  UDP <port>  |  CONTROL  |  RELEASE
// ---------------------------------------------------------------------------------------------
void rci_session(int fd, sockaddr_in peer) {
    std::string line;
    auto reply = [&](const std::string& s) { std::string t = s + "\n"; send_all(fd, std::vector<uint8_t>(t.begin(), t.end())); };
    for (;;) {
        char c;
        ssize_t n = ::recv(fd, &c, 1, 0);
        if (n <= 0) break;
        if (c == '\r') continue;
        if (c != '\n') { if (line.size() < 256) line += c; continue; }
        std::lock_guard<std::mutex> lk(M.mu);
        if (line.rfind("UDP ", 0) == 0) {
            int port = atoi(line.c_str() + 4);
            if (port <= 0 || port > 65535) reply("ERR port");
            else {
                M.udp_dte = peer;
                M.udp_dte.sin_port = htons(uint16_t(port));
                M.udp_have_dte = true;
                M.session = std::random_device{}() & 0xFFFFFF;  // A.5.2.3, until the DTE's is seen
                M.session_adopted = false;
                M.previous_reload_session.reset();
                M.awaiting_reload_session = false;
                M.udp_last_ping_reply = M.udp_last_ping_sent = Clock::now();
                M.udp_ping_timeout = false;
                M.tx_reset();
                reply("OK UDP " + std::to_string(cfg.udp_port));
                M.udp_status(true);
            }
        } else if (line == "CONTROL") {
            M.in_control = true;
            M.udp_error &= uint8_t(~udp::kErrNotInControl);
            reply("OK CONTROL");
            M.udp_status(true);
        } else if (line == "RELEASE") {
            M.in_control = false;
            reply("OK RELEASE");
            M.udp_status(true);
        } else {
            reply("ERR unknown");
        }
        line.clear();
    }
    std::lock_guard<std::mutex> lk(M.mu);
    if (M.rci_fd == fd) M.rci_closed();
    ::close(fd);
    logf("rci: DTE disconnected");
}

int listen_tcp(int port) {
    int fd = ::socket(AF_INET, SOCK_STREAM, 0);
    int one = 1;
    setsockopt(fd, SOL_SOCKET, SO_REUSEADDR, &one, sizeof one);
    sockaddr_in a{};
    a.sin_family = AF_INET;
    a.sin_port = htons(uint16_t(port));
    inet_pton(AF_INET, cfg.bind.c_str(), &a.sin_addr);
    if (::bind(fd, reinterpret_cast<sockaddr*>(&a), sizeof a) || ::listen(fd, 4)) {
        logf("cannot listen on %s:%d: %s", cfg.bind.c_str(), port, strerror(errno));
        exit(1);
    }
    fcntl(fd, F_SETFL, fcntl(fd, F_GETFL) | O_NONBLOCK);  // accept_loop drains until EAGAIN
    return fd;
}

// One thread accepts on both the TCP data socket and the control connection, so the DTE slot
// (A.4.1) goes to connections in the order the kernel completed their handshakes, not in the
// order two racing threads happen to run. On each wake it takes every pending connection from
// both listeners, then hands them out oldest first by TCP_INFO tcpi_last_ack_recv (ms since the
// handshake's final ACK; 1 ms resolution at HZ=1000), all read against one clock tick. Two
// handshakes completed in the same millisecond cannot be ordered from user space; that tie
// goes to the control connection.
void claim(int fd, bool rci, sockaddr_in peer);

struct Pending {
    int fd;
    bool rci;
    sockaddr_in peer;
    uint32_t age_ms;
};

void accept_loop(int tl, int rl) {
    for (;;) {
        pollfd pf[2] = {{rl, POLLIN, 0}, {tl, POLLIN, 0}};
        if (::poll(pf, 2, -1) < 0) { if (M.stop) return; continue; }
        std::vector<Pending> pend;
        for (int i = 0; i < 2; i++) {
            for (;;) {
                Pending p{-1, i == 0, {}, 0};
                socklen_t pl = sizeof p.peer;
                p.fd = ::accept4(pf[i].fd, reinterpret_cast<sockaddr*>(&p.peer), &pl, 0);
                if (p.fd < 0) break;  // the listeners are non-blocking: EAGAIN ends the drain
                pend.push_back(p);
            }
        }
        // The ages are "ms before now", so they compare only when read against the same now:
        // read them all, and read again until two passes agree (no clock tick in between).
        auto read_ages = [&pend] {
            std::vector<uint32_t> v;
            for (auto& p : pend) {
                tcp_info ti{};
                socklen_t len = sizeof ti;
                v.push_back(getsockopt(p.fd, IPPROTO_TCP, TCP_INFO, &ti, &len) == 0 ? ti.tcpi_last_ack_recv : 0);
            }
            return v;
        };
        std::vector<uint32_t> ages = read_ages();
        for (int tries = 0; tries < 10; tries++) {
            std::vector<uint32_t> again = read_ages();
            if (again == ages) break;
            ages = again;
        }
        for (size_t i = 0; i < pend.size(); i++) pend[i].age_ms = ages[i];
        // oldest first; stable, so FIFO within a port and the control connection first on a tie
        std::stable_sort(pend.begin(), pend.end(), [](const Pending& a, const Pending& b) { return a.age_ms > b.age_ms; });
        static unsigned drain = 0;
        drain++;
        for (auto& p : pend) {
            if (cfg.verbose) logf("accept: %s, handshake %u ms ago, drain %u", p.rci ? "rci" : "tcp", p.age_ms, drain);
            claim(p.fd, p.rci, p.peer);
        }
    }
}

void claim(int fd, bool rci, sockaddr_in peer) {
    {
        int one = 1;
        setsockopt(fd, IPPROTO_TCP, TCP_NODELAY, &one, sizeof one);
        timeval tv{5, 0};
        setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &tv, sizeof tv);
        std::unique_lock<std::mutex> lk(M.mu);
        if (M.dte_busy()) {
            // A.4.1: a second DTE is rejected
            lk.unlock();
            logf("%s: second DTE rejected", rci ? "rci" : "tcp");
            ::close(fd);
            return;
        }
        if (rci) {
            M.rci_fd = fd;
            lk.unlock();
            logf("rci: DTE connected");
            std::thread(rci_session, fd, peer).detach();
        } else {
            M.tcp_fd = fd;
            lk.unlock();
            std::thread(tcp_session, fd).detach();
        }
    }
}

void udp_loop() {
    for (;;) {
        uint8_t buf[2048];
        sockaddr_in from{};
        socklen_t fl = sizeof from;
        ssize_t n = ::recvfrom(M.udp_fd, buf, sizeof buf, 0, reinterpret_cast<sockaddr*>(&from), &fl);
        if (n < 0) { if (M.stop) return; continue; }
        std::lock_guard<std::mutex> lk(M.mu);
        M.udp_packet(buf, size_t(n), from);
    }
}

void mode_reload_loop(sigset_t signals) {
    int received = 0;
    while (sigwait(&signals, &received) == 0) {
        auto mode = load_tx_mode(cfg.mode_file);
        if (!mode) {
            logf("mode reload ignored: expected one supported transmit mode");
            continue;
        }
        std::unique_lock<std::mutex> lk(M.mu);
        M.cv.wait(lk, [] { return M.stop || !M.tx_output_active; });
        if (M.stop) return;
        M.change_tx_mode(*mode);
    }
}

void timer_loop() {
    while (!M.stop) {
        {
            std::lock_guard<std::mutex> lk(M.mu);
            M.tick();
        }
        std::this_thread::sleep_for(std::chrono::milliseconds(20));
    }
}

// ---------------------------------------------------------------------------------------------
// transmitter: the queued message -> ModemTX -> audio sink
// ---------------------------------------------------------------------------------------------
// Keep raw stdout at sample-clock pace. The small writes bound how far a
// downstream reader can get ahead of the simulated air.
bool pace_pcm(std::unique_lock<std::mutex>& lk, const Samples& samples,
              uint64_t generation, Clock::time_point& deadline, bool final = false) {
    constexpr size_t slice = 960;  // 20 ms at 48 kHz
    for (size_t start = 0; start < samples.size(); start += slice) {
        // Give a separately scheduled real-time consumer a few slices of
        // headroom so clock and scheduler jitter do not insert gaps in PCM.
        M.cv.wait_until(lk, deadline - kSinkLead, [&] { return M.stop || M.tx_generation != generation; });
        if (M.stop || M.tx_generation != generation) return false;
        const size_t count = std::min(slice, samples.size() - start);
        uint8_t pcm[2 * slice];
        for (size_t i = 0; i < count; ++i) {
            const long scaled = std::lround(samples[start + i] * 32767.0f);
            const auto sample = uint16_t(int16_t(std::clamp(scaled, -32768L, 32767L)));
            pcm[2 * i] = uint8_t(sample);
            pcm[2 * i + 1] = uint8_t(sample >> 8);
        }
        lk.unlock();
        size_t off = 0;
        while (off < 2 * count) {
            const ssize_t n = ::write(g_audio_out_fd, pcm + off, 2 * count - off);
            if (n <= 0) break;
            off += size_t(n);
        }
        lk.lock();
        if (off != 2 * count || M.tx_generation != generation) return false;
        M.activity("tx");
        deadline += std::chrono::microseconds(count * 1000000 / 48000);
    }
    if (final)
        M.cv.wait_until(lk, deadline, [&] { return M.stop || M.tx_generation != generation; });
    return !M.stop && M.tx_generation == generation;
}

void tx_live_burst(std::unique_lock<std::mutex>& lk) {
    const uint64_t generation = M.tx_generation;
    TxConfig config;
    config.mode = M.tx_wave.a;
    config.include_leading_symbols = false;
    ModemTX encoder(config);
    const size_t block = encoder.serial_block_bits();
    auto preamble = encoder.begin_serial();
    if (!preamble.ok() || !block) return;
    auto deadline = Clock::now();
    Samples lead(size_t(cfg.tx_lead * 48000), 0.f);
    lead.insert(lead.end(), preamble.value().begin(), preamble.value().end());
    M.tx_audio_end = deadline + std::chrono::microseconds(lead.size() * 1000000 / 48000);
    if (!pace_pcm(lk, lead, generation, deadline)) return;

    std::vector<int> bits;
    const unsigned width = cfg.tx_byte_bits();
    size_t sent_bits = 0;
    while (!M.stop && M.tx_generation == generation) {
        // Inspect the FIFO at the next encoding deadline, with sink lead so
        // the following interleaver block can be handed off without a gap.
        M.cv.wait_until(lk, deadline - kSinkLead,
                        [&] { return M.stop || M.tx_generation != generation; });
        if (M.stop || M.tx_generation != generation) return;
        const bool available = bits.size() + M.txq.size() * width >= block;
        bool final = !available && M.tx != TxSt::STARTED;
        if (!available && !final) {
            M.tx = TxSt::DRAINING_FORCED;
            if (M.udp_have_dte) {
                M.udp_clear_transfer();
                M.udp_error |= udp::kErrTxUnderrun;
            }
            M.status_changed();
            final = true;
        }
        const size_t take = final ? M.txq.size() : (block - bits.size() + width - 1) / width;
        for (size_t i = 0; i < take; ++i) {
            const uint8_t byte = M.txq[i];
            if (cfg.serial_framed()) cfg.serial.emit_byte(byte, [&](bool bit) { bits.push_back(bit); });
            else for (unsigned bit = 0; bit < 8; ++bit) bits.push_back((byte >> bit) & 1);
        }
        M.txq.erase(M.txq.begin(), M.txq.begin() + take);
        std::vector<int> input;
        if (final) {
            input.swap(bits);
            if (cfg.serial_framed()) input.resize(input.size() + (8 - (sent_bits + input.size()) % 8) % 8, 1);
        } else {
            input.assign(bits.begin(), bits.begin() + block);
            bits.erase(bits.begin(), bits.begin() + block);
        }
        sent_bits += input.size();
        M.tx_residual_bits = bits.size();
        M.cv.notify_all();
        lk.unlock();
        auto audio = encoder.encode_serial(input, final);
        lk.lock();
        if (M.tx_generation != generation || !audio.ok()) return;
        if (final) audio.value().resize(audio.value().size() + size_t(cfg.tx_tail * 48000), 0.f);
        M.tx_audio_end = deadline + std::chrono::microseconds(audio.value().size() * 1000000 / 48000);
        M.status_changed();
        if (!pace_pcm(lk, audio.value(), generation, deadline, final) || final) return;
    }
}

void tx_loop() {
    std::unique_lock<std::mutex> lk(M.mu);
    for (;;) {
        M.cv.wait(lk, [] {
            return M.stop || (M.tx_live && M.tx == TxSt::STARTED) ||
                   M.tx == TxSt::DRAINING_OK || M.tx == TxSt::DRAINING_FORCED;
        });
        if (M.stop) return;
        if (M.tx_live) {
            const auto generation = M.tx_generation;
            M.tx_output_active = true;
            tx_live_burst(lk);
            M.tx_output_active = false;
            M.cv.notify_all();
            if (M.tx_generation == generation) {
                M.tx_reset();
                M.status_changed();
                M.cv.notify_all();
            }
            continue;
        }
        std::vector<uint8_t> data = M.txq;
        const Wave wave = M.tx_wave;
        M.tx_output_active = true;
        lk.unlock();
        if (cfg.serial_framed()) data = cfg.serial.encode(data);
        if (wave.d()) {
            // MIL-STD-188-110D Appendix D: the whole message, EOM and zero fill to the block
            m110d::TxConfig dc;
            dc.wid = wave.wid;
            dc.interleaver = wave.il;
            std::string err;
            const auto audio = m110d::tx_audio(dc, data, 48000, 0.5, err);
            bool ok = !audio.empty();
            if (ok) {
                std::vector<float> f(audio.begin(), audio.end());
                ok = write_audio(to_pcm(f));
                logf("tx: %zu bytes, %s, %s", data.size(), wave_name(wave).c_str(), ok ? "audio written" : "audio write FAILED");
            } else {
                logf("tx: encode failed: %s", err.c_str());
            }
        } else {
            TxConfig tc;
            tc.mode = wave.a;
            tc.sample_rate = 48000;
            tc.include_leading_symbols = false;
            ModemTX txm(tc);
            auto r = txm.encode(data);
            bool ok = r.ok();
            if (ok) ok = write_audio(to_pcm(r.value()));
            if (r.ok()) logf("tx: %zu bytes, %s, %s", data.size(), mode_name(wave.a).c_str(), ok ? "audio written" : "audio write FAILED");
            else logf("tx: encode failed: %s", r.error().message.c_str());
        }
        lk.lock();
        M.tx_output_active = false;
        M.tx_reset();  // A.5.1.2.5 step 13: FLUSHED
        M.status_changed();
        M.cv.notify_all();
    }
}

// ---------------------------------------------------------------------------------------------
// receiver: audio -> reader -> scanner -> decoder -> deliveries
//
// Three threads, so that nothing waits on a decode:
//   rx_reader  reads the input into a queue; it blocks only on the input, so no audio is dropped
//   rx_scan    finds each burst by its preamble (correlation, not level), reads the mode from
//              its D1/D2 blocks, raises CARRIER DETECTED, and ends the burst where its own
//              level falls away
//   rx_decode  decodes each whole burst with the 110A receiver, one at a time, and hands the
//              bytes to the modem
// ---------------------------------------------------------------------------------------------
constexpr long kFs = 48000;
constexpr long kDecim = 5;                 // scan baseband at 9600 Hz
constexpr int kSps = 4;                    // 9600 / 2400 baud
constexpr long kBlock = 96;                // 10 ms of scan baseband: the burst-end level block
constexpr long kHold = 40 * kSps;          // a correlation peak is the best within 40 symbols
constexpr long kPreroll = kFs / 4;         // decode from 0.25 s before the hit (a whole frame)
// 75 bps acquisition (m75::acquire) over the last kM75Window of input, every kM75Step: both
// runs that agree on a 75L preamble's end (below) hold all of it (24 frames, 4.8 s), since the
// second ends at most 2 steps after it. One run costs about 0.3 s of CPU (measured, one core),
// so it runs only behind the sliding coarse search (kM75Prescreen).
constexpr double kM75Window = 6.0;
constexpr double kM75Step = 0.5;
constexpr long kM75Agree = 2 * 2 * 20;     // two runs agree on the end of preamble within 2 symbols
// acquire() runs only when the sliding coarse search (m75::SlidingAcq) has an end of preamble
// in the window at this share of acquire()'s threshold or more: the coarse grid loses up to a
// few percent of the significance to the carrier step and the decimation phase
constexpr double kM75Prescreen = 0.75;

bool is_75(Mode m) { return m == Mode::M75_SHORT || m == Mode::M75_LONG; }

// A 75 bps burst followed set by set from the end of its preamble: the same matched filter
// and Walsh RAKE as the decoder (src/m110a/m75_rx.h), run as the audio arrives, so the burst
// ends at its EOM (decoded block by block), or when no set has carried signal for a block
// and --rx-gap. The level a burst ends at elsewhere hardly moves at negative SNR.
struct Track75 {
    m110a::ModeId mode;
    long ds;              // end of preamble, input samples
    long y_base;          // input sample of y[0]
    double w;             // carrier, radians per sample
    int S;                // sets per interleaver block
    m110a::m75::RxTuning tune;
    std::vector<float> taps;
    long half;
    std::vector<std::complex<float>> mixed;  // input times the carrier, from y_base - half
    std::vector<std::complex<float>> y;      // matched filter output, from y_base
    std::unique_ptr<m110a::m75::WalshRake> rake;
    long k = 0;           // next set
    long last_sig = -1;
    std::vector<int8_t> soft;
    std::vector<double> ratio;
    long blocks = 0;

    Track75(m110a::ModeId m, long data_start, double carrier_hz)
        : mode(m), ds(data_start), S(m110a::m75::sets_per_block(m)) {
        constexpr int sps = int(kFs / 2400);
        y_base = ds - long(m110a::brain::P_FRAME_LENGTH + 64) * sps;
        w = 2.0 * M_PI * carrier_hz / double(kFs);
        taps = generate_srrc_taps(0.35f, 6, float(sps));
        half = long(taps.size() / 2);
        rake = std::make_unique<m110a::m75::WalshRake>(y, sps, ds - y_base, mode, tune);
    }
    // Sets with signal: the set and the mean of the last 9 at least the decoder's threshold
    void note_signal() {
        double s = 0;
        int n = 0;
        for (long q = std::max(0L, k - 8); q <= k; q++) { s += ratio[size_t(q)]; n++; }
        if (ratio[size_t(k)] >= tune.signal_ratio && s / n >= tune.signal_ratio) last_sig = k;
    }
};

struct AudioQueue {
    std::mutex mu;
    std::condition_variable cv;
    std::deque<std::vector<float>> q;
    bool eof = false;
    void push(std::vector<float> v, bool end) {
        std::lock_guard<std::mutex> lk(mu);
        if (!v.empty()) q.push_back(std::move(v));
        if (end) eof = true;
        cv.notify_all();
    }
    bool pop(std::vector<float>& out) {  // false once the input has ended and all is taken
        std::unique_lock<std::mutex> lk(mu);
        cv.wait(lk, [&] { return !q.empty() || eof; });
        if (q.empty()) return false;
        out = std::move(q.front());
        q.pop_front();
        return true;
    }
};
AudioQueue g_audio;
AudioQueue g_audio_d;                    // the same audio for the 110D receiver
std::atomic<uint64_t> g_rx_ids{0};       // burst numbers, shared by the 110A scanner and the 110D receiver

// A burst for the decoder, its audio from 0.25 s before the preamble found. A correlator burst
// is handed over as the scanner reads it and decoded as it arrives (ModemRX's streaming
// receiver); a 75 bps burst from the 75 bps finder is handed over whole when it ends and
// decoded whole, as the mode its preamble read.
struct DecodeJob {
    uint64_t id = 0;
    bool forced = false;     // decode as `mode` (a 75 bps burst: D1/D2 read over the whole preamble)
    Mode mode = Mode::AUTO;  // as read from the preamble
    double t0 = 0, t1 = 0;   // seconds of input (t1 once ended)
    std::deque<std::vector<float>> chunks;  // audio not yet taken by the decoder
    bool ended = false;      // the scanner has closed the burst
    long a0 = 0;             // input sample of the first audio handed over
    long eom_end_a = -1;     // the decoder's EOM: the burst may close at this input sample
};
std::mutex g_dec_mu;
std::condition_variable g_dec_cv;
std::deque<std::shared_ptr<DecodeJob>> g_dec_q;

// Preamble D1, D2 to the mode: MIL-STD-188-110 Table XI, and the Harris application-specific
// codes this repo's receiver decodes (5,7 600H and 5,6 1200H; Table XI reserves them)
bool mode_from_d1d2(int d1, int d2, Mode& m) {
    static const std::map<std::pair<int, int>, Mode> k = {
        {{7, 5}, Mode::M75_SHORT}, {{5, 5}, Mode::M75_LONG}, {{7, 4}, Mode::M150_SHORT},
        {{5, 4}, Mode::M150_LONG}, {{6, 7}, Mode::M300_SHORT}, {{4, 7}, Mode::M300_LONG},
        {{6, 6}, Mode::M600_SHORT}, {{4, 6}, Mode::M600_LONG}, {{6, 5}, Mode::M1200_SHORT},
        {{4, 5}, Mode::M1200_LONG}, {{6, 4}, Mode::M2400_SHORT}, {{4, 4}, Mode::M2400_LONG},
        {{7, 6}, Mode::M4800_SHORT}, {{7, 7}, Mode::M2400_VOICE}, {{5, 7}, Mode::M600_HARRIS},
        {{5, 6}, Mode::M1200_HARRIS}};
    auto it = k.find({d1, d2});
    if (it == k.end()) return false;
    m = it->second;
    return true;
}

// A whole-burst decode (a 75 bps finder burst)
void log_rx_blocks(uint64_t burst, const DecodeResult& result) {
    for (size_t b = 0; b < result.block_fec_mismatches.size(); ++b) {
        if (result.block_fec_quality_db[b]) {
            logf("rx: burst %llu block %zu: block quality %.1f dB, FEC hard-decision mismatches %zu",
                 (unsigned long long)burst, b, *result.block_fec_quality_db[b], result.block_fec_mismatches[b]);
        } else {
            logf("rx: burst %llu block %zu: block quality unavailable, FEC hard-decision mismatches %zu",
                 (unsigned long long)burst, b, result.block_fec_mismatches[b]);
        }
    }
}

void rx_decode_whole(DecodeJob& j) {
    std::vector<float> x;
    for (auto& c : j.chunks) x.insert(x.end(), c.begin(), c.end());
    RxConfig rc;
    rc.sample_rate = 48000;
    rc.mode = j.forced ? j.mode : Mode::AUTO;
    rc.equalizer = Equalizer::DFE;
    auto t = Clock::now();
    DecodeResult r = decode(x, rc);
    log_rx_blocks(j.id, r);
    double took = std::chrono::duration<double>(Clock::now() - t).count();
    double len = double(x.size()) / kFs;
    // below the gate: bytes decoded, quality scored under the mode's threshold
    bool below = !r.success && !r.data.empty() && r.quality_threshold_db > 0.0f &&
                 r.quality_db < r.quality_threshold_db;
    const bool no_eom = is_75(r.mode) && !r.eom_sequence;
    bool ok = r.success || (below && cfg.rx_low_quality && !no_eom);
    if (r.success) {
        logf("rx: burst %llu (%.2f-%.2f s of input) decoded in %.2f s: %s, %zu bytes, quality %.1f dB",
             (unsigned long long)j.id, j.t0, j.t1, took, mode_name(r.mode).c_str(), r.data.size(), r.quality_db);
    } else if (ok) {
        // Appendix A has no field to mark received data as suspect (Tables A-II, A-VI, A-XI
        // to A-XV): the bytes go out as any others, and only this line says what they are
        logf("rx: burst %llu (%.2f-%.2f s of input) BELOW THE QUALITY GATE, delivered (--rx-low-quality): "
             "%s, %zu bytes, quality %.1f dB, threshold %.1f dB, decode %.2f s",
             (unsigned long long)j.id, j.t0, j.t1, mode_name(r.mode).c_str(), r.data.size(),
             r.quality_db, r.quality_threshold_db, took);
    } else {
        logf("rx: burst of %.2f s not decoded (%s), decode %.2f s", len,
             r.error ? r.error->message.c_str() : "quality below threshold", took);
    }
    if (ok && r.mode != j.mode)
        logf("rx: burst %llu decoded as %s, its preamble read %s", (unsigned long long)j.id,
             mode_name(r.mode).c_str(), mode_name(j.mode).c_str());
    std::lock_guard<std::mutex> lk(M.mu);
    M.rx_result(j.id, ok, ok ? std::move(r.data) : std::vector<uint8_t>(), r.quality_db, no_eom);
}

// A streaming decode: the burst's audio pushed as the scanner hands it over, each interleaver
// block handed to the modem as it decodes. A block below the quality gate ends the delivery
// (with --rx-low-quality it is delivered, and logged as below the gate): Appendix A has no
// field to mark received data as suspect (Tables A-II, A-VI, A-XI to A-XV), so the DTE sees
// the message end there (docs/110d-appa-lan.md).
void rx_decode_stream(DecodeJob& j) {
    RxConfig rc;
    rc.sample_rate = 48000;
    rc.mode = Mode::AUTO;
    rc.equalizer = Equalizer::DFE;
    ModemRX rx(rc);
    rx.start();
    double busy = 0;
    size_t blocks = 0, delivered = 0;
    bool cut = false, last_seen = false;
    Mode synced = Mode::AUTO;
    auto handle = [&](std::vector<BlockRecord> recs) {
        for (auto& b : recs) {
            blocks++;
            if (cut || last_seen) continue;
            if (!b.passes) {
                if (b.below_quality && cfg.rx_low_quality) {
                    logf("rx: burst %llu block %zu BELOW THE QUALITY GATE, delivered (--rx-low-quality): %zu bytes, "
                         "block quality %.1f dB (threshold %.2f dB), quality %.1f dB (threshold %.1f dB)",
                         (unsigned long long)j.id, b.index, b.data.size(), b.block_quality_db,
                         b.block_quality_threshold_db, b.quality_db, b.quality_threshold_db);
                } else {
                    cut = true;
                    logf("rx: burst %llu block %zu below the quality gate (block quality %.1f dB, threshold %.2f dB; "
                         "quality %.1f dB, threshold %.1f dB): delivery ends after %zu bytes",
                         (unsigned long long)j.id, b.index, b.block_quality_db, b.block_quality_threshold_db,
                         b.quality_db, b.quality_threshold_db, delivered);
                    std::lock_guard<std::mutex> lk(M.mu);
                    M.rx_cut(j.id, b.below_quality);
                    continue;
                }
            }
            delivered += b.data.size();
            if (b.last) last_seen = true;
            std::lock_guard<std::mutex> lk(M.mu);
            M.rx_block(j.id, b.data, b.last, b.block_quality_db);
        }
    };
    long fed = 0;
    bool eom_told = false;
    for (;;) {
        std::deque<std::vector<float>> got;
        bool ended;
        {
            std::unique_lock<std::mutex> lk(g_dec_mu);
            g_dec_cv.wait(lk, [&] { return !j.chunks.empty() || j.ended; });
            got.swap(j.chunks);
            ended = j.ended;
        }
        auto t = Clock::now();
        for (auto& c : got) {
            rx.push_samples(c);
            fed += long(c.size());
            StreamSync sy;
            if (rx.take_sync(sy)) synced = sy.mode;
            handle(rx.take_blocks());
            if (!eom_told && (rx.state() == RxState::COMPLETE || rx.state() == RxState::DECODE_ERROR) &&
                rx.get_result().eom_sequence) {
                // The message has ended at its EOM: the burst may close --rx-gap after the
                // audio that decided it, as a level end comes --rx-gap after the signal. A
                // level end needs the noise before the burst, which a modem that has just
                // transmitted did not hear.
                eom_told = true;
                std::lock_guard<std::mutex> lk(g_dec_mu);
                j.eom_end_a = j.a0 + fed + long(cfg.rx_gap * kFs);
            }
        }
        busy += std::chrono::duration<double>(Clock::now() - t).count();
        if (ended) break;
    }
    auto t = Clock::now();
    DecodeResult r = rx.finish();
    handle(rx.take_blocks());
    busy += std::chrono::duration<double>(Clock::now() - t).count();
    log_rx_blocks(j.id, r);
    const double len = j.t1 - j.t0;
    if (r.success) {
        logf("rx: burst %llu (%.2f-%.2f s of input) decoded in %.2f s: %s, %zu bytes, quality %.1f dB; "
             "streamed, %zu blocks, %zu bytes delivered, %s%s",
             (unsigned long long)j.id, j.t0, j.t1, busy, mode_name(r.mode).c_str(), r.data.size(), r.quality_db,
             blocks, delivered, r.eom_sequence ? "EOM found" : "no EOM", cut ? " (cut at a block below the quality gate)" : "");
    } else {
        logf("rx: burst of %.2f s not decoded (%s), decode %.2f s; streamed, %zu blocks, %zu bytes delivered", len,
             r.error ? r.error->message.c_str() : "quality below threshold", busy, blocks, delivered);
    }
    const Mode got_mode = synced != Mode::AUTO ? synced : r.mode;
    if (delivered > 0 && got_mode != j.mode)
        logf("rx: burst %llu decoded as %s, its preamble read %s", (unsigned long long)j.id,
             mode_name(got_mode).c_str(), mode_name(j.mode).c_str());
    std::lock_guard<std::mutex> lk(M.mu);
    M.rx_end(j.id, r.success);
}

void rx_decode() {
    for (;;) {
        std::shared_ptr<DecodeJob> j;
        {
            std::unique_lock<std::mutex> lk(g_dec_mu);
            g_dec_cv.wait(lk, [] { return !g_dec_q.empty(); });
            j = g_dec_q.front();
            if (j->forced) g_dec_cv.wait(lk, [&] { return j->ended; });
        }
        if (j->forced) rx_decode_whole(*j);
        else rx_decode_stream(*j);
        std::lock_guard<std::mutex> lk(g_dec_mu);
        g_dec_q.pop_front();
    }
}

// Finds bursts in the audio stream. All indices are absolute: audio samples at 48 kHz, scan
// baseband samples at 9600 Hz (audio index / kDecim).
class Scanner {
public:
    Scanner() : corr_(kSps) {
        taps_ = generate_srrc_taps(0.35f, 4, float(kFs) / 2400.0f);
        half_ = long(taps_.size() / 2);
        for (int n = 0; n < 80; n++) {  // 1800 Hz is 3 cycles in 80 samples
            double w = -2.0 * M_PI * 1800.0 * n / double(kFs);
            lo_[n] = std::complex<float>(float(std::cos(w)), float(std::sin(w)));
        }
        gap_blocks_ = std::max<long>(1, std::lround(cfg.rx_gap * 100));
        // The 75 bps finder runs only when the modem is configured for 75 bps: it costs CPU
        // all the time the receiver is idle. Otherwise a 75 bps preamble the correlator reads
        // is taken by the correlator, and the burst ends by level, as for any mode.
        if (is_75(cfg.mode)) {
            const RxConfig rc;
            sacq_ = std::make_unique<m110a::m75::SlidingAcq>(float(kFs), rc.carrier_freq, rc.coarse_search_range,
                                                              kM75Window + 1.0, m110a::m75::AcqTuning().coarse_step_hz);
        }
    }
    void feed(const std::vector<float>& x) {
        if (sacq_) sacq_->push(x.data(), x.size());
        audio_.insert(audio_.end(), x.begin(), x.end());
        audio_end_ += long(x.size());
        run(false);
    }
    void finish() { run(true); }

private:
    enum class St { IDLE, SYNC_WAIT, BURST };

    float at(long n) const { return n >= audio_base_ && n < audio_end_ ? audio_[size_t(n - audio_base_)] : 0.0f; }
    const std::complex<float>& bb(long j) const { return bb_[size_t(j - bb_base_)]; }
    long bb_end() const { return bb_base_ + long(bb_.size()); }
    static double sec(long audio_index) { return double(audio_index) / kFs; }

    // mean |bb|^2 over [j0, j1), as far as it is held; -1 when nothing of it is
    double bb_power(long j0, long j1) const {
        j0 = std::max(j0, bb_base_);
        j1 = std::min(j1, bb_end());
        if (j1 <= j0) return -1.0;
        double p = 0;
        for (long j = j0; j < j1; j++) p += std::norm(bb(j));
        return p / double(j1 - j0);
    }

    void extend_baseband() {
        for (;;) {
            long j = bb_end();
            long c = j * kDecim;
            if (c + half_ >= audio_end_) break;
            std::complex<float> acc(0.0f, 0.0f);
            for (long m = -half_; m <= half_; m++) {
                long n = c + m;
                if (n < audio_base_) continue;
                acc += taps_[size_t(m + half_)] * at(n) * lo_[n % 80];
            }
            bb_.push_back(acc);
        }
    }

    void run(bool eof) {
        extend_baseband();
        const long span = long(corr_.span());
        for (;;) {
            if (st_ == St::SYNC_WAIT) {
                if (bb_end() < mode_need_bb_) {
                    if (!eof) break;
                    logf("rx: preamble correlation %.2f at %.2f s of input, cut off by the end of input", hit_m_,
                         sec(hit_a_));
                    st_ = St::IDLE;
                    continue;
                }
                read_mode(eof);
                continue;
            }
            if (scan_t_ + span > bb_end()) break;
            const long t = scan_t_;
            // the 10 ms level block that ends at t
            if ((t + 1) % kBlock == 0 && st_ == St::BURST) burst_block(t + 1 - kBlock);
            if (st_ == St::BURST && cfg.rx_max > 0 && t * kDecim - a0_ >= long(cfg.rx_max * kFs))
                close_burst(t * kDecim, "longest burst");
            if (have_cand_ && t > cand_t_ + kHold) {
                have_cand_ = false;
                on_hit(cand_t_, cand_m_);
                if (st_ == St::SYNC_WAIT) continue;  // t is scanned once the mode is read
            }
            float m = corr_.evaluate(&bb_[size_t(t - bb_base_)]);
            if (m >= cfg.rx_threshold && (!have_cand_ || m > cand_m_)) {
                cand_t_ = t;
                cand_m_ = m;
                have_cand_ = true;
            }
            scan_t_++;
        }
        if (st_ == St::BURST && t75_) track75();
        if (st_ == St::BURST && job_) hand_over(audio_end_);
        if (st_ == St::BURST && job_) {
            long eom_a;
            {
                std::lock_guard<std::mutex> lk(g_dec_mu);
                eom_a = job_->eom_end_a;
            }
            if (eom_a >= 0 && eom_a <= audio_end_) close_burst(eom_a, "EOM");
        }
        if (st_ != St::BURST) m75_detect(eof);
        if (eof && st_ == St::BURST) close_burst(audio_end_, "end of input");
        trim();
    }

    // Give the streaming decoder the burst's audio up to audio sample `upto`
    void hand_over(long upto) {
        if (!job_ || upto <= pushed_a_) return;
        std::vector<float> c(size_t(upto - pushed_a_));
        for (long n = pushed_a_; n < upto; n++) c[size_t(n - pushed_a_)] = at(n);
        pushed_a_ = upto;
        std::lock_guard<std::mutex> lk(g_dec_mu);
        job_->chunks.push_back(std::move(c));
        g_dec_cv.notify_all();
    }

    // The 75 bps acquisition over the last kM75Window of input, from the end of the last
    // burst on. It reads the end of the preamble at the best-scoring frame boundary; with
    // the window ending inside a long preamble, that is a boundary before the true end. So a
    // preamble is taken when two runs, kM75Step apart, agree on its end (or at end of input).
    void m75_detect(bool eof) {
        if (!sacq_) return;
        if (!eof && audio_end_ < m75_next_) return;
        m75_next_ = audio_end_ + long(kM75Step * kFs);
        const long w0 = std::max({audio_end_ - long(kM75Window * kFs), m75_floor_, audio_base_});
        if (audio_end_ - w0 < 4 * kFs / 5) return;
        const m110a::m75::AcqTuning tune;
        if (sacq_->best(w0, audio_end_).z < kM75Prescreen * tune.min_z) { m75_cand_ = false; return; }
        std::vector<float> rf(audio_.begin() + (w0 - audio_base_), audio_.end());
        const RxConfig rc;
        const auto a = m110a::m75::acquire(rf, float(kFs), rc.carrier_freq, rc.coarse_search_range, tune);
        if (!a.found || !a.is_75 || !m110a::m75::clear_d(a, 1.1)) return;
        const long ds = w0 + a.data_start;
        const Mode mode = a.mode == m110a::ModeId::M75NS ? Mode::M75_SHORT : Mode::M75_LONG;
        // D1/D2 and the countdown must agree: 75S sends 3 frames, 75L 24 (MIL-STD-188-110
        // Table XI). The first frames of a 75L preamble score best as a 3-frame countdown
        // (measured: 4 frames in, at -6 dB, z 23.7 against a 75L 5,5 reading); that end is
        // not the preamble's.
        if (a.frames != (mode == Mode::M75_SHORT ? 3 : 24)) { m75_cand_ = false; return; }
        const bool agree = m75_cand_ && m75_cand_mode_ == mode && std::labs(ds - m75_cand_ds_) <= kM75Agree;
        if (!agree && !eof) {
            m75_cand_ = true;
            m75_cand_ds_ = ds;
            m75_cand_mode_ = mode;
            return;
        }
        m75_cand_ = false;
        start_burst75(mode, ds, a.frames, rc.carrier_freq + a.freq_offset_hz, a.z, a.pair_ratio);
    }

    void start_burst75(Mode mode, long ds, int frames, double carrier, double z, double pair_ratio) {
        Reception r;
        r.id = ++g_rx_ids;
        r.mode = mode;
        r.rate = uint32_t(mode_bitrate(mode));
        r.bf = blocking_factor(mode);
        r.sync_at = Clock::now();
        r.st = Reception::DECODING;
        id_ = r.id;
        mode_ = mode;
        preamble_frames_ = frames;
        hit_a_ = ds - long(frames) * kFs / 5;
        hit_t_ = hit_a_ / kDecim;
        hit_m_ = 0;
        a0_ = std::max(audio_base_, hit_a_ - kPreroll);
        t75_ = std::make_unique<Track75>(mode == Mode::M75_SHORT ? m110a::ModeId::M75NS : m110a::ModeId::M75NL, ds,
                                         carrier);
        m75_floor_ = ds;
        {
            std::lock_guard<std::mutex> lk(M.mu);
            deliver_ = M.rx_sync(r);
        }
        logf("rx: preamble sync at %.2f s of input (75 bps acquisition, preamble end %.2f s, %.2f s of input "
             "read): %s, significance %.1f, D1/D2 pair ratio %.2f, carrier %+.1f Hz; burst %llu%s",
             sec(hit_a_), sec(ds), sec(audio_end_), mode_name(mode).c_str(), z, pair_ratio,
             carrier - double(RxConfig().carrier_freq), (unsigned long long)id_, deliver_ ? "" : " (dropped)");
        st_ = St::BURST;
    }

    // Follow the 75 bps burst set by set as the audio arrives; close it at its EOM or when
    // the signal has gone.
    void track75() {
        Track75& t = *t75_;
        constexpr int sps = int(kFs / 2400);
        for (;;) {
            const long need = t.y_base + long(t.y.size());  // next matched filter output
            if (need + t.half >= audio_end_) break;
            while (t.y_base - t.half + long(t.mixed.size()) <= need + t.half) {
                const long n = t.y_base - t.half + long(t.mixed.size());
                const double ph = std::fmod(t.w * double(n), 2.0 * M_PI);
                t.mixed.push_back(std::complex<float>(float(at(n) * std::cos(ph)), float(-at(n) * std::sin(ph))));
            }
            std::complex<float> acc(0, 0);
            const size_t o = size_t(need - t.y_base);
            for (size_t j = 0; j < t.taps.size(); j++) acc += t.mixed[o + j] * t.taps[j];
            t.y.push_back(acc);
        }
        while (t.rake->available(t.k)) {
            if (t.k == 0) {
                auto pre = m110a::BrainPreambleEncoder().encode(t.mode == m110a::ModeId::M75NS ? 0 : 1,
                                                         t.mode == m110a::ModeId::M75NL);
                t.rake->init_from_preamble(std::vector<std::complex<float>>(pre.end() - m110a::brain::P_FRAME_LENGTH, pre.end()));
            }
            const auto o = t.rake->demod(t.k);
            int8_t b0, b1;
            m110a::m75::soft_bits(o, t.tune.soft_scale, b0, b1);
            t.soft.push_back(b0);
            t.soft.push_back(b1);
            t.ratio.push_back(o.ratio);
            t.note_signal();
            const long set_end = t.ds + (t.k + 1) * m110a::m75::SET_SYMBOLS * sps;
            t.k++;
            if (t.k % t.S == 0) {
                t.blocks = t.k / t.S;
                const auto info = m110a::m75::decode_soft(t.soft, t.mode);
                if (m110a::m75::find_eom(info) >= 0 || m110a::m75::find_eom_tolerant(info) >= 0) {
                    close_burst(set_end + kPreroll, "EOM");
                    return;
                }
            }
            const long hold = t.S + std::max(1L, std::lround(cfg.rx_gap * 2400.0 / m110a::m75::SET_SYMBOLS));
            if (t.k - 1 - t.last_sig >= hold) {
                close_burst(set_end + kPreroll, t.last_sig < 0 ? "no signal after the preamble" : "signal gone");
                return;
            }
        }
    }

    void on_hit(long t, float metric) {
        const long a = t * kDecim;
        if (st_ == St::BURST) {
            // the burst's own later preamble frames; past them, a new transmission
            if (a < hit_a_ + (preamble_frames_ + 1) * kFs / 5) return;
            close_burst(a - kPreroll, "next preamble");
        }
        st_ = St::SYNC_WAIT;
        hit_t_ = t;
        hit_a_ = a;
        hit_m_ = metric;
        mode_frames_ = 0;
        frames_used_ = 0;
        d1_sc_.fill(0.0f);
        d2_sc_.fill(0.0f);
        // D2 ends 352 symbols into the frame (the next frame's common-segment check needs less)
        mode_need_bb_ = t + 352L * kSps + 1;
    }

    // Match of the 32 symbols of block `block` (9 = D1, 10 = D2) of the preamble frame whose
    // common segment starts at scan sample t, against each of the 8 Walsh patterns, with the
    // carrier offset f taken out. Coherent over the block, so 0 for a wrong pattern.
    std::array<float, 8> walsh_scores(long t, int block, float f) const {
        std::array<float, 8> sc{};
        std::complex<float> x[32];
        for (int i = 0; i < 32; i++) {
            const int n = block * 32 + i;
            const double w = -2.0 * M_PI * f * n / 2400.0;
            x[i] = bb(t + long(n) * kSps) * std::complex<float>(float(std::cos(w)), float(std::sin(w)));
        }
        for (int d = 0; d < 8; d++) {
            std::complex<float> acc(0.0f, 0.0f);
            for (int i = 0; i < 32; i++) {
                const int s = (m110a::brain::psymbol[d][i % 8] + m110a::brain::pscramble[i]) % 8;
                acc += x[i] * std::complex<float>(m110a::brain::psk8_i[s], -m110a::brain::psk8_q[s]);
            }
            sc[d] = std::abs(acc);
        }
        return sc;
    }
    static int best_of(const std::array<float, 8>& sc, float& ratio) {
        int b = 0;
        for (int d = 1; d < 8; d++) if (sc[d] > sc[b]) b = d;
        float second = 0;
        for (int d = 0; d < 8; d++) if (d != b) second = std::max(second, sc[d]);
        ratio = sc[b] / std::max(second, 1e-12f);
        return b;
    }

    // D1/D2 (MIL-STD-188-110 Table XI) from the preamble frames from the hit on: the Walsh
    // matches of each frame whose common segment correlates are summed until one pattern leads
    // the next by 2:1 in both, over up to 3 frames. A hit with no readable mode is not a preamble.
    void read_mode(bool eof) {
        const long fr = 480L * kSps;
        const long tf = hit_t_ + long(mode_frames_) * fr;
        if (mode_frames_ == 0) corr_.evaluate(&bb(hit_t_), &hit_f_);
        const bool frame_ok = mode_frames_ == 0 || corr_.evaluate(&bb(tf)) >= cfg.rx_threshold;
        if (frame_ok) {
            auto s1 = walsh_scores(tf, 9, hit_f_), s2 = walsh_scores(tf, 10, hit_f_);
            for (int d = 0; d < 8; d++) { d1_sc_[d] += s1[d]; d2_sc_[d] += s2[d]; }
            frames_used_++;
        }
        mode_frames_++;
        float r1, r2;
        const int d1 = best_of(d1_sc_, r1), d2 = best_of(d2_sc_, r2);
        Mode mode;
        const bool known = mode_from_d1d2(d1, d2, mode);
        if (known && r1 >= 2.0f && r2 >= 2.0f) {
            if (is_75(mode) && sacq_) {
                // 75 bps is taken by the 75 bps acquisition, which reads the whole preamble and
                // where it ends (m75_detect); its burst ends at the EOM, not by level
                if (sec(hit_a_) - last75_log_ > 5.0) {
                    logf("rx: %s preamble frame at %.2f s of input: left to the 75 bps acquisition",
                         mode_name(mode).c_str(), sec(hit_a_));
                    last75_log_ = sec(hit_a_);
                }
                st_ = St::IDLE;
                return;
            }
            start_burst(mode);
            return;
        }
        if (mode_frames_ < 3 && !eof) {
            mode_need_bb_ = hit_t_ + long(mode_frames_) * fr + 352L * kSps + 1;
            return;
        }
        logf("rx: preamble correlation %.2f at %.2f s of input, mode not read (D1 %d %.1f:1, D2 %d %.1f:1, "
             "%d frames): ignored", hit_m_, sec(hit_a_), d1, r1, d2, r2, frames_used_);
        st_ = St::IDLE;
    }

    void start_burst(Mode mode) {
        Reception r;
        r.id = ++g_rx_ids;
        r.mode = mode;
        r.rate = uint32_t(mode_bitrate(mode));
        r.bf = blocking_factor(mode);
        r.sync_at = Clock::now();
        r.st = Reception::DECODING;
        id_ = r.id;
        mode_ = mode;
        preamble_frames_ = mode_is_long(mode) ? 24 : 3;
        a0_ = std::max(audio_base_, hit_a_ - kPreroll);
        // The burst ends where its level falls to the geometric mean of the signal (over the
        // first preamble frame) and the noise before it (the quietest 0.1 s of the second
        // before the hit), measured in the signal's own band; never above 1/30 of the signal.
        const long fr = kFs / 5 / kDecim;  // one frame of scan baseband
        double ps = bb_power(hit_t_, hit_t_ + fr);
        double pn = -1;
        for (long j = hit_t_ - 10 * fr / 2; j + fr / 2 <= hit_t_ - fr / 2; j += fr / 2) {
            double p = bb_power(j, j + fr / 2);
            if (p >= 0 && (pn < 0 || p < pn)) pn = p;
        }
        end_level_ = std::max(pn > 0 ? std::sqrt(pn * ps) : 0.0, ps / 30.0);
        level_from_ = hit_t_ + fr;
        gap_.clear();
        gap_sum_ = 0;
        {
            std::lock_guard<std::mutex> lk(M.mu);
            deliver_ = M.rx_sync(r);
        }
        if (deliver_) {
            // decoded as it arrives, from 0.25 s before the preamble found
            job_ = std::make_shared<DecodeJob>();
            job_->id = id_;
            job_->mode = mode;
            job_->t0 = sec(a0_);
            job_->a0 = a0_;
            pushed_a_ = a0_;
            {
                std::lock_guard<std::mutex> lk(g_dec_mu);
                g_dec_q.push_back(job_);
            }
            hand_over(audio_end_);
        }
        logf("rx: preamble sync at %.2f s of input: %s, correlation %.2f; burst %llu%s; level %.1f dB over %s",
             sec(hit_a_), mode_name(mode).c_str(), hit_m_, (unsigned long long)id_, deliver_ ? "" : " (dropped)",
             pn > 0 ? 10.0 * std::log10(ps / pn) : 0.0, pn > 0 ? "the noise before it" : "nothing measured before it");
        st_ = St::BURST;
    }

    void burst_block(long j0) {
        if (t75_ || j0 < level_from_) return;
        double p = bb_power(j0, j0 + kBlock);
        gap_.push_back(p);
        gap_sum_ += p;
        if (long(gap_.size()) > gap_blocks_) { gap_sum_ -= gap_.front(); gap_.pop_front(); }
        if (long(gap_.size()) == gap_blocks_ && gap_sum_ / double(gap_blocks_) < end_level_)
            close_burst((j0 + kBlock) * kDecim, "level");
    }

    void close_burst(long end_a, const char* why) {
        end_a = std::min(end_a, audio_end_);
        logf("rx: burst %llu ends at %.2f s of input (%s), %.2f s long", (unsigned long long)id_, sec(end_a), why,
             sec(end_a - a0_));
        if (job_) {
            // the streaming decoder has the audio up to here (or past it: what it was given
            // as the scanner read it stays given; the decode ends at the EOM in any case)
            hand_over(end_a);
            std::lock_guard<std::mutex> lk(g_dec_mu);
            job_->t1 = sec(std::max(end_a, pushed_a_));
            job_->ended = true;
            g_dec_cv.notify_all();
            job_.reset();
        } else if (deliver_ && end_a > a0_) {
            auto j = std::make_shared<DecodeJob>();
            j->id = id_;
            j->mode = mode_;
            j->forced = t75_ != nullptr;  // found by the 75 bps finder
            j->t0 = sec(a0_);
            j->t1 = sec(end_a);
            std::vector<float> x(size_t(end_a - a0_));
            for (long n = a0_; n < end_a; n++) x[size_t(n - a0_)] = at(n);
            j->chunks.push_back(std::move(x));
            j->ended = true;
            std::lock_guard<std::mutex> lk(g_dec_mu);
            g_dec_q.push_back(std::move(j));
            g_dec_cv.notify_all();
        } else if (deliver_) {
            std::lock_guard<std::mutex> lk(M.mu);
            M.rx_result(id_, false, {});
        }
        if (t75_)
            logf("rx: 75 bps burst %llu: %ld sets followed, %ld blocks decoded, last set with signal %ld",
                 (unsigned long long)id_, t75_->k, t75_->blocks, t75_->last_sig);
        t75_.reset();
        m75_floor_ = std::max(m75_floor_, end_a);
        m75_cand_ = false;
        st_ = St::IDLE;
    }

    void trim() {
        const long from = st_ == St::IDLE ? scan_t_ : std::min(scan_t_, hit_t_);
        long keep_bb = from - 2 * kFs / kDecim;  // 2 s: the noise before a hit
        if (keep_bb - bb_base_ > 4 * kFs / kDecim) {
            bb_.erase(bb_.begin(), bb_.begin() + (keep_bb - bb_base_));
            bb_base_ = keep_bb;
        }
        long keep_a = std::min(bb_end() * kDecim - half_, scan_t_ * kDecim - kPreroll - kFs);
        if (sacq_) keep_a = std::min(keep_a, audio_end_ - long((kM75Window + 1.0) * kFs));  // the 75 bps window
        if (st_ != St::IDLE) keep_a = std::min(keep_a, std::min(a0_, hit_a_ - kPreroll));
        if (keep_a - audio_base_ > 10 * kFs) {
            audio_.erase(audio_.begin(), audio_.begin() + (keep_a - audio_base_));
            audio_base_ = keep_a;
        }
    }

    PreambleCorrelator corr_;
    std::vector<float> taps_;
    long half_ = 0;
    std::complex<float> lo_[80];
    long gap_blocks_ = 50;

    std::vector<float> audio_;
    long audio_base_ = 0, audio_end_ = 0;
    std::vector<std::complex<float>> bb_;
    long bb_base_ = 0;
    long scan_t_ = 0;

    bool have_cand_ = false;
    long cand_t_ = 0;
    float cand_m_ = 0;

    St st_ = St::IDLE;
    long hit_t_ = 0, hit_a_ = 0;
    float hit_m_ = 0;
    float hit_f_ = 0;  // carrier offset, Hz, from the hit's common segment
    int mode_frames_ = 0, frames_used_ = 0;
    std::array<float, 8> d1_sc_{}, d2_sc_{};
    long mode_need_bb_ = 0;

    uint64_t id_ = 0;
    Mode mode_ = Mode::AUTO;
    bool deliver_ = false;
    int preamble_frames_ = 3;
    long a0_ = 0;
    double end_level_ = 0;
    long level_from_ = 0;
    std::deque<double> gap_;
    double gap_sum_ = 0;

    // the correlator burst's streaming decode
    std::shared_ptr<DecodeJob> job_;
    long pushed_a_ = 0;  // audio handed over to it, up to here

    // 75 bps
    std::unique_ptr<m110a::m75::SlidingAcq> sacq_;  // only when configured for 75 bps
    std::unique_ptr<Track75> t75_;
    long m75_next_ = 0;    // input sample at which the 75 bps acquisition runs next
    long m75_floor_ = 0;   // it searches from here on: the end of the last burst
    bool m75_cand_ = false;
    long m75_cand_ds_ = 0;
    Mode m75_cand_mode_ = Mode::AUTO;
    double last75_log_ = -1e9;
};

void rx_scan() {
    auto sc = std::make_unique<Scanner>();
    std::vector<float> x;
    while (g_audio.pop(x)) {
        if (cfg.rx_110d) g_audio_d.push(x, false);
        sc->feed(x);
    }
    g_audio_d.push({}, true);
    sc->finish();
}

// The 110D receiver: the same audio through the Appendix D streaming receiver (appd_stream.h),
// which finds a transmission by its preamble (a valid down-count and a WID with a good checksum),
// decodes it and hands it over complete. The reception is then delivered as a 110A one is when
// it is decoded whole: CARRIER DETECTED comes with the decoded transmission, not with its
// preamble. D.5.4.3 and D.5.4.5.3 allow complete blocks without EOM. Deliver the decoded
// blocks with a private no-EOM verdict because the final block may contain fill.
void rx_d110() {
    m110d::RxOptions opt;
    m110d::StreamRx srx(opt, int(kFs), cfg.rx_max > 0 ? cfg.rx_max : 120.0,
                        [](const m110d::RxResult& r, long long seg0, int fs, const std::string& note) {
        if (!r.acquired || !r.wid.checksum_ok) return;
        const auto* ip = m110d::interleaver_params(r.wid.waveform, r.wid.interleaver);
        if (!ip) { logf("rx: 110D preamble names a waveform with no interleaver: dropped"); return; }
        Reception rc;
        rc.id = ++g_rx_ids;
        const Wave w{Mode::AUTO, r.wid.waveform, r.wid.interleaver};
        rc.label = wave_name(w);
        rc.appd_start = seg0 + r.preamble_start_sample;
        rc.rate = wave_rate(w);
        rc.bf = wave_bf(w);
        rc.pk = rc.bf;
        while (rc.pk / 8 > tcp::kMaxData) rc.pk /= 2;
        rc.sync_at = Clock::now();
        rc.st = Reception::DECODING;
        const bool ok = !r.bytes.empty();
        logf("rx: 110D %s %u bps at %.2f s of input: %zu bytes, %s%s%s; burst %llu", rc.label.c_str(), rc.rate,
             double(seg0) / fs + r.acq_time, r.bytes.size(), r.eom ? "EOM found" : "no EOM",
             note.empty() ? "" : ", ", note.c_str(), (unsigned long long)rc.id);
        std::lock_guard<std::mutex> lk(M.mu);
        if (!M.rx_sync(rc)) return;
        M.rx_result(rc.id, ok, r.bytes, {}, !r.eom);
    });
    std::vector<float> x;
    if (!cfg.rx_110d) return;
    while (g_audio_d.pop(x)) srx.push(std::vector<double>(x.begin(), x.end()));
    srx.finish();
}

void rx_reader() {
    struct EndOfInput {  // whatever way the reader leaves, the scanner sees the end
        ~EndOfInput() { g_audio.push({}, true); }
    } end_of_input;
    if (cfg.rx_in.empty()) return;
    int fd = cfg.rx_in == "-" ? 0 : ::open(cfg.rx_in.c_str(), O_RDONLY);
    if (fd < 0) { logf("rx: cannot open %s", cfg.rx_in.c_str()); return; }
    struct stat sb;
    if (fstat(fd, &sb) == 0 && S_ISREG(sb.st_mode)) {
        // a file is read once a DTE is there to take it; a stream is read from the start, so
        // nothing backs up behind the modem
        std::unique_lock<std::mutex> lk(M.mu);
        M.cv.wait(lk, [] { return M.stop || M.dte(); });
    }
    auto readn = [&](uint8_t* b, size_t n) -> size_t {
        size_t got = 0;
        while (got < n) {
            ssize_t r = ::read(fd, b + got, n - got);
            if (r < 0 && errno == EINTR) continue;
            if (r <= 0) break;
            got += size_t(r);
        }
        return got;
    };
    // WAV header (RIFF), or raw s16le 48 kHz mono
    uint8_t hdr[12];
    size_t pre = readn(hdr, 12);
    std::vector<uint8_t> carry;
    if (pre == 12 && !std::memcmp(hdr, "RIFF", 4) && !std::memcmp(hdr + 8, "WAVE", 4)) {
        for (;;) {
            uint8_t c[8];
            if (readn(c, 8) != 8) { logf("rx: WAV without a data chunk"); return; }
            uint32_t sz = c[4] | c[5] << 8 | c[6] << 16 | uint32_t(c[7]) << 24;
            if (!std::memcmp(c, "data", 4)) break;
            std::vector<uint8_t> b(sz + (sz & 1));
            if (readn(b.data(), b.size()) != b.size()) { logf("rx: short WAV chunk"); return; }
            if (!std::memcmp(c, "fmt ", 4)) {
                int fmt = b[0] | b[1] << 8, ch = b[2] | b[3] << 8, bits = b[14] | b[15] << 8;
                uint32_t sr = b[4] | b[5] << 8 | b[6] << 16 | uint32_t(b[7]) << 24;
                if (fmt != 1 || ch != 1 || bits != 16 || sr != 48000) {
                    logf("rx: only 16-bit mono 48 kHz PCM WAV is supported");
                    return;
                }
            }
        }
    } else {
        carry.assign(hdr, hdr + pre);
    }
    const size_t blk = 480;  // 10 ms
    std::vector<uint8_t> raw(blk * 2);
    uint64_t total = 0;
    for (;;) {
        size_t have = std::min(carry.size(), raw.size());
        std::memcpy(raw.data(), carry.data(), have);
        carry.erase(carry.begin(), carry.begin() + have);
        size_t got = have + readn(raw.data() + have, raw.size() - have);
        size_t ns = got / 2;
        std::vector<float> x(ns);
        for (size_t i = 0; i < ns; i++) x[i] = float(int16_t(raw[2 * i] | raw[2 * i + 1] << 8)) / 32768.0f;
        total += ns;
        g_audio.push(std::move(x), false);
        if (ns < blk) break;
    }
    logf("rx: input ended after %.2f s of audio", double(total) / kFs);
    if (fd > 0) ::close(fd);
}

[[noreturn]] void usage(const char* msg) {
    if (msg) fprintf(stderr, "m110_lan: %s\n", msg);
    fprintf(stderr,
            "usage: m110_lan [--mode M] [--mode-file PATH] [--tx-out FILE|-] [--tx-format wav|raw] [--rx-in FILE|-]\n"
            "                [--port P] [--rci-port P] [--udp-port P] [--bind ADDR]\n"
            "                [--duplex full|half-tx|half-rx] [--rx-fast] [--rx-gap S] [--rx-max S]\n"
            "                [--rx-threshold X] [--rx-low-quality]\n"
            "                [--tx-lead S] [--tx-tail S] [--tx-queue BYTES] [--rx-queue BYTES] [--min-latency MS] [--max-latency MS]\n"
            "  --mode       transmit waveform: 75S 75L 150S 150L 300S 300L 600S 600L 1200S 1200L 2400S 2400L\n"
            "               4800S (default 600S), or a 110D waveform D<wid 0-13><U|S|M|L>, e.g. D3S.\n"
            "               4800L is refused: no data path.\n"
            "               Appendix A gives the DTE no rate select: the mode is set here (A.5.1.2.1)\n"
            "  --local-tx-mode  enable local per-burst 110A transmit mode control on 127.0.0.1\n"
            "  --socket-mode data-only (default), synchronous or async-standard\n"
            "  --async-data-bits 5|6|7|8, --async-stop-bits 1|2, --async-parity none|even|odd\n"
            "               framing options apply only to async-standard\n"
            "  --activity-feed SOCKET RADIO   report data activity to gale-rx over its live socket\n"
            "  --tx-out     transmit audio: a WAV file per transmission (%%d in the name numbers them)\n"
            "               or - for raw s16le 48 kHz on stdout\n"
            "  --rx-in      receive audio: WAV (16-bit mono 48 kHz) or raw s16le 48 kHz; - is stdin\n"
            "  --rx-gap     a burst ends after S seconds below its own end level (default 0.5)\n"
            "  --rx-max     longest burst, seconds (default 120)\n"
            "  --rx-threshold  preamble correlation that starts a burst, 0..1 (default 0.45)\n"
            "  --rx-low-quality  deliver bytes the decoder scores below its quality gate (default off;\n"
            "               Appendix A has no field to mark them, so only the log says so)\n"
            "  --rx-110d    also receive Appendix D (automatic WID and interleaver).\n"
            "  --rx-verdict-fd FD   send decode verdicts to a private local datagram socket\n"
            "  --rx-squelch is accepted and has no effect: bursts are found by their preamble\n");
    exit(2);
}

}  // namespace

int main(int argc, char** argv) {
    bool async_options = false;
    bool also_rx_110d = false;
    for (int i = 1; i < argc; i++) {
        std::string a = argv[i];
        auto val = [&]() -> std::string { if (++i >= argc) usage("missing value"); return argv[i]; };
        if (a == "--mode") cfg.mode_name = val();
        else if (a == "--socket-mode") {
            const auto mode = val();
            if (mode == "data-only" || mode == "async-standard") {
                cfg.socket_setup.sync = tcp::ASYNCHRONOUS;
                cfg.socket_setup.mode = mode == "data-only" ? tcp::DATA_ONLY : tcp::STANDARD;
            } else if (mode == "synchronous") {
                cfg.socket_setup.sync = tcp::SYNCHRONOUS;
            } else usage("invalid --socket-mode");
        } else if (a == "--async-data-bits") {
            const auto bits = val();
            if (bits.size() != 1 || bits[0] < '5' || bits[0] > '8') usage("invalid --async-data-bits");
            cfg.serial.data = unsigned(bits[0] - '0');
            async_options = true;
        } else if (a == "--async-stop-bits") {
            const auto bits = val();
            if (bits != "1" && bits != "2") usage("invalid --async-stop-bits");
            cfg.serial.stops = unsigned(bits[0] - '0');
            async_options = true;
        } else if (a == "--async-parity") {
            const auto parity = val();
            if (parity != "none" && parity != "even" && parity != "odd") usage("invalid --async-parity");
            cfg.serial.parity = parity != "none";
            cfg.serial.odd = parity == "odd";
            async_options = true;
        }
        else if (a == "--local-tx-mode") cfg.local_tx_mode = true;
        else if (a == "--activity-feed") {
            cfg.activity_feed = val();
            cfg.radio = val();
            if (cfg.activity_feed.size() >= sizeof(sockaddr_un::sun_path) || cfg.radio.empty() ||
                cfg.radio.find_first_not_of("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_.-") != std::string::npos)
                usage("expected --activity-feed SOCKET RADIO");
        }
        else if (a == "--mode-file") cfg.mode_file = val();
        else if (a == "--tx-out") cfg.tx_out = val();
        else if (a == "--tx-format") cfg.tx_format = val();
        else if (a == "--rx-in") cfg.rx_in = val();
        else if (a == "--port") cfg.tcp_port = atoi(val().c_str());
        else if (a == "--rci-port") cfg.rci_port = atoi(val().c_str());
        else if (a == "--udp-port") cfg.udp_port = atoi(val().c_str());
        else if (a == "--bind") cfg.bind = val();
        else if (a == "--rx-110d") also_rx_110d = true;
        else if (a == "--rx-fast") cfg.rx_realtime = false;
        else if (a == "--rx-verdict-fd") cfg.rx_verdict_fd = atoi(val().c_str());
        else if (a == "--verbose") cfg.verbose = true;
        else if (a == "--rx-gap") cfg.rx_gap = atof(val().c_str());
        else if (a == "--rx-squelch") { val(); logf("--rx-squelch has no effect: bursts are found by their preamble"); }
        else if (a == "--rx-max") cfg.rx_max = atof(val().c_str());
        else if (a == "--rx-threshold") cfg.rx_threshold = atof(val().c_str());
        else if (a == "--rx-low-quality") cfg.rx_low_quality = true;
        else if (a == "--tx-lead") cfg.tx_lead = atof(val().c_str());
        else if (a == "--tx-tail") cfg.tx_tail = atof(val().c_str());
        else if (a == "--tx-queue") cfg.tx_queue = size_t(atol(val().c_str()));
        else if (a == "--rx-queue") {
            const long capacity = atol(val().c_str());
            if (capacity <= 0) usage("--rx-queue must be positive");
            cfg.rx_queue = size_t(capacity);
        }
        else if (a == "--min-latency") cfg.min_latency_ms = uint32_t(atol(val().c_str()));
        else if (a == "--max-latency") cfg.max_latency_ms = uint32_t(atol(val().c_str()));
        else if (a == "--udp-set-timeout") cfg.udp_set_timeout = atof(val().c_str());
        else if (a == "--duplex") {
            std::string d = val();
            if (d == "full") cfg.duplex = Duplex::FULL;
            else if (d == "half-tx") cfg.duplex = Duplex::HALF_TX_MASTER;
            else if (d == "half-rx") cfg.duplex = Duplex::HALF_RX_MASTER;
            else usage("--duplex takes full, half-tx or half-rx");
        } else if (a == "-h" || a == "--help") usage(nullptr);
        else usage(("unknown option " + a).c_str());
    }
    if (async_options && !cfg.serial_framed()) usage("async framing options require --socket-mode async-standard");
    cfg.socket_setup.data_bits = uint8_t(cfg.serial.data - 5);
    cfg.socket_setup.stop_bits = uint8_t(cfg.serial.stops - 1);
    cfg.socket_setup.parity = !cfg.serial.parity ? tcp::NO_PARITY : cfg.serial.odd ? tcp::ODD : tcp::EVEN;
    auto m = parse_wave(cfg.mode_name);
    if (!m) {
        logf("transmit waveform %s is not supported: this modem has a data path for 75S 75L 150S 150L 300S "
             "300L 600S 600L 1200S 1200L 2400S 2400L 4800S, and for the 110D waveforms D<wid 0-13><U|S|M|L> "
             "that Appendix D defines at 3 kHz", cfg.mode_name.c_str());
        return 2;
    }
    cfg.rx_110d = also_rx_110d || m->d();
    cfg.mode = m->d() ? Mode::M600_SHORT : m->a;
    M.tx_wave = *m;
    g_tx_d110 = m->d();
    if (cfg.local_tx_mode && cfg.bind != "127.0.0.1") usage("--local-tx-mode needs --bind 127.0.0.1");
    sigset_t reload_signals;
    if (!cfg.mode_file.empty()) {
        auto mode = load_tx_mode(cfg.mode_file);
        if (!mode) usage("--mode-file must contain one supported transmit mode");
        M.tx_wave = *mode;
        g_tx_d110 = mode->d();
        cfg.rx_110d = also_rx_110d || mode->d();
        sigemptyset(&reload_signals);
        sigaddset(&reload_signals, SIGHUP);
        if (pthread_sigmask(SIG_BLOCK, &reload_signals, nullptr))
            usage("cannot set up SIGHUP reload");
    }
    if (cfg.tx_out.empty()) usage("--tx-out is required");
    if (cfg.tx_format.empty()) cfg.tx_format = cfg.tx_out == "-" ? "raw" : "wav";
    if (cfg.tx_format != "wav" && cfg.tx_format != "raw") usage("--tx-format takes wav or raw");
    if (cfg.tx_queue < 2 * tcp::kMaxData) usage("--tx-queue is below two packets");

    // The decoder prints to stdout; keep stdout for audio and send fd 1 to stderr.
    g_audio_out_fd = ::dup(1);
    ::dup2(2, 1);
    signal(SIGPIPE, SIG_IGN);

    int tl = listen_tcp(cfg.tcp_port);
    int rl = listen_tcp(cfg.rci_port);
    M.udp_fd = ::socket(AF_INET, SOCK_DGRAM, 0);
    sockaddr_in ua{};
    ua.sin_family = AF_INET;
    ua.sin_port = htons(uint16_t(cfg.udp_port));
    inet_pton(AF_INET, cfg.bind.c_str(), &ua.sin_addr);
    if (::bind(M.udp_fd, reinterpret_cast<sockaddr*>(&ua), sizeof ua)) {
        logf("cannot bind UDP %d: %s", cfg.udp_port, strerror(errno));
        return 1;
    }
    logf("ready: tcp %d, rci %d, udp %d, tx %s %u bps blocking factor %u", cfg.tcp_port, cfg.rci_port, cfg.udp_port,
         wave_name(M.tx_wave).c_str(), unsigned(wave_rate(M.tx_wave)), wave_bf(M.tx_wave));

    std::thread(accept_loop, tl, rl).detach();
    std::thread(udp_loop).detach();
    std::thread(timer_loop).detach();
    if (!cfg.mode_file.empty()) std::thread(mode_reload_loop, reload_signals).detach();
    std::thread(tx_loop).detach();
    std::thread(rx_decode).detach();
    std::thread(rx_scan).detach();
    std::thread(rx_d110).detach();
    std::thread rx(rx_reader);
    // wake the reader of a file input when a DTE arrives
    std::thread([] {
        while (!M.stop) {
            { std::lock_guard<std::mutex> lk(M.mu); if (M.dte()) M.cv.notify_all(); }
            std::this_thread::sleep_for(std::chrono::milliseconds(50));
        }
    }).detach();
    rx.join();
    for (;;) pause();
}
