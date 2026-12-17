## Done

Fixed #243. All 12 Poor and 14 AWGN cells met Table D-LXIV with zero early endings. WID 10 held sync at both static offsets. **D.6.5 failed** as expected under #244.

## Changed files

- `third_party/m110-modem/src/m110d/appd_rx.h` — vote on the Long start at line 911, slow the loop at 1313, follow the scheduled probe at 1334 and 1666, measure paths over at least one available block at 1476 and confirm sustained loss at 1696–1709.
- `third_party/m110-modem/docs/110d-appd.md` — measured results and limits.
- `docs/analysis/110d-core-2026-12-14/fix-243/journal.md` — hypotheses, scripts, screens, first matrix and diagnostic tables.
- `docs/analysis/110d-core-2026-12-14/fix-243/report.md` — final results and commands.

## Tests run and results

Long, K=7, 20 superframes, 10-minute payloads. Each Poor cell used 30 independent channel seeds and each AWGN cell used six. Times exclude preambles, padding and silence. Errors include missing and excess bits. Early counts short payloads, including missed acquisition. D.6.4 requires five minutes of sync at each offset and has no BER limit.

|WID|IL|Channel|dB|Seeds|min|Bits|Errors|BER|Early|Result|
|---|---|---|---|---|---|---|---|---|---|---|
|0|Long|Poor|-1|201–230|300|1350000|0|0|0|MEETS|
|1|Long|Poor|3|201–230|300|2700000|0|0|0|MEETS|
|2|Long|Poor|5|201–230|300|5400000|0|0|0|MEETS|
|3|Long|Poor|7|201–230|300|10800000|0|0|0|MEETS|
|4|Long|Poor|10|201–230|300|21600000|0|0|0|MEETS|
|5|Long|Poor|11|201–230|300|28800000|0|0|0|MEETS|
|6|Long|Poor|14|201–230|300|57600000|18|3.125e-7|0|MEETS|
|7|Long|Poor|19|201–230|300|86400000|26|3.009e-7|0|MEETS|
|8|Long|Poor|23|201–230|300|115200000|0|0|0|MEETS|
|9|Long|Poor|27|201–230|300|144000000|48|3.333e-7|0|MEETS|
|10|Long|Poor|31|201–230|300|172800000|474|2.743e-6|0|MEETS|
|13|Long|Poor|11|201–230|300|43200000|28|6.481e-7|0|MEETS|
|0|Long|AWGN|-6|201–206|60|270000|0|0|0|MEETS|
|1|Long|AWGN|-3|201–206|60|540000|0|0|0|MEETS|
|2|Long|AWGN|0|201–206|60|1080000|0|0|0|MEETS|
|3|Long|AWGN|3|201–206|60|2160000|0|0|0|MEETS|
|4|Long|AWGN|5|201–206|60|4320000|0|0|0|MEETS|
|5|Long|AWGN|6|201–206|60|5760000|0|0|0|MEETS|
|6|Long|AWGN|9|201–206|60|11520000|0|0|0|MEETS|
|7|Long|AWGN|13|201–206|60|17280000|0|0|0|MEETS|
|8|Long|AWGN|16|201–206|60|23040000|0|0|0|MEETS|
|9|Long|AWGN|19|201–206|60|28800000|0|0|0|MEETS|
|10|Long|AWGN|21|201–206|60|34560000|0|0|0|MEETS|
|11|Long|AWGN|24|201–206|60|43200000|0|0|0|MEETS|
|12|Long|AWGN|30|201–206|60|57600000|0|0|0|MEETS|
|13|Long|AWGN|6|201–206|60|8640000|0|0|0|MEETS|
|10|Long|Poor +75 Hz|30|201|10|5760000|69|1.198e-5|0|MEETS|
|10|Long|Poor −75 Hz|30|201|10|5760000|24|4.167e-6|0|MEETS|
|10|Long|AWGN sweep|24|201–206|60|34560000|20478359|0.5925|1|FAILS|

The unmodified WID 3 Poor burst lost 257600 of 360000 bits on seed 102. Both fixes together recovered every bit. The first full run with only loop and cutoff changes failed Poor WIDs 1–4, 6 and 8. After correcting the start and path estimates, all 26 screen cells passed and the full rerun above returned EOM for every non-sweep burst.

Both self-tests passed, as did all three 110D CTests. All ten stream checks emitted once before EOF with 20 seconds of trailing silence, with and without EOM on WIDs 1, 3, 5, 10 and 13.

Commands ran in `/scratch` through `do-compute run`. The journal contains the exact Python drivers. Hosts 3, 4 and 6 used partition indices 0, 1 and 2 respectively.

```sh
cmake -S modem -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build -j8 --target m110d_rx m110d_tx m110d_chan
python3 run.py base
cmake --build build -j8 --target m110d_rx
python3 run.py screen
python3 run.py full "$i" 3 > full.jsonl
python3 diag.py diag
python3 check.py diag
cmake --build build -j8 --target m110d_rx
python3 run.py screen "$i" 3 > finalscreen.jsonl
cmake --build build -j8 --target test_appd_preamble m110_lan
build/bin/m110d_rx --selftest
build/bin/m110d_chan --selftest
python3 tail.py
ctest --test-dir build -L 110d --output-on-failure
python3 run.py full "$i" 3 > final.jsonl
```

## Not done or blocked

D.6.5 remains open under #244. At ±75 Hz and 3.5 Hz/s, seed 202 missed acquisition. Five bursts returned 14395799 wrong bits among 28800000 compared, plus 322560 excess bits. No sweep burst decoded EOM. Durations aggregate independent bursts. Continuous one-hour sweep operation was not established.

## Notes

`do-compute report` confirmed all three c-8 hosts stopped. Host 3 cost $0.68, host 4 cost $0.66 and host 6 cost $0.71. **Total $2.05 of $22.** The final run reused the original seed set. No seed-specific logic was added. The WID 1 initial estimator, fade hold, WID 10 Long gains and stream guard remain unchanged.

### Follow-up items

Track sweep acquisition and decoding in #244. No unrelated fixes were made.
