#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Score ale-rx (and optionally ale-core's ale_dump) on ale-core's test vectors.

For each vector the transmitted words come from manifest.json + tx_sequences.txt.
  found  = transmitted words decoded, in order (longest common subsequence)
  false  = decoded words that were never transmitted in that vector
  jitter = ale-rx only: worst distance, in samples, of a word from the grid set
           by the word before it (back-to-back words only)

ale_dump is scored on its "WORD BEST" trace lines (-w), i.e. before its own
call/sounding state machine, so its false count is not comparable to ale-rx's.

usage: score_vectors.py ALE_RX VECTORS_DIR [ALE_DUMP]
"""
import json
import re
import subprocess
import sys
from pathlib import Path


def lcs(a, b):
    prev = [0] * (len(b) + 1)
    for x in a:
        cur = [0]
        for j, y in enumerate(b):
            cur.append(prev[j] + 1 if x == y else max(prev[j + 1], cur[j]))
        prev = cur
    return prev[-1]


WORD = 3136  # samples per ALE word


def ale_rx_words(binary, wav):
    out = subprocess.run([binary, str(wav)], capture_output=True, text=True, check=True).stdout
    return [json.loads(line) for line in out.splitlines() if line.strip()]


def jitter(samples):
    """Largest distance, in samples, of a word from the grid set by the word
    before it. Only back-to-back words (within half a word of one word apart) count."""
    worst = 0
    for a, b in zip(samples, samples[1:]):
        gap = b - a
        if abs(gap - WORD) < WORD // 2:
            worst = max(worst, abs(gap - WORD))
    return worst


WORD_BEST = re.compile(r"w=([0-9a-f]{6}) .*// WORD BEST")


def ale_dump_words(binary, wav):
    out = subprocess.run([binary, "-w", str(wav)], capture_output=True, text=True, check=True).stdout
    return [m.group(1) for m in map(WORD_BEST.search, out.splitlines()) if m]


def main():
    if len(sys.argv) not in (3, 4):
        sys.exit(__doc__)
    ale_rx, vdir = sys.argv[1], Path(sys.argv[2])
    ale_dump = sys.argv[3] if len(sys.argv) == 4 else None

    seqs = {}
    for line in (vdir / "tx_sequences.txt").read_text().splitlines():
        parts = line.split()
        if parts:
            seqs[parts[0]] = parts[1:]
    manifest = json.loads((vdir / "manifest.json").read_text())

    cols = ["ale-rx"] + (["ale-core"] if ale_dump else [])
    print(f"{'vector':30s} {'sent':>4s}  " + "  ".join(f"{c + ' found/false':>20s}" for c in cols)
          + f"  {'ale-rx jitter':>13s}")
    totals = {c: [0, 0] for c in cols}
    sent_total = 0
    worst_jitter = 0
    for v in manifest["vectors"]:
        name = v["name"]
        expected = [w for s in v["words"] for w in seqs[s]]
        sent_total += len(expected)
        row = f"{name:30s} {len(expected):4d}  "
        jit = 0
        for c in cols:
            if c == "ale-rx":
                recs = ale_rx_words(ale_rx, vdir / f"{name}.wav")
                got = [r["word"] for r in recs]
                jit = jitter([r["sample"] for r in recs])
                worst_jitter = max(worst_jitter, jit)
            else:
                got = ale_dump_words(ale_dump, vdir / f"{name}.wav")
            found = lcs(expected, got)
            false = sum(1 for w in got if w not in expected)
            totals[c][0] += found
            totals[c][1] += false
            row += f"{f'{found}/{false}':>20s}  "
        print(row + f"{jit:13d}")
    print(f"{'TOTAL':30s} {sent_total:4d}  "
          + "  ".join(f"{f'{t[0]}/{t[1]}':>20s}" for t in totals.values()))
    for c, (found, false) in totals.items():
        print(f"{c}: {found}/{sent_total} words found ({100 * found / sent_total:.1f}%), {false} false")
    print(f"ale-rx worst jitter: {worst_jitter} samples ({worst_jitter / 8:.1f} ms) off the word grid")


if __name__ == "__main__":
    main()
