#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Score ale-rx on the joined-late vectors from make_join_vectors.py.

usage: score_join.py ALE_RX JOIN_DIR
For handshake-type sources only the first transmission's tail is a straight run, so
'found' counts expected words decoded in order (LCS) and 'false' counts words never sent.
"""
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from score_vectors import lcs  # noqa: E402


def main():
    rx, d = sys.argv[1], Path(sys.argv[2])
    tot_f = tot_x = tot_n = 0
    for line in (d / "expected.txt").read_text().splitlines():
        name, *exp = line.split()
        out = subprocess.run([rx, str(d / f"{name}.wav")], capture_output=True, text=True, check=True).stdout
        got = [json.loads(l)["word"] for l in out.splitlines() if l.strip()]
        f = lcs(exp, got)
        x = sum(1 for g in got if g not in exp)
        tot_f, tot_x, tot_n = tot_f + f, tot_x + x, tot_n + len(exp)
        print(f"{name:32s} sent {len(exp):3d}  found {f:3d}  false {x}")
    print(f"TOTAL found {tot_f}/{tot_n}, false {tot_x}")


if __name__ == "__main__":
    main()
