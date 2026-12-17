# Reproduction

Run from docs/analysis/110d-core-2026-12-14/fix-244 in this branch.
Only use free host numbers. The map below records the slots as they became
available, including the reuse of slots after other jobs released them.
The original replay used the receiver commit before the CTest additions.
For the first two shards the test fixture correction was pushed to host 9
before CTest. The receiver, transmitter and simulator were unchanged.
Preparing from the finished branch includes the corrected tests directly.

```bash
do-compute budget
bash prepare.sh
do-compute up 9 --job "110D BER runs" --by fix-244-build-1215 --size c-8 --ttl 2h
do-compute up 10 --job "110D BER runs" --by fix-244-build-1215 --size c-8 --ttl 2h
do-compute push 9 "$TMPDIR/proof/" /scratch/check/
do-compute run 9 'cd check && bash build.sh >build.log 2>&1 && bash replay.sh && cat replay.jsonl'
do-compute pull 9 /scratch/check/replay.jsonl ./
do-compute pull 9 /scratch/check/trace.log ./
bash shard.sh 9 0 &
first=$!
bash shard.sh 10 1 &
second=$!
wait "$first"
do-compute push 9 limit.py /scratch/final/
do-compute run 9 'cd final && python3 limit.py >results/limit.jsonl 2>results/limit.log'
do-compute pull 9 /scratch/final/results/ ./
do-compute down 9
do-compute extend 10 65m
for pair in 7:2 1:3 2:4 3:5 4:6 5:7 6:8 8:9; do
    n=${pair%:*}
    i=${pair#*:}
    do-compute up "$n" --job "110D BER runs" --by fix-244-build-1215 --size c-8 --ttl 100m || exit 1
    (bash shard.sh "$n" "$i" && do-compute down "$n") &
done
wait "$second"
do-compute down 10
wait
do-compute report | grep fix-244-build-1215
python3 tables.py >tables.md
```

The original launches checked availability and result counts before teardown.
The commands above assume successful starts and transfers. On failure pull
available results and destroy each job-owned host.

* prepare.sh packages the final source and extracts the base receiver.
* shard.sh stages the package, calls proof.sh and pulls raw results only.
* build.sh builds both receivers with the same CMake Release configuration.
* proof.sh contains the exact self-test, regression, CTest and worker commands.
* jobs.py defines the schedule. run.py contains the complete TX, channel
  and RX argument lists. It scans payload bits including the marker boundary,
  flips the first bit of each collision and rescans. Each pair shares audio.
  The raw sha field hashes stdout and payload hashes the decoded bytes.
* traffic.py selects the review sweep jobs with original seeds and repeats
  the clean and Poor matrix with fresh seeds. It rejects colliding payloads.
  The two long stream jobs use a 960-second message ceiling. Each result
  stores the record count, per-message length-penalized bit errors, received
  bytes, EOM, exact pass, stream note and expected lengths.
* replay.sh isolates seed 15392 with verbose header and stream diagnostics.
* limit.py extends the rate series after 16 Hz/s still met the BER target.
