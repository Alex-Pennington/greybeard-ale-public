# Review journal

Symptom. The previous Long loop could lose a swept carrier. Faster tracking could mistake fading for motion.

Reproduction. Use the commands in review.md. Compare the same channel output on a7a9d866 and 07458c39. The screen uses a separate counted build.

|Hypothesis|Checked via|Result|Evidence|
|---|---|---|---|
|A frame index can leave the local array|Trace all reads and writes|Rejected for valid modes|appd_rx.h 864–886, 891, 943–945|
|An incomplete last fixed section overreads|Trace correlation and rounded estimates|Rejected|431–437, 449–466, 555–567|
|A short probe window changes the old seed|Trace both early exits|Rejected for the probe estimate|1337–1366|
|Probe spacing can vanish|Check every data mode|Rejected|appd_tables.h 21, 130–148 and appd_rx.h 1137–1158|

The index m ranges from −31 to 31. Adding 31 gives 0 through 62. The separate j has the same guard. The frame length at line 659 is positive. Correlation rejects both ends. A rounded start outside the buffer yields no parts and a zero step. Sample interpolation checks the second sample. This assumes an acquired, nonempty input.

WID 0 takes the Walsh path. Other modes have U+K of 96 to 384 and K of 24 to 48. The rate is 2400 symbols/s. Each score index is 0 to 2. The last required probe starts ceil(2 / dt) intervals after the first. Missing samples or quality below .90 return false before writing fr. The old initial estimate and gains remain. Local preamble correction can still apply. The guard uses the available input, including any tail.

|Hypothesis|Checked via|Result|Evidence|
|---|---|---|---|
|Fading can fire either detector in this matrix|Counted scratch build and positive control|0 of 4680. Control fired both.|raw/screen*.jsonl and raw/control.txt|
|Reversals break the new loop|Hour and random pairs|No final errors|raw/hour.jsonl, raw/pilot.jsonl and raw/random.jsonl|
|The new loop loses a base pass|Compare pairs and individual messages|None lost|raw/msg*.jsonl|
|An EOM always bounds delivery|Compare expected and delivered lengths|Rejected for 23 final messages|tables.md stream exceptions|

Root cause. The base loop loses the swept carrier, and a corrupt or missed EOM can leave delivery at a block boundary.

Minimal fix. The reviewed build applies local estimates and wider gains on detected motion. No receiver edit here. The stream failures also occur on base. A safe end rule for corrupt messages with optional EOM remains unestablished.
