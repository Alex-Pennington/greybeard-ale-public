#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Regression test: no clean word lost in the scanner replay, at any file length or offset.

The handshake vector (22 words, three transmissions) is placed in made wideband I/Q and
replayed through ale-scan; every case must decode all 22 words. Before the fix, 2 of 8
cases lost the first word of a reply (offset +600 kHz with a 15 s file, and 0 kHz with a
15 s file). File length and offset only change the noise: make_iq.py draws I and Q noise
from one stream of n samples.

Cause: the silence gate releases the grid between transmissions. A decode window
straddling the gap noise and the first 5.5 symbols of the reply's TO word passed as a TIS
word with 6 Golay corrections and 35 of 48 votes, and cold-locked the grid. ale-rx drops
that word (over --max-fec), but the true TO word (no corrections, 48 votes) fell 352
samples after the anchor, inside the min-spacing gate, and was lost. Fixed in
third_party/openALE word_grid_tracker: a clean decode takes over a grid cold-locked by a
corrected word. Test-only frequencies.

  replay_lost_word.py [ALE_SCAN] [VECTORS_DIR]
Prints the word count for each case; exit 1 if any case loses a word.
(Built ale-scan, numpy and scipy needed; about a minute.)
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CASES = [(600, 14), (600, 15), (600, 16), (-600, 15), (0, 15), (300, 15), (450, 15), (750, 15)]


def main():
    scan = sys.argv[1] if len(sys.argv) > 1 else str(ROOT / "build" / "ale-scan")
    vdir = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "sources" / "external" / "wave-owl__ale-core" / "vectors"
    if not vdir.exists() and not (ROOT / "sources").exists():  # the public tree has no sources/
        print("replay_lost_word: NOT RUN: sources/ not present (the wave-owl vectors are under it)")
        return 2
    lost = 0
    with tempfile.TemporaryDirectory() as d:
        iq, plan = os.path.join(d, "x.cs16"), os.path.join(d, "x.plan")
        for off, secs in CASES:
            dial = 5000 + off
            subprocess.run([sys.executable, "-I", str(ROOT / "tests" / "make_iq.py"), iq, "--rate", "2000000",
                            "--center-khz", "5000", "--secs", str(secs), f"{vdir / 'handshake.wav'}:{dial}"],
                           capture_output=True, text=True, check=True)
            Path(plan).write_text(f"rate 2000000\ndwell 14\nwindow 5000000 {dial * 1000}\n")
            out = subprocess.run([scan, "--plan", plan, "--replay", f"5000000={iq}", "--cycles", "1", "--offsets", "0"],
                                 capture_output=True, text=True)
            os.remove(iq)
            rows = [json.loads(l) for l in out.stdout.splitlines() if l.strip().startswith("{")]
            t = [r["unix"] - 1700000000 for r in rows]
            gaps = [f"{a:.2f}->{b:.2f}" for a, b in zip(t, t[1:]) if b - a > 0.6]
            print(f"offset {off:+5d} kHz, file {secs} s: {len(rows)} of 22 words; gaps over 0.6 s: {gaps}")
            lost += len(rows) != 22
    return 1 if lost else 0


if __name__ == "__main__":
    sys.exit(main())
