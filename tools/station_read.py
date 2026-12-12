#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""The T2 read of both stations in one command, read only, from saga (choice 6 finding 6, 2026-12-10).

  station_read.py                    before a run: each station's checkout (HEAD against saga/main, hand edits to
                                     tracked files), its units, a round trip running, the engineering take-over, a
                                     test service left by an earlier run (test_service.py probe), the WWV switch and
                                     the scanner (wwv_hold.py status), and saga's station lock. Exit 0 when a run may
                                     start, 1 when not, 2 when a station cannot be asked.
  station_read.py --in-run --head SHA
                                     inside choice 6, after a harness fault (scripts/test-menu.sh): is each station in
                                     the state the run left it in? Its checkout at SHA (what --fresh deployed) and clean,
                                     its units up, no round trip running, no take-over, no test service left, WWV held
                                     off by this run's hold, the scanner scanning. The lock is the run's own: reported.
  station_read.py --only busy|eng [STATION...]
                                     one check alone, as scripts/test-menu.sh's busy and eng_marker give it (the menu
                                     calls these: no second copy of either check).

Each line is "STATION: what: value", or a fault line ("STATION: ..." only, for --only). The last line of a full read
is "station read: ..." with the verdict. Nothing here writes on a station or takes the lock. Values are states,
commits and unit names only: no call or address is read or printed.
"""
import argparse
import concurrent.futures
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)

STATIONS = ("gangleri", "har")
SSH = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "-o", "ServerAliveInterval=30"]
ROUND_TRIP_UNITS = ("gale-roundtrip.service", "gale-roundtrip-preflight.service")   # test-menu.sh's UNITS
ENG_MARKER = "/run/greybeard-eng/active"                                            # test-menu.sh's ENG_MARKER
UNITS_UP = ("appliance-core.service", "gale-rx.service")   # a station with either down is not in a known state
UNITS_SEEN = ("gale-key.service",)                        # reported only (Har has no gale-key unit)
LOCK = os.environ.get("GALE_STATION_LOCK") or os.path.expanduser("~/t9-station.lock")
CHECKOUT = "~/greybeard-ale"
ASK_S = 30


def on(station, cmd):
    """(exit, stdout) of cmd on the station over ssh; exit 255 and the reason when ssh fails or times out."""
    try:
        p = subprocess.run(SSH + [station, cmd], stdin=subprocess.DEVNULL, capture_output=True, text=True,
                           timeout=ASK_S)
    except subprocess.TimeoutExpired:
        return 255, f"no answer within {ASK_S} s"
    return p.returncode, p.stdout


def eng(station):
    """(0|1|2, line or ""): the engineering take-over's marker."""
    rc, _ = on(station, f"test ! -e {ENG_MARKER}")
    if rc == 0:
        return 0, ""
    if rc == 1:
        return 1, f"{station}: the engineering take-over is active ({ENG_MARKER})"
    return 2, f"{station}: cannot be asked whether the engineering take-over is active"


def busy(station):
    """(0|1|2, [lines]): a round-trip unit running."""
    rc, out = on(station, f"systemctl is-active {' '.join(ROUND_TRIP_UNITS)}; true")
    if rc != 0:
        return 2, [f"{station}: cannot be asked"]
    lines = [f"{station} {u} is {s}" for u, s in zip(ROUND_TRIP_UNITS, out.split())
             if s in ("active", "activating", "deactivating", "reloading")]
    return (1 if lines else 0), lines


def units(station):
    """{unit: state} of UNITS_UP and UNITS_SEEN, or None when the station cannot be asked."""
    names = UNITS_UP + UNITS_SEEN
    rc, out = on(station, f"systemctl is-active {' '.join(names)}; true")
    if rc != 0:
        return None
    got = out.split()
    return {u: (got[i] if i < len(got) else "unknown") for i, u in enumerate(names)}


def checkout(station):
    """(head, [modified tracked files]) of the station's greybeard-ale checkout, or (None, why)."""
    rc, out = on(station, f"cd {CHECKOUT} && git rev-parse HEAD && git status --porcelain --untracked-files=no")
    if rc != 0 or not out.strip():
        return None, "the checkout cannot be read"
    lines = out.splitlines()
    return lines[0].strip(), [ln[3:] for ln in lines[1:] if ln.strip()]


def wwv(station):
    """The station's wwv_hold.py status line ("wwv-off none|held|other; defer-once ...; scanner STATE"), or None."""
    rc, out = on(station, f"cd {CHECKOUT} && python3 -I tools/wwv_hold.py status")
    line = out.strip().splitlines()[-1] if out.strip() else ""
    return line if line.startswith("wwv-off ") else None


def probe(station):
    """test_service.py's probe on the station: {"ok", "marker", "service", "why"}."""
    import test_service
    return test_service.station_op(station, "probe")


def lock_held(path=LOCK):
    """True when a process holds a lock on path (read from /proc/locks: the lock is never taken here), False when none
    does, None when it cannot be read."""
    try:
        ino = os.stat(path).st_ino
    except FileNotFoundError:
        return False
    except OSError:
        return None
    try:
        with open("/proc/locks") as fh:
            for ln in fh:
                f = ln.split()
                # "1: FLOCK  ADVISORY  WRITE 1234 08:02:123456 0 EOF"; a blocked waiter's line has "->"
                if "->" in f:
                    continue
                dev_ino = next((x for x in f if x.count(":") == 2), None)
                if dev_ino and dev_ino.rsplit(":", 1)[1] == str(ino):
                    return True
    except OSError:
        return None
    return False


def saga_main():
    p = subprocess.run(["git", "-C", REPO, "rev-parse", "saga/main"], capture_output=True, text=True)
    return p.stdout.strip() if p.returncode == 0 else None


def read_station(station, in_run, head, main):
    """([lines], verdict): verdict 0 known, 1 not, 2 cannot be asked."""
    lines, bad, cant = [], [], False

    def say(what, value, red=False):
        lines.append(f"{station}: {what}: {value}{'  <- not as a run needs' if red else ''}")
        if red:
            bad.append(what)

    e, eline = eng(station)
    if e == 2:
        cant = True
    say("engineering take-over", "active" if e == 1 else "none" if e == 0 else "cannot be asked", e != 0)
    b, blines = busy(station)
    cant = cant or b == 2
    say("round trip running", "; ".join(blines) if b else "none", b != 0)
    u = units(station)
    if u is None:
        cant = True
        say("units", "cannot be asked", True)
    else:
        for name in UNITS_UP:
            say(name, u[name], u[name] != "active")
        for name in UNITS_SEEN:
            say(name, u[name])
    h, edits = checkout(station)
    if h is None:
        say("checkout", edits, True)
    else:
        if in_run:
            say("checkout", f"{h[:12]} ({'the commit deployed' if h == head else 'not ' + (head or '?')[:12] + ', the commit deployed'})",
                h != head)
        else:
            say("checkout", f"{h[:12]} ({'saga/main' if h == main else 'not saga/main ' + (main or '?')[:12] + ': --fresh moves it'})")
        say("hand edits to tracked files", ", ".join(edits) if edits else "none", bool(edits))
    pr = probe(station)
    if not pr.get("ok"):
        say("test service left by an earlier run", f"cannot be read: {pr.get('why')}", True)
    else:
        left = pr.get("marker") is not None
        say("test service left by an earlier run", (pr.get("service") or "a step's folder") if left else "none", left)
    w = wwv(station)
    if w is None:
        say("WWV", "cannot be read", in_run)
    else:
        held = "wwv-off held" in w
        scanning = w.endswith("scanner scan")
        say("WWV", w, in_run and not (held and scanning))
    return lines, (2 if cant else 1 if bad else 0), bad


def full(stations, in_run=False, head=None, out=print):
    main = None if in_run else saga_main()
    with concurrent.futures.ThreadPoolExecutor(len(stations)) as ex:   # read only: both stations at once
        res = list(ex.map(lambda st: read_station(st, in_run, head, main), stations))
    rc = 0
    for (lines, v, _), st in zip(res, stations):
        for ln in lines:
            out(ln)
        rc = max(rc, v)
    held = lock_held()
    if held and not in_run:   # the station lock this run holds itself (test-menu.sh station_lock) is not another run's
        import test_slot
        in_run = test_slot.inherited_station() is not None
    if in_run:
        out(f"saga: station lock {LOCK}: {'held (this run)' if held else 'free' if held is False else 'cannot be read'}")
    else:
        out(f"saga: station lock {LOCK}: {'held: another run has it' if held else 'free' if held is False else 'cannot be read'}"
            + ("  <- not as a run needs" if held is not False else ""))
        if held is not False:
            rc = max(rc, 1)
    reds = [f"{st} ({', '.join(b)})" for (_, v, b), st in zip(res, stations) if b]
    verdict = {0: "known state" if in_run else "a run may start", 1: "NOT " + ("in a known state" if in_run else "ready"),
               2: "a station cannot be asked"}[rc]
    out(f"station read: {verdict}" + (f": {'; '.join(reds)}" if reds else "") + f" (exit {rc})")
    return rc


def only(check, stations, out=print):
    """The menu's busy or eng_marker, as they printed and exited: 0 none, 1 one is, 2 one cannot be asked."""
    fn = {"busy": busy, "eng": eng}[check]
    with concurrent.futures.ThreadPoolExecutor(len(stations)) as ex:
        res = list(ex.map(fn, stations))
    rc = 0
    for v, lines in res:
        for ln in ([lines] if isinstance(lines, str) else lines):
            if ln:
                out(ln)
        if v == 2:
            rc = 2
        elif v == 1 and rc != 2:
            rc = 1
    return rc


def main(argv=None):
    ap = argparse.ArgumentParser(prog="station_read", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", choices=("busy", "eng"))
    ap.add_argument("--in-run", action="store_true")
    ap.add_argument("--head", help="with --in-run: the commit choice 6 deployed")
    ap.add_argument("stations", nargs="*")
    a = ap.parse_args(argv)
    sts = tuple(a.stations) or STATIONS
    unknown = [s for s in sts if s not in STATIONS]
    if unknown:
        print(f"refused: no station {', '.join(unknown)}")
        return 2
    if a.only:
        return only(a.only, sts, lambda s: print(s, flush=True))
    if a.in_run and not a.head:
        print("refused: --in-run needs --head (the commit deployed)")
        return 2
    return full(sts, a.in_run, a.head, lambda s: print(s, flush=True))


if __name__ == "__main__":
    sys.exit(main())
