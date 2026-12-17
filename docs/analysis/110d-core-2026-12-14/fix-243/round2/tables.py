"""Aggregate saved scores only. Run from round2."""
import json
from pathlib import Path


def rows(name):
    return [json.loads(line) for line in Path(name).read_text().splitlines()]


poor = rows('poor.jsonl')
short = rows('stream.jsonl')
wids = (1, 2, 3, 4, 6, 8)
assert len(poor) == len({(r['w'], r['s']) for r in poor}) == 360
assert len(short) == len({(r['s'], r['gap']) for r in short}) == 896
assert all(r['fix'] == r['drop5'] for r in poor + short)
print('|WID|IL|Channel|dB|Seeds|min|Bits|Errors full / −5|BER|Early|Result|Errors −4|BER −4|Early −4|Result −4|')
print('|' + '---|' * 15)
for first in (201, 6501):
    for w in wids:
        cell = [r for r in poor if r['w'] == w and first <= r['s'] < first + 30]
        assert len(cell) == 30 and all(r['sec'] == 600 for r in cell)
        bits = sum(r['bits'] for r in cell)
        line = [w, 'Long', 'Poor', cell[0]['snr'], f'{first}–{first+29}', 300, bits]
        for v in ('fix', 'drop4'):
            errors = sum(r[v][k] for r in cell for k in ('err', 'missing', 'excess'))
            early = sum(r[v]['missing'] > 0 for r in cell)
            meets = not early and errors/bits <= 1e-5 and all(r[v]['sync'] for r in cell)
            line.extend([errors, f'{errors/bits:.3g}', early, 'MEETS' if meets else 'FAILS'])
        print('|' + '|'.join(map(str, line)) + '|')


def exact(r, v):
    count, parts = r[v]
    return count == len(parts) and all(p[3] for p in parts)


print()
print('|Long channel|Gap (s)|Cases|Base exact|Full / −5 exact|−4 exact|')
print('|' + '---|' * 6)
for fading in (False, True):
    for gap in (-1, 0.2, 0.6, 2):
        cell = [r for r in short if (r['snr'] is not None) == fading and r['gap'] == gap]
        assert len(cell) == 112
        scores = [sum(exact(r, v) for r in cell) for v in ('base', 'fix', 'drop4')]
        print('|{}|{}|112|{}|{}|{}|'.format('Poor' if fading else 'Clean',
                                            'File' if gap == -1 else gap, *scores))
assert [(r['s'], r['gap']) for r in short if exact(r, 'base') and not exact(r, 'fix')] == [(6140, .2)]
