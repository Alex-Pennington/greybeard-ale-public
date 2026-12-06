#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""tools/modem_verdict.py --pending: the captures with no verdict, in DIR and in DIR/jobs
(verdict jobs on the overflow engine), leaving those the engine has queued itself
(.STEM.pending beside them: it runs them).

  python3 -I tests/test_modem_verdict_pending.py
"""
import importlib.util
import os
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
TMP = os.environ.get("TMPDIR") or os.path.join(REPO, ".tmp")
spec = importlib.util.spec_from_file_location("modem_verdict", os.path.join(REPO, "tools", "modem_verdict.py"))
mv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mv)


class Pending(unittest.TestCase):
    def test_dir_and_jobs_not_the_queued(self):
        os.makedirs(TMP, exist_ok=True)
        d = tempfile.mkdtemp(prefix="mv_pending.", dir=TMP)
        os.makedirs(os.path.join(d, "jobs"))
        def cap(sub, stem, verdict=False):
            for ext in (".wav", ".json") + ((".modems.json",) if verdict else ()):
                open(os.path.join(d, sub, stem + ext), "w").close()
        cap("", "20231114T221401Z_5010.0kHz")
        cap("", "20231114T221415Z_5010.0kHz", verdict=True)
        cap("", "20231114T221429Z_5010.0kHz")
        open(os.path.join(d, ".20231114T221429Z_5010.0kHz.pending"), "w").close()
        cap("jobs", "20231114T221443Z_5010.0kHz")
        got = sorted(p.name for p in mv.pending(d, 48))
        self.assertEqual(got, ["20231114T221401Z_5010.0kHz.wav", "20231114T221443Z_5010.0kHz.wav"])
        # --marked (no engine with a hook runs here): the marked one too, and its mark is
        # cleared once its verdict is written.
        got = sorted(p.name for p in mv.pending(d, 48, True))
        self.assertEqual(got, ["20231114T221401Z_5010.0kHz.wav", "20231114T221429Z_5010.0kHz.wav",
                               "20231114T221443Z_5010.0kHz.wav"])
        from unittest import mock
        mark = os.path.join(d, ".20231114T221429Z_5010.0kHz.pending")
        v = {"verdicts": [], "offset_hz": 0, "offset_source": "x", "elapsed_s": 0}
        with mock.patch.object(mv, "verdict", return_value=v), \
                mock.patch("sys.argv", ["modem_verdict.py", "--pending", d, "--marked"]):
            self.assertEqual(mv.main(), 0)
        self.assertFalse(os.path.exists(mark))


class Payloads(unittest.TestCase):
    """write_payloads: what the core is given from a scanner capture's listing."""

    def test_5066_d_pdus_are_withheld_from_the_core(self):
        """Choice 6b, 2026-12-02: the scanner's listing gave the core a link's own 5066 bursts a minute after the air
        (an ACK and a DATA it could not check), and each restarted the core's send gap. A payload that starts with
        the D_PDU sync is kept beside the capture and never listed; a message the core sends is listed as before."""
        from pathlib import Path
        os.makedirs(TMP, exist_ok=True)
        d = Path(tempfile.mkdtemp(prefix="mv_payloads.", dir=TMP))
        wav = d / "20231114T221401Z.wav"
        ack = b"\x90\xeb\x30\x00" + bytes(21)          # an ACK-ONLY's head, as heard
        data = b"\x90\xeb\x00\x00" + os.urandom(176)   # a DATA burst the content check could not verify
        msg = b"\x01PNA1 MSG 1 A B R 4 0000 00000000\nTEST\x04"
        vs = [{"waveform": "110A", "result": "real", "_payload": (ack, "user data", None)},
              {"waveform": "110A", "result": "UNVERIFIED", "_payload": (data, "user data", None)},
              {"waveform": "110A", "result": "real", "_payload": (msg, "user data", None)}]
        mv.write_payloads(wav, vs)
        for v, b in zip(vs[:2], (ack, data)):
            self.assertNotIn("payload_file", v)
            self.assertNotIn("sha256", v)
            self.assertEqual(v["withheld"], {"payload_bytes": len(b), "why": mv.DPDU_WHY})
        self.assertEqual((d / "20231114T221401Z.m110a.1.bin").read_bytes(), ack, "kept beside the capture")
        self.assertEqual(vs[2]["payload_file"], "20231114T221401Z.m110a.3.bin", "the core's own frame is listed")
        self.assertNotIn("withheld", vs[2])


if __name__ == "__main__":
    unittest.main()
