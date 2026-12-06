#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Every note on the proofs page starts collapsed, and keeps its words.

  python3 -I tests/test_proofs_notes_collapsed.py [-v]

A note is a stage note, a bench note, an on-air note, a requirement's note, step or limits, and a
test set's "what" and "note" paragraphs. Each must sit in a native <details class="note"> that is
closed by default (no "open" attribute), so it opens on a click without scripts. The summary line
and the body together must read as the note itself: collapsing a note never rewords it.
"""
import sys
import unittest
from html.parser import HTMLParser
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "tools"))
import proofs_report as pr  # noqa: E402

VOID = {"meta", "link", "input", "br", "img", "hr"}
NOTE_CLASSES = {"stage-note", "what"}


class Notes(HTMLParser):
    """Collects each <details class="note"> (open or not, and its text), and every note-class
    element with whether it lies inside a closed note."""

    def __init__(self):
        super().__init__()
        self.stack, self.details, self.loose = [], [], []
        self.scope = []  # "set" or "stage" sections we are inside

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls = set((a.get("class") or "").split())
        if tag == "details" and "note" in cls:
            self.details.append({"open": "open" in a, "text": []})
        inside = any(t == "details" and n is not None for t, n in self.stack)
        scoped = bool({"set", "stage"} & cls) or any(c in ("set", "stage") for _, c in self.scope)
        if cls & NOTE_CLASSES and scoped and not inside:
            self.loose.append((tag, a.get("class")))
        if tag in VOID:
            return
        note_ix = len(self.details) - 1 if (tag == "details" and "note" in cls) else None
        self.stack.append((tag, note_ix))
        self.scope.append((tag, "set" if "set" in cls else "stage" if "stage" in cls else None))

    def handle_endtag(self, tag):
        if tag in VOID:
            return
        self.stack.pop()
        self.scope.pop()

    def handle_data(self, data):
        for _, n in reversed(self.stack):
            if n is not None:
                self.details[n]["text"].append(data)
                return


def norm(s):
    return " ".join(s.split())


def page_and_notes():
    sets = [
        {"id": "T1", "order": 10, "title": "A set", "what": "First sentence of what. Second sentence.",
         "decoder": "x", "note": "A set note.",
         "items": [{"name": "a", "mode": "m", "status": "pass", "decoded": "d"}]},
        {"id": "T2", "order": 20, "title": "Another set", "what": "Only one sentence of what.",
         "decoder": "x", "items": [{"name": "b", "mode": "m", "status": "partial", "decoded": "d"}]},
    ]
    onair = {"ale": {"proven": True, "evidence": "Words on air. More words."},
             "radio": {"proven": True, "evidence": "One sentence on air."}}
    other = {"receiver": "A second receiver.",
             "stages": {"110a": {"state": "partial", "mark": "m", "evidence": "Second receiver evidence. More."}}}
    html = pr.render(sets, "now", onair, None, 0, other)
    notes = [t for _, _, _, t in pr.STAGES] + [b[1] for b in pr.BENCH.values()]
    notes += ["On air: Words on air. More words.", "On air: One sentence on air.",
              "On air, second receiver: Second receiver evidence. More."]
    notes += [t for ts in pr.BENCH_EXTRA.values() for t in ts]
    for n, _, t, *r in pr.REQUIREMENTS:
        notes.append(t)
        if r:
            notes += [s[1] for s in r[0]]
            if len(r) > 1:
                notes.append(r[1])
        notes += pr.REQ_EXTRA.get(n, [])
    notes += ["First sentence of what. Second sentence. A set note.", "Only one sentence of what."]
    return html, notes


class NotesCollapsed(unittest.TestCase):
    def setUp(self):
        self.html, self.notes = page_and_notes()
        self.p = Notes()
        self.p.feed(self.html)

    def test_every_note_is_in_a_closed_details(self):
        self.assertEqual(self.p.loose, [], "note elements outside a <details class=\"note\">")
        self.assertTrue(self.p.details)
        self.assertEqual([d for d in self.p.details if d["open"]], [], "a note starts open")

    def test_each_note_once_with_its_words(self):
        got = [norm(" ".join(d["text"])) for d in self.p.details]
        for n in self.notes:
            n = norm(n)
            # Read as shown: the summary then the body. A one-sentence note shows under a label.
            shown = [g for g in got if g == n or g.endswith(n) and g[:-len(n)].strip() in ("Notes", "On air",
                                                                                             "On air, second receiver")]
            self.assertEqual(len(shown), 1, f"note not shown exactly once, unchanged: {n[:70]}")
        self.assertEqual(len(got), len(self.notes), "a <details class=\"note\"> holds something that is not a note")

    def test_files_list_is_not_a_note(self):
        self.assertIn('<details class="files"', self.html)
        page = (ROOT / "tools" / "proofs_page.html").read_text()
        self.assertIn('querySelector("details.files")', page)

    def test_split_keeps_words(self):
        for t in ("One. Two.", "Rate 0.857 ppm. Next.", 'Says "not verifiable". Then.', "No stop", "A (b). C"):
            h, r = pr.split_first(t)
            self.assertEqual(norm(h + " " + r), norm(t))
        self.assertEqual(pr.split_first("Rate 0.857 ppm. Next."), ("Rate 0.857 ppm.", "Next."))


if __name__ == "__main__":
    unittest.main()
