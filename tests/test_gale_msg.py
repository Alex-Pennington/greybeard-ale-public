#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests for tools/gale_msg.py and the message core in gale-term (Messages, Send).

  python3 -I tests/test_gale_msg.py

A fake message core on a free loopback port answers status, list, send and the guided
compose calls (compose_templates, compose_form, compose_check, compose_send,
compose_advise, queue, log) in the shapes the core's docs/api.md gives (phoenix_nest_mars
src/appliance-core). Its templates, fields, checks and stations (A, B, FAKEB, FAKEA1,
FAKEB1) and every message text are made up.

RealCore runs two appliance-core processes joined by their loopback modem pair and
sends a message from A's Send screen to B, then composes one through the guided form,
when PNA_CORE_BIN names the appliance-core binary; without it, it is skipped.
"""
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(REPO, "tools"))

import gale_msg  # noqa: E402
import gale_term  # noqa: E402

# Every fixture here is a MARS station unless its test says otherwise (v1.9: no world setting
# and no local/net_plans is a first-boot amateur station, whose core traffic is refused).
os.environ["GALE_WORLD"] = "mars"


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def free_port_pair():
    """A port P with P and P+1 both free: --loopback-pair listens on both."""
    for _ in range(50):
        a, b = socket.socket(), socket.socket()
        try:
            a.bind(("127.0.0.1", 0))
            p = a.getsockname()[1]
            b.bind(("127.0.0.1", p + 1))
            return p
        except OSError:
            continue
        finally:
            a.close()
            b.close()
    raise RuntimeError("no free pair of loopback ports")


class FakeCore:
    """One JSON line in, one JSON line out, like appliance-core's API."""

    def __init__(self, silent=False):
        self.port = free_port()
        self.silent = silent
        self.requests = []
        self.messages = [
            {"id": "B-1", "direction": "in", "from": "B", "to": "A", "prec": "Z", "state": "received",
             "updated_at": 100, "body": "FAKE FLASH\nSECOND LINE"},
            {"id": "A-1", "direction": "out", "from": "A", "to": "B", "prec": "R", "state": "acked",
             "updated_at": 90, "body": "FAKE ROUTINE"},
            {"id": "A-2", "direction": "out", "from": "A", "to": "B", "prec": "R", "state": "failed",
             "updated_at": 80, "body": "FAKE FAILED \x1b[2J"},
        ]
        self.events = [{"seq": 1, "ts": 95, "id": "", "text": "fake station A starting"},
                       {"seq": 2, "ts": 96, "id": "A-2", "text": "fake send failed"}]
        self.queue = []
        self.srv = socket.socket()
        self.srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.srv.bind(("127.0.0.1", self.port))
        self.srv.listen(8)
        self.stop = False
        self.t = threading.Thread(target=self.loop, daemon=True)
        self.t.start()

    def loop(self):
        self.srv.settimeout(0.2)
        while not self.stop:
            try:
                c, _ = self.srv.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            with c:
                buf = b""
                while b"\n" not in buf:
                    chunk = c.recv(4096)
                    if not chunk:
                        break
                    buf += chunk
                if self.silent:
                    time.sleep(1.5)
                    continue
                req = json.loads(buf.split(b"\n")[0])
                self.requests.append(req)
                c.sendall(json.dumps(self.answer(req)).encode() + b"\n")

    def answer(self, req):
        cmd = req.get("cmd")
        if cmd == "status":
            return {"ok": True, "station": "A", "modem": "greybeard-ale 110a 600S via gale-tx", "modem_ready": True, "modem_busy": False,
                    "queued": 0, "sent": 0, "acked": 1, "failed": 1, "received": 1,
                    **getattr(self, "status_extra", {})}
        if cmd == "list":
            return {"ok": True, "messages": self.messages[:int(req.get("limit", 50))]}
        if cmd == "send":
            return {"ok": True, "id": "A-3"}
        if cmd == "compose_templates":
            return {"ok": True, "procedures": FAKE_PROCS, "templates": FAKE_TEMPLATES}
        if cmd == "compose_form":
            return fake_form(req.get("template"), req.get("procedure"))
        if cmd == "compose_check":
            return fake_check(req)
        if cmd == "compose_send":
            r = fake_check(req)
            if not r["ready"]:
                return {"ok": False, "error": "the message has errors to fix first", "ready": False,
                        "issues": r["issues"]}
            mid = f"A-{len(self.messages) + len(self.queue) + 1}"
            self.queue.append({"id": mid, "direction": "out", "from": "A", "to": r["to_station"], "prec": r["prec"],
                               "state": "queued", "updated_at": 120, "body": r["preview"]})
            self.events.append({"seq": len(self.events) + 1, "ts": 120, "id": mid,
                                "text": f"queued {r['prec']} for {r['to_station']}"})
            return {"ok": True, "id": mid, "procedure": r["procedure"], "message": r["preview"], "issues": r["issues"]}
        if cmd == "compose_advise":
            f = next((f for f in fake_form(req.get("template"), req.get("procedure")).get("fields", [])
                      if f["key"] == req.get("field")), None)
            text = (f"{f['label']}: {f['hint']} For example: {f['example']}." if f
                    else "Fake free text: plain words. To finish it: 1. Addressees is empty.")
            return {"ok": True, "source": "builtin", "text": text}
        if cmd == "queue":
            return {"ok": True, "messages": self.queue[:int(req.get("limit", 100))]}
        if cmd == "log":
            after = int(req.get("after", 0))
            ev = [e for e in self.events if e["seq"] > after][:int(req.get("limit", 100))]
            return {"ok": True, "events": ev, "last": ev[-1]["seq"] if ev else after}
        return {"ok": False, "error": "unknown cmd"}

    def close(self):
        self.stop = True
        self.srv.close()
        self.t.join(2)


# The fake core's compose data, in docs/api.md's shapes; every value is made up.
FAKE_PROCS = [
    {"id": "16L_P2P_FULL", "title": "Fake full form", "summary": "Fake: heading, FM and TO.", "available": True},
    {"id": "16L_P2P_ABBR", "title": "Fake short form", "summary": "Fake: heading only.", "available": True},
    {"id": "ACP127_CODRESS", "title": "Fake codress", "summary": "Fake.", "available": False,
     "why_not": "Fake: needs a cipher."},
]
FAKE_TEMPLATES = [
    {"id": "FREE_FORM", "title": "Fake free text", "summary": "Fake: plain words to another station.",
     "procedure": "16L_P2P_FULL", "prec": "R", "procedures": ["16L_P2P_FULL", "16L_P2P_ABBR", "ACP127_CODRESS"]},
    {"id": "MARSSTATUS", "title": "Fake status strip", "summary": "Fake: one strip.", "procedure": "16L_P2P_ABBR",
     "prec": "O", "procedures": ["16L_P2P_ABBR"]},
]


def fake_form(template, procedure=None):
    t = next((t for t in FAKE_TEMPLATES if t["id"] == template), None)
    if t is None:
        return {"ok": False, "error": f'There is no template called "{template}".'}
    proc = procedure or t["procedure"]
    if proc not in t["procedures"]:
        return {"ok": False, "error": "That template does not go in that procedure."}
    fields = [{"key": "prec", "label": "Precedence", "kind": "prec", "required": True, "default": t["prec"],
               "hint": "How urgent it is.", "example": t["prec"], "choices": ["R", "P", "O", "Z"]},
              {"key": "routing", "label": "Addressees (heading line)", "kind": "stations", "required": True,
               "default": "", "hint": "Who it goes to, space separated.", "example": "FAKEB"}]
    if proc == "16L_P2P_FULL":
        fields.append({"key": "channel", "label": "Channel letters", "kind": "text", "required": False,
                       "default": "", "hint": "Fake: three letters.", "example": "MMM"})
    fields += [{"key": "wrap", "label": "Break lines at 69 characters", "kind": "yn", "required": False,
                "default": "N", "hint": "N sends each line as written.", "example": "N"},
               {"key": "text", "label": "Text", "kind": "lines", "required": True, "default": "",
                "hint": "What you want to send.", "example": "FAKE TEXT"}]
    return {"ok": True, "template": t["id"], "title": t["title"], "summary": t["summary"], "procedure": proc,
            "fields": fields}


def fake_check(req):
    """A few of the core's checks, in its reply shape: empty required fields, a lower-case
    call, a long unbroken word with lines broken at 69, FLASH, unknown fields."""
    form = fake_form(req.get("template"), req.get("procedure"))
    if not form["ok"]:
        return {"ok": True, "ready": False, "procedure": "", "issues": [
            {"field": "", "level": "error", "text": form["error"], "fix": "Pick a template.", "example": ""}]}
    vals = {f["key"]: f["default"] for f in form["fields"]}
    keys = set(vals)
    issues = []
    for k, v in req.items():
        if k in ("cmd", "template", "procedure"):
            continue
        if k not in keys:
            issues.append({"field": "", "level": "error", "text": f'There is no field "{k}".',
                           "fix": "Leave it out.", "example": ""})
        vals[k] = v
    for f in form["fields"]:
        if f["required"] and not vals[f["key"]].strip():
            issues.append({"field": f["key"], "level": "error", "text": f"{f['label']} is empty.",
                           "fix": f["hint"], "example": f["example"]})
    if vals["routing"] and vals["routing"] != vals["routing"].upper():
        issues.append({"field": "routing", "level": "error", "text": "A call sign is in lower case.",
                       "fix": "Write call signs in capitals.", "example": vals["routing"].upper()})
    if vals["wrap"] == "Y" and any(len(w) > 69 for w in vals["text"].split()):
        issues.append({"field": "wrap", "level": "error", "text": "A word is over 69 characters.",
                       "fix": "Set Break lines at 69 characters to N, or put spaces in it.", "example": "N"})
    if vals["prec"] == "Z":
        issues.append({"field": "prec", "level": "warning", "text": "FLASH is the highest precedence.",
                       "fix": "Use FLASH only when it is.", "example": "R"})
    out = {"ok": True, "ready": not any(i["level"] == "error" for i in issues), "procedure": form["procedure"],
           "issues": issues}
    if out["ready"]:
        out.update({"preview": f"VZCZC\r\r\n{vals['prec']} {vals['routing']} DE A #0001\r\r\nBT\r\r\n"
                               f"{vals['text']}\r\r\nBT\r\r\nNNNN",
                    "to_station": vals["routing"].split()[0], "prec": vals["prec"]})
    return out


class ParseSend(unittest.TestCase):
    def test_default_routine(self):
        self.assertEqual(gale_msg.parse_send("b HELLO THERE")[:3], ("B", "R", "HELLO THERE"))

    def test_precedence(self):
        self.assertEqual(gale_msg.parse_send("B z URGENT TEXT")[:3], ("B", "Z", "URGENT TEXT"))

    def test_bad_station(self):
        self.assertIsNotNone(gale_msg.parse_send("B/C HELLO")[3])
        self.assertIsNotNone(gale_msg.parse_send("ABCDEFGHIJKLMNOPQ HELLO")[3])

    def test_no_text(self):
        self.assertIsNotNone(gale_msg.parse_send("B")[3])
        self.assertIsNotNone(gale_msg.parse_send("")[3])

    def test_too_long(self):
        self.assertIsNotNone(gale_msg.parse_send("B " + "X" * (gale_msg.MAX_BODY + 1))[3])


class Client(unittest.TestCase):
    def test_no_core(self):
        r = gale_msg.status(free_port())
        self.assertFalse(r["ok"])
        self.assertIn("not running", r["error"])

    def test_no_port(self):
        self.assertFalse(gale_msg.status(None)["ok"])

    def test_slow_core_times_out(self):
        fc = FakeCore(silent=True)
        try:
            t0 = time.monotonic()
            r = gale_msg.status(fc.port)
            self.assertFalse(r["ok"])
            self.assertLess(time.monotonic() - t0, gale_msg.TIMEOUT_S + 0.5)
        finally:
            fc.close()


class Panel(unittest.TestCase):
    """The core in gale-term: one more source of the concept Messages panel (queue counts
    in its header, messages marked "core"), and one more route on the Send screen."""

    def setUp(self):
        self.fc = FakeCore()
        self.tmp = tempfile.mkdtemp(prefix="gale_msg_")

    def tearDown(self):
        self.fc.close()
        shutil.rmtree(self.tmp)

    def args(self, *extra):
        return gale_term.parse_args(["--dir", self.tmp, "--once", "--core-port", str(self.fc.port), *extra])

    def screen(self, a, w=120, h=30, view=None):
        return gale_term.render(a, 200, w, h, view)

    def test_messages_from_the_core(self):
        a = self.args()
        c = self.screen(a)
        out = c.text()
        self.assertIn("+- MESSAGES 3  core q0 s0 a1 f1 in1", out)  # the queue counts in the header
        lines = out.splitlines()
        flash = next(l for l in lines if "core FLASH received: FAKE FLASH SECOND LINE" in l)  # one line on screen
        self.assertIn(" B ", flash)
        self.assertIn("to B", next(l for l in lines if "core ROUTINE acked: FAKE ROUTINE" in l))
        failed = next(n for n, l in enumerate(lines) if "core ROUTINE failed" in l)
        self.assertNotIn("\x1b", out)  # no control characters reach the screen
        # An incoming FLASH and a failed message stand out; a routine acked one does not.
        styles = {st for x, t, st in c.runs(failed) if "failed" in t}
        self.assertEqual(styles, {"calling"})
        y = next(n for n, l in enumerate(lines) if "FAKE FLASH" in l)
        self.assertIn("calling", {st for x, t, st in c.runs(y) if "FLASH" in t})
        y = next(n for n, l in enumerate(lines) if "FAKE ROUTINE" in l and "acked" in l)
        self.assertNotIn("calling", {st for x, t, st in c.runs(y)})

    def test_net_in_the_header(self):
        # 2026-11-24 01:00Z as Unix seconds; the names are made up.
        self.fc.status_extra = {"net": "", "next_net": {"name": "FAKE TUESDAY NET", "state": "upcoming",
                                                        "start": 1795482000, "end": 1795485600, "net": ""}}
        a = self.args()
        self.assertIn("core q0 s0 a1 f1 in1  next FAKE TUESDAY NET 01:00Z", self.screen(a).text())
        self.fc.status_extra["next_net"]["state"] = "due"
        self.assertIn("in1  due FAKE TUESDAY NET 01:00Z", self.screen(a).text())
        self.fc.status_extra = {"net": "NET-3", "next_net": None}
        self.assertIn("in1  net NET-3 open", self.screen(a).text())
        self.fc.status_extra = {"net": "", "next_net": None}
        self.assertNotIn("net", self.screen(a).text().split("core q0 s0 a1 f1 in1", 1)[1].splitlines()[0])

    def test_core_down(self):
        self.fc.close()
        a = self.args()
        out = self.screen(a).text()
        self.assertIn("+- MESSAGES core not running", out)
        self.assertIn("[ Send ] t  core not running", out)
        out = self.screen(a, view="send").text()
        self.assertIn("route    core  < c: file (gale-tx)", out)  # still the core route: c for the file one
        self.assertTrue(gale_term.key(a, None, ord("t")))
        self.assertTrue(gale_term.key(a, None, ord("c")))
        self.assertIn("route    file (gale-tx)  < c: core", self.screen(a, view="send").text())

    def test_no_core_without_core_port(self):
        a = gale_term.parse_args(["--dir", self.tmp, "--once"])
        out = self.screen(a).text()
        self.assertNotIn("core", out.split("+- MESSAGES", 1)[1].splitlines()[0])
        self.assertFalse(self.fc.requests)  # never asked
        out = self.screen(a, view="send").text()
        self.assertNotIn("route", out)
        self.assertTrue(gale_term.key(a, None, ord("t")))
        self.assertTrue(gale_term.key(a, None, ord("c")))
        self.assertEqual(a._send_route, "file")

    def test_send_through_the_core(self):
        a = self.args()
        self.assertEqual(a._send_route, "core")  # with --core-port, Send goes through the core
        self.assertIn("[ Send ] t  through the message core", self.screen(a).text())
        self.assertTrue(gale_term.key(a, None, ord("t")))
        self.assertTrue(gale_term.key(a, None, ord("c")))
        self.assertEqual(a._send_route, "file")
        self.assertTrue(gale_term.key(a, None, ord("c")))
        self.assertEqual(a._send_route, "core")
        self.assertTrue(gale_term.key(a, None, ord("2")))  # the list: 1 FLASH, 2 IMMEDIATE, 3 PRIORITY, 4 ROUTINE
        self.assertEqual(a._core_prec, "O")
        out = self.screen(a, view="send").text()
        self.assertIn("[2] IMMEDIATE <", out)
        gale_term.send_core(a, lambda: "b", lambda: "FAKE TEXT", lambda q: "y")
        self.assertEqual(self.fc.requests[-1], {"cmd": "send", "to": "B", "prec": "O", "body": "FAKE TEXT"})
        self.assertIn("core queued A-3 to B (IMMEDIATE)", a._send_msg)
        self.assertIn("to B", self.screen(a, view="send").text())

    def test_no_sends_nothing(self):
        a = self.args()
        asked = []
        for answer in ("n", "", " ", "yes"):  # anything but y is No, an empty answer included
            gale_term.send_core(a, lambda: "B", lambda: "FAKE TEXT", lambda q: asked.append(q) or answer)
            self.assertEqual(a._send_msg, "not queued (No): nothing was sent")
        gale_term.send_core(a, lambda: "B", lambda: "FAKE TEXT")  # no question asked: nothing sent either
        self.assertEqual(a._send_msg, "not queued (No): nothing was sent")
        self.assertEqual(asked[0], "queue ROUTINE to B on the core's outbox as WAV, not keyed? y/N: ")
        self.assertFalse([r for r in self.fc.requests if r.get("cmd") == "send"])

    def test_no_question_off_the_burst_route(self):
        a = self.args()
        self.fc.status_extra = {"modem": "fake-5066-node"}
        asked = []
        gale_term.send_core(a, lambda: "B", lambda: "FAKE TEXT", lambda q: asked.append(q) or "y")
        self.assertEqual(asked, [])
        self.assertTrue(a._send_msg.startswith("not sent: the core's route is not gale-tx WAV files"), a._send_msg)
        self.assertFalse([r for r in self.fc.requests if r.get("cmd") == "send"])

    def test_typo_never_sent(self):
        a = self.args()
        a._send_route = "core"
        for to, text in (("B/C", "FAKE"), ("B", "caf\u00e9"), ("B", "X" * 200)):
            gale_term.send_core(a, lambda: to, lambda: text)
            self.assertTrue(a._send_msg.startswith("not sent"), a._send_msg)
        gale_term.send_core(a, lambda: "", lambda: "FAKE")  # cancelled at the prompt
        self.assertFalse([r for r in self.fc.requests if r.get("cmd") == "send"])

    def test_layout_fits(self):
        a = self.args()
        for w, h in ((80, 25), (240, 67), (40, 10)):
            for v in ("main", "send"):
                lines = self.screen(a, w, h, v).text().splitlines()
                self.assertEqual(len(lines), h)
                self.assertTrue(all(len(l) <= w for l in lines))


class ComposeClient(unittest.TestCase):
    """One client call per core call, each request in docs/api.md's shape."""

    def setUp(self):
        self.fc = FakeCore()

    def tearDown(self):
        self.fc.close()

    def last(self):
        return self.fc.requests[-1]

    def test_compose_templates(self):
        r = gale_msg.compose_templates(self.fc.port)
        self.assertEqual(self.last(), {"cmd": "compose_templates"})
        self.assertEqual([t["id"] for t in r["templates"]], ["FREE_FORM", "MARSSTATUS"])
        self.assertFalse(r["procedures"][2]["available"])

    def test_compose_form(self):
        r = gale_msg.compose_form(self.fc.port, "FREE_FORM")
        self.assertEqual(self.last(), {"cmd": "compose_form", "template": "FREE_FORM"})  # no procedure: the usual one
        self.assertEqual(r["procedure"], "16L_P2P_FULL")
        self.assertEqual(r["fields"][0]["choices"], ["R", "P", "O", "Z"])
        gale_msg.compose_form(self.fc.port, "FREE_FORM", "16L_P2P_ABBR")
        self.assertEqual(self.last(), {"cmd": "compose_form", "template": "FREE_FORM", "procedure": "16L_P2P_ABBR"})
        self.assertFalse(gale_msg.compose_form(self.fc.port, "NOPE")["ok"])

    def test_compose_check_is_flat(self):
        r = gale_msg.compose_check(self.fc.port, "FREE_FORM", {"routing": "FAKEB", "text": "L1\nL2", "wrap": "N",
                                                               "template": "X", "cmd": "X"})
        # Every field is a key of the one request; a value cannot stand in for cmd or template.
        self.assertEqual(self.last(), {"cmd": "compose_check", "template": "FREE_FORM", "routing": "FAKEB",
                                       "text": "L1\nL2", "wrap": "N"})
        self.assertTrue(r["ready"])
        self.assertIn("FAKEB", r["preview"])
        r = gale_msg.compose_check(self.fc.port, "FREE_FORM", {}, "16L_P2P_ABBR")
        self.assertEqual(self.last()["procedure"], "16L_P2P_ABBR")
        self.assertEqual({i["field"] for i in r["issues"] if i["level"] == "error"}, {"routing", "text"})

    def test_compose_send(self):
        r = gale_msg.compose_send(self.fc.port, "FREE_FORM", {"routing": ""})
        self.assertFalse(r["ok"])
        self.assertTrue(r["issues"])
        r = gale_msg.compose_send(self.fc.port, "FREE_FORM", {"routing": "FAKEB", "text": "FAKE"})
        self.assertEqual(self.last()["cmd"], "compose_send")
        self.assertTrue(r["ok"])
        self.assertTrue(r["id"].startswith("A-"))

    def test_compose_advise(self):
        r = gale_msg.compose_advise(self.fc.port, "FREE_FORM", {"routing": "x"}, "routing")
        self.assertEqual(self.last(), {"cmd": "compose_advise", "template": "FREE_FORM", "routing": "x",
                                       "kind": "explain", "field": "routing"})
        self.assertEqual(r["source"], "builtin")
        self.assertIn("For example: FAKEB", r["text"])
        gale_msg.compose_advise(self.fc.port, "FREE_FORM", {}, kind="suggest", question="fake?")
        self.assertEqual(self.last(), {"cmd": "compose_advise", "template": "FREE_FORM", "kind": "suggest",
                                       "question": "fake?"})  # no field: the whole message
        self.assertGreater(gale_msg.ADVISE_TIMEOUT_S, 10)  # the core gives an advisor 10 s

    def test_queue_and_log(self):
        self.assertEqual(gale_msg.queue(self.fc.port)["messages"], [])
        self.assertEqual(self.last(), {"cmd": "queue", "limit": 100})
        r = gale_msg.log(self.fc.port)
        self.assertEqual(self.last(), {"cmd": "log", "after": 0, "limit": 100})
        self.assertEqual((len(r["events"]), r["last"]), (2, 2))
        r = gale_msg.log(self.fc.port, r["last"])
        self.assertEqual((r["events"], r["last"]), ([], 2))

    def test_no_core(self):
        for r in (gale_msg.compose_templates(None), gale_msg.compose_check(free_port(), "FREE_FORM", {}),
                  gale_msg.log(free_port())):
            self.assertFalse(r["ok"])
            self.assertTrue(r["error"])


class Compose(unittest.TestCase):
    """The guided compose flow on the Send screen's core route."""

    def setUp(self):
        self.fc = FakeCore()
        self.tmp = tempfile.mkdtemp(prefix="gale_msg_")
        self.a = gale_term.parse_args(["--dir", self.tmp, "--once", "--core-port", str(self.fc.port)])
        for ch in "tn":  # Send (the core route, first with --core-port), a new message
            self.assertTrue(gale_term.key(self.a, None, ord(ch)))

    def tearDown(self):
        self.fc.close()
        shutil.rmtree(self.tmp)

    def k(self, ch, *answers):
        it = iter(answers)
        code = ord(ch) if isinstance(ch, str) else ch
        return gale_term.compose_key(self.a, code, lambda text, n: next(it, ""))

    def screen(self, w=80, h=25):
        return gale_term.render(self.a, 200, w, h, "send")

    def cmds(self, cmd):
        return [r for r in self.fc.requests if r.get("cmd") == cmd]

    def field(self, key):
        self.a._cmp["fsel"] = [f["key"] for f in gale_term.compose_fields(self.a)].index(key)

    @staticmethod
    def flat(text):
        """The screen's words in one line: wrapped lines and box sides joined."""
        return " ".join(" ".join(l.strip(" |") for l in text.splitlines()).split())

    def open_form(self):
        self.k(10)
        self.assertEqual(self.a._cmp["stage"], "form")

    def test_picker(self):
        out = self.screen().text()
        self.assertIn("New message: pick a template (2)", out)
        self.assertIn("> Fake free text  FREE_FORM", out)
        self.assertIn("usual procedure 16L_P2P_FULL, precedence ROUTINE", self.flat(out))
        self.k("j")
        self.assertIn("> Fake status strip  MARSSTATUS", self.screen().text())
        self.k("k")
        self.k(27)  # Esc: back to the Send screen; n opens it again without asking twice
        self.assertIsNone(self.a._cmp["stage"])
        gale_term.key(self.a, None, ord("n"))
        self.assertEqual(len(self.cmds("compose_templates")), 1)
        self.open_form()
        self.assertEqual(self.cmds("compose_form")[-1], {"cmd": "compose_form", "template": "FREE_FORM"})

    def test_form(self):
        self.open_form()
        c = self.screen()
        lines = c.text().splitlines()
        self.assertIn("Fake free text  16L_P2P_FULL  2 error(s) to fix  break lines at 69: N", lines[1])
        prec = next(n for n, l in enumerate(lines) if "Precedence*" in l)
        self.assertIn("[R] P O Z  How urgent it is.", lines[prec])  # default filled, choices listed, hint
        self.assertEqual(self.a._cmp["vals"]["wrap"], "N")
        chan = next(n for n, l in enumerate(lines) if "Channel letters" in l)
        self.assertIn("e.g. MMM", lines[chan])
        self.assertEqual({st for x, t, st in c.runs(chan) if "e.g. MMM" in t}, {"dim"})  # the example is dim
        # compose_check sent every field, defaults included.
        self.assertEqual(self.cmds("compose_check")[-1], {"cmd": "compose_check", "template": "FREE_FORM",
                                                          "prec": "R", "routing": "", "channel": "", "wrap": "N",
                                                          "text": ""})

    def test_issue_beside_the_field(self):
        self.open_form()
        c = self.screen()
        lines = c.text().splitlines()
        y = next(n for n, l in enumerate(lines) if "Addressees (heading line)*" in l)
        self.assertIn("ERROR: Addressees (heading line) is empty.  Right: FAKEB  Fix:", lines[y + 1])
        self.assertIn("goes to, space separated.", lines[y + 2])  # wrapped under it, not cut
        self.assertIn("error", {st for x, t, st in c.runs(y + 1) if "ERROR" in t})
        self.field("routing")  # the current field's issues say which key takes the value
        self.assertIn("Right: FAKEB (f takes it)", self.screen().text())

    def test_check_after_each_change(self):
        self.open_form()
        n = len(self.cmds("compose_check"))
        self.field("routing")
        self.k(10, "fakeb")
        self.assertEqual(self.cmds("compose_check")[-1]["routing"], "fakeb")
        self.k(10, "")  # nothing typed: the value stays and nothing is asked
        self.assertEqual(self.a._cmp["vals"]["routing"], "fakeb")
        self.field("channel")
        self.k(10, "MMM")
        self.k("x")
        self.assertEqual(self.a._cmp["vals"]["channel"], "")
        self.assertEqual(len(self.cmds("compose_check")), n + 3)

    def test_choice_picked_from_a_list(self):
        self.open_form()
        self.field("prec")
        self.k(10, "TYPED")  # a choice field opens the list; nothing is typed
        self.assertIsNotNone(self.a._cmp["pick"])
        out = self.screen().text()
        self.assertIn("PICK ONE", out)
        self.assertIn("> R", out)
        self.k("j")
        self.k("j")
        self.k(10)
        self.assertEqual(self.a._cmp["vals"]["prec"], "O")
        self.assertIsNone(self.a._cmp["pick"])
        self.field("wrap")  # yn: N or Y from the list too
        self.k(10)
        self.assertEqual(self.a._cmp["pick"]["choices"], ["N", "Y"])
        self.k(27)
        self.assertEqual(self.a._cmp["vals"]["wrap"], "N")

    def test_accept_the_suggested_value(self):
        self.open_form()
        self.field("routing")
        self.k(10, "fakeb")
        out = self.screen().text()
        self.assertIn("A call sign is in lower case.", out)
        self.k("f")
        self.assertEqual(self.a._cmp["vals"]["routing"], "FAKEB")
        self.assertNotIn("lower case", self.screen().text())
        self.k("f")  # nothing left to take on this field
        self.assertIn("no suggested value", self.a._send_msg)

    def test_advise(self):
        self.open_form()
        self.field("routing")
        self.k("a")
        r = self.cmds("compose_advise")[-1]
        self.assertEqual((r["field"], r["kind"], r["template"]), ("routing", "explain", "FREE_FORM"))
        out = self.screen().text()
        self.assertIn("ADVICE: ADDRESSEES (HEADING LINE) (BUILTIN)", out)
        self.assertIn("For example: FAKEB.", self.flat(out))
        self.k(" ")  # any key closes it
        self.assertIsNone(self.a._cmp["box"])
        self.k("A")  # the whole message
        self.assertNotIn("field", self.cmds("compose_advise")[-1])

    def test_line_break_toggle(self):
        self.open_form()
        self.field("routing")
        self.k(10, "FAKEB")
        self.field("text")
        self.k(10, "FAKE" + "X" * 70)
        self.assertTrue(gale_term.compose_ready(self.a))
        self.k("w")
        self.assertEqual(self.cmds("compose_check")[-1]["wrap"], "Y")
        out = self.screen().text()
        self.assertIn("break lines at 69: Y", out)
        self.assertIn("A word is over 69 characters.", out)
        self.assertFalse(gale_term.compose_ready(self.a))
        self.k("w")
        self.assertEqual(self.a._cmp["vals"]["wrap"], "N")
        self.assertTrue(gale_term.compose_ready(self.a))

    def test_send_refused_while_errors_stand(self):
        self.open_form()
        self.k("s")
        self.assertEqual(self.cmds("compose_send"), [])  # never asked
        self.assertEqual(self.a._send_msg, "not sent: 2 error(s) to fix first")
        self.assertIn("not sent: 2 error(s) to fix first", self.screen().text())
        self.k("r")
        self.assertIsNone(self.a._cmp["box"])  # no preview either
        # The core's own refusal: its issues come back beside their fields.
        self.a._cmp["check"] = {"ok": True, "ready": True, "issues": []}
        self.k("s")
        self.k("y")  # the member's own y, on the gale-tx route
        self.assertEqual(len(self.cmds("compose_send")), 1)
        self.assertEqual(self.a._send_msg, "core refused: the message has errors to fix first")
        self.assertIn("ERROR: Text is empty.", self.screen().text())

    def test_no_sends_nothing(self):
        self.open_form()
        self.field("routing")
        self.k(10, "FAKEB")
        self.field("text")
        self.k(10, "FAKE LINE ONE", "")
        self.assertTrue(gale_term.compose_ready(self.a))
        for k in ("n", 27, 10, "s", "G"):  # every key but y is No, s and G included
            self.k("s")
            self.assertIsNotNone(self.a._cmp["confirm"])
            if k == "G":
                self.assertTrue(gale_term.key(self.a, None, ord("G")))
            else:
                self.k(k)
            self.assertIsNone(self.a._cmp["confirm"])
            self.assertEqual(self.a._send_msg, "not queued (No): nothing was sent")
        self.assertEqual(self.cmds("compose_send"), [])
        self.assertEqual(self.a._cmp["stage"], "form")  # the draft is still there

    def test_send_refused_off_the_burst_route(self):
        self.open_form()
        self.field("routing")
        self.k(10, "FAKEB")
        self.field("text")
        self.k(10, "FAKE LINE ONE", "")
        self.fc.status_extra = {"modem": "fake-5066-node"}
        self.k("s")
        self.assertIsNone(self.a._cmp["confirm"])  # no question offered
        self.assertTrue(self.a._send_msg.startswith("not sent: the core's route is not gale-tx"), self.a._send_msg)
        self.fc.status_extra = {}
        self.k("s")
        self.fc.status_extra = {"modem": "loopback"}  # the route changed after the question
        self.k("y")
        self.assertEqual(self.a._send_msg, "not queued: the core's route changed since the question")
        self.assertEqual(self.cmds("compose_send"), [])

    def test_send(self):
        self.open_form()
        self.field("routing")
        self.k(10, "FAKEB")
        self.field("text")
        self.k(10, "FAKE LINE ONE", "FAKE LINE TWO", "")  # several lines, one at a time
        self.assertEqual(self.a._cmp["vals"]["text"], "FAKE LINE ONE\nFAKE LINE TWO")
        out = self.screen().text()
        self.assertIn("FAKE LINE ONE  (+1 lines)", out)
        self.assertIn("ready to send", out)
        self.assertIn("Clean: r reads the whole message, s sends it.", out)
        self.k("r")
        out = self.screen().text()
        self.assertIn("PREVIEW TO FAKEB (ROUTINE)", out)
        self.assertIn("R FAKEB DE A #0001", out)
        self.assertNotIn("\r", out)
        self.k(27)
        self.k("s")
        self.assertIn("Queue it?", self.screen().text())
        self.k("y")
        self.assertEqual(self.cmds("compose_send")[-1]["text"], "FAKE LINE ONE\nFAKE LINE TWO")
        self.assertEqual(self.a._send_msg, "core queued A-4 (16L_P2P_FULL)")
        out = self.screen().text()
        self.assertIn("QUEUED A-4: THE CORE SENDS IT BY PRECEDENCE", out)
        self.assertIn("FAKE LINE TWO", out)
        self.k(" ")  # closing the reply closes compose: back on the Send screen
        self.assertIsNone(self.a._cmp["stage"])
        out = self.screen(80, 40).text()
        self.assertIn("last     core queued A-4 (16L_P2P_FULL)", out)
        self.assertIn("Waiting to go, in sending order (1)", out)

    def test_procedure(self):
        self.open_form()
        self.field("routing")
        self.k(10, "FAKEB")
        self.k("p")
        self.assertEqual(self.cmds("compose_form")[-1]["procedure"], "16L_P2P_ABBR")
        self.assertEqual(self.a._cmp["vals"]["routing"], "FAKEB")  # what was typed is kept
        self.assertNotIn("channel", self.a._cmp["vals"])
        self.k("p")  # codress is not available: back to the first
        self.assertEqual(self.cmds("compose_form")[-1]["procedure"], "16L_P2P_FULL")

    def test_log_and_queue_feed_messages_incrementally(self):
        a = self.a
        self.screen()
        self.screen()
        logs = self.cmds("log")
        self.assertEqual([r["after"] for r in logs], [0, 2])  # since the last seen seq
        self.assertEqual(len(self.cmds("list")), 1)  # idle: not listed again
        self.assertEqual(len(self.cmds("queue")), 1)
        self.assertEqual(len(a._core["log"]), 2)
        self.open_form()
        self.field("routing")
        self.k(10, "FAKEB")
        self.field("text")
        self.k(10, "FAKE QUEUED")
        self.k("s")
        self.k("y")
        self.k(" ")
        self.fc.messages.insert(0, dict(self.fc.queue[0]))
        a._view = "main"
        out = gale_term.render(a, 200, 120, 30).text()
        self.assertEqual(self.cmds("log")[-1]["after"], 2)
        self.assertEqual(len(a._core["log"]), 3)  # one new line, not the whole log again
        self.assertEqual(len(self.cmds("list")), 2)  # the log moved: listed again
        self.assertIn("core log 00:02Z A-4 queued R for FAKEB", out)
        self.assertIn("core ROUTINE queued #1:", out)  # its place in the sending order
        gale_term.render(a, 200, 120, 30)
        self.assertEqual(self.cmds("log")[-1]["after"], 3)

    def test_core_restart_reads_the_log_again(self):
        self.screen()
        self.a._core["down"] = True  # as after a poll the core did not answer
        self.screen()
        self.assertEqual(self.cmds("log")[-1]["after"], 0)

    def test_layout_fits(self):
        self.open_form()
        states = [lambda: None, lambda: self.k("a"), lambda: (self.k(" "), self.field("prec"), self.k(10))]
        for setup in states:
            setup()
            for w, h in ((80, 25), (240, 67), (40, 10)):
                lines = self.screen(w, h).text().splitlines()
                self.assertEqual(len(lines), h)
                self.assertTrue(all(len(l) <= w for l in lines), (w, h))
        self.k(27)
        self.k(27)
        for w, h in ((80, 25), (240, 67), (40, 10)):
            lines = self.screen(w, h).text().splitlines()
            self.assertEqual(len(lines), h)
            self.assertTrue(all(len(l) <= w for l in lines))

    def test_key_line_fits_80(self):
        self.open_form()
        keys = "\n".join(gale_term.render(self.a, 200, 80, 25, "send").text().splitlines()[-3:])  # wrapped rows
        for part in ("Enter edit", "f fix", "a advise", "w wrap", "r read", "s send", "F5 send", "Esc back",
                     "p procedure", "A advise all", "v paste", "q main"):
            self.assertIn(part, keys)
        wide = gale_term.render(self.a, 200, 240, 67, "send").text().splitlines()[-1]
        self.assertIn("p procedure", wide)

    def test_off_without_core_port(self):
        a = gale_term.parse_args(["--dir", self.tmp, "--once"])
        n = len(self.fc.requests)
        for ch in "tcn":
            gale_term.key(a, None, ord(ch))
        self.assertIsNone(a._cmp["stage"])
        self.assertEqual(len(self.fc.requests), n)


@unittest.skipUnless(os.environ.get("PNA_CORE_BIN"), "PNA_CORE_BIN not set")
class RealCore(unittest.TestCase):
    def test_a_to_b_through_the_send_screen(self):
        tmp = tempfile.mkdtemp(prefix="gale_msg_core_")
        port = free_port_pair()
        err = open(os.path.join(tmp, "core.stderr"), "w+")
        p = subprocess.Popen([os.environ["PNA_CORE_BIN"], "--loopback-pair", "A,B", "--db-dir", tmp,
                              "--api-port", str(port)], stdout=subprocess.DEVNULL, stderr=err)
        try:
            for _ in range(200):  # up to 20 s: a loaded box starts the pair slowly
                if gale_msg.status(port).get("ok") and gale_msg.status(port + 1).get("ok"):
                    break
                time.sleep(0.1)
            else:
                err.seek(0)
                self.fail(f"appliance-core did not answer status on both ports within 20 s "
                          f"(exit {p.poll()}): {err.read()[-400:]}")
            a = gale_term.parse_args(["--dir", tmp, "--once", "--core-port", str(port)])
            a._send_route, a._core_prec = "core", "P"
            gale_term.send_core(a, lambda: "B", lambda: "FAKE OUT AND BACK", lambda q: "y")
            self.assertIn("core queued", a._send_msg)
            done = False
            for _ in range(100):
                ms = gale_msg.listing(port, 1).get("messages") or []
                if ms and ms[0]["state"] == "acked":
                    done = True
                    break
                time.sleep(0.1)
            self.assertTrue(done)
            b = gale_term.parse_args(["--dir", tmp, "--once", "--core-port", str(port + 1)])
            text = gale_term.render(b, time.time(), 160, 30).text()
            self.assertIn("core PRIORITY", text)
            self.assertIn("FAKE OUT AND BACK", text)
        finally:
            p.terminate()
            p.wait(5)
            shutil.rmtree(tmp)

    def test_compose_round_trip(self):
        """A free-text message composed on FAKEA1's form (typed values, then the core's
        own right values for whatever it still calls an error), sent, acked by FAKEB1."""
        tmp = tempfile.mkdtemp(prefix="gale_msg_core_")
        port = free_port_pair()
        err = open(os.path.join(tmp, "core.stderr"), "w+")
        p = subprocess.Popen([os.environ["PNA_CORE_BIN"], "--loopback-pair", "FAKEA1,FAKEB1", "--db-dir", tmp,
                              "--api-port", str(port)], stdout=subprocess.DEVNULL, stderr=err)
        try:
            for _ in range(200):  # up to 20 s: a loaded box starts the pair slowly
                if gale_msg.status(port).get("ok") and gale_msg.status(port + 1).get("ok"):
                    break
                time.sleep(0.1)
            else:
                err.seek(0)
                self.fail(f"appliance-core did not answer status on both ports within 20 s "
                          f"(exit {p.poll()}): {err.read()[-400:]}")
            a = gale_term.parse_args(["--dir", tmp, "--once", "--core-port", str(port)])
            gale_term.render(a, time.time(), 80, 25)
            after = a._core["after"]
            self.assertGreater(after, 0)  # the start-up line was read
            for ch in "tn":  # Send opens on the core route with --core-port
                gale_term.key(a, None, ord(ch))
            ids = [t["id"] for t in a._cmp["templates"]]
            self.assertEqual(len(ids), 19)
            a._cmp["sel"] = ids.index("FREE_FORM")
            ask = lambda answers: (lambda text, n, it=iter(answers): next(it, ""))  # noqa: E731
            gale_term.compose_key(a, 10, ask([]))
            self.assertEqual(a._cmp["stage"], "form")
            self.assertFalse(gale_term.compose_ready(a))
            keys = [f["key"] for f in gale_term.compose_fields(a)]
            self.assertIn("wrap", keys)
            self.assertEqual(a._cmp["vals"]["wrap"], "N")  # off by default
            typed = {"routing": ["fakeb1"], "to_station": ["FAKEB1"], "to": ["FAKEB1/FAKE STATION TWO", ""],
                     "text": ["FAKE COMPOSE ROUND TRIP", ""]}
            for k, answers in typed.items():
                a._cmp["fsel"] = keys.index(k)
                gale_term.compose_key(a, 10, ask(answers))
            self.assertIn("routing", {i["field"] for i in gale_term.compose_errors(a)})  # lower case
            a._cmp["fsel"] = keys.index("routing")
            gale_term.compose_key(a, ord("a"), ask([]))
            self.assertTrue(a._cmp["box"]["title"].startswith("Advice: "))
            self.assertIn("(builtin)", a._cmp["box"]["title"])
            gale_term.compose_key(a, ord(" "), ask([]))
            for _ in range(len(keys)):  # whatever errors stand: the core's right value, as an operator would
                errs = gale_term.compose_errors(a)
                if not errs:
                    break
                a._cmp["fsel"] = keys.index(errs[0]["field"])
                gale_term.compose_key(a, ord("f"), ask([]))
            self.assertTrue(gale_term.compose_ready(a), gale_term.compose_issues(a))
            self.assertEqual(a._cmp["vals"]["routing"], "FAKEB1")  # the core's right value, taken with f
            a._cmp["fsel"] = keys.index("text")  # a word too long to break, with lines broken at 69
            gale_term.compose_key(a, 10, ask(["FAKE " + "X" * 75, ""]))
            gale_term.compose_key(a, ord("w"), ask([]))
            self.assertIn("wrap", {i["field"] for i in gale_term.compose_errors(a)})
            gale_term.compose_key(a, ord("w"), ask([]))
            self.assertNotIn("wrap", {i["field"] for i in gale_term.compose_errors(a)})
            gale_term.compose_key(a, 10, ask(["FAKE COMPOSE ROUND TRIP", ""]))
            self.assertTrue(gale_term.compose_ready(a), gale_term.compose_issues(a))
            gale_term.compose_key(a, ord("r"), ask([]))
            self.assertIn("FAKE COMPOSE ROUND TRIP", "\n".join(a._cmp["box"]["lines"]))
            gale_term.compose_key(a, 27, ask([]))
            gale_term.compose_key(a, ord("s"), ask([]))
            gale_term.compose_key(a, ord("y"), ask([]))  # the member's own y, on the loopback route
            self.assertIn("core queued FAKEA1-", a._send_msg)
            mid = a._send_msg.split()[2]
            gale_term.compose_key(a, ord(" "), ask([]))
            self.assertIsNone(a._cmp["stage"])
            done = False
            for _ in range(100):
                m = (gale_msg.request(port, {"cmd": "get", "id": mid}).get("messages") or [{}])[0]
                if m.get("state") == "acked":
                    done = True
                    break
                time.sleep(0.1)
            self.assertTrue(done)
            a._view = "main"
            text = gale_term.render(a, time.time(), 160, 30).text()
            self.assertGreater(a._core["after"], after)  # only the new log lines were read
            self.assertIn("core log", text)
            b = gale_term.parse_args(["--dir", tmp, "--once", "--core-port", str(port + 1)])
            text = gale_term.render(b, time.time(), 160, 30).text()
            self.assertIn("FAKE COMPOSE ROUND TRIP", text)
        finally:
            p.terminate()
            p.wait(5)
            shutil.rmtree(tmp)


class SendService(unittest.TestCase):
    """#18 section 2: no station transmit world. The resolver is gone; a send carries its own
    service, or the core takes its destination's from the book. The core routes."""

    def test_the_world_resolver_is_retired(self):
        for name in ("station_world", "transmit_world", "cross_world", "item_world", "core_world", "send_checked"):
            self.assertFalse(hasattr(gale_msg, name), name)

    def test_cli_send_carries_the_service_it_is_given(self):
        fc = FakeCore()
        self.addCleanup(fc.close)
        cli = [sys.executable, "-I", os.path.join(REPO, "tools", "gale_msg.py"), "--core-port", str(fc.port), "send"]
        r = subprocess.run(cli + ["--service", "test-svc", "B", "R", "FAKE"], capture_output=True, text=True,
                           timeout=30)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        r = subprocess.run(cli + ["B", "R", "FAKE"], capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        sends = [q for q in fc.requests if q.get("cmd") == "send"]
        self.assertEqual([q.get("service") for q in sends], ["test-svc", None])
        r = subprocess.run(cli + ["--local-dir", "x", "B", "R", "FAKE"], capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 2)  # the world's local directory is retired


class Addresses(unittest.TestCase):
    """The core's address rules, from one place (gale_msg.is_station, is_ri). Made-up values."""

    def test_station_edges(self):
        ok = ("A", "1", "1234", "K9-TEST", "-K9", "K9-", "ABCDEFGHIJKLMNOP", "A" * 16, "1" * 16, "-" * 16)
        bad = ("", "A" * 17, "ABCDEFGHIJKLMNOPQ", "k9test", "K9 TEST", "K9@", "K9/A", "K9_A", " K9", "K9\n", None, 9)
        for s in ok:
            self.assertTrue(gale_msg.is_station(s), s)
        for s in bad:
            self.assertFalse(gale_msg.is_station(s), s)

    def test_ri_edges(self):
        ok = ("RAM", "R12", "1A2", "RAAM-COL", "R" * 12, "R" + "1" * 11, "1" * 11 + "R", "A-B")
        bad = ("RA", "R" * 13, "R" + "1" * 12, "123", "1" * 12, "-RAM", "RAM-", "-R-", "ram", "RA M", "RA@M",
               "", None)
        for s in ok:
            self.assertTrue(gale_msg.is_ri(s), s)
        for s in bad:
            self.assertFalse(gale_msg.is_ri(s), s)

    def test_parse_send_uses_the_station_rule(self):
        self.assertEqual(gale_msg.parse_send("ABCDEFGHIJKLMNOP FAKE")[:3], ("ABCDEFGHIJKLMNOP", "R", "FAKE"))
        self.assertEqual(gale_msg.parse_send("K9-FAKE FAKE")[0], "K9-FAKE")
        self.assertEqual(gale_msg.parse_send("1234 FAKE")[0], "1234")
        self.assertEqual(gale_msg.parse_send("ABCDEFGHIJKLMNOPQ FAKE")[3], "station: letters, digits and -, at most 16")


if __name__ == "__main__":
    unittest.main()
