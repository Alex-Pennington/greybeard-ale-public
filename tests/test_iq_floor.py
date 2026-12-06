#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""tools/iq_floor.py: the noise floor of a quiet channel from raw CS16 I/Q, on synthetic I/Q.

  python3 -I tests/test_iq_floor.py [-v]

White noise of known power is written as CS16; its floor must read back as that power per Hz.
A carrier inside the channel must not move the median. A 3 dB rise must FAIL and a second
capture of the same noise must PASS. No frequency may appear in the output.
Scratch goes to a new directory under TMPDIR and is left there.
"""
import contextlib
import io
import json
import math
import os
import sys
import tempfile
import unittest

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
import iq_floor  # noqa: E402

RATE = 48000
CENTER = 7_111_000          # made-up test tuning
DIAL = 7_123_456            # made-up quiet channel, 12.456 kHz above the tuner
WORK = tempfile.mkdtemp(prefix="test_iq_floor.")


def write_cs16(name, secs, power_dbfs, seed, carrier_hz=None, carrier_dbfs=-20.0, sidecar=False):
    rng = np.random.default_rng(seed)
    n = int(secs * RATE)
    sigma = 10 ** (power_dbfs / 20) / math.sqrt(2)
    x = rng.normal(0, sigma, n) + 1j * rng.normal(0, sigma, n)
    if carrier_hz is not None:
        x += 10 ** (carrier_dbfs / 20) * np.exp(2j * np.pi * (carrier_hz - CENTER) * np.arange(n) / RATE)
    out = np.empty(2 * n, dtype="<i2")
    out[0::2] = np.round(x.real * 32768)
    out[1::2] = np.round(x.imag * 32768)
    path = os.path.join(WORK, name + ".cs16")
    out.tofile(path)
    if sidecar:
        with open(os.path.join(WORK, name + ".json"), "w") as f:
            json.dump({"rate_readback": RATE, "tuner_hz_readback": CENTER}, f)
    return path


def run_main(argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
        rc = iq_floor.main(argv)
    return rc, buf.getvalue()


class Floor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.off = write_cs16("off", 8, -50.0, 1, sidecar=True)
        cls.off2 = write_cs16("off2", 8, -50.0, 2, sidecar=True)
        cls.on3 = write_cs16("on3", 8, -47.0, 3, sidecar=True)
        cls.carrier = write_cs16("carrier", 8, -50.0, 4, carrier_hz=DIAL + 1500, sidecar=True)

    def test_white_noise_reads_its_density(self):
        floors, info = iq_floor.segment_floors(self.off, RATE, CENTER, DIAL)
        want = -50.0 - 10 * math.log10(RATE)
        self.assertAlmostEqual(sum(floors) / len(floors), want, delta=0.3)
        self.assertEqual(len(floors), 8)
        self.assertGreater(info["bins"], 100)

    def test_carrier_in_channel_does_not_move_the_median(self):
        a = iq_floor.summarise(iq_floor.segment_floors(self.off, RATE, CENTER, DIAL)[0], 2700)
        b = iq_floor.summarise(iq_floor.segment_floors(self.carrier, RATE, CENTER, DIAL)[0], 2700)
        self.assertLess(abs(a["dbfs_per_hz"] - b["dbfs_per_hz"]), 0.3)

    def test_compare_same_noise_passes_and_3db_rise_fails(self):
        rc, out = run_main(["compare", self.off, self.off2, "--dial-hz", str(DIAL)])
        self.assertEqual(rc, 0, out)
        self.assertIn("PASS", out)
        js = os.path.join(WORK, "cmp.json")
        rc, out = run_main(["compare", self.off, self.on3, "--dial-hz", str(DIAL), "--json", js])
        self.assertEqual(rc, 1, out)
        with open(js) as f:
            d = json.load(f)
        self.assertEqual(d["verdict"], "FAIL")
        self.assertAlmostEqual(d["rise_db"], 3.0, delta=0.3)

    def test_max_rise_overrides_the_statistical_limit(self):
        rc, out = run_main(["compare", self.off, self.on3, "--dial-hz", str(DIAL), "--max-rise-db", "4"])
        self.assertEqual(rc, 0, out)

    def test_sidecar_and_arguments_agree(self):
        self.assertEqual(iq_floor.parse_sidecar(self.off), (RATE, CENTER))
        rc1, out1 = run_main(["floor", self.off, "--dial-hz", str(DIAL)])
        rc2, out2 = run_main(["floor", self.off, "--dial-hz", str(DIAL), "--rate", str(RATE),
                              "--center-hz", str(CENTER)])
        self.assertEqual((rc1, rc2), (0, 0))
        self.assertEqual(out1, out2)

    def test_no_frequency_in_any_output(self):
        js = os.path.join(WORK, "mask.json")
        rc, out = run_main(["compare", self.off, self.on3, "--dial-hz", str(DIAL), "--json", js])
        with open(js) as f:
            text = out + f.read()
        for hz in (DIAL, CENTER):
            for form in (str(hz), f"{hz / 1e3:g}", f"{hz / 1e6:g}", f"{hz / 1e3:.1f}", str(hz // 1000)):
                self.assertNotIn(form, text)
        self.assertIn(iq_floor.MASK, text)

    def test_channel_outside_the_span_is_bad_input(self):
        rc, out = run_main(["floor", self.off, "--dial-hz", str(CENTER + RATE)])
        self.assertEqual(rc, 2)
        self.assertIn("outside", out)

    def test_no_rate_is_bad_input(self):
        bare = write_cs16("bare", 1, -50.0, 5)
        rc, out = run_main(["floor", bare, "--dial-hz", str(DIAL)])
        self.assertEqual(rc, 2)

    def test_verdict_rule(self):
        off = {"dbfs_per_hz": -100.0, "sd_db": 0.2, "segments": 8}
        on = {"dbfs_per_hz": -99.9, "sd_db": 0.2, "segments": 8}
        v, rise, limit, rule = iq_floor.verdict(off, on)
        self.assertEqual(v, "PASS")
        self.assertAlmostEqual(limit, 2 * math.sqrt(2 * 0.04 / 8), places=3)
        on["dbfs_per_hz"] = -99.0
        self.assertEqual(iq_floor.verdict(off, on)[0], "FAIL")


if __name__ == "__main__":
    unittest.main()
