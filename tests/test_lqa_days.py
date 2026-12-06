#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""tools/lqa_db.py --words-prefix: the LQA database follows the scanner's day word logs on
the station. Each day file from its own offset, a later day's file picked up, a day file
replaced whole (the store catch-up) read again with nothing doubled, a line still being
written left for the next pass.

  python3 -I tests/test_lqa_days.py      (scratch under $TMPDIR, or the repo's .tmp)
"""
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
TMP = os.environ.get("TMPDIR") or os.path.join(REPO, ".tmp")
LQA = os.path.join(REPO, "tools", "lqa_db.py")
DAY1, DAY2 = 1795564800, 1795651200


def word(t, w, khz=7000.0, typ="TO"):
    return json.dumps({"unix": t, "khz": khz, "word": w, "type": typ, "chars": "ABC", "fec": 0, "votes": 3,
                       "sinad": 10.0, "engine": "station"})


class Days(unittest.TestCase):
    def setUp(self):
        os.makedirs(TMP, exist_ok=True)
        self.d = tempfile.mkdtemp(prefix="lqa_days.", dir=TMP)
        self.db = os.path.join(self.d, "lqa.sqlite")
        self.prefix = os.path.join(self.d, "words")

    def put(self, day, lines, mode="a"):
        with open(f"{self.prefix}-{day}.jsonl", mode) as f:
            f.write("".join(l + "\n" for l in lines))

    def run_once(self):
        subprocess.run([sys.executable, "-I", LQA, "--db", self.db, "--words-prefix", self.prefix],
                       check=True, capture_output=True)

    def counts(self):
        db = sqlite3.connect(self.db)
        return (db.execute("SELECT COUNT(*) FROM words").fetchone()[0],
                db.execute("SELECT COUNT(*) FROM transmissions").fetchone()[0])

    def test_follow_days(self):
        self.put("20261125", [word(DAY1 + 10, "AAAAAA"), word(DAY1 + 10.4, "BBBBBB")])
        self.run_once()
        self.assertEqual(self.counts(), (2, 1))
        # More of day 1, then day 2: both read, day 1 from where it stopped.
        self.put("20261125", [word(DAY1 + 60, "CCCCCC")])
        self.put("20261126", [word(DAY2 + 5, "DDDDDD")])
        self.run_once()
        self.assertEqual(self.counts(), (4, 3))
        self.run_once()
        self.assertEqual(self.counts(), (4, 3))

    def test_replaced_file_read_again_without_doubles(self):
        self.put("20261125", [word(DAY1 + 10, "AAAAAA"), word(DAY1 + 60, "CCCCCC")])
        self.run_once()
        self.assertEqual(self.counts(), (2, 2))
        # The catch-up merges a fallback word in and replaces the file whole.
        tmp = f"{self.prefix}-20261125.jsonl.new"
        with open(tmp, "w") as f:
            f.write("".join(l + "\n" for l in [word(DAY1 + 10, "AAAAAA"), word(DAY1 + 30, "EEEEEE"),
                                                word(DAY1 + 60, "CCCCCC")]))
        os.rename(tmp, f"{self.prefix}-20261125.jsonl")
        self.run_once()
        self.assertEqual(self.counts(), (3, 3))

    def test_partial_last_line_waits(self):
        self.put("20261125", [word(DAY1 + 10, "AAAAAA")])
        with open(f"{self.prefix}-20261125.jsonl", "a") as f:
            f.write(word(DAY1 + 60, "CCCCCC")[:20])   # being written
        self.run_once()
        self.assertEqual(self.counts(), (1, 1))
        with open(f"{self.prefix}-20261125.jsonl", "a") as f:
            f.write(word(DAY1 + 60, "CCCCCC")[20:] + "\n")
        self.run_once()
        self.assertEqual(self.counts(), (2, 2))

    def test_other_files_ignored(self):
        self.put("20261125", [word(DAY1 + 10, "AAAAAA")])
        with open(f"{self.prefix}-undelivered.jsonl", "w") as f:
            f.write(word(DAY1 + 20, "XXXXXX") + "\n")
        self.run_once()
        self.assertEqual(self.counts(), (1, 1))


if __name__ == "__main__":
    unittest.main()
