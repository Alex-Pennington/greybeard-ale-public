#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""The one rule choice 6 applies to a miss on the air that is link quality (#190).

Alex, 2026-12-10: "file the failure as link quality to be tested but not failed until tested on air." The
Gangleri-Har dummy-load link is thin; a step that misses because the far end could not decode what was sent is
logged, cites #190, and does not fail the run. Every other failure fails exactly as it did.

A miss counts as link quality only with both of these, read from the stations (never from the step's own failure):
  (a) the sender keyed: gale-key's key count rose, the controller recorded the payload keyed, or the 857Draws unit
      logged a PTT on for a send in the step's window;
  (b) the receiver had nothing decodable for it: its decoder delivered fewer bursts (events.jsonl of
      tools/live_110a.py), or logged no called-side outcome for an ALE call (the controller's status.ale.last), than the
      step sent in the window. The evidence names what it logged: a quality-gate rejection, a sync with no delivery, or
      no decode at all.
A burst the receiver's own check decoder decoded otherwise on the same audio counts as nothing decodable: two
decoders disagreeing on one recording is noise on the air, not a wrong send (choice 6 run 20261211T094419Z).
A refusal, a send that did not key, a decode with the wrong bytes that its check agreed with or did not read (a burst
delivered for every send), a crash or a screen step failing is not link quality: judge() returns None and the step
fails.

Use: w = Watch(sender, receiver); w.begin() before the send; after a miss, w.judge(what, expected=N) gives the
line to print (line()) or None. Station reads go through Probe, which the tests replace.
"""
import json
import os
import socket
import subprocess
import time

ISSUE = 190
PREFIX = f"LINK QUALITY (to test on air, #{ISSUE}): "
SLACK_BEFORE_S = 3.0   # the stations' clocks are disciplined to the Pi; a few seconds of room before the window
SLACK_AFTER_S = 5.0


def line(pair, what, evidence):
    """The one line a link quality miss prints: LINK QUALITY (to test on air, #190): <station pair>: <what>: <evidence>."""
    return f"{PREFIX}{pair}: {what}: {evidence}"


def is_line(text):
    return str(text).startswith(PREFIX)


def lines_in(text):
    """Every link quality line in a step's output, in order (the menu's summary lists them)."""
    return [ln.rstrip() for ln in str(text).splitlines() if ln.startswith(PREFIX)]


# The station side: one python3 -I script, run on the station (locally when this host is that station). It reads only:
#   mark          -> {"t", "key_used", "payloads", "orders", "ale_called", "ale_levels"}: gale-key's key count, the 857Draws
#                    unit's orders, the called-side ALE outcomes and the ALE frames measured (the controller's status)
#   window T0 T1  -> {"bursts", "carriers", "gate"}: the live decoder's events in [T0, T1] and the modem's
#                    quality-gate lines for the rejected bursts
STATION_PY = r'''
import glob, json, os, socket, sys, time
mode = sys.argv[1]
home = os.path.expanduser("~/greybeard-ale")

def ctl_status():
    try:
        s = socket.socket(socket.AF_UNIX)
        s.settimeout(10)
        s.connect("/run/gale-rx/control.sock")
        s.sendall(b'{"cmd":"status"}\n')
        b = b""
        while not b.endswith(b"\n"):
            c = s.recv(1 << 20)
            if not c:
                break
            b += c
        return json.loads(b)
    except (OSError, ValueError):
        return {}

def tail(path, n):
    with open(path, "rb") as f:
        f.seek(0, 2)
        size = f.tell()
        f.seek(max(0, size - n))
        return f.read().decode("utf-8", "replace").splitlines()

if mode == "mark":
    st = ctl_status()
    cap = st.get("key_cap") if isinstance(st.get("key_cap"), dict) else {}
    payloads = {} if st.get("ok") is True and isinstance(st.get("last"), list) else None
    orders = []
    for e in st.get("last") or []:
        ut = e.get("unit_times") if isinstance(e, dict) else None
        if payloads is not None and isinstance(e, dict) and e.get("send"):
            sha = e.get("sha256")
            if isinstance(sha, str) and len(sha) == 64:
                payloads[sha[:12]] = e.get("result") if sha[:12] not in payloads else None
        if isinstance(ut, dict) and ut.get("order"):
            orders.append([ut["order"], ut.get("ptt_on")])
    ale = st.get("ale") if isinstance(st.get("ale"), dict) else {}
    called = [str(e.get("at")) for e in ale.get("last") or [] if isinstance(e, dict) and e.get("role") == "called"]
    levels = [x["at"] for x in ale.get("rx_level") or [] if isinstance(x, dict) and isinstance(x.get("at"), (int, float))]
    print(json.dumps({"t": time.time(), "key_used": cap.get("used"), "payloads": payloads,
                      "orders": orders, "ale_called": called,
                      "ale_levels": levels, "ale": bool(ale)}))
    sys.exit(0)

t0, t1 = float(sys.argv[2]), float(sys.argv[3])
paths = glob.glob(os.path.join(home, "local", "live-110a", "*", "events.jsonl"))
if not paths:
    print(json.dumps({"bursts": None, "carriers": None, "gate": {}}))
    sys.exit(0)
d = os.path.dirname(paths[0])
bursts, carriers, checks = [], 0, {}
pending = {}
refused = "live modem did not verify the burst ("
for ln in tail(paths[0], 3 << 20):
    try:
        e = json.loads(ln)
    except ValueError:
        continue
    w = e.get("wall")
    if e.get("event") == "check" and isinstance(w, (int, float)) and "other bytes" in str(e.get("why") or ""):
        checks.setdefault(e.get("burst"), []).append((w, str(e.get("why"))[:200]))
    if not isinstance(w, (int, float)) or not t0 <= w <= t1:
        continue
    if e.get("event") == "carrier":
        carriers += 1
    elif e.get("event") == "burst":
        bursts.append({"burst": e.get("burst"), "rate": e.get("rate"), "bytes": e.get("bytes"),
                       "waveform": e.get("waveform"), "verdict": e.get("modem_verdict"), "wall": w})
        pending[e.get("burst")] = bursts[-1]
    elif e.get("event") == "feed":
        b = pending.pop(e.get("burst"), None)
        why = str(e.get("why") or "")
        # Only a modem verification refusal is evidence of a miss, never a feed error.
        if b and e.get("ok") is False and why.startswith(refused) and why.endswith(")"):
            b["verdict"] = why[len(refused):-1]
# The receiver's check decoder, run on the same audio a little later, decoded other bytes than the live decoder
# delivered: noise on the air (a wrong send would decode the same wrong bytes twice). Its burst, within 60 s after.
for b in bursts:
    b["check"] = next((why for cw, why in checks.get(b["burst"], []) if b["wall"] <= cw <= b["wall"] + 60), None)
gate = {}
need = {b["burst"] for b in bursts if not b["bytes"]}
if need:
    try:
        for ln in tail(os.path.join(d, "modem.log"), 1 << 20):
            for n in need:
                if f"burst {n} block" in ln and "below the quality gate" in ln:
                    gate[str(n)] = ln.split("rx: ", 1)[-1][:240]
    except OSError:
        pass
print(json.dumps({"bursts": bursts, "carriers": carriers, "gate": gate}))
'''


def run_on(station, mode, *args, run=subprocess.run):
    """The station side's JSON for a mode, or None when it cannot be read: locally when this host is the station,
    else over ssh with the runner's own key."""
    here = socket.gethostname().split(".")[0] == station
    argv = ["python3", "-I", "-", mode, *map(str, args)]
    if not here:
        argv = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", station, *argv]
    try:
        p = run(argv, input=STATION_PY, capture_output=True, text=True, timeout=60)
        return json.loads((p.stdout or "").strip().splitlines()[-1])
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return None


class Probe:
    """The reads a verdict rests on. The tests replace it."""

    def __init__(self, run=subprocess.run):
        self.run = run

    def mark(self, station):
        return run_on(station, "mark", run=self.run)

    def window(self, station, t0, t1):
        return run_on(station, "window", f"{t0:.3f}", f"{t1:.3f}", run=self.run)


def _keyed(before, after, payload=None):
    """Words for the sender's keys between the two marks, or None: a count rise, a new keyed payload or a new unit PTT on."""
    if not isinstance(before, dict) or not isinstance(after, dict):
        return None
    a, b = before.get("key_used"), after.get("key_used")
    if isinstance(a, int) and isinstance(b, int) and not isinstance(a, bool) and b > a:
        return f"gale-key's key count rose {a} to {b}"
    # An older key can age out of the rolling hour during the wait. Require a new result for this DEC id.
    old, new = before.get("payloads"), after.get("payloads")
    if payload and isinstance(old, dict) and payload not in old and isinstance(new, dict) and new.get(payload) == "keyed":
        return f"the controller recorded DEC-{payload} keyed"
    seen = {o[0] for o in before.get("orders") or []}
    ptt = [o for o in after.get("orders") or [] if o[0] not in seen and o[1]]
    if ptt:
        return f"the 857Draws unit logged PTT on for {len(ptt)} send(s), the first ordered {ptt[0][0]}"
    return None


def _heard(win, expected):
    """(delivered, words): how many bursts the receiver's decoder delivered in the window, and what it logged for the
    rest. Words are None when the decoder could not be read."""
    if not isinstance(win, dict) or win.get("bursts") is None:
        return None, None
    bursts = win["bursts"]
    ok = [b for b in bursts if isinstance(b.get("bytes"), int) and b["bytes"] > 0 and b.get("verdict") in (None, "accepted")
          and not b.get("check")]
    bad = [b for b in bursts if b not in ok]
    if len(ok) >= expected:
        return len(ok), None
    gate = win.get("gate") or {}
    if bad:
        parts = []
        for b in bad[:3]:
            waveform = b.get("waveform") or "110A"
            if waveform == "110B-AppC":
                waveform = "App C"
            label = f"its {waveform} decoder logged burst {b.get('burst')} ({b.get('rate')} bps)"
            if isinstance(b.get("bytes"), int) and b["bytes"] > 0:
                if b.get("verdict") not in (None, "accepted"):
                    why = "no EOM" if b["verdict"] == "no-eom" else b["verdict"]
                    parts.append(f"{label} synced, decoded {b['bytes']} bytes, {why}: not verified")
                else:
                    parts.append(f"{label} delivered {b['bytes']} bytes its own check decoder decoded otherwise "
                                 f"on the same audio (noise): {b['check']}")
                continue
            why = gate.get(str(b.get("burst")))
            parts.append(f"{label} synced and delivered no bytes"
                         + (f": {why}" if why else f" (modem verdict {b.get('verdict')})"))
        return len(ok), "; ".join(parts)
    if win.get("carriers"):
        return len(ok), f"its decoder saw {win['carriers']} carrier(s) and no burst delivered"
    return len(ok), "its decoder logged no carrier and no burst in the window"


def _ale_heard(before, after, since):
    """What the receiver's ALE controller logged for a call that never linked, or None when it did log the call (a
    called-side outcome new since the first mark) or could not be read."""
    if not isinstance(before, dict) or not isinstance(after, dict) or not before.get("ale") or not after.get("ale"):
        return None
    old = set(before.get("ale_called") or [])
    if [x for x in after.get("ale_called") or [] if x not in old]:
        return None
    frames = [x for x in after.get("ale_levels") or [] if x >= since]
    if frames:
        return f"its ALE controller measured {len(frames)} frame(s) over its floor and logged no call: nothing decodable"
    return "its ALE controller measured no frame and logged no call"


class Watch:
    """One send's window: begin() before the sender keys, judge() after the step missed."""

    def __init__(self, sender, receiver, probe=None, clock=time.time):
        self.sender, self.receiver, self.probe, self.clock = sender, receiver, probe or Probe(), clock
        self.t0 = self.s0 = self.r0 = None

    def begin(self):
        self.t0 = self.clock()
        self.s0 = self.probe.mark(self.sender)
        self.r0 = self.probe.mark(self.receiver)
        return self

    def judge(self, what, expected=1, kind="110a", t1=None, payload=None):
        """The link quality line for a miss, or None (the step fails). expected: the sends of this window the receiver
        should have delivered (bursts, or ALE words for kind "ale")."""
        if self.t0 is None:
            return None
        t1 = self.clock() if t1 is None else t1
        keyed = _keyed(self.s0, self.probe.mark(self.sender), payload)
        if keyed is None:
            return None
        pair = f"{self.sender} to {self.receiver}"
        if kind == "ale":
            heard = _ale_heard(self.r0, self.probe.mark(self.receiver), self.t0 - SLACK_BEFORE_S)
            if heard is None:
                return None
        else:
            win = self.probe.window(self.receiver, self.t0 - SLACK_BEFORE_S, t1 + SLACK_AFTER_S)
            delivered, heard = _heard(win, expected)
            if heard is None:
                return None
        return line(pair, what, f"{self.sender} keyed ({keyed}); {self.receiver}: {heard}")
