#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""tools/m110a_check.py decodes voice by the mode m110a_rx reports.

  python3 -I tests/test_m110a_check.py [-v]

No radio and no recordings. A stand-in m110a_rx (a shell script) prints one message per
mode in m110a_rx's own output format; the payloads are built here:
  1200H  the Harris 54-bit header, MELPe 1200 frames, a 108-bit trailer, LSB-first bytes
  600H, 2400V  any bytes: no decoder, and the output says so
  2400L  standard 110A: MELPe at 2400, 1200 and 600 bps, as before
The 1200H audio must be bit-identical to the reference coder's synthesis of the frames
that went in. Tests that need the coder (~/.local/lib/greybeard-ale/melpe-build/melpe,
a private tool on saga) are skipped where it is not installed.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

import numpy as np
from scipy.io import wavfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(HERE, "..", "tools")
sys.path.insert(0, TOOLS)
import m110a_check as mc  # noqa: E402

HAVE_MELPE = os.access(mc.MELPE, os.X_OK)


def header_bits():
    return np.frombuffer(mc.HARRIS_HEADER.encode(), dtype=np.uint8) - ord("0")


def harris_stream(frames, tail=5, seed=3):
    """frames (k, 81) 0/1 -> 1200H payload bytes: header, frames, trailer, `tail` fill
    bits to the byte (as the real streams end), LSB first."""
    rng = np.random.default_rng(seed)
    bits = np.concatenate([header_bits(), np.asarray(frames, dtype=np.uint8).ravel(),
                           rng.integers(0, 2, mc.HARRIS_TRAILER_BITS + tail, dtype=np.uint8)])
    bits = np.concatenate([bits, np.zeros(-len(bits) % 8, dtype=np.uint8)])
    return np.packbits(bits, bitorder="little").tobytes()


def coder_frames(bitfile):
    """The coder's -b 54 1200 bps file -> frames (k, 81)."""
    a = np.frombuffer(open(bitfile, "rb").read(), dtype=np.uint8).reshape(-1, mc.MELPE1200_BYTES)
    return np.unpackbits(a, axis=1, bitorder="little")[:, :mc.MELPE1200_BITS]


def speech(fs=8000, secs=2.0):
    n = int(secs * fs)
    ph = np.cumsum(np.linspace(100, 150, n) / fs)
    src = (np.diff(np.floor(ph), prepend=0) > 0).astype(float)
    y = np.convolve(src, np.exp(-np.arange(80) / 12.0) * np.cos(2 * np.pi * 700 * np.arange(80) / fs))
    return (y[:n] / np.abs(y).max() * 12000).astype("<i2")


class Harris1200Frames(unittest.TestCase):
    def test_round_trip(self):
        rng = np.random.default_rng(1)
        frames = rng.integers(0, 2, (9, mc.MELPE1200_BITS), dtype=np.uint8)
        for tail in (0, 5, 14):
            out = mc.harris1200_frames(harris_stream(frames, tail))
            self.assertEqual(len(out), 9 * mc.MELPE1200_BYTES)
            a = np.frombuffer(out, dtype=np.uint8).reshape(-1, mc.MELPE1200_BYTES)
            full = np.unpackbits(a, axis=1, bitorder="little")
            np.testing.assert_array_equal(full[:, :mc.MELPE1200_BITS], frames)
            self.assertFalse(full[:, mc.MELPE1200_BITS:].any(), "pad bits must be 0")

    def test_no_header(self):
        data = bytearray(harris_stream(np.zeros((4, mc.MELPE1200_BITS), dtype=np.uint8)))
        data[0] ^= 0x01
        self.assertIsNone(mc.harris1200_frames(bytes(data)))
        self.assertIsNone(mc.harris1200_frames(bytes(10)))


class VoiceByMode(unittest.TestCase):
    def test_no_decoder_modes(self):
        with tempfile.TemporaryDirectory() as d:
            for mode in ("600H", "2400V"):
                m = mc.voice_audio({"mode": mode, "hex": "be9559" * 40}, f"{d}/c.m1")
                self.assertIn(f"no decoder for {mode}", m["voice"])
                self.assertEqual(m["melpe_audio"], [])
            self.assertEqual(os.listdir(d), [])

    @unittest.skipUnless(HAVE_MELPE, "MELPe reference coder not installed")
    def test_1200h_matches_coder(self):
        with tempfile.TemporaryDirectory() as d:
            speech().tofile(f"{d}/in.raw")
            subprocess.run([mc.MELPE, "-q", "-r", "1200", "-m", "A", "-i", f"{d}/in.raw", "-o", f"{d}/v.bit"],
                           check=True, capture_output=True)
            subprocess.run([mc.MELPE, "-q", "-r", "1200", "-m", "S", "-i", f"{d}/v.bit", "-o", f"{d}/ref.raw"],
                           check=True, capture_output=True)
            frames = coder_frames(f"{d}/v.bit")
            m = mc.voice_audio({"mode": "1200H", "hex": harris_stream(frames).hex()}, f"{d}/c.m1")
            self.assertEqual(m["melpe_audio"], ["c.m1.melpe1200.wav"])
            self.assertIn(f"{len(frames)} frames", m["voice"])
            sr, got = wavfile.read(f"{d}/c.m1.melpe1200.wav")
            self.assertEqual(sr, 8000)
            np.testing.assert_array_equal(got, np.fromfile(f"{d}/ref.raw", dtype="<i2"))

    @unittest.skipUnless(HAVE_MELPE, "MELPe reference coder not installed")
    def test_1200h_without_header(self):
        with tempfile.TemporaryDirectory() as d:
            m = mc.voice_audio({"mode": "1200H", "hex": "00" * 400}, f"{d}/c.m1")
            self.assertIn("without the Harris header", m["voice"])
            self.assertEqual(m["melpe_audio"], [])

    @unittest.skipUnless(HAVE_MELPE, "MELPe reference coder not installed")
    def test_standard_mode_all_rates(self):
        with tempfile.TemporaryDirectory() as d:
            rng = np.random.default_rng(2)
            m = mc.voice_audio({"mode": "2400L", "hex": rng.bytes(7 * 40).hex()}, f"{d}/c.m1")
            self.assertEqual(m["melpe_audio"], [f"c.m1.melpe{r}.wav" for r in (2400, 1200, 600)])


RX_SCRIPT = """#!/bin/sh
cat <<'OUT'
msg=1 start_s=0.344 end_s=8.278 mode=1200H preamble_hits=3 success=1 quality_db=16.4 eom=1 bytes={n1} snr_db=10.2 d1=5 d2=6 err=""
  text="harris"
  hex={h1}
msg=2 start_s=9.000 end_s=12.000 mode=600H preamble_hits=3 success=1 quality_db=16.4 eom=1 bytes={n2} snr_db=10.2 d1=5 d2=7 err=""
  text="harris600"
  hex={h2}
m110a_rx: 2 preamble(s) found, 2 decoded with success
OUT
"""


class CommandLine(unittest.TestCase):
    """The command's output keeps its form: one line per decoded
    message, starting with two spaces; CAPTURE.m110a.json keeps its keys (tests/chain_test.py)."""

    def test_output(self):
        rng = np.random.default_rng(4)
        h1 = harris_stream(rng.integers(0, 2, (6, mc.MELPE1200_BITS), dtype=np.uint8))
        h2 = rng.bytes(60)
        with tempfile.TemporaryDirectory() as d:
            rx = f"{d}/m110a_rx"
            with open(rx, "w") as f:
                f.write(RX_SCRIPT.format(n1=len(h1), h1=h1.hex(), n2=len(h2), h2=h2.hex()))
            os.chmod(rx, 0o755)
            wavfile.write(f"{d}/cap.wav", 8000, np.zeros(8000 * 2, dtype="<i2"))
            p = subprocess.run([sys.executable, "-I", os.path.join(TOOLS, "m110a_check.py"), "--rx", rx,
                                f"{d}/cap.wav"], capture_output=True, text=True, timeout=300)
            self.assertEqual(p.returncode, 0, p.stderr)
            lines = p.stdout.splitlines()
            self.assertEqual(lines[0], "cap.wav: 2 preamble(s), 2 decoded")
            found = [l for l in lines if l.startswith("  ")]
            self.assertEqual(len(found), 2)
            self.assertTrue(found[0].startswith(f"  1200H {len(h1)} bytes: harris"))
            self.assertTrue(found[1].startswith(f"  600H {len(h2)} bytes: harris600 [no decoder for 600H"))
            res = json.load(open(f"{d}/cap.m110a.json"))
            self.assertEqual((res["preambles"], res["decoded"]), (2, 2))
            m1, m2 = res["messages"]
            self.assertEqual(bytes.fromhex(m1["hex"]), h1)
            self.assertEqual((m1["mode"], m1["success"], m1["eom"]), ("1200H", 1, 1))
            if HAVE_MELPE:
                self.assertEqual(m1["melpe_audio"], ["cap.m1.melpe1200.wav"])
                self.assertTrue(os.path.exists(f"{d}/cap.m1.melpe1200.wav"))
                self.assertEqual(m2["melpe_audio"], [])
                self.assertIn("no decoder for 600H", m2["voice"])


class NoCoder(unittest.TestCase):
    """Where the MELPe coder is absent (munin: it is never shipped) the bits and the mode
    stand, and every decoded message says its voice was not decoded."""

    def test_no_coder(self):
        h1 = harris_stream(np.zeros((3, mc.MELPE1200_BITS), dtype=np.uint8))
        h2 = bytes(60)
        saved, mc.MELPE = mc.MELPE, "/nonexistent/melpe"
        try:
            with tempfile.TemporaryDirectory() as d:
                rx = f"{d}/m110a_rx"
                with open(rx, "w") as f:
                    f.write(RX_SCRIPT.format(n1=len(h1), h1=h1.hex(), n2=len(h2), h2=h2.hex()))
                os.chmod(rx, 0o755)
                wavfile.write(f"{d}/cap.wav", 8000, np.zeros(8000 * 2, dtype="<i2"))
                res = mc.check(rx, f"{d}/cap.wav")
                self.assertFalse(res["melpe"])
                m1, m2 = res["messages"]
                self.assertEqual(bytes.fromhex(m1["hex"]), h1)
                self.assertEqual((m1["voice"], m1["melpe_audio"]), (mc.NO_CODER, []))
                self.assertIn("no decoder for 600H", m2["voice"])
                self.assertEqual(sorted(os.listdir(d)), ["cap.m110a.json", "cap.wav", "m110a_rx"])
        finally:
            mc.MELPE = saved


if __name__ == "__main__":
    unittest.main()
