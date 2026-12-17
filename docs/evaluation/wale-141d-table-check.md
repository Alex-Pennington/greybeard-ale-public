# Rhizomatica WALE tables against MIL-STD-188-141D Appendix G

Source files are `modem/wale_tables.h` and `modem/wale_tables.c` from
`github.com/Rhizomatica/hermes-radio-daemon` at commit
`df7c3a110a82fb5666a2353a2dc40714ea19da01` (GPL-3.0-or-later).

The reference is MIL-STD-188-141D, 22 December 2017, Appendix G, Wideband ALE
(4G ALE), Distribution Statement A. Page numbers count from the cover of
`MIL-STD-188-141D.pdf` as page 1. The search text was `141D.txt`.

## Summary

All 34 numeric definitions and all 882 entries in 10 arrays match in value and order.
There are no enums. Two claims in the Fast WALE comment lack explicit definitions.
Tables G-V and G-X appear as mappings in comments only.

| Item | File:line | 141D citation and PDF page | Result |
|---|---|---|---|
| Symbols 0–7, `exp(j n pi / 4)` | wale_tables.h:17–18 | G.5.1.3, Table G-V, Figure G-8, pp. 308–309 | MATCH |
| `WALE_SUBCARRIER_HZ`, tolerance 10 ppm | wale_tables.h:27–29 | G.5.1.3, p. 308 | MATCH |
| `WALE_SYMBOL_RATE` 2400 symbols/s, tolerance 10 ppm | wale_tables.h:27–30 | G.5.1.3, p. 308 | MATCH |
| `WALE_PSK_ORDER` 8 | wale_tables.h:31 | G.5.1.3, Table G-V, p. 308 | MATCH |
| `WALE_RRC_ROLLOFF` 0.35 (recommended 35%) | wale_tables.h:32–33 | G.5.1.9, p. 315 | MATCH |
| `WALE_PDU_BITS` 96, fields 3 + 5 + 72 + 16 | wale_tables.h:35–37 | G.5.1.1, G.5.2, Figure G-11, pp. 307, 316 | MATCH |
| `WALE_CODED_BITS` 192, rate 1/2, full tail biting | wale_tables.h:35–40 | G.5.1.1, pp. 307–308 | MATCH |
| `WALE_CONV_K` 9 | wale_tables.h:40–46 | G.5.1.1, Figure G-7, p. 307 | MATCH |
| `WALE_CONV_T1_DELAYS` `0x11Du`, delays 0, 2, 3, 4, 8, b0 first | wale_tables.h:40–47 | G.5.1.1, Figure G-7, p. 307 | MATCH |
| `WALE_CONV_T2_DELAYS` `0x1AFu`, delays 0, 1, 2, 3, 5, 7, 8, b1 second | wale_tables.h:40–48 | G.5.1.1, Figure G-7, p. 307 | MATCH |
| `WALE_INTERLEAVE_STEP` 25, load at (n × 25) mod 192, read 0 through 191 | wale_tables.h:50–52 | G.5.1.2, p. 308 | MATCH |
| `WALE_CRC_POLY` `0x9949u` without leading term, reflected as `0x9299` in the example | wale_tables.h:54–58 | G.5.2.2, pp. 316–317 | MATCH |
| `WALE_CRC_INIT` `0xFFFFu`, invert and send CRC MSB first in first octet LSB | wale_tables.h:54–59 | G.5.2, G.5.2.2, pp. 316–317 | MATCH |
| `WALE_TLC_BLOCK` 32, `WALE_TLC_LEN` 256, `wale_tlc` from index 0 with wrap | wale_tables.h:61–65, wale_tables.c:10–19 | G.5.1.4, Table G-VI, p. 309 | MATCH |
| `WALE_CAPTURE_LEN` 96, `wale_capture` from index 0 | wale_tables.h:67–69, wale_tables.c:22–26 | G.5.1.5, Table G-VII, p. 310 | MATCH |
| `WALE_NORMAL_LEN` 4, `wale_walsh_normal` 4 × 4, di-bits 00–11, repeat 8 times | wale_tables.h:71–79, wale_tables.c:28–31 | G.5.1.6, Table G-VIIIa, p. 310 | MATCH |
| `WALE_EXCEPTIONAL_LEN` 8, `wale_walsh_exceptional` 4 × 8, di-bits 00–11, repeat 4 times | wale_tables.h:71–80, wale_tables.c:32–34 | G.5.1.6, Table G-VIIIb, p. 310 | MATCH |
| `WALE_WALSH_CHIPS` 32, `wale_preamble_scramble` added chip by chip modulo 8 | wale_tables.h:71–76,81, wale_tables.c:37–39 | G.5.1.6, after Table G-VIII, p. 310 | MATCH |
| `WALE_DEEP_FIXED` 14, `wale_deep_preamble_fixed` | wale_tables.h:83–87,92, wale_tables.c:41–43 | G.5.1.7.1, p. 311 | MATCH |
| `WALE_FAST_FIXED` 5, `wale_fast_preamble_fixed` = last five Deep di-bits | wale_tables.h:83–88,93, wale_tables.c:44 | G.5.1.7.1, G.5.1.8.2, pp. 311, 314 | MATCH |
| `WALE_EXCEPTIONAL` 4, waveform then first PDU M bit then C1, C0 or 0, 0 | wale_tables.h:83–89 | G.5.1.6, Table G-VIIIb, G.5.1.7.1, G.5.1.8.2, G.5.5.1.1, pp. 310–311, 314, 322 | MATCH |
| `WALE_WAVEFORM_DEEP` 0 | wale_tables.h:90 | G.5.1.7.1, p. 311 | MATCH |
| `WALE_WAVEFORM_FAST` 1 | wale_tables.h:91 | G.5.1.8.2, p. 314 | MATCH |
| `WALE_DEEP_WALSH_LEN` 16, `WALE_DEEP_WALSH_REPEAT` 4, `wale_deep_walsh` 16 × 16, 0000–1111, first bit on left, 64 chips | wale_tables.h:95–101, wale_tables.c:46–64 | G.5.1.7.2, Table G-IX, pp. 311–313 | MATCH |
| `WALE_DEEP_SCRAMBLER_BITS` 159, `wale_deep_scrambler_init` once per transmission | wale_tables.h:103–111, wale_tables.c:67–78 | G.5.1.7.2, bitshift, p. 312 | MATCH |
| `WALE_DEEP_SCRAMBLER_TAP` 31, `WALE_DEEP_SCRAMBLER_SHIFTS` 16, output bits 2, 1, 0 in descending significance | wale_tables.h:103–110 | G.5.1.7.2, tri(), p. 312 | MATCH |
| `WALE_FAST_PROBE_LEN` 16, `WALE_FAST_PROBE_REPEAT` 2, `wale_fast_probe` unscrambled | wale_tables.h:113–119, wale_tables.c:81 | G.5.1.8.3.1, p. 314 | MATCH |
| `WALE_FAST_DATA_BLOCK` 96, K, 96, K, 96, K after preamble | wale_tables.h:113–118 | G.5.1.8.1, Figure G-9, G.5.1.8.3.1, pp. 313–314 | MATCH |
| BPSK symbols 0 and 4 in bit order 0, 1 | wale_tables.h:115 | G.5.1.8.3.2, Table G-X, p. 314 | MATCH |
| `WALE_FAST_SCRAMBLER_BITS` 9, x⁹ + x⁴ + 1, feedback from last cell XOR x⁴ | wale_tables.h:121–125,128 | G.5.1.8.3.2, Figure G-10, pp. 314–315 | MATCH |
| `WALE_FAST_SCRAMBLER_INIT` `0x001u`, last cell set | wale_tables.h:122–123,129 | G.5.1.8.3.2, Figure G-10, pp. 314–315 | MATCH |
| `WALE_FAST_SCRAMBLER_SHIFTS` 3 after each data symbol | wale_tables.h:126–127,130 | G.5.1.8.3.2, p. 315 | MATCH |
| Fast scrambler reset interval | wale_tables.h:123–124 | G.5.1.8.1, G.5.1.8.3–G.5.1.8.3.2, Figures G-9 and G-10, pp. 313–315 | NOT IN 141D |
| Fast scrambler output significance | wale_tables.h:125–126 | G.5.1.8.3.2, Table G-X, Figure G-10, pp. 314–315 | NOT IN 141D |

Figure G-7 feeds x⁸ first. The delay for xᵏ is 8 − k.
G.5.1.7.1 prints `1 0` without a comma at positions 4 and 5.
Reading these as two di-bits gives the specified 14.

## NOT IN 141D — Fast scrambler reset interval

| wale_tables.h:123–124 | G.5.1.8.1 and G.5.1.8.3–G.5.1.8.3.2, PDF pp. 313–315 |
|---|---|
| “each 96-symbol data block” | “at the start of each data frame” |

Figure G-9 shows two 96-symbol blocks. The Fast WALE clauses and Figures G-9 and G-10 do not identify each block as a separate data frame.

## NOT IN 141D — Fast scrambler output significance

| wale_tables.h:125–126 | G.5.1.8.3.2, Table G-X and Figure G-10, PDF pp. 314–315 |
|---|---|
| “x^2, x^1 and x^0, x^2 the MSB” | Figure G-10 shows x², x¹ and the last cell from left to right. It labels the outputs “Scrambling Symbols”. |

Neither the figure nor the clause assigns bit weights to those outputs.
Table G-X maps the input data bit to a symbol before scrambling.

## OMITTED — Appendix G tables absent from both files

- Table G-I, Synchronous Dwell Speed. G.4.1.2.2, PDF p. 298.
- Table G-II, Initial network parameters. G.4.2.4, PDF p. 303.
- Table G-III, Probability of linking, Deep WALE waveform. G.4.3.3, PDF p. 305.
- Table G-IV, Probability of linking, Fast WALE waveform. G.4.3.3, PDF pp. 305–306.
- Table G-XI, 4G PDU Protocol Field. G.5.2.1, PDF p. 316.
- Table G-XII, Traffic Type Codes. G.5.5.1.2, PDF p. 322.
- Table G-XIII, Equipment Capability Codes. G.5.5.1.3, PDF p. 323.
- Table G-XIV, Reason Codes. G.5.5.1.7, PDF p. 324.
- Table G-XV, Status Codes. G.5.5.1.8, PDF p. 324.
- Table G-XVI, Sync Offset codes. G.5.7.4.3, PDF p. 348.
- Table G-XVII, Time quality codes. G.5.7.4.3, PDF p. 349.
- Table G-XVIII, LP Word number sequencing example. G.5.8.2, PDF p. 351.
