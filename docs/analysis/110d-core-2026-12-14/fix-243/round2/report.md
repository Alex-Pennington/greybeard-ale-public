## Done

**Blocked during step 1.** Keep change 4 at `appd_rx.h:1476`. Without it, WID 3 seed 209 lost 310,848 bits. Removing change 5 at line 1666 preserved all 360 stdout hashes and all 896 short-case scores. Seed 6140 still merged two messages. No receiver changes.

## Changed files

Under `docs/analysis/110d-core-2026-12-14/fix-243/round2/`

- `journal.md` — hypotheses and reproduction
- `prepare.sh` — generate harness from review
- `shard.sh` — build and run one shard
- `poor.jsonl` — paired BER results
- `stream.jsonl` — file and stream scores
- `tables.py` — coverage checks and aggregation
- `report.md` — results and blocker

## Tests run and results

Long K=7, 20 superframes, 30 ten-minute bursts per row. Errors include missing and excess bits. Full is 90530e05, −4 and −5 each revert one change. Short cases require exact padded or EOM-delimited output and message count. Base is a8380346. Short seeds 6101–6324 cover WIDs 0–13 at review SNRs.

|WID|IL|Channel|dB|Seeds|min|Bits|Errors full / −5|BER|Early|Result|Errors −4|BER −4|Early −4|Result −4|
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
|1|Long|Poor|3|201–230|300|2700000|0|0|0|MEETS|1036|0.000384|1|FAILS|
|2|Long|Poor|5|201–230|300|5400000|0|0|0|MEETS|320875|0.0594|2|FAILS|
|3|Long|Poor|7|201–230|300|10800000|0|0|0|MEETS|313865|0.0291|1|FAILS|
|4|Long|Poor|10|201–230|300|21600000|0|0|0|MEETS|673467|0.0312|1|FAILS|
|6|Long|Poor|14|201–230|300|57600000|18|3.13e-07|0|MEETS|18|3.13e-07|0|MEETS|
|8|Long|Poor|23|201–230|300|115200000|0|0|0|MEETS|0|0|0|MEETS|
|1|Long|Poor|3|6501–6530|300|2700000|0|0|0|MEETS|71|2.63e-05|0|FAILS|
|2|Long|Poor|5|6501–6530|300|5400000|0|0|0|MEETS|180000|0.0333|1|FAILS|
|3|Long|Poor|7|6501–6530|300|10800000|0|0|0|MEETS|0|0|0|MEETS|
|4|Long|Poor|10|6501–6530|300|21600000|0|0|0|MEETS|0|0|0|MEETS|
|6|Long|Poor|14|6501–6530|300|57600000|8|1.39e-07|0|MEETS|18|3.13e-07|0|MEETS|
|8|Long|Poor|23|6501–6530|300|115200000|28|2.43e-07|0|MEETS|36|3.13e-07|0|MEETS|

|Long channel|Gap (s)|Cases|Base exact|Full / −5 exact|−4 exact|
|---|---|---|---|---|---|
|Clean|File|112|112|112|112|
|Clean|0.2|112|112|112|112|
|Clean|0.6|112|112|112|112|
|Clean|2|112|112|112|112|
|Poor|File|112|89|98|97|
|Poor|0.2|112|82|94|92|
|Poor|0.6|112|82|96|96|
|Poor|2|112|83|97|96|

Equivalent replay from round2. Host 2 ran the commands in shard.sh directly. The other four ran concurrently. All builds and modem tests ran remotely.

```bash
do-compute budget
bash prepare.sh
for pair in '2 0' '3 1' '4 2' '6 3' '8 4'; do bash shard.sh $pair & done
wait
for n in 2 3 4 6 8; do
  for t in poor stream; do
    do-compute pull "$n" "/scratch/$t.jsonl" "$TMPDIR/$t$n.jsonl"
  done
done
cat "$TMPDIR"/poor[23468].jsonl > poor.jsonl
cat "$TMPDIR"/stream[23468].jsonl > stream.jsonl
for n in 2 3 4 6 8; do do-compute down "$n" & done
wait
do-compute report | grep fix-243-round2
python3 -B tables.py
```

Coverage and equality assertions passed. All five hosts stopped. Aggregate cost **$3.24 of $8**.

## Not done or blocked

The review transfers the 60 bench files from `~/claude/interop-110D-AppD-2026-09-08/`. The worker rules prohibit reading there. I requested an exception and received no approval. No permitted copy was found. I stopped before deciding change 5 or proceeding to the stream fix, regression tests, final measurements, CTest, self-tests and modem documentation.

## Notes

### Follow-up items

Seed 6140 was the only new failure against base in the 896 cases. At 0.2 s base returned two correct 384-byte messages. All three other builds returned one 768-byte message. D.6.5 remains unmeasured this round under #244.
