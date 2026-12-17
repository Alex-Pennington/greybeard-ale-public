# User hardware walks

A framework brief. It describes how a participant with hardware the project does not own runs a
scripted walk of greybeard-ale on that hardware and sends the machine-generated result to this
repository by pull request. It builds nothing. Most of it cannot run for a participant yet: each
level says what runs today, and section 8 lists what is missing.

How to read it:

- A path in backticks is a file in this repository, and `file:N` is a line of it.
- **Proposal** marks a choice this page proposes and the project has not decided: not a rule yet.
- **Gap** marks a step the tools cannot do for a participant, or a fact no machine captures.
- `checklist.json` is `templates/station-characterization/checklist.json`.

## 1. Before you start an agent in this checkout

A Claude Code agent started in this checkout loads the root `CLAUDE.md`. That file is written
for the project's own development hosts. Its section "Alpha: develop on the host" tells an agent
to ssh to those hosts, work in the checkouts there, restart services and skip reviews. **None of
that applies on a participant's machine.** A participant's agent has no access to those hosts and
no reason to seek it.

No brief for a participant's agent exists yet (section 8). Until one does, give your agent this
page as its instructions: it runs only the commands of the level you chose, on your machine, and
it stops and reports at the first refusal or failed step.

## 2. What a walk is

A walk is a scripted, repeatable run on the participant's own hardware, from a checkout of this
repository, with the walk tooling the repository already has. It is not a form a person fills in.

Every step of a walk is a keyboard action: a command, or a typed answer on the station's screen.
A person can do each one at a keyboard, and the intended driver is the participant's own agent,
doing the same steps. The tooling was asked for in that shape: text only and repeatable in
scripts (`docs/agent-walk-plan.md:26`). That holds for the steps that key a radio too. On the
project's own station the dummy-load, PTT and first on-air steps are "attested by an agent, by
walk" (`docs/gale-tx.md:644-648`). What an agent cannot do is see the hardware
(`docs/gale-tx.md:681`); section 5 says what follows from that.

| Tool | What it is | Described in |
|---|---|---|
| `tools/agent_walk.py` | the round-trip test's tiers, T0 to T3: one command and one summary per tier | its header; `docs/gale-web-walk.md` |
| `scripts/m4_measure.sh` | measures the computer: build, decode chain, CPU share; `--pc` is the PC checks alone | `docs/m4-measure.md` |
| `tools/station_char.py` | the station characterization: a checklist in three groups (PC, radio read, radio keyed), filled from scripts' own output | its header; `templates/station-characterization/README.md` |
| `tools/radio_walk.py` | the radio walk (identify, set DIG, key a tone into the dummy load, restore), and a receive-only walk | its header |
| `tools/radio_drivers.py`, `plans/radios/` | the CAT protocol families, and one data file per radio | `tools/radio_drivers.py` header |
| `tools/alsa_inventory.py` | reads the sound cards and their levels from the live system | `docs/audio-setup.md` |

## 3. The design rule: nobody types a figure

No figure, status or result in a walk is typed by a person. The repository already works this
way. `docs/audio-setup.md:4`: "Nothing is typed in".
`templates/station-characterization/README.md:41`: "Nobody types a result. `record` fills rows
of `results.json` from a script's own output".

A walk still takes typed input, of two kinds:

- **A choice** is allowed: a person or an agent picks an input to the run, such as a test
  frequency, or the radio's model when the radio cannot report it.
- **A hand-set fact or reading** is not: a measurement, a status, a pass, or a fact about the
  station that someone asserts. Each one the tools take today is a gap. This page designs no
  form to collect any of them.

| Typed input | Where | Kind |
|---|---|---|
| `LABEL`, the station's anonymous label | every `tools/station_char.py` command | choice |
| two HF test frequencies in Hz, on stdin | `record LABEL walk --ssh ... < HZ` (`tools/station_char.py:14`, `:113`) | choice. Neither is printed or recorded, and the one keyed must lie inside the service table's segments (`:115-117`) |
| `radio.data_file`, the radio's model | `set LABEL FIELD VALUE` (`tools/station_char.py:6`) | choice where the radio cannot report it: "A 5-byte Yaesu has no identity command" (`tools/radio_identify.py:19`). Where the radio can report it, a gap |
| `access.ssh_host`, an ssh alias | `set`; read by every `--ssh` record (`tools/station_char.py:55-56`) | choice: a route, not a reading |
| `cat.port`, `ptt.port`, `ptt.method`, `sound_card.device`, and the overrides `--ptt-port` and `--audio-device` | `set`, and `tools/station_char.py:14`, `:114-115`. They reach `tools/radio_walk.py` as a JSON job on stdin, "from its private profile" (`tools/radio_walk.py:9-10`) | hand-set facts: **gap**. The machine can list its own ports and cards |
| the rest of the profile, such as `receiver.kind`, `cat.interface`, `pc.kind` | `set` | hand-set facts: **gap** |
| `grant.status` set to `accepted` | `checklist.json:16`; printed by `plan` and written into the export (`tools/station_char.py:466`, `:664`) | hand-set fact: **gap**. Every keyed step waits on it |
| `dummy_load.present` set to `yes` | `checklist.json:17` | hand-set fact: **gap**. Every keyed step waits on it, and no tool measures it |
| the dummy-load confirmation | `gale-key --confirm-dummy-load` (`docs/m8-dummy-load.md:281`), or the screen step answered `DUMMY LOAD` (`docs/gale-tx.md:481`) | a person's word, relayed: **gap** |

## 4. Levels

**Proposal.** Six levels. A participant stops at the level their hardware allows, and the
submission says which level it reached. Levels 4 and 5 key a transmitter. Anyone may run any
level: the project sets no gate on who runs one. The participant answers for the safety and
legal points in section 5.

| Level | What it shows | Needs | Runs for a participant today |
|---|---|---|---|
| 0. Build and self-test | the software builds here, and the computer keeps up | the computer | partly |
| 1. Round trip, air simulated | the whole stack carries a message both ways on this computer | the computer | no |
| 2. Devices and radio by CAT, nothing keyed | the computer sees each device; the radio answers CAT, takes a frequency and DIG, and gets its dial back | radio, CAT interface, audio interface, SDR if any | the device rows only |
| 3. Receive on the air | the receive path carries a signal from the antenna to the decoders | level 2 and an antenna | no |
| 4. Transmit into a dummy load | the PTT line keys and unkeys | level 2, a dummy load, a PTT line | no |
| 5. On the air with another station | a link and a message over a real path | level 4, an antenna, a second station | no |

Most of the "no" answers have one cause. The characterization's `rx`, `scan` and `walk` records
run only with `--ssh`, from a host that holds an ssh alias for the station in the profile's
`access.ssh_host` (`tools/station_char.py:55-56`, `:63`, `:99`, `:110`): the project reaching a
tester's station. Only `record LABEL pc` runs on the machine it measures (`:43-44`).

**Level 0.**
- The build: `cmake -S . -B build && cmake --build build` (`README.md`). Runs today.
- `python3 tools/agent_walk.py t0`: the static checks and the stub end-to-end specs of the
  operator screen. It needs Node: it runs `npm ci` when `apps/gale-web` has no `node_modules`,
  then `tsc`, a `vite` build and `vitest`, and it installs a Playwright browser under `.t/pw`
  (`tools/agent_walk.py:16-19`). Those need a network. It is untried off the project's hosts.
- `scripts/m4_measure.sh --pc`: the PC checks with nothing keyed. Runs today.
  `python3 -I tools/station_char.py new LABEL`, then `record LABEL pc`, runs it and fills the PC
  rows (headroom, time, the sound card's clock, the devices) from its report (`:43-52`).
- `scripts/m4_measure.sh` in full builds the scan and modem programs and decodes ALE, 110A and
  110D at once (`docs/m4-measure.md:16`). **Gap**: its 110D part needs test set T5, which comes
  from a source outside this repository (`tools/fetch_testdata.py:10`), and the checklist says
  the decode run's programs exist for x86-64 Ubuntu 24.04 only (`checklist.json:36`).
- Collect the run: `python3 -I tools/walk_collect.py` with a flag for each output you produced,
  then `--check` on the directory it prints (section 6). Runs today.

**Level 1.** `python3 tools/agent_walk.py t1` runs the round trip on a loopback pair of the core,
then on two stands with only the air faked (`tools/agent_walk.py:22-36`). No radio or sound card
is in the path. **Gap**: by default it builds the core from a development remote a participant
cannot reach (`docs/gale-web-walk.md:47`). `--core BIN` takes a ready binary instead, and no
public source for that binary is named yet. Until one is, T1 exits 2 and names what it lacks.

**Level 2.** This level writes to the radio by CAT. It is not read-only.
- The devices row: "the CAT serial port, the audio devices and the SDR are present and keep
  their names across a reboot" (`checklist.json`, item `devices`). It is a PC row, so it runs
  today. So does the sound-card inventory, from `/proc/asound` and `amixer` (`docs/audio-setup.md`).
- The radio walk identifies the radio, saves its dial, sets DIG and reads it back on two HF
  frequencies, and restores the saved dial "always, once anything was set"
  (`tools/radio_walk.py:16-25`). Every frame it sends passes the drivers' guard and allow-list:
  "no 1C, no 0xBE, HF only" (`tools/radio_walk.py:27`).
- **Gap**: the walk runs only through `record LABEL walk --ssh`. And it has no CAT-only run for
  a station that can key. With `ptt.method` `rts` or `dtr` the same job goes on to key (level
  4), so it waits on the keyed conditions first (`tools/station_char.py:115-117`). With
  `ptt.method` `none`, or a set-only radio, it runs receive-only: identify, set, then level 3's
  audio and timing steps (`tools/station_char.py:122-125`).
- The radio needs a CAT family the drivers speak and a data file in `plans/radios/`. Without one
  the checklist answers "no script" (`checklist.json:7-9`). Only `ft897d.json` carries
  `"tested": true`. No other data file is marked as tested on a real radio.
- Hamlib is not a route. Its backend is removed, and only the station controller writes CAT
  (`docs/cat-hamlib.md:3-4`).

**Level 3.** All of it runs over `--ssh` today, so none of it runs for a participant.
- The receive-only walk: a short recording decoded by `ale-rx`, failed when it is effectively
  silent, "so a walk never passes on silence". Then a run of tunes between the two frequencies,
  which are CAT writes, timing the CAT and the audio settling (`tools/radio_walk.py` header).
- For an RTL-SDR only: the tuner by `rtl_test`, the share of samples at full scale, and WWV's
  carrier and time code against the station's clock (`tools/station_char.py:63-83`). With no WWV
  heard the row is "not run", because "propagation is no fault of the station".
- An ALE scan for ten minutes, reported as counts, "never a call" (`tools/station_char.py:99-108`).

**Level 4.** Described from the project's own documents. A participant cannot run it today.
- The keyed walk: a tone keyed into the dummy load on the second frequency, then PTT off and
  both lines read back low; exit 5 when PTT off is not confirmed (`tools/radio_walk.py:19-23`,
  `:28-29`). Before it starts, the caller checks the service table's segments and the profile's
  dummy load and grant (`:22-23`), the last two being hand-set facts (section 3).
- The checklist's radio-keyed group has narrower limits of its own: keying by an RTS or DTR
  line only (`checklist.json:14-15`); the measured steps capture an SDRplay RSP2 only
  (`checklist.json:20-21`); the drive-level meter reads an FT-857 or FT-897 only
  (`checklist.json:151`); the tuner tools drive the LDG AT-200PC only (`checklist.json:170`).
- The project's own dummy-load procedure, `docs/m8-dummy-load.md`, is written for one FT-897D
  on one host, and its `gale-key --confirm-dummy-load` step refuses on any other host
  (`:276-280`). It is the model for this level, not a procedure to follow as written.

**Level 5.** Open to anyone; no tooling for a participant exists (section 8, item 11).
`tools/agent_walk.py t2` and `t3` are written for the project's two stations, where on-air
operation opens only after an authority to operate is granted (`docs/integration-plan.md:306`).

## 5. Safety

This section reports what the repository's documents say, and marks where it goes further. The
project grants no permission to run a level. The participant must know each point and answers for it.

- **Use a spare device.** "A Raspberry Pi or a PC kept just for the station. Never your everyday
  computer." (`README.md:30`.)
- **Dummy load first, and no antenna.** The project's first transmit test is "Into a dummy load
  ... Nothing is connected to an antenna" (`docs/integration-plan.md:304-305`). Its procedure
  connects the load with the radio off: "No antenna anywhere" (`docs/m8-dummy-load.md:329-331`).
- **Confirm the dummy load before anything keys.** On the project's host that is
  `gale-key --confirm-dummy-load`, whose marker holds for 12 hours at most
  (`docs/m8-dummy-load.md:281-285`, `:353-355`). On the station's screens it is the step
  answered `DUMMY LOAD`, and the bench key needs it (`docs/gale-tx.md:481`, `:691`).
- **The order is dummy load, then bench key and PTT, then first on air.** The first on-air step
  needs a confirmed PTT line, which needs a bench key into the dummy load, which needs the
  dummy-load confirmation (`docs/gale-tx.md:691-693`). Level 5 follows level 4.
- **Someone is at the radio.** The keyed group runs "under the owner's grant and supervision"
  (`templates/station-characterization/README.md:5-6`). An agent gives the `DUMMY LOAD` answer
  on the word of the person whose hands connected the load (`docs/gale-tx.md:679-683`).
- **On a failed unkey, switch the radio off.** Exit 5 means PTT off is not confirmed. The tool's
  own message: "PTT OFF NOT CONFIRMED: switch the radio off" (`tools/eng_gates.py:341`).
- **The licence.** Transmitting needs a licence for the frequency keyed. The participant holds
  it and is the operator who answers for the transmission.
- **Power and the load's rating. Gap.** The repository gives these for the FT-897D only: RF
  power menu 075 at 5, "the lowest" (`docs/m8-dummy-load.md:348`); a load rated for 100 W, which
  the document marks as an inference from that radio's 100 W output (`docs/m8-dummy-load.md:22`);
  and, with the LDG AT-100ProII in line, the load on the tuner's ANT 1 with the tuner in bypass
  (`docs/m8-dummy-load.md:330-331`, `:349-350`). For any other radio or tuner the repository
  says nothing, and this page adds nothing.
- **The tooling still gates on hand-set facts.** The checklist's keyed group waits on
  `grant.status` and `dummy_load.present` being set by hand (`checklist.json:16-17`). That is a
  tooling gap (section 3), not a policy on who may key.
- **No recordings in a submission.** The project's rule keeps over-the-air recordings private:
  "never in a repo, a commit, an issue or a public page" (`CLAUDE.md`, Hosts and recordings). A
  submission carries measurements and logs: no WAV, FLAC, raw audio, I/Q or samples file, and
  no cut of one.

## 6. The submission

The layout and intake below are the rule. `tools/walk_collect.py` collects a run into that layout
and runs the intake checks; its header says what it reads.

**Where the tools write.** The collector copies each output listed with a flag:

| Tool | Its output | Collector flag |
|---|---|---|
| `tools/agent_walk.py t0` | `local/test-results/T0/last.json` and `last.txt` | `--t0 [DIR]`, default that directory |
| `scripts/m4_measure.sh` | `m4-report.json` and `m4-report.txt` in `local/m4/reports/<host>-<UTC>/` (`docs/m4-measure.md:20`) | `--m4 [DIR]`, default the newest report |
| `scripts/m4_measure.sh --pc --out DIR` | `step0-pc.json` and `step0-pc.txt` in DIR. Without `--out`, `--pc` writes no file (`tools/m4_measure.py` `pc`) | `--m4 DIR` |
| `record LABEL pc` | rows of `results.json` in the station's instance, under `--private-root`, outside the repository (`tools/station_char.py:19-24`). The `step0-pc.json` it reads is in a scratch directory that is removed (`:52`) | none: the instance is private by design, and the collector refuses its files |
| `export LABEL --public --out DIR` | `LABEL-YYYYMMDDTHHMMZ.json` with `call` null, the copy meant for the repository (`tools/station_char.py:42`) | `--export FILE`; a copy with a call in it is refused |
| `tools/radio_walk.py` | one JSON line on stdout, which `record LABEL walk` turns into rows | none: it runs only over `--ssh` (section 4) |

**The layout.** One directory per run. `results/hardware-walks/` does not exist
yet and is created by the first accepted submission; `results/station-characterization/` holds the public copies for the project's two stations.

```
results/hardware-walks/<hardware-slug>/<run>/
    manifest.json     generated: what ran, on what, from which commit, with each exit code
    SHA256SUMS        generated: one line per file in the run
    <the tools' own output files, unedited>
```

- `<run>` is the run's UTC time as `YYYYMMDDTHHMMZ`, the form the export uses. The slug and the
  manifest are written by the collector from what the machine and the files report, never by
  hand. The slug comes from the board, the CPU model and the architecture. No output a
  participant can produce names the radio, so the radio is not in the slug. It refuses an
  existing run directory, an audio, I/Q or capture file, and a private export or instance file.

```
python3 -I tools/walk_collect.py --t0 --m4 PC-OUT-DIR --export LABEL-YYYYMMDDTHHMMZ.json
python3 -I tools/walk_collect.py --check results/hardware-walks/<hardware-slug>/<run>
```
- A run is never edited, and a new run is a new directory. A failed run is a result: submit it
  as it is.

**What a submission may carry.** Call signs, serials and frequencies are allowed. Results are
submitted under the repository's licence, GPL-3.0 (`LICENSE`). Recordings stay out (section 5).

**What the tools leave out by default.** `tools/agent_walk.py` masks "frequencies, calls and serials" in everything it prints, logs
or writes (`tools/agent_walk.py:6-7`). `tools/radio_walk.py` puts out "no frequency"
(`tools/radio_walk.py:27-28`). `record` drops a value that looks like a frequency, a serial or a
call (`tools/station_char.py:48-50`).

**How it is sent.** greybeard-ale-public takes walk submissions now, as pull requests to
Alex-Pennington/greybeard-ale-public that add `results/hardware-walks/<hardware-slug>/<run>/`
and change nothing else. A code change a walk needs (a new radio data file, a driver fix) goes
in a separate pull request. The brief and every submission live on this repository only, and
public once opened.

- `README.md:58` asks that no issues be opened here. That holds for issues; walk submissions
  are pull requests.
- What a merged result changes is not decided: a data file's `tested` flag, a list of hardware,
  or nothing. A submission never edits a `tested` flag itself.

**Intake checks.** The project's public orchestrator agent checks each pull request against the
list below and merges it when all pass. The pull request adds files under one run directory
and touches nothing else; every file is listed in `SHA256SUMS` and matches it; the manifest's
commit is a commit of this repository; each file parses, and an export validates against
`templates/station-characterization/export.schema.json`; and no audio, I/Q or capture file is
present. `python3 -I tools/walk_collect.py --check DIR --against origin/main` runs these checks.
Intake cannot check that the files came from the hardware named. A submission is the
participant's report, made by the project's tools on a machine the project does not control.

## 7. The alpha route and the member install

**The alpha route.** "Sign up at marscom.app", then the project runs the checks and "The results
appear on your status page" (`README.md:29-32`); section 4's `--ssh` records are how. A user
hardware walk is the other direction: the participant runs the checks and sends the result. The
alpha route is how to get a working station; a walk is a way to contribute a measurement.

**The member install, Alex-Pennington/greybeard-ale-public#93.** That issue plans the radio-side
install on a member's own station. A walk installs nothing. This page aligns with the issue and
repeats none of it:

- A member's own walk on the installed station is where the dummy-load, PTT and first on-air
  steps happen, as keyboard steps on the member's own screens, attested by an agent
  (`docs/gale-tx.md:478-487`). Levels 4 and 5 of this page are that walk. This page builds no
  second route to a first transmission.
- A radio is offered for transmit only when its family has been walked on a real radio
  (`ROADMAP.md:823`). Today one data file is marked tested, `plans/radios/ft897d.json`.
- Its installer is planned to read the station from the live system, with the member picking
  the radio's model from a list only when the radio cannot report it. Where that lands, it
  closes several of section 3's gaps.

## 8. Not built yet

1. **A brief for the participant's agent**: the level, its commands in order, section 5's stop
   conditions, and where to write the run. The root `CLAUDE.md` does not serve (section 1).
2. **A local route for the radio and receive steps.** `rx`, `scan` and `walk` run only over
   `--ssh` from another host.
3. **A CAT-only radio walk** for a station that can key, so level 2 does not wait on level 4.
4. **A public source for level 1's core binary**, and for test set T5 in level 0's full chain.
5. **A contribution guide** and a **pull request template**.
6. **Machine capture of section 3's hand-set facts**: that a dummy load is connected and no
   antenna is; the owner's grant; which ports and devices are the CAT port, the PTT line and
   the radio's sound card; a radio's model, on a family that can report it.

Coverage:

7. **A walk for a radio with no data file**, or in a CAT family the drivers do not speak.
8. **Keying by anything but an RTS or DTR line.**
9. **Power, load rating and tuner settings for any radio but the FT-897D** (section 5).
10. **Measured transmit steps on any SDR but the RSP2**, and scanning on any SDR but the RSP2
    and the RTL-SDR (`src/ale_scan.cpp:74`).
11. **Level 5 tooling**: T2 and T3 on a station other than the project's two, and any
    on-air walk between a participant and another station.
