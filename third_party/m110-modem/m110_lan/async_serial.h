#pragma once

#include <cstdint>
#include <cstddef>
#include <vector>

namespace appa {

struct AsyncSerial {
    unsigned data = 8;
    unsigned stops = 1;
    bool parity = false;
    bool odd = false;

    unsigned width() const { return 1 + data + unsigned(parity) + stops; }

    template<class Emit>
    void emit_byte(uint8_t c, Emit emit) const {
        emit(false);
        bool check = odd;
        for (unsigned i = 0; i < data; ++i) {
            const bool bit = (c >> i) & 1;
            emit(bit);
            check ^= bit;
        }
        if (parity) emit(check);
        for (unsigned i = 0; i < stops; ++i) emit(true);
    }

    std::vector<uint8_t> encode(const std::vector<uint8_t>& input) const {
        // The 110A byte API sends least-significant bit first. A mark pads the
        // final octet, so it cannot masquerade as the next start bit.
        std::vector<uint8_t> out((input.size() * width() + 7) / 8, 0xff);
        std::size_t n = 0;
        auto emit = [&](bool bit) {
            if (!bit) out[n / 8] &= uint8_t(~(1u << (n % 8)));
            ++n;
        };
        for (uint8_t c : input) emit_byte(c, emit);
        return out;
    }
};

class AsyncSerialReader {
    unsigned pos_ = 0;
    uint8_t data_ = 0;
    bool check_ = false;

public:
    bool complete() const { return pos_ == 0; }

    bool append(const AsyncSerial& fmt, const std::vector<uint8_t>& bits, std::vector<uint8_t>& out) {
        for (uint8_t packed : bits) {
            for (unsigned i = 0; i < 8; ++i) {
                const bool bit = (packed >> i) & 1;
                if (pos_ == 0) {
                    if (bit) continue;
                    data_ = 0;
                    check_ = fmt.odd;
                } else if (pos_ <= fmt.data) {
                    data_ |= uint8_t(unsigned(bit) << (pos_ - 1));
                    check_ ^= bit;
                } else if (fmt.parity && pos_ == fmt.data + 1) {
                    if (bit != check_) return false;
                } else if (!bit) {
                    return false;
                }
                if (++pos_ == fmt.width()) {
                    out.push_back(data_);
                    pos_ = 0;
                }
            }
        }
        return true;
    }
};

}  // namespace appa
