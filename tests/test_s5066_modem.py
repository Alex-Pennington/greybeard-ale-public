#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Two s5066-node instances, each the DTE of its own m110_lan modem through MIL-STD-188-110D
Appendix A, the modems joined by an audio path with noise. No radio.

  cmake --build build --target s5066-node
  M110_LAN=<modem build>/bin/m110_lan python3 -I tests/test_s5066_modem.py

  node A --Appendix A (TCP)--> m110_lan A --audio--> relay (+ noise) --audio--> m110_lan B
         <--Appendix A (TCP)--            <--audio--                <--audio--            --> node B

m110_lan is the modem's program (this repo's third_party/m110-modem, `m110_lan/`), built from its
own tree; it is found through $M110_LAN, else <repo>/local/modem-build/bin/m110_lan, and the
test is skipped, saying so, without it. The audio path is tests/s5066_audio_relay.py.

Each case makes the CAS-1 link and sends one 2048-byte U_PDU on SAP 3, ARQ, A to B: it must
arrive exact, once, and A's confirm must come after B's indication. The U_PDU is the text
"DE AAM402" and then binary bytes. Cases: no noise, and band-limited AWGN at the SNRs in
CASES. The modem mode is 600S (docs/s5066-node.md, "The modem back end", says why); set
S5066_MODEM_MODES=600S,1200S,... to run others as well.

Each case reports: link set-up time (the request to the FULL RESET ACK at A), the time from the
request to B's indication and to A's confirm, the throughput, transmissions and air time each
way, retransmitted D_PDUs, and for each burst (burst_timing) the time from its signal's end on
the air to the far node's last D_PDU of it ("end-to-last"), and how long before that end the far
node had its first D_PDU ("first-before-end"). m110_lan delivers each interleaver block as it
decodes, during the burst, so the first D_PDU of a long burst comes well before its end. It
reports too the quiet each node waited through after its transmission, from FLUSHED to the
answer's carrier (answer_quiet: what the answer wait has to cover), and each m110_lan decode's
time over its burst's length (decode_ratios, from m110_lan's own "decoded in" lines). Scratch
files and logs go under $TMPDIR, else <repo>/.tmp.

A lost burst (test_lost_burst, no noise): the relay mutes one transmission after its preamble,
so the far modem raises carrier, decodes nothing and drops carrier. "answer": B's answer to
A's data (its acknowledgement and DATA DELIVERY CONFIRM) is lost at A. "data": A's 2252-byte data
transmission is lost at B. Each reports the recovery time, from the end of the lost
transmission on the air to A's confirm, and the time from that end to A's next keying,
besides the figures above.

$S5066_MODEM_NODE_CONF replaces the node timers below (lines separated by ";"), so that the same
cases can be run with other values.

Addresses are made-up test values.
"""
import json
import os
import random
import re
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import test_s5066_node as sis  # noqa: E402  the SIS client codec
from test_s5066_arq import free_ports, gather, unidata  # noqa: E402
import s5066_audio_relay as relay  # noqa: E402

NODE = sis.NODE
M110_LAN = os.environ.get("M110_LAN") or os.path.join(REPO, "local", "modem-build", "bin", "m110_lan")
ADDR_A, ADDR_B = 0x101, 0x102
REF = relay.REF_RMS
MODES = [m for m in os.environ.get("S5066_MODEM_MODES", "600S").split(",") if m]
RATES = {"150S": 150, "300S": 300, "600S": 600, "1200S": 1200, "2400S": 2400, "4800S": 4800,
         "150L": 150, "300L": 300, "600L": 600, "1200L": 1200, "2400L": 2400}
CASES = [("clean", None), ("snr-10", 10.0), ("snr-6", 6.0)]
if os.environ.get("S5066_MODEM_SNRS"):
    CASES = [(f"snr-{x}", float(x)) for x in os.environ["S5066_MODEM_SNRS"].split(",")]
if os.environ.get("S5066_MODEM_CASES"):
    CASES = [c for c in CASES if c[0] in os.environ["S5066_MODEM_CASES"].split(",")]
RESULTS = []

# The node's timers on this path (docs/s5066-node.md, "Timers on this path"): m110_lan holds
# carrier from preamble sync to the burst's end on the air, so the answer wait pauses through
# the answer; it has to cover only the quiet from our FLUSHED to the far answer's preamble.
# m110_lan decodes as the burst arrives, so that quiet is the turnaround plus the far decode of
# our last interleaver block, whatever the burst's length: a flat wait, ack_wait_tx_pct 0.
# 6000: the largest quiet measured, 3.6 s under a 3.4x load with the 1.5 s guard, and 2.4 s
# (four 0.6 s interleaver spans) to spare.
# link_timeout_ms 100000: about 16 expired waits, and room for all 10 REQUEST tries.
# rx_guard_ms is the node's default with a modem, 1500: m110_lan drops carrier at the EOM plus
# --rx-gap, while the far transmitter may still be keyed through its 1 s tail.
NODE_EXTRA = "ack_wait_ms = 6000\nack_wait_tx_pct = 0\nlink_timeout_ms = 100000\n"
# m110_lan's tail of silence after each transmission's signal, set here so that the signal's
# end can be read from the relay's keying times.
TX_TAIL_S = 1.0
if os.environ.get("S5066_MODEM_NODE_CONF"):
    NODE_EXTRA = "".join(x.strip() + "\n" for x in os.environ["S5066_MODEM_NODE_CONF"].split(";") if x.strip())
LOST_CASES = [
    # B's third transmission (ACCEPTED, FULL RESET ACK, then its answer to the data), muted from
    # 1.2 s after keying (0.5 s lead and the 0.6 s preamble let through) to its end.
    ("lost-answer", [{"tx": "b", "n": 3, "from_s": 1.2}]),
    # A's third transmission (REQUEST, FULL RESET CMD, then the 2252-byte data), the same way.
    ("lost-data", [{"tx": "a", "n": 3, "from_s": 1.2}]),
]
if os.environ.get("S5066_MODEM_LOST"):
    LOST_CASES = [c for c in LOST_CASES if c[0] in os.environ["S5066_MODEM_LOST"].split(",")]


class LineLog:
    """Reads a child's stderr line by line, with the time each line arrived."""

    def __init__(self, pipe, path):
        self.lines = []
        self.f = open(path, "w")
        self.t = threading.Thread(target=self._run, args=(pipe,), daemon=True)
        self.t.start()

    def _run(self, pipe):
        for raw in iter(pipe.readline, b""):
            line = raw.decode(errors="replace").rstrip("\n")
            t = time.time()
            self.lines.append((t, line))
            self.f.write(f"{t:.3f} {line}\n")
            self.f.flush()

    def first(self, pattern, after=0.0):
        rx = re.compile(pattern)
        for t, line in list(self.lines):
            if t >= after and rx.search(line):
                return t
        return None

    def all(self, pattern):
        rx = re.compile(pattern)
        return [(t, line) for t, line in list(self.lines) if rx.search(line)]

    def close(self):
        self.t.join(timeout=5)
        self.f.close()


class ModemLink:
    def __init__(self, case, mode, snr_db, seed=1, mute=()):
        base = os.environ.get("TMPDIR") or os.path.join(REPO, ".tmp")
        os.makedirs(base, exist_ok=True)
        self.dir = tempfile.mkdtemp(prefix=f"s5066-modem-{case}-{mode}.", dir=base)
        self.case, self.mode, self.snr_db = case, mode, snr_db
        ports = free_ports(8)
        self.sis = {"a": ports[0], "b": ports[1]}
        lan = {"a": ports[2:5], "b": ports[5:8]}
        if snr_db is None:
            squelch = 0.02  # m110_lan's default
        else:
            # Between the noise alone and signal plus noise, as m110_lan's 10 ms block RMS
            # sees them: their geometric mean.
            n = REF / 10 ** (snr_db / 20)
            squelch = (n * (REF ** 2 + n ** 2) ** 0.5) ** 0.5
        self.squelch = squelch
        self.procs, self.logs, self.relay = {}, {}, None
        try:
            self._start(lan, mode, snr_db, seed, squelch, mute)
        except BaseException:
            self._abort()
            raise

    def _abort(self):
        """Start-up failed: kill whatever was started."""
        if self.relay:
            self.relay.stop()
        for p in self.procs.values():
            p.kill()
            p.wait()

    def _start(self, lan, mode, snr_db, seed, squelch, mute):
        for name in ("a", "b"):
            tcp, rci, udp = lan[name]
            self.procs[f"modem-{name}"] = p = subprocess.Popen(
                [M110_LAN, "--mode", mode, "--tx-out", "-", "--rx-in", "-", "--rx-fast",
                 "--tx-tail", str(TX_TAIL_S),
                 "--bind", "127.0.0.1", "--port", str(tcp), "--rci-port", str(rci), "--udp-port", str(udp),
                 "--rx-squelch", f"{squelch:.4f}"],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            self.logs[f"modem-{name}"] = LineLog(p.stderr, os.path.join(self.dir, f"modem-{name}.log"))
        ma, mb = self.procs["modem-a"], self.procs["modem-b"]
        self.relay = relay.Relay(ma.stdout.fileno(), ma.stdin.fileno(), mb.stdout.fileno(), mb.stdin.fileno(),
                                 snr_db=snr_db, seed=seed, mute=mute)
        self.relay.start()
        for name in ("a", "b"):
            wait_modem_ready(self.logs[f"modem-{name}"], self.dir)
        self.conf = {}
        for name, addr, peer in (("a", ADDR_A, ADDR_B), ("b", ADDR_B, ADDR_A)):
            path = os.path.join(self.dir, f"node-{name}.conf")
            with open(path, "w") as f:
                f.write(f"address = {addr:#x}\nlisten = 127.0.0.1:{self.sis[name]}\n"
                        f"modem = 127.0.0.1:{lan[name][0]}\npeer = {peer:#x}\n"
                        f"data_rate = {RATES[mode]}\n{NODE_EXTRA}")
            self.conf[name] = path
            self.procs[name] = p = subprocess.Popen([NODE, "--config", path, "-v"], stdout=subprocess.DEVNULL,
                                                    stderr=subprocess.PIPE)
            self.logs[name] = LineLog(p.stderr, os.path.join(self.dir, f"node-{name}.log"))
        for name in ("a", "b"):
            wait_port(self.sis[name])
            end = time.time() + 15
            while time.time() < end and not self.logs[name].first(r"Appendix A connection up"):
                time.sleep(0.05)
            if not self.logs[name].first(r"Appendix A connection up"):
                raise RuntimeError(f"node {name} never brought its modem connection up ({self.dir})")
        self.startup = startup_check(self.logs)

    def client(self, node, sap):
        c = sis.Client(self.sis[node])
        st = sis.service_byte(sis.ARQ, confirm=1)
        c.send(sis.frame(bytes([sis.BIND_REQUEST, sap << 4, st, 0])))
        r = c.recv()
        assert r and r["type"] == sis.BIND_ACCEPTED, r
        return c

    def close(self):
        codes = {}
        for name in ("a", "b"):
            p = self.procs[name]
            p.send_signal(signal.SIGTERM)
            try:
                codes[name] = p.wait(timeout=15)
            except subprocess.TimeoutExpired:
                p.kill()
                codes[name] = p.wait()
        self.relay.stop()
        for name in ("modem-a", "modem-b"):
            p = self.procs[name]
            p.terminate()
            try:
                p.wait(timeout=10)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
        for name in ("modem-a", "modem-b"):
            for f in (self.procs[name].stdin, self.procs[name].stdout):
                try:
                    f.close()
                except OSError:
                    pass
        for log in self.logs.values():
            log.close()
        for p in self.procs.values():
            if p.stderr:
                p.stderr.close()
        self.stats = self.relay.stats()
        with open(os.path.join(self.dir, "relay.json"), "w") as f:
            json.dump(self.stats, f, indent=1, default=float)
        for name, code in codes.items():
            if code != 0:
                raise AssertionError(f"{self.case}: node {name} exited {code} on SIGTERM ({self.dir})")


def wait_modem_ready(log, where, timeout=15):
    """m110_lan is listening: its 'ready:' line, which it logs once its TCP and RCI sockets are
    bound and listening. Never a probe connection to its DTE port: m110_lan takes any connection
    there as the DTE (one at a time, MIL-STD-188-110D A.4.1), and one that has not yet seen the
    probe close turns the node away ("second DTE rejected")."""
    end = time.time() + timeout
    while time.time() < end:
        if log.first(r"m110_lan: ready: tcp \d+"):
            return
        time.sleep(0.02)
    raise RuntimeError(f"m110_lan never logged ready ({where})")


def wait_port(port, timeout=10):
    end = time.time() + timeout
    while time.time() < end:
        try:
            socket.create_connection(("127.0.0.1", port), timeout=1).close()
            return
        except OSError:
            time.sleep(0.05)
    raise RuntimeError(f"nothing listening on port {port}")


def startup_check(logs):
    """Start-up was clean: no node lost its modem connection before it first came up, and no
    modem turned a DTE away. Returns the counts, which the tests require to be 0."""
    out = {}
    for name in ("a", "b"):
        up = logs[name].first(r"Appendix A connection up") or float("inf")
        out[f"lost_{name}"] = sum(1 for t, _ in logs[name].all(r"channel lost:") if t <= up)
        out[f"rejected_{name}"] = len(logs[f"modem-{name}"].all(r"second DTE rejected"))
    return out


def dts_counts(log):
    """The node's stopping summary: DTS counts."""
    hits = log.all(r"DTS: \d+ transmissions")
    if not hits:
        return {}
    line = hits[-1][1]
    out = {}
    for key, pat in (("transmissions", r"DTS: (\d+) transmissions"), ("sent", r"(\d+) D_PDUs sent"),
                     ("new", r"\((\d+) new data"), ("retx", r"(\d+) retransmitted"),
                     ("rx", r"; (\d+) received"), ("bad_crc", r"\((\d+) bad segment"),
                     ("ack_timeouts", r"(\d+) answer waits expired")):
        m = re.search(pat, line)
        out[key] = int(m.group(1)) if m else None
    return out


def burst_timing(stats, logs):
    """For each burst one side put on the air, against its signal's end on the air (the last
    keyed block less m110_lan's tail of silence, TX_TAIL_S): the far node's last D_PDU of it
    ("end_to_last_s", negative when it came before that end) and its first ("first_before_end_s",
    how long before that end). The D_PDUs of a burst are those the far node logged ('-v', one
    line per D_PDU received) from the burst's keying to the same side's next keying: m110_lan
    delivers each interleaver block as it decodes, during the burst, and the far side answers
    only after it. A burst with no D_PDU in that span (lost, or not decoded) gives nothing.
    Returns a list of dicts, one per burst with a D_PDU."""
    out = []
    for tx, rx in (("a", "b"), ("b", "a")):
        ev = stats[tx]["key_events"]
        starts = [t for t, k in ev if k]
        ends = [t for t, k in ev if not k]
        for i, (start, end) in enumerate(zip(starts, ends)):
            limit = starts[i + 1] if i + 1 < len(starts) else end + 120
            got = [t for t, _ in logs[rx].all(r"channel -> ") if start <= t < limit]
            if not got:
                continue
            sig_end = end - TX_TAIL_S
            out.append({"tx": tx, "n": i + 1, "air_s": end - start, "signal_end": sig_end,
                        "dpdus": len(got), "end_to_last_s": got[-1] - sig_end,
                        "first_before_end_s": sig_end - got[0]})
    return out


def answer_quiet(logs):
    """For each transmission a node handed over: the time from the modem's FLUSHED to the next
    carrier at that node, when it came before the node's next hand-over. That is the quiet the
    answer wait runs through (it pauses under carrier). Returns a list of dicts with the node,
    the hand-over-to-FLUSHED length and the quiet, in seconds."""
    out = []
    for name in ("a", "b"):
        log = logs[name]
        handed = [t for t, _ in log.all(r"modem <- transmission of")]
        flushed = [t for t, _ in log.all(r"modem: transmission finished \(FLUSHED\)")]
        carrier = [t for t, _ in log.all(r"modem: carrier detected")]
        for f in flushed:
            h0 = max((t for t in handed if t <= f), default=None)
            h1 = min((t for t in handed if t > f), default=float("inf"))
            c = min((t for t in carrier if t > f), default=None)
            if h0 is not None and c is not None and c < h1:
                out.append({"node": name, "tx_s": f - h0, "quiet_s": c - f})
    return out


def decode_ratios(log):
    """m110_lan's own 'decoded in' lines: the decoder's time over the burst's length on its
    input. For a whole-burst decode that is the decode after the burst; for the streaming
    receiver, the time it spent decoding while the burst arrived, which stays under 1 while it
    keeps up with real time."""
    out = []
    for _, line in log.all(r"rx: burst \d+ \(([\d.]+)-([\d.]+) s of input\) decoded in ([\d.]+) s"):
        m = re.search(r"\(([\d.]+)-([\d.]+) s of input\) decoded in ([\d.]+) s", line)
        t0, t1, d = float(m.group(1)), float(m.group(2)), float(m.group(3))
        if t1 > t0:
            out.append({"burst_s": t1 - t0, "decode_s": d, "ratio": d / (t1 - t0)})
    return out


def carrier_latency(stats, logs):
    """For each burst, the time from its first keyed block (m110_lan's 0.5 s lead of silence,
    then the preamble) to the far node's 'carrier detected'."""
    out = []
    for tx, rx in (("a", "b"), ("b", "a")):
        ev = stats[tx]["key_events"]
        for j, (start, k) in enumerate(ev):
            if not k:
                continue
            end = next((t for t, kk in ev[j + 1:] if not kk), start + 300)
            t = logs[rx].first(r"modem: carrier detected", after=start)
            if t is not None and t < end:
                out.append(t - start)
    return out


def lost_bursts(log):
    """The node's stopping summary: receptions with no D_PDU (none before this count existed)."""
    hits = log.all(r"receptions \((\d+) lost")
    return int(re.search(r"\((\d+) lost", hits[-1][1]).group(1)) if hits else None


class ModemLoopbackTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not os.path.exists(NODE):
            raise unittest.SkipTest(f"{NODE} not built (cmake --build build --target s5066-node)")
        if not os.path.exists(M110_LAN):
            raise unittest.SkipTest(f"{M110_LAN} not found: build m110_lan from the modem repo and set M110_LAN")

    @classmethod
    def tearDownClass(cls):
        if not RESULTS:
            return
        sys.stderr.write("\n2048-byte ARQ transfer, node -> Appendix A -> m110_lan -> audio -> m110_lan -> node:\n")
        sys.stderr.write(f"  {'mode':<6}{'case':<12}{'SNR dB':>7}{'set-up s':>9}{'ind s':>8}{'conf s':>8}{'bps':>6}"
                         f"{'tx A/B':>8}{'air A/B s':>12}{'retx':>6}{'waits':>6}{'lost':>5}{'deaf':>6}"
                         f"{'recov s':>8}{'next s':>7}  end-to-last s | longest burst: first-before-end / "
                         f"end-to-last s | quiet s, short / after longest | decode / burst, max\n")
        for r in RESULTS:
            snr = f"{r['measured_snr_db']:.1f}" if r.get("measured_snr_db") is not None else "-"
            bs = r["bursts"]
            e2l = [b["end_to_last_s"] for b in bs]
            ltxt = f"{min(e2l):.2f}-{max(e2l):.2f}" if e2l else "-"
            if bs:
                lb = max(bs, key=lambda b: b["air_s"])
                ltxt += f" | {lb['air_s']:.1f} s air: {lb['first_before_end_s']:.1f} / {lb['end_to_last_s']:.2f}"
            q = r["answer_quiet"]
            if q:
                longest = max(x["tx_s"] for x in q)
                short = [x["quiet_s"] for x in q if x["tx_s"] < longest / 2] or [0.0]
                after = [x["quiet_s"] for x in q if x["tx_s"] >= longest / 2]
                ltxt += f" | {max(short):.2f} / {max(after):.2f}"
            dr = [d["ratio"] for d in r["decodes"]]
            if dr:
                ltxt += f" | {max(dr):.3f}"
            lost = "-" if r.get("lost_bursts") is None else str(r["lost_bursts"])
            rec = f"{r['recovery_s']:.1f}" if r.get("recovery_s") is not None else "-"
            nk = f"{r['next_key_s']:.1f}" if r.get("next_key_s") is not None else "-"
            sys.stderr.write(
                f"  {r['mode']:<6}{r['case']:<12}{snr:>7}{r['setup_s']:>9.1f}{r['indication_s']:>8.1f}"
                f"{r['confirm_s']:>8.1f}{r['bps']:>6.0f}{r['tx_a']:>4}/{r['tx_b']:<3}"
                f"{r['air_a_s']:>6.1f}/{r['air_b_s']:<5.1f}{r['retx']:>6}{r['ack_timeouts']:>6}{lost:>5}"
                f"{r['deaf']:>6}{rec:>8}{nk:>7}  {ltxt}\n")
        base = os.environ.get("TMPDIR") or os.path.join(REPO, ".tmp")
        with open(os.path.join(base, "s5066-modem-results.json"), "w") as f:
            json.dump(RESULTS, f, indent=1, default=float)

    def transfer(self, case, mode, snr_db, seed=1, mute=()):
        link = ModemLink(case, mode, snr_db, seed=seed, mute=mute)
        try:
            a = link.client("a", 3)
            b = link.client("b", 3)
            rnd = random.Random(f"{case}-{mode}")
            head = b"DE AAM402 s5066 modem loopback, binary follows: "
            updu = head + bytes(rnd.randrange(256) for _ in range(2048 - len(head)))
            t0 = time.time()
            a.send(unidata(3, ADDR_B, updu))
            # Done once A has its result and B its indication; a rejection at A means no
            # indication will come.
            def done(e):
                res = [p for _, n, p in e if n == "a"]
                return bool(res) and (any(n == "b" for _, n, _ in e) or res[0]["type"] != sis.UNIDATA_CONFIRM)
            ev = gather({"a": a, "b": b}, done, timeout=900)
            a.close()
            b.close()
        finally:
            link.close()
        ind = [(t, p) for t, n, p in ev if n == "b"]
        res = [(t, p) for t, n, p in ev if n == "a"]
        where = f"{case} {mode} ({link.dir})"
        self.assertEqual(len(res), 1, f"{where}: one result at A")
        self.assertEqual(res[0][1]["type"], sis.UNIDATA_CONFIRM, f"{where}: confirmed")
        self.assertEqual(len(ind), 1, f"{where}: one indication at B")
        self.assertEqual(ind[0][1], {"type": sis.UNIDATA_INDICATION, "prio": 0, "dest_sap": 3,
                                     "dest": ADDR_B, "tx": sis.ARQ, "src_sap": 3, "src": ADDR_A,
                                     "updu": updu}, f"{where}: U_PDU arrives exact")
        self.assertEqual(res[0][1]["data"], updu)
        self.assertLess(ind[0][0], res[0][0], f"{where}: confirm only after delivery")
        self.assertEqual(sum(link.startup.values()), 0, f"{where}: clean start-up: {link.startup}")
        la = link.logs["a"]
        t_req = la.first(r"calling: PHYSICAL LINK REQUEST", after=t0 - 1)
        t_made = la.first(r"link made \(caller\)", after=t0 - 1)
        t_reset_ack = la.first(r"channel -> RESET/WIN-RESYNC", after=t_made or t0)
        self.assertIsNotNone(t_req, f"{where}: A called")
        self.assertIsNotNone(t_reset_ack, f"{where}: A got the FULL RESET ACK")
        st = link.stats
        ca, cb = dts_counts(link.logs["a"]), dts_counts(link.logs["b"])
        r = {"case": case, "mode": mode, "snr_db": snr_db, "squelch": link.squelch,
             "measured_snr_db": st["b"].get("measured_snr_db"),
             "measured_snr_db_at_a": st["a"].get("measured_snr_db"),
             "setup_s": t_reset_ack - t0, "link_made_s": (t_made - t0) if t_made else None,
             "indication_s": ind[0][0] - t0, "confirm_s": res[0][0] - t0,
             "bps": len(updu) * 8 / (res[0][0] - t0),
             "tx_a": st["a"]["transmissions"], "tx_b": st["b"]["transmissions"],
             "air_a_s": st["a"]["keyed_s"], "air_b_s": st["b"]["keyed_s"],
             "deaf": sum(1 for s in "ab" for t in st[s]["deaf_times"] if t0 <= t <= res[0][0]),
             "late_blocks": st["late_blocks"],
             "retx": ca.get("retx"), "ack_timeouts": (ca.get("ack_timeouts") or 0) + (cb.get("ack_timeouts") or 0),
             "bad_crc": (ca.get("bad_crc") or 0) + (cb.get("bad_crc") or 0),
             "dts_a": ca, "dts_b": cb,
             "undecoded": len(link.logs["modem-a"].all(r"not decoded")) + len(link.logs["modem-b"].all(r"not decoded")),
             "lost_bursts": (None if lost_bursts(link.logs["a"]) is None
                             else lost_bursts(link.logs["a"]) + (lost_bursts(link.logs["b"]) or 0)),
             "muted_blocks": st["a"]["muted_blocks"] + st["b"]["muted_blocks"],
             "bursts": burst_timing(st, link.logs),
             "answer_quiet": answer_quiet(link.logs),
             "decodes": decode_ratios(link.logs["modem-a"]) + decode_ratios(link.logs["modem-b"]),
             "carrier_latency_s": carrier_latency(st, link.logs),
             "startup": link.startup, "both_keyed": st["both_keyed_blocks"],
             "node_conf": NODE_EXTRA, "dir": link.dir}
        if mute:
            # Recovery: from the end of the muted transmission on the air to A's confirm. Next
            # keying: from that end to A's first keying after the muted transmission began;
            # negative when A keyed before the far side unkeyed (m110_lan's last 1 s is silence).
            m = mute[0]
            ev = st[m["tx"]]["key_events"]
            starts = [t for t, k in ev if k]
            ends = [t for t, k in ev if not k]
            r["recovery_s"] = r["next_key_s"] = None
            if len(starts) >= m["n"] and len(ends) >= m["n"]:
                lost_start, lost_end = starts[m["n"] - 1], ends[m["n"] - 1]
                nxt = [t for t, k in st["a"]["key_events"] if k and t > lost_start]
                r["lost_end"] = lost_end
                r["recovery_s"] = res[0][0] - lost_end
                r["next_key_s"] = (nxt[0] - lost_end) if nxt else None
        RESULTS.append(r)
        return r

    def test_modes(self):
        for mode in MODES:
            for case, snr in CASES:
                with self.subTest(mode=mode, case=case):
                    r = self.transfer(case, mode, snr)
                    if snr is None:
                        self.assertEqual(r["retx"], 0, "no retransmission without noise")

    def test_lost_burst(self):
        for case, mute in LOST_CASES:
            with self.subTest(case=case):
                r = self.transfer(case, "600S", None, mute=mute)
                self.assertGreater(r["muted_blocks"], 0, f"{case}: the relay muted the burst")
                self.assertGreaterEqual(r["lost_bursts"] or 0, 1, f"{case}: a node saw the burst lost")
                self.assertIsNotNone(r["next_key_s"], f"{case}: A sent again")


if __name__ == "__main__":
    unittest.main(verbosity=2)
