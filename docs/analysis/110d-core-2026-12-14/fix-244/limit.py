from run import run, ThreadPoolExecutor

def trial(rate):
    run('limit',10,8100+rate,3600,'awgn','long',0,20,0,rate)

with ThreadPoolExecutor(4) as pool:
    list(pool.map(trial, (17,18,20,24)))
