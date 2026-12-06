#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""tools/iq_leak.py: carrier and opposite-sideband leakage of a swept tone, on synthetic CS16.

  TMPDIR=<scratch outside /tmp> python3 -I tests/test_iq_leak.py [-v]

Each capture is written with a known passband, a known opposite sideband (its dBc varying across
the audio band), a known carrier shifted off the dial (DIG SHIFT) and the RSP2's DC spur at the
capture's centre, after an unkeyed lead of noise and the spur alone. The tool must find the sweep
without being told where it starts, read the carrier at its shift and not at the spur, and read
each band's passband, opposite dBc and carrier dBc back. It must exit 2 when there is nothing to
measure. Scratch goes to a new directory under TMPDIR and is left there.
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
import iq_leak  # noqa: E402

RATE = 48000
WORK = tempfile.mkdtemp(prefix="test_iq_leak.")
F0, F1, SECS = 300.0, 3000.0, 6.0


def passband_db(f):
    """The made-up transmitter's passband: 0 dB at 1500 Hz, -3 dB at 300 and 2700 Hz."""
    return -3.0 * ((np.asarray(f) - 1500.0) / 1200.0) ** 2


def opposite_dbc(f):
    """Its opposite sideband: -50 dBc at 300 Hz rising to -30 dBc at 3000 Hz."""
    return -50.0 + 20.0 * (np.asarray(f) - 300.0) / 2700.0


def write_capture(name, offset_hz, shift_hz, lead_s, total_s, *, level_dbfs=-10.0, carrier_dbc=-45.0,
                  carrier=True, sweep=True, spur_dbfs=-30.0, noise_dbfs_hz=-100.0, seed=1, sidecar=True,
                  fill=None, extra_sweeps=(), spur_keyed=False):
    """A capture: tuner at dial + offset_hz, the dial at baseband -offset_hz. The sweep starts lead_s
    in; the carrier (at dial + shift) is keyed from 0.2 s before the sweep to 0.2 s after it."""
    rng = np.random.default_rng(seed)
    n = int(total_s * RATE)
    t = np.arange(n) / RATE
    sigma = math.sqrt(10 ** (noise_dbfs_hz / 10) * RATE / 2)
    x = rng.normal(0, sigma, n) + 1j * rng.normal(0, sigma, n)
    if not spur_keyed:
        x += 10 ** (spur_dbfs / 20)  # the RSP2's DC spur, keyed or not
    axis = -offset_hz + shift_hz  # the carrier, in baseband
    k = math.log(F1 / F0) / SECS
    for start, lvl, with_carrier in [(lead_s, level_dbfs, carrier)] + list(extra_sweeps):
        if not sweep:
            break
        ts = t - start
        on = (ts >= 0) & (ts <= SECS)
        f = F0 * np.exp(k * np.clip(ts, 0, SECS))
        phi = 2 * np.pi * F0 * np.expm1(k * np.clip(ts, 0, SECS)) / k
        a = 10 ** ((lvl + passband_db(f)) / 20)
        base = 2 * np.pi * axis * t
        x += on * a * np.exp(1j * (base + phi))
        x += on * a * 10 ** (opposite_dbc(f) / 20) * np.exp(1j * (base - phi + 0.7))
        if with_carrier:
            keyed = (ts >= -0.2) & (ts <= SECS + 0.2)
            x += keyed * 10 ** ((lvl + carrier_dbc) / 20) * np.exp(1j * (base + 0.3))
            if spur_keyed:
                x += keyed * 10 ** (spur_dbfs / 20)
    out = np.empty(2 * n, dtype="<i2")
    out[0::2] = np.clip(np.round(x.real * 32768), -32768, 32767)
    out[1::2] = np.clip(np.round(x.imag * 32768), -32768, 32767)
    if fill:
        a0, a1 = int(fill[0] * RATE), int(fill[1] * RATE)
        out[2 * a0:2 * a1] = 0
    path = os.path.join(WORK, name + ".cs16")
    out.tofile(path)
    if sidecar:
        with open(os.path.join(WORK, name + ".json"), "w") as f:
            # start_unix is deliberately wrong: the tool must search, never trust it.
            json.dump({"tool": "rsp2_record", "rate": RATE, "centre_offset_hz": offset_hz,
                       "start_unix": 1.0, "samples": n, "complete": True}, f)
    return path


def run(argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
        rc = iq_leak.main(argv)
    return rc, buf.getvalue()


def run_json(path, *extra):
    jpath = path + ".report.json"
    rc, out = run([path, "--f0", str(F0), "--f1", str(F1), "--seconds", str(SECS), "--json", jpath, *extra])
    rep = None
    if rc == 0:
        with open(jpath) as f:
            rep = json.load(f)
    return rc, out, rep


class Leak(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # The recorder's layout: tuner 10 kHz above the dial; DIG SHIFT moves the carrier +170 Hz.
        cls.lead = 3.37
        cls.path = write_capture("main", 10000.0, 170.0, cls.lead, 11.0)
        cls.rc, cls.out, cls.rep = run_json(cls.path)

    def test_exit_0_report_only(self):
        self.assertEqual(self.rc, 0, self.out)
        self.assertIn("report only", self.out)
        self.assertTrue(self.rep["report_only"])
        self.assertNotIn("PASS", self.out)
        self.assertNotIn("FAIL", self.out)

    def test_finds_the_sweep(self):
        s = self.rep["sweep"]
        self.assertAlmostEqual(s["start_s"], self.lead, delta=0.03)
        self.assertAlmostEqual(s["shift_hz"], 170.0, delta=5.0)

    def test_carrier_at_its_shift(self):
        c = self.rep["carrier"]
        self.assertTrue(c["found"])
        self.assertAlmostEqual(c["offset_hz"], 170.0, delta=5.0)

    def test_bands(self):
        bands = self.rep["bands"]
        self.assertEqual(len(bands), 27)
        ref = float(np.median([passband_db((b["from_hz"] + b["to_hz"]) / 2) for b in bands
                               if 500 <= (b["from_hz"] + b["to_hz"]) / 2 <= 1500]))
        for b in bands:
            fc = (b["from_hz"] + b["to_hz"]) / 2
            with self.subTest(band=fc):
                self.assertGreater(b["frames"], 0)
                self.assertAlmostEqual(b["passband_db"], passband_db(fc) - ref, delta=0.5)
                self.assertFalse(b["opposite_bound"])
                self.assertAlmostEqual(b["opposite_dbc"], opposite_dbc(fc), delta=1.0)
                self.assertFalse(b["carrier_bound"])
                self.assertAlmostEqual(b["carrier_dbc"], -45.0 - passband_db(fc), delta=1.0)

    def test_summary(self):
        self.assertAlmostEqual(self.rep["opposite"]["worst_dbc"], opposite_dbc(2950), delta=1.0)
        lo3, hi3 = self.rep["passband"]["minus3db_hz"]
        self.assertLessEqual(lo3, 400)
        self.assertGreaterEqual(hi3, 2600)
        self.assertLessEqual(hi3, 2750)
        self.assertFalse(self.rep["rsp2_image_overlaps_opposite"])
        self.assertAlmostEqual(self.rep["noise"]["dbfs_per_hz"], -100.0, delta=1.0)

    def test_offsets_only(self):
        # Offsets only: the report carries no absolute frequency (the capture has none to give).
        for key in ("dial_hz", "center_hz", "tuner_hz"):
            self.assertNotIn(key, json.dumps(self.rep))


class DcSpur(unittest.TestCase):
    def test_spur_inside_the_carrier_search_is_not_the_carrier(self):
        # The tuner only 40 Hz above the dial, the carrier shifted -120 Hz: the spur at +40 Hz sits
        # inside a 200 Hz carrier search (100 ms frames, 10 Hz bins) and is 5 dB over the carrier.
        # The noise reference cannot cancel it: here it comes and goes with the key.
        p = write_capture("spur", 40.0, -120.0, 2.5, 10.0, spur_dbfs=-50.0, spur_keyed=True)
        rc, out, rep = run_json(p, "--frame-s", "0.1", "--carrier-search-hz", "200")
        self.assertEqual(rc, 0, out)
        self.assertAlmostEqual(rep["carrier"]["offset_hz"], -120.0, delta=5.0)
        self.assertGreater(abs(rep["carrier"]["offset_hz"] - 40.0), 100.0)
        # Without the guard, the spur is taken for the carrier.
        rc, out, rep = run_json(p, "--frame-s", "0.1", "--carrier-search-hz", "200", "--dc-guard-hz", "0")
        self.assertEqual(rc, 0, out)
        self.assertAlmostEqual(rep["carrier"]["offset_hz"], 40.0, delta=5.0)

    def test_find_carrier_skips_the_dc_guard(self):
        rel = np.arange(-50, 51) * 10.0
        noise = np.full(rel.size, 1e-8)
        net = np.zeros(rel.size)
        net[rel == 50.0] = 1e-3     # DC spur, the strongest
        net[rel == -120.0] = 1e-5   # the carrier
        dc = np.abs(rel - 50.0) <= 100
        off, found = iq_leak.find_carrier(net, noise, rel, -120.0, 200.0, dc)
        self.assertTrue(found)
        self.assertAlmostEqual(off, -120.0, delta=5.0)
        off, found = iq_leak.find_carrier(net, noise, rel, -120.0, 200.0, np.zeros(rel.size, bool))
        self.assertAlmostEqual(off, 50.0, delta=5.0)  # without the guard it would be taken


class Variants(unittest.TestCase):
    def test_suppressed_carrier_is_a_bound(self):
        p = write_capture("nocarrier", -12000.0, 0.0, 2.0, 9.0, carrier=False)
        rc, out, rep = run_json(p)
        self.assertEqual(rc, 0, out)
        self.assertFalse(rep["carrier"]["found"])
        self.assertTrue(rep["carrier"]["bound"])
        self.assertTrue(all(b["carrier_bound"] for b in rep["bands"]))
        self.assertIn("<=", out)
        self.assertLess(rep["carrier"]["median_dbc"], -60.0)

    def test_window_picks_the_sweep(self):
        # Two sweeps: the louder at 1.5 s, the other at 9 s. Searched whole, the louder wins;
        # inside --window 8 10, the other is found.
        p = write_capture("two", 10000.0, 0.0, 9.0, 17.0, level_dbfs=-20.0,
                          extra_sweeps=[(1.5, -8.0, False)])
        rc, out, rep = run_json(p, "--noise", "0", "1.2", "--window", "8", "10")
        self.assertEqual(rc, 0, out)
        self.assertAlmostEqual(rep["sweep"]["start_s"], 9.0, delta=0.03)
        rc, out, rep = run_json(p, "--noise", "0", "1.2")
        self.assertEqual(rc, 0, out)
        self.assertAlmostEqual(rep["sweep"]["start_s"], 1.5, delta=0.03)

    def test_fill_is_skipped(self):
        p = write_capture("fill", 10000.0, 0.0, 2.0, 9.0, fill=(4.0, 4.3))
        rc, out, rep = run_json(p)
        self.assertEqual(rc, 0, out)
        self.assertGreaterEqual(rep["frames"]["fill_skipped"], 6)
        self.assertAlmostEqual(rep["sweep"]["start_s"], 2.0, delta=0.03)

    def test_cut_short_capture_still_reads_what_is_there(self):
        # The capture ends 4 s into a 6 s sweep: its bands past the cut have no frames.
        p = write_capture("short", 10000.0, 0.0, 2.0, 6.0)
        rc, out, rep = run_json(p)
        self.assertEqual(rc, 0, out)
        self.assertAlmostEqual(rep["sweep"]["start_s"], 2.0, delta=0.05)
        self.assertEqual(rep["bands"][-1]["frames"], 0)
        self.assertGreater(rep["bands"][0]["frames"], 0)


class CannotMeasure(unittest.TestCase):
    def test_noise_only(self):
        p = write_capture("noise", 10000.0, 0.0, 2.0, 9.0, sweep=False)
        rc, out, _ = run_json(p)
        self.assertEqual(rc, 2)
        self.assertIn("no sweep found", out)

    def test_no_lead(self):
        p = write_capture("nolead", 10000.0, 0.0, 0.4, 7.0)
        rc, out, _ = run_json(p)
        self.assertEqual(rc, 2)
        self.assertIn("unkeyed lead", out)

    def test_no_sidecar(self):
        p = write_capture("noside", 10000.0, 0.0, 2.0, 9.0, sidecar=False)
        rc, out, _ = run_json(p)
        self.assertEqual(rc, 2)
        self.assertIn("no rate or centre offset", out)
        rc, out, _ = run_json(p, "--rate", str(RATE), "--centre-offset-hz", "10000")
        self.assertEqual(rc, 0, out)

    def test_missing_file(self):
        rc, out, _ = run_json(os.path.join(WORK, "absent.cs16"))
        self.assertEqual(rc, 2)

    def test_carrier_search_into_the_sweep(self):
        rc, out, _ = run_json(self_path(), "--carrier-search-hz", "250")
        self.assertEqual(rc, 2)
        self.assertIn("--carrier-search-hz", out)


def self_path():
    p = os.path.join(WORK, "plain.cs16")
    if not os.path.exists(p):
        write_capture("plain", 10000.0, 0.0, 2.0, 9.0)
    return p


if __name__ == "__main__":
    unittest.main()
