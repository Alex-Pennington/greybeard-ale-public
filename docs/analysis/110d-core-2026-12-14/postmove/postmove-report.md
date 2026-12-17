# Post-move remeasure of the A>B path into Har (2026-12-14)

Worktree `110d-an-postmove`, detached at saga/main `7f79126a`. A = Gangleri, B = Har. Times UTC. No audio, call signs, RF frequencies or channel names.
All DSP ran on `ondemand-6` (c-4, Release build of `m110d_rx`/`m110d_tx` from this tree's `third_party/m110-modem`). Results, logs and scripts: `postmove/results/`, `postmove/scripts/`.

## Method
- `meas.py`, `payloads.py`, `legs.csv`, `summ.py`, `sim.py` are copied unchanged from `110d-an-review` (`sha256 meas.py 2a3a04c16b5f...` equal on both sides; no diff to save).
- Check of reuse: `meas.py` re-run on three pre-move Har segments (legs 03, 05, 07) gives JSON identical to the earlier `review/results/meas/legNN.json` (`results/out/leg0[357].json`).
- New scripts: `noise.py` (quiet-floor level, any segment), `decode_leg.py` (whole-segment replay), `table.py`. `poll.sh` lists new Har segments.
- Post-move segments: store copies landed after 13:04Z (sizes unchanged over 30 s, sha256 equal to the store, again at the end: `results/copy_sha_end.txt`). Burst in each was located by `meas.py`'s own energy search; payload bytes rebuilt by `payloads.py` from the sent sha12 in the logs, TX audio rebuilt with `gale_tx.py` and `m110d_tx` (durations 8.873375 s L, 1.313375 s U, as before).
- Noise level definition: sum of the Welch PSD (Hann, 20 Hz bins) times the bin width, power of float samples, full scale 1.0. For `noise.py`, quiet frames are 1 s frames within 1.5 dB of the segment median (190-390 frames per segment).

## 1. Noise floor, absolute (dBFS), pre-move against post-move
Pre: A>B Har segments D7U, D8U, D8L (earlier today, 03:24Z-05:22Z). Post: two Appendix C segments, D6L, D7U, D8U, D8L A>B (13:04Z-13:29Z). Full per-segment table: `results/out/tables.md`.

| band (Hz) | pre (mean of 3) | post (mean of 6) | change dB |
|---|---|---|---|
| 300-3300 | -47.60 | -47.51 | +0.10 |
| 300-600 | -58.27 | -58.19 | +0.08 |
| 600-900 | -55.89 | -55.83 | +0.07 |
| 900-1200 | -55.31 | -55.20 | +0.11 |
| 1200-1500 | -55.67 | -55.53 | +0.15 |
| 1500-1800 | -55.90 | -55.77 | +0.13 |
| 1800-2100 | -56.33 | -56.21 | +0.12 |
| 2100-2400 | -58.08 | -57.97 | +0.11 |
| 2400-2700 | -61.87 | -61.88 | -0.01 |
| 2700-3000 | -65.20 | -65.28 | -0.08 |
| 3000-3300 | -66.59 | -66.71 | -0.12 |

- Per segment, 300-3300 Hz: pre -47.59, -47.63, -47.59; post -47.44, -47.44, -47.58, -47.57, -47.55, -47.47. The spread inside each group is 0.2 dB or less.
- `meas.py` windows (near before/after burst, 12-5 s before), 300-3300 Hz: D7U pre -47.58/-47.54/-47.49, post -47.48/-47.58/-47.56; D8U pre -47.72/-47.69/-47.65, post -47.64/-47.54/-47.55; D8L pre -47.59/-47.62/-47.61, post -47.57/-47.52/-47.49.
- Spectrum shape: the same. Receive-noise passband (-3 dB span, -10 dB hi, -20 dB hi) pre 400-2320, 2920-3060, 5080-5100; post 380-2340, 2900-2960, 5040-5080.
- Result: the noise floor in the recordings did not move (+0.1 dB, inside the 0.2 dB scatter).

Receive gain / AGC, same before and after? Not determinable. What was found, read-only on Har:
- `gale-rx` takes `GALE_RX_AUDIO_CARD=Draws857`; `draws-rtprecv.service` feeds the 857Draws unit's RTP audio into that ALSA loopback card (`/etc/draws-station/rtp.env`: `RTP_LOOPBACK_CARD=Draws857`). The recordings (`rx857draws`, sidecar `"radio": "draws857"`) are that stream.
- `docs/audio-setup.md`: the loopback has no levels of its own; the receive level is set on the Pi (unit) over its ssh, not reachable from Har.
- No `audio-levels.json` on Har; `gale-rx.log` holds one `AUDIO-RESTORE` event ever (2026-12-09, a playback control), none today; `gale-rx.conf` last written 2026-12-13 16:59. No log holds the radio's AF gain, AGC or att setting (no CAT read logged).
- So the absolute comparison is conditional on the unit's capture level and the 857D's receive settings being unchanged. Nothing logged says they changed.
- Whether the moved antenna feeds the radio of the `draws857` unit: not in any unit file or log. I did not guess. The recordings are the Draws unit's receive audio; which antenna port that radio uses is not recorded on Har.

## 2. SNR and passband, `meas.py` unchanged, A>B into Har
SNR = (burst - noise)/noise in 300-3300 Hz, noise = unkeyed near before and after the burst. Burst and noise levels in dBFS, 300-3300 Hz. Edges are Hz, from the response peak, at -3/-6/-10/-20 dB.

| mode | SNR pre | SNR post | burst dBFS pre / post | noise dBFS pre / post | hi edges pre | hi edges post | lo edges -3 pre / post | DFE bound pre / post |
|---|---|---|---|---|---|---|---|---|
| D6 (pre = D6U) | 10.76 | 24.65 | -36.43 / -22.96 | -47.54 / -47.63 | 1620/2260/2420/2640 | 1880/2220/2400/2640 | 640 / 540 | 8.94 / 22.53 |
| D7U | 10.26 | 24.80 | -36.92 / -22.72 | -47.56 / -47.53 | 2000/2240/2420/2660 | 1960/2240/2400/2660 | 660 / 620 | 8.39 / 22.81 |
| D8U | 22.11 | 24.22 | -25.57 / -23.35 | -47.71 / -47.59 | 1960/2240/2420/2660 | 1980/2240/2420/2660 | 640 / 660 | 20.19 / 22.29 |
| D8L | 12.41 | 23.37 | -34.95 / -24.15 | -47.60 / -47.55 | 1880/2220/2400/2660 | 1860/2220/2400/2660 | 360 / 360 | 10.52 / 21.38 |

- Pre D6 is the D6U leg (leg 01); no pre-move D6L SNR was measured. Pre D7U, D8U, D8L are the same legs re-run here.
- Plateau-referenced -6/-10/-20 hi edges, pre against post: D7U 2320/2480/2680 against 2340/2460/2680; D8U 2320/2460/2680 against 2320/2460/2680; D8L 2320/2460/2680 against 2300/2460/2680. The passband did not change (within 20-40 Hz).
- Post-move legs all sit at 23.4-24.8 dB. The burst level rose 13-14 dB on D6, D7U, D8L and 2.2 dB on D8U (that pre-move leg was already high). The burst level before the move spanned -36.9 to -25.6 dBFS; after, -24.2 to -22.7.
- Inference: the SNR rise comes from a stronger signal in the recording, not from a lower noise floor. The cause of the signal rise (propagation, sender drive, antenna) is not in these data.

## 3. Decode outcome, post-move legs, A>B into Har

| leg | Har live decoder (`gale-rx.log`) | Har recorded decode (results JSON) | `m110d_rx` 8 kHz field path | `m110d_rx` 48 kHz direct |
|---|---|---|---|---|
| D6L | verified, 26 B, sha equals the sent sha | WID 6 long, eom 1, 26 B | 26/26 bytes right, EOM 1 | 26/26, EOM 1 |
| D7U | no-eom, 72 B | WID 7 ultra-short, eom 0, 72 B | 4/26 bytes right, EOM 0 | 4/26, EOM 0 |
| D8U | no-eom, 96 B | WID 8 ultra-short, eom 0, 96 B | 0/26, EOM 0 | 0/26, EOM 0 |
| D8L | no-eom, 6144 B | WID 8 long, eom 0, 6144 B | 0/26, EOM 0 | 0/26, EOM 0 |

- Harness: D6L A>B PASS, D7U, D8U, D8L A>B FAIL ("row none"). Appendix C legs: the harness logged PASS lines "all bytes are the ones sent" for 7 Appendix C legs; Har's recorded decode of the two A>B Appendix C segments shows eom true.
- Replay evm (dB) / clock estimate (ppm): D6L -7.9 / 7.8; D7U -7.6 / 40.0; D8U -10.3 / 10.2; D8L -9.8 / 14.1.
- Side finding in the same run (not part of the ask): B>A at Gangleri decoded D6L and D7U (26 B, live verified); D8U B>A and D8L B>A failed in the harness.

## 4. Against the prediction
Prediction: "if SNR into Har rises to about 22-24 dB, D7U and D8U/D8L A>B decode with the receiver as it is; thresholds through the measured A>B passband 14 dB D7U, 18 dB D8U, 17 dB D8L, 9 dB D6."
- SNR did rise to 23.4-24.8 dB, so the condition of the prediction was met.
- D6 decoded (threshold 9 dB; SNR 24.65 dB).
- D7U (threshold 14 dB, SNR 24.80 dB), D8U (18 dB, 24.22 dB) and D8L (17 dB, 23.37 dB) did not decode. Each is a single burst. The measured passband did not change, so the thresholds apply as given.
- The prediction is not supported for D7U, D8U, D8L. These three fail with EOM missing and wrong bytes at 6-10 dB above the reviewer's thresholds. The cause is not established here (single samples; the clock estimate for D7U is 40 ppm against 8-14 for the others).

## 5. What makes the comparison unsafe
- Absolute noise comparison is conditional on unchanged Draws-unit capture level and 857D settings (not logged).
- The noise floor did not respond to the antenna move at all; whether this recording-chain floor is the antenna's noise at all is open. The earlier "noise-only SNR about 12 dB" is a signal-level effect in these data.
- One burst per mode; no repeats. Pre-move bursts at different times of day (03:24Z-05:22Z).
- The antenna's connection to this receiver is not recorded on Har.
- Pre D6 is D6U, not D6L.

## Left alone / housekeeping
- No station state changed; Har only read (`ls`, `stat`, `sha256sum`, `cat`/`grep`, `scp` from the store). Gangleri read for its log lines.
- A one-line size-comparison scratch file was written once under `/tmp` on Saga (not audio, trashed at once); I note it as a breach of the scratch rule. The tool's own task-output directory is also under `/tmp`.
- Saga audio copies: sha256 re-checked against the store (`results/copy_sha_end.txt`, all nine match), then deleted with `/bin/rm`. The private map file stays in `postmove/captures/MAP.private`.
- Host `ondemand-6` cleared and destroyed; charge $0.13.
