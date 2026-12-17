#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""tools/ale_rlsu.py's traffic listen and the reply's go at its slot, through tools/ale_ctl.py.

  python3 -I tests/test_ale_rlsu.py

MIL-STD-188-141B Notice 1 §C.5.2.4.2.3: the responder listens on a traffic channel for about 800 ms "to determine
occupancy" and keys its response at §C.5.2.4.2.10.2's time (920 ms after the call's end). Table C-XXXII's
AsyncTrafCheck sends the LE_Handshake on FinishedListening and has no branch that withholds it; listen before transmit
(§C.5.2.4.2.1) binds a scanning call or a sound. So the reply keys in its slot whatever the listen reads, and the
listen is logged.

No decoder, generator, radio or socket: the endpoint is driven in process, its sample clock and its waveform renderer
stood in. The addresses and levels are made up, never a station's.
"""
import argparse
import io
import json
import os
import shutil
import sys
import tempfile
import time
import types
import unittest
import unittest.mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import ale_ctl  # noqa: E402
import ale_rlsu  # noqa: E402

SELF, PEER = "TESTA1", "TESTB2"   # stand-in addresses
NUMBERS = {SELF: 1, PEER: 2}
RATE = 48000
BLOCK = 1920                       # 40 ms at 48 kHz, as ale3g-decode --bw0-levels reads
NOISE = -50.0                      # made up: the receive noise when the busy threshold was measured
BUSY = NOISE + 4.0                 # the threshold: that noise plus ale-link's 4 dB busy margin
SVC = "test-svc"


class Client:
    def __init__(self):
        self.lines = []

    def sendall(self, data):
        self.lines.extend(data.decode("ascii").splitlines())


def endpoint(test, prepare=True, lead_ms=100.0):
    d = tempfile.mkdtemp(prefix="ale-rlsu.", dir=os.environ.get("TMPDIR") or None)
    test.addCleanup(shutil.rmtree, d, True)
    path = os.path.join(d, "a.json")
    with open(path, "w") as f:
        json.dump(NUMBERS, f)
    args = argparse.Namespace(addresses=path, decoder="d", generator="g", group="239.0.0.1",
                              clock_file=os.path.join(d, "clock.json"), tx_dir=d, port=0, rtp_port=0, channel=3,
                              iface="", rate=RATE, busy_dbfs=BUSY, order_lead_ms=lead_ms, idle_s=30,
                              prepare_reply=prepare)
    setattr(args, "self", SELF)
    e = ale_rlsu.Endpoint(args)
    e.client = Client()
    e.rendered = []

    def check_output(cmd, timeout):
        e.rendered.append(cmd)
        return json.dumps({"start_s": 0.01, "symbols_n": 1216, "seconds": 0.53}).encode()
    render = unittest.mock.patch.object(ale_rlsu.subprocess, "check_output", check_output)
    render.start()
    test.addCleanup(render.stop)
    return e


class Stream:
    """The endpoint's sample clock: sample 0 is at base (Unix seconds)."""

    def __init__(self, e, base):
        self.e, self.base, self.sample = e, base, 0
        e.clock = lambda sample: self.base + sample / RATE

    def at(self):
        return self.base + self.sample / RATE

    def blocks(self, seconds, level):
        """seconds of 40 ms blocks at level (a number, or a function of the block's index)."""
        for i in range(round(seconds / 0.040)):
            self.sample += BLOCK
            lv = level(i) if callable(level) else level
            self.e.receive({"level_dbfs": lv, "end_sample": self.sample, "samples": BLOCK})
            self.e.tick()

    def call(self):
        """A scanning call to SELF and PEER's individual call after it: (call end, Unix seconds). The call's samples
        are the caller's burst, read busy."""
        start = self.sample
        self.blocks(0.52, NOISE + 20)
        self.e.receive({"verdict": "pass", "pdu": {"pdu": "RLSU_Scanning_Call", "called_address": NUMBERS[SELF]},
                        "start_sample": start, "end_sample": self.sample})
        start = self.sample
        self.blocks(0.52, NOISE + 20)
        member, group = divmod(NUMBERS[PEER], 32)
        self.e.receive({"verdict": "pass", "pdu": {"pdu": "RLSU_Call", "caller_member": member, "caller_group": group,
                                                   "called_member": NUMBERS[SELF] // 32, "call_type": 1},
                        "start_sample": start, "end_sample": self.sample})
        return self.at()


def manager(events):
    r = types.SimpleNamespace(conf={"ale-rlsu-addresses": "x"}, grants={SVC: ("ale",)},
                              claim_by_id=lambda cid: {"service": SVC, "claim": cid} if cid == "C-1" else None,
                              log=lambda ev, **kw: events.append((ev, kw)))
    return ale_ctl.Manager(r)


def run_reply(test, floor, prepare=True):
    """Today's shape, end to end through the endpoint and the controller: a call heard, the called station's reply
    prepared, the traffic listen read at floor dBFS for 0.9 s after the call's end, every RLSU_CLEAR line handed to
    the controller as ale-link's reader does; then the controller asked for the reply's go at the start of its PTT
    lead (gale-key's rlsu_gate). (go, endpoint, manager, events, call end)."""
    e = endpoint(test, prepare=prepare)
    # The stream runs so that the call ends 0.86 s before now: the go is asked at the slot's PTT lead.
    lead_in = 1.04 + 2.0
    s = Stream(e, time.time() - 0.86 - lead_in)
    s.blocks(2.0, NOISE)
    end = s.call()
    e.tick()
    test.assertIsNotNone(e.frame, "the reply is prepared at once")
    test.assertEqual(e.frame["state"], "responding")
    n = e.frame["number"]
    events = []
    m = manager(events)
    m.frames[n] = {"claim": "C-1", "file": "f", "peer": PEER, "state": "responding", "ms": 530,
                   "rlsu_latest": end + 1.012, "rlsu_end": end}
    sent = len(e.client.lines)
    s.blocks(0.9, floor)
    for line in e.client.lines[sent:]:
        if line.startswith("RLSU_CLEAR "):
            m.on_line(line)
    go = m.rlsu_ready(n, "C-1")
    return go, e, m, events, end


class Expiry(unittest.TestCase):
    def test_caller_deadline_from_measured_playback(self):
        e = endpoint(self)
        e.attempt = {"peer": PEER, "phase": "listen"}
        e.frame = {"peer": PEER, "state": "calling", "lead": .010, "pdu_s": 1.12}
        e.tx_done("TXDONE", {"start": "10.059"})
        # 11.199 played_end includes the 10 ms tail. Allow both propagation legs,
        # a complete BW0 handshake, processing and one decoder read.
        self.assertAlmostEqual(e.attempt["call_end"], 11.189)
        deadline = 11.189 + .920 * 1.1 + (2 * 192 + 1472 + 128) / 2400 + .040
        self.assertAlmostEqual(e.attempt["until"], deadline)

    def test_listen_expiry_reports_sample_evidence(self):
        e = endpoint(self)
        for level in (None, NOISE, BUSY + 1):
            e.command(f"LINK {PEER}")
            e.attempt["until"] = 0
            if level is not None:
                Stream(e, time.time() - 1).blocks(.04, level)
            else:
                e.tick()
            line = e.client.lines[-1]
            self.assertIn("(listen)", line)
            if level is None:
                self.assertIn("no timed levels", line)
            else:
                self.assertIn("age_ms=", line)
                self.assertIn(f"busy_dbfs={BUSY:.1f}", line)
                self.assertIn("quiet_ms=40" if level == NOISE else "quiet_ms=0", line)
            self.assertIsNone(e.frame)

    def test_expiry_names_the_phase(self):
        e = endpoint(self)
        for phase in ("listen", "answer", "reply"):
            e.attempt = {"peer": PEER, "phase": phase, "until": 0}
            e.tick()
            self.assertIsNone(e.attempt)
            detail = " no timed levels" if phase == "listen" else ""
            self.assertEqual(e.client.lines[-1], f"FAILED {PEER} RLSU channel or response window elapsed ({phase}){detail}")


class ReplyKeysInItsSlot(unittest.TestCase):
    def test_a_floor_risen_4_5_db_still_keys_the_reply_in_its_slot(self):
        # 2026-12-07: the noise rose over the threshold measured earlier; every block of the traffic listen read busy,
        # no RLSU_CLEAR said clear, and gale-key refused the reply at its PTT deadline. The standard keys it.
        go, e, m, events, end = run_reply(self, NOISE + 4.5)
        self.assertTrue(go, "the reply's go at its slot, though the listen read busy")
        listen = m.rlsu_listen(e.frame["number"])
        self.assertFalse(listen["clear"])
        self.assertEqual(listen["max_dbfs"], NOISE + 4.5)

    def test_floors_3_to_5_db_over_the_measured_noise_each_key_in_the_slot(self):
        # Block levels wander round the floor: every third block 1.2 dB over it, the others 0.8 dB under.
        for rise in (3.0, 4.0, 5.0):
            with self.subTest(rise=rise):
                go, e, m, _events, _end = run_reply(self, lambda i: NOISE + rise + (1.2 if i % 3 == 0 else -0.8))
                self.assertTrue(go)
                self.assertFalse(m.rlsu_listen(e.frame["number"])["clear"], "the listen read busy")

    def test_a_quiet_listen_keys_the_reply_too(self):
        go, e, m, _events, _end = run_reply(self, NOISE)
        self.assertTrue(go)
        self.assertTrue(m.rlsu_listen(e.frame["number"])["clear"])

    def test_the_go_still_ends_with_the_slot(self):
        go, e, m, _events, end = run_reply(self, NOISE + 4.5)
        m.frames[e.frame["number"]]["rlsu_latest"] = time.time() - 0.001
        self.assertIsNone(m.rlsu_ready(e.frame["number"], "C-1"), "past its latest start, no go")

    def test_no_go_without_the_claim_or_the_grant(self):
        go, e, m, _events, _end = run_reply(self, NOISE + 4.5)
        n = e.frame["number"]
        self.assertIsNone(m.rlsu_ready(n, "C-other"))
        m.r.grants = {}
        self.assertIsNone(m.rlsu_ready(n, "C-1"))

    def test_an_unprepared_reply_is_ordered_at_its_time_over_a_busy_listen(self):
        e = endpoint(self, prepare=False, lead_ms=100.0)
        # The call ends 0.5 s before now: its order is due at 0.82 s (REPLY_S less the lead).
        s = Stream(e, time.time() - 0.5 - 3.04)
        s.blocks(2.0, NOISE)
        end = s.call()
        s.blocks(0.5, NOISE + 4.5)
        self.assertIsNone(e.frame, "not ordered before REPLY_S less the lead")
        order_at = end + ale_rlsu.REPLY_S - 0.1
        time.sleep(max(0.0, order_at - time.time()) + 0.005)
        for _ in range(10):
            s.blocks(0.04, NOISE + 4.5)   # the listen runs on to ORDER_LISTEN_S, then the reply is ordered
        self.assertLess(time.time(), end + ale_rlsu.REPLY_MAX_S - 0.1, "still inside the window to order it")
        self.assertIsNotNone(e.frame, "ordered at its time, the listen busy throughout")
        self.assertEqual(e.frame["state"], "responding")

    def test_caller_tracks_a_risen_floor_but_a_burst_still_holds_the_call(self):
        e = endpoint(self)
        s = Stream(e, time.time() - 14)
        floor = NOISE + 5
        s.blocks(12, floor)
        s.blocks(2, floor + 6)
        e.command(f"LINK {PEER}")
        e.tick()
        self.assertIsNone(e.frame)
        s.blocks(2.04, floor)
        self.assertIsNotNone(e.frame)
        self.assertEqual(e.frame["state"], "calling")

    def test_local_key_preserves_floor_and_idle_listen(self):
        e = endpoint(self)
        s = Stream(e, 1000)
        with unittest.mock.patch.object(ale_rlsu.time, "time", s.at):
            s.blocks(1, NOISE)
            e.command("LOCAL-TX ON")
            s.blocks(2, NOISE - 15)
            self.assertEqual(e.call_busy, BUSY)
            e.command("LOCAL-TX OFF")
            e.command(f"LINK {PEER}")
            s.blocks(1.96, NOISE)
            self.assertIsNone(e.frame)
            s.blocks(0.08, NOISE)
            self.assertEqual(e.frame["state"], "calling")

    def test_learning_restarts_with_first_whole_block_after_recovery(self):
        e = endpoint(self)
        s = Stream(e, 1000)
        with unittest.mock.patch.object(ale_rlsu.time, "time", s.at):
            s.blocks(1, NOISE)
            e.command("LOCAL-TX ON")
            e.command("LOCAL-TX OFF")
            s.blocks(0.28, NOISE - 15)
            self.assertFalse(e.noise)
            s.blocks(0.96, NOISE - 5)
            self.assertEqual(e.call_busy, BUSY)
            s.blocks(0.04, NOISE - 5)
            self.assertEqual(e.call_busy, BUSY - 5)

    def test_early_local_tx_off_does_not_shorten_recovery_after_txdone(self):
        e = endpoint(self)
        s = Stream(e, 1000)
        with unittest.mock.patch.object(ale_rlsu.time, "time", s.at):
            e.command(f"LINK {PEER}")
            s.blocks(2.04, NOISE)
            e.command("LOCAL-TX ON")
            e.command("LOCAL-TX OFF")
            s.blocks(1.2, NOISE - 15)
            e.command(f"TXDONE 1 start={s.at()}")
            e.command(f"RELEASE {PEER}")
            s.blocks(0.28, NOISE - 15)
            self.assertFalse(e.noise)
            self.assertEqual(e.call_busy, BUSY)

    def test_muted_blocks_do_not_set_the_caller_floor(self):
        e = endpoint(self)
        s = Stream(e, time.time() - 3.04)
        s.blocks(1, -120.0)
        e.command(f"LINK {PEER}")
        s.blocks(2.04, NOISE)
        self.assertIsNotNone(e.frame)

    def test_the_caller_still_listens_before_its_call(self):
        # §C.5.2.4.2.1: listen before a scanning call. A busy channel holds the call.
        e = endpoint(self)
        s = Stream(e, time.time() - 3.0)
        e.command(f"LINK {PEER}")
        s.blocks(2.4, NOISE + 4.5)
        self.assertIsNone(e.frame, "no call over a busy channel")
        s.blocks(2.4, NOISE)
        self.assertIsNotNone(e.frame)
        self.assertEqual(e.frame["state"], "calling")


class TheListenIsLogged(unittest.TestCase):
    def test_rlsu_clear_carries_the_listen_s_span_its_highest_block_and_the_threshold(self):
        go, e, m, events, end = run_reply(self, lambda i: NOISE + (6.0 if i == 10 else 0.0))
        lines = [ln for ln in e.client.lines if ln.startswith("RLSU_CLEAR ")]
        self.assertTrue(lines)
        self.assertRegex(lines[-1], r"^RLSU_CLEAR \d+ until=\d+\.\d{6} quiet_since=(-|\d+\.\d{6}) "
                                    r"quiet_end=(-|\d+\.\d{6}) max_dbfs=(-|-?\d+\.\d) busy_dbfs=-?\d+\.\d busy=[01] final=[01]$")
        listen = m.rlsu_listen(e.frame["number"])
        self.assertEqual(listen["max_dbfs"], NOISE + 6.0, "the 0.44 s block over the threshold")
        self.assertEqual(listen["busy_dbfs"], BUSY)
        self.assertFalse(listen["clear"], "a block over the threshold 0.44 s after the end: outside the call tail")
        self.assertAlmostEqual(listen["quiet_since_ms"], 440.0, delta=0.2)
        self.assertAlmostEqual(listen["quiet_end_ms"], 880.0, delta=0.2)
        self.assertIsNone(listen["until_ms"])

    def test_the_highest_block_counts_only_from_the_call_s_end_to_0_9_s_after(self):
        e = endpoint(self)
        s = Stream(e, 1000.0)
        s.blocks(1.0, NOISE + 30)          # the call itself
        end = s.at()
        s.blocks(0.48, NOISE)
        s.blocks(0.04, NOISE + 3)          # inside
        s.blocks(0.40, NOISE)
        s.blocks(0.04, NOISE + 9)          # 0.92 s after: outside
        self.assertEqual(e.listen_max(end), NOISE + 3)
        self.assertEqual(e.listen_max(end - 0.02), NOISE + 3, "the block holding the call's end is the call's")
        self.assertIsNone(e.listen_max(s.at() + 1.0), "no block heard: none")
        self.assertIn("max_dbfs=-", e.listen_line(s.at() + 1.0, s.at() + 1.0))

    def test_the_controller_logs_the_first_listen_and_each_change_of_its_verdict(self):
        go, e, m, events, end = run_reply(self, NOISE)
        listens = [kw for ev, kw in events if ev == "ale-rlsu-listen"]
        self.assertGreaterEqual(len(listens), 2, "busy while the listen ran, then clear")
        self.assertFalse(listens[0]["clear"])
        for a, b in zip(listens, listens[1:]):
            self.assertNotEqual(a["clear"], b["clear"], "one line per change, not per RLSU_CLEAR")
        self.assertTrue(listens[-1]["clear"])
        self.assertGreater(listens[-1]["until_ms"], 800)
        self.assertEqual(listens[-1]["frame"], e.frame["number"])

    def test_the_go_logs_what_the_listen_read_once(self):
        go, e, m, events, end = run_reply(self, NOISE + 4.5)
        m.rlsu_ready(e.frame["number"], "C-1")
        ready = [kw for ev, kw in events if ev == "ale-rlsu-ready"]
        self.assertEqual(len(ready), 1)
        self.assertEqual(ready[0]["clear"], False)
        self.assertEqual(ready[0]["max_dbfs"], NOISE + 4.5)
        self.assertEqual(ready[0]["busy_dbfs"], BUSY)
        self.assertIn("quiet_since_ms", ready[0])
        self.assertIn("quiet_end_ms", ready[0])

    def test_a_go_with_no_rlsu_clear_logs_its_absence(self):
        events = []
        m = manager(events)
        m.frames["5"] = {"claim": "C-1", "rlsu_latest": time.time() + 0.5, "rlsu_end": time.time() - 0.5}
        self.assertTrue(m.rlsu_ready("5", "C-1"))
        self.assertEqual(events, [("ale-rlsu-ready", {"frame": "5", "rlsu_clear": "absent"})])
        self.assertEqual(m.rlsu_listen("5"), {"rlsu_clear": "absent"})
        self.assertIsNone(m.rlsu_listen("6"))

    def test_a_malformed_rlsu_clear_is_not_taken(self):
        events = []
        m = manager(events)
        m.frames["5"] = {"claim": "C-1", "rlsu_latest": time.time() + 0.5, "rlsu_end": 100.0}
        m.on_line("RLSU_CLEAR 5 until=1.0")
        m.on_line("RLSU_CLEAR 5 until=x quiet_since=- quiet_end=- max_dbfs=- busy_dbfs=-46.0")
        self.assertEqual(events, [])
        m.on_line("RLSU_CLEAR 5 until=0.000000 quiet_since=- quiet_end=- max_dbfs=- busy_dbfs=-46.0")
        self.assertEqual(events, [("ale-rlsu-listen", {"frame": "5", "clear": False, "until_ms": None,
                                                       "quiet_since_ms": None, "quiet_end_ms": None,
                                                       "max_dbfs": None, "busy_dbfs": -46.0,
                                                       "busy": None, "final": False})])


def commands(e):
    """The (command, argument) of each handshake the endpoint rendered."""
    out = []
    for cmd in e.rendered:
        out.append(tuple(int(next(a for a in cmd if a.startswith(k + "=")).split("=")[1])
                         for k in ("command", "argument")))
    return out


class BusyListenSendsContinue(unittest.TestCase):
    """141B Appendix C, R_Listen (Table C-XXXI in the standard's copy): FinishedListening with the traffic channel
    occupied sends LE_Hshake(CONTINUE, NO_TRAF_CHAN, Table C-XXIV reason 2) and goes to R_Continue, then Scanning:
    the responder is not linked. Vacant sends COMMENCE with the traffic channel."""

    def test_no_blocks_after_call_orders_commence_on_wall_time(self):
        for lead, order_ms in ((252, 760), (100, 820), (0, 920)):
            with self.subTest(lead=lead), unittest.mock.patch.object(time, "time") as now:
                e = endpoint(self, prepare=False, lead_ms=lead)
                now.return_value = 1000.0
                end = Stream(e, now.return_value).call()
                now.return_value = end + (order_ms - 1) / 1000
                e.tick()
                self.assertIsNone(e.frame)
                now.return_value = end + order_ms / 1000
                e.tick()
                self.assertIs(e.frame["busy"], False)
                self.assertEqual(commands(e), [(1, 3)])
                self.assertTrue(828 <= order_ms + lead <= 1012)

    def test_no_blocks_after_call_finalize_the_prepared_reply_before_the_slot(self):
        with unittest.mock.patch.object(time, "time") as now:
            e = endpoint(self)
            now.return_value = 1000.0
            end = Stream(e, now.return_value).call()
            now.return_value = end
            e.tick()
            n = e.frame["number"]
            m = manager([])
            m.frames[n] = {"claim": "C-1", "rlsu_latest": end + 1.012, "rlsu_end": end,
                           "rlsu_target": end + 0.920, "alt": "a"}
            m.alts[n] = "a"
            for elapsed in (0.759, 0.760):
                now.return_value = end + elapsed
                e.tick()
                for line in e.client.lines:
                    if line.startswith("RLSU_CLEAR "):
                        m.on_line(line)
                e.client.lines.clear()
                self.assertEqual(m.frames[n]["rlsu_listen"]["final"], elapsed == 0.760)
            now.return_value = end + 0.860
            self.assertTrue(m.rlsu_ready(n, "C-1"))
            self.assertIs(m.rlsu_listen(n)["busy"], False)
            self.assertFalse(m.rlsu_busy(n))
            self.assertEqual(commands(e)[0], (1, 3))
            # A radio head can release COMMENCE without binding the alternative.
            del m.frames[n]["alt"]
            self.assertTrue(m.rlsu_ready(n, "C-1"))
            e.command(f"TXDONE {n} start={end + 0.920 - 0.01:.6f}")
            self.assertEqual(e.linked["role"], "called")
            self.assertTrue(828 <= e.linked["reply_ms"] <= 1012)

    def test_lost_endpoint_cannot_release_commence_at_the_target(self):
        m = manager([])
        m.alts["5"] = "a"
        m.frames["5"] = {"claim": "C-1", "rlsu_latest": 101.012, "rlsu_end": 100.0,
                         "rlsu_target": 100.920, "alt": "a"}
        with unittest.mock.patch.object(time, "time", return_value=100.919) as now:
            self.assertIs(m.rlsu_ready("5", "C-1"), False)
            now.return_value = 100.920
            self.assertIsNone(m.rlsu_ready("5", "C-1"))

    def test_both_replies_are_rendered_at_once_and_announced_together(self):
        go, e, m, events, end = run_reply(self, NOISE)
        self.assertEqual(commands(e), [(1, 3), (0, 2)], "COMMENCE on channel 3, then CONTINUE NO_TRAF_CHAN")
        tx = [ln for ln in e.client.lines if ln.startswith("TX ")]
        self.assertEqual(len(tx), 1)
        self.assertIn(" alt=", tx[0])

    def test_the_verdict_is_final_once_the_listen_has_run_and_clear_when_quiet(self):
        go, e, m, events, end = run_reply(self, NOISE)
        last = [ln for ln in e.client.lines if ln.startswith("RLSU_CLEAR ")][-1]
        self.assertTrue(last.endswith(" busy=0 final=1"), last)
        self.assertFalse(m.rlsu_busy(e.frame["number"]) if "alt" in m.frames[e.frame["number"]] else False)

    def test_call_tail_is_release_plus_one_receive_block(self):
        e = endpoint(self)
        end = 100.0
        e.quiet_end = end + 0.84
        e.levels.append((end + 0.80, e.quiet_end, NOISE))
        for delay, busy in ((0.032 + BLOCK / RATE, False), (0.073, True)):
            e.quiet_since = end + delay
            self.assertEqual(e.listen_verdict(end, e.quiet_end), (True, busy))
            self.assertEqual("until=0.000000 " in e.listen_line(end, e.quiet_end), busy)

    def test_a_busy_listen_reads_busy_and_final(self):
        go, e, m, events, end = run_reply(self, NOISE + 4.5)
        last = [ln for ln in e.client.lines if ln.startswith("RLSU_CLEAR ")][-1]
        self.assertTrue(last.endswith(" busy=1 final=1"), last)

    def test_the_controller_selects_the_other_reply_on_a_busy_listen(self):
        for floor, busy in ((NOISE, False), (NOISE + 4.5, True)):
            with self.subTest(busy=busy):
                e = endpoint(self)
                s = Stream(e, time.time() - 0.86 - 3.04)
                s.blocks(2.0, NOISE)
                end = s.call()
                e.tick()
                n = e.frame["number"]
                m = manager([])
                m.frames[n] = {"claim": "C-1", "file": "f", "peer": PEER, "state": "responding", "ms": 530,
                               "rlsu_latest": end + 1.012, "rlsu_end": end, "rlsu_target": end + 0.92, "alt": "a"}
                self.assertFalse(m.rlsu_ready(n, "C-1"), "the listen has not run: the go waits for its verdict")
                sent = len(e.client.lines)
                s.blocks(0.9, floor)
                for line in e.client.lines[sent:]:
                    if line.startswith("RLSU_CLEAR "):
                        m.on_line(line)
                self.assertTrue(m.rlsu_ready(n, "C-1"))
                self.assertEqual(m.rlsu_busy(n), busy)

    def test_the_go_does_not_wait_past_the_slot_for_a_verdict(self):
        m = manager([])
        m.frames["5"] = {"claim": "C-1", "rlsu_latest": time.time() + 0.05, "rlsu_end": time.time() - 0.9,
                         "rlsu_target": time.time() - 0.01, "alt": "a"}
        self.assertIsNone(m.rlsu_ready("5", "C-1"), "no verdict at the slot: refuse")

    def test_the_busy_reply_is_not_a_link(self):
        for floor, linked in ((NOISE, True), (NOISE + 4.5, False)):
            with self.subTest(linked=linked):
                go, e, m, events, end = run_reply(self, floor)
                number = e.frame["number"]
                e.client.lines.clear()
                e.command(f"TXDONE {number} start={end + 0.920 - 0.01:.6f}")
                self.assertEqual(e.linked is not None, linked)
                if not linked:
                    self.assertTrue(any(ln.startswith(f"FAILED {PEER}") and "CONTINUE, NO_TRAF_CHAN" in ln
                                        for ln in e.client.lines), e.client.lines)

    def test_an_unprepared_reply_is_rendered_for_what_the_listen_read(self):
        for floor, want in ((NOISE, (1, 3)), (NOISE + 4.5, (0, 2))):
            with self.subTest(want=want):
                e = endpoint(self, prepare=False, lead_ms=100.0)
                s = Stream(e, time.time() - 0.5 - 3.04)
                s.blocks(2.0, NOISE)
                end = s.call()
                s.blocks(0.5, floor)
                time.sleep(max(0.0, end + ale_rlsu.REPLY_S - 0.1 - time.time()) + 0.005)
                for _ in range(10):
                    s.blocks(0.04, floor)   # the listen runs on to ORDER_LISTEN_S, then the reply is ordered
                self.assertEqual(commands(e), [want])

    def test_the_caller_records_a_continue_no_traf_chan_reply_as_a_failure(self):
        e = endpoint(self)
        e.attempt = {"peer": PEER, "role": "caller", "phase": "reply", "call_end": 100.0, "until": 1e12}
        e.clock = lambda sample: sample
        pdu = {"pdu": "RLSU_Handshake", "link_id": ale_rlsu.link_id(NUMBERS[SELF], NUMBERS[PEER]),
               "command": 0, "argument": 2}
        e.receive({"verdict": "pass", "pdu": pdu, "start_sample": 100.92, "end_sample": 101.5})
        self.assertIsNone(e.linked)
        self.assertIsNone(e.attempt)
        self.assertTrue(any(ln.startswith(f"FAILED {PEER}") and "NO_TRAF_CHAN" in ln for ln in e.client.lines),
                        e.client.lines)

    def test_the_caller_still_links_on_commence(self):
        e = endpoint(self)
        e.attempt = {"peer": PEER, "role": "caller", "phase": "reply", "call_end": 100.0, "until": 1e12}
        e.clock = lambda sample: sample
        pdu = {"pdu": "RLSU_Handshake", "link_id": ale_rlsu.link_id(NUMBERS[SELF], NUMBERS[PEER]),
               "command": 1, "argument": 3}
        e.receive({"verdict": "pass", "pdu": pdu, "start_sample": 100.92, "end_sample": 101.5})
        self.assertEqual(e.linked["role"], "caller")


class Coexistence(unittest.TestCase):
    """One fake radio head, two modem control sockets and a single multicast source."""

    def setUp(self):
        import gale_rx
        self.rx = gale_rx
        conf = {"ale-link": "ale-link", "ale-rlsu-addresses": "map", "ale-rlsu-generator": "gen",
                "ale-rlsu-decoder": "decode", "ale-rlsu-channel": "0", "ale-rlsu-busy-dbfs": "-50",
                "ale-rlsu-order-lead-ms": "100", "ale-audio-source": "rtp:239.1.2.3:5004:lo", "claim-max-s": "60"}
        table = {"service": SVC, "transmit": True, "priority": {"automatic": 1, "operator": 2}}
        self.row = {"label": "C1"}
        self.orders = []
        self.r = r = types.SimpleNamespace(
            conf=conf, pdir=".", unit=lambda: True, unit_spool=lambda: ".", cat_radio=lambda: "radio",
            log=lambda *a, **kw: None, now_text=lambda: "now", claims={}, line=[], grants={SVC: ["ale"]}, tables={SVC: table},
            at={"service": SVC, "channel": "C1"}, channel_of=lambda *a: (self.row, None),
            service_table=lambda req: table, pick_radio=lambda row, receive: ("radio", None),
            claim_tune=lambda *a: None, tuner_busy=lambda: False, table_refusal=lambda *a: None,
            remove_spool=lambda path: None, sha256_of=lambda path: "fake", add_claim=self.add_claim,
            release=lambda c, why: r.claims.pop("radio"), claim_by_id=lambda cid: r.claims.get("radio"),
            unit_ale_order=lambda n, c, order: self.orders.append(order))
        self.m = r.ale = ale_ctl.Manager(r)
        self.m.radio = lambda: ("radio", None)
        self.m.service_refusal = lambda svc: None
        self.m.scan_call_ms = lambda svc: 0
        self.start()

    def start(self):
        with unittest.mock.patch.object(ale_ctl.Proc, "start"):
            self.m.start((SVC, SELF), 0)
        for fd, p in enumerate(self.m.modems.values(), 3):
            p.sock = unittest.mock.Mock()
            p.sock.fileno.return_value = fd
            p.sock.send.side_effect = BlockingIOError
            p.lines = unittest.mock.Mock(return_value=[])

    def add_claim(self, radio, owner, svc, kind, priority, hold, caller, channel, to):
        self.assertFalse(self.r.claims)
        c = dict(claim="C", radio=radio, owner=owner, service=svc, kind=kind, caller=caller,
                 channel=channel, to=to, granted=True, since_mono=0)
        self.r.claims[radio] = c
        return c

    def hear(self, g, *lines):
        p = self.m.modems[g]
        p.lines.return_value = lines
        self.m.handle([p.fileno()])

    def call(self, g):
        self.hear(g, f"CALLED {PEER} to={SELF} end=123.000", f"TX 1 responding {PEER} {g}.wav 100")

    def place(self, g):
        return self.rx.Runner.req_claim(self.r, dict(service=SVC, channel="C1", to=PEER, generation=g))

    def test_book_release_uses_the_claim_modem(self):
        self.call("3g")
        self.m.order_done("1", True, {"keyed": True, "exit": 0}, None)
        self.hear("3g", f"LINKED {PEER} called protocol=rlsu")
        c = self.r.claims["radio"]
        self.m.select("2g")
        self.rx.Runner.req_release(self.r, {"claim": c["claim"]})
        self.assertTrue(b"RELEASE " in self.m.modems["3g"].out)
        self.assertFalse(b"RELEASE " in self.m.modems["2g"].out)
        self.hear("3g", f"UNLINKED {PEER} operator released")
        self.assertFalse(self.r.claims)

    def test_book_release_during_send_reaches_rlsu_when_the_key_ends(self):
        self.place("3g")
        self.m.claims(0)
        c = self.r.claims["radio"]
        e = endpoint(self)
        e.linked_at(PEER, "caller", time.time(), 0)
        e.tick()
        self.hear("3g", e.client.lines.pop())
        self.m.proc.send = e.command
        c["send"] = "message"
        self.m.hold()
        self.hear("3g", e.client.lines.pop())
        self.assertTrue(self.m.held)
        result = self.rx.Runner.req_release(self.r, {"claim": c["claim"]})
        self.assertFalse(result["released"])
        self.assertTrue(e.hold)
        self.m.ride_done(c)
        self.rx.Runner.after_send(self.r, c)
        self.assertTrue(e.linked is None and not e.hold)
        self.hear("3g", e.client.lines.pop())
        self.assertFalse(self.r.claims or self.m.links)

    def test_rlsu_activity_preset_then_idle_and_fresh_hold(self):
        e = endpoint(self)
        e.linked_at(PEER, "caller", 100, 0)
        with unittest.mock.patch("time.time", return_value=101):
            e.tick()
            e.command(f"ACTIVITY {PEER} 120000")
        with unittest.mock.patch("time.time", return_value=162):
            e.tick()
            self.assertTrue(e.linked is not None)
            e.command("HOLD")
        with unittest.mock.patch("time.time", return_value=222):
            e.tick()
            self.assertIsNone(e.linked)
            self.assertFalse(e.hold)

    def test_radio_key_reaches_both_modems(self):
        self.r.key_state = lambda: self.rx.Runner.key_state(self.r)
        for unit in (False, True):
            with self.subTest(unit=unit):
                self.r.unit = lambda: unit
                claim = {"radio": "radio"}
                self.rx.Runner.key_on(self.r, claim)
                self.m.sync_local_tx()
                self.rx.Runner.key_off(self.r, claim)
                for proc in self.m.modems.values():
                    self.assertEqual(proc.out, b"LOCAL-TX ON\nLOCAL-TX OFF\n")
                    proc.out = b""

    def test_gale_key_freezes_rlsu_floor_through_recovery(self):
        self.r.unit = lambda: False
        self.r.key_state = lambda: self.rx.Runner.key_state(self.r)
        claim = {"radio": "radio"}
        e = endpoint(self)
        self.m.modems["3g"].send = e.command
        s = Stream(e, 1000)
        with unittest.mock.patch.object(ale_rlsu.time, "time", s.at):
            s.blocks(1, NOISE)
            self.rx.Runner.key_on(self.r, claim)
            s.blocks(2, NOISE - 15)
            self.assertEqual(e.call_busy, BUSY)
            self.rx.Runner.key_off(self.r, claim)
            s.blocks(0.28, NOISE - 15)
            self.assertFalse(e.noise)
            s.blocks(1, NOISE - 5)
            self.assertEqual(e.call_busy, BUSY - 5)

    def test_same_dwell_and_distinct_control_sockets(self):
        two, three = (self.m.modems[g] for g in ("2g", "3g"))
        import live_110a
        self.assertIsNone(two.feed_argv)
        self.assertIsNone(three.feed_argv)
        args = three.link_argv
        self.assertEqual([args[args.index(k)+1] for k in ("--group", "--rtp-port", "--iface")],
                         ["239.1.2.3", "5004", "lo"])
        self.assertEqual(three.pass_fds, (int(args[args.index("--copy-fd")+1]),))
        self.assertGreaterEqual(two.stdin, 0)
        outputs = [io.BytesIO(), io.BytesIO()]
        dwell = bytes(range(256)) * 375
        live_110a.write_pcm(outputs, dwell)
        self.assertEqual([stream.getvalue() for stream in outputs], [dwell, dwell])
        self.assertNotEqual(two.link_argv[two.link_argv.index("--control")+1].split(":")[1],
                            three.link_argv[three.link_argv.index("--port")+1])
        self.m.handle(self.m.fds())
        for p in (two, three):
            p.lines.assert_called_once()

    def test_answers_in_turn_and_rejects_colliding_frames_and_end_events(self):
        for i, (g, other) in enumerate((("2g", "3g"), ("3g", "2g")), 1):
            self.call(g)
            self.call(other)
            self.hear(other, f"FAILED {PEER} busy")
            self.assertEqual(len(self.orders), i)
            self.assertEqual(self.orders[-1]["standing"], "ale")
            self.assertEqual("rlsu_reply" in self.orders[-1], g == "3g")
            self.assertIn(b"TXFAIL 1", self.m.modems[other].out)
            self.assertEqual(self.r.claims["radio"]["generation"], g)
            self.m.order_done("1", True, {"keyed": True, "exit": 0}, None)
            self.assertIn(b"TXDONE 1", self.m.modems[g].out)
            self.hear(g, f"LINKED {PEER} called")
            self.assertEqual(self.m.last[0]["generation"], g)
            self.hear(g, f"UNLINKED {PEER} done")
            self.assertFalse(self.r.claims)

    def test_operator_and_channel_flags(self):
        for g in ("2g", "3g"):
            self.row["ale_" + g] = False
            with self.assertRaises(self.rx.Refused):
                self.place(g)
            self.call(g)
            self.assertFalse(self.orders)
            self.row["ale_" + g] = True
            self.assertTrue(self.place(g)["granted"])
            self.m.claims(0)
            self.assertIn(f"LINK {PEER}".encode(), self.m.modems[g].out)
            self.hear(g, f"FAILED {PEER} done")
        with self.assertRaises(self.rx.Refused):
            self.place("unknown")

    def test_emcon_refuses_calls_and_answers_of_either_generation(self):
        r = self.r
        r.cat = r.unit_halt = None
        r.tables[SVC].update(messages={"automatic_modes": ["ale"]}, keying={})
        r.unit_key_refusal = lambda *args: None
        r.unit_ale_refusal = lambda: None
        r.unit_revoke = unittest.mock.Mock()
        r.emcon_refusal = unittest.mock.Mock(return_value="EMCON on")
        for name in ("unit_ale_order", "unit_call_gate", "unit_ale_gate"):
            setattr(r, name, types.MethodType(getattr(self.rx.Runner, name), r))
        with unittest.mock.patch.object(self.rx.radio_head, "wav_seconds", return_value=0.1):
            for g in ("2g", "3g"):
                self.call(g)
                self.hear(g, f"FAILED {PEER} refused")
                self.place(g)
                self.m.claims(0)
                self.hear(g, f"TX 2 calling {PEER} call.wav 100", f"FAILED {PEER} refused")
                self.assertIn(b"TXFAIL 1 EMCON on", self.m.modems[g].out)
                self.assertIn(b"TXFAIL 2 EMCON on", self.m.modems[g].out)
        self.assertEqual(r.emcon_refusal.call_count, 4)
        self.assertEqual(r.unit_revoke.call_count, 2)

    def test_grant_required_and_single_modem_defaults(self):
        self.r.grants.clear()
        for g in ("2g", "3g"):
            self.call(g)
        self.assertFalse(self.orders)
        for g, absent in (("2g", "ale-rlsu-addresses"), ("3g", "ale-link")):
            self.m.stop_all()
            with unittest.mock.patch.dict(self.r.conf, {absent: ""}):
                self.start()
                self.assertEqual(list(self.m.modems), [g])
                self.assertEqual(self.m.default_generation(), g)
                self.assertEqual(self.m.modem_port(g), 4790)


if __name__ == "__main__":
    unittest.main()
