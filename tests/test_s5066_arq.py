#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Two s5066-node instances exchanging ARQ data through s5066-channel at HF rates.

  cmake --build build --target s5066-node s5066-channel
  python3 -I tests/test_s5066_arq.py

Plan stage 8, exit test 2 (docs/integration-plan.md): two nodes exchange a message through
the two-way simulated channel; it arrives complete, and retransmissions recover the D_PDUs
the channel drops. Each case starts a fresh s5066-channel (600 bps, 50 ms one-way delay,
300 ms turnaround, a fixed seed) and two nodes, 0x101 (A) and 0x102 (B), and drives them
with SIS clients that use the codec in tests/test_s5066_node.py.

  - a 2048-byte U_PDU on SAP 3, ARQ, A to B, at 0 %, 10 % and 30 % D_PDU loss, and at a bit
    error rate of 1e-4: it arrives exact, and A's S_UNIDATA_REQUEST_CONFIRM comes only after
    B's client has the S_UNIDATA_INDICATION;
  - five U_PDUs with in-order delivery at 30 % loss arrive in order;
  - a 2048-byte U_PDU with TTL 1 (2 s) is rejected with reason 1 (TTL expired), B's client
    gets nothing, and a U_PDU sent after it still gets through;
  - the same 2048-byte transfer through fades (burst loss): s5066-channel's Gilbert-Elliott
    spells, good and bad with exponential lengths, every D_PDU in a bad spell lost; and
    once with a receiver turnaround besides.

Every transfer first makes the CAS-1 link (PHYSICAL LINK REQUEST and ACCEPTED, then a FULL
RESET), so its time includes the set-up.

Each case reports the time from request to confirm, the throughput, and the D_PDUs sent new
and again, counted from the channel's pcap. When tshark is found ($TSHARK, else PATH), the
last test runs Wireshark's s5066dts dissector over every D_PDU recorded (link type 237) and
requires no malformed frame and both CRCs correct in every frame it decodes.

Addresses are made-up test values. Scratch files go under $TMPDIR, else <repo>/.tmp.
"""
import json
import os
import random
import select
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import test_s5066_node as sis  # noqa: E402  the SIS client codec

NODE = sis.NODE
CHANNEL = sis.CHANNEL
ADDR_A, ADDR_B = 0x101, 0x102
RATE, DELAY_MS, TURN_MS = 600, 50, 300
PCAPS = []      # (case, path)
RESULTS = []    # one dict per measured case


# ---------------------------------------------------------------- D_PDU reading (test side)
# From Wireshark's packet-s5066dts.c (sources/external/wireshark__s5066dts/), not the C++:
# type 0xF0 of byte 2 (WS:779), m 0xE0 and h 0x1F of byte 5 (WS:785, :860), addresses of m
# nibbles each (WS:461-497), segment size in the 10 low bits after the addresses (WS:754),
# TX FSN after it (WS:547), DROP 0x10 of the flags (WS:1098).

def read_pcap(path):
    with open(path, "rb") as f:
        data = f.read()
    magic, _, _, _, _, _, link = struct.unpack("<IHHiIII", data[:24])
    assert magic == 0xA1B2C3D4 and link == 237, (hex(magic), link)
    at, out = 24, []
    while at + 16 <= len(data):
        sec, usec, incl, _ = struct.unpack("<IIII", data[at:at + 16])
        out.append((sec + usec / 1e6, data[at + 16:at + 16 + incl]))
        at += 16 + incl
    return out


def dpdu_fields(f):
    t = f[2] >> 4
    m = f[5] >> 5
    nib = lambda i: (f[6 + i // 2] >> 4) if i % 2 == 0 else (f[6 + i // 2] & 0x0F)
    dst = src = 0
    for i in range(m):
        dst = dst << 4 | nib(i)
        src = src << 4 | nib(m + i)
    d = {"type": t, "dst": dst, "src": src}
    if t in (0, 2):
        h = 6 + m
        d["drop"] = bool(f[h] & 0x10)
        d["size"] = (f[h] & 0x03) << 8 | f[h + 1]
        d["fsn"] = f[h + 2]
    return d


def count_data(frames, src):
    """New and repeated data D_PDUs (types 0 and 2) sent by src: a repeat is an FSN seen
    before in this run (runs are short enough that FSNs do not wrap)."""
    seen, new, again = set(), 0, 0
    for _, f in frames:
        d = dpdu_fields(f)
        if d["src"] != src or d["type"] not in (0, 2):
            continue
        if d["fsn"] in seen:
            again += 1
        else:
            seen.add(d["fsn"])
            new += 1
    return new, again


# ---------------------------------------------------------------- one channel, two nodes

def free_ports(n):
    socks = [socket.socket() for _ in range(n)]
    for s in socks:
        s.bind(("127.0.0.1", 0))
    ports = [s.getsockname()[1] for s in socks]
    for s in socks:
        s.close()
    return ports


class Link:
    def __init__(self, case, loss=0.0, ber=0.0, seed=1, node_extra="", channel_extra=(),
                 addrs=(ADDR_A, ADDR_B)):
        base = os.environ.get("TMPDIR") or os.path.join(REPO, ".tmp")
        os.makedirs(base, exist_ok=True)
        self.dir = tempfile.mkdtemp(prefix=f"s5066-arq-{case}.", dir=base)
        self.case = case
        self.pcap = os.path.join(self.dir, "dpdu.pcap")
        self.stats_path = os.path.join(self.dir, "channel.json")
        sis_a, sis_b, ch_a, ch_b = free_ports(4)
        self.sis = {"a": sis_a, "b": sis_b}
        self.procs, self.logs = {}, {}
        self.logs["channel"] = open(os.path.join(self.dir, "channel.log"), "w+")
        self.procs["channel"] = subprocess.Popen(
            [CHANNEL, "--a", f"127.0.0.1:{ch_a}", "--b", f"127.0.0.1:{ch_b}", "--rate", str(RATE),
             "--delay-ms", str(DELAY_MS), "--turnaround-ms", str(TURN_MS), "--loss", str(loss),
             "--ber", str(ber), "--seed", str(seed), "--pcap", self.pcap, "--stats", self.stats_path,
             *[str(x) for x in channel_extra]],
            stdout=self.logs["channel"], stderr=subprocess.STDOUT)
        self.addrs = {"a": addrs[0], "b": addrs[1]}
        self.conf = {}
        for name, addr, sport, cport, peer in (("a", addrs[0], sis_a, ch_a, addrs[1]),
                                               ("b", addrs[1], sis_b, ch_b, addrs[0])):
            path = os.path.join(self.dir, f"node-{name}.conf")
            with open(path, "w") as f:
                f.write(f"address = {addr:#x}\nlisten = 127.0.0.1:{sport}\n"
                        f"channel = 127.0.0.1:{cport}\npeer = {peer:#x}\ndata_rate = {RATE}\n"
                        f"{node_extra}")
            self.conf[name] = path
            self.logs[name] = open(os.path.join(self.dir, f"node-{name}.log"), "w+")
            self.start(name)
        for port in (sis_a, sis_b):
            for _ in range(100):
                try:
                    socket.create_connection(("127.0.0.1", port), timeout=1).close()
                    break
                except OSError:
                    time.sleep(0.05)
            else:
                raise RuntimeError(f"node on port {port} never listened")
        time.sleep(0.3)  # nodes connect to the channel

    def start(self, name):
        self.procs[name] = subprocess.Popen([NODE, "--config", self.conf[name]], stdout=self.logs[name],
                                            stderr=subprocess.STDOUT)

    def restart(self, name, sig=signal.SIGKILL):
        """Stop one node (SIGKILL: a crash, it breaks no link) and start it again, then wait
        until it serves SIS and has had time to reach the channel."""
        p = self.procs[name]
        p.send_signal(sig)
        p.wait(timeout=10)
        self.logs[name].write(f"--- test: node {name} stopped by signal {int(sig)}, started again\n")
        self.logs[name].flush()
        self.start(name)
        for _ in range(100):
            try:
                socket.create_connection(("127.0.0.1", self.sis[name]), timeout=1).close()
                break
            except OSError:
                time.sleep(0.05)
        time.sleep(1.2)  # the node retries the channel once a second

    def client(self, node, sap, order=0):
        c = sis.Client(self.sis[node])
        st = sis.service_byte(sis.ARQ, confirm=1) | (order << 1)
        c.send(sis.frame(bytes([sis.BIND_REQUEST, sap << 4, st, 0])))
        r = c.recv()
        assert r and r["type"] == sis.BIND_ACCEPTED, r
        return c

    def close(self):
        codes = {}
        for name in ("a", "b", "channel"):
            p = self.procs[name]
            p.terminate()
            codes[name] = p.wait(timeout=10)
        self.text = {}
        for name, log in self.logs.items():
            log.seek(0)
            self.text[name] = log.read()
            if os.environ.get("S5066_TEST_LOGS"):
                sys.stderr.write(f"--- {self.case} {name}\n{self.text[name]}")
            log.close()
        with open(self.stats_path) as f:
            self.stats = json.load(f)
        self.fades = self.stats.get("fades")
        self.frames = read_pcap(self.pcap)
        PCAPS.append((self.case, self.pcap))
        for name, code in codes.items():
            if code != 0:
                raise AssertionError(f"{self.case}: {name} exited {code} on SIGTERM")


def unidata(dest_sap, addr, updu, ttl=0, order=0):
    """S_UNIDATA_REQUEST with ARQ, node delivery confirmation and the delivery order bit."""
    return sis.frame(bytes([sis.UNIDATA_REQUEST, dest_sap]) + struct.pack(">I", addr)
                     + bytes([sis.service_byte(sis.ARQ, 1) | (order << 1), (ttl >> 16) & 0x0F])
                     + struct.pack(">HH", ttl & 0xFFFF, len(updu)) + updu)


def gather(clients, want, timeout):
    """Read primitives from several clients at once, with the time each arrived, until
    want(events) is true or the timeout passes. events: [(t, name, primitive)]."""
    events = []
    end = time.time() + timeout
    while not want(events) and time.time() < end:
        socks = {c.sock: (n, c) for n, c in clients.items()}
        # Primitives already buffered in a client come first.
        for n, c in clients.items():
            while True:
                p = c.recv(timeout=0) if len(c.buf) >= 5 else None
                if not p:
                    break
                events.append((time.time(), n, p))
        r, _, _ = select.select(list(socks), [], [], max(0.0, min(1.0, end - time.time())))
        for s in r:
            n, c = socks[s]
            p = c.recv(timeout=0.2)
            if p:
                events.append((time.time(), n, p))
    return events


# ---------------------------------------------------------------- tests

class ArqTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for prog, target in ((NODE, "s5066-node"), (CHANNEL, "s5066-channel")):
            if not os.path.exists(prog):
                raise unittest.SkipTest(f"{prog} not built (cmake --build build --target {target})")

    @classmethod
    def tearDownClass(cls):
        if RESULTS:
            sys.stderr.write(f"\nARQ over s5066-channel at {RATE} bps, {DELAY_MS} ms one-way delay, "
                             f"{TURN_MS} ms turnaround, 200-byte segments:\n")
            sys.stderr.write(f"  {'case':<16}{'U_PDU':>7}{'time s':>9}{'bps':>7}{'new':>6}"
                             f"{'again':>7}{'lost':>6}{'faded':>7}{'deaf':>6}{'errored':>9}"
                             f"{'ACK-ONLY':>10}{'DATA-ACK':>10}  fades\n")
            for r in RESULTS:
                fd = r.get("fades")
                fades = (f"{fd['bad_spells']} bad spells, {fd['bad_time_ms'] / 1000:.1f} of "
                         f"{fd['run_ms'] / 1000:.1f} s bad" if fd else "")
                sys.stderr.write(f"  {r['case']:<16}{r['bytes']:>7}{r['seconds']:>9.1f}{r['bps']:>7.0f}"
                                 f"{r['new']:>6}{r['again']:>7}{r['lost']:>6}{r['faded']:>7}{r['deaf']:>6}"
                                 f"{r['corrupted']:>9}{r['ack_only']:>10}{r['data_ack']:>10}  {fades}\n")
            base = os.environ.get("TMPDIR") or os.path.join(REPO, ".tmp")
            with open(os.path.join(base, "s5066-arq-results.json"), "w") as f:
                json.dump(RESULTS, f, indent=1)

    def transfer(self, case, loss=0.0, ber=0.0, seed=1, channel_extra=(), node_extra=""):
        link = Link(case, loss=loss, ber=ber, seed=seed, channel_extra=channel_extra, node_extra=node_extra)
        try:
            a = link.client("a", 3)
            b = link.client("b", 3)
            updu = bytes(random.Random(case).randrange(256) for _ in range(2048))
            t0 = time.time()
            a.send(unidata(3, ADDR_B, updu))
            ev = gather({"a": a, "b": b},
                        lambda e: any(n == "a" for _, n, _ in e) and any(n == "b" for _, n, _ in e),
                        timeout=600)
            a.close()
            b.close()
        finally:
            link.close()
        ind = [(t, p) for t, n, p in ev if n == "b"]
        res = [(t, p) for t, n, p in ev if n == "a"]
        self.assertEqual(len(ind), 1, f"{case}: one indication at B")
        self.assertEqual(ind[0][1], {"type": sis.UNIDATA_INDICATION, "prio": 0, "dest_sap": 3,
                                     "dest": ADDR_B, "tx": sis.ARQ, "src_sap": 3, "src": ADDR_A,
                                     "updu": updu}, f"{case}: U_PDU arrives exact")
        self.assertEqual(len(res), 1, f"{case}: one result at A")
        self.assertEqual(res[0][1]["type"], sis.UNIDATA_CONFIRM, f"{case}: confirmed")
        self.assertEqual(res[0][1]["data"], updu)
        self.assertLess(ind[0][0], res[0][0], f"{case}: confirm only after delivery")
        new, again = count_data(link.frames, ADDR_A)
        st = link.stats
        by = {**st["a_to_b"]["by_type"]}
        for k, v in st["b_to_a"]["by_type"].items():
            by[k] = by.get(k, 0) + v
        r = {"case": case, "bytes": len(updu), "seconds": res[0][0] - t0,
             "bps": len(updu) * 8 / (res[0][0] - t0), "new": new, "again": again,
             "lost": st["a_to_b"]["lost"] + st["b_to_a"]["lost"],
             "corrupted": st["a_to_b"]["corrupted"] + st["b_to_a"]["corrupted"],
             "collided": st["a_to_b"]["collided"] + st["b_to_a"]["collided"],
             "faded": st["a_to_b"].get("faded", 0) + st["b_to_a"].get("faded", 0),
             "deaf": st["a_to_b"].get("deaf", 0) + st["b_to_a"].get("deaf", 0),
             "fades": link.fades, "channel_extra": [str(x) for x in channel_extra],
             "ack_only": by.get("ACK-ONLY", 0), "data_ack": by.get("DATA-ACK", 0),
             "loss": loss, "ber": ber, "seed": seed}
        RESULTS.append(r)
        return r

    def test_a_no_loss(self):
        r = self.transfer("loss-0")
        self.assertEqual(r["again"], 0, "no retransmission on a clean channel")
        self.assertEqual(r["new"], 11, "2048 + 7 bytes of headers in 200-byte segments")

    def test_b_loss_10(self):
        r = self.transfer("loss-10", loss=0.10, seed=10)
        self.assertGreater(r["lost"], 0, "the channel dropped D_PDUs")
        self.assertGreater(r["again"], 0, "and retransmissions recovered them")

    def test_c_loss_30(self):
        r = self.transfer("loss-30", loss=0.30, seed=30)
        self.assertGreater(r["again"], 0)

    def test_d_bit_errors(self):
        r = self.transfer("ber-1e-4", ber=1e-4, seed=4)
        self.assertGreater(r["corrupted"], 0, "the channel corrupted D_PDUs")

    # Burst loss (exit test 2 with fades). Spells are exponential with the means given; a
    # D_PDU overlapping a bad spell is lost. The means are chosen against the 3 s answer
    # wait and the 30 s it takes to send 2054 bytes at 600 bps: bad spells longer than an
    # answer wait, and good spells shorter than the whole transfer, so a transfer meets fades.
    def test_g_burst_20s_4s(self):
        r = self.transfer("burst-20s-4s", seed=41,
                          channel_extra=("--ge-good-ms", 20000, "--ge-bad-ms", 4000))
        self.assertGreater(r["faded"], 0, "the transfer met a fade")
        self.assertGreater(r["again"], 0, "and retransmissions recovered it")

    def test_h_burst_10s_5s(self):
        r = self.transfer("burst-10s-5s", seed=42,
                          channel_extra=("--ge-good-ms", 10000, "--ge-bad-ms", 5000))
        self.assertGreater(r["faded"], 0)

    def test_i_burst_and_rx_turnaround(self):
        # A receiver deaf for 700 ms after its own transmission. An answer keyed at once, a
        # single short D_PDU such as a FULL RESET ACK (14 bytes, 187 ms), is whole at it
        # 50 + 300 + 187 + 50 = 587 ms after it unkeyed, and lost every time; that case never
        # made its link (seen 2026-11-24: 11 of 11 ACKs lost). rx_guard_ms 400 makes each node
        # wait before answering, which moves every D_PDU past the deaf time.
        r = self.transfer("burst+rx-turn", seed=43,
                          channel_extra=("--ge-good-ms", 20000, "--ge-bad-ms", 4000,
                                         "--rx-turnaround-ms", 700),
                          node_extra="rx_guard_ms = 400\n")
        self.assertEqual(r["deaf"], 0, "with the guard, nothing lands in the deaf time")

    def test_e_in_order_at_loss_30(self):
        link = Link("in-order", loss=0.30, seed=31)
        try:
            a = link.client("a", 3)
            b = link.client("b", 3)
            msgs = [bytes([k]) * (150 + 40 * k) for k in range(5)]
            for m in msgs:
                a.send(unidata(3, ADDR_B, m, order=0))
            ev = gather({"a": a, "b": b},
                        lambda e: sum(1 for _, n, _ in e if n == "a") == 5 and
                        sum(1 for _, n, _ in e if n == "b") == 5, timeout=600)
            a.close()
            b.close()
        finally:
            link.close()
        got = [p["updu"] for _, n, p in ev if n == "b"]
        self.assertEqual(got, msgs, "in-order delivery")
        self.assertEqual([p["type"] for _, n, p in ev if n == "a"], [sis.UNIDATA_CONFIRM] * 5)
        new, again = count_data(link.frames, ADDR_A)
        sys.stderr.write(f"\nin-order, 30 % loss: 5 U_PDUs in order, {new} D_PDUs new, {again} again\n")

    def test_f_ttl_expiry(self):
        link = Link("ttl", loss=0.30, seed=5)
        try:
            a = link.client("a", 3)
            b = link.client("b", 3)
            # Make the link first, so the 2 s time to live falls in the data, not the set-up. At
            # 30 % loss the link can fail (reason 3); the client sends again, as one would.
            for _ in range(3):
                a.send(unidata(3, ADDR_B, b"DE AAM402 link up"))
                ev = gather({"a": a}, lambda e: bool(e), timeout=180)
                if ev and ev[0][2]["type"] == sis.UNIDATA_CONFIRM:
                    break
                self.assertEqual((ev[0][2]["type"], ev[0][2]["reason"]), (sis.UNIDATA_REJECTED, 3))
            self.assertEqual(ev[0][2]["type"], sis.UNIDATA_CONFIRM, "the link is made")
            self.assertEqual([p["updu"] for _, n, p in gather({"b": b}, lambda e: bool(e), timeout=30)],
                             [b"DE AAM402 link up"])
            updu = bytes(2048)
            t0 = time.time()
            a.send(unidata(3, ADDR_B, updu, ttl=1))  # 2 s; the transfer takes about 30 s
            ev = gather({"a": a, "b": b}, lambda e: any(n == "a" for _, n, _ in e), timeout=120)
            rej = [p for _, n, p in ev if n == "a"]
            self.assertEqual(len(rej), 1)
            self.assertEqual((rej[0]["type"], rej[0]["reason"], rej[0]["data"]),
                             (sis.UNIDATA_REJECTED, 1, updu), "rejected: TTL expired")
            t_rej = time.time() - t0
            # B's client gets nothing: the far node discards a U_PDU past its time to die.
            ev = gather({"b": b}, lambda e: bool(e), timeout=45)
            self.assertEqual([p for _, n, p in ev if n == "b"], [], "nothing delivered after expiry")
            # The windows are still in step: the next U_PDU arrives and is confirmed.
            a.send(unidata(3, ADDR_B, b"after the drop"))
            ev = gather({"a": a, "b": b},
                        lambda e: any(n == "a" for _, n, _ in e) and any(n == "b" for _, n, _ in e),
                        timeout=180)
            self.assertEqual([p["updu"] for _, n, p in ev if n == "b"], [b"after the drop"])
            self.assertEqual([p["type"] for _, n, p in ev if n == "a"], [sis.UNIDATA_CONFIRM])
            a.close()
            b.close()
        finally:
            link.close()
        drops = sum(1 for _, f in link.frames if dpdu_fields(f).get("drop"))
        sys.stderr.write(f"\nTTL 2 s: rejected with reason 1 after {t_rej:.1f} s; "
                         f"{drops} DROP D_PDUs sent; the next U_PDU confirmed\n")

    # ---- Wireshark's s5066dts dissector over every D_PDU recorded above

    def test_z_wireshark_decodes_every_dpdu(self):
        tshark = os.environ.get("TSHARK") or shutil.which("tshark")
        if not tshark:
            self.skipTest("tshark not found ($TSHARK or PATH): s5066dts conformance not checked")
        self.assertTrue(PCAPS, "earlier cases recorded D_PDUs")
        total = decoded = short = 0
        for case, path in PCAPS:
            frames = read_pcap(path)
            out = subprocess.run([tshark, "-n", "-r", path, "-T", "fields", "-E", "occurrence=f",
                                  "-e", "frame.number", "-e", "frame.protocols", "-e", "s5066dts.type",
                                  "-e", "s5066dts.address.size", "-e", "s5066dts.header_size",
                                  "-e", "_ws.malformed", "-e", "_ws.expert.severity"],
                                 check=True, capture_output=True, text=True).stdout.splitlines()
            self.assertEqual(len(out), len(frames), f"{case}: tshark read every record")
            for line, (_, f) in zip(out, frames):
                num, protos, typ, m, h, malformed, sev = (line.split("\t") + [""] * 7)[:7]
                total += 1
                self.assertEqual(malformed, "", f"{case} frame {num}: malformed")
                if "s5066dts" not in protos:
                    # dissect_s5066dts_raw() skips a record shorter than 15 bytes (WS:895-899).
                    self.assertLess(len(f), 15, f"{case} frame {num} ({len(f)} bytes) not dissected")
                    short += 1
                    continue
                decoded += 1
                d = dpdu_fields(f)
                self.assertEqual((int(typ), int(m), int(h)), (d["type"], f[5] >> 5, f[5] & 0x1F),
                                 f"{case} frame {num}: type and sizes as sent")
            # Both CRCs: the dissector appends "(Correct)" or "(Incorrect, should be ...)"
            # to each (WS:509-512, WS:528-531).
            verbose = subprocess.run([tshark, "-n", "-r", path, "-V"], check=True,
                                     capture_output=True, text=True).stdout
            self.assertNotIn("Incorrect", verbose, f"{case}: a CRC the dissector disagrees with")
            n_hdr = verbose.count("CRC on header: ")
            n_seg = verbose.count("CRC on C_PDU segment: ")
            self.assertEqual(verbose.count("(Correct)"), n_hdr + n_seg)
            segs = sum(1 for _, f in frames if len(f) >= 15 and (f[2] >> 4) in (0, 2, 7, 8))
            self.assertEqual(n_seg, segs, f"{case}: every segment CRC checked")
        sys.stderr.write(f"\ntshark s5066dts: {decoded} of {total} D_PDUs decoded, both CRCs correct in "
                         f"every one, 0 malformed; {short} under 15 bytes not dissected (WS:895-899)\n")


if __name__ == "__main__":
    unittest.main(verbosity=2)
