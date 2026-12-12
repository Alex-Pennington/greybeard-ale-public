# Power primitive and first adapters: roadmap

Draft 5, 2026-12-12. Decisions D1 to D6 were made by Alex on 2026-12-12; they are in section 6. Repo facts were read on 2026-12-12 from greybeard-ale-public main 4a58ad9 and phoenix_nest_mars feat/appliance-core 81dd1c2. Repo: greybeard-ale-public.

Every fact below is marked **checked** (read in the repo or a past session on 2026-12-12) or **unchecked** (not measured or not read). The decisions D1 to D6 were made by Alex on 2026-12-12 and are in section 6.

## 1. What exists today

| Item | State | Where | Mark |
|---|---|---|---|
| Characterization row "Power" | Exists. Status `no-script`, waits on "us": "the power-management primitive does not exist yet" | `templates/station-characterization/checklist.json:76-81`, `tools/station_char.py:614` | checked |
| Profile field | `power.ups`: `unknown`, `none`, `present`. Nothing else about power | `templates/station-characterization/profile.schema.json:59-60` | checked |
| Pre-stage-8 claim 2.18 | "What the power primitive must report, and when." No pass line yet (Group D) | greybeard-ale `docs/evaluation/pre-stage-8-evaluation-list.md`, via the Dec 10 test-harness paper | checked (paper), file itself unchecked (private repo) |
| UPS issue | Public #42, "[#129] Feature request: power management primitive, with a UPS service and controlled shutdown". Private #129 is on the ROADMAP's before-stage-8 list (item 9) | `ROADMAP.md:39`; issue #42 (2026-12-07) | checked |
| C1000 issue | Public #81: read-only SolixBLE service writes a NUT `dummy-ups` state; `upsmon` makes the shutdown call; never calls output on/off; low battery 20 % default; stale after 120 s | issue #81 (2026-12-11) | checked |
| Pattern to copy | Tuner: "The tuner should be a primitive" (Alex, 2026-12-03). Station part knows no tuner; device part fills a small interface (`TuneTarget`); tests use `FakeTarget` | `docs/ldg-tuner.md:67-83`, `tests/test_ldg_tune_walk.py:242` | checked |
| NUT in the repo | None. No `upsc`, `upsmon` or NUT unit in `deploy/`, `scripts/` or `tools/` | grep, main 4a58ad9 | checked |
| Power hardware per station | Not recorded. Gangleri, Har and the DRAWS Pi have no power entry in their station maps | `deploy/stations/*.map` | checked (absent) |

Hardware known from other channels:

| Device | Status | Link to a computer | Mark |
|---|---|---|---|
| Anker SOLIX C1000 (A1761), 1056 Wh LiFePO4 | Named in #81 (2026-12-11) as a second UPS option | Bluetooth only, through SolixBLE (MIT). No USB UPS link. WiFi talks only to Anker's cloud | #81 names SolixBLE's C1000 class; reading this unit with it: unchecked |
| Temgoot 4S LiFePO4 pack (shack UPS) | BMS and display dead after water; cells fine | Candidate BMS: Overkill Solar Pathfinder 4S, USB-C serial, API about half documented. Not ordered | checked (not ordered) |
| USB UPS (Tripp Lite or APC) | On munin now; can move to Har (Alex, 2026-12-12) | USB HID through NUT | which make and model: unchecked |

## 2. The shape

Two parts, as with the tuner.

**The station's part** knows no device. It holds the policy, the reports to the core, the logs and the exit codes. It reads power only through one interface, `PowerSource`.

**An adapter** fills `PowerSource` for one kind of device.

The shutdown itself has one path for every adapter: NUT `upsmon`. This is #81's choice and it keeps the station from owning a second shutdown path.

### PowerSource (read only)

| Call | Returns |
|---|---|
| `identify()` | adapter name, device model, serial or address |
| `read()` | `on_line` (bool), `on_battery` (bool), `low_battery` (bool), `charge_pct`, `runtime_s`, `input_w`, `output_w`, `temp_c`, `read_utc` |
| `healthy()` | ok, or a reason (no device, stale, link lost) |

Any field the device does not give is `null`, never a guess.

Rules for every adapter:

1. Read only. No adapter may switch an output, change a setting or write a parameter. A T0 test fails if an adapter's code contains a call that does (as #81 asks for the C1000).
2. Stale data is reported as stale. Stale data alone never sets `low_battery`.
3. Device values (address, serial) live in the station file on munin or saga, never in the repo or in chat.

### Where the adapters sit

| Adapter kind | How it reaches NUT | How the station part reads it |
|---|---|---|
| USB UPS that NUT drives (Tripp Lite, APC, CyberPower) | NUT's own driver (`usbhid-ups`) | `upsc` |
| Device with no NUT driver (C1000, BMS) | Our service writes a `dummy-ups` state file | `upsc` |

So the station part has one reader, `upsc`, and the adapters differ only in how NUT gets its state. Unchecked: that `dummy-ups` re-reads a changed state file fast enough; NUT's docs say it re-reads on change, not yet tried on a station.

## 3. Stages

Each stage has a done-when that a script can show. The exit code is the gate.

### P0. Write the interface and the fake

- `PowerSource` and `FakeSource` in the repo, with the rules above.
- T0: the station part, driven by `FakeSource`, goes on-line, on-battery, low-battery, stale and back, and makes the reports in section 4.
- T0: the read-only check (rule 1) runs on every adapter file.
- **Done when:** T0 green on main.

### P1. Adapter 1: NUT with a USB UPS

- Install NUT from the distribution's packages in the station build script, read-only config, `upsmon` in its default mode.
- The station part reads `upsc`.
- T1: NUT's `dummy-ups` with a scripted state file stands in for the UPS on the bench stand.
- T2 (read-only preflight): `upsc` answers, `ups.status` is `OL`, no alarm.
- **Done when:** T1 green, and T2 green on one station that has a USB UPS.
- Station: Har, once the USB UPS moves there from munin (D5).

### P2. Adapter 2: Anker C1000 over Bluetooth (#81)

- The #81 service: SolixBLE reads `available`, `battery_percentage`, `ac_power_in`, `ac_power_out`, `time_remaining`, `temperature`, `last_update`, and writes the `dummy-ups` file.
- `OL` when `ac_power_in > 0`, `OB` when it is 0, `LB` added at or below the low-battery value.
- First step: a read-only probe that reads the C1000 for 5 minutes, to settle whether SolixBLE reads the A1761 and how often a new frame comes. A frame gap over about 15 s cannot meet the 30 s report (D1).
- **Done when:** the probe reads the unit; T1 green with recorded C1000 frames played back; T2 green on the station next to the unit.
- Risk (from #81's research): SolixBLE needs no pairing, so anyone in Bluetooth range with the library can switch the C1000's AC off. Our service does not, but the unit is open. See D4.

### P3. The station part reports and acts

- Reports to the core and the kiosk (section 4), as a power entry in `station_health` with its own stale age.
- Unit order fixed: gale-key stops first, then gale-rx, then the core (D2).
- The characterization row "Power" gets a script; `no_script` comes off; its choice runs the T2 read.
- **Done when:** the row reads `pass` on a station with a UPS and `not applicable` on one with `power.ups: none`; the 2.18 claim has a pass line.

### P4. The wall-plug test (T3, Alex's)

- Supervised. Unplug the UPS's wall feed, on dummy loads, nothing keyed by the test.
- Watch: on-battery reported within 30 s, low battery reported, clean shutdown in the order in D2, restart on power return.
- **Done when:** Alex runs it and it passes.

### Later (not first adapters)

- Overkill Pathfinder BMS on the Temgoot pack: a serial adapter feeding `dummy-ups`. Waits on the order and on the API document.
- DRAWS Pi's 12 V input: whether it can read its own supply voltage is unchecked.
- A power limit per antenna (ROADMAP.md:1495) is RF power, not this primitive.

## 4. What the primitive reports, and when (claim 2.18)

Proposed, for Alex to accept or change:

| Event | Report | Within |
|---|---|---|
| Wall power lost | `on_battery` to the core, a line on the kiosk status | 30 s (D1, Alex) |
| Wall power back | `on_line` | 30 s (D1, Alex) |
| Low battery | `low_battery`, then the shutdown in D2 | 30 s (D1, Alex) |
| Stale or lost link | `stale` with the reason; no shutdown on that alone | 120 s (from #81) |
| No UPS configured | nothing; row reads not applicable | n/a |

## 5. Shutdown today (read in the repo, 2026-12-12)

| Piece | On stop today | Source |
|---|---|---|
| gale-key | Unkeys on its own stop; a watchdog drops both PTT lines if it dies. Refuses any key when the core does not answer or EMCON is on | `tools/gale_key.py:241-242, 1297-1299, 2439-2444` |
| gale-key unkey socket | Cuts a key in progress; sets no hold, so the next key order is accepted | `tools/gale_key.py:3164-3223` |
| appliance-core | Never keys, so cannot unkey. Writes every change as it goes; no flush step needed | `phoenix_nest_mars src/core.cpp:163-168`, `src/store.cpp:62` |
| EMCON | Blocks keys, but stays on through a reboot and cancels standing grants. Not fit as a shutdown step | `tools/gale_key.py:2443`; `phoenix_nest_mars src/core.cpp:36, 1841-1843` |
| Unit order | gale-key is `After=gale-rx`, so it stops first; nothing orders the core after gale-key or gale-rx, so they stop together | `scripts/install_gale_key.sh:246-247`, `scripts/install_core.sh` |
| s5066-node | Sends link-break frames for up to 3 s on stop. Whether they go out or are refused during shutdown: unchecked | `src/s5066_node.cpp:463-473` |

Other facts read on 2026-12-12:

- #42 and #81 are the only power issues in the public repo (all 83 issues and PRs read on 2026-12-12). #81's bench test allows 30 s to show on-battery, which matches D1.
- No power hardware is recorded for Gangleri, Har or the DRAWS Pi. Each station's `power.ups` value is in a private station file (`tools/station_char.py:518`).
- The kiosk polls the core's `status` every 1 s and `station_health` every 5 s (`apps/gale-web/src/frame/polls.ts:5-8`). A power entry fits in `station_health` beside clock and GPS, with its own stale age.
- The tuner tests are the model for P0: a fake behind the interface, fake core and gale-key sockets, one test per scenario, and a scan for calls that must never be made (`tests/test_ldg_tune_walk.py`).
- Not read: private #129 and the private pre-stage-8 list.

## 6. Decisions for Alex

| # | Question | Options |
|---|---|---|
| D1 | How fast must on-battery be reported? | **Decided 2026-12-12: 30 s** (first 10 s, changed to 30 s to match #81). The whole chain (device, adapter, NUT poll, station part) must fit in 30 s. NUT's upsmon poll is 5 s by default (unchecked on our hosts); how often the C1000 sends a Bluetooth update is unchecked, and P2's probe measures it |
| D2 | What happens at low battery, in what order? | **Decided 2026-12-12: option 1.** No new hold command. `upsmon` starts a normal systemd poweroff. The unit order is fixed so gale-key stops first (it unkeys on its own stop), then gale-rx, then the core last. No flush step: the core already writes each change to disk |
| D3 | Does on-battery change keying before low battery? | **Decided 2026-12-12: warn only.** The kiosk shows on battery; keying carries on until the low-battery shutdown (D2) |
| D4 | The C1000's open Bluetooth control | **Decided 2026-12-12: accept for alpha.** Our service stays read-only; a USB UPS is the fallback if it proves a problem. Revisit before beta |
| D5 | Which station hosts each adapter? | **Decided 2026-12-12.** Adapter 1: the USB UPS (Tripp Lite or APC; which one is unchecked) now on munin moves to Har, and P1 runs on Har. Adapter 2: the C1000 sits near Gangleri but does not feed it AC. The P2 read-only probe runs from Gangleri over Bluetooth with no AC change. Putting Gangleri's AC on the C1000 for the wall-plug test is Alex's step, later. Unchecked: whether Gangleri has a working Bluetooth radio |
| D6 | Where this lands | **Decided 2026-12-12: yes.** This paper becomes `docs/power.md`, and ROADMAP.md gets one line under #129 that points to it (text below) |

## 7. The ROADMAP.md line

Under item 9, after `#129`:

> #129 and public #42/#81, the power primitive: `docs/power.md`. A read-only PowerSource interface, NUT `upsmon` as the one shutdown path, adapter 1 a USB UPS on Har, adapter 2 the C1000 over Bluetooth from Gangleri. Done when P0 to P3 are green and Alex's wall-plug test (P4) passes.
