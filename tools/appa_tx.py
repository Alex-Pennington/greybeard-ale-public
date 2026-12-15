#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""appa-tx: the station's 110A transmitter, driven through MIL-STD-188-110D Appendix A (Physical layer).

The transmitter is m110_lan run transmit-only (scripts/units/gale-appa-tx.service): 110A behind the
Appendix A TCP data socket (A.5.1), on 127.0.0.1. This module is its DTE. gale-rx, the station
controller, is the only client: build_burst(updu, wav, conf) is the drop-in for gale-rx's
BURST_BUILDER, and AppaTx.send is the call under it. docs/appa-tx.md says how it is wired.

  appa_tx.py serve --modem PATH/m110_lan --port P --spool SPOOL.wav [--mode 600S]
                     the transmitter: execs m110_lan transmit-only with modem_argv() (the unit's ExecStart)
  appa_tx.py send --port P --spool SPOOL.wav --in PAYLOAD.bin --out BURST.wav [--mode 600S]
                     one transmission, its result as one JSON line

One transmission (A.5.1.2.5, Figure A-9), on a connection of its own:
  CONNECT, CONNECT ACK and the probe (A.5.1.2.1); Transmit Setup must name the mode's rate and
  blocking factor; TRANSMIT_ARM; on QUEUES ARMED AND PORT READY the data (FIRST AND LAST, or FIRST
  ONLY, CONTINUATION and LAST, 4072 bytes at most each); TRANSMIT_START every 0.5 s until STARTED;
  then FLUSHED. m110_lan has then written the transmission's audio to its --tx-out file, the spool.
  The spool's audio is scaled to gale-tx's level (PEAK_DBFS) and written to the caller's WAV, which is
  what the PTT owner keys: gale-key on Gangleri, draws-send on Har's Pi, ordered by gale-rx.

FLUSHED here means the audio is written, not that it was on the air (m110_lan runs no radio and is
not real time). Nothing here keys, orders a key, opens an audio device or talks CAT. The on-air times
come from gale-key and the Pi, as for every other send.

The Appendix A codec and the DTE's handshake are live_110a's (tools/live_110a.py), not a copy.
"""

import argparse
import array
import hashlib
import json
import os
import select
import struct
import sys
import threading
import time
import wave

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import live_110a as la  # noqa: E402  (the Appendix A codec and the DTE's handshake)

C_ARM, C_START, C_NAK = 0x01, 0x02, 0x04                       # Table A-II
S_FLUSHED, S_ARMED_NOT_READY, S_ARMED_READY, S_STARTED, S_DRAINING_OK, S_DRAINING_FORCED = 1, 2, 3, 4, 5, 6  # Table A-V
NAK_CAUSE = {0: "TRANSMITTER NOT ARMED", 1: "TRANSMIT UNDERRUN", 2: "MISSING FIRST PACKET", 3: "MULTIPLE FIRST PACKETS"}  # Table A-IV
MAX_DATA = 4072                                                # A.5.1.1.5: data bytes per Data Transfer packet
START_EVERY_S = 0.5                                            # A.5.1.2.5 step 7: START repeated until STARTED
KEEPALIVE_S = 1.0                                              # A.5.1.2.2: a DATA packet before 2 s of quiet
RATE = 48000                                                   # m110_lan's transmit audio: mono s16le, 48 kHz
# gale-tx's level (tools/gale_tx.py, --level-dbfs default): the burst's peak at -6 dBFS. The PTT owners
# play the WAV as it is (gale-key resamples 8 kHz to 48 kHz keeping the peak; draws-txwav with sox),
# so the same peak gives the same drive into the radio. docs/appa-tx.md, "Level", has the measure.
PEAK_DBFS = -6.0
DEFAULT_TIMEOUT_S = 60.0

# 110A rate and blocking factor per mode, as Transmit Setup gives them (A.5.1.1.9; the blocking factor
# is the rate times the interleaver span, 0.6 s short, 4.8 s long: m110_lan blocking_factor()).
MODES = {f"{rate}{interleave}": (rate, rate * span // 10)
         for rate in (75, 150, 300, 600, 1200, 2400)
         for interleave, span in (("S", 6), ("L", 48))}
# Silence before and after the burst: gale-tx's (--lead-ms and --tail-ms defaults, 200 ms each), so the
# key times stay as they are. m110_lan's own defaults are 0.5 s and 1.0 s.
TX_LEAD_S, TX_TAIL_S = 0.2, 0.2


def modem_argv(modem, port, spool, mode="600S"):
    """m110_lan transmit-only: no --rx-in, sockets on 127.0.0.1 only, the audio of each transmission to
    spool (written whole, then renamed). The unit and the loopback gate both start it from this list."""
    if mode not in MODES:
        raise AppaTxError(f"mode {mode}: the transmitter is built for {', '.join(MODES)} only")
    return [modem, "--mode", mode, "--bind", "127.0.0.1", "--port", str(port), "--rci-port", str(port + 1),
            "--udp-port", str(port + 2), "--tx-out", spool, "--tx-format", "wav",
            "--local-tx-mode", "--tx-lead", f"{TX_LEAD_S:g}", "--tx-tail", f"{TX_TAIL_S:g}"]


class AppaTxError(Exception):
    """The transmission was not made; str() is the reason sentence."""


class Transmission:
    """One transmission's audio, as handed to the PTT owner."""

    def __init__(self, wav, sha256, seconds, ready_utc, ready_mono, nbytes, rate, bf, mode):
        self.wav, self.sha256, self.seconds = wav, sha256, seconds
        self.ready_utc, self.ready_mono = ready_utc, ready_mono
        self.nbytes, self.rate, self.bf, self.mode = nbytes, rate, bf, mode

    def as_dict(self):
        return {"wav": self.wav, "sha256": self.sha256, "seconds": self.seconds, "ready_utc": self.ready_utc,
                "bytes": self.nbytes, "rate": self.rate, "bf": self.bf, "mode": self.mode}


def wav_pcm(path):
    """The int16 samples of a mono 16-bit 48 kHz WAV, as an array('h'). Raises AppaTxError."""
    try:
        with wave.open(path, "rb") as w:
            ch, sw, rate, n = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()
            if (ch, sw, rate) != (1, 2, RATE):
                raise AppaTxError(f"the modem wrote {ch} channels, {8 * sw} bit, {rate} Hz; need mono 16-bit {RATE} Hz")
            raw = w.readframes(n)
    except (OSError, EOFError, wave.Error) as e:
        raise AppaTxError(f"the modem's audio could not be read ({type(e).__name__}: {e})")
    x = array.array("h")
    x.frombytes(raw)
    if sys.byteorder != "little":
        x.byteswap()
    return x


def to_peak(x, peak_dbfs=PEAK_DBFS):
    """x scaled so its peak is peak_dbfs, as gale-tx scales its burst (peak 10^(dBFS/20) of 32767)."""
    peak = max((abs(v) for v in x), default=0)
    if peak == 0:
        raise AppaTxError("the modem wrote silence")
    g = 10 ** (peak_dbfs / 20) * 32767 / peak
    return array.array("h", (max(-32768, min(32767, int(round(v * g)))) for v in x))


def write_wav(path, x):
    """x to path as mono 16-bit 48 kHz, whole and then renamed, so a reader never sees half a file."""
    d, name = os.path.split(path)
    tmp = os.path.join(d, "." + name + ".part")
    y = array.array("h", x)
    if sys.byteorder != "little":
        y.byteswap()
    with wave.open(tmp, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(y.tobytes())
    os.replace(tmp, path)


class AppaTx:
    """The DTE of one transmit-only m110_lan. One transmission at a time; each on a connection of its own."""

    def __init__(self, port, spool, mode="600S", host="127.0.0.1", peak_dbfs=PEAK_DBFS, clock=time.monotonic):
        if host != "127.0.0.1":
            raise AppaTxError(f"the transmitter is reached on 127.0.0.1 only, not {host}")
        if mode not in MODES:
            raise AppaTxError(f"mode {mode}: the transmitter is built for {', '.join(MODES)} only")
        self.port, self.spool, self.mode, self.peak_dbfs, self.clock = int(port), spool, mode, peak_dbfs, clock
        self.lock = threading.Lock()
        self.ids = 0
        self.session = os.urandom(4)

    def _pid(self):
        self.ids += 1
        return self.session + struct.pack("!Q", self.ids)           # A.5.1.1.5.2: 12 bytes, unique per packet

    def send(self, updu, wav, timeout_s=DEFAULT_TIMEOUT_S, mode=None, gain_db=0):
        """updu's bytes as one transmission; its audio at wav. Returns a Transmission; raises AppaTxError."""
        if not updu:
            raise AppaTxError("nothing to send: the message is empty")
        if not self.lock.acquire(timeout=timeout_s):
            raise AppaTxError("the transmitter is busy with another transmission")
        try:
            return self._send(bytes(updu), wav, self.clock() + timeout_s, mode, gain_db)
        finally:
            self.lock.release()

    def _send(self, updu, wav, deadline, mode, gain_db):
        expected = mode or self.mode
        if expected not in MODES:
            raise AppaTxError(f"unsupported transmit mode {expected}")
        try:
            os.unlink(self.spool)                                    # never hand over an older transmission's audio
        except FileNotFoundError:
            pass
        except OSError as e:
            raise AppaTxError(f"the transmitter's spool could not be cleared ({type(e).__name__})")
        dte = la.Dte(self.port)
        try:
            try:
                dte.connect()
            except OSError as e:
                raise AppaTxError(f"the transmitter does not answer on 127.0.0.1:{self.port} ({type(e).__name__})")
            st = {"setup": None, "state": None, "started": False}

            def pump(until, what):
                while not until():
                    left = deadline - self.clock()
                    if left <= 0:
                        raise AppaTxError(f"the transmitter timed out waiting for {what}")
                    if self.clock() - dte.t_sent >= KEEPALIVE_S and dte.up:
                        dte.keepalive()
                    r, _, _ = select.select([dte.sock], [], [], min(left, START_EVERY_S / 5))
                    if not r:
                        hook()
                        continue
                    try:
                        got = dte.read()
                    except ConnectionError as e:
                        raise AppaTxError(f"the transmitter closed the connection while waiting for {what} ({e})")
                    except OSError as e:
                        raise AppaTxError(f"the transmitter's socket failed ({type(e).__name__})")
                    for cmd, p in got:
                        if cmd == la.C_TX_SETUP and len(p) == 8:
                            st["setup"] = struct.unpack("!II", p)
                        elif cmd == la.C_TX_STATUS and len(p) >= 1:
                            st["state"] = p[0]
                            if p[0] in (S_STARTED, S_DRAINING_OK, S_DRAINING_FORCED):
                                st["started"] = True     # every status counts: several can come in one read
                        elif cmd == C_NAK and len(p) >= 1:
                            raise AppaTxError(f"the transmitter refused the data: Tx_Data_NAK "
                                              f"{NAK_CAUSE.get(p[0], p[0])}")
                    hook()

            hook = lambda: None  # noqa: E731
            pump(lambda: dte.up and st["setup"] is not None and st["state"] is not None, "the connection")
            if mode is not None:
                while st["setup"] != MODES[expected]:
                    st["setup"] = None
                    # Local control on the loopback DTE, before arming the transmitter.
                    dte.send(la.appa_packet(la.T_DATA, b"\x80" + expected.encode("ascii")))
                    pump(lambda: st["setup"] is not None, "transmit mode confirmation")
                    if st["setup"] != MODES[expected]:
                        if self.clock() >= deadline:
                            raise AppaTxError(f"the modem remained busy while selecting {expected}")
                        time.sleep(0.05)
            if st["setup"] != MODES[expected]:
                raise AppaTxError(f"the transmitter is set for {st['setup'][0]} bps, blocking factor {st['setup'][1]}, "
                                  f"not {expected}")
            if st["state"] != S_FLUSHED:
                raise AppaTxError(f"the transmitter is not idle (Tx state {st['state']})")
            st["state"] = None
            dte.send(la.appa_packet(la.T_DATA, bytes((C_ARM,))))                      # step 1
            pump(lambda: st["state"] in (S_ARMED_READY, S_ARMED_NOT_READY), "QUEUES ARMED")
            chunks = [updu[i:i + MAX_DATA] for i in range(0, len(updu), MAX_DATA)]
            for i, c in enumerate(chunks):                                            # step 4
                if len(chunks) == 1:
                    order = la.ORDER_FIRST_AND_LAST
                else:
                    order = la.ORDER_FIRST_ONLY if i == 0 else la.ORDER_LAST if i == len(chunks) - 1 else la.ORDER_CONT
                dte.sock.setblocking(True)                                            # step 10: the modem may hold us
                dte.sock.settimeout(max(0.1, deadline - self.clock()))
                try:
                    dte.send(la.appa_packet(la.T_DATA, bytes((la.C_DATA_TRANSFER, order)) + self._pid() + c))
                except OSError as e:
                    raise AppaTxError(f"the data could not be given to the transmitter ({type(e).__name__})")
                finally:
                    dte.sock.setblocking(False)
            last_start = [None]

            def start_until_started():                                               # steps 5-7
                if st["started"] or st["state"] not in (S_ARMED_READY, S_ARMED_NOT_READY):
                    return
                if last_start[0] is None or self.clock() - last_start[0] >= START_EVERY_S:
                    dte.send(la.appa_packet(la.T_DATA, bytes((C_START,))))
                    last_start[0] = self.clock()
            hook = start_until_started
            hook()
            pump(lambda: st["started"] and st["state"] == S_FLUSHED, "FLUSHED")       # step 13
        finally:
            dte.close()
        if not os.path.isfile(self.spool):
            raise AppaTxError("the transmitter reported FLUSHED but wrote no audio (its log says why)")
        x = wav_pcm(self.spool)
        if self.peak_dbfs is not None:
            x = to_peak(x, self.peak_dbfs + gain_db)
        try:
            write_wav(wav, x)
        except (OSError, wave.Error) as e:
            raise AppaTxError(f"the burst could not be written ({type(e).__name__})")
        ready_mono, ready_utc = self.clock(), time.time()
        try:
            os.unlink(self.spool)
        except OSError:
            pass
        with open(wav, "rb") as f:
            digest = hashlib.sha256(f.read()).hexdigest()
        rate, bf = MODES[expected]
        return Transmission(wav, digest, len(x) / RATE, ready_utc, ready_mono, len(updu), rate, bf, expected)


def endpoint(text):
    """'127.0.0.1:PORT' -> PORT. Raises AppaTxError for anything else."""
    host, _, port = (text or "").rpartition(":")
    if host != "127.0.0.1" or not port.isdigit() or not 0 < int(port) < 65536:
        raise AppaTxError(f"appa-tx must be 127.0.0.1:PORT, not {text!r}")
    return int(port)


_TX = {}


def build_burst(updu, wav, conf):
    """gale-rx's BURST_BUILDER through the Appendix A transmitter: conf["appa-tx"] (127.0.0.1:PORT),
    conf["appa-tx-spool"] (the unit's --tx-out file) and conf["waveform-mode"].
    The controller can set "appa-tx-burst-mode" for one send. Raises AppaTxError."""
    key = (conf.get("appa-tx"), conf.get("appa-tx-spool"), conf.get("waveform-mode", "600S"))
    tx = _TX.get(key)
    if tx is None:
        if not key[1]:
            raise AppaTxError("no appa-tx-spool in gale-rx.conf: the transmitter's audio file is not known")
        tx = _TX[key] = AppaTx(endpoint(key[0]), os.path.expanduser(key[1]), key[2])
    return tx.send(updu, wav, float(conf.get("appa-tx-timeout-s", DEFAULT_TIMEOUT_S)),
                   mode=conf.get("appa-tx-burst-mode"), gain_db=conf.get("unit-gain-db", 0))


def main(argv=None):
    ap = argparse.ArgumentParser(prog="appa_tx.py", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("serve", "send"):
        s = sub.add_parser(name)
        s.add_argument("--port", type=int, required=True, help="the transmitter's Appendix A TCP data socket on 127.0.0.1")
        s.add_argument("--spool", required=True, help="the transmitter's --tx-out file")
        s.add_argument("--mode", default="600S", choices=sorted(MODES))
        if name == "serve":
            s.add_argument("--activity-feed", nargs=2, metavar=("SOCKET", "RADIO"))
            s.add_argument("--modem", required=True, help="m110_lan")
        else:
            s.add_argument("--in", dest="inp", required=True, metavar="PAYLOAD.bin")
            s.add_argument("--out", required=True, metavar="BURST.wav")
            s.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT_S)
    a = ap.parse_args(argv)
    if a.cmd == "serve":
        argv_ = modem_argv(os.path.expanduser(a.modem), a.port, os.path.expanduser(a.spool), a.mode)
        os.makedirs(os.path.dirname(os.path.abspath(argv_[argv_.index("--tx-out") + 1])), exist_ok=True)
        if a.activity_feed:
            argv_.extend(["--activity-feed", *a.activity_feed])
        os.execv(argv_[0], argv_)
    try:
        with open(a.inp, "rb") as f:
            data = f.read()
        t = AppaTx(a.port, a.spool, a.mode).send(data, a.out, a.timeout)
    except (AppaTxError, OSError) as e:
        print(f"appa_tx: {e}", file=sys.stderr)
        return 1
    print(json.dumps(t.as_dict()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
