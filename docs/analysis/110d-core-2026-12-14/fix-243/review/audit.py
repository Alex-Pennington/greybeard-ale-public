from run import *
for j in list(jobs())[int(sys.argv[1])::3]:
    group,w,s,sec=j[:4]
    data=random.Random(24300000+w*10000+s).randbytes(rates[w]*sec//8)
    if data!=clear_marker(data):
        print(j,file=sys.stderr,flush=True)
        run('control-'+group,*j[1:])
