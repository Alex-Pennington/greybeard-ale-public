# User hardware walks

A framework brief. It defines how a participant with hardware the project does not own runs a
walk of greybeard-ale on that hardware and submits the result to this repository. It builds
nothing. A tool this needs and the repository lacks is listed under "Not built yet".

How to read it: a path in backticks is a file in this repository, and the claim beside it was
read from that file. **Proposal** marks a design choice of this brief, for Alex's review.
*Inference* marks the author's reading. **Not determined** means the repository does not answer.
`checklist.json` is `templates/station-characterization/checklist.json`.

## 1. Who it is for, and what a walk is

It is for a person who wants to take part with hardware the project has not tested: a radio, an
audio interface, an SDR, a CAT or PTT interface, or a computer. The participant spends their own
time and uses their own equipment. The project gets a result from hardware it could not
otherwise reach.

A walk is a scripted, repeatable run on the participant's own hardware, from a checkout of this
repository, with the walk tooling the repository already has. It is not a checklist a person
fills in. The intended driver is the participant's own Claude Code agent, started in the
checkout. Every step is a command, so a person can run the same steps at a keyboard. The tooling
was shaped for that: "text only, repeatable in scripts", not relying on "screenshots or agent
interactions on every turn" (Alex, in `docs/agent-walk-plan.md`, spelling corrected).

| Tool | What it is | Described in |
|---|---|---|
| `tools/agent_walk.py` | the round-trip test's tiers, T0 to T3: one command and one summary per tier | its header; `docs/gale-web-walk.md` |
| `scripts/m4_measure.sh` | measures the computer: build, decode chain, CPU share; `--pc` is the PC checks alone | `docs/m4-measure.md`; the script's header |
| `tools/station_char.py` | the station characterization: a checklist in three groups (PC, radio read, radio keyed), filled from scripts' own output | its header; `templates/station-characterization/README.md` |
| `tools/radio_walk.py` | the radio walk (identify, set DIG, key a tone into the dummy load, restore) and a receive-only walk | its header |
| `tools/radio_drivers.py`, `plans/radios/` | the CAT protocol families, and one data file per radio | `tools/radio_drivers.py` header |
| `tools/alsa_inventory.py` | reads the sound cards and their levels from the live system | `docs/audio-setup.md` |

## 2. The design rule: no typed figures

Alex's ruling, 2026-11-15: user input of data is an anti-pattern. The repository already applies
it. `docs/audio-setup.md`: "Nothing is typed in: a card is never named by the operator".
`templates/station-characterization/README.md`: "Nobody types a result. `record` fills rows of
`results.json` from a script's own output, and takes no status and no value from the command
line."

For a walk submission:

- Every figure comes from the machine: a tool's output, a log, a generated JSON file. Nobody
  types a reading, a status, a level or a pass.
- A submission is a set of generated files. It has no form and no free-text results field.
- A fact that cannot be machine-captured today is a gap, named in section 7. No form is designed
  to collect it from a person.

Three such gaps exist now:

- **The station profile.** `tools/station_char.py set LABEL FIELD VALUE` records a station's
  known facts by hand, for example `receiver.kind`. They are picks from fixed lists, not
  readings. *Inference*: several could be read from the machine instead.
- **The radio's model, on some families.** "A 5-byte Yaesu has no identity command in its
  opcode chart", so its model is the data file's (`tools/radio_identify.py` header). Issue #93
  meets the same gap in its installer; a walk takes #93's answer and designs no second one.
- **The dummy load.** That a radio feeds a dummy load is a person's confirmation
  (`docs/m8-dummy-load.md`, the interlock) and a profile fact (`checklist.json`, condition
  `keyed`). No tool measures it.

What is fitted inside a radio is a different kind of fact. `docs/hardware/ft-897d.md` records a
filter, an oscillator and a jumper, each labelled with its source (a photo, the manual,
inference, to verify). A hand observation of that kind belongs on a `docs/hardware/` page with
its sources, not in a walk submission.

## 3. Levels

**Proposal.** Six levels. A participant stops at the level their hardware and licence allow,
and the submission says which level it reached.

| Level | What it proves | The participant needs |
|---|---|---|
| 0. Build and self-test | the software builds on this CPU and system, and the computer keeps up with the decode chain | the computer |
| 1. Round trip, air simulated | the whole stack carries a message both ways on this computer | the computer |
| 2. Devices and radio, read only | the computer sees each device and keeps its name; the radio answers CAT | the radio, its CAT interface, the audio interface, the SDR if any |
| 3. Receive on the air | the receive path carries a signal from the antenna to the decoders | level 2 and an antenna |
| 4. Transmit into a dummy load | the PTT line keys and unkeys; with an SDR, what the transmitter does to the signal | level 2, a licence, a dummy load, a PTT path; an SDR for the measured steps |
| 5. On the air with another station | a link and a message over a real path | level 4 passed, an antenna, a second station, authority to transmit |

What follows is what the repository's tools do as they stand. Most were written for the
project's own hosts and stations; section 7 lists what a participant cannot yet run unaided.

**Level 0.**
- The build: `cmake -S . -B build && cmake --build build` (`README.md`).
- `python3 tools/agent_walk.py t0`: the static checks and the stub end-to-end specs of the
  operator screen. The summary is `local/test-results/T0/last.json` and `last.txt`
  (`tools/agent_walk.py` header).
- `scripts/m4_measure.sh`: builds the scan and modem programs and decodes ALE, 110A and 110D at
  once. It passes when the chain takes 50 % of the CPU or less, keeps the radio's pace and
  decodes every part, and writes `m4-report.json` and `m4-report.txt` (`docs/m4-measure.md`).
  Its 110D part needs test set T5, which `tools/fetch_testdata.py` copies from a source outside
  this repository.
- `scripts/m4_measure.sh --pc`: the PC checks with nothing keyed, "no build, no bundle, no chain
  run" (the script's header). `python3 -I tools/station_char.py record LABEL pc` runs it on the
  host measured and fills the PC rows (headroom, time, the sound card's clock, the devices) from
  the `step0-pc.json` it writes (`templates/station-characterization/README.md`).

**Level 1.** `python3 tools/agent_walk.py t1` runs the round trip on a loopback pair of the
core, then on the controller stand with "only the air faked", then on the reply-windows stand
(`tools/agent_walk.py` header). No radio or sound card is in the path. By default it builds the
core from a development remote an outside participant does not have; `--core BIN` or
`GALE_CORE_BIN` gives it a binary instead (`docs/gale-web-walk.md`, the inputs table). The level
tests no radio hardware. It is here because a new CPU, architecture or distribution is hardware
coverage too.

**Level 2.**
- The devices row of the PC group: "the CAT serial port, the audio devices and the SDR are
  present and keep their names across a reboot" (`checklist.json`, item `devices`).
- The sound cards and their level controls, read from `/proc/asound` and `amixer`
  (`docs/audio-setup.md`).
- The radio identified, its frequency and mode read back, DIG set and read back on two HF
  frequencies, and the saved dial restored (`tools/radio_walk.py` header: identify, dig, restore).
- The radio needs a CAT family the controller's own drivers speak (Yaesu 5-byte, Icom CI-V,
  Kenwood ASCII, Yaesu ASCII, Icom PCR: `tools/radio_drivers.py` header) and a data file in
  `plans/radios/`. Without one the checklist answers "no script" (`checklist.json`, condition
  `radio_cat`). Of the data files in this tree, only `ft897d.json` has `"tested": true`.
- Hamlib is not a route. Its backend is removed, and only the station controller writes CAT
  (`docs/cat-hamlib.md`). A radio Hamlib supports is not, by that, a radio a walk can drive.

**Level 3.**
- The receive-only walk: a short recording decoded by `ale-rx`, failed when it is effectively
  silent, "so a walk never passes on silence"; then the CAT time and the audio settle time over
  a run of tunes (`tools/radio_walk.py` header: audio, measure).
- For an RTL-SDR: the tuner by `rtl_test`, the share of samples at full scale, and WWV's carrier
  and time code against the station's clock (`tools/station_char.py` header, `record LABEL rx`).
- An ALE scan for a fixed time, reported as "the counts of what it heard (frames, stations),
  never a call or a frequency" (`checklist.json`, item `ale_scan`).
- A result here depends on propagation. With no WWV heard the row is "not run", because
  "propagation is no fault of the station" (`tools/station_char.py` header).

**Level 4.**
- The keyed radio walk: a tone keyed into the dummy load on the PTT line, then PTT off and both
  lines read back low; exit 5 when PTT off is not confirmed (`tools/radio_walk.py` header: key).
- The checklist's radio-keyed group: transmit bandpass, PTT, drive level, the whole chain and
  the tuner (`checklist.json`). Its own conditions limit it: keying is by an RTS or DTR line only
  (`keyed`); the measured steps capture an SDRplay RSP2 only (`own_sdr`); the drive-level meter
  reads an FT-857 or FT-897 only; the tuner tools drive the LDG AT-200PC only.
- The group waits on two profile facts: the owner's grant of authority accepted, and a dummy
  load present (`checklist.json`, condition `keyed`).
- This is the project's own first transmit test: "Into a dummy load ... Nothing is connected to
  an antenna" (`docs/integration-plan.md`, stage 6a; `docs/m8-dummy-load.md`).

**Level 5.** Nothing a participant can run. `tools/agent_walk.py t2` and `t3` are written for
the project's two stations, and T3 runs "on the air, into the dummy loads" (its header). For
the project's own stations, on-air operation opens only after an authority to operate is granted
(`docs/integration-plan.md`, stage 6b). Whether and how a participant's on-air walk runs is a
decision for Alex (section 8).

## 4. The submission

**What goes in it. Proposal.** One directory per run:

```
results/hardware-walks/<hardware-slug>/<run>/
    manifest.json     generated: what ran, on what, from which commit, with each exit code
    SHA256SUMS        generated: one line per file in the run
    <the tools' own output files, unedited>
```

- `<run>` is the run's UTC time, in the form the characterization export uses, `YYYYMMDDTHHMMZ`
  (`tools/station_char.py` header, `export`).
- `<hardware-slug>` and `manifest.json` are written by a tool from what the machine reports,
  never by hand. The manifest records the checkout's commit, the level reached, each command
  with its exit code, and the hardware facts read. Neither generator is built.
- The tools' own files are the evidence, copied as written: `last.json` and `last.txt` from a
  tier of `tools/agent_walk.py`, `m4-report.json` and `m4-report.txt`, `step0-pc.json`, the
  characterization's public export `LABEL-YYYYMMDDTHHMMZ.json`, and the radio walk's one JSON
  line.
- A run is never edited, and a new run is a new directory. The export already works so: "It
  refuses to overwrite: a new run is a new file" (`tools/station_char.py` header).
- A failed run is a result. Submit it as it is.
- No audio, no I/Q and no captures (section 5).

`results/` is where the repository keeps recorded results (`README.md`, Layout), and
`results/station-characterization/<label>/` holds the public copies for the project's two
reference stations.

**What the tools' files already leave out.** This describes the tools. It is not a rule of this
brief. `tools/agent_walk.py` masks "frequencies, calls and serials" in everything it prints,
logs or writes. `tools/radio_walk.py` puts out "no frequency", and its values are "never a
frequency or a decoded word". `tools/station_char.py export --public` writes the repository's
copy with `call` null, and `record` drops a value that looks like a frequency, a serial or a
call (each from the tool's header).

**How it is submitted.** By a pull request to greybeard-ale-public that adds one run directory
and changes nothing else.

- `README.md` sends all questions and bug reports to mars-suite issues and asks that none be
  opened here. It says nothing about pull requests. This repository has no contribution guide
  and no pull request template.
- A pull request is public from the moment it is opened. Intake review comes after that.
- A walk that needs a code change (a new radio data file, a driver fix) sends that as a separate
  pull request. A submission carries results only, and never changes a radio's `tested` flag in
  `plans/radios/`: that stays a maintainer's change, made on the evidence.

**How it meets the public sync.** This repository is a snapshot of a private one: "one commit
per snapshot, without the private history" (`README.md`). `docs/public-sync.md`, step 5, checks
for drift: "Public `main` can take commits of its own". For each file changed on public `main`
since the last export, the public blob must equal the export's. "If a file differs, the sync
would undo a public change. Stop and get that change into private first." So a merged
submission must be carried into the private repository before the next sync.
`docs/public-sync.md` states that constraint and gives no steps for it, and this brief adds
none. *Inference*: the constraint ends when development moves to this repository, which
`README.md` places at the first release.

**What intake checks. Proposal.** A maintainer, or an agent working for one, checks before
merge:

1. The pull request adds files under one run directory and touches nothing else.
2. Every file matches `SHA256SUMS`, and every file is listed.
3. The manifest's commit is a commit of this repository.
4. Each file parses, and a characterization export validates against
   `templates/station-characterization/export.schema.json`.
5. Each result agrees with its exit code, as `record` requires of the PC report: 1 "exactly when
   the report's overall is FAIL" (`templates/station-characterization/README.md`).
6. No audio, I/Q or capture file is present.

Intake cannot check that the files came from the hardware named. A submission is the
participant's report, made by the project's tools on a machine the project does not control,
and it is recorded as that.

## 5. Safety and rules for the participant

- **Use a spare device.** "A Raspberry Pi or a PC kept just for the station. Never your everyday
  computer." (`README.md`, How to get a station.)
- **Hold the licence for anything that transmits.** Levels 4 and 5 key a transmitter. The
  participant is the licensed operator and answers for the transmission.
- **Dummy load before air.** Level 4 comes before level 5, always. At level 4 no antenna is
  connected at any point, and the load is rated for the radio's full output, so it survives a
  wrong power setting (`docs/m8-dummy-load.md`, section 1; the rating is an inference there).
- **Stay at the radio while it can key.** The keyed group runs "under the owner's grant and
  supervision" (`templates/station-characterization/README.md`).
- **On a failed unkey, switch the radio off.** Exit 5 means PTT off is not confirmed. The
  tool's own message: "PTT OFF NOT CONFIRMED: switch the radio off" (`tools/eng_gates.py`).
- **No recordings in a submission.** The project keeps over-the-air recordings private: "never
  in a repo, a commit, an issue or a public page" (`CLAUDE.md`, Hosts and recordings). A
  submission carries measurements and logs. It carries no WAV, FLAC, raw audio, I/Q or samples
  file, and no cut of one.

## 6. The alpha route and issue #93

**The alpha route.** "Sign up at marscom.app", then "We run the checks. The results appear on
your status page." (`README.md`.) There the project runs the checks from its own side: the
characterization's `rx`, `scan` and `walk` records run over ssh from the project's host
(`tools/station_char.py` header). A user hardware walk is the other direction: the participant
runs the checks and sends the result, and the project needs no access to the participant's
machine. *Inference*: a walk brings no station service and no status page; those belong to the
alpha route. The two are complementary. The alpha route is the way to get a working station,
and a walk is a way to contribute a measurement.

**Issue #93, a member's radio-side install.** #93 is about installing the radio side on a
member's own station. Its plan is `docs/proposals/93-member-radio-install.md`, which is not in
this tree, so nothing here cites its lines. A walk installs nothing and decides nothing about
the installer. The link between them is evidence: a walk on a radio or interface nobody has
tested is the record of whether the installer's path works there. *Inference*: levels 2 to 4
depend on #93 wherever a step needs the installed controller or keying service. This framework
follows #93 for those steps and builds no second install.

## 7. Not built yet

Tooling:

1. **A participant-side entry point**: one command that runs a level on the machine it is on
   and writes the run directory. Today only `record LABEL pc` runs on the host measured; `rx`,
   `scan` and `walk` take `--ssh` from the project's host (`tools/station_char.py` header).
2. **The manifest and checksum generator** for a run directory.
3. **The hardware slug generator**, and machine capture of the profile facts now set by hand.
4. **The intake checker** for section 4's list.
5. **A brief for the participant's agent**: the level, the commands in order, section 5's stop
   conditions, and the run directory to write. The repository's `CLAUDE.md` is written for the
   project's own hosts and does not serve.
6. **A contribution guide and pull request template** for this repository.
7. **Steps for carrying a merged public commit into the private repository** before a sync.

Coverage:

8. **A walk for a radio with no data file**, or in a CAT family the drivers do not speak.
9. **Keying by anything but an RTS or DTR line.**
10. **Measured transmit steps on any SDR but the RSP2**, and scanning on any SDR but the RSP2
    and the RTL-SDR (`src/ale_scan.cpp`, `--source rsp2|rtlsdr`).
11. **T2 and T3 on a station other than the project's two.**
12. **An on-air walk between a participant and another station** (level 5).
13. **A physical audio loopback test.** `tools/sound_card_ppm.py` "measures the RTP receive
    stream only" (`checklist.json`, item `sound_card_clock`).

Not determined, rather than known absent:

14. **Whether a core built from the public phoenix_nest_mars serves as level 1's input.**
15. **Whether an outside participant can get test set T5** for level 0's full chain.

Facts with no machine capture:

16. **That a dummy load is connected.**
17. **A radio's model, on a family with no identity command.**

## 8. Open questions for Alex

1. **Where submissions live.** `results/hardware-walks/` in this repository, as proposed, or
   somewhere else.
2. **Pull requests here, and when.** `README.md` closes this repository to issues and is silent
   on pull requests. Does it take outside pull requests now, as a snapshot, or only once
   development moves here?
3. **Who reviews and merges**, and who carries each merged submission into the private
   repository before the next sync.
4. **The licence of submitted results.** The repository is GPL-3.0 (`README.md`). Nothing states
   what a participant agrees to by submitting.
5. **Personal data in a submission**: call signs, names, locations, serials and frequencies.
   This brief sets no limit, because that ruling is Alex's alone. Two existing statements bear
   on it. `docs/public-sync.md` records call signs and frequencies in the exported groups as
   ruled public ("Leave as is"). `templates/station-characterization/README.md` says a station's
   "call, name, address, frequencies and serials never go in the repo", and the tools mask or
   drop them (section 4).
6. **Transmitting levels for outside participants.** May a participant who is not an approved
   alpha tester run level 4, given that the checklist's keyed group waits on an accepted grant?
   May anyone run level 5 under this framework, and on what authority?
7. **What a result is used for.** Nothing in the repository says what a passed walk changes: a
   data file's `tested` flag, a published list of hardware, or anything on marscom.app.
