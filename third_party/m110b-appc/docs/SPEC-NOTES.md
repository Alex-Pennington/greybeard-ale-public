# 110B Appendix C / STANAG 4539 waveform: what this code implements

Source: ITU-R Recommendation F.763-5 (2005), Annex 6, "High data rate waveforms at 3 200 to
12 800 bit/s using a serial transmission modem over HF circuits" (the same waveform as
MIL-STD-188-110B Appendix C and STANAG 4539). Values were read from the PDF's text layer through a
fetch tool, not from a visual check of the page. Items marked **INFERRED** were not in the text we
could read and are flagged in the code too.

## Signal
- 2400 symbols/s, 1800 Hz carrier. Pulse shape: the Annex gives FIR coefficients (§1.6.2) that we
  could not read; we use root-raised-cosine, alpha 0.35, at 9600 samples/s. **INFERRED** (only the
  transmit filter for test WAVs; the receiver's adaptive equalizer absorbs the difference).

## Frame structure
- Data frame = 256 data symbols + 31-symbol mini-probe (287 symbols, 119.6 ms).
- Initial preamble: optional AGC section of N x 184 symbols (N = 0..7; each block is the complex
  conjugate of the first 184 sync symbols), then a 287-symbol section:
  - 184 fixed sync symbols (table in `tables.cpp`)
  - 103-symbol mode block: `+` probe extended to 32 (FH16 twice), D0, D1, D2 (13 symbols each =
    D + Barker offsets 0,4,0,4,0,0,4,4,0,0,0,0,0 mod 8), one symbol `6`, then the 31-symbol `-` probe.
- Then 72 data frames, then a reinserted preamble of 72 symbols. Mini-probe 72 ("+", 31 symbols)
  plus those 72 symbols repeat the 103-symbol mode block exactly. Superframe = 72 x 287 + 72 = 20736 symbols.
- Mini-probe base ("+"): 8-PSK numbers 0,0,0,0,0,2,4,6,0,4,0,4,0,6,4,2,0,0,0,0,0,2,4,6,0,4,0,4,0,6,4
  (Frank-Heimiller 16 plus its first 15). "-" adds 4 mod 8.
- Mini-probe signs, numbered 0..72 (0 = last 31 symbols of a preamble, 72 = first 31 of the next):
  in each group g = 0..3 of 18: probes 18g+1..18g+7 are `-`, 18g+8 is `+`, 18g+9..18g+17 carry
  S0..S8, 18g+18 is `+`. S0..S2 = data-rate code, S3..S5 = interleaver code (`+` = 0, `-` = 1),
  S6..S8 = group code 001, 010, 011, 100 for groups 1..4.
- Rate code: 3200=001, 4800=010, 6400=011, 8000=100, 9600=101, 12800=110.
  Interleaver code: 1,3,9,18,36,72 frames = 001..110 (Ultra short .. Very long).
- D0,D1,D2 = dibits (rate bit i, interleaver bit i) through the QPSK map 00->0, 01->2, 11->4, 10->6
  (checked against every cell of Table 10).

## Data path
- Modulation: 3200 QPSK, 4800 8-PSK, 6400 16-QAM, 8000 32-QAM, 9600 and 12800 64-QAM.
- QPSK dibit map 00->0, 01->2, 11->4, 10->6 (8-PSK numbers). 8-PSK tribit map 000->1, 001->0,
  010->2, 011->3, 100->6, 101->7, 110->5, 111->4. QAM symbol number = the bit group, first bit MSB.
  QAM point tables are in `tables.cpp` (Tables 7, 8, 9).
- Bit order: the first bit fetched from the interleaver is the MSB of the symbol number.
- Scrambler: x^9 + x^4 + 1, register set to 00000001 at the start of every data frame (every
  256-symbol block), not applied to known symbols. Each symbol uses the rightmost 3 (PSK), 4, 5 or 6
  (QAM) register bits, then the register is shifted that many times. PSK: add mod 8 to the 8-PSK
  number (QPSK symbols are scrambled as 8-PSK). QAM: XOR with the symbol number.
  The register diagram (Fig. 24) was unreadable. **MEASURED on real air**: in the T8 3200VL
  recording (see "Real air" below) the last interleaver block is mostly zero fill, so it sends the
  scrambler values themselves; all 256 values of a frame match a Fibonacci register shifted right,
  feedback bit 0 XOR bit 4 into bit 8, register 000000001, the low 3 bits taken before each 3-step
  shift (`ScramForm::FiboRight`). The first values are 1 0 0 1 4 0 3 0 1 7 4 2. The Galois form
  read first matches in the low bit only. The receiver's variant 0 uses the measured form; the
  other two forms stay as variants 1 and 2 (`--variant auto` tries all 12 combinations).
- FEC: K=7 rate 1/2, full tail-biting per interleaver block (encoder preloaded with the first six
  bits of the block), punctured to rate 3/4 with mask 1 1 1 0 0 1 over (T1,T2) pairs.
  Generator polynomials were not in the extracted text; we use 110A's 133 octal (T1, sent first)
  and 171 octal (T2). **MEASURED on real air**: the octal values are read with the most
  significant bit on the current input, so T1 taps the inputs 0, 2, 3, 5 and 6 steps back and T2
  those 0, 1, 2, 3 and 6 steps back. With the measured scrambler, every block of both T8
  recordings re-encodes with no mismatch under these taps, mask 111001 and T1 first; every other
  mask and output order gives 1.6-2% mismatch. The first reading put the taps the other way round
  (the same code mirrored in time) and never decoded a real transmission. The text's worked
  puncture example disagrees with its own mask (it keeps T1 instead of T2 for the third bit); the
  air says the mask is right. `--variant auto` still tries both.
- Interleaver: one array of size N (Table 15); coded bit n is loaded at (n x increment) mod N
  (Table 16), fetched linearly from 0. Confirmed on real air: in the T8 3200VL zero-filled last
  block, 2290 of the 2294 one bits load from coded positions below 7% of the block (the message
  tail and EOM); the other 4 are the tail-biting wrap at the very end. Blocks are 1, 3, 9, 18, 36 or 72 frames and are aligned to
  the first data frame after each preamble. Worked example (3200 bit/s, 1 frame) checked in tests:
  0, 97, 194, 291, 388, 485, 70, 167.
- EOM: 0x4B65A5B2, leftmost bit first, appended after the last data bit; the rest of the interleaver
  block is zero-filled before coding.
- 12800 bit/s: uncoded 64-QAM, "1 frame" interleaver code meaning no interleaving. Only that
  combination is defined. **INFERRED**: EOM and zero-fill handled the same way as coded modes.

## Real air

Two kinds of real recording were checked (no payload content is recorded anywhere here):
- **T8**: the two 110B Appendix C WAVs of the groups.io DVdevelopment depository, 3200L and
  3200VL, at about 38 dB SNR (`tools/fetch_testdata.py` in greybeard-ale fetches them; they are
  not in any repo). They fixed the scrambler and FEC readings above. With them, 3200VL decodes
  clean with EOM, every block at raw BER 0. 3200L has a 48-symbol gap in the recording near 70.5 s
  (the mini-probes after it arrive 48 symbols early); the receiver finds the frame timing again
  after it (below, "Gaps in the recording") and decodes clean with EOM, every block at raw BER 0.

## Gaps in the recording

Not part of the waveform: a capture that loses samples moves every later probe by the samples lost,
and turns the carrier by 2 pi 1800 D for D seconds lost. When the probe after a frame is not at the
frame timing and neither is the next one, the receiver looks for it within +-140 symbols, settles
the move and the turn by sliding the channel fitted on a probe before the gap over the probe after
it, equalizes the frame at both timings, and puts the gap where the interleaver block re-encodes
best (the symbols on both sides are valid symbols at either timing, so only the code says where the
gap is). The symbols the gap took, and those whose equalizer span reaches across it, are erased; a
block with more than 5% erased is never clean. Moves within +-12 T/2 are left to the equalizer.
- **A net burst of 2026-11-25** (3200L, one interleaver block, 4.4 s), heard on two receivers at
  about 7 dB and 2-3 dB SNR in 3 kHz. It confirms the sync, mode block, probe signs and the
  scrambler's low bit (224 of 256 positions from the noisy symbols); it is too weak to decode
  clean (docs/RESULTS.md).

## Not specified by the waveform text
- How bytes map to the serial bit stream. We send and deliver bytes least-significant bit first
  (the usual synchronous serial convention); `--msb-first` flips it.

## Published performance (Table 17, BER 1e-4, average SNR in 3 kHz)
| bit/s | AWGN | Rician | Poor |
|---|---|---|---|
| 12800 | 27 | - | - |
| 9600 | 21 | 30 | 30 |
| 8000 | 19 | 25 | 26 |
| 6400 | 16 | 21 | 23 |
| 4800 | 13 | 17 | 20 |
| 3200 | 9 | 12 | 14 |
