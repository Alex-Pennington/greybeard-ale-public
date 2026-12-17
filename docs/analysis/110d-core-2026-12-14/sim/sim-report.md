# 110D Appendix D modem: TX into RX channel sweep

Host: do-compute `ondemand-6`, c-16, 16 cores. Code: `third_party/m110-modem/` from saga/main `b6808e64`, built Release (-O2) on the host.
Tools: `m110d_tx`, `m110d_rx`, `m110d_chan`. My code is glue only: `sim/scripts/chanimp.py` (impairments), `sweep.py` (driver), `report*.py`.
Every row of every CSV in `sim/results/` is one run. Raw receiver output for every run is in `sim/results/logs/*.jsonl.gz`.
Nothing here is a station recording. No frequencies or call signs are used.

## Method and what the numbers mean

- Payload: the live walk sends `PAYLOAD STEP <mode> <n> T<tag>` (`apps/gale-web/e2e-roundtrip/payload-air.ts:24-25,35`), about 25 to 27 bytes. I used `PAYLOAD STEP D<n><il> 1 T7K3QZ` (25 to 27 B). "pl260" is that text padded with seeded printable characters to 260 B. One check uses 6000 B. Whether the live path adds framing bytes around the text is not established here (inference: it does not, from the comment at `payload-air.ts:6`).
- TX at 48 kHz, 16-bit, `--peak 0.5` (default). 1 s of silence before and after the burst, added by me before the impairments. Impaired audio is quantised to 16 bits.
- Outcome OK means the decoded bytes equal the sent bytes exactly. WRONG means a payload was decoded but the bytes differ. The receiver's `reencode_agree`, `probe_quality`, `eq_snr_db`, `evm_db` and other fields are in the `diag` column.
- Modes: `whole` = `m110d_rx file.wav`. `stream` = `m110d_rx --stream` with the WAV on stdin, header lengths 0xFFFFFFFF, written in 0.1 s pieces as fast as the pipe takes them. The receiver reads stdin in 0.1 s pieces itself (`appd_stream.h` header), so write pacing should not change the result (inference). I checked it: 9 modes at real-time pace gave byte-exact decodes (`results/realtime_pace1.csv`).
- Seeds: 0 for deterministic impairments. AWGN: coarse 3 dB grid with 2 seeds, then 1 dB steps within 2 dB of the first all-OK point with 4 seeds. "all-OK from X dB" = lowest tested SNR such that every tested seed at that and at every higher tested SNR is byte-exact.
- SNR: signal power averaged over the burst samples at the point where noise is added, noise power in 3 kHz (white noise, one-sided PSD times 3000 Hz). Cross-check against `m110d_chan --snr` (same definition): `results/xcheck_chan_awgn.csv`. At 6 seeds, D3L is 6/6 at -3 dB (mine all-OK from -3), D6L 6/6 at 5 (mine 4), D9L 6/6 at 14 (mine 13), D12L 6/6 at 25 (mine 23). D0L is 6/6 down to -10 dB on chan (mine all-OK from -8). The two agree to within about 2 dB.
- Impairment order in the combined case: TX soft clip, TX band-pass, carrier offset, noise, RX band-pass, clock offset.
- Convention: positive ppm = more samples, lower tones (as `m110d_chan --ppm`).

## Self-checks of my impairments (`results/checks.txt`)

- Resampler (cubic spline over the whole burst): on tones at 300, 1800, 3300 Hz and ppm -200..+200 the error against the analytic tone is -168 dB, -105 dB and -84 dB re tone. The tone frequency matches f/(1+eps) to 0.01 Hz. The worst error (-84 dB at 3300 Hz) is far below the noise floor of every case here.
- Frequency shift (analytic signal): tone moved by the commanded shift to 0.001 Hz, error below -219 dB.
- Soft clip: `y = c*tanh(x/c)`, drive set so a two-tone test (1000 and 1100 Hz, summed peak = burst peak) gives IM3 of exactly -40, -35, -30, -25, -20 dB (peak/clip = 0.406, 0.549, 0.752, 1.056, 1.560). Hard clip at 1, 2, 3 dB below peak measured IM3 -37.3, -27.6, -22.6 dB on the same test.
- IIR filter: 4th-order elliptic band-pass (8 poles), 0.5 dB ripple, 40 dB stop band, causal. Group delay at 300, 400, 600, 1000, 1800, 2600, 2900, 3300 Hz for 300-3300: 5320, 1234, 568, 239, 207, 208, 269, 499 us; for 300-2700: 5544, 1291, 597, 277, 261, 542, 500, 170 us (full list in `checks.txt`, `checks_fir.txt`).
- FIR: linear phase, 4001 taps, built from the IIR's magnitude. Pass-band magnitude within 0.10 to 0.24 dB of the IIR, within 0.7 dB over the wider range where the IIR magnitude is above -30 dB.
- Tilt: gain in dB linear in frequency, `tilt` dB across 300-3300 Hz (positive tilt raises the top), linear phase.

## Selftests and existing tests (on the host)

- `m110d_rx --selftest`: `selftest_mismatches=0`.
- `m110d_chan --selftest`: `selftest: PASS`.
- `ctest -L 110d`: 3 of 3 passed (`test_appd_preamble`, `appd_interop_quick`, `appa_lan_110d`), `results/ctest_110d.log`. I did not run the full ctest suite.

## Baseline (clean channel, 26 B)

55 mode pairs (WID 0 has no ultra-short; the transmitter refuses it, so D0U does not exist).

| case | runs | byte-exact |
|---|---|---|
| 48 kHz, whole file | 55 | 55 |
| 48 kHz, stream | 55 | 55 |
| 48 kHz, stream, 5 s lead and 5 s tail with white noise at 30 dB SNR throughout | 55 | 55 |
| same, whole file | 55 | 55 |
| 8 kHz (TX `--rate 8000`), whole file | 55 | 55 |
| 8 kHz, stream | 55 | 55 |

No clean-channel failure. Files: `base_pl26.csv`, `base_8k.csv`. Burst lengths (26 B / 260 B, seconds) are in `burst_seconds.txt`.
For WID 6 to 13 the 26 B and 260 B bursts have the same length for most interleavers (the data fits in one block); only WID 0 to 5 get longer. The 6000 B run below makes D11 and D12 bursts longer for U, S, M.

## Per-impairment results

For each sweep the list names every mode that was not byte-exact, per value; `w` = whole, `s` = stream. Modes not named were byte-exact at every value, in both modes. Value lists: carrier offset 0, +-1, 2, 5, 10, 20, 40, 75 Hz; clock 0, +-5, 10, 20, 50, 100, 200 ppm; band edges as named; level -40 to 0 dBFS peak; gain ramp +-3, +-6 dB across the burst; stream leads 0, 0.013, 0.05, 0.37, 1.234, 2.5, 7.77 s of silence and noise at -10 dB (3 kHz, relative to the signal) before the burst (3 s and 20 s, 2 seeds), none during the burst.

### clock offset (ppm_pl26)
clock offset: 1430 runs, 0 not byte-exact.


### carrier offset (cfo_pl26)
carrier offset: 1650 runs, 0 not byte-exact.


### band-limiting and tilt (band_pl26)
band-limiting and tilt: 2420 runs, 16 not byte-exact.
- iir_300-2700: D12S(ws)
- iir_400-3300: D12U(ws), D12S(ws), D12L(ws)
- iir_500-3300: D12U(ws), D12S(ws), D12M(ws), D12L(ws)
outcome kinds: {'WRONG': 16}


### TX non-linearity (nl_pl26)
TX non-linearity: 880 runs, 8 not byte-exact.
- soft_imd-20: D12U(ws), D12S(ws), D12M(ws), D12L(ws)
outcome kinds: {'WRONG': 8}


### level and gain ramp (level_pl26)
level and gain ramp: 1210 runs, 0 not byte-exact.


### stream lead conditions (lead_pl26)
stream lead conditions: 605 runs, 0 not byte-exact.


### band-limiting 260 B (WID 10-12) (band_pl260)
band-limiting 260 B (WID 10-12): 528 runs, 18 not byte-exact.
- iir_300-2700: D12S(ws), D12L(ws)
- iir_400-3300: D12S(ws), D12M(ws), D12L(ws)
- iir_500-3300: D12U(ws), D12S(ws), D12M(ws), D12L(ws)
outcome kinds: {'WRONG': 18}


### TX non-linearity 260 B (WID 10-12) (nl_pl260)
TX non-linearity 260 B (WID 10-12): 192 runs, 8 not byte-exact.
- soft_imd-20: D12U(ws), D12S(ws), D12M(ws), D12L(ws)
outcome kinds: {'WRONG': 8}


### AWGN, 26 B (SNR in 3 kHz, dB: lowest value from which every tested value at or above it decodes byte-exact)
| mode | whole: all-OK from (dB) | whole: >=50% from | stream: all-OK from | stream: >=50% from | lowest SNR tested | highest tested |
|---|---|---|---|---|---|---|
| D0S | -9 | -10 | -7 | -8 | -12 | 45 |
| D0M | -8 | -9 | -8 | -9 | -12 | 45 |
| D0L | -8 | -9 | -5 | -9 | -12 | 45 |
| D1U | -6 | -7 | -6 | -7 | -12 | 45 |
| D1S | -6 | -7 | -6 | -7 | -12 | 45 |
| D1M | -6 | -8 | -6 | -8 | -12 | 45 |
| D1L | -4 | -7 | -4 | -7 | -12 | 45 |
| D2U | -3 | -4 | -3 | -4 | -12 | 45 |
| D2S | -4 | -4 | -4 | -4 | -12 | 45 |
| D2M | -4 | -5 | -4 | -5 | -12 | 45 |
| D2L | -3 | -4 | -3 | -4 | -12 | 45 |
| D3U | -2 | -2 | -2 | -2 | -12 | 45 |
| D3S | -3 | -3 | -3 | -3 | -12 | 45 |
| D3M | -3 | -3 | -3 | -3 | -12 | 45 |
| D3L | -3 | -3 | -3 | -3 | -12 | 45 |
| D4U | 1 | 0 | 1 | 0 | -12 | 45 |
| D4S | 1 | 0 | 1 | 0 | -12 | 45 |
| D4M | 0 | -1 | 0 | -1 | -12 | 45 |
| D4L | 1 | 0 | 1 | 0 | -12 | 45 |
| D5U | 2 | 1 | 2 | 1 | -12 | 45 |
| D5S | 2 | 1 | 2 | 1 | -12 | 45 |
| D5M | 1 | 0 | 1 | 0 | -12 | 45 |
| D5L | 1 | 0 | 1 | 0 | -12 | 45 |
| D6U | 5 | 3 | 5 | 5 | -12 | 45 |
| D6S | 5 | 3 | 5 | 3 | -12 | 45 |
| D6M | 4 | 4 | 4 | 4 | -12 | 45 |
| D6L | 4 | 3 | 4 | 3 | -12 | 45 |
| D7U | 9 | 7 | 9 | 7 | -12 | 45 |
| D7S | 9 | 8 | 9 | 8 | -12 | 45 |
| D7M | 8 | 6 | 8 | 6 | -12 | 45 |
| D7L | 9 | 7 | 9 | 7 | -12 | 45 |
| D8U | 12 | 10 | 12 | 10 | -12 | 45 |
| D8S | 11 | 10 | 11 | 10 | -12 | 45 |
| D8M | 10 | 9 | 10 | 9 | -12 | 45 |
| D8L | 11 | 10 | 11 | 10 | -12 | 45 |
| D9U | 16 | 14 | 15 | 14 | -12 | 45 |
| D9S | 15 | 14 | 15 | 14 | -12 | 45 |
| D9M | 13 | 13 | 13 | 13 | -12 | 45 |
| D9L | 13 | 12 | 13 | 12 | -12 | 45 |
| D10U | 17 | 17 | 18 | 17 | -12 | 45 |
| D10S | 17 | 15 | 17 | 15 | -12 | 45 |
| D10M | 17 | 15 | 17 | 15 | -12 | 45 |
| D10L | 16 | 15 | 16 | 15 | -12 | 45 |
| D11U | 20 | 19 | 20 | 19 | -12 | 45 |
| D11S | 21 | 19 | 21 | 19 | -12 | 45 |
| D11M | 19 | 18 | 19 | 18 | -12 | 45 |
| D11L | 19 | 19 | 19 | 19 | -12 | 45 |
| D12U | 26 | 26 | 26 | 26 | -12 | 45 |
| D12S | 26 | 24 | 26 | 24 | -12 | 45 |
| D12M | 24 | 24 | 24 | 24 | -12 | 45 |
| D12L | 23 | 23 | 23 | 23 | -12 | 45 |
| D13U | 3 | 1 | 3 | 2 | -12 | 45 |
| D13S | 2 | 1 | 2 | 1 | -12 | 45 |
| D13M | 3 | 2 | 3 | 2 | -12 | 45 |
| D13L | 3 | 1 | 3 | 1 | -12 | 45 |

### Combined case, 300-2700 Hz IIR at both ends, 26 B
| mode | whole: all-OK from (dB) | whole: >=50% from | stream: all-OK from | stream: >=50% from | lowest SNR tested | highest tested |
|---|---|---|---|---|---|---|
| D0S | -5 | -8 | -5 | -8 | -8 | 51 |
| D0M | -8 | -8 | -8 | -8 | -8 | 51 |
| D0L | -8 | -8 | -5 | -8 | -8 | 51 |
| D1U | -5 | -7 | -5 | -7 | -8 | 51 |
| D1S | -4 | -7 | -4 | -7 | -8 | 51 |
| D1M | -6 | -8 | -6 | -8 | -8 | 51 |
| D1L | -7 | -8 | -7 | -8 | -8 | 51 |
| D2U | -4 | -4 | -4 | -4 | -6 | 51 |
| D2S | -3 | -4 | -3 | -4 | -6 | 51 |
| D2M | -5 | -5 | -5 | -5 | -6 | 51 |
| D2L | -4 | -4 | -4 | -4 | -6 | 51 |
| D3U | -2 | -3 | -2 | -3 | -6 | 51 |
| D3S | -3 | -4 | -3 | -4 | -6 | 51 |
| D3M | -2 | -3 | -2 | -3 | -6 | 51 |
| D3L | -3 | -3 | -3 | -3 | -6 | 51 |
| D4U | 1 | 1 | 1 | 1 | -6 | 51 |
| D4S | 1 | 0 | 1 | 0 | -6 | 51 |
| D4M | 1 | 1 | 1 | 1 | -6 | 51 |
| D4L | 2 | 0 | 2 | 0 | -6 | 51 |
| D5U | 3 | 1 | 3 | 1 | -6 | 51 |
| D5S | 3 | 1 | 3 | 1 | -6 | 51 |
| D5M | 2 | 1 | 2 | 1 | -6 | 51 |
| D5L | 3 | 1 | 3 | 1 | -6 | 51 |
| D6U | 7 | 4 | 6 | 4 | -6 | 51 |
| D6S | 5 | 5 | 5 | 5 | -6 | 51 |
| D6M | 6 | 4 | 6 | 4 | -6 | 51 |
| D6L | 6 | 5 | 6 | 5 | -6 | 51 |
| D7U | 11 | 10 | 10 | 10 | -6 | 51 |
| D7S | 11 | 9 | 11 | 9 | -6 | 51 |
| D7M | 11 | 9 | 11 | 9 | -6 | 51 |
| D7L | 11 | 10 | 11 | 10 | -6 | 51 |
| D8U | 15 | 12 | 14 | 12 | -6 | 51 |
| D8S | 12 | 12 | 12 | 12 | -6 | 51 |
| D8M | 13 | 12 | 13 | 12 | -6 | 51 |
| D8L | 13 | 11 | 13 | 11 | -6 | 51 |
| D9U | 18 | 15 | 16 | 14 | -6 | 51 |
| D9S | 17 | 16 | 17 | 16 | -6 | 51 |
| D9M | 17 | 15 | 17 | 15 | -6 | 51 |
| D9L | 17 | 15 | 17 | 15 | -6 | 51 |
| D10U | 21 | 18 | 20 | 19 | -6 | 51 |
| D10S | 19 | 18 | 19 | 18 | -6 | 51 |
| D10M | 20 | 19 | 20 | 19 | -6 | 51 |
| D10L | 19 | 17 | 19 | 17 | -6 | 51 |
| D11U | 30 | 24 | 30 | 24 | -6 | 51 |
| D11S | 26 | 23 | 26 | 23 | -6 | 51 |
| D11M | 24 | 21 | 24 | 21 | -6 | 51 |
| D11L | 23 | 21 | 23 | 21 | -6 | 51 |
| D12U | 37 | 37 | 42 | 39 | -6 | 51 |
| D12S | never (to 51.0) | 51 | never (to 51.0) | 51 | -6 | 51 |
| D12M | never (to 51.0) | never | never (to 51.0) | never | -6 | 51 |
| D12L | 36 | 32 | 36 | 32 | -6 | 51 |
| D13U | 3 | 3 | 5 | 3 | -6 | 51 |
| D13S | 3 | 2 | 3 | 2 | -6 | 51 |
| D13M | 3 | 2 | 3 | 2 | -6 | 51 |
| D13L | 3 | 2 | 3 | 2 | -6 | 51 |

### Combined case, 300-2900 Hz IIR at both ends, 26 B
| mode | whole: all-OK from (dB) | whole: >=50% from | stream: all-OK from | stream: >=50% from | lowest SNR tested | highest tested |
|---|---|---|---|---|---|---|
| D0S | -8 | -8 | -8 | -8 | -8 | 51 |
| D0M | -8 | -8 | -8 | -8 | -8 | 51 |
| D0L | -4 | -8 | -8 | -8 | -8 | 51 |
| D1U | -5 | -6 | -5 | -6 | -6 | 51 |
| D1S | -6 | -7 | -6 | -7 | -8 | 51 |
| D1M | -4 | -8 | -7 | -8 | -8 | 51 |
| D1L | -6 | -7 | -6 | -7 | -8 | 51 |
| D2U | -4 | -5 | -4 | -5 | -6 | 51 |
| D2S | -4 | -5 | -4 | -5 | -6 | 51 |
| D2M | -4 | -5 | -4 | -5 | -6 | 51 |
| D2L | -4 | -4 | -4 | -4 | -8 | 51 |
| D3U | -3 | -4 | -3 | -4 | -6 | 51 |
| D3S | -3 | -4 | -3 | -4 | -6 | 51 |
| D3M | -3 | -3 | -3 | -3 | -6 | 51 |
| D3L | -3 | -3 | -3 | -3 | -6 | 51 |
| D4U | 1 | 0 | 1 | 0 | -6 | 51 |
| D4S | 1 | 0 | 1 | 0 | -6 | 51 |
| D4M | 1 | 0 | 1 | 0 | -6 | 51 |
| D4L | 1 | 0 | 1 | 0 | -6 | 51 |
| D5U | 1 | 0 | 1 | 0 | -6 | 51 |
| D5S | 2 | 1 | 2 | 1 | -6 | 51 |
| D5M | 2 | 0 | 2 | 0 | -6 | 51 |
| D5L | 2 | 2 | 2 | 2 | -6 | 51 |
| D6U | 4 | 3 | 4 | 3 | -6 | 51 |
| D6S | 6 | 5 | 6 | 5 | -6 | 51 |
| D6M | 5 | 5 | 5 | 5 | -6 | 51 |
| D6L | 6 | 5 | 6 | 5 | -6 | 51 |
| D7U | 10 | 8 | 10 | 8 | -6 | 51 |
| D7S | 9 | 8 | 9 | 8 | -6 | 51 |
| D7M | 9 | 8 | 9 | 8 | -6 | 51 |
| D7L | 9 | 8 | 9 | 8 | -6 | 51 |
| D8U | 13 | 12 | 14 | 12 | -6 | 51 |
| D8S | 13 | 11 | 13 | 11 | -6 | 51 |
| D8M | 12 | 11 | 12 | 11 | -6 | 51 |
| D8L | 11 | 10 | 11 | 10 | -6 | 51 |
| D9U | 16 | 15 | 16 | 15 | -6 | 51 |
| D9S | 16 | 16 | 16 | 16 | -6 | 51 |
| D9M | 15 | 13 | 15 | 13 | -6 | 51 |
| D9L | 15 | 14 | 15 | 14 | -6 | 51 |
| D10U | 19 | 18 | 19 | 17 | -6 | 51 |
| D10S | 20 | 18 | 20 | 18 | -6 | 51 |
| D10M | 18 | 17 | 18 | 17 | -6 | 51 |
| D10L | 17 | 17 | 17 | 17 | -6 | 51 |
| D11U | 23 | 21 | 23 | 23 | -6 | 51 |
| D11S | 22 | 21 | 22 | 21 | -6 | 51 |
| D11M | 20 | 20 | 20 | 20 | -6 | 51 |
| D11L | 20 | 20 | 20 | 20 | -6 | 51 |
| D12U | 33 | 28 | 33 | 28 | -6 | 51 |
| D12S | never (to 51.0) | never | never (to 51.0) | never | -6 | 51 |
| D12M | never (to 51.0) | never | never (to 51.0) | never | -6 | 51 |
| D12L | 37 | 30 | 37 | 30 | -6 | 51 |
| D13U | 2 | 2 | 4 | 3 | -6 | 51 |
| D13S | 4 | 3 | 4 | 3 | -6 | 51 |
| D13M | 3 | 1 | 3 | 1 | -6 | 51 |
| D13L | 3 | 1 | 3 | 1 | -6 | 51 |

### AWGN, 260 B vs 26 B (all-OK-from dB)
| mode | pl26 whole | pl26 stream | pl260 whole | pl260 stream |
|---|---|---|---|---|
| D0S | -9 | -7 | -8 | -8 |
| D0M | -8 | -8 | -8 | -8 |
| D0L | -8 | -5 | -9 | -8 |
| D6L | 4 | 4 | 5 | 5 |
| D10U | 17 | 18 | 19 | 19 |
| D10S | 17 | 17 | 20 | 20 |
| D10M | 17 | 17 | 18 | 18 |
| D10L | 16 | 16 | 18 | 18 |
| D11U | 20 | 20 | 21 | 21 |
| D11S | 21 | 21 | 22 | 22 |
| D11M | 19 | 19 | 20 | 20 |
| D11L | 19 | 19 | 20 | 20 |
| D12U | 26 | 26 | 28 | 28 |
| D12S | 26 | 26 | 27 | 27 |
| D12M | 24 | 24 | 26 | 26 |
| D12L | 23 | 23 | 26 | 26 |
| D13L | 3 | 3 | 3 | 3 |

### Combined 300-2700, 260 B vs 26 B
| mode | pl26 whole | pl26 stream | pl260 whole | pl260 stream |
|---|---|---|---|---|
| D6L | 6 | 6 | 6 | 6 |
| D10U | 21 | 20 | 23 | 23 |
| D10S | 19 | 19 | 21 | 21 |
| D10M | 20 | 20 | 21 | 21 |
| D10L | 19 | 19 | 20 | 20 |
| D11U | 30 | 30 | 28 | 28 |
| D11S | 26 | 26 | 29 | 29 |
| D11M | 24 | 24 | 24 | 24 |
| D11L | 23 | 23 | 24 | 24 |
| D12U | 37 | 42 | never | never |
| D12S | never | never | never | never |
| D12M | never | never | never | never |
| D12L | 36 | 36 | never | never |
| D13L | 3 | 3 | 4 | 4 |

### Combined 300-2900, 260 B vs 26 B
| mode | pl26 whole | pl26 stream | pl260 whole | pl260 stream |
|---|---|---|---|---|
| D6L | 6 | 6 | 6 | 6 |
| D10U | 19 | 19 | 20 | 20 |
| D10S | 20 | 20 | 20 | 20 |
| D10M | 18 | 18 | 20 | 20 |
| D10L | 17 | 17 | 20 | 20 |
| D11U | 23 | 23 | 23 | 23 |
| D11S | 22 | 22 | 25 | 25 |
| D11M | 20 | 20 | 24 | 24 |
| D11L | 20 | 20 | 23 | 23 |
| D12U | 33 | 33 | 36 | 33 |
| D12S | never | never | 41 | 41 |
| D12M | never | never | never | never |
| D12L | 37 | 37 | 45 | 45 |
| D13L | 3 | 3 | 4 | 4 |


## Long payload (6000 B, WID 11 and 12, one seed)

`sim/results/long_pl6000_summary.txt`. Cell = whole, stream. Longer bursts for U, S, M (D11 5-6 s, D12 4-6 s); L is the same 11 s block.

| chain | D11U | D11S | D11M | D11L | D12U | D12S | D12M | D12L |
|---|---|---|---|---|---|---|---|---|
| soft_imd-20 | ++ | ++ | ++ | ++ | -- | -- | -- | -- |
| soft_imd-25 | ++ | ++ | ++ | ++ | ++ | ++ | ++ | ++ |
| clean | ++ | ++ | ++ | ++ | ++ | ++ | ++ | ++ |
| fir_500-3300 | ++ | ++ | ++ | ++ | ++ | ++ | ++ | ++ |
| iir_300-2900 | ++ | ++ | ++ | ++ | ++ | ++ | ++ | ++ |
| iir_300-2700 | ++ | ++ | ++ | ++ | -- | -- | -- | -- |
| iir_500-3300 | -- | ++ | -- | ++ | -- | -- | -- | -- |
| iir_400-3300 | ++ | ++ | ++ | ++ | -- | -- | -- | -- |
| fir_400-3300 | ++ | ++ | ++ | ++ | ++ | ++ | ++ | ++ |
| fir_300-2900 | ++ | ++ | ++ | ++ | ++ | ++ | ++ | ++ |
| fir_300-2700 | ++ | ++ | ++ | ++ | ++ | ++ | ++ | ++ |
| combo_fir_300-2900_snr36 | ++ | ++ | ++ | ++ | ++ | ++ | ++ | ++ |
| combo_iir_300-2900_snr36 | ++ | ++ | ++ | ++ | -- | -- | -- | -- |
| combo_fir_300-2900_snr30 | ++ | ++ | ++ | ++ | ++ | ++ | -- | -- |
| combo_iir_300-2900_snr30 | ++ | ++ | ++ | ++ | -- | -- | -- | -- |
| combo_iir_300-2900_snr42 | ++ | ++ | ++ | ++ | -- | -- | -- | -- |
| combo_fir_300-2900_snr42 | ++ | ++ | ++ | ++ | ++ | ++ | ++ | ++ |
| combo_fir_300-2900_snr50 | ++ | ++ | ++ | ++ | ++ | ++ | ++ | ++ |
| combo_iir_300-2900_snr50 | ++ | ++ | ++ | ++ | -- | -- | -- | -- |

Reading: D12 under the IIR band-pass fails at every interleaver at 300-2700 and 400-3300, and in the combined chain at 36 to 50 dB SNR. The linear-phase FIR of the same magnitude decodes all of those. D11 with the 500-3300 IIR now fails for U and M (it passed at 26 B and 260 B). The soft-clip result is the same as at 26 B.
The "FIR passes, IIR fails" contrast is the evidence that group delay (phase), not magnitude, is what these two waveforms do not tolerate. That is an inference from one filter family; I did not vary the IIR order or ripple.

## FIR versus IIR in the combined case (D11 and D12, 26 B, 3 seeds, whole)

Chain: soft clip IMD -30, 300-2700 FIR at both ends, 3 Hz, 30 ppm, noise. `results/combo_fir_hi2700.csv`. D11 all modes 3/3 from 24 dB up. D12 all modes 3/3 from 30 dB up (24 dB: 0 to 1 of 3). The same chain with the IIR: D12S and D12M never decode up to 51 dB, D12U needs 37 dB (whole) and D12L 36 dB.

## Clean-channel failures and reproducing commands

None on the clean channel. The smallest failing cases are on a plain band-pass with no noise, using repo tools only (`results/repro_chan.txt`, 176 combinations of D10-D13 x interleaver x band-pass x order; D10, D11, D13 pass all of them, and all D10-D13 pass with no band-pass):

```
m110d_tx --wid 12 --interleaver s --text "PAYLOAD STEP D12S 1 T7K3QZ" --lead 1 --tail 1 -o t.wav
m110d_chan --bandpass 300:2900:8 t.wav c.wav
m110d_rx c.wav
```
Result: acquired, WID and interleaver read, `payload=decoded`, `reencode_agree=0.9796`, text corrupted from byte 0. `m110d_chan --bandpass` is a Butterworth filter, -3 dB at the edges, order given per edge. Failing combinations (all D12, no noise, 26 B, whole file):

- order 8: 300:2600, 300:2700 and 300:2900 fail D12U, D12S, D12M, D12L; 500:3300 fails D12U, D12S, D12M; 400:3300 fails D12L.
- order 4: only 500:3300 on D12L fails.
- Every other combination passes, including all D10, D11 and D13 cases and every case with no band-pass. Exact outputs are in the file.

## Not done

- Burst-length test: 6000 B only for D11 and D12 (one seed); 260 B for WID 10-12 and a handful of others. The first three findings were repeated, not every sweep.
- AWGN, combined chain and the 260 B tables use 2 to 4 seeds per SNR; thresholds have about +-1 dB of seed noise.
- Impairments were applied one family at a time except the combined case. I did not run noise together with each single impairment (no "frequency offset at 15 dB SNR" cells).
- Only elliptic order 4 was used for the IIR. No fading, multipath, or sound-card effects.
- The stream tests feed whole bursts. A live feed with an unknown start (burst in progress when the receiver starts) was not tested. A burst starting mid-chunk was tested via the lead offsets.
- Only 16-bit PCM was used.
- The soft-clip IMD was measured on a two-tone signal; the modem signal's own IMD was not measured.
