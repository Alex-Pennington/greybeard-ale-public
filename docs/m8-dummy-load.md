# M8: transmit into the dummy load (stage 6a)

M8 in `docs/terminal-plan.md` §7 is the stage 6a exit of `docs/integration-plan.md` Stage 6,
started from the terminal. The radio is a Yaesu FT-897D on munin, driven through a Yaesu
SCU-17 USB interface. The monitor receiver is the RSP2 on Gangleri.

**6a is into a dummy load only.** No antenna is connected at any point. The interlock below is
the 6a guard: it records that a person confirmed, today, that the radio feeds a dummy load. **It
is not an ATO.** On-air use (6b) opens only on the ATO from `tyr-mars-relations-orchestrator`
(`docs/integration-plan.md:248-249`), and nothing here grants or checks one.

Labels: **[OM]** FT-897D Operating Manual [1], **[SCU]** SCU-17 Instruction Manual [2],
**[DRV]** Yaesu Virtual COM Port Driver Installation Manual [3], **[LDG]** AT-100ProII manual
[4], **[src]** source code in this repo, **measured** (read on munin from sysfs or procfs, with no
device opened), **Inference**. Page numbers are the printed ones.

## 1. What Alex connects

| Item | Connects | Source |
|---|---|---|
| FT-897D | its HF/50 MHz antenna jack goes to the dummy load (or the tuner's TX jack) | [OM] p.18 (PDF 20) |
| 50 Ω dummy load, rated for 100 W | the radio, or the tuner's ANT 1 | Inference: the FT-897D gives up to 100 W on HF [OM] p.2 (PDF 4), so the load survives a wrong power menu |
| SCU-17 | USB to munin | [SCU] p.14 |
| CT-62 CAT interface cable (**optional, not in the SCU-17 box**) | FT-897D CAT/LINEAR jack to the SCU-17 CAT/RS-232C jack, through the SCU-17's supplied RS-232C cable | [SCU] p.14, p.3; [OM] p.64 (PDF 66) |
| SCU-17 supplied MDIN6-MDIN6 cable | FT-897D DATA jack to the SCU-17 DATA jack | [SCU] p.14, p.3 |
| LDG AT-100ProII (optional in the 6a chain) | radio antenna jack to the tuner's TX jack, dummy load on ANT 1; **no radio interface cable** (section 6) | [LDG] p.6-7 |

What is fitted inside the FT-897D (filter, TCXO, the TX ground jumper) is in
`docs/hardware/ft-897d.md`.

The SCU-17's PTT/FSK and AUDIO 3.5 mm jacks stay empty: they are for other transceivers
([SCU] p.14).

## 2. CAT facts, and where each comes from

| Fact | Value | Source |
|---|---|---|
| Frame | 5 bytes: 4 parameter bytes, then the opcode; dummy bytes may be any value; up to 200 ms between bytes | [OM] p.64 (PDF 66) |
| Serial | 1 start, 8 data, no parity, 2 stop bits | [OM] p.64 (PDF 66) |
| Speed | menu 019 CAT RATE: 4800, 9600 or 38400 bps; default 4800 | [OM] p.54 (PDF 56), p.57 (PDF 59) |
| Jack use | menu 020 CAT/LIN/TUN must be CAT (the default) | [OM] p.54 (PDF 56) |
| Set frequency | `P1 P2 P3 P4 01`, packed BCD, 10 Hz units, most significant first: `01 42 34 56 01` = 14.23456 MHz | [OM] p.65 (PDF 67) |
| Set mode | `P1 00 00 00 07`; P1 = 00 LSB, 01 USB, 02 CW, 03 CWR, 04 AM, 08 FM, 0A DIG, 0C PKT, 88 FMN | [OM] p.65 (PDF 67) |
| PTT | `00 00 00 00 08` on, `00 00 00 00 88` off | [OM] p.65 (PDF 67) |
| Read frequency and mode | `03`; the reply is 4 BCD bytes of frequency, then the mode byte | [OM] p.65 (PDF 67), Note 5 |
| Read TX status | `F7`; one byte, bit 7 PTT, bit 6 HI SWR, bit 5 SPLIT, bits 3-0 PO meter | [OM] p.65 (PDF 67), Note 4 |
| PTT bit polarity | **NOT DETERMINABLE** from the manual: Note 4 draws bit 7 as "PTT" with no 0/1 legend. gale-key does not read it | [OM] p.65 (PDF 67) |
| Power, menus | no CAT opcode sets RF power or any menu: they are front-panel settings | [OM] p.65 (PDF 67) (the 17 opcodes) |
| Acknowledgement byte | the radio answers each set command with one byte. **The manual does not say so.** gale-rx measured one after 01 and after 07 on munin's live FT-897D (`tools/gale_rx.py`, `test_late_ack_ahead_of_the_reply`); Hamlib's FT-897 backend reads one after every command (`rigs/yaesu/ft897.c`: `ft897_send_cmd`, `ft897_send_icmd` call `ft817_read_ack`) [9]. After 08 and 88: inference from Hamlib, not measured | [src], measured by gale-rx |
| Mode byte bit 7 | the 03 reply's mode byte may carry a flag in bit 7; Hamlib masks it off (`ft897_get_mode`: `fm_status[4] & 0x7f`) [9]. Note 5 lists the modes without it | [OM] p.65 (PDF 67), [src] |
| CAT in the older code | `sources/alex/PC-ALE-PAL/src/radios/yaesu_cat.cpp:101-131` builds the same frames and BCD; its port default "9600,n,8,2" (`:82`) agrees on 2 stop bits. The openALE and Rhizomatica copies differ from it only in comments. MARS-ALE `RADIO.cpp:335-336`, `:582-583` has its FT-897 cases commented out and routes the FT-897 to the FT-817 handler | [src] |

What gale-key sends, in order (tests/test_gale_key.py asserts the bytes): set frequency, set
mode, set frequency again, then read both back. The FT-897D changes one setting when the other
is set, in two ways:

- **A mode change can move the dial. measured** on munin, 2026-11-23, at the 6a channel, on the
  first run (section 7): with the radio in DIG, set frequency then set mode USB read back 2120 Hz
  high; from USB, set frequency then set mode DIG read back 2120 Hz low and gale-key refused to
  key; with the radio already in DIG, it read back exactly. Menu 038 was reported as USER-U then,
  but the radio behaved as if it was not; that 038 was not USER-U is inference (section 7, and
  *Not established* still lists its setting on that run). With 038 saved as USER-U the move was
  0 Hz (section 7, *Run 2*).
- **A band change can load the band's stored mode.** Inference, from run 4 on 2026-11-24
  (`PROGRESS.md`, *Run 4*): gale-rx had left the radio on another band, gale-key set mode DIG
  and then the frequency, and the read-back gave USB; a second pass on the same band keyed. The
  manual says each operating band "has its own pre-set frequency steps and operating modes"
  ([OM] p.19 (PDF 21)); it does not say that a CAT set frequency loads that mode.

So the first set frequency puts the radio on the band, the mode is set there, and the second set
frequency puts the dial back where a mode change moved it. Mode first fails on a band change, and
frequency first fails on a dial move. The fake radios model both (`tests/ft897_fake.py`:
`dig_shift`, `band_stack`), and the tests fail against either order alone. A clean read-back proves
only the displayed frequency and the mode byte, not the sideband or where the carrier sits: on the
first run it read back exactly while the radio sent lower sideband (section 7, *First run,
2026-11-23*). gale-rx tunes in the same order
([rx-scheduler.md](rx-scheduler.md) section 2, "Tune order").

```
01 <4 BCD> 01      set frequency; then reads one acknowledgement byte, waiting up to 0.3 s
0A 00 00 00 07     set mode DIG; then the same
01 <4 BCD> 01      set frequency again; then the same
00 00 00 00 03     read frequency and mode: 5 bytes, then nothing more within 50 ms. A further
                   byte (a late acknowledgement ahead of the reply) is misalignment, never read
                   as a value: after 0.3 s of quiet and a cleared input, 03 is read once more;
                   misaligned twice, not keyed. Not keyed unless frequency and mode (low 7 bits)
                   are what was set
00 00 00 00 08     PTT on
                   (audio)
00 00 00 00 88     PTT off
```

gale-key reads no acknowledgement after 08 or 88, by choice. Nothing on the PTT path waits for
input, so a missing or late acknowledgement cannot delay or block PTT off; 88 is always sent, on
its unchanged 1 s budget. A byte they leave behind is never read: no reply is read after 08, and
the next run opens the port afresh and clears its input before 03. A radio that sends no
acknowledgement at all still keys; the count is reported as `acks` on stdout.

## 3. The SCU-17's two serial ports, and why only one is opened

- **measured:** the SCU-17 is a CP2105 (USB 10c4:ea70). Interface 00 reports "Enhanced Com Port"
  and interface 01 "Standard Com Port" (`/sys/bus/usb/devices/1-1.1/1-1.1:1.{0,1}/interface`).
  The stable names are `/dev/serial/by-id/usb-Silicon_Labs_CP2105_Dual_USB_to_UART_Bridge_Controller_<serial>-if00-port0`
  and `...-if01-port0`.
- **[DRV] p.5:** "Enhanced COM Port: [C]AT Communications (Frequency and Communication Mode
  Settings) and firmware updating", "Standard COM Port: TX Controls (PTT control, CW Keying,
  Digital Mode Operation)". The page says "AT"; the same page calls it the port "used for CAT
  communications".
- **[SCU] p.15 and p.31:** switch S1001 selects "PTT: RTS, FSK: DTR" or "PTT: DTR, FSK: RTS".
  The Japanese page (p.31) marks the first as the factory setting (工場出荷時). So, as shipped,
  RTS on the Standard port keys the radio through DATA jack pin 3 (DATA PTT, [SCU] p.3).
- **[SCU] p.2, [DRV] p.5:** "the transceiver may switch to transmit mode when the computer is
  started".
- **Linux opens a tty with DTR and RTS raised.** `tty_port_block_til_ready()` calls
  `tty_port_raise_dtr_rts()` whenever the baud rate is not B0, and the cp210x driver's
  `cp210x_dtr_rts()` sets both lines together [5], [6]. This happens inside `open(2)`, before
  any program can act.

So, in gale-key and the procedure:
- **PTT is by CAT command only. The Standard port (if01) is never opened.** Before anything is
  opened, gale-key refuses by name any path that is not a `/dev/serial/by-id/` link naming
  `-if00-`, including a raw `/dev/ttyUSB*`. It then follows the link and reads sysfs: the tty's
  USB device must be 10c4:ea70 and its interface 00 (`tools/gale_key.py`, `check_cat_port`,
  `usb_identity`). On munin, measured with `usb_identity` (sysfs only): ttyUSB0 is 10c4:ea70
  interface 00 and is accepted; ttyUSB1 is interface 01 and is refused. A pty is accepted only
  with the test-only flag `--test-fakes`.
- **The CAT port is opened with RTS and DTR set to False before `open()`.** pyserial then lowers
  them as its first act after `open(2)` [7].
- **A pulse remains at open.** RTS and DTR rise for the few milliseconds between the kernel's
  `open(2)` and pyserial's first ioctl. User space cannot avoid it. It happens at every open: the
  keying run, the watchdog's emergency open and `--unkey`. On the Enhanced port the pulse reaches
  only DB-9 pin 7 (RTS, [SCU] p.3) and goes on to the CT-62. The FT-897D's CAT/LINEAR jack lists
  no RTS input ([OM] p.18 (PDF 20)). Inference: it keys nothing. Step 8 of the procedure checks it.
- **HUPCL is left set.** On the last close the kernel lowers DTR and RTS, which is the state
  wanted. Clearing HUPCL would only keep the lines where they were left.
- The keying run takes pyserial's `exclusive` lock, an advisory `flock(LOCK_EX|LOCK_NB)` on the
  port (pyserial `serialposix.py`, `Serial.open`). It is not `TIOCEXCL`. It keeps out another
  program that also asks for the lock, and nothing else. The watchdog and `--unkey` open without
  it, so they work while a stuck keying run still holds the lock. The port runs 8N2 with no flow
  control.

### Two guards on munin against other software opening the ports

Both were installed 2026-11-23 on the coordinator's instruction. ModemManager had probed both
SCU-17 ttys at plug-in (its journal, 06:19:15-19), and a probe opens the port.

1. **udev:** `tools/udev/99-greybeard-scu17.rules` sets `ID_MM_DEVICE_IGNORE=1` on everything
   under USB 10c4:ea70. It is installed as `/etc/udev/rules.d/99-greybeard-scu17.rules`, followed
   by `udevadm control --reload`. It takes effect at the next plug-in. **Never `udevadm
   trigger` with the radio connected.**
   Undo: `sudo rm /etc/udev/rules.d/99-greybeard-scu17.rules && sudo udevadm control --reload`.
2. **ModemManager masked:** `systemctl disable --now ModemManager`, then `systemctl mask
   ModemManager`. munin has no modem: `mmcli -L` printed "No modems were found" before the
   change.
   Undo: `sudo systemctl unmask ModemManager && sudo systemctl enable --now ModemManager`.

`usb_modeswitch` also runs on every `ttyUSB*` (`/usr/lib/udev/rules.d/40-usb_modeswitch.rules:10`).
Its udev wrapper (`/usr/lib/udev/usb_modeswitch`) exits without acting unless the VID:PID is in
`/var/lib/usb_modeswitch/link_list`, which does not exist on munin. Its dispatcher reads only
sysfs. It does not open the port.

## 4. Audio

- **measured:** the SCU-17's sound device is ALSA card `CODEC`, a TI PCM2903B. It plays S16_LE at
  32000, 44100 or 48000 Hz, mono or stereo, and nothing at 8000 Hz (`/proc/asound/CODEC/stream0`).
- gale-key selects the card by name, as `hw:CARD=CODEC,DEV=0`, and refuses a numeric index. It uses
  `hw:`, so ALSA converts nothing: gale-key resamples itself.
- **[OM] p.38 (PDF 40), p.58 (PDF 60):** digital modes use the DIG mode, with transmit audio into the DATA jack.
  Menu 038 DIG MODE picks the sideband (USER-U is the USB-side user mode), menu 039 DIG SHIFT the
  carrier offset (default 0 Hz), and menu 037 DIG GAIN the input level (default 50), set against
  the ALC meter.
- **[SCU] p.16:** DATA jack signals are 100 mVrms. The SCU-17's front TX knob sets the level
  ([SCU] p.4).

### The transmit WAV format the 6a path plays

For scoring the RSP2 monitor capture.

| | Burst (from gale-term's Send) | Test tone |
|---|---|---|
| File played | RIFF WAV, PCM S16_LE, **48000 Hz, mono**, kept as `TX_DIR/keyed/<UTC>-<name>.48k.wav` with its SHA-256 in the key log | the same format, `<UTC>-tone-<Hz>Hz.48k.wav` |
| Made from | gale-tx's 8000 Hz mono 16-bit WAV ([docs/gale-tx.md](gale-tx.md)), interpolated 6:1 by `scipy.signal.resample_poly` (Kaiser FIR); the peak is kept at or below the input's | generated at 48 kHz |
| Waveform | MIL-STD-188-110A serial tone, **600S, 1200S or 2400S** (the Send screen's modes, short interleave): preamble, data, EOM 4B65A5B2, flush | one sine, 10 ms raised-cosine ramps |
| Carrier | **1800 Hz** (gale-tx's default and m110a_rx's) | `--tone HZ`, 300 to 3000 |
| Level | **-10 dBFS peak** (gale-term asks gale-tx for it; section 7, *Run 6*) | `--tone-dbfs`, default -10 dBFS peak |
| Silence | 200 ms before and after | 200 ms before and after |

The level on the air also depends on the CODEC's mixer, the SCU-17 TX knob, menu 037 DIG GAIN and
menu 075 RF POWER SET. None of them is set by software.

Inference: with menu 038 at USER-U and 039 DIG SHIFT at 0 Hz, the DIG mode transmits as USB, so
the 1800 Hz carrier sits 1800 Hz above the dial frequency, where `tools/m110a_check.py` expects a
USB station. The FT-897D's SSB transmit response is 400-2600 Hz at -6 dB ([OM] p.2 (PDF 4)). Measured since, in the DIG
mode, on both the CFIL and the Collins filter (section 7, *2400S passband analysis*): -3 dB at
about 2.3 kHz audio, -27 dB near 2.8 kHz, the same on both filters. A 2400-baud
110A signal at 1800 Hz spans about 600-3000 Hz, so its upper edge is cut, which puts a
pre-cursor of about 0.38 on the 2400 Bd symbols. Start with 600S. The first run did not transmit as
USB: section 7, *First run, 2026-11-23*.

## 5. The tool and the terminal

- `tools/gale_key.py` (gale-key): one WAV, or `--tone`; CAT as in section 2.
- **Signals while keyed.**
  - Every catchable signal that would end the process is blocked from just before key-up. That
    includes INT, TERM, HUP, QUIT, USR1, USR2, PIPE, ALRM, XCPU, XFSZ, VTALRM, PROF, IO, PWR,
    ABRT and the real-time signals.
  - The wait loop takes a blocked signal with `sigtimedwait`, every 10 ms, and ends the burst.
    So no signal is raised into the code, and none into the cleanup.
  - SIGTSTP, SIGTTIN and SIGTTOU are ignored, so Ctrl-Z does not stop a keyed run.
  - Signals that arrive while keyed are taken after PTT off, so none is delivered late.
  - The synchronous faults (SEGV, BUS, ILL, FPE, TRAP, SYS), SIGKILL and SIGSTOP are left to the
    watchdog.
- **One thread.** Before numpy is imported, gale-key sets `OPENBLAS_NUM_THREADS`,
  `OMP_NUM_THREADS`, `MKL_NUM_THREADS` and their peers to 1. Immediately before PTT on it
  requires exactly one entry in `/proc/self/task`, and does not key otherwise. The signal mask is
  per thread, so a second thread could take a signal unguarded.
- **PTT off is bounded.**
  - Every command is written with a 0.5 s write timeout and drained against `TIOCOUTQ`, within
    1 s in all.
  - PTT off gets retries inside a 1 s budget. Past it, gale-key tells the watchdog at once (the
    pipe closes without `unkeyed`), and only then logs one `unkey-retries` record and exits 5.
    No log write sits between the last try and the watchdog.
- **The watchdog.** Started before PTT on, gale-key waits for it to report ready and does not
  key otherwise.
  - It is a separate process (`gale_key.py --watchdog`) in its own session, so Ctrl-C and a
    terminal hangup do not reach it. It holds the read end of a pipe from gale-key.
  - After PTT off is sent, gale-key writes `unkeyed` there and the watchdog exits.
  - It acts when the pipe closes without `unkeyed` (gale-key was killed, crashed or could not
    send PTT off), or when the maximum key time plus 2 s has passed (gale-key hung or was
    stopped). It then opens the same if00 port the same way (RTS and DTR low, no lock) and
    sends `88` three times.
  - It logs `watchdog-unkey` and `watchdog-unkey-done` in `keylog.jsonl`.
  - It ends only by itself. Every catchable signal that would end or stop it (TERM, QUIT, INT,
    HUP, USR1, USR2, ALRM, PIPE, the real-time signals and the rest) is ignored. Only SIGKILL
    can end it.
  - Its argv[0] is `gale-key-watchdog`, its kernel name (comm) is `gale-key-watchd`, and its
    command line holds no `gale_key`. The script path is passed in the environment. So
    `pkill -f gale_key` matches gale-key and not the watchdog.
  - gale-key checks that the watchdog is alive immediately before PTT on, and does not key if it
    is not. It checks again every 10 ms while keyed, and unkeys at once if the watchdog has
    died.
- **`gale-key --unkey`** opens the CAT port the same way and sends `88` once, nothing else. It
  needs no interlock. The terminal runs it after any abnormal end (below).
- **What nothing here covers:** a pulled USB cable or a dead SCU-17. The radio's own time-out
  timer is the last backstop: menu 084 TOT TIME, OFF or 1-20 min, **default OFF** ([OM] p.55 (PDF 57),
  p.62 (PDF 64)). **TOT = 1 min is required, and it is the procedure's first radio check.**
- **Other limits:**
  - The maximum key time defaults to 30 s and can never exceed 120 s. It counts from before the
    key-up log and PTT on.
  - A WAV that does not end 1 s before the maximum is refused before anything is opened.
  - **Level cap:** a WAV or tone peaking above -6 dBFS is refused, not scaled. -6 dBFS is
    gale-tx's level.
  - **Frequency pinned:** the frequency must be listed in `TX_DIR/6a-channels.txt` (one Hz value
    per line, local, never committed). Anything else is refused. Logs and output name the
    channel by its line number, never by frequency.
  - Both the frequency and the mode must read back as set, or it does not key.
  - Every key-up and key-down is logged with UTC to `TX_DIR/keylog.jsonl` and on stderr.
  - Exit status: 0 played; 1 not keyed (port, radio, player, watchdog); 2 refused; 3 interlock;
    4 keyed and cut short, PTT off sent; **5: PTT off could not be sent. Switch the radio off.**
- **Test flag:** `--test-fakes` (tests only) allows a pty as the CAT port and honours
  `GALE_KEY_APLAY`, `GALE_KEY_ASOUND`, `GALE_KEY_BYID`, `GALE_KEY_SYSFS` and the test hooks.
  Without it, those variables are ignored. Under it, any CAT port whose resolved target is a
  real ttyS, ttyUSB or ttyACM device (char major 4, 188 or 166), or anything under `/dev` other
  than a pty slave (major 136-143), is refused. The target is checked by `stat` only, so the
  fakes never reach real hardware.
- A Read Frequency & Mode reply that is not BCD is reported by its length and "not BCD", never by
  its bytes.
- Settings come from `TX_DIR/gale-key.conf`, on the unit and never committed:

  ```
  cat-port   = /dev/serial/by-id/usb-Silicon_Labs_CP2105_Dual_USB_to_UART_Bridge_Controller_<serial>-if00-port0
  cat-baud   = 4800
  audio-card = CODEC
  freq-hz    = <the booked 6a channel, Hz; it must also be in 6a-channels.txt>
  mode       = DIG
  max-key-s  = 30
  ```

- **munin only.** Stage 6a is approved for munin's FT-897D only. `gale_key.py` is shipped beside
  gale-term to other hosts (gale-term imports it), but keys nothing there. On any host not in
  `KEY_HOSTS` (`munin`), compared with the host's own name (`socket.gethostname`, up to the first
  dot), gale-key refuses to key and refuses `--confirm-dummy-load` (exit 3). `--unkey` works
  anywhere.
- **The interlock:** `TX_DIR/DUMMY_LOAD_CONFIRMED`, written by `gale-key --confirm-dummy-load`,
  plus the `--dummy-load` flag. The file holds `radio = FT-897D`, `host = <this host>`,
  `date = <UTC day>` and `written = <UTC time>`. It refuses on another host than the one it
  names, with no `host` line, on another day, more than 12 h after it was written, or when
  written in the future.
- **gale-term:** the Send screen (file route) shows a "Stage 6a" block and the `k` key only on a
  host in `KEY_HOSTS` and when `TX_DIR/DUMMY_LOAD_CONFIRMED` exists.
  - `k` takes the newest complete queued WAV: its JSON is written and carries gale-tx's summary.
    It refuses while gale-tx is still writing.
  - It asks `6a: key NAME (MODE, S s) into the DUMMY LOAD? y/N`, then runs gale-key with
    `--dummy-load` in a session of its own (`start_new_session`).
  - Ctrl-C in the terminal is forwarded to it as SIGINT; it unkeys and exits 4. Quitting does the
    same.
  - When gale-key ends by a signal or with an exit status outside 0-4, gale-term runs
    `gale-key --unkey` and shows `6a: RADIO MAY BE KEYED` on the status line and the Send screen.
    5 counts as abnormal: gale-key could not send PTT off.
  - TX_DIR is `--tx-dir`, by default `DIR/tx` (`local/tx` in a checkout).

## 6. The LDG AT-100ProII

- **It never sees software.** Nothing here commands the tuner.
- **No radio interface cable.** For the FT-857 and FT-897, LDG's interface is the Y-ACC cable
  into "the transceiver's ACC port" ([LDG] p.7). The FT-897D's only 8-pin accessory jack is
  CAT/LINEAR, which serves CAT, the FC-30 tuner and the VL-1000, and menu 020 chooses one of them
  ([OM] p.18 (PDF 20), p.54 (PDF 56)). Inference: the Y-ACC would take the CAT/LINEAR jack, which the CT-62 needs.
  **CAT wins: the tuner runs without its radio interface.**
- **Without that cable, the tuner cannot key the radio.** With no ICOM or Yaesu interface cable
  "you will need to key the radio manually" ([LDG] p.13). Only the ICOM cable makes the radio
  transmit by itself ([LDG] p.12).
- **Setting for 6a: Semi mode, then bypass.**
  - In fully automatic mode, which is the default, "a tuning cycle will begin any time there is
    RF present and the SWR exceeds a pre-set level" (default 1.7:1, [LDG] p.10-11).
  - In semi-automatic mode "a tuning cycle will not begin unless specifically requested by
    pressing the Tune button" ([LDG] p.10). Toggle it with Func, then C Dn.
  - Bypass, a momentary Tune press of under 0.5 s, makes the tuner "behave like a coax jumper",
    and the Bypass LED lights when every relay is de-energized ([LDG] p.13).
  - Semi stops any tune cycle from starting mid-burst. Bypass takes the tuner's network out of
    the dummy-load path.
- **Power:** PSK and other digital modes are rated 50 W at most through the tuner ([LDG] p.4).
  6a runs at 5 W.

## 7. The 6a procedure

**Before the day**
1. **Book the window.** The RSP2 monitor needs the scanner's owner to switch Gangleri's scan plan
   to the 6a test channel. That costs one ale-scan restart. It is never done in a net slot,
   16:01-17:01 or 20:01-21:01 UTC. The coordinator books the window with the scanner's owner.

**Connect** (radio off; [LDG] p.7: "Always turn your radio off before plugging or unplugging anything")
2. Connect the dummy load to the radio's HF antenna jack, or through the AT-100ProII (radio to TX,
   load to ANT 1). No antenna anywhere.
3. Connect the CT-62 between CAT/LINEAR and the SCU-17's CAT jack, and the SCU-17 USB to munin.
   Leave the MDIN6 DATA cable **unplugged** for now.

**Radio menus, once** (front panel). **Check 084 first: it is the only backstop against a pulled USB cable.**
4. Set these menus:
   - **084 TOT TIME: 1 min. Required; default OFF ([OM] p.55 (PDF 57), p.62 (PDF 64)). Check it first.**
   - 019 CAT RATE: 4800, matching `cat-baud`.
   - 020 CAT/LIN/TUN: CAT.
   - 038 DIG MODE: USER-U. Read it on the panel, and save it by holding [F] for one second
     ([OM] p.38 (PDF 40)): the first run's radio behaved as if it was not saved (section 7,
     *First run, 2026-11-23*). Then, before keying, switch the MODE key between USB and DIG and
     check that the display does not jump. With USER-U and 036 at 0 it does not; a jump of about
     2.1 kHz means 038 is not USER-U.
   - 039 DIG SHIFT: 0.
   - 036 DIG DISP: 0.
   - 037 DIG GAIN: leave at 50 for now.
   - 075 RF POWER SET: **5**, the lowest.
5. If the tuner is in line: Func, then C Dn to Semi; then a short Tune press. The Bypass LED must
   be lit.

**Confirm the dummy load** (the interlock) and set the channel
6. On munin:
   - Run `gale-key --confirm-dummy-load`. It writes `local/tx/DUMMY_LOAD_CONFIRMED` with the host
     and the time, and the file holds for 12 h at most. On any host but munin it refuses.
   - Write `local/tx/6a-channels.txt` with the booked 6a channel, in Hz. Write
     `local/tx/gale-key.conf` (section 5).
   - Neither file is committed: `local/` is gitignored.

**First open, with the DATA cable still unplugged**
7. Run `gale-key --dummy-load --check --tone 1500`. It opens nothing and must exit 0.
8. Radio on. Run
   `gale-key --dummy-load --tone 1500 --tone-s 3 --tone-dbfs -20`, with the DATA cable still
   unplugged. Watch the SCU-17's TX LED ([SCU] p.4: it "illuminates during transmission") and the
   radio's TX indicator.
   - **Opening the port must not light the TX LED.**
   - The radio keys from the CAT PTT for about 3 s with no audio. The key log shows key-up, then
     key-down.

   Inference: the radio keys while the SCU-17 LED stays dark, because the LED shows the SCU-17's
   own PTT line, which is not used. If anything stays keyed: run `gale-key --unkey`, then switch
   the radio off.

**Tone into the dummy load**
9. Radio off, plug the MDIN6 DATA cable in, radio on.
10. Run `gale-key --dummy-load --tone 1500 --tone-s 5 --tone-dbfs -10`.
    - Set menu 037 DIG GAIN and the SCU-17 TX knob so that the ALC barely registers ([OM] p.38 (PDF 40)
      sets ALC for digital modes).
    - Power stays at 5 W.
    - The RSP2 on Gangleri, on the booked channel, shows a carrier 1500 Hz above the dial.

**Burst into the dummy load (the pass test)**
11. On the unit's terminal: Send (`t`), mode 600S, Enter, type a short text. The prompt shows it
    with `DE AAM402 ` in front (Alex, 2026-11-24: *"makse sure our test messages allways start
    with DE AAM402"*; `docs/gale-term.md`, Send). Press `y`. It is queued.
12. Press `k`. Check the name, mode and length in the prompt, then press `y`. gale-term runs
    gale-key on that WAV and shows "6a: keyed ... PTT off sent". Ctrl-C while it runs unkeys. "6a:
    RADIO MAY BE KEYED" means gale-term has already run `--unkey`: check the radio, and switch it
    off if in doubt.
13. **Pass:**
    - the RSP2 capture of the booked channel, run through our own chain
      (`tools/m110a_check.py CAPTURE.wav` with `m110a_rx`), returns the text as written, starting
      `DE AAM402`, with `success=1 eom=1`;
    - `local/tx/keylog.jsonl` shows a key-up and a key-down with UTC for the run, `unkey: sent`.
14. Then 1200S and 2400S (section 4, the transmit response).
15. Radio off, release the window with the scanner's owner, and remove `DUMMY_LOAD_CONFIRMED`.
    A copy left in place stops holding 12 h after it was written, or at midnight UTC, whichever
    comes first.

**The stage 6a exit** in `docs/integration-plan.md` is the whole ALE exchange into the dummy
load. This procedure is its first part: our burst, keyed from the terminal and decoded by our own
receiver. Link control, the part that remains, is not built.

### First run, 2026-11-23

The tone and the three bursts (steps 10 to 14) ran with the radio in DIG, menu 038 reported as
USER-U, 039 DIG SHIFT 0, 036 DIG DISP 0, 037 set against ALC, 5 W. The RSP2 capture of the
channel (8 kHz USB audio) decoded nothing. Measured on it, in windows inside each key:

| | Measured |
|---|---|
| Tone, 1500 Hz at -10 dBFS | one line at **640.0 Hz**, 46 dB over the quiet floor; a second line at **3640.0 Hz**, 59 dB below it; nothing at 1500 Hz; no line at 2140 Hz above the noise, over 60 dB below the tone; sidebands at ±120 Hz, 33 dB below it |
| 600S, 1200S, 2400S bursts | all three alike: about 20 dB over quiet from 0 to 1000 Hz, 14 dB at 1000-1100 Hz, 2 dB at 1200-1300 Hz, at or below the floor above that; excess-power centroid 513-522 Hz |
| `m110a_check.py` on the capture, `--offset-hz -860` | 0 preambles |
| The capture mirrored, f' = 2140 - f | **3 preambles, 72.7, 96.1 and 119.1 s into the capture: the 600S, 1200S and 2400S keys**; 0 decoded, mode not found |
| The capture mirrored, f' = 1800 - f (control) | 0 preambles |
| CAT, mode change at the channel | the dial moves 2120 Hz (section 2) |

The read-back before each key was exact. **A clean read-back proves only the displayed frequency
and the mode byte, not the sideband or the carrier position:** this run passed it while the radio
sent lower sideband.

**What the manual says.** Menu 038 picks the DIG mode and sideband: RTTY-L, RTTY-U, PSK31-L,
PSK31-U, USER-L or USER-U, **default RTTY-L** ([OM] p.54 (PDF 56), p.58 (PDF 60)). RTTY-L is
"AFSK RTTY operation on the LSB mode"; USER-U is based on the USB mode (p.58 (PDF 60)). 039 DIG
SHIFT is the carrier offset and 036 DIG DISP the displayed offset, both "during DIG (USER-L or
USER-U)" only (p.54 (PDF 56), p.58 (PDF 60)); for the USER modes 039 is the "BFO offset (a
center frequency for the receiver response)" (p.39 (PDF 41)). The digital mode selections include
"custom BFO offsets to optimize the receive and transmit passbands" (p.38 (PDF 40)). A menu change is saved by
holding [F] for one second (p.38 (PDF 40), step 4). The manual gives no offset value for the RTTY
or PSK31 modes. SSB transmit response 400-2600 Hz at -6 dB, opposite sideband suppression over
50 dB, carrier suppression over 40 dB (p.2 (PDF 4)).

**The reading the numbers fit, inference:** the radio transmitted **lower sideband with its
suppressed carrier about 2140 Hz above the dial**. An audio tone a then lands at 2140 - a in a USB
receiver. 1500 Hz lands at 640 Hz, and its opposite-sideband image at 2140 + 1500 = 3640 Hz,
about 59 dB down in the capture, where the receiver's own response is already falling (the spec
is over 50 dB). Mirroring the capture about 2140 Hz finds the 110A preambles at the key times;
the unmirrored capture with a shift finds none. Audio above 2140 Hz falls below the dial and is
lost, so 110A at 1800 Hz loses its upper part: preambles are found, the mode is not.
A sideband error at the radio fits the 2120 Hz dial move on a DIG/USB change. The 20 Hz between
2120 and 2140 is inside the CAT's 10 Hz reading plus the two radios' frequency error (inference).
USER-U with 039 and 036 at 0 predicts USB with the carrier at the dial and no display move, which
fits none of this. An LSB DIG mode with a fixed offset near 2.1 kHz fits all of it. The 2125 Hz
mark of AFSK RTTY practice would make it RTTY-L, the default, as if 038 had not been saved; that
is inference, since the manual gives no offset for RTTY-L, and PSK31-L is not ruled out.

**The 100-1000 Hz band, inference from the same reading:** the bursts span about 270-3300 Hz at
-20 dB. The capture, divided by the burst's own spectrum and mirrored back, gives the radio's
transmit response in that mode: flat from 1300 to 2000 Hz audio, -3 dB near 1200 Hz, -10 dB near
1000 Hz, -20 dB near 900 Hz, under -35 dB at 800 Hz. So audio from about 1100 to 2140 Hz lands at
0-1000 Hz. That low edge is about 700 Hz above the SSB response's, as a filter passband moved up
by the mode's BFO offset would be. The upper edge falls below the dial and cannot be seen.

**Alternatives, with the evidence for and against each:**
- **Radio DIG mode or offset** (the reading above). For: the image line, the mirrored decode, the
  control, the 2120 Hz CAT dial move. Against: the menus were reported as USER-U, 0, 0.
- **PKT mode.** Against: PKT is 1200/9600 bps FM ([OM] p.39 (PDF 41)), not an SSB mode, and CAT
  read DIG (0A) back before each key.
- **SCU-17 or CODEC audio path.** A wrong sample rate scales frequencies (48 kHz played at 44.1 kHz
  moves 1500 Hz to 1378 Hz); it cannot mirror them or make the 3640 Hz image. Against.
- **ALC.** Overdrive adds distortion and splatter; it moves no frequency. The tone is one clean
  line. Against. The ±120 Hz sidebands are a separate small effect, source not known.
- **Receiver side (the RSP2 and the engine's dial).** A USB receiver on a wrong dial shifts; it
  does not mirror. Only an LSB receiver with its dial 2140 Hz high would give this capture, and
  nothing points to that. Another session reported the RSP2 decoding an on-air 150L earlier that
  day (not verified here). Against, not excluded until a USB transmission is captured correctly.

**Next dummy-load run, ranked.** Each costs one booked window, and each says what it would show.
1. **Read menu 038 on the front panel before keying**, then switch the MODE key between USB and
   DIG and watch the display. If 038 reads anything but USER-U, or the display jumps about 2.1
   kHz, the radio is the cause: set USER-U, save with [F] held one second (p.38 (PDF 40)), read it
   back, and check that the jump is gone. Then key the 1500 Hz tone, as in step 10. **Pass: the
   tone at 1500 Hz in the capture, and no line at 640 or 3640 Hz.** Then 600S, step 13. Nothing
   transmits until the tone step.
2. **If 038 already reads USER-U and the display still jumps:** check 039 and 036 read 0 as shown,
   then key the tone in DIG again. A tone at 1500 Hz + 039's value says the USER offset works; a
   tone still at 640 Hz says DIG is not running USER-U, whatever the menu shows.
3. **gale-key in USB (`mode = USB`), tone only.** It shows whether the receiver is right: a tone
   at 1500 Hz clears the receiver and the CODEC path. Whether the DATA jack's audio is transmitted
   in USB at all is NOT DETERMINABLE from the manual, which describes the DATA jack for DIG and PKT
   only (p.21 (PDF 23), p.38-39 (PDF 40-41)); no tone in the capture says it is not.
4. **038 PSK31-U, tone only**, if USER-U will not take. USB injection by the manual (p.58 (PDF 60));
   its offset is not in the manual, and the tone's position in the capture measures it.

#### Run 2, 2026-11-24

Setting 1 above, measured. Alex set menu 038 to USER-U and saved it with [F] held one second.

| | Measured |
|---|---|
| CAT, a DIG to USB change at the channel | the dial moves **0 Hz** (2120 Hz on the first run) |
| Tone, 1500 Hz | at **1510 Hz** in the RSP2 capture, 16.9 dB over the floor (the scanner owner's measurement) |
| 600S | decoded from the RSP2 capture by `tools/m110a_check.py`: **37 bytes, exact** |
| 1200S | decoded the same way: **38 bytes, exact** |
| 2400S | not captured: the capture ended at the window release while munin's engine was behind real time |

So with 038 saved as USER-U the radio transmits USB with its carrier at the dial, and the 110A
bursts pass at 600S and 1200S. A USB transmission captured correctly also clears the receiver
side. The first run's cause, read from this, is 038 not being USER-U on that run (inference: what
it was set to then was not read). 2400S, and the transmit response's effect on it (section 4),
are still to be measured.

#### 2400S passband analysis (runs 2-5)

Runs 3, 4 and 5 keyed 2400S into the dummy load and captured it. Run 2 keyed 2400S, but the
capture had closed before that burst. In every captured 2400S burst a preamble was found, but the
quality was 5.8-6.1 dB against the 7.75 dB the mode needs, with the same wrong bytes on
independent bursts (PROGRESS.md, 2026-11-24, runs 3 and 4).

Runs 2-4 transmitted through the FT-897D's stock ceramic TX filter (CFIL). Run 5:
- keyed 2026-11-24 00:49-00:50Z from munin into the dummy load (`tx-6a/keylog.jsonl` in the
  private store);
- Collins 2.8 kHz TX filter, 5 W, menu 038 USER-U and the TOT set, as Alex confirmed in the
  question dialog of `ymir-ale-terminal-coordinator-1124-0045`;
- the same WAVs as runs 3 and 4: the run 4 -10 dBFS 2400S WAV twice, then the run 3 600S and 1200S
  WAVs;
- its decode results are `tyr-ale-orchestrator-1123-ad42`'s report on `m110a_rx` a971177. PROGRESS.md
  does not record run 5 yet.

This section measures the path from the WAV gale-key played to the RSP2 capture. Captures are
named by run and burst only.

**Method.**
- Each keyed WAV is aligned with its capture by a search over carrier offset and lag.
- A two-sided complex least-squares FIR (97 taps, ±6 ms) is fitted from the played audio to the
  captured audio, with a slow complex gain (80 ms) for the receiver AGC and residual carrier phase.
- That gives H(f), the group delay, and a residual: whatever no linear filter explains.
- Checked on a synthetic: the measured H plus real off-key noise gives a fit SDR of 23.5 dB, and
  with no noise 61.9 dB. So the residuals below belong to the radio path, not to the method.
- The capture format is 8 kHz 16-bit mono USB audio from `ale-scan`'s channel cutter:
  `src/channelizer.h:5-10`, `src/data_capture.h:3-8`.

**The receive chain is flat, so the shape below is on the transmit side.**
- `ale-scan` filters with a linear-phase FIR, flat from 300 to 3300 Hz audio
  (`src/channelizer.h:186-192`, `SB_PASS_HZ`, `SB_STOP_HZ`).
- Its filters are real-coefficient low-passes at baseband, with the channel's 1800 Hz audio centre
  at 0 Hz (`src/channelizer.h:5-10`, 68-87). Their response is symmetric about that centre. So they
  cannot make a one-sided edge: an upper edge near 2.3 kHz would need a matching lower edge near
  1.3 kHz, and the passband shows none.
- The receive chain is not linear in every respect. Its AGC attacks in 50 ms and releases in 2 s,
  and it clips to int16 (`src/channelizer.h:278-296`). The AGC is the roughly 8 dB ramp at every
  key-up and the deep floor right after each key. The clip is what the -22 dBFS key hit (below).
- Measured: the quiet-channel noise spectrum is flat within about ±1 dB from 200 to 3300 Hz on the
  6a channel and on both neighbouring channels.
- Tyr's worker reports the cutter flat within ±0.4 dB from 400 to 3100 Hz, which agrees.

**Transfer function, played WAV to capture.** Measured on 14 bursts (runs 2-5; 600S, 1200S and
2400S). Magnitude is relative to 1800 Hz. Group delay is relative to 1800 Hz.

| Audio Hz | 300 | 400-2100 | 2400 | 2600 | 2700 | 2800 | 2900-3100 |
|---|---|---|---|---|---|---|---|
| Magnitude, CFIL path (runs 2-4) | -2 to -8 dB, low coherence | -2.1 to +2.0 dB | -3.7 to -4.1 dB | -8.1 to -8.9 dB | -14.4 to -15.1 dB | -23.5 to -27.4 dB | -30 to -40 dB |
| Magnitude, Collins path (run 5) | -3 to -4 dB, low coherence | within ±1.8 dB | -3.7 to -4.0 dB | -8.2 to -8.8 dB | -14.3 to -14.6 dB | -24.5 to -24.9 dB | -32 to -40 dB |
| Group delay, both paths | +1.2 to +2.7 ms | -0.8 to +1.1 ms, mostly within ±0.4 ms | +0.4 to +0.6 ms | +0.6 to +1.2 ms | +1.2 to +1.6 ms | edge: unreliable | noise |

Edge crossings, 13 bursts (the -22 dBFS key is left out; see below):
- The -3 dB point is about 2.3 kHz audio. Its exact value depends on the estimator:
  - 2274-2292 Hz relative to the 600-2100 Hz passband mean;
  - 2325-2356 Hz relative to 1800 Hz;
  - 2301-2326 Hz in the adversarial review's estimate.
- Relative to 1800 Hz: -6 dB at 2512-2535 Hz, -15 dB at 2698-2708 Hz, -27 dB at 2798-2829 Hz.
- The 300 Hz column has low coherence: little of the 110A signal sits there, and single bursts
  read anywhere from -2 to -8 dB.

- A ripple of about ±0.7 dB with a period near 400 Hz runs through the passband on every burst,
  on both paths.
- 600S, 1200S and 2400S give the same response, as they must: every 110A serial-tone mode is
  8PSK at 2400 symbols/s.

**The shape fits a narrow multi-pole filter, but not the one that was switched.** Inference:
- The upper skirt falls from -4 dB to -25 dB in about 400 Hz, and the group delay rises toward the
  edge. That is how a narrow ceramic or crystal ladder behaves.
- The -6 dB point is about 100 Hz below the manual's SSB TX response of 400-2600 Hz at -6 dB
  ([OM] p.2 (PDF 4)).
- But run 5, through the Collins 2.8 kHz filter, gives the same response within 0.5 dB at every
  point, ripple included. So the filter that was switched does not set this shape.
- Either the switch does not reach the DIG transmit path, or the edge is in a stage ahead of the
  IF filter: the SCU-17, the DATA-jack audio path, or the modulator.
- Which of these it is: NOT DETERMINABLE from the captures. A tone sweep keyed through each filter
  setting would answer it; so would the FT-897D service manual's TX audio path.

**What it does to the 110A symbols.** Raised cosine (α = 0.35 at both ends: modem a971177
`api/modem_tx.cpp:222`, `src/m110a/brain_decoder.h:43`) times the measured H,
sampled at the symbol rate at the timing phase with the largest main tap:

| | cursor -1 | main | +1 | +2 | +3 | ISI power, pre / post |
|---|---|---|---|---|---|---|
| All 14 bursts, runs 2-5, both paths | 0.377-0.389, at about 61° | 1 | 0.17-0.20 | 0.22-0.23 | 0.10-0.11 | -8.1 to -8.5 dB / -9.7 to -10.3 dB |

The edge produces a strong pre-cursor: about 0.38 of the main tap, one symbol early.

**What is not linear.** The residual after the linear fit is 12.7-15.8 dB below the signal
(SDR).
- That is about 10 dB worse than the off-key noise (S/N about 25 dB at -10 dBFS), so it is a real
  excess error.
- Removing the noise, signal over excess is 15.6-15.8 dB across 300-2700 Hz at -10 dBFS and
  17.5 dB at -16 dBFS. By band it is 8.4 dB at 300-800 Hz, 16.5 dB at 800-1600 Hz and 23-25 dB at
  1600-2400 Hz.
- It scales with the signal: it hardly changes with drive. It is stationary across each burst. It
  is broadband, with no carrier line and no mains comb.
- It is absent on the 1500 Hz tone. The tone's off-tone floor is no higher keyed than after the
  key.

Each of these explains under 1 dB of it, so each is excluded:
- odd-order PA terms (m|m|², m|m|⁴, 1 ms memory): 0.05-0.12 dB;
- second-order audio products: 0.5-0.9 dB;
- envelope-driven gain (0.5-20 ms): 0.03-0.14 dB;
- peak clipping (no capture sample near full scale): 0.1 dB or less;
- image or IQ imbalance: 0 dB;
- longer linear memory (to ±25 ms): 0.3-0.7 dB;
- any delayed (±0.3 s) or frequency-shifted (±4 kHz) copy: under 1 % of its power;
- sample-clock error: SDR peaks at 0 ppm.

The tone shows 1.2 % AM, ±120 Hz spurs at -33.5 dBc (inference: mains ripple), harmonics below
-60 dBc, phase noise under 1° rms in 0.5-110 Hz, and an offset of +9.9 Hz. None of that limits a
decode at 6 dB. Its source is NOT DETERMINABLE from the captures. A local recording of the
transmit audio, or a multi-tone keyed test, would place it.

**Offset and clock.** Carrier offset +9.90 to +10.19 Hz on every burst of runs 2-5, and clock error 0 ppm
on a 20 ppm grid (one burst +20 ppm). The offset is constant and harmless. `m110a_rx` searches ±87 Hz
(modem a971177 `m110a_rx/main.cpp:7`). 600S and 1200S decode exact with it, and so does every
2400S burst in the pre-equaliser test below, with the offset left in. Neither offset nor clock
explains the repeatable errors. The errors repeat because the channel and the receiver are both
fixed, so the same symbols fall to the same uncancelled pre-cursor.

**Why 2400S fails while 600S and 1200S pass.**
- All three modes see the same symbol channel, and all three decode at about 6 dB quality: 600S
  at 6.1-6.6 dB and 1200S at 6.1-6.4 dB.
- Quality is the DFE's probe SNR (modem a971177 `api/modem_rx.cpp:362-382`).
- Only the threshold differs: 2.75 dB for 600, 5.0 dB for 1200S, 7.75 dB for 2400S
  (a971177 `api/modem_rx.cpp:738-747`; the 7.75 dB default is line 747). So the channel is not 2400S-specific. 2400S is simply the only
  mode whose threshold sits above it.

**The receiver's feed-forward is causal only.** Read at modem a971177, the installed receiver
(`~/.local/lib/greybeard-ale/rx-sched/BUILD.json`: modem a971177). 8839b43, the local modem
checkout, is an ancestor of a971177 and reads the same:
- `api/modem_rx.cpp:1180-1181` builds the 110A DFE with `ff_taps = 11`, `fb_taps = 5` (8839b43
  lines 1078-1079).
- In `src/equalizer/dfe.h:93-107`, tap i reads delay `center - i` from an 11-slot circular
  buffer of past inputs only. So the five taps meant to look ahead read delays 10 to 6 instead.
- `train` and `equalize` (`dfe.h:149-176`) score each output against the current symbol, with no
  decision delay. The feed-forward spans the current symbol and 10 past ones. It cannot cancel a
  pre-cursor.
- Training: two passes of 32-symbol chunks over the first 288 preamble symbols
  (`api/modem_rx.cpp:1221-1233`). Each later frame equalises its data first, then trains on that
  frame's probes (`api/modem_rx.cpp:1272-1281`). The LMS steps are μ 0.005 (FF) and 0.002 (FB).
- The comment at `dfe.h:42`, "Center tap + 5 on each side", does not match the indexing.
- These file:line references are at a971177 unless marked.

**Decodes and bounds.** Every decode scores byte errors against the keyed WAV's own decode. Two
binaries were used:
- **B1:** `~/.local/lib/greybeard-ale/m110a-build`, built from the local 8839b43 checkout on
  2026-11-23 at 23:21Z. It is not the installed receiver.
- **B2:** the installed receiver, `~/.local/lib/greybeard-ale/rx-sched/bin/m110a_rx`, modem
  a971177.

8839b43 is an ancestor of a971177. On runs 3 and 4, B1 and B2 give the same quality and the same
wrong bytes. Run 5's capture audio was no longer in the captures directory for the B2 re-run.

| Case | Binary | Quality | Result |
|---|---|---|---|
| Real 2400S captures, runs 3-5 | B1; B2 on runs 3-4 | 5.8-6.1 dB | fail, 4-8 wrong bytes, the same on repeat bursts |
| The same with `--eq` NONE, DFE_RLS, MLSE_L2/L3, TURBO | B1 | 4.2-4.5 dB | fail |
| The same with `--eq` MLSE_ADAPTIVE | B1 | reports 82.5 dB, success=1 | wrong bytes: its quality figure is broken |
| Real 2400S captures through an offline two-sided linear MMSE pre-equaliser from the measured H, then the receiver unchanged | B1 on runs 3-5; B2 on runs 3-4 | **7.9-8.6 dB** | **success, exact, eom=1, on all 7 bursts at -10 and -16 dBFS.** The adversarial review re-ran it on a971177: 7/7 exact at 8.1-8.9 dB |
| Simulation: clean 2400S, flat channel, real noise plus the measured excess | B1, B2 | 13.1 dB | success |
| Simulation: clean 2400S through the measured H, the same impairments | B1 7.0, B2 6.9 dB | | fail |
| Simulation: measured H only, no noise | B1 7.8, B2 7.7-7.8 dB | | at the threshold |
| Simulation: 6 dB-capped TX pre-emphasis, then H, the same impairments | B1 8.1-8.2, B2 8.0 dB | | success; approximate, see fix 4 |

The pre-equaliser is E = conj(H) / (|H|² + 1/SNR), with SNR 15.5 dB and H the fitted response of
run 4's first -10 dBFS key. It is a 129-tap linear-phase audio FIR. The script is
`.tmp/an/preeq.py` in this branch's worktree: scratch, git-ignored, not committed. It reads the
private store.

Finite-length MMSE-DFE bound on the measured symbol channel:

| Structure | Noise only, S/N 25 dB | With the measured excess (13-15.5 dB) |
|---|---|---|
| Causal FF 0..10 + 5 FB (installed) | 16.4-16.8 dB | 8.7-10.1 dB |
| Two-sided FF -5..+5 + 5 FB | 22.8-22.9 dB | 11.4-13.8 dB |
| Two-sided FF -10..+10 + 5 FB | 23.1 dB | 11.5-13.9 dB |

- The installed LMS DFE gets about 6 dB against its bound of 8.7-10.1 dB. Inference: it loses
  3-4 dB to adaptation (μ 0.005 and the training above). A well-adapted causal DFE could clear
  7.75 dB on this channel.
- Tyr's worker reports that two-sided taps (-5..+5) decode every 2400S burst of runs 3-5 exact at
  11.4-11.7 dB. That sits inside the two-sided bound. Its binary was not run here.
- My own emulation of their change, feeding the stock DFE input 5 symbols ahead, raised quality
  by only 0.7-0.9 dB and misaligned the output. It is not a faithful reproduction of their change,
  and it proves nothing either way.

**Checked against Tyr's worker's interim findings.**

| Claim | Theirs | Measured here | Verdict |
|---|---|---|---|
| Cutter flat | ±0.4 dB, 400-3100 Hz | ±0.5 dB, 200-3300 Hz, from the noise spectrum; the code agrees | agree |
| Band edge | -3 dB at 2300, -15 at 2700, -27 at 2800 Hz | -3 dB at 2274-2292 Hz relative to the passband mean (2325-2356 Hz relative to 1800 Hz); -15 dB at 2698-2708 Hz; -27 dB at 2798-2829 Hz | agree |
| Group delay | +0.75 to 1.8 ms at 2200-2600 Hz | relative to 1800 Hz: +0.12 to +0.41 ms at 2200 Hz, +0.36 to +0.60 at 2400 Hz, +0.59 to +1.20 at 2600 Hz; relative to the 1000-2000 Hz minimum: +0.45 to +0.71, +0.68 to +0.99, +1.0 to +1.56 ms | partly disagree: the same rising shape, but lower here at 2200 Hz (at most 0.71 ms against their 0.75) and at 2600 Hz (at most 1.56 against their 1.8); their reference point is not stated |
| Pre-cursor echo | about 0.40 | 0.377-0.389 of the main tap, symbol-spaced, at about 61° | agree |
| Same channel, runs 4 and 5 | yes | within 0.5 dB, ripple included | agree |
| No nonlinearity | none | no low-order or clipping nonlinearity; but a signal-proportional excess error 15.6-17.5 dB below the signal, weighted to the low band | partly disagree: the excess is real and caps a two-sided DFE at 11.4-13.8 dB instead of about 23 dB |
| Phase noise | a few degrees | 5° rms total on the tone, under 1° in 0.5-110 Hz | agree |
| Offset | +10 Hz | +9.90 to +10.19 Hz on every burst; clock 0 ppm | agree |
| Root cause: causal-only FF | yes | inference, in two parts: the causal-only structure (the source reads that way; bound 8.7-10.1 dB against 11.4-13.8 dB two-sided), and the adaptation shortfall (6 dB delivered against the causal bound). The pre-equaliser shows that two-sided processing of the linear channel fixes the decode; it does not separate the two parts | partly agree: the structure is one cause, the adaptation the other |

**The -22 dBFS key (run 4, last key).** It fails on every receiver, eom=0. It is not the low drive.
- At 1.14 s into the burst's 1.33 s of audio, before the EOM and 0.5 s before key-down, all three
  channels the RSP2 was feeding rose in the same 10 ms block.
  - The two neighbouring channels rose 17 dB over their floor.
  - The 6a channel reached int16 full scale. Tyr's worker reports 0.0 dBFS at the RSP2.
- Energy at the same instant on separate channels is wideband RF at the receiver, not our audio.
- After it, `ale-scan`'s AGC cut its gain by about 20 dB. The burst's tail fell 20 dB, and the
  floor sat about 25 dB low for seconds. So the tail and the EOM are lost.
- Its source (a transmitter transient, receiver overload or an outside impulse) is NOT
  DETERMINABLE from the captures.
- The decode figures above for this key, including the earlier 2.2 dB, measure that event, not
  the channel.

**Fixes, ranked.** Simulated or bounded gains as above.
1. **A two-sided feed-forward in the modem's 110A DFE**, at least -5..+5 symbols with a matching
   decision delay.
   - Bound +2.7 to +3.7 dB over the causal structure at the measured impairments, with the bound at
     11.4-13.8 dB.
   - Tyr's worker reports 11.4-11.7 dB measured.
   - The offline pre-equaliser shows that two-sided processing of the linear channel fixes the
     decode on real captures.
   - Inference: this is one of two causes (see 2).
   - This belongs to the modem repo. It was not edited here.
2. **Better DFE adaptation** (training length, step size or RLS). The installed DFE runs 3-4 dB
   under its own causal bound, which alone would clear 7.75 dB.
   - Inference: this is the second cause.
   - The pre-equaliser test does not separate it from 1. A decode with better adaptation and the
     taps unchanged would.
3. **Run 5 through the Collins 2.8 kHz filter** was proposed and has already been run. It changed
   nothing measurable: 2400S 5.9 dB, the same response, the same errors. A 2.8 kHz IF filter alone
   does not clear 7.75 dB, because the edge that matters is not set by the filter that was
   switched. Dropped.
4. **TX pre-emphasis in gale-tx.** All figures are approximate.
   - **Decode simulation, causal receiver.** A 6 dB-capped inverse of the measured roll-off lifts
     the simulated 2400S from 7.0 to 8.0-8.2 dB. But that simulation scales the received audio to
     the measured burst level, so it ignores the received-power loss. Treat it as an upper bound.
   - **MMSE bound, two-sided DFE.** About +0.4 to +0.5 dB at a 3-6 dB cap, and negative beyond a
     10 dB cap. Normalisation: equal TX power over the occupied band, weighted by the raised-cosine
     spectrum. The off-key noise is held fixed. The excess error is held at a fixed ratio to the
     signal. In that model received power falls 1.0-2.0 dB at a 3-6 dB cap and up to 9.6 dB at a
     20 dB cap.
   - **The adversarial review's model:** +0.26 to +0.38 dB, with a received-power drop of 0.8-6.1 dB.
   - It also ties gale-tx to one radio's response. Ranked last; drop it once the receiver is fixed.
5. **FT-897D menu settings.** The manual describes no TX equaliser for the DIG mode. 039 DIG
   SHIFT moves the carrier against the filter ([OM] p.39 (PDF 41), "BFO offset"). Inference: a
   negative shift would move the 110A band down, away from the upper edge. The effect of a
   negative 039 on this edge was not measured, and whether it moves an audio-stage edge is NOT
   DETERMINABLE from the captures.

**Not established here.**
- Which stage sets the edge, given that the switched IF filter does not.
- Where the signal-proportional excess error arises.
- The source of the wideband event in the -22 dBFS key.
- The decode quality of a two-sided DFE run here: Tyr's worker's figures are reported, not
  reproduced.
- How much of the shortfall is structure and how much is adaptation (fixes 1 and 2).

#### Run 6, 2026-11-24

- The 2400S WAVs written by gale-tx at `--level-dbfs -10` decoded exact at 11.7 dB. Runs 2-5 had
  already decoded 600S and 1200S exact at -10 dBFS.
- The 2400S WAV written by gale-term's Send screen used gale-tx's default level: peak -6.0 dBFS,
  rms -13.9 dBFS. It was keyed through Send then `k`, and arrived 8 dB weaker at the receiver,
  with the same spectrum, at SNR 3.8 dB. It failed.
- Inference, not established: at -6 dBFS the SCU-17/FT-897D audio path or the ALC folds the power
  back.
- gale-term's Send screen and Voice view now ask gale-tx for -10 dBFS peak
  (`gale_ctl.SEND_LEVEL_DBFS`, `docs/gale-term.md`, Send). gale-tx's own default stays -6 dBFS.

## Not established

- The PTT bit's polarity in the Read TX Status reply ([OM] p.65 (PDF 67) gives none). gale-key does not use it.
- Whether the CT-62 does anything with RTS from the SCU-17's CAT port. RTS and DTR pulse at every
  open (section 3). Step 8 checks it.
- Which stage sets the DIG transmit upper edge. It is measured at -3 dB near 2.3 kHz audio, and
  it is the same through CFIL and the Collins filter (section 7, *2400S passband analysis*). So
  the switched IF filter does not set it. The first run's low edge near 1200 Hz was in the wrong
  mode (section 7, *First run, 2026-11-23*).
- Which DIG MODE (menu 038) the radio was in on the first run. CAT cannot read it: Read
  Frequency & Mode reports every DIG submode as 0A ([OM] p.65 (PDF 67), Note 5).
- Whether the FT-897D transmits on the chosen frequency at all. That depends on the radio's
  transmit range, which CAT cannot read. gale-key checks only that the frequency reads back.

## References

[1] Yaesu Musen Co., Ltd., *FT-897D Operating Manual*, EH012M105. Cited by the printed page
number in each page's footer; the PDF page is given beside it (printed page N is PDF page N+2). [Online]. Available: https://www.yaesu.com/Files/4CB893D7-1018-01AF-FA97E9E9AD48B50C/FT-897D_OM_ENG_EH012M105.pdf

[2] Yaesu Musen Co., Ltd., *SCU-17 USB Interface Unit Instruction Manual*, EAK21X701. [Online]. Available: https://www.yaesu.com/Files/4CB893D7-1018-01AF-FA97E9E9AD48B50C/SCU-17_OM_ENG_JPN_EAK21X701.pdf

[3] Yaesu Musen Co., Ltd., *Virtual COM Port Driver Installation Manual* (FT-897D / SCU-17), 1909-C. [Online]. Available: https://www.yaesu.com/Files/BB2B47AE-1018-01AF-FAE48FDCB1919193/USB_Driver_Installation_Manual_ENG_1909-C.pdf

[4] LDG Electronics, *AT-100ProII Automatic Antenna Tuner Operations Manual*, Rev. C. [Online]. Available: https://irp.cdn-website.com/4d6cc687/files/uploaded/AT-100ProII_Manual_Rev_C_24.pdf

[5] The Linux kernel developers, `drivers/tty/tty_port.c` (`tty_port_block_til_ready`, `tty_port_raise_dtr_rts`), GPL-2.0, https://github.com/torvalds/linux

[6] The Linux kernel developers, `drivers/usb/serial/cp210x.c` (`cp210x_dtr_rts`), GPL-2.0, https://github.com/torvalds/linux

[7] C. Liechti, *pyserial* 3.5, `serial/serialposix.py` (`Serial.open`: `_update_dtr_state`, `_update_rts_state` after `open(2)`), BSD-3-Clause, https://github.com/pyserial/pyserial

[8] A. Pennington, *PC-ALE-PAL*, `src/radios/yaesu_cat.cpp`, MIT, in this repo at `sources/alex/PC-ALE-PAL/`.

[9] Hamlib project, *Hamlib*, `rigs/yaesu/ft897.c` and `rigs/yaesu/ft817.c`, LGPL-2.1-or-later, https://github.com/Hamlib/Hamlib
