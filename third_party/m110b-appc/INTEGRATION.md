# Integrating the 110B Appendix C receiver

This is a self-contained C++17 receiver for the MIL-STD-188-110B Appendix C / STANAG 4539 waveform
(3200-12800 bit/s). It works on the modem layer only: payloads come out as bytes and are never
interpreted. It is built to drop into greybeard-ale beside the 110A and 75 bps decoders.

## Build

Needs CMake 3.16+ and a C++17 compiler. Nothing else (no FFTW, no Boost).

```
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build -j
./build/test_appc            # unit tests + loopback of all 31 modes, a minute or two
./build/test_appc --quick    # 16 modes, a few seconds
```

Targets: `appc` (static library), `appc_rx` (decoder CLI), `appc_tx` (test WAV writer), `appc_sim`
(channel-simulator trials), `test_appc`.

To vendor it into greybeard-ale, copy `src/` and add the library with `add_subdirectory` or list
the `.cpp` files. The receiver needs `appc_rx.cpp dsp.cpp fec.cpp tables.cpp appc_tx.cpp` (the
receiver reuses the symbol map from `appc_tx.cpp`). `wav.cpp` is only for the CLI and
`channel.cpp` only for tests.

## Library API (`src/appc_rx.h`)

```cpp
#include "appc_rx.h"
appc::RxConfig cfg;                       // defaults are the calibrated ones
std::vector<float> audio = ...;           // mono, any sample rate, any level
auto bursts = appc::decode_audio(audio, sample_rate, cfg);
for (auto& b : bursts) {
  // b.mode (rate + interleaver), b.start_s, b.end_s, b.freq_offset_hz,
  // b.blocks[i].snr_db / raw_ber / soft_ber, b.eom_seen, b.clean, b.bytes
  std::string line = appc::burst_json(b, index, payload_path);
}
```

- `decode_audio` is offline and whole-buffer: it scans the whole recording, decodes every burst it
  finds and returns them in time order. It is thread-safe (no globals); run several files in
  parallel if you like.
- `Burst::clean` is the quality flag: EOM seen, every block above the per-rate SNR and below the
  per-rate soft-BER and raw-BER limits, and at most 10% mini-probe sign mismatches. On simulated
  channels it gave no wrong pass in either held-out set (40 000 trials); see `docs/RESULTS.md`. A burst that is not
  clean still returns its best-effort bytes.
- `Burst::bytes` are packed least-significant bit first (`cfg.msb_first = true` flips it). The
  waveform text does not say which; see "Known limits".
- `Burst::variant` says which reading of the open points decoded the burst (0 = the standard as we
  read it). Set `cfg.variant = -1` (CLI `--variant auto`) to let the blocks name it: all 12 are tried on
  each block until one stands clear, and `Burst::variant_settled` (JSON `variant_settled`) says
  whether one did; until then, and when none does, variant 0 is used.

## CLI

```
appc_rx [--out-dir DIR] [--msb-first] [--mode 3200L] [--variant N|auto] [--threshold X] [--floor X]
        [--presence X] input.wav
```

Reads a mono or multi-channel WAV (8/16/24/32-bit PCM or float, any rate; channels are averaged).
Prints one JSON line per burst on stdout, then a summary line:

```
{"type":"burst","index":0,"waveform":"110B-AppC","mode":"6400L","bps":6400,"interleaver":"Long",
 "interleaver_frames":36,"mode_from_header":true,"start_s":1.250,"end_s":14.112,"start_sample":10000,
 "freq_offset_hz":-3.21,"detect_metric":0.91,"frames":108,"probes":108,"probe_sign_errors":0,
 "block_snr_db":[24.1,23.8,24.4],"block_raw_ber":[0.0012,0.0015,0.0011],
 "block_soft_ber":[0.000000,0.000000,0.000000],"bytes":17280,"bits":138240,"eom":true,
 "end_reason":"eom","variant":0,"variant_name":"scram=galois-left,punct=111001,T1-first","second_pass":true,"clean":true,
 "payload_file":"out/net_b000_6400L.bin"}
{"type":"summary","file":"net.wav","sample_rate":48000,"duration_s":60.000,"bursts":1,"clean":1}
```

Burst JSON also gives exact `reencode_errors` and `reencode_compared` totals from the
reported decode pass. They compare received hard decisions with the re-encoded
coded bits, excluding erasures. A compared count of zero means there was no
comparison (for example, in uncoded 12800 mode).

With `--out-dir DIR` each burst's bytes go to `DIR/<wav name>_bNNN_<mode>.bin`. Exit status is 0
when the file was read, whatever was found, and 2 when it could not be read (an error line is printed).

Test WAVs (file output only; nothing here can key a radio):

```
appc_tx --mode 9600S --random 4000 --out test.wav [--channel poor --snr 30 --freq 12 --ppm 20]
```

## Files

```
src/appc_rx.{h,cpp}   receiver: detection, frequency/timing, DFE + second pass, demap, deinterleave, Viterbi, EOM, gate
src/appc_tx.{h,cpp}   test-only transmitter (symbols, baseband, passband)
src/tables.{h,cpp}    preamble, mode block, probe signs, QAM tables, interleaver tables
src/fec.{h,cpp}       K=7 tail-biting code, rate-3/4 puncturing, soft Viterbi
src/dsp.{h,cpp}       RRC filter, resampler, complex helpers
src/channel.{h,cpp}   Watterson two-path simulator (AWGN, CCIR good/moderate/poor), offset, clock error
src/wav.{h,cpp}       WAV read/write
tools/                appc_rx, appc_tx, appc_sim CLIs; calib_gate.py
tests/test_appc.cpp   table checks against the standard's tables, FEC, loopback of every mode
docs/SPEC-NOTES.md    what we read from the standard and what we inferred
docs/RESULTS.md       simulator numbers per 1000 (tuning and held-out seeds)
results/              raw records behind docs/RESULTS.md and the scripts that made them
```

## Tests

- `test_appc`: every cell of Table 10, the 3200 and 12800 rows of Table 12, Table 13, the
  interleaver worked example, Tables 14/15, FEC round trips, then clean loopback of all 31
  rate/interleaver combinations at 8 kHz and 48 kHz with 0-2 AGC blocks.
- `appc_sim`: random payloads through transmitter, channel and receiver; prints exact-decode and
  wrong-pass counts per point (`--records` adds one line per trial on stderr).
- `results/run_calib.sh` (tuning seeds 1-30) and `results/run_heldout.sh` (held-out seeds
  100001-100100) rebuild the numbers in `docs/RESULTS.md`.

## Known limits

- Real air: the scrambler form, the generator tap order and the puncture mask were measured on two
  real 110B Appendix C recordings (T8) and the receiver now uses them; one decodes clean with EOM
  (`docs/SPEC-NOTES.md`, "Real air"). Pulse shape, 12800's EOM handling and the byte bit order are
  still inferred (marked INFERRED). T8's payload is neither clearly text nor random under either
  bit order, so it does not settle the bit order.
- After a gap in the recording (samples lost or added) the receiver finds the frame timing again
  when the gap is under 140 symbols, and erases what the gap took (`docs/SPEC-NOTES.md`, "Gaps in
  the recording"; JSON `slips` and `block_erased`). A longer gap, or one in a short interleaver
  block (more than 5% of its symbols erased), leaves the burst not clean.
- `--variant auto` names a variant only once a block decodes well enough to say (3200L from about
  9 dB on AWGN); below that it reports variant 0 with `variant_settled` false. The default (variant 0)
  is the reading measured on the air.
- Detection: a sync metric of 0.30 or more is taken as it stands; from 0.20 to 0.30 only when the
  first 12 mini-probes match the sync's channel at 0.40 or more (`docs/RESULTS.md`, "Detection under
  the sync threshold"). A burst under 0.20 is not found; inferred, not measured: neither is one under
  0.30 whose channel changes too much in the 1.4 s after the sync for its probes to match it.
- Offline only: it needs the whole recording. A streaming wrapper would buffer until the signal ends.
- 64-QAM (9600) and 32-QAM (8000) on the CCIR poor channel fall short of the standard's published
  figures (see `docs/RESULTS.md`).
- About 1-2% of moderate-channel bursts end early (`signal_lost`) in a long deep fade, even at
  high SNR; they are reported as not clean.
- Memory: the whole recording is held, about 0.4 GB per 1000 s of 8 kHz audio. greybeard-ale's
  gale-rx runs long recordings in pieces.
- 12800 bit/s is uncoded: the second pass is not applied, and its clean flag uses block SNR only
  (25 dB), which has not been calibrated.
- The clean flag was calibrated on simulated channels only.
