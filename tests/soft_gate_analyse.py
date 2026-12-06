#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Distributions behind the soft quality gate, from soft_gate_stats output.

  soft_gate_analyse.py [--share S] [--gap G] [--capture C] [--max-fec F]
                       TRUE_STATS... [--false FALSE_STATS...]

Per candidate: share = max over the two Golay halves of dist / total, gap = min over
the halves of runner - dist, capture = least over the three bit-copy regions of the
chosen word's tone power over the strongest tone's (SoftQuality::capture), flips =
hard bits changed (both halves).

TRUE_STATS files come from signal WAVs with a truth file. Per sent word its true
point is its T candidate with the largest margin to the gate (the one most likely
to pass). Their N candidates (another word decoded within a symbol of a sent word)
and F candidates (anywhere else) are false; FALSE_STATS files (noise alone,
carriers) add every candidate in them to F. "pass" counts candidates inside the gate
(and within --max-fec flips when given).
"""
import argparse
import sys
from collections import Counter
from pathlib import Path


def metrics(f):
    dA, rA, tA, dB, rB, tB = (float(f[i]) for i in (7, 8, 9, 11, 12, 13))
    share = max(dA / tA if tA else 1, dB / tB if tB else 1)
    gap = min(rA - dA, rB - dB)
    flips = int(f[10]) + int(f[14])
    capture = float(f[18]) if len(f) > 18 else 0.0
    return share, gap, capture, flips, int(f[4])


def quant(xs, qs):
    xs = sorted(xs)
    return [xs[min(len(xs) - 1, int(q * len(xs)))] if xs else float("nan") for q in qs]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--share", type=float, default=0.10)
    ap.add_argument("--gap", type=float, default=4.0)
    ap.add_argument("--capture", type=float, default=0.0)
    ap.add_argument("--max-fec", type=int, default=99)
    ap.add_argument("--truth-dir", default="",
                    help="truth files NAME.truth for TRUE_STATS NAME.stats: candidates of "
                         "a word sent in that file are left out of the false populations, "
                         "as tests/snr_sweep.py counts them")
    ap.add_argument("true_files", nargs="*")
    ap.add_argument("--false", nargs="*", default=[], dest="false_files")
    a = ap.parse_args()

    def margin(m):   # > 1 inside the gate on every term
        return min(a.share / max(m[0], 1e-9), m[1] / a.gap if a.gap > 0 else 1e9,
                   m[2] / a.capture if a.capture > 0 else 1e9)

    def passes(m):
        return m[0] <= a.share and m[1] >= a.gap and m[2] >= a.capture and m[3] <= a.max_fec

    best = {}
    near, false = [], []
    for fn in a.true_files:
        trows = []
        sent = set()
        if a.truth_dir:
            truth = Path(a.truth_dir) / (Path(fn).stem + ".truth")
            sent = {l.split()[1] for l in truth.read_text().splitlines() if l.strip()}
        for line in open(fn):
            f = line.split()
            m = metrics(f)
            if f[0] == "T":
                trows.append((int(f[2]), m))
            elif f[3] in sent:
                continue   # a word sent in this file, decoded off its end: not false
            elif f[0] == "N":
                near.append(m)
            else:
                false.append(m)
        # T candidates of one sent word lie within a symbol of its end; words are a
        # word length (3136 samples) apart, so a jump over 1000 starts the next word.
        trows.sort()
        slot, last = 0, None
        for e, m in trows:
            if last is not None and e - last > 1000:
                slot += 1
            last = e
            key = (fn, slot)
            if key not in best or (passes(m), margin(m)) > (passes(best[key]), margin(best[key])):
                best[key] = m
    for fn in a.false_files:
        for line in open(fn):
            false.append(metrics(line.split()))

    qs = [0.0, 0.01, 0.05, 0.10, 0.25, 0.5, 0.75, 0.9, 0.95, 0.99, 1.0]
    print("quantile", " ".join(f"{q:>7g}" for q in qs))
    for name, pop in (("true", list(best.values())), ("near", near), ("false", false)):
        if not pop:
            continue
        print(f"{name} n={len(pop)}")
        for i, lab in ((0, "share"), (1, "gap"), (2, "capture"), (3, "flips"), (4, "votes")):
            print(f"  {lab:8s}", " ".join(f"{x:7.3f}" for x in quant([p[i] for p in pop], qs)))
        passed = [p for p in pop if passes(p)]
        print(f"  pass: {len(passed)}/{len(pop)} ({100 * len(passed) / len(pop):.3f} %)"
              f"  flips of passed: {sorted(Counter(p[3] for p in passed).items())}")
    if false or near:
        edge = sorted(false + near, key=margin, reverse=True)[:8]
        print("false/near candidates nearest the gate (share, gap, capture, flips, votes, margin):")
        for p in edge:
            print(f"  {p[0]:.4f} {p[1]:7.2f} {p[2]:6.3f} {p[3]:3d} {p[4]:3d}  {margin(p):.3f}")


if __name__ == "__main__":
    sys.exit(main())
