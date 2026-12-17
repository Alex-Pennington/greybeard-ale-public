import hashlib, json, random, re, subprocess as sp, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

rates=[75,150,300,600,1200,1600,3200,4800,6400,8000,9600,12000,16000,2400]
poor=[-1,3,5,7,10,11,14,19,23,27,31,35,35,11]
awgn=[-6,-3,0,3,5,6,9,13,16,19,21,24,30,6]

def clear_marker(data):
    bits=format(int.from_bytes(data,"big"),f"0{8*len(data)}b")
    marker=format(0x4B65A5B2,"032b")
    while (pos:=(bits+marker).find(marker))<len(bits):
        print("marker",len(bits),pos,file=sys.stderr,flush=True)
        bits=bits[:pos]+"1"+bits[pos+1:]
    return int(bits,2).to_bytes(len(data),"big")

from jobs import jobs
def run(group,w,s,sec,ch='poor',il='long',offset=0,m=20,start_hz=None,rate=3.5):
    start=time.monotonic()
    snr=24 if start_hz is not None else 30 if offset else poor[w] if ch=='poor' else awgn[w] if ch=='awgn' else None if ch=='clean' else 50
    data=random.Random(24400000+w*10000+s).randbytes(rates[w]*sec//8)
    data=clear_marker(data)
    row=dict(m=m,start=start_hz,rate=rate if start_hz is not None else None,group=group,w=w,s=s,sec=sec,ch=ch,il=il,offset=offset,snr=snr,bits=len(data)*8)
    with tempfile.TemporaryDirectory(dir='.') as td:
        src=td+'/t.wav'
        sp.run(['build/bin/m110d_tx','--wid',str(w),'--interleaver',il,'--superframes',str(m),'--rate','9600','--lead','1','--tail','1','-o',src],input=data,capture_output=True,check=True)
        if ch!='clean':
            sp.run(['build/bin/m110d_chan','--preset',ch,'--snr',str(snr),'--seed',str(s),'--foff',str(offset)]+(["--sweep",f"75:{rate}:{start_hz}"] if start_hz is not None else [])+[src,td+'/c.wav'],capture_output=True,check=True)
            src=td+'/c.wav'
        variants=['fix']
        if group in ("poor","white","pair"): variants.append("base")
        for v in variants:
            raw=sp.check_output(['./'+v,'-v',src],stderr=sp.DEVNULL)
            out=dict(line.split(b'=',1) for line in raw.splitlines() if b'=' in line)
            rx=re.sub(rb'\\x([0-9a-fA-F]{2})',lambda m:bytes([int(m[1],16)]),out.get(b'text',b''))
            sync=all(out.get(k.encode())==str(val).encode() for k,val in dict(acquired=1,wid_checksum='ok',wid=w,interleaver=il,constraint_length=7).items())
            n=min(len(rx),len(data))
            err=(int.from_bytes(rx[:n],'big')^int.from_bytes(data[:n],'big')).bit_count()
            row[v]=dict(err=err,missing=8*(len(data)-n),excess=8*(len(rx)-n),sync=sync,eom=out.get(b'eom')==b'1',payload=hashlib.sha256(rx).hexdigest(),sha=hashlib.sha256(raw).hexdigest())
    row['elapsed']=round(time.monotonic()-start,2)
    print(json.dumps(row),flush=True)

if __name__=='__main__':
    part,count,workers=map(int,sys.argv[1:4])
    todo=[j for j in jobs() if j[0] in sys.argv[4:]][part::count]
    with ThreadPoolExecutor(workers) as pool:
        list(pool.map(lambda j:run(*j),todo))
