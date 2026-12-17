## Done

**FALSIFIED — the fix preserves every main pass.** Five of 4,047 main passes failed on the branch. The clearest regression is WID 1 Long at 3 dB Poor, seed 20102. Two 200-byte messages without EOM were 0.2 s apart. Main returned two correct padded records of 384 bytes. Both fixes returned one 768-byte record.

**HOLDS — table-SNR Poor delivery on the new seeds.** All 144 ten-minute and eight hour-long bursts returned full length and EOM. Every WID met the BER limit. There were 402 errors in 310,860,000 bits.

**HOLDS — no additional truncation below target on these seeds.** All 32 outputs matched round one by SHA-256. **FALSIFIED — no early ends below target.** WID 1 at 0 dB, seed 20016, lost 11,664 bits on both fixes and 14,736 on main.

**HOLDS — seed 6140 and the earlier reported counts.** The branch passed the stream test. The saved tables reproduced exactly, including 834/896 and all 805 main passes. **NOT ESTABLISHED — independent long AWGN performance.** Only short AWGN files were rerun.

## Changed files

Under `docs/analysis/110d-core-2026-12-14/fix-243/round3/review/` the numbered sets cover shards 0–7.

- `review.md` — verdicts and reproduction
- `journal.md` — hypotheses and evidence
- `prepare.sh` — assemble three builds
- `jobs.py` — burst matrix
- `proof.sh` — builds, tests and bursts
- `end.sh` — message runner
- `ends.py` — file and stream comparisons
- `replay.sh` — WID 1 replay
- `tables.py` — coverage checks and tables
- `summary.py` — pass and overrun counts
- `measurements.md` — all measurement tables
- `tests.log` — main and branch tests
- `audit{0..7}.log` — burst marker scans
- `bursts{0..7}.jsonl` — fade results
- `markers{0..7}.log` — message marker scans
- `end{0..7}.jsonl` — message results
- `replay.jsonl` — three-way replay
- `decode.log` — verbose decode lines

## Tests run and results

Steps 1, 3 and 4 ran in full. Step 2 covered every listed length, WID, gap and EOM setting with eight seeds. Stream tests used Poor and 200-byte messages. Switches used the next WID modulo 14 at the first WID’s SNR. WIDs 11 and 12 used 35 dB Poor as stress cases outside the table.

|Long cases|Runs|Main passes|Fix passes|Lost passes|Fix excess cases|
|---|---:|---:|---:|---:|---:|
|Clean files|896|896|896|0|0|
|AWGN files|896|896|896|0|0|
|Poor files|896|703|788|0|27|
|Same WID pairs|1568|1240|1373|3|54|
|20 s noise tail|224|185|199|0|2|
|Immediate switch|224|127|144|2|22|
|Total|4704|4047|4296|5|105|

|Lost seed|WID|Poor dB|EOM|Gap|Branch failure|
|---|---|---:|---|---|---|
|20102|1|3|No|0.2 s|Merged records|
|20101|11|35|Yes|0.2 s|60 wrong bits in second|
|20107|11|35|Yes|0.2 s|7 wrong bits in second|
|20100|6 to 7|14|No|None|134 wrong bits in second|
|20105|8 to 9|23|No|None|19 wrong bits in second|

**FALSIFIED — no delivery past the end.** Of 105 excess cases, 103 also exceeded length on main. The other two were seed 20102 above and WID 12 seed 20105. That 20,481-byte file returned 40,960 bytes without EOM. Main had bit errors but kept length and EOM.

[Full tables](measurements.md) give SNR, seeds, time, bits, errors, BER and short or excess records by receiver. Errors include missing and extra bits per record. Without EOM the expected length includes block padding. A message pass requires exact bytes, record count and EOM. Below-target verdicts score sync and length. All marker scans were clear.

Branch CTest passed 5/5 in 80.76 s. Main failed only the Poor case of the two new tests. It returned 12,800 of 45,000 bytes without EOM. Main passed stream.

Commands from the repository root follow. Hosts ran concurrently. Each started its message run after its burst shard. Host 8 ran the replay before teardown.

```bash
do-compute budget
git diff a8380346 -- third_party/m110-modem/src
cd docs/analysis/110d-core-2026-12-14/fix-243/round3/review
bash prepare.sh
for n in {1..8}; do
  (
  do-compute up "$n" --job "110D BER runs" --by review-243-round3-1215 --size c-8 --ttl 55m
  bash ../shard.sh "$n" "$((n-1))"
  bash end.sh "$n"
  ) &
done
# During the message runs, about 30 minutes after startup
for n in {1..8}; do do-compute extend "$n" 60m; done
wait
do-compute push 8 replay.sh /scratch/final/
do-compute run 8 'cd final && bash replay.sh'
do-compute pull 8 /scratch/final/results/ ./
grep -H '^stream: decode' trace2010{0..7}-{base,one,fix}.log >decode.log
for n in {1..8}; do do-compute down "$n"; done
do-compute report
python3 -B tables.py > measurements.md
python3 -B summary.py
(cd .. && python3 -B tables.py | diff -u tables.md -)
```

Host 1 ran these tests in `/scratch/final` through `proof.sh`.

```bash
for test in poor stream; do
  python3 -I -B modem/test/110d/long.py build/bin/m110d_tx build/bin/m110d_chan ./base "$test"
done
ctest --test-dir build -L 110d --output-on-failure
```

## Not done or blocked

**NOT ESTABLISHED — which probe decision caused the merge.** Stream mode suppresses probe logging. The replay shows round one already failed. It cannot isolate the restored flip. No receiver source changed. No audio was committed.

## Notes

**HOLDS — bounds and divisors on the reviewed path.** In `src/m110d/appd_rx.h:1666–1675` Long can flip variants again. Lines 1695–1723 guard the full window and compare its mean to half the cutoff. The run rule retains half the required probes rounded down. Long frame counts are positive. Valid fits have more observations than taps. WID 0 uses Walsh. Short messages fill at least one block in `appd_tx.h:126–134`. Only complete blocks reach decoding at `appd_rx.h:1198`.

Eight c-8 hosts used 10.57 host-hours. **$2.68 of $4** was charged. All eight were confirmed destroyed.

### Follow-up items

Keep seed 20102 as a regression. At 31.70 s main had ended at 26.36 s. Both fixes still waited for input. They emitted four blocks near 51.9 s. See `decode.log:185,218,239`. Check whether WID 1 resumes across the next preamble at `appd_rx.h:1725–1734`. Investigate the four second-record errors separately.
