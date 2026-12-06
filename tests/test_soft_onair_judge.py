#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""tools/soft_onair_judge.py names the service whose LQA words it reads; no service is a default.

  python3 -I tests/test_soft_onair_judge.py

Every service name, word and database here is made up.
"""
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.join(os.path.dirname(HERE), "tools", "soft_onair_judge.py")


class Service(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="judge-", dir=os.environ.get("TMPDIR"))
        self.detail = os.path.join(self.d, "detail.jsonl")
        open(self.detail, "w").close()

    def db(self, name, with_service):
        path = os.path.join(self.d, name)
        db = sqlite3.connect(path)
        db.execute("create table words(unix real, khz real, word text" + (", world text)" if with_service else ")"))
        db.commit()
        db.close()
        return path

    def run_judge(self, *args):
        return subprocess.run([sys.executable, "-I", TOOL, "--detail", self.detail, *args],
                              capture_output=True, text=True, timeout=60)

    def test_the_service_is_required(self):
        r = self.run_judge("--lqa", self.db("a.sqlite", True))
        self.assertEqual(r.returncode, 2)
        self.assertIn("--service", r.stderr)

    def test_service_and_world_alias(self):
        lqa = self.db("b.sqlite", True)
        for opt in ("--service", "--world"):
            r = self.run_judge("--lqa", lqa, opt, "test-svc")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn('"soft_only": 0', r.stdout)

    def test_a_database_from_before_services_gives_no_engine_words(self):
        r = self.run_judge("--lqa", self.db("c.sqlite", False), "--service", "test-svc")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("from before services", r.stderr)

    def test_no_service_is_named_in_the_tool(self):
        with open(TOOL) as f:
            text = f.read().lower()
        for word in ("mars", "amateur"):
            self.assertNotIn(word, text)


if __name__ == "__main__":
    unittest.main()
