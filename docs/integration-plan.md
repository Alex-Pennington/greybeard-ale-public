# Integration plan: skywave to bit, and back

Written 2026-11-22. It covers everything we hold code, context or test files for, and
replaces the stage table in `improvement-plan.md` (that file keeps the ALE receiver's own
improvement list).

This is the master plan: stages, the interfaces between them, and the test that closes each
stage. A stage gets its own task-level plan (`docs/plans/STAGE-name.md`) when it starts.
No frequencies here: plans, logs and the LQA database carry the .qrg channels (CUI) and
stay under `local/`.

**Goal:** one chain, proven on files before it is trusted on air:
RSP2 → clock → ALE → modem (110A, 110B/C Appendix C, 110D Appendix D) → payload (text,
MELPe voice), with receive metrics per station, then the same chain in transmit.

**Done** (Alex, 2026-11-21) is a working ALE → 110A → MELPe chain, receive and transmit.
Stages 0 to 4 and 6 are on that path. Stages 5 and 7 are side branches and never block it.

**Over-the-air requirements** (the MARS appliance, recorded 2026-11-23). The appliance
requires three things on air:

1. **STANAG 5066 with ARQ**, as the data link the MARS message engine sends through.
   Stage 8.
2. **MIL-STD-188-110D Appendix A**, the LAN interface between the modem and its DTE.
   Settled 2026-11-23 (stage 10). Stage 10.
3. **3G ALE, MIL-STD-188-141 Appendix C** (aligned with STANAG 4538, less FLSU). Stage 9.
4. **MIL-STD-188-110A and STANAG 4415 at 75 bps**, transmit and receive, and 75 bps over
   the `m110_lan` Appendix A link the MARS core uses. Added 2026-11-24. Stage 11.

They are in this plan at Alex's request (2026-11-23). The 2026-11-21 definition of done above
stands as he gave it.
*2026-11-24: "three things" above is now four; item 4 was added at Alex's request
(stage 11).*

## Rules that hold in every stage

- CUI (.qrg files, the checkerboard, anything with a MARS frequency) never enters a repo
  and is never printed. Material from the private groups.io groups stays on uror.
- The MELPe reference coder is a private tool, called as a program. It enters no repo.
- `sdrplay.service` stays disabled; the launcher starts and stops it.
- Gangleri does the radio and the channel cutting, nothing else. Modems run on munin.
- A worker gets its own worktree. Stage by path. Never force-push.
- Timing is reported to a few milliseconds, never finer: the skywave path sets that floor.
- A merge may not lower any row of the test table below.

## Where each piece lives

| Repo | Owns | Called by |
|---|---|---|
| greybeard-ale | radio input, channel cutting, WWV clock use, 2G ALE, 3G ALE, routing, captures, LQA database, metrics, the STANAG 5066 node, the end-to-end tests | appliance-core (the MARS message engine), as a 5066 client: interface 7 |
| pennington_m110a_demod | modems (110A, Appendix C, Appendix D), MELPe core, HF channel simulator | greybeard-ale third_party/m110-modem (imported; every build here uses it) |
| phoenix-wwv | the WWV decoder (`wwv_live`) | greybeard-ale, as a pinned program |

Dependencies run one way. No code is copied between repos. greybeard-ale records the
commit of each program it calls, as it does for `wwv_live`.

## State on 2026-11-22 (measured)

| Stage of the chain | State | Evidence |
|---|---|---|
| RSP2 input, channel cutting | running on Gangleri | 11 channels: about 60 % of 4 cores; 65 % during a clock sync with 5 channels alongside |
| WWV clock | running; not yet trusted | six fixes: −11.5, −13.2, −396, −35.8, −270, −31.3 ms. The timeline moved 28 ms inside the last block |
| 2G ALE receive | running | 465/475 reference words, 0 false; synthetic: 96 % at −6 dB, 69 % at −7 dB |
| Captures, LQA database, archive to uror | running | 27 real captures kept; the new voice trigger made no capture in its first 2 h on air |
| 110A receive | offline, hourly, on saga | software loop bit-exact; Harris recordings: preamble found 8/8, mode recognised 0/8 |
| 110A transmit | writes files only | chain test |
| 110D Appendix D receive | clean audio only | 60/60 interop files; fails beyond ±30 Hz offset, on static multipath, on poor fading |
| 110B/C Appendix C | no decoder | 0/2 recordings |
| MELPe | decodes any 110A payload at 3 rates | chain test only; no real-radio voice decoded yet |
| 3G ALE | no decoder | 12 recordings held |
| ALE transmit, link control, radio control | modulator only | — |
| STANAG 5066 node | SIS and ARQ data transfer built, over a simulated channel only (2026-11-23); no modem, no ALE channel access | Measured 2026-11-23 (`docs/s5066-node.md`): exit test 1, tshark s5066sis 50/51 primitives, 0 malformed; exit test 2, 2048 bytes at 600 bps arrive exact in 31.3 s (524 bps) clean, 35.2 s at 10 % D_PDU loss, 44.9 s at 30 %, confirm after delivery; tshark s5066dts 99/134 D_PDUs, both CRCs correct, 0 malformed. Inferred: timers fit a real radio. appliance-core sends through `gale-tx`, WAV to outbox, until it is on air |

*Kept as measured on 2026-11-22 (the 5066 row on 2026-11-23). The table below adds 2026-11-25.*

## State on 2026-11-25 (from merged work)

Read from greybeard-ale saga/main and pennington_m110a_demod origin/master, merges since
2026-11-23, and the docs they name. A merge is cited by its commit in the repo named; "modem"
means pennington_m110a_demod. A row not re-measured since 2026-11-22 says so.

| Stage of the chain | State | Evidence |
|---|---|---|
| RSP2 input, channel cutting | not re-measured since 2026-11-22 | NOT DETERMINABLE from the merges read: none measures channel load |
| WWV clock | exit test of stage 0 met; issue #1 closed 2026-11-24 | one unbroken scanner stream, three fixes over 8.42 h: the middle fix sits 3.8 ms off the fitted rate line, inside the 5 ms exit; fitted rate 0.857 ppm against 0.856 ppm on 2026-11-23 (closing comment on #1, https://github.com/Alex-Pennington/greybeard-ale/issues/1#issuecomment-7127579880) |
| 2G ALE receive | running; on-grid Golay failures no longer pass as words | a48754f: `e00000` gone, T1-T3 0 rows worse, -7 dB false words 3 to 0. Soft Golay stays off: 7 false and 5 malformed words on 54 real captures (8f87024, `docs/soft-golay-onair.md`) |
| 110A receive | decodes on air from the RSP2 and the FT-897D; per-block success gate | first verified on-air 110A on the RSP2, 150L, every block passing the byte check (`PROGRESS.md:39`). Net 300L: 3 of 4 bursts decode after the drift fix (`PROGRESS.md:40-41`, modem a971177); bursts 2-4 are no longer counted exact, because the byte check misses a few wrong bytes (proofs v17, 83f66f4). Every 110A item in gale-term is labelled UNVERIFIED (fcaf468). Gate, end and DFE: stage 3 below |
| 110A transmit | FT-897D into the dummy load, decoded by our receiver; 75S and 75L in gale-tx | stage 6a run 3: 2400S twice, 600S and 1200S decode exact (`PROGRESS.md:42-45`; 4b348ed, modem 1af44e2). gale-tx 75S and 75L, loopback 54/54 (d5364b9) |
| 110D Appendix D receive | clean audio; one row of Table D-LXIV improved | timing-loop gate from the noise floor: WID 1 at D-LXIV -3 dB 5/10 to 9/10, 60/60 at 48 and 8 kHz (modem 3ccfa5d). Other rows not re-measured in the merges read |
| 110D Appendix A (`m110_lan`) | built; carries 75S and 75L; delivers each block during the burst | stage 10 below (modem 60835f2, a9ca0e8, 609cc4b, 018f0c6) |
| 110B Appendix C | `appc_rx` decodes T8 | 2/2 recordings decoded clean with EOM ([App C results](../third_party/m110b-appc/docs/RESULTS.md), [T8 baseline](../tests/baseline.json)). Heard on a net 2026-11-25 (Tyr session tyr-ale-orchestrator-1124-0412); see "Not known" |
| MELPe | unchanged in the merges read | no merge since 2026-11-23 in either log records a real-radio MELPe decode |
| 3G ALE | detect, decode and generate merged; receiver robustness fixes in work | T9: 39/39 bursts found and typed, 0 false (196e211); 19/39 decoded with every check passing, BW2 packets 22/30 (ac93120); bursts regenerated from decoded fields agree on 99.1 % of data symbols, fields equal 20/20 (5cfb8bf, `docs/ale3g.md:375`). Stage 9 below |
| ALE transmit, link control, radio control | 2G link control on simulated audio; FT-897D CAT and PTT; tuner driver without hardware | ale-link: call, response, ack with LQA, AMD, TWAS, listen before transmit (1ac3257, `docs/ale-link.md`); gale-key keys the FT-897D (4b348ed, e481fd8), Hamlib backend (2eaa965), band-stack order (1b92203); LDG AT-200PC driver phase P0, no hardware touched (8a509d2) |
| STANAG 5066 node | link set-up, modem back end, ALE channel access; exit test 3a met in the dummy load | stage 8 below. 3a keyed twice into the dummy load, pass mark met on both runs (measured 2026-11-25, Tyr session tyr-ale-orchestrator-1124-0412) |
| 110A and STANAG 4415 at 75 bps | transmit and receive in the modem, over `m110_lan` and in gale-tx; 4415 secondary targets met but for two | stage 11 below (modem d787ae9, 5de9f3f, 609cc4b; d5364b9) |

## Test files we hold

| ID | What | Size | Where | Score now |
|---|---|---|---|---|
| T1 | ale-core 2G ALE vectors | 42 files, 475 words | this repo, `sources/external/` | 465/475, 0 false |
| T2 | joined-late ALE vectors | 67 words | made by `tests/make_join_vectors.py` | 67/67 |
| T3 | synthetic ALE in noise | 480 words a point | made by `tests/make_ale_wav.cpp` | curve above; 30 min noise: 0 false |
| T4 | on-air ALE | about 10 stations | LQA database, captures on uror | reference only |
| T5 | 110D Appendix D interop set | 60 WAV, known text | modem repo `excluded_from_git/` | 60/60 clean |
| T6 | 110D channel matrix | generated | modem repo, Appendix E simulator | baseline recorded; most impaired rows fail |
| T7 | Harris RT-1694D MELP voice over serial tone | 8 WAV: 600, 1200, 2400 bps | modem repo `excluded_from_git/`, uror | decoded to speech 3/8, to bits 8/8 *(was: 0/8)* |
| T8 | 110B Appendix C, 3200 bps, long and very long interleaver | 2 WAV, 3 min each | uror `groupsio/DVdevelopment/` | 2/2 decoded clean with EOM (`appc_rx`; [App C results](../third_party/m110b-appc/docs/RESULTS.md), [T8 baseline](../tests/baseline.json)) |
| T9 | 3G ALE bursts BW1 to BW6, and three on-air recordings | 12 WAV | uror `groupsio/MARS-S4538-3G-ALE/` | 39/39 bursts found and typed, 0 false; 19/39 decoded with every check passing; BW2 packets 22/30 *(was: no decoder)* |
| T10 | chain test: speech → MELPe → 110A → noise → receive → MELPe | generated | `tests/chain_test.py` | bit-exact: 2400L at 10 dB, 1200L at 6 dB, 600L at 0 dB |
| T11 | a recorded WWV block (I/Q and its anchor) | to record | — | not held yet |

*2026-11-25: the T7, T8 and T9 scores are read from `tests/baseline.json` (recorded 2026-11-25,
greybeard-ale 1964fe3, modem c1ee4ca; rows `T7.speech`, `T7.bits`, `T8.decoded`,
`ale3g.T9.found`, `ale3g.T9.false`, `T9.decoded`, `ale3g.T9.bw2_packets`). T1, T2, T3,
T5 and T10 agree with it. T4, T6 and T11 have no row in it.*

Standards and notes held, on uror under `groupsio/`: MIL-STD-188-110C and 110D, 141D,
STANAG 4538, 4539, 4591, RFC 8130, ITU-R F.763-5, the RSP2 Hi-Z, AGC and reference-clock
notes, the PC-ALE radio-control (MMI-RADIO, DLL-RADIO) specifications and its QRG guide.
The copy of 110D on uror differs from the one filed in the modem repo (different sizes and
checksums; both are Distribution A, dated 29 December 2017). Compare them before citing a
section number from either.

## The interfaces

1. **Channel audio.** What the channel cutter sends to everything after it: 8 kHz, 16-bit,
   mono, upper sideband, dial at 0 Hz. ALE uses 750 to 2500 Hz of it. The serial-tone modems
   need 300 to 3300 Hz flat. Whether 8 kHz audio is good enough for 256QAM is not known;
   stage 2 measures it before anything is built on it.
2. **Capture.** A WAV of one channel plus a JSON sidecar (trigger, times, clock fix). A
   capture in progress already holds the scanner on its window.
3. **Modem verdict.** One JSON object per burst: waveform, mode, start, end, carrier offset,
   quality, end-of-message seen, bytes. `m110a_rx` prints this today as `msg=` lines;
   `m110d_rx` gets the same shape.
4. **Traffic record.** A verdict joined to the ALE words around it (who linked, on which
   channel, when), stored in the LQA database beside the ALE tables.
5. **Test table.** `tests/run_all.sh` prints one row per test file set and compares it with
   `tests/baseline.json`. It exits non-zero when a row gets worse.
6. **Proofs report.** `tools/proofs_report.py` builds one page showing what every test
   file decoded to: the text, or the audio to play. Sets this repo cannot decode itself
   arrive as one JSON file each (with their audio) in the proofs inbox,
   `~/.local/share/greybeard-ale/proofs-inbox/`, written by the scorer that owns them.
   The page is published as a private artifact (Alex, 2026-11-22) and rebuilt as sets
   change. Test files only: no frequencies, no on-air traffic.
7. **STANAG 5066 client (SIS).** How the MARS message engine (appliance-core, listening
   on 127.0.0.1:4100) hands traffic to the 5066 node. It is a standard 5066 client over
   TCP port 5066 (IANA-registered), on the engine's own host. If the node runs on another
   host, that port is forwarded over the ssh link. Framing follows 5066 Annex A: sync
   0x90 0xEB, version, size, then one S_ PDU.
   - The client binds with S_BIND_REQUEST on SAP 3 (HMTP, Annex F Table F-1), with
     transmission mode ARQ.
   - It sends with S_UNIDATA_REQUEST (ARQ). The node answers S_UNIDATA_REQUEST_CONFIRM or
     S_UNIDATA_REQUEST_REJECTED.
   - The node delivers received traffic as S_UNIDATA_INDICATION.

   There is no S_DATA primitive. `sources/alex/PC-ALE/docs/STANAG_5066.md` lists one, and
   its type values are wrong. For the codes, use Wireshark's `packet-s5066sis.c`.

## What is most likely to bite

Each line names the test that pins it and the stage that owns it.

1. **Carrier offset.** ALE finds a station within ±500 Hz; `m110a_rx` captures ±37 Hz and
   `m110d_rx` ±30 Hz. An ALE link at +120 Hz followed by a 110A burst would decode the call
   and lose the message. Stage 2 passes the offset ALE measured to the modem. Test: T10 and
   T5 replayed at ±150 Hz.
2. **Lost samples inside a burst.** The radio source fills losses with zeros. Short for
   ALE; fatal for 256QAM. Test: T5 with 0.1 ms and 5 ms of zeros cut in. Stage 3.
3. **Gain steps and AGC during a burst.** The channel AGC is slow and the scanner steps the
   LNA between visits. Test: T5 and T10 with a 6 dB step mid-burst. Stage 2.
4. **Audio bandwidth.** Interface 1. Test: T5 through the channel cutter. Stage 2.
5. **Two things in one capture.** An ALE call, then data, then voice, in one file; or a
   long net cut into 300 s chunks. Test: a made capture with all three. Stage 2.

## Stages

### Stage 0. Close what is open

- **Clock.** Found 2026-11-22: the host's arrival times are not a clock. The driver's
  delivery delay wanders by tens of milliseconds (the timeline moved +177 ms in 34 min in
  one run and -15 ms in 4 min in the next), and the host clock itself is about 25 ms off
  on Wi-Fi NTP. So the spread of the fixes was measuring the host, not WWV. Samples are
  now timed by the radio's sample counter from the last WWV fix (`ClockFix::for_block`),
  and each new fix logs how far the counter was off (`count_err_ms` in the clock
  history). Exit: after an hour or more of scanning in one stream, the counter is within
  5 ms of the new fix once the TCXO's rate (about 1 ppm) is removed. If it is not, the
  driver drops samples at retunes without counting them, and retunes need bridging.
  Alex is adding a GPS with PPS to Gangleri as the truth to check this against.
  *2026-11-24: exit met; issue #1 is closed. In one unbroken scanner stream, three WWV fixes
  over 8.42 h, the middle fix sits 3.8 ms off the line of one fitted TCXO rate (0.857 ppm).
  So the counter loses no samples across retunes. Source: the closing comment on #1,
  https://github.com/Alex-Pennington/greybeard-ale/issues/1#issuecomment-7127579880.*
- **Radio input.** The stream callback is constant-time since ef73ced. Exit: 24 h with no
  timeline restart and the trace showing only small, filled losses.
- **ALE at the cliff.** Soft-decision Golay with a quality gate to match. Exit: 90 % of
  words at −7 dB (69 % today), 0 false in 30 min of noise, T1 not lower.
- **Voice trigger.** One day on air. Exit: false captures counted and under 5 a day.
- **Captures survive an engine restart.** Three net recordings lost their sidecar when
  the engine was redeployed mid-recording (`tools/repair_captures.py` finished them).
  Exit: the engine closes open captures when it is stopped, and the archive runs the
  repair before it lists.

### Stage 1. One test bed

- `tools/fetch_testdata.py`: pulls T5, T7, T8, T9 from uror into `local/testdata/` and
  checks each file's sha256 against a manifest kept on uror beside the data.
- `tests/run_all.sh` and `tests/baseline.json`: T1, T2, T3 at −6 and −7 dB, noise, T10.
  T7, T8 and T9 go in as rows that fail today, so the gap is visible in the table.
- Exit: one command on saga prints the whole table in under 20 minutes.

### Stage 2. Modems in the receive chain

- **Measure interface 1.** Turn T5 into wideband I/Q (`tests/make_iq.py`), run it through
  the channel cutter, score with `m110d_rx`. Do the same for T10. If the top QAM rates
  lose files at 8 kHz, the cutter gains a second, wider output for modems; the ALE path
  is not touched.
- **Verdicts on munin, at once.** When the engine closes a capture, it runs every modem's
  detector on it there (110A, Appendix D; Appendix C when it exists), with the ALE offset
  passed in. The hourly job on saga keeps only the archive and its verification.
- **Traffic records** into the LQA database, and a line in the health check.
- **End-to-end replay test.** Wideband I/Q holding an ALE call, a 110A message carrying
  MELPe, and a 110D burst from T5, on three channels of a test plan → `ale-scan --replay`
  → engine → capture → modems → MELPe → compare with what was sent. All on saga, no radio.
- Exit: the replay test passes for 110A 600L, 1200L, 2400L and 110D waveforms 3, 6 and 7;
  on air, every capture has a verdict within a minute of closing.

### Stage 3. Modems under real conditions (modem repo)

- **110D sync and equaliser** (a coordinator is running this). Exit: the rows of the
  standard's Table D-LXIV, on the Appendix E simulator.
- **110A voice modes, T7** (a second coordinator started 2026-11-22). The mode table has
  no entry for 2400 digital voice (D1,D2 = 7,7) and none for 75 bps (7,5 and 5,5), both
  in the standard's Table XI. First step: print the D1/D2 each Harris file carries.
- **110A on the new simulator.** The old channel code has measured faults (noise power
  taken over 24 kHz and over silence, fading without Doppler phase, an offset that makes
  two images). Re-measure 110A against its own performance table before quoting any
  110A figure.
- **Appendix C decoder, T8.** The payload of the two recordings is not known, so the pass
  test is end-of-message found plus a re-encode that matches the received symbols.
- Status, 2026-11-25 (110A, modem origin/master):
  - **Quality gate** (7aae91b, modem `docs/m110a-quality-gate.md`). `success` now needs every
    interleaver block of the message to clear a per-mode block threshold, as well as the
    first 1440 symbols. `m110a_rx` reports one message per preamble. On the CCIR set,
    transmissions with a wrong-byte success fell from 53 to 3 of 180, and exact transmissions
    with EOM from 118 to 111. On the fade suite, wrong-byte successes fell from 31 of 48 at
    59818c2 to 0.
  - **End detector** (542ac4d). A message ends at a power step that stays down 4 s, measured
    from its own audio, so a fade or a short lead-in no longer ends it. Net 300L bursts 1, 3
    and 4 decode in full with EOM.
  - **DFE.** The feed-forward taps are two-sided with a real 5-symbol decision delay, and the
    dummy-load 2400S bursts decode exact (1af44e2). The delay lines hold the right past at
    the data start and after block-boundary probes, with least-squares preamble taps
    (59818c2). The grid follows sender clock drift, ±36 ppm in loopback (a971177).
  - **Byte check** (`test/rx/reencode_check.py`). It scores each block per 8-frame window
    (8a9b719). It returns NOT VERIFIABLE where a one-byte error could not show at that
    block's SNR, and the truth labels of on-air captures are now unknown (548cc27). Proofs
    v17 (83f66f4) published the consequence: the check rules out about 8 or more wrong bits
    per block but not a few wrong bytes, and catches one wrong byte about 12 % of the time.
  - 110A on the new simulator, the Appendix C decoder and the T7 voice modes: no merge since
    2026-11-23 closes them. The 75 bps modes are now in the mode table (d787ae9; stage 11).

### Stage 4. Voice, end to end

The Harris radio's voice is known not to be standard MELPe. Recovering it is the task we
were given: the engineers who wrote it and the firmware source are lost (Alex, 2026-11-22).
The eight recordings in T7 and the published papers are all there is.

- **Read 2026-11-22:** the Harris modes are D1,D2 = 5,7 (600 bps BPSK), 5,6 (1200 bps QPSK)
  and 7,7 (2400 bps 8PSK), all short interleave. All 11 messages decode to payload bits.
  The 600 bps stream repeats every 60 bits, not the 54 of STANAG 4591. A 54-bit header is
  common to the messages.
- **Harris 600 bps voice format.** Recover the frame and its fields from the papers held
  (`Melp600_MILCOM 2001.pdf`, `Q8_1MELP600bps.pdf`) and the bitstreams, then decode to
  speech. First deliverable: a written format hypothesis, each statement marked as read,
  measured or inferred.
- **Harris 1200 and 2400 bps.** Settle by measurement whether these are standard frames
  after the header.
- **A speech measure that cannot be fooled.** Share of frames with a pitch is not enough
  (a coded buzz scores 0.98, shuffled frames still pass): add a measure of how the sound
  changes over time. Alex listens to the first decodes.
- **More recordings with known input** (the same audio at each rate, silence, a tone)
  would speed this up a great deal, if the owner of the radio can make them.
- Our own chain (standard MELPe over 110A) stays as it is: T10.
- Exit: T7 gives speech 8/8; T10 passes through the channel cutter; a voice capture on air
  yields a WAV and a "voice heard" record without anyone asking.

### Stage 5. WWV as the wire in the air (side branch)

- Record one WWV block as T11 and replay it as the clock's regression test.
- Per block and band, keep: carrier-to-noise, noise floor (in dBm once the gain table is
  applied), timing and its spread, fade depth and rate, Doppler spread.
- A receive-metrics report per station, band and hour, comparable between stations.
- A second RSP2 as a full-time WWV receiver would remove the 10-minute gaps. Not needed
  yet: ALE now decodes through the sync.

### Stage 6. Transmit

Needs a transceiver with CAT and an audio path.

Two steps, set by Alex on 2026-11-22:

- **6a. Into a dummy load.** The first transmit test. No ATO (authority to operate) is
  needed for it. Nothing is connected to an antenna.
- **6b. On the air.** Only after the ATO is granted. The ATO comes from the
  `tyr-mars-relations-orchestrator` session, and from nowhere else.

- ALE transmit audio from the modulator we already use for tests, scored by our own receiver.
- Link control: answer a call, the three-way handshake, LQA exchange, AMD. Timed from the
  WWV clock.
- Radio control and PTT. The MMI-RADIO definitions held cover the FT-991, FT-450D, TS-480
  and IC-F8101 families.
- 110A transmit and MELPe encode after the link (both exist as file tools).
- 6a exit: the whole exchange into the dummy load, with the RSP2 as monitor receiver,
  decoded by our own chain.
- 6b exit: call, link, a 110A message and MELPe voice in both directions with one other
  station, all in the traffic records.

### Stage 7. Held for later

- **3G ALE (STANAG 4538).** T9. First step is cheap: recognise the bursts and log "3G
  traffic heard". Decoding is its own project.
  *Moved to stage 9 on 2026-11-23: 3G ALE is now an appliance requirement, not held for
  later.*
- **Wideband 110D and 4G ALE.** Papers only, no test files: not planned.
  *2026-11-23: if the 110D requirement means Appendix D (stage 10, reading D), wideband
  110D stops being "not planned". 4G ALE is unchanged.* *Settled the same day: the
  requirement is Appendix A, so wideband 110D stays not planned.*
- **Shared filter bank on Gangleri.** When a plan needs more channels than the CPU has.
- **ALE-Lite source** (uror `groupsio/PC-ALE/`). Not in `sources/` yet; read it for
  decoder ideas when the ALE receiver is next opened up.

### Stage 8. STANAG 5066 with ARQ (appliance requirement)

**Decided** (Alex has read it, 2026-11-23): the 5066 node is built in greybeard-ale,
beside the modem. That covers the subnetwork interface (SIS), data transfer with ARQ, and
channel access through our ALE. The MARS message engine reaches it through interface 7.
The node's host is fixed when the transceiver's host is chosen (decision 1).
Until the node exists, appliance-core keeps sending through `gale-tx`, WAV to outbox.

- **SIS.** The server side of interface 7: framing, bind on SAP 3 with ARQ, unidata
  request, confirm, reject and indication.
- **Data transfer with ARQ.** The data PDUs, their acknowledgements and retransmission.
- **Channel access.** The node asks our ALE for a link and releases it afterwards (stage 6
  link control).
- **A two-way simulated channel.** This one has to be built. `hfchansim` and `m110d_chan`
  work on files today, but an ARQ test needs a live channel in both directions, with
  turnaround.
- Exit tests, in order:
  1. **SIS conformance.** Wireshark's s5066sis dissector decodes every frame the node and
     a test client exchange, with no malformed fields.
  2. **ARQ loopback.** Two nodes exchange a message through the two-way simulated channel.
     It arrives complete, and retransmissions recover the frames the channel drops.
  3. **Dummy load** (stage 6a). Same exchange, into the dummy load, with the RSP2 as the
     monitor receiver.
  4. **On the air** (stage 6b). Only after the ATO.
- Status, 2026-11-23: exit tests 1 and 2 pass on one host, over `s5066-channel`
  (measured; numbers in `docs/s5066-node.md`). Channel access and exit tests 3 and 4 are
  not started. The timers are set without a radio to measure (inferred).
  *2026-11-25: exit test 3 is split. Exit test 3a (split pass) is planned in
  `docs/s5066-6a-test.md`: each station's bursts are keyed into the dummy load in its own
  pass, and each node runs live offline on the other's RSP2 capture. Its harness passes on
  simulated captures, and it has not been keyed. 3a is a step toward exit test 3, not exit
  test 3 itself. Exit test 3 proper, a live two-way exchange, needs a second transmitter.*
- Status, 2026-11-25. The 2026-11-23 line above said channel access and exit test 3 were not
  started; both have moved:
  - **Link set-up** (3a15536). CAS-1 link set-up and tear-down (Edition 3), FULL RESET, and
    recovery when either end restarts (`docs/s5066-node.md`, "The link").
  - **The modem back end** (fabc99e). The node drives `m110_lan` as its 110D Appendix A DTE.
    Two nodes through two modems and an audio relay deliver 2048 bytes exact at 600S, clean,
    at 10 dB and at 6 dB (`docs/s5066-node.md`, "The modem back end"). The node reads the
    modem's carrier, raised at preamble sync (3482710, modem a9ca0e8). Lost-answer recovery
    fell from 84.9 to 52.6 s and lost-data recovery from 95.0 to 68.4 s.
  - **ALE channel access** (1ac3257, `docs/ale-link.md`). The node asks ale-link for a 2G ALE
    link before client data and releases it after. ALE, 5066 and the modems run end to end at
    10 and 6 dB, about 69 s to confirm, on simulated audio. With the modem back end, every
    D_PDU to a peer waits for an ALE link to it (d994497).
  - **Keying fixes** before the dummy load (5da86a6, `docs/ale-link.md`, "Measured,
    2026-11-24 (radio prep)"). The caller keys first after LINKED. ale-link holds off while
    its modem is keyed. Frame audio goes as one piece, with no gaps under load. Crossed CAS-1
    REQUESTs resolve to one link. Measured on one host: 0 blocks with both stations keyed in
    5 link-ups, against 2510 at the base.
  - **Streaming** (modem 018f0c6). `m110_lan` delivers each interleaver block to the DTE as it
    decodes. Under `tests/test_s5066_modem.py` on voror, the clean case confirms in 48.0 s
    against 63.2 s with the whole-burst decode. The node's timers stay set for whole-burst
    decoding (`ack_wait_tx_pct 100`, `link_timeout_ms 120000`). Source: modem
    `docs/m110a-streaming-rx.md`, "Measured".
  - **Exit test 3a** (b84f262, `docs/s5066-6a-test.md`). Keyed twice into the dummy load on
    2026-11-25; the pass mark was met on both runs (measured 2026-11-25, Tyr session
    tyr-ale-orchestrator-1124-0412). What 3a does not prove is in `docs/s5066-6a-test.md:197`:
    no live turnaround, no ARQ timing against a radio, no recovery on air, one radio path,
    600S only, ALE without LQA.
  - **Exit test 3 proper** (a live two-way exchange) needs a second transmitter, and is not
    run (`docs/s5066-6a-test.md:5-6`). **Exit test 4** waits for the ATO.
- Risks:
  - **ARQ turnaround across hosts.** Receive runs on Gangleri, and the node may run
    elsewhere. The link between them restarts in about 10 s, which is long enough to break
    a transfer.
  - **No fallback without munin.** If munin is lost, nothing takes over for the node.
  - **Edition.** The node's 5066 edition must match appliance-core's client, and that
    edition is not known yet.
  - **Throughput.** ARQ needs a 110A or 110D transmitter. Only 110A exists, and it has no
    75 bps mode (stage 3).
    *2026-11-24: 110A 75 bps is now an appliance requirement and is planned in stage 11.
    It is still not implemented in the modem.*
    *2026-11-25: 75S and 75L are now in the modem, transmit and receive (d787ae9), and in
    `m110_lan` (609cc4b). See stage 11.*
  - **5066 over 3G.** 3G (4538) has its own ARQ at the data-link layer, so whether 5066
    runs over 3G, and how its ARQ and 3G's interact, is a design point. It needs settling
    before stage 9 reaches transmit.

### Stage 9. 3G ALE (appliance requirement)

The requirement is MIL-STD-188-141 Appendix C, aligned with STANAG 4538 less FLSU. The
requirement text does not give the revision (141B, C or D): not determinable from it. The
appliance side's specification would answer it. Of the 141 revisions we hold only 141D.

1. **Burst recognition.** Find the 3G bursts (BW1 to BW6) in T9 and log "3G traffic
   heard". Exit: every burst in the 12 recordings is found and typed, with 0 false in
   30 min of noise.
2. **Decode.** Exit: the 12 recordings in T9 decode, and the result of each is on the
   proofs page.
3. **Transmit.** Exit: our 3G bursts, sent into the dummy load (stage 6a), are decoded by
   our own receiver. On the air only after the ATO (6b).

Status, 2026-11-25 (`docs/ale3g.md`):

- **Step 1, detect: merged** (196e211). T9: 39/39 bursts found and typed, 0 false. 0 in 30 min
  of noise, 0 on the 42 T1 vectors, 0 in 154 archived captures. Exit met.
- **Step 2, decode: merged** (ac93120). T9: 19 of 39 bursts decode with every check passing,
  and BW2 packets pass 22 of 30. Exit not met: the exit asks that the 12 recordings decode.
  Proofs v15 shows 3G ALE found and decoded (1ff9fae).
- **Step 3, generate: merged** (5cfb8bf). `ale3g-gen` writes BW5, BW3, BW2, BW1 and BW0 bursts
  as 8 kHz WAVs. Bursts regenerated from their decoded fields agree with the T9 recordings on
  99.1 % of data symbols, with fields equal 20/20 (`docs/ale3g.md:375`). Exit not met: the
  step was done "without a radio" (5cfb8bf), and no merge since records a 3G burst keyed into
  the dummy load.
- **Receiver robustness fixes: in work** on branch `fix/ale3g-robust-rx` (on saga, not
  merged into saga/main).

Inference: this is likely the critical path of the three requirements. No decoder exists,
the only test material is 12 recordings, and both 3G link set-up and 3G's own data link
have to be built before anything is sent.

### Stage 10. MIL-STD-188-110D Appendix A, the modem's LAN interface (appliance requirement)

**Settled 2026-11-23.** The requirement is Appendix A, the LAN interface between the modem
and a DTE, not the Appendix D waveforms. Source, as relayed in the session's dialog: the MARS
lists' development roadmap, msg 15737 (2025-12-16, ms-dmt-alpha: "MIL-STD-110D Appendix A,
LAN interface first using development team terminal tool and later updated MSC"; AFMARS NOSS
testing waits until Appendix A is implemented) and msg 19455 (2025-12-28: the AF-DMT
alternate baseline goes away once the Appendix A "LAN" interface is in place). The Sep 2026
"Waveforms M110 Rev D" thread is Appendix D waveform work and is not this requirement.

How it fits (the coordinator's call, 2026-11-23):

- **Where:** the modem repo (`pennington_m110a_demod`), as a new program beside the existing
  servers, whose protocols stay as they are. Both the TCP-based and the UDP-based protocols,
  since A.4.1 makes both mandatory. Port configurable, 3000 by default (A.4.2).
- **Waveforms behind it:** the ones the modem has. 110A transmit and receive; 110D 3 kHz
  receive. A parameter for a waveform we lack is refused through the appendix's own
  mechanism, never faked.
- **Who is the DTE.** A.4.1 allows one DTE at a time. In normal service the DTE is the 5066
  node (stage 8): appliance-core speaks 5066 to the node (interface 7), and the node drives
  the modem through Appendix A, so 5066's ARQ sits on top, as 110D's core text requires
  ("When an ARQ protocol is used it shall be in accordance with STANAG 5066"). For direct
  use (NOSS-style testing, a terminal tool), appliance-core or a test terminal may be the
  DTE instead, while the node is not connected.
- Exit tests, in order:
  1. **Conformance.** A test DTE exercises every implemented packet type over TCP and UDP,
     checked byte by byte against the appendix's field layout; a second DTE is refused.
  2. **Loopback.** Data sent by the DTE comes out as transmit audio; that audio fed back as
     receive audio delivers the same bytes to the DTE.
  3. **Under the 5066 node** (stage 8), then the dummy load (6a), then on air after the ATO
     (6b).
- Status, 2026-11-25 (`m110_lan` in modem origin/master; modem `docs/110d-appa-lan.md`):
  - **Exit test 1, conformance: passes.** `test/lan/appa_dte.py` (ctest `appa_lan_dte`, 78
    checks, 60835f2) covers TCP and UDP. A second DTE is refused on both the TCP data socket
    and the UDP control connection (`test/lan/appa_dte.py:464-465`). Checks are against the
    appendix text only; no other vendor's Appendix A equipment was available. "Passes" rests
    on the modem's ctest, 49 of 49 on the streaming branch and on origin/master 7aae91b (modem
    `docs/m110a-streaming-rx.md`, "Measured"); this update did not run it.
  - **Exit test 2, loopback: passes** in the same test, TCP 150 bytes and UDP 200 bytes back
    exact (`test/lan/appa_dte.py:529`, `:935`).
  - **Exit test 3: under the 5066 node, passes** on one host through an audio relay (fabc99e;
    stage 8). The dummy load: exit test 3a of stage 8 ran its 600S bursts through `m110_lan`
    and met its pass mark (stage 8 status). Inference: that is this step's dummy-load test
    for 600S only. On air waits for the ATO.
  - **DTE gaps closed** (a9ca0e8). Receive audio is never dropped (reader, scanner and
    decoder threads). Bursts are found by the 110A preamble, and CARRIER DETECTED goes up at
    sync (0.15 s). `--rx-low-quality` is off by default.
  - **75 bps** (609cc4b). 75S and 75L both ways. The rate is set by the modem's `--mode`,
    since the appendix gives the DTE no rate select. A sliding 75 bps finder runs only when
    configured for 75 bps (idle CPU 7 % against 2.6 %). Measured (`appa_lan_75`): 60 bytes
    exact clean and at -6 dB, CARRIER DETECTED 0.95 to 1.14 s after the preamble.
  - **Streaming delivery** (018f0c6). Each interleaver block goes to the DTE as it decodes.
    For a 32 s 600S burst fed in real time on saga, the first data arrives 29.3 s before the
    burst ends and the last 0.30 s after, against 10.8 s and 11.8 s after with the
    whole-burst decode (modem `docs/110d-appa-lan.md`, "Data during the burst"). 75 bps bursts
    are still decoded whole (modem `docs/m110a-streaming-rx.md`, "Measured").
  - Not built: the 110D receiver behind the interface, synchronous and async standard modes,
    transmit underrun, and configuration change during a connection (modem
    `docs/110d-appa-lan.md`, "Not implemented").

*Kept from before the reading was settled (2026-11-23):*

The requirement text says "Appendix A". In 110D, Appendix A is the LAN modem interface, but
an appliance requirement may mean either of two waveform appendices. Which one is meant is
**open**. Alex is asking the appliance side (2026-11-23). This plan does not choose.
Appendix contents as read 2026-11-23. The two copies of 110D we hold differ, so check both
before citing a section number.

| Reading | What 110D defines there | What it would need here |
|---|---|---|
| A, as written | Optional LAN modem interface: the DTE drives the modem over TCP (port 3000 suggested), one DTE at a time | Build the LAN interface on the modem (modem repo). The waveforms behind it are those we already have |
| C | 3 kHz high-rate waveforms | A decoder: T8 scores 0/2 today (stage 3, Appendix C decoder) |
| D | Wideband, up to 48 kHz | Waveforms wider than 3 kHz. Today we have only 3 kHz WID 0 to 13, receive only, from files, not proven through the RSP2, and no 110D transmit. Inference: wider channels also need a wider output from the channel cutter (stage 2) |

*Exit: set when the reading is settled.* (Superseded the same day by the exit tests above.)

### Stage 11. MIL-STD-188-110A and STANAG 4415 at 75 bps (appliance requirement)

**Requirement** (Alex, 2026-11-24, from Steve, AAM400): "the appliance must support
MIL-STD-188-110A and STANAG 4415 at 75 bps". The scope Alex set: transmit and receive, plus
75 bps over the `m110_lan` Appendix A link the MARS core uses (stage 10). The result goes on
the proofs page (interface 6), so Steve can see where it stands.

On the MARS core side, as Alex relayed it on 2026-11-24 (not measured here):

- `gale-tx` was planned to write 110A WAVs from 75 to 4800 bps.
- On 2026-11-23 the `m110_lan` Appendix A interface refused 75 bps.
- No 75 bps receive decode has been seen.

Measured here:

- The modem refuses both 75 bps modes in both directions. In `pennington_m110a_demod`
  origin/master a9ca0e8, `api/modem_tx.cpp:72-74` and `api/modem_rx.cpp:132-135` return
  `NOT_IMPLEMENTED` ("M75 modes not yet supported") for `M75NS` and `M75NL`.
  *Superseded 2026-11-24: modem merge d787ae9 adds 75S and 75L, transmit and receive. See the
  status below.*
- `m110_lan` is the stage 10 program, `m110_lan/main.cpp` in the modem repo.
- Standards: neither this repo nor the modem repo holds a copy of STANAG 4415. 110C is on
  uror (see "Standards and notes held" above), and the modem repo has 110D in
  `docs/standards/MIL-STD-188-110D.pdf`.

Steps and exit tests, in order:

1. **110A 75S and 75L, transmit and receive, in the modem repo.** Work started 2026-11-24
   on modem branch `feat/m110a-75bps`. Exit: loopback exact for 75S and 75L; AWGN and
   Watterson curves measured on the new simulator (stage 3); the receiver detects 75S and 75L by itself (the D1,D2 values
   7,5 and 5,5, Table XI, stage 3), with no mode given to it.
2. **STANAG 4415.** Establish what 4415 adds to 110A 75 bps. Exit: a written comparison,
   each statement marked as read, measured or inferred. Anything that cannot be read is
   marked NOT DETERMINABLE, with the document that would settle it named: a copy of
   STANAG 4415, which we do not hold.
3. **`m110_lan` carries 75 bps (Appendix A).** Exit: a DTE sends and receives 75 bps
   through it.
4. **`gale-tx` writes 75 bps.** Exit: its 75S and 75L WAVs decode exactly with our own
   receiver.
5. **Proofs page.** Exit: the page shows the 75 bps status, one row for each of steps 1
   to 4 and the dummy-load test, with what decoded.
6. **On a radio.** The dummy load first (stage 6a), then on air only after the ATO (6b).
   Exit: a 75 bps message, sent and received, decoded by our own chain.

Status, 2026-11-25 (modem `docs/m110a-75bps.md` on origin/master, unless cited otherwise):

- **Step 1, 75S and 75L transmit and receive: merged** (modem d787ae9; the 4415 receiver work
  is 5de9f3f).
  - Loopback is exact in AUTO and forced, and AUTO reads D1,D2 7,5 and 5,5 (ctest `test_m75`,
    31 cases, "Measured"). MS-DMT's own 75S and 75L recordings decode exact.
  - AWGN and fading are measured on hfchansim: every seed exact from -8 dB AWGN for both
    modes, and from -2 dB (75S) and -4 dB (75L) at the Table XVI 75 bps condition
    ("Robustness against SNR").
  - The exit asks for the curves "on the new simulator (stage 3)". hfchansim's Doppler is
    not Appendix E's, and settling 1e-5 "needs about 1e6 bits on an Appendix E simulator
    (`m110d_chan`)" (same section). Inference: that part of the exit is not met.
    *Superseded 2026-11-25: the inference was wrong. Those were only the earlier curves; the
    4415 work ran on the Appendix E model (next item).*
  - The exit asks for the curves "on the new simulator (stage 3)". The 4415 measurements
    (5de9f3f) meet that. `m75_ber` runs ModemTX through "the Appendix E channel
    (`src/channel/appe_channel.h`, the model `m110d_chan` runs)" into ModemRX ("How it was
    measured", modem `docs/m110a-75bps.md:456-457`). The new ctest `m75_fading_check`
    (`test/m75/fading_check.cpp`, `CMakeLists.txt:180`) validates that model's Doppler from
    0.5 to 50 Hz and its two-path 10 ms channel, with every check passing at double length on
    2026-11-24 (`docs/m110a-75bps.md:470-484`). On it, two paths 10 ms apart decode with 0
    errors from 0.5 to 50 Hz, and the 2 and 20 Hz rows give 0 errors in 396000 bits. The
    Table XVI reference row (5 ms, 5 Hz, 2 dB) gives 0 errors in 86400 bits, under 4.3e-5,
    "1e-5 not shown at this count" ("Measured against the targets").
  - Through `m110a_rx`, 75 bps decodes exact only to -7 dB (75S) and -6 dB (75L), and its
    scan finds no preamble below about -8 dB. ModemRX alone reaches -9 dB ("Not done").
- **Step 2, STANAG 4415: written comparison merged** (5de9f3f, "STANAG 4415 (secondary)"). The
  4415 waveform is the 75 bps waveform (read, primary: 110D §5.3.4). What 4415 adds is
  receiver performance, and its text is not held: NOT DETERMINABLE in its exact form; a copy
  of STANAG 4415 or AComP-4415 would settle it. Against the secondary targets ("Measured
  against the targets"):
  - **met:** AWGN -9 dB; two equal paths 10 ms apart, 0.5-50 Hz; sync at 2 and 20 Hz;
    swept CW, FSK and up to 4 tones at -40 dB;
  - **not met:** co-channel 4415 at SIR -6 dB, 4 of 72 messages lost;
  - **not shown:** voice at -25 dB, point 8.1e-5 but the bound 1.4e-4 against 1e-4.
- **Step 3, `m110_lan` at 75 bps: merged** (modem 609cc4b). Exit met: a DTE sends and
  receives 75S and 75L (ctest `appa_lan_75`). Stage 10 status gives the figures.
- **Step 4, `gale-tx` at 75 bps: merged** (d5364b9). Exit met: its 75S and 75L WAVs decode
  with our receiver, loopback 54/54 (`docs/gale-tx.md`).
- **Step 5, proofs page:** version 16 adds the 75 bps section with each step's status, and
  MS-DMT's 75 bps reference recordings decode 2/2 (4204101). Versions 18 and 19 add the 4415
  secondary targets met and not met, the off-air 75L recording result and the -9 dB
  success-flag limit (42a12f0). Version 17 is the 300L byte-check correction (83f66f4; stage
  3).
- **Step 6, on a radio:** no merge in either log records a 75 bps key into the dummy load.

## Order

Running in parallel now: stage 0 (this session), 110D sync (first coordinator), Harris
voice modes (second coordinator). Next here: stage 1, then the first item of stage 2,
because it decides the audio interface everything else stands on.
*Superseded 2026-11-25. That line was written on 2026-11-22. Since then `PROGRESS.md`
records three orchestrator wraps (tyr-ale-orchestrator-1122-1408, -1123-ad42 and
-1124-0412). Stage 1 is done: issue #4 closed 2026-11-22 (`tests/run_all.sh`;
`PROGRESS.md`, 2026-11-23 wrap). Stage 2 is done: issue #5 closed 2026-11-22 (cutter
sideband fix, end-to-end replay, `ale-engine --on-capture` verdicts; same wrap). Stage 0's
clock exit is met: issue #1 closed 2026-11-24 (stage 0 above). The 110D sync and Harris
voice-mode work is in stage 3's status above. The newest wrap names the next brief,
`greybeard-chain-brief-2026-11-25.md`. Which sessions are running in
parallel now is NOT DETERMINABLE from `PROGRESS.md` and the git log, which record merged
and wrapped work, not work in flight. A live session list, read at the time, answers
it.*

The path to done: 0 → 1 → 2 → 110A voice modes → 4 → 6.

The appliance requirements (stages 8 to 10) depend on stage 6 for anything on air. Stage 9's
first step (burst recognition) and stage 8's SIS conformance and simulated channel need no
radio, so either can start alongside. Stage 10's conformance and loopback need no radio
either; it is under way in the modem repo (2026-11-23).
*2026-11-24: stage 11 joins them.* Its steps 1 to 5 need no radio. Step 1 is under way in
the modem repo, and steps 3 and 4 wait for it. Step 6 depends on stage 6 like the others.
*Superseded 2026-11-25: stage 11 steps 1 to 5 are done (modem d787ae9, 5de9f3f, 609cc4b;
d5364b9; proofs v16, v18 and v19, 4204101 and 42a12f0; see the stage 11 status). Step 6, on a
radio, is not started.*

## Decisions that are Alex's, when reached

1. Stage 6: which transceiver and host. (The ATO for 6b is not asked here: it is granted
   by `tyr-mars-relations-orchestrator`.) The choice of host also places the 5066 node
   (stage 8).
2. Whether to run the MS-DMT and PC-ALE Windows builds from the groups as reference
   signal sources. They are programs, not data.
3. Stage 5: a second RSP2.
4. Stage 10: which 110D appendix the appliance means (A, C or D). Being asked of the
   appliance side, 2026-11-23. *Reached the same day: Appendix A (see below).*

Reached:

- 2026-11-23: the STANAG 5066 node (SIS, ARQ, channel access to ALE) is built in
  greybeard-ale, beside the modem (stage 8).
- 2026-11-23: the 110D requirement is Appendix A, the modem's LAN interface (stage 10).
- 2026-11-24: the appliance must support 110A and STANAG 4415 at 75 bps, transmit and
  receive, and 75 bps over the `m110_lan` Appendix A link, with the result shown on the
  proofs page (stage 11).

## Not known

- No 110A has been heard on air yet. T7 is the only real-radio serial-tone voice we hold.
  *Superseded for 110A on 2026-11-23: a 150L message was decoded on air from the RSP2, every
  block passing the byte check (`PROGRESS.md:39`; proofs v13, b57fbf5). Whether a real-radio voice transmission
  has been heard since: NOT DETERMINABLE from the merges read.*
- What a 110B Appendix C (STANAG 4539) transmission heard on a net carries. One was heard on
  2026-11-25 (Tyr session tyr-ale-orchestrator-1124-0412). We have no Appendix C decoder
  (stage 3), so its content is not known.
- The net schedule may be an hour off; net recording is paused until the checkerboard is
  confirmed.
- Which rate and interleaver the Harris codes mean. Read 2026-11-22: the 2400 file carries
  D1,D2 = 7,7 (2400 digital voice, Table XI); the 600 files carry 5,7 and the 1200 files
  5,6, which the standard reserves for application-specific use. Only the file names tie
  them to 600 and 1200 bps.
- Whether the clock's remaining 25 ms spread is one fault or several.
- Which 5066 edition appliance-core's client speaks (stage 8).
- Which revision of 141 (B, C or D) the 3G requirement means (stage 9).
- ~~Which 110D appendix the "Appendix A" requirement means (stage 10).~~ Settled
  2026-11-23: Appendix A.
