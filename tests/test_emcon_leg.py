"""tools/emcon_leg.py: choice 6's EMCON step, its verdicts and its restore on every path.

  python3 -I tests/test_emcon_leg.py

No station: each station is a fake core (the line API: status, services_list, key_status, bbs_get, bbs_set, emcon,
standing_off; status.keying.grants is the controller's) with a fake station controller and gale-key behind it, and the kiosk walks are stand-ins that act on it
as the screens' acts do. Time is a fake clock.
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import emcon_leg as el  # noqa: E402

SVC = "amateur"


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.t += s


class Station:
    """A station's core with its controller and (where fitted) gale-key. ctl_keeps / gk_keeps: modes a broken
    controller or gale-key keeps through EMCON; core_keeps: modes a broken core keeps."""

    def __init__(self, name, modes=("ale", "routing", "machine", "auto_qsl"), head=False, emcon=False,
                 ctl_keeps=(), gk_keeps=(), core_keeps=(), written=0, routing=False, machine=False, ack="off"):
        self.station, self.modes, self.head, self.emcon = name, list(modes), head, emcon
        self.core, self.ctl, self.gk = set(), set(), set()
        self.ctl_keeps, self.gk_keeps, self.core_keeps = set(ctl_keeps), set(gk_keeps), set(core_keeps)
        self.written = written
        self.bbs = {"machine_mode": machine, "ack": ack, "routing": routing}
        self.asked = []

    def grant(self, m):
        if m != "ale":
            self.core.add(m)
        self.ctl.add(m)
        if not self.head:
            self.gk.add(m)

    def api(self, req):
        cmd = req["cmd"]
        self.asked.append(cmd)
        if cmd == "status":
            k = {"standing": sorted(self.core), "gale_key_fitted": not self.head, "held": 0,
                 "grants": [{"service": SVC, "mode": m} for m in sorted(self.ctl)]}
            return {"ok": True, "emcon": self.emcon, "written": self.written, "queued": 0, "keying": k}
        if cmd == "services_list":
            return {"ok": True, "services": [{"service": SVC, "automatic_modes": self.modes}]}
        if cmd == "bbs_get":
            return dict({"ok": True}, **self.bbs)
        if cmd == "bbs_set":
            for k in ("machine_mode", "ack", "routing"):
                if k in req:
                    self.bbs[k] = req[k]
            return {"ok": True}
        if cmd == "emcon":
            self.emcon = req["on"] == "Y"
            if self.emcon:
                self.core &= self.core_keeps
                self.ctl &= self.ctl_keeps
                self.gk &= self.gk_keeps
            return {"ok": True, "emcon": self.emcon}
        if cmd == "standing_off":
            m = req["mode"]
            self.core.discard(m)
            self.ctl.discard(m)
            self.gk.discard(m)
            return {"ok": True, "mode": m, "on": False}
        raise AssertionError(cmd)

    def gk_read(self):
        return set(self.gk)


class Walks:
    """The kiosk's acts, as the screens do them: each grant on the station, EMCON by the core's own call."""

    def __init__(self, st, fail=None, screen_stale=False):
        self.st, self.fail, self.screen_stale, self.done = st, fail, screen_stale, []

    def _go(self, what):
        self.done.append(what)
        if self.fail == what:
            raise RuntimeError(f"{what}: the screen says no")

    def grant_bbs(self):
        self._go("bbs")
        self.st.bbs.update(machine_mode=True, ack="auto QSL")
        self.st.grant("machine")
        self.st.grant("auto_qsl")
        return "BBS-SETUP: machine mode ON (y); Acknowledge auto QSL (y)"

    def grant_routing(self):
        self._go("routing")
        self.st.bbs["routing"] = True
        self.st.grant("routing")
        return "BBS-ROUTES: routing ON (y)"

    def grant_ale(self):
        self._go("ale")
        self.st.grant("ale")
        return "STEPS: ALE ANSWER granted"

    def emcon(self, on):
        self._go(f"emcon {'on' if on else 'off'}")
        self.st.api({"cmd": "emcon", "on": "Y" if on else "N"})
        return f"SETTINGS e, y: radio silence {'ON' if on else 'off'}"

    def screen(self, cap_s):
        words = {"machine": "machine mode", "auto_qsl": "auto-QSL", "routing": "routing"}
        g = ", ".join(f"{words[m]} ({SVC})" for m in sorted(self.st.core)) or "none"
        if self.screen_stale:
            g = "machine mode (amateur)"
        return {"emcon": "ON" if self.st.emcon else "off", "ale": "ON" if "ale" in self.st.ctl else "off", "grants": g}


def check(st, walks=None, gk=True):
    lines, clock = [], Clock()
    w = walks or Walks(st)
    rc = el.station_check(st, SVC, lines.append, walks=w, gk=(st.gk_read if gk and not st.head else None),
                          sleep=clock.sleep, clock=clock)
    return rc, lines, w


class Reads(unittest.TestCase):
    def test_wanted_is_the_table_s_modes_in_grant_order(self):
        st = Station("g")
        self.assertEqual(el.wanted(st.api({"cmd": "services_list"}), SVC, st.api({"cmd": "status"})),
                         (["machine", "auto_qsl", "routing", "ale"], []))

    def test_a_radio_head_is_granted_no_routing_and_says_so(self):
        """#119: a radio head's station controller grants machine, auto_qsl and ale; never routing."""
        st = Station("h", head=True)
        modes, skipped = el.wanted(st.api({"cmd": "services_list"}), SVC, st.api({"cmd": "status"}))
        self.assertEqual(modes, ["machine", "auto_qsl", "ale"])
        self.assertEqual([m for m, _ in skipped], ["routing"])

    def test_a_table_with_one_of_machine_and_auto_qsl_is_refused(self):
        st = Station("g", modes=("machine", "ale"))
        with self.assertRaises(el.Refused):
            el.wanted(st.api({"cmd": "services_list"}), SVC, st.api({"cmd": "status"}))

    def test_grant_modes_reads_both_shapes_and_none_when_unreadable(self):
        self.assertEqual(el.grant_modes([{"service": SVC, "mode": "ale"}, "routing"]), {"ale", "routing"})
        self.assertIsNone(el.grant_modes(None))

    def test_busy_names_what_waits(self):
        self.assertEqual(el.busy_why({"written": 2, "keying": {"gale_key": "busy"}}), ["gale-key busy (keyed)", "2 written"])
        self.assertEqual(el.busy_why({"written": 0, "queued": 0, "keying": {}}), [])


class ScreenWords(unittest.TestCase):
    def test_the_settings_lines_read_both_profiles_words(self):
        """SETTINGS' radio silence and ALE answers lines match the ON and OFF words each profile's sheet draws (Task
        1.8: OFF in new, off in classic), and each reads back as "ON" or "off"."""
        import gale_sheet
        for p in ("classic", "new"):
            for line_rx, on_words, tag in ((el.EMCON_LINE, el.EMCON_ON, "settings-emcon"), (el.ALE_LINE, el.ALE_ON, "settings-ale")):
                for state, want in (("on", "ON"), ("off", "off")):
                    word = gale_sheet.words(f"{tag}.{state}", profile=p)
                    line = gale_sheet.words(f"{tag}.before", profile=p) + word + gale_sheet.words(f"{tag}.after.on", profile=p)
                    m = line_rx.search("SETTINGS\n" + line + "\n")
                    self.assertIsNotNone(m, (p, line))
                    self.assertEqual(el.state_word(m, on_words), want, (p, line))


class StationCheck(unittest.TestCase):
    def test_gale_key_station_passes_and_is_restored(self):
        st = Station("gangleri")
        rc, lines, w = check(st)
        self.assertEqual(rc, 0, "\n".join(lines))
        self.assertEqual(w.done, ["bbs", "routing", "ale", "emcon on", "emcon off"])
        text = "\n".join(lines)
        self.assertIn("PASS gangleri: EMCON on revoked every grant: none in the core, at the station controller or at "
                      "gale-key (machine mode, auto-QSL, routing, ALE answers were on)", text)
        self.assertIn("MEASURED gangleri: EMCON on to every grant revoked", text)
        self.assertIn("PASS gangleri: EMCON off granted nothing back", text)
        self.assertIn("PASS gangleri: restored", text)
        self.assertFalse(st.emcon)
        self.assertEqual(st.bbs, {"machine_mode": False, "ack": "off", "routing": False})

    def test_radio_head_passes_with_machine_auto_qsl_and_ale(self):
        st = Station("har", head=True)
        rc, lines, w = check(st)
        self.assertEqual(rc, 0, "\n".join(lines))
        self.assertEqual(w.done, ["bbs", "ale", "emcon on", "emcon off"])
        self.assertIn("har: routing not granted here", "\n".join(lines))

    def test_a_controller_that_keeps_a_grant_through_emcon_fails_and_is_still_restored(self):
        st = Station("har", head=True, ctl_keeps=("ale",))
        rc, lines, _ = check(st)
        self.assertEqual(rc, 1)
        text = "\n".join(lines)
        self.assertIn(f"FAIL har: EMCON on did not revoke every grant within {el.REVOKE_S} s: the station controller: "
                      "ALE answers", text)
        self.assertIn("PASS har: restored", text)   # standing_off took it, and EMCON is off again
        self.assertFalse(st.emcon)

    def test_gale_key_that_keeps_a_grant_fails(self):
        st = Station("gangleri", gk_keeps=("machine",))
        rc, lines, _ = check(st)
        self.assertEqual(rc, 1)
        self.assertIn("gale-key: machine mode", "\n".join(lines))

    def test_a_core_that_keeps_a_mode_fails(self):
        st = Station("gangleri", core_keeps=("routing",))
        rc, lines, _ = check(st)
        self.assertEqual(rc, 1)
        self.assertIn("the core: routing", "\n".join(lines))

    def test_a_screen_that_still_shows_a_grant_fails(self):
        st = Station("gangleri")
        rc, lines, _ = check(st, Walks(st, screen_stale=True))
        self.assertEqual(rc, 1)
        self.assertIn("FAIL gangleri: the screen with EMCON on", "\n".join(lines))

    def test_a_failed_grant_fails_and_nothing_is_left_on(self):
        st = Station("gangleri")
        w = Walks(st, fail="ale")
        rc, lines, _ = check(st, w)
        self.assertEqual(rc, 1)
        self.assertNotIn("emcon on", w.done)
        self.assertIn("FAIL gangleri: a grant", "\n".join(lines))
        self.assertEqual((st.core, st.ctl, st.gk), (set(), set(), set()))
        self.assertEqual(st.bbs, {"machine_mode": False, "ack": "off", "routing": False})

    def test_a_failed_emcon_off_walk_still_leaves_emcon_off(self):
        st = Station("gangleri")
        rc, lines, _ = check(st, Walks(st, fail="emcon off"))
        self.assertEqual(rc, 1)
        self.assertFalse(st.emcon)
        self.assertIn("PASS gangleri: restored", "\n".join(lines))

    def test_emcon_on_already_is_refused_before_any_act(self):
        st = Station("gangleri", emcon=True)
        w = Walks(st)
        with self.assertRaises(el.Refused):
            check(st, w)
        self.assertEqual(w.done, [])

    def test_a_station_with_traffic_written_is_never_granted(self):
        """A grant can key traffic already written; no key goes on the air in this step."""
        st = Station("gangleri", written=1)
        rc, lines, w = check(st)
        self.assertEqual(rc, 1)
        self.assertEqual(w.done, [])
        self.assertIn(f"FAIL gangleri: not idle within {el.IDLE_S} s: 1 written", "\n".join(lines))

    def test_settings_before_are_put_back(self):
        st = Station("gangleri", routing=True, machine=True, ack="auto QSL")
        rc, lines, _ = check(st)
        self.assertEqual(rc, 0, "\n".join(lines))
        self.assertEqual(st.bbs, {"machine_mode": True, "ack": "auto QSL", "routing": True})


class Run(unittest.TestCase):
    def test_both_stations_in_turn(self):
        ios = {"gangleri": Station("gangleri"), "har": Station("har", head=True)}
        lines = []
        orig = el.station_check
        seen = []

        def fake(io, service, out, gk=None, **_k):
            seen.append(io.station)
            return 0
        el.station_check = fake
        try:
            self.assertEqual(el.run(ios, SVC, out=lines.append), 0)
        finally:
            el.station_check = orig
        self.assertEqual(seen, ["gangleri", "har"])

    def test_emcon_on_at_either_station_refuses_before_any_act(self):
        ios = {"gangleri": Station("gangleri"), "har": Station("har", head=True, emcon=True)}
        with self.assertRaises(el.Refused):
            el.run(ios, SVC, out=lambda s: None)
        self.assertNotIn("bbs_set", ios["gangleri"].asked)

    def test_step_line(self):
        self.assertEqual([el.step_line(x) for x in (0, 1, 2, 3)],
                         ["exit 0", "exit 1", "refused (exit 2)", "driver error (exit 3)"])




class ControllerRead(unittest.TestCase):
    def test_the_controller_s_grants_are_status_keying_grants(self):
        class Io:
            station = "x"

            def __init__(self, rep):
                self.rep = rep

            def api(self, req):
                assert req["cmd"] == "status", req
                return self.rep
        self.assertEqual(el.controller_grants(Io({"ok": True, "keying": {"standing": ["machine"],
                                                                         "grants": [{"service": SVC, "mode": "ale"}]}})),
                         {"ale"})
        self.assertIsNone(el.controller_grants(Io({"ok": True, "keying": {"standing": []}})), "no grants: not read")
        self.assertEqual(el.core_grants({"keying": {"standing": ["machine"], "grants": [{"service": SVC, "mode": "ale"}]}}),
                         {"machine": ""}, "the core's own modes are standing only")


if __name__ == "__main__":
    unittest.main()
