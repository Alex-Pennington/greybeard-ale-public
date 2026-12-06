#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests for tools/gale_tx.py's world check (design v1.9 HARD RULE: no automated route between
MARS and the amateur world).

  python3 -I tests/test_gale_tx.py

gale-tx keys nothing and opens no audio device. Its backend here is a stand-in for
m110a_tx_file that writes a short tone as 48 kHz PCM. tests/gale_tx_loopback.py runs the real
backends. Fixtures live in a fresh directory under $TMPDIR. The payload is made-up text.
"""
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(REPO, "tools"))

import gale_tx  # noqa: E402

FAKE_TX_FILE = """#!{exe}
# A stand-in for m110a_tx_file: --ending answers eom+flush; MODE IN OUT writes a 1 s tone.
import math, struct, sys
if sys.argv[1:] == ["--ending"]:
    print("eom+flush")
    sys.exit(0)
with open(sys.argv[3], "wb") as f:
    f.write(b"".join(struct.pack("<h", int(8000 * math.sin(2 * math.pi * 1800 * i / 48000))) for i in range(48000)))
"""


class World(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="gale_tx_world_")
        self.addCleanup(shutil.rmtree, self.d)
        fake = os.path.join(self.d, "m110a_tx_file")
        with open(fake, "w") as f:
            f.write(FAKE_TX_FILE.format(exe=sys.executable))
        os.chmod(fake, 0o755)
        old = gale_tx.TX_FILE
        gale_tx.TX_FILE = fake
        self.addCleanup(setattr, gale_tx, "TX_FILE", old)
        self.inp = os.path.join(self.d, "in.bin")
        with open(self.inp, "wb") as f:
            f.write(b"FAKE PAYLOAD")
        self.out = os.path.join(self.d, "out.wav")

    def run_tx(self, *extra):
        err, out = io.StringIO(), io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(out):
            rc = gale_tx.main(["--waveform", "110a", "--mode", "600S", "--in", self.inp, "--out", self.out, *extra])
        return rc, out.getvalue(), err.getvalue()

    def argv_error(self, *extra):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as e:
            gale_tx.main(["--waveform", "110a", "--mode", "600S", "--in", self.inp, "--out", self.out, *extra])
        self.assertFalse(os.path.exists(self.out))
        return e.exception.code

    def test_tx_world_is_retired(self):
        """#18 section 2: the station-wide transmit world retires; a send carries its own service."""
        self.assertEqual(self.argv_error("--service", "test-svc", "--tx-world", "test-svc"), 2)

    def test_service_written_and_tagged(self):
        rc, out, err = self.run_tx("--service", "test-svc")
        self.assertEqual(rc, 0, err)
        res = json.loads(out)
        self.assertEqual((res["service"], res["world"]), ("test-svc", "test-svc"))
        self.assertTrue(os.path.isfile(self.out))

    def test_world_is_read_as_service_for_one_release(self):
        rc, out, err = self.run_tx("--world", "test-svc")
        self.assertEqual(rc, 0, err)
        self.assertEqual(json.loads(out)["service"], "test-svc")

    def test_untagged_as_before(self):
        rc, out, err = self.run_tx()
        self.assertEqual(rc, 0, err)
        self.assertNotIn("world", json.loads(out))
        self.assertNotIn("service", json.loads(out))

    def test_not_a_service_name_refused_and_no_file(self):
        for bad in ("both", "Bad", "a b", "-x", "x" * 17):
            with self.subTest(bad=bad):
                rc, _, err = self.run_tx(f"--service={bad}")
                self.assertEqual(rc, 2)
                self.assertIn("--service: a service's name", err)
                self.assertFalse(os.path.exists(self.out))

if __name__ == "__main__":
    unittest.main()
