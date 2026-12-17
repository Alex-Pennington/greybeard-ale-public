## Done

**FALSIFIED — Long stream separation regressed.** WID 2, Poor 5 dB, seed 6140, two 200-byte messages without EOM, 0.2 s apart. Base returned two correct 384-byte padded messages. Fix returned 768 bytes once. Removing either the grid change or the end rule restored both messages. The 0.6 s and 2 s gaps passed.

**HOLDS — Table D-LXIV on marker-free payloads.** All 12 Poor and 14 AWGN cells met the BER limit. **FALSIFIED — zero early endings on arbitrary payloads.** One random payload contained EOM. The receiver correctly stopped there under D.5.4.5.1. No receiver source changed.

## Changed files

All paths are under `docs/analysis/110d-core-2026-12-14/fix-243/review/`.

- `review.md` — verdicts and measurements.
- `journal.md` — hypotheses and cause.
- `tables.md` — full result tables.
- `tables.py` — table generation and coverage checks.
- `reproduce.sh` — compute commands and teardown.
- `build.sh` — paired Release builds.
- `next.sh` — remaining test commands.
- `run.py` — payloads and BER trials.
- `audit.py` — marker scan and control.
- `bench.py` — outside transmitter comparison.
- `matrix.sh` — repository matrix.
- `stream.py` — file, stream and replay tests.
- `drop.py` — six scratch builds.
- `bench.jsonl` — initial outside scores.
- `details.jsonl` — changed fields by file.
- `base.csv` — base matrix.
- `fix.csv` — fix matrix.
- `first3.jsonl` — host 3 initial trials.
- `first4.jsonl` — host 4 initial trials.
- `first6.jsonl` — host 6 initial trials.
- `hour3.jsonl` — host 3 hour bursts.
- `hour4.jsonl` — host 4 hour bursts.
- `hour6.jsonl` — host 6 hour bursts.
- `white3.jsonl` — host 3 AWGN.
- `white4.jsonl` — host 4 AWGN.
- `white6.jsonl` — host 6 AWGN.
- `stream3.jsonl` — host 3 streams.
- `stream4.jsonl` — host 4 streams.
- `stream6.jsonl` — host 6 streams.
- `drops3.jsonl` — host 3 ablations.
- `drops4.jsonl` — host 4 ablations.
- `drops6.jsonl` — host 6 ablations.
- `audit3.log` — no marker.
- `audit4.log` — marker position.
- `audit6.log` — no marker.
- `controls3.jsonl` — no control needed.
- `controls4.jsonl` — one-bit control.
- `controls6.jsonl` — no control needed.
- `replay.jsonl` — regression and default stream limit.

## Tests run and results

[Full measurement tables](tables.md) and [exact commands](reproduce.sh) accompany this report. The replay script groups the commands by host. The original run staged scripts in phases. All builds and modem runs used do-compute. The base build used the a8380346 header. That was the only receiver source difference from 60e0f7e4.

|Test|Verdict|Measurement|
|---|---|---|
|Poor Long, 5001–5030|FALSIFIED raw|359/360 full. WID 6 had 147489 errors in 57600000 bits including 147472 missing. BER 0.00256057.|
|Poor Long, one-bit control|HOLDS|Seed 5008 contained EOM at bit 1772532. Flipping its first bit gave zero errors on replay. WID 6 then had 17 errors, BER 2.95e-7. Worst cell was WID 10 at 2.48e-6.|
|Poor Long, 5101–5105|HOLDS|35 hour-long bursts. No early ends. Worst cell was WID 10 at 573/172800000, BER 3.32e-6.|
|AWGN Long, 5601–5606|HOLDS|84 ten-minute bursts. Zero errors in 238770000 bits. No early ends.|
|D.6.4 WID 10 Long, Poor 30 dB|HOLDS|Eight five-minute bursts per sign. All acquired and returned full length with EOM. +75 Hz had 107 errors and −75 Hz had 97. No BER limit applies.|
|D.5.2.2 and outside files|HOLDS on this set|60/60 passed both builds. No payload or EOM change. Only eq_snr_db changed on rows 7, 11, 15, 19, 23, 27, 31, 35, 39, 43, 47, 51, 55–59. Row 60 changed eq_snr_db and probe_quality.|
|Non-Long equality|HOLDS|123 supported ten-minute pairs. All stdout hashes matched across clean, AWGN and Poor.|
|Clean Long|HOLDS|14/14 exact with EOM on both builds.|
|D.6.2 static Long|HOLDS|WIDs 2, 10 and 12 at 50 dB. Both builds passed all nine ten-minute trials with zero errors.|
|channel.py --matrix all|HOLDS for equality|Identical CSVs. Both passed text and ID on 990/1030 trials across 72 distinct labels.|
|Short messages|FALSIFIED on Poor|Both passed all 448 clean cases. Poor exact passes, base/fix out of 112 each, were 89/98 file, 82/94 at 0.2 s, 82/96 at 0.6 s and 83/97 at 2 s. One new failure.|
|15-minute Poor stream|HOLDS with 960 s limit|WID 10 at 31 dB. Both emitted once with EOM and 33 errors in 8640000 bits. Both cut at 156672 bytes with the default 120 s limit.|

The file and stream checks used 26 bytes, 200 bytes and one byte either side of a Long block. Both EOM settings were tested. Without EOM the comparison includes zero fill. WIDs 11 and 12 used 35 dB Poor for regression only. Table D-LXIV has no Poor target for them.

**FALSIFIED — all six changes are needed on this screen.** Each build decoded the same 40 ten-minute bursts on seeds 5501–5508. The full fix had eight errors on WID 13 and zero elsewhere.

|Change in third_party/m110-modem/src/m110d/appd_rx.h|Failed WIDs when removed|Early|
|---|---|---|
|1 Vote, 911|5, 7, 13|3|
|2 Loop, 1313|3, 5, 7, 13|8|
|3 Probe grid, 1334–1357|5, 7|0|
|4 Minimum support, 1476|None|0|
|5 Disable flip, 1666|None|0|
|6 End rule, 1696–1709|3|3|

Dropping 4 preserved error counts. Dropping 5 also preserved all 40 stdout hashes. The grid counts the preamble probe first at line 1307. This puts the shifted probe after the penultimate data block.

From the review directory, `for p in *.sh; do bash -n "$p" || exit; done`, `cmp base.csv fix.csv` and `python3 -B tables.py | cmp - tables.md` passed.

## Not done or blocked

**NOT ESTABLISHED** for WID 0 Ultra-short. No such interleaver exists in appd_tables.h:168–169. The screen cannot establish that changes 4 and 5 are redundant on other inputs. The outside files establish interoperability on those examples only.

## Notes

`do-compute report` confirmed all hosts stopped. Host 3 cost $1.01, host 4 cost $1.07 and host 6 cost $0.99. **Total $3.07 of $10.** No audio was committed.

### Follow-up items

Keep seed 6140 as a stream regression. Investigate reacquisition after a short gap without EOM. Reverting either implicated change alone breaks Poor BER. See [the journal](journal.md).
