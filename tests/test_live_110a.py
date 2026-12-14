# SPDX-License-Identifier: GPL-3.0-or-later
"""tools/live_110a.py: the RTP stream's order and loss counters, the Appendix A packet codec, and,
when a modem is given, one 110A burst sent as RTP over loopback and decoded live.

  python3 -I tests/test_live_110a.py
  LIVE_110A_MODEM=.../m110_lan LIVE_110A_TXWAV=.../modem_tx_wav python3 -I tests/test_live_110a.py

The second form runs the burst case: it writes a burst with modem_tx_wav, sends it as RTP L16 at
real time to 127.0.0.1 with RTCP sender reports, runs live_110a against it, and checks the bytes
and the time from the burst's signal end to its last data. Its scratch is a folder under the
test's own directory (LIVE_110A_WORK, default tests/.live110a-work), never /tmp.
"""
import base64
import json
import os
import random
import select
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
import live_110a as L  # noqa: E402
from m4_measure import free_base  # noqa: E402


def free_rtp_modem_base(cases=1):
    """Find room for each case's RTP/RTCP pair and its three modem ports."""
    width = 5 * cases
    for _ in range(20):
        port = free_base(width, socket.SOCK_DGRAM)
        try:
            return free_base(width, lo=port, hi=port + width + 1, tries=1)
        except SystemExit:
            continue
    raise RuntimeError(f"no free UDP/TCP range for {cases} RTP/modem fixtures")


def rtp(seq, ts, payload_be, ssrc=0x1234, pt=96):
    return struct.pack("!BBHII", 0x80, pt, seq & 0xFFFF, ts & 0xFFFFFFFF, ssrc) + payload_be


def sr(ssrc, unix, rts):
    sec = int(unix)
    frac = int((unix - sec) * (1 << 32)) & 0xFFFFFFFF
    return struct.pack("!BBHIIIIII", 0x80, 200, 6, ssrc, sec + L.NTP_UNIX, frac, rts & 0xFFFFFFFF, 0, 0)


def frames(n, v=1):
    return struct.pack("!%dh" % n, *([v] * n))


class StreamTest(unittest.TestCase):
    def test_in_order(self):
        s = L.Stream()
        for i in range(5):
            s.on_rtp(rtp(100 + i, 480 * i, frames(480, i + 1)))
        out = s.take()
        self.assertEqual([e for e, _ in out], [0, 480, 960, 1440, 1920])
        self.assertEqual(out[1][1][:2], struct.pack("<h", 2))          # little-endian out
        self.assertEqual((s.expected(), s.c["received"]), (5, 5))

    def test_reorder_waits_and_counts(self):
        s = L.Stream()
        s.on_rtp(rtp(1, 0, frames(480)))
        s.on_rtp(rtp(3, 960, frames(480)))
        self.assertEqual(len(s.take()), 1)                              # waits for seq 2
        s.on_rtp(rtp(2, 480, frames(480)))
        self.assertEqual([e for e, _ in s.take()], [480, 960])
        self.assertEqual(s.c["reordered"], 1)
        self.assertEqual(s.expected() - s.c["received"], 0)
        self.assertEqual(s.c["zero_frames"], 0)

    def test_loss_fills_zeros_after_hold(self):
        s = L.Stream()
        s.on_rtp(rtp(1, 0, frames(480)))
        s.take()
        seq, ts = 3, 960                                                # seq 2 never comes
        while ts - 480 < L.HOLD_FRAMES:
            s.on_rtp(rtp(seq, ts, frames(480)))
            seq, ts = seq + 1, ts + 480
        out = s.take()
        self.assertEqual(out[0], (480, b"\0\0" * 480))
        self.assertEqual(s.c["zero_frames"], 480)
        self.assertEqual(s.expected() - s.c["received"], 1)

    def test_duplicate_and_late(self):
        s = L.Stream()
        s.on_rtp(rtp(1, 0, frames(480)))
        s.on_rtp(rtp(1, 0, frames(480)))
        self.assertEqual(s.c["duplicates"], 1)
        s.take()
        s.on_rtp(rtp(3, 960, frames(480)))
        for i in range(12):
            s.on_rtp(rtp(4 + i, 1440 + 480 * i, frames(480)))
        s.take()                                                        # seq 2 filled with zeros
        s.on_rtp(rtp(2, 480, frames(480)))
        self.assertEqual(s.c["late"], 1)

    def test_seq_and_ts_wrap(self):
        s = L.Stream()
        s.on_rtp(rtp(0xFFFF, 0xFFFFFE20, frames(480)))
        s.on_rtp(rtp(0x0000, 0x00000000, frames(480)))
        self.assertEqual(len(s.take()), 2)
        self.assertEqual(s.expected(), 2)

    def test_sender_report_maps_utc(self):
        s = L.Stream()
        s.on_rtp(rtp(1, 48000, frames(480), ssrc=7))
        s.on_rtcp(sr(7, 1000.0, 48000))
        self.assertAlmostEqual(s.utc(48000 + 4800), 1000.1, places=6)


    def test_sender_report_can_precede_first_rtp(self):
        import rtp_send
        s = L.Stream()
        s.on_rtcp(rtp_send.rtcp_sr(7, 1000.0, 48000, 0, 0, "rtp-send@here", "time=NTP"))
        s.on_rtp(rtp(1, 48000, frames(480), ssrc=7))
        self.assertEqual(s.cname, "rtp-send@here")
        self.assertAlmostEqual(s.utc(48480), 1000.01, places=6)
        self.assertEqual(s.c["sender_reports"], 1)


class LagTest(unittest.TestCase):
    """cat --lag-file's parts: the sender's CNAME from its SDES, and the lag's window and file."""

    def test_cname_from_sdes(self):
        import rtp_send
        pkt = rtp_send.rtcp_sr(7, 1000.0, 48000, 1, 960, "rtp-send@here", "time=NTP")
        self.assertEqual(L.rtcp_cnames(pkt), {7: "rtp-send@here"})
        s = L.Stream()
        s.on_rtp(rtp(1, 48000, frames(480), ssrc=7))
        s.on_rtcp(pkt)
        self.assertEqual(s.cname, "rtp-send@here")
        self.assertEqual(L.rtcp_cnames(sr(7, 1000.0, 48000)), {}, "an SR alone names no sender")
        self.assertEqual(L.rtcp_cnames(pkt[:30]), {}, "a short packet is not read past its end")

    def test_window_and_file(self):
        d = tempfile.mkdtemp(prefix="lag-test-")
        try:
            path = os.path.join(d, "lag.json")
            lag = L.Lag(path, host="h1")
            lag.add(100.0, 99.990)          # 10 ms
            lag.add(105.0, None)            # no sender report yet: not measured
            lag.add(110.0, 109.985)         # 15 ms
            lag.write(110.0, "rtp-send@h1")
            with open(path) as f:
                got = json.load(f)
            self.assertEqual(got, {"at": 110.0, "since": 100.0, "min_ms": 10.0, "max_ms": 15.0, "n": 2,
                                   "same_host": True})
            lag.write(110.5, "rtp-send@h1")  # inside LAG_WRITE_S: not rewritten
            lag.add(118.0, 117.988)
            lag.write(118.0, "rtp-send@pi")  # the 100 s write is out of the window; another host's sender
            with open(path) as f:
                got = json.load(f)
            self.assertEqual(got, {"at": 118.0, "since": 110.0, "min_ms": 12.0, "max_ms": 15.0, "n": 2,
                                   "same_host": False})
        finally:
            shutil.rmtree(d, ignore_errors=True)


class ModeTest(unittest.TestCase):
    def test_mode_of_carrier_detect(self):
        # Rx rate and blocking factor (A.5.1.1.8); the span is bf / rate (110d-appa-lan.md).
        for rate, bf, want in ((600, 360, ("600S", "S")), (600, 2880, ("600L", "L")), (75, 45, ("75S", "S")),
                               (75, 360, ("75L", "L")), (2400, 11520, ("2400L", "L")), (600, 100, (None, None)),
                               (0, 360, (None, None))):
            self.assertEqual(L.mode_of(rate, bf), want, (rate, bf))


class CatTest(unittest.TestCase):
    """live_110a.py cat, gale-rx's capture child on a stream: the audio in order on stdout, each
    gap as silence of its length with one overrun line on stderr, and an exit when packets stop.
    The stream is a private multicast group sent with TTL 0, so it stays on this host."""

    GROUP = "239.192.85.251"

    def setUp(self):
        self.port = free_base(2, socket.SOCK_DGRAM)

    def test_gaps_filled_and_reported_then_exit(self):
        copy = tempfile.TemporaryFile(dir=os.environ.get("TMPDIR"))
        self.addCleanup(copy.close)
        p = subprocess.Popen([sys.executable, "-I", os.path.join(HERE, "..", "tools", "live_110a.py"), "cat",
                              "--group", self.GROUP, "--port", str(self.port), "--silence-s", "1.5",
                              "--copy-fd", str(copy.fileno())],
                             pass_fds=(copy.fileno(),), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            time.sleep(0.5)                     # inside --silence-s: the child is joined
            tx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            tx.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 0)
            tx.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_LOOP, 1)
            ts, seq, sent = 0, 0, 0
            for i in range(60):
                if i == 20:
                    seq += 1
                    ts += 480                   # one packet lost: 10 ms
                if i == 40:
                    ts += 4800                  # a sender overrun: the timestamp jumps 100 ms
                tx.sendto(rtp(seq, ts, frames(480, 7)), (self.GROUP, self.port))
                seq, ts, sent = seq + 1, ts + 480, sent + 1
                time.sleep(0.01)
            tx.close()
            out, err = p.communicate(timeout=10)
        finally:
            if p.poll() is None:
                p.kill()
        self.assertEqual(p.returncode, 3, err.decode())
        copy.seek(0)
        self.assertEqual(copy.read(), out, "both ALE decoders receive identical PCM, including gap fill")
        lines = [x for x in err.decode().splitlines() if "overrun" in x]
        gaps = [(20 * 480, 480), (41 * 480, 4800)]
        self.assertEqual(lines, [
            f"rtp overrun: {count * 1000 / L.RATE:.1f} ms lost, filled with silence "
            f"at source frame {offset}, {count} frames"
            for offset, count in gaps
        ])
        for offset, count in gaps:
            self.assertEqual(out[2 * offset:2 * (offset + count)], b"\0\0" * count)
        self.assertIn("no packet for 1.5 s", err.decode())
        # Up to HOLD_FRAMES of the newest audio is held for a late packet when the stream stops.
        n = len(out) // 2
        self.assertLessEqual(n, (sent * 480) + 480 + 4800)
        self.assertGreaterEqual(n, (sent * 480) + 480 + 4800 - L.HOLD_FRAMES)
        self.assertEqual(out[:2], struct.pack("<h", 7))


    def test_lag_file(self):
        """--lag-file: the lag from the sender report's sample time to the write, on one host's clock."""
        import rtp_send
        d = tempfile.mkdtemp(prefix="lag-cat-")
        path = os.path.join(d, "lag.json")
        clock_path = os.path.join(d, "sample-clock.json")
        p = subprocess.Popen([sys.executable, "-I", os.path.join(HERE, "..", "tools", "live_110a.py"), "cat",
                              "--group", self.GROUP, "--port", str(self.port), "--silence-s", "1.5",
                              "--lag-file", path, "--sample-clock-file", clock_path], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        try:
            time.sleep(0.5)
            tx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            tx.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 0)
            tx.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_LOOP, 1)
            t0 = time.time() + 0.15
            cname = f"rtp-send@{socket.gethostname()}"
            tx.sendto(rtp_send.rtcp_sr(0x1234, t0, 0, 0, 0, cname, "time=NTP"),
                      (self.GROUP, self.port + 1))
            for i in range(250):
                ts = i * 480
                # each packet's last sample captured as it is sent: the lag is the hop and the jitter buffer
                wait = t0 + (ts + 480) / 48000 - time.time()
                if wait > 0:
                    time.sleep(wait)
                if i and i % 50 == 0:
                    report = rtp_send.rtcp_sr(0x1234, t0 + ts / 48000, ts, i, i * 960, cname, "time=NTP")
                    tx.sendto(report, (self.GROUP, self.port + 1))
                tx.sendto(rtp(i, ts, frames(480, 7)), (self.GROUP, self.port))
            tx.close()
            p.communicate(timeout=10)
            with open(path) as f:
                got = json.load(f)
            with open(clock_path) as f:
                clock = json.load(f)
        finally:
            if p.poll() is None:
                p.kill()
            shutil.rmtree(d, ignore_errors=True)
        self.assertTrue(got["same_host"], got)
        self.assertGreater(got["n"], 100, got)
        self.assertLessEqual(got["since"], t0 + 0.25, got)  # the first report maps the stream before its second report
        self.assertGreaterEqual(got["min_ms"], 0.0, got)
        self.assertLess(got["max_ms"], 50.0, got)
        self.assertEqual(clock["rate"], 48000, clock)
        self.assertEqual(clock["pid"], p.pid, clock)
        self.assertGreaterEqual(clock["sample_end"], 200 * 480, clock)
        self.assertLess(clock["sample_end"], 250 * 480, clock)
        self.assertAlmostEqual(clock["utc_end"] - clock["sample_end"] / 48000, t0, places=5)

    @unittest.skipUnless(os.environ.get("RLSU_DECODER") and os.environ.get("RLSU_GENERATOR"),
                         "set RLSU_DECODER and RLSU_GENERATOR to the built modem programs")
    def test_bw0_sample_clock_across_live_pipe(self):
        with tempfile.TemporaryDirectory(prefix="bw0-rtp-") as directory:
            wav = os.path.join(directory, "reply.wav")
            clock_path = os.path.join(directory, "clock.json")
            generated = json.loads(subprocess.check_output([
                os.environ["RLSU_GENERATOR"], "BW0", "pdu=handshake", "command=1", "--out", wav,
            ], timeout=5))
            with wave.open(wav, "rb") as source:
                pcm = source.readframes(source.getnframes())
            network_audio = b"".join(pcm[i:i + 2][::-1] * 6 for i in range(0, len(pcm), 2))
            port = self.port
            feed = subprocess.Popen([
                sys.executable, "-I", os.path.join(HERE, "..", "tools", "live_110a.py"), "cat",
                "--group", self.GROUP, "--port", str(port), "--sample-clock-file", clock_path,
            ], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            decoder = subprocess.Popen([os.environ["RLSU_DECODER"], "--bw0-stream", "48000"],
                                       stdin=feed.stdout, stdout=subprocess.PIPE)
            feed.stdout.close()
            try:
                time.sleep(0.25)
                start = time.time()
                with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as tx:
                    tx.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 0)
                    tx.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_LOOP, 1)
                    for seq, offset in enumerate(range(0, len(network_audio), 960)):
                        ts = seq * 480
                        time.sleep(max(0, start + (seq + 1) * 0.01 - time.time()))
                        tx.sendto(rtp(seq, ts, network_audio[offset:offset + 960]), (self.GROUP, port))
                        if seq % 25 == 0:
                            tx.sendto(sr(0x1234, start + ts / 48000, ts), (self.GROUP, port + 1))
                self.assertTrue(select.select([decoder.stdout], [], [], 2)[0], "no BW0 event on live pipe")
                burst = json.loads(decoder.stdout.readline())
                with open(clock_path) as f:
                    clock = json.load(f)
                self.assertEqual(burst["pdu"]["pdu"], "RLSU_Handshake")
                received_at = clock["utc_end"] + (burst["end_sample"] - clock["sample_end"]) / clock["rate"]
                expected_at = start + generated["start_s"] + 1472 / 2400
                self.assertAlmostEqual(received_at, expected_at, delta=0.002)
                self.assertIsNone(decoder.poll(), "decoder must report while PCM is still open")
            finally:
                for child in (decoder, feed):
                    if child.poll() is None:
                        child.terminate()
                    child.communicate(timeout=5)


class AppaTest(unittest.TestCase):
    def test_roundtrip_and_resync(self):
        a = L.appa_packet(L.T_DATA, bytes((L.C_CARRIER, 1, 0, 0, 2, 0x58, 0, 0, 1, 0x68)))
        b = L.appa_packet(L.T_DATA)
        p = L.AppaParser()
        p.feed(b"\x00\x49junk" + a + b)
        self.assertEqual(p.take(), (L.T_DATA, a[8:-2]))
        self.assertEqual(p.take(), (L.T_DATA, b""))
        self.assertIsNone(p.take())

    def test_bad_crc_dropped(self):
        a = bytearray(L.appa_packet(L.T_DATA, b"\x08\x00"))
        a[-1] ^= 1
        p = L.AppaParser()
        p.feed(bytes(a) + L.appa_packet(L.T_DATA))
        self.assertEqual(p.take(), (L.T_DATA, b""))
        self.assertGreater(p.drops, 0)


class VerdictTest(unittest.TestCase):
    def test_lost_verdict_does_not_consume_the_next_bursts_verdict(self):
        modem = object.__new__(L.Modem)
        read, write = socket.socketpair(socket.AF_UNIX, socket.SOCK_DGRAM)
        with read, write:
            read.setblocking(False)
            modem.verdict_socket, modem.next_verdict = read, None
            ids = [n.to_bytes(12, "big") for n in (1, 2, 3, 4)]
            write.send(ids[0] + b"\x02")
            write.send(ids[2] + b"\x017.25")
            write.send(ids[3] + b"\x01nan")
            self.assertEqual(modem.result(ids[1]), ("missing-verdict", None, None, None))
            self.assertEqual(modem.result(ids[2]), ("accepted", 7.25, None, None))
            self.assertEqual(modem.result(ids[3]), ("accepted", None, None, None))
            self.assertEqual(modem.result(ids[3]), ("missing-verdict", None, None, None))


class RingTest(unittest.TestCase):
    """The audio the content check reads: the last RING_S fed to the modem, by RTP timestamp."""

    def pcm(self, n, v):
        return struct.pack("<%dh" % n, *([v] * n))

    def test_read_back_across_the_wrap(self):
        r = L.Ring(seconds=0.05)                        # 2400 samples
        for i in range(8):
            r.write(1000 + 480 * i, self.pcm(480, i))
        lo, hi = r.span()
        self.assertEqual((lo, hi), (1000 + 480 * 8 - 2400, 1000 + 480 * 8))
        got = r.read(hi - 960, hi)
        self.assertEqual(got, self.pcm(480, 6) + self.pcm(480, 7))
        self.assertIsNone(r.read(lo - 1, hi), "older than kept")
        self.assertIsNone(r.read(lo, hi + 1), "not yet in")

    def test_a_jump_starts_over(self):
        r = L.Ring(seconds=1)
        r.write(0, self.pcm(480, 1))
        r.write(10 ** 6, self.pcm(480, 2))
        self.assertEqual(r.span(), (10 ** 6, 10 ** 6 + 480))
        self.assertIsNone(r.read(0, 480))


class CheckerTest(unittest.TestCase):
    """Each delivered burst's content check, from the live decoder's own audio (#15, #175): its record goes
    to gale-rx, and a burst it cannot check says why."""

    def run_check(self, job, ring, bin_dir):
        got = []
        work = tempfile.mkdtemp(dir=os.path.join(HERE, ".."), prefix=".t-checker-")
        self.addCleanup(shutil.rmtree, work, True)
        c = L.Checker(ring, bin_dir, work, lambda j, rec: got.append((j["burst"], rec)))
        c.put(job)
        end = time.time() + 30
        while not got and time.time() < end:
            time.sleep(0.05)
        return got

    def test_without_the_check_s_tools_it_is_not_checked(self):
        ring = L.Ring(seconds=5)
        ring.write(0, b"\0\0" * 48000 * 3)
        job = {"burst": 1, "sha256": "0" * 64, "data": b"x" * 30, "mode": "600S", "e0": 0, "e1": 48000 * 2}
        got = self.run_check(job, ring, os.path.join(HERE, "no-such-dir"))
        self.assertEqual(got, [(1, {"verdict": "not checked", "why": "re-encode check not installed"})])

    def test_audio_no_longer_kept_is_not_checked(self):
        ring = L.Ring(seconds=1)
        ring.write(48000 * 10, b"\0\0" * 48000)
        job = {"burst": 2, "sha256": "0" * 64, "data": b"x", "mode": "600S", "e0": 0, "e1": 48000 * 11}
        got = self.run_check(job, ring, os.path.join(HERE, "no-such-dir"))
        self.assertEqual(got, [(2, {"verdict": "not checked", "why": "the burst is longer than the audio kept"})])


@unittest.skipUnless(os.environ.get("LIVE_110A_MODEM") and os.environ.get("LIVE_110A_TXWAV"),
                     "LIVE_110A_MODEM and LIVE_110A_TXWAV not set")
class BurstTest(unittest.TestCase):
    def setUp(self):
        self.work_base = os.environ.get("LIVE_110A_WORK")
        if self.work_base:
            os.makedirs(self.work_base, exist_ok=True)

    def test_burst_decoded_live(self):
        message = b"ZCZC TEST 0001\r\nlive 110A over RTP, a test message with no call in it.\r\nNNNN\r\n"
        burst, payload, signal_end = self.play_burst(message)
        self.assertEqual(burst["modem_verdict"], "accepted")
        self.assertIsInstance(burst["quality_db"], float)
        self.assertEqual(payload, message)
        self.assertTrue(burst["zczc_nnnn"])
        self.assertLess(burst["last_data_wall"] - signal_end, 2.0)

    def test_live_harris_and_voice_preamble_labels(self):
        message = b"110A short voice waveform payload"
        for rate in (600, 1200):
            for suffix in ("H", "V"):
                with self.subTest(tx=f"{rate}{suffix}"):
                    feed = []
                    burst, payload, _ = self.play_burst(message, feed=feed, mode=f"{rate}{suffix}")
                    self.assertEqual(payload, message)
                    self.assertEqual(burst["modem_verdict"], "accepted")
                    msg = next(m for m in feed if "data_b64" in m)
                    self.assertEqual((burst["waveform"], burst["mode"]), ("110A", f"{rate}H"))
                    self.assertEqual((msg["waveform"], msg["mode"], msg["interleave"]),
                                     ("110A", f"{rate}H", "S"))

    def test_synced_burst_without_bytes_reports_failure_and_rate(self):
        def mute_after_preamble(pcm):
            cutoff = round(3.8 * 48000)
            return pcm[:cutoff] + [0] * (len(pcm) - cutoff)

        feed = []
        burst, payload, _ = self.play_burst(b"test payload " * 12, shape=mute_after_preamble, feed=feed)
        self.assertEqual(payload, b"")
        self.assertEqual(burst["rate"], 600)
        end = next(r for r in feed if r.get("carrier") is False)
        self.assertEqual((end["failed"], end["rate"]), (True, 600))

    def test_damaged_burst_marks_the_streamed_prefix_as_untrusted(self):
        message = b"ZCZC TEST 0002\r\n" + b"Simulated receive payload. " * 24 + b"\r\nNNNN\r\n"
        burst, payload, _ = self.play_burst(message, damage=True)
        self.assertEqual(burst["modem_verdict"], "quality-rejected")
        self.assertIsNone(burst["quality_db"])
        self.assertTrue(burst["last_flag"], "Appendix A still finishes the transfer with LAST")
        self.assertGreater(len(payload), 0, "some blocks are streamed before the quality failure")
        self.assertLess(len(payload), len(message))
        self.assertTrue(message.startswith(payload))

    @unittest.skipUnless(all(os.access(os.path.join(os.path.dirname(os.environ.get("LIVE_110A_MODEM") or "/"), n),
                                       os.R_OK) for n in ("reencode_check.py", "modem_tx_wav", "m110a_rx")),
                         "the check's tools (reencode_check.py, modem_tx_wav, m110a_rx) are not beside m110_lan")
    def test_live_check_verifies_a_burst_through_a_radio_passband(self):
        """#15 and #175: the live decoder checks each delivered burst over its own audio, as it ends, and sends
        gale-rx the record. Through a 500-2500 Hz receive passband (a radio's SSB filter) a short 600S burst
        is verified byte for byte; unequalized, the check read every such burst NOT VERIFIABLE."""
        import numpy as np
        from scipy.signal import butter, sosfilt
        message = b"ZCZC 3\r\nNNNN far station"            # 24 bytes, under one 600S block: the tail check judges it

        def passband(pcm):
            x = sosfilt(butter(8, (500, 2500), btype="band", fs=48000, output="sos"), np.array(pcm, float))
            x = x + np.random.default_rng(5).normal(0, np.sqrt(np.mean(x ** 2)) / 10, len(x))   # 20 dB
            return [int(v) for v in np.clip(np.round(x), -32768, 32767)]

        msgs = []
        burst, payload, _ = self.play_burst(message, shape=passband, feed=msgs, wait_check=True)
        self.assertEqual(payload, message)
        bursts = [m for m in msgs if "data_b64" in m]
        checks = [m for m in msgs if "check" in m]
        self.assertEqual(len(bursts), 1)
        self.assertEqual(len(checks), 1, msgs)
        self.assertLess(msgs.index(bursts[0]), msgs.index(checks[0]), "gale-rx has the burst before its check")
        c = checks[0]
        self.assertEqual((c["burst"], c["sha256"], c["radio"]), (burst["burst"], burst["sha256"], "r1"))
        self.assertEqual(c["check"]["verdict"], "content ok", c["check"])
        self.assertEqual(c["check"]["verified_bytes"], len(message))

    @unittest.skipUnless(os.environ.get("GALE_M110D_TX"), "GALE_M110D_TX not set")
    def test_appendix_d_and_110a_on_one_stream(self):
        import numpy as np
        from scipy.signal import resample_poly
        message = b"Appendix D loopback payload"
        feed = []

        def append_d(pcm):
            work = self.work
            src, wav = (os.path.join(work, n) for n in ("appd.bin", "appd.wav"))
            with open(src, "wb") as f:
                f.write(message)
            subprocess.run([sys.executable, "-I", os.path.join(HERE, "..", "tools", "gale_tx.py"),
                            "--waveform", "110d", "--mode", "D7M", "--in", src, "--out", wav],
                           check=True, capture_output=True)
            with wave.open(wav) as w:
                d = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(float)
                self.assertEqual(w.getframerate(), 8000)
            return pcm + np.round(resample_poly(d, 6, 1)).astype(int).tolist() + [0] * 144000

        bursts = []
        _, payload, _ = self.play_burst(b"110A on the same stream", shape=append_d, feed=feed, bursts=bursts)
        self.assertEqual(payload, b"110A on the same stream")
        d = next(b for b in bursts if b.get("mode") == "D7M")
        self.assertEqual((d["waveform"], d["modem_verdict"]), ("110D", "accepted"))
        self.assertLess(d["carrier_sample_utc"], d["last_data_sample_utc"])
        msg = next(m for m in feed if m.get("mode") == "D7M")
        self.assertEqual((msg["waveform"], msg["interleave"], msg["complete"]), ("110D", "M", True))
        self.assertEqual(base64.b64decode(msg["data_b64"]), message)

    @unittest.skipUnless(all(os.environ.get(n) for n in ("GALE_APPC_TX", "GALE_APPC_RX", "GALE_M110D_TX")),
                         "set GALE_APPC_TX, GALE_APPC_RX and GALE_M110D_TX")
    def test_appendix_c_on_the_shared_stream(self):
        import numpy as np
        from scipy.signal import resample_poly

        def append_bursts(pcm):
            work = self.work
            for waveform, mode, message in (("110d", "D7M", b"Appendix D on the shared stream"),
                                             ("110b-appc", "C3200VL", b"Appendix C on the shared stream")):
                src, wav = (os.path.join(work, n) for n in ("extra.bin", "extra.wav"))
                with open(src, "wb") as f:
                    f.write(message)
                subprocess.run([sys.executable, "-I", os.path.join(HERE, "..", "tools", "gale_tx.py"),
                                "--waveform", waveform, "--mode", mode, "--in", src, "--out", wav],
                               check=True, capture_output=True)
                with wave.open(wav) as w:
                    self.assertEqual(w.getframerate(), 8000)
                    samples = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(float)
                pcm += np.round(resample_poly(samples, 6, 1)).astype(int).tolist() + [0] * 48000
            return pcm

        feed, bursts = [], []
        _, payload, _ = self.play_burst(b"110A on the shared stream", shape=append_bursts, feed=feed, bursts=bursts,
                                        wait_modes={"600S", "D7M", "C3200VL"})
        self.assertEqual(payload, b"110A on the shared stream")
        self.assertTrue(any(b.get("mode") == "D7M" and b["modem_verdict"] == "accepted" for b in bursts))
        c = next(b for b in bursts if b.get("mode") == "C3200VL")
        self.assertEqual((c["waveform"], c["rate"], c["modem_verdict"]), ("110B-AppC", 3200, "accepted"))
        self.assertGreater(c["no_carrier_sample_utc"] - c["carrier_sample_utc"], 8)
        self.assertLess(c["wall"] - c["no_carrier_sample_utc"], 2.0)
        msg = next(m for m in feed if m.get("mode") == "C3200VL")
        self.assertEqual((msg["waveform"], msg["rate"], msg["interleave"], msg["complete"]),
                         ("110B-AppC", 3200, "VL", True))
        self.assertEqual(base64.b64decode(msg["data_b64"]), b"Appendix C on the shared stream")

    def play_burst(self, msg, damage=False, shape=None, feed=None, wait_check=False, bursts=None, mode="600S",
                   wait_modes=None):
        scratch = tempfile.TemporaryDirectory(prefix="live110a-", dir=self.work_base)
        self.addCleanup(scratch.cleanup)
        work = self.work = scratch.name
        port = free_rtp_modem_base()
        modem_port = port + 2
        with open(os.path.join(work, "in.bin"), "wb") as f:
            f.write(msg)
        wav8 = os.path.join(work, "burst.wav")
        subprocess.run([os.environ["LIVE_110A_TXWAV"], "--mode", mode, "--lead", "0", "--tail", "0",
                        os.path.join(work, "in.bin"), wav8], check=True, capture_output=True)
        with wave.open(wav8) as w:
            rate, n = w.getframerate(), w.getnframes()
            raw = w.readframes(n)
        pcm = list(struct.unpack("<%dh" % n, raw))
        if rate != 48000:                                   # sample-and-hold up to 48 kHz
            k = 48000 // rate
            pcm = [v for v in pcm for _ in range(k)]
        if damage:
            # Keep the preamble and several full blocks. Replace later audio without ending the carrier.
            noise = random.Random(103)
            first, end = 4 * 48000, 6 * 48000
            pcm[first:end] = [noise.randint(-9000, 9000) for _ in range(end - first)]
        sig = len(pcm)
        lead = tail = 3 * 48000
        pcm = [0] * lead + pcm + [0] * tail
        if shape is not None:
            pcm = shape(pcm)
        out = os.path.join(work, "out")
        extra = []
        if feed is not None:  # a stand-in for gale-rx's live socket: each message kept, each answered ok
            path = os.path.join(work, "live.sock")
            srv = socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET)
            srv.bind(path)
            srv.listen(4)
            self.addCleanup(srv.close)

            def serve():
                while True:
                    try:
                        conn, _ = srv.accept()
                    except OSError:
                        return
                    with conn:
                        feed.append(json.loads(conn.recv(1 << 20)))
                        conn.send(b'{"ok": true, "why": null}')
            threading.Thread(target=serve, daemon=True).start()
            extra = ["--feed", path, "--radio", "r1"]
        p = subprocess.Popen([sys.executable, "-I", os.path.join(HERE, "..", "tools", "live_110a.py"), "run",
                              "--modem", os.environ["LIVE_110A_MODEM"], "--out-dir", out,
                              "--group", "127.0.0.1", "--port", str(port),
                              "--modem-port", str(modem_port)] + extra)
        try:
            time.sleep(1.5)
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as tx:
                ssrc, ts0, t0 = 0x5151, 1000, time.time()
                sig_end_utc = t0 + (lead + sig) / 48000
                for i in range(0, len(pcm), 480):
                    due = t0 + i / 48000
                    d = due - time.time()
                    if d > 0:
                        time.sleep(d)
                    if i % (48000 * 1) == 0:
                        tx.sendto(sr(ssrc, due, ts0 + i), ("127.0.0.1", port + 1))
                    chunk = pcm[i:i + 480]
                    tx.sendto(rtp(i // 480, ts0 + i, struct.pack("!%dh" % len(chunk), *chunk), ssrc),
                              ("127.0.0.1", port))
            deadline = time.time() + 10
            burst = None
            while time.time() < deadline:
                time.sleep(0.2)
                try:
                    with open(os.path.join(out, "events.jsonl")) as f:
                        found = [r for r in map(json.loads, f) if r.get("event") == "burst"]
                        if bursts is not None:
                            bursts[:] = found
                        if found:
                            burst = found[0]
                        if wait_modes is not None:
                            if wait_modes <= {r.get("mode") for r in found}:
                                break
                        elif found and (bursts is None or len(found) >= 2):
                            break
                except OSError:
                    pass
            deadline = time.time() + 60
            while wait_check and time.time() < deadline and not any("check" in m for m in feed):
                time.sleep(0.2)
        finally:
            p.terminate()
            p.wait(10)
        self.assertIsNotNone(burst, "no burst event")
        payload = b""
        if burst["file"]:
            with open(os.path.join(out, burst["file"]), "rb") as f:
                payload = f.read()
        shutil.rmtree(work, ignore_errors=True)
        return burst, payload, sig_end_utc



if __name__ == "__main__":
    unittest.main()
