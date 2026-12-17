## Done

Fixed #243. Isolated noise peaks after the final mini-probe reset the loss counter, so the first decode consumed the second preamble. The receiver now checks mean fit after complete Long blocks. Seed 6140 resumes at sample 154720 and returns two correct 384-byte records.

## Changed files

Under `third_party/m110-modem/`

- `src/m110d/appd_rx.h:1666` restores the variant flip.
- `src/m110d/appd_rx.h:1699–1712` checks two loss windows at block boundaries.
- `test/110d/long.py` covers Poor loss and stream separation.
- `CMakeLists.txt:444` registers both tests.
- `docs/110d-appd.md:3` records the final receiver and measurements.

Under `docs/analysis/110d-core-2026-12-14/fix-243/round3/`

- `journal.md` records the investigation.
- `report.md` records the outcome.
- `commands.md` gives exact reproduction commands and scoring.
- `trace.sh` instruments the scratch receiver.
- `trace.log` records fits and search position.
- `trace.jsonl` records the merged result.
- `after.log` records corrected search positions.
- `prepare.sh` stages the paired builds and review harness.
- `jobs.py` defines the measurement grid.
- `shard.sh` transfers each shard and runs it.
- `proof.sh` builds and tests on each host.
- `audit-stream.py` checks short payloads.
- `markers.log` records the stream audit.
- `audit[0-4].log` records burst audits.
- `bursts[0-4].jsonl` contains 590 burst results.
- `stream[0-4].jsonl` contains 928 paired cases.
- `sweep.sh` runs D.6.5 at 24 dB.
- `d65.jsonl` contains six sweep results.
- `d65.log` records sweep marker checks.
- `tests.log` records regression and suite results.
- `tables.py` verifies coverage and calculates results.
- `tables.md` contains per-cell measurements.

## Tests run and results

All 12 Poor cells and 14 AWGN cells met the BER target with no early endings. The worst Poor cell was WID 10 at 3.8484e-6. Payload scans found no EOM collisions.

|Long run|Seeds|Payload time|Bits|Errors|Early|Result|
|---|---|---:|---:|---:|---:|---|
|Poor WIDs 0–10, 13|7001–7030|60 h|689850000|781|0|MEETS|
|Poor WIDs 3, 7, 10|7101–7103|9 h|162000000|321|0|MEETS|
|AWGN WIDs 0–13|7201–7206|14 h|238770000|0|0|MEETS|
|D.6.4 −75 Hz, 30 dB|7401–7404|20 min|11520000|317|0|MEETS|
|D.6.4 +75 Hz, 30 dB|7401–7404|20 min|11520000|285|0|MEETS|
|D.6.5 WID 10, 24 dB|7601–7606|60 min|34560000|20484632|1|FAILS|

D.6.4 requires sync and full length. All 123 non-Long pairs matched byte for byte. The final receiver passed 834/896 review cases and 32/32 extra Poor cases, preserving all 805 baseline passes.

- `bash prepare.sh` and `bash shard.sh N I` ran host/shard pairs 2/0, 3/1, 4/2, 6/3 and 8/4. `bash sweep.sh` repeated the ancillary 21 dB sweep at the required 24 dB.
- `python3 -I -B modem/test/110d/long.py build/bin/m110d_tx build/bin/m110d_chan ./base poor` reproduced 12,800 of 45,000 bytes on a8380346.
- `ctest --test-dir build -L 110d` passed 5/5 after building the missing m110_lan target. Poor took 28.67 s and stream took 27.22 s.
- `build/bin/m110d_rx --selftest` and `build/bin/m110d_chan --selftest` passed.
- `python3 audit-stream.py` cleared all 232 payload pairs. `python3 -B tables.py` verified matrix coverage.

## Not done or blocked

D.6.5 failed at BER 0.59273 with one missed acquisition. It remains under #244. The coordinator owns the outside-transmitter check.

## Notes

Five c-8 hosts cost **$2.09 of $8**. All were destroyed. No audio was committed.

### Follow-up items

The 62 shared short-message failures include 56 on WIDs 11 and 12 at 35 dB Poor, outside the table’s Poor targets. The other six were on WIDs 1, 10 and 13.
