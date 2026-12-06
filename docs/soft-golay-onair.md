# Soft Golay on real on-air captures

The question: does `ale-rx --soft --max-fec 12` add false words on real off-air audio,
which the synthetic sets of issue #3 could not show? It is measured here against the default
hard decoder on every capture the engine host has archived.

## Result

- 54 on-air captures. 25 hold at least one word, and 29 hold none in either mode.
- Hard decoding finds 549 words. Soft finds 617.
- 77 words appear only in soft: 65 are real, 7 are false and 5 are malformed.
- 9 words appear only in hard. Soft replaced 5 of them with the malformed word and dropped 3
  outright. The ninth is hard's own malformed word, where soft decoded the real word.
- Net: soft gains 65 real words, loses 8 real words, and adds 12 words that are not real
  (7 false, 5 malformed).

The false and malformed words are what stands between soft and deploy. Synthetic sets show 0
false words at max-fec 12 (the suite rows below). Real audio shows 7 false words in 54
captures, all of them with 6 to 12 Golay corrections.

## Method

- `ale-rx` built from this branch (`cmake -S . -B build -DCMAKE_BUILD_TYPE=Release`).
- Captures: every WAV in the uror archive of the engine host's captures (`greybeard-ale/` on
  the share, in the `greybeard-ale/<host>/captures/` layout the retired archiver wrote), copied into `local/`. Three further
  WAVs in that folder are decoded MELPe speech written beside one capture, not radio audio.
  They decode to 0 words in both modes and are left out of the counts. The repo holds no
  other real on-air recordings: `tools/fetch_testdata.py` fetches only modem and 3G sets.
- `tools/soft_onair.py` runs each capture through `ale-rx` (hard, default `--max-fec 3`) and
  `ale-rx --soft --max-fec 12`. A soft word matches a hard word when both carry the same
  24-bit word within 0.2 s.
- `tools/soft_onair_judge.py` judges every soft-only word against the engine's own LQA
  database for the same period, which is the engine's live hard decoding of the same channels.

## Criterion for a real word

A soft-only word counts as real when ale-rx gives it a valid type and one of these holds:

| | evidence | words |
|---|---|---:|
| E | the engine's live log holds the same 24-bit word on the same channel within 0.1 s | 0 |
| G | the same 24-bit word is decoded hard in the same capture, and the soft word lies on that word's 392 ms grid (within 30 ms, within 10 s) | 48 |
| A | the same 24-bit word is decoded hard elsewhere (another capture, or the engine log), and the soft word lies on the 392 ms grid of a hard word in its own capture | 14 |
| H | the word is in a run of two or more soft-only words on one 392 ms grid of their own, and every address word in the run carries an address decoded hard in the same capture (a called station answering on its own timing) | 3 |

Any soft-only word that meets none of these is suspect. A word typed UNKNOWN is never real.
E finds none, as expected: the engine decodes hard, so a word the engine heard is almost
never soft-only.

Calibration of the timing checks: 440 of the first 448 hard words matched in the engine log
lie within 0.05 s. The other 8 lie a whole number of word periods away, because a repeated
word was matched to its neighbour.

The three H words are one exchange in capture 44. Hard decoding hears a call and the
caller's acknowledgement. Soft also decodes the called station's response between them (TO
the caller, an LQA command, TIS the called station), on the responder's own timing.

## Suspect words (12)

**7 false.** All of them are off the grid of every hard word in their capture.

| | count |
|---|---:|
| capture 13 (no hard word in it): six words of mixed types, at 6 to 12 corrections, 8 to 15 votes and SINAD 0.4 to 0.6 dB; no two lie on a common word grid, and none of the addresses appears anywhere in the hard decodes or the engine log | 6 |
| capture 16: one isolated address word, 7 corrections, 15 votes, 25 s after the last hard word in the capture | 1 |

**5 malformed.** All five are the same word: `e00000`, typed UNKNOWN, with three NUL
characters, decoded at 0 corrections and 34 to 41 votes. Each sits in a slot where hard
decoding has a real word at 0 to 3 corrections (captures 4, 15, 17 and twice in 18). The
gate passes it because it is a valid Golay codeword with full agreement.

This is not a soft-only defect. Hard decoding emits `e00000` once in capture 44, in a slot
where soft has the real word, and the engine's live hard log holds 5 of them over the same
period.

## Where the counts point

- Real soft-only words carry 0 to 6 corrections; the 7 false words carry 6 to 12. A soft
  max-fec of 5 would remove all 7 false words on this set and lose 1 real word. The sample is
  small (7 false words), so this is a pointer, not a measured threshold.
- `e00000` passes the gate in both modes. A rule that drops it, or every UNKNOWN word, would
  remove all 5 malformed words. Soft would still lose the real word in those slots.

## Per capture

| capture | hard | soft | soft only | hard only |
|---:|---:|---:|---:|---:|
| 1 | 46 | 46 | 0 | 0 |
| 2 | 39 | 39 | 0 | 0 |
| 3 | 9 | 25 | 16 | 0 |
| 4 | 5 | 11 | 7 | 1 |
| 5 | 35 | 35 | 0 | 0 |
| 6 | 19 | 19 | 0 | 0 |
| 7 | 7 | 15 | 8 | 0 |
| 8 | 23 | 23 | 0 | 0 |
| 9 | 19 | 22 | 3 | 0 |
| 10 | 21 | 21 | 0 | 0 |
| 11 | 22 | 24 | 2 | 0 |
| 12 | 45 | 45 | 0 | 0 |
| 13 | 0 | 6 | 6 | 0 |
| 14 | 23 | 26 | 3 | 0 |
| 15 | 25 | 25 | 3 | 3 |
| 16 | 41 | 44 | 3 | 0 |
| 17 | 26 | 26 | 2 | 2 |
| 18 | 13 | 20 | 9 | 2 |
| 19 | 30 | 38 | 8 | 0 |
| 20 | 0 | 0 | 0 | 0 |
| 21 | 0 | 0 | 0 | 0 |
| 22 | 0 | 0 | 0 | 0 |
| 23 | 0 | 0 | 0 | 0 |
| 24 | 0 | 0 | 0 | 0 |
| 25 | 0 | 0 | 0 | 0 |
| 26 | 0 | 0 | 0 | 0 |
| 27 | 0 | 0 | 0 | 0 |
| 28 | 3 | 3 | 0 | 0 |
| 29 | 0 | 0 | 0 | 0 |
| 30 | 0 | 0 | 0 | 0 |
| 31 | 0 | 0 | 0 | 0 |
| 32 | 0 | 0 | 0 | 0 |
| 33 | 0 | 0 | 0 | 0 |
| 34 | 0 | 0 | 0 | 0 |
| 35 | 0 | 0 | 0 | 0 |
| 36 | 0 | 0 | 0 | 0 |
| 37 | 0 | 0 | 0 | 0 |
| 38 | 0 | 0 | 0 | 0 |
| 39 | 0 | 0 | 0 | 0 |
| 40 | 0 | 0 | 0 | 0 |
| 41 | 0 | 0 | 0 | 0 |
| 42 | 0 | 0 | 0 | 0 |
| 43 | 24 | 24 | 0 | 0 |
| 44 | 24 | 28 | 5 | 1 |
| 45 | 0 | 0 | 0 | 0 |
| 46 | 28 | 28 | 0 | 0 |
| 47 | 19 | 21 | 2 | 0 |
| 48 | 3 | 3 | 0 | 0 |
| 49 | 0 | 0 | 0 | 0 |
| 50 | 0 | 0 | 0 | 0 |
| 51 | 0 | 0 | 0 | 0 |
| 52 | 0 | 0 | 0 | 0 |
| 53 | 0 | 0 | 0 | 0 |
| 54 | 0 | 0 | 0 | 0 |
| **total** | **549** | **617** | **77** | **9** |

## Suite with soft on

`tests/run_all.py --only "T1 ALE vectors,T3 30 min of noise"`, run with this branch's build
(run_all.sh was not used, because it adds a worktree to the modem repo):

| row | hard | soft (max-fec 12) |
|---|---:|---:|
| T1 ALE vectors: words found | 465/475 | 475/475 |
| T1 ALE vectors: false words | 0/475 | 0/475 |
| T3 30 min of noise: false words | 0 | 0 |

The hard rows equal the baseline. The soft rows have no baseline entry.

## Reproduce

```
python3 -I tools/soft_onair.py --rx build/ale-rx --max-fec 12 --detail local/<dir>/detail.jsonl <capture WAVs>
python3 -I tools/soft_onair_judge.py --detail local/<dir>/detail.jsonl --lqa <engine lqa.sqlite> --service S
```

`--service S` (Network management) names the service whose LQA words are read; `--world` is read
as it for one release. It has no default: a service is named only in its table. A database
from before services, or a row with no service, is read by no service (`tools/lqa_db.py`), so
it gives no engine words until `lqa_db.py --migrate-service` has tagged it.

`soft_onair.py` numbers captures in the order given. The numbers above drop the three speech
files, so its capture 41 and later appear here 3 lower. `--detail` and the judge's `--list`
output carry decoded addresses and capture file names: keep them under `local/`.

## The malformed word e00000, fixed

**Cause.** `e00000` is not a decoded word. On a grid-locked channel the tracker reports every
on-grid window that failed Golay, the soft gate or the character set
(`WordGridTracker::try_emit_uncorrectable_`), with `valid` false. A window that failed FEC
never reaches `WordParser`, so it keeps the `ALEWord` defaults: type UNKNOWN (0xFF), payload 0,
three NUL characters, 0 corrections, and the window's real vote count. `word24()` masks the
type to 3 bits and prints 7 followed by a zero payload: `e00000`. `AleReceiver` checked only
the correction count, so the report took the slot as a word.

**Why soft lost the real word.** In all 5 soft slots, hard decoding of the same window reaches the
real word at 0 or 3 corrections. Soft decoding sends that window to the soft quality gate
instead, the gate fails it, and only the failure report is left.

**Fix.**
- `AleReceiver::add` drops any word with `valid` false. The report still counts as traffic
  for the scanner's dwell.
- In soft mode, a window the soft gate fails is decoded as hard decoding does: the 2/3-majority word,
  Golay in the tracker's mode, at most 3 corrections. The tracker's unanimous-vote threshold
  applies to that word again (`SoftQuality::hard`). The soft gate now never vetoes a word
  the hard decoder takes.

**Before and after**, same 54 captures, same tools and judge:

| | before | after |
|---|---:|---:|
| hard words | 549 | 548 |
| soft words | 617 | 620 |
| `e00000` in hard | 1 | 0 |
| `e00000` in soft | 5 | 0 |
| soft only | 77 | 72 |
| hard only | 9 | 0 |
| soft-only real (E/G/A/H) | 65 | 65 |
| soft-only false (off grid) | 7 | 7 |
| soft-only malformed (UNKNOWN) | 5 | 0 |
| slots where the modes disagree | 6 | 0 |

Hard loses only its `e00000`. Soft gains the 8 real words it used to miss: 5 that were
`e00000` and 3 that were dropped outright. Every word hard decodes is now also decoded soft.
The 7 false words are the ones listed under *Suspect words* and are unchanged.

Suite (`tests/run_all.py --only "T1 ALE vectors,T2,T3 30 min of noise"`): 8 rows, 0 worse.

| row | hard | soft (max-fec 12) |
|---|---:|---:|
| T1 ALE vectors: words found | 465/475 | 475/475 |
| T1 ALE vectors: false words | 0/475 | 0/475 |
| T2 joined late (`score_join.py`) | 67/67, 0 false | 67/67, 0 false |
| T3 30 min of noise: false words | 0 | 0 |

`tests/soft_gate_stats.cpp` opens the gate fully and prints every candidate `decode` accepts.
It now also prints a window where Chase finds no codeword but the hard decode does, with
the soft features of the failed Chase search.
