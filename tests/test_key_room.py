"""tools/key_room.py: choice 6's key room step. Each station's own controller (gale-key, or the station controller on a
radio head) has room this hour for the run's keys, or the step waits, logged, and refuses with exit 2 naming the
station when it cannot.

  python3 -I tests/test_key_room.py

No station and no ssh: the station script (READ_PY) runs here against a scratch directory with a fake gale-key key
socket, a service table and a key record; main() runs with a fake ssh, clock and sleep.
"""
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tools"))

import key_room  # noqa: E402

T0 = 1796360000.0  # 2026-12-04 04:53:20Z


class Clock:
    def __init__(self, t=T0):
        self.t = t
        self.slept = 0.0

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.t += s
        self.slept += s


def ok_proc(rep):
    return subprocess.CompletedProcess([], 0, json.dumps(rep) + "\n", "")


def gale_key(used, per=120, now=T0):
    return {"ok": True, "now": now, "controllers": [{"name": "gale-key", "per_hour": per, "used": used, "times": None}]}


def unit(times, per=120, now=T0):
    return {"ok": True, "now": now,
            "controllers": [{"name": "station controller", "per_hour": per, "used": len(times), "times": times}]}


class Main(unittest.TestCase):
    def run_main(self, answers, *args):
        """answers: station -> a function of the clock's time giving READ_PY's answer (or a CompletedProcess)."""
        clock = Clock()
        lines = []
        calls = []

        def run(argv, **kw):
            station = argv[argv.index("ConnectTimeout=10") + 1]
            calls.append(station)
            self.assertEqual(argv[-3:], ["python3", "-I", "-"])
            self.assertIn("__ARGS__", key_room.READ_PY)
            self.assertNotIn("__ARGS__", kw["input"])
            rep = answers[station](clock.t)
            return rep if isinstance(rep, subprocess.CompletedProcess) else ok_proc(rep)

        with patch.object(key_room, "configured_service", return_value="svc-test") as configured:
            rc = key_room.main(list(args), run=run, clock=clock, sleep=clock.sleep, out=lines.append)
        self.assertEqual(configured.call_count, 0 if "--service" in args else 1)
        return rc, lines, clock, calls

    def test_invalid_service_is_refused_before_reading_a_station(self):
        rc, lines, _, calls = self.run_main({}, "--service", "../outside")
        self.assertEqual(rc, 2)
        self.assertEqual(calls, [])
        self.assertIn("invalid service", lines[0])

    def test_room_at_both_passes_at_once(self):
        rc, lines, clock, calls = self.run_main({"gangleri": lambda t: gale_key(10), "har": lambda t: unit([T0 - 60] * 12)})
        self.assertEqual(rc, 0, lines)
        self.assertEqual(clock.slept, 0)
        self.assertEqual(calls, ["gangleri", "har"])
        self.assertIn("gangleri 110 of 120 (gale-key); har 108 of 120 (station controller); the run needs 100", lines[0])
        self.assertEqual(lines[-1], "key room: every station has room for the run's 100 keys")

    def test_the_2026_12_04_run_waits_for_gangleri_s_gale_key(self):
        """Gangleri's gale-key held 55 keys of the run before when choice 6 started: room 65, and the run took 65 before
        stage 6's second link. The step waits until gale-key counts room for the run, then passes."""
        rc, lines, clock, _ = self.run_main({"gangleri": lambda t: gale_key(55 if t < T0 + 1500 else 15),
                                             "har": lambda t: unit([])})
        self.assertEqual(rc, 0, lines)
        self.assertGreaterEqual(clock.slept, 1500)
        self.assertIn("gangleri 65 of 120 (gale-key), room for the run when its oldest keys leave the hour", lines[0])
        self.assertIn("gangleri 105 of 120 (gale-key)", lines[1])
        self.assertEqual(lines[-1], "key room: every station has room for the run's 100 keys, after 25 min")
        self.assertEqual(len(lines), 3, "a line per change, not per poll")

    def test_one_station_named_is_the_only_one_read(self):
        rc, lines, clock, calls = self.run_main({"gangleri": lambda t: gale_key(110), "har": lambda t: unit([])},
                                                "--station", "har", "--need", "3")
        self.assertEqual(rc, 0, lines)
        self.assertEqual(calls, ["har"])
        self.assertEqual(lines[-1], "key room: every station has room for the run's 3 keys")

    def test_gale_key_at_its_cap_is_read_as_no_room(self):
        rc, lines, _, _ = self.run_main({"gangleri": lambda t: gale_key(120), "har": lambda t: unit([])},
                                        "--max-wait-s", "120")
        self.assertEqual(rc, 2)
        self.assertIn("gangleri 0 of 120 (gale-key)", lines[0])
        self.assertEqual(lines[-1], "refused: gangleri: no room for the run's 100 keys after the 2 min wait")

    def test_the_station_controller_s_key_times_say_when_and_refuse_past_the_wait(self):
        times = [T0 - 3000 + i for i in range(60)]  # 60 keys 50 min ago: 40 must leave, the 40th at T0 + 639
        rc, lines, clock, _ = self.run_main({"gangleri": lambda t: gale_key(0), "har": lambda t: unit(times)},
                                            "--max-wait-s", "300")
        self.assertEqual(rc, 2)
        self.assertEqual(clock.slept, 0, "refused at once: the record shows the room comes back after the wait")
        self.assertIn("har 60 of 120 (station controller), room for the run at 05:03Z", lines[0])
        self.assertEqual(lines[-1], "refused: har: its station controller has room for the run's 100 keys at "
                                    "05:03Z, past the 5 min wait")

    def test_the_station_controller_s_room_inside_the_wait_is_waited_for(self):
        times = [T0 - 3000 + i for i in range(60)]

        def har(t):
            return unit([x for x in times if t - x < 3600], now=t)

        rc, lines, clock, _ = self.run_main({"gangleri": lambda t: gale_key(0), "har": har})
        self.assertEqual(rc, 0, lines)
        self.assertGreaterEqual(clock.slept, 639)
        self.assertLess(clock.slept, 700)

    def test_a_run_bigger_than_the_cap_is_refused_at_once(self):
        rc, lines, clock, _ = self.run_main({"gangleri": lambda t: gale_key(0, per=80), "har": lambda t: unit([])})
        self.assertEqual(rc, 2)
        self.assertEqual(clock.slept, 0)
        self.assertEqual(lines, ["refused: gangleri: the run needs 100 keys and its gale-key allows 80 an hour"])

    def test_a_station_that_cannot_be_read_at_the_start_is_refused(self):
        rc, lines, _, _ = self.run_main({"gangleri": lambda t: gale_key(0),
                                         "har": lambda t: subprocess.CompletedProcess([], 255, "", "ssh: refused")})
        self.assertEqual(rc, 2)
        self.assertEqual(lines, ["refused: har: cannot be read: no answer (ssh exit 255)"])

    def test_a_read_that_fails_while_waiting_is_retried(self):
        def har(t):
            if T0 < t < T0 + 100:
                return {"ok": False, "why": "no answer in 60 s"}
            return unit([])

        rc, lines, _, _ = self.run_main({"gangleri": lambda t: gale_key(50 if t < T0 + 200 else 0), "har": har})
        self.assertEqual(rc, 0, lines)
        self.assertTrue(any("har: cannot be read: no answer in 60 s" in ln for ln in lines))

    def test_the_least_room_of_two_controllers_counts(self):
        rep = {"ok": True, "now": T0, "controllers": [
            {"name": "gale-key", "per_hour": 120, "used": 5, "times": None},
            {"name": "station controller", "per_hour": 120, "used": 30, "times": [T0 - 10] * 30}]}
        st = key_room.judge("har", rep, 100)
        self.assertEqual((st["room"], st["name"], st["ready_in"]), (90, "station controller", 3590))

    def test_every_cap_off_passes_at_once_whatever_the_count(self):
        """Alex, 2026-12-07: "during dev there is no key limit on dummy loads". key-per-hour = off on gale-key and in
        gale-rx.conf: per_hour null, room for any run, no wait."""
        rc, lines, clock, _ = self.run_main({"gangleri": lambda t: gale_key(500, per=None),
                                            "har": lambda t: unit([T0 - 60] * 300, per=None)})
        self.assertEqual(rc, 0, lines)
        self.assertEqual(clock.slept, 0)
        self.assertIn("gangleri no hourly key cap (gale-key); har no hourly key cap (station controller)", lines[0])
        self.assertEqual(lines[-1], "key room: every station has room for the run's 100 keys")

    def test_a_controller_with_its_cap_off_leaves_the_other_s_cap_to_count(self):
        rep = {"ok": True, "now": T0, "controllers": [
            {"name": "gale-key", "per_hour": None, "used": 500, "times": None},
            {"name": "station controller", "per_hour": 120, "used": 30, "times": [T0 - 10] * 30}]}
        st = key_room.judge("har", rep, 100)
        self.assertEqual((st["room"], st["name"], st["ready_in"]), (90, "station controller", 3590))
        self.assertFalse(key_room.has_room(st, 100))
        off = key_room.judge("har", {"ok": True, "now": T0, "controllers": rep["controllers"][:1]}, 100)
        self.assertEqual((off["per_hour"], off["room"], off["never"]), (None, None, None))
        self.assertTrue(key_room.has_room(off, 10 ** 6))


class StationScript(unittest.TestCase):
    """READ_PY, run here as ssh would run it there."""

    def setUp(self):
        base = os.environ.get("TMPDIR") or os.path.join(os.path.dirname(HERE), ".t")
        os.makedirs(base, exist_ok=True)
        self.tmp = tempfile.mkdtemp(prefix="kr.", dir=base)
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.services = os.path.join(self.tmp, "services")
        os.makedirs(self.services)
        self.table(120)
        self.sock = os.path.join(self.tmp, "key.sock")
        self.keys = os.path.join(self.tmp, "unit-keys.jsonl")

    def table(self, per):
        with open(os.path.join(self.services, "amateur.json"), "w") as f:
            json.dump({"service": "amateur", "keying": {"keys_per_hour": per}}, f)

    def gale_key(self, status):
        srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        srv.bind(self.sock)
        srv.listen(4)
        self.addCleanup(srv.close)
        asked = []

        def serve():
            while True:
                try:
                    c, _ = srv.accept()
                except OSError:
                    return
                with c:
                    asked.append(c.recv(4096))
                    c.sendall(json.dumps(status).encode() + b"\n")

        threading.Thread(target=serve, daemon=True).start()
        return asked

    def read(self):
        script = key_room.read_script("amateur", {"key_sock": self.sock, "unit_keys": self.keys,
                                                  "services_dir": self.services,
                                                  "rx_conf": os.path.join(self.tmp, "gale-rx.conf")})
        p = subprocess.run([sys.executable, "-I", "-"], input=script, capture_output=True, text=True, timeout=30)
        return json.loads(p.stdout.strip().splitlines()[-1])

    def test_gale_key_s_own_count_is_read(self):
        asked = self.gale_key({"ok": True, "cap": {"per_hour": 120, "used": 120}, "ready": False})
        rep = self.read()
        self.assertTrue(rep["ok"], rep)
        self.assertEqual(rep["controllers"], [{"name": "gale-key", "per_hour": 120, "used": 120, "times": None}])
        self.assertEqual(asked, [b'{"cmd":"status"}\n'])

    def test_the_table_s_keys_per_hour_holds_gale_key_lower(self):
        self.table(40)
        self.gale_key({"ok": True, "cap": {"per_hour": 120, "used": 3}})
        self.assertEqual(self.read()["controllers"][0]["per_hour"], 40)

    def test_the_station_controller_s_record_counts_the_last_hour_only(self):
        import time
        now = time.time()
        with open(self.keys, "w") as f:
            for t in (now - 4000, now - 3000, now - 10):
                f.write(json.dumps({"t": t, "utc": "x", "service": "amateur"}) + "\n")
            f.write(json.dumps({"t": now - 5, "utc": "x", "service": "other"}) + "\n")  # another service's key
            f.write(json.dumps({"t": now - 6, "utc": "x"}) + "\n")  # an old line, no service: counts for none
            f.write("not json\n")
        rep = self.read()
        self.assertTrue(rep["ok"], rep)
        (c,) = rep["controllers"]
        self.assertEqual((c["name"], c["per_hour"], c["used"]), ("station controller", 120, 2))
        self.assertEqual(len(c["times"]), 2)

    def test_gale_key_with_its_cap_off_is_read_as_no_cap(self):
        self.gale_key({"ok": True, "cap": {"per_hour": None, "used": 300, "resets_at": 0}})
        rep = self.read()
        self.assertTrue(rep["ok"], rep)
        self.assertEqual(rep["controllers"], [{"name": "gale-key", "per_hour": None, "used": 300, "times": None}])

    def test_gale_rx_conf_s_key_per_hour_off_is_read_as_no_cap(self):
        import time
        with open(self.keys, "w") as f:
            f.write(json.dumps({"t": time.time() - 10, "utc": "x", "service": "amateur"}) + "\n")
        with open(os.path.join(self.tmp, "gale-rx.conf"), "w") as f:
            f.write("draws-ssh-hold = yes\nkey-per-hour = off  # dev\n")
        (c,) = self.read()["controllers"]
        self.assertEqual((c["name"], c["per_hour"], c["used"]), ("station controller", None, 1))

    def test_gale_key_without_a_count_is_not_read_as_room(self):
        self.gale_key({"ok": True})
        rep = self.read()
        self.assertFalse(rep["ok"])
        self.assertEqual(rep["why"], "gale-key's status gives no hourly key count")

    def test_no_controller_record_is_not_read_as_room(self):
        rep = self.read()
        self.assertFalse(rep["ok"])
        self.assertIn("neither gale-key nor the station controller's key record", rep["why"])

    def test_an_unreadable_table_is_not_read_as_room(self):
        os.remove(os.path.join(self.services, "amateur.json"))
        rep = self.read()
        self.assertFalse(rep["ok"])
        self.assertEqual(rep["why"], "the amateur table's keys_per_hour cannot be read")


if __name__ == "__main__":
    unittest.main()
