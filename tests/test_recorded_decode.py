# SPDX-License-Identifier: GPL-3.0-or-later
"""T1 recorded decode over a bench data store and RTP simulated air."""
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import unittest

import numpy as np
from scipy.io import wavfile
from scipy.signal import hilbert, resample_poly

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests"))
from gale_flac import FlacWriter
from gale_rx import prepare_recorded_decode, recorded_live_evidence
from live_110a import mode_of
from rx_events import RxEvents, utc_ms
from test_live_110a import rtp, sr


def port(socktype):
    with socket.socket(socket.AF_INET, socktype) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def live_decode(bench, modem, audio):
    out = bench / "live"
    udp = port(socket.SOCK_DGRAM)
    proc = subprocess.Popen([sys.executable, "-I", ROOT / "tools" / "live_110a.py", "run",
                             "--modem", modem / "m110_lan", "--out-dir", out, "--group", "127.0.0.1",
                             "--port", str(udp), "--modem-port", str(port(socket.SOCK_STREAM))],
                            stdout=subprocess.DEVNULL)
    try:
        time.sleep(1.5)
        started = time.time()
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as air:
            for i in range(0, len(audio), 480):
                due = started + i / 48000
                time.sleep(max(0, due - time.time()))
                if proc.poll() is not None:
                    raise RuntimeError("live decoder exited while receiving simulated air")
                timestamp = 1000 + i
                if i % 48000 == 0:
                    air.sendto(sr(17, due, timestamp), ("127.0.0.1", udp + 1))
                chunk = audio[i:i + 480].astype(">i2").tobytes()
                air.sendto(rtp(i // 480, timestamp, chunk, 17), ("127.0.0.1", udp))
        events = [json.loads(line) for line in (out / "events.jsonl").read_text().splitlines()]
        return started, [row for row in events if row["event"] == "burst" and row["last_flag"]]
    finally:
        proc.terminate()
        proc.wait(timeout=10)


class RecordedDecodeTest(unittest.TestCase):
    def test_live_and_recording_merge_and_recording_recovers_a_miss(self):
        modem = Path(os.environ["RECORDED_DECODE_BIN"]).resolve()
        with tempfile.TemporaryDirectory(dir=os.environ["RECORDED_DECODE_WORK"]) as tmp:
            bench = Path(tmp)
            scratch = bench / "scratch"
            scratch.mkdir(mode=0o700)
            terminal = bench / "store"
            store = terminal / "radio"
            directory = store / "rec" / "2000-01-01"
            directory.mkdir(parents=True)
            source = b"ZCZC TEST 0001\r\nRecorded decode fixture %d.\r\nNNNN\r\n"
            payloads = [source % i for i in (1, 2)]
            message, wave = bench / "message.bin", bench / "source.wav"
            clips = [np.zeros(3 * 48000)]
            for payload, offset in zip(payloads, (0, 175)):
                message.write_bytes(payload)
                subprocess.run([modem / "modem_tx_wav", "--mode", "600S", "--lead", "0", "--tail", "0",
                                message, wave], check=True, capture_output=True)
                rate, audio = wavfile.read(wave)
                if offset:
                    audio = (hilbert(audio.astype(float))
                             * np.exp(2j * np.pi * offset * np.arange(len(audio)) / rate)).real
                clip = resample_poly(audio.astype(float), 48000 // rate, 1)
                clips.extend([clip, np.zeros(4 * 48000)])
            pcm = np.clip(np.round(np.concatenate(clips)), -32768, 32767).astype("<i2")
            message.unlink()
            wave.unlink()
            started, live = live_decode(bench, modem, pcm)
            digests = [hashlib.sha256(payload).hexdigest() for payload in payloads]
            self.assertEqual([row["sha256"] for row in live], [digests[0]])
            fallback = bench / "station-private" / "modem-rx"
            writer = RxEvents(store=str(bench / "unmounted"), fallback=str(fallback))
            try:
                for row in live:
                    row.update(waveform="110A", mode=mode_of(row["rate"], row["bf"])[0])
                    writer.emit(**recorded_live_evidence("bench", row, row["bytes"], row["sha256"]))
            finally:
                writer.close()
            recording = directory / "bench.flac"
            flac = FlacWriter(recording, 48000, 1)
            try:
                flac.write(pcm.tobytes())
            finally:
                flac.close()
            digest = hashlib.sha256(recording.read_bytes()).hexdigest()
            prepare_recorded_decode(str(recording.with_suffix("")), {
                "closed": True, "radio": "bench", "start_utc": utc_ms(started),
                "end_utc": utc_ms(started + len(pcm) / 48000),
            }, fallback)
            self.assertFalse((terminal / "modem-rx").exists())
            program = [sys.executable, "-I", ROOT / "tools" / "recorded_decode.py", "--bin-dir", modem]
            command = [*program, "--recordings", store, "--scratch", scratch]
            with subprocess.Popen(command, stderr=subprocess.PIPE, text=True) as worker:
                try:
                    deadline = time.monotonic() + 15
                    while not any(scratch.glob("decode-*/decode.wav")):
                        self.assertIsNone(worker.poll(), "worker exited before opening its scratch WAV")
                        self.assertLess(time.monotonic(), deadline, "worker did not open its scratch WAV")
                        time.sleep(0.01)
                    self.assertEqual(os.getpriority(os.PRIO_PROCESS, worker.pid), 19)
                    self.assertEqual(len(os.sched_getaffinity(worker.pid)), 1)
                    other_scratch = bench / "other-scratch"
                    other_scratch.mkdir(mode=0o700)
                    other_store = terminal / "other-radio"
                    other_store.mkdir()
                    concurrent = subprocess.run(
                        [*program, "--recordings", other_store, "--scratch", other_scratch],
                        capture_output=True, text=True, timeout=10,
                    )
                    self.assertEqual(concurrent.returncode, 1, concurrent.stderr)
                    self.assertIn("another recorded-decode worker is running", concurrent.stderr)
                    self.assertEqual(list(other_scratch.iterdir()), [])
                    worker.terminate()
                    _, error = worker.communicate(timeout=10)
                    self.assertEqual(worker.returncode, 1, error)
                    self.assertIn("Worker stopped (InterruptedError)", error)
                finally:
                    if worker.poll() is None:
                        worker.kill()
            self.assertEqual(list(scratch.iterdir()), [])
            self.assertEqual(list((store / "captures").glob("*.modems.json")), [])
            for _ in range(2):
                result = subprocess.run(command, capture_output=True, text=True, timeout=60)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(list(scratch.iterdir()), [])
            listings = list((store / "captures").glob("*.modems.json"))
            self.assertEqual(len(listings), 1)
            listing = json.loads(listings[0].read_text())
            self.assertEqual(listing["recording_sha256"], digest)
            self.assertEqual(listing["live_only"], [])
            verdicts = [row for row in listing["verdicts"] if row.get("payload_file")]
            self.assertEqual([row["sha256"] for row in verdicts], digests)
            self.assertEqual([row["sources"] for row in verdicts], [["recording", "live"], ["recording"]])
            self.assertEqual([(listings[0].parent / row["payload_file"]).read_bytes() for row in verdicts], payloads)
            self.assertEqual(hashlib.sha256(recording.read_bytes()).hexdigest(), digest)
            self.assertEqual([row["result"] for row in verdicts], ["real", "real"])
            corrupted = directory / "wrong-hash.flac"
            corrupted.write_bytes(recording.read_bytes())
            corrupted.with_suffix(".json").write_text(json.dumps({"closed": True, "decode_pending": "0" * 64}))
            unreadable = directory / "invalid-audio.flac"
            invalid_audio = b"not a FLAC stream"
            unreadable.write_bytes(invalid_audio)
            unreadable.with_suffix(".json").write_text(json.dumps({
                "closed": True, "decode_pending": hashlib.sha256(invalid_audio).hexdigest(),
            }))
            result = subprocess.run(command, capture_output=True, text=True, timeout=60)
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertIn("Recording deferred (ValueError)", result.stderr)
            self.assertIn("Recording decoder failed", result.stderr)
            self.assertEqual(list((store / "captures").glob("*.modems.json")), listings)
            self.assertEqual(list(scratch.iterdir()), [])



if __name__ == "__main__":
    unittest.main()
