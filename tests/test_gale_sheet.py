#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""tools/gale_sheet.py: a harness reads the kiosk's words from the sheet, in the profile the kiosk draws.

  python3 -I tests/test_gale_sheet.py
"""
import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import gale_sheet as gs  # noqa: E402


def write(path, doc):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(doc, f)


def tree(default="new", sheets=None, langs=None, test_langs=None):
    """A gale-web tree in a temp dir: src/sheet.ts with its DEFAULT_PROFILE and DEFAULT_LANG lines, sheets/<p>/<file>.json
    (keys), lang/en/<p>/<file>.json (the words in `sheets`), and each other language in `langs` (shipped, under lang/)
    or `test_langs` (under tests/test-lang): { code: { profile: { file: { tag: words } } } }."""
    d = tempfile.mkdtemp(dir=os.environ.get("TMPDIR"))
    os.makedirs(os.path.join(d, "src"))
    with open(os.path.join(d, "src", "sheet.ts"), "w", encoding="utf-8") as f:
        f.write("export const PROFILES = ['classic', 'new'] as const;\n"
                f"export const DEFAULT_PROFILE: Profile = '{default}';\n"
                "export const DEFAULT_LANG = 'en';\n")
    for prof, files in (sheets or {}).items():
        for name, text in files.items():
            write(os.path.join(d, "sheets", prof, name), {"keys": {"x": {"label": "not text"}}})
            write(os.path.join(d, "lang", "en", prof, name), {"text": text})
    for base, group in (("lang", langs), (os.path.join("tests", "test-lang"), test_langs)):
        for code, profiles in (group or {}).items():
            for prof, files in profiles.items():
                for name, text in files.items():
                    write(os.path.join(d, base, code, prof, name), {"text": text})
    return d


SHEETS = {"classic": {"a.json": {"row": "Machine mode"}, "b.json": {"ask": "Turn {what} ON?"}},
          "new": {"a.json": {"row": "Answer by itself (MACHINE MODE)"}, "b.json": {"ask": "Turn {what} ON and save?"}}}
# A language that words the new profile only, and leaves an entry out.
OTHER = {"new": {"a.json": {"row": "Ántwort ({what})"}}}


class GaleSheet(unittest.TestCase):
    def test_default_profile_is_read_from_sheet_ts(self):
        self.assertEqual(gs.default_profile(tree("classic")), "classic")
        self.assertEqual(gs.default_profile(tree("new")), "new")

    def test_the_real_default_profile_is_one_with_sheets(self):
        p = gs.default_profile()
        self.assertTrue(os.path.isdir(os.path.join(gs.WEB, "sheets", p)), p)

    def test_no_default_line_raises(self):
        d = tree()
        with open(os.path.join(d, "src", "sheet.ts"), "w", encoding="utf-8") as f:
            f.write("export const PROFILES = ['classic'];\n")
        with self.assertRaises(ValueError):
            gs.default_profile(d)

    def test_words_follow_the_default_profile_and_an_override(self):
        d = tree("new", SHEETS)
        self.assertEqual(gs.words("row", web=d), "Answer by itself (MACHINE MODE)")
        self.assertEqual(gs.words("row", profile="classic", web=d), "Machine mode")
        c = tree("classic", SHEETS)
        self.assertEqual(gs.words("row", web=c), "Machine mode")

    def test_entries_from_every_file_of_the_profile(self):
        d = tree("new", SHEETS)
        self.assertEqual(gs.words("ask", web=d), "Turn {what} ON and save?")

    def test_slots_are_filled_as_sheet_ts_fills_them(self):
        d = tree("new", SHEETS)
        self.assertEqual(gs.words("ask", {"what": "it"}, web=d), "Turn it ON and save?")
        self.assertEqual(gs.words("ask", {"other": 1}, web=d), "Turn {what} ON and save?")
        self.assertEqual(gs.fill("{a} and {b}", {"a": 3}), "3 and {b}")

    def test_a_missing_tag_or_profile_raises(self):
        d = tree("new", SHEETS)
        with self.assertRaises(KeyError):
            gs.words("nope", web=d)
        with self.assertRaises(KeyError):
            gs.words("x", web=d)  # a keys entry is not text
        with self.assertRaises(ValueError):
            gs.words("row", profile="none", web=d)

    def test_the_real_default_language_is_shipped(self):
        l = gs.default_lang()
        self.assertEqual(l, "en")
        self.assertIn(l, gs.languages())
        self.assertNotIn("zz", gs.languages())  # the test language is no shipped one
        self.assertEqual(gs.default_lang(tree()), "en")

    def test_a_language_words_what_it_has_and_the_default_the_rest(self):
        d = tree("new", SHEETS, langs={"de": OTHER})
        self.assertEqual(gs.words("row", web=d, lang="de"), "Ántwort ({what})")
        self.assertEqual(gs.words("row", {"what": "x"}, web=d, lang="de"), "Ántwort (x)")
        self.assertEqual(gs.words("ask", web=d, lang="de"), "Turn {what} ON and save?")  # left out: the default's
        self.assertEqual(gs.words("row", web=d), "Answer by itself (MACHINE MODE)")  # no language: the default
        self.assertEqual(gs.words("row", profile="classic", web=d, lang="de"), "Machine mode")  # a profile it does not word
        self.assertEqual(gs.match("row", "Ántwort (QQ9AAA)", web=d, lang="de")["what"], "QQ9AAA")
        self.assertEqual(gs.match("row", "Machine mode", web=d, lang="de")["_profile"], "classic")  # a profile it does not word
        self.assertIsNone(gs.match("row", "Answer by itself (MACHINE MODE)", web=d, lang="de"))
        self.assertEqual(gs.words_all("row", web=d, lang="de"), ["Machine mode", "Ántwort ({what})"])

    def test_the_test_language_is_read_where_the_shipped_ones_are_not(self):
        d = tree("new", SHEETS, test_langs={"zz": OTHER})
        self.assertEqual(gs.words("row", web=d, lang="zz"), "Ántwort ({what})")
        self.assertEqual(gs.languages(d), ["en"])

    def test_an_unknown_language_raises(self):
        d = tree("new", SHEETS)
        with self.assertRaises(ValueError):
            gs.words("row", web=d, lang="nope")

    def test_the_real_test_language_has_words_of_its_own(self):
        zz = gs.words("screen-MSG-INBOX", lang="zz")
        self.assertNotEqual(zz, gs.words("screen-MSG-INBOX"))

    def test_the_real_sheet_matches_its_json(self):
        p = gs.default_profile()
        with open(os.path.join(gs.WEB, "lang", gs.default_lang(), p, "bbs.json"), encoding="utf-8") as f:
            want = json.load(f)["text"]["bbs-field.machine_mode"]
        self.assertEqual(gs.words("bbs-field.machine_mode"), want)


if __name__ == "__main__":
    unittest.main()
