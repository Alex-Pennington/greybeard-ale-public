// SPDX-License-Identifier: GPL-3.0-or-later
//
// Tunable wideband I/Q sources for ale-scan.
//
//   IqSource        — interface: open at a rate, tune, read blocks of CS16.
//   ReplaySource    — test source: one CS16 file per tuner frequency, all on one
//                     timeline, so tuning away and back resumes where real time is.
//
// The RSP2 source (sdrplay_source.cpp) is built only when the SDRplay API is found.

#pragma once

#include <chrono>
#include <cstdint>
#include <cstdio>
#include <thread>
#include <map>
#include <memory>
#include <string>
#include <vector>

#include "sdr_model.h"

namespace gale {

struct IqBlock {
    std::vector<int16_t> iq;  // interleaved I, Q
    double unix_first = 0;    // UTC of the first sample
    bool gap_before = false;  // stream not contiguous before this block (loss too big to fill)
    bool count_reset = false; // and the sample count restarted with it: num no longer runs on
    size_t filled = 0;        // samples in this block that are zero fill for lost ones
    uint64_t num = 0;         // stream sample number of the first sample (sources that count)
};

class IqSource {
public:
    virtual ~IqSource() = default;
    virtual bool open(double rate_hz, double bw_khz, std::string& err) = 0;
    // Retune. Blocks read after this return carry the new frequency only.
    // lna_extra: attenuation steps added to the source's own gain table (0..).
    virtual bool tune(double center_hz, std::string& err, int lna_extra = 0) = 0;
    // ADC overload events reported so far (a running count).
    virtual unsigned overloads() const { return 0; }
    // Next block of about n samples; false at end of input.
    virtual bool read(IqBlock& b, size_t n) = 0;
    // UTC of stream sample num on the source's current best timeline (it can improve
    // after the sample was read). False when the source has no such timeline.
    virtual bool time_of(uint64_t num, double& t) { (void)num; (void)t; return false; }
    virtual void close() {}
    virtual std::string name() const = 0;
    // Samples arrive on the wall clock, as from a radio. False for a file read as fast as
    // the reader goes: nothing then is held up by a visit that runs long.
    virtual bool live() const { return true; }
};

class ReplaySource : public IqSource {
public:
    // files: center_hz -> CS16 path. t0: UTC of sample 0 on the shared timeline.
    // realtime: pace reads to the wall clock, as a radio would deliver them.
    ReplaySource(std::map<long long, std::string> files, double t0, bool realtime = false)
        : files_(std::move(files)), t0_(t0), realtime_(realtime) {}
    ~ReplaySource() override { close(); }

    bool open(double rate_hz, double, std::string&) override {
        rate_ = rate_hz;
        return true;
    }
    bool tune(double center_hz, std::string& err, int = 0) override {
        auto it = files_.find(static_cast<long long>(center_hz + 0.5));
        if (it == files_.end()) {
            err = "no replay file for " + std::to_string(static_cast<long long>(center_hz)) + " Hz";
            return false;
        }
        if (f_) std::fclose(f_);
        f_ = std::fopen(it->second.c_str(), "rb");
        if (!f_) { err = it->second + ": cannot open"; return false; }
        if (std::fseek(f_, static_cast<long>(pos_ * 4), SEEK_SET) != 0) { err = "seek failed"; return false; }
        return true;
    }
    bool read(IqBlock& b, size_t n) override {
        if (!f_) return false;
        b.iq.resize(n * 2);
        size_t got = std::fread(b.iq.data(), 4, n, f_);
        if (got == 0) return false;
        b.iq.resize(got * 2);
        b.unix_first = t0_ + static_cast<double>(pos_) / rate_;
        b.num = pos_;
        b.gap_before = false;
        b.count_reset = false;
        b.filled = 0;
        pos_ += got;
        if (realtime_) {
            auto now = std::chrono::steady_clock::now();
            if (pos_ == got) start_ = now;
            auto due = start_ + std::chrono::duration<double>(static_cast<double>(pos_) / rate_);
            if (due > now) std::this_thread::sleep_until(due);
        }
        return true;
    }
    bool time_of(uint64_t num, double& t) override {
        t = t0_ + static_cast<double>(num) / rate_;
        return true;
    }
    void close() override {
        if (f_) std::fclose(f_);
        f_ = nullptr;
    }
    std::string name() const override { return "replay"; }
    bool live() const override { return realtime_; }

private:
    std::map<long long, std::string> files_;
    double t0_;
    double rate_ = 0;
    uint64_t pos_ = 0;  // shared timeline, samples
    FILE* f_ = nullptr;
    bool realtime_ = false;
    std::chrono::steady_clock::time_point start_;
};

#ifdef GALE_HAVE_SDRPLAY
// An SDRplay receiver through the SDRplay API 3.x: an RSP2, or an RSPdx or RSPdxR2 (src/sdr_model.h).
// Fixed gain, AGC off, zero IF. -1 and 0 below take the model's own default (sdr::lna_defaults,
// sdr::default_antenna): on an RSP2 the values it always had.
struct Rsp2Options {
    std::string serial;          // empty: the first RSP2, RSPdx or RSPdxR2 found
    int lna_state = -1;          // below high_band_hz (RSP2: 2, the phoenix-wwv table, Hi-Z dipole)
    int lna_high = -1;           // at and above high_band_hz (RSP2: 1)
    double high_band_hz = 18e6;
    int lna_low = -1;            // below low_band_hz (RSP2: 4; a 7 MHz window there peaked at -1.7 dBFS with LNA 2)
    double low_band_hz = 9e6;
    int if_gr_db = 59;           // IF gain reduction, dB (phoenix-wwv table: 59 on every band)
    char antenna = 0;            // RSP2: 'H' Hi-Z (the default), 'A' or 'B'; RSPdx: 'A' (the default), 'B' or 'C'
};
std::unique_ptr<IqSource> make_rsp2_source(const Rsp2Options& o);
// The model of the receiver make_rsp2_source would open (serial as in Rsp2Options), without
// selecting it: Model::None with err set when there is none or the API cannot be opened.
sdr::Model sdrplay_probe(const std::string& serial, std::string& err);
#endif

}  // namespace gale
