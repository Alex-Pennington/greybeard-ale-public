# M4: measuring the terminal PC

M4 in `docs/terminal-plan.md` section 7 is one command, `scripts/m4_measure.sh`. This page says
what it measures, how to run it on the HP, and the baseline it gave on munin. Labels:
**measured** (a command was run), **read** (from a file), **Inference**. No frequencies appear
here: the test plan uses made-up tuning, and no report carries a frequency.

## What the command does

| Step | What | Where |
|---|---|---|
| Build | `ale-scan` and `ale-engine`, then `m110a_rx`, `m110a_tx` and `m110d_rx` from this repo's `third_party/m110-modem`, built out of tree in `local/m4/modem-build`. The [phoenix-wwv](https://github.com/Alex-Pennington/phoenix-wwv) clone defaults to `~/phoenix-wwv` (override with `--wwv-src DIR`). If the default clone is absent, munin fetches the pin from saga over SSH into `local/m4/phoenix-wwv`. | the build host (munin) |
| Data | T5 through `tools/fetch_testdata.py --sets T5`, with `--via saga` on munin | the build host |
| Bundle | `tools/m4_measure.py prepare` writes `local/m4/bundle`. It holds the five programs, the scan plan, a 6 s ALE I/Q segment (`tests/make_iq.py`), a 10 s 110A 1200H signal as cf32 I/Q, and T5 `28_WID07_4800bps_8PSK_USHORT.wav` | the build host |
| Facts | `lscpu`, giving i7-9700, i7-9700T or other; the codecs in `/proc/asound/card*/codec#*`; `aplay -l`; USB audio-class devices from sysfs | the machine measured |
| Chain | everything at once, for `--secs` (default 30). ALE: `ale-scan --replay --replay-realtime` into `ale-engine` on 127.0.0.1, with the engine's default full search (0, ±125 … ±500 Hz). 110A: `m110a_rx` decodes the signal back to back, at most one signal-second per wall-second. 110D: `m110d_rx` on the T5 file, paced the same way. | the machine measured |
| CPU | each program's rusage (user + system, all threads). The chain's share is its CPU-seconds over wall-seconds × logical CPUs. **Pass: 50 % or less, the replay keeps the radio's pace, and every part decodes.** The machine's other load comes from `/proc/stat` and is reported as the run's conditions. | the machine measured |
| WWV | M4 builds `wwv_live` from the phoenix-wwv commit Gangleri runs, pinned in `scripts/m4_measure.sh` and recorded in `SOURCE_COMMIT` and the report. `ale-scan --wwv-live` feeds a three-second synthetic replay to `wwv_live` before regular scanning. PASS means the block completed with a clean exit. The test measures load without requiring clock lock. The scanner's CPU includes its child's usage once through `wait4` (the scanner's contribution to `RUSAGE_CHILDREN`). phoenix-wwv is Alex's own code, GPLv3 (Alex, 2026-12-14: "i wrote phoenix-wwv its gplv3 lol") | the machine measured |
| Noise | `tools/iq_floor.py` takes two raw CS16 captures, PC off and PC on, and computes the floor of one quiet channel and the verdict. Nothing is typed in. Without the captures the step is NOT MEASURED and the procedure is printed. | the build host (needs numpy) |
| Report | `m4-report.json` and `m4-report.txt` in `local/m4/reports/<host>-<UTC>/`, plus the summary on stdout. The result is PASS, FAIL, or INCOMPLETE (the measured steps pass, and WWV or noise was not measured). Exit 1 only on FAIL. | the build host |

The plan's shape is 21 channels in 4 windows (`docs/improvement-plan.md:35`, **read**), at
8 MS/s with a 7000 kHz bandwidth and a 2 s dwell (the `tools/qrg_plan.py:102-104` defaults,
**read**). The live plan file holds CUI frequencies and is not in the repo, so its split per
window is **not determinable** here. The synthetic plan uses 6, 5, 5 and 5 channels
(**Inference**). `--plan FILE` runs a real plan instead, and only its counts reach the report.

The 110A and 110D rows model one continuous stream of each mode, decoded as it arrives. That is
the worst case of a capture closing every few seconds. The live verdict path also runs Python
(`tools/modem_verdict.py`, `tools/m110a_check.py`) around the modems, and that Python is not
counted (**Inference**: small next to the decode).

## On the HP

```
scripts/m4_measure.sh --via saga --host HP          # from munin, once the HP answers ssh
```

- **Needs on the HP:** ssh with key login (BatchMode), python3, and glibc 2.39 or newer. The
  programs are built on munin, under Ubuntu 24.04. The HP ships with Windows 11 (section 4), so
  it needs a Linux boot for M4. Which boot that is gets decided with M5's image, and is **not
  determinable** here.
- **The ssh guard:** HP must be on `~/.claude/ssh-allowlist.txt` before a session can run this.
  The guard refused this worker's check of the `--host` path over ssh to munin itself, so
  **the `--host` path has not been run.** Its copy and run steps are plain `rsync` and `ssh`
  (`scripts/m4_measure.sh`, step 4).
- **The USB audio interface** for the transceiver shows up in the report's USB audio line once
  it is plugged in. Choosing it is engineering, done at M4 (section 7).
- **The noise step, which needs hands:**
  1. Coordinator step: book a window with the scanner's owner on Gangleri. ale-scan holds the
     RSP2 while it runs, and the capture needs the RSP2 to itself.
  2. Put the HP beside the RSP2 where it will live. Use the same antenna and band for both
     captures, and pick a quiet channel.
  3. With the HP off at the wall, record at least 60 s of raw CS16 I/Q from the RSP2. Fix the
     gains, with no AGC. Keep `PREFIX.json` (`rate_readback`, `tuner_hz_readback`) beside the
     capture.
  4. With the HP on and running the chain load, record again with the same settings.
  5. `scripts/m4_measure.sh --report-only REPORT --noise-off OFF.cs16 --noise-on ON.cs16 --noise-dial-hz HZ`.
     The dial is read from the command line and never printed.
- **The gap: no raw I/Q recorder for the RSP2 in this repo.** (**read**)
  - The plan's `record` directive (`src/ale_scan.cpp:130-137`) records through the engine's
    DataCapture (`src/ale_engine.cpp:290`). That writes 8 kHz channel audio as WAV
    (`src/data_capture.h:4`), after the channel's slow AGC (`src/channelizer.h:278`). That
    audio carries no absolute level.
  - ale-scan writes CS16 in one place only: the decimated 500 kS/s WWV feed piped to
    `--wwv-live`, during WWV blocks (`src/ale_scan.cpp:1396`).
  - The raw CS16 writer the estate uses is phoenix-wwv's `rsp2_stream.py --record`
    (`scripts/ale_rsp2_live.sh:55`; the sidecar keys are read by the modem repo's
    `m110a_rx/main.cpp:461-469`). It is not on munin.
- **The noise verdict rule** is `tools/iq_floor.py`'s reading of "no worse than" (section 7,
  M4). Each capture is cut into 8 segments. The floor is the median of the in-channel FFT bins,
  corrected to the mean for white noise. It passes when the rise is no more than twice the
  standard error of the difference. `--noise-max-rise-db` sets a fixed limit instead.

## Baseline on munin, 2026-11-23 (measured)

**Conditions:**
- Host and build: munin, i7-9700, 8 logical CPUs, turbo off (`no_turbo=1`), 3.0 GHz max.
  greybeard-ale `e469aca`, modem `6014ff1`, a Release build.
- Plan: synthetic, live shape, 30 s of replay per run, run at `nice -n 10` inside a
  `systemd-run --user --scope -p MemoryMax=8G`.
- **Noisy baseline:** the other load was 2.5 to 3.6 cores during the runs. That includes munin's
  own live `ale-engine` (about 2 cores, per the brief; this worker did not read it) and the
  Claude sessions sharing the box. The 1-minute load average went from 8.0 to 12.5 across the
  runs, and part of that rise is the runs themselves.

| Run (UTC) | Pace | ale-scan | ale-engine (words) | 110A | 110D | Chain, cores | Chain, % of munin | Other load, cores |
|---|---|---|---|---|---|---|---|---|
| 11:27:21 | 1.078 | 0.36 | 2.45 (43) | 0.46 | 0.09 | 3.36 | **42.0 %** | 3.58 |
| 11:27:58 | 1.001 | 0.40 | 2.49 (47) | 0.48 | 0.09 | 3.46 | **43.2 %** | 2.58 |
| 11:28:30 | 1.001 | 0.42 | 2.50 (48) | 0.47 | 0.09 | 3.48 | **43.5 %** | 2.47 |

- **Per signal:**
  - 110A decodes 5.6 to 6.3 s of compute per 12.8 s signal, 3 of 3 runs each time.
  - 110D: 0.39 to 0.43 s per 4.04 s burst, with every run decoded.
- **Result:** every run gives **CPU PASS** and **M4: INCOMPLETE**, because WWV is not run and the
  noise floor is not measured.
- **The first run's pace of 1.078 is inside the 1.10 slack, and the cause is not found.** The
  other two ran at 1.001.

**Reading it** (**Inference**):
- **ALE:** the chain without WWV is about 3.4 munin cores, and ALE (scan plus engine) is about
  2.9 of that. Section 3 puts ALE decode at 1.9 to 2.2 units and the front end at 0.40, so this
  is in the same range.
- **110A:** it measures 0.47 cores against section 3's 0.38. The pacing differs: here it is a
  continuous stream, decoded beside a loaded box.
- **110D:** at 0.09 cores, it measures far under section 3's "about 0.4", which was an estimate
  with no transmitter. T5's ultra-short 8PSK burst is one waveform, and a long interleaver may
  cost more.
- **WWV:** adding section 3's 0.38 units would give about 3.85 cores, about 48 % of munin.
- **On the HP:** the HP's i7-9700 runs with turbo, and munin's does not, so the HP is expected to
  come in under munin's share. Only the HP run settles it.

## Har, 2026-11-29 (measured)

**Conditions:**
- Host: har, an HP EliteDesk 800 G5 Mini, Linux Mint 22.3, glibc 2.39, Python 3.12.3. i7-9700, 8
  logical CPUs, turbo on (`no_turbo=0`), 4.7 GHz max. Audio codecs Conexant CX20632 and Intel
  Kabylake HDMI. No USB audio interface plugged in.
- Build: greybeard-ale `8d2df96`, modem `c1ee4ca` (the pin in `tests/baseline.json` today; the
  munin baseline used `6014ff1`), a Release build.
- **Route:** the build ran on saga (Ubuntu 24.04, glibc 2.39), because saga's `known_hosts` has no
  entry for the bare name `munin` (it holds munin's key under other names), so `ssh munin` from
  saga fails host key verification. The bundle went to har with `scripts/m4_measure.sh --host har`,
  which copies it to `~/m4-measure` over key login. No change to har's keys or any allowlist.
- **The ale-scan build was replay-only**, as munin's was. saga has the SDRplay API client library
  in `/usr/local`, so a default build there links `libsdrplay_api.so.3`, which har lacks. The
  build was configured with that library ignored (`-DSDRPLAY_API_LIB=...-NOTFOUND
  -DSDRPLAY_API_INC=...-NOTFOUND -DCMAKE_IGNORE_PATH=/usr/local/lib;/usr/local/include`).
- Plan: synthetic, live shape (6, 5, 5, 5 channels), 30 s of replay, 8 MS/s, dwell 2 s, ALE full
  search. Run at `nice -n 10` on saga's side only (the measuring ran on har without nice).
- **Quiet box:** other load 0.0 cores, load average before the run 0.03. Nothing else ran on har.
- **Failed first run:** the first run used saga's default build, whose `ale-scan` exited at load
  on the missing `libsdrplay_api.so.3`. It reported 0 ALE words, 0.0 s wall and CPU FAIL. That
  FAIL is the build's, not har's. Its output is kept in `local/m4/reports/har-run1`. Its 110A and
  110D parts ran and decoded (5.28 s per signal, 0.21 s per burst).

| Run | Pace | ale-scan | ale-engine (words) | 110A | 110D | Chain, cores | Chain, % of har | Other load, cores |
|---|---|---|---|---|---|---|---|---|
| har-run2 | 1.001 | 0.42 | 1.99 (48) | 0.53 | 0.06 | 3.00 | **37.5 %** | 0.0 |

- **Per signal:**
  - 110A: 5.47 s of compute per 12.8 s signal, 3 of 3 decoded.
  - 110D: 0.23 s per 4.04 s burst, 8 of 8 decoded.
- **Result:** **CPU PASS** and **M4: INCOMPLETE**, because WWV is not run and the noise floor is
  not measured. One passing run only: the single run is the whole sample.
- **Against munin** (42.0 to 43.5 %, three runs): har's share is 37.5 %, and its chain is 3.00
  cores against munin's 3.36 to 3.48. Pace is the same as munin's two steady runs (1.001), and
  the ALE word count (48) sits in munin's 43 to 48.

**Reading it** (**Inference**):
- The drop from munin comes mostly from ale-engine: 1.99 cores against 2.45 to 2.50. That fits
  har's turbo being on and munin's off, and har's box being quiet, but one run cannot separate
  the two causes.
- The 110A step costs about the same per signal as on munin (5.47 s against 5.6 to 6.3 s). 110D
  is 0.23 s against 0.39 to 0.43 s.
- With section 3's WWV 0.38 units added, the chain would be about 3.4 cores, about 42 % of har.
  That figure is an estimate, not a measurement.
- The result is a pass with room. It does not say how the chain behaves on har with the USB audio
  interface plugged in, or in the live engine's own conditions.

## What the HP run still needs

- the HP on the network, booted into Linux, on the ssh allowlist, with key login;
- the USB audio interface for the transceiver, plugged in before the run;
- the noise captures: the coordinator books the window on Gangleri, and someone with hands at
  the RSP2 records PC off and PC on with a raw-I/Q recorder (see the gap above);
- a fresh run on Har with a bundle rebuilt from the pinned phoenix-wwv repo commit to measure the chain including WWV.

## References

[1] A. Pennington, *greybeard-ale*, GPL-3.0-or-later, saga:/opt/repos/greybeard-ale.git (mirror github.com/Alex-Pennington/greybeard-ale).
[2] A. Pennington / Phoenix Nest LLC, *pennington_m110a_demod*, GPL-3.0, https://github.com/Alex-Pennington/pennington_m110a_demod.
