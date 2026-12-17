#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""live-110a: a live 110A, 110B Appendix C and 110D Appendix D decoder on a radio's RTP receive stream (Physical layer, data modem).

  live_110a.py run --modem PATH/m110_lan --out-dir DIR [--group G] [--port P] [--iface IF]
                   [--appc-rx PATH/appc_rx] [--modem-port N] [--run-s S] [--status FILE] [--feed SOCK --radio NAME]

It joins the radio's RTP L16 multicast group as one more receiver, beside draws-rtp recv, so the
loopback and gale-rx's recorder are untouched. It feeds the audio, in RTP timestamp order, to
m110_lan (110A and Appendix D streaming receive) on its stdin, and holds
m110_lan's TCP data socket as the DTE (A.5.1). Each reception (CARRIER DETECTED, data, NO
CARRIER) is one burst. The same PCM also goes to appc_rx, which decodes Appendix C
interleaver blocks as they arrive. See docs/live-110a.md and docs/station-controller.md.

Sample time: RTCP sender reports from the radio head map each RTP timestamp to UTC (the Pi's
clock on GPS PPS). Every modem event is stamped with the sample time of the newest sample m110_lan
had been given when the event arrived, beside the wall time it arrived. The Appendix D burst
uses its detected preamble sample for the carrier time.

Output, all in --out-dir (mode 700): events.jsonl (one JSON line per carrier event and per burst,
no payload bytes), burst-<n>.bin (each burst's bytes, mode 600), modem.log (m110_lan's stderr),
and the status file (--status, default status.json in --out-dir) rewritten every 5 s: RTP
packets expected, received, lost, late, duplicated, reordered, frames filled with zeros, CPU
seconds of this process and of m110_lan.

With --feed, each burst with bytes is handed to the station controller (gale-rx) on its live
decoders' socket (gale-rx.conf live-socket, SOCK_SEQPACKET): one JSON message with the radio's
name, the waveform, the bytes in base64 and the sample times. gale-rx sends it to the core as
S_UNIDATA_INDICATION on the SIS socket of the service the radio is on, and answers ok or why not;
the answer goes in events.jsonl ("feed"). A thread sends it, so the stream never waits on gale-rx.

Nothing here keys, talks CAT or opens a transmit device. m110_lan's transmit side is never
driven: this DTE sends no Data Transfer packet.
"""

import argparse
import base64
import collections
import hashlib
import json
import math
import os
import queue
import re
import select
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time

RATE = 48000
PT = 96
RTP_VERSION = 2
NTP_UNIX = 2208988800
SO_TIMESTAMPNS = getattr(socket, "SO_TIMESTAMPNS", 35)
RCVBUF = 1 << 20
HOLD_FRAMES = 4800          # a gap is filled with zeros once 100 ms of later audio is in
MAX_GAP = 2 * RATE          # a timestamp jump over 2 s starts a new stream
STATUS_S = 5.0
CAT_SILENCE_S = 2.0         # cat: no packet this long ends the capture
LAG_WINDOW_S = 15.0         # cat --lag-file: the receive path's lag, over this long
LAG_WRITE_S = 1.0           # cat --lag-file: rewritten this often

# MIL-STD-188-110D Appendix A, TCP data socket (A.5.1); m110_lan/appa_proto.h has the same.
APPA_PRE = b"\x49\x50\x55"
T_DATA, T_CONNECT, T_CONNECT_ACK, T_ERROR = 0x00, 0x01, 0x02, 0xFF
C_DATA_TRANSFER, C_TX_STATUS, C_CARRIER, C_TX_SETUP, C_INIT_SETUP, C_PROBE = 0x00, 0x05, 0x08, 0x09, 0x0A, 0x0B
ORDER_FIRST_ONLY, ORDER_FIRST_AND_LAST, ORDER_CONT, ORDER_LAST = 1, 2, 3, 4
APPA_VERSION = 12
MODEM_VERDICTS = {1: "accepted", 2: "quality-rejected", 3: "decode-failed", 4: "aborted", 5: "no-eom"}
MISSING_VERDICT = "missing-verdict"


def crc16(b):
    """A.5.3: x16+x15+x12+x11+x8+x6+x3+1, LSB first, initial 0 (appa_proto.h crc16)."""
    crc = 0
    for byte in b:
        j = 1
        while j & 0xFF:
            bit = (crc & 1) ^ (1 if byte & j else 0)
            crc >>= 1
            if bit:
                crc ^= 0x9299
            j <<= 1
    return crc


def appa_packet(ptype, payload=b""):
    h = APPA_PRE + bytes((ptype,)) + struct.pack("!H", len(payload))
    h += struct.pack("!H", crc16(h))
    if payload:
        h += payload + struct.pack("!H", crc16(payload))
    return h


class AppaParser:
    """Stream parser: complete packets with good CRCs; a bad one is dropped (A.5.1.2.3)."""

    def __init__(self):
        self.buf = bytearray()
        self.drops = 0

    def feed(self, b):
        self.buf += b

    def take(self):
        while True:
            i = self.buf.find(APPA_PRE)
            if i < 0:
                del self.buf[:max(0, len(self.buf) - 2)]
                return None
            del self.buf[:i]
            if len(self.buf) < 8:
                return None
            if crc16(self.buf[:6]) != struct.unpack_from("!H", self.buf, 6)[0]:
                del self.buf[:1]
                self.drops += 1
                continue
            n = struct.unpack_from("!H", self.buf, 4)[0]
            total = 8 + (n + 2 if n else 0)
            if len(self.buf) < total:
                return None
            ptype = self.buf[3]
            payload = bytes(self.buf[8:8 + n])
            if n and crc16(payload) != struct.unpack_from("!H", self.buf, 8 + n)[0]:
                del self.buf[:1]
                self.drops += 1
                continue
            del self.buf[:total]
            return ptype, payload


def unwrap(x, ref, bits):
    m = 1 << bits
    d = (x - ref) % m
    if d >= m // 2:
        d -= m
    return ref + d


def rtp_unpack(pkt):
    if len(pkt) < 12:
        return None
    b0, b1, seq, ts, ssrc = struct.unpack_from("!BBHII", pkt)
    if b0 >> 6 != RTP_VERSION or (b1 & 0x7F) != PT:
        return None
    off = 12 + 4 * (b0 & 0x0F)
    if b0 & 0x10:
        if len(pkt) < off + 4:
            return None
        off += 4 + 4 * struct.unpack_from("!H", pkt, off + 2)[0]
    end = len(pkt) - (pkt[-1] if b0 & 0x20 else 0)
    if end < off or (end - off) % 2:
        return None
    return seq, ts, ssrc, pkt[off:end]


def rtcp_srs(pkt):
    out, off = [], 0
    while off + 4 <= len(pkt):
        b0, pt, length = struct.unpack_from("!BBH", pkt, off)
        end = off + 4 * (length + 1)
        if b0 >> 6 != RTP_VERSION or end > len(pkt):
            break
        if pt == 200 and length >= 6:
            ssrc, sec, frac, rts = struct.unpack_from("!IIII", pkt, off + 4)
            out.append((ssrc, sec - NTP_UNIX + frac / (1 << 32), rts))
        off = end
    return out


def rtcp_cnames(pkt):
    """{ssrc: CNAME} from the SDES packets of a compound RTCP packet (RFC 3550 6.5): the sender's name,
    rtp-send@HOST for tools/rtp_send.py."""
    out, off = {}, 0
    while off + 4 <= len(pkt):
        b0, pt, length = struct.unpack_from("!BBH", pkt, off)
        end = off + 4 * (length + 1)
        if b0 >> 6 != RTP_VERSION or end > len(pkt):
            break
        if pt == 202:
            p = off + 4
            for _ in range(b0 & 0x1F):
                if p + 4 > end:
                    break
                ssrc = struct.unpack_from("!I", pkt, p)[0]
                p += 4
                while p + 2 <= end and pkt[p] != 0:
                    kind, n = pkt[p], pkt[p + 1]
                    if kind == 1:
                        out[ssrc] = pkt[p + 2:p + 2 + n].decode("ascii", "replace")
                    p += 2 + n
                p = (p + 4) & ~3  # the chunk's null item, then padding to 32 bits
        off = end
    return out


class Lag:
    """cat --lag-file: the receive path's lag, measured (docs/ale-link.md, "The reply's start"). For each write of
    audio to stdout, the wall clock just before it less the sample time of the newest sample written, from the sender
    reports (the sender's clock at its capture). Every LAG_WRITE_S the file holds, over the last LAG_WINDOW_S: `min_ms`
    and `max_ms`, `n` writes, `since` (the oldest write's time) and `at` (now), and `same_host`: the sender names
    itself rtp-send@ this host, so both times are on one clock. The audio reaches ale-link no earlier than its write,
    and the sample left the air no later than its capture, so each value is never more than the path's lag."""

    def __init__(self, path, host=None):
        self.path = path
        self.me = f"rtp-send@{host or socket.gethostname()}"
        self.q = collections.deque()
        self.next = 0.0

    def add(self, t, sample_t):
        if sample_t is not None:
            self.q.append((t, (t - sample_t) * 1000.0))

    def write(self, now, cname):
        while self.q and self.q[0][0] < now - LAG_WINDOW_S:
            self.q.popleft()
        if now < self.next:
            return
        self.next = now + LAG_WRITE_S
        v = [x for _, x in self.q]
        rec = {"at": round(now, 3), "since": round(self.q[0][0], 3) if self.q else None,
               "min_ms": round(min(v), 1) if v else None, "max_ms": round(max(v), 1) if v else None, "n": len(v),
               "same_host": cname == self.me}
        tmp = self.path + ".tmp"
        try:
            with open(tmp, "w") as f:
                json.dump(rec, f, sort_keys=True)
            os.replace(tmp, self.path)
        except OSError:
            pass


def be_to_le(b):
    a = bytearray(b)
    a[0::2], a[1::2] = b[1::2], b[0::2]
    return bytes(a)


def cpu_s(pid):
    """utime + stime of a process, in seconds, from /proc."""
    try:
        with open(f"/proc/{pid}/stat") as f:
            fields = f.read().rsplit(")", 1)[1].split()
        return (int(fields[11]) + int(fields[12])) / os.sysconf("SC_CLK_TCK")
    except (OSError, IndexError, ValueError):
        return None


class Stream:
    """One RTP stream, in timestamp order, with its loss counters and its RTP-to-UTC map."""

    def __init__(self):
        self.c = collections.Counter()
        self.pending_rtcp = collections.OrderedDict()
        self.reset(None)

    def reset(self, ssrc):
        self.ssrc = ssrc
        self.jbuf = {}
        self.next_ts = None
        self.hi_ts = None
        self.base_seq = self.max_seq = None
        self.seen = set()
        self.sr = None              # (unix time, extended rtp ts) of the last sender report
        self.cname = None           # the sender's CNAME, from its SDES

    def expected(self):
        return 0 if self.base_seq is None else self.max_seq - self.base_seq + 1

    def on_rtp(self, pkt):
        u = rtp_unpack(pkt)
        if u is None or not u[3]:
            self.c["malformed"] += 1
            return
        seq, ts, ssrc, payload = u
        if ssrc != self.ssrc:
            if self.ssrc is not None:
                self.c["new_streams"] += 1
                self._fold()
            self.reset(ssrc)
            report, self.cname = self.pending_rtcp.pop(ssrc, (None, None))
            if report is not None:
                self.set_sender_report(*report, ref=ts)
        if self.hi_ts is None:
            ext = ts
            self.hi_ts = ext
            self.base_seq = self.max_seq = seq
        else:
            ext = unwrap(ts, self.hi_ts, 32)
            if abs(ext - self.hi_ts) > MAX_GAP:
                self.c["resyncs"] += 1
                self._fold()
                self.reset(ssrc)
                ext = ts
                self.hi_ts = ext
                self.base_seq = self.max_seq = seq
        es = unwrap(seq, self.max_seq, 16)
        if es > self.max_seq:
            self.max_seq = es
        elif es < self.max_seq:
            self.c["reordered"] += 1
        if es in self.seen:
            self.c["duplicates"] += 1
            return
        self.seen.add(es)
        if len(self.seen) > 4096:
            lo = self.max_seq - 2048
            self.seen = {s for s in self.seen if s >= lo}
        self.c["received"] += 1
        n = len(payload) // 2
        if self.next_ts is not None and ext < self.next_ts:
            self.c["late"] += 1
            return
        self.jbuf[ext] = be_to_le(payload)
        self.hi_ts = max(self.hi_ts, ext + n)
        if self.next_ts is None:
            self.next_ts = ext

    def _fold(self):
        """Keep the totals of a stream that ends (new SSRC or resync)."""
        self.c["expected_prev"] += self.expected()

    def set_sender_report(self, unix, rts, ref):
        self.sr = (unix, unwrap(rts, ref, 32))
        self.c["sender_reports"] += 1

    def on_rtcp(self, pkt):
        reports = {ssrc: (unix, rts) for ssrc, unix, rts in rtcp_srs(pkt)}
        names = rtcp_cnames(pkt)
        report = reports.pop(self.ssrc, None)
        if report is not None:
            self.set_sender_report(*report, ref=self.hi_ts if self.hi_ts is not None else report[1])
        self.cname = names.pop(self.ssrc, self.cname)

        # RTP and RTCP arrive on different sockets. Preserve a report that
        # precedes its sender's first media packet without switching streams.
        for ssrc in reports.keys() | names.keys():
            old_report, old_name = self.pending_rtcp.pop(ssrc, (None, None))
            self.pending_rtcp[ssrc] = (reports.get(ssrc, old_report), names.get(ssrc, old_name))
            if len(self.pending_rtcp) > 8:
                self.pending_rtcp.popitem(last=False)

    def utc(self, ext):
        if self.sr is None:
            return None
        return self.sr[0] + (ext - self.sr[1]) / RATE

    def take(self, gap_starts=None):
        """Audio ready to play in time order, with gaps filled after HOLD_FRAMES.
        If given, record the RTP timestamp of each synthetic silence chunk in gap_starts."""
        out = []
        while self.next_ts is not None:
            b = self.jbuf.pop(self.next_ts, None)
            if b is not None:
                out.append((self.next_ts, b))
                self.next_ts += len(b) // 2
                continue
            if not self.jbuf or self.hi_ts - self.next_ts < HOLD_FRAMES:
                break
            nxt = min(self.jbuf)
            gap = nxt - self.next_ts
            if gap <= 0:                        # overlapping packet: drop the stale one
                self.jbuf.pop(nxt)
                continue
            self.c["zero_frames"] += gap
            self.c["gaps"] += 1
            if gap_starts is not None:
                gap_starts.add(self.next_ts)
            out.append((self.next_ts, b"\0\0" * gap))
            self.next_ts = nxt
        return out


class Modem:
    """m110_lan as a child, fed on stdin by a writer thread so the RTP loop never blocks."""

    def __init__(self, path, port, out_dir, rx_110d=True, feed=None, radio=None):
        self.port = port
        self.q = queue.Queue(maxsize=2000)          # 20 s of 10 ms blocks
        self.log = open(os.path.join(out_dir, "modem.log"), "ab", buffering=0)
        argv = [path, "--rx-in", "-", "--rx-fast", "--rx-max", "0", "--bind", "127.0.0.1",
                "--port", str(port), "--rci-port", str(port + 1), "--udp-port", str(port + 2),
                "--tx-out", os.path.join(out_dir, "tx-never-%d.wav")]
        if rx_110d:
            argv.append("--rx-110d")
        if feed:
            argv.extend(["--activity-feed", feed, radio])
        self.verdict_socket, modem_verdict_socket = socket.socketpair(socket.AF_UNIX, socket.SOCK_DGRAM)
        self.verdict_socket.setblocking(False)
        self.next_verdict = None
        verdict_fd = modem_verdict_socket.fileno()
        argv.extend(("--rx-verdict-fd", str(verdict_fd)))
        self.argv = argv
        # m110_lan does not exit at the end of its input, so it is stopped here (stop), and it gets
        # SIGTERM from the kernel if this process dies first (PR_SET_PDEATHSIG).
        try:
            self.p = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=self.log, stderr=self.log,
                                      pass_fds=(verdict_fd,), preexec_fn=_die_with_parent)
        except BaseException:
            self.verdict_socket.close()
            self.log.close()
            raise
        finally:
            modem_verdict_socket.close()
        self.dropped_blocks = 0
        threading.Thread(target=self._writer, daemon=True).start()

    def _writer(self):
        while True:
            b = self.q.get()
            if b is None:
                return
            try:
                self.p.stdin.write(b)
                self.p.stdin.flush()
            except (BrokenPipeError, ValueError):
                return

    def feed(self, b):
        try:
            self.q.put_nowait(b)
        except queue.Full:
            self.dropped_blocks += 1

    def result(self, packet_id):
        """Match the private verdict, quality and mode to this reception’s final data packet."""
        if packet_id is None:
            return MISSING_VERDICT, None, None, None
        while True:
            if self.next_verdict is None:
                try:
                    record = self.verdict_socket.recv(64)
                except BlockingIOError:
                    return MISSING_VERDICT, None, None, None
                if not 13 <= len(record) < 64:
                    continue
                self.next_verdict = record
            record = self.next_verdict
            if record[:12] > packet_id:
                return MISSING_VERDICT, None, None, None
            self.next_verdict = None
            if record[:12] == packet_id:
                verdict = MODEM_VERDICTS.get(record[12], MISSING_VERDICT)
                quality = None
                quality_text, _, metadata = record[13:].partition(b" ")
                if verdict == "accepted" and quality_text:
                    try:
                        number = float(quality_text)
                        if math.isfinite(number):
                            quality = number
                    except ValueError:
                        pass
                if metadata in (b"600H", b"1200H"):
                    return verdict, quality, metadata.decode("ascii"), None
                mode, _, start = metadata.partition(b" ")
                if re.fullmatch(rb"D(?:0[SML]|(?:[1-9]|1[0-3])[USML])", mode) and start.isdigit():
                    return verdict, quality, mode.decode("ascii"), int(start)
                return verdict, quality, None, None

    def stop(self):
        self.q.put(None)
        try:
            self.p.stdin.close()
        except OSError:
            pass
        self.p.terminate()
        try:
            self.p.wait(5)
        except subprocess.TimeoutExpired:
            self.p.kill()
            self.p.wait()
        finally:
            self.verdict_socket.close()
            self.log.close()


def _die_with_parent():
    try:
        import ctypes
        ctypes.CDLL(None, use_errno=True).prctl(1, signal.SIGTERM)    # PR_SET_PDEATHSIG = 1
    except (OSError, AttributeError):
        pass


class Dte:
    """The DTE side of A.5.1 against one m110_lan, receive only."""

    def __init__(self, port):
        self.port = port
        self.sock = None
        self.ps = AppaParser()
        self.up = False
        self.t_sent = 0.0
        self.connects = 0

    def connect(self):
        s = socket.create_connection(("127.0.0.1", self.port), timeout=2)
        s.setblocking(False)
        self.sock, self.ps, self.up = s, AppaParser(), False
        self.send(appa_packet(T_CONNECT, bytes((APPA_VERSION,))))
        self.connects += 1

    def send(self, b):
        self.sock.sendall(b)
        self.t_sent = time.monotonic()

    def close(self):
        if self.sock:
            self.sock.close()
        self.sock, self.up = None, False

    def keepalive(self):
        if self.sock and time.monotonic() - self.t_sent >= 1.0:
            self.send(appa_packet(T_DATA))          # A.5.1.2.2

    def read(self):
        """Packets from the modem, the handshake answered here; yields (cmd, payload)."""
        try:
            b = self.sock.recv(65536)
        except BlockingIOError:
            return []
        if not b:
            raise ConnectionError("modem closed the data socket")
        self.ps.feed(b)
        out = []
        while True:
            pk = self.ps.take()
            if pk is None:
                return out
            ptype, p = pk
            if ptype == T_CONNECT:
                self.send(appa_packet(T_CONNECT_ACK, bytes((APPA_VERSION,))))
            elif ptype == T_CONNECT_ACK:
                pass
            elif ptype == T_ERROR:
                raise ConnectionError("ERROR from the modem")
            elif ptype == T_DATA and p:
                if p[0] == C_PROBE and len(p) == 1 and not self.up:
                    self.send(appa_packet(T_DATA, bytes((C_PROBE,))))
                    continue
                if p[0] == C_INIT_SETUP:
                    self.up = True
                out.append((p[0], p[1:]))


class Feed:
    """The burst messages to gale-rx's live socket, from a thread of their own."""

    def __init__(self, path, radio, event):
        self.path, self.radio, self.event = path, radio, event
        self.q = queue.Queue(maxsize=64)
        threading.Thread(target=self._run, daemon=True).start()

    def put(self, msg):
        try:
            self.q.put_nowait(msg)
        except queue.Full:
            self.event({"event": "feed", "burst": msg.get("burst"), "ok": False, "why": "the feed queue is full"})

    def _run(self):
        while True:
            msg = self.q.get()
            msg["radio"] = self.radio
            rec = {"event": "feed", "burst": msg.get("burst")}
            t0 = time.time()
            try:
                with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as s:
                    s.settimeout(5)
                    s.connect(self.path)
                    s.send(json.dumps(msg).encode())
                    ans = json.loads(s.recv(65536) or b"{}")
                rec.update(ok=bool(ans.get("ok")), why=ans.get("why"))
            except (OSError, ValueError) as e:
                rec.update(ok=False, why=f"gale-rx's live socket: {type(e).__name__}")
            rec["answer_s"] = round(time.time() - t0, 3)
            self.event(rec)


APPC_WAVEFORM = "110B-AppC"


class AppC:
    """Send timestamped PCM to the streaming decoder without blocking RTP."""

    def __init__(self, path, out, event):
        self.path, self.out, self.event = path, out, event
        self.audio = queue.Queue(maxsize=2000)
        self.results = queue.SimpleQueue()
        self.stopping = threading.Event()
        self.lock = threading.Lock()
        self.process = None
        self.worker = threading.Thread(target=self.decode, daemon=True)
        self.worker.start()

    def feed(self, ext, data):
        if not self.worker.is_alive():
            return
        try:
            self.audio.put_nowait((ext, data))
        except queue.Full:
            self.event({"event": "appc-drop", "why": "decoder queue full"})

    def read_reports(self, process, origin):
        try:
            for line in process.stdout:
                report = json.loads(line)
                if report.get("type") != "burst":
                    continue
                data = b""
                if report["clean"] and report["eom"] and report.get("payload_file"):
                    try:
                        with open(report["payload_file"], "rb") as f:
                            data = f.read()
                    finally:
                        os.unlink(report["payload_file"])
                self.results.put((origin, report, data))
        except (OSError, ValueError) as e:
            self.event({"event": "appc-error", "why": type(e).__name__})

    def decode(self):
        try:
            pending = None
            while not self.stopping.is_set():
                if pending is None:
                    try:
                        pending = self.audio.get(timeout=0.1)
                    except queue.Empty:
                        continue
                ext, data = pending
                with tempfile.TemporaryDirectory(prefix=".appc-", dir=self.out) as work:
                    with self.lock:
                        if self.stopping.is_set():
                            return
                        process = subprocess.Popen([self.path, "--stream-48k", "--out-dir", work],
                                                   stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                                   stderr=subprocess.DEVNULL)
                        self.process = process
                    reader = threading.Thread(target=self.read_reports, args=(process, ext), daemon=True)
                    reader.start()
                    try:
                        expected = ext
                        while ext == expected and not self.stopping.is_set():
                            process.stdin.write(data)
                            process.stdin.flush()
                            expected = ext + len(data) // 2
                            while not self.stopping.is_set():
                                try:
                                    ext, data = self.audio.get(timeout=0.1)
                                    break
                                except queue.Empty:
                                    if process.poll() is not None:
                                        raise BrokenPipeError
                        process.stdin.close()
                        if not self.stopping.is_set() and process.wait() != 0:
                            self.event({"event": "appc-error", "why": "stream decoder exited"})
                    finally:
                        with self.lock:
                            if process.poll() is None:
                                process.kill()
                            self.process = None
                        process.wait()
                        process.stdin.close()
                        reader.join()
                        process.stdout.close()
                # The discontinuous packet starts the next independent input stream.
                pending = ext, data
        except (OSError, ValueError) as e:
            if not self.stopping.is_set():
                self.event({"event": "appc-error", "why": type(e).__name__})

    def stop(self):
        with self.lock:
            self.stopping.set()
            if self.process is not None and self.process.poll() is None:
                self.process.kill()
        self.worker.join()


RING_S = 120.0              # audio kept for the content check: the longest burst it checks, preamble included
CHECK_LEAD_S = 2.0          # audio before the preamble's start in the check's cut (its decoder's noise level)
CHECK_TAIL_S = 1.0          # audio after NO CARRIER in the check's cut: the EOM, flush and padding are in
CHECK_WAIT_S = 5.0          # the longest the checker waits for that tail to arrive
CHECK_QUEUE = 4             # bursts waiting for the check; past this a burst gets "not checked" and why
CHECK_NICE = 10             # the check runs this much lower than the decoder, so the stream never waits on it
CHECK_RATE = 8000           # the check's copy is 8 kHz, as the recorder's is


class Ring:
    """The last RING_S of audio fed to the modem, S16_LE, by extended RTP timestamp. A jump in the
    timestamps (a new stream or a resync) starts it over. Written by the RTP loop, read by the checker."""

    def __init__(self, seconds=RING_S):
        self.n = int(seconds * RATE)
        self.buf = bytearray(2 * self.n)
        self.lo = self.hi = None
        self.lock = threading.Lock()

    def write(self, ext, b):
        k = len(b) // 2
        with self.lock:
            if self.hi != ext:
                self.lo = self.hi = ext
            i = ext % self.n
            first = min(k, self.n - i)
            self.buf[2 * i:2 * (i + first)] = b[:2 * first]
            if k > first:
                self.buf[0:2 * (k - first)] = b[2 * first:2 * k]
            self.hi = ext + k
            self.lo = max(self.lo, self.hi - self.n)

    def span(self):
        with self.lock:
            return self.lo, self.hi

    def read(self, e0, e1):
        """Samples [e0, e1) as S16_LE bytes, or None when they are not all kept."""
        with self.lock:
            if self.lo is None or e0 < self.lo or e1 > self.hi or e1 <= e0:
                return None
            i, k = e0 % self.n, e1 - e0
            first = min(k, self.n - i)
            return bytes(self.buf[2 * i:2 * (i + first)]) + bytes(self.buf[0:2 * (k - first)])


class Checker:
    """The content check of each delivered burst, as the burst ends: tools/content_check.py, the one the
    recorder and the RSP2's captures use, over the burst's own audio from the Ring, cut from CHECK_LEAD_S
    before its preamble to CHECK_TAIL_S after NO CARRIER and brought to CHECK_RATE. The check's tools
    (reencode_check.py, modem_tx_wav, m110a_rx) are read beside m110_lan. A thread of its own runs it, one
    burst at a time and CHECK_NICE lower, so the RTP loop and the feed never wait on it. The tools are read from
    --check-bin-dir, else beside m110_lan. Its record goes to
    gale-rx as a check message ({"check": record, "burst", "sha256"}); gale-rx writes the verdict to the RX
    event log. A burst it cannot check gets a record that says why ("verdict": "not checked")."""

    def __init__(self, ring, bin_dir, out_dir, send):
        self.ring, self.send = ring, send
        self.conf = {"bin-dir": bin_dir}
        self.work = os.path.join(out_dir, "check")
        self.q = queue.Queue(maxsize=CHECK_QUEUE)
        threading.Thread(target=self._run, daemon=True).start()

    def put(self, job):
        try:
            self.q.put_nowait(job)
        except queue.Full:
            self.send(job, {"verdict": "not checked", "why": f"{CHECK_QUEUE} bursts were waiting for the check"})

    def _run(self):
        while True:
            job = self.q.get()
            try:
                rec = self.check(job)
            except Exception as e:  # noqa: BLE001  (the thread lives on; the burst says why)
                rec = {"verdict": "not checked", "why": f"check failed: {type(e).__name__}"}
            self.send(job, rec)

    def check(self, job):
        end = job["e1"] + int(CHECK_TAIL_S * RATE)
        t_end = time.monotonic() + CHECK_WAIT_S
        while self.ring.span()[1] is not None and self.ring.span()[1] < end and time.monotonic() < t_end:
            time.sleep(0.05)
        lo, hi = self.ring.span()
        end = min(end, hi if hi is not None else end)
        pcm = self.ring.read(job["e0"], end)
        if pcm is None:
            why = ("the burst is longer than the audio kept" if lo is not None and job["e0"] < lo
                   else "the burst's audio is not kept (the stream started over)")
            return {"verdict": "not checked", "why": why}
        try:
            import numpy as np
            from scipy.signal import resample_poly
            here = os.path.dirname(os.path.abspath(__file__))
            if here not in sys.path:
                sys.path.insert(0, here)
            import content_check
        except ImportError as e:
            return {"verdict": "not checked", "why": f"the check cannot run here ({e.name} is missing)"}
        os.makedirs(self.work, mode=0o700, exist_ok=True)  # the check's cut and its files: live-110a's own
        x = resample_poly(np.frombuffer(pcm, dtype="<i2").astype(float), CHECK_RATE, RATE)
        x = np.clip(np.round(x), -32768, 32767).astype(np.int16)
        rec = {"start_s": None, "mode": job["mode"], "offset_hz": 0.0}
        return content_check.content_check(self.conf, x, rec, job["data"], 0.0, len(x) / CHECK_RATE,
                                           sr=CHECK_RATE, nice=CHECK_NICE, work_dir=self.work)


def mode_of(rate, bf):
    """The 110A mode name and interleave from Carrier Detect's Rx rate and blocking factor (110D
    Appendix A, A.5.1.1.8). m110_lan's blocking factor is the rate times the interleaver span
    (docs/110d-appa-lan.md, "Blocking factor"): 0.6 s is short (S), 4.8 s long (L). (mode, "S"|"L"),
    or (None, None) for any other span. gale-rx's heard_entry reads the same rule from rate and bf."""
    if not rate or not bf:
        return None, None
    span = bf / rate
    il = "S" if abs(span - 0.6) < 0.01 else "L" if abs(span - 4.8) < 0.01 else None
    return (f"{rate}{il}", il) if il else (None, None)


class Burst:
    def __init__(self, n, rate, bf, wall, sample):
        self.n, self.rate, self.bf = n, rate, bf
        self.t_carrier, self.s_carrier = wall, sample
        self.data = bytearray()
        self.chunks = 0
        self.t_first = self.s_first = self.t_last = self.s_last = None
        self.last_flag = False
        self.last_packet_id = None
        self.e_carrier = None       # the extended RTP timestamp just past the newest sample fed at CARRIER DETECTED


def main():
    ap = argparse.ArgumentParser(prog="live-110a")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--modem", required=True, help="m110_lan binary")
    r.add_argument("--no-110d", action="store_true", help="Appendix D has its own live-110d unit")
    r.add_argument("--out-dir", required=True)
    r.add_argument("--appc-rx", default=os.environ.get(
        "GALE_APPC_RX", os.path.expanduser("~/.local/lib/greybeard-ale/rx-sched/bin/appc_rx")),
        help="Appendix C decoder binary")
    r.add_argument("--group", default="239.192.85.7")
    r.add_argument("--port", type=int, default=5004, help="RTP port; RTCP on port + 1")
    r.add_argument("--iface", default="", help="interface to join the group on")
    r.add_argument("--modem-port", type=int, default=3300, help="m110_lan TCP data port (+1 rci, +2 udp)")
    r.add_argument("--run-s", type=float, default=0.0, help="stop after this long (0: run on)")
    r.add_argument("--status", default="", help="status file (default OUT_DIR/status.json)")
    r.add_argument("--feed", default="", help="gale-rx's live socket (live-socket); empty: no feed")
    r.add_argument("--radio", default="", help="the radio table's name for this stream's radio (with --feed)")
    r.add_argument("--check-bin-dir", default="",
                   help="where the content check's tools are (reencode_check.py, modem_tx_wav, m110a_rx); "
                        "default: beside --modem")
    c = sub.add_parser("cat", help="the stream as raw S16_LE 48 kHz mono on stdout: gale-rx's capture child")
    c.add_argument("--group", required=True)
    c.add_argument("--port", type=int, required=True, help="RTP port; RTCP on port + 1")
    c.add_argument("--iface", default="", help="interface to join the group on")
    c.add_argument("--silence-s", type=float, default=CAT_SILENCE_S,
                   help="exit 3 after this long with no packet (the capture has ended)")
    c.add_argument("--lag-file", default="", help="a JSON file rewritten every second: the receive path's lag (Lag)")
    c.add_argument("--copy-fd", type=int, help="write the same PCM to this inherited decoder pipe")
    c.add_argument("--sample-clock-file", default="",
                   help="publish the RTCP clock for the continuous PCM written by this process")
    a = ap.parse_args()
    if a.cmd == "cat":
        return cat(a)
    if a.feed and not a.radio:
        ap.error("--feed needs --radio")
    return run(a)


def overrun_line(frames, source_frame):
    """Report the exact position of synthetic silence in this child’s stdout."""
    return (f"rtp overrun: {frames * 1000 / RATE:.1f} ms lost, filled with silence "
            f"at source frame {source_frame}, {frames} frames\n").encode()

def write_pcm(outputs, block):
    for output in outputs:
        output.write(block)


def cat(a):
    """gale-rx's capture child on a stream (audio-source = rtp:GROUP:PORT): the audio in timestamp
    order on stdout, as arecord writes it, raw S16_LE 48 kHz mono. A gap (a lost packet, a sender
    overrun's timestamp jump, a new stream from a restarted sender) is filled with silence of its
    length and reported on stderr (overrun_line). No packet for --silence-s: exit 3, so gale-rx
    sees the capture end, logs it and retries. With --lag-file, the receive path's lag to here (Lag)."""
    outputs = [sys.stdout.buffer]
    if getattr(a, "copy_fd", None) is not None:
        outputs.append(os.fdopen(a.copy_fd, "wb"))
    err = sys.stderr.buffer
    clock_path = a.sample_clock_file
    if clock_path:
        try:
            os.unlink(clock_path)
        except FileNotFoundError:
            pass
        except OSError as e:
            err.write(f"live-110a cat: cannot clear sample clock: {e.strerror}\n".encode())
            return 2
    output_samples = 0
    clock_report = None
    try:
        rtp, rtcp = open_rtp(a.group, a.port, a.iface)
    except OSError as e:
        err.write(f"live-110a cat: cannot join {a.group}:{a.port}: {e.strerror or e}\n".encode())
        return 2
    st = Stream()
    lag = Lag(a.lag_file) if a.lag_file else None
    last_packet = time.monotonic()
    last_out = None            # monotonic time the newest audio was written
    streams = (0, 0)
    stop = []
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stop.append(1))
    while not stop:
        r, _, _ = select.select([rtp, rtcp], [], [], 0.05)
        now = time.monotonic()
        for sk in r:
            while True:
                try:
                    pkt = sk.recv(2048)
                except BlockingIOError:
                    break
                if sk is rtp:
                    st.on_rtp(pkt)
                    last_packet = now
                else:
                    st.on_rtcp(pkt)
        if (st.c["new_streams"], st.c["resyncs"]) != streams and last_out is not None:
            if clock_path:
                # A new PCM consumer must start at zero with the replacement feed.
                err.write(b"live-110a cat: sample clock discontinuity\n")
                return 3
            # A new stream starts its own timeline: the time since the old one's last audio is lost.
            gap = int(max(0.0, now - last_out - 0.01) * RATE)
            if gap:
                err.write(overrun_line(gap, output_samples))
                err.flush()
                write_pcm(outputs, b"\0\0" * gap)
                output_samples += gap
        streams = (st.c["new_streams"], st.c["resyncs"])
        gap_starts = set()
        chunks = st.take(gap_starts)
        if chunks and lag is not None:
            ext, b = chunks[-1]
            lag.add(time.time(), st.utc(ext + len(b) // 2))  # before the write: ale-link reads it no sooner
        if clock_path and chunks and st.sr is not None and st.sr != clock_report:
            first_ts = chunks[0][0]
            record = {"sample_end": output_samples, "utc_end": st.utc(first_ts),
                      "rate": RATE, "pid": os.getpid()}
            try:
                tmp = clock_path + ".tmp"
                with open(tmp, "w") as f:
                    json.dump(record, f)
                os.replace(tmp, clock_path)
            except OSError as e:
                err.write(f"live-110a cat: cannot publish sample clock: {e.strerror}\n".encode())
                return 2
            clock_report = st.sr
        for ext, b in chunks:
            if ext in gap_starts:
                err.write(overrun_line(len(b) // 2, output_samples))
                err.flush()
            write_pcm(outputs, b)
            output_samples += len(b) // 2
        if lag is not None:
            lag.write(time.time(), st.cname)
        if chunks:
            last_out = now
            for output in outputs:
                output.flush()
        if now - last_packet > a.silence_s:
            err.write(f"live-110a cat: no packet for {a.silence_s:g} s: the capture has ended\n".encode())
            err.flush()
            return 3
    return 0


def open_rtp(group, port, iface):
    socks = []
    mc = socket.inet_aton(group)[0] & 0xF0 == 0xE0
    for p in (port, port + 1):
        sk = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        # draws-rtp recv sets SO_REUSEADDR too, so both sockets get every datagram of the group.
        sk.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sk.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, RCVBUF)
        sk.setsockopt(socket.SOL_SOCKET, SO_TIMESTAMPNS, 1)
        sk.bind((group if mc else "", p))
        if mc:
            idx = socket.if_nametoindex(iface) if iface else 0
            sk.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP,
                          struct.pack("=4s4si", socket.inet_aton(group), b"\0" * 4, idx))
        sk.setblocking(False)
        socks.append(sk)
    return socks


def run(a):
    out = a.out_dir
    os.makedirs(out, mode=0o700, exist_ok=True)
    status_path = a.status or os.path.join(out, "status.json")
    ev = open(os.path.join(out, "events.jsonl"), "a", buffering=1)
    ev_lock = threading.Lock()

    def event(rec):
        rec["wall"] = round(time.time(), 3)
        with ev_lock:
            ev.write(json.dumps(rec, sort_keys=True) + "\n")

    feed = Feed(a.feed, a.radio, event) if a.feed else None
    metadata = Feed(a.feed, a.radio, lambda rec: None) if a.feed else None
    ring = Ring()
    appc_path = getattr(a, "appc_rx", "")
    appc = AppC(appc_path, out, event) if os.access(appc_path, os.X_OK) else None
    if appc_path and appc is None:
        event({"event": "appc-unavailable", "path": appc_path})
    checker = None
    if feed is not None:
        def sent_check(job, rec):
            event({"event": "check", "burst": job["burst"], "verdict": rec.get("verdict"), "why": rec.get("why")})
            feed.put({"check": rec, "burst": job["burst"], "sha256": job["sha256"]})
        checker = Checker(ring, a.check_bin_dir or os.path.dirname(os.path.abspath(a.modem)), out, sent_check)

    rtp, rtcp = open_rtp(a.group, a.port, a.iface)
    rcvbuf = rtp.getsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF)
    modem = Modem(a.modem, a.modem_port, out, not getattr(a, "no_110d", False), a.feed, a.radio)
    dte = Dte(a.modem_port)
    st = Stream()
    fed_ext = None                                  # extended ts just past the newest sample fed
    fed_frames = 0
    t0 = time.monotonic()
    cpu0_self, cpu0_modem = cpu_s(os.getpid()), None
    event({"event": "start", "group": a.group, "port": a.port, "iface": a.iface or None,
           "rcvbuf_bytes": rcvbuf, "modem": modem.argv[0], "modem_pid": modem.p.pid})
    burst, nburst = None, 0
    t_status = 0.0
    t_try = 0.0

    def fed_utc():
        return None if fed_ext is None else st.utc(fed_ext)

    def status(final=False):
        nonlocal cpu0_modem
        cm = cpu_s(modem.p.pid)
        if cpu0_modem is None:
            cpu0_modem = cm
        el = time.monotonic() - t0
        c = st.c
        expected = c["expected_prev"] + st.expected()
        rec = {"utc": round(time.time(), 3), "elapsed_s": round(el, 1), "ssrc": st.ssrc,
               "expected": expected, "received": c["received"],
               "lost": max(0, expected - c["received"]), "late": c["late"],
               "duplicates": c["duplicates"], "reordered": c["reordered"],
               "malformed": c["malformed"], "new_streams": c["new_streams"], "resyncs": c["resyncs"],
               "gaps": c["gaps"], "zero_frames": c["zero_frames"], "fed_frames": fed_frames,
               "fed_s": round(fed_frames / RATE, 2), "sender_reports": c["sender_reports"],
               "modem_queue_drops": modem.dropped_blocks, "modem_alive": modem.p.poll() is None,
               "dte_up": dte.up, "dte_connects": dte.connects, "appa_crc_drops": dte.ps.drops,
               "bursts": nburst, "rcvbuf_bytes": rcvbuf,
               "cpu_self_s": round((cpu_s(os.getpid()) or 0) - (cpu0_self or 0), 2),
               "cpu_modem_s": None if cm is None else round(cm - (cpu0_modem or 0), 2)}
        if el > 0:
            rec["cpu_self_pct"] = round(100 * rec["cpu_self_s"] / el, 2)
            if rec["cpu_modem_s"] is not None:
                rec["cpu_modem_pct"] = round(100 * rec["cpu_modem_s"] / el, 2)
        tmp = status_path + ".tmp"
        with open(tmp, "w") as f:
            json.dump(rec, f, sort_keys=True)
        os.replace(tmp, status_path)
        if final:
            event(dict(rec, event="stop"))

    def on_modem(cmd, p, wall):
        nonlocal burst, nburst
        sample = fed_utc()
        if cmd == C_CARRIER and len(p) >= 9:
            state, rate, bf = p[0], struct.unpack_from("!I", p, 1)[0], struct.unpack_from("!I", p, 5)[0]
            if state == 1:
                nburst += 1
                burst = Burst(nburst, rate, bf, wall, sample)
                burst.e_carrier = fed_ext
                event({"event": "carrier", "burst": nburst, "rate": rate, "bf": bf,
                       "sample_utc": sample})
                if feed is not None:
                    feed.put({"carrier": True, "burst": nburst, "carrier_sample_utc": sample})
            elif burst is not None:
                finish_burst(burst, wall, sample)
                if feed is not None:
                    feed.put({"carrier": False, "burst": burst.n, "failed": not burst.data, "rate": burst.rate,
                              "waveform": "110A", "mode": mode_of(burst.rate, burst.bf)[0],
                              "carrier_sample_utc": burst.s_carrier, "no_carrier_sample_utc": sample})
                burst = None
        elif cmd == C_DATA_TRANSFER and len(p) >= 13 and burst is not None:
            order, data = p[0], p[13:]
            if burst.t_first is None:
                burst.t_first, burst.s_first = wall, sample
            burst.data += data
            burst.last_packet_id = p[1:13]
            burst.chunks += 1
            burst.t_last, burst.s_last = wall, sample
            if order in (ORDER_FIRST_AND_LAST, ORDER_LAST):
                burst.last_flag = True

    def finish_burst(b, wall, sample, appc_report=None):
        if appc_report is not None:
            waveform = APPC_WAVEFORM
            mode, il = "C" + appc_report["mode"], appc_report["interleaver"]
            snr = appc_report["block_snr_db"]
            quality = min(snr) if snr else None
            verdict = ("accepted" if b.last_flag and appc_report["clean"] else
                       "quality-rejected" if b.last_flag else "decode-failed")
        else:
            verdict, quality, preamble_mode, start = modem.result(b.last_packet_id)
            waveform = "110D" if start is not None else "110A"
            mode, il = mode_of(b.rate, b.bf)
            if waveform == "110D":
                mode, il = preamble_mode, preamble_mode[-1]
            elif mode in ("600S", "1200S") and preamble_mode == mode[:-1] + "H":
                mode = preamble_mode
            if start is not None and fed_ext is not None:
                b.s_carrier = st.utc(fed_ext - fed_frames + start)
        path = None
        if b.data:
            path = os.path.join(out, f"burst-{b.n}.bin")
            fd = os.open(path + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "wb") as f:
                f.write(b.data)
            os.replace(path + ".tmp", path)
        complete = b.last_flag
        appd_metadata = {}
        if waveform == "110D":
            complete = b.last_flag and verdict == "accepted"
            appd_metadata["eom"] = complete
        event({"event": "burst", "burst": b.n, "waveform": waveform, "mode": mode, "rate": b.rate, "bf": b.bf, "bytes": len(b.data),
               "chunks": b.chunks, "last_flag": b.last_flag, "modem_verdict": verdict, "quality_db": quality,
               "sha256": hashlib.sha256(b.data).hexdigest() if b.data else None,
               "zczc_nnnn": b"ZCZC" in b.data and b"NNNN" in b.data,
               "carrier_wall": round(b.t_carrier, 3), "carrier_sample_utc": b.s_carrier,
               "first_data_wall": b.t_first and round(b.t_first, 3), "first_data_sample_utc": b.s_first,
               "last_data_wall": b.t_last and round(b.t_last, 3), "last_data_sample_utc": b.s_last,
               "no_carrier_wall": round(wall, 3), "no_carrier_sample_utc": sample,
               "file": os.path.basename(path) if path else None, **appd_metadata})
        if metadata is not None and appc_report is not None and not b.data:
            metadata.put(dict(metadata_only=True, waveform=waveform, mode=mode,
                              snr_db=sum(snr) / len(snr) if snr else None,
                              carrier_sample_utc=b.s_carrier, no_carrier_sample_utc=sample))
        if feed is not None and b.data:
            feed.put({"burst": b.n, "waveform": waveform, "complete": complete, "rate": b.rate, "bf": b.bf, "mode": mode, "interleave": il,
                      "quality_db": quality, "modem_verdict": verdict,
                      "snr_db": sum(snr) / len(snr) if appc_report and snr else None,
                      "data_b64": base64.b64encode(b.data).decode(),
                      "carrier_sample_utc": b.s_carrier, "last_data_sample_utc": b.s_last,
                      "no_carrier_sample_utc": sample, "no_carrier_wall": round(wall, 3)})
            if waveform == "110A":
                check_burst(b, mode)

    def check_burst(b, mode):
        """The burst's content check (Checker), after its feed message: gale-rx has the burst first."""
        job = {"burst": b.n, "sha256": hashlib.sha256(b.data).hexdigest(), "data": bytes(b.data), "mode": mode}
        why = ("the burst has no end of message: its bytes are a prefix" if not b.last_flag else
               "no 110A mode from the carrier detect" if mode is None else
               "no sample time for the burst's audio" if b.e_carrier is None or fed_ext is None else None)
        if why:
            checker.send(job, {"verdict": "not checked", "why": why})
            return
        job["e0"] = b.e_carrier - int((b.bf / b.rate + CHECK_LEAD_S) * RATE)
        job["e1"] = fed_ext
        checker.put(job)

    stop = []
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stop.append(1))
    try:
        while not stop:
            now = time.monotonic()
            if a.run_s and now - t0 >= a.run_s:
                break
            if modem.p.poll() is not None:
                event({"event": "modem-exit", "rc": modem.p.returncode})
                return 1
            if dte.sock is None and now - t_try >= 1.0:
                t_try = now
                try:
                    dte.connect()
                except OSError:
                    dte.close()
            rs = [rtp, rtcp] + ([dte.sock] if dte.sock else [])
            r, _, _ = select.select(rs, [], [], 0.05)
            for sk in r:
                if sk is dte.sock:
                    try:
                        for cmd, p in dte.read():
                            on_modem(cmd, p, time.time())
                    except (ConnectionError, OSError) as e:
                        event({"event": "dte-down", "why": str(e)})
                        dte.close()
                        burst = None
                    continue
                while True:
                    try:
                        pkt = sk.recv(2048)
                    except BlockingIOError:
                        break
                    if sk is rtp:
                        st.on_rtp(pkt)
                    else:
                        st.on_rtcp(pkt)
            for ext, b in st.take():
                modem.feed(b)
                ring.write(ext, b)
                if appc is not None:
                    appc.feed(ext, b)
                fed_ext = ext + len(b) // 2
                fed_frames += len(b) // 2
            if appc is not None:
                while not appc.results.empty():
                    origin, report, data = appc.results.get_nowait()
                    wall = time.time()
                    first = st.utc(origin + report["start_sample"])
                    end = st.utc(origin + round(report["end_s"] * RATE))
                    nburst += 1
                    cb = Burst(nburst, report["bps"], None, wall, first)
                    cb.data, cb.last_flag = data, report["eom"]
                    if data:
                        cb.chunks, cb.t_first, cb.t_last = 1, wall, wall
                        cb.s_first, cb.s_last = first, end
                    finish_burst(cb, wall, end, report)
            if dte.sock:
                try:
                    dte.keepalive()
                except OSError as e:
                    event({"event": "dte-down", "why": str(e)})
                    dte.close()
            if now - t_status >= STATUS_S:
                t_status = now
                status()
    except KeyboardInterrupt:
        pass
    finally:
        status(final=True)
        if appc is not None:
            appc.stop()
        modem.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
