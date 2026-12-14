# SPDX-License-Identifier: GPL-3.0-or-later
"""Appendix D station receive on private loopback, without a station or sound card."""
import base64
import json
import os
from pathlib import Path
import select
import socket
import subprocess
import sys
import tempfile
import time
import unittest

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parent / "tools"
sys.path[:0] = [str(HERE), str(TOOLS)]
from test_live_110a import free_rtp_modem_base, rtp, sr
from gale_rx import unescape_110d


class LiveD(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        self.port = free_rtp_modem_base()
        self.feed = socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        self.addCleanup(self.feed.close)
        self.feed.bind(str(self.work / "rx"))
        self.feed.listen()
        self.feed.settimeout(3)

    def start(self, modem):
        self.p = subprocess.Popen([sys.executable, "-I", TOOLS / "live_110d.py", "--modem", modem,
                                   "--group", "127.0.0.1", "--port", str(self.port),
                                   "--status", self.work / "ready", "--feed", self.feed.getsockname(), "--radio", "test"],
                                  stderr=subprocess.PIPE, text=True)
        self.addCleanup(self.p.communicate, timeout=5)
        self.addCleanup(self.p.terminate)

    def test_receiver_exit(self):
        self.start("/bin/false")
        _, err = self.p.communicate(timeout=5)
        self.assertNotEqual(self.p.returncode, 0)
        self.assertRegex(err, r"^ERROR .*m110d_rx.*exit.*1\n\Z")

    def test_recorded_and_live(self):
        import numpy as np
        from scipy.io import wavfile
        from scipy.signal import resample_poly

        rx = os.environ.get("GALE_M110D_RX")
        if not rx:
            src = HERE.parent / "third_party/m110-modem"
            rx = self.work / "m110d_rx"
            subprocess.run(["c++", "-std=c++17", "-O2", "-I", src / "src",
                            src / "m110d_rx/main.cpp", "-o", rx], check=True)
        wav = HERE / "fixtures/appd.wav"
        recorded = subprocess.check_output([rx, "--stream"], input=wav.read_bytes()).decode()
        fields = dict(line.split("=", 1) for line in recorded.splitlines() if "=" in line)
        expected = unescape_110d(fields["text"])
        self.assertEqual(expected, b"Appendix D loopback payload")
        rate, samples = wavfile.read(wav)
        self.assertEqual(rate, 8000)
        pcm = np.round(resample_poly(samples.astype(float), 6, 1)).astype(">i2").tobytes()
        self.start(rx)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            for _ in range(500):
                if (self.work / "ready").exists():
                    break
                if self.p.poll() is not None:
                    self.fail(self.p.stderr.read())
                time.sleep(.01)
            else:
                self.fail("live-110d did not join the stream")
            start = time.time()
            s.sendto(sr(0x1234, start, 0), ("127.0.0.1", self.port + 1))
            audio = pcm + bytes(3 * 96000)
            for i in range(0, len(audio), 960):
                time.sleep(max(0, start + (i + 960) / 96000 - time.time()))
                s.sendto(rtp(i // 960, i // 2, audio[i:i+960]), ("127.0.0.1", self.port))
                if select.select([self.feed], [], [], 0)[0]:
                    break
            with self.feed.accept()[0] as conn:
                msg = json.loads(conn.recv(65536))
                lag = time.time() - msg["last_data_sample_utc"]
                conn.send(b'{"ok":true}')
        self.assertIsNone(self.p.poll())
        self.assertGreaterEqual(lag, 0)
        self.assertLess(lag, 2.4)  # bench reply budget, docs/live-receive-plan.md 2.5
        self.assertEqual(base64.b64decode(msg["data_b64"]), expected)
        self.assertEqual((msg["radio"], msg["waveform"], msg["mode"], msg["rate"], msg["bf"]),
                         ("test", "110D", "D7S", 4800, 2304))
        self.assertTrue(msg["complete"])
        self.assertEqual(msg["modem_verdict"], "accepted")
        self.assertLess(msg["carrier_sample_utc"], msg["last_data_sample_utc"])


if __name__ == "__main__":
    unittest.main()
