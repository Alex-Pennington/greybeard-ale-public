# gale-voice: Codec2 voice as a 110A payload (M7, Codec2)

`tools/gale_voice.py` turns speech into Codec2 bits for a 110A message, and Codec2 bits back
into speech. It is M7's Codec2 part (`docs/terminal-plan.md` section 7, and Q4: "Codec2 for our
tests"). Codec2 is our own test coder, between our own units. It is not MELPe and has no
interop: nothing else on the air decodes it. No MELPe coder is shipped (section 6).

gale-voice runs Codec2's command-line coders `c2enc` and `c2dec` and gale-tx. It keys no radio
and opens no audio device. gale-term's Voice view (`docs/gale-term.md`, Voice) calls it. The
WAV it queues can be keyed, like any queued WAV, by Send's `k` into the dummy load (stage 6a,
`docs/m8-dummy-load.md`).

## Command

```
gale-voice encode SPEECH.wav VOICE.c2        speech -> Codec2 1200 bits
gale-voice decode VOICE.c2 SPEECH.wav        Codec2 bits -> 8 kHz speech
gale-voice info VOICE.c2                     one JSON line: mode, frames, seconds
gale-voice send --in SPEECH.wav --mode MODE --payload BASE.bin --out BASE.wav [--gale-tx PATH]
                [--level-dbfs D]
```

- `SPEECH.wav` in: 16-bit PCM, mono or stereo (mixed to mono), at most 120 s. A rate other
  than 8000 Hz is resampled (numpy and scipy).
- `decode` out: 8000 Hz mono 16-bit PCM WAV.
- `send`: encodes to `BASE.bin`, then runs `gale-tx --waveform 110a --mode MODE --in BASE.bin
  --out BASE.wav`, with `--level-dbfs D` added when given (without it, gale-tx's own default
  level). It prints gale-tx's JSON line with a `codec2` entry added. MODE is `1200S`,
  `1200L` or `2400S`. gale-term's Voice view passes `--level-dbfs -10` (`docs/gale-term.md`,
  Send).
- Exit 0 on success. Exit 2 for a refused request: bad input, a mode not offered, a file that
  is not Codec2, or a payload gale-tx refuses. Exit 1 when `c2enc`, `c2dec` or gale-tx is
  missing or fails. On a non-zero exit nothing is left at the output paths.

For the Stage 7 bench profile, use `--codec2-mode 700C` with `encode` or
`send`. The latter carries its frames on the 1200S data mode. The existing
Codec2 header identifies 700C and the decoder uses the mode in that header.
The CLI defaults to Codec2 1200. At 700C the file stores each 28-bit frame
in four bytes. A three-second synthetic clip produced 307 bytes including
the seven-byte header, and the 1200S burst lasted 3.53 seconds. The
whole-clip profile includes modem overhead in addition to codec frame data.

## The payload

The 110A payload is a Codec2 file, as `c2enc` writes one for an output name ending in `.c2`:

| bytes | what |
|---|---|
| 0-2 | magic `C0 DE C2` |
| 3, 4 | Codec2 version, major and minor (`1`, `2` from Ubuntu's 1.2.0) |
| 5 | mode: `5` is Codec2 1200 (`codec2.h`, `CODEC2_MODE_1200`) |
| 6 | flags, `0` |
| 7- | the frames, each packed into whole bytes |

The header lets the receiving end tell voice from text or other data, and decode it in its
own mode. That costs 7 bytes per message. It is an engineering choice: the bits go out as
`c2enc` writes them, and `c2dec` reads them back without a mode argument.

**Mode: Codec2 1200 over 110A 1200 bps.** Codec2 1200 is 48 bits per 40 ms frame. That is
6 bytes and exactly 1200 bit/s, the user rate of 110A 1200S and 1200L. So a message takes
about as long on the air as the speech it carries, plus the preamble and the interleaver. 1200
bps is the most robust 110A rate that carries Codec2 1200 in real time. 1200L adds the long
interleaver's fade protection. 2400S sends the same bits in about half the air time, at less
margin. The other Codec2 modes are 3200, 2400, 1600, 1400, 1300 and 700C. The faster modes would need 110A 2400 or
4800 bps to keep pace. 700C sounds poorer and would leave 1200 bps half used.

**The EOM pattern.** gale-tx refuses a payload that holds the 110A EOM bit pattern at any bit
offset (`docs/gale-tx.md`, Not supported), and so does gale-voice send (exit 2). Codec2 bits
are not shaped to avoid it. Inference: at random, a 32-bit pattern in 72,000 bits a minute
comes up about once in 60,000 minutes of speech (2^32 / 72,000). Not measured.

## Where Codec2 comes from

Ubuntu noble's own packages, version `1.2.0-2build1`, from `noble/universe`: `codec2` (the
`c2enc` and `c2dec` programs) and `libcodec2-1.2` (the library). The licence is LGPL-2.1, by
David Rowe (`/usr/share/doc/libcodec2-1.2/copyright`). They are used as separate programs, not
linked. The modem repo's `src/codec2_vocoder` is not used: it is not built, and its
`extern/codec2` submodule is empty (pennington_m110a_demod `docs/harris-melpe.md:244`).

They are not installed on munin. The tests here ran from those three `.deb` files (with
`libcodec2-dev`), fetched with `apt-get download`, checked against the SHA256 in apt's index,
and unpacked with `dpkg-deb -x` under the worktree's `.tmp/`. Nothing was installed and no
root was needed.

How it ships:
- `scripts/install_gale_term.sh` unpacks the same two packages the same way, on munin. It
  checks them against the SHA256 pinned in the script and installs `c2enc`, `c2dec`,
  `libcodec2.so.1.2` and the two copyright files to HOST's
  `~/.local/lib/greybeard-ale/codec2-1.2.0-2build1/`. tty1's drop-in sets
  `GALE_CODEC2_ROOT` to that directory (`docs/gale-term.md`, On a unit's console).
- The factory image carries Ubuntu's `codec2` package (`image/mkosi.conf`), in the public and
  the private image alike, so `c2enc` and `c2dec` are on `PATH`.

gale-voice looks for the coders in this order:
1. `GALE_C2ENC`, `GALE_C2DEC`;
2. `GALE_CODEC2_ROOT/usr/bin`, a root the packages were unpacked into. Its
   `usr/lib/x86_64-linux-gnu` then goes on `LD_LIBRARY_PATH` for the coders;
3. `c2enc` and `c2dec` on `PATH`, which `apt install codec2` gives.

## Proof

`tests/voice_chain_test.py` is the M7 Codec2 exit test as a replay of the whole chain on one
host. There is no radio and no second unit:

```
speech WAV -> gale-voice encode -> sent bits -> gale-voice send -> gale-tx -> 110A WAV
-> as a capture -> tools/modem_verdict.py (m110a_rx) -> received bits -> gale-voice decode
```

For 1200S, 1200L and 2400S, clean and at 10 dB SNR in 3 kHz, it checks three things. The
verdict must be `success=1 eom=1` in the mode sent. The received bits are compared with the
sent bits. The received speech is compared with a direct decode of the sent bits. It also
checks gale-voice against `c2enc` and `c2dec` run by hand: same bits, same samples.

```
python3 -I tests/voice_chain_test.py --rx M110A_RX --tx-file M110A_TX_FILE [--work DIR]
```

**Measured on munin, 2026-11-23:**
- Codec2 from Ubuntu's `1.2.0-2build1` debs.
- `m110a_tx_file` and `m110a_rx` built from a clone of pennington_m110a_demod at `8839b43`.
- 20 s of speech is 500 frames, 3,007 bytes.
- In all 6 cases: 0 bit errors of 24,056, and the received speech is identical to the direct
  decode, 160,000 samples, max |diff| 0. The 1200S verdicts read 17.8 dB clean and 10.4 dB at
  10 dB.
- Exit 0, 24 of 24 checks.

**The speech sample** is synthetic. `tests/make_speech_wav.py` (this repository,
GPL-3.0-or-later) makes voiced syllables from a glottal pulse train through three formants.
No recording of a person is used, so the sample carries no licence beyond the repository's.

**Not measured:**
- Two units, over the air, or through a radio.
- How the decoded speech sounds to a listener. Listening to the first decodes needs hands
  (`docs/terminal-plan.md` section 7).
- Fading or multipath channels: white noise only.
- Codec2 on the HP's image: the image does not carry the `codec2` package.

`tests/test_gale_voice.py` covers gale-voice and the Voice view with stand-in coders.
`VoiceLoopback` runs the same chain from the screen with the real coders: it sends a WAV
from the Voice view, receives it, plays it from the view, and compares the decoded speech
with a direct decode.

## References

[1] D. Rowe, *codec2*, v1.2.0, LGPL-2.1, https://github.com/drowe67/codec2; packaged as Ubuntu
`codec2` and `libcodec2-1.2` 1.2.0-2build1, noble/universe.
[2] A. Pennington / Phoenix Nest LLC, *pennington_m110a_demod*, GPL-3.0,
https://github.com/Alex-Pennington/pennington_m110a_demod.

## Codec2 live clip walk

For the Stage 7 bench profile, the service table lists `codec2-700c` in
`radio.voice_modes` and `1200S` in `radio.payload_modes`. A clip carries the
Codec2 container of one complete recording as a 1200S data burst. This profile
uses local send status and does not request ARQ or a delivery receipt.

The T1 audio test uses the normal key confirmation on the core line API and
compares all far-side PCM with a direct decode, in both directions. The
loss case drops one entire keyed clip in the simulated air and checks that
the following complete clip still plays. Give it the synthetic `sent.c2` produced by the Codec2 700C file-chain fixture.

```sh
python3 -B tests/voice_stand_test.py --core CORE --modem-bin MODEM_BIN \
  --web-root BUILT_KIOSK --kiosk KIOSK_SOURCE --clip SENT_C2 --decoder C2DEC --loss
```

The station voice step below replaces the supervised walk.

## The station voice step

Alex ruled on 2026-12-03, in the question dialog, that Stage 7's station voice
test becomes a scripted step of choice 6. He chose "Script it into choice 6"
and added: *"But i provide the voice files, me recording myself identifying"*.

Choice 6 (`scripts/test-menu.sh 6`) runs `tools/voice_leg.py` after T3 and the
ALE leg, and before ALE answers go off. It keeps choice 6's order and
preconditions: both stations deployed by `--fresh`, and Har's DUMMY LOAD
confirmed. The step asks nothing. Its exit code is its gate.

**The clip folder.** The source clip is a WAV in
`~/.local/share/greybeard-ale/testdata/voice/` on saga. This is test data and
never goes in a repository. The step sends the newest WAV in that folder;
`--all` sends every WAV, newest first. Each run prints which it took, by
count and never by name. The clip is Alex's voice identifying himself, so it
is a station value. Its name, its words and its path never go in a log line,
an issue, a commit or a screenshot. Every line calls it "the source clip".

**Encoding.** At run time the step encodes the source clip for each profile
into its own scratch, under `local/voice-leg/` (or `$CLAUDE_JOB_DIR/tmp`),
and deletes the scratch at the end. It reads the WAV as `gale_voice` reads
speech, resampled to 8 kHz mono. One clip is one burst, and the core refuses
a burst over the station controller's SIS MTU of 2048 bytes. A burst also
stays within 45 s on the air. So each profile carries at most:

| Profile | Most speech in one burst |
|---------|--------------------------|
| Codec2 700C | 20.4 s |
| MELPe 600 | 26.2 s |
| MELPe 1200 | 12.5 s |
| MELPe 2400 | 6.5 s |

A source longer than a profile's limit less 0.5 s is trimmed for that
profile, as PCM in the scratch. The cut falls at the middle of the quietest
20 ms window in the second before that point. The step logs the length each
profile sends, in seconds only. Codec2 700C goes through `c2enc 700C`. MELPe
600, 1200 and 2400 go through `gale_voice`'s MELPe streaming encoder at that
rate. The streaming library is `GALE_MELPE_STREAM` when set, else it is built
from `third_party/melpe` into the scratch. When a station already holds an
encoding's decoded id from an earlier run, the step adds whole frames of
silence, within the 0.5 s margin, until the clip is new to both stations.
Every send is then a fresh decode at the far station.

**The walk.** The service is the T2 env's `GALE_RT_SERVICE`, else the one
service both stations work and send in. In each direction (Gangleri to Har,
then Har to Gangleri), the step walks each profile that the service's
`radio.voice_modes` enables at both stations: Codec2 700C on 1200S, and MELPe
600, 1200 and 2400 on 600V, 1200V and 2400V. It runs `e2e-roundtrip/voice.spec.ts`'s
T3 voice test through both kiosk relays (`e2e-roundtrip/voice.ts`):

- At the sending kiosk, the step opens MSG-COMPOSE, enters the far station's
  address in To and picks the profile. It then puts in the clip, uses
  **Send voice clip** and answers y to the normal send question. That
  question must name the profile and its payload mode. The core's out row
  must reach Sent and never claim delivery.
- At the far kiosk, once the far core has the decoded clip ready for
  playback, the step opens MSG-INBOX and the clip's row (MSG-VIEW). That view
  must show the profile's speech. It then uses **Play speech**, and the button
  must read Stop speech.

Every act is a key through the relay but one. The kiosk has no file chooser
a walk can work, so the step puts the clip in COMPOSE's clip field from the
page, under the name `source-clip.c2` or `source-clip.melpe`. Screens are read
as text, never as pictures. Both kiosks go home afterwards, as T3's RESTORE
leaves them.

**The pass,** for each direction and profile, needs both of these:

- The far core's speech for the decoded clip (`voice_audio`, read whole) is
  the direct decode of the clip sent (`gale_voice.decode_live`), sample for
  sample. That is the trimmed copy, as sent.
- The far core's reception names the profile's burst. For `codec2-700c` that
  is 1200S. For `melpe-600`, `melpe-1200` and `melpe-2400` it is 600S, 1200S
  and 2400S, the rate and interleave Appendix A reports for 600V, 1200V and
  2400V.

A MEASURED line gives the time from y on the send question to the far core's
playback-ready. It never gates. A profile that one station enables and the
other does not fails.

**One known link quality fail (#190).** Alex, 2026-12-10: *"ok we can just log
the 2400bps as a link quality fail and move forward, note it for later
testing"*. Gangleri to Har at MELPe 2400 gets no decoded clip at the far core
on the dummy-load link. When that one leg ends so, the step logs

```
LINK QUALITY (to test on air, #190): gangleri to har: MELPe 2400: the far core has no decoded clip (...): known fail #190 (Alex's 2026-12-10 ruling on 2400 bps), logged without the stations' evidence
```

and the leg does not set the exit code. The leg is keyed by sender station,
receiver station and profile in `KNOWN_LINK_FAILS` in `tools/voice_leg.py`,
which cites #190. The no-decode is narrow: the send was made and sent
locally, and the step "the far core has the decoded clip ready for playback"
failed with "zero rows match this send's clip". Every other failure of that
leg still fails: a refused send, a core error, a clip that arrived but has
wrong speech or label, or a play that fails. Another leg's no-decode is logged
the same way only with the stations' evidence (the sender keyed and the far
decoder delivered nothing for it; docs/test-procedure.md, "Choice 6: link
quality, to test on air"), and fails without it. The walk's own exit 1 (it
counts failed cases) is accepted only when every failed case is logged so. When the known leg passes, the step prints its PASS and a line
saying that #190 can be retested and closed. Retest it when the station links
are checked, and on air when testing goes there. Close #190 when the leg
decodes again, and then remove its table entry.

**Exit codes.**

| Exit | Meaning |
|------|---------|
| 0 | Every direction and profile passed, or only the known link quality fail above did not. |
| 1 | A check failed. |
| 2 | Refused before anything went on the air: "no source clip in <folder>", a source clip shorter than 1 s or one that cannot be read, or no profile enabled at either station. A long clip is trimmed, never refused. |
| 3 | Driver error: a tunnel, the coders, or the test runner. |

Choice 6 lists the step as "Stage 7 voice both directions". It reports exit 2
as "refused (exit 2): <why>", not as a failure. The run's exit is still 2.

T2 reads the configured voice profiles from the running controller and fails if their
decoder executable or library is missing. Choice 6 reports whether the expected clip
reached the far core and whether the core could decode speech from it.

Off the air, `tests/voice_stand_test.py --kiosk` runs the same walk on the
local audio stand, with each station's page behind a stand-in relay. Its
`--source WAV` option encodes a speech WAV through the step's encode path. Use
`--decoder` for Codec2 700C or `--melpe-rate` for MELPe. The stand checks the
same verdict.

```sh
python3 -B tests/voice_stand_test.py --core CORE --modem-bin MODEM_BIN \
  --web-root BUILT_KIOSK --kiosk KIOSK_SOURCE --source SPEECH_WAV --decoder C2DEC --loss
```

## MELPe modem designations

MIL-STD-188-110D Change 1 §5.3 Table XI assigns short-interleave
designations `5,7`, `5,6` and `7,7` to 600, 1200 and 2400 bit/s
digital voice. The modem's public transmit API selects these as
`600V`, `1200V` and `2400V`. The first two share both their
designation and their physical waveform with the existing `600H` and
`1200H` selections. Automatic receive preserves those established
labels. The designation alone cannot establish which application
framed the payload.

The modem loopback exercises synthetic bytes through each waveform.
The MELPe vocoder and its interoperable framing need a separate
encode-to-playback test.

[MIL-STD-188-110D Change 1, Table XI](https://quicksearch.dla.mil/Transient/8BCC75E083A9448B969A192F8B24C03F.pdf#page=36)

The MELPe file bench uses the recovered streaming API to produce the
payload and decode it after the modem round trip. It uses the actual
`gale-tx` burst builder with the explicit `--digital-voice` option.
Voice designations remain outside Compose's data-mode picker.

```sh
python3 -B tests/melpe_modem_test.py --library BUILT_STREAM_LIBRARY \
  --rx BUILT_M110A_RX --tx-file BUILT_M110A_TX_FILE
```


## MELPe live clip walk

The service table enables the desired profiles in `radio.voice_modes`.
MELPe 600, 1200 and 2400 select 600V, 1200V and 2400V respectively.
These clips use the appliance's six-byte container header (MELP, version 1,
then rate index 0, 1 or 2) followed by packed complete reference codec
frames. Appendix A reports the receive rate and interleave. The container
identifies which codec should play the received payload.

MARS members side-load `third_party/melpe` (Alex, 2026-12-05); without its
streaming library, stage 7's voice step and T2's voice-decoders check skip MELPe
as "MELPe not installed".

Build the streaming library from source in `third_party/melpe`. On the
bench, set `GALE_MELPE_STREAM` to the library in that build directory. The
normal receiver installer builds the same target and places it beside
`gale_voice.py`.

```sh
python3 -B tools/gale_voice.py encode-melpe speech.wav speech.melpe --rate 600
python3 -B tests/voice_stand_test.py --core CORE --modem-bin MODEM_BIN \
  --web-root BUILT_KIOSK --kiosk KIOSK_SOURCE \
  --melpe-library BUILT_STREAM_LIBRARY --melpe-rate 600 --loss
```

The station voice step (above) walks each enabled MELPe rate on the stations.
The simulated-air loss case drops one whole burst before checking playback
of the next clip.
