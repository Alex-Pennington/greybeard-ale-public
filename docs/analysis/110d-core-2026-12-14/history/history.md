# 110D history survey, 2026-12-08 to 2026-12-14

Read-only. Tree: saga/main `b6808e64` (worktree `110d-an-history`). Nothing committed, no issue touched.
Citation forms: `#N <date>` = issue comment on that date (UTC); short SHAs are greybeard-ale commits on saga/main unless
marked "core". `mt:<sha>` = docs/mode-table.jsonl as of that commit. `mm:<file>` = log under
`.claude/worktrees/mode-matrix/local/runs/`. `ob:<file>` = brief/report under `local/offload-1211/` of the main checkout.
Inference is marked INFERENCE. Unknowns are marked NOT DETERMINABLE.

Mode naming: A = Gangleri (FT-897D), B = Har (FT-857D). A>B = Gangleri sends.

## 0. Headline facts (all cited below)

1. The 110D receiver DSP (`third_party/m110-modem/src/m110d/*`, `m110d_rx/`) has had no algorithm change since 12-09 12:46Z
   (`cce72b99`, `git log saga/main -- src/m110d m110d_rx m110d_tx`). Later touches: `ba2eac9d` (12-11, TX TLC PN option) and
   `63430a45` (12-13, +6 lines in `m110d_rx/main.cpp` printing rate/bf/stream_start, and a `wid_data_rate()` table). All work on D6-D12 since then
   is judge/verdict, harness, live front end, ALC/drive level, or table plumbing.
2. D1-D5 were run once over the radios: 12-13 15:15-15:24Z at `6d85e9fa` (mt:566ac505). They were never re-run afterwards (mode-table at `b6808e64`
   still shows those timestamps). So "D1-D5 passed then later runs failed" compares different mode sets, not the same modes before and after.
3. The failure text changed across runs. At `6d85e9fa` the far 110D decoder reported "synced, decoded N bytes, no EOM: not verified"
   (e.g. D6U A>B burst 100, 192 bytes; D9U B>A burst 32, 120 bytes) (mt:566ac505). In the 17:17-17:24Z reruns on `17ad7e97` (first run with the
   separate `live_110d.py` front end) D8M and D9M A>B read "its decoder logged no carrier and no burst in the window" (mt:d5094600). In the 12-14 runs on
   `fa3e76f7`/`8ee6cdb5` the cause reads FAIL "its core holds the D<n> decode ... not within 180000 ms; last seen {"row":"none"}" (mt:3ebb61e5, mt:4fdab445).
4. No 110D waveform has a recorded radio PASS at a rate above 3200 bps (D6U/D6S) except D13 (2400 bps, WID 13). See section C.
5. There is no droplet named sindri in `do-compute`. See section G.

## A. Day by day

| Day | 110D work | By | Claimed fix / aim | Evidence given |
|---|---|---|---|---|
| 12-07 | M4 `--modems-only`: live receive modems on one radio's stream, `m110d_rx --stream` at 8 kHz for WID07 USHORT and WID12 256QAM LONG, on alpha-01 (Pi 5) (`ca6d422f`, 21:14Z) | Tyr worker m4-pi5-modem | Show the live decoders keep pace | merge message: "PASS, every transmission decoded, decoders 0.31 cores, 110D lag at most 2.13 s" |
| 12-08 | `5b3178ab`, `ae693c80` re-encode check (#15): not a 110D change (content check for 110A verdicts) | Tyr | | |
| 12-09 | #151: `m110d_tx` (every 3 kHz WID 0-13, every interleaver), merge `5926d93d` 07:17Z; interop runner `test/110d/interop.py` | Tyr worker, feat/151-110d-twoway-tyr | Two-way set | tx->rx 60/60 at 48 kHz and 8 kHz; 60 outside recordings 60/60; remake correlation min 0.9896 (docs/110d-appd-tx.md "Measured"; #151 12-09 11:53Z). Run on "sindri" droplet, 8 vCPU, 42 s. Not built: K=9, EOT marker, widths above 3 kHz |
| 12-09 | #153 item 1: `m110_lan` takes 110D `--mode D<wid><U/S/M/L>`, `fefa5ad2` 08:10Z | Tyr worker feat/153-lan-110d-tyr | 110D over Appendix A | ctest appa_lan_110d 108/108; T0 exit 0 |
| 12-09 | #23 WID 0 on ITU Poor: held branch `fix/23-appd-wid1-16e1` taken onto main (`cce72b99`), T1 phase (`685656eb`), docs (`3ec0e066`); landed `f9f9633d` 18:25Z; #23 closed 23:20Z | Tyr worker t9/m110-23 | WID 0 Poor meets Table D-LXIV | "Short at -1 dB Poor 30/30 (main 9/30); Long, 20 super-frames, 5 h Poor, zero bit errors in 1,350,240 bits" (`3ec0e066`). docs/110d-appd.md:197-201 states a Short burst at -1 dB Poor still loses a block; the Long interleaver has no loss |
| 12-10 | alpha-01 freq test starts 21:46Z; #205 (no live 110D front end) and #206 (recorded decode finds no 110D in `m110d.wav`) filed 22:18Z | Tyr/Skirnir | | #205 body; #206 body (verdicts [] while a 110A vector decodes) |
| 12-11 | Alex ruling (#80, public repo): "we should be able to transmit and receive any mode thru the test harness" (ob:pnm-110d-reception.md). `f77c81ec` 07:06Z harness 110D modes; `b476d909` 08:03Z live receive delivers Appendix D blocks without EOM ("T5 case 60 lost its D3L label and all 512 decoded bytes"); `ba2eac9d` 08:09Z TX TLC PN continuous ("T5 cases 56 and 57 differed after the first 32-chip TLC block"); `99ba48c8` 08:35Z serial-rx (110A/110B serial, not 110D); `420fe906` 10:34Z deploy installs `m110d_tx` on both stations; PR #219 merged `3c5b1909` 14:20Z; `2d2e454a` 14:44Z link-quality excludes unverified bursts ("A 110D no-EOM burst left a decode timeout without LINK QUALITY evidence") | Codex jobs t9-110d-send, t9-mode-interop (`16eba086`), pnm-110d-reception (core), t9-lq-noeom; Tyr merges | Live path sends/hears all D modes; no-EOM bursts reach capture | ob:t9-mode-interop.report.md: all 59 T5 recordings with EOM match offline mode/EOM/bytes through the live receive path; case 60 no-EOM failed until `b476d909` |
| 12-11 18:20-21:22Z | First mode-matrix over radios incl. D modes | Tyr (mode-matrix worktree) | | #190 12-11 19:43Z, 21:15Z, 21:22Z: D7S/M/L, D8U-L miss A>B, pass B>A; D9U/S/M miss both; D9L, D10, D11, D12 no decode in 180 s both ways; D13 all 8 pass; Har modem "syncs and decodes the bytes but the EOM does not survive (no-eom)". Verdicts shown as FAIL because the judge counted unverified bursts as delivered |
| 12-11 23:32Z | Tyr retracts the "link quality" reading: #190 12-11 23:32Z and #231 filed | Tyr | ALC compression is the open alternative | #231 body, #190 12-11 23:32Z |
| 12-12 | #233: core's UNVERIFIED line names a 110D decode as 110A; fixed in core `b95a1d4` (#233 12-12 07:07Z) | Codex t9-core-unverified-label-2 | label | #233 comment |
| 12-12 | #231 analysis: drive-level read (#231 02:20Z), asymmetry (02:33Z), Codex t9-asym-review corrections (06:32Z), Alex "Measure first": Gangleri at -10 dBFS, 110A only (08:26Z) | Tyr, Codex | | See C |
| 12-12 | `be8adaf6` 19:15Z (branch codex/t9-205-live-110d) runs 110D receive as its own `m110d_rx --stream` process via new `tools/live_110d.py` ("a modem failure interrupted both live feeds"); `8077216d` 19:10Z #206 fix "worker passed --phase-retry to older m110d_rx builds". Neither is an ancestor of main (see 12-13) | Codex t9-205-live-110d, t9-206-110d-recorded | #205, #206 | commit messages only; test files in the commits |
| 12-12 | Mode-table seed rows: D0, D1S, D6S-D12 imported with log times 10:29, 11:50, 18:50Z (mt:673526df) | Tyr | | |
| 12-13 | #236 filed 10:46Z (Alex: table of last test per mode); `56ff26db` 06:03Z, `673526df` 06:28Z, batch-33 `6d85e9fa` 13:46Z. t9-payload-freq-guard (ob:t9-payload-freq-guard.md, 10:45) after 15 sends refused by kiosk frequency guard | Tyr, Codex | | #236 10:49Z |
| 12-13 15:15-16:37Z | Gap run at `6d85e9fa`: D1-D5 all PASS both ways (15:15-15:24Z); D6U B>A, D6S... see section C; D6M-D12 LQ/FAIL | Tyr | | mt:566ac505 (mm:gap-6d85e9fa-1347.log, mm:gap2-6d85e9fa-1504.log) |
| 12-13 16:01Z | batch-32c merges `codex/t9-205-live-110d-2` (`63430a45` "uncommitted work left by Codex"): live 110D receive on its own front end; #205 closed 16:02Z "Stations need --fresh to pick it up" | Codex t9-205-live-110d-2, Tyr | #205 | merge message: "gate PASS: T0 881 s, remote T1 3018 s" |
| 12-13 17:14-17:27Z | Reruns on `17ad7e97`: D6M, D8M, D13M, D9M (mt:c949147d) | Tyr | | D8M and D9M A>B "no carrier and no burst in the window" |
| 12-13 18:49Z | batch-34 `8ec3c7df`: #190 judge counts `ok=False` far burst and sha-mismatch bursts as LINK QUALITY (#190 12-13 18:50Z) | Codex | | |
| 12-13 21:05Z | Alex: "seeing half scale alc on gangleri on the last trx"; ruling "ALC feedback while sending" 21:10Z; Codex t9-231-alc-feedback | Alex, Tyr, Codex | | #231 21:05Z, 21:10Z |
| 12-13 23:20Z | batch-39 `3de01db0`: playout gain -12..0 dB from keyed ALC median (Gangleri). Live reading: Gangleri 110a gain -8 dB after four steps, last ALC 2 (#231 12-14 00:00Z) | Codex | | #231 |
| 12-14 | `fa3e76f7` 00:27Z Har TX meter; `e8b89de6` 04:23Z per-channel gain and DIG GAIN stepping; `d24855da` 03:45Z judge: empty far window bracketed by far decoder bursts = LINK QUALITY. #231 closed 00:58Z ("Done") | Codex, Tyr | | #231 12-14 00:29Z, 00:58Z; #190 12-14 03:46Z |
| 12-14 | D6, D7 rows 03:17-03:41Z; D8-D13 rows 05:13-07:14Z (q10 on `8ee6cdb5`, 3 min per row pair, 180 s window) | Tyr | | mt:4fdab445, mm:q10-8ee6cdb5-0509.log |
| 12-14 | `29e0d721` 04:30Z (branch codex/live-110d-modem-log, NOT in main): "journal bounded modem diagnostics per burst... WID, interleaver, EOM and byte count on feed events" | Codex | diagnostics for D-mode misses | commit message; tests/test_live_110d.py |
| 12-14 | `110d-an-*` worktrees: this independent analysis starts (bug-journal-20261214.md, mt:b6808e64 baseline) | Tyr fable | | |

## B. Recurring symptoms and attempt counts

| Symptom | Attempts (claimed fixes or changes) | Outcome |
|---|---|---|
| D-mode far station "holds no decode row" (D6M+; first seen 12-11 evening) | (1) 12-11 judge: unverified bursts not delivered `2d2e454a`/t9-lq-noeom. (2) 12-11 `b476d909` capture without EOM. (3) 12-12 level -10 dBFS test (110A only, #231 08:26Z). (4) 12-13 judge ok=False/sha mismatch `8ec3c7df`. (5) 12-13 live 110D front end `17ad7e97`. (6) 12-13/14 ALC feedback: `3de01db0`, `fa3e76f7`, `e8b89de6` (3 merges) plus DIG GAIN job. (7) 12-14 judge bracketing `d24855da`. (8) 12-14 diagnostics branch `29e0d721` unmerged. | Still red at `b6808e64`. 8 attempts, zero of which changed the 110D receiver DSP |
| Verdict label wrong (LQ vs FAIL vs PASS) | `2d2e454a`, `8ec3c7df`, `5b09624e` (ARQ), `d24855da`: 4 judge changes in 3 days | rows flip LQ<->FAIL with the judge (section C) |
| NOT RUN / harness fault: kiosk frequency guard refused test text (15 sends) | t9-compose-freq `2acc7fc7` batch-8 12-12; t9-payload-freq-guard 12-13 | 2 attempts; rows re-run 12-13 |
| WID 0 on ITU Poor (#23) | 25 remote branches `fix/23-*` (git for-each-ref refs/remotes/origin) all before 12-08; landed 12-09 (`3ec0e066`) | Closed, WID 0 only; Short still loses blocks (docs/110d-appd.md:197-201) |
| Recorded decode finds no 110D (#206) | `8077216d` (not in main), `5d77380d` loud failure (in main, `e448a726`) | #206 still OPEN. The commit marked "Closes #206" is not an ancestor of saga/main (checked with `merge-base --is-ancestor`) |
| Live 110D lives inside the 110A modem (#205) | `be8adaf6` (not in main, 12-12) then `63430a45` (in main, 12-13) | closed |
| UNVERIFIED line says 110A for 110D (#233) | 1 core fix `b95a1d4` | closed |
| Gangleri to Har weaker (110A 2400S/2400L/4800S, 110D D7+) | #190 12-11 19:43Z "link quality"; #231 12-11 23:32Z correction; #231 12-12 08:26Z "send level cleared"; Alex 12-13 21:05Z ALC half scale; 12-13 ruling; ALC feedback | Open. Gangleri ALC still 2 after -8 dB (#231 12-14 00:00Z) |

## C. The failing rows (D6L, D7, D8, D9-D12)

### Table state at `b6808e64` (mt = docs/mode-table.jsonl; this differs from the brief's summary, see F)

| Rows | A>B | B>A |
|---|---|---|
| D6U, D6S | PASS | PASS |
| D6M, D6L | FAIL | PASS |
| D7U, D7S, D7L | FAIL | PASS |
| D7M | FAIL | FAIL |
| D8U | FAIL | PASS |
| D8S, D8M, D8L | FAIL | FAIL |
| D9-D12, all U/S/M/L | FAIL | FAIL |
| D13 all | PASS | PASS |
| D0-D5 all | PASS (12-13 15:15-15:24Z, `6d85e9fa`; D0 and D1S 12-12) | PASS |

Every FAIL cause reads: "its core holds the D<n> decode of the bytes sent, DEC-...: not within 180000 ms; last seen {"row":"none"}".

### History per row (results recorded, from `git log -p docs/mode-table.jsonl`; script `local/analysis-110d/tl.py`, output `modetl.txt`)

Format: result, UTC, greybeard-ale / core. "dup" commits 4500abd2/1d6b8c30 only re-published older rows.

| Row (dir) | Timeline |
|---|---|
| D6U A>B | LQ 12-13 15:28 `6d85e9fa`/d21223ea ("synced, decoded 192 bytes, no EOM") -> PASS 12-14 03:17 `fa3e76f7`/2858a4dc |
| D6U B>A | PASS 12-13 15:28 -> PASS 12-14 03:17 |
| D6S A>B | LQ 12-12 10:29 `b92d31b6`/b95a1d45 -> PASS 12-14 03:17 `fa3e76f7` |
| D6M A>B | FAIL 12-13 15:31 `6d85e9fa` -> LQ 12-13 17:14 `17ad7e97` -> FAIL 12-14 03:21 `fa3e76f7` |
| D6L A>B | LQ 12-13 15:34 `6d85e9fa` -> FAIL 12-14 03:24 `fa3e76f7` (B>A PASS both) |
| D7U A>B | LQ 12-12 11:50 `a1913d81` -> FAIL 12-14 03:27 |
| D7S A>B | NOT RUN 12-12 (frequency guard) -> LQ 12-13 15:52 -> FAIL 12-14 03:31; B>A PASS |
| D7M A>B | LQ 12-12 11:50 -> FAIL 12-14 03:34 |
| D7M B>A | PASS 12-12 11:50 `a1913d81` -> FAIL 12-14 03:37 `fa3e76f7` |
| D7L A>B | LQ 12-12 -> FAIL 12-14 03:40; B>A PASS |
| D8U A>B | LQ 12-12 -> FAIL 12-14 03:44 -> FAIL 12-14 05:13 `8ee6cdb5` |
| D8U B>A | PASS 12-12 -> FAIL 12-14 03:47 `fa3e76f7` -> PASS 12-14 05:13 `8ee6cdb5` (flip within 86 min) |
| D8S B>A | PASS 12-12 11:50 -> FAIL 12-14 05:19 |
| D8M A>B | LQ 12-13 15:38 (6d85) -> LQ 17:17 ("no carrier and no burst in the window", `17ad7e97`) -> FAIL 12-14 05:22 |
| D8M B>A | FAIL 12-13 15:41 `6d85e9fa` -> PASS 12-13 17:17 `17ad7e97` -> FAIL 12-14 05:25 |
| D8L B>A | PASS 12-13 15:44 `6d85e9fa` -> FAIL 12-14 05:32 |
| D9U, D9S | NOT RUN -> LQ 12-13 (both ways; B>A "decoded 120 bytes, no EOM") -> FAIL 12-14 |
| D9M | LQ A>B 12-13 16:08, FAIL B>A 16:11, LQ 17:24-17:27 -> FAIL 12-14 05:47-05:50 |
| D9L | FAIL B>A 12-12 ("no decoder cause"); LQ A>B -> FAIL both 12-14 05:54-05:57 |
| D10, D11 | LQ 12-12 (both ways, "decoded 432 bytes, no EOM" for D10U A>B) -> FAIL both 12-14 06:00-06:47 |
| D12 | LQ 12-12/13 ("decoded 640 bytes, no EOM") -> FAIL both 12-14 06:50-07:12 |
| D13 | M A>B FAIL 12-13 15:48 -> LQ 17:20 -> PASS 12-14 07:13; others PASS |
| D0 | PASS 12-12 18:50 `bc33f024`; D0L also PASS "self" modem loopback 12-13 14:07 (mt:566ac505) |

Every other recorded result for D-rows is one of these entries. The seeded 12-12 rows carry log-write times with minute precision (10:29:00, 11:50:00, 18:50:00) and a greybeard-ale hash from the worktree history (#236 seed comment 12-13 10:49Z); the 12-11 mode-matrix runs in #190 comments were on `b8400c27` between 12-11 18:20 and 21:15Z. The table labels the same runs `a1913d81`, 12-12 11:50Z. See F.

### Has any of these rows ever passed between the two stations?

- D6U and D6S: yes, both ways (12-14 03:17Z).
- D6M A>B, D6L A>B, D7 A>B (all interleavers), D8 A>B, D9-D12 either way: NO recorded radio PASS in any run in the table history.
- Rows that passed B>A and later failed: D7M (PASS 12-12 -> FAIL 12-14), D8S (PASS -> FAIL), D8M (PASS 12-13 17:17 -> FAIL 12-14), D8L (PASS 12-13 -> FAIL 12-14). D8U B>A failed 12-14 03:47 then passed 05:13.
- The 12-11 evening runs (#190 comments) are not in the table with their own times. They report D7S, D7M, D7L, D8U/S/M/L passing har->gangleri (#190 12-11 19:43Z).

### Passed in a non-radio test?

- Modem clean loopback and outside recordings, all WID 0-13 and interleavers, 60/60 at 48 kHz and 8 kHz, plus the 60 recordings 60/60 and remake correlation >= 0.9896 (docs/110d-appd-tx.md "Measured"; #151 12-09 11:53Z). This is clean digital audio: "Every file has a probe quality of 1.000 and a frequency offset estimate of 0.00 Hz" (docs/110d-appd.md "Limits of what was tested").
- Live receive path (m110_lan, before 12-13) over the 60 outside recordings: 59/59 with EOM match; case 60 no-EOM fixed by `b476d909` (ob:t9-mode-interop.report.md, commit `16eba086`). That test is opt-in: `test_appd` needs `MODE_INTEROP_110D_DIR`, `test_appd_no_eom_loopback` needs `MODE_INTEROP_MODEM_BIN` and covers D3S only (tests/test_mode_interop.py:305, 325). Whether the new `live_110d.py` front end (12-13) was ever run on those 60 recordings: NOT DETERMINABLE from the sources read.
- Channel simulator: five SHORT files only (WID 0, 3, 7, 10, 13), AWGN, fading, drift, ppm, static; 104/110 default cells; failing cells are WID 0 only (docs/110d-appd.md "Channel matrix as it stands"). WIDs 6, 8, 9, 11, 12 are not in the default matrix. WID 12 (256QAM) fails Poor at 30 dB (docs "Unfinished"). Band-limit 300-2700 Hz: WID 12 fails 4/4 files even without noise; WID 11 fails one file at 30 dB; WID 0-10 pass (docs/110d-appd.md "Band-limited channel"). "No real radio's audio path was measured" (docs "Limits of what was tested").
- M4 live decode on a Pi 5: WID07 USHORT and WID12 256QAM LONG decoded (12-07, `ca6d422f`), recorded clean audio.
- T1 stand: tests/test_m110d_wid0_poor.py covers WID 0 Poor only. Any T1 stand case for D6-D12: NOT DETERMINABLE (not found in tests/ or tools/harness_targets.json by name).

### Hypotheses, with who stated them and whether tested

| # | Hypothesis | Who, when | Tested? |
|---|---|---|---|
| H1 | Link margin falls with data rate; Gangleri to Har has less margin ("Rising with data rate, gangleri -> har the lower margin") | Tyr, #190 12-11 19:43Z | ASSERTED; retracted by the same author 12-11 23:32Z ("not settled as link quality") |
| H2 | Gangleri's FT-897D transmit path folds back at -6 dBFS peak (ALC compression of PSK/QAM peaks) | Tyr, #231 body 12-11; Alex 12-13 21:10Z "that could easily be whats causing a link quality failure" | PARTLY. (a) Tone drive-level runs (12-05, 12-06) found no ALC below -6 dBFS: both red, no valid onset (#231 12-12 02:20Z). (b) -10 dBFS at Gangleri lowered Har's 110A 600S/1200S quality ~2 dB (5.9 vs 7.9-8.1 dB), measured on 110A only, not 110D (#231 12-12 08:26Z). (c) Alex 12-13 observed half-scale ALC. (d) ALC feedback shipped; Gangleri still ALC 2 at -8 dB (#231 12-14 00:00Z); D6U/D6S A>B then PASS (mt:3ebb61e5) but D6M+ still FAIL. No before/after run of D7+ at a settled ALC level is on record |
| H3 | Gangleri-to-Har gap is path: dummy-load coupling, Har receive gain, or Gangleri transmit chain gain | Tyr, #231 12-12 08:26Z; Codex t9-asym-review 12-12 06:32Z | ASSERTED as open; not separated. Matched-pair gap 7.5-7.7 dB on 600S/1200S but 5.0-6.3 dB on long; 7.9/9.1 vs 4.7/5.7 dB after 19:00Z (#231 12-12 06:32Z). 12-12 15:33Z path data: Har's 600S quality 4.7-5.7 dB "about 40 bursts", against 8.1 dB on 12-11 |
| H4 | "Har's live modem syncs and decodes the bytes but the EOM fails" (EOM does not survive) | Tyr, #190 12-11 19:43Z (events.jsonl burst 128, 8000 bps, 7680 bytes, eom false, "no-eom") | OBSERVED in logs (12-13 rows list byte counts, no EOM); cause of the EOM loss NOT DETERMINABLE. TX docs say the transmitter sends EOM 4B65A5B2 unless `--no-eom` (docs/110d-appd-tx.md line 52) so the missing EOM is at the receive end or the channel. Diagnostics to answer it are on the unmerged branch `29e0d721` |
| H5 | Receiver defect that grows with constellation order or burst length | coordinator, bug-journal-20261214 (H1 there); modem docs: "WID 6-13 soft bits are max-log distances with no noise-variance estimate; its effect at low SNR was not measured"; "WID 12 fails Poor at 30 dB"; 256QAM EVM -53.9 clean to -23.7 dB at 300-2700 Hz | The docs state them; no one has stated that they cause the radio misses. Not tested on the radio rows |
| H6 | Judge/harness artefact: the 180 s window or the verdict plumbing, not the modem | #190 12-11 19:43Z ("The run showed these 110D misses as FAIL ... because the #190 judge counted the unverified bursts as delivered"); `2d2e454a` | PARTLY: judge changes reclassified rows (4 judge changes) but the row result stayed non-PASS each time |
| H7 | Front end move (#205) changed the decode path | #205 `be8adaf6` "a modem failure interrupted both live feeds" is the reason given for the move; nobody stated it as a cause of D-row failures | NOT TESTED. FACT: the failure text changed from "no EOM" to "no carrier and no burst" after the move (mt:d5094600) |
| H8 | Our radio passband (SSB ~2.5 kHz, #131) cannot carry high-order QAM | #236 body: "The SSB radios pass about 2.5 kHz (#131)"; docs: 300-2700 Hz fails WID 12 and WID 11 in simulation | ASSERTED for D11/D12 by the simulator only. D7-D10 (PSK/QAM below 64QAM) pass every simulated filter |
| H9 | Dummy-load margin, Gangleri receive path degraded 12-10 (MELPe 2400) | Tyr, #190 12-10 15:55Z | MEASURED for 110A voice receive margin (20 dB to 9-12 dB); not for 110D |

## D. Between the D1-D5 PASS runs and the later FAIL runs (list only)

D1-D5: 12-13 15:15-15:24Z, greybeard-ale `6d85e9fa`, core d21223ea (A>B) / babd56c6 (B>A) (mt:566ac505).

| Item | Before | After | Source |
|---|---|---|---|
| Live 110D receive path | inside m110_lan (`b476d909`, PR #219) | own `m110d_rx --stream` process via `tools/live_110d.py` (`63430a45`, merge `17ad7e97` 12-13 16:01Z; "stations need --fresh to pick it up") | #205 12-13 16:02Z |
| Gangleri send level | fixed -6 dBFS peak, no ALC read | playout gain -12..0 dB from keyed ALC (`3de01db0` 12-13 23:20Z); Gangleri learned -8 dB (110a, ALC 2) at 12-13 23:51Z | #231 12-13 23:21Z, 12-14 00:00Z |
| Har send level | fixed -6 dBFS | TX meter via 857Draws unit, gain -2/-1 dB (`fa3e76f7` 12-14 00:27Z) | #231 12-14 00:58Z |
| Per-channel gain, DIG GAIN | none | `e8b89de6` 12-14 04:23Z; DIG GAIN address checked 12-14 02:44Z (not read on Har) | #231 12-14 00:56Z/02:44Z |
| 110D rows' failure shape | "synced, decoded N bytes, no EOM: not verified" | "no carrier and no burst in the window" (12-13 17:17Z), then FAIL "last seen row none" | mt:566ac505, mt:d5094600, mt:4fdab445 |
| Judge | counts unverified bursts per `2d2e454a` | `ok=False`/sha mismatch = LQ (`8ec3c7df`, 12-13 18:49Z); empty far window bracketed by same-waveform bursts = LQ (`d24855da` 12-14 03:45Z) | #190 12-13 18:50Z, 12-14 03:46Z |
| Core commit | d21223ea / babd56c6 | 2858a4dc (fresh at 12-13 23:24Z, mm:q7-fresh-3de01db0-2324.log); which commits lie between: NOT DETERMINABLE here (core repo not in scope) | mt rows |
| 110D receiver DSP | unchanged | unchanged (m110d_rx/main.cpp +6 lines of stdout) | `git diff 6d85e9fa 8ee6cdb5` |
| Run mode | `gap` runs 12-13 | `q10` runs 12-14 `T6_NO_T0_T1`, `T6_MATRIX_NO_SETUP=1` ("both deployments match HEAD and manifests, skipping ... --fresh, T2") | mm:q10-8ee6cdb5-0509.log lines 2-3 |
| Other greybeard-ale commits | | 6d85e9fa..8ee6cdb5: 11 first-parent merges, of which only `17ad7e97` touches 110D paths | git log |
| Radio state | | Alex 12-13 21:05Z: Gangleri ALC half scale; Har also shows ALC (22:30Z) | #231 |

## E. Effort not on the modem while the rows stayed red

Counts are first-parent merges on saga/main from 12-10 00:00Z to b6808e64 (130 commits, 43 named batches; batches.txt). Keyword counts overlap and are INFERENCE.

- Judge/verdict changes touching D modes: `2d2e454a` (12-11), `8ec3c7df` (12-13), `5b09624e` (12-13, ARQ), `d24855da` (12-14). batch messages matching judge/#190/LQ: 8 of 43.
- Harness and gate plumbing: 16 of 43 batch messages (e.g. batch-3 `--remote`, 13 shared pass records, 22 run-everything gate, 34 preflight and gate reuse, 37 keep runs out of /tmp, 6 path map).
- Mode-table (#236): 7 table-publish merges since 12-13, plus batch-33 and batch-34 restore logic; table rows carry cause text of the judge.
- ALC/drive (#231): 3 batches (39, 41, 43), plus per-channel, DIG GAIN, unit jobs.
- 12-14 04:44-04:45Z: two station runs ended "REFUSED: mode-matrix: station state check failed" and "refused: har: no order lead measured" (mm:p5-8ee6cdb5-0444.log, mm:q10-8ee6cdb5-0445.log).
- Kiosk frequency guard refused the test text for 15 sends on 12-12 (`NOT RUN` rows, #236 seed comment 12-13 10:49Z). Fix: batch-8 and t9-payload-freq-guard.
- COMPOSE stall on D1S (#190 12-11 19:43Z "triaged separately").
- Station deploy fixes for 110D transmitters (`420fe906`, `f7917fb7`, PROGRESS 12-11 "#80 station deploy fixes").
- #205/#206/#233 plumbing: front end, recorded decode, label. #206 remains open.
- Modem DSP: 0 receiver changes since 12-09 12:46Z; 1 TX option (`ba2eac9d`, 12-11).

## F. Open questions and contradictions

1. The brief's table summary (D6L, D7U, D7L, D8U A>B only; D8L, D9-D12 both ways) understates the table at `b6808e64`: D6M A>B, D7S A>B, D7M both ways, D8S both ways, D8M both ways also FAIL. D8U B>A is PASS. Source: mt:b6808e64.
2. Time and commit labels: the seeded D7-D12 rows are labelled 12-12 11:50Z and `a1913d81`; #190 says the 110D tail ran on `b8400c27` 12-11 19:50-21:15Z. The seed uses "log written (UTC)" and the worktree's checkout history (#236 12-13 10:49Z). The table's greybeard-ale hash is thus the worktree's checkout, not necessarily the deployed station build. Rows at 03:17-03:47Z 12-14 read `fa3e76f7` although `d24855da` merged 03:45Z. Whether the stations ran that commit: NOT DETERMINABLE.
3. #231 12-12 08:26Z "the send level is cleared as the cause": measured on 110A 600S/1200S only; Alex 12-13 22:30Z: "alc is only rules out when no alc is present on any tx". The finding and the later ruling disagree and the finding was not repeated on 110D.
4. #231 closed "Done" 12-14 00:58Z while its own comment (00:00Z) shows Gangleri ALC at 2 after -8 dB, DIG GAIN stepping and per-channel gain unmerged at that time (merged `e8b89de6` 04:23Z; later).
5. #206 open, but a commit titled "Closes #206" (`8077216d`) is on a branch not in main; `5d77380d` (in main) only makes decoder errors loud. Whether the root cause (the `--phase-retry` flag) is fixed on main: NOT DETERMINABLE; main's `recorded_decode.py:233` passes `"m110d-phase-retry": True`.
5b. `63430a45` is a Codex commit "uncommitted work left by Codex" that nevertheless landed in main with a gate PASS (batch-32c). `be8adaf6` (the committed version) is not in main.
6. D8U B>A: FAIL 12-14 03:47Z, PASS 05:13Z, same core, same 110D code. D8M B>A: PASS 12-13 17:17Z, FAIL 12-14 05:25Z. Run-to-run variation on the same rows is not measured (single send per row; "one send per mode" per #231 12-14 00:00Z).
7. The failure shape changed from "decoded N bytes, no EOM" to "no carrier / no burst / row none" between 12-13 15:xx and 17:17Z, coinciding with `17ad7e97`. What the far decoder logged for the 12-14 FAIL rows is NOT DETERMINABLE here (station logs not read; per-burst diagnostics are only on unmerged `29e0d721`).
8. D13 (2400 bps) passes both ways at all interleavers while D6M/L (3200 bps) and D7 (4800 bps) fail. D13 is a different WID family; why it differs is not stated anywhere read.
9. The 12-11 note "D1S COMPOSE stall" and "D6S one single miss" (#190 12-11 19:43Z) were later PASS or LQ on re-run; no root-cause statement found.
10. Whether D6-D12 waveforms were ever round-tripped through our own `m110d_tx` -> channel simulator -> `m110d_rx` with the radio band-limit: simulator covers five WIDs only (see C); other worker covers simulation.

## G. The DSP droplet (read-only `do-compute list/report/servers/budget` on saga at 2026-12-14 ~09:40Z)

- No host or server named "sindri" exists in `do-compute` (hosts are `ondemand-1..8`; parked servers are alpha-app, item8-dryrun, item8-dryrun-b, modembench, scopeprobe; none up). Source: `do-compute servers`.
- "Sindri" is the droplet named in #151 ("Go, on sindri", #151 12-09 06:41Z) for the two-way set (8 vCPU, 42 s, `docs/110d-appd-tx.md`). #151 12-09 11:53Z: "Sindri was destroyed at the landing." The rulings and runs say Tyr's workers built and ran it ("Codex is out (landing order, 2026-12-07)"), not Codex. `git grep sindri` finds one source reference: "adapted from Sindri's wid0_bench.cpp" (`third_party/m110-modem/test/110d/wid0_ber_fixture.cpp:2`), consistent with Sindri being a name rather than a host record. do-compute's report has no row with a 110D job from 12-08 to 12-09. Which `ondemand-N` row the sindri run was: NOT DETERMINABLE.
- Running now:

| Name | Size | State | Started by | Job | Left | Rate |
|---|---|---|---|---|---|---|
| ondemand-6 | c-16 | starting (age 0 m) | tyr-ale-fable-1214-0927 | modem_channel_sweep | 239 min | $0.50/h |
| ondemand-4 | c-8 | linked | tyr-ale-harness-1213-0621 | factory_image_build_and_offline_QEMU_boot_test | 166 min | $0.25/h |
| ondemand-1 | c-8 | linked | greybeard-ale (gate) | greybeard-ale_T1_gate_d97e70eb8c | 130 min | $0.25/h |

- Budget: $41.06 of $100.00 used, $58.95 left; $1.000/h running now; 157 starts counted, each as at least one hour (`do-compute budget`).
- Only ondemand-6 is a DSP/modem job, and it belongs to the coordinator's own session, not to Codex. No Codex-started droplet exists in the report.
- `do-compute report` job names mentioning modems are from 11-28 and earlier (modem import, modembench, 110A/110B receiver runs).

## Files read (for audit)

Issues #23, #151, #153, #181, #182, #190, #205, #206, #231, #233, #236 (full text, with dates, via `gh issue view --json`). Dumps in this folder: `j<N>.json`, `comments.txt`.
Also: `gl-msg.txt`, `gl-path.txt` (git logs), `modetl.txt` and `tl.py` (mode-table history), `PROGRESS.md` (copy of saga/main), `batches.txt`.
