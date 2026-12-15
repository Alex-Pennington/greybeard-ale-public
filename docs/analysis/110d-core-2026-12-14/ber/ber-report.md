# MIL-STD-188-110D Appendix D, 3 kHz: Table D-LXIV performance run of the greybeard-ale modem core

Workspace: worktree `110d-an-ber`, detached at saga/main `1fe719bc`. Modem source: `third_party/m110-modem/` at that commit,
built unchanged on a DigitalOcean on-demand host (c-32, 32 cores) through `do-compute`. No station recording was used.
Nothing was tuned or fixed. Every figure comes from a run whose raw JSON line is kept in `ber/results/raw/`.

## 1. What the standard requires (transcribed from MIL-STD-188-110D, check against the PDF)

Source: `third_party/m110-modem/docs/standards/MIL-STD-188-110D.pdf`, Appendix D paragraph D.6 (printed pages 240-243), Appendix E
(printed pages 246-252). Table D-LXIV is an image page (printed page 241, PDF page 246) with no text layer: its cells were read
from the page image. D.6.1 and D.6.2 text was read with `pdftotext -layout` and checked on the image.

**D.6.1** (printed p. 240): "The measured performance of the wideband waveform modes, using fixed-frequency operation and employing the
maximum interleaving period ("Long" interleaver) and a 20-superframe preamble, shall achieve coded BER of no more than 1.0E-5 under each of
the conditions listed in Table D-LXIV." "Poor Channel" is the ITU-R F.1487 Mid-Latitude-Disturbed channel. Refer to Appendix E for the simulator.

**Table D-LXIV** (printed p. 241), average SNR in dB for BER <= 1.0E-5, 3 kHz column. Waveform number = WID.

| WID | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 | 13 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| AWGN | -6 | -3 | 0 | 3 | 5 | 6 | 9 | 13 | 16 | 19 | 21 | 24 | 30 | 6 |
| Poor | -1 | 3 | 5 | 7 | 10 | 11 | 14 | 19 | 23 | 27 | 31 | none ("-") | none ("-") | 11 |

Table exceptions apply to other bandwidths only (9 kHz WID 0 and 3, 24 kHz WID 10, WID 4 not at 9 or 18 kHz); none applies at 3 kHz.
WID 13 is "available in 3 kHz only".

**Test conditions** (printed p. 241, under the table):
- "Performance shall be tested using a baseband HF simulator patterned after the Watterson Model in accordance with Appendix E."
- AWGN channel: "a single, non-fading path. Each condition shall be measured for at least 60 minutes."
- "Poor" channel: "two independent but equal average power Rayleigh fading paths, with a fixed 2 ms delay between paths, and with a fading
  (two sigma) bandwidth (BW) of 1 Hz. Each condition shall be measured for at least 5 hours."
- "To compute SNR, both signal and noise power shall be measured in the specified bandwidth." The specified bandwidth is the channel
  bandwidth, 3 kHz here (E.5.5: "the bandwidth of the waveform under test", with reference to the average power of the input signal).
- Required BER: 1.0E-5 for every cell. Interleaver: Long. Constraint length: the table does not state one. D.4.1 (Block 1, the 3 kHz
  subset, WID 0-13) requires constraint length 7 only. K = 7 was tested.
- Minimum test length: 60 minutes (AWGN), 5 hours (Poor). No error count is stated. Radio-embedded modems get +2 dB (+3 dB at 9600 bps and
  above); mismatched modems +1 dB. Not applicable here (baseband, one make).

**D.6.2** static multipath (printed pp. 241-242): BER of no more than 1.0E-5 at SNR 50 dB, Long interleaver, on the Table D-LXV channels, all paths
equal power. 3 kHz: WID 2 three paths (0.0, 3.0, 9.0 ms); WID 10 three paths (0.0, 2.0, 4.5 ms); WID 12 two paths (0.0, 1.5 ms).
"The test period for each test should be 10 minutes." "up to 3 opportunities are allowed per test to achieve a BER < 1e-5."

**D.6.3** acquisition performance: "Not yet standardized." Nothing to test.

**D.6.4** Doppler shift test (printed p. 243): "acquire and maintain synchronization ... for at least 5 minutes with a test signal having ... WID 10/Long
interleaver, 75 Hz frequency offset, 2 ms delay spread, a fading BW of 1 Hz, and an average SNR of 30 dB. The test shall be repeated with a -75 Hz
frequency offset. No BER test is required."

**D.6.5** Doppler sweep: "The AWGN BER test for WID 10 shall be repeated ... with a test signal having a frequency offset that continuously varies at a
rate of 3.5 Hz/s between the limits of -75 and +75 Hz, such that a plot of frequency offset vs. time describes a periodic "triangle" waveform having a
period of (300/3.5) seconds. Over a test duration of 1 hour, the modem shall achieve a BER of 1.0E-5 or less at an SNR of 24 dB." (Table D-LXIV
gives 21 dB for WID 10 AWGN without the sweep. D.6.5 states 24 dB. 24 dB was used.) The standard does not give the sweep start point.

**Appendix E simulator** (E.4.1, E.4.2, E.5.1 to E.5.5, E.7): Watterson two-path tap-delay-line model, two equal-power paths, independent Gaussian-
spectrum fading, Gaussian spectrum with standard deviation = half the fading bandwidth (E.5.4), tap gains at 32 times the fading bandwidth or more,
interpolated to at least the symbol rate; sample rate at least 4 times the symbol rate (9600 sps for 3 kHz); delay rounded to a sample; noise power set
to give the SNR in the waveform bandwidth with reference to the average input signal power (E.5.5); radio filters disabled (E.4.3). Validation
(E.7): SNR within 0.25 dB (non-fading, 20 minute averages), 0.5 dB (fading, 2 hour averages), Doppler spectrum within +-1.5 dB at -20 dB and +-2.0 dB at -30 dB
of the ideal Gaussian (Table E-I, 1 Hz spread, 3 hours recommended).

## 2. Method actually run

Tools, unchanged: `m110d_tx` (transmitter, every WID with all four interleavers), `m110d_chan` (Appendix E simulator), `m110d_rx` (receiver). Glue in
`ber/scripts/` (`burst.py`: one tx - chan - rx burst compared with its known random payload; `gen_jobs.py`, `driver.sh`, `drv2.sh`, `drv3.sh`: job lists and
parallel drivers; `aggregate.py`, `mkreport.py`: tables; `simcheck.py`: the simulator check). The repo's `ber.py` and `wid0_ber_fixture` were not used: the fixture
supports only WID 0, 1 and 10, and shares its waveform tables with the receiver. `m110d_tx` also shares them (docs/110d-appd-tx.md). Both are synthetic-loop
tests: the transmitter and receiver agree on the same table readings, so a mistake common to both is invisible here.

Every burst: 20-superframe preamble (`--superframes 20`), Long interleaver, 9600 samples per second, 0.5 s of silence either side, random payload (seeded), channel noise
seed = burst number, SNR in 3000 Hz against the input's average burst power (default of `m110d_chan`). Receiver run as `m110d_rx file.wav`, default options.
Errors are counted bit by bit against the transmitted payload. Counting rules:
- BER decoded = bit errors / bits compared (bits the receiver returned).
- BER folded = (bit errors + bits never returned + all bits of bursts that did not synchronise) / bits sent. This is the standard-method figure: a lost block is an error.
- A burst "fails to synchronise" when the receiver reports no acquisition, a bad WID checksum, or a different WID or interleaver. It "ends early" when it returns fewer payload bytes than sent.
- Verdict MEETS: folded BER <= 1e-5, no sync failure, no early end, at least 1e6 bits, and at least the standard's duration. Verdict FAILS: folded BER above 1e-5, or a sync failure or early end.
  INDICATIVE: any run that falls short of the standard's duration or the 1e6-bit resolution, stated in the cell.
- Margin: the SNR drop below the table value down to which every tested point (offsets -2 ... +3 dB) still has folded BER <= 1e-5.

## 3. Build and self-tests (on the host)

Build: `cmake -S . -B /scratch/build -DCMAKE_BUILD_TYPE=Release` then `cmake --build /scratch/build -j32`, exit 0 (`results/logs/build.log`).
- `m110d_rx --selftest`: `selftest_mismatches=0`, exit 0.
- `m110d_chan --selftest`: `selftest: PASS`, exit 0 (all lines in `results/logs/selftests.log`).
- `ctest -j8` (once, `results/logs/ctest.log`): 46 of 61 passed, 15 failed (`ctest_rc=8`). All 15 are Appendix A / 110A tests that read the MS-DMT reference
  recordings in `release/examples/refrence_pcm`, a directory that is not in the staged tree ("missing reference ..." / "no-ref" in their output): test_preamble_countdown,
  test_mode_detect, test_decode_quality, iq_frontend_vs_scipy and eleven `iq_*` sweeps. None touches Appendix D. Not investigated further.

## 4. Simulator check (step 4)

Method, on the host, with `ber/scripts/simcheck.py`; raw output in `results/sim/` and `results/logs/`.

**AWGN calibration (E.5.5, E.7.2).** A 25-minute WID 7 Long burst (1510 s, over the 20-minute minimum) went through `m110d_chan --preset awgn --seed 3 --snr X`.
The output was fitted to the input (least squares gain), the residual taken as noise, and its power scaled from 0 .. 4800 Hz to 3000 Hz. Signal power is the burst power
over the active span (0.5 s of lead and tail silence excluded; `m110d_chan` reports the same span 0.500-1510.660 s).

| SNR set dB | measured in 3000 Hz (residual power x 3000/4800) | measured by integrating the Welch PSD over 0-3000 Hz | over 300-3300 Hz |
|---|---|---|---|
| -6 | -5.986 | -5.983 | -5.984 |
| 0 | 0.008 | 0.011 | 0.011 |
| 10 | 10.004 | 10.007 | 10.007 |
| 30 | 30.003 | 30.006 | 30.005 |

Largest error 0.014 dB; E.7.2 allows 0.25 dB. Noise PSD flatness (Welch, 8192-point, 100-4700 Hz): max minus min 0.53 dB (E.5.3 allows +-1 dB). RESULT: calibrated.

**Poor channel (E.4.1, E.5.4, E.7.3, E.7.4).** A 3 hour signal of four simultaneous tones at 1010.5, 1263.2, 1515.8 and 1768.4 Hz (9600*k/38 Hz, k = 4..7) went through
`--preset poor --seed 7` (no noise). With the 19-sample delay (2 ms is 19.2 samples; E.5.2 rounds to 19, 1.979 ms) the second path's phase at these tones is 4 pi ... 7 pi, so
the sum and difference of the demodulated tone amplitudes separate path 0 from path 1. Demodulation: 38-sample boxcar, which nulls every tone spacing and every image.
(A first version used a 96-sample boxcar that leaked between tones; its output is kept as `fading_poor_boxcar96_superseded.json` and not used.)

| Quantity | Specified | Measured (3 h) |
|---|---|---|
| Path 0 mean power | 0.5 | 0.4949 |
| Path 1 mean power | 0.5 | 0.4964 |
| Path power ratio | 0 dB (equal) | -0.013 dB |
| Total power gain | 0 dB (E.5.4: total gain 1.0) | -0.038 dB |
| Fading (two sigma) bandwidth, path 0 / path 1 | 1.0 Hz (sigma 0.5 Hz, E.5.4) | 1.005 / 1.005 Hz (sigma 0.5025 / 0.5027) |
| Path amplitude statistics | Rayleigh: P(power < -10 dB) 0.0952, P(< -20 dB) 0.00995 | path 0: 0.0951, 0.01005; path 1: 0.0951, 0.0101 |
| Independence of the two paths | independent | complex correlation 0.0057 |
| Delay | 2 ms | 19 samples = 1.979 ms (E.5.2 rounding) |
| Table E-I at -20 dB (ideal Gaussian, 1 Hz) | +-1.5 dB | +0.19 dB (path 0), +0.27 dB (path 1) |
| Table E-I at -30 dB | +-2.0 dB | +0.75 dB (path 0), +0.67 dB (path 1) |

Spectrum (dB relative to the centre) at 0.5 / 1.0 / 1.5 / 2.0 Hz: -1.66 / -8.44 / -19.42 / -33.53 (path 0); the ideal Gaussian with sigma 0.5 Hz gives -2.17 / -8.69 / -19.5 / -34.7.
The SNR reference is the input signal power (E.5.5) and the mean fading output power is within 0.04 dB of it, so the 0.5 dB allowance of E.7.3 holds.
Source review (`src/channel/appe_channel.h`): tap filter Gaussian with sigma = d/2 truncated at 1% (E.5.4); tap rate 128 x d (at least 32 x d); cubic interpolation to the
sample rate; sample rate 9600 (4 x 2400); radio filters off unless `--bandpass` is given (E.4.3). RESULT: the simulator meets Appendix E on every figure measured.
Not measured separately: E.7.1 frequency response (the simulator has no filter in these runs), SNR with fading at 10 Hz spread.
The F.1487 Recommendation itself is not in the repo; the Poor channel is the one D.6.1 defines (two equal paths, 2 ms, 1 Hz two-sigma).

## 5. Summary of results

- Table D-LXIV, AWGN, Long, K=7, 3 kHz: every WID 0-13 MEETS 1e-5 at the table SNR (60 minutes or more per cell; WID 0 12 h, WID 1 2 h, bits in the table below).
  Margin below the table SNR: 1 to 5 dB (section 6; WID 0, 1, 3, 4, 6, 8, 9, 11, 12 rest partly on INDICATIVE 10-minute points).
- Table D-LXIV, Poor: WID 0, 1 and 10 MEET (one continuous 5 h burst each, plus five 1 h bursts). WID 2, 3, 4, 5, 6, 7, 8, 9 and 13 FAIL: the receiver loses lock or ends early in
  every 1 h burst at the table SNR, and still does at +3 dB and +10 dB. The first error comes at the same time into the burst at +0, +3 and +10 dB, so the cause is the fade realisation, not SNR margin.
  WID 11 and 12 have no Poor requirement.
- D.6.2 static: WID 2, 10, 12 MEET on all 3 opportunities. D.6.4: WID 10 holds sync on all 10 seeds at both +75 and -75 Hz. D.6.5: FAILS (BER 0.5 or no sync, every run).
- Other interleavers (Ultra-short, Short, Medium), AWGN at table SNR and +3 dB: all 82 cells within 1e-5, INDICATIVE (3 bursts of 300 s).

## 6. Result tables

Bits shown are the bits actually tested. Every cell that ran short of the standard's duration or of 1e6 bits is marked INDICATIVE in its verdict.

#### Table D-LXIV, AWGN, Long interleaver, K=7 (D.6.1: 60 minutes per condition)

| WID | table SNR dB | bursts | signal h | bits | errors | missing bits | sync fail | early end | BER decoded | BER folded | requirement | verdict | margin |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 0 | -6 | 12 | 12.00 | 3240000 | 0 | 0 | 0 | 0 | 0 | 0 | 1e-5 | MEETS | margin: 2 dB (BER within 1e-5 down to table -2 dB), lowest SNR tested |
| 1 | -3 | 2 | 2.00 | 1080000 | 0 | 0 | 0 | 0 | 0 | 0 | 1e-5 | MEETS | margin: 2 dB (BER within 1e-5 down to table -2 dB), lowest SNR tested |
| 2 | 0 | 1 | 1.00 | 1080000 | 0 | 0 | 0 | 0 | 0 | 0 | 1e-5 | MEETS | margin: 2 dB (BER within 1e-5 down to table -2 dB), lowest SNR tested |
| 3 | 3 | 1 | 1.00 | 2160000 | 0 | 0 | 0 | 0 | 0 | 0 | 1e-5 | MEETS | margin: 2 dB (BER within 1e-5 down to table -2 dB), lowest SNR tested |
| 4 | 5 | 1 | 1.00 | 4320000 | 0 | 0 | 0 | 0 | 0 | 0 | 1e-5 | MEETS | margin: 2 dB (BER within 1e-5 down to table -2 dB), lowest SNR tested |
| 5 | 6 | 1 | 1.00 | 5760000 | 0 | 0 | 0 | 0 | 0 | 0 | 1e-5 | MEETS | margin: 2 dB (BER within 1e-5 down to table -2 dB), lowest SNR tested |
| 6 | 9 | 1 | 1.00 | 11520000 | 0 | 0 | 0 | 0 | 0 | 0 | 1e-5 | MEETS | margin: 2 dB (BER within 1e-5 down to table -2 dB), lowest SNR tested |
| 7 | 13 | 1 | 1.00 | 17280000 | 0 | 0 | 0 | 0 | 0 | 0 | 1e-5 | MEETS | margin: 2 dB (BER within 1e-5 down to table -2 dB), lowest SNR tested |
| 8 | 16 | 1 | 1.00 | 23040000 | 0 | 0 | 0 | 0 | 0 | 0 | 1e-5 | MEETS | margin: 2 dB (BER within 1e-5 down to table -2 dB), lowest SNR tested |
| 9 | 19 | 1 | 1.00 | 28800000 | 0 | 0 | 0 | 0 | 0 | 0 | 1e-5 | MEETS | margin: 2 dB (BER within 1e-5 down to table -2 dB), lowest SNR tested |
| 10 | 21 | 1 | 1.00 | 34560000 | 0 | 0 | 0 | 0 | 0 | 0 | 1e-5 | MEETS | margin: 2 dB (BER within 1e-5 down to table -2 dB), lowest SNR tested |
| 11 | 24 | 1 | 1.00 | 43200000 | 0 | 0 | 0 | 0 | 0 | 0 | 1e-5 | MEETS | margin: 2 dB (BER within 1e-5 down to table -2 dB), lowest SNR tested |
| 12 | 30 | 1 | 1.00 | 57600000 | 0 | 0 | 0 | 0 | 0 | 0 | 1e-5 | MEETS | margin: 2 dB (BER within 1e-5 down to table -2 dB), lowest SNR tested |
| 13 | 6 | 1 | 1.00 | 8640000 | 0 | 0 | 0 | 0 | 0 | 0 | 1e-5 | MEETS | margin: 1 dB (BER within 1e-5 down to table -1 dB) |

BER (folded) against SNR offset from the table value, per WID (n = bursts at that point):

| WID | -2 dB | -1 dB | +0 dB | +1 dB | +2 dB | +3 dB |
|---|---|---|---|---|---|---|
| 0 | 0 (n=12) | 0 (n=12) | 0 (n=12) | 0 (n=4) | 0 (n=1) | 0 (n=1) |
| 1 | 0 (n=1) | 0 (n=1) | 0 (n=2) | 0 (n=1) | 0 (n=1) | 0 (n=1) |
| 2 | 2.78e-06 (n=1) | 0 (n=1) | 0 (n=1) | 0 (n=1) | 0 (n=1) | 0 (n=1) |
| 3 | 0 (n=1) | 0 (n=1) | 0 (n=1) | 0 (n=1) | 0 (n=1) | 0 (n=1) |
| 4 | 4.63e-07 (n=1) | 0 (n=1) | 0 (n=1) | 0 (n=1) | 0 (n=1) | 0 (n=1) |
| 5 | 0 (n=1) | 0 (n=1) | 0 (n=1) | 0 (n=1) | 0 (n=1) | 0 (n=1) |
| 6 | 1.56e-06 (n=1) | 0 (n=1) | 0 (n=1) | 0 (n=1) | 0 (n=1) | 0 (n=1) |
| 7 | 1.79e-06 (n=1) | 0 (n=1) | 0 (n=1) | 0 (n=1) | 0 (n=1) | 0 (n=1) |
| 8 | 3.04e-07 (n=1) | 0 (n=1) | 0 (n=1) | 0 (n=1) | 0 (n=1) | 0 (n=1) |
| 9 | 0 (n=1) | 0 (n=1) | 0 (n=1) | 0 (n=1) | 0 (n=1) | 0 (n=1) |
| 10 | 1.01e-06 (n=1) | 2.03e-07 (n=1) | 0 (n=1) | 0 (n=1) | 0 (n=1) | 0 (n=1) |
| 11 | 0 (n=1) | 0 (n=1) | 0 (n=1) | 0 (n=1) | 0 (n=1) | 0 (n=1) |
| 12 | 0 (n=1) | 0 (n=1) | 0 (n=1) | 0 (n=1) | 0 (n=1) | 0 (n=1) |
| 13 | 1.06e-05 (n=1) | 3.47e-07 (n=1) | 0 (n=1) | 0 (n=1) | 0 (n=1) | 0 (n=1) |

#### Table D-LXIV, Poor channel, Long interleaver, K=7 (D.6.1: 5 hours per condition)

| WID | table SNR dB | bursts | signal h | bits | errors | missing bits | sync fail | early end | BER decoded | BER folded | requirement | verdict | margin |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 0 | -1 | 5 | 5.00 | 1350000 | 0 | 0 | 0 | 0 | 0 | 0 | 1e-5 | MEETS (1 h bursts and one continuous 5 h burst, see below) | margin: 2 dB (BER within 1e-5 down to table -2 dB) |
| 1 | 3 | 5 | 5.00 | 2700000 | 0 | 0 | 0 | 0 | 0 | 0 | 1e-5 | MEETS (1 h bursts and one continuous 5 h burst, see below) | margin: 1 dB (BER within 1e-5 down to table -1 dB) |
| 2 | 5 | 5 | 5.00 | 5400000 | 2140 | 5215680 | 0 | 5 | 1.16e-02 | 9.66e-01 | 1e-5 | FAILS (in 1 h bursts; no continuous 5 h run made) | margin: fails at every tested SNR up to +10 dB |
| 3 | 7 | 5 | 5.00 | 10800000 | 360399 | 9673600 | 0 | 5 | 3.20e-01 | 9.29e-01 | 1e-5 | FAILS (in 1 h bursts; no continuous 5 h run made) | margin: fails at every tested SNR up to +10 dB |
| 4 | 10 | 5 | 5.00 | 21600000 | 1336590 | 17364736 | 0 | 5 | 3.16e-01 | 8.66e-01 | 1e-5 | FAILS (in 1 h bursts; no continuous 5 h run made) | margin: fails at every tested SNR up to +10 dB |
| 5 | 11 | 5 | 5.00 | 28800000 | 1155550 | 25138176 | 0 | 5 | 3.16e-01 | 9.13e-01 | 1e-5 | FAILS (in 1 h bursts; no continuous 5 h run made) | margin: fails at every tested SNR up to +10 dB |
| 6 | 14 | 2 | 2.00 | 23040000 | 2160670 | 13676544 | 0 | 2 | 2.31e-01 | 6.87e-01 | 1e-5 | FAILS (in 1 h bursts; no continuous 5 h run made) | margin: fails at every tested SNR up to +10 dB |
| 7 | 19 | 2 | 2.00 | 34560000 | 10979742 | 10450944 | 0 | 2 | 4.55e-01 | 6.20e-01 | 1e-5 | FAILS (in 1 h bursts; no continuous 5 h run made) | margin: fails at every tested SNR up to +10 dB |
| 8 | 23 | 2 | 2.00 | 46080000 | 13294469 | 0 | 0 | 0 | 2.89e-01 | 2.89e-01 | 1e-5 | FAILS (in 1 h bursts; no continuous 5 h run made) | margin: fails at every tested SNR up to +10 dB |
| 9 | 27 | 2 | 2.00 | 57600000 | 15422218 | 9016320 | 0 | 1 | 3.17e-01 | 4.24e-01 | 1e-5 | FAILS (in 1 h bursts; no continuous 5 h run made) | margin: fails at every tested SNR up to +10 dB |
| 10 | 31 | 5 | 5.00 | 172800000 | 1080 | 0 | 0 | 0 | 6.25e-06 | 6.25e-06 | 1e-5 | MEETS (1 h bursts and one continuous 5 h burst, see below) | margin: 0 dB (BER within 1e-5 down to table +0 dB) |
| 13 | 11 | 2 | 2.00 | 17280000 | 1751231 | 12026880 | 0 | 2 | 3.33e-01 | 7.97e-01 | 1e-5 | FAILS (in 1 h bursts; no continuous 5 h run made) | margin: fails at every tested SNR up to +10 dB |
| 11, 12 | none | | | | | | | | | | | no Poor requirement in Table D-LXIV ("-") | |

BER (folded) against SNR offset from the table value, per WID (n = bursts at that point):

| WID | -6 dB | -5 dB | -4 dB | -3 dB | -2 dB | -1 dB | +0 dB | +1 dB | +2 dB | +3 dB | +10 dB |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 0 | 5.14e-01 (n=1) | 1.87e-03 (n=1) | 8.15e-05 (n=1) | 2.96e-05 (n=1) | 0 (n=1) | 0 (n=1) | 0 (n=5) | 0 (n=1) | 0 (n=1) | 0 (n=1) |  |
| 1 |  |  |  |  | 5.10e-02 (n=3) | 0 (n=3) | 0 (n=5) | 0 (n=1) | 0 (n=1) | 0 (n=1) |  |
| 2 |  |  |  |  |  |  | 9.66e-01 (n=5) |  |  | 9.90e-01 (n=1) | 9.47e-01 (n=1) |
| 3 |  |  |  |  |  |  | 9.29e-01 (n=5) |  |  | 9.76e-01 (n=1) | 2.97e-01 (n=1) |
| 4 |  |  |  |  |  |  | 8.66e-01 (n=5) |  |  | 9.39e-01 (n=1) | 9.12e-01 (n=1) |
| 5 |  |  |  |  |  |  | 9.13e-01 (n=5) |  |  | 6.81e-01 (n=1) | 2.73e-01 (n=1) |
| 6 |  |  |  |  |  |  | 6.87e-01 (n=2) |  |  | 4.52e-01 (n=1) | 5.60e-01 (n=1) |
| 7 |  |  |  |  |  |  | 6.20e-01 (n=2) |  |  | 8.10e-01 (n=1) | 6.26e-01 (n=1) |
| 8 |  |  |  |  |  |  | 2.89e-01 (n=2) |  |  | 3.45e-01 (n=1) | 3.63e-01 (n=1) |
| 9 |  |  |  |  |  |  | 4.24e-01 (n=2) |  |  | 3.69e-01 (n=1) | 3.40e-01 (n=1) |
| 10 |  |  |  |  | 1.86e-05 (n=3) | 1.04e-05 (n=3) | 6.25e-06 (n=5) | 3.04e-06 (n=1) | 6.66e-07 (n=1) | 4.92e-07 (n=1) |  |
| 13 |  |  |  |  |  |  | 7.97e-01 (n=2) |  |  | 8.20e-01 (n=1) | 3.91e-01 (n=1) |

#### D.6.2 static multipath, 50 dB, 10 minutes, up to 3 opportunities, Long interleaver

| WID | channel | opportunity (seed) | bits | errors | missing | sync fail | BER | passes (<1e-5) |
|---|---|---|---|---|---|---|---|---|
| 2 | static-wid2 | 1 | 180000 | 0 | 0 | 0 | 0 | yes |
| 2 | static-wid2 | 2 | 180000 | 0 | 0 | 0 | 0 | yes |
| 2 | static-wid2 | 3 | 180000 | 0 | 0 | 0 | 0 | yes |
| 10 | static-wid10 | 1 | 5760000 | 0 | 0 | 0 | 0 | yes |
| 10 | static-wid10 | 2 | 5760000 | 0 | 0 | 0 | 0 | yes |
| 10 | static-wid10 | 3 | 5760000 | 0 | 0 | 0 | 0 | yes |
| 12 | static-wid12 | 1 | 9600000 | 0 | 0 | 0 | 0 | yes |
| 12 | static-wid12 | 2 | 9600000 | 0 | 0 | 0 | 0 | yes |
| 12 | static-wid12 | 3 | 9600000 | 0 | 0 | 0 | 0 | yes |

#### D.6.4 Doppler shift test: WID 10 Long, 2 ms, 1 Hz fading, 30 dB, +-75 Hz; hold sync 5 minutes (600 s sent)

| offset Hz | seeds | held sync for all 600 s (no early end, BER < 0.05) | lost sync / ended early | bursts with any bit error | BER over all seeds (not required) | verdict |
|---|---|---|---|---|---|---|
| -75 | 10 | 10 | 0 | 10 | 9.50e-06 | MEETS |
| 75 | 10 | 10 | 0 | 9 | 8.75e-06 | MEETS |

#### D.6.5 Doppler sweep: WID 10 Long, AWGN 24 dB, triangle +-75 Hz at 3.5 Hz/s, 1 hour

| sweep start Hz (rising) | seed | bits | errors | missing | sync fail | BER folded | verdict |
|---|---|---|---|---|---|---|---|
| -75 | 1 | 34560000 | 17281574 | 0 | 0 | 5.00e-01 | FAILS |
| -75 | 2 | 34560000 | 17251798 | 55296 | 0 | 5.01e-01 | FAILS |
| 0 | 1 | 34560000 | 17278731 | 0 | 0 | 5.00e-01 | FAILS |
| 0 | 2 | 34560000 | 0 | 34560000 | 1 | 1.00e+00 | FAILS |
| 37.5 | 1 | 34560000 | 17286759 | 0 | 0 | 5.00e-01 | FAILS |
| 37.5 | 2 | 34560000 | 17278744 | 0 | 0 | 5.00e-01 | FAILS |

#### Other interleavers, AWGN, 300 s bursts, 3 bursts per cell, INDICATIVE

| WID | interleaver | SNR offset | SNR dB | bursts | bits | errors | missing | sync fail | early end | BER folded | indicative verdict |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 0 | s | +0 dB | -6.0 | 3 | 67488 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 0 | s | +3 dB | -3.0 | 3 | 67488 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 0 | m | +0 dB | -6.0 | 3 | 67488 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 0 | m | +3 dB | -3.0 | 3 | 67488 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 1 | us | +0 dB | -3.0 | 3 | 135000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 1 | us | +3 dB | 0.0 | 3 | 135000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 1 | s | +0 dB | -3.0 | 3 | 135000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 1 | s | +3 dB | 0.0 | 3 | 135000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 1 | m | +0 dB | -3.0 | 3 | 135000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 1 | m | +3 dB | 0.0 | 3 | 135000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 2 | us | +0 dB | 0.0 | 3 | 270000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 2 | us | +3 dB | 3.0 | 3 | 270000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 2 | s | +0 dB | 0.0 | 3 | 270000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 2 | s | +3 dB | 3.0 | 3 | 270000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 2 | m | +0 dB | 0.0 | 3 | 270000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 2 | m | +3 dB | 3.0 | 3 | 270000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 3 | us | +0 dB | 3.0 | 3 | 540000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 3 | us | +3 dB | 6.0 | 3 | 540000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 3 | s | +0 dB | 3.0 | 3 | 540000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 3 | s | +3 dB | 6.0 | 3 | 540000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 3 | m | +0 dB | 3.0 | 3 | 540000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 3 | m | +3 dB | 6.0 | 3 | 540000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 4 | us | +0 dB | 5.0 | 3 | 1080000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 4 | us | +3 dB | 8.0 | 3 | 1080000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 4 | s | +0 dB | 5.0 | 3 | 1080000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 4 | s | +3 dB | 8.0 | 3 | 1080000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 4 | m | +0 dB | 5.0 | 3 | 1080000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 4 | m | +3 dB | 8.0 | 3 | 1080000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 5 | us | +0 dB | 6.0 | 3 | 1440000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 5 | us | +3 dB | 9.0 | 3 | 1440000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 5 | s | +0 dB | 6.0 | 3 | 1440000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 5 | s | +3 dB | 9.0 | 3 | 1440000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 5 | m | +0 dB | 6.0 | 3 | 1440000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 5 | m | +3 dB | 9.0 | 3 | 1440000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 6 | us | +0 dB | 9.0 | 3 | 2880000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 6 | us | +3 dB | 12.0 | 3 | 2880000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 6 | s | +0 dB | 9.0 | 3 | 2880000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 6 | s | +3 dB | 12.0 | 3 | 2880000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 6 | m | +0 dB | 9.0 | 3 | 2880000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 6 | m | +3 dB | 12.0 | 3 | 2880000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 7 | us | +0 dB | 13.0 | 3 | 4320000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 7 | us | +3 dB | 16.0 | 3 | 4320000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 7 | s | +0 dB | 13.0 | 3 | 4320000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 7 | s | +3 dB | 16.0 | 3 | 4320000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 7 | m | +0 dB | 13.0 | 3 | 4320000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 7 | m | +3 dB | 16.0 | 3 | 4320000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 8 | us | +0 dB | 16.0 | 3 | 5760000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 8 | us | +3 dB | 19.0 | 3 | 5760000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 8 | s | +0 dB | 16.0 | 3 | 5760000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 8 | s | +3 dB | 19.0 | 3 | 5760000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 8 | m | +0 dB | 16.0 | 3 | 5760000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 8 | m | +3 dB | 19.0 | 3 | 5760000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 9 | us | +0 dB | 19.0 | 3 | 7200000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 9 | us | +3 dB | 22.0 | 3 | 7200000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 9 | s | +0 dB | 19.0 | 3 | 7200000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 9 | s | +3 dB | 22.0 | 3 | 7200000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 9 | m | +0 dB | 19.0 | 3 | 7200000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 9 | m | +3 dB | 22.0 | 3 | 7200000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 10 | us | +0 dB | 21.0 | 3 | 8640000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 10 | us | +3 dB | 24.0 | 3 | 8640000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 10 | s | +0 dB | 21.0 | 3 | 8640000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 10 | s | +3 dB | 24.0 | 3 | 8640000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 10 | m | +0 dB | 21.0 | 3 | 8640000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 10 | m | +3 dB | 24.0 | 3 | 8640000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 11 | us | +0 dB | 24.0 | 3 | 10800000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 11 | us | +3 dB | 27.0 | 3 | 10800000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 11 | s | +0 dB | 24.0 | 3 | 10800000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 11 | s | +3 dB | 27.0 | 3 | 10800000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 11 | m | +0 dB | 24.0 | 3 | 10800000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 11 | m | +3 dB | 27.0 | 3 | 10800000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 12 | us | +0 dB | 30.0 | 3 | 14400000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 12 | us | +3 dB | 33.0 | 3 | 14400000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 12 | s | +0 dB | 30.0 | 3 | 14400000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 12 | s | +3 dB | 33.0 | 3 | 14400000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 12 | m | +0 dB | 30.0 | 3 | 14400000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 12 | m | +3 dB | 33.0 | 3 | 14400000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 13 | us | +0 dB | 6.0 | 3 | 2160000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 13 | us | +3 dB | 9.0 | 3 | 2160000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 13 | s | +0 dB | 6.0 | 3 | 2160000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 13 | s | +3 dB | 9.0 | 3 | 2160000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 13 | m | +0 dB | 6.0 | 3 | 2160000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |
| 13 | m | +3 dB | 9.0 | 3 | 2160000 | 0 | 0 | 0 | 0 | 0 | INDICATIVE: within limit |

#### AWGN BER against SNR offset from the table value, 1 h points and 10-minute extension points (marked *, INDICATIVE: 10 min of signal, bits per cell in brackets)

| WID | -8 dB | -6 dB | -5 dB | -4 dB | -3 dB | -2 dB | -1 dB | +0 dB | +1 dB | +2 dB | +3 dB |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 0 | 1.00e+00* (4.5e+04) | 2.49e-03* (4.5e+04) | 0* (4.5e+04) | 0* (4.5e+04) | 0* (4.5e+04) | 0 (3.2e+06) | 0 (3.2e+06) | 0 (3.2e+06) | 0 (1.1e+06) | 0 (2.7e+05) | 0 (2.7e+05) |
| 1 | 1.00e+00* (9.0e+04) | 1.00e+00* (9.0e+04) | 1.15e-02* (9.0e+04) | 6.44e-04* (9.0e+04) | 0* (9.0e+04) | 0 (5.4e+05) | 0 (5.4e+05) | 0 (1.1e+06) | 0 (5.4e+05) | 0 (5.4e+05) | 0 (5.4e+05) |
| 2 | 7.68e-01* (1.8e+05) | 5.48e-02* (1.8e+05) | 8.83e-03* (1.8e+05) | 7.44e-04* (1.8e+05) | 4.44e-05* (1.8e+05) | 2.78e-06 (1.1e+06) | 0 (1.1e+06) | 0 (1.1e+06) | 0 (1.1e+06) | 0 (1.1e+06) | 0 (1.1e+06) |
| 3 | 9.74e-02* (3.6e+05) | 1.42e-03* (3.6e+05) | 1.06e-04* (3.6e+05) | 3.61e-05* (3.6e+05) | 0* (3.6e+05) | 0 (2.2e+06) | 0 (2.2e+06) | 0 (2.2e+06) | 0 (2.2e+06) | 0 (2.2e+06) | 0 (2.2e+06) |
| 4 | 3.47e-01* (7.2e+05) | 4.34e-02* (7.2e+05) | 4.24e-03* (7.2e+05) | 9.44e-05* (7.2e+05) | 8.33e-06* (7.2e+05) | 4.63e-07 (4.3e+06) | 0 (4.3e+06) | 0 (4.3e+06) | 0 (4.3e+06) | 0 (4.3e+06) | 0 (4.3e+06) |
| 5 | 3.65e-01* (9.6e+05) | 4.40e-02* (9.6e+05) | 3.58e-03* (9.6e+05) | 1.58e-04* (9.6e+05) | 1.04e-05* (9.6e+05) | 0 (5.8e+06) | 0 (5.8e+06) | 0 (5.8e+06) | 0 (5.8e+06) | 0 (5.8e+06) | 0 (5.8e+06) |
| 6 | 3.71e-01* (1.9e+06) | 4.69e-02* (1.9e+06) | 4.74e-03* (1.9e+06) | 1.73e-04* (1.9e+06) | 7.81e-06* (1.9e+06) | 1.56e-06 (1.2e+07) | 0 (1.2e+07) | 0 (1.2e+07) | 0 (1.2e+07) | 0 (1.2e+07) | 0 (1.2e+07) |
| 7 | 3.17e-01* (2.9e+06) | 4.44e-02* (2.9e+06) | 6.25e-03* (2.9e+06) | 6.31e-04* (2.9e+06) | 4.58e-05* (2.9e+06) | 1.79e-06 (1.7e+07) | 0 (1.7e+07) | 0 (1.7e+07) | 0 (1.7e+07) | 0 (1.7e+07) | 0 (1.7e+07) |
| 8 | 2.38e-01* (3.8e+06) | 1.51e-02* (3.8e+06) | 1.41e-03* (3.8e+06) | 1.28e-04* (3.8e+06) | 8.07e-06* (3.8e+06) | 3.04e-07 (2.3e+07) | 0 (2.3e+07) | 0 (2.3e+07) | 0 (2.3e+07) | 0 (2.3e+07) | 0 (2.3e+07) |
| 9 | 1.79e-01* (4.8e+06) | 8.16e-03* (4.8e+06) | 8.12e-04* (4.8e+06) | 4.52e-05* (4.8e+06) | 0* (4.8e+06) | 0 (2.9e+07) | 0 (2.9e+07) | 0 (2.9e+07) | 0 (2.9e+07) | 0 (2.9e+07) | 0 (2.9e+07) |
| 10 | 2.40e-01* (5.8e+06) | 2.45e-02* (5.8e+06) | 3.28e-03* (5.8e+06) | 2.84e-04* (5.8e+06) | 2.34e-05* (5.8e+06) | 1.01e-06 (3.5e+07) | 2.03e-07 (3.5e+07) | 0 (3.5e+07) | 0 (3.5e+07) | 0 (3.5e+07) | 0 (3.5e+07) |
| 11 | 2.64e-01* (7.2e+06) | 1.44e-02* (7.2e+06) | 1.13e-03* (7.2e+06) | 6.74e-05* (7.2e+06) | 2.92e-06* (7.2e+06) | 0 (4.3e+07) | 0 (4.3e+07) | 0 (4.3e+07) | 0 (4.3e+07) | 0 (4.3e+07) | 0 (4.3e+07) |
| 12 | 1.47e-01* (9.6e+06) | 4.31e-03* (9.6e+06) | 3.51e-04* (9.6e+06) | 2.67e-05* (9.6e+06) | 1.77e-06* (9.6e+06) | 0 (5.8e+07) | 0 (5.8e+07) | 0 (5.8e+07) | 0 (5.8e+07) | 0 (5.8e+07) | 0 (5.8e+07) |
| 13 | 4.14e-01* (1.4e+06) | 1.40e-01* (1.4e+06) | 3.22e-02* (1.4e+06) | 3.88e-03* (1.4e+06) | 2.92e-04* (1.4e+06) | 1.06e-05 (8.6e+06) | 3.47e-07 (8.6e+06) | 0 (8.6e+06) | 0 (8.6e+06) | 0 (8.6e+06) | 0 (8.6e+06) |

#### AWGN margin below the Table D-LXIV SNR (lowest tested offset with every point from there up to +3 dB at or below 1e-5; * = rests on a 10-minute or under-1e6-bit point, INDICATIVE)

| WID | margin dB | lowest passing point: BER (bits) | next lower point: BER (bits) |
|---|---|---|---|
| 0 | 5* | 0 (4.5e+04) | 2.49e-03 (4.5e+04) at -6 dB |
| 1 | 3* | 0 (9.0e+04) | 6.44e-04 (9.0e+04) at -4 dB |
| 2 | 2 | 2.78e-06 (1.1e+06) | 4.44e-05 (1.8e+05) at -3 dB |
| 3 | 3* | 0 (3.6e+05) | 3.61e-05 (3.6e+05) at -4 dB |
| 4 | 3* | 8.33e-06 (7.2e+05) | 9.44e-05 (7.2e+05) at -4 dB |
| 5 | 2 | 0 (5.8e+06) | 1.04e-05 (9.6e+05) at -3 dB |
| 6 | 3* | 7.81e-06 (1.9e+06) | 1.73e-04 (1.9e+06) at -4 dB |
| 7 | 2 | 1.79e-06 (1.7e+07) | 4.58e-05 (2.9e+06) at -3 dB |
| 8 | 3* | 8.07e-06 (3.8e+06) | 1.28e-04 (3.8e+06) at -4 dB |
| 9 | 3* | 0 (4.8e+06) | 4.52e-05 (4.8e+06) at -4 dB |
| 10 | 2 | 1.01e-06 (3.5e+07) | 2.34e-05 (5.8e+06) at -3 dB |
| 11 | 3* | 2.92e-06 (7.2e+06) | 6.74e-05 (7.2e+06) at -4 dB |
| 12 | 3* | 1.77e-06 (9.6e+06) | 2.67e-05 (9.6e+06) at -4 dB |
| 13 | 1 | 3.47e-07 (8.6e+06) | 1.06e-05 (8.6e+06) at -2 dB |

#### D.6.5 diagnostics: WID 10, 120 s bursts, AWGN (INDICATIVE, to show where the receiver stops following a frequency ramp)

| interleaver | SNR dB | impairment | bits | errors | missing | sync fail | BER folded |
|---|---|---|---|---|---|---|---|
| l | 24.0 | --fdrift 0.5 | 1152000 | 0 | 0 | 0 | 0 |
| l | 24.0 | --fdrift 3.5 | 1152000 | 575976 | 0 | 0 | 5.00e-01 |
| l | 24.0 | --foff 75 | 1152000 | 0 | 0 | 0 | 0 |
| l | 24.0 | --sweep 10:3.5:0 | 1152000 | 0 | 0 | 0 | 0 |
| l | 24.0 | --sweep 30:3.5:0 | 1152000 | 301441 | 551608 | 0 | 7.40e-01 |
| l | 24.0 | --sweep 75:3.5:0 | 1152000 | 575870 | 0 | 0 | 5.00e-01 |
| l | 45.0 | --sweep 75:3.5:0 | 1152000 | 0 | 1152000 | 0 | 1.00e+00 |
| s | 24.0 | --sweep 75:3.5:0 | 1152000 | 577047 | 0 | 0 | 5.01e-01 |

#### Poor channel, one continuous 5 h burst at the table SNR (the standard's method, D.6.1)

| WID | SNR dB | bits | errors | missing | sync fail | early end | BER folded | verdict |
|---|---|---|---|---|---|---|---|---|
| 0 | -1.0 | 1350000 | 0 | 0 | 0 | 0 | 0 | MEETS |
| 1 | 3.0 | 2700000 | 0 | 0 | 0 | 0 | 0 | MEETS |
| 10 | 31.0 | 172800000 | 723 | 0 | 0 | 0 | 4.18e-06 | MEETS |

## 7. Findings: requirements that cannot be tested with the repo's tools, and gaps

- K = 9: Table D-LXIV states no constraint length and D.4.1 requires K = 7 for Block 1, so the table is testable. K = 9 transmissions cannot be generated (`m110d_tx`) or decoded (`m110d_rx`).
- Independent verification: the transmitter and receiver share waveform tables. The run shows self-consistency over a simulated channel, not agreement with another maker's modem.
- D.6.3 acquisition: "Not yet standardized"; nothing to test.
- E.7.1 frequency response of the simulator: not measured.
- Embedded-modem (+2/+3 dB) and mismatched-modem (+1 dB) allowances: not applicable to a baseband run.
- The receiver is an offline file decoder (`m110d_rx file.wav`); acquisition search cost grows with file length (about 20 CPU-minutes per signal hour), which set the run size.

## 8. What was not reached, and how runs fall short of the standard

- AWGN: one 1 h burst per curve point for WID 2-13 (standard: at least 60 minutes, met). WID 0 at +2/+3 dB (270 kbit) and WID 1 at -2, -1, +1, +2, +3 dB (540 kbit) are under 1e6 bits: INDICATIVE. WID 0 at +1 dB: 4 bursts.
- AWGN margin points below the table SNR (-3 to -8 dB) are 10-minute bursts: INDICATIVE.
- Poor: five 1 h bursts instead of one continuous 5 h burst at the table SNR; a continuous 5 h burst was run only for WID 0, 1 and 10 (the three that pass). WID 6, 7, 8, 9, 13 got 2 bursts (2 h) at the table SNR; they fail in all of them. WID 2-9 and 13 have only +0, +3 and +10 dB points (no -2, -1, +1, +2). WID 0, 1, 10 have -2 to +3 dB, WID 0 also -3 to -6 dB. Curve points are one 1 h burst except as the n in the curve table says. Poor margins for WID 0 and 1 rest on 1 to 3 bursts: INDICATIVE.
- WID 10 Poor BER 6.25e-6 (five 1 h bursts) and 4.18e-6 (continuous 5 h) is 40 to 60 percent of the limit; errors come in clusters, so counts do not follow Poisson statistics.
- Other interleavers: 3 bursts x 300 s per cell, AWGN only; Poor not run on them.
- D.6.4: 10 seeds, 600 s sent (standard: 5 minutes), one run per direction in the standard. D.6.5: AWGN only at 24 dB, three sweep start points, two seeds each; the standard gives no start point. Diagnostics (120 s) show the receiver follows a 3.5 Hz/s ramp over +-10 Hz but not over +-30 or +-75 Hz, and not a 3.5 Hz/s linear drift; constant +75 Hz and a 0.5 Hz/s drift pass.
- No Poor run beyond WID 10 at 31 dB was repeated with another continuous 5 h seed.
- Nothing was tuned, fixed, committed or pushed. Files read from the main checkout: none.
