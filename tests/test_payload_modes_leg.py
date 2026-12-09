#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""tools/payload_modes_leg.py: choice 6's payload mode step, its refusals, its verdicts and its clean-up, against
stand-in cores and a stand-in walk (the walk itself, e2e-roundtrip/payload-air.ts, has its logic tests in
payload-air.spec.ts).

  python3 -I tests/test_payload_modes_leg.py

The service is the one the tables opt in for Step 0, never one the code names: none opted in, more than one, or the
two stations opting in different ones keys nothing; a table with no payload mode keys nothing; both directions run in
turn; a mode that fails fails the step; and a walk's message left waiting to go is cancelled through the kiosk, never
another message.
"""
import json
import os
import re
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import payload_modes_leg as pl  # noqa: E402
import services  # noqa: E402

MODES = ["600S", "75S", "75L", "1200S"]
SVC = "svc-a"      # a made-up service: the leg takes whatever the tables opt in


def step0(service=SVC, modes=MODES):
    return {"ok": True, "service": service, "payload_modes": list(modes)}


class Core:
    """A stand-in core: idle status, services_list, and a queue."""

    def __init__(self, station, modes=MODES, queue=None):
        self.station, self.modes, self.queue = station, modes, list(queue or [])

    def api(self, req):
        cmd = req["cmd"]
        if cmd == "status":
            return {"ok": True, "keying": {}}
        if cmd == "services_list":
            return {"ok": True, "services": [{"service": SVC, "payload_modes": self.modes}, {"service": "svc-b"}]}
        if cmd == "queue":
            return {"ok": True, "messages": self.queue}
        raise AssertionError(req)


def walk_ok(sender, receiver, service=SVC):
    return {"ok": True, "steps": [{"name": f"{sender} to {receiver} in {m}", "mode": m, "ok": True, "note": "decoded"}
                                  for m in MODES]}, 0, "log"


class Leg(unittest.TestCase):
    def setUp(self):
        self.ios = {st: Core(st) for st in pl.PAIR}
        self.lines, self.calls, self.cancelled = [], [], []

    def cancel(self, io, ids, why, out):
        self.cancelled.append((io.station, list(ids)))
        return 0

    def run_(self, spec, reports=None):
        def recorded(sender, receiver, service):
            self.calls.append((sender, receiver, service))
            return spec(sender, receiver)
        reports = reports or {st: step0() for st in pl.PAIR}
        rc = pl.run(self.ios, reports, recorded, out=self.lines.append, cancel=self.cancel)
        return rc, "\n".join(self.lines)

    def test_both_directions_in_every_mode_pass(self):
        rc, out = self.run_(walk_ok)
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.calls, [("gangleri", "har", SVC), ("har", "gangleri", SVC)])
        self.assertIn(f"gangleri: {SVC} payload modes: 600S, 75S, 75L, 1200S", out)
        self.assertIn("PASS har to gangleri in 1200S: decoded", out)
        self.assertEqual(self.cancelled, [("gangleri", []), ("har", [])])

    def refused(self, reports=None):
        with self.assertRaises(pl.Refused) as c:
            self.run_(walk_ok, reports)
        self.assertEqual(self.calls, [])
        return str(c.exception)

    def test_the_service_is_the_tables_step0_service(self):
        # the stand-in core lists no payload mode for svc-b, so the tables' choice is what was asked of it
        self.assertIn("lists no payload mode for svc-b", self.refused({st: step0("svc-b") for st in pl.PAIR}))
        self.ios = {st: Core(st) for st in pl.PAIR}
        for io in self.ios.values():
            io.api = lambda req, f=io.api: ({"ok": True, "services": [{"service": "svc-b", "payload_modes": MODES}]}
                                            if req["cmd"] == "services_list" else f(req))
        rc, out = self.run_(walk_ok, {st: step0("svc-b") for st in pl.PAIR})
        self.assertEqual(rc, 0, out)
        self.assertEqual({c[2] for c in self.calls}, {"svc-b"})

    def test_no_service_or_more_than_one_opted_in_keys_nothing(self):
        why = "Step 0 requires exactly one service table with keying.step0_bench enabled"
        self.assertIn(f"har: {why}", self.refused({"gangleri": step0(), "har": {"ok": False, "why": why}}))
        self.assertIn("gangleri: no Step 0 service read", self.refused({"har": step0()}))

    def test_two_stations_opting_in_different_services_key_nothing(self):
        self.assertIn("different services", self.refused({"gangleri": step0(), "har": step0("svc-b")}))

    def test_a_table_with_no_payload_mode_keys_nothing(self):
        self.assertIn("har: its Step 0 service's table lists no payload mode",
                      self.refused({"gangleri": step0(), "har": step0(modes=[])}))
        self.ios["har"] = Core("har", modes=[])
        self.assertIn(f"har: its core's services_list lists no payload mode for {SVC}", self.refused())

    def test_a_mode_that_fails_fails_the_step_and_both_directions_still_run(self):
        def spec(sender, receiver):
            if sender == "gangleri":
                return {"ok": False, "steps": [
                    {"name": "gangleri to har in 600S", "ok": True, "note": "decoded"},
                    {"name": "gangleri to har in 75S", "ok": False, "error": "har: the 75S decode's content check failed"},
                ]}, 1, "log"
            return walk_ok(sender, receiver)
        rc, out = self.run_(spec)
        self.assertEqual(rc, 1, out)
        self.assertIn("FAIL gangleri to har in 75S: har: the 75S decode's content check failed", out)
        self.assertEqual(len(self.calls), 2)

    def test_no_result_and_a_bad_exit_fail(self):
        rc, out = self.run_(lambda s, r: (None, None, "log"))
        self.assertEqual(rc, 1, out)
        self.assertIn("it did not end in time", out)
        self.lines.clear()
        rc, out = self.run_(lambda s, r: (walk_ok(s, r)[0], 1, "log"))
        self.assertEqual(rc, 1, out)
        self.assertIn("every mode passed, and the walk exited 1", out)

    def test_only_this_walk_s_messages_left_waiting_are_cancelled(self):
        old = {"id": "QQ9AAA-1", "direction": "out", "state": "written", "body": f"{pl.MARK}600S 1"}
        other = {"id": "QQ9AAA-2", "direction": "out", "state": "queued", "body": "SOMETHING ELSE"}
        self.ios["gangleri"] = Core("gangleri", queue=[old, other])

        def spec(sender, receiver):
            if sender == "gangleri":
                self.ios["gangleri"].queue.append({"id": "QQ9AAA-3", "direction": "out", "state": "queued",
                                                   "body": f"{pl.MARK}75S 2"})
                self.ios["gangleri"].queue.append({"id": "QQ9AAA-4", "direction": "out", "state": "sent",
                                                   "body": f"{pl.MARK}600S 1"})
            return walk_ok(sender, receiver)
        rc, out = self.run_(spec)
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.cancelled[0], ("gangleri", ["QQ9AAA-3"]))

    def test_the_mark_is_the_walk_s_body(self):
        with open(os.path.join(ROOT, "apps", "gale-web", "e2e-roundtrip", "payload-air.ts"), encoding="utf-8") as f:
            src = f.read()
        m = re.search(r"export const MARK = '([^']*)';", src)
        self.assertIsNotNone(m, "payload-air.ts MARK not found")
        self.assertEqual(m.group(1), pl.MARK)
        self.assertRegex(src, r"export const body = \(mode: string, n: number, tag: string\): string => `\$\{MARK\}\$\{mode\}")

    def test_step_lines(self):
        self.assertEqual([pl.step_line(n) for n in (0, 1, 2, 3)],
                         ["exit 0", "exit 1", "refused (exit 2)", "driver error (exit 3)"])


class Step0Side(unittest.TestCase):
    """The station side reads the tables' Step 0 service with tools/services.py step0_service."""

    def setUp(self):
        os.makedirs(os.environ.get("TMPDIR") or ".", exist_ok=True)
        self.d = tempfile.mkdtemp(prefix="payload-step0-")
        self.addCleanup(shutil.rmtree, self.d)
        shipped = os.path.join(ROOT, "plans", "services")
        self.files = []
        for name in sorted(os.listdir(shipped)):
            if name.endswith(".json"):
                shutil.copyfile(os.path.join(shipped, name), os.path.join(self.d, name))
                os.chmod(os.path.join(self.d, name), 0o644)
                self.files.append(name)

    def side(self):
        return pl.step0_side(lambda: services.step0_service(self.d, os.getuid()))

    def table(self, name):
        with open(os.path.join(self.d, name)) as f:
            return json.load(f)

    def put(self, name, t):
        with open(os.path.join(self.d, name), "w") as f:
            json.dump(t, f)

    def opted(self):
        return [n for n in self.files if self.table(n)["keying"].get("step0_bench") is True]

    def test_the_shipped_tables_opt_in_one_service_with_payload_modes(self):
        [name] = self.opted()
        r = self.side()
        t = self.table(name)
        self.assertEqual(r, {"ok": True, "service": t["service"], "payload_modes": t["radio"]["payload_modes"]})
        self.assertTrue(r["payload_modes"])

    def test_none_opted_in_is_refused(self):
        [name] = self.opted()
        t = self.table(name)
        t["keying"].pop("step0_bench")
        self.put(name, t)
        r = self.side()
        self.assertFalse(r["ok"])
        self.assertIn("exactly one", r["why"])

    def test_two_opted_in_is_refused(self):
        [name] = self.opted()
        t = self.table(name)
        t["service"] = "svc-b"   # a second table, the first's copy under another service, also opted in
        self.put("svc-b.json", t)
        os.chmod(os.path.join(self.d, "svc-b.json"), 0o644)
        self.assertEqual(services.load_all(self.d, owner_uid=os.getuid(), quiet=True).keys(), {t["service"],
                         self.table(name)["service"]})
        r = self.side()
        self.assertFalse(r["ok"])
        self.assertIn("exactly one", r["why"])


if __name__ == "__main__":
    unittest.main()
