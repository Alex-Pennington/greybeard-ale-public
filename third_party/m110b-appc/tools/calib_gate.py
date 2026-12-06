#!/usr/bin/env python3
"""Pick per-rate clean-flag thresholds from appc_sim --records output.
A record passes when eom and min_snr >= S and max_soft <= T. For each rate we keep the
pair (S, T) with zero wrong passes on the tuning set and the most exact passes."""
import json, sys, collections
recs = [json.loads(l) for l in open(sys.argv[1]) if l.startswith('{"rec"')]
by = collections.defaultdict(list)
for r in recs:
    by[r["mode"].rstrip("SLUV")].append(r)  # rate only
S_grid = [x * 0.5 for x in range(0, 61)]
T_grid = [0.0, 1e-5, 3e-5, 1e-4, 3e-4, 1e-3, 2e-3, 3e-3, 5e-3, 1e-2, 2e-2]
out = {}
for rate, rs in sorted(by.items(), key=lambda kv: int(kv[0])):
    ex = sum(r["exact"] for r in rs)
    best = None
    for S in S_grid:
        for T in T_grid:
            ok = bad = 0
            for r in rs:
                if r["eom"] and r["min_snr"] >= S and r["max_soft"] <= T:
                    if r["exact"]: ok += 1
                    else: bad += 1
            if bad == 0 and (best is None or ok > best[0] or (ok == best[0] and (S, -T) > (best[1], -best[2]))):
                best = (ok, S, T)
    # loosen T within the winning S to the largest value still at zero wrong passes? keep as found,
    # but prefer margin: report next stricter neighbours too
    wrong_now = sum(1 for r in rs if r["clean"] and not r["exact"])
    out[rate] = dict(n=len(rs), exact=ex, gate_ok=best[0], min_snr=best[1], max_soft=best[2], wrong_with_old_gate=wrong_now)
    print(rate, out[rate])
json.dump(out, open(sys.argv[2], "w"), indent=1) if len(sys.argv) > 2 else None
