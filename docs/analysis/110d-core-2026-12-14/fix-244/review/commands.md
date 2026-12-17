# Reproduction

Use the worktree root at the review commit. Reserve only free hosts.
These commands combine file transfers. The review pushed messages.py and tests.sh
separately where needed. Only host scratch copies change.

```bash
do-compute budget
do-compute list
M=third_party/m110-modem
F=docs/analysis/110d-core-2026-12-14/fix-244
R=$F/review
mkdir -p "$TMPDIR/proof"
git archive 07458c39:$M | gzip >"$TMPDIR/proof/fix.tgz"
git show a7a9d866:$M/src/m110d/appd_rx.h >"$TMPDIR/proof/base.h"
cp "$F"/{build.sh,run.py,jobs.py,traffic.py} "$R"/{setup.sh,check.py,messages.py,tests.sh,control.py} "$TMPDIR/proof/"
start_host() {
    do-compute up "$1" --job "110D BER runs" --by review-244-build-1215 --size c-8 --ttl "$2" &&
    do-compute push "$1" "$TMPDIR/proof/" /scratch/check/ &&
    do-compute run "$1" 'cd check && bash setup.sh >setup.log 2>&1'
}
measure() {
    do-compute run "$1" "cd check && python3 $3 >raw/$2.jsonl 2>raw/$2.time" &&
    do-compute pull "$1" /scratch/check/raw/ "$R/raw/"
}
```

Run each host's lines in sequence. Hosts run concurrently. Start 10 first.
Host 9 became available after the first pilots. Recheck availability and
expiry before use. All times in .time files are wall and child CPU seconds.

```bash
start_host 10 45m
measure 10 pilot 'check.py random 0 8'
measure 10 random 'check.py random 8 120'
do-compute extend 10 42m
measure 10 msg10 'messages.py 72 120'

start_host 1 65m
measure 1 hour 'check.py hour 0 3'
measure 1 offsetP 'check.py offset 0 2'
measure 1 offset1 'check.py offset 2 8'
do-compute run 1 'cd check && (time python3 -I -B modem/test/110d/long.py build/bin/m110d_tx build/bin/m110d_chan ./base sweep) >raw/testPilot.txt 2>&1; tail -8 raw/testPilot.txt'
do-compute run 1 'cd check && bash tests.sh >raw/tests.txt 2>&1; tail -20 raw/tests.txt'
do-compute pull 1 /scratch/check/raw/ "$R/raw/"
do-compute extend 1 42m
measure 1 msg1 'messages.py 120 168'

start_host 2 65m
measure 2 screen2 'check.py screen 17 4680 3'
measure 2 msg2 'messages.py 204 228'

start_host 3 65m
measure 3 screen3 'check.py screen 18 4680 3'
do-compute run 3 'cd check && python3 control.py >raw/control.txt'
measure 3 msg3 'messages.py 228 252'

start_host 4 65m
measure 4 msgP 'messages.py 0 8'
measure 4 msg4 'messages.py 8 72'

start_host 5 65m
measure 5 screenP 'check.py screen 0 16'
measure 5 screen5 'check.py screen 16 4680 3'
measure 5 msg5 'messages.py 168 204'

start_host 6 65m
measure 6 poorP 'check.py poor 0 8'
measure 6 poor6 'check.py poor 8 64'

start_host 9 65m
measure 9 poor9 'check.py poor 64 120'
```

At about 26 minutes on hosts 2 through 6, reset their expiries in sequence.
Pull before deletion. Do this for each host started, including after failure.

```bash
for n in 2 3 4 5 6; do do-compute extend "$n" 42m; done
do-compute pull "$n" /scratch/check/raw/ "$R/raw/"
do-compute down "$n"
(cd "$R" && python3 tables.py >tables.md)
```

## Pilot sizing

|Step|Pilot|Child CPU seconds|Projected CPU seconds|
|---|---|---:|---:|
|Sweep|8 random pairs|715|18776|
|Detection|16 bursts|128|37440|
|Poor|8 pairs|3193|47895|
|Stream|24 pairs|2541|80042|
|Offset|2 pairs|390|1560|
|Regression|Base sweep|7.77|70 at nine similar tests|

Code inspection needs no host. Pilots count toward each matrix. The base sweep
pilot was repeated in tests.sh. See raw/tests.txt for actual CTest times.
The host map was 1 through 6, 10, then 9 once free. Each down confirmed
deletion at $0.25. No audio was pulled.

The harness reuses run.py and traffic.py from the parent directory.
check.py selects both binaries, passes the requested SNR, and reads marker
counts from stderr on the screen. setup.sh changes only the initial direction
in a scratch channel build. The falling triangle has the same reflection
rules. The original files are restored before CTest. The final binary is
compared with the restored build. The uniform phase is in [0,300) Hz of
travel. The start is 75 minus the absolute distance from 150. Travel at
or above 150 starts falling. The one-second lead counts toward travel.
The stream harness scans each payload for EOM and rejects a collision
across the appended marker. The burst harness flips the leading zero of a
collision and scans again. Fixed repository regressions keep their own seeds.
