#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""The station controller's STANAG 5066 node: ARQ behind the controller (docs/station-controller.md, "The 5066 node").

gale-rx runs one s5066-node (src/s5066_node.cpp) as its child, beside ale-link, in the service ale-link runs in. The
core's SIS link does not change (D11): a message the core asks to go with ARQ (transmission mode 1) is handed to the
node, on the connection bound to the core's own SAP, for the station the ALE link reaches. The node's confirm is the
answer the core gets: confirmed, the transfer to the next hop is done; the far station's receipt proves delivery (STANAG 5066 Annex A, A.2.1.7).

Two faces of the node meet the controller here:

- SIS (Annex A): the controller is the node's client, one TCP connection per SAP (13 and 14, the core's), on
  127.0.0.1. Departure, as ale-link's control socket: TCP has no SO_PEERCRED.
- The channel (the node's `channel =` back end, docs/s5066-node.md, "The simulated channel"): the node connects to
  the controller's record socket. Each T record (one transmission of D_PDUs) passes the controller's gate before it
  goes anywhere; C, F, c and D records come back from the air the controller speaks to.

The gate (Alex, 2026-12-01, the keying grant scoped to the ALE link): a transmission goes only on an ALE link up in
the node's service, only to the linked station's node and from our own, and

- at the station that called (the link's claim is the operator's): under that claim's control, as ale-link's own
  frames are;
- at the station that answered (the link's claim is the ALE answer's): only frames that answer what the linked
  station sent (CAS-1 ACCEPTED, REJECTED and BREAK CONFIRM, FULL RESET ACK, acknowledgements, WARNING, and the DATA
  DELIVERY CONFIRM or FAIL), under the `ale` grant, and only while a frame from that station came within
  ANSWER_IDLE_S. Data of the operator's own message (SAP 13) goes under local control, the operator's y. The station
  starts nothing else of its own: a REQUEST, a BREAK, a FULL RESET CMD or data of another SAP is refused.

Received D_PDUs reach the node only from the linked station's node, to ours, while the link is up: a frame from a
third station, or with no link, never reaches it, so it draws no answer.

A transmission the gate refuses is never handed on: the node is told it went (D), as one lost on the air, so its own
ARQ recovers or gives up (Annex C).

The ALE link owns the physical link's life (issue #90; docs/station-controller.md, "The physical link's life"). The node
runs with link_records = 1 and no idle break of its own (link_idle_ms 0): it reports each peer's CAS-1 state (S), and
the controller tags the physical link with the claim of the ALE link it was made on. When that ALE link ends, by the
end key, Twa, the far station's TWAS or any other unlink, the controller tells the node at once (L): the physical link
is broken here, with nothing on the air. On the end key (r) at the station that called, a PHYSICAL LINK BREAK, reason
1, goes first (B), and the TWAS waits for its CONFIRM or one link wait, whichever comes first (break_first,
break_over). The gate refuses any D_PDU of a physical link made under an earlier ALE link or claim.

The air (Alex, 2026-12-01: ARQ goes through Appendix A in both directions, with no 110A WAV-path fallback):
- on the stations, the radio (RadioAir): with `s5066-air = radio` in gale-rx.conf (and `appa-tx`, the transmitter's
  socket, 127.0.0.1:3400 by default, and `appa-tx-spool`), each
  transmission the gate passes is built by the Appendix A transmitter (tools/appa_tx.py build_burst; an AppaTxError
  refuses it) and keyed by the station's one PTT owner under the link's claim, through the controller's own frame
  checks (ale_ctl frame_refusal: the claim granted and not keyed, the radio on its channel, the table, the tuner),
  as ale-link's frames are: gale-key on Gangleri, draws-send on Har (Runner.arq_order). The node is told D when the
  key is over. What it hears comes from live-110a: a burst that is not our own transmission and holds D_PDUs goes
  to the node as carrier on, the D_PDUs and carrier off (heard_burst), never to the core;
- on the T1 stand, `s5066-air = channel:127.0.0.1:PORT`, a side of build/s5066-channel, the simulated HF channel.
With neither, a transmission is refused, and no other path keys it.

A transmission whose bytes hold the 110A EOM pattern (issue #89) is refused before it is built: the far modem would
end the burst there, and a resend carries the same bytes. It is logged (arq-eom) and told D as lost, so the node's
own ARQ gives up at link_timeout_ms and the core gets the node's reject.

The test drop (Alex, 2026-12-01): `arq-test-drop` in gale-rx.conf, set only by the choice 6 menu (T2 fails a deploy
with it on) and by the T1 stand. On the receiving station, after the demodulator and before the node, one chosen
D_PDU is discarded: `data3` the third data frame of the first message on each link, its first reception (`data3x2`:
its first two); `ack1` every ACK-ONLY in the first burst that carries one (`ack1x2`: the first two such bursts); `break1` the first PHYSICAL LINK BREAK heard on each link (`break1x2`: its
first two), so the end key's BREAK is lost and the far end of the link breaks on the TWAS alone (T1).

No node address is logged or put in status: they are station values (docs/deploy-station.md, "The 5066 node
address")."""

import hashlib
import math
import collections
import datetime
import os
import re
import socket
import struct
import subprocess
import signal
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
try:
    import sis
except ImportError:  # pragma: no cover - gale-rx without tools/sis.py opens no SIS at all
    sis = None
try:
    import appa_tx  # the Appendix A transmitter's DTE (docs/appa-tx.md)
except ImportError:  # pragma: no cover - without it the radio air refuses every transmission
    appa_tx = None

# ---- the D_PDU codec (STANAG 5066 Annex C), as src/s5066_dts.h ------------------------------------------------
SYNC = b"\x90\xeb"
# A burst on the ALE link's radio that starts with the sync but holds no D_PDU that deframes (issue #96): kept from the
# core as well as from the node (heard_burst).
WITHHELD_WHY = "it starts with the 5066 sync and no D_PDU deframes: 5066 traffic, never the core's"
DATA_ONLY, ACK_ONLY, DATA_ACK, RESET, EXP_DATA_ONLY, EXP_ACK_ONLY, MANAGEMENT = 0, 1, 2, 3, 4, 5, 6
NON_ARQ_DATA, EXP_NON_ARQ_DATA, WARNING = 7, 8, 15
SEGMENT_TYPES = (DATA_ONLY, DATA_ACK, EXP_DATA_ONLY, NON_ARQ_DATA, EXP_NON_ARQ_DATA)
DATA_TYPES = (DATA_ONLY, DATA_ACK)
TYPE_NAMES = {DATA_ONLY: "DATA-ONLY", ACK_ONLY: "ACK-ONLY", DATA_ACK: "DATA-ACK", RESET: "RESET/WIN-RESYNC",
              EXP_DATA_ONLY: "EXPEDITED-DATA-ONLY", EXP_ACK_ONLY: "EXPEDITED-ACK-ONLY", MANAGEMENT: "MANAGEMENT",
              NON_ARQ_DATA: "NON-ARQ-DATA", EXP_NON_ARQ_DATA: "EXPEDITED-NON-ARQ-DATA", WARNING: "WARNING"}
# CAS-1 C_PDUs (Annex B), one octet in EXPEDITED-NON-ARQ-DATA: type in bits 7..4
CAS_REQUEST, CAS_ACCEPTED, CAS_REJECTED, CAS_BREAK, CAS_BREAK_CONFIRM = 1, 2, 3, 4, 5
CAS_NAMES = {CAS_REQUEST: "PHYSICAL LINK REQUEST", CAS_ACCEPTED: "PHYSICAL LINK ACCEPTED",
             CAS_REJECTED: "PHYSICAL LINK REJECTED", CAS_BREAK: "PHYSICAL LINK BREAK",
             CAS_BREAK_CONFIRM: "PHYSICAL LINK BREAK CONFIRM"}
# S_PDU types (Annex A) in a DATA C_PDU (type 0 in bits 7..4 of its first byte)
SPDU_DATA, SPDU_CONFIRM, SPDU_FAIL = 0, 1, 2


def crc16(b, crc=0):
    """The D_PDU header CRC: polynomial 0x19949, reflected 0x9299, from 0, sent low byte first."""
    for x in b:
        crc ^= x
        for _ in range(8):
            crc = (crc >> 1) ^ 0x9299 if crc & 1 else crc >> 1
    return crc


def crc32(b, crc=0):
    """The segment CRC: polynomial 0x10AA725CF, reflected 0xF3A4E550, from 0, sent low byte first."""
    for x in b:
        crc ^= x
        for _ in range(8):
            crc = (crc >> 1) ^ 0xF3A4E550 if crc & 1 else crc >> 1
    return crc


def frame_length(b):
    """The whole D_PDU's length from its first 6 bytes (and the size bytes of a segment type), or 0."""
    m, h = b[5] >> 5, b[5] & 0x1F
    if m == 0 or h < 6:
        return 0
    n = 2 + m + h
    if (b[2] >> 4) in SEGMENT_TYPES:
        if h < 8 or len(b) < 8 + m:
            return 0
        n += ((b[6 + m] & 0x03) << 8 | b[7 + m]) + 4
    return n


def addresses(p, m):
    nib = [(p[i // 2] >> 4) if i % 2 == 0 else (p[i // 2] & 0x0F) for i in range(2 * m)]
    dst = src = 0
    for i in range(m):
        dst = dst << 4 | nib[i]
        src = src << 4 | nib[m + i]
    return dst, src


def decode(raw):
    """One whole D_PDU (its header CRC checked by the deframer) as a dict, or None."""
    t, m, h = raw[2] >> 4, raw[5] >> 5, raw[5] & 0x1F
    d = {"type": t, "eot": raw[4], "fsn": None, "start": False, "end": False, "drop": False, "segment": b"",
         "segment_ok": True}
    d["dst"], d["src"] = addresses(raw[6:6 + m], m)
    th = raw[6 + m:2 + m + h - 2]
    if t in (DATA_ONLY, DATA_ACK):
        if (t == DATA_ONLY and len(th) != 3) or (t == DATA_ACK and not 4 <= len(th) <= 20):
            return None
        d.update(start=bool(th[0] & 0x80), end=bool(th[0] & 0x40), drop=bool(th[0] & 0x10), fsn=th[2])
        if t == DATA_ACK:
            d.update(rx_lwe=th[3], acks=th[4:].hex())
    elif t == ACK_ONLY:
        if not 1 <= len(th) <= 17:
            return None
        d.update(rx_lwe=th[0], acks=th[1:].hex())
    elif t == RESET:
        if len(th) != 3:
            return None
        d.update(full_reset=bool(th[0] & 0x08), reset_ack=bool(th[0] & 0x01))
    elif t in (NON_ARQ_DATA, EXP_NON_ARQ_DATA):
        if len(th) != 9:
            return None
    elif t == MANAGEMENT:
        if not 2 <= len(th) <= 25 or not th[0] & 3:
            return None
    elif t == WARNING:
        if len(th) != 1:
            return None
    if t in SEGMENT_TYPES:
        s = raw[2 + m + h:len(raw) - 4]
        d["segment"] = bytes(s)
        d["segment_ok"] = struct.unpack("<I", raw[len(raw) - 4:])[0] == crc32(s)
    if t == EXP_NON_ARQ_DATA and d["segment"]:
        d["cas"] = d["segment"][0] >> 4
    return d


class Deframer:
    """D_PDUs from a byte stream: the sync, the header CRC, one byte on when it fails (src/s5066_dts.h Deframer).
    next() gives (the raw bytes, the decoded dict) or None."""

    def __init__(self):
        self.buf = bytearray()

    def feed(self, data):
        self.buf += data

    def reset(self):
        self.buf.clear()

    def next(self):
        while True:
            i = self.buf.find(SYNC)
            if i < 0:
                del self.buf[:max(0, len(self.buf) - 1)]
                return None
            if i:
                del self.buf[:i]
            if len(self.buf) < 6:
                return None
            m, h = self.buf[5] >> 5, self.buf[5] & 0x1F
            if m == 0 or h < 6:
                del self.buf[:1]
                continue
            hl = 2 + m + h
            if len(self.buf) < hl:
                return None
            if crc16(self.buf[2:hl - 2]) != (self.buf[hl - 2] | self.buf[hl - 1] << 8):
                del self.buf[:1]
                continue
            n = frame_length(self.buf)
            if not n:
                del self.buf[:1]
                continue
            if len(self.buf) < n:
                return None
            raw = bytes(self.buf[:n])
            d = decode(raw)
            del self.buf[:n if d is not None else hl]
            if d is not None:
                return raw, d


def deframe(data):
    """Every D_PDU in data, as (raw, dict)."""
    f = Deframer()
    f.feed(data)
    out = []
    while True:
        x = f.next()
        if x is None:
            return out
        out.append(x)


def nibbles_for(v):
    n = 1
    while n < 8 and v >> (4 * n):
        n += 1
    return n


def encode(type_, dst, src, fsn=0, start=False, end=False, drop=False, rx_lwe=0, acks=b"", segment=b"",
           full_reset=False, reset_ack=False, reset_frame_id=0, cpdu_id=0, cpdu_size=None, eot=0):
    """One D_PDU (the types this module's tests and the stand need), as src/s5066_dts.h encode()."""
    m = max(nibbles_for(dst), nibbles_for(src))
    b = bytearray([0x90, 0xEB, type_ << 4, 0, eot, 0])
    field = bytearray(m)
    for i in range(m):
        for k, a in ((i, dst), (m + i, src)):
            v = (a >> (4 * (m - 1 - i))) & 0x0F
            field[k // 2] |= v if k % 2 else v << 4
    b += field
    n = len(segment)
    flags = (0x80 if start else 0) | (0x40 if end else 0) | (0x20 if start or end else 0) | (0x10 if drop else 0)
    if type_ == DATA_ONLY:
        b += bytes([flags | (n >> 8 & 3), n & 0xFF, fsn])
    elif type_ == DATA_ACK:
        b += bytes([flags | (n >> 8 & 3), n & 0xFF, fsn, rx_lwe]) + bytes(acks)
    elif type_ == ACK_ONLY:
        b += bytes([rx_lwe]) + bytes(acks)
    elif type_ == RESET:
        b += bytes([(0x08 if full_reset else 0) | (0x01 if reset_ack else 0), 0, reset_frame_id])
    elif type_ in (NON_ARQ_DATA, EXP_NON_ARQ_DATA):
        size = n if cpdu_size is None else cpdu_size
        b += bytes([((cpdu_id >> 8) & 0x0F) << 4 | (n >> 8 & 3), n & 0xFF, cpdu_id & 0xFF, size >> 8, size & 0xFF,
                    0, 0, 0, 0])
    elif type_ == WARNING:
        b += bytes([0])
    h = len(b) - 2 - m + 2
    b[5] = m << 5 | h
    c = crc16(b[2:])
    b += bytes([c & 0xFF, c >> 8])
    if type_ in SEGMENT_TYPES:
        b += bytes(segment) + struct.pack("<I", crc32(segment))
    return bytes(b)


def name_of(d):
    if d.get("cas") in CAS_NAMES:
        return CAS_NAMES[d["cas"]]
    if d["type"] == RESET:
        return "FULL RESET ACK" if d.get("reset_ack") else "FULL RESET CMD" if d.get("full_reset") else "RESET/WIN-RESYNC"
    return TYPE_NAMES.get(d["type"], f"type {d['type']}")


# ---- what a D_PDU is, for the gate -----------------------------------------------------------------------------
ANSWER, START, OPERATOR, AUTOMATIC, UNKNOWN = "answer", "start", "operator data", "automatic data", "unknown"


class Kinds:
    """Which C_PDU each ARQ sequence number we sent carries, per peer: its kind is read from the S_PDU in the
    C_PDU's first segment (Annex A: a DATA S_PDU, or a DATA DELIVERY CONFIRM or FAIL, which answers) and kept for the
    segments after it and every retransmission (Annex C: a C_PDU's segments have consecutive sequence numbers)."""

    def __init__(self, saps):
        self.saps = saps  # SAP: "operator" | "automatic"
        self.by_fsn = {}

    def reset(self):
        self.by_fsn = {}

    def kind(self, d):
        t = d["type"]
        if t in (ACK_ONLY, EXP_ACK_ONLY, WARNING, MANAGEMENT):
            return ANSWER
        if t == RESET:
            return ANSWER if d.get("reset_ack") and not d.get("full_reset") else START
        if t == EXP_NON_ARQ_DATA:
            return ANSWER if d.get("cas") in (CAS_ACCEPTED, CAS_REJECTED, CAS_BREAK_CONFIRM) else START
        if t not in DATA_TYPES:
            return START  # non-ARQ data, expedited data, management: never on a link this station answered
        if not d["segment"] and not d["drop"]:
            return ANSWER
        fsn = d["fsn"]
        if d["start"] and len(d["segment"]) >= 3 and d["segment"][0] >> 4 == 0:
            st, src_sap = d["segment"][1] >> 4, d["segment"][2] >> 4
            k = ANSWER if st in (SPDU_CONFIRM, SPDU_FAIL) else \
                {"operator": OPERATOR, "automatic": AUTOMATIC}.get(self.saps.get(src_sap), UNKNOWN) if st == SPDU_DATA \
                else UNKNOWN
            self.by_fsn[fsn] = k
            return k
        k = self.by_fsn.get(fsn)
        if k is None and not d["start"]:
            k = self.by_fsn.get((fsn - 1) % 256)
            if k is not None:
                self.by_fsn[fsn] = k
        return k or UNKNOWN


# ---- settings ---------------------------------------------------------------------------------------------------
SIS_PORT = 4791            # s5066-port: the node's SIS listener, 127.0.0.1
CHANNEL_PORT = 4792        # s5066-channel-port: the controller's record socket the node connects to
ANSWER_IDLE_S = 30.0       # the answering station keys answers only while a frame from the linked station came this
#                            recently (Twa, 141B Table A-XV): a half-open link cannot keep it keying
START_WAIT_S = 5.0         # the node's SIS socket must answer within this of its start
RESTART_S = 10.0
KEEP_TX, KEEP_RX, KEEP_REQ = 60, 200, 40
# The records kept above, which status carries only when asked {"cmd":"status","arq":"history"}: kept whole they
# outgrow the 64 KiB the core reads of a controller reply (gale_key.cpp call_within), and the core never reads them.
HISTORY = ("ack_timeouts", "requests", "tx", "rx", "refused", "resent", "turnarounds", "bursts", "breaks", "ale_ends",
           "link_ends")
# The node's Annex C and Annex B timers (docs/station-controller.md, "The 5066 node", the parameters and why).
# gale-rx.conf may set any of them as s5066-<key>.
NODE_DEFAULTS = {"data_rate": 600, "max_segment": 200, "max_window": 128, "ack_wait_ms": 9000,
                 "ack_wait_tx_pct": 0, "rx_guard_ms": 1500, "link_timeout_ms": 120000, "link_idle_ms": 0,
                 "confirm_wait_ms": 60000, "link_tries": 10, "break_tries": 3, "ack_repeats": 2,
                 "shutdown_wait_ms": 3000, "drc_enabled": 0, "drc_retries": 3}
ADDR_RE = re.compile(r"0x[0-9A-Fa-f]{1,7}")
OWN_FILE, PEERS_FILE = "own_5066_address.txt", "peer_5066_addresses.txt"
DROP_RE = re.compile(r"(data3|ack1|break1)(?:x([1-9]))?")
NODE_STATES = ("idle", "calling", "made", "breaking")  # the node's S record, its CAS-1 state (src/s5066_cas.h State)
# The frames our transmission carries that leave an answer owed by the far node (issue #91): data awaiting its ACK, a
# REQUEST awaiting ACCEPTED, ACCEPTED awaiting the FULL RESET CMD, a FULL RESET CMD awaiting its ACK, a BREAK awaiting
# its CONFIRM. Only a key that carried one of them starts a turnaround.
ANSWER_OWED = ("DATA-ONLY", "DATA-ACK", "PHYSICAL LINK REQUEST", "PHYSICAL LINK ACCEPTED", "FULL RESET CMD",
               "PHYSICAL LINK BREAK")
LINK_ENDED_WHY = "the ALE link ended before its key"  # a frame held at the link's end (issue #95)
# a frame held by the PTT owner, withdrawn for an ALE frame on its link (ale_ctl on_tx: ALE link frames first)
ALE_FIRST_WHY = "withdrawn before PTT on: an ALE frame on the link goes first"
HOLD_MAX_S = 60  # arq_test_hold, the T1 stand's: the most a held frame waits
BREAK_KEY_S = 10.0  # on the end key, the most the BREAK may take to reach the air before the TWAS goes without it
TX_ARQ = 1
CONFIRM_CLIENT = 2


def tx_mode_error(mode):
    if mode == "":
        return ""
    if appa_tx is None:
        return "tools/appa_tx.py is not installed"
    if not isinstance(mode, str) or mode not in appa_tx.MODES:
        return f"mode must be empty or one of {', '.join(appa_tx.MODES)}"
    return ""


def now_text():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def text_of(t):
    """status.arq's stamp (UTC, ms) for the epoch time t."""
    return datetime.datetime.fromtimestamp(t, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def read_address(path):
    """(int, None) or (None, why) from a 5066 address file (docs/deploy-station.md, "The 5066 node address")."""
    try:
        with open(path, encoding="utf-8") as f:
            vals = [ln.split("#", 1)[0].strip() for ln in f.read(4096).splitlines()]
    except (OSError, UnicodeDecodeError):
        return None, f"{os.path.basename(path)} cannot be read"
    vals = [v for v in vals if v]
    if not vals:
        return None, f"{os.path.basename(path)} holds no 5066 node address"
    if len(vals) > 1 or not ADDR_RE.fullmatch(vals[0]) or not 1 <= int(vals[0], 16) <= 0x0FFFFFFE:
        return None, f"{os.path.basename(path)} is not one 28-bit node address"
    return int(vals[0], 16), None


def read_peers(path):
    """{ALE address: 5066 address} from the peer map --fresh builds; {} when there is none."""
    out = {}
    try:
        with open(path, encoding="utf-8") as f:
            for ln in f.read(65536).splitlines():
                w = ln.split("#", 1)[0].split()
                if len(w) == 2 and ADDR_RE.fullmatch(w[1]) and 1 <= int(w[1], 16) <= 0x0FFFFFFE:
                    out[w[0].upper()] = int(w[1], 16)
    except (OSError, UnicodeDecodeError):
        pass
    return out


def put_record(t, payload=b""):
    return bytes([ord(t)]) + struct.pack(">I", len(payload)) + bytes(payload)


class Records:
    """The s5066-channel record stream: a type byte, a 4-byte big-endian length, the payload."""

    def __init__(self):
        self.buf = bytearray()

    def feed(self, data):
        self.buf += data

    def next(self):
        if len(self.buf) < 5:
            return None
        n = struct.unpack(">I", self.buf[1:5])[0]
        if n > 1 << 20:
            raise ValueError("an oversized record")
        if len(self.buf) < 5 + n:
            return None
        t, p = chr(self.buf[0]), bytes(self.buf[5:5 + n])
        del self.buf[:5 + n]
        return t, p


def transmission_dpdus(payload):
    """A T record's D_PDUs: each a 2-byte length, then its bytes."""
    out, i = [], 0
    while i + 2 <= len(payload):
        n = payload[i] << 8 | payload[i + 1]
        out.append(payload[i + 2:i + 2 + n])
        i += 2 + n
    return out


def t_record(dpdus):
    return put_record("T", b"".join(struct.pack(">H", len(x)) + x for x in dpdus))


class Conn:
    """A non-blocking TCP connection with an output buffer."""

    def __init__(self, sock):
        self.sock = sock
        self.out = bytearray()
        sock.setblocking(False)

    def fileno(self):
        return self.sock.fileno()

    def send(self, data):
        self.out += data
        return self.flush()

    def flush(self):
        while self.out:
            try:
                n = self.sock.send(self.out)
            except (BlockingIOError, InterruptedError):
                return True
            except OSError:
                return False
            del self.out[:n]
        return True

    def recv(self):
        """Bytes read; b"" when nothing is waiting; None when it closed."""
        try:
            data = self.sock.recv(65536)
        except (BlockingIOError, InterruptedError):
            return b""
        except OSError:
            return None
        return data if data else None

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass


def connect(port):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(0.2)
    try:
        s.connect(("127.0.0.1", port))
    except OSError:
        s.close()
        return None
    s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    return Conn(s)


class ChannelAir:
    """The air on the T1 stand: one side of build/s5066-channel (docs/s5066-node.md, "The simulated channel"). It takes
    T records and gives C, F, c and D records, as the node's own back end would."""

    kind = "channel"

    def __init__(self, port):
        self.port = port
        self.conn = None
        self.rec = Records()
        self.next_try = 0.0

    def ready(self):
        return self.conn is not None

    def poll(self, mono):
        if self.conn is None and mono >= self.next_try:
            self.next_try = mono + 1.0
            self.conn = connect(self.port)
        elif self.conn is not None:
            self.conn.flush()

    def fds(self):
        return [self.conn.fileno()] if self.conn is not None else []

    def transmit(self, dpdus):
        return self.conn is not None and self.conn.send(t_record(dpdus))

    def records(self, readable):
        """The records the air gave since the last call; None when it closed."""
        if self.conn is None or self.conn.fileno() not in readable:
            return []
        data = self.conn.recv()
        if data is None:
            self.close()
            return None
        self.rec.feed(data)
        out = []
        while True:
            r = self.rec.next()
            if r is None:
                return out
            out.append(r)

    def close(self):
        if self.conn is not None:
            self.conn.close()
        self.conn = None
        self.rec = Records()


# 110A EOM 4B65A5B2 as the modem sends it, LSB first (tools/gale_tx.py EOM, m110a_rx find_eom): 32 bits.
EOM_BITS = [(b >> i) & 1 for b in bytes([0xD2, 0xA6, 0xA5, 0x4D]) for i in range(8)]


def eom_at(data):
    """The bit position of the first 110A EOM pattern in data's LSB-first bit stream, at any offset, or None."""
    bits = "".join("".join("1" if (b >> i) & 1 else "0" for i in range(8)) for b in data)
    at = bits.find("".join(map(str, EOM_BITS)))
    return None if at < 0 else at


class RadioAir:
    """The radio (the module's docstring, "The air"): each transmission through the Appendix A transmitter, keyed by
    the PTT owner under the link's claim (the controller's arq_order), one at a time; D when its key is over."""

    kind = "radio"

    def __init__(self, m):
        self.m = m
        self.n = 0
        self.busy = None             # the transmission being built or keyed: {"n", "entry", "claim", ...}
        self.queue = collections.deque()

    def ready(self):
        return appa_tx is not None and bool((self.m.r.conf.get("appa-tx") or "").strip())

    def why_not(self):
        if appa_tx is None:
            return "tools/appa_tx.py is not installed: no Appendix A transmitter"
        return "appa-tx is not set in gale-rx.conf: no Appendix A transmitter"

    def poll(self, mono):
        # Slow bursts can span ale-link's Twa before the decoder or PTT owner reports completion.
        # Count only the original claim, and never extend a stuck order beyond its audio duration.
        b = self.busy
        until = self.m.live_carrier_until
        active = self.m.live_carrier_link if until is not None and mono < until else None
        if b and not b.get("cancel") and mono < b.get("ordered_until", 0):
            active = (b["peer"], b["claim"])
        if active:
            peer, _, c, _ = self.m.link()
            if c and active == (peer, c["claim"]):
                self.m.activity(peer, mono)
        if self.busy is not None and "built_wait" in self.busy and self.m.live_carrier_until is None:
            self.built(*self.busy.pop("built_wait"))
        if self.busy is None and self.queue:
            if self.m.live_carrier_until is not None:
                return
            self.start(*self.queue.popleft())

    def fds(self):
        return []

    def records(self, readable):
        return []

    def close(self):
        pass

    def take(self, dpdus, entry, c, control, standing, peer):
        """A transmission the gate passed: built and keyed in turn. Its result comes later (done)."""
        self.queue.append((dpdus, entry, c, control, standing, peer))
        self.poll(time.monotonic())

    def start(self, dpdus, entry, c, control, standing, peer):
        data = b"".join(dpdus)
        self.n += 1
        n = self.n
        self.busy = {"n": n, "entry": entry, "claim": c["claim"], "control": control, "standing": standing,
                     "peer": peer, "wav": None}
        at = eom_at(data)
        if at is not None:
            self.m.r.log("arq-eom", bit=at, frames=len(dpdus))
            self.done(n, False, f"the transmission holds the 110A EOM pattern at bit {at}: the far modem would end "
                                "the burst there, and a resend carries the same bytes (issue #89): not sent")
            return
        outbox = self.m.r.arq_outbox()
        if not outbox:
            self.done(n, False, "no outbox for the transmitter's audio (gale-key's host file, or the unit's spool)")
            return
        wav = os.path.join(outbox, f"arq-{os.getpid()}-{n}.wav")
        self.busy["wav"] = wav
        entry["state"] = "building"
        conf = dict(self.m.r.conf)
        entry["mode"] = self.m.tx_mode_setting() or entry.get("node_mode") or "600S"
        conf["appa-tx-burst-mode"] = entry["mode"]
        if getattr(self.m.r, "alc", None) and self.m.r.unit():
            conf["unit-gain-db"] = self.m.r.alc.gain("110a", c["ale_channel"])
        threading.Thread(target=self.build, args=(n, data, wav, conf), daemon=True).start()

    def build(self, n, data, wav, conf):
        """In a thread: the burst through the Appendix A transmitter; the result to the controller's loop."""
        t0 = time.monotonic()
        try:
            t, why = appa_tx.build_burst(data, wav, conf), None
        except appa_tx.AppaTxError as e:
            t, why = None, f"the Appendix A transmitter did not build it: {e}"
        except Exception as e:  # noqa: BLE001 - a builder that fails refuses the transmission, never keys it
            t, why = None, f"the Appendix A transmitter did not build it ({type(e).__name__})"
        self.m.r.arq_built(n, t, why, round(time.monotonic() - t0, 3))

    def built(self, n, t, why, build_s):
        """On the loop: the burst built (t, an appa_tx.Transmission) or not (why). Ordered under the claim, if the
        link it was passed for is still up under it; else cancelled at the link's end (issue #95)."""
        b = self.busy
        if b is None or b["n"] != n:
            if t is not None:
                self.m.r.remove_spool(t.wav)
            return
        if why is None and self.m.live_carrier_until is not None:
            b["built_wait"] = (n, t, why, build_s)
            b["entry"]["state"] = "receive busy"
            return
        b["entry"]["build_s"] = build_s
        if why is None:
            peer, _, c, _ = self.m.link()
            if peer != b["peer"] or c is None or c["claim"] != b["claim"]:
                if t is not None:
                    self.m.r.remove_spool(t.wav)
                self.done(n, False, LINK_ENDED_WHY + ": not ordered", cancelled=True)
                return
        if why is None:
            b["entry"].update(state="ordered", air_s=round(t.seconds, 3), claim=c["claim"],
                              service=c["service"], channel=c["ale_channel"])
            why = self.m.r.arq_order(n, c, t.wav, t.sha256, t.seconds, b["control"], b["standing"], b["peer"])
            if why is None:
                b["ordered_until"] = time.monotonic() + t.seconds
                b["entry"]["ordered_at"] = now_text()  # ordered to the PTT owner (the set-up's breakdown, ale_leg)
                return  # keyed or refused by the PTT owner: done comes from the controller's loop
        self.done(n, False, why)

    def done(self, n, keyed, why, key_at=None, cancelled=False, lead=None):
        """The transmission is over: keyed (on the air) or not. The node is told D either way. key_at: when its key
        started (epoch s), as the PTT owner said; cancelled: not keyed because its link ended (issue #95), also when
        the PTT owner refused it after the cancel was asked. lead: its key's PTT lead (ale_ctl.key_lead), when it was
        keyed and its keyer told it."""
        b = self.busy
        if b is None or b["n"] != n:
            return
        self.busy = None
        if b.get("wav"):
            self.m.r.remove_spool(b["wav"])
        if not keyed and b.get("cancel"):
            cancelled, why = True, f"{b['cancel']}: {why}" if why else b["cancel"]
        self.m.radio_done(b["entry"], b["peer"], keyed, why, key_at=key_at, cancelled=cancelled, lead=lead)
        if self.queue:
            self.start(*self.queue.popleft())

    def cancel(self, still_up):
        """The ALE link's end (Manager.link_watch): every transmission passed for a link that is no longer up, by its
        peer and claim (still_up(peer, claim) False), is cancelled (issue #95). Queued, or being built: at once, the
        node told D. Ordered (the PTT owner holds it): the owner is told (the controller's arq_cancel) and its answer
        ends it; one already keying finishes and is reported (radio_done)."""
        for q in list(self.queue):
            entry, c, peer = q[1], q[2], q[5]
            if not still_up(peer, c["claim"]):
                self.queue.remove(q)
                self.m.radio_done(entry, peer, False, LINK_ENDED_WHY + ": not built", cancelled=True)
        b = self.busy
        if b is None or still_up(b["peer"], b["claim"]):
            return
        if b["entry"].get("state") != "ordered":
            if "built_wait" in b:
                self.m.r.remove_spool(b["built_wait"][1].wav)
            self.done(b["n"], False, LINK_ENDED_WHY + ": not ordered", cancelled=True)
            return
        if b.get("cancel"):
            return
        b["cancel"] = LINK_ENDED_WHY + ": its order withdrawn before PTT on"
        b["entry"]["cancel_asked_at"] = now_text()
        self.m.r.log("arq-cancel", why="the ALE link ended with the frame held by the PTT owner")
        self.m.r.arq_cancel(b["n"])

    def withdraw(self, n, claim):
        """An ALE frame on the link while transmission n, ordered under claim, is held by the PTT owner and not yet on
        the air (gale_rx arq_withdraw): withdrawn as at the link's end (cancel), so the owner's check before PTT on
        refuses it, and the owner's answer ends it (done): cancelled, the node told D, unless it was on the air before
        the withdrawal took. True when n is that frame (withdrawn now or already)."""
        b = self.busy
        if b is None or b["n"] != n or b["claim"] != claim or b["entry"].get("state") != "ordered":
            return False
        if b.get("cancel"):
            return True
        b["cancel"] = ALE_FIRST_WHY
        b["entry"]["withdrawn_at"] = now_text()
        self.m.r.log("arq-withdrawn", why="an ALE frame on the link goes first: the frame held by the PTT owner, "
                                          "not on the air, is withdrawn")
        self.m.r.arq_cancel(n)
        return True

    def held_cancelled(self, claim):
        """True while the frame the PTT owner holds under claim has been withdrawn: at its link's end, or for an ALE
        frame on the link (withdraw)."""
        b = self.busy
        return b is not None and b["claim"] == claim and bool(b.get("cancel"))


class Manager:
    """The controller's 5066 node. r is the gale_rx Runner: this reads its tables, claims, grants and ALE links, and
    answers its SIS clients, from its loop alone."""

    def __init__(self, r):
        self.r = r
        self.proc = None
        self.proc_key = None
        self.why = "not started"
        self.next_try = 0.0
        self.sis = {}            # SAP: {"conn", "reader", "bound"}
        self.srv = None          # the record socket the node connects to
        self.node = None         # its connection: Conn
        self.node_rec = Records()
        self.air = None
        self.air_spec = None
        self.pending = []        # requests handed to the node, oldest first
        self.kinds = None
        self.tx = collections.deque(maxlen=KEEP_TX)
        self.rx = collections.deque(maxlen=KEEP_RX)
        self.requests = collections.deque(maxlen=KEEP_REQ)
        self.refused = collections.deque(maxlen=KEEP_TX)
        self.sent_fsns = {}      # peer ALE address: {fsn: [first sent mono, iso]}
        self.resent = collections.deque(maxlen=KEEP_TX)
        self.ack_timeouts = collections.deque(maxlen=KEEP_TX)
        self.heard_from = {}     # peer ALE address: the last frame from it (time.monotonic())
        self.drops = []
        self.drop_state = {}     # peer ALE address: the test drop's state on the link to it
        self.links_seen = {}     # peer ALE address: the claim its state belongs to
        self.cas = {}            # peer ALE address: the CAS-1 set-up times
        self.last_done = None    # our last transmission's end (D), for the turnaround
        self.last_done_wall = None
        self.turnarounds = collections.deque(maxlen=KEEP_TX)
        self.live_timing = None
        self.live_carrier_until = None
        self.live_carrier_link = None
        self.in_burst = False
        self.burst_acks = 0
        self.ack_bursts = 0
        self.lock = threading.Lock()
        self.made = {}           # peer ALE address: the 5066 link its node made to ours is up (the called side)
        self.activity_at = {}    # peer ALE address: when ale-link was last told ACTIVITY
        self.tx_mode = None      # arq_tx_mode override, cleared by a controller restart
        self.test_drop = None    # set at run time by arq_test_drop (choice 6); None: gale-rx.conf's
        self.phys = {}           # peer ALE address: the node's physical link to it {"state", "claim", "since"}
        self.breaking = {}       # peer ALE address: the end key's BREAK under way {"claim", "asked", "key_end"}
        self.link_ends = collections.deque(maxlen=KEEP_TX)  # each physical link the ALE link's end broke here
        self.breaks = collections.deque(maxlen=KEEP_TX)     # each end key's BREAK: confirmed, or the TWAS went without
        self.bursts = collections.deque(maxlen=KEEP_RX)     # each burst of D_PDUs heard: its carrier and hand-over
        self.last_done_at = None
        self.ack_extra_ms = 0
        self.carrier_at = self.burst_carrier = None
        self.up = None           # (peer, claim) of the ALE link up now, as link_watch last saw it
        self.up_label = None     # station at link-up, even if the service changes before the end
        self.ale_ends = collections.deque(maxlen=KEEP_TX)  # each ALE link's end, as this controller saw it
        self.test_hold = None    # arq_test_hold (the T1 stand, --test-fakes only): seconds, for the next frame
        self.held = None         # the frame the T1 hold keeps off the channel air: {"dpdus","entry","peer","claim","until"}

    # -- settings
    def program(self):
        return (self.r.conf.get("s5066-node") or "").strip()

    def port(self, key, default):
        try:
            return int(self.r.conf.get(key) or default)
        except ValueError:
            return default

    def air_setting(self):
        return (self.r.conf.get("s5066-air") or "").strip()

    def tx_mode_setting(self):
        return self.tx_mode or self.r.conf.get("s5066-tx-mode") or ""

    def tx_mode_view(self):
        setting = self.tx_mode_setting()
        return {"setting": setting or None, "from": "request" if self.tx_mode else "conf" if setting else None}

    def set_tx_mode(self, mode):
        why = tx_mode_error(mode)
        if why:
            return False, f"arq_tx_mode: {why}"
        self.tx_mode = mode or None
        self.send_tx_mode()
        self.r.log("arq-tx-mode-set", mode=mode or "none")
        return True, ""

    def send_tx_mode(self):
        if self.air_setting() == "radio":
            mode = self.tx_mode_setting()
            rate, long_il = (int(mode[:-1]), mode.endswith("L")) if mode else (0, False)
            self.to_node(put_record("X", struct.pack(">HB", rate, long_il)))

    def drop_setting(self):
        """The test drop's setting: the one choice 6 set at run time (arq_test_drop, in memory: a restart clears
        it), else gale-rx.conf's arq-test-drop (the T1 stand). Empty: none."""
        return self.test_drop if self.test_drop is not None else (self.r.conf.get("arq-test-drop") or "").strip()

    def set_test_drop(self, spec):
        """The control request arq_test_drop: spec as DROP_RE, or "" for none. (ok, why)."""
        spec = (spec or "").strip()
        if spec and not DROP_RE.fullmatch(spec):
            return False, "arq_test_drop: data3, ack1 or break1, with xN for N times (N 1 to 9), or empty for none"
        self.test_drop = spec
        self.drop_state = {}
        self.r.log("arq-test-drop-set", kind=spec or "none")
        return True, ""

    def drop_spec(self):
        """(kind, times) of the test drop, or None. A setting that does not parse is no drop (and status says so)."""
        m = DROP_RE.fullmatch(self.drop_setting())
        return (m.group(1), int(m.group(2) or 1)) if m else None

    def saps(self):
        try:
            return {int(self.r.conf["sap-operator"]): "operator", int(self.r.conf["sap-automatic"]): "automatic"}
        except (KeyError, ValueError):
            return {}

    def node_conf(self):
        out = dict(NODE_DEFAULTS)
        # Leave EOT timing to the node unless a protocol test specifies a shorter turn.
        for k in (*NODE_DEFAULTS, "max_tx_ms"):
            v = self.r.conf.get(f"s5066-{k.replace('_', '-')}")
            if v not in (None, ""):
                try:
                    out[k] = int(v)
                except ValueError:
                    pass
        return out

    def addresses(self, svc):
        """(own address, {peer ALE address: its 5066 address}, None) for svc, or (None, None, why)."""
        d = self.r.local_dir()
        if not d:
            return None, None, "the station has no local/ directory"
        own, why = read_address(os.path.join(d, svc, OWN_FILE))
        if own is None:
            return None, None, f"service {svc}: {why}"
        return own, read_peers(os.path.join(d, svc, PEERS_FILE)), None

    def wanted(self):
        """(service, own address, peers) the node runs as now, or (None, why): the service ale-link runs in."""
        if not self.program():
            return None, "s5066-node is not set in gale-rx.conf: this station runs no 5066 node"
        ale = self.r.ale
        if ale is None or ale.proc is None:
            return None, "no ale-link runs: the 5066 node rides an ALE link"
        svc = ale.proc.service
        own, peers, why = self.addresses(svc)
        if why:
            return None, why
        return (svc, own, tuple(peers.items())), None

    # -- the node
    def start(self, want, mono):
        svc, own, peers = want
        pdir = self.r.pdir
        path = os.path.join(pdir, f"s5066-node-{svc}.conf")
        clients = self.r.conf.get("s5066-clients", "").split()
        host = "0.0.0.0" if clients else "127.0.0.1"
        conf = dict(self.node_conf(), link_records=1, address=f"0x{own:07X}",
                    listen=f"{host}:{self.port('s5066-port', SIS_PORT)}",
                    channel=f"127.0.0.1:{self.port('s5066-channel-port', CHANNEL_PORT)}")
        if self.air_setting() != "radio":
            conf["drc_enabled"] = 0
        nodes = dict.fromkeys(a for _, a in peers)
        lines = [f"{k} = {v}" for k, v in conf.items()] + [f"peer = 0x{a:07X}" for a in nodes]
        if clients:
            lines.extend(f"sis_client = {ip}" for ip in ["127.0.0.1", *clients])
        try:
            self.open_srv()
            fd = os.open(path + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w") as f:
                f.write("# written by gale-rx (tools/arq_ctl.py): the station's 5066 node\n" + "\n".join(lines) + "\n")
            os.replace(path + ".tmp", path)
            self.proc = subprocess.Popen([self.program(), "--config", path], stdin=subprocess.DEVNULL,
                                         stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, start_new_session=True)
        except OSError as e:
            self.fail(f"the 5066 node could not start ({type(e).__name__})", mono)
            return
        self.masks = [f"0x{own:07x}", f"0x{own:x}"] + [f"0x{a:07x}" for a in nodes] + [f"0x{a:x}" for a in nodes]
        threading.Thread(target=self.read_stderr, args=(self.proc,), daemon=True).start()
        self.proc_key = want
        self.started = mono
        self.why = ""
        self.kinds = Kinds(self.saps())
        self.r.log("arq-node-start", ok=True, service=svc, peers=len(peers))

    def read_stderr(self, proc):
        """The node's stderr into gale-rx's log dir, with every node address of this station replaced by its role."""
        path = os.path.join(self.r.pdir, "s5066-node.log")
        try:
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        except OSError:
            fd = None
        for ln in proc.stderr:
            text = ln.decode("utf-8", "replace")
            low = text.lower()
            for i, v in enumerate(getattr(self, "masks", [])):
                if v in low:
                    text = re.sub(re.escape(v), "<own 5066 address>" if i < 2 else "<peer 5066 address>", text,
                                  flags=re.I)
            text = re.sub(r"0x[0-9A-Fa-f]{3,7}", "<5066 address>", text)
            if fd is not None:
                try:
                    os.write(fd, (now_text() + " " + text).encode())
                except OSError:
                    pass
        if fd is not None:
            os.close(fd)

    def open_srv(self):
        if self.srv is not None:
            return
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(("127.0.0.1", self.port("s5066-channel-port", CHANNEL_PORT)))
        s.listen(2)
        s.setblocking(False)
        self.srv = s

    def fail(self, why, mono):
        self.why = why
        self.next_try = mono + RESTART_S
        self.r.log("arq-node-stop", ok=False, why=why[:200])
        self.stop(why, quiet=True)

    def stop(self, why, quiet=False):
        if self.proc is not None and self.proc.poll() is None:
            try:
                self.proc.send_signal(signal.SIGTERM)
                self.proc.wait(timeout=5)
            except (OSError, subprocess.TimeoutExpired):
                try:
                    self.proc.kill()
                    self.proc.wait(timeout=3)
                except (OSError, subprocess.TimeoutExpired):
                    pass
        self.proc = None
        self.proc_key = None
        for x in self.sis.values():
            x["conn"].close()
        self.sis = {}
        if self.node is not None:
            self.node.close()
        self.node = None
        self.node_rec = Records()
        self.live_carrier_until = None
        self.phys, self.breaking = {}, {}
        self.last_done = self.last_done_wall = None
        for p in self.pending:  # the node is gone with them: rejected, reason 3
            self.answer(p, False, sis.UD_REJ_NODE_NOT_RESPONDING if sis else 3,
                        f"the 5066 node stopped before the far station confirmed it ({why})")
        self.pending = []
        if not quiet:
            self.r.log("arq-node-stop", ok=True, why=why[:200])

    def stop_all(self):
        self.stop("the station controller stopped")
        if self.air is not None:
            self.air.close()
        if self.srv is not None:
            self.srv.close()
            self.srv = None

    def ready(self):
        """True while the node takes requests: running, its channel connected, both SAPs bound."""
        return self.proc is not None and self.node is not None and len(self.sis) == 2 and \
            all(x["bound"] for x in self.sis.values())

    # -- the loop
    def poll(self, mono):
        spec = self.air_setting()
        if spec != self.air_spec:
            if self.air is not None:
                self.air.close()
            self.air, self.air_spec = None, spec
            m = re.fullmatch(r"channel:127\.0\.0\.1:(\d+)", spec)
            if m:
                self.air = ChannelAir(int(m.group(1)))
            elif spec == "radio":
                self.air = RadioAir(self)
        if self.air is not None:
            self.air.poll(mono)
        self.end_watch()
        self.hold_watch(mono)
        if self.live_carrier_until is not None and mono >= self.live_carrier_until:
            self.live_carrier_until = None
            self.to_node(put_record("c"))
        want, why = self.wanted()
        if self.proc is not None and (want != self.proc_key):
            self.stop(why or "the service or its addresses changed")
        if self.proc is not None and self.proc.poll() is not None:
            self.fail(f"the 5066 node ended (exit {self.proc.returncode})", mono)
            return
        if want is None:
            self.why = why
            return
        if self.proc is None:
            if mono >= self.next_try:
                self.start(want, mono)
            return
        for sap in self.saps():
            if sap not in self.sis:
                c = connect(self.port("s5066-port", SIS_PORT))
                if c is None:
                    if mono - self.started > START_WAIT_S:
                        self.fail("the 5066 node's SIS socket did not answer", mono)
                    return
                c.send(sis.bind_request(sap, 0, {"tx_mode": TX_ARQ, "confirm": CONFIRM_CLIENT, "order": 0}))
                self.sis[sap] = {"conn": c, "reader": sis.FrameReader(), "bound": False}
        for x in self.sis.values():
            x["conn"].flush()
        if self.node is not None:
            self.node.flush()
        self.link_watch()

    def fds(self):
        out = [x["conn"].fileno() for x in self.sis.values()]
        if self.srv is not None:
            out.append(self.srv.fileno())
        if self.node is not None:
            out.append(self.node.fileno())
        if self.air is not None:
            out += self.air.fds()
        return out

    def handle(self, readable):
        if self.srv is not None and self.srv.fileno() in readable:
            try:
                s, _ = self.srv.accept()
            except OSError:
                s = None
            if s is not None:
                s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                if self.node is not None:
                    self.node.close()
                self.node, self.node_rec = Conn(s), Records()
                self.send_tx_mode()
                self.r.log("arq-node-channel", ok=True)
        for sap, x in list(self.sis.items()):
            if x["conn"].fileno() not in readable:
                continue
            data = x["conn"].recv()
            if data is None:
                self.fail("the 5066 node closed its SIS connection", time.monotonic())
                return
            x["reader"].feed(data)
            while True:
                body = x["reader"].next()
                if body is None:
                    break
                try:
                    p = sis.decode(body)
                except sis.SisError as e:
                    self.r.log("arq-sis-ignored", why=str(e)[:200])
                    continue
                self.on_node_sis(sap, p)
        if self.node is not None and self.node.fileno() in readable:
            data = self.node.recv()
            if data is None:
                self.node.close()
                self.node = None
                self.r.log("arq-node-channel", ok=False, why="the node closed its channel")
            else:
                self.node_rec.feed(data)
                try:
                    while True:
                        rec = self.node_rec.next()
                        if rec is None:
                            break
                        if rec[0] == "T":
                            self.on_transmission(transmission_dpdus(rec[1]))
                        elif rec[0] == "M" and len(rec[1]) >= 3:
                            rate, long_il = struct.unpack(">HB", rec[1][:3])
                            mode = f"{rate}{'L' if long_il else 'S'}"
                            if appa_tx is None or mode not in appa_tx.MODES:
                                raise ValueError("unsupported DRC transmit mode")
                            self.on_transmission(transmission_dpdus(rec[1][3:]), mode=mode)
                        elif rec[0] == "S" and len(rec[1]) == 5:
                            self.on_link_state(struct.unpack(">I", rec[1][:4])[0], rec[1][4])
                        elif rec[0] == "R":
                            self.on_awaiting_confirm(rec[1])
                        elif rec[0] == "A":
                            self.ack_timeouts.append({"at": now_text(), "fsns": list(rec[1])})
                except ValueError as e:
                    self.node.close()
                    self.node = None
                    self.r.log("arq-node-channel", ok=False, why=str(e))
        if self.air is not None:
            recs = self.air.records(readable)
            if recs is None:
                self.r.log("arq-air", ok=False, why="the air closed")
                self.to_node(put_record("c"))
                return
            for t, p in recs:
                self.on_air(t, p)

    # -- the link this node may use
    def link(self):
        """(peer ALE address, its 5066 address, the link's claim, role) of the ALE link up in the node's service, or
        (None, None, None, why)."""
        if self.proc_key is None:
            return None, None, None, self.why or "the 5066 node does not run"
        ale = self.r.ale
        svc = self.proc_key[0]
        peers = dict(self.proc_key[2])
        for peer, l in sorted((ale.links if ale is not None else {}).items()):
            c = self.r.claim_by_id(l.get("claim"))
            if c is None or c.get("ale") != "linked" or c["service"] != svc:
                continue
            if peer.upper() not in peers:
                return None, None, None, "the linked station has no 5066 node address in the peer map"
            return peer, peers[peer.upper()], c, l.get("role")
        return None, None, None, f"no ALE link is up in {svc}: an ARQ frame goes only on a link"

    def link_watch(self):
        """Each pass of the loop. A physical link whose ALE link has ended (or whose claim is not the link's now) is
        broken here at once (local_break). A link up for the first time (by its claim): the test drop, the sequence
        kinds and the turnaround's pairing start over."""
        peer, _, c, _ = self.end_watch()
        for p, ph in list(self.phys.items()):
            if ph["state"] == "idle" or ph.get("ended"):
                continue
            if p != peer or c is None or ph["claim"] != c["claim"]:
                self.local_break(p, ph)
        if peer is None or c is None:
            return
        if self.links_seen.get(peer) != c["claim"]:
            self.last_done = self.last_done_wall = self.last_done_at = None
            self.links_seen[peer] = c["claim"]
            self.drop_state[peer] = {"first": None, "data_left": None, "ack_left": None}
            self.sent_fsns[peer] = {}
            self.cas[peer] = {}
            self.made[peer] = False
            if self.kinds is not None:
                self.kinds.reset()

    # -- a frame held when its link ends (issue #95)
    def end_watch(self):
        """Each pass, whatever the node's state: the ALE link up now, by peer and claim. When it is no longer the one
        seen last, its end is stamped (status.arq.ale_ends), and every frame passed for it and not yet keyed is
        cancelled (cancel_held). link()'s answer."""
        got = self.link()
        peer, c = got[0], got[2]
        now_up = (peer, c["claim"]) if peer is not None and c is not None else None
        if self.up != now_up:
            if self.up is not None:
                self.ale_ends.append({"at": now_text(), "to": self.up_label, "claim": self.up[1],
                                      "wire": self.up[0]})
            self.up = now_up
            self.up_label = self.peer_label(c["service"], peer) if now_up else None
        self.cancel_held(lambda p, cl: now_up is not None and (p, cl) == now_up)
        return got

    def cancel_held(self, still_up):
        """Every frame passed for a link that is no longer up and not yet keyed is cancelled: on the radio, through
        RadioAir.cancel; on the T1 stand's channel air, the frame its hold keeps."""
        if self.air is not None and self.air.kind == "radio":
            self.air.cancel(still_up)
        h = self.held
        if h is not None and not still_up(h["peer"], h["claim"]):
            self.held = None
            self.finish_cancelled(h["entry"], LINK_ENDED_WHY + ": held, never on the air")

    def held_cancelled(self, claim):
        """True while the frame the PTT owner holds under claim was withdrawn at its link's end: the controller's
        radio report then names no claim, so gale-key's check before PTT on refuses it."""
        return self.air is not None and self.air.kind == "radio" and self.air.held_cancelled(claim)

    def finish_cancelled(self, entry, why):
        entry.update(result="cancelled", why=why, state=None, cancelled_at=now_text())
        self.r.log("arq-cancelled", why=why[:200], frames=len(entry["frames"]))
        self.to_node(put_record("D"))  # not sent: as lost on the air, so the node's ARQ recovers or gives up

    def set_test_hold(self, spec):
        """arq_test_hold (the T1 stand only): the next transmission the gate passes on the channel air is held spec
        seconds (1 to HOLD_MAX_S), as a PTT owner holds an order; "" clears it. (ok, why)."""
        spec = str(spec or "").strip()
        if spec and not (spec.isdigit() and 1 <= int(spec) <= HOLD_MAX_S):
            return False, f"arq_test_hold: whole seconds, 1 to {HOLD_MAX_S}, or empty for none"
        self.test_hold = int(spec) if spec else None
        self.r.log("arq-test-hold-set", kind=spec or "none")
        return True, ""

    def hold_watch(self, mono):
        """Each pass: the T1 hold's frame goes on the channel air once its time is over."""
        h = self.held
        if h is None or mono < h["until"]:
            return
        self.held = None
        ok = self.air is not None and self.air.kind == "channel" and self.air.transmit(h["dpdus"])
        self.channel_sent(h["entry"], h["peer"], ok, "" if ok else "the air did not take it")

    def log_refusal(self, entry, why):
        # Only a reason code goes to the public journal. The detail can name a station or channel.
        code = next((word for word in ("EOM", "tuner", "outbox", "not keyed",
                                       "not granted", "radio is keyed", "claim", "grant", "channel", "Appendix A",
                                       "D_PDU", "ALE link", "no air", "the air", "node") if word in why), "gate")
        self.r.log("arq-refused", why_code=code, why=why[:200], frames=len(entry["frames"]))

    def channel_sent(self, entry, peer, ok, why):
        entry["result"] = "sent" if ok else "refused"
        entry["why"] = why
        entry["state"] = None
        if ok:
            entry["key_at"] = now_text()
            self.note_sent(peer, entry["frames"], entry)
            if peer:
                self.activity(peer, time.monotonic())
        else:
            self.refused.append({"at": entry["at"], "why": why, "frames": [f["type"] for f in entry["frames"]]})
            self.log_refusal(entry, why)
            self.to_node(put_record("D"))

    def peer_addresses(self, svc, peer):
        """Self addresses for this node in service map order, or the wire peer alone."""
        if self.proc_key and self.proc_key[0] == svc:
            peers = dict(self.proc_key[2])
        elif svc and self.r.local_dir():
            peers = read_peers(os.path.join(self.r.local_dir(), svc, PEERS_FILE))
        else:
            return [peer]
        addr = peers.get(peer.upper())
        return [p for p, a in peers.items() if a == addr] or [peer]

    def peer_label(self, svc, peer):
        """First self address for this node in the service map (the book call when known)."""
        return self.peer_addresses(svc, peer)[0]

    def established(self, svc):
        """A two-way CAS link on this ALE claim (Annex B B-0005), on either side.
        Leave readiness and a pending break to submit: never downgrade on refusal."""
        peer, _, c, _ = self.link()
        ph = self.phys.get(peer)
        return bool(c and c["service"] == svc and ph and ph["state"] == "made"
                    and ph["claim"] == c["claim"] and not ph.get("ended"))

    def view_linked(self, entry):
        """status.linked's arq for an entry: true when a message in its service would go with ARQ now. On a link this
        station called, while the node runs; on one it answered, only while the 5066 link the caller's node made is
        up here (made): its operator's data (a receipt, K y) rides that link with no new one. The called station
        never starts a link (Alex, 2026-12-01), and a physical link once made is two-way (STANAG 5066 Annex B, B-0005,
        "a logical link between two nodes that share consistent ARQ state"; the node sends on a made link and calls
        only from idle, src/s5066_cas.h submit)."""
        peer, addr, _, role = self.link()
        return bool(self.ready() and peer is not None and addr == self.node_addr(entry.get("to"))
                    and peer not in self.breaking
                    and (role == "caller" or self.made.get(peer)))

    # -- the physical link's life (issue #90)
    def node_addr(self, peer):
        return dict(self.proc_key[2]).get(peer.upper()) if self.proc_key and peer else None

    def on_link_state(self, addr, st):
        """The node's S record: its CAS-1 state for the peer at addr. A link leaving idle is tagged with the claim of
        the ALE link up to that peer now (None with none: the gate then passes nothing of it)."""
        peer = next((p for p, a in (self.proc_key[2] if self.proc_key else ()) if a == addr), None)
        if peer is None:
            return
        # ale.links keys the peer as ale-link names it; the map's keys are upper case
        lp, linked_addr, c, _ = self.link()
        # An idle report may arrive after the ALE link disappeared. Finish the
        # physical link under its original wire address even then.
        active = next((p for p, ph in self.phys.items()
                       if ph["state"] != "idle" and self.node_addr(p) == addr), None)
        peer = active or (lp if linked_addr == addr else peer)
        name = NODE_STATES[st] if st < len(NODE_STATES) else f"state {st}"
        old = self.phys.get(peer)
        if name == "idle":
            self.phys[peer] = {"state": "idle", "claim": None, "since": now_text()}
            for e in reversed(self.link_ends):
                if e["to"] == peer and e["idle_at"] is None:
                    e["idle_at"] = now_text()
                    e["idle_s"] = round(time.monotonic() - e["mono"], 3)
                    break
        else:
            claim = old["claim"] if old and old["state"] != "idle" else (c["claim"] if lp == peer and c else None)
            self.phys[peer] = {"state": name, "claim": claim, "since": now_text(),
                               "ended": bool(old and old.get("ended") and old["state"] != "idle")}
        if not old or old["state"] != name:
            self.r.log("arq-link-state", kind=name)

    def local_break(self, peer, ph):
        """The ALE link the physical link to peer rode has ended (or the link up is another claim's): the node is told
        at once (L) to break it here, with nothing on the air (src/s5066_cas.h lower_link_lost). No pairing spans it."""
        addr = self.node_addr(peer)
        c = self.r.claim_by_id(ph["claim"]) if ph["claim"] else None
        why = ("the ALE link's claim has ended" if c is None else "the ALE link is being released (TWAS)"
               if c.get("ale") == "releasing" else "Twa ended the ALE link" if c.get("ale") == "ending"
               else f"the ALE link is {c.get('ale') or 'down'}")
        ph["ended"] = True
        self.breaking.pop(peer, None)
        self.last_done = self.last_done_wall = self.last_done_at = None
        self.link_ends.append({"at": now_text(), "mono": time.monotonic(), "to": peer, "claim": ph["claim"],
                               "state": ph["state"], "why": why, "idle_at": None, "idle_s": None})
        self.r.log("arq-link-end", kind=ph["state"], why=why)
        if addr is not None:
            self.to_node(put_record("L", struct.pack(">I", addr)))

    def break_wait_s(self):
        """How long the end key waits for the BREAK CONFIRM after the BREAK's key: one link wait (s5066-link-wait-ms,
        else the ACK wait), less 1 s so the node's own repeat, due at its link wait, is never asked for."""
        try:
            ms = int(self.r.conf.get("s5066-link-wait-ms") or 0)
        except ValueError:
            ms = 0
        ms = ms or self.node_conf()["ack_wait_ms"]
        return max(1.0, (ms - 1000) / 1000.0)

    def break_first(self, c):
        """The end key (r) at the station that called: PHYSICAL LINK BREAK, reason 1, on the physical link made under
        the claim's ALE link, before its TWAS. True when the node was asked; False when there is none to break."""
        peer = c.get("to")
        lp, _, lc, role = self.link()
        if peer is None or lp is None or lp.upper() != peer.upper() or lc is None or lc["claim"] != c["claim"] \
                or role != "caller":
            return False
        ph = self.phys.get(lp)
        if not ph or ph["state"] != "made" or ph["claim"] != c["claim"] or self.node is None:
            return False
        self.to_node(put_record("B", struct.pack(">I", self.node_addr(lp))))
        self.breaking[lp] = {"claim": c["claim"], "asked": time.monotonic(), "key_end": None, "at": now_text()}
        self.r.log("arq-break", why="the end key: PHYSICAL LINK BREAK, reason 1, before the TWAS")
        return True

    def break_over(self, c, mono):
        """True once the end key's BREAK is over: confirmed (the node's link idle), or one link wait after its key
        with no CONFIRM, or BREAK_KEY_S and that wait after the ask with no key at all."""
        lp = next((p for p in self.breaking if p.upper() == (c.get("to") or "").upper()), None)
        b = self.breaking.get(lp) if lp else None
        if b is None or b["claim"] != c["claim"]:
            return True
        ph = self.phys.get(lp)
        wait = self.break_wait_s()
        result = None
        if ph is None or ph["state"] == "idle":
            result = "confirmed"
        elif b["key_end"] is not None and mono - b["key_end"] >= wait:
            result = f"no BREAK CONFIRM {wait:g} s after the BREAK's key: the TWAS goes without it"
        elif b["key_end"] is None and mono - b["asked"] >= wait + BREAK_KEY_S:
            result = f"the BREAK was not keyed within {BREAK_KEY_S + wait:g} s: the TWAS goes without it"
        if result is None:
            return False
        del self.breaking[lp]
        self.breaks.append({"at": now_text(), "asked_at": b["at"], "claim": b["claim"], "result": result,
                            "seconds": round(mono - b["asked"], 3)})
        self.r.log("arq-break-over", ok=result == "confirmed", why=result)
        return True

    # -- the gate
    def automatic_modes(self, service):
        # The node distinguishes the automatic SAP, but its D_PDUs do not name
        # a standing mode. Only one mode may have submissions pending.
        return {q["req"]["standing"] for q in self.pending
                if q["svc"] == service and q["req"].get("standing")}

    def gate(self, dpdus):
        """(ok, control, standing, why, frames) for one transmission. frames: each D_PDU's name, FSN and kind."""
        peer, paddr, c, role = self.link()
        frames = []
        own = self.proc_key[1] if self.proc_key else None
        decoded = []
        for raw in dpdus:
            got = deframe(raw)
            if len(got) != 1:
                return False, None, None, "a D_PDU that does not decode", frames
            decoded.append(got[0][1])
        for raw, d in zip(dpdus, decoded):
            k = self.kinds.kind(d) if self.kinds is not None else UNKNOWN
            frames.append({"type": name_of(d), "fsn": d["fsn"], "kind": k, "drop": d["drop"] or None,
                           "eot": d["eot"], "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest(),
                           "rx_lwe": d.get("rx_lwe"), "acks": d.get("acks")})
        if peer is None:
            return False, None, None, role, frames  # role holds why
        ph = self.phys.get(peer)
        if ph and ph["state"] != "idle" and (ph["claim"] != c["claim"] or ph.get("ended")):
            return False, None, None, "a D_PDU of a physical link made under an earlier ALE link or claim: not on " \
                                      "this one", frames
        if any(d["dst"] != paddr or d["src"] != own for d in decoded):
            return False, None, None, "a D_PDU is not from this node to the linked station's", frames
        kinds = {f["kind"] for f in frames}
        svc = c["service"]
        grants = self.r.grants.get(svc, set())
        if role == "called" and kinds & {START, UNKNOWN}:
            what = ", ".join(sorted({f["type"] for f in frames if f["kind"] in (START, UNKNOWN)}))
            return False, None, None, f"this station answered the link and starts nothing of its own ({what})", frames
        if AUTOMATIC in kinds or (role != "called" and c["kind"] != "operator"):
            modes = self.automatic_modes(svc)
            if len(modes) != 1:
                return False, None, None, f"no unique standing mode for this automatic send in {svc}", frames
            mode = next(iter(modes))
            if mode not in grants:
                return False, None, None, f"no standing grant for {mode} in service {svc}", frames
            return True, "automatic", mode, "", frames
        if role != "called":
            return True, "local", None, "", frames
        if OPERATOR in kinds:
            return True, "local", None, "", frames
        if "ale" not in grants:
            return False, None, None, f"no ale grant in {svc}: the station does not answer", frames
        heard = self.heard_from.get(peer)
        if heard is None or time.monotonic() - heard > ANSWER_IDLE_S:
            return False, None, None, f"nothing from the linked station in {ANSWER_IDLE_S:g} s: the link's grant " \
                                      "keys no answer", frames
        return True, "automatic", "ale", "", frames

    def on_transmission(self, dpdus, mode=None):
        ok, control, standing, why, frames = self.gate(dpdus)
        peer = self.link()[0]
        entry = {"at": now_text(), "mono": time.monotonic(), "frames": frames, "bytes": sum(len(x) for x in dpdus),
                 "control": control, "standing": standing, "result": None, "why": ""}
        if self.air is not None and self.air.kind == "radio":
            entry["mode"] = self.tx_mode_setting() or mode or "600S"
        self.r.log("arq-frame-route", ok=ok, kind=",".join(f["type"] for f in frames), bytes=entry["bytes"])
        if ok and (self.air is None or not self.air.ready()):
            ok, why = False, "no air: s5066-air names none (radio, or channel:127.0.0.1:PORT)" if self.air is None else \
                self.air.why_not() if self.air.kind == "radio" else "the air is not connected"
        if ok and self.air.kind == "radio":
            entry["node_mode"] = mode
            # built and keyed in turn; its result, and the node's D, come when its key is over (radio_done)
            entry["result"] = "taken"
            self.tx.append(entry)
            self.air.take(dpdus, entry, self.link()[2], control, standing, peer)
            self.note_sent(peer, frames, entry)
            # Passed: traffic on the link now, so Twa starts over before the build and the key (several seconds on
            # the unit); radio_done tells it again at the key's end (choice 6b, 2026-12-02: Twa ran out mid-key)
            if peer:
                self.activity(peer, entry["mono"])
            return
        self.tx.append(entry)
        if ok and self.test_hold and self.held is None:
            # the T1 stand's hold: kept off the channel as a PTT owner holds an order (hold_watch), one frame only
            entry.update(result="taken", state="held")
            self.held = {"dpdus": dpdus, "entry": entry, "peer": peer, "claim": self.link()[2]["claim"],
                         "until": entry["mono"] + self.test_hold}
            self.test_hold = None
            if peer:
                self.activity(peer, entry["mono"])
            return
        if ok:
            ok = self.air.transmit(dpdus)
            why = "" if ok else "the air did not take it"
        self.channel_sent(entry, peer, ok, why)

    def radio_done(self, entry, peer, keyed, why, key_at=None, cancelled=False, lead=None):
        """A radio transmission is over (RadioAir.done): on the air, or refused after the gate (the transmitter,
        the EOM pattern, the frame checks, the PTT owner), or cancelled at its link's end (issue #95). The node is
        told D either way: one not sent as lost. A key carries its start (key_at, the PTT owner's, else its end less
        its air time); one whose link ended while it keyed is let finish and carries that end (link_end_at). A keyed
        one carries its key's PTT on, its audio's start (UTC, ms) and its PTT lead (docs/test-procedure.md, "The PTT
        lead"), when its keyer told them."""
        if not keyed and cancelled:
            entry["done_at"] = now_text()
            self.finish_cancelled(entry, why)
            return
        entry.update(result="sent" if keyed else "refused", why="" if keyed else why, state=None)
        if keyed and lead:
            entry.update(ptt_on=text_of(lead["ptt_on"]), audio_start=text_of(lead["audio_start"]),
                         lead_ms=lead["lead_ms"], lead_set_ms=lead["lead_set_ms"], start_up_ms=lead["start_up_ms"],
                         lead_stamp=lead["stamp"])
        entry["done_at"] = now_text()
        if keyed:
            num = isinstance(key_at, (int, float)) and not isinstance(key_at, bool)
            entry["key_at"] = text_of(key_at) if num else text_of(time.time() - float(entry.get("air_s") or 0))
            if entry.get("cancel_asked_at"):
                entry["link_end_at"] = next((e["at"] for e in reversed(self.ale_ends) if e["wire"] == peer),
                                            entry.get("cancel_asked_at"))
                self.r.log("arq-keyed-past-link-end", why=f"key at {entry['key_at']}, link end {entry['link_end_at']}")
            if peer:
                slow = entry.get("mode") in ("75S", "75L") and any(
                    f["type"] in ("DATA-ONLY", "DATA-ACK") for f in entry["frames"])
                self.activity(peer, time.monotonic(), slow)
            entry["done_mono"] = time.monotonic()
            self.key_over(entry)
        else:
            self.refused.append({"at": entry["done_at"], "why": why, "frames": [f["type"] for f in entry["frames"]]})
            self.log_refusal(entry, why)
        self.to_node(put_record("D"))

    def key_over(self, entry):
        """Our key is over: the turnaround starts from it only when it left an answer owed (ANSWER_OWED, issue #91);
        any other key clears the pairing. The end key's BREAK starts its CONFIRM wait here."""
        types = {f["type"] for f in entry.get("frames") or []}
        # Mirror Dts::wait_ms for data. The controller sees a lower bound
        # on hand-over to D (inside the node's interval), excluding jitter.
        self.ack_extra_ms = 0
        if types & {"DATA-ONLY", "DATA-ACK"}:
            pct = self.node_conf()["ack_wait_tx_pct"]
            if entry.get("mode") in ("75S", "75L"):
                pct = max(100, pct)
            if pct > 0:
                elapsed = int((entry["done_mono"] - entry["mono"]) * 1000)
                self.ack_extra_ms = entry["ack_extra_ms"] = elapsed * pct // 100
        if types & set(ANSWER_OWED):
            self.last_done, self.last_done_wall, self.last_done_at = time.monotonic(), time.time(), now_text()
        else:
            self.last_done = self.last_done_wall = self.last_done_at = None
        if "PHYSICAL LINK BREAK" in types:
            for b in self.breaking.values():
                if b["key_end"] is None:
                    b["key_end"] = time.monotonic()

    def live_carrier(self, radio, active, failed=False, rate=None):
        """Hold the node's quiet-channel timers while the live modem receives audio."""
        if self.air is None or self.air.kind != "radio" or self.node is None:
            return
        ale = self.r.ale
        if ale is None or radio != ale.radio()[0]:
            return
        peer, _, claim, _ = self.link()
        link = (peer, claim["claim"]) if peer is not None else None
        if not active:
            if self.live_carrier_until is not None:
                self.live_carrier_until = None
                # A decoded preamble has no DTS address. Attribute a failed
                # reception only to the same claim that owned the radio at sync.
                if failed and link is not None and link == self.live_carrier_link:
                    self.burst_quality(rate, None, failed=True)
                self.live_carrier_link = None
                self.to_node(put_record("c"))
        elif link is not None:
            # Recover if the receive process exits before NO CARRIER. This is
            # the modem's own longest burst (m110_lan --rx-max default).
            self.live_carrier_until = time.monotonic() + 120
            self.live_carrier_link = link
            self.to_node(put_record("C"))

    def burst_quality(self, rate, quality, failed=False):
        if self.tx_mode_setting() or not self.node_conf()["drc_enabled"]:
            return
        _, addr, _, _ = self.link()
        if addr is None:
            return
        rate = rate if type(rate) is int and 0 < rate <= 65535 else 0
        score = -32768
        if type(quality) in (int, float) and math.isfinite(quality):
            score = round(max(-327.67, min(327.67, quality)) * 100)
        self.to_node(put_record("Q", struct.pack(">IHBh", addr, rate, int(failed), score)))

    def heard_burst(self, radio, data, carrier_utc=None, rate=None, quality=None):
        """A burst live-110a decoded on radio, not our own transmission (gale_rx live_burst): True when it holds
        D_PDUs and goes to the node, as carrier on, its D_PDUs and carrier off (the receive filter and the test
        drop in received()); "withheld" when it starts with the D_PDU sync and yet holds no D_PDU that deframes
        (issue #96): 5066 traffic all the same, never the core's, logged in status.arq.rx and arq-withheld; False
        when it is not 5066 traffic and goes to the core as before. The core's own U_PDUs never start with 0x90:
        its frames start with SOH, its pieces with "PS", and its plain text is ASCII."""
        if self.air is None or self.air.kind != "radio" or self.proc is None:
            return False
        ale = self.r.ale
        if ale is None or radio != ale.radio()[0]:
            return False
        got = deframe(data)
        if not got and data.startswith(SYNC):
            self.rx.append({"at": now_text(), "type": None, "fsn": None, "bytes": len(data),
                            "result": f"withheld: {WITHHELD_WHY}"})
            self.r.log("arq-withheld", why=WITHHELD_WHY, bytes=len(data))
            self.burst_quality(rate, None, failed=True)
            return "withheld"
        if not got:
            return False
        wall = getattr(self, "last_done_wall", None)
        num = isinstance(carrier_utc, (int, float)) and not isinstance(carrier_utc, bool)
        self.carrier_at = text_of(carrier_utc) if num else None  # on_air C takes it for the burst's record
        if self.last_done is not None and wall is not None and num:
            # the turnaround from our key's end to the far burst's carrier, by its sample time (live-110a hands the
            # burst over whole, after its end), and when it reached the node; only after a key that left an answer
            # owed, and never across a link's end or a new claim (key_over, local_break, link_watch: issue #91)
            self.turnarounds.append({"at": now_text(), "ms": round((carrier_utc - wall) * 1000),
                                     "basis": "carrier", "delivered_ms": round((time.time() - wall) * 1000),
                                     "key_end_at": self.last_done_at, "ack_extra_ms": self.ack_extra_ms})
            self.last_done = self.last_done_wall = self.last_done_at = None
        self.live_timing = {"source": "live-110a", "controller_utc": time.time()}
        self.live_carrier_until = None
        try:
            self.on_air("C", b"")
            for raw, _ in got:
                self.on_air("F", raw)
            peer, addr, _, _ = self.link()
            own = self.proc_key[1] if self.proc_key else None
            types = {d["type"] for _, d in got if d["src"] == addr and d["dst"] == own}
            if types:
                # Even a test-dropped D_PDU was received on this link.
                if rate == 75 and not types.isdisjoint(DATA_TYPES):
                    self.activity(peer, time.monotonic(), True)
                self.burst_quality(rate, quality)
            self.on_air("c", b"")
        finally:
            self.live_timing = None
        return True

    def note_sent(self, peer, frames, entry):
        if peer is None:
            return
        seen = self.sent_fsns.setdefault(peer, {})
        cas = self.cas.setdefault(peer, {})
        for f in frames:
            if f["type"] == "FULL RESET ACK":
                self.made[peer] = True   # the caller's FULL RESET answered: its link is made here (C.7.4)
            elif f["type"] in (CAS_NAMES[CAS_BREAK_CONFIRM], CAS_NAMES[CAS_BREAK]):
                self.made[peer] = False
            if f["type"] == CAS_NAMES[CAS_REQUEST]:
                cas.setdefault("request", entry["mono"])
            elif f["type"] == "FULL RESET CMD":
                cas.setdefault("reset_cmd", entry["mono"])
            if f["fsn"] is None or f["type"] not in ("DATA-ONLY", "DATA-ACK"):
                continue
            if f["fsn"] in seen:
                first = seen[f["fsn"]]
                end = first[2].get("done_mono")
                self.resent.append({"fsn": f["fsn"], "first_at": first[1], "again_at": entry["at"],
                                    "wait_s": round(entry["mono"] - first[0], 3),
                                    "after_key_end_s": round(entry["mono"] - end, 3) if end is not None else None,
                                    "kind": f["kind"]})
            else:
                seen[f["fsn"]] = (entry["mono"], entry["at"], entry)

    def activity(self, peer, mono, slow_data=False):
        """141B A.5.5.3.4, A.5.5.3.5.2: preset Twa on actual traffic, never on a quiet ACK wait."""
        if self.r.ale is None or self.r.ale.proc is None:
            return
        # The final data event must supersede even a recent carrier or key report.
        if not slow_data and mono - self.activity_at.get(peer, -9.0) < 1.0:
            return
        self.activity_at[peer] = mono
        preset = f" {self.node_conf()['link_timeout_ms']}" if slow_data else ""
        self.r.ale.proc.send(f"ACTIVITY {peer}{preset}")

    def to_node(self, data):
        if self.node is not None:
            self.node.send(data)

    # -- from the air
    def on_air(self, t, p):
        mono = time.monotonic()
        if t == "D":
            if self.tx:
                self.tx[-1]["done_at"] = now_text()
                self.tx[-1]["done_mono"] = mono
                self.key_over(self.tx[-1])
            self.to_node(put_record("D"))
        elif t == "C":
            self.in_burst, self.burst_acks = True, 0
            self.burst_carrier, self.carrier_at = self.carrier_at or now_text(), None
            if self.last_done is not None:
                self.turnarounds.append({"at": now_text(), "ms": round((mono - self.last_done) * 1000),
                                         "key_end_at": self.last_done_at, "ack_extra_ms": self.ack_extra_ms})
                self.last_done = self.last_done_wall = self.last_done_at = None
            self.to_node(put_record("C"))
        elif t == "c":
            if self.in_burst and self.burst_acks:
                self.ack_bursts += 1
            if self.in_burst:
                # each burst heard: its carrier (the radio's by sample time) and its hand-over (#92's gap on air)
                self.bursts.append({"at": now_text(), "carrier_at": self.burst_carrier,
                                    **(self.live_timing or {})})
            self.in_burst = False
            self.to_node(put_record("c"))
        elif t == "F":
            keep = b"".join(raw for raw, d in deframe(p) if self.received(raw, d, mono))
            if keep:
                self.to_node(put_record("F", keep))

    def received(self, raw, d, mono):
        """True when a D_PDU from the air goes on to the node: from the linked station's node to ours, while the link
        is up, and not the test drop's."""
        peer, paddr, _, why = self.link()
        own = self.proc_key[1] if self.proc_key else None
        e = {"at": now_text(), "type": name_of(d), "fsn": d["fsn"], "result": "to the node"}

        if self.live_timing is not None:
            e.update(self.live_timing, sha256=hashlib.sha256(raw).hexdigest())
        if peer is None:
            e["result"] = f"dropped: {why}"
        elif d["src"] != paddr or d["dst"] != own:
            e["result"] = "dropped: not from the linked station's node to this one (a third station's frame)"
        elif self.drop_now(peer, d):
            e["result"] = "dropped: the test drop (arq-test-drop)"
            self.drops.append({"at": e["at"], "type": e["type"], "fsn": d["fsn"]})
            self.r.log("arq-test-drop", kind=e["type"], fsn=d["fsn"])
        self.rx.append(e)
        self.r.log("arq-frame-received", kind=e["type"], bytes=len(raw), ok=e["result"] == "to the node")
        if e["result"] != "to the node":
            return False
        self.heard_from[peer] = mono
        self.activity(peer, mono)
        cas = self.cas.setdefault(peer, {})
        if d.get("cas") == CAS_ACCEPTED:
            cas.setdefault("accepted", mono)
        if d.get("cas") in (CAS_BREAK, CAS_BREAK_CONFIRM) or d["type"] == WARNING:
            self.made[peer] = False
        if d["type"] == RESET and d.get("reset_ack"):
            cas.setdefault("reset_ack", mono)
        return True

    def drop_now(self, peer, d):
        spec = self.drop_spec()
        if spec is None:
            return False
        kind, times = spec
        st = self.drop_state.setdefault(peer, {"first": None, "data_left": None, "ack_left": None})
        if kind == "break1":
            if d.get("cas") != CAS_BREAK:
                return False
            left = st.setdefault("break_left", times)
            if left <= 0:
                return False
            st["break_left"] = left - 1
            return True
        if kind == "data3":
            if d["type"] not in DATA_TYPES:
                return False
            if st["first"] is None and d["start"] and len(d["segment"]) >= 2 and d["segment"][0] >> 4 == 0 \
                    and d["segment"][1] >> 4 == SPDU_DATA:
                st["first"] = (d["fsn"] + 2) % 256
                st["data_left"] = times
            if st["first"] is not None and d["fsn"] == st["first"] and st["data_left"]:
                st["data_left"] -= 1
                return True
            return False
        if d["type"] != ACK_ONLY:
            return False
        if st["ack_left"] is None:
            st["ack_left"] = times
        if st["ack_left"] <= 0:
            return False
        if self.burst_acks == 0:
            self.burst_acks = 1  # the first ACK of this burst: this burst is one of the dropped
            st["ack_left"] -= 1
            st["ack_burst"] = self.ack_bursts
            return True
        return st.get("ack_burst") == self.ack_bursts

    # -- SIS with the node
    def submit(self, cid, svc, kind, req):
        """A core request with ARQ (transmission mode 1): to the node, for the linked station's node. None when
        taken; (reason, why) to reject now."""
        rej = sis.UD_REJ_NODE_NOT_RESPONDING
        if not self.program():
            return rej, "this station runs no 5066 node (s5066-node is not set): no ARQ"
        if self.proc_key is None or self.proc_key[0] != svc:
            return rej, f"no 5066 node runs in {svc}: {self.why or 'not started'}"
        if not self.ready():
            return rej, "the 5066 node is starting: its SIS is not bound yet"
        peer, paddr, c, role = self.link()
        if peer is None:
            return rej, role
        expected = req.get("arq_peer")
        if expected and self.node_addr(expected) != paddr:
            return rej, "no ALE link is up to this message's recipient"
        if peer in self.breaking:
            return rej, "the link is being ended (the end key's PHYSICAL LINK BREAK): no ARQ"
        if kind == "automatic":
            mode = req.get("standing")
            if not mode or mode not in self.r.grants.get(svc, ()):
                return sis.UD_REJ_UNKNOWN, f"no exact standing grant for automatic ARQ in {svc}"
            if self.automatic_modes(svc) - {mode}:
                return sis.UD_REJ_UNKNOWN, f"another standing mode has an ARQ send in progress in {svc}"
        sap = int(self.r.conf["sap-operator" if kind == "operator" else "sap-automatic"])
        x = self.sis.get(sap)
        st = {"tx_mode": TX_ARQ, "confirm": CONFIRM_CLIENT, "order": 0}
        x["conn"].send(sis.unidata_request(req["priority"], req["dest_sap"], paddr, st, req["ttl"], req["updu"]))
        p = {"cid": cid, "svc": svc, "sap": sap, "req": req, "mono": time.monotonic(),
             "entry": {"sha256": req["sha256"], "kind": kind, "bytes": len(req["updu"]), "submitted_at": now_text(),
                       "state": "with the node", "phase": PHASE_ACK, "reason": None,
                       "answered_at": None, "seconds": None, "why": ""}}
        self.pending.append(p)
        self.requests.append(p["entry"])
        self.r.note_last({"send": None, "sha256": req["sha256"], "service": svc,
                          "channel": c.get("ale_channel"), "result": "unknown", "why": "", "arq": True})
        self.r.log("arq-submitted", kind=kind, bytes=len(req["updu"]))
        return None

    def on_node_sis(self, sap, p):
        t = p["type"]
        if t == sis.S_BIND_ACCEPTED:
            self.sis[sap]["bound"] = True
            self.r.log("arq-bound", kind=self.saps().get(sap))
        elif t == sis.S_BIND_REJECTED:
            self.fail(f"the 5066 node rejected the bind of SAP {sap} (reason {p['reason']})", time.monotonic())
        elif t in (sis.S_UNIDATA_REQUEST_CONFIRM, sis.S_UNIDATA_REQUEST_REJECTED):
            ok = t == sis.S_UNIDATA_REQUEST_CONFIRM
            for i, q in enumerate(self.pending):
                if q["sap"] == sap and q["req"]["updu"][:len(p["data"])] == p["data"]:
                    del self.pending[i]
                    self.answer(q, ok, p.get("reason", 0), "" if ok else REJECT_WHY.get(p.get("reason"), "rejected"))
                    return
            self.r.log("arq-answer-unmatched", ok=ok)
        elif t == sis.S_UNIDATA_INDICATION:
            self.r.arq_indicate(self.proc_key[0] if self.proc_key else None, p)

    def on_awaiting_confirm(self, prefix):
        """The node's R record: every D_PDU of that request is acknowledged and its confirm_wait_ms runs (A.2.1.7)."""
        for q in self.pending:
            if q["entry"]["phase"] == PHASE_ACK and q["req"]["updu"][:len(prefix)] == prefix:
                q["entry"]["phase"] = PHASE_CONFIRM
                return

    def answer(self, q, ok, reason, why):
        """The node's answer, to the core: the confirm (state delivered: the next-hop transfer is done, A.2.1.7) or the reject."""
        e = q["entry"]
        e.update(state="delivered" if ok else "not delivered", answered_at=now_text(),
                 phase=PHASE_CONFIRMED if ok else PHASE_REJECTED, reason=None if ok else reason,
                 seconds=round(time.monotonic() - q["mono"], 3), why=why)
        if ok:
            self.r.sis.answer(q["cid"], q["req"])
        else:
            self.r.sis.answer(q["cid"], q["req"], (reason, f"not delivered: {why}"))
        self.r.note_last({"send": None, "sha256": q["req"]["sha256"], "service": q["svc"], "channel": None,
                          "result": "delivered" if ok else "refused", "why": "" if ok else f"not delivered: {why}",
                          "arq": True})
        self.r.log("arq-answered", ok=ok, why=why[:200], seconds=e["seconds"])

    # -- status
    def view(self, history=True):
        """status.arq. history False leaves the records kept (HISTORY) out, and says so ("history": false): the plain
        status the core reads stays well inside the 64 KiB it reads of a reply, however long the controller runs."""
        peer, _, c, role = self.link()
        spec = self.drop_spec()
        cas = self.cas.get(peer, {}) if peer else {}
        setup = None
        if "request" in cas and "reset_ack" in cas:
            setup = round((cas["reset_ack"] - cas["request"]) * 1000)
        config = self.node_conf()
        out = {"running": self.proc is not None, "ready": self.ready(), "why": self.why,
               "service": self.proc_key[0] if self.proc_key else None,
               "link": {"to": self.peer_label(c["service"], peer) if peer else None,
                        "role": role if peer else None, "why": "" if peer else role,
                        "setup_ms": setup, "called_setup": cas.get("accepted") is not None and "request" not in cas},
               "air": None if self.air is None else {"kind": self.air.kind, "ready": self.air.ready()},
               "answer_idle_s": ANSWER_IDLE_S,
               "ack_wait_ms": config["ack_wait_ms"],
               "link_timeout_ms": config["link_timeout_ms"],
               "confirm_wait_ms": config["confirm_wait_ms"],
               "ack_wait_tx_pct": config["ack_wait_tx_pct"],
               "max_segment": config["max_segment"],
               "ack_timeouts": list(self.ack_timeouts),
               "data_rate": config["data_rate"],
               "tx_mode": self.tx_mode_view(),
               "test_drop": {"setting": self.drop_setting() or None,
                             "spec": f"{spec[0]}x{spec[1]}" if spec else None, "dropped": list(self.drops)},
               "requests": list(self.requests),
               "tx": [{k: v for k, v in e.items() if k not in ("mono", "done_mono", "node_mode")} for e in self.tx],
               "rx": list(self.rx), "refused": list(self.refused), "resent": list(self.resent),
               "turnarounds": list(self.turnarounds), "bursts": list(self.bursts),
               "physical": [{"to": p, **{k: v for k, v in ph.items()}} for p, ph in sorted(self.phys.items())],
               "breaking": sorted(self.breaking), "breaks": list(self.breaks),
               "ale_ends": [{k: v for k, v in e.items() if k != "wire"} for e in self.ale_ends],
               "test_hold": {"setting": str(self.test_hold) if self.test_hold else None,
                             "held": self.held is not None},
               "link_ends": [{k: v for k, v in e.items() if k != "mono"} for e in self.link_ends]}
        if not history:
            for k in HISTORY:
                del out[k]
        out["history"] = history
        return out


# A request's phase, as the node reports it: its D_PDUs not all acknowledged yet (sending, awaiting ACK, C.7.5.6),
# all acknowledged and the far client's confirmation awaited (A.2.1.7), then the node's answer.
PHASE_ACK, PHASE_CONFIRM = "awaiting ACK", "awaiting delivery confirmation"
PHASE_CONFIRMED, PHASE_REJECTED = "confirmed", "rejected"
REJECT_WHY = {0: "the 5066 node gave no reason", 1: "its time to live ran out before the far station had it",
              2: "the far station's client is not bound on its SAP", 3: "the far station's node did not respond",
              4: "the U_PDU is larger than the MTU", 5: "no transmission mode"}
