#include "m110a/brain_decoder.h"
#include "modem/m110a_codec.h"

namespace {

bool selects_interleave(m110a::ModeId mode) {
    m110a::M110ACodec zero(mode), short_mode(mode);
    m110a::ConvEncoder encoder;
    std::vector<m110a::soft_bit_t> coded, combined;
    const int repeats = zero.config().symbol_repetition;
    uint32_t state = 0xaba10978;
    while (coded.size() < static_cast<size_t>(zero.block_size())) {
        state = state * 1664525u + 1013904223u;
        const auto [g1, g2] = encoder.encode_bit(state >> 31);
        for (int r = 0; r < repeats; ++r) {
            coded.push_back(g1 ? -100 / repeats : 100 / repeats);
            coded.push_back(g2 ? -100 / repeats : 100 / repeats);
        }
        combined.push_back(g1 ? -100 : 100);
        combined.push_back(g2 ? -100 : 100);
    }
    m110a::MultiModeInterleaver interleaver(mode);
    return zero.select_zero_interleave(coded) && zero.block_viterbi_input(coded) == combined &&
           !short_mode.select_zero_interleave(interleaver.interleave(coded));
}

bool acquires_long_data_grid() {
    constexpr long start = 400, sps = 20, shift = -10;
    constexpr int unknown = 20, known = 20, frame = unknown + known;
    m110a::BrainDecoderConfig cfg;
    cfg.sample_rate = 48000;
    cfg.unknown_data_len = unknown;
    cfg.known_data_len = known;
    cfg.preamble_symbols = 24 * 480;
    m110a::BrainDecoder dec(cfg);
    m110a::BrainDecodeResult header;
    m110a::BrainDecoder::DataGrid grid(dec, header, start);

    m110a::DataScramblerFixed pn;
    std::vector<std::complex<float>> symbols;
    const std::complex<float> data(1, 0);
    for (long i = 0; i < 48 * frame; ++i) {
        const int p = pn.next();
        symbols.push_back(i % frame < unknown ? data : std::polar(1.0f, float(p * M_PI / 4)));
    }
    constexpr long later_shift = shift - 3 * sps;
    const auto turn = std::polar(1.0f, 2.0f);
    std::vector<std::complex<float>> filtered(start + symbols.size() * sps);
    for (size_t i = 0; i < symbols.size(); ++i) {
        const bool shifted = i >= 20 * frame;
        const long offset = shifted ? later_shift : shift;
        filtered[start + static_cast<long>(i) * sps + offset] = symbols[i] * (shifted ? turn : data);
    }
    std::vector<std::complex<float>> out;
    const std::vector<std::complex<float>> prefix(filtered.begin(), filtered.begin() + start + 3 * frame * sps);
    grid.advance(prefix, false);
    grid.extract(prefix, false, out);
    if (!out.empty()) return false;
    grid.advance(filtered, true);
    grid.extract(filtered, true, out);
    if (grid.steps().size() < 2 || grid.steps().front().frame != 0 || grid.steps().front().shift != shift ||
        grid.steps().back().shift != later_shift || out.size() < symbols.size())
        return false;
    return std::equal(symbols.begin(), symbols.begin() + 10 * frame, out.begin()) &&
           std::equal(symbols.begin() + 30 * frame, symbols.end(), out.begin() + 30 * frame,
                      [](auto a, auto b) { return std::abs(a - b) < 1e-5f; });
}

}  // namespace

int main() {
    return selects_interleave(m110a::ModeId::M600S) && selects_interleave(m110a::ModeId::M1200S) && selects_interleave(m110a::ModeId::M2400S) &&
           acquires_long_data_grid() ? 0 : 1;
}
