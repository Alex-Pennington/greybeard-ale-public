# 110D A>B residual decomposition (2026-12-14)

Worktree `110d-an-dist`, detached at saga/main `7f79126a`. A = Gangleri (FT-897D), B = Har (FT-857D through the 857Draws unit).
All DSP ran on `ondemand-6` (c-8). Results: `dist/results/host_res/` (tables `tables.md`, per-leg JSON, CSV, PNG, logs).
Scripts: `dist/scripts/` (`dist.py`, `extra.py`, `val_dist.py`, `locate.py`, `table_dist.py`, `ratio.py`; `fitlib.py`, `lib.py`,
`payloads.py`, `sim.py` copied unchanged from the replay and post-move work). No audio, call signs, RF frequencies or channel names here.
Inference is marked **[inf]**.

## 0. Inputs and method
- Ten store segments, copied with neutral names, sha256 equal to the store at copy (`results/copy_sha_start.txt`) and at the end
  (`results/copy_sha_end.txt`). Private map: `dist/captures/MAP.private`.
  Legs: post-move A>B h1 D6L, h2 D7U, h3 D8U, h4 D8L; pre-move A>B h5 D7U (replay leg03), h6 D8U (leg05); post-move B>A
  g1 D6L, g2 D7U, g3 D8U; pre-move B>A g4 D8U (leg06). Post-move D8L B>A was keyed after the last closed Gangleri segment
  (13:23:04Z, 405 s), so no recording exists for it in the store: NOT DETERMINABLE.
- Payloads: rebuilt from the sent sha12 (`payloads.py`, unchanged), all found. g1 and g2 (passing, no sha in the harness record)
  take the bytes from their own exact decode (EOM 1, 26 B, `res/locate.json`).
- Burst position: `m110d_rx` on the 8 kHz field path of the whole segment (`locate.py`, `res/locate.log`).
- Linear stage: `fitlib.fit_burst` unchanged (alignment, clock, CFO, FIR order by 2-fold CV, 50 ms tracked refit).
  `dist.py` copies its alignment step for step and then scores each model on the half of the burst it was not fitted on
  (contiguous halves, both ways). SINAD = signal / residual in 180-3420 Hz. Long (L) bursts are first divided by the same
  50 ms complex gain fitlib uses (its step 6), so the slow carrier wander does not dominate; this is marked `detracked_50ms`.
- Time-varying gains are scored leave-one-out: window k gets the mean of the estimates of windows k-1 and k+1.
- Noise reference for every series and spectrum: the unkeyed noise before the burst, or Gaussian noise with that PSD run
  through the same estimator.

## 1. Validation (synthetic, host-built), `res/val/`, `tables.md` section 7
Clean TX of h3 (D8U) and h4 (D8L) through planted mechanisms, noise at 24 dB in-band.

| case | planted | lin CV | model that should recover it | recovered |
|---|---|---|---|---|
| B | band-pass + noise only | 23.8-23.9 | every model must stay put | all models 23.6-23.9; phase and gain excess 0.0-0.1 deg / 0.00-0.02 dB. No overfit. |
| C | audio-side tanh soft clip before the band-pass | 20.6-20.8 | Hammerstein, audio | 23.6 (D8U), 23.8 (D8L) of 24; envelope Hammerstein 22.2-22.6, Wiener 20.8-21.1. Separates audio-side from envelope-side, and before-filter from after-filter. |
| D | 60 Hz AM, 0.8 dB peak (0.57 dB rms) | 20.8 | LOO amplitude, 1 ms | 23.4-23.6; gain excess in 45-70 Hz band 0.56 dB (truth 0.57); fast in-phase/quadrature split -3.6 to -3.8 dB (amplitude-dominated); amplitude exponent 1.8-2.4 (multiplicative). |
| A | envelope Rapp limiter (A = 1.4 rms, p = 2) + phase noise (120 Hz sine 2.83 deg rms + 3 deg rms below 10 Hz) | 20.4 (D8U), 21.2 (D8L) | LOO phase + envelope Hammerstein | LOO phase 1 ms 22.5 / 22.4; phase excess 100-130 Hz 2.6 deg both (truth 2.83); below 10 Hz 1.9 deg on D8U (truth 3.0, partly removed by the linear detrend) and 0.0 on D8L (removed by the 50 ms detracking of Long bursts, as intended); AM/AM at 1/1.5 rms -0.64/-1.63 (D8U), -0.19/-1.71 dB (D8L) against truth -0.50/-1.83; the 2 rms point is unreliable (few samples). Envelope Hammerstein gain +0.1 (D8U), +0.4 dB (D8L): at about -26 dBc the limiter sits under the 24 dB noise, so the curve is found but its SINAD share is small. |

Result: the decomposition finds planted phase modulation, amplitude modulation and an audio-side soft clip, and it does not
invent gain on a clean linear channel. A small envelope limiter under the noise shows in the AM/AM curve, not in SINAD.
Not separated: an audio-side clip shows partly as an envelope non-linearity too (case C, 22.2-22.6 under the envelope model);
read the audio and envelope Hammerstein columns jointly.

## 2. Per leg: SINAD after each model (dB, held-out scoring), `tables.md` section 1, `*_extra.json`

| leg | noise-only SNR | fitlib LTI / tracked (x-val) | linear CV | + LOO gain, best window | Hamm. env | Hamm. audio | Wiener env / audio | best non-linear + gain | 200 ms block filter vs global (33 taps) | long span to 1025 taps | shifted copy, best | GMP cross terms | conj branch |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| h1 D6L A>B post | 24.3 | 4.1 / 11.4 (11.4) | 11.4 | 11.4 | 11.6 | 11.9 | 11.4 / 11.4 | 11.9 | 10.8 vs 10.9 | not reached (257 only) | not reached | not reached | not reached |
| h2 D7U A>B post | 24.4 | 10.5 / 10.8 (10.7) | 10.4 | 10.5 | 10.4 | 10.5 | 10.4 / 10.4 | 10.6 | 9.8 vs 10.4 | 10.48 (129) | 10.70 (-120 Hz) | 10.44 | 10.48 |
| h3 D8U A>B post | 23.9 | 10.6 / 10.8 (10.6) | 10.5 | 10.5 | 10.5 | 10.7 | 10.5 / 10.5 | 10.6 | 10.1 vs 10.4 | 10.53 (513) | 10.69 (-120 Hz) | 10.49 | 10.50 |
| h4 D8L A>B post | 23.0 | 4.3 / 10.8 (10.8) | 10.8 | 10.7 | 11.1 | 11.4 | 10.8 / 10.8 | 11.4 | 9.8 vs 9.8 | not reached (257 only) | not reached | not reached | not reached |
| h5 D7U A>B pre (weak) | 9.9 | 7.3 / 7.3 (7.3) | 7.2 | 7.2 | 7.3 | 7.2 | 7.3 / 7.2 | 7.2 | 7.0 vs 7.2 | 7.25 (33) | 7.33 | 7.29 | 7.25 |
| h6 D8U A>B pre (strong) | 21.7 | 10.8 / 10.9 (10.8) | 10.5 | 10.7 | 10.7 | 10.8 | 10.5 / 10.6 | 10.8 | 10.4 vs 10.4 | 10.65 (513) | 10.65 | 10.61 | 10.59 |
| g1 D6L B>A post | 20.4 | 4.6 / 16.5 (16.4) | 16.4 | 16.9 | 16.5 | 16.6 | 16.6 / 16.6 | 16.6 | 16.0 vs 16.3 | not reached (257 only) | not reached | not reached | not reached |
| g2 D7U B>A post | 20.5 | 15.8 / 15.9 (15.9) | 15.8 | 16.2 | 15.8 | 15.7 | 15.9 / 15.8 | 15.9 | 15.5 vs 15.7 | 15.75 (33) | 16.18 (+120 Hz) | 15.90 | 15.75 |
| g3 D8U B>A post | 20.3 | 15.7 / 16.0 (15.9) | 15.6 | 16.2 | 15.6 | 15.6 | 15.7 / 15.7 | 15.9 | 15.5 vs 15.6 | 15.59 (33) | 16.04 (+120 Hz) | 15.08 | 15.56 |
| g4 D8U B>A pre | 21.6 | 17.6 / 17.9 (17.9) | 17.5 | 17.7 | 17.6 | 17.7 | 17.7 / 17.7 | 17.9 | 17.3 vs 17.5 | 17.52 (65) | 17.67 | 17.06 | 17.50 |

Receiver's own `evm_db` (8 kHz field path, whole segment, `res/locate.log`): h1 -7.9, h2 -7.6, h3 -10.3, h4 -9.8, h5 -6.2, h6 -9.7;
g1 -13.9, g2 -12.8, g3 -12.3, g4 -13.9.

- No model brings A>B up to the noise-only SNR. The best gain over the linear fit on any A>B leg is +0.6 dB (audio Hammerstein,
  h4 D8L; +0.5 on h1 D6L; +0.1 to +0.3 on the Ultra-short legs). A>B stays 11-14 dB below its noise-only SNR.
- Mechanisms tested and not supported on held-out data (each at most +0.2 dB, A>B): memoryless envelope non-linearity before
  (Hammerstein) or after (Wiener) the filter; memoryless audio non-linearity after the filter; multiplicative phase, amplitude or
  complex gain at 1, 2, 5, 10, 20 and 50 ms; a filter that changes over 50, 100 or 200 ms blocks (it scores lower than, or at most
  0.15 dB above, the fixed filter); an FIR span up to 1025 taps (107 ms: no long echo or ringing); a second copy shifted by -150..+150 Hz (covers an
  opposite-sideband leak, which shifts by twice the carrier offset); an image (conjugate) branch; memory-polynomial cross terms.
- 120 Hz: the best shifted copy sits at -120 Hz on h2, h3, h5 and g4 and at +120 Hz on g2, g3; it gains +0.1 to +0.2 dB on A>B and
  +0.4 dB on B>A. **[inf]** That is the 119.5/120.7 Hz modulation fitlib's phase series shows (mains-harmonic hum on the signal),
  stronger B>A, and too small to set the A>B ceiling.
- Memoryless non-linearity bound **[inf]**: the best non-linear model removes at most 13 % of the A>B residual power (+0.6 dB)
  and 5 % on the Ultra-short legs, so the part of the residual a memoryless polynomial can explain is about -19 dBc (Long legs)
  to -24 dBc (Ultra-short) or lower.

## 3. What the residual is like (A>B)
`tables.md` sections 3-5; `*_resid_vs_noise_psd.csv`, `*_mult_noise_psd.csv`, `*_phase_gain_2ms.csv`.

- Size: -10.5 to -11.5 dBc against the fitted signal, on every strong A>B leg (h1, h2, h3, h4, h6).
- Present only with signal: on A>B the keyed lead/tail silence equals the unkeyed noise within 0.4 dB (fitlib keyed windows);
  the residual is 11-16 dB above the unkeyed noise in 180-1800 Hz during the burst.
- Not tied to the instantaneous amplitude: excess residual power grows with |fitted signal|^0.16-0.32 (multiplicative would be 2,
  memoryless compression 4 or more; validation case D gives 1.8-2.4, case C 0.0).
- Isotropic: power across the signal phasor over power along it is -0.1 to -1.1 dB (noise reference -0.25 to +0.1). Phase noise
  would be strongly positive, AM strongly negative (case D -3.7).
- Broadband in modulation frequency: of the -10.6 dBc, the parts below 10 Hz, 10-45, 45-70, 70-130, 130-300 Hz are -35 to -39, -25 to -29,
  -28 to -29, -22 to -23, -18 to -19 dBc; most of it lies above 300 Hz (300-1000 Hz -14 to -15 dBc, 1-4.8 kHz -17 to -18 dBc). That is why no tracking
  at 1 ms or slower removes it.
- Spectral tilt: excess residual over the fitted signal per 200 Hz band, h3: +2.1 (200 Hz), -5.1 (400), -8.5 (600), -9.9 (1000),
  -10.3 (1200), -14.1 (1400), -15.6 (1800), -15.1 (2200), -17.2 (2600) dB. h1, h2, h4, h6 follow it within about 3 dB. The
  synthetic cases give a flat -23 to -26 dB across 600-2600 Hz. So the residual is heaviest at low audio frequencies, near the
  suppressed carrier, and falls about 6-7 dB per octave above 1 kHz. No tested mechanism gives this shape.
- No discrete lines in the residual or in the unkeyed noise (6x over a 21-bin median, 100-3800 Hz). No lines in the residual
  power envelope (8-600 Hz), so no periodic spikes and no packet-boundary period. Raw samples: longest identical run 5-7, no
  sample at or above 32000. Residual samples over 13 dB above the median: 0 on h1, h2, h3, h5, h6, 8 on h4, 6-14 on B>A, with no
  period in the residual power envelope.
- 2 ms phase and gain series, excess over the additive-noise part, strong A>B legs (h1, h2, h3, h4, h6): phase 0.6-2.5 deg below
  10 Hz (after the 50 ms detracking on h1, h4), 1.5-2.3 (10-45 Hz), 1.6-1.9 (45-70), 1.6-1.9 (70-100), 2.3-4.1 (100-130), 3.4-4.0 deg
  (130-250 Hz); total about 6 deg rms. Gain 0.11-0.26 dB below 10 Hz, 0.25-0.58 dB in 10-45 Hz, 0.21-0.71 dB in the bands above. No phase lines in these series; fitlib's own 2 ms series shows 119.5/120.7 Hz at 10-11 dB
  over its floor (as in the replay, both directions). **[inf]** The excess is what an isotropic broadband residual of -10.6 dBc
  puts into a 2 ms estimate. It is not a separate phase or amplitude modulation, because LOO tracking does not remove it.
- Gain against the clean envelope: A>B cross-correlation peak magnitude 0.14-0.31 on the strong legs (h5, weak, -0.56 at lag 0); first-order ALC fits
  R^2 0.003-0.29. No ALC or AGC pumping with a lag. B>A shows -0.75 at lag 0 on the Ultra-short legs, with no lag, R^2 0.47-0.52 at
  tau 2 ms. **[inf]** A zero-lag negative correlation is what a 2 ms dB estimator gives when windows of low envelope are noisier;
  without a noise-reference run of the same correlation it is not interpretable as compression.

## 4. A>B against B>A, and level
- B>A: noise-only SNR 20.3-21.6, linear 15.6-17.5, residual -16 to -18 dBc. Keyed silence on B>A is 6-10 dB noisier than unkeyed
  quiet (keyed-lead SNR 12.0-15.0 against 20.3-21.6), as the replay found. Same fingerprint: amplitude exponent 0.5-1.0,
  isotropic (-1.1 to -1.4 dB), broadband, same low-frequency tilt (g2: -8.1 at 200 Hz to -20 at 2000 Hz), about 7-8 dB lower than
  A>B. The receiver's evm on B>A is -12.3 to -13.9 dB.
- Level: h5 (pre, D7U) and h2 (post, D7U) differ by 14.6 dB in received band power (-34.7 and -20.1 dBFS). The excess residual
  over signal, band by band 400-2400 Hz, is the same within 0.5 dB (h5 -4.6/-8.0/-9.1/-9.7/-10.3/-14.1/-14.0/-14.7 against h2
  -4.5/-8.1/-9.1/-9.7/-10.4/-13.9/-12.6/-15.0). h6 (pre D8U, -23.0 dBFS) and h3 (post D8U, -20.7 dBFS) give -10.5 dBc both.
  So the ceiling scales with the signal and does not move with receive level. **[inf]** That points away from a receive-side
  overload or AGC that depends on level. It is consistent with anything proportional to the signal: the A transmit chain, the path,
  or a receive stage whose error scales with its input (for example a lossy audio coding step). These data cannot tell which.
- Which side: NOT DETERMINABLE from these recordings. The same shape in both directions, 7-8 dB worse A>B, fits either a common
  property of the two near-identical radios (A>B = 897D send + 857D/Draws receive; B>A = 857D send + 897D receive) or the path.
  A test that would settle it: one leg that keeps the sender and changes the receiver (A's send recorded at a second receiver, or
  Har's 857D audio captured locally and through the Draws RTP at once).

## 5. Station logs (read-only), `results/station_alc.txt`
| leg | sender gain_db (alc-feedback) | ALC reading while keyed | receive burst peak / band power dBFS |
|---|---|---|---|
| h1 D6L A>B post | 0 | 0 | -12.5 / -20.3 |
| h2 D7U A>B post | 0 | null ("TX meter read failed") | -13.6 / -20.1 |
| h3 D8U A>B post | 0 | 0 | -14.0 / -20.7 |
| h4 D8L A>B post | 0 | 0 | -14.3 / -21.5 |
| h5 D7U A>B pre | 0 | null ("TX meter read failed") | -27.3 / -34.7 |
| h6 D8U A>B pre | 0 | 0 | -16.1 / -23.0 |
| g1 D6L B>A post | -1 | 0 | -5.6 / -10.9 |
| g2 D7U B>A post | -1 | 0 | -5.9 / -11.0 |
| g3 D8U B>A post | -1 | 0 | -6.0 / -11.1 |
| g4 D8U B>A pre | -1 | 0 | -5.8 / -10.8 |
Matching is by time: each alc-feedback event is logged at the end of its send and falls within 2 s of the burst end found in the
recording. The radio ALC meter reads 0 on every send where it was read; `gale_key.py:2995-2998` applies `gain_db` as a plain scale.
No clipping in any receive segment.

## 6. Simulation closure, `tables.md` section 6, `*_extra.json` `closure_residPSD`
Decoded with `m110d_rx`, 8 kHz field path and 48 kHz direct (identical outcomes except where noted). Three noise seeds.

Mechanism-free test: linear fit + Gaussian noise with the measured residual's spectrum and level (in the burst), recorded-PSD noise
outside it.

| leg | lin + recorded noise only | lin + residual-PSD noise | same, -3 dB | same, -6 dB | radio |
|---|---|---|---|---|---|
| h1 D6L A>B | 26/26 x3 | 26/26 x3 | 26/26 x3 | 26/26 x3 | PASS |
| h2 D7U A>B | 26/26 x3 | 1, 17, 14 /26, EOM 0 | 26, 22, 26 | 26/26 x3 | FAIL |
| h3 D8U A>B | 26/26 x3 | 0/26 x3 | 3-5/26 | 5-21/26 | FAIL |
| h4 D8L A>B | 15, 12 (EOM 1), 26 /26 | 0-3/26, EOM 0 | 2-5/26 | 0-4/26 | FAIL |
| h5 D7U A>B pre | 0-20/26 (SNR 9.9) | 0-6/26 | 16-22/26 | 26/26 x3 | FAIL |
| h6 D8U A>B pre | 26/26 x3 | 0/26 x3 | 0-2/26 | 9-26/26 | FAIL |
| g1 D6L B>A | 26/26 x3 | 26/26 x3 | 26/26 x3 | 26/26 x3 | PASS |
| g2 D7U B>A | 26/26 x3 | 26/26 x3 | 26/26 x3 | 26/26 x3 | PASS |
| g3 D8U B>A | 26/26 x3 | 8, 26, 2 /26 (EOM 1) | 26/26 x3 | 26/26 x3 | FAIL in harness; the stored recording decodes 26/26 EOM 1 offline |
| g4 D8U B>A pre | 26/26 x3 | 26/26 x3 | 26/26 | 26/26 | PASS |

- With the A>B residual at its measured level and spectrum, the simulation fails D7U and D8U A>B as the radio did and passes
  D6L A>B as the radio did. On D8U B>A (g3, radio FAIL in the harness although its recording decodes offline) its own residual
  gives 8, 26 and 2 of 26: that leg sits at the edge. With recorded
  noise alone at the measured SNR, it decodes them. With the B>A residual, it decodes them. So the residual is enough to explain
  the A>B failures. Halving it (-3 dB) is still not enough for D8U; -6 dB brings D7U back and D8U partly back.
- Model-based closure (`dist.py` `sim`): fitted non-linear model plus the measured 2 ms complex gain series plus noise. It fails
  h3 and h6 D8U (8/26, 3/26) and h4 D8L (5/26), and passes h1, h2, g1, g2, g4 (g3 25/26 with EOM). Removing the gain series lets h6
  decode (26/26) and h3 nearly (20/26, EOM 1); removing the non-linear model does not (0/26, 4/26). **[inf]** The 2 ms gain series is fitted in-sample and carries the residual's own broadband part. This says that
  part matters, not that it is a phase or amplitude modulation. Synthetic multiplicative noise with the measured modulation
  spectrum fails h2, h3, h6 and h4 and passes h1 and all B>A (`lin+synthmult+noise`).
- D8L caveat: for h4 even the linear model plus recorded noise alone decodes only 13/26 without EOM in the `dist.py` sim (one
  seed), so the D8L closure is weaker than the D7U/D8U one. **[inf]** The sim omits clock and carrier offsets and uses the fitted
  257-tap response, so this is a property of that sim, not established for the radio.

## 7. What is left unexplained
- The mechanism. About 95 % (Ultra-short) and 87 % (Long) of the A>B residual power is not explained by any tested model. Its
  fingerprint is: proportional to the signal and the same at a 14.6 dB different receive level; isotropic; not tied to the
  instantaneous amplitude; broadband (not trackable at 1 ms); heaviest at low audio frequencies with a 6-7 dB/octave fall above
  1 kHz; no lines, no spikes, no clipping. The same fingerprint is present B>A, 7-8 dB weaker.
- Not reached: the long-span, shifted-copy, short-block, cross-term and conjugate tests on the Long legs (h1, h4, g1); the run
  was stopped unfinished to keep the deadline. The 200 ms block test and all section-2 models did run on them.
- D8L closure is partial: through the fitted response, recorded noise alone is already marginal for D8L (1 of 3 seeds exact), so
  the sim cannot show that the residual alone turns D8L from pass to fail.
- Not tested: a non-linearity between two filters (Wiener-Hammerstein with an unknown split); a lossy codec in the receive
  audio path (the Draws RTP format is not in the recordings); fading faster than the 50 ms blocks with a delay spread inside the
  FIR span (the 1 ms LOO tracking covers only a flat, single-tap version of it).

## 8. Housekeeping
- Stations read only: `ls`, `stat`, `sha256sum`, `grep` of `gale-rx.log`, `scp` from the store. Nothing written there.
- Saga audio copies re-checked against the store at the end and deleted with `/bin/rm` (`results/copy_sha_end.txt`).
- Host `ondemand-6` cleared (`scratch empty`) and destroyed, charged $0.27; `do-compute list` no longer shows it.
