# Bug journal for #243, 2026-12-14

Poor fades caused bit errors and short bursts. The author reused tuning seeds.
Reproduce with Long K=7 and 20 superframes at Table D-LXIV SNR.
Start at seed 5001. Count missing bits and early endings.

|Hypothesis|Checked via|Result|Evidence|
|---|---|---|---|
|The verification reused seeds|Read the author's report|Confirmed|fix-243/report.md, seeds 201–230|
|Long probe grid is off by one|D.5.2.2 and appd_rx.h:1307,1335|Index agrees. The initial probe counts as one.|60 outside files passed both builds|
|A false lock truncates WID 6|Inspect seed 5008|EOM reported with an exact prefix. Check for in-band EOM before assigning cause.|first4.jsonl|
|The WID 6 payload contains EOM|Scan every bit and rerun with the first marker bit inverted|Confirmed at bit 1772532. The receiver returns whole bytes. The control returns all 1920000 bits.|audit4.log and controls4.jsonl|
|Longer bursts lose sync|Five hour-long trials on each selected WID|All 35 returned EOM at full length.|hour*.jsonl|
|Each change is required|Remove one change per scratch build|Drops 4 and 5 preserved all five BER verdicts and error counts.|drops*.jsonl|
|No stream regression|Compare 896 short cases|One new failure. WID 2 emits once instead of twice.|stream4.jsonl, seed 6140|
|The end rule alone explains it|Replay all six removals|Dropping either 3 or 6 restores both messages. Other removals fail.|replay.jsonl|

## Reproduction

Run the commands in review.md. In /scratch run `python3 stream.py replay`.
Use WID 2 Long. Send two 200-byte messages without EOM at 5 dB Poor.
Set the channel seed to 6140 and the gap to 0.2 s.
Each padded message is 384 bytes. Base returns two. Fix returns 768 bytes once.
The file and longer gaps provide controls.

## Root cause

For this input the fixed probe selection and sustained-loss cutoff together let the first decode extend across the short gap, so the stream search resumes too late for the next message.

The receiver uses the last retained probe to set the end at appd_rx.h:1144–1155.
The stream advances its search floor at appd_stream.h:277–281.
The replay isolates the interaction. It does not identify an individual bad probe.

The independent WID 6 early stop follows D.5.4.5.1.
The receiver scans every decoded bit at appd_rx.h:1940–1949.
It returns whole bytes at lines 1236–1242.

## Minimal fix

No receiver edit was authorized. Keep the WID 2 replay as a regression test.
Investigate retaining the next preamble for reacquisition when no EOM is present.
Reverting either change wholesale fails the Poor screen.
