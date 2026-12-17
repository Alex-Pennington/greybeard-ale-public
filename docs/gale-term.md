# gale-term: the terminal (M1, M2, M7 Codec2, in the concept layout)

`tools/gale_term.py` shows the chain's state on a text screen. It runs on the Linux console
with no X and uses curses from the Python 3 standard library, so it needs no package. It
decodes nothing. It reads files the chain already writes. It never connects to
`ale-engine`, which serves one front end at a time (`src/ale_engine.cpp:281-289`).

The screen follows Alex's UI concept [1], in text. On 2026-11-22 he chose "Yes, in text
mode now (Recommended)" for reworking gale-term into Incoming, Messages, Contacts, Call and
a Signal strip, with clock, GPS and health on a status line and the waterfall later with
graphics (`docs/terminal-plan.md` section 1). That quoted text is the option label he
chose, not his words.

M2 adds controls. Given `--control PATH`, gale-term gives `ale-scan` orders through its
control socket: hold, release, record, plan. Without `--control` it sends nothing, as in M1.
Playing a capture is local and works either way. The command code lives in
`tools/gale_ctl.py`, apart from the screen layout, so any layout calls the same functions.

The Send screen (`t`) turns a typed message into a 110A burst WAV with `gale-tx`
(`docs/gale-tx.md`) and lists it as `queued, not keyed: stage 6a`. Enter writes files and
nothing else. The one exception is the stage 6a action, `k`, which is shown only on munin
(`gale_key.KEY_HOSTS`) and only when `TX_DIR/DUMMY_LOAD_CONFIRMED` exists. It runs gale-key, which keys the FT-897D into a dummy
load and plays the newest queued WAV (section Send, `docs/m8-dummy-load.md`).

## Run it

```
python3 -I tools/gale_term.py                      # every source under ./local
python3 -I tools/gale_term.py --dir ~/greybeard-ale/local --gps ~/gps-pps/out/status.json
python3 -I tools/gale_term.py --once               # one 80x25 screen as plain text, then exit
python3 -I tools/gale_term.py --once --size 132x43 --view help
```

Polls run at most once a second. Between polls the program sleeps in curses' key wait, so
it never busy-waits. The LQA database is read every 10 s.

### On a unit's console, with the message core

`scripts/install_gale_term.sh HOST`, run on munin, puts gale-term on HOST's tty1 as the ssh
user. Its `--help` lists every path it writes. With `--core DIR` it also installs the
message core. It needs DIR, a checkout of phoenix_nest_mars at `feat/appliance-core`.
`--core-ref` picks the commit (default HEAD):

```
scripts/install_gale_term.sh HOST --core DIR --core-ref REF --own-address ADDR --no-tx
```

`--no-tx` leaves gale-tx and m110a_tx_file on HOST as they are: neither is built, copied or
run, and the core's `--tx-cmd` is the gale-tx already there.

Beside `gale_term.py` it installs `gale_key.py` (Send's `k`, stage 6a; it shows only on munin,
with `tx/DUMMY_LOAD_CONFIRMED`; on any other host gale-key refuses to key), `gale_cat.py` (gale-key's Hamlib backend) and `gale_voice.py`
(the Voice view). gale-term imports `gale_key` at start, so a copy without it does not run.
For the Voice view it installs Codec2 to `~/.local/lib/greybeard-ale/codec2-1.2.0-2build1/`:
`c2enc`, `c2dec` and `libcodec2.so.1.2` from Ubuntu noble's `codec2` and `libcodec2-1.2`
packages, checked against the SHA256 pinned in the script and unpacked on munin
(`docs/gale-voice.md`, Where Codec2 comes from). The drop-in sets `GALE_CODEC2_ROOT` to it.
apt installs nothing on HOST. HOST must be x86_64. `--no-codec2` leaves it out, and
`--codec2-debs DIR` takes the two `.deb` files from DIR instead of `apt-get download`.

- appliance-core is built on munin from `src/appliance-core` (committed files only, Release,
  no `-march=native`) and copied to `~/.local/lib/greybeard-ale/appliance-core`. The staged
  copy's `--check` runs on HOST before anything is replaced.
- A system unit, `appliance-core.service`, runs it as the ssh user (`User=`), with
  `Nice=10` and `CPUQuota=25%`, `Restart=on-failure`, enabled in `multi-user.target`. It
  has no `After`, `Wants` or `Requires` on `ale-scan` or `ale-engine-link`, which are user
  units. A system unit cannot be ordered against them, its reload is the system manager's
  (the one the tty1 drop-in already needs), and the user manager that runs the scanner
  is never reloaded.
- gale-term gets `--core-port 4100` (or `--core-port N`), and the core listens on
  `127.0.0.1:N` only.
- The launcher, `~/.local/lib/greybeard-ale/appliance-core-launch`, puts the core's places on
  its command line, which wins over the settings file: `--db-dir DIR/core`, `--captures
  DIR/captures`, `--outbox DIR/core/outbox`, `--api-port`, `--link-socket` (gale-term's
  `--control`) and `--tx-cmd ~/.local/bin/gale-tx`. DIR is `--dir`. The one settings file
  is `DIR/appliance.conf`. It is copied from `appliance.conf.default` at the first start
  and never overwritten. A file that sets `tx-cmd`, `tx-arg` or `advisor` is refused, and
  so is one that sets the transmit route: `link`, `s5066-peers`, `s5066-port`, `s5066-sap`,
  `s5066-ttl`, `s5066-confirm`, `s5066-broadcast` or `appa-port`. The core sends only by
  gale-tx's burst WAV.
- The station is `station` in that file, else the first address in `DIR/own_address.txt`
  (the file gale-term's own address comes from). With neither, the launcher stays active
  in a `no station` state, shown by `systemctl status appliance-core` and `DIR/core.json`,
  and does nothing until it is restarted. The installer never makes up a station, and with
  `--core` it refuses to start when there is no station.
  `--own-address ADDR` (A-Z and 0-9, at most 15 characters) writes `DIR/own_address.txt`
  with ADDR on its own line when that file is absent. When the file is there and says
  anything else, it is not overwritten, and the run stops before anything is changed.
- The core runs without the scanner's control socket: link state is read when the
  socket is there.
- The core's only send action is gale-tx writing a burst WAV into `DIR/core/outbox`.
  Nothing installed here reads, plays or forwards that outbox, and nothing keys a radio.
- Before it changes anything, the installer refuses in these cases:
  - `sudo -n` fails;
  - `--dir` is missing;
  - the ssh user has a user unit `appliance-core`;
  - the port is held by anything but this installer's own core;
  - there is no station.

  Then it works in this order:
  1. It backs up what the run replaces.
  2. It writes the own address.
  3. It installs the core, restarts it, waits up to 20 s for `127.0.0.1:PORT` to accept a
     connection, and checks that the unit is active. If any of that fails, it prints the
     last 20 lines of `journalctl -u appliance-core` and stops, and tty1's gale-term, its
     files and its drop-in stay as they were.
  4. It installs gale-term's files.
  5. It writes the tty1 drop-in last, and restarts `getty@tty1`.

  It restarts `appliance-core` and `getty@tty1` and nothing else. It reads `ale-scan` and
  `ale-engine-link` before and after, and fails when one that was active is not. It never
  starts, stops, restarts or reloads them.
- Each run backs up what it replaces into a new directory, `~/gale-term/prev/<UTC
  time>/` (`-2`, `-3` when the name is taken). That covers the tools, `DEPLOYED_COMMIT`, the
  drop-in, gale-tx and m110a_tx_file, and the core's files and unit. No earlier backup is
  overwritten or removed.
- `--remove-core` stops and disables the core, removes its unit and link, rewrites the
  drop-in without `--core-port` (both are backed up first), and restarts `getty@tty1`.
  `--uninstall` does the same for the core and removes the drop-in instead, which brings
  the login back. Either way the core's program and data stay.

## The screen

At 80x25, from made-up fixtures (every station, channel and message below is fake):

```
 GALE-TERM                                      * INCOMING   o Settings  ? Help
+- INCOMING --------------------------------------++- CONTACTS word log -------+
| INCOMING CALL  W1ABC -> K5JKL                   ||   station    heard SINAD  |
| 18:26:47Z FAKE-NET 1234.500, 16.0 dB, 19 s ago  || * W1ABC       19 s  16.0  |
| Net Control                                     || * K2XYZ     15 min  14.1  |
| [ Answer ]  [ Decline ]  link control: stage 6  ||   N3DEF     40 min  11.2  |
+-------------------------------------------------+|   W4GHI     50 min   9.5  |
+- MESSAGES 3 ------------------------------------+| * K9ZZZ          -     -  |
| 18:12Z K2XYZ        CHECK IN COMPLETE - ALL     ||                           |
|                     STATIONS NOMINAL            ||                           |
| 18:02Z 110A 1200S   UNVERIFIED: modem quality   ||                           |
|                     only, not content-checked   ||                           |
|                     500 GALLONS WATER 1000 MRE  ||                           |
|                     TO SHELTER 5                |+---------------------------+
| 17:47Z N3DEF        NET CONTROL CHANGE AT 1500Z |+- CALL --------------------+
|                                                 || [ Call ]  stage 6         |
|                                                 || no call in progress       |
|                                                 || link control: stage 6     |
| [ Send ] t  file only, not keyed: stage 6a      ||                           |
+-------------------------------------------------++---------------------------+
+- SIGNAL ---------------------------------------------------------------------+
| CH FAKE-NET | SINAD 16.0 dB | SYNC WWV 10 min | waterfall: graphics later    |
+------------------------------------------------------------------------------+
 18:27:07Z | clock set, WWV 10 min | GPS fix 9 sats | scanner running, link up
 q quit  ? help  o settings  v captures  i details  t send  w voice  read only
```

- **Header.** `GALE-TERM`, the state, `o Settings` and `? Help`. From 100 columns up it also
  reads `Automatic Link Establishment`.
- **Main grid.** Incoming (6 rows), then Messages, on the left. Contacts, then Call (6
  rows), on the right. The right column is 36 % of the width, at least 28 and at most 48
  columns: the concept's `1fr 320px` (`draw_main`, `tools/gale_term.py:1614`).
- **Below.** The Signal strip (3 rows), the status line, then the key line.

Below 80x25 the same layout is drawn and cut to fit. It never fails, down to 1x1.

### State

The header's state is read from what the chain shows (`model`, `tools/gale_term.py:1163`):

| State | When |
|---|---|
| Incoming | a call (`call` or `call-partial`, not `call-end`) to one of our own addresses ended within `--incoming-s` (default 60 s) |
| Scanning | ale-scan is up: its socket answers with any state but `stopping`, or `ale-scan.log` shows it running, or `engine_status.json` has a front end connected |
| No data | `--dir` is missing or read-only (checked at every poll). The Incoming panel says `No data partition - --dir missing` (or `read-only`) and the status line `no data partition`. gale-term keeps running. It wins over every state but Linked |
| No radio | no scanner is up, and `--radio` (`radio.json`, written by the image's `ale-scan-launch`) says `"radio": "no radio"`. The Incoming panel says `No radio - <why>`, from the file's `why`, and the status line `no radio`. A scanner seen up wins over the file. Its other states (`no plan`, `replay`, `rsp2`) stay Idle |
| Idle | none of those. The Incoming panel says why |
| Linked | never, until stage 6 builds link control. The model always holds `link = None` (`tools/gale_term.py:1198`) |

With `--data-error TEXT` there is one screen only: the header `NO DATA`, TEXT in full, the
clock, and `q`. Nothing is read and every other key does nothing. The image's
`libexec/gale-term-launch` passes it when the data partition is not mounted
(`docs/factory-image.md`, The data partition).

Our own address comes from `--own` (default `DIR/own_address.txt`): one address per line,
`#` starting a comment. Without that file nothing can be told apart as a call to us, so the
state is never Incoming, and the panel says `no own address`. The file comes with the
unit's image. Nothing is typed on the unit.

### Panels and their sources

A missing source shows `no data`. A source past its age limit shows `stale (age)`. A file
that does not parse shows `unreadable`. A line that does not parse is counted and skipped. A
panel that fails shows `panel error` (Details view) and the others go on.

- **Incoming / Scanning.**
  - Scanning: `Scanning - waiting for incoming calls...`, with the window in use. That is
    the window, the plan's windows and its channels, from the socket's `status` (labels
    from `--plan`). Without the socket, it is the last word's window and channel.
  - During a WWV block: `WWV clock sync (ALE goes on alongside)`.
  - Incoming: the caller, whom it called, the time, channel, SINAD and age, and the
    favourite's name. `[ Answer ]` and `[ Decline ]` are shown inactive, `link control:
    stage 6`.
- **Messages.** Newest first, each with its time (`HH:MMZ`), sender and text, wrapped to at
  most 3 rows (4 for a queued send). `[ Send ] t` opens the Send screen. It reads
  `gale-tx not found` when there is no gale-tx to run. Its sources:
  - AMD text from the word log. The rule is `lqa_db.messages`' rule, kept to the AMD text
    alone (`amd_texts`, `tools/gale_term.py:307`): a CMD word whose three characters are
    ASCII-64, continued by DATA/REP words. The binary commands (LQA and others) are not
    messages. The sender is the transmission's caller.
  - Modem verdicts beside the captures. `ale-engine --on-capture` runs
    `tools/modem_verdict.py` as each capture closes (`src/ale_engine.cpp:18`). That tool writes
    `CAPTURE.modems.json`, with one verdict per burst, and writes each decoded burst's payload
    beside the capture as `CAPTURE.m110a.N.bin` or `CAPTURE.m110d.N.bin`
    (`tools/modem_verdict.py:7-19`). A burst counts when its verdict has `success` 1.

    **Every modem message is labelled unverified.** `success` comes from the modem's
    probe-quality gate, not from a check of the bytes: 110A has no CRC
    (`tools/gale_rx.py:2078`). A 110D verdict's `success` is `m110d_rx`'s `payload=decoded`
    with `wid_checksum=ok` (`tools/modem_verdict.py`, `verdicts_110d`). Neither compares the
    bytes with what was sent (Inference: the checksum is named for the wave ID, and
    `m110d_rx`'s source is not in this repo). On a fading channel the modem reports `success`
    1 over wrong bytes. No file gale-term reads carries a content verdict: gale-rx's re-encode
    check (`tools/gale_rx.py:2078-2083`) runs only on gale-rx's own recordings. So each 110A and
    110D message, from `modems.json` or from the older files below, leads with
    `UNVERIFIED: modem quality only, not content-checked` in the calling colour (bold in
    mono), on the row with its time and sender. Its text follows on the rows below, in the
    normal colour, not the bright one that AMD text and core messages use. The label wraps to
    two rows at 80 columns, and the text then gets two rows. When only one row is left at the
    foot of the pane, the label's first row shows and the text does not. The bytes are never
    hidden for being unverified. The text shown depends on the payload:
    - Every byte printable ASCII (tab, CR and LF become spaces): the payload as text.
    - Anything else: `N bytes binary`. Bytes that are not text are never shown.
    - `payload_kind` `harris vocoder` (600H, 1200H, 2400V): `voice, N s`. N is `payload_bits`
      over the mode's rate (Inference: the vocoder runs at the mode's own rate, as 1200H's
      MELPe 1200 does, `tools/m110a_check.py:93-101`).
    - A payload file that is missing, holds a name outside the capture directory, is over
      64 KiB, or whose sha256 differs from the verdict's: `N bytes, <why>`.
    
    A capture with a `modems.json` is read from that file alone, because its
    `CAPTURE.m110a.json` holds the same bursts. A capture with only the older
    `CAPTURE.m110a.json` (`tools/m110a_check.py:7-10`), or a `CAPTURE.m110d.json` in the same
    shape, is still read. There the payload is the message's `hex`, under the same rule. Without
    `hex` it is the `text` field, as before. The 1200H voice length is MELPe 1200 frames of
    67.5 ms. The time of a burst is the capture sidecar's `utc_start_unix` plus `start_s`, or the
    capture name's time without a sidecar. Verdict files are re-read only when the directory or
    a file changes.
  - Messages queued from the Send screen (below), from `--tx-dir`. The sender column reads
    `sent`. The text reads `110A MODE queued, not keyed: stage 6a:` and then the message.
  - With `--core-port N`, the message core (appliance-core) on `127.0.0.1:N`, through
    `tools/gale_msg.py`. Each poll asks it `status`, and `log` with `after` set to the last
    event seq already read, so only new log lines come back. `list` (at most `--core-n`,
    default 20) and `queue` are asked on the first poll and then only when the log brought new
    lines, the status counts changed, or 30 s passed (`CORE_REFRESH_S`). With the core idle that
    is two loopback requests a poll, as before. When the core answers again after a poll it did
    not, the log is read from the start, because a restarted core numbers its events again.
    A message still in the queue shows its place in the sending order after its state
    (`queued #1`). The newest log line sits above `[ Send ]` as `core log HH:MMZ ID TEXT`. The
    header adds the queue counts, for example `core q0 s0 a1 f1 in1` (queued, sent, acked,
    failed, received), then the core's net when it has one: `net NET-3 open`, or a scheduled
    net `due NAME HH:MMZ` or `next NAME HH:MMZ` (the core's `status` fields `net` and
    `next_net`). When the core does not answer, the header reads `core not running` or
    `core no reply`. A core message's sender column is the station it came from, or `to
    STATION` for one going out. Its text reads `core PRECEDENCE STATE:` and then the body on one
    line, with control characters shown as `?`. An incoming FLASH or IMMEDIATE message, and a
    failed one, are drawn in the calling colour. Its time is the core's `updated_at`
    (Inference: Unix seconds; the fake core in `tests/test_gale_msg.py` uses small numbers).
    Without `--core-port` the core is never asked.

  **Sender of a modem message.** No verdict names the station that sent the burst, so the
  sender is joined from the ALE words. It is the caller of the last `call` transmission on the
  capture's channel (the sidecar's `khz`) that ended at most 30 s before the burst, or up to
  2 s after it. The 30 s is ale-engine's after-call capture hold (`LINK_HOLD_S`,
  `src/data_capture.h:42`). The 2 s covers where `start_s` falls in the burst's preamble
  (Inference). A joined sender is shown with a trailing `?`, as in `AAA?`, because it is
  inferred, not decoded, and the waveform and mode then lead the text: `110A 1200S: ...`,
  on the row below the label.
  Soundings and calls on other channels never match. Without a match, the sender column
  shows the waveform and mode (`110A 1200S`). The join only sees the words in memory: the last
  5000, read from the last 512 KiB of the word log at start. An older capture keeps the
  waveform.
- **Contacts.** The stations heard, most recent first, with last heard and best SINAD. They
  come from the LQA database (`MAX(sinad_mean)` per caller, as in M1), or, without one, from
  the transmissions in memory. A station in `--favourites` (default `DIR/favourites.txt`,
  `ADDRESS [name]` per line) gets a `*`. Its name shows where there is room. A favourite not
  heard yet is listed last, with `-`. With no file, no station is starred. The file is
  re-read when it changes, and comes with the image like the own address.
- **Call / Active Call.** `[ Call ]` is shown inactive (stage 6): `no call in progress`.
  When stage 6 provides a link, the same panel becomes Active Call: who, a `MM:SS` timer,
  quality, `[ End Call ]` (`draw_call`). That layout is tested, and nothing feeds it yet.
- **Signal strip** (`draw_signal`, `tools/gale_term.py:1531`):
  - `CH`: the channel. From the socket, that is the window's first channel, with `+N` more
    and `wW/N`. Without the socket it is the last word's channel. It shows the plan label,
    else kHz.
  - `SINAD`: the last word's SINAD. The concept's slot says SNR. The word log carries
    SINAD (`src/scan_common.h:102-105`), so that is what is shown, under its own name.
  - `SYNC`: the WWV clock state. `WWV <age>` (`stale` past `--clock-max-h`), `WWV syncing
    N min` while a block runs, `GPS pps|nmea` when only the GPS sets the clock, or `none`.
  - `waterfall: graphics later`: the concept's waterfall slot. It is always shown.
- **Status line.** The M1 data, condensed: UTC time, then:
  - the clock: `clock set, WWV <age>` or `GPS <source>`, or `clock not set`;
  - `WWV sync N min` while a block runs;
  - `GPS fix N sats`, `no fix`, `stale` or `no data`;
  - `health <state>` and the problem count from `health.json`, or, without it,
    `scanner <state>, link up|DOWN` from the scanner log;
  - ADC overloads and timeline restarts, and words with lost samples in the last hour, when
    there are any.

  When it is too long for the width, the last items are dropped. An order's reply or a
  playback message takes the status line for 15 s.

### Views

| View | Key | What |
|---|---|---|
| Help | F1 | the keys, what is inactive and why, the states |
| Settings | `O`, F2 | read only: own address, favourites, the incoming window, control socket, audio device, intervals, stale limits, and every source path with present or absent. Nothing is set here |
| Captures | `v` | the Control panel (`status` and the last reply) and the newest captures, the pick marked `>` |
| Details | `i` | the M1 panels as they were: Clock, GPS, Health, Control, Calls (every transmission, not only messages), LQA, Captures |
| Voice | `w` | Codec2 voice heard (pick, play) and a WAV to send as a 110A WAV; see Voice below |
| Forms | `f` | `--core-port` only: the message core's level-zero forms, and Keymasters (`K`); see Forms below |
| Message screens | `m p o c s a r e b g u` (main screen) | `--core-port` only: the core's Message Machine screens; see Message Machine screens below |
| Tuner | `l` (main screen) | `--core-port` only: the LDG AT-200PC antenna tuner, through the core; see Tuner below |
| Guide | `?` | the operator guide, served by the message core, from any screen; see Guide below |

The same key again, `Esc`, `m` or Backspace returns to the main screen from the older views.
On the main screen `m` opens MSG-INBOX. On a message screen, Esc goes back one screen, and
`q` or F10 goes to the main screen. The guide goes back to the screen it was opened from.

## Keys

### Keys moved for the message core's screen spec

The core's screen spec (phoenix_nest_mars `src/appliance-core/docs/gale-term-mm-bbs-screens.md`
at 3bb2370) gives the main screen `m p o c s a r b g u` and `?` for the guide. Seven keys gale-term
already used there moved. Nothing else changed. Each new key was checked against every key the
main screen takes: none collides with a capital already in use (`H` hold, `T` training).

| Was | Now | What |
|---|---|---|
| `?` | F1 | Help. `?` is the guide on every screen |
| `o` | `O` (F2 as before) | Settings |
| `a` | `A` | play the picked capture |
| `s` | `S` | stop playing |
| `r` | `R` | release the hold (`--control`) |
| `c` | `C` | record a channel (`--control`) |
| `p` | `P` | switch plan (`--control`) |
| `?` (a form) | `h` | the field's help, on the Forms screens |
| `G` (this branch) | `?` | the guide |

Keys on other screens do not collide and stay as they were: Voice's `a`/`s`, Send's `c`, Forms'
`K`, `e`, `E`, `R`, `P`. `T` (training) works on the main screen only, because MSG-VIEW's `T` is
Transmit. On the main screen `q` still quits gale-term.

### The main screen

Every key the main screen takes is on screen at 80x25 (finding B4, and a test checks it):
- With `--core-port`, the key lines are the spec's message keys (`m inbox  p pending  o
  outbox  c new  s search  a activity  r reports  e resends`), then the rest (`b bbs  g guard  u routes
  t send  f forms  w voice  v captures  i details  l tuner`), then `q quit  ? guide  F1 help  O
  settings  T training  A play  S stop`. With `--control` the scanner orders follow (`h/H hold
  R release  C record  P plan`). The lines wrap to as many rows as the keys need, and the
  panels above give up a row for each.
- Without `--core-port`, one line: `q quit  v captures  i details  t send  w voice  A play
  S stop`, with `read only` when there is no `--control`. With `--control`, two lines, ending
  in the scanner orders. `?`, `O` and `F1` are on the header, which is clickable too.

| Key | What | Needs `--control` |
|---|---|---|
| `q` | quit (stops a capture playing). On a message screen: back to the main screen | no |
| `?` | the guide (below), from any screen, the first-start screen included. On a question it is No, like every key but `y` | no |
| F10 | the main screen, from any screen | no |
| `T` | enter or leave training (below), after one question. Main screen only. On a question it is No | `--core-port` |
| F1, `O` / F2, `v`, `i` | Help, Settings, Captures, Details | no |
| `Esc` | back | no |
| `j` / `k`, down / up | pick a capture. The pick stays on its file when new captures arrive | no |
| `A` | play the picked capture with `aplay` | no |
| `S` | stop playing | no |
| `h` | hold the window the screen shows, for 600 s | yes |
| `H` | hold a window: asks `WINDOW [SECONDS]`; SECONDS default 600, at most 900 | yes |
| `R` | release the hold | yes |
| `C` | record a channel: asks `CHANNEL SECONDS` (at most 900); CHANNEL is its dial in kHz or its plan label | yes |
| `P` | switch plan: asks `NAME` | yes |
| `m` `p` `o` `s` `a` `r` `e` `b` `g` `u` | MSG-INBOX, MSG-PENDING, MSG-OUTBOX, MSG-SEARCH, MSG-ACTIVITY, MSG-REPORTS, RESENDS, BBS-SETUP, BBS-GUARD, BBS-ROUTES | `--core-port` |
| `c` | MSG-COMPOSE: a new message (the Send screen's compose, below) | `--core-port` |
| `l` | TUNER: the LDG AT-200PC antenna tuner (Tuner, below) | `--core-port` |
| `t` | the Send screen (again: back) | no |
| `w` | the Voice view (again: back) | no |
| Tab (Voice view) | switch the list `j` / `k` move in: voice heard, or WAVs to send | no |
| `a` / `s` (Voice view) | play the picked voice heard / stop playing | no |
| `1` `2` `3` (Voice view) | pick the mode: 1200S, 1200L, 2400S | no |
| Enter (Voice view) | send the picked WAV: gale-voice and gale-tx write it to `--tx-dir` | no |
| `1` `2` `3` (Send screen, file route) | pick the mode: 600S, 1200S, 2400S | no |
| `c` (Send screen) | switch between the message core route (the first one with `--core-port`) and the file route | `--core-port` |
| `1` to `4` (Send screen, core route) | pick the precedence: FLASH, IMMEDIATE, PRIORITY, ROUTINE | `--core-port` |
| Enter (Send screen) | file route: type the message, check it with `DE AAM402` in front, `y`, then gale-tx writes it. Core route: type the station, then the message | no |
| `n` (Send screen, core route) | a new message: the template picker, then its form (below) | `--core-port` |
| `f` | the core's forms (below) | `--core-port` |

A prompt cancels on empty input. Answer, Decline, Call and End Call have no key: they are
stage 6.

## Send

The Send screen (`t`) writes a short text message as a 110A burst WAV, for stage 6a. Enter
plays nothing and keys nothing. Only `k` keys, and only into a dummy load (below).

- **The service of a send (Network management; #18 section 2).** A send carries its own
  service. There is no station transmit world: `local/world`, `local/tx_world`, `GALE_WORLD` and
  gale-msg's world resolver retire from every send path here. gale-term loads the service tables
  once at start through the one loader (`tools/services.py`; `--services-dir`, default as the
  loader's). A service may send when it has a table and the table's `transmit` is true; anything
  else is refused, naming the service, never treated as a default.
  - Send (Enter) and Voice write a WAV of `--service S`, and tag its record with `service` (and
    `world`, the same value, for one release). Without `--service` they write nothing: "name
    the service of this terminal's sends: --service S". gale-tx gets `--service S`; it has no
    `--tx-world`.
  - `k` keys the newest queued WAV only when its service may send and the radio's channel, as
    the core reports it (`radio_channel`), is of that service. An untagged WAV names no service
    and is not keyed.
  - The core's traffic (send, compose, forms, reply, retransmit, QSL, requeue, resend, routing)
    is routed by the core, the only guard between services. gale-term checks only that an item
    it acts on (a message replied to, retransmitted, receipted, requeued or resent) names a
    service that may send: its `service`, else `world` for one release. An item that names none
    is refused.
  - **Private names** (Network; the tables' `messages.names_private`, docs/services.md). A Send
    or Voice text of service S is checked against the station's own names of every other service
    P whose table says `names_private: true`. A whole-word match needs a keyboard y to its own
    question, "S send names this station's P call NAME: send anyway? y/N", where S and P are the
    tables' display names. With no question to ask it is not written. P's names:
    - its calls: the addresses in its `keying.identity_file` (under `--dir`); a service whose table
      names none keys with the station's own address, `--own` (DIR/own_address.txt), and the
      core's `station`;
    - its nets: each file in DIR/net_plans whose own `service` line names P, by its name and its
      channel labels. A file with no such line is the net schedule's service's: the one service
      whose `receive.scan_plan` is a net schedule (`.txt`), and so are the core's `net` and
      `next_net`;
    - its channels: `--plan`'s `chan HZ LABEL P` lines, and its `record`/`voice` labels when the plan
      names P; the scanner status's `channel_labels` whose `channel_services` entry (else
      `channel_worlds`, for one release) is P.
    No service's name is in the code: which services keep their names private is the tables'.

- **What it asks.** The message text, and a mode from a short list: 600S, 1200S, 2400S
  (`gale_ctl.TX_MODES`). `1`, `2` and `3` pick the mode, and 600S is picked at start. Enter
  asks for the text on the bottom row. The text is printable ASCII, at most 160 characters
  and the line's width. The level is -10 dBFS peak, asked for explicitly
  (`gale_ctl.SEND_LEVEL_DBFS`, passed as `--level-dbfs -10`), and the screen shows it on its
  own `level` line. Carrier, lead and tail are gale-tx's own defaults: 1800 Hz and 200 ms
  each (`docs/gale-tx.md`, Command). gale-tx has no default mode (`tools/gale_tx.py:127`).
- **Why -10 dBFS, not gale-tx's -6.** 6a run 6, 2026-11-24, into the dummy load: 2400S WAVs
  at -10 dBFS decoded exact at 11.7 dB, while the Send screen's 2400S WAV at gale-tx's
  default -6 dBFS arrived 8 dB weaker with the same spectrum, at SNR 3.8 dB, and failed
  (`docs/m8-dummy-load.md`, section 7, *Run 6*). Inference, not established: at -6 dBFS the
  SCU-17/FT-897D audio path or the ALC folds the power back. gale-tx's own default is
  unchanged; only gale-term asks for -10.
- **Every message starts with `DE AAM402`.** Alex, 2026-11-24: *"makse sure our test messages
  allways start with DE AAM402"*. When the typed text does not start with `DE AAM402` (exact,
  upper case), the Send screen puts `DE AAM402 ` in front of it. Text that already starts with it
  is kept as typed. The prefix counts toward the 160 characters. The bottom row then shows the
  final text, `write MODE "DE AAM402 ..."? y/N:`, and nothing is written without `y`. The prefix
  is one constant, `gale_ctl.TEST_PREFIX`, applied by `gale_ctl.prefixed_text`, which
  `gale_ctl.start_send` also calls. gale-tx itself never adds it: it carries any payload file
  byte for byte (`tests/test_gale_term.py`, `test_gale_tx_carries_payload_files_byte_exact`).
- **What it writes.** In `--tx-dir` (default `DIR/tx`): `<UTC>-<MODE>.bin`, the payload, the
  final text's bytes (with the prefix). It then runs `gale-tx --waveform 110a --mode MODE --in
  <UTC>-<MODE>.bin --out <UTC>-<MODE>.wav --level-dbfs -10` and, when that exits 0, writes
  `<UTC>-<MODE>.json`:
  `unix`, `waveform`, `mode`, `payload_file`, `wav`, `state` (`queued, not keyed: stage 6a`)
  and `gale_tx`, gale-tx's JSON line. A second message in the same second gets `-2`, and so on.
  gale-tx runs in the background. The screen keeps polling and shows the result on the status
  line.
- **When gale-tx refuses or fails.** Exit 2 (for example, a payload holding the 110A EOM bit
  pattern, `docs/gale-tx.md` Exit status) shows `gale-tx refused: <its message>`. Any other
  failure shows `gale-tx failed: ...`. No file is left behind. Quitting while gale-tx runs
  stops it, and it leaves no file either.
- **gale-tx.** `--gale-tx PATH`. The default is `gale-tx` on `PATH`, else
  `~/.local/bin/gale-tx`, where `scripts/install_gale_term.sh` installs it (on saga,
  `scripts/install_dev_modem.sh` links it there). When it is not
  there, Messages reads `[ Send ]  gale-tx not found` (on the core route it reads `[ Send ] t
  through the message core`, or `core not running`), the Send screen says `gale-tx not
  found: sending is off` and the path it looked for, and Enter asks for nothing.
- **The core route (`--core-port` only).** With `--core-port`, the Send screen opens on the
  core route, so a message goes through the core's queue, acks and log. `c` switches between
  the core route and the file route. Without `--core-port` there is only the file route. On
  the core route, `1` to `4` pick the precedence from a list: FLASH, IMMEDIATE, PRIORITY, ROUTINE (Z, O, P, R; ROUTINE at start). Enter asks the station,
  then the text. Both are checked as `gale_msg.parse_send` checks them (station: letters,
  digits and `-`, at most 16), and the text as on the file route. Then gale-term sends one
  `send` to the core. The reply shows on the status line (`core queued ID to STATION
  (PRECEDENCE)` or `core refused: ...`), and the message's state then shows in Messages.
  gale-term only hands the message to the core on loopback. What the core's modem then does
  depends on how the core is run, and this repo cannot say (NOT DETERMINABLE here: the core
  is the appliance's program, run with `--loopback-pair` in `tests/test_gale_msg.py`).
  `tools/gale_msg.py` and `tests/test_gale_msg.py` come from the message-core work
  (`feat/gale-msg-panel`). Its separate Messages panel was not taken: the core is one source
  of the one Messages panel.
- **The core's transmit path.** gale-term hands a message to the core and nothing more. What
  goes on the air afterwards depends on how the core is run, which gale-term cannot see. The
  core's README (phoenix_nest_mars `src/appliance-core/README.md` at 0f40915) describes these
  ways to run it. On greybeard-ale, the core runs `gale-tx` itself and moves each WAV into
  its outbox for greybeard-ale's transmit stage, and the README says "The core never keys a
  radio". With `--loopback-pair A,B`, two stations are wired back to back with no modem. With
  the stub `gale-tx`, the WAVs are not modem signals and a stub channel carries them. So the
  core route's `Send` stays the same as the file route's: nothing in gale-term keys a radio
  or plays audio, and whether a queued message reaches a transmitter is decided by the
  transmit stage that reads the core's outbox. A core installed by
  `scripts/install_gale_term.sh --core` has no such stage: its outbox is
  `DIR/core/outbox`, and nothing reads it.
- **Never played.** The queue is listed in Messages and on the Send screen, never in
  Captures, so `a` cannot play a queued WAV. `--tx-dir` may not be the captures directory:
  gale-term refuses to start.
- **Stage 6a, `k` (file route only, munin only).** Stage 6a is approved for munin's FT-897D
  only. On munin (`gale_key.KEY_HOSTS`, read from the host's own name), when
  `TX_DIR/DUMMY_LOAD_CONFIRMED` exists, the Send screen shows a "Stage 6a" block (the interlock
  state and the newest queued WAV) and the key line shows `k key 6a`. Without the file, or on
  any other host (Gangleri included, where the installer ships `gale_key.py`), neither is
  shown, and gale-key itself refuses to key or to write the interlock file there.
  - `k` refuses when the interlock does not hold (another day, over 12 h old), when nothing
    complete is queued (the WAV's JSON missing, or without gale-tx's summary), or while gale-tx
    is still writing.
  - Otherwise it asks `6a: key NAME (MODE, S s) into the DUMMY LOAD? y/N`. On `y` it runs
    `gale-key --dummy-load --tx-dir TX_DIR --wav <that WAV>` (`--gale-key PATH`, default
    `tools/gale_key.py` beside gale-term) in a session of its own. The status line then shows
    `6a: keyed NAME for S s, PTT off sent`, or gale-key's reason and exit status.
  - gale-key holds every keying guard itself: the interlock again, the channel list, the level
    cap, blocked signals, PTT off on every exit, and its watchdog.
  - Ctrl-C in gale-term, and quitting, send gale-key SIGINT; it unkeys and exits 4. gale-key's
    own session keeps the terminal's Ctrl-C from reaching it any other way.
  - If gale-key ends by a signal or with an exit status outside 0-4, gale-term runs `gale-key
    --unkey` and shows `6a: RADIO MAY BE KEYED` on the status line and in the Send screen. When
    the run ended because gale-term was quitting, the warning is also printed after the screen
    closes.
  - Whatever the route or the interlock file do meanwhile (`c` to the core route during the
    run, the core's compose screen, the file removed mid-burst), Send shows the run: header
    `(6a: KEYED now)` and the `KEYED  NAME: gale-key running (Ctrl-C unkeys)` line, and after an
    abnormal end `(6a: RADIO MAY BE KEYED)` and the alarm. The compose screen carries it in
    its header.
  - The core's outbox is not offered here; `gale-key --wav` takes any WAV from the command line.
  - The interlock is the 6a guard, not an ATO. `docs/m8-dummy-load.md` has the radio, the cables
    and the procedure.

### Compose (core route, `n`)

The guided compose flow follows the core's `docs/api.md` (phoenix_nest_mars
`src/appliance-core/docs/api.md` at 0f40915). Every check, hint, example and right value is
the core's. gale-term only shows them.

- **Picker.** `n` asks `compose_templates` once, the first time, and lists the templates by
  title and id. `j`/`k` move. The two rows above the status line give the summary, the usual
  procedure and the precedence. Enter asks `compose_form` for that template, in its usual
  procedure. Esc goes back to the Send screen.
- **Form.** Each field takes one line: `>` on the current one, then the label (`*` when
  required), the value, and the hint in dim when it fits. An empty field shows its example in
  dim (`e.g. ...`). Defaults come filled in from the core. A choice field (`prec`, `choice`)
  and a Y/N field show their choices with the current one in brackets, `[R] P O Z`. Enter on
  one opens a list (`j`/`k`, Enter takes it, Esc leaves it), and nothing is typed. Enter on
  any other field asks on the bottom row. A several-line field (`lines`, `strips`,
  `addresses`, `metars`, `groups`) asks one line at a time, and an empty line ends it. An
  empty first answer leaves the value as it was. The line under the title gives the
  template, the procedure, `N error(s) to fix` or `ready to send`, and `break lines at 69: Y|N`.
  The two rows above the status line give the current field's hint and example. When the
  draft is clean they read `Clean: r reads the whole message, s sends it.` instead. The form
  scrolls to keep the current field on screen.
- **Checks.** After every change (an edit, a pick, `f`, `w`, `x`, `d`, a new procedure),
  gale-term sends the whole draft to `compose_check`: every field as a flat key, defaults
  included. The procedure goes too, once `p` has picked one. The issues sit under their
  field: `ERROR`, `WARNING` or `TIP`, the core's text, `Right: VALUE` and `Fix: ...`, coloured
  by level. The current field's issues are wrapped in full and add `(f takes it)`. Issues
  about the message as a whole come first.
- **Preview and send.** When the check has no errors, `r` shows the core's `preview` in a box
  (`j`/`k` scroll, any other key closes it). `s` sends with `compose_send` only then, and only
  after one question, as for the forms' traffic (Calls that queue traffic, below). The
  question is offered only while the core's `status` `modem` names the gale-tx burst route or
  the loopback pair. Off that route `s` is refused with the reason, `not sent: the core's
  route is not gale-tx WAV files (...)`. The question names the message (or `a reply to
  ID`), the station it goes to and the calls it goes to over the air, the precedence and
  procedure, `queued on the core's outbox as WAV; not keyed`, and every value set. Only `y`
  sends. Every other key is No, view keys and `?` included, and sends nothing (`not queued
  (No): nothing was sent`). Keys typed ahead are dropped first. After the `y` the route is
  asked again, and a changed route sends nothing. Each send asks again. While
  any error stands, gale-term asks nothing and the status line reads `not sent: N error(s)
  to fix first`. When the core refuses all the same, its issues replace the shown ones and the
  status line reads `core refused: ...`. On success, a box shows `Queued ID` and the
  message as the core built it, serials and all. Closing it closes the form, and the Send
  screen's `last` line reads `core queued ID (PROCEDURE)`.
- **Advice.** `a` asks `compose_advise` about the current field, and `A` about the whole
  message. The answer shows in a box titled with the field and the `source` (`builtin`, or
  the `--advisor` helper the core was started with), and with `advisor_error` when the
  helper failed. The core gives a helper 10 s, so this call waits up to 12 s
  (`gale_msg.ADVISE_TIMEOUT_S`). Every other call waits 1 s. The screen does not repaint
  while it waits.
- **The Send screen's core route** also lists the queue in sending order (`Waiting to go`, the
  first 4) and the last three log lines (`Core activity`).

| Key (form) | What |
|---|---|
| `j` / `k`, down / up | the next or previous field |
| Enter | edit the field: a list for choices and Y/N, else typed |
| `f` | take the right value the check offers for the current field (errors first) |
| `a` / `A` | advice on the current field / on the whole message |
| `w` | Break lines at 69 characters: Y or N (N at start, as the core sets it) |
| `p` | the template's next procedure that the core can send (one marked not available is skipped). Values already set are kept |
| `x` / `d` | clear the field / put its default back |
| `r` | preview the whole message (only when clean) |
| `s` | send it (only when clean) |
| Esc | back to the picker (from the picker: the Send screen) |

At 80 columns the key line shows `Enter edit` to `Esc back`, then `? guide`. Wider screens add
`j/k`, `x`, `d`, `p` and `A`, in that order, as they fit. The table above lists them all.

- **Secret fields.** A compose field that the forms would treat as secret (`"secret": true`,
  or a key or check of `frequency` or `passphrase`; forms' `field_secret`) is typed with the
  echo off and shows as `(typed, hidden)`. The question shows it as `set, not shown`. Every
  text from the core (issues, preview, advice, the reply) has it replaced by `****`. Closing
  compose drops it. No compose field from today's core is secret.

The quick route: Enter on the core route asks a station and a text for the core's plain
`send`, which takes no template and gets no guidance. It queues traffic too, so it takes
the same route check and one question on the bottom row: `queue PRECEDENCE to STATION on the
core's outbox as WAV, not keyed? y/N:`. Only `y` sends. Anything else, an empty answer
included, sends nothing. The route is asked again after the `y`.

Typing the message is operator traffic, not data entry. The standing rule against typed data
is about figures a machine can report (`~/cc-dispatch-work/ALEX-STANDING-INSTRUCTIONS.md`,
"User input of data is an anti-pattern"). The brief for this work keeps the typing to the
message text and the mode.

Proof, on munin, with no radio (`tests/test_gale_term.py`, `SendLoopback`): every listed mode
is typed, written by the real gale-tx, put in as a capture, and decoded by
`tools/modem_verdict.py` with `m110a_rx`. Each payload comes back bit-exact, and Messages shows
the typed text with the sender joined from a made-up call. It runs when `m110a_tx_file` and
`m110a_rx` are found (`GALE_M110A_TX_FILE`, `GALE_M110A_RX`, or the installer's paths) and is
skipped otherwise.

## Forms (the message core's level-zero forms, `f`)

A member opening a sealed box has no shell, so every level-zero document goes in through a
form the core serves: the call, cards, the station book, channels, schedules, startup
bundles, keymasters, key tapes and handouts, backup and restore, and the forms themselves.
gale-term draws them all from the core's form calls and has no code per form. It follows the
core's `docs/forms.md` and `docs/api.md` (phoenix_nest_mars `src/appliance-core` on
`feat/appliance-core` at 5f05c5f, which has 21 built-in forms).

- **The list.** `f` asks `form_list` and lists the forms in the core's `order`, by id and
  title, with `edited here` or `from bundle ...` when a form was changed. The two rows above
  the status line give the summary. Enter asks `form_get` and opens the form. `e` shows the
  form's template (`form_template_get`), read only.
- **A form.** Each field takes one line: `>` on the current one, the label (`*` when
  required), the value, then the suffix and the mask in dim, for example `(HHMM)`. The form's
  fixed values (the template's `SET`) come first, as `set by the form: KEY = VALUE`. The line
  under the title gives the form, the call it runs for the answers given (`runs
  keymaster_accept`), `ready` or `N to fix`, and where the form came from. The two rows above
  the status line give the field's help; `h` shows it whole, with the mask, in a box (`?` is the guide).
- **Masks, on entry.** A choice (`A,B,C`, `@source`) and a yes/no (`Y,N`) are picked from a
  list and never typed. The list starts on `(none)`, so Enter alone picks nothing: there is
  no default selection. A several-choice field (`@stations+`) marks with Space. A time
  (`HHMM`, `DDHHMM`, `YYYYMMDD`, `YYYYMMDDHHMM`) and a pattern (`X`, `A`, `N`, `#`) are checked
  as typed, with the core's own rules, along with `max` and `upper`. A value that does not fit
  is not taken, and nothing is sent. The status line names the field and what it wants and
  never repeats the value. `TEXT` asks one line at a time, and an empty line ends it.
- **What the core will take.** gale-term reads each form's template (`form_template_get`)
  with the core's own rules, ported line for line from `forms.cpp` at 5f05c5f. That covers
  `parse` and `parse_field`: directive words in any case, flag keys in any case, the label
  never read for flags, `nosend` and `again=` fields not sent, and the help block skipped.
  It resolves the values the way `check_values` does: trimmed, upper case where the core
  upper-cases, YES and NO as Y and N, and a field left empty taking its default. Every
  value is drawn and sent as resolved, so a default goes explicitly and is never left for
  the core to fill. Clearing a field with a default (`x`, or `(none)` in a list) shows the
  default, because that is what the core takes. The call a form runs (its `WHEN`), the
  questions below and the route check are all decided on the request the core will build
  (`forms.cpp:838-850`): SET values first, then each sendable field under its `as=` name.
- **The core's checks.** After every change gale-term sends every value to `form_check`. Its
  `problems` sit under their fields in the error colour. `s` checks again, and sends
  `form_submit` only when the check is clean (`not submitted: N field(s) need a look`
  otherwise). When the core refuses all the same, its problems replace the shown ones. Its
  reply shows in a box, with the core's `next` and the forms it offers next (`Next: ...`).
  Closing the box goes to the list, on the first of them.
- **`P`** asks `form_get` again with the values typed, so a form with a `PREFILL` key (the
  designator for CHANNEL) fills from what the station holds.

### Secret fields: frequencies and passphrases

A field is secret when `form_get` gives it `"secret": true`, which is the template's `secret`
flag (docs/forms.md, Flags). As a second line of defence, a field is also secret when any
of these holds:
- its named check is `frequency` or `passphrase`;
- its key is `frequency` or `passphrase`;
- its template sends it `as=frequency` or `as=passphrase`;
- its `again=` names a secret field.

All of these are named in the spec. The label is never read for this: a field labelled
"Frequency note" with no flag is an ordinary field.

When gale-term cannot read the template, every field the member types is treated as
secret. Lists and Y,N fields are drawn as before. This covers form_template_get failing, a
template that does not parse as the core parses it, and one whose fields are not the ones
form_get drew. The form says so in one line (`Template unreadable: every typed field is
hidden, as a secret.`).

- A secret field is typed with the echo off. Each character shows as `*`, and the row is
  cleared afterwards. Keys typed ahead are dropped first. The value goes exactly as typed:
  spaces and characters outside ASCII are kept, and gale-term neither strips nor
  upper-cases it. The core itself trims a value that is not a TEXT block (`forms.cpp:624`).
- It is never drawn again. The form shows `(typed, hidden)`, or `(held by the station)` when
  `form_get` says `has_value`. A confirm screen says `set, not shown`. The status line says
  `set, hidden`.
- Its value goes into the requests to `127.0.0.1` and nowhere else: not on the screen, the
  status line, a box or a log. gale-term writes no log. After a submit, or when the form
  closes, gale-term drops it. Any text from the core is redacted before it is drawn: every
  secret value typed in the form, whatever its length, is replaced by `****`, so a reply
  that echoed one would still not show it.
- No reply key containing `frequenc`, `passphrase` or `secret` is ever drawn, whatever the
  form. Bundle replies carry `frequencies`, `frequencies_sealed`, `need_frequency` and, per
  station, `frequencies`; none of them is drawn. A whole bundle or backup (`text`, `backup`)
  shows as its size.

### First start

At start, with `--core-port`, gale-term asks `setup_status`. When it says `setup_needed`,
SETUP is the first screen (`First start`), before anything else, and the only one until it
is done. The view keys and Esc do not leave it, and `q` still quits. A box past setup
answers `setup_status` with an error, which means no setup. The core's `status` in setup
mode carries `setup_needed` too, so a core that comes up in setup mode later also opens
SETUP. When SETUP is done the box shows the call, the fingerprint and the card, then the
forms list, on CARD_SEND.

### Keymasters (`K` on the list)

The member chooses each keymaster. Nothing is accepted for them.

- `K` asks `keymaster_list` and `rally_status`. It shows the station and its fingerprint,
  how many keys it holds now, how many keymasters wait for an answer (`undecided`), and the
  core's `next`. Then the undecided keymasters with each one's question, then the accepted,
  then the refused. Nothing is picked at first: `j`/`k` pick one.
- `a` accepts the picked keymaster. It asks for the fingerprint read to the member, typed and
  never filled in from the list, then `v` by voice or `p` in person, then one question:
  `Accept STATION as your keymaster?`. Only `y` sends `keymaster_accept` for that one
  station. Any other key is No and sends nothing. There is no key that accepts more than one,
  and no default answer.
- `r` refuses the picked keymaster after the same one question (`keymaster_refuse`).
- The KEYMASTER form with `ACCEPT`, and `card_check` with `keymaster=Y` (the CARD_CHECK form,
  or any form whose field is sent `as=keymaster`), count as accepting. They take the same
  question before the submit.
  - The rule fails closed. When a form's resolved call is `card_check`, the question is
    asked whenever any value the request carries reads as yes (Y, YES, TRUE or 1), whatever
    its field's name or `as=`. It is also asked when gale-term cannot read the template as
    the core does.
  - Templates can arrive in a startup bundle from any signer whose card is checked here, so
    the `as=` names are extra information and never the reason to skip the question.
- `handout_import`'s `keymaster_choices` and `waiting_on_member`, and the handouts that
  `keymaster_accept` returns, are shown and never acted on. An undecided one says to answer
  it on this screen.

### Calls that queue traffic

`bundle_send`, `card_send`, `parts_request`, `parts_resend`, and `net_tape` with `send=Y`
queue signed messages on the core's outgoing queue (core `api_server.cpp` `bundle_send`,
through `send_block` and `compose_send`). The core then writes each one as a gale-tx WAV
into its outbox. gale-term opens no keying path for any of them, and only one question
lets them through:

- A form that runs one of them takes one question before the submit. It names the call and
  the form and every value sent (recipients, label, the parts set with how many are in),
  never a secret one, and says `queued on the core's outbox as WAV; not keyed`. Only `y`
  submits. Any other key is No and sends nothing. Each submit asks again.
- It is offered only when the core's `status` `modem` names the gale-tx burst route
  (`greybeard-ale WAVEFORM MODE via gale-tx`, the core's `GreybeardModem::describe`) or the
  loopback practice pair. On any other route (a STANAG 5066 node, a 110D Appendix A modem, or
  none named), the submit is refused with the reason, and nothing is sent.
- The route is asked again after the `y`. When it has changed since the question, or no
  longer names gale-tx or loopback, nothing is sent and the status line says why. Keys typed
  ahead are dropped before every question, so a `y` is a key pressed after the question
  shows.
- The core's `net_tape` sends the sealed tapes when `send` is Y (`api_server.cpp:1969`), and
  NET_TAPE's `send` defaults to Y. A member who clears `send`, or picks `(none)`, still gets
  Y: the core fills the default (`forms.cpp:630`). The form therefore shows `[Y] N` and the
  line `Send now is Y: submitting queues the sealed tapes for the air (asked first)`, sends
  `send=Y` explicitly, and asks the question. The question is skipped only when the request
  the core will build has `send` other than Y. A template gale-term cannot read is asked
  about.

A template change (`E` on the list: a new template read from a file on this box; `R`: put
back as built; the FORM_EDIT and FORM_RESET forms) takes the same one question before
`form_template_put` or `form_template_reset`.

| Key (forms) | What |
|---|---|
| `j` / `k` | the next or previous form, field or keymaster |
| Enter | open the form / edit the field |
| `h` | the field's help (`?` is the guide) |
| `s` | submit (checked first; asks first when it queues traffic, accepts a keymaster or changes a template) |
| `x` | clear the field |
| `P` | fill from what the station holds |
| `K` | the Keymasters screen (from the list) |
| `a` / `r` | accept / refuse the picked keymaster (Keymasters) |
| `e` / `E` / `R` | read the template / change it from a file / put it back (list) |
| `y` | yes, on a question. Every other key is No |
| Esc | back: form to list, list to the main screen. Not on the first-start screen |

Entering these documents is the member's own setup of their box, which the core asks for
by design (its docs/forms.md). It is not a figure a machine can report.

## Message Machine screens (`MSG-*`, `BBS-*`)

With `--core-port`, the main screen opens the message core's Message Machine screens. They
follow the core's screen spec (phoenix_nest_mars `src/appliance-core/docs/gale-term-mm-bbs-screens.md`)
and use the core's own calls (its `docs/api.md` at 893ff06: Guide, Training, In box, BBS).

### The frame (every `MSG-` and `BBS-` screen)

- **Line 1**: the screen id at the left; the station call and the UTC clock at the right.
- **Line 2**: the TRAINING banner, the whole width, while the core says training.
- **Lines 23-24**: the help line (line 24). When a screen's keys don't fit one row, they
  wrap onto line 23, so every key a screen takes is on screen at 80x25 (a test checks every
  one). The last result or refusal goes on line 23, or on line 22 when line 23 holds keys.
  MSG-VIEW keeps its action bar on line 23.
- **Line 25**: the status strip, from `status`: `queued N  on air ID  failed N  link STATIONS
  EMCON on/off`.
- Up and Down move, PgUp and PgDn page, Enter opens, `/` filters the rows shown. The
  selected row is drawn inverse. `?` is the guide for this screen's id. Esc goes back one
  screen, and `q` or F10 goes to the main screen.
- Every question defaults to No: `y` alone is yes, and every other key is No, Enter and `q`
  included. Keys typed ahead are dropped before every question. A `y` with more input
  already behind it (a paste) is No.
- A question that may queue traffic or switch an automatic sender on is offered only on the
  pinned gale-tx WAV route (or loopback) and never in training. The route and training are
  checked again after the last `y`, right before the call. Its text says `queued on the
  core's outbox as WAV; not keyed (transmit is pinned to the gale-tx WAV route)`. These are:
  QSL with a receipt (`K`), Transmit (`T`), the routing re-run (`R`), routing ON (`o`) and
  machine mode ON (`b`, `s`). Nothing on these screens keys a radio, and none of them calls, links
  or tunes. The one tune is TUNER's `t` (Tuner, below), protected the same way.

### Mouse (the spec v1.1, section 1a)

The mouse is a second way in. The keyboard stays complete, and nothing is mouse-only.
gale-term reads curses mouse events (`mousemask`, `getmouse`), so the mouse works the same on
tty1 under `gpm`, in an xterm and over ssh. With no mouse, nothing changes. The image runs
`gpm` on tty1 (`image/mkosi.conf`, `image/mkosi.extra/etc/gpm.conf`, enabled in
`image/mkosi.postinst`; `docs/factory-image.md`, Packages).

- **Left click.** On a key in any key line, action bar or the main screen's header (`? Guide`,
  `O Settings`, `F1 Help`), it does what that key does. On a list row it selects the row,
  and a double click (within 0.2 s) opens it, as Enter does. On a tab label it shows that tab.
  A key standing for several keys (`j/k`, `1-4`) does nothing on a click.
- **Right click** anywhere is Esc.
- **Wheel**: 3 lines a notch, as Up and Down. On MSG-REPORTS a notch moves the date in use by
  one day, or the report by a page.
- **Hover**: the item under the pointer puts its one-line help on the help line. The next
  key clears it.
- **A click never says yes.** On any question, a click on `y` does nothing but show `press y
  on the keyboard: a click never says yes`. The question stays. A click on its No, or a right
  click, answers No. A click on a row or a tab under a question does nothing. Outside a
  question a click on `y` is the screen's own `y` (MSG-VIEW: copy groups).

**gpm and paste on tty1: what the sources allow.** Pasting can't be switched off for good
with gale-term's mouse on:
- gpm has no option that disables pasting for good. `-A` starts it with pasting off
  (gpm(8), `-A`; `src/daemon/cmdline.c:45`), and gpm's own `disable-paste` request does the
  same (`src/daemon/disable_paste.c`). But any new selection turns pasting back on
  (`src/daemon/selection_copy.c:57`, `opt_aged = 0`), and `selection_paste` checks only
  that flag (`src/daemon/selection_paste.c:34-42`). Sources: noble's gpm 1.20.7-11.
- gpm runs its own selection on every event no client takes (`src/daemon/do_client.c:35-53`,
  `src/daemon/old_main.c:196-198`).
- ncurses, gale-term's curses, asks gpm for `eventMask = GPM_DOWN|GPM_UP`, `defaultMask` = every other event
  but `GPM_HARD`, and `maxMod` without any Shift, and nothing else can be asked
  (`ncurses/base/lib_mouse.c:569-576`, ncurses 6.4+20240113). Python's curses has no call
  that changes them.
- So with gale-term running, a drag still makes a gpm selection. Shift with the middle
  button (or with the right one on a two-button mouse) still pastes it (`do_selection.c:62-70`).

What the image and gale-term do about it:
- `gpm.conf` passes `-A`, so nothing pastes until a selection is made.
- gale-term drops typed-ahead keys before every question, including the 6a key prompt and
  the file route's.
- It answers No to a `y` that arrives with more input already waiting, which is how a paste
  of more than that one character arrives.

A paste of a selection that is exactly one `y` can still answer a question. Closing that
would take gale-term talking to gpm itself through libgpm (`Gpm_Open` with `eventMask` and
`minMod`/`maxMod` taking every event, `defaultMask` 0, as `disable-paste` connects). It
would then read gpm's events instead of ncurses', on tty1 only. That is not built.

### The adapter

Every in-box and BBS call goes through `gale_term.mm_call(a, op, ...)`, with the core's
names in `MM_CALLS`. Each call waits up to 5 s (`MM_TIMEOUT_S`), because search, report,
re-run and export read the whole store. A call the core does not have answers `CALL: not in
this core yet`, and nothing else happens. At 893ff06 the core has every one.

### MSG-INBOX (`m`)

All received, newest first: `list {dir:"in", mine, hide_delivered, include_processed,
limit: 200, after_id}`. Columns: `# DTG PREC FROM TO MSG ID STATE`. `#` is the core's
`record`, DTG its `dtg`, and STATE the in-box state (NEW, READ, QSL, PROC, DISC, DELIV). Line 3
shows the toggles `[M]ine only [D]elivered hidden [P]rocessed shown`. `M`, `D` and `P` flip
them and ask again. When the core says `more`, line 3 says so. Down at the last row asks the
next page (`after_id`: the last id held) and adds it.

| Key | What |
|---|---|
| Enter | MSG-VIEW |
| `k` | QSL: marks it QSL by this station (`qsl {id, send:"N"}`). Nothing goes on the air, nothing is asked |
| `K` | QSL and send the receipt (`qsl {id, send:"Y"}`): traffic, so the route check and its own question first |
| `x` | mark it processed (`mark {id, state:"processed"}`) |
| `e` | export it (`export {id}`): the core writes it to the station's export folder and says which files |
| `r` | reply: MSG-COMPOSE, addressed back to the sender |
| `n` | a new message (MSG-COMPOSE) |
| `M` / `D` / `P` | the toggles |
| `/` | filter the rows held |

### MSG-OUTBOX (`o`)

`list {dir:"out"}`, the same way, with `#N`, the place in the sending order, from `queue`.
Enter opens MSG-VIEW, `e` exports, `/` filters, `n` is new.
- `h` holds the message at once (`hold {id}`).
- `l` release (`release`) and `R` requeue (`requeue`) put it back on the air. They are traffic:
  the route check, then the question, then the route again after the `y`.
- `x` cancels it after a question (`cancel`).

### MSG-VIEW

`get {id, read:"Y"}`: opening it marks it read. The header comes from the in-box row: record,
DTG, received, stored, id, sender, recipient, the operator tag, the QSL list, delivered, state, and
`corrected copy kept`. Left and Right move between the tabs:
- **TEXT**: the message as received, then, when there is one, the corrected copy under its own
  line. The original is never changed.
- **DECODED**: `decoded`, the clear text in our cipher, or the core's `decoded_note` (`No key
  for this message on this station.`).
- **EVENTS**: the message's own log, oldest first.
- **PROPS**: exactly the props the core documents, by name: precedence, compress, encrypt, key
  (the key name), source, destination, ALE address, data rate, interleave, checksum and the
  note. This is an allowlist: a prop the core adds later is never drawn.

Line 23 is the action bar: `k QSL  K rcpt  x proc  d disc  e export  y copy  T transmit
t tag  E edit`. `d` discards (`mark ... discarded`). `t` sets the operator tag (`tag`). `E`
types a corrected copy a line at a time (`correct`). `r` replies. `y` (copy groups) copies
into gale-term's own clipboard, because the console has none. It takes the message's cipher groups: lines of three or
more alphanumeric groups of four or more characters, or the text when there are none. `v` on
a compose field pastes them (all of them in a several-line field, the first line in a
one-line field, never into a hidden field).

`T` (Transmit) checks the route first. Off the pinned gale-tx WAV route, or in training, it is
refused and nothing is asked. Then it asks:
- the route (the `route` names on BBS-ROUTES; Enter takes the first);
- the recipient (Enter: the sender);
- DE (Enter: this station);
- the ALE address, the key, compress, and the lines (Enter: the whole message).

The question shows every value. Only `y`, and the route still the same, sends `retransmit`
with `confirm:"Y"`. The core refuses it without that.

### MSG-PENDING (`p`)

Two lists, stacked: `Pending action` above `Formatting errors` (each with its error text),
from `pending {limit}`. Line 3: `Pending: N   Errors: N   Last processed: ID`, the core's
counts. Tab moves between the lists.

| Key | What |
|---|---|
| Enter | MSG-VIEW |
| `x` | mark the pending message processed |
| `X` | mark ALL pending processed (`mark_all {"list":"pending","state":"processed"}`), after the question; a click never confirms it |
| `d` | discard the error, on the errors list |
| `D` | discard ALL errors (`mark_all {"list":"errors","state":"discarded"}`), after the question |
| `g` | ask again |

### MSG-SEARCH (`s`)

A form, then the results. The rows:
- `Sender contains`, `Serial`, `DTG` (`%` wildcard), `Recipient contains`, and `Type` (USMTF
  ids, a comma list);
- the four filters `[Delivered] [Unprocessed] [Processed] [Discarded]`;
- `Advanced`, a free expression the core parses (nothing of it reaches SQLite);
- `[ Search ]`.

Enter types a field, switches a filter (Space too) or runs the search. `x` clears a field.
Tab moves to the results, in MSG-INBOX's columns, and Enter there opens MSG-VIEW. Line 22 is
the core's own `filter`, and says when more matched than are shown. A click puts the cursor
on a row; a double click acts.

### MSG-ACTIVITY (`a`)

Line 3 gives this session's counters (`activity_counters`): routes, received, processed,
stored, duplicates and purged. The tabs are IN/OUT, APP and EVENTS (Left and Right, or a
click). Each tails live: every 2 s, `log {stream:"io|app|msg", after: LAST, limit: 200}`.
IN/OUT shows each line's time, direction, route, id and text. EVENTS asks for a search
first (`/`, `q`). Up and Down scroll back (the tail stops following), and scrolling to the end
follows it again. `c` clears the view only.

### MSG-REPORTS (`r`)

Begin and end dates (UTC) and lines per page. Tab moves between them, and Enter types one
(`YYYY-MM-DD`, checked). On a date, the arrow keys move a day (Left/Right) or a week (Up/Down)
on the month grid beside it, and PgUp/PgDn move a month. `1` Station log, `2` COMTRAFSTAT and
`3` COMTRAFSUM ask `report {kind, from, to, lines_per_page}`. The output scrolls a page at a
time. COMTRAFSUM opens the core's `draft` in MSG-COMPOSE: its template, precedence and text,
and its subject in a subject field, or as the first line when the template has none (FREE_FORM).
Nothing is sent from here. `e` writes the report as shown to `DIR/export/KIND-FROM-TO.txt`
on gale-term's own data partition (`--dir`), as docs/gale-term-calls.md says ("gale-term
writes `text`"); the core has no call for it.

### BBS-SETUP (`b`): machine mode

`bbs_get`, edited on screen, saved with `bbs_set`. Up and Down move. Enter switches a yes/no,
cycles a choice, or types a number. `*` marks a value changed on this screen. `s` saves after
its question. `g` asks again. Line 3 gives the core's version, whether automatic sends run
(or `auto_send_why_not`) and how many went in the last hour. The settings, by the core's keys:
- `machine_mode` and `machine_call` (fixed);
- `accept` (`calls`, `calls_ris`, `all`);
- `ack` (`auto`, `off`), with `ack_delay_ms` and `ack_to`;
- `commands_ct_only`, `max_errors` and `accept_malformed`;
- `zee_multi` and `zee_max_bytes` (0: worked out), with `zee_limit` (fixed), `data_rate_bps` and `duty_s`;
- `remote_sync` and `duplicates` (fixed: the core refuses remote sync either way);
- `purge_days` and `auto_mark_days`.

**The save sends only what the member changed on this screen** (finding B2), never a value
merely read. A setting someone else changed meanwhile is not sent back. If `bbs_get` can't be
read, nothing is saved, because the spec's defaults are never written over the core's
settings. **Turning machine mode ON is a protected question of its own**: keyboard `y` only, on
the pinned route, never in training, before the save's question. After the save's `y`,
gale-term reads `bbs_get` again, checks the route and training again, and only then sends
`bbs_set`.

**Purge (`P`)** (the core's `purge`, 0d0d6ed):
- It asks the days (Enter: `purge_days`; 1 to 3650), then runs the dry run
  (`purge {dry_run:"Y", days, limit:200}`).
- It shows the count (in and out), what is kept back and why (`kept`: pending, owed QSL,
  routing due, on a QRU list, a part a resend may need) and the first items.
- Then one question, `Delete N messages?`. No is the default, and only the keyboard's `y`
  deletes (`purge {dry_run:"N", days}`); a click never does.
- Nothing is purged by itself. MSG-ACTIVITY's counter is the core's `purged_session`.

### BBS-GUARD (`g`)

Left, the guard list (`guard_list`); right, the RI alias map (`alias_list`). Tab moves between
them. `a` adds, and Enter edits: a guard entry, or an alias's members, typed `A;B;C`. Del
removes, after a question. Core: `guard_set {"items":"A,B,C"}` (the whole list), `alias_set
{"ri","members":"A;B;C"}`, `alias_del {"ri"}`.

### BBS-ROUTES (`u`)

Line 3: routing ON or OFF, the broadcast RI, and why automatic sends don't run now. The list:
`# MATCH ROUTE ALE ADDRS KEY SCHED COMP PROC`, by `pos`. First match wins.

| Key | What |
|---|---|
| `a` / Enter | add / edit a rule (`route_set`, with `id` to change one): match, route, ALE addresses in calling order, the key or net (this station's, from `keys_list`, or none), schedule (none or `HHMMZ`), compress, mark routed as processed. Enter keeps a field as it was. At least one ALE address |
| Del | remove the rule (`route_del {id}`), after a question |
| `+` / `-` | move the rule down / up (`route_move {id, dir}`) |
| `R` | re-run the rules over held traffic not routed yet: `route_rerun {dry_run:true}` first, then the question with its count, then `{dry_run:false}`. Routing for real is always traffic (finding B1): the route and training are checked before the question and again after the `y`, whatever this screen last read |
| `o` | routing OFF at once (`bbs_set {routing:false}`); routing ON only after its own protected question, on the pinned route, never in training, with `bbs_get` read again after the `y` |
| `B` | the broadcast RI (`bbs_set {broadcast_ri}`) |

ALE calling is greybeard-ale's. The core hands the ordered address list to the link
controller, and this screen only edits it.

### RESENDS (`e`, spec v1.2)

The pooled resend queue: parts of long key tapes and bundles that other stations asked for
(`parts_queue {limit:100}`).
- **Line 3** is the core's `summary`
  and EMCON when it is on.
- **Columns**: `MESSAGE STATION PARTS AGE STATE`, one row per request. STATE is WAIT,
  HELD-EMCON, FLAGGED, HELD-NET, SENT or DROPPED.
- **Enter** opens the row's `message` in MSG-VIEW.
- **`s`** sends the row. It asks first Now (Enter) or `n`, the next net slot (a net named, or
  Enter for the next to sit). Then comes the question, with the row and the pooling.
  It is traffic: off the pinned route, or in training, nothing is offered. Only the
  keyboard's `y` sends (`parts_queue_send {request, when, net}`), with the route checked again
  after it.
- **`d`** drops the row after a question (`parts_queue_drop {request}`).
- **`A`** sends every eligible resend. It reads the queue again first, and the question shows
  the send count, and the stations. It is protected: keyboard `y` only,
  and a click can't fire it.
- After every send the screen is redrawn from `parts_queue`, since one pooled send can clear
  other rows. The result line gives the sends and stations, what is held for the net slot,
  and what failed.

`e` on the main screen was free in gale-term's key map, so nothing moved for it.

### TUNER (`l`): the LDG AT-200PC antenna tuner

The tuner sits between munin's FT-897D and the antenna. Its daemon is `tools/ldg_tuner.py`, and
its contract is `docs/ldg-tuner.md` section 5, protocol `ldg-tuner/1`. gale-term never opens
the tuner's socket. The message core forwards the tuner calls to it and carries the tuner's
status block in its own `status`, as `tuner`. The block is absent when the tuner's socket is not
there.

`l` on the main screen was free in gale-term's key map (every key the main screen takes is
listed under Keys), so nothing moved for it. The screen uses the spec screens' frame: line 1
`TUNER`, the call and the clock; line 2 the TRAINING banner; the keys wrapped on lines 23-24;
the status strip on line 25. `?` asks the guide for `TUNER`.

**The adapter.** `TUNER_CALLS` and `tuner_call` are the one place the calls are named and
shaped. A request goes as section 5.2 gives it, `{"cmd": "tuner_bypass"}` or `{"cmd":
"tuner_antenna", "args": {"port": 2}}`. Each call waits up to 35 s, because section 5.6 asks a
client for at least 30. A reply whose `protocol` is not `ldg-tuner/1` is refused. A core without
the calls (`unknown cmd`, or the daemon's `unknown-cmd` passed through) gives one line, `tuner not
available from this core`, and every key then does nothing else.

`TUNER_CALLS` also names `tuner_channel`, `tuner_pre_tx` and `tuner_post_tx` (contract_rev 2).
They are the core's calls, not the operator's (`TUNER_CORE_CALLS`): the core sends them on a
channel change and around each transmit (section 5.7). No key sends them, and `tuner_call`
refuses them.

**What it shows**, from the core's `status` block (or, without one, the last tuner reply's):
- `Tuner`: present, the port state and the raw version, or `ABSENT` with the port error. With
  no block at all: `absent: no tuner block in the core's status (the tuner's socket is not
  there)`.
- `Relays`: L, C, Hi/Lo, antenna and bypass, as the daemon last sent them (`as sent`). There
  is no read-back.
- `Antenna` (`contract_rev` 3 or more): the port in `relays.antenna` and who sent it, from
  `relays.port_by` (section 5.7), in plain words (`TUNER_PORT_BY`):

  | `port_by` | the row says |
  |---|---|
  | `channel` | `set by the core's channel change (tuner_channel, ant_rx)` |
  | `pre_tx` | `set by the core before a transmit (tuner_pre_tx, ant_tx)` |
  | `post_tx` | `set by the core after a transmit (tuner_post_tx, ant_rx)` |
  | `operator` | `set by the operator (tuner_antenna: keys 1 and 2)` |
  | `recall` | `set by a recall: the memories table chose the port` |
  | `unknown` | `set by: unknown (none sent since open, or the tuner said another)` |

  `unknown` is shown plainly, at start too (`Antenna  -, set by: unknown ...`). A value missing
  or not in the table reads as `unknown`. Before `contract_rev` 3 there is no `Antenna` row.
- `Channel antennas`: rule 7, each channel's antenna ports. From the block's `channel`,
  `relays.antenna` and `contract_rev`:
  - `RX n / TX n`, the port the tuner is on, and `recalled on n` (or `not recalled there yet`,
    while `recalled_on` is null);
  - with no channel named yet, `none named yet`;
  - with `contract_rev` under 2 or absent, `the per-channel antenna rule is not served: this
    tuner daemon is contract_rev 1 (absent), and rule 7 needs 2`. The channel block is then
    not read.
  - With `contract_rev` 3 and the channel's `post_tx_pending` true, section 5.7's line comes
    under it: `RX on antenna n (ant_tx): return to ant_rx pending since HH:MM:SSZ`, the time
    from `post_tx_pending_since`. It says why the receiver is still on ant_tx; the `Error` row
    below gives `last_error`, the reason the core's `tuner_post_tx` did not complete. `(ant_tx)`
    is left out when the port is not the channel's ant_tx, for example `-` when no port has been
    sent. This line replaces the one below.
  - Otherwise, with a channel named and the tuner off its ant_rx, one line under it says why:
    - `on ant_tx for a transmit: the core's tuner_post_tx puts ant_rx (n) back` when the tuner
      is on ant_tx and the core's `tuner_pre_tx` put it there. With `contract_rev` 3 that is
      read from `relays.port_by` being `pre_tx`. With `contract_rev` 2 it is inferred: the
      tuner is on ant_tx and this channel's recall ran there. The two differ when the operator
      put the tuner on ant_tx and `tuner_pre_tx` then found it there: rev 3 says an override,
      and rev 2 says a transmit;
    - otherwise `an override: the next channel change puts ant_rx (n) back`.
- `Meter`: forward and reflected power in W, the SWR worked out from them, the raw SWR reply
  (its formula is UNVERIFIED) and the time of the reading.
- `Tune`: the last tune's kind and result, its reason, and the bypass outcome after a failure.
- `Error`: the daemon's last error, which also catches a refusal the core met on its own calls.
  For `refused-antenna`, `refused-power` and `refused-no-channel` a plain-words line follows
  the daemon's text (`TUNER_PLAIN`). `Busy`: the call holding the tuner now.
- `Tuning blocked`: training, an absent tuner, the TX gate shut (the daemon's reason, which
  starts `TX is locked`; any other reason gets `TX locked:` before it), and, with a channel
  named, the tuner off its ant_tx (`tuner not on ant_tx (n): tune and store are refused
  (refused-antenna)`).
- `Relays (r b 1 2)`: allowed now; or refused now because the radio is keyed (the probe's
  reason), or because the last meter reading is 1.00 W forward or more (`TUNER_RF_ON_W`, equal
  to ldg-tuner's `RF_ON_CW`: `the tuner reads forward power (n W at HH:MM:SSZ): RF is on`,
  rule 2); or refused in training.

All of it fits the body's 19 rows at 80x25 for a working tuner: TX locked, a channel named, the
return owed, a failed tune, a refusal with its plain words, busy and RF on. More than that (in
training, say) is cut at the frame, never drawn past it.

No frequency is ever drawn. No reply or status field carries one (section 5.2).

| Key | What |
|---|---|
| `r` | recall for the FT-897D's channel (`tuner_recall {freq_hz}`). gale-term does not know that channel: gale-rx sets it from its private store and publishes none (`tools/gale_rx.py`), and the scanner's channels are the RSP2's, another radio. So `r` says so and sends nothing (`tuner_channel_hz`, the one place that would supply it) |
| `b` | bypass (`tuner_bypass`) |
| `1` / `2` | antenna port 1 or 2 (`tuner_antenna {port}`). Under a channel it is an override: off the channel's ant_rx the message says `the next channel change puts ant_rx back` |
| `s` | store the relays in the tuner's memory (`tuner_store`), after one question. With a channel named, the question says the store goes on its ant_tx |
| `t` | tune, memory or full (`tuner_tune {kind, confirm:"Y"}`): a transmit, protected |
| `g` | ask `tuner_status` again |

**Which keys ask first, from `docs/ldg-tuner.md` section 3.**
- `r`, `b`, `1` and `2` switch relays, and they are plain keys. Rule 2 has the daemon refuse
  every relay command while the radio is keyed, while the tuner reads forward power, or while
  it cannot tell. It checks right before each frame, so a reading gale-term took earlier would
  add nothing. Rule 4 allows relay changes with no RF. A refusal is shown as the daemon gives
  it, for example `bypass refused: refused-keyed: <why>; bypass refused`.
- `s` asks one question, No by default, keyboard `y` only. A store replaces what the tuner held
  for the channel, and only a tune, which is a transmit, makes a new one. Nothing goes on the
  air.
- `t` is a transmit: a tune puts RF on the antenna (rule 3). It is refused in training. Then
  comes the route check every other transmit takes, off the pinned gale-tx WAV route included.
  Then `tuner_status` is asked afresh, and the tune is refused while the TX gate is shut, with
  the daemon's reason: `tune refused: refused-tx-locked: TX is locked: transmit is pinned to
  gale-tx/WAV, and a tune is a transmit`. Today that is always the case. Otherwise it asks the
  kind (`m` memory, `f` full; anything else is No) and then one question. Typeahead is dropped
  before both. Only the keyboard's `y` answers yes, and a click never does (Mouse, above).
  After the `y` it checks the route, training and the TX gate again, and only then sends
  `tuner_tune` with `confirm:"Y"`. A refusal in the tune's reply (`refused-tx-locked`,
  `refused-antenna`, `refused-power`, `tune-failed`) is shown as the daemon gives it.

**Rule 7: each channel's antennas** (`docs/ldg-tuner.md` section 3 rule 7, sections 5.3 and
5.7).
- `1` and `2` stay plain keys. The daemon refuses them while keyed or reading forward power
  (`refused-keyed`), as every relay command. Under a channel they do not change its ant_rx or
  ant_tx, and the next `tuner_channel` puts ant_rx back.
- Tune and store go on the channel's ant_tx, because the tuner's memories are per port. The
  daemon does not switch for them: off ant_tx it refuses them (`refused-antenna`), and the core
  moves the tuner with `tuner_pre_tx` before a transmit. gale-term has no key for that, so the
  screen shows the block and the daemon's refusal.
- A tune is refused above 25 W forward, or when the power can't be read (`refused-power`). The
  power is set on the keying side.

**Training.** The core routes training to its simulator. But nothing in `ldg-tuner/1` tells a
simulated tuner from the real one: section 5 has no such field, and section 7's simulator
answers in the same shape. So in training `r`, `b`, `1`, `2`, `s` and `t` are all refused,
before the call and again after a question, with `training: the tuner is not changed
(ldg-tuner/1 cannot tell a simulated tuner from the real one)`. The screen still reads the
tuner's status.

**Tests** (`tests/test_gale_term.py`, `Tuner*`). The tests run the real simulator, `ldg_tuner.py
serve --simulate`, in its own process, behind a fake core that forwards each tuner request line
as it came. They cover the screen walk, each key, `refused-tx-locked` before the question and
in the tune's own reply, the keyed refusal (`--sim-keyed yes`), an absent tuner (`reply_mode=silent`),
no tuner socket, a core without the calls, a click that cannot confirm `t`, and training.

The rule 7 tests (`TunerChannel*`, `TunerRefused*`, `TunerContractRev1*`,
`TunerTrainingChannel`, and the contract_rev 3 tests below) play the core: they send
`tuner_channel`, `tuner_pre_tx` and `tuner_post_tx` straight to the daemon. They cover:
- the channel block before and after a channel, a pre-transmit switch and its return;
- `refused-antenna` on store and tune, then both allowed on ant_tx;
- `refused-no-channel` and `refused-power`, each with its plain-words line;
- `contract_rev` absent or 1 against 2;
- `1` and `2` against ant_rx;
- training with a channel named;
- that no key or call sends the core's calls.

`TunerRefusedPower` runs the daemon as the others do, with `serve --simulate --sim fwd_w=40`
(docs/ldg-tuner.md section 7): the tune is refused (`refused-power`) and no tune runs, and a
relay key is refused (`refused-keyed`).

The contract_rev 3 tests (`TunerPortBy*`, `TunerPostTxPending*`, `TunerFwdW`,
`TunerFits80x25`) cover:
- `relays.port_by` for each value: `unknown` at start, `channel`, `pre_tx`, `post_tx`,
  `operator` (key `2`), `recall` (a memories-table entry, no port sent since open), and a
  missing or strange value read as `unknown`;
- `post_tx_pending` true from the first failed `tuner_post_tx` (`--sim-keyed yes`), with the
  same time through a retry and a refused channel change; and true on ant_tx, then false after
  `tuner_post_tx`. A daemon not keyed cannot fail `tuner_post_tx` once `tuner_pre_tx` passed,
  so for the ant_tx case the fake core marks the channel pending;
- rev 2 against rev 3: with the block passed on as rev 2 gives it, no `Antenna` row, no
  pending line, and the pre-transmit switch inferred, including the case where rev 3 says an
  override;
- `fwd_w=2.0`, above 1.00 W: `2` and `b` are refused `refused-keyed`, and the `Relays (r b 1 2)`
  row says refused now;
- `fwd_w=0.5`, below 1.00 W: the `Relays (r b 1 2)` row says allowed now and `2` is not refused;
- `TUNER_RF_ON_W` equals ldg-tuner's `RF_ON_CW` / 100;
- the full screen of a working tuner inside 80x25, and training on top of it cut at the frame.

Only the simulator is touched: no serial port is opened and nothing keys.

### MSG-COMPOSE (`c`)

The Send screen's guided compose (Compose, above), opened straight from the main screen. Its
screen id is `MSG-COMPOSE`, for the picker and the form alike. `q` closes it and goes to the
main screen. A reply (`r` on MSG-INBOX or MSG-VIEW) opens it headed `reply to ID`, with the
template's addressee fields (`routing` and `to_station`) set to the sender. Esc from the
picker, or closing the reply's box once it is queued, goes back to the screen the reply
began on.

### Where the core, its docs/api.md and docs/gale-term-calls.md differ

Checked against the core at 3576ee5 and its docs/gale-term-calls.md (cce3287):

- `route_set`'s `ale` must be a comma string. A list is refused: "request must be one flat
  JSON object". `route_list` returns `ale` as a list. docs/api.md doesn't say which to send.
- `report`'s COMTRAFSUM `draft` names `template` FREE_FORM, which has no subject field, so its
  `subject` has nowhere to go. gale-term puts it on the text's first line.
- `training {on:"Y"}` takes 2 to 4 s the first time: it plays the samples in. With gale_msg's
  1 s default it looked like no answer. gale-term waits up to 30 s for it.
- `get` keeps `record`, `dtg` and `tag` in `inbox[0]`, not on the message. gale-term reads them
  there.
- docs/gale-term-calls.md says to send every value as a string (`"Y"`/`"N"`). docs/api.md says
  values may be strings, numbers or booleans, and the core takes both. gale-term sends
  booleans and numbers where docs/api.md shows them.
- docs/gale-term-calls.md puts the TRAINING banner on `training_status`. gale-term drives it
  from the `"training": true` that every reply carries (docs/api.md, Training), so it never
  needs a second poll.
- docs/gale-term-calls.md wants MSG-VIEW's transmit panel to read "This will key the radio on
  ROUTE". While transmit is pinned, gale-term says the message is queued on the core's outbox
  as WAV and not keyed, which is what happens.
- docs/gale-term-calls.md lists `emcon` on/off, `guide_get` (opening a `see` page) and
  `guide_list` (contents). gale-term has no key for these yet.
- `purge` refuses `days` 0 ("days must be 1 to 3650"). Neither doc gives the range, and
  gale-term checks it first.
- `activity_counters` at 893ff06 carried a `purge` note. At 3576ee5 the note is gone and
  `purged_session` counts.

## Training (`T`)

The message core keeps a practice copy of the station, marked TRAINING (its docs/guide.md,
Training mode). `T` on the main screen asks `training_status`. Then one question: `Enter
training?` or `Leave training?`. Only `y` sends `training {on:"Y"|"N"}`. Every other key is
No. The status line then gives the core's sample count. A core without the calls says only
`training is not available from this core (core STATE)`.

- **The flag is the core's.** While training is on, every reply but `training` and
  `training_status` carries `"training": true`. gale-term reads it from `status` on every poll
  and on every check before a send.
- **Banner.** Row 0 of the older screens, and line 2 of every `MSG-` and `BBS-` screen, read
  `TRAINING: nothing is sent`.
- **Nothing is sent.** In training gale-term offers no question that would queue traffic or
  switch an automatic sender on, and refuses with `training: nothing is sent`:
  - compose, a reply, the quick core send and forms that queue traffic;
  - QSL with a receipt, Transmit, the routing re-run, routing ON and machine mode ON;
  - the file route, Voice and 6a keying.
- **Stores never mix.** When the core's flag changes either way, gale-term drops everything it
  holds from the other store and asks again. That covers the boxes, pending, search,
  activity, reports, the BBS screens, the opened message, a compose draft and an open form's
  values.

The core's `training {reload:"Y"}` (empty the practice store and fill it again) has no key.

## Guide (`?`)

The operator guide is the core's (its docs/api.md, Guide; docs/guide.md). gale-term holds no
guide text. Every page comes with `lines`, laid out by the core for 80x25. gale-term draws
them, and wraps them only on a narrower screen.

- **`?`** on any screen asks `guide_help {screen}` for that screen's page. On the first-start
  screen it opens the walkthrough. Esc, Backspace or `?` again goes back to the screen it came
  from, as it was. `q` or F10 goes to the main screen.
- **Screen ids for the core.** The `MSG-` and `BBS-` ids go as they are. The main screen is
  `MAIN`, a form `FORM-<id>`, the first-start screen `FORM-SETUP`, and a message type
  `TYPE-<id>` (asked as `guide_help {screen:"MSG-COMPOSE", type}`). Every other id goes as it
  is. The core answers with its MAIN page and `found` false, and the viewer says so on its
  first line.
- **Topics.** Tab moves between this screen's page, the walkthrough (`guide_start`: its
  START page, then the steps, each ticked from what the station holds, and the next one), and,
  on the forms list or in compose, the form's or the type's page.
- **Paging.** `j`/`k` (or down/up) move a line, Space (or PgDn) a page on, and `b` (or PgUp) a
  page back. `lines A-B of N` shows when the page is longer than the screen.
- **Editing a written page** (a screen, topic or START page; FORM- and TYPE- pages are made
  from their templates): `E` reads a page file from this box. After one question, No by
  default and never a click, it goes to `guide_page_put {text}`. `R` puts the page back as
  built (`guide_page_reset {id}`), after its question.
- **Not served.** A core without the guide calls gives one line: `the guide is not served by
  this core (core STATE)`. STATE is `version V`, `running; no version in its status`, `in
  setup mode; no version in its status`, `not running`, `no reply`, or `not given: no
  --core-port`.

### The adapter

`gale_term.core_guide(a, topic, key)` is the one function that asks for a page, and the call
names (`GUIDE_HELP`, `GUIDE_START`, `GUIDE_PAGE_PUT`, `GUIDE_PAGE_RESET`) are named once.
`core_screen_id` maps gale-term's ids to the core's.

### Screen ids

Every screen has a stable id, which `gale_term.screen_id(a)` gives and `SCREEN_IDS` lists.
The core keys its context help by it. An overlay (a box, a list to pick from, a question)
is not a screen. It keeps the id of the screen under it.

| Id | Screen |
|---|---|
| `first-run` | First start: the SETUP form, before anything else |
| `main` | the main screen: Incoming, Messages, Contacts, Call, Signal |
| `help` | Help (F1): the keys |
| `settings` | Settings (`O`), read only |
| `captures` | Captures (`v`) |
| `details` | Details (`i`): the M1 panels |
| `voice` | Voice (`w`) |
| `send.file` | Send (`t`), file route: gale-tx writes a 110A WAV |
| `send.core` | Send (`t`), core route: the quick send and the queue |
| `MSG-COMPOSE` | a new message (`c` on main, `n`): the template picker and its form |
| `forms.list` | Forms (`f`): the list |
| `forms.form` | Forms: one form |
| `forms.keymasters` | Forms, Keymasters (`K`) |
| `MSG-INBOX` | In Box (`m`): all received, newest first |
| `MSG-PENDING` | the pending action queue and formatting errors (`p`) |
| `MSG-OUTBOX` | Out Box (`o`): waiting to go, on air, failed |
| `MSG-VIEW` | one message: TEXT, DECODED, EVENTS, PROPS |
| `MSG-SEARCH` | Search (`s`) |
| `MSG-ACTIVITY` | Activity (`a`): IN/OUT, APP, EVENTS |
| `MSG-REPORTS` | Reports (`r`) |
| `BBS-SETUP` | Machine mode (BBS) settings (`b`) |
| `BBS-GUARD` | Guard list and RI alias map (`g`) |
| `BBS-ROUTES` | Routing rules (`u`) |
| `RESENDS` | Resend queue (`e`): parts other stations asked for |
| `TUNER` | the LDG AT-200PC antenna tuner (`l`), through the message core |
| `guide` | the guide viewer (`?`) |
| `data-error` | No data partition (`--data-error`): reads nothing, no keys but `q` |

## Voice

The Voice view (`w`) is the concept's Voice panel, for Codec2 (M7, `docs/terminal-plan.md`
Q4). Codec2 is our own test coder, between our own units. It is not MELPe, and nothing else on
the air decodes it. `tools/gale_voice.py` (`docs/gale-voice.md`) does the coding, with Codec2's
`c2enc` and `c2dec`. gale-term draws the screen and decodes nothing itself. At 80 columns,
from made-up fixtures (the station, the file and the paths are fake), without the
interlock file (with it, see Send below):

```
 GALE-TERM  Voice (Codec2, files only, nothing is keyed)
 Codec2 voice over 110A, between our own units: not MELPe. Nothing is keyed.
   coder    Codec2 1200 (/usr/bin/c2dec)
 Heard (1)  < j/k
   UNVERIFIED: modem quality only, not content-checked
 > 18:02:11Z  AAA?        110A 1200S: voice Codec2 1200, 20.0 s
 Send a WAV from /var/lib/gale/voice/in
   mode     [1] 1200S <   [2] 1200L     [3] 2400S
 > fake-check-in.wav                        20.0 s, 8000 Hz, mono
   writes   /var/lib/gale/tx/<UTC>-<MODE>-voice.wav .bin .json, queued, not keyed: st
 Queued voice: none
```

- **Heard.** The 110A messages whose payload is a Codec2 file: the 7-byte header `C0 DE C2`,
  version, mode, flags, as `c2enc` writes a `.c2` file. They come from the modem verdicts
  beside the captures, as Messages reads them: `CAPTURE.modems.json` and its payload files, or
  the older `CAPTURE.m110a.json`. A queued send is never listed here. Messages shows the same
  messages as `voice Codec2 1200, N s` in place of `N bytes binary`. The sender is joined from
  the calls, as for any modem message. Under `Heard` the list carries the same label as
  Messages, `UNVERIFIED: modem quality only, not content-checked`: `a` plays the bytes as the
  modem gave them.
- **Play (`a`).** The picked message is decoded once with `c2dec` to
  `--voice-dir/rx/<sha256 of the payload>.wav`, 8 kHz mono, and played with `aplay -q [-D
  DEV]`, as a capture is. `s` stops it. Nothing is written beside the captures.
- **Send (Enter).** The picked WAV in `--voice-dir/in` (16-bit PCM, at most 120 s, any rate,
  mono or stereo) goes to `gale-voice send` in the mode picked, with `--level-dbfs -10` as
  for a typed message (Send, above). That encodes it as Codec2 1200 to
  `--tx-dir/<UTC>-<MODE>-voice.bin`, and gale-tx writes `.wav` beside it at -10 dBFS peak. gale-term then
  writes `.json`, as for a typed message, and lists it under `Queued voice` and in Messages
  as `110A MODE queued, not keyed: stage 6a: voice Codec2 1200, N s`. The Voice view never
  plays or keys the queued WAV. Send's `k` (stage 6a, `docs/m8-dummy-load.md`) keys the newest
  queued WAV in `--tx-dir`, and a voice WAV is one: only on munin, only into the dummy load,
  only while `tx/DUMMY_LOAD_CONFIRMED` holds, only after `y` to the prompt naming it, and
  gale-key holds every keying guard itself. The view's first lines say which holds now:
  - while gale-key runs (whatever the route or the interlock file do meanwhile): header
    `(Codec2; 6a: KEYED now)`, `gale-key is keying.` and `KEYED  NAME: gale-key running
    (Ctrl-C unkeys)`;
  - after it ended abnormally: header `(Codec2; 6a: RADIO MAY BE KEYED)` and the alarm line;
  - while `k` would key (file route, munin, an interlock that holds): header `(Codec2; Send's
    k: 6a dummy load)`, `Enter keys nothing.` and `6a  Send's k keys the newest queued WAV,
    voice too, into the dummy load`;
  - otherwise (core route, another host, no interlock file or one that no longer holds):
    `Nothing is keyed.` The WAVs to send come from a directory, not a typed
  path. Recording from a microphone is later work (`docs/terminal-plan.md` section 1, Voice).
- **Off.** Without `c2enc` and `c2dec` the view says `off: Codec2 not found`, and play and send
  do nothing. A gale-term installed without `gale_voice.py` beside it still runs: the view says
  so, and Messages shows a Codec2 payload as binary, as before.

Proof, on munin, with no radio: `tests/test_gale_voice.py` (stand-in coders and gale-tx), its
`VoiceLoopback` (real Codec2, gale-tx, `m110a_rx`), and `tests/voice_chain_test.py`, the M7
Codec2 exit test (`docs/gale-voice.md`, Proof).

## Colour

The concept's palette (its CSS variables) is mapped to the console (`palette_plan`,
`tools/gale_term.py:1843`):

- **256 colours or more:** each colour takes the nearest xterm-256 colour by RGB distance,
  from 16 to 255 (the cube and the greys, not the terminal's own first 16).
  - Background `#0a0f0c` becomes 232. The header's panel colour `#141c16` becomes 234.
  - Accent and scanning `#00dc8c` becomes 42, and linked becomes 78.
  - Calling becomes 215, incoming 209 and error 167.
  - The concept's text colours are pale enough that the nearest are greys: `#a0c0a5`
    becomes 145, and `#c5e5ca` becomes 252.
- **8 or 16 colours** (the Linux console, `TERM=linux`): green on black for text, bright
  (bold) green for accent, scanning and linked, yellow for calling and incoming (incoming
  also reversed), red for error.
- **No colour,** or fewer colour pairs than styles: attributes only. Bold for accent,
  reverse for incoming and error, dim for inactive buttons.

Lines are drawn with curses' line set (ACS), and all text is ASCII, so tty1 needs no
Unicode font. `--once` prints the same cells as plain text, with `+ - |` for the lines and
no escape codes.

## Options

| Option | Default | What |
|---|---|---|
| `--dir DIR` | `local/` in the repo | default home of every source below |
| `--words PATH` | `DIR/words` | the word log. A file is read as it is. Otherwise PATH is a prefix: the newest `PATH-*.jsonl`, else `PATH.jsonl` |
| `--wwv-dir DIR` | `DIR/wwv` | `clock.json`, `clock_history.jsonl`, `anchor.json`, `wwv_live.log` |
| `--gps PATH` | `DIR/gps/status.json` | `tools/gps_pps.py` status |
| `--lqa-service S` | `--service` | the service whose LQA rows Contacts reads (`--lqa-world`, the same, for one release). With neither named, Contacts says so and reads none: a row of another service is never shown |
| `--lqa-db PATH` | `DIR/lqa.sqlite` | LQA database, opened read only. When it is absent Contacts is built from the word log |
| `--health PATH` | `DIR/health.json` | `tools/ale_health.py` output |
| `--engine-status PATH` | `DIR/engine_status.json` | `ale-engine --status` file |
| `--scan-log PATH` | `DIR/ale-scan.log` | the log `scripts/ale_scan_gangleri.sh` writes |
| `--radio PATH` | `DIR/radio.json` | the image scanner launcher's radio state (`image/mkosi.extra/opt/greybeard-ale/libexec/ale-scan-launch`): `"no radio"` there, with no scanner up, is the No radio state |
| `--plan PATH` | none | channel labels from the plan's `record` / `voice HZ:LABEL` tokens |
| `--captures DIR` | `DIR/captures` | `ale-engine --captures` directory: Captures, and the modem verdicts beside the captures |
| `--captures-n N` | 6 | captures listed |
| `--own PATH` | `DIR/own_address.txt` | our own address(es), for Incoming. Loaded if present |
| `--favourites PATH` | `DIR/favourites.txt` | starred stations, `ADDRESS [name]`. Loaded if present |
| `--incoming-s S` | 60 | a call to us this recent shows as Incoming |
| `--control PATH` | none | `ale-scan --control` socket. Without it the terminal sends nothing |
| `--audio-device DEV` | ALSA default | device captures are played to (`aplay -D DEV`). On munin tests: `null`. A queued send is never played |
| `--gale-tx PATH` | `gale-tx` on PATH, else `~/.local/bin/gale-tx` | the program the Send screen runs |
| `--service S` | none | the service of the WAVs Send and Voice write (above, "The service of a send") |
| `--services-dir DIR` | the loader's | the service tables (`tools/services.py`) |
| `--services-unlocked` | off | take tables owned by the running user, not only root's: a test stand only, as the core's `--services-unlocked` |
| `--tx-dir DIR` | `DIR/tx` | where Send writes `<UTC>-<MODE>.bin`, `.wav` and `.json`. Not the captures directory |
| `--voice-dir DIR` | `DIR/voice` | Voice: speech WAVs to send in `DIR/in`; voice heard decoded to `DIR/rx` for playing. Not the captures directory |
| `--core-port N` | none | the message core on `127.0.0.1:N`: its messages, queue, log and net in Messages, and Send through the core (the first route; `c` for the file route) with guided compose (`n`). Without it the core is never asked |
| `--core-n N` | 20 | most core messages listed |
| `--interval S` | 1 | seconds between polls; values below 1 are raised to 1 |
| `--calls N`, `--stations N` | 20, 12 | rows in the Details view's Calls and LQA |
| `--clock-max-h H` | 8 | a WWV fix older than this is shown stale (as `ale_health.py`) |
| `--gps-stale-s`, `--health-stale-s`, `--engine-stale-s`, `--scan-stale-s` | 10, 900, 60, 120 | age at which each source is shown stale |
| `--data-error TEXT` | none | show only TEXT, full screen, and read nothing (the No data screen the image shows without its data partition) |
| `--once`, `--dump` | | print one screen to stdout as plain text and exit |
| `--size COLSxROWS` | 80x25 | `--once`: the screen size |
| `--view V` | main | `--once`: `main`, `help`, `settings`, `captures`, `details`, `send` or `voice` |

## The Details view (the M1 panels)

- **Clock.** Shows `clock set: WWV fix, age …` when `clock.json` holds a confirmed fix.
  Otherwise it shows `clock set: GPS (pps|nmea)` when the GPS status is fresh and gives a
  time. Otherwise it shows `clock not set`. The detail lines are:
  - the WWV offset, sigma, band and TCXO rate from `clock.json` (`src/ale_scan.cpp:497-506`);
  - the last fix from `clock_history.jsonl`: its block and `count_err_ms`
    (`src/ale_scan.cpp:1172-1178`);
  - `WWV sync: N min` while a block runs. That is read from file times: `anchor.json` is
    written as a block starts and `wwv_live.log` grows while it runs
    (`src/ale_scan.cpp:1035-1045`). Shown while the anchor is newer than `clock.json` and the
    log was written in the last 60 s. That rule is an inference from the code; no file
    states it. The status line and the Signal strip use the same rule.
- **GPS.** From `status.json` (`tools/gps_pps.py:26-50`): fix, satellites, host minus UTC
  and its source and uncertainty, PPS age, host minus NMEA. Its age comes from `host_ns`.
- **Health.**
  - `health.json`: state and problems.
  - `engine_status.json`: front end connected, last frame, overloads, lost-sample and local
    visits.
  - `ale-scan.log`: running or stopped since the launcher's last start line, decoder link up
    or down, ADC overloads and timeline restarts since that start. Only these counts and
    states are kept. Log lines are never shown, because some carry frequencies.
  - The word log: words in the last hour, those with lost samples (`"gap":true`) and those
    decoded locally.
- **Calls.** The word log (`gale::word_json`, `src/scan_common.h:87-109`) is grouped into
  transmissions with `lqa_db.py`'s own rules (`addresses`, `classify`, `messages`). Each row
  shows: time, caller, called, kind, channel, mean SINAD and word count. A transmission still
  arriving is marked `(on air)`. Without a plan label the channel shows as kHz. A word logged
  twice is counted once. The main screen's Messages and Incoming use the same transmissions.
- **LQA.** Per station from the LQA database: last heard, transmissions in 24 h and in
  all, channels, best SINAD. Without a database the same table is built from the words in
  memory, and the panel says so.

## Where the sources are

| Source | munin (and the one PC later) | Gangleri (interim) |
|---|---|---|
| word log | `~/greybeard-ale/local/words.jsonl` (the `ale-engine` unit, `scripts/deploy_engine.sh:59`) | `~/greybeard-ale/local/words-YYYYMMDD.jsonl`: ale-scan writes every engine `WORD` frame to stdout (`src/ale_scan.cpp:688-695`), through `tools/daylog.py` |
| WWV clock | none | `~/greybeard-ale/local/wwv/` |
| GPS | none | wherever `gps_pps.py --out-dir` points; `scripts/gps-pps-start.sh` uses `~/gps-pps/out/` |
| LQA database | `~/greybeard-ale/local/lqa.sqlite` (unit `ale-lqa`) | none: built from the word log |
| health, engine status | `~/greybeard-ale/local/health.json`, `engine_status.json` | none |
| scanner log | none | `~/greybeard-ale/local/ale-scan.log` |
| modem verdicts | beside the captures: `CAPTURE.modems.json` and its payload files (`tools/modem_verdict.py`), and the older `CAPTURE.m110a.json` (`tools/m110a_check.py`) | none: the captures are on munin |
| send queue | `DIR/tx/` (`--tx-dir`) | the same |
| message core | `127.0.0.1:N` with `--core-port N` (appliance-core) | the same, where the core runs |
| own address, favourites | `DIR/own_address.txt`, `DIR/favourites.txt` when the image carries them | the same |

On Gangleri, run it as:

```
python3 -I tools/gale_term.py --dir ~/greybeard-ale/local --gps ~/gps-pps/out/status.json
```

gale-term reads local paths only. On Gangleri the status line, Contacts and the Details
view take their facts from Gangleri's own files (the scanner log and the word log). The
munin-only files appear only where they are local paths.

## Captures

The Captures view (`v`) shows the newest WAVs in `--captures`, newest first. Each row shows the
name, length, trigger, label, channel, window and clock from the JSON sidecar
(`src/data_capture.h:229-234`). A WAV without a sidecar is still being written, or was cut off
and waits for `tools/repair_captures.py`. `a` plays the picked one with `aplay -q [-D DEV]`.
When `aplay` is not installed, the list says so. `a` plays the file that was picked on the
screen, not a list position, so a new capture arriving cannot change what plays.

Captures are written by `ale-engine`, on the engine's host. gale-term reads only local paths.
So in the interim split (radio on Gangleri, engine on munin) the list on Gangleri's screen is
empty, because the captures are on munin.

## The control socket (ale-scan --control)

`ale-scan --control PATH` opens a Unix stream socket at PATH. It is off unless the option is
given, so a launcher that does not pass it runs as before.

- **Access.** The socket file is created mode 0600 (`src/control_socket.h:210`). A peer whose
  uid is not ale-scan's is refused (`SO_PEERCRED`, `src/control_socket.h:271`). A stale socket
  file is replaced. A socket another process still answers on, or a file of any other kind,
  is refused, and ale-scan exits 2.
- **The radio path.** The server runs on its own thread at nice 10
  (`src/control_socket.h:277-280`). The scan loop checks for spectrum subscribers once per
  20 ms block. While subscribed it copies channel audio into a bounded queue. The control
  thread computes and sends the rows. The scan loop takes orders at block or visit
  boundaries, and never during a WWV block
  (`src/ale_scan.cpp:889`). While it scans, it never waits for the control thread: it only
  try-locks the shared state, and an order it cannot take now waits for the next block. A publish that finds the lock taken
  is retried at every block until it lands, in a visit and in a WWV block alike
  (`src/ale_scan.cpp:1088`), so `status` shows `wwv` for the whole block. The last publish,
  `stopping`, comes after scanning is over. It is retried for at most 2 s
  (`gale::ctl::retry_within`, `src/control_socket.h:176`, `src/ale_scan.cpp:1416`).
  `status` copies that state under the lock and builds its reply outside it. A `plan` is
  loaded and its channels are built on the control thread. The scan loop only swaps it in,
  between visits, and hands the replaced plan back to the control thread to free.
- **Faults.** A poll error is logged to stderr and stops the server, never the scanner.
  Nothing from the server's thread reaches `std::terminate`.
- **Limits.** At most 4 clients at once; a fifth is told `busy`. A line over 512 bytes is
  refused and its client dropped. So is a line not finished 5 s after its first byte, so
  clients sending a byte at a time cannot hold every place. A client silent for 120 s is
  dropped unless subscribed to spectrum rows.

`--plan-dir DIR` says where `plan NAME` looks: `DIR/NAME`, then `DIR/NAME.plan`. The default
is `--plan`'s directory. A name whose real path (symlinks followed) is outside DIR is refused.
A plan sent this way may be at most 64 KiB, 64 windows and 256 channels (`src/ale_scan.cpp:218`).
Those limits are far above any real plan: the largest plan on Gangleri was 466 bytes
(`wc -c`, 2026-11-22). A plan's name, in `status` and in replies, is always its file name
(`fake_b.plan`), however it was asked for.

### Protocol

One text command per line. Each gets one JSON line back: `{"ok":true,...}` or
`{"ok":false,"error":"..."}`. A bad command gets an error reply and the connection stays open.
Numbers are plain decimals: digits with at most one `.` between digits. No sign, exponent
or hex.

| Command | What |
|---|---|
| `status` | the scanner's state (below) |
| `hold WINDOW [SECONDS]` | stay on plan window WINDOW (1-based) for SECONDS: default 600, at most 900. Ends at SECONDS or at `release`. The reply gives `window` and `seconds` |
| `release` | end a hold or a recording; scanning goes on from the next window |
| `record CHANNEL SECONDS` | hold CHANNEL's window and have the engine record CHANNEL for SECONDS (at most 900). CHANNEL is its dial in kHz or its plan label. The reply gives `window` |
| `plan NAME` | switch to plan NAME without a restart. The reply gives `plan`, `windows` and `releases_hold` |
| `spectrum on` / `spectrum off` | start or stop waterfall rows on this connection. The reply gives `subscribed` (true or false) |

**Waterfall.** After `spectrum on`, expect extra JSON lines between command replies.
Each row has a `spectrum` object. Command replies have `ok`. A row looks like this
(bins shortened here).

```text
{"spectrum":{"window":3,"channel":"FAKE-A","channel_hz":1234567,"at":1700000000.100000,"unit":"dBFS","count":1025,"hz_per_bin":3.90625,"bins":[-91.2,...]}}
```

`window` is the 1-based plan window, `channel` the plan label (empty if absent),
`channel_hz` the dial in whole Hz and `at` the end of the row in Unix seconds.
For each channel in a visit, openALE analyses the decoder's 8 kHz audio every
800 samples (100 ms). The 1,025 bins run from 0 to 4,000 Hz in steps of 3.90625 Hz,
in dBFS to one decimal place. The 2,048-sample window starts with zero history
on a new visit or after a gap in display audio.

Rows are off by default. `spectrum off` or disconnect ends this connection's
subscription. With no subscribers the analyser stays off. Slow readers can miss
rows. Rows go only to subscribers and never to logs or station records.

The following rules apply to scan orders.

- **Hold.** Every hold ends: at SECONDS (default 600, at most 900), or at `release`. While a
  window is held, dwell and quiet do not end its visit. A visit still ends at
  `--max-hold-secs`. Each held visit is then a cycle of its own (`src/ale_scan.cpp:1409`), so a
  hold stops nothing that runs at a cycle's start:
  - a WWV block that falls due runs, and the held window comes back after it;
  - the engine link is retried;
  - `--stop-at` and `--cycles` count on.
  A hold sent during a WWV block applies when the block ends.
- **Record.** It is a hold of CHANNEL's window, so it has the same ends and limits. It needs
  the engine link: captures are made by `ale-engine --captures`, through
  the `RECORD` frame (`src/engine_proto.h:16`). The recording is one capture. Its visit runs to
  the recording's end, past `--max-hold-secs`, and ends when SECONDS run out, which closes the
  capture. Its sidecar carries `"trigger":"net"` and `"record_label":"operator"`, or
  `"record_label":"operator-LABEL"` when the plan labels the channel. Its `label` and `service`
  are the channel's, from the engine's service plan; with none there, `label` is the
  `record_label` (docs/station-controller.md, "Captures carry their channel"). A visit decoded
  locally records nothing, and `status` says so in `note`.
- **Time.** SECONDS count on the stream's clock (wall clock on the radio, file time in
  replay), from when the scan loop takes the order.
- **Plan.** The new plan must have the same `rate` and `bw_khz`. Otherwise the radio would
  reopen, its sample count would restart and the WWV counter fix with it, which is a
  restart's cost, so it is refused (`src/ale_scan.cpp:411`). The switch keeps the clock fix,
  the time of the last WWV block and the radio stream. It releases any hold, including one
  sent before it and not yet taken, and the reply's `releases_hold` says so. It also resets
  the per-window LNA steps. From the `plan` reply until `status` shows `plan_pending` false,
  `hold` and `record` are refused with a reason (`src/ale_scan.cpp:333`), because their
  window would name a plan about to go. No accepted order is lost. A schedule (`*.txt`) run
  by the launcher still starts its next slot's plan at the slot boundary.

`status` fields: `state` (`starting`, `scan`, `held`, `recording`, `wwv`, `stopping`), `plan`,
`windows`, `window`, `channels` (the window's channels by name: label, else
`W<window>C<channel>`), `channel_count`, `channel_labels` and
`channel_worlds` (the window's channels, in order: label or null, and world), `world`,
`cycle_s`, `cycle_long`, `service_channels` and `service_auto_channels` (per service, keyed by
the plan's service names: its channels and its `auto` channels), `trimmable_channels`,
`trimmable_auto_channels`, `trim_available`,
`trim_channels`, `visit`, `visit_s`, `visits`, `stream_unix`, `hold` (null, or `window`,
`left_s`, and for a recording `record_channel` (index in the window) and `record_label`),
`order_pending`, `plan_pending` (a plan is loaded and not yet in use), `engine`, `visit_remote`, `clock` (`wwv` or `host`),
`clock_counter` (the sample-counter fix is valid), `wwv_blocks`, `last_wwv_unix`,
`plan_switches`, `note`, and with `--own` also `own`, `own_error` and `listen_only`.
No field carries a frequency: `channels_khz` and `hold.record_khz` are gone (appliance-core
docs/api.md, scanner_status; Alex, 2026-11-26: screens show labels). The world fields are
described in `docs/amateur-world.md`.

### `links`: reserved, not sent yet

`status` will carry a `links` field once our own ALE link controller exists (the transmit
stage, `docs/integration-plan.md` stage 6). Its shape is fixed now, because the MARS appliance
core (Alex-Pennington/phoenix_nest_mars, branch feat/appliance-core) already polls `status`
every 2 s for it:

```
"links": [{"station": "<ALE address>", "state": "linked" | "calling" | "down", "since": <unix s>}]
```

- **Absent** means "no link data": ale-scan has no link control (receive only), and that is
  the case today.
- **`[]`** means "link control runs, and there are no links".

The scanner's owner (`tyr-ale-orchestrator-1122-1408`) set this contract on 2026-11-22. A reader
must treat a missing `links` as unknown, never as "no links".

From a shell:

```
python3 -I tools/gale_ctl.py --control local/ale-scan.sock status
python3 -I tools/gale_ctl.py --control local/ale-scan.sock hold 2 600
python3 -I tools/gale_ctl.py --captures local/captures list
```

## References

[1] A. Pennington, "PC-ALE - Concept UI." [Online]. Available:
https://alex-pennington.github.io/pcale-ui-concept/
