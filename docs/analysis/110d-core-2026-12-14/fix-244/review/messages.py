import sys, time, resource
from pathlib import Path

src=Path('traffic.py').read_text().split('todo=')[0]
src=src.replace("[-1,.2,.6,2]", "[.2,.6,2]").replace("'75:3.5'", "'75:3.5:63.275'")
src=src.replace("results.append([err,", "results.append([err,").replace(
    "b'').decode()]", "b'').decode(),(int.from_bytes(rx[:min(n,k)],'big')^int.from_bytes(x[:min(n,k)],'big')).bit_count()]")
assert 'min(n,k)' in src
exec(src)
todo=[]
for w in range(14):
    for n in [26,block[w],3*block[w]]:
        for eom in (False,True):
            for ch in ('clean','poor','sweep'):
                todo.append((w,n,eom,ch,33000+len(todo)))
random.Random(35000).shuffle(todo)
start=time.monotonic()
with ThreadPoolExecutor(8) as pool:
    list(pool.map(case,todo[slice(*map(int,sys.argv[1:]))]))
r=resource.getrusage(resource.RUSAGE_CHILDREN)
print('messages',time.monotonic()-start,r.ru_utime+r.ru_stime,file=sys.stderr)
