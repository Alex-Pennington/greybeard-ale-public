#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""tools/health_sample.py: the dev box health sampler, on fixture /proc, /sys and cgroup trees.

  python3 -I tests/test_health_sample.py

No box is read: each test builds a fake /proc, /sys and cgroup tree in a scratch directory (under
$TMPDIR), samples it, changes its counters, and samples again.
"""
import gzip
import hashlib
import io
import json
import os
import shutil
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(REPO, "tools"))

import health_sample as hs  # noqa: E402

T0 = 1796374800.0  # 2026-12-04T09:00:00Z
HZ = 100
PAGE = 4096
SYS_RX = "system.slice/gale-rx.service"
USER_ENG = "user.slice/user-1000.slice/user@1000.service/app.slice/ale-engine.service"


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)


class Box:
    """A fake box: /proc, /sys and the cgroup tree under one scratch directory."""

    def __init__(self, root):
        self.root = root
        self.r = hs.Roots(os.path.join(root, "proc"), os.path.join(root, "sys"), os.path.join(root, "cg"))
        write(os.path.join(self.r.proc, "loadavg"), "1.10 0.90 0.80 2/300 4000\n")
        write(os.path.join(self.r.proc, "meminfo"),
              "MemTotal:  16000000 kB\nMemFree: 1 kB\nMemAvailable: 12000000 kB\nSwapTotal: 0 kB\nSwapFree: 0 kB\n")
        hw = os.path.join(self.r.sys, "class/hwmon")
        write(os.path.join(hw, "hwmon0/name"), "acpitz\n")
        write(os.path.join(hw, "hwmon0/temp1_input"), "30000\n")
        write(os.path.join(hw, "hwmon1/name"), "coretemp\n")
        write(os.path.join(hw, "hwmon1/temp1_input"), "54000\n")
        write(os.path.join(hw, "hwmon1/temp1_label"), "Package id 0\n")
        write(os.path.join(hw, "hwmon1/temp2_input"), "51000\n")
        write(os.path.join(hw, "hwmon1/temp2_label"), "Core 0\n")
        write(os.path.join(hw, "hwmon2/name"), "hp\n")
        write(os.path.join(hw, "hwmon2/pwm1_enable"), "")  # Har's hp-wmi: a fan mode with no data, no fan*_input
        for i, mhz in enumerate((800000, 3200000)):
            write(os.path.join(self.r.sys, f"devices/system/cpu/cpu{i}/cpufreq/scaling_cur_freq"), f"{mhz}\n")
        self.stat(1000, 10000)
        self.cg(SYS_RX, 0)
        self.cg(USER_ENG, 0)
        self.cg("system.slice/idle.service", 0)
        write(os.path.join(self.r.cgroup, "system.slice/cpu.stat"), "usage_usec 999999999\n")  # a slice: not a unit

    def stat(self, busy, idle):
        write(os.path.join(self.r.proc, "stat"),
              f"cpu  {busy} 0 0 {idle} 0 0 0 0 0 0\ncpu0 1 0 0 1 0 0 0 0 0 0\ncpu1 1 0 0 1 0 0 0 0 0 0\n"
              "intr 1\n")

    def cg(self, rel, usec, mem=50 * 1024 * 1024):
        d = os.path.join(self.r.cgroup, rel)
        write(os.path.join(d, "cpu.stat"), f"usage_usec {usec}\nuser_usec 0\nsystem_usec 0\n")
        write(os.path.join(d, "memory.current"), f"{mem}\n")

    def proc(self, pid, comm, ticks, start, rss_pages=1000, argv=None, cgroup=SYS_RX):
        d = os.path.join(self.r.proc, str(pid))
        # fields 3.. : state ppid pgrp session tty tpgid flags minflt cminflt majflt cmajflt utime stime
        #              cutime cstime priority nice threads itreal starttime vsize rss
        f = ["S", "1", "1", "1", "0", "-1", "0", "0", "0", "0", "0", str(ticks), "0",
             "0", "0", "20", "0", "1", "0", str(start), "0", str(rss_pages)]
        write(os.path.join(d, "stat"), f"{pid} ({comm}) " + " ".join(f) + "\n")
        write(os.path.join(d, "cmdline"), "\0".join(argv or [comm]) + "\0")
        write(os.path.join(d, "cgroup"), f"0::/{cgroup}\n")

    def gone(self, pid):
        shutil.rmtree(os.path.join(self.r.proc, str(pid)))

    def take(self, prev, now):
        return hs.take(self.r, prev, now, clk_tck=HZ, page=PAGE)


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="health-test-")
        self.box = Box(os.path.join(self.tmp, "box"))
        self.logdir = os.path.join(self.tmp, "state")

    def tearDown(self):
        shutil.rmtree(self.tmp)


class Readings(Case):
    def test_machine_readings(self):
        r = self.box.r
        self.assertEqual(hs.cpu_ticks(r), (1000, 11000))
        self.assertEqual(hs.ncpu(r), 2)
        self.assertEqual(hs.loadavg(r), [1.1, 0.9, 0.8])
        self.assertEqual(hs.meminfo(r), {"total_mib": 15625, "used_mib": 3907, "swap_used_mib": 0})
        self.assertEqual(hs.temps(r), {"acpitz/temp1": 30.0, "coretemp/Package id 0": 54.0, "coretemp/Core 0": 51.0})
        self.assertEqual(hs.cpufreq(r), {"mean_mhz": 2000, "max_mhz": 3200})

    def test_no_fan_reading_is_an_empty_map(self):
        # Har: an hp hwmon with only pwm1_enable, and no ACPI fan device
        self.assertEqual(hs.fans(self.box.r), {})

    def test_fans_from_hwmon_and_acpi(self):
        r = self.box.r
        write(os.path.join(r.sys, "class/hwmon/hwmon3/name"), "dell_smm\n")
        write(os.path.join(r.sys, "class/hwmon/hwmon3/fan1_input"), "1850\n")
        cd = os.path.join(r.sys, "class/thermal/cooling_device1")
        write(os.path.join(cd, "type"), "Fan\n")
        write(os.path.join(cd, "cur_state"), "1\n")
        write(os.path.join(cd, "max_state"), "1\n")
        write(os.path.join(r.sys, "class/thermal/cooling_device2/type"), "Processor\n")
        self.assertEqual(hs.fans(r), {"dell_smm/fan1": 1850, "acpi/cooling_device1": "1/1"})

    def test_names_keep_no_arguments(self):
        b = self.box
        b.proc(10, "python3", 0, 5, argv=["/usr/bin/python3", "-I", "/home/u/greybeard-ale/tools/gale_rx.py",
                                         "--freq", "7000000", "--addr", "XYZ"])
        b.proc(11, "m110_lan", 0, 5, argv=["/home/u/bin/m110_lan", "--port", "4999"])
        b.proc(12, "kworker/0:1", 0, 5, argv=[])
        os.remove(os.path.join(b.r.proc, "12", "cmdline"))
        self.assertEqual(hs.proc_name(b.r, "10", "python3"), "python3:gale_rx.py")
        self.assertEqual(hs.proc_name(b.r, "11", "m110_lan"), "m110_lan")
        self.assertEqual(hs.proc_name(b.r, "12", "kworker/0:1"), "kworker/0:1")

    def test_unit_cgroups_are_the_top_most_units(self):
        b = self.box
        b.cg(SYS_RX + "/decode-child", 5)  # a unit's own sub-cgroup is in its cpu.stat already
        b.cg("user.slice/user-1000.slice/session-3.scope", 7)
        got = hs.unit_cgroups(b.r)
        self.assertEqual(sorted(got), sorted([SYS_RX, USER_ENG, "system.slice/idle.service",
                                              "user.slice/user-1000.slice/session-3.scope"]))
        self.assertEqual(hs.unit_label(SYS_RX), "gale-rx.service")
        self.assertEqual(hs.unit_label(USER_ENG), "user:ale-engine.service")


class Sampling(Case):
    def test_first_sample_has_no_deltas(self):
        rec, state = self.box.take(None, T0)
        self.assertTrue(rec["first"])
        self.assertNotIn("units", rec)
        self.assertEqual(rec["t"], "2026-12-04T09:00:00Z")
        self.assertEqual(state["busy"], 1000)

    def test_interval_deltas(self):
        b = self.box
        b.proc(100, "python3", 500, 10, rss_pages=25600,
               argv=["python3", "-I", "tools/gale_rx.py"])                     # long-lived, in gale-rx
        b.proc(200, "ale-engine", 300, 10, rss_pages=5000, cgroup=USER_ENG)   # long-lived, in the user engine
        b.proc(300, "old", 50, 10)                                            # will be replaced by a new pid 300
        b.proc(400, "quiet", 7, 10, rss_pages=10)
        b.cg(SYS_RX, 10_000_000)
        b.cg(USER_ENG, 3_000_000)
        _, s1 = b.take(None, T0)

        b.stat(1000 + 6000, 10000 + 6000)            # 6000 busy of 12000 ticks over 2 CPUs = 1.0 CPU
        b.proc(100, "python3", 500 + 600, 10, rss_pages=25600, argv=["python3", "-I", "tools/gale_rx.py"])
        b.proc(200, "ale-engine", 300 + 5, 10, rss_pages=5000, cgroup=USER_ENG)   # 0.05 s: under PROC_MIN_S
        b.gone(300)
        b.proc(300, "ale3g-decode", 20, 9000, argv=["/x/ale3g-decode", "in.wav"])  # pid reused: all of it is new
        b.proc(400, "quiet", 7, 10, rss_pages=10)
        # gale-rx's cgroup: 6 s of its python, 0.2 s of the new decode, 12 s of children that ended
        b.cg(SYS_RX, 10_000_000 + 18_200_000)
        b.cg(USER_ENG, 3_000_000 + 50_000)
        b.cg("system.slice/new-run.service", 400_000)  # a unit that started in the interval
        rec, s2 = b.take(s1, T0 + 60)

        self.assertNotIn("first", rec)
        self.assertEqual(rec["interval_s"], 60)
        self.assertEqual(rec["cpu"], 1.0)
        units = {u["unit"]: u for u in rec["units"]}
        self.assertEqual(set(units), {"gale-rx.service", "user:ale-engine.service", "new-run.service"})
        self.assertEqual(units["gale-rx.service"]["cpu_s"], 18.2)
        self.assertEqual(units["gale-rx.service"]["gone_s"], 12.0)
        self.assertEqual(units["gale-rx.service"]["mem_mib"], 50)
        self.assertEqual(units["new-run.service"]["cpu_s"], 0.4)
        self.assertEqual(rec["units"][0]["unit"], "gale-rx.service")
        procs = {p["pid"]: p for p in rec["procs"]}
        self.assertEqual(procs[100], {"pid": 100, "name": "python3:gale_rx.py", "unit": "gale-rx.service",
                                      "cpu_s": 6.0, "rss_mib": 100})
        self.assertEqual(procs[300]["name"], "ale3g-decode")
        self.assertEqual(procs[300]["cpu_s"], 0.2)
        self.assertIn(200, procs)  # under PROC_MIN_S, but among the largest by RSS
        self.assertEqual(procs[200]["unit"], "user:ale-engine.service")
        self.assertEqual(procs[200]["cpu_s"], 0.05)
        self.assertEqual(rec["procs"][0]["pid"], 100)
        self.assertNotIn("in.wav", json.dumps(rec))
        self.assertEqual(s2["procs"]["300"], [9000, 20])

    def test_a_gap_gives_no_deltas(self):
        _, s1 = self.box.take(None, T0)
        rec, _ = self.box.take(s1, T0 + hs.MAX_GAP_S + 1)
        self.assertTrue(rec["first"])
        rec, _ = self.box.take(s1, T0 - 5)  # the clock went back
        self.assertTrue(rec["first"])


def tree_digest(root):
    h = hashlib.sha256()
    for dp, dn, fn in sorted(os.walk(root)):
        dn.sort()
        for f in sorted(fn):
            p = os.path.join(dp, f)
            h.update(p.encode())
            with open(p, "rb") as fh:
                h.update(fh.read())
    return h.hexdigest()


class Files(Case):
    def test_sample_appends_and_reads_nothing_back_into_the_box(self):
        before = tree_digest(self.box.root)
        hs.do_sample(self.box.r, self.logdir, 14, now=T0)
        self.box.stat(1100, 10100)
        rec = hs.do_sample(self.box.r, self.logdir, 14, now=T0 + 60)
        self.box.stat(1000, 10000)
        self.assertEqual(tree_digest(self.box.root), before)  # the box's tree is only read
        self.assertEqual(sorted(os.listdir(self.logdir)), ["health-2026-12-04.jsonl", "state.json"])
        with open(os.path.join(self.logdir, "health-2026-12-04.jsonl")) as f:
            lines = [json.loads(ln) for ln in f]
        self.assertEqual(len(lines), 2)
        self.assertTrue(lines[0]["first"])
        self.assertEqual(lines[1], rec)
        self.assertEqual(rec["cpu"], 1.0)

    def test_rotation(self):
        os.makedirs(self.logdir)
        names = {"health-2026-11-19.jsonl.gz": "old", "health-2026-11-20.jsonl": "{}\n",
                 "health-2026-12-03.jsonl": '{"t":"2026-12-03T23:59:00Z"}\n', "notes.txt": "keep",
                 "health-2026-11-01.txt": "keep"}
        for n, body in names.items():
            write(os.path.join(self.logdir, n), body)
        hs.do_sample(self.box.r, self.logdir, 14, now=T0)
        got = sorted(os.listdir(self.logdir))
        self.assertEqual(got, ["health-2026-11-01.txt", "health-2026-11-20.jsonl.gz", "health-2026-12-03.jsonl.gz",
                               "health-2026-12-04.jsonl", "notes.txt", "state.json"])
        with gzip.open(os.path.join(self.logdir, "health-2026-12-03.jsonl.gz"), "rt") as f:
            self.assertEqual(f.read(), '{"t":"2026-12-03T23:59:00Z"}\n')

    def test_summary(self):
        b = self.box
        b.proc(100, "python3", 0, 10, argv=["python3", "tools/gale_rx.py"])
        hs.do_sample(b.r, self.logdir, 14, now=T0)
        # cumulative counters: 30 s of CPU in the first minute (package 70 C), 6 s in the second (52 C)
        for i, (ticks, usec, pkg) in enumerate(((3000, 30_000_000, 70000), (3600, 36_000_000, 52000)), 1):
            b.proc(100, "python3", ticks, 10, argv=["python3", "tools/gale_rx.py"])
            b.cg(SYS_RX, usec)
            write(os.path.join(b.r.sys, "class/hwmon/hwmon1/temp1_input"), f"{pkg}\n")
            hs.do_sample(b.r, self.logdir, 14, now=T0 + 60 * i)
        recs = hs.load(self.logdir, T0 - 1)
        self.assertEqual(len(recs), 3)
        out = io.StringIO()
        hs.summary(recs, 5, True, out=out)
        text = out.getvalue()
        self.assertIn("3 samples", text)
        self.assertRegex(text, r"top units.*\n\s+30\.0%\s+peak\s+50\.0%\s+gone\s+0\.0%\s+gale-rx\.service")
        self.assertIn("python3:gale_rx.py", text)
        self.assertRegex(text, r"70\.0  2026-12-04T09:01:00Z  coretemp/Package id 0")
        self.assertIn("no fan reading on this box", text)
        self.assertRegex(text, r"2026-12-04T09:01:00Z   70\.0 .*gale-rx\.service")
        self.assertEqual(hs.load(self.logdir, T0 + 61), recs[2:])

    def test_main_summary_of_an_empty_window_is_exit_2(self):
        self.assertEqual(hs.main(["summary", "--dir", self.logdir]), 2)

    def test_span(self):
        self.assertEqual(hs.parse_span("60m"), 3600)
        self.assertEqual(hs.parse_span("3h"), 10800)
        with self.assertRaises(Exception):
            hs.parse_span("3x")


class Shipped(unittest.TestCase):
    """deploy/units and both station maps: the sampler is installed the same way on each box."""

    def test_units(self):
        with open(os.path.join(REPO, "deploy/units/greybeard-health.service")) as f:
            svc = f.read()
        self.assertRegex(svc, r"(?m)^ExecStart=/usr/bin/python3 -I %h/greybeard-ale/tools/health_sample\.py sample --idle-cpu-settings \S+ --idle-cpu-output \S+$")
        for line in ("Type=oneshot", "Nice=19", "IOSchedulingClass=idle", "CPUQuota=10%"):
            self.assertRegex(svc, rf"(?m)^{line}$")
        self.assertNotRegex(svc, r"(?m)^\[Install\]")
        with open(os.path.join(REPO, "deploy/units/greybeard-health.timer")) as f:
            tmr = f.read()
        self.assertRegex(tmr, r"(?m)^OnCalendar=\*:\*:00$")
        self.assertRegex(tmr, r"(?m)^\[Install\]\nWantedBy=timers\.target$")

    def test_both_maps_install_it(self):
        import deploy_station as ds
        for station, home, owner in (("har", "/home/rayven", "rayven"), ("gangleri", "/home/mint", "mint")):
            with self.subTest(station=station):
                with open(os.path.join(REPO, "deploy/stations", station + ".map")) as f:
                    m = ds.parse_map(f.read(), home, station + ".map")
                runs = [e["src"] for e in m["entries"] if e["kind"] == "run"]
                self.assertIn("tools/health_sample.py", runs)
                copies = {e["run"]: e for e in m["entries"] if e["kind"] == "copy"}
                for u in ("greybeard-health.service", "greybeard-health.timer"):
                    e = copies[f"{home}/.config/systemd/user/{u}"]
                    self.assertEqual((e["src"], e["owner"], e["group"], e["mode"]),
                                     ("deploy/units/" + u, owner, owner, 0o644))
                self.assertIn(("user", "greybeard-health.timer"), [(e["scope"], e["unit"]) for e in m["enabled"]])


class IdleCpuNotice(unittest.TestCase):
    settings = {
        "quiet_cpu_pct": 30, "excess_cpu_pct": 8, "process_cpu_pct": 45,
        "hold_s": 180, "clear_s": 120, "expected_units": ["receive.service"],
    }

    def sample(self, state, cpu_s=48, activities=("recording_move",), **settings):
        config = dict(self.settings, **settings)
        processes = [
            {"name": "receiver", "unit": "receive.service", "cpu_s": 55},
            {"name": "recording-mover", "pid": 27, "unit": "", "cpu_s": 32},
            {"name": "worker", "unit": "session.scope", "cpu_s": cpu_s},
        ]
        return hs.idle_cpu_notice(
            {"interval_s": 60, "ncpu": 6, "cpu": (120 + 32 + cpu_s) / 60, "procs": processes},
            state, config, activities, mover_cpu_s=32, mover_pids={27},
        )

    def test_activity_seen_between_samples_and_across_restart(self):
        previous = {"instance": 1, "counts": {"send": 2, "recording_move": 4},
                    "active": ["batch_decode"]}
        current = {"instance": 1, "counts": {"send": 3, "recording_move": 5},
                   "active": []}
        self.assertEqual(hs.interval_activities(previous, current),
                         {"send", "batch_decode", "recording_move"})
        self.assertIsNone(hs.interval_activities(previous, dict(current, instance=2)))
        self.assertIsNone(hs.interval_activities(previous, None))

    def test_any_activity_source_can_veto_an_interval(self):
        empty = {"instance": 1, "counts": {}, "active": []}
        before = {"controller": empty, "keyer": empty, "tests": empty}
        after = dict(before, keyer=dict(empty, counts={"send": 1}),
                     tests=dict(empty, counts={"test.service": 100}))
        self.assertEqual(hs.sample_activities(before, after), {"send", "station_test_run"})
        self.assertIsNone(hs.sample_activities(before, dict(after, keyer=None)))

    def test_mover_cpu_is_deducted_when_mover_already_exited(self):
        rec = {"interval_s": 60, "ncpu": 6, "cpu": 2.6,
               "procs": [{"name": "worker", "unit": "", "cpu_s": 30}]}
        notice = hs.idle_cpu_notice(rec, {}, dict(self.settings, hold_s=60, process_cpu_pct=70),
                                    {"recording_move"}, mover_cpu_s=24)
        self.assertIsNone(notice["process"])

    def test_station_settings_validate_and_require_all_thresholds(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "settings.json")
            write(path, json.dumps(self.settings))
            self.assertEqual(hs.notice_settings(path), self.settings)
            for invalid in ({"hold_s": 0}, {"quiet_cpu_pct": 100},
                            {"process_cpu_pct": True}, {"expected_units": "receive"}):
                with self.subTest(invalid=invalid):
                    write(path, json.dumps(dict(self.settings, **invalid)))
                    with self.assertRaises(ValueError):
                        hs.notice_settings(path)
            write(path, json.dumps({"quiet_cpu_pct": 5}))
            with self.assertRaises(ValueError):
                hs.notice_settings(path)

    def test_unavailable_coverage_holds_a_notice_showing(self):
        state = self.sample(self.sample(self.sample({})))
        self.assertEqual(state["process"], "worker")
        held = self.sample(state, activities=None)
        self.assertEqual(held["process"], "worker")
        self.assertEqual(held["high_s"], 0)

    def test_an_active_notice_survives_a_decode_interval(self):
        state = self.sample(self.sample(self.sample({})))
        self.assertEqual(state["process"], "worker")
        for activity in ("batch_decode", "send", "station_test_run"):
            with self.subTest(activity=activity):
                held = self.sample(state, cpu_s=0, activities=(activity,))
                self.assertEqual(held["process"], "worker")
                self.assertEqual((held["candidate"], held["high_s"], held["low_s"]), (None, 0, 0))

    def test_an_active_notice_clears_only_after_clear_s_of_quiet_low_intervals(self):
        state = self.sample(self.sample(self.sample({})))
        state = self.sample(state, cpu_s=0)                                # 60 s low
        self.assertEqual((state["process"], state["low_s"]), ("worker", 60))
        for _ in range(5):                                                 # decodes pause the count
            state = self.sample(state, cpu_s=0, activities=("batch_decode",))
            self.assertEqual((state["process"], state["low_s"]), ("worker", 60))
        state = self.sample(state, cpu_s=0)                                # 120 s low: clears
        self.assertIsNone(state["process"])
        # a high interval between restarts the clear count
        state = self.sample(self.sample(self.sample({})))
        state = self.sample(state, cpu_s=0)                                # 60 s low
        state = self.sample(state)                                         # high: the clear count restarts
        self.assertEqual((state["process"], state["low_s"]), ("worker", 0))
        state = self.sample(state, cpu_s=0)
        self.assertEqual((state["process"], state["low_s"]), ("worker", 60))
        state = self.sample(state, cpu_s=0)
        self.assertIsNone(state["process"])

    def test_with_no_notice_activity_still_resets_the_raise(self):
        state = self.sample(self.sample({}))
        self.assertEqual(state["high_s"], 120)
        state = self.sample(state, activities=("batch_decode",))
        self.assertEqual(state, {"process": None, "candidate": None, "high_s": 0, "low_s": 0})
        state = self.sample(self.sample(state))
        self.assertIsNone(state["process"])                                # 120 s: the hold restarted
        self.assertEqual(self.sample(state)["process"], "worker")          # 180 s quiet hold raises

    def test_flush_keeps_other_process_visible_and_excludes_mover(self):
        state = self.sample({})
        self.assertIsNone(state["process"])
        state = self.sample(state)
        self.assertIsNone(state["process"])
        state = self.sample(state)
        self.assertEqual(state["process"], "worker")
        state = self.sample(state, cpu_s=0)
        self.assertEqual(state["process"], "worker")
        self.assertIsNone(self.sample(state, cpu_s=0)["process"])

    def test_unexpected_load_or_total_excess_can_trigger(self):
        high = self.sample({}, quiet_cpu_pct=50, hold_s=60)
        self.assertEqual(high["process"], "worker")
        station1 = self.sample({}, cpu_s=0, hold_s=60)
        station2 = self.sample({}, cpu_s=0, quiet_cpu_pct=5, hold_s=60)
        self.assertIsNone(station1["process"])
        self.assertEqual(station2["process"], "receiver")

    def test_station_threshold_and_activity_break_streak(self):
        state = self.sample(self.sample({}))
        for activity in ("send", "batch_decode", "station_test_run", "unknown"):
            with self.subTest(activity=activity):
                skipped = self.sample(state, activities=(activity,))
                self.assertIsNone(skipped["process"])
                self.assertEqual(skipped["high_s"], 0)

if __name__ == "__main__":
    unittest.main()
