#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Two s5066-node instances on one host, driven by STANAG 5066 SIS test clients.

  cmake --build build --target s5066-node s5066-channel
  python3 -I tests/test_s5066_node.py

Node A (address 0x101) and node B (0x102) run from build/s5066-node (or $S5066_NODE),
each with its own SIS port on 127.0.0.1, joined by build/s5066-channel (or
$S5066_CHANNEL) running fast and clean (1 Mbps, no delay, no loss): this test is about
the SIS, and tests/test_s5066_arq.py about the channel at HF rates. Node A also has a
peer 0x103 that no node answers for. The test clients speak SIS over TCP with a codec of
their own, written from the same cited layouts as src/s5066_sis.h (docs/s5066-node.md),
not from the C++.

Every byte each client sends and receives is recorded. The last test writes them as a
pcap (IPv4 and TCP headers made up around the recorded bytes, with the real ports) and,
when tshark is found ($TSHARK, else PATH), has Wireshark's s5066sis dissector decode it.
It requires every S_ primitive exchanged to be decoded, with the expected field values and
no malformed packets. Without tshark that test is skipped, and the skip says so.

Addresses are made-up test values. Scratch files go under $TMPDIR, else <repo>/.tmp.
"""
import os
import random
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
NODE = os.environ.get("S5066_NODE") or os.path.join(REPO, "build", "s5066-node")
CHANNEL = os.environ.get("S5066_CHANNEL") or os.path.join(REPO, "build", "s5066-channel")

ADDR_A, ADDR_B, ADDR_DEAD = 0x101, 0x102, 0x103
MTU = 2048

# Primitive types: Wireshark packet-s5066sis.c:94-123.
BIND_REQUEST, UNBIND_REQUEST, BIND_ACCEPTED, BIND_REJECTED = 1, 2, 3, 4
UNIDATA_REQUEST, UNIDATA_INDICATION, UNIDATA_CONFIRM, UNIDATA_REJECTED = 20, 21, 22, 23
NAMES = {1: "S_BIND_REQUEST", 2: "S_UNBIND_REQUEST", 3: "S_BIND_ACCEPTED",
         4: "S_BIND_REJECTED", 20: "S_UNIDATA_REQUEST", 21: "S_UNIDATA_INDICATION",
         22: "S_UNIDATA_REQUEST_CONFIRM", 23: "S_UNIDATA_REQUEST_REJECTED"}
ARQ, NON_ARQ = 1, 2


# ---------------------------------------------------------------- SIS codec (test side)

def frame(body):
    """0x90 0xEB, version 0, size of what follows, body (packet-s5066sis.c:85-91)."""
    return b"\x90\xEB\x00" + struct.pack(">H", len(body)) + body


def service_byte(tx, confirm=0, order=0, ext=0):
    """tx 0xF0, confirmation 0x0C, order 0x02, extended 0x01 (packet-s5066sis.c:1075-1086)."""
    return (tx << 4) | (confirm << 2) | (order << 1) | ext


def bind_request(sap, rank=0, tx=ARQ, confirm=1, retx=0):
    return frame(bytes([BIND_REQUEST, sap << 4 | rank, service_byte(tx, confirm), retx << 4]))


def unbind_request():
    return frame(bytes([UNBIND_REQUEST]))


def unidata_request(dest_sap, addr, updu, tx=ARQ, prio=0, confirm=1, retx=0, ttl=0):
    """Type 20: 12-bit service type and 20-bit TTL share four bytes (packet-s5066sis.c:725-738,
    1251-1262; sis5066.h:547-578)."""
    return frame(bytes([UNIDATA_REQUEST, prio << 4 | dest_sap]) + struct.pack(">I", addr)
                 + bytes([service_byte(tx, confirm), retx << 4 | (ttl >> 16) & 0x0F])
                 + struct.pack(">HH", ttl & 0xFFFF, len(updu)) + updu)


def parse(body):
    t = body[0]
    if t == BIND_ACCEPTED:
        return {"type": t, "sap": body[1] >> 4, "mtu": struct.unpack(">H", body[2:4])[0]}
    if t == BIND_REJECTED:
        return {"type": t, "reason": body[1]}
    if t == UNIDATA_INDICATION:
        size = struct.unpack(">H", body[11:13])[0]
        assert size == len(body) - 13, "indication size field"
        return {"type": t, "prio": body[1] >> 4, "dest_sap": body[1] & 0x0F,
                "dest": struct.unpack(">I", body[2:6])[0], "tx": body[6] >> 4,
                "src_sap": body[6] & 0x0F, "src": struct.unpack(">I", body[7:11])[0],
                "updu": body[13:]}
    if t in (UNIDATA_CONFIRM, UNIDATA_REJECTED):
        size = struct.unpack(">H", body[6:8])[0]
        assert size == len(body) - 8, "confirm/reject size field"
        return {"type": t, "reason": body[1] >> 4, "dest_sap": body[1] & 0x0F,
                "dest": struct.unpack(">I", body[2:6])[0], "data": body[8:]}
    return {"type": t, "raw": body}


# ---------------------------------------------------------------- client with a transcript

TRANSCRIPTS = []  # (client port, server port, [(t, "c2s"|"s2c", bytes)])
EXPECTED = []     # every primitive type the clients sent or received, in order per stream
# Sent one byte per TCP segment. Wireshark's dissector skips a segment shorter than 5 bytes
# or not starting 0x90 0xEB 0x00 (packet-s5066sis.c:959-968), so it never reassembles
# these; the node does (test_a), and the conformance test expects them missing.
BYTEWISE = []


class Client:
    def __init__(self, port):
        self.sock = socket.create_connection(("127.0.0.1", port), timeout=5)
        self.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.events = []
        TRANSCRIPTS.append((self.sock.getsockname()[1], port, self.events))
        self.buf = b""

    def send(self, data, bytewise=False):
        EXPECTED.append(data[5])
        if bytewise:
            BYTEWISE.append(data[5])
            for i in range(len(data)):
                self.sock.sendall(data[i:i + 1])
                self.events.append((time.time(), "c2s", data[i:i + 1]))
                time.sleep(0.001)
        else:
            self.sock.sendall(data)
            self.events.append((time.time(), "c2s", data))

    def recv(self, timeout=3.0):
        """Next primitive as a dict, or None when none arrives within timeout."""
        end = time.time() + timeout
        while True:
            if len(self.buf) >= 5:
                assert self.buf[:3] == b"\x90\xEB\x00", self.buf[:8].hex()
                n = struct.unpack(">H", self.buf[3:5])[0]
                if len(self.buf) >= 5 + n:
                    body, self.buf = self.buf[5:5 + n], self.buf[5 + n:]
                    EXPECTED.append(body[0])
                    return parse(body)
            left = end - time.time()
            if left <= 0:
                return None
            self.sock.settimeout(left)
            try:
                chunk = self.sock.recv(65536)
            except socket.timeout:
                return None
            if not chunk:
                return None
            self.events.append((time.time(), "s2c", chunk))
            self.buf += chunk

    def close(self):
        self.sock.close()


# ---------------------------------------------------------------- nodes

def free_ports(n, kind):
    socks = [socket.socket(socket.AF_INET, kind) for _ in range(n)]
    for s in socks:
        s.bind(("127.0.0.1", 0))
    ports = [s.getsockname()[1] for s in socks]
    for s in socks:
        s.close()
    return ports


# SAPs 2, 6 and 7 are avoided: for them Wireshark's dissector reads a 6-byte RCOP/UDOP
# client transport header inside the U_PDU, and after the echoed data of a confirm or reject
# (packet-s5066sis.c:501-524, 735, 793, 810, 828), so arbitrary test payloads there show as
# malformed. docs/s5066-node.md, open questions.
class NodeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for prog, target in ((NODE, "s5066-node"), (CHANNEL, "s5066-channel")):
            if not os.path.exists(prog):
                raise unittest.SkipTest(f"{prog} not built (cmake --build build --target {target})")
        base = os.environ.get("TMPDIR") or os.path.join(REPO, ".tmp")
        os.makedirs(base, exist_ok=True)
        cls.dir = tempfile.mkdtemp(prefix="s5066-node-test.", dir=base)
        cls.sis_a, cls.sis_b, chan_a, chan_b = free_ports(4, socket.SOCK_STREAM)
        cls.procs, cls.logs = {}, {}
        cls.logs["channel"] = open(os.path.join(cls.dir, "channel.log"), "w+")
        cls.procs["channel"] = subprocess.Popen(
            [CHANNEL, "--a", f"127.0.0.1:{chan_a}", "--b", f"127.0.0.1:{chan_b}",
             "--rate", "1000000"], stdout=cls.logs["channel"], stderr=subprocess.STDOUT)
        cfg = {
            "a": (ADDR_A, cls.sis_a, chan_a, [ADDR_B, ADDR_DEAD]),
            "b": (ADDR_B, cls.sis_b, chan_b, [ADDR_A]),
        }
        for name, (addr, sis, chan, peers) in cfg.items():
            path = os.path.join(cls.dir, f"node-{name}.conf")
            with open(path, "w") as f:
                # A dead peer is given up after link_timeout_ms of answer waits.
                f.write(f"# test node {name}\naddress = {addr:#x}\nlisten = 127.0.0.1:{sis}\n"
                        f"mtu = {MTU}\nchannel = 127.0.0.1:{chan}\ndata_rate = 1000000\n"
                        f"ack_wait_ms = 300\nlink_timeout_ms = 500\n")
                for paddr in peers:
                    f.write(f"peer = {paddr:#x}\n")
            cls.logs[name] = open(os.path.join(cls.dir, f"node-{name}.log"), "w+")
            cls.procs[name] = subprocess.Popen([NODE, "--config", path, "-v"],
                                               stdout=cls.logs[name], stderr=subprocess.STDOUT)
        for port in (cls.sis_a, cls.sis_b):
            for _ in range(100):
                try:
                    socket.create_connection(("127.0.0.1", port), timeout=1).close()
                    break
                except OSError:
                    time.sleep(0.05)
            else:
                raise RuntimeError(f"node on port {port} never listened")

    @classmethod
    def tearDownClass(cls):
        codes = {}
        for name, p in cls.procs.items():
            p.terminate()
            codes[name] = p.wait(timeout=5)
        for name, log in cls.logs.items():
            log.seek(0)
            if os.environ.get("S5066_TEST_LOGS"):
                sys.stderr.write(f"--- node {name}\n{log.read()}")
            log.close()
        for name, code in codes.items():
            if code != 0:
                raise AssertionError(f"node {name} exited {code} on SIGTERM")

    def bound(self, port, sap, tx=ARQ):
        c = Client(port)
        c.send(bind_request(sap, tx=tx))
        r = c.recv()
        self.assertEqual(r, {"type": BIND_ACCEPTED, "sap": sap, "mtu": MTU})
        return c

    def assertNothing(self, client, wait=0.3):
        self.assertIsNone(client.recv(timeout=wait))

    # ---- the exchange the brief names

    def test_a_bind_send_confirm_indicate(self):
        a1 = self.bound(self.sis_a, 3)
        b1 = self.bound(self.sis_b, 3)

        # Second bind on the same SAP: S_BIND_REJECTED, reason 3 "Sap ID already allocated".
        b2 = Client(self.sis_b)
        b2.send(bind_request(3))
        self.assertEqual(b2.recv(), {"type": BIND_REJECTED, "reason": 3})

        # ARQ U_PDU from node A SAP 3 to node B SAP 3: confirm to A, indication at B.
        updu = bytes(random.Random(5066).randrange(256) for _ in range(300))
        a1.send(unidata_request(3, ADDR_B, updu, prio=2, ttl=0xABCDE))
        ind = b1.recv()
        self.assertEqual(ind, {"type": UNIDATA_INDICATION, "prio": 2, "dest_sap": 3,
                               "dest": ADDR_B, "tx": ARQ, "src_sap": 3, "src": ADDR_A,
                               "updu": updu})
        self.assertEqual(a1.recv(), {"type": UNIDATA_CONFIRM, "reason": 0, "dest_sap": 3,
                                     "dest": ADDR_B, "data": updu})
        self.assertNothing(b2)

        # One byte over the MTU: rejected, reason 4, nothing delivered.
        big = bytes(MTU + 1)
        a1.send(unidata_request(3, ADDR_B, big))
        self.assertEqual(a1.recv(), {"type": UNIDATA_REJECTED, "reason": 4, "dest_sap": 3,
                                     "dest": ADDR_B, "data": big})
        self.assertNothing(b1)

        # Exactly the MTU: delivered and confirmed.
        full = bytes(range(256)) * (MTU // 256)
        a1.send(unidata_request(3, ADDR_B, full))
        self.assertEqual(b1.recv()["updu"], full)
        self.assertEqual(a1.recv()["type"], UNIDATA_CONFIRM)

        # The same request sent one byte per TCP segment.
        a1.send(unidata_request(3, ADDR_B, b"bytewise"), bytewise=True)
        self.assertEqual(b1.recv()["updu"], b"bytewise")
        self.assertEqual(a1.recv()["type"], UNIDATA_CONFIRM)

        # B1 unbinds; B2 can now take SAP 3 and receives the next U_PDU.
        b1.send(unbind_request())
        time.sleep(0.2)
        b2.send(bind_request(3))
        self.assertEqual(b2.recv(), {"type": BIND_ACCEPTED, "sap": 3, "mtu": MTU})
        a1.send(unidata_request(3, ADDR_B, b"to b2"))
        self.assertEqual(b2.recv()["updu"], b"to b2")
        self.assertEqual(a1.recv()["type"], UNIDATA_CONFIRM)
        self.assertNothing(b1)
        for c in (a1, b1, b2):
            c.close()

    def test_b_rejections(self):
        a = self.bound(self.sis_a, 5)
        # Destination SAP not bound at node B: reason 2.
        a.send(unidata_request(9, ADDR_B, b"nobody"))
        r = a.recv()
        self.assertEqual((r["type"], r["reason"], r["dest_sap"]), (UNIDATA_REJECTED, 2, 9))
        # No route to the address: reason 3, at once.
        a.send(unidata_request(5, 0x1FF, b"nowhere"))
        r = a.recv()
        self.assertEqual((r["type"], r["reason"], r["dest"]), (UNIDATA_REJECTED, 3, 0x1FF))
        # A peer no node answers for: reason 3 once link_timeout_ms of answer waits pass.
        t0 = time.time()
        a.send(unidata_request(5, ADDR_DEAD, b"silent"))
        r = a.recv()
        self.assertEqual((r["type"], r["reason"]), (UNIDATA_REJECTED, 3))
        self.assertGreater(time.time() - t0, 0.4)
        a.close()

        # Tx mode 0 in both bind and request: reason 5 "Transmission Mode not specified".
        z = self.bound(self.sis_a, 13, tx=0)
        z.send(unidata_request(13, ADDR_B, b"mode?", tx=0))
        r = z.recv()
        self.assertEqual((r["type"], r["reason"]), (UNIDATA_REJECTED, 5))
        z.close()

        # Unbound client: rejected, reason 0.
        u = Client(self.sis_a)
        u.send(unidata_request(3, ADDR_B, b"unbound"))
        r = u.recv()
        self.assertEqual((r["type"], r["reason"]), (UNIDATA_REJECTED, 0))
        u.close()

    def test_c_modes_and_local_delivery(self):
        a = self.bound(self.sis_a, 14)
        b = self.bound(self.sis_b, 14, tx=NON_ARQ)
        # Request tx mode 0 takes the bind's mode (ARQ for a).
        a.send(unidata_request(14, ADDR_B, b"bind mode", tx=0))
        ind = b.recv()
        self.assertEqual((ind["tx"], ind["updu"]), (ARQ, b"bind mode"))
        self.assertEqual(a.recv()["type"], UNIDATA_CONFIRM)
        # Non-ARQ: delivered with tx mode 2, and no confirm.
        b.send(unidata_request(14, ADDR_A, b"broadcast-ish", tx=NON_ARQ))
        ind = a.recv()
        self.assertEqual((ind["tx"], ind["src"], ind["updu"]), (NON_ARQ, ADDR_B, b"broadcast-ish"))
        self.assertNothing(b)
        # To the node's own address: delivered locally.
        c = self.bound(self.sis_a, 8)
        a.send(unidata_request(8, ADDR_A, b"local"))
        ind = c.recv()
        self.assertEqual((ind["src"], ind["src_sap"], ind["updu"]), (ADDR_A, 14, b"local"))
        self.assertEqual(a.recv()["type"], UNIDATA_CONFIRM)
        for x in (a, b, c):
            x.close()

    # ---- Wireshark's dissector over everything above

    def test_z_wireshark_decodes_every_frame(self):
        tshark = os.environ.get("TSHARK") or shutil.which("tshark")
        if not tshark:
            self.skipTest("tshark not found ($TSHARK or PATH): s5066sis conformance not checked")
        pcap = os.path.join(self.dir, "sis.pcap")
        write_pcap(pcap, TRANSCRIPTS)
        ports = sorted({srv for _, srv, _ in TRANSCRIPTS})
        decode_as = []
        for p in ports:
            decode_as += ["-d", f"tcp.port=={p},s5066sis"]

        def fields(*names, filt=None):
            cmd = [tshark, "-n", "-r", pcap, *decode_as, "-T", "fields", "-E", "occurrence=a",
                   "-E", "aggregator=,"]
            if filt:
                cmd += ["-Y", filt]
            for n in names:
                cmd += ["-e", n]
            out = subprocess.run(cmd, check=True, capture_output=True, text=True).stdout
            return [line.split("\t") for line in out.splitlines()]

        malformed = fields("frame.number", filt="_ws.malformed || _ws.expert.severity >= error")
        self.assertEqual(malformed, [], "malformed or error-level frames")
        types = [int(t) for row in fields("s5066sis.type") for t in row[0].split(",") if t]
        want = list(EXPECTED)
        for t in BYTEWISE:
            want.remove(t)
        self.assertEqual(sorted(types), sorted(want),
                         "every primitive sent or received in whole segments is decoded")
        mtus = {int(v) for row in fields("s5066sis.03.mtu") for v in row[0].split(",") if v}
        self.assertEqual(mtus, {MTU})
        ttls = {int(v) for row in fields("s5066sis.20.ttl") for v in row[0].split(",") if v}
        self.assertIn(0xABCDE, ttls)
        reasons = {int(v) for row in fields("s5066sis.23.reason") for v in row[0].split(",") if v}
        self.assertEqual(reasons, {0, 2, 3, 4, 5})
        bind_rej = {int(v) for row in fields("s5066sis.04.reason") for v in row[0].split(",") if v}
        self.assertEqual(bind_rej, {3})
        src = {v for row in fields("s5066sis.21.src_sapid") for v in row[0].split(",") if v}
        self.assertEqual(src, {"3", "14"})
        print(f"\ntshark: {len(types)} of {len(EXPECTED)} S_ primitives decoded "
              f"({len(BYTEWISE)} sent bytewise, not reassembled by the dissector), "
              f"0 malformed ({pcap})",
              file=sys.stderr)


# ---------------------------------------------------------------- pcap writer

def _csum(data):
    if len(data) % 2:
        data += b"\0"
    s = sum(struct.unpack(f">{len(data) // 2}H", data))
    while s >> 16:
        s = (s & 0xFFFF) + (s >> 16)
    return ~s & 0xFFFF


def _packet(src_port, dst_port, seq, ack, flags, payload):
    src = dst = socket.inet_aton("127.0.0.1")
    tcp = struct.pack(">HHIIBBHHH", src_port, dst_port, seq, ack, 5 << 4, flags, 65535, 0, 0)
    pseudo = src + dst + struct.pack(">BBH", 0, 6, len(tcp) + len(payload))
    tcp = tcp[:16] + struct.pack(">H", _csum(pseudo + tcp + payload)) + tcp[18:]
    ip = struct.pack(">BBHHHBBH4s4s", 0x45, 0, 20 + len(tcp) + len(payload), 0, 0x4000, 64, 6,
                     0, src, dst)
    ip = ip[:10] + struct.pack(">H", _csum(ip)) + ip[12:]
    return ip + tcp + payload


def write_pcap(path, transcripts):
    """Classic pcap, LINKTYPE_RAW (101): one IPv4/TCP stream per client connection."""
    recs = []
    SYN, ACK, PSH = 0x02, 0x10, 0x08
    for cport, sport, events in transcripts:
        if not events:
            continue
        t0 = events[0][0] - 0.001
        cseq, sseq = 1000, 5000
        recs.append((t0, _packet(cport, sport, cseq - 1, 0, SYN, b"")))
        recs.append((t0, _packet(sport, cport, sseq - 1, cseq, SYN | ACK, b"")))
        recs.append((t0, _packet(cport, sport, cseq, sseq, ACK, b"")))
        for t, d, data in events:
            for i in range(0, len(data), 1400):
                seg = data[i:i + 1400]
                if d == "c2s":
                    recs.append((t, _packet(cport, sport, cseq, sseq, PSH | ACK, seg)))
                    cseq += len(seg)
                else:
                    recs.append((t, _packet(sport, cport, sseq, cseq, PSH | ACK, seg)))
                    sseq += len(seg)
    recs.sort(key=lambda r: r[0])
    with open(path, "wb") as f:
        f.write(struct.pack("<IHHiIII", 0xA1B2C3D4, 2, 4, 0, 0, 65535, 101))
        for t, pkt in recs:
            f.write(struct.pack("<IIII", int(t), int((t % 1) * 1e6), len(pkt), len(pkt)))
            f.write(pkt)


if __name__ == "__main__":
    unittest.main(verbosity=2)
