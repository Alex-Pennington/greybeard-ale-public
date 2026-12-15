#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Run the tutorial stub walks and check how failures are attributed."""
import contextlib
import io
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import tutorial_walks as tw


def spec(file, title, status="passed"):
    return {"file": file, "title": title, "tests": [{
        "status": "expected" if status == "passed" else "unexpected",
        "results": [{"status": status}]}]}


class Walks(unittest.TestCase):
    def test_repo_walks(self):
        self.assertEqual(tw.main(), 0)

    def simulate(self, change, rc=0):
        def run(covers, work):
            self.assertTrue(any(file == "guide-ask.spec.ts" for file, _ in covers))
            rows = [spec(*cover) for cover in covers]
            change(rows)
            return rc, {"suites": [{"suites": [{"specs": rows}]}]}

        output = io.StringIO()
        with mock.patch.object(tw, "run_specs", run), contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            self.assertEqual(tw.main(), 1, output.getvalue())
        return output.getvalue()

    def test_red_profile_does_not_fail_other_lessons_in_same_file(self):
        out = self.simulate(lambda rows: rows.append(spec("walk.spec.ts", "a. read a received message", "failed")), 1)
        self.assertIn("T03-read-a-message: FAIL", out)
        self.assertIn("T04-send-a-message: PASS", out)
        self.assertEqual(out.count(": PASS"), 10)

    def test_missing_ask_walk(self):
        out = self.simulate(lambda rows: rows.remove(next(r for r in rows if r["file"] == "guide-ask.spec.ts")))
        self.assertIn("T11-ask-for-help: FAIL", out)

    def test_first_start_requires_both_tests(self):
        out = self.simulate(lambda rows: rows.remove(next(r for r in rows if r["file"] == "w4-guide.spec.ts")))
        self.assertIn("T01-first-start: FAIL", out)

    def test_skipped_is_not_a_pass(self):
        def skip(rows):
            rows.append(spec("w4-training.spec.ts", "training on from the Station layer, then off", "skipped"))
        self.assertIn("T02-practice-safely: FAIL", self.simulate(skip))

    def test_runner_failure_even_with_green_specs(self):
        self.assertIn("Playwright failed", self.simulate(lambda rows: None, 1))


if __name__ == "__main__":
    unittest.main()
