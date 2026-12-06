// SPDX-License-Identifier: GPL-3.0-or-later
//
// ale-multi — decode many ALE channels at once from one wideband I/Q stream.
//
// Reads interleaved int16 I/Q (CS16) on stdin, as phoenix-wwv's rsp2_stream.py
// writes it, so one RSP2 stream can feed wwv_live and ale-multi together:
//
//   rsp2_stream.py --wwv-khz 5000 --offset-khz 100 --rate 2000000 --anchor-out a.json \
//     | tee >(wwv_live ...) \
//     | ale-multi --rate 2000000 --center-khz 4900 --anchor-in a.json 5357 5371.5 ...
//
// Each channel is a USB dial frequency in kHz. One worker thread per channel.
// Output: one JSON line per decoded word on stdout, with the channel, the input
// sample it ended at, and its UTC.

#include "ale_receiver.h"
#include "Codec/ale_decoder.h"
#include "channelizer.h"

#include <atomic>
#include <barrier>
#include <chrono>
#include <cinttypes>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <memory>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

namespace {

void usage() {
    std::fprintf(stderr,
        "usage: ale-multi --rate SPS --center-khz KHZ [options] DIAL_KHZ...\n"
        "  --rate SPS        input I/Q rate, a multiple of 8000 whose factors are <= 10\n"
        "  --center-khz KHZ  tuner frequency of the I/Q stream\n"
        "  DIAL_KHZ          USB dial frequency of each ALE channel\n"
        "options:\n"
        "  --offsets LIST    frequency offsets to search, Hz (default 0,±125,±250,±375,±500)\n"
        "  --max-fec N       drop words needing more than N Golay corrections, 0..24 (default 3;\n"
        "                    hard decoding never exceeds 6)\n"
        "  --soft            soft decisions (as ale-rx --soft): tone-power likelihoods, soft\n"
        "                    (Chase) Golay and the soft quality gate\n"
        "  --anchor-in FILE  rsp2_stream.py --anchor-out JSON: UTC of input sample 0\n"
        "  --hold-secs S     rsp2_stream.py output hold, used until the anchor file exists\n"
        "                    (default 3)\n"
        "  --t0 UNIX         UTC of input sample 0 (for a recording)\n"
        "  --stats-secs S    status line on stderr every S seconds (default 60, 0 = off)\n"
        "  --audio-dir DIR   also write each channel's 8 kHz audio to DIR/<khz>.s16\n");
}

std::mutex out_mtx;

std::string utc_string(double unix_s) {
    time_t s = static_cast<time_t>(unix_s);
    struct tm tm;
    gmtime_r(&s, &tm);
    char buf[64];
    int ms = static_cast<int>((unix_s - static_cast<double>(s)) * 1000.0);
    std::snprintf(buf, sizeof buf, "%04d-%02d-%02dT%02d:%02d:%02d.%03dZ", tm.tm_year + 1900,
                  tm.tm_mon + 1, tm.tm_mday, tm.tm_hour, tm.tm_min, tm.tm_sec, ms);
    return buf;
}

double now_unix() {
    timespec ts;
    clock_gettime(CLOCK_REALTIME, &ts);
    return ts.tv_sec + ts.tv_nsec / 1e9;
}

// UTC of input sample 0: from rsp2_stream's anchor file once it exists, else
// the arrival time of the first block less its length and the producer's hold.
struct TimeBase {
    std::atomic<double> t0{0};
    std::atomic<bool> from_anchor{false};
    const char* anchor_path = nullptr;

    void poll() {
        if (!anchor_path || from_anchor) return;
        FILE* f = std::fopen(anchor_path, "r");
        if (!f) return;
        char buf[4096];
        size_t n = std::fread(buf, 1, sizeof buf - 1, f);
        std::fclose(f);
        buf[n] = 0;
        const char* k = std::strstr(buf, "\"in_sample0_unix\"");
        if (!k) return;
        k = std::strchr(k, ':');
        if (!k) return;
        char* end = nullptr;
        double v = std::strtod(k + 1, &end);
        if (end == k + 1 || v < 1e9) return;
        t0 = v;
        from_anchor = true;
        std::fprintf(stderr, "ale-multi: anchor from %s: sample 0 at %s\n", anchor_path,
                     utc_string(v).c_str());
    }
};

struct Worker {
    std::unique_ptr<gale::Channel> ch;
    std::unique_ptr<gale::AleReceiver> rx;
    std::vector<int16_t> audio;
    uint64_t audio_pos = 0;  // audio samples produced so far
    uint64_t words = 0;
    double busy_s = 0;
    FILE* audio_out = nullptr;
};

}  // namespace

int main(int argc, char** argv) {
    double rate = 0, center_khz = -1, hold_s = 3.0, t0_arg = 0, stats_s = 60;
    std::vector<double> offsets = gale::default_offsets();
    unsigned max_fec = 3;
    std::vector<double> dials;
    const char* audio_dir = nullptr;
    TimeBase tb;

    for (int i = 1; i < argc; ++i) {
        auto need = [&](const char* o) -> const char* {
            if (i + 1 >= argc) { std::fprintf(stderr, "ale-multi: %s needs a value\n", o); std::exit(2); }
            return argv[++i];
        };
        const char* a = argv[i];
        if (!std::strcmp(a, "--rate")) rate = std::atof(need(a));
        else if (!std::strcmp(a, "--center-khz")) center_khz = std::atof(need(a));
        else if (!std::strcmp(a, "--anchor-in")) tb.anchor_path = need(a);
        else if (!std::strcmp(a, "--hold-secs")) hold_s = std::atof(need(a));
        else if (!std::strcmp(a, "--t0")) t0_arg = std::atof(need(a));
        else if (!std::strcmp(a, "--stats-secs")) stats_s = std::atof(need(a));
        else if (!std::strcmp(a, "--audio-dir")) audio_dir = need(a);
        else if (!std::strcmp(a, "--max-fec")) {
            long v = std::strtol(need(a), nullptr, 10);
            if (v < 0 || v > 24) { std::fprintf(stderr, "ale-multi: --max-fec takes 0..24\n"); return 2; }
            max_fec = static_cast<unsigned>(v);
        }
        else if (!std::strcmp(a, "--soft")) ale::ALEDecoder::set_soft_combining(true);
        else if (!std::strcmp(a, "--offsets")) {
            if (!gale::parse_offsets(need(a), offsets)) {
                std::fprintf(stderr, "ale-multi: bad --offsets list\n");
                return 2;
            }
        }
        else if (!std::strcmp(a, "-h") || !std::strcmp(a, "--help")) { usage(); return 0; }
        else if (a[0] == '-' && a[1] != 0) { std::fprintf(stderr, "ale-multi: unknown option %s\n", a); usage(); return 2; }
        else {
            char* end = nullptr;
            double v = std::strtod(a, &end);
            if (*end || v <= 0) { std::fprintf(stderr, "ale-multi: bad dial frequency %s\n", a); return 2; }
            dials.push_back(v);
        }
    }
    if (rate <= 0 || center_khz < 0 || dials.empty()) { usage(); return 2; }
    if (t0_arg > 0) { tb.t0 = t0_arg; tb.from_anchor = true; }

    std::vector<Worker> workers(dials.size());
    for (size_t c = 0; c < dials.size(); ++c) {
        Worker& w = workers[c];
        try {
            w.ch = std::make_unique<gale::Channel>(rate, center_khz * 1e3, dials[c] * 1e3);
        } catch (const std::exception& e) {
            std::fprintf(stderr, "ale-multi: %.3f kHz: %s\n", dials[c], e.what());
            return 2;
        }
        if (audio_dir) {
            std::string p = std::string(audio_dir) + "/" + std::to_string(dials[c]) + ".s16";
            w.audio_out = std::fopen(p.c_str(), "wb");
            if (!w.audio_out) { std::perror(p.c_str()); return 1; }
        }
        double dial = dials[c];
        gale::Channel* ch = w.ch.get();
        Worker* wp = &w;
        w.rx = std::make_unique<gale::AleReceiver>(
            offsets, max_fec,
            [dial, ch, wp, rate, &tb](const ale::ALEWord& word, uint64_t s8, double off) {
                // Audio sample s8 left the channelizer from input sample s8*D - delay.
                double in_sample = static_cast<double>(s8) * ch->decimation() - ch->delay_in();
                if (in_sample < 0) in_sample = 0;
                double unix_s = tb.t0 + in_sample / rate;
                ++wp->words;
                std::lock_guard<std::mutex> lk(out_mtx);
                std::printf("{\"utc\":\"%s\",\"unix\":%.3f,\"time_from\":\"%s\",\"khz\":%.3f,"
                            "\"in_sample\":%.0f,\"type\":\"%s\",\"chars\":\"%s\",\"word\":\"%06x\","
                            "\"offset_hz\":%.0f,\"fec\":%u,\"votes\":%u,\"sinad\":%.1f}\n",
                            utc_string(unix_s).c_str(), unix_s, tb.from_anchor ? "anchor" : "clock",
                            dial, in_sample, ale::WordParser::word_type_name(word.type),
                            gale::json_chars(word).c_str(), gale::word24(word), off,
                            word.fec_errors, word.unanimous_votes, word.sinad_db);
                std::fflush(stdout);
            });
        std::fprintf(stderr, "ale-multi: %.3f kHz: decimate %u in %s, delay %.0f samples\n",
                     dial, ch->decimation(), ch->describe().c_str(), ch->delay_in());
    }

    // Block of input shared read-only by all workers; one barrier per block.
    const size_t BLOCK = static_cast<size_t>(rate / 50);  // 20 ms
    std::vector<int16_t> raw(BLOCK * 2);
    std::vector<gale::cf> iq(BLOCK);
    size_t iq_n = 0;
    std::atomic<bool> done{false};
    std::barrier sync(static_cast<std::ptrdiff_t>(workers.size() + 1));

    std::vector<std::thread> threads;
    for (auto& w : workers) {
        threads.emplace_back([&, wp = &w] {
            for (;;) {
                sync.arrive_and_wait();  // block ready
                if (done) break;
                auto t = std::chrono::steady_clock::now();
                wp->audio.clear();
                wp->ch->process(iq.data(), iq_n, wp->audio);
                if (wp->audio_out) std::fwrite(wp->audio.data(), 2, wp->audio.size(), wp->audio_out);
                wp->rx->push(wp->audio.data(), static_cast<uint32_t>(wp->audio.size()));
                wp->audio_pos += wp->audio.size();
                wp->busy_s += std::chrono::duration<double>(std::chrono::steady_clock::now() - t).count();
                sync.arrive_and_wait();  // block consumed
            }
        });
    }

    uint64_t in_total = 0;
    double next_stats = stats_s;
    auto wall0 = std::chrono::steady_clock::now();
    bool first = true;
    for (;;) {
        size_t want = BLOCK * 4, got = 0;
        auto* p = reinterpret_cast<unsigned char*>(raw.data());
        while (got < want) {
            size_t r = std::fread(p + got, 1, want - got, stdin);
            if (r == 0) break;
            got += r;
        }
        iq_n = got / 4;
        if (iq_n == 0) break;
        if (first) {
            first = false;
            if (!tb.from_anchor) tb.t0 = now_unix() - iq_n / rate - hold_s;
        }
        tb.poll();
        const float k = 1.0f / 32768.0f;
        for (size_t i = 0; i < iq_n; ++i) iq[i] = gale::cf(raw[2 * i] * k, raw[2 * i + 1] * k);
        sync.arrive_and_wait();  // release workers
        sync.arrive_and_wait();  // wait for them
        in_total += iq_n;

        double in_s = in_total / rate;
        if (stats_s > 0 && in_s >= next_stats) {
            next_stats += stats_s;
            double wall = std::chrono::duration<double>(std::chrono::steady_clock::now() - wall0).count();
            std::lock_guard<std::mutex> lk(out_mtx);
            std::fprintf(stderr, "ale-multi: %.0f s of input in %.0f s wall; per channel busy:", in_s, wall);
            for (auto& w : workers)
                std::fprintf(stderr, " %.3f=%.0f%%/%" PRIu64 "w", w.ch->dial_hz() / 1e3, 100.0 * w.busy_s / in_s, w.words);
            std::fprintf(stderr, "\n");
        }
        if (got < want) break;
    }
    done = true;
    sync.arrive_and_wait();
    for (auto& t : threads) t.join();
    for (auto& w : workers) {
        w.rx->finish();
        if (w.audio_out) std::fclose(w.audio_out);
    }
    if (std::ferror(stdin)) { std::fprintf(stderr, "ale-multi: read error\n"); return 1; }
    return 0;
}
