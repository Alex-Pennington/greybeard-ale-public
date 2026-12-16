#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Two ale-link programs joined by the audio path of tests/ale_station_relay.py, in real
time. No radio.

  cmake --build build --target ale-link
  python3 -I tests/test_ale_link.py

Cases:
  - link set-up and release at each SNR in CASES: A asks for a link to B over its control
    socket; both must report LINKED (A as caller, B as called) with LQA both ways; then A
    releases it and both must report UNLINKED. Times come from the relay's keying record
    (the air) and the control lines (the controller's report).
  - far station absent: A calls an address nobody holds (the station on the far side has
    another one and must not answer); A must report FAILED, having called twice, and never
    LINKED.
  - audio gaps (test_audio_gaps): link and release, repeated, (1) with each station's ale-link
    stopped (SIGSTOP) for ALE_GAP_STALL_MS (300) once in every transmission of its own, 0.4 s in,
    and (2) under a CPU load generator (ALE_GAP_LOAD_PROCS busy processes, default twice the
    cores, capped by the local harness) for ALE_GAP_CYCLES (5) cycles. A frame's audio must
    reach the relay without a break:
    each station's keyings in the relay's record must equal the frames its ale-link logged
    ('tx start'), and each keying must last its frame. Every cycle must link and release.
    ALE_GAP_CASES=stall or =load runs one of the two.

Each case reports: request to A's LINKED, the call, response and acknowledgment on the air,
the turnaround at each station (end of the frame heard to the start of the reply, on the air),
and the LQA each way; written to $TMPDIR/ale-link-results.json. The program is found through
$ALE_LINK, else build/ale-link. Scratch goes under $TMPDIR, else <repo>/.tmp.

Addresses are made-up test values.
"""
import json
import math
import os
import pathlib
import random
import re
import signal
import socket
import subprocess
import struct
import sys
import tempfile
import threading
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import ale_station_relay as srelay  # noqa: E402

ALE_LINK = os.environ.get("ALE_LINK") or os.path.join(REPO, "build", "ale-link")
CASES = [("snr-10", 10.0), ("snr-0", 0.0)]
if os.environ.get("ALE_LINK_SNRS"):
    CASES = [(f"snr-{x}", float(x)) for x in os.environ["ALE_LINK_SNRS"].split(",")]
TW = 392.0 / 3 / 1000.0
TRW = 0.392
RESULTS = []


def free_ports(n):
    socks = [socket.socket() for _ in range(n)]
    for s in socks:
        s.bind(("127.0.0.1", 0))
    ports = [s.getsockname()[1] for s in socks]
    for s in socks:
        s.close()
    return ports


class LineLog:
    """A child's stderr, line by line, with the time each line arrived."""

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

    def all(self, pattern):
        rx = re.compile(pattern)
        return [(t, line) for t, line in list(self.lines) if rx.search(line)]

    def close(self):
        self.t.join(timeout=5)
        self.f.close()


class Control:
    """A control-socket client: lines in, with the time each arrived."""

    def __init__(self, port):
        end = time.time() + 10
        while True:
            try:
                self.s = socket.create_connection(("127.0.0.1", port), timeout=2)
                break
            except OSError:
                if time.time() > end:
                    raise
                time.sleep(0.05)
        self.s.settimeout(None)
        self.lines = []
        self.cv = threading.Condition()
        self.t = threading.Thread(target=self._run, daemon=True)
        self.t.start()

    def _run(self):
        buf = b""
        while True:
            try:
                b = self.s.recv(4096)
            except OSError:
                return
            if not b:
                return
            buf += b
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                with self.cv:
                    self.lines.append((time.time(), line.decode()))
                    self.cv.notify_all()

    def send(self, line):
        self.s.sendall((line + "\n").encode())

    def wait(self, pattern, timeout, after=0.0):
        rx = re.compile(pattern)
        end = time.time() + timeout
        with self.cv:
            while True:
                for t, line in self.lines:
                    if t >= after and rx.search(line):
                        return t, line
                left = end - time.time()
                if left <= 0:
                    return None, None
                self.cv.wait(left)

    def close(self):
        try:
            self.s.close()
        except OSError:
            pass


class SpectrumTest(unittest.TestCase):
    def setUp(self):
        port, = free_ports(1)
        self.proc = subprocess.Popen(
            [ALE_LINK, "--self", "TSA", "--control", f"127.0.0.1:{port}",
             "--channel-hz", "7100000", "--rate", "8000", "--offsets", "100,0,-100"],
            stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        self.addCleanup(self.proc.communicate, timeout=5)
        self.addCleanup(self.proc.terminate)
        self.a, self.b = Control(port), Control(port)
        self.addCleanup(self.a.close)
        self.addCleanup(self.b.close)
        self.a.send("SPECTRUM ON")
        self.assertIsNotNone(self.a.wait("^OK SPECTRUM ON$", 2)[0])

    def tone(self, samples):
        pcm = [round(16000 * math.sin(2 * math.pi * 1000 * i / 8000)) for i in range(samples)]
        self.proc.stdin.write(struct.pack(f"<{samples}h", *pcm))
        self.proc.stdin.flush()

    def test_tone(self):
        start = time.time()
        self.tone(3200)
        _, line = self.a.wait("^SPECTRUM ", 2)
        self.assertIsNotNone(line)
        fields = dict(item.split("=") for item in line.split()[1:])
        self.assertEqual(fields["channel_hz"], "7100000")
        self.assertLessEqual(start - 0.001, float(fields["at"]))
        self.assertLessEqual(float(fields["at"]), time.time() + 0.001)
        self.assertEqual(fields["unit"], "dBFS")
        self.assertEqual(int(fields["count"]), 1025)
        self.assertEqual(float(fields["hz_per_bin"]), 3.90625)
        bins = list(map(float, fields["bins"].split(",")))
        self.assertEqual(len(bins), 1025)
        self.assertEqual(bins.index(max(bins)), 256)
        self.b.send("STATUS")
        self.assertIsNotNone(self.b.wait("^STATUS ", 2)[0])
        self.assertFalse(any(line.startswith("SPECTRUM ") for _, line in self.b.lines))

    def test_unsubscribe(self):
        self.tone(3200)
        self.assertIsNotNone(self.a.wait("^SPECTRUM ", 2)[0])
        self.b.send("SPECTRUM ON")
        self.assertIsNotNone(self.b.wait("^OK SPECTRUM ON$", 2)[0])
        self.a.send("SPECTRUM OFF")
        off, _ = self.a.wait("^OK SPECTRUM OFF$", 2)
        self.assertIsNotNone(off)
        self.tone(800)
        self.assertIsNotNone(self.b.wait("^SPECTRUM ", 2)[0])
        # STATUS fences any rows queued for A during the same audio block.
        self.a.send("STATUS")
        self.assertIsNotNone(self.a.wait("^STATUS ", 2)[0])
        self.assertFalse(any(t >= off and line.startswith("SPECTRUM ") for t, line in self.a.lines))


class AlePair:
    """Two ale-link programs (A and B) joined by the relay."""

    def __init__(self, case, snr_db, self_a="TSA", self_b="TSB", seed=1, extra=()):
        base = os.environ.get("TMPDIR") or os.path.join(REPO, ".tmp")
        os.makedirs(base, exist_ok=True)
        self.dir = tempfile.mkdtemp(prefix=f"ale-link-{case}.", dir=base)
        self.case, self.snr_db = case, snr_db
        ports = free_ports(2)
        self.ctl_port = {"a": ports[0], "b": ports[1]}
        self.procs, self.logs = {}, {}
        for name, me in (("a", self_a), ("b", self_b)):
            p = subprocess.Popen([ALE_LINK, "--self", me, "--control", f"127.0.0.1:{self.ctl_port[name]}", "-v",
                                  *extra], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            self.procs[name] = p
            self.logs[name] = LineLog(p.stderr, os.path.join(self.dir, f"ale-{name}.log"))
        pa, pb = self.procs["a"], self.procs["b"]
        self.relay = srelay.StationRelay([(pa.stdout.fileno(), pa.stdin.fileno())],
                                         [(pb.stdout.fileno(), pb.stdin.fileno())], snr_db=snr_db, seed=seed)
        self.relay.start()
        self.ctl = {n: Control(self.ctl_port[n]) for n in ("a", "b")}

    def close(self):
        for c in self.ctl.values():
            c.close()
        codes = {}
        for name, p in self.procs.items():
            p.send_signal(signal.SIGTERM)
            try:
                codes[name] = p.wait(timeout=10)
            except subprocess.TimeoutExpired:
                p.kill()
                codes[name] = p.wait()
        self.relay.stop()
        for p in self.procs.values():
            for f in (p.stdin, p.stdout):
                try:
                    f.close()
                except OSError:
                    pass
        for log in self.logs.values():
            log.close()
        for p in self.procs.values():
            p.stderr.close()
        self.stats = self.relay.stats()
        with open(os.path.join(self.dir, "relay.json"), "w") as f:
            json.dump(self.stats, f, indent=1, default=float)
        return codes


def spans(stats, side, after=0.0):
    """(start, end) of each transmission on the air from `side`, by the relay's keying record."""
    ev = [(t, k) for t, k in stats[side]["key_events"] if t >= after]
    out, start = [], None
    for t, k in ev:
        if k:
            start = t
        elif start is not None:
            out.append((start, t))
            start = None
    return out


def lqa(line, key):
    m = re.search(key + r"=(\d+)/(\d+)", line)
    return (int(m.group(1)), int(m.group(2))) if m else None


def reply_ms(line):
    """A caller's LINKED line: (reply=MS, twr=MS, the unmeasured terms), or None (docs/ale-link.md, "The reply's
    start")."""
    m = re.search(r" reply=(-?\d+(?:\.\d+)?) twr=(\d+(?:\.\d+)?) early=(\S+) unmeasured=(\S+)", line or "")
    return (float(m.group(1)), float(m.group(2)), m.group(4).split(","), m.group(3)) if m else None


class Staller:
    """Stops a station's ale-link (SIGSTOP) for stall_s, once in each frame it sends (each
    'tx start' it logs), delay_s after the relay sees it key; counts the stalls made."""

    def __init__(self, pair, delay_s=0.4, stall_s=0.3):
        self.pair, self.delay_s, self.stall_s = pair, delay_s, stall_s
        self.stalls = {"a": 0, "b": 0}
        self._stop = threading.Event()
        self.threads = [threading.Thread(target=self._run, args=(n,), daemon=True) for n in ("a", "b")]
        for t in self.threads:
            t.start()

    def _run(self, name):
        port = getattr(self.pair.relay, name).ports[0]
        log = self.pair.logs[name]
        seen = 0
        while not self._stop.is_set():
            starts = log.all(r"tx start: ")
            if len(starts) > seen:
                seen = len(starts)
                t_log = starts[-1][0]
                end = time.time() + 2
                on = None
                while on is None and time.time() < end and not self._stop.is_set():
                    ons = [t for t, k in list(port.key_events) if k and t >= t_log - 0.1]
                    on = ons[0] if ons else None
                    time.sleep(0.005)
                if on is not None:
                    time.sleep(max(0.0, on + self.delay_s - time.time()))
                    pid = self.pair.procs[name].pid
                    os.kill(pid, signal.SIGSTOP)
                    time.sleep(self.stall_s)
                    os.kill(pid, signal.SIGCONT)
                    self.stalls[name] += 1
            time.sleep(0.005)

    def stop(self):
        self._stop.set()
        for t in self.threads:
            t.join(timeout=3)


def gap_load_procs(env, cores, load, hostname):
    if "ALE_GAP_LOAD_PROCS" in env:
        return int(env["ALE_GAP_LOAD_PROCS"])
    full = 2 * cores
    if "HARNESS_UNIT_DIR" not in env or hostname.startswith("ondemand-"):
        return full
    # Leave one CPU for the stations and relay, keeping at least one busy loop.
    budget = math.floor(float(env["GALE_LOAD_LIMIT"]) - load - 1)
    return min(full, max(1, budget))


class GapLoadTest(unittest.TestCase):
    def test_gap_load_procs(self):
        env = {"HARNESS_UNIT_DIR": "batch", "GALE_LOAD_LIMIT": "5"}
        self.assertEqual(gap_load_procs(env, 6, 1.25, "saga"), 2)
        self.assertEqual(gap_load_procs(env, 6, 5.1, "saga"), 1)
        self.assertEqual(gap_load_procs({}, 6, 1.25, "desktop"), 12)
        self.assertEqual(gap_load_procs(env, 8, 1.25, "ondemand-1"), 16)
        env["ALE_GAP_LOAD_PROCS"] = "9"
        self.assertEqual(gap_load_procs(env, 6, 1.25, "saga"), 9)


def cpu_load(n):
    """n busy processes (the CPU load generator): plain Python loops, not niced."""
    return [subprocess.Popen([sys.executable, "-I", "-c", "while True: pass"]) for _ in range(n)]


def frame_gaps(pair, side):
    """A station's frames against its keyings in the relay's record: frames logged by its
    ale-link ('tx start', with the length it logged), keyings seen by the relay, and the
    keyings that do not match a frame's length to the relay's 10 ms block (gaps split one
    frame into two keyings, so they show as extra keyings and as short ones)."""
    frames = [float(re.search(r", (\d+) ms:", line).group(1)) / 1000.0
              for _, line in pair.logs[side].all(r"tx start: \d+ words, \d+ ms:")]
    keys = spans(pair.stats, side)
    lengths = sorted(e - s for s, e in keys)
    want = sorted(frames)
    short = sum(1 for x, y in zip(lengths, want) if abs(x - y) > 0.03) if len(lengths) == len(want) else None
    return {"frames": len(frames), "keyings": len(keys), "extra_keyings": len(keys) - len(frames),
            "mismatched_lengths": short, "frame_s": want, "keying_s": [round(x, 3) for x in lengths]}


class AleLinkTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not os.path.exists(ALE_LINK):
            raise unittest.SkipTest(f"{ALE_LINK} not built (cmake --build build --target ale-link)")

    @classmethod
    def tearDownClass(cls):
        if not RESULTS:
            return
        sys.stderr.write("\nale-link pair over the audio path (times in s, from the relay's keying record):\n")
        sys.stderr.write(f"  {'case':<10}{'SNR':>6}{'linked':>8}{'call':>7}{'resp':>7}{'ack':>7}{'turn B':>8}"
                         f"{'turn A':>8}{'B lnk':>7}  LQA A rx/tx, B rx/tx\n")
        for r in RESULTS:
            if r.get("gaps"):
                sys.stderr.write(
                    f"  {r['case']:<10} {r['cycles']} cycles, {r['linked_released']} linked and released; stalls "
                    f"{r['stalls']}; load procs {r['load_procs']}, load average {r['loadavg_1min']}; frames A/B "
                    f"{r['a']['frames']}/{r['b']['frames']}, keyings {r['a']['keyings']}/{r['b']['keyings']}, "
                    f"extra keyings (gaps) {r['a']['extra_keyings']}/{r['b']['extra_keyings']}, lengths not the "
                    f"frame's {r['a']['mismatched_lengths']}/{r['b']['mismatched_lengths']}; late relay blocks "
                    f"{r['late_blocks']}\n")
                continue
            if r.get("absent"):
                sys.stderr.write(f"  {r['case']:<10}{r['snr_db']:>6} FAILED after {r['failed_s']:.2f} s, "
                                 f"{r['calls']} calls, last call end -> FAILED {r['last_call_to_failed_s']:.2f} s: "
                                 f"{r['reason']}\n")
                continue
            sys.stderr.write(
                f"  {r['case']:<10}{r['snr_db']:>6}{r['linked_a_s']:>8.2f}{r['call_s']:>7.2f}{r['resp_s']:>7.2f}"
                f"{r['ack_s']:>7.2f}{r['turn_b_s']:>8.3f}{r['turn_a_s']:>8.3f}{r['linked_b_after_ack_s']:>7.2f}"
                f"  {r['lqa_a_rx']} {r['lqa_a_tx']}, {r['lqa_b_rx']} {r['lqa_b_tx']}\n")
        base = os.environ.get("TMPDIR") or os.path.join(REPO, ".tmp")
        with open(os.path.join(base, "ale-link-results.json"), "w") as f:
            json.dump(RESULTS, f, indent=1, default=float)

    def test_aqc_opt_in_daemon(self):
        pair = AlePair("aqc", 26, extra=("--aqc-resource", "15"))
        try:
            a, b = pair.ctl["a"], pair.ctl["b"]
            a.send("LINK TSB AQC 15 garbage")
            self.assertIsNotNone(a.wait(r"^ERROR .*AQC", 5)[1])
            a.send("LINK TSB AQC 15")
            self.assertIsNotNone(a.wait(r"^LINKED TSB caller .*aqc_resource=15", 20)[1])
            self.assertIsNotNone(b.wait(r"^LINKED TSA called .*aqc_resource=15", 20)[1])
            b.send("CHANNEL-REPLY TSA ACK")
            self.assertIsNotNone(b.wait(r"^ERROR CHANNEL-REPLY has no pending offer", 5)[1])
            a.send("CHANNEL TSB 0 2 USB LSB")
            self.assertIsNotNone(a.wait(r"^ERROR CHANNEL expects ", 5)[1])
            a.send("CHANNEL TSB 1 2 USB LSB")
            self.assertEqual(b.wait(r"^CHANNEL_OFFER ", 10)[1], "CHANNEL_OFFER TSA 1 2 USB LSB")
            b.send("CHANNEL-REPLY TSA ACK")
            self.assertEqual(a.wait(r"^CHANNEL_RESULT ", 5)[1], "CHANNEL_RESULT TSB accepted")

            since = time.time()
            a.send("CHANNEL TSB 1 2 USB LSB")
            _, offered = b.wait(r"^CHANNEL_OFFER ", 10, after=since)
            self.assertEqual(offered, "CHANNEL_OFFER TSA 1 2 USB LSB")
            b.send("CHANNEL-REPLY TSA ACK")
            self.assertEqual(a.wait(r"^CHANNEL_RESULT ", 5, after=since)[1], "CHANNEL_RESULT TSB accepted")

            a.send("RELEASE TSB")
            self.assertIsNotNone(a.wait(r"^UNLINKED TSB released", 10)[1])
            self.assertIsNotNone(b.wait(r"^UNLINKED TSA .*AQC INLINK", 10)[1])

            since = time.time()
            b.send("LINK TSA")
            _, local = b.wait(r"^LINKED TSA caller ", 20, after=since)
            _, remote = a.wait(r"^LINKED TSB called ", 20, after=since)
            self.assertIsNotNone(local)
            self.assertIsNotNone(remote)
            self.assertNotIn("aqc_resource", local)
            self.assertNotIn("aqc_resource", remote)
        finally:
            pair.close()
        called_log = pathlib.Path(pair.dir, "ale-b.log").read_text()
        offers = [line.split("CHANNEL_OFFER ", 1)[1] for line in called_log.splitlines() if "CHANNEL_OFFER " in line]
        self.assertTrue(offers == ["peer_length=3"] * 2)

    def test_individual_lqa_poll(self):
        pair = AlePair("lqa-poll", 26, extra=("--lqa-poll",))
        try:
            a, b = pair.ctl["a"], pair.ctl["b"]
            a.send("POLL TSB AMD NO")
            self.assertIsNotNone(a.wait(r"^ERROR .*POLL", 5)[1])
            a.send("POLL TSB")
            self.assertIsNotNone(a.wait(r"^POLLED TSB caller rx=0/\d+ tx=0/\d+$", 20)[1])
            self.assertIsNotNone(b.wait(r"^POLLED TSA called rx=0/\d+ tx=0/\d+$", 20)[1])
            for ctl in (a, b):
                since = time.time()
                ctl.send("STATUS")
                self.assertEqual(ctl.wait(r"^STATUS ", 5, after=since)[1], "STATUS available links=-")
        finally:
            pair.close()

    def test_link_and_release(self):
        for case, snr in CASES:
            with self.subTest(case=case):
                self._link(case, snr)

    def test_radio_head_self_transmit_noise_does_not_delay_hold(self):
        port, = free_ports(1)
        rng = random.Random(120)

        def noise(peak, seconds):
            samples = [rng.choice((-1, 1)) * rng.randint(10, peak) for _ in range(8000 * seconds)]
            return struct.pack(f"<{len(samples)}h", *samples)

        with subprocess.Popen([ALE_LINK, "--self", "TSA", "--rate", "8000", "--control", f"127.0.0.1:{port}"],
                              stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL) as proc:
            control = Control(port)
            try:
                def sync(command=""):
                    start = time.time()
                    control.send(f"{command}\nSTATUS" if command else "STATUS")
                    _, status = control.wait(r"^STATUS ", 2, after=start)
                    self.assertIsNotNone(status)
                    return status

                proc.stdin.write(noise(520, 3))
                proc.stdin.flush()
                sync("LOCAL-TX ON")
                proc.stdin.write(noise(160, 3))
                proc.stdin.flush()
                sync()
                sync("LOCAL-TX OFF")
                proc.stdin.write(noise(520, 1))
                proc.stdin.flush()
                sync()
                # Keep feeding the channel so a false busy indication cannot expire
                # just because the bench stopped sending audio.
                block = noise(520, 1)[:1600]
                stop = threading.Event()

                def feed_channel():
                    while not stop.is_set():
                        proc.stdin.write(block)
                        proc.stdin.flush()
                        stop.wait(0.1)

                # The last quiet block predates HOLD. A TWAS could already be
                # starting in the next one, so don't grant on that stale reading.
                start = time.time()
                self.assertIn("hold-asked wait=audio", sync("HOLD"))
                feed = threading.Thread(target=feed_channel)
                feed.start()
                try:
                    _, result = control.wait(r"^HELD$", 1, after=start)
                finally:
                    stop.set()
                    feed.join()
                self.assertEqual(result, "HELD")
            finally:
                control.close()
                proc.terminate()

    def _link(self, case, snr):
        pair = AlePair(case, snr)
        try:
            time.sleep(2.5)  # both listen first (listen before transmit, 2 s)
            t0 = time.time()
            pair.ctl["a"].send("LINK TSB")
            ta, la = pair.ctl["a"].wait(r"^(LINKED|FAILED) TSB", 30, after=t0)
            tb, lb = pair.ctl["b"].wait(r"^(LINKED|FAILED) TSA", 10, after=t0)
            tc, lc = pair.ctl["b"].wait(r"^CALLED TSA", 0.1, after=t0)
            time.sleep(1.0)
            t1 = time.time()
            pair.ctl["a"].send("RELEASE TSB")
            ua, ula = pair.ctl["a"].wait(r"^UNLINKED TSB", 10, after=t1)
            ub, ulb = pair.ctl["b"].wait(r"^UNLINKED TSA", 10, after=t1)
            time.sleep(0.5)
        finally:
            codes = pair.close()
        where = f"{case} ({pair.dir})"
        self.assertEqual(codes, {"a": 0, "b": 0}, f"{where}: clean exits")
        self.assertIsNotNone(la, f"{where}: A answered")
        self.assertTrue(la.startswith("LINKED TSB caller"), f"{where}: A linked as caller: {la}")
        self.assertIsNotNone(lb, f"{where}: B answered")
        self.assertTrue(lb.startswith("LINKED TSA called"), f"{where}: B linked as called: {lb}")
        self.assertEqual(ula, "UNLINKED TSB released", where)
        self.assertEqual(ulb, "UNLINKED TSA terminated by peer (TWAS)", where)
        st = pair.stats
        sa, sb = spans(st, "a", t0), spans(st, "b", t0)
        self.assertGreaterEqual(len(sa), 3, f"{where}: call, ack and TWAS from A")
        self.assertGreaterEqual(len(sb), 1, f"{where}: response from B")
        call, ack, twas = sa[0], sa[1], sa[2]
        resp = sb[0]
        # B's CALLED names the call's end as B decoded it (docs/ale-link.md, "The answer's timing"): after the relay
        # ended the call, by the relay's 10 ms block, B's decoder chunk and commit, and the pipe; before CALLED itself.
        m = re.fullmatch(r"CALLED TSA to=TSB end=(\d+\.\d{3})", lc or "")
        self.assertIsNotNone(m, f"{where}: B's CALLED carries end=: {lc}")
        self.assertTrue(call[1] - 0.005 <= float(m.group(1)) <= min(call[1] + 0.1, tc),
                        f"{where}: B decoded the call's end {float(m.group(1)) - call[1]:+.3f} s after the relay ended it")
        r = {"case": case, "snr_db": snr, "measured_snr_db": st["b"].get("measured_snr_db"),
             "linked_a_s": ta - t0, "linked_b_s": tb - t0,
             "call_s": call[1] - call[0], "resp_s": resp[1] - resp[0], "ack_s": ack[1] - ack[0],
             "twas_s": twas[1] - twas[0],
             "request_to_call_s": call[0] - t0,
             "turn_b_s": resp[0] - call[1], "turn_a_s": ack[0] - resp[1],
             "linked_b_after_ack_s": tb - ack[1], "linked_a_after_ack_s": ta - ack[1],
             "release_to_unlinked_b_s": ub - t1,
             "lqa_a_rx": lqa(la, "rx"), "lqa_a_tx": lqa(la, "tx"), "lqa_b_rx": lqa(lb, "rx"), "lqa_b_tx": lqa(lb, "tx"),
             "reply_a": reply_ms(la), "reply_b": reply_ms(lb),
             "deaf_blocks": st["a"]["deaf_blocks"] + st["b"]["deaf_blocks"], "late_blocks": st["late_blocks"],
             "dir": pair.dir}
        RESULTS.append(r)
        # 141 Annex B: the reply starts within Twr of the end of the frame it answers; 10 Tw
        # (1.307 s) is the largest value Annex B gives. The relay's 10 ms blocks set the floor.
        self.assertLessEqual(r["turn_b_s"], 10 * TW + 0.02, f"{where}: B's response within Twr")
        self.assertLessEqual(r["turn_a_s"], 10 * TW + 0.02, f"{where}: A's acknowledgment within Twr")
        # The call, the response and the acknowledgment are four words each (LQA in all three).
        for k in ("call_s", "resp_s", "ack_s"):
            self.assertAlmostEqual(r[k], 4 * TRW, delta=0.03, msg=f"{where}: {k} is four words")
        for k in ("lqa_a_rx", "lqa_a_tx", "lqa_b_rx", "lqa_b_tx"):
            self.assertIsNotNone(r[k], f"{where}: {k}")
            self.assertNotEqual(r[k], (31, 31), f"{where}: {k} measured")
        # The reply's start as A reports it, against the relay's keying record: the relay's 10 ms blocks, the
        # decoder's 10 ms chunks, and the 30 ms out-latency A takes for its pipe's tail (the relay holds up to 20).
        self.assertIsNotNone(r["reply_a"], f"{where}: A's LINKED carries the reply's start: {la}")
        self.assertIsNone(r["reply_b"], f"{where}: B's LINKED (called) carries none: {lb}")
        rep, twr, terms, early = r["reply_a"]
        sys.stderr.write(f"  {case}: A's reply start {rep:.1f} ms (Twr {twr:.1f}; not in it: {','.join(terms)}); "
                         f"the relay's {r['turn_b_s'] * 1000:.1f} ms\n")
        self.assertAlmostEqual(twr, 10 * TW * 1000, delta=0.06, msg=where)
        # On stdout the call's end is the pipe's estimate, not a player's: the start can read early, unbounded.
        self.assertEqual((terms[:2], early), (["rx_path", "tx_tail"], "unbounded"), where)
        if "first_word_lost" not in terms:
            self.assertAlmostEqual(rep / 1000, r["turn_b_s"], delta=0.04, msg=f"{where}: A's reply start against the relay")

    def _cycles(self, pair, n, where):
        """n link-and-release cycles, A calling B; returns how many linked and released."""
        ok = 0
        for i in range(n):
            time.sleep(2.5)
            t0 = time.time()
            pair.ctl["a"].send("LINK TSB")
            ta, la = pair.ctl["a"].wait(r"^(LINKED|FAILED) TSB", 40, after=t0)
            tb, lb = pair.ctl["b"].wait(r"^(LINKED|FAILED) TSA", 10, after=t0)
            time.sleep(0.5)
            t1 = time.time()
            pair.ctl["a"].send("RELEASE TSB")
            ua, ula = pair.ctl["a"].wait(r"^UNLINKED TSB", 15, after=t1)
            ub, ulb = pair.ctl["b"].wait(r"^UNLINKED TSA", 15, after=t1)
            if (la or "").startswith("LINKED") and (lb or "").startswith("LINKED") and \
                    ula == "UNLINKED TSB released" and ulb == "UNLINKED TSA terminated by peer (TWAS)":
                ok += 1
        return ok

    def test_audio_gaps(self):
        stall_ms = float(os.environ.get("ALE_GAP_STALL_MS", "300"))
        cycles = int(os.environ.get("ALE_GAP_CYCLES", "5"))
        for case in [c for c in os.environ.get("ALE_GAP_CASES", "stall,load").split(",") if c]:
            with self.subTest(case=case):
                pair = AlePair(f"gaps-{case}", 10.0)
                staller, hogs, load = None, [], None
                try:
                    if case == "stall":
                        staller = Staller(pair, stall_s=stall_ms / 1000.0)
                        n = 3
                    else:
                        nload = gap_load_procs(os.environ, os.cpu_count() or 2, os.getloadavg()[0],
                                               socket.gethostname())
                        print(f"gaps-load: {nload} busy processes", flush=True)
                        hogs = cpu_load(nload)
                        n = cycles
                    ok = self._cycles(pair, n, case)
                    load = os.getloadavg()[0]
                finally:
                    if staller:
                        staller.stop()
                    for h in hogs:
                        h.kill()
                        h.wait()
                    codes = pair.close()
                where = f"gaps-{case} ({pair.dir})"
                ga, gb = frame_gaps(pair, "a"), frame_gaps(pair, "b")
                r = {"case": f"gaps-{case}", "snr_db": 10.0, "gaps": True, "cycles": n, "linked_released": ok,
                     "stalls": staller.stalls if staller else None, "stall_ms": stall_ms if staller else None,
                     "load_procs": len(hogs), "loadavg_1min": load, "a": ga, "b": gb,
                     "late_blocks": pair.stats["late_blocks"], "dir": pair.dir}
                RESULTS.append(r)
                self.assertEqual(codes, {"a": 0, "b": 0}, f"{where}: clean exits")
                if staller:
                    self.assertGreater(sum(staller.stalls.values()), 0, f"{where}: a transmission was stalled")
                self.assertEqual(ga["extra_keyings"] + gb["extra_keyings"], 0, f"{where}: a frame's audio broke: {ga} {gb}")
                self.assertEqual((ga["mismatched_lengths"] or 0) + (gb["mismatched_lengths"] or 0), 0,
                                 f"{where}: a keying's length is not its frame's: {ga} {gb}")
                self.assertEqual(ok, n, f"{where}: every cycle linked and released")

    def test_absent(self):
        pair = AlePair("absent", 10.0, self_b="TSC")
        try:
            time.sleep(2.5)
            t0 = time.time()
            pair.ctl["a"].send("LINK TSB")
            ta, la = pair.ctl["a"].wait(r"^(LINKED|FAILED) TSB", 40, after=t0)
            time.sleep(0.5)
            called_b = pair.ctl["b"].wait(r"^CALLED", 0.1)[1]
        finally:
            codes = pair.close()
        where = f"absent ({pair.dir})"
        self.assertEqual(codes, {"a": 0, "b": 0}, f"{where}: clean exits")
        self.assertIsNotNone(la, f"{where}: A reported")
        self.assertEqual(la, "FAILED TSB no response (2 calls)", where)
        self.assertIsNone(called_b, f"{where}: the far station did not answer a call not to it")
        sa, sb = spans(pair.stats, "a", t0), spans(pair.stats, "b", t0)
        self.assertEqual(len(sa), 2, f"{where}: two calls")
        self.assertEqual(len(sb), 0, f"{where}: the far station never keyed")
        RESULTS.append({"case": "absent", "snr_db": 10.0, "absent": True, "failed_s": ta - t0, "calls": len(sa),
                        "last_call_to_failed_s": ta - sa[-1][1], "reason": la, "dir": pair.dir})


class TxDirTest(unittest.TestCase):
    """--tx-dir (docs/ale-link.md, "Under the station controller"): each frame is a WAV in the
    directory, announced as TX N STATE PEER FILE MS and never written to stdout. TXFAIL fails the
    handshake at once with the controller's reason; TXDONE ends the frame; an answer naming
    another frame is an error. One ale-link, no far station, its receive input open and silent."""

    @classmethod
    def setUpClass(cls):
        if not os.path.exists(ALE_LINK):
            raise unittest.SkipTest(f"{ALE_LINK} not built (cmake --build build --target ale-link)")

    def setUp(self):
        base = os.environ.get("TMPDIR") or os.path.join(REPO, ".tmp")
        os.makedirs(base, exist_ok=True)
        self.d = tempfile.mkdtemp(prefix="ale-txdir.", dir=base)
        self.txdir = os.path.join(self.d, "out")
        os.makedirs(self.txdir)
        (port,) = free_ports(1)
        self.out = open(os.path.join(self.d, "stdout.raw"), "wb")
        self.p = subprocess.Popen([ALE_LINK, "--self", "TSA", "--control", f"127.0.0.1:{port}", "--tx-dir", self.txdir,
                                   "--retry-jitter-ms", "0", "--tx-wait-ms", "3000"],
                                  stdin=subprocess.PIPE, stdout=self.out, stderr=subprocess.PIPE)
        self.log = LineLog(self.p.stderr, os.path.join(self.d, "ale-link.log"))
        self.c = Control(port)

    def tearDown(self):
        self.c.close()
        self.p.send_signal(signal.SIGTERM)
        try:
            self.p.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.p.kill()
        self.p.stdin.close()
        self.log.close()
        self.p.stderr.close()
        self.out.close()
        import shutil
        shutil.rmtree(self.d, ignore_errors=True)

    def tx(self, after, timeout=8):
        t, line = self.c.wait(r"^TX \d+ ", timeout, after)
        self.assertIsNotNone(line, "a frame is announced")
        f = line.split()
        # at=S: when ale-link announced it, on the wall clock (docs/ale-link.md, "The answer's timing")
        self.assertEqual(len(f), 7, line)
        self.assertTrue(f[6].startswith("at="), line)
        at = float(f[6][3:])
        self.assertTrue(after - 0.01 <= at <= t + 0.01, f"announced at {at}, between {after} and {t}")
        return t, {"n": f[1], "state": f[2], "peer": f[3], "file": f[4], "ms": float(f[5]), "at": at}

    def test_collective_commands(self):
        # A.5.5.4.3.1-.2, .4-.5 and Table A-XV. Two scan words, twice
        # the address list, LQA except AllCall, and one conclusion.
        for target, words in (("AAA,BBB", 8), ("@?@", 5), ("@@?", 6)):
            start = time.time()
            self.c.send(f"LINK {target} SCAN 784")
            _, fr = self.tx(start)
            self.assertEqual((fr["state"], fr["peer"]), ("calling", target))
            self.assertAlmostEqual(fr["ms"], words * 392, delta=1)
            self.c.send(f"TXFAIL {fr['n']} test")
            self.assertIsNotNone(self.c.wait(r"^FAILED ", 3, start)[1])

    def test_frames_go_to_the_controller(self):
        import wave
        t0 = time.time()
        self.c.send("LINK TSB")
        t1, fr = self.tx(t0)
        self.assertEqual((fr["n"], fr["state"], fr["peer"]), ("1", "calling", "TSB"))
        self.assertGreaterEqual(t1 - t0, 1.9, "listen before transmit (Twt) first")
        self.assertEqual(os.path.dirname(fr["file"]), self.txdir)
        with wave.open(fr["file"]) as w:
            self.assertEqual((w.getnchannels(), w.getsampwidth(), w.getframerate()), (1, 2, 48000))
            self.assertAlmostEqual(w.getnframes() / 48.0, fr["ms"], delta=1)
        self.assertAlmostEqual(fr["ms"], 1568, delta=2, msg="four words: TO, TO, CMD LQA, TIS")
        self.c.send("TXDONE 7")
        self.assertIsNotNone(self.c.wait(r"^ERROR no frame 7 waits", 3, t1)[1])
        self.c.send("TXFAIL 1 EMCON is on")
        _, line = self.c.wait(r"^FAILED TSB", 3, t1)
        self.assertEqual(line, "FAILED TSB not keyed: EMCON is on")
        # Keyed this time: the call ends at TXDONE, then the wait for a reply, then the second call.
        t2 = time.time()
        self.c.send("LINK TSB")
        _, fr2 = self.tx(t2)
        self.assertEqual((fr2["n"], fr2["state"]), ("2", "calling"))
        td = time.time()
        self.c.send("TXDONE 2")
        t3, fr3 = self.tx(td, timeout=12)
        self.assertEqual((fr3["n"], fr3["state"]), ("3", "calling"))
        self.assertGreaterEqual(t3 - td, 2.2, "Twr + Tdrw + allowance from the TXDONE, then Twt")
        self.c.send("TXDONE 3")
        _, line = self.c.wait(r"^FAILED TSB", 6, t3)
        self.assertEqual(line, "FAILED TSB no response (2 calls)")
        # A frame never answered is taken as not keyed after its length plus --tx-wait-ms.
        t4 = time.time()
        self.c.send("LINK TSB")
        t5, fr4 = self.tx(t4)
        _, line = self.c.wait(r"^FAILED TSB", 8, t5)
        self.assertEqual(line, "FAILED TSB not keyed: the station controller did not answer")
        self.assertGreaterEqual(time.time() - t5, 4.4, "1.57 s and the 3 s wait")
        self.out.flush()
        self.assertEqual(os.path.getsize(self.out.name), 0, "nothing on stdout")


class FeedStallTest(unittest.TestCase):
    """A stall in the receive feed, upstream of ale-link, inside a frame (docs/ale-link.md, "The protocol
    as built", "A frame's end"): the feed stops inside a word and later delivers what it held at once, as a
    station's receive path does when its process is held (a CPU quota's throttle, a busy host). ale-link
    keeps running. A frame is over when its audio has gone Tlww plus the end allowance past its last word,
    not when the clock has: so the frame is read whole, as one frame. Before, the clock ended it at the
    stall and the rest was read as a second frame (a response read so lost its first words, and its start
    read late by Trw a word)."""

    RATE = 48000
    CHUNK_S = 0.02
    STALL_AT_S = TRW + 0.2   # inside the second word: the first word is heard, the second is not
    STALL_S = 0.6            # longer than Tlww plus the end allowance (0.542 s) less 0.2 s, by 0.258 s

    @classmethod
    def setUpClass(cls):
        if not os.path.exists(ALE_LINK):
            raise unittest.SkipTest(f"{ALE_LINK} not built (cmake --build build --target ale-link)")

    def setUp(self):
        base = os.environ.get("TMPDIR") or os.path.join(REPO, ".tmp")
        os.makedirs(base, exist_ok=True)
        self.d = tempfile.mkdtemp(prefix="ale-stall.", dir=base)
        self.procs = []

    def tearDown(self):
        for p, log in self.procs:
            if p.poll() is None:
                p.send_signal(signal.SIGTERM)
                try:
                    p.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    p.kill()
            if p.stdin:
                try:
                    p.stdin.close()
                except OSError:
                    pass
            log.close()
            p.stderr.close()
        import shutil
        shutil.rmtree(self.d, ignore_errors=True)

    def start(self, name, args):
        out = open(os.path.join(self.d, f"{name}.out"), "wb")
        p = subprocess.Popen([ALE_LINK] + args, stdin=subprocess.PIPE, stdout=out, stderr=subprocess.PIPE)
        out.close()
        log = LineLog(p.stderr, os.path.join(self.d, f"{name}.log"))
        self.procs.append((p, log))
        return p, log

    def call_frame(self):
        """A's call to TSB (TO, TO, CMD LQA, TIS), as 48 kHz samples, from ale-link's own --tx-dir."""
        import wave
        txdir = os.path.join(self.d, "out")
        os.makedirs(txdir)
        (port,) = free_ports(1)
        self.start("a", ["--self", "TSA", "--control", f"127.0.0.1:{port}", "--tx-dir", txdir,
                         "--retry-jitter-ms", "0"])
        c = Control(port)
        try:
            c.send("LINK TSB")
            _, line = c.wait(r"^TX \d+ ", 8)
            self.assertIsNotNone(line, "A's call is announced")
            with wave.open(line.split()[4]) as w:
                self.assertEqual((w.getnchannels(), w.getsampwidth(), w.getframerate()), (1, 2, self.RATE))
                pcm = w.readframes(w.getnframes())
            c.send(f"TXFAIL {line.split()[1]} test")
        finally:
            c.close()
        self.assertAlmostEqual(len(pcm) / 2 / self.RATE, 4 * TRW, delta=0.002, msg="four words")
        return pcm

    def test_a_frame_is_read_whole_across_a_feed_stall(self):
        import random
        frame = self.call_frame()
        rnd = random.Random(7)
        noise = lambda s: b"".join(int(rnd.gauss(0, 30)).to_bytes(2, "little", signed=True)  # noqa: E731
                                   for _ in range(int(s * self.RATE)))
        lead, tail = noise(1.0), noise(2.0)
        audio = lead + frame + tail
        stall_at = len(lead) + int(self.STALL_AT_S * self.RATE) * 2
        (port,) = free_ports(1)
        p, log = self.start("b", ["--self", "TSB", "--control", f"127.0.0.1:{port}"])
        step = int(self.CHUNK_S * self.RATE) * 2
        t0 = time.monotonic()
        stalled = False
        off = 0
        while off < len(audio):
            if not stalled and off >= stall_at:
                # The feed holds its audio: ale-link hears nothing and its clock runs on.
                stalled = True
                time.sleep(self.STALL_S)
            # Everything due by now, in one write: after the stall, all the feed held, at once.
            due = min(len(audio), max(off + step, int((time.monotonic() - t0) * self.RATE) * 2))
            if not stalled:
                due = min(due, stall_at) if off < stall_at else due
            time.sleep(max(0.0, t0 + due / 2 / self.RATE - time.monotonic()))
            p.stdin.write(audio[off:due])
            p.stdin.flush()
            off = due
        end = time.time() + 3
        while time.time() < end and not log.all(r"\d frame from TSA: "):
            time.sleep(0.05)
        frames = [re.sub(r"^ale-link: [\d.]+ ", "", line) for _, line in log.all(r"\d frame from ")]
        self.assertTrue(stalled)
        self.assertEqual(len(frames), 1, f"one frame, read whole across the stall: {frames}")
        self.assertRegex(frames[0], r"^frame from TSA: to=TSB tis=TSA words=4/4 ")


if __name__ == "__main__":
    unittest.main(verbosity=2)
