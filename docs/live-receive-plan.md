# Live receive on every radio: the plan (stage 4, Radio)

**Layers:** Physical (the radios, their audio, the ALE and data modems) and Data link (the ALE
sublayer, the 5066 node, the link controller). What reaches the Network layer is named where it
crosses. **Status:** a plan. Nothing in it is Alex's design except where his words or the roadmap
are quoted. Where a line rests on neither his words, the roadmap nor a standard, it says
**Proposal**. Section 6 marks every choice still open as the coordinator's engineering choice or
Alex's, with the reason.

Sections: 1. what Alex asked; 2. what the standards require; 3. the receive paths today, with the
lag measured; 4. how live receive fits the layers; 5. recorded decode on a big brain; 6. choices
still open, and whose; 7. work items by layer; 8. where the sources disagree; references.

## 1. What Alex asked

ROADMAP record, 2026-11-29 18:09Z, as relayed by ymir-har-coordinator-1129-0831 [1]:

> "the 'recording' was intended to be for nets and dev/debug it's fine to keep recording and its
> intended activity but this need to work realt time if you look at the specifications which i
> have repetedly reminded you of youl see that 5066(?) requires the appliance to decode in near
> real time."
>
> "note, this aplites to the entire appliance so does the 897D have the same path, and remember we
> are mantaining strick hf network layering topology so the devices remain interchangable or
> divided at the same places in the api"

Asked where it goes: *"the anser is either in the road map, or we need to research our stanag
documents and crete the plan."* Stage 4 carries it as a *Radio* item: each radio's receive audio is
decoded in near real time, ALE and the 110A modem; the FT-897D and the 857Draws unit are included
and the RSP2 scanner is "one more radio, not a special case"; the recorder "stays beside the live
path, for nets and debug, and is never in the receive path" [1, section 7 stage 4].

ROADMAP record 18:13Z [1]: *"right and note that the 'big'brain' idea for minin or another compute
server could be the engine for processing the recording to keep from bogging the appliance's
host"*. Section 5 plans it.

## 2. What the standards require

Read from text extractions of the PDFs in `/home/rayven/msc-handoff/standards/` [2]-[9], [14],
[15]. Page numbers are the printed page, or the PDF page where the extraction shows none.

The phrase "near real time" appears in none of the documents read. The requirement follows from
the windows below. Each is counted from the end of a transmission the receiver must already have
read, so a receiver that decodes after the fact can meet none of them. 141B makes the receiver's
independence explicit: Table A-V's ALE operational rules [2, p.64] start "Independent ALE receive
capability (in parallel with other modems and simular audio receivers) (critical)" and "Always
listening (for ALE signals) (critical)", and A.5.5.1 [2, p.122] says the controller's capability
to be "always listening" "shall not be impaired".

### 2.1 MIL-STD-188-141B, Appendix A (2G ALE)

| Figure | Where | Number | What it puts on receive |
|---|---|---|---|
| Word time Tw; redundant word Trw | [2] Table A-XV, p.125 | Tw = 130.67 ms; Trw = 3 Tw = 392 ms | The unit of every window below |
| Propagation Tp | [2] Table A-XV, p.125 | 0 to 70 ms each way | 2 Tp, up to 140 ms, comes out of the same windows as the radios' delays |
| Last word wait Tlww | [2] Table A-XV, p.125; A.5.5.3.2, p.128 | Tlww = Trw = 392 ms | The called station starts its response after the end of the call plus Tlww. To start it on time, the receiver must see the end of the call as it happens |
| Wait for reply Twr | [2] Table A-XV, p.126; Annex B, pp.223-224 | Table A-XV: Twr = Ttd + Tp + Tlww + Tta + Trwp (if not first) + Tld + Tp + Trd. Annex B writes "T1ww + T1ww" (section 8). Annex B's examples: 5 Tw (653.3 ms) fast equipment, 7 Tw (914.7 ms) slower, 8 Tw (1045.3 ms) fast if not first, 10 Tw (1306.7 ms) slower if not first | As caller, our receiver must detect the start of the reply within Twr of our transmission's end (A.5.5.3.1, p.127). As called station, our response must start inside the caller's Twr |
| Turnaround Tta | [2] Table A-XV, p.126; Annex B, p.223 | Tta = Trd + Tdek + Tenk + Ttc + Ttk + Ttd. "Tta = 0 for new, fast equipment, or = 2 Tw = 261.33 ms estimated allowance for old slower equipment" | **The receive budget.** The responder's receive delay (Trd) and decode (Tdek) share this allowance with its encode and keying (Tenk, Ttc, Ttk, Ttd) |
| Detect redundant word Tdrw; detect signaling Tds | [2] Table A-XV, p.126 | Tdrw = 784 ms; Tds ≤ 200 ms | The reply must be found within Tdrw after its start |
| Late detect Tld | [2] Table A-XV, p.126 | Tw = 130.67 ms | The caller's allowance for a late detection at the called station |
| Star calling turnaround | [2] Table A-XV, p.126; Annex B, p.224 | Tta + Tt ≤ 1500 ms for standard slots, 2100 ms for slot 1, 360 ms for slot 0 | Slotted responses to net and group calls carry their own turnaround limits, tune time included |
| Ping-pong window | [2] A.5.5.3.4 NOTE 1, p.131 | The acknowledgment is told from a new call only by arriving within Twr | A late receive does worse than miss. A late acknowledgment reads as a new call and draws a new response |
| Wait for activity Twa | [2] A.5.5.3.4, p.130; A.5.5.3.5.2, p.131; Table A-XV, p.126 | Typically 30 s | A link drops after Twa with no traffic sent or received. Traffic heard more than 30 s late ends a link it should have kept |
| Scan rate and dwell | [2] A.4.2.1, p.55; Table A-XV, p.125 | Scan rates of 2 and 5 channels per second; Td(5) min = 200 ms, Td(2) min = 500 ms | A scanning receiver decides "ALE here" within a dwell of 200 or 500 ms. This applies to any radio that scans |
| Scanning call; handshake | [2] A.5.5.3.1, p.127; A.5.5.3.4 NOTE 2, p.131 | 2 Trw per scanned channel; a one-to-one scanning handshake "takes between 9 and 14 seconds" | The whole handshake is seconds long. A decode queue measured in minutes (section 3) misses all of it |
| Listen before transmit Twt | [2] A.5.4.7, A.5.4.7.1, p.122; Table A-XV, p.126 | At least 2 s; 2 Trw (784 ms) on an ALE-only channel. Time already spent listening counts | Before every key, the transmitting radio's own receive path must say live whether the channel is busy |
| Occupancy detection | [2] A.4.2.2, Table A-I, p.55 | ALE, 188-110 serial tone, STANAG 4529 and 4285: P 0.80 at 0 dB and 0.99 at 6 dB SNR **in a 2.0 s dwell**; SSB voice 0.80 at 6 dB, 0.99 at 9 dB; false alarm ≤ 1 %. A.4.2.2 is marked "not tested (NT)" | The figure for the detector behind listen before transmit, at a 2.0 s dwell only. No figure is given for 784 ms |
| Interleaver turnaround | [2] Appendix E, p.495 | "Each link turnaround consumes at least three interleaver times" (with the 4.8 s interleaver, at least 43 s added to a three-way handshake) | Turnaround is already long at the waveform. Receive lag adds to it in full |

**What the ALE budget leaves today** (inference, arithmetic from the figures above and
`docs/ale-link.md` [13]):
- Against a caller using 7 Tw (914.7 ms) on a first transmission, Table A-XV gives
  Ttd + 2 Tp + Tta + Trd = 914.7 − 392 − 130.7 = 392 ms. With Tta at the 261.3 ms allowance,
  130.7 ms is left for the caller's Ttd and Trd and both Tp. At the full 2 Tp of 140 ms that is
  already overspent, so the standard's own examples leave no slack at the longest propagation.
- ale-link times its word phase from Annex B's "Tlww + Tlww". Its measured end of call to start of
  response is 802 ms, in virtual time with no radio ([13], lines 139-141 and the table at line
  350). Against the same 7 Tw caller that leaves 914.7 − 802 = 112.7 ms for Trd + Ttd + 2 Tp of
  both stations. Har's receive chain alone is about 105 ms (section 3.3). ale-link says itself that
  the 5 Tw figure cannot be met ([13], lines 517-520).
- The four Annex B examples hold only with Tlww counted once: 3 Tw (Tlww) + 1 Tw (Tld) + 1 Tw (Ttd,
  Tp, Trd) = 5 Tw; + 2 Tw (Tta) = 7 Tw; + 3 Tw (Trwp) = 8 and 10 Tw. With Tlww twice the smallest is
  8 Tw, and 5 Tw could never be met. So the doubled term is likely an Annex B typo, and ale-link's
  word phase should follow Table A-XV: a response about 392 ms plus the decoder's end allowance
  after the end of the call, not 784 ms.

### 2.2 STANAG 5066 (Annexes A, B, C, D, G, H, version 1.2)

| Figure | Where | Number | What it puts on receive |
|---|---|---|---|
| EOT | [4] Annex C, C.3.2.3, pp.C-9 to C-10 | The number of half-second intervals left in the transmission "from the beginning of the current D_PDU including sync bytes" (C.3.2.3 (2)), rounded up. A half-duplex node "shall (3) not make a transmission during a transmission by another node (i.e., before the EOT expires)". Up to 127.5 s ([4] C.3.2.3 (7); [6] H.3.1) | EOT counts from the start of the D_PDU on the air, not from when the receiver decodes it. A receiver that knows the sample time of that start only has to decode the D_PDU before its EOT runs out, and can then time its own turn exactly. The binding limit is the ARQ waits below, not EOT |
| C_PDU reception window | [4] Annex C, C.3.10 (the NON-ARQ, type 7, D_PDU), p.C-36 | "the maximum remaining time in units of half (1/2) seconds relative to the start of the D_PDU during which portions of the associated C_PDU may be received". The receiver uses it "to determine when to release a partially received C_PDU" | Counted from the D_PDU's start like EOT, so it is applied from the start's sample time. It is a field of the non-ARQ D_PDU, which carries 5066's broadcast (non-ARQ) traffic |
| Link turnaround | [4] C.3.2.3, p.C-9 | Defined as "time between the end of a transmission by one node and the start of a transmission by another node"; EOT is there "to minimize collisions and the link turnaround time" | No number. Receive lag adds to every turnaround |
| ARQ timers | [4] C.6.2 (g), p.C-69; C.6.4 (DRC), p.C-79 | Only counts are given: the maximum window "shall (8) equal 128"; DRC "Timeouts shall (10) be set to allow a number of retransmissions", default 3 | **ARQ timeout values: NOT DETERMINABLE** from Annex C v1.2. Our own node's measured values stand in (below) |
| Physical link set-up and break | [3] Annex B, B.3.2.1 step 1 b-c (PDF p.13), B.3.2.2 step 1 b (PDF p.15) | A timer "greater than or equal to the maximum time required by the Called Node to send its response", configurable | No number. The far node's receive lag is part of its "time to send its response" |
| Hard link terminate, soft link | [5] Annex A, A.3.2.2.3, p.A-68; A.1.1.1, p.A-2 | A "configurable maximum time-out period"; the soft link time-out is "configurable and implementation-dependent" | No number |
| DTS to modem interface | [14] Annex D, p.D-1 (mandatory) | "a synchronous serial digital data interface"; the DTS "shall (5) be hosted in a Data Terminal Equipment (DTE)"; the DTE's input clock comes from the DCE | The standard's seam between the 5066 node and the data modem (section 4.1). Our node reaches m110_lan over 110D Appendix A by TCP, not a synchronous serial line: a departure (4.5) |
| D_PDU size and air time | [6] Annex H, H.3.4, p.H-3 | 1023 bytes is 109 s at 75 bps; 100 to 400 bytes advised for poor channels | Long D_PDUs make long transmissions. A receiver that falls behind real time trails further with each one |
| Waiting times at other rates | [7] Annex G, G.3.5, p.G-4 | To be "determined with allowance for the greater range in data rates" | No number |

**The 5066 numbers that exist here are our own.** `docs/s5066-node.md`, "Timers on this path" [10],
lines 494-497: the quiet a wait must cover includes "the far modem's last block (decoded 0.29 to
0.46 s after our signal ends, and 0.85 to 0.98 s under the 3.4x load below)". Measured with
`rx_guard_ms` 1500, the quiet was 2.33 to 3.63 s, and `ack_wait_ms = 6000` (600S, 0.6 s
interleaver) leaves 2.4 s spare: four more 0.6 s spans of lag in the far decoder. A long interleaver
needs about 10500 ms (inference there, not run). "That holds while the far decoder keeps up with
real time." So at today's timers the 5066 receive budget is **lag beyond real time ≤ about 2.4 s
at 600S**. Before streaming, a decode after the burst made the wait grow with the burst
(`ack_wait_tx_pct = 100`, 37 s after a 32 s burst), and a far decode of up to 0.89 times the burst
broke runs [10]. The JITC STANAG 5066 test procedures (April 2004) [15] keep the time-outs
configurable as well ([15], for example the DRC time-out rows).

### 2.3 MIL-STD-188-110B (serial tone, which supersedes 110A) and 110D

110B's cover says it supersedes MIL-STD-188-110A [8, p.1]. The 110A serial-tone waveform is 110B
section 5.3.2.

| Figure | Where | Number | What it puts on receive |
|---|---|---|---|
| Sync preamble | [8] 5.3.2.2.1, p.30 | 0.6 s (zero and short interleave), 4.8 s (long) | The receiver has the preamble's length to sync. It must be listening live when the burst starts, or catch a later segment (next row) |
| Preamble segments | [8] 5.3.2.3.7.2.1, p.42 | Three or twenty-four 200 ms segments, each counting down to the data | A live receiver that misses the start can still sync on a later segment and know where the data starts |
| Interleaver span | [8] 5.3.2.3.4, p.37 | 0.0, 0.6 or 4.8 s of bits per block | A decoder cannot release a block before its whole span is in. So the waveform's own floor on receive latency is one interleaver span (inference). m110_lan releases each block "once the next block is in" [10] |
| EOM | [8] 5.3.2.2.3, 5.3.2.3.1, p.34 | 32 bits, 4B65A5B2 | The end of message is in the data. The receiver knows the burst ended only once it has decoded that far |
| Transmit override | [8] 5.3.1.4.4, p.27 | In half duplex, data to send overrides reception, unless CTS is held "until a reception in progress is complete" | The modem's receive state decides when the station may key, so the modem has to run live |
| ALE before data | [8] 5.3.2.2.1 c, p.30 | With ALE, CTS is held "until radio link confirmation" | Data follows an ALE link on the linked channel |
| Cannot acquire while decoding | [8] Appendix C, C.5.4.5, p.110 | "a modem is not able to acquire a new transmission while it is attempting to demodulate and decode data" | Written for the high-rate waveform, and true of any single receiver: one that runs behind misses the next transmission |
| Acquisition performance | [8] Appendix C, C.6.2, p.112 | "Not yet standardized." | No figure |

**MIL-STD-188-110A and MIL-STD-188-110D: NOT DETERMINABLE.** Neither is in the library. 110D
Appendix A, the modem's control and data interface the roadmap requires [1, section 3.4], is known
here only through m110_lan's implementation [10]. A copy of 110D would let its latency or timing
clauses, if it has any, be read.

### 2.4 MIL-STD-187-721D (the layers)

The "Functional hierarchy of an automated HF station" [9, foreword item 7, PDF p.4] puts the
**data modem, the ALE modem and the transceiver in the Physical layer**. FEC, linking protection,
the ALE frame (selective calling), the other data protocols, channel selection, link establishment
and termination, data transfer and LQA are in the **Data link layer**. Route selection, linking
selection, connectivity and message passing are in the **Network layer**. 4.1 (p.6) names the data
link sublayers: FEC, protection, ALE. 4.14 (p.15) makes the Physical layer "serial-tone HF data
modems in accordance with MIL-STD-188-110 and HF radios in accordance with MIL-STD-188-141".

**187-721D gives no receive timing: NOT DETERMINABLE there.** Its measure of a message's effective
rate runs to the final ACK's arrival, Tf (5.5.2.2, p.34), so receive lag counts against it in full.

### 2.5 The budget, in one place

**Proposal:** the targets are drawn from the figures above; no standard states them as receive
limits in these words. "Sample time" is the time stamped on the audio sample at the reader, so a
decode that lags can still time a reply from the moment the signal was on the air.

| Path | Window it must meet | Receive target (Proposal) |
|---|---|---|
| ALE, called station | Its response inside the caller's Twr. At 7 Tw: Tlww 392 ms + Tta ≤ 261.3 ms, and 130.7 ms for the caller's Ttd, Trd and 2 Tp (Tp up to 70 ms each) | Our Trd + Tdek ≤ 130 ms at p99, half the Tta allowance, leaving the rest for keying. ale-link's word phase changed to Table A-XV's (section 2.1), so the response starts about 392 ms + the decoder's end allowance after the end of the call, not 802 ms |
| ALE, caller | The reply's start found within Twr + Tdrw | The same chain ≤ 130 ms, so our own Twr setting holds |
| ALE, scanning radio | Detect within the dwell, Tds ≤ 200 ms | Detection ≤ 200 ms per channel visited |
| ALE words to the core | `incoming` is a call heard within 60 s (core, `incoming_s`) [11, lines 182-186] | Word in the word log ≤ 1 s after its sample time |
| Listen before transmit | Verdict within Twt: 784 ms (ALE or data only) or 2 s | Occupancy verdict ready when the controller asks, from the last Twt of audio |
| 110A data, 5066 ARQ | Our node's waits: lag beyond real time ≤ 2.4 s at 600S | The last block delivered ≤ 0.5 s after the signal ends unloaded and ≤ 1.0 s under load, as measured on the simulated path (0.29 to 0.46 s; 0.85 to 0.98 s at 3.4x load [10]); a long-interleave burst one 4.8 s span later at most |
| 5066 EOT, C_PDU reception window | Applied from the D_PDU's start | Each D_PDU decoded before its EOT runs out, with the sample time of its start known. No separate header target: the ARQ row binds first |
| Received message to the in-box | No standard number | Message up as `S_UNIDATA_INDICATION` within 5 s of the burst's end |

## 3. The receive paths today

Read from greybeard-ale at `e5f43fc`, and from the stations read-only on 2026-11-29 at about
18:15Z (text only: logs, unit state, the core's API on 127.0.0.1:4100). No call, dial or file
name is given.

### 3.1 The RSP2 scanner (Gangleri): live ALE, closed-capture modems

- ale-scan reads the RSP2 by the SDRplay API, channelizes it, and sends each channel visit's 8 kHz
  audio to ale-engine on 127.0.0.1:7373, which decodes ALE as the audio comes. While the station's
  engine lags, new visits go to munin's overflow engine, which keeps no audio [12, lines 1-6,
  40-60]; `src/ale_scan.cpp:82-100`. So the scanner already runs an ALE modem off the terminal.
- Each word is one JSON line whose `unix` is the time of its audio sample, not the time it was
  printed (`src/scan_common.h:87-108`). The day log writes it to the service's word log, which the
  core reads for `incoming` [11, lines 171-186].
- When ale-engine records a capture, `--on-capture` runs `tools/modem_verdict.py` on the **closed**
  capture: 110A through `tools/m110a_check.py`, 110D through `m110d_rx`, 110B Appendix C through
  `appc_rx` (`src/ale_engine.cpp:23`, `:341-546`; `scripts/ale_engine_station.sh:96`). The
  scanner's 110A and 110D are therefore after the fact, and only on a channel where ALE was heard:
  bare 110A with no ALE call is not captured (record, 2026-11-29 17:57Z [1]). On Gangleri that hook
  failed at the time of reading (greybeard-ale#25); fixed and deployed the same day, with the
  hook's limit raised to 2800 s for hour-long net recordings (#26).
- The scanner publishes no decode lag (greybeard-ale#10).

### 3.2 The FT-897D (Gangleri) through the SCU-17: recorder, then decode queue

- gale-rx records the SCU-17's codec with `arecord` at 48 kHz S16_LE, with a 2 s ALSA buffer
  (`tools/gale_rx.py:111-114`, `recorder_argv` at `:2067-2073`). Audio reaches gale-rx up to one
  ALSA period late, a quarter of the buffer, 0.5 s (the file's own estimate, the comment above
  `:120`).
- A recording closes at the slot end or the next UTC hour (`boundary`, `:4686-4695`;
  `HOUR_SPLIT_GRACE_S`, `:193`). Only then is it queued: nets before parks, oldest first
  (`close_segment` and `enqueue`, `:4644-4663`).
- Each closed recording is decoded in the `gale-rx-decode` user unit, under a CPU quota (`:2118`,
  `:2127`; Gangleri sets 150 %). The passes are ale-rx hard and soft, `m110d_rx --stream` fed from
  the file, and appc_rx (`_start_passes`, `:6033-6060`). 110A runs `m110a_rx` through
  `m110a_check.run_rx` in 300 s pieces that overlap by 20 s, each written to a cf32 file first
  (`tools/m110a_check.py:79`, `:82-91`, `:173-178`; `tools/gale_rx.py:6091-6096`). Decodes wait
  during the scanner's WWV block [11, lines 475-485], and while the load average is over
  `defer-load` (Gangleri runs `GALE_RX_DEFER_LOAD`, 5.5 per greybeard-ale#10; `check_decode_limits`,
  `:2127-2130`).
- The mover holds a set in the buffer as "undecoded" until its `results.json` exists, or until the
  FLAC is `STALE_UNDECODED_S` (3 days) old (`set_ready`, `:1084-1102`; `:630`), and never moves a
  FLAC written within `FLUSH_SETTLE_S` (300 s, `:623`). It then moves the set whole, every file
  copied and sha256-verified against the store copy, and logs `buffer-copy-verified` with a
  16-character sha256 prefix (`move_set`, `:929-961`). So the roadmap's 13:55Z Later 1 ("the
  recordings' sidecars and gale-rx's log keep no sha256") overstates the gap: each copy is
  verified and its prefix logged, and only a full hash kept with the set is missing.
- Words and the listing reach the store when the mover lands the set (`publish_words`, `:1268`;
  `publish_capture`, `:5554`). "A call heard on a recording is never within 60 s of the next read"
  [11, lines 205-211]. No gale-rx word rows were in Gangleri's word logs for 2026-11-26 to 11-29
  when read. The core takes none of the 897's decodes in as received traffic (roadmap, Later 1 [1]).

### 3.3 The 857Draws unit (Har): RTP into a loopback, then the same recorder and queue

- The Pi sends the FT-857D's receive audio as RTP L16, 48 kHz mono, by multicast, with GPS PPS
  timestamps. Har's `draws-rtprecv` plays it into the `Draws857` ALSA loopback
  (`docs/har-dev-host.md`, lines 61, 95, 118-120). gale-rx records that card exactly as it records
  the SCU-17's [11, "Receive", line 1131].
- Measured there on 2026-11-29 (record 12:40Z [1]): network latency median 21.5 ms, max 42.8 ms;
  into the loopback about 105 ms; 10 min with 0 packets lost.
- From the loopback on, the path is section 3.2's: recorder, close, queue, decode, mover. Har's
  word logs held 3 gale-rx word rows, all on 2026-11-29, when read.

### 3.4 The lag, measured

From gale-rx's own log (`segment-open`, `segment-closed`, `decode-start`, `decode-ok`), matched by
recording, and from systemd's per-run CPU accounting of `gale-rx-decode`. The script prints
aggregates only. "From audio start" is the age of a recording's first sample when its decode
ends. "From segment end" is the age of its last. These run to `decode-ok`. The lag to the core is
longer, by the mover's settle (300 s) and its next pass.

| Radio, station | Window | Decodes | From audio start (median / p90 / max) | From segment end (median / p90 / max) |
|---|---|---|---|---|
| FT-897D, Gangleri, nets | 71 h | 24 | 6628 / 7229 / 8590 s | 3049 / 3569 / 4990 s |
| FT-897D, Gangleri, parks | 71 h | 79 | 4366 / 5205 / 6730 s | 1433 / 1659 / 3476 s |
| 857Draws, Har, parks | 6 h | 22 of 26 recordings (4 undecoded, left out) | 821 / 2112 / 4229 s | 198 / 504 / 805 s |
| RSP2 ALE words, Gangleri | three day files, newest row of each | 3 | 0.4 to 0.5 s from the word's sample time to the log file's last write | |
| RSP2 110A/110D verdicts, Gangleri | 3 days | 2 | 10.7 s median after the capture closed (captures 35 to 47 s long) | |

Har's lower figures come from short recordings: gale-rx started 15 times in about 6 h, and each
start closes a recording. So the transceivers' receive lag runs from minutes to 2.4 hours. The
window it must meet (section 2.5) is 130 ms. Only the scanner's ALE is live.

**Decode load (what moving the recorded decode would free):**

| Station | Cores | Recorded-decode CPU | Per second of audio | Average share of the host |
|---|---|---|---|---|
| Gangleri | 6 (i5-9500) | 195,354 CPU-s in 101 runs, 2026-11-26 19:20Z to 2026-11-29 18:15Z (54.3 CPU-h in about 71 h) | 0.77 CPU-s (70.7 h of audio: 22.0 net, 48.7 park) | 0.76 cores, 13 %; up to 1.5 cores (25 %) at the unit's quota. Net decodes ran at 0.93 of real time, park at 0.42 |
| Har | 8 (i7-9700) | 7,395 CPU-s in 22 runs, about 6 h | 0.41 CPU-s (5.0 h, park only) | 0.34 cores, 4 % (no quota) |

Beside it on Gangleri at the same reading: ale-engine 1.54 cores averaged since its last start,
ale-scan 0.39, and the SDRplay service 0.15. Load average was 2.14, 2.59 and 3.05.

What a live decode of one transceiver would cost (inference, from measured figures elsewhere): ALE
at 0.05 cores at the exact offset, or 0.48 with the full ±500 Hz search [12, "Load"]; streaming
110A at most 0.08 of a burst's length while a burst is in [10]. The idle preamble search's cost is
NOT DETERMINABLE: no measurement was found. Whether the live decoders fit in what the recorded
decode frees is measured in P3 and D1, not assumed here.

## 4. How live receive fits the layers

### 4.1 Where the seams are, and what the roadmap already settles

187-721D puts the transceiver, the ALE modem and the data modem side by side in the Physical layer.
The ALE frame and FEC sit above them in the Data link layer [9]. That gives two seams, and every
radio is cut at both:

1. **Transceiver to modems (inside Physical).** The radio's receive audio, as the HF MIB's
   `patchConnectionsTable` records it ([2] Appendix H, already used by our radio table [11,
   lines 96-113]).
2. **Modem to the Data link.** For the data modem the 5066 interface is Annex D [14] and the
   roadmap's is 110D Appendix A (section 3.4), which the 5066 node already speaks to m110_lan
   [10]. For the ALE modem no local standard interface was found.

Above both, the link controller (gale-rx) reports to the networking controller (the core) by
141B D.4.2.8, over SIS, as now [1, section 2].

**Settled by the roadmap, not open:**
- **Modems run on the terminal, below them only the radio.** D17: the Pi is the radio head "below
  the modem and below ALE", and "It does not choose an ALE link, run ARQ, queue messages or
  decode" [1, section 7, "The second station as one terminal"]. So a modem at the radio head (the
  first draft's Option B) is ruled out. A modem may still run off the terminal on a big brain, as
  the scanner's munin overflow already does for ALE (3.1).
- **The traffic path is Appendix A.** D14 puts STANAG 5066 with ARQ and 110D Appendix A in stage 4,
  and stage 4 puts the 5066 node behind the controller, traffic going "through the Appendix A modem
  (Physical)" [1, sections 6 and 7].
- **ALE and 110A run live on every radio.** Stage 4: "Each radio's receive audio is decoded in near
  real time, ALE and the 110A modem", the RSP2 included. 141B Table A-V's "Independent ALE receive
  capability" and "Always listening" [2, p.64] say the same for ALE. What it costs is a
  measurement (P3, D1), not a choice.
- **The recorder feeds nothing on the live path.** Stage 4: it "is never in the receive path";
  Alex: recordings are "for nets and dev/debug" (18:09Z). Words and traffic reach the core from the
  live path. Recorded decodes keep their listings and results beside the recording, for nets and
  debug.

The one narrow point left at seam 2 is whether the receive-only uses, the word rows and a bare
burst listed for debug, also go through Appendix A or take a pipe of their own (6.B.2).

### 4.2 The same split for every radio: what has to change

The radios do not meet at one API yet. At seam 2 they differ:

| | RSP2 channels | FT-897D, 857Draws unit |
|---|---|---|
| ALE program | ale-engine: modem and FEC; prints word rows; no handshake, receive only | ale-link: modem, FEC and the ALE sublayer in one process; prints link events (`CALLED`, `LINKED`, `FAILED`, `AMD`), not word rows ([13], lines 95-104); transmit audio on stdout |
| Word rows to the word log | yes (`scan_common.h` `word_json`) | none from ale-link |
| Link control to gale-rx | none: the scanner never answers (stage 5 moves a transceiver to a call heard) | yes, ale-link's control socket |

To meet at one API, both have to give gale-rx the same two things: **word rows** in the word-log
form, with sample time, and **link-control reports** in the three parts of D.4.2.8 (link control,
link quality, network messages). That needs one of these:
- **ale-link prints word rows as it decodes them** (a change to ale-link). One decode per channel.
- **ale-rx reads the same stream beside ale-link** for the word rows. No change to ale-link, but
  each transceiver channel is decoded twice.

The scanner's side stays as it is: its words are already rows, and it has no link control to
report. On transmit, ale-link writes its frames to stdout as audio, which fits a local card but not
draws-send's model of a whole file copied to the Pi (4.5, last item).

### 4.3 Carrying one radio's audio to several readers

One radio's receive audio is read by the recorder, the live ALE program, the live data modem or
modems, and listen before transmit. Today one reader, gale-rx's recorder, holds each device.

- **F1: gale-rx's loop copies each block to every reader** (`pump_audio`, `tools/gale_rx.py:4697`).
  For: no new process, and one reader per device. Against: it puts the controller's Python loop in
  the live path. A slow CAT call already needs the 1 MB pipe, 10.9 s of audio, to avoid overruns
  (`:113`), and that stall would reach every live decoder.
- **F2: every radio is an RTP L16 source, as the 857Draws unit already is.** For: the same stream
  at the same place for every radio, extending Alex's ruling for the 857 (RTP over UDP with L16,
  record 12:40Z [1]). RTP timestamps, with RTCP sender reports from GPS PPS on the Pi, carry the
  sample time that Twr and Tlww are counted in. A stalled reader takes nothing from the others.
  Against: a sender per local card and a receiver in each reader. Har's chain to the loopback is
  about 105 ms today. On one host it would be less, but that is NOT DETERMINABLE until measured.
- **F3: ALSA or PipeWire shares the device** (dsnoop, more loopback subdevices, a PipeWire graph).
  For: no new code, and sample times from ALSA's status timestamps or the PipeWire graph clock.
  Against: a set-up that differs per host, and WirePlumber already holds the Draws857 control
  device for the kiosk user (record 12:40Z, Later 2 [1]).
- **F4: a local fan-out over sockets or shared memory, with sample times.** One reader per device
  (the card, or the RTP stream for a radio head) writes blocks stamped with their sample time to a
  shared ring or to local sockets. Each decoder and the recorder reads at its own pace. For: no
  network hop on the terminal, every radio's blocks in the same form whatever the device, and one
  reader that falls behind loses only its own blocks. Against: a new small program, and its ring
  size sets how far a reader may fall behind.

### 4.4 Which program takes which part

The same for every radio. "Live" means it reads the stream as it arrives.

| Layer, sublayer | Part | Program | Today |
|---|---|---|---|
| Physical: transceiver | Tune, mode, read back; receive audio out; PTT in | The radio's driver under gale-rx: Yaesu 5-byte family for the FT-897D; `radio_head.py` with draws-setfreq, draws-send and draws-rtp for the 857Draws unit; ale-scan with sdrplay for the RSP2 | As now |
| Physical: the patch | One live receive stream per channel, with sample times | F1 to F4 (4.3) | Only the 857 has a stream (RTP) |
| Physical: ALE modem; Data link: FEC and ALE sublayer | Words live; end of frame; the handshake; LQA | ale-engine for the RSP2's channels (live already). For a transceiver: ale-link, with word rows added or ale-rx beside it (4.2) | Transceivers: ale-rx on closed recordings |
| Physical: data modem | 110A live, per interleaver block | `m110_lan` (110A behind 110D Appendix A, streaming since modem 018f0c6) [10]; `m110d_rx --stream` for 110D | `m110a_rx` on cf32 pieces of the closed recording |
| Physical: occupancy | Listen before transmit within Twt | No detector exists yet. ale-link has a level detector for its own listen before transmit ([13], lines 128-133). **Proposal:** that detector plus the modems' own detections, for every transmitting radio | gale-key keys on the controller's order |
| Data link: DTS, CAS, SIS | ARQ, EOT, link set-up; `S_UNIDATA_INDICATION` up | The 5066 node behind gale-rx, as stage 4 places it [1] | Built, not in the path |
| Data link: link controller | Starts and stops each radio's live decoders from the radio table; routes words to the word log and the core; holds the claim; asks for listen before transmit; reports link quality | gale-rx | gale-rx owns recording and the decode queue |
| Network | The in-box; `incoming`; routing | The core, from SIS and the word log | Word log for the RSP2 only; recordings for the rest |
| Beside the path | Recording for nets and debug | gale-rx's recorder, reading the same stream | In the path |

### 4.5 Departures, with reasons

- **No local standard interface for ALE words.** 141B defines ALE on the air, and D.4.2.8 between
  the link and networking controllers, but no interface between the ALE modem and the ALE sublayer
  was found. The JSON word line of `scan_common.h` is the interface. Reason: nothing standard to
  follow.
- **Appendix A over TCP in place of Annex D's synchronous serial line** [14]. The roadmap requires
  110D Appendix A (section 3.4). Reason: Annex D's note says the synchronous requirement "may be
  waived" where the equipment puts no bits on the air other than the protocol's own. Appendix A
  carries the bytes with no framing bits (inference), and the modem is software on the same host.
- **RTP L16 between Physical elements (if F2).** No HF standard covers moving receive audio. Reason:
  Alex's ruling for the 857Draws unit, extended.
- **The RSP2 scans by windows in parallel, not by a sequential dwell of 2 or 5 channels per second**
  ([2] A.4.2.1). Each window's channels are decoded at once, visit by visit (`visit_s` read 1.3 to
  1.9 s at 18:15Z). Whether that meets the scanning call's capture rule ([2] A.5.5.3.1: 2 Trw per
  channel the called station scans) for a caller who assumes 2 or 5 channels per second is NOT
  DETERMINABLE without a test. Har's sounding was heard about 8 s in, after the scan reached the
  channel (record 13:27Z [1]). The JITC 141B conformance procedure scans 10 channels at 2 and at 5
  channels per second (`n2ckh-library/MIL-STD-188-141B Conformance Test Procedures.pdf`), and is
  the test to draw from.
- **The radio head's transmit turnaround.** Tta is receive and transmit together. ale-link's
  response already starts 802 ms after the call's end (2.1). draws-send then copies the whole burst
  file to the Pi and checks it before playing it [11, the unit's table], so the 857Draws unit's Ttc
  can be seconds. Its order-to-RF time is NOT DETERMINABLE from the records read (P1 measures it).
  D17's model, a prepared burst file played on the Pi, can stay: ALE responses and
  acknowledgments are short fixed frames (1568 ms of audio for four words [13]), so they can be
  made as small WAV files and sent over a held-open ssh connection, without the copy and check
  each new connection costs. Whether that brings the unit inside the window is measured, not
  assumed (D2).

## 5. Recorded decode on a big brain

The recorder stays, for nets and debug (Alex, 18:09Z). Its after-the-fact decode leaves the live
path and, where a big brain answers, the station's CPU (18:13Z).

### 5.1 What there is to build on

The scanner already sends its overflow to munin [12]. Its rules are the model:
- the station keeps everything and runs behind if munin or the link is down, and nothing is lost;
- munin keeps no audio, and its results come back to the station's store (`--return-files`);
- each service's table says whether its audio may go: `overflow_engine` (`docs/services.md:113`,
  `:289`; [11, lines 418-419]). The amateur table says `false` (`plans/services/amateur.json:43`;
  `docs/amateur-world.md:103`). Gangleri's installed MARS table says `true`, read 2026-11-29, so
  MARS scanner audio already goes to munin when the station lags. The same column answers which
  recordings may go to a big brain. This is read from the tables, not put to Alex.

The difference: the scanner sends live channel audio, a few seconds at a time. A recorded decode is
a closed file of up to an hour, and no window waits on it.

### 5.2 The job

**Proposal**, except where a rule is cited:
1. **The job starts from the store.** `CLAUDE.md`, "Hosts and recordings": "A job reads recordings
   from the terminal's store", and its scratch is deleted when it ends (record 18:13Z repeats it).
   Today a set reaches the store only after it is decoded: the mover holds it as "undecoded" until
   `results.json` exists, for up to 3 days (`set_ready`, `tools/gale_rx.py:1084-1102`; `:630`), and
   moves it whole (`move_set`, `:929-944`). So the mover needs one change. A set whose service
   allows a big brain, with a big brain configured, counts as ready once closed and settled, with no
   results. It moves whole as now, recording and sidecar, marked "decode pending" in the sidecar.
   The other way round, the job reading from the terminal's private buffer, would leave the mover
   alone but break the rule that a job reads from the store. It is not proposed.
2. **The big brain reads the set over ssh from the terminal**, read-only, into the job's own
   scratch directory on the big brain, never `/tmp`, `/var/tmp` or `/dev/shm`. `TMPDIR` is set to
   it, as `gale_rx.decode` already does with its work dir.
3. **It runs the same decode code** (`gale-rx decode`: the same decoders, with the modem commit and
   build recorded in `results.json`), so a result does not depend on where it ran.
4. **Results come back to an inbox on the terminal, and the mover lands them.** The big brain
   pushes `results.json` and the payload `.bin` files (mode 600) into a per-host inbox. That gives
   the mover a second kind of move, results only, into a set already on the store. It
   sha256-checks the store FLAC against the hash named in the results, copies each result with
   `copy_verified` as `move_set` does, and clears "decode pending". Then it runs `publish_capture`
   and `publish_words` for that set, which today run only when a whole set lands. The core reads
   the listing where it reads it today. The full sha256 of the FLAC has to be kept with the set
   (sidecar) for that check: today only the log's 16-character prefix is kept (3.2).
5. **The scratch is deleted when the job ends**, success or not, with `/bin/rm`: on saga, voror and
   munin an interactive `rm` moves files to the Trash (`CLAUDE.md`). The big brain keeps no audio.
   A DigitalOcean big brain must be emptied before it parks, because its snapshot keeps the disk
   (`docs/big-brain-compute.md`, "Constraints").
6. **Which sets go:** those whose service table says `overflow_engine: true` (5.1).

### 5.3 When no big brain answers

The recording waits in the store, where it already is, so nothing is lost. **Proposal:** when no
big brain has answered for a set's settle time plus a margin, the station decodes it at the lowest
priority, as today. Every recorded decode on the station is frozen while any live decoder's lag is
over its target, with the cgroup freezer gale-rx already uses for the WWV block [11, lines
475-485], and thawed when the lag is back under. The defer on load average and scanner lag exists
already (`check_decode_limits`, 3.2). What is new is the live decoders' lag as an input, and the
freeze for it.

### 5.4 What it frees

Measured for those 71 h and 6 h: on Gangleri the recorded decode averaged 0.76 cores (13 % of the
host), with 1.5 allowed, and on Har 0.34 cores (4 %) (section 3.4). The share grows with net hours,
which decode at 0.93 of real time on Gangleri.

## 6. Choices still open, and whose

### 6.A Alex's

1. **Closed 2026-11-29 18:46Z: Alex chose to record D17's open points as built (ROADMAP record 18:46Z).** Kept below as it was asked.
   **D17's open points, due when stage 2 closed (13:50Z) and not yet asked** [1, section 7,
   "Open points, asked when stage 2 is done"]. They are his because D17 is his recorded direction.
   Live receive and the unit's response turnaround (4.5) both rest on them:
   - *Keying:* his summary allows "by CAT or GPIO"; the rule here is the hardware line only, and the
     Pi's plan runs CAT with keying off.
   - *Who writes CAT:* "only the controller writes CAT" needs words for a radio head: the controller
     orders, the radio head writes.
   - *The driver:* D16 puts a radio's driver in the controller's own code; with a radio head, the
     Yaesu 5-byte family would run on the Pi, which uses rigctld today.
   - *The channel table:* which copy is the table of record (the Pi holds an authorised list made by
     `draws-list`).
   - *Names:* his "appliance-core" and "radio station controller" against the roadmap's core and
     station controller.
   - *STANAG 4203:* named in his summary, not in the library, not read.
2. **A big brain off the VPN for recordings.** `overflow_engine: true` means munin today. A
   DigitalOcean big brain has a public address, is off the VPN, and its snapshot keeps the disk.
   Sending a restricted service's recordings there is his, because it is what leaves the station.
   munin needs no question.

### 6.B The coordinator's engineering choices (how the machinery works)

1. **The fan-out, F1 to F4 (4.3).** How audio moves between programs on one host, inside Alex's
   RTP ruling for the 857.
2. **Whether receive-only uses go through Appendix A (4.1).** The traffic path is settled. This is
   only how the debug and word-row paths are wired.
3. **ALE at seam 2: word rows from ale-link, or ale-rx beside it (4.2).** Which program prints the
   rows.
4. **ale-link's word phase to Table A-XV (2.1).** The standard's table against a likely typo in
   Annex B, checked against Annex B's own examples.
5. **The 857Draws unit's response turnaround (4.5),** inside D17's file model: small response files
   over a held-open connection. It becomes Alex's only if the measurement shows D17's
   one-order-one-file transaction itself has to change.
6. **The mover's change for the big brain, and its results inbox (5.2).** How sets and results move
   between buffer, store and inbox, inside `CLAUDE.md`'s rules.
7. **What runs with no big brain (5.3).** Scheduling on the station. It loses no recording and puts
   live receive first.
8. **Every Proposal target in 2.5 and every done-when figure in section 7 marked Proposal.**

## 7. Work items, by layer, in order

The done-when of each is measured against section 2.5's targets. Each figure section 2.5 marks
**Proposal** is one in a done-when too.

**Physical**

- **P1. Measure each radio's chain.** For the FT-897D (SCU-17), the 857Draws unit (RTP) and an RSP2
  channel: Trd, from the signal at the radio to the sample's arrival at the reader. Also, for both
  transceivers, the time from order to RF. The WWV-tick method used on Har (record 12:40Z) measures
  Trd plus Tp, and against the sample's timestamp, not its arrival, so it needs a second step. Use
  the Gangleri and Har pair on their dummy loads (Tp near 0, inference), with the sender's key log
  against the receiver's arrival time. *Done when:* p50 and p99 of each are in
  `docs/station-controller.md`, and each is inside the 130 ms target or has a written departure.
- **P2. One live receive stream per radio** (6.B.1). The FT-897D's capture leaves the 2 s buffer
  and its 0.5 s periods (`tools/gale_rx.py:114`) for a short period. *Done when:* each transceiver
  and an RSP2 channel deliver a stream with sample times to a test reader for 1 h with no gap and
  no overrun, the stream adds ≤ 50 ms (Proposal) to P1's Trd, and the recorder records from that
  stream with its file and sidecar unchanged.
- **P3. Live data modem on every radio** (stage 4). `m110_lan` on each transceiver's stream and on
  the RSP2's channels. *Done when:* a 600S burst from the other station, on the dummy loads, has
  its last block delivered ≤ 0.5 s after its signal ends unloaded and ≤ 1.0 s with a recorded
  decode running, and a long-interleave burst within one 4.8 s span more, on both stations,
  measured at the receiver against the sender's key log; and the CPU of each live modem, idle and
  in a burst, is recorded per radio.
- **P4. Occupancy detection for listen before transmit.** *Done when:* on a recorded noise and
  signal set, the detector meets Table A-I ([2] p.55) at its 2.0 s dwell for ALE and 110 serial tone
  (0.80 at 0 dB, 0.99 at 6 dB, false alarm ≤ 1 %); its detection probability at 784 ms is measured
  and recorded, with no standard figure to meet; and the controller refuses a key on a busy channel.

**Data link**

- **D1. Live ALE on each transceiver** (6.B.3). ale-link on the stream, with word rows from it or
  from ale-rx beside it, under gale-rx. *Done when:* a call from the other station shows as INCOMING
  on each station's kiosk while it is under 60 s old; the word log's rows are ≤ 1 s from their
  sample time at p99 over an hour; and the live ALE's CPU per channel is recorded.
- **D2. The ALE handshake inside the windows** (6.B.4, 6.B.5). *Done when:* ale-link's word phase
  follows Table A-XV; with the other station calling at Twr = 7 Tw (914.7 ms), ours answers and
  links in at least 9 of 10 calls on the dummy loads, each way; and the end-of-call-to-response time
  and Tta are logged per call against Tlww + 261.3 ms, for the FT-897D and for the 857Draws unit
  with its response files over a held-open connection.
- **D3. The scanner reports its decode lag** (greybeard-ale#10). *Done when:* the lag file is
  written every ≤ 5 s, and its p99 over a WWV block and a 12-channel net plan is ≤ 1 s, or the
  overflow takes the rest.
- **D4. gale-rx runs each radio's live decoders from the radio table.** The radio row says what its
  stream feeds. That is table data, not code (roadmap rule "Never one radio"). *Done when:* the
  harness adds a simulated radio as a row with a stream, and its words and bursts are decoded live
  with no code change, as stage 2 did for the second receiver.
- **D5. The 5066 node on the live modem, behind gale-rx** (stage 4's first Radio item). *Done when:*
  the harness, and then the two stations on dummy loads, pass a message with ARQ and a lost frame
  resent at `ack_wait_ms = 6000` (600S) with no wait expired by receive lag; and EOT and the C_PDU
  reception window are applied from the sample time of each D_PDU's start, so neither station keys
  over the other.

**Network** (Core: the phoenix_nest_mars Tyr's)

- **N1. Received traffic up from the live path as `S_UNIDATA_INDICATION`** (roadmap Later 1).
  *Done when:* a message keyed by one station is in the other's in-box within 5 s of its burst's
  end, with its service from the channel's table, on both stations.

**Beside the path: the recorder and the recorded decode**

- **R1. The recorder off the receive path, and the freeze.** The defer on load and scanner lag
  exists (`check_decode_limits`); the live decoders' lag is added, with the freeze. *Done when:*
  with a recorded decode running, every live decoder's p99 lag stays inside its target over a net
  hour, and a decode on the station is frozen while one is over and thawed when it is back under
  (logged as the WWV freeze is).
- **R2. Recorded decode on a big brain** (6.B.6, 6.B.7). *Done when:* an hour's recording of a
  service whose table says `overflow_engine: true` lands on the store undecoded, is decoded on
  munin from there, and its results land beside it after the sha256 check and show in CAPTURES; the
  job's scratch is gone after the job; a service whose table says `false` never leaves the
  station; Gangleri's recorded-decode CPU over a day falls from 0.76 cores to ≤ 0.05 while munin
  answers; and with munin stopped, the station's fallback runs with no recording lost.
- **R3. Conformance tests.** The harness's timing tests for ALE and 5066 are drawn from the JITC
  procedures in the library: 141B (`n2ckh-library`) and STANAG 5066 [15]. *Done when:* each
  done-when above that is timed has a harness test that fails when its window is missed.

## 8. Where the sources disagree

- **Twr's formula.** 141B Table A-XV ([2] p.126) has one Tlww. Annex B ([2] p.224) has
  "T1ww + T1ww". Annex B's own examples (5, 7, 8 and 10 Tw) add up only with one (2.1), so the
  doubled term is likely a typo. ale-link follows the doubled form [13].
- **ale-link's source note.** `docs/ale-link.md` says no copy of 141B was held and that it read
  141D. 141B is now in the library. Its Table A-XV and Annex B give the same Tw, Trw, Tlww, Tdrw,
  Twt, Twa and Twr values as ale-link lists [13].
- **Recordings' home in `docs/big-brain-compute.md`.** It says "uror is the only permanent home
  for recordings". Alex's ruling of 2026-11-29 13:55Z, and `CLAUDE.md` "Hosts and recordings",
  put each terminal's recordings in its own store.
- **The roadmap's 13:55Z Later 1** says the sidecars and gale-rx's log keep no sha256. The log keeps
  a 16-character prefix of each verified copy (3.2).

## References

[1] A. Pennington et al., "MSC roadmap," greybeard-ale `ROADMAP.md`, saga main at e7600ab: sections 1-4, 6, 7 (stage 4, "Beside the stages"), Later, and the record of 2026-11-29 (12:40Z, 13:27Z, 13:50Z, 13:55Z, 17:57Z, 18:09Z, 18:13Z).
[2] *Interoperability and Performance Standards for Medium and High Frequency Radio Systems*, MIL-STD-188-141B, U.S. Dept. of Defense. File `MIL-STD-188-141B.pdf`.
[3] *STANAG 5066: Profile for HF Data Communication, Annex B: Channel Access Sublayer*, v1.2, NATO. File `stanag-5066/annexB_v1_2.pdf`.
[4] *STANAG 5066, Annex C: Data Transfer Sublayer*, v1.2, NATO. File `stanag-5066/annexC_v1_2.pdf`.
[5] *STANAG 5066, Annex A: Subnetwork Interface Sublayer*, v1.2, NATO. File `stanag-5066/annexA_v1_2.pdf`.
[6] *STANAG 5066, Annex H: Implementation Guide and Notes*, v1.2, NATO. File `n2ckh-library/S5066AnnexH_v1_2.pdf`.
[7] *STANAG 5066, Annex G: Use of Waveforms at Data Rates Above 2400 bps*, v1.2, NATO. File `n2ckh-library/S5066AnnexG_v1_2.pdf`.
[8] *Interoperability and Performance Standards for Data Modems*, MIL-STD-188-110B, U.S. Dept. of Defense (supersedes MIL-STD-188-110A). File `MIL-STD-188-110B.pdf`.
[9] *Interoperability and Performance Standard for Advanced Adaptive HF Radio*, MIL-STD-187-721D, U.S. Dept. of Defense. File `MIL-STD-187-721D.pdf`.
[10] greybeard-ale, `docs/s5066-node.md`, "Timers on this path", "Carrier on this path", "The audio path", at e5f43fc.
[11] greybeard-ale, `docs/station-controller.md`, at e5f43fc.
[12] greybeard-ale, `docs/decode-routing.md`, at e5f43fc.
[13] greybeard-ale, `docs/ale-link.md`, at e5f43fc.
[14] *STANAG 5066, Annex D: Interface between Data Transfer Sublayer and Communications Equipment*, v1.2, NATO. File `n2ckh-library/S5066AnnexD_v1_2.pdf`.
[15] Joint Interoperability Test Command, *STANAG 5066 Test Procedures for High Frequency Radio Data Communications*, April 2004. File `stanag-5066/s5066tp.pdf`.

Files [2]-[9], [14] and [15] are under `/home/rayven/msc-handoff/standards/` on saga. Repository:
greybeard-ale, Alex Pennington, GPL-3.0-or-later, saga `/opt/repos/greybeard-ale.git`, mirror
https://github.com/Alex-Pennington/greybeard-ale.
