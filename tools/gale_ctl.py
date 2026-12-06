#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""gale-ctl: talk to ale-scan's control socket, list captures, play one, queue a message.

The terminal's command code, kept apart from any screen layout so that any
layout (tools/gale_term.py today) calls the same functions. Standard library only.

ale-scan's socket (src/control_socket.h, ale-scan --control PATH) takes one text
command per line and answers each with one JSON line:

  status | hold WINDOW [SECONDS] | release | record CHANNEL SECONDS | plan NAME

From the shell:

  python3 -I tools/gale_ctl.py --control local/ale-scan.sock status
  python3 -I tools/gale_ctl.py --control local/ale-scan.sock hold 2
  python3 -I tools/gale_ctl.py --captures local/captures list

start_send/poll_send write a typed message as a payload and run gale-tx on it, to a WAV
under local/tx/ (the terminal's Send screen). They never play the WAV or key anything.
"""
import argparse
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time

TIMEOUT_S = 3.0
PLAN_TIMEOUT_S = 30.0    # a plan switch designs its filters before it answers (at most 256 channels)
DEFAULT_HOLD_S = 600     # as src/control_socket.h: every hold ends
MAX_HOLD_S = 900
MAX_REPLY = 64 * 1024


def send_command(path, line, timeout=TIMEOUT_S):
    """Send one command line; return the reply as a dict. Never raises: a failure is
    {"ok": False, "error": ...}."""
    if not path:
        return {"ok": False, "error": "no control socket (read only)"}
    if "\n" in line or "\r" in line:
        return {"ok": False, "error": "one line only"}
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        s.connect(path)
        s.sendall(line.encode("ascii", "replace") + b"\n")
        buf = b""
        while b"\n" not in buf and len(buf) < MAX_REPLY:
            chunk = s.recv(4096)
            if not chunk:
                break
            buf += chunk
    except FileNotFoundError:
        return {"ok": False, "error": "no control socket at that path (ale-scan not running with --control?)"}
    except (OSError, socket.timeout) as e:
        return {"ok": False, "error": f"control socket: {type(e).__name__}: {e}"}
    finally:
        s.close()
    if b"\n" not in buf:
        return {"ok": False, "error": "no reply"}
    try:
        r = json.loads(buf.split(b"\n", 1)[0])
    except ValueError:
        return {"ok": False, "error": "reply is not JSON"}
    return r if isinstance(r, dict) else {"ok": False, "error": "reply is not an object"}


class Controller:
    """The commands, by name. Arguments are checked here as well as in ale-scan, so a
    typo is caught before it is sent."""

    def __init__(self, path, timeout=TIMEOUT_S):
        self.path = path
        self.timeout = timeout

    def send(self, line):
        return send_command(self.path, line, self.timeout)

    def status(self):
        return self.send("status")

    def hold(self, window, seconds=None):
        """Hold WINDOW for SECONDS (default DEFAULT_HOLD_S, at most MAX_HOLD_S)."""
        try:
            w = int(window)
        except (TypeError, ValueError):
            return {"ok": False, "error": "hold: window must be a number"}
        try:
            secs = DEFAULT_HOLD_S if seconds in (None, "") else float(seconds)
        except (TypeError, ValueError):
            return {"ok": False, "error": "hold: seconds must be a number"}
        if not 0 < secs <= MAX_HOLD_S:
            return {"ok": False, "error": f"hold: seconds above 0 and at most {MAX_HOLD_S}"}
        return self.send(f"hold {w} {secs:g}")

    def release(self):
        return self.send("release")

    def record(self, channel, seconds):
        ch = str(channel).strip()
        if not ch or any(c.isspace() for c in ch):
            return {"ok": False, "error": "record: give a channel (kHz or plan label)"}
        try:
            secs = float(seconds)
        except (TypeError, ValueError):
            return {"ok": False, "error": "record: seconds must be a number"}
        if not 0 < secs <= MAX_HOLD_S:
            return {"ok": False, "error": f"record: seconds above 0 and at most {MAX_HOLD_S}"}
        return self.send(f"record {ch} {secs:g}")

    def plan(self, name):
        n = str(name).strip()
        if not n or any(c.isspace() for c in n) or "/" in n:
            return {"ok": False, "error": "plan: give a plan file name, no path"}
        r = send_command(self.path, f"plan {n}", max(self.timeout, PLAN_TIMEOUT_S))
        if not r.get("ok") and "timeout" in str(r.get("error", "")).lower():
            r["error"] += " (the switch may still happen: see status)"
        return r


def parse_input(kind, text, current_window=None):
    """An operator's typed arguments for `kind` (hold, record, plan) as a call:
    (method name, args) or (None, error text). Empty input cancels: (None, None)."""
    p = (text or "").split()
    if not p:
        if kind == "hold" and current_window:
            return "hold", (current_window, DEFAULT_HOLD_S)
        return None, None
    if kind == "hold":
        return ("hold", tuple(p[:2])) if len(p) <= 2 else (None, "hold: WINDOW [SECONDS]")
    if kind == "record":
        return ("record", tuple(p)) if len(p) == 2 else (None, "record: CHANNEL SECONDS")
    if kind == "plan":
        return ("plan", (p[0],)) if len(p) == 1 else (None, "plan: NAME")
    return None, f"unknown command {kind}"


UNLISTED = "unlisted"  # a channel with no label: never its frequency (v1.9: frequencies only in CHANNELS)
CAPTURE_DIAL = re.compile(r"_\d+(?:\.\d+)?kHz$")  # ale-engine's _<dial>kHz name tag (src/ale_engine.cpp:296)


def record_label(st, h):
    """The channel a hold records, by name: the hold's record_label, else the window's
    channel_labels at hold.record_channel (Tyr's status fields), else "unlisted"."""
    if isinstance(h.get("record_label"), str) and h["record_label"].strip():
        return h["record_label"].strip()
    labs, i = st.get("channel_labels"), h.get("record_channel")
    if isinstance(labs, list) and isinstance(i, int) and not isinstance(i, bool) and 0 <= i < len(labs):
        if isinstance(labs[i], str) and labs[i].strip():
            return labs[i].strip()
    return UNLISTED


def capture_name(name):
    """A capture's name as shown: its UTC stem, without ale-engine's _<dial>kHz tag."""
    return CAPTURE_DIAL.sub("", str(name))


def describe(st):
    """One line for a status reply. A recorded channel by name, never its frequency."""
    if not st.get("ok"):
        return f"control: {st.get('error', 'error')}"
    s = f"scanner {st.get('state', '?')}, plan {st.get('plan') or '?'}, window {st.get('window', '?')}/{st.get('windows', '?')}"
    vs = st.get("visit_s")
    if isinstance(vs, (int, float)):
        s += f" ({vs:.0f} s)"
    h = st.get("hold")
    if isinstance(h, dict):
        s += f"; held on {h.get('window')}"
        if isinstance(h.get("left_s"), (int, float)):
            s += f", {h['left_s']:.0f} s left"
        if any(h.get(k) is not None for k in ("record_khz", "record_channel", "record_label")):
            s += ", recording " + record_label(st, h)
    s += "; engine " + ("up" if st.get("engine") else "DOWN")
    s += f"; clock {st.get('clock', '?')}, WWV blocks {st.get('wwv_blocks', '?')}"
    if st.get("order_pending"):
        s += "; order waiting"
    if st.get("note"):
        s += f"; {st['note']}"
    return s


# ---- captures -------------------------------------------------------------------------

def list_captures(cap_dir, limit=20):
    """The newest captures in cap_dir (ale-engine --captures), newest first: dicts with
    wav, name, size and, when its sidecar is there, the sidecar's fields. A capture
    without a sidecar is still open, or was cut off (tools/repair_captures.py)."""
    try:
        names = sorted((e.name for e in os.scandir(cap_dir) if e.name.endswith(".wav") and e.is_file()),
                       reverse=True)[:max(0, limit)]
    except OSError:
        return None
    out = []
    for n in names:
        wav = os.path.join(cap_dir, n)
        c = {"wav": wav, "name": n[:-4]}
        try:
            c["size"] = os.path.getsize(wav)
        except OSError:
            c["size"] = None
        side = wav[:-4] + ".json"
        try:
            with open(side, "rb") as f:
                d = json.loads(f.read(1 << 16))
            if isinstance(d, dict):
                c["sidecar"] = d
        except (OSError, ValueError):
            pass
        out.append(c)
    return out


MTIME_TICK_NS = 20_000_000  # 20 ms: above one jiffy at HZ=100 (10 ms)
_UNTRUSTED = object()  # a cached sidecar key that equals no mtime: the sidecar is read again


class CaptureList:
    """list_captures() for a screen that asks every poll: the directory is listed again
    only when its mtime changes, and a sidecar is read again only when its own mtime does.
    Each WAV's size is stat'ed each time (an open capture grows). Same result as
    list_captures() (tests: Incremental)."""

    def __init__(self, cap_dir):
        self.dir, self.dkey, self.names, self.side = cap_dir, None, None, {}

    def list(self, limit=20):
        try:
            dkey = os.stat(self.dir).st_mtime_ns
        except OSError:
            self.dkey, self.names, self.side = None, None, {}
            return None
        if dkey != self.dkey or self.names is None:
            try:
                self.names = sorted((e.name for e in os.scandir(self.dir) if e.name.endswith(".wav") and e.is_file()),
                                    reverse=True)
            except OSError:
                self.dkey, self.names = None, None
                return None
            # A directory mtime comes from the kernel's coarse clock: a file added in the same
            # tick as this listing leaves it unchanged. An mtime within MTIME_TICK_NS of now (or
            # ahead of it) is not trusted, and the next call lists again.
            self.dkey = dkey if time.time_ns() - dkey >= MTIME_TICK_NS else None
        names = self.names[:max(0, limit)]
        side = {}
        out = []
        for n in names:
            wav = os.path.join(self.dir, n)
            c = {"wav": wav, "name": n[:-4]}
            try:
                c["size"] = os.path.getsize(wav)
            except OSError:
                c["size"] = None
            path = wav[:-4] + ".json"
            try:
                key = os.stat(path).st_mtime_ns
            except OSError:
                key = None
            old = self.side.get(n)
            d = old[1] if old is not None and old[0] == key else (read_sidecar(path) if key is not None else None)
            # As for the directory: a sidecar rewritten in the same tick keeps its mtime, so an
            # mtime within MTIME_TICK_NS of now (or ahead of it) is never matched next time.
            trusted = key is None or time.time_ns() - key >= MTIME_TICK_NS
            side[n] = (key if trusted else _UNTRUSTED, d)
            if d is not None:
                c["sidecar"] = d
            out.append(c)
        self.side = side
        return out


def read_sidecar(path):
    try:
        with open(path, "rb") as f:
            d = json.loads(f.read(1 << 16))
        return d if isinstance(d, dict) else None
    except (OSError, ValueError):
        return None


def capture_line(c):
    """One line for a capture: start, length, trigger, label (else "unlisted"), window.
    Never a frequency: not the sidecar's khz, not the _<dial>kHz in the file name."""
    d = c.get("sidecar")
    if d is None:
        size = c.get("size")
        secs = f"~{max(0, size - 44) / 16000:.0f} s" if isinstance(size, int) else "?"
        return f"{capture_name(c['name'])}  {secs}, no sidecar (open, or cut off)"
    s = capture_name(c["name"])
    if isinstance(d.get("seconds"), (int, float)):
        s += f"  {d['seconds']:.0f} s"
    if isinstance(d.get("trigger"), str):
        s += f", {d['trigger']}"
    s += ", " + (d["label"] if isinstance(d.get("label"), str) and d["label"].strip() else UNLISTED)
    if isinstance(d.get("window"), int):
        s += f", window {d['window']}"
    if d.get("clock") in ("wwv", "host"):
        s += f", clock {d['clock']}"
    return s


def aplay_path():
    return shutil.which("aplay")


def play(wav, device=None, aplay=None):
    """Start playing wav through ALSA; returns (Popen, None) or (None, error)."""
    if not os.path.isfile(wav):  # before aplay: a missing capture says so on any host
        return None, "no such capture"
    exe = aplay or aplay_path()
    if not exe:
        return None, "aplay not found (alsa-utils)"
    cmd = [exe, "-q"] + (["-D", device] if device else []) + ["--", wav]
    try:
        return subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL), None
    except OSError as e:
        return None, f"aplay: {e}"


# ---- send: a typed message to a 110A burst WAV, files only (stage 6a) -----------------
# gale-tx (docs/gale-tx.md) turns the payload into an 8 kHz WAV and nothing else. Nothing
# here plays it or keys anything: the file waits for stage 6a (a dummy load, later).

TX_MODES = ("600S", "1200S", "2400S")
TX_MAX_CHARS = 160
QUEUED = "queued, not keyed: stage 6a"
TX_TIMEOUT_S = 120.0
# Every typed test message starts with this. Alex, 2026-11-24: "makse sure our test messages
# allways start with DE AAM402". with_test_prefix() adds it; gale-tx's payload files are untouched.
TEST_PREFIX = "DE AAM402"
# The peak level gale-term asks gale-tx for (--level-dbfs), for the Send screen and the Voice
# view. gale-tx's own default (-6 dBFS, tools/gale_tx.py) is left for its other callers. 6a run 6,
# 2026-11-24, into the dummy load: 2400S WAVs at -10 dBFS decoded exact; a 2400S WAV at -6 dBFS
# arrived 8 dB weaker and failed (docs/m8-dummy-load.md, section 7, Run 6).
SEND_LEVEL_DBFS = -10.0


def level_args(level_dbfs=SEND_LEVEL_DBFS):
    """gale-tx's arguments for the peak level: ["--level-dbfs", "-10"]."""
    return ["--level-dbfs", f"{level_dbfs:g}"]


def with_test_prefix(text):
    """text as it is sent: unchanged when it already starts with TEST_PREFIX, else
    TEST_PREFIX, a space, then text."""
    return text if text.startswith(TEST_PREFIX) else f"{TEST_PREFIX} {text}"


def prefixed_text(text):
    """(the text as it is sent, None) or (None, why not): check_text on the text as typed,
    then on with_test_prefix(text)."""
    why = check_text(text)
    if why:
        return None, why
    text = with_test_prefix(text)
    why = check_text(text)
    return (None, f"{why}, with the {TEST_PREFIX} prefix") if why else (text, None)


def gale_tx_path(given=None):
    """The gale-tx to run: --gale-tx as given, else gale-tx on PATH, else ~/.local/bin/gale-tx."""
    if given:
        return given
    return shutil.which("gale-tx") or os.path.expanduser("~/.local/bin/gale-tx")


def gale_tx_found(path):
    return bool(path) and os.path.isfile(path) and os.access(path, os.X_OK)


def check_text(text):
    """None when text can be sent, else why not. Printable ASCII only, at most TX_MAX_CHARS."""
    if not text or not text.strip():
        return "empty message"
    if len(text) > TX_MAX_CHARS:
        return f"at most {TX_MAX_CHARS} characters"
    if any(not " " <= ch <= "~" for ch in text):
        return "printable ASCII only"
    return None


def start_send(gale_tx, tx_dir, text, mode, now=None):
    """Write TX_DIR/<UTC>-<MODE>.bin and start gale-tx on it, to <UTC>-<MODE>.wav, at a
    SEND_LEVEL_DBFS peak.
    The text written is prefixed_text(text). Returns (job, None) or (None, why not);
    job["text"] is the text written. poll_send() finishes the job."""
    if mode not in TX_MODES:
        return None, f"mode {mode}: one of {' '.join(TX_MODES)}"
    text, why = prefixed_text(text)
    if why:
        return None, why
    if not gale_tx_found(gale_tx):
        return None, f"gale-tx not found ({gale_tx})"
    now = time.time() if now is None else now
    try:
        os.makedirs(tx_dir, exist_ok=True)
        stem = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(now)) + "-" + mode
        base, n = os.path.join(tx_dir, stem), 1
        while any(os.path.exists(base + s) for s in (".bin", ".wav", ".json")):
            n += 1
            base = os.path.join(tx_dir, f"{stem}-{n}")
        tmp = os.path.join(tx_dir, "." + os.path.basename(base) + ".bin.tmp")
        with open(tmp, "wb") as f:
            f.write(text.encode("ascii"))
        os.replace(tmp, base + ".bin")
        p = subprocess.Popen([gale_tx, "--waveform", "110a", "--mode", mode, "--in", base + ".bin",
                              "--out", base + ".wav"] + level_args(), stdin=subprocess.DEVNULL,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except OSError as e:
        return None, f"send: {type(e).__name__}: {e}"
    return {"proc": p, "base": base, "mode": mode, "unix": now, "started": time.monotonic(), "text": text}, None


def poll_send(job, timeout_s=TX_TIMEOUT_S):
    """None while gale-tx runs; then (True, "queued ...") with BASE.json written, or
    (False, why). A failed job leaves no file behind."""
    p = job["proc"]
    if p.poll() is None:
        if time.monotonic() - job["started"] < timeout_s:
            return None
        p.kill()
    out, err = p.communicate()
    base = job["base"]
    name = os.path.basename(base)
    summary = None
    if p.returncode == 0:
        try:
            summary = json.loads(out.decode("utf-8", "replace").strip().splitlines()[-1])
        except (ValueError, IndexError):
            summary = None
    if p.returncode != 0 or not isinstance(summary, dict) or not os.path.isfile(base + ".wav"):
        for s in (".bin", ".wav"):
            try:
                os.remove(base + s)
            except OSError:
                pass
        tail = (err.decode("utf-8", "replace").strip().splitlines() or ["no message"])[-1]
        verb = "refused" if p.returncode == 2 else "failed" if p.returncode is not None and p.returncode > 0 else "killed"
        return False, f"gale-tx {verb}: {tail}"[:200]
    rec = {"unix": job["unix"], "waveform": "110A", "mode": job["mode"], "payload_file": name + ".bin",
           "wav": name + ".wav", "state": QUEUED, "gale_tx": summary}
    tmp = os.path.join(os.path.dirname(base), "." + name + ".json.tmp")
    try:
        with open(tmp, "w") as f:
            f.write(json.dumps(rec) + "\n")
        os.replace(tmp, base + ".json")
    except OSError as e:
        return False, f"send: {type(e).__name__}: {e}"
    return True, f"{name}.wav {QUEUED}"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--control", help="ale-scan's control socket")
    ap.add_argument("--captures", help="capture directory (for list and play)")
    ap.add_argument("--audio-device", help="ALSA device for play (aplay -D)")
    ap.add_argument("command", nargs="+", help="status | hold W [S] | release | record CH S | plan NAME | list | play N")
    a = ap.parse_args(argv)
    cmd = a.command
    if cmd[0] == "list":
        caps = list_captures(a.captures or ".", 50)
        if caps is None:
            print("no capture directory", file=sys.stderr)
            return 1
        for i, c in enumerate(caps):
            print(f"{i:3d} {capture_line(c)}")
        return 0
    if cmd[0] == "play":
        caps = list_captures(a.captures or ".", 50) or []
        try:
            c = caps[int(cmd[1])]
        except (IndexError, ValueError):
            print("play N: N from list", file=sys.stderr)
            return 2
        p, err = play(c["wav"], a.audio_device)
        if err:
            print(err, file=sys.stderr)
            return 1
        return p.wait()
    r = send_command(a.control, " ".join(cmd))
    print(json.dumps(r))
    return 0 if r.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
