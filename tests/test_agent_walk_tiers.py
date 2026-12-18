"""tools/agent_walk.py's T2 and T3 on Gangleri and Har, without either station: the on-air refusal
outside gale-roundtrip.service, the read-only dummy-load check (exit 2), the named preflight
checks, RESTORE through a failure, SIGINT and SIGTERM, the home step's three keys, the summary writer,
and what t3 hands the round trip's T3 test (GALE_A_RELAY, GALE_B_RELAY).

  python3 -I tests/test_agent_walk_tiers.py

No browser, no station and no ssh: every station link is faked, and a fake that is not set up fails
loudly. Every call here is made up (Q prefixes are never issued); no real call, frequency or serial is
in this file.
"""
import io
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock
from contextlib import redirect_stderr, redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import agent_walk as aw  # noqa: E402
import link_quality as lq  # noqa: E402
import gale_sheet  # noqa: E402

MID = "ab" * 32
W = gale_sheet.words   # a stand-in screen draws the default profile's words, as a kiosk does
LAYER_TAG = {"Operate": "layer.operate", "Station setup": "layer.station"}


def frame_screen(sid, layer, els=(), lines=()):
    """A stand-in kiosk screen as TEXT_JS reads one: its lines, then [tags] with the frame's screen-id and layer badge
    (the entry layer draws), then els."""
    tag = LAYER_TAG.get(layer)
    words = W(tag) if tag else layer
    text = f"{sid}\n{words}\n" + "".join(f"{x}\n" for x in lines)
    return text + aw.tags_text([{"tid": "screen-id", "text": sid}, {"tid": "layer", "id": tag or "", "text": words}]
                               + list(els))


def question_els(question, lines=(), question_id=""):
    """A question's elements (confirm/ConfirmPanel.tsx): its lines, its question, and its No."""
    return ([{"tid": "confirm-line", "in": "confirm", "text": x} for x in lines]
            + [{"tid": "confirm-question", "id": question_id, "in": "confirm", "text": question},
               {"tid": "confirm-no", "in": "confirm", "text": "N No (default)"}])   # the walker reads it by its testid
NAMES = {"gangleri": "QQ9GANG", "har": "QQ9HARR"}


def setUpModule():
    config = mock.patch("deploy_station.station_config",
                        return_value={"store": "gangleri:fixture", "worker_host": "worker.example.invalid"})
    config.start()
    unittest.addModuleCleanup(config.stop)


class T0CheckList(unittest.TestCase):
    def test_runs_ale_leg_tests(self):
        self.assertIn(([sys.executable, "-I", "tests/test_ale_leg.py"], aw.REPO),
                      [(argv, cwd) for _, argv, cwd in aw.T0_CHECKS])

    def test_runs_test_menu_tests(self):
        """Choice 6's call lists live in tests/test_test_menu.py; without it in T0 a step added to
        scripts/test-menu.sh leaves them stale unseen."""
        self.assertIn(([sys.executable, "-I", "tests/test_test_menu.py"], aw.REPO),
                      [(argv, cwd) for _, argv, cwd in aw.T0_CHECKS])

    def test_runs_deploy_station_tests(self):
        """The station maps' file lists are checked against git ls-files by tests/test_deploy_station.py;
        without it in T0 a spec added to e2e-roundtrip/ drifts out of gangleri.map unseen."""
        self.assertIn(([sys.executable, "-I", "tests/test_deploy_station.py"], aw.REPO),
                      [(argv, cwd) for _, argv, cwd in aw.T0_CHECKS])


class FakeIO:
    """A station's links: the core's replies by command, the controller's status, host reads."""

    def __init__(self, station, served=None, logdir=None, api=None, ctl=None, host=None, manifest=None):
        self.station, self.served = station, served
        self._api, self._ctl, self._host, self._man = api or {}, ctl or {}, host or {}, manifest
        self.kiosk, self.port, self.closed, self.reqs = f"/fake/{station}-kiosk.sock", 47000 + len(station), False, []

    def open(self):
        pass

    def api(self, req):
        self.reqs.append(dict(req))
        r = self._api[req["cmd"]]
        return r(req) if callable(r) else r

    def ctl_status(self):
        return self._ctl

    def ctl_call(self, req):
        if req["cmd"] == "ale_identity":
            return {"ok": True, "matches": True}
        if req["cmd"] == "frontend":   # the radio's front end, as the station sets it unless a test says otherwise
            return getattr(self, "_ctl_calls", {}).get("frontend", {"ok": True, "vfo": "A", "checked": 13, "written": []})
        return self._ctl

    def host(self, name):
        return 0, self._host.get(name, "")

    def munin(self, name):
        return self._host.get(name)

    def manifest(self):
        return self._man

    def close(self):
        self.closed = True


def no_ssh(*a, **kw):
    raise AssertionError("a test reached ssh")


class FakeProbe:
    """Sender marks come from the fake Playwright steps. Only the decoder is read after the walk."""
    windows = {}

    def window(self, station, t0, t1):
        FakeProbe.read = (station, t0, t1)
        return FakeProbe.windows.get(station)


class Pair(unittest.TestCase):
    """run_t2 and run_t3 with StationIO, run_check, the kiosk and Playwright faked."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR"))
        early = mock.patch.object(aw, "station_preflight")
        early.start()
        self.addCleanup(early.stop)
        self.keep_probe = lq.Probe
        lq.Probe = FakeProbe
        FakeProbe.read, FakeProbe.windows = None, {}
        self.t3_steps = None
        self.keep = {k: getattr(aw, k) for k in ("StationIO", "run_check", "under_unit", "learn_or_fail", "kiosk_home",
                                                 "kiosk_pick", "_check", "open_tunnel", "_rt_logdir")}
        self.keep_env = {k: os.environ.pop(k) for k in list(os.environ) if k.startswith(aw.SUITE_ENV_PREFIX)}
        # Made-up services: the run's service comes from the env file, as on the station.
        os.environ.update({"GALE_RT_GANGLERI_ADDR": NAMES["gangleri"], "GALE_RT_HAR_ADDR": NAMES["har"],
                           "GALE_RT_SERVICE": "bravo"})
        self.calls, self.ios, self.pw = [], {}, []
        self.no_dummy, self.fail_check, self.pw_fail, self.pw_raise = set(), None, False, None
        self.svc = {"gangleri": "alpha bravo", "har": "bravo"}   # what each station works now
        self.drift, self.pick_fails = None, set()                 # the trip moves gangleri's services; a pick that fails
        self.names = dict(NAMES)
        # identity_get {}: the services with an identity file. Gangleri's shape: alpha sends from its file, bravo
        # (no file) from the call; Har works bravo alone, from its call.
        self.identities = {"gangleri": [{"service": "alpha", "file_found": True, "addresses": ["QQ9ALFA"]}], "har": []}

        # What each core lists from its tables: gangleri works alpha and bravo, har bravo alone.
        self.tables = {"gangleri": [("alpha", True), ("bravo", True)], "har": [("alpha", False), ("bravo", True)]}

        self.ctl = {"gangleri": {}, "har": {}}      # each controller's status; har_after: Har's after the trip
        self.har_after = None

        def station_io(station, served=None, logdir=None):
            x = FakeIO(station, ctl=self.ctl[station], api={"status": lambda _r: {"ok": True, "station": self.names[station]},
                                     "identity_get": lambda _r: {"ok": True, "identities": self.identities[station]},
                                     "services_list": lambda _r: {"ok": True, "services": [
                                         {"service": n, "worked": w, "transmit": True} for n, w in self.tables[station]]},
                                     "settings_list": lambda _r: {"ok": True, "settings": [{"key": "services", "value": self.svc[station]}]}})
            self.ios[station] = x
            return x
        aw.StationIO = station_io
        aw.open_tunnel = no_ssh

        def run_check(io_, name, arg):
            self.calls.append(f"check {io_.station} {name} {arg}".rstrip())
            if name == "dummy" and io_.station in self.no_dummy:
                return "fail", [f"{aw.DUMMY_REFUSED} on {io_.station}: not confirmed"]
            if self.fail_check == (io_.station, name):
                return "fail", [f"{name} failed"]
            return "pass", [f"{name} read"]
        aw.run_check = run_check
        aw.under_unit = lambda: True
        aw.learn_or_fail = lambda call, out=print: self.calls.append("learn")
        aw.kiosk_home = lambda io_, out=print: self.calls.append(f"home {io_.station}") or []

        def pick(io_, want, only_off=False, out=print):
            self.calls.append(f"pick {io_.station} {' '.join(sorted(want))}" + (" (off only)" if only_off else ""))
            if (io_.station, "put back" if not only_off else "setup") in self.pick_fails:
                raise aw.DriverError("the question turns off nothing, not ALPHA: no y")
            self.svc[io_.station] = " ".join(sorted(want))
            return ["F8", "F10", "x", "s", "Home", "Space", "Ctrl+Enter", "y", "F10", "F8"]
        aw.kiosk_pick = pick

        def check(label, argv, cwd, rundir, env=None, timeout=1800):
            self.calls.append("playwright")
            self.pw.append((argv, env))
            if self.har_after is not None:
                self.ios["har"]._ctl = self.har_after
            if self.drift is not None:
                self.svc["gangleri"] = self.drift
            if self.pw_raise:
                self.pw_raise()
            d = env["GALE_RT_OUT"]
            os.makedirs(d, exist_ok=True)
            ok = not self.pw_fail
            with open(os.path.join(d, "t3.json"), "w", encoding="utf-8") as f:
                json.dump({"ok": ok, "a": env["GALE_A"], "b": env["GALE_B"], "adapters": {"a": "relay", "b": "relay"},
                           "id": f"{env['GALE_A']}-1",
                           "steps": self.t3_steps or [{"name": "A sends to B", "ok": True, "ms": 1000},
                                     {"name": "B sends the receipt", "ok": ok, "ms": 2000,
                                      **({} if ok else {"error": f"{env['GALE_B']}: no receipt", "captures": [os.path.join(d, "A-relay.txt")]})}]}, f)
            with open(os.path.join(d, "A-relay.txt"), "w", encoding="utf-8") as f:
                f.write(f"MAIN\n{env['GALE_A']}\n")
            with open(os.path.join(d, "A-relay.png"), "wb") as f:
                f.write(b"\x89PNG")
            return {"line": None, "kind": "check", "label": label, "result": "pass" if ok else "fail", "seconds": 3,
                    "evidence": ["log: x"]}
        aw._check = check
        logdir = os.path.join(self.tmp.name, "sock")
        aw._rt_logdir = lambda: os.makedirs(logdir, exist_ok=True) or logdir

    def tearDown(self):
        lq.Probe = self.keep_probe
        for k, v in self.keep.items():
            setattr(aw, k, v)
        for k in [k for k in os.environ if k.startswith(aw.SUITE_ENV_PREFIX)]:
            os.environ.pop(k)
        os.environ.update(self.keep_env)
        aw.forget_learned()
        self.tmp.cleanup()

    def t3(self):
        rc = aw.run_t3(summary_dir=self.tmp.name, out=lambda *a: None)
        return rc, self.summary("last")

    def t2(self, **kw):
        rc = aw.run_t2(summary_dir=self.tmp.name, out=lambda *a: None, **kw)
        return rc, self.summary(kw.get("stem", "last"))

    def summary(self, stem):
        with open(os.path.join(self.tmp.name, stem + ".json"), encoding="utf-8") as f:
            return json.load(f)

    # ---- the on-air refusal ----
    def test_t3_outside_its_unit_is_refused_before_anything(self):
        aw.under_unit = lambda: False
        with self.assertRaises(aw.WalkError) as e:
            aw.run_t3(summary_dir=self.tmp.name, out=lambda *a: None)
        self.assertIn("starts only as gale-roundtrip.service", str(e.exception))
        self.assertEqual((self.calls, self.ios), ([], {}), "nothing ran and no station was reached")
        s = self.summary("last")
        self.assertEqual((s["result"], s["tier"]), ("fail", "T3"))
        self.assertIn("gale-roundtrip.service", s["first_failure"]["reason"])

    def test_the_command_says_exit_2_on_the_refusal(self):
        aw.under_unit = lambda: False
        err = io.StringIO()
        with redirect_stderr(err), redirect_stdout(io.StringIO()):
            rc = aw.main(["t3", "--summary-dir", self.tmp.name])
        self.assertEqual(rc, 2)
        self.assertIn("starts only as gale-roundtrip.service", err.getvalue())
        self.assertEqual(self.calls, [])

    def test_a_shell_is_not_the_unit(self):
        self.assertFalse(self.keep["under_unit"]())

    def test_t3_names_a_missing_value(self):
        os.environ.pop("GALE_RT_HAR_ADDR")
        with self.assertRaises(aw.WalkError) as e:
            aw.run_t3(summary_dir=self.tmp.name, out=lambda *a: None)
        self.assertIn("HAR_ADDR not given", str(e.exception))
        self.assertEqual(self.calls, [])

    # ---- the dummy load: read only, exit 2 ----
    def test_dummy_load_not_confirmed_is_refused_and_restore_still_runs(self):
        self.no_dummy = {"har"}
        rc, s = self.t3()
        self.assertEqual(rc, 2)
        self.assertNotIn("playwright", self.calls)
        self.assertEqual(s["first_failure"]["reason"], "dummy load not confirmed: har")
        self.assertEqual(s["first_failure"]["phase"], "SETUP")
        self.assertEqual([p["name"] for p in s["phases"]], ["PREFLIGHT", "SETUP", "RESTORE"])
        self.assertNotIn("home gangleri", self.calls)
        self.assertNotIn("home har", self.calls)
        self.assertFalse([c for c in self.calls if c.startswith("pick")], "SETUP changed nothing: nothing to put back")
        # Both stations were read, and nothing was asked of either but steps (run_check's dummy).
        self.assertIn("check gangleri dummy", self.calls)
        self.assertIn("check har dummy", self.calls)

    def test_the_dummy_check_reads_steps_only(self):
        ok = FakeIO("gangleri", api={"steps": {"ok": True, "steps": {"dummy_load": {"ok": True, "attested": "x", "written": "y"}}}})
        self.assertEqual(self.keep["run_check"](ok, "dummy", "")[0], "pass")
        self.assertEqual(ok.reqs, [{"cmd": "steps"}])
        no = FakeIO("gangleri", api={"steps": {"ok": True, "steps": {"dummy_load": {"ok": False, "why": "not confirmed"}}}})
        r, ev = self.keep["run_check"](no, "dummy", "")
        self.assertEqual(r, "fail")
        self.assertTrue(ev[0].startswith("dummy load not confirmed on gangleri"))
        down = FakeIO("gangleri", api={"steps": {"ok": False, "error": "the station controller isn't answering"}})
        self.assertEqual(self.keep["run_check"](down, "dummy", "")[0], "fail")

    def test_the_ale_check_reads_the_ale_answer_row_from_steps(self):
        row = lambda **d: FakeIO("gangleri", api={"steps": {"ok": True, "steps": {"dummy_load": {"ok": True}, "ale_answer": d}}})
        ok = row(ok=True, applies=True, granted=["amateur"], services=["amateur"])
        self.assertEqual(self.keep["run_check"](ok, "ale", "")[0], "pass")
        self.assertEqual(ok.reqs, [{"cmd": "steps"}])
        r, ev = self.keep["run_check"](row(ok=False, applies=False, why="not applicable: the 857Draws unit"), "ale", "")
        self.assertEqual(r, "skip", "reported, not red, where the radio keys no ALE")
        self.assertIn("not applicable", ev[0])
        none = FakeIO("gangleri", api={"steps": {"ok": True, "steps": {"dummy_load": {"ok": True}}}})
        r, ev = self.keep["run_check"](none, "ale", "")
        self.assertEqual(r, "fail")
        self.assertIn("no ale_answer row", ev[0])

    def test_the_plan_check_needs_every_worked_park_and_send_channel_in_the_cores_plan(self):
        svcs = {"ok": True, "services": [{"service": "bravo", "worked": True, "park_channel": "QPARK"},
                                         {"service": "alpha", "worked": False, "park_channel": "QOFF"}]}
        ctl = {"send_channel": {"bravo": "QSEND"}}
        full = FakeIO("gangleri", api={"services_list": svcs, "channels_list": {"channels": [
            {"name": "QPARK", "service": "bravo", "held": True}, {"name": "QSEND", "service": "bravo", "held": True}]}}, ctl=ctl)
        self.assertEqual(self.keep["run_check"](full, "plan", "")[0], "pass")
        # the T3 failure of 2026-11-30: an empty plan (the table of record's rows listed, not held)
        empty = FakeIO("gangleri", api={"services_list": svcs, "channels_list": {"channels": [
            {"name": "QPARK", "service": "bravo", "held": False, "loadable": True}]}}, ctl=ctl)
        r, ev = self.keep["run_check"](empty, "plan", "")
        self.assertEqual(r, "fail")
        self.assertIn("bravo park channel", ev[0])
        other = FakeIO("gangleri", api={"services_list": svcs, "channels_list": {"channels": [
            {"name": "QPARK", "service": "alpha", "held": True}, {"name": "QSEND", "service": "bravo", "held": True}]}}, ctl=ctl)
        self.assertEqual(self.keep["run_check"](other, "plan", "")[0], "fail", "the channel is in another service")

    def test_the_ptt_check_wants_the_cores_line_to_be_the_gates(self):
        def io_(gate, core):
            return FakeIO("gangleri", api={"steps": {"ok": True, "steps": {"ptt": gate}},
                                           "keying_settings": {"ok": True, "keying": {"ptt_line": core}}})
        self.assertEqual(self.keep["run_check"](io_("rts", "RTS"), "ptt", "")[0], "pass")
        self.assertEqual(self.keep["run_check"](io_("rts", None), "ptt", "")[0], "fail", "a fresh core with no line")
        self.assertEqual(self.keep["run_check"](io_("dtr", "RTS"), "ptt", "")[0], "fail")
        self.assertEqual(self.keep["run_check"](io_(None, None), "ptt", "")[0], "pass", "a radio head keys itself")

    def test_nothing_supplies_the_dummy_load(self):
        with open(os.path.join(ROOT, "tools", "agent_walk.py"), encoding="utf-8") as f:
            src = f.read()
        t3 = src[src.index("def run_t3("):src.index("def _fold_roundtrip(")]
        self.assertNotIn("DUMMY_LOAD_WORD", src)
        self.assertNotIn("steps_confirm", src)
        self.assertNotIn("'y'", t3)
        # Two ys in the runner: the services question's, after it names what it changes; and the ALE walks'
        # (_answer_y), each after the question it names is open: ALE ANSWER, an ALE call, the end of a link.
        # Neither answers the dummy load's question.
        self.assertEqual(src.count("press('y')"), 2)
        pick = src[src.index("def pick_services("):src.index("def kiosk_pick(")]
        self.assertLess(pick.index("question_shows(t, SET_ASKS)"), pick.index("press('y')"))
        ans = src[src.index("def _answer_y("):src.index("def ale_line(")]
        self.assertLess(ans.index("question_shows(t, question)"), ans.index("press('y')"))
        callers = re.findall(r"(?<!def )_answer_y\(drv, press, ([A-Za-z_]+)\)", src)
        self.assertEqual(sorted(callers), ["ALE_ANSWER_ASKS", "question", "question"])
        # What the ALE walks type is ALE ANSWER alone: never the dummy load's answer.
        self.assertEqual(aw.ALE_ANSWER_TYPED, "ALE ANSWER")
        self.assertEqual(re.findall(r"press\(f?'text:([^']*)'\)", src), ["{ALE_ANSWER_TYPED}"])

    # ---- the named preflight checks ----
    def test_t2_runs_the_named_checks_in_order_read_only(self):
        aw.under_unit = lambda: False                 # read only: it runs anywhere
        rc, s = self.t2()
        self.assertEqual(rc, 0)
        self.assertEqual(s["tier"], "T2")
        g, h = NAMES["gangleri"], NAMES["har"]
        self.assertEqual(self.calls, ["learn", "learn"] + [
            "check gangleri manifest", "check har manifest", "check gangleri kiosk", "check har kiosk",
            "check gangleri core", "check har core", "check gangleri sis bravo", "check har sis bravo",
            "check gangleri live110a", "check har live110a", "check gangleri tables", "check har tables",
            f"check gangleri book {h} bravo", f"check har book {g} bravo",
            "check gangleri plan", "check har plan", "check gangleri ptt", "check har ptt",
            "check gangleri audio", "check har audio",
            "check har park bravo", "check gangleri dummy", "check har dummy",
            "check gangleri timesync", "check har timesync", "check gangleri arqdrop", "check har arqdrop",
            "check gangleri voice-decoders", "check har voice-decoders", "check gangleri frontend", "check har frontend",
            "check gangleri ale", "check har ale",
            "check gangleri store", "check gangleri recorded", "check gangleri munin-decode"])
        self.assertNotIn("playwright", self.calls)
        self.assertFalse([c for c in self.calls if c.startswith("home")])
        self.assertTrue(all(x.closed for x in self.ios.values()))

    def test_t2_for_one_station_never_reaches_the_other(self):
        # Alex, 2026-11-30: the T2 after --fresh on one station checks only that station
        for st, other in (("gangleri", "har"), ("har", "gangleri")):
            self.calls, self.ios = [], {}
            rc, s = self.t2(station=st)
            self.assertEqual(rc, 0, s)
            self.assertEqual(set(self.ios), {st}, "the other station's links are never opened")
            checks = [c for c in self.calls if c.startswith("check")]
            self.assertTrue(checks)
            self.assertFalse([c for c in checks if c.split()[1] != st], checks)
            self.assertIn(f"check {st} manifest", checks)
            self.assertIn(f"check {st} dummy", checks)
            self.assertIn(f"({st} only)", s["suite"])
        self.assertIn("check har park bravo", self.calls)

    def test_t2_for_one_station_takes_its_service_from_that_core(self):
        os.environ.pop("GALE_RT_SERVICE")
        self.tables["gangleri"] = [("alpha", False), ("bravo", True)]
        rc, _s = self.t2(station="gangleri")
        self.assertEqual(rc, 0)
        self.assertIn("check gangleri sis bravo", self.calls)
        self.assertEqual(set(self.ios), {"gangleri"})

    def test_t2_station_option(self):
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()) as err:
            self.assertEqual(aw.main(["t2", "--station", "uror", "--summary-dir", self.tmp.name]), 2)
        self.assertIn("--station is one of gangleri, har", err.getvalue())
        with redirect_stdout(io.StringIO()):
            self.assertEqual(aw.main(["t2", "--station", "har", "--summary-dir", self.tmp.name]), 0)
        self.assertEqual(set(self.ios), {"har"})
        self.assertEqual(aw.preflight_checks({"GANGLERI_ADDR": "a", "HAR_ADDR": "b"}, "amateur", True, ("har",)),
                         [c for c in aw.preflight_checks({"GANGLERI_ADDR": "a", "HAR_ADDR": "b"}, "amateur", True)
                          if c[0] == "har"])

    def test_without_the_env_file_s_service_it_is_the_one_both_cores_work(self):
        os.environ.pop("GALE_RT_SERVICE")
        rc, _s = self.t2()
        self.assertEqual(rc, 0)
        self.assertIn("check har park bravo", self.calls)
        rc, _s = self.t3()
        self.assertEqual(rc, 0)
        self.assertIn("pick gangleri bravo (off only)", self.calls)
        self.assertEqual(self.pw[0][1]["GALE_RT_SERVICE"], "bravo")

    def test_no_one_service_on_both_is_refused_before_the_first_check(self):
        os.environ.pop("GALE_RT_SERVICE")
        for har in ([("alpha", True), ("bravo", True)], [("alpha", False), ("bravo", False)]):
            self.calls, self.tables["har"] = [], har
            rc, s = self.t2()
            self.assertEqual(rc, 2)
            self.assertEqual(self.calls, ["learn", "learn"])
            self.assertIn("SERVICE in the env file", s["first_failure"]["reason"])
            self.calls = []
            rc, s = self.t3()
            self.assertEqual(rc, 2)
            self.assertFalse([c for c in self.calls if c.startswith(("check", "pick", "playwright"))])
            self.assertIn("SERVICE in the env file", s["first_failure"]["reason"])

    def test_a_service_that_does_not_send_is_not_the_run_s(self):
        # alpha is worked on both stations, but har's table does not let it send: bravo is the one.
        ios = {st: FakeIO(st, api={"services_list": {"ok": True, "services": [
            {"service": "alpha", "worked": True, "transmit": st == "gangleri"},
            {"service": "bravo", "worked": True, "transmit": True}]}}) for st in aw.RT_PAIR}
        self.assertEqual(aw.rt_service(ios, {}), "bravo")
        self.assertEqual(aw.rt_service(ios, {"SERVICE": "charlie"}), "charlie", "the env file names it")

    def test_t2_names_the_service_from_the_env_file(self):
        os.environ["GALE_RT_SERVICE"] = "charlie"
        for st in ("gangleri", "har"):
            self.tables[st] = [x for x in self.tables[st] if x[0] != "bravo"] + [("charlie", True)]
        self.t2()
        self.assertIn("check har park charlie", self.calls)

    def test_t2_refusal_keeps_the_original_finding_and_names_the_remaining_pair(self):
        station = FakeIO("har")
        station.ctl_call = mock.Mock(side_effect=[
            {"ok": True, "written": [{"addr": addr, "what": "IPO"}]} for addr in ("0148", "0110")])
        station.host = mock.Mock(return_value=(0, ""))
        check = aw.run_check

        def with_drift(io_, name, arg):
            if name == "frontend" and io_.station == "har":
                return self.keep["run_check"](station, name, arg)
            return check(io_, name, arg)

        lines = []
        with mock.patch.object(aw, "run_check", with_drift):
            self.assertEqual(aw.run_t2(summary_dir=self.tmp.name, out=lines.append), 2)
        self.assertTrue(any(line.startswith("FINDING har") and "0148 IPO" in line for line in lines), lines)
        self.assertTrue(any("0110 IPO" in line for line in lines), lines)
        self.assertIn("REFUSED: T2", lines[-1])

    def test_failed_station_state_refuses_before_trip(self):
        self.fail_check = ("har", "kiosk")
        for tier in ("t2", "t3"):
            lines = []
            rc = getattr(aw, "run_" + tier)(summary_dir=self.tmp.name, out=lines.append)
            self.assertEqual(rc, 2)
            self.assertTrue(lines[0].startswith(f"REFUSED: {tier.upper()}: "), lines)
            self.assertEqual(lines[0], lines[-1])
            self.assertIn("kiosk", lines[0])
            self.assertNotIn("playwright", self.calls)
            self.assertFalse(any(c.startswith("home ") for c in self.calls))
            self.assertFalse(any(c.startswith("pick ") for c in self.calls))

    def test_t2_stops_at_the_first_failed_check(self):
        self.fail_check = ("har", "kiosk")
        rc, s = self.t2()
        self.assertEqual(rc, 2)
        self.assertEqual(self.calls[-1], "check har kiosk")
        self.assertEqual((s["first_failure"]["phase"], s["first_failure"]["step"]), ("PREFLIGHT", "kiosk"))

    def test_t2_preflight_stem_for_the_unit(self):
        rc, s = self.t2(stem="preflight")
        self.assertEqual(rc, 0)
        self.assertFalse(os.path.exists(os.path.join(self.tmp.name, "last.json")))
        self.assertTrue(os.path.exists(os.path.join(self.tmp.name, "preflight.txt")))

    def test_t2_names_a_missing_value(self):
        os.environ.pop("GALE_RT_GANGLERI_ADDR")
        with self.assertRaises(aw.WalkError) as e:
            self.t2()
        self.assertIn("GANGLERI_ADDR not given", str(e.exception))
        rc, _ = self.t2(variables={"GANGLERI_ADDR": "QQ9GANG"})
        self.assertEqual(rc, 0)

    def test_a_failed_preflight_in_t3_touches_no_screen_but_restore_runs(self):
        self.fail_check = ("gangleri", "core")
        rc, s = self.t3()
        self.assertEqual(rc, 2)
        self.assertNotIn("check gangleri dummy", self.calls)
        self.assertNotIn("playwright", self.calls)
        self.assertEqual([p["name"] for p in s["phases"]], ["PREFLIGHT", "RESTORE"])
        self.assertEqual(s["restore"]["before"], None)

    # ---- t3's round trip and RESTORE ----
    def test_t3_hands_the_test_both_relays_and_both_apis(self):
        rc, s = self.t3()
        self.assertEqual(rc, 0, s)
        argv, env = self.pw[0]
        self.assertEqual(argv[argv.index("--grep") + 1], aw.T3_TEST)
        self.assertIn("--timeout", argv)
        self.assertEqual((env["GALE_A_RELAY"], env["GALE_B_RELAY"]), (self.ios["gangleri"].kiosk, self.ios["har"].kiosk))
        self.assertEqual((env["GALE_A_API"], env["GALE_B_API"]), (str(self.ios["gangleri"].port), str(self.ios["har"].port)))
        self.assertEqual((env["GALE_A"], env["GALE_B"]), (NAMES["gangleri"], NAMES["har"]))
        self.assertEqual(env["GALE_A_URL"], env["GALE_B_URL"])
        self.assertEqual(env["GALE_A_URL"] + "/", aw.KIOSK_ORIGIN)
        self.assertEqual(env["GALE_RT_SERVICE"], "bravo")
        self.assertNotIn("GALE_RT_WAIT_MS", {k for k in env if k not in os.environ}, "the test holds its own 60 s")
        # Home on both; A set to the run's service alone and its park checked; the trip; then RESTORE
        # homes A and B and puts nothing back (ROADMAP 4.1 rule 12: the setup stays).
        order = [c for c in self.calls if c.startswith(("home", "pick", "playwright", "check gangleri park"))]
        self.assertEqual(order, ["home gangleri", "home har", "pick gangleri bravo (off only)", "check gangleri park bravo",
                                 "playwright", "home gangleri", "home har"])
        self.assertEqual([p["name"] for p in s["phases"]],
                         ["PREFLIGHT", "SETUP", "both ways, both kiosks through their relays (relay -> relay)", "playwright",
                          aw.ORDER_TO_AIR, "RESTORE"])
        self.assertEqual(s["restore"]["result"], "pass")
        self.assertEqual(self.svc, {"gangleri": "bravo", "har": "bravo"}, "as SETUP left them: rule 12, no put-back")

    # ---- Har's order to air: measured from the run's own sends, never a gate ----
    OLD = {"order": "2026-12-01T00:59:00.000Z", "gate_end": "2026-12-01T00:59:00.300Z"}
    NEW = {"order": "2026-12-01T01:00:00.000Z", "gate_end": "2026-12-01T01:00:00.320Z",
           "send_start": "2026-12-01T01:00:00.330Z", "send_end": "2026-12-01T01:00:03.200Z",
           "ptt_on": "2026-12-01T01:00:01.010Z", "ptt_off": "2026-12-01T01:00:03.150Z", "audio_s": 1.568}

    def test_t3_records_har_s_order_to_air_for_the_run_s_sends_only(self):
        self.ctl["har"] = {"last": [{"result": "keyed", "unit_times": self.OLD}]}
        self.har_after = {"last": [{"result": "keyed", "unit_times": self.NEW}, {"result": "keyed", "unit_times": self.OLD},
                                   {"result": "refused", "why": "no unit times"}]}
        rc, s = self.t3()
        self.assertEqual(rc, 0, s)
        p = next(p for p in s["phases"] if p["name"] == aw.ORDER_TO_AIR)
        self.assertEqual(p["result"], "pass")
        self.assertEqual([x["order"] for x in s["order_to_air"]], [self.NEW["order"]], "the send before the run is not counted")
        self.assertEqual(s["order_to_air"][0]["ptt_on"], 1010)
        with open(os.path.join(self.tmp.name, "last.txt"), encoding="utf-8") as f:
            t = f.read()
        self.assertIn("total, order to PTT on: 1010 ms; order to audio start: not in the tx line", t)
        self.assertIn("draws-send copy's end: not logged", t)

    def test_t3_shows_har_s_ale_answer_frames_this_run_s_else_the_newest_before_it(self):
        """Har's answer frames (status.ale.last, role called, unit_times; docs/station-controller.md, "The called
        station's answer on a radio head"), one line each, measured only."""
        ans = lambda ut, result="linked": {"role": "called", "result": result, "to": "TESTGA1", "unit_times": ut}
        self.ctl["har"] = {"last": [], "ale": {"last": [ans(self.OLD)]}}
        self.har_after = {"last": [], "ale": {"last": [ans(self.NEW, "released"), ans(self.NEW), ans(self.OLD),
                                                       {"role": "caller", "result": "linked", "unit_times": self.OLD}]}}
        rc, s = self.t3()
        self.assertEqual(rc, 0, s)
        p = next(p for p in s["phases"] if p["name"] == aw.ORDER_TO_AIR)
        labels = [x["label"] for x in p["steps"]]
        self.assertEqual(p["result"], "pass")
        self.assertEqual(labels[1:], ["ALE answer frame ordered 2026-12-01T01:00:00.000Z (Har): attestation read back +320 ms, "
                                      "draws-send started +330 ms, PTT on (the Pi) +1010 ms, draws-send ended +3200 ms; the "
                                      "Pi's PTT off to draws-send's end 50 ms"], "this run's answer, once, not the one before")
        self.assertEqual([x["order"] for x in s["order_to_air_answers"]], [self.NEW["order"]])
        # None this run: said, and the newest before it shown as such.
        self.ctl["har"] = {"last": [], "ale": {"last": [ans(self.NEW), ans(self.OLD)]}}
        self.har_after = self.ctl["har"]
        rc, s = self.t3()
        p = next(p for p in s["phases"] if p["name"] == aw.ORDER_TO_AIR)
        labels = [x["label"] for x in p["steps"]]
        self.assertEqual(labels[1], "no ALE answer frame through the 857Draws unit in this run")
        self.assertTrue(labels[2].startswith("ALE answer frame ordered 2026-12-01T01:00:00.000Z (Har), before this run: "), labels[2])
        self.assertEqual(len(labels), 3)

    def test_t3_order_to_air_never_fails_the_run(self):
        self.ctl["har"] = {"last": []}
        rc, s = self.t3()
        self.assertEqual(rc, 0, s)
        p = next(p for p in s["phases"] if p["name"] == aw.ORDER_TO_AIR)
        self.assertEqual((p["result"], [x["label"] for x in p["steps"]]),
                         ("pass", ["no send through the 857Draws unit in this run",
                                   "no ALE answer frame through the 857Draws unit in this run"]))

        class Broken:
            def ctl_status(self):
                raise OSError("no socket")
        s = aw._tier_summary("T3", "x")
        p = aw.record_order_to_air(s, Broken(), None, 0, out=lambda *a: None)
        self.assertEqual(p["result"], "pass")
        self.assertIn("not read: har gale-rx status (OSError: no socket)", p["steps"][0]["label"])
        self.assertIsNone(aw.unit_orders_now(Broken()))

    # ---- link quality (#190): an over-the-air miss with the stations' own evidence is logged, not failed ----
    GATE = "burst 306 block 0 below the quality gate (block quality 2.5 dB, threshold 2.75 dB): delivery ends after 0 bytes"
    REJECTED = {"bursts": [{"burst": 306, "rate": 600, "bytes": 0, "verdict": "missing-verdict", "wall": 1}],
                "carriers": 1, "gate": {"306": GATE}}

    def test_t3_inbox_timeout_flat_count_new_keyed_send_keeps_reason_and_times(self):
        self.pw_fail = True
        self.t3_steps = [
            {"name": "leg 1: A sends to B", "ok": True, "ms": 2000, "before": {"key_used": 5, "payloads": {}}, "start_ms": 1000},
            {"name": "leg 1: A's outbox follows the core", "ok": True, "ms": 11000,
             "after": {"key_used": 5, "payloads": {"123456abcdef": "keyed"}}},
            {"name": "leg 1: B's inbox shows it", "ok": False, "ms": 60000, "end_ms": 74000,
             "error": "B: the core has A-1 in: not within 60000 ms"}]
        FakeProbe.windows = {"har": self.REJECTED}
        rc, s = self.t3()
        self.assertEqual(rc, 0)
        self.assertIn("gangleri to har: T3 leg 1", s["link_quality"][0])
        with open(os.path.join(self.tmp.name, "last.txt"), encoding="utf-8") as f:
            log = f.read()
        for part in ("reason: B: the core has A-1 in: not within 60000 ms", "(2 s)", "(11 s)", "(60 s)", "(73 s)"):
            self.assertIn(part, log)

    def receipt_miss(self, used=6):
        self.pw_fail = True
        self.t3_steps = [
            {"name": "leg 1: B sends the receipt", "ok": True, "ms": 1000, "before": {"key_used": 5}, "start_ms": 1000},
            {"name": "leg 1: B's core has the receipt out", "ok": True, "ms": 1000, "after": {"key_used": used}},
            {"name": "leg 1: A's outbox shows the receipt", "ok": False, "ms": 60000, "end_ms": 63000,
             "error": "A: the core has the receipt for A-1: not within 60000 ms", "captures": []}]

    def test_t3_receipt_rejected_below_the_quality_gate_is_link_quality_and_passes(self):
        self.receipt_miss()
        FakeProbe.windows = {"gangleri": self.REJECTED}    # Gangleri's decoder synced and rejected it
        said = []
        rc = aw.run_t3(summary_dir=self.tmp.name, out=said.append)
        s = self.summary("last")
        self.assertEqual((rc, s["result"], s["first_failure"]), (0, "pass", None))
        self.assertEqual(len(s["link_quality"]), 1)
        got = s["link_quality"][0]
        self.assertTrue(got.startswith("LINK QUALITY (to test on air, #190): har to gangleri: T3 leg 1: the receipt "), got)
        self.assertIn("har keyed (gale-key's last key timestamp rose 5 to 6)", got)
        self.assertIn("below the quality gate (block quality 2.5 dB, threshold 2.75 dB)", got)
        self.assertIn(got, said)
        with open(os.path.join(self.tmp.name, "last.txt"), encoding="utf-8") as f:
            self.assertIn(got, f.read())

    def test_t3_a_receipt_miss_where_the_sender_did_not_key_still_fails(self):
        self.receipt_miss(used=5)                 # the last key timestamp did not move
        FakeProbe.windows = {"gangleri": self.REJECTED}
        rc, s = self.t3()
        self.assertEqual((rc, s["result"]), (1, "fail"))
        self.assertNotIn("link_quality", s)
        self.assertIn("no proof har keyed", s["first_failure"]["reason"])

    def test_t3_a_receipt_miss_with_a_decode_delivered_still_fails(self):
        self.receipt_miss()
        FakeProbe.windows = {"gangleri": {"bursts": [{"burst": 1, "rate": 600, "bytes": 127, "verdict": "accepted", "wall": 1}],
                                          "carriers": 1, "gate": {}}}   # heard, with the wrong bytes: not link quality
        rc, s = self.t3()
        self.assertEqual((rc, s["result"]), (1, "fail"))

    def test_t3_a_receipt_miss_with_the_decoder_unreadable_still_fails(self):
        self.receipt_miss()
        rc, s = self.t3()
        self.assertEqual((rc, s["result"]), (1, "fail"))

        self.assertIn("missing decoder evidence from gangleri", s["first_failure"]["reason"])

    def test_t3_carrier_without_burst_still_fails(self):
        self.receipt_miss()
        FakeProbe.windows = {"gangleri": {"bursts": [], "carriers": 1}}
        rc, s = self.t3()
        self.assertEqual(rc, 1)
        self.assertIn("gangleri logged no burst", s["first_failure"]["reason"])

    def test_t3_screen_timeout_after_receipt_still_fails(self):
        self.receipt_miss()
        self.t3_steps[-1]["error"] = "A: MSG-OUTBOX row A-1 shows the receipt: not within 60000 ms"
        FakeProbe.windows = {"gangleri": self.REJECTED}
        self.assertEqual(self.t3()[0], 1)
        self.assertIsNone(FakeProbe.read)

    def test_t3_a_step_that_is_not_an_air_wait_still_fails_with_the_evidence_there(self):
        self.pw_fail = True
        self.t3_steps = [{"name": "leg 1: A sends to B", "ok": False, "ms": 10, "error": "no y", "captures": []}]
        FakeProbe.windows = {"gangleri": self.REJECTED, "har": self.REJECTED}
        rc, s = self.t3()
        self.assertEqual((rc, s["result"]), (1, "fail"))

    def test_t3_leg_two_cannot_borrow_the_first_legs_key_or_decoder_window(self):
        self.receipt_miss()
        self.t3_steps[-1:] = [
            {"name": "leg 2: A sends to B", "ok": True, "ms": 1000, "before": {"key_used": 6}, "start_ms": 80000},
            {"name": "leg 2: A's outbox follows the core", "ok": True, "ms": 1000, "after": {"key_used": 6}},
            {"name": "leg 2: B's inbox shows it", "ok": False, "ms": 60000, "end_ms": 142000,
             "error": "A: the core has B-1 in: not within 60000 ms"}]
        FakeProbe.windows = {"gangleri": {"bursts": [dict(self.REJECTED["bursts"][0], wall=81)]}}
        self.assertEqual(self.t3()[0], 1)
        self.t3_steps[-2]["after"]["key_used"] = 7
        rc, s = self.t3()
        self.assertEqual(rc, 0, s)
        self.assertEqual(FakeProbe.read, ("gangleri", 80, 142))
        self.assertIn("har to gangleri: T3 leg 2: the message", s["link_quality"][0])

    def test_the_grep_names_exactly_the_t3_test(self):
        with open(os.path.join(aw.GALE_WEB, "e2e-roundtrip", "roundtrip.spec.ts"), encoding="utf-8") as f:
            titles = [ln.split("'")[1] for ln in f if ln.startswith("test(") and "'" in ln.split("(")[1][:2]]
        hits = [t for t in titles if aw.T3_TEST in t]
        self.assertEqual(len(hits), 1, titles)
        self.assertTrue(hits[0].startswith("T3:"))

    def test_a_failed_trip_still_restores(self):
        self.pw_fail = True
        rc, s = self.t3()
        self.assertEqual(rc, 1)
        self.assertEqual(self.calls[-2:], ["home gangleri", "home har"])
        self.assertEqual(s["first_failure"]["step"], "B sends the receipt")
        self.assertEqual(s["restore"]["result"], "pass")

    def test_restore_puts_nothing_back_and_records_what_the_trip_left(self):
        # ROADMAP 4.1 rule 12: the setup stays until Alex says otherwise; RESTORE only records it.
        self.drift = "alpha"
        rc, s = self.t3()
        self.assertEqual(rc, 0, s)
        self.assertFalse([c for c in self.calls if c.startswith("pick") and "off only" not in c], self.calls)
        self.assertEqual(s["restore"]["result"], "pass")
        self.assertEqual(self.svc["gangleri"], "alpha")
        steps = [x["label"] for p in s["phases"] if p["name"] == "RESTORE" for x in p["steps"]]
        self.assertNotIn("services put back", steps)
        self.assertIn("services read", steps)

    def test_a_setup_that_cannot_set_the_services_stops_before_the_trip(self):
        self.pick_fails = {("gangleri", "setup")}
        rc, s = self.t3()
        self.assertEqual(rc, 1)
        self.assertNotIn("playwright", self.calls)
        self.assertNotIn("check gangleri park bravo", self.calls)
        self.assertEqual(s["first_failure"]["phase"], "SETUP")
        self.assertIn("no y", s["first_failure"]["reason"])
        self.assertNotIn("pick gangleri alpha bravo", self.calls, "RESTORE puts nothing back (rule 12)")

    def test_a_park_that_did_not_take_stops_before_the_trip(self):
        self.fail_check = ("gangleri", "park")
        rc, s = self.t3()
        self.assertEqual(rc, 1)
        self.assertNotIn("playwright", self.calls)
        self.assertEqual((s["first_failure"]["phase"], s["first_failure"]["step"]), ("SETUP", "park bravo"))
        self.assertEqual(self.svc["gangleri"], "bravo", "SETUP's edit stays (rule 12)")

    def test_a_station_name_that_is_not_its_address_stops_before_the_trip(self):
        # bravo's table names no identity file here: the station sends from its call, which must be its address.
        # T2's identity check finds it before anything is set up.
        self.names["gangleri"] = "QQ9OTHER"
        rc, s = self.t3()
        self.assertEqual(rc, 2)
        self.assertNotIn("playwright", self.calls)
        self.assertEqual((s["first_failure"]["phase"], s["first_failure"]["step"]), ("PREFLIGHT", aw.mask(f"identity {len(NAMES['gangleri'])} chars bravo")))

    def test_the_address_compared_is_the_one_the_core_sends_from_in_the_run_service(self):
        # Gangleri's shape: its call is not an address of the run's service, whose table names an identity
        # file holding two addresses; the core sends from the first (any @ taken off). Another service's
        # file does not count.
        self.names["gangleri"] = "QQ0STA"
        self.identities["gangleri"] = [
            {"service": "alpha", "file_found": True, "addresses": ["QQ9ALFA"]},
            {"service": "bravo", "file_found": True, "addresses": [NAMES["gangleri"] + "@", "QQ9SPARE"]}]
        rc, s = self.t3()
        self.assertEqual(rc, 0, s)
        _argv, env = self.pw[0]
        self.assertEqual((env["GALE_A"], env["GALE_A_ADDR"]), ("QQ0STA", NAMES["gangleri"]), "the call for the frame, the address for To")
        self.assertEqual((env["GALE_B"], env["GALE_B_ADDR"]), (NAMES["har"], NAMES["har"]))
        step = next(x for p in s["phases"] if p["name"] == "SETUP" for x in p["steps"]
                    if x["label"] == "station address" and x.get("station") == "gangleri")
        self.assertIn("QQ9SPARE", step["evidence"][0], "its other address is named, not compared")

    def test_status_station_is_never_taken_for_an_address_that_differs(self):
        # The T3 run of 20261130T162549Z: status.station is the call, the run service's identity file another address.
        self.names["gangleri"] = "QQ0STA"
        self.identities["gangleri"] = [{"service": "bravo", "file_found": True, "addresses": ["QQ9NOTIT"]}]
        rc, s = self.t3()
        self.assertEqual(rc, 2)
        self.assertNotIn("playwright", self.calls)
        self.assertEqual(s["first_failure"]["step"], aw.mask(f"identity {len(NAMES['gangleri'])} chars bravo"))

    def test_setup_s_address_step_reads_the_run_service_s_address(self):
        # SETUP reads it again after SETUP changed the station: the step itself, on a core whose call is not
        # the run service's address.
        ask = lambda r: {"status": {"ok": True, "station": "QQ0STA"},
                         "identity_get": {"ok": True, "identities": [{"service": "bravo", "file_found": True,
                                                                       "addresses": ["QQ9GANG@", "QQ9SPARE"]}]}}[r["cmd"]]
        step, call, addr = aw.address_step(ask, "bravo", "QQ9GANG", "GALE_RT_GANGLERI_ADDR", "gangleri")
        self.assertEqual((step["label"], step["result"], call, addr), ("station address", "pass", "QQ0STA", "QQ9GANG"))
        self.assertIn("QQ9SPARE", step["evidence"][0])
        step, _, _ = aw.address_step(ask, "bravo", "QQ0STA", "GALE_RT_GANGLERI_ADDR", "gangleri")
        self.assertEqual(step["result"], "fail", "the call is not the address bravo sends from")

    def test_an_identity_file_that_is_not_there_is_no_address(self):
        self.identities["gangleri"] = [{"service": "bravo", "file_found": False, "addresses": []}]
        rc, s = self.t3()
        self.assertEqual(rc, 2)
        self.assertEqual(s["first_failure"]["step"], aw.mask(f"identity {len(NAMES['gangleri'])} chars bravo"))
        self.assertIn("its table names an identity file, and it resolves no address", s["first_failure"]["reason"])


    def test_sigint_mid_trip_restores_and_exits_3(self):
        before = signal.getsignal(signal.SIGINT)     # ignored when a shell started this in the background
        self.pw_raise = lambda: os.kill(os.getpid(), signal.SIGINT)
        rc, s = self.t3()
        self.assertEqual(rc, 3)
        self.assertEqual(s["first_failure"]["reason"], "interrupted")
        self.assertEqual(self.calls[-2:], ["home gangleri", "home har"])
        self.assertEqual(s["restore"]["result"], "pass")
        self.assertIs(signal.getsignal(signal.SIGINT), before, "the handler is put back")

    def test_sigterm_mid_trip_restores_and_exits_3(self):
        self.pw_raise = lambda: os.kill(os.getpid(), signal.SIGTERM)
        rc, s = self.t3()
        self.assertEqual(rc, 3)
        self.assertEqual(s["first_failure"]["reason"], "interrupted")
        self.assertEqual(self.calls[-2:], ["home gangleri", "home har"])

    def test_a_kiosk_that_will_not_come_home_fails_restore(self):
        def home(io_, out=print):
            self.calls.append(f"home {io_.station}")
            if "playwright" in self.calls:
                raise aw.DriverError("the kiosk did not come home to MAIN, Operate in 60 s")
            return []
        aw.kiosk_home = home
        rc, s = self.t3()
        self.assertEqual(rc, 1)
        self.assertEqual(s["restore"]["result"], "fail")
        self.assertEqual(self.calls[-2:], ["home gangleri", "home har"], "the other station is still brought home")

    def test_what_the_trip_wrote_is_masked_and_no_picture_is_kept(self):
        aw.learn_values([NAMES["gangleri"], NAMES["har"]])
        self.pw_fail = True
        rc, s = self.t3()
        rundir = s["logs"][0]
        written = []
        for root, _d, files in os.walk(rundir):
            written += [os.path.join(root, f) for f in files]
        self.assertFalse([f for f in written if f.endswith(".png")])
        for f in written:
            with open(f, encoding="utf-8") as fh:
                text = fh.read()
            for n in NAMES.values():
                self.assertNotIn(n, text, f)
        with open(os.path.join(self.tmp.name, "last.txt"), encoding="utf-8") as f:
            self.assertNotIn(NAMES["har"], f.read())


class Reworded(unittest.TestCase):
    """Issue #139: the walker reads gale-web's screens by tag (design point 9), so a sheet that rewords what it reads
    leaves it recognising each screen. The entries reworded here are ones the walker once matched by their English
    words: the layer badge, SETTINGS' ALE answers line, and MAIN's ALE link line. The stand-in kiosk draws the
    reworded sheet's words, and writes TEXT_JS's [tags] section itself."""
    REWORD = {"layer.operate": "Operating", "layer.station": "Station set-up", "settings-ale.before": "Answer ALE calls: ",
              "main-ale-up.lead": "ALE link established", "main-ale-role.caller": "called from here"}
    PEER = "TESTB1"

    def setUp(self):
        import shutil
        self.web = tempfile.mkdtemp(dir=os.environ.get("TMPDIR") or None)
        self.addCleanup(shutil.rmtree, self.web, True)
        shutil.copytree(os.path.join(gale_sheet.WEB, "sheets"), os.path.join(self.web, "sheets"))
        shutil.copytree(os.path.join(gale_sheet.WEB, "lang"), os.path.join(self.web, "lang"))
        os.makedirs(os.path.join(self.web, "src"))
        shutil.copy(os.path.join(gale_sheet.WEB, "src", "sheet.ts"), os.path.join(self.web, "src", "sheet.ts"))
        done = set()
        for path in sorted(__import__("glob").glob(os.path.join(self.web, "lang", "en", "*", "*.json"))):
            with open(path, encoding="utf-8") as f:
                doc = json.load(f)
            hit = [t for t in self.REWORD if t in doc.get("text", {})]
            for t in hit:
                self.assertNotEqual(doc["text"][t], self.REWORD[t])
                doc["text"][t] = self.REWORD[t]
                done.add((os.path.basename(os.path.dirname(path)), t))
            if hit:
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(doc, f)
        self.assertEqual(len(done), 2 * len(self.REWORD), "each entry reworded in both profiles")
        old = gale_sheet.WEB
        self.addCleanup(setattr, gale_sheet, "WEB", old)
        gale_sheet.WEB = self.web   # the walker's sheet is the one the kiosk draws: deploy packs them together
        if hasattr(aw, "_REFUSALS"):
            self.addCleanup(aw._REFUSALS.clear)
            aw._REFUSALS.clear()
        for name, value in (("ARM_S", 0), ("ALE_LINE_S", 1)):
            self.addCleanup(setattr, aw, name, getattr(aw, name))
            setattr(aw, name, value)

    def w(self, tag, slots=None):
        return gale_sheet.words(tag, slots, web=self.web)

    class Kiosk:
        """MAIN and SETTINGS (frame/parts.tsx, parity/Settings.tsx, screens/main/link.ts) and the core's steps."""

        def __init__(self, t, screen="MAIN", layer="station"):
            self.t, self.screen, self.layer, self.station, self.pressed = t, screen, layer, "har", []

        def api(self, req):
            assert req["cmd"] == "steps", req
            return {"ok": True, "steps": {"ale_answer": {"ok": True, "applies": True}}}

        def do(self, req):
            if req["op"] == "keys":
                k = req["keys"][0]
                self.pressed.append(k)
                if k == "F8":
                    self.layer = "operate" if self.layer == "station" else "station"
                elif k == "F10":
                    self.screen = "MAIN"
                elif k == "x" and self.screen == "MAIN" and self.layer == "station":
                    self.screen = "SETTINGS"
                return {}
            return {"text": self.text()}

        def text(self):
            w, peer = self.t.w, self.t.PEER
            layer = f"layer.{self.layer}"
            els = [("screen-id", "", "", self.screen), ("layer", layer, "", w(layer))]
            if self.screen == "SETTINGS":
                line = w("settings-ale.before") + w("settings-ale.on") + w("settings-ale.after.off")
                els += [("settings-ale", "", "", line), ("", "settings-ale.on", "settings-ale", w("settings-ale.on"))]
            else:
                line = w("main-ale-up", {"lead": w("main-ale-up.lead"), "peer": peer, "role": w("main-ale-role.caller"),
                                         "where": w("main-ale-where", {"channel": "N1", "service": "svc"}),
                                         "since": w("main-ale-up.since", {"time": "15:00:10Z"})})
                els.append(("main-ale-up", "main-ale-up", "main-ale", line))
            lines = [x[3] for x in els]
            tags = ["  " + json.dumps({"t": tid, "x": tag, "in": parent, "row": "", "rid": None, "st": None, "sel": False,
                                       "s": words}) for tid, tag, parent, words in els]
            return "\n".join(lines + ["[tags]"] + tags) + "\n"

    def test_the_layer_badge_reworded_still_brings_the_kiosk_home(self):
        k = self.Kiosk(self, screen="SETTINGS", layer="station")
        self.assertIn(self.REWORD["layer.station"], k.text())
        self.assertEqual(aw.go_home(k), ["F10", "F8"])
        self.assertEqual((k.screen, k.layer), ("MAIN", "operate"))

    def test_the_ale_answers_line_reworded_still_reads_on(self):
        k = self.Kiosk(self, layer="operate")
        got, keys = aw.ale_answers_walk(k, k)
        self.assertEqual(got, "ON")
        self.assertEqual(keys, ["F8", "F10", "x", "F10", "F8"])

    def test_main_s_link_line_reworded_still_reads_the_link_up(self):
        k = self.Kiosk(self, layer="operate")
        shown, line, keys = aw.main_link_walk(k, k, "up", self.PEER, "this station called", cap_s=1)
        self.assertIn(self.REWORD["main-ale-up.lead"], line)
        self.assertEqual((shown["state"], shown["peer"], shown["role"], shown["channel"], shown["service"]),
                         ("up", self.PEER, "this station called", "N1", "svc"))
        self.assertEqual(keys, [])


class AleLine(unittest.TestCase):
    def test_the_ale_answers_line_reads_by_the_entry_its_word_draws(self):
        """SETTINGS' ALE answers line (parity/Settings.tsx settings-ale) is read by the entry its state word names
        (settings-ale.on or .off), in either profile's words, as 'ON' or 'off'; no line reads None."""
        for p in gale_sheet.profiles():
            for tag, want in (("settings-ale.on", "ON"), ("settings-ale.off", "off")):
                word = gale_sheet.words(tag, profile=p)
                els = [{"tid": "settings-ale", "text": gale_sheet.words("settings-ale.before", profile=p) + word},
                       {"tid": "", "id": tag, "in": "settings-ale", "text": word}]
                self.assertEqual(aw.ale_line(frame_screen("SETTINGS", "Station setup", els)), want, (p, tag))
        self.assertIsNone(aw.ale_line(frame_screen("SETTINGS", "Station setup")))
        # The same words in the radio silence line are not the ALE answers line.
        other = [{"tid": "", "id": "settings-emcon.on", "in": "settings-emcon", "text": W("settings-emcon.on")}]
        self.assertIsNone(aw.ale_line(frame_screen("SETTINGS", "Station setup", other)))


class Groups(unittest.TestCase):
    """_check runs its command in a group of its own: an interrupt stops what it started, too."""

    def test_an_interrupt_stops_the_grandchildren(self):
        tmp = tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR"))
        self.addCleanup(tmp.cleanup)
        pidf = os.path.join(tmp.name, "pid")

        def interrupt(_sig, _frame):                 # as t3's handler: SIGTERM becomes an interrupt
            raise KeyboardInterrupt
        self.addCleanup(signal.signal, signal.SIGTERM, signal.signal(signal.SIGTERM, interrupt))
        t = threading.Timer(1.0, lambda: os.kill(os.getpid(), signal.SIGTERM))
        t.start()
        with self.assertRaises(KeyboardInterrupt):
            aw._run_group(["bash", "-c", f"sleep 60 & echo $! > {pidf}; wait"], tmp.name, timeout=30)
        with open(pidf, encoding="utf-8") as f:
            pid = int(f.read())
        time.sleep(0.2)
        with self.assertRaises(ProcessLookupError, msg="the grandchild still runs"):
            os.kill(pid, 0)

    def test_a_command_s_output_and_exit(self):
        self.assertEqual(aw._run_group(["bash", "-c", "echo hi; exit 3"], ROOT), (3, "hi\n"))


class Home(unittest.TestCase):
    """The home step: Escape on a question, F10 off MAIN, F8 to Operate; never y, Enter or a letter."""

    class Kiosk:
        def __init__(self, screen, layer, question=False, stuck=False):
            self.screen, self.layer, self.question, self.stuck, self.pressed = screen, layer, question, stuck, []

        def text(self):
            return frame_screen(self.screen, self.layer, question_els("Dummy load confirmed?") if self.question else ())

        def do(self, req):
            if req["op"] in ("peek", "text"):
                return {"text": self.text()}
            k = req["keys"][0]
            self.pressed.append(k)
            assert k in ("Escape", "F10", "F8"), k
            if self.stuck:
                return {}
            if self.question:
                if k not in ("F10", "F8"):
                    self.question = False
            elif k == "F10":
                self.screen = "MAIN"
            elif k == "F8":
                self.layer = "Operate" if self.layer == "Station setup" else "Station setup"
            return {}

    def test_from_steps_with_a_question_open(self):
        k = self.Kiosk("STEPS", "Station setup", question=True)
        self.assertEqual(aw.go_home(k), ["Escape", "F10", "F8"])
        self.assertEqual((k.screen, k.layer, k.question), ("MAIN", "Operate", False))
        self.assertNotIn("y", k.pressed)

    def test_from_steps(self):
        self.assertEqual(aw.go_home(self.Kiosk("STEPS", "Station setup")), ["F10", "F8"])

    def test_already_home_presses_nothing(self):
        self.assertEqual(aw.go_home(self.Kiosk("MAIN", "Operate")), [])

    def test_a_screen_that_will_not_come_home_is_named(self):
        with self.assertRaises(aw.DriverError) as e:
            aw.go_home(self.Kiosk("STEPS", "Station setup", stuck=True), cap_s=1)
        self.assertIn("did not come home to MAIN, Operate", str(e.exception))
        self.assertIn("stayed on STEPS", str(e.exception))

    def test_the_kiosk_driver_sends_only_the_relay_s_two_calls(self):
        sent = []

        class Cdp:
            def eval(self, expr, **kw):
                sent.append("Runtime.evaluate")
                return frame_screen("STEPS", "Station setup") if len(sent) < 3 else frame_screen("MAIN", "Operate")

            def call(self, method, params=None, **kw):
                sent.append(method)
                return {}
        drv = aw.KioskHome(Cdp())
        aw.go_home(drv)
        self.assertEqual(set(sent), {"Runtime.evaluate", "Input.dispatchKeyEvent"})
        with open(os.path.join(aw.GALE_WEB, "kiosk", "gale-kiosk-walk-relay"), encoding="utf-8") as f:
            relay = f.read()
        for m in set(sent):
            self.assertIn(f"'{m}'", relay, "the relay lets it through")


class Ready(unittest.TestCase):
    def test_no_key_before_the_page_is_linked(self):
        class Cdp:
            def __init__(self, links):
                self.links, self.calls = list(links), []

            def eval(self, expr, **kw):
                return self.links.pop(0) if len(self.links) > 1 else self.links[0]

            def call(self, method, params=None, **kw):
                self.calls.append(method)
        c = Cdp(["down", None, "up"])
        aw.kiosk_ready(c, timeout=5)
        with self.assertRaises(aw.DriverError) as e:
            aw.kiosk_ready(Cdp(["down"]), timeout=0.5)
        self.assertIn("not linked to the core (link down)", str(e.exception))
        self.assertEqual(c.calls, [])


class Editor:
    """Station A's kiosk as the services editor answers the stage 3 suite's keys (Services.tsx, settings
    acts.ts askServices), and its core (services_list, settings_list); y applies what was picked."""

    def __init__(self, rows, worked, question_lies=False, y_does_nothing=False):
        self.rows = rows                      # [(service, display name)]
        self.worked = set(worked)
        self.picked, self.screen, self.layer, self.sel, self.open, self.question = None, "MAIN", "Operate", None, False, None
        self.question_lies, self.y_does_nothing, self.pressed = question_lies, y_does_nothing, []
        self.station, self.reqs = "gangleri", []

    # the core
    def api(self, req):
        self.reqs.append(req["cmd"])
        if req["cmd"] == "services_list":
            return {"ok": True, "services": [{"service": s, "display_name": n, "worked": s in self.worked} for s, n in self.rows]}
        if req["cmd"] == "settings_list":
            return {"ok": True, "settings": [{"key": "services", "value": " ".join(s for s, _n in self.rows if s in self.worked)}]}
        raise AssertionError(req)

    # the screen, drawn from the sheet with its tags (Services.tsx ServicesTable, ConfirmPanel.tsx)
    def text(self):
        lines, els = [], []
        if self.open:
            heads = ("services-col.service", "services-col.now", "services-col.picked")
            lines.append("\t".join(W(h) for h in heads))
            els += [{"tid": "msg-list-head", "id": h, "in": "services-rows", "text": W(h)} for h in heads]
            for n, (s, name) in enumerate(self.rows):
                row, sel = f"services-rows-row-{n}", self.sel == n
                pick = "service-pick.work" if s in self.picked else "service-pick.off"
                lines.append(f"{name}\t{'on' if s in self.worked else 'off'}\t{W(pick)}")
                els += [{"tid": row, "row": row, "rid": s, "sel": sel, "text": lines[-1]},
                        {"tid": "msg-list-cell", "in": row, "row": row, "rid": s, "sel": sel, "text": name},
                        {"tid": "service-pick", "id": pick, "in": "msg-list-cell", "row": row, "rid": s, "sel": sel,
                         "text": W(pick)}]
        if self.question is not None:
            lines += [W("act.svc.title")] + self.question + [W("act.set.ask"), "N No (default)", "y Yes: keyboard only"]
            els += question_els(W("act.set.ask"), self.question)
        return frame_screen(self.screen, self.layer, els, lines)

    def do(self, req):
        if req["op"] in ("peek", "text"):
            return {"text": self.text()}
        k = req["keys"][0]
        self.pressed.append(k)
        if self.question is not None:
            if k == "y" and not self.y_does_nothing:
                self.worked = set(self.picked)
            self.question = None
            return {}
        if k == "F8":
            self.layer = "Station setup" if self.layer == "Operate" else "Operate"
        elif k == "F10":
            self.screen, self.open = "MAIN", False
        elif k == "x" and self.screen == "MAIN" and self.layer == "Station setup":
            self.screen = "SETTINGS"
        elif k == "s" and self.screen == "SETTINGS":
            self.open, self.picked, self.sel = True, set(self.worked), None
        elif k == "Home" and self.open:
            self.sel = 0
        elif k == "ArrowDown" and self.open:
            self.sel = min((self.sel or 0) + 1, len(self.rows) - 1)
        elif k == "Space" and self.open:
            s = self.rows[self.sel][0]
            self.picked ^= {s}
        elif k == "Ctrl+Enter" and self.open:
            name = dict(self.rows)
            off = [name[s] for s, _n in self.rows if s in self.worked and s not in self.picked]
            on = [name[s] for s, _n in self.rows if s not in self.worked and s in self.picked]
            if self.question_lies:
                off, on = on, off
            self.question = ([W("act.svc.turned-on", {"names": ", ".join(on)})] if on else []) + \
                            ([W("act.svc.turned-off", {"names": ", ".join(off)})] if off else []) + \
                            [W("act.svc.works", {"names": ", ".join(name[s] for s, _n in self.rows if s in self.picked)})]
        return {}


class PickServices(unittest.TestCase):
    """T3's SETUP and RESTORE on station A, the stage 3 suite's services walks ported (8e50bab:
    stage3-services-amateur.walk and stage3-services-restore.walk). Made-up services."""

    ROWS = [("alpha", "ALPHA"), ("bravo", "BRAVO")]
    OLD_WALK_KEYS = ["F8", "F10", "x", "s", "Home", "Space", "Ctrl+Enter", "y", "F10", "F8"]

    def test_setup_turns_the_first_row_off_with_the_old_walk_s_keys(self):
        e = Editor(self.ROWS, {"alpha", "bravo"})
        self.assertEqual(aw.pick_services(e, e, {"bravo"}, only_off=True), self.OLD_WALK_KEYS)
        self.assertEqual(e.worked, {"bravo"})
        self.assertEqual((e.screen, e.layer, e.question), ("MAIN", "Operate", None))

    def test_restore_turns_it_back_on_with_the_old_walk_s_keys(self):
        e = Editor(self.ROWS, {"bravo"})
        self.assertEqual(aw.pick_services(e, e, {"alpha", "bravo"}), self.OLD_WALK_KEYS)
        self.assertEqual(e.worked, {"alpha", "bravo"})

    def test_already_so_presses_nothing(self):
        e = Editor(self.ROWS, {"bravo"})
        self.assertEqual(aw.pick_services(e, e, {"bravo"}, only_off=True), [])
        self.assertEqual(e.reqs, ["services_list"])

    def test_a_row_further_down_is_found_by_its_name(self):
        e = Editor([("bravo", "BRAVO"), ("charlie", "CHARLIE"), ("alpha", "ALPHA")], {"alpha", "bravo"})
        keys = aw.pick_services(e, e, {"bravo"}, only_off=True)
        self.assertEqual(keys[4:8], ["Home", "ArrowDown", "ArrowDown", "Space"])
        self.assertEqual(e.worked, {"bravo"})

    def test_nothing_is_pressed_off_main(self):
        e = Editor(self.ROWS, {"alpha", "bravo"})
        e.screen = "STEPS"
        keep = aw._wait_screen

        def quick(drv, ok, cap_s, what):
            return keep(drv, ok, 0.2, what)
        aw._wait_screen = quick
        try:
            with self.assertRaises(aw.DriverError) as c:
                aw.pick_services(e, e, {"bravo"}, only_off=True)
        finally:
            aw._wait_screen = keep
        self.assertIn("MAIN, Operate", str(c.exception))
        self.assertEqual(e.pressed, [])

    def test_setup_never_turns_a_service_on(self):
        e = Editor(self.ROWS, {"alpha"})
        with self.assertRaises(aw.DriverError) as c:
            aw.pick_services(e, e, {"bravo"}, only_off=True)
        self.assertIn("SETUP only turns services off", str(c.exception))
        self.assertEqual(e.pressed, [])

    def test_a_question_that_names_something_else_gets_no_y(self):
        e = Editor(self.ROWS, {"alpha", "bravo"}, question_lies=True)
        with self.assertRaises(aw.DriverError) as c:
            aw.pick_services(e, e, {"bravo"}, only_off=True)
        self.assertIn("no y", str(c.exception))
        self.assertNotIn("y", e.pressed)
        self.assertEqual(e.worked, {"alpha", "bravo"})

    def test_a_failed_edit_leaves_the_kiosk_home(self):
        e = Editor(self.ROWS, {"alpha", "bravo"}, question_lies=True)
        io_ = FakeIO("gangleri")
        io_.api = e.api
        keep = aw.on_kiosk
        aw.on_kiosk = lambda io, fn: fn(e)
        try:
            with self.assertRaises(aw.DriverError):
                aw.kiosk_pick(io_, {"bravo"}, only_off=True, out=lambda *a: None)
        finally:
            aw.on_kiosk = keep
        self.assertNotIn("y", e.pressed)
        self.assertEqual(e.pressed[-3:], ["Escape", "F10", "F8"])
        self.assertEqual((e.screen, e.layer, e.question), ("MAIN", "Operate", None))
        self.assertEqual(e.worked, {"alpha", "bravo"})

    def test_a_setting_that_does_not_read_back_fails(self):
        e = Editor(self.ROWS, {"alpha", "bravo"}, y_does_nothing=True)
        with self.assertRaises(aw.DriverError) as c:
            aw.pick_services(e, e, {"bravo"}, only_off=True)
        self.assertIn("read back", str(c.exception))

    def test_the_y_comes_after_the_arming_time(self):
        e = Editor(self.ROWS, {"alpha", "bravo"})
        seen = []
        real = e.do

        def do(req):
            if req["op"] == "keys":
                seen.append((req["keys"][0], time.time()))
            return real(req)
        e.do = do
        aw.pick_services(e, e, {"bravo"}, only_off=True)
        t = dict(seen)
        self.assertGreaterEqual(t["y"] - t["Ctrl+Enter"], aw.ARM_S)

    def test_the_walk_reads_entries_every_profile_draws(self):
        # The walk reads the editor by tag (design point 9): each entry it names is in each profile's sheet, so a
        # kiosk in either profile draws it. The words are the sheet's own, and the walk never writes them.
        for profile in gale_sheet.profiles():
            table = gale_sheet.text_table(profile)
            for tag in (aw.EDITOR_PICKED, aw.SET_ASKS[0], aw.TURNED["off"], aw.TURNED["on"], aw.PICKED, aw.NOT_PICKED,
                        "layer.operate", "layer.station"):
                self.assertIn(tag, table, profile)
            for tag in aw.TURNED.values():
                self.assertIn("{names}", table[tag], (profile, tag))
        with open(os.path.join(aw.GALE_WEB, "src", "confirm", "protected.ts"), encoding="utf-8") as f:
            arm = int(re.search(r"ARM_MS = (\d+)", f.read()).group(1))
        self.assertGreater(aw.ARM_S * 1000, arm)


class PairService(unittest.TestCase):
    """t1's loopback pair works the one table that is worked, sends and needs no identity file."""

    def tables(self, *specs):
        d = tempfile.mkdtemp(dir=os.environ.get("TMPDIR") or None)
        self.addCleanup(__import__("shutil").rmtree, d, True)
        for name, worked, transmit, ident in specs:
            with open(os.path.join(d, f"{name}.json"), "w", encoding="utf-8") as f:
                json.dump({"service": name, "worked": worked, "transmit": transmit, "keying": {"identity_file": ident}}, f)
        with open(os.path.join(d, "README.md"), "w", encoding="utf-8") as f:
            f.write("not a table\n")
        return d

    def test_the_table_without_an_identity_file(self):
        self.assertEqual(aw.pair_service(self.tables(("alpha", True, True, "alpha/own.txt"), ("bravo", True, True, None))), "bravo")

    def test_none_or_two_is_a_command_line_error(self):
        for specs in ([("alpha", True, True, "a.txt")], [("alpha", True, True, None), ("bravo", True, True, None)],
                      [("alpha", False, True, None)], [("alpha", True, False, None)]):
            with self.assertRaises(aw.WalkError):
                aw.pair_service(self.tables(*specs))

    def test_the_core_s_own_fixtures_give_one(self):
        d = os.environ.get("GALE_CORE_SERVICES")
        if not d or not os.path.isdir(d):
            self.skipTest("GALE_CORE_SERVICES is not set")
        self.assertTrue(aw.pair_service(d))


class Summary(unittest.TestCase):
    def test_prev_kept_and_text_at_most_40_lines(self):
        tmp = tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR"))
        self.addCleanup(tmp.cleanup)
        for result in ("pass", "fail"):
            s = aw._tier_summary("T3", "x")
            s["phases"] = [{"name": "P", "result": result, "seconds": 0,
                            "steps": [{"kind": "check", "result": result, "seconds": 0, "label": "core"}] * 60}]
            aw._rt_end(s, tmp.name, "last", time.time(), lambda *_: None)
        with open(os.path.join(tmp.name, "prev.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["result"], "pass")
        with open(os.path.join(tmp.name, "last.json"), encoding="utf-8") as f:
            s = json.load(f)
        for k in ("run_id", "tier", "started", "ended", "result", "first_failure", "versions", "phases", "timings", "restore", "logs"):
            self.assertIn(k, s)
        with open(os.path.join(tmp.name, "last.txt"), encoding="utf-8") as f:
            t = f.read().splitlines()
        self.assertEqual(len(t), 40)
        self.assertIn("more lines in the .json", t[-1])

    def test_the_preflight_stem_keeps_its_own_prev(self):
        tmp = tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR"))
        self.addCleanup(tmp.cleanup)
        for _ in range(2):
            aw._rt_end(aw._tier_summary("T2", "x"), tmp.name, "preflight", time.time(), lambda *_: None)
        self.assertEqual(sorted(os.listdir(tmp.name)), ["preflight.json", "preflight.prev.json", "preflight.txt"])


class OrderToAir(unittest.TestCase):
    """The parse and the arithmetic of Har's order-to-air lines (docs/test-procedure.md, section 4)."""

    def test_utc_seconds(self):
        self.assertEqual(aw.utc_seconds("1970-01-01T00:00:01.250Z"), 1.25)
        for bad in ("1970-01-01T00:00:01Z", "1970-01-01 00:00:01.250", None, 5, "2026-13-01T00:00:00.000Z"):
            self.assertIsNone(aw.utc_seconds(bad), bad)

    def test_copy_end(self):
        ut = dict(Pair.NEW, copy_end="2026-12-01T01:00:00.400Z", ptt_order="2026-12-01T01:00:00.900Z")
        _, lines = aw.order_to_air(ut)
        self.assertIn("draws-send copy's end (Har): +400 ms", lines)
        self.assertIn("copy end +400 ms, PTT order +900 ms", aw.answer_line(ut))

    def test_each_phase_in_ms_from_the_order(self):
        n, lines = aw.order_to_air(Pair.NEW)
        self.assertEqual({k: n[k] for k in ("gate_end", "send_start", "ptt_on", "ptt_off", "send_end", "off_to_end")},
                         {"gate_end": 320, "send_start": 330, "ptt_on": 1010, "ptt_off": 3150, "send_end": 3200, "off_to_end": 50})
        self.assertEqual(n["audio_s"], 1.568)
        self.assertEqual(lines[0], "send ordered 2026-12-01T01:00:00.000Z (Har), 1.57 s of audio")
        held = aw.order_to_air(dict(Pair.NEW, ssh="held"))[1][0]
        self.assertEqual(held, "send ordered 2026-12-01T01:00:00.000Z (Har), 1.57 s of audio, held-open ssh")
        self.assertTrue(aw.order_to_air(dict(Pair.NEW, ssh="plain"))[1][0].endswith(", plain ssh"))
        self.assertIn("DUMMY LOAD attestation read back (gale-rx gate_sync's end, Har): +320 ms", lines)
        self.assertIn("PTT on (the Pi): +1010 ms", lines)
        self.assertIn("play start: not in the tx line (a draws-txwav before the play stamp)", lines)
        self.assertIn("mv and draws-txwav order ended, after PTT off (draws-send exit, Har): +3200 ms", lines)
        self.assertIn("the Pi's PTT off to draws-send's end: 50 ms (negative: the Pi's clock runs ahead of Har's)", lines)
        self.assertEqual(lines[-1], "total, order to PTT on: 1010 ms; order to audio start: not in the tx line")

    def test_the_pi_s_play_start_gives_ptt_on_to_audio_measured(self):
        """draws-txwav's tx line carries play_start (Alex, 2026-12-01): with the held player, when its first frame
        reached the DAC; with aplay, when aplay was started. PTT on to audio is then measured, not the old sweep's."""
        ut = dict(Pair.NEW, play_start="2026-12-01T01:00:01.120Z", player="held")
        n, lines = aw.order_to_air(ut)
        self.assertEqual((n["play_start"], n["ptt_to_audio"], n["player"]), (1120, 110, "held"))
        self.assertIn("play start (the Pi, the held player's first frame at the DAC): +1120 ms; PTT on to audio: 110 ms", lines)
        self.assertEqual(lines[-1], "total, order to PTT on: 1010 ms; order to audio start: 1120 ms")
        self.assertIn("PTT on (the Pi) +1010 ms, play start (the Pi, held) +1120 ms, PTT on to audio 110 ms, draws-send ended",
                      aw.answer_line(ut))
        lines = aw.order_to_air(dict(ut, player="aplay"))[1]
        self.assertIn("play start (the Pi, aplay started): +1120 ms; PTT on to audio: 110 ms", lines)
        lines = aw.order_to_air(dict(ut, player="other"))[1]
        self.assertIn("play start (the Pi, the player not named): +1120 ms; PTT on to audio: 110 ms", lines)
        self.assertNotIn("PTT on to audio", aw.answer_line(Pair.NEW))

    def test_what_was_not_read_is_said(self):
        n, lines = aw.order_to_air({"order": "2026-12-01T01:00:00.000Z", "send_start": "2026-12-01T01:00:00.002Z",
                                    "send_end": "2026-12-01T01:00:00.050Z", "ptt_on": None, "audio_s": None})
        self.assertIsNone(n["ptt_on"])
        self.assertIn("DUMMY LOAD attestation read back (gale-rx gate_sync's end, Har): not read (a dry run, or refused)", lines)
        self.assertIn("PTT on (the Pi): not in the tx line", lines)
        self.assertEqual(lines[-1], "total, order to PTT on: not known; order to audio start: not in the tx line")

    def test_unit_sends_oldest_first_and_only_with_times(self):
        st = {"last": [{"unit_times": {"order": "b"}}, {"why": "x"}, {"unit_times": {"order": "a"}}, {"unit_times": {}}]}
        self.assertEqual([u["order"] for u in aw.unit_sends(st)], ["a", "b"])
        self.assertEqual(aw.unit_sends({}), [])
        self.assertEqual(aw.unit_sends(None), [])

    def test_the_lines_survive_the_40_line_cap(self):
        s = aw._tier_summary("T3", "x")
        s["phases"] = [{"name": "P", "result": "fail", "seconds": 0,
                        "steps": [{"kind": "check", "result": "fail", "seconds": 0, "label": "core"}] * 60}]
        s["phases"].append({"name": aw.ORDER_TO_AIR, "result": "pass", "seconds": 0,
                            "steps": [aw._step(x, "pass", 0, [], "har", kind="measure") for x in aw.order_to_air(Pair.NEW)[1]]})
        t = aw.summary_text(s).splitlines()
        self.assertEqual(len(t), 40)
        self.assertIn(f"PASS {aw.ORDER_TO_AIR} (0 s)", t)
        self.assertIn("  total, order to PTT on: 1010 ms; order to audio start: not in the tx line", t)
        self.assertIn("more lines in the .json", t[-1])


def chrony_read(selected="pi", offset=0.000012, system=0.000003, stratum=1, refid="50505300", prefer=("192.0.2.10",)):
    """HOST_SCRIPTS['timesync']'s output on a station, made up (TEST-NET addresses): the Pi 192.0.2.10, two pool servers."""
    pi, pool = "192.0.2.10", ("198.51.100.7", "203.0.113.9")
    state = {pi: "*" if selected == "pi" else "+", pool[0]: "*" if selected == "pool" else "-", pool[1]: "-"}
    out = ["active active"] + [f"prefer {a}" for a in prefer]
    out.append(f"tracking C000020A,{pi},2,1796155892.6,{system:.9f},0.000004,0.000008,7.2,-0.000,0.009,0.0003,0.00002,16.0,Normal")
    for a in (pi,) + pool:
        off = offset if a == pi else 0.0021
        out.append(f"source ^,{state[a]},{a},{1 if a == pi else 2},4,377,3,{off:.9f},{off:.9f},0.000150")
    out += [f"ntp Remote address  : {pi} (C000020A)", f"ntp Stratum         : {stratum}", f"ntp Reference ID    : {refid} ()"]
    return "\n".join(out) + "\n"


class TimeSync(unittest.TestCase):
    """T2's timesync check (Alex, 2026-12-01, the station's time from the Pi): the selected source is the Pi, on its
    PPS, and the offset is within the bound; otherwise it fails naming the source and the offset, never an address."""

    def test_locked_to_the_pi_within_the_bound_passes(self):
        r, ev, final = aw.timesync_verdict(chrony_read())
        self.assertEqual((r, final), ("pass", True), ev)
        self.assertIn("selected source: the Pi (stratum 1, on its PPS); offset to the Pi +12.0 us", ev[0])
        self.assertIn("bound 1000 us", ev[0])

    def test_unlocked_on_a_pool_server_fails_naming_the_source(self):
        r, ev, final = aw.timesync_verdict(chrony_read(selected="pool"))
        self.assertEqual((r, final), ("fail", False))
        self.assertIn("selected source is another source (not the Pi), offset +2100.0 us", ev[0])
        r, ev, _ = aw.timesync_verdict(chrony_read(selected=None))
        self.assertEqual(r, "fail")
        self.assertIn("no selected source", ev[0])

    def test_over_the_bound_fails_with_the_offset(self):
        r, ev, final = aw.timesync_verdict(chrony_read(offset=-0.0015))
        self.assertEqual((r, final), ("fail", False))
        self.assertIn("over the bound: selected source: the Pi", ev[0])
        self.assertIn("offset to the Pi -1500.0 us", ev[0])
        r, ev, _ = aw.timesync_verdict(chrony_read(system=0.0011))
        self.assertEqual(r, "fail", "the system clock's own error counts too")

    def test_the_pi_off_its_pps_fails(self):
        r, ev, _ = aw.timesync_verdict(chrony_read(stratum=2, refid="86C3BBFE"))
        self.assertEqual(r, "fail")
        self.assertIn("stratum 2, reference 86C3BBFE: it is not on its PPS", ev[0])

    def test_no_chrony_or_no_single_preferred_server_fails_at_once(self):
        self.assertEqual(aw.timesync_verdict("nochrony\n")[::2], ("fail", True))
        self.assertEqual(aw.timesync_verdict(chrony_read().replace("active active", "active inactive"))[::2],
                         ("fail", True))
        r, ev, final = aw.timesync_verdict(chrony_read(prefer=()))
        self.assertEqual((r, final), ("fail", True))
        self.assertIn("marks 0 servers prefer", ev[0])

    def test_no_address_in_the_evidence(self):
        for kw in ({}, {"selected": "pool"}, {"offset": 0.01}, {"stratum": 3}):
            for line in aw.timesync_verdict(chrony_read(**kw))[1]:
                self.assertNotRegex(line, r"\d+\.\d+\.\d+\.\d+")

    def test_the_check_reads_again_until_locked_inside_the_wait(self):
        reads = [chrony_read(selected="pool"), chrony_read(selected=None), chrony_read()]
        io_ = FakeIO("har")
        io_.host = lambda name: (0, reads.pop(0))
        t = [0.0]
        r, ev = aw.timesync_check(io_, wait=60, poll=4, sleep=lambda s: t.__setitem__(0, t[0] + s), clock=lambda: t[0])
        self.assertEqual(r, "pass", ev)
        self.assertEqual((reads, t[0]), ([], 8.0))

    def test_the_check_fails_when_the_wait_runs_out(self):
        io_ = FakeIO("har", host={"timesync": chrony_read(selected="pool")})
        t = [0.0]
        r, ev = aw.timesync_check(io_, wait=60, poll=4, sleep=lambda s: t.__setitem__(0, t[0] + s), clock=lambda: t[0])
        self.assertEqual(r, "fail")
        self.assertLessEqual(t[0], 60)
        self.assertIn("the Pi is not selected", ev[0])

    def test_t2_fails_the_5066_test_drop_on(self):
        on = {"arq": {"running": True, "test_drop": {"setting": "data3", "spec": "data3x1", "dropped": []}}}
        off = {"arq": {"running": True, "test_drop": {"setting": None}}}
        self.assertEqual(aw.run_check(FakeIO("har", ctl=on), "arqdrop", "")[0], "fail")
        self.assertEqual(aw.run_check(FakeIO("har", ctl=off), "arqdrop", "")[0], "pass")
        self.assertEqual(aw.run_check(FakeIO("har", ctl={}), "arqdrop", "")[0], "pass", "no 5066 node")
        # the T1 stand's hold (arq_test_hold, --test-fakes only; issue #95): never on a station
        hold = {"arq": {"running": True, "test_drop": {"setting": None}, "test_hold": {"setting": "20", "held": False}}}
        r, ev = aw.run_check(FakeIO("har", ctl=hold), "arqdrop", "")
        self.assertEqual(r, "fail", ev)
        self.assertIn("test hold", ev[0])
        held = {"arq": {"running": True, "test_drop": {"setting": None}, "test_hold": {"setting": None, "held": True}}}
        self.assertEqual(aw.run_check(FakeIO("har", ctl=held), "arqdrop", "")[0], "fail", "a frame held by it")
        cs = aw.preflight_checks({"GANGLERI_ADDR": "a", "HAR_ADDR": "b"}, "amateur", True)
        self.assertIn(("gangleri", "arqdrop", ""), cs)
        self.assertIn(("har", "arqdrop", ""), cs)

    def test_t2_checks_gangleri_s_store_for_the_recorded_decode_worker(self):
        # issue #115 (Alex, 2026-12-03): the store a mount, the recordings folder under it and readable by gale-rx's user
        ok = "mount yes\nunder yes\nreadable yes\n"
        r, ev = aw.run_check(FakeIO("gangleri", host={"store": ok}), "store", "")
        self.assertEqual(r, "pass", ev)
        self.assertTrue(ev[0].startswith("the station's store is mounted and its recordings folder readable"), ev)
        r, ev = aw.run_check(FakeIO("gangleri", host={"store": ok.replace("mount yes", "mount no")}), "store", "")
        self.assertEqual(r, "fail")
        self.assertIn("/srv/greybeard-store is not a mount point", ev[0])
        r, ev = aw.run_check(FakeIO("gangleri", host={"store": ok.replace("readable yes", "readable no")}), "store", "")
        self.assertEqual(r, "fail")
        self.assertIn("gale-rx.service's user cannot read the recordings folder", ev[0])
        r, ev = aw.store_verdict("mount no\nunder no\nreadable no\n")
        self.assertEqual(r, "fail")
        self.assertEqual(len(ev[0].split("; ")), 3, "a fail names every part that is missing")
        for text, why in (("mount yes\nunit none\n", "gale-rx.service is not running"),
                          ("mount yes\nsudo no\n", "sudo -n cannot run"),
                          ("mount yes\nfolder unknown\n", "did not name its recordings folder"),
                          ("mount yes\nexists no\n", "is not there"),
                          ("mount yes\nunder no\nreadable yes\n", "not under /srv/greybeard-store"),
                          ("", "did not finish")):
            r, ev = aw.store_verdict(text)
            self.assertEqual(r, "fail", text)
            self.assertIn(why, ev[0])
        cs = aw.preflight_checks({"GANGLERI_ADDR": "a", "HAR_ADDR": "b"}, "amateur", True)
        self.assertIn(("gangleri", "store", ""), cs)
        self.assertNotIn(("har", "store", ""), cs, "Gangleri only")
        self.assertNotIn("store", [c[1] for c in aw.preflight_checks({"GANGLERI_ADDR": "a", "HAR_ADDR": "b"}, "amateur")])

    def test_the_store_check_is_read_only_and_prints_no_station_value(self):
        src = aw.HOST_SCRIPTS["store"]
        self.assertIn("S=" + aw.STORE_MOUNT + "\n", src)
        for word in ("rm ", "mv ", "cp ", "mkdir", "touch", "chmod", "chown", "ls ", "find ", " > ", ">>", "tee "):
            self.assertNotIn(word, src, word)
        echoed = re.findall(r'echo "([^"]*)"', src)
        self.assertTrue(echoed)
        self.assertFalse([e for e in echoed if "$" in e], "only fixed tokens are printed")

    def test_the_recorded_check_takes_the_previous_profile_as_the_worker_does(self):
        # 2026-12-09: a listing munin made under wide-110a-v1 before #23's wide-110a-wid10-v2 stopped T2 as a "mismatch";
        # recorded_decode.py (the existing-listing check) accepts either, so the check does too
        src = aw.HOST_SCRIPTS["recorded"]
        self.assertIn('L.get("profile") in (r.PROFILE, r.PREVIOUS_PROFILE)', src)
        self.assertNotIn('L.get("profile") == r.PROFILE', src)

    def test_t2_checks_the_recorded_decode_worker_on_each_station_and_on_munin(self):
        # issue #115 (Alex, 2026-12-09): the worker is on; every recording it was sent comes back for its digest
        ok = "worker yes\npending 4\ndone 3\nstuck 0\nmismatch 0\nlocal 0\n"
        r, ev = aw.run_check(FakeIO("gangleri", host={"recorded": ok}), "recorded", "")
        self.assertEqual(r, "pass", ev)
        self.assertIn("4 recording(s) went to the store undecoded, 3 came back from munin", ev[0])
        for text, why in ((ok.replace("worker yes", "worker no"), "is not yes in gale-rx.conf"),
                          (ok.replace("mismatch 0", "mismatch 1"), "does not match the digest"),
                          (ok.replace("local 0", "local 1"), "decoded on the station too"),
                          ("unit none\n", "gale-rx.service is not running"),
                          ("sudo no\n", "sudo -n cannot run"),
                          ("folder unknown\n", "did not read its recordings folder"),
                          ("", "did not finish"),
                          ("worker yes\npending x\n", "did not finish")):
            r, ev = aw.recorded_verdict(text)
            self.assertEqual(r, "fail", text)
            self.assertIn(why, ev[0])
        # a backlog on munin is reported, never waited on (Alex, 2026-12-11: "do not wait on the recording drain we
        # would never do that in real world")
        r, ev = aw.recorded_verdict(ok.replace("stuck 0", "stuck 2"))
        self.assertEqual(r, "pass", ev)
        self.assertIn("2 wait over 3 h for munin's listing (munin's backlog: reported, not waited on)", ev[0])
        first_store = "store alpha active yes success\n"
        second_store = "store beta active yes success\n"
        good = first_store + second_store + "unmounted 0\nscratch ok\n"
        for res in ("timeout", "signal"):
            text = good.replace(second_store, f"store beta active yes {res}\n")
            r, ev = aw.run_check(FakeIO("gangleri", host={"munin-decode": text}), "munin-decode", "")
            self.assertEqual(r, "pass", ev)
            self.assertIn(f"beta: last pass ended {res} (backlog)", ev)
        r, ev = aw.run_check(FakeIO("gangleri", host={"munin-decode": good}), "munin-decode", "")
        self.assertEqual(r, "pass", ev)
        self.assertIn("2 store worker(s)", ev[0])
        self.assertIn("stores are mounted and readable", ev[0])
        for text, why in ((good.replace(second_store, "store beta inactive yes success\n"),
                           "beta: recorded-decode timer is not active"),
                          (good.replace(second_store, "store beta active no success\n"),
                           "beta: recorded-decode service has no nice 19, CPU quota or timeout"),
                          (good.replace(second_store, "store beta active yes exit-code\n"), "ended exit-code"),
                          (good.replace("unmounted 0", "unmounted 1"), "1 store(s) are not mounted"),
                          (good.removeprefix(first_store + second_store), "lists no store"),
                          (good.replace("scratch ok", "scratch left"), "scratch folder holds files"),
                          ("", "lists no store")):
            r, ev = aw.run_check(FakeIO("gangleri", host={"munin-decode": text}), "munin-decode", "")
            self.assertEqual(r, "fail", text)
            self.assertIn(why, ev[0])
        self.assertEqual(aw.run_check(FakeIO("gangleri"), "munin-decode", "")[0], "skip", "on the station itself: no link to munin")
        cs = aw.preflight_checks({"GANGLERI_ADDR": "a", "HAR_ADDR": "b"}, "amateur", True)
        self.assertEqual([c for c in cs if c[1] in ("recorded", "munin-decode")],
                         [("gangleri", "recorded", ""), ("gangleri", "munin-decode", "")])

    def test_the_recorded_decode_checks_are_read_only_and_print_tokens_only(self):
        for name in ("recorded", "munin-decode"):
            src = aw.HOST_SCRIPTS[name]
            for word in ("rm ", "mv ", "cp ", "mkdir", "touch", "chmod", "chown", "tee ", ">>", "systemctl restart", "systemctl start"):
                self.assertNotIn(word, src, (name, word))
            echoed = re.findall(r'echo "([^"]*)"', src)
            self.assertTrue(echoed)
            self.assertFalse([e for e in echoed if "$" in e and name == "recorded"], "only fixed tokens are printed")

    def test_t2_checks_each_station_s_time(self):
        cs = aw.preflight_checks({"GANGLERI_ADDR": "a", "HAR_ADDR": "b"}, "amateur", True)
        self.assertIn(("gangleri", "timesync", ""), cs)
        self.assertIn(("har", "timesync", ""), cs)
        self.assertNotIn("timesync", [c[1] for c in aw.preflight_checks({"GANGLERI_ADDR": "a", "HAR_ADDR": "b"}, "amateur")])


class Checks(unittest.TestCase):
    """The named checks on fake stations."""

    def io(self, **kw):
        return FakeIO("gangleri", **kw)

    def test_ale_off_walks_steps_once_and_checks_the_result(self):
        off = {"ok": False, "applies": True, "why": "not granted"}
        for final, expected in (({"ok": True, "granted": ["bravo"]}, "pass"), (off, "fail")):
            with self.subTest(expected=expected), mock.patch.object(aw, "on_kiosk", side_effect=lambda io, fn: fn("screen")), \
                    mock.patch.object(aw, "ale_steps_walk", return_value=("granted", [])) as walk:
                replies = iter([off, final])
                station = self.io(api={"steps": lambda req: {"ok": True, "steps": {"ale_answer": next(replies)}}})
                result, evidence = aw.run_check(station, "ale", "")
                self.assertEqual(result, expected)
                walk.assert_called_once_with(station, "screen")
                self.assertEqual(station.reqs, [{"cmd": "steps"}] * 2)
                self.assertIn("SETTINGS > STEPS > ALE ANSWER", " ".join(evidence))
                if expected == "fail":
                    self.assertIn("not granted", evidence[0])

    def test_audio_check_reads_each_radios_card_and_both_levels(self):
        lv = lambda c, p: {"control": c, "percent": p, "muted": False, "balanced": True, "controls": [c], "held": None}  # noqa: E731
        card = {"radio": "ft897d", "kind": "card", "where": "local", "card": "CODEC", "ok": True, "why": "", "differs": False,
                "capture": lv("Mic", 47), "playback": lv("Speaker", 49)}
        sdr = {"radio": "rsp2", "kind": "none", "where": None, "card": None, "ok": True, "why": "its own driver",
               "differs": False, "capture": None, "playback": None}

        def run(rows):
            return aw.run_check(self.io(api={"audio_status": {"ok": True, "radios": rows}}), "audio", "")
        res, ev = run([card, sdr])
        self.assertEqual(res, "pass")
        self.assertIn("CODEC on local, receive 47%, transmit 49%", ev[0])
        res, ev = run([dict(card, capture=None), sdr])  # a card with a speaker volume and no microphone gain
        self.assertEqual(res, "pass")
        self.assertIn("no receive control, transmit 49%", ev[0])
        self.assertEqual(run([dict(card, capture=None, playback=None), sdr])[0], "fail")
        self.assertEqual(run([dict(card, card=None, ok=False, why="audio-card is not set"), sdr])[0], "fail")
        self.assertEqual(run([])[0], "fail")
        self.assertEqual(aw.run_check(self.io(api={"audio_status": {"ok": False, "error": "unknown cmd"}}), "audio", "")[0], "fail")

    def test_voice_decoder_preflight_names_missing_codec2(self):
        io_ = self.io(ctl={"ok": True, "voice_decoders": {"codec2-700c": "c2dec not found"}})
        self.assertEqual(aw.run_check(io_, "voice-decoders", ""),
                         ("fail", ["codec2-700c: c2dec not found"]))
        self.assertEqual(aw.run_check(self.io(ctl={"ok": True, "voice_decoders": {}}),
                                      "voice-decoders", "")[0], "skip")
        self.assertEqual(aw.run_check(self.io(ctl={"ok": True}), "voice-decoders", "")[0], "fail")

    def test_frontend_difference_is_a_finding_then_one_restart_and_read(self):
        first = {"ok": True, "written": [{"addr": "0148", "what": "14M IPO/ATT"}]}
        for remaining, expected in (([], "pass"), ([{"addr": "0110", "what": "7M IPO"}], "fail")):
            with self.subTest(expected=expected):
                station = FakeIO("har")
                station.ctl_call = mock.Mock(side_effect=[first, dict(first, written=remaining)])
                station.host = mock.Mock(return_value=(0, ""))
                result, evidence = aw.run_check(station, "frontend", "")
                self.assertEqual(result, expected)
                station.host.assert_called_once_with("restart-controller")
                self.assertEqual(station.ctl_call.call_args_list, [mock.call({"cmd": "frontend", "check": True})] * 2)
                finding, = [line for line in evidence if line.startswith("FINDING")]
                self.assertIn("har", finding)
                self.assertIn("0148 14M IPO/ATT", finding)
                if remaining:
                    self.assertIn("0110 7M IPO", evidence[0])

    def test_frontend_matching_blocked_and_unread_do_not_restart(self):
        ok = {"ok": True, "vfo": "A", "checked": 13, "written": []}
        io_ = self.io()
        io_.host = mock.Mock(side_effect=AssertionError("unexpected restart"))
        io_._ctl_calls = {"frontend": ok}
        self.assertEqual(aw.run_check(io_, "frontend", "")[0], "pass")
        io_._ctl_calls = {"frontend": dict(ok, blocked=["WARN 7M IPO (0110): the pair 2008 holds byte 08"])}
        res, ev = aw.run_check(io_, "frontend", "")
        self.assertEqual((res, "WARN 7M IPO" in ev[-1]), ("pass", True))
        io_._ctl_calls = {"frontend": {"ok": False, "code": "read", "reason": "no usable answer at 0068"}}
        res, ev = aw.run_check(io_, "frontend", "")
        self.assertEqual((res, "no usable answer at 0068" in ev[0]), ("fail", True))

    def test_voice_decoders_skip_melpe_only_when_its_library_is_absent(self):
        import gale_voice
        from unittest import mock
        with mock.patch.dict(os.environ, {"GALE_MELPE_STREAM": os.path.join(ROOT, ".no-such-melpe-lib.so")}):
            self.assertEqual(gale_voice.decoder_problem("melpe-600"), aw.MELPE_ABSENT)
        absent = {"codec2-700c": None, "melpe-600": aw.MELPE_ABSENT, "melpe-2400": aw.MELPE_ABSENT}
        self.assertEqual(aw.run_check(self.io(ctl={"ok": True, "voice_decoders": absent}), "voice-decoders", ""),
                         ("skip", ["MELPe not installed: melpe-600, melpe-2400",
                                   "1 other configured voice decoder(s) present"]))
        self.assertEqual(aw.run_check(self.io(ctl={"ok": True, "voice_decoders": {"melpe-600": aw.MELPE_ABSENT}}),
                                      "voice-decoders", ""), ("skip", ["MELPe not installed: melpe-600"]))
        # another MELPe problem, or another decoder missing beside an absent MELPe, still fails
        self.assertEqual(aw.run_check(self.io(ctl={"ok": True, "voice_decoders": {"melpe-600": "unknown voice profile"}}),
                                      "voice-decoders", "")[0], "fail")
        self.assertEqual(aw.run_check(self.io(ctl={"ok": True, "voice_decoders": dict(absent, **{"codec2-700c": "c2dec not found"})}),
                                      "voice-decoders", ""), ("fail", ["codec2-700c: c2dec not found"]))
        self.assertEqual(aw.run_check(self.io(ctl={"ok": True, "voice_decoders": {"melpe-600": None}}),
                                      "voice-decoders", "")[0], "pass")

    def test_core(self):
        ok = self.io(api={"status": {"ok": True, "keying": {"controller": "answering"}}})
        self.assertEqual(aw.run_check(ok, "core", "")[0], "pass")
        down = self.io(api={"status": {"ok": True, "keying": {"controller": "not answering"}}})
        self.assertEqual(aw.run_check(down, "core", "")[0], "fail")

    def test_book_in_a_service(self):
        io_ = self.io(api={"book_list": {"entries": [{"call": "QQ9CC", "service": "amateur"}, {"ale": "QQ9DD", "service": "mars"}]}})
        r, ev = aw.run_check(io_, "book", "QQ9CC")
        self.assertEqual((r, ev), ("fail", ["book <call>: no service named"]))
        self.assertEqual(aw.run_check(io_, "book", "QQ9CC amateur")[0], "pass")
        self.assertEqual(aw.run_check(io_, "book", "QQ9DD")[0], "fail")
        self.assertEqual(aw.run_check(io_, "book", "QQ9DD mars")[0], "pass")

    def test_sis_and_park(self):
        c = {"sis": {"sockets": ["amateur"], "why": ""}, "send_channel": {"amateur": "CH1"},
             "radios": [{"radio": "r1", "transmit": True, "radioChannel": "CH1"}]}
        self.assertEqual(aw.run_check(self.io(ctl=c), "sis", "amateur")[0], "pass")
        self.assertEqual(aw.run_check(self.io(ctl=c), "sis", "mars")[0], "fail")
        self.assertEqual(aw.run_check(self.io(ctl=c), "park", "amateur")[0], "pass")
        c2 = dict(c, radios=[{"radio": "r1", "transmit": True, "radioChannel": "CH2"}])
        self.assertEqual(aw.run_check(self.io(ctl=c2), "park", "amateur")[0], "fail")

    def test_live110a(self):
        now = time.time()
        self.assertEqual(aw.run_check(self.io(host={"live110a": json.dumps({"dte_up": True, "lost": 0, "utc": now})}), "live110a", "")[0], "pass")
        self.assertEqual(aw.run_check(self.io(host={"live110a": json.dumps({"dte_up": True, "lost": 3, "utc": now})}), "live110a", "")[0], "fail")
        self.assertEqual(aw.run_check(self.io(host={"live110a": json.dumps({"dte_up": True, "lost": 0, "utc": now - 300})}), "live110a", "")[0], "fail")
        self.assertEqual(aw.run_check(self.io(host={}), "live110a", "")[0], "fail")

    def test_tables(self):
        good = "core --check: exit 0\ngale_rx.py loader (/x): exit 0: ok\n"
        self.assertEqual(aw.run_check(self.io(host={"tables": good}), "tables", "")[0], "pass")
        bad = good + "gale_key.py loader (/usr/local/lib/x): exit 1: refused\n"
        self.assertEqual(aw.run_check(self.io(host={"tables": bad}), "tables", "")[0], "fail")
        self.assertEqual(aw.run_check(self.io(host={}), "tables", "")[0], "fail")

    def test_manifest_is_deploy_verify(self):
        ok = self.io(manifest=(0, f"verify gangleri: ok, every mapped file matches the manifest and the checkout (h; manifest_id {MID})\n"))
        self.assertEqual(aw.run_check(ok, "manifest", "")[0], "pass")
        self.assertEqual(ok.manifest_id, MID)
        diff = self.io(manifest=(1, f"DIFF /usr/local/lib/gale-key/gale_key.py: sha256 differs\nverify gangleri: 1 differences (h; manifest_id {MID})\n"))
        r, ev = aw.run_check(diff, "manifest", "")
        self.assertEqual(r, "fail")
        self.assertTrue(ev[0].startswith("DIFF /usr/local/lib/gale-key/gale_key.py"))

    def test_kiosk_with_no_display_fails_before_the_relay(self):
        r, ev = aw.run_check(self.io(host={"drm": "disconnected\n"}), "kiosk", "")
        self.assertEqual(r, "fail")
        self.assertIn("no display output is connected", ev[0])

    def kiosk_check(self, opener):
        class Walk:
            closed = False

            def close(self):
                Walk.closed = True
        real = aw.kiosk_check_open
        aw.kiosk_check_open = lambda path: opener(path, Walk())
        self.addCleanup(setattr, aw, "kiosk_check_open", real)
        return aw.run_check(self.io(host={"drm": "connected\ndisconnected\n"}), "kiosk", ""), Walk

    def test_kiosk_takes_the_relay_after_its_refusals(self):
        """T2's display check opens its walk through kiosk_check_open (a relay refusal tried again) and says so."""
        (r, ev), walk = self.kiosk_check(lambda path, w: (w, 0.3, 3))
        self.assertEqual(r, "pass", ev)
        self.assertIn("the relay answered in 0.3 s (after 2 refusal(s))", ev[0])
        self.assertTrue(walk.closed, "the relay is let go for the next check")

    def test_kiosk_fails_once_the_refusals_run_out(self):
        def refused(path, w):
            raise aw.DriverError("the relay refused the walk 4 times in 9 s; the last: " + aw.RELAY_BUSY_WHY)
        (r, ev), _ = self.kiosk_check(refused)
        self.assertEqual(r, "fail")
        self.assertIn("the relay did not let a walk in: the relay refused the walk 4 times", ev[0])

    def test_the_host_side_is_a_fixed_table(self):
        self.assertEqual(set(aw.HOST_SCRIPTS), {"drm", "live110a", "tables", "timesync", "store", "recorded", "munin-decode", "restart-controller"})
        self.assertEqual({n for _s, n, _a in aw.preflight_checks({"GANGLERI_ADDR": "a", "HAR_ADDR": "b"}, "amateur")},
                         {"manifest", "kiosk", "core", "sis", "live110a", "tables", "identity", "book", "plan", "ptt", "audio", "park"})
        self.assertEqual({n for _s, n, _a in aw.preflight_checks({"GANGLERI_ADDR": "a", "HAR_ADDR": "b"}, "amateur", True)}
                         - {n for _s, n, _a in aw.preflight_checks({"GANGLERI_ADDR": "a", "HAR_ADDR": "b"}, "amateur")},
                         {"dummy", "ale", "timesync", "arqdrop", "store", "voice-decoders", "frontend", "recorded", "munin-decode"},
                         "T2 reads the DUMMY LOAD, ALE ANSWER, the station's time, the 5066 test drop, Gangleri's "
                         "store, the recorded-decode worker and the radio front end; T3 reads the dummy load in SETUP")
        self.assertNotIn("identity", aw.HOST_SCRIPTS, "identity reads the core and controller APIs, with no host script")

    def test_worker_uses_the_runner_checkout(self):
        io = aw.StationIO("fixture")
        io.local = False
        with mock.patch.object(aw.subprocess, "run") as run:
            io.munin("munin-decode")
            self.assertIn("worker.example.invalid", run.call_args.args[0])

    def test_manifest_runs_deploy_station_verify(self):
        seen = []
        keep = aw.subprocess.run
        aw.subprocess.run = lambda argv, **kw: seen.append(argv) or subprocess.CompletedProcess(argv, 0, "", "")
        try:
            io_ = aw.StationIO("har", logdir="/nonexistent")
            io_.local = False
            io_.manifest()
        finally:
            aw.subprocess.run = keep
        self.assertEqual(seen[0][1:], ["--ssh", "har", "--verify", "--host", "har"])
        self.assertTrue(seen[0][0].endswith("scripts/deploy_station.sh"))


class Command(unittest.TestCase):
    def test_options_belong_to_their_tier(self):
        for argv in (["t2", "--core", "x"], ["t3", "--stem", "preflight"], ["t2", "--stem", "other"], ["t1", "--set", "A=b"]):
            with redirect_stderr(io.StringIO()), redirect_stdout(io.StringIO()):
                self.assertEqual(aw.main(list(argv)), 2, argv)


class Identity(unittest.TestCase):
    """T2's "identity conforms to the core" (ROADMAP 4.1 rule 11; the core's service_address, core.cpp:305-327),
    on made-up stations with isolated core and controller replies."""

    @staticmethod
    def ask(call, worked, files):
        """A core: its call, the services its tables mark worked, and identity_get's entries."""
        return lambda r: {"status": {"ok": True, "station": call},
                          "services_list": {"ok": True, "services": [{"service": s, "worked": True, "transmit": True} for s in worked]},
                          "identity_get": {"ok": True, "identities": files}}[r["cmd"]]

    @staticmethod
    def check_identity(ask, service, want):
        return aw.identity_check(ask, service, want, lambda req: {"ok": True, "matches": True})

    def test_controller_without_identity_query_cannot_confirm_agreement(self):
        ask = self.ask("QQ0STA", ["alpha"], [{"service": "alpha", "addresses": ["QQ9SELF"]}])
        result, evidence = aw.identity_check(ask, "alpha", "QQ9SELF", lambda req: {"ok": False})
        self.assertEqual(result, "fail")
        self.assertIn("cannot verify the ALE self address", evidence[0])

    def test_controller_self_must_match_first_valid_core_address(self):
        import gale_rx
        with tempfile.TemporaryDirectory() as local:
            controller = gale_rx.Runner.__new__(gale_rx.Runner)
            controller.scan = None
            controller.local_dir = lambda: local
            controller.tables = {"alpha": {"service": "alpha", "keying": {
                "identity_file": "own.txt", "call_pattern": "[A-Z0-9]+", "net_addresses": ["QQ9NET"]}}}
            for addresses, expected in [(["QQ9SELF", "QQ9NET"], "pass"), (["QQ9NET", "QQ9SELF"], "fail")]:
                with open(os.path.join(local, "own.txt"), "w") as f:
                    f.write("\n".join(addresses))
                ask = self.ask("QQ0STA", ["alpha"], [{"service": "alpha", "addresses": addresses}])
                result, evidence = aw.identity_check(ask, "alpha", "QQ9SELF", controller.control_answer)
                self.assertEqual(result, expected, evidence)
                for address in addresses:
                    self.assertNotIn(address, str(evidence))
                if expected == "fail":
                    self.assertIn("ALE self address", evidence[0])
                    self.assertIn("core send address", evidence[0])

    def test_preflight_checks_membership_but_sends_from_the_first_address(self):
        for addresses, expected in [(["LOCAL", "L"], "pass"), (["L", "LOCAL"], "pass"), (["L"], "fail")]:
            ask = self.ask("LOCAL", ["alpha"], [{"service": "alpha", "addresses": addresses}])
            self.assertEqual(self.check_identity(ask, "alpha", "LOCAL")[0], expected)
            self.assertTrue(aw.service_address(ask, "alpha")[0] == addresses[0])

    def test_a_conforming_station_both_services_with_files(self):
        res, ev = self.check_identity(self.ask("QQ0STA", ["alpha", "bravo"], [
            {"service": "alpha", "file_found": True, "addresses": ["QQ9ALFA"]},
            {"service": "bravo", "file_found": True, "addresses": ["QQ9BRAV@", "QQ9SPARE"]}]), "bravo", "QQ9BRAV")
        self.assertEqual(res, "pass", ev)
        self.assertIn(aw.mask("bravo: identity address lengths (send first): 7, 8"), ev)

    def test_a_named_file_that_is_missing_is_red(self):
        res, ev = self.check_identity(self.ask("QQ0STA", ["alpha", "bravo"], [
            {"service": "alpha", "file_found": True, "addresses": ["QQ9ALFA"]},
            {"service": "bravo", "file_found": False, "addresses": []}]), "alpha", "QQ9ALFA")
        self.assertEqual(res, "fail")
        self.assertIn(aw.mask("bravo: its table names an identity file, and it resolves no address (the core refuses to send)"), ev)

    def test_two_services_resolving_to_one_address_are_red(self):
        res, ev = self.check_identity(self.ask("QQ0STA", ["alpha", "bravo"], [
            {"service": "alpha", "file_found": True, "addresses": ["QQ9SAME"]},
            {"service": "bravo", "file_found": True, "addresses": ["QQ9SAME"]}]), "bravo", "QQ9SAME")
        self.assertEqual(res, "fail")
        self.assertIn(aw.mask("alpha and bravo resolve to one address (7 chars)"), ev)
        # Two services with no file both send from the call: one address, red the same way.
        res, ev = self.check_identity(self.ask("QQ0STA", ["alpha", "bravo"], []), "bravo", "QQ0STA")
        self.assertIn(aw.mask("alpha and bravo resolve to one address (6 chars)"), ev)

    def test_a_service_with_no_file_is_reported_not_red(self):
        res, ev = self.check_identity(self.ask("QQ0STA", ["alpha", "bravo"], [
            {"service": "alpha", "file_found": True, "addresses": ["QQ9ALFA"]}]), "alpha", "QQ9ALFA")
        self.assertEqual(res, "pass", ev)
        self.assertIn(aw.mask("bravo: sends from the station call (6 chars) (table names no identity file)"), ev)

    def test_a_file_whose_address_is_the_call_conforms(self):
        # Har's shape: one service, its file's address is also the station's call.
        res, ev = self.check_identity(self.ask("QQ9HARR", ["bravo"], [
            {"service": "bravo", "file_found": True, "addresses": ["QQ9HARR"]}]), "bravo", "QQ9HARR")
        self.assertEqual(res, "pass", ev)

    def test_the_run_s_address_is_its_service_s_resolved_one(self):
        res, ev = self.check_identity(self.ask("QQ0STA", ["bravo"], [
            {"service": "bravo", "file_found": True, "addresses": ["QQ9BRAV"]}]), "bravo", "QQ0STA")
        self.assertEqual(res, "fail")
        self.assertIn(aw.mask("bravo does not hold the address the run uses (6 chars)"), ev)
        res, ev = self.check_identity(self.ask("QQ0STA", ["alpha"], []), "bravo", "QQ0STA")
        self.assertIn(aw.mask("bravo, the run's service, is not worked here"), ev)


class RunUnderIsolatedMode(unittest.TestCase):
    """python3 -I leaves the script's directory off sys.path (fresh_station.py runs T2 that way), so each tool
    that imports gale_sheet or agent_walk finds them from its own directory, whatever the working directory."""

    def run_help(self, tool):
        with tempfile.TemporaryDirectory(dir=os.path.join(ROOT, ".t") if os.path.isdir(os.path.join(ROOT, ".t")) else None) as cwd:
            return subprocess.run([sys.executable, "-I", os.path.join(ROOT, "tools", tool), "--help"], cwd=cwd,
                                  stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)

    def test_agent_walk_imports_under_dash_I(self):
        done = self.run_help("agent_walk.py")
        self.assertNotIn("ModuleNotFoundError", done.stderr)
        self.assertEqual(done.returncode, 2, done.stderr)  # its usage text is printed and exits 2 (a wrong command line)
        self.assertIn("round-trip test's tiers", done.stdout + done.stderr)

    def test_emcon_leg_and_standing_leg_help_exit_0_under_dash_I(self):
        for tool in ("emcon_leg.py", "standing_leg.py"):
            done = self.run_help(tool)
            self.assertEqual(done.returncode, 0, f"{tool}: {done.stderr}")


class MainStripLink(unittest.TestCase):
    """MAIN B (docs/ui-review/PLAN.md, Phase 7): the new profile keeps the link on the strip only (st-link, from ale_calls)
    and MAIN's Call panel shows the last call (main-last-call). The walk reads "up" from the strip and the end from the
    last-call line once the strip no longer lists the peer; ale_calls confirms both."""
    PEER = "QQ9AAA"

    class Page:
        def __init__(self, els):
            self.els, self.keys = els, []

        def do(self, req):
            if req["op"] in ("peek", "text"):
                return {"text": frame_screen("MAIN", "Operate", self.els)}
            self.keys += req["keys"]
            return {}

    def els(self, linked=(), last=True, why="released"):
        strip = W("strip.linked", {"stations": ", ".join(linked)}) if linked else W("strip.no-link")
        els = [{"tid": "st-link", "id": "strip.linked" if linked else "strip.no-link", "text": strip}]
        if last:
            line = W("main-last-call", {"peer": self.PEER, "role": W("main-ale-role.caller"),
                                        "where": W("main-ale-where", {"channel": "N1", "service": "svc"}),
                                        "at": W("main-ale-end.at", {"time": "15:01:00Z"}),
                                        "why": W("main-ale-why", {"why": why}) if why else ""})
            els.append({"tid": "main-last-call", "id": "main-last-call", "in": "main-call", "text": line})
        return els

    class Core:
        station = "A"

        def __init__(self, linked=(), ended=None):
            self.linked, self.ended = linked, ended

        def api(self, req):
            assert req == {"cmd": "ale_calls"}, req
            calls = [{"to": MainStripLink.PEER, "state": self.ended, "channel": "N1", "service": "svc"}] if self.ended else []
            return {"ok": True, "linked": [{"to": a, "role": "caller", "channel": "N1", "service": "svc"} for a in self.linked],
                    "calls": calls, "answers": []}

    def test_the_strip_answers_up_by_the_peer_alone(self):
        page = self.Page(self.els(linked=[self.PEER]))
        shown, line, keys = aw.main_link_walk(self.Core(), page, "up", self.PEER, "this station called", cap_s=1)
        self.assertEqual((shown["state"], shown["peer"], shown["role"], shown["channel"], shown["service"]),
                         ("up", self.PEER, "this station called", None, None))
        self.assertIsNone(aw.main_link_confirmed(self.Core(linked=[self.PEER]), shown))
        self.assertIn("ale_calls' links", aw.main_link_confirmed(self.Core(), shown))

    def test_the_end_is_the_last_call_line_once_the_strip_lets_go(self):
        page = self.Page(self.els())
        shown, line, keys = aw.main_link_walk(self.Core(), page, "ended", self.PEER, "this station called", cap_s=1)
        self.assertEqual((shown["state"], shown["peer"], shown["role"], shown["channel"], shown["service"], shown["why"]),
                         ("ended", self.PEER, "this station called", "N1", "svc", "released"))
        self.assertIsNone(aw.main_link_confirmed(self.Core(ended="ended"), shown))
        # ale_calls says it failed where MAIN's line is read as ended: not confirmed.
        self.assertIsNotNone(aw.main_link_confirmed(self.Core(ended="failed"), shown))

    def test_a_last_call_line_with_the_strip_still_linked_is_not_an_end(self):
        page = self.Page(self.els(linked=[self.PEER]))
        with self.assertRaises(aw.DriverError):
            aw.main_link_walk(self.Core(), page, "ended", self.PEER, "this station called", cap_s=0.5)


if __name__ == "__main__":
    unittest.main()
