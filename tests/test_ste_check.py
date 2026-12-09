#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""tools/ste_check.py (#165): what it flags, that it never fails, and that the shipped STE words hold what en holds.

  python3 -I tests/test_ste_check.py
"""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(REPO, "tools"))
import ste_check as sc  # noqa: E402

NAMES = sc.read_list("technical-names.txt")
BANNED = sc.read_list("not-approved.txt")


def kinds(words):
    return sorted({k for k, _ in sc.check_entry(words, NAMES, BANNED)})


class Rules(unittest.TestCase):
    def test_a_short_instruction_and_a_short_description_pass(self):
        self.assertEqual(kinds("Press y to send the message."), [])
        self.assertEqual(kinds("The core queues the message."), [])
        self.assertEqual(kinds("Messages to send (OUTBOX)"), [])

    def test_an_instruction_of_more_than_20_words_and_a_description_of_more_than_25_are_long(self):
        self.assertEqual(kinds("Press " + "the key " * 10 + "now."), ["long"])
        self.assertEqual(kinds("The core " + "reads the file " * 8 + "now."), ["long"])

    def test_a_slot_is_one_word(self):
        self.assertEqual(kinds("Press {a} {b} {c} {d} {e} {f} {g} {h} {i} {j} {k} {l} {m} {n} {o} {p} {q} {r} {s}."), [])

    def test_a_sentence_with_two_instructions_is_multi(self):
        self.assertIn("multi", kinds("Press Enter, then press y."))
        self.assertEqual(kinds("Press Enter. Then press y."), [])

    def test_passive_and_ing_and_semicolon_and_not_approved_are_flagged(self):
        self.assertIn("passive", kinds("The message is sent."))
        self.assertIn("ing", kinds("The core is reading the file."))
        self.assertIn("semicolon", kinds("It stops; it waits."))
        self.assertIn("not-approved", kinds("Utilize the key."))

    def test_a_technical_name_and_a_screen_id_are_kept(self):
        self.assertEqual(kinds("The keying service uses ALE and MSG-VIEW."), [])
        self.assertEqual(kinds("Members (A;B;C)"), [])


class Never_fails(unittest.TestCase):
    def test_the_exit_code_is_0_whatever_it_finds(self):
        self.assertEqual(sc.main(["--lang", "en"]), 0)


class Shipped(unittest.TestCase):
    def test_the_ste_words_hold_every_new_entry(self):
        web = os.path.join(REPO, "apps", "gale-web")
        have = {}
        for fn in sorted(os.listdir(os.path.join(web, "lang", "ste", "new"))):
            with open(os.path.join(web, "lang", "ste", "new", fn), encoding="utf-8") as f:
                have[fn] = json.load(f)
        for fn in sorted(os.listdir(os.path.join(web, "lang", "en", "new"))):
            with open(os.path.join(web, "lang", "en", "new", fn), encoding="utf-8") as f:
                en = json.load(f)
            missing = set(en["text"]) - set(have[fn]["text"])
            self.assertEqual(missing, set(), fn)
        # the entries the checker reads: the same count for en and ste in the new profile
        self.assertEqual(len(sc.entries("ste", "new")), len(sc.entries("en", "new")))

    def test_the_ste_words_have_far_fewer_warnings_than_en(self):
        total = sc.run(["en", "ste"], False, out=lambda *_: None)
        self.assertLess(total[("ste", "new")], total[("en", "new")] // 10)


if __name__ == "__main__":
    unittest.main(verbosity=1)
