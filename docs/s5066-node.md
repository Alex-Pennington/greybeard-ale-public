# s5066-node: STANAG 5066 node, SIS and ARQ data transfer, over a simulated channel or a modem

`src/s5066_node.cpp`, built as `build/s5066-node`. It covers plan stage 8 steps 1 and 2
(`docs/integration-plan.md`): the server side of interface 7, and data transfer with ARQ.

- **SIS** (Annex A): clients connect over TCP, bind a SAP, and exchange S_ primitives. The
  codec is `src/s5066_sis.h`.
- **DTS** (Annex C): a U_PDU for another node goes into a DATA S_PDU (Annex A), inside a DATA
  C_PDU (Annex B), and is sent as D_PDUs with selective-repeat ARQ: segmentation, a
  selective-acknowledgement window, retransmission, in-order delivery and time-to-die
  drops. The D_PDU, C_PDU and S_PDU codec is `src/s5066_dts.h`; the ARQ engine is
  `src/s5066_arq.h`. Neither header touches a socket or reads a clock.
- **The link** (Annex B CAS-1, `src/s5066_cas.h`): ARQ data to a peer needs a physical link.
  The first ARQ U_PDU for a peer makes one (PHYSICAL LINK REQUEST and ACCEPTED, then a FULL
  RESET of both ARQ windows); an idle link, or the node stopping, breaks it (PHYSICAL LINK
  BREAK and BREAK CONFIRM); a peer that restarted is detected and the link made again. See
  "The link".
- **The channel**: the node's D_PDUs go over a TCP link to `build/s5066-channel`
  (`src/s5066_channel.cpp`), a two-way simulated HF channel standing in for two radios and
  their modems: data rate, one-way delay, turnaround both ways, D_PDU loss, fades (burst
  loss) and bit errors, half duplex.
- **Or the modem** (`src/s5066_appa.h`): the node drives a modem as its DTE through
  MIL-STD-188-110D Appendix A, the TCP data socket. It was built and tested against `m110_lan`,
  the modem repo's 110A modem behind Appendix A, two of them joined by an audio path with
  noise. See "The modem back end". It is not used on the stations, where the station controller is
  the Appendix A DTE (`docs/appa-tx.md`).

- **Channel access through our ALE** (`ale = IPv4:PORT`): data for a peer goes on the air only
  over a 2G ALE link to it, made by `build/ale-link` (`docs/ale-link.md`, "Channel access in
  s5066-node"). With the modem back end, so does every D_PDU the node sends to a peer. Without
  `ale`, nothing changes.

*Until 2026-11-24 (ALE link control) this line said "There is no channel access through our ALE
yet"; superseded by the item above.*
*Until 2026-11-24 (modem back end) this line said "and no modem yet"; superseded by the
modem back end above.*
*Until 2026-11-24 this line also said "There is no CAS link set-up (Annex B CAS-1)";
superseded by the link above.*

## Running

```
cmake -S . -B build && cmake --build build --target s5066-node s5066-channel
build/s5066-channel --a 127.0.0.1:15066 --b 127.0.0.1:15067 --rate 600 --delay-ms 50 \
    --turnaround-ms 300 [--rx-turnaround-ms 500] [--loss 0.1] [--ber 1e-4] \
    [--ge-good-ms 20000 --ge-bad-ms 4000 [--ge-bad-loss 1]] [--seed 1] \
    [--pcap dpdu.pcap] [--stats ch.json]
build/s5066-node --config a.conf [-v]
build/s5066-node --config b.conf [-v]
```

`-v` logs every primitive in and out (type and length, never the U_PDU) and every D_PDU
received (type, sequence number, addresses). Both programs log to stderr and stop cleanly on
SIGINT or SIGTERM; the node then logs its DTS counts, and the channel writes `--stats`.

Node config file, one `key = value` per line, `#` starts a comment:

| key | meaning | default |
|---|---|---|
| `address` | this node's address, 0 to `0x0FFFFFFF`. Annex C carries 28 bits (choice 9). Clients never set it. | required |
| `listen` | SIS server, IPv4:PORT | `127.0.0.1:5066` |
| `sis_client` | one allowed IPv4 source per line, repeat for each client including loopback. On a station use [`s5066-clients`](station-controller.md#the-5066-node-data-link-stanag-5066-arq-on-the-ale-link) | no source filter |
| `mtu` | largest U_PDU accepted, advertised in S_BIND_ACCEPTED | `2048` |
| `channel` | the s5066-channel side this node connects to, IPv4:PORT; retried every second | none |
| `modem` | instead of `channel`: a modem's Appendix A TCP data socket, IPv4:PORT; retried every second. Giving both is refused | none |
| `peer` | another node's address reachable on the channel (repeatable) | none |
| `data_rate` | the channel's user data rate, bps: sets EOT and the transmission length | `600` |
| `max_segment` | bytes of C_PDU per D_PDU, 1 to 1023 | `200` |
| `max_window` | D_PDUs outstanding per peer, 1 to 128 | `128` |
| `ack_wait_ms` | how long the channel must be quiet, after our transmission, before unacknowledged D_PDUs count as failed | `3000` |
| `ack_wait_tx_pct` | added to that wait (and to the FULL RESET wait): this percentage of our last transmission's length, from hand-over to its end. For a far modem that decodes a burst only after it ends, and so answers later the longer the burst. A far modem that decodes as the burst arrives, as m110_lan does, needs none ("Timers on this path") | `0` |
| `link_timeout_ms` | no answer from a peer for this long while one is awaited: its requests are rejected, reason 3 | `60000` |
| `ack_repeats` | acknowledgement copies per transmission | `2` |
| `max_tx_ms` | longest transmission | `127500` |
| `confirm_wait_ms` | after every D_PDU of a request is acknowledged, how long to wait for the far node's DATA DELIVERY CONFIRM before rejecting, reason 3 | `60000` |
| `default_ttl_s` | time to live for a request whose TTL is 0 | `1296000` (15 days) |
| `confirm_copy` | bytes of the U_PDU echoed in DATA DELIVERY CONFIRM and FAIL | `8` |
| `rx_guard_ms` | after the channel goes quiet (every carrier that falls), wait this long before keying, so a peer radio still switching back to receive, or still keyed, hears us (choice 23). It holds the DTS's transmissions and what ale-link keys for the node (LINK, RELEASE) | `0`; `1500` with `modem` |
| `link_wait_ms` | quiet-channel wait for an answer to PHYSICAL LINK REQUEST or BREAK; 0 means `ack_wait_ms` | `0` |
| `link_tries` | REQUEST sends without an answer before the link fails (requests rejected, reason 3) | `10` |
| `break_tries` | BREAK sends without an answer before the link is declared broken anyway | `3` |
| `link_idle_ms` | a link this node made, with nothing in flight for this long, is broken; 0: never | `30000` |
| `link_records` | 1: the channel is a controller that holds the link below (gale-rx, which owns the ALE link), and the node takes its `L` and `B` records and sends `S` ("The simulated channel", below). Only with `channel`, and never with `modem` or `ale` | `0` |
| `shutdown_wait_ms` | on SIGINT or SIGTERM, how long to wait for BREAK CONFIRMs before exiting | `3000` |
| `ale` | channel access through our ALE: `ale-link`'s control socket, IPv4:PORT; retried every second. Client data waits for an ALE link to the peer; with `modem`, every D_PDU to the peer does (`docs/ale-link.md`) | none |
| `ale_peer` | `ADDRESS ALE-ADDRESS`: a peer's ALE address, 1 to 15 of A-Z 0-9 ? (repeatable; every peer needs one when `ale` is given) | none |
| `ale_release_ms` | a link this node asked for is released this long after the CAS-1 link to the peer has gone with nothing left to send | `0` |
| `ale_tx_tail_ms` | with `modem`: after the modem reports a transmission finished, the node has ale-link key (`LINK`, `RELEASE`) only this long after, and holds the radio against ale-link (`HOLD`) until then, since the audio may still be playing (m110_lan reports FLUSHED up to one pipe, 0.68 s, before its audio has played out: "The audio path") | `1000` |
| `ale_called_wait_ms` | with `modem`: on an ALE link the far station made, the node keys nothing to it until a D_PDU from it has arrived, or this long with no carrier: the caller transmits first (`docs/ale-link.md`, "Who keys first after LINKED"); 0: no wait | `3000` |

The config is refused when an MTU-sized C_PDU would need more segments than `max_window`.

Two nodes on one host:

```
# a.conf                          # b.conf
address = 0x101                   address = 0x102
listen = 127.0.0.1:5066           listen = 127.0.0.1:5067
channel = 127.0.0.1:15066         channel = 127.0.0.1:15067
peer = 0x102                      peer = 0x101
```

With a modem in place of the channel, each node names its own modem's Appendix A port and
takes the timers "The modem back end" gives for m110_lan:

```
# a.conf                          # b.conf
address = 0x101                   address = 0x102
listen = 127.0.0.1:5066           listen = 127.0.0.1:5067
modem = 127.0.0.1:3000            modem = 127.0.0.1:3010
peer = 0x102                      peer = 0x101
ack_wait_ms = 6000                ack_wait_ms = 6000
ack_wait_tx_pct = 0               ack_wait_tx_pct = 0
link_timeout_ms = 100000          link_timeout_ms = 100000
```

These are for 600S, a 0.6 s interleaver span. `rx_guard_ms` is left at its default with a
modem, 1500. *Until 2026-11-25 (streaming receive) these were
`ack_wait_ms = 5000`, `ack_wait_tx_pct = 100`, `link_timeout_ms = 120000` and
`rx_guard_ms = 500`, for an m110_lan
that decoded each burst whole after it ended; superseded by "Timers on this path".*

*Until 2026-11-24 (carrier at preamble sync) these were `ack_wait_ms = 15000`,
`ack_wait_tx_pct = 100` and `link_timeout_ms = 120000`, for an m110_lan that raised carrier only
after its decode; superseded by "Timers on this path".*

## What the SIS does

- **Clients.** Any number of TCP clients. Each connection binds at most one SAP.
- **S_BIND_REQUEST.** Any SAP 0 to 15 and any rank 0 to 15 are accepted. The answer is
  S_BIND_ACCEPTED with the configured MTU (2048). A SAP already bound by another connection
  gets S_BIND_REJECTED, reason 3 ("Sap ID already allocated"). A second bind on an
  already-bound connection is also rejected: reason 3 if it names the same SAP, reason 0
  otherwise. Rank is stored and not otherwise used: no pre-emption.
- **S_UNBIND_REQUEST.** Releases the connection's SAP; the connection stays open and may
  bind again. Closing the connection releases its SAP too. An unbind on an unbound
  connection is logged and ignored.
- **S_UNIDATA_REQUEST.** Checked in this order, each failure answered with
  S_UNIDATA_REQUEST_REJECTED:
  1. connection not bound: reason 0 (unknown);
  2. transmission mode 0 in the request means the service type given at bind; 0 in both:
     reason 5 ("Transmission Mode not specified");
  3. U_PDU longer than the MTU: reason 4 ("U_PDU larger than MTU");
  4. destination address not this node and not a configured peer: reason 3 ("Destination
     node not responding").

  Then the U_PDU goes to the destination node through the DTS. That node gives it to the
  client bound to the destination SAP as S_UNIDATA_INDICATION. The indication carries
  priority, destination SAP, the receiving node's address, transmission mode, source SAP
  and source address.
  - **ARQ (mode 1).** The request asks the far node for client delivery confirmation. The
    far node delivers the U_PDU, then sends back a DATA DELIVERY CONFIRM S_PDU, or a DATA
    DELIVERY FAIL when no client is bound on the destination SAP. The sending node answers
    S_UNIDATA_REQUEST_CONFIRM once every D_PDU is acknowledged and the CONFIRM has arrived,
    so a confirm always means the far client has the U_PDU. FAIL: rejected, reason 2
    ("Destination SapID not bound"). Time to live passed before every D_PDU was
    acknowledged: reason 1 ("TTL expired"). No answer for `link_timeout_ms`, or no CONFIRM
    within `confirm_wait_ms` of the last acknowledgement: reason 3.
  - **Non-ARQ (modes 2 to 15).** Sent as NON-ARQ-DATA, 1 + the request's minimum
    retransmissions copies. No confirm is sent, and the indication reports mode 2 (choice 4).
  - **To the node's own address.** Delivered locally without the DTS, with the same confirm
    and reject rules.
- **S_KEEP_ALIVE** is decoded and ignored. Any other primitive type from a client is logged
  and ignored, as is a primitive whose length does not match its layout. Bytes outside a
  `0x90 0xEB 0x00` frame are skipped, and the frame reader resynchronises on the next
  header.

TTL is enforced (see the DTS); priority is passed through to the far node and its
indication, but does not order the node's own queue.

## What the DTS does

Rule references are rows of the Annex C requirements matrix (MX), and lines of Wireshark's
DTS dissector (WS) and open5066's `dts.c` (O5); "DTS field table" names all three.

- **On the air.** One C_PDU per U_PDU: the DATA C_PDU byte (0x00), the DATA S_PDU (5 bytes:
  type and priority, source and destination SAP, flags and TTD), then the U_PDU. A 2048-byte
  U_PDU makes a 2054-byte C_PDU.
- **D_PDU family.** Edition 3 types with 8-bit sequence numbers: DATA-ONLY (0), ACK-ONLY (1),
  DATA-ACK (2), RESET/WIN-RESYNC (3), NON-ARQ-DATA (7) for non-ARQ, EXPEDITED-NON-ARQ-DATA (8)
  for the CAS C_PDUs, MANAGEMENT (6) for DRC and WARNING (15).
- **Data Rate Control.** Set `s5066-drc-enabled = 1` in the radio controller's configuration on
  each DRC node (`drc_enabled` in the generated node configuration). The controller uses the
  per-burst 110A mode with its local Appendix A transmitter. The adapter confirms the transmit
  setup before arming. The modem accepts a change only between transmissions with no receive
  carrier. The radio controller defers DRC builds and key orders while receiving.
  The starting and fallback mode is 600S under Annex C v1.2 §C.6.4.1 footnote 5,
  since 110A recognizes coding and interleaving from the received waveform. Fixed-rate channel
  and direct Appendix A back ends continue to use their configured modes.
- **Fixed radio transmit mode.** Set `s5066-tx-mode` in `gale-rx.conf` to one of
  `75S`, `75L`, `150S`, `150L`, `300S`, `300L`, `600S`, `600L`, `1200S`, `1200L`,
  `2400S`, or `2400L`. The default is empty. The controller refuses an invalid value at startup.
  On the control socket, `{"cmd":"arq_tx_mode","mode":"600L"}` overrides the setting in memory.
  An empty `mode` or a controller restart restores the configured setting. The transmit order
  of precedence is request, configuration, DRC if enabled, then 600S. A fixed setting applies to
  every radio D_PDU and suspends DRC. The receiver detects the mode from the preamble.
  `status.arq.tx_mode` reports `setting` and `from` (`"request"` or `"conf"`). Both are null
  when there is no fixed setting.
- **DRC exchange.** EOW Type 4 advertises DRC and 110A (§C.5.4). A connected receiver
  advises the sender with EOW Type 1 (§C.5.1 and §C.6.4.2). The sender negotiates the requested
  mode in MANAGEMENT(CONNECTED) (§C.6.1), with Type 6 stop-and-wait frames (§C.3.9) carrying
  DRC Request, Response and Confirm (§C.5.1–§C.5.2 and §C.6.4.2–§C.6.4.3). Management
  traffic takes precedence over data and defers ARQ replies. Each direction can change
  independently. A retry reuses the frame ID, and a duplicate can recover a lost ACK.
  `s5066-drc-retries` sets the retry limit, default 3. Exhaustion reports connection loss.
- **Receiver advice.** Tyr's 2026-12-11 rule uses MIL-STD-188-110B Table XX fading-channel
  figures of 2, 5, 7, 7, 11 and 18 dB for 75, 150, 300, 600, 1200 and 2400 bps.
  Below the current figure, or after preamble sync with no delivery, advise one step
  down. Advise one step up after three consecutive bursts at least 3 dB above the next
  rate's figure. The controller compares the modem's reported decode quality with those
  figures. For rates above 75 bps this quality measures residual error on equalized probes.
  The 75 bps decoder uses coded-bit mismatch odds. Table XX note 2 specifies signal and
  noise powers measured over 3 kHz.
- **Connections.** ARQ runs per peer only while a link to it exists: the CAS tells the DTS
  D_CONNECTION_MADE and D_CONNECTION_TERMINATED (MX C-0041). A new connection starts both
  windows at 0 (MX C-0571). Without one, ARQ U_PDUs wait in the queue, and a DATA-ONLY,
  ACK-ONLY, DATA-ACK or RESET/WIN-RESYNC from the peer draws a WARNING, reason 1
  ("connection-related D_PDU received while not currently connected"), naming the type
  received, one per transmission (MX C-0578 to C-0581, C-0381). Non-ARQ needs no connection
  (MX C-0575).
- **FULL RESET** (C.7.4). A RESET/WIN-RESYNC with FULL RESET CMD 1, NEW RX LWE 0 and a RESET
  FRAME ID; the answer has RESET ACK 1 and every other field 0 (MX C-0804 to C-0818). Both
  ends then put their windows back to 0, reject every C_PDU partly sent with reason 3, and
  flush what they hold for reassembly; C_PDUs not yet started stay queued (MX C-0812 to
  C-0814, C-0822 to C-0824, C-0826, C-1176). Stop-and-wait: while our command awaits its ACK,
  no DATA-ONLY, ACK-ONLY or DATA-ACK goes to that peer and those received from it are not
  used (MX C-0257, C-1175); it is sent again, same FRAME ID, after each `ack_wait_ms` of quiet
  channel (MX C-1172). FRAME IDs start at 0 per connection and advance once acknowledged; a
  command with the FRAME ID last acted on is a copy, acknowledged and not acted on again
  (MX C-0271, C-0272, C-1173). RESET TX WIN RQST and RESET RX WIN CMND are decoded but not
  acted on (choice 21).
- **Segmentation.** A C_PDU is cut into `max_segment`-byte segments, only the last shorter,
  with consecutive sequence numbers, C_PDU START on the first and C_PDU END on the last
  (MX C-0503 to C-0510). Sequence numbers are given when a C_PDU is first placed in a
  transmission, and only when the window has room for all its segments (MX C-0775, C-1127).
- **Transmissions.** When the channel is quiet and the node has something to send, it sends
  one transmission: WARNING, then RESET/WIN-RESYNC (MX C-1174), then the CAS C_PDUs in
  EXPEDITED-NON-ARQ-DATA (MX B-0280), then acknowledgements, then retransmissions, then
  first transmissions, oldest first, then non-ARQ (MX C-0852, C-0853, C-0905, C-1041), up to
  `max_tx_ms` at `data_rate`, though one D_PDU always goes (MX C-0551). *Until 2026-11-24 the
  `max_tx_ms` bound was not applied to the first peer's data D_PDUs (the check looked only at
  D_PDUs already moved into the transmission); fixed in `src/s5066_arq.h`. With one 2048-byte
  U_PDU at the default 127.5 s it never bound, so the 2026-11-23 numbers are unaffected
  (inference from the arithmetic: 11 D_PDUs, 2252 bytes, 30 s).* Every D_PDU carries EOT, the half
  seconds left in the transmission from its own start, rounded up, at most 255
  (MX C-0104, C-0106). TX WIN UWE and TX WIN LWE mark the edges of the window as it stands
  once the transmission's sequence numbers are given (MX C-0185, C-0186, C-1122).
- **Acknowledgement.** Every DATA-ONLY and DATA-ACK received, good or not, is answered in the
  next transmission (MX C-0174, C-1126). The answer is RX LWE, the lowest sequence number not
  yet received, and a bitmap from RX LWE + 1 to the highest received, bit 0 of the first
  byte first, padded with zeros (MX C-0201, C-0207 to C-0211); at most 127 bits, 16 bytes
  (MX C-1190). It rides on every DATA-ACK the transmission carries to that peer; ACK-ONLY
  copies make up `ack_repeats` (MX C-0214, C-0238, C-0239). Only a segment whose CRC checks
  is acknowledged; a DROP D_PDU always is (MX C-0203, C-0204).
- **On an acknowledgement.** Everything below RX LWE is acknowledged and TX LWE moves to it
  (MX C-0780, C-0781). Set bits acknowledge (MX C-0202). Every other D_PDU sent and still
  unacknowledged has failed, half duplex (MX C-0908, C-0910, C-1121), and is retransmitted
  in the next transmission. The header's acknowledgement is used even when a DATA-ACK's
  segment CRC fails (MX C-0141, C-1133). An RX LWE outside what was sent is ignored.
- **Answer wait.** After a transmission that carried data D_PDUs to a peer, the node waits
  `ack_wait_ms` of quiet channel for its acknowledgement: the wait pauses while carrier is
  heard, so a long answer never times it out. At expiry every D_PDU still unacknowledged
  has failed and is retransmitted (MX C-1120). A random 0 to 12.5 % is added to each wait.
- **Link loss.** A peer that has not answered for `link_timeout_ms` of answer waits is given
  up (only the time spent waiting counts, not our own transmissions between waits; choice
  11): D_CONNECTION_LOST goes to the CAS, every request to it is rejected,
  reason 3, and the connection ends (MX C-1250, C-0739, C-1251). The next ARQ U_PDU for it
  makes a new link.
- **Receive window.** A D_PDU more than 127 ahead of RX LWE, or behind it, is not stored
  (MX C-0777 to C-0779). Duplicates are counted and acknowledged again.
- **Reassembly and order.** A run of consecutive sequence numbers from C_PDU START to C_PDU
  END is a C_PDU (MX C-0512 to C-0516). Without DELIVER IN ORDER it goes up when complete;
  with it, once RX LWE has passed its last segment, in sequence order (MX C-0178, C-0179,
  C-1123). The SIS sets DELIVER IN ORDER when the request's delivery order bit is 0
  ("in-order delivery", WS sis:166-167).
- **Time to die.** The request's TTL (units of 2 s; 0 means `default_ttl_s`; MX S-0116,
  A-0086, A-0091) sets a TTD. When it passes before every segment is acknowledged, the
  request is rejected at once with reason 1, and every unacknowledged segment goes again as
  a DROP D_PDU with no data, so the far window stays in step (MX C-0857, C-0859, C-0860,
  C-1124). The far node discards any C_PDU whose run holds a DROP (MX C-0184, C-1125). The
  S_PDU carries the TTD too (day of the year modulo 16, seconds of the day / 2: MX A-0161
  to A-0163, A-0168), and the far node discards a U_PDU past it without an answer
  (MX A-0164, A-0241).
- **Non-ARQ.** Each copy of a C_PDU goes as NON-ARQ-DATA segments with the same 12-bit C_PDU
  ID and their byte offsets (MX C-0322, C-0526 to C-0529). The receiver joins them by
  source, ID and size, and drops copies of one already delivered until its reception
  window ends (MX C-0531, C-1076 to C-1078). The reception window field is the D_PDU's
  EOT plus 10 s (choice 14).
- **Peer addresses.** Every D_PDU carries destination then source, each in m nibbles, with m
  the fewest that hold both (MX C-0114 to C-0117, C-0133; WS:461-497). Nodes 0x101 and
  0x102 take 3 nibbles each.

## The link

`src/s5066_cas.h`, Annex B CAS-1 without ALE (MX B-0091). Edition 3: the 8-bit D_PDU family,
and PHYSICAL LINK REQUEST and ACCEPTED with the Ed4, Short and LINK bits clear; an Edition 4
caller reads a clear Ed4 bit as "not Edition 4" (MX B-0228). The Edition 4 C_PDUs (BREAK
REQUEST, RESUME, ALE RELINK) and clean close are never used with an Edition 3 peer
(MX B-0169, B-0240, B-0267, B-0291). Every CAS C_PDU is one octet, sent once in an
EXPEDITED-NON-ARQ-DATA D_PDU (MX B-0191); repeats are the CAS's own.

- **Make, caller.** The first ARQ U_PDU for a peer with no link sends PHYSICAL LINK REQUEST
  (MX B-0196, B-0202). It is sent again each `link_wait_ms` of quiet channel after the
  transmission that carried it (MX B-0203, B-0221); after `link_tries` sends, or
  `link_timeout_ms` from the first, the link has failed and every ARQ U_PDU for the peer is
  rejected, reason 3 (MX B-0222, B-0223; choice 19). PHYSICAL LINK REJECTED fails it at once
  (MX B-0220). On PHYSICAL LINK ACCEPTED the caller makes the connection and sends a FULL
  RESET CMD; ARQ data goes once its ACK is back (MX B-0219, C-0795; choice 17).
- **Make, called.** Every REQUEST is answered PHYSICAL LINK ACCEPTED (single peer access,
  MX B-0192, B-0211), also on a link already made (MX B-0214), and the called node makes the
  connection (MX B-0213, B-0217). A REQUEST with LINK set gets REJECTED, reason 5
  (MX B-0128). A REQUEST on a link already made means the caller has started over: the
  called node forgets the last RESET FRAME ID it acted on, so the caller's new FULL RESET
  CMD, numbered from 0 again, is acted on (choice 18).
- **Crossed requests.** Both nodes call at once. Annex B does not say what to do (Ed4
  B.7.2.1, pp. B-26 to B-28; the M0LTE conformance matrix held in
  `sources/external/M0LTE__s5066-conformance/matrix/B.tsv`, row B-0405: "NOT STATED"). This
  node breaks the tie by address: a REQUEST from the node it is calling is ignored when our
  address is the lower (our call stands, and the peer answers it), and answered ACCEPTED
  when it is the higher, our own REQUEST withdrawn: taken back from the DTS if it has not
  gone out yet, and its ACCEPTED, if one comes, ignored. So one link is made, with one
  caller, the lower address, and only the caller sends FULL RESET CMD. A link is made once
  at each end: the DTS is told of the connection once (`made()`), and an ACCEPTED on a link
  already made changes nothing. The CAS counts both cases (`crossed_kept`,
  `crossed_withdrawn`). A peer that does not break the tie this way still gets a link: the
  lower node answers its REQUEST once it is no longer calling, and the higher node answers
  the lower's.
  *Until 2026-11-24 (radio prep) each node accepted the other's REQUEST and each, getting
  ACCEPTED for its own, reset; both were caller and called, and the resets crossed (MX
  C-1175). With channel access through ALE, both nodes having data at one ALE link-up,
  that lost the called node's data: it went out with its ACCEPTED, and the caller's FULL
  RESET then rejected it, reason 3 (`docs/ale-link.md`, "Measured, 2026-11-24 (radio
  prep)").*
- **The called end waits for the caller's reset.** A called node with ARQ data for the caller
  sends none of it until the caller's FULL RESET CMD, or a regular ARQ D_PDU of the caller's,
  has arrived; until then it sends only CAS-1 C_PDUs and its FULL RESET ACK. Data sent before
  that reset would be rejected at the called end by it (MX C-0826). The same holds after a
  REQUEST on a link already made, whose new FULL RESET follows. A caller that neither resets
  nor sends ARQ data holds the called end's data until the link ends; this node's caller
  always resets.
- **Break.** PHYSICAL LINK BREAK with a reason, sent again each `link_wait_ms` until BREAK
  CONFIRM, up to `break_tries` sends, then declared broken anyway (MX B-0282 to B-0288). The
  receiver of a BREAK confirms it, always, and ends the connection at once (MX B-0159,
  B-0284). From the moment a node sends BREAK it sends no more ARQ D_PDUs to that peer
  (choice 20). Two causes: the caller breaks a link it made once nothing has been in flight
  either way for `link_idle_ms`, reason 4 "No More Data" (MX B-0157, B-0256); and SIGINT or
  SIGTERM breaks every link, reason 6 "Operator request", waiting up to `shutdown_wait_ms`
  for the CONFIRMs. A node that still has ARQ data queued for the peer calls again at once.
- **A peer that restarted.** Its new process has no connection, so the first ARQ D_PDU it
  hears from us draws WARNING reason 1. On that WARNING the link is ended (D_WARNING_RECEIVED,
  MX C-0589): the C_PDU partly sent is rejected, reason 3, C_PDUs not yet started stay queued,
  and with any queued a new link is made at once (MX B-0092). The SIS client sends the
  rejected U_PDU again if it wants it. If instead *we* restarted and the peer still holds the
  link and part of our old C_PDU, our REQUEST is ACCEPTED again and our FULL RESET clears its
  state, so the old part is never delivered. Either way of noticing works whichever node
  speaks first; the link tests saw both in one run ("Measured").
- **Rejections the client sees.** Reason 3 ("destination node not responding") for a link
  that could not be made, a link lost, and a C_PDU partly sent when the link ended or was
  reset.

The node logs each link event on one line (`link 0x...: calling`, `link made (caller)`,
`link broken: ...`, `WARNING from peer ...`), and its stopping summary counts links made,
failed, broken and lost, and the REQUEST, ACCEPTED, BREAK, CONFIRM, FULL RESET and WARNING
D_PDUs sent.

## The simulated channel

`build/s5066-channel` joins two nodes, side A and side B, each over its own TCP port. Records
between node and channel are a type byte, a 4-byte big-endian length and a payload:

| record | direction | payload |
|---|---|---|
| `T` | node to channel | one transmission: each D_PDU as a 2-byte length then its bytes |
| `C` | channel to node | none: carrier on, a transmission from the other side starts arriving |
| `F` | channel to node | one D_PDU as received, perhaps with bit errors |
| `c` | channel to node | none: carrier off, that transmission has ended |
| `D` | channel to node | none: this node's own transmission has finished on the air |
| `X` | channel to node | 2-byte big-endian fixed transmit bit rate and one byte for interleaver (0 short, 1 long). A zero rate clears the fixed mode. Only with `link_records` |
| `L` | channel to node | 4-byte peer address: the link below to that peer is gone. The node declares its physical link to it broken at once, keys nothing for it, and rejects what was in flight to it (reason 3). Only with `link_records` |
| `B` | channel to node | 4-byte peer address: break the made physical link to that peer, PHYSICAL LINK BREAK reason 1 (Higher-Layer-Request), and wait for its CONFIRM as for any BREAK. Only with `link_records` |
| `S` | node to channel | 4-byte peer address, then a state byte (0 idle, 1 calling, 2 made, 3 breaking): the physical link to that peer, sent each time it changes. Only with `link_records` |

`build/s5066-channel` never sends `L` or `B`. gale-rx does, as the node's channel on the
stations and on the T1 stand: the ALE link owns the physical link's life
(docs/station-controller.md, "The physical link's life").

The model, per transmission keyed at time k:

- on the air from k + `--turnaround-ms` (the radio's switch to transmit and the modem's
  preamble, together), each byte taking 8 / `--rate` seconds;
- after its transmission ends, a side hears nothing for `--rx-turnaround-ms` (the radio's
  switch back to receive and the modem finding the signal), counted as `deaf`;
- the far side hears the carrier, and each D_PDU when its last bit arrives, `--delay-ms`
  later;
- each D_PDU is lost whole with probability `--loss`; each bit of a D_PDU that survives is
  flipped with probability `--ber`, which the node's CRCs catch;
- fades, when `--ge-good-ms` and `--ge-bad-ms` are both given: a Gilbert-Elliott-style
  two-state channel in time. Good and bad spells alternate, starting good, each as long as an
  exponential draw with that mean; a D_PDU whose time on the air overlaps a bad spell is lost
  with probability `--ge-bad-loss` (default 1), counted as `faded`. `--loss` applies in both
  states. One spell timeline serves both directions (one frequency fades for both ends), from
  its own generator seeded by `--seed`, so the traffic does not move the fades. The mean
  share of time in fades is bad / (good + bad);
- half duplex: a D_PDU that arrives while the receiving side's own transmitter is keyed is
  lost (counted as `collided`), and a side's second transmission waits for its first;
- loss and bit errors are drawn from one generator seeded by `--seed`, in the order D_PDUs
  arrive;
- a side that connects while the other side's transmission is arriving gets carrier on at
  once, as a receiver switched on mid-transmission would (a restarted node must not key over
  a transmission it cannot otherwise know about).

`--pcap` records every D_PDU as sent, before loss and errors, with link type 237
(LINKTYPE_STANAG_5066_D_PDU; Wireshark registers its s5066dts dissector for it, WS:1346).
`--stats` writes, per direction, transmissions, D_PDUs, bytes, air time, lost (fades
included), faded, deaf, corrupted, bit errors, collided, delivered, and D_PDUs by type; with
fades, also the bad spells that began and the time spent in them.

The node takes carrier from the `C` and `c` records and does not combine received EOTs into
an end time (choice 12).

## The modem back end

**Not used on the stations.** On Gangleri and Har the node goes behind the station controller, and
the controller is the transmitter's Appendix A DTE: gale-rx hands each transmission to a
transmit-only `m110_lan` through `tools/appa_tx.py`, and receive comes through live-110a
(`docs/appa-tx.md`, `docs/live-110a.md`). The coordinator's ruling, 2026-12-01. The back end below
stays for the harness: two nodes joined through two `m110_lan` and an audio relay.

`modem = IPv4:PORT` in place of `channel`: the node is the DTE of a modem through
MIL-STD-188-110D Appendix A, the TCP data socket (A.5.1), coded in `src/s5066_appa.h` (no socket,
no clock). It was written for, and tested against, `m110_lan` in the modem repo
(`pennington_m110a_demod`, `m110_lan/main.cpp`, `docs/110d-appa-lan.md`). The packet layouts and
the DTE's steps were read from the appendix itself, as held in that repo
(`docs/standards/MIL-STD-188-110D.pdf`, printed pages 43-55; the scanned ones read as images),
not taken from m110_lan's code. The codec test's byte vectors use CRCs computed with the
appendix's own C listing (A.5.3). That listing gives 0x1E5F on the Annex C worked example: the
Appendix A CRC is the 5066 header CRC, sent most significant byte first.

- **Connection** (A.5.1.2.1, A.5.1.2.2). CONNECT, version 12, both ways, and CONNECT ACK both
  ways; the modem's CONNECTION_PROBE answered at once; then Initial Setup, Transmit Setup,
  Tx Status and Carrier Detect, and the link is up. The node logs the modem's transmit rate
  and blocking factor. A rate other than `data_rate` is logged, not used: EOT and the
  transmission length still follow `data_rate`. A keep-alive (an empty DATA packet) goes after
  2 s with nothing sent; 30 s with no DATA packet from the modem closes the connection. A
  closed or refused connection (m110_lan takes one DTE at a time, A.4.1) is retried every
  second, as the channel is.
- **Transmit** (A.5.1.2.5, Figure A-9). One DTS transmission is one transmission on the air. The
  D_PDUs go back to back, with no records between them; the far deframer finds them by their
  sync and header CRC. The node sends TRANSMIT_ARM. On QUEUES ARMED AND PORT READY it sends all
  the data (FIRST AND LAST, or FIRST ONLY, CONTINUATION and LAST in 4072-byte packets) and
  then TRANSMIT_START, repeating START every 500 ms until the modem reports STARTED (step 7).
  FLUSHED after STARTED or DRAINING means the transmission has left (the channel's `D`). A
  Tx_Data_NAK closes the connection: the modem's transmit state is then not known, and a new
  connection resets it (Figure A-9, Disconnect).
- **Receive** (A.5.1.2.6). CARRIER DETECTED is carrier on (`C`). Data Transfer bytes go to the
  D_PDU deframer (`F`). NO CARRIER is carrier off (`c`), and a partial D_PDU is dropped. A
  carrier that falls with no D_PDU found in it is a lost burst (below, "Carrier on this path").
- **Only the TCP data socket.** The UDP data socket (A.5.2) wraps the data in a Reed-Solomon
  erasure code for a lossy LAN. A node on the modem's own host does not need it.
- **ERROR** goes back, and the connection closes, on a payload before the connection is made
  or on a reserved or malformed command (A.5.1.2.3). A bad CRC is dropped silently.

### Mode and interleaver: 600S

600 bps with the short interleaver (0.6 s), m110_lan's default. The reasons:

- **Turnaround.** ARQ here is half duplex and made mostly of short transmissions. CAS-1
  set-up is four one-way transmissions of one D_PDU each (REQUEST, ACCEPTED, FULL RESET CMD,
  FULL RESET ACK), and every acknowledgement is another. Every 110A transmission carries a
  preamble and at least one interleaver block: 0.6 s each with the short interleaver, 4.8 s
  each with the long (m110_lan's decoder logs 3 preamble frames, 1440 symbols, at 600S and 24,
  11520 symbols, at 600L; 2400 Bd). Measured, with no noise: a one-D_PDU transmission took
  2.6 s from hand-over to FLUSHED at 600S and 10.5 s at 600L, and the link set-up took 14.9 s
  at 600S and 102.9 s at 600L. 600L ran with the timers set for 600S, whose 15 s CAS answer
  wait ran out during 600L answers: A sent REQUEST and FULL RESET CMD twice each, and the two
  sides keyed over each other for 13.4 s of signal (1342 deaf blocks). With waits long enough,
  four 600L transmissions and their decodes would still take about 58 s (inference:
  4 x (10.5 s + 3.6 s decode, measured on the REQUEST + 0.5 s guard)).
- **Throughput.** 2400S puts the 2252-byte data transmission on the air in 7.5 s instead of
  30 s. Measured, no noise: A's confirm 30.0 s after the request at 2400S (546 bps) against
  66.7 s at 600S (246 bps). The set-up costs nearly the same at both rates (13.2 s and
  14.9 s): its transmissions are a preamble, one or two interleaver blocks and m110_lan's
  0.5 s lead and 1.0 s tail of silence, whatever the rate (inference from the 2.0 s and 2.6 s
  each such transmission took, hand-over to FLUSHED, measured).
- **Margin.** 600S delivered every D_PDU intact from no noise down to 1 dB SNR, the lowest at
  which m110_lan's squelch still finds the bursts (below, item 4). 2400S was clean at 8 dB.
  At 7 dB it lost one D_PDU of 11, and one 218-byte retransmission recovered it. At 6 dB
  m110_lan refused every burst and the link was never made (all measured). On this path 600S
  has at least 5 dB more margin, for about twice the time on this transfer. The appendix gives
  the DTE no way to choose the waveform (modem repo `docs/110d-appa-lan.md`, "What is refused,
  and why"), so the node cannot change rate as conditions change; the mode is set on
  m110_lan's command line.
- 600 bps is also the node's default `data_rate`, and the rate every s5066-channel figure
  above was measured at, so the two sets of numbers compare directly.

### Carrier on this path

m110_lan, from the modem repo's `master` at a9ca0e8, finds a burst by its 110A preamble and
raises CARRIER DETECTED at preamble sync. It holds carrier through the decode, which still
runs on the whole burst once the burst has ended, and through the delivery, and sends NO
CARRIER after the last data. A burst it cannot decode gets NO CARRIER with no data (modem repo
`docs/110d-appa-lan.md`, "The modem behind the interface"). The node reads this as follows:

- **While the far signal is arriving or being decoded, the node waits.** The answer, reset and
  link waits pause while carrier is up, and the node does not key (the channel's rules, unchanged).
  Measured: carrier came 0.65 s after the far modem keyed, its 0.5 s lead of silence
  included, in every burst ("Measured, 2026-11-24 (carrier at preamble sync)").
- **A carrier that falls with no D_PDU is a lost burst.** Every answer, FULL RESET and CAS
  (REQUEST, BREAK) wait that was already running when that carrier rose ends at once, as if it
  had expired: the D_PDUs it covered have failed and go again, after `rx_guard_ms`. Without this
  the node would wait out the rest of a wait for an answer that came and was lost. The node logs
  `modem: burst lost: carrier fell with no D_PDU; N wait(s) end now`, and its stopping summary
  counts the lost receptions. A carrier the DTE drops itself, because the connection closed, is
  not a burst. Only the modem back end does this (`Cas::on_burst_lost`); the s5066-channel back
  end's carrier is read as before.
- **The hazard in that rule** (inferred from the timeline, not measured as a failure). A burst lost
  part-way gives no D_PDU, so no EOT says how long the far transmitter stays keyed (choice 12).
  m110_lan ends a burst 0.5 s after its level falls, so NO CARRIER can come while the far side is
  still transmitting the rest of a faded burst. A node that keys then is not heard: the far radio
  is transmitting. In the lost-answer case below, A keyed 0.4 to 0.5 s before B unkeyed, inside
  B's 1 s tail of silence, and A's preamble began just after B had unkeyed (A's own 0.5 s lead); a burst faded earlier in a
  longer transmission would be keyed over. `rx_guard_ms` is the only hold.
  *2026-11-25 (streaming receive): measured. m110_lan at 018f0c6 ends a burst with no EOM one
  interleaver block plus `--rx-gap` (1.1 s at 600S) after the last signal, and ends a decoded
  burst `--rx-gap` (0.5 s) after the audio that decided its EOM, while the far transmitter is
  still sending its flush bits and its 1 s tail. With `rx_guard_ms` 500, A keyed its repeat 0.9 s
  before B unkeyed in lost-answer (B deaf 40 to 42 blocks to A's preamble), and in
  `tests/test_s5066_ale.py`'s relink, ale-link A keyed a TWAS 0.21 s before B unkeyed: the node
  asked for the RELEASE the moment carrier fell, with no guard. The guard now holds ale-link's
  keying too, and is 1500 by default with a modem: the far station's 1 s tail plus 0.5 s
  ("Measured, 2026-11-25 (streaming receive)").*

### Timers on this path

*Until 2026-11-24 (carrier at preamble sync) this section described an m110_lan that cut bursts
by level and raised carrier only after the decode; kept below as measured then, and superseded
by the paragraph that follows it.*

**Now (streaming receive, m110_lan at 018f0c6).** m110_lan decodes each burst as it arrives and
delivers each interleaver block to the DTE once the next block is in, during the burst. It holds
carrier from preamble sync to the burst's end on the air
(pennington_m110a_demod `docs/110d-appa-lan.md`, "Carrier" and "Data during the burst";
`docs/m110a-streaming-rx.md`). A wait still has to cover only the quiet between our FLUSHED and the far answer's
preamble sync at our modem. That quiet no longer grows with our burst. It is the rest of our
audio in the relay's pipe, the far modem's last block (decoded 0.29 to 0.46 s after our signal
ends, and 0.85 to 0.98 s under the 3.4x load below), its NO CARRIER, the far node's
`rx_guard_ms`, the far modem's 0.5 s lead and 0.15 s to sync. Measured, with `rx_guard_ms`
1500: 2.33 to 2.83 s after our 32.7 s data transmission and 2.40 to 3.63 s after the short
ones, unloaded and under both slow-decode loads ("Measured, 2026-11-25 (streaming receive)"). That holds while the far decoder
keeps up with real time. A far decoder slower than real time falls further behind through the
burst, and nothing here covers that. The streaming decoder took at most 0.08 of the data
burst's length here, unloaded and under both loads.

- `ack_wait_ms = 6000`, `ack_wait_tx_pct = 0`: a flat wait. It covers the largest quiet
  measured, 3.63 s (under the 3.4x load, with the 1.5 s guard), with 2.4 s to spare: four more
  0.6 s interleaver spans of lag in the far decoder (inference). Unloaded the quiet is 2.53 s or
  less. For a long interleaver (4.8 s span) one span of lag adds 4.2 s over 600S's. That needs
  about `ack_wait_ms = 10500` (inference, not run).
  *5000 until 2026-11-25 (later the same day): 1.4 s to spare at the 3.4x load once the guard
  was 1.5 s.*
- `link_timeout_ms = 100000`: it counts only expired waits, and a wait is now 6.0 to 6.75 s,
  so 100 s is about 16 expired waits, the reading of MX C-1250 in "Timers and counts". It also
  leaves `link_tries` the limit for link set-up: the CAS caps REQUEST sends at
  `link_timeout_ms` from the first, and 10 sends of a 2.6 s REQUEST transmission and a 6.75 s
  wait take about 94 s. The 60 s default would cut that to about 6 sends.
  *90000 until 2026-11-25 (later the same day), with 5 s waits.*
- `rx_guard_ms = 1500`, the default with `modem` (500 until 2026-11-25): m110_lan drops carrier
  0.5 s after the audio that decided the EOM, and 1.1 s after the signal of a burst lost
  part-way. Either way the far transmitter may still be keyed for its flush bits and its 1 s
  tail. The guard is that tail plus 0.5 s, and it now holds ale-link's keying (LINK, RELEASE) as
  well as the DTS's ("Carrier on this path"). It adds about 1 s to every turnaround: 5 s to the
  clean transfer.
- `link_wait_ms`: unchanged.

*Until 2026-11-25 (streaming receive), the paragraph below set the timers: `ack_wait_tx_pct =
100`, `link_timeout_ms = 120000`. Superseded by the paragraph above. Kept as written then.*

**Then (carrier at preamble sync, 2026-11-24, m110_lan at a9ca0e8).** With carrier from preamble sync, a wait has to cover only the quiet between our
FLUSHED and the far answer's preamble sync at our modem. The answer's air time and our own
decode of it fall under carrier. That quiet is the rest of our audio in the relay's pipe, the
far modem's 0.5 s burst end, its decode of our burst, its delivery, the far node's `rx_guard_ms`,
the far modem's 0.5 s lead and 0.15 s to sync. Measured: 2.0 to 2.3 s for the one-D_PDU set-up
answers, and 12.5 to 13.2 s after our 32 s data transmission, of which the far decode was 10.1
to 11.1 s. The far decode still grows with our burst, and nothing tells the node while it runs, so
`ack_wait_tx_pct` stays:

- `ack_wait_ms = 5000`: a short answer's 2.3 s, twice over, plus the 0 to 12.5 % jitter.
- `ack_wait_tx_pct = 100`: our whole transmission, 32 s for the 32 s data transmission, so
  37 s in all after it, with `link_timeout_ms = 120000` (below). These are set by the far
  modem decoding only after the burst has ended: its decode takes a time that grows with the
  burst, and the node cannot see it. The streaming receiver of "What m110_lan lacks for this",
  item 2, would deliver each blocking factor as it is demodulated, and is what will let these
  waits come down. A wait that runs out during the far decode had the two stations key over
  each other (below); a longer recovery after a lost burst is the price of not doing that.
  It covers a far decode of up to about 34.7 s, 1.09 times the 31.8 s burst (inference: 37 s
  less 0.68 s of audio still in the pipe, the far 0.5 s burst end, its 0.5 s `rx_guard_ms`,
  its 0.5 s lead and 0.15 s to sync).
  *Until 2026-11-24 (radio prep) 75, briefly: three quarters of our transmission, 24 s for the
  32 s data transmission, so 29 s in all after it.* The right value depends on how fast the far modem
  decodes, and a loaded host needs the higher value. On Saga at load average 20 to 27
  (2026-11-24, radio prep), m110_lan decoded the 31.8 s data burst in 11.6 to 26.1 s, 0.36 to
  0.82 times the burst (its own `decoded in` lines, 32 bursts over five runs of the modem
  test); with 50, 21 s in all, a run with decodes of 19.9 and 26.1 s failed ("Measured,
  2026-11-24 (radio prep)"). 29 s covers a 0.82 decode by about 0.8 s (inference: 0.68 s of
  audio still in the pipe, the far 0.5 s burst end, 26.1 s, the far `rx_guard_ms` 0.5 s, its
  0.5 s lead and 0.15 s to sync make 28.4 s); a slower decode needs more. *Not enough on
  this host: five runs with 75 at load average 22 to 26 had decodes up to 28.5 s, 0.89 times
  the burst, and one run of five failed. With 29 s waits two expired data waits reach
  `link_timeout_ms` (60 s), where with 21 s waits it took three ("Measured, 2026-11-24 (radio
  prep)").*
  *Until 2026-11-24 (radio prep) 50: half our transmission, 16 s for the 32 s data
  transmission, so 21 to 21.6 s in all after it.*
  At 50, that covered a far decode of up to 0.58 times the burst (inference:
  (21 - 2.3) / 32). The decodes here were 0.32 to 0.35 times the burst (10.1 to 11.1 s for
  31.9 s, load average 1 to 7); the 33.1 s decode of a
  32 s burst in the first runs below, on an m110_lan that read no audio while it decoded and a
  host at load 9 to 13, would not be covered. A wait that runs out during the far decode now
  costs a repeat, not a collision: the far modem queues our repeat and raises its carrier after
  the first burst's NO CARRIER, so the far node does not key over it (inference from the modem's
  "one reception at a time" rule; not run).
  *2026-11-24 (radio prep): not borne out. In the run with 50 that failed, the snr-10 case had
  22 D_PDUs retransmitted and 2048 deaf blocks, and the snr-6 case 724 and 1279 at A and B:
  the stations keyed over each other after waits ran out during the far decode.*
- `rx_guard_ms = 500`, as before.
- `link_timeout_ms = 120000`: it counts only expired waits; 120 s is about 3 data waits of 37 s.
  *Until 2026-11-24 (radio prep) its 60 s default: about 10 short waits or 3 data waits of
  21 s. With 29 s waits two expired data waits reached it, and a link was declared lost while
  the far modem was still decoding ("Measured, 2026-11-24 (radio prep)").*
- `link_wait_ms` left at `ack_wait_ms`.

**Then** (m110_lan at 1af44e2):

m110_lan's receiver cut its audio input into bursts by level: a burst ended after 0.5 s below
the squelch. It decoded each burst whole, once the burst had ended, and only then raised
Carrier Detect and delivered the data. Two things followed for the node:

- **It never hears carrier while the far signal is on the air.** The answer wait cannot pause
  during an answer, and nothing stops the node keying over one. Choice 12's caveat ("a modem
  that does not report carrier will need it") applies in full.
- **An answer comes later the longer the burst it answers.** From the end of a burst on the
  air to its first byte at the far node took 0.2 to 0.5 s for the short bursts and 10.7 to
  11.1 s for the 32 s data burst in the final 600S runs (measured, the `end-to-data` column
  below). From A's FLUSHED after its 32 s data burst to B's first byte of
  it took 11.3 s in one run and 33.1 s in the next, on this shared host, whose load average was
  9 to 13 throughout (measured, the first two runs).

The test set `ack_wait_ms = 15000` and `ack_wait_tx_pct = 100`, so the answer wait grew with
our own transmission, from hand-over to FLUSHED. With a flat 12 s, B's answer to the first
32 s data burst arrived after A's wait had run out. A keyed again over it (half duplex), B's
DATA DELIVERY CONFIRM kept colliding with A's 32 s repeats, and the request was rejected,
reason 3, after 599 s (measured). With a flat 25 s, a 33 s decode under load did the same
until the third repeat: 55 D_PDUs retransmitted on a channel with no noise, confirmed after
363 s (measured). The 15 s base covers a short answer: decode of the short burst, the far
node's guard, about 2.7 s of the far modem's audio (0.5 s lead, preamble and blocks, 1.0 s
tail), the 0.5 s burst end and our own decode.

`rx_guard_ms = 500` keeps a node from keying while the far modem's 1 s tail is still playing.
`link_timeout_ms = 120000`, because every answer wait was then 15 s or more. `link_wait_ms` is
left at `ack_wait_ms`: the CAS bursts are short.

m110_lan runs with `--rx-fast`. Without it, m110_lan delivers one blocking factor (45 bytes at
600S) per 0.6 s after the whole-burst decode. That would add the burst's whole air time again
before the far node had its data. With it, one blocking factor goes per 20 ms timer tick
(about 1 s for 2252 bytes).

### The audio path

`tests/s5066_audio_relay.py`. Each m110_lan runs with `--tx-out - --rx-in -`: raw s16le
48 kHz audio out on stdout and in on stdin. Every 10 ms the relay moves one block each way, in
real time:

- received audio = the far modem's transmit audio + noise;
- the noise is white Gaussian noise band-limited to 300-3300 Hz (6th-order Butterworth),
  scaled so that m110_lan's transmit level (7000/32768 RMS) over the noise power in that 3 kHz
  is the SNR asked for. The relay measures both and reports the SNR each receiver actually
  saw;
- **half duplex**: a modem is keyed while its stdout gives audio (a transmission's lead
  silence, signal and tail silence), and its own receiver then gets silence. Far-side signal
  lost that way is counted as `deaf`;
- the relay reads transmit audio only as fast as real time, so m110_lan's write blocks and
  its FLUSHED comes when the last audio is in the pipe, at most 0.68 s (one 64 KiB pipe)
  before it has played;
- a modem's stdin that does not take audio has the audio dropped in whole samples, counted
  (m110_lan at 1af44e2 read nothing while it decoded; at a9ca0e8 a reader thread takes the
  audio throughout, and no audio was dropped once the DTEs were connected);
- a lost burst (`mute`): the far receiver gets noise only in place of a chosen part of one
  transmission, as in a deep fade, counted as muted blocks.

The test passes m110_lan a squelch between the noise alone and signal plus noise, as its 10 ms
block RMS sees them (their geometric mean), or its old default 0.02 with no noise. m110_lan at
a9ca0e8 finds bursts by preamble and logs that `--rx-squelch` has no effect. There is no
fading, multipath or frequency offset: AWGN only, and the mute.

### What m110_lan lacks for this

Changes in the modem repo, described here and not made (that repo is not this work's).
*2026-11-24: m110_lan at a9ca0e8 has items 1, 3 and 4, and item 5 as an option; item 2 is still
open. The items are kept as written, each with a note.*

1. **Carrier Detect at preamble sync.** Table A-VI defines CARRIER DETECTED as "Modem has
   synchronized on a preamble or is processing data from the air". m110_lan raises it only after
   the whole burst has been received and decoded. The node needs it raised at preamble sync and
   NO CARRIER at the end of the signal, so that its answer wait pauses during an answer and it
   does not key over one.
   *Done at a9ca0e8: CARRIER DETECTED at preamble sync, held through the decode and the
   delivery, NO CARRIER after the last data. The node uses it ("Carrier on this path").*
2. **Streaming receive.** Deliver each blocking factor as it is demodulated, about one
   interleaver span after it was on the air. m110_lan decodes after the burst ends, in time
   proportional to the burst: 11.3 and 33.1 s for a 32 s burst here (measured). That latency is
   what `ack_wait_tx_pct` covers.
   *Still open at a9ca0e8: the decode is the one-shot whole-burst decode (10.1 to 11.1 s for the
   32 s burst, measured below), so `ack_wait_tx_pct` stays.*
   *Done at 018f0c6: each interleaver block goes to the DTE once the next is in, during the
   burst, and `ack_wait_tx_pct` is 0 on this path ("Timers on this path").*
3. **Read audio while decoding.** m110_lan's receive loop calls the decoder in line, so it reads
   no audio while a decode runs. In the final 6 dB run the relay dropped 10.9 s of B's receive
   audio and 0.3 s of A's (measured, relay counts). A decoded only short bursts, so its 0.3 s
   is the time before its DTE connected, and B's other 10.6 s fell during its 10.9 s decode of
   A's 32 s burst (inference: the relay counts drops, it does not time them). On a sound card input that would
   be an overrun. In these exchanges the far side is waiting then, so nothing was lost that
   mattered.
   *Done at a9ca0e8: reader, scanner and decoder threads.*
4. **Burst detection that does not depend on level.** At -2 dB SNR noise alone trips the 10 ms
   RMS squelch, so a burst starts in noise before the preamble. The AUTO receiver finds a
   preamble only near the start of its buffer, so mode detection failed on every burst, and no
   PHYSICAL LINK REQUEST got through: 6 sent in 91 s, 20 bursts at B not decoded, 0 decoded
   (measured; the run was then stopped). Detection by preamble
   correlation would not depend on level. The demodulator itself was not the limit: 600S
   delivered every D_PDU intact at 1 dB (measured).
   *Done at a9ca0e8: bursts are found by preamble correlation. Not rerun at low SNR here.*
5. **Bytes below the quality gate.** m110_lan's decoder refuses a whole burst whose decode
   quality is under the mode's threshold ("Decode quality 7.4 dB below 7.8 dB for this mode;
   bytes not trusted", 2400S at 6 dB SNR), and m110_lan then reports nothing. For a 5066 DTE
   the bytes are worth having: every D_PDU carries its own CRCs, and selective repeat asks
   again only for the ones that fail. At 6 dB, 2400S got no burst through at all: B refused all
   8 REQUESTs (decode quality 7.2 to 7.7 dB), and A's request was rejected, reason 3, after
   136 s, when `link_timeout_ms` ran out (measured). An option to deliver bytes
   below the gate, marked as such, would let the node use the D_PDUs that did survive. That
   gain is inference: no run had such bytes to measure.
   *At a9ca0e8: `--rx-low-quality` delivers them, unmarked, since Appendix A has no field to
   mark them. The node's D_PDU CRCs are the check. Not used or run here.*

## SIS field table

In this section, and as "WS sis" elsewhere, WS is the SIS dissector. Sources, both kept under
`sources/external/` (see `sources/SOURCES.md`):

- **WS**: Wireshark `epan/dissectors/packet-s5066sis.c` at commit `442bb556d8f5`
  (2026-11-11), `sources/external/wireshark__s5066sis/packet-s5066sis.c`.
- **NC3A**: the NATO C3 Agency's `sis5066.h` (1999, 2005), as carried in Rhizomatica/open5066
  at `13dc79a5c211`, `sources/external/Rhizomatica__open5066/sis5066.h`. Also open5066's
  own `sis.c` (**O5**), cited for behaviour.

No public text of STANAG 5066 Annex A was found. Every layout below rests on these two
sources, which agree on every field the node implements.

Every multi-byte field is big-endian. Bit masks are given on the byte that holds the field.

| primitive (type) | bytes after the type byte | WS | NC3A |
|---|---|---|---|
| frame | `90 EB` sync, `00` version, size (2) = bytes after the size field, then type (1) | :85-93, :949-952, :964-966 | :101-127, PREAMBLE, VERS_FLD, `struct s_hdr` |
| S_BIND_REQUEST (1) | SAP `F0`, rank `0F`; service type byte; retransmissions `F0`, unused `0F` | :528-537, :1107-1115 | :204-214 |
| S_UNBIND_REQUEST (2) | none | :225-226 | :223-225 |
| S_BIND_ACCEPTED (3) | SAP `F0`, unused `0F`; MTU (2) | :550-556, :1119-1127 | :234-244 |
| S_BIND_REJECTED (4) | reason (1, whole byte) | :560-564, :1129-1131 | :253-260 |
| S_UNBIND_INDICATION (5) | reason (1) | :568-572, :1133-1135 | :269-277 |
| S_KEEP_ALIVE (17) | none | :364-365 | :498-500 |
| S_UNIDATA_REQUEST (20) | priority `F0`, dest SAP `0F`; address (4); service type byte; retransmissions `F0` + TTL bits 19-16 `0F`; TTL bits 15-0 (2); U_PDU size (2); U_PDU | :725-738, :495, :1251-1262 | :547-578 |
| S_UNIDATA_INDICATION (21) | priority `F0`, dest SAP `0F`; dest address (4); tx mode `F0`, source SAP `0F`; source address (4); U_PDU size (2); U_PDU | :742-795, :1264-1278 | :586-611 |
| S_UNIDATA_REQUEST_CONFIRM (22) | unused `F0`, dest SAP `0F`; dest address (4); size (2); confirmed data | :799-813, :1298-1309 | :649-660 |
| S_UNIDATA_REQUEST_REJECTED (23) | reason `F0`, dest SAP `0F`; dest address (4); size (2); rejected data | :817-831, :1311-1322 | :668-686 |

| field | layout | WS | NC3A |
|---|---|---|---|
| service type byte | tx mode `F0`, delivery confirmation `0C`, delivery order `02`, extended field `01` | :1075-1086 | :158-192, :528-541 |
| address (4 bytes) | size `E0` and group `10` in the first byte; the node uses the low 29 bits (`0x1FFFFFFF`) as one opaque address | :464-483, :1065-1073 | :148-150 |
| tx mode values | 0 ignore (use bind), 1 ARQ, 2 non-ARQ, 3 non-ARQ with errors, 4-15 other non-ARQ | :136-154 | :160-163, :597-601 |
| bind reject reasons | 0 unknown, 1 not enough resources, 2 invalid SAP, 3 SAP already allocated, 4 ARQ unsupportable during broadcast | :235-242 | :255-258 |
| unbind reasons | 0 unknown, 1 pre-empted, 2 keep-alive, 3 too many invalid primitives, 4 too many expedited requests, 5 ARQ unsupportable during broadcast | :246-254 | :271-275 |
| unidata reject reasons (4 bits) | 0 unknown, 1 TTL expired, 2 dest SAP not bound, 3 dest node not responding, 4 U_PDU larger than MTU, 5 tx mode not specified | :403-411 | :670-674 |

The S_UNIDATA_REQUEST header is 11 bytes after the type byte. The 12-bit delivery mode and the
20-bit TTL share four bytes: WS's service-type routine advances one byte (:495), and its TTL is
a 3-byte field masked `0x0FFFFF` (:733, :1258). NC3A:561 says it in words: "The STANAG
defines ttl as an 20 bit long". open5066 agrees with `SIS_UNIHDR_SIZE 12` (type byte plus 11)
and reads the size at that offset (O5 sis.c:291). S_BIND_REQUEST keeps the second
service-type byte whole, with its low nibble unused (WS:535, :1113-1115).

## DTS field table

Sources, kept under `sources/external/` (see `sources/SOURCES.md`):

- **WS**: Wireshark `epan/dissectors/packet-s5066dts.c` at `442bb556d8f5` (2026-11-11), with
  the CRC routines it checks against, `wsutil/crc16.c` and `wsutil/crc32.c` (**WSC**):
  `sources/external/wireshark__s5066dts/`.
- **O5**: open5066's `dts.c` and `s5066.h` at `13dc79a5c211`, in
  `sources/external/Rhizomatica__open5066/`: CRCs, address packing, a DATA-ONLY and DATA-ACK
  sender, and non-ARQ receive. It has no ARQ receive or retransmission.
- **MX**: the requirements matrix of M0LTE/s5066-conformance at `9044d5ca8b3c`
  (2026-11-11), `sources/external/M0LTE__s5066-conformance/matrix/{A,B,C,S}.tsv`. One row
  per requirement of STANAG 5066 Edition 4, in its authors' own words, with the section and
  page it comes from. Its corpus (`corpus/t1/`) gives the byte vectors the codec test uses.

The CAS C_PDUs have no Wireshark dissector of their own (s5066dts shows the octet as the
segment); their layouts rest on MX alone, checked against its corpus (`corpus/t1/cpdu-codec.jsonl`).

No public text of Annex C was found. MX is the only stand-in for it: rows are cited by
their ID, and the Edition 4 section and page each gives. MX describes Edition 4, whose
Edition 3 D_PDU family (types 0 to 3) is the one this node sends; WS and O5 know only that
family.

Bit masks are given on the byte that holds the field. Multi-byte header fields are
big-endian; the two CRCs are not (see below).

| field | layout | WS | O5 | MX |
|---|---|---|---|---|
| sync | `90 EB` | :740-743, :773 | :127-128, :443 | C-0071 |
| type, EOW | byte 2: type `F0`, EOW bits 11..8 `0F`; byte 3: EOW bits 7..0 | :779, :786-787, :962 | :129-130 | C-0080, C-0100 to C-0102 |
| EOT | byte 4, half seconds | :821, :856, :968 | :131 | C-0103 to C-0106 |
| sizes | byte 5: m `E0` (address bytes), h `1F` (header bytes after the sync, CRC included) | :746-748, :971-974 | :133, :571-572 | C-0107, C-0111, C-0113 |
| addresses | m bytes: destination in the first m nibbles, source in the next m, most significant first | :461-497 | :73-96 | C-0114 to C-0117, C-0127 |
| header CRC | 2 bytes after the type's header, over bytes 2 to the end of the header; low byte first | :499-516 (letohs :509) | :28-46, :175-176 (high byte first) | C-0137 to C-0147 |
| segment CRC | 4 bytes after the segment, over the segment only; least significant byte first | :518-535 (letohl :528) | :50-66, :145-148 (high byte first) | C-0157 to C-0164 |
| DATA-ONLY (0) | START `80`, END `40`, DELIVER IN ORDER `20`, DROP `10`, TX WIN UWE `08`, TX WIN LWE `04`, size bits 9..8 `03`; size 7..0; TX FSN. h = 9 | :538-550, :1089-1112 | :203-216 (flag bits differ, below) | C-0170, C-0175 to C-0191 |
| ACK-ONLY (1) | RX LWE; 0 to 16 bytes of selective acks. h = 7 + acks | :553-565 (acks h - 7 :557) | :492-495 | C-0194, C-0197 to C-0211 |
| DATA-ACK (2) | as DATA-ONLY, then RX LWE and 0 to 16 bytes of selective acks. h = 10 + acks | :568-588 (acks h - 10 :572) | :218-241, :496-500 | C-0236, C-0238 to C-0245 |
| NON-ARQ-DATA (7) | C_PDU ID 11..8 `F0`, DELIVER IN ORDER `08`, GROUP `04`, size 9..8 `03`; size 7..0; C_PDU ID 7..0; C_PDU size (2); segment offset (2); reception window (2). h = 15 | :692-704, :1243-1266 | :153-178, :373-379, :518-527 | C-0322 |
| RESET/WIN-RESYNC (3) | unused `F0`, FULL RESET CMD `08`, RESET TX WIN RQST `04`, RESET RX WIN CMND `02`, RESET ACK `01`; NEW RX LWE; RESET FRAME ID. h = 9 | :591-601, :1155-1176 | — | C-0251, C-0258 |
| EXPEDITED-NON-ARQ-DATA (8) | as NON-ARQ-DATA, type 8; its own C_PDU ID space | :707-718, :1270-1294 | — | C-0358, C-0359 |
| WARNING (15) | received frame type `F0`, reason `0F`. h = 7. Sent with reason 1 | :722-728, :1299-1302 | :536-539 | C-0113, C-0147, C-0381 |
| segment size | 10 bits, at most 1023 bytes | :754, :881 | s5066.h:47 | C-0152 to C-0156 |
| selective acks | bit 0 of the first byte is RX LWE + 1, upward to RX UWE, zero padded | (bytes only) | :230-234 | C-0207 to C-0211 |
| DATA C_PDU | one byte, type 0 in `F0`, `0F` unused; then the S_PDU | — | :305, :313 | B-0111, B-0114, B-0306 |
| PHYSICAL LINK REQUEST / ACCEPTED C_PDU (1, 2) | one octet: type `F0`, unused `08`, Short `04`, Ed4 `02`, LINK `01`; sent `10` and `20` | — | — | B-0117, B-0131 |
| PHYSICAL LINK REJECTED / BREAK C_PDU (3, 4) | one octet: type `F0`, reason `0F` | — | — | B-0144, B-0148, B-0153, B-0157 |
| PHYSICAL LINK BREAK CONFIRM C_PDU (5) | one octet: type `F0`, `0F` unused; sent `50` | — | — | B-0161 |
| DATA S_PDU | type 0 `F0`, priority `0F`; source SAP `F0`, destination SAP `0F`; client confirm `80`, valid TTD `40`, TTD day mod 16 `0F`; with a TTD, seconds of the day / 2 (2 bytes) | — | :304-323 (TTD differs, below) | A-0146 to A-0163 |
| DATA DELIVERY CONFIRM S_PDU | type 1 `F0`, priority `0F`; source SAP `F0`, destination SAP `0F`; part of the U_PDU | — | — | A-0171 to A-0175 |
| DATA DELIVERY FAIL S_PDU | type 2 `F0`, reason `0F` (1: SAP not bound); SAPs as CONFIRM; part of the U_PDU | — | — | A-0178 to A-0183 |

The CRCs, in full: header CRC polynomial 0x19949, bit-reversed 0x9299, register starting at
zero, no final XOR (MX C-0138, C-0139; O5:28-37; WSC crc16.c:208-209, :389-403, :446-449).
Segment CRC polynomial 0x10AA725CF, bit-reversed 0xF3A4E550, zero start, no final XOR
(MX C-0158, C-0160 to C-0162; O5:50-58; WSC crc32.c:21, :219-220, :491-499). Both worked
examples of Annex C are in the codec test: header bytes `F0 00 00 47 05 64 02` give
0x1E5F, sent `5F 1E`, and 0xF4178F95 through the 32-bit CRC, sent `95 8F 17 F4` (MX C-0147,
C-0164).

## Where the sources disagree

1. **CRC byte order.** WS reads both CRCs least significant byte first (:509, :528), and MX
   says Annex C sends them that way (C-0142, C-0145, C-0163). O5 writes and checks them most
   significant byte first (:145-148, :175-176, :581, :605). The node follows WS and MX.
   open5066 and this node would reject each other's D_PDUs.
2. **DATA-ONLY flags.** WS has START `80` and END `40` (:1089-1092), as MX does (C-0170). O5
   sets `80` when the FSN is the TX UWE and `40` when it is the TX LWE (:207-208, :225-226).
   The node follows WS and MX.
3. **DATA-ONLY header size.** WS and MX give h = 9 (WS:748 with the 3-byte header, MX
   C-0170). O5 sends h = 10 (:203) and accepts only h = 7 (:488). The node follows WS and MX.
4. **S_PDU TTD.** O5 writes seconds since 1970 plus the TTL into the 20 TTD bits (:316-319,
   its own comment calls it "not the real algorithm"). MX gives the Julian day modulo 16
   and the seconds of the day halved (A-0161 to A-0163). The node follows MX.
5. **TTL units.** MX: 2 s per unit, at most 648000 (S-0116). O5 adds the TTL to `time(0)`,
   seconds (:316). The node follows MX.

## Timers and counts

Annex C fixes none of these values; MX marks the retransmission wait NOT STATED (C-1120).

| timer | node | source |
|---|---|---|
| answer wait (`ack_wait_ms`) | 3000 ms of quiet channel after our transmission ends, + 0 to 12.5 % random; pauses while carrier is heard | wait: MX C-1120 (interp); value: choice 10 |
| link loss (`link_timeout_ms`) | 60 s of answer waits expired without an answer (our own transmissions between them not counted) | MX C-1250 (interp: 16 answer waits); value: choice 11 |
| confirm wait (`confirm_wait_ms`) | 60 s from the last acknowledgement to the DATA DELIVERY CONFIRM | MX A-0221, A-0226, A-0342 (configurable, no value) |
| transmission length (`max_tx_ms`) | 127.5 s, the largest EOT | MX C-0106, C-0784 |
| window (`max_window`) | 128 D_PDUs | MX C-0771 to C-0774 |
| receive window | 127 ahead of RX LWE | MX C-0779, C-1190 |
| segment (`max_segment`) | 200 bytes | MX C-0503, C-0520 (200 to 300 at mid narrowband speeds) |
| acknowledgement copies (`ack_repeats`) | 2 | MX C-0214 ("should" send more than once); value: choice 13 |
| non-ARQ reception window | EOT of the D_PDU + 10 s | MX C-1077 (interp) |
| default TTL (`default_ttl_s`) | 15 days | MX A-0091, S-0116 |
| link answer wait (`link_wait_ms`) | `ack_wait_ms`, of quiet channel after the transmission carrying REQUEST or BREAK | MX B-0203, B-0204, B-0283 (at least the longest answer time; configurable) |
| REQUEST sends (`link_tries`) | 10, and at most `link_timeout_ms` from the first | MX B-0222 (configurable, no value); time cap: choice 19; value: a try needs REQUEST and ACCEPTED both through, 0.49 at 30 % loss, so 5 tries all fail about 3.5 % of the time and 10 about 0.1 % (inferred, arithmetic; one 5-try failure was seen, "Measured") |
| BREAK sends (`break_tries`) | 3 | MX B-0288 (configurable, no value) |
| idle link (`link_idle_ms`) | 30 s with nothing in flight, then the caller breaks it | MX B-0256 ("promptly when idle"; no value) |
| RESET wait | `ack_wait_ms` of quiet channel, no limit but the link timeout | MX C-1172 |
| shutdown (`shutdown_wait_ms`) | 3 s for BREAK CONFIRMs | choice of this node |

## Choices the sources leave open

Each item is a point the sources do not settle. The node's behaviour is stated so a client
author can check it. Items 1 to 8 are about the SIS.

1. **The confirm and reject data.** Both carry a size and then "(part of)" the U_PDU
   (WS sis:1308, :1321). open5066 echoes at most 100 bytes and writes that count as the size
   (O5 sis.c:25, :79-86). s5066-node echoes the whole U_PDU, so the size field equals the
   U_PDU size under either reading.
2. **When a confirm is sent.** open5066 sends one only when delivery confirmation (node or
   client) is asked for, in the request or else at bind (O5 sis.c:306-325), and it sends it
   before delivery. s5066-node confirms every ARQ request, whatever the confirmation field
   says, and no non-ARQ request. For every ARQ request it asks the far node for client
   delivery confirmation (MX A-0153), even when the client asked for node confirmation or
   none (MX A-0154 ties the flag to the request). So the confirm comes only once the far
   client has the U_PDU, and an unbound SAP there gives reason 2. It costs one small C_PDU
   back for each U_PDU.
3. **The address.** WS masks 29 bits (sis:479), which includes the group bit `0x10` of the
   first byte (sis:1068). NC3A defines the group bit and a 3-bit size (:148-150), which
   would leave 28 address bits. The node compares the low 29 bits and accepts nothing over
   28 (choice 9). In an indication the destination is the receiving node's address and the
   source the sending node's, with the size bits 0; neither source says what they should
   hold for a node-generated address.
4. **Tx mode 3 indications.** They carry error and non-received block lists (WS sis:779-792).
   With zero blocks the frame is 4 bytes longer than the U_PDU, which WS also takes as the
   Rockwell Collins v2.1 offset (WS sis:772), so it would be misread. The node never delivers
   a U_PDU with errors, so it reports every non-ARQ delivery as mode 2.
5. **SAPs 2, 6 and 7.** For these SAPs WS reads a 6-byte client transport header (RCOP/UDOP,
   STANAG 4406 Annex E) at the start of the U_PDU, and in confirm and reject frames after the
   echoed data (WS sis:501-524, :735, :793, :810, :828). The node treats every U_PDU as
   opaque. A confirm on those SAPs shows as malformed in Wireshark unless the client's data
   meets that rule. SAP 3 is not affected.
6. **Errors the reason codes do not name.** For a request from an unbound connection, and a
   second bind on a bound connection, the node uses reason 0 (unknown). A malformed primitive
   gets no answer; the node does not count them toward S_UNBIND_INDICATION reason 3. A
   DATA DELIVERY FAIL with a reason other than 1 gives reason 0: MX A-0185 maps it to 15,
   which the edition 1.2 reason list does not have.
7. **S_KEEP_ALIVE** is not answered. Annex A's rule for it was not available.
8. **Edition.** Both SIS sources give edition 1.2 framing, with the version byte (WS sis:76-77,
   :1443; NC3A:53, :71, :85). The DTS sends the Edition 3 D_PDU family, the one WS, O5 and
   edition 1.2 know; an Edition 4 node (16-bit sequence numbers, types 9 to 12) falls back to
   it only after CAS-1 negotiation, which this node does not do (MX C-0166, C-0168). The
   edition appliance-core's client speaks is still open (integration plan, stage 8 risks).
   *2026-11-24: the node now runs CAS-1, as an Edition 3 node. Its REQUEST and ACCEPTED carry
   the Ed4 bit clear, so an Edition 4 peer settles on the Edition 3 family with it
   (MX B-0122, B-0138, B-0139, B-0228). Not tested against an Edition 4 node: none is to
   hand.*
9. **28-bit addresses.** The SIS carries 29 bits; a D_PDU carries at most 28 (MX C-0118). The
   node refuses an `address` or `peer` over `0x0FFFFFFF` at start-up.
10. **The answer wait, 3 s.** Annex C does not say when to retransmit D_PDUs no
    acknowledgement answers (MX C-1120). The node retransmits after `ack_wait_ms` of quiet
    channel. MX derives its wait from the CSMA listen-before-talk times (C-1120), which this
    node, having no channel access yet, does not have. 3 s covers twice a 50 ms delay, a
    300 ms turnaround and a 2-copy acknowledgement at 600 bps (about 0.5 s), with margin;
    the wait pauses while carrier is heard, so a long answer never trips it. It needs
    measuring on the real radio and modem turnaround (stage 6).
11. **Link loss, 60 s.** MX's reading is 16 answer waits (C-1250); with 3 s waits that is
    48 s. The node uses a time, as MX does, and rounds it to 60 s.
    *Changed 2026-11-24: the 60 s used to run from the end of the first unanswered
    transmission, our own later transmissions included. A 2048-byte U_PDU is a 30 s
    transmission at 600 bps, so through fades the link was given up after about two answer
    waits while the peer was still answering (exit test 2, fades 10 s / 5 s, measured). Now
    only expired answer waits count: 60 s is about 18 of them.*
12. **EOT is sent, not used.** Every D_PDU carries EOT. A node must not transmit before the
    end time it estimates from received EOTs, even if it hears nothing (MX C-0843, C-0844).
    The channel gives the node carrier on and off, so the node waits for carrier off and does
    not use received EOTs. A modem that does not report carrier will need it.
    *2026-11-24: m110_lan reports carrier from preamble sync, so the modem back end waits for
    carrier off too. A burst lost part-way leaves no EOT to use ("Carrier on this path").*
13. **Acknowledgements are sent twice.** A lost acknowledgement costs a whole retransmission
    round. MX C-0214 says to send ACK-ONLY more than once; the node sends 2 copies per
    transmission, counting each DATA-ACK as one.
14. **The non-ARQ reception window** is the D_PDU's EOT plus 10 s, so a receiver holds a part
    C_PDU through the rest of the transmission and a short gap (MX C-1077 for the receiver).
15. **Link loss keeps the window.** On link loss the requests are rejected, but their
    unacknowledged segments stay in the window as DROP D_PDUs, sent again only when new data
    for that peer arrives. The far window stays in step without RESET/WIN-RESYNC, which the
    node does not implement.
    *Superseded 2026-11-24: link loss now ends the connection (MX C-0739, C-1251), and the
    next link starts both windows afresh with a FULL RESET, so no window is kept.*
16. **No CAS link set-up.** DATA C_PDUs go without a CAS-1 physical link request (MX B-0103,
    C-0370): the node assumes the link exists, as the channel tool provides. Channel access
    through ALE (stage 6) is where the link set-up belongs.
    *Superseded 2026-11-24: the node runs CAS-1 without ALE ("The link"), as MX B-0091 asks
    when ALE is not used. Channel access through our ALE is still stage 6; with ALE, CAS-1
    runs after the ALE link is made (MX B-0066, B-0197).*
17. **A FULL RESET at every link made, by the caller.** MX C-0795 allows the management side
    to reset after a link is (re)established and does not require it. Without it a called
    node that kept its ARQ state from before the caller restarted would judge the new data
    against old windows and drop it. The whole set-up, REQUEST to FULL RESET ACK, took 1.9 s
    at 600 bps (measured, "Measured, 2026-11-24").
18. **A REQUEST on a link already made restarts the FRAME ID sequence.** MX C-1173 starts the
    RESET FRAME ID at 0 per connection and treats a repeat of the last ID as a copy. A caller
    that restarted begins again at 0 while the called node's connection, and its memory of
    ID 0, lives on, so its reset would be taken for a copy and never acted on. The called node
    therefore forgets the last ID when it ACCEPTS a REQUEST on a link it holds. A caller sends
    its command only after ACCEPTED, so no real copy is lost by this.
19. **The link also fails on time.** MX B-0222 counts REQUEST sends; the node also gives up
    once `link_timeout_ms` has passed since the first, the same bound the DTS uses for an
    answer (MX C-1250).
20. **Nothing after a BREAK.** The BREAK travels expedited, ahead of the transmission's other
    D_PDUs (MX B-0280); a peer that acts on it at once (MX B-0284) has no connection for
    anything behind it and would answer with a WARNING. From the moment it sends BREAK, the
    node holds every ARQ D_PDU to that peer.
21. **Window resynchronisation is not implemented.** C.7.4 specifies only FULL RESET
    (MX C-0803), and MX C-0792 reads loss of synchronisation as calling for it. The node never
    sends RESET TX WIN RQST or RESET RX WIN CMND; one received is counted and not answered.
22. **The called node never breaks an idle link, and B-0215 is not implemented.** Only the
    caller runs `link_idle_ms`, so the two ends never cross BREAKs over an idle link. A called
    node whose caller vanished after ACCEPTED holds the link until a WARNING or a BREAK ends
    it; MX B-0215 (abort a link that brings no DATA C_PDU within a set time) is not done.
23. **A guard before keying (`rx_guard_ms`).** A node cannot hear when the far radio has
    finished switching back to receive. An answer keyed the moment the channel goes quiet,
    when it is one short D_PDU (a FULL RESET ACK or PHYSICAL LINK ACCEPTED), falls wholly in
    a long receiver turnaround every time: with `--rx-turnaround-ms 700`, 300 ms keying and
    50 ms delay, 11 of 11 FULL RESET ACKs were lost and the link never came up (measured).
    Longer answers survive, because the acknowledgement copies spread over the deaf time.
    The default stays 0; set it to the far radio's receive turnaround less the turnaround
    and delay, with margin. The real value needs the radio (stage 6).
    *2026-11-25 (streaming receive): with `modem` the default is 1500, and the guard runs after
    every carrier that falls, for ale-link's keying (LINK, RELEASE) as well as the DTS's. A modem
    that drops carrier at the EOM drops it while the far transmitter may still be keyed
    ("Carrier on this path").*
17. **A DATA DELIVERY CONFIRM matches the oldest request** to that node with the same SAPs
    whose U_PDU starts with the returned copy (MX A-0343). With `confirm_copy` 8 bytes, two
    outstanding U_PDUs to the same SAP that share their first 8 bytes may be confirmed in
    each other's place; the count of confirms is still right.

## Tests

```
cmake --build build --target s5066_sis_test s5066_dts_test s5066_appa_test s5066-node s5066-channel
build/s5066_sis_test
build/s5066_dts_test
build/s5066_appa_test
python3 -I tests/test_s5066_node.py
python3 -I tests/test_s5066_link.py
python3 -I tests/test_s5066_arq.py
M110_LAN=<modem build>/bin/m110_lan python3 -I tests/test_s5066_modem.py
M110_LAN=<modem build>/bin/m110_lan python3 -I tests/test_s5066_ale.py   # needs ale-link too
```

The scripts take the node from `$S5066_NODE` and the channel from `$S5066_CHANNEL`, else
`build/`. `m110_lan` is built from this repo's `third_party/m110-modem` into a directory of this one,
which git ignores:

```
cmake -S third_party/m110-modem -B local/modem-build -DCMAKE_BUILD_TYPE=Release
cmake --build local/modem-build --target m110_lan
```

`tests/test_s5066_modem.py` finds it through `$M110_LAN`, else
`local/modem-build/bin/m110_lan`, and is skipped, saying so, without it.

- `tests/s5066_sis_test.cpp`: every implemented SIS primitive is encoded and compared with a
  byte vector written out by hand from the SIS table, then decoded back. Also covered: maximum
  field values, the unused nibble, a raw address field with size and group bits, the largest
  frame that fits, refusals (wrong length, wrong U_PDU size, tx mode 3, unhandled types), and
  framing (one byte at a time, garbage and false syncs, partial frames).
- `tests/s5066_dts_test.cpp`: the codec against corpus byte vectors (named in the test):
  both Annex C CRC worked examples and the WARNING D_PDU they come from; 22 address fields,
  m = 1 to 7; DATA-ONLY (9 vectors: every flag alone and together, EOW and EOT at their
  maxima, a 32-byte segment, a bad segment CRC with its header still decoded, the 1023-byte
  segment and the 1024-byte refusal); ACK-ONLY (4, up to 16 ack bytes); DATA-ACK (3);
  NON-ARQ-DATA (5); RESET/WIN-RESYNC (7); EXPEDITED-NON-ARQ-DATA (6, one a bad segment CRC);
  three broken frames; a byte stream with noise, a false sync and a broken header; the DATA
  C_PDU with DATA, CONFIRM and FAIL S_PDUs, with and without a TTD; the CAS C_PDUs 1 to 5
  (21 corpus vectors) and 11 refusals (trailing bytes, empty, Edition 4 and undefined types).
  Then the CAS and ARQ engine together, in virtual time over a lossy half-duplex channel
  (every transfer now makes its link first): 2054 bytes at 0, 10 and 30 %
  loss; 100 C_PDUs (300 D_PDUs, sequence numbers wrapping) through a window of 16 at 30 %
  loss, in order; data both ways at once (DATA-ACK); a time to die passing mid-transfer
  (reason 1, DROP D_PDUs, then the next C_PDU still arrives); a node nobody answers
  (reason 3: the link is never made); and non-ARQ sent twice and delivered once, with no link.
  Then the link: set-up clean and at 30 % loss (REQUEST, ACCEPTED, one FULL RESET each way,
  no data before it); tear-down after `link_idle_ms` and a new link on demand; a BREAK nobody
  confirms; the receiver restarted mid-transfer (WARNING, reason 3, new link, the U_PDU sent
  again arrives once); the sender restarted mid-transfer (the peer's stale part never
  delivered); crossed REQUESTs, both sent and with the higher node's still queued (one
  link at each end, the lower address the caller, one FULL RESET CMD, from it, both C_PDUs
  confirmed and nothing rejected; the queued REQUEST never sent); a called end with data
  when the link is made (its data waits for the caller's reset: both confirmed); and 2054
  bytes through fades of mean 20 s good and 4 s bad
  plus 10 % loss, three seeds. Then channel access per peer, gated, as s5066-node runs it with
  ALE and a modem. A stand-in ALE link takes 6 s and drops after A's first data transmission
  (`max_tx_ms` 8000). The first new link fails and both nodes drop what waits (`discard()`); the
  next is made. No transmission may start while the link is down, and the transfer must still
  complete exact.
- `tests/test_s5066_link.py`: the link between the real programs, at 600 bps, 50 ms delay,
  300 ms turnaround, with 6-nibble addresses (0x100101, 0x100102) so that tshark decodes
  every D_PDU (below): set-up order, tear-down when idle (`link_idle_ms` 4000) and at
  shutdown, the receiver and the sender each killed (SIGKILL) and restarted mid-transfer
  (`max_tx_ms` 8000, so the transfer spans several transmissions). The last test runs tshark
  over every D_PDU of those cases: all decoded, 0 malformed, both CRCs correct, and the
  RESET/WIN-RESYNC, WARNING and CAS fields as sent.
- `tests/s5066_appa_test.cpp`: the Appendix A DTE. Byte vectors for CONNECT, the keep-alive,
  TRANSMIT_ARM and a Data Transfer, with CRCs from the appendix's own listing; the A.5.3 CRC on
  the Annex C example; the parser through garbage, a false preamble and a bad CRC, one byte at
  a time. Then against a scripted modem: the connection steps in order; a 9000-byte
  transmission as FIRST ONLY, CONTINUATION and LAST, byte-exact, with START repeated until
  STARTED and the transmission done only at FLUSHED; a reception (carrier, data, no carrier);
  the keep-alive at 2 s and the close at 30 s; and refusals (version 11, no CONNECT in 3 s, a
  payload before the connection, a reserved command, a NACK, ERROR from the modem).
- `tests/test_s5066_modem.py` with `tests/s5066_audio_relay.py`: two nodes, each the DTE of its
  own m110_lan, the modems joined by the audio path ("The modem back end"). One case per SNR:
  the CAS-1 link and one 2048-byte U_PDU on SAP 3, ARQ, A to B, the text "DE AAM402" and
  then binary bytes. It must arrive exact and once, and A's confirm must come after B's
  indication. With no noise, no D_PDU may be sent twice. Cases: no noise, 10 dB and 6 dB,
  at 600S; `S5066_MODEM_MODES` and `S5066_MODEM_SNRS` run others. It reports the link set-up
  time, the indication and confirm times, transmissions and air time each way,
  retransmissions, expired answer waits, lost bursts, deaf blocks, and the time from each
  burst's end on the air to the far node's first D_PDU of it ("end-to-data"; m110_lan's own
  `rx:` lines start at preamble sync now, so they no longer time it), and writes them to
  `$TMPDIR/s5066-modem-results.json`. `test_lost_burst` mutes one transmission after its
  preamble (no noise): B's answer to the data, lost at A ("lost-answer"), and A's data, lost
  at B ("lost-data"). It requires a node to log the burst lost, and reports the recovery time,
  from the end of the lost transmission on the air to A's confirm, and the time from that end
  to A's next keying. `S5066_MODEM_NODE_CONF` replaces the node timers (lines separated by
  `;`), and `S5066_MODEM_LOST` picks lost cases. Start-up waits for each m110_lan's `ready:`
  line, which it logs once its sockets listen, and never connects to its DTE port: m110_lan
  takes any connection there as its one DTE (A.4.1), so a readiness probe that m110_lan had
  not yet seen close turned the node away ("tcp: second DTE rejected", and "channel lost:
  Connection reset by peer" at the node). Each case requires a clean start-up: no node lost
  its modem connection before it first came up, and no modem rejected a DTE.
  *Until 2026-11-24 (radio prep) the harness probed m110_lan's DTE port with a connection
  (`wait_port`). In a run at load average 21 the node was rejected and reconnected 1.0 s later,
  with no harm: the transfer of that run failed for another reason, an answer wait that ran
  out while the far modem was still decoding ("Measured, 2026-11-24 (radio prep)").*
- `tests/test_s5066_ale.py`: the modem test's two stations, each with an `ale-link` beside its
  m110_lan on one audio path, and channel access through ALE: the ALE link first, then the
  transfer, then the release; and a peer whose ALE address nobody holds, rejected with reason 3.
  `docs/ale-link.md` describes it and gives its figures.
- `tests/test_s5066_node.py`: the SIS tests of step 1, unchanged except that the nodes are
  joined by s5066-channel at 1 Mbps with no delay or loss, where the stub was. Node A also
  has a peer, 0x103, that no node answers for: its request is rejected with reason 3 after
  `link_timeout_ms` (500 ms in the test). Its last test is the SIS Wireshark check (stage 8
  exit test 1), as before.
- `tests/test_s5066_arq.py` (stage 8 exit test 2): fresh channel and nodes per case, at
  600 bps, 50 ms one-way delay, 300 ms turnaround. A 2048-byte U_PDU on SAP 3, ARQ, from A
  to B, at 0 %, 10 % and 30 % D_PDU loss and at a bit error rate of 1e-4: it arrives exact,
  and A's confirm comes after B's indication. Five U_PDUs with in-order delivery at 30 %
  loss arrive in order. A 2048-byte U_PDU with TTL 1 (2 s), sent once the link is made, is
  rejected with reason 1, B's client gets nothing, and the next U_PDU is confirmed. The
  2048-byte transfer again through fades (burst loss), at two fade settings, and once with a
  500 ms receiver turnaround besides. Retransmissions are counted from the
  channel's pcap with a D_PDU reader of the test's own, written from WS. The last test runs
  Wireshark's s5066dts dissector over every D_PDU recorded.

  It finds tshark through `$TSHARK`, then `PATH`, and is skipped, saying so, without it. The
  tshark used was 4.2.2 (Ubuntu noble), fetched with `apt-get download` and unpacked with
  `dpkg -x` under the git-ignored `.tmp/tshark/`, nothing installed:

  ```
  R=$PWD/.tmp/tshark/root
  LD_LIBRARY_PATH=$R/usr/lib/x86_64-linux-gnu WIRESHARK_DATA_DIR=$R/usr/share/wireshark \
    TSHARK=$R/usr/bin/tshark python3 -I tests/test_s5066_arq.py
  ```

  The dissector skips a record shorter than 15 bytes (WS:895-899), which every ACK-ONLY
  between nodes 0x101 and 0x102 with an empty bitmap is (12 bytes), and so are a
  RESET/WIN-RESYNC (14) and a WARNING (12) between them. The test requires those, and only
  those, to go undecoded. Its TCP path cannot stand in: its length routine reads the fields
  at offset 0 of the segment whatever the offset of the D_PDU (WS:738-739, its own "XXX"
  comment), so every D_PDU after the first in a segment is misframed (seen with tshark
  4.2.2). The link tests use 6-nibble addresses instead, which make every D_PDU at least 15
  bytes; the address size is the sender's choice (MX C-0133).

## Measured, 2026-11-25 (streaming receive)

All on voror (6 cores, no radio), shared with other work: 75 bps BER and decode jobs on 3 to 5
cores, and a browser. The node is from branch `feat/s5066-streaming-timers`. m110_lan is the
modem repo's `origin/master` at 018f0c6 (the streaming receiver), and for the comparisons its
first parent 5de9f3f (whole-burst decode). Both were extracted with `git archive` and built out
of tree. The load average is the 1-minute figure before and after each run. "Guard" means the
node with `rx_guard_ms` 1500 holding ale-link's keying as well ("Carrier on this path"). "No
guard" means the same timers with `rx_guard_ms` 500 and no guard on ale-link's keying.

**What the test now measures.** With the streaming m110_lan, a burst's first D_PDU reaches the
far node during the burst, so "end-to-data" (from a burst's end to the far node's *first*
D_PDU after that end) found the next burst's D_PDU instead. `tests/test_s5066_modem.py` now
reports, per burst, against the end of its signal (the relay's last keyed block less m110_lan's
1 s tail, which the test sets with `--tx-tail`):

- **end-to-last**: the far node's last D_PDU of the burst. Negative when it came before the end:
  a burst's EOM is decoded while its flush bits are still on the air.
- **first-before-end**: how long before the end the far node had its first D_PDU.
- **quiet**: from a node's FLUSHED to the next carrier at its modem, the time the answer wait
  runs through (it pauses under carrier).
- **decode / burst**: m110_lan's own "decoded in" time over the burst's length. For the
  streaming receiver, that is the time it spent decoding while the burst arrived.

**`tests/test_s5066_modem.py` with the guard** (600S; `ack_wait_ms` 5000, `ack_wait_tx_pct` 0,
`link_timeout_ms` 90000, `rx_guard_ms` the modem default 1500). Three runs in a row at load 1.8
to 4.4, all pass. The three agree to 0.1 s on every time; run 1:

| case | set-up s | indication s | confirm s | retransmitted | waits expired | deaf blocks | recovery s | next key s | end-to-last s | data burst: first-before-end / end-to-last s | quiet s, short / after data | decode / burst, max |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| clean | 14.7 | 48.6 | 53.0 | 0 | 0 | 0 | - | - | -0.48 to 0.29 | 26.9 / 0.29 | 2.53 / 2.44 | 0.078 |
| snr-10 | 14.4 | 48.3 | 52.6 | 0 | 0 | 0 | - | - | -0.48 to 0.29 | 26.9 / 0.29 | 2.44 / 2.35 | 0.081 |
| snr-6 | 14.3 | 48.1 | 52.4 | 0 | 0 | 0 | - | - | -0.48 to 0.29 | 26.9 / 0.29 | 2.41 / 2.33 | 0.082 |
| lost-answer | 14.7 | 48.6 | 92.8 | 11 | 2 | 0 | 39.0 | 0.1 | -0.48 to 0.29 | 26.9 / 0.29 | 2.53 / 2.44 | 0.078 |
| lost-data | 14.7 | 85.9 | 90.4 | 11 | 1 | 0 | 41.1 | 4.7 | -0.48 to 0.29 | 26.9 / 0.29 | 2.53 / 2.44 | 0.078 |

No guard, the same three-run check at load 2.6 to 4.8, all pass: clean confirm 48.0 s, set-up
11.7 s, quiet 1.53 / 1.44 s. Lost-answer recovery was 37.8 s, but A keyed its repeat 0.9 s
before B unkeyed (next key -0.9), and B was deaf for 40 to 42 blocks of A's preamble. Lost-data
recovery was 40.1 s. The guard costs about 1 s at each of the transfer's turnarounds: 5.0 s on
the clean confirm, 1.2 and 1.0 s on the two recoveries.

The data burst is 32.7 s keyed. B had its first D_PDU 26.9 s before the burst's signal ended
and its last 0.29 s after. Recovery after a lost burst: 39.0 s lost-answer and 41.1 s
lost-data, against 54.0 to 56.5 and 84.7 to 86.8 s with the whole-burst m110_lan,
`ack_wait_tx_pct` 100 and `rx_guard_ms` 500 ("Measured, 2026-11-24 (radio prep)"). The modem
repo's own run of this test, with the streaming m110_lan and those old timers, gave 40.4 and
72.2 s (pennington_m110a_demod `docs/m110a-streaming-rx.md`, "STANAG 5066 over m110_lan"). So
the lost-data gain over that run, 31 s, is the shorter data wait. In lost-data, A keyed again
4.7 s after its lost burst ended, against 20.7 s with the 50 % wait.

**As committed** (`ack_wait_ms` 6000, `link_timeout_ms` 100000, the guard, and ale-link's
`HOLD` granted only on a clear channel; one run, load 4.3 to 5.4): all pass, every time within
0.1 s of the table above except lost-data. Lost-answer recovery 39.1 s, next key 0.1 s, 0 deaf
blocks. Lost-data recovery 42.5 s and next key 6.0 s: the data wait that recovers it is 1 s
longer.

**The slow decode exercised.** As in the 2026-11-24 runs, both m110_lan were pinned to one CPU
(`taskset`, CPU 5) at a raised nice, with one busy Python loop pinned to the same CPU at nice 0,
through a wrapper given as `$M110_LAN`. Each load was first calibrated with the whole-burst
m110_lan (5de9f3f), clean case only, with the old timers so that its run would finish. Then the
whole test was run with the streaming m110_lan, with the guard and the new timers:

| m110_lan nice | whole-burst decode / burst (5de9f3f) | streaming: result | end-to-last s | data burst: first-before-end / end-to-last s | quiet s, short / after data | streaming decode / burst: data burst, short bursts | recovery s, lost-answer / lost-data | load |
|---|---|---|---|---|---|---|---|---|
| 5 | 1.39 (44.3 s for the 31.9 s data burst, 3 bursts); the old timers' transfer rejected | pass, 5 of 5 cases | -0.48 to 0.46 | 26.9 / 0.43 to 0.46 | 2.81 / 2.45 | 0.038, 0.22 to 0.31 | 39.3 / 41.5 | 8.8 to 15.4 |
| 10 | 3.4 (8.6 s for each 2.5 s REQUEST); no link made, the old timers' transfer rejected | pass, 5 of 5 cases | -0.48 to 0.98 | 26.9 / 0.85 to 0.98 | 3.63 / 2.83 | 0.084, 0.60 to 0.84 | 40.4 / 42.6 | 8.4 to 8.8 |

The same two loads without the guard also passed 5 of 5, with quiet up to 1.99 / 1.45 s (nice
5) and 2.60 / 1.71 s (nice 10).

**The stream's lag behind real time.** At both loads the streaming decoder kept up with real
time, and its lag did not grow through the burst. The first D_PDU of the data burst came 26.9 s
before the end at every load (to the 0.1 s the test prints). The last came 0.29 s after the end
unloaded, 0.43 to 0.46 s at nice 5 and 0.85 to 0.98 s at nice 10. The far answer's quiet stayed
under 3.7 s, inside the 5 s wait. The 1.39x load is the one under which the old timers fail. At
3.4x the whole-burst m110_lan could not bring the CAS-1 link up at all. The short bursts' decode
ratio is higher than the data burst's (up to 0.84 at nice 10), because the start of a decode (the
search and two-stage AFC) costs the same for any burst length.

**Every other 5066 suite**, guard, the same build:

- `s5066_sis_test` 41 checks, `s5066_dts_test` 310 checks, `s5066_appa_test` 61 checks: 0 failed.
- `tests/test_s5066_node.py` (4 tests), `tests/test_s5066_link.py` (6) and
  `tests/test_s5066_arq.py` (10), with tshark 4.2.2 unpacked as above: all pass. s5066sis 50 of
  51 S_ primitives decoded (the one sent bytewise is not), 0 malformed. s5066dts link cases 114
  of 114 D_PDUs decoded, both CRCs correct. ARQ 219 of 311 D_PDUs decoded, both CRCs correct in
  every one, 0 malformed (92 under 15 bytes not dissected).
- `tests/test_s5066_ale.py`, three runs in a row at load 2.1 to 6.6: all 5 cases pass in every
  run. relink: 0 blocks with both stations keyed, 0 deaf, in each of 5 rounds. snr-10 confirmed
  at 58.9 s. release-under-modem had 48 blocks with both stations keyed (139 without the guard),
  which it did not then assert (below).
- As committed, three runs in a row at load 3.3 to 6.0: all 5 cases pass in every run.
  release-under-modem now asserts 0 blocks with both stations keyed, and had 0. Its TWAS keyed
  0.32 s after A's modem, as on 2026-11-24 (radio prep), and its confirm came at 83.8 s against
  81.0 s. relink 0 both keyed, 0 deaf; snr-10 confirmed at 58.9 s.
- `tests/test_ale_link.py`: ale-link alone, no s5066-node, and nothing in it changed on this
  branch. Its gaps-load case runs 12 load processes of its own and fails when the host's load
  goes much past that. Without the guard, three runs passed with the case's own load reading
  12.8 to 14.6. With it, six failed reading 19.5 to 20.3, while two other jobs held 5 cores. Side by side, one run each in a row: this branch passed at 12.5;
  the branch without the guard failed at 15.6 (3 of 5 cycles); saga/main 42a12f0 failed at 18.1
  (2 of 5 cycles).

**Why the guard.** Without it, `tests/test_s5066_ale.py`'s relink case failed in every run:
both stations were keyed at once for 21 blocks in each of 5 rounds, and B was deaf for those
blocks. The relink case alone, side by side under the same load:

| node | m110_lan | relink |
|---|---|---|
| no guard | 018f0c6 (streaming) | fail, 21 blocks a round (3 runs) |
| saga/main 42a12f0 (old timers, no guard) | 018f0c6 (streaming) | fail, 21 blocks a round |
| no guard | 5de9f3f (whole-burst) | pass, 0 |
| saga/main 42a12f0 | 5de9f3f (whole-burst) | pass, 0 |
| guard | 018f0c6 (streaming) | pass, 0 (4 runs) |

Round 1, from the logs: B's BREAK CONFIRM burst reached A's node during the burst. A's
m110_lan dropped carrier 0.5 s (`--rx-gap`) after the EOM, while B was still keyed through its
1 s tail of silence. A's node then asked ale-link for the RELEASE at once (`ale_release_ms` 0),
and ale-link A keyed its TWAS 0.21 s before B unkeyed. With the whole-burst decoder, NO CARRIER
came after the decode, after B had unkeyed. In the modem test's lost-answer, A's modem dropped
carrier 1.1 s after the mute began (one interleaver block plus `--rx-gap` with no signal), and
A's repeat began 0.9 s before B unkeyed.

**release-under-modem: B keyed over A's TWAS.** The case has the test send RELEASE to ale-link A
while A's modem sends the data. ale-link A keys its TWAS once the modem is quiet, 0.32 s after
the modem's transmission. With the whole-burst m110_lan, B answered the data about 10 s after
it, long after that TWAS. With the streaming m110_lan, B's carrier fell 0.5 s after the data
burst ended. With the guard, B asked ale-link B for the radio (HOLD) 1.5 s later, 0.7 s into A's
1.18 s TWAS. ale-link B had already decoded a word of it, granted the hold in 3 ms, and B's
modem keyed over the TWAS's last 0.48 s (48 blocks, B deaf for all of them; without the guard
the same thing happened earlier, 118 blocks). B's node cannot hear ALE signalling: its modem
reports only 110A carrier. ale-link can, so it now grants `HOLD` only when its level detector
reads the channel clear and no frame is arriving (`docs/ale-link.md`, "One radio, two
programs"). `build/ale_link_test` checks it: a hold asked 0.3 s into a far TWAS is granted
574 ms after the TWAS ends. With that check taken out, the same test fails (held at once, the
TWAS still 866 ms from its end).

**Not measured; inferred or not determinable:**

- A far decoder slower than real time. Neither load here made the streaming receiver fall
  behind, so the flat wait was never short.
- A long interleaver (600L and the other L modes, 4.8 s span). The wait there is inferred above
  ("Timers on this path"), not run.
- A burst lost earlier in a longer far transmission. NO CARRIER then comes 1.1 s after the
  signal went, and the far transmitter may stay keyed far longer than the 1.5 s guard. No guard
  of fixed length covers that; a received EOT would (choice 12).

## Measured, 2026-11-24 (radio prep)

The modem test's start-up, and the CAS-1 changes ("Crossed requests", "The called end waits
for the caller's reset"), from a fresh build (`build-s5066-radio-fresh`) of branch
`fix/ale-5066-radio-prep`, m110_lan from the modem repo's `origin/master` at a9ca0e8 in
`local/modem-build`, on Saga with load average 20 to 27 from other work. The ALE figures of
the same runs are in `docs/ale-link.md`, "Measured, 2026-11-24 (radio prep)".

**Start-up.** In the run at load average 21 that prompted this (before this branch), the
harness's readiness probe was still connected as m110_lan's DTE when node A connected: m110_lan
logged "tcp: second DTE rejected" and node A "channel lost: Connection reset by peer". Node A
connected again 1.0 s later and its Appendix A connection came up; the reset did no harm. That
run's transfer failed later, for the reason under "Run 5" below: A's answer wait ran out 21.4 s
after A's 2252-byte burst had been reported FLUSHED, while m110_lan B was still decoding it
(19.4 s), and A retransmitted. With the harness waiting for m110_lan's `ready:` line, five runs
of `tests/test_s5066_modem.py` in a row, 25 transfers, had 0 DTE rejections and 0 modem
connections lost before they came up.

**Five runs of the modem test** (5 cases each; s from the request; "end-to-data" is the time
from a burst's end on the air to the far node's first D_PDU of it, largest of the run):

| run | load average (1 min, at the end) | clean confirm | snr-10 confirm | snr-6 confirm | lost-answer recovery | lost-data recovery | largest end-to-data | result |
|---|---|---|---|---|---|---|---|---|
| 1 | 27.1 | 67.8 s | 66.8 s | 66.4 s | 55.6 s | 71.5 s | 13.4 s | pass |
| 2 | 21.5 | 67.1 s | 65.8 s | 65.4 s | 55.4 s | 70.7 s | 12.9 s | pass |
| 3 | 20.1 | 67.7 s | 66.2 s | 65.9 s | 54.6 s | 71.1 s | 13.1 s | pass |
| 4 | 19.9 | 69.1 s | 67.8 s | 66.3 s | 54.3 s | 71.0 s | 13.5 s | pass |
| 5 | 25.8 | 71.5 s | 183.7 s (22 retransmitted, 2048 deaf blocks) | rejected, reason 3 | 61.0 s | 74.3 s | 19.9 s | fail |

**Run 5** failed in the same way as the run that prompted this, and not at start-up (clean).
The far modem's decode of the 2252-byte burst grew from 11 to 13.5 s to 15 to 20 s, and the
answer wait of this test (`ack_wait_ms` 5000, `ack_wait_tx_pct` 50: 21 s for that burst, "Timers
on this path") ran out first; A retransmitted while B's acknowledgement was coming, and in
snr-6 the waits ran out until `link_timeout_ms`. The node cannot see the far modem's decode:
m110_lan holds carrier through its own decode only. So under this host's load the test's
timers were too short in one run of five; NOT DETERMINABLE from five runs how often. Longer waits would trade
recovery time for it; this branch does not change them.

**Five runs again with `ack_wait_tx_pct` 75** (from 50; the same build, load average 12 to
26). The lost-burst recovery times are from the end of the muted transmission to A's confirm;
the reference is the run with the lost-burst rule above, 52.6 and 68.4 s at 50 and a lightly
loaded host, and the five runs at 50 above gave 54.3 to 61.0 and 70.7 to 74.3 s:

| run | load average (1 min, at the end) | clean confirm | snr-10 | snr-6 | lost-answer recovery | lost-data recovery | largest end-to-data | result |
|---|---|---|---|---|---|---|---|---|
| 1 | 25.4 | 74.7 s | 73.2 s | 73.5 s | 55.5 s | 82.8 s | 18.6 s | pass |
| 2 | 23.4 | 83.4 s | 66.3 s | 65.5 s | rejected, reason 3 | 94.2 s | 25.9 s | fail |
| 3 | 22.2 | 73.8 s | 70.7 s | 68.1 s | 56.0 s | 79.6 s | 18.3 s | pass |
| 4 | 23.1 | 81.2 s | 80.9 s | 80.5 s | 59.9 s | 84.6 s | 23.6 s | pass |
| 5 | 12.5 | 66.1 s | 64.7 s | 63.1 s | 55.6 s | 81.3 s | 14.0 s | pass |

m110_lan's own decode of the 31.8 s data burst over these runs: 0.34 to 0.89 times the burst
(30 bursts; the six slowest 0.74 to 0.89). Run 2's lost-answer failed this way: B's answer to
the data was muted, as the case does; A's wait then ran out and A sent the data again; B took
28.52 s to decode that copy (0.89 times), so A's next 29.4 s wait ran out too, and the two
expired data waits made 60 s, `link_timeout_ms`, and the link was declared lost. Lost-data
recovery was 79.6 to 94.2 s, against 70.7 to 74.3 s at 50 (the wait that recovers it is
longer); lost-answer 55.5 to 59.9 s, against 54.3 to 61.0 s. Start-up: 0 DTE rejections over the 25 transfers. Which values make the test
pass under this host's load is NOT DETERMINABLE from these runs; a decode of 0.89 times the
burst needs a wait of at least 5 s plus about 90 % (inference, as for 75 above), and
`link_timeout_ms` with room for more than two such waits.

**Five runs with `ack_wait_tx_pct` 100 and `link_timeout_ms` 120000** (the same build; load
average at the end of each run 15.7, 25.4, 20.0, 5.6 and 5.0): all five passed, 25 of 25
transfers, 0 DTE rejections.

| run | clean confirm | snr-10 | snr-6 | lost-answer recovery | lost-data recovery | largest end-to-data |
|---|---|---|---|---|---|---|
| 1 | 64.9 s | 64.6 s | 64.3 s | 55.6 s | 85.5 s | 11.3 s |
| 2 | 65.7 s | 65.1 s | 65.5 s | 55.5 s | 86.3 s | 11.7 s |
| 3 | 66.1 s | 66.1 s | 64.6 s | 56.5 s | 86.8 s | 12.5 s |
| 4 | 63.5 s | 63.0 s | 62.4 s | 55.0 s | 84.9 s | 11.5 s |
| 5 | 63.4 s | 62.9 s | 62.5 s | 54.0 s | 84.7 s | 10.1 s |

Recovery after a lost burst, lost-answer and lost-data: 54.0 to 56.5 and 84.7 to 86.8 s here,
against 52.6 and 68.4 s in the reference run at 50; lost-data costs about 16 s more, the
longer wait that recovers it. These runs did not test the slow decode the values are for:
m110_lan decoded the data bursts in 0.32 to 0.40 times the burst (30 bursts), against up to
0.89 in the runs that failed. That 100 covers a 0.89 decode is inference ("Timers on this
path"), not measured. `tests/test_s5066_ale.py` at these values (its transfer, drop and
release-under-modem cases take them; relink sets its own waits): all 5 cases passed, with the
drop case at 0 retransmissions and 0 overlap, and the TWAS under the modem 0.32 s after the
modem's transmission ended.

**The slow decode exercised** (`ack_wait_tx_pct` 100, `link_timeout_ms` 120000, the same
build). Both m110_lan processes were pinned to one CPU (`taskset -c 0`) at nice 1, with one
busy Python process pinned to the same CPU, through a wrapper given as `$M110_LAN`; host load
average 13 to 17. Calibration, clean case alone: the same with nice 0 gave decodes of 0.75 times
the burst (pass); nice 1, 0.98 (pass); two busy processes at nice 0, 1.11 to 1.13 (fail); one
at nice 3, 1.21 to 1.50 (fail). Then three full runs at nice 1, one busy process, stopping at
the first failure. Ratios are m110_lan's own `decoded in` over the 31.8 s data burst, each
data burst of the case in order:

| run | clean | snr-10 | snr-6 | lost-answer | lost-data | result | lost-answer / lost-data recovery |
|---|---|---|---|---|---|---|---|
| 1 | 0.90: 89.2 s | 0.87: 86.6 s | 0.81: 83.7 s | 0.98, 0.98 | 0.97 | pass | 77.0 / 107.3 s |
| 2 | 0.76: 82.3 s | 1.00: 89.7 s | 1.17, 1.03: 162.5 s, 11 retransmitted | 0.81, 0.81 | 0.77 | pass | 71.0 / 100.4 s |
| 3 | 1.36, 1.31, 1.41: rejected | 1.45, 1.35, 1.29: rejected | 1.38, 1.30, 1.11, 1.18, 1.18, 1.19: rejected | 1.06, 1.06: passed | 1.27, 1.26: rejected | fail | 79.8 s / - |

So at decodes of 0.76 to 1.06 times the burst every case completed, the 1.17 one by a
retransmission; in run 3 the same setting gave 1.06 to 1.45 times (the host's other load,
not controlled, rose), and every case whose first data decode was 1.27 times or more was
rejected, reason 3, when `link_timeout_ms` ran out. That matches the inference under "Timers
on this path", which put the limit of these waits near 1.09 times. The recovery times grew
with the decode: 71.0 to 79.8 s for lost-answer and 100.4 to 107.3 s for lost-data, against
54.0 to 56.5 and 84.7 to 86.8 s with decodes of 0.32 to 0.40 times. The timers were not
changed again: a far modem that decodes slower than about 1.1 times the burst needs the
streaming receiver, or longer waits.

**CAS-1.** `build-s5066-radio-fresh/s5066_dts_test`: 310 checks, 0 failed, with the crossed
REQUESTs both sent (A sent 1 REQUEST, B 1 REQUEST and 1 ACCEPTED; A kept its call, B withdrew)
and with B's REQUEST still queued (B sent no REQUEST, 1 ACCEPTED); in both one FULL RESET CMD,
from A, and both 500-byte C_PDUs confirmed. With the called end's wait for the caller's reset
taken out, both crossed cases and the called-end case fail (4 checks): the called node's data is
rejected by the caller's reset.

## Measured, 2026-11-24 (carrier at preamble sync)

All on one host, no radio: two nodes from a fresh build (`build-s5066-fresh`), two m110_lan from
the modem repo's `origin/master` at a9ca0e8, extracted with `git archive` and built out of tree
into this repo's git-ignored `local/modem-build`, and the audio relay between them (AWGN only).
Load average 0.8 to 7.5 during the runs. "Before" is the node at fabc99e (`build-s5066-base`)
with its timers (`ack_wait_ms` 15000, `ack_wait_tx_pct` 100, `link_timeout_ms` 120000), against
the same m110_lan. Times run from the S_UNIDATA_REQUEST. "end-to-data" is from the end of each
burst on the air (m110_lan's 1 s tail included) to the far node's first D_PDU of it.

**`tests/test_s5066_modem.py` as committed** (600S; `ack_wait_ms` 5000, `ack_wait_tx_pct` 50,
`rx_guard_ms` 500): one 2048-byte U_PDU on SAP 3, ARQ, A to B.

| case | SNR dB | set-up s | indication s | confirm s | bps | transmissions A / B | retransmitted | waits expired | end-to-data s |
|---|---|---|---|---|---|---|---|---|---|
| no noise | - | 14.9 | 59.0 | 63.2 | 259 | 4 / 3 | 0 | 0 | 0.2-9.8 |
| AWGN | 10.0 | 14.4 | 58.5 | 62.6 | 262 | 4 / 3 | 0 | 0 | 0.1-9.8 |
| AWGN | 6.0 | 14.3 | 58.3 | 62.4 | 263 | 4 / 3 | 0 | 0 | 0.1-9.7 |

Before, no noise: set-up 14.8 s, indication 58.9 s, confirm 63.2 s, 0 retransmitted, 0 waits
expired, end-to-data 0.2-9.8 s (one run). Against the 1af44e2 figures above (set-up 14.8 s,
confirm 64.5 s), the clean transfer is the same within a second. The timers do not set its
length: no wait expires in it, and every step is air time, decode and guard. B now sends 3
transmissions, not 4. Its acknowledgement and DATA DELIVERY CONFIRM went in one transmission in
both counts; the fourth in the old runs is not explained by these logs (NOT DETERMINABLE from
the runs kept). In every case the U_PDU arrived exact and once, A's confirm came after B's
indication, no burst went undecoded, 0 deaf blocks, 0 audio dropped, 0 late relay blocks.

Measured on these runs: carrier at the far node 0.65 s after keying, every burst; from A's
FLUSHED to the answer's carrier, 1.9 to 2.3 s for the set-up answers and 12.5 to 12.7 s after
the 32 s data transmission; B's decode of the 31.9 s data burst 10.1 to 10.2 s, of a 2.5 s
burst 0.7 to 0.8 s.

**A lost burst** (`test_lost_burst`, no noise, the relay muting one transmission from 1.2 s
after keying to its end, so the far modem syncs on the preamble and decodes nothing).
Recovery is from the end of the lost transmission on the air to A's confirm; "next key" is from
that end to A's next keying. One run each.

| case | node, timers | confirm s | recovery s | next key s | retransmitted | waits expired | lost bursts seen |
|---|---|---|---|---|---|---|---|
| lost-answer | before: fabc99e, 15000 / 100 | 147.7 | 84.9 | 21.9 | 11 | 2 | (not counted) |
| lost-answer | lost-burst rule, 15000 / 100 | 127.0 | 64.2 | -0.5 | 11 | 2 | 1 |
| lost-answer | after: lost-burst rule, 5000 / 50 | 115.4 | 52.6 | -0.5 | 11 | 2 | 1 |
| lost-data | before: fabc99e, 15000 / 100 | 143.2 | 95.0 | 47.3 | 11 | 1 | (not counted) |
| lost-data | lost-burst rule, 15000 / 100 | 143.2 | 95.0 | 47.2 | 11 | 1 | 1 |
| lost-data | after: lost-burst rule, 5000 / 50 | 116.5 | 68.4 | 20.7 | 11 | 1 | 1 |

- **lost-answer.** B's acknowledgement and DATA DELIVERY CONFIRM, lost at A. With the rule, A's
  modem dropped carrier with no data and A repeated its 11 D_PDUs 0.5 s later, 0.5 s before B
  unkeyed (inside B's silent tail; "Carrier on this path"). Before, A had about 35 s of its
  48 s wait left. B's own wait for its CONFIRM ran out first, B sent the CONFIRM alone (80.5 s
  from the request), A acknowledged it, and A's data wait still ran out after, so A repeated the
  11 D_PDUs anyway, at 100.0 s.
- **lost-data.** A's 32 s data transmission, lost at B. B waits for nothing, so the rule does
  not act there (B logs the lost burst only), and A has no carrier to read: A repeats when its
  wait runs out, 47 s after the transmission ended with the old timers and 21 s with the new.
  The whole 26.7 s gain is the timers.
- What the remaining recovery is, after (from the logs): A's 32 s repeat, B's 10 s decode, and
  then B's lost CONFIRM. B sent its acknowledgements first and its CONFIRM 5.3 s later in a
  transmission of its own, once its own answer wait had run out. A's repeat carried no
  acknowledgement of that CONFIRM, but the engine reads an acknowledgement, not its absence, as
  loss (MX C-0908); left as it is.

**Not measured; inferred or not determinable:**

- A burst faded part-way through a long far transmission, where NO CARRIER comes well before the
  far side unkeys. The node would key over it. Inferred from the lost-answer timeline; not run.
- A false preamble sync on noise, which would end a wait early and send a repeat. None seen at
  6 dB (0 lost bursts in the noise cases). Not run lower.
- A far decode slower than 0.58 times the burst, where the new data wait runs out during it. The
  repeat should then queue behind the first burst at the far modem rather than collide (from
  m110_lan's "one reception at a time"). Not run.
- Real radios, real HF fading, another vendor's Appendix A modem: as above.

## Measured, 2026-11-24 (modem back end)

*Against m110_lan at 1af44e2, before it raised carrier at preamble sync; kept as measured then.
The node's timers in it are superseded by "Measured, 2026-11-24 (carrier at preamble sync)".*

All on one host, no radio: two nodes from a fresh build (`build-s5066-modem-fresh`), two
m110_lan from the modem repo's `master` at 1af44e2, built out of tree into this repo's
git-ignored `local/modem-build`, and the audio relay between them (AWGN only). The host was
shared, with a load average of 7.7 to 13 during the runs, and its decode times depend on that.
Times run from the S_UNIDATA_REQUEST, so every one includes the CAS-1 link set-up. "set-up" is
to A's receipt of the FULL RESET ACK. "SNR" is what the relay measured at B's receiver (A's
was within 0.04 dB). "end-to-data" is from the end of each burst on the air (m110_lan's 1 s
tail included) to the far node's first byte of it.

**`tests/test_s5066_modem.py` as committed** (600S; `ack_wait_ms` 15000, `ack_wait_tx_pct`
100, `rx_guard_ms` 500): one 2048-byte U_PDU on SAP 3, ARQ, A to B.

| case | SNR dB | set-up s | indication s | confirm s | bps | transmissions A / B | air A / B s | retransmitted | end-to-data s |
|---|---|---|---|---|---|---|---|---|---|
| no noise | - | 14.8 | 60.2 | 64.5 | 254 | 4 / 4 | 42.0 / 10.5 | 0 | 0.2-11.1 |
| AWGN | 10.0 | 14.7 | 59.8 | 64.2 | 255 | 4 / 4 | 42.0 / 10.6 | 0 | 0.2-10.7 |
| AWGN | 6.0 | 14.9 | 60.1 | 64.4 | 255 | 4 / 4 | 42.0 / 10.6 | 0 | 0.2-10.9 |

In each, the U_PDU arrived exact and once, A's confirm came after B's indication, no answer
wait expired, no burst went undecoded, and no far-side signal was lost to keying (0 deaf
blocks before the confirm). Where the 64.5 s went, no noise (from the logs): set-up 14.8 s,
four short transmissions of 2.0 to 2.6 s each, hand-over to FLUSHED, each decoded 0.2 to 0.5 s
after it ended. Then A's 2252-byte transmission: 32 s, hand-over to FLUSHED. B's first byte
came 11.1 s after the burst ended, its indication about 1 s later (`--rx-fast` delivery), and
its acknowledgement and DATA DELIVERY CONFIRM went in one 2.6 s transmission. The relay held
real time throughout (0 late blocks).

**Other runs, the same code** (`S5066_MODEM_MODES`, `S5066_MODEM_SNRS`; one run each):

| mode | case | SNR dB | set-up s | indication s | confirm s | bps | retransmitted | note |
|---|---|---|---|---|---|---|---|---|
| 600S | AWGN | 3.0 | 14.9 | 61.6 | 66.1 | 248 | 0 | |
| 600S | AWGN | 1.0 | 15.5 | 62.1 | 66.8 | 245 | 0 | |
| 600S | AWGN | -2 | - | - | - | - | - | squelch fails, no REQUEST through (item 4 above); stopped |
| 2400S | no noise | - | 13.2 | 26.6 | 30.0 | 546 | 0 | data burst 9.3 s, hand-over to FLUSHED |
| 2400S | AWGN | 10.0 | 13.9 | 29.8 | 34.2 | 480 | 0 | |
| 2400S | AWGN | 8.0 | 13.3 | 26.6 | 30.2 | 542 | 0 | |
| 2400S | AWGN | 7.0 | 13.1 | 34.1 | 37.5 | 437 | 1 | FSN 6 lost from the data burst; that D_PDU alone sent again |
| 2400S | AWGN | 6.0 | - | - | - | - | - | every burst refused (item 5 above); rejected, reason 3, at 136 s |
| 600L | no noise | - | 102.9 | 157.2 | 172.2 | 95 | 0 | 600S timers: REQUEST and FULL RESET sent twice, 1342 deaf blocks |
| 600L | AWGN | 10.0 | 102.8 | 158.1 | 173.2 | 95 | 0 | the same, 1338 deaf blocks |

At 2400S, 7 dB, B received FSN 0 to 5 and 7 to 10 of the first data burst and FSN 6 alone in
the repeat; no D_PDU arrived with a bad segment CRC. A D_PDU lost whole points to a damaged
header that the deframer skipped (inference: the node counts bad segment CRCs, not skipped
headers).

**The first runs, before `ack_wait_tx_pct`** (600S, no noise): with `ack_wait_ms` 12000 flat,
A's request was rejected, reason 3, after 599 s, the two sides keying over each other. With
25000 flat, the U_PDU was confirmed after 363 s and 55 retransmitted D_PDUs, recovered by ARQ
from losses that were all collisions, half duplex (see "Timers on this path"). B's decode of
the 32 s burst took 11.3 s in the first and 33.1 s in the second.

**Not measured; inferred or not determinable:**

- A real HF path. The relay adds AWGN only: no fading, multipath, Doppler or frequency offset.
  Whether 600S keeps its margin over 2400S there is not determinable from these runs.
- Real radios: their keying and receive turnaround, and a sound card in place of the pipes.
- The SNR at which 600S starts losing D_PDUs on this path. NOT DETERMINABLE here: it lies
  below the -2 dB at which m110_lan's squelch stops finding bursts. A level-independent burst
  detector (item 4) or a fixed squelch per run would answer it.
- Decode time on an idle host, or on the host the node will run on. The 11.3 s and 33.1 s for
  one 32 s burst differ only by the load (inference).
- Another vendor's Appendix A modem. The DTE was tested against m110_lan and against the
  appendix's own byte layouts, nothing else.
- The UDP data socket (A.5.2): not used by the node.
- That `ack_wait_tx_pct` 100 suits every load. It covered a 1.0x decode here (33.1 s for a
  32 s burst); a slower host would need more.

## Measured, 2026-11-24

All on one host, over s5066-channel, from a fresh build (`build-s5066-fresh4`), with tshark
4.2.2 unpacked as above. Nothing here has been near a modem or a radio. Every transfer now
makes its CAS-1 link first, so every time includes the set-up.

**Exit test 2, ARQ loopback** (`tests/test_s5066_arq.py`; 600 bps, 50 ms one-way delay,
300 ms turnaround, 200-byte segments, `ack_wait_ms` 3000). One 2048-byte U_PDU on SAP 3,
ARQ, A to B; time from the request to A's confirm; D_PDUs counted from the channel's pcap
and stats, both directions for loss:

| case | time | throughput | data D_PDUs new / again | lost (in fades) | ACK-ONLY | DATA-ACK |
|---|---|---|---|---|---|---|
| no loss | 33.7 s | 486 bps | 11 / 0 | 0 | 3 | 1 |
| 10 % D_PDU loss (seed 10) | 37.7 s | 434 bps | 11 / 1 | 1 | 3 | 1 |
| 30 % D_PDU loss (seed 30) | 55.7 s | 294 bps | 11 / 3 | 6 | 7 | 1 |
| BER 1e-4 (seed 4) | 43.5 s | 376 bps | 11 / 3 | 0 (3 errored) | 3 | 1 |
| fades 20 s / 4 s (seed 41) | 43.5 s | 377 bps | 11 / 3 | 3 (3) | 3 | 1 |
| fades 10 s / 5 s (seed 42) | 136.2 s | 120 bps | 11 / 31 | 35 (35) | 11 | 1 |
| fades 20 s / 4 s, receiver turnaround 700 ms, `rx_guard_ms` 400 (seed 43) | 58.9 s | 278 bps | 11 / 8 | 8 (8), 0 deaf | 3 | 1 |

The fade model is the channel's Gilbert-Elliott-style one: good and bad spells with
exponential lengths of the means given (`--ge-good-ms`, `--ge-bad-ms`), every D_PDU that
overlaps a bad spell lost (`--ge-bad-loss 1`), no independent loss besides. The spells the
runs met: 20 s / 4 s, seed 41: 1 bad spell, 6.0 of 45.3 s bad; 10 s / 5 s, seed 42: 13 bad
spells, 63.8 of 137.9 s bad (46 %, against a mean of 33 %); with the receiver turnaround,
seed 43: 2 bad spells, 18.0 of 61.4 s bad. In every case the U_PDU arrived exact and A's
confirm came after B's indication.

The independent-loss rows sit 1 to 11 s above the 2026-11-23 ones. Part of it is the link
set-up (1.9 s below); the rest is the seeds' draws falling on different D_PDUs now that the
set-up D_PDUs come first (inference: the same seeds, a different sequence).

- Five U_PDUs (150 to 310 bytes) with in-order delivery at 30 % loss (seed 31): delivered in
  order and all confirmed; 8 data D_PDUs new, 3 again.
- A 2048-byte U_PDU with TTL 1 (2 s), sent once the link was made, at 30 % loss (seed 5):
  rejected with reason 1 after 2.0 s; B's client got nothing in the following 45 s; 12 DROP
  D_PDUs went; the next U_PDU was confirmed. Before `link_tries` went to 10, this case's
  first U_PDU found its link failed after 5 REQUESTs: 3 of 5 REQUESTs and both ACCEPTEDs lost
  to the seeded draws.
- tshark s5066dts over the 304 D_PDUs of those ten runs: 224 decoded, both CRCs "(Correct)"
  in every one, 0 malformed. The other 80 are under 15 bytes (empty ACK-ONLY, RESET/WIN-RESYNC,
  WARNING between 3-nibble addresses), which the dissector skips (WS:895-899).
- Two defects these runs found, both fixed before the numbers above: the link timeout ran
  through our own transmissions (choice 11; fades 10 s / 5 s lost a live link after about
  60 s), and a single-D_PDU answer fell in a 700 ms receiver turnaround every time (choice 23;
  11 of 11 FULL RESET ACKs lost, the link never made).

**The link** (`tests/test_s5066_link.py`; 600 bps, 50 ms delay, 300 ms turnaround,
addresses 0x100101 and 0x100102):

- Set-up: REQUEST, ACCEPTED, FULL RESET CMD, FULL RESET ACK, in that order, 1.9 s from
  the REQUEST to the ACK (pcap); no data before the ACK; a 282-byte U_PDU confirmed 8.3 s
  after the request.
- Tear-down when idle (`link_idle_ms` 4000): the caller's BREAK (reason 4) 5.4 s after the
  confirm, answered by BREAK CONFIRM; the next U_PDU made a new link and was confirmed.
- Tear-down at shutdown: SIGTERM to A sent BREAK (reason 6), B confirmed, A exited 0.
- Receiver killed and restarted mid-transfer (`max_tx_ms` 8000): A's request rejected,
  reason 3, 3.3 s after the restart, after the new B's WARNING (reason 1); the client sent it
  again, and the 2048 bytes were confirmed 42.2 s after the restart, delivered once, exact.
- Sender killed and restarted mid-transfer: the new A's first REQUEST collided with B's
  acknowledgements to the old A; the new A answered those with WARNING (reason 1), B dropped
  its stale link, and A's repeated REQUEST made a fresh one (REQUEST, WARNING, REQUEST,
  ACCEPTED, FULL RESET CMD, ACK). The new U_PDU was confirmed 18.0 s after the restart, and
  B's client never got the old part.
- tshark s5066dts over the 106 D_PDUs of those five runs: 106 decoded, both CRCs correct,
  0 malformed: DATA-ONLY 29, ACK-ONLY 24, DATA-ACK 6, RESET/WIN-RESYNC 16, EXPEDITED-NON-ARQ
  29, WARNING 2. The RESET flags, NEW RX LWE, FRAME ID, the WARNING type and reason, and the
  one-octet CAS C_PDUs read back as sent.

**The engine alone** (`build/s5066_dts_test`, virtual time, 20 ms delay, 200 ms turnaround;
the CAS and DTS together): 294 checks, 0 failed. 2054 bytes in 32.5 s with no loss, 39.1 s
at 10 % (2 retransmitted), 72.0 s at 30 % (2 retransmitted, 13 transmissions: the set-up
exchanges lost and repeated); link set-up alone 7.0 s for 300 bytes clean, 25.5 s at 30 %
loss (5 REQUEST, 3 ACCEPTED, 2 FULL RESET CMD); fades 20 s / 4 s plus 10 % loss, seeds 21 to
23: 70.0, 45.1 and 43.0 s, every time exact.

**Exit test 1** (`tests/test_s5066_node.py`): unchanged, tshark s5066sis 50 of 51 S_
primitives decoded, 0 malformed; the one not decoded is sent a byte at a time on purpose.

Inferred, not measured: that the fade means chosen bracket what a real path does; that the
answer wait, link timeout, `link_tries` and `rx_guard_ms` suit a real radio's turnaround;
that the fades of real HF are as independent of time of day and as two-state as this model;
and that an Edition 4 peer settles on Edition 3 with this node (choice 8).

## Measured, 2026-11-23

*Before the link set-up: no CAS-1, no FULL RESET; kept as measured then. The independent-loss
figures are superseded by "Measured, 2026-11-24"; the 2026-11-24 runs also measured fades,
which the last paragraph below names as not measured.*

All on one host, over s5066-channel. Nothing here has been near a modem or a radio.

**Exit test 2, ARQ loopback** (`tests/test_s5066_arq.py`; 600 bps, 50 ms one-way delay,
300 ms turnaround, 200-byte segments, `ack_wait_ms` 3000). One 2048-byte U_PDU on SAP 3,
ARQ, A to B; time from the request to A's confirm; D_PDUs counted from the channel's pcap,
both directions for loss and acknowledgements:

| case | time | throughput | data D_PDUs new / again | D_PDUs lost / errored | ACK-ONLY | DATA-ACK |
|---|---|---|---|---|---|---|
| no loss | 31.3 s | 524 bps | 11 / 0 | 0 / 0 | 3 | 1 |
| 10 % D_PDU loss (seed 10) | 35.2 s | 465 bps | 11 / 1 | 1 / 0 | 5 | 1 |
| 30 % D_PDU loss (seed 30) | 44.9 s | 365 bps | 11 / 5 | 5 / 0 | 5 | 1 |
| BER 1e-4 (seed 4) | 41.1 s | 399 bps | 11 / 3 | 0 / 3 | 5 | 1 |

In every case the U_PDU arrived exact and A's confirm came after B's indication. The
2054-byte C_PDU and its 11 D_PDU overheads (18 bytes each: sync, a 9-byte header, 3 address
bytes, the segment CRC) make 2252 bytes, 30.0 s at 600 bps, so the clean case spends 1.3 s
on turnaround, delay and the answer. The one DATA-ACK
in each case is B's acknowledgement carrying its DATA DELIVERY CONFIRM back.

- Five U_PDUs (150 to 310 bytes) with in-order delivery at 30 % loss (seed 31): delivered in
  order and all confirmed; 8 data D_PDUs new, 2 again.
- A 2048-byte U_PDU with TTL 1 (2 s), at 30 % loss (seed 5): rejected with reason 1 after
  2.0 s; B's client got nothing in the following 45 s; 11 DROP D_PDUs went; the next
  U_PDU was confirmed.
- tshark 4.2.2, s5066dts, over the 134 D_PDUs of those six runs: 99 decoded, both CRCs
  "(Correct)" in every one, 0 malformed. The other 35 are 12-byte ACK-ONLYs, which the
  dissector skips (WS:895-899).

**The engine alone** (`build/s5066_dts_test`, virtual time, its own channel model with the
same rate, 20 ms delay and 200 ms turnaround): 2054 bytes in 30.6 s with no loss, 37.2 s at
10 % (2 retransmitted), 49.8 s at 30 % (7 retransmitted); 100 C_PDUs through a 16-D_PDU
window at 30 % loss, in order, 151 of 300 D_PDUs retransmitted. 175 checks, 0 failed.

**Exit test 1, SIS conformance** (`tests/test_s5066_node.py`, with the channel in place of the
stub): tshark s5066sis decodes 50 of 51 S_ primitives, 0 malformed, as with the stub; the one
not decoded is sent a byte at a time on purpose.

Inferred, not measured: that the 3 s answer wait and the 60 s link timeout suit a real
radio's turnaround; that independent D_PDU loss stands for HF fading, which loses whole
runs of D_PDUs at once; and that throughput on a real 110A link will be near these
figures.

## Not yet

- **The modem.** The channel link (`T`, `C`, `F`, `c`, `D` records) is where the modem will
  go: 110A transmit and receive, through MIL-STD-188-110D Appendix A (stage 10). A modem that
  does not report carrier needs the node to time from received EOTs (choice 12).
  *Superseded 2026-11-24 (modem back end): the node drives m110_lan through Appendix A ("The
  modem back end"). Still not done: a modem on a radio (stage 6), the UDP data socket, and the
  m110_lan changes under "What m110_lan lacks for this". m110_lan reports carrier late rather
  than not at all, so received EOTs would not help: they too arrive only after the decode.*
- **Channel access**: asking our ALE for a link and releasing it (stage 6 link control).
  *Superseded 2026-11-24 (ALE link control): built, `docs/ale-link.md`. Still not done there: a
  radio, scanning, channel selection by LQA, and holding the CAS-1 traffic (as opposed to new
  client data) to an ALE link.*
  *2026-11-24 (ALE hold for every D_PDU): with the modem back end, every D_PDU to a peer, CAS-1
  traffic included, now waits for an ALE link (`docs/ale-link.md`, "Every D_PDU, with the
  modem"). With the s5066-channel back end it still does not.*
  CAS-1 runs without ALE now ("The link"); with ALE it runs after the ALE link is made.
- **Fading.** The channel loses D_PDUs in two-state fades now (2026-11-24); a
  Watterson-style channel, which fades the waveform rather than whole D_PDUs, belongs with
  the modem.
- **Not implemented**: RESET TX WIN RQST and RX WIN CMND resynchronisation (choice 21),
  MX B-0215 (choice 22), the Edition 4 16-bit D_PDUs (types 9 to
  12), expedited data (types 4 and 5; type 8 carries only the CAS C_PDUs), general-purpose management messages,
  WARNING reasons other than 1 and 3 (received ones are logged and ignored), group and broadcast
  addresses, non-ARQ with errors (mode 3), priority ordering of the transmit queue, hard
  links (SIS types 6 to 13), S_SUBNET_AVAILABILITY, data flow on/off,
  expedited unidata (24 to 27), S_UNBIND_INDICATION from the node, rank-based pre-emption,
  and keep-alive answers.
