# MIL-STD-188-110D modem core: independent analysis

Session tyr-ale-fable-1214-0927, 2026-12-14. Repo greybeard-ale read at saga/main b6808e64 (modem sources
unchanged through a8380346). Fifteen workers, each in its own worktree; every build and run on do_compute.
Two adversarial reviews by separate agents with their own code. Nothing was committed, merged, pushed or
filed. Each finding below carries its status: REVIEWED (survived an adversarial review), SINGLE (one
worker, validated method, not separately reviewed), or OPEN.

Path figures describe the RF path between Gangleri and Har as it was before the wiring change that began
13:36Z on 2026-12-14. Re-measure before applying them to later runs.

## 1. Short answer

- The modem core has no table, constellation, scrambler, interleaver or coding error against Appendix D
  (reading, SINGLE). On a clean channel all 55 mode and interleaver pairs decode byte-exact (REVIEWED spot).
- The dummy-load rows D6L-D12 fail because of three things on the radio path, and one in the receiver:
  1. the radios' end-to-end audio passband ends near 2.2-2.3 kHz (REVIEWED);
  2. signal-to-noise into Har was 10-12 dB until the antenna move (REVIEWED);
  3. a signal-proportional residual caps Gangleri-to-Har at about 11 dB whatever the noise (SINGLE;
     mechanism partly identified);
  4. on a narrow passband the receiver's equaliser loses 6-9 dB where an ideal one loses about 2 (REVIEWED
     at 5-7 dB, SINGLE at 6-9 dB and for the attribution).
- Separately, the receiver does not meet Table D-LXIV on the Poor fading channel for WID 2-9 and 13, and
  fails the D.6.5 Doppler sweep. Both have a located cause in the code (REVIEWED). Neither affects the
  dummy-load rows; both matter on skywave.
- The days were lost because the receiver was never the thing being changed or measured.

## 2. The last few days (history/history.md; SINGLE, key claims checked in git by the coordinator)

- The 110D receiver DSP has not changed since cce72b99 (2026-12-09). Rows have been red since 12-11.
- Eight attempts at "far core holds no decode row": four judge or label changes, a level test (on 110A
  only), the #205 front-end move, three ALC merges (#231), an unmerged diagnostics branch. None touched
  the receiver, and none measured the path.
- #231 was closed with Gangleri's ALC still reading 2; its result was measured on 110A only.
- tools/live_110d.py:122 sends the modem's stderr to DEVNULL: the stations record no SNR, EVM or decode
  quality for a 110D burst. Branch saga/codex/live-110d-modem-log (29e0d721) adds it and is unmerged.
- The failing waveforms had never passed between the stations, except single passes of D7M/D8S/D8M/D8L
  one way.
- D1-D5 were last run 2026-12-13 15:24Z on an older build.

## 3. Why the dummy-load rows fail

### 3.1 The chain (live/live-evidence.md; REVIEWED for payloads and outcomes)
Sender keyed for the planned time in all 9 legs examined. Receiver acquired the preamble and read the
right WID and interleaver. Data then garbage with no EOM (D6L: EOM, 26 bytes, 4 wrong; "row none" means
no row for the expected id). Longest burst 11.4 s against a 180 s deadline. Offline decode of the stored
audio equals the live decode. Harness, timeout, #205 front end, clock (4-5 ppm) and tuning (< 1.4 Hz)
are not causes.

### 3.2 Passband (replay/, review/, postmove/; REVIEWED)
End to end, both directions: -6 dB at 2220-2260 Hz, -20 dB near 2650 Hz. Unchanged by the antenna move.
The 110D 3 kHz signal occupies 180-3420 Hz (99% in 400-3200 Hz; 29% of power above 2300 Hz).
MIL-STD-188-141B 5.2.7.1 requires the pair within 3 dB (total) from 300 to 3050 Hz and group delay
variation <= 1.0 ms over 575-2775 Hz; the path misses that by more than 13 dB at 2600 Hz.
The repo's own sweeps: FT-897D TX -3 dB near 2.3 kHz (docs/m8-dummy-load.md:194); FT-857D TX -6 dB at
2690 Hz (docs/har-dev-host.md:176-187). The second does not match today's Har-to-Gangleri figure: OPEN.
The repo never compares the 110D band with a radio passband (tools/rx_passband.py:65-67 uses 600-3000 Hz).
Lower band edge: not established.

### 3.3 Signal-to-noise (review/, postmove/; REVIEWED)
Into Har before 13:03Z: 10-12 dB on most legs (two legs 22-24 dB). After the antenna move: 23.4-24.8 dB.
Har's noise floor did not move (-47.5 dBFS, +0.10 dB): the move raised the signal about 13 dB.
Into Gangleri: about 20 dB (optimistic by up to 2 dB: Har's keyed noise).

### 3.4 The residual that caps Gangleri-to-Har (dist/, env/; SINGLE)
At 23-24 dB noise-only SNR the signal-to-noise-and-distortion after a full linear fit is 10.4-11.4 dB
(Har-to-Gangleri: 15.6-17.5 dB at ~20.4 dB). The receiver's own evm_db on those legs is -7.6 to -10.3 dB.
Post-move, D6L decodes and D7U, D8U, D8L do not, 6-10 dB above the level where they decode through the
same passband with noise alone. The coordinator's prediction that they would decode was falsified.
Simulation with the linear fit plus noise shaped and sized like the residual fails D7U and D8U and passes
D6L, as the radios did.
Not it (each explains <= 0.6 dB): memoryless non-linearity odd or even, envelope or audio side, before or
after the filter; phase, gain or complex-gain modulation at 1-50 ms; a drifting filter; echoes to 107 ms;
frequency-shifted or image copies; receive overload (same level relative to signal at a 14.6 dB different
receive level).
Partly it: a term that follows the squared envelope of the filtered signal explains 25-34% of the
residual on held-out data for Gangleri-to-Har and 7-10% the other way; coherence 0.16-0.36 against 0.03-
0.06 chance; it holds only in the transmit frame (carrier offset removed), so it is created on the
transmit side, after the transmit filter (inference). About two thirds of the residual is unexplained.
Which hardware creates it: NOT DETERMINABLE from one pair. A leg that keeps the sender and changes the
receiver, or a two-tone test of each transmitter, settles it.

### 3.5 The receiver on a narrow passband (review/ sec. 3; eq/eq-report.md)
Flat channel: decodes a 26-byte message 2-5 dB below the Table D-LXIV figure (D7U 7.9, D8U 11.1, D10U
17.5 dB at 90%).
Measured passband: +4.4 (D6L), +6.2 (D7U), +8.7 (D8U), +7.9 (D8L), +11.1 dB (D10L) on Har-to-Gangleri;
+8.9 dB (D7U) on Gangleri-to-Har. A pair that just meets 141B: +2.1 to +4.3 dB.
Bounds: ideal DFE 1.6-2.0 dB; this structure (fixed SRRC, one sample per symbol) 2.3-2.9 dB; a channel
estimate from one mini-probe 3.1-4.4 dB.
Attribution (D8U): correct decisions fed back recover 5.2 dB (error propagation in the block DFE,
appd_eq.h:157-226; slicer wrong on 10-35% of symbols at threshold); the true channel recovers 2.7 dB
(sparse thresholded support, appd_rx.h:1493-1611); both together end 1.8 dB above flat. No existing
setting recovers more than 0.7 dB. The fitted channel's group delay costs about 2.6 dB.

### 3.6 The nine pre-move failing legs by cause (review/ sec. 6, revised by 3.4)
- Path (SNR and passband beyond any receiver): D12L both ways, D10U Gangleri-to-Har.
- Receiver's loss on the narrow passband decides: D7U and D8L Gangleri-to-Har (pre-move SNR), D10U
  Har-to-Gangleri, the D6L partial.
- The residual of 3.4: D8U Gangleri-to-Har, and D7U/D8U/D8L Gangleri-to-Har after the move.
- D8L Har-to-Gangleri: passes the replica 25 of 30; not explained.
No modem change passes D11 or D12 on this radio pair.

## 4. The core against the standard

- Tables D-I..D-XXV, D-XXXVII, D-XLIX..D-LI, all 14 WIDs: no mismatch (tx/tx-review.md; SINGLE). Five
  points where the standard is silent or contradicts itself rest on one outside transmitter's 60 clean
  recordings (munin, 04_REFERENCE/TEST_RECORDINGS/110D_AppD_interop_2026-09-08). TX and RX share tables,
  so every self-test shows self-consistency only.
- Simulator m110d_chan conforms to Appendix E on every figure measured (ber/; SINGLE).
- Table D-LXIV, AWGN, Long, K=7, 60 min or more per cell: every WID 0-13 MEETS, 0 errors over
  1.08e6-5.76e7 bits, margins 1-5 dB (REVIEWED).
- Table D-LXIV, Poor: WID 10 MEETS (0 dB margin). WID 0 MEETS. WID 1 not established (2 of 12 bursts
  lose the last block). WID 2-9 and 13 FAIL: 1 of 48 ten-minute bursts clean (REVIEWED).
  ROOT CAUSE: the data-phase frequency loop runs at gains 0.5/0.15 for every waveform except WID 1 and
  WID 10 Long (0.15/0.01), appd_rx.h:1313-1315. In a fade it follows path rotation and mis-rotates.
  Evidence: no end rule, BER still 0.29-0.36; slow loop for all, WID 3/5/13 6 of 6 clean and WID 7 4
  errors in 17.28M bits; both, 24 of 24 clean. One hour per cell, so INDICATIVE; not run on AWGN or on
  WID 2, 4, 6, 8, 9, 11, 12. Secondary: the two-low-fit end rule (appd_rx.h:1690-1703) ends a clean
  burst early.
- D.6.4 (+/-75 Hz static): MEETS on WID 10. D.6.5 (+/-75 Hz at 3.5 Hz/s): FAILS, BER 0.50 from the first
  bit (REVIEWED). ROOT CAUSE: carrier offset estimated once at preamble lock (appd_rx.h:666, :555-567),
  data loop starts with zero drift (:1274); the aliasing step is inferred.
- WID 12 fails a steep band-pass with no noise (m110d_chan --bandpass 300:2900:8) while WID 10 and 11
  pass; a linear-phase filter of the same magnitude passes (REVIEWED repro; group-delay reading inferred).
- Not built: K=9, the end-of-transmission marker, bandwidths above 3 kHz, D.5.4.5.3 maximum message
  length. Not tested: D.5.1 transmitter 10 ppm.
- Coverage before today: BER runs to the standard for WID 0, 1, 10 only. Merge gates test a clean
  channel on SHORT plus WID 0 on Poor; every channel and BER test is hand-run (sindri/sindri-audit.md).

## 5. Smaller receiver items (REVIEWED unless marked)
- 8 kHz input costs a marginal leg (D6L: 26/26 at 48 kHz, 22/26 via four different 8 kHz conversions).
- Clock estimate reads -47 ppm against a true -4.5 on a Long burst (appd_rx.h:788); those legs decoded.
- Decodes with every payload byte right and no EOM occur (0-19 per curve; SINGLE; cause not determined).
- Stream mode cuts at 120 s and --max-message 0 cuts at once (appd_stream.h:163, 246; reading only).
- Post-move D8U Har-to-Gangleri decodes offline (EOM, 26 B) although the harness failed it (SINGLE).

## 6. Sindri
origin/sindri/dsp-research (c62c515a): 321 commits dated 2026-11-30, on GitHub only, not in saga/main.
95% research notes and results; +405/-26 lines of modem source. Its 110D studies cover WID 0 only.
No do_compute snapshot named sindri exists; #151's closing comment says the host was destroyed.
Parked server modembench holds the 11-28 channel-matrix cells.

## 7. Recommendation relayed for Alex (his ruling: recommend only)
An MS-DMT-style constellation view (pre- and post-equaliser, probe and data symbols) and per-burst
metrics measured from the symbols: SNR (preamble, data), EVM at probes and at decided data, pre- against
post-equaliser EVM, carrier offset and drift, phase rms, clock offset, probe-fit quality, Viterbi
metric, input level and clipping, EOM seen, and a decimated symbol snapshot. Section 2 shows what its
absence cost. Nothing built, no issue filed.

## 8. Issues filed (Alex, 2026-12-14: file all six)
- #243 Poor-channel failure, WID 2-9 and 13 (fast frequency loop; end rule secondary).
- #244 D.6.5 Doppler sweep failure.
- #245 Equaliser loss on a band-limited channel.
- #246 No 110D quality figures logged at the stations.
- #247 No merge gate for the QAM waveforms on an impaired channel.
- #248 Gangleri-Har radio path: passband and transmit-side residual.

## 9. Open
- Two thirds of the Gangleri-to-Har residual; which hardware makes it.
- Which radio narrows the passband; the Har sweep contradiction; the lower band edge.
- D8L Har-to-Gangleri.
- uror's libraries were not reached (ssh guard refused; uror is not on the allowlist now). HFCHANsim is a
  mode of the Rockwell MDM-3001 hardware modem; munin holds only a PDF.

## 10. Evidence
One folder per worker beside this file: history, live, rx, tx, sim, replay, review, sindri, ber,
review2, eq, postmove, dist, env. Journal: bug-journal-20261214.md. The repo copy holds each worker's
report and the result files the issues cite; the full result sets, scripts and the library inventory
are on saga under ~/greybeard-ale/local/analysis-110d-20261214/ (untracked). No audio is kept; recordings stay in
the station stores (paths in live/live-evidence.md section 6). Some log extracts under live/ contain
call signs: private, not for a repo or an issue.
Cloud cost: $7.39 across six host sessions, all destroyed.
