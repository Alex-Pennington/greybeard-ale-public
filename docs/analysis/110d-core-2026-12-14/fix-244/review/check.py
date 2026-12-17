"""Apply limited changes to the proof harness on the compute host."""
import sys, random, json, time, resource
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

def adapt(name,stop,edits):
    src=Path(name+'.py').read_text().split(stop)[0]
    for old,new in edits:
        assert src.count(old)==1,old
        src=src.replace(old,new)
    ns={}
    exec(src,ns)
    return ns

burst=adapt('run',"if __name__",[
    ('rate=3.5):','rate=3.5,down=False,db=None):'),
    ('snr=24','snr=db if db is not None else 24'),
    ('dict(m=m','dict(down=down,m=m'),
    ("['build/bin/m110d_chan',","['./falling' if down else 'build/bin/m110d_chan',"),
    ("variants=['fix']","variants=['counted'] if group=='screen' else ['fix','base']"),
    ('if group in ("poor","white","pair"): variants.append("base")',''),
    ("raw=sp.check_output(['./'+v,'-v',src],stderr=sp.DEVNULL)","""p=sp.run(['./'+v,'-v',src],capture_output=True,check=True)
            raw=p.stdout
            if v=='counted':
                row.update(local=p.stderr.count(b'@local@'),probe=p.stderr.count(b'@probe@'))""")])
def jobs(group):
    if group=='random':
        rng=random.Random(30003)
        for s in range(30003,30123):
            phase=rng.random()*300
            yield group,10,s,120,'awgn','long',0,20,150-abs(phase-150)-75,3.5,phase>=150
    if group=='hour':
        for s,(hz,down) in enumerate([(63.275,False),(-74.65,False),(28.36,True)],30000):
            yield group,10,s,3600,'awgn','long',0,20,hz,3.5,down
    if group=='screen':
        for s in range(31000,31030):
            for w in range(1,14):
                for il in ('long','short'):
                    for ch in ('poor','good','moderate'):
                        for db in (burst['poor'][w],40):
                            yield group,w,s,15,ch,il,0,20,None,3.5,False,db
    if group=='repeat':
        for line in open('screen.jsonl'):
            r=json.loads(line)
            if r['local'] or r['probe']:
                yield group,r['w'],r['s'],600,r['ch'],r['il'],0,20,None,3.5,False,r['snr']
    if group=='poor':
        for w in (*range(11),13):
            for s in range(32000,32010):
                yield group,w,s,600
    if group=='offset':
        for i in range(8):
            yield group,10,34000+i,300,'poor','long',75 if i<4 else -75

group=sys.argv[1]
todo=list(jobs(group))
random.Random(35000).shuffle(todo)
start=time.monotonic()
with ThreadPoolExecutor(8) as pool:
    list(pool.map(lambda j:burst['run'](*j),todo[slice(*map(int,sys.argv[2:]))]))
r=resource.getrusage(resource.RUSAGE_CHILDREN)
print(group, time.monotonic()-start,r.ru_utime+r.ru_stime,file=sys.stderr)
