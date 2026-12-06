# Import record — third_party/m110-modem

Modem work happens here from now on; pennington_m110a_demod is frozen.

## Source

- **Repository:** https://github.com/Alex-Pennington/pennington_m110a_demod
- **Commit:** 9f73309 (origin/master)
- **Date:** 2026-11-28
- **Method:** `git archive` into this directory (no upstream history)

## Vendored third-party code

- **codec2:** https://github.com/drowe67/codec2 at 19571e0a2b42340597fd762803f6eb9d030ee4c5
  Licence: LGPL-2.1 (see extern/codec2/COPYING).
  Audio samples (wav/, raw/) and build outputs (build_win/) excluded.

## Excluded paths

### Charles Brain's work (brain_core)

Permission to look at it and test against it, not to use it in our modem or
include its source.

| Path | Reason |
|---|---|
| extern/brain_core | brain_core submodule (gitlink, all files) |
| .gitmodules | References brain_core (and codec2 submodule, now vendored as plain files) |
| src/dsp/multichannel_afc.h | "Based on Brain Core rxm110a.cpp"; nothing uses it |
| excluded_from_git/final review/PATCH_msdmt_decoder_D1D2.txt | Patch of MS-DMT namespace code |
| docs/CURRENT_UNDERSTANDING_MSDMT.md | Contains copied brain_core/MS-DMT source text |
| docs/QT_MSDMT_REFERENCE.md | Contains copied MS-DMT source text |

### Audio files

No audio recordings in the repository.

| Path | Reason |
|---|---|
| release/examples/melpe_test_audio/*.wav, *.raw, *.pcm | Audio samples |
| release/examples/melpe_test_audio/recordings/*.pcm | Audio recordings |
| release/examples/refrence_pcm/*.pcm | Reference PCM transmissions |
| test_metadata.iqr | IQ sample file |
| test_roundtrip.iqr | IQ sample file |
| extern/codec2/wav/ | Codec2 audio samples |
| extern/codec2/raw/ | Codec2 raw audio samples |
| extern/codec2/doc/lockdown_3s.wav | Codec2 doc audio |

### Built binaries and build outputs

| Path | Reason |
|---|---|
| release/bin/libcodec2.dll | Pre-built DLL |
| src/codec2_vocoder/build/ | CMake build output tree |
| src/melpe_dist/lib/win64/libmelpe_api.a | Pre-built archive |
| src/melpe_dist/lib/win64/libmelpe.a | Pre-built archive |
| extern/codec2/build_win/ | Codec2 Windows build outputs |
| extern/codec2/stm32/unittest/lib/ut_travis.enc | Binary test fixture |

## Tests that need excluded audio files

These tests stay in the tree but cannot run without the excluded reference PCM
files from release/examples/refrence_pcm/:

- test_preamble_countdown (CMakeLists.txt: takes ref dir as argv[1])
- test_mode_detect (CMakeLists.txt: takes ref dir as argv[1])
- test_decode_quality (CMakeLists.txt: takes ref dir as argv[1])
- The IQ receive tests (test/rx/synth_iq.py, rx_sweep.py: use ref dir for reference transmissions)

## Brain-related files kept

These files only call, wrap, or describe brain_core's API; they do not hold
brain_core or MS-DMT source text:

| Path | Deciding line |
|---|---|
| src/m110a/brain_preamble.h | Alex's white-room code (task instruction: keep exactly as is) |
| src/m110a/brain_decoder.h | Alex's white-room code (task instruction: keep exactly as is) |
| extern/brain_wrapper.h | `#include "brain_core/include/m188110a/Cm110s.h"` — wraps the API |
| server/brain_server_main.cpp | `#include "brain_tcp_server.h"` — calls brain_core through wrapper |
| server/brain_tcp_server.h | `#include "../extern/brain_wrapper.h"` — TCP server wrapping API |
| ARCHIVE/exhaustive_tests/test_gui/brain_client.h | TCP client connecting to brain_core server |
| ARCHIVE/exhaustive_tests/brain_exhaustive_test.cpp | `#include "extern/brain_wrapper.h"` — test suite using wrapper |
| ARCHIVE/exhaustive_tests/test_gui/html_tab_brain.h | UI tab describing brain_core testing |
| test/test_gui/brain_client.h | TCP client connecting to brain_core server |
| excluded_from_git/final review/CODE_REVIEW_SUMMARY.md | Describes D1/D2 bug findings, no source text |
| excluded_from_git/final review/mode_detector_FIXED.h | Alex's corrected mode_detector.h (MIL-STD-188-110A references) |
| excluded_from_git/final review/CRITICAL_PATCH_D1D2_FIX.md | Describes fix and embeds Alex's corrected code |

## Brain-related files excluded

| Path | Deciding line |
|---|---|
| extern/brain_core | brain_core submodule: permission to look at and test against, not to include |
| src/dsp/multichannel_afc.h | Line 1 comment: "Based on Brain Core rxm110a.cpp" |
| excluded_from_git/final review/PATCH_msdmt_decoder_D1D2.txt | "PATCH: msdmt_decoder.h D1/D2 Position Fix" — patch of MS-DMT namespace code |
| docs/CURRENT_UNDERSTANDING_MSDMT.md | "derived from reading the original, untouched source code" — quotes Cm110s functions and txm110a.cpp |
| docs/QT_MSDMT_REFERENCE.md | Quotes `m_rxModem = new Cm110s()` and other Qt MSDMT source text |

## Licence notices

- Modem (pennington_m110a_demod): GPL-3.0-or-later (see LICENSE)
- codec2: LGPL-2.1 (see extern/codec2/COPYING)
- All copyright headers in source files preserved as-is
