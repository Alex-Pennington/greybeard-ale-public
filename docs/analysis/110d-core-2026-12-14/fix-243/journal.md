# Bug journal for #243, 2026-12-14

Reported by the Appendix D review. Long K=7 Poor bursts lose data or exceed 1e-5 BER.
Reproduce with a 600 s WID 3 payload, 20 superframes, Long, 9600 samples/s,
m110d_chan Poor at 7 dB and m110d_rx -v. Compare the complete payload.

| Hypothesis | Checked via | Result | Evidence |
|---|---|---|---|
| Rapid frequency corrections follow fading | trace track_probes into setup_eq and compare review2 controls | supported | Removing cutoff alone left high BER. Slower gains recovered the reviewed sample except a cut and four errors. |
| Fit cutoff loses valid blocks | trace setup_eq through recs.resize and find_eom | supported | A weak run excludes its first probe even at a block boundary. The stream guard waits for input but cannot restore discarded frames. |
| A cutoff alone can fail a burst | unmodified WID 3 seed 102, 7 dB | reproduced | 102400 correct bits, 257600 missing, synchronized without EOM |

Root cause: fast Long loop updates follow path rotation during fades, and the equalizer mistakes weak probe runs for signal loss before decoding the last complete block.

D.5.4.3 permits disabling EOM and D.5.4.4 places normal termination after a complete final mini-probe. Keep loss detection, allow half a second of fading on Long and retain a short weak tail for boundary decoding. Keep the WID 1 acquisition and recovery paths and the existing stream guard.

## Minimal fix and regression

Extend the existing WID 1 and WID 10 Long gains to the other Long probe waveforms. Keep the old fade hold and initial estimate conditions. Require ceil(0.5 s / probe spacing) consecutive weak fits on Long and allow half that run to supply the final probe. A shorter trailing run leaves end_by_input set, so appd_stream continues to use its guard until signal loss is confirmed or EOM is decoded. These intervals are receiver choices.

Seed 102 now returns all 360000 bits for WID 3, error free with EOM. Self-tests and all three 110d CTests passed. With and without EOM the five tested WIDs each emitted exactly once before EOF. In the absence of EOM the stop time included 0.24–0.267 seconds of silence, without decoding an extra block.

## Full-run investigation

| Hypothesis | Checked via | Result | Evidence |
|---|---|---|---|
| Loop and cutoff alone suffice | first 452 bursts, seeds 201–230 Poor and 201–206 AWGN | rejected | Poor WIDs 1–4, 6 and 8 failed. WID 7 passed despite 546 errors on one burst. |
| Poor bursts still lose frequency lock throughout | temporary verbose trace on nine suspect bursts | insufficient explanation | Peak absolute residual 2.12–4.88 Hz, timing deviation at most 0.28 symbols. |
| Initial path estimate misses a path during a fade | trace Ms and eq_taps | supported | Eight of nine used Ms=4. WID 3 and 4 chose only taps 4,5 on channel seed 209. WID 1 on 206 chose -20,-8. WID 6 on 214 used 18 probes. |

Additional root cause: setup_eq stops collecting delay evidence after two weak one-tap correlations, so even with stable tracking it can equalize the entire burst with a path missing.

Test the first Long block as the minimum support region across all probe modes. The interleaver sets this length independently of the seed.

| Hypothesis | Checked via | Result | Evidence |
|---|---|---|---|
| A full block of support is enough | same nine 10-minute cases | partial | WIDs 1–4 recovered without errors. WID 6 seed 214 remained short, WIDs 7 and 8 had 1572 and 1201 errors. |
| A final parity-valid count can displace data start | inspect counts and extend WID 0/1 vote to Long | confirmed | WID 6 counts ended 3,2,1,22. Voting recovered the full payload with five errors. |
| Holding frequency on fades helps the remaining modes | extend hold to Long with vote | rejected | WIDs 7 and 8 still had 1559 and 1194 errors. Restore WID 1–4 and WID 10 Long hold. |
| Selecting the shifted probe by instantaneous gain corrupts the path estimate | use D.5.2.2 position given the voted start for Long | supported | WID 7 and 8 seed 207 now had zero errors. WID 7 taps narrowed from -6 through 4 to -6 through 0. WID 6 seed 230 went from 196 to zero errors. |

The preamble-ending probe has index 0, so the penultimate frame ends at probe index frames−1. The receiver uses that schedule only on Long. The other interleavers still infer probe variants. No change to the initial frequency estimator, drift model or stream guard.

## Reproduction scripts

Save the following listings as run.py and tail.py in scratch. The two optional trailing numbers select a zero-based partition and partition count. The initial run used the same jobs with partitioning enabled only for full runs.

```python
from concurrent.futures import ThreadPoolExecutor
import subprocess as sp, tempfile, random, re, sys, json, time
rates=[75,150,300,600,1200,1600,3200,4800,6400,8000,9600,12000,16000,2400]
poor=[-1,3,5,7,10,11,14,19,23,27,31,None,None,11]
awgn=[-6,-3,0,3,5,6,9,13,16,19,21,24,30,6]
def run(job):
    w,ch,snr,s,extra=job
    t=time.time()
    data=random.Random(10000+100*w+s).randbytes(rates[w]*75)
    with tempfile.TemporaryDirectory(dir='.') as d:
        def call(name,*args):
            return sp.run(['build/bin/m110d_'+name,*map(str,args)],input=data if name=='tx' else None,stdout=sp.PIPE,stderr=sp.PIPE,check=True).stdout
        call('tx','--wid',w,'--interleaver','long','--superframes',20,'--rate',9600,'--lead',1,'--tail',1,'-o',d+'/t.wav')
        call('chan','--preset',ch,'--snr',snr,'--seed',s,*extra.split(),d+'/t.wav',d+'/c.wav')
        out=dict(line.split(b'=',1) for line in call('rx','-v',d+'/c.wav').splitlines() if b'=' in line)
        rx=re.sub(rb'\\x([0-9a-fA-F]{2})',lambda m:bytes([int(m[1],16)]),out.get(b'text',b''))
        sync=all(out.get(k.encode())==str(v).encode() for k,v in dict(acquired=1,wid_checksum='ok',wid=w,interleaver='long',constraint_length=7).items())
        n=min(len(rx),len(data))
        err=(int.from_bytes(rx[:n],'big')^int.from_bytes(data[:n],'big')).bit_count()
        print(json.dumps(dict(w=w,ch=ch,snr=snr,s=s,extra=extra,bits=8*len(data),err=err,missing=8*(len(data)-n),excess=8*(len(rx)-n),sync=sync,eom=out.get(b'eom')==b'1',seconds=round(time.time()-t,2))),flush=True)
mode=sys.argv[1]
jobs=[(3,'poor',7,102,'')] if mode=='base' else [(w,c,a[w],s,'') for c,a,n in [('poor',poor,30),('awgn',awgn,6)] for s in (range(201,201+n) if mode=='full' else [102]) for w in range(14) if a[w]!=None]
if mode=='full':
    jobs += [(10,'poor',30,201,'--foff '+f) for f in ['75','-75']]+[(10,'awgn',24,s,'--sweep 75:3.5') for s in range(201,207)]
if mode in ("full","screen") and len(sys.argv)>2: jobs=jobs[int(sys.argv[2])::int(sys.argv[3])]
with ThreadPoolExecutor(8) as pool: list(pool.map(run,jobs))
```

```python
import subprocess as sp,select
from pathlib import Path
for w in (1,3,5,10,13):
    for marker in (True,False):
        sp.run(['build/bin/m110d_tx','--wid',str(w),'--interleaver','long','--superframes','20','--rate','9600','--lead','1','--tail','20','--text','final',*([] if marker else ['--no-eom']),'-o','tail.wav'],check=True,stdout=sp.DEVNULL)
        wave=Path('tail.wav').read_bytes()
        with sp.Popen(['build/bin/m110d_rx','--stream'],stdin=sp.PIPE,stdout=sp.PIPE) as p:
            p.stdin.write(wave[:-19200])
            p.stdin.flush()
            ready=bool(select.select([p.stdout],[],[],30)[0])
            out=p.communicate(wave[-19200:])[0]
            r=dict(line.split(b'=',1) for line in out.splitlines() if b'=' in line)
            ok=ready and p.returncode==0 and out.count(b'message=')==1 and r.get(b'eom')==str(int(marker)).encode() and r.get(b'text',b'').rstrip() == b'final' + (b'' if marker else b'\\x00'*(int(r[b'bf'])//8-5)) and b'stream_note' not in r
            print(w,marker,ready,r.get(b'bytes'),r.get(b'stream_end_s'),ok,flush=True)
            assert ok
```

## Measurement detail

The following table counts compared errors plus missing and excess bits. Early means a short payload, including acquisition failure. Screen verdicts check the error and length thresholds only. The first full matrix used the loop and cutoff commit. The final matrix appears in report.md.

### Base

|WID|IL|Channel|dB|Seed(s)|min|Bits|Errors|BER|Early|Result|
|---|---|---|---|---|---|---|---|---|---|---|
| 3 |Long| poor  | 7 | 102 | 10 | 360000 | 257600 | 0.71556 | 1 | FAILS |

### First screen

|WID|IL|Channel|dB|Seed(s)|min|Bits|Errors|BER|Early|Result|
|---|---|---|---|---|---|---|---|---|---|---|
| 0 |Long| awgn  | -6 | 102 | 10 | 45000 | 0 | 0 | 0 | MEETS |
| 1 |Long| awgn  | -3 | 102 | 10 | 90000 | 0 | 0 | 0 | MEETS |
| 2 |Long| awgn  | 0 | 102 | 10 | 180000 | 0 | 0 | 0 | MEETS |
| 3 |Long| awgn  | 3 | 102 | 10 | 360000 | 0 | 0 | 0 | MEETS |
| 4 |Long| awgn  | 5 | 102 | 10 | 720000 | 0 | 0 | 0 | MEETS |
| 5 |Long| awgn  | 6 | 102 | 10 | 960000 | 0 | 0 | 0 | MEETS |
| 6 |Long| awgn  | 9 | 102 | 10 | 1920000 | 0 | 0 | 0 | MEETS |
| 7 |Long| awgn  | 13 | 102 | 10 | 2880000 | 0 | 0 | 0 | MEETS |
| 8 |Long| awgn  | 16 | 102 | 10 | 3840000 | 0 | 0 | 0 | MEETS |
| 9 |Long| awgn  | 19 | 102 | 10 | 4800000 | 0 | 0 | 0 | MEETS |
| 10 |Long| awgn  | 21 | 102 | 10 | 5760000 | 0 | 0 | 0 | MEETS |
| 11 |Long| awgn  | 24 | 102 | 10 | 7200000 | 0 | 0 | 0 | MEETS |
| 12 |Long| awgn  | 30 | 102 | 10 | 9600000 | 0 | 0 | 0 | MEETS |
| 13 |Long| awgn  | 6 | 102 | 10 | 1440000 | 0 | 0 | 0 | MEETS |
| 0 |Long| poor  | -1 | 102 | 10 | 45000 | 0 | 0 | 0 | MEETS |
| 1 |Long| poor  | 3 | 102 | 10 | 90000 | 0 | 0 | 0 | MEETS |
| 2 |Long| poor  | 5 | 102 | 10 | 180000 | 0 | 0 | 0 | MEETS |
| 3 |Long| poor  | 7 | 102 | 10 | 360000 | 0 | 0 | 0 | MEETS |
| 4 |Long| poor  | 10 | 102 | 10 | 720000 | 0 | 0 | 0 | MEETS |
| 5 |Long| poor  | 11 | 102 | 10 | 960000 | 0 | 0 | 0 | MEETS |
| 6 |Long| poor  | 14 | 102 | 10 | 1920000 | 14 | 7.2917e-06 | 0 | MEETS |
| 7 |Long| poor  | 19 | 102 | 10 | 2880000 | 0 | 0 | 0 | MEETS |
| 8 |Long| poor  | 23 | 102 | 10 | 3840000 | 0 | 0 | 0 | MEETS |
| 9 |Long| poor  | 27 | 102 | 10 | 4800000 | 0 | 0 | 0 | MEETS |
| 10 |Long| poor  | 31 | 102 | 10 | 5760000 | 21 | 3.6458e-06 | 0 | MEETS |
| 13 |Long| poor  | 11 | 102 | 10 | 1440000 | 0 | 0 | 0 | MEETS |

### First full matrix

|WID|IL|Channel|dB|Seed(s)|min|Bits|Errors|BER|Early|Result|
|---|---|---|---|---|---|---|---|---|---|---|
| 0 |Long| awgn  | -6 | 201–206 | 60 | 270000 | 0 | 0 | 0 | MEETS |
| 1 |Long| awgn  | -3 | 201–206 | 60 | 540000 | 0 | 0 | 0 | MEETS |
| 2 |Long| awgn  | 0 | 201–206 | 60 | 1080000 | 0 | 0 | 0 | MEETS |
| 3 |Long| awgn  | 3 | 201–206 | 60 | 2160000 | 0 | 0 | 0 | MEETS |
| 4 |Long| awgn  | 5 | 201–206 | 60 | 4320000 | 0 | 0 | 0 | MEETS |
| 5 |Long| awgn  | 6 | 201–206 | 60 | 5760000 | 0 | 0 | 0 | MEETS |
| 6 |Long| awgn  | 9 | 201–206 | 60 | 11520000 | 0 | 0 | 0 | MEETS |
| 7 |Long| awgn  | 13 | 201–206 | 60 | 17280000 | 0 | 0 | 0 | MEETS |
| 8 |Long| awgn  | 16 | 201–206 | 60 | 23040000 | 0 | 0 | 0 | MEETS |
| 9 |Long| awgn  | 19 | 201–206 | 60 | 28800000 | 0 | 0 | 0 | MEETS |
| 10 |Long| awgn  | 21 | 201–206 | 60 | 34560000 | 0 | 0 | 0 | MEETS |
| 11 |Long| awgn  | 24 | 201–206 | 60 | 43200000 | 0 | 0 | 0 | MEETS |
| 12 |Long| awgn  | 30 | 201–206 | 60 | 57600000 | 0 | 0 | 0 | MEETS |
| 13 |Long| awgn  | 6 | 201–206 | 60 | 8640000 | 0 | 0 | 0 | MEETS |
| 10 |Long| awgn --sweep 75:3.5 | 24 | 201–206 | 60 | 34560000 | 20302571 | 0.58746 | 4 | FAILS |
| 0 |Long| poor  | -1 | 201–230 | 300 | 1350000 | 0 | 0 | 0 | MEETS |
| 1 |Long| poor  | 3 | 201–230 | 300 | 2700000 | 47277 | 0.01751 | 3 | FAILS |
| 2 |Long| poor  | 5 | 201–230 | 300 | 5400000 | 161664 | 0.029938 | 1 | FAILS |
| 3 |Long| poor  | 7 | 201–230 | 300 | 10800000 | 313960 | 0.02907 | 1 | FAILS |
| 4 |Long| poor  | 10 | 201–230 | 300 | 21600000 | 673801 | 0.031194 | 1 | FAILS |
| 5 |Long| poor  | 11 | 201–230 | 300 | 28800000 | 0 | 0 | 0 | MEETS |
| 6 |Long| poor  | 14 | 201–230 | 300 | 57600000 | 961744 | 0.016697 | 1 | FAILS |
| 7 |Long| poor  | 19 | 201–230 | 300 | 86400000 | 572 | 6.6204e-06 | 0 | MEETS |
| 8 |Long| poor  | 23 | 201–230 | 300 | 115200000 | 1751 | 1.52e-05 | 0 | FAILS |
| 9 |Long| poor  | 27 | 201–230 | 300 | 144000000 | 55 | 3.8194e-07 | 0 | MEETS |
| 10 |Long| poor  | 31 | 201–230 | 300 | 172800000 | 455 | 2.6331e-06 | 0 | MEETS |
| 13 |Long| poor  | 11 | 201–230 | 300 | 43200000 | 52 | 1.2037e-06 | 0 | MEETS |
| 10 |Long| poor --foff -75 | 30 | 201 | 10 | 5760000 | 24 | 4.1667e-06 | 0 | MEETS |
| 10 |Long| poor --foff 75 | 30 | 201 | 10 | 5760000 | 69 | 1.1979e-05 | 0 | MEETS |

### Final screen

|WID|IL|Channel|dB|Seed(s)|min|Bits|Errors|BER|Early|Result|
|---|---|---|---|---|---|---|---|---|---|---|
| 0 |Long| awgn  | -6 | 102 | 10 | 45000 | 0 | 0 | 0 | MEETS |
| 1 |Long| awgn  | -3 | 102 | 10 | 90000 | 0 | 0 | 0 | MEETS |
| 2 |Long| awgn  | 0 | 102 | 10 | 180000 | 0 | 0 | 0 | MEETS |
| 3 |Long| awgn  | 3 | 102 | 10 | 360000 | 0 | 0 | 0 | MEETS |
| 4 |Long| awgn  | 5 | 102 | 10 | 720000 | 0 | 0 | 0 | MEETS |
| 5 |Long| awgn  | 6 | 102 | 10 | 960000 | 0 | 0 | 0 | MEETS |
| 6 |Long| awgn  | 9 | 102 | 10 | 1920000 | 0 | 0 | 0 | MEETS |
| 7 |Long| awgn  | 13 | 102 | 10 | 2880000 | 0 | 0 | 0 | MEETS |
| 8 |Long| awgn  | 16 | 102 | 10 | 3840000 | 0 | 0 | 0 | MEETS |
| 9 |Long| awgn  | 19 | 102 | 10 | 4800000 | 0 | 0 | 0 | MEETS |
| 10 |Long| awgn  | 21 | 102 | 10 | 5760000 | 0 | 0 | 0 | MEETS |
| 11 |Long| awgn  | 24 | 102 | 10 | 7200000 | 0 | 0 | 0 | MEETS |
| 12 |Long| awgn  | 30 | 102 | 10 | 9600000 | 0 | 0 | 0 | MEETS |
| 13 |Long| awgn  | 6 | 102 | 10 | 1440000 | 0 | 0 | 0 | MEETS |
| 0 |Long| poor  | -1 | 102 | 10 | 45000 | 0 | 0 | 0 | MEETS |
| 1 |Long| poor  | 3 | 102 | 10 | 90000 | 0 | 0 | 0 | MEETS |
| 2 |Long| poor  | 5 | 102 | 10 | 180000 | 0 | 0 | 0 | MEETS |
| 3 |Long| poor  | 7 | 102 | 10 | 360000 | 0 | 0 | 0 | MEETS |
| 4 |Long| poor  | 10 | 102 | 10 | 720000 | 0 | 0 | 0 | MEETS |
| 5 |Long| poor  | 11 | 102 | 10 | 960000 | 0 | 0 | 0 | MEETS |
| 6 |Long| poor  | 14 | 102 | 10 | 1920000 | 18 | 9.375e-06 | 0 | MEETS |
| 7 |Long| poor  | 19 | 102 | 10 | 2880000 | 4 | 1.3889e-06 | 0 | MEETS |
| 8 |Long| poor  | 23 | 102 | 10 | 3840000 | 0 | 0 | 0 | MEETS |
| 9 |Long| poor  | 27 | 102 | 10 | 4800000 | 4 | 8.3333e-07 | 0 | MEETS |
| 10 |Long| poor  | 31 | 102 | 10 | 5760000 | 21 | 3.6458e-06 | 0 | MEETS |
| 13 |Long| poor  | 11 | 102 | 10 | 1440000 | 3 | 2.0833e-06 | 0 | MEETS |

### Diagnostic replays

|Change|WID|IL|Channel|dB|Seed|Min|Bits|Errors|BER|Early|Result|
|---|---|---|---|---|---|---|---|---|---|---|---|
|Initial diagnostic replay| 1 |Long| poor  | 3 | 206 | 10 | 90000 | 45387 | 0.5043 | 1 | FAILS |
|Initial diagnostic replay| 7 |Long| poor  | 19 | 207 | 10 | 2880000 | 546 | 0.00018958 | 0 | FAILS |
|Initial diagnostic replay| 8 |Long| poor  | 23 | 207 | 10 | 3840000 | 1730 | 0.00045052 | 0 | FAILS |
|Initial diagnostic replay| 1 |Long| poor  | 3 | 209 | 10 | 90000 | 938 | 0.010422 | 1 | FAILS |
|Initial diagnostic replay| 2 |Long| poor  | 5 | 209 | 10 | 180000 | 161664 | 0.89813 | 1 | FAILS |
|Initial diagnostic replay| 3 |Long| poor  | 7 | 209 | 10 | 360000 | 313960 | 0.87211 | 1 | FAILS |
|Initial diagnostic replay| 4 |Long| poor  | 10 | 209 | 10 | 720000 | 673801 | 0.93583 | 1 | FAILS |
|Initial diagnostic replay| 6 |Long| poor  | 14 | 214 | 10 | 1920000 | 961429 | 0.50074 | 1 | FAILS |
|Initial diagnostic replay| 1 |Long| poor  | 3 | 223 | 10 | 90000 | 926 | 0.010289 | 1 | FAILS |
|First block support| 1 |Long| poor  | 3 | 206 | 10 | 90000 | 0 | 0 | 0 | MEETS |
|First block support| 7 |Long| poor  | 19 | 207 | 10 | 2880000 | 1572 | 0.00054583 | 0 | FAILS |
|First block support| 8 |Long| poor  | 23 | 207 | 10 | 3840000 | 1201 | 0.00031276 | 0 | FAILS |
|First block support| 1 |Long| poor  | 3 | 209 | 10 | 90000 | 0 | 0 | 0 | MEETS |
|First block support| 2 |Long| poor  | 5 | 209 | 10 | 180000 | 0 | 0 | 0 | MEETS |
|First block support| 3 |Long| poor  | 7 | 209 | 10 | 360000 | 0 | 0 | 0 | MEETS |
|First block support| 4 |Long| poor  | 10 | 209 | 10 | 720000 | 0 | 0 | 0 | MEETS |
|First block support| 6 |Long| poor  | 14 | 214 | 10 | 1920000 | 961547 | 0.50081 | 1 | FAILS |
|First block support| 1 |Long| poor  | 3 | 223 | 10 | 90000 | 0 | 0 | 0 | MEETS |
|Vote and hold| 6 |Long| poor  | 14 | 214 | 10 | 1920000 | 5 | 2.6042e-06 | 0 | MEETS |
|Vote and hold| 6 |Long| poor  | 14 | 230 | 10 | 1920000 | 196 | 0.00010208 | 0 | FAILS |
|Vote and hold| 7 |Long| poor  | 19 | 207 | 10 | 2880000 | 1559 | 0.00054132 | 0 | FAILS |
|Vote and hold| 8 |Long| poor  | 23 | 207 | 10 | 3840000 | 1194 | 0.00031094 | 0 | FAILS |
|Vote and scheduled probes| 6 |Long| poor  | 14 | 214 | 10 | 1920000 | 5 | 2.6042e-06 | 0 | MEETS |
|Vote and scheduled probes| 6 |Long| poor  | 14 | 230 | 10 | 1920000 | 0 | 0 | 0 | MEETS |
|Vote and scheduled probes| 7 |Long| poor  | 19 | 207 | 10 | 2880000 | 0 | 0 | 0 | MEETS |
|Vote and scheduled probes| 8 |Long| poor  | 23 | 207 | 10 | 3840000 | 0 | 0 | 0 | MEETS |

The diagnostic scripts used the same run function as run.py with the listed WID and seed pairs. The temporary trace also printed support length, probe count, start and peak residual, maximum timing deviation and final fit. One diagnostic script had an unclosed list. It failed before running the modem and was corrected and rerun.

## Closure on 2026-12-14

Root cause confirmed for #243. Fades upset the carrier loop, probe selection and path estimate, and weak fits or a corrupted count then displaced a block boundary or cut the burst short. The two receiver commits address these failure modes. The final matrix, receiver tests and stream checks passed except D.6.5, tracked separately in #244. The WID 3 seed 102 regression is reproducible with run.py base on either revision.

## Compute and diagnostic commands

The issue mirror was used after gh was unavailable. The first push to host 6 was rejected while it was starting. Retrying after readiness succeeded. The following commands show the host lifecycle, with h set to 3, 4 or 6. The initial modem push on 6 used the base revision. Subsequent builds received only the changed header. Each run used one command per host through do-compute run. Hosts were extended once for the additional full pass.

```sh
do-compute budget
do-compute up "$h" --job "110D BER runs" --by fix-243-poor-loop-1214 --size c-8 --ttl 3h
do-compute push "$h" third_party/m110-modem/ /scratch/modem/
do-compute push "$h" "$TMPDIR/run.py" /scratch/
do-compute push "$h" third_party/m110-modem/src/m110d/appd_rx.h /scratch/modem/src/m110d/
do-compute extend "$h" 4h
do-compute run "$h" "python3 run.py full $i 3 > final.jsonl && wc -l final.jsonl"
do-compute pull "$h" /scratch/final.jsonl "$TMPDIR/final$h.jsonl"
do-compute down "$h"
do-compute report
```

For diag.py and check.py insert the corresponding line below immediately before the thread pool in run.py. The diagnostic copies also printed selected verbose output. Neither the extra printing nor the temporary trace was part of a full run.

```python
jobs=[(w,'poor',poor[w],s,'') for w,s in [(1,206),(1,209),(1,223),(2,209),(3,209),(4,209),(6,214),(7,207),(8,207)]]
jobs=[(w,'poor',poor[w],s,'') for w,s in [(6,214),(7,207),(8,207),(6,230)]]
```
