"""Count exact passes and excess output from the saved message results."""
import glob,json
from collections import Counter
rows=[json.loads(l) for p in glob.glob('end*.jsonl') for l in open(p)]
def passes(r,v):
    return r[v]==[[n,0,r['e']] for n in r['want']]
def extra(r,v):
    return any(i>=len(r['want']) or x[0]>r['want'][i] for i,x in enumerate(r[v]))
def group(r):
    return r['ch'] if r['gap']=='file' else r['gap'] if isinstance(r['gap'],str) else 'pair'
for g in ['clean','awgn','poor','pair','noise','switch','all']:
    a=[r for r in rows if g=='all' or group(r)==g]
    print(g,len(a),*[sum(passes(r,v) for r in a) for v in ['base','fix']],
          sum(passes(r,'base') and not passes(r,'fix') for r in a),
          sum(extra(r,'fix') for r in a),sum(extra(r,'fix') and not extra(r,'base') for r in a))
for r in sorted(rows,key=lambda r:r['s']):
    if passes(r,'base') and not passes(r,'fix'): print(r)
print(Counter((group(r),r['w'],r['e']) for r in rows if extra(r,'fix')))
print(Counter((group(r),r['w'],r['e']) for r in rows if extra(r,'fix') and not extra(r,'base')))
