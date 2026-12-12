# MIL-STD-188-110D Appendix D transmitter (3 kHz) and the two-way interop set

`m110d_tx` makes one Appendix D single-tone transmission, every waveform WID 0-13 (75 to
16000 bit/s) with every interleaver it has at 3 kHz, and writes it to a WAV.
`test/110d/interop.py` runs the Appendix D interop set both ways in one command. The receiver
is `m110d_rx` (`docs/110d-appd.md`). The standard is `docs/standards/MIL-STD-188-110D.pdf`.

## Build and run

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --target m110d_tx m110d_rx -j

build/bin/m110d_tx --wid 3 --interleaver l --text "message" -o out.wav
build/bin/m110d_rx out.wav
```

| option | meaning |
|---|---|
| `--wid N` | Waveform ID 0..13 (Table D-XV) |
| `--interleaver us\|s\|m\|l` | ultra-short, short, medium, long (Table D-XVI); WID 0 has no ultra-short |
| `--superframes M` | preamble super-frames, 1..32 (default 3) |
| `--tlc N` | TLC blocks, 0..255 (default 4) |
| `--single-fixed` | single-symbol fixed subsection; needs `--superframes 1` |
| `--pn restart\|continuous` | preamble PN alignment (default restart; continuous is the STD-AMB-001 reading) |
| `--no-eom` | no end of message |
| `--text STR`, `--in FILE` | the message; stdin when neither is given |
| `--rate FS` | 8000 or a multiple of 2400 Hz (default 48000) |
| `--peak X` | peak level, fraction of full scale (default 0.5, -6 dBFS) |
| `--lead S`, `--tail S` | silence before and after the burst (default 0) |
| `-o OUT` | WAV file, or `-` for stdout |

The output is 16-bit PCM mono. Exit 0 when written, 2 when refused (a WID and interleaver
pair that 3 kHz does not define, a bad option).

## What is built

`src/m110d/appd_tx.h`, on the receiver's own tables (`appd_tables.h`, `appd_constellations.h`,
`appd_qam.h`, `appd_walsh.h`) and its `ConvCode`, `walsh_section` and `srrc_taps`, so the two
ends share one copy of every table:

| Section | What the transmitter does |
|---|---|
| D.5.2.1.2 | TLC: N blocks of 32 8PSK symbols, each the conjugate of Table D-XVIII |
| D.5.2.1.3, D.5.2.1.3.1, D.5.2.1.3.2 | M super-frames: fixed subsection (nine di-bits, or di-bit 3 with M = 1), down-count from M-1 with its parity, the WID field with its checksum (K=7) |
| D.5.2.1.1, Tables D-XIV, D-XVIII to D-XX | 4-ary Walsh chips scrambled mod 8 |
| D.5.2, D.5.2.2, Tables D-XI, D-XII, D-XXI | WID 1-13: a mini-probe ends the preamble, then U data symbols and a K-symbol mini-probe per frame; the cyclically shifted probe after the second to last data frame of every long-interleaver period |
| D.5.1.2, D.5.1.3, Tables D-III to D-X | transcoding and data scrambling (mod 8 add for PSK, XOR for QAM, generator reset each frame) |
| D.5.1.2.3.1, D.5.1.4 | WID 0: Walsh di-bit symbols, the alternate set on the last di-bit of each block, the trinomial scrambler reset each block |
| D.5.3.2, Tables D-XLIX, D-L | full-tail-biting K=7 rate-1/2 code, repetition and puncturing |
| D.5.3.3, Tables D-XXXVII, D-LI | block interleaver: punctured bit n loaded at (n x increment) mod size, fetched in order |
| D.5.4.3 | EOM 4B65A5B2 after the last bit (or none), zero fill to the block |
| D.5.4.4 | the transmission ends with the final data frame and its mini-probe |
| D.5.1.5 | SRRC, 35% roll-off, on the 1800 Hz sub-carrier |

Not built: K=9 coding (the receiver does not decode it either), the optional EOT marker
(D.5.4.4), and the bandwidths above 3 kHz.

## Readings where the standard is silent

| Question | Reading | How it was checked |
|---|---|---|
| Which 32 of the 256 Table D-XVIII entries make a TLC block (D.5.2.1.2) | Conjugate the PN chips, restarting each block by default and advancing across blocks in continuous mode | Correlation 1.0000 for file 07 with restart. All 128 TLC chips match the continuous reading in files 56 and 57. |
| Scrambler iterations per BPSK and QPSK symbol (D.5.1.3 gives 8PSK and QAM only) | 3, as for 8PSK: three output bits are used for every PSK waveform (Figure D-6) | the receiver's measured reading; every match below |
| PN alignment in the preamble (the set's STD-AMB-001) | Restart at chip 0 for each Walsh symbol by default; `--pn continuous` runs the index across the subsection and wraps it at 256 | Restart: matches 58 files. Continuous: files 56 and 57 match at 0.9896 and 0.9906. The other transmitter's ninth fixed symbol (chips 256-287) follows no offset of the table (`docs/110d-appd.md`, Open questions) |
| Where the long-interleaver period of the boundary probe starts | At the first data frame (D.5.3.1): the shifted probe follows data frame f where f mod L = L - 2, L = frames per long block | `boundary_probe_after_frames=254` on file 07 for both transmitters |
| Order of the coded bits | T1 then T2 for each pair; the puncture column advances per pair over the repeated stream; pair j has input bit (j + 6) mod N as its newest bit | the receiver's reading; every match below |
| Level, lead and tail | Not in the standard. Peak -6 dBFS, no silence by default. The interop run adds the set's 2 s lead and 1 s tail when it remakes a recording | |
| 8000 Hz output | Not a multiple of 2400 Hz: made at 48 kHz and decimated by 6 (Blackman windowed sinc, 241 taps, cut-off 3600 Hz) | the tx part at 8000 Hz below |

The defaults M = 3 and N = 4 are the set's. The standard makes both configurable.

## The two-way interop run

One command, exit 0 when every part that runs passes, 1 when one fails, 2 on bad input:

```sh
python3 -I test/110d/interop.py --tx build/bin/m110d_tx --rx build/bin/m110d_rx \
    --set <test-set dir> --work <scratch> [--jobs N]
```

- **tx.** Our transmitter makes each of the set's 60 cases and our receiver decodes it: every
  WID with every interleaver (55), and the five variants (PN continuous on WID 3 and 13, the
  single-symbol fixed preamble, the long preamble with 8 super-frames and 8 TLC blocks, no
  EOM). Each case carries its own self-identifying message of about 100 characters, made by
  the script. Pass: the WID and interleaver as sent, the EOM as sent, and the decoded text
  equal to the message (no-EOM: the message, then zero bytes only). At 48000 and 8000 Hz.
- **set.** The set's 60 recordings (another transmitter) through our receiver, checked
  against the set's README.md as `test/110d/score.py` checks them.
- **match.** For each recording, our transmitter remakes the same case with the message the
  receiver decoded from it, and the normalised correlation of the two waveforms at the best
  lag must reach 0.98 (`--match-min`). This checks each reading of the standard above
  against the other transmitter sample by sample.

The test set is not in the repository (`docs/110d-appd.md`, "Rebuild and rerun"). The script
reads it where it is and writes only under `<scratch>/interop.<pid>`, deleted at the end
unless `--keep`. Without `--set` the set and match parts are reported as not run.

### Measured

On a DigitalOcean droplet (8 vCPU, Ubuntu 24.04), `--jobs 8`, 42 s, exit 0:

| Part | Result |
|---|---|
| tx at 48000 Hz | 60/60 |
| tx at 8000 Hz | 60/60 |
| set | 60/60 |
| match | 60/60; correlation min 0.9896 (file 56), median 1.0000, max 1.0000; the lowest three are 56, 57 (STD-AMB-001) and 03 (0.9997) |

### The quick subset (ctest)

`appd_interop_quick` runs the tx part on the SHORT interleaver of every WID 0-13 and the five
variants (19 cases) at 48000 Hz, in about 4 s:

```sh
ctest --test-dir build -R appd_interop_quick --output-on-failure
```

It lives in the modem's ctest, labelled `fast`, because it needs the two programs built and
nothing else: no recordings, no station, no numpy. greybeard-ale's T0 builds no C++, so the
subset cannot run there without making T0 build the modem.
