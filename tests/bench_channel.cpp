// SPDX-License-Identifier: GPL-3.0-or-later
// Times one Channel (mix + CIC + FIRs + AGC) at a given input rate.
//   bench_channel [rate] [seconds]
#include "channelizer.h"

#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <random>

int main(int argc, char** argv) {
    double rate = argc > 1 ? std::atof(argv[1]) : 8e6;
    double secs = argc > 2 ? std::atof(argv[2]) : 5;
    gale::Channel ch(rate, 4.9e6, 5.357e6);
    size_t block = static_cast<size_t>(rate / 50);
    std::vector<gale::cf> iq(block);
    std::mt19937 g(1);
    std::normal_distribution<float> n(0, 0.01f);
    for (auto& x : iq) x = gale::cf(n(g), n(g));
    std::vector<int16_t> out;
    auto t = std::chrono::steady_clock::now();
    size_t blocks = static_cast<size_t>(secs * 50);
    for (size_t b = 0; b < blocks; ++b) {
        out.clear();
        ch.process(iq.data(), iq.size(), out);
    }
    double dt = std::chrono::duration<double>(std::chrono::steady_clock::now() - t).count();
    std::printf("%.0f S/s: %.1f%% of one core per channel (%s)\n", rate, 100 * dt / secs, ch.describe().c_str());
}
