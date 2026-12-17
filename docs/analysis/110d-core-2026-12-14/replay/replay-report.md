# 110D Appendix D: replay of the 15 stored receive segments, path and receiver measurements

Worktree `110d-an-replay`, detached at saga/main `1fe719bc` (modem sources identical to `b6808e64`).
All compute ran on on-demand host 7 (`ondemand-7`, c-8). On Saga: copy, `do-compute`, read only.
A = Gangleri (FT-897D), B = Har (FT-857D). A>B is received at Har, B>A at Gangleri.
No call signs, RF frequencies or channel names appear here. Audio frequencies are baseband audio (0-4 kHz).
Every figure comes from a CSV/JSON/log under `replay/results/`; the scripts that made them are in `replay/results/scripts/`.
Inference is marked **[inf]**.

## 0. Inputs and how the reference was built

- The 15 segments were copied from the two stores with neutral names (`leg01`-`leg15`). Each copy's sha256 matched the store copy before use and again before deletion (a fresh `sha256sum` on the station at the end). Map: `replay/captures/map.txt` (private, git-ignored).
- **Payload rebuild.** Tag = last 6 base36 digits of the walk's start time in ms (`apps/gale-web/e2e-roundtrip/payload-air.ts:29,31`). For each leg, ms values in the 900 s before the harness record were searched until `sha256(body)[:12]` equalled the expected id. Failing legs used the harness `DEC-<id>` (mode-matrix result jsonl `cause`); passing legs used the decoded sha. **All 15 rebuilt** (`results/payload_rebuild.csv`).
- **Clean TX.** The station's own command: `gale_tx.py --waveform 110d --mode D<n><X> --in <payload> --out tx8.wav`, with `m110d_tx` built from this tree (`GALE_M110D_TX`). It produces 8 kHz audio with a 3.4 kHz low-pass, a -6 dBFS peak and 200 ms lead and tail; it was upsampled 1:6 to 48 kHz for the fit. The per-station level offset (Har `-6+gain`) is a scale only, and the fit absorbs it. Gangleri's 8 to 48 kHz playback conversion and Har's 857Draws path are not modelled separately: they are part of the measured "path".
- **Legs** (`results/scripts/legs.csv`):

| leg | mode | dir | radio result |
|---|---|---|---|
| leg01 | D6U | A>B | PASS |
| leg02 | D6L | A>B | PARTIAL (4 bytes wrong) |
| leg03 | D7U | A>B | FAIL |
| leg04 | D7U | B>A | PASS |
| leg05 | D8U | A>B | FAIL |
| leg06 | D8U | B>A | PASS |
| leg07 | D8L | A>B | FAIL |
| leg08 | D8L | B>A | FAIL |
| leg09 | D10U | A>B | FAIL |
| leg10 | D10U | B>A | FAIL |
| leg11 | D12L | A>B | FAIL |
| leg12 | D12L | B>A | FAIL |
| leg13 | D13L | A>B | PASS |
| leg14 | D13L | B>A | PASS |
| leg15 | D5L | A>B | PASS (2026-12-13) |

## 1. Method

`results/scripts/fitlib.py`, `step2.py`. All of it runs on the **48 kHz recording** (not the 8 kHz field path).
1. Real 48 kHz audio goes to the analytic signal, is shifted down by 1800 Hz and decimated to 9600 Hz complex (4 samples/symbol). Audio f = baseband f + 1800 Hz.
2. Coarse alignment: correlation with the first 0.7 s of the clean TX (the preamble), summed non-coherently over 50 ms sub-blocks.
3. Clock: per 50 ms chunk of the TX, fractional delay of the correlation peak; a line fit gives ppm. The 48 kHz recording is then time-scaled (cubic spline) and the fit repeated. `clock_ppm > 0` means the recording is longer than the clean TX.
4. Carrier: the unwrapped chunk phase gives a line fit = CFO (RX minus TX, Hz), taken separately over the preamble (first 1856 symbols) and the data. A quadratic term gives the drift.
5. LTI fit: complex FIR from clean TX to recorded RX by least squares, 33/65/129/257 taps (3.4-26.8 ms). Order is chosen by 2-fold cross-validation (fit on one half, score on the other; the sweep is in `results/step2_model_sweep.csv`).
6. **Tracked refit.** The long (L) bursts carry a slow carrier-phase wander (section 2.3). So a complex gain per 50 ms chunk is removed (linear interpolation) and the filter is refitted. Both figures are reported: `sinad_lti_db` (no tracking) and `sinad_db` (tracked). The tracking costs at most 0.3 dB on stationary synthetic channels (validation), so it does not overfit.
7. SINAD = fitted signal power / residual power, both band-limited to 180-3420 Hz (the 110D band, 1800 ± 1620 Hz).
8. Noise-only SNR = the same signal power / noise power in the same band in four windows: unkeyed before (0.5-2.6 s before the burst), keyed lead (the gale-tx 200 ms silence, 30-170 ms before the first symbol), keyed tail (30-170 ms after), and unkeyed after (0.6-2.6 s after).
9. |H|, group delay, coherence; gain and phase per 50 ms; 2 ms phase and amplitude jitter and the spectrum of the phase series (lines); AM/AM and AM/PM as the conditional mean of `y·conj(ŷ)/|ŷ|` in bins of `|ŷ|/rms`.
10. Symbol view: SRRC matched filter at 4 sps, symbol timing from the clean TX. A fractionally spaced linear equaliser (21 taps at T/2) is trained on the known symbols of one half and tested on the other ("genie linear EQ"). EVM is reported at preamble, probe and data symbols, per frame.

### 1.1 Validation on synthetic cases (host-built, known truth)
`results/validation.csv`, `results/val/`. Clean TX of the real legs, through a known Butterworth band-pass, a known clock error (time-scale), a known SSB frequency shift and white noise at a known in-band SNR.

| case | truth: ppm / CFO Hz / SNR dB | measured: ppm / CFO / SINAD (LTI) / noise-only SNR | edges -3 dB lo/hi, truth vs meas | GD p-p ms truth/meas | other |
|---|---|---|---|---|---|
| lin D8L (8.9 s), BP 400-2700 o4 | 40 / 0.6 / 20 | 40.01 / 0.600 / 20.00 (19.98) / 20.05 | 400/2699 vs 405/2693 | 1.74 / 1.54 | genie EVM -20.8 dB |
| lin D7U (0.9 s) | 40 / 0.6 / 20 | 35.99 / 0.593 / 19.99 / 19.93 | 400/2699 vs 410/2686 | 1.74 / 1.56 | -21.1 dB |
| low SNR D8L | -25 / -0.35 / 10 | -25.04 / -0.350 / 10.06 / 9.95 | 400/2699 vs 403/2686 | 1.74 / 1.46 | -11.3 dB |
| narrow D10U, BP 600-2400 o6 | 15 / 1.2 / 25 | 6.15 / 1.18 / 24.77 / 24.97 | 600/2400 vs 602/2395; -20 dB hi 3090 vs 3094 | 2.34 / 2.27 | -18.7 dB |
| gain droop 1.5 dB over 16.9 s buffer (= -0.089 dB/s) | 40 / 0.6 / 20 | 39.93 / 0.600 / 19.95 (19.68) / 19.95 | 400/2699 vs 403/2693 | | slope -0.088 dB/s |
| soft limiter tanh(2x) before the filter | 40 / 0.6 / **30** | 39.94 / 0.600 / **21.97** / **30.01** | | | AM/AM at 1.5 rms vs 1 rms: -0.54 dB |
| `m110d_chan --bandpass 300:2700 --foff 0.5 --ppm 30 --snr 20` | 30 / 0.5 / 20 (tool's own definitions) | 30.02 / 0.500 / 20.34 / 20.25 | lo 302, hi 2691 | | -20.9 dB |

**Result.** Clock is within 0.1 ppm on Long bursts and **within 4-9 ppm on 0.9 s Ultra-short bursts**. CFO is within 0.02 Hz, SINAD and noise-only SNR within 0.4 dB, and band edges within about 15 Hz. Gain slope is right. Compression shows as SINAD falling well below the noise-only SNR (22 against 30 dB), together with AM/AM bending. A linear channel at the same SNR shows SINAD equal to the noise-only SNR. Genie EVM equals -SNR within 1 dB.
A first version of the coarse search was coherent over 0.7 s and failed the 1.2 Hz case (0.84 cycles of rotation). It was replaced by the non-coherent search before any leg result here was taken.

## 2. Measurements per leg

### 2.1 Step 1: reproduction of the station decode
`results/step1_reproduce.csv`, logs `results/s1_logs/` (decoded text redacted; bytes are scored in the CSV).
Field path = whole segment, `resample_poly(x,1,6)`, int16, `m110d_rx --stream` (`tools/gale_rx.py:8338-8354`, `:9218-9221`; neither station sets `m110d-phase-retry`).

| leg | mode dir | station logged (WID/il/EOM/bytes/sha16) | field path replay | 48 kHz burst direct, file / stream | receiver evm_db, eq_snr_db (48k file) |
|---|---|---|---|---|---|
| 01 | D6U A>B | 6/US/1/26/f2d89514d2ce | identical | 26/26 exact / **11/26 (stream at 48 kHz only)** | -5.7, 9.8 |
| 02 | D6L A>B | 6/L/1/26/ea707ae9b12a (22/26 right) | identical | **26/26 exact / 26/26 exact** | -5.7, 9.6 |
| 03 | D7U A>B | 7/US/0/144/fee361a2aa3b | identical | 0/26, no EOM (same) | -6.2, 8.3 |
| 04 | D7U B>A | 7/US/1/26/79bc7805265b | identical | same | -10.0, 15.5 |
| 05 | D8U A>B | 8/US/0/96/d9007dacd7f6 | identical | no EOM (other garbage) | -9.6, 16.6 |
| 06 | D8U B>A | 8/US/1/26/1c712387886e | identical | same | -13.8, 14.1 |
| 07 | D8L A>B | 8/L/0/6144/f5eaec38157b | identical | no EOM | -8.9, 9.9 |
| 08 | D8L B>A | 8/L/0/6144/0956fa60954e | identical | no EOM | -10.9, 15.2 |
| 09 | D10U A>B | 10/US/0/432/e2b21e725eee | identical | no EOM | -4.8, 9.3 |
| 10 | D10U B>A | 10/US/0/144/7df82ac7ff14 | identical | no EOM | -16.7, 17.6 |
| 11 | D12L A>B | 12/L/0/20480/d4137e56fbc2 | identical | no EOM | -17.7, 9.1 |
| 12 | D12L B>A | 12/L/0/20480/353059a9bbf1 | identical | no EOM | -20.8, 14.9 |
| 13 | D13L A>B | 13/L/1/27/a6a11bc19bf0 | identical | same | -6.3, 10.9 |
| 14 | D13L B>A | 13/L/1/27/29a85f2555e9 | identical | same | -12.8, 16.7 |
| 15 | D5L A>B | 5/L/1/26/d90351988b62 | identical | same | (BPSK), 9.1 |

- **The field-path replay reproduces every station result exactly** (WID, interleaver, EOM, byte count, sha16).
- **The 8 kHz step changes the outcome on one leg:** D6L A>B is 22/26 through 8 kHz and 26/26 exact with the 48 kHz burst fed directly (file and stream). The receiver's EVM is the same (-5.7 dB) both ways, so the leg is at the decoding edge **[inf]**. On every other leg the outcome is the same both ways, and the receiver's `evm_db` differs by 0.2 dB or less (8 kHz file mode against 48 kHz file mode).
- One stream-mode difference: D6U A>B with the 48 kHz cut in `--stream` gives 11/26 bytes; file mode and every 8 kHz run give 26/26.
- **8 kHz conversion response** (`results/step1b_conversion_response.csv`, `results/s4_logs/resampler_report_8000.txt`). scipy `resample_poly(1,6)`: -0.006 dB at 3000 Hz, -0.08 dB at 3420 Hz, -0.25 dB at 3500 Hz, -6.0 dB at 4000 Hz. `m110d_rx` 8 to 48 kHz: passband 0-3500 Hz, ripple 0.0001 dB, 0.0001 dB at 3420 Hz. Clean TX of every WID, noiseless: receiver EVM -46 to -50 dB both ways, within 1 dB (`results/step4_sim.csv`, cond `clean`).
- Receiver's own per-frame decision error (`-v`, `results/rx_frame_decision_error.csv`), median: A>B D7U -6.3, D8U -9.8, D8L -9.8, D10U -13.9, D12L -18.9 dB; B>A D7U -10.0, D8U -13.7, D8L -11.1, D10U -17.0, D12L -21.4 dB. For failing dense QAM this figure is measured against wrong decisions and is optimistic **[inf]**.

### 2.2 Step 2: SINAD, noise-only SNR, offsets
`results/step2_fit.json` / `.csv`, transposed view `results/step2_transposed.txt`.

| leg | mode dir | clock ppm | CFO Hz (preamble / data) | SINAD LTI | SINAD tracked (x-val) | SINAD start/mid/end | noise-only SNR: unkeyed before / keyed lead / keyed tail / unkeyed after |
|---|---|---|---|---|---|---|---|
| 01 | D6U A>B | +35.9 (U) | +0.28 (0.26 / –) | 7.3 | 7.3 (7.3) | 7.0/7.6/7.5 | 10.4 / 10.5 / 10.4 / 10.4 |
| 02 | D6L A>B | +5.3 | +0.49 (0.42 / 0.50) | 3.8 | 8.0 (7.9) | 7.6/8.1/8.2 | 10.7 / 10.5 / 10.6 / 10.7 |
| 03 | D7U A>B | +1.3 (U) | +0.37 (0.36 / –) | 7.3 | 7.3 (7.3) | 7.2/7.4/7.5 | 9.9 / 9.8 / 10.2 / 9.8 |
| 04 | D7U B>A | +3.1 (U) | -0.26 (-0.25 / –) | 13.1 | 13.2 (13.2) | 13.3/13.1/13.3 | 16.5 / 15.4 / 15.1 / 16.3 |
| 05 | D8U A>B | -7.1 (U) | +0.35 (0.34 / –) | 10.8 | 10.9 (10.8) | 10.8/11.4/10.5 | **21.7** / 21.4 / 21.5 / 21.6 |
| 06 | D8U B>A | +0.6 (U) | -0.35 (-0.34 / –) | 17.6 | 17.9 (17.9) | 17.4/18.3/18.2 | 21.6 / 15.0 / 13.0 / 21.6 |
| 07 | D8L A>B | +3.5 | +0.37 (0.27 / 0.38) | 3.0 | 8.3 (8.2) | 8.1/8.4/8.4 | 12.0 / 12.0 / 11.8 / 12.0 |
| 08 | D8L B>A | -4.2 | -0.47 (-0.21 / -0.48) | 3.3 | 13.8 (13.8) | 13.9/13.8/13.8 | 20.5 / 18.6 / 17.8 / 20.1 |
| 09 | D10U A>B | +10.9 (U) | +0.20 (0.20 / –) | 7.7 | 7.7 (7.6) | 7.6/7.9/7.6 | 12.9 / 13.3 / 13.0 / 13.0 |
| 10 | D10U B>A | +11.1 (U) | -0.21 (-0.20 / –) | 14.4 | 14.6 (14.5) | 14.6/14.7/14.5 | 20.8 / 19.1 / 18.0 / 20.8 |
| 11 | D12L A>B | +4.6 | +0.40 (0.25 / 0.42) | -1.7 | 7.4 (7.4) | 7.5/7.4/7.4 | 10.7 / 10.6 / 10.8 / 10.8 |
| 12 | D12L B>A | -4.9 | -0.48 (-0.23 / -0.49) | 0.7 | 13.7 (13.6) | 13.9/13.5/13.5 | 19.2 / 17.0 / 16.4 / 19.2 |
| 13 | D13L A>B | +5.6 | +0.63 (0.58 / 0.64) | 5.5 | 9.1 (9.1) | 8.8/9.4/9.3 | 13.3 / 13.6 / 13.1 / 13.4 |
| 14 | D13L B>A | -4.6 | -0.91 (-0.63 / -0.92) | 7.3 | 15.4 (15.3) | 15.3/15.4/15.5 | 21.3 / 19.2 / 17.6 / 21.2 |
| 15 | D5L A>B | +5.2 | +1.32 (1.23 / 1.33) | 2.0 | 6.2 (6.1) | 5.6/6.5/6.4 | **23.0** / 23.0 / 14.6 / 22.9 |

- (U) = 0.9 s Ultra-short burst: the clock value is only good to about ±9 ppm (validation). Long bursts give A>B **+3.5 to +5.6 ppm** and B>A **-4.2 to -4.9 ppm**: equal and opposite, so one station's audio clock runs about 4.5-5 ppm off the other's **[inf]**.
- Carrier shift data minus preamble (Long legs): A>B +0.07 to +0.17 Hz, B>A -0.26 to -0.29 Hz. Quadratic drift: 0.02-0.03 Hz/s magnitude on Long legs. The review's capture range is ±4.2 Hz (WID 5-10, 13) and ±3.1 Hz (WID 11-12). The measured shift is 15 to 60 times smaller.
- **Residual against noise.** Residual power above the noise floor is distortion or time variation, not noise. On A>B: D8U by 10.8 dB, D5L by 16.9 dB, D10U by 5.2 dB, D13L by 4.2 dB, D8L by 3.7 dB, D12L by 3.3 dB, D6L by 2.7 dB; D7U and D6U by 2.5-3.1 dB, the noise-dominated legs. On B>A, against unkeyed noise: 3.2-6.7 dB (D7U 3.2, D8U 3.7, D8L 6.7, D10U 6.2, D12L 5.5, D13L 5.9).
- Keyed silence is noisier than unkeyed quiet on **B>A** (the Har transmitter keyed): lead 1.0-6.6 dB worse, tail 1.4-8.7 dB worse. On A>B the keyed windows equal the unkeyed ones, except D5L's tail (8.4 dB worse).

### 2.3 Step 2: response, gain, phase, compression, lines
Band edges searched outward from the response peak (`results/band_edges_from_peak.csv`). They are reported only where the clean TX has energy (identifiable band about 200-3375 Hz); "<200" means not reached inside it. Group delay p-p is taken where |H| > -10 dB (about 400-2430 Hz).

| leg | peak Hz | -3 dB lo/hi | -6 dB lo/hi | -10 dB lo/hi | -20 dB lo/hi | |H| at 2400 / 2600 / 3000 Hz | GD p-p ms |
|---|---|---|---|---|---|---|---|
| 01 D6U A>B | 935 | 612/2023 | 333/2283 | 267/2426 | <199/2651 | -9.2 / -17.1 / -40.6 | 1.34 |
| 02 D6L A>B | 1062 | 827/1847 | 502/2245 | <220/2402 | <220/2634 | -10.0 / -17.9 / -43.9 | 3.10 |
| 03 D7U A>B | 1109 | 504/2105 | 307/2292 | 209/2447 | <204/2653 | -8.6 / -16.4 / -41.6 | 1.49 |
| 04 D7U B>A | 1188 | 506/1882 | 361/2231 | <204/2419 | <204/2670 | -9.6 / -16.4 / -45.0 | 0.90 |
| 05 D8U A>B | 1144 | 663/1983 | 314/2259 | 279/2419 | <197/2648 | -9.6 / -17.5 / -48.9 | 1.49 |
| 06 D8U B>A | 1193 | 478/1734 | 340/2229 | <197/2421 | <197/2667 | -9.7 / -16.2 / -41.6 | 0.97 |
| 07 D8L A>B | 1146 | 1020/1226 | 795/2030 | 389/2344 | 377/2613 | -11.3 / -19.4 / -40.1 | 8.73 |
| 08 D8L B>A | 1146 | 565/1500 | 396/2203 | 279/2400 | <199/2653 | -10.0 / -16.5 / -53.8 | 3.35 |
| 09 D10U A>B | 973 | 574/1980 | 295/2285 | 234/2435 | <199/2651 | -8.9 / -17.0 / -41.1 | 1.32 |
| 10 D10U B>A | 1193 | 506/1875 | 373/2220 | <199/2414 | <199/2665 | -9.7 / -16.4 / -44.7 | 0.96 |
| 11 D12L A>B | 984 | 710/1643 | 581/2234 | 431/2402 | <204/2637 | -10.0 / -17.6 / -49.0 | 8.70 |
| 12 D12L B>A | 1160 | 518/1816 | 401/2224 | <204/2412 | <204/2670 | -9.7 / -16.4 / -46.4 | 0.98 |
| 13 D13L A>B | 954 | 888/980 | 605/2208 | 363/2377 | <220/2634 | -10.6 / -18.2 / -40.9 | 7.62 |
| 14 D13L B>A | 1127 | 502/1650 | 382/2212 | <220/2405 | <220/2665 | -9.9 / -16.5 / -38.6 | 2.37 |
| 15 D5L A>B | 952 | 898/975 | 638/984 | 370/2365 | <220/2606 | -11.4 / -19.3 / -35.1 | 14.50 |

The narrow -3 dB spans on legs 07, 13 and 15 come from ripple (dips of 3-9 dB near 500-1000 Hz) in the 257-tap fits of low-SINAD Long legs. The 33-tap fits of the Ultra-short legs are smooth. Treat the ripple as uncertain **[inf]**; the high-side -6/-10/-20 dB edges agree on every leg.

| leg | gain p-p / std dB (50 ms) | gain slope dB/s | first 100 ms vs rest dB | phase after CFO+LTI: rms / p-p deg (50 ms) | 2 ms phase jitter deg rms | 2 ms amp jitter dB rms | AM/AM at 1.5 rms vs 1 rms dB | AM/PM 1.5 vs 1 rms deg | phase-series lines Hz (dB over floor) | genie EVM dB pre / probe / data |
|---|---|---|---|---|---|---|---|---|---|---|
| 01 | 1.15 / 0.33 | +0.56 | -0.10 | 4.2 / 8.7 | 9.0 | 1.49 | +0.34 | +2.0 | 120.7 (10) | -7.0 / -6.6 / -7.1 |
| 02 | 1.86 / 0.36 | +0.10 | -0.48 | 26.3 / 85 | 8.9 | 1.32 | +0.30 | -0.6 | 119.5 (10) | -6.6 / -7.6 / -7.3 |
| 03 | 1.18 / 0.31 | +0.29 | 0.00 | 3.1 / 5.4 | 9.2 | 1.47 | +0.47 | +0.1 | 119.5 (11) | -6.8 / -6.7 / -6.5 |
| 04 | 0.56 / 0.12 | +0.24 | -0.17 | 3.0 / 6.0 | 4.9 | 0.90 | -0.20 | +0.2 | 119.5, 120.7 (11) | -11.4 / -10.7 / -10.8 |
| 05 | 1.49 / 0.40 | +1.33 | -0.71 | 2.2 / 3.6 | 5.6 | 0.99 | +0.27 | -1.8 | none | -10.9 / -12.3 / -9.5 |
| 06 | 0.89 / 0.17 | +0.32 | -0.07 | 2.4 / 5.8 | 2.5 | 0.58 | -0.19 | +0.2 | 119.5, 120.7 (10-11) | -16.5 / -16.9 / -15.5 |
| 07 | 2.10 / 0.34 | +0.11 | -0.61 | 29.2 / 100 | 8.1 | 1.31 | +0.02 | -0.4 | 119.5 (11) | -7.6 / -8.1 / -7.1 |
| 08 | 1.17 / 0.22 | +0.02 | -0.34 | 32.8 / 140 | 4.3 | 1.00 | -0.36 | +1.0 | 119.5, 120.7, 240.2, 359.8 (10-12) | -12.3 / -12.5 / -11.5 |
| 09 | 1.02 / 0.29 | +0.44 | -0.30 | 2.2 / 6.5 | 8.7 | 1.63 | +0.49 | -0.8 | 119.5 (10) | -7.5 / -8.6 / -6.6 |
| 10 | 1.05 / 0.22 | +0.33 | +0.06 | 2.4 / 5.6 | 3.7 | 0.91 | -0.22 | +0.5 | 119.5, 240.2, 359.8 (10-12) | -13.1 / -11.9 / -12.1 |
| 11 | 1.83 / 0.35 | +0.08 | -0.49 | 45.2 / 163 | 9.3 | 1.66 | +0.34 | +3.3 | none | -7.6 / -8.0 / -6.5 |
| 12 | 1.08 / 0.23 | +0.06 | -0.57 | 39.7 / 171 | 4.4 | 0.88 | -0.22 | +1.5 | 119.5, 240.2, 359.8 (10-12) | -13.0 / -13.2 / -11.6 |
| 13 | 2.04 / 0.35 | +0.11 | -0.77 | 21.2 / 70 | 7.6 | 1.25 | +0.18 | +2.2 | 119.5 (10) | -7.8 / -8.8 / -8.2 |
| 14 | 1.08 / 0.18 | +0.01 | +0.19 | 21.6 / 107 | 3.6 | 0.80 | -0.29 | +0.2 | 119.5, 240.2, 359.8 (11-12) | -13.3 / -13.4 / -13.6 |
| 15 | 4.65 / 0.86 | +0.08 | **-1.96** | 29.5 / 103 | 10.4 | 1.71 | -0.13 | -0.8 | none | -6.8 / -8.1 / -7.4 |

- Phase after CFO removal is a smooth wander on every Long burst: 70-171° p-p over 8-11 s. For example leg08 rises from -110° to +30° in the first 3 s, then falls to -60° (`results/s2/leg08_fit.png`). That is a carrier-frequency excursion of about ±0.25 Hz around the mean **[inf, from the slope]**. Ultra-short bursts show 2-4° rms. Within one 120 ms probe spacing it is at most about 10° **[inf]**.
- Residual spectrum: **no discrete lines** in any leg (8x over a 41-bin median, 40-3900 Hz). The phase series shows lines at 119.5/120.7 Hz, 10-11 dB over its floor, in both directions. B>A Long legs add 240 and 360 Hz.
- AM/AM is measurable only to about 1.5-1.8x rms (clean PAPR 4.9-7.8 dB). A>B: -0.13 to +0.49 dB, +0.18 or more on 7 of 9 legs (gain rises at the peaks). B>A: -0.19 to -0.36 dB (mild compression). For scale, the validation limiter that cost 8 dB of SINAD showed -0.54 dB.
- EVM versus time through the burst (genie, data, start/mid/end) is flat within 0.4 dB on every Long leg. Per-frame values are in `results/s2/legNN_evm_per_frame.csv`.

### 2.4 Step 3: symbol domain
The receiver cannot dump its equalised symbols (`m110d_rx/main.cpp` prints summaries only), so these figures come from the genie linear equaliser (table above) and the receiver's own figures (2.1). Constellation PNGs: `results/s2/legNN_constellation.png`. Genie data EVM is A>B -6.5 to -9.5 dB and B>A -10.8 to -15.5 dB; at probe symbols it is 0.1-2.8 dB from the data value (D8U A>B probe -12.3, data -9.5).

### 2.5 Step 6: audio statistics (`results/step2_fit.json`, `results/step6_steps.csv`)

| | A>B (recorded at Har) | B>A (recorded at Gangleri) |
|---|---|---|
| burst peak / rms dBFS | -23.2 to -27.3 / -34.0 to -40.4 (D8U -16.1 / -27.8; D5L -10.1 / -21.2) | -4.2 to -9.8 / -14.5 to -21.0 |
| quiet rms dBFS (full band) | -47.0 (-44.6 on 12-13) | -35.5 |
| samples at full scale / at or above 32000 | 0 / 0 in every segment | 0 / 0 |
| DC | -58.2 dBFS (about 40 LSB, constant) | below -92 dBFS |
| runs of 16 or more identical samples | 0 (longest 7) | 0 (longest 5) |

- No clipping and no dropouts in any segment. Signal level differs by 11 dB between the A>B legs at 05:10 (D8U) and the rest; the noise floor is the same.
- A second-difference step test flags nothing inside Har's bursts. Inside Gangleri's loud bursts it flags the burst itself (the signal against the quiet-noise sigma), so it cannot show steps there. Discontinuities inside B>A bursts are therefore **NOT DETERMINABLE** by that test. The flat per-chunk SINAD (`legNN_gain_phase_vs_time.csv`) shows no chunk-level dropout.

## 3. Per direction

| | A>B (Gangleri TX, Har RX) | B>A (Har TX, Gangleri RX) |
|---|---|---|
| SINAD, tracked (median, range) | **7.7 dB** (6.2-10.9) | **14.2 dB** (13.2-17.9) |
| SINAD, LTI only, Long legs | -1.7 to 5.5 | 0.7 to 7.3 |
| noise-only SNR, unkeyed (median, range) | **12.0 dB** (9.9-23.0) | **20.6 dB** (16.5-21.6) |
| -6 dB edges | Ultra-short legs 295-333 / 2259-2292 Hz; Long legs 502-795 / 2030-2245 Hz (leg15 hi 984 Hz from ripple) | 340-401 / 2203-2231 Hz |
| -10 / -20 dB high edge | 2344-2447 / 2606-2653 Hz | 2400-2421 / 2653-2670 Hz |
| |H| at 3000 Hz | -35 to -49 dB | -39 to -54 dB |
| group delay p-p (Ultra-short legs, |H| > -10 dB) | 1.3-1.5 ms | 0.9-1.0 ms |
| clock (Long legs) | +3.5 to +5.6 ppm | -4.2 to -4.9 ppm |
| CFO | +0.20 to +0.63 Hz (+1.32 on 12-13) | -0.21 to -0.91 Hz |
| carrier shift data - preamble | +0.07 to +0.17 Hz | -0.26 to -0.29 Hz |
| gain variation, 50 ms | p-p 1.0-2.1 dB, std 0.3-0.4 dB (D5L 4.7 / 0.9, first 100 ms -2.0 dB) | p-p 0.6-1.2 dB, std 0.1-0.2 dB |
| phase wander, Long bursts | 21-45° rms, 70-163° p-p | 22-40° rms, 107-171° p-p |
| 2 ms phase / amplitude jitter | 5.6-10.4° / 0.99-1.71 dB | 2.5-4.9° / 0.58-1.00 dB |
| AM/AM at 1.5x rms | -0.13 to +0.49 dB | -0.19 to -0.36 dB |

**Pass against fail.** Within a direction the path does not separate passing from failing legs: the same band edges (within about 100 Hz on the high side), the same group delay, and the same SINAD range. A>B passes D6U at 7.3 dB, fails D7U at 7.3 dB, passes D13L at 9.1 dB and fails D8U at 10.9 dB. B>A passes D8U at 17.9 dB and fails D8L at 13.8 dB. The difference between passing and failing legs is the waveform (constellation and code rate), not a different path **[inf]**. The directions differ: B>A has 6.5 dB more SINAD and 8.6 dB more noise-only SNR than A>B (medians), and about half the fast phase and amplitude jitter.

For scale, the AWGN requirements quoted in the receiver review are WID 10 21 dB, WID 11 24 dB and WID 12 30 dB (rx-review section 7, C1, citing Table D-LXIV). The best noise-only SNR measured is 23.0 dB (A>B) and 21.6 dB (B>A); the best SINAD is 10.9 and 17.9 dB.

## 4. Step 4: what the path can carry (simulation)
`results/scripts/step4.py`, `step4b.py`; `results/step4_sim.csv`, `step4_params.json`, `step4b_per_leg_replica.csv`, `step4b_filter_only_all_legs.csv`; logs `results/s4_logs`, `results/s4b_logs`.
The chain is clean TX, then the fitted complex filter (tracked fit), then complex white noise in band, then real 48 kHz audio. It is decoded with 48 kHz direct and via the 8 kHz field path; **the two paths gave the same decode outcome in every cell**.

### 4.1 Per direction: the Long-leg filter (D8L) and the direction's median level (3 seeds)
Cells: decodes/runs (mean receiver evm_db). A>B: SINAD 7.70, noise-only 12.0 dB. B>A: SINAD 14.21, noise-only 20.63 dB.

| mode | clean | A>B filter only | A>B @ noise-only | A>B @ SINAD | B>A filter only | B>A @ noise-only | B>A @ SINAD |
|---|---|---|---|---|---|---|---|
| D1-D5 U and L | 1/1 | 1/1 | 3/3 | 3/3 | 1/1 | 3/3 | 3/3 |
| D6U | 1/1 | 1/1 (-14) | 3/3 (-7) | 0/3 (-3) | 1/1 (-24) | 3/3 (-15) | 3/3 (-10) |
| D6L | 1/1 | 1/1 (-14) | 3/3 (-7) | 0/3 (-4) | 1/1 (-25) | 3/3 (-15) | 3/3 (-10) |
| D7U | 1/1 | 1/1 (-14) | 0/3 (-8) | 0/3 (-6) | 1/1 (-24) | 3/3 (-15) | 1/3 (-9) |
| D7L | 1/1 | 1/1 (-14) | 0/3 (-8) | 0/3 (-6) | 1/1 (-25) | 3/3 (-15) | 0/3 (-9) |
| D8U | 1/1 | 0/1 (-1) | 0/3 (-10) | 0/3 (-8) | 1/1 (-24) | 2/3 (-13) | 0/3 (-7) |
| D8L | 1/1 | 1/1 (-13) | 0/3 (-10) | 0/3 (-9) | 1/1 (-24) | 2/3 (-14) | 0/3 (-10) |
| D9U | 1/1 | 0/1 (-2) | 0/3 | 0/3 | 1/1 (-25) | 0/3 | 0/3 |
| D9L | 1/1 | 0/1 (-13) | 0/3 | 0/3 | 1/1 (-24) | 0/3 | 0/3 |
| D10U | 1/1 | 0/1 (-3) | 0/3 | 0/3 | 1/1 (-25) | 0/3 | 0/3 |
| D10L | 1/1 | 0/1 (-14) | 0/3 | 0/3 | 1/1 (-25) | 0/3 | 0/3 |
| D11U | 1/1 | 0/1 (-16) | 0/3 | 0/3 | 1/1 (-25) | 0/3 | 0/3 |
| D11L | 1/1 | 0/1 (-16) | 0/3 | 0/3 | 1/1 (-25) | 0/3 | 0/3 |
| D12U | 1/1 | 0/1 (-22) | 0/3 | 0/3 | 0/1 (-22) | 0/3 | 0/3 |
| D12L | 1/1 | 0/1 (-21) | 0/3 | 0/3 | 0/1 (-23) | 0/3 | 0/3 |
| D13U | 1/1 | 1/1 (-15) | 3/3 (-7) | 2/3 (-5) | 1/1 (-24) | 3/3 (-15) | 3/3 (-10) |
| D13L | 1/1 | 1/1 (-14) | 3/3 (-7) | 2/3 (-4) | 1/1 (-25) | 3/3 (-15) | 3/3 (-10) |

### 4.2 Filter only, every leg's filter (`step4b_filter_only_all_legs.csv`; identical for 48 kHz and 8 kHz)
Noiseless, every WID 1-13 U and L through each leg's tracked filter fit (taps in brackets):
- B>A filters: leg04, 06, 10, 12 (33 taps) pass every mode. leg08 and leg14 (257 taps) fail WID 12 only.
- A>B filters: leg03 (33) passes every mode. leg01 and leg09 (33) fail WID 12 only. leg05 (65) fails D11L and WID 12. leg02 (129) fails WID 10-12. leg07, 11, 13 (257) fail WID 9-12, and leg07 also D8U. leg15 (257) fails D7U and WID 8-12.
- So the noiseless limit through the measured filter is WID 12 at worst on B>A. On A>B it lies between WID 9 and WID 12 depending on which leg's estimate is used. The long A>B fits come from the low-SINAD Long legs and carry the 500-1000 Hz ripple noted in 2.3. Whether that ripple is the path or estimation error is not settled **[inf]**.

### 4.3 Per-leg replica: own mode, own filter, own level (5 seeds)

| leg | mode dir | radio | replica @ own noise-only SNR | replica @ own SINAD |
|---|---|---|---|---|
| 01 | D6U A>B | PASS | 5/5 (10.4 dB) | 0/5 (7.3 dB) |
| 02 | D6L A>B | PARTIAL | 4/5 (10.7) | 0/5 (8.0) |
| 03 | D7U A>B | FAIL | 0/5 (9.9) | 0/5 (7.3) |
| 04 | D7U B>A | PASS | 5/5 (16.5) | 0/5 (13.2) |
| 05 | D8U A>B | FAIL | **4/5** (21.7) | 0/5 (10.9) |
| 06 | D8U B>A | PASS | 5/5 (21.6) | 0/5 (17.9) |
| 07 | D8L A>B | FAIL | 0/5 (12.0) | 0/5 (8.3) |
| 08 | D8L B>A | FAIL | **5/5** (20.5) | 0/5 (13.8) |
| 09 | D10U A>B | FAIL | 0/5 (12.9) | 0/5 (7.7) |
| 10 | D10U B>A | FAIL | 0/5 (20.8) | 0/5 (14.6) |
| 11 | D12L A>B | FAIL | 0/5 (10.7) | 0/5 (7.4) |
| 12 | D12L B>A | FAIL | 0/5 (19.2) | 0/5 (13.7) |
| 13 | D13L A>B | PASS | 5/5 (13.3) | 4/5 (9.1) |
| 14 | D13L B>A | PASS | 5/5 (21.3) | 5/5 (15.4) |
| 15 | D5L A>B | PASS | 5/5 (23.0) | 4/5 (6.2) |

**Where simulation and radio disagree.**
- **Simulation decodes, radio did not:** D8U A>B (4/5 at its noise-only SNR) and D8L B>A (5/5). These are the two legs where the residual sits furthest above the noise floor among those near the edge (10.8 and 6.7 dB). There the excess residual, not the noise, decides the outcome; it is a receiver limit or an unmodelled effect of the path **[inf]**.
- **Radio decoded, simulation at the leg's own SINAD did not:** D6U A>B, D7U B>A and D8U B>A (radio pass, replica 0/5), and D6L A>B (radio 22/26, replica 0/5). As white noise of the same power, the measured residual is more harmful than the real residual was to the receiver. Part of the residual is structure the receiver tracks, or a mismatch between the reference and the real TX audio that does not hurt the receiver **[inf]**.
- Everywhere else the radio's result lies between the two replicas, and the replica at the noise-only SNR matches the radio on 13 of 15 legs.

## 5. Step 5: the receiver against the recorded burst
`results/step5_receiver.csv`, logs `results/s5_logs/`. Five variants per leg: as recorded; measured clock and carrier offsets removed; offsets plus the 50 ms gain and phase track removed; offsets removed plus the regularised (Wiener) inverse of the fitted filter; and offsets, track and inverse filter. Each is decoded 48 kHz direct and through the 8 kHz field path, with the default QAM scale and with `--qam-scale 0` (WID 8 and up).

| leg | as recorded | offsets removed | + track removed | + inverse filter | + track + inverse filter | `--qam-scale 0` |
|---|---|---|---|---|---|---|
| 03 D7U A>B | no (0/26, evm -6.2) | no (0/26) | no (0/26) | no (1/26, -7.1) | no (1/26, -7.1) | n/a (8PSK) |
| 09 D10U A>B | no (0/27, -4.8) | no (≤2/27) | no | no (eq_snr 6.7) | no | no (evm -12.3, 0/27) |
| 02 D6L A>B | 48k yes, 8k 22/26 | no (22/26) | **yes** | **yes** (both paths) | **yes** | n/a |
| 05 D8U A>B | no (4/26) | no | no | no | no (12/26 48k only) | no |
| 07 D8L A>B | no | no | no | no | no | no |
| 08 D8L B>A | no (4/26) | no | no | **26/26 payload bytes right, EOM not found** (both paths, both scales) | same | same |
| 10 D10U B>A | no | no | no | no | no | no |
| 11, 12 D12L | no | no | no | no | no | no |
| passing legs | yes | – | – | – | yes | yes |

- D7U A>B and D10U A>B do not decode in any variant: removing the offsets, the slow phase wander or the filter does not change them.
- `--qam-scale 0` changes no decode outcome. It moves the receiver's evm_db by -0.6 to +0.1 dB on D8 and D10U B>A, by -7.5 dB on D10U A>B (still 0/27), and by +1.0 to +1.4 dB on D12L (worse).
- What the receiver reports about offsets (`freq_offset_hz`, `clock_ppm`; `step5_receiver.csv`, 48 kHz file, default scale). Its `freq_offset_hz` (measured on one preamble super-frame) agrees with the measured **preamble-window** CFO: Long legs 0.17/0.27, 0.35/0.42, 0.18/0.25, -0.25/-0.23, 0.38/0.58, -0.68/-0.63, 1.16/1.23 Hz (receiver/measured). After the burst-mean CFO is removed, it reports -0.24 to +0.23 Hz, which is the data-minus-preamble shift. Its `clock_ppm` does not agree with the measured clock: Long legs -3.6, +3.7, -5.2, -4.1, +2.2, -25.8, -47.1, -7.1 ppm, against measured +5.3, +3.5, -4.2, +4.6, -4.9, +5.6, -4.6, +5.2. After the measured clock is removed it still reports -42.4 to +18.5 ppm on several legs (D13L B>A -42.4, D13L A>B -31.8, D10U A>B +18.5). Over a 7.7 s Long block, 40 ppm is about 0.3 ms, about 0.7 symbol **[inf, arithmetic]**. D13L B>A decoded despite the -47 ppm estimate.

## 6. What could not be measured
- **Which radio or station causes the filter shape, the excess residual or the fast jitter:** NOT DETERMINABLE. Each path has one transmitter and one receiver. A loopback of each radio's TX and RX audio chain on its own would settle it.
- **The receiver's own equalised symbols:** `m110d_rx` has no symbol dump. The figures are a genie linear equaliser on the reference fit; the receiver's per-frame decision error (`-v`) is reported as given.
- **AM/AM above 1.5-1.8x rms:** the clean signal has no envelope there (PAPR 4.9-7.8 dB). Compression at the transmitter before band-limiting is seen only through the filtered envelope.
- **Clock drift within an Ultra-short burst:** the half-burst slopes (first/second half columns in the JSON) are below the method's ±9 ppm resolution there.
- **Steps or discontinuities inside the loud B>A bursts:** see 2.5.
- **The real drive level, ALC and DIG GAIN at the radios:** not in the audio. The measured gain variation through the burst is the combined effect.
- **The band below about 200 Hz and above about 3375 Hz:** the clean TX has no energy there, so |H| is not identified.

## 7. Host, cost, data handling
- Host `ondemand-7`, c-8, $0.25/h, TTL 4 h. `do-compute clear 7` was run and `/scratch` is empty (4 KB).
- Saga audio copies: each was checked against a fresh store sha256 on the station, then deleted with `/bin/rm`. The only `.flac`/`.wav` files left in the worktree are tracked test vectors outside `local/`.
- Pulled results hold numbers, plots and logs only. The decoded `text=` lines were redacted on the host before the logs were pulled, and a pattern search for call-sign-shaped tokens over the text results finds none.
