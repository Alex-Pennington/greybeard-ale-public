"""Run from fix-244 after pulling the numbered shards."""
import json
from collections import defaultdict
from pathlib import Path


def rows(pattern):
    return [json.loads(line) for p in sorted(Path('.').glob(pattern)) for line in p.open()]


def seeds(group):
    seq = sorted(set(r['s'] for r in group))
    if len(seq) > 1 and seq[-1]-seq[0]+1 == len(seq):
        return f'{seq[0]}–{seq[-1]}'
    return ','.join(map(str,seq))


bursts = rows('bursts*.jsonl') + rows('sweep.jsonl') + rows('limit.jsonl')
traffic = rows('traffic*.jsonl')
assert len(bursts) == len({(r['group'],r['w'],r['s'],r['il'],r['ch']) for r in bursts}) == 671
assert len(traffic) == len({(r['s'],r['gap']) for r in traffic}) == 1378
cells = defaultdict(list)
for r in bursts:
    extra = dict(hour=r['start'],length=r['m'],offset=r['offset'],limit=r['rate']).get(r['group'],'')
    cells[r['group'],str(extra),r['w'],r['il'],r['ch'],r['snr']].append(r)

print('Hours show initial offset in Hz, length shows preamble frames, offset shows Hz and limit shows Hz/s. Time is payload seconds. Errors include missing and excess bits. Offsets require sync and length only. Pairs require identical stdout. Other rows require sync, EOM, exact length and BER ≤ 1e-5.\n')
print('|Test|WID|IL|Channel|dB|Seeds|s|Bits|Errors|BER|Early|Result|')
print('|' + '---|'*12)
for (group,extra,w,il,ch,snr),rs in sorted(cells.items()):
    for v in (['fix','base'] if group in ('poor','white') else ['fix']):
        bits = sum(r['bits'] for r in rs)
        errors = sum(r[v]['err']+r[v]['missing']+r[v]['excess'] for r in rs)
        early = sum(bool(r[v]['missing']) for r in rs)
        ok = all(r[v]['sync'] and not r[v]['missing'] and not r[v]['excess'] for r in rs)
        if group == 'pair':
            ok = all(r['fix']['sha'] == r['base']['sha'] for r in rs)
        elif group != 'offset':
            ok &= all(r[v]['eom'] for r in rs) and errors/bits <= 1e-5
        print('',f'{group} {extra} {v}',w,il,ch,snr,seeds(rs),sum(r['sec'] for r in rs),
              bits,errors,f'{errors/bits:.6g}',early,'MEETS' if ok else 'FAILS','',sep='|')
diffs = [r for r in bursts if 'base' in r and r['base']['sha'] != r['fix']['sha']]
print('\nPaired stdout differences',len(diffs))
for r in diffs:
    print('\n-', r['group'],r['w'],r['il'],r['ch'],r['s'], 'payload equal',r['base']['payload']==r['fix']['payload'])


def passed(row,v):
    n,parts,want = row[v]
    return n == len(want) and all(p[3] for p in parts)


print('\nTraffic uses expected padded bytes where EOM is omitted. Time includes gaps and silence. Errors penalize length differences. Early counts cases with any short record. MEETS requires retaining every passing case and individual message.\n')
print('|WID|IL|Channel|dB|Seeds|s|Bits|Errors|BER|Early|Base passes|Final passes|Cases|Result|')
print('|' + '---|'*14)
groups = defaultdict(list)
for r in traffic:
    groups[r['w'],r['channel'],r['snr']].append(r)
for (w,ch,snr),rs in sorted(groups.items()):
    bits = sum(sum(r['fix'][2])*8 for r in rs)
    errors = sum(p[0] for r in rs for p in r['fix'][1])
    early = sum(any(p[1]<n for p,n in zip(r['fix'][1],r['fix'][2])) for r in rs)
    lost = [r for r in rs if (passed(r,'base') and not passed(r,'fix')) or
            any(a[3] and not b[3] for a,b in zip(r['base'][1],r['fix'][1]))]
    print('',w,'long',ch,snr,seeds(rs),round(sum(r['duration'] for r in rs),3),bits,errors,
          f'{errors/bits:.6g}',early,*(sum(passed(r,v) for r in rs) for v in ('base','fix')),
          len(rs),'FAILS' if lost else 'MEETS','',sep='|')
    for r in lost:
        print('<!-- lost', r['s'],r['gap'],'-->')
