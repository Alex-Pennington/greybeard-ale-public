# #243 independent review, 2026-12-14

Symptom under test. Long may stop inside a fade or merge adjacent messages.
Reproduce with prepare.sh and the shard commands in review.md.

|Hypothesis|Checked via|Result|Evidence|
|---|---|---|---|
|Window overruns probe list|Read loop guards|Rejected|appd_rx.h 1705–1708|
|Mean uses full cutoff|Compare sum with window length|Rejected|appd_rx.h 1708|
|A fade cuts a table burst|152 new Poor bursts|Rejected for these seeds|measurements.md|
|The new rule loses data below target|Compare 32 stdout hashes to round one|All identical|bursts0–7.jsonl|
|The WID 1 merge began in round three|Verbose replay of 20100–20107|Rejected. Both fixes merge 20102|decode.log 185, 218, 239|
|A WID 1 resume overrides a candidate cut|Read appd_rx.h 1725–1734|Possible. Stream hides probe fits|appd_stream.h 239|

Reproduction. Run replay.sh after end.sh on host 8. Inspect seed 20102.
Root cause at the stream boundary. The first decode stays input-limited across the second preamble, so the stream emits four blocks at once and advances beyond the second acquisition.
The exact probe decision is unresolved. See appd_stream.h 269–282.
Minimal fix. None applied. Preserve this pair as a regression before changing the WID 1 decision.
Closed 2026-12-15 as review only.
