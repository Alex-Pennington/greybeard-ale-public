#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Write what the RSP2 receiver has proven on air into the proofs inbox, as counts only.

  proofs_onair.py --service S [--inbox DIR] [--engine munin.internal] [--radio gangleri]

Asks the engine host's LQA database and the radio host's clock history over ssh and
writes INBOX/onair.json for tools/proofs_report.py:
  {"updated": "...", "stages": {"radio": {"proven": true, "evidence": "..."}, "clock": {...}, "ale": {...}}}
Counts and dates only: no station names, no channels, no frequencies.

--service S (Network management) names the service whose LQA rows are counted; it has no default,
since a service is named only in its table. A database from before services, and a row with no
service, count for no service (tools/lqa_db.py; lqa_db.py --migrate-service tags them).
"""
import argparse
import json
import os
import re
import subprocess
import time

SERVICE_RE = re.compile(r"^[a-z][a-z0-9-]{0,15}$")  # a service's name, by the tables' rule (tools/services.py)

# One service's rows only. The tables' service column is still named world (tools/lqa_db.py). A
# database from before it has no such column, and none of its rows is any service's.
LQA_TEMPLATE = r'''
import sqlite3, os, json, time
db = sqlite3.connect(os.path.expanduser("~/greybeard-ale/local/lqa.sqlite"))
SERVICE = @SERVICE@
has = lambda t: "world" in [r[1] for r in db.execute("pragma table_info(%s)" % t)]
of = lambda t: ("(world = ?)", (SERVICE,)) if has(t) else ("(0)", ())
def q(s, t):
    w, args = of(t)
    return db.execute(s + w, args).fetchone()
words, first, last = q("select count(*), min(unix), max(unix) from words where ", "words")
tx, = q("select count(*) from transmissions where ", "transmissions")
stations, = q("select count(distinct caller) from transmissions where caller is not null and caller != '' and ",
              "transmissions")
chans, = q("select count(distinct khz) from words where ", "words")
amd, = q("select count(*) from transmissions where message is not null and message != '' and ", "transmissions")
lqa, = q("select count(*) from lqa_reports where ", "lqa_reports")
print(json.dumps({"words": words, "first": first, "last": last, "tx": tx, "stations": stations, "channels": chans,
                  "amd": amd, "lqa": lqa}))
'''


def lqa_code(service):
    """The LQA query for one service, run on the engine host. Raises ValueError for a name that
    is not a service's."""
    if not isinstance(service, str) or not SERVICE_RE.match(service) or service == "both":
        raise ValueError("--service: a service's name")
    return LQA_TEMPLATE.replace("@SERVICE@", repr(service))


# Clock history: the data store first, the old local path second. Rows from both files count:
# the scanner wrote the local file before it moved to the store. Rows are merged, de-duplicated
# and put in time order.
CLOCK_PATHS = ["/srv/greybeard-store/greybeard-ale/gangleri/wwv/clock_history.jsonl",
               "~/greybeard-ale/local/wwv/clock_history.jsonl"]

CLOCK_TEMPLATE = r'''
import json, os
rows, seen = [], set()
for p in @PATHS@:
    p = os.path.expanduser(p)
    if not os.path.exists(p):
        continue
    for l in open(p):
        if not l.strip():
            continue
        r = json.loads(l)
        k = json.dumps(r, sort_keys=True)
        if k not in seen:
            seen.add(k)
            rows.append(r)
rows.sort(key=lambda r: r.get("t_unix", 0))
keys = ("t_unix", "sigma_ms", "count_err_ms", "count_hours", "count_ppm")
boot = None
scan = os.path.expanduser("~/greybeard-ale/build/ale-scan")
built = int(os.stat(scan).st_mtime) if os.path.exists(scan) else None
for l in open("/proc/stat"):
    if l.startswith("btime "):
        boot = int(l.split()[1])
print(json.dumps({"fixes": len(rows), "bands": len({r.get("band_khz") for r in rows}), "boot": boot, "built": built,
                  "rows": [{k: r[k] for k in keys if k in r} for r in rows]}))
'''


def clock_code(paths=CLOCK_PATHS):
    return CLOCK_TEMPLATE.replace("@PATHS@", repr(list(paths)))


CLOCK = clock_code()


def ask(host, code):
    r = subprocess.run(["ssh", "-o", "BatchMode=yes", host, "python3", "-I", "-"], input=code, capture_output=True,
                       text=True, timeout=60)
    return json.loads(r.stdout) if r.returncode == 0 and r.stdout.strip() else None


def day(t):
    return time.strftime("%d %b", time.gmtime(t))


def hm(t):
    return time.strftime("%H:%M", time.gmtime(t))


def clock_text(clk):
    """The clock stage in short lines. The accuracy check is the sample-counter timebase
    against WWV (count_err_ms after count_hours of scanning). utc_minus_anchor_s is the
    host computer's clock offset, not our timing error, so it is not shown as accuracy.
    Timing claims stay at "a few ms": HF propagation allows no better.
    "built" is the scanner binary's time on the radio host: the checks after it are the
    ones on the build running now. The scanner restarts at each net-schedule slot, and a
    restart resets the counter, so a counter check comes only from the overnight slot."""
    rows = clk["rows"]
    sig = [r["sigma_ms"] for r in rows if "sigma_ms" in r]
    out = [f"WWV time and date confirmed in {clk['fixes']} sync blocks on {clk['bands']} bands."]
    if sig:
        out.append(f"Each fix is good to a few ms ({min(sig):.1f} to {max(sig):.1f} ms).")
    checks = [r for r in rows if r.get("count_hours", 0) > 0]
    if checks:
        # Each check measures the counter with the rate from the check before it applied;
        # count_ppm is the rate after the check, and the one applied from then on.
        for n, c in enumerate(checks):
            out.append(f"Counter check {n + 1}, {day(c['t_unix'])} {hm(c['t_unix'])} UTC: the radio's own clock was off by "
                       f"{c['count_err_ms']:+.2f} ms after {c['count_hours']:.2f} h of scanning"
                       + (" with the earlier rate applied." if n else "."))
            out.append(f"That gives a sample clock rate of {c['count_ppm']:+.3f} ppm. "
                       + ("That rate is applied now." if n == len(checks) - 1 else "That rate was then applied."))
        built = clk.get("built")
        if built:
            n = sum(1 for c in checks if c["t_unix"] > built)
            out.append(f"The scanner build running now has had {n} counter check{'' if n == 1 else 's'} so far.")
        c = checks[-1]
        reset = [r for r in rows if r["t_unix"] > c["t_unix"] and r.get("count_hours") == 0]
        boot = clk.get("boot")
        if boot and boot > c["t_unix"] and not any(r["t_unix"] > boot for r in rows):
            out.append(f"The radio's computer restarted at {hm(boot)} UTC on {day(boot)}. That resets the counter.")
            out.append(f"So the {c['count_ppm']:+.3f} ppm rate is not checked yet. The next check is pending.")
        elif reset:
            out.append("The scanner restarts at each net-schedule slot. A restart resets the counter.")
            out.append("So counter checks come from the overnight slot. The next one is pending.")
    else:
        out.append("The radio's own clock has not been checked against WWV yet.")
    out.append("HF propagation limits accuracy to a few ms.")
    out.append("The larger offsets in the log measure the computer's clock, not the radio's timing.")
    return " ".join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--inbox", default=os.path.expanduser("~/.local/share/greybeard-ale/proofs-inbox"))
    ap.add_argument("--engine", default="munin.internal")
    ap.add_argument("--radio", default="gangleri")
    ap.add_argument("--service", required=True, metavar="S", help="the service whose LQA rows are counted")
    a = ap.parse_args()
    stages = {}
    try:
        code = lqa_code(a.service)
    except ValueError as e:
        ap.error(str(e))
    lqa = ask(a.engine, code)
    if lqa and lqa["words"]:
        span = day(lqa["first"]) if day(lqa["first"]) == day(lqa["last"]) else f"{day(lqa['first'])} to {day(lqa['last'])}"
        stages["radio"] = {"proven": True, "evidence": f"On the fan dipole, {span}: signals decoded on {lqa['channels']} channels."}
        ev = f"{lqa['words']} ALE words in {lqa['tx']} transmissions from {lqa['stations']} stations, {span}."
        if lqa["amd"] or lqa["lqa"]:
            ev += f" {lqa['amd']} with a text message, {lqa['lqa']} link-quality reports."
        stages["ale"] = {"proven": True, "evidence": ev}
    clk = ask(a.radio, CLOCK)
    if clk and clk["fixes"]:
        stages["clock"] = {"proven": True, "evidence": clock_text(clk)}
    os.makedirs(a.inbox, exist_ok=True)
    out = {"updated": time.strftime("%d %b %Y, %H:%M", time.gmtime()), "stages": stages}
    tmp = os.path.join(a.inbox, "onair.json.tmp")
    with open(tmp, "w") as f:
        json.dump(out, f, indent=1)
    os.replace(tmp, os.path.join(a.inbox, "onair.json"))
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
