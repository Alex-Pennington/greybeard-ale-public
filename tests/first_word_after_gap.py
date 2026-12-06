#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Does the first word of a new transmission get lost, depending on sample timing?

Found 2026-11-22 through the scanner replay: on clean signals, the first word after a
gap between transmissions (the opening TO of a reply in a handshake) was lost in some
runs and not in others, with only the file length or channel offset changed, which
moves the audio by a fraction of a symbol. This test removes the scanner: it delays a
clean vector by 0..SYMBOL-1 samples (one symbol is 64 samples at 8 kHz) and counts the
words ale-rx finds at each delay.

  first_word_after_gap.py ALE_RX VECTORS_DIR [VECTOR ...]     (default: handshake)
Prints, per vector, the delays that lose words and which words. Exit 1 if any are lost.

Result 2026-11-22: 0 of 64 delays lose a word on handshake, call_amd, call_lqa and
link_terminate. Whole-sample timing in the decoder alone does not cause the loss; the
case that does reproduce it is tests/replay_lost_word.py (through the scanner).
"""
import json
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from score_vectors import lcs  # noqa: E402


def main():
    rx, vdir = sys.argv[1], Path(sys.argv[2])
    names = sys.argv[3:] or ["handshake"]
    seqs = {}
    for line in (vdir / "tx_sequences.txt").read_text().splitlines():
        p = line.split()
        if p:
            seqs[p[0]] = p[1:]
    man = {v["name"]: v for v in json.loads((vdir / "manifest.json").read_text())["vectors"]}
    bad = 0
    with tempfile.TemporaryDirectory() as d:
        for name in names:
            exp = [w for s in man[name]["words"] for w in seqs[s]]
            w = wave.open(str(vdir / f"{name}.wav"))
            pcm = w.readframes(w.getnframes())
            lost = {}
            for k in range(64):
                p = Path(d) / "x.wav"
                with wave.open(str(p), "wb") as o:
                    o.setnchannels(1)
                    o.setsampwidth(2)
                    o.setframerate(8000)
                    o.writeframes(b"\0\0" * k + pcm)
                out = subprocess.run([rx, str(p)], capture_output=True, text=True, check=True).stdout
                got = [json.loads(l)["word"] for l in out.splitlines() if l.strip()]
                if lcs(exp, got) != len(exp):
                    miss, j = [], 0
                    for i, e in enumerate(exp):
                        t = j
                        while t < len(got) and got[t] != e:
                            t += 1
                        if t < len(got):
                            j = t + 1
                        else:
                            miss.append(i + 1)
                    lost[k] = miss
            print(f"{name}: {len(exp)} words; delays that lose words: {len(lost)} of 64"
                  + ("" if not lost else " -> " + ", ".join(f"{k}: word {m}" for k, m in sorted(lost.items()))))
            bad += len(lost)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
