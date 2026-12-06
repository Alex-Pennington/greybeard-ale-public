# Terminal plan: one PC, power on, our terminal

The plan for the greybeard-ale terminal. It builds on `docs/integration-plan.md` stages 0 to 7
and does not repeat them. Labels: **measured** (a command was run), **read** (from a file or
doc), **Inference**. No frequencies appear here; test runs used made-up test channels.

> **Correction, 2026-11-25: the HP plan is stale (Alex).** The hardware changed. The terminal
> is Gangleri: a Dell OptiPlex 5070 running Linux Mint 22.3, station user `mint` (the machine
> that was voror's). It is not the HP EliteDesk 800 G5 Mini. Where this document says "the
> HP", that plan is stale; the text is kept as it was written. The Gangleri of the earlier
> sections and results is the old Zotac, now retired. On Gangleri the operator screen is the
> gale-web kiosk on tty1 (`docs/gale-kiosk.md`); gale-term is frozen and has no place in the
> field build (Alex, 2026-11-25).

## What done looks like (Alex, 2026-11-22)

- **R1:** *"ultamatly everything need to live on one pd dedicated to only this terminal/modem
  radio interface so thats what done looks like. if we need new hardware say so."* (pd = PC.)
- **R2:** *"note when i saw one pc i mean thats all it does, you turn it on and there is the
  terminal. no setup or install just like a hardware terminal in the old days."*

So done is one PC that runs the whole chain and does nothing else. You switch it on, and the
terminal is there. There is no setup on the unit.

## The short answer

- **New hardware was needed, and it is ordered.** Gangleri cannot be the one PC, even with
  every saving we plan (section 3). The whole chain needs about 4 times Gangleri's CPU.
- **The terminal PC is ordered:** an HP EliteDesk 800 G5 Desktop Mini, i7-9700 per the
  listing. Alex, 2026-11-22: *"Upgraded HP EliteDesk 800 G5 i7 9700 Mini Desktop Full Set -
  Windows 11"*, *"order just placed"*. The whole chain takes about 33 % of it, or 41 % if it
  turns out to be the 35 W i7-9700T (section 4).
- **Until it arrives, the chain runs split, as an interim step only.** Gangleri does the radio
  and the terminal, and munin decodes. This is the rule at `docs/integration-plan.md:25`. R1
  ends that rule at the HP.
- **munin stays the dev, build and factory host.** Alex: munin stays *"as a dev box (not
  wiping it or anything like that) until the 1 arrives"*.
- **The unit is an appliance.** It runs a minimal Ubuntu 24.04 image, flashed onto its
  internal SSD on munin before it ships. It has no login, no getty and no setup on the unit
  (section 2).
- **Licence blockers:**
  - No MELPe coder can ship. Our own tests use Codec2 until one exists (Q4).
  - The SDRplay API may not be redistributed.
  - `ale-scan` links the closed SDRplay library into GPL code. That is fine for our own
    units. Alex answered that units stay ours only (Q5), so it stays as it is (section 6).

## 1. What the terminal is

One program, `gale-term`, on the unit's screen. It shows panels and sends commands, and
decodes nothing itself. Chain parts stay separate programs, called as today
(`docs/integration-plan.md:32-39`).

**The layout is Alex's UI concept** [16]. On 2026-11-22 he chose "Yes, in text mode now
(Recommended)" for: rework gale-term into Incoming, Messages, Contacts, Call and a Signal
strip, in its green palette; clock, GPS and health move to a status line; the waterfall
comes with graphics later. That is the option label he chose and the question it answered,
not his words. `docs/gale-term.md` describes the screen as built.

- **Header:** the state (Idle, Scanning, Incoming, Linked), Settings, Help.
- **Main grid** (the concept's `1fr 320px`): Incoming, then Messages, on the left;
  Contacts, then Call, on the right.
- **Below:** the Signal strip (waterfall, channel, SNR, SYNC), then a status line.

| Panel | Shows | Reads from |
|---|---|---|
| Header state | Scanning when ale-scan is up; Incoming on a call to our own address; Linked from stage 6 | control socket `status`, scanner log, engine status; the word log; stage 6 link control (**new**) |
| Incoming | waiting for calls, with the window; a call to us: who, Answer and Decline (stage 6) | control socket `status`, engine `WORD` frames (`src/engine_proto.h:18-20`), word log |
| Messages | AMD text, then 110A / 110D messages: sender, time, text. Send is stage 6 | word log; modem verdict JSON, interface 3 (`docs/integration-plan.md:88-91`) |
| Contacts | stations heard, last heard, SINAD, favourites starred | `tools/lqa_db.py`, or the word log; a favourites file from the image |
| Call / Active Call | Call; once linked: who, timer, quality, End Call | stage 6 link control (**new**) |
| Signal strip | channel, SNR of the last word, SYNC (WWV clock state); waterfall with graphics | control socket `status`, word log, `local/wwv/`; the waterfall needs graphics (**new**) |
| Status line | clock set or not, fix age, WWV sync progress, GPS, health | `local/wwv/clock.json`, `clock_history.jsonl`, `local/gps/status.json`, `tools/ale_health.py:10-15` |
| Voice | voice heard, playback; later a mic for transmit | captures (`src/data_capture.h`), ALSA (**new**) |
| Transmit | key into the dummy load, what was sent | stage 6a (**new**) |

- **What M1 showed** (Calls, LQA, Clock, GPS, Health) is kept whole as a Details view.
  The status line and the Signal strip show it condensed.
- **The own address and favourites** come from files on the image. The operator never types
  them. Alex, 2026-11-15: *"user input of data is an antipattern"* (cc-dispatch-work
  `ALEX-STANDING-INSTRUCTIONS.md`, *Hardware and parts*).
- **Settings** is a read-only list of the options in use.
- **Controls:**
  - hold or release a window;
  - record a channel;
  - switch plan;
  - play a capture;
  - key transmit, stage 6a only.

  These need one new piece: a local control socket in `ale-scan`. Today it takes orders only
  from its command line and `local/override.txt` (`scripts/ale_scan_gangleri.sh:80-88`). The
  socket never restarts ale-scan, because a restart costs a WWV sync.
- **Transmit:** into a dummy load only (6a). On-air use (6b) opens only on the ATO from
  `tyr-mars-relations-orchestrator` (`docs/integration-plan.md:222-223`).
- **CUI:** the screen, its logs and any screenshot show Alex's channels. They stay on the
  unit. The source code holds no frequency.
- **Screen:** text panels on the Linux console first. That is an engineering choice;
  graphics come later (Q2, answered). The console needs no X or Wayland. Graphics would use DRM/KMS [4].
  In text, the concept's palette maps to the console:
  - with 256 colours, to the nearest xterm colours;
  - on the 8-colour Linux console, to green, yellow and red on black;
  - with no colour, to attributes.

  80x25 is the minimum screen. The waterfall waits for graphics.

## 2. The appliance

> **Correction, 2026-11-25: the HP plan is stale (Alex).** The hardware changed. The terminal
> is Gangleri: a Dell OptiPlex 5070 running Linux Mint 22.3, station user `mint` (the machine
> that was voror's). It is not the HP EliteDesk 800 G5 Mini. Where this document says "the
> HP", that plan is stale; the text is kept as it was written. The Gangleri of the earlier
> sections and results is the old Zotac, now retired. On Gangleri the operator screen is the
> gale-web kiosk on tty1 (`docs/gale-kiosk.md`); gale-term is frozen and has no place in the
> field build (Alex, 2026-11-25).

**At power-on:**
- UEFI boots the internal SSD.
- systemd starts the units.
- `gale-term` owns tty1.

There is no getty on any console and no login prompt. There is no first-boot wizard and
nothing to install. sshd listens only for munin's pushed updates and maintenance, never for
the operator.

**Factory steps.** These are done on munin before the unit ships, never by the operator:
1. Build the image with mkosi [5]. mkosi is not installed on munin yet. It runs as root, or
   unprivileged through user namespaces. munin has `kernel.apparmor_restrict_unprivileged_userns
   = 1` (**measured**), so the unprivileged route needs an AppArmor profile or that sysctl
   changed. Superseded 2026-11-22: mkosi is not installed on munin and does not need to be.
   The image builds as root inside a throwaway KVM VM on munin, which installs mkosi itself
   (`scripts/build_image.sh:9-25`, `docs/factory-image.md:23-45`).
2. Bake in the Wi-Fi and WireGuard credentials from munin. They are never committed.
3. Write the image to the unit's SSD, either on munin or on the unit booted from a factory
   stick. Set UEFI to boot the internal disk.

Step 3 needs hands once per unit; it is factory work. After that, nothing is ever done on
the unit.

**Image contents (Inference: this is the design):**
- **Target:** the HP 800 G5 Mini. The kernel needs:
  - `i915`, for UHD 630 graphics;
  - `e1000e`, for the I219-LM;
  - `snd_hda_intel`, for the HP's Conexant CX20632 codec ([15] p. 85; the front jacks are unused);
  - `snd_usb_audio`, for the USB audio interface (radio) and the USB headset (operator);
  - `cdc_acm`, for the GPS Arduino;
  - `wireguard`.
- **Base:** Ubuntu 24.04 minimal. Buildroot [6] costs weeks and gains nothing here. Its glibc
  is 2.39, the same as munin (**measured**), so munin's binaries run as they are. SDRplay
  supports Linux only on Ubuntu LTS up to 24.04 [7].
- **Root:** read-only, two root slots (A/B), an ESP.
- **Data:** `/var/lib/gale`, ext4 with its default ordered journal. It holds `local/`
  (plans, words, captures, LQA, the clock fix). The system journal is volatile.
- **Not installed:**
  - a desktop;
  - PipeWire (audio goes straight to ALSA);
  - ModemManager, which probes the GPS port (`docs/gps-pps.md:133-134`).
- **Never in the image:** the `sources/` tree (`scripts/deploy_gangleri.sh:39-42` already
  leaves it out), the MELPe reference coder, and the modem repo's `src/melpe_dist`.

**Device discovery: stable names, never `ttyACM0` or card 0:**

| Device | udev match | Name |
|---|---|---|
| RSP2 | USB `1df7:3010` (SDRplay's `66-sdrplay.rules`) | found by the API by serial (`ale-scan --serial`) |
| GPS Arduino | USB `2341:0069`, by its serial | `/dev/serial/by-id/usb-Arduino_UNO_R4_Minima_…-if00`, or a symlink `/dev/gale-gps`. `tools/gps_pps.py` takes `--port` |
| Radio audio | the USB audio interface, by its USB path | ALSA card id `gale-radio` |
| Operator audio | the USB headset (Q3), by its USB path | ALSA card id `gale-op` |
| Ethernet / Wi-Fi | MAC address | systemd `.link` names |

**Network.** This is an engineering decision, made here:
- The terminal runs fully with no network.
- Ethernet is the link. Wi-Fi is used only if an M.2 Wi-Fi card is fitted.
- WireGuard reaches munin when there is a link. Updates are pushed from munin when the unit
  is reachable.
- Nothing on the unit waits for the network.

**Power cut:**
- **Root:** read-only, so it cannot be damaged.
- **Data:** the ext4 journal keeps the filesystem consistent. A file being written can lose
  its last seconds.
- **Captures:** at boot, before the scanner starts, run `tools/repair_captures.py
  local/captures --idle-mins 0`. It finishes WAVs left without a sidecar
  (`tools/repair_captures.py:3-10`).
- **LQA database:**
  - `lqa_db.py` sets no journal mode (**read**: no `PRAGMA journal_mode` in the file), so
    SQLite's default rollback journal applies and each commit is atomic.
  - It keeps its read offset in the database and resumes from it (`tools/lqa_db.py:228-229`).
  - A torn last line is skipped (`:244-245`).
  - WAL is not needed.
- **Clock:**
  - **Measured:** Gangleri's boots -2 and 0 both start at 2025-11-25 18:16:32. Boot -1
    started at the right time (`journalctl --list-boots`).
  - **Inference:** that repeated second is a clock floor, so the RTC does not hold time
    over a power cut.
  - So the GPS is the boot clock. The terminal shows **"clock not set"** until the GPS has
    a fix.
  - This needs a new step that sets the system clock from GPS. `tools/gps_pps.py` only
    measures today (`docs/gps-pps.md:3-7`).
- **WWV:** every power-on restarts the WWV sync, about 40 minutes. The terminal shows it as
  "WWV sync: N min". Words are stamped with the GPS clock until the sync is done.

**Updates:**
- munin pushes a new root image over `ssh` into the idle slot.
- systemd-boot boot counting [8] boots the new slot a set number of times. When a boot
  fails to reach `gale-term`, the next boot falls back to the old slot by itself.
- systemd-sysupdate could fetch the images, but its man page marks it "experimental" [9].
  So the plan pushes from munin with a short script and keeps boot counting for the
  fallback.

## 3. CPU: why Gangleri cannot be the one PC

**Unit:** one munin core at 3.0 GHz.
- munin is an i7-9700 with turbo off (`no_turbo=1`).
- Gangleri is about 1.0 unit in total: 4 cores × 0.25. That is a ×4 scale, Inference.
  - PassMark single-thread [10], [11]: N2930 585 and i7-9700 2742, a ratio of 4.7 with
    turbo on.
  - Corrected to the clocks the two hosts actually run, the ratio is about 3.5.
  - The live cross-check gives about 4.0.

**Measured on munin** (Release build, no `-march=native`):

| Item | This worker | Review |
|---|---|---|
| ale-scan front end, 11-channel replay, 20 s | 15.1 to 15.3 s CPU, measured twice | 3.8 s |
| ALE decode, exact frequency only | 11.8 to 12.6 % per channel | 8.9 % |
| ALE decode, full ±500 Hz search | 49 to 51 % per channel | 52 % |

- **The two sets disagree on the front end and the exact-only cost.** The cause is not found.
  Both sets of runs used replay at radio pace.
- **The live figures are the basis, because they are not in dispute:**
  - munin's running `ale-engine` with 9 offsets: 223 % of one core (review) and 192 % (this
    worker, `/proc` delta over 60 s). It varies with the window in use.
  - Gangleri's `ale-scan`: 155 % of a Gangleri core, about 0.39 unit.
  - `sdrplay_apiService`: 49 %, about 0.12 unit.

**The whole chain, in units:**

| Part | Units | Basis |
|---|---|---|
| ALE decode, full search, live plan | 1.9 to 2.2 | live `ale-engine` on munin (**measured**) |
| Radio front end and cutting | 0.40 | Gangleri live, scaled |
| sdrplay_apiService | 0.12 | Gangleri live, scaled |
| WWV block | 0.38 | the brief's 90 % of Gangleri during a sync, scaled (Inference) |
| 110A receive at capture close | 0.38 | `m110a_rx`, 33 s of signal in 12.4 s (**measured**) |
| 110D receive | about 0.4 | Inference: no 110D transmitter on munin, T5 is on saga |
| Terminal, GPS, LQA, MELPe synth, TX audio | 0.05 | measured or Inference |
| **Total** | **about 4.0** | |

**Gangleri's best case** (review arithmetic):
- It assumes a shared filter bank (integration-plan stage 7) and a cheap ±500 Hz search.
  Neither is built.
- With both, the chain takes 0.91 to 1.15 of Gangleri's 1.0 unit before a WWV block
  (+0.38) or a 110A decode at capture close (+0.38).
- That leaves no headroom. **Gangleri cannot be the one PC.**

## 4. The terminal PC

> **Correction, 2026-11-25: the HP plan is stale (Alex).** The hardware changed. The terminal
> is Gangleri: a Dell OptiPlex 5070 running Linux Mint 22.3, station user `mint` (the machine
> that was voror's). It is not the HP EliteDesk 800 G5 Mini. Where this document says "the
> HP", that plan is stale; the text is kept as it was written. The Gangleri of the earlier
> sections and results is the old Zotac, now retired. On Gangleri the operator screen is the
> gale-web kiosk on tty1 (`docs/gale-kiosk.md`); gale-term is frozen and has no place in the
> field build (Alex, 2026-11-25).

**Ordered 2026-11-22 (Q1 is answered):** HP EliteDesk 800 G5 Desktop Mini, i7-9700 per the
listing, sold with Windows 11. The factory flash replaces Windows.

**CPU.** The listing says i7-9700. The Mini is offered with both the i7-9700 (65 W) and the
i7-9700T (35 W) ([15] p. 12), so the exact part is checked on arrival with `lscpu`.

| Part | PassMark multithread | Whole chain, about 4,300 points |
|---|---|---|
| i7-9700 (65 W) | 13,166 [11] | about 33 % |
| i7-9700T (35 W) | 10,581 [12] | about 41 % |

Both fit under M4's 50 % limit.

**The HP's facts** (read from QuickSpecs [15], Version 13, the Desktop Mini columns):
- **Audio** (pp. 19, 85):
  - The codec is a Conexant CX20632, not Realtek.
  - The front has one headphone port and one CTIA headset jack. The headset jack can be
    re-tasked as line-in, line-out, mic-in or headphone-out. There is no separate line-in.
  - The operator uses a USB headset (Q3), and the radio uses a USB audio interface (M4).
    The front jacks are not used.
- **USB** (p. 19): USB-A 3.1 Gen 1, 1 front and 2 rear; USB-A 3.1 Gen 2, 1 front and 2 rear;
  USB-C 1 front, with a rear USB-C as an option. That is 6 USB-A ports, not 5.
- **Ethernet:** Intel I219-LM, standard (p. 16). Wi-Fi is an optional M.2 2230 card (p. 2).
- **Storage** (p. 2):
  - two M.2 SSD slots (2230 or 2280);
  - one 2.5-inch SATA bay, which is not available with 95 W processors.
  - A unit built with M.2 storage has no SATA drive bracket (p. 19).
- **RAM:** DDR4-2666, 2 SO-DIMM slots, up to 64 GB (p. 16).
- **Power and noise** (p. 24, typically configured):
  - 13.11 to 13.27 W at idle at 115 V;
  - sound pressure 20 dB(A) at idle, 22 dB(A) on random disk writes.
- **Windows:** the QuickSpecs list Windows 10. The seller ships Windows 11. The factory flash
  replaces it either way.

**Sized against:**
- 1 unit is about 1,075 PassMark points: 13,166 × 3.0/4.7 GHz ÷ 8 cores.
- The whole chain, about 4.0 units, needs about 4,300 points; with 50 % headroom, about
  8,600.
- Too small: N100 and N150 (5,304 and 5,317), Raspberry Pi 5 (2,179) [12].
- The smallest classes that clear it are the i5-1235U (12,379) and the Ryzen 5 5625U
  (14,259) [12].

**munin was checked as the box and rejected:**
- It is Alex's desktop and the Claude host.
- Turbo is off in firmware (**Inference**: no file sets `no_turbo`).
- The whole chain would load it at 45 to 54 %.

**Not checked: RF noise** from the HP beside the HF receiver. M4 measures it.

## 5. munin: dev host, build host, factory (not wiped)

**Installed on munin, 2026-11-22**
(`sudo apt-get install -y build-essential cmake python3-numpy python3-scipy`):
- build-essential 12.10ubuntu1;
- cmake 3.28.3-1build7, with g++ 13.3.0;
- python3-numpy 1:1.26.4+ds-6ubuntu1;
- python3-scipy 1.11.4-6build1.

mkosi is still to install. Superseded 2026-11-22: mkosi is not installed on munin and does not
need to be. The image builds as root inside a throwaway KVM VM on munin, which installs mkosi
itself, while munin changes nothing (`scripts/build_image.sh:9-25`, `docs/factory-image.md:23-45`).

**Builds (measured):**
- greybeard-ale builds to `build/`.
- The modem repo builds out of its tree, into `<worktree>/.tmp/modem-build`. Its checkout
  stays clean.
- `tests/score_vectors.py`: 465/475, 0 false.
- Modem `ctest -L fast`: 7/7.
- `TMPDIR` points under the worktree.

**What moves from saga to munin:**
- the stage 1 test table (`docs/integration-plan.md:142-148`);
- the modem builds;
- the image.

The MELPe reference coder stays on saga only, so `tests/chain_test.py` stays there.

**Stage 1 table on munin:** `nice -n 10 tests/run_all.sh --via saga --modem-clone`. It pulls
T5, T7, T8 and T9 through saga, and saga's uror credential stays on saga. The modem is this repo's `third_party/m110-modem`, so `--modem-clone` does nothing and no modem repo is read. The four
rows that need the coder (T7 ×2, T10, m110a_check) show SKIP. The GPS firmware compile test
skips without `arduino-cli` and the `arduino:renesas_uno` core: saga has them in `~/.local/bin`
and `~/.arduino15`, munin does not. Superseded 2026-11-22: munin now carries arduino-cli 1.5.0
in `~/.local/bin`, from Arduino's release tarball checked against its published sha256, and the
`arduino:renesas_uno` 1.6.0 core, so the GPS firmware row runs there (25/25).

**Building for the unit:**
- Binaries are built on munin for the unit's CPU.
- Nothing is ever built on the unit. Today `scripts/deploy_gangleri.sh:45-48` builds on
  Gangleri; that ends.

**Interim links:**
- munin reaches Gangleri with `ssh gangleri`, with no key change needed (2026-11-22).
- The live engine link goes from Gangleri to munin directly. User unit
  `ale-engine-link` sshes to `munin-ale` and forwards port 7373
  (`scripts/install_scan_unit.sh`).
- `scripts/engine_tunnel.sh` is only a spare relay through saga.
- gale-term reaches Gangleri's tty1 through `scripts/install_gale_term.sh HOST`, run on
  munin (`scripts/install_gale_term.sh:4-71`). It copies the tools from HEAD, builds
  m110a_tx_file on munin, writes the getty@tty1 drop-in, and restarts only getty@tty1
  (and, with `--core`, the message core's unit appliance-core).
  `--uninstall` brings the login back. On the HP, the image owns tty1 instead (section 2).

**Gangleri today (measured):**
- ZOTAC ZBOX-CI320NANO, Celeron N2930.
- It boots a Linux Mint 22.3 live ISO from a Ventoy USB stick, with its persistence on a
  24 GiB `vtoy_persistent` volume (dm-1, per the review).
- It has an E3800 SATA AHCI controller with ports (`lspci`). A drive bay is likely but not
  confirmed: the spec page refused the fetch.
- Audio is an ALC892. Wi-Fi is a USB RTL8188EUS.

## 6. Licences

| Part | Licence (read) | Ships? |
|---|---|---|
| greybeard-ale | GPL-3.0-or-later (`LICENSE`, SPDX lines). Five small files lack the line: `tools/gps_probe.py`, `tools/proofs_check.py`, `tools/proofs_signalogic.py`, `scripts/gps-pps-start.sh`, `scripts/gps-pps-stop.sh` | yes, with its source |
| openALE, vendored | MIT. Its Golay table is LinuxALE GPL code (`third_party/openALE/README.md:8`) | yes |
| `sources/` trees | mixed; some have no licence (`sources/SOURCES.md`) | never |
| pennington_m110a_demod | GPLv3. `LICENSE` came back on 2025-12-10 (`52049c8`) and the EULA text was removed (`76e3ff1`). Only the README link is stale (`README.md:7`). 166 of 177 C/C++ files carry no SPDX line (review) | yes, with its source |
| modem `src/melpe_dist/lib/win64/*.a` | reference coder objects, no licence (`docs/harris-melpe.md:242`) | never |
| MELPe reference coder (saga) | Texas Instruments 1998 and Microsoft 2000-2001, "All rights reserved", in 62 headers (review). Every TI header says Texas Instruments has intellectual property rights on the MELP algorithm, and the coder includes ETSI GSM 06.06 code (review) | never, and never linked |
| SDRplay API 3.15.2 | SDRplay EULA, effective 12 Jan 2021 [13] | not ours to redistribute |
| Codec2 | LGPL-2.1. In the modem repo as `src/codec2_vocoder`, not built yet; `extern/codec2` is an empty submodule (`docs/harris-melpe.md:244`). M7 uses Ubuntu noble's `codec2` and `libcodec2-1.2` 1.2.0-2build1 instead, as separate programs (`c2enc`, `c2dec`), not linked (`docs/gale-voice.md`) | yes. It is the voice coder for our own end-to-end tests (Q4): not MELPe, no interop |

**The SDRplay EULA [13]:**
- §1.1 licenses use "in Object form".
- §1.2.1 allows use with SDRplay hardware only.
- §1.2.3 forbids reverse engineering.
- §2 makes the software confidential.
- §6 says it may report device details to SDRplay.
- §7 forbids transferring the rights.
- No clause grants redistribution.

**Linking:**
- `ale-scan` links `libsdrplay_api.so` (`CMakeLists.txt:41`) and the openALE library, which
  holds LinuxALE GPL code.
- A copy of that binary given to anyone else is GPL code combined with a closed library. It
  is not an aggregate [14].
- Our own use is fine.
- Alex answered Q5 "No, our own units only", so the linking stays as it is.
- The split below is needed only if that answer changes. **Inference, not legal advice:** the fix would be to move the SDRplay calls into a separate
  closed-side program that talks to ale-scan over a pipe or socket. The factory image
  installs the API from SDRplay's installer, kept in a private store on munin, and is never
  published.

**Voice:**
- No shippable MELPe coder exists.
- The clean-room synthesiser lacks the LSF, Fourier and 1200 bps codebooks
  (`pennington_m110a_demod/docs/harris-melpe.md:752-754`).
- No encoder exists at all.
- The STANAG 4591 codebooks need a person with NATO standardization access
  (`harris-melpe.md:727-730`).
- The reference coder's TI rights notice bears on the clean-room synthesiser and on any
  patent question. Whether those patents have lapsed is **not checked**.

**Not checked:** phoenix-wwv's licence (`wwv_live`). This task does not name that repo.

## 7. Milestones

> **Correction, 2026-11-25: the HP plan is stale (Alex).** The hardware changed. The terminal
> is Gangleri: a Dell OptiPlex 5070 running Linux Mint 22.3, station user `mint` (the machine
> that was voror's). It is not the HP EliteDesk 800 G5 Mini. Where this document says "the
> HP", that plan is stale; the text is kept as it was written. The Gangleri of the earlier
> sections and results is the old Zotac, now retired. On Gangleri the operator screen is the
> gale-web kiosk on tty1 (`docs/gale-kiosk.md`); gale-term is frozen and has no place in the
> field build (Alex, 2026-11-25).

M0 to M3 are interim, on Gangleri with munin decoding. From M5 on, everything runs on the one PC, the HP.

| # | Milestone | Exit test | Stage |
|---|---|---|---|
| M0 | munin is the dev and build host | the stage 1 test table runs on munin with one command | 1 |
| M1 | Read-only terminal on Gangleri (interim): Calls, LQA, Clock, GPS, Health | on Gangleri's screen, an engine word shows within 2 s; Clock and GPS match their status files; ale-scan is not restarted | 0 |
| M2 | Control socket in ale-scan; captures listed and played | a replay on munin is held and released from the terminal; on air, no WWV re-sync is caused | 0, 2 |
| M3 | Messages panel: 110A, then 110D, verdicts (interim, decoded on munin). Named "Data panel" here until 2026-11-22; the concept layout (section 1) calls it Messages | the stage 2 replay test, shown end to end in the terminal | 2, 3 |
| M4 | **Measure the HP on arrival.** Read `lscpu` (i7-9700 or 9700T) and the audio codec. Choose the USB audio interface for the transceiver (engineering, decided then) | the whole-chain replay (ALE, full search, on the live plan shape, plus WWV, 110A and 110D) at 50 % CPU or less on it; its noise floor beside the RSP2 no worse than with Gangleri: the same antenna and band, a quiet channel, the PC on against off | none (new) |
| M5 | **Factory image on the HP**: everything on the one box, decoding included | factory-flash on munin, then switch on: the terminal shows "clock not set", then the GPS time, then the WWV sync, then words, with no keyboard input; 5 power pulls give 5 clean boots, with captures repaired and the LQA database intact; it runs with the network unplugged | 0 to 2 |
| M6 | A/B updates pushed from munin | an update applies; a broken update rolls back by itself through boot counting | none (new) |
| M7 | Voice panel, Codec2 first (Q4), then MELPe | Codec2: speech sent from one of our units over 110A and decoded on another of our units (or a replay of the same chain) matches a direct Codec2 decode of the sent bits. MELPe: the stage 4 exit, with audio played from the terminal (blocked on a coder) | 4 |
| M8 | Transmit into the dummy load from the terminal | the stage 6a exit, started from the terminal | 6a |
| M9 | On air | the stage 6b exit, only once the ATO comes from `tyr-mars-relations-orchestrator` | 6b |

**M4 is one command:** `scripts/m4_measure.sh --via saga --host HP`. `docs/m4-measure.md`
records what it measures and the munin baseline. On munin the chain without WWV took 42.0 to
43.5 % of the machine (**measured**, a noisy box).

**Needs hands:**
- a monitor and keyboard on Gangleri (M1);
- the HP, set up beside the RSP2 for the noise test, and the USB audio interface plugged in (M4);
- a USB headset to buy for the operator (Q3);
- the factory flash, once per unit (M5);
- the transceiver, dummy load, CAT and audio cables (M8);
- listening to the first voice decodes (M7);
- the GPS PPS tap (`docs/gps-pps.md:31-42`).

## Decisions that are Alex's

None is open. Every question has been answered:

| Q | Question | Answer, 2026-11-22 (option label, not his words) |
|---|---|---|
| Q1 | which PC | HP EliteDesk 800 G5 Desktop Mini, ordered (section 4) |
| Q2 | the screen | "Text first, graphics later (Recommended)" |
| Q3 | operator audio | "USB headset" |
| Q4 | voice before a MELPe coder | "Codec2 for our tests (Recommended)" |
| Q5 | units to anyone else | "No, our own units only" |
| Q6 | rework gale-term into the concept layout (section 1) | "Yes, in text mode now (Recommended)" |

The ATO is never one of these. The transceiver for stage 6 is `integration-plan.md:255-256`.

## Not established

- Why this worker's front-end and exact-only figures differ from the review's.
- 110D CPU: there is no transmitter on munin.
- MELPe encoder CPU: no coder exists.
- `wwv_live` alone: the brief's figure is used.
- The HP's exact CPU (i7-9700 or 9700T): read on arrival (M4).
- RF noise from the HP: M4 measures it.
- MELP patent lapse.
- phoenix-wwv's licence.

## References

[1] A. Pennington, *greybeard-ale*, GPL-3.0-or-later, saga:/opt/repos/greybeard-ale.git (mirror github.com/Alex-Pennington/greybeard-ale).
[2] A. Pennington / Phoenix Nest LLC, *pennington_m110a_demod*, GPL-3.0, https://github.com/Alex-Pennington/pennington_m110a_demod.
[3] dl3hc, *openALE*, MIT, https://github.com/dl3hc/openALE (vendored at `1f0fb89`).
[4] The Linux Kernel documentation, "Kernel Mode Setting (KMS)." [Online]. Available: https://www.kernel.org/doc/html/latest/gpu/drm-kms.html
[5] systemd project, *mkosi*, LGPL-2.1-or-later, https://github.com/systemd/mkosi.
[6] Buildroot, "The Buildroot user manual." [Online]. Available: https://buildroot.org/downloads/manual/manual.html
[7] SDRplay Ltd., "SDRplay API." [Online]. Available: https://www.sdrplay.com/api/
[8] systemd, "Automatic Boot Assessment." [Online]. Available: https://systemd.io/AUTOMATIC_BOOT_ASSESSMENT/
[9] systemd, "systemd-sysupdate" (marked Experimental). [Online]. Available: https://www.freedesktop.org/software/systemd/man/latest/systemd-sysupdate.html
[10] PassMark Software, "Intel Celeron N2930 @ 1.83GHz." [Online]. Available: https://www.cpubenchmark.net/cpu.php?cpu=Intel+Celeron+N2930+%40+1.83GHz
[11] PassMark Software, "Intel Core i7-9700 @ 3.00GHz." [Online]. Available: https://www.cpubenchmark.net/cpu.php?cpu=Intel+Core+i7-9700+%40+3.00GHz
[12] PassMark Software, CPU pages for Intel Core i7-9700T, N100, N150, Core i5-1235U; AMD Ryzen 5 5625U, 5560U, Ryzen 7 5825U; "ARM Cortex-A76 4 Core 2400 MHz." [Online]. Available: https://www.cpubenchmark.net/cpu.php?cpu=<name>
[13] SDRplay Ltd., "End User Licence Agreement," effective 12 Jan 2021, in SDRplay_RSP_API-Linux-3.15.2.run.
[14] Free Software Foundation, "Frequently Asked Questions about the GNU Licenses" (#MereAggregation, #GPLIncompatibleLibs). [Online]. Available: https://www.gnu.org/licenses/gpl-faq.html
[15] HP Inc., "HP EliteDesk 800 G5 and HP EliteOne 800 G5 Business Desktops PCs," QuickSpecs c06320288, DA-16479, Version 13, Oct. 31, 2019. [Online]. Available: https://www.bw-pc.uni-freiburg.de/downloads/datasheets/datenblatt-bwpc-hp-elitedesk-800-g5.pdf
[16] A. Pennington, "PC-ALE - Concept UI." [Online]. Available: https://alex-pennington.github.io/pcale-ui-concept/
