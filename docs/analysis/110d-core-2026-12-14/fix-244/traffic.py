"""Adapt the #243 stream fixture. Reuse its framing, gaps, padding and comparisons."""
import json, random, re, subprocess as sp, sys, tempfile, time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
rates=[75,150,300,600,1200,1600,3200,4800,6400,8000,9600,12000,16000,2400]
poor=[-1,3,5,7,10,11,14,19,23,27,31,35,35,11]

def clean(seed,n):
    rng = random.Random(seed)
    marker = f'{0x4B65A5B2:032b}'
    while True:
        data = rng.randbytes(n)
        bits = f'{int.from_bytes(data,"big"):0{8*n}b}'
        if (bits+marker).find(marker)==len(bits):
            return data

import wave

block=[72,192,384,512,1024,1536,3072,4608,6144,7680,9216,15360,20480,2304]

def case(job):
    w,size,marker,fading,seed=job
    large=size==0
    n=rates[w]*900//8 if large else size
    payload=[clean(seed*2+i,n) for i in range(2)]
    want=payload if marker else [x+bytes(-n%block[w]) for x in payload]
    with tempfile.TemporaryDirectory(dir='.') as td:
        def make(i):
            f=td+'/t.wav'
            sp.run(['build/bin/m110d_tx','--wid',str(w),'--interleaver','long','--superframes','20','--rate','9600','--lead','0','--tail','0','-o',f]+([] if marker else ['--no-eom']),input=payload[i],capture_output=True,check=True)
            with wave.open(f) as a:
                return a.readframes(a.getnframes())
        a=make(0)
        b=make(1) if not large else b''
        for gap in ([None] if large else ([.1,.2,.3,.4] if 9001<=seed<=9008 else [-1,.2,.6,2])):
            pcm=bytes(19200)+a
            if gap is not None and gap>=0:
                pcm+=bytes(round(19200*gap))+b
            pcm+=bytes(19200*20)
            src=td+'/feed.wav'
            with wave.open(src,'wb') as f:
                f.setparams((1,2,9600,0,'NONE','NONE'))
                f.writeframes(pcm)
            if fading=='poor':
                channel=td+'/poor.wav'
                sp.run(['build/bin/m110d_chan','--preset','poor','--snr',str(poor[w]),'--seed',str(seed),src,channel],capture_output=True,check=True)
                src=channel
            elif fading=='sweep':
                channel=td+'/sweep.wav'
                sp.run(['build/bin/m110d_chan','--preset','awgn','--snr','24','--seed',str(seed),'--sweep','75:3.5',src,channel],capture_output=True,check=True)
                src=channel
            row=dict(duration=len(pcm)/19200,w=w,n=n,eom=marker,s=seed,channel=fading,snr=poor[w] if fading=='poor' else 24 if fading=='sweep' else None,gap=gap)
            for v in variants:
                with open(src,'rb') as feed:
                    cmd=['./'+v]
                    cmd+=['-v',src] if gap==-1 else ['--stream']+(['--max-message','960'] if large and not default_limit else [])
                    raw=sp.check_output(cmd,stdin=feed,stderr=sp.DEVNULL)
                parts=[raw] if gap==-1 else re.split(rb'(?m)^message=\d+\n',raw)[1:]
                results=[]
                for i,x in enumerate(want[:2 if gap is not None and gap>=0 else 1]):
                    out=dict(line.split(b'=',1) for line in (parts[i] if i<len(parts) else b'').splitlines() if b'=' in line)
                    rx=re.sub(rb'\\x([0-9a-fA-F]{2})',lambda m:bytes([int(m[1],16)]),out.get(b'text',b''))
                    k=min(len(x),len(rx))
                    err=(int.from_bytes(rx[:k],'big')^int.from_bytes(x[:k],'big')).bit_count()+8*abs(len(x)-len(rx))
                    results.append([err,len(rx),out.get(b'eom')==b'1',rx==x and (out.get(b'eom')==b'1')==marker, out.get(b'stream_note',b'').decode()])
                row[v]=[len(parts),results,[len(x) for x in want[:len(results)]]]
            print(json.dumps(row),flush=True)

variants=['base','fix']
default_limit=False
todo=[(10,0,True,ch,15000+j) for j,ch in enumerate(('poor','sweep'))]
for w in range(14):
    for size in [26,200,block[w]-1,block[w]+1]:
        for marker in [True,False]:
            for ch in ('clean','poor','sweep'):
                todo.append((w,size,marker,ch,15100+len(todo)))
if sys.argv[1] == 'matrix':
    todo = [j for j in todo if j[3] == 'sweep']
    todo += [(10,0,True,'poor',8600)]
    for w in range(14):
        for size in (26,200,block[w]-1,block[w]+1):
            for marker in (True,False):
                for ch in ('clean','poor'):
                    todo.append((w,size,marker,ch,8600+len(todo)))
    todo += [(2,200,False,'poor',s) for s in range(9001,9009)]
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(case,todo[int(sys.argv[2])::int(sys.argv[3])]))
