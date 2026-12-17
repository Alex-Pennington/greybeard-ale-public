## Done

**#244 passed at 3 kHz.** Six one-hour D.6.5 runs returned all 207,360,000 bits without error. D.6.4 and every Table D-LXIV cell passed. All 567 unswept comparisons matched the base byte for byte.

The receiver now uses coherent local carrier estimates for preamble votes and the final reference. For probe waveforms it resolves whole-cycle ambiguity within probes and selects faster gains only when the probes show coherent motion.

## Changed files

Under `third_party/m110-modem/`

- `src/m110d/appd_rx.h:861–946,1329–1376` implements tracking.
- `test/110d/long.py:20–48` adds rising and reversing sweeps.
- `CMakeLists.txt:444` registers both regressions.
- `docs/110d-appd.md:3` records #244 and updates #243.

Under `docs/analysis/110d-core-2026-12-14/fix-244/`

- `journal.md` records hypotheses and the seed 15392 investigation.
- `report.md` contains this report.
- `commands.md` lists exact reproduction commands and host assignments.
- `prepare.sh` packages base and final sources.
- `build.sh` builds both receivers.
- `shard.sh` transfers jobs and results.
- `proof.sh` runs tests and measurements.
- `jobs.py` defines the burst matrix.
- `run.py` scans payloads and scores bursts.
- `traffic.py` compares messages and streams.
- `replay.sh` reproduces the weak stream.
- `limit.py` extends the rate checks.
- `tables.py` checks counts and produces per-cell results.
- `tables.md` gives all measurement tables.
- `bursts[0-9].jsonl` stores paired burst results.
- `traffic[0-9].jsonl` stores message comparisons.
- `sweep.jsonl` stores sweep and offset results.
- `limit.jsonl` stores higher-rate results.
- `replay.jsonl` stores isolated and paired replays.
- `trace.log` records acquisition and delivery.
- `tests.log` records tests and base failures.
- `audit7.log` records the EOM collision corrected before transmission.

## Tests run and results

`bash prepare.sh` and `bash shard.sh N I` ran ten shards. [Exact commands](commands.md) and [per-WID tables](tables.md) accompany the raw results. `python3 tables.py >tables.md` verified 671 burst records and 1,378 traffic cases.

|WID / mode|Channel|dB|Seeds|Seconds|Bits|Errors|BER|Early|Result|
|---|---|---|---|---:|---:|---:|---:|---:|---|
|10 Long|D.6.5 AWGN|24|8001–06|21600|207360000|0|0|0|MEETS|
|10 Long|60 random starts|24|8010–69|10800|103680000|0|0|0|MEETS|
|10 Long|7 preamble lengths|24|8070–90|3780|36288000|0|0|0|MEETS|
|10 Long|Poor +75 Hz|30|8101–04|1200|11520000|55|4.77e-6|0|MEETS|
|10 Long|Poor −75 Hz|30|8105–08|1200|11520000|52|4.51e-6|0|MEETS|
|0–10, 13 Long|Poor|Table|8201–30|216000|689850000|995|1.44e-6|0|MEETS|
|0–13 Long|AWGN|Table|8301–06|50400|238770000|0|0|0|MEETS|
|0–13 non-Long|123 pairs|Mixed|8401|73800|358020000|40164641|0.1122|12|MEETS parity|

D.6.5 used K=7, 20 superframes and a ±75 Hz triangle at 3.5 Hz/s. Starts were −75, +75, 64.025, −39.17, 7.19 and 46.33 Hz. D.6.4 requires sustained sync. The worst Poor cell was WID 10 at 4.72e-6. Non-Long results count missing and excess bits as errors.

`ctest --test-dir build -L 110d` passed 7/7. The new tests passed in 6.06 and 6.08 seconds. Both failed on base with 46,080 bytes and no EOM. `build/bin/m110d_rx --selftest` and `build/bin/m110d_chan --selftest` both exited 0.

Traffic retained all 925 base passes and every previously correct individual message. Clean passed 448/448, Poor 422/481 and swept 417/449, up from 55/449. The swept comparison reused the review seeds for exact replay.

## Not done or blocked

Other bandwidths and simultaneous sweep with fading remain unverified. The outside-transmitter check belongs to the coordinator.

## Notes

**Follow-up items.** Seed 15392 still delivers corrupt data. The receiver recovered both real WID 12 headers at 24 dB, 6 dB below its AWGN test point. The first corrupt message retained EOM. The second returned a full 20,480-byte block without EOM. Probe quality was at least 0.998. D.5.4.3 permits omitted EOM, and no safe rejection threshold was established. Delivery remains unchanged.

One-hour stress runs passed through 16 Hz/s. At 17 Hz/s BER reached 5.53e-5. Acquisition failed at 18, 20 and 24 Hz/s. Each rate used one seed.

All ten job-owned c-8 hosts were destroyed. Total cost was **$3.26 of $8**. No audio was committed.
