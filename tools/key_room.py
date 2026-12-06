#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Choice 6's key room: wait, logged, until each station's own controller has room this hour for the keys the run
needs. scripts/test-menu.sh runs it first in choice 6, before --fresh.

  python3 -I tools/key_room.py [--need N] [--max-wait-s S] [--poll-s S] [--service NAME] [--station NAME ...]

--station keeps only the stations named (each a station of STATIONS); the engineering kiosk's keyed choices
(scripts/test-menu.sh) wait for room at the one station they key.

Choice 6, 2026-12-04: the run started 33 minutes after the one before it. Gangleri's gale-key reached its hourly key
cap (120: 55 keys of the run before, 65 of this one) on its 5066 link-made reply in stage 6's second link, and revoked
its standing ALE grant ("the hourly cap is reached"). It refused each of the next six ARQ replies, so Har's node never
heard one and broke the link, and the message never reached Gangleri's core. The kiosk read "room 98 of 120": that is
the core's count over its automatic sources, not the controller's count of every key. So this reads each station's
controller, the one that enforces the cap:
  - gale-key, where it is fitted: its status over its key socket (cap.per_hour and cap.used, every key of the last
    hour, as it counts them and as it reloads them from its key log at start);
  - the station controller, on a radio head that no gale-key keys: its record of the orders to draws-send in the last
    hour (gale_rx.py UNIT_KEYS_FILE), the count its keys_per_hour refusal uses.
Each is held to the run's service table's keys_per_hour too, and to gale-key's ceiling (MAX_KEY_PER_HOUR); the cap is
not changed here. Read only on the stations: nothing is written there, and nothing keys.

The run needs RUN_KEYS at each station. When every station has that room, exit 0. Otherwise it waits, polling, and logs
each change. Where the controller's record gives each key's time (the station controller), it says when the room comes
back, and refuses at once when that is past the wait. Exit 2, naming the station, when the run needs more than a
station's controller allows in an hour, when the wait would pass MAX_WAIT_S, when a station cannot be read at the start,
or when the wait ends without room. It asks nothing (ROADMAP 4.1 rule 13). No call or address is printed.
"""
import argparse
import base64
import datetime
import json
import subprocess
import sys
import time

STATIONS = ("gangleri", "har")
SERVICE = "amateur"  # the run's service (choice 6 runs in amateur)
# The keys choice 6 takes at each station, budgeted from the controllers' own counts per run on 2026-12-04 (gale-key's
# KEY-UP lines on Gangleri, the controller's orders to draws-send on Har): Gangleri 55, 55, 56, 57 and 65; Har 51, 51,
# 52, 53 and 68. The runs of 65 and 68 ended in stage 6's second link, and no run reached stage 7. A stage 6 link keys 7
# at each station ("keys used for ARQ on this link"), and stage 7 is not measured yet; 100 holds both.
RUN_KEYS = 100
MAX_KEY_PER_HOUR = 120  # gale_key.py MAX_KEY_PER_HOUR: no setting and no table raises a cap above it
MAX_WAIT_S = 70 * 60
POLL_S = 30
HOUR_S = 3600

# Run on the station (python3 -I -), read only. Prints one JSON line:
#   {"ok": true, "now": T, "controllers": [{"name", "per_hour", "used", "times"}]}
# times: each counted key's wall-clock time when the controller's record gives them, else null.
READ_PY = r'''
import json, os, socket, sys, time
from base64 import b64decode
ARGS = json.loads(b64decode("__ARGS__"))
def say(**k):
    print(json.dumps(k)); sys.exit(0 if k.get("ok") else 1)
now = time.time()
def table_cap():
    path = os.path.join(ARGS["services_dir"], ARGS["service"] + ".json")
    try:
        with open(path, encoding="utf-8") as f:
            v = json.load(f)["keying"]["keys_per_hour"]
    except (OSError, ValueError, KeyError, TypeError):
        return None, "the %s table's keys_per_hour cannot be read" % ARGS["service"]
    if v is None:
        return None, None
    if not isinstance(v, int) or isinstance(v, bool):
        return None, "the %s table's keys_per_hour is not a number" % ARGS["service"]
    return v, None
tcap, why = table_cap()
if why:
    say(ok=False, why=why)
ceiling = ARGS["ceiling"] if tcap is None else min(tcap, ARGS["ceiling"])
out = []
sock = os.path.expanduser(ARGS["key_sock"])
if os.path.exists(sock):
    rep = None
    for _ in range(3):  # gale-key may drop a request that comes while it is keyed
        try:
            s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            s.settimeout(5)
            s.connect(sock)
            s.sendall(b'{"cmd":"status"}\n')
            buf = b""
            while b"\n" not in buf and len(buf) < 1 << 20:
                d = s.recv(65536)
                if not d:
                    break
                buf += d
            s.close()
            rep = json.loads(buf.split(b"\n", 1)[0].decode("utf-8"))
            break
        except (OSError, ValueError, UnicodeDecodeError):
            time.sleep(1)
    cap = rep.get("cap") if isinstance(rep, dict) else None
    per, used = (cap or {}).get("per_hour"), (cap or {}).get("used")
    if not isinstance(per, int) or not isinstance(used, int):
        say(ok=False, why="gale-key's status gives no hourly key count")
    out.append({"name": "gale-key", "per_hour": min(per, ceiling), "used": used, "times": None})
path = os.path.expanduser(ARGS["unit_keys"])
if os.path.exists(path):
    times = []
    try:
        with open(path, encoding="utf-8") as f:
            for ln in f:
                try:
                    t = json.loads(ln).get("t")
                except (ValueError, AttributeError):
                    continue
                if isinstance(t, (int, float)) and not isinstance(t, bool) and 0 <= now - t < 3600:
                    times.append(t)
    except (OSError, UnicodeDecodeError) as e:
        say(ok=False, why="the station controller's key record cannot be read (%s)" % type(e).__name__)
    if tcap is not None:  # the station controller holds a radio head to its table's keys_per_hour alone
        out.append({"name": "station controller", "per_hour": ceiling, "used": len(times), "times": sorted(times)})
if not out:
    say(ok=False, why="neither gale-key nor the station controller's key record is there to read")
say(ok=True, now=now, controllers=out)
'''

READ_ARGS = {"key_sock": "/run/gale-key/key.sock",
             "unit_keys": "~/.local/share/greybeard-ale/private/rx-sched/unit-keys.jsonl",
             "services_dir": "/etc/greybeard-ale/services", "ceiling": MAX_KEY_PER_HOUR}


def read_script(service, args=None):
    a = dict(READ_ARGS, **(args or {}), service=service)
    return READ_PY.replace("__ARGS__", base64.b64encode(json.dumps(a).encode()).decode())


def read_station(station, service, run=subprocess.run):
    """The station's controllers' hourly key counts, over ssh: READ_PY's JSON answer ({"ok": ...})."""
    argv = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", station, "python3", "-I", "-"]
    try:
        p = run(argv, input=read_script(service), capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired:
        return {"ok": False, "why": "no answer in 60 s"}
    try:
        return json.loads((p.stdout or "").strip().splitlines()[-1])
    except (ValueError, IndexError):
        return {"ok": False, "why": f"no answer (ssh exit {p.returncode})"}


def judge(station, rep, need):
    """One station: {"station", "name", "per_hour", "room", "ready_in", "never"}, from the controller with the least
    room. ready_in: seconds until every controller has room for the run (0 now; None when a short controller's record
    gives no key times). never: why the run can never fit in an hour there, or None."""
    st = None
    ready_in = 0.0
    for c in rep["controllers"]:
        per, used = c["per_hour"], c["used"]
        room = per - used
        if need > per:
            return {"station": station, "name": c["name"], "per_hour": per, "room": room, "ready_in": None,
                    "never": f"{station}: the run needs {need} keys and its {c['name']} allows {per} an hour"}
        if room < need:
            drop = need - room  # this many of the oldest keys must leave the hour first
            times = c.get("times")
            r = (max(0.0, sorted(times)[drop - 1] + HOUR_S - rep["now"])
                 if times is not None and drop <= len(times) else None)
            ready_in = None if ready_in is None or r is None else max(ready_in, r)
        if st is None or room < st["room"]:
            st = {"station": station, "name": c["name"], "per_hour": per, "room": room}
    return dict(st, ready_in=ready_in, never=None)


def at_utc(now, s):
    return datetime.datetime.fromtimestamp(now + s, datetime.timezone.utc).strftime("%H:%MZ")


def line(states, need, now):
    parts = []
    for st in states:
        p = f"{st['station']} {max(0, st['room'])} of {st['per_hour']} ({st['name']})"
        if st["ready_in"] is None:
            p += ", room for the run when its oldest keys leave the hour"
        elif st["ready_in"] > 0:
            p += f", room for the run at {at_utc(now, st['ready_in'])}"
        parts.append(p)
    return f"key room this hour: {'; '.join(parts)}; the run needs {need} at each"


def main(argv=None, run=subprocess.run, clock=time.time, sleep=time.sleep, out=print):
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--need", type=int, default=RUN_KEYS)
    ap.add_argument("--max-wait-s", type=float, default=MAX_WAIT_S)
    ap.add_argument("--poll-s", type=float, default=POLL_S)
    ap.add_argument("--service", default=SERVICE)
    ap.add_argument("--station", action="append", choices=STATIONS)
    o = ap.parse_args(argv)
    start = clock()
    last = None
    first = True
    while True:
        now = clock()
        left = o.max_wait_s - (now - start)
        states, unread = [], []
        for station in o.station or STATIONS:
            rep = read_station(station, o.service, run=run)
            if rep.get("ok") is not True:
                unread.append(f"{station}: cannot be read: {rep.get('why') or 'no answer'}")
                continue
            states.append(judge(station, rep, o.need))
        if unread and first:
            for u in unread:
                out(f"refused: {u}")
            return 2
        first = False
        never = [st["never"] for st in states if st["never"]]
        if never:
            for n in never:
                out(f"refused: {n}")
            return 2
        text = line(states, o.need, now) + "".join(f"; {u}" for u in unread)
        if text != last:
            out(text)
            last = text
        if not unread and all(st["room"] >= o.need for st in states):
            out(f"key room: every station has room for the run's {o.need} keys"
                + (f", after {round((now - start) / 60)} min" if now - start >= 60 else ""))
            return 0
        late = [st for st in states if st["ready_in"] is not None and st["ready_in"] > left]
        if late:
            for st in late:
                out(f"refused: {st['station']}: its {st['name']} has room for the run's {o.need} keys at "
                    f"{at_utc(now, st['ready_in'])}, past the {round(o.max_wait_s / 60)} min wait")
            return 2
        if left <= 0:
            short = [st["station"] for st in states if st["room"] < o.need] + [u.split(":")[0] for u in unread]
            out(f"refused: {', '.join(short)}: no room for the run's {o.need} keys after the "
                f"{round(o.max_wait_s / 60)} min wait")
            return 2
        sleep(min(o.poll_s, max(1.0, left)))


if __name__ == "__main__":
    sys.exit(main())
