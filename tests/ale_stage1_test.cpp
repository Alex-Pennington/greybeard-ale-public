// SPDX-License-Identifier: GPL-3.0-or-later
#include "Codec/ale_encoder.h"
#include "Modem/ale2g_modem.h"

#include <cmath>
#include <cstdio>
#include <cstring>
#include <new>
#include <random>
#include <vector>

static int test_distinct_tones() {
    using ale::ALE2GModem::Demodulator;
    // Zero timestamps look recent throughout the first 100 ms.
    alignas(Demodulator) unsigned char storage[sizeof(Demodulator)]{};
    auto* demod = new (storage) Demodulator;
    int fires = 0;
    demod->set_ale_energy_callback([&] { ++fires; });
    for (int hz : {750, 1000, 1250}) {
        int16_t samples[128];
        for (int i = 0; i < 128; ++i)
            samples[i] = static_cast<int16_t>(8000 * std::sin(2 * 3.141592653589793 * hz * i / 8000));
        demod->push_samples(samples, 128);
        if (fires != (hz == 1250 ? 1 : 0)) {
            std::fprintf(stderr, "stage 1 fired %d times through %d Hz\n", fires, hz);
            demod->~Demodulator();
            return 1;
        }
    }
    demod->~Demodulator();
    return 0;
}

// Adapted from dl3hc/openALE 45a5c61. Jump the clock without feeding six days of PCM.
struct ale::ALE2GModem::DemodulatorTestAccess {
    static void start_at(Demodulator& demod, uint64_t pos) {
        demod.write_pos_ = pos;
        demod.mark_channel_hop();
    }
};

namespace {
using namespace ale;
using namespace ale::ALE2GModem;
constexpr uint64_t boundary = uint64_t{1} << 32;
constexpr uint32_t word_samples = SYMBOLS_PER_WORD * SAMPLES_PER_SYMBOL;

// Every ALE tone spans an integer number of cycles per symbol.
void append_symbol(std::vector<int16_t>& pcm, uint32_t hz) {
    for (uint32_t i = 0; i < SAMPLES_PER_SYMBOL; ++i)
        pcm.push_back(static_cast<int16_t>(8000 * std::cos(2 * 3.141592653589793 * hz * i / SAMPLE_RATE_HZ)));
}

void feed(Demodulator& demod, const std::vector<int16_t>& pcm) {
    demod.push_samples(pcm.data(), static_cast<uint32_t>(pcm.size()));
}

std::vector<int16_t> signal(std::mt19937& rng, bool carrier, double sigma) {
    std::vector<int16_t> pcm;
    for (unsigned i = 0; i < 25; ++i)
        append_symbol(pcm, TONE_FREQS_HZ[carrier ? 3 : i % NUM_TONES]);
    std::normal_distribution<double> noise(0, sigma);
    for (auto& sample : pcm)
        sample += static_cast<int16_t>(noise(rng));
    return pcm;
}

bool fresh_construction() {
    // Stage1-6: reuse storage with recent triples, without resetting the new instance.
    std::mt19937 rng(1111);
    alignas(Demodulator) unsigned char storage[sizeof(Demodulator)];
    auto* first = new (storage) Demodulator;
    first->mark_channel_hop();
    feed(*first, signal(rng, false, 1000));
    first->~Demodulator();

    bool fired = false;
    auto* second = new (storage) Demodulator;
    second->set_ale_energy_callback([&] { fired = true; });
    feed(*second, signal(rng, true, 800));
    second->~Demodulator();
    std::printf("Stage1-6 reused storage carrier fired=%d\n", fired);
    return !fired;
}

bool detector_across_boundary() {
    std::mt19937 rng(4242);
    bool carrier = false, fsk = false;
    Demodulator a, b;
    a.set_ale_energy_callback([&] { carrier = true; });
    DemodulatorTestAccess::start_at(a, boundary - 4000);
    std::normal_distribution<double> gaussian(0, 2500);
    std::vector<int16_t> noise(6000);
    for (auto& sample : noise)
        sample = static_cast<int16_t>(gaussian(rng));
    feed(a, noise);
    feed(a, signal(rng, true, 800));

    b.set_ale_energy_callback([&] { fsk = true; });
    DemodulatorTestAccess::start_at(b, boundary - 800);
    feed(b, signal(rng, false, 1800));
    std::printf("Stage1-7 carrier fired=%d 8-FSK fired=%d\n", carrier, fsk);
    return !carrier && fsk;
}

bool words_across_boundary() {
    constexpr uint32_t silence = 16;
    const ALEWord expected = WordParser::make_word(PreambleType::TO, "SAM");
    const auto frame = ALEEncoder::encode(expected);
    std::vector<int16_t> pcm(silence, 0);
    for (int i = 0; i < 4; ++i)
        for (auto symbol : frame)
            append_symbol(pcm, SYMBOL_TO_FREQ[symbol]);

    auto decode = [&](uint64_t start) {
        Demodulator demod;
        if (start)
            DemodulatorTestAccess::start_at(demod, start);
        int count = 0;
        bool unexpected = false;
        demod.set_word_callback([&](const ALEWord& word) {
            if (word.valid && word.type == expected.type && !std::strcmp(word.address, expected.address))
                ++count;
            else
                unexpected = true;
        });
        for (size_t i = 0; i < pcm.size(); i += 16)
            demod.push_samples(pcm.data() + i, 16);
        return unexpected ? -1 : count;
    };
    const int baseline = decode(0);
    // The second word crosses 2^32 after its first 1500 samples.
    const int across = decode(boundary - (silence + word_samples + 1500));
    std::printf("AC-SYNC-002-002 baseline=%d across=%d\n", baseline, across);
    return baseline >= 3 && baseline == across;
}
} // namespace

int main() {
    int failures = test_distinct_tones();
    failures += !fresh_construction();
    failures += !detector_across_boundary();
    failures += !words_across_boundary();
    return failures != 0;
}
