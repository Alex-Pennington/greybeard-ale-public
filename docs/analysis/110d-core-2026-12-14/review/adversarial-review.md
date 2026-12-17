# Adversarial review of the 110D replay findings (C1-C7)

Worktree `110d-an-review`, detached at saga/main `50d81129`. Reviewed: `110d-an-replay/local/analysis-110d/replay-report.md`
and its `replay/results/`. A = Gangleri (FT-897D), B = Har (FT-857D). A>B is recorded at Har, B>A at Gangleri.
All DSP ran on `ondemand-7`. My code is in `review/scripts/`, and its outputs and logs are in `review/results/`. I wrote every
measurement script myself and reused none of the worker's code. Inference is marked **[inf]**. Audio frequencies are baseband
audio. The report holds no call signs, RF frequencies or channel names.

## 0. What I did

- **Inputs.** I copied 11 store recordings (legs 01, 02, 03, 04, 05, 06, 07, 08, 10, 14, 15) under neutral names (`cNN.flac`).
  Each sha256 equals the store value in the worker's private map (`review/results/` has no audio). I pushed them to host 7.
- **Payloads.** I rebuilt them independently (`scripts/payloads.py`, `results/payloads.log`). The tag search finds the same walk
  offsets as the worker's `payload_rebuild.csv` on every leg (for example leg03 183.093 s, leg04 5.939 s).
- **Clean TX.** The station command: `gale_tx.py --waveform 110d --mode D<n><X> --in <payload> --out <wav>`, with `m110d_tx` built
  on the host from this tree (`results/tx_build.log`). The durations equal the logged key-up times: 1.313 s U, 8.873 s L.
- **Measurement without alignment** (`scripts/meas.py`, `results/meas/legNN.json`, `_spec.csv`, `_profile.csv`, run log
  `results/meas_run.log`):
  - Burst position: band power (300-3000 Hz) in 10 ms frames, maximised over a window of the known signal length.
  - Welch PSDs (Hann, 20 Hz bins) of the burst and of the quiet audio: 2.6-0.5 s before, 0.6-2.6 s after, 12-5 s before,
    30-60 s and 120-150 s after, plus the keyed lead and tail (30-170 ms beside the signal).
  - |H|² = (P_burst − P_noise) / P_tx. P_noise is the mean of the near-before and near-after windows. P_tx is the Welch PSD of
    the clean TX signal.
  - SNR = (P_burst − P_noise) / P_noise, summed over a stated band.
  - Per-frequency SNR(f), folded at 2400 Bd about 1800 Hz, gives the MMSE bounds: an ideal decision-feedback receiver
    (`exp⟨ln(1+γ)⟩−1`) and an ideal linear equaliser (`1/⟨1/(1+γ)⟩−1`), as Es/N0. Es/N0 − 0.97 dB converts to SNR in 3 kHz.
- **Decodes** (`scripts/sim.py`; `results/sim.csv`, `results/sim2.csv`):
  - flat AWGN thresholds of the receiver, with noise set in 300-3300 Hz;
  - per-leg replicas: the clean TX through my own |H|, made linear phase, plus noise with the leg's measured receive-noise
    spectrum, at the measured SNR and in an SNR sweep;
  - inverse-|H| equalisation of the recordings.
- **Other checks:**
  - two-sub-band tracking that separates carrier wander from timing wander, and the clock (`scripts/track.py`);
  - the 8th power of the phase for 120 Hz sidebands, with the clean TX as control (`scripts/phase8.py`);
  - keyed against unkeyed noise by band (`scripts/keyed.py`);
  - D6L at 48 kHz against several 8 kHz conversions (`scripts/d6l.py`);
  - the receiver's own clock estimate (`scripts/rxclock.py`).

## 1. The standard, read from the page

- **Table D-LXIV** (110D PDF page 246, printed 241; I rendered it to `results/p246-246.png` and read the image). The AWGN column
  for BER ≤ 1e-5 reads:

  | WID | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 | 13 |
  |---|---|---|---|---|---|---|---|---|---|
  | dB | 6 | 9 | 13 | 16 | 19 | 21 | 24 | 30 | 6 |

  These match C3 exactly.
- **Conditions of the table** (same page, and D.6.1 on printed page 240):
  - Long interleaver, a 20-super-frame preamble, BER ≤ 1e-5, 60 minutes per AWGN condition.
  - *"To compute SNR, both signal and noise power shall be measured in the specified bandwidth"*, which is 3 kHz for these waveforms.
- **Allowances on the same page:**
  - Embedded modems tested through radios: *"the SNR values specified in Table D-LII shall be increased by 2 dB (3 dB at 9600 bps
    and above)"*. The text says D-LII, which reads as a slip for D-LXIV **[inf]**.
  - *"an extra dB of SNR shall be allowed"* for unlike sending and receiving modems.
  - These allowances matter for any "margin" statement. The worker does not quote them.
- **MIL-STD-188-141B 5.2.7.1** (text extracted to `results/141b.txt:1092-1100`):
  - *"The amplitude vs. frequency response between (f0 + 300 Hz) and (f0 + 3050 Hz) shall be within 3 dB (total)"*.
  - *"Group delay time shall not vary by more than 1.0 ms over 80 percent of the passband of 300 Hz to 3050 Hz (575-2775 Hz)"*.
  - *"Measurements shall be performed end-to-end (transmitter audio input to receiver audio output) with the radio equipment
    configured in a back-to-back test setup."*
  - The worker's reading is right: 3 dB total, 300-3050 Hz, end to end through both radios. That is the same span as these
    measurements (sound card to sound card, gale-tx's 3.4 kHz Kaiser included, which is flat to 3 kHz). The group-delay clause is
    a second limit that the report does not cite.

## 2. Independent measurement (`results/meas_table.txt`, from `results/meas/legNN.json`)

Columns:
- SNR is (burst − noise)/noise.
- "3k" is 300-3300 Hz; "far" is noise 12-5 s before the burst; "keyed" is the gale-tx silence while keyed.
- DFE and LE are the ideal-receiver MMSE bounds from the per-frequency SNR, converted to SNR in 3 kHz.
- Edges (high side, Hz) are taken from the response peak, then from the 500-1500 Hz plateau.
- |H| at 300/2400/2600/3000 Hz is given relative to the peak. −2xx means the signal is not measurable above the noise there.

| leg | SNR 180-3420 | SNR 3k | SNR 600-3000 | SNR 3k vs far | SNR 3k vs keyed lead/tail | DFE / LE bound (3k) | −3/−6/−10/−20 hi from peak | −6/−10/−20 hi from plateau | |H| 300, 2400, 2600, 3000 | receive-noise spectrum: −3, −6 span; −10, −20 hi |
|---|---|---|---|---|---|---|---|---|---|---|
| 01 D6U A>B | 10.7 | 10.76 | 11.04 | 10.76 | 10.57 / 10.58 | 8.94 / 8.38 | 1620/2260/2420/2640 | 2300/2460/2680 | −2.0 −9.5 −18.6 n.m. | 420-2260, 280-2520; 2880; 5080 |
| 03 D7U A>B | 10.2 | 10.26 | 10.56 | 10.18 | 10.22 / 10.57 | 8.39 / 7.81 | 2000/2240/2420/2660 | 2320/2480/2680 | −1.4 −9.6 −17.9 n.m. | 400-2320, 280-2540; 2920; 5080 |
| 05 D8U A>B | 22.05 | 22.11 | 22.43 | 22.05 | 21.64 / 22.16 | 20.19 / 19.53 | 1960/2240/2420/2660 | 2320/2460/2680 | −1.4 −9.6 −17.5 n.m. | 400-2320, 260-2540; 3060; 5100 |
| 07 D8L A>B | 12.35 | 12.41 | 12.7 | 12.41 | 12.67 / 11.93 | 10.52 / 9.86 | 1880/2220/2400/2660 | 2320/2460/2680 | −3.0 −10.2 −17.8 n.m. | 400-2320, 260-2520; 2960; 5060 |
| 15 D5L A>B | 23.92 | 23.93 | 24.11 | 23.85 | 24.04 / 21.85 | 22.59 / 22.26 | (peak at 300 Hz) | 2280/2440/2660 | – | 440-2280, 300-2460; 2660; 4400 |
| 04 D7U B>A | 16.5 | 16.56 | 16.98 | 16.61 | 15.89 / 14.98 | 14.51 / 13.32 | 1560/2220/2400/2680 | 2320/2460/2700 | −5.2 −10.3 −16.2 −44 | 320-2120, 220-2620; 2940; 3180 |
| 06 D8U B>A | 21.66 | 21.72 | 22.11 | 21.74 | 14.95 / 12.85 | 19.68 / 18.4 | 1580/2220/2420/2680 | 2280/2460/2700 | −5.7 −9.8 −16.2 n.m. | 320-2120, 220-2580; 2920; 3180 |
| 08 D8L B>A | 20.47 | 20.55 | 20.95 | 20.66 | 18.52 / 17.84 | 18.28 / 16.67 | 1620/2220/2400/2680 | 2280/2460/2680 | −6.8 −10.2 −16.3 −36 | 320-2140, 220-2600; 2920; 3180 |
| 10 D10U B>A | 20.9 | 20.97 | 21.38 | 21.01 | 19.81 / 18.38 | 18.93 / 17.56 | 1660/2220/2420/2680 | 2280/2460/2700 | −5.0 −9.6 −16.1 n.m. | 320-2120, 220-2600; 2940; 3180 |
| 14 D13L B>A | 21.31 | 21.37 | 21.75 | 21.3 | 19.44 / 17.62 | 19.18 / 17.72 | 1680/2220/2420/2680 | 2280/2460/2700 | −5.3 −9.7 −16.2 −40 | 340-2160, 220-2620; 2940; 3180 |

**Checks on the window and the noise** (from the same JSON files):
- **Burst cut.** The band power steps from −11 to −23 dB below the burst mean to within 1.5 dB in one or two 10 ms frames, at
  both ends, on every leg (`start_edge_db`, `end_edge_db`). The window is cut right.
- **AGC.** The noise is the same 2.6-0.5 s before, 12-5 s before, 0.6-2.6 s after, 30-60 s after and 120-150 s after, within
  0.3 dB on every leg (`noise_level_db`). The last 0.7 s before the burst is within 0.4 dB of the noise 5-12 s earlier
  (`before_last0.7s_minus_far_db`), and the same holds for the 0.7 s after. No AGC recovery ramp shows on any leg. The legs with a 3-4.6 dB drop 5-12 s after a burst are the
  passing legs (01, 04, 06, 15), where the next exchange follows **[inf]**. That window is not used in any figure.
- **Hum.** The noise has no 60, 120, 180, 240 or 360 Hz line. Each bin is within ±1.1 dB of its neighbours, and 60 Hz sits
  6-9 dB *below* them on the low-end roll-off (`noise_hum_line_db`).
- **The capture chain is not band-limiting.** The receive noise runs past the signal's band:
  - At Har it is −10 dB at 2660-3060 Hz, −20 dB only at 4.4-5.1 kHz, and still −42 dB at 20 kHz. That is a broad floor with no
    sharp audio cut-off.
  - At Gangleri it is −20 dB at 3180 Hz and −58 to −61 dB from 6 kHz up. That is a sharp filter about 3.1 kHz, then the sound
    card's floor.
  - Neither recording chain cuts near the 2.2-2.3 kHz where the end-to-end response falls 6 dB. The 48 kHz capture is not what
    narrows the band.

## 3. Decode thresholds of this receiver (`results/sim_summary.txt`, `results/sim2_summary.txt`)

These are full decodes (all bytes right and EOM found) out of 4 seeds, against SNR in 3 kHz (300-3300 Hz) as the standard
defines it.

**Flat AWGN** (clean TX plus white noise):

| mode (payload of leg) | Table D-LXIV | first SNR with 4/4 | about 50 % |
|---|---|---|---|
| D5L (15) | 6 | 2 | 0.5 |
| D6U (01) | 9 | 4 | 3.5 |
| D7U (03) | 13 | 9 | 7.5 |
| D8U (05) | 16 | 11 | 10 |
| D8L (07) | 16 | 11 | 9.8 |
| D10U (10) | 21 | 19 | 17 |
| D13L (14) | 6 | 2 | 1.5 |

On a flat channel this receiver decodes a 26-27 byte message 2-5 dB *below* the Table D-LXIV figure. The table is not a decode
threshold for these messages. It is BER ≤ 1e-5 over 60 minutes, with the Long interleaver and a 20-super-frame preamble. A short
message decodes at a far higher BER **[inf]**. The receiver is not several dB worse than the standard on a flat channel. On
this measure it is better.

**Through the measured channel** (my replica: clean TX through each leg's own |H|, linear phase, plus noise with that leg's
measured receive-noise spectrum):

| leg | first SNR with 4/4 | about 50 % | penalty against flat (4/4 points) | ideal-DFE penalty from the same spectra (SNR 3k − DFE bound) | ideal-LE penalty |
|---|---|---|---|---|---|
| 01 D6U A>B | 9 | 7-8 | 5 dB | 1.8 | 2.4 |
| 03 D7U A>B | 14 | 13.5 | 5 | 1.9 | 2.5 |
| 04 D7U B>A | 14 | 12-13.5 | 5 | 2.0 | 3.2 |
| 05 D8U A>B | 18 | 17 | 7 | 1.9 | 2.6 |
| 06 D8U B>A | 18 | 15.5-16.5 | 7 | 2.0 | 3.3 |
| 07 D8L A>B | 17 | 16 | 6 | 1.9 | 2.6 |
| 08 D8L B>A | 17 | 16 | 6 | 2.3 | 3.9 |
| 10 D10U B>A | 26 | 24.5 | 7 | 2.0 | 3.4 |

On this passband the receiver loses 5-7 dB against its own flat-channel threshold. An ideal MMSE decision-feedback receiver
would lose about 2 dB on the same per-frequency SNR, and an ideal linear MMSE equaliser 2.4-3.9 dB.

The 3-5 dB between this receiver and the ideal-DFE figure is the receiver's own loss on a band-limited channel **[inf: the bound
assumes an infinite-length equaliser and correct decisions; a practical one sits some way above it]**. The receiver reports
`eq_taps` spans of 4-7 symbols on these legs (worker's `step5_receiver.csv`, e.g. leg02 `-1,0,1,2`, leg08 `-1,0,1,2,3`). The
rx-review describes support thresholding of the channel estimate (`rx-review.md:451-455`). A short, thresholded equaliser
against an upper band edge that falls 16-18 dB by 2600 Hz is a plausible cause **[inf]**.

My replica leaves out the radios' group delay (linear phase). The real channel can only be harder in that respect.

## 4. Other independent checks

**Tracking in two sub-bands** (`results/track.log`; 100 ms chunks; sub-bands 800-1400 and 2000-2400 Hz):

| leg | clock ppm, mine / worker | CFO Hz, mine / worker | phase rms after linear CFO, low / high band | low-high correlation |
|---|---|---|---|---|
| 07 D8L A>B | +3.69 / +3.5 | 0.367 / 0.37 | 28.0° / 29.6° (worker 29.2) | 0.989 |
| 15 D5L A>B | +4.81 / +5.2 | 1.315 / 1.32 | 28.7° / 29.4° (worker 29.5) | 0.986 |
| 08 D8L B>A | −4.00 / −4.2 | −0.462 / −0.47 | 32.6° / 32.2° (worker 32.8) | 0.997 |
| 14 D13L B>A | −4.49 / −4.6 | −0.903 / −0.91 | 21.9° / 21.2° (worker 21.6) | 0.984 |
| U legs 01, 03-06, 10 | +0.2 to +37 (halves differ by up to 180 ppm: not resolvable in 0.9 s) | within 0.06 Hz of the worker's | 1.8-3.9° | – |

- Both sub-bands move together on every Long leg. Carrier (LO) wander gives equal phase at all audio frequencies, while timing
  wander would give the high band about twice the low band's phase. So the slow wander is carrier-frequency wander, not
  timing.
- The delay residual is 5-12 µs rms on Long and Ultra-short legs alike, which is this method's floor.

**The receiver's own estimates** (`results/rxclock.log`; 48 kHz cut and 8 kHz field conversion give the same values):

| leg | receiver clock_ppm | true clock (mine) | receiver freq_offset_hz | eq_taps |
|---|---|---|---|---|
| 07 D8L A>B | +3.7 | +3.69 | 0.17 | −1..2 |
| 08 D8L B>A | −5.2 | −4.00 | −0.23 | −1..3 |
| 14 D13L B>A (decoded) | **−47.0** | −4.49 | −0.79 | −1..3 |
| 15 D5L A>B (decoded) | **−7.1** | +4.81 | 1.16 | −1..7 |

**D6L A>B** (`results/d6l.log`): the same cut decoded at 48 kHz gives 26/26 with EOM. That holds after gain ×0.9 or ×1.1 and
after shifts of 1-3 samples. After four different 48→8 kHz conversions it gives 22/26 with EOM:
- `resample_poly(1,6)`, the live path;
- `resample_poly` with a Kaiser β 8 window;
- `decimate`, FIR;
- FFT resampling.

Five sample shifts before `resample_poly` give 22/26 as well. The receiver's evm is −5.7 dB in every case. The flip comes from
running the receiver on 8 kHz input, not from any one resampler **[inf]**.

**Inverse-|H| equalisation** (`results/sim_summary.txt`, `invH`; magnitude only, linear phase, regularised at −12/−20/−30 dB):
- No failing leg decodes. The best result is leg08 at 10/26 with no EOM, and leg05 at 8/26.
- The passing legs still decode.
- The worker's complex inverse filter (`step5_receiver.csv`) gave leg08 26/26 with no EOM. My simpler inverse does not
  reproduce it.

**8th power of the phase, for 120 Hz lines** (`results/phase8.log`): this method **failed** and I do not use it.
- On the recordings the 8th-power line holds only 6-26 % of its power within ±0.5 Hz, against 94 % for the clean TX control.
- The located "carrier" lands at the wrong CFO (for example −1.80 Hz against the true +1.31 Hz on leg15).
- The band-limiting smears the line. Without an equaliser this cannot see 120 Hz sidebands.

**Keyed silence against unkeyed noise, by band** (`results/keyed.log`):
- **B>A (Har transmitting):**
  - Lead and tail are +0.9 to +11.9 dB in 20-1000 Hz, +0.9 to +6.9 dB in 1000-2000 Hz, +0.2 to +3.2 dB in 2000-3000 Hz, and
    about 0 above 3 kHz.
  - The 10 ms profile shows it from about 0.29 s before the first symbol (key-up) to about 0.2 s after the last. That is the whole
    keyed period.
  - The size varies by leg: leg06 is +6 dB in-band, leg04 +1 dB.
- **A>B (Gangleri transmitting):** lead and tail equal the unkeyed noise within ±0.8 dB. The exception is leg15's key-down thump
  (+28 dB below 300 Hz for about 60 ms).
- **[inf]** Har's transmit chain adds low-frequency-weighted noise while keyed, and it is probably present during the burst
  too.
- My replicas at the keyed level fail leg06 (0-2/5), and the radio passed leg06. So the keyed level, spread with the unkeyed
  spectral shape, overstates the in-burst noise. The unkeyed SNR is an optimistic bound for B>A, by up to about 2 dB on most legs.

## 5. Method audit of the worker's fit (`replay/results/scripts/fitlib.py`, `step2_fit.json`)

- **Over-fitting.** The filters have 33-257 complex taps, fitted on 8,000-82,000 complex samples. The 50 ms track adds 2 parameters per
  chunk (about 340 on a Long burst). Train and cross-validated SINAD differ by ≤ 0.1 dB at the chosen order (`model_sweep_tracked`).
  Going from 33 to 257 taps buys 0.1-0.7 dB. The SINAD figures are not inflated by the fit.
- **The 257-tap responses are not.**
  - The "500-1000 Hz ripple" that sets the Long A>B legs' −3/−6 dB low edges (leg07: −3 dB span 1020-1226 Hz) is absent from
    my alignment-free |H|. Leg07 is within 3 dB from 360 to 2080 Hz.
  - The ripple is estimation error, not the path.
  - That undermines two places in the report:
    - section 4.1, which uses the D8L A>B (leg07) filter as "the A>B filter";
    - section 4.2's A>B filter-only ceilings (WID 9-12 failing noiseless through legs 07, 11, 13 and 15).
  - The 33-tap Ultra-short fits agree with my spectra.
- **Tracking.** LTI-only SINAD on Long legs (−1.7 to 7.3 dB) against tracked (7.4-15.4) is the carrier wander.
  - A 120 ms gain and phase track, one probe spacing, gives nearly the same as the 50 ms track (leg08 12.0 against 12.1;
    `sinad_after_120ms_gain_phase_db`).
  - My sub-band test shows the wander is common to all audio frequencies.
  - It is a carrier excursion of a few tenths of a hertz, which a probe-aided receiver tracks **[inf]**.
  - The tracked SINAD is the fair figure. It does not hide an impairment a sane receiver must suffer.
- **Validation coverage.** The synthetic cases cover the following:
  - SNR 10-25 dB, one 600-2400 Hz o6 band-pass, linear clock and CFO, a gain droop, and one tanh limiter.
  - They do not cover carrier wander, coloured noise, a response as steep as the measured one above 2.2 kHz, or SNR below
    10 dB (A>B runs at 10-12).
  - Clock on Ultra-short bursts is good only to ±9 ppm. The report says so, yet it still prints U values to 0.1 ppm.
- **AM/AM.** The report reads "AM/AM under 0.5 dB" as little distortion. Its own validation shows a tanh limiter that cost
  8 dB of SINAD measures only −0.54 dB at 1.5× rms (`replay-report.md:59`). B>A reads −0.19 to −0.36 dB. On the report's own
  scale that does not exclude a compression worth a few dB of SINAD. The figure cannot rule transmit overdrive in or out.
- **The noise-only SNR uses the unkeyed noise.** For B>A that is optimistic (section 4). For A>B it is right.
- **Bandwidth.** The worker measures signal and noise in 180-3420 Hz (3240 Hz). The standard says 3 kHz. On these coloured noise
  spectra the two differ by +0.01 to +0.06 dB (my SNR 3k against SNR 180-3420). For white noise it would be +0.33 dB. No
  material correction.

## 6. Verdicts

**C1 Passband: SURVIVES on the high side. Lower edge NOT ESTABLISHED.**
- High side, mine against the worker's:
  - A>B −6 dB 2220-2260 Hz from the peak, 2300-2320 from the plateau (worker 2259-2292).
  - A>B −20 dB 2640-2680 (worker 2606-2653).
  - B>A −6 dB 2220 from the peak, 2280-2320 from the plateau (worker 2203-2231).
  - B>A −20 dB 2680-2700 (worker 2653-2670).
- Low side:
  - The clean TX has about 25 dB less energy at 300 Hz than on its plateau, so both methods are weak there.
  - I find A>B only 1.4-3.0 dB down at 300 Hz (worker: −6 dB at 295-333 Hz). I find B>A 5.0-6.8 dB down at 300 Hz (worker
    340-401 Hz).
  - The worker's Long-leg low edges of 502-795 Hz are fit ripple (section 5).
- 141B 5.2.7.1 is read correctly. The measured response is −9.5 to −10.3 dB at 2400 Hz and −16 to −19 dB at 2600 Hz against
  3 dB total to 3050 Hz. It fails by more than 13 dB.

**C2 SNR: SURVIVES. SINAD SURVIVES as a method; I did not re-measure it independently.**
- Noise-only SNR in 3 kHz, mine against the worker's: 10.76/10.4, 10.26/9.9, 22.11/21.7, 12.41/12.0, 23.93/23.0, 16.56/16.5,
  21.72/21.6, 20.55/20.5, 20.97/20.8, 21.37/21.3. Mine are 0.0-0.9 dB higher, never lower.
- The noise is flat in time: no AGC ramp, and far, near, before and after agree within 0.3 dB.
- Corrections:
  - For B>A, Har's keyed-chain noise makes the unkeyed figure optimistic, by up to about 2 dB in-band on most legs.
  - Total-band SNR is not the standard's flat-channel SNR. On this passband an ideal receiver's equivalent is about 2 dB lower
    (DFE bound: A>B 8.4-10.5 dB on the low-SNR legs, B>A 18.3-19.7).

**C3 Table D-LXIV numbers: SURVIVE, read from the rendered page. The use of them FALLS.**
- The bandwidth correction is negligible (≤ 0.1 dB, section 5).
- The table is a BER-1e-5 requirement and not a 26-byte decode threshold. This receiver decodes the message 2-5 dB *below*
  the table on flat AWGN (section 3).
- The standard itself adds +2 dB (+3 dB at ≥ 9600 bps) for tests through radios and +1 dB for unlike modems.
- So "best SNR 23 dB against 21/24/30 required" understates what should decode, and it says nothing about the 5-7 dB this
  receiver loses on the measured passband.

**C4 Same path, and 13 of 15: SURVIVES WITH CORRECTION.**
- The response *shape* is the same within a direction: my high edges agree within 40-80 Hz across legs, pass and fail.
- The *level* is not. A>B noise-only SNR runs from 10.3 to 23.9 dB across legs, and D8U A>B has 11.9 dB more than D7U A>B.
- The 13 of 15 is generous:
  - At the noise-only SNR the worker's replica matches 12 legs cleanly. Leg02 (radio 22/26, replica 4/5) is counted as a match.
  - At the SINAD it also matches 12 of 15. The misses are the three passing legs 01, 04 and 06.
- Fair statement: each replica matches 12 of 15 legs. The radio sits between the two replicas on all 15.
- My independent replica (my |H|, coloured noise, unkeyed SNR) matches 8 of 10 legs. It misses the same two, D8U A>B and
  D8L B>A, which decode 5/5 in the replica and failed on the radio.

**C5 Residual is distortion or time variation: PARTLY SURVIVES.**
- Slow wander SURVIVES: 21.9-32.6° rms on Long legs against the worker's 21.6-32.8°. My sub-band test adds that it is
  carrier-frequency wander.
- Fast jitter (5.6-10.4° / 2.5-4.9°) and the 120 Hz lines are NOT ESTABLISHED independently. My 8th-power method failed, and I
  did not re-run a fit.
- The noise itself has no 120 Hz line.
- AM/AM cannot exclude compression (section 5).
- For B>A part of the "residual above the noise floor" is probably additive noise from Har's keyed transmit chain, not
  distortion **[inf]** (section 4).

**C6 Receiver items:**
- (a) SURVIVES and is sharper: every 8 kHz conversion gives 22/26, and every 48 kHz variant gives 26/26 (`d6l.log`). It is the
  receiver at 8 kHz input, on one marginal leg.
- (b) SURVIVES: receiver −47.0 ppm against a true −4.49 on D13L B>A, and −7.1 against +4.81 on D5L A>B. Both legs decoded, so
  the cost of the wrong estimate is NOT ESTABLISHED.
- (c) NOT ESTABLISHED independently: my magnitude-only inverse filter reaches 10/26 with no EOM.
- (d) SURVIVES: CFO 0.22-1.32 Hz against ±4.17 Hz capture; clock 3.7-4.8 ppm against about ±700 ppm; carrier wander a few
  tenths of a hertz.

**C7 Overall conclusion: FALLS as worded.** The data support a three-way split of the 9 failing rows:
- **Path-limited.** No plausible receiver decodes these: D12L both ways, D10U A>B (12.9 dB against a flat threshold of
  about 17).
- **Receiver-limited on a narrow path.**
  - These legs sit above this receiver's flat-channel threshold but below its threshold on the measured passband:
    - D7U A>B: 10.3 dB against flat 7.5, replica 13.5;
    - D8L A>B: 12.4 against 9.8 and 16;
    - D10U B>A: 21.0 against 17 and 24.5;
    - D6L A>B (partial).
  - An ideal decision-feedback receiver would lose about 2 dB there. This one loses 5-7 dB. A receiver that came within about
    2 dB of the ideal bound would plausibly decode D7U A>B and D10U B>A **[inf]**.
- **Not explained by noise or passband.** D8U A>B (22.1 dB against a replica threshold of 17-18) and D8L B>A (20.5 against
  16-17) fail on the radio and decode in every replica. Something outside noise and the LTI path decides these, or the
  receiver's sensitivity to it. Candidates are the excess residual, the leg05 gain slope of +1.33 dB/s inside the burst
  (worker's figure; the largest of all legs, on the loudest A>B leg), and carrier wander on D8L **[inf]**.
- So "explained mainly by SNR and audio passband, receiver second-order" is not right. The narrow path is the trigger on every
  failing row. The receiver's equalisation loss on that path is first-order on 3-4 of the 9 rows. Two rows are unexplained.
- No table or coding error shows: the payloads, WIDs and interleavers are right, and the flat-AWGN thresholds sit below the
  table.

## 7. Alternative explanations

| explanation | verdict | evidence |
|---|---|---|
| Wrong sideband or inverted spectrum on one station | ruled out | WID and interleaver decoded on all 15 legs. CFO is 0.2-1.3 Hz. The ratio |H| has the same shape in both directions, not mirrored about 1800 Hz |
| DIG SHIFT or IF shift set differently | ruled out as a cause above about 50 Hz | High edges equal in both directions within 40-80 Hz. Neither receive-noise passband is off-centre (Har −6 dB 260-2540, Gangleri 220-2620) |
| Which end narrows | B>A: Har's transmit side **[inf]**. A>B: both ends **[inf]** | Gangleri's receive noise is −6 dB at 2580-2620 and −10 dB at 2920-2940, and its floor is 60 dB down, so it shows its receive passband. The B>A signal is −6 dB at 2220-2320 and −10 dB at 2400-2460, so Har's TX narrows it by about 300-500 Hz. That contradicts the repo's own FT-857D TX sweep (−6 dB to 2690 Hz; tx-review, citing `docs/har-dev-host.md:155-190`). Har's noise has a broad audio floor, so its receive filter is less clean to read. The A>B −6 dB edge (2240-2320) lies below Har's noise −6 dB (2520-2540), and the repo's FT-897D TX sweep is −3 dB near 2.3 kHz |
| Transmit overdrive or compression | not ruled out | No clipping in the audio (worker, 0 samples near full scale). AM/AM cannot exclude compression on the report's own validation scale. ALC and DIG GAIN are not in the audio |
| Receiver equaliser below what a competent receiver does | **ruled in** | 5-7 dB loss on the measured passband against about 2 dB for an ideal DFE (section 3). Short `eq_taps` spans |
| Receiver worse than the standard on a flat channel | ruled out | It decodes 2-5 dB below Table D-LXIV (section 3) |
| Harness or payload mismatch | ruled out | Payloads rebuilt independently: same tags, same offsets. WIDs right. Failing outputs are random-like (live-evidence §4) |
| AGC pumping or capture-chain band-limit | ruled out | Section 2 |
| Hum on the audio | ruled out in the noise | Section 2. The phase-line claim is open |

## 8. Open, and what would settle it

- Which radio causes D8U A>B and D8L B>A to fail: a per-radio loopback of TX and RX audio, or a two-tone test for compression at
  the transmitters' drive level.
- Whether the receiver's 5-7 dB loss on the passband is its equaliser length or thresholding. Run my replica with the
  receiver's equaliser span forced wider, if it has such an option (I did not look), or against a reference DFE.
- The fast jitter and the 120 Hz phase lines: an equalised symbol stream (the receiver has no dump) or a dedicated pilot-tone
  test through the radios.
- The low −6 dB edge: a swept tone or a white-noise transmit test, since the 110D signal has little energy below 400 Hz.
- My replicas have 4-5 seeds per cell. The thresholds are good to about ±1 dB.

## 9. Host and data handling

- Host `ondemand-7` only.
- `do-compute clear 7` was run and `/scratch` is 4 KB. The host was left up.
- The 11 Saga copies were checked against a fresh `sha256sum` on each station at the end (`results/store_sha_end.txt`,
  `results/copy_sha_end.txt`, all MATCH), then deleted with `/bin/rm`. No `.flac` or `.wav` is left under `local/`.
- The results hold numbers and logs only. Decoded payload text is not stored (the decode parser keeps only byte counts).
