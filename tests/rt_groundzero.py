#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""T1's Ground Zero case (issue #125, Alex 2026-12-04), on the controller stand (tests/rt_stand.py, groundzero=True: each
station's call is its address in the MARS test service AMARS, whose table has encryption on; ARS is the public service).
tools/agent_walk.py t1 --groundzero runs it as one phase (run_groundzero_phase).

The walk itself is tests/gz_common.py (shared with the live leg). This module is the stand's side of it: the station as
a Node (its core's line API, the operator's y on one held connection) and the Hooks that handle the keys:

  save      at the start, each station's core is stopped, its key files copied aside with a sha256 manifest, and started;
  level0    the member's core stopped, its station keys, key tapes and cipher folder moved away (kept in the save), and the
            core started: it makes new station keys, as a box from the can does (docs/crypto.md);
  restore   a station's core stopped, what the walk made moved into the run's archive (never deleted), its saved files
            copied back, the core started, and the controller's link to it up again.

The four legs run in order: station A keymaster and B the member by air, the same by stick, then the roles swapped (B
keymaster, A the member), by air and by stick. Each leg ends with both stations on their own keys, checked by fingerprint.
The exit code is the only gate.

  python3 -I tests/rt_groundzero.py --core BIN --modem-bin DIR     one run on a stand of its own, for debugging
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time

import gz_common as gz
import rt_stand

PUBLIC = rt_stand.THIRD        # ARS: the public service, amateur, no key
MARS = rt_stand.SECOND         # AMARS: encryption on
LEGS = (("air", 0, 1), ("stick", 0, 1), ("air", 1, 0), ("stick", 1, 0))   # route, keymaster's index, member's index


class StandNode(gz.Node):
    def __init__(self, x):
        self.x = x
        self.name = f"{x.k.upper()} ({x.call})"
        self.call_sign = x.call

    def call(self, **req):
        return self.x.api(**req)

    def y(self, msg_id):
        line = rt_stand.Line(self.x.s["api"])
        try:
            prep = line(cmd="key_prepare", msg_id=msg_id)
            if not prep.get("ok"):
                return prep
            time.sleep(0.7)     # the core refuses a y sooner than 0.5 s after the question
            return line(cmd="key_confirm", prepare_id=prep["prepare_id"], confirm="Y")
        finally:
            line.close()

    def address(self, service):
        return rt_stand.address(self.x.s, service)

    def work(self, service):
        import rt_services
        why = rt_services.set_services(self.x, (service,))
        if why:
            raise gz.GzFail(f"{self.name}: services worked {service}: {why}")
        gz.wait_for(lambda: rt_services.parked_in(self.x, service), 90, f"{self.name} parked on {service}'s park channel")


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


class StandHooks(gz.Hooks):
    def __init__(self, stand, workdir):
        self.stand, self.workdir = stand, workdir
        self.saved = {}              # station key -> {"dir": saved copy, "fingerprint": fp, "manifest": {name: sha256}}
        self.archived = 0

    # ---- the station's own files: the core's database directory, STATION.* (core main.cpp) ----------------------------
    @staticmethod
    def _own(x):
        d = x.p("db")
        return sorted(n for n in os.listdir(d) if n == x.call or n.startswith(x.call + "."))

    def _stop(self, x):
        subprocess.run(["systemctl", "--user", "stop", self.stand.units.name(x.kind("core"))], capture_output=True, timeout=60)

    def _start(self, x):
        x.start("core")
        x.ready("core")
        for sv in x.s["services"]:     # the controller is back on the core: each service's SIS served to it
            x.wait(lambda x=x, sv=sv: sv in ((x.ctl({"cmd": "status"}).get("sis") or {}).get("sockets") or []),
                   f"{sv} SIS served to the core again")

    def _copy(self, x, names, dest):
        os.makedirs(dest, exist_ok=True)
        man = {}
        for n in names:
            src = x.p("db", n)
            if os.path.isdir(src):
                shutil.copytree(src, os.path.join(dest, n), dirs_exist_ok=True)
            else:
                shutil.copy2(src, os.path.join(dest, n))
                man[n] = sha256(src)
        return man

    def save(self, node):
        x = node.x
        fp = gz.fingerprint(node)
        self._stop(x)
        dest = os.path.join(self.workdir, "saved", x.k)
        man = self._copy(x, self._own(x), dest)
        self._start(x)
        if gz.fingerprint(node) != fp:
            raise gz.GzFail(f"{node.name}: its fingerprint changed over a restart")
        self.saved[x.k] = {"dir": dest, "fingerprint": fp, "manifest": man}
        return man

    def own_fingerprint(self, node):
        return self.saved[node.x.k]["fingerprint"]

    def stick_dir(self):
        return os.path.join(self.workdir, "stick")

    def _archive(self, x, names):
        self.archived += 1
        dest = os.path.join(self.workdir, "archive", f"{x.k}-{self.archived}")
        os.makedirs(dest, exist_ok=True)
        for n in names:
            shutil.move(x.p("db", n), os.path.join(dest, n))

    def level0(self, node):
        x = node.x
        s = self.saved[x.k]
        self._stop(x)
        # The walk's own copy of the station keys is archived, not deleted; the saved copy stays where it is.
        away = [n for n in self._own(x) if n.endswith((".id", ".keys", ".cipher"))]
        if not any(n.endswith(".id") for n in away):
            raise gz.GzFail(f"{node.name}: no station key file ({self._own(x)})")
        self._archive(x, away)
        self._start(x)

    def restore(self, node):
        x = node.x
        s = self.saved[x.k]
        self._stop(x)
        self._archive(x, self._own(x))
        for n in os.listdir(s["dir"]):
            src = os.path.join(s["dir"], n)
            if os.path.isdir(src):
                shutil.copytree(src, x.p("db", n))
            else:
                shutil.copy2(src, x.p("db", n))
        for n, want in s["manifest"].items():
            if sha256(x.p("db", n)) != want:
                raise gz.GzFail(f"{node.name}: {n} differs from its saved copy")
        self._start(x)


def run_case(stand, workdir, out=print):
    """The four legs on a stand that is up. Returns (steps, ok): steps are (label, ok, seconds, evidence)."""
    os.makedirs(workdir, exist_ok=True)
    nodes = [StandNode(x) for x in stand.st]
    hooks = StandHooks(stand, workdir)
    rec = gz.Rec(out)
    try:
        def saving():
            return [f"{n.name}: {len(hooks.save(n))} files saved, fingerprint {hooks.own_fingerprint(n)}" for n in nodes]
        rec.step("each station's own keys saved first", saving)
        for route, ik, im in LEGS:
            gz.run_leg(rec, route, nodes[ik], nodes[im], hooks, PUBLIC, MARS)
    except gz.GzFail:
        # A failed leg leaves a station on walk keys: put both back so nothing is left on the walk's.
        for n in nodes:
            try:
                if n.x.k in hooks.saved:
                    hooks.restore(n)
            except Exception as e:      # noqa: BLE001 - reported, the walk already failed
                rec.steps.append((f"put {n.name}'s own keys back after a failure", False, 0, [str(e)]))
    return rec.steps, all(s[1] for s in rec.steps) and bool(rec.steps)


def main(argv):
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--core", required=True)
    ap.add_argument("--modem-bin", required=True)
    ap.add_argument("--web-root", default=os.path.join(rt_stand.REPO, "apps", "gale-web", "dist"))
    ap.add_argument("--keep", action="store_true")
    a = ap.parse_args(argv)
    stand = rt_stand.Stand(a.core, a.modem_bin, a.web_root, arq_audio=False, groundzero=True)
    try:
        stand.up()
        steps, ok = run_case(stand, os.path.join(stand.root, "gz"))
    finally:
        stand.close()
    print("PASS" if ok else "FAIL")
    for label, good, secs, ev in steps:
        print(f"{'PASS' if good else 'FAIL'} {label} ({secs:.0f} s)")
        for e in ev:
            print(f"    {e}")
    if ok and not a.keep:
        stand.remove()
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
