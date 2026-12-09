#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""The stage 1 harness (#4) does what its exit promises: tests/run_all.py exits 1 when a row gets
worse than tests/baseline.json, and tools/fetch_testdata.py refuses a file whose sha256 does not
match.

  python3 -I tests/test_run_all_harness.py [-v]

run_all is run on made-up measures against a made-up baseline: no build, no test set. The fetch
is run on made-up sets under this repo's .t/ scratch; the uror set's smbclient is replaced by a
copy from a made-up share folder, so nothing is fetched from the network.
"""
import contextlib
import csv
import hashlib
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools"))
import fetch_testdata as ft  # noqa: E402
import run_all as ra  # noqa: E402

FETCH = ROOT / "tools" / "fetch_testdata.py"


def scratch(t):
    """A scratch folder under .t/tmp, removed when the test ends."""
    base = ROOT / ".t" / "tmp"
    base.mkdir(parents=True, exist_ok=True)
    d = Path(tempfile.mkdtemp(prefix="harness-", dir=base))
    t.addCleanup(shutil.rmtree, d, True)
    return d


def sha(b):
    return hashlib.sha256(b).hexdigest()


class RunAllExit(unittest.TestCase):
    """run_all.main on one made-up measure: its exit status against the baseline row."""

    def setUp(self):
        self.d = scratch(self)

    def run_all(self, base_rows, measures, only=None):
        p = self.d / "baseline.json"
        p.write_text(json.dumps({"recorded": "test", "rows": base_rows}))
        argv = ["run_all.py", "--build", str(self.d), "--modem-src", str(self.d), "--modem-bin", str(self.d),
                "--data", str(self.d), "--work", str(self.d / "work"), "--baseline", str(p), "--jobs", "1"]
        if only:
            argv += ["--only", only]
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(ra, "MEASURES", measures), mock.patch.object(sys, "argv", argv), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = ra.main()
        return rc, out.getvalue()

    @staticmethod
    def one(rows, keys=None):
        return [("made-up", lambda c: rows, keys or list(rows))]

    def test_fewer_found_is_worse(self):
        rc, out = self.run_all({"X.found": {"value": 5, "of": 10}}, self.one({"X.found": (4, 10)}))
        self.assertEqual(rc, 1, out)
        self.assertRegex(out, r"X\.found\s+4/10\s+5/10\s+WORSE")

    def test_more_false_is_worse(self):
        rc, out = self.run_all({"X.false": {"value": 0, "of": 10}}, self.one({"X.false": (1, 10)}))
        self.assertEqual(rc, 1, out)
        self.assertIn("WORSE", out)

    def test_more_losing_is_worse(self):
        rc, out = self.run_all({"gap.x.delays_losing_words": {"value": 2, "of": 64}},
                               self.one({"gap.x.delays_losing_words": (3, 64)}))
        self.assertEqual(rc, 1, out)

    def test_a_changed_set_is_worse(self):
        rc, out = self.run_all({"X.found": {"value": 5, "of": 10}}, self.one({"X.found": (5, 11)}))
        self.assertEqual(rc, 1, out)
        self.assertIn("set changed", out)

    def test_a_row_not_measured_is_worse(self):
        def fails(c):
            raise ra.Missing("no result line")
        rc, out = self.run_all({"X.found": {"value": 5, "of": 10}}, [("made-up", fails, ["X.found"])])
        self.assertEqual(rc, 1, out)
        self.assertIn("NOT MEASURED", out)

    def test_a_baseline_row_no_measure_gives_is_worse(self):
        rc, out = self.run_all({"X.found": {"value": 5, "of": 10}, "Y.found": {"value": 1, "of": 1}},
                               self.one({"X.found": (5, 10)}))
        self.assertEqual(rc, 1, out)

    def test_one_worse_row_among_good_ones_is_worse(self):
        base = {"A.found": {"value": 5, "of": 10}, "B.false": {"value": 0, "of": 10}, "C.found": {"value": 3, "of": 3}}
        rc, out = self.run_all(base, self.one({"A.found": (6, 10), "B.false": (0, 10), "C.found": (2, 3)}))
        self.assertEqual(rc, 1, out)
        self.assertIn("1 worse, 1 better", out)

    def test_same_and_better_pass(self):
        base = {"A.found": {"value": 5, "of": 10}, "B.false": {"value": 2, "of": 10}, "C.found": {"value": 3, "of": 3}}
        rc, out = self.run_all(base, self.one({"A.found": (6, 10), "B.false": (1, 10), "C.found": (3, 3)}))
        self.assertEqual(rc, 0, out)
        self.assertIn("0 worse, 2 better", out)

    def test_a_skipped_row_is_not_worse(self):
        def skips(c):
            raise ra.SkipNoData("no files")
        rc, out = self.run_all({"X.found": {"value": 5, "of": 10}}, [("made-up", skips, ["X.found"])])
        self.assertEqual(rc, 0, out)

    def test_soft_rows_are_gated(self):
        """The soft-decision rows (#3) are in the baseline, so a soft row that gets worse fails the run."""
        base = json.loads((HERE / "baseline.json").read_text())["rows"]
        keys = {k for m in ra.MEASURES for k in m[2] if k.startswith("T3soft.") or k.startswith("T1soft.")}
        for snr in ("-2", "-4", "-8"):
            self.assertIn(f"T3soft.{snr}dB.found", keys)
            self.assertIn(f"T3soft.{snr}dB.false", keys)
        for k in keys:
            self.assertIn(k, base, f"{k} has no baseline row: it could never be worse")
            self.assertIn(k, ra.LABELS)
        for k in (k for k in keys if k.endswith(".false")):
            self.assertEqual(base[k]["value"], 0, f"{k}: the soft gate's exit is 0 false words")


class FetchRefusesMismatch(unittest.TestCase):
    """fetch_testdata.py never takes a file whose sha256 does not match what was recorded for it."""

    def setUp(self):
        self.d = scratch(self)
        self.dest = self.d / "testdata"

    def fetch(self, *args):
        r = subprocess.run([sys.executable, "-I", str(FETCH), "--dest", str(self.dest), *args],
                           capture_output=True, text=True, timeout=120)
        return r.returncode, r.stdout + r.stderr

    def test_located_set_whose_file_changed_is_refused(self):
        sig = self.d / "signalogic"
        sig.mkdir()
        (sig / "a.wav").write_bytes(b"first")
        rc, out = self.fetch("--sets", "T13", "--signalogic", str(sig))
        self.assertEqual(rc, 0, out)
        sums = (self.dest / "T13" / "SHA256SUMS").read_text()
        self.assertIn(sha(b"first"), sums)
        (sig / "a.wav").write_bytes(b"changed")
        rc, out = self.fetch("--sets", "T13", "--signalogic", str(sig))
        self.assertEqual(rc, 1, out)
        self.assertRegex(out, r"T13\s+MISMATCH")
        self.assertEqual((self.dest / "T13" / "SHA256SUMS").read_text(), sums, "a refused file must not be recorded")
        rc, out = self.fetch("--sets", "T13", "--check")
        self.assertEqual(rc, 1, out)
        self.assertRegex(out, r"T13\s+MISMATCH")

    def modem_set(self, body):
        src = self.d / "modem" / "excluded_from_git" / "interop-110D-AppD-2026-09-08"
        src.mkdir(parents=True, exist_ok=True)
        (src / "README.md").write_text("made-up set\n")
        (src / "a.wav").write_bytes(body)
        return src

    def test_copied_set_whose_source_changed_is_refused(self):
        src = self.modem_set(b"first")
        rc, out = self.fetch("--sets", "T5", "--modem", str(self.d / "modem"))
        self.assertEqual(rc, 0, out)
        self.assertEqual((self.dest / "T5" / "a.wav").read_bytes(), b"first")
        (src / "a.wav").write_bytes(b"changed")
        rc, out = self.fetch("--sets", "T5", "--modem", str(self.d / "modem"))
        self.assertEqual(rc, 1, out)
        self.assertRegex(out, r"T5\s+MISMATCH")
        self.assertEqual((self.dest / "T5" / "a.wav").read_bytes(), b"first", "the changed source was copied")

    def test_copy_that_changed_fails_the_check(self):
        self.modem_set(b"first")
        rc, out = self.fetch("--sets", "T5", "--modem", str(self.d / "modem"))
        self.assertEqual(rc, 0, out)
        (self.dest / "T5" / "a.wav").write_bytes(b"tampered")
        rc, out = self.fetch("--sets", "T5", "--check")
        self.assertEqual(rc, 1, out)
        self.assertRegex(out, r"T5\s+MISMATCH")

    def uror(self, body, listed):
        """A made-up share holding the T8 folder: one file, and a MANIFEST.tsv giving its sha256 as listed."""
        share = self.d / "share"
        spec = ft.UROR_SETS["T8"]
        folder = share / spec["base"] / spec["folder"]
        folder.mkdir(parents=True)
        (folder / "a.wav").write_bytes(body)
        buf = io.StringIO()
        w = csv.writer(buf, delimiter="\t", lineterminator="\n")
        w.writerow(["folder_path", "file_name", "sha256"])
        w.writerow([spec["folder"], "a.wav", listed])
        (share / spec["base"] / "MANIFEST.tsv").write_text(buf.getvalue())
        got = []

        def smb_get(a, remote_dir, name, local):
            got.append(name)
            shutil.copyfile(share / remote_dir / name, local)
        argv = ["fetch_testdata.py", "--dest", str(self.dest), "--sets", "T8"]
        out = io.StringIO()
        with mock.patch.object(ft, "smb_get", smb_get), mock.patch.object(ft, "smb", None), \
                mock.patch.object(sys, "argv", argv), contextlib.redirect_stdout(out):
            rc = ft.main()
        return rc, out.getvalue(), got

    def test_uror_file_not_matching_its_manifest_is_refused(self):
        rc, out, got = self.uror(b"the file", sha(b"some other file"))
        self.assertIn("a.wav", got)
        self.assertEqual(rc, 1, out)
        self.assertRegex(out, r"T8\s+MISMATCH.*sha256 differs")
        self.assertFalse((self.dest / "T8" / "SHA256SUMS").exists(), "a refused file must not be recorded")

    def test_uror_file_matching_its_manifest_is_taken(self):
        rc, out, _ = self.uror(b"the file", sha(b"the file"))
        self.assertEqual(rc, 0, out)
        self.assertIn(sha(b"the file"), (self.dest / "T8" / "SHA256SUMS").read_text())


if __name__ == "__main__":
    unittest.main()
