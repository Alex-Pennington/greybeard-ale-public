# Appendix A transmit (appa-tx)

**Layer:** Physical (the data modem's transmit side). ARQ traffic goes through the MIL-STD-188-110D
Appendix A modem in both directions [1]. Receive already did: `m110_lan` behind Appendix A feeds
live-110a (`docs/live-110a.md`). This is transmit. The 5066 node goes behind the station controller,
and the controller's burst builder becomes this transmitter (ROADMAP stage 4). gale-rx is its only
client, its Appendix A DTE.

## The path

| Step | Program | What happens | Source |
|---|---|---|---|
| 1 | gale-rx | Each transmission of the 5066 node that its gate passes goes to `build_burst(updu, wav, conf)` (`s5066-air = radio`). A send without ARQ still goes through `build_burst_110a`, gale-rx's `BURST_BUILDER` | `tools/arq_ctl.py` `RadioAir`; `tools/appa_tx.py` `build_burst` |
| 2 | `AppaTx`, the DTE | One transmission on a TCP connection of its own to 127.0.0.1:`appa-tx` (A.5.1): CONNECT and CONNECT ACK, version 12, both ways, and the probe answered (A.5.1.2.1). Transmit Setup must give the mode's rate and blocking factor (600S: 600, 360), and Tx Status must be FLUSHED, or it refuses. Then TRANSMIT_ARM; on QUEUES ARMED the data as Data Transfer packets, FIRST AND LAST for up to 4072 bytes, else FIRST ONLY, CONTINUATION and LAST, each with its own 12-byte packet ID (A.5.1.1.5); TRANSMIT_START every 0.5 s until STARTED (A.5.1.2.5 step 7); then FLUSHED (step 13). A Tx_Data_NAK, an ERROR, a close, a missing FLUSHED within the timeout (60 s by default) or no audio refuses the send with the reason | `tools/appa_tx.py` `AppaTx.send` |
| 3 | `m110_lan`, transmit-only | 110A by `ModemTX`, EOM and flush on, as `m110a_tx_file` sends them. 0.2 s of silence before and after. The transmission's audio, mono 16-bit 48 kHz, written to the spool whole and then renamed, before FLUSHED | `third_party/m110-modem/m110_lan/main.cpp` `tx_loop`, `write_audio`; `appa_tx.modem_argv` |
| 4 | `AppaTx` | The spool's audio scaled to gale-tx's level (below, "Level") and written to gale-rx's `wav`, whole and then renamed. It returns the WAV's path, sha256, length, the time it was ready, the byte count, rate, blocking factor and mode | `AppaTx._send` |
| 5 | gale-rx, then the PTT owner | As for every send: gale-rx orders gale-key with `wav_sha256` on Gangleri, or draws-send on Har's Pi, under the radio's claim. The air start and end times come from gale-key and the Pi | `docs/station-controller.md` |

Nothing in appa-tx keys, orders a key, opens a sound device or talks CAT. The one PTT owner per
station keys the WAV.

## The interface gale-rx calls

```python
import appa_tx
t = appa_tx.build_burst(updu, wav, conf)    # conf: appa-tx, appa-tx-spool, waveform-mode[, appa-tx-timeout-s]
# or
tx = appa_tx.AppaTx(3400, spool, mode="600S")
t = tx.send(updu, wav, timeout_s=60)
t.wav, t.sha256, t.seconds, t.ready_utc, t.ready_mono, t.nbytes, t.rate, t.bf, t.mode
# raises appa_tx.AppaTxError(reason sentence): the send is refused, nothing was handed over
```

| gale-rx.conf key | Meaning |
|---|---|
| `appa-tx` | The transmitter's Appendix A TCP data socket. `127.0.0.1:PORT` only; anything else is refused. Default `127.0.0.1:3400`, the units' port |
| `appa-tx-spool` | The transmitter's `--tx-out` file, the one the unit names. `--fresh` sets it (`deploy/stations/*.map`, the key lines), with `s5066-node` and `s5066-air = radio` |
| `waveform-mode` | Must be the transmitter's mode: `600S` |
| `appa-tx-timeout-s` | One transmission's limit, connection to hand-over. Default 60 |

`t.seconds` is the WAV's frames over 48000, as `radio_head.wav_seconds` reads it. `t.ready_utc` and
`t.ready_mono` are the DTE's clocks once the WAV is in place.

## The transmitter

`appa_tx.py serve --modem PATH/m110_lan --port P --spool FILE` execs `m110_lan` with
`appa_tx.modem_argv`: `--mode 600S --bind 127.0.0.1 --port P --rci-port P+1 --udp-port P+2
--tx-out FILE --tx-format wav --tx-lead 0.2 --tx-tail 0.2`, and no `--rx-in`. The units are
`scripts/units/gale-appa-tx.service` (Har) and `scripts/units/gale-appa-tx-ft897d.service`
(Gangleri), port 3400. live-110a's receiver uses 3300.

**Waveform:** 600S only, matching receive today. `m110_lan` takes any 110A mode on `--mode`, but only
600S is built into `AppaTx.MODES` and gated.

## Measured against gale-tx

The same 200 random bytes at 600S, through gale-tx (`m110a_tx_file`, gale-rx's arguments, so its
defaults) and through `m110_lan` with its own defaults. gale-tx's 8 kHz WAV is also shown resampled
to 48 kHz by `gale_key.to_out_rate`, as gale-key plays it. Peak and RMS are over the signal, from its
first to its last non-zero sample.

| Burst | Lead | Tail | Signal | Peak | RMS | Peak over RMS |
|---|---|---|---|---|---|---|
| gale-tx, 8 kHz | 0.200 s | 0.200 s | 3.730 s | -6.00 dBFS | -12.27 dBFS | 6.27 dB |
| gale-tx as gale-key plays it, 48 kHz | 0.199 s | 0.200 s | 3.731 s | -6.00 dBFS | -12.45 dBFS | 6.45 dB |
| `m110_lan` defaults, 48 kHz | 0.500 s | 1.000 s | 3.605 s | -6.99 dBFS | -13.41 dBFS | 6.41 dB |

- **Lead and tail.** Set to gale-tx's, 0.2 s each, on the units (`TX_LEAD_S`, `TX_TAIL_S`). The gate
  checks both on every WAV, to 10 ms.
- **Level.** `m110_lan` scales its audio to 7000/32768 RMS and has no option to change it. So
  `AppaTx` scales the spool's audio after FLUSHED, before the hand-off, to gale-tx's rule: the peak
  at -6 dBFS (`PEAK_DBFS`). The peak-over-RMS of the two differs by 0.04 dB, so the RMS into the
  radio matches gale-tx's to about 0.04 dB as well. Before scaling, `m110_lan` was 0.96 dB under it.
  The gate checks the peak on every WAV.
- **Signal length.** `m110_lan`'s signal is 0.125 s shorter (300 symbols at 2400 Bd): it builds with
  `include_leading_symbols = false`, `m110a_tx_file` with the default, true. Both decode. Left as it
  is.

## Departures from Appendix A as written

- **A. FLUSHED means the audio is written, not that it was on the air.** In Figure A-9, FLUSHED ends
  the transmission. `m110_lan` runs no radio and is not real time: it writes the transmission's audio
  and then reports FLUSHED, with FIFO Critical Milliseconds and Critical Bytes 0 [2]. gale-rx takes
  the on-air start and end from gale-key and the Pi, never from FLUSHED.
- **B. The audio leaves outside the interface.** Appendix A has no field for the audio, its length or
  the time it was ready. The hand-off is the spool file, and `AppaTx` reports the length and the
  ready time in its return value, not on the wire.
- **C. Two modem processes per radio.** Receive is an `m110_lan` with `--rx-in` under live-110a, which
  is its DTE. Transmit is this transmit-only `m110_lan`, whose DTE is gale-rx. Appendix A has one DTE
  per modem (A.4.1), with one modem carrying both directions, and half duplex (A.5.1.2.7) holds an
  armed transmitter while the receiver has carrier. Here the transmit modem cannot see the receive
  carrier. gale-rx's busy and HOLD path does the job A.5.1.2.7's hold would (the coordinator's
  ruling, 2026-12-01; not checked against gale-rx's code here). Reason: receive was built first, with
  live-110a as its DTE, and making gale-rx the DTE of that modem as well is a larger change. One DTE
  for both directions is a later item.
- **D. One connection per transmission.** Nothing in A.5.1 requires the DTE to hold the connection,
  and `m110_lan` takes one DTE at a time (A.4.1).
- **E. The mode is fixed when `m110_lan` starts.** Appendix A gives the DTE no way to choose the
  waveform (A.5.1.2.1: "user configured"). The unit's `--mode` and gale-rx's `waveform-mode` must
  agree. `AppaTx` reads Transmit Setup and refuses a send when its rate and blocking factor are not
  the mode's.

## Not checked here

- **The EOM pattern in the data.** gale-tx refuses a payload that holds the 110A EOM bit pattern,
  because the receiver ends the message there. `m110_lan` does not check for it, and neither does
  `AppaTx`. Random data meets the 32-bit pattern about once in 4.3 x 10^9 bit positions. The 5066
  side refuses such a transmission before it reaches `build_burst` (`tools/arq_ctl.py` `eom_at`;
  `docs/station-controller.md`, "The 5066 node", the air; issue #89).

## The gate

`tests/test_appa_tx.py`; the exit code is the result.

- `python3 -I tests/test_appa_tx.py`: the DTE against a fake Appendix A modem. Figure A-9's order;
  FIRST ONLY, CONTINUATION and LAST at 4072 bytes, each with its own packet ID; START repeated every
  0.5 s until STARTED; gale-tx's peak; the spool cleared before ARM; a NACK, a close, no FLUSHED, no
  audio, another mode, a busy transmitter and nothing listening, each refused with its reason;
  `build_burst` from gale-rx.conf's keys; `modem_argv`. In T0 (`tools/agent_walk.py t0`).
- `python3 -I tests/test_appa_tx.py --modem-bin DIR`: the same, and the loopback. The transmitter is
  started as the units start it (`appa_tx.py serve`). Frames of 1, 45, 46, 200, 2048, 4073 and 5000
  seeded random bytes and 300 zeros go through `AppaTx`. Each WAV is read by `gale_key.load_wav` and
  `radio_head.wav_seconds`, and its peak, lead and tail are checked. Then it goes with 2 s of silence
  into the existing receiver as the station runs it: live-110a's `Modem` (`m110_lan --rx-in -
  --rx-fast`) and its `Dte`. Each frame must be exactly one reception, its bytes exactly those sent,
  with no receive audio dropped. A missing `m110_lan` fails the run. In T1 (`tools/agent_walk.py t1`),
  on the modem programs T1 makes or keeps.

Measured, saga, `m110_lan` built Release from this tree: every frame one reception, bytes exact;
5000 bytes made 68.2 s of audio, built in 2.0 s; the whole loopback 24 s.

## References

[1] *Interoperability and Performance Standards for Data Modems*, MIL-STD-188-110D, Appendix A,
U.S. Dept. of Defense: A.4.1, A.5.1.1.5, A.5.1.1.9, A.5.1.2.1, A.5.1.2.5 and Figure A-9, A.5.1.2.7, as
read in `third_party/m110-modem/docs/110d-appa-lan.md`.
[2] greybeard-ale, `third_party/m110-modem/docs/110d-appa-lan.md`, "The modem behind the interface",
Transmit. Repository: greybeard-ale, Alex Pennington, GPL-3.0-or-later, saga
`/opt/repos/greybeard-ale.git`, mirror https://github.com/Alex-Pennington/greybeard-ale.
