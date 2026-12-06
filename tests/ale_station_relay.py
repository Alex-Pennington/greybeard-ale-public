#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""The audio path of tests/s5066_audio_relay.py, with a station on each side made of more
than one program sharing one radio: its ALE controller (build/ale-link) and its modem
(m110_lan), or the ALE controller alone. Used by tests/test_ale_link.py and
tests/test_s5066_ale.py; docs/ale-link.md describes it.

Each program writes its transmit audio (raw s16le, 48 kHz) to its stdout only while it
transmits, and reads receive audio on its stdin. Every 10 ms, per side:

  transmit = the sum of the blocks this side's programs gave (keyed when any gave one),
  receive  = the far side's transmit + noise, given to every program of this side
             (silence while this side is keyed: half duplex, as in s5066_audio_relay).

The programs of one side are not kept from keying at once: that is the station's own
business (the 5066 node does not hand the modem a transmission while the ALE link is being
made, and asks for the link to be released only when it is quiet). Blocks in which two
programs of one side gave audio are counted as `overlap` blocks. Each program's own keying is
recorded too (`port_key_events`: wall time, keyed or not), so a test can tell the modem's
keying from the ALE controller's.

Everything else (noise, its calibration to the reference level, mutes, statistics) is
s5066_audio_relay's own code.
"""
import os
import time

import numpy as np

import s5066_audio_relay as relay

BLOCK = relay.BLOCK


class Port:
    """One program's audio: its stdout (transmit) and stdin (receive)."""

    def __init__(self, tx_fd, rx_fd):
        self.tx_fd, self.rx_fd = tx_fd, rx_fd
        os.set_blocking(tx_fd, False)
        os.set_blocking(rx_fd, False)
        self.txbuf = bytearray()
        self.pending = bytearray()
        self.eof = False
        self.dropped_bytes = 0
        self.keyed_blocks = 0
        self.keyed = False
        self.key_events = []  # (wall time, True/False) as this program keys and unkeys


class StationSide(relay.Side):
    def __init__(self, name, ports, snr_db, seed):
        super().__init__(name, ports[0][0], ports[0][1], snr_db, seed)
        self.ports = [Port(t, r) for t, r in ports]
        self.overlap_blocks = 0

    def _take(self, p):
        want = 2 * BLOCK * 2 - len(p.txbuf)
        if want > 0 and not p.eof:
            try:
                b = os.read(p.tx_fd, want)
                if b:
                    p.txbuf += b
                else:
                    p.eof = True
            except BlockingIOError:
                pass
        n = min(len(p.txbuf), 2 * BLOCK) & ~1
        if n == 0:
            return None
        x = np.frombuffer(bytes(p.txbuf[:n]), dtype="<i2").astype(np.float64) / 32768.0
        del p.txbuf[:n]
        if len(x) < BLOCK:
            x = np.concatenate([x, np.zeros(BLOCK - len(x))])
        p.keyed_blocks += 1
        return x

    def take_tx(self):
        wall = time.time()
        blocks = [self._take(p) for p in self.ports]
        for p, x in zip(self.ports, blocks):
            if (x is not None) != p.keyed:
                p.keyed = x is not None
                p.key_events.append((wall, p.keyed))
        got = [x for x in blocks if x is not None]
        if not got:
            return None
        if len(got) > 1:
            self.overlap_blocks += 1
        return np.sum(got, axis=0)

    def give_rx(self, x):
        s = np.clip(np.round(x * 32768.0), -32768, 32767).astype("<i2").tobytes()
        for p in self.ports:
            p.pending += s
            try:
                n = os.write(p.rx_fd, bytes(p.pending))
                del p.pending[:n]
            except BlockingIOError:
                pass
            except (BrokenPipeError, OSError):
                p.pending.clear()
                continue
            if len(p.pending) > relay.MAX_PENDING:
                drop = (len(p.pending) - relay.MAX_PENDING) & ~1
                del p.pending[:drop]
                p.dropped_bytes += drop
        self.dropped_bytes = sum(p.dropped_bytes for p in self.ports)


class StationRelay(relay.Relay):
    """a_ports, b_ports: lists of (stdout fd, stdin fd), one per program of that side."""

    def __init__(self, a_ports, b_ports, snr_db=None, seed=1, mute=()):
        super().__init__(*a_ports[0], *b_ports[0], snr_db=snr_db, seed=seed)
        self.a = StationSide("a", a_ports, snr_db, seed)
        self.b = StationSide("b", b_ports, snr_db, seed + 1)
        for m in mute:
            (self.a if m["tx"] == "a" else self.b).mutes.append((m["n"], m["from_s"], m.get("to_s")))

    def stats(self):
        out = super().stats()
        for s in (self.a, self.b):
            out[s.name]["overlap_blocks"] = s.overlap_blocks
            out[s.name]["port_keyed_s"] = [p.keyed_blocks * BLOCK / relay.RATE for p in s.ports]
            out[s.name]["port_dropped_bytes"] = [p.dropped_bytes for p in s.ports]
            out[s.name]["port_key_events"] = [list(p.key_events) for p in s.ports]
        return out
