# SPDX-License-Identifier: GPL-3.0-or-later
"""tools/sis.py: the SIS codec byte for byte against the C++ codec's vectors
(tests/s5066_sis_test.cpp, written from the same layouts, STANAG 5066 Annex A v1.2), and the
server's own answers: the peer check (the peer's whole control group, against the one systemd
gives for the core's unit), bind, the SAP, the MTU, the mode, keep-alive, unbind.

  python3 -I tests/test_sis.py
"""
import json
import os
import select
import shutil
import socket
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tools"))
import sis  # noqa: E402

H = bytes([0x90, 0xEB, 0x00])
HI = b"hi"


class Codec(unittest.TestCase):
    """Each vector is the one in tests/s5066_sis_test.cpp; the Annex A section is cited."""

    def test_bind_request(self):
        # SAP 3 rank 0, ARQ, node delivery confirmation (A.2.2.3, Figures A-2, A-3).
        want = H + bytes([0x00, 0x04, 0x01, 0x30, 0x14, 0x00])
        self.assertEqual(sis.bind_request(3, 0, {"tx_mode": 1, "confirm": 1}), want)
        d = sis.decode(want[5:])
        self.assertEqual((d["sap"], d["rank"], d["st"]["tx_mode"], d["st"]["confirm"], d["st"]["retx"]), (3, 0, 1, 1, 0))
        # Every field at its maximum.
        wm = H + bytes([0x00, 0x04, 0x01, 0xFF, 0x2F, 0xA0])
        st = {"tx_mode": 2, "confirm": 3, "order": 1, "extended": 1, "retx": 10}
        self.assertEqual(sis.bind_request(15, 15, st), wm)
        self.assertEqual(sis.decode(wm[5:])["st"], st)
        # The unused low nibble is ignored on decode.
        self.assertEqual(sis.decode(bytes([0x01, 0x30, 0x14, 0x0F]))["st"]["retx"], 0)
        with self.assertRaises(sis.SisError):
            sis.decode(bytes([0x01, 0x30, 0x14]))  # the wrong length

    def test_bind_answers_unbind_keep_alive(self):
        self.assertEqual(sis.unbind_request(), H + bytes([0x00, 0x01, 0x02]))  # A.2.2.4
        self.assertEqual(sis.decode(bytes([0x02])), {"type": 2})
        wa = H + bytes([0x00, 0x04, 0x03, 0x30, 0x08, 0x00])  # A.2.2.5: SAP 3, MTU 2048
        self.assertEqual(sis.bind_accepted(3, 2048), wa)
        self.assertEqual(sis.decode(wa[5:]), {"type": 3, "sap": 3, "mtu": 2048})
        wr = H + bytes([0x00, 0x02, 0x04, 0x03])  # A.2.2.6: SAP ID already allocated
        self.assertEqual(sis.bind_rejected(sis.BIND_REJ_SAP_ALLOCATED), wr)
        self.assertEqual(sis.decode(wr[5:])["reason"], 3)
        wi = H + bytes([0x00, 0x02, 0x05, 0x01])  # A.2.2.7
        self.assertEqual(sis.unbind_indication(1), wi)
        self.assertEqual(sis.decode(wi[5:])["reason"], 1)
        wk = H + bytes([0x00, 0x01, 0x11])  # A.2.2.18
        self.assertEqual(sis.keep_alive(), wk)
        self.assertEqual(sis.decode(wk[5:]), {"type": 17})

    def test_unidata_request(self):
        # Priority 2, SAP 3, address 0x102, ARQ with node confirmation, 5 retransmissions, TTL
        # 0xABCDE, "hi" (A.2.2.20, Figure A-20; A.2.2.28.2, Figure A-29).
        want = H + bytes([0x00, 0x0E, 0x14, 0x23, 0x00, 0x00, 0x01, 0x02, 0x14, 0x5A, 0xBC, 0xDE, 0x00, 0x02]) + HI
        self.assertEqual(sis.unidata_request(2, 3, 0x102, {"tx_mode": 1, "confirm": 1, "retx": 5}, 0xABCDE, HI), want)
        d = sis.decode(want[5:])
        self.assertEqual((d["priority"], d["dest_sap"], d["dest_addr"], d["st"]["tx_mode"], d["st"]["confirm"],
                          d["st"]["retx"], d["ttl"], d["updu"]), (2, 3, 0x102, 1, 1, 5, 0xABCDE, HI))
        bad = bytearray(want)
        bad[16] = 0x03  # the U_PDU size disagrees with the frame (open5066 sis.c makes the same check)
        with self.assertRaises(sis.SisError):
            sis.decode(bytes(bad[5:]))
        with self.assertRaises(sis.SisError):
            sis.decode(bytes([0x14, 0x23, 0x00]))  # shorter than the 12-byte header
        # The raw address field keeps the size and group bits (A.2.2.28.1, Figure A-28).
        g = sis.unidata_request(2, 3, 0xF0000102, {"tx_mode": 1}, 0, HI)
        self.assertEqual(g[7:11], bytes([0xF0, 0x00, 0x01, 0x02]))

    def test_unidata_confirm_and_rejected(self):
        wc = H + bytes([0x00, 0x0A, 0x16, 0x03, 0x00, 0x00, 0x01, 0x02, 0x00, 0x02]) + HI  # A.2.2.22
        self.assertEqual(sis.unidata_confirm(3, 0x102, HI), wc)
        self.assertEqual(sis.decode(wc[5:]), {"type": 22, "dest_sap": 3, "dest_addr": 0x102, "data": HI})
        wj = H + bytes([0x00, 0x0A, 0x17, 0x43, 0x00, 0x00, 0x01, 0x02, 0x00, 0x02]) + HI  # A.2.2.23, reason 4
        self.assertEqual(sis.unidata_rejected(sis.UD_REJ_TOO_LARGE, 3, 0x102, HI), wj)
        self.assertEqual(sis.decode(wj[5:]), {"type": 23, "reason": 4, "dest_sap": 3, "dest_addr": 0x102, "data": HI})

    def test_unidata_indication(self):
        # The vector of tests/s5066_sis_test.cpp: priority 2, dest SAP 3, dest 0x102, ARQ, source
        # SAP 3, source 0x101, "hi" (A.2.2.21, Figure A-21; src/s5066_sis.h UnidataIndication).
        want = bytes([0x90, 0xEB, 0x00, 0x00, 0x0F, 0x15, 0x23, 0x00, 0x00, 0x01, 0x02,
                      0x13, 0x00, 0x00, 0x01, 0x01, 0x00, 0x02]) + HI
        self.assertEqual(sis.unidata_indication(2, 3, 0x102, 1, 3, 0x101, HI), want)
        self.assertEqual(sis.decode(want[5:]), {"type": 21, "priority": 2, "dest_sap": 3, "dest_addr": 0x102,
                                                "tx_mode": 1, "src_sap": 3, "src_addr": 0x101, "updu": HI})
        m3 = bytearray(want)
        m3[11] = 0x33  # transmission mode 3 carries block lists: refused, as the C++ codec does
        with self.assertRaises(sis.SisError):
            sis.decode(bytes(m3[5:]))
        with self.assertRaises(sis.SisError):
            sis.unidata_indication(0, 3, 0, 3, 3, 0, HI)
        bad = bytearray(want)
        bad[17] = 0x03
        with self.assertRaises(sis.SisError):
            sis.decode(bytes(bad[5:]))
        # The address fields in the core's form (s5066.cpp put_address): all stations as a group,
        # and address 0 (not known) as an individual address.
        self.assertEqual(sis.address_field(sis.ALL_STATIONS, True), 0xFFFFFFFF)
        self.assertEqual(sis.address_field(0), 0xE0000000)
        self.assertEqual(sis.address_field(0x102), 0xE0000102)

    def test_types_not_taken_and_frame_size(self):
        with self.assertRaises(sis.SisError):
            sis.decode(bytes([0x06, 0x00, 0, 0, 0, 0]))  # S_HARD_LINK_ESTABLISH
        self.assertEqual(len(sis.unidata_request(0, 0, 0, {}, 0, bytes(65535 - 12))), 65535 + 5)
        with self.assertRaises(sis.SisError):
            sis.unidata_request(0, 0, 0, {}, 0, bytes(65535 - 11))

    def test_frame_reader(self):
        a = sis.bind_request(3, 0, {"tx_mode": 1})
        b = sis.unidata_request(0, 3, 0, {"tx_mode": 1}, 0, HI)
        r = sis.FrameReader()
        got = []
        for x in a + b:  # one byte at a time: two bodies, nothing early
            r.feed(bytes([x]))
            while (body := r.next()) is not None:
                got.append(body)
        self.assertEqual(got, [a[5:], b[5:]])
        self.assertEqual((r.skipped, len(r.buf)), (0, 0))
        g = sis.FrameReader()  # garbage, a false sync (version 1) and a zero-size header
        g.feed(b"xy" + bytes([0x90, 0xEB, 0x01, 0x90, 0xEB, 0x00, 0x00, 0x00]) + a)
        self.assertEqual(g.next(), a[5:])
        self.assertEqual(g.skipped, 10)
        self.assertIsNone(g.next())
        h = sis.FrameReader()
        h.feed(b[:7])
        self.assertIsNone(h.next())
        h.feed(b[7:])
        self.assertEqual(h.next(), b[5:])


# systemctl for the tests: answers `show -p LoadState -p ControlGroup -- UNIT` from a JSON file,
# {"system": {...}, "user": {...}} with each manager's LoadState and ControlGroup ("fail": exit 1,
# "hang": sleeps), and keeps each argv beside it.
FAKE_SYSTEMCTL = """#!/usr/bin/env python3
import json, sys, time
a = sys.argv[1:]
spec = json.load(open(__file__ + ".json"))
with open(__file__ + ".log", "a") as f:
    f.write(json.dumps(a) + "\\n")
m = spec["user" if "--user" in a else "system"]
if m == "fail":
    sys.exit(1)
if m == "hang":
    time.sleep(30)
for k in ("ControlGroup", "LoadState"):
    print(f"{k}={m.get(k, '')}")
"""
USER_SLICE = "/user.slice/user-1000.slice/user@1000.service/app.slice"


class PeerCheck(unittest.TestCase):
    """The control group a peer must be in: read whole from the "0::" line, and asked of systemd
    for the core's unit."""

    UNIT = "core-test.service"

    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="sis-", dir=os.environ.get("TMPDIR"))
        self.addCleanup(shutil.rmtree, self.d, True)
        self.ctl = os.path.join(self.d, "systemctl")
        with open(self.ctl, "w") as f:
            f.write(FAKE_SYSTEMCTL)
        os.chmod(self.ctl, 0o755)

    def systemd(self, system, user):
        with open(self.ctl + ".json", "w") as f:
            json.dump({"system": system, "user": user}, f)
        if os.path.exists(self.ctl + ".log"):
            os.unlink(self.ctl + ".log")

    def asked(self):
        with open(self.ctl + ".log") as f:
            return [json.loads(x) for x in f]

    def test_cgroup_path_is_the_one_0_line_whole(self):
        for data, want in ((b"0::/system.slice/a.service\n", b"/system.slice/a.service"),
                           (b"12:pids:/x\n0::/system.slice/a.service\n1:name=systemd:/y\n", b"/system.slice/a.service"),
                           (b"0::/a\r0::/system.slice/a.service\n", b"/a\r0::/system.slice/a.service"),
                           (b"0::/\n", b"/"),
                           (b"1:name=systemd:/system.slice/a.service\n", None),  # v1 alone: not read
                           (b"0::/a\n0::/b\n", None),
                           (b"0::/system.slice/a.service", None),  # no line end: cut short
                           (b"0::system.slice/a.service\n", None),
                           (b"", None), ("0::/system.slice/a.service\n", None), (None, None)):
            self.assertEqual(sis.cgroup_path(data), want, repr(data))

    def test_valid_cgroup(self):
        for path, want in (("/system.slice/a.service", True), (USER_SLICE + "/a.service", True),
                           ("/", False), ("", False), ("system.slice/a.service", False), ("/a//b", False),
                           ("/a/../b", False), ("/a/", False), ("/a\n/b", False), (None, False), (b"/a", False)):
            self.assertEqual(sis.valid_cgroup(path), want, repr(path))

    def test_the_system_manager_s_unit(self):
        path = f"/system.slice/{self.UNIT}"
        self.systemd({"LoadState": "loaded", "ControlGroup": path}, {"LoadState": "loaded", "ControlGroup": "/nope"})
        self.assertEqual(sis.unit_cgroup(self.UNIT, self.ctl), (path, None))
        self.assertEqual(self.asked(), [["show", "-p", "LoadState", "-p", "ControlGroup", "--", self.UNIT]],
                         "the user's manager is not asked")

    def test_a_system_unit_that_is_not_running_is_never_looked_for_in_the_user_s_manager(self):
        # Before the core starts its unit has no control group. A user unit of the same name
        # (`systemd-run --user --unit=`) must not stand in for it.
        self.systemd({"LoadState": "loaded", "ControlGroup": ""},
                     {"LoadState": "loaded", "ControlGroup": f"{USER_SLICE}/{self.UNIT}"})
        self.assertEqual(sis.unit_cgroup(self.UNIT, self.ctl),
                         (None, f"core-unit {self.UNIT} is not running: it has no control group yet"))
        self.assertEqual(len(self.asked()), 1)
        self.systemd({"LoadState": "masked", "ControlGroup": ""},
                     {"LoadState": "loaded", "ControlGroup": f"{USER_SLICE}/{self.UNIT}"})
        self.assertIsNone(sis.unit_cgroup(self.UNIT, self.ctl)[0])

    def test_the_user_s_manager_when_the_system_manager_has_no_such_unit(self):
        path = f"{USER_SLICE}/{self.UNIT}"
        self.systemd({"LoadState": "not-found", "ControlGroup": ""}, {"LoadState": "loaded", "ControlGroup": path})
        self.assertEqual(sis.unit_cgroup(self.UNIT, self.ctl), (path, None))
        self.assertEqual(self.asked()[1], ["--user", "show", "-p", "LoadState", "-p", "ControlGroup", "--", self.UNIT])
        self.systemd({"LoadState": "not-found"}, {"LoadState": "not-found"})
        self.assertEqual(sis.unit_cgroup(self.UNIT, self.ctl),
                         (None, f"core-unit {self.UNIT} is not a unit of the system manager or of this user's"))
        self.systemd({"LoadState": "not-found"}, {"LoadState": "loaded", "ControlGroup": ""})
        self.assertIn("is not running", sis.unit_cgroup(self.UNIT, self.ctl)[1])

    def test_systemd_that_cannot_be_asked(self):
        # No answer from the system manager is not "no such unit": the user's is not asked.
        self.systemd("fail", {"LoadState": "loaded", "ControlGroup": f"{USER_SLICE}/{self.UNIT}"})
        self.assertEqual(sis.unit_cgroup(self.UNIT, self.ctl),
                         (None, "systemd could not be asked for core-unit's control group (exit 1)"))
        self.assertEqual(len(self.asked()), 1)
        self.systemd("hang", "fail")
        self.assertEqual(sis.unit_cgroup(self.UNIT, self.ctl, timeout=0.5),
                         (None, "systemd could not be asked for core-unit's control group (TimeoutExpired)"))
        self.assertEqual(sis.unit_cgroup(self.UNIT, os.path.join(self.d, "no-such-systemctl"))[1],
                         "systemd could not be asked for core-unit's control group (FileNotFoundError)")
        self.systemd({"LoadState": "not-found"}, "fail")  # a system service has no user manager to ask
        self.assertEqual(sis.unit_cgroup(self.UNIT, self.ctl),
                         (None, f"core-unit {self.UNIT} is not a unit of the system manager, and this user's manager "
                                "could not be asked (exit 1)"))
        self.systemd({"LoadState": "loaded", "ControlGroup": "/"}, "fail")
        self.assertEqual(sis.unit_cgroup(self.UNIT, self.ctl),
                         (None, f"systemd's control group for core-unit {self.UNIT} is not a path"))

    def test_a_name_that_is_not_a_service_unit_is_never_asked_for(self):
        self.systemd({"LoadState": "loaded", "ControlGroup": "/system.slice"}, "fail")
        for unit in ("", "core-test", "system.slice", "--user", "-x.service", "a/b.service", "a b.service", None):
            self.assertEqual(sis.unit_cgroup(unit, self.ctl),
                             (None, "core-unit is not a systemd service unit's name (NAME.service)"), repr(unit))
        self.assertFalse(os.path.exists(self.ctl + ".log"))


class Server(unittest.TestCase):
    """The server in this process: the client is this process, whose cgroup the test writes."""

    UNIT = "core-test.service"
    CGROUP = "/system.slice/core-test.service"

    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="sis-", dir=os.environ.get("TMPDIR"))
        self.addCleanup(shutil.rmtree, self.d, True)
        self.proc = os.path.join(self.d, "proc")
        self.cgroup(self.UNIT)
        self.taken, self.notes, self.gone, self.events = [], [], [], []
        self.answer = None  # what submit answers: None takes the message

        def submit(cid, service, kind, req):
            self.taken.append((cid, service, kind, req))
            return self.answer

        self.srv = sis.Server(self.CGROUP, {13: "operator", 14: "automatic"}, submit,
                              lambda *a: self.notes.append(a), self.gone.append,
                              lambda ev, **kw: self.events.append((ev, kw)), proc=self.proc)
        self.path = os.path.join(self.d, "s.sock")
        self.assertTrue(self.srv.open("svc-a", self.path))
        self.addCleanup(self.srv.close_all)

    def cgroup(self, unit):
        self.cgroup_text(f"0::/system.slice/{unit}\n")

    def cgroup_text(self, text):
        p = os.path.join(self.proc, str(os.getpid()))
        os.makedirs(p, exist_ok=True)
        with open(os.path.join(p, "cgroup"), "wb") as f:
            f.write(text.encode())

    def step(self, wait=0.02):
        """One pass of the controller's loop over the server; the seconds handle() took."""
        r, w, _ = select.select(self.srv.fds(), self.srv.wfds(), [], wait)
        t0 = time.monotonic()
        self.srv.handle(r, w)
        took = time.monotonic() - t0
        self.slowest = max(getattr(self, "slowest", 0.0), took)
        return took

    def pump(self, s=0.3):
        end = time.monotonic() + s
        while time.monotonic() < end:
            self.step()

    def slow_reader(self):
        """A bound client and the server's side of it, whose socket takes few bytes at a time."""
        c = self.bound(13)
        side = next(iter(self.srv.clients.values()))
        side.sock.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 4096)
        return c, side

    def connect(self):
        c = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        c.settimeout(2)
        c.connect(self.path)
        self.addCleanup(c.close)
        self.pump()
        return c

    def ask(self, c, data):
        """The one answer to data, or None when the server closed the connection."""
        try:
            c.sendall(data)
        except (BrokenPipeError, ConnectionResetError):
            return None
        self.pump()
        r = sis.FrameReader()
        end = time.monotonic() + 2
        while time.monotonic() < end:
            body = r.next()
            if body is not None:
                return sis.decode(body)
            try:
                chunk = c.recv(65536)
            except socket.timeout:
                break
            except ConnectionResetError:
                return None
            if not chunk:
                return None
            r.feed(chunk)
        return None

    def bound(self, sap=13):
        c = self.connect()
        self.assertEqual(self.ask(c, sis.bind_request(sap, 0, {"tx_mode": 2})), {"type": 3, "sap": sap, "mtu": 2048})
        return c

    def test_peer_in_another_unit_is_refused(self):
        self.cgroup("some-other.service")
        c = self.connect()
        self.assertIsNone(self.ask(c, sis.bind_request(13, 0, {"tx_mode": 2})), "closed with no answer")
        self.assertEqual(self.srv.clients, {})
        self.assertIn(("sis-refused", {"service": "svc-a", "why": "the peer does not run in core-unit"}), self.events)

    def test_a_cgroup_that_only_ends_in_the_unit_s_name_is_refused(self):
        # `systemd-run --user --unit=core-test.service` runs a process in a user cgroup whose last
        # part is the unit's name; so does a cgroup the user makes below its own. Neither is the unit.
        user = USER_SLICE
        for text in (f"0::{user}/{self.UNIT}\n",
                     f"0::/system.slice/{self.UNIT}/{self.UNIT}\n",
                     f"0::/system.slice/{self.UNIT}/sub\n",
                     f"1:name=systemd:/system.slice/{self.UNIT}\n0::{user}/x.scope\n",
                     # Only "\n" ends a line: the kernel refuses it in a cgroup's name, and nothing else.
                     f"0::{user}/a\r0::/system.slice/{self.UNIT}\n",
                     f"0::{user}/a\x0c0::/system.slice/{self.UNIT}\n",
                     f"0::/system.slice/{self.UNIT}\n0::/system.slice/{self.UNIT}\n",
                     f"0::/system.slice/{self.UNIT}"):  # cut short: no line end
            self.cgroup_text(text)
            c = self.connect()
            self.assertIsNone(self.ask(c, sis.bind_request(13, 0, {"tx_mode": 2})), repr(text))
            self.assertEqual(self.srv.clients, {}, repr(text))
            c.close()
        self.assertEqual(self.events[-1], ("sis-refused", {"service": "svc-a", "why": "the peer does not run in core-unit"}))
        self.cgroup(self.UNIT)
        self.bound(13)

    def test_a_user_unit_s_own_control_group_is_served_whole(self):
        self.srv.set_peer(f"{USER_SLICE}/{self.UNIT}")
        self.cgroup_text(f"0::{USER_SLICE}/{self.UNIT}\n")
        self.bound(13)
        self.cgroup(self.UNIT)  # the system unit of that name is another control group
        self.assertIsNone(self.ask(self.connect(), sis.keep_alive()))

    def test_no_control_group_refuses_everyone_and_says_why(self):
        why = "core-unit core-test.service is not running: it has no control group yet"
        self.srv.set_peer(None, why)
        self.assertEqual((self.srv.cgroup, self.srv.why), (None, why))
        self.assertIsNone(self.ask(self.connect(), sis.keep_alive()))
        self.assertEqual(self.events[-1], ("sis-refused", {"service": "svc-a", "why": why}))
        for bad in ("", "/", "system.slice/core-test.service", None):  # never a path to match by accident
            self.srv.set_peer(bad)
            self.assertEqual((self.srv.cgroup, self.srv.why),
                             (None, "core-unit's control group is not known: SIS is served to no one"), repr(bad))
            self.assertIsNone(self.ask(self.connect(), sis.keep_alive()))
        self.assertEqual(self.srv.clients, {})
        self.srv.set_peer(self.CGROUP)  # known at last (the core started): served from then on
        self.assertIsNone(self.srv.why)
        self.bound(13)

    def test_bind_saps(self):
        c = self.connect()
        self.assertEqual(self.ask(c, sis.bind_request(3, 0, {"tx_mode": 2})), {"type": 4, "reason": 2}, "invalid SAP")
        self.bound(13)
        d = self.connect()
        self.assertEqual(self.ask(d, sis.bind_request(13, 0, {"tx_mode": 2})), {"type": 4, "reason": 3}, "allocated")
        self.assertEqual(self.ask(d, sis.bind_request(14, 0, {"tx_mode": 2}))["type"], 3)
        self.assertEqual(self.ask(d, sis.bind_request(14, 0, {"tx_mode": 2})), {"type": 4, "reason": 0}, "bound once")

    def test_keep_alive(self):
        self.assertEqual(self.ask(self.connect(), sis.keep_alive()), {"type": 17})

    def test_indicate_to_the_bound_sap(self):
        self.assertEqual(self.srv.indicate("svc-a", 13, HI), 0, "no client bound")
        self.assertEqual(self.events[-1][1]["why"], "no client is bound on that SAP")
        op, auto = self.bound(13), self.bound(14)
        self.assertEqual(self.srv.indicate("svc-a", 13, HI), 1)
        self.assertEqual(self.srv.indicate("svc-b", 13, HI), 0, "another service's socket")
        op.settimeout(2)
        got = sis.decode(op.recv(100)[5:])
        self.assertEqual(got, {"type": 21, "priority": 0, "dest_sap": 13, "dest_addr": 0xFFFFFFFF,
                               "tx_mode": sis.TX_NON_ARQ, "src_sap": 0, "src_addr": 0xE0000000, "updu": HI})
        auto.settimeout(0.2)
        with self.assertRaises(socket.timeout):
            auto.recv(100)  # SAP 14 is not written
        self.assertEqual(self.srv.indicate("svc-a", 13, bytes(2049)), 0, "over the MTU")
        self.assertEqual(self.events[-1][1]["why"], "the U_PDU is over the MTU of 2048")
        self.assertEqual(self.srv.indicate("svc-a", 13, bytes(2048)), 1)

    def test_unidata_rejected_by_the_server(self):
        c = self.connect()
        r = self.ask(c, sis.unidata_request(0, 0, 0, {"tx_mode": 2}, 0, HI))
        self.assertEqual((r["type"], r["reason"], r["data"]), (23, 0, HI), "not bound")
        c = self.bound(13)
        big = bytes(2049)
        r = self.ask(c, sis.unidata_request(0, 0, 7, {"tx_mode": 2}, 0, big))
        self.assertEqual((r["type"], r["reason"], r["dest_addr"], len(r["data"])), (23, 4, 7, 2048))
        self.assertEqual(self.notes[-1][2:], ("refused", "the U_PDU is 2049 bytes, over the MTU of 2048"))
        r = self.ask(c, sis.unidata_request(0, 0, 0, {"tx_mode": 3}, 0, HI))
        self.assertEqual((r["type"], r["reason"]), (23, 0), "neither ARQ nor non-ARQ")
        self.assertEqual(self.taken, [])
        # ARQ (mode 1) goes to the controller, which hands it to its 5066 node (tools/arq_ctl.py), marked so.
        c.sendall(sis.unidata_request(0, 0, 0, {"tx_mode": 1}, 0, HI))
        self.pump()
        self.assertEqual(self.taken[-1][3]["tx_mode"], sis.TX_ARQ)
        self.taken.clear()
        # Exactly 2048 bytes is taken.
        c.sendall(sis.unidata_request(0, 0, 0, {"tx_mode": 2}, 0, bytes(2048)))
        self.pump()
        self.assertEqual(len(self.taken), 1)

    def test_kind_by_sap_and_the_one_answer(self):
        op, auto = self.bound(13), self.bound(14)
        op.sendall(sis.unidata_request(5, 1, 9, {"tx_mode": 2}, 30, HI))
        auto.sendall(sis.unidata_request(0, 1, 9, {"tx_mode": 0}, 0, b"yo"))  # default: the bind's mode 2
        self.pump()
        self.assertEqual([(t[1], t[2], t[3]["updu"]) for t in self.taken],
                         [("svc-a", "operator", HI), ("svc-a", "automatic", b"yo")])
        req = self.taken[0][3]
        self.assertEqual((req["priority"], req["ttl"], len(req["sha256"])), (5, 30, 64))
        self.assertTrue(self.srv.answer(self.taken[0][0], req))
        op.settimeout(2)
        self.assertEqual(sis.decode(op.recv(100)[5:]), {"type": sis.S_MANAGEMENT_MSG_INDICATION, "data": HI})
        self.assertTrue(self.srv.answer(self.taken[1][0], self.taken[1][3], (1, "late")))
        auto.settimeout(2)
        self.assertEqual(sis.decode(auto.recv(100)[5:])["reason"], 1)
        # Rejected by submit's word.
        self.answer = (0, "no channel for service svc-a")
        r = self.ask(op, sis.unidata_request(0, 0, 0, {"tx_mode": 2}, 0, HI))
        self.assertEqual((r["type"], r["reason"]), (23, 0))
        self.assertEqual(self.notes[-1][0], "svc-a")

    def test_unbind_and_close_drop_the_client(self):
        c = self.bound(13)
        cid = next(iter(self.srv.clients.values())).cid
        c.sendall(sis.unbind_request())
        self.pump()
        self.assertEqual(self.gone, [cid])
        self.assertFalse(self.srv.answer(cid, {"dest_sap": 0, "dest_addr": 0, "updu": HI, "tx_mode": sis.TX_NON_ARQ}), "no client to answer")
        d = self.bound(13)  # the SAP is free again (A.2.1.2)
        d.close()
        self.pump()
        self.assertEqual(len(self.gone), 2)

    def test_a_client_that_does_not_read_never_holds_the_loop_and_is_dropped(self):
        # Each oversized request is answered with 2061 bytes (the reject and its copy of the
        # U_PDU). The client reads none of them.
        c, side = self.slow_reader()
        self.slowest = 0.0
        big = sis.unidata_request(0, 0, 0, {"tx_mode": 2}, 0, bytes(2049))
        for _ in range(80):
            try:
                c.sendall(big)
            except OSError:
                break
            self.step()
        self.pump()
        self.assertLess(self.slowest, 0.25, "handle() never waits for a client to read")
        self.assertEqual(self.srv.clients, {}, "dropped once more than OUT_MAX bytes were held for it")
        self.assertEqual(self.gone, [side.cid])
        self.assertIn(("sis-closed", {"service": "svc-a", "why": "the client does not read its answers"}), self.events)
        self.assertFalse(self.srv.answer(side.cid, {"dest_sap": 0, "dest_addr": 0, "updu": HI, "tx_mode": sis.TX_NON_ARQ}))

    def test_answers_held_for_a_slow_client_arrive_whole_and_in_order(self):
        c, side = self.slow_reader()
        self.slowest = 0.0
        self.assertEqual(self.srv.wfds(), [], "nothing held: not selected for writing")
        for i in range(20):  # 41 kB of answers: more than the socket takes, less than OUT_MAX
            c.sendall(sis.unidata_request(0, 0, i, {"tx_mode": 2}, 0, bytes([i]) * 2049))
            self.step()
        self.pump()
        self.assertGreater(len(side.out), 0, "held for the client")
        self.assertLessEqual(len(side.out), sis.OUT_MAX)
        self.assertEqual(self.srv.wfds(), [side.sock.fileno()])
        self.assertFalse(side.sock.getblocking())
        # A message the controller took is answered into the same line, behind them.
        self.assertTrue(self.srv.answer(side.cid, {"dest_sap": 0, "dest_addr": 99, "updu": HI, "tx_mode": sis.TX_NON_ARQ}))
        r, got = sis.FrameReader(), []
        end = time.monotonic() + 10
        while len(got) < 21 and time.monotonic() < end:
            self.step()
            try:
                c.settimeout(0.05)
                r.feed(c.recv(1500))
            except socket.timeout:
                pass
            while (body := r.next()) is not None:
                got.append(sis.decode(body))
        self.assertEqual([(p["type"], p["dest_addr"], p["data"]) for p in got[:20]],
                         [(23, i, bytes([i]) * 2048) for i in range(20)])
        self.assertEqual(got[20], {"type": sis.S_MANAGEMENT_MSG_INDICATION, "data": HI})
        self.assertEqual((r.skipped, len(side.out), self.srv.wfds()), (0, 0, []))
        self.assertLess(self.slowest, 0.25)
        self.assertEqual(len(self.srv.clients), 1, "a slow client under the cap is kept")

    def test_socket_mode_and_close_all(self):
        self.assertEqual(os.stat(self.path).st_mode & 0o777, 0o600)
        self.srv.close_all()
        self.assertFalse(os.path.exists(self.path))


if __name__ == "__main__":
    unittest.main(verbosity=1)
