#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""The long-running HFN scanner on a receive-only tester station, and the owner's page beside it.

  python3 -I tools/tester_scan.py [--private-root DIR | --testers-root DIR] install LABEL
  python3 -I tools/tester_scan.py [--private-root DIR | --testers-root DIR] status LABEL
  python3 -I tools/tester_scan.py [--private-root DIR | --testers-root DIR] stop LABEL
  python3 -I tools/tester_scan.py [--private-root DIR | --testers-root DIR] start LABEL

Run on saga. The station is the profile's access.ssh_host, read with tools/station_char.py's own loader from the
private instance, found as station_char finds it (its station_root: --private-root when given, else the testers root
when it holds LABEL, --testers-root or $GALE_TESTERS_ROOT or ~/greybeard-testers/stations, else the private root), a
Host alias in this host's ssh config. Every ssh and scp
runs with station_char's options (BatchMode=yes), as the station's own user, with the alias as its own argv element.
Nothing runs as root.

On the station it keeps ~/ale-scan/: the matching ale-scan (uname -m selects tools/build_pi_scan.sh output
or tools/build_x86_scan.sh output), the plan hfn-rtlsdr (plans/amateur/hfn-rtlsdr), the runner, rotating log writer, and local page from deploy/tester-scan/.
run.sh keeps ale-scan scanning and logging to ale-scan.log, and serves view.py's page on port 8731 to the station's home
LAN: http://<the station's LAN address>:8731/ or http://<hostname>.local:8731/ from any machine on the tester's home
network, and http://127.0.0.1:8731/ on the station itself (never to the marscom tunnel). All of it runs under one lock,
run.lock, which every process it starts holds open.

  install  refused unless receiver.kind is rtl-sdr and the ale-scan ELF matches the target. Stops a scanner that is
           running (as stop does), copies the four files with scp, sets one crontab line,
               @reboot $HOME/ale-scan/run.sh >/dev/null 2>&1
           (kept when it is the only line naming ale-scan/run.sh; else every such line is replaced by it, and every
           other line is left as it is), and starts run.sh with setsid nohup.
  status   installed, running (a process holds run.lock), scanner (ale-scan among them), the log's size in bytes,
           and the page's /healthz read on the station. No log line is printed: the log holds calls.
  stop     TERM to every process of the station's user that holds run.lock (runner, page, scanner and their
           sleeps), then KILL to any left after 12 s. It finds them by the lock, not by name, so a runner started
           by hand stops the same way.
  start    starts run.sh with setsid nohup unless a process holds run.lock, and waits for it to take the lock.

station_char's record rx and record scan call stop before they open the dongle and start after, when a scanner was
running. Exit: 0 done; 2 refused, or a step on the station failed.
"""
import argparse
import os
import re
import shlex
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)  # station_char sits beside this file (python -I adds nothing)
import station_char as sc  # noqa: E402

Refused = sc.Refused
REPO = sc.REPO
DEPLOY = os.path.join(REPO, "deploy", "tester-scan")
RUNNER = os.path.join(DEPLOY, "run.sh")
LOG_WRITER = os.path.join(DEPLOY, "rotate_log.py")
VIEW = os.path.join(DEPLOY, "view.py")
PLAN = os.path.join(REPO, sc.SCAN_PLAN)
REMOTE_DIR = "ale-scan"  # in the station user's home
PORT = 8731              # deploy/tester-scan/view.py's PORT
CRON_LINE = "@reboot $HOME/ale-scan/run.sh >/dev/null 2>&1"

# Every process of this user that holds ~/ale-scan/run.lock open, one pid a line.
_HELD = ('held() { find /proc/[0-9]*/fd -lname "$d/run.lock" 2>/dev/null | cut -d/ -f3 | sort -u; }; ')
_DIR = 'd="$HOME/ale-scan"; '

STOP = (_DIR + 'if [ ! -d "$d" ]; then echo "not installed"; exit 0; fi; ' + _HELD +
        'if [ -z "$(held)" ]; then echo "not running"; exit 0; fi; '
        'i=0; while [ "$i" -lt 30 ]; do i=$((i + 1)); p=$(held); '
        'if [ -z "$p" ]; then echo stopped; exit 0; fi; '
        'if [ "$i" -le 24 ]; then s=TERM; else s=KILL; fi; '
        'kill -s "$s" $p 2>/dev/null; sleep 0.5; done; '
        'if [ -z "$(held)" ]; then echo stopped; exit 0; fi; echo "still running"; exit 3')

START = (_DIR + 'if [ ! -x "$d/run.sh" ] || [ ! -x "$d/ale-scan" ]; then echo "not installed"; exit 4; fi; ' + _HELD +
         'if [ -n "$(held)" ]; then echo "already running"; exit 0; fi; '
         'cd "$d" && setsid -f nohup ./run.sh </dev/null >/dev/null 2>&1; '
         'i=0; while [ "$i" -lt 20 ]; do i=$((i + 1)); sleep 0.5; '
         'if [ -n "$(held)" ]; then echo started; exit 0; fi; done; echo "did not start"; exit 3')

PREP = 'mkdir -p "$HOME/ale-scan" && echo ready'

CRON = (f'chmod 0755 "$HOME/ale-scan/run.sh" "$HOME/ale-scan/ale-scan" || exit 5; line={shlex.quote(CRON_LINE)}; '
        'cur=$(crontab -l 2>/dev/null); '
        'n=$(printf "%s\\n" "$cur" | grep -cF "ale-scan/run.sh"); '
        'if [ "$n" = 1 ] && printf "%s\\n" "$cur" | grep -qxF "$line"; then echo "cron kept"; exit 0; fi; '
        '{ if [ -n "$cur" ]; then printf "%s\\n" "$cur" | grep -vF "ale-scan/run.sh"; fi; printf "%s\\n" "$line"; } '
        '| crontab - && echo "cron set"')

HEALTHZ = ("import urllib.request as u; "
           f"print(u.urlopen('http://127.0.0.1:{PORT}/healthz', timeout=5).read().decode().strip())")
STATUS = (_DIR + 'if [ ! -d "$d" ]; then echo "installed no"; exit 0; fi; echo "installed yes"; ' + _HELD +
          'p=$(held); if [ -n "$p" ]; then echo "running yes"; else echo "running no"; fi; '
          's=no; for i in $p; do if [ "$(cat "/proc/$i/comm" 2>/dev/null)" = ale-scan ]; then s=yes; fi; done; '
          'echo "scanner $s"; '
          'echo "log $(stat -c %s "$d/ale-scan.log" 2>/dev/null || echo 0)"; '
          f'h=$(python3 -I -c {shlex.quote(HEALTHZ)} 2>/dev/null) || h=unreachable; echo "page $h"')


def check_host(host):
    """An ssh alias, as station_char takes it: never an address, nothing for a shell to expand."""
    if not sc.SSH_HOST_RE.match(host or ""):
        raise Refused("access.ssh_host is not an ssh alias")
    return host


def host_of(root, label, rtl=False):
    """The station's ssh alias from its private instance, by station_char's loader."""
    _, profile, _ = sc.load_instance(root, label)
    if rtl and profile["receiver"]["kind"] != "rtl-sdr":
        raise Refused(f"{label}'s receiver.kind is {profile['receiver']['kind']}, not rtl-sdr")
    host = sc.get_known(profile, "access.ssh_host")
    if host == sc.UNKNOWN:
        raise Refused(f"{label}'s access.ssh_host is unknown: record it with "
                      f"tools/station_char.py set {label} access.ssh_host NAME")
    return check_host(host)


def ssh_argv(host, cmd):
    return ["ssh", *sc.SSH_OPTS, check_host(host), cmd]


def scp_argv(host, files):
    return ["scp", "-q", "-p", *sc.SSH_OPTS, *files, f"{check_host(host)}:{REMOTE_DIR}/"]


def remote(host, cmd, what):
    """One ssh step; its exit code and its last line of output. Its other output is not printed."""
    rc, said = sc.ssh_step(ssh_argv(host, cmd), what, capture=True)
    lines = said.strip().splitlines()
    return rc, (lines[-1].strip() if lines else "")


def unreachable(rc, doing):
    if rc == 255:
        return Refused(f"the station cannot be reached over ssh (exit {rc})")
    return Refused(f"{doing} failed (ssh exit {rc})")


def stop(host):
    """Stops the long-running scanner, its runner and its page. Returns "stopped", "not running" or "not
    installed"; refused when ssh fails or something still holds the lock."""
    rc, said = remote(host, STOP, "stop")
    if rc == 0 and said in ("stopped", "not running", "not installed"):
        return said
    if rc == 3:
        raise Refused("the station's long-running scanner did not stop")
    raise unreachable(rc, "stopping the long-running scanner")


def start(host):
    """Starts run.sh unless it is running. Returns "started" or "already running"; refused otherwise."""
    rc, said = remote(host, START, "start")
    if rc == 0 and said in ("started", "already running"):
        return said
    if rc == 4:
        raise Refused("the long-running scanner is not installed on the station")
    if rc == 3:
        raise Refused("run.sh did not take its lock on the station")
    raise unreachable(rc, "starting the long-running scanner")


def status(host):
    """installed, running, scanner (yes or no), log (bytes) and page (ok, unreachable or not ok)."""
    rc, said = sc.ssh_step(ssh_argv(host, STATUS), "status", capture=True)
    if rc != 0:
        raise unreachable(rc, "reading the scanner's status")
    got = {}
    for line in said.splitlines():
        key, _, val = line.strip().partition(" ")
        got[key] = val
    out = {"installed": got.get("installed") if got.get("installed") in ("yes", "no") else "unknown"}
    if out["installed"] != "yes":
        return out
    for key in ("running", "scanner"):
        out[key] = got.get(key) if got.get(key) in ("yes", "no") else "unknown"
    out["log"] = got.get("log") if re.fullmatch(r"\d{1,15}", got.get("log", "")) else "unknown"
    page = got.get("page", "")
    out["page"] = page if page in ("ok", "unreachable") else "not ok"
    return out


def install(host, out=print, label="station"):
    """Copies ale-scan, the plan, runner, log writer and local page to ~/ale-scan, sets the @reboot line, and (re)starts run.sh."""
    check_host(host)
    binary = sc.scan_binary(host)
    files = [binary, PLAN, RUNNER, LOG_WRITER, VIEW]
    for f in files[1:]:
        if not os.path.isfile(f):
            raise Refused(f"{os.path.relpath(f, REPO)} is missing")
    was = stop(host)
    out(f"{label}: {'stopped the running scanner' if was == 'stopped' else was}")
    rc, said = remote(host, PREP, "prep")
    if rc != 0 or said != "ready":
        raise unreachable(rc, "making ~/ale-scan")
    rc = sc.ssh_step(scp_argv(host, files), "copy")[0]
    if rc != 0:
        raise Refused(f"copying the scanner's files to the station failed (scp exit {rc})")
    out(f"{label}: copied ale-scan, hfn-rtlsdr, run.sh, rotate_log.py and view.py to ~/{REMOTE_DIR}")
    rc, said = remote(host, CRON, "cron")
    if rc != 0 or said not in ("cron kept", "cron set"):
        raise unreachable(rc, "setting the @reboot crontab line")
    out(f"{label}: {said.replace('cron', 'crontab @reboot line')}")
    out(f"{label}: {start(host)}; the page is http://<the station's LAN address>:{PORT}/ or "
        f"http://<hostname>.local:{PORT}/ from the tester's home network, http://127.0.0.1:{PORT}/ on the station")


def main(argv=None, out=print):
    ap = argparse.ArgumentParser(prog="tester_scan.py", description=__doc__.split("\n\n")[0])
    ap.add_argument("--private-root", default=None)
    ap.add_argument("--testers-root", default=None)
    ap.add_argument("cmd", choices=("install", "status", "stop", "start"))
    ap.add_argument("label")
    try:
        a = ap.parse_args(argv)
    except SystemExit as x:
        return 0 if x.code == 0 else 2
    try:
        host = host_of(sc.station_root(a.label, a.private_root, a.testers_root), a.label, rtl=a.cmd == "install")
        if a.cmd == "install":
            install(host, out, a.label)
        elif a.cmd == "stop":
            out(f"{a.label}: {stop(host)}")
        elif a.cmd == "start":
            out(f"{a.label}: {start(host)}")
        else:
            got = status(host)
            out(f"{a.label}: installed {got['installed']}")
            if got["installed"] == "yes":
                out(f"{a.label}: running {got['running']}")
                out(f"{a.label}: scanner {got['scanner']}")
                out(f"{a.label}: log {got['log']} bytes")
                out(f"{a.label}: page /healthz {got['page']}")
    except Refused as x:
        out(f"refused: {x}")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
