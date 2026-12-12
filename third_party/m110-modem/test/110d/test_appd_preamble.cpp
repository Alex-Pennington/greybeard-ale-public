#include "m110d/appd_tx.h"

int main() {
    m110d::TxConfig cfg;
    cfg.tlc_blocks = 9;
    for (bool restart : {true, false}) {
        cfg.pn_restart = restart;
        const auto preamble = m110d::tx_preamble(cfg);
        for (int i = 0; i < cfg.tlc_blocks * 32; ++i) {
            const int pn = m110d::kFixedPN[i % (restart ? 32 : 256)];
            if (std::abs(preamble[i] - std::conj(m110d::psk8(pn))) > 1e-12) return 1;
        }
        for (int i = 0; i < 32; ++i) {
            const int walsh = i % 4 == 1 || i % 4 == 2 ? 4 : 0;
            if (preamble[(cfg.tlc_blocks + 8) * 32 + i] != m110d::psk8(m110d::kFixedPN[i] + walsh))
                return 2;
        }
    }
    return 0;
}
