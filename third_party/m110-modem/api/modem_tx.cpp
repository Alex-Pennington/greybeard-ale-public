// Copyright (C) 2025 Phoenix Nest LLC
// Phoenix Nest Modem - MIL-STD-188-110A HF Data Modem
// Licensed under GPL-3.0-or-later - see LICENSE
/**
 * @file modem_tx.cpp
 * @brief ModemTX implementation using M110ACodec
 * 
 * MS-DMT compatible transmitter.
 */

#include "api/modem_tx.h"
#include "modem/m110a_codec.h"
#include "m110a/mode_config.h"
#include "m110a/brain_preamble.h"
#include "m110a/m75_codec.h"
#include "dsp/nco.h"
#include "dsp/fir_filter.h"
#include <algorithm>
#include <mutex>
#include <cmath>

namespace m110a {
namespace api {

// ============================================================
// Implementation Class
// ============================================================

class ModemTXImpl {
public:
    explicit ModemTXImpl(const TxConfig& config)
        : config_(config)
        , codec_(api_to_internal_mode(config.mode))
        , nco_(config.sample_rate, config.carrier_freq) {
        
        // Initialize RRC pulse shaping filter
        init_pulse_shaping();
    }
    
    const TxConfig& config() const { return config_; }
    
    Result<void> set_config(const TxConfig& config) {
        std::lock_guard<std::mutex> lock(mutex_);
        if (serial_active_) return Error(ErrorCode::INVALID_CONFIG, "serial stream is active");
        auto result = config.validate();
        if (!result.ok()) return result;
        config_ = config;
        codec_.set_mode(api_to_internal_mode(config.mode));
        nco_ = NCO(config.sample_rate, config.carrier_freq);
        init_pulse_shaping();
        return Result<void>();
    }
    
    Result<void> set_mode(Mode mode) {
        std::lock_guard<std::mutex> lock(mutex_);
        if (serial_active_) return Error(ErrorCode::INVALID_CONFIG, "serial stream is active");
        if (mode == Mode::AUTO) {
            return Error(ErrorCode::INVALID_MODE, "AUTO not valid for TX");
        }
        config_.mode = mode;
        codec_.set_mode(api_to_internal_mode(mode));
        return Result<void>();
    }
    
    Result<Samples> encode(const std::vector<uint8_t>& data) {
        std::lock_guard<std::mutex> lock(mutex_);
        if (serial_active_) return Error(ErrorCode::INVALID_CONFIG, "serial stream is active");
        auto valid = config_.validate();  // the constructor takes the config unchecked
        if (!valid.ok()) return valid.error();
        
        if (data.empty()) {
            return Error(ErrorCode::TX_DATA_EMPTY);
        }
        
        ModeId mode_id = api_to_internal_mode(config_.mode);

        // Harris modes (600H, 1200H, 2400V): whole 110C message from bits (EOM, flush,
        // D1/D2 probes)
        if (is_bits_mode(mode_id)) {
            std::vector<uint8_t> bits;
            bits.reserve(data.size() * 8);
            for (uint8_t b : data)
                for (int i = 0; i < 8; i++) bits.push_back((b >> i) & 1);  // LSB first
            auto r = encode_bits_locked(bits, nullptr);
            if (r.ok()) stats_.bytes_transmitted += data.size();
            return r;
        }

        Samples output;
        
        // Reset NCO phase for consistent output
        nco_ = NCO(config_.sample_rate, config_.carrier_freq);
        
        // Generate leading symbols for Brain Modem compatibility
        // These 288 symbols (6 miniframes) provide AGC settling and carrier lock time
        if (config_.include_leading_symbols) {
            auto leading_symbols = generate_leading_symbols();
            auto leading_audio = config_.use_pulse_shaping ?
                                 modulate_with_rrc(leading_symbols) :
                                 modulate_simple(leading_symbols);
            output.insert(output.end(), leading_audio.begin(), leading_audio.end());
        }
        
        // Preamble and data + probes go out as ONE symbol stream, modulated once.
        // modulate_with_rrc() appends the filter's 2*RRC_SPAN symbols of tail to
        // whatever it is given, so shaping the parts one by one would put 12 symbols of
        // extra samples between preamble and data, and the receiver, which takes the
        // data to start on the symbol after the preamble, would read the whole message
        // 12 symbols out of step.
        std::vector<complex_t> stream;
        if (config_.include_preamble) stream = generate_preamble(mode_id);

        // Data, then with include_eom the 110A message end: EOM 4B65A5B2, 144 flush
        // bits, zeros to the end of the interleaver block (M110ACodec). Without
        // include_eom the data ends at its interleaver block, with no EOM at all.
        std::vector<int> bits;
        bits.reserve(data.size() * 8);
        for (uint8_t b : data)
            for (int i = 0; i < 8; i++) bits.push_back((b >> i) & 1);  // LSB first
        // 75 bps: Walsh sets, no probes (src/m110a/m75_codec.h)
        auto symbols_with_probes = m75::is_m75(mode_id)
            ? m75::encode_symbols(bits, mode_id, config_.include_eom)
            : codec_.encode_bits_with_probes(std::move(bits), config_.include_eom);
        stream.insert(stream.end(), symbols_with_probes.begin(), symbols_with_probes.end());

        auto audio = config_.use_pulse_shaping ? modulate_with_rrc(stream) : modulate_simple(stream);
        output.insert(output.end(), audio.begin(), audio.end());
        
        // Apply soft ramp-up envelope if configured
        if (config_.soft_ramp_ms > 0.0f && !output.empty()) {
            apply_soft_ramp(output);
        }
        
        // Update stats
        stats_.bytes_transmitted += data.size();
        stats_.frames_transmitted++;
        
        return output;
    }
    
    Result<Samples> encode_bits(const std::vector<uint8_t>& bits, std::vector<int>* symbols) {
        std::lock_guard<std::mutex> lock(mutex_);
        if (serial_active_) return Error(ErrorCode::INVALID_CONFIG, "serial stream is active");
        auto valid = config_.validate();
        if (!valid.ok()) return valid.error();
        if (bits.empty()) return Error(ErrorCode::TX_DATA_EMPTY);
        const ModeId m = api_to_internal_mode(config_.mode);
        if (!is_bits_mode(m) && !m75::is_m75(m)) {
            return Error(ErrorCode::NOT_IMPLEMENTED, "encode_bits: 600H, 1200H, 2400V, 75S and 75L only");
        }
        return encode_bits_locked(bits, symbols);
    }

    Result<Samples> generate_preamble() {
        std::lock_guard<std::mutex> lock(mutex_);
        if (serial_active_) return Error(ErrorCode::INVALID_CONFIG, "serial stream is active");
        auto valid = config_.validate();
        if (!valid.ok()) return valid.error();
        ModeId mode_id = api_to_internal_mode(config_.mode);
        auto symbols = generate_preamble(mode_id);
        return config_.use_pulse_shaping ? 
               modulate_with_rrc(symbols) :
               modulate_simple(symbols);
    }
    
    Result<Samples> generate_tone(float duration, float freq) {
        std::lock_guard<std::mutex> lock(mutex_);
        if (serial_active_) return Error(ErrorCode::INVALID_CONFIG, "serial stream is active");
        
        if (freq == 0.0f) freq = config_.carrier_freq;
        
        size_t num_samples = static_cast<size_t>(duration * config_.sample_rate);
        Samples output(num_samples);
        
        float phase = 0.0f;
        float phase_inc = 2.0f * M_PI * freq / config_.sample_rate;
        
        for (size_t i = 0; i < num_samples; i++) {
            output[i] = std::cos(phase) * config_.amplitude;
            phase += phase_inc;
            if (phase > 2.0f * M_PI) phase -= 2.0f * M_PI;
        }
        
        return output;
    }
    
    ModemStats stats() const {
        std::lock_guard<std::mutex> lock(mutex_);
        return stats_;
    }
    
    void reset_stats() {
        std::lock_guard<std::mutex> lock(mutex_);
        stats_ = ModemStats();
    }
    
    size_t serial_block_bits() const {
        const auto mode = api_to_internal_mode(config_.mode);
        if (is_bits_mode(mode)) return 0;
        const auto& cfg = ModeDatabase::get(mode);
        const size_t coded = cfg.interleaver.rows * cfg.interleaver.cols;
        if (m75::is_m75(mode)) return coded / 2;  // Walsh expansion follows the interleaver
        return mode == ModeId::M4800S ? coded : coded / (2 * cfg.symbol_repetition);
    }

    Result<Samples> begin_serial() {
        std::lock_guard<std::mutex> lock(mutex_);
        if (serial_active_) return Error(ErrorCode::INVALID_CONFIG, "serial stream is active");
        auto valid = config_.validate();
        if (!valid.ok()) return valid.error();
        if (!serial_block_bits())
            return Error(ErrorCode::INVALID_MODE, "mode has no serial 110A stream");
        if (config_.soft_ramp_ms > 0.0f)
            return Error(ErrorCode::INVALID_CONFIG, "serial stream does not support soft ramp");
        const auto mode = api_to_internal_mode(config_.mode);
        serial_state_ = {};
        serial_tail_.assign(rrc_taps_.size() - 1, complex_t{});
        nco_ = NCO(config_.sample_rate, config_.carrier_freq);
        serial_active_ = true;

        Samples out;
        if (config_.include_leading_symbols) {
            auto lead = generate_leading_symbols();
            out = config_.use_pulse_shaping ? modulate_with_rrc(lead) : modulate_simple(lead);
        }
        if (config_.include_preamble) {
            auto preamble = generate_preamble(mode);
            append_serial_audio(preamble, out);
        }
        return out;
    }

    Result<Samples> encode_serial(const std::vector<int>& bits, bool final) {
        std::lock_guard<std::mutex> lock(mutex_);
        if (!serial_active_) return Error(ErrorCode::TX_NOT_STARTED);
        if ((!final && (bits.empty() || bits.size() % serial_block_bits())) ||
            std::any_of(bits.begin(), bits.end(), [](int bit) { return bit != 0 && bit != 1; }))
            return Error(ErrorCode::TX_ENCODE_FAILED, "invalid serial chunk");

        const auto mode = api_to_internal_mode(config_.mode);
        const auto symbols = m75::is_m75(mode)
            ? m75::encode_chunk(bits, mode, serial_state_.fec_register, final, config_.include_eom)
            : codec_.encode_serial_chunk(bits, serial_state_, final, config_.include_eom);
        Samples out;
        append_serial_audio(symbols, out);
        if (final) {
            if (config_.use_pulse_shaping)
                mix_samples(serial_tail_.data(), serial_tail_.size(), out);
            serial_active_ = false;
            ++stats_.frames_transmitted;
        }
        return out;
    }

    float calculate_duration(size_t data_bytes) const {
        ModeId mode_id = api_to_internal_mode(config_.mode);
        const auto& mode_cfg = ModeDatabase::get(mode_id);
        
        // Rough calculation
        size_t data_bits = data_bytes * 8;
        size_t coded_bits = (mode_id == ModeId::M4800S) ? data_bits : data_bits * 2;
        size_t symbols = (coded_bits * mode_cfg.symbol_repetition) / mode_cfg.bits_per_symbol;
        
        float data_duration = static_cast<float>(symbols) / 2400.0f;
        
        if (config_.include_preamble) {
            data_duration += 0.6f;  // ~3 frames
        }
        
        return data_duration;
    }
    
    size_t max_data_size() const {
        return 65536;
    }

private:
    TxConfig config_;
    M110ACodec codec_;
    NCO nco_;
    ModemStats stats_;
    mutable std::mutex mutex_;
    
    M110ACodec::SerialTxState serial_state_;
    std::vector<complex_t> serial_tail_;
    bool serial_active_ = false;

    void append_serial_audio(const std::vector<complex_t>& symbols, Samples& out) {
        if (config_.use_pulse_shaping) {
            shape_chunk(symbols.data(), symbols.size(), serial_tail_, out);
        } else {
            auto samples = modulate_simple(symbols);
            out.insert(out.end(), samples.begin(), samples.end());
        }
    }

    // RRC pulse shaping
    std::vector<float> rrc_taps_;
    int sps_;  // Samples per symbol
    static constexpr float RRC_ALPHA = 0.35f;
    static constexpr int RRC_SPAN = 6;  // symbols each side
    
    static bool is_bits_mode(ModeId m) {
        return m == ModeId::M600H || m == ModeId::M1200H || m == ModeId::M2400V;
    }

    static int psk8_position(const complex_t& s) {
        int p = static_cast<int>(std::lround(std::atan2(s.imag(), s.real()) * 4.0 / M_PI));
        return ((p % 8) + 8) % 8;
    }

    // Caller holds mutex_. Leading symbols (if configured) are modulated on their own,
    // as encode() does; preamble, data and the message end as one stream.
    Result<Samples> encode_bits_locked(const std::vector<uint8_t>& bits, std::vector<int>* symbols) {
        ModeId mode_id = api_to_internal_mode(config_.mode);
        std::vector<int> data_idx;
        auto data_syms = m75::is_m75(mode_id)
            ? m75::encode_symbols(std::vector<int>(bits.begin(), bits.end()), mode_id, true, &data_idx)
            : codec_.encode_message_bits(bits, &data_idx);
        if (data_syms.empty()) {
            return Error(ErrorCode::NOT_IMPLEMENTED, "mode has no 110C message encoder");
        }
        nco_ = NCO(config_.sample_rate, config_.carrier_freq);
        Samples output;
        if (config_.include_leading_symbols) {
            auto lead = generate_leading_symbols();
            auto a = config_.use_pulse_shaping ? modulate_with_rrc(lead) : modulate_simple(lead);
            output.insert(output.end(), a.begin(), a.end());
        }
        std::vector<complex_t> stream;
        if (config_.include_preamble) stream = generate_preamble(mode_id);
        if (symbols) {
            symbols->clear();
            for (const auto& s : stream) symbols->push_back(psk8_position(s));
            symbols->insert(symbols->end(), data_idx.begin(), data_idx.end());
        }
        stream.insert(stream.end(), data_syms.begin(), data_syms.end());
        auto a = config_.use_pulse_shaping ? modulate_with_rrc(stream) : modulate_simple(stream);
        output.insert(output.end(), a.begin(), a.end());
        if (config_.soft_ramp_ms > 0.0f && !output.empty()) apply_soft_ramp(output);
        stats_.frames_transmitted++;
        return output;
    }

    void init_pulse_shaping() {
        sps_ = static_cast<int>(config_.sample_rate / 2400.0f);
        rrc_taps_ = generate_srrc_taps(RRC_ALPHA, RRC_SPAN, static_cast<float>(sps_));
        // generate_srrc_taps() gives unit-energy taps, so one symbol's pulse spreads
        // energy 1 over sps samples and the shaped output would sit 10*log10(sps) dB
        // (13 dB at 48 kHz) below rectangular pulses. Scaled by sqrt(sps), the shaped
        // baseband has the mean power of a unit symbol, as rectangular pulses do: at
        // the same amplitude both have the same RMS (amplitude / sqrt(2)).
        const float g = std::sqrt(static_cast<float>(sps_));
        for (auto& t : rrc_taps_) t *= g;
    }
    
    static ModeId api_to_internal_mode(Mode mode) {
        switch (mode) {
            case Mode::M75_SHORT: return ModeId::M75NS;
            case Mode::M75_LONG: return ModeId::M75NL;
            case Mode::M150_SHORT: return ModeId::M150S;
            case Mode::M150_LONG: return ModeId::M150L;
            case Mode::M300_SHORT: return ModeId::M300S;
            case Mode::M300_LONG: return ModeId::M300L;
            case Mode::M600_SHORT: return ModeId::M600S;
            case Mode::M600_LONG: return ModeId::M600L;
            case Mode::M1200_SHORT: return ModeId::M1200S;
            case Mode::M1200_LONG: return ModeId::M1200L;
            case Mode::M2400_SHORT: return ModeId::M2400S;
            case Mode::M2400_LONG: return ModeId::M2400L;
            case Mode::M4800_SHORT: return ModeId::M4800S;
            case Mode::M4800_LONG: return ModeId::M4800S;
            case Mode::M600_VOICE: return ModeId::M600V;
            case Mode::M1200_VOICE: return ModeId::M1200V;
            case Mode::M2400_VOICE: return ModeId::M2400V;
            case Mode::M600_HARRIS: return ModeId::M600H;
            case Mode::M1200_HARRIS: return ModeId::M1200H;
            default: return ModeId::M2400S;
        }
    }
    
    std::vector<complex_t> generate_preamble(ModeId mode_id) {
        ::m110a::BrainPreambleEncoder encoder;
        
        // Map ModeId to mode_index for BrainPreambleEncoder
        int mode_index;
        bool is_long;
        
        switch (mode_id) {
            case ModeId::M75NS: mode_index = 0; is_long = false; break;
            case ModeId::M75NL: mode_index = 1; is_long = true; break;
            case ModeId::M150S: mode_index = 2; is_long = false; break;
            case ModeId::M150L: mode_index = 3; is_long = true; break;
            case ModeId::M300S: mode_index = 4; is_long = false; break;
            case ModeId::M300L: mode_index = 5; is_long = true; break;
            case ModeId::M600S: mode_index = 6; is_long = false; break;
            case ModeId::M600L: mode_index = 7; is_long = true; break;
            case ModeId::M1200S: mode_index = 8; is_long = false; break;
            case ModeId::M1200L: mode_index = 9; is_long = true; break;
            case ModeId::M2400S: mode_index = 10; is_long = false; break;
            case ModeId::M2400L: mode_index = 11; is_long = true; break;
            case ModeId::M4800S: mode_index = 17; is_long = false; break;
            case ModeId::M600V:  mode_index = 12; is_long = false; break;
            case ModeId::M1200V: mode_index = 14; is_long = false; break;
            case ModeId::M2400V: mode_index = 16; is_long = false; break;
            case ModeId::M600H:  mode_index = 18; is_long = false; break;
            case ModeId::M1200H: mode_index = 19; is_long = false; break;
            default: mode_index = 10; is_long = false; break;
        }
        
        return encoder.encode(mode_index, is_long);
    }
    
    /**
     * Generate leading symbols for Brain Modem compatibility
     * 
     * Brain TX has 288 more symbols than a pure M110A transmission.
     * These appear at the start and include:
     * - 2 symbols: calibration burst (full amplitude)
     * - 8 symbols: silence gap (for AGC settling)
     * - 2 symbols: ramp-up transition
     * - 276 symbols: additional preamble padding (scrambled 8-PSK)
     * 
     * This allows receivers to:
     * - Lock AGC to correct gain level
     * - Acquire carrier frequency/phase
     * - Prepare symbol timing
     * 
     * @return 288 complex symbols
     */
    std::vector<complex_t> generate_leading_symbols() {
        constexpr int BURST_SYMBOLS = 2;     // Full amplitude calibration burst
        constexpr int SILENCE_SYMBOLS = 8;   // Silence gap for AGC
        constexpr int RAMP_SYMBOLS = 2;      // Ramp-up transition
        constexpr int PADDING_SYMBOLS = 276; // Additional padding (scrambled)
        constexpr int TOTAL_SYMBOLS = BURST_SYMBOLS + SILENCE_SYMBOLS + RAMP_SYMBOLS + PADDING_SYMBOLS;
        
        // 8-PSK constellation
        static const std::array<complex_t, 8> PSK8 = {{
            complex_t( 1.000f,  0.000f),  // 0°
            complex_t( 0.707f,  0.707f),  // 45°
            complex_t( 0.000f,  1.000f),  // 90°
            complex_t(-0.707f,  0.707f),  // 135°
            complex_t(-1.000f,  0.000f),  // 180°
            complex_t(-0.707f, -0.707f),  // 225°
            complex_t( 0.000f, -1.000f),  // 270°
            complex_t( 0.707f, -0.707f)   // 315°
        }};
        
        std::vector<complex_t> symbols;
        symbols.reserve(TOTAL_SYMBOLS);
        
        complex_t burst_symbol(1.0f, 0.0f);  // Full amplitude at 0°
        complex_t zero_symbol(0.0f, 0.0f);   // Silence
        
        // Symbols 0-1: Full amplitude calibration burst
        for (int i = 0; i < BURST_SYMBOLS; i++) {
            symbols.push_back(burst_symbol);
        }
        
        // Symbols 2-9: Silence gap
        for (int i = 0; i < SILENCE_SYMBOLS; i++) {
            symbols.push_back(zero_symbol);
        }
        
        // Symbols 10-11: Ramp-up (25%, 50% amplitude)
        symbols.push_back(complex_t(0.25f, 0.0f));
        symbols.push_back(complex_t(0.50f, 0.0f));
        
        // Symbols 12-287: Scrambled padding (like preamble)
        DataScramblerFixed scrambler;
        for (int i = 0; i < PADDING_SYMBOLS; i++) {
            int sym_idx = scrambler.next();
            symbols.push_back(PSK8[sym_idx]);
        }
        
        return symbols;
    }
    
    /**
     * Apply soft ramp-up envelope to audio samples
     * 
     * Uses raised-cosine envelope for smooth power transition.
     * This prevents hard transients that can cause receiver issues.
     * 
     * @param samples Audio samples (modified in place)
     */
    void apply_soft_ramp(Samples& samples) {
        int ramp_samples = static_cast<int>(config_.sample_rate * config_.soft_ramp_ms / 1000.0f);
        
        // Limit ramp to half of total samples
        ramp_samples = std::min(ramp_samples, static_cast<int>(samples.size() / 2));
        
        if (ramp_samples <= 0) return;
        
        // Apply raised-cosine envelope: 0.5 * (1 - cos(pi * t / T))
        for (int i = 0; i < ramp_samples; i++) {
            float t = static_cast<float>(i) / ramp_samples;
            float envelope = 0.5f * (1.0f - std::cos(M_PI * t));
            samples[i] *= envelope;
        }
    }
    
    /**
     * Modulate symbols with RRC pulse shaping
     * 
     * Uses Square Root Raised Cosine (SRRC) pulse shaping for:
     * - Improved spectral efficiency
     * - ISI-free transmission when matched with RX filter
     * - MS-DMT compatibility
     */
    // Contributions from earlier symbols overlap the start of the next chunk.
    // Keep them in order so splitting a burst does not change its samples.
    void shape_chunk(const complex_t* symbols, size_t count,
                     std::vector<complex_t>& tail, Samples& output) {
        const size_t samples = count * sps_;
        std::vector<complex_t> shaped(samples + rrc_taps_.size() - 1);
        std::copy(tail.begin(), tail.end(), shaped.begin());
        for (size_t i = 0; i < count; ++i) {
            if (std::abs(symbols[i]) <= 1e-10f) continue;
            for (size_t j = 0; j < rrc_taps_.size(); ++j) {
                shaped[i * sps_ + j] += symbols[i] * rrc_taps_[j];
            }
        }
        mix_samples(shaped.data(), samples, output);
        tail.assign(shaped.begin() + samples, shaped.end());
    }

    void mix_samples(const complex_t* samples, size_t count, Samples& output) {
        for (size_t i = 0; i < count; ++i) {
            const auto carrier = nco_.next();
            const float rf = samples[i].real() * carrier.real() -
                             samples[i].imag() * carrier.imag();
            output.push_back(rf * config_.amplitude);
        }
    }

    Samples modulate_with_rrc(const std::vector<complex_t>& symbols) {
        Samples output;
        output.reserve(symbols.size() * sps_ + rrc_taps_.size() - 1);
        std::vector<complex_t> tail(rrc_taps_.size() - 1);
        constexpr size_t chunk_symbols = 2400;  // one second at the serial tone symbol rate
        for (size_t i = 0; i < symbols.size(); i += chunk_symbols) {
            shape_chunk(symbols.data() + i, std::min(chunk_symbols, symbols.size() - i),
                        tail, output);
        }
        mix_samples(tail.data(), tail.size(), output);
        return output;
    }

    /**
     * Simple modulation without pulse shaping (for testing)
     */
    Samples modulate_simple(const std::vector<complex_t>& symbols) {
        Samples output;
        output.reserve(symbols.size() * sps_);
        
        for (const auto& sym : symbols) {
            for (int i = 0; i < sps_; i++) {
                auto carrier = nco_.next();
                float sample = sym.real() * carrier.real() - 
                              sym.imag() * carrier.imag();
                output.push_back(sample * config_.amplitude);
            }
        }
        
        return output;
    }
};

// ============================================================
// ModemTX Public Interface
// ============================================================

ModemTX::ModemTX(const TxConfig& config)
    : impl_(std::make_unique<ModemTXImpl>(config)) {
}

ModemTX::~ModemTX() = default;

ModemTX::ModemTX(ModemTX&&) noexcept = default;
ModemTX& ModemTX::operator=(ModemTX&&) noexcept = default;

const TxConfig& ModemTX::config() const {
    return impl_->config();
}

Result<void> ModemTX::set_config(const TxConfig& config) {
    return impl_->set_config(config);
}

Result<void> ModemTX::set_mode(Mode mode) {
    return impl_->set_mode(mode);
}

Result<Samples> ModemTX::encode(const std::vector<uint8_t>& data) {
    return impl_->encode(data);
}

Result<Samples> ModemTX::encode(const std::string& text) {
    std::vector<uint8_t> data(text.begin(), text.end());
    return impl_->encode(data);
}

Result<Samples> ModemTX::encode_bits(const std::vector<uint8_t>& bits, std::vector<int>* symbols) {
    return impl_->encode_bits(bits, symbols);
}

size_t ModemTX::serial_block_bits() const {
    return impl_->serial_block_bits();
}

Result<Samples> ModemTX::begin_serial() {
    return impl_->begin_serial();
}

Result<Samples> ModemTX::encode_serial(const std::vector<int>& bits, bool final) {
    return impl_->encode_serial(bits, final);
}

Result<Samples> ModemTX::generate_preamble() {
    return impl_->generate_preamble();
}

Result<Samples> ModemTX::generate_tone(float duration, float freq) {
    return impl_->generate_tone(duration, freq);
}

ModemStats ModemTX::stats() const {
    return impl_->stats();
}

void ModemTX::reset_stats() {
    impl_->reset_stats();
}

float ModemTX::calculate_duration(size_t data_bytes) const {
    return impl_->calculate_duration(data_bytes);
}

size_t ModemTX::max_data_size() const {
    return impl_->max_data_size();
}

} // namespace api
} // namespace m110a
