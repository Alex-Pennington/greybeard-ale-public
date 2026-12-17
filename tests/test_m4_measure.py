#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""tools/m4_measure.py and scripts/m4_measure.sh: host-fact parsing, the plan, the summary.

  python3 -I tests/test_m4_measure.py [-v]

No radio or build. A fake scanner runs a CPU-bound WWV child. Other tests use canned lscpu, /proc/asound and aplay -l text, a fake sysfs
USB tree, and made-up reports for the pass/fail summary. The synthetic plan must have the live
shape (21 channels in 4 windows) and no frequency may reach the summary. --modems-only's stream
pieces, judges and summary are checked on made-up decoder output. bash -n checks the script. Scratch goes to a new directory under TMPDIR and is left there.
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
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from station_fixture import example_tree  # noqa: E402
EXAMPLE = example_tree()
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
                 "wwv": {"status": "SKIP", "why": "legacy report"}},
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
        self.assertIn("service ars", text.splitlines())      # ale-scan refuses a plan with no service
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

    def test_refuse_old_loader_failure_and_zero_window_without_cpu(self):
        path = m4.Path(tempfile.mkdtemp(dir=WORK), "m4-report.json")
        for wall, rc in ((0.0, 0), (0.04, 0), (0.2, 127)):
            rep = report(pct=50.2)
            rep["run"]["wall_s"] = wall
            rep["rows"]["ale_scan"]["exit"] = rc
            path.write_text(json.dumps(rep))
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
                self.assertEqual(m4.main(["finish", "--report", str(path)]), 2)
            self.assertIn("REFUSED", buf.getvalue())
            self.assertNotIn("50.2", buf.getvalue())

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

    def test_wwv_failure_invalidates_measurement(self):
        for log in ("", "WWV block done (NOT confirmed, exit 256)"):
            rep = report()
            rep["rows"]["wwv"] = m4.wwv_result(log, 0)
            self.assertEqual(m4.summarise(rep)[1], "FAIL")


class WWV(unittest.TestCase):
    def test_wwv_hook_and_child_cpu(self):
        d = m4.Path(tempfile.mkdtemp(dir=WORK))
        (d / "bin").mkdir()
        (d / "data").mkdir()
        rate = 1_000_000
        text, _ = m4.synthetic_plan([1], rate=rate)
        plan = m4.wwv_plan(text + "wwv auto 60 25\n")
        self.assertEqual([line for line in plan.splitlines() if line.startswith("wwv ")],
                         ["wwv 5000000 60 0.05"])
        (d / "data/scan.plan").write_text(plan)
        (d / "data/ale_segment.cs16").write_bytes(bytes(rate * 4))
        modem = {"rate": 8000, "offset_hz": 0, "file": "unused", "secs": 1}
        (d / "bundle.json").write_text(json.dumps({"a110": modem, "d110": modem, "plan_source": "test"}))

        def program(name, body):
            path = d / "bin" / name
            path.write_text("#!" + sys.executable + "\n" + body)
            path.chmod(0o755)

        program("ale-engine", "import time; time.sleep(10)")
        program("wwv_live", """import sys, time
assert any(sys.stdin.buffer.read(4096))
while time.process_time() < 0.12:
    pass
""")
        program("ale-scan", """import resource, subprocess, sys
from pathlib import Path
args = sys.argv
live = args[args.index("--wwv-live") + 1]
assert Path(live) == Path(__file__).with_name("wwv_live")
assert args[args.index("--wwv-first-mins") + 1] == "0"
files = dict(args[i+1].split("=", 1) for i, arg in enumerate(args) if arg == "--replay")
assert files["4900000"] != files["9000000"]
with open(files["4900000"], "rb") as stream:
    subprocess.run([live], stdin=stream, check=True)
ru = resource.getrusage(resource.RUSAGE_CHILDREN)
Path("child.cpu").write_text(str(ru.ru_utime + ru.ru_stime))
print("ale-scan: WWV block done (NOT confirmed, exit 0)", file=sys.stderr)
""")
        out = d / "report"
        with mock.patch.object(m4, "host_facts", return_value={"nproc": 4, "loadavg_before": []}), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(m4.main(["run", "--bundle", str(d), "--out", str(out),
                                      "--secs", "1", "--no-modems"]), 0)
        rep = json.loads((out / "m4-report.json").read_text())
        child = float((out / "child.cpu").read_text())
        self.assertGreaterEqual(child, 0.11)
        rows = rep["rows"]
        self.assertGreaterEqual(rows["ale_scan"]["cpu_s"] + 0.005, child)
        self.assertEqual(rows["wwv"]["status"], "PASS")
        self.assertTrue(rep["chain"]["includes_wwv"])
        self.assertAlmostEqual(rep["chain"]["cores"], rows["ale_scan"]["cores"] + rows["ale_engine"]["cores"])

        # Even an immediate successful exit must not produce a CPU report.
        (d / "bin/ale-scan").unlink()
        (d / "bin/ale-scan").symlink_to("/bin/true")
        buf = io.StringIO()
        with mock.patch.object(m4, "host_facts", return_value={"nproc": 4, "loadavg_before": []}), \
                contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            self.assertEqual(m4.main(["run", "--bundle", str(d), "--out", str(d / "short"),
                                      "--secs", "1", "--no-modems"]), 2)
        self.assertIn("REFUSED", buf.getvalue())
        self.assertNotIn("run: chain", buf.getvalue())
        self.assertFalse((d / "short/m4-report.json").exists())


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


def fake_sys(zones=(("cpu-thermal", 61250),), cpus=((1500000, 2400000),) * 4, fans=(3120,)):
    """A fake /sys: thermal zones (type, milli-C), cpufreq per CPU (cur kHz, max kHz), hwmon fans (rpm)."""
    root = tempfile.mkdtemp(dir=WORK)
    def put(rel, text):
        path = os.path.join(root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(text)
    for i, (kind, mc) in enumerate(zones):
        put(f"class/thermal/thermal_zone{i}/type", kind + "\n")
        put(f"class/thermal/thermal_zone{i}/temp", f"{mc}\n")
    for i, (cur, top) in enumerate(cpus):
        put(f"devices/system/cpu/cpu{i}/cpufreq/scaling_cur_freq", f"{cur}\n")
        put(f"devices/system/cpu/cpu{i}/cpufreq/cpuinfo_max_freq", f"{top}\n")
    put("devices/system/cpu/online", "0-3\n")
    for i, rpm in enumerate(fans):
        put(f"class/hwmon/hwmon{i}/name", "pwmfan\n")
        put(f"class/hwmon/hwmon{i}/fan1_input", f"{rpm}\n")
    return root


class Thermal(unittest.TestCase):
    """run's thermal conditions: sysfs only, a Raspberry Pi 5's shape (cpu-thermal, 4 CPUs, pwmfan)."""

    def test_sample_reads_zones_cpufreq_and_fan(self):
        root = fake_sys(zones=(("cpu-thermal", 61250), ("rp1_adc", 40000)))
        s = m4.thermal_sample(root)
        self.assertEqual(s["zones"], {"cpu-thermal": 61.25, "rp1_adc": 40.0})
        self.assertEqual(s["cur_khz"], {f"cpu{i}": 1500000 for i in range(4)})
        self.assertEqual(s["max_khz"]["cpu3"], 2400000)
        self.assertEqual(s["fan_rpm"], [3120])

    def test_sample_with_nothing_readable(self):
        s = m4.thermal_sample(tempfile.mkdtemp(dir=WORK))
        self.assertEqual(s, {"zones": {}, "cur_khz": {}, "max_khz": {}, "fan_rpm": []})
        t = m4.thermal_summary([s])
        self.assertIsNone(t["temp_c_max"])
        self.assertIsNone(t["cpu_clock"])
        self.assertIsNone(t["fan_rpm"])
        self.assertIn("no thermal zone read", m4.thermal_line(t))
        self.assertIn("no fan read", m4.thermal_line(t))

    def test_unreadable_values_are_skipped(self):
        root = fake_sys()
        with open(os.path.join(root, "class/thermal/thermal_zone0/temp"), "w") as f:
            f.write("garbage\n")
        self.assertEqual(m4.thermal_sample(root)["zones"], {})

    def test_summary_max_last_and_lowest_clock(self):
        seq = [m4.thermal_sample(fake_sys(zones=(("cpu-thermal", mc),), cpus=((cur, 2400000),) * 4, fans=(rpm,)))
               for mc, cur, rpm in ((55000, 2400000, 0), (82100, 1500000, 6200), (79400, 2400000, 5800))]
        t = m4.thermal_summary(seq)
        self.assertEqual(t["samples"], 3)
        self.assertEqual((t["hottest_zone"], t["temp_c_max"], t["temp_c_last"]), ("cpu-thermal", 82.1, 79.4))
        self.assertEqual(t["cpu_clock"]["cpu0"], {"min_ghz": 1.5, "last_ghz": 2.4, "max_ghz": 2.4})
        self.assertEqual(t["clock_min_pct"], 62.5)
        self.assertEqual(t["fan_rpm"], {"min": 0, "max": 6200, "last": 5800})
        line = m4.thermal_line(t)
        self.assertIn("max 82.1 C, last 79.4 C", line)
        self.assertIn("lowest clock 1.50 of 2.40 GHz (62.5 %", line)
        self.assertIn("fan max 6200 rpm, last 5800 rpm", line)
        self.assertNotIn("MHz", line)
        self.assertNotIn("kHz", line)

    def test_one_slow_cpu_is_the_one_named(self):
        s = m4.thermal_sample(fake_sys(cpus=((2400000, 2400000), (2400000, 2400000), (1000000, 2400000),
                                             (2400000, 2400000))))
        t = m4.thermal_summary([s])
        self.assertEqual(t["clock_min_cpu"], "cpu2")
        self.assertIn("cpu2", m4.thermal_line(t))

    def test_cpus_sort_by_number(self):
        s = m4.thermal_sample(fake_sys(cpus=((2400000, 2400000),) * 12))
        self.assertEqual(list(m4.thermal_summary([s])["cpu_clock"])[:3], ["cpu0", "cpu1", "cpu2"])

    def test_sampler_reads_at_start_and_at_stop(self):
        calls = []
        sampler = m4.ThermalSampler(every=60.0, sample=lambda: calls.append(1) or
                                    {"zones": {"cpu-thermal": 50.0 + len(calls)}, "cur_khz": {}, "max_khz": {},
                                     "fan_rpm": []})
        sampler.start()
        deadline = time.monotonic() + 5
        while not calls and time.monotonic() < deadline:
            time.sleep(0.01)
        sampler.stop.set()
        sampler.join(5)
        self.assertFalse(sampler.is_alive())
        t = sampler.result()
        self.assertEqual(t["samples"], 2)
        self.assertEqual((t["temp_c_max"], t["temp_c_last"]), (52.0, 52.0))

    def test_summary_carries_the_thermal_line_and_keeps_the_verdict(self):
        rep = report()
        rep["conditions"]["thermal"] = m4.thermal_summary([m4.thermal_sample(fake_sys(zones=(("cpu-thermal", 84900),)))])
        lines, overall = m4.summarise(rep)
        self.assertEqual(overall, "INCOMPLETE")
        self.assertIn("  thermal    hottest zone cpu-thermal: max 84.9 C", "\n".join(lines))

    def test_a_report_without_thermal_still_summarises(self):
        lines, _ = m4.summarise(report())
        self.assertFalse(any(x.startswith("  thermal") for x in lines))


class PrepareTxBin(unittest.TestCase):
    def test_m110a_tx_comes_from_tx_bin(self):
        """--arch aarch64: the rx programs are aarch64, m110a_tx is a native build run here (--tx-bin)."""
        d = tempfile.mkdtemp(dir=WORK)
        for sub in ("build", "rx", "tx", "t5", "bundle/data"):
            os.makedirs(os.path.join(d, sub), exist_ok=True)
        for p in ("build/ale-scan", "build/ale-engine", "rx/m110a_rx", "rx/m110d_rx"):
            open(os.path.join(d, p), "w").close()
        for where, word in (("rx", "rx-dir"), ("tx", "tx-dir")):
            p = os.path.join(d, where, "m110a_tx")
            with open(p, "w") as f:
                f.write(f"#!/bin/sh\necho {word} >&2\nexit 3\n")
            os.chmod(p, 0o755)
        plan = os.path.join(d, "plan")
        with open(plan, "w") as f:
            f.write("rate 8000000\nwindow 9000000 9001000\n")
        open(os.path.join(d, "bundle/data/ale_segment.cs16"), "wb").close()
        a = m4.argparse.Namespace(bundle=os.path.join(d, "bundle"), build=os.path.join(d, "build"),
                                  modem_bin=os.path.join(d, "rx"), tx_bin=os.path.join(d, "tx"),
                                  t5=os.path.join(d, "t5"), plan=plan, shape=None, remake=False, seg_secs=1.0,
                                  wwv_live=os.path.join(d, "build/ale-scan"), a110_secs=1, modem_commit="", repo_commit="")
        with self.assertRaises(SystemExit) as e:
            m4.prepare(a)
        self.assertIn("tx-dir", str(e.exception))
        self.assertIn("wwv 5000000 60 0.05", m4.Path(a.bundle, "data/scan.plan").read_text().splitlines())
        self.assertTrue(m4.Path(a.bundle, "bin/wwv_live").is_file())
        a.tx_bin = None
        with self.assertRaises(SystemExit) as e:
            m4.prepare(a)
        self.assertIn("rx-dir", str(e.exception))


LIVE = {"cycle_s": 100.0, "d_rate": 8000,
        "schedule": [{"kind": "110A", "name": "1200H", "start_s": 4.0, "end_s": 13.0},
                     {"kind": "110D", "name": "28_WID07_4800bps_8PSK_USHORT.wav", "start_s": 16.0, "end_s": 17.0},
                     {"kind": "110A", "name": "4800S", "start_s": 20.0, "end_s": 29.0},
                     {"kind": "110D", "name": "51_WID12_16000bps_256QAM_LONG.wav", "start_s": 32.0, "end_s": 43.0}],
        "d110_ids": {"28_WID07_4800bps_8PSK_USHORT.wav": "28/60", "51_WID12_16000bps_256QAM_LONG.wav": "51/60"}}
PAY = {"1200H": m4.live_payload("1200H"), "4800S": m4.live_payload("4800S")}


def modems_report(a_lag=0.4, d_late=0.0, d_lag=1.5, decoded_a=4, decoded_d=4):
    a = m4.judge_110a([{"data": PAY["1200H"], "last_data_wall": 1000 + 13 + a_lag},
                       {"data": PAY["4800S"], "last_data_wall": 1000 + 29 + a_lag},
                       {"data": PAY["1200H"], "last_data_wall": 1000 + 113 + a_lag},
                       {"data": PAY["4800S"], "last_data_wall": 1000 + 129 + a_lag}][:decoded_a], LIVE, 2, 1000.0, PAY)
    blocks = [{"text": f"110D AppD interop {i}", "stream_end_s": str(e), "wall": 1000 + e + d_lag}
              for i, e in (("28/60", 17.0), ("51/60", 43.0), ("28/60", 117.0), ("51/60", 143.0))][:decoded_d]
    d = m4.judge_110d(blocks, LIVE, 2, 1000.0)
    return {
        "kind": "modems-live", "when_utc": "2026-12-07T00:00:00Z",
        "host": {"hostname": "pi", "nproc": 4, "cpu": {"model": "Cortex-A76", "max_mhz": 2400.0,
                                                       "board": "Raspberry Pi 5 Model B Rev 1.0"}},
        "stream": {"cycle_s": 100.0, "cycles": 2, "stream_s": 200.0, "secs_asked": 160, "snr_db": 30.0,
                   "noise_band_hz": [300.0, 3000.0], "modems": ["110a", "110d"], "schedule": LIVE["schedule"],
                   "lag_limit_s": m4.LIVE_LAG_LIMIT_S, "drain_s": m4.LIVE_DRAIN_S},
        "rows": {"rtp_send": {"cores": 0.02}, "m110_lan": {"cores": 0.3, "busiest_thread_core": 0.25},
                 "live_110a_py": {"cores": 0.05},
                 "a110": {**a, "kept_pace": m4.kept_pace_110a(a, 0, 0), "rtp_lost": 0, "modem_queue_drops": 0},
                 "m110d_rx": {**d, "cores": 0.6, "busiest_thread_core": 0.6, "feed_late_max_s": d_late,
                              "input": "8000 Hz streamed WAV on stdin", "kept_pace": m4.kept_pace_110d(d, d_late)}},
        "decoders": {"cores": 0.95, "pct_of_machine": 23.8},
        "conditions": {"other_load_cores": 0.1, "loadavg_before": ["0.1", "0.1", "0.1"]},
    }


class ModemsLive(unittest.TestCase):
    """--modems-only: the stream's pieces, the judges, the summary."""

    def test_payload_is_tagged_sized_and_repeatable(self):
        p = m4.live_payload("2400L")
        self.assertTrue(p.startswith(b"M4LIVE 2400L "))
        self.assertEqual(len(p), 2400 * m4.LIVE_TX_S // 8)
        self.assertEqual(p, m4.live_payload("2400L"))
        self.assertNotEqual(m4.live_payload("2400S")[20:], p[20:])
        self.assertTrue(all(0x20 <= c < 0x7F for c in p))

    def test_t5_id(self):
        self.assertEqual(m4.t5_id("51_WID12_16000bps_256QAM_LONG.wav"), "51/60")

    def test_heavier_modes_and_both_t5_files_are_in_the_cycle(self):
        modes = [m for m, _ in m4.LIVE_A110]
        for m in ("1200H", "2400S", "2400L", "4800S"):
            self.assertIn(m, modes)
        self.assertEqual(m4.LIVE_D110[0], m4.T5_PICK)
        self.assertIn("256QAM_LONG", m4.LIVE_D110[1])
        self.assertEqual(sorted(k for k in m4.LIVE_ORDER if isinstance(k, str)), sorted(modes))
        self.assertEqual(sorted(k for k in m4.LIVE_ORDER if not isinstance(k, str)), [0, 1])

    def test_schedule_has_noise_before_between_and_after(self):
        sched, cycle = m4.live_schedule([("110A", "a", 9.0), ("110D", "d", 1.5)])
        self.assertEqual(sched[0]["start_s"], m4.LIVE_LEAD_S)
        self.assertEqual(sched[0]["end_s"], m4.LIVE_LEAD_S + 9.0)
        self.assertEqual(sched[1]["start_s"], sched[0]["end_s"] + m4.LIVE_GAP_S)
        self.assertEqual(cycle, sched[1]["end_s"] + m4.LIVE_TAIL_S)
        self.assertGreater(m4.LIVE_LEAD_S, 0)

    def test_streamed_wav_header(self):
        import struct
        h = m4.streamed_wav_header(8000)
        self.assertEqual(len(h), 44)
        self.assertEqual(h[:4] + h[8:16] + h[36:40], b"RIFFWAVEfmt data")
        self.assertEqual(struct.unpack_from("<I", h, 4)[0], 0xFFFFFFFF)
        self.assertEqual(struct.unpack_from("<I", h, 40)[0], 0xFFFFFFFF)
        self.assertEqual(struct.unpack_from("<HHIIHH", h, 20), (1, 1, 8000, 16000, 2, 16))

    def test_parse_110d_stream_stamps_each_block(self):
        lines = [(1.0, "message=1"), (1.0, "acquired=1"), (1.1, 'text="110D AppD interop 28/60 x"'),
                 (1.2, "stream_end_s=17.1000"), (1.2, ""), (5.0, "noise"), (9.0, "message=2"), (9.5, "stream_end_s=43"),
                 (9.5, "")]
        b = m4.parse_110d_stream(lines)
        self.assertEqual([x["message"] for x in b], ["1", "2"])
        self.assertEqual(b[0]["wall"], 1.2)
        self.assertEqual(b[0]["stream_end_s"], "17.1000")
        self.assertIn("28/60", b[0]["text"])

    def test_judge_110a_matches_by_tag_cycle_and_payload(self):
        bad = bytearray(PAY["4800S"])
        bad[100] ^= 0xFF
        j = m4.judge_110a([{"data": PAY["1200H"] + b"\0\0", "last_data_wall": 1013.5},
                           {"data": bytes(bad), "last_data_wall": 1129.25},     # cycle 1, one byte wrong
                           {"data": PAY["1200H"], "last_data_wall": 1013.6},    # the same transmission again
                           {"data": b"noise", "last_data_wall": 1050.0},
                           {"data": PAY["1200H"], "last_data_wall": None}], LIVE, 2, 1000.0, PAY)
        self.assertEqual(j["expected"], 4)
        self.assertEqual(j["decoded"], 1)
        self.assertEqual(j["per_mode"]["1200H"]["lag_s"], [0.5])
        self.assertEqual(j["per_mode"]["4800S"]["lag_s"], [0.25])
        self.assertEqual(j["per_mode"]["4800S"]["decoded"], 0)
        self.assertEqual(j["other_bursts"], 3)
        self.assertEqual(j["max_lag_s"], 0.5)

    def test_a_late_burst_lands_in_its_own_cycle(self):
        j = m4.judge_110a([{"data": PAY["1200H"], "last_data_wall": 1000 + 13 + 20.0}], LIVE, 2, 1000.0, PAY)
        self.assertEqual(j["per_mode"]["1200H"]["lag_s"], [20.0])

    def test_judge_110d_by_number_and_stream_time(self):
        blocks = [{"text": '"110D AppD interop 51/60 WID12"', "stream_end_s": "143.2", "wall": 1145.0},
                  {"text": '"110D AppD interop 28/60"', "stream_end_s": "17.05", "wall": 1017.5},
                  {"text": '"garbled"', "stream_end_s": "60", "wall": 1061.0},
                  {"text": '"110D AppD interop 28/60"', "stream_end_s": "17.05"}]
        j = m4.judge_110d(blocks, LIVE, 2, 1000.0)
        self.assertEqual(j["expected"], 4)
        self.assertEqual(j["decoded"], 2)
        self.assertEqual(j["per_file"]["51_WID12_16000bps_256QAM_LONG.wav"]["lag_s"], [2.0])
        self.assertEqual(j["per_file"]["28_WID07_4800bps_8PSK_USHORT.wav"]["lag_s"], [0.5])
        self.assertEqual(j["other_messages"], 2)

    def test_kept_pace(self):
        j = {"max_lag_s": 0.4}
        self.assertTrue(m4.kept_pace_110a(j, 0, 0))
        self.assertFalse(m4.kept_pace_110a(j, 3, 0))
        self.assertFalse(m4.kept_pace_110a(j, 0, 1))
        self.assertFalse(m4.kept_pace_110a({"max_lag_s": m4.LIVE_LAG_LIMIT_S + 0.1}, 0, 0))
        self.assertIsNone(m4.kept_pace_110a({"max_lag_s": None}, 0, 0))
        self.assertTrue(m4.kept_pace_110d(j, 0.01))
        self.assertFalse(m4.kept_pace_110d(j, m4.LIVE_FEED_LATE_S + 0.1))
        self.assertFalse(m4.kept_pace_110d(j, 0.0, broken=True))

    def test_summary_pass(self):
        lines, overall = m4.summarise_modems(modems_report())
        text = "\n".join(lines)
        self.assertEqual(overall, "PASS")
        self.assertIn("110A live  rtp_send.py -> live_110a.py -> m110_lan --rx-in - --rx-fast: 4 of 4 decoded", text)
        self.assertIn("m110_lan      0.3 cores; busiest thread 0.25 of one core", text)
        self.assertIn("110D       m110d_rx --stream, 8000 Hz streamed WAV on stdin: 0.6 cores", text)
        self.assertIn("4800S", text)
        self.assertIn("51_WID12_16000bps_256QAM_LONG 2 of 2 decoded", text)
        self.assertTrue(lines[-1].startswith("Modems: PASS"))
        self.assertNotIn("MHz", text)

    def test_summary_names_each_decoder_that_fails(self):
        lines, o = m4.summarise_modems(modems_report(d_late=2.0))
        self.assertEqual(o, "FAIL")
        self.assertIn("FELL BEHIND (input backed up: feed 2.0 s behind)", "\n".join(lines))
        lines, o = m4.summarise_modems(modems_report(a_lag=9.0, decoded_d=3))
        self.assertEqual(o, "FAIL")
        self.assertIn("FELL BEHIND (lag 9.0 s over 3 s)", "\n".join(lines))
        self.assertIn("110A FELL BEHIND", lines[-1])
        self.assertIn("110D 3 of 4 decoded", lines[-1])
        self.assertIn("110A live", "\n".join(lines))
        lines, o = m4.summarise_modems(modems_report(decoded_a=0))
        self.assertIn("110A pace not shown", lines[-1])

    def test_summary_of_one_modem(self):
        rep = modems_report()
        for k in ("a110", "m110_lan", "live_110a_py", "rtp_send"):
            del rep["rows"][k]
        lines, o = m4.summarise_modems(rep)
        self.assertEqual(o, "PASS")
        self.assertFalse(any("110A" in x for x in lines))

    def test_finish_writes_the_modems_report_and_no_noise_procedure(self):
        d = tempfile.mkdtemp(dir=WORK)
        p = os.path.join(d, "m4-report.json")
        for rep, code in ((modems_report(), 0), (modems_report(d_late=2.0), 1)):
            with open(p, "w") as f:
                json.dump(rep, f)
            a = m4.argparse.Namespace(report=p, noise_off=None, noise_on=None)
            with contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(m4.finish(a), code)
            self.assertNotIn("Noise floor", out.getvalue())
            with open(os.path.join(d, "m4-report.txt")) as f:
                self.assertIn("Modems:", f.read())

    def test_free_base_gives_free_ports_in_a_row(self):
        import socket
        for kind, n in ((socket.SOCK_STREAM, 3), (socket.SOCK_DGRAM, 2)):
            p = m4.free_base(n, kind)
            socks = [socket.socket(socket.AF_INET, kind) for _ in range(n)]
            try:
                for i, s in enumerate(socks):
                    s.bind(("127.0.0.1", p + i))
            finally:
                for s in socks:
                    s.close()

    def test_busiest_thread_from_proc(self):
        d = tempfile.mkdtemp(dir=WORK)
        tck = os.sysconf("SC_CLK_TCK")
        for tid, (u, s) in ((101, (10, 5)), (102, (3 * tck, tck)), (103, (0, 0))):
            os.makedirs(os.path.join(d, "77", "task", str(tid)))
            with open(os.path.join(d, "77", "task", str(tid), "stat"), "w") as f:
                f.write(f"{tid} (m110 lan) R 1 1 1 0 -1 0 0 0 0 0 {u} {s} 0 0 20 0 3 0\n")
        self.assertEqual(m4.busiest_thread_s(77, proc=d), 4.0)
        self.assertIsNone(m4.busiest_thread_s(78, proc=d))

    def test_d110_feed_paces_and_closes(self):
        r, w = os.pipe()
        got = bytearray()
        reader = m4.threading.Thread(target=lambda: got.extend(iter_read(r)))
        reader.start()
        cycle = b"\1\0" * 1600                     # 0.2 s at 8 kHz
        f = m4.D110Feed(os.fdopen(w, "wb"), cycle, 8000, 2)
        t = time.monotonic()
        f.start()
        f.join(5)
        reader.join(5)
        self.assertGreaterEqual(time.monotonic() - t, 0.35)
        self.assertEqual(bytes(got[:44]), m4.streamed_wav_header(8000))
        self.assertEqual(bytes(got[44:]), cycle * 2)
        self.assertEqual(f.fed_s, 0.4)
        self.assertFalse(f.broken)
        self.assertLess(f.late_max_s, m4.LIVE_FEED_LATE_S)

    def test_run_modems_only_dispatches(self):
        seen = {}
        with mock.patch.object(m4, "run_modems", lambda a: seen.update(m=a.modems) or 0), \
                mock.patch.object(m4, "run", lambda a: seen.update(chain=True) or 0):
            m4.main(["run", "--bundle", "b", "--out", "o", "--modems-only", "--modems", "110d"])
            self.assertEqual(seen, {"m": "110d"})
            m4.main(["run", "--bundle", "b", "--out", "o"])
            self.assertTrue(seen["chain"])

    def test_bad_modems_choice_is_refused(self):
        d = tempfile.mkdtemp(dir=WORK)
        with open(os.path.join(d, "bundle.json"), "w") as f:
            json.dump({"live": LIVE}, f)
        a = m4.argparse.Namespace(bundle=d, out=os.path.join(d, "o"), secs=10, cache=None, modems="110b")
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(m4.run_modems(a), 2)
        with open(os.path.join(d, "bundle.json"), "w") as f:
            json.dump({}, f)
        a.modems = "110a"
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(m4.run_modems(a), 2)

    def test_prepare_live_runs_modem_tx_wav_from_tx_bin(self):
        """The standard modes come from modem_tx_wav, which prepare runs here (--tx-bin, native)."""
        d = tempfile.mkdtemp(dir=WORK)
        for sub in ("rx", "tx", "t5", "bundle/bin", "bundle/data"):
            os.makedirs(os.path.join(d, sub), exist_ok=True)
        open(os.path.join(d, "rx", "m110_lan"), "w").close()
        mk = os.path.join(d, "mkwav.py")
        with open(mk, "w") as f:
            f.write("import sys, wave\nw = wave.open(sys.argv[1], 'wb')\nw.setnchannels(1)\nw.setsampwidth(2)\n"
                    "w.setframerate(48000)\nw.writeframes(b'\\x10\\x00' * 4800)\nw.close()\n")
        with open(os.path.join(d, "tx", "m110a_tx"), "w") as f:
            f.write(f'#!/bin/sh\nfor a; do last=$a; done\nexec "{sys.executable}" -I "{mk}" "$last"\n')
        with open(os.path.join(d, "tx", "modem_tx_wav"), "w") as f:
            f.write("#!/bin/sh\necho tx-dir modem_tx_wav >&2\nexit 3\n")
        for p in ("m110a_tx", "modem_tx_wav"):
            os.chmod(os.path.join(d, "tx", p), 0o755)
        with self.assertRaises(SystemExit) as e:
            m4.prepare_live(m4.Path(d, "bundle"), m4.Path(d, "tx"), m4.Path(d, "rx"), m4.Path(d, "t5"))
        self.assertIn("modem_tx_wav 2400S failed: tx-dir", str(e.exception))
        self.assertTrue(os.path.exists(os.path.join(d, "bundle", "bin", "m110_lan")))
        self.assertTrue(os.path.exists(os.path.join(d, "bundle", "live_110a.py")))
        self.assertTrue(os.path.exists(os.path.join(d, "bundle", "rtp_send.py")))
        with open(os.path.join(d, "bundle", "data", "live", "1200H.bin"), "rb") as f:
            self.assertEqual(f.read(), m4.live_payload("1200H"))


def iter_read(fd):
    while True:
        b = os.read(fd, 65536)
        if not b:
            os.close(fd)
            return
        yield from b


class Script(unittest.TestCase):
    def test_modems_only_is_in_the_help(self):
        r = subprocess.run(["bash", os.path.join(ROOT, "scripts", "m4_measure.sh"), "--help"],
                           capture_output=True, text=True)
        self.assertIn("--modems-only", r.stdout)
        self.assertIn("rtp_send.py -> live_110a.py -> m110_lan", r.stdout)
        self.assertNotIn("set -euo", r.stdout)

    def test_missing_library_refused_before_run_on_target(self):
        root = m4.Path(tempfile.mkdtemp(dir=WORK))
        script = root / "scripts/m4_measure.sh"
        script.parent.mkdir()
        script.write_text(m4.Path(ROOT, "scripts/m4_measure.sh").read_text())
        bundle = root / "local/m4/bundle"
        (bundle / "bin").mkdir(parents=True)
        (bundle / "bundle.json").write_text("{}")
        for name in ("ale-scan", "wwv_live"):
            (bundle / "bin" / name).touch()
        # ldd returns zero even with a missing dependency. Simulate remote execution
        # with a separate HOME and a copy already present on the target.
        (root / "m4-measure").symlink_to(bundle.parent)
        for name, body in {
            "ldd": 'case "$1" in */wwv_live) echo "libmissing.so.2 => not found" ;; esac',
            "ssh": 'exec bash -c "${!#}"',
            "rsync": "exit 0",
        }.items():
            path = root / name
            path.write_text("#!/bin/bash\n" + body + "\n")
            path.chmod(0o755)
        for args in ([], ["--host", "fake"]):
            r = subprocess.run(["bash", str(script), "--no-build", *args], capture_output=True, text=True,
                               env=dict(os.environ, HOME=str(root), TMPDIR=WORK, PATH=f"{root}:{os.environ['PATH']}"))
            self.assertEqual(r.returncode, 2, r.stderr)
            self.assertRegex(r.stderr, r"REFUSED: .*wwv_live.*libmissing.so.2")
            self.assertNotIn("run: chain", r.stderr)

    def test_bash_syntax(self):
        r = subprocess.run(["bash", "-n", os.path.join(ROOT, "scripts", "m4_measure.sh")],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_help(self):
        r = subprocess.run(["bash", os.path.join(ROOT, "scripts", "m4_measure.sh"), "--help"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0)
        self.assertIn("M4 in one command", r.stdout)
        self.assertIn("--wwv-src DIR", r.stdout)
        station = m4.Path(EXAMPLE, "scripts/station_build_voror.sh").read_text()
        pin = next(line.split("=")[1] for line in station.splitlines() if line.startswith("WWV_COMMIT="))
        self.assertRegex(pin, r"^[0-9a-f]{40}$")
        self.assertIn("Build wwv_live from phoenix-wwv commit " + pin, r.stdout)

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

    def test_arch_is_in_the_help(self):
        r = subprocess.run(["bash", os.path.join(ROOT, "scripts", "m4_measure.sh"), "--help"],
                           capture_output=True, text=True)
        self.assertIn("--arch aarch64", r.stdout)
        self.assertIn("GALE_REPLAY_ONLY", r.stdout)
        self.assertNotIn("set -euo", r.stdout)

    def test_unknown_arch_is_refused_before_any_build(self):
        r = subprocess.run(["bash", os.path.join(ROOT, "scripts", "m4_measure.sh"), "--arch", "mips", "--no-build"],
                           capture_output=True, text=True, env=dict(os.environ, TMPDIR=WORK))
        self.assertEqual(r.returncode, 2)
        self.assertIn("--arch takes aarch64", r.stderr)

    @unittest.skipIf(os.uname().machine == "aarch64", "on an aarch64 host --arch aarch64 is the native build")
    def test_pi_out_under_tmp_is_refused(self):
        r = subprocess.run(["bash", os.path.join(ROOT, "scripts", "m4_measure.sh"), "--arch", "aarch64"],
                           capture_output=True, text=True,
                           env=dict(os.environ, TMPDIR=WORK, GALE_PI_OUT="/tmp/pi-m4-test"))
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("never under /tmp", r.stderr)


if __name__ == "__main__":
    unittest.main()
