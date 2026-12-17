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

def jobs():
    for s in range(5601,5607):
        for w in range(14):
            yield "white",w,s,600,"awgn"
    for s in range(5001,5031):
        for w in [1,3,5,7,9,10,13,0,2,4,6,8]:
            yield 'A',w,s,600
    for s in range(5101,5106):
        for w in [1,3,5,7,9,10,13]:
            yield 'hour',w,s,3600
    for s in range(5201,5209):
        for sign in [75,-75]:
            yield 'E',10,s+(10 if sign<0 else 0),300,'poor','long',sign
    for w in range(14):
        yield 'clean',w,5301,600,'clean'
        for il in ['ultra-short','short','medium']:
            if w==0 and il=='ultra-short': continue
            for ch in ['clean','awgn','poor']:
                yield 'pair',w,5302,600,ch,il
    for w in [2,10,12]:
        for s in range(5401,5404):
            yield 'static',w,s,600,'static-wid'+str(w)
    for s in range(5501,5509):
        for w in [1,3,5,7,13]:
            yield 'D',w,s,600

def run(group,w,s,sec,ch='poor',il='long',offset=0):
    start=time.monotonic()
    snr=30 if offset else poor[w] if ch=='poor' else awgn[w] if ch=='awgn' else None if ch=='clean' else 50
    data=random.Random(24300000+w*10000+s).randbytes(rates[w]*sec//8)
    if group.startswith("control-"):
        data=clear_marker(data)
    row=dict(group=group,w=w,s=s,sec=sec,ch=ch,il=il,offset=offset,snr=snr,bits=len(data)*8)
    with tempfile.TemporaryDirectory(dir='.') as td:
        src=td+'/t.wav'
        sp.run(['build/bin/m110d_tx','--wid',str(w),'--interleaver',il,'--superframes','20','--rate','9600','--lead','1','--tail','1','-o',src],input=data,capture_output=True,check=True)
        if ch!='clean':
            sp.run(['build/bin/m110d_chan','--preset',ch,'--snr',str(snr),'--seed',str(s),'--foff',str(offset),src,td+'/c.wav'],capture_output=True,check=True)
            src=td+'/c.wav'
        variants=['fix']
        if group in ['pair','static','clean','control-pair','control-clean','control-static']: variants.append('base')
        if group in ['D','control-D']: variants.extend('drop'+str(i) for i in range(1,7))
        for v in variants:
            raw=sp.check_output(['./'+v,'-v',src],stderr=sp.DEVNULL)
            out=dict(line.split(b'=',1) for line in raw.splitlines() if b'=' in line)
            rx=re.sub(rb'\\x([0-9a-fA-F]{2})',lambda m:bytes([int(m[1],16)]),out.get(b'text',b''))
            sync=all(out.get(k.encode())==str(val).encode() for k,val in dict(acquired=1,wid_checksum='ok',wid=w,interleaver=il,constraint_length=7).items())
            n=min(len(rx),len(data))
            err=(int.from_bytes(rx[:n],'big')^int.from_bytes(data[:n],'big')).bit_count()
            row[v]=dict(err=err,missing=8*(len(data)-n),excess=8*(len(rx)-n),sync=sync,eom=out.get(b'eom')==b'1',sha=hashlib.sha256(raw).hexdigest())
    row['elapsed']=round(time.monotonic()-start,2)
    print(json.dumps(row),flush=True)

if __name__=='__main__':
    part,count,workers=map(int,sys.argv[1:4])
    todo=[j for j in jobs() if j[0] in sys.argv[4:]][part::count]
    with ThreadPoolExecutor(workers) as pool:
        list(pool.map(lambda j:run(*j),todo))
