// Copyright (C) 2025 Phoenix Nest LLC
// Phoenix Nest Modem - MIL-STD-188-110A HF Data Modem
// Licensed under GPL-3.0-or-later - see LICENSE
/**
 * @file modem_tx.h
 * @brief M110A Modem Transmitter API
 * 
 * Thread-safe transmitter with synchronous API.
 * Uses PIMPL pattern to hide implementation details.
 */

#ifndef M110A_API_MODEM_TX_H
#define M110A_API_MODEM_TX_H

#include "modem_types.h"
#include "modem_config.h"
#include <memory>

namespace m110a {
namespace api {

// Forward declaration of implementation
class ModemTXImpl;

/**
 * M110A Modem Transmitter
 * 
 * Encodes data into audio samples for transmission.
 * Thread-safe: can be called from multiple threads.
 * 
 * Usage:
 * @code
 *   ModemTX tx(TxConfig::for_mode(Mode::M2400_SHORT));
 *   auto result = tx.encode({0x48, 0x65, 0x6c, 0x6c, 0x6f}); // "Hello"
 *   if (result.ok()) {
 *       write_audio(result.value());
 *   }
 * @endcode
 */
class ModemTX {
public:
    /**
     * Construct transmitter with configuration
     * @param config TX configuration
     */
    explicit ModemTX(const TxConfig& config = TxConfig());
    
    /**
     * Destructor
     */
    ~ModemTX();
    
    // Non-copyable
    ModemTX(const ModemTX&) = delete;
    ModemTX& operator=(const ModemTX&) = delete;
    
    // Movable
    ModemTX(ModemTX&&) noexcept;
    ModemTX& operator=(ModemTX&&) noexcept;
    
    // --------------------------------------------------------
    // Configuration
    // --------------------------------------------------------
    
    /**
     * Get current configuration
     */
    const TxConfig& config() const;
    
    /**
     * Update configuration
     * @param config New configuration
     * @return Success or error
     */
    Result<void> set_config(const TxConfig& config);
    
    /**
     * Set operating mode
     * @param mode New mode
     * @return Success or error
     */
    Result<void> set_mode(Mode mode);
    
    // --------------------------------------------------------
    // Encoding
    // --------------------------------------------------------
    
    /**
     * Encode data to audio samples (one-shot)
     * 
     * This is the main encoding function. It takes raw data bytes
     * and produces audio samples ready for transmission: preamble, then the
     * data bytes (LSB first) and, with include_eom, the 110A message end: EOM
     * 4B65A5B2, a 144-bit flush and zeros to the end of the interleaver block
     * (MIL-STD-188-110 5.3.2.3.1-2). Without include_eom the data ends at its
     * interleaver block and no EOM is sent. Preamble and data are modulated as
     * one symbol stream.
     * 
     * @param data Data bytes to encode
     * @return Audio samples or error
     */
    Result<Samples> encode(const std::vector<uint8_t>& data);
    
    /**
     * Encode string to audio samples
     * @param text Text to encode
     * @return Audio samples or error
     */
    Result<Samples> encode(const std::string& text);

    /**
     * Encode payload bits to audio, ending the message as 110C/D does
     *
     * For the Harris modes (600H, 1200H, 2400V) only. The bits (each 0 or 1, in the order
     * the FEC encoder takes them) go out verbatim, followed by the EOM 4B65A5B2, the
     * 144-bit flush and zeros to the end of the interleaver block, with D1 and D2 in
     * the two known segments at the end of every interleaver block. Preamble, data
     * and end are modulated as one symbol stream, so pulse shaping leaves no gap
     * between them. include_eom is ignored: the EOM is always sent.
     * encode(bytes) takes this path for 600H, 1200H and 2400V, bytes LSB first.
     *
     * @param bits     payload bits
     * @param symbols  if not null, receives the 8PSK position (0-7) of every symbol
     *                 after the leading symbols: preamble, then data and probes
     */
    Result<Samples> encode_bits(const std::vector<uint8_t>& bits,
                                std::vector<int>* symbols = nullptr);

    // Serial 110A burst on a dedicated ModemTX instance. Configure before starting.
    // begin_serial returns preamble audio. Every nonfinal chunk must contain whole
    // serial_block_bits() blocks, each bit in transmit order. The final chunk can
    // be empty and adds configured message termination and the pulse-shaping tail.
    size_t serial_block_bits() const;
    Result<Samples> begin_serial();
    Result<Samples> encode_serial(const std::vector<int>& bits, bool final);

    /**
     * Generate preamble only (no data)
     * @return Preamble audio samples or error
     */
    Result<Samples> generate_preamble();
    
    /**
     * Generate test tone
     * @param duration_seconds Duration in seconds
     * @param frequency_hz Tone frequency (default: carrier)
     * @return Audio samples or error
     */
    Result<Samples> generate_tone(float duration_seconds, 
                                   float frequency_hz = 0.0f);
    
    // --------------------------------------------------------
    // Statistics
    // --------------------------------------------------------
    
    /**
     * Get transmission statistics
     */
    ModemStats stats() const;
    
    /**
     * Reset statistics counters
     */
    void reset_stats();
    
    // --------------------------------------------------------
    // Utility
    // --------------------------------------------------------
    
    /**
     * Calculate transmission duration for data size
     * @param data_bytes Number of bytes to transmit
     * @return Duration in seconds
     */
    float calculate_duration(size_t data_bytes) const;
    
    /**
     * Calculate maximum data size for mode
     * @return Maximum bytes per transmission (0 = unlimited)
     */
    size_t max_data_size() const;

private:
    std::unique_ptr<ModemTXImpl> impl_;
};

} // namespace api
} // namespace m110a

#endif // M110A_API_MODEM_TX_H
