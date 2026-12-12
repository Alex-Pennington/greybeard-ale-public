#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""tools/agent_walk.py's mask: frequencies, calls and serials never leave the walk unmasked.

  python3 -I tests/test_agent_walk_mask.py

Every call here is made up: Q prefixes are never issued, and the MARS-form ones have prefixes
no service uses. No real call, frequency or serial is in this file.
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tools"))

import agent_walk  # noqa: E402

# Made-up MARS-form calls: letters then digits, with letters after or none, and a digit first.
MARS_FORM = ("QQM901", "QZA77", "QXQ1234", "QQM9QZ", "QQQQ12QQ", "9QQ123", "9QZ12QZ")
AMATEUR_FORM = ("Q9ZZZ", "QQ0QQ", "Q1QQ")


class Mask(unittest.TestCase):
    def test_mars_form_calls_are_masked(self):
        for call in MARS_FORM:
            with self.subTest(call=call):
                out = agent_walk.mask(f"DE {call} K, to {call}: ok")
                self.assertNotIn(call, out)
                self.assertEqual(out.count("<call>"), 2, out)

    def test_amateur_form_calls_still_masked(self):
        for call in AMATEUR_FORM:
            with self.subTest(call=call):
                self.assertEqual(agent_walk.mask(call), "<call>")

    def test_a_call_inside_a_sentence_and_beside_punctuation(self):
        out = agent_walk.mask("(QQM901) sent to QZA77, QXQ1234; and 9QQ123.")
        for call in ("QQM901", "QZA77", "QXQ1234", "9QQ123"):
            self.assertNotIn(call, out)

    def test_labels_modes_and_standards_stay_readable(self):
        """What the walk must read to drive the screens: channel labels of digits then letters,
        waveform modes, and standards' numbers are not calls."""
        for word in ("14BALE", "07DALE", "600S", "2400L", "ACP127", "ACP126", "SAP13", "M110A", "UTF8",
                     "STANAG", "W1C2", "RSP2", "FT897D"):
            with self.subTest(word=word):
                self.assertEqual(agent_walk.mask(word), word)

    def test_payload_and_arq_modes_stay_readable_in_verdicts(self):
        for mode in sorted(agent_walk._MODE_NAMES):
            with self.subTest(mode=mode):
                self.assertEqual(agent_walk.mask(f"Payload {mode} QQM901 to har: PASS"),
                                 f"Payload {mode} <call> to har: PASS")

    def test_only_exact_mode_names_bypass_call_shape_masking(self):
        self.assertEqual(agent_walk.mask("D3S WID12 WID03 D0U D3SZ WID14 WID120"),
                         "D3S WID12 WID03 <call> <call> <call> <call>")

    def test_learned_address_takes_precedence_over_mode_name(self):
        agent_walk.learn_values(["D3S"])
        try:
            self.assertEqual(agent_walk.mask("D3S"), "<call>")
        finally:
            agent_walk.forget_learned()

    def test_frequencies_and_serials_still_masked(self):
        self.assertEqual(agent_walk.mask("7.123 MHz"), "<freq>")
        self.assertEqual(agent_walk.mask("on 7123456 now"), "on <freq> now")
        self.assertEqual(agent_walk.mask("/dev/serial/by-id/usb-QQQ_FAKE-if00"), "<serial-dev>")

    def test_partial_calls_are_masked(self):
        """A call typed so far in COMPOSE: a three-character prefix, or two letters then a digit."""
        for part in ("QQ9", "QZ0", "9QQ", "9QZ", "Q9Z", "QQ9Q"):
            with self.subTest(part=part):
                self.assertEqual(agent_walk.mask(part), "<call>")
                self.assertEqual(agent_walk.mask(f"To: {part}."), "To: <call>.")

    def test_labels_designators_and_numbers_stay_beside_partial_calls(self):
        for word in ("14BALE", "M037", "M110", "BW3", "BW0", "FT8", "ACP127", "RFC2", "3RD", "1ST", "2ND",
                     "4TH", "RSP2", "M110A", "ISO9"):
            with self.subTest(word=word):
                self.assertEqual(agent_walk.mask(word), word)

    def test_durations_times_and_lists_are_not_frequencies(self):
        for text in ("10,30,180,360", "10, 30, 180, 360", "Handling times: 10,30,180,360",
                     "1.500 s", "2.250 min", "0.250s", "12.12.2026", "10:30.500", "3.125 h"):
            with self.subTest(text=text):
                self.assertEqual(agent_walk.mask(text), text)

    def test_frequencies_beside_values_still_masked(self):
        self.assertEqual(agent_walk.mask("Handling times 10,30,180,360 at 7.123"), "Handling times 10,30,180,360 at <freq>")
        self.assertEqual(agent_walk.mask("7.123 MHz, 1.500 s"), "<freq>, 1.500 s")
        self.assertEqual(agent_walk.mask("14250 kHz"), "<freq>")
        self.assertEqual(agent_walk.mask("14,250 MHz"), "<freq>")


if __name__ == "__main__":
    unittest.main()
