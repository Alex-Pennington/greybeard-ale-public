#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""tools/proofs_onair.py reads the clock history from the store first and the old local path second.

  python3 -I tests/test_proofs_onair_clock.py [-v]

The code sent to the radio host is run here on made files. Rows from both count, a row in
both files counts once, and the rows come out in time order. A missing file is skipped.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "tools"))
import proofs_onair  # noqa: E402


def row(t, **kw):
    return dict({"t_unix": t, "sigma_ms": 1.0, "band_khz": 1}, **kw)


class ClockPaths(unittest.TestCase):
    def setUp(self):
        base = os.environ.get("TMPDIR") or str(ROOT)
        self.d = Path(tempfile.mkdtemp(dir=base, prefix="onair_"))
        self.addCleanup(shutil.rmtree, self.d, True)

    def write(self, name, rows):
        p = self.d / name
        p.write_text("".join(json.dumps(r) + "\n" for r in rows) + "\n")
        return str(p)

    def run_clock(self, paths):
        r = subprocess.run([sys.executable, "-I", "-"], input=proofs_onair.clock_code(paths),
                           capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_default_order_is_store_then_local(self):
        self.assertIn("/srv/greybeard-store/", proofs_onair.CLOCK_PATHS[0])
        self.assertIn("local/wwv", proofs_onair.CLOCK_PATHS[1])

    def test_merge_dedup_sorted(self):
        store = self.write("store.jsonl", [row(300), row(200, count_hours=1.0), row(400)])
        local = self.write("local.jsonl", [row(100), row(200, count_hours=1.0), row(250)])
        out = self.run_clock([store, local])
        self.assertEqual([r["t_unix"] for r in out["rows"]], [100, 200, 250, 300, 400])
        self.assertEqual(out["fixes"], 5)

    def test_same_time_different_row_both_kept(self):
        a = self.write("a.jsonl", [row(100, sigma_ms=1.0)])
        b = self.write("b.jsonl", [row(100, sigma_ms=2.0)])
        self.assertEqual(self.run_clock([a, b])["fixes"], 2)

    def test_store_missing_falls_back_to_local(self):
        local = self.write("local.jsonl", [row(1), row(2)])
        out = self.run_clock([str(self.d / "absent.jsonl"), local])
        self.assertEqual(out["fixes"], 2)

    def test_local_missing_uses_store(self):
        store = self.write("store.jsonl", [row(1)])
        self.assertEqual(self.run_clock([store, str(self.d / "absent.jsonl")])["fixes"], 1)

    def test_neither_exists(self):
        out = self.run_clock([str(self.d / "x.jsonl"), str(self.d / "y.jsonl")])
        self.assertEqual((out["fixes"], out["rows"]), (0, []))

    def test_output_format_unchanged(self):
        out = self.run_clock([self.write("s.jsonl", [row(5)])])
        self.assertEqual(set(out), {"fixes", "bands", "boot", "built", "rows"})
        self.assertEqual(out["rows"], [{"t_unix": 5, "sigma_ms": 1.0}])


if __name__ == "__main__":
    unittest.main()
