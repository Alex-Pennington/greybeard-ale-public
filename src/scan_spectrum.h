// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include "Modem/spectrum_analyser.h"

#include <algorithm>
#include <atomic>
#include <memory>
#include <string>
#include <vector>

namespace gale::ctl {

// One producer (scan loop), one consumer (control thread). Only the consumer
// allocates storage, runs FFTs and releases references to retired plan labels.
class ScanSpectrum {
public:
    struct Block {
        uint32_t visit;
        size_t window, channel;
        long long hz;
        std::shared_ptr<const std::string> label;
        double t0;
        uint64_t first;
        size_t count;
        int16_t samples[256];
    };

    bool active() const { return active_.load(); }

    // Scan loop. A full ring loses display audio only. A jump in first
    // resets that channel's FFT history on the receiving side.
    void post(uint32_t visit, size_t window, size_t channel, long long hz,
              const std::shared_ptr<const std::string>& label, double t0,
              uint64_t first, const int16_t* audio, size_t n) {
        if (!active()) return;
        while (n) {
            const auto w = write_.load(std::memory_order_relaxed);
            if (w - read_.load(std::memory_order_acquire) == capacity) return;
            Block& b = ring_[w % capacity];
            b.visit = visit;
            b.window = window;
            b.channel = channel;
            b.hz = hz;
            b.label = label;
            b.t0 = t0;
            b.first = first;
            b.count = std::min(n, std::size(b.samples));
            std::copy_n(audio, b.count, b.samples);
            audio += b.count;
            first += b.count;
            n -= b.count;
            write_.store(w + 1, std::memory_order_release);
        }
    }

    // Control thread. Each subscriber starts at the next posted block.
    uint64_t subscribe() {
        if (!ring_) ring_.reset(new Block[capacity]);
        const auto start = write_.load();
        active_ = true;
        return start;
    }

    void disable() {
        active_ = false;
        channels_.clear();
        while (pending()) pop();
    }

    bool pending() const { return read_.load() != write_.load(); }

    template<class Emit>
    void drain(Emit emit) {
        // Bound the work between polls even during a fast replay.
        for (int i = 0; i < 256 && pending(); ++i) {
            const auto seq = read_.load();
            const Block& b = ring_[seq % capacity];
            if (visit_ != b.visit) {
                channels_.clear();
                visit_ = b.visit;
            }
            if (channels_.size() <= b.channel) channels_.resize(b.channel + 1);
            auto& ch = channels_[b.channel];
            if (!ch.fft || ch.next != b.first) {
                ch.fft = std::make_unique<ale::ALE2GModem::SpectrumAnalyser>();
                // openALE starts counting its 800-sample interval at sample
                // 2048. Pad the missing history so short visits get rows too.
                for (int j = 0; j < 2047; ++j) ch.fft->feed(0);
            }
            ch.next = b.first;
            ch.fft->set_callback([&](const float* bins, size_t count, float spacing) {
                emit(seq, b, b.t0 + ch.next / 8000.0, bins, count, spacing);
            });
            for (size_t j = 0; j < b.count; ++j) {
                ++ch.next;
                ch.fft->feed(b.samples[j]);
            }
            ch.fft->set_callback(nullptr);
            pop();
        }
    }

private:
    void pop() {
        const auto r = read_.load(std::memory_order_relaxed);
        ring_[r % capacity].label.reset();
        read_.store(r + 1, std::memory_order_release);
    }

    static constexpr size_t capacity = 4096;
    std::unique_ptr<Block[]> ring_;
    std::atomic<uint64_t> write_{0}, read_{0};
    std::atomic<bool> active_{false};
    struct Channel {
        std::unique_ptr<ale::ALE2GModem::SpectrumAnalyser> fft;
        uint64_t next = 0;
    };
    uint32_t visit_ = 0;
    std::vector<Channel> channels_;
};

}  // namespace gale::ctl
