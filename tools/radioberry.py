#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Pi end of RadioBerryUnit. One read or authorised DIGU tune on stdin, under draws-txwav's lock.
The private readback travels only over SSH. Never print a dial or CAT reply on stderr.
"""
import fcntl
import json
from pathlib import Path
import select
import socket
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import radio_drivers as rd  # noqa: E402

CHANNELS = Path("/etc/draws-station/channels")
LOCK = Path("/run/lock/draws-tx.lock")
PROFILE = HERE / "radioberry.json"


class CatSocket:
    """A fresh local connection per order. No serial reopen delay between ALE turns."""

    def __init__(self, sock, write_timeout):
        self.sock, self.write_timeout = sock, write_timeout

    def write(self, frame):
        self.sock.settimeout(self.write_timeout)
        self.sock.sendall(frame)
        return len(frame)

    def flush(self):
        pass  # sendall is unbuffered

    def reset_input_buffer(self):
        if select.select([self.sock], [], [], 0)[0]:
            raise OSError("unexpected CAT data or disconnect")

    def read(self, n):
        self.sock.settimeout(self.timeout)
        try:
            data = self.sock.recv(n)
        except TimeoutError:
            return b""
        if not data:
            raise OSError("CAT disconnected")
        return data


def run(request, channels=CHANNELS, lock=LOCK, profile=PROFILE, port=19090):
    """Return (exit code, readback). The RF path is configured on RX1, with CAT on loopback."""
    hz = None
    if request != "read":
        if not request.isascii() or not request.isdigit() or len(request) > 8:
            return 2, None
        hz = int(request)
        try:
            rd.check_hz(hz, 10)
        except rd.Refused:
            return 2, None
    try:
        with lock.open("a") as held:
            try:
                fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return 6, None
            if hz is not None:
                try:
                    # tools/channels.py draws-list supplies HZ LABEL SERVICE rows.
                    rows = (line.split() for line in channels.read_text(encoding="utf-8").splitlines())
                    if not any(len(row) == 3 and row[0] == str(hz) for row in rows):
                        return 8, None
                except (OSError, UnicodeError):
                    return 8, None
            spec = rd.parse_radio_file(profile.read_bytes(), profile.name, transmit=True)
            with socket.create_connection(("127.0.0.1", port), timeout=1) as sock:
                sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                driver = rd.PiHPSDR(spec, CatSocket(sock, spec["settle_s"]["write"]))
                actual, mode = driver.read() if hz is None else driver.tune(hz, "DIG")
                return 0, {"hz": actual, "mode": mode, **driver.diag()}
    except rd.CatError:
        return 7, None
    except (OSError, ImportError, rd.Refused, ValueError):
        return 1, None


if __name__ == "__main__":
    code, result = run(sys.stdin.readline(32).strip())
    if result is not None:
        print(json.dumps(result))
    sys.exit(code)
