#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""tools/link_quality.py: the one rule for a miss on the air that is link quality (#190). No station and no ssh: the
probe is replaced, and the station side runs here against scratch files.

  python3 -I tests/test_link_quality.py
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tools"))

import link_quality as lq  # noqa: E402
import payload_modes_leg as pl  # noqa: E402

GATE = "burst 306 block 0 below the quality gate (block quality 2.5 dB, threshold 2.75 dB): delivery ends after 0 bytes"
REJECTED = {"bursts": [{"burst": 306, "rate": 600, "bytes": 0, "verdict": "missing-verdict", "wall": 10.0}],
            "carriers": 1, "gate": {"306": GATE}}
GOOD = {"burst": 7, "rate": 600, "bytes": 127, "verdict": "accepted", "wall": 11.0}


class Probe:
    def __init__(self, keys=(5, 6), window=None, ale=None):
        self.keys, self.win, self.ale, self.n = list(keys), window, ale or [], 0

    def mark(self, station):
        self.n += 1
        if self.ale:
            return self.ale[min(self.n - 1, len(self.ale) - 1)]
        return {"t": 0, "key_used": self.keys[0 if self.n <= 2 else 1], "orders": []}

    def window(self, station, t0, t1):
        return self.win


def watch(probe, **kw):
    ticks = iter(range(100, 200))
    return lq.Watch("har", "gangleri", probe=probe, clock=lambda: next(ticks)).begin()


class Judge(unittest.TestCase):
    def test_the_12_10_miss_is_link_quality_with_its_evidence_line(self):
        got = watch(Probe(window=REJECTED)).judge("T3 leg 1: the receipt did not arrive")
        self.assertTrue(got.startswith("LINK QUALITY (to test on air, #190): har to gangleri: T3 leg 1: the receipt did not "
                                       "arrive: har keyed (gale-key's key count rose 5 to 6); gangleri: its 110A decoder "
                                       "logged burst 306 (600 bps) synced and delivered no bytes: burst 306 block 0 below the "
                                       "quality gate"), got)
        self.assertTrue(lq.is_line(got))
        self.assertEqual(lq.lines_in("a\n" + got + "\nb"), [got])

    def test_a_sender_that_did_not_key_is_never_link_quality(self):
        self.assertIsNone(watch(Probe(keys=(5, 5), window=REJECTED)).judge("x"))
        self.assertIsNone(watch(Probe(keys=(None, None), window=REJECTED)).judge("x"))

    def test_a_decode_delivered_for_every_send_is_not_link_quality(self):
        self.assertIsNone(watch(Probe(window={"bursts": [GOOD], "carriers": 1, "gate": {}})).judge("x"))
        self.assertIsNotNone(watch(Probe(window={"bursts": [GOOD], "carriers": 1, "gate": {}})).judge("x", expected=2))

    def test_no_decode_at_all_and_carrier_without_burst_are_named_as_such(self):
        none = watch(Probe(window={"bursts": [], "carriers": 0, "gate": {}})).judge("x")
        self.assertIn("logged no carrier and no burst in the window", none)
        carrier = watch(Probe(window={"bursts": [], "carriers": 2, "gate": {}})).judge("x")
        self.assertIn("saw 2 carrier(s) and no burst delivered", carrier)

    def test_a_decoder_or_station_that_cannot_be_read_is_never_link_quality(self):
        self.assertIsNone(watch(Probe(window=None)).judge("x"))
        self.assertIsNone(watch(Probe(window={"bursts": None, "carriers": None, "gate": {}})).judge("x"))
        w = lq.Watch("har", "gangleri", probe=Probe(window=REJECTED))
        self.assertIsNone(w.judge("x"), "judged before begin()")

    def test_the_857draws_unit_s_ptt_on_is_the_keyed_record_for_a_station_with_no_gale_key(self):
        before = {"t": 0, "key_used": None, "orders": [["2026-12-10T15:00:00.000Z", "x"]]}
        after = dict(before, orders=before["orders"] + [["2026-12-10T15:01:00.000Z", "2026-12-10T15:01:00.426Z"]])
        got = watch(Probe(window=REJECTED, ale=[before, before, after])).judge("x")
        self.assertIn("har keyed (the 857Draws unit logged PTT on for 1 send(s), the first ordered 2026-12-10T15:01:00.000Z)", got)
        unkeyed = dict(before, orders=before["orders"] + [["2026-12-10T15:01:00.000Z", None]])
        self.assertIsNone(watch(Probe(window=REJECTED, ale=[before, before, unkeyed])).judge("x"), "an order with no PTT on")

    def ale(self, called_after, levels_after=()):
        base = {"t": 0, "key_used": 5, "orders": [], "ale": True, "ale_called": ["old"], "ale_levels": []}
        keyed = dict(base, key_used=6, ale_called=called_after, ale_levels=list(levels_after))
        return [base, base, keyed, keyed]

    def test_an_unheard_ale_call_names_what_the_controller_logged(self):
        got = watch(Probe(ale=self.ale(["old"]))).judge("the call did not link", kind="ale")
        self.assertTrue(got.endswith("gangleri: its ALE controller measured no frame and logged no call"), got)
        got = watch(Probe(ale=self.ale(["old"], [150.0, 151.0]))).judge("x", kind="ale")
        self.assertIn("measured 2 frame(s) over its floor and logged no call", got)

    def test_a_heard_ale_call_or_an_unreadable_controller_is_not_link_quality(self):
        self.assertIsNone(watch(Probe(ale=self.ale(["old", "new"]))).judge("x", kind="ale"))
        gone = [dict(m, ale=False) for m in self.ale(["old"])]
        self.assertIsNone(watch(Probe(ale=gone)).judge("x", kind="ale"))


    def test_a_burst_its_own_check_decoder_decoded_otherwise_is_noise_and_link_quality(self):
        # choice 6 run 20261211T094419Z: gangleri's QSL reached har at 2.8 dB, the gate; har's live decoder delivered
        # 128 bytes and its check decoder, on the same audio, other bytes: noise on the air, not a wrong send
        noisy = dict(GOOD, burst=398, bytes=128, check="the check decoded other bytes than gale-rx did")
        got = watch(Probe(window={"bursts": [noisy], "carriers": 1, "gate": {}})).judge("the QSL did not reach the core")
        self.assertTrue(lq.is_line(got), got)
        self.assertIn("burst 398 (600 bps) delivered 128 bytes its own check decoder decoded otherwise on the same "
                      "audio (noise): the check decoded other bytes than gale-rx did", got)
        # a delivered burst its check agreed with, or did not read, is still a decode: not link quality
        self.assertIsNone(watch(Probe(window={"bursts": [dict(GOOD, check=None)], "carriers": 1, "gate": {}})).judge("x"))


class StationSide(unittest.TestCase):
    """STATION_PY on scratch files: the decoder's events and the modem's gate line, the window by wall time."""

    def run_py(self, home, *args):
        env = dict(os.environ, HOME=home)
        p = subprocess.run([sys.executable, "-I", "-", *args], input=lq.STATION_PY, capture_output=True, text=True, env=env)
        return json.loads(p.stdout.strip().splitlines()[-1])

    def test_window_reads_the_decoders_events_and_the_gate_line_of_a_rejected_burst(self):
        with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as home:
            d = os.path.join(home, "greybeard-ale", "local", "live-110a", "radio1")
            os.makedirs(d)
            ev = [{"event": "carrier", "burst": 306, "wall": 100.0},
                  {"event": "burst", "burst": 306, "bytes": 0, "rate": 600, "modem_verdict": "missing-verdict", "wall": 103.0},
                  {"event": "burst", "burst": 305, "bytes": 382, "rate": 600, "modem_verdict": "accepted", "wall": 50.0}]
            with open(os.path.join(d, "events.jsonl"), "w") as f:
                f.write("\n".join(json.dumps(e) for e in ev) + "\n")
            with open(os.path.join(d, "modem.log"), "w") as f:
                f.write(f"m110_lan: rx: {GATE}\nm110_lan: rx: burst 305 block 0 below the quality gate (x)\n")
            got = self.run_py(home, "window", "90", "110")
            self.assertEqual((len(got["bursts"]), got["carriers"], got["gate"]), (1, 1, {"306": GATE}))
            with open(os.path.join(d, "events.jsonl"), "a") as f:
                f.write(json.dumps({"event": "check", "burst": 305, "verdict": "not checked", "wall": 58.0,
                                    "why": "the check decoded other bytes than gale-rx did"}) + "\n")
            self.assertEqual(self.run_py(home, "window", "0", "55")["bursts"][0]["check"],
                             "the check decoded other bytes than gale-rx did")
            self.assertIsNone(self.run_py(home, "window", "90", "110")["bursts"][0]["check"])
            self.assertEqual(self.run_py(home, "window", "0", "60")["bursts"][0]["burst"], 305)
            self.assertEqual(self.run_py(home, "window", "200", "300"), {"bursts": [], "carriers": 0, "gate": {}})

    def test_app_c_key_replaces_an_expired_key_in_the_hourly_count(self):
        error = ('har: its core holds the C6400S decode of the bytes sent, DEC-b3a6ffb7f950: '
                 'not within 180000 ms; last seen {"row":"none"}')
        result = {"ok": False, "steps": [{"mode": "C6400S", "ok": False, "error": error}]}
        burst = {"event": "burst", "burst": 17, "wall": 1797031703.659, "rate": 6400, "bytes": 0,
                 "waveform": "110B-AppC", "last_flag": False, "modem_verdict": "decode-failed"}
        with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as home:
            d = os.path.join(home, "greybeard-ale", "local", "live-110a", "radio1")
            os.makedirs(d)
            with open(os.path.join(d, "events.jsonl"), "w") as f:
                f.write(json.dumps(burst) + "\n")
            win = self.run_py(home, "window", "1797031690", "1797031880")

        def mark(last):
            status = {"ok": True, "key_cap": {"used": 14}, "last": last}
            script = lq.STATION_PY.replace("st = ctl_status()", f"st = {status!r}")
            return json.loads(subprocess.check_output([sys.executable, "-I", "-", "mark"], input=script, text=True))

        def miss(before, after):
            probe = Probe(window=win, ale=[before, {}, after])
            return pl.air_miss(result, lq.Watch("gangleri", "har", probe=probe).begin())

        send = {"send": "K-1234", "sha256": "b3a6ffb7f950" + "0" * 52, "result": "keyed"}
        start, end = mark([]), mark([send])
        self.assertIn("App C decoder logged burst 17", miss(start, end) or "")
        self.assertIsNone(miss(end, end))
        self.assertIsNone(miss({}, end))
        self.assertIsNone(miss(start, mark([dict(send, result="refused"), send])))
        self.assertIsNone(miss(mark([dict(send, result="unknown")]), end))
        for other in (dict(send, result="refused"), dict(send, result="unknown"), dict(send, sha256="a" * 64)):
            self.assertIsNone(miss(start, mark([other])))

    def test_unverified_bytes_are_not_deliveries(self):
        with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as home:
            d = os.path.join(home, "greybeard-ale", "local", "live-110a", "radio1")
            os.makedirs(d)
            burst = {"event": "burst", "burst": 128, "wall": 101, "rate": 8000, "bytes": 7680,
                     "waveform": "110D", "eom": False, "modem_verdict": "no-eom"}
            feed = {"event": "feed", "burst": 128, "wall": 102, "ok": False,
                    "why": "live modem did not verify the burst (no-eom)"}

            def judge(*events):
                with open(os.path.join(d, "events.jsonl"), "w") as f:
                    for e in events:
                        f.write(json.dumps(e) + "\n")
                return watch(Probe(window=self.run_py(home, "window", "90", "110"))).judge("decode timeout")

            for events in [(burst,), (dict(burst, modem_verdict=None), feed)]:
                got = judge(*events)
                self.assertTrue(lq.is_line(got), got)
                self.assertIn("110D decoder logged burst 128 (8000 bps) synced, decoded 7680 bytes, no EOM: not verified", got)
            for verdict in ("quality-rejected", "decode-failed", "aborted", "missing-verdict", "unknown"):
                got = judge(dict(burst, waveform="110B-AppC", modem_verdict=verdict))
                self.assertIn("App C decoder", got)
                self.assertIn(f"{verdict}: not verified", got)
            for verdict in (None, "accepted"):
                self.assertIsNone(judge(dict(burst, waveform="110A", modem_verdict=verdict),
                                        dict(feed, why="the feed queue is full")))

    def test_no_decoder_dir_reads_as_unreadable(self):
        with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as home:
            self.assertEqual(self.run_py(home, "window", "0", "1")["bursts"], None)

    def test_run_on_returns_none_when_the_station_cannot_be_reached(self):
        def boom(*a, **k):
            raise OSError("no ssh")
        self.assertIsNone(lq.run_on("elsewhere", "mark", run=boom))
        self.assertIsNone(lq.run_on("elsewhere", "mark", run=lambda *a, **k: subprocess.CompletedProcess(a, 255, "", "")))


if __name__ == "__main__":
    unittest.main()
