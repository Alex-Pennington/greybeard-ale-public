# MIL-STD-188-110D Appendix D receiver (3 kHz): independent review

Tree: worktree `110d-an-rx`, detached at saga/main `b6808e64`. Read-only review. Nothing was
built or run: Alex ruled during the job that there is no compute on Saga or Munin. Each check
that needs a run is written as an experiment in section 7.

Paths are relative to `third_party/m110-modem/` unless they start with `tools/` or `tests/`.
Standard references are to `docs/standards/MIL-STD-188-110D.pdf`. Its Appendix D tables are page
images: they were read from the PDF pages (Table D-I/D-II p.143-144, D-XI/D-XII p.164, D-XIII/
D-XIV p.165-166, D-XXI p.171, D-LXIV p.241); the running text came from `pdftotext -layout` into
`local/analysis-110d/std.txt`.

Labels: **[code]** read from code; **[doc]** claimed in `docs/110d-appd.md`, not checked here;
**[inf]** inference; **NOT DETERMINABLE** where neither the code nor the standard settles it.

---

## 1. As-built description, stage by stage

### 1.1 Input and sample rate
- File mode reads WAV PCM 16/24/32-bit or float32, channel 0 only (`src/m110d/appd_input.h:55-98`).
  Stream mode reads the same formats from stdin, chunk by chunk (`src/m110d/appd_stream.h:50-113`).
- A rate that is a multiple of 2400 Hz is used as it is. Any other rate from 6840 Hz up is
  resampled to 48000 Hz by a rational polyphase Kaiser FIR: passband 0.4375·fmin, stopband
  0.5·fmin, 100 dB (`appd_input.h:124-188`). The stream form gives the same samples
  (`appd_stream.h:118-150`).
- The rate must then be an exact multiple of 2400. `sps = fs/2400` (`src/m110d/appd_rx.h:352-354`).
  There is no estimate of the input's true rate. A sound-card clock error is left to the clock
  fit and the timing loop (1.6).
- In the field path, gale-rx averages the 48 kHz recording's channels, decimates 1:6 to 8 kHz
  with `scipy.signal.resample_poly` and rounds to int16 (`tools/gale_rx.py:8338-8354`). It then
  runs `m110d_rx --stream` on that WAV as a file on stdin (`tools/gale_rx.py:9218-9221`).
  m110d_rx resamples it back up to 48 kHz. So the field receiver works at sps = 20, on audio
  that has passed through two resamplers.
- **Note [code]:** the field 110D pass runs on recordings, not on a live feed. It reads the file
  as fast as it can, so stream mode has no real-time deadline there.

### 1.2 Front end
- The receiver mixes the real input with a fixed 1800 Hz carrier (Table D-I) and filters it with
  an SRRC, β = 0.35, ±8 symbols: 321 taps at 48 kHz (`appd_rx.h:83-119`, constants in
  `src/m110d/appd_tables.h:21-24`). The carrier phase is `i % fs`, which is exact because 1800 Hz
  is a whole number of cycles per second (`appd_rx.h:108`).
- The receiver removes the frequency offset after the matched filter, by a phase ramp in `at()`
  (`appd_rx.h:432-439`). The matched filter stays centred on 1800 Hz whatever offset is found.
- `at()` reads a fractional sample position by linear interpolation (`appd_rx.h:436`). At sps = 20
  on a ±1620 Hz baseband signal its error is about −57 dB [inf, (π·1620/48000)²/8]. At 9600 Hz
  input (sps = 4) it would be much larger, but the field path never uses such a rate.
- There is no DC removal, no AGC, no notch, no impulse blanker, and no clipping detection.

### 1.3 Burst detection and preamble search
- The search slides the nine-symbol fixed section of the preamble (288 chips) along the input,
  with the PN restarting per symbol and running continuously (STD-AMB-001), both tried
  (`appd_rx.h:673-685`). The time grid is sps/4, there are 9 frequency bins 25 Hz apart (±100 Hz),
  and each 32-chip part is correlated coherently and the parts are summed non-coherently
  (`appd_rx.h:472-550`).
- The best cell is refined to the sample over the neighbouring bins (`appd_rx.h:541-548`).
- The single-symbol shape (32 chips) is also searched when the nine-symbol metric is below 0.7
  (`appd_rx.h:689-702`).
- Gates: 0.35 for the nine-symbol shape and 0.5 for the single-symbol shape (`appd_rx.h:574-576`).
  The order of locks follows significance over the noise mean (`appd_rx.h:584-600`).

### 1.4 Preamble reading
- **Frequency.** `fo_` = the bin, plus the phase step between 8-chip parts (unambiguous to
  ±150 Hz), plus the phase step between 32-chip parts (±37.5 Hz). It is measured on the one
  super-frame where the lock was found (`appd_rx.h:555-567`, `666`). With the single shape only
  the 8-chip step is available. **`fo_` is then fixed for the whole burst** (it is changed only
  for WID 0, `appd_rx.h:925-940`).
- **Clock.** `fit_clock` fine-times the fixed section of every super-frame that correlates, and
  fits a line through those times. The slope gives `rate_`, the receive clock ratio
  (`appd_rx.h:788-833`). The search window for the first neighbour is ±0.4 symbol, which covers
  about ±700 ppm [inf: 8 samples / (576·20)]. With one super-frame (the single shape, M = 1)
  `rate_` stays at 1. With the live default of M = 3 (`m110d_tx/main.cpp:6`; gale-tx passes no
  `--superframes`, `tools/gale_tx.py:170`), the fit uses at most three points spread over 0.48 s.
- **Down-count and WID.** For each super-frame that correlates above the gate:
  - the 4 count di-bits are decided by a coherent 4-ary Walsh decision against the
    fixed-section gain (`appd_rx.h:723-732`);
  - a super-frame whose count fails the parity check is skipped (`appd_rx.h:885-886`);
  - the WID scores are summed over the super-frames that pass, and each WID di-bit is decided
    on the sum (`appd_rx.h:887-906`). The 3-bit checksum is checked (`appd_rx.h:155-165`, D.5.2.1.3.2).
  - Data start = last super-frame seen + (its count + 1) super-frames (`appd_rx.h:910`). Only
    for WID 0 and 1 is the data start voted across super-frames (`appd_rx.h:911-922`).
- **When the read is wrong:**
  - A bad WID checksum means the payload is skipped (`appd_rx.h:1115`).
  - A checksum that passes on a wrong WID (3 bits of check) decodes the wrong waveform, and the
    result is garbage.
  - A wrong but parity-valid count on the last super-frame misplaces the data start by whole
    super-frames (576 symbols). For WID ≥ 2 nothing checks it. The first mini-probes then fail
    their fit, and the signal is declared ended (1.8).
  - A K = 9 WID is reported and not decoded (`appd_rx.h:1116`).
- **Super-frames and TLC:** handled for up to ±31 super-frames around the lock
  (`appd_rx.h:868-869`). The TLC is not used, which is correct, because D.5.2.1.2 says it is
  "exclusively for radio and modem TGC and AGC".
- WID 0 has two fall-backs: a joint Walsh read and a RAKE read (`appd_rx.h:612-623`, `949-1013`).

### 1.5 Carrier frequency, WID 1-13
- The coarse offset is held from the preamble (1.4).
- The residual is tracked by a second-order loop that runs on the mini-probes, in
  `track_probes` (`appd_rx.h:1267-1384`):
  - The rotation from one probe centre to the next is measured on the one-tap probe gain and
    unwrapped about the loop's prediction (`appd_rx.h:1356`). So **a residual error larger
    than 1/(2·Tf) at the first probe aliases**. Tf = U + K symbols:
    - WID 1-2: Tf = 96, ±12.5 Hz;
    - WID 3-4: Tf = 128, ±9.4 Hz;
    - WID 5-10 and 13: Tf = 288, **±4.17 Hz**;
    - WID 11-12: Tf = 384, **±3.1 Hz**.
  - Only WID 1 searches the initial residual first, ±37.5 Hz in 2.5 Hz steps
    (`appd_rx.h:1279-1304`).
  - Loop gains: 0.5 and 0.15 per probe, or 0.15 and 0.01 for WID 1 and for WID 10 Long
    (`appd_rx.h:1313-1315`).
  - A probe with q < 0.3 coasts (`appd_rx.h:1365-1375`). WID 1-4 and WID 10 Long also zero the
    drift term on a fade (`appd_rx.h:1269-1270`).
- **Within a data frame there is no carrier-phase tracking.** Phase comes only from the
  rotation between probe CIRs, linear across the frame. The data-aided pass can bend that into
  a quadratic (`appd_rx.h:1769-1770`, `1862-1896`). There is no per-symbol decision-directed
  phase loop for WID 1-13.

### 1.6 Symbol timing
- The preamble gives the clock ratio (1.4).
- During data, `tau` is trimmed per probe in `track_probes` (`appd_rx.h:1316-1347`):
  - The probe is correlated at tau and at tau ± sps/4, and a parabola through |gain| gives the
    offset.
  - The loop is second order with gains 0.15 and 0.01, and dtau is clamped to ±1000 ppm.
  - It updates only when q ≥ 3/√K: 0.61, 0.53 and 0.43 for K = 24, 32 and 48
    (`appd_rx.h:1415`).
- Within a frame, tau is interpolated linearly between the two probes (`appd_rx.h:1770`).
- The equaliser's CIR support (the set of delays) is chosen once per transmission (1.7). Only
  the tap values change from probe to probe.

### 1.7 Channel estimation and equaliser, WID 1-13
- **Channel estimate** (`src/m110d/appd_eq.h`, `appd_rx.h:1455-1745`):
  - The receiver averages a periodic power-delay profile over the probes, up to the first two
    probes in a row with low q (at least 4 probes).
  - It thresholds the profile at 4× its lowest-third floor, then unwraps it into a span of at
    most K − L delays. The strongest delay must sit at |d| ≤ L/2. Each unwrapping is scored by
    a least-squares fit, and ties within 2.5× go to the shortest span.
  - It refines the support over the chosen arc ±2 delays at 2.5·σ²/L, and drops taps when the
    probe leaves too few clean observations.
  - **The support is symbol-spaced, sparse, and fixed for the burst.** The span is limited to
    K − L symbols: 23 for WID 1-2, 16 for WID 3-10 and 13, 11 for WID 11-12 (Table D-XXI,
    `appd_eq.h:12-17`).
  - The CIR is a least-squares fit on every probe (`appd_rx.h:1647-1685`).
- **Equaliser** (`appd_eq.h:157-226`, `appd_rx.h:1749-1929`):
  - It is a block MMSE-DFE per data frame, between two known probes. The CIR is linear between
    the two probe fits. Feedback runs backwards from the following probe, or forwards for the
    WID 10 Short retry.
  - Regularisation λ = max(σ², 10⁻⁴·channel power)/Es (`appd_rx.h:1734`).
  - Pass 2 is data-aided: the first pass's hard decisions give a CIR at the frame centre, which
    makes the trajectory quadratic. The receiver keeps whichever pass has the lower decision
    error (`appd_rx.h:1862-1896`). So it is decision-directed inside the frame and probe-trained
    across frames.
  - Soft weights are 1/(predicted variance + excess decision error over ±16 symbols)
    (`appd_rx.h:1902-1919`).
- `--eq off` gives a one-tap gain per probe, interpolated (`appd_rx.h:1174-1185`).
- The probes in use are the base sequences of Table D-XXI and the cyclically shifted boundary
  variant (`appd_tables.h:96-114`). The choice between the two is made per probe
  (`appd_rx.h:1330-1353`, `1660-1669`).

### 1.8 End of signal
- **With the equaliser:** the signal ends at the first two probes in a row whose fit falls below
  the noise p90 (`appd_rx.h:1643-1703`). WID 1-4 need 200 ms of low fits instead of two probes
  (`appd_rx.h:1690-1691`). WID 1 can also resume after two ultra-short blocks' worth of good
  probes (`appd_rx.h:1704-1713`). **WID 5-13 end after two low probes, which is 240 ms (WID 5-10
  and 13) or 320 ms (WID 11-12).**
- **One-tap path:** the first probe with q < 1.75/√K ends the signal (`appd_rx.h:1150-1151`).

### 1.9 Gain reference for QAM
- The equaliser output is at unit gain relative to the mini-probe (unit-amplitude PSK).
- The QAM points are the Table D-VII…D-X values (peak 1.0, `src/m110d/appd_constellations.h`).
  They are scaled by `qam_scale`, **1.0 by default, fixed** (`appd_rx.h:284`,
  `src/m110d/appd_qam.h:62-73`, `appd_rx.h:1811-1814`, `1725-1731`).
- `--qam-scale 0` scales each frame by RMS instead. The doc reports −54 dB EVM with the fixed
  scale against −35 dB with RMS on the clean set [doc] (`appd_qam.h:49-53`).
- **No estimate of the constellation's shape** (AM/AM) is made.

### 1.10 Soft demapping
- **BPSK** (WID 1-5): de-scramble by multiplying by conj(8PSK scrambler value); soft bit =
  Re(z)·weight (`appd_rx.h:1186-1193`).
- **QPSK, 8PSK, 16/32/64/256QAM** (WID 6-13): exhaustive max-log over all 2^b points, with the
  scrambler applied per symbol, PSK as a mod-8 add and QAM as an XOR. Soft value =
  weight·(d1 − d0)/a² (`appd_qam.h:56-107`). There is no noise-variance scaling apart from the
  equaliser weight [doc admits it, `docs/110d-appd.md:1703`].
- The scrambler resets to 1 at each data frame. It shifts 3 times per symbol for BPSK and PSK
  and b times for QAM (`appd_tables.h:198-208`).
- The QPSK shift count is the code's reading: the standard "does not state" it
  (`appd_qam.h:48-49`; that is the tables reviewer's area).

### 1.11 De-interleave and decode
- The receiver fills the block from frames in order, from the first data frame
  (D.5.3.1 alignment). Fetch is `coded[n] = blk[(n·inc) mod size]` (`appd_rx.h:1198-1202`).
- **Boundary probes are recorded but never used** to check or re-establish block alignment
  (`appd_rx.h:1165`).
- Depuncture and repetition: pattern columns run per pair over the repeated stream; repeats are
  summed (`appd_rx.h:203-215`). Rates are as in Table D-XLIX/D-L (`appd_tables.h:130-146`).
- Decoding is a tail-biting soft Viterbi, K = 7, 64 states, decoding around the circle with 96
  pairs of wrap-around (`appd_rx.h:220-274`). The output is rotated by 6 bits
  (`appd_rx.h:1222`). **K = 9 is not implemented** (`appd_rx.h:21`, `1116`).
- Every block is decoded and appended. There is no per-block failure flag. `reencode_agree` is
  the only quality figure (`appd_rx.h:1218-1234`).

### 1.12 EOM and output
- After each block, the receiver scans all decoded bits for 0x4B65A5B2 (D.5.4.5.1;
  `appd_rx.h:1931-1944`). It outputs whole bytes up to the EOM, MSB first. **A partial final
  byte is dropped** (`appd_rx.h:1236-1241`).
- Without an EOM, every decoded bit up to the end of the signal is output.
- Output is key=value lines (`m110d_rx/main.cpp:45-106`).

---

## 2. Stream mode against file mode

**What is the same.** Every stream decode is a fresh `AppDRx::run` over the buffered segment
(`appd_stream.h:237-243`). Demodulation is therefore file mode applied to a growing buffer, and
the resampler is sample-exact (`appd_stream.h:10-12`, `118-150`). Small input chunks do not
matter: the receiver processes the accumulated buffer, never the chunk (`m110d_rx/main.cpp:215-219`).

**What differs** [code]:
1. **Detection.** `detect()` runs on each new 1 s plus 0.5 s of overlap (`appd_stream.h:162`,
   `202-211`). It needs a valid down-count and WID checksum. A weak single-symbol lock also needs
   a fit to the first probe (`appd_rx.h:377-416`). A lock without a full super-frame after it
   waits for more input (`appd_stream.h:215-218`). File mode searches the whole file and takes
   the single strongest preamble (`appd_rx.h:595-637`), so a file holding several bursts decodes
   only one of them in file mode.
2. **Search window.** Until the preamble is read, the search covers [seg0, t_det + 8 s]. After
   that it is confined to [preamble_start − 0.1 s, data start] (`appd_stream.h:240-241`, `264-268`).
3. **Re-run cadence.** The decoder re-runs every 0.5 s until the preamble is complete, then every
   max(1 s, 0.2 × segment) (`appd_stream.h:225`, `258`, `273-274`). Output can come up to
   0.2 × the segment late (the doc measures 3.5 s on 19 s) [doc].
4. **Completion** (`appd_stream.h:269-271`). A message is emitted when:
   - the EOM decodes; or
   - the decoder says the signal ended (`end_by_input` false) and 1 s more input has arrived; or
   - 1 s after the preamble for K = 9; or
   - at the cut; or
   - at EOF.
   After an emission, search resumes at the decoded end (`appd_stream.h:278-282`). **When the
   end rule of 1.8 fires early, the rest of that burst is lost for good:** no preamble follows,
   so nothing re-acquires it. File mode makes the same cut, but file mode is never used in the
   field.
5. **Time cap.** `--max-message` defaults to 120 s (`m110d_rx/main.cpp:114`); gale-rx passes none
   (`tools/gale_rx.py:9220-9221`). A segment that reaches it is emitted as decoded so far
   (`stream_note=cut`), and the remainder of the burst is dropped (`appd_stream.h:246`, `279`).
   **`--max-message 0` does not mean unlimited:** `cut` is then true on every attempt
   (`appd_stream.h:163`, `246`).
6. **Unreadable detection.** A detection that gives no valid WID within 8 s + 1 s is dropped
   (`appd_stream.h:252-256`).
7. **History.** 1.5 s before the detection is kept (`appd_stream.h:162`, `221`). Between bursts
   2 s are kept (`trim(end − overlap − hist)`, `appd_stream.h:229`). The doc says 3 s
   (`docs/110d-appd.md:1580`).

**Burst-length limits by WID and interleaver.** These are computed from Tables D-XI, D-XII and
D-XXXVII as coded in `appd_tables.h:166-182` [inf: arithmetic].
- Preamble at the live default (TLC 4, M = 3): 1856 symbols = 0.773 s.
- One interleaver block lasts:

  | Interleaver | WID 1-2 | WID 3-4 | WID 5-10, 13 | WID 11-12 | WID 0 |
  |---|---|---|---|---|---|
  | US | 0.16 s | 0.107 s | 0.12 s | 0.16 s | none |
  | S | 0.64 s | 0.427 s | 0.48 s | 0.64 s | 0.53 s |
  | M | 2.56 s | 1.71 s | 1.92 s | 2.56 s | 1.92 s |
  | L | 10.24 s | 6.83 s | 7.68 s | 10.24 s | 7.68 s |

- **The only limit that depends on burst length is the 120 s cut.** On the Long interleaver it
  is reached at about:
  - WID 0: 15 blocks, about 1 kB;
  - WID 1: 11 blocks, about 2 kB;
  - WID 10: 15 blocks, about 138 kB;
  - WID 12: 11 blocks, about 225 kB.

  So the cut hits long messages at low rates, never the high-order WIDs at realistic sizes.
- Memory is about 40 B per 48 kHz sample, so 230 MB at the cap [doc].
- Nothing else scales with burst length in stream mode. The run time of one attempt grows
  linearly with the segment (the 321-tap filter over the whole segment, `appd_rx.h:112-117`).
- **A burst without an EOM** completes only by the signal-lost rule plus 1 s, the cut, or EOF.

---

## 3. What scales with burst duration or constellation order

| Quantity | Set | Updated | Scales with | Ref |
|---|---|---|---|---|
| Coarse carrier `fo_` | once, on one preamble super-frame | never (WID 1-13) | any frequency change between that super-frame and the data, e.g. settling after key-up, lands on the loop | `appd_rx.h:666`, `1305` |
| Residual frequency loop | 0 at the first probe | per probe, unwrap ±1/(2Tf) | the capture range shrinks with Tf: WID 11-12 ±3.1 Hz, WID 5-10/13 ±4.2 Hz | `appd_rx.h:1326-1379` |
| Clock ratio `rate_` | preamble fit (≤ 3 points at M = 3) | never | error × burst length = timing drift the tau loop must remove; doc: tens of ppm off on multipath [doc] | `appd_rx.h:788-833`; `docs/110d-appd.md:1714` |
| tau | per probe, gated at q ≥ 3/√K | probe rate | missed updates in fades, while drift accumulates | `appd_rx.h:1335-1347` |
| CIR support (delays) | once per burst | never | a drifting or changing channel moves energy off the support | `appd_rx.h:1455-1638` |
| Intra-frame phase | linear (or quadratic) between probes | never per symbol | phase noise and hum FM. Tolerance shrinks with constellation order; frames are longest for WID 11-12 (360 + 24) | `appd_rx.h:1769-1770`, `1877-1886` |
| QAM amplitude scale | fixed 1.0 vs probe | never (default) | AM/AM, ALC or AGC errors. Fatal first for 256QAM, then 64, 32, 16QAM | `appd_rx.h:284`, `appd_qam.h:62-73` |
| λ floor | −40 dB of channel power | per burst | an SNR ceiling of 40 dB; harmless | `appd_rx.h:1734` |
| End-of-signal rule | 2 probes (WID 5-13), 200 ms (WID 1-4) | — | a longer interleaver loses more per cut; a Long block is lost whole | `appd_rx.h:1690-1703` |

**Constants tuned on low-order or specific cases** [code; their measured basis is in the
comments]:
- Tracking gains measured on "files 29 and 41", WID 7 and 10 (`appd_rx.h:1317-1320`).
- Equaliser thresholds and ties set on WID 7/10/12 cases "not swept" (`appd_rx.h:1505-1508`,
  `1530-1531`, `1583-1585`; `docs/110d-appd.md:211-212`).
- Special branches for WID 1 and WID 10 Long only (`appd_rx.h:1269-1270`, `1299-1304`,
  `1313-1315`). So WID 8, 9, 11 and 12 on Long run the fast loop and the 2-probe end rule, which
  no test was tuned on.
- The WID 10 Short phase retry (`appd_rx.h:364-365`, `1086-1111`).

**Precision:** all double, no fixed point. Viterbi metrics are renormalised per step
(`appd_rx.h:242-243`). The int16 input quantisation leaves about 90 dB of range. No precision
limit is visible [code].

---

## 4. Tolerance, from the code

| Impairment | WID 0 | WID 1-2 | WID 3-4 | WID 5-10, 13 | WID 11-12 | Basis |
|---|---|---|---|---|---|---|
| Carrier offset, acquisition | ±112.5 Hz | same | same | same | same | 9 bins of 25 Hz, `appd_rx.h:472-473`. The 8-chip refinement is unambiguous to ±150 Hz around the bin (`appd_rx.h:552-566`) |
| Residual error at the first data probe (preamble estimate vs data) | DD loop, not analysed | ±12.5 Hz (WID 1 also searches ±37.5 Hz) | ±9.4 Hz | **±4.17 Hz** | **±3.1 Hz** | unwrap about the prediction, `appd_rx.h:1326-1356` |
| Frequency rate | — | second-order loop; the doc measures the D.6.5 3.5 Hz/s sweep [doc] | | | | `appd_rx.h:1376-1379` |
| Sample-clock offset, preamble fit | needs ≥ 2 super-frames; about ±700 ppm first-neighbour window | same | same | same | same | W = 0.4 symbol, `appd_rx.h:790` |
| Sample-clock offset, tracking | its own loop | dtau clamp ±1000 ppm; the capture with low gains is NOT DETERMINABLE without a run | | | | `appd_rx.h:1320-1323` |
| Delay spread (span of support) | RAKE ±7 chips | 23 symbols, 9.6 ms | 16 symbols, 6.7 ms | 16 symbols, 6.7 ms | 11 symbols, 4.6 ms | K − L, `appd_eq.h:12-17`, `appd_rx.h:1525` |
| Level change | — | per probe, every 40 ms | 53 ms | 120 ms | 160 ms | linear gain or CIR between probes |
| Dropout before the signal is declared ended | Walsh rules | about 200 ms | about 200 ms | 2 probes, about 240 ms | 2 probes, about 320 ms | `appd_rx.h:1690-1703` |
| Phase noise / FM within a frame | DD loop | none beyond linear or quadratic interpolation over 40-160 ms | | | | `appd_rx.h:1769-1770` |
| AM/AM (non-linear transmitter, ALC) | n/a | n/a (BPSK) | n/a | the QAM WIDs (8-10, 12) have none | none | fixed `qam_scale` |
| Radio audio filter | — | doc: survives one 300-2700 Hz 8-pole filter | same | same | WID 11 marginal, WID 12 fails noiseless at 300-2700 Hz | [doc] `docs/110d-appd.md:1663-1682` |

**What the code cannot tell, and the measurement that would:**
- Clock-loop capture: a ppm sweep on WID 8, 9, 11 and 12 Long (E4).
- Tolerance to frequency settling: a frequency step at the data start (E3).
- AM/AM: a soft-limiter sweep (E2).
- Two cascaded radio filters (transmit and receive): E1.
- Phase noise: E6.

---

## 5. Test coverage

**Gated by ctest** (`CMakeLists.txt`):
- `test_appd_preamble` checks only the transmitter's preamble chips (`test/110d/test_appd_preamble.cpp`).
- `appd_interop_quick` (`CMakeLists.txt:439-443`) runs m110d_tx → m110d_rx:
  - SHORT interleaver for every WID, plus the 5 variants: 19 cases;
  - first rate only (48 kHz), **clean channel**, about a 100-character message;
  - pass = WID, interleaver, EOM and exact text (`test/110d/interop.py:1-31`).
  - The transmitter and receiver come from the same repo and the same readings of the
    standard.
- `appa_lan_110d` covers the LAN wrapper; not inspected.

**Gated by T1 in greybeard-ale:** `tests/test_m110d_wid0_poor.py`. WID 0 Long, 20-super-frame
preamble, ITU Poor at −1 dB, 4 seeds × 576 bytes. Pass = every bit right.

**Run by hand, not gated** (needs the external interop set `<set>`):
- `test/110d/score.py`: 60 clean files from another transmitter.
- `test/110d/stream.py`: the 60 as one stream, plus 1 h of noise.
- `test/110d/channel.py` matrices:
  - by default only on files 1, 13, 53, 29 and 41 = **WID 0, 3, 13, 7 and 10, SHORT**
    (`test/110d/channel.py:210`);
  - the doc says WID 1, 2, 11 and 12 SHORT also ran drift, ppm and fading
    (`docs/110d-appd.md:104-106`) [doc].
- Band matrix: all 60 files, one seed, **one filter** [doc].
- BER smoke and long runs: WID 0, WID 1 and WID 10 [doc].

**Impairments:**
- Frequency offset (`--foff`, ±75 Hz), drift and sweep, and clock offset (`--ppm` ±500,
  `--ppm-drift`) are in the matrices. They run **one at a time**, at 30 dB, on the 5 SHORT files
  (`test/110d/channel.py:94-109`).
- **No condition combines** a clock offset and a carrier offset with a band filter and fading.
  The only overlay is `--bandpass` on the default matrix.
- **Never under any impairment:** WID 8 and 9, except one band-matrix seed. Medium and Long
  interleavers on WID 2-9 and 11-13.
- **Never at all:**
  - a transmitter-side filter cascaded with a receiver filter (the simulator has one filter
    stage, after the noise: `src/channel/appe_channel.h:16-20`);
  - a non-linear transmitter (ALC, PA compression, clipping), apart from 16-bit output
    clipping, which is only counted;
  - radio AGC;
  - LO phase noise or hum FM;
  - a frequency step or settling at key-up;
  - DC offset or impulse noise;
  - a dropout inside a burst.
- **Independent TX and RX clocks:** only as `--ppm` on the simulator, one-sided, on short bursts.

**Pass criterion:** one decode per burst with a text-prefix match (`test/110d/channel.py:14-18`).
This is not the Table D-LXIV BER (≤ 1e-5 over 60 min AWGN or 5 h Poor, Long interleaver,
20-super-frame preamble; D.6.1), except for WID 0, 1 and 10 [doc].

**The channel simulator** (`src/channel/appe_channel.h:1-21`):
- **can model** clock offset and drift, Watterson multipath with Gaussian Doppler, frequency
  offset, drift and the D.6.5 sweep, AWGN in a stated bandwidth, and one Butterworth band-pass
  after the noise;
- **cannot model** any non-linearity, AGC or ALC, phase noise, a transmitter filter before the
  noise, a filter cascade, a frequency step, or dropouts. It reads 16-bit PCM only.

---

## 6. Conformance to Appendix D on receive-relevant points

1. **D.4.1, Block 1:** WID 0-13 at 3 kHz with K = 7 are implemented. K = 9 is detected and
   refused, which is acceptable for Block 1.
2. **D.6.1 (Table D-LXIV):** the method the standard requires is BER ≤ 1e-5, Long interleaver,
   20-super-frame preamble, 60 min AWGN and 5 h Poor. Measured that way only for WID 0, and in
   part for WID 1 and 10 [doc]. For WID 2-9 and 11-13, whether the requirement is met is
   **NOT DETERMINABLE** from the repo.
3. **D.6.1, last paragraph:** with radios in the loop (no baseband interface) the required SNRs
   rise by 2 dB (3 dB at 9600 bit/s and above). With unlike modems another 1 dB. So a live
   two-radio link is not the D.6.1 condition, and the standard expects losses.
4. **D.6.4 (±75 Hz, WID 10 Long, 5 minutes, 2 ms spread, 1 Hz fading):** acquisition covers it
   by design (±112.5 Hz). It was tested on WID 10 **SHORT** single bursts only [doc]. Sustained
   5-minute operation on Long is not shown.
5. **D.6.5 (triangle sweep ±75 Hz at 3.5 Hz/s, 1 h, BER ≤ 1e-5 at 24 dB, WID 10):** tested as
   single SHORT bursts at 24 and 30 dB [doc]. The 1-hour BER is not shown.
6. **D.7:** the standard warns that QAM is sensitive to radio filters, turn-on transients, AGC
   and ALC. **The receiver has no means against AM/AM or AGC/ALC** (fixed QAM scale, no
   constellation-shape estimate). Its means against radio filters are limited to a sparse
   symbol-spaced equaliser. Fractional spacing was not tried [doc]. The standard places the
   pre-key feature on the transmitter.
7. **D.5.4.5.1 EOM:** implemented. Bits are delivered as whole bytes, and a partial final byte
   is dropped [code].
8. **D.5.4.5.3 / D.5.4.6 c (maximum message duration in interleaver blocks, 0 = unlimited):** not
   implemented. `--max-message` is in seconds, and 0 cuts at once (section 2 item 5).
9. **D.5.4.4 EOT:** an optional receive feature, not implemented. That is allowed.
10. **D.4 / D.5.2.2 broadcast and late entry** (acquire on the boundary probe with the WID known):
    not implemented. Boundary probes are only reported.
11. **D.5.1** guarantees the transmitter's symbol rate and carrier to 10 ppm. The receiver does
    not rely on this: its clock range is about ±700-1000 ppm.
12. **Assumed and not guaranteed:**
    - That QAM data and probes keep the Table amplitude ratio through the whole chain (a linear
      channel).
    - That the carrier offset between the preamble super-frame and the first data probes is
      within ±3-4 Hz for WID 5-13. The standard requires sync to hold under a 3.5 Hz/s sweep;
      a key-up step is not covered.
    - That the channel's delay support stays fixed for the burst.

---

## 7. Ranked candidate defects and limits

Common set-up for every experiment. Run it on a do_compute host, never on Saga or Munin.

```sh
R=<checkout at b6808e64>/third_party/m110-modem; W=<scratch, not /tmp>; export TMPDIR=$W/tmp; mkdir -p $TMPDIR
cmake -S $R -B $W/build -DCMAKE_BUILD_TYPE=Release && cmake --build $W/build --target m110d_tx m110d_rx m110d_chan -j
B=$W/build/bin   # (set_target_properties RUNTIME_OUTPUT_DIRECTORY, CMakeLists.txt:85)
MSG="$(python3 -c 'print(("110D review payload 0123456789 "*100)[:3000])')"   # 3000 bytes
for w in 1 3 5 7 8 9 10 11 12; do for il in s l; do
  $B/m110d_tx --wid $w --interleaver $il --text "$MSG" --lead 1 --tail 2 --rate 48000 -o $W/tx_${w}_${il}.wav; done; done
```

Decode each WAV with `$B/m110d_rx X.wav`. Read these lines: `payload_note`, `blocks`,
`reencode_agree`, `probe_quality`, `eq_snr_db`, `evm_db`, `qam_scale`, `eom`, `text`. Also run
the stream form, `$B/m110d_rx --stream < X.wav`. To match the field path, first downsample to
8 kHz: `resample_poly(x,1,6)`, int16, as `tools/gale_rx.py:8349` does.

### C1. Radio filters at both ends against a sparse, symbol-spaced equaliser. Highest likelihood.
- **Where:**
  - fixed 1800 Hz SRRC (`appd_rx.h:104-119`);
  - support thresholding and span ≤ K − L (`appd_rx.h:1493-1611`);
  - symbol-spaced block DFE (`appd_eq.h:157-226`).
- **Why:**
  - An SSB filter edge (especially the low edge) adds a long, dense, low-level ISI tail.
  - Taps below the 4×floor / 2.5σ²/L thresholds and delays outside ±(K − L) are not modelled.
    What remains sets an SINR floor.
  - The doc measured one 300-2700 Hz filter: 256QAM EVM −23.7 dB (WID 12 fails even
    noiseless) and 64QAM −21.6 dB (WID 11 lost one file at 30 dB) [doc,
    `docs/110d-appd.md:1663-1682`].
  - Two radios put two filters in cascade, which has never been run.
  - Table D-LXIV needs 21 dB for WID 10, 24 for WID 11 and 30 for WID 12 on AWGN.
- **Hits:** WID 12 first, then 11 and 10, maybe 9. Every interleaver. WID 1-7 survive.
- **In the field:** acquired, `wid_checksum=ok`, `probe_quality` high, `evm_db` around −15 to −22,
  `reencode_agree` < 0.9, garbage or no text, no EOM.
- **Confidence:**
  - single filter: measured by earlier sessions, not rerun here;
  - cascade: inferred.
- **Experiment E1:**
  ```sh
  for f in tx_*; do
    $B/m110d_chan --bandpass 300:2700 $W/$f $W/a.wav                          # TX filter, no noise
    $B/m110d_chan --snr 30 --seed 1 --bandpass 300:2700 $W/a.wav $W/b.wav   # RX filter
    $B/m110d_rx $W/b.wav
  done
  ```
  Compare with one filter and with none. **Expected if C1 holds:** WID 10-12 fail with two
  filters, `evm_db` worse than about −20, WID ≤ 7 pass. Repeat with 300:3000 and 200:2800.

### C2. Amplitude non-linearity (ALC or PA compression, RX AGC) against the fixed QAM scale
- **Where:**
  - `qam_scale = 1.0` default (`appd_rx.h:284`, `appd_qam.h:62-73`, `appd_rx.h:1811-1814`);
  - no constellation-shape estimate;
  - gain interpolated between probes (`appd_rx.h:1780-1784`).
- **Why:**
  - The unit-amplitude PSK probes set the gain reference. QAM points are taken at their Table
    amplitudes relative to them.
  - Compression shrinks the high-PAPR QAM data relative to the probes and squeezes the outer
    rings. AGC moving inside a frame is not tracked.
  - D.7 names AGC, ALC and turn-on transients for QAM.
- **Hits:** WID 8-10 and 12 (16/32/64/256QAM; WID 11 is 64QAM too), in order of constellation
  size. PSK WIDs are immune to the scale.
- **In the field:**
  - `evm_db` poor while `eq_snr_db` is good;
  - `point_max_err` large on the outer points;
  - the text decodes better with `--qam-scale 0`.
- **Confidence:** inferred, not measured.
- **Experiment E2:**
  ```sh
  python3 -I -c 'import sys,wave,numpy as n;r=wave.open(sys.argv[1]);x=n.frombuffer(r.readframes(r.getnframes()),"<i2")/32768;g=float(sys.argv[3]);y=n.tanh(g*x/0.5)/n.tanh(g)*0.5;w=wave.open(sys.argv[2],"wb");w.setparams(r.getparams());w.writeframes((y*32767).astype("<i2").tobytes())' tx_10_s.wav nl.wav G
  ```
  - Use G = 0.5, 1, 1.5, 2, 3, i.e. from about 0.1 to 3 dB compression at the 0.5 peak.
  - Then `m110d_chan --snr 30`, and decode both default and with `--qam-scale 0`.
  - **Expected if C2 holds:** WID 8-12 fail at G ≥ about 1.5, WID 1-7 still pass, and
    `--qam-scale 0` recovers part of it.

### C3. Residual-frequency capture after the preamble: ±4.2 Hz (WID 5-10, 13), ±3.1 Hz (WID 11-12)
- **Where:**
  - `fo_` measured once, on one preamble super-frame (`appd_rx.h:555-567`, `666`);
  - the probe loop starts at fr = 0 and unwraps about its prediction (`appd_rx.h:1274`,
    `1326-1356`);
  - only WID 1 searches first (`appd_rx.h:1299-1304`).
- **Why:**
  - If the radio's frequency moves by more than 1/(2Tf) between the measured super-frame and the
    first data probes, the first rotation aliases. Key-up settling over the 0.77 s preamble, with
    only 53 ms of TLC, would do this.
  - The loop then locks to f ± 1/Tf: probes line up, but mid-frame symbols are rotated by up to
    π.
  - Margins: WID 1-2 ±12.5 Hz (+37.5 Hz search for WID 1), WID 3-4 ±9.4 Hz.
- **Hits:** WID 5-13, all interleavers; WID 11-12 hardest. Matches "low orders decode" in shape.
- **In the field:**
  - `probe_quality` high and `eq_snr_db` decent;
  - `reencode_agree` near 0.5-0.6, garbage text;
  - `freq_offset_hz` plausible.
- **Confidence:** the capture range is read from code; that it happens in the field is inferred.
- **Experiment E3:** apply a frequency step Δ at the data start with numpy (analytic signal:
  `scipy.signal.hilbert`, multiply by `exp(j2π∫f)`, take the real part).
  - Data start = 1.0 s lead + 0.7733 s preamble.
  - Δ = 2, 3, 4, 5, 8, 12 Hz on WID 1, 3, 5, 7, 10 and 12 Short. Also an exponential settle of
    10 Hz → 0 with τ = 0.3 s, starting at the burst.
  - **Expected if C3 holds:** WID 5-10 fail from about 4.2 Hz, WID 12 from about 3.1 Hz,
    WID 3 from about 9.4 Hz, WID 1 survives 12 Hz.

### C4. End-of-signal rule cuts a burst after 240-320 ms of poor probe fits (WID 5-13)
- **Where:** `appd_rx.h:1690-1703` (low_fits = 2 except WID 1-4); stream completion and no
  resume (`appd_stream.h:270-282`).
- **Why:**
  - Two consecutive probes whose fit falls below the noise p90 end the signal. Causes: a dropout,
    a deep flat fade, a timing slip, a burst of interference, or AGC recovery.
  - A Long block (7.68 or 10.24 s) cut anywhere before its end decodes nothing.
  - WID 1-4 tolerate 200 ms, and WID 1 resumes.
- **Hits:** WID 5-13. The Long and Medium interleavers lose everything; Short and Ultra-short
  lose the tail.
- **In the field:** `blocks=0` with `payload_note=no complete interleaver block`, or a truncated
  text without an EOM. `stream_end_s` well before the burst's real end.
- **Confidence:** read from code.
- **Experiment E5:** zero 250 ms in the middle of `tx_10_l.wav`, `tx_5_l.wav`, `tx_3_l.wav` and
  `tx_1_l.wav` (numpy), then `m110d_chan --snr 30`, then decode in file mode and with
  `--stream`. **Expected:** WID 5 and 10 give `blocks=0`, WID 1 and 3 decode.

### C5. No intra-frame phase tracking (phase noise, hum FM, fast AGC)
- **Where:** `appd_rx.h:1769-1770` (linear rotation ramp), `1877-1886` (quadratic CIR); no
  per-symbol phase-locked loop.
- **Why:** 64 and 256QAM need about 1° rms phase error. LO phase noise or a 50/100 Hz FM spur
  inside a 120-160 ms frame is not followed.
- **Hits:** WID 10-12 first (frames 288-384 symbols), then 8 and 9.
- **In the field:** `evm_db` floor without amplitude errors; rotation-shaped smearing.
- **Confidence:** inferred.
- **Experiment E6:** phase-modulate the analytic signal by β·sin(2π·100·t) with β = 1°, 2°, 4°,
  and separately by a random walk with σ = 0.05°/sample at 48 kHz. Then `--snr 35` and decode
  WID 7-12 Short. **Expected:** WID 12 fails first, then 10 and 11; PSK passes.

### C6. Untested and specially tuned paths: WID 8, 9, 11 and 12 on Long
- **Where:**
  - WID-specific loop branches for WID 1 and 10 Long only (`appd_rx.h:1269-1270`, `1313-1315`);
  - equaliser thresholds "not swept" (`docs/110d-appd.md:211-212`);
  - doc: 64QAM EVM 4.5 dB worse on two paths 1.2 symbols apart; WID 12 fails Poor at 30 dB
    (`docs/110d-appd.md:1422-1426`) [doc].
- **Why:** gains and gates were measured on WID 7 and 10 cases. The other Long cases have never
  run under any impairment.
- **Hits:** WID 8, 9, 11 and 12, Long and Medium.
- **Confidence:** read from code and doc.
- **Experiment E7:** `channel.py --matrix default,ppm,foff,fading --files <README rows of WID 8,
  9, 11, 12 Long and Medium> --seeds 3`, together with tx_*_l.wav through the same `m110d_chan`
  conditions. **Expected:** cells below the WID 7/10 SHORT results point here.

### C7. Clock: a three-point preamble fit, a low-gain gated tau loop, a support fixed for the burst
- **Where:** `appd_rx.h:788-833`, `1316-1347`, `1455-1638`.
- **Why:**
  - Independent sound cards on two machines give tens of ppm, plus the doc's tens-of-ppm fit
    error on multipath [doc].
  - Over a 7.7-10.2 s Long block, an uncorrected 30 ppm is about 0.3 ms, about 0.7 symbol.
  - The loop must remove it while gated off in fades. The CIR support does not move with it.
- **Hits:** the Long interleavers, high order first.
- **Confidence:** inferred. The doc's ppm matrix (270/270) used ~1-2 s SHORT bursts only.
- **Experiment E4:** `m110d_chan --snr 30 --ppm P` with P = ±30, ±100, ±300, and with
  `--ppm-drift 1`, on tx_{8,9,10,11,12}_l.wav. Then the same combined with E1's double filter
  and `--preset poor`. Decode with `-v` and look at the tau trajectory in `probes tracked`.
  **Expected if C7 holds:** failures rise with |P| on Long only, and `clock_ppm` differs from P.

### C8. Stream-mode limits: the 120 s cut, the late emission, and the 9 s drop
- **Where:**
  - `appd_stream.h:163`, `246`, `252-256`, `273-282`;
  - `m110d_rx/main.cpp:114`;
  - gale-rx passes no `--max-message` (`tools/gale_rx.py:9220-9221`).
- **Why:** a burst longer than 120 s is emitted at the cut and its remainder is dropped.
  `--max-message 0` cuts every message at once.
- **Hits:** long messages at low WIDs (WID 0 Long over about 1 kB, WID 1 Long over about 2 kB).
  Not the high-order WIDs.
- **Confidence:** read from code.
- **Experiment E9:** `m110d_tx --wid 1 --interleaver l --text "$MSG"` (3000 B, about 170 s), then
  `m110d_rx --stream < that.wav` against `m110d_rx that.wav`. **Expected:** stream prints
  `stream_note=cut` with a truncated text, file mode prints the whole message. Also run stream
  against file mode on every E1-E7 output: any difference other than timing is a stream defect.

### Lower-ranked
- **L1.** A wrong but parity-valid down-count on the last super-frame misplaces the data start;
  only WID 0 and 1 vote (`appd_rx.h:910-922`). There is also a false WID with a valid 3-bit
  checksum. Low at usable SNR. Experiment: decode `tx_10_s.wav` at −3…0 dB, 50 seeds, and count
  `wid_checksum=ok` with a wrong `wid` or wrong `counts`.
- **L2.** Matched filter fixed at 1800 Hz under a ±50-112 Hz offset (`appd_rx.h:107`). The doc's
  foff matrix passed ±75 Hz on WID 0, 3, 7, 10 and 13 SHORT [doc]. Never on WID 8, 9, 11 or 12.
  Experiment: `--foff ±50, ±75 --snr 30` on tx_{8,9,11,12}_s.wav.
- **L3.** The field input goes through two resamplers: `resample_poly` 1:6 with its default
  Kaiser(5), then m110d_rx 6:1. Its transition band is about 3.36-4.64 kHz [inf], above the
  3.42 kHz band edge. Probably harmless. Experiment: decode tx_12_s.wav at 48 kHz directly
  against the gale-rx 8 kHz path, and compare `evm_db`.
- **L4.** gale-rx averages the recording's channels (`tools/gale_rx.py:8348`). If the two channels
  are not copies of the same audio, the result is distorted. NOT DETERMINABLE from code: check
  the recordings' channel layout.
- **L5.** Clipping at the receive sound card hurts QAM before PSK. Experiment on the recordings:
  count samples at ±32767 in each 8 kHz WAV against WID.
- **L6.** Boundary probes are not used to confirm block alignment (`appd_rx.h:1165`), so an
  alignment error goes undetected. It is a diagnostic gap, not a failure cause by itself.

**Field-output map** (what the printed lines say; `m110d_rx/main.cpp:45-106`):

| Printed | Points to |
|---|---|
| no `message=` block at all | detection or preamble (section 1.3-1.4). This would be odd for high WIDs only, because the preamble is the same for every WID |
| `wid_checksum=bad` | preamble read |
| `payload_note=no complete interleaver block`, `blocks=0` | C4 (cut) or C3 (lost from the start) |
| `probe_quality` high, `reencode_agree` about 0.5-0.6 | C3 or C5 |
| `evm_db` poor, `eq_snr_db` good | C1, C2 or C5 |
| `stream_note=cut` | C8 |

---

## 8. Where `docs/110d-appd.md` overstates or contradicts the code

1. **"WID 1-13 in AWGN … 10/10 at the Table D-LXIV value for every WID"** (`docs/110d-appd.md:62-65`).
   Measured on the SHORT file, one burst per seed, by text match. Table D-LXIV is a BER
   requirement on the Long interleaver with a 20-super-frame preamble over 60 min (D.6.1). The
   wording reads as conformance and is not. The doc itself lists the BER work as a next step
   (`:229-230`).
2. **The channel-matrix totals** (foff 240/240, ppm 270/270, drift 105/105; `:24-25`, `:83-85`)
   cover 5 SHORT files: WID 0, 3, 7, 10 and 13 (`:76`), plus WID 1, 2, 11 and 12 SHORT for some
   matrices (`:104-106`). WID 8 and 9, and every Medium and Long interleaver, are absent. The
   doc's own "Limits" section says so (`:1695-1698`). The summary lines do not.
3. **ctest count contradicts itself:** "ctest passes 33/33" (`:67`) against "ctest 41/56 with the
   same 15 failures" (`:33`).
4. **Stream detection:** "The single-symbol fixed shape also needs metric 0.7" (`:1577-1578`).
   The code also accepts a weaker single lock when the first mini-probe fits
   (`appd_rx.h:396`, `403`, `410-412`). The header of `appd_stream.h:15-17` describes the code
   correctly.
5. **"Between transmissions 3 s of audio is kept"** (`:1580`). The code keeps overlap + history
   = 2 s (`appd_stream.h:162`, `229`).
6. **"memory bounded by `--max-message` (default 120 s)"** (`:56-57`) is true. The doc does not
   say that the cut drops the remainder of the burst, or that `--max-message 0` cuts at once
   (section 2 item 5).
7. **"Band-limited channel: WID 0-10 survive every filter tried"** (`:1675`). This is one seed, a
   single filter, clean or at 30 dB. A two-radio link has a transmitter filter and a receiver
   filter, which the simulator cannot cascade in one run (`src/channel/appe_channel.h:16-20`).
   Elsewhere the doc says "no real radio's audio path was measured" (`:1690-1691`, `:1707-1708`).
   The survival line should be read with that limit.
8. **What the doc and the code agree on:** the equaliser description (`:1332-1356`) matches
   `setup_eq` and `equalise_frame`. The ±112.5 Hz acquisition, the gates (`:1410-1422` against
   `appd_rx.h:1410-1422`), the K = 9 omission, and the fixed `qam_scale` default with its
   rationale (`appd_qam.h:52-53`) all match.

---

## What this review did not do

- It built and ran nothing (Alex's ruling during the job). Every "measured" figure above is
  either [doc] or an experiment to run.
- It did not review the transmitter, the table contents (scrambler counts, puncture patterns,
  interleaver increments, constellation values), the live recordings or the history; those
  belong to other workers.
- It did not read `appd_walsh.h` (WID 0) beyond its header and loop structure.
- It did not inspect `test/lan/appa_110d.py`.
