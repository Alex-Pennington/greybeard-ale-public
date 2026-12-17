# 110D Appendix D transmitter and tables: review by reading

Worktree `110d-an-tx`, detached at saga/main `b6808e64`. Review by reading only. Nothing built or run.
Plain arithmetic on table values was done in `local/analysis-110d/scripts/` (python3 -I): table
self-consistency, durations, constellation power, SRRC spectrum, two FIR responses.

Standard: `third_party/m110-modem/docs/standards/MIL-STD-188-110D.pdf`, Appendix D. Printed page = PDF page - 5.
Most Appendix D tables are page images in the PDF. I read them by eye from rendered pages. Where the text layer
existed (Table D-XX, the trinomial register) or OCR was clean (D-XVIII, D-XIX), I compared programmatically.
Paths below are relative to `third_party/m110-modem/` unless they start with `tools/`, `docs/`, `apps/`.

Short names: `T` = `src/m110d/appd_tables.h`, `C` = `appd_constellations.h`, `Q` = `appd_qam.h`, `W` = `appd_walsh.h`,
`X` = `appd_tx.h`, `R` = `appd_rx.h`.

## Summary

- No mismatch between the code and the standard in any table I could read: Tables D-I to D-XXV, D-XXXVII, D-XLIX,
  D-L, D-LI, the scrambler figure D-6, the trinomial register, the convolutional code figure D-9 and the puncture
  and repeat rules. Tables D-VII to D-X were compared entry by entry (all 16, 32, 64 and 256 points).
- Items the standard leaves open or contradicts itself on, and the code chooses a reading (section 3): TLC PN
  alignment, fixed-symbol PN alignment past chip 256, scrambler shifts for BPSK and QPSK, the WID field's
  "lsb of w1 = 0" versus the checksum bit d2. Only one independent reference checks these readings.
- The waveform is 180 to 3420 Hz audio at the filter edges (99% power: 400 to 3200 Hz). The measured TX audio
  response of the FT-897D cuts the upper part hard (-3 dB at about 2300 Hz, -15 dB at 2700 Hz). The repo never
  compares the 110D band with either radio's passband. This is the largest risk I found.
- Stations scale the burst by PEAK, never by average power. One ALC-learned gain per (waveform family, channel)
  covers all 14 WIDs. For the shortest bursts the ALC window lies inside the preamble (inference).

## 1. Conformance table, 3 kHz, WID 0-13

Standard sources: Table D-II (modulation, rate), D-XI (U), D-XII (K), D-XLIX (code rate), D-L (puncture, repeat),
D-XXXVII (frames, bits, input bits), D-LI (increment). Code: `T:130-149` (params), `T:154-157` (rate),
`T:166-182` (interleaver). Constraint length options: only K=7 is built (`X:28`); the standard's Block 1 needs K=7 only
(D.4.1).

Every cell below was compared with the standard. Result: all match. No value in the code was unverified.

| WID | Mod | bit/s | rate | T1/T2 punct, repeat | U | K | frames US/S/M/L | input bits US/S/M/L | block bits US/S/M/L | increment US/S/M/L |
|---|---|---|---|---|---|---|---|---|---|---|
| 0 | Walsh | 75 | 1/2 | 1/1, x1 | - | - | -/40/144/576 | -/40/144/576 | -/80/288/1152 | -/11/37/145 |
| 1 | BPSK | 150 | 1/8 | 1/1, x4 | 48 | 48 | 4/16/64/256 | 24/96/384/1536 | 192/768/3072/12288 | 25/97/385/1543 |
| 2 | BPSK | 300 | 1/4 | 1/1, x2 | 48 | 48 | 4/16/64/256 | 48/192/768/3072 | 192/768/3072/12288 | 25/97/385/1543 |
| 3 | BPSK | 600 | 1/3 | 11/10, x2 | 96 | 32 | 2/8/32/128 | 64/256/1024/4096 | 192/768/3072/12288 | 25/97/385/1549 |
| 4 | BPSK | 1200 | 2/3 | 11/10, x1 | 96 | 32 | 2/8/32/128 | 128/512/2048/8192 | 192/768/3072/12288 | 25/97/385/1549 |
| 5 | BPSK | 1600 | 3/4 | 110/101 | 256 | 32 | 1/4/16/64 | 192/768/3072/12288 | 256/1024/4096/16384 | 33/129/513/2081 |
| 6 | QPSK | 3200 | 3/4 | 110/101 | 256 | 32 | 1/4/16/64 | 384/1536/6144/24576 | 512/2048/8192/32768 | 65/257/1025/4161 |
| 7 | 8PSK | 4800 | 3/4 | 110/101 | 256 | 32 | 1/4/16/64 | 576/2304/9216/36864 | 768/3072/12288/49152 | 97/385/1537/6241 |
| 8 | 16QAM | 6400 | 3/4 | 110/101 | 256 | 32 | 1/4/16/64 | 768/3072/12288/49152 | 1024/4096/16384/65536 | 129/513/2049/8321 |
| 9 | 32QAM | 8000 | 3/4 | 110/101 | 256 | 32 | 1/4/16/64 | 960/3840/15360/61440 | 1280/5120/20480/81920 | 161/641/2561/10403 |
| 10 | 64QAM | 9600 | 3/4 | 110/101 | 256 | 32 | 1/4/16/64 | 1152/4608/18432/73728 | 1536/6144/24576/98304 | 193/769/3073/12481 |
| 11 | 64QAM | 12000 | 8/9 | 11110100/10001011 | 360 | 24 | 1/4/16/64 | 1920/7680/30720/122880 | 2160/8640/34560/138240 | 271/1081/4321/17551 |
| 12 | 256QAM | 16000 | 8/9 | 11110100/10001011 | 360 | 24 | 1/4/16/64 | 2560/10240/40960/163840 | 2880/11520/46080/184320 | 361/1441/5761/23401 |
| 13 | QPSK | 2400 | 9/16 | 111101111/111111011 | 256 | 32 | 1/4/16/64 | 288/1152/4608/18432 | 512/2048/8192/32768 | 65/257/1025/4161 |

Checks beyond cell-by-cell:

- Arithmetic self-consistency of the code's tables (run): for all 55 WID/interleaver cells, coded bit count after
  repeat and puncture equals the block bits, frames x U x bits/symbol equals the block bits (WID 1-13), and
  gcd(increment, block bits) = 1 (the interleaver is a permutation). Zero problems.
- Bit rate = 2400 x U/(U+K) x bits/symbol x code rate reproduces Table D-II for every WID (examples: WID 5 gives 1600,
  WID 12 gives 16000, WID 13 gives 2400, WID 1 gives 150).
- Repeat and puncture order matches the standard's worked examples in D.5.3.2.4 (rate 1/4 sequence; rate 1/3 as
  "T1 T2 T1 P ..."): `X:157-161` numbers pairs over the repeated stream and advances the pattern column per pair.
- Block code: polynomials in D.5.3.2.1 are T1 = x^6+x^4+x^3+x+1, T2 = x^6+x^5+x^4+x^3+1 with the input entering the
  x^6 cell (Figure D-9). `R:171-195` uses delays {0,2,3,5,6} and {0,1,2,3,6}. That is the same code. T1 is output first (`X:159-160`).
- Full tail-biting (D.5.3.2.3): first coded pair is taken after the 7th input bit (input index 6) is shifted in;
  the first 6 bits are encoded again at the end. `X:143-152` makes pair j with input bit (j+6) mod N newest and the
  six before it in the register. Same thing.
- Interleaver load (D.5.3.3.2): location = n x increment mod size, B(0) at 0. `X:164` is exactly that. The standard's
  example (WID 1 US: 0, 25, 50, ... 175, 8) is consistent with it. Fetch is in order from location 0. I did not find a
  paragraph that states the fetch order in the pages I read. NOT DETERMINABLE from the standard text I read; the
  60-recording interop set decodes with in-order fetch (section 4).
- Bit order inside a symbol: leftmost bit oldest (D.5.1.2.1.2, D.5.1.2.1.3, D.5.1.2.2). `X:176` does that.

## 2. Preamble (D.5.2.1)

| Item | Standard | Code | Result |
|---|---|---|---|
| Structure | TLC section, then M super-frames; each = fixed + 4 down-count di-bits + 5 WID di-bits (D.5.2.1, Fig D-8) | `X:105-122` | match |
| Walsh length | 32 at 3 kHz (Table D-XIII) | `T:27` | match |
| Walsh sequences | 00 0000, 01 0404, 10 0044, 11 0440 (Table D-XIV), repeated to 32, 8PSK symbols 0 or 4 | `T:31` indexed by di-bit value | match |
| Scrambling | modulo-8 add of the Table D-XVIII/XIX/XX symbol to the Walsh element | `R:130-135` | match |
| Tables D-XVIII, XIX, XX | as printed | `T:41-71` | all 3 x 256 entries equal (XX by text layer; XVIII, XIX by OCR plus one eye check of the single OCR glitch) |
| TLC | N blocks of 32 8PSK symbols, N 0-255, complex conjugate of the Table D-XVIII sequence (D.5.2.1.2) | `X:93-97`, `X:107-108`: symbol (8 - PN) mod 8 | conjugate matches. Which 32 chips form a block is not stated: see section 3 |
| Fixed subsection | nine di-bits {0,0,2,1,2,1,0,2,3}, or one di-bit 3 with M=1 (D.5.2.1.3) | `T:35-36`, `X:113-114`, `X:71` | match |
| Down-count | 5-bit count from M-1, parity b7=b1^b2^b3, b6=b2^b3^b4, b5=b0^b1^b2; c3=b7b6, c2=b5b4, c1=b3b2, c0=b1b0 (D.5.2.1.3.1) | `X:77-81`, `X:115-118` | match; count falls by one per super-frame to 0 in the last |
| WID field | d9..d0; w4=d9d8 ... w0=d1d0; checksum d2=d9^d8^d7, d1=d7^d6^d5, d0=d5^d4^d3 (D.5.2.1.3.2) | `X:84-91` | match |
| WID mapping | Table D-XV waveform number as 4-bit binary in d9..d6 | `X:85` | match |
| Interleaver mapping | Table D-XVI: US 00, S 01, M 10, L 11 in d5d4 | `X:85` | match |
| Constraint length | Table D-XVII: d3 = 0 for K=7, 1 for K=9 | `X:83-91` leaves d3 = 0 | match for K=7 |
| M | 1-32 | `X:70` | match |
| Mini-probe at end of preamble | yes for all WID but 0 (D.5.2.2) | `X:210` | match |
| WID 0 | Walsh data right after the preamble, no probes (D.5.2) | `X:191-206` | match |

## 3. Constellations, scrambler, probes, EOM, tail-biting

### 3.1 Constellations and mapping

Every table was read from the rendered page and compared with the code.

| Table | Code | Result |
|---|---|---|
| D-III BPSK 0 -> sym 0, 1 -> sym 4 | `X:179` | match |
| D-IV QPSK 00->0, 01->2, 11->4, 10->6 | `C:17` {0,2,6,4} indexed by dibit value (00,01,10,11) | match |
| D-V 8PSK 000->1, 001->0, 010->2, 011->3, 100->6, 101->7, 110->5, 111->4 | `C:19` | match |
| D-VI 8PSK symbol k = exp(jk pi/4) | `T:74-81` | match |
| D-VII 16QAM, 16 points (12 on the unit ring, 4 inner at 0.3660) | `C:22-26` | all 16 match |
| D-VIII 32QAM, symbols 0-7 printed; 8-15 I negated, 16-23 Q negated, 24-31 both (as printed in the table) | `C:32-34`, `C:77-81` | all 32 match |
| D-IX 64QAM, 64 points | `C:37-53` | all 64 match |
| D-X 256QAM, 256 points | `C:60-70`, `C:83-93` | all 256 match, including special symbol 48 (0.282166, 0.959366) and symbols 17/25 (0.056433, +-0.998304) |
| Scaling | none stated for the data points; Tables are on the unit-amplitude probe scale | QAM points used at table amplitude (`Q:40-46`, scale 1). The interop set decoded at scale 1 with EVM -54 dB (`docs/110d-appd.md:418-423`) | consistent with the other transmitter |

Constellation power from the table values (my arithmetic): mean |p|^2 and peak |p|^2 = 1.0 in every case.

| Constellation | mean power | constellation PAPR |
|---|---|---|
| 8PSK, QPSK, BPSK (as 8PSK) | 1.000 | 0 dB |
| 16QAM | 0.7835 | 1.06 dB |
| 32QAM | 0.6504 | 1.87 dB |
| 64QAM | 0.5815 | 2.35 dB |
| 256QAM | 0.5195 | 2.84 dB |

### 3.2 Scrambler (D.5.1.3, Figure D-6)

- Polynomial x^9 + x^4 + 1, init 00000001 (rightmost cell = 1), reset at each data frame. `T:198-208` and `X:171`. Figure
  D-6 shows nine cells, feedback = rightmost cell XOR the x^4 cell into the leftmost cell, outputs from the three
  rightmost cells. Code: bit 0 = rightmost, feedback bit0 ^ bit4, shift right, value = reg & 7 with bit 2 as MSB. Same.
- PSK (BPSK, QPSK, 8PSK): modulo-8 add of the 3-bit value to the transcoded symbol number (`X:179-180`,
  `Q:42-43`). QAM: XOR of the symbol number with the rightmost N register bits (`X:172-177`, `Q:44`).
- Shifts per symbol: 3 for 8PSK, 4/5/6/8 for 16/32/64/256QAM (D.5.1.3 text). The standard gives no count for BPSK
  or QPSK. Code uses 3 (`X:173`). Reading, chosen by decoding the other transmitter's recordings
  (`docs/110d-appd.md:405-414`).
- Trinomial register for WID 0 (D.5.1.4): 159-cell initial state compared by program with the PDF text, equal. Update rule
  equals the standard's C routine `tri()`: cell 158 XOR cell 31 into cell 0, 16 shifts per value, value from cells 2,1,0.
  The first 32 values regenerated by me equal the standard's printed example. 32 chips per channel symbol, wrap at 2048,
  reset at each interleaver block, alternate Walsh set on the last di-bit of a block (`X:191-204`). All match D.5.1.2.3.1 and D.5.1.4.
  Alternate set rows 00 00004444, 01 04044040, 10 00444400, 11 04404004 equal `W:60-63`.

### 3.3 Mini-probes (D.5.2.2, Table D-XXI)

- Lengths and base: 24 -> base 13 shift 6; 32 -> base 16 shift 8; 48 -> base 25 shift 12 (`T:96-114`). Standard: Table D-XXI rows equal.
- Base 13 (D-XXII a): code `{1,1,1,1,1,-1,-1,1,1,-1,1,-1,1}` equals the table. Extension to 24 (D-XXII b) and the shifted
  probe starting at element 6 (D-XXII c) were checked element by element: equal.
- Base 16 (D-XXIII) and base 25 (D-XXV): the code generates a Frank sequence exp(-j 2 pi m n / N). Table D-XXIII
  and the first 25 entries of D-XXV equal the generated values (spot checks of 6 and 24 entries by eye, and the
  code's own `tables_selftest` compares all entries to 1e-5).
- Placement: one probe after every data frame and one at the end of the preamble (`X:210-221`). The shifted probe
  follows the second-to-last frame of each long-interleaver period: `frame % long_frames == long_frames - 2` where
  frames are counted from the first data frame (`X:209,218`). The standard fixes that position regardless of the
  interleaver chosen (D.5.2.2) and aligns the first data frame to the block start (D.5.3.1). Equal.
- For WID 1 and 2 the long period is 256 frames, so a short test burst never carries the shifted probe. That is
  also what the standard says.

### 3.4 EOM, fill, termination, tail-biting

- EOM 4B65A5B2, leftmost bit first, appended after the last data bit, zero fill to the end of the input block
  (`T:211`, `X:126-136`). D.5.4.3 equal. Message bytes are sent MSB first (a reading; the standard has no byte
  rule for the user interface at this point).
- The burst ends with the final data frame and its mini-probe, no EOT (`X:184-224`). D.5.4.4 equal. EOT is optional and
  not built.
- Tail-biting: see section 1.

### 3.5 Readings where the standard is silent or conflicts

1. TLC block content (D.5.2.1.2 says conjugate of Table D-XVIII, N blocks of 32): code restarts at chip 0 per block by
   default, or runs on across blocks (`--pn continuous`) (`X:95-97`, `R:126-128`).
2. Fixed subsection of nine Walsh symbols is 288 chips but Table D-XVIII has 256 entries. Default restarts the PN at chip 0
   per Walsh symbol; the alternative runs on and wraps at 256 (`R:126-128`). The test set's files 56 and 57 acquire only
   under the second reading, and their symbol 9 matches neither (`docs/110d-appd.md:394-400`, "STD-AMB-001").
3. Shifts per BPSK and QPSK symbol (above).
4. WID field: D.5.2.1.3.2 says d2, d1, d0 are the checksum. The text after Table D-XVI says "the lsb of w1 shall be 0".
   w1 = d3 d2, so its lsb is d2, which the checksum formula sets to d9^d8^d7. The two statements conflict. Table
   D-XVII puts the constraint-length flag in d3 ("MSB of w1"). Code follows the checksum formula and D-XVII (`X:84-91`).
5. Fetch order from the interleaver (above).

## 4. Shared by TX and RX, and what checks them

Same table or function, used by both sides:

- `T`: all numeric tables (waveform_params, interleaver_params, wid_data_rate, kFixedPN, kCountPN, kWidPN, kWalsh4,
  kFixedNine, kFixedSingle, psk8, mini_probe and frank_base with the shifts), `DataScrambler`, `kEOM`, `kRolloff`,
  `kSymbolRate`, `kCarrierHz`.
- `C`: transcodes, all QAM tables, `qam_point`. `Q`: `data_point` (TX calls it at `X:180`, the demapper uses it too).
- `W`: `walsh_scrambler`, `walsh_chip`, `kWalshAlt8`, `kTriInit`.
- `R`: `srrc_taps`, `pn_index`, `walsh_section`, `ConvCode` (T1, T2 taps).
- Mirrored but coded separately (same convention written twice): `count_byte` / `count_from_bits`, `wid_field` / `wid_from_bits`,
  `tx_encode_block` / `depuncture` + `viterbi_tb` (puncture column, repeat order, tail-biting offset), TX frame loop / RX frame loop.

Independent references in the repo:

1. Printed examples in the standard, checked in code: trinomial first 32 values and the di-bit 01 chip example
   (`W:71-83`), Frank base tables D-XXIII and D-XXV (`T:215-234`), 25 QAM entries of D-VIII and D-X (`C:100-122`).
2. The 60-recording interop set from another transmitter, kept outside the repo in an ignored folder of the main checkout
   (`docs/110d-appd.md:160-162`). It is not in this worktree. I could not read it. It covers all 55 WID x interleaver
   cells for WID 0-13 at 3 kHz plus five variants (PN continuous on WID 3 and 13, single-symbol fixed preamble, 8 super-frames
   with 8 TLC blocks, no EOM) (`test/110d/interop.py:48-60`, `docs/110d-appd-tx.md:82-87`).
   - `set`: this repo's receiver decodes 60/60 (`docs/110d-appd-tx.md:101-109`).
   - `match`: this repo's transmitter re-makes each case and the waveform is compared with the recording by normalised
     correlation, needing 0.98 (`test/110d/interop.py:23-27`). Measured minimum 0.9896 (file 56), median 1.0000. These
     numbers are as the repo reports; I did not re-run them.
   - What it settles for these tables: every point of every constellation was decided at least once with max error 0.0051
     (`docs/110d-appd.md:424-430`), the K=7 tap order, interleaver increments and puncture patterns (the data decodes), the
     boundary probe position (files 7, 47, 51), the PN tables cntPN[0..127], widPN[0..159] and all fixedPN (file 56).
   - What it cannot settle: cntPN[128..255] and widPN[160..255] (3 kHz never uses them); Table D-IV and D-V only through
     the decode; absolute level, PAPR and spectrum (correlation is level-blind and tolerates a small filter difference);
     K=9; all readings in 3.5 hold only so far as the one other transmitter agrees with this repo. Its maker is not named in
     the repo text I read: NOT DETERMINABLE. If it shares a misreading, both would pass.
3. `test/110d/interop.py` `tx` part (our TX -> our RX, 60/60 at 48000 and 8000 Hz): proves self-consistency only.

My own reading of the PDF is a third check of the tables (section 1 to 3), but it checks the transcription, not the
standard's intent where it is silent.

## 5. The transmit waveform as audio

Code: `X:229-247` (`tx_modulate`), `X:249-275` (`tx_decimate6`), `X:279-294`, `R:83-102` (`srrc_taps`), `m110d_tx/main.cpp`.

| Item | Value | Source |
|---|---|---|
| Symbol rate | 2400 Bd, exact at any fs multiple of 2400 (20 samples/symbol at 48 kHz) | `T:21`, `X:230` |
| Sub-carrier | 1800 Hz; I on cos, Q on -sin (s = Re{x e^{jwt}}); phase continuous (`i % fs` wraps on a whole number of cycles) | `T:22`, `X:238-241`; D.5.1 text |
| Pulse shape | square-root raised cosine, roll-off 0.35, span +-8 symbols (17 symbols, 2*8*sps+1 taps), unit energy, truncated without a window | `T:24`, `X:231`, `R:83-102` |
| Taps formula | standard SRRC time response, including the t=0 and t=1/(4 beta) cases | `R:90-96` |
| Sample rate of m110d_tx | 48000 (default) or 8000 (via 48000 and decimation by 6) | `main.cpp:50,71` |
| Peak | whole burst scaled so max |x| = `peak` (default 0.5, -6 dBFS); 16-bit round and clamp at +-32767 | `X:244-245`, `main.cpp:51,115` |

Occupied band, from the filter maths (arithmetic on the raised-cosine power spectrum):

- The SRRC response is nonzero out to (1+0.35) x 1200 = 1620 Hz from the carrier: audio **180 Hz to 3420 Hz**. Flat part
  (-0 dB of the raised cosine) to 780 Hz offset, i.e. 1020 to 2580 Hz audio. The -3 dB amplitude points (the Nyquist
  edges) are at 600 and 3000 Hz.
- 99% power band (standard's definition of occupied bandwidth, section 3 of the standard): **2800 Hz wide, 400 to 3200 Hz**.
  Table D-I and D.5.1 ask for an occupied bandwidth no greater than 3 kHz. 2800 Hz is within it. No non-conformance on
  occupied bandwidth.
- Fraction of the burst's power (ideal SRRC, no truncation) above a given audio frequency, and below:

| above (Hz) | 2300 | 2500 | 2600 | 2700 | 2800 | 3000 |
|---|---|---|---|---|---|---|
| power share | 29.2% | 20.8% | 16.7% | 12.6% | 8.8% | 3.2% |

  Below 300 Hz: 0.08%; below 400 Hz: 0.50%; below 600 Hz: 3.18%. The lower edge matters little. The upper edge matters.

- Truncation to +-8 symbols with no window raises the out-of-band floor. I did not compute it. NOT DETERMINABLE here (experiment 7).
- The comment at `X:250-251` says "The signal occupies 450-3150 Hz". That is not the band this filter makes. See section 9.
- `tx_decimate6` (only for `--rate 8000`, not used by the stations): Blackman 241 taps, cut-off 3600 Hz, from my arithmetic:
  -0.09 dB at 3200 Hz, -0.44 dB at 3300 Hz, -1.6 dB at 3420 Hz, -6.0 dB at 3600 Hz. Little SRRC energy lies above 3300 Hz.

Peak-to-average ratio, from the code:

- Scaling is by peak over the whole burst (`X:244-245`, again at `X:285-289` for 8 kHz). No limiter, no clipping stage anywhere
  in `m110d_tx`. The clamp at `main.cpp:115` never acts for peak <= 1.
- The preamble and probes are 8PSK or BPSK-valued, unit amplitude. QAM data points reach 1.0 only on the outer ring,
  so QAM data has lower average power than the preamble: constellation PAPR above (1.06 to 2.84 dB), mean power 0.78 to 0.52.
- The PAPR of the pulse-shaped signal cannot be got from the code by reading. It needs the filter run on the symbol stream.
  NOT DETERMINABLE here. Inference only: the SRRC adds a few dB of envelope crest factor on top of the constellation
  figure; for a real passband signal the peak-to-RMS-power ratio is the envelope ratio plus 3.01 dB, because mean
  power is half the envelope power. Experiment 2 measures it per WID.
- Consequence of peak scaling that is exact: at the same peak, a waveform with higher PAPR has lower RMS. The
  constellation figures already give 0.5 to 2.8 dB less mean power for QAM data than for PSK data.

Chain after the modem in the stations (section 6): gale-tx decimates 48k to 8k and rescales peak again; gale-key
interpolates 8k to 48k and may scale down; nothing clips.

## 6. How a station sends it

Command line (`tools/gale_tx.py:164-175`): `m110d_tx --wid W --interleaver us|s|m|l --in PAYLOAD --rate 48000 -o tx48.wav`.
No `--superframes`, `--tlc`, `--peak`, `--pn`, `--no-eom`, so defaults: M=3 super-frames, N=4 TLC blocks, peak 0.5, restart PN,
EOM on. Preamble = 4x32 + 3x18x32 = 1856 symbols = 0.773 s.

Stages:

1. `m110d_tx` at 48 kHz, peak 0.5 (-6 dBFS).
2. `gale_tx.py:98-101`: 481-tap Kaiser (beta 8.6) low-pass, cut-off 3400 Hz, decimate by 6. My arithmetic of its response:
   0.0 dB at 3100 Hz, -0.09 at 3200, -1.3 at 3300, -6.0 at 3400, -17 at 3500, -39 at 3600. The SRRC tail above 3300 Hz
   carries almost no power, so this changes the burst little.
3. `gale_tx.py:248-251`: peak rescaled to `--level-dbfs` (default -6). `gale_tx.py:233-237` refuses a payload that holds the
   EOM bit pattern at any bit offset (big-endian for 110D).
4. Lead and tail 200 ms of zeros (defaults). Written as 8 kHz mono 16-bit.
5. Keying: `tools/gale_key.py:1028-1040` interpolates 8k to 48k with `scipy.signal.resample_poly` by 6 (Kaiser beta 5 default),
   scaled down only if its peak exceeds the input's peak. Refuses audio peaking above -6 dBFS (`gale_key.py:201,2993-2996`).
   An order may carry `gain_db` from -12 to 0 (`gale_key.py:2995-2998`, `3188-3192`) applied to the 48 kHz samples.
   Played with `aplay -D <card>` (`gale_key.py:1466`).
6. On Har (the 857Draws unit path), the gain is applied at build time instead: `gale_rx.py:2617-2618` calls gale-tx with
   `--level-dbfs (-6 + gain_db)`; `gale_rx.py:6989-6990` passes it only when `self.unit()`.

Gain logic (#231), `tools/gale_rx.py:2389-2601`:

- Families: `ALC_FAMILIES = ("110a", "110d", "110b-appc")` (`gale_rx.py:2391`). `payload_waveform()` returns "110d" for any
  `D<digits><U|S|M|L>` (`gale_rx.py:2398-2400`). Gain is stored per family and per channel name (`gale_rx.py:2412,2456-2469`).
  **All of WID 0-13, every constellation and every interleaver share one gain per channel.** A gain learned on one WID is
  applied to any other. A new channel starts from the nearest learned channel in the family (`gale_rx.py:2464-2469`).
- Normalisation is by peak (`gale_tx.py:251`). The ALC on these radios reacts to peaks; the same peak goes in for every WID,
  so the transfer is first-order sound for ALC. The average power differs by WID (section 5), and the repo has no
  per-WID level.
- Learning rule: median ALC (0-15 meter nibble) of the samples taken while keyed in the middle half of the payload
  (`gale_rx.py:2579-2583`). ALC above 1 lowers gain 2 dB, floor -12 dB; three clean sends at 0 raise it 1 dB
  (`gale_rx.py:2388-2394,2588-2594`). At the floor with ALC still high it lowers radio-wide menu 037 DIG GAIN by one count and adds
  +6 dB to this waveform/channel's gain (`gale_rx.py:2589-2591`).
- Poll period `ALC_POLL_S = 0.5` s (`gale_rx.py:2395`). `payload_s` is the length of the whole played WAV, which includes
  gale-tx's default 0.2 s of silence before and after (`gale_key.py:2996`, `gale_tx.py:279-280`; `build_burst_110a` passes no `--lead-ms`
  or `--tail-ms`, `gale_rx.py:2615-2616`). The window is [P/4, 3P/4] with P = burst + 0.4 s, counted from the player start plus the card delay.
  For the 0.91 s bursts (WID 6-13 US) P = 1.31 s and the window is 0.33 to 0.98 s: 0.65 s wide, one or two samples at 0.5 s,
  and entirely inside the preamble (silence to 0.2 s, preamble 0.2 to 0.97 s). For the 1.2 to 1.4 s bursts the window still
  starts in the preamble and ends in the first data frames. Only the 8 to 11 s bursts are measured mostly on data. (Inference
  from section 7 durations and the constants; the sample phase and `start_up_s` are not known.)
- The one-count DIG GAIN step is assumed to be 6 dB by the constant at `gale_rx.py:2591`. I found no measurement of
  menu 037 step size in the files I read (`docs/m8-dummy-load.md`, `docs/yaesu-cat-undocumented.md:90,95-104`). NOT DETERMINABLE in the repo.
- Gangleri/FT-897D path: the learned gain rides in the gale-key order (`gale_rx.py:2529`, `gale_key.py:3188-3192`). Har/FT-857D path: through
  `--level-dbfs`. Same learned value either way.
- Interleaver family is not part of the key: US and L bursts (0.9 s and 11 s) share a gain.

DIG SHIFT (#131) and passband assumptions:

- `docs/m8-dummy-load.md:191`: assumes menu 038 USER-U and 039 DIG SHIFT 0 gives USB with the 1800 Hz carrier 1800 Hz above the dial.
  `:348` records 039 as 0.
- `docs/carrier-point-steps.md:13-27`: the plan to move 039 DIG SHIFT by +349.5 Hz (FT-897D) and +417 Hz (FT-857D) so the
  receive window centres on 1800 Hz. The agent changes nothing; the operator turns the knob. The file does not say whether
  the change was made. Whether it was: NOT DETERMINABLE in the repo files I read. Alex 2026-12-04 in that file: "The modem band stays to standard; the fix is in the radios."
- The band that plan and the verdict script use is `MODEM_BAND_HZ = (600, 3000)` (`tools/rx_passband.py:65-67,280-283`), labelled as the
  110A serial tone and 3G ALE band. Edges after centring (the file's own arithmetic): FT-897D 556.5-3043.5 Hz, FT-857D 714-2886 Hz.
- Measured radio response (repo's own):
  - FT-897D TX, DIG mode, both CFIL and the Collins filter, relative to 1800 Hz: -3.7 to -4.1 dB at 2400, -8.1 to -8.9 at 2600, -14.4 to -15.1 at 2700,
    -23.5 to -27.4 at 2800, -30 to -40 at 2900-3100 (`docs/m8-dummy-load.md`, table in "2400S passband analysis"); -3 dB near 2.3 kHz,
    -6 dB at 2512-2535 Hz.
  - FT-857D TX: -6 dB from 105 (end of sweep) to 2690 Hz, -20 dB at 2840 Hz (`docs/har-dev-host.md:155-190`).
  - FT-897D and FT-857D RX -6 dB edges 207-2694 and 297-2469 Hz (`docs/carrier-point-steps.md:24-27`).
- **The 110D band (180-3420 Hz, 99% power 400-3200 Hz) is never compared with these responses in the repo.** I searched
  `tools/`, `docs/`, `tests/` for 110D together with passband, occupied band, 3420, 3240. The only place that states the
  band is the modem repo's `docs/110d-appd.md:1646` ("The waveform occupies about 180-3420 Hz. A radio's SSB audio filter is narrower"),
  followed by a simulated Butterworth test with 300-2700 Hz, 300-3000 Hz, 300-3300 Hz and 200-3000 Hz filters, and a note "Not measured: ... a real radio's audio path"
  (`docs/110d-appd.md:1646-1690`). In that simulation 300-2700 Hz loses all four WID 12 files with no noise (EVM -23.7 dB against
  -53.9 dB), and WID 11 sits at -21.6 dB. `docs/harness.md:209-210` excludes the >3 kHz modes by citing #131.
  The measured radio TX band is narrower than the 300-3300 Hz case the simulation passed.

My arithmetic with the FT-897D (Collins path) TX magnitudes: above 2.3 kHz audio the burst holds 29% of its power. Weighted by the measured
response, the upper half of the burst keeps 46.6% of its power (a 3.3 dB loss), the whole burst loses 1.35 dB. That is a
power view only. The slope and group delay across 2.1 to 2.9 kHz are the ISI problem: the repo's own measurement shows group delay
rising +0.4 to +1.6 ms over 2.4 to 2.7 kHz and a pre-cursor of about 0.38 on 110A symbols (`docs/m8-dummy-load.md:193-197` and the group-delay row of the table at `:553-558`).

## 7. Burst length for the harness's payload

Payload: `apps/gale-web/e2e-roundtrip/payload-air.ts:24-29`: body = "PAYLOAD STEP " + mode + " " + n + " T" + tag; tag = 6 characters
(`payload-air.ts:31`). Mode is 3-4 characters (D0S ... D13L), n has 1-2 digits: **26 to 28 bytes**. The file's header comment states a plain
message goes on the air as its text alone (`payload-air.ts:6`), so I take 26-28 bytes sent as is. The cause text "its core holds the {mode} decode of the bytes
sent" is `tools/payload_modes_leg.py:131`; the wait is `RX_WAIT_MS = 180000` (`payload-air.ts:34`).

Input bits = 8 x bytes + 32 (EOM), blocks = ceil(bits / input bits per block). Symbols = preamble 1856 + (WID>=1: K for the
first probe) + blocks x frames x (U+K), or blocks x block-bits/2 x 32 for WID 0, plus 16 symbols of SRRC tails. Seconds = symbols / 2400.
Lead and tail of gale-tx (0.2 s each) are not included. Figures for 28 bytes (a 26-byte body gives the same except
three cells, listed after the table). The parentheses give the number of interleaver blocks.

| WID | US | S | M | L |
|---|---|---|---|---|
| 0 | - | 4.51 s (7) | 4.62 s (2) | 8.46 s (1) |
| 1 | 2.56 (11) | 2.72 (3) | 3.36 (1) | 11.04 (1) |
| 2 | 1.76 (6) | 2.08 (2) | 3.36 (1) | 11.04 (1) |
| 3 | 1.22 (4) | 1.22 (1) | 2.50 (1) | 7.62 (1) |
| 4 | 1.01 (2) | 1.22 (1) | 2.50 (1) | 7.62 (1) |
| 5 | 1.03 (2) | 1.27 (1) | 2.71 (1) | 8.47 (1) |
| 6-10, 13 | 0.91 (1) | 1.27 (1) | 2.71 (1) | 8.47 (1) |
| 11, 12 | 0.95 (1) | 1.43 (1) | 3.35 (1) | 11.03 (1) |

With a 26-byte body: WID 0 S 3.98 s (6 blocks), WID 1 US 2.40 s (10), WID 2 US 1.60 s (5); every other cell equal.
The longest burst is 11.04 s. Sanity check: WID 1 long is 256 x 96 = 24576 symbols = 10.24 s of data, the standard's
quoted maximum interleaver time (D.4).

Note: nearly all modes send one block; the long ones keep the transmitter on for a whole block even when the message is short
(zero fill, D.5.4.3). The preamble (0.77 s) is 85% of a 0.91 s burst.

## 8. Ranked candidate defects, non-conformances, limits

No non-conformance against Appendix D found in the transmitter or tables. Items are limits, risks and open readings.

### 1. Radio audio band cuts the upper 110D band (WIDs 1-13; worst 9-12)
- Where: waveform `X:231,238` (180-3420 Hz) against measured TX responses `docs/m8-dummy-load.md` ("2400S passband analysis"),
  `docs/har-dev-host.md:155-190`; no comparison in `tools/rx_passband.py:65-67`.
- Confidence: read from code and repo measurements for the band and the response; the decode consequence is inferred from the modem repo's own
  simulation (`docs/110d-appd.md:1646-1690`), not measured on a radio.
- Experiment (cloud worker, no radio): build the modem. Make the 55 3 kHz cases with `m110d_tx --rate 8000` and a 28-byte
  payload. Pass each through a zero-noise linear filter equal to the FT-897D Collins-path magnitude and group-delay table in
  `docs/m8-dummy-load.md`, then a second pass with the FT-857D TX curve from `docs/har-dev-host.md:176-185`. Decode with
  `m110d_rx`; record text pass and EVM per WID. Repeat at 30 dB SNR in 3 kHz. Expected if the risk is real: WID 11 and 12
  fail or show EVM near -22 dB, WID 8-10 degrade, WID 0-7 pass. Refuted if all 55 decode at EVM below -35 dB.

### 2. One gain per family serves all WIDs; level is set by peak, so mean power differs per WID
- Where: `tools/gale_rx.py:2391,2398-2400,2456-2469,2617-2618`, `tools/gale_tx.py:251`, `tools/gale_key.py:2995-2998`.
- Confidence: read from code. The size of the effect on air is inferred (needs the pulse-shaped PAPR).
- Experiment (cloud): run `gale-tx --waveform 110d --mode D<wid><S>` for WID 1-13 with one 28-byte payload at `--level-dbfs -6`.
  Compute peak, RMS and crest factor in dB for each 8 kHz WAV. Expected if real: RMS spread of several dB across WIDs
  (QAM lower than PSK). Then (needs radio, later): key WID 3, 7, 10 and 12 at the same learned gain and read ALC and the RSP2 power.

### 3. ALC measurement window falls in the preamble for short bursts, with one or two samples
- Where: `tools/gale_rx.py:2395` (0.5 s poll), `2579-2583` (middle half of `payload_s`), `gale_key.py:2996` (`payload_s` includes the 0.2 s lead and tail), burst lengths in section 7.
- Confidence: inferred (code plus section 7 arithmetic). Sample phase, card delay and the real `payload_s` in the logs are not known.
- Experiment (cloud, arithmetic and a replay): feed `AlcFeedback.finish` a synthetic meter at 0.5 s cadence over each
  burst length in section 7, with 0.2 s lead and tail, preamble 0.2 to 0.97 s and random sample phase. Count samples per window and how many
  lie in the preamble. Expected: for WID 6-13 US (P = 1.31 s) one or two samples, all in the preamble; for WID 1-5 US/S two to three, mixed.
  On the stations, read the `alc-feedback` log lines and `last_alc` per family and channel for D-modes of different lengths. If the learned gain
  never differs between a US and an L burst on one channel, the window is not seeing the data.

### 4. Default TLC N=4 (53 ms) and M=3; stations never change them
- Where: `X:49-50` defaults, `tools/gale_tx.py:170-171` (no `--tlc`, `--superframes`). Standard: TLC exists for radio and modem TGC and AGC settling
  (D.5.2.1.2); N is configurable 0-255, M up to 32. The standard's own BER test uses a 20-super-frame preamble (D.6.1).
- Confidence: inferred, low. Nothing in the repo shows a failure from this.
- Experiment (RF path, needs a radio): send WID 3 S and WID 10 S with N = 0, 4, 32, 64 and M = 3, 8 into the dummy load with the
  radios' AGC settings as deployed. Record far-end acquisition and first-frame EVM against N and M. Refuted if acquisition and
  EVM do not change with N and M.

### 5. Readings that only one other transmitter confirms
- Where: TLC and fixed-symbol PN alignment (`X:95-97`, `R:126-128`), 3 scrambler shifts for BPSK/QPSK (`X:173`), WID d2/d3
  (`X:84-91`), in-order fetch (`X:164`). The `docs/110d-appd.md:394-400` open question on file 56 and 57 symbol 9 is part of this.
- Confidence: read. The standard is silent or self-contradictory at these points.
- Experiment (cloud, no radio): a second worker, not shown the repo code, writes a plain Python modulator from the PDF only, with no
  decision made for the five open readings except by test. It prints the 8PSK symbol stream for the 55 cases and the five variants.
  Diff against `X:tx_symbols` output (dump with a one-line harness). Expected: identical symbols except the five readings, where the
  differing stretches map to exactly those items. Where a second independent set of recordings can be had, decode it.

### 6. Transmit symbol clock and sound-card rate
- Where: standard D.5.1 ("symbol rate accurate to within 10 ppm"; "generated by the modem"). The modem writes exact 20 samples/symbol at 48 kHz
  (`X:230`); the symbol clock on air is the card's DAC clock via `aplay` (`gale_key.py:1466`).
- Confidence: inferred, low. The repo's receivers fit a clock ratio and tolerate offsets (`docs/110d-appd.md` ppm matrix),
  so decode may not show it; the transmit clock itself is not measured anywhere I read.
- Experiment (RF path): key a WID 1 burst with 3 super-frames into the dummy load, capture on the RSP2 with its disciplined
  clock, and take the receiver's clock-ratio fit (`m110d_rx -v`). Report ppm for each station's SCU-17 or card. Refuted if the offset is under 10 ppm.

### Lower items
- 7. Unwindowed +-8 symbol SRRC truncation: out-of-band floor not known. Experiment: FFT of one long 48 kHz burst, level above 3420 Hz relative to in-band; compare with span 16 and 24.
- 8. `m110d_tx` default `peak 0.5`, then gale-tx rescales: two peak normalisations in series; each is exact; no clipping. No action.
- 9. Pulse-shaped PAPR per constellation: not determinable here (section 5). Experiment 2 gives it.
- 10. DIG GAIN one-count = 6 dB constant (`gale_rx.py:2591`) not measured in the repo files I read. Experiment: step 037 one count with the RSP2 on the dummy load, measure level change.
- 11. Stale comment `X:250-251` ("450-3150 Hz"): wrong, no effect on output. Not changed (review only).

## 9. Earlier account `docs/110d-appd-tx.md` against code and standard (read last)

Agree with the code on: the option list, defaults (M=3, N=4, peak 0.5, lead and tail 0), what is built and not built (K=9, EOT, other
bandwidths), the readings table (TLC restart/continuous, BPSK/QPSK 3 shifts, fixed PN alignment, bit order T1 then T2, boundary
probe position, 8 kHz via Blackman 241 taps cut-off 3600 Hz), the interop description (`interop.py` matches). I did not re-run the
quoted measurements (60/60, 42 s on 8 vCPU, min correlation 0.9896).

Disagreements:

1. `appd_tx.h:250-251` comment: "The signal occupies 450-3150 Hz". Code and standard give 180-3420 Hz (99% power 400-3200 Hz); the modem repo's own
   `docs/110d-appd.md:1646` says 180-3420. The doc file itself does not state the band.
2. The doc's claim "this checks each reading of the standard above against the other transmitter sample by sample" holds for the
   correlation level reached (min 0.9896), not for absolute level or exact spectrum; the correlation measure is level-blind.
3. `docs/110d-appd-tx.md:68` says level "is not in the standard". Correct. The doc does not say the station path rescales it twice and
   that the learned gain is shared across WIDs (section 6); that is outside the doc's scope.

No disagreement between the doc and the standard where the standard speaks. The doc's table of readings lists four of the five open points found in section 3.5; the WID-field
d2/d3 conflict (item 4 in 3.5) and the fetch order are not listed there.

## Not verified (explicit)

- The interop set and its README, the other transmitter's identity, and all quoted measured results (not in this worktree; not re-run).
- Pulse-shaped PAPR and the out-of-band floor of the truncated SRRC.
- Table D-XXVI to D-XXXVI (probes for other bandwidths), D-XXXVIII to D-XLVIII, D-LII to D-LXII: not used at 3 kHz, not read.
- Table D-XIX entries 128-255 and D-XX 160-255: compared equal, but 3 kHz never uses them.
- The 8 kHz path `tx_decimate6` is read only; the stations use 48 kHz.
- Fetch order paragraph: not found in the pages read.
- Whether 039 DIG SHIFT was changed on either radio; the present 037 value; the Har TX response beyond 2.8 kHz.
