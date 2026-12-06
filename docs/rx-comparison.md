# ALE receive code: comparison

What each tree in `sources/` does on receive, read from the code on 2026-11-21.
Nothing here has been built or run yet. Paths are under `sources/`.

## Short answer

- **Best base to build on: `forks/dl3hc__openALE`.** Complete, wired, runs on Linux,
  has a receive-only monitor, MIT. Its Golay table is GPL-derived (see Licences).
- **Best test oracle: `external/wave-owl__ale-core`.** A C99 port of the KiwiSDR decoder
  with 42 test vectors and a harness that runs the real Kiwi code beside it.
- **Test audio: `external/wireless-net__ale_modulator`** and openALE's transmitter.
- **Do not use `alex/PC-ALE` main for receive.** Its tone plan is wrong and its
  demodulator is not connected to its decoder.
- **No tree has real off-air recordings or any test with noise on real signals,**
  except ale-core's synthetic noise vectors. We have to record our own with the RSP2.

## The two families

There are two separate code families. They share only the Golay table.

**Family 1 — Charles Brain / LinuxALE (sliding 64-point DFT at 8 kHz)**

1. PC-ALE VX DSP (1996-97, DOS + ADSP-2181) — `alex/MARS_SOURCE_CODE_LIBRARY/01_MODEM_CORES/ALE_8FSK/PC_ALE_VX_DSP`
2. LinuxALE 0.0.2 (2001) — `alex/.../LinuxALE_GPL`, `external/wave-owl__linuxale` (identical), `external/DigitalHERMES__LinuxALE` (adds TCP server)
3. MARS-ALE 2019 (Windows MFC) — `alex/MARS_SOURCE_CODE_LIBRARY/02_APPLICATIONS/MARS_ALE`
4. gr-ale (2015, GNU Radio) — `external/gat3way__gr-ale`
5. KiwiSDR ALE_2G — `external/jks-prv__KiwiSDR-ALE_2G`
6. ale-core (2026, C99) — `external/wave-owl__ale-core`

**Family 2 — PC-ALE 2.0 (C++17 clean-room rewrite)**

1. PC-ALE 2.0 — `alex/PC-ALE` (receive broken, see below)
2. Rhizomatica develop — `forks/Rhizomatica__PC-ALE-develop` (new demodulator, receive works)
3. openALE — `forks/dl3hc__openALE` (reworks Rhizomatica's demodulator)

openALE's receive code is Rhizomatica's with changes, not a rewrite of PC-ALE main.
Its README says it forked PC-ALE 2.0; the code says it came by way of Rhizomatica develop.

## Receive path, tree by tree

| Tree | Tone detection | Timing | Freq offset | Parses | Runs headless on Linux | Tests |
|---|---|---|---|---|---|---|
| PC-ALE main | 64-pt DFT, **wrong tones** (125 Hz apart) | none | none | words only, wrong bit order | yes, but nothing to run | own-encoder loopback |
| Rhizomatica develop | Goertzel per tone, 64 samples | tries every 16 samples, locks to word grid | none (~±tens of Hz) | full: calls, AMD, LQA | yes, feed 8 kHz int16 | synthetic, no noise |
| openALE | same Goertzel | 16 samples searching, 4 locked, edge refinement, signal detector | none | full | **yes: ALSA, `ale_monitor`** | none on receive |
| LinuxALE | 64-pt sliding DFT | best of 64 offsets, lock never holds | ~±62 Hz | words only | yes, OSS or file | none |
| MARS-ALE 2019 | 64-pt sliding DFT | 64 parallel phase decoders, best vote wins | none | full | no (MFC, waveIn) | none |
| gr-ale | 64-pt sliding DFT | sums reset every 49 symbols | 17 guesses, 125 Hz apart | soundings, calls | needs GNU Radio 3.7 | none |
| KiwiSDR ALE_2G | as gr-ale | as gr-ale | as gr-ale, needs 2 guesses to agree | full: AMD, DTM, LQA | only inside Kiwi | 9 recordings listed, not in repo |
| ale-core | as Kiwi | as Kiwi (optional fixes) | as Kiwi | as Kiwi | yes, C99 + libm, WAV in | **42 synthetic vectors** + reference harness |

Not receivers: `alex/PC-ALE-PAL` (radio CAT drivers, a 48→8 kHz resampler),
`alex/hf-modem-rpi4/ale` (two headers, Pi bare-metal, wrong tones),
`external/HeroesLament__milwave-rs` (3G/4G-style ALE, not 2G),
`external/dB-SPL__ALELite` (Microsoft DLLs only), `alex/pcale-ui-concept` (UI mock-up).

## PC-ALE main: what was broken

On 2026-11-21 Alex-Pennington/PC-ALE `main` was fast-forwarded to Rhizomatica
develop (`3c1bb92`), so GitHub PC-ALE `main` now has the fixes. The copy in
`sources/alex/PC-ALE` is the old `main` (`913edbd`), described below.

- Tones 750-1625 Hz at 125 Hz spacing. The standard is 750-2500 Hz at 250 Hz.
- Golay table has 96 of 4096 entries filled; the rest are zero.
- Vote reads past its 49-entry array; no deinterleave; preamble read from the wrong bits.
- No symbol or word sync.
- Demodulator output never reaches the word parser.
- Tests pass because the encoder has the same faults.

Rhizomatica develop fixes all of these, by replacing the code, not patching it.

## Weaknesses every tree shares

- **Hard decisions only.** No soft information reaches the Golay decoder.
- **No real frequency correction.** At best, guesses 125 Hz apart. No drift tracking.
- **Single channel.** No scanning. For the RSP2 we split the IQ into channels ourselves.
- **No real-signal test corpus.**

## Known bugs worth remembering

- LinuxALE `main.c:75`: `readstat = read(...) > 0` precedence bug; short pipe reads inject old samples.
- DigitalHERMES `modem.c:362` (2021 change): likely defeats timing recovery.
- gr-ale `decode_ff_impl.cc:703`: writes half the WAV samples; `:956` consumes the wrong count.
- Rhizomatica/openALE: the lock releases only on low amplitude; constant SDR noise may hold it.
- ale-core's "bit-exact" is against a Kiwi build at `-O2`, not Kiwi's shipped `-Ofast`.

## Licences, if we copy code

- **GPL-3.0-or-later:** gr-ale, KiwiSDR ALE_2G, ale-core, ale_modulator. GPL-2.0-or-later: LinuxALE.
  Porting any of it makes greybeard-ale GPL-3.
- **MIT:** PC-ALE, PC-ALE-PAL, Rhizomatica, openALE. But the Golay table in Rhizomatica and
  openALE (`src/FEC/golay.cpp`) is taken from Brain's GPL code.
- **All rights reserved:** PC-ALE VX DSP (Brain; parts Johan Forrer), MARS-ALE 2019
  (Avila Electronics / N2CKH, licence-file checked). Read only.
- **MIT OR Apache-2.0:** milwave-rs (in `Cargo.toml`).
- Using GPL trees only as test oracles (run them, compare output) does not touch our licence.
