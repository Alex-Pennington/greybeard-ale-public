#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""tools/ui_audit/vocab.py: the vocabulary audit runs, is deterministic, and finds the title-bar state words.

Off the network and off the browser; it reads apps/gale-web/src.

  python3 -I tests/test_ui_audit_vocab.py
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SCRIPT = os.path.join(REPO, "tools", "ui_audit", "vocab.py")
TMP = os.path.join(REPO, ".tmp")
sys.path.insert(0, os.path.join(REPO, "tools", "ui_audit"))
import vocab  # noqa: E402


def run(out):
    return subprocess.run([sys.executable, "-I", SCRIPT, "--out-dir", out], capture_output=True, text=True)


class VocabAudit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)

    def test_runs_twice_with_identical_output(self):
        with tempfile.TemporaryDirectory(dir=TMP) as a, tempfile.TemporaryDirectory(dir=TMP) as b:
            ra, rb = run(a), run(b)
            self.assertEqual(ra.returncode, 0, ra.stderr)
            self.assertEqual(rb.returncode, 0, rb.stderr)
            for f in ("vocab.md", "vocab.json"):
                with open(os.path.join(a, f), "rb") as x, open(os.path.join(b, f), "rb") as y:
                    self.assertEqual(x.read(), y.read(), f)

    def test_check_flags_a_stale_file(self):
        with tempfile.TemporaryDirectory(dir=TMP) as a:
            run(a)
            ok = subprocess.run([sys.executable, "-I", SCRIPT, "--out-dir", a, "--check"], capture_output=True, text=True)
            self.assertEqual(ok.returncode, 0)
            with open(os.path.join(a, "vocab.md"), "a") as f:
                f.write("x\n")
            bad = subprocess.run([sys.executable, "-I", SCRIPT, "--out-dir", a, "--check"], capture_output=True, text=True)
            self.assertEqual(bad.returncode, 1)

    def test_state_words_all_defined_and_anchored(self):
        S = vocab.sheetmod.Source(vocab.SRC, vocab.sheetmod.profiles(vocab.SRC)[0])
        rows, words = vocab.state_word_rows(S)
        self.assertEqual(words, sorted(vocab.STATE_ORDER))
        for r in rows:
            self.assertNotIn("ANCHOR NOT FOUND", r["set_at"], r["word"])
            self.assertNotIn("ANCHOR NOT FOUND", r["legend_at"], r["word"])
            self.assertTrue(r["means"] and r["do"] and r["standard_basis"], r["word"])

    def test_every_sheet_word_is_listed(self):
        """A sheet value no record says is listed once, placed by testid, tag literal, tag prefix or
        "(sheet)"; one a record says (whole, a {slot} any placeholder) is not listed again."""
        S = vocab.sheetmod.Source(vocab.SRC, vocab.sheetmod.profiles(vocab.SRC)[0])
        files = vocab.src_files()
        tags = sorted(t for t, v in S.sheet.text.items() if isinstance(v, str) and v.strip())
        said = [vocab.Rec("x.ts", 1, "literal", S.sheet.text[t]) for t in tags[1:]]
        out = vocab.sheet_coverage_records(S, files, said)
        mine = [r for r in out if r.text == vocab.SLOT.sub(lambda m: vocab.PH_OPEN + m.group(1) + vocab.PH_CLOSE,
                                                          S.sheet.text[tags[0]])]
        self.assertEqual(len(mine), 1, tags[0])
        self.assertTrue(mine[0].file and mine[0].line, mine[0].symbol)
        self.assertTrue(mine[0].symbol.startswith((tags[0] + " (", "(sheet) " + tags[0])), mine[0].symbol)
        self.assertFalse([r for r in out if r.symbol.split(" ")[0] in tags[1:] or r.symbol.startswith("(sheet) " + tags[1] + " ")])

    def test_state_maps_read_from_the_sheet(self):
        S = vocab.sheetmod.Source(vocab.SRC, vocab.sheetmod.profiles(vocab.SRC)[0])
        got = {r.text for r in vocab.map_records(S)}
        self.assertIn("Sent (SENT)", got)
        self.assertIn("New (NEW)", got)
        self.assertIn("Routine (R)", got)

    def test_finds_known_strings(self):
        recs, _digest, _t, _l, _e, _s = vocab.collect(vocab.sheetmod.profiles(vocab.SRC)[0])
        texts = {r["text"] for r in recs}
        self.assertIn("CORE DOWN: the message core is not answering. What is shown below is from before it stopped.", texts)
        self.assertTrue(any(r["text"].startswith("Waiting to send (OUTBOX)") and r["surface"] == "MSG-OUTBOX" for r in recs))
        internal = {r["text"] for r in recs if r["class"] == "internal"}
        self.assertIn("scanner NOT ANSWERING", internal)

    def test_reads_the_frame_from_the_sheet_once_per_profile(self):
        # The title bar's, the rail's and the F-key bar's words live in sheets/<profile>/frame.json; each
        # profile's run finds them at the code that draws them, attributed to the frame surface.
        for p in vocab.sheetmod.profiles(vocab.SRC):
            recs = vocab.collect(p)[0]
            got = {(r["surface"], r["text"], r["file"]) for r in recs}
            self.assertIn(("TITLE-BAR", "Shift+F1 Keys", "apps/gale-web/src/frame/parts.tsx"), got, p)
            self.assertIn(("KEY-RAIL", "Waiting to send (OUTBOX)", "apps/gale-web/src/screens.ts"), got, p)
            self.assertIn(("F-KEY-BAR", "Waiting to send", "apps/gale-web/src/screens.ts"), got, p)
            self.assertIn(("TITLE-BAR", "MSG-OUTBOX", "apps/gale-web/src/screens.ts"), got, p)
            self.assertFalse(any(r["text"] in ("head-keys", "screen-{b.id}") for r in recs), p)

    def test_output_names_the_profiles(self):
        with tempfile.TemporaryDirectory(dir=TMP) as a:
            self.assertEqual(run(a).returncode, 0)
            with open(os.path.join(a, "vocab.json"), encoding="utf-8") as f:
                self.assertEqual(json.load(f)["profiles"], ["classic", "new"])
            with open(os.path.join(a, "vocab.md"), encoding="utf-8") as f:
                self.assertIn("Sheet profiles read: classic, new", f.read())

    def test_lexer_reads_jsx_templates_and_skips_comments(self):
        src = (
            "export function A({x}: {x: string}) {\n"
            "  // 'not shown'\n"
            "  const t = `waiting ${x ? 'a' : 'b'} here`;\n"
            "  return <div className=\"c\" title=\"Hello there\">Press <kbd>y</kbd> to go, {x}.{/* no */}</div>;\n"
            "}\n"
        )
        lx = vocab.Lexer(src, "t.tsx", True)
        lx.code(0)
        got = {(r.kind, vocab.shown(r.text)) for r in lx.recs}
        self.assertIn(("jsx-text", "Press y to go, {x}."), got)
        self.assertIn(("jsx-attr", "Hello there"), got)
        self.assertIn(("template", "waiting {x ? 'a' : 'b'} here"), got)
        self.assertFalse(any("not shown" in r.text for r in lx.recs))


if __name__ == "__main__":
    unittest.main()
