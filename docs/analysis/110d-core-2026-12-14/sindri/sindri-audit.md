# Audit: 110D Appendix D impairment testing, the "sindri" work, and the standard

Scope: read-only. Worktree `110d-an-sindri`, detached at saga/main `1fe719bc` (2026-12-14). Nothing was built or run.
Standard pages cited by printed page number (PDF page = printed + 5). Pages 143-146 and 241 and 252 of the standard are
image-only in the PDF; pdftotext returns nothing for them. I read them as rendered images.

## 0. Finding that changes the question

"Sindri" names three different things in the sources. They must not be merged.

1. **The Sindri DSP-research agent** (a Codex session, author name `Sindri`). Branch `origin/sindri/dsp-research`, 321
   commits, all on 2026-11-30 (12:16-18:35 UTC), cut from `8e50bab3`. Tip `c62c515a`, "Preserve Sindri research at
   controlled suspension". The suspension was at 84% weekly usage (`docs/dsp-research/HANDOFF.md` on that branch).
   **This branch is NOT an ancestor of saga/main** (`git merge-base --is-ancestor` false; 321 commits ahead). It is NOT on
   the saga remote (`git ls-remote saga` lists no sindri ref). It exists only on the GitHub origin
   (`git ls-remote origin refs/heads/sindri/dsp-research` = `c62c515a`). This is the impairment testing Alex means, and
   it is not merged. Only one thing of it reached main: `wid0_ber_fixture.cpp` line 2, "adapted from Sindri's
   wid0_bench.cpp" (landed in `cce72b99`).
2. **The sindri DigitalOcean droplet** of #151, 2026-12-09. It ran the two-way interop set only (no channel
   impairment). Destroyed at the landing (#151 comment, 2026-12-09). `do-compute servers` lists no server named
   sindri (parked: alpha-app, item8-dryrun, item8-dryrun-b, modembench, scopeprobe).
3. **The #23 / T6 work** (Tyr workers and Codex, 2026-11-28 to 2026-12-09). This is the channel matrix and the Long-
   interleaver BER runs that are in saga/main's `110d-appd.md`. Not called sindri anywhere.

Inference (not stated in any source): the Sindri research host and the #151 droplet may be one machine. Sindri's
HANDOFF names a "DO-Premium-Intel" 8-vCPU host with `/home/sindri/...` paths; #151 and `110d-appd-tx.md` name "a
DigitalOcean droplet (8 vCPU, Ubuntu 24.04)". NOT DETERMINABLE from the sources.

## A. What each campaign ran

### A1. Sindri DSP research, 2026-11-30 (branch `origin/sindri/dsp-research`)

Source: that branch's `docs/dsp-research/{MISSION,README,RESULTS,HANDOFF,STATE}.md` (read with `git show`), copied to
`local/analysis-110d/sx/`. Ran by the Sindri Codex session (RECOVERY.md calls the successor "a replacement Codex
session"). Baseline receiver `8e50bab3`, which is before the #23 fix (README: "WID 0 Poor at -1 dB remained 7/20").

Scope was the 110A/110B/110D 3 kHz modem. For 110D Appendix D every study is **WID 0 only**, offline, on a
self-generated fixture (`wid0_bench.cpp`) that shares the receiver's tables, so it cannot find a shared misreading of
the standard (RESULTS.md, "110D Appendix D WID 0 RAKE threshold"). The pass criterion is an exact decoded prefix with
EOM, not BER. RESULTS.md says "the different fixture and exact-packet endpoint prevent a compliance claim".

| Study | Conditions | Counts | Result | Source |
|---|---|---|---|---|
| Baseline receiver false alarms | 120 s seeded Gaussian noise, 8 kHz, 300-2700 Hz | 0 messages | 95% upper rate 89.9/h; too short to characterise | README.md, Baseline |
| Appendix E simulator selftest | `m110d_chan --selftest` | 18 rows | all pass | README.md, Baseline |
| Factor 4 vs 2 vs 8, WID 0 SHORT, 12 bytes, 3 SF | clean, AWGN -6/-9 dB; Poor -3/-1/+1 dB | 16 pairs per cell | -3 dB Poor exact 10 -> 16 (factor 2) | RESULTS.md |
| Same, fresh seeds 1200001-1200064 | Poor -3, Poor -1, AWGN -9 | 64 per cell | Poor -3: 37 -> 44 (7 rescues, 0 losses, p 0.016); Poor -1: 54 -> 56; AWGN -9: 44 -> 44 | RESULTS.md |
| LONG interleaver, 20 SF, 60 bytes, seeds from 1500001 | AWGN -6; Poor -1; Poor -3 | 16, 32, 32 | 15/16 -> 15/16; 32/32 -> 32/32; 31/32 -> 32/32 | RESULTS.md, "WID 0 transfer to long interleaving" |
| Filtered Moderate (300-2700 Hz, 1 ms, 0.5 Hz) confirmation | factor 4 vs 2 | 432 fresh pairs | 55 more exact prefixes, 0 losses; 50% crossing -1.43 -> -3.69 dB (est. gain 2.26 dB, CI 0.97-3.56) | HANDOFF.md |
| Independent Poor vectors (3 files) | factor 4 vs 2 | 48 | compound endpoint 32 -> 41 | HANDOFF.md |
| Full payloads at Moderate -3 dB | SHORT 12 trials, LONG 2 blocks | 12 | SHORT 5 -> 8; LONG 8 -> 9; one new wrong EOM | HANDOFF.md |
| Oscillator transfer | filtered Moderate -3 dB; 0, +75 Hz/+20 ppm, -75 Hz/-20 ppm | 72 pairs (24 per cell) | exact 14->16, 10->12, 11->11; wrong-EOM reports rose 4->7, 3->6, 2->4 | HANDOFF.md; `results/recording-appd-wid0-oscillator.jsonl` |
| Soft weighting, notch, confidence/margin gates | various | 72 pairs and others | weighting no benefit at factor 2; gates rejected 9/9 wrong but a high-agreement wrong report passed | HANDOFF.md |
| On-air replay of a notch detector | 74 cuts, five sessions | 12 and 3 activations | no EOM gain | HANDOFF.md |

Disposition (HANDOFF.md): "No production defaults were promoted". Factor 2 stays opt-in. Nothing of this changed
`m110d_rx` in saga/main. The branch changes `src/m110d/appd_rx.h` (+107) and `appd_walsh.h` (+23) as opt-in research
code (`git diff --stat saga/main...origin/sindri/dsp-research`).

Also in the Sindri branch, not 110D: 110B Appendix C (posterior-mean feedback, interpolation, busy acquisition), 110A
75S/600S (RAKE weights, NLMS step size, survivor ring), 110A streaming acquisition. Out of scope of this audit.

Not run by Sindri (its own list, HANDOFF.md "Empirical validation and open limitations"): no independent complete WID
0 vectors; no WID other than 0; no Long-interleaver BER measurement to the standard's duration; "full-file original
replay exceeded 3.5 GB RSS on a long cut and was stopped".

### A2. #151 two-way interop on the "sindri" droplet, 2026-12-09

Source: #151 comment 2026-12-09; `third_party/m110-modem/docs/110d-appd-tx.md` "The two-way interop run" and
"Measured"; merge `5926d93d`. Ran by Tyr's workers. DO droplet 8 vCPU, `--jobs 8`, 42 s, exit 0.

| Part | Conditions | Result |
|---|---|---|
| tx -> rx | every WID 0-13, every interleaver (55) plus 5 variants = 60 cases, 48000 Hz and 8000 Hz, ~100-char message each | 60/60 and 60/60 |
| set | the 60 outside recordings through our rx | 60/60 |
| match | our tx remakes each recording; waveform correlation >= 0.98 | 60/60, min 0.9896 (file 56), median 1.0000 |

No channel, no noise, no offsets. This is interoperability, not performance.

### A3. T6 channel matrix, 2026-11-28 (merged)

Source: `PROGRESS.md:3492-3519`; `110d-appd.md` "Multipath fixes (T6)" and "Channel matrix as it stands". Ran by a
worker for `tyr-ale-orchestrator-1128-0959` on the DO host `modembench` (c-4), fresh builds, base `dd4b58a`.
Every file is a SHORT-interleaver burst of ~100 characters, 3-super-frame preamble. A cell is passes/seeds of one
decode. Not a BER (110d-appd.md:733-746 says so).

| Matrix | Conditions | Files (WID) | Seeds | Final score |
|---|---|---|---|---|
| default | clean; AWGN D-LXIV+0/+6/+12; +10 and -30 Hz; +100 ppm; Poor @30 | 1,13,53,29,41 (WID 0,3,13,7,10) | 3 | 110/110 |
| awgn | D-LXIV -9 ... +20 dB | same five; also every WID 1-13 SHORT file (140 cells) | 3 / 10 | 121/150 (five files) |
| foff | +-2, 5, 10, 20, 30, 35, 40, 75 Hz @30 | five | 3 | 240/240 |
| drift | 0.5, 1, 2, +-3.5 Hz/s; D.6.5 triangle at 30 and 24 dB | five | 3 | 105/105 |
| ppm | +-10 ... 500 ppm; 10 and 100 ppm/s drift | five | 3 | 270/270 |
| static | the three Table D-LXV channels at 50 dB, each on every file | five | 3 | 36/45 |
| fading | good, moderate, Poor @30; Poor at D-LXIV Poor and +10; Poor noiseless; D.6.4 +-75 Hz @30 | five | 10 | 389/400 |
| fading held out | same | five | 11-30 | 769/800 |
| band | radio audio filters 300-2700 etc., 60 files, 1 seed | 60 | 1 | 56/60 at 300-2700 Hz |

Pre-T6 counts were 367/400 and 623/800 (110d-appd.md:21-24). WID 0 Poor @ -1 dB (Table value) was 2/10 and 7/20
(issue #23 body, created 2026-11-28).

### A4. #23 Codex work, 2026-12-03 to 2026-12-09 (landed as `cce72b99`, `3ec0e066`, `685656eb`)

Source: `110d-appd.md` sections "WID 1 long-interleaver BER smoke test" to "WID 0 on ITU Poor (#23)" (lines 575-863);
#23 comment 2026-12-05 (Tyr, branch held); #23 comment 2026-12-09 (landed in item 9 batch 1, f9f9633d). Author in git is
Alex Pennington for all (Codex commits as the user); the trailer is "Claude Opus 5.5". The host that ran the 5-hour
runs is NOT DETERMINABLE. The doc says one 5 h file needs ~34 GB to decode "here" (line 855), so they were
split into 300 s transmissions.

Receiver is ours, transmitter is ours (`wid0_ber_fixture` or `m110d_tx`), so tables are shared. Each run is one
synthetic capture. BER from `test/110d/ber.py` (wrong, missing, extra bits).

| WID | Channel | Interleaver / preamble | Length | Bits | Errors | Result | Receiver commit | Doc line |
|---|---|---|---|---|---|---|---|---|
| 0 | AWGN -6 dB, seed 4551002 | Long, 20 SF | 3607 s | 270,000 | 0 | pass | integrated, re-run on `e9c29459` | 773 |
| 0 | Poor -1 dB | Long, 20 SF | 18,007 s | 1,350,000 | 0 | pass | same | 773 |
| 0 | Poor -1 dB, seeds 1-10, 6 x 300 s each | Long, 20 SF, `m110d_tx` | 5 h | 1,350,240 | 0 | pass | #23 landing | 847-849 |
| 0 | Poor -1 dB, seeds 11-30 held out, 3 x 300 s each | same | 5 h | 1,350,240 | 0 | pass | same | 849 |
| 0 | +-75 Hz, Poor, 30 dB, seeds 11 | Long | 320 s | 23,040 each | 0 | pass | `55ce6048` | 783 |
| 0 | Poor sweep 24 dB, AWGN sweep 24 dB | Long | 320 s | 23,040 | 0 (after fix) | pass | `e9c29459`+ | 793 |
| 1 | AWGN -3 dB, seed 8 | Long, 20 SF | 3620 s | 540,672 | 0 | pass | `3e158ef4`, `55ce6048` | 624-630 |
| 1 | Poor +3 dB, seed 7 | Long, 20 SF | 18,017 s | 2,700,288 | 0 | pass | same | 618-624 |
| 1 | Poor +3, seeds 1-5, 15,360 bits | Long | short | 15,360 each | 0 | pass | branch | 591-596 |
| 1 | Poor +-75 Hz @30, sweep @24 | Long, 322.66 s | 322 s | 46,080 each | 0 | pass | branch | 605-614 |
| 10 | AWGN 21 dB, seed 4 | Long, 20 SF | 3615 s | 34,578,432 | 0 | pass | `8aa4c7f3`, `312b9b1a` | 650-659 |
| 10 | Poor 31 dB, seed 2 | Long, 20 SF | 18,022 s | 172,892,160 | 642 | BER 3.7e-6, pass | `312b9b1a` | 660-690 |
| 10 | Poor 31, 3 short fixtures | Long | short | 147,456 | 0 / 89 before fix | pass after fix | | 632-648 |

Short-interleaver reproduction of #23 (lines 692-731): `--matrix table --files 1,41 --seeds 30`: WID 0 SHORT Poor
-1 dB 30/30 (main before: 9/30); WID 10 SHORT 233/240 fading cases; WID 10 SHORT table 60/60 with phase retry. Seeds
41-60 on a branch not merged: WID 0 19/20 AWGN, 16/20 Poor (A5).

Gate that landed (`tests/test_m110d_wid0_poor.py`): 4 seeds x 576 bytes (18,432 bits) Long WID 0 at -1 dB Poor,
every bit right (110d-appd.md:857-861).

### A5. Held #23 branches (not landed)

Eighteen-plus `origin/fix/23-*` branches are Codex attempts of 2026-12-03 to 2026-12-06. `fix/23-appd-wid1-16e1` is
what `cce72b99` took, as one squashed commit (so each branch's commits show as "not ancestor"). Others hold commits
not in main: `fix/23-wid0-header-diversity-46fc` (`79d65c2b` weak neighbouring Walsh header frames on recordings;
`ad53e10d` doc of seeds 35 and 41-60: WID 0 Poor table 16/20, failures at seeds 41, 51, 56, 48; AWGN seed 52 K=9
misread), `fix/23-appd-wid1-8e0d` (`12e25246`), `fix/23-appd-wid1-5be3` (`a6b9d459`), `fix/23-appd-wid4-16e1`
(WID 4 timing through short fades), `fix/23-appd-single-fixed-f02e`, `fix/23-appd-short-fade-cec1`,
`fix/23-wid10-*`. Those are recording-worker and receiver fixes for WID 4 and WID 10 Short and for header
recovery. I did not diff each. Any claim about their contents beyond the commit titles is NOT VERIFIED.

## B. Where each campaign is

| Campaign | Scripts in saga/main | Results recorded in saga/main | Not in saga/main |
|---|---|---|---|
| A1 Sindri research | NO. `wid0_bench.cpp`, `baseline_110d_noise.py`, `appd_recording_replay.py`, `appd_wid0_poor_pair.py`, build recipes are only on `origin/sindri/dsp-research` (`docs/dsp-research/`). `wid0_ber_fixture.cpp` is a derivative and is in main. | NO, except line 2 of `wid0_ber_fixture.cpp` | **Everything**: 321 commits, 206 files under `docs/dsp-research/{results,recovery}`, JSONL for every study, STATE.md (263 KB). Single copy on GitHub origin; not on saga. Raw recordings never in the repo (by design). The Sindri host's build trees and scratch are "host-local"; HANDOFF says reproducible. |
| A2 #151 droplet | YES: `test/110d/interop.py`, `m110d_tx`, ctest `appd_interop_quick` | YES: `110d-appd-tx.md` "Measured" table; #151 comment | The droplet and its 60-case work dirs (deleted by design; interop.py removes `--work` unless `--keep`). The numbers are the only record. |
| A3 T6 matrix | YES: `test/110d/channel.py`, `score.py`, `stream.py` | YES: `110d-appd.md` handoff, matrix table, "Multipath fixes"; `PROGRESS.md:3492` | Per-cell CSVs (`--csv runs.csv`): only on the c-4 host `modembench`, now a parked snapshot (3.5 GB, ~377 h old, `do-compute servers`). Contents of the snapshot NOT DETERMINABLE. The public proofs file `~/.local/share/greybeard-ale/proofs-inbox/t6.json` is dated 2026-11-23, decoder `master @60835f2`, and still shows `poor @30` as "partial": it predates T6 (stale). |
| A4 Long BER runs | YES: `wid0_ber_fixture.cpp`, `ber.py`, `m110d_tx`, `tests/test_m110d_wid0_poor.py` | YES: numbers in `110d-appd.md` lines 575-863 | The 5 h WAVs, reference files and logs ("kept under the bench build directory", line 757). Host not named. Re-decode on saga/main tip not recorded: later commits `ba2eac9d`, `63430a45` touched `src/m110d` (small, tx PN, tables). |
| A5 Held branches | n/a | NO | On GitHub origin (`origin/fix/23-*`); saga has none of them. |

Untracked results in worktrees: none found for impairment runs. `find` over `.claude/worktrees/*/local` for
`*110d*`, `*chan*`, `*ber*`, `*sindri*` returned only build-source dirs (`local/modem-src/m110d_chan` etc.), sibling
audit scratch (`110d-an-*`, not read), and `mode-matrix/local/runs/110d-tail.log` (65 lines, an on-air mode-matrix tail,
not an impairment run). `151-110d-tyr/local` and `153-lan-110d-tyr/local` hold only `test-simplecase`, `tmp`,
`ui-audit`, `test-results` (no 110D channel results; I listed names only). `/home/rayven/greybeard-ale/local/` holds
choice-6 logs and `6a`, `ale-leg`; nothing on 110D impairments by name. The sindri droplet's content was not preserved
anywhere I can find; only the numbers above survive.

## C. Standard vs what was run

### C0. Table D-LXIV, 3 kHz rows (printed p.241, read from the image; pdftotext gives nothing for the page)

Columns: waveform number, AWGN SNR (dB in 3 kHz) for coded BER <= 1.0E-5, "Poor" SNR, exceptions.
The "exceptions (for specific bandwidths)" column applies to 6/9/18/24 kHz only, except as noted. No 3 kHz exception
exists. WID 13 "available in 3 kHz only".

| WID | AWGN | Poor | Exception text (none applies at 3 kHz) |
|---|---|---|---|
| 0 | -6 | -1 | 9 kHz Poor only: allow +1 dB |
| 1 | -3 | 3 | |
| 2 | 0 | 5 | |
| 3 | 3 | 7 | 9 kHz: extra 1 dB both channels |
| 4 | 5 | 10 | not available in 9 or 18 kHz |
| 5 | 6 | 11 | |
| 6 | 9 | 14 | |
| 7 | 13 | 19 | |
| 8 | 16 | 23 | |
| 9 | 19 | 27 | |
| 10 | 21 | 31 | 24 kHz Poor only: BER <= 1.0E-4 and allow 33 dB |
| 11 | 24 | - (no Poor requirement) | |
| 12 | 30 | - (no Poor requirement) | |
| 13 | 6 | 11 | available in 3 kHz only |

These match `DLXIV_AWGN` and `DLXIV_POOR` in `test/110d/channel.py:61-62` cell for cell. No cell was scrambled
(the page is an image; I read it visually at 110 dpi). The numbers the harness uses were not verified against any
second copy.

Method text under the table (p.241): simulator "patterned after the Watterson Model in accordance with Appendix E".
AWGN: single non-fading path, each condition measured at least 60 minutes. Poor: two independent equal-average-power
Rayleigh paths, fixed 2 ms delay, 1 Hz (two-sigma) fading bandwidth, at least 5 hours. SNR: signal and noise measured
in the specified bandwidth. Embedded-in-radio modems: add 2 dB (3 dB at 9600 bps and above) "specified in Table D-LII"
(inference: a stale reference, D-LII is not this table). Different make of sending and receiving modem: add 1 dB.
D.6.1 (p.240): Long interleaver and a 20-super-frame preamble, coded BER <= 1.0E-5. Constraint length: the table does
not state it; D.4.1 (p.141) defines Block 1 (WID 0-13, 3 kHz) as K=7 and says Block 1 "shall meet the Performance
Requirements in D.6". This repo does not build K=9 (110d-appd-tx.md; `110d-appd.md:56`).

### C1. Requirement-by-requirement status

"To standard" means the method of the standard (Long interleaver, 20 SF, duration, BER) on our own transmitter and
receiver, one channel realisation unless noted. Caveat on every "to standard" row: tx and rx share tables, so a shared
misreading of the standard would not be caught. The clean outside set (60 files, 60/60) is the only independent check
and has no channel.

| # | Requirement | Status | Evidence / how weaker |
|---|---|---|---|
| D-LXIV WID 0 AWGN -6 | BER <= 1e-5, Long, 20 SF, >= 60 min | **To standard** | 270,000 bits, 0 errors, 3607 s; 110d-appd.md:773. SHORT 10/10 at -6 dB (line 59). One seed. 60 min of 75 bps is only 270k bits: 95% upper bound ~1.1e-5, i.e. too few bits to prove 1e-5 (inference, my arithmetic). |
| D-LXIV WID 0 Poor -1 | >= 5 h | **To standard** | 120 transmissions of 300 s (two groups of 5 h, seeds 1-10 and held-out 11-30), 1,350,240 bits each, 0 errors; 110d-appd.md:847-849. Split into 300 s bursts, each with its own preamble, not one continuous 5 h file. Upper bound 2.2e-6 (doc). |
| D-LXIV WID 1 AWGN -3 | Long, 60 min | **To standard** | 540,672 bits, 0 errors (line 624-630). One seed. |
| D-LXIV WID 1 Poor +3 | Long, 5 h | **To standard** | 2,700,288 bits, 0 errors, 18,017 s (line 618-624). One seed. |
| D-LXIV WID 10 AWGN 21 | Long, 60 min | **To standard** | 34,578,432 bits, 0 errors (650-659). One seed. |
| D-LXIV WID 10 Poor 31 | Long, 5 h | **To standard, one seed, near the limit** | 172,892,160 bits, 642 errors = 3.7e-6 (660-690). Seed 2 failed before the carrier-loop change. One realisation of one seed only. |
| D-LXIV WID 2-9, 11-13 AWGN | Long, 60 min | **Weaker** | Single SHORT burst (~800 bits, 3 SF preamble), 10 seeds, 10/10 at the table SNR for every WID 1-13 (110d-appd.md:62, 1268-1274). Not Long, not BER, not 60 min. |
| D-LXIV WID 2, 3, 7, 13 Poor | Long, 5 h | **Weaker** | SHORT bursts at the Poor table SNR, matrix `fading`, files WID 3, 13, 7, 10 at 10 seeds and held-out 11-30 (110d-appd.md:1493-1510: 317/320 and 627/640 on the four WID 1-13 files after T6). WID 2 and 1 only via the "four extra SHORT files" check (lines 100-104), cell counts not given (NOT DETERMINABLE). Per-WID pass at the table SNR is not tabulated in the doc. |
| D-LXIV WID 4, 5, 6, 8, 9 Poor | Long, 5 h | **Never run** (not found) | No channel matrix file for these WIDs in the docs (default files are WID 0,3,13,7,10; extra files WID 1,2,11,12). No unmerged branch result found either. Inference from absence in `110d-appd.md`; I did not search the Sindri `STATE.md` (263 KB) line by line for a WID 4-9 Poor cell, but its scope is WID 0 only. |
| D-LXIV WID 11, 12 Poor | none required | n/a | Table gives "-". WID 12 fails Poor at 30 dB (110d-appd.md:208, 1422) with no requirement. |
| D.6.2 static, WID 2 (0, 3, 9 ms), WID 10 (0, 2, 4.5), WID 12 (0, 1.5), 50 dB, Long, 10 min, 3 tries | BER <= 1e-5 | **Weaker** | SHORT burst, seed 1: WID 2 file 9, WID 10 files 41/42, WID 12 file 49 decode (lines 1405-1410); matrix `static` 36/45 on default files, 3 seeds (the other cells are outside Table D-LXV's WID pairing). No Long, no BER, no 10 min. |
| D.6.3 acquisition | "Not yet standardized" | n/a | No requirement. |
| D.6.4 Doppler shift, WID 10 Long, +-75 Hz, 2 ms, 1 Hz, 30 dB, hold sync 5 min, no BER | | **Weaker** | WID 10 SHORT bursts at +-75 Hz Poor 30 dB, 10 seeds (matrix `fading`, line 1395: 9/10 at +75 after T6). The 5-minute runs were WID 0 (320.08 s, 23,040 bits, 0 errors, line 783) and WID 1 (322.66 s, 46,080 bits, 0 errors, line 608). **WID 10 Long 5 min at +-75 Hz: never run.** |
| D.6.5 sweep, WID 10 AWGN BER, +-75 Hz at 3.5 Hz/s triangle (period 300/3.5 s), 1 h, 24 dB | BER <= 1e-5 | **Weaker** | SHORT bursts in `drift` matrix, 105/105 (3 seeds, five files, includes WID 10) at 24 and 30 dB. Sustained: WID 0 320 s AWGN and Poor at 24 dB, 0 errors (line 793); WID 1 322 s Poor 24 dB, 0 errors (606-614). **WID 10, 1 hour: never run.** |
| D.5.1 symbol rate and subcarrier within 10 ppm (p.143) | transmitter accuracy | **Never measured** | Not tested on `m110d_tx`. Receiver tolerance is tested to +-500 ppm and +-100 ppm/s drift (matrix `ppm`, 270/270 SHORT). TX rate exact by construction is an inference. |
| D.6 radio embedded / mismatched: +2 dB (+3 at >= 9600 bps) / +1 dB | on-radio | **Never run to the standard** | Dummy-load RF runs exist (mode matrix) but are link-level, not BER vs Table D-LXIV. Band-limited matrix (300-2700 Hz etc.) is a simulation of a radio filter: 56/60 and WID 12 fails (110d-appd.md:1666-1677). |
| E.7.1 bandwidth +-0.5 dB at centre and +-25% | channel simulator | **Never run** | Selftest only checks the optional audio filter. |
| E.7.2 SNR within 0.25 dB, non-fading, centre and +-25%, 20 min averages | | **Weaker** | `m110d_chan --selftest`: tones at 1800, 1050, 2550 Hz, set 10 dB, 2^21 samples (43.7 s at 48 kHz), band 300-3300, window 9.75-10.25 (`m110d_chan/main.cpp:170-180`). |
| E.7.3 SNR within 0.5 dB, single and dual fading path 2 ms apart, 1 and 10 Hz, 2 h | | **Weaker** | Selftest checks fading-gain mean power in [-0.5, +0.5] dB for d = 1, 10 Hz on 2^21 samples; not the SNR through the full chain, not dual path, not 2 h. |
| E.7.4 Doppler spectrum vs Table E-I (+-1.5 dB at -20 dB, +-2.0 dB at -30 dB, Kaiser windowed, >= 3 h) | | **Weaker** | Selftest: 2-sigma of the spectrum from the second moment within +-10%. `m75_fading_check` (ctest): power shares at +-sigma, +-2sigma, Rayleigh envelope, autocorrelation. The -20 and -30 dB points of Table E-I are not tested. |
| E.5.3 white noise flat +-1 dB to fs/2 | | **Never run** (inference) | No spectral flatness test of the noise generator in the selftest or `m75_fading_check`. |
| E.5.4/Figure E-2 fading gain filter | | Implemented; see E.7.4 row | `src/channel/appe_channel.h`. |

## D. Does `m110d_chan` meet Appendix E, and was it validated independently?

- Design: `src/channel/appe_channel.h` implements E.4.2 (Hilbert), E.5.2 (integer-sample delay), E.5.4 (Gaussian-
  Doppler fading gain), E.5.5 (SNR in a stated bandwidth, default 3000 Hz), D.6.4/D.6.5 shift and sweep. Presets `poor`
  (2 equal paths, 0 and 2 ms, d = 1 Hz) and `static-wid2/10/12` come from D.6.1 and Table D-LXV (110d-appd.md:549-558).
- `moderate` and `good` presets are ITU-R F.1487 values "not filed in this repo; not checked against a copy"
  (110d-appd.md:556-557). The F.1487 document is not under `~/msc-handoff/standards/`.
- Selftest: 18 rows (3 SNR + 1 analytic + 1 shift + 4 fading + 2 clock + 7 bandpass), all stated PASS in
  `110d-appd.md:46` and `PROGRESS.md:3510`. Not part of ctest or any gate (section E).
- Coverage of E.7: partial. E.7.2 weaker, E.7.3 weaker, E.7.4 weaker, E.7.1 and E.5.3 not tested (section C1).
- Independent validation: **none found.** The header says it has "no dependency on the rest of the repo" and does not
  reuse `awgn.h`/`watterson.h`. The only other in-tree Watterson models are `hfchansim` (110A; its Doppler is a
  Butterworth shape, which `fading_check.cpp` says "differs") and `third_party/m110b-appc` `appc_sim`. No document
  compares outputs of `m110d_chan` against either, nor against a third-party simulator. Sindri's README repeats the
  "18 calibration rows pass" result and says independent agents reviewed channel conventions for Appendix C only.
  NOT DETERMINABLE whether anyone compared against an external simulator off the record.

## E. What gates a merge today, and what is hand-run

Sources: `docs/harness.md:33-37, 310-335`; `tools/harness_targets.json:270-293, 336`; `docs/ci.md:69-72`;
`third_party/m110-modem/CMakeLists.txt:91-93, 434-443, 479-482`; `docs/110d-appd-tx.md` ("T0 builds no C++").

Gate (selected by changed path under `third_party/m110-modem/**`, plus `tools/harness.py gate`):
- `unit:m110-modem-rx` ctest: `test_appd_preamble` (110D preamble table check).
- `unit:m110-modem-tx` ctest: `appd_interop_quick` = 19 tx -> rx cases at 48 kHz, SHORT, WID 0-13 and 5 variants. No
  channel, no recordings.
- `unit:m110-modem-m75` ctest: `m75_fading_check` (validates the Appendix E fading model's statistics) and the 110A
  75 bps channel cases.
- `unit:m110-modem-lan` ctest: `appa_lan_110d` (110D over Appendix A, clean loopback).
- `unit:live-110d` (`tests/test_live_110d.py` on a fixture `tests/fixtures/appd.wav`).
- `t1:wid0-poor`: 4 seeds x 576 bytes Long WID 0 at -1 dB Poor, 18,432 bits, every bit right.
- T0 builds no C++ and runs no 110D channel check (the harness grep found no `--selftest` call for `m110d_*`).

Hand-run only (not in any target): `test/110d/channel.py` (all matrices), `ber.py` and `wid0_ber_fixture` (the build
target is `EXCLUDE_FROM_ALL`), `score.py`, `stream.py`, the full `interop.py` (60 + 60 + 60 with the outside set),
`m110d_rx --selftest`, `m110d_chan --selftest`, `tests/run_all.py` rows (T5/T6 scoring; "not run, about 50 minutes,
need test sets", docs/ci.md:69-72). The 60-file outside set is not in the repo (`~/.local/share/greybeard-ale/testdata`
and a worktree copy exist on saga).

So no gate checks: any Table D-LXIV cell other than WID 0 Poor -1 dB (4 short seeds), any WID 1-13 channel, static
channels, the D.6.4/D.6.5 offsets, clock offset, or the simulator's selftest.

## F. STANAG and other standards documents available

On Saga under `~/msc-handoff/standards/` (recursive listing): `MIL-STD-188-110B.pdf`, `MIL-STD-188-141B.pdf`,
`MIL-STD-187-721D.pdf`, `acp/` (ACP 121/124/125/126/127/131/167/193/201, a second 110B and 141B copy, 721D, NISP
catalogue), `stanag-5066/` (annexes A, B, C, F, main, test plan), `n2ckh-library/` (`s4285.PDF`, `110b_test_plan.pdf`,
STANAG 5066 v1.2 annexes, 141B conformance, FED-STD-1045A and 1047, ALE docs), `pc-ale-radio-control/INVENTORY.md`.
In the worktree `sources/` there is no standards PDF (`SOURCES.md` lists external code only; `docs/standards/` does
not exist); the 110D PDF is `third_party/m110-modem/docs/standards/MIL-STD-188-110D.pdf`, plus two patents.

Which set performance requirements for the 3 kHz Appendix D waveforms WID 0-13: **none**.
- `s4285.PDF` is STANAG 4285 (serial tone, 70 pages). It is a scan: pdftotext extracts 0 lines, so I could not read
  it. STANAG 4285 covers a different waveform (110B/110A-type serial tone), not Appendix D WIDs.
- `110b_test_plan.pdf` (JITC, July 2004), Subtest 10 Table 10.1 gives serial-tone performance for 75-4800 bps (e.g. 75
  bps, 2 paths 5 ms, 5 Hz, 2 dB, 1e-5). That is MIL-STD-188-110B serial tone, not Appendix D.
- No STANAG 4539, 4415, 4529 or 4591 is present on disk (`find` by name). MIL-STD-188-110D text cites STANAG 4198,
  4285, 4415, 4481, 4529, 4591 and 5066 (110d.txt:286-305) and says the 75 bps robust mode shall meet 4415
  (line 1854); none of them is the source for Appendix D WID 0-13.
- The performance requirements for WID 0-13 at 3 kHz are D.6.1 to D.6.5 and Table D-LXIV/D-LXV of MIL-STD-188-110D
  itself, with channel conditions from Appendix E and ITU-R F.1487 (the repo has no copy of F.1487).
- Alex said "we have STANAG standards we need to meet". For the Appendix D waveforms the repo's own sources cite none.
  For 110A serial tone and 110B Appendix C (STANAG 4285/4415/4539 equivalents), documents are partial or absent; that is
  outside this audit.

## G. Items seen and left alone

- Line numbers into `110d-appd.md` are accurate to about 3 lines. The D.6.4 cell at line 1395 is from the Equaliser
  "Measured" table (pre-T6); I did not confirm which column is WID 10 there.

- Contents of 18+ `origin/fix/23-*` branches beyond commit titles.
- The Sindri `STATE.md` (263 KB) was not read in full; only MISSION, README, RESULTS, HANDOFF, RECOVERY and headings
  were read. A WID 1-13 result in it is not excluded but its stated scope is WID 0.
- No result files were opened (Sindri JSONL, `modembench` snapshot).
- The stale `t6.json` on the proofs inbox (2026-11-23) predates T6. If the public proofs page serves it, its Poor line is
  out of date. I did not check the page.
