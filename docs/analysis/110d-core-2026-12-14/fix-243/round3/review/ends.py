"""Stream framing and byte comparison adapted from ../../review/stream.py."""
from run import *
import wave
from stream import block

def cases():
    for s in range(20100,20108):
        for w,b in enumerate(block):
            for e in (False,True):
                for ch in ('clean','awgn','poor'):
                    for n in (26,b,b+1,3*b):
                        yield s,w,e,ch,n,'file'
                for gap in (.1,.2,.3,.4,.6,1,2,'noise','switch'):
                    yield s,w,e,'poor',200,gap

def case(job):
    s,w,e,ch,n,gap=job
    snr=dict(clean=None,awgn=awgn[w],poor=poor[w])[ch]
    ids=[w]
    if gap=='switch':
        ids.append((w+1)%14)
    elif gap not in ('file','noise'):
        ids.append(w)
    with tempfile.TemporaryDirectory(dir='.') as td:
        src=td+'/feed.wav'
        want=[]
        pcm=bytes(19200)
        for i,wid in enumerate(ids):
            data=clear_marker(random.Random(243000000+s*2+i).randbytes(n))
            want.append(data if e else data+bytes(-n%block[wid]))
            cmd=['build/bin/m110d_tx','--wid',str(wid),'--interleaver','long',
                 '--superframes','20','--rate','9600','--lead','0','--tail','0','-o',src]
            sp.run(cmd+([] if e else ['--no-eom']),input=data,capture_output=True,check=True)
            if i and gap!='switch':
                pcm+=bytes(round(19200*gap))
            with wave.open(src) as a:
                pcm+=a.readframes(a.getnframes())
        pcm+=bytes(19200*(1 if gap=='file' else 20))
        with wave.open(src,'wb') as f:
            f.setparams((1,2,9600,0,'NONE','NONE'))
            f.writeframes(pcm)
        if ch!='clean':
            dest=td+'/channel.wav'
            sp.run(['build/bin/m110d_chan','--preset',ch,'--snr',str(snr),'--seed',str(s),
                    src,dest],capture_output=True,check=True)
            src=dest
        row=dict(s=s,w=w,e=e,ch=ch,snr=snr,n=n,gap=gap,sec=len(pcm)/19200,
                 want=list(map(len,want)))
        for v in ('base','fix'):
            with open(src,'rb') as feed:
                cmd=['./'+v]+(['-v',src] if gap=='file' else ['--stream'])
                raw=sp.check_output(cmd,stdin=feed,stderr=sp.DEVNULL)
            parts=[raw] if gap=='file' else re.split(rb'(?m)^message=\d+\n',raw)[1:]
            row[v]=[]
            for i in range(max(len(parts),len(want))):
                x=want[i] if i<len(want) else b''
                record=parts[i] if i<len(parts) else b''
                out=dict(line.split(b'=',1) for line in record.splitlines() if b'=' in line)
                rx=re.sub(rb'\\x([0-9a-fA-F]{2})',lambda m:bytes([int(m[1],16)]),out.get(b'text',b''))
                k=min(len(rx),len(x))
                err=(int.from_bytes(rx[:k],'big')^int.from_bytes(x[:k],'big')).bit_count()
                row[v].append([len(rx),err,out.get(b'eom')==b'1'])
        print(json.dumps(row),flush=True)

if __name__=='__main__':
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(case,list(cases())[int(sys.argv[1])::8]))
