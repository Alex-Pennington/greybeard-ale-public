#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Make "joined late" test vectors: ale-core vectors cut so they start mid-call.

A scanning receiver often arrives in the middle of a transmission. Each output WAV
starts a little before word K of its source (word boundaries from the clean decode),
so the first whole words heard are DATA / REP / CMD, not an address word.

usage: make_join_vectors.py VECTORS_DIR OUT_DIR
Writes OUT_DIR/join_<name>_w<K>.wav and OUT_DIR/expected.txt (name, words expected).
"""
import json
import sys
import wave
from pathlib import Path

WORD = 3136
# (source vector, first word kept, samples before that word's start)
CUTS = [("call_amd", 8, 1500), ("call_amd", 10, 700), ("call_amd", 12, 2000),
        ("call_lqa", 6, 900), ("link_terminate", 3, 1200), ("handshake", 7, 400)]


def main():
    vdir, out = Path(sys.argv[1]), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    seqs = {l.split()[0]: l.split()[1:] for l in (vdir / "tx_sequences.txt").read_text().splitlines() if l.strip()}
    man = {v["name"]: v for v in json.loads((vdir / "manifest.json").read_text())["vectors"]}
    lines = []
    for name, k, pre in CUTS:
        words = [w for s in man[name]["words"] for w in seqs[s]]
        with wave.open(str(vdir / f"{name}.wav")) as w:
            frames = w.readframes(w.getnframes())
        # In the clean vectors the first word ends at sample 7232 (ale-rx), so word i
        # starts at 7232 - WORD + i * WORD while one transmission runs on.
        start = max(0, 7232 - WORD + k * WORD - pre)
        o = out / f"join_{name}_w{k}.wav"
        with wave.open(str(o), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(8000)
            w.writeframes(frames[2 * start:])
        lines.append(f"{o.stem} " + " ".join(words[k:]))
    (out / "expected.txt").write_text("\n".join(lines) + "\n")
    print(f"{len(CUTS)} vectors in {out}")


if __name__ == "__main__":
    main()
