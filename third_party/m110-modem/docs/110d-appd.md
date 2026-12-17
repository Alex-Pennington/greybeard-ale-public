# MIL-STD-188-110D Appendix D receiver (3 kHz)

## Receiver change gate and full measurement (#247)

From the repository root, run the short gate with
`python3 -I tools/harness.py run t1:110d-channel --no-reuse`.
Each row uses one minute of deterministic payload, Long interleaving
and 20 preamble superframes. The receiver must return the expected
mode, valid WID checksum, full payload length and EOM. The Table D-LXIV
coded BER limit is 1e-5. These short samples do not establish compliance.

### Short gate, 2026-12-15

Receiver at `f8ca7826`. All six decodes were complete in 35.5 seconds.

| Case | WID | SNR dB | Compared bits | Wrong |
|---|---:|---:|---:|---:|
| AWGN 8PSK | 7 | 13 | 288,000 | 0 |
| AWGN 16QAM | 8 | 16 | 384,000 | 0 |
| AWGN 32QAM | 9 | 19 | 480,000 | 0 |
| AWGN 64QAM | 10 | 21 | 576,000 | 0 |
| AWGN 256QAM | 12 | 30 | 960,000 | 0 |
| Poor BPSK | 3 | 7 | 36,000 | 0 |

### Full measurement on saga

Run from a clean checkout on saga. The harness runs locally under
`nice -n 19 ionice -c3` with at most four parallel decodes.

    python3 -I tools/harness.py run t1:110d-full --no-reuse

Find the run ID in `local/test-results/T1/last.json`. Paste the Markdown from
`local/test-results/T1/runs/<run_id>/110d-channel-measurement.log`
here after checking the revision and date. Each Table D-LXIV row aggregates
errors and compared bits across six ten-minute AWGN bursts or thirty
ten-minute Poor bursts. WIDs 11 and 12 have no Poor requirement.
D.6.4 checks WID 10 synchronization and completeness for four five-minute
bursts per sign with no BER limit. D.6.5 checks WID 10 at 24 dB over six
ten-minute swept bursts at the same BER limit as the table.

The full Table D-LXIV, D.6.4 and D.6.5 measurement is recorded below from the #243 and #244
runs, made by hand before this command existed. Run the command again only after a receiver
change that the per-modulation gate above cannot vouch for, or at the ready check if the
receiver has changed since the last recorded run.

## Moving carrier, 2026-12-15 (#244)

A single carrier estimate can be stale by the end of a long preamble.
The receiver now estimates frequency separately on each nine-symbol
fixed section. It uses local estimates for count and WID votes and as
the final reference when at least two sections are strong (correlation
≥ 0.94), at least 90% of present sections qualify and the span including
the initial lock exceeds 1.1 Hz. Weak sections retain the initial lock.

For waveforms with probes, the receiver unwraps phase steps over about
two seconds and compares three whole-cycle alternatives by correlating
within each probe. If every probe scores at least 0.90 and the steps
span at least 0.85 Hz, the first resolved step seeds the frequency loop
and the message uses gains 0.75 and 0.35. Otherwise the previous loop
settings apply. These thresholds are receiver choices.

At **3 kHz**, D.6.5 passed on WID 10 Long, K=7, 20 superframes, AWGN
24 dB and a ±75 Hz triangle at 3.5 Hz/s. Six different one-hour starts
gave zero errors in 207,360,000 bits, including both edges and a turn
inside the preamble. Sixty random three-minute starts and three starts
each at 1, 3, 5, 6, 7, 20 and 32 superframes also had zero errors.
D.6.4 held sync and full length in four five-minute Poor runs at each
of ±75 Hz, 30 dB. D.6.4 imposes no BER limit.

In one-hour tests from zero at 24 dB, 10, 11, 12 and 14 Hz/s had no
errors. BER was 6.77e-6 at 16 Hz/s and 5.53e-5 at 17 Hz/s. Acquisition
failed at 18, 20 and 24 Hz/s. Each rate used one seed. These results
do not establish a general tracking limit, performance at other
bandwidths, or performance under simultaneous sweep and fading.

With the same Long framing and no sweep, all 444 Table D-LXIV bursts
matched the #243 receiver byte for byte. Each Poor cell covered five
hours and each AWGN cell one hour. None ended early. The worst Poor
BER was 4.72e-6 on WID 10. AWGN returned 238,770,000 correct bits.
All 123 non-Long comparisons also matched, including 12 shared early
endings. The receiver retained all 448 clean and 422 Poor traffic
passes. Swept passes rose from 55 to 417 out of 449. No previously
correct individual message was lost.

At 24 dB, 6 dB below the WID 12 AWGN test point, swept stream seed
15392 now recovers two headers but delivers corrupt data. One message
retains EOM and the other returns a full 20,480-byte block. Header
checks and EOM cannot verify payload integrity. D.5.4.3 allows omitted
EOM, so the receiver still delivers completed blocks without it.

See the [measurements and reproduction commands](../../../docs/analysis/110d-core-2026-12-14/fix-244/report.md).

## Long interleaver performance, 2026-12-14 (#243)

On Long, the receiver votes on the last preamble frame, uses the slower
frequency loop (0.15 and 0.01), and tracks shifted probes on the D.5.2.2
grid. It measures path support over at least one block when available.
The residual check can still correct the probe variant.

D.5.4.3 permits omission of EOM. At a complete Long block boundary the
receiver tests the next two half-second windows together. If their mean
fit falls below half the noise cutoff, reception ends at the final mini-probe
(D.5.4.4). This rejects isolated noise peaks between messages. The consecutive
loss check still allows a weak tail to complete a block. The windows and
thresholds are receiver choices. The D.5.4.5 EOM scan is unchanged.

With K=7 and 20 preamble superframes, all Table D-LXIV cells passed.
Each Poor cell used 30 ten-minute bursts and each AWGN cell used six.
All returned full payloads and EOM. The worst Poor BER was 3.8484e-6
on WID 10. All 238,770,000 AWGN bits were correct. Three additional
one-hour Poor bursts per WID on 3, 7 and 10 met the BER target without
early endings. WID 10 held sync for four five-minute Poor bursts at
each D.6.4 offset (±75 Hz, 30 dB). Before #244, D.6.5 failed at 24 dB with
BER 0.59273 and one missed acquisition in six bursts. See the retest above.

All 123 non-Long comparisons matched. The receiver passed 866 of 928
short-message and stream cases, including all 805 baseline passes and
all 32 additional WID 2 Poor pairs. Seed 6140 with a 0.2 s gap produced
two correct padded 384-byte records. The 62 shared failures limit claims
of reliable short-message delivery. See the [measurements and commands](../../../docs/analysis/110d-core-2026-12-14/fix-243/round3/report.md).

## Handoff

This section describes the receiver as imported into greybeard-ale (`third_party/m110-modem`,
from `9f73309`), with the multipath fixes of branch `feat/m110-t6-110d` (a RAKE for WID 0, and
two probe checks for WID 1-13; see "Multipath fixes (T6, `feat/m110-t6-110d`)"). The text
below up to that section was written on `fix/110d-track-gates`, cut from master `fbe0089`: the
equaliser receiver with streaming input (`m110d_rx --stream`) and the band-limiting channel
condition (`m110d_chan --bandpass`), with presence gates sized to each correlation's noise
floor, which take WID 0 to its Table D-LXIV AWGN value (see "Presence gates and WID 0"). The
WID 1-13 end-of-signal checks on the mini-probes are now set the same way (see "Probe end
checks (WID 1-13)"). The symbol-timing loop's update gate is now sized from the probe noise floor
too, and the frequency loop's gate stays at 0.3 (see "Tracking gates (WID 1-13)"). The sections
below it hold the detail and the full measured tables.

For later #23 results, see [WID 0 on ITU Poor (#23)](#wid-0-on-itu-poor-23),
[WID 0 BER bench](#wid-0-ber-bench) and
[WID 1 full-duration synthetic BER runs](#wid-1-full-duration-synthetic-ber-runs).

### T6 summary (`feat/m110-t6-110d`, 2026-11-28)

- **Score.** Fading at 10 seeds 367 to 389 of 400; default 109 to 110 of 110; held-out fading
  (seeds 11-30) 623 to 769 of 800. awgn 121/150, foff 240/240, drift 105/105, ppm 270/270 and
  static 36/45 are unchanged, cell for cell. No cell is worse than at greybeard-ale `dd4b58a`.
- **Changes.** WID 0: a RAKE over chip delays -7 to +7, the block presence check on the
  combined correlation, maximal-ratio soft bits. WID 1-13: the probe variant re-chosen on the
  CIR fit when the first choice fits nothing, and the equaliser support measured on at least
  the first 4 probes. No command line, output format or exit code changed; `channel.py` gains
  `--seed-start`.
- **Checks on the tip.** Interop 60/60 (48 kHz, 8 kHz, 8 kHz stdin); `--stream` 60/60 with no
  extra message at 48 kHz and inside 1 h of noise at 8 kHz; WID 0 AWGN 10/10 at -6 dB; both
  selftests pass; `ctest` 41/56 with the same 15 failures as at `dd4b58a`. Not run:
  `stream.py --pace 1`.
- **Left open.** Held-out WID 10 Poor cells at 17-18 of 20. (WID 0 on ITU Poor at -1 dB, open
  here at 2/10 and 7/20, now meets its Table D-LXIV requirement: "WID 0 on ITU Poor (#23)".) WID 10 on ITU good @30 (8/10) is
  the equaliser limit on a slow notch, not a Table D-LXIV cell. static-wid2 on WID 7, 10 and
  13 is outside Table D-LXV's pairing.
- **Next** (greybeard-ale #23). The remaining held-out WID 10 Poor seeds.

### State of the receiver

- **Clean interop set** (60 files from another transmitter, every 3 kHz waveform, WID 0-13,
  four interleavers, five variants). It passes 60/60 on WID and interleaver and 60/60 on text
  with EOM as expected, at 48 kHz and at 8 kHz (measured on `fix/110d-track-gates`). As one
  continuous `--stream` feed it gives the 60 messages in order, none doubled, at 48 kHz as fast
  as it goes and at 8 kHz at real-time pace, and at 8 kHz inside 1 h of noise at 30 dB with no
  extra message (measured on `fix/110d-probe-gate`; see "Streaming input").
- **Implemented:**
  - preamble acquisition over +-112.5 Hz;
  - WID, interleaver and constraint-length detection;
  - payload decode for Walsh, BPSK, QPSK, 8PSK and 16/32/64/256QAM, with K=7 coding;
  - frequency tracking and symbol-timing tracking;
  - a probe-aided block MMSE-DFE equaliser for WID 1-13;
  - any input rate from 6840 Hz up, and a WAV on stdin;
  - streaming: `--stream` decodes a continuous feed on stdin and prints each transmission
    when it completes, with memory bounded by `--max-message` (default 120 s).
- **Not implemented:** K=9 coding.
- **WID 0 in AWGN** (file 1, SHORT, 10 seeds per SNR): 10/10 from -6 dB up, the Table D-LXIV
  value; 8/10 at -7 and -8 dB, 7/10 at -9 dB. Master `40683df` gave 0/10 at -6 dB and below,
  and 9/10 from -5 to -2 dB (measured).
- **WID 1-13 in AWGN** (the SHORT file of each WID, 10 seeds, D-LXIV -9 to +20 dB): 10/10 at
  the Table D-LXIV value for every WID. WID 1 at D-LXIV -3 dB went from 0/10 to 5/10 with the
  probe end checks, then from 5/10 to 9/10 with the timing gate. No other cell moved at either
  step (measured; tables in "Probe end checks (WID 1-13)" and "Tracking gates (WID 1-13)").
- **Checks on this branch:** `m110d_rx --selftest` gives `selftest_mismatches=0`;
  `m110d_chan --selftest` gives PASS, including the band-pass checks; `ctest` passes 33/33;
  every exit status 0 (measured on `fix/110d-track-gates`, and the same on master `fbe0089`).
  `stream.py` was not rerun on this branch.
- **STD-AMB-001:** files 56 and 57 acquire only with the PN running continuously across the
  section. The main matrix acquires only with PN restarting per Walsh symbol. The receiver
  finds whichever is in use.

### Channel matrix as it stands (measured)

Default files: WID 0, 3, 13, 7 and 10, all SHORT. Seeds: 3, and 10 for fading. Each cell is
one decode of a burst, not a BER figure.

| Matrix | Before tracking (`c10b5da`) | Tracking (`79de273`) | Equaliser, master `1f02930` | Equaliser, `fix/110d-drift` | master `db8329a` | `feat/110d-stream` | `fix/110d-wid0` | master `fd4a952` | `fix/110d-probe-gate` | master `fbe0089` | `fix/110d-track-gates` | greybeard-ale `dd4b58a` | `feat/m110-t6-110d` |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| default (110) | 87 | 95 | 104 | 104 | 104 | 104 | 109 | 109 | 109 | 109 | 109 | 109 | 110 |
| awgn (150) | not split out (the baseline ran awgn in one combined table) | 111 | 116 | 116 | 116 | 116 | 121 | 121 | 121 | 121 | 121 | 121 | 121 |
| foff (240) | 135 | 240 | 240 | 240 | 240 | 240 | 240 | 240 | 240 | 240 | 240 | 240 | 240 |
| drift and D.6.5 sweep (105) | 60 | 105 | 100 | 105 | 105 | 105 | 105 | 105 | 105 | 105 | 105 | 105 | 105 |
| ppm and ppm drift (270) | 144 | 270 | 270 | 270 | 270 | 270 | 270 | 270 | 270 | 270 | 270 | 270 | 270 |
| static (45) | 6 | 6 | 36 | 36 | 36 | 36 | 36 | 36 | 36 | 36 | 36 | 36 | 36 |
| fading, 10 seeds (400) | 70 | 93 | 322 | 322 | 322 | 322 | 367 | 367 | 367 | 367 | 367 | 367 | 389 |
| fading, held-out seeds 11-30 (800) | | | | | | | | | | | | 623 | 769 |

- The last two columns are fresh builds of greybeard-ale `dd4b58a` (the import of `9f73309`)
  and of `feat/m110-t6-110d`, run on a c-4 bench host. `dd4b58a` reproduces the
  `fix/110d-track-gates` column. The branch's cells come from one run per change (see
  "Multipath fixes (T6, `feat/m110-t6-110d`)"); every change was measured against the one
  before it on the same seeds, and no cell is worse than at `dd4b58a`. The one default cell
  that moved is WID 0 Poor @30, 2/3 to 3/3. Fading by file at 10 seeds: WID 0 53 to 72,
  WID 3 78 to 79, WID 13 80 to 80, WID 7 78 to 80, WID 10 78 to 78. Seeds 11-30 were held
  out while the changes were designed.

- The last two columns are full runs from fresh builds of master `fbe0089` and of
  `fix/110d-track-gates`, compared cell for cell from their CSVs. All 280 cells at 3 seeds are
  equal. Two of the 40 cells at 10 seeds differ, both on WID 7: Poor noiseless 10/10 to 9/10
  (seed 9) and Poor at D-LXIV Poor 9/10 to 10/10 (seed 5). At 40 seeds those two cells read 38/40
  to 37/40 and 35/40 to 36/40, and the other six WID 7 fading cells are equal (296/320 on both).
  The loss is the same one seed. The default files include no WID 1, 2, 11 or 12, so drift, ppm
  and fading were also run on those four SHORT files: 100 cells at 3 seeds and 32 at 10 seeds,
  every cell equal (measured).
- The last two columns are full runs from fresh builds of master `fd4a952` and of
  `fix/110d-probe-gate`, compared cell for cell from their CSVs: every cell is equal (280
  cells at 3 seeds, 40 at 10). Master `fd4a952` reproduces the `fix/110d-wid0` column. None of
  these files is WID 1, 2, 11 or 12. The one cell where master's end check cut a burst short,
  WID 3 at awgn -6 dB (1, 5 and 9 probes of 33), now runs the burst to its end and still
  fails on the payload (0/3). The change shows in the WID 1-13 AWGN curves ("Probe end checks
  (WID 1-13)").
- The `fix/110d-wid0` column is a full run from a fresh build of `fix/110d-wid0`, compared cell for cell
  with the same run of master `40683df` from their CSVs; master `40683df` gives the
  `feat/110d-stream` column, matrix for matrix. No cell is worse (280 cells at 3
  seeds, 40 at 10). Eleven cells are better, all WID 0: awgn -6 dB 0/3 to 3/3, -9 dB 0/3 to
  2/3, Poor @30 (default matrix) 0/3 to 2/3; on fading, good 8/10 to 9/10, moderate 0/10 to
  5/10, Poor @30 0/10 to 8/10, Poor noiseless 0/10 to 7/10, Poor at -1 dB 0/10 to 1/10, Poor at
  9 dB 0/10 to 8/10, D.6.4 +75 Hz 0/10 to 7/10, -75 Hz 0/10 to 8/10.

- The `db8329a` and `feat/110d-stream` columns are full runs from fresh builds of master
  `db8329a` and of `feat/110d-stream`, compared cell for cell from their CSVs: every cell is equal (280 cells at 3 seeds,
  40 at 10). On the 60 clean files the branch's file-mode output is byte-identical to
  master's.

- The `1f02930` and `fix/110d-drift` columns are full runs of every matrix from fresh
  builds, side by side: `--matrix default,awgn,foff,drift,ppm,static --seeds 3` and
  `--matrix fading --seeds 10`. Five cells differ between them, all in drift, each 2/3 on master and 3/3 on the fix
  (files 1/13/53/29/41): fdrift +3.5 Hz/s @30 on WID 10; fdrift -3.5 Hz/s @30 on WID 13, 7
  and 10; sweep D.6.5 @30 on WID 10. Every other cell is equal.
- **Support placement.** Inside the periodic probe a delay d and d +- L fit alike, so the
  support search scores each unwrapping of the delay profile on the probe samples it leaves
  free of data. On a single path with linear drift the tracked frequency on the first probes
  lags by 1 to 3 Hz (measured with `-v`, file 41, `--seed 2 --snr 30 --fdrift -3.5`). The phase
  ramp raises the residual of the true support, scored over the whole probe, about 3x above
  two aliased supports scored on short windows at the probe edges. One alias places the main
  path at delay -16 (fit 8.9 dB, no EOM). The timing loop centres the probe on the strongest
  one-tap path, so the search now admits only hypotheses that place the strongest delay at
  |d| <= L/2. The repro decodes with EOM, support 0 and 15, fit 29.1 dB.
- The weak tail on that channel still lands at +15 instead of -1: the same window bias
  decides between those two. It costs nothing measured; the residual comparison across
  hypotheses of different window length is still biased by residual frequency error.

### Branches and worktrees

- **Merged to master and pushed as branches:** `feat/110d-rx`, `feat/110d-walsh`,
  `feat/110d-qam`, `feat/110d-integrate`, `docs/110d-std-pdf`, `feat/110d-chan`,
  `feat/110d-8k`, `feat/110d-proofs`, `feat/110d-sync`, `feat/110d-eq`, `feat/110d-stream`,
  `fix/110d-wid0`. None holds anything that master lacks.
- **This branch:** `fix/110d-track-gates`, worktree `m110a-wt-110d-trackgates`, not merged.
- **Worktree left in place:** `m110a-wt-110d-proofs` (`feat/110d-proofs`, merged). It holds
  an untracked `test/110d/__pycache__/`. Deleting that folder was refused by a permission
  denial, so the worktree was not removed. Nothing in it is unmerged.
- **Worktrees of other work:** `m110a-wt-rx-path`, `m110a-wt-mode-detect` and
  `m110a-wt-harris-*`. They do not belong to 110D work.

### Rebuild and rerun

The test set is not in the repository. It lives in the main checkout, in the ignored
`interop-110D-AppD-2026-09-08/` folder, called `<set>` below. Its `README.md` holds the
expected text.

```sh
cmake -S . -B build-110d -DCMAKE_BUILD_TYPE=Release
cmake --build build-110d --target m110d_rx m110d_chan -j2
build-110d/bin/m110d_rx --selftest            # selftest_mismatches=0
build-110d/bin/m110d_chan --selftest          # selftest: PASS

# clean 60 at 48 kHz, at 8 kHz, and at 8 kHz through stdin
python3 -I test/110d/score.py --rx build-110d/bin/m110d_rx --set <set> --jobs 2
python3 -I test/110d/score.py --rx build-110d/bin/m110d_rx --set <set> --jobs 2 --resample 8000 --workdir <scratch>/wav8k
python3 -I test/110d/score.py --rx build-110d/bin/m110d_rx --set <set> --jobs 2 --resample 8000 --workdir <scratch>/wav8k --stdin

# the 60 as one continuous --stream feed: as fast as it goes, at real-time pace, at 8 kHz; 1 h of noise
python3 -I test/110d/stream.py --rx build-110d/bin/m110d_rx --set <set>
python3 -I test/110d/stream.py --rx build-110d/bin/m110d_rx --set <set> --resample 8000 --workdir <scratch>/wav8k --pace 1
python3 -I test/110d/stream.py --rx build-110d/bin/m110d_rx --set <set> --resample 8000 --workdir <scratch>/wav8k --noise-snr 30 --duration 3600 --every 60

# channel matrices: default, or awgn, foff, drift, ppm, static, fading, band, all
python3 -I test/110d/channel.py --rx build-110d/bin/m110d_rx --chan build-110d/bin/m110d_chan --set <set> --jobs 2 --work <scratch>/chan [--matrix X] [--seeds N]

# a radio's audio filter: on its own over the 60 files, and on every condition of the default matrix
python3 -I test/110d/channel.py --rx build-110d/bin/m110d_rx --chan build-110d/bin/m110d_chan --set <set> --jobs 2 --work <scratch>/chan --matrix band --seeds 1 --files 1,2,...,60
python3 -I test/110d/channel.py --rx build-110d/bin/m110d_rx --chan build-110d/bin/m110d_chan --set <set> --jobs 2 --work <scratch>/chan --matrix default --bandpass 300:2700

# proofs files for the report page (t5.json, t6.json), from a verified master build
python3 -I test/110d/score.py --rx build-110d/bin/m110d_rx --set <set> --jobs 2 --proofs <inbox> --decoder-label "m110d_rx master @<commit>"
python3 -I test/110d/channel.py --rx build-110d/bin/m110d_rx --chan build-110d/bin/m110d_chan --set <set> --jobs 2 --work <scratch>/chan --proofs <inbox> --decoder-label "m110d_rx master @<commit>"
```

`<inbox>` is the greybeard-ale proofs inbox, `~/.local/share/greybeard-ale/proofs-inbox/`. Set
`TMPDIR` and `<scratch>` to a directory outside `/tmp`. `m110d_rx --eq off` gives the
pre-equaliser one-tap path.

### Unfinished

- The support residual comparison is biased toward short observation windows when the
  probe carries a residual frequency error (above). Placement of the strongest delay is
  constrained; weak taps are not.
- WID 0 has no equaliser (it has no probes); a RAKE over chip delays -7 to +7 takes its
  place. A Short burst at -1 dB Poor still loses a block when one fade covers the block's
  0.53 s ("WID 0 on ITU Poor (#23)"). The Long interleaver, which Table D-LXIV specifies, has
  no such loss in 10 hours measured.
- WID 0 below -6 dB: the misses at -7 to -9 dB are preamble reads (a wrong or missing
  down-count, a failed WID checksum), not payload. The count and WID are decided per
  super-frame, uncoded; a joint decision across super-frames was not tried.
- WID 12 (256QAM) fails Poor at 30 dB. Table D-LXIV sets no Poor requirement for WID 11-12.
- static-wid2 fails on WID 7, 10 and 13. Its 9 ms spread exceeds what the K=32 probes cover.
  Table D-LXV pairs that channel with WID 2, which decodes.
- The equaliser thresholds were set on named cases, not swept. Fractional (T/2) spacing was
  not tried. The probe end checks are now set from noise ("Probe end checks (WID 1-13)").
- WID 1 at D-LXIV -3 dB (-6 dB) passes 9/10. The miss (seed 4) fails the preamble WID
  checksum, so it is not a tracking miss (measured).
- The frequency loop keeps its fixed 0.3 gate. Every noise-floor cutoff tried for it cost
  seeds on ITU Poor and helped no cell (measured; "Tracking gates (WID 1-13)").

### Open questions

1. **ITU good at 30 dB, WID 7.** On multipath the preamble clock fit is off by tens of ppm
   (measured). After tracking this cell fell from 4/10 to 3/10. The equaliser absorbs the
   error, and the cell now passes 10/10 (measured). The fit itself is unchanged.
2. **STD-AMB-001 fixed symbol 8.** On the continuous-PN files, PN index 256-287 matches no
   offset: 29/288 chips wrong (measured). This is a question for the transmitter's author.

### Next steps, in order

1. 256QAM (WID 12) through a 300 Hz low edge: 300-2700 Hz takes its EVM from -53.9 to
   -23.7 dB (measured). The cause was not investigated.
2. A BER-style measurement (long runs, LONG interleaver) for the WIDs other than 0, 1 and 10,
   to compare with Table D-LXIV properly.
3. K=9 coding.
4. Streaming: the re-run interval grows with the segment, so a long transmission's block
   comes out up to 0.2 x its length late (3.5 s on a 19 s file, measured). An incremental
   decoder would remove the re-runs.

## Overview

The transmitter for these waveforms, and the interop set run both ways, are in
`docs/110d-appd-tx.md`.

`m110d_rx` decodes one 3 kHz Appendix D single-tone transmission from a WAV file [1], or with
`--stream` every transmission in a continuous feed on stdin (see "Streaming input"). It
reports the Waveform ID (WID), the interleaver, the constraint length, acquisition and EOM
status. It decodes the payload text for every waveform, WID 0 to 13: Walsh (WID 0), BPSK
(WID 1-5), QPSK (WID 6 and 13), 8PSK (WID 7), 16QAM (WID 8), 32QAM (WID 9), 64QAM (WID 10,
11) and 256QAM (WID 12).

It does not decode K=9 coding. For a K=9 transmission it reports the WID and the interleaver
only.

## Source document

The standard is filed in this repo at `docs/standards/MIL-STD-188-110D.pdf` [1].

- Title: *Interoperability and Performance Standards for Data Modems*, MIL-STD-188-110D,
  29 December 2017.
- Download: https://everyspec.com/MIL-STD/MIL-STD-0100-0299/download.php?spec=MIL-STD-188-110D.055856.pdf
- Distribution statement, as printed: "DISTRIBUTION STATEMENT A: Approved for public release;
  distribution unlimited."
- SHA-256: `aae90e308c8e69f11b013bda6a6cbf70858d5ef40db5a478641c95e9abac63d4`

## Build and run

```sh
cmake -S . -B build-110d -DCMAKE_BUILD_TYPE=Release
cmake --build build-110d --target m110d_rx -j2

# one file
build-110d/bin/m110d_rx <file.wav>

# the 60-file interop set; expected values come from <set>/README.md
python3 -I test/110d/score.py --rx build-110d/bin/m110d_rx --set <test-set dir> --jobs 2

# check the mini-probe base sequences against Tables D-XXIII and D-XXV, the WID 0
# scrambler against the D.5.1.4 example, and QAM points against Tables D-VIII and D-X
build-110d/bin/m110d_rx --selftest
```

The WAV must be 16-bit PCM at a sample rate that is a multiple of 2400 Hz (the test set is
48 kHz mono). The output is one `key=value` per line:

| key | meaning |
|---|---|
| `acquired`, `acq_metric`, `acq_time_s` | preamble found; normalised fixed-subsection correlation (1.000 = exact); time of the acquired super-frame |
| `freq_offset_hz`, `clock_ppm` | carrier offset at the acquired super-frame; receive clock error fitted over the preamble (positive: more samples per symbol) |
| `preamble`, `pn` | `nine-fixed` or `single-fixed` (D.5.2.1.3); preamble PN alignment that acquired, `restart` or `continuous` |
| `superframes`, `counts` | super-frames found and their down-counts (D.5.2.1.3.1) |
| `dcd` | 1 when every down-count passed parity and the WID checksum passed |
| `wid`, `interleaver`, `constraint_length`, `wid_checksum` | Waveform ID field (D.5.2.1.3.2, Tables D-XV to D-XVII) |
| `pn_chip_errors`, `fixed_symbol_chip_errors` | hard chip decisions in the acquired super-frame that disagree with the scrambling tables |
| `payload`, `payload_note` | `decoded` or `skipped`, and why |
| `blocks`, `eom`, `bytes`, `text` | interleaver blocks decoded, EOM seen, payload bytes up to the EOM (or every decoded byte without one); non-printing bytes are written `\xNN` |
| `reencode_agree`, `probe_quality` | share of soft coded bits the decoded path re-encodes with the same sign; mean normalised mini-probe correlation (WID 0, which has no probes: mean normalised correlation of the decided Walsh symbol) |
| `walsh_alt_last` | WID 0 only: blocks whose last channel symbol correlates better with the alternate Walsh set than the normal set, over blocks decoded |
| `boundary_probe_after_frames` | data frames followed by the cyclically shifted (long-interleaver boundary) mini-probe |
| `bits_per_symbol`, `evm_db`, `qam_scale` | WID 6-13 only: data bits per symbol; error vector magnitude of the data symbols against their decided constellation points; constellation scale used |
| `points_unused`, `point_max_err` | WID 6-13 only: transmitted constellation points (8PSK symbols, or QAM symbols after scrambling) never decided; largest distance from a received symbol to its decided table point, in probe-amplitude units |

## Measured pass table

This is the scorer's own output. It was run at merge commit `e0d079b` against
`interop-110D-AppD-2026-09-08`, with exit status 0.

```
 #  exp WID exp IL       got WID got IL       ID    text  EOM exp/got  PN          note
---------------------------------------------------------------------------------------
 1        0 short              0 short        PASS  PASS  on/1         restart     
 2        0 medium             0 medium       PASS  PASS  on/1         restart     
 3        0 long               0 long         PASS  PASS  on/1         restart     
 4        1 ultra-short        1 ultra-short  PASS  PASS  on/1         restart     
 5        1 short              1 short        PASS  PASS  on/1         restart     
 6        1 medium             1 medium       PASS  PASS  on/1         restart     
 7        1 long               1 long         PASS  PASS  on/1         restart     
 8        2 ultra-short        2 ultra-short  PASS  PASS  on/1         restart     
 9        2 short              2 short        PASS  PASS  on/1         restart     
10        2 medium             2 medium       PASS  PASS  on/1         restart     
11        2 long               2 long         PASS  PASS  on/1         restart     
12        3 ultra-short        3 ultra-short  PASS  PASS  on/1         restart     
13        3 short              3 short        PASS  PASS  on/1         restart     
14        3 medium             3 medium       PASS  PASS  on/1         restart     
15        3 long               3 long         PASS  PASS  on/1         restart     
16        4 ultra-short        4 ultra-short  PASS  PASS  on/1         restart     
17        4 short              4 short        PASS  PASS  on/1         restart     
18        4 medium             4 medium       PASS  PASS  on/1         restart     
19        4 long               4 long         PASS  PASS  on/1         restart     
20        5 ultra-short        5 ultra-short  PASS  PASS  on/1         restart     
21        5 short              5 short        PASS  PASS  on/1         restart     
22        5 medium             5 medium       PASS  PASS  on/1         restart     
23        5 long               5 long         PASS  PASS  on/1         restart     
24        6 ultra-short        6 ultra-short  PASS  PASS  on/1         restart     
25        6 short              6 short        PASS  PASS  on/1         restart     
26        6 medium             6 medium       PASS  PASS  on/1         restart     
27        6 long               6 long         PASS  PASS  on/1         restart     
28        7 ultra-short        7 ultra-short  PASS  PASS  on/1         restart     
29        7 short              7 short        PASS  PASS  on/1         restart     
30        7 medium             7 medium       PASS  PASS  on/1         restart     
31        7 long               7 long         PASS  PASS  on/1         restart     
32        8 ultra-short        8 ultra-short  PASS  PASS  on/1         restart     
33        8 short              8 short        PASS  PASS  on/1         restart     
34        8 medium             8 medium       PASS  PASS  on/1         restart     
35        8 long               8 long         PASS  PASS  on/1         restart     
36        9 ultra-short        9 ultra-short  PASS  PASS  on/1         restart     
37        9 short              9 short        PASS  PASS  on/1         restart     
38        9 medium             9 medium       PASS  PASS  on/1         restart     
39        9 long               9 long         PASS  PASS  on/1         restart     
40       10 ultra-short       10 ultra-short  PASS  PASS  on/1         restart     
41       10 short             10 short        PASS  PASS  on/1         restart     
42       10 medium            10 medium       PASS  PASS  on/1         restart     
43       10 long              10 long         PASS  PASS  on/1         restart     
44       11 ultra-short       11 ultra-short  PASS  PASS  on/1         restart     
45       11 short             11 short        PASS  PASS  on/1         restart     
46       11 medium            11 medium       PASS  PASS  on/1         restart     
47       11 long              11 long         PASS  PASS  on/1         restart     
48       12 ultra-short       12 ultra-short  PASS  PASS  on/1         restart     
49       12 short             12 short        PASS  PASS  on/1         restart     
50       12 medium            12 medium       PASS  PASS  on/1         restart     
51       12 long              12 long         PASS  PASS  on/1         restart     
52       13 ultra-short       13 ultra-short  PASS  PASS  on/1         restart     
53       13 short             13 short        PASS  PASS  on/1         restart     
54       13 medium            13 medium       PASS  PASS  on/1         restart     
55       13 long              13 long         PASS  PASS  on/1         restart     
56        3 long               3 long         PASS  PASS  on/1         continuous  STD-AMB-001
57       13 long              13 long         PASS  PASS  on/1         continuous  STD-AMB-001
58        3 long               3 long         PASS  PASS  on/1         restart     single-fixed
59        3 long               3 long         PASS  PASS  on/1         restart     long-preamble
60        3 long               3 long         PASS  PASS  off/0        restart     no-EOM
---------------------------------------------------------------------------------------
WID+interleaver correct: 60/60
text PASS (WID 0):       3/3
text PASS (WID 1-5):     24/24
text PASS (WID 6-13):    33/33
text PASS, EOM as expected (WID 0-13): 60/60
```

"ID" passes when the WID and the interleaver both match the README and the WID checksum
passes. "text" is scored for every WID, 0 to 13, and is a prefix match against the README's
expected text, which is the first ~100 characters of each message. The last line counts files
whose text passes and whose EOM matches the README's EOM column (seen for EOM-on, not seen for
file 60). File 60 has no EOM. It decodes as the message text followed
by zero bytes to the end of the 4096-bit long block (512 bytes), as its README row describes.

## What the test set settled (measured)

Each item below is a single decode run on the named file.

- **Preamble PN alignment, main matrix.** The receiver tries both readings and keeps the
  better. For files 1-55 and 58-60 that is the reading where the scrambling index restarts at
  0 for each Walsh channel symbol (D.5.2.1.1, D.5.2.1.4; the PN column above). On file 15
  every chip of the acquired super-frame matches
  (`pn_chip_errors=fixed:0/288,count:0/128,wid:0/160`). The continuous reading scores 0.323
  on files 13, 15 and 59. On file 58 the single fixed symbol uses PN indices 0 to 31 under
  either reading, so both score 1.000 and that file does not tell the two apart.
- **Files 56 and 57 (STD-AMB-001, continuous).** Both acquire only under the continuous
  reading, with metric 0.890; the restart reading gives 0.302. Fixed symbols 0 to 7 match
  fixedPN at offsets 0, 32, ..., 224 with no chip errors. Fixed symbol 8, which needs PN
  indices 256 to 287, matches no fixedPN offset with di-bit 3: the best is 8 of 32 chips
  (`m110d_rx -v` on file 56). Count and WID decode with no chip errors, and the payload
  decodes. What the transmitter sent in fixed symbol 8 is NOT DETERMINABLE from this test set
  and this receiver.
- **K=7 tap order.** The code that decodes the set is Figure D-9 with the input entering the
  x^6 cell: T1 taps at delays {0,2,3,5,6} and T2 at {0,1,2,3,6}. This is the code this repo's
  110A path uses (`src/common/constants.h:79-80`). The time-reversed reading decodes file 13
  to garbage, with no EOM and re-encode agreement 0.8848 (`--code alt`).
- **BPSK scrambler steps.** Three generator shifts per BPSK data symbol decode the set. One
  shift per symbol does not (file 13 with `--bpsk-scr-shifts 1`: no EOM, agreement 0.8179).
  D.5.1.3 lists the iteration count for 8PSK and the QAM orders, but not for BPSK.
- **WID 6-13 payloads.** Files 24-55 and 57 decode to the README text with the EOM seen,
  re-encode agreement 1.0000, and EVM between -53.9 and -54.7 dB (`m110d_rx` on each file).
  File 57 (WID 13, STD-AMB-001 continuous PN) decodes the same as file 55.
- **QPSK scrambler steps.** Three generator shifts per QPSK data symbol decode the set, as
  for BPSK. One or two shifts do not: file 52 with `--psk-scr-shifts 1` gives no EOM and
  agreement 0.8340, with 2 no EOM and 0.8262. D.5.1.3 states 3 iterations for 8PSK only.
  For 8PSK the count is checked the same way (file 28: 1 and 2 shifts give no EOM).
- **QAM scrambler bits.** XOR of the symbol number with the rightmost N register cells, the
  rightmost cell as the least significant bit, N shifts per symbol (D.5.1.3), decodes WID
  8-12. No other reading was tried.
- **QAM amplitude.** The transmitter sends the Table D-VII to D-X points at the listed
  amplitudes, on the scale of the unit-amplitude mini-probes. With the channel gain taken
  from the probes and scale 1 the EVM is -54 dB on files 32, 36, 40, 44 and 48; scaling
  each frame to the constellation's RMS instead gives -35.4, -36.9, -34.9, -38.6 and
  -41.8 dB (`--qam-scale 0`). Scale 1 is the default. D.5.1 says nothing on the relative
  power of data and probe that this reading relies on; this is measured, not specified.
- **Constellation tables.** Tables D-IV, D-V and D-VII to D-X are images in the published
  PDF and were transcribed by hand (`src/m110d/appd_constellations.h`). Across files 24-55
  every point of every constellation is decided at least once (`points_unused=0` on at
  least one file per order), and no received symbol lies further than 0.0051 from its table
  point (`point_max_err`). So every entry of Tables D-VII to D-X is checked to about
  0.005, which is coarser than the six printed decimals. The Table D-IV and D-V
  transcodings are checked only through the decode: a wrong entry would corrupt the text.
- **24-symbol mini-probe.** WID 11 and 12 use the 13-symbol base of Table D-XXII(a)
  extended to 24, with the boundary shift of 6 (Table D-XXI). Probe quality is 1.000 and
  the shifted probe follows data frame 62 of 64 on files 47 and 51.
- **Scrambling tables.** Tables D-XVIII and D-XIX are images in the published PDF and were
  transcribed by hand. File 56 checks every chip of fixedPN[0..255], cntPN[0..127] and
  widPN[0..159], and they match. The 3 kHz waveform never uses cntPN[128..255] or
  widPN[160..255], so the test set cannot check those entries.
- **Long-interleaver boundary probe.** On file 7 (WID 1 long, 256 frames per block), the
  cyclically shifted mini-probe follows data frame 254, the second-to-last data block
  (D.5.2.2).
- **Single-fixed preamble.** File 58 acquires on the one-symbol fixed subsection with one
  super-frame, down-count 0. The nine-symbol shape gives metrics of 0.271 and 0.287 there.
- **Long preamble.** File 59 shows eight super-frames with down-counts 7 to 0.
- **WID 0 data start.** Data channel symbols begin at the first symbol after the last
  preamble super-frame, with no mini-probe between (Tables D-XI and D-XII give N/A for
  WID 0; D.5.2.2). On files 1-3 the first block starts at symbol 1728 = 3 super-frames of 576
  symbols, and every block's mean normalised Walsh correlation is 1.000 (`m110d_rx -v`).
- **WID 0 scrambler reset.** The D.5.1.4 sequence restarts at each interleaver block. The
  reading that runs it on across blocks decodes block 0 of file 1, then block 1 correlates at
  0.172 and no EOM is found (temporary build, not kept). Files 2 and 3 (288 and 1152 coded
  bits per block, 4608 and 18432 chips) decode, so the wrap at 2048 values within a block is
  exercised as well.
- **WID 0 alternate Walsh set.** The last channel symbol of every block correlates better with
  the alternate set than the normal set: `walsh_alt_last=21/21`, `6/6` and `2/2` on files 1,
  2 and 3. The receiver places the block boundary by count from the data start; it does not
  search for the alternate symbol.
- **WID 0 di-bit order and code.** The first bit of the di-bit (MSB in the D.5.1.2.3.1 table)
  is taken as the earlier interleaver fetch, as D.5.1.2.1.2 states for QPSK. With that order,
  the Figure D-9 K=7 rate 1/2 code with no repetition or puncturing, and the D.5.3.3 fetch
  with the Table D-LI increments 11, 37 and 145, files 1-3 decode with re-encode agreement
  1.0000 and EOM seen.

## Standard sections implemented

| Section / table | Where |
|---|---|
| D.5.1, Table D-I: 2400 Bd, 1800 Hz sub-carrier, I = cos, Q = -sin | `to_baseband` in `src/m110d/appd_rx.h` |
| D.5.1.5: SRRC 35% matched filter | `srrc_taps` |
| D.5.1.2.1.1, Tables D-III, D-VI: BPSK transcoding, 8PSK points | `decode_payload`, `psk8` |
| D.5.1.3, Figure D-6: data scrambler, reset per data frame | `DataScrambler` in `src/m110d/appd_tables.h` |
| D.5.1.2.1.2, D.5.1.2.1.3, Tables D-IV, D-V: QPSK and 8PSK transcoding | `kQpskTranscode`, `k8pskTranscode` in `src/m110d/appd_constellations.h` |
| D.5.1.2.2, Tables D-VII to D-X: 16, 32, 64 and 256QAM points | `qam_point`, `tables_selftest_qam` |
| D.5.1.3: PSK mod-8 and QAM XOR descrambling, soft demapping | `demap_frame` in `src/m110d/appd_qam.h` |
| D.5.2.2, Tables D-XXI, D-XXII(a): 24-symbol mini-probe | `mini_probe` |
| D.5.2, Tables D-XI, D-XII: frame U data + K probe | `waveform_params`, `decode_payload` |
| D.5.2.1, D.5.2.1.1, Tables D-XIII, D-XIV: Walsh preamble | `walsh_section`, `walsh_scores` |
| D.5.2.1.3: nine- and single-symbol fixed subsection | `kFixedNine`, `kFixedSingle`, `acquire` |
| D.5.2.1.3.1: down-count with parity | `count_from_bits` |
| D.5.2.1.3.2, Tables D-XV to D-XVII: WID field and checksum | `wid_from_bits` |
| D.5.2.1.4, Tables D-XVIII to D-XX: preamble scrambling | `kFixedPN`, `kCountPN`, `kWidPN` |
| D.5.2.2, Tables D-XXI, D-XXIII, D-XXV: mini-probes, boundary shift | `mini_probe`, `frank_base`, `tables_selftest` |
| D.5.3.2.1, D.5.3.2.3: K=7, full tail-biting | `ConvCode`, `viterbi_tb` |
| D.5.3.2.4, Tables D-XLIX, D-L: repetition then puncturing | `depuncture` |
| D.5.3.3, Tables D-XXXVII, D-LI: interleaver load, linear fetch | `interleaver_params`, `decode_payload` |
| D.5.4.3, D.5.4.5.1: EOM 4B65A5B2 | `find_eom` |
| D.5.1.2.3.1: WID 0 Walsh sets, normal and alternate (last di-bit of a block) | `kWalshData4`, `kWalshAlt8`, `decode_walsh` in `src/m110d/appd_walsh.h` |
| D.5.1.4: WID 0 trinomial (159, 31) scrambler, 2048 values, reset per block | `walsh_scrambler`, checked by `walsh_selftest` against the D.5.1.4 example |

Synchronisation. The standard specifies the signal and the performance (D.6.4, D.6.5), not
the receiver's method; these are this receiver's choices:

| Function | Method | Where |
|---|---|---|
| Frequency acquisition | Fixed-subsection search over 25 Hz bins, -100 to +100 Hz (coverage +-112.5 Hz), phase ramp on the chip reference, 32-chip coherent parts; sps/4 time grid refined to the sample | `search` |
| Frequency estimate | Bin offset, plus the phase step between 8-chip parts (+-150 Hz unambiguous), then between 32-chip parts (+-37.5 Hz) | `estimate_freq` |
| Clock ratio | Fixed-subsection peak of every super-frame (least-squares parabola over +-4 samples), straight-line fit, re-measured under the fitted ratio and refitted twice | `fit_clock`, `peak_offset` |
| Sampling | Linear interpolation of the 48 kHz matched-filter output at the fitted clock ratio plus a tracked offset | `at`, `spos`, `sample` |
| WID 1-13 frequency | Alpha-beta (0.5, 0.15) on the residual frequency and its drift per frame; probe-to-probe rotation unwrapped about the prediction; gain interpolated in magnitude under a linear phase ramp between probe centres | `decode_payload` |
| WID 1-13 timing | Alpha-beta (0.15, 0.01) on the probe timing; parabola on probe gain magnitude at +-sps/4; no update below probe quality 0.6 | `decode_payload` |
| WID 0 carrier | Second-order decision-directed loop (wn 0.15, zeta 0.707 per channel symbol), per-chip derotation, error from the largest-magnitude hypothesis, started from the last super-frame's gain | `decode_walsh` |
| WID 0 timing | Second-order decision-directed loop (0.1, 0.005 per channel symbol), parabola on the decided hypothesis at +-sps/4 | `decode_walsh` |

The TLC section (D.5.2.1.2) is not used. The receiver neither checks it nor counts its blocks.

## Channel testing

`m110d_chan` impairs one test WAV with a channel after Appendix E and writes a new 16-bit WAV
at the same rate. `test/110d/channel.py` runs a matrix of files x conditions x seeds through
it and `m110d_rx`. It scores each decode with the `score.py` rule: the text must start with
the README's expected text.

### How to run

```sh
cmake --build build-110d --target m110d_rx m110d_chan -j2

# simulator self-test after E.7 (SNR calibration, fading power and spectrum, shift, clock)
build-110d/bin/m110d_chan --selftest

# one file
build-110d/bin/m110d_chan --seed 1 --snr 10 --preset poor --foff 5 in.wav out.wav

# the default matrix: WID 0, 3, 13, 7 and 10 SHORT (rows 1, 13, 53, 29, 41), 3 seeds, ~45 s
python3 -I test/110d/channel.py --rx build-110d/bin/m110d_rx --chan build-110d/bin/m110d_chan \
    --set <test-set dir> --jobs 2

# other matrices: awgn, foff, drift, ppm, fading, static, or all; any README rows
python3 -I test/110d/channel.py ... --matrix awgn,ppm --files 1,13,53,29,41 --seeds 3 --csv runs.csv
```

Impaired WAVs are written under `$TMPDIR` (or `--work`) and deleted after each decode unless
`--keep` is given. A cell of the table is passes/seeds. Seed k gives the same noise and
fading draws for every file and condition, and the same impaired file on every run.

### Channel definitions

The chain, in order (`src/channel/appe_channel.h`):

| Step | Definition | Standard |
|---|---|---|
| Clock | Re-sampled on the receiver's clock, error `ppm + ppm_per_s * t`. Positive ppm: more samples per second, so the burst is longer and the carrier and symbol rate are lower by the same fraction. Kaiser-windowed sinc, 32 taps. | E.5.1 names 500 ppm as the simulator's own crystal limit |
| Analytic signal | FFT Hilbert transform | E.4.2 note, E.6.2 |
| Paths | Delay rounded to whole samples; power shares scaled to a total gain of 1 | E.5.2, E.5.4 (k) |
| Fading | Complex white Gaussian noise through `f(t) = exp(-pi^2 t^2 d^2)`, truncated at 1% of peak; Gaussian spectrum, sigma = d/2, so d is the two-sigma fading bandwidth. Taps computed at 128 d, cubic-interpolated to the sample rate. d = 0 is a static path. | E.5.4, Figure E-2 |
| Frequency offset | Constant, linear drift, or a triangle sweep, applied to the analytic signal (a shift, no image) | D.6.4, D.6.5 |
| Output | Real part | E.4.2 note |
| Noise | White Gaussian over 0 to fs/2. The variance puts `P / SNR` in the stated bandwidth (default 3000 Hz), where P is the input's average power over the burst. The burst runs from the first to the last 10 ms window within 30 dB of the strongest. | E.5.3, E.5.5; D.6.1 "measured in the specified bandwidth" |
| Level | Scaled down to a -1 dBFS peak only when it would clip (`out_gain_db`); `--gain` sets it instead | none |

Presets (`m110d_chan --list-presets`):

| Preset | Paths | Source |
|---|---|---|
| `awgn` | one static path | Table D-LXIV, AWGN channel |
| `poor` | 2 equal, 0 and 2 ms, d = 1 Hz | D.6.1 and Table D-LXIV notes ("ITU-R F.1487 Mid-Latitude-Disturbed") |
| `moderate` | 2 equal, 0 and 1 ms, d = 0.5 Hz | ITU-R F.1487 mid-latitude moderate. Not filed in this repo; the values are not checked against a copy |
| `good` | 2 equal, 0 and 0.5 ms, d = 0.1 Hz | ITU-R F.1487 mid-latitude quiet. Not filed in this repo; the values are not checked against a copy |
| `static-wid2`, `static-wid10`, `static-wid12` | static, equal power, (0, 3, 9), (0, 2, 4.5) and (0, 1.5) ms | Table D-LXV, 3 kHz rows |

`--path D:G[:F[:S]]` adds a custom path (delay ms, power dB, fading Hz, shift Hz).

Matrix conditions (`test/110d/channel.py`). "@30" is 30 dB SNR in 3 kHz, the D.6.4 SNR. It is
used to isolate the other impairments:

| Matrix | Conditions |
|---|---|
| `default` | clean; AWGN at D-LXIV+0, +6 and +12 dB; +10 and -30 Hz; +100 ppm; Poor |
| `awgn` | SNR at the file's Table D-LXIV AWGN value -9, -6, -3, 0, +3, +6, +9, +12, +15 and +20 dB |
| `foff` | +-2, 5, 10, 20, 30, 35, 40 and 75 Hz |
| `drift` | 0.5, 1, 2 and +-3.5 Hz/s; the D.6.5 triangle (+-75 Hz at 3.5 Hz/s, starting at 0 Hz rising, at t = 0 of the file) at 30 and 24 dB |
| `ppm` | +-10, 20, 30, 50, 100, 200, 300 and 500 ppm; 10 and 100 ppm/s drift |
| `fading` | good, moderate, Poor at 30 dB; Poor at the file's Table D-LXIV Poor value and +10 dB; Poor with no noise; D.6.4 (Poor, +-75 Hz, 30 dB) |
| `static` | the three Table D-LXV channels at 50 dB (D.6.2's SNR), each run on every file |

### WID 1 long-interleaver BER smoke test

Run from the modem directory. This generates 15,360 known payload bits with the
Long interleaver and a 20-super-frame preamble. The fixture and receiver share
waveform tables, so keep the independent interoperability recordings in the test set.

```sh
work=$(mktemp -d "$TMPDIR/wid1-ber.XXXXXX")  # TMPDIR outside /tmp
cmake -S . -B "$work/build" -DCMAKE_BUILD_TYPE=Release
cmake --build "$work/build" --target wid0_ber_fixture m110d_chan m110d_rx
"$work/build/wid0_ber_fixture" 1920 13 "$work/clean.wav" "$work/reference.raw" --wid 1
"$work/build/bin/m110d_chan" --preset poor --seed 1 --snr 3 "$work/clean.wav" "$work/poor.wav"
python3 test/110d/ber.py --rx "$work/build/bin/m110d_rx" --wav "$work/poor.wav" \
    --expected "$work/reference.raw" --wid 1 --max-ber 1e-5
```

At its Table D-LXIV setting of 3 dB, the original receiver stopped early on
Poor seeds 1–3. The slower WID 1 carrier loop and sustained-probe recovery
decode all 15,360 payload bits on each of seeds 1–5 with zero bit errors.
The earlier AWGN smoke test at −3 dB returned zero bit errors on seeds 1–3.
These captures are shorter than the measurement intervals in D.6.1.

For the frequency-sweep smoke test, generate the impaired capture with
`--preset poor --seed 1 --snr 24 --sweep 75:3.5:0` and run the same BER
command. Under this sweep, the old receiver accepted conflicting parity-valid
down-counts and started off the interleaver grid. The WID 1 receiver now uses
the final super-frame agreed on by multiple down-counts when there is a unique
winner. It initializes residual carrier tracking from the first four
unshifted probes when their combined correlation improves. The short sweep
test recovered every bit on three seeds each with and without Poor fading.

A 322.66-second fixture with 5,760 payload bytes and payload seed 16
also passes on Poor channel seed 10. Run the channel simulator at 30 dB
with `--foff -75` and `--foff 75` for the two fixed offsets, and at 24 dB
with `--sweep 75:3.5:0` for the sweep. Each case compared 46,080 bits with
zero errors or missing or extra bits. The first four probes were in a fade
in this sweep. When those probes supply no reliable correction, WID 1 can
estimate the carrier over 32 probes if the interleaver has room before its
first shifted boundary probe.

### WID 1 full-duration synthetic BER runs

Using decoder commit `3e158ef4`, the fixture above with 337,536 payload
bytes and payload seed 13 produced one 18,017.38-second WAV. The simulator
applied the Poor preset at 3 dB with channel seed 7. The BER command
with `--max-ber 1e-5 --timeout 14400` exited 0 with 2,700,288 bits compared,
zero bit errors, zero missing or extra bits, and the expected WID and
interleaver.

A second continuous fixture used 67,584 payload bytes and payload seed 14.
The 3619.94-second WAV used the AWGN preset at −3 dB with channel seed 8.
The same BER gate exited 0 with 540,672 bits compared, zero bit errors, zero
missing or extra bits, and the expected WID and interleaver. Both fixtures
share waveform tables with the decoder. Re-decoding the same two recordings
on `55ce6048`, after adding recovery from a faded opening probe group,
produced the same bit counts and zero errors in both runs.

### WID 10 long-interleaver BER smoke test

The fixture also supports `--wid 10`. From the modem directory, use the
same build commands as the WID 1 smoke test and generate 18,432 payload
bytes with seed 19.

```sh
"$work/build/wid0_ber_fixture" 18432 19 "$work/clean10.wav" "$work/reference10.raw" --wid 10
"$work/build/bin/m110d_chan" --preset poor --seed 2 --snr 31 "$work/clean10.wav" "$work/poor10.wav"
python3 test/110d/ber.py --rx "$work/build/bin/m110d_rx" --wav "$work/poor10.wav" \
    --expected "$work/reference10.raw" --wid 10 --max-ber 1e-5
```

Decoder `de669e3a` compared all 147,456 bits. AWGN at 21 dB on seeds 1–3
and Poor at 31 dB on seeds 1 and 3 gave zero errors. Poor seed 2 returned
89 errors (BER about 6.04e-4, exit 1). The fixture and decoder share
waveform tables, and the captures are shorter than the D.6.1 intervals.

### WID 10 long-interleaver one-hour AWGN check

Using fixture and decoder source `8aa4c7f3`, the commands above with
4,322,304 payload bytes, payload seed 20, and `--preset awgn --seed 4 --snr 21`
produced a 3,614.813-second capture. At `--max-ber 1e-5 --timeout 3600`,
the comparison reported 34,578,432 bits, zero errors, zero missing or extra
bits, and the expected WID and interleaver (exit 0). This covers the D.6.1
AWGN duration for one deterministic synthetic capture. The Poor-channel
smoke failure remains open.

### WID 10 long-interleaver five-hour Poor check

Source `a0fde939` used 21,611,520 payload bytes, payload seed 20, and
`--preset poor --seed 2 --snr 31`. The simulator produced 18,022.493 seconds
with zero clipped samples. With `--max-ber 1e-5 --timeout 7200`, the decoder
reported the expected mode and returned 50,282,496 of the 172,892,160 expected
bits. A positional comparison counted 19,396,446 disagreements in that
prefix and 122,609,664 missing bits (exit 1). The prefix disagreement rate
includes any alignment loss. The full-duration Poor check fails.

A verbose replay of the first 5,600 seconds reproduced the same 682 complete
blocks and reported no EOM. The equalizer stopped at probe 43,693 when two
consecutive fits fell below 0.217. Of the following 2,933 fits, 2,110 were below
the threshold. A separate pre-equalizer trace showed a residual carrier estimate
of +49.63 Hz at the cutoff, although the simulator applied zero carrier offset.
The estimate later exceeded 550 Hz in magnitude.

A temporary build reused the WID 1 carrier-loop gains (0.15 proportional and
0.01 drift) for WID 10 and zeroed the drift term on probes below the existing
frequency-update gate. The residual estimate stayed within 1.6 Hz after the
baseline cutoff in the prefix trace. The same build decoded all three short
WID 10 Long Poor fixtures with zero errors. On the same five-hour capture, the candidate compared all
172,892,160 bits with 642 errors, zero missing or extra bits, and the expected
mode (BER 3.7133e-6, exit 0). The production change applies these settings to
WID 10 Long.

The pushed receiver at `312b9b1a` reproduced the five-hour Poor result
(642 errors in 172,892,160 bits) and the one-hour AWGN result (zero errors
in 34,578,432 bits). Both runs used the captures and references above,
`--max-ber 1e-5 --timeout 7200`, the expected mode, and returned zero
missing or extra bits (exit 0 for each).

### Short interleaver reproduction of issue #23

Receiver `312b9b1a` ran `channel.py --matrix table --files 1,41 --seeds 30
--jobs 1 --require-condition "poor @D-LXIV poor"` on the independent test
set. Both AWGN rows passed 30/30. At the Poor table settings, WID 0
passed 9/10 on seeds 1–10 and 18/20 on seeds 11–30 (misses 6, 16, 24).
WID 10 passed 10/10 and 18/20 respectively (misses 12, 22). The Poor
gate returned 55/60 (exit 1). These counts use the default receiver and
measure exact Short payload and waveform identification.

Raising the WID 0 Short matched-sample recovery gate from 0.30 to 0.32
recovered Poor seeds 16 and 24. Their damaged blocks had mean Walsh
correlations of 0.311 and 0.308. The same table command with `--files 1`
passed 30/30 AWGN and 29/30 Poor, with no new misses. Seed 6 still
has 18 wrong bits in one block and keeps the gate at exit 1.

The matched-sample pass now seeds its trellis list from the original soft
observations, before the decision-directed rescore. It fits the complex
channel over 20 ms windows and searches one sample either side at the
48 kHz internal rate. The same WID 0 Short table check passed 30/30 AWGN
and 30/30 Poor, including seed 6 (exit 0).
The receiver at `64e03336` also passed all 240 WID 0 Short cases in
`--matrix fading --files 1 --seeds 30 --jobs 1` (exit 0), including both
75 Hz offsets, noiseless Poor, and the Good and Moderate profiles.

For WID 10 Short, the recording decoder's existing `--phase-retry` passed
all 60 cases in the same table matrix with `--files 41` (exit 0). At 31 dB
Poor, seeds 12 and 22 went from 20 and 83 bit errors respectively to exact
payloads. The focused recording-worker test passed both cases in its suite
(exit 0), including exact stored payload checks on five WID 10 Short examples.
The baseline realtime decode missed seeds 12 and 22.

Realtime now retries up to four nearby timing phases for an uncertain
WID 10 Short decode with EOM in its first block. Selection requires both
weighted and unweighted re-encoding agreement to improve. The candidate
passed all 60 table cases and 233/240 fading cases, including 30/30 at
31 dB Poor. Replaying the seven remaining misses against the baseline
confirmed that they predate the change. The repository build passed
the focused streaming and recorded-worker suite (2/2, exit 0); the new
streaming assertion failed on the baseline (exit 1).

### Standard performance targets

Table D-LXIV gives the average SNR in 3 kHz for a coded BER of 1.0E-5. It applies with the
Long interleaver and a 20-super-frame preamble (D.6.1), measured over at least 60 minutes
(AWGN) or 5 hours (Poor). The matrix prints these values per file in its second header line.
Table D-LXV and D.6.2 ask for a BER of 1.0E-5 at 50 dB on the static channels. D.6.4 asks for
synchronisation held for 5 minutes at +-75 Hz on Poor at 30 dB. D.6.5 asks for a BER of 1.0E-5
at 24 dB under the +-75 Hz, 3.5 Hz/s sweep.

A pass here is one decode of a SHORT-interleaver burst of about 100 characters (about 800
bits), with a 3-super-frame preamble. Each file carries 3 s of silence around the burst
(test-set README). It is not a BER measurement and is not
comparable with these targets one for one. The matrix shows where a receiver breaks, and
whether a change moves that point.

### WID 0 BER bench

The optional `wid0_ber_fixture` target generates deterministic payload bytes and a 3 kHz
WID 0 WAV using the Long interleaver and a 20-super-frame preamble. The generator shares
waveform tables with the receiver. Use the independent vectors above for interoperability.

From the modem source directory, the AWGN condition runs as follows. At 75 bit/s,
33,750 payload bytes provide one hour of data.

```sh
wid0_build=$(mktemp -d "$TMPDIR/wid0-ber.XXXXXX")  # TMPDIR outside /tmp
cmake -S . -B "$wid0_build" -DCMAKE_BUILD_TYPE=Release
cmake --build "$wid0_build" --target wid0_ber_fixture m110d_chan m110d_rx
"$wid0_build/wid0_ber_fixture" 33750 4551001 "$wid0_build/source.wav" "$wid0_build/reference.raw"
"$wid0_build/bin/m110d_chan" --snr -6 --seed 4551002 "$wid0_build/source.wav" "$wid0_build/awgn.wav"
python3 -I test/110d/ber.py --rx "$wid0_build/bin/m110d_rx" --wav "$wid0_build/awgn.wav" \
  --expected "$wid0_build/reference.raw" --wid 0 --max-ber 1e-5 --timeout 3600
```

For ITU Poor, generate 168,750 payload bytes for five hours and pass `--preset poor --snr -1`
to `m110d_chan`. Set the decoder timeout for the bench machine. The BER gate requires the
expected WID, interleaver, and payload length. It reports wrong, missing, and extra bits
separately. Shorter runs are diagnostics. Keep the generated WAVs and raw references under
the bench build directory.

The integrated receiver compared 270,000 bits at −6 dB AWGN and 1,350,000 bits at
−1 dB ITU Poor. Both gates exited 0 with zero wrong, missing, or extra bits.
Re-decoding those same 3,607.12-second and 18,007.12-second recordings on
`e9c29459`, with the Walsh carrier-phase alignment, produced the same result.
The independent SHORT-interleaver regression exposed a block with five wrong bytes on
one of the 30 bursts at −1 dB ITU Poor. The same burst exposed the error on the
stream receiver.

For a sustained frequency check, generate 2,880 payload bytes with seed 17
(320.08 seconds) and use the Poor preset with channel seed 11. At 30 dB, both
`--foff -75` and `--foff 75` compared 23,040 bits with zero errors, each
exiting 0. At 24 dB, `--sweep 75:3.5:0` returned 11,512 wrong bits and
576 extra bits, exiting 1 on decoder `55ce6048`. The same fade with receiver
noise disabled still failed. Correcting the header-derived start and refreshing
the carrier from the final preamble frame alone did not recover the Poor sweep.

The Walsh decoder now removes the tracked carrier rotation from each symbol's
correlation before averaging its neighbors in the decision-aided pass. WID 0
also uses the agreeing down-count geometry and refreshes the carrier reference
when the final super-frame provides a stronger fixed-section match.
The 320.08-second AWGN and Poor sweep captures at 24 dB recovered all
23,040 payload bits with zero errors on channel seeds 11 and 12.

The Short decoder can retry a low-correlation block when its final Walsh symbol
supports the block boundary and the fixed preamble supports a separate path. It
fits two independent complex gains over short intervals and ranks reconstructed
codewords against the matched-filter samples. The receiver derives the path
spacing and block timing from the incoming signal. The fixture's expected payload
is used by the score runner to check the output.

Run the independent fading regression with the same vector set used for the clean
interoperability check.

```sh
python3 -I test/110d/channel.py --rx "$wid0_build/bin/m110d_rx" \
  --chan "$wid0_build/bin/m110d_chan" --set "$interop_set" \
  --work "$wid0_build/fading" --matrix fading --files 1 --seeds 30 \
  --require-condition "poor @D-LXIV poor"
```

### WID 0 on ITU Poor (#23)

**The requirement.** MIL-STD-188-110D D.6.1 and Table D-LXIV: WID 0 on the "Poor" channel
(ITU-R F.1487 Mid-Latitude Disturbed: two independent equal-power Rayleigh paths, a fixed
2 ms apart, 1 Hz two-sigma fading) at an average SNR of -1 dB in 3 kHz, with the Long
interleaver and a 20-super-frame preamble, shall give a coded BER of no more than 1.0E-5,
measured for at least 5 hours. The sending and receiving modems here are the same make, so the
table's extra dB for mismatched filters does not apply.

**What the Short misses were.** Traced on `m110d_rx -v`: in each miss the receiver kept its
acquisition, WID, carrier and timing. Every block after the bad one decoded right and the EOM
was found. One Short block (40 bits, 80 coded bits, 0.53 s) came out wrong. On the noiseless
copy of the same channel realization, that block sits inside a fade of both paths of 9-11 dB
below the average for its whole 0.53 s. No decoder working within one Short block can recover a
fade that covers the whole block. The Long interleaver spreads each block over 7.68 s.

**What changed** (`fix/23-appd-wid1-16e1`, taken onto main as `t9/m110-23`): the Short matched-sample
recovery seeded from the original soft observations, the Walsh carrier-phase alignment of the
training correlations, and the WID 1 and WID 10 tracking work described in the sections above.

**Measured.** On the outside test set, file 1 (`channel.py --matrix table --files 1 --seeds 30`):

| receiver | AWGN -6 dB | Poor -1 dB, seeds 1-30 |
|---|---|---|
| main before this change | 30/30 | 9/30 |
| this change | 30/30 | 30/30 |

The Table D-LXIV cell itself is measured on m110d_tx's Long, 20-super-frame WID 0. Each
transmission is 2,813 random bytes (300 s at 75 bit/s) with 2 s of silence around it, put through
`m110d_chan --preset poor --snr -1` with its own channel seed, and scored by `test/110d/ber.py`.
Seeds 1-10 ran six transmissions each and seeds 11-30 three each, so each group is 5 hours of
Poor. The transmissions are split because one 5-hour file needs about 34 GB to decode here
(m110d_rx holds about 1.9 MB per second of audio).

| seeds | transmissions | bits compared | wrong | missing | extra | BER |
|---|---|---|---|---|---|---|
| 1-10 | 60 | 1,350,240 | 0 | 0 | 0 | 0 (95% upper bound 2.2E-6) |
| 11-30 (held out) | 60 | 1,350,240 | 0 | 0 | 0 | 0 (95% upper bound 2.2E-6) |

Main's receiver, before this change, on the first transmission of seeds 1-10 (the same channel
realizations): 4/10 clean. It got 1,455 bits wrong of 176,456 compared (8.2E-3), and four
transmissions ended early with 26,080 bits missing.

Short bursts from m110d_tx (about 100 characters, 3 super-frames) at -1 dB Poor still come out
exact 7/10 at seeds 1-10. Each of the three misses is one Short block in a full-block fade, as
above. That is the Short interleaver's limit and not a Table D-LXIV cell.

**The T1 gate.** `tests/test_m110d_wid0_poor.py --modem-bin DIR` runs four Long, 20-super-frame
transmissions of 576 bytes (eight Long blocks each) at -1 dB Poor, seeds 1-4, and passes only
when every bit is right. T1 runs it on its own modem programs (`tools/agent_walk.py`,
`run_m110d_wid0_phase`). Main's receiver fails it at seed 4, with 6 wrong bits of 4,608.

### Baseline (measured)

These are the runner's own tables. They were run at commit `c10b5da`, whose receiver sources
(`src/m110d/`, `m110d_rx/`) are identical to master `32d4424`, with
`--matrix default,awgn,foff,drift,ppm,static --seeds 3` and `--matrix fading --seeds 10`,
both at `--jobs 2`. Both exited 0; they took 5 min 43 s and 2 min 52 s.

```
condition                 #1 W0 SH   #13 W3 SH  #53 W13 SH   #29 W7 SH  #41 W10 SH
D-LXIV AWGN / Poor dB      -6 / -1       3 / 7      6 / 11     13 / 19     21 / 31
----------------------------------------------------------------------------------
clean                          1/1         1/1         1/1         1/1         1/1
awgn D-LXIV+0             -6dB 0/3     3dB 3/3     6dB 3/3    13dB 3/3    21dB 3/3
awgn D-LXIV+6              0dB 1/3     9dB 3/3    12dB 3/3    19dB 3/3    27dB 3/3
awgn D-LXIV+12             6dB 3/3    15dB 3/3    18dB 3/3    25dB 3/3    33dB 3/3
foff +10 Hz @30                3/3         3/3         3/3         3/3         3/3
foff -30 Hz @30                3/3         3/3         3/3         3/3         3/3
ppm +100 @30                   0/3         3/3         3/3         3/3         0/3
poor @30                       0/3         1/3         1/3         1/3         0/3
awgn D-LXIV-9            -15dB 0/3    -6dB 0/3    -3dB 0/3     4dB 0/3    12dB 0/3
awgn D-LXIV-6            -12dB 0/3    -3dB 0/3     0dB 0/3     7dB 1/3    15dB 0/3
awgn D-LXIV-3             -9dB 0/3     0dB 3/3     3dB 2/3    10dB 3/3    18dB 3/3
awgn D-LXIV+3             -3dB 0/3     6dB 3/3     9dB 3/3    16dB 3/3    24dB 3/3
awgn D-LXIV+9              3dB 3/3    12dB 3/3    15dB 3/3    22dB 3/3    30dB 3/3
awgn D-LXIV+15             9dB 3/3    18dB 3/3    21dB 3/3    28dB 3/3    36dB 3/3
awgn D-LXIV+20            14dB 3/3    23dB 3/3    26dB 3/3    33dB 3/3    41dB 3/3
foff -75 Hz @30                0/3         0/3         0/3         0/3         0/3
foff -40 Hz @30                0/3         0/3         0/3         0/3         0/3
foff -35 Hz @30                0/3         0/3         0/3         0/3         0/3
foff -20 Hz @30                3/3         3/3         3/3         3/3         3/3
foff -10 Hz @30                3/3         3/3         3/3         3/3         3/3
foff -5 Hz @30                 3/3         3/3         3/3         3/3         3/3
foff -2 Hz @30                 3/3         3/3         3/3         3/3         3/3
foff +2 Hz @30                 3/3         3/3         3/3         3/3         3/3
foff +5 Hz @30                 3/3         3/3         3/3         3/3         3/3
foff +20 Hz @30                3/3         3/3         3/3         3/3         3/3
foff +30 Hz @30                3/3         3/3         3/3         3/3         3/3
foff +35 Hz @30                0/3         0/3         0/3         0/3         0/3
foff +40 Hz @30                0/3         0/3         0/3         0/3         0/3
foff +75 Hz @30                0/3         0/3         0/3         0/3         0/3
fdrift +0.5 Hz/s @30           3/3         3/3         3/3         3/3         3/3
fdrift +1 Hz/s @30             0/3         3/3         3/3         3/3         3/3
fdrift +2 Hz/s @30             0/3         3/3         3/3         3/3         0/3
fdrift +3.5 Hz/s @30           0/3         3/3         3/3         0/3         0/3
fdrift -3.5 Hz/s @30           0/3         3/3         3/3         0/3         0/3
sweep D.6.5 from 0 @30         0/3         3/3         3/3         0/3         0/3
sweep D.6.5 from 0 @24         0/3         3/3         3/3         0/3         0/3
ppm -500 @30                   0/3         0/3         0/3         0/3         0/3
ppm -300 @30                   0/3         0/3         0/3         0/3         0/3
ppm -200 @30                   0/3         0/3         3/3         3/3         0/3
ppm -100 @30                   0/3         3/3         3/3         3/3         0/3
ppm -50 @30                    0/3         3/3         3/3         3/3         0/3
ppm -30 @30                    0/3         3/3         3/3         3/3         3/3
ppm -20 @30                    3/3         3/3         3/3         3/3         3/3
ppm -10 @30                    3/3         3/3         3/3         3/3         3/3
ppm +10 @30                    3/3         3/3         3/3         3/3         3/3
ppm +20 @30                    3/3         3/3         3/3         3/3         3/3
ppm +30 @30                    0/3         3/3         3/3         3/3         3/3
ppm +50 @30                    0/3         3/3         3/3         3/3         0/3
ppm +200 @30                   0/3         0/3         3/3         3/3         0/3
ppm +300 @30                   0/3         0/3         0/3         0/3         0/3
ppm +500 @30                   0/3         0/3         0/3         0/3         0/3
ppm-drift +10/s @30            0/3         3/3         3/3         3/3         3/3
ppm-drift +100/s @30           0/3         0/3         0/3         0/3         0/3
static-wid2 @50                0/3         0/3         0/3         0/3         0/3
static-wid10 @50               0/3         0/3         0/3         0/3         0/3
static-wid12 @50               3/3         3/3         0/3         0/3         0/3
----------------------------------------------------------------------------------
runs: 830, text PASS: 477

condition                #1 W0 SH   #13 W3 SH  #53 W13 SH   #29 W7 SH  #41 W10 SH
D-LXIV AWGN / Poor dB     -6 / -1       3 / 7      6 / 11     13 / 19     21 / 31
---------------------------------------------------------------------------------
good @30                     3/10        9/10        8/10        4/10        1/10
moderate @30                 0/10        4/10        5/10        2/10        0/10
poor @30                     0/10        2/10        5/10        2/10        0/10
poor @D-LXIV poor       -1dB 0/10    7dB 2/10   11dB 4/10   19dB 2/10   31dB 0/10
poor @D-LXIV poor+10     9dB 0/10   17dB 2/10   21dB 4/10   29dB 2/10   41dB 0/10
poor noiseless               0/10        2/10        5/10        2/10        0/10
D.6.4 poor +75 Hz @30        0/10        0/10        0/10        0/10        0/10
D.6.4 poor -75 Hz @30        0/10        0/10        0/10        0/10        0/10
---------------------------------------------------------------------------------
runs: 400, text PASS: 70
```

Where each file breaks, read from the tables above:

| File | AWGN: lowest SNR with 3/3 and every step above | Frequency offset passes | Clock offset passes (both signs) | Drift passes | Poor, 10 seeds |
|---|---|---|---|---|---|
| 1, WID 0 | 3 dB (D-LXIV -6) | +-30 Hz | 20 ppm | 0.5 Hz/s | 0/10 at every SNR |
| 13, WID 3 | 0 dB (D-LXIV 3) | +-30 Hz | 100 ppm | 3.5 Hz/s, sweep | 2/10 |
| 53, WID 13 | 6 dB (D-LXIV 6) | +-30 Hz | 200 ppm | 3.5 Hz/s, sweep | 4/10 to 5/10 |
| 29, WID 7 | 10 dB (D-LXIV 13) | +-30 Hz | 200 ppm | 2 Hz/s | 2/10 |
| 41, WID 10 | 18 dB (D-LXIV 21) | +-30 Hz | 30 ppm | 1 Hz/s | 0/10 |

Measured detail behind the table. The acquisition, WID and probe-quality figures come from the
CSV (`--csv`) of an earlier `--matrix all --seeds 3` run of commit `12ca9dc`. That run used
coarser AWGN, offset and ppm steps; its conditions in common with the tables above give the
same cells.

- **Frequency offset.** Every file passes at +-30 Hz and fails at +-35 Hz and beyond, including
  the D.6.4 +-75 Hz condition. At +-40 and +-75 Hz each run reports `acquired=1`, a frequency
  estimate of 0.00 Hz, and a wrong WID or interleaver. The estimate comes from the phase step
  between 32-chip Walsh symbols at 2400 Bd (`src/m110d/appd_rx.h:424-431`). That step is
  ambiguous beyond +-37.5 Hz (inference from the code, not measured separately).
- **Poor channel.** The pass count is the same with no noise as at 30 dB, and the same at the
  D-LXIV Poor SNR and 10 dB above it, except WID 13 (4/10 against 5/10). So on Poor the fading
  realisation decides the result, not the noise. In the 3-seed run every failure on good,
  moderate and Poor acquired and read the WID correctly; the payload failed.
- **Clock offset.** The receiver's frequency estimate follows the carrier shift the clock error
  causes (-0.56 Hz at +300 ppm, 1800 Hz x 300e-6 = 0.54 Hz). Failures acquire and read the WID
  correctly, and mean probe quality falls (0.95 at +-100 ppm on WID 10, 0.22 to 0.26 at
  +-500 ppm on WID 3 to 13). This is consistent with the receiver having no symbol-timing tracking (see
  below; inferred).
- **Drift.** The estimate is the offset at the preamble (2.12 Hz at +1 Hz/s, burst at 2 s).
  Failing runs read the WID correctly.
- **Static multipath at 50 dB.** Table D-LXV's WID 2 and WID 10 channels fail on every file.
  The two-path WID 12 channel passes only the WID 0 and WID 3 files. Mean probe quality is
  0.15 to 0.24 on the three-path channels.
- **WID 0** needs 3 dB in AWGN, 9 dB above its Table D-LXIV value, and fails the Poor channel
  with no noise.

### With frequency and timing tracking (measured)

These are the runner's own tables for the receiver at commit `1f9b405` (sources in
`src/m110d/` and `m110d_rx/` as merged here), run with
`--matrix default,awgn,foff,drift,ppm,static --seeds 3` and `--matrix fading --seeds 10`,
both at `--jobs 2`. Both exited 0.

```
condition                 #1 W0 SH   #13 W3 SH  #53 W13 SH   #29 W7 SH  #41 W10 SH
D-LXIV AWGN / Poor dB      -6 / -1       3 / 7      6 / 11     13 / 19     21 / 31
----------------------------------------------------------------------------------
clean                          1/1         1/1         1/1         1/1         1/1
awgn D-LXIV+0             -6dB 0/3     3dB 3/3     6dB 3/3    13dB 3/3    21dB 3/3
awgn D-LXIV+6              0dB 3/3     9dB 3/3    12dB 3/3    19dB 3/3    27dB 3/3
awgn D-LXIV+12             6dB 3/3    15dB 3/3    18dB 3/3    25dB 3/3    33dB 3/3
foff +10 Hz @30                3/3         3/3         3/3         3/3         3/3
foff -30 Hz @30                3/3         3/3         3/3         3/3         3/3
ppm +100 @30                   3/3         3/3         3/3         3/3         3/3
poor @30                       0/3         1/3         1/3         1/3         0/3
awgn D-LXIV-9            -15dB 0/3    -6dB 0/3    -3dB 0/3     4dB 0/3    12dB 0/3
awgn D-LXIV-6            -12dB 0/3    -3dB 0/3     0dB 0/3     7dB 1/3    15dB 0/3
awgn D-LXIV-3             -9dB 0/3     0dB 3/3     3dB 2/3    10dB 3/3    18dB 3/3
awgn D-LXIV+3             -3dB 0/3     6dB 3/3     9dB 3/3    16dB 3/3    24dB 3/3
awgn D-LXIV+9              3dB 3/3    12dB 3/3    15dB 3/3    22dB 3/3    30dB 3/3
awgn D-LXIV+15             9dB 3/3    18dB 3/3    21dB 3/3    28dB 3/3    36dB 3/3
awgn D-LXIV+20            14dB 3/3    23dB 3/3    26dB 3/3    33dB 3/3    41dB 3/3
foff -75 Hz @30                3/3         3/3         3/3         3/3         3/3
foff -40 Hz @30                3/3         3/3         3/3         3/3         3/3
foff -35 Hz @30                3/3         3/3         3/3         3/3         3/3
foff -20 Hz @30                3/3         3/3         3/3         3/3         3/3
foff -10 Hz @30                3/3         3/3         3/3         3/3         3/3
foff -5 Hz @30                 3/3         3/3         3/3         3/3         3/3
foff -2 Hz @30                 3/3         3/3         3/3         3/3         3/3
foff +2 Hz @30                 3/3         3/3         3/3         3/3         3/3
foff +5 Hz @30                 3/3         3/3         3/3         3/3         3/3
foff +20 Hz @30                3/3         3/3         3/3         3/3         3/3
foff +30 Hz @30                3/3         3/3         3/3         3/3         3/3
foff +35 Hz @30                3/3         3/3         3/3         3/3         3/3
foff +40 Hz @30                3/3         3/3         3/3         3/3         3/3
foff +75 Hz @30                3/3         3/3         3/3         3/3         3/3
fdrift +0.5 Hz/s @30           3/3         3/3         3/3         3/3         3/3
fdrift +1 Hz/s @30             3/3         3/3         3/3         3/3         3/3
fdrift +2 Hz/s @30             3/3         3/3         3/3         3/3         3/3
fdrift +3.5 Hz/s @30           3/3         3/3         3/3         3/3         3/3
fdrift -3.5 Hz/s @30           3/3         3/3         3/3         3/3         3/3
sweep D.6.5 from 0 @30         3/3         3/3         3/3         3/3         3/3
sweep D.6.5 from 0 @24         3/3         3/3         3/3         3/3         3/3
ppm -500 @30                   3/3         3/3         3/3         3/3         3/3
ppm -300 @30                   3/3         3/3         3/3         3/3         3/3
ppm -200 @30                   3/3         3/3         3/3         3/3         3/3
ppm -100 @30                   3/3         3/3         3/3         3/3         3/3
ppm -50 @30                    3/3         3/3         3/3         3/3         3/3
ppm -30 @30                    3/3         3/3         3/3         3/3         3/3
ppm -20 @30                    3/3         3/3         3/3         3/3         3/3
ppm -10 @30                    3/3         3/3         3/3         3/3         3/3
ppm +10 @30                    3/3         3/3         3/3         3/3         3/3
ppm +20 @30                    3/3         3/3         3/3         3/3         3/3
ppm +30 @30                    3/3         3/3         3/3         3/3         3/3
ppm +50 @30                    3/3         3/3         3/3         3/3         3/3
ppm +200 @30                   3/3         3/3         3/3         3/3         3/3
ppm +300 @30                   3/3         3/3         3/3         3/3         3/3
ppm +500 @30                   3/3         3/3         3/3         3/3         3/3
ppm-drift +10/s @30            3/3         3/3         3/3         3/3         3/3
ppm-drift +100/s @30           3/3         3/3         3/3         3/3         3/3
static-wid2 @50                0/3         0/3         0/3         0/3         0/3
static-wid10 @50               0/3         0/3         0/3         0/3         0/3
static-wid12 @50               3/3         3/3         0/3         0/3         0/3
----------------------------------------------------------------------------------
runs: 830, text PASS: 740
```

```
condition                #1 W0 SH   #13 W3 SH  #53 W13 SH   #29 W7 SH  #41 W10 SH
D-LXIV AWGN / Poor dB     -6 / -1       3 / 7      6 / 11     13 / 19     21 / 31
---------------------------------------------------------------------------------
good @30                     8/10        9/10        8/10        3/10        1/10
moderate @30                 0/10        4/10        5/10        2/10        0/10
poor @30                     0/10        2/10        5/10        2/10        0/10
poor @D-LXIV poor       -1dB 0/10    7dB 2/10   11dB 4/10   19dB 2/10   31dB 0/10
poor @D-LXIV poor+10     9dB 0/10   17dB 2/10   21dB 4/10   29dB 2/10   41dB 0/10
poor noiseless               0/10        2/10        5/10        3/10        0/10
D.6.4 poor +75 Hz @30        0/10        2/10        5/10        2/10        0/10
D.6.4 poor -75 Hz @30        0/10        2/10        5/10        2/10        0/10
---------------------------------------------------------------------------------
runs: 400, text PASS: 93
```

Against the baseline above:

| Matrix | Baseline | Now | Rows worse |
|---|---|---|---|
| default, awgn, foff, drift, ppm, static (3 seeds) | 477/830 | 740/830 | none |
| foff | 135/240 | 240/240 | none |
| drift and D.6.5 sweep | 60/105 | 105/105 | none |
| ppm and ppm drift | 144/270 | 270/270 | none |
| default | 87/110 | 95/110 | none |
| awgn | every cell as now, except WID 0 at 0 dB: 1/3 | WID 0 at 0 dB: 3/3 | none |
| static | as baseline | as baseline | none |
| fading (10 seeds) | 70/400 | 93/400 | good @30, WID 7: 4/10 to 3/10 |

Measured detail:

- **Frequency.** Every file passes every offset to +-75 Hz. The estimate reads -75.01 Hz at
  -75 Hz and -39.99 Hz at -40 Hz (`--csv`). WID 7 at 30 dB also decodes at +100, -110 and
  +125 Hz (one seed each, `m110d_chan --foff`), beyond the +-112.5 Hz the bins cover.
- **Drift and D.6.5.** Every file passes +-3.5 Hz/s and the D.6.5 sweep at 24 dB.
- **Clock.** The fitted clock error reads 300.0 ppm at +300 ppm and -500.5 ppm at -500 ppm
  (WID 7, 30 dB). Without the re-measurement passes it read 263 and -439 ppm, 12.5 % low on
  every case tried. On a +100 ppm/s drift it reads about 236 ppm, the error over the
  preamble; the loops track the rest.
- **D.6.4.** Poor at +-75 Hz now passes as often as Poor at 0 Hz (WID 3 2/10, WID 13 5/10,
  WID 7 2/10). It was 0/10 on every file.
- **The one worse cell.** On ITU good (two paths 0.5 ms apart), the preamble clock fit reads
  between -48 and +6 ppm where the true error is 0 (WID 7, seeds 1-10), and WID 7 passes 3/10
  against 4/10 with the fit disabled (temporary build, not kept). Probe timing loop gains of
  0.5 / 0.1 cost one more seed on WID 7 and WID 10 there, so the loop runs at 0.15 / 0.01;
  those gains still pass +-500 ppm and +-100 ppm/s on WID 7, 10 and 13 (3 seeds each).
- **WID 0** still needs 3 dB in AWGN (D-LXIV -6 dB) and still fails Poor at every SNR. The
  tracking work did not find its cause.

## Presence gates and WID 0

Source: `AppDRx::gate`, `AppDRx::sig` in `src/m110d/appd_rx.h`, and the block gate in
`decode_walsh` (`src/m110d/appd_walsh.h`).

### Cause (measured)

Every presence decision compared the normalised correlation (`corr_at`, `search`, the Walsh
block mean) with 0.5. A section matched at chip SNR rho scores about
sqrt((rho + 1/32) / (rho + 1)), and rho is the 3 kHz SNR plus 0.97 dB (3000 / 2400 Hz). The
receiver reads 0.763 at 0 dB and 0.855 at 3 dB on file 1, where the expression gives 0.754
and 0.850. At -6 dB, the Table D-LXIV WID 0 value, the expression gives 0.51, and a Monte Carlo
of the Walsh block mean gives 0.501. So the 0.5 gate was an SNR floor at the requirement:

- `decode_walsh` stopped at the first block whose mean fell below 0.5. At -6 dB, seed 3 decoded
  two blocks (mean 0.512) with every coded bit re-encoding alike, then stopped at the third.
- `read_preamble` and `fit_clock` dropped super-frames below 0.5, so at -6 dB a lock read two
  super-frames or none.
- The 32-chip single-symbol shape scored 0.60 on noise, above a real nine-symbol lock at
  -6 to -9 dB (0.39 to 0.53). It was tried first and, at -9 dB, read WID 9 from noise with a
  valid checksum (master, seed 2).
- On fading, a faded block below 0.5 ended the WID 0 decode in the same way: Poor @30 was 0/10.

At 0 dB the payload had full margin (`reencode_agree=1.0000`), so the Walsh code structure,
scrambler, soft bits and interleaver were not the cause. The 9 dB gap in the older tables was
3 dB by master `40683df`: 9/10 from -5 dB up and 0/10 at -6 dB.

### Fix

Each gate is set from its shape's noise distribution (Monte Carlo; the 1 h `stream.py`
noise feed then gave no extra message): the 288-chip nine-symbol section scores 0.157 +- 0.027 on noise (p99.99
0.27), and the gate is 0.35. The 32-chip single-symbol section scores 0.157 +- 0.080 (p99.99
0.49), and its gate stays 0.5. The Walsh block mean scores 0.183 +- 0.003 on noise, and its
gate is 0.25. Nine-symbol and single-symbol locks are ordered by standard deviations above
their own noise mean, not by raw metric.

### Measured

WID 0 file 1 (SHORT, 3 super-frames), AWGN in 3 kHz, 10 seeds per SNR, text exactly equal to
the clean decode:

| SNR dB | -12 | -11 | -10 | -9 | -8 | -7 | -6 (D-LXIV) | -5 | -4 | -3 | -2 | 0 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| master `40683df` | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 9 | 9 | 9 | 9 | 10 |
| `fix/110d-wid0` | 0 | 1 | 3 | 7 | 8 | 8 | 10 | 10 | 10 | 10 | 10 | 10 |

Table D-LXIV is stated for the LONG interleaver and a 20-super-frame preamble at BER 1E-5;
these are single SHORT bursts with 3 super-frames, scored on the whole message. The misses
from -7 to -9 dB are preamble reads: a wrong down-count, a missing super-frame or a failed WID
checksum.

Checks on `fix/110d-wid0` (measured, every exit status 0): `m110d_rx --selftest`
`selftest_mismatches=0`; `m110d_chan --selftest` PASS; `ctest` 24/24; `score.py` 60/60 at 48
and 8 kHz; `stream.py` 60/60 in order with no extra at 48 kHz and at 8 kHz, and 60/60 with no
extra inside 1 h of noise at 30 dB (8 kHz).

## Probe end checks (WID 1-13)

Source: `AppDRx::probe_q_end`, `AppDRx::probe_fit_end`, `setup_eq` and `decode_payload` in
`src/m110d/appd_rx.h`.

### Cause (measured)

Three checks decide where a WID 1-13 signal ends, and each compared a probe score with a fixed
number: the one-tap path ended at the first probe whose one-tap correlation `q` was below 0.5,
the support window at the first two in a row below 0.3, and the equaliser at the first two in a
row whose fit quality `qfit` was below 0.2. The one-tap path runs only when the equaliser setup
fails (1 run in 1300 WID 1-13 matrix runs on master), so the equaliser check is the one that
binds. On noise both scores shrink with the probe length, and 0.2 sits about 9 sd above the
fit's noise at K = 48. `qfit` on signal is about rho / (1 + rho) at symbol SNR rho, so 0.2 is a
floor near -6 dB symbol SNR. That is the WID 1 and WID 2 region: on master, WID 1 at -6 dB
ended 9 of 10 bursts at probe 3 to 19 of 145, WID 2 at -6 dB 9 of 10 at probe 1 to 19 of 81,
and WID 3 at -6 dB 10 of 10 at probe 1 to 24 of 33 (the tenth WID 1 and WID 2 run did not
acquire). WID 4-13 misses at low SNR run to the burst's end and fail on the payload.

### Noise distributions (measured)

Each SHORT file below was followed by 300 s of silence, put through `m110d_chan` at its Table
D-LXIV AWGN SNR (6 seeds), and decoded with `-v`. Every probe after the burst's end + 3 scores
noise through the real receiver path (the better of the two probe variants, the tracked
frequency and timing).

| K (WIDs) | probes | one-tap `q` mean +- sd | p90 | p99 | p99.99 | `qfit` mean +- sd |
|---|---|---|---|---|---|---|
| 48 (1, 2) | 45128 | 0.166 +- 0.061 | 0.25 | 0.33 | 0.45 | 0.011 +- 0.023 |
| 32 (3-10, 13) | 33841 | 0.203 +- 0.074 | 0.30 | 0.39 | 0.52 | 0.016 +- 0.034 |
| 24 (11, 12) | 11265 | 0.235 +- 0.085 | 0.35 | 0.45 | 0.57 | 0.026 +- 0.128 |

`q` on noise is X / sqrt(K) with X of mean 1.15, sd 0.42 and p90 1.70 to 1.73 at all three
lengths. A T-tap fit over N probe observations (N = K less the support span) explains a
Beta(T, N - T) fraction of noise, so `qfit` has mean 0 and sd sqrt(T / ((N - T)(N + 1))): 0.021
at K = 48 and 0.031 at K = 32 with one tap, against 0.023 and 0.034 measured. Its p90 is 1.32 to
1.38 sd for N = 12 to 48 and T = 1 to 6 (Monte Carlo). The K = 24 runs (64QAM at 24 dB) chose
supports of several taps, which widens their `qfit`.

### Fix

These are end checks on a signal already acquired, not presence gates: a probe left in costs
one noise frame before the next check ends it, a probe cut costs the message. So each cutoff is
the noise p90 of one probe, not the far tail the presence gates use: `q` below 1.75 / sqrt(K)
(0.25, 0.31, 0.36 at K = 48, 32, 24) for the one-tap end and the support window, and `qfit`
below 1.4 sd of the chosen fit's own noise for the equaliser end (0.029 for one tap at K = 48).
Two noise probes in a row fall below a p90 cutoff 81% of the time. Measured on WID 1-3, the
end lands 0 to 5 probes after the end master finds at high SNR.

### Measured

The SHORT file of each WID, AWGN in 3 kHz, 10 seeds, `channel.py --matrix awgn --seeds 10
--files 5,9,...,53`; master `fd4a952` and this branch from fresh builds, compared cell for cell.
Passes out of 10 at offsets from the Table D-LXIV AWGN value (Table D-LXIV, page 241 of
`docs/standards/MIL-STD-188-110D.pdf`):

| WID | K | D-LXIV dB | -9 | -6 | -3 | 0 | +3 to +20 |
|---|---|---|---|---|---|---|---|
| 1 | 48 | -3 | 0 | 0 | 0 -> 5 | 10 | 10 |
| 2 | 48 | 0 | 0 | 0 | 10 | 10 | 10 |
| 3 | 32 | 3 | 0 | 9 | 10 | 10 | 10 |
| 4 | 32 | 5 | 0 | 2 | 9 | 10 | 10 |
| 5 | 32 | 6 | 0 | 2 | 10 | 10 | 10 |
| 6 | 32 | 9 | 0 | 2 | 10 | 10 | 10 |
| 7 | 32 | 13 | 0 | 3 | 10 | 10 | 10 |
| 8 | 32 | 16 | 0 | 2 | 10 | 10 | 10 |
| 9 | 32 | 19 | 0 | 1 | 10 | 10 | 10 |
| 10 | 32 | 21 | 0 | 0 | 10 | 10 | 10 |
| 11 | 24 | 24 | 0 | 0 | 10 | 10 | 10 |
| 12 | 24 | 30 | 0 | 3 | 10 | 10 | 10 |
| 13 | 32 | 6 | 0 | 0 | 9 | 10 | 10 |

One cell of 130 moved: WID 1 at -6 dB, 0/10 to 5/10. Every WID passes 10/10 at its Table D-LXIV
value on both builds; the table's figures are for the LONG interleaver and a 20-super-frame
preamble at BER 1E-5, so a SHORT burst passing at the value is not the requirement met. On
WID 2 at -6 dB the branch runs 9 of 10 bursts to their end (master: 1) and they still fail on
the payload, as do WID 3 at -6 dB and the WID 4-13 misses.

## Tracking gates (WID 1-13)

Source: `AppDRx::track_probes` and `AppDRx::probe_q_track` in `src/m110d/appd_rx.h`.

### Cause (measured)

The timing loop updated only on a probe whose one-tap `q` was at least 0.6. The frequency loop
updated only at 0.3 or above. At -6 dB, WID 1 (K = 48) scores about 0.48, so the timing loop
held for most of the burst. At that SNR the preamble clock fit is off: on WID 1 at -6 dB (true
clock error 0, seeds 1-10 less seed 4) it read -60 to +95 ppm. The loop is there to trim that
error and rarely got to. The few updates it made came from probes that noise had lifted above
0.6.

With `tau` and `fr` printed per probe (temporary build, not kept), seed 3 (fit +72.7 ppm) shows
`tau` walking linearly to -10 samples, half a symbol at 48 kHz, by the burst's end. `q` falls
from about 0.5 to 0.2. On seed 9, once `q` reached noise, the frequency loop ran away to
+66 Hz. Those are the probes where the equaliser's end check then stopped the burst.

### Fix

The timing loop now updates on a probe above the one-tap noise p99.99, X about 3.0 in
`q = X / sqrt(K)` ("Probe end checks (WID 1-13)", noise distributions). That is 0.43, 0.53 and
0.61 at K = 48, 32 and 24. A timing update moves the loop with no evidence when the probe is
noise, so the cutoff is the far tail the presence gates use, not the end checks' p90. The
frequency gate stays 0.3 (below).

### Measured

Master `fbe0089` and this branch from fresh builds, compared cell for cell from their CSVs:

- AWGN, `channel.py --matrix awgn --seeds 10 --files 1,5,9,...,53` (WID 0 and the SHORT file
  of each WID 1-13, D-LXIV -9 to +20 dB): one cell of 140 moved, WID 1 at D-LXIV -3 dB, 5/10
  to 9/10. WID 0 is equal in every cell (it has no probes). The per-WID table in "Probe end
  checks (WID 1-13)" holds with that one cell changed.
- Channel matrices: see "Channel matrix as it stands". The only cells that differ are on WID 7
  Poor, one seed each way: noiseless 38/40 to 37/40, and at D-LXIV Poor 35/40 to 36/40, at 40
  seeds. The 10-seed screen below traces the noiseless loss (seed 9) to the timing gate.
- On the 9 WID 1 seeds that acquire at -6 dB, the mean probe quality stays 0.49 to 0.51. On
  master, the failing seeds fell to 0.41 to 0.45.

### Frequency gate: noise-floor cutoffs measured, not adopted

Each variant keeps the timing gate at 3.0 / sqrt(K). It was a temporary build with the
cutoffs set from the environment, not kept. 23 cells at 10 seeds: ITU Poor (noiseless, @30,
@30 +75 Hz) on WID 1, 2, 3, 7 and 13; WID 1 Poor @3 and @13; WID 7 Poor @19; AWGN on WID 1 at
-6 dB, WID 2 and 3 at -3 dB, WID 11 at 21 dB and WID 12 at 24 dB. Counted against master
`fbe0089`:

| Frequency gate | Cells worse | Cells better |
|---|---|---|
| fixed 0.3 (adopted) | 1: WID 7 Poor noiseless 10 to 9 | 2: WID 1 AWGN -6 dB 5 to 9, WID 7 Poor @19 9 to 10 |
| 1.75 / sqrt(K), noise p90 | 3: WID 1 Poor noiseless and Poor @30 +75 Hz 10 to 9, plus WID 7 as above | the same 2 |
| 2.3 / sqrt(K), noise p99 | 5: WID 1 Poor @30 10 to 9, WID 3 Poor noiseless, @30 and @30 +75 Hz 10 to 9 each, plus WID 7 | 3: the same 2, plus WID 1 Poor @13 9 to 10 |
| 3.0 / sqrt(K), noise p99.99 | 2: WID 1 Poor @3 5 to 3, plus WID 7 | 3: the same 2, plus WID 1 Poor @13 9 to 10 |

No frequency cutoff helped a cell that the timing gate alone did not, so the gate stays 0.3.
The p90 variant was the first version of this branch. Its full matrices also lost WID 1 Poor
noiseless and D.6.4 Poor +75 Hz, one seed each (10 seeds). Switching each gate on alone
traced the noiseless loss to the frequency gate. The +75 Hz loss came only with both gates
on. Why a lower frequency gate costs seeds on Poor was not measured further.

## Equaliser (WID 1-13)

Source: `src/m110d/appd_eq.h` (CIR fit, block MMSE-DFE) and `AppDRx::setup_eq` /
`equalise_frame` in `src/m110d/appd_rx.h`. `m110d_rx --eq off` keeps the one-tap gain path,
and `--eq probe` skips the data-aided pass.

### Why this design

The frame gives the receiver a known mini-probe after every data block and one at the end of
the preamble (D.5.2.2; U and K per WID from Tables D-XI and D-XII). A probe is its base
sequence (Table D-XXI: length L = 13, 16 or 25 at 3 kHz) cyclically extended to K symbols, so
its first K-L symbols repeat its last K-L: a cyclic prefix. While the delay spread is at most
K-L symbols, the last L received probe symbols hold no data energy, and the probe gives the
channel impulse response (CIR) directly:

| WID | U | K | L | K-L, ms | Table D-LXV channel at 3 kHz |
|---|---|---|---|---|---|
| 1-2 | 48 | 48 | 25 | 9.6 | WID 2: 0 / 3.0 / 9.0 ms |
| 3-4 | 96 | 32 | 16 | 6.7 | |
| 5-10, 13 | 256 | 32 | 16 | 6.7 | WID 10: 0 / 2.0 / 4.5 ms |
| 11-12 | 360 | 24 | 13 | 4.6 | WID 12: 0 / 1.5 ms |

So every data block sits between two known probes, each with its own CIR estimate. The
equaliser equalises one block at a time with both probes known: a block MMSE
decision-feedback equaliser (LDL^H form), with decisions fed back from the end of the block,
next to the following probe, towards its start. It is a DFE rather than a linear equaliser
because the Table D-LXV channels are equal-power paths, whose spectral nulls a linear
equaliser fills only by enhancing the noise. Each symbol's error variance comes out of the
factorisation and weights its soft decisions into the existing Viterbi decoder.

### Steps

1. **Tracking (pass 1).** The frequency and timing loops above run unchanged over every probe
   position to the end of the input. A probe with one-tap correlation below 0.3 does not update
   the frequency loop.
2. **Support.** The probe-averaged periodic power-delay profile gives the delays that carry
   energy, modulo L. Each way of unwrapping it into a span of at most K-L delays that places
   the strongest delay at |d| <= L/2 is scored by a least-squares fit on the probe samples that
   span leaves free of data (the timing loop centres the probe on the strongest path, and the
   residual alone favours an alias a base period away when the probe carries a residual
   frequency error). Ties within 2.5x go to the shortest span. The chosen arc +-2 delays is
   then thresholded at 2.5x the noise of the periodic estimate.
3. **CIR per probe.** A least-squares fit on that support uses every clean probe sample (K for
   a single path, as the one-tap estimate did). The signal ends at the first two probes in a row
   whose fit explains less than the noise p90 of that fit ("Probe end checks (WID 1-13)").
   WIDs 1–4 count 200 ms worth of weak probes before using the first weak
   probe as the cutoff. These modes also stop extrapolating frequency drift
   during a weak probe, so the next usable probe can update the estimate.
4. **Per block.** The CIR is interpolated linearly between the two probes, with the rotation
   between probe centres taken from the CIRs and unwrapped about the frequency loop's
   prediction. Block MMSE-DFE. Then a data-aided pass: with the first decisions as data, a
   least-squares CIR at the block centre gives a quadratic trajectory, and the block is
   equalised again. The pass with the lower decision error is kept.
5. **Soft decisions.** Weighted by the DFE's per-symbol error variance, plus any measured
   decision error above it over a +-16 symbol window.

Acquisition changed with it. On equal-power paths the nine-symbol fixed-section metric falls
to about 0.6, below the 0.7 at which the single-symbol shape is also searched, and the
single-symbol shape could then win by chance and give no valid down-count. The nine-symbol lock
is now tried as well, and the first lock that reads a valid preamble and WID is kept.

### Measured

Baseline is master `79de273`, re-measured here with the same runner, seeds and jobs; it
reproduces the tables above (static 6/45, fading 93/400). Matrices run one at a time
(`--matrix X --seeds 3`, fading `--seeds 10`, `--jobs 2`):

| Matrix | 79de273 | eq at 2d66ba3 | eq at master 1f02930 | eq at fix/110d-drift |
|---|---|---|---|---|
| default (110 runs) | 95 | 103 | 104 | 104 |
| awgn (150) | 111 | 116 | 116 | 116 |
| foff (240) | 240 | 240 | 240 | 240 |
| drift (105) | 105 | 105 | 100 | 105 |
| ppm (270) | 270 | 270 | 270 | 270 |
| static (45) | 6 | 36 | 36 | 36 |
| fading, 10 seeds (400) | 93 | 310 | 322 | 322 |

The last two columns are full runs of every matrix from fresh builds (`--matrix
default,awgn,foff,drift,ppm,static --seeds 3` and `--matrix fading --seeds 10`, `--jobs 3`).
They differ in five drift cells, each 2/3 on master and 3/3 on `fix/110d-drift` (files
1/13/53/29/41): fdrift +3.5 Hz/s @30 on WID 10; fdrift -3.5 Hz/s @30 on WID 13, 7 and 10;
sweep D.6.5 @30 on WID 10. Every other cell is equal.

Fading at `2d66ba3`, 10 seeds:

```
condition                #1 W0 SH   #13 W3 SH  #53 W13 SH   #29 W7 SH  #41 W10 SH
good @30                     8/10       10/10       10/10       10/10        8/10
moderate @30                 0/10        9/10       10/10       10/10        9/10
poor @30                     0/10       10/10       10/10        9/10        9/10
poor @D-LXIV poor       -1dB 0/10    7dB 9/10   11dB 9/10   19dB 8/10   31dB 9/10
poor @D-LXIV poor+10     9dB 0/10  17dB 10/10  21dB 10/10   29dB 9/10  41dB 10/10
poor noiseless               0/10       10/10       10/10        9/10        9/10
D.6.4 poor +75 Hz @30        0/10       10/10       10/10       10/10        9/10
D.6.4 poor -75 Hz @30        0/10       10/10       10/10        8/10        9/10
runs: 400, text PASS: 310
```

Static at `2d66ba3`: static-wid10 and static-wid12 pass 3/3 on every file. static-wid2 passes
WID 0 and WID 3 only: its 9 ms (21.6 symbols) spread is longer than the K-L = 16 symbols of
the K = 32 probes of WID 3-13, and Table D-LXV pairs it with WID 2 (K = 48). The WID 0 cells
improve through the acquisition change; the equaliser does not touch WID 0.

`c5e4eb7` (support refinement after `2d66ba3`):

- Clean set 60/60 on WID+interleaver and on text with EOM at 48 kHz and at 8 kHz
  (`score.py`, `--resample 8000`); selftest 0 mismatches.
- Default matrix 104/110, every cell at or above `79de273`.
- Reduced fading, 4 seeds, files 13, 53, 29, 41: 126/128 (the two misses are good @30 on WID
  10). Reduced awgn, 3 seeds, the same files: every cell as at `2d66ba3`.
- Table D-LXV channels on their own WIDs at 50 dB, seed 1 (`m110d_chan --preset`): WID 2 file
  9 on static-wid2, WID 10 files 41 and 42 on static-wid10, WID 12 file 49 on static-wid12 all
  decode. Every default file except WID 0 decodes static-wid10 and static-wid12. The fit's
  channel-to-noise reads 40 dB on static-wid2 / WID 2 and 37 dB on static-wid12 / WID 12.
- Poor with +100 ppm, static-wid10 with +200 ppm, and good with +10 ppm/s clock drift, at 30 or
  50 dB, decode on WID 7 and 10 (1-2 seeds each).

### Not done

- WID 0 has no equaliser (no probes): still 0/10 on Poor.
- WID 12 on Poor @30 still fails (2 seeds tried). Table D-LXIV gives no Poor requirement for
  WID 11-12.
- On equal paths 1.2 symbols apart at 30 dB, the 64QAM EVM is 4.5 dB worse than on one path;
  the MMSE-DFE bound for that channel is about 3 dB (inferred from the mean of ln(1 + cos)).
  Fractional (T/2) spacing was not tried.
- The tap threshold, the 2.5x tie and the +-16 symbol window were set on the cases named in the
  source comments, not swept. The end-of-signal level is set from noise ("Probe end checks
  (WID 1-13)").

## Multipath fixes (T6, `feat/m110-t6-110d`)

Source: `decode_walsh` in `src/m110d/appd_walsh.h` (WID 0) and `AppDRx::setup_eq` in
`src/m110d/appd_rx.h` (WID 1-13). Measured on a c-4 bench host from fresh builds, base
greybeard-ale `dd4b58a` (the import of `9f73309`). Seeds 1-10 (fading) and 1-3 (the other
matrices) are the matrix seeds; seeds 11-30 are held out, never used while a change was
designed. `channel.py --seed-start` runs them.

### Cause (measured)

- **WID 0 used one path.** Each Walsh symbol was correlated at the tracked delay only. On
  ITU Poor (two paths 2 ms, 4.8 chips, apart) the other path was noise, and the block
  presence check (block mean below 0.25) used the same one-path score, so a fade of the
  tracked path ended the decode while the other path carried the signal: at block 0 on
  seed 3 and block 8 on seed 1 at -1 dB (`m110d_rx -v`).
- **WID 1-13: wrong probe variant at a fade.** Pass 1 picks the normal or the cyclically
  shifted (boundary) mini-probe on the one-tap correlation. In a fade of the tracked path
  both scores are noise while the other path is strong. On WID 7, Poor noiseless, seed 9,
  the last probe got the wrong variant; its CIR fit left 25.4 of energy 27.0, and the end
  check cut the burst there (no complete interleaver block).
- **WID 1-13: no equaliser when the burst starts in a fade.** The support is measured on the
  probes up to the first two in a row below the one-tap noise cutoff. When the probes after
  the preamble sit in a fade of the tracked path (one-tap 0.32, 0.29, 0.21, 0.19 on WID 13,
  Poor, seed 25), that region was one probe, `setup_eq` gave up, and the one-tap path found
  no block. Seed 25 failed every file and every Poor condition this way.

### Fix

1. **RAKE (WID 0).** Every chip delay -7 to +7 about the tracked one keeps a gain smoothed on
   the decided hypothesis (0.25 per symbol) and a smoothed power (0.1). A delay above 4 x
   the median finger power joins the decision, maximal-ratio with the tracked path. On one
   path no finger passes, and the decision is the one-tap decision.
2. **Presence from the combined correlation (WID 0).** The block score is the combined
   correlation of the decided hypothesis. With no other finger it equals the old score, and
   the weights do not depend on the current symbol's noise, so on noise it keeps the old
   distribution.
3. **Maximal-ratio soft bits (WID 0).** The soft bits are the combined metric itself, so a
   symbol in a fade weighs less. The decision still uses the normalised metric.
4. **Probe variant on the CIR fit (WID 1-13).** `setup_eq` flips pass 1's choice when its fit
   leaves more than half the probe energy and the other variant's fit leaves under a quarter
   of that. A plain smaller-residual rule cost static-wid10 on WID 3 and 7 (3/3 to 0/3) and
   +40 Hz on WID 7 and 10 (3/3 to 2/3): on static-wid10 the support is 15 taps on 17
   observations, and the shifted variant fitted the normal probe better by shifting taps
   while both explained over 99 %.
5. **Support on at least 4 probes (WID 1-13).** The support region is at least the first 4
   probes: the preamble was read, so a signal is there. The end of the signal is still
   decided on the CIR fit, which counts every path.

### Measured

WID 0, file 1 (each step against the one before):

| Step | fading, seeds 1-10 (80) | fading, held out 11-30 (160) | awgn, 10 seeds | default, foff, drift, ppm, static, 3 seeds (145) |
|---|---|---|---|---|
| `dd4b58a` | 53 | 48 | 77/100 | 144 |
| 1 RAKE | 69 | 103 | identical | 145 (Poor @30 2/3 to 3/3) |
| 2 presence | 71 | 138 | identical | identical |
| 3 soft bits | 72 | 142 | identical | identical |

No WID 0 cell got worse at any step. WID 0 AWGN stays 10/10 at -6 dB (Table D-LXIV) and 7/10
at -9 dB.

WID 1-13, files 13, 53, 29 and 41 (each step against the one before):

| Matrix | `dd4b58a` | 4 probe variant | 5 support |
|---|---|---|---|
| fading, seeds 1-10 (320) | 314 | 316 (WID 7 noiseless and D.6.4 -75 Hz 9/10 to 10/10) | 317 (WID 3 moderate 9/10 to 10/10) |
| fading, held out 11-30 (640) | 575 | 597 | 627 |
| default, awgn, foff, drift, ppm, static, 3 seeds | 633 passes | every cell identical | every cell identical |

No cell got worse at either step. Seed 25 (held out) now passes every file and condition.

Checks on the branch (tip build): `m110d_rx --selftest` gives `selftest_mismatches=0`;
`m110d_chan --selftest` gives PASS. The 60 clean files pass 60/60 on WID and interleaver and
60/60 on text with EOM as expected, at 48 kHz, at 8 kHz and at 8 kHz through stdin; as one
`--stream` feed at 48 kHz, 60/60 in order with no extra message; at 8 kHz inside 1 h of noise
at 30 dB, 60/60 with no extra message. `ctest`: 41 of 56 pass and the same 15 fail as at
`dd4b58a` (they need the excluded reference audio).

Not kept: holding one weak WID 0 block instead of ending the decode at it moved no fading
cell at seeds 1-30. Measuring the frequency loop's rotation over every path, not the one-tap
path alone, did not move the WID 7 case above and was not measured further.

## Input formats

- **WAV**: PCM 16, 24 or 32-bit, or IEEE float 32-bit; `WAVE_FORMAT_EXTENSIBLE` accepted;
  any channel count, channel 0 used. The sample rate is read from the `fmt ` chunk.
- **stdin**: `m110d_rx -` (or `--stdin`) reads the WAV from stdin. A data chunk whose length
  field is 0 or 0xFFFFFFFF, or runs past the end of the input (a streamed WAV), is read to
  EOF; the RIFF length field is ignored. The whole input is read before decoding starts. The
  output is the same as for a file, with `file=-`.
- **Streaming**: `m110d_rx --stream` decodes a continuous feed on stdin (see "Streaming
  input").
- **Rates**: a multiple of 2400 Hz (9600, 48000, 96000, ...) goes to the demodulator as is.
  Any other rate from 6840 Hz up (8000, 11025, 16000, 44100, ...) is resampled to 48000 Hz
  first. Below 6840 Hz the 110D band (180-3420 Hz) does not fit, and the file is refused.
- **Resampler** (`src/m110d/appd_input.h`): rational polyphase FIR, L/M = 48000/fs reduced by
  their gcd, Kaiser-windowed sinc, delay-compensated. With fmin = min(fs, 48000), the
  passband is 0-0.4375 fmin and the stopband starts at 0.5 fmin, with at least 100 dB of
  attenuation. `m110d_rx --resampler-report FS` measures the designed filter:

  | input | L/M | taps | passband | deviation | stopband | attenuation |
  |---|---|---|---|---|---|---|
  | 8000 Hz | 6/1 | 625 | 0-3500 Hz | 0.0001 dB | 4000-24000 Hz | 100.3 dB |
  | 16000 Hz | 3/1 | 313 | 0-7000 Hz | 0.0001 dB | 8000-24000 Hz | 100.4 dB |
  | 44100 Hz | 160/147 | 16641 | 0-19294 Hz | 0.0001 dB | 22050 Hz up | 102.8 dB |

  At 3420 Hz, the top of the 110D band, the 8 kHz filter loses 0.0001 dB.

### 8 kHz measurement

`score.py --resample 8000` resamples each clean file 48 -> 8 kHz with scipy `resample_poly`
and a separately designed Kaiser FIR (515 taps, passband 0-3400 Hz within 0.0001 dB,
stopband 4000 Hz up at 100.2 dB, 0.002 dB down at 3420 Hz), writes 16-bit PCM (0 samples
clipped) and decodes that. `--stdin` pipes each WAV to `m110d_rx -` with its RIFF and data
length fields set to 0xFFFFFFFF (`--stream-sizes ff`, the default) or 0 (`zero`).

Receiver at 4e43f17, scorer at 6a7f4f2:

| input | WID+interleaver | text WID 0 | text WID 1-5 | text WID 6-13 | text + EOM |
|---|---|---|---|---|---|
| 48 kHz file | 60/60 | 3/3 | 24/24 | 33/33 | 60/60 |
| 8 kHz file | 60/60 | 3/3 | 24/24 | 33/33 | 60/60 |
| 8 kHz stdin, lengths 0xFFFFFFFF | 60/60 | 3/3 | 24/24 | 33/33 | 60/60 |
| 8 kHz stdin, lengths 0 | 60/60 | 3/3 | 24/24 | 33/33 | 60/60 |

The 48 kHz table is byte-identical to the one before the input stage was added. At 8 kHz every
WID 6-13 file keeps its 48 kHz EVM to 0.1 dB (-53.9 to -54.7 dB, 256QAM included), and every
file keeps probe quality 1.000 and re-encode agreement 1.0000.

```
python3 -I test/110d/score.py --rx build-110d/bin/m110d_rx --set <set> --resample 8000 --workdir <dir>
python3 -I test/110d/score.py --rx build-110d/bin/m110d_rx --set <set> --resample 8000 --workdir <dir> --stdin
```

## Streaming input

`m110d_rx --stream` reads a WAV stream on stdin and decodes every transmission in it. It
prints each one as soon as it is complete. The design is in `src/m110d/appd_stream.h`:

- **Input.** The WAV header is read once. A data length of 0 or 0xFFFFFFFF is read to EOF,
  any other length to that length. Samples are read in 0.1 s pieces. A rate that is not a
  multiple of 2400 Hz goes through `StreamResampler`. It gives exactly what the file-mode
  resampler gives on the whole feed: 0 difference and equal length at 8000, 11025 and
  44100 Hz, on 3 s of noise fed in pieces of 37 to 1500 samples (measured).
- **Search.** `AppDRx::detect` runs the file-mode preamble search on each new second plus
  0.5 s of overlap. A lock counts only where the preamble reads: a valid down-count and WID
  checksum. The single-symbol fixed shape also needs metric 0.7. Its 32 chips pass 0.5 on
  noise in every window: median 0.565 and maximum 0.647 over 267 windows of 30 dB-feed noise
  (measured). Between transmissions 3 s of audio is kept.
- **Decode.** From 1.5 s before the lock to the newest sample, `AppDRx::run`, the file decoder,
  is re-run as audio arrives. It runs every 0.5 s until the preamble has passed, then every
  max(1 s, 0.2 x segment). The preamble search is confined to the lock, and then to the
  preamble the last run read (`RxOptions::acq_lo`, `acq_hi`). A later transmission in the
  segment therefore cannot take the lock, and the search does not grow with the segment.
- **Complete.** A transmission is printed when the EOM decodes. Without an EOM it is printed
  once 1 s of input has followed the last probe or Walsh block the decoder used, where the
  decoder found the signal lost (`RxResult::end_by_input` false). A K=9 transmission is
  printed 1 s after its preamble. One that reaches `--max-message` seconds (default 120) is
  printed as decoded so far, with `stream_note=cut`. Anything still open is printed at EOF.
  Search resumes where the printed transmission ended.
- **Output.** Each transmission is the file-mode block, opened by `message=N` and closed by
  an empty line. `acq_time_s` is the time in the feed, and `stream_end_s` is where the decoded
  signal ended. stdout is flushed after each block.
- **Memory.** Between transmissions it is a few MB. During one it is about 40 bytes per
  internal-rate sample of the segment: the input, its copy to baseband and the mixer product.
  At 48 kHz that is 1.9 MB per second, so the 120 s cap bounds it near 230 MB.
- **File mode is unchanged.** It searches the whole input as before. The new `RxResult`
  fields are not printed.

```sh
# a WAV stream on stdin (lengths 0xFFFFFFFF), any rate from 6840 Hz
producer | build-110d/bin/m110d_rx --stream [--max-message S] [-v]

# the 60-file set joined with gaps, at real-time pace and as fast as it goes; and 1 h of noise
python3 -I test/110d/stream.py --rx build-110d/bin/m110d_rx --set <set> [--resample 8000 --workdir <dir>] [--pace 1]
python3 -I test/110d/stream.py --rx build-110d/bin/m110d_rx --set <set> --resample 8000 --workdir <dir> \
    --noise-snr 30 --duration 3600 --every 60
```

### Measured

The feed is the 60 files in README order, each followed by 0.5, 1, 2 or 3 s of silence in turn
(570 s in all). Each file keeps its own leading and trailing silence. The noise feed is 1 h of
white Gaussian noise at 30 dB SNR in 3 kHz against each file's active power. One file is
placed every 60 s, 12 s into the minute, cycling through the 60. "In order" means block N
carries file N's WID, interleaver and text (score.py's prefix rule), with no block missing or
extra. RSS is the receiver's own `VmHWM`, read from `/proc`.

| feed | rate | pace | in order, correct | extra | wall | peak RSS |
|---|---|---|---|---|---|---|
| 60 files with gaps | 48 kHz | as fast as read | 60/60 | 0 | 134 s | 42.8 MB |
| 60 files with gaps | 8 kHz | as fast as read | 60/60 | 0 | 140 s | 48.7 MB |
| 60 files with gaps | 8 kHz | real time | 60/60 | 0 | 572 s | 48.5 MB |
| 60 files, no gaps | 8 kHz | as fast as read | 60/60 | 0 | 101 s | 46.1 MB |
| 1 h noise, a file a minute | 8 kHz | as fast as read | 60/60 | 0 | 1476 s | 49.7 MB |

- **Memory over the hour** (RSS sampled every 6 min of feed): 4, 37, 37, 37, 37, 37, 37, 37,
  18 and 22 MB. It does not grow with the feed.
- **Noise.** Over the hour the detector searched 3279 windows that held no preamble. Their best
  metric, always the single-symbol shape, was at most 0.697. Of 60 detections, 60 read a
  valid preamble and none was dropped.
- **Speed.** The hour of 8 kHz feed took 1476 s under `nice -n 10`, with two other decoders
  running: 2.4 times faster than real time. On noise every window runs four searches,
  because the single-symbol shape is searched whenever the nine-symbol shape scores below
  0.7.
- **Latency** at real-time pace: each block came out between 0.4 s before and 3.5 s after
  the end of its file (mean 0.4 s). File end includes the file's trailing silence, which
  is why a block can come out before it. The long ones are the long segments, where the
  re-run interval is 0.2 x segment: file 3 (WID 0 LONG) at 3.5 s, file 59 (long preamble) at
  2.4 s, and files 2, 7, 11 and 55 at 1.7 s.
- The 1 h run used the build before the commit that only changed the usage text.

## Band-limited channel

The waveform occupies about 180-3420 Hz. A radio's SSB audio filter is narrower.
`m110d_chan --bandpass LO:HI[:N]` adds one as step 7 of the chain (`src/channel/appe_channel.h`),
after the noise, so it filters signal and noise alike. The SNR is still stated before it, in
3 kHz. Its edges are Butterworth high-pass and low-pass, order N each (default 8, the
classic 8-pole crystal filter). They are -3 dB at LO and HI, made by the bilinear transform
with pre-warped corners. The filter is minimum-phase, so its group delay rises toward both
edges, as an analogue filter's does. `m110d_chan --selftest` checks it: 300-2700 Hz is
-0.0003 dB at 1500 Hz, -3.01 dB at 300 and 2700 Hz, -48.2 dB at 150 Hz and -50.4 dB at
5400 Hz. A tone through the chain matches the design to 0.05 dB.

`channel.py --matrix band` runs each filter on its own and at 30 dB. A 30 dB row with no
filter is the reference. `channel.py --bandpass LO:HI` adds the filter to every condition of
a matrix.

**All 60 files, one seed** (`--matrix band --seeds 1 --files 1,...,60`, `feat/110d-stream`).
Text pass out of 60, and the files that fail:

| condition | pass | failing files |
|---|---|---|
| awgn @30, no filter | 60/60 | - |
| 300-2700 Hz | 56/60 | 48-51 (WID 12, all four interleavers) |
| 300-2700 Hz @30 | 55/60 | 46 (WID 11 medium), 48-51 (WID 12) |
| 300-3000 Hz | 59/60 | 49 (WID 12 short) |
| 300-3000 Hz @30 | 57/60 | 48, 49, 50 (WID 12 ultra-short, short, medium) |
| 300-3300 Hz | 60/60 | - |
| 300-3300 Hz @30 | 57/60 | 48, 49, 50 (WID 12) |
| 200-3000 Hz | 60/60 | - |
| 200-3000 Hz @30 | 60/60 | - |

**Which waveforms survive.** WID 0-10 survive every filter tried, clean and at 30 dB: all
of their files decode. WID 11 survives all but one cell: file 46 at 300-2700 Hz and 30 dB.
WID 12 (256QAM) is the one that fails. The low edge matters more than the high one: 200-3000 Hz passes
everything, 300-3300 Hz loses only WID 12 at 30 dB, and 300-2700 Hz loses all four WID 12
(256QAM) files even with no noise. At 300-2700 Hz the 256QAM EVM is -23.7 dB, against
-53.9 dB clean. It is -25 dB at 300-3000 and 300-3300 Hz, and -31 to -33 dB at 200-3000 Hz.
WID 11 (64QAM, 12000 bps) is at -21.6 dB at 300-2700 Hz. It decodes without noise, and
at 30 dB it loses file 46.

**Default matrix through the filter** (`--matrix default --seeds 3 --bandpass 300:2700`, and
the same with `300:3000`, on files 1/13/53/29/41: WID 0, 3, 13, 7 and 10, SHORT). Both give
104/110, the same cells as with no filter (compared cell for cell against master's
default run). The two failing cells are the same as without a filter: WID 0 at -6 dB, and WID 0
on ITU Poor. The default files are WID 0, 3, 13, 7 and 10, and none of them uses 256QAM.

Not measured: a linear-phase (FIR) radio filter, a passband ripple, other filter orders, or a
real radio's audio path.

## Limits of what was tested

- The interop test set itself is clean digital audio straight from the transmitter. Every
  file has a probe quality of 1.000 and a frequency offset estimate of 0.00 Hz (or -0.01 Hz on
  the continuous-PN files). Channel testing above measures noise, fading, multipath, frequency
  offset and clock offset on five SHORT files only.
- WID 1-13 are equalised (see "Equaliser"). WID 0 is not; it has a RAKE. On Poor it passes
  at 30 dB and mostly fails at the Table D-LXIV Poor SNR (see "Multipath fixes").
- Frequency acquisition covers +-112.5 Hz by design. Larger offsets were tried on one file at
  30 dB only.
- The WID 6-13 soft bits are max-log distances with no noise-variance estimate. On a clean
  set that costs nothing; its effect at low SNR was not measured.
- Acquisition searches the whole file (or, with `--stream`, each new second of the feed), on
  an sps/4 grid in nine frequency bins, then refines to the sample.
- 8 kHz input was measured on the clean set resampled from 48 kHz only. A radio audio filter
  was simulated (see "Band-limited channel"); no real radio's audio path was measured.

## Open questions

1. What the STD-AMB-001 transmitter sends in fixed symbol 8, where the continuous index runs
   past 255 (measured above; not chased).
2. On a multipath channel the preamble clock fit is off by tens of ppm (measured above). With a
   three-super-frame preamble the fit cannot tell clock error from a multipath-shifted peak.
   The equaliser absorbs it: ITU good WID 7 went from 3/10 to 10/10, and Poor with +100 ppm
   decodes (measured). The fit itself is unchanged.

## Proofs files for a report page

`score.py --proofs DIR` writes `DIR/t5.json` and `channel.py --proofs DIR` writes
`DIR/t6.json`. Each holds a title, a decoder label (`m110d_rx @<short commit>` by default,
or `--decoder-label`), a note (`--proofs-note`) and a list of items with a name, a mode in
plain words, a status (`pass`, `partial`, `fail`, `none`), the decoded text and a one-line
detail. `t5.json` has one item per file of the 60-file set, with trailing zero padding
summarised as `[+ N padding bytes]`. `t6.json` has one item per channel condition, summed
over the files and seeds run. A text field that holds a path or host name is refused: the
script exits 3 and writes nothing. The tables and exit status of both scripts are unchanged.

## Credits

No code was taken from another project. The read-only reference
milwave-rs [2] was read during this work. It holds no Appendix D preamble, frame structure,
interleaver or tail-biting code, so nothing from it is used here. Its `src/walsh.rs` is a
Walsh-16 correlator with no D.5.1.4 scrambler; the WID 0 decoder is written from the standard.
Its 16, 32 and 64QAM tables (`src/unified/constellation.rs`) do not match Tables D-VII to
D-IX (for example its 16QAM symbols 1 and 2 are swapped, and its 64QAM symbol 13 is (1, 0)
where the table gives (0.588429, -0.588429)), and it has no 256QAM table; the constellations
here were transcribed from the standard's page images instead.

## References

[1] Department of Defense, *Interoperability and Performance Standards for Data Modems*,
MIL-STD-188-110D, Appendix D. Distribution Statement A, approved for public release.
Available: https://everyspec.com/MIL-STD/MIL-STD-0100-0299/MIL-STD-188-110D_55856/
Filed copy: `docs/standards/MIL-STD-188-110D.pdf`.

[2] HeroesLament, *milwave-rs*, MIT OR Apache-2.0. https://github.com/HeroesLament/milwave-rs
