#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""tools/tutorial_check.py: the lessons in the repo pass, and each kind of drift fails.

  python3 -I tests/test_tutorial_check.py [-v]

Each failing case copies the files the check reads into a new directory under TMPDIR (or the system default), changes
one thing, and runs the check on that root. Nothing in the repo is touched.
"""
import contextlib
import io
import os
import shutil
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "tools"))
import tutorial_check as tc  # noqa: E402

COPY = ["tutorial/lessons", "tutorial/captures", tc.WALK_TASKS, tc.SCREENS_TS, tc.SHOTS_TS, tc.GUIDE_DIR, "apps/gale-web/e2e/walk.spec.ts",
        "apps/gale-web/e2e/w4-guide.spec.ts", "apps/gale-web/e2e/w4-training.spec.ts", "apps/gale-web/e2e/guide-ask.spec.ts"]


def slurp(*parts):
    with open(os.path.join(*parts), encoding="utf-8") as f:
        return f.read()


def run(root):
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        rc = tc.main(["--root", root])
    return rc, out.getvalue()


class RepoLessons(unittest.TestCase):
    def test_the_lessons_pass(self):
        rc, out = run(REPO)
        self.assertEqual(rc, 0, out)
        self.assertEqual(len([l for l in out.split("\n") if l.startswith("T") and ": ok" in l]), 11, out)

    def test_coverage_is_named(self):
        _, out = run(REPO)
        self.assertIn('T03-read-a-message: ok  covered by: walk.spec.ts "a. read a received message"', out)
        self.assertIn("T11-ask-for-help: ok  covered by: guide-ask.spec.ts", out)

    def test_t09_cites_its_block(self):
        text = slurp(REPO, "tutorial/lessons/T09-load-a-key.md")
        self.assertIn("walk-tasks.new.md:133:", text)

    def test_the_template_holds_every_field(self):
        f, body = tc.parse_lesson(slurp(REPO, "tutorial/lessons/_template.md"))
        for k in tc.FIELDS:
            self.assertIn(k, f)
        self.assertIn("1. ", body)


class Drift(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="tutcheck-", dir=os.environ.get("TMPDIR"))
        self.addCleanup(shutil.rmtree, self.root, True)
        for rel in COPY:
            dst = os.path.join(self.root, rel)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            (shutil.copytree if os.path.isdir(os.path.join(REPO, rel)) else shutil.copy)(os.path.join(REPO, rel), dst)

    def edit(self, lesson, old, new):
        p = os.path.join(self.root, "tutorial/lessons", lesson)
        t = slurp(p)
        self.assertIn(old, t)
        with open(p, "w", encoding="utf-8") as f:
            f.write(t.replace(old, new, 1))

    def fails(self, msg):
        rc, out = run(self.root)
        self.assertEqual(rc, 1, out)
        self.assertIn(msg, out)

    def test_copy_passes(self):
        self.assertEqual(run(self.root)[0], 0)

    def test_missing_field(self):
        self.edit("T03-read-a-message.md", "task: Open", "tsk: Open")
        self.fails("missing field 'task'")

    def test_empty_field(self):
        self.edit("T03-read-a-message.md", "screens:\n  - MAIN\n  - MSG-INBOX\n  - MSG-VIEW\n", "screens:\n")
        self.fails("field 'screens' is empty")

    def test_unknown_screen(self):
        self.edit("T03-read-a-message.md", "  - MSG-VIEW\ncaptures", "  - MSG-NOPE\ncaptures")
        self.fails("screen 'MSG-NOPE' is not in")

    def test_unknown_section(self):
        self.edit("T03-read-a-message.md", "walk: task a", "walk: task z")
        self.fails("walk-tasks section 'z'")

    def test_unknown_step(self):
        self.edit("T03-read-a-message.md", "  - 2: m", "  - 2: q")
        self.fails("section a step 2 is not 'q'")
        self.edit("T03-read-a-message.md", "  - 3: ArrowDown", "  - 40: ArrowDown")
        self.fails("section a has no step 40")

    def test_unknown_page_step(self):
        self.edit("T01-first-start.md", "7. Send your first message.", "7. Dance.")
        self.fails("step '7. Dance.' is not a line of")

    def test_unmarked_capture(self):
        self.edit("T03-read-a-message.md", "  - 02-inbox.png", "  - 99-nope.png")
        self.fails("capture '99-nope.png' is not a shot")

    def test_pending_capture_fails(self):
        self.edit("T03-read-a-message.md", "11-msg-view.png", "to add: MSG-VIEW")
        self.fails("is not a shot")

    def test_missing_capture(self):
        os.remove(os.path.join(self.root, "tutorial/captures/16-ask.png"))
        self.fails("missing capture 16-ask.png")

    def test_empty_capture(self):
        with open(os.path.join(self.root, "tutorial/captures/12-keys.png"), "wb"):
            pass
        self.fails("invalid PNG 12-keys.png")

    def test_capture_screen_must_be_a_lesson_screen(self):
        self.edit("T06-station-linked.md", "01-main.png", "10-settings.png")
        self.fails("shows SETTINGS, not one of the lesson's screens")

    def test_block_line_must_hold_text(self):
        self.edit("T09-load-a-key.md", "walk-tasks.new.md:133:", "walk-tasks.new.md:134:")
        self.fails("line 134 does not hold")

    def test_placeholder_fails(self):
        self.edit("T03-read-a-message.md", "1. On MAIN", "1. " + tc.PLACEHOLDER)
        self.fails("placeholder remains")

    def test_heading_alone_fails(self):
        lesson = "T03-read-a-message.md"
        body = tc.parse_lesson(slurp(self.root, "tutorial/lessons", lesson))[1]
        self.edit(lesson, body, "# Title only\n")
        self.fails("missing lesson instructions")

    def test_missing_lesson(self):
        os.remove(os.path.join(self.root, "tutorial/lessons/T11-ask-for-help.md"))
        self.fails("expected T01 to T11")

    def test_pending_walk_fails(self):
        self.edit("T11-ask-for-help.md", "walk: page", "walk: to add page")
        self.fails("walk 'to add page GUIDE-ASK'")


if __name__ == "__main__":
    unittest.main()
