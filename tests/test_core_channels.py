#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests for tools/core_channels.py (load the private channel plan into the core).

  python3 -I tests/test_core_channels.py

Every plan, designator and frequency here is made up. A fake message core on a free
loopback port answers channels_list and channel_put in the shapes the core's docs/api.md
gives (phoenix_nest_mars src/appliance-core, "Station files" and "Services"): never a
frequency back, and a channel_put with no service, or one that names no table, is refused.
The service tables are the loader's own fixtures (tests/fixtures/services), copied so that
they are this user's and writable by no one else.
"""
import contextlib
import io
import json
import os
import shutil
import socket
import sys
import tempfile
import threading
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tools"))

import core_channels  # noqa: E402

# Made-up frequencies. Their digit strings must never appear in any output.
F1, F2, F3, F4, F5 = 5_123_457, 6_234_568, 7_345_679, 8_456_781, 9_567_893
SECRET = [str(f) for f in (F1, F2, F3, F4, F5)] + [f"{f / 1000:.3f}" for f in (F1, F2, F3, F4, F5)] + \
         [f"{f / 1000:g}" for f in (F1, F2, F3, F4, F5)]


FIXTURES = os.path.join(HERE, "fixtures", "services")
SVC, PARK_LABEL = "test-svc", "TEST1"  # the fixture table whose receive.park_channel is TEST1


def plan(path, text):
    with open(path, "w") as f:
        f.write(text)
    return path


class FakeCore:
    """channels_list and channel_put, as the core answers them since it keeps labels only
    (phoenix_nest_mars 663423c, docs/api.md "Services" and channel_put): no frequency and no
    mode in or out. held: name -> service, or name -> {"service", "label", "use", "ant_rx",
    "ant_tx"}. Each row comes back with its service as the core holds it, "" for none (`world`
    is the same value, for one release). says_service=False is a core from before rows carried
    `service`. A frequency, unit or mode sent is ignored and named in `ignored`, as the core
    does for one release; the tests assert none is ever sent."""
    TABLES = (SVC, "amateur")
    DEFAULT = {"service": "", "label": "", "use": "", "ant_rx": 1, "ant_tx": 1}

    def __init__(self, held=None, says_service=True):
        self.says_service = says_service
        self.held = {n: dict(self.DEFAULT, **(v if isinstance(v, dict) else {"service": v}))
                     for n, v in (held or {}).items()}
        self.puts = []
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(8)
        self.port = self.sock.getsockname()[1]
        self.t = threading.Thread(target=self.serve, daemon=True)
        self.t.start()

    def serve(self):
        while True:
            try:
                c, _ = self.sock.accept()
            except OSError:
                return
            with c:
                buf = b""
                while b"\n" not in buf:
                    d = c.recv(65536)
                    if not d:
                        break
                    buf += d
                req = json.loads(buf.split(b"\n")[0])
                c.sendall((json.dumps(self.answer(req)) + "\n").encode())

    def answer(self, req):
        if req["cmd"] == "channels_list":
            rows = [dict(r, name=n, world=r["service"], source="entered by hand") for n, r in sorted(self.held.items())]
            if not self.says_service:
                rows = [{k: v for k, v in r.items() if k != "service"} for r in rows]
            return {"ok": True, "channels": rows}
        if req["cmd"] == "channel_put":
            self.puts.append(dict(req))
            name = req["name"].upper()
            if name == "REFUSEME":
                return {"ok": False, "error": "not a designator"}
            old = self.held.get(name)
            svc = req.get("service") or (old or {}).get("service")
            if not svc:
                return {"ok": False, "error": "a channel needs its service"}
            if svc not in self.TABLES:
                return {"ok": False, "error": "no table for service `%s`" % svc}
            new = dict(old or self.DEFAULT, service=svc)
            for k in ("label", "use", "ant_rx", "ant_tx"):
                if k in req:
                    new[k] = req[k]
            self.held[name] = new
            res = "same" if old == new else "replaced" if old is not None else "added"
            reply = dict(new, ok=True, name=name, result=res, world=svc)
            ignored = [k for k in ("frequency", "unit", "mode") if k in req]
            if ignored:
                reply.update(ignored=ignored, note="frequency and mode are the station controller's: not stored")
            return reply
        return {"ok": False, "error": "unknown command"}

    def services(self):
        return {n: r["service"] for n, r in self.held.items()}

    def close(self):
        self.sock.close()


def run(argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        rc = core_channels.main(argv, owner_uid=os.getuid())
    return rc, out.getvalue()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def assertNoFrequency(self, text):
        for s in SECRET:
            self.assertNotIn(s, text)

    def assertLabelsOnly(self, core):
        """The core keeps labels only: no channel_put carries a frequency, a unit or a mode."""
        for p in core.puts:
            self.assertEqual(set(p) - {"cmd", "name", "label", "service", "use", "ant_rx", "ant_tx"}, set(), p)
            self.assertNoFrequency(json.dumps(p))


class Build(Base):
    def test_record_and_voice_labels(self):
        p = plan(os.path.join(self.d, "a.plan"),
                 "# made up\nrate 8000000\nbw_khz 7000\ndwell 2\nwwv auto 240 25\n"
                 f"record {F1}:M901 {F2}:m902\nvoice {F3}:TVX\nwindow 6000000 {F1} {F2} {F3} {F4}\n")
        t = core_channels.build([p])
        self.assertEqual(t["channels"], {"M901": F1, "M902": F2, "TVX": F3})
        self.assertEqual(t["files"], 1)

    def test_unlabelled_and_bad_labels_left_out(self):
        p = plan(os.path.join(self.d, "a.plan"),
                 f"record {F1} {F2}:7MHZ {F3}:1234 {F4}:TOOLONGDESIGNATOR {F5}:OK-1\nwindow 1 {F1}\n")
        t = core_channels.build([p])
        self.assertEqual(sorted(t["channels"]), ["OK-1"])
        self.assertEqual(t["skipped"], 3)

    def test_out_of_range_left_out(self):
        p = plan(os.path.join(self.d, "a.plan"), "record 50:LOWX 4000000000:HIGHX\n")
        t = core_channels.build([p])
        self.assertEqual(t["channels"], {})
        self.assertEqual(t["skipped"], 2)

    def test_same_designator_two_plans_within_match(self):
        a = plan(os.path.join(self.d, "a.plan"), f"record {F1}:M901\n")
        b = plan(os.path.join(self.d, "b.plan"), f"voice {F1 + 1}:M901\n")
        t = core_channels.build([a, b])
        self.assertEqual(t["channels"], {"M901": F1})
        self.assertEqual(t["refused"], [])

    def test_conflict_refused(self):
        a = plan(os.path.join(self.d, "a.plan"), f"record {F1}:M901 {F3}:M903\n")
        b = plan(os.path.join(self.d, "b.plan"), f"record {F2}:M901\n")
        t = core_channels.build([a, b])
        self.assertEqual(t["refused"], ["M901"])
        self.assertEqual(sorted(t["channels"]), ["M903"])

    def test_shared_frequency_reported(self):
        a = plan(os.path.join(self.d, "a.plan"), f"record {F1}:M901 {F1 + 20}:TVX\n")
        t = core_channels.build([a])
        self.assertEqual(t["shared"], [("M901", "TVX")])

    def test_checkerboard_json(self):
        cb = os.path.join(self.d, "checkerboard.json")
        with open(cb, "w") as f:
            json.dump({"designators": {"M901": F1, "S901": F2, "bad": "x"}, "ale_south": ["S901"], "slots": []}, f)
        t = core_channels.build([cb])
        self.assertEqual(t["channels"], {"M901": F1, "S901": F2})

    def test_directory_reads_net_plans_and_skips_backups(self):
        os.makedirs(os.path.join(self.d, "net_plans"))
        plan(os.path.join(self.d, "top.plan"), f"record {F1}:M901\n")
        plan(os.path.join(self.d, "net_plans", "n.plan"), f"record {F2}:M902\n")
        plan(os.path.join(self.d, "net_plans", "n.plan.bak-20990101"), f"record {F3}:M903\n")
        plan(os.path.join(self.d, "net_schedule.txt"), "SUN 0000 x.plan scan  # M904\n")
        t = core_channels.build([self.d])
        self.assertEqual(sorted(t["channels"]), ["M901", "M902"])
        self.assertEqual(t["files"], 2)

    def test_rows_name_no_service_by_themselves(self):
        p = plan(os.path.join(self.d, "a.plan"), f"record {F1}:M901\nvoice {F2}:TVX\n")
        t = core_channels.build([p])
        self.assertEqual(t["services"], {})
        self.assertEqual(t["unserved"], ["M901", "TVX"])
        t = core_channels.build([p], service=SVC)
        self.assertEqual(t["services"], {"M901": SVC, "TVX": SVC})
        self.assertEqual(t["unserved"], [])

    def test_chan_line_carries_its_service(self):
        """A chan line (docs/amateur-world.md) names its channel's service itself, and the
        command line's --service never replaces it."""
        p = plan(os.path.join(self.d, "hfx"),
                 f"world amateur\nrate 8000000\nwindow 6000000 {F1} {F2}\n"
                 f"chan {F1} 05XALE amateur plus auto\nchan {F2} 06XALE amateur\nchan {F3} 07XALE Both\n")
        t = core_channels.build([p], service=SVC)
        self.assertEqual(t["channels"], {"05XALE": F1, "06XALE": F2})
        self.assertEqual(t["services"], {"05XALE": "amateur", "06XALE": "amateur"})
        self.assertEqual(t["skipped"], 1, "a chan line whose service is not a service name")

    def test_plan_service_line(self):
        """A plan's own service (or, for one release, world) line is its rows' service. both
        is never a service: such a plan's rows name none."""
        a = plan(os.path.join(self.d, "a.plan"), f"service {SVC}\nrecord {F1}:M901\n")
        b = plan(os.path.join(self.d, "b.plan"), f"world amateur\nrecord {F2}:M902\n")
        c = plan(os.path.join(self.d, "c.plan"), f"world both\nrecord {F3}:M903\n")
        t = core_channels.build([a, b, c])
        self.assertEqual(t["services"], {"M901": SVC, "M902": "amateur"})
        self.assertEqual(t["unserved"], ["M903"])

    def test_a_source_that_names_no_service_does_not_contradict_one_that_does(self):
        a = plan(os.path.join(self.d, "a.plan"), f"world amateur\nrecord {F1}:M901\n")
        b = plan(os.path.join(self.d, "b.plan"), f"record {F1}:M901 {F2}:M902\n")
        c = plan(os.path.join(self.d, "c.plan"), f"service {SVC}\nworld amateur\nrecord {F3}:M903\n")
        t = core_channels.build([a, b, c], service=SVC)
        self.assertEqual(t["services"], {"M901": "amateur", "M902": SVC, "M903": SVC})
        self.assertEqual(t["two_services"], [])
        self.assertEqual(core_channels.build([c])["unserved"], ["M903"], "service and world lines that differ")

    def test_one_designator_in_two_services_refused(self):
        a = plan(os.path.join(self.d, "a.plan"), f"service {SVC}\nrecord {F1}:M901 {F2}:M902\n")
        b = plan(os.path.join(self.d, "b.plan"), f"world amateur\nrecord {F1}:M901\n")
        t = core_channels.build([a, b])
        self.assertEqual(t["two_services"], ["M901"])
        self.assertEqual(t["channels"], {"M902": F2})

    def test_unreadable_named_without_values(self):
        bad = os.path.join(self.d, "checkerboard.json")
        with open(bad, "w") as f:
            f.write("{not json")
        t = core_channels.build([bad, os.path.join(self.d, "none.plan")])
        self.assertEqual(len(t["unreadable"]), 2)
        self.assertTrue(t["unreadable"][0].startswith("checkerboard.json: "))


class Cli(Base):
    def setUp(self):
        super().setUp()
        os.makedirs(os.path.join(self.d, "net_plans"))
        plan(os.path.join(self.d, "net_plans", "a.plan"),
             f"record {F1}:M901 {F2}:M902\nvoice {F3}:TVX\nwindow 6000000 {F1} {F2} {F3} {F4}\n")
        # The fixture tables, this user's and writable by no one else (the loader's rule).
        self.tables = os.path.join(self.d, "services")
        os.makedirs(self.tables, mode=0o755)
        os.chmod(self.tables, 0o755)
        for n in os.listdir(FIXTURES):
            shutil.copy(os.path.join(FIXTURES, n), os.path.join(self.tables, n))
            os.chmod(os.path.join(self.tables, n), 0o644)

    def core_run(self, core, *argv):
        try:
            return run([*argv, "--core-port", str(core.port)])
        finally:
            core.close()

    def test_dry_run_names_only(self):
        rc, out = run([self.d, "--service", SVC])
        self.assertEqual(rc, 0)
        self.assertIn("3 designators from 1 files: M901 M902 TVX", out)
        self.assertIn(f"service {SVC}: M901 M902 TVX", out)
        self.assertNoFrequency(out)

    def test_dry_run_says_which_rows_name_no_service(self):
        rc, out = run([self.d])
        self.assertEqual(rc, 0)
        self.assertIn("3 designators from 1 files: M901 M902 TVX", out)
        self.assertIn("no service, not loaded (give --service S): M901 M902 TVX", out)

    def test_nothing_to_load(self):
        p = plan(os.path.join(self.d, "e.plan"), f"window 1 {F1}\n")
        rc, out = run([p])
        self.assertEqual(rc, 2)
        self.assertIn("nothing to load", out)

    def test_bad_service_name(self):
        for bad in ("both", "MARS", "a b", ""):
            with contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as e:
                    core_channels.main([self.d, "--service", bad])
            self.assertEqual(e.exception.code, 2, bad)

    def test_check_is_read_only(self):
        core = FakeCore({"M901": SVC})
        rc, out = self.core_run(core, self.d, "--check")
        self.assertEqual(rc, 3)
        self.assertIn("core holds 1 channels; 1 of 3 from the plan", out)
        self.assertIn("missing from the core: M902 TVX", out)
        self.assertEqual(core.puts, [])
        self.assertNoFrequency(out)

    def test_check_all_held(self):
        """The core's rows carry no mode now (labels only): a mode is never asked of it."""
        core = FakeCore({"M901": SVC, "M902": SVC, "TVX": SVC})
        rc, out = self.core_run(core, self.d, "--check")
        self.assertEqual(rc, 0, out)
        self.assertIn("missing from the core: none", out)
        self.assertNotIn("mode", out)

    def test_check_no_core(self):
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
        s.close()
        rc, out = run([self.d, "--check", "--core-port", str(port)])
        self.assertEqual(rc, 1)
        self.assertIn("core: message core not running on that port", out)

    def test_apply_loads_labels_and_services_only(self):
        """channel_put takes name, label, service, use and the ports, never a frequency or a
        mode (the core's docs/api.md, channel_put). With no table of record row, use and the
        ports stay the core's."""
        core = FakeCore({"M901": "", "M902": {"service": "", "use": "Net", "ant_tx": 2}})
        rc, out = self.core_run(core, self.d, "--service", SVC, "--apply")
        self.assertEqual(rc, 0, out)
        self.assertEqual({p["name"] for p in core.puts}, {"M901", "M902", "TVX"})
        for p in core.puts:
            self.assertEqual(p["service"], SVC)
            self.assertEqual(p["label"], p["name"])
            self.assertNotIn("world", p)
            self.assertNotIn("use", p)  # the core keeps what it holds
            self.assertNotIn("ant_rx", p)
        self.assertLabelsOnly(core)
        self.assertEqual(core.services(), {"M901": SVC, "M902": SVC, "TVX": SVC})
        self.assertEqual((core.held["M902"]["use"], core.held["M902"]["ant_tx"]), ("Net", 2))
        self.assertIn("channel_put: added 1, replaced 2", out)
        self.assertNotIn("ignored", out)
        self.assertNoFrequency(out)

    def test_rows_held_without_a_service_get_theirs(self):
        """A station loaded before services: every row has its frequency and USB, and no
        service, so the controller tunes none of them (a row with no service belongs to
        none). One run gives each row its service; nothing else about a row changes."""
        hfx = plan(os.path.join(self.d, "hfx"), f"world amateur\nchan {F4} 05XALE amateur plus auto\n")
        core = FakeCore({"M901": "", "M902": "", "TVX": "", "05XALE": {"service": "amateur", "label": "05XALE"}})
        rc, out = self.core_run(core, self.d, hfx, "--service", SVC, "--apply")
        self.assertEqual(rc, 0, out)
        self.assertEqual(core.services(), {"M901": SVC, "M902": SVC, "TVX": SVC, "05XALE": "amateur"})
        self.assertLabelsOnly(core)
        self.assertIn("channel_put: replaced 3, same 1", out)
        self.assertNoFrequency(out)

    # ---- a row the core already holds in another service (review of #18 stage 1 item 7, M7) ----
    @staticmethod
    def usb(hz, svc=""):
        """A row the core holds in svc ("" for none). hz is the plan's dial, which the core
        no longer holds: it is kept here so the cases read as before."""
        return {"service": svc, "label": ""}

    def test_apply_does_not_move_a_row_the_core_holds_in_another_service(self):
        """A row's service decides its transmit rules: bands, station ID, caps, automatic
        modes. A wrong --service over a directory would re-home every row whose source names
        none, and the core answers only "replaced". Such a row is not sent, and is named."""
        core = FakeCore({"M901": self.usb(F1, "amateur"), "M902": self.usb(F2, SVC)})
        rc, out = self.core_run(core, self.d, "--service", SVC, "--apply")
        self.assertEqual(rc, 1, out)
        self.assertEqual(core.held["M901"]["service"], "amateur", "held as it was")
        self.assertEqual(sorted(p["name"] for p in core.puts), ["M902", "TVX"], "the other rows are loaded")
        self.assertIn("refused, service differs from what the core holds (amateur): M901", out)
        self.assertIn("--move-service", out)
        self.assertIn("channel_put: added 1, replaced 1", out)
        self.assertNotIn("service changed from what the core held", out)
        self.assertNoFrequency(out)

    def test_a_rows_own_service_does_not_move_it_either(self):
        """The same for a row whose source names its service (a chan line, a plan's service
        line): what the core holds in another service is not moved by a plan that says else."""
        plan(os.path.join(self.d, "net_plans", "b.plan"), f"service {SVC}\nrecord {F4}:M904\n")
        core = FakeCore({"M904": self.usb(F4, "amateur")})
        rc, out = self.core_run(core, os.path.join(self.d, "net_plans", "b.plan"), "--apply")
        self.assertEqual(rc, 1, out)
        self.assertEqual(core.puts, [])
        self.assertIn("refused, service differs from what the core holds (amateur): M904", out)
        self.assertIn("channel_put: nothing sent", out)

    def test_move_service_moves_the_row_and_says_so(self):
        core = FakeCore({"M901": self.usb(F1, "amateur"), "M902": self.usb(F2, SVC)})
        rc, out = self.core_run(core, self.d, "--service", SVC, "--apply", "--move-service")
        self.assertEqual(rc, 0, out)
        self.assertEqual(core.held["M901"]["service"], SVC)
        self.assertIn("service changed from what the core held: M901", out)
        self.assertNotIn("M902", out.split("service changed from what the core held: ")[1].splitlines()[0])
        self.assertNotIn("refused", out)
        self.assertNoFrequency(out)

    def test_move_service_is_for_apply(self):
        for argv in ([self.d, "--move-service"], [self.d, "--check", "--move-service"]):
            with contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as e:
                    core_channels.main(argv)
            self.assertEqual(e.exception.code, 2, argv)

    def test_a_core_that_does_not_say_the_service_is_not_guessed_at(self):
        """A core from before its rows carried `service`: what it holds a row in is not known,
        so the row is not sent (it is never read from `world`, which that core mapped)."""
        core = FakeCore({"M901": self.usb(F1, "amateur")}, says_service=False)
        rc, out = self.core_run(core, self.d, "--service", SVC, "--apply")
        self.assertEqual(rc, 1, out)
        self.assertEqual(sorted(p["name"] for p in core.puts), ["M902", "TVX"])
        self.assertIn("refused, the core does not say which service it holds: M901", out)
        core = FakeCore({"M901": self.usb(F1, "amateur")}, says_service=False)
        rc, out = self.core_run(core, self.d, "--check")
        self.assertEqual(rc, 3, out)
        self.assertIn("the core does not say the service of: M901", out)

    def test_check_exits_3_on_a_row_held_with_no_service(self):
        """The controller never tunes a row with no service (it belongs to none)."""
        core = FakeCore({"M901": self.usb(F1), "M902": self.usb(F2, SVC), "TVX": self.usb(F3, SVC)})
        for argv in ((), ("--service", SVC)):
            rc, out = run([self.d, "--check", "--core-port", str(core.port), *argv])
            self.assertEqual(rc, 3, out)
            self.assertIn("missing from the core: none", out)
            self.assertIn("no service in the core: M901 (", out)
            self.assertNotIn("service differs", out)
        core.close()
        self.assertEqual(core.puts, [])

    def test_check_exits_3_on_a_row_held_in_another_service(self):
        core = FakeCore({"M901": self.usb(F1, "amateur"), "M902": self.usb(F2, SVC), "TVX": self.usb(F3, SVC)})
        rc, out = run([self.d, "--check", "--core-port", str(core.port), "--service", SVC])
        self.assertEqual(rc, 3, out)
        self.assertIn("service differs from what the core holds: M901 (", out)
        self.assertNotIn("no service in the core", out)
        # With no service named for the row there is nothing to compare it with.
        rc, out = run([self.d, "--check", "--core-port", str(core.port)])
        self.assertEqual(rc, 0, out)
        core.close()
        self.assertEqual(core.puts, [])
        self.assertNoFrequency(out)

    def test_there_is_no_mode_option(self):
        """A mode is the station controller's channel table's, never the core's."""
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as e:
                core_channels.main([self.d, "--service", SVC, "--mode", "USB"])
        self.assertEqual(e.exception.code, 2)

    def test_apply_twice_is_same(self):
        core = FakeCore()
        run([self.d, "--service", SVC, "--apply", "--core-port", str(core.port)])
        rc, out = self.core_run(core, self.d, "--service", SVC, "--apply")
        self.assertEqual(rc, 0)
        self.assertIn("channel_put: same 3", out)

    def test_apply_leaves_out_rows_that_name_no_service(self):
        plan(os.path.join(self.d, "net_plans", "b.plan"), f"service {SVC}\nrecord {F4}:M904\n")
        core = FakeCore()
        rc, out = self.core_run(core, self.d, "--apply")
        self.assertEqual(rc, 1)
        self.assertEqual([p["name"] for p in core.puts], ["M904"])
        self.assertIn("no service, not loaded (give --service S): M901 M902 TVX", out)

    def test_apply_rows_keep_their_own_service(self):
        hfx = plan(os.path.join(self.d, "hfx"), f"world amateur\nchan {F4} 05XALE amateur plus auto\n")
        core = FakeCore()
        rc, out = self.core_run(core, self.d, hfx, "--service", SVC, "--apply")
        self.assertEqual(rc, 0, out)
        self.assertEqual({p["name"]: p["service"] for p in core.puts},
                         {"M901": SVC, "M902": SVC, "TVX": SVC, "05XALE": "amateur"})
        self.assertIn("service amateur: 05XALE", out)
        self.assertNoFrequency(out)

    def test_apply_refusal_named(self):
        plan(os.path.join(self.d, "net_plans", "r.plan"), f"record {F4}:REFUSEME\n")
        core = FakeCore()
        rc, out = self.core_run(core, self.d, "--service", SVC, "--apply")
        self.assertEqual(rc, 1)
        self.assertIn("refused by the core: REFUSEME (not a designator)", out)
        self.assertNoFrequency(out)

    def test_apply_service_without_a_table_is_the_cores_refusal(self):
        core = FakeCore()
        rc, out = self.core_run(core, self.d, "--service", "no-such", "--apply")
        self.assertEqual(rc, 1)
        self.assertEqual(core.held, {})
        self.assertLabelsOnly(core)
        self.assertIn("refused by the core: M901 M902 TVX (no table for service `no-such`)", out)

    def test_a_refusal_that_names_a_number_is_not_shown(self):
        self.assertEqual(core_channels.why_shown(f"bad frequency {F1}"), "the core's reason named a number; not shown")
        self.assertEqual(core_channels.why_shown("no table for service `x`"), "no table for service `x`")
        self.assertEqual(core_channels.why_shown(None), "no reason given")

    def test_check_and_apply_exclusive(self):
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):
                core_channels.main([self.d, "--check", "--apply"])

    # ---- the park dial (docs/services.md, receive.park_channel) ---------------------------
    def park(self, text=None):
        return plan(os.path.join(self.d, "park.txt"),
                    f"# read by CAT 03 at first start\nhz = {F5}\nmode = DIG\n" if text is None else text)

    def test_park_dial_is_loaded_as_a_row_of_its_service(self):
        """The controller keys a service's message on its park channel when the radio is not
        on a channel of that service, and tunes a park only as a row of the channel table
        (docs/station-controller.md). So the dial in gale-rx's park.txt is loaded under the
        label the service's table names, in that service."""
        core = FakeCore()
        rc, out = self.core_run(core, self.d, "--service", SVC, "--park", self.park(),
                                "--services-dir", self.tables, "--apply")
        self.assertEqual(rc, 0, out)
        self.assertEqual(core.held[PARK_LABEL]["service"], SVC)
        self.assertLabelsOnly(core)
        self.assertIn(f"park: {PARK_LABEL}, a channel of service {SVC} (park.txt)", out)
        self.assertIn("4 designators from 2 files: M901 M902 TEST1 TVX", out)
        self.assertNoFrequency(out)

    def test_the_shipped_amateur_table_names_a_park_channel_the_tool_loads(self):
        """plans/services/amateur.json names one HFN channel as its park, and --park loads the dial
        under that label as a row of amateur: without it a send gets no channel unless the radio is
        already on an amateur one (docs/station-controller.md, "The channel is the controller's
        choice")."""
        with open(os.path.join(os.path.dirname(HERE), "plans", "services", "amateur.json")) as f:
            label = json.load(f)["receive"]["park_channel"]
        self.assertTrue(label)
        core = FakeCore()
        rc, out = self.core_run(core, "--service", "amateur", "--park", self.park(),
                                "--services-dir", self.tables, "--apply")
        self.assertEqual(rc, 0, out)
        self.assertEqual(core.held[label]["service"], "amateur")
        self.assertLabelsOnly(core)
        self.assertIn(f"park: {label}, a channel of service amateur (park.txt)", out)
        self.assertNoFrequency(out)

    def test_park_alone(self):
        core = FakeCore()
        rc, out = self.core_run(core, "--service", SVC, "--park", self.park(), "--services-dir", self.tables, "--apply")
        self.assertEqual(rc, 0, out)
        self.assertEqual([p["name"] for p in core.puts], [PARK_LABEL])

    def test_park_refusals_send_nothing(self):
        core = FakeCore()
        # An amateur table with no park channel (the shipped one names one): the dial is not loaded.
        none_path = os.path.join(self.tables, "amateur.json")
        with open(none_path) as f:
            t = json.load(f)
        t["receive"]["park_channel"] = None
        with open(none_path, "w") as f:
            json.dump(t, f)
        try:
            base = ["--core-port", str(core.port), "--services-dir", self.tables, "--apply", self.d]
            for argv, why in (
                    (["--service", "amateur", "--park", self.park()],
                     "service amateur names no park channel (receive.park_channel): the park dial is not loaded"),
                    (["--service", "no-such", "--park", self.park()], "no table for service `no-such`"),
                    (["--service", SVC, "--park", self.park("mode = DIG\n")], "park.txt: no dial (hz = N, whole Hz)"),
                    (["--service", SVC, "--park", self.park("hz = 12\n")], "park.txt: no dial (hz = N, whole Hz)"),
                    (["--service", SVC, "--park", os.path.join(self.d, "none.txt")], "none.txt: cannot be read")):
                rc, out = run(base + argv)
                self.assertEqual(rc, 2, (argv, out))
                self.assertIn(why, out)
                self.assertIn("nothing sent", out)
                self.assertNoFrequency(out)
        finally:
            core.close()
        self.assertEqual(core.puts, [])

    def test_park_needs_the_service_named(self):
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as e:
                core_channels.main([self.d, "--park", self.park()])
        self.assertEqual(e.exception.code, 2)

    def test_park_table_not_this_users_is_refused(self):
        """The loader's rule: a table writable by anyone else is not read."""
        os.chmod(os.path.join(self.tables, SVC + ".json"), 0o666)
        rc, out = run([self.d, "--service", SVC, "--park", self.park(), "--services-dir", self.tables])
        self.assertEqual(rc, 2)
        self.assertIn(f"no table for service `{SVC}`", out)

    def test_park_dial_shared_with_another_row_is_said(self):
        """The controller tunes a park only when exactly one row holds its dial."""
        plan(os.path.join(self.d, "net_plans", "p.plan"), f"record {F5}:M905\n")
        rc, out = run([self.d, "--service", SVC, "--park", self.park(), "--services-dir", self.tables])
        self.assertEqual(rc, 0)
        self.assertIn(f"the park dial is also M905: the controller tunes a park only when one row holds its dial", out)
        self.assertNoFrequency(out)

    def test_park_label_held_at_another_dial_is_refused(self):
        plan(os.path.join(self.d, "net_plans", "p.plan"), f"record {F4}:{PARK_LABEL}\n")
        core = FakeCore()
        rc, out = self.core_run(core, self.d, "--service", SVC, "--park", self.park(),
                                "--services-dir", self.tables, "--apply")
        self.assertEqual(rc, 1)
        self.assertIn(f"refused, two frequencies more than 50 Hz apart: {PARK_LABEL}", out)
        self.assertIn(f"park: {PARK_LABEL} is not loaded (refused above)", out)
        self.assertNotIn(PARK_LABEL, [p["name"] for p in core.puts])
        self.assertNoFrequency(out)


class TableOfRecord(Base):
    """--channels-dir: the channel table of record (tools/channels.py) as the source, each row with
    its own file's service (docs/station-controller.md, "The channel table")."""

    def test_apply_from_the_channel_table(self):
        cdir = os.path.join(self.d, "channels")
        os.makedirs(cdir)
        os.chmod(cdir, 0o755)
        with open(os.path.join(os.path.dirname(HERE), "plans", "channels", "amateur.json")) as f:
            master = f.read()
        plan(os.path.join(cdir, "amateur.json"), master)
        os.chmod(os.path.join(cdir, "amateur.json"), 0o644)
        core = FakeCore()
        self.addCleanup(core.close)
        rc, out = run(["--channels-dir", cdir, "--apply", "--core-port", str(core.port)])
        self.assertEqual(rc, 0, out)
        self.assertEqual(sorted(core.held), ["01BALE", "03DALE", "07DALE", "10DALE", "14ALE-DATA", "14ALE-VOICE",
                                             "14BALE", "18AALE", "21BALE", "24BALE", "28BALE"])
        self.assertEqual({r["service"] for r in core.held.values()}, {"amateur"})
        self.assertEqual({r["label"] for r in core.held.values()}, set(core.held))
        self.assertLabelsOnly(core)
        self.assertNotRegex(out, r"\d{6,}")

    def test_use_and_ports_from_the_table_of_record(self):
        """A row that carries use, ant_rx or ant_tx sends them; one that does not leaves the
        core's as it holds them."""
        cdir = os.path.join(self.d, "channels")
        os.makedirs(cdir)
        os.chmod(cdir, 0o755)
        rows = [{"label": "M901", "dial_hz": F1, "mode": "USB", "use": "Calling", "ant_rx": 1, "ant_tx": 2},
                {"label": "M902", "dial_hz": F2, "mode": "USB"}]
        plan(os.path.join(cdir, SVC + ".json"), json.dumps({"version": 1, "service": SVC, "channels": rows}))
        os.chmod(os.path.join(cdir, SVC + ".json"), 0o644)
        core = FakeCore({"M902": {"service": SVC, "use": "Net", "ant_rx": 2}})
        self.addCleanup(core.close)
        rc, out = run(["--channels-dir", cdir, "--apply", "--core-port", str(core.port)])
        self.assertEqual(rc, 0, out)
        puts = {p["name"]: p for p in core.puts}
        self.assertEqual((puts["M901"]["use"], puts["M901"]["ant_rx"], puts["M901"]["ant_tx"]), ("Calling", 1, 2))
        self.assertFalse({"use", "ant_rx", "ant_tx"} & set(puts["M902"]))
        self.assertEqual((core.held["M902"]["use"], core.held["M902"]["ant_rx"]), ("Net", 2))
        self.assertLabelsOnly(core)
        self.assertNoFrequency(out)


if __name__ == "__main__":
    unittest.main()
