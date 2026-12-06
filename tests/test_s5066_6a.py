#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests for tests/s5066_6a.py, the offline harness of stage 8 exit test 3a (split pass)
(docs/s5066-6a-test.md). No radio: the captures here are simulated.

  cmake --build build --target s5066-node ale-link ale-rx
  M110_LAN=<modem build>/bin/m110_lan M110A_RX=<modem build>/bin/m110a_rx \\
      python3 -I tests/test_s5066_6a.py

  - Codec: the D_PDU deframer's CRCs against the Annex C worked example that
    tests/s5066_dts_test.cpp checks the C++ codec with, and the TTD-only comparison.
  - EndToEnd (real time, about 8 minutes): render the exchange, simulate the RSP2 capture of
    the keys, split it, and run the check:
      pass:  the pass mark is met (every burst decodes as rendered, both replays complete
             with every live burst as keyed);
      drop:  the same capture with station A's data burst missing from the air fails the
             bytes check on that burst, and on no other.
    The channel is the 6a radio path measured from a recorded 6a capture when
    $S5066_6A_CAPTURE names one (an 8 kHz RSP2 capture of the 6a channel holding 110A
    bursts), else band-limited white noise at 20 dB; either way with a 10 Hz frequency
    offset (the 6a tone landed 10 Hz high, docs/m8-dummy-load.md section 7, Run 2).
    $S5066_6A_QUICK=1 skips the replays (about 2 minutes).
Skipped, saying why, when a program is missing. Scratch goes under $TMPDIR, else <repo>/.tmp.
"""
import os
import shutil
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import s5066_6a as h  # noqa: E402


class Codec(unittest.TestCase):
    # Ed4 C.4.2.8 worked example (MX C-0147), as tests/s5066_dts_test.cpp:99-110 has it.
    HEADER = bytes.fromhex("f0000047056402")

    def test_crc16_worked_example(self):
        self.assertEqual(h.crc16(self.HEADER), 0x1E5F)

    def test_crc32_worked_example(self):
        self.assertEqual(h.crc32(self.HEADER), 0xF4178F95)

    def test_deframe_warning(self):
        data = b"\x00\x13" + bytes.fromhex("90ebf00000470564025f1e") + b"\x00" * 5
        frames, skipped = h.deframe(data)
        self.assertEqual([f["name"] for f in frames], ["WARNING"])
        self.assertEqual(frames[0]["offset"], 2)
        self.assertEqual(skipped, 7)

    def test_deframe_bad_header_crc(self):
        bad = bytearray.fromhex("90ebf00000470564025f1e")
        bad[4] ^= 0x01
        frames, _ = h.deframe(bytes(bad))
        self.assertEqual(frames, [])

    def test_ttd_only(self):
        # A DATA-ONLY D_PDU from a render, and the same with another TTD (S_PDU bytes 3-5
        # of the segment) and its segment CRC remade: TTD only. Another U_PDU byte: not.
        seg = bytes([0x00, 0x00, 0x33, 0xC0 | 7, 0x12, 0x34]) + b"DE AAM402"

        def dpdu(segment):
            # DATA-ONLY: type 0, EOW 0, EOT 20, m = 2 address bytes, h = 9 (4 + the type's
            # 3: C_PDU START and size, size, TX FSN + the 2 CRC bytes).
            m, hd = 2, 9
            body = bytes([0x00, 0x00, 20, (m << 5) | hd]) + bytes([0x01, 0x02])
            body += bytes([0x80 | (len(segment) >> 8), len(segment) & 0xFF, 0])
            crc = h.crc16(body)
            out = b"\x90\xeb" + body + bytes([crc & 0xFF, crc >> 8]) + segment
            c = h.crc32(segment)
            return out + bytes([c & 0xFF, (c >> 8) & 0xFF, (c >> 16) & 0xFF, c >> 24])

        want = dpdu(seg)
        frames, _ = h.deframe(want)
        self.assertEqual([f["name"] for f in frames], ["DATA-ONLY"])
        self.assertTrue(frames[0]["seg_ok"])
        other_ttd = bytearray(seg)
        other_ttd[3], other_ttd[4], other_ttd[5] = 0xC0 | 9, 0x55, 0x66
        self.assertTrue(h.ttd_only(want, dpdu(bytes(other_ttd))))
        other_data = bytearray(seg)
        other_data[8] ^= 0x01
        self.assertFalse(h.ttd_only(want, dpdu(bytes(other_data))))
        other_flags = bytearray(seg)
        other_flags[3] = 0x40 | 7  # the confirm flag, not the TTD
        self.assertFalse(h.ttd_only(want, dpdu(bytes(other_flags))))


class EndToEnd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for path in (h.NODE, h.ALE_LINK, h.ALE_RX, h.M110_LAN, h.M110A_RX):
            if not os.path.exists(path):
                raise unittest.SkipTest(f"{path} not found (see this file's docstring)")
        cls.run_dir = h.scratch("s5066-6a-test.")
        h.render(cls.run_dir)
        cap = os.environ.get("S5066_6A_CAPTURE")
        cls.model = dict(model="sixa", model_capture=cap) if cap else dict(model="awgn", snr=20.0)
        cls.model["foff"] = 10.0

    @classmethod
    def tearDownClass(cls):
        if hasattr(cls, "run_dir") and not os.environ.get("S5066_6A_KEEP"):
            shutil.rmtree(cls.run_dir, ignore_errors=True)

    def capture(self, name, **kw):
        out = os.path.join(self.run_dir, name)
        h.simulate(self.run_dir, out, **self.model, **kw)
        r = h.split(self.run_dir, [out])
        for k in r["keys"]:
            self.assertTrue(k["found"], k)
            self.assertEqual(k["by"], "id", k)
        return out

    def test_a_keys(self):
        man = h.load(self.run_dir)
        for k in man["keys"]:
            self.assertLessEqual(k["seconds"], h.KEY_MAX_S)
            self.assertLessEqual(k["peak_dbfs"], -9.5)  # the 6a level, well under the -6 dBFS cap
            self.assertTrue(k["text"].startswith("DE AAM402 "))
        ids = [o["id"] for k in man["keys"] for o in k["bursts"]]
        self.assertEqual(sorted(ids), sorted(b["id"] for b in man["bursts"]))
        self.assertEqual({k["pass"] for k in man["keys"] if k["station"] == "a"}, {1})
        self.assertEqual({k["pass"] for k in man["keys"] if k["station"] == "b"}, {2})

    def test_b_pass(self):
        self.capture("cap-pass.wav")
        v = h.check(self.run_dir, skip_replay=bool(os.environ.get("S5066_6A_QUICK")))
        h.print_verdict(v)
        self.assertTrue(v["bytes_ok"], v["bytes"])
        if not os.environ.get("S5066_6A_QUICK"):
            self.assertTrue(v["pass"])
            self.assertTrue(v["replay_b"]["updu_exact"])
            self.assertTrue(v["replay_a"]["confirm"])

    def test_c_drop(self):
        self.capture("cap-drop.wav", drop="A05")
        v = h.check(self.run_dir, skip_replay=True)
        bad = [r["id"] for r in v["bytes"] if not r["ok"]]
        self.assertEqual(bad, ["A05"])
        self.assertFalse(v["bytes_ok"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
