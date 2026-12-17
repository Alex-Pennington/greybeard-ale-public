import sys, json, hashlib
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
sys.path.insert(0,'modem/test/110d')
import interop
def test(row):
    fields=[]
    out = dict(num=row['num'],wid=row['wid'],il=row['il_name'])
    for rx in ('base','fix'):
        a=SimpleNamespace(rx='./'+rx,set='ref',match=False)
        out[rx]=interop.run_set_row(a,row)['set_ok']
        kv=interop.rx_decode(a.rx,'ref/'+row['file'])
        fields.append(kv)
        out[rx+'_hash']=hashlib.sha256(json.dumps(kv,sort_keys=True).encode()).hexdigest()
    out["changed"]=sorted(k for k in set(fields[0])|set(fields[1]) if fields[0].get(k)!=fields[1].get(k))
    return out
rows=interop.parse_readme('ref/README.md')
assert len(rows)==60
with ThreadPoolExecutor(8) as pool:
    for result in pool.map(test,rows):
        print(json.dumps(result),flush=True)
