# Reproduction commands

From round3 on the job branch with the repository scratch TMPDIR set.
Use free host numbers only. The five hosts used were 2, 3, 4, 6 and 8.
Start host 2 for tracing first, then the others after the candidate replay.

```bash
do-compute budget
do-compute up 2 --job "110D BER runs" --by fix-243-round3-1214 --size c-8 --ttl 3h
T=$TMPDIR/trace
mkdir -p "$T"
git -C "$(git rev-parse --show-toplevel)" archive --format=tar.gz fc40c529:third_party/m110-modem >"$T/fix.tgz"
git show a8380346:third_party/m110-modem/src/m110d/appd_rx.h >"$T/base.h"
cp ../review/{run.py,stream.py,build.sh} trace.sh "$T/"
do-compute push 2 "$T/" /scratch/
do-compute run 2 'bash trace.sh'
do-compute pull 2 /scratch/trace.log ./
do-compute pull 2 /scratch/trace.jsonl ./
do-compute push 2 "$(git rev-parse --show-toplevel)/third_party/m110-modem/src/m110d/appd_rx.h" /scratch/modem/src/m110d/
do-compute run 2 'cmake --build build -j8 --target m110d_rx && cp build/bin/m110d_rx trace && python3 one.py 2>after.log && cat after.log'
do-compute pull 2 /scratch/after.log ./
for n in 3 4 6 8; do
  do-compute up "$n" --job "110D BER runs" --by fix-243-round3-1214 --size c-8 --ttl 3h &
done
wait
bash prepare.sh
bash shard.sh 2 0 &
bash shard.sh 3 1 &
bash shard.sh 4 2 &
bash shard.sh 6 3 &
bash shard.sh 8 4 &
wait
do-compute push 2 sweep.sh /scratch/final/
do-compute run 2 'cd final && bash sweep.sh'
do-compute push 2 audit-stream.py /scratch/final/
do-compute run 2 'cd final && python3 audit-stream.py >results/markers.log && cat results/markers.log'
do-compute pull 2 /scratch/final/results/ ./
for n in 3 6 8 4 2; do do-compute down "$n"; done
do-compute report
python3 -B tables.py >tables.md
```

The first staging attempt archived from a subdirectory and produced an empty
archive. The harness now archives from the repository root. The first CTest
build included m110a_server and missed m110_lan. On host 2 the recovery was
`cmake --build build -j8 --target m110_lan` followed by
`ctest --test-dir build -L 110d` before resuming at the audit. Both runs are
in tests.log. proof.sh includes the corrected prerequisite. Each host was
destroyed after its results were pulled.

The harness generates the exact per-burst argv from ../review/run.py and
../review/stream.py with prepare.sh. Long payloads use Python Random with
24300000 + 10000 × WID + channel seed. audit.py scans for 0x4B65A5B2 at
every bit position including the join with EOM. Empty audit logs indicate
no repairs. The stream scan is separate. Each review case uses the original
seed and payload, including the no-EOM padded comparison. The additional
seeds use two 200-byte messages without EOM. The 21 dB sweep is ancillary.
sweep.sh reruns all six seeds at the required 24 dB.

In tables.md, time sums payload minutes. Errors count wrong, missing and
excess bits. Early means fewer bytes than sent. Long BER cells require
sync, BER ≤ 1e-5 and no early ending. Offset rows judge sync and exact
length only. Pair rows judge equality of SHA-256 over complete receiver
stdout on identical inputs, irrespective of decoded BER. Stream rows
judge preservation of baseline passes, including message count, payload
and EOM. Review cases include clean and Poor, file and stream, with stream
gaps 0.2, 0.6 and 2 seconds. Extra cases use 0.1 through 0.4 seconds.
