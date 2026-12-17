## Done

**#244 HOLDS for the requested 3 kHz checks.** All seven steps ran in full. Final decoded all 241,920,000 swept bits correctly. It retained every base stream pass. Excess delivery remains possible.

## Changed files

Under `docs/analysis/110d-core-2026-12-14/fix-244/review/`

- `review.md` gives the verdicts.
- `journal.md` records hypotheses and code checks.
- `commands.md` gives exact commands, pilots and host assignments.
- `setup.sh` builds the receiver pair and scratch controls.
- `check.py` runs the burst matrices.
- `control.py` checks both counters.
- `messages.py` compares stream pairs.
- `tests.sh` runs the regressions.
- `tables.py` checks coverage and tabulates results.
- `tables.md` gives per-cell measurements and stream exceptions.
- `raw/` holds JSONL results, timings and test output.

No receiver source changed. Reviewed `third_party/m110-modem/src/m110d/appd_rx.h:861–946` for local carrier selection and `:1329–1376` for probe tracking and gains.

## Tests run and results

Compared `a7a9d866` with `07458c39`. [Exact commands](commands.md) and [measurement tables](tables.md) include all seeds and conditions. All eight c-8 hosts were deleted. Cost was **$2.00 of $4.00**.

|Claim|Verdict|Measurement|
|---|---|---|
|D.6.5|HOLDS|Three 60-minute runs and 120 two-minute starts. Zero final errors or early ends.|
|No false activation|HOLDS|Neither detector fired in 4,680 unswept bursts. Both fired on the swept control. No repeats triggered.|
|D.6.1 Poor parity|HOLDS|120 identical stdout hashes. Both had 298 errors in 229,950,000 bits. Worst cell was WID 10 at 3.58e-6.|
|Stream retention|HOLDS|All 546 base pair passes and 1,122 correct individual messages retained. Final passed 702/756 pairs.|
|Delivery always stops at expected length|FALSIFIED|23 final messages exceeded expected length by 470,884 bytes in total, excluding normal fill.|
|D.6.4|HOLDS|All eight five-minute runs acquired and returned full length.|
|Regressions|HOLDS|`ctest --test-dir build -L 110d` passed 7/7. Base failed both `long.py` cases with 46,080 bytes and no EOM.|
|Bounds and short input|HOLDS by inspection|Indices stay in 0–62. Sample reads are guarded. Probe lengths and divisors are positive. An incomplete window preserves the previous probe seed and gains.|

WID 10 Long used K=7 and 20 superframes. The ±75 Hz triangle ran at 3.5 Hz/s. Starts were +63.275 Hz rising, −74.65 Hz rising and +28.36 Hz falling. The first turned 2.35 seconds into the preamble. Random starts split 66 rising and 54 falling.

|Channel|dB|Seeds|Seconds|Bits|Errors|BER|Early|Result|
|---|---:|---|---:|---:|---:|---:|---:|---|
|AWGN hour|24|30000–30002|10800|103680000|0|0|0|MEETS|
|AWGN random|24|30003–30122|14400|138240000|0|0|0|MEETS|
|Poor +75 Hz|30|34000–34003|1200|11520000|157|1.36e-5|0|MEETS sync|
|Poor −75 Hz|30|34004–34007|1200|11520000|32|2.78e-6|0|MEETS sync|

D.6.4 sets no BER threshold. Stream passes went from 78 to 234 of 252 swept pairs. Clean stayed at 252 and Poor at 216. Final delivered 1,770,844 bytes past original payloads including expected no-EOM fill.

## Not done or blocked

Other bandwidths and outside-transmitter performance are **NOT ESTABLISHED**. The coordinator owns the outside check.

## Notes

**Follow-up items.** All 23 excess deliveries were WID 12 with EOM sent. At seed 33221 both receivers returned 20,480 bytes for 26 bytes at all three gaps. Both missed the second WID 9 message at Poor seed 33172 and a 0.6-second gap. Five host expiries disappeared from the listing during the run. I reset and verified them individually.
