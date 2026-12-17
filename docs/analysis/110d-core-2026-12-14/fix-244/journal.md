# Bug journal · #244 · 2026-12-15 dispatch

Symptom reported by Alex in #244. Long WID 10 loses data under the D.6.5 triangle. Reproduce with 20 superframes, 9600 samples/s, AWGN 24 dB and --sweep 75:3.5 through m110d_tx, m110d_chan and m110d_rx -v.

|Hypothesis|Checked via|Result|Evidence|
|---|---|---|---|
|Fixed carrier hurts late votes|Trace fit_clock through fixed_gain and count selection|One lock spans 4.8 s and up to 16.8 Hz of movement|appd_rx.h 860–923 on base and round two proposal|
|Successive probe phases uniquely determine frequency|Trace initial_frequency|Whole cycles between probes are ambiguous|appd_rx.h 1279–1304 and reviewed branch comparison|
|Fast gains alone suffice|Review round two design|Cannot restore lost header or resolve initial branch|proposal.md, Alternatives and risks|

Root cause. A single preamble carrier leaves a moving signal far enough off frequency to spoil votes and alias the probe phase steps beyond the slow loop's ability to recover.

Minimal fix. Gate per-section estimates on coherence and span, resolve whole cycles within probes and increase loop gains only for coherent motion. Preserve #243 end detection.

## Seed 15392

|Hypothesis|Checked via|Result|Evidence|
|---|---|---|---|
|The second header is a false lock|Replay two generated WID 12 messages at 0.6 s gap|Two blocks end at the transmitted boundaries, 16.11 and 31.82 s. Base rejects a bad WID checksum in isolation. Local votes recover the true header.|trace.log and replay.jsonl|
|Rejecting missing EOM protects delivery|Compare isolated and paired outputs|The first damaged message retains EOM. D.5.4.3 permits omission. A damaged or absent marker leaves the complete block in output.|appd_rx.h 1247–1266, appd_stream.h 245–277|
|Poor probe fit identifies corrupt data|Isolated replay|0.999 probe quality with 82 wrong bits. WID 12 at 24 dB is 6 dB below its AWGN test point.|trace.log|

Root cause. Successful header acquisition now exposes payload errors in an underpowered 256QAM case where the stream API accepts a completed block without payload integrity verification.

Leave delivery unchanged. Neither EOM nor the WID checksum authenticates payload bits. No safe universal re-encode threshold was established.

## Verification

The base failed appd_long_sweep and appd_long_turn with 46,080 bytes
and no EOM. The final receiver passed both and all six full hours.
Every unswept table and non-Long comparison matched. See tests.log
and tables.md. The weak stream remains a documented limitation.
Closed for the 3 kHz implementation on 2026-12-15.
