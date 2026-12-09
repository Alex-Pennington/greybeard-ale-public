#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""A fresh station: set it up from blank, from its bare files, then T2 (ROADMAP 4.1 rule 12).

  fresh_station.py run --host STATION [--bare-from DIR|HOST:DIR] [--dry-run]
      on saga, as scripts/deploy_station.sh --fresh: read the station's bare files, refuse when they are
      incomplete, set the station up over ssh, then run T2 (agent_walk.py t2 --station STATION) from here: that
      station's checks alone. It deploys this checkout's HEAD and the core at saga's feat/appliance-core.
  fresh_station.py t2 [--bare-from DIR|HOST:DIR]
      T2 on both stations, read only, with the addresses from the bare files: once both stations are fresh,
      before T3 (scripts/test-menu.sh choice 6). Log local/fresh/both-<UTC>.log, summary both-<UTC>-t2/last.txt.

The station side is this file, sent over ssh on stdin with deploy_station.py (BOOT). docs/deploy-station.md,
"A fresh station", says each step. The bare files hold the station's values (its call and addresses): they
travel on the ssh stdin and in this process's environment only, and nothing here prints, logs or records one.
Every line of the log goes through the mask, which names each value by its role.

Exit: 0 pass; 1 a step failed, the station records were breached, or T2 failed (T2's own exit code when it is
2 or 3); 2 refused before anything changed (the bare files, the station, or the arguments). A records breach is a
RECORDS BREACH line in the log, and it fails the run: the station records are the one thing protected, so the run
does not go on to T2 over one.
"""
import argparse
import calendar
import base64
import csv
import datetime
import fcntl
import grp
import hashlib
import io
import json
import os
import pwd
import re
import shlex
import shutil
import socket
import subprocess
import sys
import tarfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
DEFAULT_BARE = os.path.expanduser("~/.local/share/greybeard-ale/station-bare-files")
STATIONS = ("gangleri", "har")
STORE_ROOT = "/srv/greybeard-store"
CORE_UNIT = "appliance-core.service"
CONTROLLER_UNIT = "gale-rx.service"
# Left alone by --fresh, and measured so: each one's state, main pid and start are the same after (the
# scanners: ale-scan and the RSP2's sdrplay).
UNTOUCHED_UNITS = (("user", "ale-scan.service"), ("system", "sdrplay.service"))
# Alex, 2026-12-01: "--fresh restarts it". A scanner whose build changed is restarted after the deploy, by the same
# route as the other stale units, so it runs the build the deploy made (ROADMAP 4.1 rule 12, as amended). Its build
# is the file of its unit line that ends in one of these paths. Any other changed file of it is left as before: the
# scanner keeps running and verify names it (a WARNING).
SCANNER_BUILDS = {"ale-scan.service": ("build/ale-scan",)}
# Alex, 2026-12-03: --fresh restarts the scanner when its launcher changed, as it does when its build changed (it
# extends "--fresh restarts it"; 2026-12-03: a deploy installed a new scripts/ale_scan_gangleri.sh, the scanner kept
# the old one, and T2's verify named it). Its launcher is the file of its unit line that ends in one of these paths
# (the map's `run` file); a scanner whose build or launcher changed is restarted the same way, with the same
# one-shot WWV skip. Any other changed file of it is still a WARNING.
SCANNER_LAUNCHERS = {"ale-scan.service": ("scripts/ale_scan_gangleri.sh",)}
# Alex, 2026-12-01: "Skip WWV on --fresh restart". A scanner restarted for a new build starts with no opening
# WWV block, so it scans ALE at once: --fresh leaves this one-shot file (minutes) in the checkout's local/scan/,
# and the scanner's launcher takes it at that start and removes it (ale-scan --wwv-defer-mins). Its scheduled
# blocks are unchanged, and nothing carries to a later start.
WWV_DEFER_ONCE = os.path.join("local", "scan", "wwv-defer-once")
WWV_DEFER_MINS = 30
# Alex, 2026-12-01: "The wwv needs to be disabled while we proof the rest of the system. It is just for engineering,
# development, debug and as a feature for the user added after the current road map items." --fresh leaves this file
# in the scanner's checkout, and its launcher gives ale-scan --no-wwv on every start while it is there
# (scripts/ale_scan_gangleri.sh). It is never removed here: it stays until the WWV feature comes back (ROADMAP.md,
# "WWV clock"). A scanner whose file this run wrote is restarted, so it runs with WWV off.
WWV_OFF = os.path.join("local", "scan", "wwv-off")
WWV_OFF_TEXT = "WWV off: set by --fresh (Alex, 2026-12-01: \"The wwv needs to be disabled while we proof the rest of the system\")\n"
# Alex, 2026-12-01: "scanning should be part of the settings fresh, right? ... Make sure scanning's turned on." The
# scanner's radio source, started where it is not running; then the scanner started, or restarted where it does not
# read scanning; then the controller's scan_status read back until it reads SCAN_STATE (at most SCAN_WAIT_S), or the
# run fails naming the state it read.
SCAN_SOURCE = ("system", "sdrplay.service")
SCAN_STATE = "scan"
SCAN_WAIT_S = 60
CTL_SOCK = "/run/gale-rx/control.sock"   # the station controller's control socket (scan_status, read only)
# Restarted after the controller, where the station has them (Gangleri), so they run the code the deploy
# just installed, and the DUMMY LOAD step (step 10) is written by that code: gale-key resolves the
# controller's control group only at its start, so after gale-rx. Their state directory is never touched.
KEYER_UNITS = ("gale-key-approver.service", "gale-key.service")
# After those, every other running unit the map lists (its unit lines, verify's data) that runs from a file
# changed after its start is restarted, so it runs what the deploy installed and verify names none (2026-11-30:
# T2 named ale-lqa for tools/services.py). Never a job (an on-demand unit reads its files when it starts), never
# a unit that is not running, and never UNTOUCHED_UNITS but a scanner whose build or launcher changed (SCANNER_BUILDS,
# SCANNER_LAUNCHERS): any other change to one of those is a WARNING, and verify names it.
# A round trip drives both stations' cores and keys: --fresh changes nothing while one runs (2026-11-30: a
# --fresh during T3 stopped Gangleri's core mid-test).
ROUNDTRIP_UNITS = ("gale-roundtrip.service", "gale-roundtrip-preflight.service")
BUSY_STATES = ("active", "activating", "deactivating", "reloading")
GALE_KEY_STATE = "/var/lib/gale-key"          # gale-key's markers, the DUMMY LOAD marker among them
PI_GATE = "/etc/draws-station/tx-enabled"     # the 857Draws unit's DUMMY LOAD gate (har.map, remote pi)
NOTE_SUFFIXES = (".orig", ".MISSING")         # a bare file that is a note to its reader, never installed
CALL_RE = re.compile(r"[A-Z0-9-]{1,16}")
BOOK_COLUMNS = ("name", "kind", "call", "ri", "ale", "members", "note", "service")  # core docs/api.md, book_import
# core-channels.csv: what channel_put takes (core docs/api.md at ebb2e76, "The channel plan's other calls"); no frequency
CHANNEL_COLUMNS = ("name", "label", "service", "ant_rx", "ant_tx")
# core-settings.conf: the core settings --fresh sets through settings_set (core docs/api.md at ebb2e76, "settings_set")
CORE_SETTINGS = {"ptt-line": ("RTS", "DTR")}
DUMMY_STEP = "dummy_load"  # the kiosk's SETTINGS > STEPS > DUMMY LOAD: step_prepare, then step_confirm
# SETTINGS > STEPS > ALE ANSWER: grants ale (the called station's answer to an ALE call) as DUMMY LOAD is
# confirmed (Alex, 2026-11-30: "it should grant ale like we grant dummy load"; docs/station-controller.md,
# "Local requests: the steps"), for each service whose table lists it, where the station's radio keys ALE.
ALE_STEP, ALE_MODE = "ale_answer", "ale"
# The map's key line for gale-rx.conf's ale-link (docs/station-controller.md, "ALE link control"), and the start
# of the reason the controller gives while it reads none (tools/ale_ctl.py, Manager.radio): after --fresh set it,
# that reason is a failure, never a not-applicable row.
ALE_LINK_KEY, ALE_LINK_UNSET = "ale-link", "ale-link is not set in gale-rx.conf"
TABLE_DIR = "/etc/greybeard-ale"             # services/, channels/, radios.json, radios/: README's table
# Outgoing audio in RAM (issue #98; Alex, 2026-12-02: "Outgoing audio only"; docs/gale-tx.md, "Outgoing audio in
# RAM"): the tmpfs every outgoing burst is written and read in. Its mount unit is the bare file TX_MOUNT_BARE, which
# the map places at /etc/systemd/system/TX_MOUNT_UNIT. Its size is a station value with a hard cap: the largest burst
# gale-key plays, 120 s (MAX_KEY_CAP_S) at 48 kHz 16-bit mono, is 11.5 MB, beside its source WAV; TX_RAM_MAX_MB holds
# about twenty of them at once and keeps the area a small part of any station's RAM. Recordings are never in it.
TX_DIR = "/run/greybeard/tx"
TX_MOUNT_UNIT = "run-greybeard-tx.mount"
TX_MOUNT_BARE = "ram/run-greybeard-tx.mount"
TX_RAM_MIN_MB, TX_RAM_MAX_MB = 16, 256
TX_MOUNT_FLAGS = ("nosuid", "nodev", "noexec")
SYSTEM_UNIT_DIR = "/etc/systemd/system/"      # a bare file written here makes step 6 reload systemd
# The idle CPU notice (docs/idle-cpu-notice.md): where the map places the sampler's settings (IDLE_CPU_BARE), the core
# reads the sampler's output through core.argv's --idle-cpu-file, and that must be the file the greybeard-health unit
# (HEALTH_UNIT, in DEPLOY_REPO) writes: its --idle-cpu-output, with %h the station user's home.
IDLE_CPU_BARE = "health/idle-cpu.json"
IDLE_CPU_FLAG = "--idle-cpu-file"
HEALTH_UNIT = "deploy/units/greybeard-health.service"
# The commit --fresh deploys is this checkout's HEAD on saga. The station's own checkout of DEPLOY_REPO is moved to it
# (fast-forward only) from a git bundle saga sends, since the station cannot fetch saga (#32); the deploy's checks run
# against that commit first. The map and the two tools --fresh sends must be HEAD's here.
DEPLOY_REPO = "greybeard-ale"
SENT_FILES = ("tools/deploy_station.py", "tools/fresh_station.py")
# The core --fresh deploys is what is merged: saga's CORE_BRANCH head, in saga's own repository. The station's checkout
# of CORE_REPO moves to it as greybeard-ale's does (a bundle, fast-forward only, clean, just before the deploy), the
# deploy builds it by the map's make line, and the core is restarted on that build.
CORE_REPO = "phoenix_nest_mars"
CORE_BRANCH = "feat/appliance-core"
CORE_SAGA = os.environ.get("GALE_CORE_SAGA_REPO", "/opt/repos/phoenix_nest_mars.git")
# The 857Draws unit's scripts (docs/deploy-station.md, "The DRAWS Pi"): the map's DRAWS_REPO checkout (Har's
# ~/draws-pi-src, a detached worktree of the station's core checkout) moves to the same saga branch head, the same
# way: a bundle, clean, still at the commit saga read, fast-forward only, never forced. The deploy copies the Pi's
# scripts from it.
DRAWS_REPO = "draws"


def git_run(path, *args, data=None):
    """git -C path ARGS: (exit code, stdout as text stripped, stderr as text stripped)."""
    r = subprocess.run(["git", "-C", path, *args], input=data, capture_output=True)
    return r.returncode, r.stdout.decode(errors="replace").strip(), r.stderr.decode(errors="replace").strip()


def deploy_commit(repo, station_head, map_name):
    """Saga side: the commit --fresh deploys (this checkout's HEAD) and the thin bundle that carries it from the
    station's checkout HEAD (None when the station is there already). Raises Refused, changing nothing."""
    rc, head, _ = git_run(repo, "rev-parse", "--verify", "HEAD^{commit}")
    if rc:
        raise Refused(f"{repo}: no HEAD commit to deploy")
    rc, dirty, _ = git_run(repo, "status", "--porcelain", "--untracked-files=no", "--", map_name, *SENT_FILES)
    if rc or dirty:
        raise Refused(f"{map_name} or the tools --fresh sends differ from HEAD here ({head[:12]}): commit them first; "
                      "--fresh deploys a commit")
    if not re.fullmatch(r"[0-9a-f]{40}", station_head or ""):
        raise Refused(f"the station's {DEPLOY_REPO} checkout has no HEAD commit to move from")
    if station_head == head:
        return head, None
    if git_run(repo, "cat-file", "-e", f"{station_head}^{{commit}}")[0] or \
            git_run(repo, "merge-base", "--is-ancestor", station_head, head)[0]:
        raise Refused(f"the station's {DEPLOY_REPO} checkout is at {station_head[:12]}, which is not behind {head[:12]} "
                      "here: it cannot be moved forward to the commit being deployed (move it by hand)")
    r = subprocess.run(["git", "-C", repo, "bundle", "create", "-", "HEAD", f"^{station_head}"], capture_output=True)
    if r.returncode or not r.stdout:
        raise Refused(f"git bundle {head[:12]} ^{station_head[:12]} failed: {r.stderr.decode(errors='replace').strip()}")
    return head, r.stdout


def core_commit(saga_git, station_head, branch=CORE_BRANCH, repo=CORE_REPO):
    """Saga side: the core --fresh deploys, saga's branch head in its own repository saga_git (what is merged), and the
    thin bundle that carries it from the station's checkout HEAD (None when the station is there already). repo names
    the station's checkout: CORE_REPO, or DRAWS_REPO for the 857Draws unit's scripts from the same repository. Returns
    (sha, bundle, ref). Raises Refused, changing nothing."""
    ref = f"refs/heads/{branch}"
    what = "the core" if repo == CORE_REPO else "the 857Draws unit's scripts"
    rc, sha, err = git_run(saga_git, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
    if rc or not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise Refused(f"saga's {CORE_REPO} ({saga_git}) has no {branch} branch to deploy {what} from {err}".rstrip())
    if not re.fullmatch(r"[0-9a-f]{40}", station_head or ""):
        raise Refused(f"the station's {repo} checkout has no HEAD commit to move from")
    if station_head == sha:
        return sha, None, ref
    if git_run(saga_git, "cat-file", "-e", f"{station_head}^{{commit}}")[0] or \
            git_run(saga_git, "merge-base", "--is-ancestor", station_head, sha)[0]:
        raise Refused(f"the station's {repo} checkout is at {station_head[:12]}, which is not behind saga's {branch} "
                      f"({sha[:12]}): it cannot be moved forward to {what} being deployed (move it by hand)")
    r = subprocess.run(["git", "-C", saga_git, "bundle", "create", "-", ref, f"^{station_head}"], capture_output=True)
    if r.returncode or not r.stdout:
        raise Refused(f"git bundle {branch} ^{station_head[:12]} failed: {r.stderr.decode(errors='replace').strip()}")
    return sha, r.stdout, ref


def take_commit(path, commit, bundle_dir_name):
    """Station side, changing nothing but the object store and FETCH_HEAD: the checkout at path is clean, at
    commit["from"], and commit["sha"] (fetched from the bundle, by commit["ref"]) is ahead of it. Raises Refused."""
    repo = commit.get("repo", DEPLOY_REPO)
    rc, head, _ = git_run(path, "rev-parse", "--verify", "HEAD^{commit}")
    if rc or head != commit["from"]:
        raise Refused(f"the {repo} checkout is at {head[:12] or 'no commit'}, not {commit['from'][:12]} as read "
                      "from saga a moment ago; nothing was changed")
    rc, dirty, _ = git_run(path, "status", "--porcelain", "--untracked-files=no")
    if rc or dirty:
        raise Refused(f"the {repo} checkout has changes to tracked files: it is moved to the commit being "
                      "deployed only when clean; nothing was changed")
    if commit.get("bundle"):
        rc, gd, err = git_run(path, "rev-parse", "--absolute-git-dir")
        if rc:
            raise Refused(f"the {repo} checkout's git directory cannot be found: {err}")
        bpath = os.path.join(gd, bundle_dir_name)
        with open(bpath, "wb") as fh:
            fh.write(base64.b64decode(commit["bundle"]))
        try:
            rc, _, err = git_run(path, "fetch", "--quiet", "--no-tags", bpath, commit.get("ref") or "HEAD")
        finally:
            os.remove(bpath)
        if rc:
            raise Refused(f"the commit being deployed could not be fetched from saga's bundle: {err}")
        if git_run(path, "rev-parse", "FETCH_HEAD")[1] != commit["sha"]:
            raise Refused("saga's bundle does not carry the commit being deployed")
    if git_run(path, "merge-base", "--is-ancestor", head, commit["sha"])[0]:
        raise Refused(f"{commit['sha'][:12]} is not ahead of the checkout's {head[:12]}; nothing was changed")
    rc, added, _ = git_run(path, "diff", "--name-only", "--no-renames", "--diff-filter=A", head, commit["sha"])
    there = [f for f in added.splitlines() if os.path.lexists(os.path.join(path, f))]
    if rc or there:
        raise Refused(f"the {repo} checkout holds untracked files the commit being deployed adds "
                      f"({', '.join(there[:5]) or 'unreadable'}): the fast-forward would refuse; nothing was changed")


def move_checkout(path, sha, repo=DEPLOY_REPO):
    """Station side: fast-forward the checkout at path to sha. Raises Failed."""
    rc, _, err = git_run(path, "merge", "--ff-only", "--quiet", sha)
    if rc or git_run(path, "rev-parse", "HEAD")[1] != sha:
        raise Failed(f"the {repo} checkout did not move to {sha[:12]}: {err}")


def payload_commits(p):
    """The commits a payload moves checkouts to: p["commits"], or the one p["commit"] of a payload before the core's."""
    return list(p.get("commits") or ([p["commit"]] if p.get("commit") else []))
T2_ENV = "test/gale-roundtrip.env"
API_WAIT_S = 120                              # a first start makes the station's keys
UNIT_WAIT_S = 60


class Refused(Exception):
    """Refused before anything changed (exit 2)."""


class Failed(Exception):
    """A step failed after a change (exit 1). The message names it; nothing is undone or deleted."""


# ---- the mask --------------------------------------------------------------------------------

class Mask:
    """Every value the bare files carry, replaced by its role, longest first."""

    def __init__(self, pairs=()):
        self.pairs = []
        for v, role in pairs:
            self.add(v, role)

    def add(self, value, role):
        if value and len(value) >= 3 and all(value != v for v, _ in self.pairs):
            self.pairs.append((value, role))
            self.pairs.sort(key=lambda p: -len(p[0]))

    def __call__(self, text):
        for v, role in self.pairs:
            text = re.sub(r"(?<![A-Za-z0-9])" + re.escape(v) + r"(?![A-Za-z0-9])", role, text, flags=re.I)
        return text


# ---- the bare files --------------------------------------------------------------------------

def read_bare(source, stations=STATIONS):
    """{station: {relative path: bytes}} from a local DIR or HOST:DIR (one ssh tar, read in memory; nothing
    is written here). Only each station's own folder is read."""
    out = {st: {} for st in stations}
    if re.fullmatch(r"[A-Za-z0-9_.-]+:.+", source) and not os.path.isdir(source):
        host, d = source.split(":", 1)
        r = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", host,
                            "tar -C " + shlex.quote(d) + " -cf - " + " ".join(shlex.quote(s) for s in stations)],
                           capture_output=True, stdin=subprocess.DEVNULL)
        if r.returncode != 0:
            raise Refused(f"the bare files cannot be read from {host}: {r.stderr.decode(errors='replace').strip()[-200:]}")
        with tarfile.open(fileobj=io.BytesIO(r.stdout)) as tf:
            for mem in tf.getmembers():
                parts = mem.name.lstrip("./").split("/", 1)
                if mem.isfile() and len(parts) == 2 and parts[0] in out:
                    out[parts[0]][parts[1]] = tf.extractfile(mem).read()
        return out
    for st in stations:
        root = os.path.join(source, st)
        if not os.path.isdir(root):
            continue
        for dp, dns, fns in os.walk(root):
            dns.sort()
            for fn in fns:
                p = os.path.join(dp, fn)
                if os.path.isfile(p) and not os.path.islink(p):
                    with open(p, "rb") as fh:
                        out[st][os.path.relpath(p, root)] = fh.read()
    return out


def first_address(data):
    """The first valid call in an own-address file, as the core reads it (core.cpp:278-293): one per
    line, # starts a comment, the first word upper-cased with @ dropped."""
    for ln in data.decode(errors="replace").splitlines():
        w = ln.split("#", 1)[0].split()
        if w:
            a = w[0].upper().replace("@", "")
            if CALL_RE.fullmatch(a) and a != "ALL":
                return a
    return None


def parse_argv(data):
    """core.argv: the core's command line, as a shell would split it (backslash-newlines joined)."""
    return shlex.split(data.decode().replace("\\\n", " "))


def argv_flag(argv, flag):
    vals = [argv[i + 1] for i, t in enumerate(argv[:-1]) if t == flag]
    vals += [t.split("=", 1)[1] for t in argv if t.startswith(flag + "=")]
    return vals


def conf_station(data):
    """The last non-blank `station =` in an appliance.conf, as config.cpp reads it, or None."""
    v = None
    for ln in data.decode(errors="replace").splitlines():
        ln = ln.split("#", 1)[0]
        mt = re.match(r"\s*station\s*=\s*(.*?)\s*$", ln)
        if mt:
            x = mt.group(1)
            if len(x) >= 2 and x[0] == x[-1] == '"':
                x = x[1:-1]
            if x:
                v = x
    return v


def env_values(data):
    out = {}
    for ln in data.decode(errors="replace").splitlines():
        ln = ln.strip()
        if ln and not ln.startswith("#") and "=" in ln:
            k, v = ln.split("=", 1)
            out[k.strip()] = v.strip().strip('"')
    return out


def runtime_value(value):
    """A map key line's VALUE with a leading %t/ made the station user's runtime directory (systemd's %t, as the
    scanner's drop-in reads it: XDG_RUNTIME_DIR, else /run/user/UID). --fresh runs as the station user."""
    if value.startswith("%t/"):
        return os.path.join(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}", value[3:])
    return value


def conf_keys(text):
    """A key = value file's settings as gale-rx reads them (radio_mode.read_kv): # starts a comment, keys are
    lower-cased, and the last line that sets a key wins."""
    out = {}
    for ln in text.splitlines():
        k, sep, v = ln.split("#", 1)[0].partition("=")
        if sep:
            out[k.strip().lower()] = v.strip()
    return out


def with_keys(text, keys):
    """text, a key = value file, with each of keys ({key: value}) set, as the map's key lines say: the first line
    that sets a key takes the value and any later line that sets it goes; a key no line sets is added at the end.
    Every other line is kept as it is."""
    out, done = [], set()
    for ln in text.splitlines():
        k, sep, _ = ln.split("#", 1)[0].partition("=")
        key = k.strip().lower()
        if sep and key in keys:
            if key not in done:
                done.add(key)
                out.append(f"{key} = {keys[key]}")
            continue
        out.append(ln)
    missing = [k for k in keys if k not in done]
    if missing:
        out.append("# set by --fresh, from the station map's key lines (docs/deploy-station.md, \"The map\")")
        out += [f"{k} = {keys[k]}" for k in missing]
    return "\n".join(out) + "\n"


def table_target(rel):
    """Where README's table puts a services/, channels/ or radios bare file, or None."""
    if re.fullmatch(r"services/[a-z0-9_-]+\.json|channels/[a-z0-9_-]+\.json|radios\.json|radios/[A-Za-z0-9_.-]+\.json", rel):
        return os.path.join(TABLE_DIR, rel)
    return None


def identities(files):
    """{service: (identity file relative to gale-dir, its first address or None)} for each worked table
    that names an identity file; and the list of table problems."""
    out, probs = {}, []
    for rel, data in sorted(files.items()):
        mt = re.fullmatch(r"services/([a-z0-9_-]+)\.json", rel)
        if not mt:
            continue
        try:
            t = json.loads(data)
        except ValueError as ex:
            probs.append(f"{rel} is not JSON: {ex}")
            continue
        if t.get("service") != mt.group(1):
            probs.append(f"{rel}: its service is not its file's stem")
            continue
        idf = (t.get("keying") or {}).get("identity_file")
        if t.get("worked") is True and idf:
            data = files.get(os.path.join("identity", idf))
            out[mt.group(1)] = (idf, first_address(data) if data is not None else None)
    return out, probs


# ---- the 5066 node address (docs/deploy-station.md, "The 5066 node address") -------------------------------
# One value per station per service, set in the bare files only: identity/<service>/own_5066_address.txt, beside
# own_address.txt. STANAG 5066 node addresses are 28 bits (Annex A, A.2.2.28.1); 0 and 0x0FFFFFFF (all stations)
# are not a node's. The peer map is never typed: --fresh builds peer/<service>/peer_5066_addresses.txt for each
# station from the other station's identity address and 5066 address in that service. No value is ever printed.
S5066_OWN = "own_5066_address.txt"
S5066_PEERS = "peer_5066_addresses.txt"
S5066_RE = re.compile(r"0x[0-9A-Fa-f]{1,7}")
S5066_MAX = 0x0FFFFFFE


def s5066_value(data):
    """(the address as an int, None), (None, None) for a file with no value, or (None, why) for one that does not
    parse. One value line; # starts a comment."""
    vals = [ln.split("#", 1)[0].strip() for ln in data.decode(errors="replace").splitlines()]
    vals = [v for v in vals if v]
    if not vals:
        return None, None
    if len(vals) > 1 or not S5066_RE.fullmatch(vals[0]):
        return None, "it is not one value, 0x and 1 to 7 hex digits (28 bits, STANAG 5066 Annex A)"
    a = int(vals[0], 16)
    if not 1 <= a <= S5066_MAX:
        return None, "0 and 0x0FFFFFFF (all stations) are not a node's address"
    return a, None


def arq_services(files):
    """The services a station runs ARQ in: each worked table that transmits and lists the ale waveform (the 5066
    node rides an ALE link, docs/station-controller.md, "The 5066 node")."""
    out = []
    for rel, data in sorted(files.items()):
        mt = re.fullmatch(r"services/([a-z0-9_-]+)\.json", rel)
        if not mt:
            continue
        try:
            t = json.loads(data)
        except ValueError:
            continue
        if t.get("worked") is True and t.get("transmit") is True and ALE_MODE in ((t.get("radio") or {}).get("waveforms") or []):
            out.append(mt.group(1))
    return out


def s5066_own(files, svc):
    """(address or None, why or None) of a station's own 5066 node address in svc; why says what is missing."""
    data = files.get(os.path.join("identity", svc, S5066_OWN))
    if data is None:
        return None, f"identity/{svc}/{S5066_OWN} is missing"
    a, why = s5066_value(data)
    if a is None:
        return None, f"identity/{svc}/{S5066_OWN} " + (why or "holds no value")
    return a, None


def add_peer_files(sets):
    """Each station's peer/<service>/peer_5066_addresses.txt, built from the other stations' identity address and
    5066 address in each service it runs ARQ in: one line per peer, ALE-ADDRESS 0xADDRESS. A peer with either
    missing is left out (T2 names it). Refused when the bare files hold a peer/ file of their own: it is built here,
    never typed."""
    for st, files in sets.items():
        if any(r.startswith("peer/") for r in files):
            raise Refused(f"{st}'s bare files hold a peer/ file: --fresh builds the peer map, it is never typed")
    for st, files in sets.items():
        for svc in arq_services(files):
            lines = []
            for o, ofiles in sorted(sets.items()):
                if o == st:
                    continue
                addr = identities(ofiles)[0].get(svc, (None, None))[1]
                a, _ = s5066_own(ofiles, svc)
                if addr and a is not None:
                    lines.append(f"{addr} 0x{a:07X}")
            files[os.path.join("peer", svc, S5066_PEERS)] = (
                "# built by --fresh from the other station's bare files: ALE-ADDRESS 5066-ADDRESS\n"
                + "".join(x + "\n" for x in lines)).encode()
    return sets


def s5066_t2(sets, stations=STATIONS):
    """T2's 5066 node address check, from the bare files on saga: every service a station runs ARQ in has a value,
    and no two stations share one (compared across all the stations' bare files, whatever `stations` names). Each
    FAIL names the station and the service only, never a value."""
    fails, seen = [], {}
    for st, files in sorted(sets.items()):
        for svc in arq_services(files):
            a, why = s5066_own(files, svc)
            if a is None:
                if st in stations:
                    fails.append(f"FAIL {st} {svc}: no 5066 node address: {why} (STANAG 5066 ARQ runs in {svc})")
                continue
            seen.setdefault(a, []).append((st, svc))
    for a, who in seen.items():
        if len({st for st, _ in who}) > 1 and any(st in stations for st, _ in who):
            fails.append("FAIL " + " and ".join(f"{st} {svc}" for st, svc in who) + ": the same 5066 node address "
                         "(each station's must be its own)")
    return fails


def tx_mount_problems(data):
    """Why the bare mount unit for the RAM outbox is refused ([] when it is not): a tmpfs at TX_DIR, size TX_RAM_MIN_MB
    to TX_RAM_MAX_MB (size=NM, or NK/NG), mode 0700 owned by a numeric uid and gid (the station user's: the kernel's
    tmpfs takes no name), nosuid, nodev, noexec, and installed for multi-user.target. The values are never echoed."""
    try:
        text = data.decode()
    except UnicodeDecodeError:
        return [f"{TX_MOUNT_BARE} is not text"]
    sec, kv = None, {}
    for ln in text.splitlines():
        ln = ln.strip()
        if not ln or ln[0] in "#;":
            continue
        if ln.startswith("[") and ln.endswith("]"):
            sec = ln[1:-1]
            continue
        k, sep, v = ln.partition("=")
        if sep and sec:
            kv[(sec, k.strip())] = v.strip()
    out = []
    for key, want in ((("Mount", "What"), "tmpfs"), (("Mount", "Type"), "tmpfs"), (("Mount", "Where"), TX_DIR),
                      (("Install", "WantedBy"), "multi-user.target")):
        if kv.get(key) != want:
            out.append(f"{TX_MOUNT_BARE}: [{key[0]}] {key[1]} must be {want}")
    opts = {}
    for o in (kv.get(("Mount", "Options")) or "").split(","):
        k, _, v = o.strip().partition("=")
        if k:
            opts[k] = v
    mt = re.fullmatch(r"([0-9]{1,7})([kKmMgG])", opts.get("size", ""))
    mb = None if not mt else int(mt.group(1)) * {"k": 1 / 1024, "m": 1, "g": 1024}[mt.group(2).lower()]
    if mb is None:
        out.append(f"{TX_MOUNT_BARE}: Options must give size=N with K, M or G (the RAM outbox is capped)")
    elif not TX_RAM_MIN_MB <= mb <= TX_RAM_MAX_MB:
        out.append(f"{TX_MOUNT_BARE}: size must be {TX_RAM_MIN_MB}M to {TX_RAM_MAX_MB}M (the RAM outbox's cap)")
    if opts.get("mode") != "0700":
        out.append(f"{TX_MOUNT_BARE}: Options must give mode=0700 (the station user's own)")
    if not (re.fullmatch(r"[0-9]{1,9}", opts.get("uid", "")) and re.fullmatch(r"[0-9]{1,9}", opts.get("gid", ""))):
        out.append(f"{TX_MOUNT_BARE}: Options must give the station user's uid= and gid= as numbers")
    elif opts["uid"] == "0":
        out.append(f"{TX_MOUNT_BARE}: the RAM outbox belongs to the station user, not root")
    missing = [f for f in TX_MOUNT_FLAGS if f not in opts]
    if missing:
        out.append(f"{TX_MOUNT_BARE}: Options must give {', '.join(missing)}")
    return out


def gale_key_tx_problems(data):
    """gale-key.conf, where the map places one: its outbox is the RAM outbox and its keyed-dir lies in it, so a key
    reads and writes no disk (issue #98)."""
    kv = conf_keys(data.decode(errors="replace"))
    out = []
    if kv.get("outbox") != TX_DIR:
        out.append(f"gale-key.conf's outbox must be the RAM outbox {TX_DIR}")
    kd = kv.get("keyed-dir") or ""
    if not kd.startswith(TX_DIR + "/") or ".." in kd.split("/"):
        out.append(f"gale-key.conf's keyed-dir must lie in the RAM outbox {TX_DIR}")
    return out


def idle_cpu_argv_problems(m, argv, blob):
    """core.argv's --idle-cpu-file, where the map places IDLE_CPU_BARE: given once, and the file HEALTH_UNIT writes
    (its --idle-cpu-output, %h the station user's home). The home is where core.argv's program sits: the map's
    CORE_REPO checkout is ~/<path>, so the program's path up to /<path>/ is the home. Returns the causes."""
    if not any(e["kind"] == "bare" and e["src"] == IDLE_CPU_BARE for e in m["entries"]):
        return []
    unit = blob(DEPLOY_REPO, HEALTH_UNIT) or b""
    try:
        words = shlex.split(" ".join(ln for ln in unit.decode(errors="replace").splitlines()
                                     if ln.startswith("ExecStart=")))
    except ValueError:
        words = []
    out_ = argv_flag(words, "--idle-cpu-output")
    if len(out_) != 1 or not out_[0].startswith("%h/"):
        return [f"{DEPLOY_REPO}:{HEALTH_UNIT} gives no --idle-cpu-output under %h, so --fresh cannot tell the file "
                f"core.argv's {IDLE_CPU_FLAG} must name"]
    co = (m.get("repos") or {}).get(CORE_REPO)
    rel = os.path.relpath(co, "/nonexistent-home") if co else ".."
    prog = argv[0] if argv else ""
    mark = "/" + rel + "/"
    at = prog.find(mark, 1) if prog.startswith("/") and not rel.startswith("..") else -1
    home = prog[:at] if at > 0 else None
    if home is None:
        return [f"core.argv's program is not in the map's {CORE_REPO} checkout (~/...), so --fresh cannot tell the "
                f"station user's home for {IDLE_CPU_FLAG}"]
    want = os.path.normpath(home + "/" + out_[0][len("%h/"):])
    got = argv_flag(argv, IDLE_CPU_FLAG)
    if not got:
        return [f"core.argv gives no {IDLE_CPU_FLAG}, and the map places {IDLE_CPU_BARE} (the idle CPU notice): "
                f"add `{IDLE_CPU_FLAG} {want}` to core.argv, the file {HEALTH_UNIT} writes"]
    if len(got) != 1 or os.path.normpath(got[0]) != want:
        return [f"core.argv's {IDLE_CPU_FLAG} is not {want}, the file {HEALTH_UNIT} writes: give "
                f"`{IDLE_CPU_FLAG} {want}` once in core.argv"]
    return []


def validate(station, m, sets, blob):
    """Check a station's bare files against the map and the other station's. Returns the facts the
    station side needs; raises Refused naming every cause. blob(repo, src) is the checkout's file at HEAD."""
    files = sets.get(station) or {}
    other = [s for s in sets if s != station]
    causes, notes = [], []
    if not files:
        raise Refused(f"no bare files for {station}")
    real = {r: d for r, d in files.items() if not r.endswith(NOTE_SUFFIXES)}
    notes = sorted(r for r in files if r.endswith(NOTE_SUFFIXES))
    # the core's command line and the call
    argv = None
    if "core.argv" not in real:
        causes.append("core.argv is missing (the core's command line)")
    else:
        try:
            argv = parse_argv(real["core.argv"])
        except ValueError as ex:
            causes.append(f"core.argv does not parse: {ex}")
    call = db_dir = port = None
    if argv:
        st = argv_flag(argv, "--station")
        if len(st) != 1:
            causes.append(f"core.argv gives --station {len(st)} times; it must give the station call once")
        elif not CALL_RE.fullmatch(st[0]) or st[0] == "ALL":
            causes.append("core.argv's --station is not a call (A-Z, 0-9 and -, at most 16; frame.cpp:72-78)")
        else:
            call = st[0]
        dd = argv_flag(argv, "--db-dir")
        want_parent = os.path.join(STORE_ROOT, "greybeard-ale", station)
        if len(dd) != 1 or os.path.dirname(os.path.normpath(dd[0])) != want_parent:
            causes.append(f"core.argv's --db-dir must be one directory in {want_parent} (the station's store)")
        else:
            db_dir = os.path.normpath(dd[0])
        pp = argv_flag(argv, "--api-port")
        if len(pp) != 1 or not pp[0].isdigit():
            causes.append("core.argv gives no --api-port")
        else:
            port = int(pp[0])
        causes += idle_cpu_argv_problems(m, argv, blob)
    # Every worked service's identity is the station call (rule 12).
    ids, probs = identities(real)
    causes += probs
    if not any(re.fullmatch(r"services/[a-z0-9_-]+\.json", r) for r in real):
        causes.append("no services/<service>.json: the station would work no service")
    # ALE ANSWER: every worked table that sends and offers the ale waveform lists ale in automatic_modes, or
    # --fresh refuses before it changes anything (the step would have nothing to grant)
    for rel in sorted(r for r in real if re.fullmatch(r"services/[a-z0-9_-]+\.json", r)):
        try:
            t = json.loads(real[rel])
        except ValueError:
            continue
        if t.get("worked") is True and t.get("transmit") is True and ALE_MODE in ((t.get("radio") or {}).get("waveforms") or []) \
                and ALE_MODE not in ((t.get("messages") or {}).get("automatic_modes") or []):
            causes.append(f"{rel}: automatic_modes has no {ALE_MODE}: --fresh grants ALE ANSWER through the steps, "
                          "as DUMMY LOAD (Alex, 2026-11-30)")
    # the 5066 node address: a value that does not parse refuses; an empty file is allowed here and fails T2
    for svc in arq_services(real):
        data = real.get(os.path.join("identity", svc, S5066_OWN))
        if data is not None and s5066_value(data)[1]:
            causes.append(f"identity/{svc}/{S5066_OWN}: {s5066_value(data)[1]}")
    for svc, (idf, addr) in sorted(ids.items()):
        if addr is None:
            causes.append(f"the {svc} table names identity file {idf}, and identity/{idf} is missing or holds no address")
        elif call and addr != call:
            causes.append(f"the {svc} address is not the station call (rule 12: the station call is that address)")
    if "appliance.conf" in real and call:
        cs = conf_station(real["appliance.conf"])
        if cs is not None and cs != call:
            causes.append("appliance.conf's station is not core.argv's --station")
    # every file has one place, and every bare line has its file
    bare_lines = {e["src"]: e for e in m["entries"] if e["kind"] == "bare"}
    copies = {e["run"]: e for e in m["entries"] if e["kind"] == "copy"}
    for rel in sorted(real):
        if rel in ("core.argv", "book.csv", "core-channels.csv", "core-settings.conf") or rel.startswith("db-dir/") or rel in bare_lines:
            if rel.startswith("db-dir/") and "/" in rel[len("db-dir/"):]:
                causes.append("a db-dir bare file is in a subfolder; the core's db-dir files are flat")
            continue
        tgt = table_target(rel)
        if tgt and tgt in copies:
            e = copies[tgt]
            if blob(e["repo"], e["src"]) != real[rel]:
                causes.append(f"{rel} differs from {e['repo']}:{e['src']}, which the map copies to {tgt}: "
                              f"one master; make them the same")
            continue
        causes.append(f"{rel} has no place: no bare line in the map names it")
    for src, e in sorted(bare_lines.items()):
        if src not in real:
            causes.append(f"{src} is missing (the map's {e['line']} places it at {e['run']})")
    # the book: the other station's address, from its own identity file
    book_rows = []
    if "book.csv" in real:
        try:
            rows = list(csv.DictReader(io.StringIO(real["book.csv"].decode())))
            head = tuple(csv.reader(io.StringIO(real["book.csv"].decode())).__next__())
        except (ValueError, StopIteration, UnicodeDecodeError) as ex:
            rows, head = [], ()
            causes.append(f"book.csv does not parse: {ex}")
        if head and not set(head) <= set(BOOK_COLUMNS):
            causes.append(f"book.csv has a column book_import drops: {sorted(set(head) - set(BOOK_COLUMNS))}")
        known = {}
        for o in other:
            for svc, (_, addr) in identities(sets[o])[0].items():
                if addr:
                    known.setdefault(svc, set()).add(addr)
        for r in rows:
            svc, addr = r.get("service"), r.get("call") or r.get("name")
            if svc not in ids and not any(f"services/{svc}.json" == x for x in real):
                causes.append("a book.csv row names a service this station does not have")
            elif addr not in known.get(svc, set()):
                causes.append("a book.csv row is not the other station's address in its service "
                              "(from the other station's identity file)")
            else:
                book_rows.append((svc, addr))
        if not rows:
            causes.append("book.csv holds no row")
    else:
        causes.append("book.csv is missing (the other station's address, for the book)")
    # the core's channel plan: every worked, transmitting service's park channel is in it
    chan_rows = []
    if "core-channels.csv" in real:
        try:
            text = real["core-channels.csv"].decode()
            head = tuple(next(csv.reader(io.StringIO(text))))
            rows = list(csv.DictReader(io.StringIO(text)))
        except (ValueError, StopIteration, UnicodeDecodeError) as ex:
            head, rows = (), []
            causes.append(f"core-channels.csv does not parse: {ex}")
        if head and (head[0] != "name" or not set(head) <= set(CHANNEL_COLUMNS) or "service" not in head):
            causes.append(f"core-channels.csv's columns must be name and service, with any of {', '.join(CHANNEL_COLUMNS)}")
        for r in rows:
            svc, name = r.get("service"), (r.get("name") or "").strip()
            table = real.get(f"channels/{svc}.json")
            if f"services/{svc}.json" not in real:
                causes.append("a core-channels.csv row names a service this station has no table for")
            elif not CALL_RE.fullmatch(name.upper()):
                causes.append("a core-channels.csv row's name is not a designator")
            elif table is not None and name.upper() not in {(c.get("label") or "").upper()
                                                             for c in json.loads(table).get("channels") or []}:
                causes.append(f"core-channels.csv's {name} is not in channels/{svc}.json (the controller's table)")
            else:
                chan_rows.append({k: r[k] for k in CHANNEL_COLUMNS if k in r and r[k] is not None})
        for rel, data in sorted(real.items()):
            mt = re.fullmatch(r"services/([a-z0-9_-]+)\.json", rel)
            if not mt:
                continue
            t = json.loads(data)
            park = (t.get("receive") or {}).get("park_channel")
            if t.get("worked") is True and t.get("transmit") is True and park and \
                    park.upper() not in {c["name"].upper() for c in chan_rows if c.get("service") == mt.group(1)}:
                causes.append(f"core-channels.csv lacks the {mt.group(1)} park channel {park}: every send would be refused")
    else:
        causes.append("core-channels.csv is missing (the core's channel plan: an empty plan refuses every send)")
    # the core's settings: only the keys --fresh knows, and the PTT line the same as gale-key's
    settings = {}
    if "core-settings.conf" in real:
        for ln in real["core-settings.conf"].decode(errors="replace").splitlines():
            ln = ln.split("#", 1)[0].strip()
            if not ln:
                continue
            k, _, val = ln.partition("=")
            k, val = k.strip(), val.strip().strip('"')
            if k not in CORE_SETTINGS:
                causes.append(f"core-settings.conf sets {k}; --fresh sets only {', '.join(CORE_SETTINGS)}")
            elif val not in CORE_SETTINGS[k]:
                causes.append(f"core-settings.conf's {k} is not one of {', '.join(CORE_SETTINGS[k])}")
            else:
                settings[k] = val
    gk = None
    for ln in (real.get("gale-key.conf") or b"").decode(errors="replace").splitlines():
        ln = ln.split("#", 1)[0]
        if "=" in ln and ln.split("=", 1)[0].strip() == "ptt-line":
            gk = ln.split("=", 1)[1].strip()
    if gk and (settings.get("ptt-line") or "").upper() != gk.upper():
        causes.append("gale-key.conf names a PTT line, and core-settings.conf's ptt-line is not the same: the core and "
                      "kiosk would read another line than gale-key keys")
    # outgoing audio in RAM (issue #98): the mount unit's form and cap, and gale-key's outbox in it
    if TX_MOUNT_BARE in bare_lines and TX_MOUNT_BARE in real:
        causes += tx_mount_problems(real[TX_MOUNT_BARE])
    if "gale-key.conf" in bare_lines and "gale-key.conf" in real:
        causes += gale_key_tx_problems(real["gale-key.conf"])
    if causes:
        raise Refused("; ".join(causes))
    return {"call": call, "argv": argv, "db_dir": db_dir, "port": port, "ids": ids, "notes": notes,
            "book_rows": book_rows, "channels": chan_rows, "settings": settings}


def t2_env(sets):
    """GALE_RT_* for T2, from the bare test/gale-roundtrip.env; each address must be its station's
    identity address (else T2 would check the wrong address)."""
    src = [s for s in sets if T2_ENV in sets[s]]
    if len(src) != 1:
        raise Refused(f"{T2_ENV} must be in exactly one station's bare files (found in {len(src)})")
    env = env_values(sets[src[0]][T2_ENV])
    for st in STATIONS:
        k = f"GALE_RT_{st.upper()}_ADDR"
        addrs = {a for _, a in identities(sets.get(st) or {})[0].values()}
        if env.get(k) not in addrs:
            raise Refused(f"{T2_ENV}: {k} is not {st}'s identity address")
    return {k: v for k, v in env.items() if k.startswith("GALE_RT_")}


def mask_pairs(sets, station):
    pairs = []
    for st, files in sets.items():
        for svc, (_, a) in identities(files)[0].items():
            if a:
                pairs.append((a, f"<{st} {svc} address>"))
        for svc in arq_services(files):
            n, _ = s5066_own(files, svc)
            if n is not None:  # every spelling a log could carry
                for v in {f"0x{n:07X}", f"0x{n:07x}", f"0x{n:X}", f"0x{n:x}"}:
                    pairs.append((v, f"<{st} {svc} 5066 address>"))
        if "core.argv" in files:
            for v in argv_flag(parse_argv(files["core.argv"]), "--station"):
                pairs.append((v, f"<{st} call>"))
    return pairs


# ---- the station side ------------------------------------------------------------------------

class Sys:
    """What the station side asks of its host. The tests replace it with a fake host."""
    sudo = ["sudo", "-n"]
    store_root = STORE_ROOT

    def run(self, argv, data=None, check=True, env=None):
        r = subprocess.run(argv, input=data, capture_output=True, env=env)
        if check and r.returncode != 0:
            raise Failed(f"{' '.join(argv[:5])}: exit {r.returncode}: {r.stderr.decode(errors='replace').strip()[-300:]}")
        return r

    def hostname(self):
        return socket.gethostname().split(".")[0]

    def can_sudo(self):
        return self.run(self.sudo + ["true"], check=False).returncode == 0

    def store_mounted(self):
        return self.run(["mountpoint", "-q", self.store_root], check=False).returncode == 0

    def systemctl(self, scope, *args, check=True):
        pre = ["systemctl", "--user"] if scope == "user" else self.sudo + ["systemctl"]
        env = None
        if scope == "user":
            env = dict(os.environ, XDG_RUNTIME_DIR=os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}")
        return self.run(pre + list(args), check=check, env=env)

    def unit_start(self, ds, scope, unit, job=False):
        """(ActiveState, start as unix seconds) of a map's unit as verify reads it, or None (deploy_station.py
        unit_start and job_start; a Pi's unit from the remote's probe)."""
        return (ds.job_start if job else ds.unit_start)(scope, unit)

    def restart_unit(self, ds, scope, unit):
        """systemctl restart, here or on the map's remote (the Pi) for REMOTE:UNIT."""
        rem, ru = ds.on_remote(unit)
        if rem:
            rem.restart(ru)
        else:
            self.systemctl(scope, "restart", unit)

    def show(self, scope, unit, *props):
        r = self.systemctl(scope, "show", unit, *[x for p in props for x in ("-p", p)], check=False)
        return dict(ln.split("=", 1) for ln in r.stdout.decode(errors="replace").splitlines() if "=" in ln)

    def read_root(self, path):
        """A file's bytes, through sudo when this user cannot read it; None when it is not there."""
        if not os.path.lexists(path):
            return None
        if os.access(path, os.R_OK):
            with open(path, "rb") as fh:
                return fh.read()
        r = self.run(self.sudo + ["cat", "--", path], check=False)
        return r.stdout if r.returncode == 0 else None

    def package_installed(self, name):
        """True when dpkg has the Debian package installed (dpkg-query's Status ends "installed")."""
        r = self.run(["dpkg-query", "-W", "-f=${Status}", name], check=False)
        return r.returncode == 0 and r.stdout.decode(errors="replace").strip().endswith(" installed")

    def install_package(self, name):
        """apt-get install -y NAME through sudo -n, with no question asked (DEBIAN_FRONTEND=noninteractive): the
        map's package line (chrony; installing it removes systemd-timesyncd). Failed, naming apt-get's exit and its
        last words, when it fails."""
        r = self.run(self.sudo + ["env", "DEBIAN_FRONTEND=noninteractive", "apt-get", "install", "-y", "-q", name],
                     check=False)
        if r.returncode != 0:
            tail = (r.stderr or r.stdout or b"").decode(errors="replace").strip()[-300:]
            raise Failed(f"{name}: apt-get install failed: exit {r.returncode}: {tail}")

    def move_aside(self, path, to):
        """Rename a file beside itself (never deleted): sudo when its directory is not this user's."""
        pre = [] if os.access(os.path.dirname(path), os.W_OK) else self.sudo
        self.run(pre + ["mv", "-n", "-T", "--", path, to])
        if os.path.lexists(path) or not os.path.lexists(to):
            raise Failed(f"{path} was not moved aside to {to}")

    def core_cmdlines(self):
        """The command line of every appliance-core process in the core unit's cgroup."""
        out = []
        for pid in os.listdir("/proc"):
            if not pid.isdigit():
                continue
            try:
                with open(f"/proc/{pid}/cgroup") as fh:
                    if f"/{CORE_UNIT}" not in fh.read():
                        continue
                with open(f"/proc/{pid}/cmdline", "rb") as fh:
                    a = [x.decode(errors="replace") for x in fh.read().split(b"\0") if x]
            except OSError:
                continue
            if a and os.path.basename(a[0]) == "appliance-core":
                out.append(a)
        return out

    def holders(self, d):
        """Pids with a file open under d (sudo, so other users' processes count)."""
        r = self.run(self.sudo + ["find", "/proc", "-maxdepth", "3", "-path", "/proc/[0-9]*/fd/*",
                                  "-lname", d.rstrip("/") + "/*"], check=False)
        return sorted({ln.split("/")[2] for ln in r.stdout.decode(errors="replace").splitlines() if ln.startswith("/proc/")})

    def api(self, port, req, timeout=20):
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(timeout)
        try:
            s.connect(("127.0.0.1", port))
            s.sendall(json.dumps(req, separators=(",", ":")).encode() + b"\n")
            buf = b""
            while not buf.endswith(b"\n"):
                chunk = s.recv(1 << 20)
                if not chunk:
                    break
                buf += chunk
        finally:
            s.close()
        return json.loads(buf)

    def ctl(self, req, timeout=20):
        """One read of the station controller's control socket (CTL_SOCK): its JSON answer."""
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(timeout)
        try:
            s.connect(CTL_SOCK)
            s.sendall(json.dumps(req, separators=(",", ":")).encode() + b"\n")
            buf = b""
            while not buf.endswith(b"\n"):
                chunk = s.recv(1 << 20)
                if not chunk:
                    break
                buf += chunk
        finally:
            s.close()
        return json.loads(buf)

    def step(self, port, step, wait=1.0, **fields):
        """A step as the kiosk takes it (SETTINGS > STEPS): step_prepare (with fields, as service), then
        step_confirm with the typed answer the controller's question gives and confirm Y, on one connection,
        past the arming time."""
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(60)
        f = None
        try:
            s.connect(("127.0.0.1", port))
            f = s.makefile("rwb")

            def call(req):
                f.write(json.dumps(req, separators=(",", ":")).encode() + b"\n")
                f.flush()
                return json.loads(f.readline())
            prep = call(dict({"cmd": "step_prepare", "step": step}, **fields))
            if not prep.get("ok") or not prep.get("prepare_id") or not (prep.get("confirm") or {}).get("phrase"):
                return prep, None
            time.sleep(wait)
            done = call({"cmd": "step_confirm", "prepare_id": prep["prepare_id"],
                         "answer": prep["confirm"]["phrase"], "confirm": "Y"})
            return prep, done
        finally:
            if f is not None:
                f.close()
            s.close()

    def sleep(self, s):
        time.sleep(s)


def utc_unix(text):
    """A controller's UTC time to the second ("2026-12-01T14:49:33Z") as Unix seconds, or None."""
    try:
        return calendar.timegm(time.strptime(str(text), "%Y-%m-%dT%H:%M:%SZ"))
    except (TypeError, ValueError):
        return None


def sha_bytes(b):
    return hashlib.sha256(b).hexdigest()


def sha_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def tree_sums(root):
    """{relative path: (kind, sha256 or link target, mode)} of every entry under root: what a copy and a
    move must keep."""
    out = {}
    for dp, dns, fns in os.walk(root):
        for n in dns + fns:
            p = os.path.join(dp, n)
            rel = os.path.relpath(p, root)
            st = os.lstat(p)
            if os.path.islink(p):
                out[rel] = ("link", os.readlink(p), 0)
            elif os.path.isdir(p):
                out[rel] = ("dir", "", st.st_mode & 0o7777)
            else:
                out[rel] = ("file", sha_file(p), st.st_mode & 0o7777)
    return out


# The scanner's own write probe, not a record: scripts/ale_scan_gangleri.sh writes .ale-scan-probe.<pid> (and its
# hard link .l) in each store dir and first clears any .ale-scan-probe.* an earlier killed probe left. A --fresh that
# restarts the scanner makes it clear one the snapshot had listed (2026-12-08, RECORDS BREACH gone). Only these names.
SCAN_PROBE = re.compile(r"^\.ale-scan-probe\.\d+(\.l)?$")


def measure_store(root, skip):
    """{path: (inode, size, mtime_ns, sha256 or None)} of every file under root, outside the paths in
    skip. A file this user cannot read is measured by stat alone."""
    out = {}
    skip = {os.path.normpath(s) for s in skip}
    for dp, dns, fns in os.walk(root):
        dns[:] = [d for d in dns if os.path.join(dp, d) not in skip]
        for fn in fns:
            if SCAN_PROBE.match(fn):
                continue
            p = os.path.join(dp, fn)
            try:
                st = os.lstat(p)
            except OSError:
                continue
            if not os.path.isfile(p) or os.path.islink(p):
                continue
            try:
                h = sha_file(p)
            except OSError:
                h = None
            out[p] = (st.st_ino, st.st_size, st.st_mtime_ns, h)
    return out


# Files in the store that their own writer replaces by rename on a timer: another inode after a run is that writer at
# work, not a breach. Each with its reason, printed as a RECORDS note. Measured on Gangleri on 2026-12-01: ale-health
# (ale-health.timer, every 5 min) writes health/health.json through os.replace (tools/ale_health.py), so a --fresh
# that spans a 5-minute mark sees it replaced.
REPLACED_BY_WRITER = (
    (re.compile(r"/greybeard-ale/[^/]+/health/health\.json$"),
     "ale-health rewrites it every 5 min by rename (tools/ale_health.py, ale-health.timer)"),
)


def store_breaches(before, after_root, skip, notes=None):
    """What changed in the store that a live writer cannot explain: a file that was there and is gone or
    was replaced, one that shrank, and one whose bytes changed while its mtime did not. A file another
    writer appended to or rewrote in place (its mtime moved, same inode, not shorter) is not a breach, nor is
    one REPLACED_BY_WRITER names, replaced by rename: that goes in notes (a list), with its reason."""
    out = []
    for p, (ino, size, mt, h) in sorted(before.items()):
        try:
            st = os.lstat(p)
        except OSError:
            out.append(f"gone: {p}")
            continue
        if st.st_ino != ino:
            why = next((w for rx, w in REPLACED_BY_WRITER if rx.search(p)), None)
            if why is not None:
                if notes is not None:
                    notes.append(f"replaced by its own writer, allowed: {p}: {why}")
                continue
            out.append(f"replaced (another inode): {p}")
        elif st.st_size < size:
            out.append(f"shrank: {p}")
        elif st.st_mtime_ns == mt and h is not None:
            try:
                if sha_file(p) != h:
                    out.append(f"changed with its mtime unchanged: {p}")
            except OSError:
                out.append(f"unreadable after: {p}")
    return out


def unit_marks(sysx, units):
    out = {}
    for scope, unit in units:
        kv = sysx.show(scope, unit, "LoadState", "ActiveState", "MainPID", "ActiveEnterTimestampMonotonic")
        if kv.get("LoadState") == "loaded":
            out[f"{scope} {unit}"] = (kv.get("ActiveState"), kv.get("MainPID"), kv.get("ActiveEnterTimestampMonotonic"))
    return out


def state_marks(sysx, d):
    """gale-key's state directory, read through sudo: {path: (size, mtime, sha256)}; {} when it is not there."""
    r = sysx.run(sysx.sudo + ["find", d, "-type", "f", "-printf", "%s %T@ %p\\n"], check=False)
    if r.returncode != 0:
        return {}
    out = {}
    for ln in r.stdout.decode(errors="replace").splitlines():
        size, mt, p = ln.split(" ", 2)
        data = sysx.read_root(p)
        out[p] = (int(size), mt, sha_bytes(data) if data is not None else None)
    return out


def state_breaches(before, after):
    out = []
    for p, (size, mt, h) in sorted(before.items()):
        a = after.get(p)
        if a is None:
            out.append(f"gone: {p}")
        elif a[0] < size:
            out.append(f"shrank: {p}")
        elif a[1] == mt and a[2] != h:
            out.append(f"changed with its mtime unchanged: {p}")
    return out


def launcher_vars(text):
    """L= and LIB= of the core's launcher (scripts/install_core.sh writes them), and whether its
    identity guard is on (ID_GUARD=1 and the new-station permit)."""
    v = {}
    for k in ("L", "LIB", "ID_GUARD"):
        mt = re.search(rf"(?m)^{k}=(\S*)$", text)
        v[k] = mt.group(1) if mt else None
    v["guard"] = bool(v["ID_GUARD"]) and '"$L/new-station"' in text
    return v


def same_but_station(have, want):
    """Two core command lines are the same but for --station's value (the launcher takes the call itself)."""
    return len(have) == len(want) and all(
        a == b or (i and have[i - 1] == "--station") for i, (a, b) in enumerate(zip(have, want)))


LAUNCHER_RADIO = re.compile(rb"(?m)^RADIO=\((.*)\)$")


def launcher_core_update(text, running, argv):
    """The launcher scripts/install_core.sh writes (core_launch), with the options core.argv gives and the running
    core lacks added to the end of its RADIO=(...) line, where install_core.sh itself adds them (--idle-cpu-file).
    Every other byte, and every guard of the launcher, is kept. Returns (new text, the flags added), or (None, [])
    when the running core already gives core.argv. Raises Refused, naming why, when the launcher is not that shape
    or core.argv differs from the running core's line in any other way (a changed, dropped or moved option)."""
    if same_but_station(running, argv):
        return None, []
    lines = LAUNCHER_RADIO.findall(text)
    if len(lines) != 1 or text.count(b'"${RADIO[@]}"') != 1:
        raise Refused("core.argv differs from the running core's command line, and the core's launcher is not the "
                      "shape --fresh updates (one RADIO=(...) line, used once in FIXED: scripts/install_core.sh "
                      "core_launch)")
    try:
        radio = shlex.split(lines[0].decode()) if b"$'" not in lines[0] else None
    except ValueError:
        radio = None
    at = [i for i in range(1, len(running) - len(radio) + 1) if running[i:i + len(radio)] == radio] if radio else []
    if len(at) != 1:
        raise Refused("core.argv differs from the running core's command line, and --fresh cannot find the "
                      "launcher's RADIO options in it once")
    end = at[0] + len(radio)
    have = {t for t in running if t.startswith("--")}
    add, j = [], 1
    while j < len(argv):
        if argv[j].startswith("--") and argv[j] not in have:
            take = 2 if j + 1 < len(argv) and not argv[j + 1].startswith("--") else 1
            add += argv[j:j + take]
            j += take
        else:
            j += 1
    if not add or not same_but_station(running[:end] + add + running[end:], argv):
        raise Refused("core.argv differs from the running core's command line beyond options to add after the "
                      "launcher's RADIO options; --fresh adds options to the launcher, and changes, drops or "
                      "moves none")
    line = b"RADIO=(" + lines[0] + b" " + " ".join(shlex.quote(t) for t in add).encode() + b")"
    new = LAUNCHER_RADIO.sub(lambda _m: line, text, count=1)
    return new, [t for t in add if t.startswith("--")]


def launcher_call(conf, own, station_call):
    """The call the launcher gives as --station (its station_of): appliance.conf's station, else the
    first address in L/own_address.txt, else DB/station-call."""
    if conf is not None and conf_station(conf):
        return conf_station(conf)
    if own is not None:
        for ln in own.decode(errors="replace").splitlines():
            w = ln.split("#", 1)[0].split()
            if w:
                return w[0].upper()
    if station_call is not None:
        s = station_call.decode(errors="replace").splitlines()[0].rstrip("\r ") if station_call.strip() else ""
        if CALL_RE.fullmatch(s) and s != "ALL":
            return s
    return None


def unit_with_argv(text, argv):
    """The unit file's text with its ExecStart (and its continuation lines) set to argv."""
    lines, out, i, done = text.splitlines(), [], 0, False
    while i < len(lines):
        ln = lines[i]
        if ln.startswith("ExecStart=") and not done:
            while lines[i].endswith("\\") and i + 1 < len(lines):
                i += 1
            parts, j = [shlex.quote(argv[0])], 1
            while j < len(argv):
                if argv[j].startswith("--") and j + 1 < len(argv) and not argv[j + 1].startswith("--"):
                    parts.append(f"{argv[j]} {shlex.quote(argv[j + 1])}")
                    j += 2
                else:
                    parts.append(shlex.quote(argv[j]))
                    j += 1
            out.append("ExecStart=" + " \\\n  ".join(parts))
            done = True
        else:
            out.append(ln)
        i += 1
    if not done:
        raise Failed("the core's unit file has no ExecStart line")
    return "\n".join(out) + "\n"


def unit_argv(sysx, unit):
    kv = sysx.show("system", unit, "ExecStart")
    mt = re.search(r"argv\[\]=(.*?) ;", kv.get("ExecStart", ""))
    return mt.group(1).split() if mt else None


class Station:
    """The station side of --fresh (docs/deploy-station.md, "A fresh station")."""

    def __init__(self, p, ds, sysx=None, out=None, manifest=None):
        self.p, self.ds, self.sys = p, ds, sysx or Sys()
        self.restarted_untouched = set()  # "scope unit" of a scanner restarted because its build or launcher changed
        self.utc = p["utc"]
        self.mask = Mask(p.get("mask") or [])
        self.out = out or sys.stdout
        self.lines = []
        self.warnings = []
        self.manifest = manifest or ds.MANIFEST
        self.files = {r: base64.b64decode(b) for r, b in p["files"].items()}
        self.started = False  # True from the first change on: the records are then measured

    def say(self, s):
        s = self.mask(s)
        self.lines.append(s)
        print(s, file=self.out, flush=True)

    def warn(self, s):
        self.warnings.append(self.mask(s))
        self.say(f"WARNING {s}")

    # -- the plan: read only
    def prepare(self):
        p, ds, sx = self.p, self.ds, self.sys
        if sx.hostname() != p["station"]:
            raise Refused(f"this host is {sx.hostname()}, not {p['station']}")
        if not sx.can_sudo():
            raise Refused("sudo -n is refused on the station")
        if not sx.store_mounted():
            raise Refused(f"the store {sx.store_root} is not mounted")
        self.home = os.path.expanduser("~")
        self.m = ds.parse_map(p["map_text"], self.home, p["map_name"])
        ds.open_remotes(self.m)
        self.db = p["db_dir"]
        if not os.path.isdir(self.db) or os.path.islink(self.db):
            raise Refused(f"the core's db-dir {self.db} is not a directory")
        self.bk = os.path.join(os.path.dirname(self.db), "core-backups", f"{self.utc}-fresh")
        if os.path.lexists(self.bk):
            raise Refused(f"{self.bk} is already there")
        unit = sx.show("system", CORE_UNIT, "LoadState", "ActiveState", "FragmentPath", "ExecStart")
        if unit.get("LoadState") != "loaded":
            raise Refused(f"{CORE_UNIT} is not loaded")
        running = sx.core_cmdlines()
        if len(running) != 1:
            raise Refused(f"{len(running)} appliance-core processes run in {CORE_UNIT}; --fresh needs exactly one")
        self.running = running[0]
        for v in argv_flag(self.running, "--station"):
            self.mask.add(v, "<previous call>")
        for fn in os.listdir(self.db):
            if fn.endswith(".id"):
                self.mask.add(fn[:-3], "<previous call>")
        argv = p["argv"]
        # how core.argv reaches the core: a unit file's ExecStart (a bare line names it) or the launcher
        argv_lines = [e for e in self.m["entries"] if e["kind"] == "bare" and e["src"] == "core.argv"]
        self.unit_file = argv_lines[0]["run"] if argv_lines else None
        self.launcher_write = None  # the launcher's new text, when core.argv adds options (launcher_core_update)
        if self.unit_file:
            if unit.get("FragmentPath") != self.unit_file:
                raise Refused(f"the map puts core.argv in {self.unit_file}, but {CORE_UNIT} is {unit.get('FragmentPath')}")
            have = unit_argv(sx, CORE_UNIT)
            self.rewrite_unit = have != argv
            self.launcher = None
            self.say(f"PLAN core.argv: the unit's ExecStart {'is rewritten' if self.rewrite_unit else 'already says it'}")
        else:
            self.rewrite_unit = False
            exe = re.search(r"path=(\S+)", unit.get("ExecStart", ""))
            if not exe:
                raise Refused(f"{CORE_UNIT} has no ExecStart")
            with open(exe.group(1), "rb") as fh:
                ltext = fh.read()
            self.launcher = launcher_vars(ltext.decode(errors="replace"))
            if not (self.launcher["L"] and self.launcher["LIB"]):
                raise Refused("the core's launcher has no L= and LIB= lines: not a launcher --fresh knows")
            # core.argv's options the running core lacks are added to the launcher's RADIO line; any other
            # difference refuses (launcher_core_update), and every guard of the launcher is kept
            new, added = launcher_core_update(ltext, self.running, argv)
            if new is not None:
                st_ = os.stat(exe.group(1))
                self.launcher_write = {"path": exe.group(1), "old": ltext, "new": new,
                                       "owner": pwd.getpwuid(st_.st_uid).pw_name, "group": grp.getgrgid(st_.st_gid).gr_name,
                                       "mode": st_.st_mode & 0o7777}
                self.say(f"PLAN launcher: core arguments updated ({', '.join('+' + f for f in added)})")
            if self.launcher["guard"]:
                lk = os.path.join(self.launcher["LIB"], "switch.lock")
                fd = os.open(lk, os.O_RDWR | os.O_CREAT, 0o644)
                try:
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    fcntl.flock(fd, fcntl.LOCK_UN)
                except OSError:
                    raise Refused(f"{lk} is held: an install's switch runs") from None
                finally:
                    os.close(fd)
            self.say(f"PLAN core.argv: the launcher builds it (identity guard {'on' if self.launcher['guard'] else 'off'}); "
                     f"the running core's line is checked against it after the start")
        # the bare lines: write what differs (bytes, owner or mode), leave what is the same
        self.writes, self.same = [], []
        for e in self.m["entries"]:
            if e["kind"] != "bare" or e["src"] == "core.argv":
                continue
            data = self.files[e["src"]]
            rem, rp = ds.on_remote(e["run"])
            if rem:  # on the remote (the Pi): compared by its hash there, read through sudo -n, never brought back
                try:
                    same = rem.sha256_root(rp) == sha_bytes(data)
                except OSError as ex:
                    raise Refused(f"{e['run']}: the remote cannot be read ({type(ex).__name__})") from None
            else:
                same = sx.read_root(e["run"]) == data
            st = ds.file_stat(e["run"])
            if same and st == (e["owner"], e["group"], e["mode"]):
                self.same.append(e)
            else:
                self.writes.append(e)
        self.clears = ds.cleared(self.m)
        # the map's package lines (chrony): installed in step 0 when missing, before anything else changes
        self.packages = [(n, sx.package_installed(n)) for n in self.m.get("packages", [])]
        for n, have in self.packages:
            self.say(f"PLAN {n}: {'present' if have else 'install it with apt-get (sudo -n), before the backup'}")
        # the key lines: settings in the station's own files (gale-rx.conf's ale-link), written where one differs
        self.keyed = []
        by_file = {}
        for k in self.m.get("keys", []):
            by_file.setdefault(k["run"], {})[k["key"]] = runtime_value(k["value"])
        for path, keys in by_file.items():
            have = sx.read_root(path)
            if have is None:
                raise Refused(f"{path} is not there: --fresh sets {', '.join(keys)} in the station's own file and "
                              f"never makes it")
            text = have.decode(errors="replace")
            if all(conf_keys(text).get(k) == v for k, v in keys.items()):
                self.say(f"PLAN keys {', '.join(keys)} in {path}: already set")
                continue
            self.keyed.append((path, with_keys(text, keys).encode(), keys))
            self.say(f"PLAN set {', '.join(keys)} in {path} (the old file kept beside it and in the backup)")
        # the remote key lines: the one allow-listed key in a remote station-only file (the Pi's PTT_LEAD_MS, Alex
        # 2026-12-01), checked now through the deploy's own route to the remote (sudo -n), edited there in step 4
        self.pi_keyed = []
        for k in self.m.get("remote_keys", []):
            rem, rp = self.ds.on_remote(k["run"])
            if rem is None:
                raise Refused(f"{k['line']}: {k['run']} is on no remote the map declares")
            try:
                got = rem.key("check", rp, k["key"])
            except self.ds.RemoteError as ex:
                raise Refused(f"{k['key']} in {k['run']} cannot be set: {ex} (the deploy writes there through "
                              f"sudo -n over ssh, and asks no one)") from None
            if got["old"] == k["value"]:
                self.say(f"PLAN {k['key']} in {k['run']}: already {k['value']}")
                continue
            self.pi_keyed.append(k)
            self.say(f"PLAN set {k['key']} in {k['run']} from {got['old']} to {k['value']}, on the remote (the old file "
                     f"kept beside it there; its hashes and the two values in the backup)")
        # the call the core will run as
        if self.launcher:
            L = self.launcher["L"]
            conf_e = next((e for e in self.m["entries"] if e["kind"] == "bare" and e["run"] == os.path.join(L, "appliance.conf")), None)
            conf = self.files[conf_e["src"]] if conf_e else sx.read_root(os.path.join(L, "appliance.conf"))
            own_path = os.path.join(L, "own_address.txt")
            own = None if own_path in self.clears else sx.read_root(own_path)
            sc = self.files.get("db-dir/station-call")
            self.write_station_call = False
            got = launcher_call(conf, own, sc)
            if got is None:
                self.write_station_call = True
                got = p["call"]
            if got != p["call"]:
                raise Refused("the launcher would start the core under another call than core.argv's --station "
                              "(appliance.conf's station or L/own_address.txt comes first)")
        self.db_files = {r[len("db-dir/"):]: d for r, d in self.files.items() if r.startswith("db-dir/")}
        for fn in self.db_files:
            if fn.endswith(".channels") and fn != f"{p['call']}.channels":
                self.warn("the bare channel plan is named for a call other than the station call; the core will not "
                          "load it (DB_DIR/<CALL>.channels)")
        self.say(f"PLAN bare files: {len(self.writes)} to write, {len(self.same)} already the same")
        for e in self.writes:
            self.say(f"PLAN write {e['run']} (from bare {e['src']}; the old one kept beside it and in the backup)")
        for e in self.mount_writes():
            unit = os.path.basename(e["run"])
            st = sx.show("system", unit, "ActiveState").get("ActiveState")
            self.say(f"PLAN {unit}: reload systemd, then " + ("remount it at the new size (systemctl reload; the "
                     "bursts in it stay)" if st == "active" else "enable and start it (the RAM outbox, before the "
                     "units that write it restart)"))
        for c in self.clears:
            self.say(f"PLAN move aside {c} (a cleared setup slot; renamed .bak-fresh-{self.utc}, a copy in the backup)")
        self.say(f"PLAN the core's db-dir: copied to {self.bk}/db-dir.copy, verified by sha256, then moved to "
                 f"{self.bk}/db-dir; a new empty db-dir {'with ' + str(len(self.db_files)) + ' bare file(s)' if self.db_files else ''}"
                 f"{' and station-call' if self.launcher and self.write_station_call else ''}")
        self.say(f"PLAN start the core under the station call; book_import {len(p['book_rows'])} row(s); "
                 f"channel_put {len(p['channels'])} row(s); settings_set {len(p.get('settings') or {})}; "
                 f"the DUMMY LOAD step; "
                 f"deploy; restart {CONTROLLER_UNIT}, then {' and '.join(KEYER_UNITS)} where loaded, then every "
                 f"other running unit of the map that runs from a file changed after its start; T2")
        # what must not change
        self.units_before = unit_marks(sx, UNTOUCHED_UNITS)
        self.state_before = state_marks(sx, GALE_KEY_STATE)
        self.pi_before = self.pi_gate()
        self.skip = [self.db, self.bk, os.path.join(sx.store_root, "lost+found")]
        t0 = time.time()
        self.store_before = measure_store(sx.store_root, self.skip)
        self.say(f"MEASURED the store outside the db-dir: {len(self.store_before)} files in {time.time() - t0:.0f} s; "
                 f"{len(self.units_before)} untouched units; gale-key state {len(self.state_before)} files; "
                 f"Pi gate {'measured' if self.pi_before != 'none' else 'not on this station'}")

    def pi_gate(self):
        rem = self.ds.REMOTES.get("pi")
        if rem is None:
            return "none"
        try:
            return (rem.stat(PI_GATE), rem.mtime(PI_GATE))
        except Exception as ex:  # an unreachable Pi is named, not guessed
            return f"unreadable: {type(ex).__name__}"

    def deploy(self, dry):
        buf = io.StringIO()
        checkouts = self.ds.open_checkouts(self.m)
        for c in payload_commits(self.p):
            if checkouts.get(c["repo"]) is not None and checkouts[c["repo"]].head != c["sha"]:
                # not moved yet: the deploy's checks read the commit it will be moved to
                checkouts[c["repo"]] = self.ds.Checkout(self.m["repos"][c["repo"]], rev=c["sha"])
        rc = self.ds.deploy(self.m, self.p["map_text"], self.p["map_name"], self.manifest, checkouts, dry, buf)
        for ln in buf.getvalue().splitlines():
            self.say(f"  deploy| {ln}")
        return rc

    # -- the changes
    def backup_setup(self, path):
        data = self.sys.read_root(path)
        if data is None:
            return
        dst = os.path.join(self.bk, "setup", path.lstrip("/"))
        os.makedirs(os.path.dirname(dst), mode=0o700, exist_ok=True)
        with open(dst, "wb") as fh:
            fh.write(data)
        os.chmod(dst, 0o600)
        if sha_file(dst) != sha_bytes(self.sys.read_root(path)):
            raise Failed(f"the backup copy of {path} does not verify; nothing else was changed")

    def wait_active(self, scope, unit, want=("active",)):
        for _ in range(UNIT_WAIT_S * 2):
            st = self.sys.show(scope, unit, "ActiveState").get("ActiveState")
            if st in want:
                return st
            self.sys.sleep(0.5)
        raise Failed(f"{unit} is {st}, not {' or '.join(want)}, after {UNIT_WAIT_S} s")

    def stale(self):
        """The map's running units (unit lines, not jobs) that run from a file changed after their start, as
        verify reads them (deploy_station.py unit_check): [(unit record, [changed file, ...])], in map order."""
        out = []
        for rem in self.ds.REMOTES.values():
            rem.cache = None  # the Pi's files and units read afresh, once
        for u in self.m.get("units", []):
            if u.get("job"):
                continue
            what, _, _, changed = self.ds.unit_check(
                u, lambda scope, unit, job: self.sys.unit_start(self.ds, scope, unit, job))
            if what == "running" and changed:
                out.append((u, [f for f, _ in changed]))
        return out

    def scanner_restart_files(self, u, files):
        """The changed files that are the scanner's build or launcher (SCANNER_BUILDS, SCANNER_LAUNCHERS), for an
        untouched unit; [] otherwise."""
        paths = SCANNER_BUILDS.get(u["unit"], ()) + SCANNER_LAUNCHERS.get(u["unit"], ())
        return [f for f in files if any(f == b or f.endswith(os.sep + b) for b in paths) or self.scanner_dropin(u, f)]

    @staticmethod
    def scanner_dropin(u, f):
        """True when f is a file of the scanner's own drop-in directory (UNIT.d/): the deploy copied it after the
        scanner started (the scan-lag drop-in, #10), and only a restart makes the scanner read it."""
        return u["unit"] in SCANNER_BUILDS and os.path.basename(os.path.dirname(f)) == u["unit"] + ".d"

    def wwv_defer_once(self, changed):
        """The one-shot file that has the scanner's next start skip its opening WWV block, written in the checkout
        its changed build or launcher came from (build/ale-scan's checkout); its path, or None when it could not be
        written."""
        for f in changed:
            for b in sum(SCANNER_BUILDS.values(), ()) + sum(SCANNER_LAUNCHERS.values(), ()):
                if f.endswith(os.sep + b):
                    path = os.path.join(f[:-len(b)], WWV_DEFER_ONCE)
                    try:
                        os.makedirs(os.path.dirname(path), exist_ok=True)
                        with open(path, "w") as fh:
                            fh.write(f"{WWV_DEFER_MINS}\n")
                    except OSError as ex:
                        self.warn(f"the scanner's one-shot WWV skip could not be written ({ex.strerror}): it may "
                                  f"start with a WWV block")
                        return None
                    return path
        return None

    def scanner_unit(self):
        """The map's scanner unit line (SCANNER_BUILDS) and the checkout its build is in: (unit record, checkout), or
        (None, None) on a station with no scanner."""
        for u in self.m.get("units", []):
            if u["unit"] in SCANNER_BUILDS and not u.get("job"):
                for f in u["files"]:
                    for b in SCANNER_BUILDS[u["unit"]]:
                        if f.endswith(os.sep + b):
                            return u, f[:-len(b)]
                return u, None
        return None, None

    def wwv_off(self):
        """WWV_OFF in the scanner's checkout: True when this run wrote it (it was not there, or said otherwise),
        False when it was there already; None on a station with no scanner. A file that cannot be written fails."""
        u, checkout = self.scanner_unit()
        if u is None:
            return None
        if checkout is None:
            raise Failed(f"{u['unit']}: its unit line names no build ({', '.join(SCANNER_BUILDS[u['unit']])}), so "
                         f"--fresh cannot find the checkout to turn WWV off in")
        path = os.path.join(checkout, WWV_OFF)
        try:
            with open(path, encoding="utf-8") as fh:
                if fh.read() == WWV_OFF_TEXT:
                    self.say(f"scanner {u['unit']}: WWV off already ({path})")
                    return False
        except OSError:
            pass
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(WWV_OFF_TEXT)
        except OSError as ex:
            raise Failed(f"WWV could not be turned off for {u['unit']}: {path}: {ex.strerror}") from None
        self.say(f"scanner {u['unit']}: WWV turned off ({path}; Alex, 2026-12-01)")
        return True

    def scan_read(self):
        """The controller's scan_status, read only: (state, plan, services, polled_at) of the first receiver with a
        scanner; state None with why in plan when it cannot be read."""
        try:
            r = self.sys.ctl({"cmd": "scan_status"})
        except (OSError, ValueError) as ex:
            return None, f"scan_status could not be read: {ex}", [], None
        for rx in r.get("receivers") or []:
            sc = rx.get("scanner") or {}
            if sc:
                return sc.get("state"), sc.get("plan"), list(sc.get("services") or rx.get("services") or []), \
                    rx.get("polled_at")
        return None, "scan_status names no receiver with a scanner", [], None

    def scanner_restarted(self, u):
        """A scanner started or restarted on purpose (8c, 8d): it and its radio source are no records breach. Its
        launcher stops sdrplay when it stops and starts it when it starts (scripts/ale_scan_gangleri.sh stop_sdrplay),
        so the scanner's restart is sdrplay's too (2026-12-01: a RECORDS BREACH on sdrplay.service after 8d)."""
        self.restarted_untouched.add(f"{u['scope']} {u['unit']}")
        self.restarted_untouched.add(f"{SCAN_SOURCE[0]} {SCAN_SOURCE[1]}")

    def ensure_scanning(self, wwv_changed):
        """Step 8d (Alex, 2026-12-01: "Make sure scanning's turned on"): the scanner's radio source running, the
        scanner running with WWV off and scanning, read back from the controller. A scanner that is not running is
        started; one whose WWV setting this run changed, or that does not read scanning, is restarted (unless 8c
        just restarted it for its build or launcher). Then scan_status must read SCAN_STATE within SCAN_WAIT_S, or
        the run fails naming the state it read."""
        u, _ = self.scanner_unit()
        if u is None:
            return
        sx, unit = self.sys, u["unit"]
        src_scope, src = SCAN_SOURCE
        if sx.show(src_scope, src, "LoadState").get("LoadState") == "loaded" \
                and sx.show(src_scope, src, "ActiveState").get("ActiveState") != "active":
            sx.systemctl(src_scope, "start", src)
            self.wait_active(src_scope, src)
            self.restarted_untouched.add(f"{src_scope} {src}")
            self.say(f"started {src} (the scanner's radio source was not running)")
        restarted = f"{u['scope']} {unit}" in self.restarted_untouched
        running = sx.show(u["scope"], unit, "ActiveState").get("ActiveState") == "active"
        verb = why = None
        if not running:
            verb, why = "start", "it was not running"
        elif wwv_changed and not restarted:
            verb, why = "restart", "WWV turned off"
        elif not restarted:
            state = self.scan_read()[0]
            if state != SCAN_STATE:
                verb, why = "restart", f"it was not scanning (state {state})"
        t0 = time.time()
        if verb:
            sx.systemctl(u["scope"], verb, unit)
            self.wait_unit(u)
            self.scanner_restarted(u)
            self.say(f"scanner {unit}: {verb}ed: {why}")
        elif not restarted:
            self.say(f"scanner {unit}: left running: already scanning")
            stale = getattr(self, "scanner_stale", {}).get(unit)
            if stale:  # 8c's files other than its build and launcher: no restart took them, so verify names them
                self.warn(f"{unit} runs from {', '.join(stale)}, changed after its start; its build and launcher did "
                          f"not change and it reads scanning, so --fresh leaves it alone, and verify names it until it is restarted")
        fresh = bool(verb) or restarted
        state = plan = None
        for _ in range(SCAN_WAIT_S):
            state, plan, svcs, polled = self.scan_read()
            newer = not fresh or (utc_unix(polled) or 0) >= int(t0)
            if state == SCAN_STATE and newer and svcs:
                self.say(f"PASS scanner {unit}: scan_status reads state {state}, plan {plan} ({', '.join(svcs)}), "
                         f"WWV off")
                return
            sx.sleep(1)
        raise Failed(f"scanner {unit}: scan_status reads state {state} ({plan}), not {SCAN_STATE}, {SCAN_WAIT_S} s "
                     f"after --fresh made sure of it")

    def restart_stale(self):
        """Step 8c: restart every stale running unit but the untouched ones, and a scanner whose build or launcher
        changed (Alex, 2026-12-01: "--fresh restarts it"; the launcher, Alex 2026-12-03); a restart that fails stops the run. Each scanner gets one line:
        restarted, or left running."""
        untouched = {u for _, u in UNTOUCHED_UNITS}
        done, scanners = [], {}
        self.scanner_stale = {}
        for u, files in self.stale():
            if u["unit"] in untouched:
                build = self.scanner_restart_files(u, files)
                if not build:
                    if u["unit"] in SCANNER_BUILDS:
                        # 8d restarts it (WWV turned off, or not scanning), or warns that it is left running: 8c says
                        # only what its build and launcher did, so no warning here goes stale (2026-12-01)
                        scanners[u["unit"]] = ("not restarted for its build or launcher: its build and launcher did "
                                               "not change")
                        self.scanner_stale[u["unit"]] = files
                        continue
                    self.warn(f"{u['unit']} runs from {', '.join(files)}, changed after its start; its build and "
                              f"launcher did not change, so --fresh leaves it alone, and verify names it until it is "
                              f"restarted")
                    continue
                once = self.wwv_defer_once(build)
                try:
                    self.sys.restart_unit(self.ds, u["scope"], u["unit"])
                except (Failed, RuntimeError, OSError) as ex:
                    if once:
                        try:
                            os.unlink(once)  # never carried to a later, ordinary start
                        except OSError:
                            pass
                    raise Failed(f"{u['unit']} did not restart: {ex}") from None
                self.wait_unit(u)
                done.append(u["unit"])
                self.scanner_restarted(u)
                if once:
                    self.say(f"scanner {u['unit']}: this start skips its opening WWV block ({WWV_DEFER_MINS} min; "
                             f"Alex, 2026-12-01: \"Skip WWV on --fresh restart\")")
                what = "build or launcher" if any(not self.scanner_dropin(u, f) for f in build) else "drop-in"
                scanners[u["unit"]] = f"restarted: its {what} changed ({', '.join(build)})"
                continue
            try:
                self.sys.restart_unit(self.ds, u["scope"], u["unit"])
            except (Failed, RuntimeError, OSError) as ex:
                raise Failed(f"{u['unit']} did not restart: {ex}") from None
            self.wait_unit(u)
            done.append(u["unit"])
            self.say(f"restarted {u['unit']} (it runs from {', '.join(files)}, changed after its start)")
        for unit in SCANNER_BUILDS:
            if any(u["unit"] == unit for u in self.m.get("units", [])):
                self.say(f"scanner {unit}: "
                         f"{scanners.get(unit, 'not restarted: its build and launcher did not change while it ran')}")
        left = [u["unit"] for u, files in self.stale()
                if u["unit"] not in untouched or self.scanner_restart_files(u, files)]
        if left:
            raise Failed(f"{', '.join(left)} still run(s) from a file changed after the restart")
        return done

    def wait_unit(self, u):
        st = None
        rem, _ = self.ds.on_remote(u["unit"])
        for _ in range(UNIT_WAIT_S * 2):
            if rem:
                rem.cache = None
            st = self.sys.unit_start(self.ds, u["scope"], u["unit"])
            if st and st[0] == "active":
                return
            self.sys.sleep(0.5)
        raise Failed(f"{u['unit']} did not restart: it is {st[0] if st else 'unreadable'}, not active, "
                     f"after {UNIT_WAIT_S} s")

    def wait_api(self, port):
        last = None
        for _ in range(API_WAIT_S):
            try:
                r = self.sys.api(port, {"cmd": "status"})
                if r.get("ok") is True:
                    return r
                last = r.get("error")
            except (OSError, ValueError) as ex:
                last = type(ex).__name__
            self.sys.sleep(1)
        raise Failed(f"the core did not answer status ok within {API_WAIT_S} s (last: {last})")

    def mount_writes(self):
        """The bare mount units this run writes (the RAM outbox's, run-greybeard-tx.mount)."""
        return [e for e in self.writes if e["run"].startswith(SYSTEM_UNIT_DIR) and e["run"].endswith(".mount")]

    def start_mounts(self, sx):
        """Step 6, right after the bare files: when a bare unit file was written, systemd reads them again; a mount
        written that is already mounted is remounted at its new options (systemctl reload: a tmpfs keeps what it
        holds), else it is enabled and started now, before anything that writes in it restarts (issue #98). It must
        then read active."""
        if any(e["run"].startswith(SYSTEM_UNIT_DIR) for e in self.writes):
            sx.systemctl("system", "daemon-reload")
        enabled = {u["unit"] for u in self.m.get("enabled", []) if u["scope"] == "system"}
        for e in self.mount_writes():
            unit = os.path.basename(e["run"])
            if sx.show("system", unit, "ActiveState").get("ActiveState") == "active":
                sx.systemctl("system", "reload", unit)
                how = "remounted at its new options"
            else:
                sx.systemctl("system", *(("enable", "--now") if unit in enabled else ("start",)), unit)
                how = "enabled and started" if unit in enabled else "started"
            if sx.show("system", unit, "ActiveState").get("ActiveState") != "active":
                raise Failed(f"{unit} does not read active after it was {how}")
            self.say(f"MOUNT {unit}: {how}, active")

    def run(self, dry):
        p, ds, sx = self.p, self.ds, self.sys
        self.prepare()
        # the commits being deployed (greybeard-ale, and the core); named `moving` so no later loop variable
        # (channels, clears) takes its name
        moving = [c for c in payload_commits(p) if c["sha"] != c["from"]]
        for c in moving:
            if c["repo"] not in self.m["repos"]:
                raise Refused(f"the map names no {c['repo']} repo to move")
            take_commit(self.m["repos"][c["repo"]], c, f"fresh-{p.get('utc', 'now')}-{c['repo']}.bundle")
            self.say(f"CHECKED the {c['repo']} checkout is clean at {c['from'][:12]}; the commit being "
                     f"deployed, {c['sha'][:12]}, is ahead of it"
                     + (" (fetched from saga's bundle: objects only)" if c.get("bundle") else "")
                     + "; it moves there just before the deploy")
        rc = self.deploy(dry=True)
        if rc != 0:
            raise Refused("the deploy's own checks refuse (its lines above); nothing was changed")
        if dry:
            t0 = time.time()
            br = store_breaches(self.store_before, sx.store_root, self.skip)
            self.say(f"PILOT the store measured again after {time.time() - t0:.0f} s: "
                     f"{'no breach' if not br else str(len(br)) + ' breach(es)'} (live writers only)")
            for b in br[:20]:
                self.say(f"  PILOT {b}")
            self.say("DRY RUN: nothing was changed")
            return 0
        busy = [u for u in ROUNDTRIP_UNITS if sx.show("system", u, "ActiveState").get("ActiveState") in BUSY_STATES]
        if busy:
            raise Refused(f"a round trip is running here ({', '.join(busy)}): --fresh changes nothing while it runs")
        # 0. the map's packages: apt-get install each one missing (chrony; Tyr, 2026-12-01, for Alex's time sync). A
        # failed install stops the run here, before the backup and with the core untouched.
        for n, have in self.packages:
            if not have:
                sx.install_package(n)
                if not sx.package_installed(n):
                    raise Failed(f"{n}: apt-get install exited 0, and dpkg does not read it installed")
            self.say(f"{n}: {'present' if have else 'installed'}")
        # 1. the backup of every setup file this run replaces or moves aside
        self.started = True
        os.makedirs(os.path.join(self.bk, "setup"), mode=0o700)
        with open(os.path.join(self.bk, "argv.nul"), "wb") as fh:
            fh.write(b"\0".join(a.encode() for a in self.running))
        for e in self.writes:
            if not ds.on_remote(e["run"])[0]:  # a remote's old file is kept beside it there (step 4)
                self.backup_setup(e["run"])
        for c in self.clears:
            self.backup_setup(c)
        for path, _, _ in self.keyed:
            self.backup_setup(path)
        if self.unit_file:
            self.backup_setup(self.unit_file)
        if self.launcher and self.launcher["guard"]:
            self.backup_setup(os.path.join(self.launcher["LIB"], "switch.run"))
        if self.launcher_write:
            self.backup_setup(self.launcher_write["path"])
        self.say(f"BACKED UP {len(self.writes) + len(self.clears) + len(self.keyed) + bool(self.unit_file) + bool(self.launcher_write)} "
                 f"setup file(s) to "
                 f"{self.bk}/setup, each verified by sha256")
        # 2. the core stops
        sx.systemctl("system", "stop", CORE_UNIT)
        self.wait_active("system", CORE_UNIT, ("inactive", "failed"))
        held = sx.holders(self.db)
        if held:
            raise Failed(f"{len(held)} process(es) still hold files in the db-dir after the core stopped; nothing was moved")
        self.say(f"STOPPED {CORE_UNIT}")
        # 3. the db-dir: copy, verify, then move; never deleted
        src = tree_sums(self.db)
        cp = os.path.join(self.bk, "db-dir.copy")
        shutil.copytree(self.db, cp, symlinks=True, copy_function=shutil.copy2)
        if tree_sums(cp) != src:
            sx.systemctl("system", "start", CORE_UNIT)
            raise Failed("the db-dir's copy does not verify by sha256; the db-dir was not moved and the old core was "
                         "started again")
        self.say(f"COPIED the db-dir: {sum(1 for v in src.values() if v[0] == 'file')} files, each verified by sha256")
        mode = os.stat(self.db).st_mode & 0o7777
        moved = os.path.join(self.bk, "db-dir")
        os.rename(self.db, moved)
        if tree_sums(moved) != src:
            raise Failed(f"the moved db-dir does not match what was copied ({moved})")
        os.mkdir(self.db)
        os.chmod(self.db, mode)
        for fn, data in sorted(self.db_files.items()):
            path = os.path.join(self.db, fn)
            with open(path, "wb") as fh:
                fh.write(data)
            os.chmod(path, 0o644 if fn == "station-call" else 0o600)
        if self.launcher and self.write_station_call and "station-call" not in self.db_files:
            with open(os.path.join(self.db, "station-call"), "w") as fh:
                fh.write(p["call"] + "\n")
        self.say(f"MOVED the db-dir into the backup; a new db-dir with {len(os.listdir(self.db))} file(s)")
        # 4. the setup files
        for e in self.writes:
            # on a remote, INSTALL_PY there keeps the old file beside it only when there is one
            bak = f"{e['run']}.bak-fresh-{self.utc}" if ds.on_remote(e["run"])[0] or os.path.lexists(e["run"]) else None
            ds.install_bytes(e["run"], self.files[e["src"]], e["owner"], e["group"], e["mode"], bak)
            self.say(f"WROTE {e['run']}")
        for c in self.clears:
            sx.move_aside(c, f"{c}.bak-fresh-{self.utc}")
            self.say(f"MOVED ASIDE {c}")
        self.start_mounts(sx)
        for path, data, keys in self.keyed:
            owner, group, fmode = ds.file_stat(path)  # the station's own file keeps its owner and mode
            ds.install_bytes(path, data, owner, group, fmode, f"{path}.bak-fresh-{self.utc}")
            got = conf_keys((sx.read_root(path) or b"").decode(errors="replace"))
            wrong = [k for k, v in keys.items() if got.get(k) != v]
            if wrong:
                raise Failed(f"{path} does not read back {', '.join(wrong)} as the map's key lines set it")
            self.say(f"SET {', '.join(keys)} in {path}, read back")
        for k in self.pi_keyed:
            rem, rp = self.ds.on_remote(k["run"])
            try:
                got = rem.key("set", rp, k["key"], k["value"], f"{rp}.bak-fresh-{self.utc}")
            except self.ds.RemoteError as ex:
                raise Failed(str(ex)) from None
            rec = dict(got, file=k["run"], key=k["key"], bak=f"{rp}.bak-fresh-{self.utc}")
            with open(os.path.join(self.bk, "setup", f"remote-key-{k['key']}.json"), "w") as fh:
                json.dump(rec, fh, sort_keys=True)
            if got["new"] != k["value"]:
                raise Failed(f"{k['run']} does not read back {k['key']} as {k['value']} ({got['new']})")
            self.say(f"SET {k['key']} = {k['value']} in {k['run']} (was {got['old']}), read back; the old file kept "
                     f"beside it there")
        if self.unit_file and self.rewrite_unit:
            text = sx.read_root(self.unit_file).decode()
            ds.install_bytes(self.unit_file, unit_with_argv(text, p["argv"]).encode(), "root", "root", 0o644,
                             f"{self.unit_file}.bak-fresh-{self.utc}")
            sx.systemctl("system", "daemon-reload")
            if unit_argv(sx, CORE_UNIT) != p["argv"]:
                raise Failed("the core's unit does not give core.argv after its rewrite")
            self.say(f"WROTE {self.unit_file} (ExecStart from core.argv) and reloaded systemd")
        if self.launcher_write:
            lw = self.launcher_write
            if sx.read_root(lw["path"]) != lw["old"]:
                raise Failed("the core's launcher changed since --fresh read it; it was not written")
            ds.install_bytes(lw["path"], lw["new"], lw["owner"], lw["group"], lw["mode"],
                             f"{lw['path']}.bak-fresh-{self.utc}")
            if sx.read_root(lw["path"]) != lw["new"]:
                raise Failed("the core's launcher does not read back as written")
            self.say(f"WROTE {lw['path']} (core arguments from core.argv; the old file kept beside it)")
        # 5. the core starts on the empty store
        lock_fd = None
        try:
            if self.launcher and self.launcher["guard"]:
                lib, L = self.launcher["LIB"], self.launcher["L"]
                lock_fd = os.open(os.path.join(lib, "switch.lock"), os.O_RDWR | os.O_CREAT, 0o644)
                fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                run_id = f"{self.utc}-fresh-{os.getpid()}"
                with open(os.path.join(lib, "switch.run"), "w") as fh:
                    fh.write(run_id + "\n")
                with open(os.path.join(L, "new-station"), "w") as fh:
                    fh.write(f"run={run_id}\n")
                self.say("PERMIT a new station's one start may make its identity (the installer's --new-station handshake)")
            sx.systemctl("system", "start", CORE_UNIT)
            self.wait_active("system", CORE_UNIT)
            self.wait_api(p["port"])
        finally:
            if lock_fd is not None:
                os.close(lock_fd)
        if self.launcher and self.launcher["guard"] and os.path.lexists(os.path.join(self.launcher["L"], "new-station")):
            raise Failed("the core's start did not take the new-station permit")
        ids = sorted(f for f in os.listdir(self.db) if f.endswith(".id"))
        if ids != [f"{p['call']}.id"] or not os.path.exists(os.path.join(self.db, f"{p['call']}.db")):
            raise Failed("the new core made no single station identity, with its .db, for the station call")
        now = sx.core_cmdlines()
        if now != [p["argv"]]:
            raise Failed("the running core's command line is not core.argv")
        self.say("STARTED the core on the empty store, under the station call; its command line is core.argv")
        # 6. the book, over the core's API
        rows = p["book_rows"]
        r = sx.api(p["port"], {"cmd": "book_import", "csv": p["book_csv"], "source": "fresh"})
        if not r.get("ok") or r.get("imported") != len(rows) or r.get("errors"):
            raise Failed(f"book_import took {r.get('imported')} of {len(rows)} row(s) "
                         f"({len(r.get('errors') or [])} error(s); ok {r.get('ok')})")
        entries = sx.api(p["port"], {"cmd": "book_list"}).get("entries") or []
        for svc, addr in rows:
            if not [e for e in entries if addr in (e.get("call"), e.get("ale")) and e.get("service") == svc]:
                raise Failed("book_list does not hold a row book_import took")
        self.say(f"BOOK {len(rows)} row(s) imported and read back: the other station's address")
        # 6b. the channel plan, through the core's own call (channel_put, core docs/api.md at ebb2e76)
        for c in p["channels"]:
            req = {"cmd": "channel_put", "name": c["name"], "service": c["service"]}
            req.update({k: c[k] for k in ("label", "ant_rx", "ant_tx") if c.get(k) not in (None, "")})
            r = sx.api(p["port"], req)
            if not r.get("ok") or r.get("result") not in ("added", "replaced", "same"):
                raise Failed(f"channel_put {c['name']} was refused: {r.get('error')}")
        plan = sx.api(p["port"], {"cmd": "channels_list"}).get("channels") or []
        held = {((x.get("name") or "").upper(), x.get("service")) for x in plan if x.get("held") is not False}
        missing = [c["name"] for c in p["channels"] if (c["name"].upper(), c["service"]) not in held]
        if missing:
            raise Failed(f"channels_list does not hold {', '.join(missing)} after channel_put")
        self.say(f"CHANNELS {len(p['channels'])} row(s) put in the core's plan (channel_put) and read back (channels_list)")
        # 7. the deploy: the manifest for this map, bare files by name only, from the commits being deployed
        for c in moving:
            move_checkout(self.m["repos"][c["repo"]], c["sha"], c["repo"])
            self.say(f"MOVED the {c['repo']} checkout {c['from'][:12]} to {c['sha'][:12]} (fast-forward)")
        if self.deploy(dry=False) != 0:
            raise Failed("the deploy failed (its lines above)")
        # 7b. the core runs the build the deploy just made: started (step 5) before the deploy built it in place
        if any(c["repo"] == CORE_REPO for c in moving) or any(mk["repo"] == CORE_REPO for mk in self.m.get("makes", [])) \
                or any(u["unit"] == CORE_UNIT for u, _ in self.stale()):
            sx.systemctl("system", "restart", CORE_UNIT)
            self.wait_active("system", CORE_UNIT)
            self.wait_api(p["port"])
            if sx.core_cmdlines() != [p["argv"]]:
                raise Failed("the running core's command line is not core.argv after its restart on the new build")
            head = git_run(self.m["repos"][CORE_REPO], "rev-parse", "HEAD")[1] if CORE_REPO in self.m["repos"] else ""
            self.say(f"RESTARTED the core on the build the deploy made ({CORE_REPO} {head[:12] or 'unread'})")
        # 8. the controller reads the replaced tables
        sx.systemctl("system", "restart", CONTROLLER_UNIT)
        self.wait_active("system", CONTROLLER_UNIT)
        self.say(f"restarted {CONTROLLER_UNIT.split('.')[0]} (services/channels replaced)")
        for _ in range(UNIT_WAIT_S):  # T2's core check reads the controller as answering
            try:
                if (sx.api(p["port"], {"cmd": "status"}).get("keying") or {}).get("controller") == "answering":
                    break
            except (OSError, ValueError):
                pass
            sx.sleep(1)
        else:
            raise Failed(f"the core does not read the controller as answering {UNIT_WAIT_S} s after its restart")
        self.say("the core reads the controller as answering")
        # 8b. gale-key and its approver, where this station has them, run the code just deployed
        keyers = [u for u in KEYER_UNITS if sx.show("system", u, "LoadState").get("LoadState") == "loaded"]
        for u in keyers:
            sx.systemctl("system", "restart", u)
            self.wait_active("system", u)
        if keyers:
            self.say(f"restarted {' and '.join(u.split('.')[0] for u in keyers)} (the deployed code; state untouched)")
            for _ in range(UNIT_WAIT_S):  # the DUMMY LOAD step goes through gale-key: wait until it answers steps
                try:
                    r = sx.api(p["port"], {"cmd": "steps"})
                    if r.get("ok") is True and isinstance((r.get("steps") or {}).get("dummy_load"), dict):
                        break
                except (OSError, ValueError):
                    pass
                sx.sleep(1)
            else:
                raise Failed(f"the core's steps has no DUMMY LOAD row {UNIT_WAIT_S} s after gale-key's restart")
        # 8c. every other running unit the map lists that runs from a file the deploy changed (verify's data); WWV off
        # first, so a scanner restarted for its build or launcher starts with it
        wwv_changed = self.wwv_off()
        self.restart_stale()
        # 8d. the scanner scanning, WWV off, read back (Alex, 2026-12-01: "Make sure scanning's turned on")
        self.ensure_scanning(wwv_changed)
        # 9. the core's keying settings (core-settings.conf), through settings_set; the core writes keying.json
        for k, val in sorted((p.get("settings") or {}).items()):
            r = sx.api(p["port"], {"cmd": "settings_set", "key": k, "value": val})
            if not r.get("ok"):
                raise Failed(f"settings_set {k} was refused: {r.get('error')}")
        if (p.get("settings") or {}).get("ptt-line"):
            kk = (sx.api(p["port"], {"cmd": "keying_settings"}).get("keying") or {}).get("ptt_line")
            if (kk or "").upper() != p["settings"]["ptt-line"].upper():
                raise Failed("the core's keying settings do not give the PTT line core-settings.conf sets")
            self.say("PTT the core's ptt-line set (settings_set) and read back (keying_settings), as gale-key's")
        # 10. the DUMMY LOAD confirmation, set as the kiosk sets it (Alex, 2026-11-30, for --fresh only): the
        # core's step_prepare and step_confirm; the controller writes it as root (gale-key's approver,
        # tools/gale_key.py approve; on a radio head, gale-rx's unit_step_act writes the Pi's gate)
        prep, done = sx.step(p["port"], DUMMY_STEP)
        if done is None or not done.get("ok"):
            why = (done or prep or {}).get("error") or (done or prep or {}).get("reason")
            raise Failed(f"the DUMMY LOAD step was refused: {why}")
        dl = ((sx.api(p["port"], {"cmd": "steps"}).get("steps") or {}).get("dummy_load") or {})
        if dl.get("ok") is not True:
            raise Failed(f"steps does not read the DUMMY LOAD as confirmed after its step: {dl.get('why')}")
        self.say(f"DUMMY LOAD confirmed through the core's step (attested {dl.get('attested')}); steps reads it ok")
        # 11. ALE ANSWER, walked as DUMMY LOAD (Alex, 2026-11-30): the core's step for each service the row
        # names and has not granted; read back from steps. Where the radio keys no ALE, the row says so.
        row = ((sx.api(p["port"], {"cmd": "steps"}).get("steps") or {}).get(ALE_STEP)) or {}
        if row.get("applies") is False:
            if any(k["key"] == ALE_LINK_KEY for k in self.m.get("keys", [])) and ALE_LINK_UNSET in (row.get("why") or ""):
                raise Failed(f"the map sets {ALE_LINK_KEY} in gale-rx.conf, and the controller still reads it unset "
                             f"after its restart: {row.get('why')}")
            self.say(f"ALE ANSWER {row.get('why') or 'not applicable'}")
            return 0
        if not row:
            raise Failed("the core's steps has no ALE ANSWER row: the controller or the core is older than the step")
        for svc in row.get("services") or []:
            if svc in (row.get("granted") or []):
                continue
            prep, done = sx.step(p["port"], ALE_STEP, service=svc)
            if done is None or not done.get("ok"):
                why = (done or prep or {}).get("error") or (done or prep or {}).get("reason")
                raise Failed(f"the ALE ANSWER step for {svc} was refused: {why}")
        row = ((sx.api(p["port"], {"cmd": "steps"}).get("steps") or {}).get(ALE_STEP)) or {}
        if row.get("ok") is not True:
            raise Failed(f"steps does not read ALE ANSWER as granted after its step: {row.get('why')}")
        self.say(f"ALE ANSWER granted through the core's step ({', '.join(row.get('granted') or [])}); steps reads it ok")
        return 0

    def check_records(self):
        """The records rule, measured: the backup against its source, the store outside the db-dir, the units
        and state left alone. Returns the breaches."""
        sx, out = self.sys, []
        bk_copy, bk_moved = os.path.join(self.bk, "db-dir.copy"), os.path.join(self.bk, "db-dir")
        if os.path.isdir(bk_copy) and os.path.isdir(bk_moved) and tree_sums(bk_copy) != tree_sums(bk_moved):
            out.append("the db-dir's copy and the moved db-dir differ")
        notes = []
        out += [f"store: {b}" for b in store_breaches(self.store_before, sx.store_root, self.skip, notes)]
        for n in notes:
            self.say(f"RECORDS note: store: {n}")
        after = unit_marks(sx, UNTOUCHED_UNITS)
        for k, v in sorted(self.units_before.items()):
            if k in self.restarted_untouched:
                continue  # a scanner (and its radio source) started or restarted on purpose (8c, 8d)
            if after.get(k) != v:
                out.append(f"{k} changed (state, main pid or start): it was to be left alone")
        # the DUMMY LOAD marker and the key log are the step's own writes (step 10); the rest of gale-key's
        # state must be as it was
        keep = {k: v for k, v in self.state_before.items()
                if os.path.basename(k) not in ("DUMMY_LOAD_CONFIRMED", "keylog.jsonl")}
        out += [f"gale-key state: {b}" for b in state_breaches(keep, state_marks(sx, GALE_KEY_STATE))]
        return out


def station_main(stream, out=sys.stdout, ds=None, sysx=None, manifest=None):
    """The station side: the payload is one JSON line on stream. Exit as the module docstring says."""
    if ds is None:
        ds = sys.modules["deploy_station"]
    p = json.loads(stream.readline())
    st = Station(p, ds, sysx, out, manifest)
    rc = 0
    try:
        try:
            rc = st.run(p.get("dry", False))
        except OSError as ex:
            if st.started:
                raise
            raise Refused(f"{type(ex).__name__}: {ex}") from None
    except Refused as ex:
        st.say(f"REFUSED {ex}")
        st.say("fresh: refused; nothing was changed")
        return 2
    except (Failed, OSError, RuntimeError) as ex:
        st.say(f"FAILED {type(ex).__name__ if not isinstance(ex, Failed) else 'step'}: {ex}")
        st.say(f"fresh: stopped; nothing was undone or deleted; the backup is {getattr(st, 'bk', 'not made')}")
        rc = 1
    if st.started:
        br = st.check_records()
        for b in br:
            st.say(f"RECORDS BREACH {b}")
        st.say(f"RECORDS {'held' if not br else 'BREACHED'}: the db-dir copy verified before the move, nothing "
               f"deleted, the store outside the db-dir, the scanners (but one restarted because its build or launcher "
               f"changed) and gale-key's state (but the DUMMY LOAD marker its step writes) {'unchanged' if not br else 'see above'}")
        if br and rc == 0:   # the station records are the one protected thing: a breach fails the run
            st.say(f"FAILED records: {len(br)} breach(es) of the station records during the run (RECORDS BREACH "
                   f"above); nothing was undone or deleted; the backup is {getattr(st, 'bk', 'not made')}")
            rc = 1
        try:
            with open(os.path.join(st.bk, "fresh.log"), "w") as fh:
                fh.write("\n".join(st.lines) + "\n")
        except OSError:
            pass
    for w in st.warnings:
        print(f"SUMMARY WARNING {w}", file=out)
    return rc


# BOOT: the station runs `python3 -I -c BOOT`; stdin is deploy_station.py and this file, each after its
# length, then the payload line.
BOOT = ("import io,sys,types\nf=sys.stdin.buffer\n"
        "def m(name):\n"
        " n=int(f.readline());s=f.read(n);assert len(s)==n,name+': arrived short'\n"
        " mod=types.ModuleType(name);mod.__file__=name+'.py';sys.modules[name]=mod\n"
        " exec(compile(s,name+'.py','exec'),mod.__dict__);return mod\n"
        "m('deploy_station');fs=m('fresh_station')\n"
        "sys.exit(fs.station_main(io.TextIOWrapper(f)))\n")


# ---- saga ------------------------------------------------------------------------------------

def roundtrip_busy(text):
    """The round-trip units `systemctl is-active` reads as running, from its output (one state per line, in
    ROUNDTRIP_UNITS' order)."""
    states = text.split()
    return [u for u, st in zip(ROUNDTRIP_UNITS, states) if st in BUSY_STATES]


def checkout_head(m, repo_name, host):
    """The station's checkout of repo_name at its HEAD commit, read over ssh ("" when it cannot be read)."""
    co = m["repos"][repo_name]
    rel = os.path.relpath(co, "/nonexistent-home")
    where = ('"$HOME"/' + shlex.quote(rel)) if not rel.startswith("..") else shlex.quote(co)
    rc_, txt = ssh_out(host, f"git -C {where} rev-parse --verify HEAD^{{commit}}")
    return txt.strip() if rc_ == 0 else ""


def ssh_out(host, command):
    r = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", host, command],
                       capture_output=True, text=True, stdin=subprocess.DEVNULL)
    return r.returncode, r.stdout + r.stderr


def git_blob(repo_path):
    def blob(_repo, src):
        r = subprocess.run(["git", "-C", repo_path, "show", f"HEAD:{src}"], capture_output=True)
        return r.stdout if r.returncode == 0 else None
    return blob


class Log:
    def __init__(self, path, mask):
        self.path, self.mask = path, mask
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self.fh = open(path, "a")

    def __call__(self, s):
        s = self.mask(s)
        print(s, flush=True)
        self.fh.write(s + "\n")
        self.fh.flush()


def payload(station, v, sets, m_text, map_name, dry, utc, pairs):
    files = sets[station]
    keep = {r: base64.b64encode(d).decode() for r, d in files.items()
            if not r.endswith(NOTE_SUFFIXES) and r not in ("book.csv", "core-channels.csv", "core-settings.conf")}
    return {"station": station, "dry": dry, "utc": utc, "call": v["call"], "argv": v["argv"], "db_dir": v["db_dir"],
            "port": v["port"], "files": keep, "book_csv": files["book.csv"].decode(),
            "book_rows": v["book_rows"], "channels": v["channels"], "settings": v["settings"], "map_text": m_text, "map_name": map_name, "mask": pairs}


def run(station, source, dry, ssh_host=None, repo=REPO, t2=None, out_dir=None, core_saga=None):
    utc = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_dir = out_dir or os.path.join(repo, "local", "fresh")
    logpath = os.path.join(out_dir, f"{station}-{utc}{'-dry' if dry else ''}.log")
    mask = Mask()
    log = Log(logpath, mask)
    sys.path.insert(0, os.path.join(repo, "tools"))
    import deploy_station as ds
    map_name = f"deploy/stations/{station}.map"
    try:
        with open(os.path.join(repo, map_name)) as fh:
            m_text = fh.read()
        m = ds.parse_map(m_text, "/nonexistent-home", map_name)
        log(f"fresh {station}: bare files from {source if source != DEFAULT_BARE else 'the master on saga'}"
            f"{' (dry run)' if dry else ''}; log {logpath}")
        sets = add_peer_files(read_bare(source))
        for v, role in mask_pairs(sets, station):
            mask.add(v, role)
        v = validate(station, m, sets, git_blob(repo))
        env = t2_env(sets)
    except (Refused, ds.MapError, OSError, ValueError) as ex:
        log(f"REFUSED {ex}")
        log(f"fresh {station}: refused on saga; nothing was sent or changed; exit 2")
        return 2, logpath
    # no round trip runs on either station: --fresh stops a core and restarts the controller
    for st in STATIONS:
        rc_, txt = ssh_out(st, "systemctl is-active " + " ".join(ROUNDTRIP_UNITS) + "; true")
        if rc_ != 0:
            log(f"REFUSED cannot ask {st} whether a round trip runs: {txt.strip()[-200:]}")
            log(f"fresh {station}: refused on saga; nothing was sent or changed; exit 2")
            return 2, logpath
        busy = roundtrip_busy(txt)
        if busy:
            log(f"REFUSED a round trip is running on {st} ({', '.join(busy)}): --fresh changes nothing while it runs")
            log(f"fresh {station}: refused on saga; nothing was sent or changed; exit 2")
            return 2, logpath
    log("CHECKED no round trip runs on either station")
    # the commits being deployed: this checkout's HEAD, the core at saga's CORE_BRANCH (what is merged), and the
    # 857Draws unit's scripts at the same head; each station checkout is moved to its commit from a bundle
    commits = []
    try:
        if DEPLOY_REPO not in m["repos"]:
            raise Refused(f"{map_name} names no {DEPLOY_REPO} repo")
        station_head = checkout_head(m, DEPLOY_REPO, ssh_host or station)
        sha, bundle = deploy_commit(repo, station_head, map_name)
        log(f"CHECKED the commit being deployed is {sha[:12]}; {station}'s {DEPLOY_REPO} checkout is at "
            f"{station_head[:12]}" + ("" if bundle is None else f"; a bundle of {len(bundle)} bytes carries it there"))
        commits.append({"repo": DEPLOY_REPO, "sha": sha, "from": station_head, "ref": "HEAD",
                        "bundle": None if bundle is None else base64.b64encode(bundle).decode()})
        if CORE_REPO in m["repos"]:
            core_head = checkout_head(m, CORE_REPO, ssh_host or station)
            csha, cbundle, cref = core_commit(core_saga or CORE_SAGA, core_head)
            log(f"CHECKED the core being deployed is saga's {CORE_BRANCH}, {csha[:12]}; {station}'s {CORE_REPO} "
                f"checkout is at {core_head[:12]}"
                + ("" if cbundle is None else f"; a bundle of {len(cbundle)} bytes carries it there"))
            commits.append({"repo": CORE_REPO, "sha": csha, "from": core_head, "ref": cref,
                            "bundle": None if cbundle is None else base64.b64encode(cbundle).decode()})
        if DRAWS_REPO in m["repos"]:
            draws_head = checkout_head(m, DRAWS_REPO, ssh_host or station)
            dsha, dbundle, dref = core_commit(core_saga or CORE_SAGA, draws_head, repo=DRAWS_REPO)
            log(f"CHECKED the 857Draws unit's scripts being deployed are saga's {CORE_BRANCH}, {dsha[:12]}; {station}'s "
                f"{DRAWS_REPO} checkout is at {draws_head[:12]}"
                + ("" if dbundle is None else f"; a bundle of {len(dbundle)} bytes carries it there"))
            commits.append({"repo": DRAWS_REPO, "sha": dsha, "from": draws_head, "ref": dref,
                            "bundle": None if dbundle is None else base64.b64encode(dbundle).decode()})
    except Refused as ex:
        log(f"REFUSED {ex}")
        log(f"fresh {station}: refused on saga; nothing was sent or changed; exit 2")
        return 2, logpath
    for n in v["notes"]:
        log(f"NOTE {n} is a note, not installed")
    log(f"VALID {len(sets[station])} bare file(s); the station call is every worked service's address; "
        f"the book names the other station's address")
    p = payload(station, v, sets, m_text, map_name, dry, utc, mask.pairs)
    p["commits"] = commits
    helper = open(os.path.join(repo, "tools", "deploy_station.py"), "rb").read()
    me = open(os.path.join(repo, "tools", "fresh_station.py"), "rb").read()
    stream = (b"%d\n" % len(helper) + helper + b"%d\n" % len(me) + me + json.dumps(p).encode() + b"\n")
    argv = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", ssh_host or station, "python3 -I -c " + shlex.quote(BOOT)]
    proc = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    proc.stdin.write(stream)
    proc.stdin.close()
    for ln in proc.stdout:
        log(f"[{station}] {ln.decode(errors='replace').rstrip()}")
    rc = proc.wait()
    if rc not in (0, 1, 2):
        log(f"FAILED the station side ended with exit {rc}")
        rc = 1
    if rc != 0 or dry:
        log(f"fresh {station}: {'dry run done' if dry and rc == 0 else 'FAIL'}; T2 {'not run (dry run)' if dry else 'not run'}; exit {rc}")
        return rc, logpath
    # T2 on this station alone (Alex, 2026-11-30: "The T2 after --fresh on one station must check only that
    # station"), from here, with the run's addresses in this process's environment only
    t2dir = os.path.join(out_dir, f"{station}-{utc}-t2")
    rc = run_t2(log, env, t2dir, station, repo, t2, sets=sets)
    log(f"fresh {station}: {'PASS' if rc == 0 else 'FAIL'}; T2 on {station} exit {rc} ({os.path.join(t2dir, 'last.txt')}); "
        f"exit {rc}")
    return rc, logpath


def run_t2(log, env, t2dir, station=None, repo=REPO, t2=None, sets=None):
    """agent_walk.py t2 into t2dir: on station alone, or on both stations (None), then, with sets, T2's 5066 node
    address check from the bare files (s5066_t2). Its exit code: 1 when that check fails and agent_walk passed."""
    t2argv = t2 or [sys.executable, "-I", os.path.join(repo, "tools", "agent_walk.py"), "t2", "--summary-dir", t2dir]
    if station is not None:
        t2argv = t2argv + ["--station", station]
    r = subprocess.run(t2argv, capture_output=True, text=True, env=dict(os.environ, **env), stdin=subprocess.DEVNULL)
    for ln in (r.stdout + r.stderr).splitlines():
        log(f"[T2] {ln}")
    rc = r.returncode
    if sets is not None:
        fails = s5066_t2(sets, STATIONS if station is None else (station,))
        for ln in fails:
            log(f"[T2] {ln}")
        if not fails:
            log("[T2] PASS 5066 node addresses: one in each service that runs ARQ, and no two the same (bare files on saga)")
        elif rc == 0:
            rc = 1
    return rc


def both_t2(source, repo=REPO, t2=None, out_dir=None):
    """T2 on both stations, once both are fresh and before T3 (scripts/test-menu.sh choice 6): the addresses from the
    bare files, as each --fresh reads them. Changes nothing. (exit code, log path)."""
    utc = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_dir = out_dir or os.path.join(repo, "local", "fresh")
    logpath = os.path.join(out_dir, f"both-{utc}.log")
    mask = Mask()
    log = Log(logpath, mask)
    try:
        log(f"T2 on both stations: addresses from {source if source != DEFAULT_BARE else 'the master on saga'}; "
            f"log {logpath}")
        sets = add_peer_files(read_bare(source))
        for st in STATIONS:
            for v, role in mask_pairs(sets, st):
                mask.add(v, role)
        env = t2_env(sets)
    except (Refused, OSError, ValueError) as ex:
        log(f"REFUSED {ex}")
        log("T2 on both stations: refused on saga; nothing was run; exit 2")
        return 2, logpath
    t2dir = os.path.join(out_dir, f"both-{utc}-t2")
    rc = run_t2(log, env, t2dir, None, repo, t2, sets=sets)
    log(f"T2 on both stations: {'PASS' if rc == 0 else 'FAIL'}; exit {rc} ({os.path.join(t2dir, 'last.txt')})")
    return rc, logpath


def main(argv=None):
    ap = argparse.ArgumentParser(prog="fresh_station.py")
    ap.add_argument("action", choices=("run", "t2"))
    ap.add_argument("--host", choices=STATIONS)
    ap.add_argument("--bare-from", default=DEFAULT_BARE)
    ap.add_argument("--ssh", help="the ssh host (default: the station's name)")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    if a.action == "t2":
        if a.host or a.ssh or a.dry_run:
            ap.error("t2 checks both stations: no --host, --ssh or --dry-run")
        rc, _ = both_t2(a.bare_from)
        return rc
    if not a.host:
        ap.error("run needs --host")
    rc, _ = run(a.host, a.bare_from, a.dry_run, ssh_host=a.ssh)
    return rc


if __name__ == "__main__":
    sys.exit(main())
