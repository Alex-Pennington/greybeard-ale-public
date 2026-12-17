# Bug journal for #243, 2026-12-14

The independent review found a merged pair at WID 2 Long, 5 dB Poor,
seed 6140. Reproduce with review/stream.py replay on the review builds.
Two 200-byte messages without EOM, separated by 0.2 s, should yield two
384-byte records. The review saw one 768-byte record.

|Hypothesis|Checked via|Result|Evidence|
|---|---|---|---|
|Four probes suffice for path support|Review ablation|Open for the original failing cells|../review/review.md and ../journal.md, seed 209|
|Long needs the variant flip disabled|Review ablation|Open outside the 40 bursts|../review/review.md|
|The first decode consumes the second preamble|Review replay|Grid and cutoff interact, exact cause open|../review/replay.jsonl|
|Four probes suffice|360 paired Poor bursts|Rejected, six early endings|poor.jsonl, WID 3 seed 209 lost 310848 bits|
|Change 5 affects delivery|Same bursts and 896 short cases|No observed difference|poor.jsonl hashes and stream.jsonl scores|
|Either removal fixes the merger|Seed 6140, 0.2 s|Rejected, both emitted 768 bytes once|stream.jsonl|

## Root cause and minimal fix

The review attributes the merger to the fixed grid and sustained-loss rule allowing
the first decode to extend into the second preamble before stream search resumes.
This replay confirms the symptom only. The individual probe decision remains open.
Keep the minimum block support at appd_rx.h:1476. The outside comparison for
appd_rx.h:1666 is blocked by the worker read boundary. No receiver edit applied.
