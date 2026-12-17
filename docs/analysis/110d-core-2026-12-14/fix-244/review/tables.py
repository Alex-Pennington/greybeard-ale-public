"""Tabulate saved observations. Run beside the raw directory."""
from collections import defaultdict
import json
from pathlib import Path

groups=defaultdict(list)
for f in sorted(Path('raw').glob('*.jsonl')):
    for line in f.open():
        r=json.loads(line)
        groups[r.get('group','msg')].append(r)

def table(*cells):
    print('|'+ '|'.join(map(str,cells))+'|')

def header(names):
    print()
    table(*names.split())
    table(*['---']*len(names.split()))

def cells(rows,fields):
    out=defaultdict(list)
    for r in rows:
        out[tuple(r[k] for k in fields.split())].append(r)
    return sorted(out.items())

def seeds(rows):
    s=sorted(set(r['s'] for r in rows))
    if len(s)>1 and len(s)==s[-1]-s[0]+1:
        return f'{s[0]}–{s[-1]}'
    return ','.join(map(str,s))

def score(d):
    return d['err']+d['missing']+d['excess']

print("""# Measurement tables

All signals use 3 kHz modes. The final columns use fix or counted. The two error totals include missing and excess bits. BER divides by sent bits. Early counts short outputs. Different counts unequal SHA-256 hashes of complete receiver stdout. SyncLoss checks acquisition, WID, checksum, interleaver and K. The arrow is the direction at sample zero.

The hour and random rows test final BER and length. Poor also requires identical output. Offset tests sync and length only. Screen tests zero detector activations. Local and Probe count bursts with at least one firing. Short screen data can end on a partial byte. Seconds are nominal. No ten-minute repeat was triggered.

Stream seconds include both preambles, the gap, lead and tail. Errors count wrong and missing payload bits. Past counts bytes past the original length. BeyondPad excludes the expected block fill when EOM is off. A passing pair needs two correct payloads, exact lengths including expected fill and the right EOM flags. Lost counts pairs losing any base pass, including either individual message. MEETS means zero losses. The exception table lists final length mismatches and lost passes.
""")
for g in ('hour','random','screen','repeat','poor','offset'):
    rows=groups[g]
    if not rows:
        continue
    print(f'\n## {g} ({len(rows)})')
    header('WID IL Channel dB Hz Seeds Runs Seconds Bits BaseErrors BaseBER BaseEarly FinalErrors BER Early SyncLoss Different Local Probe Result')
    for key,rs in cells(rows,'w il ch snr offset'+(' s' if g=='hour' else ' down' if g=='random' else '')):
        w,il,ch,db,hz=key[:5]
        if g in ('hour','random'):
            hz=(str(rs[0]['start']) if g=='hour' else '±75')+(' ↓' if rs[0]['down'] else ' ↑')
        bits=sum(r['bits'] for r in rs)
        ds=[r.get('fix',r.get('counted')) for r in rs]
        err=sum(map(score,ds))
        early=sum(d['missing']>0 for d in ds)
        loss=sum(not d['sync'] for d in ds)
        b=diff=local=probe='–'
        if g=='screen':
            local=sum(bool(r['local']) for r in rs)
            probe=sum(bool(r['probe']) for r in rs)
            ok=not(local or probe)
        else:
            b=sum(score(r['base']) for r in rs)
            diff=sum(r['base']['sha']!=r['fix']['sha'] for r in rs)
            ok=not loss and not early
            if g=='offset':
                ok &= not any(d['excess'] for d in ds)
            elif g=='repeat':
                ok=all(score(r['fix'])<=score(r['base']) and r['fix']['sync']>=r['base']['sync'] for r in rs)
            else:
                ok &= err/bits<=1e-5 and (g!='poor' or not diff)
        table(w,il,ch,db,hz,seeds(rs),len(rs),sum(r['sec'] for r in rs),bits,b,'–' if b=='–' else f'{b/bits:.4g}','–' if b=='–' else sum(r['base']['missing']>0 for r in rs),err,f'{err/bits:.4g}',early,loss,diff,local,probe,'MEETS' if ok else 'FAILS')

def passes(v):
    return v[0]==2 and all(x[3] for x in v[1])

def lost(r):
    return (passes(r['base']) and not passes(r['fix'])) or any(x[3] and not y[3] for x,y in zip(r['base'][1],r['fix'][1]))

print('\n## Stream pairs')
header('WID IL Channel dB Seeds Pairs Seconds Bits Errors BER Early BaseOK FinalOK Lost BasePast BaseBeyondPad PastBytes BeyondPad Result')
for (w,ch,db),rs in cells(groups['msg'],'w channel snr'):
    bits=sum(16*r['n'] for r in rs)
    items=[(r['n'],x,p) for r in rs for x,p in zip(r['fix'][1],r['fix'][2])]
    err=sum(x[5]+8*max(n-x[1],0) for n,x,p in items)
    losses=sum(map(lost,rs))
    table(w,'long',ch,db,seeds(rs),len(rs),round(sum(r['duration'] for r in rs),3),bits,err,f'{err/bits:.4g}',sum(x[1]<n for n,x,p in items),*[sum(passes(r[v]) for r in rs) for v in ('base','fix')],losses,sum(max(x[1]-r['n'],0) for r in rs for x in r['base'][1]),sum(max(x[1]-p,0) for r in rs for x,p in zip(r['base'][1],r['base'][2])),sum(max(x[1]-n,0) for n,x,p in items),sum(max(x[1]-p,0) for n,x,p in items),'FAILS' if losses else 'MEETS')
print('\n## Stream exceptions')
header('Seed Gap WID Channel EOM Bytes BaseLengths FinalLengths Lost')
for r in sorted(groups['msg'],key=lambda r:(r['s'],r['gap'])):
    if lost(r) or any(x[1]!=p for x,p in zip(r['fix'][1],r['fix'][2])) or r['fix'][0]>2:
        table(r['s'],r['gap'],r['w'],r['channel'],r['eom'],r['n'],*[[x[1] for x in r[v][1]] for v in ('base','fix')],lost(r))

# Check the full Cartesian products, including pilots.
from itertools import product
def verify(g,fields,expected):
    got=[tuple(r[k] for k in fields.split()) for r in groups[g]]
    assert len(got)==len(set(got)) and set(got)==set(expected),g

verify('hour','s sec',product(range(30000,30003),[3600]))
verify('random','s sec',product(range(30003,30123),[120]))
verify('poor','w s sec',product([*range(11),13],range(32000,32010),[600]))
verify('offset','s offset sec',((34000+i,75 if i<4 else -75,300) for i in range(8)))
db=[-1,3,5,7,10,11,14,19,23,27,31,35,35,11]
verify('screen','w s il ch snr sec',((w,s,i,c,d,15) for w,s,i,c in product(range(1,14),range(31000,31030),['long','short'],['poor','good','moderate']) for d in [db[w],40]))
blocks=[72,192,384,512,1024,1536,3072,4608,6144,7680,9216,15360,20480,2304]
verify('msg','w n eom channel gap',((w,n,e,c,g) for w,e,c,g in product(range(14),[False,True],['poor','clean','sweep'],[.2,.6,2]) for n in [26,blocks[w],3*blocks[w]]))
verify('msg','s gap',product(range(33000,33252),[.2,.6,2]))
for r in groups['msg']:
    assert all(r[v][0]<=2 for v in ('base','fix'))
assert not any(r['probe'] or r['local'] for r in groups['screen'])
assert all(r['snr']==db[r['w']] for r in groups['poor'])
