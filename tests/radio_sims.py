# SPDX-License-Identifier: GPL-3.0-or-later
"""Simulated radios for the radio drivers' tests (tools/radio_drivers.py), one per family.

A simulator takes the bytes a driver writes (feed) and returns the radio's answer. It keeps the
radio's state (frequency, mode code, data mode) and every frame it received. SimPort puts one in
memory behind the driver's port interface; PtyRadio puts one on a pty, for gale-rx run as a
process under --test-fakes. The frequencies the tests use are made-up test values.
"""
import os
import select
import threading
import time
import tty


class Sim:
    def __init__(self, freq=5_432_100, mode=None, mute=False, fault=None):
        self.freq, self.mute, self.fault = freq, mute, fault
        self.mode = mode if mode is not None else self.DEFAULT_MODE
        self.data = False
        self.frames = []
        self.wire = bytearray()
        self._buf = b""
        self.sets = 0

    def feed(self, b):
        self.wire += b
        self._buf += b
        out = b""
        while True:
            f = self.split()
            if f is None:
                return out
            self.frames.append(f)
            r = self.handle(f)
            if not self.mute and r:
                out += r

    def readback_hz(self):
        return self.freq + (1000 if self.fault == "wrong-readback" and self.sets else 0)


class SimYaesu5(Sim):
    """FT-817/857/897: 5-byte frames; 00 after each set; 03 answers 4 BCD bytes and the mode."""
    DEFAULT_MODE = 0x01

    def split(self):
        if len(self._buf) < 5:
            return None
        f, self._buf = self._buf[:5], self._buf[5:]
        return f

    def handle(self, f):
        op = f[4]
        if op == 0x01:
            d = "".join(f"{x >> 4}{x & 15}" for x in f[:4])
            self.freq, self.sets = int(d) * 10, self.sets + 1
            return b"\x00"
        if op == 0x07:
            self.mode, self.sets = f[0], self.sets + 1
            return b"\x00"
        if op == 0x03:
            d = f"{self.readback_hz() // 10:08d}"
            return bytes(int(d[i]) << 4 | int(d[i + 1]) for i in range(0, 8, 2)) + bytes([self.mode])
        if op == 0xE7:
            return b"\x05"
        if op == 0xF7:  # Read TX Status: one byte (FT-857D Note 4); ff unkeyed, as Har's FT-857D read
            st = getattr(self, "tx_status", 0xFF)  # None: silent
            return b"" if st is None else bytes([st])
        if op == 0x10:  # Read TX keyed state (issue #88): 00 unkeyed, F0 keyed
            k = getattr(self, "tx_keyed", 0x00)  # None: the radio is silent, as the FT-897D is
            return b"" if k is None else bytes([k])
        if op == 0xBD:  # Read TX metering: two bytes keyed, one (ff on Har's FT-857D) unkeyed
            return getattr(self, "tx_meter", b"\xff")
        return b""


class SimCIV(Sim):
    """Icom CI-V: echoes each frame (as the CI-V bus does), answers FB or FA, 03, 04 and 1A 06.
    Setting a mode turns data mode off, so data mode is set after the mode."""
    DEFAULT_MODE = 0x01

    def __init__(self, addr=0x94, ctrl=0xE0, echo=True, **kw):
        super().__init__(**kw)
        self.addr, self.ctrl, self.echo = addr, ctrl, echo

    def split(self):
        i = self._buf.find(b"\xfd")
        if i < 0:
            return None
        f, self._buf = self._buf[:i + 1], self._buf[i + 1:]
        return f

    def answer(self, body):
        return bytes([0xFE, 0xFE, self.ctrl, self.addr]) + bytes(body) + b"\xfd"

    def handle(self, f):
        out = f if self.echo else b""
        if len(f) < 6 or f[:2] != b"\xfe\xfe" or f[2] != self.addr:
            return out
        cmd, data = f[4], f[5:-1]
        if cmd == 0x05 and len(data) == 5:
            hz = 0
            for x in reversed(data):
                hz = hz * 100 + (x >> 4) * 10 + (x & 15)
            self.freq, self.sets = hz, self.sets + 1
            return out + self.answer([0xFB])
        if cmd == 0x06 and data:
            self.mode, self.data, self.sets = data[0], False, self.sets + 1
            return out + self.answer([0xFB])
        if cmd == 0x03 and not data:
            d = f"{self.readback_hz():010d}"
            pairs = [d[i:i + 2] for i in range(0, 10, 2)][::-1]
            return out + self.answer([0x03] + [int(p[0]) << 4 | int(p[1]) for p in pairs])
        if cmd == 0x04 and not data:
            return out + self.answer([0x04, self.mode, 0x01])
        if cmd == 0x1A and data[:1] == b"\x06":
            if len(data) == 1:
                return out + self.answer([0x1A, 0x06, 0x01 if self.data else 0x00, 0x01 if self.data else 0x00])
            if self.fault == "nak-data":
                return out + self.answer([0xFA])
            self.data = data[1] == 0x01
            return out + self.answer([0xFB])
        return out + self.answer([0xFA])


class SimAscii(Sim):
    """Kenwood or Yaesu ASCII CAT: sets answer nothing; reads answer "XX...;"; anything else "?;"."""
    DIGITS, MODE_CMD, DEFAULT_MODE = 11, "MD", "2"

    def split(self):
        i = self._buf.find(b";")
        if i < 0:
            return None
        f, self._buf = self._buf[:i + 1], self._buf[i + 1:]
        return f

    def handle(self, f):
        s = f.decode("ascii", "replace")[:-1]
        if s == "FA":
            return f"FA{self.readback_hz():0{self.DIGITS}d};".encode()
        if s.startswith("FA") and s[2:].isdigit() and len(s) == 2 + self.DIGITS:
            self.freq, self.sets = int(s[2:]), self.sets + 1
            return b""
        if s == self.MODE_CMD:
            return f"{self.MODE_CMD}{self.mode};".encode()
        if s.startswith(self.MODE_CMD) and len(s) == len(self.MODE_CMD) + 1:
            self.mode, self.sets = s[-1], self.sets + 1
            return b""
        if self.MODE_CMD == "MD" and s == "DA":
            return f"DA{int(self.data)};".encode()
        if self.MODE_CMD == "MD" and s in ("DA0", "DA1"):
            self.data = s == "DA1"
            return b""
        return b"?;"


class SimKenwood(SimAscii):
    DIGITS, MODE_CMD, DEFAULT_MODE = 11, "MD", "2"


class SimYaesuAscii(SimAscii):
    DIGITS, MODE_CMD, DEFAULT_MODE = 9, "MD0", "2"


SIMS = {"yaesu-5byte": SimYaesu5, "icom-civ": SimCIV, "kenwood-ascii": SimKenwood, "yaesu-ascii": SimYaesuAscii}


class SimPort:
    """The driver's port interface (write, flush, read, reset_input_buffer, timeout, close) on a
    simulator in memory. read returns at once with what the radio has answered."""

    def __init__(self, sim):
        self.sim, self.pending, self.timeout, self.written = sim, bytearray(), None, bytearray()

    def write(self, b):
        self.written += b
        self.pending += self.sim.feed(bytes(b))
        return len(b)

    def flush(self):
        pass

    def reset_input_buffer(self):
        self.pending.clear()

    def read(self, n):
        r, self.pending = bytes(self.pending[:n]), self.pending[n:]
        return r

    def close(self):
        pass


class PtyRadio:
    """A simulator on a pty: gale-rx opens .path (the slave) as the radio's port."""

    def __init__(self, sim, delay=0.005):
        self.sim, self.delay = sim, delay
        self.master, self.slave = os.openpty()
        tty.setraw(self.slave)
        self.path = os.ttyname(self.slave)
        self._stop = False
        self.t = threading.Thread(target=self._run, daemon=True)
        self.t.start()

    def _run(self):
        while not self._stop:
            try:
                r, _, _ = select.select([self.master], [], [], 0.05)
                if not r:
                    continue
                b = os.read(self.master, 256)
            except OSError:
                time.sleep(0.05)
                continue
            out = self.sim.feed(b)
            if out:
                time.sleep(self.delay)
                try:
                    os.write(self.master, out)
                except OSError:
                    pass

    def close(self):
        self._stop = True
        self.t.join(1)
        for fd in (self.master, self.slave):
            try:
                os.close(fd)
            except OSError:
                pass
