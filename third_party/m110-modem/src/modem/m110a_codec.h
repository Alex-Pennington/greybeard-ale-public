#ifndef M110A_CODEC_H
#define M110A_CODEC_H

/**
 * MIL-STD-188-110A Unified Codec
 * 
 * Complete encode/decode chain for all modes (75-4800 bps).
 * 
 * TX Pipeline:
 *   Bytes → LSB-first bits → FEC encode → Interleave → Gray → Scramble → PSK symbols
 * 
 * RX Pipeline:
 *   PSK symbols → Descramble → Inverse Gray → Deinterleave → Viterbi → LSB-first bytes
 * 
 * Key implementation details (from reference modem debugging):
 * 1. Message data is transmitted LSB-first (not MSB-first!)
 * 2. Scrambler wraps at 160 symbols (pre-computed, cyclic)
 * 3. Scrambler uses modulo-8 ADDITION (not XOR)
 * 4. Gray code uses modified tables (MGD2/MGD3)
 * 5. Soft bits: 0 → +127, 1 → -127 for Viterbi
 */

#include "m110a/mode_config.h"
#include "modem/scrambler_fixed.h"
#include "modem/gray_code.h"
#include "modem/multimode_interleaver.h"
#include "modem/viterbi.h"
#include "modem/soft_demapper.h"
#include <vector>
#include <complex>
#include <cmath>
#include <array>

namespace m110a {

// 8-PSK constellation points (unit circle)
static const std::array<std::complex<float>, 8> PSK8_POINTS = {{
    { 1.000f,  0.000f},  // 0:   0°
    { 0.707f,  0.707f},  // 1:  45°
    { 0.000f,  1.000f},  // 2:  90°
    {-0.707f,  0.707f},  // 3: 135°
    {-1.000f,  0.000f},  // 4: 180°
    {-0.707f, -0.707f},  // 5: 225°
    { 0.000f, -1.000f},  // 6: 270°
    { 0.707f, -0.707f}   // 7: 315°
}};

/**
 * Decode options for M110ACodec
 */
struct DecodeOptions {
    /// Use SNR-weighted soft demapper (computes proper LLRs)
    /// If false, uses legacy position-based demapper
    bool use_snr_weighted_demapper = false;
    
    /// Estimated channel SNR in dB (for SNR-weighted demapper)
    float snr_db = 20.0f;
    
    /// Default options (legacy behavior)
    static DecodeOptions legacy() {
        DecodeOptions opts;
        opts.use_snr_weighted_demapper = false;
        return opts;
    }
    
    /// SNR-weighted demapper options
    static DecodeOptions snr_weighted(float snr_db) {
        DecodeOptions opts;
        opts.use_snr_weighted_demapper = true;
        opts.snr_db = snr_db;
        return opts;
    }
};

/**
 * Unified Codec for MIL-STD-188-110A
 */
class M110ACodec {
public:
    using complex_t = std::complex<float>;
    
    /**
     * Construct codec for specific mode
     */
    explicit M110ACodec(ModeId mode) 
        : mode_(mode)
        , config_(ModeDatabase::get(mode))
        , interleaver_(config_.interleaver) {
    }
    
    /**
     * Change mode
     */
    void set_mode(ModeId mode) {
        mode_ = mode;
        config_ = ModeDatabase::get(mode);
        interleaver_ = MultiModeInterleaver(config_.interleaver);
    }
    
    ModeId mode() const { return mode_; }
    const ModeConfig& config() const { return config_; }
    
    // ========================================================================
    // TX Pipeline
    // ========================================================================
    
    /**
     * Encode data bytes to PSK symbols
     * 
     * @param data Input bytes
     * @return Complex PSK symbols (data only, no probes/preamble)
     */
    std::vector<complex_t> encode(const std::vector<uint8_t>& data) {
        // Step 1: Convert bytes to bits (LSB first!)
        std::vector<int> bits = bytes_to_bits_lsb(data);
        
        // Step 2: FEC encode (rate 1/2, K=7) - except 4800 bps uncoded
        std::vector<int> coded;
        if (config_.bps == 4800) {
            coded = bits;  // No FEC for 4800 bps
        } else {
            coded = fec_encode(bits);
        }
        
        // Step 3: Apply bit repetition for low-rate modes
        // For rep > 1, each FEC bit pair (G1, G2) is repeated `rep` times
        int block_size = interleaver_.block_size();
        int rep = config_.symbol_repetition;
        std::vector<int> repeated_coded;
        
        if (rep > 1 && config_.modulation == Modulation::BPSK) {
            // Repeat each pair of FEC bits
            repeated_coded.reserve(coded.size() * rep);
            for (size_t i = 0; i + 1 < coded.size(); i += 2) {
                for (int r = 0; r < rep; r++) {
                    repeated_coded.push_back(coded[i]);      // G1
                    repeated_coded.push_back(coded[i + 1]);  // G2
                }
            }
            // Handle odd bit if present
            if (coded.size() % 2 == 1) {
                for (int r = 0; r < rep; r++) {
                    repeated_coded.push_back(coded.back());
                }
            }
        } else {
            repeated_coded = std::move(coded);
        }
        
        // Step 3.5: Pad to interleaver block size
        while (repeated_coded.size() % block_size != 0) {
            repeated_coded.push_back(0);
        }
        
        // Step 4: Interleave
        std::vector<soft_bit_t> soft_coded(repeated_coded.begin(), repeated_coded.end());
        std::vector<soft_bit_t> interleaved;
        
        for (size_t i = 0; i < soft_coded.size(); i += block_size) {
            std::vector<soft_bit_t> block(soft_coded.begin() + i, 
                                          soft_coded.begin() + i + block_size);
            auto il = interleaver_.interleave(block);
            interleaved.insert(interleaved.end(), il.begin(), il.end());
        }
        
        // Step 5: Map to symbols based on modulation
        std::vector<complex_t> symbols;
        DataScramblerFixed scrambler;
        
        switch (config_.modulation) {
            case Modulation::BPSK:
                symbols = encode_bpsk(interleaved, scrambler);
                break;
            case Modulation::QPSK:
                symbols = encode_qpsk(interleaved, scrambler);
                break;
            case Modulation::PSK8:
                symbols = encode_8psk(interleaved, scrambler);
                break;
        }
        
        return symbols;
    }
    
    /**
     * Insert probe symbols into data symbol stream
     * 
     * @param data_symbols Data symbols from encode()
     * @return Symbols with probes inserted
     */
    std::vector<complex_t> insert_probes(const std::vector<complex_t>& data_symbols) {
        int unknown_len = config_.unknown_data_len;
        int known_len = config_.known_data_len;
        
        // 75 bps modes have no probes
        if (unknown_len == 0 || known_len == 0) {
            return data_symbols;
        }
        
        std::vector<complex_t> output;
        DataScramblerFixed scrambler;
        
        size_t data_idx = 0;
        while (data_idx < data_symbols.size()) {
            // Copy data symbols and advance scrambler to stay in sync
            for (int i = 0; i < unknown_len && data_idx < data_symbols.size(); i++) {
                output.push_back(data_symbols[data_idx++]);
                scrambler.next();  // Advance scrambler for each data symbol
            }
            
            // Insert probe symbols (scrambler only, data=0)
            for (int i = 0; i < known_len; i++) {
                int sym_idx = scrambler.next();
                output.push_back(PSK8_POINTS[sym_idx]);
            }
        }
        
        return output;
    }
    
    /**
     * Encode data with probes integrated (for audio transmission)
     * 
     * This produces output compatible with decode_with_probes() where
     * the scrambler runs continuously across both data and probe symbols.
     * 
     * @param data Input bytes
     * @return Complex PSK symbols with probes interleaved
     */
    std::vector<complex_t> encode_with_probes(const std::vector<uint8_t>& data) {
        // 75 bps modes have no probes - use regular encode
        if (config_.unknown_data_len == 0 || config_.known_data_len == 0) {
            return encode(data);
        }
        return encode_bits_with_probes(bytes_to_bits_lsb(data), false);
    }

    /**
     * Encode information bits with probes integrated, optionally ending the message.
     *
     * With message_end, the FEC encoder (or, at 4800 bps, the uncoded stream) takes
     * after the bits the EOM 4B65A5B2, most significant digit first (§5.3.2.3.1), then
     * 144 zero bits (§5.3.2.3.2), and no further tail: the 144 zeros flush the K=7
     * encoder. The zero padding to the end of the interleaver block that follows is the
     * rest of the §5.3.2.3.2 flush. Without message_end the stream ends as before: the
     * bits, a 6-bit encoder tail, zero padding to the block end.
     *
     * @param bits         information bits, each 0 or 1, in transmit order
     * @param message_end  append EOM and flush
     * @return data and probe symbols, from the first data symbol after the preamble
     */
    struct SerialTxState {
        int fec_register = 0;
        DataScramblerFixed scrambler;
        size_t frame = 0;
    };

    std::vector<complex_t> encode_bits_with_probes(std::vector<int> bits, bool message_end) {
        SerialTxState state;
        return encode_serial_chunk(std::move(bits), state, true, message_end);
    }

    // Nonfinal chunks must contain a whole number of interleaver blocks in
    // coded bits. A final chunk adds the message end and pads the last block.
    std::vector<complex_t> encode_serial_chunk(std::vector<int> bits, SerialTxState& state,
                                               bool final, bool message_end) {
        int unknown_len = config_.unknown_data_len;
        int known_len = config_.known_data_len;
        if (unknown_len == 0 || known_len == 0) return {};

        // Step 1: EOM and flush (§5.3.2.3.1, §5.3.2.3.2)
        if (final && message_end) {
            static const uint32_t EOM = 0x4B65A5B2u;
            for (int i = 31; i >= 0; i--) bits.push_back((EOM >> i) & 1);
            bits.insert(bits.end(), 144, 0);
        }

        // Step 2: FEC encode (rate 1/2, K=7) - except 4800 bps uncoded
        std::vector<int> coded;
        if (config_.bps == 4800) {
            coded = bits;
        } else {
            if (final && !message_end) bits.insert(bits.end(), 6, 0);
            coded.reserve(bits.size() * 2);
            for (int bit : bits) append_fec_bit(bit, state.fec_register, coded);
        }
        
        // Step 3: Apply bit repetition for low-rate modes
        int block_size = interleaver_.block_size();
        int rep = config_.symbol_repetition;
        std::vector<int> repeated_coded;
        
        if (rep > 1 && config_.modulation == Modulation::BPSK) {
            repeated_coded.reserve(coded.size() * rep);
            for (size_t i = 0; i + 1 < coded.size(); i += 2) {
                for (int r = 0; r < rep; r++) {
                    repeated_coded.push_back(coded[i]);
                    repeated_coded.push_back(coded[i + 1]);
                }
            }
            if (coded.size() % 2 == 1) {
                for (int r = 0; r < rep; r++) {
                    repeated_coded.push_back(coded.back());
                }
            }
        } else {
            repeated_coded = std::move(coded);
        }
        
        // Step 4: Pad to interleaver block size. With the interleaver bypassed (4800
        // bps), a message end stops after the coder flush (§5.3.2.3.2): pad only to the
        // end of the frame's data segment.
        const bool bypass_end = final && message_end && interleaver_.is_passthrough();
        const size_t pad_unit = bypass_end
            ? static_cast<size_t>(config_.bits_per_symbol * unknown_len)
            : static_cast<size_t>(block_size);
        while (repeated_coded.size() % pad_unit != 0) {
            repeated_coded.push_back(0);
        }
        
        // Step 5: Interleave (a bypassed interleaver passes the bits through)
        std::vector<soft_bit_t> soft_coded(repeated_coded.begin(), repeated_coded.end());
        std::vector<soft_bit_t> interleaved;
        if (bypass_end) interleaved = soft_coded;
        
        for (size_t i = 0; !bypass_end && i < soft_coded.size(); i += block_size) {
            std::vector<soft_bit_t> block(soft_coded.begin() + i, 
                                          soft_coded.begin() + i + block_size);
            auto il = interleaver_.interleave(block);
            interleaved.insert(interleaved.end(), il.begin(), il.end());
        }
        
        // Step 6: Map bits to tribits (before scrambling)
        std::vector<int> tribits;
        int bits_per_sym = config_.bits_per_symbol;
        
        for (size_t i = 0; i + bits_per_sym <= interleaved.size(); i += bits_per_sym) {
            int tribit = 0;
            for (int b = 0; b < bits_per_sym; b++) {
                if (interleaved[i + b] > 0) {
                    tribit |= (1 << (bits_per_sym - 1 - b));
                }
            }
            tribits.push_back(tribit);
        }
        
        // Step 7: Create output with interleaved data/probe structure
        // Apply ONE continuous scrambler to everything
        std::vector<complex_t> output;

        // §5.3.2.3.7.1.2: the two known segments before each new interleaver block
        // (the last two frames of every 1440 / 11520-symbol block; 4800 bps takes the
        // short pattern) carry D1, then D2: the 8-symbol Walsh pattern twice, then
        // zeros when the segment is 20 symbols long. The last block carries them too,
        // as encode_message_bits() and the Harris RT-1694D do.
        static const int WALSH[8][8] = {
            {0,0,0,0,0,0,0,0}, {0,4,0,4,0,4,0,4}, {0,0,4,4,0,0,4,4}, {0,4,4,0,0,4,4,0},
            {0,0,0,0,4,4,4,4}, {0,4,0,4,4,0,4,0}, {0,0,4,4,4,4,0,0}, {0,4,4,0,4,0,0,4}};
        const int per_frame = config_.bits_per_symbol * unknown_len;
        const int frames_per_block = block_size % per_frame == 0 ? block_size / per_frame : 0;
        const int d1 = config_.d1_sequence & 7, d2 = config_.d2_sequence & 7;

        size_t tribit_idx = 0;
        for (; tribit_idx < tribits.size(); ++state.frame) {
            // Data symbols
            for (int i = 0; i < unknown_len && tribit_idx < tribits.size(); i++) {
                int tribit = tribits[tribit_idx++];
                
                // Gray encode then scramble
                int gray;
                switch (config_.modulation) {
                    case Modulation::BPSK:
                        gray = (tribit > 0) ? 4 : 0;
                        break;
                    case Modulation::QPSK:
                        gray = QPSK_SYMBOLS[MGD2[tribit & 3]];
                        break;
                    case Modulation::PSK8:
                    default:
                        gray = MGD3[tribit & 7];
                        break;
                }
                
                int scr = state.scrambler.next();
                int sym_idx = (gray + scr) & 7;
                output.push_back(PSK8_POINTS[sym_idx]);
            }
            
            // Probe symbols: scrambler only (data 0), or D1 / D2 before a new block
            const int fb = frames_per_block > 2 ? int(state.frame % frames_per_block) : -1;
            const int d = fb < 0 ? -1 : fb == frames_per_block - 2 ? d1 : fb == frames_per_block - 1 ? d2 : -1;
            for (int i = 0; i < known_len; i++) {
                int pat = (d >= 0 && i < 16) ? WALSH[d][i % 8] : 0;
                int sym_idx = (pat + state.scrambler.next()) & 7;
                output.push_back(PSK8_POINTS[sym_idx]);
            }
        }
        
        return output;
    }

    /**
     * Encode one whole message the way MIL-STD-188-110C/D ends it, from payload bits.
     *
     * The FEC encoder takes, as one continuous stream: the payload bits verbatim (each
     * 0 or 1, in transmit order), the EOM 4B65A5B2 most significant digit first
     * (§5.3.2.3.1), 144 zero bits, then zeros up to the end of the interleaver block
     * holding the last of them (§5.3.2.3.2). No further tail is added: the 144 zeros
     * flush the K=7 encoder. In the two known segments before each new interleaver
     * block, the last two of every block, the 8-symbol Walsh pattern of D1 and then D2
     * goes out twice, plus 4 zeros when the segment is 20 symbols long, through the
     * same scrambler as the zeros it replaces (§5.3.2.3.7.1.2). The last block of the
     * message carries them too, as the Harris RT-1694D sends (docs/harris-tx.md).
     *
     * Supports the coded short and long modes with probes and no bit repetition
     * (600 to 2400 bps); returns an empty vector for any other mode.
     *
     * @param bits     payload bits, each 0 or 1
     * @param sym_idx  if not null, receives the 8PSK position (0-7) of every symbol
     * @return data and probe symbols, starting with the first data symbol after the
     *         preamble
     */
    std::vector<complex_t> encode_message_bits(const std::vector<uint8_t>& bits,
                                               std::vector<int>* sym_idx = nullptr) {
        const int unknown_len = config_.unknown_data_len;
        const int known_len = config_.known_data_len;
        const int bps = config_.bits_per_symbol;
        const int block_size = interleaver_.block_size();
        if (unknown_len == 0 || known_len == 0 || config_.bps == 4800 ||
            config_.symbol_repetition != 1 || block_size % 2 != 0 ||
            (block_size / bps) % unknown_len != 0) {
            return {};
        }
        const int frames_per_block = block_size / bps / unknown_len;
        if (frames_per_block < 2) return {};

        // Information bits: payload, EOM, 144-bit flush, zeros to the block end
        static const uint32_t EOM = 0x4B65A5B2u;
        std::vector<int> info(bits.begin(), bits.end());
        for (int i = 31; i >= 0; i--) info.push_back((EOM >> i) & 1);
        info.insert(info.end(), 144, 0);
        const size_t info_per_block = block_size / 2;
        while (info.size() % info_per_block != 0) info.push_back(0);

        // Rate 1/2, K=7, one continuous stream (the zeros above are the flush)
        std::vector<int> coded = fec_encode(info);
        coded.resize(info.size() * 2);

        // Interleave block by block, then tribits / dibits / bits, MSB first
        std::vector<int> labels;
        labels.reserve(coded.size() / bps);
        for (size_t b = 0; b < coded.size(); b += block_size) {
            std::vector<soft_bit_t> blk(coded.begin() + b, coded.begin() + b + block_size);
            auto il = interleaver_.interleave(blk);
            for (size_t i = 0; i + bps <= il.size(); i += bps) {
                int v = 0;
                for (int k = 0; k < bps; k++) if (il[i + k] > 0) v |= 1 << (bps - 1 - k);
                labels.push_back(v);
            }
        }

        // Walsh patterns (0 or 4) of D1 and D2, as the preamble's mode segment uses
        static const int WALSH[8][8] = {
            {0,0,0,0,0,0,0,0}, {0,4,0,4,0,4,0,4}, {0,0,4,4,0,0,4,4}, {0,4,4,0,0,4,4,0},
            {0,0,0,0,4,4,4,4}, {0,4,0,4,4,0,4,0}, {0,0,4,4,4,4,0,0}, {0,4,4,0,4,0,0,4}};
        const int d1 = config_.d1_sequence & 7, d2 = config_.d2_sequence & 7;

        std::vector<complex_t> output;
        DataScramblerFixed scrambler;
        const size_t nframes = labels.size() / unknown_len;
        output.reserve(nframes * (unknown_len + known_len));
        if (sym_idx) { sym_idx->clear(); sym_idx->reserve(output.capacity()); }
        auto emit = [&](int pos) {
            output.push_back(PSK8_POINTS[pos & 7]);
            if (sym_idx) sym_idx->push_back(pos & 7);
        };
        for (size_t f = 0; f < nframes; f++) {
            for (int i = 0; i < unknown_len; i++) {
                int v = labels[f * unknown_len + i];
                int gray;
                switch (config_.modulation) {
                    case Modulation::BPSK: gray = v ? 4 : 0; break;
                    case Modulation::QPSK: gray = QPSK_SYMBOLS[MGD2[v & 3]]; break;
                    case Modulation::PSK8: default: gray = MGD3[v & 7]; break;
                }
                emit(gray + scrambler.next());
            }
            const int fb = static_cast<int>(f % frames_per_block);
            const int d = fb == frames_per_block - 2 ? d1 : fb == frames_per_block - 1 ? d2 : -1;
            for (int k = 0; k < known_len; k++) {
                int pat = (d >= 0 && k < 16) ? WALSH[d][k % 8] : 0;
                emit(pat + scrambler.next());
            }
        }
        return output;
    }

    // ========================================================================
    // RX Pipeline
    // ========================================================================
    
    /**
     * Decode PSK symbols to data bytes
     * 
     * @param symbols Complex PSK symbols (data only, probes already removed)
     * @return Decoded bytes
     */
    std::vector<uint8_t> decode(const std::vector<complex_t>& symbols) {
        // Step 1: Demap and descramble to soft bits
        DataScramblerFixed scrambler;
        std::vector<soft_bit_t> soft_bits;
        
        switch (config_.modulation) {
            case Modulation::BPSK:
                soft_bits = decode_bpsk(symbols, scrambler);
                break;
            case Modulation::QPSK:
                soft_bits = decode_qpsk(symbols, scrambler);
                break;
            case Modulation::PSK8:
                soft_bits = decode_8psk(symbols, scrambler);
                break;
        }
        
        return decode_soft_bits(soft_bits);
    }
    
    /**
     * Decode all symbols including frame structure (data + probes)
     * This properly handles scrambler sync across frame boundaries.
     * Also handles symbol repetition for low-rate modes (rep >= 4).
     * Detects and corrects 180° phase ambiguity using probe symbols.
     * 
     * @param all_symbols All received symbols (interleaved data + probes)
     * @return Decoded bytes
     */
    std::vector<uint8_t> decode_with_probes(const std::vector<complex_t>& all_symbols) {
        return decode_with_probes(all_symbols, DecodeOptions::legacy());
    }

    /**
     * Decode all symbols with options (data + probes)
     * Supports both legacy and SNR-weighted demapping.
     * 
     * @param all_symbols All received symbols (interleaved data + probes)
     * @param opts Decode options (demapper choice, SNR)
     * @return Decoded bytes
     */
    std::vector<uint8_t> decode_with_probes(const std::vector<complex_t>& all_symbols,
                                             const DecodeOptions& opts,
                                             std::vector<size_t>* block_mismatches = nullptr,
                                             bool detect_zero = false) {
        int unknown_len = config_.unknown_data_len;
        int known_len = config_.known_data_len;

        // 75 bps modes have no probes - decode directly with legacy
        if (unknown_len == 0 || known_len == 0) {
            return decode(all_symbols);
        }
        
        int pattern_len = unknown_len + known_len;
        
        // Detect 180° phase ambiguity using probe symbols
        int phase_offset = detect_phase_offset(all_symbols, unknown_len, known_len);
        
        std::vector<soft_bit_t> soft_bits;
        demap_frames(all_symbols, 0, all_symbols.size() / pattern_len, phase_offset, opts, soft_bits);
        
        if (detect_zero && soft_bits.size() >= static_cast<size_t>(block_size())) {
            const std::vector<soft_bit_t> first(soft_bits.begin(), soft_bits.begin() + block_size());
            select_zero_interleave(first);
        }
        return decode_soft_bits(soft_bits, block_mismatches);
    }

    /**
     * Soft bits of the data in frames [f0, f1) of all_symbols (data + probes from data
     * symbol 0), as decode_with_probes() makes them: the legacy demapper, or with
     * opts.use_snr_weighted_demapper the SNR-weighted one at opts.snr_db, after the
     * 180-degree correction phase_offset (probe_phase_offset()). Appended to soft_bits.
     */
    void demap_frames(const std::vector<complex_t>& all_symbols, size_t f0, size_t f1,
                      int phase_offset, const DecodeOptions& opts,
                      std::vector<soft_bit_t>& soft_bits) const {
        int unknown_len = config_.unknown_data_len;
        int known_len = config_.known_data_len;
        int pattern_len = unknown_len + known_len;
        
        DataScramblerFixed scrambler;
        for (size_t i = 0; i < (f0 * pattern_len) % 160; i++) scrambler.next();
        
        if (!opts.use_snr_weighted_demapper) {
            size_t idx = f0 * pattern_len;
            while (idx + pattern_len <= all_symbols.size() && idx < f1 * pattern_len) {
                // Process data symbols - apply detected phase correction
                for (int i = 0; i < unknown_len && idx + i < all_symbols.size(); i++) {
                    complex_t sym = all_symbols[idx + i];
                    int pos = (symbol_to_position(sym) + phase_offset) & 7;
                    int scr = scrambler.next();
                    int descrambled = (pos - scr + 8) & 7;
                    
                    switch (config_.modulation) {
                        case Modulation::BPSK:
                            soft_bits.push_back(bpsk_soft_bit(descrambled));
                            break;
                        case Modulation::QPSK:
                            add_qpsk_soft_bits(descrambled, soft_bits);
                            break;
                        case Modulation::PSK8:
                            add_8psk_soft_bits(descrambled, soft_bits);
                            break;
                    }
                }
                
                // Skip probe symbols but advance scrambler
                for (int i = 0; i < known_len; i++) {
                    scrambler.next();
                }
                
                idx += pattern_len;
            }
            return;
        }
        
        // Apply phase correction if needed
        float phase_rotation = -phase_offset * (M_PI / 4.0f);
        complex_t phase_rot(std::cos(phase_rotation), std::sin(phase_rotation));
        
        // Set up SNR-weighted demappers
        SNRWeightedDemapper8PSK demapper_8psk;
        SNRWeightedDemapperQPSK demapper_qpsk;
        SNRWeightedDemapperBPSK demapper_bpsk;
        
        demapper_8psk.set_snr(opts.snr_db);
        demapper_qpsk.set_snr(opts.snr_db);
        demapper_bpsk.set_snr(opts.snr_db);
        
        size_t idx = f0 * pattern_len;
        while (idx + pattern_len <= all_symbols.size() && idx < f1 * pattern_len) {
            // Process data symbols with SNR-weighted soft demapping
            for (int i = 0; i < unknown_len && idx + i < all_symbols.size(); i++) {
                complex_t sym = all_symbols[idx + i];
                
                // Apply phase correction
                sym *= phase_rot;
                
                // Descramble by rotating (scrambler affects phase)
                int scr = scrambler.next();
                float scr_angle = -scr * (M_PI / 4.0f);
                complex_t scr_rot(std::cos(scr_angle), std::sin(scr_angle));
                complex_t descrambled_sym = sym * scr_rot;
                
                // Use SNR-weighted demapper based on modulation
                switch (config_.modulation) {
                    case Modulation::BPSK: {
                        soft_bit_t sb = demapper_bpsk.demap(descrambled_sym);
                        soft_bits.push_back(sb);
                        break;
                    }
                    case Modulation::QPSK: {
                        auto bits = demapper_qpsk.demap(descrambled_sym);
                        soft_bits.push_back(bits[0]);
                        soft_bits.push_back(bits[1]);
                        break;
                    }
                    case Modulation::PSK8: {
                        auto bits = demapper_8psk.demap(descrambled_sym);
                        soft_bits.push_back(bits[0]);
                        soft_bits.push_back(bits[1]);
                        soft_bits.push_back(bits[2]);
                        break;
                    }
                }
            }
            
            // Skip probe symbols but advance scrambler
            for (int i = 0; i < known_len; i++) {
                scrambler.next();
            }
            
            idx += pattern_len;
        }
    }

    /// The 180-degree correction decode_with_probes() applies: 4 when the first five frames'
    /// probes read nearer 4 than 0 after descrambling, else 0
    int probe_phase_offset(const std::vector<complex_t>& all_symbols) const {
        return detect_phase_offset(all_symbols, config_.unknown_data_len, config_.known_data_len);
    }

    /// Soft bits per interleaver block
    int block_size() const { return interleaver_.block_size(); }

    /**
     * The Viterbi input of one interleaver block of soft bits (block_size() of them):
     * deinterleaved, and with symbol repetition each FEC bit pair's repeats combined.
     * decode_soft_bits() feeds the Viterbi decoder these, block after block.
     */
    std::vector<int8_t> block_viterbi_input(const std::vector<soft_bit_t>& block) {
        auto dil = interleaver_.deinterleave(block);
        return combine_repeats(dil);
    }

    // 110C 5.3.2.3.4 and 5.3.2.3.7.2.1: zero and short interleave share
    // their on-air designation.
    // Resolve it from the first complete block only when bypass fits the code
    // closely and the short permutation fits substantially worse.
    bool select_zero_interleave(const std::vector<soft_bit_t>& block) {
        if (config_.interleave_type != InterleaveType::SHORT || interleaver_.is_passthrough() ||
            (config_.bps != 600 && config_.bps != 1200 && config_.bps != 2400)) return false;
        auto disagreement = [](const std::vector<soft_bit_t>& input) {
            ViterbiDecoder viterbi;
            std::vector<uint8_t> bits;
            viterbi.decode_block(input, bits, true);
            const auto compared = std::count_if(input.begin(), input.end(), [](auto bit) { return bit != 0; });
            if (compared < static_cast<long>(input.size() / 2)) return 1.0;
            return double(fec_block_mismatches(input, bits, input.size()).front()) / compared;
        };
        const double zero = disagreement(combine_repeats(block));
        if (zero > 0.02 || disagreement(block_viterbi_input(block)) - zero < 0.05) return false;
        config_.interleaver.row_inc = 0;
        config_.interleaver.col_inc = 0;
        interleaver_ = MultiModeInterleaver(config_.interleaver);
        return true;
    }

    /// Info bits decided from one block's Viterbi input without the Viterbi decoder (4800S,
    /// uncoded): a hard decision per bit
    static void hard_bits(const std::vector<int8_t>& in, std::vector<uint8_t>& out) {
        for (auto sb : in) out.push_back(sb < 0 ? 1 : 0);
    }

    /// True when the mode carries no FEC (4800S): its bits are hard_bits(), not Viterbi output
    bool uncoded() const { return config_.bps == 4800; }

    // Re-encode continuously across block boundaries. Compare against the
    // deinterleaved, repetition-combined hard decisions, skipping zero-weight bits.
    static std::vector<size_t> fec_block_mismatches(const std::vector<soft_bit_t>& input,
                                                    const std::vector<uint8_t>& decoded,
                                                    size_t coded_per_block) {
        std::vector<size_t> counts;
        ConvEncoder encoder;
        const size_t pairs = std::min(decoded.size(), input.size() / 2);
        const size_t pairs_per_block = coded_per_block / 2;
        if (pairs_per_block == 0) return counts;
        for (size_t i = 0; i < pairs; ++i) {
            if (i % pairs_per_block == 0) counts.push_back(0);
            const auto [g1, g2] = encoder.encode_bit(decoded[i]);
            const auto a = input[2 * i], b = input[2 * i + 1];
            counts.back() += (a != 0 && (a < 0) != g1) + (b != 0 && (b < 0) != g2);
        }
        return counts;
    }

    /// Bits (LSB first) to bytes, as decode_with_probes() returns them
    static std::vector<uint8_t> bits_to_bytes(const std::vector<uint8_t>& bits) { return bits_to_bytes_lsb(bits); }
    
    /**
     * Estimate SNR from probe symbols
     * Call this before decode_with_probes() to get SNR for DecodeOptions
     * 
     * @param all_symbols All received symbols (data + probes)
     * @return Estimated SNR in dB
     */
    float estimate_snr_from_probes(const std::vector<complex_t>& all_symbols) const {
        int unknown_len = config_.unknown_data_len;
        int known_len = config_.known_data_len;
        
        if (unknown_len == 0 || known_len == 0) {
            return 20.0f;  // Default for modes without probes
        }
        
        int pattern_len = unknown_len + known_len;
        
        // Collect probe symbols and their expected values
        std::vector<complex_t> received_probes;
        std::vector<complex_t> expected_probes;
        
        DataScramblerFixed scrambler;
        
        size_t idx = 0;
        while (idx + pattern_len <= all_symbols.size()) {
            // Skip data symbols in scrambler
            for (int i = 0; i < unknown_len; i++) scrambler.next();
            
            // Collect probe symbols
            for (int i = 0; i < known_len && idx + unknown_len + i < all_symbols.size(); i++) {
                complex_t sym = all_symbols[idx + unknown_len + i];
                int scr = scrambler.next();
                
                received_probes.push_back(sym);
                expected_probes.push_back(PSK8_POINTS[scr]);  // Probe data is 0, so just scrambler
            }
            
            idx += pattern_len;
        }
        
        return SNRWeightedDemapper8PSK::estimate_snr(received_probes, expected_probes);
    }
    
    /**
     * Decode from external soft LLRs (e.g., from turbo equalizer)
     *
     * The LLRs should be in the same order as the codec would produce:
     * - After descrambling and inverse Gray mapping
     * - Before deinterleaving
     * - Positive LLR = likely bit 0, Negative LLR = likely bit 1
     *
     * @param llrs External soft LLRs (one per coded bit)
     * @return Decoded bytes
     */
    std::vector<uint8_t> decode_from_llrs(const std::vector<float>& llrs) {
        // Convert LLRs to soft_bit_t format
        std::vector<soft_bit_t> soft_bits;
        soft_bits.reserve(llrs.size());

        for (float llr : llrs) {
            // Scale LLR to soft bit range (-127 to +127)
            // Convention: positive LLR = bit 0 = positive soft bit
            float scaled = llr * 20.0f;  // Empirical scaling factor
            int8_t sb = static_cast<int8_t>(std::max(-127.0f, std::min(127.0f, scaled)));
            soft_bits.push_back(sb);
        }

        return decode_soft_bits(soft_bits);
    }

    /**
     * Decode from external soft LLRs with probe symbols still included
     *
     * This version handles the data+probe structure, extracting only data LLRs.
     * Useful when turbo equalizer processes the full symbol stream.
     *
     * @param all_llrs LLRs for all symbols (data + probes)
     * @return Decoded bytes
     */
    std::vector<uint8_t> decode_from_llrs_with_probes(const std::vector<float>& all_llrs) {
        int unknown_len = config_.unknown_data_len;
        int known_len = config_.known_data_len;
        int bits_per_sym = config_.bits_per_symbol;

        // 75 bps modes have no probes
        if (unknown_len == 0 || known_len == 0) {
            return decode_from_llrs(all_llrs);
        }

        int pattern_len = unknown_len + known_len;
        int bits_per_pattern = pattern_len * bits_per_sym;
        int data_bits_per_pattern = unknown_len * bits_per_sym;

        // Extract data LLRs only
        std::vector<float> data_llrs;

        size_t idx = 0;
        while (idx + bits_per_pattern <= all_llrs.size()) {
            // Copy data LLRs
            for (int i = 0; i < data_bits_per_pattern; i++) {
                data_llrs.push_back(all_llrs[idx + i]);
            }
            // Skip probe LLRs
            idx += bits_per_pattern;
        }

        return decode_from_llrs(data_llrs);
    }
    
private:
    /**
     * Detect 180° phase offset using probe symbols
     * Returns 0 if no inversion needed, 4 if 180° inversion needed
     */
    int detect_phase_offset(const std::vector<complex_t>& symbols, 
                            int unknown_len, int known_len) const {
        int pattern_len = unknown_len + known_len;
        
        // Check first few probe patterns
        DataScramblerFixed scrambler;
        int zeros_count = 0, fours_count = 0;
        int patterns_checked = 0;
        const int max_patterns = 5;
        
        size_t idx = 0;
        while (idx + pattern_len <= symbols.size() && patterns_checked < max_patterns) {
            // Skip data symbols in scrambler
            for (int i = 0; i < unknown_len; i++) scrambler.next();
            
            // Check probe symbols
            for (int i = 0; i < known_len && idx + unknown_len + i < symbols.size(); i++) {
                complex_t sym = symbols[idx + unknown_len + i];
                int pos = symbol_to_position(sym);
                int scr = scrambler.next();
                int descr = (pos - scr + 8) & 7;
                
                // Probes should be 0 if phase is correct
                if (descr == 0 || descr == 1 || descr == 7) zeros_count++;
                // If they're near 4, we have 180° phase error
                if (descr == 3 || descr == 4 || descr == 5) fours_count++;
            }
            
            idx += pattern_len;
            patterns_checked++;
        }
        
        // If more probes are near 4 than 0, we need 180° correction
        return (fours_count > zeros_count) ? 4 : 0;
    }
    
    /**
     * Complete soft bits to bytes decoding
     * Handles symbol repetition by combining repeated FEC bit pairs after deinterleaving
     * 
     * For rep=2, deinterleaver outputs: G1a, G2a, G1b, G2b, G1a', G2a', G1b', G2b', ...
     * Combine to: G1 = G1a + G1b, G2 = G2a + G2b
     */
    std::vector<uint8_t> decode_soft_bits(std::vector<soft_bit_t>& soft_bits,
                                          std::vector<size_t>* block_mismatches = nullptr) {
        // Step 2: Deinterleave
        int block_size = interleaver_.block_size();
        
        // Pad to block size if needed
        while (soft_bits.size() % block_size != 0) {
            soft_bits.push_back(0);
        }
        
        // Step 2.5: Combine repeated FEC bit pairs (for modes with rep > 1), per block
        std::vector<int8_t> soft_for_viterbi;
        size_t coded_per_block = 0;
        for (size_t i = 0; i < soft_bits.size(); i += block_size) {
            std::vector<soft_bit_t> block(soft_bits.begin() + i,
                                          soft_bits.begin() + i + block_size);
            auto v = block_viterbi_input(block);
            coded_per_block = v.size();
            soft_for_viterbi.insert(soft_for_viterbi.end(), v.begin(), v.end());
        }
        
        // Step 3: Viterbi decode (except 4800 bps uncoded)
        std::vector<uint8_t> decoded_bits;
        if (config_.bps == 4800) {
            // No FEC - just hard decision
            hard_bits(soft_for_viterbi, decoded_bits);
        } else {
            ViterbiDecoder viterbi;
            viterbi.decode_block(soft_for_viterbi, decoded_bits, true);
            if (block_mismatches)
                *block_mismatches = fec_block_mismatches(soft_for_viterbi, decoded_bits, coded_per_block);
        }
        
        // Step 4: Convert bits to bytes (LSB first!)
        return bits_to_bytes_lsb(decoded_bits);
    }

    /**
     * Combine repeated FEC bit pairs of deinterleaved soft bits (for modes with rep > 1)
     * Deinterleaver output for rep=2: G1a, G2a, G1b, G2b (repeating)
     * Reference modem fetches: metric1=G1a+G1b, metric2=G2a+G2b
     * An interleaver block holds whole info bits (2 x rep values each), so this gives the
     * same block by block as over the whole stream.
     */
    std::vector<int8_t> combine_repeats(const std::vector<soft_bit_t>& deinterleaved) const {
        int rep = config_.symbol_repetition;
        std::vector<int8_t> combined;
        
        if (rep > 1 && config_.modulation == Modulation::BPSK) {
            // Each info bit produces 2 coded bits (rate 1/2)
            // Each coded bit is repeated `rep` times
            // So each info bit = 2 * rep values in deinterleaver
            int values_per_info_bit = 2 * rep;
            
            combined.reserve(deinterleaved.size() / rep);
            
            for (size_t i = 0; i + values_per_info_bit <= deinterleaved.size(); i += values_per_info_bit) {
                // Combine G1 (first half: positions 0, 2, 4, ... for rep=2: 0, 2)
                float metric1 = 0;
                for (int r = 0; r < rep; r++) {
                    metric1 += deinterleaved[i + r * 2];
                }
                
                // Combine G2 (second half: positions 1, 3, 5, ... for rep=2: 1, 3)
                float metric2 = 0;
                for (int r = 0; r < rep; r++) {
                    metric2 += deinterleaved[i + r * 2 + 1];
                }
                
                // Store combined metrics as soft bits for Viterbi
                combined.push_back(static_cast<soft_bit_t>(
                    std::max(-127.0f, std::min(127.0f, metric1))));
                combined.push_back(static_cast<soft_bit_t>(
                    std::max(-127.0f, std::min(127.0f, metric2))));
            }
        } else {
            combined.assign(deinterleaved.begin(), deinterleaved.end());
        }
        return combined;
    }
    
    /**
     * Extract data symbols from stream (removes probe symbols)
     * 
     * @param all_symbols All received symbols (data + probes)
     * @param scr_offset Starting scrambler offset (for sync verification)
     * @return Data symbols only
     */
    std::vector<complex_t> extract_data_symbols(
            const std::vector<complex_t>& all_symbols,
            int scr_offset = 0) {
        
        int unknown_len = config_.unknown_data_len;
        int known_len = config_.known_data_len;
        
        // 75 bps modes have no probes
        if (unknown_len == 0 || known_len == 0) {
            return all_symbols;
        }
        
        int pattern_len = unknown_len + known_len;
        std::vector<complex_t> data_symbols;
        
        size_t idx = 0;
        while (idx + pattern_len <= all_symbols.size()) {
            // Extract data symbols
            for (int i = 0; i < unknown_len; i++) {
                data_symbols.push_back(all_symbols[idx + i]);
            }
            // Skip probe symbols
            idx += pattern_len;
        }
        
        return data_symbols;
    }

private:
    ModeId mode_;
    ModeConfig config_;
    MultiModeInterleaver interleaver_;
    
    // ========================================================================
    // Bit Conversion Utilities
    // ========================================================================
    
    /**
     * Convert bytes to bits (LSB first - CRITICAL!)
     */
    static std::vector<int> bytes_to_bits_lsb(const std::vector<uint8_t>& bytes) {
        std::vector<int> bits;
        bits.reserve(bytes.size() * 8);
        for (uint8_t byte : bytes) {
            for (int i = 0; i < 8; i++) {
                bits.push_back((byte >> i) & 1);  // LSB first!
            }
        }
        return bits;
    }
    
    /**
     * Convert bits to bytes (LSB first - CRITICAL!)
     */
    static std::vector<uint8_t> bits_to_bytes_lsb(const std::vector<uint8_t>& bits) {
        std::vector<uint8_t> bytes;
        bytes.reserve((bits.size() + 7) / 8);
        
        for (size_t i = 0; i + 8 <= bits.size(); i += 8) {
            uint8_t byte = 0;
            for (int j = 0; j < 8; j++) {
                if (bits[i + j]) {
                    byte |= (1 << j);  // LSB first!
                }
            }
            bytes.push_back(byte);
        }
        return bytes;
    }
    
    // ========================================================================
    // FEC Encoding
    // ========================================================================
    
    /**
     * Convolutional encode (K=7, rate 1/2, G1=0x5B, G2=0x79)
     */
    static void append_fec_bit(int bit, int& state, std::vector<int>& coded) {
        state >>= 1;
        if (bit) state |= 0x40;
        coded.push_back(__builtin_popcount(state & 0x5B) & 1);
        coded.push_back(__builtin_popcount(state & 0x79) & 1);
    }

    std::vector<int> fec_encode(const std::vector<int>& bits) {
        std::vector<int> coded;
        coded.reserve(bits.size() * 2 + 12);
        int state = 0;
        for (int bit : bits) append_fec_bit(bit, state, coded);
        for (int i = 0; i < 6; ++i) append_fec_bit(0, state, coded);
        return coded;
    }

    // ========================================================================
    // Modulation-Specific Encoding
    // ========================================================================
    
    /**
     * BPSK encoding (75-600 bps modes)
     * Each coded bit → one BPSK symbol
     */
    std::vector<complex_t> encode_bpsk(const std::vector<soft_bit_t>& coded,
                                        DataScramblerFixed& scrambler) {
        std::vector<complex_t> symbols;
        symbols.reserve(coded.size());
        
        for (auto bit : coded) {
            // BPSK: bit 0 → symbol 0, bit 1 → symbol 4
            int sym_idx = (bit > 0) ? 4 : 0;
            
            // Apply scrambler rotation
            int scr = scrambler.next();
            sym_idx = (sym_idx + scr) & 7;
            
            symbols.push_back(PSK8_POINTS[sym_idx]);
        }
        
        return symbols;
    }
    
    /**
     * QPSK encoding (1200 bps mode)
     * Each 2 coded bits → one QPSK symbol
     */
    std::vector<complex_t> encode_qpsk(const std::vector<soft_bit_t>& coded,
                                        DataScramblerFixed& scrambler) {
        std::vector<complex_t> symbols;
        symbols.reserve(coded.size() / 2);
        
        for (size_t i = 0; i + 1 < coded.size(); i += 2) {
            // Pack 2 bits into dibit
            int dibit = ((coded[i] > 0 ? 1 : 0) << 1) | 
                        (coded[i+1] > 0 ? 1 : 0);
            
            // Gray encode to symbol index
            int sym_idx = QPSK_SYMBOLS[MGD2[dibit]];
            
            // Apply scrambler rotation
            int scr = scrambler.next();
            sym_idx = (sym_idx + scr) & 7;
            
            symbols.push_back(PSK8_POINTS[sym_idx]);
        }
        
        return symbols;
    }
    
    /**
     * 8PSK encoding (2400-4800 bps modes)
     * Each 3 coded bits → one 8PSK symbol
     */
    std::vector<complex_t> encode_8psk(const std::vector<soft_bit_t>& coded,
                                        DataScramblerFixed& scrambler) {
        std::vector<complex_t> symbols;
        symbols.reserve(coded.size() / 3);
        
        for (size_t i = 0; i + 2 < coded.size(); i += 3) {
            // Pack 3 bits into tribit
            int tribit = ((coded[i] > 0 ? 1 : 0) << 2) | 
                         ((coded[i+1] > 0 ? 1 : 0) << 1) | 
                         (coded[i+2] > 0 ? 1 : 0);
            
            // Gray encode to symbol index
            int sym_idx = MGD3[tribit];
            
            // Apply scrambler rotation
            int scr = scrambler.next();
            sym_idx = (sym_idx + scr) & 7;
            
            symbols.push_back(PSK8_POINTS[sym_idx]);
        }
        
        return symbols;
    }
    
    // ========================================================================
    // Modulation-Specific Decoding
    // ========================================================================
    
    /**
     * Decode symbol to 8-PSK position (0-7)
     */
    static int symbol_to_position(complex_t sym) {
        float angle = std::atan2(sym.imag(), sym.real());
        int pos = static_cast<int>(std::round(angle * 4.0f / M_PI));
        return ((pos % 8) + 8) % 8;
    }
    
    /**
     * Get BPSK soft bit from descrambled symbol
     */
    static soft_bit_t bpsk_soft_bit(int descrambled) {
        // BPSK: symbols near 0 → bit 0 (+127), symbols near 4 → bit 1 (-127)
        if (descrambled == 0 || descrambled == 1 || descrambled == 7) {
            return 127;
        } else if (descrambled >= 3 && descrambled <= 5) {
            return -127;
        } else {
            return (descrambled < 4) ? 64 : -64;
        }
    }
    
    /**
     * Add QPSK soft bits from descrambled symbol
     */
    static void add_qpsk_soft_bits(int descrambled, std::vector<soft_bit_t>& soft) {
        int qpsk_idx = ((descrambled + 1) / 2) & 3;
        int dibit = INV_MGD2[qpsk_idx];
        soft.push_back((dibit & 2) ? -127 : 127);
        soft.push_back((dibit & 1) ? -127 : 127);
    }
    
    /**
     * Add 8PSK soft bits from descrambled symbol
     */
    static void add_8psk_soft_bits(int descrambled, std::vector<soft_bit_t>& soft) {
        int tribit = INV_MGD3[descrambled];
        soft.push_back((tribit & 4) ? -127 : 127);
        soft.push_back((tribit & 2) ? -127 : 127);
        soft.push_back((tribit & 1) ? -127 : 127);
    }
    
    /**
     * BPSK decoding
     */
    std::vector<soft_bit_t> decode_bpsk(const std::vector<complex_t>& symbols,
                                         DataScramblerFixed& scrambler) {
        std::vector<soft_bit_t> soft;
        soft.reserve(symbols.size());
        
        for (auto sym : symbols) {
            int pos = symbol_to_position(sym);
            
            // Descramble
            int scr = scrambler.next();
            int descrambled = (pos - scr + 8) & 7;
            
            // BPSK: symbols near 0 → bit 0 (+127), symbols near 4 → bit 1 (-127)
            // Position 0,1,7 → +127; Position 3,4,5 → -127; 2,6 ambiguous
            soft_bit_t sb;
            if (descrambled == 0 || descrambled == 1 || descrambled == 7) {
                sb = 127;
            } else if (descrambled >= 3 && descrambled <= 5) {
                sb = -127;
            } else {
                // Ambiguous - use soft decision based on magnitude
                sb = (descrambled < 4) ? 64 : -64;
            }
            soft.push_back(sb);
        }
        
        return soft;
    }
    
    /**
     * QPSK decoding
     */
    std::vector<soft_bit_t> decode_qpsk(const std::vector<complex_t>& symbols,
                                         DataScramblerFixed& scrambler) {
        std::vector<soft_bit_t> soft;
        soft.reserve(symbols.size() * 2);
        
        for (auto sym : symbols) {
            int pos = symbol_to_position(sym);
            
            // Descramble
            int scr = scrambler.next();
            int descrambled = (pos - scr + 8) & 7;
            
            // Round to nearest QPSK symbol (0, 2, 4, 6)
            int qpsk_idx = ((descrambled + 1) / 2) & 3;
            
            // Inverse Gray decode
            int dibit = INV_MGD2[qpsk_idx];
            
            // Output 2 soft bits
            soft.push_back((dibit & 2) ? -127 : 127);
            soft.push_back((dibit & 1) ? -127 : 127);
        }
        
        return soft;
    }
    
    /**
     * 8PSK decoding
     */
    std::vector<soft_bit_t> decode_8psk(const std::vector<complex_t>& symbols,
                                         DataScramblerFixed& scrambler) {
        std::vector<soft_bit_t> soft;
        soft.reserve(symbols.size() * 3);
        
        for (auto sym : symbols) {
            int pos = symbol_to_position(sym);
            
            // Descramble
            int scr = scrambler.next();
            int descrambled = (pos - scr + 8) & 7;
            
            // Inverse Gray decode
            int tribit = INV_MGD3[descrambled];
            
            // Output 3 soft bits
            soft.push_back((tribit & 4) ? -127 : 127);
            soft.push_back((tribit & 2) ? -127 : 127);
            soft.push_back((tribit & 1) ? -127 : 127);
        }
        
        return soft;
    }
};

} // namespace m110a

#endif // M110A_CODEC_H
