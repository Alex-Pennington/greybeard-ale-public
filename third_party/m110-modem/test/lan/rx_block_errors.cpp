// Exercise the LAN receive worker and its log without opening sockets or audio devices.
#define main m110_lan_main
#include "../../m110_lan/main.cpp"
#undef main

#include "modem/m110a_codec.h"
#include "dsp/fir_filter.h"

int main(int argc, char** argv) {
    using namespace m110a;
    constexpr int sps = 20;
    constexpr size_t block_symbols = 1440;
    TxConfig tx_cfg;
    tx_cfg.sample_rate = 48000;
    tx_cfg.mode = Mode::M2400_SHORT;
    tx_cfg.include_leading_symbols = false;
    ModemTX tx(tx_cfg);

    // Three payload blocks and one flush-only block. Block 1 is clean.
    const std::vector<uint8_t> payload(530, 0x5a);
    const auto clean = tx.encode(payload);
    const auto preamble = tx.generate_preamble();
    if (!clean.ok() || !preamble.ok()) return 1;
    auto audio = clean.value();

    std::vector<int> bits;
    for (uint8_t byte : payload)
        for (int bit = 0; bit < 8; ++bit) bits.push_back((byte >> bit) & 1);
    M110ACodec codec(ModeId::M2400S);
    const auto symbols = codec.encode_bits_with_probes(bits, true);
    const auto taps = generate_srrc_taps(0.35f, 6, sps);
    const size_t data_start = preamble.value().size() - taps.size() + 1;
    const double radians_per_sample = 2.0 * M_PI * tx_cfg.carrier_freq / tx_cfg.sample_rate;

    // Replace one Gray-mapped bit on each selected data symbol by adding the
    // difference between the two shaped pulses to the clean waveform.
    DataScramblerFixed scrambler;
    size_t next_flip = 0;
    const std::array<size_t, 5> flips = {7, 2 * block_symbols + 8,
                                       2 * block_symbols + 104, 2 * block_symbols + 200,
                                       3 * block_symbols + 7};
    for (size_t i = 0; i <= flips.back(); ++i) {
        const int scr = scrambler.next();
        if (i != flips[next_flip]) continue;
        ++next_flip;
        const int phase_index = static_cast<int>(std::lround(std::arg(symbols.at(i)) * 4.0 / M_PI));
        const int gray = (phase_index - scr + 16) & 7;
        const int replacement = (MGD3[INV_MGD3[gray] ^ 1] + scr) & 7;
        const auto delta = PSK8_POINTS[replacement] - symbols[i];
        for (size_t tap = 0; tap < taps.size(); ++tap) {
            const size_t sample = data_start + i * sps + tap;
            const double phase = radians_per_sample * sample;
            audio.at(sample) += tx_cfg.amplitude * std::sqrt(float(sps)) * taps[tap] *
                                (delta.real() * std::cos(phase) - delta.imag() * std::sin(phase));
        }
    }

    DecodeJob job;
    job.id = 1;
    job.mode = tx_cfg.mode;
    job.t1 = double(audio.size()) / tx_cfg.sample_rate;
    job.chunks.emplace_back(12000, 0.0f);
    constexpr size_t chunk_samples = 4800;
    for (size_t i = 0; i < audio.size(); i += chunk_samples)
        job.chunks.emplace_back(audio.begin() + i, audio.begin() + std::min(i + chunk_samples, audio.size()));
    job.chunks.emplace_back(12000, 0.0f);
    job.ended = true;
    if (argc > 1 && std::string(argv[1]) == "whole") rx_decode_whole(job);
    else rx_decode_stream(job);
}
