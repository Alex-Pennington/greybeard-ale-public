# 110D Appendix D receiver on band-limited channels: loss measured and attributed

Worktree `110d-an-eq`, detached at saga/main 55183711. All builds and runs were on `ondemand-7`. Results are in `eq/results/` (host results in `eq/results/host_res/`), scripts in `eq/scripts/`, and the experiment receiver patch in `eq/results/eqx_appd_rx.diff`. Inference is marked [inf]. No station recordings were used.

## Method
- **TX:** `tools/gale_tx.py --waveform 110d` (m110d_tx built from this tree), a 26-byte neutral payload, 1 s of silence on each side, then up to 48 kHz with `resample_poly(6,1)`.
- **Channels:** `scripts/chan.py`, as 48 kHz FIRs. Realised edges are in `results/chan/chan.log`; responses are in `channels_resp.csv`.
  - F: flat.
  - S: just meets 141B 5.2.7.1 (−3 dB at 302/3046 Hz; group-delay variation exactly 1.00 ms over 575-2775 Hz).
  - A_fit/B_fit: the replay fits of leg07 (A>B) and leg08 (B>A), magnitude plus group delay.
  - A_fm/B_fm: the same magnitudes at linear phase.
  - A_lin/B_lin: the review's alignment-free |H|, linear phase.
  - N1/N2/N3: −6 dB at 2699/2499/2249 Hz, linear phase.
  - Noise: white, or the measured receive-noise colour An/Bn.
  - The A_fit group delay (7.9 ms peak to peak) comes from a fit with 8.3 dB SINAD and is probably inflated by noise [inf]. B_fit shows 2.3 ms, from a fit with 13.8 dB SINAD.
- **SNR:** signal over noise power, both in 300-3300 Hz, with the signal measured after the channel over the burst. The definition is the same on every channel.
- **RX:** 48 kHz int16. The station path (p8) is `resample_poly(1,6)`, then int16, then `m110d_rx --stream`. The 48 kHz direct path (p48) feeds `--stream` at 48 kHz.
- **PASS:** all 26 bytes right and EOM found.
- **Thresholds:** `scripts/driver.py` brackets with 8 seeds, then runs 30 fresh seeds per point at 0.5 dB steps. `scripts/analyse.py` fits a logistic by maximum likelihood and takes 95 % intervals from 600 binomial bootstrap resamples; the loss interval is the paired bootstrap difference. The full table is `results/host_res/thresh.csv` and `tables.md`; the raw decodes are `*_decodes.csv`.
- **Experiment receiver `eqx`:** environment knobs in a copy of `appd_rx.h` and `m110d_rx/main.cpp`. With no knob set, it gave decodes identical to the base build in the check runs (same bytes, EVM and taps). It prints the equaliser output SNR measured against the true symbols (`eqx_out`).

## Step 6: harness check against the reviewer (flat, p8)
| mode | 50 % | 90 % [CI] | reviewer |
|---|---|---|---|
| D7U | 6.7 | 7.9 [7.6, 8.2] | 4/4 at 9 |
| D8U | 10.1 | 11.1 [10.8, 11.4] | 4/4 at 11 |
| D10U | 16.4 | 17.5 [17.2, 17.9] | 4/4 at 19, 50 % at 17 |

The harness reproduces the reviewer's figures.

## Step 2: thresholds (90 %, dB) and loss against flat [95 % CI], p8, base receiver
| mode | F | S (141B) | N1 2700 | N2 2500 | A_fit | B_fit | B_lin |
|---|---|---|---|---|---|---|---|
| D6L | 3.7 | 5.8 (+2.1 [1.7, 2.5]) | | | | 8.2 (+4.4 [4.0, 4.9]) | |
| D7L | 8.2 | 10.8 (+2.6 [2.3, 3.0]) | | | 14.6 (+6.5 [6.0, 7.0]) | | |
| D7U | 7.9 | | | | 16.9 (+8.9 [8.3, 9.7]) | 14.1 (+6.2 [5.7, 6.8]) | |
| D8L | 10.5 | 14.8 (+4.3 [3.9, 4.8]) | | | | 18.4 (+7.9 [7.4, 8.3]) | |
| D8U | 11.1 | 14.9 (+3.8 [3.4, 4.2]) | 13.1 (+2.0 [1.5, 2.5]) | 14.3 (+3.2 [2.8, 3.6]) | | 19.8 (+8.7 [8.1, 9.3]) | 17.2 (+6.1 [5.7, 6.6]); A_lin 17.4 (+6.3) |
| D10L | 16.3 | | | | | 27.3 (+11.1 [10.6, 11.5]) | |
| D10U | 17.5 | | | | | | |

- The cells for D7U on A_fit and B_fit are the eqx build with no knobs; it decodes identically to base.
- B_fit against B_lin is the share of group delay: about 2.6 dB on D8U.
- 48 kHz direct equals the 8 kHz path. D8U F p48 gives 11.1, the same as p8. At fixed SNR (pts1) the output SNR of p48 and p8 agrees within 0.06 dB on every channel.
- EOM: on the curves at these SNRs, 0-19 decodes per curve had every payload byte right and no EOM (column `allbytes_noeom`). Most were on D10L B_fit (19 of 210) and D8L S (15). The cause was not established.

## Step 3: bounds (`results/host_res/bounds.csv`, `scripts/bounds.py`)
Loss against flat at the same 3 kHz SNR, at 12 / 20 dB, white noise:

| channel | ideal MMSE-DFE | ideal MMSE-LE | SRRC + T-spaced DFE (the receiver's structure) | finite probe, 1 probe (WID 5-10, 13) | finite probe, 4 probes averaged |
|---|---|---|---|---|---|
| S | 0.02 | 0.03 | 1.0 / 1.15 | 2.3 / 3.8 | 1.7 / 2.3 |
| A_fit | 1.6 / 2.0 | 4.6 / 6.5 | 2.3 / 2.9 | 3.9 / 7.8 | 3.6 / 7.2 |
| B_fit | 1.65 / 1.96 | 4.6 / 6.1 | 2.3 / 2.85 | 3.1 / 4.4 | 2.6 / 3.8 |
| B_lin | 1.55 / 1.8 | 4.2 / 5.3 | 2.1 / 2.5 | 2.8 / 3.4 | 2.3 / 3.0 |
| N3 (2250) | 1.5 / 1.7 | 4.2 / 5.3 | 2.0 / 2.4 | 2.7 / 3.2 | 2.2 / 2.7 |

- With the measured noise colour (Bn), the ideal DFE loss is 2.2-2.4 dB.
- Frame lengths from the standard (Tables D-XI, D-XII, D-XXI; pages rendered in `results/std/`):
  - WID 5-10 and 13: U = 256, K = 32, base L = 16. The probe resolves at most 16 delays (span ≤ K−L).
  - WID 11-12: U = 360, K = 24, L = 13.
- The finite-probe bound treats unmodelled taps and estimation error as white noise [inf: an approximation].

## Step 4: attribution (90 % thresholds, eqx build, p8)
| mode / channel | base | genie channel (4a) | genie decisions (4b) | both | bound: SRRC-T DFE loss |
|---|---|---|---|---|---|
| D7U A_fit | 16.9 | 13.3 (−3.5) | 12.1 (−4.7) | 9.5 (−7.4); flat-genie 7.2, so +2.3 | 2.3-2.9 |
| D7U B_fit | 14.1 | 12.2 (−1.9) | 10.0 (−4.1) | 8.6 (−5.5); +1.4 against flat-genie | 2.3-2.9 |
| D8U A_fit | > 21 (not finished) | 21.2 | 16.7 | 14.5; +3.6 | |
| D8U B_fit | 19.8 | 17.2 (−2.7) | 14.6 (−5.2) | 12.7 (−7.2); +1.8 | 2.3-2.9 |
| D10U B_fit | not finished | not finished | 21.6 | 20.4; +3.75 | 2.85 |

- The genies are in `appd_rx.h` (see the diff): `genie_fit` is a dense data-aided least-squares CIR on −8..24 from true symbols; `decide_fb` feeds the true symbols back.
- The combination genie decisions + dense probe support −3:8 + CIR averaging gave 11.3 (D7U B), 16.2 (D8U B) and 24.1 (D10U B).

**Fixed-SNR output SNR at the slicer** (`pts1_summary.txt`, 8 seeds; e.g. B_fit, D8U at 17 dB, where flat gives 16.97 and the SRRC-T bound about 14.4):
- base 9.45; genie channel 11.34; genie decisions 13.18; both 14.86.
- Genie channel span: 8 taps 10.95, 16 taps 10.99, 24 taps 11.14, 32 taps 11.27. The base support is 4 taps (−1..2).

**The main mechanism is the decision-feedback path running on wrong decisions.**
- At threshold the slicer SER is 10-35 % (column `out_ser`).
- Correct feedback alone recovers 4.1-5.2 dB of the 6-9 dB loss.
- The channel estimate (sparse, thresholded probe support; `appd_rx.h:1493-1611` and `1606`) is second, at 1.9-3.5 dB.
- The two overlap. With both genies the receiver sits 1.4-3.6 dB above flat, at or under the SRRC-T bound.
- The sparse support also limits error propagation: a denser probe support without correct decisions was worse (sup −3:8 at 9.66 against 9.87 base on D7U B). It only pays once decisions are right.

**Practical knobs** (output SNR, D7U/D8U/D10U on A_fit/B_fit/A_lin):
- 4c: support threshold ×0 makes `setup_eq` fail (every class counts as significant). ×0.25 loses 0.7-2 dB. Forced dense probe supports: span 15 is not estimable (needs nobs ≥ taps+2); −3:8 loses up to 0.7 dB; −2:5 gains up to 0.7 dB on B and nothing on A.
- 4c, feed-forward against feedback: the block DFE's feed-forward is the whole block (`appd_eq.h:157-226`), and its feedback span equals the modelled CIR span. So only the pre-cursor and post-cursor support were varied. With the genie, post-cursor −2:13 beats pre-cursor −13:2 by 0.5-2.4 dB.
- 4d: SRRC + T-spaced against the ideal matched filter costs 0.6-0.9 dB on A/B and 1.0-1.15 dB on S (bound only; no T/2 equaliser was built). A genie linear MMSE pre-filter from the true channel (`pre`) gained +2.2 dB on A_fit, about 0 on B_fit, and lost 0.6-4 dB on A_lin and D10U.
- 4e: a rotation-aligned average of probe CIRs over ±1..3 probes lost 0.1-15 dB (`pts3_summary.txt`). Averaging over ±3 with support −2:5 gained ≤ 0.6 dB at fixed SNR but lost 0.3-19 dB at threshold (run4). Not a recovery in this form [inf: noisy per-probe rotation estimates].
- 4f: timing offsets of ±2..8 samples at sps 20 moved the output SNR by −1.4..+1.5 dB with no consistent best phase (8 seeds; noise-level).
- 4g: λ ×0.25 and ×4 were both worse (0.1-1.4 dB). The estimate `appd_rx.h:1734` is near its best.
- 4h: the 48 kHz path equals the 8 kHz path (above).
- 4i: soft modes 1 and 2 do not change equaliser output. Pass counts were within seed noise (8 seeds); no threshold was run.
- 4j: see the EOM counts above. The reason for the missed EOMs was not determined.

## Step 5: compression and phase wander (`pts2_summary.txt`, 30 seeds per cell)
D8U on A_fit at 21.7 dB:

| condition | passes of 30 |
|---|---|
| no impairment | 4 |
| compression 0.5 / 1 / 2 dB | 6 / 4 / 4 |
| compression 3 dB | 1 |
| compression 4 dB and up | 0 |
| wander 2 / 4 deg rms | 5 / 6 |
| wander 8 / 16 / 33 deg rms | 2 / 1 / 0 |

- The fitted A>B channel alone fails this leg at its SNR. Its threshold is above 21 dB, while A_lin gives 17.4.
- So that leg's failure is accounted for by the fitted group delay [inf: whose size may be inflated by the low-SINAD fit]. Compression and wander are not needed.

D8L on B_fit:

| condition | passes at 18.5 dB | passes at 20.5 dB |
|---|---|---|
| no impairment | 25 | 30 |
| compression up to 3 dB | 25 | 30 |
| compression 4 dB | 21 | 30 |
| compression 6 dB | 6 | 25 |
| wander 22-33 deg rms | 19 | 28-30 |
| wander 45 deg rms | 8 | 23 |
| wander 60 deg rms | 4 | 13 |
| 3 dB compression + 33 deg | 11 | 25 |
| 6 dB compression + 45 deg | 1 | 4 |

- Measured-size wander (22-33 deg) plus 3 dB of compression fails about two thirds of decodes at 18.5 dB.
- To fail reliably at 20.5 dB takes about 6 dB of compression plus 45 deg of wander.

## Not reached
- Step 2: the curves on A_lin/B_lin/N1-N3/An/Bn for WID 6, 7 and 10, the S curves for the U modes other than D8U, D10U on A/S, and D6U throughout.
- WID 5, 9, 11, 12 and 13 on every channel (runs stopped at 14:45Z).
- The 4c-4j thresholds (only fixed-SNR output SNR was measured), a T/2 fractionally spaced equaliser, a decision-directed dense CIR, and a soft or turbo feedback receiver.
