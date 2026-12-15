# 3G ALE: burst recognition, decoding and generation (stage 9, steps 1 to 3)

`ale3g-detect` finds the STANAG 4538 burst waveforms in channel audio and types each one,
BW0 to BW6 (step 1). `ale3g-decode` runs the same detector, then demodulates and decodes each
burst and checks it (step 2, [Decoding](#decoding-stage-9-step-2) below). `ale3g-gen` makes
BW0, BW1, BW2, BW3 and BW5 bursts as 8 kHz audio from PDU fields (step 3,
[Transmit](#transmit-stage-9-step-3) below). None is wired into `ale-scan` or a radio: each
reads or writes a WAV. The decoder also accepts a bounded WAV on standard input.

```
ale3g-detect [--accept X] [--anchor X] [--debug] FILE.wav
{"waveform": "3G-ALE", "mode": "BW5", "start_s": 0.68, "end_s": 1.69, "confidence": 0.74, "offset_hz": 35.3}
```

There is one line per burst, in time order, with the field names of `tools/modem_verdict.py`.

- **Input.** Any PCM WAV at any rate. The first channel is used.
- **`start_s`.** The first symbol of the TLC/AGC guard sequence; for BW3, the first preamble symbol.
- **`end_s`.** The standard's length for BW0, BW1, BW4 and BW5. For BW2 and BW3 it is measured: BW2 from its known frame symbols, BW3 from the energy. For BW6 it is the length measured on T9.
- **Resolution.** Times are given to 10 ms.
- **`confidence`.** The mean normalised correlation (0 to 1) over the symbols only that type carries.
- **`offset_hz`.** The carrier offset from 1800 Hz, measured on the preamble.

The requirement is MIL-STD-188-141 Appendix C. 141D Appendix C now holds no waveform text: it
refers to STANAG 4538 ("essentially identical") and requires FLSU [2, C.5.1, C.6]. Every
waveform fact below therefore comes from STANAG 4538 Edition 1, Annex C [1]. Of 4538 we hold
only Edition 1.

## Result (measured, 2026-11-24, on saga)

Ran `tests/ale3g_score.py t9 build/ale3g-detect local/testdata/T9/files`:

| T9 file (no names: two carry a frequency) | bursts | found and typed | false | detected |
|---|---:|---:|---:|---|
| BW1 file (HDL ACK) | 1 | 1 | 0 | BW1 |
| BW2 file (24 packets) | 1 | 1 | 0 | BW2 |
| file named "BW2 6 packets" (holds a BW3) | 1 | 1 | 0 | BW3 |
| BW3 file (n = 160) | 1 | 1 | 0 | BW3 |
| BW3 file (n = 480) | 1 | 1 | 0 | BW3 |
| BW3 file (n = 512) | 2 | 2 | 0 | BW3 BW3 |
| BW4 file (LDL ACK) | 2 | 2 | 0 | BW4 BW4 |
| BW5 file (FLSU) | 2 | 2 | 0 | BW5 BW5 |
| BW6 file | 3 | 3 | 0 | BW6 BW6 BW6 |
| On-air recording A | 6 | 6 | 0 | BW5 BW2 BW1 BW2 BW1 BW1 |
| On-air recording B | 14 | 14 | 0 | 14 x BW5 |
| On-air recording C | 5 | 5 | 0 | BW4 BW3 BW4 BW3 BW4 |
| **total** | **39** | **39** | **0** | |

A burst counts as found when a detection of the same type starts within 0.1 s of the truth.
Lowering both thresholds (`--accept 0.25 --anchor 0.2`) adds no burst in any of the 12 files.

### False detections

Each row below was run on saga:

| Audio | Length | Bursts |
|---|---|---:|
| White noise alone (`make_ale_wav --pad 1800 … 0 0 99`) | 30.0 min | **0** |
| White noise with steady carriers at 1000, 1800 and 2300 Hz, 10 dB over the noise | 30.0 min | 0 |
| Synthetic 2G ALE at +10 dB, 700 transmissions (`make_ale_wav … 10 700 5`) | 30.2 min | 0 |
| T1, the ale-core 2G ALE vectors | 42 files, 5.7 min | 0 |
| Our own captures from uror `greybeard-ale/munin/captures/`: 2G ALE after-link, data, voice and net | 154 files, 5.33 h | 0 |

- **Noise margin.** On the 30 min of noise the highest anchor score was 0.27 and the highest type score 0.21. A burst needs 0.40. The weakest real burst in T9 scored 0.53.
- **110A in the captures.** Six of the data and after-link captures (2.5 min) carry a 2400-baud PSK signal, measured as a 2400 Hz line in the envelope. That is most likely 110A (inferred), and none of it was called 3G.
- **Tones.** The carriers file gave no candidate at all, because the normalised correlation does not respond to a tone.

### Sensitivity (measured)

White noise was added to three clean T9 bursts. SNR is in 3 kHz (300 to 3300 Hz). Each cell
is bursts found and typed of 3 noise seeds.

| | +6 dB | +3 dB | 0 dB | −3 dB | −6 dB |
|---|---|---|---|---|---|
| BW1, default thresholds | 3/3 | 3/3 | 2/3 | 0/3 | 0/3 |
| BW2 | 3/3 | 3/3 | 3/3 | 1/3 | 0/3 |
| BW3 | 3/3 | 3/3 | 1/3 | 0/3 | 0/3 |
| BW1, `--accept 0.30 --anchor 0.25` | | | 3/3 | 2/3 | 0/3 |
| BW2, same | | | 3/3 | 1/3 | 0/3 |
| BW3, same | | | 2/3 | 0/3 | 0/3 |

The defaults keep the false-detection margin shown above. Lower thresholds buy about 2 to 3 dB
but thin that margin; they were not run over the noise. Inference: a 4538 receiver works
lower than this, because it acquires coherently on the whole preamble.

**Cost.** About 8 s and 0.53 GB of memory per 30 min of 8 kHz audio on saga. The whole file is
held in memory: a live version would need to stream.

### Test table

`tests/run_all.sh` has six 3G rows:

| Row | Baseline | Without uror |
|---|---|---|
| `ale3g.T9.found` | 39/39 | SKIP (test set not fetched) |
| `ale3g.T9.false` | 0/39 | SKIP |
| `ale3g.noise30min.false` | 0 | runs |
| `ale3g.T1.false` | 0/42 | runs |
| `T9.decoded` (step 2: bursts decoded, every check passed) | 19/39 | SKIP |
| `ale3g.T9.bw2_packets` (step 2: BW2 packets passing their CRC-32) | 22/30 | SKIP |

The noise and T1 rows need nothing from uror. `T9.decoded` was the "no decoder" row (0 of 12
files) until step 2.
*2026-11-25: step 3 adds 15 rows for the generator; they are listed under
[Transmit](#transmit-stage-9-step-3).*

## Method

All six edition-1 bursts are 8-PSK at 2400 symbols/s on an 1800 Hz carrier [1, 13.10].

1. **Front end.** The audio is resampled to 9600 Hz (4 samples per symbol) and mixed down by 1800 Hz. One 1300 Hz low-pass serves as both channel filter and matched filter.
2. **Anchors.** Two known runs are searched over the whole file: the first 192 TLC symbols, which every type but BW3 starts with, and the first 192 symbols of the BW3 preamble.
3. **Segment score.** Each run is cut into 16-symbol segments. A segment's score is |Σ conj(a)·r|² / (16 Σ|r|²), between 0 and 1, so the level does not matter. At 6.7 ms a segment tolerates a carrier offset of tens of Hz; On-air A is 35 Hz off and On-air B 46 Hz.
4. **Clock slip.** Each segment may slip up to 0.6 % of its distance from the start. The T9 files' symbol clocks run up to 0.5 % off (measured: 4.019 samples per symbol where 4 is nominal).
5. **Typing.** At each anchor peak the symbol timing is fitted. Each type is then scored only over the symbols it alone carries:

| Type | Symbols it is scored on [1] | Length |
|---|---|---|
| BW0 | its 384-symbol preamble (13.4.2), after TLC 256 | 613.3 ms |
| BW1, BW5 | the 576-symbol preamble (13.5.2, 13.9.2: the same table), after TLC 256 | 1306.7 / 1013.3 ms |
| BW2 | 64 preamble symbols and the 16 known symbols of frames 0 to 9, from the 16-bit LFSR, FTcount 0 to 255 searched (13.6.2, 13.6.7, 13.6.8), after TLC 240 | 0.127 + 0.4 × NumPKTs s |
| BW3 | its 640-symbol preamble (13.7.1); no TLC | 0.373 + 0.0133 n s |
| BW4 | its data with the Table 13.8.3-1 PN, 4 payloads (13.8.2, 13.8.3); else by structure, below | 640 ms |
| BW6 | BW1 preamble symbols 0 to 191, after TLC 192 (measured, below) | 0.387 s (measured) |

6. **BW1 or BW5.** The two share every known symbol. The Walsh data decides: BW5's ends after 100 blocks of 16 symbols, BW1's runs to 144. Blocks 108 to 139 are scored with the BW1 PN [1, 13.5.5, 13.5.6].
   *Superseded 2026-11-25 (receiver robustness), kept as written: under fading this mistyped BW1 as BW5 at confidences up to 0.98. The 16-symbol score, timed to ±1 sample on one path, swung from 0.29 to 0.94 within one burst under the CCIR poor channel (measured). It is replaced by the rule below.*
   - **The rule now.** BW5 carries 25 Walsh-64 words and BW1 carries 36, over the same PN [1, 13.5.5, 13.9.5]. A word is one 16-chip Walsh word sent 4 times, so its 64 de-spread symbols are summed coherently once the carrier offset is removed. A word's score is the best of the 16 words' |sum|² / (64 Σ|r|²).
   - **Timing.** The timing is followed word to word from data word 1 (±6 samples), and words 26 to 35 are searched ±24 samples (±6 symbols, beyond the poor channel's 2 ms) for the strongest path.
   - **The decision.** The burst is BW1 when 2 of those 10 words score 0.25 or more.
   - **Measured margin.** Where there is no Walsh data, no word reached 0.21: 2650 words after generated BW5s under AWGN and Watterson, and T9's BW5s, including On-air B, where the next burst's TLC fills that window. T9's BW1s score 0.69 to 0.91 there.
7. **BW4 by structure.** The recordings' BW4 data does not follow Table 13.8.3-1 (below). A burst is therefore also called BW4 when all of the following hold:
   - the whole 256-symbol TLC scores at least 0.40;
   - TLC symbols 192 to 255 score at least 0.40;
   - no type's own symbols reach 0.40;
   - the burst lasts 1536 ± 160 symbols by energy.

   In edition 1 only BW4 is a full TLC with nothing known after it [1, 13.8].
   *Narrowed 2026-11-25 (receiver robustness), kept as written.* BW0 lasts 1472 symbols, inside that window, so a faded BW0 whose preamble scored under 0.40 was called BW4 (measured: up to 2 per sweep point under Watterson).
   - **Rescoring.** Under a whole TLC, a BW0 or BW1/5 hypothesis under 0.25 is first scored again on timing refitted over TLC and preamble (step 9).
   - **The new branch.** Then any type whose own symbols score 0.25 or more is that type. A wrong type scores 0.18 at most: 0.14 to 0.17 on the five T9 BW4 bursts, and 0.06 to 0.18 in the generator sweep.
   - **What is left.** BW4 by structure applies only after that.
8. **Overlaps.** Candidates are typed strongest first, and one overlapping a burst already found by more than 0.1 s is dropped.
9. **Timing refit (2026-11-25).** For BW0, BW1 and BW5 the symbol timing is refitted over TLC and preamble (640 or 832 known symbols). The segments are taken in order, each searched ±3 samples around the line so far, and the line is refitted after each.
   - **Why.** Under fading the 192-symbol anchor alone left the slope up to 0.5 % out (measured: 3.98 to 4.018 samples per symbol where the generator's is 4.000), 15 samples by the start of BW1's data.
   - **Effect.** The decoder starts from this timing too.

The tables in `src/ale3g_tables.h` are generated from the standard by `tools/ale3g_tables.py`.

## What was measured on T9, and what the standard says

Measured means demodulated from the recording: an equaliser trained on known symbols, then
symbol decisions compared with the table, or the normalised correlation per 32-symbol block.

- **Tables.** The PDF prints a table row of 32 tribits as columns of groups of four. A row too long for its line wraps one group onto the next line, under the first column.
  - Read as "the group continues the first cell", the TLC matches the BW1 file in 5 of 8 blocks.
  - Read as "the group ends its row", it matches in all 8 (0.94 or better). That rule is the one the generator uses (measured).
- **Verified on T9 (measured):**
  - The TLC (BW1 and BW5 files: every 32-symbol block 0.94 or better).
  - The BW1/BW5 preamble. An equaliser trained on the TLC alone predicts all 576 preamble symbols of the BW1 file, and every block of the BW5 file is 0.94 or better.
  - The BW3 preamble (two files, every block 0.93 or better).
  - The BW1/BW5 PN with the Walsh words of Table 13.5.5-1: per-block data scores 0.76 to 0.90, against about 0.1 on noise.
- **Not verified:** the BW0 preamble and PN, because T9 holds no BW0. A BW0 detection has never been seen on a real signal.
- **BW2 PN generator.** Figure 13.6.8-1 is blank in both copies of the standard we hold: the register cells are missing. The generator was found from the BW2 file instead (measured):
  - Berlekamp-Massey on the 64 preamble symbols, three bits per symbol least significant first, gives linear complexity 16: 1 + x + x² + x¹¹ + x¹⁶.
  - As a 16-bit register shifting right, with feedback from bits 0, 5, 14 and 15, clocked three times per symbol, and with the low three bits as the symbol, seed 0xAB91 + 39 reproduces all 64 preamble symbols and all 640 known frame symbols of the file. The unknown data symbols agree only at chance (132 of 1280).
  - The seed rule (0xAB91 + FTcount) is the standard's [1, 13.6.8]. FTcount 39 is what this file carries.
  - In On-air recording A the two BW2 bursts carry FTcount 0 and 1, scoring 0.57 and 0.61. No other FTcount from 0 to 63 scores above 0.22.
- **File named "BW2, 6 packets".** It holds a BW3 burst: every 32-symbol block of the BW3 preamble scores 0.66 to 0.90, and it lasts 2.51 s, which is BW3 with n = 160. Its name is wrong (measured), and it counts as one BW3.
- **BW3 n.** The BW3 bursts last 2.51 s, 6.78 s and 7.21 s, which is n = 160, 480 and 512. Edition 1 allows n = 64, 128, 256 or 512 [1, 13.7]. Their data repeats with period 32, as 13.7.6 says, but its values (mod 4) are not Table 13.7.6-1 at any shift. *Refined 2026-11-24 (step 2), the sentence kept as written:* that holds for the type-named files; the two On-air C BW3 bursts follow Table 13.7.6-1 exactly. See [BW3](#bw3). Inference: the generator follows another 4538 revision. Which one is NOT DETERMINABLE from what we hold; a later edition of 4538 would answer it.
- **BW4 data.** All five BW4 bursts (two in the BW4 file, three in On-air C) carry the full 256-symbol TLC; an equaliser trained on it decides 222 to 224 of TLC symbols 32 to 255 correctly in each. The first On-air C burst was measured further: clean 8-PSK in the data (mean error vector 0.1), ending exactly 1280 symbols after the TLC.
  - None follows the Table 13.8.3-1 PN.
  - Five bursts agree with each other only at chance (mod 4), so no single fixed PN carries Walsh words.
  - Two On-air C bursts are exactly the BW2 register's output (payload 00), seeded 0xAB91 + 407 and 0xAB91 + 585. The other three match no seed of that register.
    - *Superseded 2026-11-24 (step 2), kept as written:* all three On-air C BW4 bursts are the BW2 register's output with payload 00, seeded 0xAB91 + 397, + 407 and + 585 (1231, 1111 and 1273 of 1280 symbols). The two in the BW4 file match no seed and no payload. See [BW4](#bw4).
  - What spreads them is NOT DETERMINABLE from what we hold. They are typed BW4 by structure.
- **BW6.** It is not in edition 1. Measured on the BW6 file:
  - TLC symbols 0 to 191 (agree 160 of 160 after training), then BW1/BW5 preamble symbols 0 to 191 (192 of 192, held out).
  - Then 34 Walsh blocks over the BW1 PN (per-64-symbol score 0.99): 928 symbols, 0.387 s.
  - The type is read from this one file. Whether it matches a published BW6 is NOT DETERMINABLE: a 4538 edition that defines BW6 would answer it.

## Ground truth

**Burst counts per file** come from two independent views:

1. The energy envelope: 10 ms frames, segments above the midpoint in dB between floor and peak.
2. Symbol-level checks of each segment: an equaliser trained on known symbols, or per-block normalised correlation, in the Python reference under the worktree's `local/work/`. That code is separate from `ale3g-detect`.

**Types** come from those checks and from the lengths, against the standard. Per file:

- **Type-named files.** One energy segment per burst, each with the standard's length for its type. The two exceptions are the mislabelled BW3 and the weak BW6, both below.
- **BW6 file.** The energy envelope shows two bursts. A third, 19 dB weaker, sits 0.40 to 0.79 s. Its TLC and preamble correlate 0.78 with the strong burst's, and its data 0.03 (the noise level), so it is a separate BW6 burst with other data. It counts.
- **On-air recording A.** Six energy segments, each with a 2400-baud line in the envelope (ratio 5.5 to 15).
  - The 1.01 s segment is BW5, and those of 1.31 to 1.37 s are BW1. Each has its preamble predicted by an equaliser trained on the TLC: 523 and 556 of 576.
  - Two bursts of 1.33 s are BW2 with 3 packets (FTcount 0 and 1, above).
  - The energy after 11 s shows no 2400-baud line (ratio about 2) and covers 219 to 3375 Hz: noise or voice, not counted.
- **On-air recording B.** One 14.19 s energy block: 14 TLCs 1.0133 s apart, which is BW5's length exactly. A BW1 would overlap the next one.
- **On-air recording C.** Five energy segments: BW4 (0.65 s), BW3 n = 512 (7.2 s), BW4, BW3, BW4.

Start times in `tests/ale3g_truth.json` are the Python reference's anchor peaks. The file names
are not in the repo: the truth is keyed by sha256.

## Decoding (stage 9, step 2)

```
ale3g-decode [--accept X] [--anchor X] [--symbols] FILE.wav|-
ale3g-decode --bw0-stream 8000|48000
{"waveform": "3G-ALE", "mode": "BW5", "start_s": 1.70, ..., "check": "CRC-8", "verdict": "pass",
 "crc_pass": 1, "crc_total": 1, "snr_db": 14.6, "variant": "Ed.1", "pdu": {"protocol": "FLSU", ...}, "bits": "..."}
```

The BW0 stream command consumes signed 16-bit little-endian mono PCM from
stdin. It accepts BW0 with and without the TLC guard and emits each CRC-valid
PDU once, with start and end times measured from the first sample in the
stream. The streaming records also include integer `start_sample` and
`end_sample` positions. The input window advances every 40 ms.
For RTP input, `live_110a.py cat --sample-clock-file PATH` publishes an
RTCP-derived UTC anchor for that PCM stream. Convert a decoder sample
position `n` using `utc_end + (n - sample_end) / rate`. The anchor includes
the feed process ID and is updated on a new RTCP sender report. A receiver
using this option must restart the feeder and decoder together after a
capture discontinuity, so they continue to share a sample origin. The WAV decoder also accepts
`--bw0-no-tlc` for a capture containing an asynchronous RLSU continuation.
`ale3g-gen BW0 --no-tlc` starts the waveform at its preamble, as specified
for the final call PDU and preceding continuations in MIL-STD-188-141B
Notice 1 §C.5.2.4.2.2.
For an entire asynchronous call, pass `BW0 pdu=call channels=N` and the
called member and group. The generator repeats the scanning PDU
`ceil(1.3 × N)` times, then appends the call PDU. One modulation pass
produces continuous audio, with TLC on the first scanning PDU only.
The BW0 decoder exposes the full 11-bit address of the scanning PDU
as `called_address`.


There is one JSON line per burst: the detector's fields, then the decode.

With `-`, a capture producer can pipe one RIFF/WAVE segment to the
decoder. The segment's declared audio length delimits the decode, so
the producer can keep the pipe open. A short pipe read fails without
emitting a verdict. This is a bounded decoder input, with no link
controller attached.


- **`check`.** What the burst is checked by: a CRC, the HDL_EOT pattern, or `none` for BW4, which has no check in the standard.
- **`verdict`.**
  - `pass`: every check passed, so the decode counts.
  - `partial`: BW2 only. Some packets passed their CRC-32 and count; the rest do not.
  - `fail`: the burst was decoded but its check failed, so nothing in it counts.
  - `no_check`: BW4. A payload is inferred but never counted.
  - `not_decoded`: the type or its parameters cannot be decoded here, and `reason` says why.
- **`pdu`.** The decoded fields. They are given only when the check passed, or for BW4 as `inferred`.
- **`bits`.** The decoded payload bits of BW0, BW1, BW4 and BW5, whatever the verdict.
- **`variant`.** Which edition or variant the decode followed.
- **`snr_db`.** The error-vector SNR on the known and decided symbols. It is a quality figure, not a check.
- **`symbols`** (with `--symbols` only). The hard 8-PSK decision on every symbol of the burst, from its first, as the final equaliser leaves it (BW0, BW1, BW2, BW3, BW5). The interop check in step 3 compares it with the generator's symbols.

A decode counts only on its check. No field is guessed, and a burst whose check fails is
reported as such.

### Result (measured, 2026-11-24, on saga)

Ran `tests/ale3g_score.py decode build/ale3g-decode local/testdata/T9/files`:

| T9 file | bursts | decoded, check passed | partial | check failed | no check | not decoded |
|---|---:|---:|---:|---:|---:|---:|
| BW1 file (HDL ACK) | 1 | 0 | 0 | 1 | 0 | 0 |
| BW2 file (24 packets) | 1 | 0 | 1 (22/24 packets) | 0 | 0 | 0 |
| file named "BW2 6 packets" (a BW3, n = 160) | 1 | 0 | 0 | 0 | 0 | 1 |
| BW3 file (n = 160) | 1 | 0 | 0 | 0 | 0 | 1 |
| BW3 file (n = 480) | 1 | 1 | 0 | 0 | 0 | 0 |
| BW3 file (n = 512) | 2 | 2 | 0 | 0 | 0 | 0 |
| BW4 file (LDL ACK) | 2 | 0 | 0 | 0 | 0 | 2 |
| BW5 file (FLSU) | 2 | 0 | 0 | 2 | 0 | 0 |
| BW6 file | 3 | 0 | 0 | 0 | 0 | 3 |
| On-air recording A | 6 | 0 | 0 | 6 | 0 | 0 |
| On-air recording B | 14 | 14 | 0 | 0 | 0 | 0 |
| On-air recording C | 5 | 2 | 0 | 0 | 3 | 0 |
| **total** | **39** | **19** | **1** | **9** | **3** | **7** |

BW2 packets passing their CRC-32: 22 of 30 (22 of 24 in the BW2 file, 0 of 6 in On-air A).
The 12 files take 5 s on saga, and the BW4 seed search takes the most of it.

`--proofs OUT.json` writes the decoded text per file in the proofs inbox shape that
`tools/proofs_report.py` reads. An on-air recording gets counts only, never its contents (the
report's own rule). The text is not filed in the inbox yet.

### Per type: what was measured, and which edition it follows

#### BW5 (Fast LSU)

- **Coding.** The coding is Edition 1's: the tail-biting K=7 code, the 10x10 interleaver, Walsh-16 x 4 and the BW1 PN [1, 13.9]. Measured: all 17 BW5 bursts decode to a codeword that re-encodes to every hard Walsh decision (100 of 100 coded bits). On the BW5 file's second burst, the reversed tap order and the swapped polynomials leave 12 to 14 bits that disagree.
- **On-air B.** All 14 bursts pass the FLSU CRC-8 [1, 5.3]: 13 `FLSU_Async_REQUEST` PDUs, then one `REQUEST_2Way`, all with the same addresses and traffic type. Two distinct PDUs differ only in the Type field. The standard's CRC fits both: x^8+x^7+x^4+x^3+x+1, a zero start, and the CRC sent C7 first.
  - Every 8-bit polynomial was searched, with a zero start, both bit orders and any final XOR. One other combination also fits these two PDUs: another polynomial, with the bits fed in reverse and a final XOR. Two PDUs alone do not single out the standard's CRC, so it stands on the standard, and both PDUs pass it (measured).
- **How strong is a CRC-8 pass?** Chance alone passes 1 burst in 256. The 14 passes carry the protocol code `001`, the same two addresses and the default channel 63 ("calling channel"), which chance would not give.
- **Other BW5 bursts.** The two in the BW5 file and the one in On-air A fail the CRC. All three begin `00`. Under linking protection the first two bits of a BW5 PDU are sent clear and the other 48 are scrambled with SoDark-6 [1, 9.4.1], so these PDUs are consistent with linking protection (inferred). Whether they are scrambled, and with what key and seed, is NOT DETERMINABLE.

#### BW1

- **Coding.** All four BW1 bursts decode to codewords of Edition 1's coding: the tail-biting K=9 code, the 16x9 interleaver and Walsh-16 x 4 [1, 13.5]. Each re-encodes to every hard decision (144 of 144 coded bits). On the BW1 file, the other tap orders leave 28 bits that disagree.
- **Checks.** None passes a BW1 PDU's check: HDL_ACK (CRC-16), HDL_EOT (its pattern) and TM (CRC-12) [1, 7.1.4, 6.9.4]. Under linking protection BW1 PDUs are scrambled whole [1, 9.4.3], so they are consistent with it (inferred), and the content is NOT DETERMINABLE.
- **The HDL_ACK CRC.** The standard says it covers "the Type and Ack Bit-Mask fields". Both readings are tried, the first 32 bits and the 25 Type and mask bits, and neither has been seen to pass.
  - *Added 2026-11-25 (step 3):* the two readings give the same CRC (measured: `ale3g-gen` with `crc=type_mask` and `crc=first32` on three masks). The register starts at zero, so leading zeros do not change it, and the bits that differ between the readings are all zero: Protocol `000`, Type `0`, Reserved `0000`.

#### BW2

- **Coding.** BW2 follows Edition 1's coding [1, 13.6]: the rate 1/4 K=8 code with one coded block per transmission, Gray coding, frames of 32 + 16 symbols and the BW2 register. Each packet's CRC-32 is the check.
- **BW2 file.** 22 of the 24 packets pass. Every passing packet uses coded block 0 and rotation 0. Edition 1 sets the block to FTcount mod 4 and the rotation to FTcount mod 3, and the spreading carries FTcount 39, which gives block 3 (measured). The decoder tries the standard's pair first, then the other eleven. A false pass among 12 tries is about 3e-9.
- **Two failing packets.** Packets 8 and 19 fail at every equaliser span and window tried (3 to 9 taps each side, windows of 120 to 960 symbols). One coded block per transmission is a rate-1 code, so a single wrong symbol fails the packet (inferred).
- **On-air A.** The two bursts (FTcount 0 and 1, 3 packets each) are at 5.6 dB on their known symbols. No packet passes, alone or with the two blocks combined as one rate-1/2 code (Python reference). The payloads are random-looking bytes in the file.
- **Combining (2026-11-25).** Edition 1 sends EBlk(FTcount mod 4) per Forward Transmission, so that each retransmission gives "the decoder at the remote station ... additional information" [1, 13.6.5]. A retransmitted packet "is always placed in the same packet position", and positions the datagram does not fill carry repetitions of its packets [1, 7.1.5.2, S:HDL_DATA]. A packet that fails its CRC-32 alone is therefore decoded again, in this order:
  1. with the positions of the same transmission whose hard decisions agree with it on 65 % or more (two different packets agree on about half), their soft values summed;
  2. with the same position in the earlier transmissions of the datagram, each block in its place of the rate 1/4 code (two blocks give rate 1/2; a repeated block is summed);
  3. with both.
  - **Scaling.** Soft values are scaled by the packet's noise variance on its 320 known symbols.
  - **Continuity.** A burst continues the datagram when it has the same NumPKTs and an FTcount 1 to 3 higher, within 30 s.
  - **Block and rotation.** A transmission's block and rotation are the ones its passing packets used, else Edition 1's.
  - **Reporting.** The CRC-32 decides, and a combined packet carries `"combined": {"transmissions": T, "positions": P}`.
  - **On T9.** With combining in place, no On-air A packet passes (measured: BW2 packets 22/30, as before). That matches the Python reference.

#### BW3

- **On-air C.** Both bursts follow Edition 1 [1, 13.7]: Table 13.7.6-1 PN, Walsh-16, the K=7 code with one coded block and the CRC-32. Both pass their CRC-32, with coded blocks 1 and then 0. They carry the same packet (n = 512), as an LDL retransmission would.
- **The interleaver.** Table 13.7.4-1 gives the delta column increment of the fetch as -7. For n = 512 (64x65), -7 makes no permutation, under any reading of the 13.2 conditions. -6 is the one value that passes, out of 8098 parameter sets searched (measured on the first On-air C burst, then confirmed on the other three n = 512 bursts).
  - **n = 480 (61x64).** A search over every delta found -20, also on its CRC-32. Both values follow one rule: each R fetches end one column on, -7R + delta = 1 (mod C). The rule is measured at those two sizes only.
  - **What the decoder tries.** It tries the table as printed where it lists n and makes a permutation. Then it tries the rule on every R x C split of 8n + 64 bits with R prime to 7. The CRC-32 decides, and the JSON names the interleaver that passed.
  - **n = 256 (44x48).** The table's -7 makes no permutation, and the rule gives -27, which does (inferred, not measured).
  - **n = 64 and n = 128.** These are not measured, because T9 holds no such burst.
- **Type-named files.** They follow another variant: a different 32-symbol PN, and the four coded bits mapped to the Walsh word b0 first. That is the same as the 16 chips sent in bit-reversed order. The PN mod 4 was read from the data. The rest is the coset of the Walsh code that every block shares (520 of 520 per half-period), with the constant fixed by the CRC-32 (measured on the BW3 n = 512 file: both bursts pass, with coded blocks 0 and 1).
- **n = 160 and n = 480.** These sizes are not in Table 13.7.4-1 (n = 64, 128, 256, 512). Section 7.2.4.1 allows any multiple of 32, so the files are within the protocol. n = 480 decodes as above. For n = 160 (the n = 160 file and the file named "BW2 6 packets"), these were searched on the PN and bit order measured at n = 512:
  - Every R x C split of 8n + 64 bits (ratio 1:5 to 5:1).
  - Stuff row steps of 1, 3, 5, 7, 9, 11, 13 and -7.
  - Fetch column steps of minus that step, -7, 0, 1 and -1.
  - Every delta column increment of the fetch.
  - The 64x65 matrix partly filled.

  Nothing passes, so these two bursts are NOT DETERMINABLE. The decoder reports them as `not_decoded`.

- **Tracking (2026-11-25).** Measured on generated bursts, the earlier tracking failed BW3 at 3 dB and under fading with the channel's SNR to spare. Its decision-directed labels were one-symbol binary decisions, one equaliser served a burst of up to 7 s, and n came from the energy, which a fade cuts short (n = 32 to 416 read for 128 to 512 under the CCIR poor channel). Now:
  - **Variant.** The variant is the PN under which the first 32 blocks carry Walsh-16 words, scored by the best word's energy share, which ignores phase [1, 13.7.5, 13.7.6].
  - **Labels.** Each block's Walsh word is decided, and its 16 symbols become known symbols, 256 symbols per pass.
  - **Equaliser.** It is retrained per 48 symbols on the known symbols within ±120. A window short of known symbols uses the nearest ones.
  - **Length.** Tracking goes on while the next 2048 symbols carry Walsh words, a mean share of 0.27 against about 0.21 on noise. n is read where the words end, and its neighbours and the energy's n are also tried.
  - **Second run.** A burst that fails is tracked again with each word decided by |correlation|², which a fade that turns the phase cannot make wrong. The coherent decision is kept first because it is the better one at low SNR (measured: 29/30 against 23/30 at 0 dB).
- **Combining (2026-11-25).** Each BW3 transmission carries EBlk(FTcount mod 2). The other block is "retained to possibly be transmitted in one or more subsequent forward transmissions" [1, 13.7.3], and LDL sends the packet in TxFrameBuf again until it is acknowledged [1, 7.2.5.2, S:LDL_DATA, ProcessAck].
  - **How.** A BW3 that fails alone is combined with up to three earlier failed transmissions of the same n and variant within 60 s, as the rate 1/2 code. BW3 does not carry FTcount, so both block parities are tried, each transmission weighted by its SNR.
  - **Reporting.** The CRC-32 decides, and a combined packet carries `"combined": {"transmissions": T}`.
  - **On T9.** On-air C's two bursts pass alone, as before.

#### BW4

- **What the standard gives.** BW4 carries two bits and no check [1, 13.8]. The decoder tries Table 13.8.3-1 and the BW2 register at every seed.
- **On-air C.** All three bursts are the BW2 register's output under payload `00`, seeded 0xAB91 + 397, + 407 and + 585. Of 1280 symbols, 1231, 1111 and 1273 agree, where a wrong payload gives about 600. Payload `00` is LDL_ACK(nak) [1, 7.2.4.2] (inferred).
- **Is the inference consistent?** The two BW3 bursts between the NAKs carry the same packet. That fits a NAK, and it is inference. BW4 never counts as decoded.
- **BW4 file.** Neither generator spreads the two bursts. Their first 32 data symbols repeat the first 32 TLC symbols (measured). What follows is NOT DETERMINABLE.

#### BW6 and BW0

- **BW6.** BW6 is not in Edition 1, so nothing defines its coding, and it is not decoded.
- **BW0.** BW0 is implemented to Edition 1 [1, 13.4, 6.3] and never measured, because T9 holds no BW0. In our copy the RLSU_Call PDU's field layout (Figure 6.3-1) is illegible, so a Call PDU gets no verdict beyond `fail` with that reason. The other RLSU PDUs are checked by their CRC-8 or CRC-4.

### Method

1. **Timing.** The detector's symbol timing is the start. Over every run of 16 known symbols, the best slip is found (+-2 samples) around a line fitted to the last 40 runs. The timing law is that line, plus the smoothed residual.
2. **Carrier.** The offset is fitted over the first contiguous runs. Then the phase of every run is unwrapped with the offset removed, because BW2's runs are 48 symbols apart and On-air A is 35 Hz off.
3. **Equaliser.** It is fractionally spaced, 15 taps half a symbol apart, and least squares over the known symbols. BW2 trains it per 48 symbols on the knowns within +-240 symbols, then runs one decision-directed pass. *Added 2026-11-25:* BW3 trains it per 48 symbols on the knowns within ±120 (see [BW3](#bw3)).
4. **Decision-directed training.** BW0, BW1, BW3 and BW5 have no known symbols after the preamble.
   - **Walsh-64 types.** The decided Walsh words become known chips, 512 symbols at a time.
   - **BW3.** Every data symbol is the PN plus 0 or 4, so a binary decision on the PN's axis gives the symbol. *Superseded 2026-11-25, kept as written:* BW3 now decides each block's Walsh word and labels its 16 symbols from it (see [BW3](#bw3)).
   - Without this the BW3 symbols drift off (measured: the mod-4 agreement with the PN fell from 32/32 to 5/32 across a 2.5 s burst).
5. **Soft decisions.**
   - **Walsh words.** Each word comes from a fast Walsh-Hadamard transform. The four bits of a word take max-log values, b3 first as fetched [1, 13.5.5].
   - **BW2.** The 8-PSK points take max-log values through the Gray map and the rotation.
6. **Interleavers.** These follow the 13.2 algorithm. The column delta applies when the count is a multiple of R, and the row delta when it is a multiple of C. Only that reading makes the BW0, BW1 and BW5 tables permutations, and it gives the codewords above (measured).
7. **Codes.**
   - **Delay masks.** The standard writes x(K-1) as the newest bit and 1 as the oldest.
   - **Tail-biting Viterbi.** It tries every start state and requires the same end state. It serves BW0, BW1 and BW5.
   - **Zero-terminated Viterbi.** It serves the one-block BW2 and BW3 codes.
8. **CRCs.** These follow 13.3: the register starts at zero, and the CRC is sent C(K-1) first. They were measured on BW2, BW3 and On-air B's BW5.

The Python reference used to find all of the above is under the worktree's `local/work/`.
That code is not `ale3g-decode`.

## Transmit (stage 9, step 3)

```
ale3g-gen TYPE [KEY=VALUE ...] [--out BURST.wav] [--level-dbfs -6] [--lead-ms 200] [--tail-ms 200] [--symbols]
ale3g-gen BW5 dest=101 src=202 type=0 arg1=63 arg2=19 --out burst.wav
{"out": "burst.wav", "mode": "BW5", "symbols_n": 2432, "seconds": 1.417, "start_s": 0.200, "sha256": "...", "bits": "..."}
```

`ale3g-gen` writes one burst as a WAV file and nothing else. It keys no radio and opens no
audio device. The keys of each type are listed at the head of `src/ale3g_gen.cpp`.

- **The output.** 8000 Hz mono 16-bit PCM, as `gale-tx` writes it: lead silence, the burst with its first symbol at `--lead-ms`, then tail silence, with the peak at `--level-dbfs`. The JSON line gives the path, the type, the symbol count, the length, the start and the WAV's sha256. It also gives the PDU bits with their check (BW0, BW1, BW5) or each packet's Sequence Number and payload (BW2, BW3).
- **One source of truth.** `src/ale3g_encode.h` inverts each step the decoder undoes, using the decoder's own tables, codes, interleavers and spreading sequences. The BW2 Gray map, the two BW3 variants and the BW3 interleaver rule moved from `ale3g_decode.cpp` into `ale3g_decode.h` so both sides read the same copy. The decoder's output on the 12 T9 files is byte-identical before and after the move (measured: a diff of all 12).
- **The pulse.** 13.10 maps tribits to phases on an 1800 Hz carrier at 2400 symbols/s. It calls for "equivalent low pass filters" but does not give them. The generator uses a raised-cosine pulse with roll-off 0.25 (300 to 3300 Hz), cut at ±8 symbols under a cos² window. That filter is our choice (inferred to be acceptable, since the standard gives none).

| Type | What it makes | Layout from | Checked against a real sender |
|---|---|---|---|
| BW5 | FLSU and FTM PDUs, from fields or 42 bits, with their CRC-8 | 5.3, 13.9 | yes: the 14 On-air B bursts |
| BW3 | one LDL_DATA packet, n = 64, 128, 256, 480 or 512 bytes; Edition 1 or the T9 test-file variant | 7.2.4.1, 13.7 | yes: n = 480 and 512 in the test-file variant, n = 512 in Edition 1 (On-air C) |
| BW2 | HDL_DATA, 3 to 24 packets, any FTcount, coded block and rotation | 7.1.4.1, 13.6 | yes: the BW2 file's 22 passing packets |
| BW1 | HDL_EOT, HDL_ACK and TM PDUs | 7.1.4, 6.9.4, 13.5 | no: no T9 BW1 passes a check. Our receiver only |
| BW0 | RLSU Handshake, Broadcast, Scanning Call and Notification PDUs | 6.3, 13.4 | no: T9 holds no BW0. Our receiver only |

- **BW1 and BW0 layouts.** The BW0 call uses the field layout in MIL-STD-188-141B Notice 1 Figure C-17 and the CRC in §C.5.2.2.6.
- **BW3 sizes.** Each size uses the interleaver the decoder would find for it:
  - n = 64 and 128: Table 13.7.4-1 as printed, which makes a permutation (never measured).
  - n = 512: the table's 64x65, with the fetch rule measured on T9.
  - n = 256: the table's 44x48, with the same rule (inferred).
  - n = 480: 61x64, with the rule (measured).
  - Any other n is refused: its interleaver is not determinable here.
- **Refused types.** BW4 is refused, because the T9 BW4 bursts do not follow Edition 1's BW4 PN. BW6 is refused, because it is not in Edition 1.
- **Choices the standard leaves open (inferred).**
  - A datagram cut into BW2 packets numbers them from the first packet as 0. The table says the number "counts up from zero" but not where zero is.
  - When a datagram fills fewer packets than NumPKTs, the remaining slots repeat its packets from the first.

### Result (measured, 2026-11-25, on saga, a fresh build from the committed tree)

**Interop with a real sender.** Ran `tests/ale3g_gen_score.py interop build/ale3g-gen build/ale3g-decode local/testdata/T9/files`.
Each T9 burst that decodes with its check passing is regenerated from its decoded fields:

- BW5 from its PDU fields;
- BW3 from n, coded block, variant, payload, Sequence Number and Control;
- BW2 from FTcount, block, rotation and each passing packet.

The generated symbols are then compared with `ale3g-decode --symbols` on the recording.

| T9 file | burst | type | data symbols agreeing | preamble symbols agreeing | fields |
|---|---:|---|---:|---:|---|
| BW2 file (24 packets) | 0 | BW2 | 20976/21120 (99.3 %), the 22 passing packets | 271/272 (99.6 %) | equal |
| BW3 file (n = 480) | 0 | BW3 | 15384/15616 (98.5 %) | 599/608 (98.5 %) | equal |
| BW3 file (n = 512) | 0 | BW3 | 16430/16640 (98.7 %) | 607/608 (99.8 %) | equal |
| BW3 file (n = 512) | 1 | BW3 | 16410/16640 (98.6 %) | 607/608 (99.8 %) | equal |
| On-air recording B | 0 to 13 | BW5 | 1569 to 1594 of 1600 each; 22224/22400 (99.2 %) in all | 98.4 to 100 % each; 11131/11200 in all | equal, 14 of 14 |
| On-air recording C | 1 | BW3 | 16497/16640 (99.1 %) | 607/608 (99.8 %) | equal |
| On-air recording C | 3 | BW3 | 16599/16640 (99.8 %) | 607/608 (99.8 %) | equal |
| **total, 20 bursts** | | | **124520/125696 (99.1 %)** | **14429/14512** | **20/20** |

- **What the residual is.** In each burst the data agreement is within a point or so of the preamble agreement, and the preamble symbols are known. So the residual is the decoder's hard-decision errors on that recording's channel, not the encoder (inferred from that equality).
- **Wrong encodings, as a control** (measured on two bursts):
  - The BW3 n = 480 burst regenerated with the other coded block agrees on 8168/15616 (52 %).
  - The first On-air B BW5 with one information bit flipped agrees on 956/1600 (60 %).
- **What was not compared.** The 7 T9 bursts that do not decode with a passing check cannot be regenerated from fields: BW1, BW4, BW6, the n = 160 BW3s and the scrambled BW5s.

**Round trip through our receiver.** Ran `tests/ale3g_gen_score.py roundtrip` on the 22 bursts the
suite in that script holds: BW5 ×5, BW1 ×4, BW0 ×4, BW2 ×3, BW3 ×6, with made-up addresses and
texts that start "DE AAM402". Each burst was run clean and in white noise (SNR in 3 kHz), 5 noise seeds per point.

- **Found.** A detection of the burst's type starting within 0.1 s of its first symbol.
- **Decoded.** `ale3g-decode` gives `pass`, and every decoded field equals what was sent.

Each cell is decoded (found):

| AWGN | clean | 30 dB | 20 dB | 16 dB | 13 dB | 10 dB | 6 dB | 3 dB | 0 dB | −3 dB | −6 dB |
|---|---|---|---|---|---|---|---|---|---|---|---|
| BW0 (of 4 clean, 20 noisy) | 4 (4) | 20 (20) | 20 (20) | 20 (20) | 20 (20) | 20 (20) | 20 (20) | 20 (20) | 20 (20) | 11 (11) | 0 (0) |
| BW1 (4, 20) | 4 (4) | 20 (20) | 20 (20) | 20 (20) | 20 (20) | 20 (20) | 20 (20) | 20 (20) | 20 (20) | 16 (16) | 0 (0) |
| BW2 (3, 15) | 3 (3) | 15 (15) | 15 (15) | 14 (15) | 0 (15) | 0 (15) | 0 (15) | 0 (15) | 0 (14) | 0 (7) | 0 (0) |
| BW3 (6, 30) | 6 (6) | 30 (30) | 30 (30) | 30 (30) | 30 (30) | 30 (30) | 30 (30) | 5 (30) | 0 (30) | 0 (24) | 0 (0) |
| BW5 (5, 25) | 5 (5) | 25 (25) | 25 (25) | 25 (25) | 25 (25) | 25 (25) | 25 (25) | 25 (25) | 24 (24) | 17 (17) | 0 (0) |

The CCIR Watterson channels apply two equal paths with Gaussian Doppler spectra, each seed a new fading draw. Each cell is decoded (found):

| Watterson | good (0.5 ms, 0.1 Hz) clean / 20 / 10 / 6 dB | moderate (1 ms, 0.5 Hz) | poor (2 ms, 1 Hz) |
|---|---|---|---|
| BW0 (of 20) | 20 (20), 20 (20), 18 (18), 19 (19) | 19 (19), 20 (20), 19 (19), 17 (17) | 17 (19), 17 (19), 15 (16), 15 (16) |
| BW1 (20) | 19 (19), 16 (16), 17 (17), 15 (15) | 13 (13), 13 (13), 11 (11), 10 (10) | 11 (14), 12 (13), 9 (11), 10 (12) |
| BW2 (15) | 10 (15), 6 (15), 0 (15), 0 (14) | 1 (15), 0 (15), 0 (14), 0 (10) | 0 (15), 0 (15), 0 (14), 0 (11) |
| BW3 (30) | 22 (30), 20 (29), 19 (29), 15 (27) | 4 (30), 4 (30), 3 (30), 2 (28) | 0 (30), 0 (30), 0 (29), 0 (28) |
| BW5 (25) | 23 (23), 23 (23), 19 (19), 18 (18) | 22 (22), 19 (20), 18 (19), 17 (17) | 22 (22), 20 (21), 18 (20), 15 (17) |

- **No wrong decode.** No burst at any point gave `pass` with a field other than the one sent (0 of 2442).
- **No false detection.** No detection appeared where nothing was sent. Every unmatched detection was a mistyped burst at its own start time:
  - AWGN: 1 at 0 dB and 4 at −3 dB (a BW5 typed BW1, a BW0 typed BW4).
  - Watterson: 1 to 10 per point, mostly a BW1 typed BW5, at confidences up to 0.98.
- **BW2 needs about 16 dB.** That is 14 of 15 bursts at 16 dB and 0 at 13 dB, though all are found.
  - Inferred cause: Edition 1 sends one coded block of the rate 1/4 code per transmission, which is a rate-1 code with no redundancy, so one symbol error fails the packet's CRC-32. At 16 dB the 8-PSK symbol error rate is about 1e-4, and a packet is 640 symbols.
  - 13.6.5 expects the receiver to combine the blocks of successive retransmissions. `ale3g-decode` decodes one burst at a time and does not combine them.
- **BW3 falls between 6 and 3 dB, and under fading.** It also sends one coded block (rate 1).
- **The Watterson BW1 to BW5 mistyping.** The detector tells BW1 from BW5 by Walsh energy in data blocks 108 to 140. A fade over those blocks makes a BW1 look as if it ended at BW5's length (inferred).
- *Superseded 2026-11-25 (receiver robustness), the five bullets above kept as written.* The decoder now combines BW2 and BW3 transmissions, BW3 tracking no longer fails at 3 dB, and the BW1 to BW5 mistyping is gone. The inferred cause of the mistyping was right: a fade or a path switch over the late blocks. See [Receiver robustness](#receiver-robustness-stage-9-step-3-follow-up).

**30 min of noise with bursts mixed in.** Ran `tests/ale3g_gen_score.py noise`: white noise with the
22 bursts in turn at 12, 6, 3 and 0 dB, 2 to 10 s apart.

| Seed | Bursts | Found | Decoded | Wrong | Mistyped | False |
|---|---:|---:|---:|---:|---:|---:|
| 7 (the test row) | 218 | 215 | 160 | 0 | 1 | **0** |
| 11 | 235 | 233 | 176 | 0 | 2 | **0** |
| 23 | 218 | 217 | 164 | 0 | 1 | **0** |

In the three runs, every mistyped burst was a 0 dB burst typed as another type at its own
start. The undecoded bursts are mostly the BW2s below 16 dB and the 0 dB bursts.

**Cost.** One 30-minute file takes 33 s and 0.53 GB on saga, most of it the detector. A burst takes
well under a second to generate.

### Test table

`tests/run_all.py` has 15 rows for the generator. Two of them need T9 and are SKIP without it:

| Row | Baseline |
|---|---|
| `ale3g.gen.clean.decoded` | 22/22 |
| `ale3g.gen.awgn20dB.decoded` (5 seeds) | 110/110 |
| `ale3g.gen.awgn6dB.decoded` | 95/110 (BW2 0/15) |
| `ale3g.gen.awgn.wrong`, `.mistyped`, `.false` | 0/242 each |
| `ale3g.gen.good20dB.decoded`, `.wrong` | 85/110, 0/110 |
| `ale3g.gen.noise30min.found`, `.decoded`, `.wrong`, `.mistyped`, `.false` | 215, 160, 0, 1, 0 of 218 |
| `ale3g.T9.interop_symbols` (SKIP without T9) | 124520/125696 |
| `ale3g.T9.interop_fields` (SKIP without T9) | 20/20 |

The rows were recorded with `tests/run_all.py --record --only 3G` into a scratch copy of the
baseline, and only these 15 rows were copied into `tests/baseline.json`, so its header is unchanged.

*Added 2026-11-25 (receiver robustness): 8 rows, recorded the same way on a fresh build of the
branch tip ([Receiver robustness](#receiver-robustness-stage-9-step-3-follow-up)):*

| Row | Baseline |
|---|---|
| `ale3g.gen.moderate20dB.decoded`, `.mistyped` (CCIR moderate, 20 dB, 5 seeds) | 96/110, 0/110 |
| `ale3g.gen.poor20dB.decoded`, `.mistyped` (CCIR poor, 20 dB, 5 seeds) | 75/110, 0/110 |
| `ale3g.gen.fading.wrong_or_false` (both channels) | 0/220 |
| `ale3g.gen.retx13dB.bw2_after2` (BW2 datagrams within 2 transmissions, 13 dB) | 15/15 |
| `ale3g.gen.retx_minus3dB.bw3_after4` (BW3 packets within 4 transmissions, −3 dB) | 26/30 |
| `ale3g.gen.retx.wrong_or_false` (retransmissions at 13, 0 and −3 dB) | 0/90 |

## Receiver robustness (stage 9, step 3 follow-up)

The step 3 round trip found three receiver weaknesses: the detector mistyped bursts near
threshold and under fading, BW2 needed about 16 dB, and BW3 fell off between 6 and 3 dB and
under fading. They were taken in that order. A decode still counts only on its check.

| Fix | What changed | Basis in the standard [1] |
|---|---|---|
| 3: typing | BW1 or BW5 decided on Walsh-64 words; timing refitted over TLC and preamble; under a whole TLC, a type whose own symbols score 0.25 is that type, ahead of BW4 by structure ([Method](#method), steps 6, 7, 9) | 13.5.5, 13.9.5: BW1 carries 36 Walsh-64 words and BW5 25, over one PN. 13.4.2, 13.5.2: the preambles are known. 13.8: only BW4 has nothing known after its TLC |
| 1: BW2 | A packet that fails alone is combined with repeated positions of its transmission and with its position in earlier transmissions ([BW2](#bw2)) | 13.6.5: one Encoded Block per transmission, the next ones in later transmissions. 7.1.5.2: a retransmitted packet keeps its position, and repeats fill unused positions |
| 2a: BW3 tracking | Walsh-word labels, a sliding equaliser, a phase-blind variant choice ([BW3](#bw3)) | 13.7.5, 13.7.6: a block is one of 16 Walsh words over the PN |
| 2b: BW3 length and combining | n read where the Walsh words end; a phase-blind second run; LDL retransmissions combined ([BW3](#bw3)) | 13.7: the data is 32n + 256 symbols of Walsh words. 13.7.3: one block per transmission, the other retained. 7.2.5.2: the packet is sent again until acknowledged |
| Checks | An all-zero BW2 or BW3 packet never passes, nor an all-zero BW5. A packet from one block counts only when no other block reads it as a valid packet (below) | 13.3: the CRC register starts at zero. 13.7.3: FTcount, which names the block, is not sent for BW3. 5.3: no FLSU or FTM PDU is all zero |

### Two ways the CRC-32 passes a wrong packet (measured)

Both were found by the round trip, after the receiver was made to try more on noisy bursts. Both
are now refused.

- **The all-zero packet.** The CRC register starts at zero [1, 13.3], so an all-zero packet carries an all-zero CRC. It passes whatever was received.
  - **Found.** Measured: one BW3 "pass" in the retransmission sweep at −3 dB, two transmissions combined under a wrong interleaver, every field zero.
  - **Rule.** An all-zero BW2 or BW3 packet never counts. The cost: a real all-zero packet (one zero byte, Sequence Number 0, Control 0) is refused.
- **The wrong coded block.** One coded block alone is a rate-1 code, so which block it was is not in the signal.
  - **The mechanism.** When another block's polynomial divides the packet, the same channel bits are that block's codeword for a second packet, whose CRC-32 also checks. That is about 1 packet in 64 for BW3's K = 7 code and 1 in 128 per block for BW2's K = 8 code. Under noise, the wrong block's decode removes exactly the channel errors that fail the right one.
    - *Corrected 2026-11-25 (independent check, below), kept as written:* noise is not needed. The other block's packet is an exact alias: it passes with no channel errors at all. Noise only decides which of the two passes.
  - **Measured.** In a bit-level simulation, 24 of 1500 random n = 512 packets, sent as block 0 at 12 to 14 dB per coded bit, passed decoded as block 1, all with the wrong content.
  - **On a burst.** One BW3 did the same in the retransmission sweep at 0 dB: the T9-variant n = 512 packet, sent as block 0, decoded as block 1 with every field wrong.
  - **Not new.** Step 2's decoder already tried both blocks. Trying them on more noisy bursts made it surface.
  - **Rule.** A packet decoded from one block counts only when its re-encoded block reads as no CRC-valid packet under any other block. Otherwise the transmission is ambiguous: it is left to combining, which settles it.
  - **Where it applies.** BW3 always (FTcount is not sent). BW2 for a block other than the one FTcount names, and for a one-block combination under it.
  - **Effect.** The same simulation with the rule gives 0 wrong passes, and refuses 24 of 1500 right decodes as ambiguous. Those packets need a second transmission.
  - **All-zero PDUs.** BW0, BW1 and BW5 use tail-biting codes of rate 1/2 or lower with one decode per burst. Their CRCs start at zero too, so an all-zero PDU passes the CRC, and this rule leaves them unchanged. The all-zero BW5 is refused; BW0 and BW1 keep theirs, which are PDUs. `tests/ale3g_gen_score.py zero` generates and decodes all three, and run_all gates it ([below](#bw0-bw1-and-bw5-the-all-zero-pdu)).

### Independent check of the two rules (2026-11-25, on saga)

Each claim above was re-derived from the standard's text and measured again with a separate
simulation that calls the decoder's own `crc32_pass` and `rate1_ambiguous`. Both claims hold.

**The register starts at zero.** Holds.
- **The text.** 13.3 reads "Initialise binary memory elements C0 through CK-1 with 0", with no inversion before or after. It covers "all of the CRCs used in the burst waveforms". 6.3.6, 6.9.4, 7.1.4.2, 13.6.3 and 13.7.2 name it. 5.3 gives BW5's CRC-8 without naming it, and BW5 is one of those burst waveforms.
- **The consequence.** The CRC check is then linear: a packet passes exactly when its bits, as a polynomial, are a multiple of the CRC polynomial. The all-zero packet is one such multiple.

**The wrong coded block, about 1 in 64.** Holds, and the rate is exact.
- **Why it is exact.** The two K = 7 block polynomials are coprime, and neither shares a factor with the CRC-32 polynomial or its reciprocal (computed). Block 0 sends u·g0. When g1 divides u, the same bits are block 1's codeword for w = u·g0/g1. w ends in the same flush zeros and, the check being linear, its CRC-32 passes with certainty. g1 divides u for 1 packet in 2^6 = 64 (BW3). For BW2's K = 8 code the rate is 1 in 2^7 = 128 per other block, 2.33 % for any of the three.
- **Measured, BW3.** Random packets with Control 0, BPSK at Es/N0 per coded bit, soft Viterbi under each block. Aliases: 1031 of 64000 at n = 64 (1/62), 210 of 15000 at n = 512 (1/71) and 20 of 1500 at n = 512. Every wrong-block pass was an alias. At 10 dB and above every alias passed under both blocks: no noise is needed.
- **Measured, BW2.** No noise, 20000 packets: 2.32 % ambiguous; per (sent, other) block pair, 29 to 49 of 5000 (1/127 on average).
- **Why both blocks were 24 of 1500 in the first measurement.** The wrong passes and the refusals are the same set: the aliases.

**What the rule costs.** From the signal alone, nothing beyond what is needed.
- **Measured.** Over the 16 points simulated (clean down to 5 dB), the rule passed 0 wrong packets. Every packet it refused as ambiguous was an alias, so the channel bits fit two CRC-valid packets equally well. One transmission cannot do better.
- **The cost.** 1 single-transmission decode in 64 (BW3) waits for a second transmission.
- **What the packet itself would settle.** The LDL_DATA Control field is "Reserved (set to zero)" [1, Table 7.2.4.1-1], and an alias rarely has it zero. Clean, keeping the one of the two whose Control field is 0 would have refused 23 of the 1031 n = 64 aliases instead of all 1031, and 2 of 210 at n = 512. Applied to the two decodes alone, without the rule, it passed 2 wrong packets of 64000 at 6 dB. Applied to the alias pair the rule computes, it was not measured. It relies on the sender setting a field the receiver "must ignore", and it is not built (Left as it is).
  - *Measured 2026-11-25, on saga:* applied to the alias pair, it holds only for a sender that sets Control to 0, and the T9 test-file generator does not. It is still not built ([below](#the-control-field-tie-break-measured)).

#### The Control-field tie-break (measured)

- **The tie-break.** When a packet passes under one block and its re-encoded block reads as a
  second CRC-valid packet under the other, keep the one whose Control field is 0, provided the
  other's is not. Otherwise both stay ambiguous, as now.
- **The simulation.** As above: random BW3 packets, BPSK at Es/N0 per coded bit, soft Viterbi
  under each block in turn, `crc32_pass` and `rate1_ambiguous` from the decoder. 64000
  packets at n = 64 and 15000 at n = 512 per point. Each cell is the rule as built → with the
  tie-break.

Senders that set Control to 0:

| Es/N0 | n = 64 refused | n = 64 wrong | n = 512 refused | n = 512 wrong |
|---|---|---|---|---|
| clean | 927 → 11 | 0 → 0 | 236 → 3 | 0 → 0 |
| 10 dB | 950 → 19 | 0 → 0 | 240 → 4 | 0 → 0 |
| 6 dB | 870 → 107 | 0 → 0 | 1 → 0 | 0 → 0 |
| 4 dB | 16 → 5 | 0 → 0 | 0 → 0 | 0 → 0 |

Senders that set Control to a value from 1 to 255:

| Es/N0 | n = 64 refused | n = 64 wrong | n = 512 refused | n = 512 wrong |
|---|---|---|---|---|
| clean | 1032 → 1030 | 0 → 2 | 264 → 262 | 0 → 2 |
| 10 dB | 988 → 979 | 0 → 9 | 256 → 255 | 0 → 1 |
| 6 dB | 840 → 837 | 0 → 3 | 0 → 0 | 0 → 0 |
| 4 dB | 6 → 6 | 0 → 0 | 0 → 0 | 0 → 0 |

- **Control 0.** The tie-break settles all but about 1 alias in 80 clean, and passes nothing wrong.
- **Control not 0.** It settles none of a sender's own packets. About 1 alias in 200 passes in their place, with the wrong content (17 of 3386), where the rule passes none.
- **A sender that does not zero Control.** One is in T9. The test-file generator's BW3 packets that decode carry Control 133, 221 and 5 (3 of 3). The two Ed.1 on-air packets carry 0.
- **So it is not built.** It would trade the rule's 0 wrong passes for wrong passes on a sender that exists. Limiting it to the Ed.1 variant rests on 2 packets. A BW3 alias still waits for a retransmission.

### BW0, BW1 and BW5: the all-zero PDU

- **Every check passes it.** CRC-8 (BW5, BW0), CRC-16 (HDL_ACK, read either way) and CRC-4 all start at zero (13.3).
- **The decoder reaches it on nothing.** Soft values that carry no information (all zero) decode to the all-zero payload for all three types: every Viterbi tie goes to the zero branch and start state 0 (measured on `walsh64_decode`).

What each type's all-zero payload is, by the standard:

| Type | The all-zero payload | Rule now |
|---|---|---|
| BW5 | Protocol 000. No PDU: FLSU is 001 and FTM 100, both "(fixed)" [1, 5.3, Table 5.3-1]. Under linking protection the last 48 bits are scrambled (9.4.1), and a scrambled PDU is all zero once in 2^48 | Refused: "all-zero PDU" |
| BW1 | The HDL_ACK with every bit NAK. The receiving PU sends it on every DataTimeout: S:HDL_ACK(naks), "Clear TxAck to all zeroes. Send an HDLACK PDU containing TxAck" [1, 7.1.5.2] | Passes when its data carries signal ([below](#the-signal-evidence-check-of-bw0-and-bw1)) |
| BW0 | RLSU_Handshake, Link ID 0, Continue Handshake, Reason 0 [1, 6.3.2]. Link ID 0 is the formula's value for 16368 of the 1047552 ordered pairs of different addresses (computed) | Passes when its data carries signal ([below](#the-signal-evidence-check-of-bw0-and-bw1)) |

- **Test.** `tests/ale3g_gen_score.py zero` sends the three all-zero payloads and a near-zero BW5 (Protocol 001, every other bit 0) clean. Each must give the verdict above, with its fields where it passes. The base decoder gives 3/4 (the all-zero BW5 passes); this one gives 4/4. It is the run_all row "3G generator, all-zero PDUs".
- **run_all (measured, 2026-11-25, on saga).** `run_all.py --only 3G` on this change: 30 rows, 0 worse. The new row reads 4/4. Every other row equals the robustness branch tip above, including its 5 rows that are better than the baseline, which predates that merge.

### The signal-evidence check of BW0 and BW1

The all-zero BW0 and BW1 payloads are PDUs, so they cannot be refused on their bits. What tells
a real one from a decode of nothing is the signal it was decoded from.

- **Found.** Measured: a BW0 recording that ends where its data starts passed as an
  RLSU_Handshake on Link ID 0, whatever was sent. The decoder sees no samples there, the soft
  values are zero, and the all-zero payload passes the CRC-8.
- **The figure.** Each 64-symbol data word, de-spread by the PN and summed over its four
  repeats, is split over the 16 Walsh words. Its share is the strongest word's energy over the
  word's whole energy, phase-blind: 1 for a clean word, 0 where there is no energy. On noise it
  is the largest of 16 shares of about 1/64, so about 0.05.
  - **Where it is taken.** On the final equaliser output, the one the soft bits come from.
    There noise reads 0.06 to 0.10, not 0.05: the equaliser and the per-run phase follow the
    words decided from the noise.
  - **The figure the rule uses.** The mean share over the burst's data words. `ale3g-decode`
    gives it as `data_share` on every BW0 and BW1 line.
- **Rule.** A BW0 or BW1 counts only when its mean data share is at least 0.14. Otherwise the verdict is "fail", and the reason says the data carries no signal.
- **What it costs.** Nothing measured. The share falls with the signal, but the decode fails
  first.

Measured on the generator, `ale3g-gen` bursts through `ale3g-decode` (2026-11-25, on saga):

| Bursts | Of | Mean data share |
|---|---:|---|
| Real BW0 and BW1 that decode right, white noise, clean to −5 dB | 79 | 0.307 and up (−5 dB) |
| The same, the detector loosened to 0.15 (`--accept`, `--anchor`), −4 to −7 dB | 126 | 0.182 and up (−7 dB) |
| The same, CCIR good, moderate and poor, clean to 0 dB | 404 | 0.198 and up (poor, clean) |
| BW0 with its data replaced by digital silence or by noise, then white noise or CCIR poor, clean to 0 dB | 1062 | 0.101 at most |
| BW0 cut where its data starts, clean to 0 dB | 42 | 0.003 at most |

- **The PDUs.** Each real row has four: the all-zero BW0 and BW1, an RLSU_Handshake on
  Link ID 5, and a TM. The BW0 rows have the all-zero BW0 and the Link ID 5 Handshake.
- **The base decoder on the cut BW0.** 5 of the first 10 passed, every one as the all-zero
  Handshake. With the rule, 0 of 42 pass.
- **The detection limit.** With the detector as it is, no burst is found at −6 dB. At −4 and
  −5 dB, 13 of 80 are found, and every one decodes right.
- **The threshold.** 0.14 lies between the two: about 0.04 above the highest share without
  signal (0.101) and about 0.04 below the lowest real one (0.182).

**Part of the data.** A burst cut short keeps the words it has.
- **The all-zero BW0.** Cut at 5 or 10 % of its 13 data words, it is refused (share 0.047
  to 0.103). Cut at 20 % or later, it passes with every field right (0.187 and up).
- **The four non-zero BW0 PDUs** (the Link ID 5 Handshake, a broadcast, a scanning call, a
  notification), cut at 0 to 40 % of the data, clean, 10 and 3 dB. 0 of 352 passed with a
  wrong field. Up to 30 % every one failed; at 40 %, 11 of 44 decoded right.

**BW1.** The detector tells BW1 from BW5 by the Walsh words of its data.
- **What the detector does.** A BW1 cut anywhere up to 60 % of its data, or with silent or noise data, is typed BW5, and BW5 refuses the all-zero PDU already. Cut at 80 %, it is BW1 again and decodes right (share 0.74 to 0.80).
- **Why the rule covers BW1 anyway.** The same rule applies to BW1, which costs nothing.

**Misdetections.** Two 10 min recordings of white noise alone. The detector was loosened to
0.30, 0.20 and 0.15 on the first, and to 0.12 and 0.10 on the second. They gave one BW0
detection (at 0.15, share 0.079) and no BW1.

**Two other figures, not used.**
- **The preamble's share.** This compares the data with the burst's own preamble. The ratio of the data share to the preamble's share (the same figure over 64 known symbols) does not separate. Real bursts that decode right go as low as 0.31 under fading (the preamble and the data fade apart), and noise data goes as high as 0.32.
- **The re-encoded share.** Suggested under [Left as it is](#left-as-it-is), this is the share of hard decisions the decoded codeword re-encodes to. On BW0 noise data it reads 42 to 47 of 52 (24 bursts): the Viterbi decoder picks the closest of 2^26 codewords.

**Test.** `tests/ale3g_gen_score.py silence` is the run_all row "3G generator, no signal in BW0 and BW1 data". It sends:
- the four PDUs clean, and at 6 and 0 dB over 3 seeds;
- each PDU cut where its data starts;
- the two BW0 cut halfway;
- the two BW0 with silent and with noise data.

The base decoder gives 46/48: both BW0 cut at the data pass. This one gives 48/48.

**run_all (measured, 2026-11-25, on saga).** `run_all.py --only 3G` with `run_all.sh`'s arguments, on the binaries of this change and on those of the base (the merge that refused the all-zero BW5), both scored by this change's scripts:
- **The result.** 31 rows each, 0 worse.
- **The one row that differs.** The new row: 46/48 at the base, 48/48 here.
- **The rest.** Every other row is equal, including the 5 that are better than the baseline (as [above](#bw0-bw1-and-bw5-the-all-zero-pdu)).

### Round trip, stage by stage (measured, 2026-11-25, on saga)

Ran `tests/ale3g_gen_score.py roundtrip` (the 22 bursts, 5 seeds) on the binaries of each
stage, built from its commit on this branch with the flags CMake uses.

- **Stages.** "Final" is the branch tip: fix 2b, the BW0 rescoring of step 7, BW2 combining under every block and rotation when no packet passed, and the two rules above.
- **Cells.** Each cell is bursts decoded with every field equal, base / fix 3 / + fix 1 / + fix 2a / final.

**White noise.** The clean column has one burst per SUITE entry: of 4, 4, 3, 6 and 5.

| type | AWGN clean | AWGN 20 dB | AWGN 16 dB | AWGN 13 dB | AWGN 10 dB | AWGN 6 dB | AWGN 3 dB | AWGN 0 dB |
|---|---|---|---|---|---|---|---|---|
| BW0 (of 20) | 4 / 4 / 4 / 4 / 4 | 20 / 20 / 20 / 20 / 20 | 20 / 20 / 20 / 20 / 20 | 20 / 20 / 20 / 20 / 20 | 20 / 20 / 20 / 20 / 20 | 20 / 20 / 20 / 20 / 20 | 20 / 20 / 20 / 20 / 20 | 20 / 20 / 20 / 20 / 20 |
| BW1 (of 20) | 4 / 4 / 4 / 4 / 4 | 20 / 20 / 20 / 20 / 20 | 20 / 20 / 20 / 20 / 20 | 20 / 20 / 20 / 20 / 20 | 20 / 20 / 20 / 20 / 20 | 20 / 20 / 20 / 20 / 20 | 20 / 20 / 20 / 20 / 20 | 20 / 20 / 20 / 20 / 20 |
| BW2 (of 15) | 3 / 3 / 3 / 3 / 3 | 15 / 15 / 15 / 15 / 15 | 14 / 14 / 15 / 15 / 15 | 0 / 0 / 5 / 5 / 10 | 0 / 0 / 5 / 5 / 10 | 0 / 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 / 0 |
| BW3 (of 30) | 6 / 6 / 6 / 6 / 6 | 30 / 30 / 30 / 30 / 30 | 30 / 30 / 30 / 30 / 30 | 30 / 30 / 30 / 30 / 30 | 30 / 30 / 30 / 30 / 30 | 30 / 30 / 30 / 30 / 30 | 5 / 5 / 5 / 30 / 30 | 0 / 0 / 0 / 29 / 29 |
| BW5 (of 25) | 5 / 5 / 5 / 5 / 5 | 25 / 25 / 25 / 25 / 25 | 25 / 25 / 25 / 25 / 25 | 25 / 25 / 25 / 25 / 25 | 25 / 25 / 25 / 25 / 25 | 25 / 25 / 25 / 25 / 25 | 25 / 25 / 25 / 25 / 25 | 24 / 25 / 25 / 25 / 25 |

**CCIR good (0.5 ms, 0.1 Hz).**

| type | clean | 20 dB | 10 dB | 6 dB |
|---|---|---|---|---|
| BW0 (of 20) | 20 / 20 / 20 / 20 / 20 | 20 / 20 / 20 / 20 / 20 | 18 / 20 / 20 / 20 / 20 | 19 / 19 / 19 / 19 / 20 |
| BW1 (of 20) | 19 / 19 / 19 / 19 / 20 | 16 / 19 / 19 / 19 / 20 | 17 / 18 / 18 / 18 / 19 | 15 / 16 / 16 / 16 / 17 |
| BW2 (of 15) | 10 / 10 / 13 / 13 / 13 | 6 / 6 / 13 / 13 / 13 | 0 / 0 / 1 / 1 / 4 | 0 / 0 / 0 / 0 / 0 |
| BW3 (of 30) | 22 / 22 / 22 / 30 / 30 | 20 / 20 / 20 / 28 / 29 | 19 / 19 / 19 / 28 / 28 | 15 / 15 / 15 / 24 / 24 |
| BW5 (of 25) | 23 / 24 / 24 / 24 / 25 | 23 / 24 / 24 / 24 / 25 | 19 / 21 / 21 / 21 / 24 | 18 / 18 / 18 / 18 / 20 |

**CCIR moderate (1 ms, 0.5 Hz).**

| type | clean | 20 dB | 10 dB | 6 dB |
|---|---|---|---|---|
| BW0 (of 20) | 19 / 20 / 20 / 20 / 20 | 20 / 20 / 20 / 20 / 20 | 19 / 19 / 19 / 19 / 20 | 17 / 18 / 18 / 18 / 19 |
| BW1 (of 20) | 13 / 20 / 20 / 20 / 20 | 13 / 20 / 20 / 20 / 20 | 11 / 18 / 18 / 18 / 19 | 10 / 18 / 18 / 18 / 19 |
| BW2 (of 15) | 1 / 1 / 7 / 7 / 7 | 0 / 0 / 5 / 5 / 7 | 0 / 0 / 1 / 1 / 1 | 0 / 0 / 0 / 0 / 0 |
| BW3 (of 30) | 4 / 4 / 4 / 25 / 27 | 4 / 4 / 4 / 22 / 26 | 3 / 3 / 3 / 17 / 19 | 2 / 2 / 2 / 12 / 16 |
| BW5 (of 25) | 22 / 24 / 24 / 24 / 24 | 19 / 23 / 23 / 23 / 23 | 18 / 22 / 22 / 22 / 22 | 17 / 21 / 21 / 21 / 22 |

**CCIR poor (2 ms, 1 Hz).**

| type | clean | 20 dB | 10 dB | 6 dB |
|---|---|---|---|---|
| BW0 (of 20) | 17 / 18 / 18 / 18 / 18 | 17 / 18 / 18 / 18 / 18 | 15 / 17 / 17 / 17 / 17 | 15 / 16 / 16 / 16 / 16 |
| BW1 (of 20) | 11 / 17 / 17 / 17 / 17 | 12 / 17 / 17 / 17 / 17 | 9 / 18 / 18 / 18 / 18 | 10 / 15 / 15 / 15 / 16 |
| BW2 (of 15) | 0 / 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 / 0 |
| BW3 (of 30) | 0 / 0 / 0 / 17 / 20 | 0 / 0 / 0 / 14 / 18 | 0 / 0 / 0 / 9 / 11 | 0 / 0 / 0 / 3 / 3 |
| BW5 (of 25) | 22 / 25 / 25 / 25 / 25 | 20 / 22 / 22 / 22 / 22 | 18 / 22 / 22 / 22 / 22 | 15 / 19 / 19 / 19 / 19 |

Totals, base → final. Wrong is a check passed with any field other than the one sent; false
is a detection where nothing was sent.

| Channel, SNR | bursts | found | decoded | mistyped | wrong | false |
|---|---:|---|---|---|---|---|
| AWGN clean | 22 | 22 → 22 | 22 → 22 | 0 → 0 | 0 → 0 | 0 → 0 |
| AWGN 20 dB | 110 | 110 → 110 | 110 → 110 | 0 → 0 | 0 → 0 | 0 → 0 |
| AWGN 16 dB | 110 | 110 → 110 | 109 → 110 | 0 → 0 | 0 → 0 | 0 → 0 |
| AWGN 13 dB | 110 | 110 → 110 | 95 → 105 | 0 → 0 | 0 → 0 | 0 → 0 |
| AWGN 10 dB | 110 | 110 → 110 | 95 → 105 | 0 → 0 | 0 → 0 | 0 → 0 |
| AWGN 6 dB | 110 | 110 → 110 | 95 → 95 | 0 → 0 | 0 → 0 | 0 → 0 |
| AWGN 3 dB | 110 | 110 → 110 | 70 → 95 | 0 → 0 | 0 → 0 | 0 → 0 |
| AWGN 0 dB | 110 | 108 → 110 | 64 → 94 | 1 → 0 | 0 → 0 | 0 → 0 |
| good clean | 110 | 107 → 110 | 94 → 108 | 0 → 0 | 0 → 0 | 0 → 0 |
| good 20 dB | 110 | 103 → 109 | 85 → 107 | 1 → 0 | 0 → 0 | 0 → 0 |
| good 10 dB | 110 | 98 → 107 | 73 → 95 | 3 → 0 | 0 → 0 | 0 → 0 |
| good 6 dB | 110 | 93 → 99 | 67 → 81 | 0 → 0 | 0 → 0 | 0 → 0 |
| moderate clean | 110 | 99 → 109 | 59 → 98 | 7 → 0 | 0 → 0 | 0 → 0 |
| moderate 20 dB | 110 | 98 → 109 | 56 → 96 | 8 → 0 | 0 → 0 | 0 → 0 |
| moderate 10 dB | 110 | 93 → 107 | 51 → 81 | 9 → 0 | 0 → 0 | 0 → 0 |
| moderate 6 dB | 110 | 82 → 101 | 46 → 76 | 10 → 0 | 0 → 0 | 0 → 0 |
| poor clean | 110 | 100 → 110 | 50 → 80 | 6 → 0 | 0 → 0 | 0 → 0 |
| poor 20 dB | 110 | 98 → 110 | 49 → 75 | 7 → 0 | 0 → 0 | 0 → 0 |
| poor 10 dB | 110 | 90 → 109 | 42 → 68 | 8 → 0 | 0 → 0 | 0 → 0 |
| poor 6 dB | 110 | 84 → 102 | 40 → 54 | 8 → 0 | 0 → 0 | 0 → 0 |

- **Mistyping.** Fix 3 took it from up to 10 per point (0 to 3 under the good channel, 6 to 10
  under moderate and poor, 1 at 0 dB in white noise) to 0 at every point. On the 30 min noise row
  the one mistyped burst went too.
- **BW2.** A transmission alone is still a rate-1 code: a datagram whose packets are not
  repeated in it still needs about 16 dB. Two of the three SUITE datagrams repeat their one
  packet in every position, so 10/15 decode at 13 and 10 dB.
- **BW3.** It now decodes at 0 dB (29/30, from 0). Under the poor channel 20/30 decode
  clean, from 0, and 3/30 at 6 dB.

### Retransmissions combined (measured, 2026-11-25, on saga)

Ran `tests/ale3g_gen_score.py retx`. Each SUITE BW2 datagram and BW3 packet is sent 4 times in
one recording, FTcount counting up: base → final. A cell counts the datagrams (BW2) or packets
(BW3) delivered, every field equal, within that many transmissions. The receiver delivers a
packet once it passes; the cell does not need every transmission to pass.

| Channel, SNR | type | of | within 1 | within 2 | within 3 | within 4 | wrong, mistyped, false |
|---|---|---:|---|---|---|---|---|
| AWGN 16 dB | BW2 | 15 | 15 → 15 | 15 → 15 | 15 → 15 | 15 → 15 | 0, 0, 0 → 0, 0, 0 |
| AWGN 16 dB | BW3 | 30 | 30 → 25 | 30 → 30 | 30 → 30 | 30 → 30 | 0, 0, 0 → 0, 0, 0 |
| AWGN 13 dB | BW2 | 15 | 0 → 10 | 0 → 15 | 0 → 15 | 0 → 15 | 0, 0, 0 → 0, 0, 0 |
| AWGN 13 dB | BW3 | 30 | 30 → 25 | 30 → 30 | 30 → 30 | 30 → 30 | 0, 0, 0 → 0, 0, 0 |
| AWGN 10 dB | BW2 | 15 | 0 → 7 | 0 → 15 | 0 → 15 | 0 → 15 | 0, 0, 0 → 0, 0, 0 |
| AWGN 10 dB | BW3 | 30 | 30 → 25 | 30 → 30 | 30 → 30 | 30 → 30 | 0, 0, 0 → 0, 0, 0 |
| AWGN 6 dB | BW2 | 15 | 0 → 0 | 0 → 15 | 0 → 15 | 0 → 15 | 0, 0, 0 → 0, 0, 0 |
| AWGN 6 dB | BW3 | 30 | 30 → 25 | 30 → 30 | 30 → 30 | 30 → 30 | 0, 0, 0 → 0, 0, 0 |
| AWGN 3 dB | BW2 | 15 | 0 → 0 | 0 → 10 | 0 → 13 | 0 → 15 | 0, 0, 0 → 0, 0, 0 |
| AWGN 3 dB | BW3 | 30 | 11 → 25 | 16 → 30 | 21 → 30 | 25 → 30 | 0, 0, 0 → 0, 0, 0 |
| AWGN 0 dB | BW2 | 15 | 0 → 0 | 0 → 3 | 0 → 7 | 0 → 8 | 0, 0, 0 → 0, 0, 0 |
| AWGN 0 dB | BW3 | 30 | 0 → 25 | 0 → 30 | 0 → 30 | 0 → 30 | 0, 0, 0 → 0, 0, 0 |
| AWGN −3 dB | BW2 | 15 | 0 → 0 | 0 → 0 | 0 → 0 | 0 → 0 | 0, 0, 0 → 0, 0, 0 |
| AWGN −3 dB | BW3 | 30 | 0 → 0 | 0 → 17 | 0 → 24 | 0 → 26 | 0, 0, 0 → 0, 0, 0 |
| good 20 dB | BW2 | 15 | 3 → 10 | 7 → 14 | 11 → 15 | 12 → 15 | 0, 0, 0 → 0, 0, 0 |
| good 20 dB | BW3 | 30 | 23 → 25 | 25 → 30 | 28 → 30 | 29 → 30 | 0, 0, 0 → 0, 0, 0 |
| good 10 dB | BW2 | 15 | 0 → 3 | 0 → 10 | 0 → 12 | 0 → 14 | 0, 0, 0 → 0, 0, 0 |
| good 10 dB | BW3 | 30 | 18 → 23 | 23 → 30 | 27 → 30 | 27 → 30 | 0, 0, 0 → 0, 0, 0 |
| moderate 20 dB | BW2 | 15 | 0 → 5 | 1 → 8 | 1 → 9 | 2 → 11 | 0, 0, 0 → 0, 0, 0 |
| moderate 20 dB | BW3 | 30 | 4 → 22 | 6 → 30 | 10 → 30 | 11 → 30 | 0, 0, 0 → 0, 0, 0 |
| moderate 10 dB | BW2 | 15 | 0 → 0 | 0 → 1 | 0 → 4 | 0 → 5 | 0, 0, 0 → 0, 0, 0 |
| moderate 10 dB | BW3 | 30 | 3 → 16 | 3 → 27 | 7 → 27 | 8 → 28 | 0, 0, 0 → 0, 0, 0 |
| poor 20 dB | BW2 | 15 | 0 → 0 | 0 → 2 | 0 → 4 | 0 → 4 | 0, 0, 0 → 0, 0, 0 |
| poor 20 dB | BW3 | 30 | 0 → 12 | 0 → 24 | 2 → 28 | 2 → 29 | 0, 0, 0 → 0, 0, 0 |
| poor 10 dB | BW2 | 15 | 0 → 0 | 0 → 0 | 0 → 1 | 0 → 1 | 0, 1, 0 → 0, 0, 0 |
| poor 10 dB | BW3 | 30 | 0 → 5 | 0 → 11 | 1 → 17 | 1 → 18 | 0, 0, 0 → 0, 0, 0 |

- **The base receiver.** It decoded each transmission alone, so a BW2 datagram that fails once fails every time at that SNR.
- **Combining.** With it, BW2 is delivered within two transmissions down to 6 dB, and BW3 within four in 26 of 30 cases at −3 dB.
- **BW2 under the poor channel.** It stays near 0, alone and combined.
- **BW3 within 1 transmission.** It fell from 30 to 25 at 16 to 6 dB. That is the ambiguity rule. One SUITE packet (the T9-variant n = 512) is one a single block leaves ambiguous. Its first transmission is block 0, which the base accepted because it tried block 0 first. That was correct, but by luck. It is now refused until the second transmission settles it.

### The test rows (measured, 2026-11-25, on saga)

Ran `tests/run_all.py --only 3G` on a fresh CMake build of the branch tip: 29 rows, 0 worse,
5 better.

- **T9.** Unchanged: 39/39 found and typed, 0 false, 19/39 decoded, BW2 packets 22/30.
- **Better.**
  - Watterson good at 20 dB: 85 → 107 of 110 decoded.
  - 30 min of noise with bursts: found 215 → 218, decoded 160 → 187, mistyped 1 → 0, false 0.
  - T9 interop data symbols: 124520 → 124787 of 125696, with fields equal 20/20 as before.
- **The rest.** Every other existing row is the same, and the 8 new rows read as recorded.

### Cost

- **T9.** The 12 files take 15.8 s, against 5.3 s at the base, on saga at a load of about 8.
- **One burst.** One n = 512 BW3 at 6 dB takes 2.4 s against 0.6 s. A BW3 that fails coherent tracking is tracked twice: 4.7 s.
- **run_all.** `run_all.py --only 3G` took 680 s at a load of about 10, against 42 s at a load of about 2 at the base. It also has 2 more measures, and the load differs, so the two times do not compare.

### Left as it is

- **BW2 under the CCIR poor channel.** 0 decoded at every SNR, and at most 4 of 15 datagrams within 4 transmissions at 20 dB.
  - **What was ruled out.** A wider equaliser (11 or 15 taps a side, against 7) did not change it (measured on the retransmission sweep at 20 and 10 dB).
  - **The cause.** It was not found.
- **BW3 under the poor channel at 6 dB.** 3/30. Once a fade has turned the labels, the equaliser that makes the next decisions was trained on them. A decision independent of the equaliser (a non-coherent Walsh decision over the paths) was not built.
- **Detection.** Under fading some bursts are still not found: for example, 102 of 110 under the poor channel at 6 dB.
- **BW0, BW1 and BW5.** The all-zero PDU passes their CRCs (above).
  - *Superseded 2026-11-25, kept as written:* BW5 now refuses it.
  - **BW0 and BW1.** Their all-zero PDUs are real, so they pass. A burst whose soft values carry nothing decodes to them too, as an all-NAK HDL_ACK or an RLSU_Handshake on Link ID 0. A check on the soft values themselves (for example the share of hard decisions the codeword re-encodes to) would tell the two apart. It is not built.
    - *Superseded 2026-11-25, kept as written:* the check is built, on the data's Walsh share rather than the re-encoded share ([The signal-evidence check](#the-signal-evidence-check-of-bw0-and-bw1)).
- **The BW3 Control-field tie-break.** It would cut BW3's ambiguous refusals about 45-fold (above). It is not built.
  - *Measured 2026-11-25, kept as written:* about 84-fold at n = 64 and 79-fold at n = 512, clean, for a sender that zeroes Control. For one that does not, as T9's test-file generator does not, it passes wrong packets. It is still not built ([The Control-field tie-break](#the-control-field-tie-break-measured)).

## Not determinable here

- Which revision of MIL-STD-188-141 the requirement means (141B, C or D). The integration plan already records this; the appliance specification would answer it.
- Which revision of 4538 generated T9's BW3 data PN, BW3 n values, BW4 data and BW6 (above).
- Whether a BW0 is recognised: there is no BW0 recording.
- What sets the FTcount 39 in the BW2 file, and the BW4 seeds in On-air C.
- Step 2. Whether the BW5 file's and On-air A's BW5 PDUs and all four BW1 PDUs are scrambled under linking protection, and with what key and seed. The key would answer it.
- Step 2. The BW3 interleaver for n = 160, used by two T9 files, and whether the fetch rule measured at n = 480 and n = 512 holds at other sizes. A 4538 edition that tabulates them, or the generator's source, would answer it.
- Step 2. Which edition gives -6 for BW3's delta column increment of the fetch at n = 512. Ours prints -7, which makes no permutation.
- Step 2. What spreads the BW4 file's two bursts.
- Step 2. The test-file generator's BW3 variant: which product or edition uses that PN and bit order.
- Step 3. The transmit filter: 13.10 names "equivalent low pass filters" without giving them.
- Step 3. The BW3 interleaver for any n other than 64, 128, 256, 480 and 512. `ale3g-gen` refuses those sizes.
- Step 3. Whether the BW2 packet number counts the first packet as 0. Table 7.1.4.1-2 says only "counts up from zero".
- Step 3. Whether our BW0 and BW1 bursts interoperate with another radio: T9 has no BW0 and no BW1 whose check passes. A recording of a known BW0 or BW1 from a 4538 radio would answer it.

## References

[1] NATO, "Technical Standards for an Automatic Radio Control System (ARCS) for HF Communication Links," STANAG 4538, Ed. 1, Annex C. NATO UNCLASSIFIED, releasable for Internet transmission. Copy held on uror, `groupsio/MARS-S4538-3G-ALE/STANDARDS & MILITARY PAPERS/4538Eed01.pdf` (private group material: not copied into this repo).
[2] U.S. Department of Defense, "Interoperability and Performance Standards for Medium and High Frequency Radio Systems," MIL-STD-188-141D, Appendix C. Copy held on uror, same folder, `MIL-STD-188-141D.pdf`.
[3] T9 test set: 12 WAV files in one zip, uror `groupsio/MARS-S4538-3G-ALE/S4538 .wav files/`, fetched by `tools/fetch_testdata.py`.

## Fixed-channel RLSU under the station controller

Set `ale-rlsu-addresses` to the station's private JSON map from its own
and its peers' operator addresses to their Appendix C 11-bit addresses.
The controller uses the RLSU endpoint when that field is set. The map
must contain the station's service address and use unique values. Keep
the numeric addresses in the station file.

### Sharing the radio with 2G ALE (Refs #237)

With both `ale-link` and `ale-rlsu-addresses` configured, gale-rx runs both
modems for the tuned service. One `live_110a.py cat` reads the radio's RTP
stream and writes the same 48 kHz PCM blocks, including gap fill, to both
decoders throughout each dwell. This implements simultaneous listening
under MIL-STD-188-141B C.4.4, C.4.6.3 and C.5.2 `ListenForCalls(chan)`.
The existing scheduler controls the dwell. This change leaves scan timing
(C.4.4.2), 2G measurements and the fixed RLSU traffic index unchanged.
The station and peer names still use the configured address map (C.4.5).

Channel table rows accept independent boolean `ale_2g` and `ale_3g` flags
(C.4.11.3). False prevents link establishment in that generation, including
answers. Both decoders still hear the channel. Omission permits the configured
modem, preserving older tables. Existing traffic policy still applies.

For an operator call, send the controller a claim such as

```json
{"cmd":"claim","service":"test-svc","channel":"C1","to":"TESTB2","kind":"operator","generation":"2g","confirmed":true}
```

Use `"generation":"3g"` for RLSU. An explicit unavailable generation is
refused. For compatibility, an omitted generation selects RLSU when its
map is configured and 2G otherwise. BOOK uses that default. The port choice
is local too. A single modem keeps `ale-port`. With both configured, RLSU
keeps that port and ale-link uses `ale-2g-port`, defaulting to `ale-port`
plus 10000 (minus 10000 if the sum would exceed 65535).

The first granted call owns the existing radio claim until release. A
competing answer cannot queue or key. Each modem has its own call records
and control socket, so identical peers and frame numbers cannot transfer
a grant. Both use the same standing-grant and EMCON checks. The pair restarts
together if either modem loses its control connection. Check
`status.ale.generations` for connected modems and `status.ale.last` for
the generation of each call.

### RLSU settings

Set `ale-rlsu-generator` and `ale-rlsu-decoder` to the modem binaries and
`ale-rlsu-channel` to the common Appendix C traffic channel index. Set
`ale-rlsu-busy-dbfs` to the receiver's measured occupancy threshold and
`ale-rlsu-order-lead-ms` to the measured local time to prepare and start
playback. Those two are station settings. The reply window comes from
141B Notice 1 §§C.5.2.4.2.10 and C.5.2.4.2.10.2. That interval is
measured at the responder. The caller's receive check includes up to two
80 ms propagation legs, using Appendix C Table C-XLII.

The caller listens for two quiet seconds before a scanning call
(§C.5.2.4.2.1). Its threshold starts at `ale-rlsu-busy-dbfs`. While idle
it tracks the median of the last second of live BW0 levels plus ale-link's
default 4 dB margin, rising at most 0.5 dB/s. LINK freezes the threshold
so a busy signal cannot raise it during the attempt
(`tools/ale_rlsu.py:219-234`). The responder keeps the configured
threshold for its traffic listen.

- **The standard schedules a reply for either verdict.** §C.5.2.4.2.3
  has the responder "Listen on a traffic channel for approximately 800 ms
  to determine occupancy, and Key its transmitter for its response, in
  accordance with C.5.2.4.2.10.2". §C.5.2.4.2.10.2 puts the reply's start
  at 2208 Tsym (920 ms) after the end of the call, measured at the
  responder. In Table C-XXXII, the state AsyncTrafCheck sends the
  LE_Handshake on FinishedListening, with no branch that withholds it.
- **The listen decides the reply's content.** In 141B Appendix C the
  responder's R_Listen state (Table C-XXXI in the standard's own copy; Notice 1
  numbers it Table C-XXXII) sends LE_Handshake COMMENCE with the traffic channel
  when the channel reads vacant, and CONTINUE with NO_TRAF_CHAN (Table C-XXIII
  command 0, Table C-XXIV reason 2) when it reads occupied; that reply goes
  to R_Continue and then Scanning, so the responder is not linked.
  `ale_rlsu.py` renders both replies as soon as the call ends and announces
  the second with the first (`TX ... alt=`). The controller binds each by
  its sha256. The RLSU_CLEAR line carries `busy=` and `final=`: the listen's
  verdict, fixed once the listen has run to 760 ms. The go waits for it (not
  past the reply's target) and gale-key plays the alternative when it says
  busy. A caller that hears CONTINUE, NO_TRAF_CHAN with its link id records
  the call as failed (ListenForResponse's other-command branch). With no
  blocks after the call, local policy declares VACANT at 760 ms on the
  wall clock. With samples, quiet must
  begin within 50 ms of the call end and last through the listen
  (`tools/ale_rlsu.py:45-48,287-298`).
- **Radio head.** The controller requests prepared replies on a head too
  (`tools/ale_ctl.py:604`). It records the announced alternative but binds
  it only for gale-key (`tools/ale_ctl.py:895,1049-1054`). A vacant verdict
  releases COMMENCE. A busy verdict with no bound alternative cancels the
  go (`tools/ale_ctl.py:1082-1088`, `tools/gale_rx.py:5464-5477`). That
  leaves a gap against Table C-XXXII AsyncTrafCheck on the head.
  Har logged “CONTINUE, NO_TRAF_CHAN sent” at 2026-12-11 04:09:33Z
  (#211). The endpoint emits that message on TXDONE from its saved busy
  verdict (`tools/ale_rlsu.py:205-207,319-322`). The log alone cannot
  identify the waveform played.
- **The listen is logged.** For each prepared reply, `ale_rlsu.py` sends
  `RLSU_CLEAR` lines. Each line gives `until`, the time the channel reads
  clear to (0 while it does not), the quiet run's `quiet_since` and
  `quiet_end`, and `max_dbfs`. `max_dbfs` is the highest 40 ms block that
  starts from the call's end to 0.9 s after it. The line also gives the
  threshold. The controller logs `ale-rlsu-listen` on the first line and
  each change of verdict, with times in ms after the call's end. It logs
  `ale-rlsu-ready` at the reply's go, with `rlsu_clear: absent` when no
  line came. A gale-key refusal of the reply ends with the same fields,
  and so does a radio head's `ale-rlsu-go` stop.

The endpoint consumes the controller's RTP stream. It writes transmit
WAVs to the controller's outbox and reports them through the existing
ALE link interface. The station controller makes the link claim and
applies its existing PTT gates before it orders any playback.
Every reply is prepared: the response waveform and the PTT owner's
preparation run while the receiver listens. On a gale-key radio, gale-key
asks the controller for the reply's go from 920 ms less its PTT lead. It
gets the go while the frame, its claim and the ale grant hold and the
window is open, then runs its final PTT checks. Without a go by 1,012 ms
less the lead, it refuses the reply. On a radio head, gale-rx answers
draws-send's go on the same terms (below). An unprepared reply is ordered
once the listen has run, whatever it read.

### The choice 6 RLSU step

Choice 6 runs `tools/rlsu_leg.py` after the stage 5 step (Alex,
2026-12-03: "Script both"). It asks nothing. Nobody types a value: the
step derives each one from what the stations already hold, read only and
before anything changes, and exits 2 naming the source it could not read.

- **Address map.** Neither 141B Appendix C nor `ale_rlsu.py` maps an
  operator address to an 11-bit one, so the step assigns them in sorted
  station order from 1 (Gangleri 1, Har 2). The keys are each station's
  address in the run's service, from the bare files' T2 env.
- **Channel.** Both transmitters must be on one channel now (each
  controller's status). Its index is its place in the service's channel
  table in the bare files, and that place must match at both stations.
- **`ale-rlsu-busy-dbfs`.** The initial caller threshold and the
  responder's traffic threshold (above). It is the station's
  receive noise, measured with
  the same measure `ale_rlsu.py` compares against the threshold. The
  step runs the RLSU decoder (`ale3g-decode --bw0-stream 48000
  --bw0-levels`) on ale-link's live stream for 5 s and takes the 10th
  percentile of its 40 ms block levels. To that it adds ale-link's busy
  margin (`busy_db` in `status.ale.rx_level`, ale-link `--busy-db`). It
  turns ALE answers off on both stations first, so neither keys, and it
  measures before the switch. The measure is read only on the station:
  nothing is written there and no audio leaves it. If it cannot be read,
  the step exits 2 and names the reason. The log gives the noise and the
  threshold. ale-link's floor is not used. On a radio head that floor
  follows the receive audio during the station's own key. On 2026-12-04
  that audio read −57.2 dBFS on Har, against −46.7 dBFS of channel noise.
  The −52.9 dBFS threshold taken from that floor read Har's channel busy
  throughout, so neither RLSU call could link.
- **`ale-rlsu-order-lead-ms`.** The median over this run's ALE answers of
  the order to the audio's start (the answer's gate, send, PTT and play
  phases in `status.ale.last`), rounded up. Every station prepares its
  reply (`ale_rlsu.py --prepare-reply`), so the lead is not used. A
  gale-key station's reply is timed to 920 ms by gale-key. A radio head's is
  ordered to draws-send at once: the Pi does its copy, checks and
  conversion during the listen, then waits at draws-txwav's go? before PTT
  on. gale-rx answers go (draws-send's timed go, `DRAWS_SEND_GO_WAIT=1`)
  at 920 ms less the go's lead to the audio (the Pi's PTT lead and about
  30 ms), whatever the listen reads, while the frame, its claim and the
  ale grant hold. It answers stop when they do not by 1,012 ms less that
  lead. The 252 ms bound (`ORDER_LEAD_MAX_MS` in
  `ale_rlsu.py`) applies only to a reply ordered after the listen, which
  no station now does.
- **Generator and decoder.** Where the station's deploy map installs
  `ale3g-gen` and `ale3g-decode`.

The step writes them on saga to its own folder,
`~/.local/share/greybeard-ale/rlsu-leg/<station>/ale-rlsu.conf` and
`ale-rlsu-addresses.json` beside it (mode 600), never in the repo. They are
not bare files. The step pushes its values to each station itself, the deploy
ships none of them, and `--fresh` refuses any bare file the station map gives
no place.

The station preflight checks that both deployment maps supply ale-link,
ale3g-gen and ale3g-decode. Before changing grants or configuration the
leg checks for connected 2G modems, usable addresses and a common channel
index permitting both generations. Run `st:rlsu` after the ALE leg with
both stations connected to dummy loads.

The switch is one change on each station. The step copies `gale-rx.conf` to
`gale-rx.conf.pre-rlsu` (an earlier run's copy is kept as the original),
merges in the six keys, writes the address map beside it and restarts
gale-rx. `ale_rlsu.py` must run within 60 s.

Then, in each direction (Gangleri calls Har, then Har calls Gangleri):

1. The called station's ALE answers go off, and STEPS grants ALE ANSWER
   again from its kiosk.
2. On the first direction, Gangleri places an explicit 2G operator claim
   into the dummy loads. Har must record a new 2G answer. Both must link
   and clear after release. With both modems still connected and the same
   grant on Har, Gangleri then places the RLSU call from BOOK. A missed
   call fails this proof. The reverse direction uses BOOK for RLSU.
3. Both controllers need a new linked outcome with `protocol` `rlsu`, and
   the responder's `reply_ms` must lie in 828–1,012 ms. A missing outcome
   or timing value fails.
4. One message goes from the caller's kiosk with 5066 ARQ, and its receipt
   comes back from the other kiosk. Both must reach Delivered by 5066 ARQ.
5. BOOK r ends the link, and both controllers' links must clear within
   45 s.

Whatever happened, ALE answers go off on both stations and are read back
off. Each `gale-rx.conf` is put back from its copy, the address map is
removed and gale-rx restarted. The conf must read back byte for byte as
before (its sha256), with `ale-link` running and `ale_rlsu.py` not.
Anything not back fails the step.

Exit 0 pass, 1 fail, 2 refused before anything changed, 3 driver error.
T1's `GALE_T1_RLSU=1` stand runs the same verdict, end and clear both
ways, then ALE answers off on both.
