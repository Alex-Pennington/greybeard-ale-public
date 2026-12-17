"""Summarize saved measurements. Run here with python3 -B tables.py."""
import json
from collections import defaultdict, Counter
from pathlib import Path
from jobs import jobs

def load(prefix):
    return [json.loads(line) for p in sorted(Path('.').glob(prefix+'*.jsonl'))
            for line in p.read_text().splitlines()]

def line(*args):
    print('|'+ '|'.join(map(str,args))+'|')

def header(*labels):
    print()
    line(*labels)
    line(*(['---']*len(labels)))

def result(ok):
    return 'MEETS' if ok else 'FAILS'

def seeds(rows):
    ss=sorted(r['s'] for r in rows)
    assert ss==list(range(ss[0],ss[-1]+1))
    return f'{ss[0]}–{ss[-1]}'

bursts=load('bursts')
assert Counter(tuple(r[k] for k in ('group','w','s','sec')) for r in bursts)==Counter(jobs())
groups=defaultdict(list)
for r in bursts:
    groups[r['group'],r['w'],r['snr']].append(r)
print('## Fade measurements')
header('Run','Receiver','WID','IL','Channel','dB','Seeds','min','Bits','Errors','BER','Early','Extra','Result')
for (g,w,snr),rows in sorted(groups.items()):
    for v in (['fix','base','one'] if g=='below' else ['fix']):
        bits=sum(r['bits'] for r in rows)
        err=sum(r[v][k] for r in rows for k in ('err','missing','excess'))
        early=sum(r[v]['missing']>0 for r in rows)
        extra=sum(r[v]['excess']>0 for r in rows)
        ok=not early and not extra and all(r[v]['sync'] for r in rows)
        if g!='below':
            ok &= err<=1e-5*bits
        line(g,v,w,'Long','Poor',snr,seeds(rows),sum(r['sec'] for r in rows)//60,
             bits,err,f'{err/bits:.5g}',early,extra,result(ok))
print()
for r in sorted(bursts,key=lambda r:(r['w'],r['s'])):
    if r['group']=='below' and any(r['fix']['missing']>r[v]['missing'] for v in ('base','one')):
        print('Shorter delivery on WID',r['w'],'seed',r['s'],'with missing bits (fix, base, one)',
              *(r[v]['missing'] for v in ('fix','base','one')))
ends=load('end')
if not ends:
    raise SystemExit
groups=defaultdict(list)
for r in ends:
    groups[r['w'],r['ch'],r['snr'],r['n'],r['e'],str(r['gap'])].append(r)
assert len(groups)==14*2*(12+9)
def messages(label, groups, variants):
    print('\n## '+label)
    header('Receiver','WID','IL','Channel','dB','Bytes','EOM','Gap','Seeds','Audio s',
           'Bits','Errors','BER','Early','Extra','Extra seeds','Pass','Lost seeds','Result')
    for (w,ch,snr,n,e,gap),rows in sorted(groups.items()):
        assert seeds(rows)=='20100–20107'
        for v in variants:
            bits=err=early=extra=passed=0
            lost=[]
            over=[]
            for r in sorted(rows,key=lambda r:r['s']):
                bits+=8*sum(r['want'])
                ideal=[[k,0,e] for k in r['want']]
                passed+=r[v]==ideal
                if r['base']==ideal and r[v]!=ideal:
                    lost.append(r['s'])
                for i,(length,diff,flag) in enumerate(r[v]):
                    size=r['want'][i] if i<len(r['want']) else 0
                    early+=length<size
                    extra+=length>size
                    if length>size and r['s'] not in over:
                        over.append(r['s'])
                    err+=diff+8*abs(length-size)
            line(v,w,'Long',ch,snr if snr is not None else '–',n,int(e),gap,seeds(rows),
                 round(sum(r['sec'] for r in rows),3),bits,err,f'{err/bits:.5g}',early,extra,
                 ','.join(map(str,over)),passed,','.join(map(str,lost)),result(passed==8))

messages('Message measurements',groups,['base','fix'])
messages('Verbose replay',{(1,'poor',3,200,False,'0.2'):load('replay')},['base','one','fix'])
