"""Summarize saved JSON only. Run in round3 with python3 -B tables.py."""
import collections
import glob
import json
from jobs import jobs


def load(prefix):
    return [json.loads(line) for path in sorted(glob.glob(prefix + '*.jsonl'))
            for line in open(path)]


def row(*values):
    print('|' + '|'.join(map(str, values)) + '|')


def header(names):
    if names.startswith("Long"): print()
    row(*names.split('|'))
    row(*(['---'] * (names.count('|') + 1)))


def verdict(ok):
    return 'MEETS' if ok else 'FAILS'


def passes(out):
    return out[0] == len(out[1]) and all(x[3] for x in out[1])


streams = load('stream')
bursts = load('bursts')
expected = collections.Counter(j + ('poor', 'long', 0)[len(j)-4:] for j in jobs())
actual = collections.Counter(tuple(r[k] for k in ('group','w','s','sec','ch','il','offset'))
                             for r in bursts)
assert actual == expected, (expected - actual, actual - expected)
assert collections.Counter((r['s'], r['gap']) for r in streams) == collections.Counter(
    (s, gap) for s in [*range(6101, 6325), *range(7501, 7509)]
    for gap in ([-1, .2, .6, 2] if s < 7000 else [.1, .2, .3, .4]))
sweep = load("d65")
assert sorted(r["s"] for r in sweep if r["snr"] == 24) == list(range(7601,7607))
bursts += sweep
groups = collections.defaultdict(list)
for r in bursts:
    groups[r['group'], r['w'], r['il'], r['ch'], r['snr'], r['offset']].append(r)
header('Run|WID|IL|Channel|dB|Seeds|min|Bits|Errors|BER|Early|Result')
for (group, w, il, ch, snr, offset), rows in sorted(groups.items()):
    seeds = sorted(set(r['s'] for r in rows))
    bits = sum(r['bits'] for r in rows)
    errors = sum(r['fix'][k] for r in rows for k in ('err', 'missing', 'excess'))
    early = sum(r['fix']['missing'] > 0 for r in rows)
    ok = not early and all(r['fix']['sync'] for r in rows)
    if group == 'pair':
        ok = all(r['fix']['sha'] == r['base']['sha'] for r in rows)
    elif group == 'offset':
        ok &= all(not r['fix']['excess'] for r in rows)
    else:
        ok &= errors <= 1e-5 * bits
    row(group, w, il, ch + (f' {offset:+} Hz' if offset else ''), snr if snr is not None else '—',
        str(seeds[0]) + (f'–{seeds[-1]}' if len(seeds)>1 else ''),
        sum(r['sec'] for r in rows)//60, bits, errors, f'{errors/bits:.5g}', early, verdict(ok))
header('Long|WID|dB Poor|Seeds|Cases|Main passes|Final passes|Lost|Result')
for extra in (False, True):
    for w in range(14):
        rows = [r for r in streams if r['w']==w and (r['s']>=7000)==extra]
        if not rows:
            continue
        lost = sum(passes(r['base']) and not passes(r['fix']) for r in rows)
        row('extra' if extra else 'review', w, max(r["snr"] for r in rows if r["snr"] is not None),
            f"{min(r['s'] for r in rows)}–{max(r['s'] for r in rows)}", len(rows),
            sum(passes(r['base']) for r in rows), sum(passes(r['fix']) for r in rows),
            lost, verdict(not lost))
