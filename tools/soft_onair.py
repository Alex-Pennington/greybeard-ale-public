#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare hard and soft Golay decoding on real captures, word by word.

  soft_onair.py --rx build/ale-rx [--max-fec 12] [--detail OUT.jsonl] WAV...

Runs each WAV through `ale-rx` (hard, the default) and `ale-rx --soft --max-fec N`.
A soft word matches a hard word when both carry the same 24-bit word within 0.2 s.
Prints one row per capture, numbered 1..N in the order given (never the file name, which
carries a CUI frequency): words hard, words soft, soft only, hard only.

--detail writes every unmatched word, with its capture number, mode, time and fields, as
JSON lines for judging. That file carries decoded addresses: keep it under local/.
"""
import argparse
import json
import subprocess
import sys

MATCH_S = 0.2


def decode(rx, wav, soft, max_fec):
    cmd = [rx] + (["--soft", "--max-fec", str(max_fec)] if soft else []) + [wav]
    r = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return [json.loads(l) for l in r.stdout.splitlines() if l.strip()]


def unmatched(a, b):
    """Words of a with no word of b carrying the same value within MATCH_S."""
    used = set()
    out = []
    for w in a:
        hit = None
        for j, v in enumerate(b):
            if j not in used and v["word"] == w["word"] and abs(v["t"] - w["t"]) <= MATCH_S:
                hit = j
                break
        if hit is None:
            out.append(w)
        else:
            used.add(hit)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rx", required=True)
    ap.add_argument("--max-fec", type=int, default=12)
    ap.add_argument("--detail")
    ap.add_argument("wavs", nargs="+")
    a = ap.parse_args()
    det = open(a.detail, "w") if a.detail else None
    tot = [0, 0, 0, 0]
    print("| capture | hard | soft | soft only | hard only |")
    print("|---:|---:|---:|---:|---:|")
    for i, wav in enumerate(a.wavs, 1):
        hard = decode(a.rx, wav, False, a.max_fec)
        soft = decode(a.rx, wav, True, a.max_fec)
        so, ho = unmatched(soft, hard), unmatched(hard, soft)
        row = [len(hard), len(soft), len(so), len(ho)]
        tot = [x + y for x, y in zip(tot, row)]
        print(f"| {i} | " + " | ".join(map(str, row)) + " |")
        if det:
            for mode, ws in (("hard", hard), ("soft", soft)):
                for w in ws:
                    tag = ("soft-only" if w in so else "both") if mode == "soft" else \
                          ("hard-only" if w in ho else "both")
                    det.write(json.dumps({"capture": i, "file": wav, "mode": mode, "tag": tag, **w}) + "\n")
    print("| **total** | " + " | ".join(f"**{x}**" for x in tot) + " |")
    return 0


if __name__ == "__main__":
    sys.exit(main())
