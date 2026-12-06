#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""A two-way audio path between two modems, in real time, standing in for two radios and the
HF path between them. Used by tests/test_s5066_modem.py; docs/s5066-node.md describes it.

Each modem (m110_lan with `--tx-out - --rx-in -`) writes its transmit audio, raw s16le 48 kHz
mono, to its stdout, and reads its receive audio from its stdin. Every 10 ms the relay takes
one 10 ms block from each modem's stdout, if there is one, and writes one block to each
modem's stdin:

  received = the far modem's transmit audio + noise,

where the noise is white Gaussian noise band-limited to 300-3300 Hz (a 6th-order Butterworth
band-pass), scaled so that the reference signal level over the noise power in that 3 kHz is the
SNR asked for. The reference level is m110_lan's transmit level, 7000/32768 RMS (modem repo
docs/110d-appa-lan.md:47); the relay also measures the level it actually saw.

Keying. A modem is "keyed" in a block when its stdout gave audio for it: m110_lan writes a
transmission's audio (its lead silence, the signal and its tail silence) in one go and nothing
between transmissions. The relay reads it only as fast as real time, so the pipe fills and
m110_lan's write blocks: its transmit status goes FLUSHED when the last of the audio is in the
pipe, at most one pipe (64 KiB, 0.68 s) before that audio has been played out.

Half duplex: while a modem is keyed, its own receiver gets silence (the radio's receiver is
muted while it transmits). Far-side signal in those blocks is lost, counted as `deaf` blocks
(far-side lead and tail silence is not counted). Blocks in which both sides are keyed at once,
lead and tail silence included, are counted as `both_keyed_blocks`, with their times.

A modem's stdin that is full (m110_lan reads nothing until its DTE connects) drops audio in
whole samples, counted, so the sample alignment never shifts.

A lost burst (`mute`): the far receiver gets noise only, in place of a chosen part of one
transmission, as in a deep fade. Each entry names the transmitting side, the transmission by its
number on that side (1 is the first), and the part, in seconds from its first keyed block; the
part ends with the transmission when no end is given. The far side still hears the carrier come
up when the preamble is let through. Muted blocks are counted and their times kept.
"""
import os
import threading
import time

import numpy as np
from scipy import signal

RATE = 48000
BLOCK = 480                      # 10 ms
REF_RMS = 7000.0 / 32768.0       # m110_lan's transmit level, full scale 1.0
MAX_PENDING = 2 * BLOCK * 2 * 5  # bytes held for a full stdin before dropping (0.1 s)


class Side:
    def __init__(self, name, tx_fd, rx_fd, snr_db, seed):
        self.name = name
        self.tx_fd = tx_fd          # the modem's stdout: its transmit audio
        self.rx_fd = rx_fd          # the modem's stdin: its receive audio
        os.set_blocking(tx_fd, False)
        os.set_blocking(rx_fd, False)
        self.txbuf = bytearray()
        self.pending = bytearray()  # receive audio not yet taken by the modem
        self.eof = False
        self.keyed = False
        self.snr_db = snr_db
        self.rng = np.random.default_rng(seed)
        self.sos = signal.butter(6, [300, 3300], btype="bandpass", fs=RATE, output="sos")
        self.zi = signal.sosfilt_zi(self.sos) * 0.0
        self.noise_gain = 0.0
        if snr_db is not None:
            # Calibrate: the filtered noise's RMS for unit white noise, measured over 20 s.
            w = np.random.default_rng(seed + 1000).standard_normal(RATE * 20)
            f = signal.sosfilt(self.sos, w)
            self.noise_gain = (REF_RMS / 10 ** (snr_db / 20.0)) / float(np.sqrt(np.mean(f[RATE:] ** 2)))
        # statistics
        self.key_events = []        # (t, True/False) as this side keys and unkeys
        self.keyed_blocks = 0
        self.deaf_blocks = 0        # far-side audio lost to this side's own transmission
        self.deaf_times = []        # the wall time of each
        self.dropped_bytes = 0      # receive audio this modem's stdin could not take
        self.sig_energy = 0.0       # transmit audio energy and samples, while keyed above
        self.sig_samples = 0        #   a tenth of the reference level (the signal, not lead/tail)
        self.noise_energy = 0.0
        self.noise_samples = 0
        self.tx_blocks = 0          # blocks keyed since this transmission began
        self.mutes = []             # (transmission number, from_s, to_s or None)
        self.muted_blocks = 0       # this side's transmit audio withheld from the far receiver
        self.muted_times = []

    def muted(self):
        """True when this block of this side's current transmission is to be withheld."""
        n = sum(1 for _, k in self.key_events if k)
        t = self.tx_blocks * BLOCK / RATE
        for num, t0, t1 in self.mutes:
            if num == n and t >= t0 and (t1 is None or t < t1):
                return True
        return False

    def take_tx(self):
        """One block of this modem's transmit audio, or None when it is not transmitting."""
        want = 2 * BLOCK * 2 - len(self.txbuf)
        if want > 0 and not self.eof:
            try:
                b = os.read(self.tx_fd, want)
                if b:
                    self.txbuf += b
                else:
                    self.eof = True
            except BlockingIOError:
                pass
        n = min(len(self.txbuf), 2 * BLOCK) & ~1
        if n == 0:
            return None
        x = np.frombuffer(bytes(self.txbuf[:n]), dtype="<i2").astype(np.float64) / 32768.0
        del self.txbuf[:n]
        if len(x) < BLOCK:
            x = np.concatenate([x, np.zeros(BLOCK - len(x))])
        return x

    def noise(self):
        if self.snr_db is None:
            return np.zeros(BLOCK)
        w = self.rng.standard_normal(BLOCK)
        y, self.zi = signal.sosfilt(self.sos, w, zi=self.zi)
        return y * self.noise_gain

    def give_rx(self, x):
        s = np.clip(np.round(x * 32768.0), -32768, 32767).astype("<i2").tobytes()
        self.pending += s
        try:
            n = os.write(self.rx_fd, bytes(self.pending))
            del self.pending[:n]
        except BlockingIOError:
            pass
        except (BrokenPipeError, OSError):
            self.pending.clear()
            return
        if len(self.pending) > MAX_PENDING:
            drop = (len(self.pending) - MAX_PENDING) & ~1
            del self.pending[:drop]
            self.dropped_bytes += drop


class Relay:
    """Runs in its own thread from start() until stop()."""

    def __init__(self, a_tx_fd, a_rx_fd, b_tx_fd, b_rx_fd, snr_db=None, seed=1, mute=()):
        self.a = Side("a", a_tx_fd, a_rx_fd, snr_db, seed)
        self.b = Side("b", b_tx_fd, b_rx_fd, snr_db, seed + 1)
        for m in mute:  # {"tx": "a" or "b", "n": transmission number, "from_s": s, "to_s": s or None}
            (self.a if m["tx"] == "a" else self.b).mutes.append((m["n"], m["from_s"], m.get("to_s")))
        self.snr_db = snr_db
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self.t0 = None
        self.late_blocks = 0  # blocks produced more than 50 ms behind real time
        self.both_keyed_blocks = 0  # blocks in which both sides were keyed at once
        self.both_keyed_times = []

    def start(self):
        self.t0 = time.monotonic()
        self._thread.start()

    def stop(self):
        self._stop.set()
        self._thread.join(timeout=5)

    def _run(self):
        n = 0
        while not self._stop.is_set():
            now = time.monotonic()
            due = int((now - self.t0) / 0.01)
            if due - n > 5:
                self.late_blocks += due - n - 5
            while n < due:
                self._block(time.time())
                n += 1
            time.sleep(max(0.0, self.t0 + (n + 1) * 0.01 - time.monotonic()))

    def _block(self, wall):
        xa, xb = self.a.take_tx(), self.b.take_tx()
        heard = {}
        for side, x in ((self.a, xa), (self.b, xb)):
            keyed = x is not None
            if keyed != side.keyed:
                side.keyed = keyed
                side.key_events.append((wall, keyed))
                side.tx_blocks = 0
            heard[side.name] = x
            if keyed:
                side.keyed_blocks += 1
                e = float(np.mean(x ** 2))
                if e > (REF_RMS / 10) ** 2:
                    side.sig_energy += e * BLOCK
                    side.sig_samples += BLOCK
                if side.muted():
                    side.muted_blocks += 1
                    side.muted_times.append(wall)
                    heard[side.name] = np.zeros(BLOCK)
                side.tx_blocks += 1
        if self.a.keyed and self.b.keyed:
            self.both_keyed_blocks += 1
            self.both_keyed_times.append(wall)
        xa, xb = heard["a"], heard["b"]
        for rx, far, x in ((self.a, self.b, xb), (self.b, self.a, xa)):
            if rx.keyed:
                if x is not None and float(np.mean(x ** 2)) > (REF_RMS / 10) ** 2:
                    rx.deaf_blocks += 1  # far-side signal (not its lead or tail silence) lost
                    rx.deaf_times.append(wall)
                y = np.zeros(BLOCK)
            else:
                nz = rx.noise()
                rx.noise_energy += float(np.sum(nz ** 2))
                rx.noise_samples += BLOCK
                y = nz + (x if x is not None else 0.0)
            rx.give_rx(y)

    def stats(self):
        out = {"snr_db": self.snr_db, "late_blocks": self.late_blocks,
               "both_keyed_blocks": self.both_keyed_blocks, "both_keyed_times": self.both_keyed_times}
        for s in (self.a, self.b):
            sig = (s.sig_energy / s.sig_samples) ** 0.5 if s.sig_samples else 0.0
            nrms = (s.noise_energy / s.noise_samples) ** 0.5 if s.noise_samples else 0.0
            out[s.name] = {
                "transmissions": sum(1 for _, k in s.key_events if k),
                "keyed_s": s.keyed_blocks * BLOCK / RATE,
                "deaf_blocks": s.deaf_blocks,
                "deaf_times": s.deaf_times,
                "dropped_bytes": s.dropped_bytes,
                "muted_blocks": s.muted_blocks,
                "muted_times": s.muted_times,
                "tx_signal_rms": sig,
                "rx_noise_rms": nrms,
                "key_events": s.key_events,
            }
        # The SNR each receiver saw, from the far side's measured signal level and this side's
        # measured noise (in 300-3300 Hz, where all of the noise is).
        for rx, far in ((out["a"], out["b"]), (out["b"], out["a"])):
            if rx["rx_noise_rms"] > 0 and far["tx_signal_rms"] > 0:
                rx["measured_snr_db"] = 20 * np.log10(far["tx_signal_rms"] / rx["rx_noise_rms"])
        return out
