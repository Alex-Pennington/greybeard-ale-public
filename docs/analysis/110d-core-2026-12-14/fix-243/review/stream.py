from run import *
import wave

block=[72,192,384,512,1024,1536,3072,4608,6144,7680,9216,15360,20480,2304]

def case(job):
    w,size,marker,fading,seed=job
    large=size==0
    n=rates[w]*900//8 if large else size
    payload=[random.Random(243000000+seed*2+i).randbytes(n) for i in range(2)]
    want=payload if marker else [x+bytes(-n%block[w]) for x in payload]
    with tempfile.TemporaryDirectory(dir='.') as td:
        def make(i):
            f=td+'/t.wav'
            sp.run(['build/bin/m110d_tx','--wid',str(w),'--interleaver','long','--superframes','20','--rate','9600','--lead','0','--tail','0','-o',f]+([] if marker else ['--no-eom']),input=payload[i],capture_output=True,check=True)
            with wave.open(f) as a:
                return a.readframes(a.getnframes())
        a=make(0)
        b=make(1) if not large else b''
        for gap in ([None] if large else [-1,.2,.6,2]):
            pcm=bytes(19200)+a
            if gap is not None and gap>=0:
                pcm+=bytes(round(19200*gap))+b
            pcm+=bytes(19200*20)
            src=td+'/feed.wav'
            with wave.open(src,'wb') as f:
                f.setparams((1,2,9600,0,'NONE','NONE'))
                f.writeframes(pcm)
            if fading:
                channel=td+'/poor.wav'
                sp.run(['build/bin/m110d_chan','--preset','poor','--snr',str(poor[w]),'--seed',str(seed),src,channel],capture_output=True,check=True)
                src=channel
            row=dict(w=w,n=n,eom=marker,s=seed,snr=poor[w] if fading else None,gap=gap)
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
                row[v]=[len(parts),results]
            print(json.dumps(row),flush=True)

todo=[(10,0,True,True,6001)]
for w in range(14):
    for size in [26,200,block[w]-1,block[w]+1]:
        for marker in [True,False]:
            for fading in [False,True]:
                todo.append((w,size,marker,fading,6100+len(todo)))
variants=["base","fix"]
default_limit=False
if sys.argv[1]=="replay":
    variants+=["drop"+str(i) for i in range(1,7)]
    case(next(j for j in todo if j[-1]==6140))
    variants=["base","fix"]
    default_limit=True
    case(todo[0])
    sys.exit()
with ThreadPoolExecutor(8) as pool:
    list(pool.map(case,todo[int(sys.argv[1])::3]))
