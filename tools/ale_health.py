#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Health check for the on-air ALE receiver, run on the station (Gangleri) beside its own
engine (docs/decode-routing.md).

Reads ale-engine's --status file in --dir (engine state plus the front end's last STATUS
report) and writes, in --out (default --dir; on Gangleri the data store, by
scripts/ale_records_station.sh):
  health.json  the current state: ok / warn, with every check
  health.log   one line each time the state or the set of problems changes

Checks:
  front end connected and sending (this host's ale-scan reaching its engine)
  front end decoding on an engine, not in ale-scan itself (no engine answering)
  ADC overloads and visits with lost samples since the last check
  WWV clock fix present and not older than --clock-max-h
  words decoded within --quiet-h (informational: bands can be quiet)

  ale_health.py --dir ~/greybeard-ale/local [--out DIR] [--quiet-h 6] [--clock-max-h 8] [--no-scanner]
Exit status 0 when ok, 3 when there is a warning (WARN_EXIT). Python's own exit 1, a crash, stays
a failure: the ale-health unit lists 3 as a success (SuccessExitStatus=3) so a warn is not a failed unit.

--no-scanner (or GALE_NO_SCANNER=1 in scripts/ale_records_station.sh's environment): this host has
no scanner, so there is no front end to connect and no engine status to read. The first four
checks are skipped and the state is the disk and captures checks alone. A host with a scanner
never sets it: a scanner that is not connected is the warning.
"""
import argparse
import json
import os
import time

WARN_EXIT = 3  # a warning is not a crash: the unit's SuccessExitStatus names it (scripts/install_scan_unit.sh)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=os.path.expanduser("~/greybeard-ale/local"))
    ap.add_argument("--out", help="where health.json and health.log go (default --dir)")
    ap.add_argument("--quiet-h", type=float, default=6)
    ap.add_argument("--clock-max-h", type=float, default=8)
    ap.add_argument("--no-scanner", action="store_true",
                    help="this host has no scanner: skip the front end and engine checks")
    a = ap.parse_args()
    now = time.time()
    st_path = os.path.join(a.dir, "engine_status.json")
    out_dir = a.out or a.dir
    os.makedirs(out_dir, exist_ok=True)
    prev_path = os.path.join(out_dir, "health.json")
    problems, info = [], {}

    if a.no_scanner:
        st = None
        info["scanner"] = "none on this host (--no-scanner)"
    else:
        try:
            st = json.load(open(st_path))
        except (OSError, ValueError):
            st = None
            problems.append("no engine status file (ale-engine not running with --status?)")
    try:
        prev = json.load(open(prev_path))
    except (OSError, ValueError):
        prev = {}

    if st:
        if now - st["t"] > 60:
            problems.append(f"engine status is {now - st['t']:.0f} s old (ale-engine stuck or stopped)")
        if not st["connected"]:
            problems.append("front end (ale-scan) not connected")
        elif now - st["last_frame"] > 60:
            problems.append(f"front end silent for {now - st['last_frame']:.0f} s")
        fe = st.get("front_end") or {}
        info["engine"] = {k: st[k] for k in ("visits", "words", "connects", "audio_channel_s")}
        if fe:
            info["front_end"] = fe
            p = prev.get("front_end_seen", {})
            d_ovl = fe.get("overloads_total", 0) - p.get("overloads_total", fe.get("overloads_total", 0))
            d_gap = fe.get("gap_visits", 0) - p.get("gap_visits", fe.get("gap_visits", 0))
            d_loc = fe.get("local_visits", 0) - p.get("local_visits", fe.get("local_visits", 0))
            if d_ovl > 0:
                problems.append(f"{d_ovl} ADC overload(s) since the last check (gain steps {fe.get('lna_extra')})")
            if d_gap > 0:
                problems.append(f"{d_gap} visit(s) with lost samples since the last check")
            if d_loc > 0:
                problems.append(f"{d_loc} visit(s) decoded in ale-scan itself, no engine answering")
            if fe.get("clock") != "wwv":
                problems.append("no WWV clock fix: word times are from the host's clock")
            elif fe.get("clock_age_s", 0) > a.clock_max_h * 3600:
                problems.append(f"WWV clock fix is {fe['clock_age_s'] / 3600:.1f} h old")
            if fe.get("peak_dbfs", -99) > -3:
                problems.append(f"window {fe.get('window')} peaked at {fe['peak_dbfs']} dBFS")
        if st.get("last_word", 0) and now - st["last_word"] > a.quiet_h * 3600:
            info["quiet"] = f"no ALE word for {(now - st['last_word']) / 3600:.1f} h"

    # Captures waiting in the decode host's own folder: on the overflow engine they go back to the
    # station's store over the link (--return-files, docs/decode-routing.md); a backlog means that stopped.
    cap_dir = os.path.join(a.dir, "captures")
    if os.path.isdir(cap_dir):
        files = [os.path.join(cap_dir, f) for f in os.listdir(cap_dir)]
        size = sum(os.path.getsize(f) for f in files if os.path.isfile(f))
        oldest = min((os.path.getmtime(f) for f in files if os.path.isfile(f)), default=now)
        info["captures_waiting"] = {"files": len(files), "mb": round(size / 1e6, 1)}
        if now - oldest > 3 * 3600 or size > 2e9:
            problems.append(f"{len(files)} capture file(s), {size / 1e6:.0f} MB, waiting on this host for "
                            f"{(now - oldest) / 3600:.1f} h")
    st_fs = os.statvfs(a.dir)
    free_gb = st_fs.f_bavail * st_fs.f_frsize / 1e9
    info["disk_free_gb"] = round(free_gb, 1)
    if free_gb < 10:
        problems.append(f"only {free_gb:.1f} GB free on the decode host")

    state = "warn" if problems else "ok"
    out = {"t": now, "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now)), "state": state,
           "problems": problems, **info,
           "front_end_seen": (st or {}).get("front_end") or prev.get("front_end_seen", {})}
    tmp = prev_path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(out, f, indent=1)
    os.replace(tmp, prev_path)
    if prev.get("state") != state or prev.get("problems") != problems:
        with open(os.path.join(out_dir, "health.log"), "a") as f:
            f.write(f"{out['utc']} {state.upper()}" + "".join(f"; {p}" for p in problems) + "\n")
    print(f"{out['utc']} {state}" + "".join(f"\n  - {p}" for p in problems))
    return WARN_EXIT if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
