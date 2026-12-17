"""tools/walk_collect.py: a user hardware walk's run directory, collected and checked.

  python3 -I tests/test_walk_collect.py

Every fixture is made under a temporary directory inside this checkout's .t/: a T0 summary, a step0-pc report and a
public export made by tools/station_char.py itself. The machine's own hardware is never read: each test passes it.
"""
import datetime
import hashlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(REPO, "tools"))

import station_char as sc  # noqa: E402
import walk_collect as wc  # noqa: E402

SCRATCH = os.path.join(REPO, ".t")
os.environ[sc.TESTERS_ENV] = os.path.join(SCRATCH, "no-testers-root", "stations")
LABEL = "alpha-test"
NOW = datetime.datetime(2026, 12, 17, 9, 41, 30, tzinfo=datetime.timezone.utc)
LIVE = {"board": ("Dell Inc. OptiPlex 7070", "/sys/class/dmi/id/sys_vendor, product_name"), "arch": ("x86_64", "uname")}


def quiet(_):
    pass


def read(path, mode="r"):
    with open(path, mode) as f:
        return f.read()


def write(path, data, mode="w"):
    with open(path, mode) as f:
        f.write(data)


def load(path):
    return json.loads(read(path))


def dump(doc, path):
    write(path, json.dumps(doc))


class Base(unittest.TestCase):
    def setUp(self):
        os.makedirs(SCRATCH, exist_ok=True)
        self.tmp = tempfile.mkdtemp(prefix="walk-collect-", dir=SCRATCH)
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.out_root = os.path.join(self.tmp, "hardware-walks")
        # agent_walk t0's summary, in the shape _tier_summary and _tier_end write it
        self.t0 = os.path.join(self.tmp, "T0")
        os.makedirs(self.t0)
        with open(os.path.join(self.t0, "last.json"), "w") as f:
            json.dump({"run_id": "20261217T090000Z", "tier": "T0", "suite": "static and stub e2e", "result": "pass",
                       "ended": "20261217T091500Z", "first_failure": None, "phases": [],
                       "versions": {"commits": {"runner": "3f9d72a"}, "manifest": {}}}, f)
        with open(os.path.join(self.t0, "last.txt"), "w") as f:
            f.write("PASS static and stub e2e T0 run 20261217T090000Z (900 s)\n")
        # m4_measure.sh --pc --out DIR
        self.m4 = os.path.join(self.tmp, "pc-out")
        os.makedirs(self.m4)
        with open(os.path.join(self.m4, "step0-pc.json"), "w") as f:
            json.dump({"step0": "the PC, with nothing keyed", "when_utc": "2026-12-17T09:20:00Z",
                       "host": {"hostname": "bench", "cpu": {"model": "Intel(R) Core(TM) i7-9700T CPU @ 2.00GHz",
                                                             "board": None, "arch": "x86_64"}},
                       "rows": {}, "overall": "INCOMPLETE"}, f)
        with open(os.path.join(self.m4, "step0-pc.txt"), "w") as f:
            f.write("step 0: INCOMPLETE\n")
        # station_char export LABEL --public --out DIR
        root = os.path.join(self.tmp, "private")
        self.assertEqual(sc.main(["--private-root", root, "new", LABEL], out=quiet), 0)
        self.exports = os.path.join(self.tmp, "exports")
        os.makedirs(self.exports)
        self.export = sc.cmd_export(root, LABEL, out_dir=self.exports, out=quiet, now=NOW, commit="3f9d72a00000",
                                    public=True)

    def collect(self, **kw):
        args = dict(t0=self.t0, m4=[self.m4], exports=[self.export], out_root=self.out_root, now=NOW, live=LIVE,
                    out=quiet)
        args.update(kw)
        return wc.collect(**args)

    def check(self, d, **kw):
        buf = io.StringIO()
        n = wc.check(d, out=lambda s: buf.write(s + "\n"), **kw)
        return n, buf.getvalue()


class TestCollect(Base):
    def test_collect(self):
        d = self.collect()
        self.assertEqual(d, os.path.join(self.out_root, "dell-optiplex-7070-intel-core-i7-9700t-x86-64", "20261217T0941Z"))
        name = os.path.basename(self.export)
        for src, rel in ((os.path.join(self.t0, "last.json"), "t0/last.json"),
                         (os.path.join(self.t0, "last.txt"), "t0/last.txt"),
                         (os.path.join(self.m4, "step0-pc.json"), "m4/pc-out/step0-pc.json"),
                         (os.path.join(self.m4, "step0-pc.txt"), "m4/pc-out/step0-pc.txt"),
                         (self.export, f"export/{name}")):
            with open(src, "rb") as a, open(os.path.join(d, rel), "rb") as b:
                self.assertEqual(a.read(), b.read(), rel)
        m = load(os.path.join(d, "manifest.json"))
        self.assertEqual(m["collector"], {"tool": "tools/walk_collect.py", "version": wc.COLLECTOR_VERSION})
        self.assertEqual(m["run"], "20261217T0941Z")
        self.assertEqual(m["hardware"]["board_from"], LIVE["board"][1])
        self.assertEqual(m["hardware"]["cpu_model_from"], "m4/pc-out/step0-pc.json host.cpu.model")
        self.assertEqual(m["hardware"]["arch_from"], "m4/pc-out/step0-pc.json host.cpu.arch")
        self.assertIsNone(m["hardware"]["radio"])
        if "-v" in sys.argv:    # the fixture manifest, for a reader of the run
            print("\n" + read(os.path.join(d, "manifest.json")), file=sys.stderr)
        self.assertTrue(wc.is_commit(m["checkout"]["commit"]))
        by = {t["tool"]: t for t in m["tools"]}
        self.assertEqual((by["tools/agent_walk.py t0"]["result"], by["tools/agent_walk.py t0"]["exit"]), ("pass", 0))
        self.assertEqual((by["scripts/m4_measure.sh --pc"]["result"], by["scripts/m4_measure.sh --pc"]["exit"]),
                         ("INCOMPLETE", 0))
        self.assertEqual(by["tools/station_char.py export --public"]["label"], LABEL)
        sums = read(os.path.join(d, "SHA256SUMS")).splitlines()
        self.assertEqual(len(sums), 6)
        for line in sums:
            h, rel = line.split("  ", 1)
            self.assertEqual(hashlib.sha256(read(os.path.join(d, rel), "rb")).hexdigest(), h)

    def test_slug_determinism(self):
        a = wc.make_slug("Raspberry Pi 4 Model B Rev 1.4", "Cortex-A72", "aarch64")
        self.assertEqual(a, wc.make_slug("Raspberry Pi 4 Model B Rev 1.4", "Cortex-A72", "aarch64"))
        self.assertEqual(a, ("raspberry-pi-4-model-b-rev-1-4-cortex-a72-aarch64", True))
        self.assertEqual(wc.make_slug(None, None, "x86_64"), ("unidentified-x86-64", False))
        long = wc.make_slug("Some Very Long Vendor Name Incorporated Of Many Words", "Intel(R) Xeon(R) Gold 6338N CPU",
                            "x86_64")
        self.assertEqual(long, wc.make_slug("Some Very Long Vendor Name Incorporated Of Many Words",
                                            "Intel(R) Xeon(R) Gold 6338N CPU", "x86_64"))
        self.assertLessEqual(len(long[0]), wc.SLUG_MAX)
        self.assertRegex(long[0], wc.SLUG_RE)
        # the same machine and files give the same directory
        self.assertEqual(os.path.basename(os.path.dirname(self.collect())),
                         os.path.basename(os.path.dirname(self.collect(out_root=os.path.join(self.tmp, "again")))))
        m = load(os.path.join(self.collect(t0=None, m4=[], out_root=os.path.join(self.tmp, "bare"),
                                           live={"arch": ("riscv64", "uname")}), "manifest.json"))
        self.assertEqual(m["hardware_slug"], "unidentified-riscv64")
        self.assertTrue(m["hardware"]["slug_note"])

    def test_refuses_audio(self):
        with open(os.path.join(self.t0, "last.txt"), "wb") as f:
            f.write(b"RIFF\x24\x00\x00\x00WAVEfmt ")
        with self.assertRaisesRegex(wc.Refused, "audio"):
            self.collect()
        self.assertFalse(os.path.exists(self.out_root) and any(os.scandir(self.out_root)))
        self.assertIn(".wav", wc.audio_reason("x/capture.wav"))
        self.assertIn(".npy", wc.audio_reason("x/samples.NPY"))

    def test_refuses_overwrite(self):
        d = self.collect()
        before = read(os.path.join(d, "SHA256SUMS"))
        with self.assertRaisesRegex(wc.Refused, "exists"):
            self.collect(t0=None)
        self.assertEqual(read(os.path.join(d, "SHA256SUMS")), before)

    def test_refuses_private(self):
        private = os.path.join(self.tmp, "private", LABEL, "results.json")
        with self.assertRaisesRegex(wc.Refused, "private instance"):
            self.collect(exports=[private])
        doc = load(self.export)
        doc["call"] = "NOCALL"
        p = os.path.join(self.tmp, os.path.basename(self.export))
        dump(doc, p)
        with self.assertRaisesRegex(wc.Refused, "call is not null"):
            self.collect(exports=[p])

    def test_main_exit_codes(self):
        self.assertEqual(wc.main(["--out-root", self.out_root], out=quiet), 2)        # nothing to collect
        self.assertEqual(wc.main(["--check", self.tmp, "--t0"], out=quiet), 2)


class TestCheck(Base):
    def test_pass(self):
        d = self.collect()
        n, text = self.check(d)
        self.assertEqual(n, 0, text)
        self.assertIn("validates against export.schema.json", text)
        self.assertEqual(wc.main(["--check", d], out=quiet), 0)

    def test_fail(self):
        d = self.collect()
        rel = "m4/pc-out/step0-pc.txt"
        with open(os.path.join(d, rel), "a") as f:
            f.write("edited\n")
        n, text = self.check(d)
        self.assertIn("FAIL every file matches its sha256: not " + rel, text)
        self.assertEqual(wc.main(["--check", d], out=quiet), 1)

        d = self.collect(out_root=os.path.join(self.tmp, "b"))
        write(os.path.join(d, "t0", "cut.wav"), b"RIFF....WAVE", "wb")
        n, text = self.check(d)
        self.assertIn("FAIL no audio, I/Q or capture file", text)
        self.assertIn("FAIL SHA256SUMS lists every file: not t0/cut.wav", text)

        d = self.collect(out_root=os.path.join(self.tmp, "c"))
        mp = os.path.join(d, "manifest.json")
        m = load(mp)
        m["checkout"]["commit"] = "0" * 40
        dump(m, mp)
        lines = [line if not line.endswith("  manifest.json") else
                 f"{hashlib.sha256(read(mp, 'rb')).hexdigest()}  manifest.json"
                 for line in read(os.path.join(d, "SHA256SUMS")).splitlines()]
        write(os.path.join(d, "SHA256SUMS"), "\n".join(lines) + "\n")
        n, text = self.check(d)
        self.assertEqual(n, 1, text)
        self.assertIn(f"FAIL the manifest's commit {'0' * 40} is a commit", text)

        d = self.collect(out_root=os.path.join(self.tmp, "e"))
        ep = os.path.join(d, "export", os.path.basename(self.export))
        doc = load(ep)
        doc["rows"][0]["status"] = "done"
        dump(doc, ep)
        n, text = self.check(d)
        self.assertIn(f"FAIL export/{os.path.basename(self.export)} validates against export.schema.json", text)


if __name__ == "__main__":
    unittest.main()
