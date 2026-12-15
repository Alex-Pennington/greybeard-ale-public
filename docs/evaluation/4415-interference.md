# Stage 8 row 1.2 • 75L interference measurements

The worktree has no STANAG 4415 or AComP-4415 text. These tests use the
[secondary targets T4 and T5](../../third_party/m110-modem/docs/m110a-75bps.md#stanag-4415-secondary)
and [Stage 11, step 2](../integration-plan.md#stage-11-mil-std-188-110a-and-stanag-4415-at-75-bps-appliance-requirement).
110D §5.3.4 identifies the waveform. The interference criteria come from the
repo's secondary table.

SIR is wanted signal power divided by interference power in dB. Stage 11
and the modem's CTest use **−6 dB** for T4. The [proofs page source](../../tools/proofs_report.py)
says the other signal is 6 dB weaker, which corresponds to **+6 dB**.
Both cases use the same seeds.

## Receiver results, 2026-12-14

**T4 and T5 met the repository's criteria on each range.** All payloads
were exact, with EOM, success and zero false successes. The table gives
counts and two-sided 95% Clopper–Pearson bounds **per range**. The first
two ranges were used during diagnosis. The range starting at 325 was held
out until the receiver was fixed. These are synthetic tests under the
independent-bit assumption described below.

| Case | Seed ranges | Exact | Errors / bits | BER | 95% upper bound |
| --- | --- | ---: | ---: | ---: | ---: |
| T4, −6 dB | 125–148, 225–248, 325–348 | 24/24 | 0 / 86,400 | 0 | 4.26945e-5 |
| T5, −25 dB | 125–196, 225–296, 325–396 | 72/72 | 0 / 259,200 | 0 | 1.42317e-5 |

The +6 dB comparison was exact on 125–148 and 225–248 (0 errors in
86,400 bits each, upper bound 4.26945e-5). Noise-only controls were exact
on 125–126 and 225–226 (0 errors in 7,200 bits each, upper bound
5.12213e-4). The control checks exact recovery only.

### Incremental runs

Each cell gives **bit errors / exact messages / false successes**.
T4 uses 24 messages per column and T5 uses 72. Each row includes all
changes above it. The first row uses the earlier worker's per-seed logs
after the EOM fix. The remaining rows use Release builds on the same
c-8 compute host. Intermediate versions were evaluated with the same
acceptance criteria, including rejection of any false success.

| Receiver | T4 from 125 | T4 from 225 | T5 from 125 | T5 from 225 |
| --- | ---: | ---: | ---: | ---: |
| EOM fix | 1821 / 23 / 0 | 1798 / 23 / 0 | 45500 / 47 / 1 | 18060 / 56 / 0 |
| CLI acquisition and end detection | 1821 / 23 / 0 | 1798 / 23 / 0 | 22 / 64 / 1 | 42 / 62 / 0 |
| Coherent 75L retry | 0 / 24 / 0 | 0 / 24 / 0 | 21 / 69 / 2 | 46 / 66 / 4 |
| Five-bin power estimate | 0 / 24 / 0 | 0 / 24 / 0 | 0 / 71 / 0 | 16 / 68 / 3 |
| Shorter windows with Hann synthesis | 0 / 24 / 0 | 0 / 24 / 0 | 126 / 71 / 0 | 0 / 72 / 0 |
| Limit floor rises after interference | 0 / 24 / 0 | 0 / 24 / 0 | 0 / 72 / 0 | 0 / 72 / 0 |

### What limited recovery

The paths below are relative to the imported `pennington_m110a_demod`
tree at `third_party/m110-modem/`. Only receive code changed.

- **Message boundaries and acquisition** in `m110a_rx/main.cpp`.
  At T5 seed 127 the CLI stopped at 20.837 s on a pause in the interference.
  Replaying the full USB capture gave an EOM at bit 3,600. At 135 the raw
  window missed the preamble and excision recovered it with z = 88.9.
  The CLI now confirms acquisition on the interference-suppressed window
  and checks a 75 bps power drop against the quietest earlier block.
- **Stationary paths** in `src/m110a/m75_rx.h`. At T4 seed 127 the
  preferred RAKE decode had lower coded-bit disagreement (0.00202)
  than the other profile (0.01437) but lacked its EOM. Choosing by EOM
  alone still failed at 229, where both profiles missed it. Coherent
  detection at half a symbol offset reduced disagreement there from
  0.09315 to 0.02589 and recovered the EOM. A 75L retry uses the
  data-independent sum of the four Walsh correlations to estimate
  carrier phase and frequency per block, then projects the correlations
  onto that phase at fixed candidate timings. A replacement must have
  an EOM and pass the existing quality checks.
- **Residual speech** in `src/m110a/m75_excise.h`. Isolated low bins
  in a speech band admitted interference. Averaging power over the Hann
  main lobe reduced seed 127's worst-block disagreement from 0.1417 to
  0.1139 in replay. The longer windows still gave false successes on
  the second range. Shortening the transform from 8,192 to 4,096 points
  at 48 kHz and tapering synthesis as well as analysis tracked changing
  speech better. Four overlapping squared Hann windows sum to 3/2,
  hence the 2/3 normalization. This also shortened the floor estimate.
  At 144 the estimated power rose from about 5 to 130 during speech,
  masking further interference. After the first hit we limit the floor
  to four times the recent median power. That recovered 144 without
  changing the initial detection threshold.

### Runtime and regression checks

On the DigitalOcean c-8 (Ubuntu 24.04.5, GCC 13.3, Release), GNU time
measured `m110a_rx` only. Each pair used the same CF32 input, first
with the EOM baseline and then with the revised receiver. Seeds 125–128
and 225–228 averaged 60.01 s of audio per case. The baseline sometimes
stopped early. CPU seconds include user and system time. Real-time factor
is elapsed time divided by audio duration.

| Case | CPU s/message before → after | Wall s/message before → after | Real-time factor before → after | Worst final factor |
| --- | ---: | ---: | ---: | ---: |
| T4 | 23.28 → 27.86 | 23.49 → 28.13 | 0.391 → 0.469 | 0.520 |
| T5 | 19.12 → 26.66 | 19.19 → 26.76 | 0.320 → 0.446 | 0.485 |

This demonstrates real-time throughput on the compute host. Station PC
timing was outside the compute-only run. The RX and TX suites passed
15/15 each, LAN passed 6/6 including `appa_lan_75`, and `test_m75` passed.

## Results after the EOM fix

The 75 bps receiver now requires the end marker as well as the existing
quality checks. The [modem's framing table](../../third_party/m110-modem/docs/m110a-75bps.md#what-the-standard-says-read)
uses MIL-STD-188-110D §5.3.2.3.1 for the 110A waveform's EOM
(`4B65A5B2`, most significant bit first) and §5.3.2.3.2 for the flush.
The receiver still uses the same exact and flush-assisted EOM searches.
The CLI retains partial bytes for scoring and reports failure. The live
modem's low-quality override cannot accept a missing EOM.

Rerun on 0083f816 with the EOM fix, using the same toolchain and seeds.

| Case | Seeds | Errors / bits | BER | 95% interval (independent bits) | Exact | False successes | Result |
| --- | --- | ---: | ---: | --- | ---: | ---: | --- |
| T4, co-channel −6 dB | 125–148 | 1,821 / 86,400 | 0.0210764 | 0.0201289–0.0220562 | 23/24 | 0 | Not met |
| T5, synthetic voice −25 dB | 125–196 | 45,500 / 259,200 | 0.175540 | 0.174077–0.177010 | 47/72 | 1 | Not met |
| Co-channel +6 dB, proofs wording | 125–148 | 0 / 86,400 | 0 | 0–4.26945e-5 | 24/24 | 0 | Met on this run |
| Noise-only control | 125–126 | 0 / 7,200 | 0 | 0–5.12213e-4 | 2/2 | 0 | Exact |

### T4 loss

Seed 127 accounts for all 1,821 errors. The CLI found a preamble and
returned 494 bytes without EOM. The first 450 bytes differ from the
wanted message in 1,821 bits. The scorer ignores the 44 extra bytes.
The CLI previously accepted this decode and now rejects it. The 89-byte
prefix at seed 127 occurred under T5.

### T5 losses

Each count below is **per seed**. A 75L block carries 360 information
bits (45 bytes). Without EOM, the [decoder](../../third_party/m110-modem/src/m110a/m75_rx.h)
keeps whole blocks, drops six trailing bits and reports only whole bytes.
Thus a prefix of `45 × n − 1` bytes represents n retained blocks.
The missing block counts compare that output with ten payload blocks.
They do not establish why the receiver stopped.

| Seeds | Bytes | Errors | Observed loss |
| --- | ---: | ---: | --- |
| 135, 144, 170 | 0 | 3,600 | Acquisition failed, CLI found zero preambles |
| 167 | 0 | 3,600 | Preamble found, zero whole blocks recovered |
| 148, 196 | 44 | 3,248 | 9 blocks missing, no EOM |
| 127, 133, 147, 160 | 89 | 2,888 | 8 blocks missing, no EOM |
| 128, 149 | 134 | 2,528 | 7 blocks missing, no EOM |
| 174 | 179 | 2,168 | 6 blocks missing, no EOM |
| 158 | 224 | 1,808 | 5 blocks missing, no EOM |
| 171 | 224 | 1,811 | 5 blocks missing plus 3 bit errors, no EOM |
| 176, 181 | 359 | 728 | 2 blocks missing, no EOM |
| 140, 194 | 404 | 368 | 1 block missing, no EOM |
| 145, 195 | 449 | 8 | Last byte missing, no EOM |
| 192 | 450 | 1 | EOM found, one wrong bit, accepted |
| 131, 161, 169 | 450 | 0 | Exact payload and EOM, rejected by the reliability check |

All reported prefixes matched the transmitted bytes except at seed 171.
Seed 192 was the only remaining false success. The three zero-error
rejections explain the difference between 22 seeds with scored errors
and 25 without exact recovery.

## Results before the EOM fix

Measured on base f3cc62fd with the test changes here, GCC 13.3, Python
3.12.3, NumPy 1.26.4 and SciPy 1.11.4. Both secondary targets remain open.
The full tests run separately from the gate. T4 and T5 are expected failures.

| Case | Seeds | Errors / bits | BER | 95% interval (independent bits) | Exact | False successes | Result |
| --- | --- | ---: | ---: | --- | ---: | ---: | --- |
| T4, co-channel −6 dB | 125–148 | 1,821 / 86,400 | 0.0210764 | 0.0201289–0.0220562 | 23/24 | 1 | Not met |
| T5, synthetic voice −25 dB | 125–196 | 45,500 / 259,200 | 0.175540 | 0.174077–0.177010 | 47/72 | 16 | Not met |
| Co-channel +6 dB, proofs wording | 125–148 | 0 / 86,400 | 0 | 0–4.26945e-5 | 24/24 | 0 | Met on this run |
| Noise-only control | 125–126 | 0 / 7,200 | 0 | 0–5.12213e-4 | 2/2 | 0 | Exact |

All T4 errors occurred on seed 127. T5 had payload errors or missing
bytes on 22 messages. For example, at seed 127 the CLI reported success
with no end marker and only 89 bytes. All 2,888 errors there came from
the 361 missing bytes. A separate in-process check at the same seed
reported nine errors and an end marker. The paths and payloads differ,
so this comparison does not isolate a cause.

## Reproduction

Run the cases separately from the repo root with a writable TMPDIR.
The tests return 1 on a missed bound or a false success. The two-message
control checks exact recovery with noise alone. The historical `eom`
check expects both seed 127 decodes to fail without EOM and checks the
old T5 prefix. Run that check only on the EOM baseline. The revised
receiver recovers both messages, so the old failure fixture is obsolete.

```sh
cmake -S third_party/m110-modem -B "$TMPDIR/m110" -DCMAKE_BUILD_TYPE=Release
cmake --build "$TMPDIR/m110" --target m110a_tx m110a_rx m75_ber --parallel 8
# Historical baseline only: python3 -I tools/measure_4415.py "$TMPDIR/m110/bin" eom
python3 -I tools/measure_4415.py "$TMPDIR/m110/bin" control
python3 -I tools/measure_4415.py "$TMPDIR/m110/bin" T4 --jobs 8
python3 -I tools/measure_4415.py "$TMPDIR/m110/bin" T5 --jobs 8
python3 -I tools/measure_4415.py "$TMPDIR/m110/bin" plus6 --jobs 8
```

For the extra ranges, the scratch driver used the same
`measure_4415.trial` and `TRIALS` values with different starting seeds.
The following runs the same cases sequentially. Apply the same
Clopper–Pearson calculation as in the tool to each range separately.

```sh
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python3 -I - "$TMPDIR/m110/bin" <<'PY'
from pathlib import Path
import sys
sys.path.insert(0, 'tools')
import measure_4415 as m

for start, cases in [(225, m.TRIALS), (325, ('T4', 'T5'))]:
    for case in cases:
        seeds = range(start, start + m.TRIALS[case])
        rows = [m.trial(Path(sys.argv[1]).resolve(), case, seed) for seed in seeds]
        errors, exact, false_ok = map(sum, zip(*rows))
        bits = len(rows) * m.BITS
        hi = m.beta.ppf(.975, errors + 1, bits - errors) if errors < bits else 1
        print(case, start, errors, bits, exact, false_ok, hi)
        assert (exact == len(rows) if case == 'control' else hi < 1e-4 and not false_ok)
PY
```

## Method

- Each message has 450 bytes (3,600 bits) starting with `DE AAM402 `.
  Python's seeded random generator supplies the remaining bytes.
  The Release build of `m110a_tx` sends 75L (75 bps, 4.8 s interleaver)
  to 48 kHz PCM16. The test uses files only.
- `m75_ber --mix-f32` takes the unpadded TX waveform. It retains the
  existing seeded lead (0.5–2.5 s), one-second tail and Appendix E AWGN
  at +10 dB SNR in 3 kHz, with no fading or multipath. It scales interference
  by whole-capture mean power relative to active signal power.
- T4 uses a second 75L payload, starting the capture 0–5 s after the
  interfering preamble, with carrier offset within ±3 Hz. T5 uses the
  existing synthetic SSB voice model at −25 dB SIR. Voiced syllables use
  gliding harmonics and three formants. Unvoiced syllables use resonant
  noise. The model includes gaps and phrase pauses. No recordings are used.
- A Hilbert transform supplies 48 kHz complex USB input at zero dial offset
  to `m110a_rx --mode 75L`. This exercises the CLI acquisition and USB filter.
  Payload generation, PCM quantization and the receive front end differ
  from the historical in-process BER sweep.
- Score the first reported message. Count each missing byte as eight errors
  and compare delivered payload bits even if the receiver withheld success.
  Exact recovery also requires success, EOM, the correct mode and length.
  A false success means a successful decode with payload bit errors.
- The repo's criterion is BER below 1e-4. Require the upper endpoint of the
  two-sided 95% Clopper–Pearson interval below 1e-4. This assumes independent
  bits. Bursts and whole-message losses can make this interval too narrow.
  With zero errors, 24 messages give an upper endpoint of 4.27e-5.
  The voice run uses 72 messages because the historical estimate was near
  the threshold. Seed ranges are fixed before scoring.
