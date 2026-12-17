# Push to phase 8

This is the work left before Alex calls the appliance ready, in the order it is to be done.

Alex asked for it on 2026-12-15: *"audit the roadmap and make a new push_to_phase_8.md roadmap
showing what work is left and in what order in deeds to be done. take the suggestions about gating
the station tests and work that into the roadmap. we will defer link quality failures for the
modem until the radioberry arrives"*.

**Where it comes from.**
- The stage 8 audit, `docs/appliance-ready-done-when.md` (draft 4, Dec 14), is the done-when. Alex,
  2026-12-14: *"at this point the audit is the roadmap thats its function"*.
- Each row's state was re-read on 2026-12-15 against saga main `b3b64e20`, the mode table
  `docs/mode-table.jsonl` at that commit, and the open issues on GitHub. GitHub main matches saga main.
- The station-test gating comes from the claude-doctor report
  `~/claude-doctor/reports/2026-12-15-repeat-work-forensics.md` (recommendations 2 to 4, and the
  "mode table becomes the feature list" design in that session's answer to Alex).

**Whose words.** Alex's rulings are quoted, with their dates. He asked for this order on
2026-12-15. The order and the wording of each deed are the author's, written on that request. A
line marked **(yours)** needs Alex's own hands or his word.

**Private.** This file sits at the repo root and is not on `tools/public_export.allow`, so it
stays out of the public snapshot, like the audit.

## Where the appliance is today (2026-12-15)

Read from saga main `b3b64e20`, the mode table, the station run logs (the mode-matrix worktree's
`local/`) and the issues. This is where the path starts.

**Green now (Gate rows):**
- **1.1 110A**: every mode passes both ways. The only other rows are 2400L A>B and 4800S A>B, which
  are link quality.
- **1.6 Appendix C**: every row is PASS or link quality. None is FAIL or NOT RUN.
- **2.11 drive level**: new exports for Gangleri and Har, merged 2026-12-15 at `39d0181b`.
- **3.6 guide coverage**: `tests/guide_pending.json` is empty.
- **6.10 white room**: the N2CKH and G4GUO grants are recorded in `docs/grants.md`.
- **Screens review**: marked done in ROADMAP.md.
- **GitHub behind saga**: GitHub main matches saga main.

Also green, by ruling or test: 3.9 (stage 4 kiosk walk), 3.10 (#167 closed 2026-12-14), and the
audit's closed rows 1.13, 1.20, 1.23, 2.6, 4.4, 5.3, 6.4, 6.5 and 6.11.

**Not green yet, with the latest evidence:**
- **1.4 110D**: D0 to D7 and D13 pass both ways. D6L, D6M and D7 have passed since the audit.
  D8 and D9 are deferred. D10 to D12 FAIL, run 2026-12-14 before the receiver fixes.
- **1.10 AQC-ALE**: A>B PASS. B>A NOT RUN.
- **1.12 follow-on**: both rows PASS (2026-12-13). #184 was closed 2026-12-14, but its last live
  note (batch 47) still lists faults: the follow-on link is not listed after the move, and Gangleri
  let Har's offer expire.
- **RLSU A>B**: FAIL 2026-12-15 at `3d17d37c`.
- **2.10 idle-CPU notice**: choice 10 ran 2026-12-14 14:30Z and failed: "har: the station
  already has a CPU notice".
- **2.12 tuner**: Alex took the tuner out of Gangleri's RF path 2026-12-14 about 18:08Z ("tuner is
  out of loop now"). #111 and #114 are open.
- **2.18 power**: the UPS service is built (`tools/gale_power.py`, `6792bf78`, 2026-12-14). The
  station rehearsal and the mains pulls are not done. #129 is open.
- **2.20 Har PC check**: run 2026-12-15 01:59Z. CPU 39 % PASS, WWV PASS, noise NOT MEASURED. The
  noise step needs RSP2 captures with the PC off at the wall and then on.
- **3.3 first message**: `first-send-live` ran 2026-12-14 18:59Z and stopped: "terminal uptime
  must be under 300s; reboot and retry".
- **3.11 tutorials scaffolding**: #197 open (T11 walk, five captures, real-kiosk walks).
- **4.6 JITC**: group call, AllCall and AnyCall are tested; scan is offline only.
- **4.7 run logs**: station logs are only in `local/`, not committed.
- **1.18 ACP 126**: the core README line 300 still says "No public ACP 126".
- **6.8 crypto**: not built; `plans/services/` still holds only `amateur.json`.
- **Item 10**: #131, #97 and #114 open.
- Not re-read today: 1.2 (STANAG 4415), 2.7 (station ID timing test), 5.13 (tester install), 5.14
  (briefs). They keep the audit's Dec 14 state until deed 8 re-reads them.

## The rule for "ready" (from the audit, unchanged)

Alex calls ready when all four hold:

1. Every Gate row is Shown, and its run log is kept in the repo.
2. His rulings are written into ROADMAP.md. The Dec 14 rulings are in (`e1bd3a14`, `3678140b`).
3. The contradictions are fixed in their sources.
4. A re-run of the evaluation list against that day's head is clean on every Gate row.

## Deferred until the RadioBerry arrives

Alex, 2026-12-15: *"we will defer link quality failures for the modem until the radioberry
arrives"*. Earlier the same day he stopped retests of link-quality failures and of 110D D8 and D9
until the RadioBerry is in and more agents have reviewed the work.

No station keys any of these until then:
- Every **LINK QUALITY** row in the mode table: 47 rows. That is 110A 2400L A>B and 4800S A>B,
  melpe-2400 A>B, and 44 rows of 110B Appendix C (C3200 to C12800).
- 110D **D8 and D9**, both ways.
- **#190**, dummy-load link quality.

**These do not gate phase 8.** Alex, 2026-12-15: *"the radioberry arrival does not gate phase 8,
nor does a link quality failure"*. A deferred row stays in the table with its verdict. It is rerun
when the RadioBerry arrives, whenever that is, and the path below never waits for it.

## How station tests are gated

These deeds apply the doctor report's station suggestions. Deed 2 builds them.

1. **The mode table is the ledger.** Each row already carries its result, the greybeard-ale commit,
   the core commit and its log. A row's state is the only status report.
2. **A station run takes only rows that can change.**
   - Take a **NOT RUN** row.
   - Take a **FAIL** row only when a build that touches its path has merged since the row's commit.
   - Never take a **PASS** row. Alex ruled 2026-12-14 that a pass sticks.
   - Never take a deferred row from the list above.
3. **With nothing to take, the station soaks.** Alex chose *"Soak, labelled as soak"* on
   2026-12-15. A soak repeat is labelled as soak in the table and the log. It reaches Alex only when
   a result changes.
4. **Reports go out on a change, never per tick.** That means a row changing state, a merge, a gate
   result or a failure. No `/loop` status timers.
5. **Run results are committed.** A run that leaves its log only in `local/`, or on a cloud host,
   did not happen. Commit the log, or a pass-count summary that names it. This is also Gate row 4.7.
6. **A table tip that passes the gate is pinned to the site at once, with no dialog.** Alex chose
   *"Green gate pins it"* on 2026-12-15, from the doctor report's two rules.
7. **110D receiver changes get a channel gate (#247).** A change under
   `third_party/m110-modem/src/m110d/` merges only after an automated impaired-channel run of each
   modulation. The full Table D-LXIV, D.6.4 and D.6.5 run is one command on do_compute.

## The path

Deed 1 (one lead), deeds 2 to 7, then the ready check (deed 8), then stage 8 (deed 9). Each Gate row has one deed that
closes it:

| Gate row | Closed by |
| --- | --- |
| 1.1 110A | Done: every 110A mode passes both ways; the only other rows are link quality (2400L A>B, 4800S A>B) |
| 1.6 Appendix C | Done: every row is PASS or link quality; none FAIL or NOT RUN |
| 1.2 STANAG 4415 | Deed 7.1 |
| 1.4 110D, 4.8 real core | Deed 3 (D10 to D12, aqc-ale) |
| 1.10 AQC-ALE | Deed 3 |
| 1.12 follow-on | Deed 3 |
| 1.18 ACP 126 | Deed 7.2 |
| 2.7 station ID | Deed 5.3 |
| 2.10 idle-CPU notice | Deed 5.1 |
| 2.11 drive level | Done (`39d0181b`) |
| 2.12 tuner | Deeds 4.3 and 4.4 |
| 2.18 power | Deed 5.4 |
| 2.20 Har PC check | Deed 5.2 |
| 3.3 first message | Deed 6.1 |
| 3.6 guide coverage | Done (pending list empty) |
| 3.8 operator work | Deed 6.5 |
| 3.11 tutorials scaffolding | Deed 6.3 |
| 4.6 JITC | Deed 6.4 |
| 4.7 run logs | Deed 2.1 |
| 5.13 alpha install | Deed 7.4 |
| 5.14 briefs | Deed 7.5 |
| 6.8 crypto | Deed 7.3 |
| 6.10 white room | Done (`docs/grants.md`) |
| Item 10 | Deed 4 |
| #190 link quality | Deferred to the RadioBerry; does not gate |
| GitHub behind saga | Done (GitHub main follows saga main) |
| Screens review | Done (ROADMAP "Screens review done") |

## The deeds, in order

### 1. One lead runs the path

Alex, 2026-12-15, chose *"Add it as deed 1"*. This is the claude-doctor session's lead-and-ledger
design, in place of five peer sessions.

1. One lead session owns this path and the mode table, which is the ledger. The orchestrator,
   harness, looper and envoy work becomes the lead's workers.
2. Only the lead asks Alex questions.
3. One problem has one owning session. A problem goes to its owner, and Alex never carries text
   from one session to another.
4. Every worker starts fresh from a brief built from the ledger, listing what is already done. No
   session that has sat idle for more than a day is resumed.
5. Status comes from the ledger. Alex hears when a row changes state or when a decision needs him.

Done when the lead is running with this path, and the peer sessions have wound down in an orderly
way (never mid-run) or work under it.

### 2. Gate the station tests

1. Build "how station tests are gated" points 2 to 5 into the station run and the looper's brief.
   It is done when a run picks only NOT RUN rows and FAIL rows with a newer build, skips the deferred
   rows, labels soak, and commits its log. That closes Gate row 4.7.
2. Build the pin rule (point 6): a tip that passes the gate is pinned with no dialog. Write it into
   the site session's brief.
3. Build #247, the 110D channel gate (point 7).
4. Finish the removal of the airtime and keying caps: greybeard-ale #254 and phoenix_nest_mars #66.
   The Ymir sessions `ymir-ale-i254-caps-1215-2030` and `ymir-pnm-i66-caps-1215-2030` already own
   them. Alex, 2026-12-15: never authorized.

### 3. Station rows the gate takes first

These rows are not deferred, so the new gate takes them.
- **aqc-ale B>A**: NOT RUN. Closes Gate row 1.10.
- **ale_follow_on, both ways**: rerun on a build after #184 (closed 2026-12-14). The passing rows
  date from 2026-12-13, before the fix. Closes Gate row 1.12.
- **rlsu A>B**: a real FAIL at `3d17d37c` (2026-12-15). Find the cause and fix it, then rerun. #210
  (five radio-head reply-window cases fail in `test_rlsu_leg`) sits on the same path.
- **110D D10 to D12, both ways**: real FAIL, dated 2026-12-14 at 11:29 to 12:41Z. That is before
  the #243, #244 and #250 receiver fixes merged. Rerun on the current build. A row that still fails
  is fixed under #245 (the receiver loses 6 to 9 dB on a band-limited channel) and #248 (the
  Gangleri–Har audio passband), then rerun until it passes both ways. With aqc-ale, this closes
  Gate row 1.4 and, through it, 4.8.
- **4800S self**: NOT RUN.
- **codec2-1200, both ways**: NOT RUN. This is Later row 1.15, so it runs only when a station has
  no Gate row to take.

### 4. Radio and timing faults (ROADMAP item 10)

In this order, because each one changes what the radio puts out or hears:
1. **#131**: both transmit chains cut the top ~400 Hz of 110A. With #248, it is the transmit side
   of the Gangleri–Har passband.
2. **#97**: Har's ALE answer budget is thin against the ~400 ms window.
3. **#114**: the AT-200PC on Gangleri stops answering after a carrier passes through it.
4. **#111**: the tuner on ANT2 needs the radio reconfigure first **(yours)**. Then record one keyed
   tune. Deeds 4.3 and 4.4 close Gate row 2.12.
   Alex, 2026-12-16 (question dialog), on #111: "Off the phase-8 path". On #131: "Close it". On #114:
   "Close as unit fault".

Item 10 closes when #131, #97 and #114 are closed.

### 5. Station measurements

1. **Choice 10 (idle-CPU notice)**: the 2026-12-14 run failed because Har already showed a CPU
   notice. Make the run clear or wait out a standing notice by the clear rule, then record one
   passing run. Gate row 2.10.
2. **Har's terminal PC check**: CPU and WWV pass. Measure the PC noise: two RSP2 captures with the
   PC off at the wall and then on, then `scripts/m4_measure.sh --report-only`. Gate row 2.20.
   Alex, 2026-12-17 (question dialog): "Drop noise from 2.20".
3. **Station ID**: ~~a test that the on-air ID is the ALE sounding with the call sign, every
   10 minutes and at the end of a contact, and that the dummy load sends none. This is Alex's Dec 14
   ruling.~~ That was not his ruling. Alex, 2026-12-17 (question dialog): "I never made a ruling other than to stick to the standards. The STANAG standards!" Gate row 2.7.
4. **Power primitive (#129)**: the UPS service is built. Run its simulated rehearsal on each
   station, then do one real mains pull per terminal **(yours, at the station)**. Gate row 2.18.
   Alex, 2026-12-17 (question dialog), on whether the power plan is approved: "Not approved, off path".
5. Drive level per station, Gate row 2.11, is done: new exports were merged on 2026-12-15 at
   `39d0181b`, after the onset fix.

### 6. Operator side

1. **First message in under 10 keystrokes**: `first-send-live` needs the terminal under 300 s
   uptime. The failed run was on Har (B), which needs Alex's password at the console after a
   reboot, so the reboot is done with him there **(yours)**, and the run starts straight after.
   Gate row 3.3.
2. **Guide coverage**: `tests/guide_pending.json` is now empty, so Gate row 3.6 is Shown. The next
   evaluation re-run confirms it.
3. **Tutorial scaffolding (#197, ROADMAP item 11)**: the T11 walk, five captures and real-kiosk
   walks. Per Alex's 2026-12-13 choice ("Scaffolding only"), the lesson text waits until after
   stage 8. Gate row 3.11.
4. **JITC conformance**: group call, AllCall and AnyCall are now tested at T0, and the station walk
   has collective calls (merged in batch 55). Scan is still partial (offline only): add a station
   leg for the JITC ten-channel scan at 2 and 5 channels per second, and mark it tested. Gate row 4.6.
5. **Alex's kiosk walk** **(yours)**. Gate row 3.8.

### 7. Release record

1. **STANAG 4415 at 75 bps**: meet the co-channel 6 dB and voice-like interference targets, or
   reword the claim to what is met. Gate row 1.2.
2. **ACP 126 wording**: the core README (`src/appliance-core/README.md:300`, "No public ACP 126")
   still disagrees with `docs/api.md`. Make them agree. Gate row 1.18, contradiction 8.
3. **Crypto ruling built**: the PN cipher with its public key, the agency side-load, the Y warning
   on ARS, and the service renamed ARS. Gate row 6.8.
4. **One recorded alpha install on a real tester box**. Gate row 5.13.
5. **Site and briefs**:
   - marscomap `alphaapp/web.py:258` and `:474` still say "with an internet connection"
     (contradiction 15).
   - `devices.json:104` lists the AT-200PC while #114 is open (contradiction 11).
   - The leadership brief and the Proofs page still show the 2026-12-02 stage counts (Gate row 5.14,
     contradictions 18 and 19).
6. **Contradictions inside greybeard-ale**: the Dec 14 commits fixed README and ROADMAP lines. The
   evaluation re-run (deed 8) checks all 13. Fix any it finds still open in its source.

### 8. Ready check

1. Re-run the evaluation list against the head of that day. Every Gate row is clean. The deferred
   rows (link quality, D8 and D9, #190) are not Gate work, so they do not hold this up.
   - Row 1.4 (110D) is clean when D0 to D7 and D10 to D13 pass both ways (deed 3).
   - Row 4.8 is clean when 1.4 and 1.10 are.
2. **Alex calls ready (yours).** Alex, 2026-12-11: *"stage 8 is on hold untill i say the appliance
   is ready."*

### 9. Stage 8 itself (after "ready")

These are the audit's stage 8 rows, and ROADMAP item 12:
- the current radios only (#160), and the IC-746PRO (#169) once the radio is in hand and
  characterized;
- install with no internet (2.19);
- licences (5.1) and the MELPe wording (5.2);
- the public repo and its held files (#150, greybeard-ale-public PR #87) (5.4, 5.5);
- the image, first boot, install and a rollback rehearsal (5.6);
- the amateur start with public keys (5.7);
- a stated minimum RAM for the full spool (5.8; none is stated anywhere yet);
- only walked radio families offered (5.9).

## When the RadioBerry arrives (off the path)

This runs whenever the RadioBerry arrives, alongside the path or after stage 8. It gates nothing.
1. Rerun the deferred rows: every LINK QUALITY row, then 110D D8 and D9 both ways, after the reviews
   Alex asked for on 2026-12-15.
2. Close #190 on the result.

## Filed, and not on this path

Live decoding: Alex, 2026-12-15, *"we don't really care about live processing"*. The modem DSP work
is the big-brain recorded decoder. So these stay filed and are not worked before stage 8:
- #252, the alpha-01 live 110A path cutting messages short. Its PR #253 is blocked by two reviews.
- #206, munin's recorded decode not finding 110D in a resampled test vector.

Also open and off the gate:
- #236 (the mode table itself)
- #240 (RLSU 3G calls on the word feed)
- #183 (per-service formats column)
- #186 (release must ship the follow-on channel; this follows from deed 3)
- #187 (FOUO paraphrases)
- #249 (a flaky install test)

The audit's Later rows (8.1, alpha testing) stay Later:
- 1.14 group calls on air
- 1.15 voice
- 1.19 ACP 201 capture
- 1.21 third-station routing
- 1.22 Mercury
- 2.21 receivers
- 3.2 second interface
- 3.5 STE
- 5.10 backup (#125, deferred to 8.1)
- 5.12 amateur-only
- on-air MARS
