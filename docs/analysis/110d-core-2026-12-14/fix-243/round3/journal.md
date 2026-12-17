# #243 investigation, 2026-12-14

Independent review reproduced one 768-byte record instead of two padded
384-byte records. Run review/stream.py replay with WID 2 Long, Poor 5 dB,
seed 6140, 200 bytes each, no EOM and a 0.2 s gap.

|Hypothesis|Checked via|Result|Evidence|
|---|---|---|---|
|Long needs the variant veto|Round two ablation|No delivery change|../round2/poor.jsonl and stream.jsonl|
|Loss confirmation crosses into the next preamble|Trace probe fits and stream floor|Confirmed below|trace.log|

The Long veto bypassed the existing residual correction without measured benefit.
Restore the correction for every probe after the preamble and retain block support.

Root cause: after the final mini-probe at 256, isolated fits above 0.084992
at 259, 268 and 280 reset the 13-probe loss counter, so the first decode
retained 649 frames and resumed at sample 305633 past the second preamble.

Test the mean fit over a second after each complete Long block, retaining
the existing consecutive-loss check for weak tails.

|Hypothesis|Checked via|Result|Evidence|
|---|---|---|---|
|Loss confirmation crosses the next preamble|Instrumented replay|Confirmed, the first qualifying run begins at 644|trace.log and trace.jsonl|
|The post-block interval is noise on the first grid|Mean of fits 257–282|0.006457 against half-cutoff 0.042496|trace.log|
|The boundary test recovers both messages|Replay and full matrix|First search resumes at 154720, second ends at 301792, both payloads exact|after.log and stream*.jsonl|
|The new test could truncate Poor traffic|360 ten-minute and nine hour-long bursts|Zero short payloads|bursts*.jsonl|

Minimal fix for #243 at appd_rx.h:1699–1712. At a complete Long block
boundary, stop before the next probe if the following two loss windows
average below half the fit cutoff. This requires a full observation window.
Keep the weak-tail fallback and the D.5.4.5 EOM scan. Tests appd_long_poor
and appd_long_stream passed, including the full 45,000-byte seed 102 payload
where the baseline returned 12,800 bytes. Closed 2026-12-14.
