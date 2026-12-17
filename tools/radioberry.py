#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Pi end of RadioBerryUnit. Locked CAT, interlock management and verified playback, under the head's transmit lock.
The private readback travels only over SSH. Never print a dial or CAT reply on stderr.
"""
from datetime import datetime, timezone
import fcntl
import grp
import hashlib
import io
import os
import re
import stat
import subprocess
import tempfile
import time
import wave
import json
from pathlib import Path
import select
import socket
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import radio_drivers as rd  # noqa: E402

CONFIG = Path("/etc/greybeard-ale/radioberry")
CHANNELS = CONFIG / "channels"
MARKER = CONFIG / "tx-enabled"
LOCK = Path("/run/lock/greybeard-radioberry.lock")
PLAYER = ["aplay", "-q", "-D", "plughw:CARD=Loopback,DEV=0,SUBDEV=1", "-t", "wav"]
MAX_BYTES = 64 * 1024 * 1024
LEAD_MS, TAIL_MS = 100, 100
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


def allowed(channels, hz):
    try:
        rd.check_hz(hz, 10)
        rows = (line.split() for line in channels.read_text(encoding="utf-8").splitlines())
        return any(len(row) == 3 and row[0] == str(hz) for row in rows)
    except (rd.Refused, OSError, UnicodeError):
        return False


def connect(port):
    sock = socket.create_connection(("127.0.0.1", port), timeout=1)
    sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    return sock


def run(request, channels=CHANNELS, lock=LOCK, profile=PROFILE, port=19090):
    """A private readback or an authorized tune, never a key."""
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
            if hz is not None and not allowed(channels, hz):
                return 8, None
            spec = rd.parse_radio_file(profile.read_bytes(), profile.name, transmit=True)
            with connect(port) as sock:
                driver = rd.PiHPSDR(spec, CatSocket(sock, spec["settle_s"]["write"]))
                actual, mode = driver.read() if hz is None else driver.tune(hz, "DIG")
                return 0, {"hz": actual, "mode": mode, **driver.diag()}
    except rd.CatError:
        return 7, None
    except (OSError, rd.Refused, ValueError):
        return 1, None


def gate_report():
    try:
        st = MARKER.lstat()
    except FileNotFoundError:
        return "GATE absent"
    if stat.S_ISLNK(st.st_mode):
        return "GATE link"
    if not stat.S_ISREG(st.st_mode) or st.st_size > 4096:
        return "GATE notfile"
    return f"GATE present {st.st_uid} {stat.S_IMODE(st.st_mode):o}\n" + MARKER.read_text()


def install_channels():
    data = sys.stdin.buffer.read(1048577)
    if not data or len(data) > 1048576:
        return 2
    for line in data.decode().splitlines():
        row = line.split()
        if len(row) != 3 or not row[0].isascii() or not row[0].isdigit():
            return 2
        rd.check_hz(int(row[0]), 10)
    with tempfile.NamedTemporaryFile(dir=CONFIG, delete=False) as f:
        f.write(data)
        os.fchown(f.fileno(), 0, grp.getgrnam("audio").gr_gid)
        os.fchmod(f.fileno(), 0o640)
    os.replace(f.name, CHANNELS)
    return 0


def gate(op):
    """Only the two fixed mutation commands run with sudo. CONFIG is root-owned."""
    if op == "gate-write":
        data = sys.stdin.buffer.read(4097)
        if not 0 < len(data) <= 4096:
            return 2
        with tempfile.NamedTemporaryFile(dir=CONFIG, delete=False) as f:
            f.write(data)
            os.fchmod(f.fileno(), 0o644)
        os.replace(f.name, MARKER)
    elif op == "gate-remove":
        MARKER.unlink(missing_ok=True)
    print(gate_report(), end="")
    return 0


def authorized(header):
    """Revalidate the Pi's own interlock even on a time-critical ALE answer."""
    if not allowed(CHANNELS, header["hz"]):
        return False
    report, _, body = gate_report().partition("\n")
    if report != "GATE present 0 644":
        return False
    fields = dict(line.split(" = ", 1) for line in body.splitlines())
    datetime.strptime(fields["written"], "%Y-%m-%dT%H:%M:%SZ")
    datetime.strptime(fields["date"], "%Y-%m-%d")
    return (fields.get("marker") == "DUMMY_LOAD_CONFIRMED"
            and re.fullmatch("[0-9a-f]{64}", fields["antenna"])
            and all(fields[k] == header[k] for k in ("radio", "host", "antenna")))


def stamp():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def ptt(port, on):
    """Only this Pi-side keyer can issue TX/RX. Confirm actual TX state via IF."""
    with connect(port) as sock:
        sock.settimeout(0.4)
        sock.sendall(b"TX;" if on else b"RX;")
        deadline = time.monotonic() + 0.6
        while time.monotonic() < deadline:
            sock.sendall(b"IF;")
            reply = bytearray()
            while len(reply) < 48:
                b = sock.recv(1)
                if not b:
                    raise OSError("CAT closed")
                if b == b";":
                    break
                reply.extend(b)
            else:
                raise OSError("CAT overflow")
            if rd.PiHPSDR.parse_status(reply.decode())[3] == str(int(on)):
                return
            time.sleep(0.01)
        raise OSError("PTT was not confirmed")


def watchdog(port, seconds):
    """An independent child holds the flock until RX. EOF covers death of the parent."""
    r, w = os.pipe()
    pid = os.fork()
    if pid:
        os.close(r)
        return pid, w
    os.close(w)
    os.setsid()  # survive the SSH session hanging up
    try:
        if select.select([r], [], [], seconds)[0] and os.read(r, 1) == b"R":
            os._exit(0)
        for _ in range(3):
            try:
                ptt(port, False)
                break
            except (OSError, ValueError, rd.CatError):
                time.sleep(0.1)
    finally:
        os._exit(1)


def play(data, seconds, port):
    tx = dict(event="tx", audio_s=seconds, lead_ms=LEAD_MS, player="aplay", go_at=stamp())
    pid, pipe = watchdog(port, seconds + 4)
    try:
        try:
            tx["ptt_order"] = stamp()
            ptt(port, True)
            tx["ptt_on"] = stamp()
            time.sleep(LEAD_MS / 1000)
            tx["play_start"] = stamp()
            subprocess.run(PLAYER, input=data, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           check=True, timeout=seconds + 2)
            time.sleep(TAIL_MS / 1000)
        finally:
            ptt(port, False)
            tx["ptt_off"] = stamp()
            os.write(pipe, b"R")
    finally:
        os.close(pipe)
        _, status = os.waitpid(pid, 0)
    if status:
        raise OSError("watchdog fired")
    return tx


def send(port=19090):
    """No PTT until a complete verified WAV, locked CAT checks and explicit go."""
    source = sys.stdin.buffer
    header = json.loads(source.readline(2048))
    n = header["bytes"]
    if type(n) is not int or not 0 < n <= MAX_BYTES:
        return 10
    data = source.read(n)
    if len(data) != n or hashlib.sha256(data).hexdigest() != header["sha256"]:
        return 10
    with wave.open(io.BytesIO(data)) as w:
        rate, frames = w.getframerate(), w.getnframes()
        if (rate not in (8000, 48000) or w.getnchannels() != 1 or w.getsampwidth() != 2
                or not 0 < frames <= MAX_BYTES // 2):
            return 10
        pcm = w.readframes(frames)
        if len(pcm) != frames * 2:
            return 10
    # Match the station's -6 dBFS cap and 0.02 dB rounding allowance.
    peak = int(32768 * 10 ** (-5.98 / 20))
    samples = memoryview(pcm).cast("h")
    if max(samples) > peak or min(samples) < -peak:
        return 10
    with LOCK.open("a") as held:
        try:
            fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return 6
        if not authorized(header):
            return 3
        spec = rd.parse_radio_file(PROFILE.read_bytes(), PROFILE.name, transmit=True)
        with connect(port) as sock:
            driver = rd.PiHPSDR(spec, CatSocket(sock, spec["settle_s"]["write"]))
            if driver.read() != (header["hz"], "DIG"):
                return 7
            print("ready", flush=True)
            if not select.select([source], [], [], 1.5)[0] or source.readline(8) != b"go\n":
                return 4
            if not authorized(header) or driver.read() != (header["hz"], "DIG"):
                return 3
        print(json.dumps(play(data, frames / rate, port)), flush=True)
        return 0


def main(args):
    if args == ["channels"]:
        return install_channels()
    if args == ["send"]:
        return send()
    if args in (["gate-read"], ["gate-write"], ["gate-remove"]):
        return gate(args[0])
    if args:
        return 2
    code, result = run(sys.stdin.readline(32).strip())
    if result is not None:
        print(json.dumps(result))
    return code


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except Exception:
        sys.exit(1)  # never disclose a dial or report an ambiguous key as refused
