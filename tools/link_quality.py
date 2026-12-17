#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""The one rule choice 6 applies to a miss on the air that is link quality (#190).

Alex, 2026-12-10: "file the failure as link quality to be tested but not failed until tested on air." The
Gangleri-Har dummy-load link is thin; a step that misses because the far end could not decode what was sent is
logged, cites #190, and does not fail the run. Every other failure fails exactly as it did.

A miss counts as link quality only with both of these, read from the stations (never from the step's own failure):
  (a) the sender keyed: gale-key's last key timestamp rose, the controller recorded the payload keyed, the 857Draws unit
      logged a PTT on, or the peer confirmed the ARQ keys in the step's window;
  (b) the receiver delivered fewer bursts than expected (live_110a events.jsonl or the live-110d journal)
      or logged no called-side outcome for an ALE call (the controller's status.ale.last).
      A 110D miss requires a matching WID and a payload attempt ending in lost-sync or no-eom.
      The evidence names what it logged: a quality-gate rejection, a sync with no delivery, or no decode at all.
A burst the receiver's own check decoder decoded otherwise on the same audio counts as nothing decodable: two
decoders disagreeing on one recording is noise on the air, not a wrong send (choice 6 run 20261211T094419Z).
For a payload-mode timeout, a burst in that mode with EOM and a different SHA-256 from the sent DEC id also
counts as a miss. A silent matrix send needs an earlier same-waveform burst and the same decoder alive
through the window. Deferred review requires a later burst too.
A matching decode with a missing core row, a refusal, a send that did not key, a crash or a
screen step failing still fails.

Use: w = Watch(sender, receiver); w.begin() before the send; after a miss, w.judge(what, expected=N) gives the
line to print (line()) or None. Station reads go through Probe, which the tests replace.
"""
import json
import os
import re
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
#   versions      -> the two commits from the current deploy manifest
#   mark          -> {"t", "key_used", "payloads", "orders", "ale_called", "ale_levels"}: gale-key's last key timestamp, the 857Draws
#                    unit's orders, the called-side ALE outcomes and the ALE frames measured (the controller's status)
#   arq T0 T1     -> live-burst, arq-withheld and arq-frame-done records in the exchange
#   110d T0 T1    -> standalone decoder bursts from the journal, plus controller diagnostics
#   window T0 T1  -> {"bursts", "carriers", "gate"}: the live decoder's events in [T0, T1] and the modem's
#                    quality-gate lines for the rejected bursts, plus an optional zero-byte gale-rx live_miss
STATION_PY = r'''
import datetime, glob, json, os, socket, sys, time
mode = sys.argv[1]
home = os.path.expanduser("~/greybeard-ale")

def ctl_status(path="/run/gale-rx/control.sock"):
    try:
        s = socket.socket(socket.AF_UNIX)
        s.settimeout(10)
        s.connect(path)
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

if mode == "versions":
    with open("/var/lib/greybeard-ale/deploy-manifest.json") as f:
        checkouts = json.load(f)["checkouts"]
    print(json.dumps({"ale": checkouts["greybeard-ale"]["commit"],
                      "core": checkouts["phoenix_nest_mars"]["commit"]}))
    sys.exit(0)

if mode == "mark":
    st = ctl_status()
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
    print(json.dumps({"t": time.time(), "key_used": ctl_status("/run/gale-key/key.sock").get("last_key_ns"), "payloads": payloads,
                      "orders": orders, "ale_called": called,
                      "ale_levels": levels, "ale": bool(ale)}))
    sys.exit(0)

t0, t1 = float(sys.argv[2]), float(sys.argv[3])
rx_log = os.path.expanduser("~/.local/share/greybeard-ale/private/rx-sched/gale-rx.log")
if mode == "arq":
    events = []
    for ln in tail(rx_log, 1 << 20):
        try:
            e = json.loads(ln)
            if e.get("event") not in ("live-burst", "arq-withheld", "arq-frame-done"):
                continue
            at = datetime.datetime.fromisoformat(e["t"].replace("Z", "+00:00")).timestamp()
        except (ValueError, KeyError, AttributeError):
            continue
        if t0 <= at <= t1:
            events.append(dict(at=at, **{k: e.get(k) for k in ("event", "t", "ok", "to", "why", "bytes")}))
    print(json.dumps(events))
    sys.exit(0)

def live_pid(start):
    # The start event names the modem child. Reject zombies and PID reuse.
    pid = start.get("modem_pid")
    if type(pid) is not int or pid <= 0 or time.time() < t1:
        return None
    try:
        with open(f"/proc/{pid}/stat") as f:
            fields = f.read().rsplit(")", 1)[1].split()
        age = time.clock_gettime(time.CLOCK_BOOTTIME) - int(fields[19]) / os.sysconf("SC_CLK_TCK")
        if fields[0] not in ("Z", "X") and time.time() - age <= start["wall"]:
            return pid
    except (OSError, ValueError, IndexError):
        pass
    return None

def journal_110d():
    import subprocess
    # live_110d prints JSON without wall times. Let the journal bound the window.
    try:
        result = subprocess.run(
            ["journalctl", "--no-pager", "-q", "-o", "cat", "-u", "gale-live-110d.service",
             "-u", "gale-live-110d-ft897d.service", "--since", "@" + sys.argv[2], "--until", "@" + sys.argv[3]],
            check=True, capture_output=True, text=True)
    except (OSError, ValueError, subprocess.CalledProcessError):
        return None
    bursts = []
    for ln in result.stdout.splitlines():
        if not ln.startswith("{"):
            continue
        try:
            rec = json.loads(ln)
        except ValueError:
            return None
        if rec.get("event") == "burst":
            bursts.append({k: rec.get(k) for k in ("wid", "complete", "eom", "bytes", "end_reason",
                                                   "snr_db", "quality_db")})
    return bursts

paths = [] if mode == "110d" else glob.glob(os.path.join(home, "local", "live-110a", "*", "events.jsonl"))
d = os.path.dirname(paths[0]) if paths else None
bursts, carriers, checks = [], 0, {}
pending = {}
before, after = {}, {}
instance = {}
refused = "live modem did not verify the burst ("
for ln in tail(paths[0], 3 << 20) if paths else ():
    try:
        e = json.loads(ln)
    except ValueError:
        continue
    w = e.get("wall")
    if e.get("event") == "check" and isinstance(w, (int, float)) and "other bytes" in str(e.get("why") or ""):
        checks.setdefault(e.get("burst"), []).append((w, str(e.get("why"))[:200]))
    if not isinstance(w, (int, float)):
        continue
    if e.get("event") in ("start", "stop"):
        instance = e if w <= t0 and e["event"] == "start" else {}
        if w <= t1:
            before.clear()
        elif before:
            # Never pair the earlier decoder with a later instance.
            before = {k: v for k, v in before.items() if k in after}
    # A burst belongs to the send at carrier onset. Keep its completion wall for the later check.
    at = w
    if e.get("event") == "burst":
        at = next((e[k] for k in ("carrier_wall", "carrier_sample_utc") if type(e.get(k)) in (int, float)), w)
        pending.pop(e.get("burst"), None)
        wave = e.get("waveform")
        if (isinstance(wave, str) and type(e.get("burst")) is int and isinstance(e.get("mode"), str)
                and e["mode"].isalnum() and not e["mode"].isdigit()):
            neighbour = [at, e["burst"], e["mode"]]
            if at < t0 and w < t0:
                before[wave] = neighbour
            elif at > t1 and wave in before:
                after.setdefault(wave, neighbour)
    # A feed verdict follows its pending burst even when decoding finished after t1.
    if e.get("event") != "feed" and not t0 <= at <= t1:
        continue
    if e.get("event") == "carrier":
        carriers += 1
    elif e.get("event") == "burst":
        bursts.append({"burst": e.get("burst"), "rate": e.get("rate"), "bytes": e.get("bytes"), "mode": e.get("mode"),
                       "eom": e.get("eom"), "sha256": e.get("sha256"),
                       "waveform": e.get("waveform"), "ok": e.get("ok"), "verdict": e.get("modem_verdict"), "wall": w})
        if mode == "arq-data":
            bursts[-1].update(sample=e.get("carrier_sample_utc"), snr_db=e.get("snr_db"))
        pending[e.get("burst")] = bursts[-1]
    elif e.get("event") == "feed":
        b = pending.pop(e.get("burst"), None)
        why = str(e.get("why") or "")
        # Only a modem verification refusal is evidence of a miss, never a feed error.
        if b and e.get("ok") is False and why.startswith(refused) and why.endswith(")"):
            b["verdict"] = why[len(refused):-1]
            b["ok"] = False
        elif b and e.get("ok") is False and why == "the burst carries no bytes":
            b["ok"] = False
# The receiver's check decoder, run on the same audio a little later, decoded other bytes than the live decoder
# delivered: noise on the air (a wrong send would decode the same wrong bytes twice). Its burst, within 60 s after.
for b in bursts:
    b["check"] = next((why for cw, why in checks.get(b["burst"], []) if b["wall"] <= cw <= b["wall"] + 60), None)
gate = {}
need = {b["burst"] for b in bursts if not b["bytes"]}
if mode == "arq-data":
    # The live decoder may leave SNR to the receiver's measurement of the same carrier.
    # Diagnostics only: a missing store or measurement cannot change the verdict.
    rejected = [b for b in bursts if b["verdict"] == "quality-rejected"]
    need.update(b["burst"] for b in rejected)
    if rejected:
        import sqlite3
        from contextlib import closing
        sys.path.insert(0, os.path.join(home, "tools"))
        try:
            import burst_meta, gale_rx
            conf = gale_rx.load_conf(gale_rx.private_dir())
            with closing(burst_meta.database(gale_rx, conf, read=True)) as db:
                for b in rejected:
                    if b["snr_db"] is None and type(b["sample"]) in (float, int):
                        rows = db.execute("SELECT snr_db FROM bursts WHERE utc=? AND source='live' "
                                          "AND direction='rx' AND decoded=0 AND mode=?",
                                          (burst_meta.utc(b["sample"]), b["mode"])).fetchall()
                        if len(rows) == 1:
                            b["snr_db"] = rows[0][0]
        except (ImportError, OSError, ValueError, sqlite3.Error):
            pass
if need:
    try:
        for ln in tail(os.path.join(d, "modem.log"), 1 << 20):
            for n in need:
                if f"burst {n} block" in ln and "below the quality gate" in ln:
                    gate[str(n)] = ln.split("rx: ", 1)[-1][:240]
    except OSError:
        pass
win = {"bursts": bursts if paths else None, "carriers": carriers if paths else None, "gate": gate}
if len(paths) == 1 and before and not bursts and not carriers:
    win.update(before=before, after=after)
    if instance:
        win["live_pid"] = live_pid(instance)
# gale-rx logs the result separately. A socket or core refusal also says ok=False.
def read_controller():
    check_miss = not bursts or bool(need)
    measurements = {}
    try:
        for ln in reversed(tail(rx_log, 1 << 20)):
            try:
                e = json.loads(ln)
                if not isinstance(e, dict) or e.get("event") not in ("live-burst", "appd-meta"):
                    continue
                at = datetime.datetime.fromisoformat(e["t"].replace("Z", "+00:00")).timestamp()
            except (ValueError, KeyError, AttributeError):
                continue
            if e["event"] == "appd-meta":
                if isinstance(e.get("mode"), str) and type(e.get("carrier_sample_utc")) in (int, float):
                    measurements[e["mode"], e["carrier_sample_utc"]] = {
                        k: e[k] for k in ("level_dbfs", "floor_dbfs", "snr_db", "sinad_db")
                        if type(e.get(k)) in (int, float)}
                continue
            if not t0 <= at <= t1 or (d and e.get("radio") != os.path.basename(d)):
                continue
            # Standalone 110D feeds gale-rx directly. Diagnostics only, never
            # count these records as decoder bursts or link-quality evidence.
            if e.get("waveform") == "110D" and e.get("eom") is True:
                fields = ("mode", "bytes", "sha256", "delivered", "burst", "lag_s", "carrier_sample_utc",
                          "snr_db", "evm_db", "input_level_dbfs", "wid", "modem_lines_skipped", "rate", "bf")
                win.setdefault("appd", []).append({k: e.get(k) for k in fields})
            if not check_miss:
                continue
            win.pop("before", None)
            win.pop("after", None)
            if e.get("ok") is not False:
                continue
            n = e.get("burst")
            if type(n) is not int or e.get("bytes") != 0 or e.get("why") not in (
                    "the burst carries no bytes", refused + "decode-failed)", refused + "quality-rejected)"):
                continue
            if n in need:
                for b in bursts:
                    if b["burst"] == n and not b["bytes"]:
                        b["ok"] = False
                check_miss = False
                continue
            win["live_miss"] = {"burst": n, "waveform": e.get("waveform"), "ok": False, "bytes": 0}
            check_miss = False
        for rec in win.get("appd", []):
            if isinstance(rec["mode"], str) and type(rec["carrier_sample_utc"]) in (int, float):
                rec["burst_meta"] = measurements.get((rec["mode"], rec["carrier_sample_utc"]), {})
    except OSError:
        win.pop("before", None)
        win.pop("after", None)
        win.pop("live_pid", None)
read_controller()
if mode == "110d":
    win["bursts"] = journal_110d()
print(json.dumps(win))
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

    def arq_events(self, station, t0, t1):
        return run_on(station, "arq", t0, t1, run=self.run)

    def window(self, station, t0, t1, kind="110a"):
        mode = kind if kind in ("110d", "arq-data") else "window"
        return run_on(station, mode, f"{t0:.3f}", f"{t1:.3f}", run=self.run)


def _keyed(before, after, payload=None):
    """Words for the sender's keys between the two marks, or None: a new key timestamp, a new keyed payload or a new unit PTT on."""
    if not isinstance(before, dict) or not isinstance(after, dict):
        return None
    a, b = before.get("key_used"), after.get("key_used")
    if isinstance(a, int) and isinstance(b, int) and not isinstance(a, bool) and b > a:
        return f"gale-key's last key timestamp rose {a} to {b}"
    # Require a new result for this DEC id.
    old, new = before.get("payloads"), after.get("payloads")
    if payload and isinstance(old, dict) and payload not in old and isinstance(new, dict) and new.get(payload) == "keyed":
        return f"the controller recorded DEC-{payload} keyed"
    seen = {o[0] for o in before.get("orders") or []}
    ptt = [o for o in after.get("orders") or [] if o[0] not in seen and o[1]]
    if ptt:
        return f"the 857Draws unit logged PTT on for {len(ptt)} send(s), the first ordered {ptt[0][0]}"
    return None


def sender_proof(mark, payload):
    """Keep only the inputs to _keyed for this send in its private citation."""
    results = mark.get("payloads")
    payloads = None
    if isinstance(results, dict):
        payloads = {payload: results[payload]} if payload in results else {}
    return dict(key_used=mark.get("key_used"), orders=mark.get("orders"), payloads=payloads)


def _heard(win, expected, arq_data=False):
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
        for b in (bad if arq_data else bad[:3]):
            waveform = b.get("waveform") or "110A"
            if waveform == "110B-AppC":
                waveform = "App C"
            label = f"its {waveform} decoder logged burst {b.get('burst')}"
            if b.get("rate") is not None:
                label += f" ({b['rate']} bps)"
            if arq_data and b.get("snr_db") is not None:
                label += f" (SNR {b['snr_db']} dB)"
            if arq_data and b.get("verdict") == "quality-rejected":
                why = gate.get(str(b.get("burst")))
                parts.append(f"{label} quality-rejected" + (f": {why}" if why else ""))
                continue
            if b.get("ok") is False and b.get("bytes") in (None, 0):
                parts.append(f"{label} ok=False, no bytes")
                continue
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


def _heard_110d(win, expected, mode):
    """Only a matching WID with attempted payload bytes proves a sync loss."""
    match = re.fullmatch(r"D([0-9]|1[0-3])[USML]", mode or "")
    if not match or not isinstance(win.get("bursts"), list):
        return None
    wid = int(match[1])
    bursts = [b for b in win["bursts"] if isinstance(b, dict) and type(b.get("wid")) is int and b["wid"] == wid]
    complete = sum(b.get("complete") is True or b.get("eom") is True for b in bursts)
    missed = [b for b in bursts if b.get("complete") is False and b.get("eom") is False
              and type(b.get("bytes")) is int and b["bytes"] > 0 and b.get("end_reason") in ("lost-sync", "no-eom")]
    if complete >= expected or not missed:
        return None
    last = missed[-1]
    return (f"its 110D decoder synced {len(missed) + complete} burst(s) of WID {wid}, "
            f"{complete} complete of {expected} expected, last miss end_reason={last['end_reason']}, "
            f"snr_db={last.get('snr_db')}, quality_db={last.get('quality_db')}")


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


def payload_waveform(mode):
    return "110B-AppC" if mode.startswith("C") else "110D" if mode.startswith("D") else "110A"


def silent_payload(win, sender, receiver, what, keyed, mode, run_start=0, *, step=False):
    """Only the immediate judge may substitute process evidence for the later burst."""
    wave = payload_waveform(mode)
    if not win or win.get("bursts") != [] or win.get("carriers") != 0 or win.get("live_miss"):
        return None
    left = win.get("before", {}).get(wave)
    right = win.get("after", {}).get(wave)
    if not left or left[0] < run_start or not keyed:
        return None
    pid = win.get("live_pid")
    if right and right[1] > left[1]:
        evidence = f"between burst {left[1]} ({left[2]}) and burst {right[1]} ({right[2]})"
    elif step and run_start > 0 and not right and type(pid) is int and pid > 0:
        evidence = f"after burst {left[1]} ({left[2]}), PID {pid} alive throughout"
    else:
        return None
    return line(f"{sender} to {receiver}", what,
                f"{sender} keyed ({keyed}); {receiver}: its {wave} decoder logged no burst in the send window {evidence}")


def _sleep_within_slack(s):
    if 0 < s <= SLACK_AFTER_S:
        time.sleep(s)


class Watch:
    """One send's window: begin() before the sender keys, judge() after the step missed."""

    def __init__(self, sender, receiver, probe=None, clock=time.time, matrix_start=None):
        self.sender, self.receiver, self.probe, self.clock = sender, receiver, probe or Probe(), clock
        self.matrix_start, self.silent_proof = matrix_start, None
        self.t0 = self.s0 = self.r0 = None

    def begin(self):
        self.t0 = self.clock()
        self.s0 = self.probe.mark(self.sender)
        self.r0 = self.probe.mark(self.receiver)
        return self

    def judge_clip(self, what, payload, sent_ms, end_ms):
        """(line, failure reason) for one clip in a multi-send walk. Counts and PTT span other clips."""
        if not (type(sent_ms) is int and type(end_ms) is int and 0 < sent_ms < end_ms):
            return None, "missing send window"
        after = self.probe.mark(self.sender)
        old = (self.s0 or {}).get("payloads")
        new = (after or {}).get("payloads")
        if not (payload and isinstance(old, dict) and payload not in old
                and isinstance(new, dict) and new.get(payload) == "keyed"):
            return None, f"no proof {self.sender} keyed this clip (DEC-{payload})"
        win = self.probe.window(self.receiver, sent_ms / 1000 - SLACK_BEFORE_S, end_ms / 1000)
        delivered, heard = _heard(win, 1)
        if delivered is None:
            return None, f"missing decoder evidence from {self.receiver}"
        if delivered:
            return None, f"{self.receiver} delivered {delivered} burst(s) in this send's window"
        return line(f"{self.sender} to {self.receiver}", what,
                    f"{self.sender} keyed (the controller recorded DEC-{payload} keyed); {self.receiver}: {heard}"), None

    def arq_key_proof(self, keys, end):
        # radio_done records key_at only for the same keyed result that gale-rx
        # logs as arq-frame-done ok=True. Orders alone never prove a key.
        if not all(order is not None and done is not None and self.t0 <= order <= done <= end
                   for order, _, done in keys):
            return None
        if all(key is not None and order <= key <= done for order, key, done in keys):
            return f"status.arq recorded {len(keys)} completed key(s)"
        events = self.probe.arq_events(self.sender, self.t0, end) or []
        # Consume completions in order so queued sends cannot share a key.
        completed = (e["at"] for e in events if e["event"] == "arq-frame-done" and e["ok"] is True)
        if all(any(order <= at <= done for at in completed) for order, _, done in keys):
            return f"arq-frame-done confirmed {len(keys)} key(s)"
        return None

    def judge(self, what, expected=1, kind="110a", t1=None, payload=None, reasons=None, mode=None, row_missing=True,
              arq_keys=None):
        """The link quality line for a miss, or None (the step fails). expected: the sends of this window the receiver
        should have delivered (bursts, or ALE words for kind "ale")."""
        self.payload_detail = None
        self.payload_record = None

        def unproved(reason):
            if reasons is not None:
                reasons.append(reason)
            return None

        if self.t0 is None:
            return unproved("missing link quality window")
        t1 = self.clock() if t1 is None else t1
        sender_mark = self.probe.mark(self.sender)
        keyed = _keyed(self.s0, sender_mark, payload)
        if keyed is None and arq_keys:
            keyed = self.arq_key_proof(arq_keys, t1)
        if keyed is None:
            return unproved(f"no proof {self.sender} keyed")
        pair = f"{self.sender} to {self.receiver}"
        if kind == "ale":
            heard = _ale_heard(self.r0, self.probe.mark(self.receiver), self.t0 - SLACK_BEFORE_S)
            if heard is None:
                return unproved(f"no proof of a missed ALE call at {self.receiver}")
        else:
            if kind in ("payload", "110d") and self.matrix_start:
                # Read only once the trailing clock slack is covered too.
                _sleep_within_slack(t1 + SLACK_AFTER_S - time.time())
            window = (self.receiver, self.t0 - SLACK_BEFORE_S, t1 + SLACK_AFTER_S)
            win = self.probe.window(*window, kind=kind) if kind in ("110d", "arq-data") else self.probe.window(*window)
            if kind == "110d":
                if not isinstance(win, dict):
                    return unproved(f"missing decoder evidence from {self.receiver}")
                if row_missing and payload and mode:
                    for rec in win.get("appd", []):
                        sha, size = rec["sha256"], rec["bytes"]
                        if (rec["mode"] != mode or type(size) is not int or size <= 0
                                or not isinstance(sha, str) or not re.fullmatch("[0-9a-f]{16}", sha)):
                            continue
                        if sha[:12] == payload:
                            self.payload_detail = None
                            self.payload_record = None
                            break
                        if self.payload_detail:  # newest first, but keep looking for a match
                            continue
                        delivered = rec["delivered"]
                        self.payload_record = rec
                        status = f"SIS delivered {delivered}" if type(delivered) is int else "no SIS delivery recorded"
                        self.payload_detail = (f"decoded {size} bytes with EOM, payload mismatch "
                                               f"(DEC-{sha[:12]}, {status})")
                heard = _heard_110d(win, expected, mode)
                if not heard:
                    return unproved(f"no matching incomplete 110D payload at {self.receiver}")
                return line(pair, what, f"{self.sender} keyed ({keyed}); {self.receiver}: {heard}")
            if kind == "payload" and isinstance(win, dict):
                bursts = win.get("bursts") or []
                miss = win.get("live_miss")
                if miss and not bursts:
                    bursts = [miss]
                left = win.get("before", {}).get(payload_waveform(mode)) if mode else None
                # A timestamp change cannot override a refusal for this particular DEC id.
                results = sender_mark.get("payloads") or {}
                if (expected == 1 and row_missing and payload and results.get(payload, "keyed") == "keyed"
                        and left and left[0] >= (self.matrix_start or 0)
                        and win.get("bursts") == [] and not miss and win.get("carriers") == 0):
                    proof = dict(sender=self.sender, receiver=self.receiver, what=what, keyed=keyed,
                                 mode=mode, run_start=self.matrix_start or 0)
                    verdict = silent_payload(win, **proof, step=True)
                    if verdict:
                        return verdict
                    # Freeze the sender evidence so later keys cannot prove this send.
                    if self.matrix_start is not None:
                        self.silent_proof = dict(
                            payload=payload, run_start=self.matrix_start,
                            start=self.t0 - SLACK_BEFORE_S, end=t1 + SLACK_AFTER_S,
                            before=sender_proof(self.s0, payload), after=sender_proof(sender_mark, payload))
                if len(bursts) < expected:
                    return unproved(f"{self.receiver} logged fewer bursts than the payloads sent")
                # The window spans earlier modes. A matching decode rules out a link miss even
                # if another burst in this mode was corrupt.
                if mode and payload:
                    mismatch = None
                    for b in bursts:
                        sha = b.get("sha256")
                        if (b.get("mode") != mode or b.get("eom") is not True
                                or type(b.get("bytes")) is not int or b["bytes"] <= 0
                                or not isinstance(sha, str) or not re.fullmatch(r"[0-9a-f]{64}", sha)):
                            continue
                        if sha[:12] == payload:
                            return unproved(f"{self.receiver} decoded DEC-{payload}")
                        label = f"its {b.get('waveform') or '110A'} decoder logged burst {b.get('burst')}"
                        if b.get("rate") is not None:
                            label += f" ({b['rate']} bps)"
                        mismatch = f"{label} decoded {b['bytes']} bytes with EOM, sha256 {sha[:12]}, sent {payload}"
                    if mismatch:
                        return line(pair, what, f"{self.sender} keyed ({keyed}); {self.receiver}: {mismatch}")
                win = dict(win, bursts=bursts)
            delivered, heard = _heard(win, expected, arq_data=kind == "arq-data")
            if delivered is None:
                return unproved(f"missing decoder evidence from {self.receiver}")
            if heard is None:
                return unproved(f"{self.receiver} delivered {delivered} burst(s), expected {expected}")
        return line(pair, what, f"{self.sender} keyed ({keyed}); {self.receiver}: {heard}")


def judge_send(sender, receiver, what, send, sent, end_ms, probe=None):
    """One round-trip send, bracketed by sender marks. Require an actual burst in this window."""
    start_ms = send.get("start_ms")
    if not (type(start_ms) is int and type(end_ms) is int and 0 < start_ms < end_ms):
        return None, "missing send window"
    before, after = send.get("before"), sent.get("after")
    # Only one new payload between these marks can identify the send.
    old, new = (before or {}).get("payloads"), (after or {}).get("payloads")
    added = new.keys() - old.keys() if isinstance(old, dict) and isinstance(new, dict) else set()
    keyed = _keyed(before, after, added.pop() if len(added) == 1 else None)
    if not keyed:
        return None, f"no proof {sender} keyed this send"
    return judge_keyed(sender, receiver, what, keyed, start_ms / 1000, end_ms / 1000, probe)


def judge_keyed(sender, receiver, what, keyed, start, end, probe, mode=None):
    """One proven key, requiring a logged burst in its own decoder window."""
    win = (probe or Probe()).window(receiver, start, end)
    delivered, heard = _heard(win, 1)
    if delivered is None:
        return None, f"missing decoder evidence from {receiver}"
    if delivered:
        return None, f"{receiver} delivered {delivered} burst(s) in this send's window"
    if not win["bursts"]:
        return None, f"{receiver} logged no burst in this send's window"
    if mode and not any(b.get("mode") == mode and type(b.get("bytes")) is int for b in win["bursts"]):
        return None, f"{receiver} logged no {mode} burst with a byte count in this send's window"
    return line(f"{sender} to {receiver}", what, f"{sender} keyed ({keyed}); {receiver}: {heard}"), None


def stored_miss(row, probe):
    """Only a matching local citation can establish the original sender and window."""
    import mode_table as mt

    mode = row["mode"].split()[0]
    if (row["direction"] not in mt.WAYS or row["radio_pair"] != mt.RADIOS
            or row["mode"] != mt.payload(mode)):
        return None
    match = re.fullmatch(r"(?:local/test-results/)?modes/([a-f0-9]{32}\.jsonl):([1-9]\d*)", row["log"])
    if not match:
        return None
    try:
        with (mt.LOCAL / match[1]).open() as log:
            cited = json.loads(next(ln for i, ln in enumerate(log, 1) if i == int(match[2])))
        proof = cited.pop("silent")
        if cited != row:
            return None
        start, end, run = proof["start"], proof["end"], proof["run_start"]
        payload = proof["payload"]
        keyed = _keyed(proof["before"], proof["after"], payload)
        if (not all(type(t) in (int, float) for t in (run, start, end))
                or not 0 < run <= start < end <= mt.instant(row["utc"]).timestamp() + SLACK_AFTER_S
                or not re.fullmatch("[a-f0-9]{12}", payload)
                or not re.fullmatch(rf"[^\n]*: its core holds the {re.escape(mode)} decode of the bytes sent, "
                                    rf'DEC-{payload}: not within \d+ ms; last seen \{{\s*"row"\s*:\s*"none"\s*\}}',
                                    row["cause"])
                or "content check" in row["cause"] or not keyed
                or (proof["after"].get("payloads") or {}).get(payload, "keyed") != "keyed"):
            return None
    except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError, StopIteration):
        return None
    sender, receiver = mt.PAIR if row["direction"] == mt.WAYS[0] else mt.PAIR[::-1]
    win = probe.window(receiver, start, end)
    wave = payload_waveform(mode)
    if not win or win.get("carriers") != 0:
        return None
    left, right = (win.get(side, {}).get(wave) for side in ("before", "after"))
    if not left or not right or not left[0] < start < end < right[0]:
        return None
    return silent_payload(win, sender, receiver, f"{mode}: the far station's core never held the decode",
                          keyed, mode, run)


def rejudge(argv, probe=None, out=print):
    import argparse
    import contextlib
    import mode_table as mt

    parser = argparse.ArgumentParser(prog="link_quality.py rejudge")
    parser.add_argument("--since", required=True, type=mt.instant, metavar="UTC")
    parser.add_argument("--exclude", default="", help="comma-separated payload modes")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--dry-run", action="store_false", dest="apply", help="preview only (default)")
    action.add_argument("--apply", action="store_true", help="update the mode table and Markdown")
    parser.set_defaults(apply=False)
    args = parser.parse_args(argv)
    excluded = {m.strip().upper() for m in args.exclude.split(",")}
    changes = []
    guard = contextlib.nullcontext()
    if args.apply:
        mt.LOCAL.mkdir(parents=True, exist_ok=True)
        guard = (mt.LOCAL / "table.lock").open("a")
    with guard as lock:
        if lock:
            import test_slot
            test_slot.wait_lock(lock.fileno(), "mode table lock")
        rows = mt.read(mt.TABLE)
        for row in rows.values():
            mode = row["mode"].split()[0]
            if row["result"] != "FAIL" or mt.instant(row["utc"]) < args.since or mode in excluded:
                continue
            # The q10 D8-D12 failure rows span 05:13 through 07:12 UTC.
            # Hold those WIDs until the decoder logs have been checked.
            if ("2026-12-14T05:13:" <= row["utc"] < "2026-12-14T07:13:"
                    and re.fullmatch(r"D(?:8|9|1[012])[USML]", mode)):
                continue
            miss = stored_miss(row, probe or Probe())
            if miss:
                row.update(result="LINK QUALITY", cause=miss)
                mt.validate(row)
                changes.append(f"{row['utc']} {mode} {row['direction']} FAIL -> {miss}")
        if changes and args.apply:
            mt.write_table(mt.TABLE, rows)
    for change in changes:
        out(("" if args.apply else "DRY RUN ") + change)
    out(f"{len(changes)} relabel(s)" + (" applied" if args.apply else " proposed (dry run)"))


if __name__ == "__main__":
    # T3's Playwright walk takes the two marks while it owns the screens.
    import sys
    if sys.argv[1:2] == ["rejudge"]:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        rejudge(sys.argv[2:])
    else:
        print(json.dumps(Probe().mark(sys.argv[1])))
