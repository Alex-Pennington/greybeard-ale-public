#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""tools/arq_ctl.py: the controller's 5066 node, its gate and its test drop.

The codec and the gate run against a stand-in controller. The pairs run two real s5066-node processes, each behind
its own Manager, over build/s5066-channel (S5066_BUILD names another build directory), as the T1 stand does. Every
node address here is made up, from the node docs' test range."""

import hashlib
import os
import select
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tools"))
import ale_ctl  # noqa: E402
import arq_ctl as aq  # noqa: E402
import gale_rx  # noqa: E402
import sis  # noqa: E402

BUILD = os.environ.get("S5066_BUILD") or os.path.join(os.path.dirname(HERE), "build")
NODE, CHANNEL = os.path.join(BUILD, "s5066-node"), os.path.join(BUILD, "s5066-channel")
A_ADDR, B_ADDR, C_ADDR = 0x0000101, 0x0000102, 0x0000103  # made up
SVC = "amateur"


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


class FakeProc:
    def __init__(self):
        self.service = SVC
        self.sent = []

    def send(self, line):
        self.sent.append(line)


class FakeAle:
    def __init__(self):
        self.proc = FakeProc()
        self.links = {}

    def radio(self):
        return "r1", None


class FakeSis:
    def __init__(self):
        self.answers = []
        self.frames = []

    def client(self, cid):
        return cid

    def _send(self, cid, data):
        self.frames.append((cid, data))
        return True

    def answer(self, cid, req, reject=None):
        self.answers.append((cid, req["sha256"], reject))
        return sis.Server.answer(self, cid, req, reject)


class FakeRunner:
    """The parts of gale_rx.Runner the manager reads."""

    def __init__(self, root, own, peers, conf=None):
        self.pdir = os.path.join(root, "private")
        os.makedirs(os.path.join(root, "local", SVC), exist_ok=True)
        os.makedirs(self.pdir, exist_ok=True)
        self.root = root
        if own is not None:
            with open(os.path.join(root, "local", SVC, aq.OWN_FILE), "w") as f:
                f.write(f"# test value\n0x{own:07X}\n")
        with open(os.path.join(root, "local", SVC, aq.PEERS_FILE), "w") as f:
            f.write("# built\n" + "".join(f"{k} 0x{v:07X}\n" for k, v in peers.items()))
        self.conf = {"sap-operator": "13", "sap-automatic": "14", "s5066-node": NODE}
        self.conf.update(conf or {})
        self.ale = FakeAle()
        self.claims = []
        self.grants = {}
        self.events = []
        self.last = []
        self.sis = FakeSis()
        self.indications = []

    def log(self, event, **kw):
        self.events.append((event, kw))

    def local_dir(self):
        return os.path.join(self.root, "local")

    def claim_by_id(self, cid):
        return next((c for c in self.claims if c["claim"] == cid), None)

    def note_last(self, e):
        self.last.insert(0, e)

    def arq_indicate(self, svc, p):
        self.indications.append((svc, p))
        return 1

    # the stand's acts
    def link_up(self, peer, role, kind="operator", claim=None):
        cid = claim or f"C-{peer}"
        self.claims = [{"claim": cid, "ale": "linked", "service": SVC, "kind": kind,
                        "owner": "ale" if role == "called" else "core", "ale_channel": "CH1"}]
        self.ale.links = {peer: {"role": role, "claim": cid}}
        if role == "called":
            self.grants.setdefault(SVC, set()).add("ale")

    def link_down(self):
        self.ale.links = {}
        self.claims = []


def req_of(updu, dest_sap=13):
    return {"priority": 0, "dest_sap": dest_sap, "dest_addr": 0, "ttl": 0, "updu": updu,
            "sha256": hashlib.sha256(updu).hexdigest(), "tx_mode": sis.TX_ARQ}


def spdu_data(src_sap, dst_sap, updu=b"x"):
    return bytes([0x00, aq.SPDU_DATA << 4, src_sap << 4 | dst_sap, 0x80]) + updu


class Codec(unittest.TestCase):
    def test_round_trip_and_the_kinds(self):
        k = aq.Kinds({13: "operator", 14: "automatic"})
        cases = [
            (aq.encode(aq.ACK_ONLY, B_ADDR, A_ADDR, rx_lwe=4), "ACK-ONLY", aq.ANSWER),
            (aq.encode(aq.RESET, B_ADDR, A_ADDR, reset_ack=True), "FULL RESET ACK", aq.ANSWER),
            (aq.encode(aq.RESET, B_ADDR, A_ADDR, full_reset=True), "FULL RESET CMD", aq.START),
            (aq.encode(aq.EXP_NON_ARQ_DATA, B_ADDR, A_ADDR, segment=bytes([aq.CAS_ACCEPTED << 4])),
             "PHYSICAL LINK ACCEPTED", aq.ANSWER),
            (aq.encode(aq.EXP_NON_ARQ_DATA, B_ADDR, A_ADDR, segment=bytes([aq.CAS_REQUEST << 4])),
             "PHYSICAL LINK REQUEST", aq.START),
            (aq.encode(aq.EXP_NON_ARQ_DATA, B_ADDR, A_ADDR, segment=bytes([aq.CAS_BREAK << 4])),
             "PHYSICAL LINK BREAK", aq.START),
            (aq.encode(aq.WARNING, B_ADDR, A_ADDR), "WARNING", aq.ANSWER),
            (aq.encode(aq.DATA_ONLY, B_ADDR, A_ADDR, fsn=7, start=True, segment=spdu_data(13, 13)), "DATA-ONLY",
             aq.OPERATOR),
            (aq.encode(aq.DATA_ONLY, B_ADDR, A_ADDR, fsn=8, end=True, segment=b"tail"), "DATA-ONLY", aq.OPERATOR),
            (aq.encode(aq.DATA_ACK, B_ADDR, A_ADDR, fsn=20, start=True, end=True,
                       segment=bytes([0, aq.SPDU_CONFIRM << 4, 13 << 4 | 13]) + b"x"), "DATA-ACK", aq.ANSWER),
            (aq.encode(aq.DATA_ONLY, B_ADDR, A_ADDR, fsn=30, start=True, segment=spdu_data(14, 14)), "DATA-ONLY",
             aq.AUTOMATIC),
            (aq.encode(aq.DATA_ONLY, B_ADDR, A_ADDR, fsn=40, start=True, segment=spdu_data(3, 3)), "DATA-ONLY",
             aq.UNKNOWN),
            (aq.encode(aq.NON_ARQ_DATA, B_ADDR, A_ADDR, segment=b"bcast"), "NON-ARQ-DATA", aq.START),
        ]
        for raw, name, kind in cases:
            got = aq.deframe(b"\x00junk" + raw + b"\x90")
            self.assertEqual(len(got), 1, name)
            d = got[0][1]
            self.assertEqual((d["dst"], d["src"], aq.name_of(d), k.kind(d)), (B_ADDR, A_ADDR, name, kind), name)
            self.assertTrue(d["segment_ok"])
        # a retransmission keeps its sequence number's kind
        again = aq.deframe(aq.encode(aq.DATA_ONLY, B_ADDR, A_ADDR, fsn=8, end=True, segment=b"tail"))[0][1]
        self.assertEqual(k.kind(again), aq.OPERATOR)
        # one bit flipped in the header: not a D_PDU
        bad = bytearray(cases[0][0])
        bad[7] ^= 1
        self.assertEqual(aq.deframe(bytes(bad)), [])

    def test_the_address_files(self):
        root = tempfile.mkdtemp(dir=os.environ.get("TMPDIR"))
        self.addCleanup(shutil.rmtree, root)
        p = os.path.join(root, "a")
        for text, want in (("# t\n0x0000101\n", A_ADDR), ("", None), ("0x10000000\n", None), ("0x0\n", None)):
            with open(p, "w") as f:
                f.write(text)
            self.assertEqual(aq.read_address(p)[0], want, text)
        with open(p, "w") as f:
            f.write("# built\nAA1AAA 0x0000101\nbad line\nBB2BBB 0xZZ\n")
        self.assertEqual(aq.read_peers(p), {"AA1AAA": A_ADDR})

    def test_the_records(self):
        r = aq.Records()
        data = aq.t_record([b"ab", b"cde"]) + aq.put_record("D")
        for i in range(len(data)):  # byte by byte
            r.feed(data[i:i + 1])
        r2 = aq.Records()
        r2.feed(data)
        t, p = r2.next()
        self.assertEqual((t, aq.transmission_dpdus(p)), ("T", [b"ab", b"cde"]))
        self.assertEqual(r2.next(), ("D", b""))
        self.assertIsNone(r2.next())


class Gate(unittest.TestCase):
    """The gate and the receive filter alone: a manager whose node is taken as running."""

    def setUp(self):
        self.root = tempfile.mkdtemp(dir=os.environ.get("TMPDIR"))
        self.addCleanup(shutil.rmtree, self.root)
        self.r = FakeRunner(self.root, A_ADDR, {"BB2BBB": B_ADDR})
        self.m = aq.Manager(self.r)
        self.m.proc_key = (SVC, A_ADDR, (("BB2BBB", B_ADDR),))
        self.m.kinds = aq.Kinds(self.m.saps())

    def frame(self, t, **kw):
        kw.setdefault("dst", B_ADDR)
        kw.setdefault("src", A_ADDR)
        return aq.encode(t, kw.pop("dst"), kw.pop("src"), **kw)

    def test_linked_addresses(self):
        first, second, single, raw = "Z" * 7, "A" * 6, "B" * 6, "C" * 6
        self.m.proc_key = (SVC, A_ADDR, ((first, B_ADDR), (single, C_ADDR), (second, B_ADDR)))
        for peer, expected in ((second, [first, second]), (single, [single]), (raw, [raw])):
            with self.subTest(peer=peer):
                self.r.link_up(peer, "caller")
                self.r.ale.links[peer].update(since="", rx=None, tx=None)
                self.r.ale.r = types.SimpleNamespace(claims={"r1": self.r.claims[0]}, arq=self.m)
                entry = ale_ctl.Manager.linked_view(self.r.ale)[0]
                self.assertEqual(entry["addresses"], expected)
                self.assertEqual(entry["to"], expected[0])

    def test_second_self_address_labels_main_and_accepts_station_recipient(self):
        station, short = "TEST123", "AA1"
        self.r = FakeRunner(self.root, A_ADDR, {station: B_ADDR, short: B_ADDR, "OTHER": C_ADDR})
        m = aq.Manager(self.r)
        m.proc_key, why = m.wanted()
        self.assertIsNone(why)
        self.r.link_up(short, "caller")
        self.r.ale.links[short].update(since="", rx=None, tx=None)
        self.r.ale.r = types.SimpleNamespace(claims={"r1": self.r.claims[0]}, arq=m)
        m.ready = lambda: True
        sent = []
        m.sis[int(self.r.conf["sap-operator"])] = {"conn": types.SimpleNamespace(send=sent.append)}
        request = dict(req_of(b"test"), arq_peer=station.lower())
        with self.subTest("ARQ"):
            self.assertIsNone(m.submit(1, SVC, "operator", request))
            self.assertEqual(len(sent), 1)
            self.assertIsNotNone(m.submit(2, SVC, "operator", dict(request, arq_peer="OTHER")))
            self.assertEqual(len(sent), 1)
        with self.subTest("MAIN"):
            entry = ale_ctl.Manager.linked_view(self.r.ale)[0]
            self.assertTrue(entry["to"] == station)
            self.assertTrue(m.view_linked(entry))
        m.on_link_state(B_ADDR, 2)
        self.assertTrue(short in m.phys)
        self.assertTrue(m.link()[0] == short)
        self.r.link_down()
        m.on_link_state(B_ADDR, 0)
        self.assertEqual(m.phys[short]["state"], "idle")
        m.proc_key = None
        self.assertTrue(m.peer_label(SVC, short) == station)
        self.assertTrue(m.peer_label("other", short) == short)

    def test_twa_end_uses_station_for_either_self_address(self):
        station, short = "X" * 6, "Y" * 3
        self.m.proc_key = (SVC, A_ADDR, ((station, B_ADDR), (short, B_ADDR)))
        self.r.arq = self.m
        self.r.ale = ale_ctl.Manager(self.r)
        self.r.ale.proc = FakeProc()
        for n, peer in enumerate((station, short), 1):
            self.r.link_up(peer, "called", kind="automatic", claim=str(n))
            c = self.r.claims[0]
            c["to"] = peer
            self.m.link_watch()
            ale = self.r.ale
            ale.claim_for = lambda p: c
            ale.note = lambda *args: None
            ale.on_ended("UNLINKED", peer, ale_ctl.TWA_WHY)
            self.assertEqual(c["ale"], "ending")
            ends = self.m.view()["ale_ends"]
            self.assertEqual(len(ends), n)
            self.assertTrue(ends[-1]["to"] == station)
            self.assertEqual(ends[-1]["claim"], str(n))
            self.m.link_watch()
            self.assertEqual(len(self.m.ale_ends), n)

    def test_no_link_means_no_key(self):
        ok, _, _, why, _ = self.m.gate([self.frame(aq.ACK_ONLY)])
        self.assertFalse(ok)
        self.assertIn("no ALE link is up", why)
        self.r.link_up("BB2BBB", "caller")
        self.assertTrue(self.m.gate([self.frame(aq.ACK_ONLY)])[0])
        self.r.link_down()
        self.assertFalse(self.m.gate([self.frame(aq.ACK_ONLY)])[0], "the link dropped: no key at once")

    def test_the_caller_keys_under_its_claim(self):
        self.r.link_up("BB2BBB", "caller")
        req = self.frame(aq.EXP_NON_ARQ_DATA, segment=bytes([aq.CAS_REQUEST << 4]))
        self.assertEqual(self.m.gate([req])[:3], (True, "local", None))
        self.assertFalse(self.m.gate([self.frame(aq.ACK_ONLY, dst=C_ADDR)])[0], "to another node")
        self.assertFalse(self.m.gate([self.frame(aq.ACK_ONLY, src=C_ADDR)])[0], "from another node")

    def test_the_called_station_answers_only(self):
        self.r.link_up("AA1AAA", "called", kind="automatic")
        self.m.proc_key = (SVC, B_ADDR, (("AA1AAA", A_ADDR),))
        f = lambda t, **kw: aq.encode(t, A_ADDR, B_ADDR, **kw)  # noqa: E731
        ack = f(aq.ACK_ONLY)
        ok, _, _, why, _ = self.m.gate([ack])
        self.assertFalse(ok, "nothing heard from the linked station yet")
        self.assertIn("nothing from the linked station", why)
        self.m.heard_from["AA1AAA"] = time.monotonic()
        self.assertEqual(self.m.gate([ack])[:3], (True, "automatic", "ale"))
        acc = f(aq.EXP_NON_ARQ_DATA, segment=bytes([aq.CAS_ACCEPTED << 4]))
        self.assertTrue(self.m.gate([acc, f(aq.RESET, reset_ack=True)])[0])
        for start in (f(aq.EXP_NON_ARQ_DATA, segment=bytes([aq.CAS_REQUEST << 4])),
                      f(aq.EXP_NON_ARQ_DATA, segment=bytes([aq.CAS_BREAK << 4])), f(aq.RESET, full_reset=True),
                      f(aq.DATA_ONLY, fsn=1, start=True, segment=spdu_data(3, 3)), f(aq.NON_ARQ_DATA, segment=b"x")):
            ok, _, _, why, _ = self.m.gate([ack, start])
            self.assertFalse(ok, why)
            self.assertIn("starts nothing of its own", why)
        conf = f(aq.DATA_ONLY, fsn=2, start=True, end=True, segment=bytes([0, aq.SPDU_CONFIRM << 4, 0xDD]))
        self.assertEqual(self.m.gate([conf])[:3], (True, "automatic", "ale"))
        self.assertEqual(self.m.gate([f(aq.DATA_ONLY, fsn=3, start=True, segment=spdu_data(13, 13))])[:2],
                         (True, "local"), "the operator's own message")
        self.assertFalse(self.m.gate([f(aq.DATA_ONLY, fsn=4, start=True, segment=spdu_data(14, 14))])[0],
                         "automatic data with no standing grant")
        self.m.heard_from["AA1AAA"] = time.monotonic() - aq.ANSWER_IDLE_S - 1
        self.assertFalse(self.m.gate([ack])[0], "idle past the bound")
        self.m.heard_from["AA1AAA"] = time.monotonic()
        self.r.grants[SVC].discard("ale")
        self.assertFalse(self.m.gate([ack])[0], "no ale grant")

    def test_automatic_frames_inherit_the_submissions_exact_standing_mode(self):
        self.r.link_up("BB2BBB", "caller")
        frame = self.frame(aq.DATA_ONLY, fsn=4, start=True, segment=spdu_data(14, 14))
        self.r.grants[SVC] = {"machine", "routing"}
        self.m.pending.append({"svc": SVC, "req": {"standing": "routing"}})
        self.assertEqual(self.m.gate([frame])[:3], (True, "automatic", "routing"))
        self.r.grants[SVC].remove("routing")
        self.assertFalse(self.m.gate([frame])[0], "machine cannot authorize a routing retransmission")

    def test_a_refused_transmission_is_told_done_and_logged(self):
        sent = []
        self.m.to_node = sent.append
        self.m.on_transmission([self.frame(aq.ACK_ONLY)])
        self.assertEqual(sent, [aq.put_record("D")])
        self.assertEqual(self.m.tx[-1]["result"], "refused")
        self.assertEqual(self.r.events[-1][0], "arq-refused")
        # passed by the gate, with no air: still refused
        self.r.link_up("BB2BBB", "caller")
        self.m.on_transmission([self.frame(aq.ACK_ONLY)])
        self.assertIn("no air", self.m.tx[-1]["why"])

    def test_receive_from_the_linked_node_only(self):
        self.r.link_up("BB2BBB", "caller")
        self.m.link_watch()
        rx = lambda **kw: aq.deframe(aq.encode(aq.ACK_ONLY, kw.get("dst", A_ADDR), kw.get("src", B_ADDR)))[0]  # noqa
        self.assertTrue(self.m.received(*rx(), time.monotonic()))
        self.assertFalse(self.m.received(*rx(src=C_ADDR), time.monotonic()), "a third station")
        self.assertIn("third station", self.m.rx[-1]["result"])
        self.assertFalse(self.m.received(*rx(dst=C_ADDR), time.monotonic()), "to another node")
        self.r.link_down()
        self.assertFalse(self.m.received(*rx(), time.monotonic()), "no link")

    def test_the_test_drop_takes_the_third_data_frame_once(self):
        self.r.conf["arq-test-drop"] = "data3"
        self.r.link_up("BB2BBB", "caller")
        self.m.link_watch()
        fr = lambda fsn, start=False: aq.deframe(aq.encode(aq.DATA_ONLY, A_ADDR, B_ADDR, fsn=fsn, start=start,  # noqa
                                                           segment=spdu_data(13, 13) if start else b"seg"))[0]
        got = [self.m.received(*fr(f, f == 250), time.monotonic()) for f in (250, 251, 251, 252, 253, 252, 252)]
        self.assertEqual(got, [True, True, True, False, True, True, True])
        self.assertEqual([d["fsn"] for d in self.m.drops], [252])
        self.r.conf["arq-test-drop"] = "data3x2"
        self.r.claims[0]["claim"] = "C-new"  # a new link: the drop starts over
        self.r.ale.links["BB2BBB"]["claim"] = "C-new"
        self.m.link_watch()
        got = [self.m.received(*fr(f, f == 0), time.monotonic()) for f in (0, 1, 2, 2, 2)]
        self.assertEqual(got, [True, True, False, False, True])
        self.r.conf["arq-test-drop"] = "nonsense"
        self.assertIsNone(self.m.drop_spec())
        # choice 6 sets it at run time, over the conf; empty clears it; a bad spec is refused
        self.assertEqual(self.m.set_test_drop("ack1x2"), (True, ""))
        self.assertEqual((self.m.drop_spec(), self.m.view()["test_drop"]["setting"]), (("ack1", 2), "ack1x2"))
        self.assertFalse(self.m.set_test_drop("data9x0")[0])
        self.assertEqual(self.m.set_test_drop(""), (True, ""))
        self.assertIsNone(self.m.view()["test_drop"]["setting"])

    def test_view_reports_configured_data_retry_budget(self):
        self.r.conf.update({"s5066-link-timeout-ms": "75000", "s5066-max-segment": "120", "s5066-ack-wait-ms": "7000"})
        view = self.m.view()
        self.assertEqual((view["link_timeout_ms"], view["max_segment"], view["ack_wait_ms"]), (75000, 120, 7000))

    def test_view_reports_the_effective_confirm_timers(self):
        view = self.m.view()
        self.assertEqual((view["confirm_wait_ms"], view["ack_wait_tx_pct"]), (60000, 0), "the node's defaults")
        self.r.conf.update({"s5066-confirm-wait-ms": "45000", "s5066-ack-wait-tx-pct": "25"})
        view = self.m.view()
        self.assertEqual((view["confirm_wait_ms"], view["ack_wait_tx_pct"]), (45000, 25))

    def test_a_request_shows_its_phase_from_the_nodes_own_state_to_its_answer(self):
        def pending(updu):
            req = req_of(updu)
            entry = {"sha256": req["sha256"], "kind": "operator", "state": "with the node", "phase": aq.PHASE_ACK,
                     "reason": None, "answered_at": None, "seconds": None, "why": ""}
            self.m.requests.append(entry)
            self.m.pending.append({"cid": 1, "svc": SVC, "sap": 0, "req": req, "mono": time.monotonic(), "entry": entry})
            return entry
        sent, rejected = pending(b"first message"), pending(b"second message")
        self.m.on_awaiting_confirm(b"first message"[:16])  # the node's R record: its D_PDUs are all acknowledged
        self.assertEqual((sent["phase"], rejected["phase"]), (aq.PHASE_CONFIRM, aq.PHASE_ACK))
        self.assertEqual(sent["state"], "with the node", "still unanswered")
        self.m.answer(self.m.pending[0], True, 0, "")
        self.assertEqual((sent["phase"], sent["state"], sent["reason"]), (aq.PHASE_CONFIRMED, "delivered", None))
        self.m.answer(self.m.pending[1], False, 3, aq.REJECT_WHY[3])
        self.assertEqual((rejected["phase"], rejected["reason"], rejected["why"]),
                         (aq.PHASE_REJECTED, 3, "the far station's node did not respond"))
        self.assertEqual(rejected["state"], "not delivered")

    def test_the_view_leaves_the_records_out_unless_asked(self):
        """status.arq for the core (history False): the node's state, none of its records, however many it keeps;
        the walk's read (history True, the default here) carries every record. Choice 6, 2026-12-03: whole, they made
        the controller's status more than the 64 KiB the core reads of a reply."""
        self.r.link_up("BB2BBB", "caller")
        for name in aq.HISTORY:
            d = getattr(self.m, name)
            self.assertIsNotNone(d.maxlen, f"{name} is bounded")
            for _ in range(d.maxlen):
                d.append({"at": "2026-12-03T09:37:42.585Z", "why": "x" * 200, "mono": 1.0})
        whole, plain = self.m.view(), self.m.view(history=False)
        self.assertIs(whole["history"], True)
        self.assertIs(plain["history"], False)
        self.assertGreater(len(repr(whole)), 64 * 1024)
        self.assertFalse(set(aq.HISTORY) & set(plain))
        self.assertEqual({k: v for k, v in whole.items() if k not in aq.HISTORY and k != "history"},
                         {k: v for k, v in plain.items() if k != "history"}, "the same state either way")
        self.assertLess(len(repr(plain)), 4096)
        self.assertNotIn("mono", whole["link_ends"][0])


@unittest.skipUnless(os.access(NODE, os.X_OK) and os.access(CHANNEL, os.X_OK),
                     f"no s5066-node and s5066-channel in {BUILD}")
class Pair(unittest.TestCase):
    """Har calls (A), Gangleri answers (B): two real nodes behind two managers, over s5066-channel."""

    TIMERS = {"s5066-data-rate": "2400", "s5066-ack-wait-ms": "1500", "s5066-rx-guard-ms": "200",
              "s5066-max-tx-ms": "4000", "s5066-max-segment": "200", "s5066-link-idle-ms": "0",
              "s5066-confirm-wait-ms": "30000"}

    def setUp(self):
        self.root = tempfile.mkdtemp(dir=os.environ.get("TMPDIR"))
        self.addCleanup(shutil.rmtree, self.root)
        pa, pb = free_port(), free_port()
        self.chan = subprocess.Popen([CHANNEL, "--a", f"127.0.0.1:{pa}", "--b", f"127.0.0.1:{pb}", "--rate", "2400",
                                      "--delay-ms", "20", "--turnaround-ms", "50", "--rx-turnaround-ms", "50"],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(self.stop_chan)
        time.sleep(0.3)
        mk = lambda name, own, peers, air: FakeRunner(  # noqa: E731
            os.path.join(self.root, name), own, peers,
            dict(self.TIMERS, **{"s5066-port": str(free_port()), "s5066-channel-port": str(free_port()),
                                 "s5066-air": f"channel:127.0.0.1:{air}"}))
        self.a = mk("har", A_ADDR, {"BB2BBB": B_ADDR}, pa)
        self.short = "Y" * 3
        self.b = mk("gangleri", B_ADDR, {"AA1AAA": A_ADDR, self.short: A_ADDR}, pb)
        self.ma, self.mb = aq.Manager(self.a), aq.Manager(self.b)
        self.addCleanup(self.ma.stop_all)
        self.addCleanup(self.mb.stop_all)
        self.a.link_up("BB2BBB", "caller")
        self.b.link_up("AA1AAA", "called", kind="automatic")
        self.pump(lambda: self.ma.ready() and self.mb.ready(), 10, "both nodes ready")

    def stop_chan(self):
        self.chan.terminate()
        self.chan.wait(5)

    def pump(self, until, seconds, what):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            mono = time.monotonic()
            for m in (self.ma, self.mb):
                m.poll(mono)
            fds = self.ma.fds() + self.mb.fds()
            r = select.select(fds, [], [], 0.05)[0] if fds else []
            for m in (self.ma, self.mb):
                m.handle(r)
            if until():
                return
        self.fail(f"not within {seconds} s: {what}; A tx {list(self.ma.tx)[-4:]}; B tx {list(self.mb.tx)[-4:]}; "
                  f"A events {self.a.events[-5:]}; B events {self.b.events[-5:]}")

    def send(self, updu):
        self.assertIsNone(self.ma.submit("cid-1", SVC, "operator", req_of(updu)))
        self.pump(lambda: self.a.sis.answers, 60, "the node's answer")
        return self.a.sis.answers[-1]

    def test_remote_sis(self):
        # Use a local interface as the remote host, or a second address on an isolated stand.
        hosts = subprocess.check_output(["hostname", "-I"], text=True).split() if shutil.which("hostname") else []
        host = next((h for h in hosts if ":" not in h and not h.startswith("127.")), "127.0.0.2")
        endpoint = host, int(self.a.conf["s5066-port"])
        with self.assertRaises(ConnectionRefusedError):
            socket.create_connection(endpoint, timeout=2).close()

        self.ma.stop("restart with remote SIS")
        self.a.conf["s5066-clients"] = f"192.0.2.42 {host}"
        self.pump(self.ma.ready, 10, "controller SAPs bound again")
        with socket.create_connection(endpoint, timeout=2, source_address=("127.0.0.3", 0)) as refused:
            self.assertEqual(refused.recv(1), b"", "unnamed host closed before bind")

        with socket.create_connection(endpoint, timeout=2, source_address=(host, 0)) as client:
            st = {"tx_mode": sis.TX_ARQ, "confirm": aq.CONFIRM_CLIENT}
            client.sendall(sis.bind_request(7, st=st))
            self.assertEqual(client.recv(len(sis.bind_accepted(7)), socket.MSG_WAITALL), sis.bind_accepted(7))
            client.sendall(sis.unidata_request(0, 13, B_ADDR, st, 0, b"remote SIS"))
            self.pump(lambda: self.b.indications, 20, "remote SIS over the caller's ALE link")
            self.assertEqual(self.b.indications[0][1]["updu"], b"remote SIS")

    def test_a_message_delivered_whole_with_a_resend_of_the_dropped_frame(self):
        self.b.conf["arq-test-drop"] = "data3"
        msg = bytes(range(256)) * 3  # 768 bytes: at least 4 data frames of 200
        ans = self.send(msg)
        self.assertEqual(ans[2], None, f"confirmed, not rejected: {ans}")
        self.assertEqual([p["updu"] for _, p in self.b.indications], [msg], "whole and once")
        self.assertEqual(self.b.indications[0][1]["tx_mode"], sis.TX_ARQ)
        self.assertEqual(len(self.mb.drops), 1)
        dropped = self.mb.drops[0]["fsn"]
        self.assertIn(dropped, [x["fsn"] for x in self.ma.resent], "the sender resent the dropped frame")
        rxd = [e for e in self.mb.rx if e["fsn"] == dropped and e["type"].startswith("DATA")]
        self.assertEqual([e["result"] for e in rxd][:2], ["dropped: the test drop (arq-test-drop)", "to the node"])
        self.assertEqual(self.a.last[0]["result"], "delivered")
        self.assertFalse([e for e in self.mb.tx if e["result"] != "sent"], "the answers all passed the gate")
        self.assertTrue(all(e["standing"] == "ale" for e in self.mb.tx), "B keyed only answers, under ale")

    def test_lost_acks_and_repeated_losses_still_deliver(self):
        for spec in ("ack1x2", "data3x2"):
            with self.subTest(spec=spec):
                self.a.conf["arq-test-drop"] = spec if spec.startswith("ack") else ""
                self.b.conf["arq-test-drop"] = spec if spec.startswith("data") else ""
                self.a.sis.answers.clear()
                self.b.indications.clear()
                msg = os.urandom(700)
                ans = self.send(msg)
                self.assertIsNone(ans[2], ans)
                self.assertEqual([p["updu"] for _, p in self.b.indications], [msg])

    def test_rlsu_link_reports_drive_node_confirmation_and_outbox(self):
        # Exercise the real controller LINKED parser and both real 5066 nodes.
        station = next(iter(self.b.ale.links))
        self.b.link_up(self.short, "called", kind="automatic")
        for runner in (self.a, self.b):
            peer, link = next(iter(runner.ale.links.items()))
            c = runner.claims[0]
            c.update(to=peer, ale="linking", generation="3g")
            runner.now_text = aq.now_text
            runner.ale = m = ale_ctl.Manager(runner)
            m.radio = lambda: ("r1", None)
            m.claim_for = lambda p, c=c: c if c["to"] == p else None
            m.proc = FakeProc()
            m.generation = "3g"
            m.on_line(f"LINKED {peer} {link['role']} protocol=rlsu reply_ms=920")
            self.assertEqual(c.get("ale_protocol"), "rlsu")
        self.assertIsNone(self.send(b"transfer")[2])
        self.assertEqual(self.a.last[0]["result"], "delivered")
        self.assertEqual(len(self.b.indications), 1)
        self.assertFalse(self.ma.pending)
        self.assertTrue(self.mb.view_linked({"to": station}))
        self.assertIsNone(self.mb.submit("reply", SVC, "operator", dict(req_of(b"receipt"), arq_peer=station)))
        self.pump(lambda: self.b.sis.answers, 60, "receipt confirmation")
        self.assertIsNone(self.b.sis.answers[-1][2])
        self.assertEqual(self.b.last[0]["result"], "delivered")

    def test_receipt_to_station_over_another_self_address(self):
        station = next(iter(self.b.ale.links))
        self.b.link_up(self.short, "called", kind="automatic")
        self.mb.link_watch()
        self.assertIsNone(self.send(b"message")[2])
        self.assertTrue(self.mb.view_linked({"to": station}))
        receipt = dict(req_of(b"receipt"), arq_peer=station)
        self.assertIsNone(self.mb.submit("reply", SVC, "operator", receipt))
        self.pump(lambda: self.b.sis.answers, 60, "receipt answered")
        self.assertIsNone(self.b.sis.answers[-1][2])
        self.assertEqual([p["updu"] for _, p in self.a.indications], [b"receipt"])
        self.assertTrue(self.mb.view(history=False)["link"]["to"] == station)

    def test_the_receipt_rides_the_callers_link_with_arq(self):
        """The called station's operator's data (a receipt, SAP 13) goes with ARQ on the link the caller's node made,
        opening no link of its own; it is offered only while that link is up here."""
        entry = {"to": "AA1AAA"}
        self.assertFalse(self.mb.view_linked(entry), "no 5066 link made yet")
        self.assertIsNone(self.send(os.urandom(300))[2])
        self.assertTrue(self.mb.view_linked(entry), "the caller's link is made at B")
        n = len(self.mb.tx)
        rec = os.urandom(300)
        self.assertIsNone(self.mb.submit("cid-b", SVC, "operator", req_of(rec)))
        self.pump(lambda: self.b.sis.answers, 60, "B's receipt answered")
        self.assertIsNone(self.b.sis.answers[-1][2], self.b.sis.answers[-1])
        self.assertEqual([p["updu"] for _, p in self.a.indications], [rec])
        sent = [f for e in list(self.mb.tx)[n:] for f in e["frames"]]
        self.assertNotIn("PHYSICAL LINK REQUEST", [f["type"] for f in sent], "no new link from B")
        self.assertFalse([e for e in list(self.mb.tx)[n:] if e["result"] != "sent"], "nothing of B's refused")
        self.assertIn(aq.OPERATOR, {f["kind"] for f in sent})
        # automatic data with no standing grant is refused at the submit, on either side
        self.assertIsNotNone(self.ma.submit("cid-1", SVC, "automatic", req_of(b"auto")))

    def test_link_drop_stops_keying_at_once(self):
        self.a.link_down()
        out = self.ma.submit("cid-1", SVC, "operator", req_of(b"hello"))
        self.assertEqual(out[0], sis.UD_REJ_NODE_NOT_RESPONDING)
        self.a.link_up("BB2BBB", "caller")
        self.assertIsNone(self.ma.submit("cid-1", SVC, "operator", req_of(os.urandom(700))))
        self.pump(lambda: any(e["result"] == "sent" for e in self.ma.tx), 10, "A's first transmission")
        self.a.link_down()
        self.b.link_down()
        n_a, n_b = len(self.ma.tx), len(self.mb.tx)
        end = time.monotonic() + 6
        self.pump(lambda: time.monotonic() > end, 8, "six seconds")
        self.assertTrue(all(e["result"] == "refused" for e in list(self.ma.tx)[n_a:]), "A keyed after the drop")
        self.assertTrue(all(e["result"] == "refused" for e in list(self.mb.tx)[n_b:]), "B keyed after the drop")

    def quiet(self, seconds):
        end = time.monotonic() + seconds
        self.pump(lambda: time.monotonic() > end, seconds + 2, f"{seconds} s")

    def states(self):
        return (self.ma.phys.get("BB2BBB", {}).get("state"), self.mb.phys.get("AA1AAA", {}).get("state"))

    def test_the_ale_links_end_breaks_both_nodes_locally_and_nothing_follows(self):
        """Issue #90, Twa or a far TWAS: each station's own ALE end breaks its node's link here within 1 s, with no
        BREAK on the air, and nothing is refused after it."""
        self.assertIsNone(self.send(os.urandom(300))[2])
        self.quiet(2)
        self.assertEqual(self.states(), ("made", "made"))
        na, nb = len(self.ma.tx), len(self.mb.tx)
        self.a.link_down()
        self.b.link_down()
        self.pump(lambda: self.states() == ("idle", "idle"), 1.5, "both nodes idle within 1 s")
        self.quiet(6)
        after = list(self.ma.tx)[na:] + list(self.mb.tx)[nb:]
        self.assertEqual(after, [], "nothing asked for the air after the ALE end: no BREAK, no idle BREAK")
        for m in (self.ma, self.mb):
            e = m.view()["link_ends"][-1]
            self.assertLess(e["idle_s"], 1.0, e)
            self.assertEqual(e["state"], "made")

    def test_the_end_keys_break_is_confirmed_before_the_twas(self):
        """Issue #90, the end key: PHYSICAL LINK BREAK, reason 1, from the caller, BREAK CONFIRM from the called
        station, both idle; the ALE end that follows tells neither node anything more, and nothing is refused."""
        self.assertIsNone(self.send(os.urandom(300))[2])
        self.quiet(2)
        c = self.a.claims[0]
        c["to"] = "BB2BBB"
        na, nb = len(self.ma.tx), len(self.mb.tx)
        self.assertTrue(self.ma.break_first(c))
        self.pump(lambda: self.ma.break_over(c, time.monotonic()), 15, "the BREAK over")
        self.assertEqual(self.ma.breaks[-1]["result"], "confirmed")
        self.assertEqual(self.states(), ("idle", "idle"))
        self.a.link_down()
        self.b.link_down()
        self.quiet(4)
        a_f = [f["type"] for e in list(self.ma.tx)[na:] for f in e["frames"]]
        b_f = [f["type"] for e in list(self.mb.tx)[nb:] for f in e["frames"]]
        self.assertEqual(a_f, ["PHYSICAL LINK BREAK"])
        self.assertEqual(b_f, ["PHYSICAL LINK BREAK CONFIRM"])
        self.assertFalse(self.ma.refused or self.mb.refused, "nothing refused")
        self.assertFalse(self.ma.link_ends or self.mb.link_ends, "no local break needed: the BREAK did it")

    def test_a_lost_break_still_ends_the_far_node_at_its_own_ale_end(self):
        """Issue #90, the far TWAS: the end key's BREAK lost (break1 at the called station), the caller's TWAS goes
        after one link wait, and each station's ALE end breaks its node here. Nothing refused."""
        self.assertIsNone(self.send(os.urandom(300))[2])
        self.quiet(2)
        self.b.conf["arq-test-drop"] = "break1"
        c = self.a.claims[0]
        c["to"] = "BB2BBB"
        self.assertTrue(self.ma.break_first(c))
        t0 = time.monotonic()
        self.pump(lambda: self.ma.break_over(c, time.monotonic()), 15, "the BREAK's wait over")
        self.assertIn("no BREAK CONFIRM", self.ma.breaks[-1]["result"])
        self.assertLess(time.monotonic() - t0, 1.5 + 4 + self.ma.break_wait_s(), "within one link wait of the key")
        self.assertEqual(self.mb.drops[-1]["type"], "PHYSICAL LINK BREAK")
        self.a.link_down()  # the TWAS: ended at the caller, and at the called station on hearing it
        self.b.link_down()
        self.pump(lambda: self.states() == ("idle", "idle"), 1.5, "both nodes idle within 1 s")
        self.quiet(6)
        self.assertFalse(self.ma.refused or self.mb.refused, f"nothing refused: {list(self.ma.refused)}")
        self.assertEqual(self.mb.link_ends[-1]["state"], "made", "the far node broke at its own ALE end")

    def test_no_old_link_frame_and_no_turnaround_span_a_new_link(self):
        """Issues #90 and #91: a link ends and a new one comes up (another claim): the first frame on it is the new
        PHYSICAL LINK REQUEST, nothing is refused, and no turnaround reaches back across the end."""
        self.assertIsNone(self.send(os.urandom(300))[2])
        self.a.link_down()
        self.b.link_down()
        self.quiet(3)
        mark = aq.now_text()
        na = len(self.ma.tx)
        self.a.link_up("BB2BBB", "caller", claim="C-new")
        self.b.link_up("AA1AAA", "called", kind="automatic", claim="C-new-b")
        self.a.sis.answers.clear()
        self.assertIsNone(self.send(os.urandom(300))[2])
        new = list(self.ma.tx)[na:]
        self.assertEqual(new[0]["frames"][0]["type"], "PHYSICAL LINK REQUEST")
        self.assertTrue(all(e["result"] == "sent" for e in new + list(self.mb.tx)), "nothing refused")
        for m in (self.ma, self.mb):
            spans = [t for t in m.turnarounds if t["at"] > mark and (t.get("key_end_at") or "") < mark]
            self.assertEqual(spans, [], "a turnaround across the link's end")
            self.assertTrue(all(t["ms"] < 10000 for t in m.turnarounds if t["at"] > mark))

    def test_a_third_station_frame_gets_no_key(self):
        n = len(self.mb.tx)
        # a third node's PHYSICAL LINK REQUEST to B, and its data, straight onto B's air
        for raw in (aq.encode(aq.EXP_NON_ARQ_DATA, B_ADDR, C_ADDR, segment=bytes([aq.CAS_REQUEST << 4])),
                    aq.encode(aq.DATA_ONLY, B_ADDR, C_ADDR, fsn=0, start=True, segment=spdu_data(13, 13))):
            self.mb.on_air("C", b"")
            self.mb.on_air("F", raw)
            self.mb.on_air("c", b"")
        end = time.monotonic() + 4
        self.pump(lambda: time.monotonic() > end, 6, "four seconds")
        self.assertEqual(len(self.mb.tx), n, "B transmitted nothing")
        self.assertEqual(sum("third station" in e["result"] for e in self.mb.rx), 2)


class FakeAppaTx:
    """appa_tx's build_burst, for the radio air with no modem: the transmission's bytes as its 'audio', its length
    at 2400 bit/s, or AppaTxError when told to fail."""

    MODES = aq.appa_tx.MODES

    class AppaTxError(Exception):
        pass

    def __init__(self):
        self.fail = None
        self.built = []
        self.modes = []
        self.seconds = None

    def build_burst(self, data, wav, conf):
        if self.fail:
            raise self.AppaTxError(self.fail)
        with open(wav, "wb") as f:
            f.write(data)
        self.built.append(len(data))
        self.modes.append(conf["appa-tx-burst-mode"])
        return types.SimpleNamespace(wav=wav, sha256=hashlib.sha256(data).hexdigest(), seconds=self.seconds or len(data) * 8 / 2400 + 0.4)


class RadioRunner(FakeRunner):
    """A FakeRunner whose 5066 air is the radio: arq_order 'keys' a transmission onto the ether, which hands its bytes
    to the other station's heard_burst once its air time is over, and its own key ends then."""

    def __init__(self, root, own, peers, conf, ether):
        super().__init__(root, own, peers, dict(conf, **{"s5066-air": "radio", "appa-tx": "127.0.0.1:3400", "appa-tx-spool": "x.wav"}))
        self.ether = ether
        self.outbox = os.path.join(root, "outbox")
        os.makedirs(self.outbox, exist_ok=True)
        self.queue = []
        self.orders = []
        self.removed = []
        self.refuse = None
        self.cancels = []

    def arq_cancel(self, n):
        self.cancels.append(n)

    def arq_outbox(self):
        return self.outbox

    def arq_built(self, n, t, why, build_s):
        self.queue.append(("built", n, t, why, build_s))

    def arq_order(self, n, c, wav, digest, seconds, control, standing, peer):
        if self.refuse:
            return self.refuse
        self.orders.append({"n": n, "control": control, "standing": standing, "peer": peer, "claim": c["claim"]})
        with open(wav, "rb") as f:
            self.ether.key(self, n, f.read(), seconds)
        return None

    def remove_spool(self, wav):
        self.removed.append(wav)
        try:
            os.unlink(wav)
        except OSError:
            pass


class Ether:
    """Two stations' radios, half duplex: a burst reaches the other side whole when its air time is over (as live-110a
    hands one over), unless the other side was keyed meanwhile."""

    def __init__(self, scale=0.1):
        self.scale = scale
        self.sides = {}      # runner: manager
        self.quality = {}   # receiving manager -> decoder-reported quality
        self.on_air = []     # (end mono, start wall, runner, n, data)

    def key(self, r, n, data, seconds):
        self.on_air.append((time.monotonic() + seconds * self.scale, time.time(), r, n, data))

    def poll(self):
        now = time.monotonic()
        for x in [x for x in self.on_air if x[0] <= now]:
            self.on_air.remove(x)
            _, start, r, n, data = x
            other = next(m for k, m in self.sides.items() if k is not r)
            sender = self.sides[r]
            mode = sender.air.busy["entry"].get("mode", "600S")
            other.heard_burst("r1", data, start, int(mode[:-1]), self.quality.get(other))
            self.sides[r].air.done(n, True, "")


class Radio(unittest.TestCase):
    """The radio air (RadioAir) on its own: built, ordered, refused, the EOM pattern, and what it hears."""

    def setUp(self):
        self.root = tempfile.mkdtemp(dir=os.environ.get("TMPDIR"))
        self.addCleanup(shutil.rmtree, self.root)
        self.fake = FakeAppaTx()
        old, aq.appa_tx = aq.appa_tx, self.fake
        self.addCleanup(setattr, aq, "appa_tx", old)
        self.ether = Ether()
        self.r = RadioRunner(self.root, A_ADDR, {"BB2BBB": B_ADDR}, {}, self.ether)
        self.m = aq.Manager(self.r)
        self.m.proc_key = (SVC, A_ADDR, (("BB2BBB", B_ADDR),))
        self.m.proc = object()
        self.m.kinds = aq.Kinds(self.m.saps())
        self.sent = []
        self.m.to_node = self.sent.append
        self.m.air = aq.RadioAir(self.m)
        self.ether.sides = {self.r: self.m}
        self.r.link_up("BB2BBB", "caller")

    def test_appa_activity(self):
        """#182: direct DTE traffic alone, beyond Twa, then a full Twa of silence."""
        import gale_rx
        import json
        from unittest.mock import patch
        r = gale_rx.Runner.__new__(gale_rx.Runner)
        r.ale, r.arq, r.live = self.r.ale, self.m, None
        r.radios = {"r1": {}}
        r.claims = {"r1": self.r.claims[0]}
        r.log = self.r.log
        self.m.proc_key = None  # no 5066 node
        sender, receiver = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        with sender, receiver, patch("time.monotonic") as clock:
            r.live_conns = {receiver.fileno(): receiver}
            for direction in ("tx", "rx"):
                self.m.activity_at.clear()
                r.ale.proc.sent.clear()
                for now in range(61):
                    clock.return_value = now
                    for radio in ("other", "r1", "r1"):
                        sender.send(json.dumps({"appa_activity": direction, "radio": radio}).encode())
                        r.serve_live(r.live_conns.keys())
                        self.assertTrue(json.loads(sender.recv(1024))["ok"])
                    self.assertEqual(r.ale.proc.sent, ["ACTIVITY BB2BBB"] * (now + 1))
                    self.assertEqual(self.m.activity_at["BB2BBB"], now)

    def loop(self):
        for kind, n, t, why, bs in self.r.queue:
            self.m.air.built(n, t, why, bs)
        self.r.queue.clear()

    def wait_built(self):
        end = time.monotonic() + 5
        while not self.r.queue and time.monotonic() < end:
            time.sleep(0.01)
        self.loop()

    def test_the_air_is_the_radio_when_s5066_air_says_radio(self):
        self.r.conf["s5066-node"] = ""  # no node started: only the air is read
        m = aq.Manager(self.r)
        self.addCleanup(m.stop_all)
        aq.Manager.poll(m, time.monotonic())
        self.assertEqual((m.air.kind, m.air.ready()), ("radio", True))
        self.r.conf["s5066-air"] = ""
        aq.Manager.poll(m, time.monotonic())
        self.assertIsNone(m.air, "no air named: none, as before")
        self.r.conf["s5066-air"] = "radio"
        aq.Manager.poll(m, time.monotonic())
        self.r.conf["appa-tx"] = ""
        self.assertFalse(m.air.ready())
        self.assertIn("appa-tx is not set", m.air.why_not())
        self.r.conf["s5066-air"] = "channel:127.0.0.1:1"
        aq.Manager.poll(m, time.monotonic())
        self.assertEqual(m.air.kind, "channel")

    def test_built_ordered_under_the_link_claim_and_done_tells_the_node(self):
        self.m.on_transmission([aq.encode(aq.ACK_ONLY, B_ADDR, A_ADDR)])
        self.assertEqual(self.m.tx[-1]["result"], "taken")
        self.assertEqual(self.sent, [], "no D before the key is over")
        self.wait_built()
        self.assertEqual(self.r.orders, [{"n": 1, "control": "local", "standing": None, "peer": "BB2BBB",
                                          "claim": "C-BB2BBB"}])
        self.assertEqual(self.m.tx[-1]["state"], "ordered")
        self.assertRegex(self.m.tx[-1]["ordered_at"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z$",
                         "the order's time: CAS-1's set-up broken down (ale_leg)")
        self.m.air.done(1, True, "", lead={"ptt_on": 1000.0, "audio_start": 1000.1025, "lead_ms": 102.5,
                                           "lead_set_ms": 100, "start_up_ms": None, "stamp": "ptt_up"})
        self.assertEqual((self.m.tx[-1]["result"], self.sent), ("sent", [aq.put_record("D")]))
        # its key's PTT lead, on status.arq.tx (docs/test-procedure.md, "The PTT lead")
        tx = self.m.view()["tx"][-1]
        self.assertEqual((tx["service"], tx["channel"], tx["claim"]), (SVC, "CH1", "C-BB2BBB"))
        self.assertEqual((tx["ptt_on"], tx["audio_start"], tx["lead_ms"], tx["lead_set_ms"], tx["lead_stamp"]),
                         ("1970-01-01T00:16:40.000Z", "1970-01-01T00:16:40.102Z", 102.5, 100, "ptt_up"))
        self.assertTrue(self.r.removed, "its WAV is removed once its key is over")
        self.assertEqual(self.r.ale.proc.sent, ["ACTIVITY BB2BBB"], "traffic on the link: Twa starts over")

    def test_a_passed_transmission_starts_twa_over_before_its_key_ends(self):
        """Choice 6b, 2026-12-02: Har's DATA passed the gate 22 s into a quiet spell, and its build and key ran 9 s;
        told only at the key's end, ale-link's Twa ran out mid-key. A transmission the gate passes is traffic on the
        link at once (docs/station-controller.md: every passed transmission tells ale-link), and again when its key
        is over."""
        self.m.on_transmission([aq.encode(aq.ACK_ONLY, B_ADDR, A_ADDR)])
        self.assertEqual(self.m.tx[-1]["result"], "taken")
        self.assertEqual(self.r.ale.proc.sent, ["ACTIVITY BB2BBB"], "told when the gate passes it, before any key")
        self.wait_built()
        self.m.activity_at.clear()  # past the once-a-second bound
        self.m.air.done(1, True, "")
        self.assertEqual(self.r.ale.proc.sent, ["ACTIVITY BB2BBB"] * 2, "and again when its key is over")
        # one the gate refuses is no traffic
        self.r.ale.proc.sent.clear()
        self.m.activity_at.clear()
        self.r.link_down()
        self.m.on_transmission([aq.encode(aq.ACK_ONLY, B_ADDR, A_ADDR)])
        self.assertEqual(self.m.tx[-1]["result"], "refused")
        self.assertEqual(self.r.ale.proc.sent, [], "a refused transmission tells ale-link nothing")

    def test_the_link_holds_through_a_key_that_ends_past_twa(self):
        """Choice 6b, 2026-12-02, as it ran on Har: its last key ended, the air stayed quiet 22 s, then a DATA frame
        passed the gate and its build and key took 9 s more, ending 31 s after the last activity. ale-link's Twa
        (30 s, 141B A.5.5.3.5.2) starts over on each ACTIVITY; the link must still be up when that key ends."""
        twa = 30.0
        clock = [1000.0]
        old = aq.time.monotonic
        aq.time.monotonic = lambda: clock[0]
        self.addCleanup(setattr, aq.time, "monotonic", old)
        told = []   # ale-link's view: when each ACTIVITY came
        send = self.r.ale.proc.send
        self.r.ale.proc.send = lambda line: (told.append(clock[0]), send(line))
        self.m.activity_at.clear()
        self.m.on_transmission([aq.encode(aq.ACK_ONLY, B_ADDR, A_ADDR)])
        self.wait_built()
        self.m.air.done(self.m.air.n, True, "")
        last = told[-1]
        clock[0] = last + 22.0          # 22 s with nothing on the air
        self.m.on_transmission([aq.encode(aq.ACK_ONLY, B_ADDR, A_ADDR)])
        self.assertEqual(self.m.tx[-1]["result"], "taken")
        self.wait_built()
        for step in range(1, 10):       # its build and key: 9 s
            clock[0] = last + 22.0 + step
            held = [t for t in told if t <= clock[0]]
            self.assertLess(clock[0] - max(held), twa, f"Twa ran out {clock[0] - last:.0f} s after the last key's "
                                                     "end, with this transmission passed and keying")
        self.m.air.done(self.m.air.n, True, "")
        self.assertEqual(self.m.tx[-1]["result"], "sent")
        self.assertGreater(clock[0] - last, twa, "the key ended past Twa from the last activity before it")
        self.assertEqual(told[-1], clock[0], "and its key's end starts Twa over again")

    def test_slow_retry_keeps_the_receiving_link_up(self):
        # 150L: the third DATA was dropped. The quiet wait and the next key together span Twa.
        self.m.node = object()
        self.r.conf["arq-test-drop"] = "data3"
        self.m.link_watch()
        for fsn in (0, 1, 2):
            raw = aq.encode(aq.DATA_ONLY, A_ADDR, B_ADDR, fsn=fsn, start=fsn == 0,
                            segment=spdu_data(13, 13) if not fsn else b"seg")
            self.m.heard_burst("r1", raw)
        self.assertEqual(self.m.drops[-1]["fsn"], 2)
        start = time.monotonic()
        self.m.live_carrier("r1", True)
        for step in range(21):
            now = start + 10.09 + step
            if now - self.m.activity_at["BB2BBB"] >= ale_ctl.TWA_S:
                self.r.link_down()
            self.m.air.poll(now)
        self.m.heard_burst("r1", raw)
        self.assertEqual(self.m.rx[-1]["result"], "to the node")

    def test_75l_data_drop_twa(self):
        self.r.conf["arq-test-drop"] = "data3"
        self.m.link_watch()
        sent = self.r.ale.proc.sent
        for fsn in range(3):
            raw = aq.encode(aq.DATA_ONLY, A_ADDR, B_ADDR, fsn=fsn, start=fsn == 0,
                            segment=spdu_data(13, 13) if not fsn else b"seg")
            if fsn == 2:
                sent.clear()
                self.m.activity_at.clear()
                self.m.activity("BB2BBB", time.monotonic())  # carrier just reported
            self.m.heard_burst("r1", raw, rate=75)
        self.assertEqual(self.m.drops[-1]["fsn"], 2)
        rx = sent[-1]
        sent.clear()
        self.m.activity_at.clear()
        self.m.on_transmission([aq.encode(aq.DATA_ONLY, B_ADDR, A_ADDR, fsn=2, segment=b"seg")], mode="75L")
        self.wait_built()
        self.m.air.done(self.m.air.n, True, "")
        for side, line in (("receiver", rx), ("sender", sent[-1])):
            with self.subTest(side=side):
                fields = line.split()
                twa = int(fields[2]) if len(fields) == 3 else ale_ctl.TWA_S * 1000
                self.assertGreater(twa, 9000 + 6 * 4800, "Twa ended the link before the 75L retry")
                self.assertEqual(twa, self.m.node_conf()["link_timeout_ms"])

    def test_long_key_keeps_only_its_own_claim_active(self):
        self.fake.seconds = 2 * ale_ctl.TWA_S
        self.m.on_transmission([aq.encode(aq.ACK_ONLY, B_ADDR, A_ADDR)])
        self.wait_built()
        start = self.m.activity_at["BB2BBB"]
        self.m.air.poll(start + ale_ctl.TWA_S / 2)
        self.assertGreater(self.m.activity_at["BB2BBB"], start)
        self.r.link_up("BB2BBB", "caller", claim="new")
        self.m.air.poll(start + ale_ctl.TWA_S)
        self.r.link_up("BB2BBB", "caller")
        self.m.air.poll(start + self.fake.seconds + 1)
        self.assertEqual(self.r.ale.proc.sent, ["ACTIVITY BB2BBB"] * 2)

    def test_refusals_after_the_gate_tell_the_node_it_was_lost(self):
        for how in ("build", "order", "key"):  # a link ended under it is cancelled, not refused (issue #95)
            with self.subTest(how=how):
                self.sent.clear()
                self.fake.fail = "the transmitter does not answer" if how == "build" else None
                self.r.refuse = "the radio is keyed under the claim" if how == "order" else None
                self.m.on_transmission([aq.encode(aq.ACK_ONLY, B_ADDR, A_ADDR)])
                self.wait_built()
                if how == "key":
                    self.m.air.done(self.m.air.n, False, "not keyed: busy: keyed")
                self.r.link_up("BB2BBB", "caller")
                self.assertEqual(self.m.tx[-1]["result"], "refused", how)
                self.assertEqual(self.sent, [aq.put_record("D")], how)
                self.assertEqual(self.r.events[-1][0], "arq-refused")
                self.assertIsNone(self.m.air.busy)

    def test_the_eom_pattern_is_refused_before_it_is_built(self):
        self.assertIsNone(aq.eom_at(os.urandom(64).replace(b"\xd2", b"\x00")))
        eom = bytes([0xD2, 0xA6, 0xA5, 0x4D])
        self.assertEqual(aq.eom_at(b"\x00\x00" + eom), 16)
        shifted = int.from_bytes(eom, "little") << 3  # the pattern at bit 3, across byte bounds
        self.assertEqual(aq.eom_at(shifted.to_bytes(5, "little")), 3)
        seg = b"ab" + eom + b"cd"
        self.m.on_transmission([aq.encode(aq.DATA_ONLY, B_ADDR, A_ADDR, fsn=0, start=True, segment=spdu_data(13, 13, seg))])
        self.assertEqual(self.m.tx[-1]["result"], "refused")
        self.assertIn("110A EOM pattern", self.m.tx[-1]["why"])
        self.assertEqual(self.fake.built, [], "never built")
        self.assertEqual(self.sent, [aq.put_record("D")])
        self.assertIn("arq-eom", [e for e, _ in self.r.events])

    def test_one_transmission_at_a_time(self):
        for _ in range(2):
            self.m.on_transmission([aq.encode(aq.ACK_ONLY, B_ADDR, A_ADDR)])
        self.wait_built()
        self.assertEqual(len(self.r.orders), 1, "the second waits for the first's key")
        self.m.air.done(1, True, "")
        self.wait_built()
        self.assertEqual(len(self.r.orders), 2)

    def test_drc_quality_and_failed_carrier_reach_the_node(self):
        self.r.conf["s5066-drc-enabled"] = "1"
        raw = aq.encode(aq.ACK_ONLY, A_ADDR, B_ADDR)
        self.m.heard_burst("r1", raw, rate=600, quality=6.25)
        good = B_ADDR.to_bytes(4, "big") + b"\x02\x58\x00\x02\x71"
        self.assertEqual(self.sent, [aq.put_record("C"), aq.put_record("F", raw), aq.put_record("Q", good),
                                     aq.put_record("c")])
        self.sent.clear()
        self.m.node = object()
        self.m.live_carrier("r1", True)
        self.m.live_carrier("r1", False, failed=True, rate=600)
        failed = B_ADDR.to_bytes(4, "big") + b"\x02\x58\x01\x80\x00"
        self.assertEqual(self.sent, [aq.put_record("C"), aq.put_record("Q", failed), aq.put_record("c")])

    def test_fixed_mode_precedence_on_the_radio(self):
        raw = aq.encode(aq.ACK_ONLY, B_ADDR, A_ADDR)
        self.r.conf.update({"waveform-mode": "2400S", "s5066-drc-enabled": "1"})
        for configured, request, negotiated, expected, source in (
                ("", "", None, "600S", None),
                ("", "", "300S", "300S", None),
                ("600L", "", "300S", "600L", "conf"),
                ("600L", "150L", "300S", "150L", "request"),
                ("600L", "", "300S", "600L", "conf")):
            with self.subTest(expected=expected, source=source):
                self.r.conf["s5066-tx-mode"] = configured
                self.assertEqual(self.m.set_tx_mode(request), (True, ""))
                self.m.on_transmission([raw], mode=negotiated)
                self.wait_built()
                self.assertEqual(self.fake.modes[-1], expected)
                self.assertEqual(self.m.view()["tx_mode"], {"setting": (request or configured) or None, "from": source})
                self.m.air.done(self.m.air.busy["n"], True, "")

    def test_drc_radio_waits_for_receive_before_building(self):
        self.m.live_carrier_until = time.monotonic() + 60
        self.m.on_transmission([aq.encode(aq.ACK_ONLY, B_ADDR, A_ADDR)], mode="300S")
        self.assertIsNone(self.m.air.busy)
        self.m.live_carrier_until = None
        self.m.air.poll(time.monotonic())
        self.wait_built()
        self.assertEqual(self.m.tx[-1]["mode"], "300S")
        self.assertEqual(len(self.r.orders), 1)

    def test_heard_d_pdus_go_to_the_node_and_nothing_else_does(self):
        self.m.link_watch()
        raw = aq.encode(aq.ACK_ONLY, A_ADDR, B_ADDR)
        self.assertFalse(self.m.heard_burst("r1", b"ZCZC an ordinary message NNNN"), "not 5066: the core's")
        self.assertFalse(self.m.heard_burst("other-radio", raw), "not the link's radio")
        self.assertTrue(self.m.heard_burst("r1", b"noise" + raw))
        self.assertEqual(self.sent, [aq.put_record("C"), aq.put_record("F", raw), aq.put_record("c")])
        self.assertEqual(self.m.rx[-1]["result"], "to the node")
        # the turnaround, our key's end to the far carrier, by its sample time: only after a key that left an answer
        # owed (issue #91)
        self.m.air.busy = None
        self.m.radio_done({"frames": [{"type": "DATA-ONLY", "fsn": 0}]}, "BB2BBB", True, "")
        t_done = time.time()
        self.m.heard_burst("r1", raw, t_done + 2.5)
        self.assertAlmostEqual(self.m.turnarounds[-1]["ms"], 2500, delta=50)
        self.assertTrue(self.m.turnarounds[-1]["key_end_at"])
        self.assertEqual(self.m.bursts[-1]["carrier_at"], aq.text_of(t_done + 2.5))

    def test_a_burst_with_the_sync_that_does_not_deframe_is_withheld_from_the_core(self):
        """Issue #96: a burst on the ALE link's radio that starts with the D_PDU sync but fails the header check is
        5066 traffic all the same: withheld from the core (heard_burst's "withheld"), never to the node, and logged
        (status.arq.rx, arq-withheld), not dropped silently. Elsewhere, or not starting with the sync, it is the
        core's as before."""
        self.m.link_watch()
        raw = bytearray(aq.encode(aq.ACK_ONLY, A_ADDR, B_ADDR))
        raw[-1] ^= 0xFF  # the header's CRC is wrong
        bad = bytes(raw)
        self.assertEqual(aq.deframe(bad), [], "it does not deframe")
        got = self.m.heard_burst("r1", bad)
        self.assertEqual(got, "withheld")
        self.assertEqual(self.sent, [], "nothing to the node")
        self.assertEqual(self.m.rx[-1]["result"][:9], "withheld:")
        self.assertEqual(self.m.rx[-1]["bytes"], len(bad))
        self.assertIn("arq-withheld", [e for e, _ in self.r.events])
        self.assertFalse(self.m.heard_burst("other-radio", bad), "not the link's radio: the core's")
        self.assertFalse(self.m.heard_burst("r1", b"ZCZC" + bad), "not starting with the sync: the core's")
        self.assertFalse(self.m.heard_burst("r1", b"\x01PNA1 " + bad), "a core frame: the core's")

    def test_a_turnaround_only_after_an_answer_owed_and_never_across_a_link_end(self):
        """Issue #91: a key that owed no answer (ACKs, a BREAK CONFIRM) starts no turnaround, and a link's end or a new
        claim clears the pairing, so no turnaround spans two links."""
        self.m.link_watch()
        raw = aq.encode(aq.ACK_ONLY, A_ADDR, B_ADDR)
        n = len(self.m.turnarounds)
        self.m.radio_done({"frames": [{"type": "ACK-ONLY", "fsn": None}]}, "BB2BBB", True, "")
        self.m.heard_burst("r1", raw, time.time() + 1.0)
        self.assertEqual(len(self.m.turnarounds), n, "an ACK owes no answer")
        self.m.radio_done({"frames": [{"type": "DATA-ONLY", "fsn": 0}]}, "BB2BBB", True, "")
        self.r.link_down()
        self.m.link_watch()
        self.r.link_up("BB2BBB", "caller", claim="C-2")
        self.m.link_watch()
        self.m.heard_burst("r1", raw, time.time() + 60.0)
        self.assertEqual(len(self.m.turnarounds), n, "no turnaround across the link's end")

    def test_the_ale_links_end_breaks_the_physical_link_here_at_once(self):
        """Issue #90: the node's link tagged with the ALE link's claim; when that ALE link ends the node is told L
        (nothing on the air), and a frame of the old physical link is refused on a new ALE link."""
        self.m.link_watch()
        self.m.on_link_state(B_ADDR, 2)
        self.assertEqual(self.m.view()["physical"][0]["claim"], "C-BB2BBB", "tagged with the ALE link's claim")
        self.r.link_down()
        self.m.link_watch()
        self.assertEqual(self.sent[-1], aq.put_record("L", B_ADDR.to_bytes(4, "big")))
        self.m.link_watch()
        self.assertEqual(self.sent.count(aq.put_record("L", B_ADDR.to_bytes(4, "big"))), 1, "told once")
        end = self.m.view()["link_ends"][-1]
        self.assertEqual((end["claim"], end["state"], end["idle_at"]), ("C-BB2BBB", "made", None))
        # the node has not answered yet, and a new ALE link comes up: its old link's BREAK is refused
        self.r.link_up("BB2BBB", "caller", claim="C-2")
        self.m.on_transmission([aq.encode(aq.EXP_NON_ARQ_DATA, B_ADDR, A_ADDR, segment=bytes([aq.CAS_BREAK << 4 | 4]))])
        self.assertEqual(self.m.tx[-1]["result"], "refused")
        self.assertIn("earlier ALE link", self.m.tx[-1]["why"])
        self.m.on_link_state(B_ADDR, 0)
        end = self.m.view()["link_ends"][-1]
        self.assertIsNotNone(end["idle_at"])
        self.assertLess(end["idle_s"], 1.0)
        # the node's new link is tagged with the new claim, and its frames pass
        self.m.on_link_state(B_ADDR, 1)
        self.assertEqual(self.m.phys["BB2BBB"]["claim"], "C-2")
        self.m.on_transmission([aq.encode(aq.EXP_NON_ARQ_DATA, B_ADDR, A_ADDR, segment=bytes([aq.CAS_REQUEST << 4]))])
        self.assertEqual(self.m.tx[-1]["result"], "taken")

    def test_the_end_keys_break_waits_for_its_confirm_or_one_link_wait(self):
        self.m.node = object()
        c = self.r.claims[0]
        c["to"] = "BB2BBB"
        self.m.link_watch()
        self.assertFalse(self.m.break_first(c), "no physical link made: nothing to break")
        self.m.on_link_state(B_ADDR, 2)
        self.assertTrue(self.m.break_first(c))
        self.assertEqual(self.sent[-1], aq.put_record("B", B_ADDR.to_bytes(4, "big")))
        self.assertFalse(self.m.break_over(c, time.monotonic()), "the BREAK not keyed yet")
        self.m.key_over({"frames": [{"type": "PHYSICAL LINK BREAK"}]})
        wait = self.m.break_wait_s()
        self.assertFalse(self.m.break_over(c, time.monotonic() + wait - 0.5))
        self.assertTrue(self.m.break_over(c, time.monotonic() + wait + 0.1), "one link wait with no CONFIRM")
        self.assertIn("no BREAK CONFIRM", self.m.view()["breaks"][-1]["result"])
        self.m.on_link_state(B_ADDR, 2)  # made again (the test's), broken by the CONFIRM this time
        self.assertTrue(self.m.break_first(c))
        self.m.on_link_state(B_ADDR, 0)
        self.assertTrue(self.m.break_over(c, time.monotonic()))
        self.assertEqual(self.m.view()["breaks"][-1]["result"], "confirmed")

    # -- issue #95: an ARQ frame held when its ALE link ends
    def cancelled_ok(self, entry, n_d):
        self.assertEqual(entry["result"], "cancelled", entry)
        self.assertIn("link", entry["why"])
        self.assertTrue(entry.get("cancelled_at"))
        self.assertEqual(self.sent.count(aq.put_record("D")), n_d, "the node is told D: not sent, as lost on the air")
        self.assertEqual(list(self.m.refused), [], "cancelled at the link's end, never counted refused")

    def test_the_link_s_end_cancels_a_frame_built_or_queued_and_never_orders_it(self):
        """Issue #95 (Har, 2026-12-02): nothing checked the link again once a frame was handed on. A frame being built,
        and one queued behind it, are cancelled the moment the ALE link ends: the node told D for each, nothing
        ordered, nothing counted refused."""
        self.m.link_watch()
        self.m.on_transmission([aq.encode(aq.ACK_ONLY, B_ADDR, A_ADDR)])
        self.m.on_transmission([aq.encode(aq.ACK_ONLY, B_ADDR, A_ADDR)])
        first, second = list(self.m.tx)[-2:]
        self.r.link_down()
        self.m.link_watch()
        for e in (first, second):
            self.cancelled_ok(e, 2)
        self.assertIsNone(self.m.air.busy)
        self.assertFalse(self.m.air.queue)
        self.wait_built()
        self.assertEqual(self.r.orders, [], "its build came back after the end: never ordered")
        end = self.m.view()["ale_ends"][-1]
        self.assertEqual((end["to"], end["claim"]), ("BB2BBB", "C-BB2BBB"))
        self.assertLessEqual(end["at"], first["cancelled_at"])
        # and new ones are refused: no link
        self.m.on_transmission([aq.encode(aq.ACK_ONLY, B_ADDR, A_ADDR)])
        self.assertEqual(self.m.tx[-1]["result"], "refused")

    def test_a_frame_built_after_the_end_is_cancelled_not_refused(self):
        self.m.link_watch()
        self.m.on_transmission([aq.encode(aq.ACK_ONLY, B_ADDR, A_ADDR)])
        self.r.link_down()  # the loop has not seen it yet when the build comes back
        self.wait_built()
        self.cancelled_ok(self.m.tx[-1], 1)
        self.assertEqual(self.r.orders, [])

    def test_the_link_s_end_cancels_a_frame_the_ptt_owner_holds(self):
        """Ordered, and not keyed yet: the PTT owner is told (arq_cancel: gale-key reads no claim for it in its check
        before PTT on; draws-send's go file goes) and its answer, not keyed, is the frame cancelled at the link's end."""
        self.m.link_watch()
        self.m.on_transmission([aq.encode(aq.ACK_ONLY, B_ADDR, A_ADDR)])
        self.wait_built()
        n = self.m.air.n
        self.assertEqual(self.m.tx[-1]["state"], "ordered")
        self.assertFalse(self.m.held_cancelled("C-BB2BBB"))
        self.r.link_down()
        self.m.link_watch()
        self.assertEqual(self.r.cancels, [n], "the PTT owner is told at once")
        self.assertTrue(self.m.held_cancelled("C-BB2BBB"), "its claim reads cancelled to gale-key's check")
        self.assertFalse(self.m.held_cancelled("C-other"))
        self.assertEqual(self.sent, [], "no D until the PTT owner answers")
        self.m.link_watch()
        self.assertEqual(self.r.cancels, [n], "told once")
        self.m.air.done(n, False, "not keyed: the radio is not under the order's claim")
        self.cancelled_ok(self.m.tx[-1], 1)
        self.assertIsNone(self.m.air.busy)

    def test_a_frame_already_keying_at_the_link_s_end_finishes_and_is_reported(self):
        """On air at the end: the key is not cut (the single PTT owner ends its own key, and a cut 110A burst carries
        nothing); it finishes, is reported sent, with its key's start before the link's end."""
        self.m.link_watch()
        self.m.on_transmission([aq.encode(aq.ACK_ONLY, B_ADDR, A_ADDR)])
        self.wait_built()
        n = self.m.air.n
        started = time.time() - 0.5
        self.r.link_down()
        self.m.link_watch()
        self.m.air.done(n, True, "", key_at=started)
        e = self.m.tx[-1]
        self.assertEqual(e["result"], "sent")
        self.assertEqual(e["key_at"], aq.text_of(started))
        self.assertTrue(e["link_end_at"])
        self.assertLess(e["key_at"], e["link_end_at"], "keyed before the end: let finish")
        self.assertEqual(self.sent, [aq.put_record("D")])
        self.assertEqual(list(self.m.refused), [])

    # -- ALE frames before a held ARQ frame (choice 6 on Har, 2026-12-02)
    def test_an_ale_frame_withdraws_a_held_frame_and_it_is_cancelled_not_refused(self):
        """An ALE frame on the link while the PTT owner holds an ARQ frame not yet on the air: that frame is withdrawn
        as at the link's end (arq_cancel; its claim reads cancelled to gale-key's check), and the owner's answer, not
        keyed, cancels it with the node told D, never counted refused. Only the frame held under that claim."""
        self.m.link_watch()
        self.m.on_transmission([aq.encode(aq.ACK_ONLY, B_ADDR, A_ADDR)])
        self.wait_built()
        n = self.m.air.n
        self.assertFalse(self.m.air.withdraw(n, "C-other"), "another claim's frame: not withdrawn")
        self.assertFalse(self.m.air.withdraw(n + 1, "C-BB2BBB"), "another frame: not withdrawn")
        self.assertEqual(self.r.cancels, [])
        self.assertTrue(self.m.air.withdraw(n, "C-BB2BBB"))
        self.assertEqual(self.r.cancels, [n], "the PTT owner is told at once")
        self.assertTrue(self.m.held_cancelled("C-BB2BBB"))
        self.assertTrue(self.m.air.withdraw(n, "C-BB2BBB"), "asked again: still withdrawn")
        self.assertEqual(self.r.cancels, [n], "told once")
        self.assertEqual(self.sent, [], "no D until the PTT owner answers")
        self.m.air.done(n, False, "no go before PTT on")
        e = self.m.tx[-1]
        self.assertEqual(e["result"], "cancelled", e)
        self.assertTrue(e["why"].startswith(aq.ALE_FIRST_WHY), e["why"])
        self.assertTrue(e.get("withdrawn_at") and e.get("cancelled_at"))
        self.assertEqual(self.sent, [aq.put_record("D")], "the node is told D: lost on the air, so ARQ resends it")
        self.assertEqual(list(self.m.refused), [])

    def test_a_withdrawn_frame_already_on_the_air_is_reported_sent(self):
        self.m.link_watch()
        self.m.on_transmission([aq.encode(aq.ACK_ONLY, B_ADDR, A_ADDR)])
        self.wait_built()
        n = self.m.air.n
        self.assertTrue(self.m.air.withdraw(n, "C-BB2BBB"))
        self.m.air.done(n, True, "", key_at=time.time() - 0.3)
        e = self.m.tx[-1]
        self.assertEqual(e["result"], "sent")
        self.assertNotIn("link_end_at", e, "no link end: the withdrawal was for an ALE frame")

    def test_only_an_ordered_frame_is_withdrawn(self):
        self.m.link_watch()
        self.m.on_transmission([aq.encode(aq.ACK_ONLY, B_ADDR, A_ADDR)])
        n = self.m.air.n
        self.assertEqual(self.m.tx[-1]["state"], "building")
        self.assertFalse(self.m.air.withdraw(n, "C-BB2BBB"), "being built: not with the PTT owner")
        self.wait_built()

    def test_every_key_carries_its_start(self):
        self.m.link_watch()
        self.m.on_transmission([aq.encode(aq.ACK_ONLY, B_ADDR, A_ADDR)])
        self.wait_built()
        self.m.air.done(self.m.air.n, True, "")
        self.assertTrue(self.m.tx[-1]["key_at"], "with no start told, the key's end less its air time")
        self.assertNotIn("link_end_at", self.m.tx[-1])


class ChannelHold(unittest.TestCase):
    """The T1 stand's hold (arq_test_hold, --test-fakes only): the next transmission the gate passes on the channel air
    waits, as a PTT owner holds an order, so T1 can end the link under it (issue #95)."""

    def setUp(self):
        self.root = tempfile.mkdtemp(dir=os.environ.get("TMPDIR"))
        self.addCleanup(shutil.rmtree, self.root)
        self.r = FakeRunner(self.root, A_ADDR, {"BB2BBB": B_ADDR})
        self.m = aq.Manager(self.r)
        self.m.proc_key = (SVC, A_ADDR, (("BB2BBB", B_ADDR),))
        self.m.kinds = aq.Kinds(self.m.saps())
        self.sent, self.aired = [], []
        self.m.to_node = self.sent.append
        self.m.air = aq.ChannelAir(1)
        self.m.air.conn = types.SimpleNamespace(send=lambda d: self.aired.append(d) or True, flush=lambda: True,
                                                close=lambda: None, fileno=lambda: -1)
        self.r.link_up("BB2BBB", "caller")
        self.m.link_watch()

    def test_the_spec(self):
        self.assertEqual(self.m.set_test_hold("x")[0], False)
        self.assertEqual(self.m.set_test_hold("0")[0], False)
        self.assertEqual(self.m.set_test_hold("61")[0], False)
        self.assertEqual(self.m.set_test_hold("20"), (True, ""))
        self.assertEqual(self.m.view()["test_hold"]["setting"], "20")
        self.assertEqual(self.m.set_test_hold(""), (True, ""))
        self.assertIsNone(self.m.view()["test_hold"]["setting"])

    def test_a_held_frame_goes_when_its_hold_is_over(self):
        self.m.set_test_hold("5")
        self.m.on_transmission([aq.encode(aq.ACK_ONLY, B_ADDR, A_ADDR)])
        self.assertEqual((self.m.tx[-1]["result"], self.m.tx[-1]["state"]), ("taken", "held"))
        self.assertEqual(self.aired, [])
        self.assertIsNone(self.m.view()["test_hold"]["setting"], "one frame only")
        self.m.hold_watch(time.monotonic() + 1)
        self.assertEqual(self.aired, [])
        self.m.hold_watch(time.monotonic() + 6)
        self.assertEqual(len(self.aired), 1)
        self.assertEqual(self.m.tx[-1]["result"], "sent")
        self.assertTrue(self.m.tx[-1]["key_at"])

    def test_the_link_s_end_cancels_the_held_frame(self):
        self.m.set_test_hold("20")
        self.m.on_transmission([aq.encode(aq.ACK_ONLY, B_ADDR, A_ADDR)])
        self.r.link_down()
        self.m.link_watch()
        self.m.hold_watch(time.monotonic() + 30)
        e = self.m.tx[-1]
        self.assertEqual(e["result"], "cancelled")
        self.assertEqual(self.aired, [], "never on the air")
        self.assertEqual(self.sent, [aq.put_record("D")])
        self.assertEqual(list(self.m.refused), [])


@unittest.skipUnless(os.access(NODE, os.X_OK), f"no s5066-node in {BUILD}")
class RadioPair(unittest.TestCase):
    """Har calls (A), Gangleri answers (B): two real nodes behind two managers, each on the radio air, the bursts
    handed over whole after their air time as live-110a hands them over."""

    TIMERS = Pair.TIMERS

    def start_pair(self, drc=False, fixed=""):
        self.root = tempfile.mkdtemp(dir=os.environ.get("TMPDIR"))
        self.addCleanup(shutil.rmtree, self.root)
        self.fake = FakeAppaTx()
        old, aq.appa_tx = aq.appa_tx, self.fake
        self.addCleanup(setattr, aq, "appa_tx", old)
        self.ether = Ether(scale=0.1)
        timers = dict(self.TIMERS)
        if drc:
            timers.update({"s5066-data-rate": "600", "s5066-drc-enabled": "1"})
        mk = lambda name, own, peers: RadioRunner(  # noqa: E731
            os.path.join(self.root, name), own, peers,
            dict(timers, **{"s5066-port": str(free_port()), "s5066-channel-port": str(free_port())}), self.ether)
        self.a = mk("har", A_ADDR, {"BB2BBB": B_ADDR})
        self.b = mk("gangleri", B_ADDR, {"AA1AAA": A_ADDR})
        self.a.conf["s5066-tx-mode"] = fixed
        self.ma, self.mb = aq.Manager(self.a), aq.Manager(self.b)
        self.ether.sides = {self.a: self.ma, self.b: self.mb}
        self.addCleanup(self.ma.stop_all)
        self.addCleanup(self.mb.stop_all)
        self.a.link_up("BB2BBB", "caller")
        self.b.link_up("AA1AAA", "called", kind="automatic")
        self.pump(lambda: self.ma.ready() and self.mb.ready(), 10, "both nodes ready")

    def pump(self, until, seconds, what):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            mono = time.monotonic()
            for r, m in ((self.a, self.ma), (self.b, self.mb)):
                m.poll(mono)
                q, r.queue = r.queue, []
                for _, n, t, why, bs in q:
                    m.air.built(n, t, why, bs)
            self.ether.poll()
            fds = self.ma.fds() + self.mb.fds()
            rd = select.select(fds, [], [], 0.02)[0] if fds else []
            for m in (self.ma, self.mb):
                m.handle(rd)
            if until():
                return
        self.fail(f"not within {seconds} s: {what}; A tx {list(self.ma.tx)[-4:]}; B tx {list(self.mb.tx)[-4:]}")

    def test_operator_receipt_on_made_link_uses_unit_arq(self):
        self.TIMERS = dict(self.TIMERS, **{"s5066-max-tx-ms": "20000"})
        self.start_pair(fixed="75L")
        self.assertTrue(self.mb.set_tx_mode("75L")[0])
        for r, m in self.ether.sides.items():
            r.arq = m
            r.conf["waveform-mode"] = "600S"
            r.tables = {SVC: {"transmit": True}}
            r.send_channel = lambda svc: self.fail("operator send reached the plain burst path")
        self.b.conf["arq-test-drop"] = "data3"
        submit = gale_rx.Runner.sis_submit
        self.assertIsNone(submit(self.a, "msg", SVC, "operator", req_of(b"x" * 800)))
        self.pump(lambda: self.a.sis.answers, 40, "message confirmed")
        self.assertIsNone(self.a.sis.answers[-1][2])
        self.assertEqual(self.a.sis.frames, [("msg", sis.unidata_confirm(13, 0, b"x" * 800))])
        self.assertEqual(len(self.b.indications), 1)
        self.assertTrue(self.ma.resent)
        self.pump(lambda: self.ma.tx[-1]["result"] == "sent" and
                  self.ma.tx[-1]["frames"][0]["type"] == "ACK-ONLY", 10, "delivery confirm ACK")
        self.assertEqual([f["type"] for f in self.ma.tx[-1]["frames"]], ["ACK-ONLY"] * 2)

        # Use the controller's unit order, grant, digest and go file. The driver hands
        # the burst to the same simulated ether in place of invoking draws-send.
        b = self.b
        b.unit = lambda: True
        b.ale.proc.address = next(iter(self.a.ale.links))
        b.ale.frame_refusal = lambda c, wav: None
        b.ale.key = lambda c, keyed, *args: c.update(keyed=keyed)
        b.unit_ale_gate = lambda *args, **kw: None
        b.conf["draws-dry-run"] = "yes"
        b.lock, b.done = threading.Lock(), []
        for name in ("arq_order", "unit_arq_gate", "answered_link", "arq_cancel_go", "arq_key_done"):
            setattr(b, name, getattr(gale_rx.Runner, name).__get__(b))
        b.cat = object.__new__(gale_rx.radio_head.DrawsUnit)
        b.cat.hold_refusal = lambda: None

        def send(wav, timeout, **kw):
            with open(wav, "rb") as f:
                data = f.read()
            return types.SimpleNamespace(keyed=os.path.isfile(kw["go"]), code=0, dry=True, why="",
                                         tx={}, started=None, ended=None, data=data)

        b.cat.send = send
        receipt = dict(req_of(b"receipt"), tx_mode=sis.TX_NON_ARQ)
        self.assertIsNone(submit(b, "receipt", SVC, "operator", receipt))
        self.assertFalse(b.sis.frames)
        self.assertIn("link-arq", [kw["why_code"] for event, kw in b.events if event == "sis-route"])
        self.pump(lambda: b.done, 10, "unit order")
        tag, n, sent, rep, why = b.done.pop()
        self.assertEqual(tag, "arq-unit")
        self.assertEqual(self.mb.tx[-1]["control"], "local")
        self.assertTrue(any(f["kind"] == aq.OPERATOR for f in self.mb.tx[-1]["frames"]))
        self.assertTrue(self.ma.heard_burst("r1", rep[0].data, time.time(), 75, None))
        b.arq_key_done(tag, n, sent, rep, why)
        self.assertFalse(b.sis.frames)  # Keying alone cannot complete this receipt.
        self.pump(lambda: b.sis.answers, 10, "receipt confirmed")
        # The core matches a non-ARQ send to LOCAL_SENT carrying its original U_PDU.
        self.assertEqual(b.sis.frames, [("receipt", sis.local_sent(b"receipt"))])
        self.assertIsNone(b.sis.answers[-1][2])
        self.assertEqual([p["updu"] for _, p in self.a.indications], [b"receipt"])
        self.assertEqual(self.mb.requests[-1]["state"], "delivered")
        self.assertTrue(any(f["type"] in ("ACK-ONLY", "DATA-ACK") for f in self.ma.tx[-1]["frames"]))
        self.assertFalse(any(event == "send-accepted" for event, _ in b.events))

        # A plain burst queued before setup cannot slip past the last check on either radio.
        for r in (self.a, b):
            refused = []
            r.ttl_out = lambda *args: False
            r.finish = lambda s, result, why: refused.append(result)
            r.after_send = lambda c: None
            gale_rx.Runner.order(r, {"c": {"kind": "operator", "service": SVC}}, r.claims[0])
            self.assertEqual(refused, ["refused"])

        # The same SIS choice on the caller's radio, including a node refusal.
        self.ma.breaking[next(iter(self.a.ale.links))] = {}
        self.assertIsNotNone(submit(self.a, "again", SVC, "operator", dict(receipt)))
        self.ma.breaking.clear()
        self.assertIsNone(submit(self.a, "again", SVC, "operator", dict(receipt)))
        self.assertEqual(self.ma.pending[-1]["req"]["tx_mode"], sis.TX_NON_ARQ)

    def test_1200s_late_setup_leaves_time_for_data3_resend(self):
        import ale_leg

        self.TIMERS = dict(self.TIMERS, **{"s5066-max-tx-ms": "20000"})
        self.start_pair(fixed="1200S")
        self.assertTrue(self.mb.set_tx_mode("1200S")[0])
        self.b.conf["arq-test-drop"] = "data3"
        ios = {name: types.SimpleNamespace(port=0, kiosk="", api=lambda _, n=name: {"station": n})
               for name in ("har", "gangleri")}
        leg = ale_leg.LinkSend(ios, "har", "gangleri", {}, self.root, arq=True)
        leg.arq_mode = "1200S"
        env = leg.env()
        inbox_ms = 60000 * int(env["GALE_RT_ARQ_AIR_FACTOR"]) + int(env.get("GALE_RT_ARQ_SETUP_MS", 0))

        msg = b"x" * 900
        self.assertIsNone(self.ma.submit("cid", SVC, "operator", req_of(msg)))
        # Replay the walk clock at first data, without sleeping through CAS retries.
        # Submission 23:06:31, made :07:28, data :07:38, end key :07:41.
        self.pump(lambda: any(f["fsn"] == 4 for e in self.ma.tx for f in e["frames"]), 15, "first burst")
        if inbox_ms <= 70000:
            self.a.claims[0]["to"] = "BB2BBB"
            self.assertTrue(self.ma.break_first(self.a.claims[0]))
        self.pump(lambda: self.a.sis.answers, 20, "sender result")
        self.assertEqual([d["fsn"] for d in self.mb.drops], [2])
        self.assertIsNone(self.a.sis.answers[-1][2])
        self.assertIn((2, "03"), [(f["rx_lwe"], f["acks"]) for e in self.mb.tx
                                  for f in e["frames"] if f["type"] == "ACK-ONLY"])
        self.assertEqual([e["fsn"] for e in self.ma.resent], [2])
        self.assertEqual([p["updu"] for _, p in self.b.indications], [msg])
        self.assertFalse(self.ma.breaking)

    def test_fixed_mode_reaches_an_unconfigured_peer_and_suspends_drc(self):
        self.start_pair(drc=True, fixed="600L")
        self.ether.quality[self.mb] = 6.25
        for n, request, expected in ((1, None, "600L"), (2, "300L", "300L"), (3, "", "600L")):
            if request is not None:
                self.assertEqual(self.ma.set_tx_mode(request), (True, ""))
            first_tx = len(self.ma.tx)
            payload = f"fixed burst {n}".encode()
            self.assertIsNone(self.ma.submit(str(n), SVC, "operator", req_of(payload)))
            self.pump(lambda: len(self.a.sis.answers) == n, 30, f"payload {n} confirmed")
            self.assertEqual(self.b.indications[-1][1]["updu"], payload)
            self.assertEqual(self.mb.view()["tx_mode"], {"setting": None, "from": None})
            sent = list(self.ma.tx)[first_tx:]
            self.assertTrue(sent)
            self.assertEqual({e["mode"] for e in sent}, {expected})
            self.assertFalse(any(f["type"] == "MANAGEMENT" for e in sent for f in e["frames"]))

    def test_runtime_fixed_mode_can_clear_back_to_drc(self):
        self.start_pair(drc=True)
        self.assertEqual(self.ma.set_tx_mode("600L"), (True, ""))
        self.ether.quality[self.mb] = 6.25
        self.assertIsNone(self.ma.submit("fixed", SVC, "operator", req_of(b"fixed")))
        self.pump(lambda: self.a.sis.answers, 30, "fixed burst confirmed")
        self.assertEqual({e["mode"] for e in self.ma.tx}, {"600L"})
        self.assertEqual(self.ma.set_tx_mode(""), (True, ""))
        self.assertIsNone(self.ma.submit("adaptive", SVC, "operator", req_of(b"adaptive")))
        self.pump(lambda: len(self.a.sis.answers) == 2 and
                  any(e["mode"] == "300S" for e in self.ma.tx), 30, "DRC resumed")

    def test_drc_radio_exchange(self):
        self.start_pair(drc=True)
        self.ether.quality[self.mb] = 6.25
        first, second = b"first at 600S", b"second after DRC"
        self.assertIsNone(self.ma.submit("first", SVC, "operator", req_of(first)))
        self.pump(lambda: self.a.sis.answers and any(e.get("mode") == "300S" and e["result"] == "sent"
                                                    for e in self.ma.tx), 30, "negotiated 300S")
        self.ether.quality[self.mb] = 8.0
        self.assertIsNone(self.ma.submit("second", SVC, "operator", req_of(second)))
        self.pump(lambda: len(self.a.sis.answers) == 2, 30, "second payload confirmed")
        self.assertEqual([p["updu"] for _, p in self.b.indications], [first, second])
        self.assertTrue(any(e.get("mode") == "300S" and
                            any(f["type"].startswith("DATA") for f in e["frames"]) for e in self.ma.tx))
        self.assertTrue(all(e.get("mode") == "600S" for e in self.mb.tx))

    def test_delivered_whole_with_the_dropped_frame_resent_and_the_receipt_by_arq(self):
        self.start_pair()
        self.b.conf["arq-test-drop"] = "data3"
        msg = os.urandom(700)  # 4 data frames of 200
        self.assertIsNone(self.ma.submit("cid-1", SVC, "operator", req_of(msg)))
        self.pump(lambda: self.a.sis.answers, 90, "A's answer")
        self.assertIsNone(self.a.sis.answers[-1][2], self.a.sis.answers[-1])
        self.assertEqual([p["updu"] for _, p in self.b.indications], [msg], "whole, once, in order")
        dropped = self.mb.drops[0]["fsn"]
        self.assertIn(dropped, [x["fsn"] for x in self.ma.resent], "the sender resent the dropped frame")
        rxd = [e["result"] for e in self.mb.rx if e["fsn"] == dropped and e["type"].startswith("DATA")]
        self.assertEqual(rxd[:2], ["dropped: the test drop (arq-test-drop)", "to the node"])
        self.assertTrue(all(o["control"] == "local" for o in self.a.orders), "A keys under its operator's claim")
        self.assertTrue(all(o["standing"] == "ale" for o in self.b.orders), "B keys only answers, under ale")
        self.assertTrue(self.ma.turnarounds, "turnarounds measured")
        rec = os.urandom(300)
        self.assertTrue(self.mb.view_linked({"to": "AA1AAA"}))
        self.assertIsNone(self.mb.submit("cid-b", SVC, "operator", req_of(rec)))
        self.pump(lambda: self.b.sis.answers, 60, "B's receipt answered")
        self.assertIsNone(self.b.sis.answers[-1][2])
        self.assertEqual([p["updu"] for _, p in self.a.indications], [rec])
        self.assertTrue(all(e["result"] == "sent" for e in list(self.ma.tx) + list(self.mb.tx)))


if __name__ == "__main__":
    unittest.main()
