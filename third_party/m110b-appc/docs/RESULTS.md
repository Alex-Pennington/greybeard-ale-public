# Results

The simulator numbers below come from the test transmitter, the Watterson two-path channel in
`src/channel.cpp` and the receiver as committed. The real-air checks come first.

## Real air

No payload content is recorded here or anywhere in the repo.

### RapidM recording set

#### Post-EOM acquisition rerun (public issue #4)

All 37 recordings completed with exit 0 using the same private inventory and receiver defaults.
The first-burst outcome was unchanged for every recording, including the four with no acquisition.
The comparison covered detected mode, header origin, EOM, the clean gate, termination reason,
block count, erasures, timing recovery, and re-encode mismatch and comparison counts.

**23 of 30 labelled first bursts still pass.** The strict whole-file count rose from
**17/37 to 23/37**. Strict clean files with zero re-encode mismatches rose from **14 to 20**.
R23, R25, R29, R32, R33 and R36 changed to clean under the whole-file rule because their
zero-mismatch first bursts now stand alone.

| Recordings | Trailing acquisitions before | After |
|---|---:|---:|
| R16, R25, R29, R31, R32, R36 (six labelled recordings) | 1 each | 0 each |
| R23, R33, R37 (three labelled recordings) | 2 each | 0 each |
| All nine affected labelled recordings | 12 | 0 |
| R05 (unlabelled, first burst still fails the clean gate) | 2 | 0 |

After an EOM, a new candidate's mode header and early mini-probes must corroborate its sync
using the channel fitted to that candidate. The check uses up to 12 complete probes, capped by
the first interleaver block and available data. It does not impose a holdoff. CTest exercises
two adjacent valid bursts, a truncated preamble after EOM, and noise-only controls. Its
existing 31-mode simulator loopback also passed.

#### Baseline before the post-EOM acquisition check

Local appc_rx from public base 4d4484a, with the exact-count reporting change from issue #3.
The input was 37 mono 16-bit PCM WAVs at 48 kHz (665,522,816 bytes). The receiver ran at
its defaults, with automatic mode detection, variant 0, and payload output disabled.
Anonymous IDs follow the private inventory order. The original filenames are omitted.

**23 of 30 labelled recordings decoded cleanly with EOM on their first burst.** The
seven failures were on US, VS or S. Every labelled M, L and VL recording passed on
its first burst. The 30 labels cover the requested matrix once each.

The stricter whole-file rule gives **17 of 37 clean files**, including **14** with zero
re-encode mismatches. R23, R25, R29, R32, R33 and R36 each had a zero-mismatch clean
first burst. Only their later detections exclude them from the strict count.
The strict rule requires exactly one burst, a header-derived mode consistent with
any label, EOM, the decoder's clean gate and a nonzero comparison count. Errors are
exact hard-decision coded-bit mismatches after erasures are excluded. The original
payload is unknown. EOM and re-encode agreement cannot establish that the decoded
payload equals the transmitted payload.

| File | Label mode | Detected mode | EOM | Blocks | Errors / compared | Clean file | Observations |
|---|---|---|---|---:|---:|---|---|
| R01 | — | — | — | 0 | — | No | No burst detected |
| R02 | — | 4800US | No | 11 | 742 / 8448 | No | signal lost |
| R03 | — | — | — | 0 | — | No | No burst detected |
| R04 | — | — | — | 0 | — | No | No burst detected |
| R05.1 | — | 12800US | Yes | 1351 | — | No | 1 timing recoveries; 41 erased symbols; clean gate refused |
| R05.2 | — | 3200L | No | 0 | — | No | signal lost |
| R05.3 | — | 8000VL | No | 0 | — | No | end of input |
| R06 | — | 9600L | No | 0 | — | No | end of input |
| R07 | 3200L | 3200L | Yes | 36 | 0 / 663422 | Yes | 1 timing recoveries; 65 erased symbols |
| R08 | 3200M | 3200M | Yes | 72 | 0 / 663552 | Yes | — |
| R09 | 3200S | 3200S | Yes | 145 | 9 / 668160 | No | clean gate refused |
| R10 | 3200US | 3200US | Yes | 1285 | 41 / 657920 | No | clean gate refused |
| R11 | 3200VL | 3200VL | Yes | 18 | 0 / 663552 | Yes | — |
| R12 | 3200VS | 3200VS | Yes | 438 | 98 / 672768 | No | clean gate refused |
| R13 | 4800L | 4800L | Yes | 35 | 0 / 967680 | Yes | — |
| R14 | 4800M | 4800M | Yes | 71 | 0 / 981504 | Yes | — |
| R15 | 4800S | 4800S | Yes | 159 | 0 / 1099008 | Yes | — |
| R16.1 | 4800US | 4800US | Yes | 1285 | 52 / 986880 | No | clean gate refused |
| R16.2 | 4800US | 4800VL | No | 0 | — | No | signal lost |
| R17 | 4800VL | 4800VL | Yes | 17 | 19 / 940032 | Yes | — |
| R18 | 4800VS | 4800VS | Yes | 431 | 0 / 993024 | Yes | — |
| R19 | — | — | — | 0 | — | No | No burst detected |
| R20 | 6400L | 6400L | Yes | 34 | 0 / 1253376 | Yes | — |
| R21 | 6400M | 6400M | Yes | 70 | 0 / 1290240 | Yes | — |
| R22 | 6400S | 6400S | Yes | 157 | 0 / 1446912 | Yes | — |
| R23.1 | 6400US | 6400US | Yes | 1287 | 0 / 1317888 | No | burst passed clean gate |
| R23.2 | 6400US | 9600L | No | 0 | — | No | signal lost |
| R23.3 | 6400US | 8000US | No | 0 | — | No | end of input |
| R24 | 6400VL | 6400VL | Yes | 16 | 129 / 1179648 | Yes | — |
| R25.1 | 6400VS | 6400VS | Yes | 429 | 0 / 1317888 | No | burst passed clean gate |
| R25.2 | 6400VS | 3200M | No | 0 | — | No | signal lost |
| R26 | 8000L | 8000L | Yes | 33 | 0 / 1520640 | Yes | — |
| R27 | 8000M | 8000M | Yes | 77 | 0 / 1774080 | Yes | — |
| R28 | 8000S | 8000S | Yes | 156 | 0 / 1796915 | Yes | 1 timing recoveries; 41 erased symbols |
| R29.1 | 8000US | 8000US | Yes | 1286 | 0 / 1646080 | No | burst passed clean gate |
| R29.2 | 8000US | 9600US | No | 12 | 1583 / 18432 | No | signal lost |
| R30 | 8000VL | 8000VL | Yes | 15 | 255 / 1382400 | Yes | — |
| R31.1 | 8000VS | 8000VS | Yes | 431 | 209 / 1655040 | No | clean gate refused |
| R31.2 | 8000VS | 3200L | No | 0 | — | No | signal lost |
| R32.1 | 9600L | 9600L | Yes | 32 | 0 / 1769472 | No | burst passed clean gate |
| R32.2 | 9600L | 6400L | No | 0 | — | No | end of input |
| R33.1 | 9600M | 9600M | Yes | 75 | 0 / 2073600 | No | burst passed clean gate |
| R33.2 | 9600M | 3200VL | No | 0 | — | No | signal lost |
| R33.3 | 9600M | 9600VS | No | 3 | 1207 / 13824 | No | end of input |
| R34 | 9600S | 9600S | Yes | 155 | 0 / 2142720 | Yes | — |
| R35 | 9600US | 9600US | Yes | 1287 | 672 / 1976832 | No | clean gate refused |
| R36.1 | 9600VL | 9600VL | Yes | 14 | 0 / 1548288 | No | burst passed clean gate |
| R36.2 | 9600VL | 6400VS | No | 4 | 1035 / 12288 | No | signal lost |
| R37.1 | 9600VS | 9600VS | Yes | 431 | 848 / 1986048 | No | clean gate refused |
| R37.2 | 9600VS | 6400VL | No | 0 | — | No | signal lost |
| R37.3 | 9600VS | 4800US | No | 12 | 826 / 9216 | No | signal lost |

#### Coverage

The requested matrix is the five rates from 3200 through 9600 bps crossed with US, VS, S, M,
L and VL, as encoded in the Appendix C mode table in src/tables.h and src/tables.cpp.
Cells are detected files / clean files. A file with conflicting header modes has no assigned
cell. A detected mode counts even when the EOM or clean gate fails.

| Rate (bps) | US | VS | S | M | L | VL | Total |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 3200 | 1 / 0 | 1 / 0 | 1 / 0 | 1 / 1 | 1 / 1 | 1 / 1 | 6 / 3 |
| 4800 | 1 / 0 | 1 / 1 | 1 / 1 | 1 / 1 | 1 / 1 | 1 / 1 | 6 / 5 |
| 6400 | 0 / 0 | 0 / 0 | 1 / 1 | 1 / 1 | 1 / 1 | 1 / 1 | 4 / 4 |
| 8000 | 0 / 0 | 0 / 0 | 1 / 1 | 1 / 1 | 1 / 1 | 1 / 1 | 4 / 4 |
| 9600 | 1 / 0 | 0 / 0 | 1 / 1 | 0 / 0 | 1 / 0 | 0 / 0 | 3 / 1 |
| **Total** | 3 / 0 | 2 / 1 | 5 / 4 | 4 / 4 | 5 / 4 | 4 / 4 | 23 / 17 |

- Expected combinations absent from labels: none.
- Combinations repeated in labels: none.
- Expected combinations absent from unambiguous decoder detections: 6400US, 6400VS, 8000US, 8000VS, 9600VS, 9600M, 9600VL.
- Combinations detected in multiple files: none.
- Expected combinations absent from all header candidates: none.
- Header candidates repeated across files, including conflicting detections: 3200L (R05, R07, R31), 3200M (R08, R25), 3200VL (R11, R33), 4800US (R02, R16, R37), 4800VL (R16, R17), 6400L (R20, R32), 6400VL (R24, R37), 6400VS (R25, R36), 8000US (R23, R29), 8000VL (R05, R30), 9600L (R06, R23, R32), 9600US (R29, R35), 9600VS (R33, R37).
- Header candidates outside the requested matrix: 12800US.
- Files without one assignable header mode: R01, R03, R04, R05, R16, R19, R23, R25, R29, R31, R32, R33, R36, R37.
- Files with a label and a disagreeing detected mode: R16, R23, R25, R29, R31, R32, R33, R36, R37.
- Files with multiple detected bursts: R05, R16, R23, R25, R29, R31, R32, R33, R36, R37.
- Exact file copies: none.

All 30 labelled files had an EOM on their first burst in the labelled mode. Nine
(R16, R23, R25, R29, R31, R32, R33, R36 and R37) also reported alternate modes
without EOM after their first burst. These are decoder false acquisitions in
trailing audio. They account for 12 additional candidates across the nine files.
They do not establish a second transmission or a duplicate input combination.

The baseline receiver skips detections inside the burst it just decoded and resumes
searching after EOM. A candidate over the sync threshold bypasses the extra probe
check used for weaker candidates. A fixed post-EOM holdoff would hide nearby valid
bursts and would still admit false locks later in a long tail. An acquisition fix
needs corroboration from the new candidate's independent header and probes,
scaled to the number of frames available for short bursts. It needs tests with
back-to-back valid bursts, a truncated second burst, these nine tails, and
noise-only controls. This report changes no search thresholds.


#### Seven labelled first-burst failures

Receiver block SNR is post-equalizer. At each file’s measured median and minimum,
I used the same rate and interleaver in appc_sim with AWGN and CCIR poor Watterson
fading, five fixed seeds (7001–7005) per point, 48 kHz, and four blocks’ worth of
input payload before EOM. This is a short stress probe. Simulator SNR is set at
channel input in 3 kHz, so matching the number does not recreate the receiver
estimate or the recording’s time-varying impairment. Each result is exact
and clean trials out of five, in AWGN / poor order. Block numbers are one-based.
None of these primary bursts reported timing recovery or erased symbols.

| File | Mode | Block SNR min / median / max (dB) | Lowest SNR block | Highest raw mismatch (block) | Clean exact at median | Clean exact at min | Evidence and lean |
|---|---|---:|---:|---:|---:|---:|---|
| R09 | 3200S | 7.7 / 43.1 / 44.1 | 39 | 0.20% (39) | 5/5 / 5/5 | 0/5 / 0/5 | Localized capture or tracking dip. The SNR gate alone refused. At the minimum, AWGN still decoded all five payloads exactly, with no clean passes. |
| R10 | 3200US | 0.8 / 42.7 / 44.5 | 312 | 8.01% (311) | 5/5 / 5/5 | 0/5 / 0/5 | Localized capture or tracking dip. Both channels passed at the median and neither recovered at the minimum. The dip also coincided with raw and soft disagreement. |
| R12 | 3200VS | 14.8 / 37.4 / 37.8 | 42 | 6.38% (42) | 5/5 / 3/5 | 5/5 / 0/5 | A localized impairment amplified by poor-channel sensitivity. The worst block crossed both re-encode gates. Poor-channel trials were exact at both levels, but the clean gate rejected some at the median and all at the minimum. |
| R16 | 4800US | 2.3 / 42.9 / 44.9 | 169 | 6.51% (168) | 5/5 / 5/5 | 0/5 / 0/5 | Localized capture or tracking dip. Both channels passed at the median and neither recovered at the minimum. The peak mismatch was one block before the SNR minimum. |
| R31 | 8000VS | 4.8 / 41.6 / 42.8 | 89 | 4.69% (88) | 5/5 / 0/5 | 0/5 / 0/5 | Decoder or mode margin in poor fading. The clean failure is reproducible on poor at the median; the recording also has two blocks below the SNR gate. |
| R35 | 9600US | -0.2 / 41.0 / 42.5 | 494 | 8.53% (494) | 5/5 / 2/5 | 0/5 / 0/5 | Decoder or mode margin in poor fading plus localized impairment. Poor reproduced failure at the median. The recording had 11 low-SNR blocks and five over the hard-disagreement gate. |
| R37 | 9600VS | 12.8 / 37.8 / 38.1 | 87 | 8.88% (87) | 5/5 / 0/5 | 0/5 / 0/5 | Decoder or mode margin in poor fading plus localized impairment. Poor recovered no exact payload at the median, while AWGN passed. Three recording blocks were below the SNR gate and two exceeded both disagreement gates. |

The evidence points to short-lived impairments or receiver tracking sensitivity
rather than uniformly poor signal levels. It does not distinguish a physical
recording defect from receiver tracking behavior during a real fade.

#### Unacquired recordings

These files have no labelled or detected mode, so there is no mode-matched simulation
point or receiver block SNR to report. I measured 300–3000 Hz power in 250 ms Hann
windows relative to full-scale RMS. The 10th percentile is a quiet-window proxy,
not an independent noise measurement. The spectral width is the median central 90%
of band energy in windows at or above median level.

| File | Quiet proxy (dBFS) | Median (dBFS) | 95th percentile (dBFS) | Width (Hz) | Evidence and lean |
|---|---:|---:|---:|---:|---|
| R01 | −75.0 | −17.7 | −17.7 | 2104 | Strong broadband audio preceded or followed by quiet intervals. An acquisition miss or an input with no usable Appendix C preamble remains possible. |
| R03 | −17.8 | −17.7 | −17.7 | 2100 | Nearly constant broadband level and no quiet reference. The evidence leans toward input with no separable Appendix C burst, but does not rule out a detector miss. |
| R04 | −17.8 | −17.7 | −17.7 | 2092 | Nearly constant broadband level and no quiet reference. Same input lean as R03. |
| R19 | −17.8 | −17.7 | −17.7 | 2100 | Nearly constant broadband level and no quiet reference. Same input lean as R03. |

The median in-band share of total energy was 97.8–98.1%. The files were neither
silent nor dominated by a single tone. Signal level alone cannot identify a
modem preamble or establish a recording defect.

**T8** (two 110B Appendix C recordings from the groups.io DVdevelopment depository, about 38 dB SNR;
greybeard-ale's `tools/fetch_testdata.py` fetches them).
- Before the readings in `docs/SPEC-NOTES.md` were corrected, every block of both recordings
  re-encoded with 4-6% mismatch under all 12 variants: nothing decoded.
- After it, **3200VL decodes clean with EOM**: 18 blocks, raw BER 0 in each, block SNR 38.1-38.3 dB.
- 3200L has a 48-symbol gap in the recording near 70.5 s. The receiver used to lose lock there
  after 14 blocks (no EOM, T8 1/2 in greybeard-ale's `tests/run_all.sh`). It now finds the frame
  timing again (one slip, 96 T/2; 65 symbols erased in block 14) and decodes clean with EOM: 36
  blocks, raw BER 0 in each, block SNR 37.98 dB or more. T8 scores 2/2.

**The net burst of 2026-11-25** (3200L, one interleaver block, 4.4 s; mode read from the header and
confirmed by the mini-probes, 0 sign errors in 36).
- RSP2 copy: about 7 dB SNR in 3 kHz, two paths about 1.6 ms apart, -2 Hz, transmitter clock about
  -150 ppm. The receiver follows it to its end and finds the EOM; block SNR 5.8 dB, raw BER 0.081,
  soft BER 0.020: **not clean** (3200 needs 10.5 dB and 0.0005). That is the expected outcome at
  this SNR: in simulation 3200L at 6-9 dB on the moderate and poor channels decodes exactly in at
  most 5 of 30 trials, and Table 17 asks 12-14 dB of 3200 on fading channels.
- FT-897D copy: about 2-3 dB SNR, energy mostly 600-1700 Hz. The sync is in it (coherent sync
  correlation 0.45 against a noise maximum of 0.34), but the receiver's differential detector reads
  0.25, under its 0.30 threshold. It is now found by its mini-probes (below, "Detection under the
  sync threshold"): mode 3200L, 48 frames, 1 probe sign error in 48, block SNR -2.4 dB, no EOM, not
  clean. It cannot decode at that SNR.

## How the numbers were made

- One trial = a random payload of about 1.5 interleaver blocks (so every trial crosses a block
  boundary), sent through the transmitter and channel and decoded. **Exact** = EOM found and every
  byte right. **Clean** = the receiver's quality flag. **Wrong pass** = clean but not exact.
- Channels: AWGN; CCIR good (0.5 ms, 0.1 Hz), moderate (1 ms, 0.5 Hz), poor (2 ms, 1 Hz), two equal
  Rayleigh paths with Gaussian Doppler. SNR is average signal power over noise power in
  3 kHz, as in the standard's Table 17.
- S = short (3 frames) and L = long (36 frames) interleavers. The other interleavers share the
  same receiver path and pass loopback (`test_appc`, 31/31 modes).
- **Tuning seeds 1-30** (30 trials per point, 3-33 dB in 3 dB steps, 13 200 trials):
  `results/run_calib.sh`, records in `results/calib_records.jsonl`. Every receiver and gate
  choice was made on these.
- **Held-out set 1, seeds 100001-100100** (100 trials per point, 20 000 trials):
  `results/run_heldout.sh`. Its first run found 4 wrong passes, all just above the gate's edges,
  so a fixed margin was added (1 dB on the SNR limit, half the soft-BER limit) before set 2 was run.
- **Held-out set 2, seeds 200001-200100** (100 trials per point, 20 000 trials):
  `results/run_heldout2.sh`. Nothing was tuned on it.
- All three sets were run again after the real-air corrections (scrambler form, FEC tap order) and
  the end-of-burst probe check, with the gate unchanged. The records in `results/` are from that run.

## Clean flag

Per rate, every interleaver block must have post-equalizer SNR at or above the limit and soft BER
(the share of LLR weight that the decoded codeword disagrees with) at or below the limit, plus raw
re-encode BER <= 0.06, EOM found and at most 10% mini-probe sign mismatches.

| bit/s | min block SNR (dB) | max soft BER |
|---|---|---|
| 3200 | 10.5 | 0.0005 |
| 4800 | 16.0 | 0.001 |
| 6400 | 17.0 | 0.00015 |
| 8000 | 23.5 | 0.0005 |
| 9600 | 23.5 | 0.00015 |
| 12800 | 25.0 (SNR only, uncoded, not calibrated) | - |

Wrong passes with the gate as committed:

| set | before the real-air corrections | now |
|---|---|---|
| tuning, 13 200 trials | 0 | 0 |
| held-out 1, 20 000 trials | 4 (gate before the margin) | 0 |
| held-out 2, 20 000 trials | 1 (3200L, moderate, 15 dB, seed 200004) | 0 |

Exact decodes rose with the end-of-burst check: held-out 2 from 10 956 to 11 378, held-out 1 from
11 028 to 11 473, tuning from 6031 to 6346; clean on held-out 2 from 8016 to 8019. There is no CRC in
the waveform, so the flag is statistical: a burst can pass with a few residual Viterbi errors.

## Final numbers: held-out set 2

Trials 20000; exact 11378; clean 8019; wrong passes 0 (0.00 per 1000 trials). Seeds 200001-200100.

**awgn** (exact / clean per 1000; SNR in dB)

| mode | 9 | 15 | 21 | 27 | 33 |
|---|---|---|---|---|---|
| 3200L | 1000 / 140 | 1000 / 1000 | 1000 / 1000 | 1000 / 1000 | 1000 / 1000 |
| 3200S | 1000 / 230 | 1000 / 1000 | 1000 / 1000 | 1000 / 1000 | 1000 / 1000 |
| 4800L | 0 / 0 | 1000 / 120 | 1000 / 1000 | 1000 / 1000 | 1000 / 1000 |
| 4800S | 60 / 0 | 1000 / 190 | 1000 / 1000 | 1000 / 1000 | 1000 / 1000 |
| 6400L | 0 / 0 | 1000 / 0 | 1000 / 1000 | 1000 / 1000 | 1000 / 1000 |
| 6400S | 0 / 0 | 1000 / 0 | 1000 / 1000 | 1000 / 1000 | 1000 / 1000 |
| 8000L | 0 / 0 | 120 / 0 | 1000 / 30 | 1000 / 1000 | 1000 / 1000 |
| 8000S | 0 / 0 | 580 / 0 | 1000 / 40 | 1000 / 1000 | 1000 / 1000 |
| 9600L | 0 / 0 | 0 / 0 | 1000 / 0 | 1000 / 1000 | 1000 / 1000 |
| 9600S | 0 / 0 | 0 / 0 | 1000 / 0 | 1000 / 1000 | 1000 / 1000 |

**good** (exact / clean per 1000; SNR in dB)

| mode | 9 | 15 | 21 | 27 | 33 |
|---|---|---|---|---|---|
| 3200L | 230 / 30 | 830 / 510 | 1000 / 960 | 1000 / 1000 | 1000 / 1000 |
| 3200S | 510 / 180 | 930 / 720 | 1000 / 980 | 1000 / 1000 | 1000 / 1000 |
| 4800L | 10 / 0 | 470 / 70 | 960 / 680 | 1000 / 1000 | 1000 / 1000 |
| 4800S | 140 / 0 | 730 / 170 | 980 / 840 | 1000 / 990 | 1000 / 1000 |
| 6400L | 0 / 0 | 90 / 0 | 680 / 260 | 1000 / 830 | 1000 / 990 |
| 6400S | 40 / 0 | 380 / 100 | 830 / 560 | 1000 / 930 | 1000 / 1000 |
| 8000L | 0 / 0 | 10 / 0 | 300 / 60 | 870 / 560 | 1000 / 970 |
| 8000S | 0 / 0 | 130 / 0 | 560 / 180 | 930 / 800 | 1000 / 990 |
| 9600L | 0 / 0 | 0 / 0 | 90 / 0 | 550 / 200 | 960 / 750 |
| 9600S | 0 / 0 | 50 / 0 | 270 / 100 | 720 / 510 | 980 / 890 |

**moderate** (exact / clean per 1000; SNR in dB)

| mode | 9 | 15 | 21 | 27 | 33 |
|---|---|---|---|---|---|
| 3200L | 130 / 0 | 960 / 540 | 980 / 980 | 980 / 980 | 980 / 980 |
| 3200S | 360 / 60 | 910 / 560 | 980 / 920 | 990 / 990 | 990 / 990 |
| 4800L | 0 / 0 | 520 / 0 | 990 / 730 | 990 / 990 | 990 / 990 |
| 4800S | 30 / 0 | 560 / 60 | 980 / 610 | 980 / 950 | 980 / 980 |
| 6400L | 0 / 0 | 20 / 0 | 750 / 30 | 970 / 600 | 970 / 940 |
| 6400S | 0 / 0 | 190 / 0 | 750 / 250 | 980 / 780 | 980 / 940 |
| 8000L | 0 / 0 | 0 / 0 | 50 / 0 | 790 / 80 | 950 / 670 |
| 8000S | 0 / 0 | 10 / 0 | 230 / 10 | 830 / 310 | 950 / 650 |
| 9600L | 0 / 0 | 0 / 0 | 0 / 0 | 80 / 0 | 480 / 0 |
| 9600S | 0 / 0 | 0 / 0 | 60 / 0 | 260 / 70 | 620 / 270 |

**poor** (exact / clean per 1000; SNR in dB)

| mode | 9 | 15 | 21 | 27 | 33 |
|---|---|---|---|---|---|
| 3200L | 10 / 0 | 770 / 20 | 990 / 690 | 1000 / 960 | 1000 / 990 |
| 3200S | 170 / 0 | 850 / 150 | 980 / 770 | 980 / 910 | 990 / 920 |
| 4800L | 0 / 0 | 60 / 0 | 890 / 110 | 1000 / 880 | 990 / 950 |
| 4800S | 0 / 0 | 360 / 0 | 890 / 230 | 980 / 630 | 980 / 880 |
| 6400L | 0 / 0 | 0 / 0 | 50 / 0 | 740 / 0 | 910 / 170 |
| 6400S | 0 / 0 | 0 / 0 | 330 / 10 | 820 / 70 | 950 / 350 |
| 8000L | 0 / 0 | 0 / 0 | 0 / 0 | 20 / 0 | 180 / 0 |
| 8000S | 0 / 0 | 0 / 0 | 30 / 0 | 180 / 10 | 400 / 10 |
| 9600L | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| 9600S | 0 / 0 | 0 / 0 | 10 / 0 | 30 / 0 | 50 / 10 |

## Held-out set 1

Trials 20000; exact 11473; clean 8051; wrong passes 0 (0.00 per 1000 trials). Seeds 100001-100100.

**awgn** (exact / clean per 1000; SNR in dB)

| mode | 9 | 15 | 21 | 27 | 33 |
|---|---|---|---|---|---|
| 3200L | 1000 / 150 | 1000 / 1000 | 1000 / 1000 | 1000 / 1000 | 1000 / 1000 |
| 3200S | 1000 / 210 | 1000 / 1000 | 1000 / 1000 | 1000 / 1000 | 1000 / 1000 |
| 4800L | 0 / 0 | 1000 / 100 | 1000 / 1000 | 1000 / 1000 | 1000 / 1000 |
| 4800S | 70 / 0 | 1000 / 230 | 1000 / 1000 | 1000 / 1000 | 1000 / 1000 |
| 6400L | 0 / 0 | 1000 / 0 | 1000 / 1000 | 1000 / 1000 | 1000 / 1000 |
| 6400S | 0 / 0 | 1000 / 0 | 1000 / 1000 | 1000 / 1000 | 1000 / 1000 |
| 8000L | 0 / 0 | 90 / 0 | 1000 / 40 | 1000 / 1000 | 1000 / 1000 |
| 8000S | 0 / 0 | 560 / 0 | 1000 / 90 | 1000 / 1000 | 1000 / 1000 |
| 9600L | 0 / 0 | 0 / 0 | 1000 / 0 | 1000 / 1000 | 1000 / 1000 |
| 9600S | 0 / 0 | 0 / 0 | 1000 / 0 | 1000 / 1000 | 1000 / 1000 |

**good** (exact / clean per 1000; SNR in dB)

| mode | 9 | 15 | 21 | 27 | 33 |
|---|---|---|---|---|---|
| 3200L | 350 / 40 | 930 / 610 | 990 / 990 | 1000 / 1000 | 1000 / 1000 |
| 3200S | 580 / 140 | 950 / 690 | 1000 / 970 | 1000 / 1000 | 1000 / 1000 |
| 4800L | 10 / 0 | 550 / 60 | 990 / 750 | 1000 / 990 | 1000 / 1000 |
| 4800S | 140 / 0 | 710 / 170 | 970 / 820 | 1000 / 1000 | 1000 / 1000 |
| 6400L | 0 / 0 | 140 / 10 | 800 / 330 | 990 / 940 | 1000 / 990 |
| 6400S | 20 / 0 | 340 / 50 | 910 / 580 | 990 / 960 | 1000 / 1000 |
| 8000L | 0 / 0 | 10 / 0 | 420 / 40 | 930 / 670 | 990 / 980 |
| 8000S | 0 / 0 | 120 / 0 | 590 / 150 | 970 / 750 | 1000 / 1000 |
| 9600L | 0 / 0 | 0 / 0 | 60 / 10 | 630 / 260 | 980 / 820 |
| 9600S | 0 / 0 | 20 / 0 | 340 / 50 | 780 / 570 | 1000 / 940 |

**moderate** (exact / clean per 1000; SNR in dB)

| mode | 9 | 15 | 21 | 27 | 33 |
|---|---|---|---|---|---|
| 3200L | 170 / 0 | 980 / 460 | 1000 / 990 | 1000 / 1000 | 1000 / 1000 |
| 3200S | 340 / 20 | 930 / 580 | 990 / 940 | 990 / 980 | 1000 / 1000 |
| 4800L | 0 / 0 | 510 / 0 | 1000 / 660 | 1000 / 1000 | 1000 / 1000 |
| 4800S | 20 / 0 | 600 / 40 | 980 / 660 | 990 / 950 | 990 / 980 |
| 6400L | 0 / 0 | 30 / 0 | 790 / 70 | 1000 / 550 | 1000 / 930 |
| 6400S | 0 / 0 | 70 / 0 | 830 / 190 | 990 / 770 | 990 / 940 |
| 8000L | 0 / 0 | 0 / 0 | 90 / 0 | 810 / 110 | 980 / 670 |
| 8000S | 0 / 0 | 0 / 0 | 220 / 0 | 820 / 270 | 990 / 710 |
| 9600L | 0 / 0 | 0 / 0 | 0 / 0 | 120 / 0 | 610 / 60 |
| 9600S | 0 / 0 | 0 / 0 | 30 / 0 | 330 / 40 | 670 / 280 |

**poor** (exact / clean per 1000; SNR in dB)

| mode | 9 | 15 | 21 | 27 | 33 |
|---|---|---|---|---|---|
| 3200L | 0 / 0 | 710 / 10 | 990 / 660 | 990 / 890 | 990 / 950 |
| 3200S | 130 / 0 | 820 / 170 | 980 / 710 | 1000 / 970 | 1000 / 990 |
| 4800L | 0 / 0 | 30 / 0 | 840 / 100 | 980 / 830 | 970 / 910 |
| 4800S | 0 / 0 | 250 / 0 | 870 / 200 | 970 / 690 | 1000 / 810 |
| 6400L | 0 / 0 | 0 / 0 | 50 / 0 | 640 / 10 | 830 / 180 |
| 6400S | 0 / 0 | 10 / 0 | 380 / 0 | 840 / 140 | 940 / 250 |
| 8000L | 0 / 0 | 0 / 0 | 0 / 0 | 10 / 0 | 180 / 0 |
| 8000S | 0 / 0 | 0 / 0 | 20 / 0 | 110 / 10 | 340 / 20 |
| 9600L | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| 9600S | 0 / 0 | 0 / 0 | 0 / 0 | 20 / 0 | 60 / 10 |

## --variant auto

Decoded under a wrong variant, a block re-encodes with raw BER 0.07-0.09 at any SNR; under the
right one it falls below that only once the block decodes (3200L on AWGN: 0.035 at 9 dB, 0.012 at
12 dB, but 0.08 at 3 and 6 dB). The old lock test (lowest raw BER under 0.12) sat above that floor,
so it always locked the lowest, which at low SNR is a draw with a bias: the fibo-left scrambler
variant came out lowest in noise whatever was sent. Now a variant is taken only when its raw BER is
at least 4 binomial standard deviations (at the median BER over the block's coded bits) below the
second best; until a block says, variant 0 is used, and earlier blocks are decoded again once one
does.

- Null, tuning seeds 1-8: 379 first blocks at -3 and 0 dB over every coded rate and both
  interleavers. The gap between best and second best never exceeded 2.3 standard deviations
  (99th percentile 1.6). With signal (3-27 dB), every block with a gap of 4 or more named the
  variant sent.
- Tuning seeds 1-30, 3200S and 3200L, AWGN and moderate, 0-12 dB, variant 0 or 7 sent: the old
  test locked a wrong variant in up to 26 of 30 bursts at 3 dB (and in 29 of 29 at 6 dB moderate
  with variant 7); now no burst settles on a wrong variant, and exact decodes are equal or higher at
  every point (3200S AWGN 6 dB: 22 -> 29 with variant 0 sent, 13 -> 18 with variant 7).
- Held-out seeds 200001-200010, every coded rate, S and L, AWGN and moderate, -3 to 21 dB, variant
  0 or 7 sent: 1828 bursts, none settled on a wrong variant, no wrong pass.
- The default (variant 0, not auto) does not run this code.

## Detection under the sync threshold

The differential sync detector (threshold 0.30) reads 0.25 on the FT-897D copy, whose audio
passband is about 600-1700 Hz; noise in the same recordings reaches 0.24, and at threshold 0.20 the
old receiver reported 444 false bursts in an hour of the FT-897D's audio and 483 in the RSP2
capture. Between 0.20 (`detect_floor`) and 0.30 a detection is now taken only when its first 12
mini-probes are there: the channel is fitted on the 184 sync symbols, each probe is matched to it
with one complex gain (best of +-2 T/2), and the mean match must be at least 0.40
(`probe_presence_min`).

Mean probe match of the candidates between 0.18 and 0.30, per input:

| input | candidates | highest |
|---|---|---|
| the FT-897D copy (three cuts) | 126-285 | 0.54 (the burst), then 0.13 |
| white noise, 1 h, synthetic | 7985 | 0.14 |
| noise in 600-1700 Hz, 1 h, synthetic | 284 | 0.20 |
| FT-897D audio, net hour 11:00 | 5140 | 0.35, then 0.17 |
| FT-897D audio, net hour 12:01 | 3184 | 0.18 |
| RSP2 capture of the net | 5061 | 0.31, then 0.13 |
| T8 (both) | 1 | 0.17 |

The 0.35 candidate follows the 110B frame: 36 of 48 probe signs and 5 of the 6 mode-code signs
fit 4800L, so it is probably a weak 110B burst (block SNR 3.8 dB; not decodable). The 0.31 one is
not explained. The limit sits above both.

With the defaults, against the receiver before:
- The FT-897D copy is found in all three cuts (before: in none). No new burst in the 2 h of
  synthetic noise, the two FT-897D net hours or the RSP2 capture.
- Run time on those recordings rises 1-11% (17% on the white noise); memory is unchanged.
- The three simulated sets: exact, clean and wrong passes are identical to the receiver before
  (tuning 6346 / 4533 / 0, held-out 1 11473 / 8051 / 0, held-out 2 11378 / 8019 / 0). 55 more
  bursts are detected at low SNR, none exact and none clean.
- Test (`test_appc`): six 3200L bursts at 0 dB through a 600-1700 Hz passband, and 120 s of noise
  in that band: found 6/6 (before: 4/6), no burst in the noise.

## Against the standard's Table 17

The published figures are BER 1e-4 points; ours are whole-burst exact rates, a stricter test.
Roughly: AWGN meets or beats Table 17 at every rate (3200 exact from 9 dB, 4800 and 6400 from
15 dB, 8000 and 9600 from 21 dB). On the fading channels 3200 and 4800 are close to it.
6400 is a few dB short on the poor channel, and 8000 and 9600 fall well short on moderate and poor
(32- and 64-QAM through 2 ms of spread with 1 Hz of Doppler). That is where more work would go.

## Known misses

- At 27-33 dB on held-out set 2, 90 of 2000 moderate-channel and 331 of 2000 poor-channel bursts
  end without EOM, most of them `signal_lost` in a long deep fade that outlasts the receiver's
  12-frame look-ahead (93 and 367 before the end-of-burst probe check). They are reported, not
  clean, with the bytes decoded so far.
- 12800 bit/s was only tested in loopback.

### Published performance (Table 17, BER 1e-4, average SNR in 3 kHz)
| bit/s | AWGN | Rician | Poor |
|---|---|---|---|
| 12800 | 27 | - | - |
| 9600 | 21 | 30 | 30 |
| 8000 | 19 | 25 | 26 |
| 6400 | 16 | 21 | 23 |
| 4800 | 13 | 17 | 20 |
| 3200 | 9 | 12 | 14 |
