# ale-link: 2G ALE link control, and channel access for the 5066 node

`src/ale_link.cpp`, built as `build/ale-link`, with the protocol in `src/ale_link.h`. It covers
the link control of plan stage 6 (`docs/integration-plan.md`: call, answer a call, the three-way
handshake, LQA exchange, AMD) and the channel access of stage 8 (the 5066 node asks our ALE for a
link and releases it afterwards). It runs on audio in and audio out and controls no radio.

- **The controller** (`src/ale_link.h`, no sockets and no clock): the single-channel individual
  call and its three-way handshake (call, response, acknowledgment), the linked state with its
  wait-for-activity timer, termination by TWAS, listen before transmit, repeated calls, LQA in
  the handshake (the CMD LQA word), and AMD in a call.
- **The program** (`src/ale_link.cpp`): receive audio on stdin, transmit audio on stdout, raw
  s16le at 48 or 8 kHz; the words are made and read by openALE's modulator and demodulator
  (`third_party/openALE`, unchanged). A local control socket takes requests and reports links.
- **Channel access in s5066-node** (`ale = IPv4:PORT` in the node's config): data for a peer
  goes on the air only over an ALE link to it, and with the modem back end so does every D_PDU
  the node sends to a peer; a link the node made is released when the CAS-1 link to the peer
  has gone.

Everything here was measured on one host with the audio path simulated (`tests/
ale_station_relay.py`): two stations, white noise, no fading, no frequency offset, no radio.

## Sources

The standard read was **MIL-STD-188-141D, Appendix A**, as held on uror under `groupsio/`
(`docs/integration-plan.md`, "Standards and notes held"), read from a text extraction of the PDF.
The brief names 141B. 141D's Appendix A is the 2G ALE appendix that 141B carries; the section
numbers below are 141D's, and whether each is the same in 141B is **NOT DETERMINABLE** here: no
copy of 141B is held in this repo or on this host. A copy of 141B Appendix A would answer it.

The figures of the frames (Figures A-29 to A-31) and Table A-XIII (approximate BER values) are
images in the copy read, and could not be read. Where this work relies on them, it says so.

| Section (141D Appendix A) | What it gave |
|---|---|
| A.5.2.4.4, A.5.2.4.4.1, A.5.2.4.4.2 | individual addresses: one word of three Basic-38 characters; up to five words (15 characters), the first in TO, TIS or TWAS, the rest in DATA, REP, DATA, REP, padded with `@` |
| A.5.2.5, A.5.2.5.1, A.5.2.5.2 | a frame is calling cycle, message, conclusion; the leading call holds the whole address; the message section holds CMD words |
| A.5.4.1, A.5.4.1.1, A.5.4.1.2 | LQA: insert the CMD LQA word when the other station asks (KA1); BER as the mean count of non-unanimous votes per word, 48 for a word with an uncorrectable half; SINAD averaged over the signal |
| A.5.4.2, A.5.4.2.1 to A.5.4.2.3 | the CMD LQA word: CMD preamble, `a`, KA1 (W11), MP (W12-W14, 7 = not measured), SINAD (W15-W19, dB 0 to 30, 31 = none), BER (W20-W24) |
| A.5.4.7, A.5.4.7.1 | listen before transmit: at least 2 s on a channel not used only for ALE; time already spent listening counts |
| A.5.5.2.1, Table A-XV | Tw 130.67 ms, Trw 392 ms, Tlww = Trw, Tdrw 784 ms, Tlc = 2 Tc, Tm max AMD 30 words, Twt 2 s, Twa 30 s |
| A.5.5.2.4 | end of a frame: no word in the next redundant word phase after the conclusion |
| A.5.5.3.1 (its last paragraph: the page that starts it is an image in the copy read), A.5.5.3.2 to A.5.5.3.4 | the call, the response, the acknowledgment; timeouts; TWAS in a response is a refusal; a late acknowledgment is a new call (NOTE 1) |
| A.5.5.3.5, A.5.5.3.5.1, A.5.5.3.5.2 | termination: "TO JOE, TO JOE, TWAS SAM"; Twa ends a link with no traffic, a TWAS then recommended |
| A.5.7.2.3 | AMD: CMD with three Expanded-64 characters, then DATA, REP alternating; 90 characters at most |
| Annex B | Twr = Ttd + Tp + Tlww + Tlww + Tta + Trwp + Tld + Tp + Trd; its values 5, 7, 8 and 10 Tw; Trwp (redundant word phase) used on all but the first transmission; Tsc = 0 for a single-channel individual call |

## Running

```
cmake -S . -B build && cmake --build build --target ale-link
build/ale-link --self TSA --control 127.0.0.1:4790 < rx.raw > tx.raw
```

Receive audio is read from stdin continuously. Transmit audio is written to stdout only while
transmitting, and nothing between transmissions, as m110_lan does with `--tx-out -`: whatever
reads it sees a transmission as the span in which audio arrives. A frame is rendered whole
before it is keyed and written in one go. When stdout is a pipe it is grown to hold a whole
frame: ale-link asks for 4 MiB and takes the largest size the kernel allows, which is
`/proc/sys/fs/pipe-max-size` (1 MiB here, 10.9 s at 48 kHz; it logs the size). A call,
response or acknowledgment with LQA is 1.57 s (150 kB), and a call with the longest AMD about
13 s, whose last 2 s are written while the first play out. So a stall of ale-link while it
transmits (a loaded host, a page fault) cannot leave a gap in the frame's audio. Our
transmission ends, for the protocol, when what was in the pipe at the last write has played
out at the audio rate, plus `--out-latency-ms` (30 ms: the test relay holds up to 20 ms).
*Until 2026-11-24 (radio prep) the pipe was cut to one page (4096 bytes, 43 ms at 48 kHz) and
topped up as it drained. Under load a 43 ms stall gave a gap: a 10 ms gap in a TWAS lost it at
the far station ("Measured", below).*

| option | meaning | default |
|---|---|---|
| `--self ADDR` | own address, 1 to 15 of A-Z 0-9 ? | required |
| `--channel-hz HZ` | fixed receive frequency in whole Hz for spectrum subscribers | unset |
| `--control IPv4:PORT` | control socket | `127.0.0.1:4790` |
| `--rate HZ` | 8000 or 48000; 48 kHz is low-passed at 3.4 kHz and decimated to 8 kHz for the decoder | `48000` |
| `--amplitude N` | transmit peak, s16. 9900 is an RMS of 7000/32768 of full scale, m110_lan's level, so one SNR setting of the relay means the same for both | `9900` |
| `--offsets LIST` | frequency offsets searched, Hz (as `ale-rx`) | `0` |
| `--soft`, `--max-fec N` | as `ale-rx` | off, `3` |
| `--twr-ms MS` | wait for reply | `1306.7` (10 Tw) |
| `--tt-ms MS` | tune time Tt a scanning call adds to its wait: Twrt = Twr + Tt (141B Annex B, first try 8 Tw) | `1045.3` (8 Tw) |
| `--twt-ms MS` | listen before transmit | `2000` |
| `--twa-ms MS` | wait for activity, linked; 0 off | `30000` |
| `--tries N` | calls without a response before a link attempt fails | `2` |
| `--retry-jitter-ms MS` | a repeated call waits a random 0 to MS longer | `2000` |
| `--busy-max-ms MS` | a call that finds the channel busy this long fails | `60000` |
| `--busy-db DB` | level over the noise floor that marks the channel busy; 0 off | `4` |
| `--out-latency-ms MS` | audio held after the pipe | `30` |
| `--no-lqa`, `--no-phase` | no CMD LQA in calls and acknowledgments; replies when ready, not at the word phase | |
| `-v` | log every word decoded | |

### The control socket

TCP, one line per message. To ale-link:

| line | meaning |
|---|---|
| `LINK ADDR [SCAN MS] [AMD TEXT]` | make a link to ADDR, with an AMD message in the call. SCAN: ADDR may be scanning, so the call opens with a scanning call MS long (0 to 50000, Ts max) and waits Twrt ("The scanning call", below). A link already up is reported again at once |
| `RELEASE ADDR` | end the link (a TWAS frame) |
| `ACTIVITY ADDR [MS]` | traffic with ADDR restarts Twa. A longer preset in milliseconds applies to this interval only |
| `SPECTRUM ON` / `SPECTRUM OFF` | start or stop waterfall rows on this connection only |
| `STATUS` | answered with `STATUS STATE links=...`, then ` held` or ` hold-asked` while a hold is in force or asked for |
| `HOLD` | the station's modem wants the radio: answered `HELD` once nothing of ours is on the air, no handshake or TWAS of ours is under way, and the channel is clear to our receiver (no level over the floor, no frame arriving) |
| `UNHOLD` | the modem's audio has left the air: the hold ends |

From ale-link, to every client: `LINKED ADDR caller|called rx=BER/SINAD tx=BER/SINAD` (rx: our
measurement of ADDR's last handshake frame; tx: ADDR's report of ours; 31 = none), and on a link
we called, after those, `reply=MS twr=MS early=MS|unbounded unmeasured=TERM,...` ("The reply's
start", below),
`FAILED ADDR REASON`, `UNLINKED ADDR REASON`, `CALLED ADDR to=SELF end=S` (S: the call's end as decoded
here, "The answer's timing", below), `AMD ADDR TEXT`, `ERROR TEXT`, and for each frame heard from ADDR,
`LEVEL ADDR over=DB level=DB floor=DB busy_db=DB blocks=N at=S` (how far over our noise floor it read, "Listen
before transmit and the floor", below). To a client that sent `HOLD`: `HELD`.

**Waterfall.** Start ale-link with the radio's receive frequency, for example
`--channel-hz 7100000`. The audio source must stay on that channel. ale-link cannot
read the dial, so restart it with the new frequency after a retune. Keep zero in
`--offsets` (the default). Without both settings, `SPECTRUM ON` returns an error.

After `OK SPECTRUM ON`, read newline-delimited rows alongside the usual events.
A row looks like this with the bin list shortened.

```text
SPECTRUM channel_hz=7100000 at=1780000000.123 unit=dBFS count=1025 hz_per_bin=3.906250 bins=-91.2,-90.8,...,-102.0
```

`at` is the Unix time in seconds when the analyser produced the row. The comma-separated
values are dBFS to one decimal place. Bin k (starting at zero) is at k × `hz_per_bin`
Hz in the channel's unshifted baseband audio, spanning 0–4000 Hz. The analyser
produces one row per 800 samples at 8 kHz after warm-up (10 rows per second of
audio). A slow client can miss rows. No rows follow `OK SPECTRUM OFF` until that
client subscribes again. Disconnecting also cancels the subscription. Subscriptions
default to off and ale-link never writes rows to logs or station records.

**The hold.** ale-link and the modem share one radio, and only the node knows when the modem
keys. With level detection enabled, ale-link waits for a full 100 ms audio block after the
first hold request before granting it. The last quiet block can predate a far station's TWAS.
While a hold is asked for or in force, ale-link starts no new handshake and answers no
call: a reply during the modem's transmission would key over it, and one after it would be
late, so the caller calls again. While it is in force no frame goes out: a TWAS after Twa, or
one for a `RELEASE`, waits and goes when the hold ends. A hold asked for during a handshake or
a TWAS of ours is granted when it has ended (the handshake is at most a call, a response and an
acknowledgment, about 6 s). The hold counts as a busy channel, so a call waits Twt (2 s) after
the hold ends: our receiver heard nothing while our own transmitter was keyed (A.5.4.7). Holds
are per client and end when the client goes, so a node that dies cannot leave ale-link deaf.

## The protocol as built

Individual calls only (no net, group, star or AllCall). A call may open with a scanning call ("The scanning call", below); ale-link itself scans nothing.

- **Call** (A.5.5.3; Figure A-29 not readable here): `TO JOE, TO JOE, [CMD LQA, KA1 = 1], [AMD],
  TIS SAM`. The leading call is the whole address twice (Tlc = 2 Tc, Table A-XV) and there is no
  scanning call (Tsc = 0 for the single-channel case, Annex B). Four words with LQA: 1568 ms.
  That the response and acknowledgment repeat the TO address twice as well is **inferred** from
  Tlc = 2 Tc applying to every frame and from the termination example of A.5.5.3.5; the figures
  that show them could not be read.
- **Listen before transmit** (A.5.4.7): a call goes only after the channel has been quiet for
  `--twt-ms` (2 s: the channel also carries the modem, so it is not "only ALE"). Quiet means no
  ALE frame being heard, no transmission of our own, and no level more than `--busy-db` over the
  noise floor. The level detector works on 100 ms blocks of the 8 kHz audio; the floor goes
  down only to the median block of the last second of blocks in a row, and rises 0.5 dB a
  second; a block holding digital silence is skipped, and a muted span starts that second over
  ("Listen before transmit and the floor", below). On a radio head, the controller also marks
  its key orders so the level detector skips their audio. A
  channel busy for `--busy-max-ms` fails the request, `channel busy`.
- **Response** (A.5.5.3.3): a call whose TO addresses hold ours and whose conclusion is TIS is
  answered with `TO SAM, TO SAM, [CMD LQA, our measurement of the call, if it asked], TIS JOE`.
  The end of the call is found as A.5.5.2.4 gives: no valid word in the redundant word phase
  after the last one (Tlww), plus `end_ms` (150 ms) for the decoder. The 2 Trw "listening" of
  A.5.5.3.3 falls inside that wait and the word phase below.
- **Word phase** (Annex B, Trwp): a reply starts at the next multiple of Trw after the end of the
  frame it answers, which with the end detection above is 2 Trw (784 ms) after it. That is the
  "Tlww + Tlww" of Annex B's Twr, with Tta = 0 and Trwp = 0.
- **A frame's end** is found on the audio's own time: the frame is over when the audio heard has
  gone Tlww plus `end_ms` past its last valid word, not when the clock has. A word's time is
  where its samples lie in the audio, so a receive feed that holds its audio upstream and then
  delivers it at once (its process held by a CPU quota or a busy host) does not end a frame
  whose next word is in what it held. Before, the clock ended it: on 2026-12-04 a station held
  for about 150 ms read a 10-word response as 3 words and 7, and its reply start read 3 Trw late.
  If no audio comes at all, the clock ends the frame `FEED_STALL_MS` (1 s, our choice) later:
  the feed has stopped. `tests/test_ale_link.py` `FeedStallTest` holds the feed 0.6 s inside a call.
- **A handshake wait** also tracks the audio heard, with the same clock backstop. The start
  of the received response or acknowledgment must still meet its original deadline by sample
  time. The backstop bounds how long the controller waits for the feed to catch up.
- **Acknowledgment** (A.5.5.3.4): the caller, on a response from the station it called (TO SAM
  ... TIS JOE) whose first word is decoded within Twr + Tdrw of its call's end, sends `TO JOE,
  TO JOE, [CMD LQA, its measurement of the response], TIS SAM` and is linked when that has gone.
  The called station is linked when the acknowledgment's end is found. A response that ends in
  TWAS is a refusal: `FAILED ... rejected (TWAS)`.
- **Timeouts.** A reply is accepted when its first valid word is decoded no later than Twr +
  Tdrw + `end_ms` after the end of our frame: Twr for its start (Annex B) and Tdrw (784 ms, the
  detect redundant word period of Table A-XV) to find it. Twr is 10 Tw (1306.7 ms), the largest
  value Annex B gives ("slower equipment, if not first"). A frame that began in time is read to
  its end. The caller calls `--tries` times (2), listening before each, and then reports
  `FAILED ADDR no response (2 calls)`. The called station with no acknowledgment returns to its
  previous state and reports `FAILED ADDR no acknowledgment` (A.5.5.3.4).
- **Repeated calls.** 141 gives no count for a single channel (A.5.5.3.1 moves to the next
  channel). Two, and the random 0 to 2 s added before the second, are this work's choices: two
  stations that call each other at the same moment would otherwise collide again, and did, in
  the virtual-time test, before the jitter.
- **Linked**: each link has its wait-for-activity timer, Twa 30 s (Table A-XV, A.5.5.3.5.2).
  Every frame from the peer and every `ACTIVITY` restarts it. When it runs out the link ends,
  and a TWAS is sent (recommended there).
- **Termination** (A.5.5.3.5): `RELEASE` sends `TO JOE, TO JOE, TWAS SAM` (1176 ms) and ends the
  link when it has gone. A TWAS frame from a linked peer, to us, ends the link at our end.
- **LQA** (A.5.4.1, A.5.4.2): the call asks (KA1 = 1); the response carries the called station's
  measurement of the call; the acknowledgment carries the caller's measurement of the response.
  So each side ends the handshake with its own measurement of the other and the other's of it,
  reported in `LINKED`. BER is the mean of 48 minus the unanimous votes per word (48 for a word
  that failed), rounded and capped at 30. Table A-XIII (MIL-STD-188-141B, 1 March 1999)
  maps the average vote count to codes 0–30 and reserves 31 for an unavailable value. SINAD
  is the mean of openALE's per-word SINAD (Goertzel over the 49
  symbols), 0 to 30 dB. MP is not measured (7). The station controller keeps the latest complete
  pair per service, peer and channel in memory. Set `ale-lqa-max-age-s` in `gale-rx.conf` to a
  positive maximum age to rank channels for controller link claims without a channel pick.
  The ranking uses both directions as in Appendix A §A.5.4.5.1. It sorts by lower combined
  BER code, lower worst-direction BER code, higher combined SINAD and higher worst-direction
  SINAD, then by freshness. A recent no-response outcome removes the older score from
  consideration. The controller still checks the radio and service table before tuning.
  A claim with an explicit channel, including a BOOK channel pick, keeps that channel. When
  there is no usable measurement, the ordinary send-channel selection applies.
- **AMD** (A.5.7.2.3): `LINK ADDR AMD TEXT` puts the text in the call's message section
  (CMD, then DATA, REP; upper case, Expanded-64 characters only, 90 at most). A received AMD to
  us is reported as `AMD FROM TEXT`. Only calls carry one.
- **Words.** openALE's demodulator reports each word as it ends; ale-link reports a word once
  per word slot from the first offset branch to decode it, and a word needing more than
  `--max-fec` Golay corrections counts as not valid. Invalid words between valid ones count for
  BER (as 48) and do not keep a frame open.

## The scanning call

MIL-STD-188-141B, read from the copy at `/home/rayven/msc-handoff/standards/MIL-STD-188-141B.pdf` on saga (its
section numbers for the paragraphs below are the same as 141D's in "Sources"). A.5.5.3.1: "If the called station
(JOE) is known to be listening on the chosen channel (not scanning), the calling station shall transmit a
single-channel call ... Otherwise, it shall send a longer calling cycle that precedes the leading call with a
scanning call of sufficient length to capture the called station's receiver as it scans ... The duration of this
scanning call shall be 2 Trw for each channel that the called station is scanning. The scanning call section shall
contain only the first word of the called station address, using a TO preamble, and repeated as necessary until
the end of the scanning call section."

- `LINK ADDR SCAN MS` opens the call (and the second call, when the first draws no response) with ceil(MS / Trw)
  words, each the first word of ADDR under TO, then the leading call as before: Tcc = Tsc + Tlc (A.5.2.5.1, Table
  A-XV). The acknowledgment and the TWAS carry no scanning call.
- The station controller gives MS from the service's scan plan: 2 Trw per channel, never under Ts = C / rate, at
  most Ts max, 50 s (Table A-XV) (`docs/station-controller.md`, "A call heard on the scanner").
- The caller waits Twrt = Twr + Tt for the response, not Twr: "In the multi-channel case, the calling station
  shall wait through a wait for reply and tune time (Twrt), which also includes time for the called station to
  tune up on the chosen channel" (A.5.5.3.1). Tt is `--tt-ms`, 8 Tw, Annex B's "first try default value". The
  reply's start is still reported against Twr.
- A called station that reaches the channel during Tsc reads TO words carrying only the first word of its
  address, then the leading call with the whole one; the frame's `to` holds both, and the whole address is what
  makes the call ours. Tested in `tests/ale_link_test.cpp` (`test_scanning_call`): a station that arrives 4 s into
  the call links; the frame is Tsc + Tlc + LQA + TIS; an absent station fails Twrt + Tdrw + 150 ms after the
  last call.

## The reply's start

A link coming up does not prove the response started inside Twr: the caller accepts a response
whose first word is decoded up to Twr + Tdrw + `end_ms` (2241 ms) after its call ended
("Timeouts", above). So on a link it called, ale-link reports where the response started, as the
caller hears it, after its own call left the air, with the most that value can read early. It is
reported on `LINKED` as `reply=MS twr=MS early=MS|unbounded unmeasured=TERM,...`, and logged with
each term.

**The derivation.** All times are on ale-link's monotonic clock.

    reply = (first word decoded) - (call's end) - Trw - (known lag)

- *The call's end*, with `--tx-dir`: the `end=` the station controller relays on `TXDONE`, gale-key's
  `played_end`. gale-key reads the wall clock just before it starts the player, and adds the frame's
  length. The audio starts at or after that moment, so that end is never later than the audio's end.
  Without `end=`, the moment `TXDONE` arrived; on stdout, the pipe drained plus `--out-latency-ms`.
- *The first word decoded* is the `t_end` of the response's first valid word: the arrival time of
  the last sample of the 10 ms chunk in which the demodulator reported it.
- *Trw* (392 ms) is that word's own length on the air: 49 symbols at 125 baud, a word sent three
  times.
- *The known lag* is what this code can name: the 48 kHz decimator's delay (a symmetric FIR of
  16 m + 1 taps, 8 m input samples, 1.0 ms; none at 8 kHz), and the demodulator's commit. openALE's
  word tracker reports a word that needed no Golay correction once its decode one symbol past the
  best-aligned candidate has run, at least 8 ms after the word's end (`third_party/openALE/src/
  Modem/word_grid_tracker.cpp`, `process_candidate`).

**Reading early: `early=`.** With the call's end from `end=`, one term can make the value read early:
the decoder's alignment. Its best candidate decodes best, and a decode is shift-tolerant to about
half a symbol, so the word can be reported up to 4 ms before its end (`DECODE_EARLY_MS`;
`word_grid_tracker.cpp`, `try_emit_decoded_`). So `early=4.0`. Without `end=`, the call's end is the
key's, which comes after the audio's end by gale-key's tail. That tail is not bounded here, so
`early=unbounded` and the term is named `tx_tail`. On the T1 stand, before `end=` was relayed, the value
read 102 ms early this way.

**The terms that read late**, named on the line as they apply:

- `rx_path`: from the response on the air to its samples reaching ale-link's standard input (the
  radio's receive audio, its RTP stream, `tools/live_110a.py cat`, the pipe). The station controller
  measures part of it ("The measured late terms", below).
- `tx_start`, with `end=`: the player's start-up, from the moment gale-key read the clock to the
  audio leaving the radio. The call's end is taken that much early, so the value reads that much
  late. The station controller measures part of it ("The measured late terms", below).
- `decoder_refine`, only when the first word needed Golay corrections: the demodulator then waits
  up to three symbols from its first candidate, and nothing is taken off for it.
- `first_word_lost`, only when the response's first word was not decoded: the response opens with
  our address twice (Tlc = 2 Tc), and fewer word slots than that lie between its first valid word
  and its first CMD, TIS or TWAS, or its first valid word is not a TO word. It reads late by Trw a
  word lost, and is flagged, never moved earlier.

Not named, and late too: the decoder's 10 ms chunk (0 to 10 ms) and its coarse 2 ms step past the
8 ms commit.

**The measured late terms.** ale-link names `rx_path` and `tx_start` and does not measure them. On a
station, the controller measures part of each and puts it on the caller's `status.ale.last` outcome
beside `reply_ms`. Each is taken only when ale-link names the term, and `reply_ms` is not moved by
either:

- `reply_tx_start_ms`: the call's player start-up to its sound card's start. gale-key reads ALSA's
  `trigger_time` for the playback substream its player owns and runs, from `/proc/asound/<card>/pcm0p/
  sub*/status`, while it plays. That is the kernel's stamp of the stream's start, on the monotonic or the
  wall clock. gale-key takes off the clock it read before starting the player, and replies `start_up_s`.
  A stamp outside the player's start to now is not used. The audio leaves the card at or after that
  stamp, so the call's true end is no earlier than `played_end` plus this term. The card's own output
  latency and the radio's audio path are still not counted.
- `reply_rx_path_ms`: the receive path from the response's capture to ale-link's input. `live_110a.py
  cat --lag-file` takes the wall clock just before each write of audio to ale-link's pipe. It subtracts
  the newest sample's time from the sender reports (`rtp_send.py`: alsa-lib's capture time stamp). It
  keeps the least value over 15 s. The controller reads it on `LINKED` only when three things hold:
  the sender names itself `rtp-send@` this host, so both times are on one clock; the file is under
  3 s old; and its window reaches back to the call's key's end. ale-link reads the audio no earlier
  than its write, and the sample left the air no later than its capture, so the value is never more
  than the path's lag. The radio's receiver and the sound card's capture are still not counted.

BOOK shows each beside the start as `measured late: ...`. The not-counted words then name only the
part still not counted. gale-key's `start_up_s` is absent where its player's substream cannot be read:
a device other than `hw:CARD=...`, or the T1 stand's fake player. A radio head's own sender is on
another host, so a caller there gets no `reply_rx_path_ms`.

**The ALE leg's verdict** (`tools/agent_walk.py` `reply_verdict`) is conservative. It passes only
when the value, less the measured late terms, plus `early=` is inside Twr. A term that is not measured
is never taken off. With `early=unbounded` it is "unproven" and fails.

**On the T1 stand.** The stand's air records give A's call's end (its aplay record's end) and B's
answer's start (its aplay record's start). A's BOOK value less that turnaround is A's player start-up
(`tx_start`), which the stand measures as A's call's aplay end less its `played_end`, plus the rest:
B's burst waiting for the stand air's next 10 ms block, the decoder's 10 ms chunk and its 2 ms step,
all late, and the decoder's alignment, up to 4 ms early. So T1's ALE case takes the measured
start-up off and fails when the rest lies outside -4 to +22 ms (`STAND_EARLY_MS`, `STAND_LATE_MS`).
It also takes off the receive path A's BOOK shows measured: the stand's air sends sender reports from
this host. A measured term that is too large then reads early and fails. The stand does not bound
the spool's copy, a small late term.

**Measured.** In virtual time (`build/ale_link_test`), with each frame's exact end given as its
player's: 0 to +10 ms off the air over 20 seeds at each of 10, 0, -3 and -6 dB, never early, with
4 more at -6 dB that carried a named late term. With the end taken at the 10 ms step instead: -2 to
+26 ms, and the one response at -6 dB whose first word was lost read 416 ms late and was flagged. In
real time (`tests/test_ale_link.py`, stdout, two programs and the relay): 765.3 ms against the
relay's 789.8 ms, 24.5 ms early, which is `tx_tail` (the 30 ms out-latency against the relay's 20 ms
hold); the line says `early=unbounded`.

## The answer's timing

The called station's answer must start within Twr of the call's end. On a station, each phase from
the call's end to the answer's audio is stamped as it happens, so the answer is measured phase by
phase, not estimated. The stamps:

- *The call's decoded end*: `CALLED ADDR to=SELF end=S`. S is the `t_end` of the call's last valid word
  (the word phase counts from it), turned to the wall clock as now less its age. It reads late by the
  receive path and the decoder's commit.
- *ale-link's answer frame*: `TX N responding PEER FILE MS at=S`. S is when ale-link announced the
  frame, on the wall clock. It comes at the word phase, 2 Trw after the decoded end, plus the loop's
  step.
- *The order*: when the controller orders the frame keyed, after its own checks and the frame's
  sha256. On a radio head this is `unit_times.order`.
- On a radio head (`docs/station-controller.md`, "The called station's answer on a radio head"),
  from `unit_times`: draws-send's start
  (`send_start`), the Pi's PTT on (`ptt_on`, draws-txwav's own stamp just before it asks PTT on,
  on the Pi's clock), and the Pi's play start (`play_start`: the held player's first frame at the DAC,
  or with aplay, aplay's start; the Pi's clock) as `answer_play_ms`. The answer frame reads no DUMMY LOAD attestation back (Alex, 2026-12-01,
  `docs/station-controller.md`), so `answer_gate_ms` is null there and draws-send's start follows the order.
- Under gale-key: the player's start, `played_end` less the frame's length.
- *The receive path's least lag* to ale-link over a window reaching back to the call's decoded end, from
  the feed's lag file (above). On a radio head this is on the Pi's clock against this host's.

The controller puts them on the answer claim's `status.ale.last` outcomes. Each is a duration in ms
from the stamp before it that was taken: `answer_tx_ms`, `answer_order_ms`, `answer_gate_ms`,
`answer_send_ms`, `answer_ptt_ms`, `answer_play_ms`. With them come `answer_sum_ms`, from the call's
decoded end to the last of them, and `answer_rx_ms`, the receive path. A stamp not taken leaves its
phase null. The core passes them on `ale_calls`' answers, and BOOK shows them on the line for the call
answered. The ALE leg prints them from that line and never gates on them.

On a radio head with the play start, BOOK's sum runs to the audio's start, and nothing is left uncounted.
Without it (a draws-txwav before the stamp), BOOK says PTT on to the audio is not counted. Not measured: the
player's start-up under gale-key on the answering side. The Pi's and Har's clocks agree to about 20 ms
(`docs/station-controller.md`, "ALE on a radio head: the timing"), so `answer_ptt_ms`, the sum and
`answer_rx_ms` on a radio head carry that offset. `answer_play_ms` is on the Pi's clock alone.

## Listen before transmit and the floor

MIL-STD-188-141B A.5.4.7 (read in `~/msc-handoff/standards/MIL-STD-188-141B.pdf` on saga): "Before initiating a call
or a sound on a channel, an ALE controller shall listen for a programmable time (Twt) for other traffic, and shall not
transmit on that channel if traffic is detected." A.5.4.7.1: at least 2 s on a channel not used only for ALE, and time
already spent listening counts. A.5.4.7.2: the detection follows A.4.2.2, whose Table A-I asks, for ALE and for
MIL-STD-188-110 serial tone, a detection probability of 0.80 at 0 dB and 0.99 at 6 dB SNR in 3 kHz (2 s dwell, false
alarms at most 1 percent). The same detector gates `HELD`, so the station's modem keys only into a channel that reads
clear.

**The floor after our own key (choice 6, 2026-12-01).** Gangleri's ale-link withheld `HELD` for 14 to 21 s after each
of its own keys with the channel clear, and three receipts were refused at the controller's 10 s wait. A replay of the
6b recording (its FT-897D at half-scale RF gain) through ale-link's own decimator and level detector showed why. The
channel's noise read 45.5 dB, Har's 110A 54 dB, and our key about 23 dB with many zero samples, skipped as muted. But
each key's onset gave 1 to 3 blocks of 31 to 39 dB with too few zero samples to be skipped, and the floor followed the
quietest block down at once: from 45.8 to 31.5 dB at one key. Plain noise then read 14 dB over the floor, busy, until
the floor had climbed back at 0.5 dB a second, 21 s later. The unmute after each key was clean.

So the floor now goes down only to the median of the last second of blocks in a row (10 blocks), and a muted span (3
blocks in a row, our key) starts that second over; a lone block of quiet noise that reads muted is skipped without
starting it over. One low block, or a few, cannot drag the floor down, and a quieter channel that lasts a second is
followed as before. The same replay now reads each key's end clear within 0.3 s (the unmute block and the hang), and
every one of Har's bursts busy from start to end. `tests/ale_link_test.cpp`, "the floor after our own key", checks both
ways on the same shape: clear after a 4 s key reads clear and a hold is granted at once; 110A (8-PSK) and ALE tones 8.5
dB over the noise, 0.2 s after the key, read busy throughout and get no `HELD` until they end. Against the old rule
those checks fail (10.1 s busy after the key, no `HELD`).

**Each far frame's level.** For every ALE frame heard, ale-link reports how far over the floor it read, as the busy
test compares them: the mean of the frame's blocks against the floor before it (`LEVEL`, logged as "level of the frame
from"). The station controller keeps the last 40 in `status.ale.rx_level`. A far station whose frames read under
`--busy-db` (4 dB) over the floor reads clear here, and our modem's `HELD` could key over it: the ALE leg fails on it
(`docs/test-procedure.md`, 4a). The far station's 110A comes from the same radio; whether at the same level as its ALE
is not measured.

**Not done.** The floor rises 0.5 dB a second during a burst too, so a burst read only a few dB over the threshold
reads clear toward its end: Har's 110A at 8.5 dB over the noise is 4.5 dB over the threshold, about 9 s of rise. A
quiet channel under about 45 dB in this audio reads muted to the zero-sample test and is skipped, as before.

**The floor on a radio head (#120).** A radio head can return quiet noise during its own transmission.
The station controller sends `LOCAL-TX ON` at the key order and `LOCAL-TX OFF` on completion,
including for ALE and 5066 frames. The order interval covers the remote key in the absence of a live
PTT edge. The level detector ignores audio in that interval and resets its partial block and median
window at the transitions. It preserves the floor and leaves frame decoding running. If the control
connection closes, its mark is cleared. The digital-silence check still applies to muted receive audio.

## Under the station controller (Data link: the ALE sublayer)

On a station, ale-link is a link controller under the station controller, gale-rx (MIL-STD-188-141B
Appendix D, figure D-1). It never reaches CAT or PTT and never talks to the core. The design is in
`docs/station-controller.md`, "ALE link control". What changes here:

- `--tx-dir DIR`: each frame is written whole as a WAV in DIR (48 kHz mono S16) and announced to
  the clients as `TX N STATE PEER FILE MS at=S` (S: when it was announced, on the wall clock), in place of
  audio on stdout. The frame is on the air
  until a client answers `TXDONE N [end=S]` (the key ended: its end is the frame's end for every
  timer; with `end=`, the frame's end is S, the wall clock in Unix seconds at which its audio had
  played, taken on ale-link's monotonic clock as now less S's age; an `end=` in the future or over
  a minute old is not used) or
  `TXFAIL N REASON` (not keyed: the handshake under way fails, `FAILED PEER not keyed: REASON`).
  Without `--tx-dir`, ale-link writes audio to stdout as before, and the tests above are unchanged.
- The receive audio is the radio's RTP stream, read by `tools/live_110a.py cat`.

- `CALLED ADDR to=SELF end=S`: the call answered was an individual call to our own address SELF; S is its
  end as decoded here ("The answer's timing"). The
  controller keys the answer under the operator's grant of `ale` only after such a line
  (`docs/station-controller.md`, "The called station's answer").

## MAIN's link line

gale-web's MAIN alerts the operator when an ALE link comes up and when it ends, for a call this
station placed and for a call to it that it answered (`apps/gale-web/src/screens/main/link.ts`, drawn
in MAIN's Call panel). BOOK still lists every call; MAIN shows the state of the link now.

The new screen profile (UI review, Phase 7, MAIN choice B) keeps the link on the status strip only: "linked
<peer>" or "no link", read from `ale_calls`, the station controller's own view (MIL-STD-188-141B A.3.1, the
linked state; A.5.5.3.4, the alert). MAIN's Call panel then shows each call still calling and, with none calling,
"Last call: <peer> (<role>) on <channel> (<service>) at <time>: <why>" or "Last call: none". Classic keeps the
lines described here and the strip's link from `status.link`.

**What 141B requires.** MIL-STD-188-141B Appendix A, read from the copy in the standards library
(`MIL-STD-188-141B.pdf`; the Sources above read 141D), A.5.5.3.4 Acknowledgment:

> If all of the above criteria for an acceptable response are satisfied, and if not otherwise
> directed by the operator or networking controller, the calling station ALE controller shall alert
> its operator that a correct response has been received, send an ALE acknowledgment (see figure
> A-31), enter the linked state with the called station (JOE), and unmute the speaker.

and, for the called station, in the same paragraph:

> Otherwise, the called station shall enter the linked state with the calling station ("SAM"),
> alert the operator (and network controller if present), unmute the speaker, and set a
> wait-for-activity timeout Twa.

A.5.5.3.5 Link termination ends the link with a frame concluded with TWAS ("TO JOE, TO JOE, TWAS
SAM"), after which each station "shall immediately mute and return to the available state", and
A.5.5.3.5.2 ends a link with no traffic within Twa. A.5.5.3.5 does not require an alert at the end.
MAIN shows the end anyway, so the operator sees the station return to the available state and why.
Two neighbouring paragraphs ask for the operator to be told of a call that did not link: A.5.5.3.3
("inform the operator of the rejected attempt") and A.5.5.2.3.3 ("alert the operator ... that the
calling attempt was unsuccessful"). MAIN's "ALE link failed" line covers a call placed here that
failed.

**What JITC tests.** The JITC MIL-STD-188-141B Conformance Test Procedures (n2ckh-library) put
A.5.5.3.4 and A.5.5.3.5 in **Subtest 35, Protocols** (Appendix C, C-35): Table B-1 references 135
(A.5.5.3.4) and 136 (A.5.5.3.5), both subtest 35. Table C-35.1 steps 5 and 6 are the procedure:
"Place an individual call from system A (callsign: A01) to system B (callsign: B01) ... Observe the
action of both radios during and after the call. Record observations. Verify that the radios use a
3-way handshake to link", then "With the stations in the linked state, manually terminate the link.
Observe the action of both radios during and after the link termination." Table C-35.1 lists step
5 and 6 for references 125, 126, 127, 130, 131, 133, 136 and 137, and lists 135 under step 16 (the
Twr measurement). Read here: steps 5 and 6 are where the alert at the link and the end are
observed; their result column names no alert. Table C-35.2 records the results against references
135 and 136.

**The lines.** Read from the core's `ale_calls` every 2 s, as BOOK reads it. Addresses and channel
labels only: the core sends no frequency.

| When | MAIN shows |
|---|---|
| a link this station placed is up | `ALE link up: <peer> (this station called) on <channel> (<service>) since <time>` |
| a link it answered is up | `ALE link up: <peer> (it called this station) on <channel> (<service>) since <time>` |
| a call placed here is calling | `ALE calling <peer> (this station called) on <channel> (<service>)` |
| the newest link ended | `ALE link ended: <peer> (<who called>) on <channel> (<service>) at <time>: <why>` |
| it failed (no response, a failure, or Twa) | `ALE link failed: <peer> (<who called>) on <channel> (<service>) at <time>: <why>` |
| none of these | `ALE link: none` (or why there is no ALE link control, or why the calls cannot be read) |

The end line is the newest end, from `calls` (`state` ended or failed, at `at`) or from `answers`
(`result` released or failed, at `at`), and is not drawn once a link newer than it is up. The time
and the reason are the controller's, from `status.ale.last`; the reason is shown only when it gives
one. "no call in progress" (the stage 6 Call panel) is not drawn while a link is up.

The core gives `at` on `calls` and `channel` on `answers` for these lines (the core's docs/api.md,
`ale_calls`). A core older than that shows no time on a placed call's end, and no channel on an
answered link's end.

**Tested.** `apps/gale-web/src/screens/main/link.test.tsx` (vitest): a placed link up and ended, an
answered link up and ended, both on MAIN against the stub core. T1's ALE case (`tools/agent_walk.py`,
`run_ale_case`) reads MAIN on both stand stations: the link up while A's message rides it, and the
end after the caller's TWAS (B's, the radio head's, since 2026-12-01), each confirmed by `ale_calls`. The ALE leg of choice 6 (`tools/ale_leg.py`)
reads MAIN on both kiosks the same way; the called station's end waits up to Twa past the TWAS.

## Channel access in s5066-node

Config (the node's table in `docs/s5066-node.md`): `ale = IPv4:PORT` (ale-link's control
socket), one `ale_peer = ADDRESS ALE-ADDRESS` per peer, and `ale_release_ms`.

- **Asking.** An S_UNIDATA_REQUEST for a peer with no ALE link waits in the node, which sends
  `LINK` for the peer's ALE address. On `LINKED` the waiting requests go on as any other: the
  first ARQ C_PDU starts the CAS-1 link (`docs/s5066-node.md`, "The link"), over the modem. On
  `FAILED` every request waiting for that peer is rejected, reason 3 "destination node not
  responding", and nothing goes to the modem. With no ale-link connected a request is rejected
  the same way at once.
- **Every D_PDU, with the modem.** With `modem` as the back end, the DTS puts in a
  transmission only D_PDUs for peers whose ALE link is up (`src/s5066_arq.h`, the per-peer
  gate). That covers what the node sends of its own accord: CAS-1 REQUEST, ACCEPTED, BREAK and
  BREAK CONFIRM, FULL RESET CMD and ACK, acknowledgements, WARNINGs, retransmissions, and DATA
  DELIVERY CONFIRM and FAIL. A D_PDU for a peer with no link waits, and the node sends `LINK`.
  On the called side, the link the far station made counts (`LINKED ... called`). On `LINKED`
  the D_PDUs go in the next transmission. On `FAILED` they are dropped as though they had gone
  out in a transmission lost on the air (`discard()`): ARQ data becomes outstanding and its
  answer wait starts, a FULL RESET CMD, REQUEST or BREAK waits for its answer, and
  acknowledgements, FULL RESET ACKs and CAS answers owed are forgotten, since the peer repeats
  what they answer. Recovery is then the 5066 protocol's own: retransmission, the CAS-1 and reset
  repeats, `link_tries`, `link_timeout_ms` and the restart recovery of "The link"
  (`docs/s5066-node.md`). Each retry that wants the air asks for a link again. The node logs each drop
  (`D_PDU(s) dropped unsent`) and counts them in its stopping summary. With no ale-link connected,
  or for a destination with no `ale_peer`, waiting D_PDUs are dropped the same way. The node never
  sends `LINK`, and never drops, while the modem is transmitting: ale-link would key over it.
  While stopping it does not ask, and a BREAK with no link up stays unsent. With the s5066-channel
  back end only client data waits, as before.
- **Activity.** The node sends `ACTIVITY` for a linked peer at most once a second while it has
  anything in hand with it (data or acknowledgements in flight, a transmission going out, a
  burst arriving) and for each D_PDU received from it. With the modem, anything in hand also
  means any D_PDU waiting to go to the peer and any answer awaited from it: a REQUEST or BREAK,
  a FULL RESET, data. Without that, Twa (30 s) ran out during the 32 s data transmission and
  its far decode, in the first run of the end-to-end test. A CAS-1 link that is made and idle
  is not activity, so Twa can end the ALE link under it; the BREAK after `link_idle_ms` then
  needs a new ALE link. Keep `link_idle_ms` under Twa (the tests use 5 s).
- **Release.** A link this node asked for is released (`RELEASE`, so ale-link sends TWAS) once
  the CAS-1 link to the peer has gone (after `link_idle_ms`, BREAK and BREAK CONFIRM), the DTS
  is idle with the peer, no transmission is going out, no burst is arriving, nothing waits, and
  `ale_release_ms` has passed. With the modem, "nothing waits" includes a D_PDU queued for the
  peer, such as the BREAK CONFIRM a node owes when the peer broke the CAS-1 link. A link the
  peer made is the peer's to release (its TWAS, or Twa). Data that arrives while a release is
  going out waits and asks again after `UNLINKED`. When the node stops, it releases the links
  it made.
- **One radio, two programs.** ale-link and m110_lan share the station's audio. With the
  modem back end the node holds the radio for the modem against ale-link: before it hands the
  modem a transmission it sends `HOLD` and waits for `HELD`; it ends the hold (`UNHOLD`) when
  the modem is quiet, `ale_tx_tail_ms` (1 s) after its last transmission was reported
  finished, and nothing more is ready to go. m110_lan reports FLUSHED up to 0.68 s before its
  audio has played out, hence the tail. So nothing ale-link sends, its own TWAS after Twa or a
  TWAS forced from outside included, keys over the modem, and the modem never keys over
  ale-link: `HELD` comes only once ale-link's own audio has left the air (plus
  `--out-latency-ms`). The node also hands the modem nothing for a peer until ale-link reports
  the link, and asks for a link, and releases one, only with the modem quiet. `HELD` also waits
  for a clear channel: no level over the floor (`--busy-db`) and no frame being received. The
  node's modem reports only 110A carrier, so the node cannot hear a far station's ALE frame.
  *Until 2026-11-25 (streaming receive) a hold was granted whatever the channel. With the
  streaming m110_lan the far node answers about 1 s after a burst ends. In
  `tests/test_s5066_ale.py`'s release-under-modem case, B's answer keyed over A's TWAS for 48
  blocks, because A's TWAS followed A's modem by 0.32 s (`docs/s5066-node.md`, "Measured,
  2026-11-25 (streaming receive)").* A round trip on
  the local control socket is added before each modem transmission. With an ale-link that
  answers `HOLD` with `ERROR`, the node logs it and keys the modem unordered, as before.
  *Until 2026-11-24 (radio prep) there was no hold: the node kept the two apart only by the
  order of LINK and RELEASE, and a TWAS that ale-link sent on its own (Twa), or one forced
  from outside, could key over the modem.* In the first run of the drop test a release sent at
  FLUSHED keyed ale-link 0.68 s (67 blocks) under the modem's last BREAK CONFIRM, and
  `ale_tx_tail_ms` was added for that. In the first run the acknowledgment's last 10 ms block
  and the modem's first overlapped; `--out-latency-ms` was added for that. The relay counts
  blocks with two programs of one station keyed (`overlap`).
- **Who keys first after LINKED.** The caller does. The caller learns of the link when its
  acknowledgment has left the air; the called station learns of it when it has found the
  acknowledgment's end, Tlww plus `end_ms` later (0.54 s measured), and the far modem's
  carrier is found 0.65 s after it keys (0.5 s of m110_lan's lead silence, then the preamble).
  So a called node that keyed at once would key over the caller's first transmission without
  hearing it. With the modem back end, on a link the far station made (`LINKED ... called`)
  the node keys nothing to that peer until a D_PDU from it has arrived, or
  `ale_called_wait_ms` (3 s) has passed with no carrier. The caller asked for the link because
  it had D_PDUs waiting, so it keys within milliseconds of its `LINKED`; the wait is used up
  only when it has not. On a radio the caller's start adds its transmitter's attack and the
  tuner, so 3 s leaves 2.35 s for those over the 0.65 s found here (inference: no radio has
  been measured). *Until 2026-11-24 (radio prep) both keyed as soon as they were told: in the
  drop run the caller's acknowledgements and the called station's held data went out together
  (390 deaf blocks, 8 retransmissions).*
- **Not held to the link.** Only new client data waits for an ALE link. What the node sends
  of its own accord (CAS-1 answers, acknowledgements, DATA DELIVERY CONFIRM, a BREAK) is not
  held: on the called side the ALE link is up by then, and if ale-link has dropped it (Twa) the
  node still answers. A station keyed with no ALE link up is the result in that case.
  *Superseded 2026-11-24 (ALE hold for every D_PDU): with the modem back end every D_PDU to a
  peer waits for an ALE link to it ("Every D_PDU, with the modem" above). With the s5066-channel
  back end the paragraph still holds.*

## Tests

```
cmake --build build --target ale-link ale_link_test s5066-node
build/ale_link_test                    # virtual time; --quick: 5 trials a point
python3 -I tests/test_ale_link.py      # two ale-links, real time; ALE_LINK_SNRS=10,0,...
M110_LAN=<modem build>/bin/m110_lan python3 -I tests/test_s5066_ale.py   # S5066_ALE_SNRS=10,...
```

- `tests/ale_link_test.cpp`: two controllers, each with its own modulator and receiver, on a
  simulated half-duplex channel at 8 kHz, in virtual time, 10 ms steps. White Gaussian noise,
  SNR in 3 kHz as `tests/make_ale_wav.cpp` gives it (peak 8000). Cases: the handshake at 10 dB
  (turnarounds within Twr and at the word phase, four-word frames, one call, LQA both ways and
  each side's report equal to the other's measurement), release (both sides unlinked, by
  `released` and by the TWAS); far station absent (two calls, `FAILED ... no response (2 calls)`
  at Twr + Tdrw + 150 ms after the last call's end, available again); Twa (B times out with no
  activity reported; its TWAS ends A's link); AMD in a call; extended addresses (7 and 14
  characters); a busy channel (the call waits for the traffic plus Twt; traffic that never stops
  fails the request after `busy_max_ms` with nothing sent); both stations calling at once; and
  the handshake success rate against SNR; and the hold (a station held for 15 s: its Twa runs
  out and its TWAS goes only when the hold ends; a hold asked during its own handshake is
  granted when the acknowledgment has left the air; a call to a held station goes unanswered,
  and its own call waits Twt after the hold).
- `tests/test_ale_link.py` with `tests/ale_station_relay.py`: two ale-link programs, the audio
  path of `tests/s5066_audio_relay.py` between them, in real time. Link and release at each SNR
  (both sides report LINKED with LQA both ways, turnarounds within Twr, frames of four words,
  both sides report UNLINKED); an absent station (A calls an address the far station does
  not hold: two calls, FAILED, and the far station never keys); and audio gaps
  (`test_audio_gaps`): link and release, repeated, first with each ale-link stopped (SIGSTOP)
  for 300 ms, 0.4 s into every frame it sends, then under a CPU load generator (busy Python
  processes, twice the cores, `ALE_GAP_LOAD_PROCS`) for 5 cycles (`ALE_GAP_CYCLES`). Each
  station's keyings in the relay's record must equal the frames its ale-link logged, each
  as long as its frame, and every cycle must link and release. `ALE_GAP_CASES=stall` or
  `=load` runs one.
- `tests/test_s5066_ale.py`: the two stations of `tests/test_s5066_modem.py`, each with an
  ale-link beside its m110_lan on the one audio path. The transfer (the ALE link, then CAS-1 and
  one 2048-byte U_PDU on SAP 3, ARQ, A to B, then the release), and the absent station (a peer
  whose ALE address nobody holds: the request rejected, reason 3, no CAS-1 call, nothing on the
  modem, the far station silent). Then the drop: the transfer with `max_tx_ms` 12000, and once
  A's first data transmission has left the air the test sends `RELEASE TSA` to ale-link B, which
  sends TWAS at once (a far TWAS, as A sees it). The U_PDU must still arrive exact, a node must
  ask for a link for its own D_PDUs, and a new link must be made. In the transfer and the drop,
  every modem keying in the relay's record must start between a `LINKED` and the next
  `UNLINKED` of its station's ale-link, as ale-link logs them with its own wall clock ("keys
  outside a link", which must be 0), and no block may have a station's modem and ALE keyed at
  once. The relink case (`test_relink_both_ways`): each round, A sends a 300-byte U_PDU to B,
  and once ale-link B reports A's call (`CALLED`), B's client sends one to A, which node B holds
  for the link being made; so at `LINKED` both stations have data waiting. Both U_PDUs must
  arrive and the link be released, every round, for `S5066_ALE_RELINKS` rounds (5), and no
  block of the whole run may have both stations keyed at once (the relay's
  `both_keyed_blocks`). The release-under-modem case (`test_release_under_modem`): once A's
  modem is keyed for its first data transmission, the test sends `RELEASE TSB` to ale-link A
  as a client of its own; A's TWAS must key only after that transmission has ended, with no
  `overlap` block, and the transfer must complete. Start-up waits for m110_lan's `ready:` line
  and never connects to its DTE port (`docs/s5066-node.md`, "Tests"), and each case requires
  a clean start-up.
- `tests/ale_station_relay.py`: `s5066_audio_relay`'s relay with more than one program per
  station: their transmit blocks are summed, the station is keyed while any gives audio, and
  every program of the station gets the receive audio. Blocks in which two programs of one
  station gave audio are counted (`overlap`). Each program's keying is recorded with its wall
  time (`port_key_events`).

## Measured, 2026-11-24

All on one host (Saga, 6 cores, load average 3.0 to 8.4 during the runs), from a fresh build
(`build-s5066-ale-fresh`) of this branch, with m110_lan from the modem repo's `origin/master` at
a9ca0e8, extracted with `git archive` and built out of tree into this repo's git-ignored
`local/modem-build`. One run each unless a count is given. Times are to the relay's 10 ms
blocks in the real-time tests, and to the 10 ms step in the virtual-time test.

**The handshake, virtual time** (`build-s5066-ale-fresh/ale_link_test`, 10 dB):

| what | measured | limit used, and its source |
|---|---|---|
| call, response, acknowledgment on the air | 1568 ms each (4 words) | 4 Trw |
| request to the call on the air | 0 ms: both had listened 3 s already | Twt 2 s, time already spent listening counts (A.5.4.7.1) |
| end of the call to the start of the response (B's turnaround) | 802 ms | Twr 10 Tw = 1306.7 ms (Annex B); word phase 2 Trw = 784 ms |
| end of the response to the start of the acknowledgment (A's) | 802 ms | the same |
| the call's last word decoded after it ended | 12 ms | (the 10 ms step and the decoder) |
| request to A linked; to B linked | 6310 ms; 6870 ms | NOTE 2 of A.5.5.3.4: "a typical one-to-one scanning call three-way handshake takes between 9 and 14 seconds"; this is a single-channel call, with no scanning call |
| end of the acknowledgment to B linked | 562 ms | Tlww 392 ms + 150 ms end allowance + the step |
| release to A unlinked; to B unlinked | 1180 ms; 1740 ms | the TWAS frame, 1176 ms (3 words) |
| far station absent: request to FAILED | 9410 ms, 2 calls | |
| last call's end to FAILED | 2252 ms | Twr + Tdrw + 150 ms = 2241 ms, + the step |
| channel busy 6 s (20 dB over the noise): end of the traffic to the call | 2290 ms | Twt 2 s, the 300 ms hang of the level detector |
| channel never free: request to FAILED `channel busy` | 10000 ms | `busy_max_ms` 10 s in the test |

The 18 ms over 784 ms in each turnaround is the decoder's latency and the 10 ms step: the word
phase is taken from the word end as decoded, not as sent.

**Handshake success against SNR, virtual time** (20 trials a point, seeds 100 to 119; SNR in
3 kHz as `tests/make_ale_wav.cpp`; linked means both sides report the link; a trial allows the
two calls):

| SNR dB | linked | calls | mean request to A linked |
|---|---|---|---|
| 10 | 20/20 | 20 | 6310 ms |
| 0 | 20/20 | 20 | 6310 ms |
| -3 | 20/20 | 20 | 6310 ms |
| -6 | 18/20 | 21 | 6625 ms |
| -9 | 0/20 | 40 | - |

For comparison, the receiver's own word scores (T3, same synthetic signal): 462/480 words at
-6 dB, 331/480 at -7 dB. A handshake needs all three frames read, each from its words.

**The handshake, real time** (`tests/test_ale_link.py`, two ale-link programs and the relay;
from the relay's keying record):

| SNR dB (measured) | request to A linked | to B linked | turnaround B | turnaround A | ack end to B linked | LQA A rx, A tx, B rx, B tx (BER/SINAD) | release to B unlinked |
|---|---|---|---|---|---|---|---|
| 10.0 | 6.31 s | 6.84 s | 0.788 s | 0.790 s | 0.545 s | 0/11, 0/11, 0/11, 0/11 | 1.73 s |
| 0.0 | 6.31 s | 6.84 s | 0.790 s | 0.790 s | 0.542 s | 0/4, 0/4, 0/4, 0/4 | 1.73 s |
| -3.0 | 6.32 s | 6.85 s | 0.790 s | 0.790 s | 0.542 s | 1/2, 0/2, 0/2, 1/2 | 1.73 s |

Each frame was 1.57 s on the air (four words); the TWAS frame 1.18 s. Far station absent
(10 dB; the far station holds another address): FAILED, `no response (2 calls)`, 9.42 s after
the request, 2.25 s after the second call ended; the far station never keyed and reported no
CALLED. SINAD here is openALE's per-word Goertzel figure, which reads about 1 dB over the 3 kHz
SNR at 10 dB and 4 dB at 0 dB: it is not a calibrated SINAD (inference from these three points).

**ALE + 5066, end to end** (`tests/test_s5066_ale.py`; 600S, node timers as the modem test,
`link_idle_ms` 5000, `ale_release_ms` 0; times from the S_UNIDATA_REQUEST):

| SNR dB (measured) | ALE link up (node A) | B told | CAS-1 set-up done | indication | confirm | bps | release sent | A unlinked | B unlinked | tx A/B | retx | waits expired | lost bursts | overlap |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 10.0 | 6.31 s | 6.84 s | 20.73 s | 64.83 s | 68.94 s | 238 | 82.19 s | 83.39 s | 83.92 s | 8/5 | 0 | 0 | 0 | 0 |
| 6.0 | 6.31 s | 6.84 s | 20.71 s | 65.43 s | 69.53 s | 236 | 82.98 s | 84.19 s | 84.72 s | 8/5 | 0 | 0 | 0 | 0 |

The CAS-1 REQUEST went to the modem within 10 ms of the ALE link (6.31 s). In both runs the
U_PDU arrived exact and once, and A's confirm came after B's indication. The ALE frames were
4.32 s of A's air time (call, acknowledgment, TWAS) and 1.57 s of B's (response); no block had
the modem and the ALE controller of one station keyed at once, and neither node logged a burst
lost (m110_lan raising carrier on the ALE audio would have shown as one). The release was sent
13.3 and 13.5 s after the confirm: `link_idle_ms` 5 s, then the BREAK and its CONFIRM over the modems.

Against `tests/test_s5066_modem.py` in the same session, from the same build, no ALE: CAS-1
set-up 14.2 to 14.8 s and confirm 62.3 to 65.5 s from the request (clean, 10 and 6 dB). From the
ALE link to the confirm took 62.6 and 63.2 s here: the ALE link adds its own 6.3 s and nothing
measurable after it (inference from one run a point).

Far station absent (10 dB; node A's peer 0x103 maps to an ALE address nobody holds): the client
had S_UNIDATA_REQUEST_REJECTED, reason 3, 9.42 s after its request; ale-link A made 2 calls;
there was no CAS-1 call and nothing on the modem; the far station did not answer.

**Every D_PDU held to the link, 2026-11-24** (`tests/test_s5066_ale.py`, fresh build `build/` of
branch `fix/s5066-ale-hold-replies`, m110_lan as above; the test host with load average 10 to 14 from other
work; the relay produced 0 late blocks in each run; one run each; times from the
S_UNIDATA_REQUEST):

| case | ALE link up | far TWAS forced | A, B unlinked | first ask for own D_PDUs | new link (who called) | indication | confirm | modem keys A/B | outside a link | past a link's end | overlap | tx A/B | retx | waits expired | deaf blocks |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| snr-10 (no drop) | 6.32 s | - | - | - | - | 69.90 s | 74.10 s | 5/4 | 0/0 | 0/0 | 0 | 8/5 | 0 | 0 | 0 |
| drop, 10 dB | 6.31 s | 35.76 s | 37.49 s, 36.97 s | 40.15 s (B) | 46.5 s (B) | 133.48 s | 137.69 s | 9/7 | 0/0 | 0/0 | 0 | 13/13 | 8 | 2 | 390 |

In the drop case B's modem was still decoding A's first data burst when the TWAS went. B's
acknowledgements then waited 3.2 s for the decode, asked for a link, and went in B's first
transmission once B's call had made it. The least time from a station's `LINKED` to a modem
keying after it was 7.8 ms (A) and 14.9 ms (B): every keying followed its link, with that
margin. Neither node dropped a D_PDU (`dropped unsent` 0/0), because the new link did not fail.
The drop on a failed link (`discard()`) is exercised only in virtual time
(`tests/s5066_dts_test.cpp`, `gated`: 5 D_PDUs dropped, the transfer confirmed at 62.9 s).

The 8 retransmissions and 390 deaf blocks are one collision after the new link, as the relay's
record shows. B made the link and keyed its acknowledgements at once, and A's ale-link reported
the link to A about 0.5 s later (the end of B's acknowledgment found, Tlww + 150 ms). A's node
then keyed its held data before its modem had found B's carrier, so each modem missed the
other's burst, and the 5066 timers recovered. Each station keyed inside its own link. That a
newly linked pair may key at once is a 5066 channel-access matter that this change leaves as it
was. NOT DETERMINABLE from one run: how often it happens.
*2026-11-24 (radio prep): fixed: the caller keys first ("Who keys first after LINKED"); 0
blocks with both stations keyed over 5 link-ups, and 0 deaf blocks in the drop case.*

The transfer with no drop took 74.1 s to confirm here and 68.9 s in the run of the table above.
From these runs, NOT DETERMINABLE whether the difference is the load (10 to 14 here, 3 to 8
then) or the change: the CAS-1 set-up differed by 0.6 s, the indication by 5 s, and nothing in
the change acts between the link and the confirm when no link drops (the gate is open
throughout). A repeat at the earlier load would answer it.

At the end of the drop case, B made the new link, so B released it (TWAS at 153.6 s). Its audio
had a 10 ms gap at 154.70 s in the relay's record: ale-link B's output keyed, unkeyed for one
block, and keyed again. A decoded `TO TSA, TO TSA` and not the TWAS word. So A kept the link
until Twa (30 s), and then sent its own TWAS. Inference: ale-link B's audio pipe ran short
under the load. ale-link was not changed here.
*2026-11-24 (radio prep): the inference held. A 300 ms stop of ale-link inside a frame broke
it every time with the one-page pipe and never with a whole frame in the pipe ("Measured,
2026-11-24 (radio prep)").*

In the first run of the drop case, `RELEASE` went at m110_lan's FLUSHED and ale-link keyed for
0.68 s (67 blocks) under the modem's last BREAK CONFIRM. `ale_tx_tail_ms` (1 s) was added for
that, and the runs above had 0 overlap.

## Measured, 2026-11-24 (radio prep)

Before the dummy load (stage 6a), four keying defects found in the runs above were fixed: the
called station keyed over the caller right after a new link, ale-link's own TWAS was not
ordered against the modem, a TWAS lost 10 ms of its audio under load, and the modem test's
start-up probe could turn a node away. Fixing the first exposed a fifth, in CAS-1: two calls
that crossed lost the called node's data. All on one host (Saga, 6 cores, load average 18 to
29 from other work during the runs), with m110_lan from the modem repo's `origin/master` at
a9ca0e8, built out of tree into `local/modem-build`. "Baseline" is this branch's base, the
merge before this work, built and kept apart; the rest is a fresh build of this branch's tip
(`build-s5066-radio-fresh`). Counts are of the relay's 10 ms blocks.

| defect | test | baseline | this branch |
|---|---|---|---|
| called station keys over the caller after LINKED | `test_relink_both_ways`, both stations with ARQ data at the link-up | 1 link-up: 2510 blocks with both stations keyed, 3239 deaf; both CAS-1 REQUESTs collided 9 times and both U_PDUs were rejected, reason 3 | 5 link-ups: 0 blocks with both keyed (0 in the link-up windows, 0 in the whole rounds), 0 deaf, 0 retransmitted; all 10 U_PDUs confirmed |
| ale-link keys while its modem is keyed | `test_release_under_modem` (a RELEASE sent to ale-link A 1 s into its modem's 14 s data transmission) | the TWAS keyed 1.0 s after the RELEASE, 13.1 s before the modem's transmission ended: 118 `overlap` blocks | the TWAS keyed 0.32 s after the modem's transmission ended (the hold ends `ale_tx_tail_ms` after FLUSHED): 0 `overlap` blocks; confirmed at 93.3 s |
| gaps in ale-link's frame audio | `test_audio_gaps`, stall: ale-link stopped 300 ms, 0.4 s into each of its frames, 3 link-and-release cycles | 12 stalls: 12 frames reached the relay as 25 keyings (13 gaps; one with no stall, from the load alone) | 12 stalls: 12 keyings, each its frame's length: 0 gaps |
| | `test_audio_gaps`, load: 12 busy processes (twice the cores), 5 cycles, load average 28.9 | not run | 20 frames, 20 keyings, each its frame's length: 0 gaps |

In the relink rounds the caller keyed its CAS-1 REQUEST 7 to 19 ms after its `LINKED`, and the
called station 3.72 to 3.88 s after its own, each time on the caller's REQUEST arriving
(`the caller has transmitted`), never on the 3 s wait: its REQUEST arrived 3.21 to 3.37 s after
the called node was told of the link (inference: the caller keys about 0.5 s before the
called node is told, its 25-byte burst at 600S was FLUSHED 2.6 s after it was handed over,
and the far decode follows). The CAS-1 calls crossed in all 5 rounds: B withdrew its own
REQUEST, still queued, every time, so A never saw it; one CAS-1 link each round at each end,
nothing rejected. The drop case of the transfer test, with the same build: 0 deaf blocks and 0
retransmissions, against 390 and 8 in the run of "Every D_PDU held to the link" above, and the
new link was called by B. The modem keyed only after `HELD`, which came 0
to 10 ms after `HOLD` (80 holds in the five cases of the fresh run).

On the way, two runs of the relink case failed for reasons of their own, recorded here because
they bear on the radio:

- **Crossed CAS-1 calls lost data.** With both nodes having ARQ data, both called CAS-1 at the
  link-up. With the collision fixed both REQUESTs got through: each node accepted the other's
  and then got ACCEPTED for its own, so each was caller and called, and each sent a FULL RESET.
  B's data had gone out with its ACCEPTED, and A's FULL RESET then rejected it, reason 3. Fixed
  in CAS-1 (`docs/s5066-node.md`, "Crossed requests" and "The called end waits for the
  caller's reset"); unit tests in `tests/s5066_dts_test.cpp`.
- **A turn lost to a slow decode.** In one run with the modem test's 5 s waits, 357 blocks
  (3.57 s) had both stations keyed, 36.8 s after the link: m110_lan A took 12.7 s from carrier
  to decoding a 392-byte burst on the loaded host, B's REQUEST wait (5 s of quiet at B) ran
  out meanwhile, and B keyed its repeat 0.35 s after A had keyed its answer, inside the 0.65 s
  before a far modem finds a carrier. The relink case now runs with 15 s waits
  (`link_wait_ms`, `ack_wait_ms`) so that it measures the link-up. The same class of failure,
  a wait that runs out while the far modem is still decoding, is what failed the modem test at
  load 21 (`docs/s5066-node.md`, "Tests"). No change here addresses it: a 5066 wait cannot see
  the far modem's decode.

**Not measured; inferred or not determinable:**

- On a radio, the turnaround adds the transmitter's and receiver's delays and the tuner (Ttd,
  Trd, Tt); 790 ms leaves 517 ms of the 10 Tw Twr for them, and none of the 5 Tw "fast equipment"
  figure (653 ms), which is below the 2 Tlww (784 ms) in Annex B's own formula. Which of Annex
  B's figures a given far station uses is NOT DETERMINABLE here.
- Interoperation with another vendor's 2G ALE: not run. The frames follow the text of 141D as
  read; the figures that show them could not be read (see "Sources").
- Two links at once, and a call arriving during a transfer: built (the controller keeps a link
  table and answers calls while linked), not run end to end.

## Individual LQA polling

MIL-STD-188-141B Appendix A §A.5.6.3.4 refers to MIL-STD-187-721.
MIL-STD-187-721D (1 March 1999) §5.4.3.1 describes an individual,
single-channel poll with a report request in the call, a report and
request in the response, and a report in the final acknowledgment.
The acknowledgment can end the link. Here it uses TWAS, so neither
controller admits payload on the poll.

Set `ale-lqa-poll=yes` in `gale-rx.conf` on the participating 2G
stations. An operator's controller claim with `to` and `lqa_poll:true`
runs the poll. Its frames use the ordinary claim and keying checks.
The answer remains under the called station's existing ALE answer
grant. An incomplete exchange fails. A successful `POLLED` outcome
carries both measurements, feeds channel ranking, and releases the
claim. The daemon's local command is `POLL ADDR [SCAN MS]` with
`--lqa-poll`.

The core passes the poll's measurement through `ale_calls` (`lqa`, both
ways), and the controller's LQA store (`ale.lqa`). BOOK shows a finished
poll as a poll, not as an ended call: "LQA poll on CH (service): heard here
BER n, SINAD n dB; heard at ADDR BER n, SINAD n dB", and the called
station's BOOK shows the poll it answered the same way. BOOK's pick offers
a poll only on a named channel of the service: a poll measures one channel,
and neither the radio's channel as now nor the best channel by LQA names
one before the y. With polling or choice by LQA advertised, the pick shows
the stored LQA with the station beside each channel. With choice by LQA on,
the store leaves out an entry older than `ale-lqa-max-age-s`, as the ranking
does, so the pick shows "none stored" for it.

## Not done, and what is not known

- **A radio.** No CAT, no PTT, no tuner (Tt), no transmitter attack time: stage 6a and 6b.
  Twr's propagation and equipment terms (Tp, Ttd, Trd, Tta) are 0 here but for the pipes.
- **Scanning and channel selection.** ale-link places a scanning call ("The scanning call"), and scans
  nothing itself: the station's scanner hears a call and the station controller moves a transceiver to it. No
  sounding, multi-station polling, or automatic retry on the next channel after no response. Individual
  LQA polling, channel selection by LQA, and BOOK's display of both are built ("Individual LQA polling"). There are no net, group, star or AllCall calls, no slotted
  responses, no quick-ID, no CMD other than LQA and AMD (no DTM, DBM, power control, time).
- **Timing from the WWV clock** (stage 6 asks for it). Timing here is the host's monotonic clock
  and the audio sample count.
- **Fading, multipath, frequency offset, a real HF channel**: the relay has AWGN only.
- **The modem hearing ALE.** m110_lan's preamble detector ran on the ALE audio at 10 and 6 dB
  and raised no false carrier in these runs (the nodes' lost-burst counts below); at lower SNR,
  or on another modem, NOT DETERMINABLE from these runs.
- **141B section numbers**: see "Sources".
