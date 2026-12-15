// m110d_rx: decode one MIL-STD-188-110D Appendix D (3 kHz) transmission from a WAV file.
//
// Usage: m110d_rx [options] <file.wav | - | --stdin>
//   -, --stdin                     read the WAV from stdin (streamed WAV with 0/0xFFFFFFFF lengths read to EOF)
//   --stream                       decode a continuous feed on stdin: every transmission in it, each
//                                  printed as soon as it is complete (src/m110d/appd_stream.h)
//   --max-message S                --stream: longest transmission kept, seconds (default 120)
//   --resampler-report FS          print the measured response of the FS -> 48000 Hz input resampler and exit
//   --pn restart|continuous|auto   preamble PN alignment (default auto)
//   --bpsk-scr-shifts N            data scrambler iterations per BPSK symbol (default 3)
//   --code d9|alt|auto             K=7 tap reading: Figure D-9 (default), time-reversed, or best
//   --psk-scr-shifts N             data scrambler iterations per QPSK/8PSK symbol (default 3)
//   --qam-scale X                  QAM constellation scale vs the mini-probe (default 1; 0 = per-frame RMS)
//   --eq dfe|probe|off             WID 1-13 channel equaliser: block MMSE-DFE with the data-aided pass
//                                  (default), without it (probe CIRs only), or the one-tap gain
//   --selftest                     check generated tables against the standard and exit
//   -v                             diagnostics on stderr
//
// Input rates: any multiple of 2400 Hz as is; any other rate from 6840 Hz (8000 Hz, 44100 Hz, ...)
// resampled to 48000 Hz first (src/m110d/appd_input.h).
//
// Output is one key=value per line on stdout; test/110d/score.py parses it. With --stream each
// transmission is one such block, opened by message=N and closed by an empty line; acq_time_s is
// then the time in the feed, and stream_end_s where the decoded signal ended.
#include "m110d/appd_rx.h"
#include "m110d/appd_input.h"
#include "m110d/appd_stream.h"

#include <cstdio>
#include <cstdlib>
#include <string>

using namespace m110d;

static std::string escape(const std::vector<uint8_t>& b) {
    std::string s;
    char buf[8];
    for (uint8_t c : b) {
        if (c >= 32 && c < 127 && c != '\\') s += (char)c;
        else { std::snprintf(buf, sizeof buf, "\\x%02x", c); s += buf; }
    }
    return s;
}

static void print_result(const RxResult& r, const std::string& path) {
    std::printf("file=%s\n", path.c_str());
    std::printf("acquired=%d\n", r.acquired ? 1 : 0);
    std::printf("acq_metric=%.3f\n", r.acq_metric);
    std::printf("acq_time_s=%.4f\n", r.acq_time);
    if (r.acquired) {
        std::printf("preamble=%s\n", r.preamble_shape.c_str());
        std::printf("pn=%s\n", r.pn_restart == 1 ? "restart" : "continuous");
        std::printf("freq_offset_hz=%.2f\n", r.freq_offset_hz);
        std::printf("clock_ppm=%.1f\n", r.clock_ppm);
        std::printf("superframes=%d\n", r.superframes_seen);
        std::printf("counts=");
        for (size_t i = 0; i < r.counts.size(); i++) std::printf("%s%d", i ? "," : "", r.counts[i]);
        std::printf("\n");
        std::printf("dcd=%d\n", r.count_parity_ok && r.wid.checksum_ok ? 1 : 0);
        std::printf("wid_raw=0x%03x\n", r.wid.raw);
        std::printf("wid_checksum=%s\n", r.wid.checksum_ok ? "ok" : "bad");
        std::printf("wid=%d\n", r.wid.waveform);
        std::printf("interleaver=%s\n", interleaver_name(r.wid.interleaver));
        std::printf("constraint_length=%d\n", r.wid.constraint);
        std::printf("pn_chip_errors=fixed:%d/%d,count:%d/%d,wid:%d/%d\n", r.chip_err_fixed, r.chips_fixed,
                    r.chip_err_count, r.chips_count, r.chip_err_wid, r.chips_wid);
        std::printf("fixed_symbol_chip_errors=");
        for (size_t i = 0; i < r.fixed_sym_err.size(); i++) std::printf("%s%d", i ? "," : "", r.fixed_sym_err[i]);
        std::printf("\n");
    }
    std::printf("payload=%s\n", r.payload_attempted ? "decoded" : "skipped");
    if (!r.payload_skip_reason.empty()) std::printf("payload_note=%s\n", r.payload_skip_reason.c_str());
    if (r.payload_attempted) {
        std::printf("blocks=%d\n", r.blocks_decoded);
        std::printf("code=%s\n", r.code_reversed == 1 ? "alt" : "d9");
        std::printf("reencode_agree=%.4f\n", r.reencode_agree);
        std::printf("probe_quality=%.3f\n", r.probe_quality);
        std::printf("eq=%s\n", r.eq_used ? "dfe" : "one-tap");
        if (r.eq_used) {
            std::printf("eq_taps=");
            for (size_t i = 0; i < r.eq_taps.size(); i++) std::printf("%s%d", i ? "," : "", r.eq_taps[i]);
            std::printf("\n");
            std::printf("eq_snr_db=%.1f\n", r.eq_snr_db);
        }
        if (r.bits_per_sym > 1) {  // WID 6-13 demapper (appd_qam.h)
            std::printf("bits_per_symbol=%d\n", r.bits_per_sym);
            std::printf("evm_db=%.1f\n", r.qam.evm_db());
            std::printf("qam_scale=%.4f\n", r.qam.mean_scale());
            int unused = 0;
            double worst = 0;
            for (size_t i = 0; i < r.qam.hits.size(); i++) {
                unused += r.qam.hits[i] == 0;
                worst = std::max(worst, r.qam.max_err[i]);
            }
            std::printf("points_unused=%d/%zu\n", unused, r.qam.hits.size());
            std::printf("point_max_err=%.4f\n", worst);
        }
        std::printf("boundary_probe_after_frames=");
        for (size_t i = 0; i < r.boundary_frames.size(); i++) std::printf("%s%d", i ? "," : "", r.boundary_frames[i]);
        std::printf("\n");
        std::printf("eom=%d\n", r.eom ? 1 : 0);
        std::printf("bytes=%zu\n", r.bytes.size());
        std::printf("text=%s\n", escape(r.bytes).c_str());
        if (r.walsh_alt_blocks >= 0) std::printf("walsh_alt_last=%d/%d\n", r.walsh_alt_blocks, r.blocks_decoded);
    }
}

static int run_stream(const RxOptions& opt, double max_message_s);

int main(int argc, char** argv) {
    RxOptions opt;
    std::string path;
    bool stream = false;
    double max_message_s = 120;
    for (int i = 1; i < argc; i++) {
        std::string a = argv[i];
        auto next = [&]() -> std::string {
            if (i + 1 >= argc) { std::fprintf(stderr, "missing value for %s\n", a.c_str()); std::exit(2); }
            return argv[++i];
        };
        if (a == "--pn") {
            std::string v = next();
            opt.pn_mode = v == "restart" ? 1 : v == "continuous" ? 0 : -1;
        } else if (a == "--bpsk-scr-shifts") {
            opt.bpsk_scr_shifts = std::atoi(next().c_str());
        } else if (a == "--code") {
            std::string v = next();
            opt.code_reversed = v == "d9" ? 0 : v == "alt" ? 1 : -1;
        } else if (a == "--psk-scr-shifts") {
            opt.psk_scr_shifts = std::atoi(next().c_str());
        } else if (a == "--qam-scale") {
            opt.qam_scale = std::atof(next().c_str());
        } else if (a == "--eq") {
            std::string v = next();
            opt.eq = v == "off" ? 0 : 1;
            opt.eq_passes = v == "probe" ? 1 : 2;
        } else if (a == "--selftest") {
            int bad = tables_selftest() + walsh_selftest() + tables_selftest_qam();
            std::printf("selftest_mismatches=%d\n", bad);
            return bad ? 1 : 0;
        } else if (a == "-v") {
            opt.verbose = true;
        } else if (a == "--phase-retry") {
            opt.phase_retry = true;
        } else if (a == "--stream") {
            stream = true;
        } else if (a == "--max-message") {
            max_message_s = std::atof(next().c_str());
        } else if (a == "-" || a == "--stdin") {
            path = "-";
        } else if (a == "--resampler-report") {
            resampler_report(std::atoi(next().c_str()));
            return 0;
        } else if (!a.empty() && a[0] == '-') {
            std::fprintf(stderr, "unknown option %s\n", a.c_str());
            return 2;
        } else {
            path = a;
        }
    }
    if (stream) return run_stream(opt, max_message_s);
    if (path.empty()) {
        std::fprintf(stderr, "usage: m110d_rx [--pn restart|continuous|auto] [--bpsk-scr-shifts N] "
                             "[--code d9|alt|auto] [--phase-retry] [-v] <file.wav | ->\n"
                             "       m110d_rx [options] --stream [--max-message S] < feed.wav\n");
        return 2;
    }
    std::vector<double> audio;
    int fs = 0;
    std::string err;
    if (!read_wav_any(path, audio, fs, err) || !to_internal_rate(audio, fs, err, opt.verbose)) {
        std::fprintf(stderr, "%s: %s\n", path.c_str(), err.c_str());
        return 2;
    }
    AppDRx rx(opt);
    RxResult r = rx.run(audio, fs);

    print_result(r, path);
    return 0;
}

static int run_stream(const RxOptions& opt, double max_message_s) {
    WavStream ws;
    std::string err;
    if (!ws.open(stdin, err)) { std::fprintf(stderr, "stdin: %s\n", err.c_str()); return 2; }
    int fs = ws.fs;
    bool resample = !(fs > 0 && fs % 2400 == 0);
    StreamResampler srs;
    if (resample) {
        if (fs < kMinInputRate) { std::fprintf(stderr, "stdin: sample rate %d Hz too low for the 110D band\n", fs); return 2; }
        if (!srs.rs.design(fs, kInternalRate, err)) { std::fprintf(stderr, "stdin: %s\n", err.c_str()); return 2; }
        if (opt.verbose)
            std::fprintf(stderr, "input: %d Hz resampled to %d Hz (L=%d M=%d, %zu taps)\n", fs, kInternalRate, srs.rs.L,
                         srs.rs.M, srs.rs.h.size());
    }
    const int fs_int = resample ? kInternalRate : fs;
    int n = 0;
    StreamRx sr(opt, fs_int, max_message_s, [&](const RxResult& r0, long long seg0, int f, const std::string& note) {
        RxResult r = r0;
        r.acq_time += (double)seg0 / f;
        std::printf("message=%d\n", ++n);
        print_result(r, "-");
        if (r.input_power > 0) std::printf("input_level_dbfs=%.2f\n", 10 * std::log10(r.input_power));
        if (!r.end_reason.empty()) std::printf("end_reason=%s\n", r.end_reason.c_str());
        if (r.acquired && r.wid.checksum_ok) {
            if (const auto* ip = interleaver_params(r.wid.waveform, r.wid.interleaver)) {
                std::printf("rate=%d\nbf=%d\n", wid_data_rate(r.wid.waveform), ip->input_bits);
                std::printf("stream_start_s=%.6f\n", double(seg0 + r.preamble_start_sample) / f);
            }
        }
        std::printf("stream_end_s=%.4f\n", ((double)seg0 + std::max(0.0, r.end_sample)) / f);
        if (!note.empty()) std::printf("stream_note=%s\n", note.c_str());
        std::printf("\n");
        std::fflush(stdout);
    });
    std::vector<double> in, out;
    const size_t piece = (size_t)std::max(1, fs / 10);  // 0.1 s
    while (ws.read(in, piece) > 0) {
        if (resample) { out.clear(); srs.push(in.data(), in.size(), out); sr.push(out); }
        else sr.push(in);
    }
    if (resample) { out.clear(); srs.finish(out); sr.push(out); }
    sr.finish();
    if (std::ferror(stdin)) { std::fprintf(stderr, "stdin: read error\n"); return 2; }
    return 0;
}
