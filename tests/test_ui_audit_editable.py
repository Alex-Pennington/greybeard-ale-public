#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""tools/ui_audit/editable.py: the editable-versus-read-only audit runs and is deterministic.

Reads the operator interface source only. Writes under the repo's .tmp, never /tmp.

  python3 -I tests/test_ui_audit_editable.py
"""
import json
import os
import shutil
import subprocess
import sys
import unittest

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
SCRIPT = os.path.join(REPO, "tools", "ui_audit", "editable.py")
TMP = os.path.join(REPO, ".tmp", "ui_audit_editable")


def run(out, *extra):
    return subprocess.run([sys.executable, "-I", SCRIPT, "--out", out, "--no-core", *extra],
                          capture_output=True, text=True)


CORE_REPO = os.path.join(os.path.expanduser("~"), "phoenix_nest_mars")
sys.path.insert(0, os.path.join(REPO, "tools", "ui_audit"))
import coreref  # noqa: E402


def run_core(out, *extra):
    return subprocess.run([sys.executable, "-I", SCRIPT, "--out", out, *extra], capture_output=True, text=True)


class EditableAudit(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(TMP, ignore_errors=True)
        os.makedirs(TMP)

    def tearDown(self):
        shutil.rmtree(TMP, ignore_errors=True)

    def read(self, d, n):
        with open(os.path.join(d, n), encoding="utf-8") as f:
            return f.read()

    def test_runs_and_writes_both_files(self):
        r = run(os.path.join(TMP, "a"))
        self.assertEqual(r.returncode, 0, r.stderr)
        rep = json.loads(self.read(os.path.join(TMP, "a"), "editable.full.json"))
        self.assertGreater(len(rep["rows"]), 20)
        self.assertEqual(rep["audit"], "editable-vs-readonly")
        for row in rep["rows"]:
            for k in ("severity", "signal", "where_kind", "standard_basis", "path", "line", "label"):
                self.assertIn(k, row)
            self.assertTrue(row["standard_basis"])

    def test_two_runs_are_identical(self):
        for n in ("a", "b"):
            self.assertEqual(run(os.path.join(TMP, n)).returncode, 0)
        for f in ("editable.md", "editable.json"):
            self.assertEqual(self.read(os.path.join(TMP, "a"), f), self.read(os.path.join(TMP, "b"), f), f)

    def test_check_flag_agrees_with_a_fresh_run(self):
        out = os.path.join(TMP, "c")
        self.assertEqual(run(out).returncode, 0)
        self.assertEqual(run(out, "--check").returncode, 0)
        with open(os.path.join(out, "editable.md"), "a", encoding="utf-8") as f:
            f.write("x\n")
        self.assertEqual(run(out, "--check").returncode, 1)

    def test_known_rule_hits(self):
        """A fixed BBS-SETUP row is found and ranked high; a SETTINGS read-only row carries a standard basis."""
        run(os.path.join(TMP, "d"))
        rows = json.loads(self.read(os.path.join(TMP, "d"), "editable.full.json"))["rows"]
        fixed = [r for r in rows if r["kind"] == "FIELD_FIXED"]
        self.assertTrue(fixed)
        self.assertTrue(all(r["severity"] == "high" for r in fixed))
        order = [r["severity"] for r in rows]
        self.assertEqual(order, sorted(order, key=lambda s: ["high", "medium", "low", "info"].index(s)))

    def test_fixed_rows_are_judged_by_their_words(self):
        """In the new profile each fixed BBS-SETUP row's value cell says where it comes from: all four rows
        are read (Machine call's help holds an apostrophe, so the sheet puts it back in double quotes),
        each by its row text, and none is high."""
        run(os.path.join(TMP, "e"))
        rep = json.loads(self.read(os.path.join(TMP, "e"), "editable.full.json"))
        fixed = [r for r in rep["by_profile"]["new"]["rows"] if r["kind"] == "FIELD_FIXED"]
        with open(os.path.join(REPO, "apps", "gale-web", "lang", "en", "new", "bbs.json"), encoding="utf-8") as f:
            words = json.load(f)["text"]
        labels = [words["bbs-field.%s" % k].strip() for k in ("machine_call", "zee_limit", "remote_sync", "duplicates")]
        self.assertEqual(sorted(r["label"].strip() for r in fixed), sorted(labels))
        for r in fixed:
            self.assertEqual(r["signal"], "row text", r["label"])
            self.assertNotEqual(r["severity"], "high", r["label"])
            self.assertNotEqual(r["where_kind"], "unmapped", r["label"])
            self.assertNotIn("key", r)

    def test_calls_incoming_is_a_reading(self):
        """CALLS' INCOMING line is a live reading of the call heard, in both profiles; SETTINGS' Incoming
        row stays a setting. With it, the new profile has no high row."""
        run(os.path.join(TMP, "f"))
        rep = json.loads(self.read(os.path.join(TMP, "f"), "editable.full.json"))
        for prof, rows in (("classic", rep["rows"]), ("new", rep["by_profile"]["new"]["rows"])):
            inc = [r for r in rows if r["path"].endswith("screens/radio/Calls.tsx") and r["label"].strip() == "INCOMING"]
            self.assertEqual(len(inc), 1, prof)
            self.assertEqual((inc[0]["looks"], inc[0]["severity"], inc[0]["where_kind"]), ("reading", "info", "n/a"), prof)
            box = [r for r in rows if r["path"].endswith("parity/Settings.tsx") and r["label"].strip() == "Incoming"]
            self.assertTrue(box and all(r["looks"] == "setting" for r in box), prof)
        self.assertEqual([r["label"] for r in rep["by_profile"]["new"]["rows"] if r["severity"] == "high"], [])


@unittest.skipUnless(os.path.isdir(os.path.join(CORE_REPO, ".git")), "no phoenix_nest_mars repository here")
class EditableCoreRef(unittest.TestCase):
    """The core is read at one pinned commit with git show, and the output names it (PLAN.md Task 2.1)."""

    def setUp(self):
        shutil.rmtree(TMP, ignore_errors=True)
        os.makedirs(TMP)
        self.addCleanup(shutil.rmtree, TMP, True)

    def test_output_names_the_pinned_ref(self):
        out = os.path.join(TMP, "c")
        r = run_core(out, "--core-ref", coreref.PINNED)
        self.assertEqual(r.returncode, 0, r.stderr)
        with open(os.path.join(out, "editable.json"), encoding="utf-8") as f:
            d = json.load(f)
        self.assertEqual(d["core_ref"], coreref.PINNED)
        self.assertTrue(d["core_facts"]["core_read"])
        with open(os.path.join(out, "editable.md"), encoding="utf-8") as f:
            self.assertIn("Core read: yes, phoenix_nest_mars " + coreref.PINNED, f.read())

    def test_default_is_the_committed_ref(self):
        with open(os.path.join(REPO, "docs", "ui-review", "editable.json"), encoding="utf-8") as f:
            committed = json.load(f)["core_ref"]
        out = os.path.join(TMP, "d")
        self.assertEqual(run_core(out).returncode, 0)
        with open(os.path.join(out, "editable.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["core_ref"], committed)

    def test_short_ref_is_recorded_as_the_full_sha(self):
        out = os.path.join(TMP, "e")
        self.assertEqual(run_core(out, "--core-ref", coreref.PINNED[:7]).returncode, 0)
        with open(os.path.join(out, "editable.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["core_ref"], coreref.PINNED)


if __name__ == "__main__":
    unittest.main()
