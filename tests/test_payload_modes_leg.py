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
from collections import deque
from types import SimpleNamespace
from unittest.mock import patch

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import payload_modes_leg as pl  # noqa: E402
import services  # noqa: E402
import gale_tx  # noqa: E402
import gale_rx  # noqa: E402

MODES = ["600S", "75S", "75L", "1200S"]
SVC = "svc-a"      # a made-up service: the leg takes whatever the tables opt in


def step0(service=SVC, modes=MODES):
    return {"ok": True, "service": service, "payload_modes": list(modes)}


class Core:
    """A stand-in core: idle status, services_list, and a queue."""

    def __init__(self, station, modes=MODES, queue=None):
        self.controller = "answering"
        self.station, self.modes, self.queue = station, modes, list(queue or [])

    def api(self, req):
        cmd = req["cmd"]
        if cmd == "status":
            return {"ok": True, "keying": {"controller": self.controller}}
        if cmd == "services_list":
            return {"ok": True, "services": [{"service": SVC, "payload_modes": self.modes}, {"service": "svc-b"}]}
        if cmd == "queue":
            return {"ok": True, "messages": self.queue}
        raise AssertionError(req)


def walk_ok(sender, receiver, service=SVC, modes=MODES):
    return {"ok": True, "steps": [{"name": f"{sender} to {receiver} in {m}", "mode": m, "ok": True, "note": "decoded"}
                                  for m in modes]}, 0, "log"


class FakeWatch:
    """link_quality.Watch without a station: judge() answers what the test set, and records what it was asked."""
    answer = None
    asked = []

    def __init__(self, sender, receiver):
        self.sender, self.receiver = sender, receiver

    def begin(self):
        return self

    def judge(self, what, expected=1, **kw):
        FakeWatch.asked.append((self.sender, self.receiver, what, expected))
        return FakeWatch.answer and FakeWatch.answer.format(pair=f"{self.sender} to {self.receiver}")


class Leg(unittest.TestCase):
    def setUp(self):
        self.ios = {st: Core(st) for st in pl.PAIR}
        self.lines, self.calls, self.cancelled = [], [], []

    def cancel(self, io, ids, why, out):
        self.cancelled.append((io.station, list(ids)))
        return 0

    def run_(self, spec, reports=None, watch=None):
        def recorded(sender, receiver, service, modes):
            self.selected = modes
            self.calls.append((sender, receiver, service))
            return spec(sender, receiver)
        reports = reports or {st: step0() for st in pl.PAIR}
        rc = pl.run(self.ios, reports, recorded, out=self.lines.append, cancel=self.cancel, watch=watch)
        return rc, "\n".join(self.lines)

    def test_both_directions_in_every_mode_pass(self):
        rc, out = self.run_(walk_ok)
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.calls, [("gangleri", "har", SVC), ("har", "gangleri", SVC)])
        self.assertIn(f"gangleri: {SVC} payload modes: 600S, 75S, 75L, 1200S", out)
        self.assertIn("PASS har to gangleri in 1200S: decoded", out)
        self.assertEqual(self.cancelled, [("gangleri", []), ("har", [])])

    def test_appendix_c_opens_the_receiver_status_socket_in_both_directions(self):
        import agent_walk
        import fresh_station
        import standing_leg

        mode = "C3200VL"
        def station_io(station, directory, *, ctl):
            self.assertTrue(ctl)
            return SimpleNamespace(ctl=os.path.join(directory, "ctl.sock"), open=lambda: None,
                                   close=lambda: None, api=lambda _: {"station": "test station"})

        def both_directions(ios, reports, spec, **kwargs):
            self.assertEqual(kwargs["selected"], (mode,))
            for sender, receiver in (pl.PAIR, pl.PAIR[::-1]):
                spec(sender, receiver, SVC, (mode,))
                self.assertEqual(walk.call_args.args[0]["GALE_RT_PAYLOAD_RX_CTL"], ios[receiver].ctl)
            return 0

        env = {f"GALE_RT_{st.upper()}_ADDR": "test address" for st in pl.PAIR}
        with (tempfile.TemporaryDirectory() as scratch,
              patch.object(pl, "REPO", scratch),
              patch.object(pl, "step0_on", return_value=step0(modes=(mode,))),
              patch.object(pl, "run", side_effect=both_directions),
              patch.object(fresh_station, "read_bare"),
              patch.object(fresh_station, "t2_env", return_value=env),
              patch.object(agent_walk, "learn_values"),
              patch.object(agent_walk, "StationIO", side_effect=station_io),
              patch.object(agent_walk, "kiosk_home"),
              patch.object(agent_walk, "t3_env", side_effect=lambda *args, **kwargs: {}),
              patch.object(agent_walk, "mask_tree"),
              patch.object(standing_leg, "run_spec", return_value=(0, "log")) as walk,
              patch.object(standing_leg, "read_result")):
            self.assertEqual(pl.main(["--modes", mode]), 0)
        self.assertEqual(walk.call_count, 2)

    def test_explicit_order_and_default_subset_of_the_expanded_table(self):
        listed = MODES + ["600L", "4800S"]
        self.ios = {st: Core(st, listed) for st in pl.PAIR}
        reports = {st: step0(modes=listed) for st in pl.PAIR}
        selected = ("4800S", "600L")
        walked = []

        def spec(sender, receiver, service, modes):
            walked.append((sender, receiver, modes))
            return walk_ok(sender, receiver)

        self.assertEqual(pl.run(self.ios, reports, spec, selected=selected, out=self.lines.append,
                                cancel=self.cancel), 0)
        self.assertEqual(walked, [(*pl.PAIR, selected), (*pl.PAIR[::-1], selected)])
        self.run_(walk_ok, reports)
        self.assertEqual(tuple(MODES), self.selected)

    def test_either_stations_table_or_core_can_refuse_before_the_walk(self):
        for io_modes, table_modes, why in ((MODES, MODES + ["600L"], "core's services_list"),
                                           (MODES + ["600L"], MODES, "'s table")):
            self.ios["har"] = Core("har", io_modes)
            reports = {"gangleri": step0(), "har": step0(modes=table_modes)}
            reports["gangleri"]["payload_modes"].append("600L")
            self.ios["gangleri"] = Core("gangleri", MODES + ["600L"])
            with self.assertRaisesRegex(pl.Refused, f"har: .*{why} does not list payload mode 600L"):
                pl.run(self.ios, reports, self.fail, selected=("600L",), out=self.lines.append)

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

    def test_failed_last_direction_leaves_next_one_mode_call_ready(self):
        import agent_walk
        import standing_leg
        import station_read

        modes = ("D1L", "C4800L")
        reports = {st: step0(modes=modes) for st in pl.PAIR}
        for io in self.ios.values():
            io.modes = modes
            io.close = lambda: None
        har = self.ios["har"]

        def release(_):
            har.controller = "answering"

        def spec(sender, receiver, service, selected):
            if sender == "har" and selected == modes[:1]:
                har.controller = "busy"
                return {"ok": False, "steps": [{"name": "send", "mode": modes[0], "ok": False,
                                                "error": "content check failed"}]}, 1, "log"
            return walk_ok(sender, receiver, service, selected)

        def prekey(tier, out=print, flags=()):
            return 0 if agent_walk.run_check(har, "core", "")[0] == "pass" else 2

        def call(mode):
            return station_read.ready(["payload-modes"], self.lines.append, check_prekey=True) or pl.run(
                self.ios, reports, spec, self.lines.append, cancel=self.cancel, selected=(mode,))

        with (tempfile.TemporaryDirectory() as scratch, patch.object(pl, "REPO", scratch),
              patch.object(station_read, "deploy_check", return_value=0),
              patch("test_slot.lock_available", return_value=True), patch.object(station_read, "only", return_value=0),
              patch.object(station_read, "prekey", side_effect=prekey),
              patch.object(agent_walk, "StationIO", side_effect=lambda st, *a, **kw: self.ios[st]),
              patch.object(standing_leg.time, "sleep", side_effect=release)):
            for interrupted in (False, True):
                with self.subTest(interrupted=interrupted), patch.object(pl.mode_table, "active") as table:
                    har.controller = "answering"
                    with patch.object(standing_leg.time, "sleep", side_effect=OSError if interrupted else release):
                        self.assertEqual(call(modes[0]), 1)
                    self.assertEqual(pl.pending_idle().exists(), interrupted)
                    self.assertEqual(har.controller, "busy" if interrupted else "answering")
                    self.assertEqual(call(modes[1]), 0, self.lines)
                    self.assertFalse(pl.pending_idle().exists())
                    rows = [c.args[:4] for c in table.record.call_args_list if c.args[1] == "har"]
                    self.assertEqual(rows, [(pl.mode_table.payload(modes[0]), "har", "FAIL", "content check failed"),
                                            (modes[1], "har", "PASS", None)])

    LQ = "LINK QUALITY (to test on air, #190): {pair}: 75S: the far station's core never held the decode: evidence"

    def miss_spec(self, error, fails_at=1):
        def spec(sender, receiver):
            if sender == "gangleri" and MODES[fails_at] not in self.selected:
                return walk_ok(sender, receiver, modes=self.selected)
            if sender == "gangleri":
                steps = [{"name": f"gangleri to har in {m}", "mode": m, "ok": n < fails_at, "note": "decoded"}
                         for n, m in enumerate(MODES[:fails_at + 1])]
                steps[fails_at]["error"] = error
                steps += [{"name": f"gangleri to har in {m}", "mode": m, "ok": False, "error": pl.NOT_RUN}
                          for m in MODES[fails_at + 1:]]
                return {"ok": False, "steps": steps}, 1, "log"
            return walk_ok(sender, receiver)
        return spec

    AIR = "har: its core holds the 75S decode of the bytes sent, DEC-X: not within 60000 ms; last seen {\"row\":\"none\"}"

    def test_a_decode_that_never_came_with_the_stations_evidence_is_link_quality_and_passes(self):
        FakeWatch.answer, FakeWatch.asked = self.LQ, []
        with patch.object(pl.mode_table, "active") as table:
            rc, out = self.run_(self.miss_spec(self.AIR), watch=FakeWatch)
        rows = [c.args[:3] for c in table.record.call_args_list if c.args[1] == "gangleri"]
        self.assertEqual(rc, 0, out)
        self.assertIn(self.LQ.format(pair="gangleri to har"), out)
        self.assertNotIn("FAIL", out)
        self.assertIn("PASS gangleri to har in 600S: decoded", out)
        self.assertEqual(rows, [("600S", "gangleri", "PASS"), ("75S", "gangleri", "LINK QUALITY"),
                                ("75L", "gangleri", "PASS"), ("1200S", "gangleri", "PASS")])
        self.assertNotIn("not run:", out)
        self.assertEqual(FakeWatch.asked[0][3], 2, "two modes were sent when the second was missed")
        self.assertEqual(len(self.calls), 3, "resume once before the other direction")

    def test_cleanup_failure_after_link_quality_stops_the_direction(self):
        FakeWatch.answer, FakeWatch.asked = self.LQ, []
        with patch.object(self, "cancel", side_effect=[1, 0]):
            rc, out = self.run_(self.miss_spec(self.AIR), watch=FakeWatch)
        self.assertEqual(rc, 1, out)
        self.assertEqual(self.calls, [(*pl.PAIR, SVC), (*pl.PAIR[::-1], SVC)])

    def test_the_same_miss_without_the_evidence_fails(self):
        FakeWatch.answer, FakeWatch.asked = None, []
        with patch.object(pl.mode_table, "active") as table:
            rc, out = self.run_(self.miss_spec(self.AIR), watch=FakeWatch)
        rows = [c.args[:3] for c in table.record.call_args_list if c.args[1] == "gangleri"]
        self.assertEqual(rc, 1, out)
        self.assertIn("FAIL gangleri to har in 75S", out)
        self.assertEqual(rows, [("600S", "gangleri", "PASS"), ("75S", "gangleri", "FAIL")])
        self.assertEqual(len(self.calls), 2, "no continuation on FAIL")
        rc, out = self.run_(self.miss_spec(self.AIR), watch=None)
        self.assertEqual(rc, 1, out)

    def test_a_content_check_a_refusal_or_a_y_question_is_never_link_quality(self):
        FakeWatch.answer = self.LQ
        for err in ("har: the 75S decode DEC-X fails the content check: 3 bytes differ",
                    "gangleri: the y question does not name payload mode 75S: Send?",
                    "har: its core holds the 75S decode of the bytes sent, DEC-X: refused"):
            self.lines.clear()
            rc, out = self.run_(self.miss_spec(err), watch=FakeWatch)
            self.assertEqual(rc, 1, (err, out))
            self.assertNotIn("LINK QUALITY", out)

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

    def test_shipped_and_fixture_tables_list_every_standard_payload_mode(self):
        modes = self.table("amateur.json")["radio"]["payload_modes"]
        with open(os.path.join(HERE, "fixtures", "services", "amateur.json")) as f:
            fixture = json.load(f)["radio"]["payload_modes"]
        self.assertEqual(modes, fixture)
        self.assertEqual(modes[:4], MODES)
        end = len(gale_tx.STANDARD)
        self.assertCountEqual(modes[:end], gale_tx.STANDARD)
        appd = [f"D{wid}{il}" for wid in range(14) for il in ("USML" if wid else "SML")]
        appc = [f"C{rate}{il}" for rate in (3200, 4800, 6400, 8000, 9600)
                for il in ("US", "VS", "S", "M", "L", "VL")] + ["C12800US"]
        self.assertEqual(modes[end:], appd + appc)

    def test_controller_accepts_sis_compose_metadata_for_every_listed_mode(self):
        table = self.table("amateur.json")
        name = table["service"]
        queue = deque()
        client = SimpleNamespace(service=name, sap=13, sock=object(), payload_metadata=queue)
        runner = SimpleNamespace(tables={name: table}, conf={"sap-automatic": "14"},
                                 sis=SimpleNamespace(clients={1: client}))
        with patch.object(gale_rx.sis, "peer_pid", return_value=1):
            for mode in table["radio"]["payload_modes"]:
                req = {"service": name, "sap": 13, "sha256": "a" * 64, "payload_mode": mode}
                self.assertEqual(gale_rx.Runner.req_sis_payload_mode(runner, req, object()), {"ok": True}, mode)
                self.assertEqual(queue.pop()[1], mode)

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
