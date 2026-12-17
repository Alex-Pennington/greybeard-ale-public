# openALE receive path (vendored)

The 2G ALE demodulator, word-grid tracker, FEC and word parser from
dl3hc/openALE, commit `1f0fb89a4b3c9cd6b6cbb0a41e7ae8f817377b48` (MIT, `LICENSE`).
Copied from `sources/forks/dl3hc__openALE`; only the files the receive path needs to
compile.

The Golay table in `src/FEC/golay.cpp` comes from Charles Brain's LinuxALE (GPL).
greybeard-ale is GPL-3.0-or-later, so that is covered here.

When a file here is changed, say so in its header and in this list.

Changed files (each change marked `greybeard-ale:` in the code):

- `include/Modem/ale2g_modem.h`, `src/Modem/ale2g_modem.cpp`,
  `include/Modem/word_grid_tracker.h`, `src/Modem/word_grid_tracker.cpp` — ported
  dl3hc/openALE develop `45a5c61` (main `e11225b`, #251). Absolute sample positions
  are 64-bit so the ring and detector keep working across 2^32 samples. Construction,
  reset and applied hops share `arm_stage1_()`, preserving the constructor fix
  (#172, #179). Kept the local refinement, cold-lock, weak-lock takeover, AQC and
  soft decoding changes. The receiver still gets the low 32 bits of the window
  end in `audio_end_sample`. Stage1-6, Stage1-7 and AC-SYNC-002-002 are adapted in
  `tests/ale_stage1_test.cpp`.
- `src/Modem/word_grid_tracker.cpp`, `include/Modem/word_grid_tracker.h` — the
  word-boundary refinement window stays open up to three symbols (was one) until a
  candidate decodes with no Golay corrections, then closes one symbol after it.
  Candidates are ranked by Golay corrections, then unanimous votes, then energy (was
  energy only). Fixes a first word lost to a lock two symbols early.
- Same files — DATA, REP and CMD words may cold-lock the grid when they decode with no
  Golay corrections and at least 46 of 48 unanimous votes (upstream: address words
  only). A scanning receiver joining mid-call then decodes from its first clean word:
  joined-late vectors 67/67 (was 46/67), 0 false; 20 min of noise: 0 false.
- Same files — a grid cold-locked by an address word that needed Golay corrections is
  taken over by a clean decode (no corrections, at least 46 of 48 unanimous votes) that
  lands inside its min-spacing window. After a silence gap, a window straddling the gap
  noise and the start of the next transmission could cold-lock as a corrected TIS word
  5.5 symbols early and gate out the true first word (`tests/replay_lost_word.py`, 2 of 8
  cases lost a word; now 8/8). Vectors 465/475, 0 false; joined-late 67/67, 0 false.
- `src/Modem/ale2g_modem.cpp` — the `Demodulator` constructor sets `last_triple_pos_` as
  `reset()` does. The original snapshot left it uninitialised, so a demodulator used without `reset()`
  (ale-scan builds one per visit) fired stage 1 on noise: 134 of 360 real-noise visits held,
  1 after. Reported upstream as dl3hc/openALE#11.
- `src/Codec/ale_decoder.cpp`, `include/Codec/ale_decoder.h`, `src/Modem/ale2g_modem.cpp`,
  `include/Modem/ale2g_modem.h` — optional soft combining (`ALEDecoder::set_soft_combining`,
  `ale-rx --soft`, off by default): the three copies of each bit are combined by summed
  max-log likelihood from the 8 tone powers instead of the 2/3 vote; unanimous votes are
  still counted on hard symbols. Synthetic sweep (480 words a point, tests/snr_sweep.py):
  -6 dB 96.0 -> 97.9 %, -7 dB 69.0 -> 72.5 %, false 3 -> 0; 30 min noise: 0 false either way.
- `src/Codec/ale_decoder.cpp`, `include/Codec/ale_decoder.h`, `src/Modem/ale2g_modem.cpp`,
  `src/Modem/word_grid_tracker.cpp`, `include/Modem/word_grid_tracker.h` — with soft
  combining on, each Golay half is decoded by soft decision (Chase: the 6 least reliable
  bits flipped in all 64 combinations, each table-decoded, nearest codeword in soft
  distance kept), and a soft quality gate replaces both Golay's detected-error flag and
  the unanimous-vote threshold: on both halves the chosen codeword's soft distance is at
  most 4 % of the half's total |likelihood| and the runner-up is at least 4 noise units
  further, and in each of the three bit-copy regions of the word (symbols 0-16, 16-32,
  32-48) the re-encoded word's tones hold at least 0.75 of the power of the strongest
  tone in the same symbols (`SoftQuality::capture`). `fec` is the number of hard bits the
  chosen codewords changed. Gate measured with `tests/soft_gate_stats.cpp` and
  `tests/soft_gate_analyse.py`. Soft off: unchanged.
  The capture term replaced a whole-word term (re-encoded tones at least 3.0 times the
  mean of the other seven), which grows with signal strength: at -2 and -4 dB a window
  half on noise and half on a strong word let one strong copy of each bit outvote two
  noise copies and passed it, giving false words. Capture is a ratio of powers in the
  same symbols, at most 1 at every SNR, and a noise region fails it on its own. Over
  sweep candidates (-2 to -9 dB) true words' best capture was 0.99 to 1.00 median at
  -2 dB and 0.86 at -9 dB; false candidates passing the other two terms reached 0.89.
  0.70 left false words at -2 and -4 dB (one noise window at 0.707); 0.80 lost more
  words at -9 dB than 0.75.
