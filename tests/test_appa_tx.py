# SPDX-License-Identifier: GPL-3.0-or-later
"""tools/appa_tx.py: the Appendix A transmit DTE, and the loopback gate.

  python3 -I tests/test_appa_tx.py                       the DTE against a fake Appendix A modem (T0)
  python3 -I tests/test_appa_tx.py --modem-bin DIR       and the loopback gate (T1): DIR or DIR/bin holds m110_lan

The loopback gate: a transmit-only m110_lan, started from appa_tx.modem_argv as the unit starts it,
makes each frame's transmission through AppaTx. Each WAV is read as gale-key reads a burst, then fed,
with silence around it, to the existing Appendix A receiver as the station runs it: live_110a's Modem
(m110_lan --rx-in - --rx-fast) and live_110a's Dte. Every frame must come back as exactly one
reception whose bytes are exactly the bytes sent. A modem that cannot be found fails the run; it is
never skipped. The exit code is the result.

Scratch goes under APPA_TX_WORK, default tests/.appa-tx-work, never /tmp; it is removed on a pass.
"""
import array
import contextlib
import hashlib
import json
import math
import os
import random
import select
import shutil
import socket
import struct
import sys
import tempfile
import threading
import time
import unittest
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(HERE, "..", "tools")
sys.path.insert(0, HERE)
sys.path.insert(0, TOOLS)
from socket_scratch import socket_scratch  # noqa: E402
import appa_tx as A  # noqa: E402
import live_110a as la  # noqa: E402

MODEM_BIN = None   # --modem-bin, taken from argv before unittest sees it
WORK = os.environ.get("APPA_TX_WORK") or os.path.join(HERE, ".appa-tx-work")


def tx_status(state):
    return la.appa_packet(la.T_DATA, bytes((la.C_TX_STATUS, state)) + struct.pack("!IIII", 1 << 20, 0, 0, 0))


def burst_wav(path, n=4800, amp=7000):
    """A stand-in for the modem's audio: lead zeros, a tone, tail zeros; mono 16-bit 48 kHz."""
    x = [0] * 960 + [int(amp * math.sin(2 * math.pi * 1800 * i / 48000)) for i in range(n)] + [0] * 960
    with wave.open(path + ".part", "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(48000)
        w.writeframes(struct.pack("<%dh" % len(x), *x))
    os.replace(path + ".part", path)


class FakeModem:
    """The modem side of A.5.1, enough to drive AppaTx: the handshake, ARM, data, START and FLUSHED.
    Each behaviour a test needs is a constructor argument."""

    def __init__(self, spool, setup=(600, 360), first_state=1, nak=None, close_on=None, starts_ignored=0,
                 flush=True, write_audio=True):
        self.spool, self.setup, self.first_state = spool, setup, first_state
        self.nak, self.close_on, self.starts_ignored = nak, close_on, starts_ignored
        self.flush, self.write_audio = flush, write_audio
        self.events, self.data, self.orders, self.ids = [], b"", [], []
        self.spool_at_arm = None
        self.start_times = []
        self.srv = socket.socket()
        self.srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.srv.bind(("127.0.0.1", 0))
        self.srv.listen(4)
        self.port = self.srv.getsockname()[1]
        self.stop = False
        self.t = threading.Thread(target=self._run, daemon=True)
        self.t.start()

    def close(self):
        self.stop = True
        self.srv.close()
        self.t.join(5)

    def _run(self):
        self.srv.settimeout(0.1)        # close() does not wake a blocked accept(): poll for stop
        while not self.stop:
            try:
                c, _ = self.srv.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            c.settimeout(None)
            try:
                self._session(c)
            except OSError:
                pass
            finally:
                c.close()

    def _packets(self, c, ps):
        while True:
            pk = ps.take()
            if pk is not None:
                return pk
            r, _, _ = select.select([c], [], [], 10)
            if not r:
                raise OSError("fake modem: nothing from the DTE in 10 s")
            b = c.recv(65536)
            if not b:
                raise OSError("fake modem: DTE closed")
            ps.feed(b)

    def _session(self, c):
        ps = la.AppaParser()
        c.sendall(la.appa_packet(la.T_CONNECT, bytes((la.APPA_VERSION,))))
        got_connect = got_ack = False
        while not (got_connect and got_ack):
            t, p = self._packets(c, ps)
            if t == la.T_CONNECT:
                got_connect = True
                c.sendall(la.appa_packet(la.T_CONNECT_ACK, bytes((la.APPA_VERSION,))))
            elif t == la.T_CONNECT_ACK:
                got_ack = True
        c.sendall(la.appa_packet(la.T_DATA, bytes((la.C_PROBE,))))
        while True:
            t, p = self._packets(c, ps)
            if t == la.T_DATA and p == bytes((la.C_PROBE,)):
                break
        c.sendall(la.appa_packet(la.T_DATA, bytes((la.C_INIT_SETUP,)) + struct.pack("!III", 0, 100, 5000) + bytes((0, 3, 0, 0, 1))))
        c.sendall(la.appa_packet(la.T_DATA, bytes((la.C_TX_SETUP,)) + struct.pack("!II", *self.setup)))
        c.sendall(tx_status(self.first_state))
        c.sendall(la.appa_packet(la.T_DATA, bytes((la.C_CARRIER, 0)) + struct.pack("!II", *self.setup)))
        last = started = False
        starts = 0
        while True:
            t, p = self._packets(c, ps)
            if t != la.T_DATA or not p:
                continue
            cmd = p[0]
            self.events.append(cmd)
            if cmd == A.C_ARM:
                self.spool_at_arm = os.path.exists(self.spool)
                c.sendall(tx_status(A.S_ARMED_READY))
            elif cmd == la.C_DATA_TRANSFER:
                if self.close_on == "data":
                    return
                if self.nak is not None:
                    c.sendall(la.appa_packet(la.T_DATA, bytes((A.C_NAK, self.nak)) + p[2:14]))
                    continue
                self.orders.append(p[1])
                self.ids.append(p[2:14])
                self.data += p[14:]
                last = p[1] in (la.ORDER_FIRST_AND_LAST, la.ORDER_LAST)
                c.sendall(tx_status(A.S_ARMED_READY))
            elif cmd == A.C_START:
                starts += 1
                self.start_times.append(time.monotonic())
                if starts <= self.starts_ignored or started:
                    c.sendall(tx_status(A.S_ARMED_READY) if not started else tx_status(A.S_STARTED))
                    continue
                started = True
                c.sendall(tx_status(A.S_STARTED))
                if last:
                    c.sendall(tx_status(A.S_DRAINING_OK))
                    if not self.flush:
                        continue
                    if self.write_audio:
                        burst_wav(self.spool)
                    c.sendall(tx_status(A.S_FLUSHED))


class DteTest(unittest.TestCase):
    """AppaTx against the fake modem: what it sends, in what order, and every way it refuses."""

    def setUp(self):
        self.d = os.path.join(WORK, "unit", self.id().rsplit(".", 1)[-1])
        shutil.rmtree(self.d, ignore_errors=True)
        os.makedirs(self.d)
        self.spool = os.path.join(self.d, "spool.wav")
        self.wav = os.path.join(self.d, "burst.wav")
        self.m = None

    def tearDown(self):
        if self.m:
            self.m.close()
        shutil.rmtree(self.d, ignore_errors=True)

    def modem(self, **kw):
        self.m = FakeModem(self.spool, **kw)
        return A.AppaTx(self.m.port, self.spool)

    def test_one_packet_transmission_in_figure_a9_order(self):
        tx = self.modem()
        t = tx.send(b"hello", self.wav, 10)
        self.assertEqual(self.m.events, [A.C_ARM, la.C_DATA_TRANSFER, A.C_START])
        self.assertEqual(self.m.orders, [la.ORDER_FIRST_AND_LAST])
        self.assertEqual(self.m.data, b"hello")
        self.assertEqual((t.nbytes, t.rate, t.bf, t.mode), (5, 600, 360, "600S"))
        self.assertAlmostEqual(t.seconds, (960 * 2 + 4800) / 48000)
        with open(self.wav, "rb") as f:
            self.assertEqual(hashlib.sha256(f.read()).hexdigest(), t.sha256)
        self.assertFalse(os.path.exists(self.spool), "the spool is cleared after the hand-off")
        self.assertIsNotNone(t.ready_utc)

    def test_split_at_4072_first_continuation_last(self):
        tx = self.modem()
        data = bytes(random.Random(7).getrandbits(8) for _ in range(2 * 4072 + 1))
        tx.send(data, self.wav, 10)
        self.assertEqual(self.m.orders, [la.ORDER_FIRST_ONLY, la.ORDER_CONT, la.ORDER_LAST])
        self.assertEqual(self.m.data, data)
        self.assertEqual(len(set(self.m.ids)), 3, "every Data Transfer packet has its own ID (A.5.1.1.5.2)")

    def test_two_packets_first_only_then_last(self):
        tx = self.modem()
        tx.send(b"x" * 4073, self.wav, 10)
        self.assertEqual(self.m.orders, [la.ORDER_FIRST_ONLY, la.ORDER_LAST])

    def test_start_repeated_every_half_second_until_started(self):
        tx = self.modem(starts_ignored=2)
        tx.send(b"abc", self.wav, 10)
        st = self.m.start_times
        self.assertEqual(len(st), 3)
        for a, b in zip(st, st[1:]):
            self.assertGreaterEqual(b - a, 0.45)
            self.assertLess(b - a, 1.0)

    def test_peak_scaled_to_gale_tx_level(self):
        tx = self.modem()
        tx.send(b"abc", self.wav, 10)
        x = A.wav_pcm(self.wav)
        self.assertEqual(max(abs(v) for v in x), round(10 ** (-6 / 20) * 32767))
        self.assertEqual(list(x[:960]), [0] * 960, "the lead silence is kept")

    def test_unit_feedback_attenuates_before_hashing(self):
        self.m = FakeModem(self.spool)
        conf = {"appa-tx": f"127.0.0.1:{self.m.port}", "appa-tx-spool": self.spool, "unit-gain-db": -2}
        t = A.build_burst(b"from conf", self.wav, conf)
        self.assertEqual(max(map(abs, A.wav_pcm(t.wav))), round(10 ** (-8 / 20) * 32767))
        with open(t.wav, "rb") as f:
            self.assertEqual(t.sha256, hashlib.sha256(f.read()).hexdigest())

    def test_stale_spool_removed_before_arm(self):
        burst_wav(self.spool)
        tx = self.modem()
        tx.send(b"abc", self.wav, 10)
        self.assertFalse(self.m.spool_at_arm)

    def test_nak_refuses(self):
        tx = self.modem(nak=2)
        with self.assertRaisesRegex(A.AppaTxError, "MISSING FIRST PACKET"):
            tx.send(b"abc", self.wav, 5)
        self.assertFalse(os.path.exists(self.wav))

    def test_modem_closing_refuses(self):
        tx = self.modem(close_on="data")
        with self.assertRaisesRegex(A.AppaTxError, "closed the connection"):
            tx.send(b"abc", self.wav, 5)

    def test_no_flushed_times_out(self):
        tx = self.modem(flush=False)
        t0 = time.monotonic()
        with self.assertRaisesRegex(A.AppaTxError, "timed out waiting for FLUSHED"):
            tx.send(b"abc", self.wav, 1.5)
        self.assertLess(time.monotonic() - t0, 3)

    def test_flushed_without_audio_refuses(self):
        tx = self.modem(write_audio=False)
        with self.assertRaisesRegex(A.AppaTxError, "wrote no audio"):
            tx.send(b"abc", self.wav, 5)
        self.assertFalse(os.path.exists(self.wav))

    def test_other_mode_refused_before_arm(self):
        tx = self.modem(setup=(2400, 1440))
        with self.assertRaisesRegex(A.AppaTxError, "set for 2400 bps"):
            tx.send(b"abc", self.wav, 5)
        self.assertNotIn(A.C_ARM, self.m.events)

    def test_busy_transmitter_refused(self):
        tx = self.modem(first_state=A.S_STARTED)
        with self.assertRaisesRegex(A.AppaTxError, "not idle"):
            tx.send(b"abc", self.wav, 5)

    def test_nothing_listening(self):
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
        s.close()
        with self.assertRaisesRegex(A.AppaTxError, "does not answer"):
            A.AppaTx(port, self.spool).send(b"abc", self.wav, 2)

    def test_refusals_before_any_socket(self):
        with self.assertRaisesRegex(A.AppaTxError, "empty"):
            A.AppaTx(1, self.spool).send(b"", self.wav)
        with self.assertRaisesRegex(A.AppaTxError, "127.0.0.1 only"):
            A.AppaTx(1, self.spool, host="0.0.0.0")
        with self.assertRaisesRegex(A.AppaTxError, "mode 4800S"):
            A.AppaTx(1, self.spool, mode="4800S")
        for bad in ("0.0.0.0:3000", "127.0.0.1", "127.0.0.1:x", "127.0.0.1:0", None):
            with self.assertRaises(A.AppaTxError):
                A.endpoint(bad)
        self.assertEqual(A.endpoint("127.0.0.1:3400"), 3400)

    def test_build_burst_from_gale_rx_conf(self):
        self.m = FakeModem(self.spool)
        conf = {"appa-tx": f"127.0.0.1:{self.m.port}", "appa-tx-spool": self.spool, "waveform-mode": "600S"}
        t = A.build_burst(b"from conf", self.wav, conf)
        self.assertEqual(self.m.data, b"from conf")
        self.assertTrue(os.path.isfile(t.wav))
        with self.assertRaisesRegex(A.AppaTxError, "appa-tx-spool"):
            A.build_burst(b"x", self.wav, {"appa-tx": "127.0.0.1:1"})

    def test_modem_argv_is_transmit_only_on_loopback(self):
        v = A.modem_argv("/m/m110_lan", 3400, "/s/spool.wav")
        self.assertNotIn("--rx-in", v)
        self.assertEqual(v[v.index("--bind") + 1], "127.0.0.1")
        self.assertEqual((v[v.index("--port") + 1], v[v.index("--rci-port") + 1], v[v.index("--udp-port") + 1]),
                         ("3400", "3401", "3402"))
        self.assertEqual((v[v.index("--tx-lead") + 1], v[v.index("--tx-tail") + 1]), ("0.2", "0.2"))
        self.assertEqual(v[v.index("--mode") + 1], "600S")


def free_base(start=15400, stop=15900):
    """A port P with P, P+1 and P+2 free on 127.0.0.1."""
    for p in range(start, stop, 3):
        ok = True
        for q in (p, p + 1, p + 2):
            with socket.socket() as s:
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                try:
                    s.bind(("127.0.0.1", q))
                except OSError:
                    ok = False
                    break
        if ok:
            return p
    raise RuntimeError(f"no three free ports in {start}-{stop}")


def listening(port):
    """True when a socket listens on 127.0.0.1:port, read from /proc/net/tcp. A test connection would
    not do: m110_lan takes the first connection as its one DTE (A.4.1) and refuses the next."""
    want = f"0100007F:{port:04X}"
    with open("/proc/net/tcp") as f:
        return any(ln.split()[1] == want and ln.split()[3] == "0A" for ln in list(f)[1:])


def wait_port(port, proc, timeout=10):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if proc.poll() is not None:
            raise RuntimeError(f"m110_lan exited {proc.returncode} before it listened")
        if listening(port):
            return
        time.sleep(0.1)
    raise RuntimeError(f"m110_lan did not listen on {port} in {timeout} s")


class Receiver:
    """The existing Appendix A receiver as live_110a runs it: its Modem (m110_lan --rx-in - --rx-fast,
    fed by a writer thread) and its Dte. Each reception is CARRIER DETECTED, data, NO CARRIER."""

    def __init__(self, m110_lan, out_dir, feed):
        self.receptions, self.cur = [], None
        self.port = free_base()
        self.modem = la.Modem(m110_lan, self.port, out_dir, rx_110d=False, feed=feed, radio="r1")
        wait_port(self.port, self.modem.p)
        self.dte = la.Dte(self.port)
        self.dte.connect()
        end = time.monotonic() + 10
        while not self.dte.up:
            if time.monotonic() > end:
                raise RuntimeError("the receiver's DTE did not come up")
            self.poll(0.1)

    def poll(self, wait):
        r, _, _ = select.select([self.dte.sock], [], [], wait)
        self.dte.keepalive()
        if not r:
            return
        for cmd, p in self.dte.read():
            if cmd == la.C_CARRIER and len(p) >= 1:
                if p[0] == 1:
                    self.cur = bytearray()
                elif self.cur is not None:
                    self.receptions.append(bytes(self.cur))
                    self.cur = None
            elif cmd == la.C_DATA_TRANSFER and self.cur is not None and len(p) >= 13:
                self.cur += p[13:]

    def feed(self, pcm):
        """pcm (array('h')) in 10 ms blocks, as fast as the modem's queue takes them, none dropped."""
        b = pcm.tobytes() if sys.byteorder == "little" else None
        if b is None:
            y = array.array("h", pcm)
            y.byteswap()
            b = y.tobytes()
        for i in range(0, len(b), 960):
            while self.modem.q.qsize() > 1000:
                self.poll(0.01)
            self.modem.feed(b[i:i + 960])
            if i % (960 * 50) == 0:
                self.poll(0)

    def close(self):
        self.dte.close()
        self.modem.stop()


@contextlib.contextmanager
def mode_result(mode):
    error = None
    try:
        yield
    except Exception as exc:
        error = str(exc) or type(exc).__name__
        raise
    finally:
        if os.environ.get("APPA_RESULTS"):
            with open(os.environ["APPA_RESULTS"], "a") as f:
                print(json.dumps([mode, error]), file=f)


def frames():
    """(name, bytes): several frame sizes around the 600S blocking factor (45 bytes), the MTU (2048)
    and Appendix A's packet limit (4072), seeded random, and one run of zeros."""
    rnd = random.Random(5066)
    out = [(f"{n} random", bytes(rnd.getrandbits(8) for _ in range(n))) for n in (1, 45, 46, 200, 2048, 4073, 5000)]
    out.append(("300 zeros", bytes(300)))
    return out


class LoopbackGate(unittest.TestCase):
    """The new transmitter's output through the existing Appendix A receiver decodes to exactly the bits sent."""

    def test_loopback_600s_exact(self):
        m110_lan = os.path.join(MODEM_BIN, "m110_lan") if MODEM_BIN else None
        if MODEM_BIN and not os.access(m110_lan or "", os.X_OK):
            m110_lan = os.path.join(MODEM_BIN, "bin", "m110_lan")
        self.assertTrue(m110_lan and os.access(m110_lan, os.X_OK), f"no m110_lan in {MODEM_BIN} or {MODEM_BIN}/bin")
        import gale_key
        import radio_head
        d = os.path.join(WORK, "loopback")
        shutil.rmtree(d, ignore_errors=True)
        os.makedirs(os.path.join(d, "rx"), mode=0o700)
        spool = os.path.join(d, "spool", "appa-tx.wav")
        port = free_base(15600, 15900)
        import subprocess
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        feed = os.path.join(tmp.name, "live.sock")
        short = socket_scratch(feed)
        if short:
            self.addCleanup(short.cleanup)
            feed = os.path.join(short.name, "live.sock")
        listener = socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        self.addCleanup(listener.close)
        listener.bind(feed)
        listener.listen()
        listener.settimeout(2)

        def activity(direction):
            with listener.accept()[0] as conn:
                self.assertEqual(json.loads(conn.recv(1024)), {"radio": "r1", "appa_activity": direction})

        txp = subprocess.Popen([sys.executable, "-I", os.path.join(TOOLS, "appa_tx.py"), "serve", "--modem", m110_lan,
                                "--port", str(port), "--spool", spool, "--activity-feed", feed, "r1"],
                               stdout=subprocess.DEVNULL, stderr=open(os.path.join(d, "tx-modem.log"), "wb"))
        rx, passed = None, False
        try:
            wait_port(port, txp)
            rx = Receiver(m110_lan, os.path.join(d, "rx"), feed)
            tx = A.AppaTx(port, spool)
            silence = array.array("h", bytes(2 * 48000))
            rx.feed(silence)
            for name, data in frames():
                with self.subTest(frame=name), mode_result("600S"):
                    wav = os.path.join(d, f"burst-{len(data)}.wav")
                    t0 = time.monotonic()
                    t = tx.send(data, wav, 60)
                    built = time.monotonic() - t0
                    if len(data) == 1:
                        activity("tx")
                    # As gale-key reads it, and as gale-rx reads its length for the 857Draws unit.
                    rate, x = gale_key.load_wav(wav)
                    self.assertEqual(rate, 48000)
                    self.assertAlmostEqual(radio_head.wav_seconds(wav), t.seconds, places=3)
                    pk = max(abs(int(v)) for v in x)
                    self.assertEqual(pk, round(10 ** (A.PEAK_DBFS / 20) * 32767), "gale-tx's peak, -6 dBFS")
                    nz = [i for i, v in enumerate(x) if v]
                    self.assertAlmostEqual(nz[0] / 48000, A.TX_LEAD_S, delta=0.01)
                    self.assertAlmostEqual((len(x) - 1 - nz[-1]) / 48000, A.TX_TAIL_S, delta=0.01)
                    before = len(rx.receptions)
                    rx.feed(A.wav_pcm(wav))
                    rx.feed(silence)
                    end = time.monotonic() + 60
                    while len(rx.receptions) == before and time.monotonic() < end:
                        rx.poll(0.1)
                    end = time.monotonic() + 1.0           # a second reception would show here
                    while time.monotonic() < end:
                        rx.poll(0.1)
                    if len(data) == 1:
                        activity("rx")
                        listener.close()
                    got = rx.receptions[before:]
                    print(f"\n{name}: {len(data)} bytes, {t.seconds:.2f} s of audio built in {built:.2f} s; "
                          f"receptions {len(got)}, bytes back {[len(g) for g in got]}", file=sys.stderr)
                    self.assertEqual(len(got), 1, f"{name}: one reception, not {len(got)}")
                    self.assertEqual(got[0], data, f"{name}: the bytes back are not the bytes sent")
            for mode in (*A.MODES, "600S"):
                with self.subTest(mode=mode), mode_result(mode):
                    data = f"switch to {mode}".encode()
                    wav = os.path.join(d, "switch.wav")
                    t = tx.send(data, wav, 60, mode=mode)
                    self.assertEqual((t.rate, t.bf), A.MODES[mode])
                    before = len(rx.receptions)
                    rx.feed(A.wav_pcm(wav))
                    rx.feed(silence)
                    end = time.monotonic() + 15
                    while len(rx.receptions) == before and time.monotonic() < end:
                        rx.poll(0.1)
                    self.assertEqual(rx.receptions[before:], [data])
            # Feed a fixed-mode 5066 D_PDU to the same receiver, with its original mode settings.
            import arq_ctl
            import types
            conf = {"s5066-tx-mode": "600L", "appa-tx": f"127.0.0.1:{port}", "appa-tx-spool": spool}
            manager = arq_ctl.Manager(types.SimpleNamespace(conf=conf))
            data = arq_ctl.encode(arq_ctl.ACK_ONLY, 0x101, 0x102)
            wav = os.path.join(d, "fixed.wav")
            burst = A.build_burst(data, wav, {**conf, "appa-tx-burst-mode": manager.tx_mode_setting()})
            self.assertEqual(burst.mode, "600L")
            before = len(rx.receptions)
            rx.feed(A.wav_pcm(wav))
            rx.feed(silence)
            end = time.monotonic() + 15
            while len(rx.receptions) == before and time.monotonic() < end:
                rx.poll(0.1)
            self.assertEqual(rx.receptions[before:], [data])
            self.check_switch_during_receive(m110_lan, d, tx)
            self.assertEqual(rx.modem.dropped_blocks, 0, "receive audio dropped")
            passed = True
        finally:
            if rx:
                rx.close()
            txp.terminate()
            try:
                txp.wait(5)
            except subprocess.TimeoutExpired:
                txp.kill()
        if passed:      # a failure keeps the WAVs and both modems' logs for whoever reads it
            shutil.rmtree(d, ignore_errors=True)


    def check_switch_during_receive(self, m110_lan, directory, tx):
        import subprocess
        mode, data = "600S", bytes(range(180))
        wav = os.path.join(directory, "busy-rx.wav")
        tx.send(data, wav, mode=mode)
        pcm = A.wav_pcm(wav).tobytes()
        port = free_base()
        argv = A.modem_argv(m110_lan, port, os.path.join(directory, "unused.wav"))
        with subprocess.Popen(argv + ["--rx-in", "-", "--rx-fast"], stdin=subprocess.PIPE,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as proc:
            dte = la.Dte(port)
            try:
                wait_port(port, proc)
                dte.connect()
                def read_until(predicate):
                    end = time.monotonic() + 10
                    while time.monotonic() < end:
                        dte.keepalive()
                        if select.select([dte.sock], [], [], 0.1)[0]:
                            for cmd, payload in dte.read():
                                if predicate(cmd, payload):
                                    return payload
                    self.fail("timed out waiting for receive or transmit setup")

                read_until(lambda cmd, p: cmd == la.C_CARRIER and p[0] == 0)
                split = 2 * 48000 * 2
                proc.stdin.write(bytes(2 * 48000) + pcm[:split])
                proc.stdin.flush()
                read_until(lambda cmd, p: cmd == la.C_CARRIER and p[0] == 1)
                switch = la.appa_packet(la.T_DATA, b"\x80300S")
                dte.send(switch)
                setup = read_until(lambda cmd, p: cmd == la.C_TX_SETUP)
                self.assertEqual(struct.unpack("!II", setup), A.MODES["600S"])
                proc.stdin.write(pcm[split:] + bytes(2 * 48000))
                proc.stdin.flush()
                decoded = bytearray()

                def receive(cmd, payload):
                    if cmd == la.C_DATA_TRANSFER:
                        decoded.extend(payload[13:])
                    return cmd == la.C_CARRIER and payload[0] == 0

                read_until(receive)
                self.assertEqual(decoded, data)
                dte.send(switch)
                setup = read_until(lambda cmd, p: cmd == la.C_TX_SETUP)
                self.assertEqual(struct.unpack("!II", setup), A.MODES["300S"])
            finally:
                dte.close()
                proc.terminate()


if __name__ == "__main__":
    args = sys.argv[1:]
    if "--modem-bin" in args:
        i = args.index("--modem-bin")
        MODEM_BIN = args[i + 1] if i + 1 < len(args) else ""
        del args[i:i + 2]
        names = None
    else:
        names = ["DteTest"]
    if MODEM_BIN == "":
        print("--modem-bin needs a directory", file=sys.stderr)
        sys.exit(2)
    loader = unittest.TestLoader()
    suite = unittest.TestSuite()
    mod = sys.modules[__name__]
    for n in (names or ["DteTest", "LoopbackGate"]):
        suite.addTests(loader.loadTestsFromTestCase(getattr(mod, n)))
    r = unittest.TextTestRunner(verbosity=2).run(suite)
    sys.exit(0 if r.wasSuccessful() else 1)
