#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""tools/ui_audit/keymap.py: it runs on the UI source, finds the known bindings, and its output is deterministic.

  python3 -I tests/test_ui_keymap.py
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SCRIPT = os.path.join(REPO, "tools", "ui_audit", "keymap.py")
TMP = os.path.join(REPO, ".tmp")


def run(out):
    return subprocess.run([sys.executable, "-I", SCRIPT, "--out", out], capture_output=True, text=True, check=True)


class KeymapTest(unittest.TestCase):
    def test_runs_twice_with_identical_output(self):
        os.makedirs(TMP, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=TMP) as a, tempfile.TemporaryDirectory(dir=TMP) as b:
            run(a)
            run(b)
            for n in ("keymap.md", "keymap.json"):
                with open(os.path.join(a, n), encoding="utf-8") as x, open(os.path.join(b, n), encoding="utf-8") as y:
                    self.assertEqual(x.read(), y.read(), n)
            r = subprocess.run([sys.executable, "-I", SCRIPT, "--out", a, "--check"], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout)
            with open(os.path.join(a, "keymap.full.json"), encoding="utf-8") as f:   # the bindings are in the full file
                self.data = json.load(f)
        d = self.data
        self.assertEqual(d["warnings"], [])
        keys = {(s, b["key"]) for s, bl in d["screens"].items() for b in bl}
        for want in [("MSG-INBOX", "k"), ("MSG-INBOX", "Enter"), ("MSG-OUTBOX", "x"), ("MSG-COMPOSE", "Ctrl+Enter"),
                     ("MAIN", "m"), ("MAIN", "T"), ("MAIN", "t"), ("MSG-VIEW", "T"), ("MSG-VIEW", "t")]:
            self.assertIn(want, keys)
        self.assertEqual([f["fkey"] for f in d["fkey_bar"]["operate"]], ["F1", "F2", "F3", "F5", "F8", "F10", "F11", "F12"])
        self.assertTrue(d["findings"] and d["findings"][0]["id"] == "K1")
        self.assertFalse(d["rule"]["sentence_found"])

    def test_check_flags_a_stale_file(self):
        os.makedirs(TMP, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=TMP) as a:
            run(a)
            with open(os.path.join(a, "keymap.md"), "a", encoding="utf-8") as f:
                f.write("x\n")
            r = subprocess.run([sys.executable, "-I", SCRIPT, "--out", a, "--check"], capture_output=True, text=True)
            self.assertEqual(r.returncode, 1)


@unittest.skipUnless(os.path.isdir(os.path.join(os.path.expanduser("~"), "phoenix_nest_mars", ".git")),
                     "no phoenix_nest_mars repository here")
class KeymapCoreRef(unittest.TestCase):
    """The core spec is read at the pinned commit with git show, and the output names it (PLAN.md Task 2.1)."""

    def test_output_names_the_ref(self):
        sys.path.insert(0, os.path.join(REPO, "tools", "ui_audit"))
        import coreref
        os.makedirs(TMP, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=TMP) as a:
            subprocess.run([sys.executable, "-I", SCRIPT, "--out", a, "--core-ref", coreref.PINNED],
                           capture_output=True, text=True, check=True)
            with open(os.path.join(a, "keymap.json"), encoding="utf-8") as f:
                d = json.load(f)
            self.assertEqual(d["core_ref"], coreref.PINNED)
            self.assertIsNotNone(d["core_spec_keys"])
            with open(os.path.join(a, "keymap.md"), encoding="utf-8") as f:
                self.assertIn("Core spec read at phoenix_nest_mars " + coreref.PINNED, f.read())

    def test_sheet_profiles_are_named(self):
        os.makedirs(TMP, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=TMP) as a:
            run(a)
            with open(os.path.join(a, "keymap.json"), encoding="utf-8") as f:
                d = json.load(f)
            self.assertEqual(d["profiles"], ["classic", "new"])
            # the F-key bar and the rail come from the sheet's key tables and layout
            self.assertIn({"fkey": "F5", "label": "Waiting to send"}, [{k: x[k] for k in ("fkey", "label")} for x in d["fkey_bar"]["operate"]])
            self.assertEqual(d["rail"]["operate"][0]["screen"], "MAIN")


if __name__ == "__main__":
    unittest.main()
