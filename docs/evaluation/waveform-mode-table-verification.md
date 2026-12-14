# Waveform mode table: adversarial check

Date: 2026-12-11. Checked by Claude (thread "Adversarial check of the waveform mode table").

Of 32 claims checked, 5 are refuted, 4 are partly right, 22 are confirmed (several with gaps noted) and
1 could not be checked here (the T5 recordings).
The refuted cells: Harris live receive, Harris harness coverage, the App C family label, the App C
recording score, and 5066's "any 110A mode, chosen per burst".

## What was checked, and against what

- **Code:** saga main as of a8474501 (2026-12-11 10:37Z), the newest saga main snapshot on GitHub. It
  is the second parent of `codex/t9-5066-drc-3`'s merge 4f675c35 ("Merge saga main into the DRC
  work"). GitHub `main` (5ac0bd11) is 298 commits behind it; its 6 commits that a8474501 lacks are the
  board-status workflow and the evaluation list (PR 189), none of which touch modes. Line numbers
  below are a8474501's unless a branch is named.
- **DRC branch:** `codex/t9-5066-drc-3` at 6f2f820d.
- **Open PR 207** (harness targets): changes no mode list or coverage in this table. Its only service
  table change is the amateur park channel.
- **Bench runs**, in a Linux container: built `m110_lan`, `m110a_tx`, `m110a_rx`, `m110d_tx`,
  `m110d_rx`, `m110a_tx_file`, `appc_rx`, `appc_tx`, `test_appc` from a8474501 and ran them. Live
  receive was tested by feeding a 48 kHz WAV into `m110_lan --rx-in -` and reading its Appendix A
  DATA frames with `tools/live_110a.py`'s `Dte` class, the way the station's live receiver does.
- **Not reached:** the stations, saga and munin (no access from here, and Tyr owns the stations),
  and the T5, T7 and T8 recordings (they live on munin and uror). For those, the repo's
  `tests/baseline.json` and docs are the evidence, and the verdict says so.

Verdicts: **CONFIRMED** (true as written), **PARTLY** (true in part, or true but leaves out
something that changes the reading), **REFUTED** (false), **UNVERIFIABLE-HERE** (needs a station or
recording this check could not reach).

## The table as given

| Family | Modes | Transmit program | Receive program | Station send path (SIS) | Live receive on the station | Harness coverage |
|---|---|---|---|---|---|---|
| 110A serial | 75–2400 S/L, 4800S | m110a_tx_file via gale-tx; m110_lan | m110_lan (detects mode from the preamble), m110a_rx | yes, but only the modes in the service table: amateur lists 600S, 75S, 75L, 1200S | yes | choice 6's payload-modes step sends only the table's 4 modes. 5066 runs at 600S only until the DRC branch merges |
| 110A Harris | 600H, 1200H | m110a_tx | m110a_rx | gale-tx can render them; no table lists them | no | none |
| 110B/C App C (16/39-tone, 3200 bps) | 3200 L/VL… | appc_tx exists in third_party/m110b-appc | appc_rx, recorded decode only | no: gale-tx has no App C waveform | no (recordings on munin only) | T8 test set: 1 of 2 recordings decode |
| 110D App D | WID 0–13, US/S/M/L interleave, 75–16000 bps | m110d_tx; m110_lan --mode D\<wid\>\<il\> | m110d_rx; m110_lan 110D receive | no: gale-tx refuses --waveform 110d | only if m110_lan starts in a D mode; nothing selects it | T5 interop set (60 recordings, 60/60 receive); T1 WID 0 poor-channel case |
| 5066 over 110A | any 110A mode, chosen per burst | codex/t9-5066-drc-3 (complete, unmerged) | same | via ARQ | yes | 600S only on main |

## Verdicts by row

### 110A serial

| Cell | Verdict | Evidence |
|---|---|---|
| Modes: 75–2400 S/L, 4800S | CONFIRMED | `tools/gale_tx.py:58-59` STANDARD lists 75S–2400L and 4800S; 4800L is refused. `m110_lan/main.cpp:122-126` kModes is the same set. |
| Transmit: m110a_tx_file via gale-tx; m110_lan | CONFIRMED | `tools/gale_tx.py:55` uses `m110a_tx_file`. `m110_lan` transmits only for ARQ, through `tools/appa_tx.py` (units `scripts/units/gale-appa-tx*.service`). Bench: `tests/gale_tx_loopback.py` passed, every mode bit-exact clean and noisy. |
| Receive: m110_lan, m110a_rx | CONFIRMED | Live: `tools/live_110a.py:369-371` runs `m110_lan`; it finds the mode from D1/D2 (`m110_lan/main.cpp:1769-1783`). Recordings: `tools/gale_rx.py:8795-8798` runs `m110a_rx`. |
| Send path: table modes only; amateur lists 600S, 75S, 75L, 1200S | CONFIRMED, with two gaps | `plans/services/amateur.json:20`; `tools/gale_rx.py:6438-6476` and `6505` refuse a mode not in `payload_modes`. Left out: a send with no mode goes at the default 600S (`tools/gale_rx.py:315`, `6489`), and the table's `voice_modes` also send (600V/1200V/2400V, below). ARQ sends ignore the table and go at 600S (`tools/gale_rx.py:6516-6521`, `tools/appa_tx.py:60`). |
| Live receive: yes | CONFIRMED in code | Units `gale-live-110a-ft897d.service` and `gale-live-110a.service` run `live_110a.py`. Not run on the stations here. |
| Harness: choice 6 sends only the table's 4 modes | CONFIRMED, incomplete | `tools/payload_modes_leg.py:1-40` sends each `payload_modes` entry in table order. Left out: T0's `gale_tx` loopback covers every 110A mode, 4800S included (`tests/run_all.py:232-244`, baseline `gale_tx.checks_ok` 54/54). |
| 5066 at 600S until the DRC branch merges | CONFIRMED | `tools/appa_tx.py:60` `MODES = {"600S": (600, 360)}`; other modes refused at `69-70` and `294`. |

### 110A Harris (600H, 1200H)

| Cell | Verdict | Evidence |
|---|---|---|
| Modes: 600H, 1200H | CONFIRMED | `tools/gale_tx.py:60`. |
| Transmit: m110a_tx | CONFIRMED | `tools/gale_tx.py:56`, `136-145`; gale-tx renders both through `m110a_tx` (bench: exit 0). |
| Receive: m110a_rx | PARTLY | True, and `m110_lan` decodes them too (`m110_lan/main.cpp:1776-1777` maps D1/D2 5,7 and 5,6 to 600H and 1200H). |
| Send path: gale-tx can render them; no table lists them | CONFIRMED, with a note | No service table lists 600H or 1200H. But the amateur table's `voice_modes` melpe-600 and melpe-1200 send 600V and 1200V (`tools/gale_voice.py:101-108`), and 600V/1200V use the same D1/D2 codes as 600H/1200H (`src/m110a/brain_preamble.h:80-100`: 5,7 and 5,6 are 600V and 1200V in 110D Change 1 Table XI; 600H/1200H are "Legacy Harris receive alias"). The waveforms differ (bench: 600V and 600H WAVs are uncorrelated), but every receiver here reports a 600V burst as 600H. |
| Live receive: no | **REFUTED** | The station's live receiver is `m110_lan` started with no `--mode` (`tools/live_110a.py:369-371`). Bench: that `m110_lan` decoded a gale-tx 600H burst and a 1200H burst byte-exact (144 of 144 bytes each). Its carrier report gives rate 600 bf 360 and rate 1200 bf 720, so gale-rx's heard list labels them 600S and 1200S (`tools/gale_rx.py:440-460`): received, but under the wrong name. Live forwarding drops only bursts the modem rejected (`tools/gale_rx.py:6240-6262`). |
| Harness: none | **REFUTED** | T0's `gale_tx` loopback sends and decodes 600H and 1200H, clean and noisy (`tests/run_all.py:232-244`; bench run passed). T7 is Harris RT-1694D MELP over serial tone, 8 recordings, `T7.bits` 8/8 and `T7.speech` 3/8 in `tests/baseline.json`. Choice 6's voice step keys MELPe 600 and 1200 on 600V and 1200V, the same preamble codes (`tools/voice_leg.py:1-30`, `430-450`). |

### 110B/C Appendix C

| Cell | Verdict | Evidence |
|---|---|---|
| Family: 16/39-tone, 3200 bps | **REFUTED** | Appendix C here is the single-tone serial waveform: 2400 symbols/s on one 1800 Hz carrier (`third_party/m110b-appc/docs/SPEC-NOTES.md:10`). 16-tone and 39-tone are the 110B parallel-tone appendices, which this repo does not implement. |
| Modes: 3200 L/VL… | PARTLY | The program covers 3200–12800 bps with US to VL interleavers (`SPEC-NOTES.md:29-30`), 31 modes in the loopback test. The T8 recordings are 3200 bps long and very long. |
| Transmit: appc_tx exists | CONFIRMED | Built from `third_party/m110b-appc/CMakeLists.txt:174-191`. It writes test WAVs only (README); nothing on a station calls it. |
| Receive: appc_rx, recorded decode only | CONFIRMED | `tools/gale_rx.py:8743-8770` runs `appc_rx` on recordings; no live App C receiver exists. |
| Send path: no, gale-tx has no App C waveform | CONFIRMED | `tools/gale_tx.py:213` `choices=("110a","110d")`; bench: `--waveform appc` exits 2, invalid choice. |
| Live receive: no (recordings on munin only) | PARTLY | No live receive is right. "Munin only" is right for amateur recordings only: `docs/recorded-decode-worker.md:1-30` says other services' recordings keep their local decode on the station. |
| Harness: T8, 1 of 2 decode | **REFUTED** | `tests/baseline.json` `T8.decoded` is 2 of 2 (remeasured 2026-11-26); `third_party/m110b-appc/docs/RESULTS.md:199-207` says "T8 scores 2/2". The 1/2 comes from stale lines in `docs/integration-plan.md:109` and `PROGRESS.md:1351`. Left out: the `appc` unit test runs every mode in loopback (bench: 31/31 exact, `tests/run_all.py:358-365`). Recordings not replayed here (on uror). |

### 110D Appendix D

| Cell | Verdict | Evidence |
|---|---|---|
| Modes: WID 0–13, US/S/M/L, 75–16000 bps | CONFIRMED | `src/m110d/appd_tx.h:65-68` (WID 0 75 bps to WID 12 16000 bps; WID 13 is 2400); WID 0 has no ultra-short (`appd_tx.h:70-80`). |
| Transmit: m110d_tx; m110_lan --mode D\<wid\>\<il\> | CONFIRMED | `m110d_tx/main.cpp:3-5`; `m110_lan/main.cpp:128-155` parses `D<wid><U|S|M|L>`. Bench: `m110d_tx` WID 3 short decoded by `m110d_rx`, 144 bytes with EOM. |
| Receive: m110d_rx; m110_lan 110D receive | CONFIRMED | Bench: `m110_lan --mode D3S` received the same burst byte-exact. |
| Send path: gale-tx refuses --waveform 110d | CONFIRMED | `tools/gale_tx.py:154-156`, bench exit 2. Its message is stale: it says the modem has "no 110D transmitter", but `m110d_tx` exists. |
| Live receive: only if m110_lan starts in a D mode | CONFIRMED | `rx_110d` is set only at startup (`m110_lan/main.cpp:2660`, `2670`); the 110D receiver returns at once without it (`2480`); a mode change does not touch it (`446-449`). `live_110a.py` passes no `--mode`. Bench: default `m110_lan` delivered 0 bytes of a 110D burst. |
| Harness: T5 60/60; T1 WID 0 poor | T5 UNVERIFIABLE-HERE; T1 CONFIRMED | T5: `tests/baseline.json` agrees (`T5.pass` 60/60, `T5.cutter` 60/60); recordings not replayed here. T1: `tests/test_m110d_wid0_poor.py`, run by `tools/agent_walk.py:1670`, `3706`. |

### 5066 over 110A

| Cell | Verdict | Evidence |
|---|---|---|
| Modes: any 110A mode, chosen per burst | **REFUTED** | On the DRC branch `tools/appa_tx.py:60-62` allows 75–2400 S/L only: no 4800S, no Harris. `m110_lan`'s new local mode command refuses D modes and rates above 2400. And per-burst choice runs only when `s5066-drc-enabled = 1` (`tools/arq_ctl.py:361` default 0, `882` forces 0 unless the air is radio, `1490`); no station config in the repo sets it. |
| Transmit: codex/t9-5066-drc-3, complete, unmerged | PARTLY | Unmerged: confirmed (not an ancestor of GitHub main or a8474501). Complete: its tests pass here (`tests/test_appa_tx.py` 16 OK, `tests/test_arq_ctl.py` 47 OK), but nothing turns DRC on. The transmit program is `m110_lan` driven by `appa_tx`; the branch is not a program. |
| Receive: same | CONFIRMED | Receive is the live `m110_lan` in `live_110a.py`, which already reads the mode from each preamble. |
| Send path: via ARQ | CONFIRMED | `tools/gale_rx.py:6516-6521` hands ARQ sends to `arq_ctl`, which keys through `appa_tx` (`tools/arq_ctl.py:582-587`, `633`). |
| Live receive: yes | CONFIRMED in code | Same live receiver as 110A serial. Not run on the stations here. |
| Harness: 600S only on main | CONFIRMED | `tools/appa_tx.py:60` on a8474501. |

## Corrected table

| Family | Modes | Transmit program | Receive program | Station send path (SIS) | Live receive on the station | Harness coverage |
|---|---|---|---|---|---|---|
| 110A serial | 75–2400 S/L, 4800S | m110a_tx_file via gale-tx; m110_lan via appa_tx for ARQ | m110_lan live (mode from the preamble); m110a_rx on recordings | only the service table's `payload_modes` (amateur: 600S, 75S, 75L, 1200S); no mode given sends 600S; ARQ sends 600S whatever the table says | yes | choice 6 sends the table's 4 modes; T0 gale-tx loopback covers every mode. 5066 at 600S on main |
| 110A Harris | 600H, 1200H | m110a_tx via gale-tx | m110_lan live; m110a_rx | gale-tx renders them; no table lists them. Amateur voice modes send 600V/1200V, which share their preamble codes | yes: decoded byte-exact, but labelled 600S/1200S in the heard list | T0 gale-tx loopback (600H, 1200H); T7 Harris voice recordings 8/8 to bits, 3/8 to speech |
| 110B Appendix C (single tone, 3200–12800 bps) | 31 modes, US to VL interleave; T8 is 3200 L and VL | appc_tx in third_party/m110b-appc, test WAVs only | appc_rx, recordings only | no: gale-tx has no App C waveform | no live receive; recordings decoded on munin (amateur) or on the station (other services) | appc unit loopback 31/31; T8 2 of 2 |
| 110D Appendix D | WID 0–13, US/S/M/L interleave (no US at WID 0), 75–16000 bps | m110d_tx; m110_lan --mode D\<wid\>\<il\> | m110d_rx; m110_lan 110D receive | no: gale-tx refuses --waveform 110d (with a stale reason) | only if m110_lan starts in a D mode; nothing selects it | T5 60/60 (baseline, not replayed here); T1 WID 0 poor-channel case |
| 5066 over 110A | 600S on main; 75–2400 S/L chosen per burst on the DRC branch, only when `s5066-drc-enabled = 1` | m110_lan via appa_tx; DRC in codex/t9-5066-drc-3 (unmerged, tests pass, off by default) | m110_lan live | via ARQ | yes | 600S only on main |

## What the table leaves out

1. **110A digital voice.** 600V, 1200V and 2400V (`tools/gale_tx.py:61`) are sent by the amateur
   table's `voice_modes` through gale-tx `--digital-voice`, and Codec2 700C rides on 1200S. Choice 6's
   voice step keys all four. They need a row.
2. **Recorded decode on the station and munin.** 110A (`m110a_rx`), 110D (`m110d_rx --stream`) and
   App C (`appc_rx`) all decode recordings (`tools/gale_rx.py:8743-8798`). So 110D is received from
   recordings even though live 110D is off; the table says only "live".
3. **The heard-list label for Harris and 600V/1200V bursts.** Live receive names them 600S/1200S.
4. **DRC is off after merge** unless a station config sets `s5066-drc-enabled = 1`.
5. **Stale text the table may have drawn on.** gale-tx's 110D refusal message,
   `docs/integration-plan.md:91` and `:109` (App C "no decoder", T8 1/2) and `PROGRESS.md:1351`.
6. **2G and 3G ALE waveforms** are outside the table; fine if the table means data modes only.
7. **Which code it describes.** GitHub main is 298 commits behind saga main; this check used
   a8474501.

## Bench commands, for rerunning

```
python3 tools/gale_tx.py --waveform 110d ...        # exit 2, stale "no 110D transmitter"
python3 tools/gale_tx.py --waveform appc ...        # exit 2, invalid choice
python3 tests/gale_tx_loopback.py                    # PASS, every 110A and Harris mode
python3 tools/m110a_check.py --rx <600H/1200H/600V/1200V WAV>
m110d_tx (WID 3 short) | m110d_rx                    # 144 bytes, EOM
m110_lan --rx-in - [--mode D3S] < burst.wav, read with live_110a.Dte   # byte-exact; 0 bytes without --mode for 110D
build/test_appc                                      # loopback 31/31 modes exact
python3 tests/test_appa_tx.py; python3 tests/test_arq_ctl.py   # on codex/t9-5066-drc-3: 16 OK, 47 OK
```
