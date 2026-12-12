# Live 110A on a radio's RTP stream (live-110a)

**Layers:** Physical (the data modem, on the radio's receive audio) and Data link (the link
controller, gale-rx, handing received traffic to the core). This is live-receive plan item P3
(`docs/live-receive-plan.md`, section 7) for the 857Draws unit on Har and the FT-897D on
Gangleri, brought into stage 3 (ROADMAP, records of 2026-11-29 from 18:09Z, and 2a0c689: K then y
both ways). The traffic path through the 5066 node (plan D5) is stage 4 and is not built here.

The steps below are the 857Draws unit's. The FT-897D's differ only at steps 1 and 2 (below, "The
FT-897D on Gangleri"); from step 3 on, the same live-110a, feed, SIS path and `heard` entry serve
it, with radio `ft897d`.

## The path

| Step | Program | What happens | Source |
|---|---|---|---|
| 1 | the Pi, `draws-rtp send` | The FT-857D's receive audio as RTP L16, 48 kHz mono, 480 samples (10 ms) per packet, payload type 96, multicast to 239.192.85.7 port 5004. RTCP sender reports every 5 s on port 5005 map the RTP timestamp to the Pi's clock, which runs on GPS PPS | phoenix_nest_mars `stations/draws-pi/README.md`, "Live receive over RTP" (branch `feat/draws-chancheck-rtp`); Har's `/etc/draws-station/rtp.env` |
| 2 | `draws-rtp recv` on Har | Unchanged. It plays the stream into the `Draws857` loopback for gale-rx's recorder | `docs/har-dev-host.md`, "The 857Draws unit" |
| 3 | `tools/live_110a.py` | Fan-out F2 (`docs/live-receive-plan.md` 4.3): joins the same group as a second receiver. Both sockets set `SO_REUSEADDR`, so each gets every datagram, and the loopback and the recorder are untouched (`open_rtp`, `tools/live_110a.py:467`). Packets are put in RTP timestamp order. A missing packet waits until 100 ms of later audio is in (`HOLD_FRAMES`, `:56`), then becomes zeros, and it is counted (`Stream.take`, `:263`) | this repo |
| 4 | `m110_lan` | The modem: 110A behind MIL-STD-188-110D Appendix A, with the streaming receiver. live-110a runs it as a child, with the audio on its stdin as raw s16le 48 kHz, `--rx-fast`, and its sockets bound to 127.0.0.1 (`Modem`, `tools/live_110a.py:287-302`). A writer thread feeds it, so the RTP loop never waits on the modem. m110_lan finds each burst by its preamble (`rx_scan`, `third_party/m110-modem/m110_lan/main.cpp:1996`) and decodes it as the audio arrives (`rx_decode_stream`, `main.cpp:1399`: `push_samples` at `:1450`, `take_blocks` at `:1454`). Each interleaver block is released once the next block is in | `third_party/m110-modem/docs/110d-appa-lan.md`, "The modem behind the interface"; `docs/m110a-streaming-rx.md`; `api/modem_rx.h:294-314` |
| 5 | `tools/live_110a.py`, the DTE | Holds m110_lan's TCP data socket as the one DTE (A.5.1): CONNECT, the probe, keep-alives every 1 s (`Dte`, `:343`). A reception is CARRIER DETECTED, Data Transfer packets and NO CARRIER. Each one is a burst (`on_modem`, `:549`). The DTE sends no Data Transfer, so the transmit side is never driven | MIL-STD-188-110D Appendix A, as `m110_lan/appa_proto.h` encodes it |
| 6 | `tools/live_110a.py --feed` | Each burst with bytes goes to gale-rx's live decoders' socket as one SOCK_SEQPACKET message (below, "The feed"). A thread sends it and logs gale-rx's answer (`Feed`, `:404`; `finish_burst`, `:584`) | this repo |
| 7 | gale-rx, the link controller | `live-socket` in gale-rx.conf (`tools/gale_rx.py:271`) opens the socket, mode 0600, and takes only this user's processes, checked by `SO_PEERCRED` (`open_live` `:4045`, `serve_live` `:4074`). For each burst (`live_burst`, `:4133`), the service comes from where the radio is now (`radio_at`, `:4124`): its channel's service, as `status` shows it. The burst goes to the core as S_UNIDATA_INDICATION on that service's SIS socket, to the client bound on the operator SAP (`sap-operator`, 13): one whole U_PDU per indication (Annex A A.2.2.21, A.2.1.2). A burst over the MTU (2048) is not sent up: gale-rx logs it with its size, and live-110a keeps its bytes. A burst whose air time (its carrier sample time to its last data's, else its no-carrier's) overlaps this radio's own key as it was on the air, from its audio's start (the order plus the radio's least measured start-up, the order itself while none is measured) to the key's end, is not sent up: it is our own transmission. A burst whose data ended before our audio began is data received, sent up even when the decode comes after our key was ordered (choice 6, 2026-12-01: Gangleri dropped Har's whole message 0.25 s after ordering its receipt, whose audio began 0.29 s after the order). On that run, against the sender's own audio times, the carrier stamp was 0.49 to 0.54 s after its audio began, the last data's 0.61 to 0.65 s before its audio ended (the EOM and flush after the data), and NO CARRIER's 0.32 to 0.39 s after it ended. Without the sample times, a burst heard while the radio is keyed is not sent up, as before. Before each indication, the burst's details go in `status.heard` (`heard_entry`, `:319`; `docs/station-controller.md`, "Heard") | `tools/sis.py` `unidata_indication` `:144`, `Server.indicate` `:572` |
| 8 | the core | Ask 3 to the core: on the controller link, an S_UNIDATA_INDICATION becomes a DEC- row (`decode_in`) and then its bytes go to `handle_rx` (PLAIN- for a ZCZC...NNNN unit), with the service taken from the socket. Until that lands, the core drops it: `SisControllerLink::handle` reads nothing else (phoenix_nest_mars ee0b898 `src/appliance-core/src/s5066_client.cpp:612`; `docs/api.md:2742`) | phoenix_nest_mars |

The recorder is not in this path. It still records the loopback for nets and debug, as before.

Appendix C receives the same PCM on a worker pipe into `appc_rx --stream-48k`.
The decoder equalizes frames and decodes interleaver blocks as they arrive. It
reports each accepted burst at EOM with the first sync and end sample times,
including transmissions longer than 120 seconds.

## The indication's fields: a departure

A bare 110A burst carries no 5066 header, so there is no SAP or address of the sender to report.
STANAG 5066 Annex A needs both (A.2.1.9, the primitive; A.2.2.21, Figure A-21, its encoding).
They are filled in this way:

| Field | Value sent | Annex A | Conforms? |
|---|---|---|---|
| Destination SAP | 13, the core's operator SAP (`sap-operator`), on 13's own connection | A.2.1.9 (3): "the SAP ID of the client to which this primitive is delivered" | Yes. It is sent only to the client bound on 13 (`Server.indicate`, `tools/sis.py:572`), and the core takes only its bound SAP |
| Destination address | 0x0FFFFFFF as a group address: raw field 0xFFFFFFFF (`sis.address_field(sis.ALL_STATIONS, True)`) | A.2.1.9 (4): the address the sending node gave the U_PDU, normally the receiving node's, or a group address the node has subscribed to | A departure. 0x0FFFFFFF is our all-stations value, the core's `kBroadcastAddress` (phoenix_nest_mars `src/appliance-core/src/s5066.h:53`), not a value Annex A defines. A bare burst names no addressee at this layer; the frame's own header names it, if it has one |
| Transmission mode | 0010, non-ARQ (Broadcast) (`TX_NON_ARQ`) | A.2.1.9 (5): "the mode by which the U_PDU was transmitted by the remote node and received by the local node"; A.2.2.28.3, Figure A-30 | A departure. Read with 0011 beside it, non-ARQ says the U_PDU came through the 5066 lower layers whole, its D_PDU CRCs passed. A bare 110A burst has no D_PDUs and cannot claim that (reading, not Annex A's words). 0011, Non-ARQ WITH ERRORS, would need the block-error and non-received-block arguments of A.2.1.9 (9) to (15), which a bare burst cannot fill, and the core refuses 0011 (phoenix_nest_mars ee0b898 `src/appliance-core/src/s5066.cpp:160`) |
| Source SAP | 0 | A.2.1.9 (6): "SAP ID of the client that sent the U_PDU" | A departure: not known. A bare burst has no sending client |
| Source address | 0 as an individual address: raw field 0xE0000000 | A.2.1.9 (7): "the node address of the client that sent the U_PDU" | A departure: not known. Annex A gives 0 no reserved "unknown" meaning, so 0 is our convention only |
| Priority | 0 | A.2.1.9 (2): "the priority of the PDU" | A departure: not known |

The address fields use the core's form: size 7 in bits 31-29, the group flag in bit 28, the
28-bit address below (phoenix_nest_mars `src/appliance-core/src/s5066.cpp`, `put_address`).
Each burst is one indication (A.2.1.9 (1): "to deliver a received U_PDU"). It is never cut into
pieces, which would reach the core as separate messages. A burst over the bound MTU of 2048 is not
sent up. Our own send side builds no burst over 2048 bytes.

## The feed

One JSON message per burst, from live-110a to gale-rx's live socket. No field names a frequency.

| Field | What it is |
|---|---|
| `radio` | The radio table's name (`--radio`) |
| `burst` | live-110a's burst number in this run |
| `waveform` | `110A` |
| `rate`, `bf` | Rx rate and blocking factor from the modem's Carrier Detect (110D Appendix A, A.5.1.1.8) |
| `mode`, `interleave` | From `bf / rate` (`mode_of`, `tools/live_110a.py:437`): 0.6 s is `S`, 4.8 s `L`, as `600S`. gale-rx's `heard` takes the same rule from `rate` and `bf` |
| `quality_db` | The weakest delivered data block’s decoder quality in dB, or the score for a whole-burst decode. `null` without an accepted score. |
| `modem_verdict` | `accepted`, `quality-rejected`, `decode-failed`, `aborted` or `missing-verdict` |

The live receiver starts the in-tree modem with a private datagram socket for decode
verdicts and quality. Before sending NO CARRIER, the modem writes the result keyed by the last data
packet ID, including an empty LAST if it sent one. The receiver uses that ID to match the
verdict to the burst. Appendix A packets retain their existing format. LAST records the
end of the transfer, so a quality-rejected prefix can still end with LAST.

The controller logs a rejected or missing verdict and discards the burst before ARQ, SIS
or voice handling. The receiver keeps its private burst file for diagnosis. Use the
matching in-tree `m110_lan` build, which supports `--rx-verdict-fd`.

| `data_b64` | The burst's bytes |
| `carrier_sample_utc`, `last_data_sample_utc`, `no_carrier_sample_utc` | Unix sample times, upper bounds (below) |
| `no_carrier_wall` | live-110a's own clock at NO CARRIER |

gale-rx keeps no payload. Its `status.heard` holds each burst's sha256, its details and its
times as ISO UTC (`docs/station-controller.md`, "Heard").

### The content check (#15, #175)

live-110a keeps the last 120 s of the audio it feeds the modem (`Ring`). After a burst's feed
message, a thread of its own (`Checker`) checks the burst's content over that burst's own audio,
cut from 2 s before its preamble to 1 s after NO CARRIER and brought to 8 kHz. It runs
`tools/content_check.py`'s `content_check`, the check the recorder and the RSP2's captures use,
at 10 lower priority, one burst at a time, so the stream and the feed never wait on it. The
check's tools (`reencode_check.py`, `modem_tx_wav`, `m110a_rx`) are read from `--check-bin-dir`, else beside
`m110_lan`: on Har from `build/rx-bin`, on Gangleri from gale-rx's bin-dir (`rx-sched/bin`), where each station's
deploy map installs them. live-110a restarts when `content_check.py` changes; the tools run anew for each burst.
Then one more message goes to gale-rx:

| Field | What it is |
|---|---|
| `check` | The content check's record (`content_check`: `verdict`, `why`, `payload_bytes`, `verified_bytes`, ...), or `{"verdict": "not checked", "why"}` for a burst it could not check: no end of message, audio no longer kept, no mode from Carrier Detect, the tools missing, or four bursts already waiting |
| `burst`, `sha256` | The burst it is about: live-110a's number and the full sha256 of its bytes |

gale-rx writes RX event lines for a far station's burst (`docs/rx-events.md`, "What the live
path writes"): a `decoded` line as it takes the burst, and a `checked` line from this record.

## Sample time

The RTCP sender reports map each RTP timestamp to UTC, on the Pi's clock (`Stream.on_rtcp`,
`Stream.utc`, `tools/live_110a.py:251-261`). m110_lan does not report a sample position. So
every modem event is stamped with two times: the wall time it arrived, and the sample time of
the newest sample live-110a had given m110_lan by then (`fed_utc`, `:515`). For the last data,
that sample time is an upper bound on the sample time of the signal that ended it. Both are in
`events.jsonl` and in the message to gale-rx, and gale-rx logs `lag_s`, its own arrival time
less NO CARRIER's sample time. An EOT or reply window counted from a D_PDU's start (plan 2.2)
needs the modem to report where in the samples a burst starts. That is stage 4, with D5.

## The FT-897D on Gangleri

| Step | Program | What happens |
|---|---|---|
| 1 | `tools/rtp_send.py` (`gale-rtp-send-ft897d.service`) | Reads the SCU-17's `CODEC` card for capture, mono S16_LE 48 kHz, and sends it as RTP L16 to 239.192.85.9 port 5008, RTCP 5009, on `lo` with TTL 0, so it never leaves Gangleri. A capture overrun at the card goes out as a timestamp jump with the marker bit |
| 2 | gale-rx's recorder | `audio-source = rtp:239.192.85.9:5008:lo`: it records the stream through `live_110a.py cat`, its file and sidecar as before, every gap in the sidecar's `overruns` (`docs/station-controller.md`, "The recorder on a stream") |
| 3 on | `live_110a.py run` (`gale-live-110a-ft897d.service`) | As above, on group 239.192.85.9 port 5008 on `lo`, `--radio ft897d`, its m110_lan built in `build/m110-lan` |

Sample time on Gangleri is the card's ALSA timestamp on the host clock, which is on NTP
(systemd-timesyncd), not GPS PPS. The SDES NOTE says `time=NTP`. `heard`'s `time_basis` stays
`rtcp`: the times still come through the sender reports. Departure: a few milliseconds, not PPS.

## Supervision

It runs as its own unit, `scripts/units/gale-live-110a.service` on Har and
`scripts/units/gale-live-110a-ft897d.service` on Gangleri (with `gale-rtp-send-ft897d.service`
for the stream), after gale-rx. gale-rx does
not start it. Plan D4 has gale-rx start each radio's live decoders from the radio table row.
Doing that would need:
- a field in the radio table row naming its stream and what it feeds (`"live": [{"waveform":
  "110A", "rtp": "239.192.85.7:5004", "iface": "eno1"}]`), checked where the table is loaded;
- a child per row in gale-rx, with start, restart with backoff, and reaping, on its main loop as
  the recorder is;
- the harness test D4's done-when names: a simulated radio row with a stream, decoded live with
  no code change.

That is not a small change, so it is left for D4.

## Files and status

| What | Where |
|---|---|
| Events | `OUT_DIR/events.jsonl`: `start`, `carrier`, `burst` (bytes, sha256, chunk count, whether a ZCZC...NNNN unit is in it, and the wall and sample times of carrier, first data, last data and NO CARRIER), `feed` (gale-rx's answer), `stop`. Payload bytes are never in it |
| Burst bytes | `OUT_DIR/burst-N.bin`, mode 600 |
| The modem's log | `OUT_DIR/modem.log` |
| Status | `--status`, rewritten every 5 s: RTP packets expected, received, lost, late, duplicated, reordered; gaps and zero frames; bursts; CPU of live-110a and of m110_lan since start |
| gale-rx | log events `live-socket`, `live-refused`, `live-burst` (service, channel, delivered, bytes, sha256 prefix, `lag_s`) and `sis-indication`; `status.heard`, the last 20 bursts sent up |

## Measured

**The stream alone, Har, 2026-11-29, 600 s** (m110_lan built Release from this repo's
`third_party/m110-modem`; joined to the station's group on eno1 as a second receiver; no burst on
the air):

| Figure | Value |
|---|---|
| RTP packets expected / received | 60001 / 60001 |
| Lost, late, duplicated, reordered, malformed | 0, 0, 0, 0, 0 |
| Gaps filled with zeros; new streams; resyncs | 0; 0; 0 |
| Audio fed to the modem | 600.01 s, no block dropped into it |
| RTCP sender reports | 119, sender clock on PPS |
| `draws-rtp recv` beside it | lost 0 and late 0 before and after |
| CPU, one core = 100 % | m110_lan 46.6 CPU-s, 7.8 % (idle, on the receiver's noise); live-110a 8.1 CPU-s, 1.3 % |

The modem's idle cost on the radio's noise is about three times the 2.5 % its own doc measured on
white noise (`110d-appa-lan.md`, the idle table). Together the two are about 1.1 % of Har's 8 cores.

**A burst on a private loopback stream, Har** (`tests/test_live_110a.py` BurstTest, three runs).
The test burst goes to unicast 127.0.0.1 port 15004 (RTCP 15005), with the modem on 127.0.0.1
port 3320. It never goes to the station's group or the `Draws857` loopback, so nothing of it
reaches the recorder or the store. A 600S burst of a ZCZC...NNNN unit from `modem_tx_wav` is sent
as RTP at real time with sender reports:

| Figure (against the end of the burst's audio) | Each of three runs |
|---|---|
| Bytes | the unit exact |
| Last data at the DTE | 0.47 s before the audio ends: the EOM is decided before the transmitter's flush and tail finish |
| NO CARRIER | +0.61 s (`--rx-gap` 0.5 s after the audio that decided the EOM) |

**On the air:** not yet run. One 110A burst from Gangleri into its dummy load, received by Har's
857Draws unit: the time from Gangleri's key log end to the `burst` event, to gale-rx's
`live-burst`, and to the core's row.

## Tests

- `tests/test_live_110a.py`: the stream's order, loss, duplicate and late counters, sequence
  and timestamp wrap, the RTCP map, and the Appendix A codec. With `LIVE_110A_MODEM` and
  `LIVE_110A_TXWAV` set, the burst case above.
- `tests/test_live_110a.py` `CatTest`: gale-rx's capture child fills a lost packet and a
  timestamp jump with silence, reports each as one overrun line, and exits 3 when packets stop.
- `tests/test_rtp_send.py`: the sender's packets and reports, an overrun at the source as a
  timestamp jump with the marker bit, and that gap reaching the capture child as 100 ms of
  silence and one overrun line, with the audio after it in place.
- `tests/test_gale_rx.py` `Recorder.test_recorder_on_a_stream_keeps_its_file_and_sidecar_and_shows_the_gap`:
  gale-rx records a stream with the arecord recorder's sidecar keys, and the source's overrun is
  in the sidecar.
- `tests/test_sis.py`: the indication's vector, against `tests/s5066_sis_test.cpp`
  (`src/s5066_sis.h`), and `Server.indicate` to the bound SAP only.
- `tests/test_gale_rx.py` `Controller.test_live_burst_up_as_unidata_indication_on_the_channel_s_service`:
  a burst on the live socket reaches the bound SAP 13 client as S_UNIDATA_INDICATION on the
  channel's service, with its `status.heard` entry; exactly the MTU sent, one byte more not sent;
  no client bound, an unknown radio, no bytes, and a bad message refused and logged.
- `tests/test_gale_rx.py` `Heard`: the entry, mode and interleave from rate and blocking factor,
  the entry before the indication and `delivered` after it, no entry for a burst not sent up, the
  cap of 20 newest first, and a new `boot` with `seq` from 1 at each start.

## References

[1] *STANAG 5066: Profile for HF Data Communication, Annex A: Subnetwork Interface Sublayer*,
v1.2, NATO, A.2.1.9, A.2.2.21 (Figure A-21), A.2.2.28.1 and A.2.2.28.3 (Figure A-30). File `stanag-5066/annexA_v1_2.pdf` under
`/home/rayven/msc-handoff/standards/` on saga.
[2] *Interoperability and Performance Standards for Data Modems*, MIL-STD-188-110D, Appendix A,
U.S. Dept. of Defense, as read in `third_party/m110-modem/docs/110d-appa-lan.md`.
[3] H. Schulzrinne et al., "RTP: A Transport Protocol for Real-Time Applications," RFC 3550,
IETF, 2003; and "RTP Profile for Audio and Video Conferences with Minimal Control," RFC 3551
(L16, section 4.5.11).
[4] greybeard-ale, `docs/live-receive-plan.md`, sections 2.5, 3.3, 4.1-4.4 and 7. Repository:
greybeard-ale, Alex Pennington, GPL-3.0-or-later, saga `/opt/repos/greybeard-ale.git`, mirror
https://github.com/Alex-Pennington/greybeard-ale.
[5] phoenix_nest_mars, `src/appliance-core/src/s5066_client.cpp`, `src/appliance-core/docs/api.md`,
at ee0b898; `stations/draws-pi/README.md` on `feat/draws-chancheck-rtp`.
