#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""tools/link_quality.py: the one rule for a miss on the air that is link quality (#190). No station and no ssh: the
probe is replaced, and the station side runs here against scratch files.

  python3 -I tests/test_link_quality.py
"""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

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

    def window(self, station, t0, t1, kind="110a"):
        return self.win


def watch(probe, **kw):
    ticks = iter(range(100, 200))
    return lq.Watch("har", "gangleri", probe=probe, clock=lambda: next(ticks)).begin()


class Judge(unittest.TestCase):
    def test_the_12_10_miss_is_link_quality_with_its_evidence_line(self):
        got = watch(Probe(window=REJECTED)).judge("T3 leg 1: the receipt did not arrive")
        self.assertTrue(got.startswith("LINK QUALITY (to test on air, #190): har to gangleri: T3 leg 1: the receipt did not "
                                       "arrive: har keyed (gale-key's last key timestamp rose 5 to 6); gangleri: its 110A decoder "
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
    """STATION_PY on scratch files: the decoder's events and the modem's gate line."""

    def scratch(self):
        base = Path(HERE).parent / ".t" / "tmp"
        base.mkdir(parents=True, exist_ok=True)
        return tempfile.TemporaryDirectory(dir=base)

    def run_py(self, home, *args):
        env = dict(os.environ, HOME=home)
        p = subprocess.run([sys.executable, "-I", "-", *args], input=lq.STATION_PY, capture_output=True, text=True, env=env)
        return json.loads(p.stdout.strip().splitlines()[-1])

    def test_standalone_110d_window(self):
        burst = dict(event="burst", burst=12, wid=10, interleaver="long", eom=False, complete=False,
                     bytes=9216, quality_db=-12.7, snr_db=17.3, end_reason="lost-sync")
        feed = dict(event="feed", burst=12, ok=False, why="live modem did not verify the burst (no-eom)")
        complete = dict(burst, burst=13, eom=True, complete=True, end_reason="eom")

        def judge(records, keys=(5, 6), expected=1):
            def run(argv, **kwargs):
                self.assertEqual(argv[-3:], ["110d", "97.000", "106.000"])
                # Run the actual station script with only the journal command replaced.
                output = None if records is None else "\n".join(map(json.dumps, records))
                stub = f"""
import subprocess
def journal(argv, **kwargs):
    assert argv[0] == 'journalctl' and 'gale-live-110d.service' in argv and 'gale-live-110d-ft897d.service' in argv
    assert argv[-4:] == ['--since', '@97.000', '--until', '@106.000']
    output = {output!r}
    if output is None:
        raise OSError()
    return subprocess.CompletedProcess(argv, 0, output)
subprocess.run = journal
"""
                kwargs["input"] = stub + kwargs["input"]
                result = subprocess.run([sys.executable, "-I", "-", *argv[-3:]], env=dict(os.environ, HOME=home), **kwargs)
                self.assertEqual(result.returncode, 0, result.stderr)
                return result

            probe = lq.Probe(run=run)
            probe.mark = Probe(keys=keys).mark
            return watch(probe).judge("decode timeout", kind="110d", mode="D10L", expected=expected)

        with self.scratch() as home:
            for reason in ("lost-sync", "no-eom"):
                got = judge([dict(burst, end_reason=reason), feed])
                self.assertTrue(lq.is_line(got))
                for word in ("110D", "1 burst", "WID 10", "end_reason=" + reason, "snr_db=17.3", "quality_db=-12.7"):
                    self.assertIn(word, got)
            self.assertIsNone(judge([burst], keys=(5, 5)))
            for records in (None, [], [feed], [dict(burst, wid=11)], [complete], [burst, complete],
                            [dict(burst, bytes=0)], [dict(burst, end_reason="no-preamble")]):
                with self.subTest(records=records):
                    self.assertIsNone(judge(records))
            self.assertIn("1 complete of 2 expected", judge([complete, burst], expected=2))

    def test_previous_clip_finished_inside_clock_slack_but_started_before_it(self):
        previous = {"event": "burst", "burst": 221, "mode": "1200H", "bytes": 1843, "last_flag": True,
                    "carrier_wall": 1797124019.058, "wall": 1797124032.711}
        current = {"event": "burst", "burst": 222, "mode": "2400S", "rate": 2400, "bytes": 0, "chunks": 0,
                   "last_flag": False, "carrier_wall": 1797124037.958, "wall": 1797124044.999}
        with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as home:
            d = os.path.join(home, "greybeard-ale", "local", "live-110a", "draws857")
            os.makedirs(d)

            def judge(burst):
                with open(os.path.join(d, "events.jsonl"), "w") as f:
                    for e in (previous, burst):
                        f.write(json.dumps(e) + "\n")
                probe = Probe(ale=[{"payloads": {}}, {}, {"payloads": {"clip": "keyed"}}])
                probe.window = lambda station, start, end: self.run_py(home, "window", str(start), str(end))
                w = lq.Watch("gangleri", "har", probe=probe).begin()
                return w.judge_clip("MELPe 2400", "clip", 1797124034336, 1797124104634)

            got, reason = judge(current)
            self.assertIsNone(reason)
            self.assertEqual(lq.lines_in(got), [got])
            self.assertIn("burst 222 (2400 bps) synced and delivered no bytes", got)
            delivered = dict(current, bytes=1843, chunks=1, last_flag=True)
            refusal = (None, "har delivered 1 burst(s) in this send's window")
            self.assertEqual(judge(delivered), refusal)
            # The carrier sample also identifies a delivery logged after the window closed.
            self.assertEqual(judge(dict(delivered, carrier_wall=None, carrier_sample_utc=1797124037.958,
                                        wall=1797124105.0)), refusal)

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
            status = {"ok": True, "last": last}
            script = lq.STATION_PY.replace("st = ctl_status()", f"st = {status!r}")
            script = script.replace('ctl_status("/run/gale-key/key.sock")', '{"last_key_ns": 14}')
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

    def test_appd_byte_diff(self):
        sent = b"PAYLOAD STEP D6U 1 TABC123"
        expected = hashlib.sha256(sent).hexdigest()[:12]
        got = bytearray(sent)
        for i, mask in ((0, 0x03), (1, 0xc0), (25, 0x05)):
            got[i] ^= mask
        digest = hashlib.sha256(got).hexdigest()[:16]
        error = (f"har: its core holds the D6U decode of the bytes sent, DEC-{expected}: "
                 'not within 180000 ms; last seen {"row":"none"}')
        with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as tmp:
            root = Path(tmp)
            log = root / ".local/share/greybeard-ale/private/rx-sched/gale-rx.log"
            log.parent.mkdir(parents=True)
            rec = dict(event="live-burst", t="1970-01-01T00:01:40Z", waveform="110D", mode="D6U",
                       burst=5, bytes=26, eom=True, delivered=1, sha256=digest, carrier_sample_utc=98)
            meta = dict(event="appd-meta", t=rec["t"], mode="D6U", carrier_sample_utc=98, floor_dbfs=-42)
            for extra in ({"snr_db": 12.5, "evm_db": -8}, {}, {"sha256": expected + "0000"}):
                log.write_text("\n".join(map(json.dumps, [dict(rec, **extra), meta,
                                                         dict(meta, carrier_sample_utc=97, snr_db=99)])))
                w = watch(Probe(window=self.run_py(tmp, "window", "90", "110")))
                io = mock.Mock()
                body = "".join(chr(x) if 32 <= x < 127 else f"\\x{x:02x}" for x in got)
                io.api.return_value = {"ok": True, "messages": [{"body": body}]}
                step = dict(name="D6U", mode="D6U", ok=False, error=error, tag="ABC123")
                lines = []
                path = root / "diff.json"
                rc = pl.report(dict(ok=False, steps=[step]), 1, "log", "har", "gangleri", lines.append,
                               w, io, path)
                self.assertEqual(rc, 1)
                if "sha256" in extra:
                    io.api.assert_not_called()
                    self.assertFalse(path.exists())
                    self.assertNotIn("diff", lines[0])
                    continue
                io.api.assert_called_once_with({"cmd": "get", "id": "DEC-" + digest[:12]})
                diff = json.loads(path.read_text())
                path.unlink()
                self.assertEqual((diff["sent_bytes"], diff["decoded_bytes"]), (26, 26))
                self.assertEqual(diff["xor"], {"0": "03", "1": "c0", "25": "05"})
                self.assertEqual(diff["bits_msb0"], [6, 7, 8, 9, 205, 207])
                self.assertEqual(diff["bit_count"], 6)
                self.assertEqual(diff["run_lengths"], [4, 1, 1])
                self.assertEqual(diff["burst_meta"], {"floor_dbfs": -42})
                self.assertEqual(diff["snr_db"], extra.get("snr_db", "SNR not recorded"))
                if extra:
                    self.assertEqual(diff["evm_db"], -8)
                self.assertIn(json.dumps(diff), lines[0])
                self.assertNotIn("PAYLOAD STEP", lines[0])
                self.assertNotIn(body, lines[0])
            io.api.return_value = {"ok": False}
            missing = pl.mismatch_evidence(step, 1, rec, io)
            self.assertIn("unavailable", missing)
            self.assertNotIn("xor", missing)
            io.reset_mock()
            passed = dict(ok=True, steps=[dict(name="D6U", mode="D6U", ok=True)])
            self.assertEqual(pl.report(passed, 0, "log", "har", "gangleri", lines.append, w, io, path), 0)
            self.assertEqual(lines[-1], "PASS D6U")
            io.api.assert_not_called()
            self.assertFalse(path.exists())

    def test_payload_timeout_requires_a_key_and_a_logged_miss(self):
        with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as home:
            decoder = os.path.join(home, "greybeard-ale", "local", "live-110a", "radio1")
            controller = os.path.join(home, ".local", "share", "greybeard-ale", "private", "rx-sched")
            os.makedirs(decoder)
            os.makedirs(controller)

            def report(mode, events=(), records=(), keys=(21, 22)):
                for path, rows in ((os.path.join(decoder, "events.jsonl"), events),
                                   (os.path.join(controller, "gale-rx.log"), records)):
                    if rows is None:
                        os.remove(path)
                        continue
                    with open(path, "w") as f:
                        for row in rows:
                            f.write(json.dumps(row) + "\n")
                probe = Probe(keys=keys, window=self.run_py(home, "window", "90", "110"))
                w = lq.Watch("gangleri", "har", probe=probe).begin()
                error = (f"har: its core holds the {mode} decode of the bytes sent, DEC-0e5a14222c3d: "
                         'not within 180000 ms; last seen {"row":"none"}')
                step = {"name": mode, "mode": mode, "ok": False, "error": error}
                lines = []
                rc = pl.report({"ok": False, "steps": [step]}, 1, "log", "gangleri", "har", lines.append, w)
                return rc, lines[0]

            before = {"event": "burst", "waveform": "110B-AppC", "burst": 356, "mode": "C3200VL",
                      "wall": 85, "bytes": 0}
            after = dict(before, burst=357, mode="C4800VS", wall=120, modem_verdict="decode-failed")
            self.assertEqual(report("C4800US", [before, after]), (0,
                lq.PREFIX + "gangleri to har: C4800US: the far station's core never held the decode: "
                "gangleri keyed (gale-key's last key timestamp rose 21 to 22); har: its 110B-AppC decoder logged "
                "no burst in the send window between burst 356 (C3200VL) and burst 357 (C4800VS)"))
            for events, keys in (([], (21, 22)), ([before], (21, 22)), ([after], (21, 22)),
                                 ([before, after], (21, 21)),
                                 ([before, dict(after, waveform="110D")], (21, 22)),
                                 ([before, {"event": "start", "wall": 95}, after], (21, 22)),
                                 ([before, {"event": "start", "wall": 115}, after], (21, 22))):
                with self.subTest(events=events, keys=keys):
                    self.assertEqual(report("C4800US", events, keys=keys)[0], 1)

            burst = {"event": "burst", "wall": 100, "waveform": "110D", "rate": 3200, "burst": 100,
                     "mode": "D6U", "bytes": 192, "modem_verdict": "no-eom"}
            # Neither legacy live-110a events nor controller refusals prove a standalone sync.
            self.assertEqual(report("D6U", [burst])[0], 1)
            eom = dict(burst, burst=25, mode="D8M", rate=6400, bytes=26, eom=True,
                       modem_verdict="accepted", sha256="4cd10968e57d" + "0" * 52)
            feed = {"event": "feed", "wall": 101, "burst": 25, "ok": True}
            self.assertEqual(report("D8M", [eom, feed])[0], 1)
            matching = dict(eom, sha256="0e5a14222c3d" + "0" * 52)
            for events in ([matching], [eom, matching], [dict(eom, mode="D6M")], [dict(eom, eom=False)],
                           [dict(eom, sha256=None)], [dict(eom, sha256="invalid")]):
                with self.subTest(events=events):
                    rc, line = report("D8M", events)
                    self.assertEqual(rc, 1, line)
                    self.assertTrue(line.startswith("FAIL "), line)
            self.assertEqual(report("D8M", [eom], keys=(21, 21))[0], 1)
            failed = {"event": "live-burst", "t": "1970-01-01T00:01:40.000Z", "radio": "radio1",
                      "waveform": "110D", "burst": 101, "ok": False, "bytes": 0, "why": "the burst carries no bytes"}
            # The standalone 110D unit feeds gale-rx without a live-110a burst event.
            decoded = dict(failed, mode="D8U", bytes=26, eom=True, sha256="136b3631dee07537",
                           ok=True, delivered=1, why=None)
            rc, detail = report("D8U", [], [decoded])
            self.assertEqual(rc, 1, detail)
            self.assertIn("decoded 26 bytes with EOM, payload mismatch", detail)
            self.assertIn("DEC-136b3631dee0", detail)
            self.assertIn("SIS delivered 1", detail)
            self.assertNotIn("byte diff", detail)  # no core reader in this legacy report
            self.assertNotIn('"row":"none"', detail)
            rc, detail = report("D8U", [], [dict(decoded, ok=False, delivered=0)])
            self.assertEqual(rc, 1, detail)
            self.assertIn("SIS delivered 0", detail)
            rc, detail = report("D8U", [], [dict(decoded, sha256="0e5a14222c3d0000"), decoded])
            self.assertEqual(rc, 1, detail)
            self.assertNotIn("payload mismatch", detail)
            for other in (dict(decoded, mode="D8M"), dict(decoded, eom=False),
                          dict(decoded, sha256="0e5a14222c3d0000"), dict(decoded, sha256="bad"),
                          dict(decoded, t="1970-01-01T00:00:01Z")):
                rc, detail = report("D8U", [], [other])
                self.assertEqual(rc, 1, detail)
                self.assertNotIn("payload mismatch", detail)
            empty = dict(burst, burst=101, mode="D6M", bytes=0, modem_verdict="decode-failed", ok=False)
            for events, records in (([], [failed]), (None, [failed]), ([empty], []),
                                    ([dict(empty, ok=None)], [failed])):
                with self.subTest(events=events):
                    self.assertEqual(report("D6M", events, records)[0], 1)
            refusal = dict(failed, why="no such radio in the radio table")
            self.assertEqual(report("C4800US", [before, after], [refusal])[0], 1)
            for events, records, keys in (([], [], (21, 22)), ([empty], [failed], (21, 21)),
                                          ([], [dict(failed, why="no such radio in the radio table")], (21, 22)),
                                          ([], [dict(failed, t="1970-01-01T00:00:01.000Z")], (21, 22)),
                                          ([dict(burst, modem_verdict="accepted")], [failed], (21, 22))):
                with self.subTest(events=events, records=records, keys=keys):
                    rc, line = report("D6M", events, records, keys)
                    self.assertEqual(rc, 1, line)
                    self.assertTrue(line.startswith("FAIL "), line)

    def test_consecutive_silent_modes_require_the_original_live_decoder(self):
        with self.scratch() as home:
            decoder = Path(home) / "greybeard-ale/local/live-110a/radio"
            decoder.mkdir(parents=True)
            rx = Path(home) / ".local/share/greybeard-ale/private/rx-sched"
            rx.mkdir(parents=True)
            (rx / "gale-rx.log").touch()
            now = time.time() - 60
            start = dict(event="start", modem_pid=1, wall=now)
            burst = dict(event="burst", waveform="110B-AppC", mode="C3200VL", burst=4, wall=now + 1)

            def judge(mode, offset, events, keys=(5, 6), run=now):
                (decoder / "events.jsonl").write_text("".join(json.dumps(e) + "\n" for e in events))
                t = now + offset
                win = self.run_py(home, "window", str(t - 3), str(t + 6))
                ticks = iter([t, t + 1])
                w = lq.Watch("gangleri", "har", Probe(keys, win), lambda: next(ticks), run).begin()
                return w.judge(mode, kind="payload", mode=mode, payload="0e5a14222c3d")

            events = [start, burst]
            for mode, offset in (("C4800US", 10), ("C4800VS", 30)):
                self.assertIn("PID", judge(mode, offset, events) or "")
            for bad in ([burst], [dict(start, modem_pid=99999999), burst],
                        events + [dict(start, wall=now + 5)], events + [dict(event="stop", wall=now + 10)]):
                self.assertIsNone(judge("C4800US", 10, bad))
            self.assertIsNone(judge("C4800US", 10, [dict(start, modem_pid=os.getpid(), wall=1), burst]))
            self.assertIsNone(judge("D6U", 10, events))
            self.assertIsNone(judge("C4800US", 10, events, keys=(5, 5)))
            self.assertIsNone(judge("C4800US", 10, events, run=now + 2))
            (rx / "gale-rx.log").unlink()
            self.assertIsNone(judge("C4800US", 10, events))

    def test_rejudge_requires_frozen_send_and_later_burst(self):
        mt = pl.mode_table
        wave = "110B-AppC"
        win = {"bursts": [], "carriers": 0, "before": {wave: [85, 356, "C3200VL"], "110D": [84, 355, "D7U"]}}
        with self.scratch() as tmp:
            table, local = Path(tmp) / "table.jsonl", Path(tmp) / "modes"
            mt.write_table(table, {key: mt.blank(key) for key in mt.offered()})
            with mock.patch.object(mt, "TABLE", table), mock.patch.object(mt, "LOCAL", local), \
                    mock.patch.object(lq, "run_on", return_value={"ale": "a"*40, "core": "b"*40}):
                # Always populate the scratch table, even in a --no-table or remote gate.
                with mock.patch.dict(os.environ, GALE_NO_TABLE="0", GALE_REMOTE_MODE_ROWS=""), \
                        mock.patch.object(mt, "utc", return_value="2026-12-14T06:00:00Z"), \
                        mt.recording(str, table=table, directory=local):
                    for mode in ("C4800US", "C4800VS", "C9600L", "D10S"):
                        error = (f'har: its core holds the {mode} decode of the bytes sent, DEC-0e5a14222c3d: '
                                 'not within 180000 ms; last seen {"row":"none"}')
                        result = {"ok": False, "steps": [{"mode": mode, "ok": False, "error": error}]}
                        ticks = iter([93, 105])
                        probe = Probe(window=win, keys=(5, 5 if mode == "C9600L" else 6))
                        w = lq.Watch(*mt.PAIR, probe, lambda: next(ticks), matrix_start=80).begin()
                        self.assertEqual(pl.report(result, 1, "log", *mt.PAIR, lambda _: None, w), 1)
                original = mt.read(table)
                snapshot = {p: p.read_bytes() for p in Path(tmp).rglob("*") if p.is_file()}
                args = ["--since", "1970-01-01T00:00:00Z", "--exclude", "C4800VS,D8S"]
                lines = []
                probe = mock.Mock()
                probe.window.return_value = win
                lq.rejudge(["--since", "2026-12-15T00:00:00Z"], probe, lines.append)
                probe.window.assert_not_called()
                win["live_pid"] = 1
                lq.rejudge(args + ["--apply"], probe, lines.append)
                probe.window.assert_called_once_with("har", 90, 110)
                self.assertEqual(mt.read(table), original)
                win["after"] = {"110D": [125, 358, "D7U"]}
                lq.rejudge(args + ["--apply"], probe, lines.append)
                self.assertEqual(mt.read(table), original)
                win["after"][wave] = [120, 357, "C4800VS"]
                for flags in ([], ["--dry-run"]):
                    lq.rejudge(args + flags, probe, lines.append)
                    self.assertIn("DRY RUN", lines[-2])
                    self.assertIn("burst 357 (C4800VS)", lines[-2])
                    self.assertEqual({p: p.read_bytes() for p in Path(tmp).rglob("*") if p.is_file()}, snapshot)
                win["bursts"] = [GOOD]
                lq.rejudge(args + ["--apply"], probe, lines.append)
                self.assertEqual(mt.read(table), original)
                win["bursts"] = []
                lq.rejudge(args + ["--apply"], probe, lines.append)
                updated = mt.read(table)
                key = ("C4800US", "A>B")
                self.assertEqual([k for k in updated if updated[k] != original[k]], [key])
                self.assertEqual(updated[key]["result"], "LINK QUALITY")
                self.assertIn("last key timestamp rose 5 to 6", lines[-2])
                self.assertIn(updated[key]["cause"], table.with_suffix(".md").read_text())
                refused = {"key_used": 6, "payloads": {"0e5a14222c3d": "refused"}}
                self.assertIsNone(pl.air_miss(result, watch(Probe(window=win, ale=[{"key_used": 5}, {}, refused]))))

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

    def test_arq_key_completions_in_the_exchange(self):
        with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as home:
            log = Path(home) / ".local/share/greybeard-ale/private/rx-sched/gale-rx.log"
            log.parent.mkdir(parents=True)
            log.write_text("".join(json.dumps({"event": "arq-frame-done", "ok": ok,
                                              "t": f"1970-01-01T00:01:{sec}Z"}) + "\n"
                                   for sec, ok in [(30, True), (40, True), (41, False)]))
            events = self.run_py(home, "arq", "99", "102")
            self.assertEqual([(e["at"], e["ok"]) for e in events], [(100, True), (101, False)])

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
