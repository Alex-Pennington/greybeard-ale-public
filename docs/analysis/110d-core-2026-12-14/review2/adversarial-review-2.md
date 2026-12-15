# Adversarial review 2: MIL-STD-188-110D Appendix D performance findings

Reviewer worktree `110d-an-review2`, detached at saga/main `7f79126a`. Modem source `third_party/m110-modem/` from this
worktree, staged to on-demand host 8 (c-32) and built there unchanged (`cmake --build build -j32`, rc=0). Every figure below
comes from a run on host 8 whose JSON line is kept in `review2/results/res/*.jsonl`. The glue is the reviewer's own
(`review2/scripts/rb.py`), not the BER worker's `burst.py`. Its payloads, payload seeds and channel seeds differ from the
worker's (`--seed 100+N` on `m110d_chan`). Its lead and tail are 1 s, not 0.5 s. Each burst: `m110d_tx --wid W --interleaver
long --superframes 20 --rate 9600`, then `m110d_chan --preset poor|awgn --seed S --snr X [extra]`, then `m110d_rx -v`.

Counting, per burst:
- **BER delivered** = bit errors / bits the receiver returned (aligned byte for byte with the payload).
- **BER folded** = (bit errors + bits never returned) / bits sent.
- **BER realigned** (added by this review): each 1024-byte chunk of the output is anchored in the payload by exact
  12-byte matches. Matched chunks are compared at their anchored position. Unmatched chunks (no anchor) are counted
  separately as `unmatched_bits`. This tests for a block slip or a misalignment masquerading as BER 0.5.
- **Stop time** = bytes returned x 8 / user rate. **Diagnostics at the stop**: the probe-fit qualities around the
  receiver's cutoff probe and the cutoff, from `m110d_rx -v` ("eq fit quality ... -> N probes (cutoff c)").

Summaries: `review2/results/summary.txt` (columns named in its header). Variant diffs: `review2/results/diffs/`.

## B1. Requirements transcription: SURVIVES WITH CORRECTION

Checked against the page images of `MIL-STD-188-110D.pdf` printed pp. 240-243 (PDF pp. 245-248), read as images.

Correct as transcribed:
- **D.6.1** wording: Long interleaver, 20-superframe preamble, coded BER no more than 1.0E-5, Poor = ITU-R F.1487
  Mid-Latitude-Disturbed (p. 240).
- **Table D-LXIV**: every AWGN and Poor cell for WID 0-13 matches (p. 241). WID 11 and 12 have "-" for Poor.
- **Notes under the table** (p. 241): AWGN "single, non-fading path ... at least 60 minutes"; Poor "two independent but
  equal average power Rayleigh fading paths, with a fixed 2 ms delay between paths, and with a fading (two sigma)
  bandwidth (BW) of 1 Hz ... at least 5 hours"; SNR "measured in the specified bandwidth".
- **D.6.4** (p. 243): WID 10/Long, 75 Hz offset, 2 ms delay spread, 1 Hz fading BW, 30 dB, at least 5 minutes, repeated
  at -75 Hz, "No BER test is required".
- **D.6.5** (p. 243): the AWGN BER test for WID 10, offset varying continuously at 3.5 Hz/s between -75 and +75 Hz,
  triangle of period 300/3.5 s, 1 hour, BER 1.0E-5 or less at 24 dB. No start point is given.

Corrections:
1. Table D-LXIV is titled "Data performance requirements, **All Bandwidths**". It has one column per channel, with
   per-bandwidth exceptions. There is no "3 kHz column". The values are right.
2. The allowance notes are two, and they differ. The D.6 intro (p. 240) gives **+3 dB** for a modem embedded in a radio
   with no baseband interface. The text under the table (p. 241) gives **+2 dB (+3 dB at 9600 bps and above)**. Both
   name "Table D-LII", not D-LXIV. The +1 dB for mismatched make and model is correct. None applies to this baseband test.
3. Interpretation, not page text: the standard says how long each condition is measured. It says nothing on message
   length, and nothing that requires one continuous transmission. p. 240 item c (the receive-side command set
   above D.6) defines a maximum message duration in interleaver blocks, where 0 means unlimited. Repeated bounded bursts
   totalling 5 hours do not break the text. Neither does one long burst. The worker's 10-minute and 1-hour bursts are
   therefore admissible.

The simulator SNR follows E.5.5. Noise variance is set so that the noise power in `noise_bw_hz` (3000) equals the
input's average burst power / SNR (`src/channel/appe_channel.h:411-415`). The Poor preset is two 0 dB paths at 0 and
2 ms, each with 1 Hz two-sigma fading (`m110d_chan/main.cpp:88-89`).

## B2. Poor channel: WID 2-9 and 13 FAIL: SURVIVES WITH CORRECTION (the mechanism is wrong)

Reviewer's runs: base receiver, Long interleaver, Poor preset, 6 seeds per cell (`results/res/b2.jsonl`,
`b2ctl.jsonl`; `summary.txt`).

| WID | SNR dB | burst | bursts clean | early ends | EOM found | BER delivered | BER folded | BER realigned (matched chunks) | stop s (per seed) | first error s (per seed) |
|---|---|---|---|---|---|---|---|---|---|---|
| 3 | 7 | 10 min | 0/6 | 5 | 0 | 9.3e-2 | 6.0e-1 | 4.9e-3 | 600, 171, 416, 212, 75, 130 | 594, 13, 7, 143, 55, none |
| 3 | 17 | 10 min | 0/6 | 4 | 0 | 3.6e-1 | 5.0e-1 | 2.4e-2 | 600, 587, 539, 600, 437, 61 | 239, 89, 14, 321, 68, 48 |
| 5 | 11 | 10 min | 0/6 | 3 | 2 | 2.4e-1 | 4.2e-1 | 1.1e-2 | 430, 85, 399, 600, 600, 600 | 54, 31, 31, 315, 430, 161 |
| 5 | 21 | 10 min | 0/6 | 1 | 0 | 2.2e-1 | 2.6e-1 | 3.6e-3 | 600, 600, 600, 399, 600, 600 | 445, 522, 31, 138, 154, 530 |
| 7 | 19 | 10 min | 0/6 | 1 | 1 | 3.5e-1 | 3.9e-1 | 3.1e-3 | 600, 392, 600, 600, 600, 600 | 92, 39, 215, 23, 223, 300 |
| 7 | 29 | 10 min | 0/6 | 2 | 1 | 3.0e-1 | 4.1e-1 | 6.9e-4 | 600, 246, 600, 600, 407, 600 | 31, 46, 215, 31, 223, 300 |
| 13 | 11 | 10 min | 1/6 | 2 | 1 | 3.0e-1 | 4.7e-1 | 4.3e-3 | 600, 85, 600, 600, 223, 600 | 54, 31, 23, none, none, 169 |
| 13 | 21 | 10 min | 0/6 | 0 | 1 | 2.7e-1 | 2.7e-1 | 3.4e-3 | all 600 | 422, 38, 269, 253, 253, 177 |
| 3 | 7 / 17 | 30 min | 0/6 each | 6 / 6 | 0 | 1.0e-1 / 3.9e-1 | 8.6e-1 / 8.0e-1 | not computed | see summary | identical to 10 min |
| 5 | 11 / 21 | 30 min | 0/6 each | 4 / 3 | 0 / 1 | 1.9e-1 / 3.5e-1 | 6.1e-1 / 5.1e-1 | not computed | see summary | identical to 10 min |
| 7 | 19 | 30 min | 0/6 | 4 | 0 | 4.0e-1 | 5.6e-1 | not computed | see summary | identical to 10 min |
| 1 (control) | 3 | 10 min | 5/6 | 1 | 5 | 0 | **1.7e-3** | 0 | 600, 593.9, 600 x4 | none |
| 10 (control) | 31 | 10 min | 2/6 | 0 | 6 | 2.7e-6 | 2.7e-6 | 2.7e-6 | all 600 | 405, 136, 262, none, 25, none |

2-minute bursts (6 seeds each) fail too. Per cell, 2 to 5 of 6 bursts are clean, and folded BER is 5.7e-2 (WID 13,
21 dB) to 2.2e-1 (WID 3, 17 dB). Shorter messages improve the clean fraction but do not bring any cell near 1e-5. 30-minute
cells that ran last (6 seeds each, `summary.txt`): WID 7 at 29 dB folded 5.9e-1; WID 13 at 11 dB 6.3e-1; WID 13 at
21 dB 4.8e-1; 0 of 18 clean. Controls at 30 minutes: WID 10 at 31 dB has 3.1e-6 folded, every burst reaching the EOM.
WID 1 at 3 dB lost its end again in 1 of 6 bursts (stopped at 1792 s of 1800, no EOM), giving 7.4e-4 folded. That
makes 2 of 12 WID 1 bursts of 10 or 30 minutes with this loss.

What survives: the FAIL verdict. On the reviewer's own seeds and payloads, 1 of 48 ten-minute bursts of WID 3, 5, 7 and
13 is clean, at the table SNR and at +10 dB. Every cell's folded BER is 0.26-0.86. Even counted the most charitable
way, over only the 1024-byte chunks that still match the payload, BER is 6.9e-4 to 2.4e-2, 70 to 2400 times the limit.

What the review tested as possible artefacts, and the result:
- **One long burst / length cap.** Bursts of 10 and 30 minutes with the same seed share their first 10 minutes of
  channel. Their stop times and first-error times are identical across that shared span (table). The receiver's
  behaviour does not depend on the file's length, and there is no whole-file cap in file mode: `--max-message`
  (default 120 s) applies only to `--stream` (`m110d_rx/main.cpp:114,145-148,163`). The standard does not require one
  continuous transmission (B1 item 3), and bounded 10-minute bursts fail too.
- **Folding an early end.** Variant A (B3) removes the early end entirely. BER delivered stays 0.29-0.36.
- **Payload or reference mismatch after a resync.** The realigned count finds **no** slip in any burst (0 chunks
  shifted). The unmatched chunks are garbage (per-minute BER about 0.50), not shifted payload.
- **The simulator's Poor channel being too harsh.** Same simulator, same seeds: receiver variant B meets 1e-5 (B3).
  The channel is not the limit.

What falls: the mechanism. "In every burst the receiver ends early or loses lock" puts the early end first, and it is
the minor symptom. At +10 dB, 11 of 12 WID 5 and WID 13 bursts run to the end of the signal and still carry BER 0.22-0.27.
The per-minute BER shows the pattern: clean minutes, then about 0.50 from one minute on (for example WID 5, 21 dB,
seed 1: 0, 0, 0, 0, 0, 0, 0, 0.29, 0.50, 0.50). It occasionally recovers later (WID 3 7 dB seed 3; WID 5 11 dB seed
6; WID 7 19 dB seed 1). Loss of carrier lock in a fade, with a later re-capture, fits that pattern. At the mid-burst
stops the diagnostics show the end rule firing on a mis-tracked probe, not on an absent signal. Example: WID 7, 19 dB,
seed 2, stopped at 391.7 s. The probe fits around the cutoff are 0.60, 0.59, 0.62, **-0.36, -0.35**, 0.55, 0.58
(cutoff 0.164), and only 1.7 % of the remaining probes fall below the cutoff. The signal is there. The fits before the
dip are about 0.6 against about 0.95 in a tracked burst, and the two negative fits are what a mis-rotated probe gives.
"First error at the same time at all SNRs" is confirmed (WID 7 seeds 3, 5 and 6 at 19 and 29 dB: 215.0, 222.7, 299.5
s both). Each seed's fading pattern is the same at both SNRs, so the trigger is a fade event, not noise.

Correction to the controls: WID 10 at 31 dB holds (2.7e-6 folded, every burst to the EOM). **WID 1 at 3 dB is not
clean on the reviewer's seeds.** Seed 2 stopped at 593.9 s with no EOM. The cutoff fell 3 probes before the true end,
in a fade, with fits after it of 0.10, 0.14, 0.37, -0.08, 0.23, against a cutoff of 0.085. The final 912 bits were
lost: folded 1.7e-3 over 6 bursts. That is the end rule firing at the end of the signal. Its weight in a 5-hour
measurement depends on how many messages are sent, which the standard leaves open (B1 item 3). The worker's "WID 1
MEETS" rests on five 1-hour bursts. On this evidence it is **NOT ESTABLISHED**.

## B3. Attribution: the end rule is NOT the cause

Variants were built on host 8 from copies of `src/m110d/appd_rx.h`. Each is an experiment to attribute the failure,
not a fix. Diffs are in `results/diffs/`.
- **A**: never end on poor probe fits (`eq.nprobes = M`, inserted before `appd_rx.h:1704`). The burst ends on the EOM
  or at the end of input.
- **B**: every WID gets the tuning WID 1 and WID 10 Long already have: `hold_freq_on_fade = true` (`:1270`),
  `slow_frequency_loop = true` (`:1313-1315`, so kFrA/kFrB 0.15/0.01 in place of 0.5/0.15), the WID 1 initial frequency
  search (`:1299`), the 200 ms low-fit end rule (`:1690`) and the WID 1 resume (`:1704`).
- **AB**: both.
- **S**: only `slow_frequency_loop = true`. **H**: only `hold_freq_on_fade = true`. **SH**: both.

10-minute bursts, Poor, same 6 seeds as base (`results/res/b3.jsonl`, `b3sub.jsonl`):

| WID, SNR | base folded (clean) | A | B | AB | S | H | SH |
|---|---|---|---|---|---|---|---|
| 3, 7 dB | 6.0e-1 (0/6) | 2.9e-1 (0/6) | **0 (6/6)** | 0 (6/6) | not run | not run | not run |
| 5, 11 dB | 4.2e-1 (0/6) | 3.0e-1 (0/6) | **0 (6/6)** | 0 (6/6) | 1.4e-1 (5/6; delivered BER 0) | 2.3e-1 (2/6) | 1.4e-1 (5/6; delivered BER 0) |
| 7, 19 dB | 3.9e-1 (0/6) | 3.6e-1 (0/6) | **2.3e-7 (5/6)** | 2.3e-7 (5/6) | 2.3e-7 (5/6) | 2.3e-1 (2/6) | 2.3e-7 (5/6) |
| 13, 11 dB | 4.7e-1 (1/6) | 3.4e-1 (1/6) | **0 (6/6)** | 0 (6/6) | not run | not run | not run |
| 3 / 5 / 7 / 13 at +10 dB | 0.26-0.50 (0/24) | not run | not run | **0 (24/24)** | not run | not run | not run |

WID 7 under B: 4 bit errors in 17,280,000 bits.

Verdict on the attribution:
- **The end rule is not the cause.** A removes every early end, and BER stays 0.29-0.36. The first errors fall at the
  same instants as in base.
- **The primary cause is the data-phase frequency loop gain.** For WID 2-9 and 11-13, `track_probes` runs the fast
  loop (`appd_rx.h:1313-1315`: `slow_frequency_loop = w.waveform == 1 || wid10_long`, kFrA 0.5, kFrB 0.15). Switching
  only that to the slow gains (S) leaves WID 5 and WID 7 with no errors in any delivered bit, apart from WID 7's 4
  bits. Holding the drift term through fades (H) alone does not fix it.
- **The end rule is a secondary cause**, and it shows once tracking holds. Under S, WID 5 seed 2 stops at 84.5 s with
  zero errors in the 84.5 s delivered: a false end on the two-low-fit rule (`appd_rx.h:1690-1703`, `low_fits = 2` for
  WID 5-13). B, which also carries the 200 ms rule and the WID 1 resume, rides through it. The WID 1 control's
  end-of-burst loss is the same rule. A decodes WID 1 seed 2 clean to the EOM; B, which keeps WID 1's own rule,
  still stops at 593.9 s.
- **Mechanism, inference:** the fast loop pulls the frequency estimate in a partial fade, where the composite two-path
  phase turns quickly. The unwrap about the prediction (`appd_rx.h:1356`) then lands a whole cycle off, at ±1/(2 x
  frame length), and the rest of the data is lost until a later re-capture. That fits the per-minute BER pattern of
  clean, then 0.50, then sometimes clean again. It was not instrumented.

Limits: B was run at 10 minutes x 6 seeds per cell. That is 1 hour of signal, not the standard's 5 hours, so the
result is INDICATIVE that the receiver class can meet the table. It is not a measured MEETS. B was not run on AWGN or
on WID 2, 4, 6, 8, 9 and 11-12. Its effect there is unknown. On WID 10 Long at 31 dB, B gives 2.8e-6 on 2 seeds,
like base. Variant F (the fast loop for WID 10 Long) breaks WID 10 on Poor (B4). That is a second, independent sign
that the loop gain decides Poor performance.

## B4. D.6.5 sweep FAILS; D.6.4 MEETS: SURVIVES WITH CORRECTION

What was run against what the standard defines. D.6.5 is a triangle of ±75 Hz at 3.5 Hz/s, on AWGN at 24 dB, for
1 hour. The worker ran that, at three start points (`ber-report.md:238-240`), and it FAILS. Its diagnostic contrast,
"a 3.5 Hz/s drift fails, 0.5 Hz/s passes", is **not a D.6.5 comparison**. Those runs were `--fdrift 3.5` and
`--fdrift 0.5` over 120 s, an unbounded linear drift that reaches 420 Hz and 60 Hz (`raw/*.jsonl`, `--fdrift` rows;
`m110d_chan` help: "linear frequency drift"). The 420 Hz case lies far outside the standard's ±75 Hz. The verdict
stands. That contrast should not be cited as evidence.

Reviewer's runs: WID 10 Long, AWGN 24 dB, `--sweep A:R` (`results/res/b4.jsonl`).

| sweep | var | length | seeds | BER folded | first error | receiver's reported offset |
|---|---|---|---|---|---|---|
| ±75 Hz, 3.5 Hz/s (D.6.5) | base | 60 min | 1 | 5.00e-01 | 0.0 s | 3.91 Hz |
| ±75, 3.5 | base | 2 min | 1 | 5.20e-01 | 0.0 s | 3.91 Hz |
| ±75, 3.5, **Short** interleaver | base | 2 min | 1 | 5.10e-01 | 0.0 s | 3.91 Hz |
| ±30, 3.5 | base | 2 min | 1 | 5.20e-01 | 0.0 s | 3.91 Hz |
| ±20, 3.5 | base | 2 min | 1 | 5.20e-01 | 0.0 s | 3.91 Hz |
| ±10, 3.5 | base | 2 min | 1 | 0 | none | 0.15 Hz |
| ±75, 1.0 | base | 2 min | 1 | 5.01e-01 | 0.0 s | 1.10 Hz |
| ±75, 0.5 | base | 2 min | 1 | 0 | none | 0.69 Hz |
| constant +75 Hz | base | 2 min | 1 | 0 | none | 75.00 Hz |
| ±75, 3.5 | F (WID 10 Long on the fast loop) | 10 min | 4 | 6.26e-01 (1 of 4 failed the WID checksum) | 0.0 s | 3.9 Hz |
| ±75, 3.5 | B (WID 1 tuning: ±37.5 Hz initial search, slow loop, hold on fade) | 2 min | 2 | 5.20e-01 | 0.0 s | 3.91 Hz |

The sweep fails from the first data bit, not at a turnaround. The tracking gain does not rescue it. Variant F
(`results/diffs/variant_F.diff`, one line: WID 10 Long back on the fast loop gains, kFrA 0.5 / kFrB 0.15) still fails
the sweep. On Poor at 31 dB it also breaks WID 10, which base passes: BER delivered 0.295 on 2 seeds, against 2.7e-6
for base. The slow loop that `appd_rx.h:1313-1315` gives WID 10 Long is needed on Poor, and it is not what limits the
sweep.

What limits it, with the code:
- The carrier offset is estimated **once, at the first locked superframe** (`lock_on`, `appd_rx.h:666`, via
  `estimate_freq`, `appd_rx.h:555-567`). Only WID 0 re-estimates on the final superframe (`appd_rx.h:925-940`). The
  reported offset matches that point in time. For every 3.5 Hz/s ramp it is 3.91 Hz, which is 3.5 Hz/s x 1.1 s, and
  the preamble starts after the 1 s lead. At 1 Hz/s it is 1.10 Hz.
- The data-phase loop starts with no residual and no drift (`double fr = 0, dfr = 0;`, `appd_rx.h:1274`). It measures
  probe-to-probe rotation, unwrapped about its prediction (`appd_rx.h:1356`). WID 10 probes are 288 symbols (120 ms)
  apart (`appd_tables.h:142`), so an untracked residual beyond ±1/(2 x 0.12 s) = ±4.17 Hz aliases.
- **Inference**, not measured: the offset accumulated over the 20-superframe preamble, between the lock point and the
  first probe, exceeds 4.17 Hz at 1 Hz/s and stays below it at 0.5 Hz/s. That bounds the lock-to-data interval at
  roughly 4-8 s. The receiver therefore enters the data phase off by a whole cycle, and every bit is lost. The ±10 Hz
  sweep passed once. Its triangle turns back every 5.7 s, so the residual at data start depends on the phase; one seed
  does not show it is reliable. A receiver fix would need the preamble to give the drift, or the offset at its end.

D.6.4 (±75 Hz static, Poor, 30 dB) was not re-run on Poor. The worker's 20 runs in `raw/dop.jsonl` all hold sync,
find the EOM and lose no bits (bit errors 0-182 per 5.76e6 bits). The standard requires sync only, so "MEETS" is
supported by the worker's data. The reviewer's 2-minute AWGN run at constant +75 Hz decoded clean.

## B5. AWGN every WID MEETS: SURVIVES

From `110d-an-ber/.../ber/results/ber_results.csv`, AWGN rows at offset 0. Every WID 0-13 has 0 errors, 0 missing bits,
0 sync failures and 0 early ends. The bits per cell run from 1.08e6 (WID 1, 2) to 5.76e7 (WID 12). With zero errors,
1e-5 is supported at 95 % confidence once a cell has at least 3.0e5 bits, and every cell clears that by 3.6x or more.
Signal hours: WID 0 12 h, WID 1 2 h, every other WID 1 h. Each cell meets 60 minutes. Sync failures and early ends are
counted by `aggregate.py:25-26`, and missing bits are folded in as errors (`:31`). The SNR is the E.5.5 definition (B1).

The data supports no cell less than its verdict. One limit applies: WID 2-13 are **one** 60-minute burst each. The
acquisition rate was measured once per cell. The standard asks for BER over 60 minutes, not acquisition statistics,
so that is not a defect in the verdict.

Spot checks (reviewer's payloads and seeds, 10 min each, 2 seeds; `results/res/b5.jsonl`):
- WID 7 Long, AWGN 13 dB: 5,760,000 bits, 0 errors, EOM found on both seeds.
- WID 12 Long, AWGN 30 dB: 19,200,000 bits, 0 errors, EOM found on both seeds.

## B6. WID 12 Short through a 300-2900 Hz filter: SURVIVES

`m110d_tx --wid W --interleaver s --text "PAYLOAD STEP DWS 1 T7K3QZ" --lead 1 --tail 1 -o tW.wav; m110d_chan
--bandpass 300:2900:8 tW.wav cW.wav; m110d_rx cW.wav`, W = 10, 11, 12 (raw output `results/b6.txt`):
- WID 10: `text=PAYLOAD STEP D10S 1 T7K3QZ`, eq_snr_db 37.2.
- WID 11: `text=PAYLOAD STEP D11S 1 T7K3QZ`, eq_snr_db 23.6.
- WID 12: acquired, wid 12, eom=1, bytes=26, `text=\x04&\xc8\xd0|\xb6\x1b+\x8fM\xf4\xce\xcb(|\x91\x0c\x94\xe7\x9d\xfc\xd3K3QZ`.
  The first 23 bytes are corrupt and the last 3 are correct. Unfiltered, the same WID 12 file decodes correctly.

Confirmed as stated. No noise was added, and the channel seed is the default. Not attributed further.

## Not reached

- No 5-hour Poor measurement of any variant. B and AB are 1 hour per cell (6 x 10 min).
- 30-minute bursts of variants A, B and AB were dropped for time. Every 30-minute baseline and control cell ran
  (6 seeds each).
- `review2/scripts/__pycache__/` (from one `py_compile` syntax check on Saga) is left in place. Removing it was refused
  by the permission system.
- S, H and SH were run on WID 5 and 7 only. B was not run on WID 2, 4, 6, 8, 9, 11 or 12, or on AWGN, so whether the
  slow loop costs anything on AWGN or on the QAM WIDs is unknown.
- B4: no variant that re-estimates the carrier at the end of the preamble, or estimates drift there, was built. The
  preamble-drift explanation is inference from the reported offsets and the ±4.17 Hz alias limit. D.6.4 was not
  re-run on Poor.
- The sim report (`110d-an-sim`) was checked only for the B6 case. The `110d-an-sindri` audit was not read.
- The mechanism inside a fade (fast loop pulled off by the composite phase, then a whole-cycle unwrap) was not
  instrumented.

## Verdicts

| claim | verdict |
|---|---|
| B1 requirements transcription | SURVIVES WITH CORRECTION (table is "All Bandwidths"; two differing embedded-modem allowances, both citing Table D-LII) |
| B2 Poor: WID 2-9 and 13 FAIL; WID 0, 1, 10 MEET | SURVIVES WITH CORRECTION. FAIL confirmed (1 of 48 clean). The mechanism is mainly loss of carrier lock, not early ends. WID 1 MEETS is NOT ESTABLISHED (2 of 12 bursts lost their last block to the end rule) |
| B3 attribution | The end rule is NOT the cause. The fast data-phase frequency loop is (`appd_rx.h:1313-1315`); the end rule is secondary |
| B4 D.6.5 FAILS, D.6.4 MEETS | SURVIVES WITH CORRECTION. The 3.5 vs 0.5 Hz/s drift contrast is not a D.6.5 test. The limit is a single carrier estimate at preamble start with no drift term |
| B5 AWGN all MEET | SURVIVES |
| B6 WID 12 Short filter corruption | SURVIVES |
