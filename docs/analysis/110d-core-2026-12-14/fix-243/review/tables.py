"""Summarize saved observations only. Run from the review directory."""
import csv, glob, json
from collections import defaultdict, Counter
from run import rates, jobs

def read(pattern):
    return [json.loads(line) for name in sorted(glob.glob(pattern)) for line in open(name)]
def table(header):
    print('\n|'+header+'|')
    print('|'+ '---|'*(header.count('|')+1))
def row(*fields):
    print('|'+ '|'.join(map(str,fields))+'|')
def label(ok):
    return 'MEETS' if ok else 'FAILS'
a=sum((read(g+'*.jsonl') for g in ['first','white','hour','drops']),[])
assert Counter((r['group'],r['w'],r['s'],r['sec'],r['ch'],r['il'],r['offset']) for r in a)==Counter(tuple(j)+('poor','long',0)[len(j)-4:] for j in jobs())
print('# Measurement tables')
print("""
Each BER row sums payload bits. Errors include all missing and excess bits.
Early means fewer bytes than sent. Times exclude overhead.
Pair rows judge equality of the complete receiver stdout on identical input.
Clean Long requires exact bytes and EOM. E judges acquisition and full delivery.
Static rows show each try. Other rows require BER ≤ 1e-5 and zero early endings.
A includes the in-band EOM. A-clear replaces just that burst with the one-bit control.
D names the omitted change by number. White means AWGN.
""")
control,=read('controls*.jsonl')
groups=defaultdict(list)
for r in a:
    for v in ['fix','base']+['drop'+str(i) for i in range(1,7)]:
        if v not in r: continue
        k=(r['group'],v,r['w'],r['il'],r['ch'],r['snr'],r['offset'],r['s'] if r['group']=='static' else 0)
        groups[k].append(r)
        if r['group']=='A' and r['w']==6:
            groups[('A-clear',)+k[1:]].append(control if r['s']==5008 else r)
table('Test|RX|WID|IL|Channel|dB|Seeds|Min|Bits|Errors|BER|Early|EOM count|Result')
for (g,v,w,il,ch,snr,off,_),rows in sorted(groups.items()):
    t=[r[v] for r in rows]
    bits=sum(r['bits'] for r in rows)
    err=sum(x['err']+x['missing']+x['excess'] for x in t)
    early=sum(x['missing']>0 for x in t)
    eom=sum(x['eom'] for x in t)
    seeds=sorted(r['s'] for r in rows)
    ok=err/bits<=1e-5 and not early
    if g=='static': ok=err/bits<1e-5
    if g=='pair': ok=all(r['base']['sha']==r['fix']['sha'] for r in rows)
    if g=='clean': ok=not err and eom==len(t)
    if g=='E': ok=all(x['sync'] and not x['missing'] and not x['excess'] for x in t)
    row(g,v,w,il,ch+(f' {off:+} Hz' if off else ''),snr or ('0' if snr==0 else '—'),str(seeds[0])+(f'–{seeds[-1]}' if len(t)>1 else ''),sum(r['sec'] for r in rows)//60,bits,err,f'{err/bits:.6g}',early,eom,label(ok))
print('\n## Outside transmitter')
table('Row|WID|IL|Base|Fix|Changed fields')
details=read('details.jsonl')
assert len(details)==60
for r in details:
    row(r['num'],r['wid'],r['il'],label(r['base']),label(r['fix']),', '.join(r['changed']) or '—')
print('\n## Repository matrix')
print('\nThe score requires both text and identification. The CSVs give each trial. Duplicate conditions retain their repetitions.')
table('Condition|Trials|Base passes|Fix passes|Different records')
x,y=[list(csv.DictReader(open(v+'.csv'))) for v in ['base','fix']]
assert len(x)==len(y)==1030
for c in sorted(set(r['condition'] for r in x)):
    pairs=[(u,v) for u,v in zip(x,y) if u['condition']==c]
    row(c,len(pairs),*(sum(p[i]['text_pass']==p[i]['id_pass']=='1' for p in pairs) for i in [0,1]),sum(u!=v for u,v in pairs))
print('\n## Long messages and streams')
print("""
The file test uses one message. Positive gaps use two. Without EOM the expected bytes include zero fill.
Bits and seconds include that fill. Missing emissions count as short. Errors compare messages in order.
For short messages the test requires exact bytes, EOM status and emission count. The 900 s stream uses the BER limit and requires one complete emission with EOM.
For default-limit cuts the first emission is compared to the full payload.
""")
table('WID|IL|Channel|dB|Seed|Bytes each|EOM|Gap s|Data s|Bits|RX|Emitted|Errors|BER|Early|Result')
b=read('stream*.jsonl')
assert len(b)==897 and len({(r['s'],r['gap']) for r in b})==897
for r in sorted(b,key=lambda r:(r['s'],r['gap']))+read('replay.jsonl'):
    for v in ['base','fix']+['drop'+str(i) for i in range(1,7)]:
        if v not in r:continue
        count,res=r[v]
        w=r['w']
        block=[72,192,384,512,1024,1536,3072,4608,6144,7680,9216,15360,20480,2304][w]
        n=r['n']+(0 if r['eom'] else -r['n']%block)
        bits=n*8*len(res)
        err=sum(z[0] for z in res)
        early=sum(z[1]<n for z in res)
        ok=count==len(res) and all(z[3] for z in res)
        if r['gap'] is None:ok=count==1 and not early and res[0][2] and err/bits<=1e-5
        gap={-1:'file',None:'120 limit' if res[0][4]=="cut" else '960 limit'}.get(r['gap'],r['gap'])
        row(w,'long','poor' if r['snr'] is not None else 'clean',r['snr'] if r['snr'] is not None else '—',r['s'],r['n'],int(r['eom']),gap,f'{bits/rates[w]:.6g}',bits,v,count,err,f'{err/bits:.5g}',early,label(ok))
