# SPDX-License-Identifier: GPL-3.0-or-later
"""Appendix D station receive on private loopback, without a station or sound card."""
import base64
import contextlib
import io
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
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parent / "tools"
sys.path[:0] = [str(HERE), str(TOOLS)]
from test_live_110a import free_rtp_modem_base, rtp, sr
from gale_rx import unescape_110d
from live_110d import ModemOutput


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
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0)
        self.addCleanup(self.p.communicate, timeout=5)
        self.addCleanup(self.p.terminate)

    def wait_ready(self):
        for _ in range(500):
            if (self.work / "ready").exists():
                break
            if self.p.poll() is not None:
                self.fail(self.p.stderr.read())
            time.sleep(.01)
        else:
            self.fail("live-110d did not join the stream")

    def events(self, count):
        records = []
        while sum(r["event"] == "feed" for r in records) < count:
            self.assertTrue(select.select([self.p.stdout], [], [], 3)[0], "missing journal event")
            records.append(json.loads(self.p.stdout.readline()))
        return records

    def test_split_lines_and_long_payload(self):
        output = ModemOutput()
        self.assertEqual(list(output.read(b"a" * 65536)), [])
        self.assertLess(len(output.partial), 1024)
        self.assertEqual(list(output.read(b"\nsyn")), [])
        self.assertEqual(list(output.read(b"c\nmessage=3\ntext=" + b"x" * 4096)), [])
        (fields, lines, skipped), = output.read(b"y\n\n")
        self.assertEqual(list(lines), ["[redacted]", "sync"])
        self.assertEqual(skipped, 0)
        self.assertEqual(fields, {"message": "3", "text": "x" * 4096 + "y"})

    def test_burst_journal(self):
        modem = self.work / "rx-stub"
        modem.write_text(r"""#!/usr/bin/env python3
import sys
sys.stdin.buffer.read(45)
print("failed_burst=1\nend_reason=wrong-wid\nwid=15\ninterleaver=long\ninput_level_dbfs=-32\nfreq_offset_hz=-3.5\n", file=sys.stderr)
for i in range(100):
    print("search", i, file=sys.stderr)
for n, wid, size, eom in [(1, 8, 384, 0), (2, 13, 26, 1)]:
    print("freq=12345678 Hz", file=sys.stderr)
    print("sync WID", wid, file=sys.stderr)
    print(f"message={n}\ndcd=1\nwid={wid}\ninterleaver=short\neom={eom}\nbytes={size}")
    print("rate=4800\nbf=2304\nstream_start_s=0\nstream_end_s=1")
    print("freq_offset_hz=12345678" if eom else "freq_offset_hz=4.75")
    print("input_level_dbfs=-23.4\n" + ("eq_snr_db=22" if eom else "evm_db=-6.2\neq_snr_db=8"))
    print("text=" + "X" * size + "\n", flush=True)
sys.stdin.buffer.read()
""")
        modem.chmod(0o700)
        self.start(modem)
        self.wait_ready()
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            for i in range(20):
                s.sendto(rtp(i, i * 480, bytes(960)), ("127.0.0.1", self.port))
        for verdict in ("no-eom", "accepted"):
            with self.feed.accept()[0] as conn:
                msg = json.loads(conn.recv(65536))
                self.assertEqual(msg["modem_verdict"], verdict)
                self.assertEqual(msg["complete"], verdict == "accepted")
                self.assertEqual((msg["snr_db"], msg["evm_db"]), (22, None) if msg["complete"] else (8, -6.2))
                self.assertIsNone(msg["quality_db"])
                conn.send(json.dumps({"ok": msg["complete"], "why": verdict}).encode())
        records = self.events(2)
        self.assertNotIn("12345678", str(records))
        self.assertNotIn("XXXXXXXX", str(records))
        lines = [r for r in records if r["event"] == "m110d_rx"]
        self.assertEqual([r["burst"] for r in lines], [1] * 32 + [2] * 2)
        self.assertEqual(lines[31]["line"], "sync WID 8")
        self.assertEqual(lines[-1]["line"], "sync WID 13")
        self.assertEqual([(r["burst"], r["wid"], r["interleaver"], r["eom"], r["bytes"],
                           r["ok"], r["why"], r["modem_lines_skipped"])
                          for r in records if r["event"] == "feed"],
                         [(1, 8, "short", False, 384, False, "no-eom", 70),
                          (2, 13, "short", True, 26, True, "accepted", 0)])
        bursts = [r for r in records if r["event"] == "burst"]
        self.assertEqual([(r["wid"], r["interleaver"], r["quality_db"], r["carrier_offset_hz"],
                           r["input_level_dbfs"], r["eom"], r["end_reason"]) for r in bursts],
                         [(15, "long", None, -3.5, -32, False, "wrong-wid"),
                          (8, "short", -6.2, 4.75, -23.4, False, "no-eom"),
                          (13, "short", 22, None, -23.4, True, "eom")])

    def test_no_preamble(self):
        import numpy as np
        from live_110d import journal
        from scipy.io import wavfile

        rx = self.modem("m110d_rx")
        # Use a native rate so the resampler does not filter the known RMS.
        noise = np.random.default_rng(246).normal(0, 3276.8, 19200).astype("<i2")
        wav = io.BytesIO()
        wavfile.write(wav, 9600, np.pad(noise, (19200, 28800)))
        out = subprocess.check_output([rx, "--stream", "-v"], stderr=subprocess.STDOUT,
                                      input=wav.getvalue())
        (fields, _, skipped), = ModemOutput().read(out)
        rec = journal(fields, skipped)
        self.assertEqual(rec["end_reason"], "no-preamble")
        self.assertFalse(rec["eom"])
        self.assertAlmostEqual(rec["input_level_dbfs"], -20, delta=0.3)
        for key in ("wid", "interleaver", "quality_db", "carrier_offset_hz"):
            self.assertIsNone(rec[key])

    def test_lost_sync_before_first_block(self):
        from live_110d import HEADER, journal
        from scipy.io import wavfile

        rx = self.modem("m110d_rx")
        rate, samples = wavfile.read(HERE / "fixtures/appd.wav")
        truncated = samples[:round(1.35 * rate)].tobytes()
        out = subprocess.check_output([rx, "--stream", "-v"], stderr=subprocess.STDOUT,
                                      input=HEADER + truncated + bytes(48000))
        (fields, _, skipped), = ModemOutput().read(out)
        rec = journal(fields, skipped)
        self.assertEqual((rec["wid"], rec["interleaver"], rec["bytes"], rec["eom"], rec["end_reason"]),
                         (7, "short", 0, False, "lost-sync"))
        self.assertLess(rec["quality_db"], 0)
        self.assertLess(rec["input_level_dbfs"], 0)
        self.assertAlmostEqual(rec["carrier_offset_hz"], 0, delta=1)

    def test_receiver_exit(self):
        self.start("/bin/false")
        _, err = self.p.communicate(timeout=5)
        self.assertNotEqual(self.p.returncode, 0)
        self.assertRegex(err.decode(), r"^ERROR .*m110d_rx.*exit.*1\n\Z")

    def modem(self, name):
        override = os.environ.get("GALE_" + name.upper())
        if override:
            return override
        src = HERE.parent / "third_party/m110-modem"
        binary = self.work / name
        subprocess.run(["c++", "-std=c++17", "-O2", "-I", src / "src",
                        src / name / "main.cpp", "-o", binary], check=True)
        return binary

    def test_gale_tx_grid(self):
        import gale_key
        import gale_tx
        import live_110d

        rx = self.modem("m110d_rx")
        src, wav = self.work / "payload", self.work / "burst.wav"
        modes = [f"D{wid}{il}" for wid in range(8, 14) for il in "USML"]
        with patch.object(gale_tx, "APPD_TX", str(self.modem("m110d_tx"))):
            # Appendix D Table D-XXXVII. At 34 and 94 bytes the 32-bit
            # EOM straddles the first block of D13U and D8U respectively.
            for size in (30, 34, 94):
                payload = bytes(range(size))
                src.write_bytes(payload)
                audio = live_110d.Audio()
                feed = bytearray(live_110d.HEADER)
                for mode in modes:
                    with contextlib.redirect_stdout(io.StringIO()):
                        rc = gale_tx.main(["--waveform", "110d", "--mode", mode,
                                           "--in", str(src), "--out", str(wav)])
                    self.assertEqual(rc, 0, mode)
                    pcm = gale_key.to_out_rate(*gale_key.load_wav(str(wav)))
                    for piece in audio.push(pcm.tobytes() + bytes(2 * 96000)):
                        feed.extend(piece)
                out = subprocess.check_output([rx, "--stream", "-v"], stderr=subprocess.STDOUT, input=bytes(feed))
                reports = list(ModemOutput().read(out))
                self.assertEqual(len(reports), len(modes), size)
                for mode, (fields, _, _) in zip(modes, reports):
                    with self.subTest(size=size, mode=mode):
                        msg = live_110d.burst(fields, live_110d.Stream(), 0)
                        self.assertIsNotNone(msg)
                        self.assertEqual(msg["mode"], mode)
                        self.assertEqual(msg["modem_verdict"], "accepted")
                        self.assertEqual(base64.b64decode(msg["data_b64"]), payload)

    def test_recorded_and_live(self):
        import numpy as np
        from scipy.io import wavfile
        from scipy.signal import resample_poly

        rx = self.modem("m110d_rx")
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
            self.wait_ready()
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
        records = self.events(1)
        rec, = [r for r in records if r["event"] == "burst"]
        self.assertEqual((rec["wid"], rec["interleaver"], rec["eom"], rec["end_reason"]),
                         (7, "short", True, "eom"))
        self.assertLess(rec["input_level_dbfs"], 0)
        self.assertLess(rec["evm_db"], 0)
        self.assertAlmostEqual(rec["carrier_offset_hz"], 0, delta=1)
        self.assertTrue(any(r["burst"] == msg["burst"] and "stream: decode" in r.get("line", "")
                            for r in records))
        self.assertEqual((records[-1]["wid"], records[-1]["interleaver"], records[-1]["eom"]),
                         (7, "short", True))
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
