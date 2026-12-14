# Har, the second test host, as an alpha dev host

Har is an HP EliteDesk 800 G5 Mini running Linux Mint 22.3, with the user `rayven`. It is a dev
box with no radio of its own and no WireGuard. Its data store is its own USB SSD at `/srv/greybeard-store`
(since 2026-11-29 13:39Z). Its radio is the **857Draws unit**:
the Pi 4, the DRAWS hat and the FT-857D, with the Pi as the radio head below the modem (roadmap
#18, D17, and section 7, "The second station as one terminal"; Alex, 2026-11-29: *"har will use
the 857Draws unit as its radio"*). Har is the unit's upstream host, in place of munin. The unit's
receive audio reaches Har live, in the `Draws857` ALSA loopback (below, "The 857Draws unit").
Har runs the station straight from git checkouts on the host, as the alpha rule in `CLAUDE.md`
("Alpha: develop on the host") says.
No installer has been run on Har, and none is to be run there: never `become-gangleri.sh`,
`station-setup` or any `scripts/install_*.sh`.

Har is not Gangleri. It has its own call, which the operator enters on the kiosk's setup screen,
and its own identity and database, made fresh by the core on Har. Nothing of Gangleri's (its
identity, call, keys, store paths or restricted service tables) is copied to it. Where a host
name is part of a path, the scripts take `hostname -s`, which is `har`.

## The checkouts

| Checkout | Remote | Branch |
|---|---|---|
| `~/greybeard-ale` | `saga` = `ssh://saga.local/opt/repos/greybeard-ale.git` (Har's own key) | `dev/har`, from `saga/main` |
| `~/phoenix_nest_mars` | `origin` = GitHub over https, read only (no credential on Har) | `dev/har`, from `feat/appliance-core` |

Har pushes greybeard-ale to Saga. phoenix_nest_mars has no bare on Saga and no push route from
Har. A core change made on Har goes to the coordinator, not through a new route.

## Build

```
cd ~/phoenix_nest_mars/src/appliance-core
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release && cmake --build build -j8 --target appliance-core appliance-cli
cd ~/greybeard-ale/apps/gale-web && npm ci && npm run build
cd ~/greybeard-ale && cmake -S . -B build -DCMAKE_BUILD_TYPE=Release && cmake --build build -j8 --target ale-engine
# A bundle built on Saga for a host with no SDRplay API adds -DGALE_REPLAY_ONLY=ON: Saga has the API in
# /usr/local, and the default build would link libsdrplay_api.so.3 into ale-scan, which then does not
# start on the other host (CMakeLists.txt).
```

Packages from apt: `git cmake libsqlite3-dev libssl-dev zlib1g-dev libexpat1-dev nodejs npm cage
chromium libpam-systemd`. chromium is Mint's (`packages.linuxmint.com`), not Ubuntu's snap stub.

Har's umask is 002, so new files are group-writable. The service tables are refused when they are,
so the copy in `/etc` (below) is installed with mode 644.

## What runs

Boot target `multi-user.target`, as on Gangleri. lightdm does not start, so tty1 is the console.

| Unit | Kind | Runs |
|---|---|---|
| `appliance-core.service` | system, `User=rayven` | `~/phoenix_nest_mars/src/appliance-core/build/appliance-core`, API on 127.0.0.1:4100, gale-web on 127.0.0.1:4101 from `~/greybeard-ale/apps/gale-web/dist`. Data, captures and outbox under `~/greybeard-ale/local`. `--link controller --controller-socket /run/gale-rx/control.sock --controller-sis-dir /run/gale-rx`: each frame goes to gale-rx over SIS after the operator's y |
| `gale-rx.service` | system, `User=rayven`, `SupplementaryGroups=audio`, enabled | `~/greybeard-ale/tools/gale_rx.py run`, the station controller (below, "The station controller"). Control socket `/run/gale-rx/control.sock`, SIS socket `/run/gale-rx/sis-amateur.sock` |
| `gale-kiosk.service` | system, `User=gale-kiosk` | Gangleri's kiosk unit (`scripts/install_gale_kiosk.sh`, `docs/gale-kiosk.md`) on tty1, with gale-web's page checked in the checkout's `dist/` |
| `gale-kiosk-state.service`, `gale-kiosk-fallback.service` | system | as Gangleri's. `gale-kiosk-state` runs as rayven |
| `ale-engine.service` | user (lingering on) | `scripts/ale_engine_station.sh` from the checkout, 127.0.0.1:7373. Har has its own data store (above), so the amateur captures follow the service table's `data.captures` onto it, and go to `local/amateur/fallback/captures` only while the store takes no writes |
| `ale-lqa.service` | user | `scripts/ale_records_station.sh lqa`, with a fresh LQA database under `local/` |
| `ale-health.timer` | user | `scripts/ale_records_station.sh health` every 5 min. A host with no scanner sets `GALE_NO_SCANNER=1` in the unit (`tools/ale_health.py --no-scanner`): the front end and engine checks are skipped, so it records `ok` and exits 0 |
| `draws-rtprecv.service` | system, a dynamic user in `audio` | `draws-rtp recv`: the 857Draws unit's live receive audio from RTP into the `Draws857` loopback (below) |

Kiosk pieces:
- `/opt/gale/kiosk` is a symlink to `~/greybeard-ale/apps/gale-web/kiosk`.
- `/home/rayven` is mode `o+x` so that `gale-kiosk` can reach it.
- `/etc/pam.d/gale-kiosk` and `/etc/chromium/policies/managed/gale-kiosk.json` are root-owned
  copies of the files in that directory.
- The user `gale-kiosk` was made with `useradd --system --user-group --no-create-home --shell /usr/sbin/nologin`.

Service tables: `/etc/greybeard-ale/services/amateur.json` is a root-owned copy of the
checkout's public `plans/services/amateur.json`. The core and the Python tools take only
root-owned regular files, so it cannot be a symlink. Copy it again after the table changes in
the repo. No restricted table (MARS, SHARES, CFARS) is on Har.

## Not installed (radio hardware)

These are not on Har:
- gale-key: Har has no PTT line. The 857Draws unit keys itself, on the DRAWS hardware line.
- ale-scan: it needs a receiver for the scan.
- ale-engine-link: the overflow link to munin.
- ale-catchup: the data store.
- ale-world: it restarts the scanner.

## The station controller

gale-rx runs from the checkout with the 857Draws unit as its radio, a radio head
(`docs/station-controller.md`, "A radio head: the 857Draws unit").

| What | Where |
|---|---|
| The unit | `/etc/systemd/system/gale-rx.service`, written by hand as Har's other units are. The core's unit was switched to the controller on 2026-11-29; the old file is kept beside it as `appliance-core.service.bak-pre-controller-1129` |
| The radio table | `/etc/greybeard-ale/radios.json`, a root-owned copy of `plans/radios-har.json`: one row, `draws857`, driver `draws-unit`, ptt `draws-send` |
| Its settings | `~/.local/share/greybeard-ale/private/rx-sched/gale-rx.conf` (0600): `audio-card = Draws857`, `terminal = har`, the tables in `/etc/greybeard-ale`, `core-unit = appliance-core.service`, `bin-dir` and `gale-tx` in the checkout, `schedule-host = local` with no schedule (Har holds no net schedule), the unit's helpers, and `draws-dry-run` |
| The core's names (**interim**, issue #29) | `names-file = /home/rayven/greybeard-ale/local/plans/scan.plan` in gale-rx.conf, the core's default `scan-plan` path under its gale-dir `~/greybeard-ale/local` (`local/plans` mode 700). gale-rx writes the channel table's USB rows there as `chan` lines at start and on every `channels_reload`, so the core names a word's dial (`docs/station-controller.md`, "The core's naming file"). Set 2026-11-29 because Har's words all read `unlisted`. **Interim until the core names a word row by its `label`**: it does from phoenix_nest_mars 9e4c3c9. Once that core runs on Har and a new word shows its label, remove the line from gale-rx.conf (the backup is `gale-rx.conf.bak-pre-29-1129`) and the file |
| The modems | built in the checkout, as `scripts/install_rx_sched.sh` builds them: `build/rx-modem` (third_party/m110-modem), `build/rx-tx/m110a_tx_file`, `ale-rx` and `appc_rx` from `build`, all collected in `build/rx-bin`. The unit sets `GALE_M110A_TX_FILE` there. gale-tx needs `python3-scipy` from apt |
| Receive | the `Draws857` loopback, mono S16_LE 48 kHz, recorded continuously. Har holds its own data store, `/srv/greybeard-store` on its USB SSD (since 2026-11-29), and gale-rx's mover lands the recordings there from the private buffer (`rx-sched/rec`) |
| Channel | a send's claim tunes the unit with `draws-setfreq HZ DIG` on the Pi over ssh: the dial, the mode DIG by CAT, and the read back. With no schedule and no park, the radio stays on the last channel tuned |
| Transmit | `draws-send` on the burst gale-tx built, from `rx-sched/unit-tx`. Only while the dummy-load interlock holds (below, "The gate is on STEPS"). With `draws-dry-run = yes` it runs with `DRAWS_DRY_RUN=1`, contacts nothing, and the send is rejected as not keyed |

Checks, under the unit's groups:

```
sudo systemd-run --quiet --wait --pipe -p User=rayven -p Group=rayven -p SupplementaryGroups=audio \
  -E HOME=/home/rayven -E GALE_RX_AUDIO_CARD=Draws857 /usr/bin/python3 -I ~rayven/greybeard-ale/tools/gale_rx.py preflight
```

and the same with `check`.

## The 857Draws unit

The unit's side, the protocol and the measurements are in phoenix_nest_mars
`stations/draws-pi/README.md` ("Live receive over RTP", "The authorised channel list") and
`CHECKLIST.md` steps 22 to 25. On Har:

| What | Where |
|---|---|
| The phoenix_nest_mars branch with the unit's helpers | `~/draws-upstream`, a worktree of `~/phoenix_nest_mars` on `feat/draws-chancheck-rtp`, so the core's checkout stays on `dev/har` |
| `draws-send`, `draws-pull`, `draws-chanload` | `~/.local/bin`, from `~/draws-upstream` (CHECKLIST step 22). `~/.config/draws-station/upstream.env` logs in to the Pi as `rayven@192.168.5.216` with Har's own key and the Pi's host key pinned by address |
| The loopback | snd-aloop, id `Draws857`, loaded at boot (`/etc/modprobe.d/draws-snd-aloop.conf`, `/etc/modules-load.d/draws-snd-aloop.conf`) |
| The receiver | `/usr/local/bin/draws-rtp`, `/etc/draws-station/rtp.env` (`RTP_IFACE=eno1`), `draws-rtprecv.service`, enabled. Status in `/run/draws-rtp/status.json` |
| Its socket buffer | `/etc/sysctl.d/60-draws-rtp.conf` raises `net.core.rmem_max` to 1 MiB; the kernel gives the receiver 2 MiB, which held 911 of the stream's packets (9.1 s) in a test on Har |
| Recording the radio | `arecord -D hw:CARD=Draws857,DEV=0 -f S16_LE -r 48000 -c 1`, gale-rx's form. The device is root:audio 0660: a program that records needs the `audio` group. rayven is not in it over ssh |
| The channel table of record | `/etc/greybeard-ale/channels/amateur.json`, a root-owned copy of the checkout's public `plans/channels/amateur.json`, beside the service table copy above. Copy it again after the table changes |
| The unit's authorised channel list | Har's deploy (including `--fresh`) and every gale-rx start run `python3 -I tools/channels.py draws-install` from the checkout. This feeds the installed tables' authorised channels, including eligible follow-on data and voice, to `draws-chanload`. A missing or stale list can cause `draws-setfreq` exit 8. |

Nothing on Har keys the unit. `draws-send` orders a transmit, and every guard for it is on the
Pi: above all `/etc/draws-station/tx-enabled`, which stays absent except while the dummy-load
interlock holds.

**The gate is on STEPS.** The dummy-load step on Har's STEPS screen (typed `DUMMY LOAD`, then y,
given by an agent only on Alex's word, in its session, that the FT-857D feeds the dummy load) has
gale-rx write `tx-enabled` on the Pi, as root through `sudo -n` over the unit's ssh. It holds until
it is cleared or the antenna setup changes, never by time (Alex, 2026-11-30; `docs/gale-tx.md`,
"The dummy-load interlock"). The antenna setup here is the `draws857` row of the radio table above,
its antenna row and patch rows, and the tuner ports of the channel table of record. gale-rx removes
the file when the setup changes, on the clear step (typed `CLEAR`, which the core passes to the
controller), and at its own start when it does not hold. Confirming it again is the same step
again. The Pi's draws-txwav reads no clock since phoenix_nest_mars#6; one installed before #6
still refuses a file over 1 h old or not written today (UTC), until the unit's helpers are
installed again, and until then the dummy-load step must be made again after the hour. Every send
from Har needs it, and gale-rx reads it back from the Pi before each one
(`docs/station-controller.md`, "The dummy-load interlock"). A `tx-enabled` made by hand on the Pi
is not one gale-rx believes, and gale-rx removes it within 300 s. The bench, confirm-PTT and first
on-air rows do not apply on Har, and each says why.

`draws-dry-run` in gale-rx.conf is a dev setting, not the gate. With `yes`, nothing keys whatever
the interlock says, and STEPS says so.

**Open limit (phoenix_nest_mars#5).** draws-txwav checks the file's owner, mode, marker, radio and
host, and that `date` and `written` are well formed and on one day, but not the antenna setup. If gale-rx is not
running when the antenna setup changes, the file stays on the Pi until gale-rx starts again, and a
`draws-send` run by hand in that time keys the radio.

## 857Draws passband (step 16)

phoenix_nest_mars `stations/draws-pi/CHECKLIST.md` step 16, for the FT-857D only, on Alex's
ruling of 2026-11-29. The FT-857D has no optional filter, so the sweep ran once, with the radio as
it is.

| Radio | Optional filter menu shows (step 1) | -6 dB edges, filter off (step 16) | -6 dB edges, filter on (step 16) |
|---|---|---|---|
| FT-857D | No optional filter (Alex, 2026-11-28) | lower 105 Hz (the low end of the sweep, see below), upper 2690 Hz | no filter to turn on |

**The run.** The sweep file was `sox -n -r 8000 -c 1 -b 16 sweep.wav synth 20 sine 100-3800 vol
0.5`, made on Har and sent once with `draws-send`, on channel label 07DALE with `draws-setfreq ...
DIG`, into the dummy load. The Pi's tx record gives PTT on at 14:05:42.491Z and off at
14:06:02.817Z, with 20.0 s of audio. Gangleri's RSP2 recorded it on its amateur capture path, at
8000 Hz mono, with the clock from WWV and no lost audio.

**The sweep is exponential, not linear.** In sox 14.4.2, a `-` between the two frequencies is
an exponential sweep (sox(1), `synth`: "`-` Exponential: as `/`, but initial phase always zero"),
so time maps to log frequency. The fit of the received tone confirms it.

**The result, in audio Hz at the transmitter's input:**

| Level, relative to the 500-1500 Hz median | From | To |
|---|---|---|
| -1 dB | 178 Hz | 2500 Hz |
| -3 dB | 120 Hz | 2610 Hz |
| -6 dB | 105 Hz | 2690 Hz |
| -10 dB | 102 Hz | 2750 Hz |
| -20 dB | 100 Hz | 2840 Hz |

- The passband is flat within 0.5 dB from 300 to 2400 Hz, and within 0.2 dB from 500 to 2000 Hz.
- Above the upper edge the roll-off is steep: -0.9 dB at 2500 Hz, -6.3 dB at 2700 Hz and -25.6 dB
  at 2900 Hz. From about 3000 Hz up the tone is under the key-up floor.
- The received tone sits 4 Hz above the sent tone. That is the dial offset between the FT-857D and
  the RSP2.

**Method.**
1. Short-time spectrum: 512-point Hann window with a 64-sample hop, 30 to 3950 Hz.
2. Fit the frame peak frequencies to `100·exp(k(t - t0)) + offset`, with a robust least-squares
   fit. The fit gives k 0.18184/s against ln(38)/20 = 0.18188/s sent. Its median residual is
   3.9 Hz.
3. The fitted sweep starts 179 ms after PTT on and ends 143 ms before PTT off. Together that is
   the 326 ms the Pi's PTT lead and tail take.
4. Tone power is the total in-band power of each frame, minus the key-up floor. The key-up floor
   is the median in-band power with PTT on and no audio, after the file ends.
5. The level at each sent frequency is the median over a ±1 % band around it.
6. Edges are read from the fit's map of time to sent frequency.

**What limits the reading.**
- **The receiver's own filter.** Gangleri's capture chain has a sideband filter that passes 300
  to 3300 Hz of audio. Its transitions run from 300 Hz down to 0 Hz and from 3300 Hz up to
  3900 Hz (`src/channelizer.h:6-9`, `:188-193`).
  - So the upper edge, at 2690 Hz, is the FT-857D's. It sits inside the receiver's flat band.
  - The lower edge mixes the transmitter, the receiver's transition and the start of the sweep at
    100 Hz. A lower edge at or near 105 Hz says only that the chain passes down to about 100 Hz.
    It does not resolve the FT-857D's own lower edge.
  - Inference: the capture came through this channelizer. The sidecar does not name the chain.
- **The dummy-load leakage level.** The tone is 20.8 dB above the key-up floor and 24.0 dB above
  the receiver's floor with PTT off. That leaves about 20 dB of range, enough for the -6 and
  -10 dB points. The -20 dB points are at the noise.
- **Receive AGC.** The chain ends in a slow AGC (`src/channelizer.h:10`). Noise away from the tone
  stays within -2.6 to +2.5 dB of the key-up floor while the tone falls by more than 20 dB. So the
  AGC does not hide the edges.
  - Inference: near the upper edge, the noise away from the tone rises by about 1.5 to 2 dB
    against mid-band. If all of that rise is AGC gain, the -6 dB point reads outward by up to
    about 30 Hz, at the 3 to 4 dB per 50 Hz the roll-off has there. That is an upper bound.
- **Transmit ALC.** Inference, not measured: the flatness of 0.2 dB is flatter than a crystal SSB
  filter usually reads. The FT-857D's ALC, set in step 15 at this audio level, may be levelling
  ripple inside the passband. It cannot move an edge where the output falls steeply. No ALC or
  power reading was taken during the key.

## Update after a pull

```
cd ~/greybeard-ale && git pull && (cd apps/gale-web && npm run build)   # then reload the kiosk page or restart gale-kiosk
cmake --build build --target ale-engine && systemctl --user restart ale-engine
sudo systemctl restart gale-rx    # after a change to tools/; then the core, so SIS binds again at once
cd ~/phoenix_nest_mars && git pull && cmake --build src/appliance-core/build --target appliance-core && sudo systemctl restart appliance-core
```

The core settles its web root once, when it starts (`docs/gale-kiosk.md`, "A 404 from the
core"). A `dist/` that was missing when the core started needs a core restart.
