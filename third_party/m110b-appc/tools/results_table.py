#!/usr/bin/env python3
"""Markdown tables (exact / clean per 1000) from appc_sim point lines."""
import json, sys
P = [json.loads(l) for l in open(sys.argv[1]) if l.startswith('{"mode"')]
d = {(p['mode'], p['channel'], p['snr_db']): p for p in P}
snrs = sorted({p['snr_db'] for p in P})
modes = sorted({p['mode'] for p in P}, key=lambda m: (int(m.rstrip('SLUVM')), m))
tr = sum(p['trials'] for p in P)
print(f"Trials {tr}; exact {sum(p['exact'] for p in P)}; clean {sum(p['clean'] for p in P)}; "
      f"wrong passes {sum(p['wrong_pass'] for p in P)} ({1000.0*sum(p['wrong_pass'] for p in P)/tr:.2f} per 1000 trials). "
      f"Seeds {P[0]['seeds']}.\n")
for ch in ['awgn', 'good', 'moderate', 'poor']:
    if not any(k[1] == ch for k in d): continue
    print(f"**{ch}** (exact / clean per 1000; SNR in dB)\n")
    print("| mode | " + " | ".join(str(s) for s in snrs) + " |")
    print("|---|" + "---|" * len(snrs))
    for m in modes:
        cells = []
        for s in snrs:
            p = d.get((m, ch, s))
            if not p: cells.append("-"); continue
            t = p['trials']
            c = f"{round(1000*p['exact']/t)} / {round(1000*p['clean']/t)}"
            if p['wrong_pass']: c += f" ({p['wrong_pass']} wrong)"
            cells.append(c)
        print(f"| {m} | " + " | ".join(cells) + " |")
    print()
