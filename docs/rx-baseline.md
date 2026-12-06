# Receive baseline

`ale-rx` against ale-core's 42 test vectors, with ale-core's own decoder (the
KiwiSDR ALE_2G port) beside it.

```
cmake -S . -B build && cmake --build build
python3 tests/score_vectors.py build/ale-rx sources/external/wave-owl__ale-core/vectors [path/to/ale_dump]
```

- **found** — transmitted words decoded, in order.
- **false** — decoded words that were never sent.
- ale-core is scored on its raw word trace, before its call state machine filters it,
  so its false count is high by design. Compare the found column.

| receiver | found (of 475) | false |
|---|---|---|
| **ale-rx, + first-word lock fix** (current) | **465 (97.9%)** | **0** |
| ale-rx, offset search + max-fec 3 | 461 (97.1%) | 0 |
| ale-rx, offset search, no fec limit | 461 (97.1%) | 4 |
| ale-rx, openALE demodulator alone (first version) | 386 (81.3%) | 7 |
| ale-core (Kiwi) | 393 (82.7%) | 120 (unfiltered) |

Also: 10 minutes of white noise (raw, σ = 3000) gives **0 false words**.

## How it works now

- **Offset search.** Nine copies of openALE's demodulator run side by side. Each sees
  the audio shifted by one of 0, ±125, ±250, ±375, ±500 Hz (Hilbert SSB shift,
  `src/freq_shift.h`). One demodulator alone copes with about ±60 Hz, so the nine
  together cover about ±560 Hz.
- **Merge.** Words from all nine that land within half a word of each other are the
  same slot. The best is kept: Golay-correctable first, then most unanimous votes,
  then fewest corrections, then smallest offset. The kept word's `offset_hz` is printed.
- **max-fec 3.** A word needing more than 3 Golay corrections (both halves together)
  is dropped. On the vectors this removed every false word and lost none.
  It was tuned on these 42 synthetic vectors; check it again on real recordings.

- **First-word lock fix.** A window two symbols early could pass Golay with
  4 corrections and win, so the real first word was lost. The tracker now keeps
  looking for up to three symbols until it finds a word with no corrections, and ranks
  candidates by corrections and votes before energy (`third_party/openALE/README.md`).

## What is still missed (10 words)

| vector | sent | found | why |
|---|---|---|---|
| *_snrm7 (three vectors) | 48 | 41 | −7 dB in 3 kHz |
| mix08, mix09 | 12 | 9 | −6.8 and −7.5 dB |

## Word timing

`score_vectors.py` also prints **jitter**: how far a word lands from the grid set by
the word before it. A shifted window can decode the same word a whole symbol or two
off, so the reported time can slip by 8 or 16 ms.

- Clean and +10/0 dB vectors: **0** (the first version slipped 8 ms on most clean ones).
- −4 to −7.5 dB vectors: up to **16 ms**.

WWV time is accurate to well under that, so word timing has to be fixed before word
timestamps are worth more than ±16 ms. Preferring the existing grid was tried and made
it worse at the start of each new transmission.

## Cost

One branch runs about 26× real time on one saga core; nine branches about 2.8×.
Enough for one channel. Scanning several channels will need threads or a shared
tone bank instead of nine full demodulators.

## Next

1. Word timing to the sample, not ±2 symbols.
2. Soft decisions into Golay, for the −7 dB losses.
3. RSP2 input through phoenix-wwv's chain, with WWV time on every word.
4. Real recordings, then re-check max-fec.
