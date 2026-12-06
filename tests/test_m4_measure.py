#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""tools/m4_measure.py and scripts/m4_measure.sh: host-fact parsing, the plan, the summary.

  python3 -I tests/test_m4_measure.py [-v]

No radio, no build and no chain run: canned lscpu, /proc/asound and aplay -l text, a fake sysfs
USB tree, and made-up reports for the pass/fail summary. The synthetic plan must have the live
shape (21 channels in 4 windows) and no frequency may reach the summary. bash -n checks the
script. Scratch goes to a new directory under TMPDIR and is left there.
"""
import contextlib
import copy
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import m4_measure as m4  # noqa: E402

WORK = tempfile.mkdtemp(prefix="test_m4_measure.")

LSCPU = """Architecture:                            x86_64
CPU(s):                                  8
Thread(s) per core:                      1
Model name:                              Intel(R) Core(TM) i7-9700T CPU @ 2.00GHz
CPU max MHz:                             4300.0000
CPU min MHz:                             800.0000
"""
CARDS = """ 0 [PCH            ]: HDA-Intel - HDA Intel PCH
                      HDA Intel PCH at 0xb1220000 irq 140
 1 [CODEC          ]: USB-Audio - USB Audio CODEC
                      Burr-Brown from TI USB Audio CODEC at usb-0000:00:14.0-3, full speed
"""
APLAY = """**** List of PLAYBACK Hardware Devices ****
card 0: PCH [HDA Intel PCH], device 0: CX20632 Analog [CX20632 Analog]
  Subdevices: 1/1
card 1: CODEC [USB Audio CODEC], device 0: USB Audio [USB Audio]
  Subdevices: 1/1
"""


def report(pct=33.0, kept=True, noise=None):
    rep = {
        "when_utc": "2026-11-23T00:00:00Z",
        "host": {"hostname": "hp", "nproc": 8, "no_turbo": "0",
                 "cpu": m4.parse_lscpu(LSCPU), "codecs": {"card0/codec#0": "Conexant CX20632"},
                 "usb_audio": [{"id": "08bb:2902", "maker": "Burr-Brown from TI", "product": "USB Audio CODEC"}]},
        "plan": {"source": "synthetic, live shape", "rate": 8000000, "bw_khz": 7000, "dwell_s": 2.0,
                 "windows": 4, "channels": 21, "per_window": [6, 5, 5, 5]},
        "run": {"wall_s": 30.4, "replay_s": 30.0, "kept_pace": kept, "pace_ratio": 1.013},
        "rows": {"ale_scan": {"cores": 0.5}, "ale_engine": {"cores": 1.5, "words": 12},
                 "m110a_rx": {"cores": 0.3, "runs": 2, "decode_s_per_run": 9.0, "signal_s": 32.0, "exits": [0], "decoded": 2},
                 "m110d_rx": {"cores": 0.3, "runs": 9, "decode_s_per_run": 0.9, "signal_s": 3.0, "exits": [0], "decoded": 9},
                 "wwv": m4.wwv_hook(None)},
        "chain": {"cores": 2.6, "pct_of_machine": pct, "pass_pct": 50.0, "includes_wwv": False},
        "conditions": {"other_load_cores": 2.0, "loadavg_before": ["2.0", "2.0", "2.0"]},
    }
    if noise:
        rep["noise"] = noise
    return rep


class HostFacts(unittest.TestCase):
    def test_lscpu_variants(self):
        c = m4.parse_lscpu(LSCPU)
        self.assertEqual((c["variant"], c["cpus"], c["max_mhz"]), ("i7-9700T", 8, 4300.0))
        self.assertEqual(m4.parse_lscpu(LSCPU.replace("i7-9700T CPU @ 2.00GHz", "i7-9700 CPU @ 3.00GHz"))["variant"],
                         "i7-9700")
        self.assertEqual(m4.parse_lscpu(LSCPU.replace("i7-9700T", "i5-8600"))["variant"], "other")
        self.assertEqual(m4.parse_lscpu("")["variant"], "other")

    def test_asound_cards_and_codec(self):
        cards = m4.parse_asound_cards(CARDS)
        self.assertEqual([(c["index"], c["id"], c["usb"]) for c in cards], [(0, "PCH", False), (1, "CODEC", True)])
        self.assertEqual(m4.parse_codec("Codec: Conexant CX20632\nAddress: 0\n"), "Conexant CX20632")
        self.assertIsNone(m4.parse_codec("Address: 0\n"))

    def test_aplay(self):
        d = m4.parse_aplay_l(APLAY)
        self.assertEqual([(x["card"], x["device"], x["name"]) for x in d],
                         [(0, 0, "CX20632 Analog"), (1, 0, "USB Audio")])

    def test_usb_audio_from_sysfs(self):
        root = tempfile.mkdtemp(dir=WORK)
        for dev, cls, vid, name in (("1-3", "01", "08bb", "USB Audio CODEC"), ("1-4", "03", "046d", "Keyboard")):
            os.makedirs(os.path.join(root, "devs", dev))
            for k, v in (("idVendor", vid), ("idProduct", "2902"), ("manufacturer", "x"), ("product", name)):
                with open(os.path.join(root, "devs", dev, k), "w") as f:
                    f.write(v + "\n")
            intf = os.path.join(root, "devs", dev, dev + ":1.0")
            os.makedirs(intf)
            with open(os.path.join(intf, "bInterfaceClass"), "w") as f:
                f.write(cls + "\n")
            os.symlink(intf, os.path.join(root, dev + ":1.0"))
        got = m4.usb_audio_devices(root)
        self.assertEqual([g["product"] for g in got], ["USB Audio CODEC"])


class Plan(unittest.TestCase):
    def test_synthetic_plan_has_the_live_shape(self):
        text, dials = m4.synthetic_plan(m4.LIVE_SHAPE)
        rate, bw, dwell, shape, centers = m4.plan_shape(text)
        self.assertEqual((rate, bw, dwell, shape), (8000000, 7000, 2.0, [6, 5, 5, 5]))
        flat = [d for w in dials for d in w]
        self.assertEqual(len(set(flat)), 21)
        for c, ds in zip(centers, dials):
            for d in ds:
                self.assertLess(abs(d + 1500 - c), bw * 500 - 50000)     # inside the IF, off the edges
                self.assertGreater(abs(d + 1500 - c), 15000)             # clear of the tuner's DC spot

    def test_plan_shape_ignores_other_lines(self):
        text = "# x\nrate 4000000\nwwv auto 240 25\nwindow 100 1 2 3\nrecord 1:NET\nwindow 200 4\n"
        self.assertEqual(m4.plan_shape(text)[3:], ([3, 1], [100, 200]))


class Summary(unittest.TestCase):
    def test_cpu_pass_noise_unmeasured_is_incomplete(self):
        lines, overall = m4.summarise(report())
        self.assertEqual(overall, "INCOMPLETE")
        text = "\n".join(lines)
        self.assertIn("i7-9700T", text)
        self.assertIn("Conexant CX20632", text)
        self.assertIn("33.0 % of the machine", text)
        self.assertIn(": PASS", text)
        self.assertIn("noise      NOT MEASURED", text)

    def test_over_the_line_fails(self):
        self.assertEqual(m4.summarise(report(pct=50.1))[1], "FAIL")
        self.assertEqual(m4.summarise(report(pct=50.0))[1], "INCOMPLETE")

    def test_falling_behind_fails(self):
        lines, overall = m4.summarise(report(kept=False))
        self.assertEqual(overall, "FAIL")
        self.assertIn("FELL BEHIND", "\n".join(lines))

    def test_noise_fail_fails_and_noise_pass_stays_incomplete_without_wwv(self):
        n = {"status": "FAIL", "off": {"dbfs_per_hz": -100.0}, "on": {"dbfs_per_hz": -97.0}, "rise_db": 3.0,
             "limit_db": 0.1}
        self.assertEqual(m4.summarise(report(noise=n))[1], "FAIL")
        n = dict(n, status="PASS", rise_db=0.0)
        self.assertEqual(m4.summarise(report(noise=n))[1], "INCOMPLETE")

    def test_a_chain_that_decodes_nothing_fails(self):
        rep = report()
        rep["rows"]["ale_engine"]["words"] = 0
        lines, overall = m4.summarise(rep)
        self.assertEqual(overall, "FAIL")
        self.assertIn("ALE (no words)", "\n".join(lines))
        rep = report()
        rep["rows"]["m110d_rx"]["decoded"] = 8
        self.assertEqual(m4.summarise(rep)[1], "FAIL")
        rep["rows"]["m110d_rx"]["decoded"] = 9
        self.assertEqual(m4.summarise(rep)[1], "INCOMPLETE")

    def test_no_frequency_reaches_the_summary(self):
        text, dials = m4.synthetic_plan(m4.LIVE_SHAPE)
        lines, _ = m4.summarise(report())
        out = "\n".join(lines)
        for d in [x for w in dials for x in w] + [m4.TEST_CENTER]:
            for form in (str(d), str(d // 1000), f"{d / 1e6:.3f}"):
                self.assertNotIn(form, out)

    def test_finish_writes_both_files_and_prints_the_procedure(self):
        d = tempfile.mkdtemp(dir=WORK)
        p = os.path.join(d, "m4-report.json")
        with open(p, "w") as f:
            json.dump(report(), f)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = m4.main(["finish", "--report", p])
        self.assertEqual(rc, 0)
        self.assertIn("Coordinator step", buf.getvalue())
        with open(p) as f:
            self.assertEqual(json.load(f)["overall"], "INCOMPLETE")
        with open(os.path.join(d, "m4-report.txt")) as f:
            self.assertIn("M4: INCOMPLETE", f.read())
        with open(p, "w") as f:
            json.dump(report(pct=70.0), f)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(m4.main(["finish", "--report", p]), 1)

    def test_half_a_noise_pair_is_refused(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as e:
            m4.main(["finish", "--report", "x.json", "--noise-off", "a.cs16"])
        self.assertEqual(e.exception.code, 2)

    def test_wwv_hook_is_marked_skip(self):
        self.assertEqual(m4.wwv_hook(None)["status"], "SKIP")
        self.assertIn("WWV HOOK", m4.wwv_hook.__doc__)


PI_LSCPU = """Architecture:                            aarch64
CPU(s):                                  4
Vendor ID:                               ARM
Model name:                              Cortex-A72
CPU max MHz:                             1800.0000
CPU min MHz:                             600.0000
"""
PI_CPUINFO = """processor\t: 0
BogoMIPS\t: 108.00
CPU part\t: 0xd08

Hardware\t: BCM2835
Model\t\t: Raspberry Pi 4 Model B Rev 1.4
"""


class ArmPc(unittest.TestCase):
    """The PC step on a Raspberry Pi (ARM, stdlib only): naming, temperature, throttling and storage."""

    def setUp(self):
        self.d = tempfile.mkdtemp(dir=WORK)

    def test_pi_cpu_is_named(self):
        c = m4.cpu_facts(PI_LSCPU, PI_CPUINFO, "", "Raspberry Pi 4 Model B Rev 1.4")
        self.assertEqual((c["model"], c["variant"], c["arch"], c["max_mhz"], c["board"]),
                         ("Cortex-A72", "other", "aarch64", 1800.0, "Raspberry Pi 4 Model B Rev 1.4"))
        # no lscpu at all: /proc/cpuinfo and cpufreq fill in
        c = m4.cpu_facts("", PI_CPUINFO, "1500000\n")
        self.assertEqual((c["model"], c["max_mhz"]), ("BCM2835", 1500.0))
        self.assertEqual(m4.parse_cpuinfo_model("model name\t: ARMv7 Processor rev 4 (v7l)\n"),
                         "ARMv7 Processor rev 4 (v7l)")
        self.assertEqual(m4.cpu_name("Intel(R) Core(TM) i7-9700T CPU @ 2.00GHz"), "Intel(R) Core(TM) i7-9700T CPU")
        board = os.path.join(self.d, "model")
        with open(board, "wb") as f:
            f.write(b"Raspberry Pi 5 Model B Rev 1.0\0")
        self.assertEqual(m4.board_model(board), "Raspberry Pi 5 Model B Rev 1.0")
        self.assertIsNone(m4.board_model(os.path.join(self.d, "none")))

    def test_platform_row_in_ghz(self):
        h = {"nproc": 4, "cpu": m4.cpu_facts(PI_LSCPU, "", "", "Raspberry Pi 4 Model B Rev 1.4")}
        row = m4.platform_row(h)
        self.assertEqual((row["status"], row["max_ghz"], row["logical_cpus"]), ("PASS", 1.8, 4))
        self.assertEqual(row["why"], "Cortex-A72 on Raspberry Pi 4 Model B Rev 1.4, 4 logical CPUs, max clock 1.80 GHz")
        self.assertNotIn("MHz", json.dumps(row))
        self.assertEqual(m4.platform_row({"nproc": 1, "cpu": m4.cpu_facts("", "", "")})["status"], "NOT MEASURED")

    def test_summary_cpu_line_has_no_mhz(self):
        rep = {"when_utc": "2026-12-04T00:00:00Z", "rows": pc_rows(),
               "host": {"hostname": "x", "nproc": 4, "usb_audio": [],
                        "cpu": m4.cpu_facts(PI_LSCPU, "", "", "Raspberry Pi 4 Model B Rev 1.4")}}
        lines, _, _ = m4.pc_summarise(rep)
        self.assertEqual(lines[1].split(None, 1)[1],
                         "Cortex-A72 on Raspberry Pi 4 Model B Rev 1.4, 4 logical CPUs, max 1.80 GHz")
        rep["host"]["cpu"] = m4.parse_lscpu(LSCPU)
        lines, _, _ = m4.pc_summarise(rep)
        self.assertIn("Intel(R) Core(TM) i7-9700T CPU (i7-9700T), 4 logical CPUs, max 4.30 GHz", lines[1])

    def sysfs(self):
        import health_sample
        return health_sample.Roots(proc=os.path.join(self.d, "proc"), sys_=os.path.join(self.d, "sys"))

    def zone(self, r, n, kind, milli):
        z = os.path.join(r.sys, "class", "thermal", f"thermal_zone{n}")
        os.makedirs(z, exist_ok=True)
        for k, v in (("type", kind), ("temp", str(milli))):
            with open(os.path.join(z, k), "w") as f:
                f.write(v + "\n")

    def test_temperature_from_the_thermal_zone(self):
        r = self.sysfs()
        self.assertEqual(m4.temperature_row(r)["status"], "NOT MEASURED")
        self.zone(r, 0, "cpu-thermal", 48312)
        row = m4.temperature_row(r)
        self.assertEqual((row["status"], row["temp_c"], row["sensor"]), ("PASS", 48.3, "thermal/cpu-thermal"))
        self.zone(r, 0, "cpu-thermal", 86000)
        self.assertEqual(m4.temperature_row(r)["status"], "FAIL")

    def test_temperature_prefers_hwmon(self):
        r = self.sysfs()
        self.zone(r, 0, "cpu-thermal", 30000)
        h = os.path.join(r.sys, "class", "hwmon", "hwmon0")
        os.makedirs(h)
        for k, v in (("name", "cpu_thermal"), ("temp1_input", "61000")):
            with open(os.path.join(h, k), "w") as f:
                f.write(v + "\n")
        self.assertEqual(m4.temperature_row(r)["temp_c"], 61.0)

    def test_throttling(self):
        none = lambda _: None
        self.assertEqual(m4.throttling_row(which=none)["status"], "SKIP")
        pi = lambda _: "/usr/bin/vcgencmd"
        row = m4.throttling_row(which=pi, run=lambda argv: "throttled=0x0\n")
        self.assertEqual((row["status"], row["throttled"], row["why"]), ("PASS", "0x0", "none now or since boot"))
        row = m4.throttling_row(which=pi, run=lambda argv: "throttled=0x20000\n")
        self.assertEqual((row["status"], row["since_boot"]), ("PASS", ["ARM clock capped"]))
        row = m4.throttling_row(which=pi, run=lambda argv: "throttled=0x50000\n")
        self.assertEqual((row["status"], row["why"]), ("FAIL", "since boot: under-voltage, throttled"))
        row = m4.throttling_row(which=pi, run=lambda argv: "throttled=0x4\n")
        self.assertEqual((row["status"], row["now"]), ("FAIL", ["throttled"]))
        self.assertEqual(m4.throttling_row(which=pi, run=lambda argv: "")["status"], "NOT MEASURED")
        seen = []
        m4.throttling_row(which=pi, run=lambda argv: seen.append(argv) or "throttled=0x0")
        self.assertEqual(seen, [["/usr/bin/vcgencmd", "get_throttled"]])

    def test_storage(self):
        space = {"/": (20.0, 58.0), "/store": (900.0, 1800.0)}.__getitem__
        row = m4.storage_row(store="/store", ismount=lambda p: False, space=space)
        self.assertEqual((row["status"], row["store"], row["why"]),
                         ("PASS", "not mounted", "/ 20 of 58 GiB free; no data store mounted"))
        row = m4.storage_row(store="/store", ismount=lambda p: True, space=space)
        self.assertEqual((row["status"], row["store_free_gib"]), ("PASS", 900.0))
        low = {"/": (0.5, 58.0), "/store": (0.2, 1800.0)}.__getitem__
        row = m4.storage_row(store="/store", ismount=lambda p: True, space=low)
        self.assertEqual((row["status"], row["why"]),
                         ("FAIL", "under 1 GiB free: / has 0.5 GiB free; the data store has 0.2 GiB free"))
        row = m4.storage_row(root=self.d)
        self.assertIn(row["status"], ("PASS", "FAIL"))

    def test_new_rows_take_part_in_the_verdict(self):
        rep = {"when_utc": "t", "host": {"hostname": "x", "nproc": 4, "usb_audio": [], "cpu": m4.parse_lscpu("")},
               "rows": pc_rows(throttling={"status": "FAIL", "why": "now: under-voltage"})}
        _, overall, reason = m4.pc_summarise(rep)
        self.assertEqual((overall, reason), ("FAIL", "throttling: now: under-voltage"))


def pc_rows(**over):
    rows = {"headroom": {"status": "PASS", "why": "60 samples"}, "time": {"status": "PASS", "why": "synchronized"},
            "gps_pps": {"status": "SKIP", "why": "no GPS PPS board fitted"},
            "sound_card": {"status": "PASS", "why": "+3.10 ppm +- 0.20 against the host clock"},
            "devices": {"status": "PASS", "why": "2 devices present", "devices": {"CAT port": True, "radio audio": True}},
            "wwv": m4.wwv_pc_hook()}
    rows.update(over)
    return rows


class PcStep(unittest.TestCase):
    """Step 0, the PC with nothing keyed (m4_measure.py pc): the rows and the verdict. Fake trees only."""

    def setUp(self):
        self.d = tempfile.mkdtemp(dir=WORK)

    def pc(self, rows, out=None):
        a = m4.argparse.Namespace(out=out, ppm_secs=600, max_ppm=None, gps_status=None, private=None)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), mock.patch.object(m4, "host_facts", lambda: {
                "hostname": "hp", "nproc": 8, "cpu": m4.parse_lscpu(LSCPU), "usb_audio": []}):
            rc = m4.pc(a, rows)
        return rc, buf.getvalue()

    def test_incomplete_while_wwv_is_off(self):
        rc, text = self.pc(pc_rows(), out=os.path.join(self.d, "rep"))
        self.assertEqual(rc, 0)
        last = text.strip().splitlines()[-1]
        self.assertTrue(last.startswith("Step 0 PC: INCOMPLETE: measured steps pass; not measured: GPS time, WWV"), last)
        self.assertIn("CAT port: present", text)
        with open(os.path.join(self.d, "rep", "step0-pc.json")) as f:
            rep = json.load(f)
        self.assertEqual(rep["overall"], "INCOMPLETE")

    def test_a_fail_names_its_step(self):
        rc, text = self.pc(pc_rows(devices={"status": "FAIL", "why": "radio audio: not present under its stable name",
                                            "devices": {"radio audio": False}}))
        self.assertEqual(rc, 1)
        self.assertIn("Step 0 PC: FAIL: devices: radio audio: not present", text.strip().splitlines()[-1])
        self.assertIn("radio audio: MISSING", text)

    def test_pass(self):
        rc, text = self.pc(pc_rows(gps_pps={"status": "PASS", "why": "PPS lock"}, wwv={"status": "PASS", "why": "x"}))
        self.assertEqual(rc, 0)
        self.assertTrue(text.strip().endswith("Step 0 PC: PASS: every step passes"))

    def test_wwv_stays_a_marked_skip(self):
        self.assertEqual(m4.wwv_pc_hook()["status"], "SKIP")
        self.assertIn("2026-12-01", m4.wwv_pc_hook()["why"])

    def test_time_row(self):
        self.assertEqual(m4.time_row("NTP")["status"], "PASS")
        self.assertEqual(m4.time_row("none")["status"], "FAIL")

    def test_headroom_reads_health_samples(self):
        import health_sample
        now = 1_800_000_000
        hd = os.path.join(self.d, "health")
        os.makedirs(hd)
        with open(health_sample.day_file(hd, now), "w") as f:
            for i in range(3):
                t = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now - 60 * i))
                f.write(json.dumps({"t": t, "ncpu": 8, "cpu": 1.0 + i, "temps": {"coretemp/Package id 0": 50.0 + i},
                                    "mem": {"total_mib": 16000, "used_mib": 4000, "swap_used_mib": 0}}) + "\n")
        row = m4.headroom_row(hd, now=now)
        self.assertEqual(row["status"], "PASS")
        self.assertEqual((row["samples"], row["cpu_peak"], row["pkg_temp_max"]), (3, 3.0, 52.0))
        self.assertIn("4000 of 16000 MiB", row["why"])
        self.assertEqual(m4.headroom_row(os.path.join(self.d, "none"), now=now)["status"], "NOT MEASURED")

    def fake_proc(self, argv, cwd):
        proc = os.path.join(self.d, "proc")
        p = os.path.join(proc, "4242")
        os.makedirs(p)
        with open(os.path.join(p, "cmdline"), "wb") as f:
            f.write(b"\0".join(x.encode() for x in argv) + b"\0")
        os.symlink(cwd, os.path.join(p, "cwd"))
        return proc

    def test_gps_status_of_the_running_tool(self):
        proc = self.fake_proc(["/usr/bin/python3", "-I", "/x/gps_pps.py", "--out-dir", "out", "--quiet"], "/home/u/gps")
        self.assertEqual(m4.gps_status_path(proc), "/home/u/gps/out/status.json")
        self.assertIsNone(m4.gps_status_path(os.path.join(self.d, "empty")))

    def private(self, rtp_env=None):
        d = os.path.join(self.d, "rx-sched")
        os.makedirs(d, exist_ok=True)
        env = os.path.join(self.d, "rtp.env")
        if rtp_env is not None:
            with open(env, "w") as f:
                f.write(rtp_env)
        with open(os.path.join(d, "gale-rx.conf"), "w") as f:
            f.write(f"draws-rtp-env = {env}\n")
        return d

    def pps(self, st, age=0.0, board=True, **kw):
        board_glob = os.path.join(self.d, "board*")
        if board:
            open(os.path.join(self.d, "board-if00"), "w").close()
        path = None
        if st is not None:
            path = os.path.join(self.d, "status.json")
            with open(path, "w") as f:
                json.dump(st, f)
            t = time.time() - age
            os.utime(path, (t, t))
        kw.setdefault("private", self.private())
        return m4.pps_row(path, board_glob, proc=os.path.join(self.d, "noproc"), **kw)

    def test_no_board_no_radio_head_is_skip(self):
        heard = []
        row = self.pps(None, board=False, hear=lambda *a: heard.append(a))
        self.assertEqual(row["status"], "SKIP")
        self.assertEqual(heard, [])

    def test_pps_board_with_no_tool_fails(self):
        self.assertIn("no gps_pps.py is running", self.pps(None)["why"])

    def test_pps_lock(self):
        row = self.pps({"source": "pps", "host_minus_utc_ms": 0.12, "uncertainty_ms": 0.05, "fix": True, "sats": 9})
        self.assertEqual((row["status"], row["timing"]), ("PASS", "GPS PPS"))

    NMEA = {"host_minus_nmea_ms": 70.26, "mean_10s_ms": 70.28, "age_s": 1.9,
            "jitter_1min": {"n": 60, "std_ms": 1.98}, "jitter_10min": {"n": 600, "std_ms": 2.24}}

    def test_nmea_mark_is_judged_as_nmea(self):
        # Gangleri's shape: gps_pps.py with no --nmea-latency-ms, so no UTC offset is claimed.
        row = self.pps({"source": None, "fix": True, "sats": 11, "nmea": dict(self.NMEA)})
        self.assertEqual((row["status"], row["timing"]), ("PASS", "GPS NMEA mark"), row)
        self.assertIn("host minus NMEA 70.3 ms", row["why"])
        self.assertIn("no UTC offset", row["why"])
        self.assertIn("std 2.24 ms over 10 min", row["why"])
        self.assertEqual(row["host_minus_nmea_ms"], 70.28)

    def test_nmea_with_latency_set_reports_the_offset(self):
        row = self.pps({"source": "nmea", "host_minus_utc_ms": 0.3, "uncertainty_ms": 8.0, "fix": True, "sats": 7,
                        "nmea": dict(self.NMEA)})
        self.assertEqual(row["status"], "PASS")
        self.assertIn("host minus UTC 0.3 ms +- 8.0", row["why"])

    def test_nmea_only_one_minute_yet(self):
        n = dict(self.NMEA)
        del n["jitter_10min"]
        self.assertIn("over 1 min", self.pps({"source": None, "fix": True, "sats": 5, "nmea": n})["why"])

    def test_stale_nmea_mark_fails(self):
        n = dict(self.NMEA, age_s=40)
        row = self.pps({"source": None, "fix": True, "sats": 5, "nmea": n})
        self.assertEqual(row["status"], "FAIL")
        self.assertIn("40 s old", row["why"])

    def test_nmea_without_fix_fails(self):
        row = self.pps({"source": None, "fix": False, "sats": 2, "nmea": dict(self.NMEA)})
        self.assertIn("no fix", row["why"])

    def test_no_mark_at_all_fails(self):
        self.assertIn("neither a PPS edge nor an NMEA mark", self.pps({"source": None, "fix": True})["why"])

    def test_stale_status_fails(self):
        self.assertIn("not running", self.pps({"source": "pps"}, age=120)["why"])

    # The radio head (Har's 857Draws unit): its stream's RTCP NOTE and this host's chrony.
    GROUP = "239.255.77.42"   # made up
    HEAD_IP = "10.255.0.9"    # made up
    ENV = f"RTP_DEST={GROUP}\nRTP_PORT=5020\nRTP_IFACE=eno9\n"
    TRACK = {"ref": HEAD_IP, "stratum": 2, "offset_s": -7e-7, "root_delay_s": 1.8e-4,
             "root_dispersion_s": 4.5e-5, "leap": "Normal"}

    def head(self, note, tracking=None, **kw):
        heard = []

        def hear(group, port, iface):
            heard.append((group, port, iface))
            return None if note is None else {"note": note, "sender": self.HEAD_IP}
        row = self.pps(None, board=False, private=self.private(self.ENV), hear=hear,
                       tracking=self.TRACK if tracking is None else tracking, **kw)
        self.assertEqual(heard, [(self.GROUP, 5020, "eno9")])
        for secret in (self.GROUP, self.HEAD_IP, "5020"):
            self.assertNotIn(secret, row["why"])
        return row

    def test_radio_head_on_pps(self):
        row = self.head("time=PPS")
        self.assertEqual((row["status"], row["timing"], row["head_time"]), ("PASS", "radio head", "PPS"), row)
        self.assertIn("chrony follows it: stratum 2, offset -0.7 us, root dispersion 45.0 us", row["why"])

    def test_radio_head_on_pps_host_not_following(self):
        row = self.head("time=PPS", tracking=dict(self.TRACK, ref="10.255.0.1"))
        self.assertEqual(row["status"], "PASS")
        self.assertIn("does not follow it", row["why"])
        self.assertNotIn("host_offset_us", row)

    def test_radio_head_on_ntp_fails(self):
        row = self.head("time=NTP")
        self.assertEqual(row["status"], "FAIL")
        self.assertIn("on NTP, not its GPS PPS", row["why"])

    def test_radio_head_silent(self):
        self.assertEqual(self.head(None)["status"], "NOT MEASURED")

    def test_radio_head_join_error(self):
        def boom(*a):
            raise OSError(19, "No such device")
        row = self.pps(None, board=False, private=self.private(self.ENV), hear=boom, tracking={})
        self.assertEqual(row["status"], "NOT MEASURED")

    def test_sdes_note_and_cname(self):
        import struct
        items = bytes([1, 9]) + b"draws@pi0" + bytes([7, 8]) + b"time=PPS" + b"\0"
        items += b"\0" * (-(4 + len(items)) % 4)
        sdes = struct.pack("!BBHI", 0x81, 202, (4 + len(items)) // 4 - 1, 0xABCD) + items
        sr = struct.pack("!BBHIIIIII", 0x80, 200, 6, 0xABCD, 1, 2, 3, 4, 5)
        self.assertEqual(m4.sdes_items(sr + sdes, 7), {0xABCD: "time=PPS"})
        self.assertEqual(m4.sdes_items(sr + sdes, 1), {0xABCD: "draws@pi0"})
        self.assertEqual(m4.sdes_items(sr[:10], 7), {})

    def test_sdes_from_rtp_send(self):
        import rtp_send
        pkt = rtp_send.rtcp_sr(1, time.time(), 7, 1, 2, "rtp-send@hp", "time=NTP")
        self.assertEqual(m4.sdes_items(pkt, 7), {1: "time=NTP"})

    def test_chrony_tracking_parse(self):
        line = "C0A80001,10.255.0.9,2,1796398479.0,-0.000000698,-0.000000723,0.000008268,-15.861,0.017,0.215,0.000181889,0.000045281,32.4,Normal\n"
        with mock.patch.object(m4.subprocess, "run", lambda *a, **k: m4.subprocess.CompletedProcess(a, 0, line, "")):
            t = m4.chrony_tracking()
        self.assertEqual((t["ref"], t["stratum"], t["leap"]), ("10.255.0.9", 2, "Normal"))
        self.assertAlmostEqual(t["root_dispersion_s"], 4.5281e-5)
        with mock.patch.object(m4.subprocess, "run", lambda *a, **k: m4.subprocess.CompletedProcess(a, 1, "", "")):
            self.assertIsNone(m4.chrony_tracking())


class Script(unittest.TestCase):
    def test_bash_syntax(self):
        r = subprocess.run(["bash", "-n", os.path.join(ROOT, "scripts", "m4_measure.sh")],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_help(self):
        r = subprocess.run(["bash", os.path.join(ROOT, "scripts", "m4_measure.sh"), "--help"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0)
        self.assertIn("M4 in one command", r.stdout)

    def test_pc_flag_is_in_the_help(self):
        r = subprocess.run(["bash", os.path.join(ROOT, "scripts", "m4_measure.sh"), "--help"],
                           capture_output=True, text=True)
        self.assertIn("--pc", r.stdout)
        self.assertNotIn("set -euo", r.stdout)

    def test_own_sender_reaches_the_sound_card_row(self):
        """--own-sender (the take-over's e1): m4_measure.sh passes it, pc gives it to sound_card_ppm.check."""
        r = subprocess.run(["bash", os.path.join(ROOT, "scripts", "m4_measure.sh"), "--help"],
                           capture_output=True, text=True)
        self.assertIn("--own-sender", r.stdout)
        seen = {}
        with mock.patch.object(m4, "pc", lambda a: seen.update(parsed=a.own_sender) or 0):
            m4.main(["pc", "--own-sender"])
            self.assertTrue(seen["parsed"])
            m4.main(["pc"])
            self.assertFalse(seen["parsed"])
        fake_scp = types.SimpleNamespace(unit_env=lambda: {},
                                         check=lambda *a, **kw: seen.update(kw) or {"status": "PASS", "why": "x"})
        fake_dev = types.SimpleNamespace(check=lambda **kw: {"status": "PASS", "why": "x"})
        row = lambda *a, **kw: {"status": "PASS", "why": "x"}  # noqa: E731
        a = m4.argparse.Namespace(out=None, ppm_secs=600, max_ppm=None, gps_status=None, private=None,
                                  own_sender=True)
        with mock.patch.dict(sys.modules, {"sound_card_ppm": fake_scp, "station_devices": fake_dev}), \
                mock.patch.multiple(m4, host_facts=lambda: {"hostname": "hp", "nproc": 8,
                                                            "cpu": m4.parse_lscpu(LSCPU), "usb_audio": []},
                                    platform_row=row, headroom_row=row, temperature_row=row, throttling_row=row,
                                    storage_row=row, time_row=row, pps_row=row, wwv_pc_hook=row), \
                contextlib.redirect_stdout(io.StringIO()):
            m4.pc(a)
        self.assertIs(seen["own_sender"], True)

    def test_bad_argument(self):
        r = subprocess.run(["bash", os.path.join(ROOT, "scripts", "m4_measure.sh"), "--frobnicate"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)


if __name__ == "__main__":
    unittest.main()
