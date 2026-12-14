// SPDX-License-Identifier: GPL-3.0-or-later
#include "Modem/ale2g_modem.h"

#include <cmath>
#include <cstdio>
#include <new>

int main() {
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
