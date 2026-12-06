#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""The kiosk screen through its relay: gale-kiosk-walk-relay, gale-kiosk-launch's walk mode, and
tools/agent_walk.py's kiosk attach (T3's home step and the preflight's kiosk check).

  python3 -I tests/test_kiosk_walk.py

The relay runs here against a fake browser that speaks the DevTools pipe on fds 3 and 4 and logs
what reached it. No chromium, no cage, no host, no real value.
"""
import getpass
import json
import os
import pwd
import signal
import socket
import subprocess
import sys
import tempfile
import textwrap
import threading
import time
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
KIOSK = os.path.join(ROOT, "apps", "gale-web", "kiosk")
RELAY = os.path.join(KIOSK, "gale-kiosk-walk-relay")
LAUNCH = os.path.join(KIOSK, "gale-kiosk-launch")
sys.path.insert(0, os.path.join(ROOT, "tools"))

import agent_walk as aw  # noqa: E402

# A browser on the pipe: answers each call, and logs the method, session and params of each.
FAKE_BROWSER = textwrap.dedent('''
    import json, os, sys
    log = open(sys.argv[1], "a")
    buf = b""
    while True:
        c = os.read(3, 65536)
        if not c:
            break
        buf += c
        while b"\\0" in buf:
            raw, buf = buf.split(b"\\0", 1)
            m = json.loads(raw)
            log.write(json.dumps({"method": m["method"], "session": m.get("sessionId"), "params": m.get("params")}) + "\\n")
            log.flush()
            res = {}
            if m["method"] == "Target.getTargets":
                res = {"targetInfos": [{"targetId": "T1", "type": "page", "url": "http://127.0.0.1:4101/"}]}
            elif m["method"] == "Target.attachToTarget":
                res = {"sessionId": "S1"}
            os.write(4, json.dumps({"id": m["id"], "result": res}).encode() + b"\\0")
''')


def tmpdir():
    return tempfile.mkdtemp(dir=os.environ.get("TMPDIR") or None)


class Client:
    def __init__(self, path):
        self.s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.s.settimeout(5)
        self.s.connect(path)
        self.buf = b""
        self.n = 0

    def call(self, method, params=None, session=None):
        self.n += 1
        m = {"id": self.n, "method": method, "params": params or {}}
        if session:
            m["sessionId"] = session
        try:
            self.s.sendall(json.dumps(m).encode() + b"\0")
            while True:
                while b"\0" in self.buf:
                    raw, self.buf = self.buf.split(b"\0", 1)
                    d = json.loads(raw)
                    if d.get("id") == self.n:
                        return d
                c = self.s.recv(65536)
                if not c:
                    return {"eof": True}
                self.buf += c
        except (ConnectionResetError, BrokenPipeError):
            return {"eof": True}   # the relay closed it: refused

    def close(self):
        self.s.close()


class Relay(unittest.TestCase):
    def setUp(self):
        self.dir = tmpdir()
        self.sock = os.path.join(self.dir, "w.sock")
        self.log = os.path.join(self.dir, "browser.log")
        fake = os.path.join(self.dir, "fake_browser.py")
        with open(fake, "w") as f:
            f.write(FAKE_BROWSER)
        self.fake = fake

    def start(self, user=None, browser=None, env=None):
        p = subprocess.Popen([sys.executable, "-I", RELAY, "--socket", self.sock, "--allow-user", user or getpass.getuser(),
                              "--", sys.executable, "-I", browser or self.fake, self.log],
                             stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, env=dict(os.environ, **(env or {})))
        end = time.time() + 10
        while not os.path.exists(self.sock) and time.time() < end:
            time.sleep(0.05)
        self.addCleanup(self.stop, p)
        return p

    def stop(self, p):
        if p.poll() is None:
            p.send_signal(signal.SIGTERM)
            try:
                p.wait(5)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait(5)
        p.stderr.close()
        import shutil
        shutil.rmtree(self.dir, ignore_errors=True)

    def seen(self):
        time.sleep(0.3)
        with open(self.log) as f:
            return [json.loads(x) for x in f]

    def test_the_socket_is_0660_and_a_walk_drives_the_page(self):
        self.start()
        self.assertEqual(os.stat(self.sock).st_mode & 0o777, 0o660)
        c = Client(self.sock)
        t = c.call("Target.getTargets")
        self.assertEqual(t["result"]["targetInfos"][0]["targetId"], "T1")
        s = c.call("Target.attachToTarget", {"targetId": "T1", "flatten": True})["result"]["sessionId"]
        self.assertIn("result", c.call("Runtime.evaluate", {"expression": "1"}, s))
        c.close()

    def test_a_method_a_walk_does_not_need_never_reaches_the_browser(self):
        self.start()
        c = Client(self.sock)
        for m in ("Browser.close", "Target.createTarget", "Emulation.setDeviceMetricsOverride",
                  "Page.addScriptToEvaluateOnNewDocument"):
            with self.subTest(method=m):
                r = c.call(m)
                self.assertIn("not allowed", r["error"]["message"])
        c.close()
        self.assertFalse([x for x in self.seen() if x["method"] not in ("Target.detachFromTarget",)])

    def test_a_screen_capture_reaches_the_browser(self):
        self.start()
        c = Client(self.sock)
        s = c.call("Target.attachToTarget", {"targetId": "T1", "flatten": True})["result"]["sessionId"]
        self.assertIn("result", c.call("Page.captureScreenshot", {"format": "png"}, s))
        c.close()
        self.assertIn("Page.captureScreenshot", [x["method"] for x in self.seen()])

    def test_a_dropped_walk_releases_its_keys_and_sessions(self):
        self.start()
        c = Client(self.sock)
        s = c.call("Target.attachToTarget", {"targetId": "T1", "flatten": True})["result"]["sessionId"]
        c.call("Input.dispatchKeyEvent", {"type": "rawKeyDown", "key": "Control", "code": "ControlLeft",
                                          "windowsVirtualKeyCode": 17, "modifiers": 2}, s)
        c.call("Input.dispatchKeyEvent", {"type": "keyDown", "key": "a", "code": "KeyA", "text": "a"}, s)
        c.call("Input.dispatchKeyEvent", {"type": "keyUp", "key": "a", "code": "KeyA"}, s)
        c.close()   # Control still down, the session still attached
        time.sleep(0.5)
        seen = self.seen()
        tail = seen[-2:]
        self.assertEqual(tail[0]["method"], "Input.dispatchKeyEvent")
        self.assertEqual((tail[0]["params"]["type"], tail[0]["params"]["code"], tail[0]["session"]),
                         ("keyUp", "ControlLeft", "S1"))
        self.assertEqual(tail[1], {"method": "Target.detachFromTarget", "session": None, "params": {"sessionId": "S1"}})
        # and the next walk is served
        c2 = Client(self.sock)
        self.assertIn("result", c2.call("Target.getTargets"))
        c2.close()

    def test_one_walk_at_a_time(self):
        self.start()
        c = Client(self.sock)
        c.call("Target.getTargets")
        c2 = Client(self.sock)
        self.assertEqual(c2.call("Target.getTargets"), {"eof": True})
        c2.close()
        self.assertIn("result", c.call("Target.getTargets"))
        c.close()

    @unittest.skipIf(os.getuid() == 0, "root is always served")
    def test_another_account_is_refused(self):
        self.start(user="nobody" if "nobody" in {p.pw_name for p in pwd.getpwall()} else "root")
        c = Client(self.sock)
        self.assertEqual(c.call("Target.getTargets"), {"eof": True})
        c.close()

    def test_sigterm_ends_the_browser_and_the_relay(self):
        p = self.start()
        p.send_signal(signal.SIGTERM)
        self.assertIsNotNone(p.wait(5))
        self.assertFalse(os.path.exists(self.sock))

    def test_a_port_or_a_second_pipe_is_refused(self):
        for flag in ("--remote-debugging-port=9222", "--remote-debugging-pipe"):
            with self.subTest(flag=flag):
                r = subprocess.run([sys.executable, "-I", RELAY, "--socket", self.sock, "--allow-user", getpass.getuser(),
                                    "--", "/bin/true", flag], capture_output=True, text=True, timeout=10)
                self.assertNotEqual(r.returncode, 0)
                self.assertIn("refusing", r.stderr)
        import shutil
        shutil.rmtree(self.dir, ignore_errors=True)


# A browser that reads its pipe and never answers, as Gangleri's kiosk chromium did with no display
# (2026-11-30): it stays up, and the relay must answer the walk itself.
SILENT_BROWSER = textwrap.dedent('''
    import os, sys, time
    while os.read(3, 65536):
        pass
    time.sleep(60)
''')


class UnansweredCalls(unittest.TestCase):
    """A call chromium leaves unanswered is answered by the relay within ANSWER_S, with why."""

    setUp, start, stop = Relay.setUp, Relay.start, Relay.stop   # the helpers only, not Relay's tests

    def silent(self, connectors):
        drm = os.path.join(self.dir, "drm")
        for i, state in enumerate(connectors):
            os.makedirs(os.path.join(drm, f"card1-QQ-{i}"))
            with open(os.path.join(drm, f"card1-QQ-{i}", "status"), "w") as f:
                f.write(state + "\n")
        browser = os.path.join(self.dir, "silent.py")
        with open(browser, "w") as f:
            f.write(SILENT_BROWSER)
        self.start(browser=browser, env={"GALE_KIOSK_WALK_ANSWER_S": "1",
                                         "GALE_KIOSK_DRM_GLOB": os.path.join(drm, "card*-*", "status")})

    def test_no_display_connected_is_named(self):
        self.silent(["disconnected", "disconnected", "disconnected"])
        c = Client(self.sock)
        t0 = time.time()
        r = c.call("Target.getTargets")
        self.assertLess(time.time() - t0, 4, "answered by the relay, not left hanging")
        self.assertIn("chromium did not answer in 1 s", r["error"]["message"])
        self.assertIn("no display output is connected (all 3 connectors read disconnected)", r["error"]["message"])
        c.close()

    def test_with_a_display_it_says_chromium_is_busy_or_hung(self):
        self.silent(["disconnected", "connected"])
        c = Client(self.sock)
        r = c.call("Target.getTargets")
        self.assertIn("chromium did not answer in 1 s: chromium is busy or hung", r["error"]["message"])
        c.close()

    def test_an_answer_in_time_is_passed_on_once(self):
        self.start(env={"GALE_KIOSK_WALK_ANSWER_S": "1"})
        c = Client(self.sock)
        self.assertIn("result", c.call("Target.getTargets"))
        time.sleep(1.6)   # past ANSWER_S: no stray error for the call that was answered
        c.s.settimeout(0.5)
        try:
            extra = c.s.recv(65536)
        except socket.timeout:
            extra = b""
        self.assertEqual(extra, b"")
        c.close()


class Launcher(unittest.TestCase):
    def dry(self, **env):
        e = {"PATH": "/usr/bin:/bin", "GALE_KIOSK_DRY_RUN": "1", "GALE_KIOSK_CAGE": "/bin/true",
             "GALE_KIOSK_BROWSER": "/bin/true"}
        e.update(env)
        return subprocess.run(["/bin/bash", LAUNCH], env=e, capture_output=True, text=True, timeout=20)

    def test_without_a_walk_account_the_command_is_as_before(self):
        r = self.dry()
        self.assertEqual(r.returncode, 0, r.stderr)
        words = r.stdout.split("\n")
        self.assertEqual(words[:4], ["/bin/true", "-s", "-d", "--"])
        self.assertEqual(words[4], "/bin/true")
        self.assertNotIn("remote-debugging", r.stdout)
        self.assertNotIn("relay", r.stdout)

    def test_with_a_walk_account_cage_runs_the_relay(self):
        run = f"/run/user/{os.getuid()}"
        if not os.path.isdir(run):
            self.skipTest(f"no {run}")
        r = self.dry(GALE_KIOSK_WALK_USER="qqwalk", GALE_KIOSK_RELAY=RELAY, GALE_KIOSK_WALK_SOCKET=f"{run}/w.sock")
        self.assertEqual(r.returncode, 0, r.stderr)
        words = r.stdout.split("\n")
        self.assertEqual(words[4:11], [RELAY, "--socket", f"{run}/w.sock", "--allow-user", "qqwalk", "--", "/bin/true"])
        self.assertNotIn("remote-debugging", r.stdout, "the relay adds the pipe; the launcher's command has none")

    def test_walk_settings_are_checked(self):
        for env, why in (({"GALE_KIOSK_WALK_USER": "Bad User"}, "account name"),
                         ({"GALE_KIOSK_WALK_USER": "qqwalk", "GALE_KIOSK_WALK_SOCKET": "/tmp/w.sock"}, "under /run"),
                         ({"GALE_KIOSK_WALK_USER": "qqwalk", "GALE_KIOSK_RELAY": "/nonexistent"}, "no walk relay"),
                         ({"GALE_KIOSK_WALK_USER": "qqwalk", "GALE_KIOSK_RELAY": RELAY,
                           "GALE_KIOSK_WALK_SOCKET": "/run/qq-no-such-dir/w.sock"}, "RuntimeDirectory")):
            with self.subTest(why=why):
                r = self.dry(**env)
                self.assertNotEqual(r.returncode, 0)
                self.assertIn(why, r.stderr)


class FakeRelay:
    """A relay socket that answers like the kiosk's, and logs each method the runner sent."""

    def __init__(self, targets, drop_after=None):
        self.dir = tmpdir()
        self.path = os.path.join(self.dir, "k.sock")
        self.targets = targets
        self.methods = []
        self.drop_after = drop_after
        self.srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.srv.bind(self.path)
        self.srv.listen(1)
        threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        c, _ = self.srv.accept()
        buf = b""
        with c:
            while True:
                d = c.recv(65536)
                if not d:
                    return
                buf += d
                while b"\0" in buf:
                    raw, buf = buf.split(b"\0", 1)
                    m = json.loads(raw)
                    self.methods.append(m["method"])
                    if self.drop_after and m["method"] == self.drop_after:
                        return
                    res = {}
                    if m["method"] == "Target.getTargets":
                        res = {"targetInfos": self.targets}
                    elif m["method"] == "Target.attachToTarget":
                        res = {"sessionId": "S-" + m["params"]["targetId"]}
                    elif m["method"] == "Runtime.evaluate":
                        res = {"result": {"value": "MAIN\nOperate"}}
                    c.sendall(json.dumps({"id": m["id"], "result": res}).encode() + b"\0")

    def close(self):
        self.srv.close()
        import shutil
        shutil.rmtree(self.dir, ignore_errors=True)


class OneWalkRelay:
    """gale-kiosk-walk-relay's handoff, faked (accept_loop, serve_one): one walk at a time, a second client turned away
    by closing its connection at once; when a walk's client sends its EOF, the relay keeps the walk for linger_s more
    (its clean-up, and the ssh forward's lag on Gangleri, 2026-12-01) before it lets it go and closes its own end."""

    def __init__(self, targets, linger_s=0.5):
        self.dir = tmpdir()
        self.path = os.path.join(self.dir, "k.sock")
        self.targets, self.linger_s = targets, linger_s
        self.lock = threading.Lock()
        self.client, self.refused, self.walks = None, 0, 0
        self.srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.srv.bind(self.path)
        self.srv.listen(8)
        threading.Thread(target=self.accept_loop, daemon=True).start()

    def accept_loop(self):
        while True:
            try:
                conn, _ = self.srv.accept()
            except OSError:
                return
            with self.lock:
                busy = self.client is not None
                if not busy:
                    self.client = conn
            if busy:
                self.refused += 1
                conn.close()
                continue
            self.walks += 1
            threading.Thread(target=self.serve_one, args=(conn,), daemon=True).start()

    def serve_one(self, conn):
        buf = b""
        try:
            while True:
                d = conn.recv(65536)
                if not d:
                    break
                buf += d
                while b"\0" in buf:
                    raw, buf = buf.split(b"\0", 1)
                    m = json.loads(raw)
                    res = {}
                    if m["method"] == "Target.getTargets":
                        res = {"targetInfos": self.targets}
                    elif m["method"] == "Target.attachToTarget":
                        res = {"sessionId": "S-" + m["params"]["targetId"]}
                    elif m["method"] == "Runtime.evaluate":
                        res = {"result": {"value": "up" if "data-link" in m["params"]["expression"] else "MAIN\nOperate"}}
                    conn.sendall(json.dumps({"id": m["id"], "result": res}).encode() + b"\0")
        except OSError:
            pass
        time.sleep(self.linger_s)  # the walk is not let go yet
        with self.lock:
            self.client = None
        conn.close()

    def hold(self):
        """Another walk attached and kept: a raw client that the relay serves until it is closed."""
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.connect(self.path)
        end = time.time() + 2
        while self.client is None and time.time() < end:
            time.sleep(0.01)
        return s

    def close(self):
        self.srv.close()
        import shutil
        shutil.rmtree(self.dir, ignore_errors=True)


class RelayHandoff(unittest.TestCase):
    """A walk never races the walk before it on one kiosk (choice 6, 2026-12-01: Gangleri's relay turned the leg's BOOK
    read away, "refused a second client: one walk at a time", the MAIN read's EOF still on its way through ssh)."""
    PAGES = [{"targetId": "GALEWEB1", "type": "page", "url": "http://127.0.0.1:4101/"}]

    def relay(self, linger_s=0.5):
        r = OneWalkRelay(self.PAGES, linger_s)
        self.addCleanup(r.close)
        return r

    def test_the_fake_relay_turns_away_a_walk_that_does_not_wait_for_the_last_one_to_go(self):
        """The race as it was: close without waiting, then the next walk at once, tried once: turned away."""
        r = self.relay()
        c = aw.KioskCDP(r.path)
        c.open()
        c.close(let_go_s=0)
        with self.assertRaises(aw.DriverError) as cm:
            aw.kiosk_connect(r.path, busy_s=0)
        self.assertIn("one walk at a time", str(cm.exception))
        self.assertEqual(r.refused, 1)

    def test_close_waits_until_the_relay_has_let_the_walk_go(self):
        r = self.relay()
        c = aw.KioskCDP(r.path)
        c.open()
        t0 = time.monotonic()
        self.assertTrue(c.close(), "the relay closed its end: the walk is let go")
        self.assertGreaterEqual(time.monotonic() - t0, r.linger_s - 0.05, "it waited for the relay")
        self.assertIsNone(r.client)
        c2 = aw.kiosk_connect(r.path, busy_s=0)  # no retry needed
        c2.close()
        self.assertEqual((r.refused, r.walks), (0, 2))

    def test_close_waits_only_as_long_as_its_bound(self):
        r = self.relay(linger_s=3)
        c = aw.KioskCDP(r.path)
        c.open()
        t0 = time.monotonic()
        self.assertFalse(c.close(let_go_s=0.3), "the relay had not let it go within the bound")
        self.assertLess(time.monotonic() - t0, 1.5)

    def test_a_walk_turned_away_is_tried_again_until_the_relay_takes_it(self):
        r = self.relay(linger_s=0)
        old = r.hold()
        threading.Timer(1.2, old.close).start()  # the walk before goes after 1.2 s
        t0 = time.monotonic()
        c = aw.kiosk_connect(r.path, busy_s=4)
        self.assertGreaterEqual(time.monotonic() - t0, 1.0)
        self.assertGreaterEqual(r.refused, 1, "turned away at least once, then taken")
        self.assertEqual(c.target_id, "GALEWEB1")
        c.close()

    def test_a_refusal_past_the_bound_fails_naming_it(self):
        r = self.relay(linger_s=0)
        old = r.hold()
        self.addCleanup(old.close)
        t0 = time.monotonic()
        with self.assertRaises(aw.DriverError) as cm:
            aw.kiosk_connect(r.path, busy_s=1.0)
        took = time.monotonic() - t0
        self.assertGreaterEqual(took, 1.0)
        self.assertLess(took, 3.0)
        self.assertIn("the kiosk relay closed the walk's connection before any answer: one walk at a time", str(cm.exception))
        self.assertIn("still turned away after 1 s (", str(cm.exception))

    def test_back_to_back_walks_on_one_kiosk_through_on_kiosk(self):
        """Two on_kiosk walks in a row, as the ALE leg's MAIN read then BOOK read on Gangleri: neither is turned away."""
        r = self.relay(linger_s=0.4)
        io = types.SimpleNamespace(open=lambda: None, kiosk=r.path)
        for _ in range(3):
            self.assertEqual(aw.on_kiosk(io, lambda d: d.text()), "MAIN\nOperate")
        self.assertEqual((r.refused, r.walks), (0, 3))

    def test_a_relay_that_answers_then_drops_is_not_taken_for_busy(self):
        """A connection that closes after an answer is a dropped relay, not a refusal: it is not tried again."""
        r = FakeRelay(self.PAGES, drop_after="Target.attachToTarget")
        self.addCleanup(r.close)
        c = aw.KioskCDP(r.path)
        with self.assertRaises(Exception) as cm:
            c.open()
        self.assertNotIsInstance(cm.exception, aw.RelayBusy)
        c.close(let_go_s=0)


class KioskAttach(unittest.TestCase):
    PAGES = [{"targetId": "WAIT", "type": "page", "url": "file:///opt/gale/kiosk/wait.html"},
             {"targetId": "GALEWEB1", "type": "page", "url": "http://127.0.0.1:4101/"},
             {"targetId": "SW", "type": "service_worker", "url": "http://127.0.0.1:4101/sw.js"}]

    def test_it_attaches_to_the_kiosk_page_and_changes_nothing_else(self):
        r = FakeRelay(self.PAGES)
        self.addCleanup(r.close)
        c = aw.KioskCDP(r.path)
        c.open()
        self.assertEqual(c.target_id, "GALEWEB1")
        self.assertEqual(c.session, "S-GALEWEB1")
        self.assertEqual(c.eval("1"), "MAIN\nOperate")
        c.close()
        time.sleep(0.2)
        self.assertEqual(r.methods, ["Target.getTargets", "Target.attachToTarget", "Page.enable", "Runtime.enable",
                                     "Network.enable", "Runtime.evaluate", "Target.detachFromTarget"])

    def test_no_gale_web_page_is_a_driver_error(self):
        r = FakeRelay(self.PAGES[:1])
        self.addCleanup(r.close)
        c = aw.KioskCDP(r.path)
        with self.assertRaises(aw.DriverError) as cm:
            c.open()
        self.assertIn("no gale-web page", str(cm.exception))
        c.close()

    def test_a_dropped_relay_fails_at_once_not_at_the_timeout(self):
        r = FakeRelay(self.PAGES, drop_after="Runtime.evaluate")
        self.addCleanup(r.close)
        c = aw.KioskCDP(r.path)
        c.open()
        t0 = time.time()
        with self.assertRaises(RuntimeError):
            c.eval("1")
        self.assertLess(time.time() - t0, 3)
        self.assertTrue(c.closed)
        c.close()

    def test_the_relay_s_reason_reaches_the_walk(self):
        """The relay answers getTargets with why: the runner's driver error shows it."""
        class Refusing(FakeRelay):
            def run(self):
                c, _ = self.srv.accept()
                with c:
                    raw = c.recv(65536).split(b"\0")[0]
                    m = json.loads(raw)
                    c.sendall(json.dumps({"id": m["id"], "error": {"code": -32000, "message":
                              "walk relay: chromium did not answer in 8 s: no display output is connected"}}).encode() + b"\0")
                    time.sleep(1)
        r = Refusing(self.PAGES)
        self.addCleanup(r.close)
        c = aw.KioskCDP(r.path)
        with self.assertRaises(aw.DriverError) as cm:
            c.open()
        self.assertIn("the kiosk did not let the walk in", str(cm.exception))
        self.assertIn("no display output is connected", str(cm.exception))
        c.close()

    def test_no_socket_is_a_driver_error(self):
        with self.assertRaises(aw.DriverError):
            aw.KioskCDP("/nonexistent/k.sock", timeout=1)


class AnswerRefusing(OneWalkRelay):
    """The relay answering the first `refusals` walks' getTargets with its own error (watch: chromium busy or hung
    past ANSWER_S), and the walks after them as OneWalkRelay does."""

    def __init__(self, targets, refusals):
        self.refusals = refusals
        super().__init__(targets, linger_s=0)

    def serve_one(self, conn):
        if self.walks > self.refusals:
            return super().serve_one(conn)
        try:
            m = json.loads(conn.recv(65536).split(b"\0")[0])
            conn.sendall(json.dumps({"id": m["id"], "error": {"code": -32000, "message":
                         "walk relay: chromium did not answer in 8 s: chromium is busy or hung"}}).encode() + b"\0")
            conn.recv(65536)   # until the walk's EOF
        except OSError:
            pass
        with self.lock:
            self.client = None
        conn.close()


class KioskCheckOpen(unittest.TestCase):
    """T2's display check's walk (kiosk_check_open): a relay refusal, busy or the relay's own error answer, is tried
    again a bounded number of times with a growing wait, then fails naming it; any other failure fails at once."""
    PAGES = RelayHandoff.PAGES

    def sleeps(self):
        waits = []

        def sleep(s):
            waits.append(s)
            time.sleep(s)
        return waits, sleep

    def test_a_busy_relay_is_tried_again_until_it_takes_the_walk(self):
        r = OneWalkRelay(self.PAGES, linger_s=0)
        self.addCleanup(r.close)
        old = r.hold()
        threading.Timer(0.5, old.close).start()   # the walk before goes after 0.5 s
        waits, sleep = self.sleeps()
        c, took, tries = aw.kiosk_check_open(r.path, tries=4, backoff_s=0.4, sleep=sleep)
        c.close()
        self.assertGreater(tries, 1)
        self.assertGreaterEqual(r.refused, 1)
        self.assertEqual(waits, [0.4 * 2 ** i for i in range(tries - 1)], "the wait doubles each try")

    def test_a_busy_relay_past_the_bound_fails_naming_it(self):
        r = OneWalkRelay(self.PAGES, linger_s=0)
        self.addCleanup(r.close)
        old = r.hold()
        self.addCleanup(old.close)
        waits, sleep = self.sleeps()
        with self.assertRaises(aw.DriverError) as cm:
            aw.kiosk_check_open(r.path, tries=3, backoff_s=0.05, sleep=sleep)
        self.assertNotIsInstance(cm.exception, aw.RelayBusy)
        self.assertIn("the relay refused the walk 3 times", str(cm.exception))
        self.assertIn("one walk at a time", str(cm.exception))
        self.assertEqual((r.refused, waits), (3, [0.05, 0.1]))

    def test_the_relay_s_refusal_answer_is_tried_again(self):
        r = AnswerRefusing(self.PAGES, refusals=1)
        self.addCleanup(r.close)
        waits, sleep = self.sleeps()
        c, took, tries = aw.kiosk_check_open(r.path, tries=3, backoff_s=0.05, sleep=sleep)
        c.close()
        self.assertEqual((tries, r.walks, waits), (2, 2, [0.05]))

    def test_the_relay_s_refusal_answer_past_the_bound_fails_naming_it(self):
        r = AnswerRefusing(self.PAGES, refusals=99)
        self.addCleanup(r.close)
        with self.assertRaises(aw.DriverError) as cm:
            aw.kiosk_check_open(r.path, tries=2, backoff_s=0.05, sleep=lambda s: None)
        self.assertIn("the relay refused the walk 2 times", str(cm.exception))
        self.assertIn("chromium is busy or hung", str(cm.exception))
        self.assertEqual(r.walks, 2)

    def test_any_other_failure_fails_at_once(self):
        r = OneWalkRelay([], linger_s=0)   # no gale-web page: not a refusal
        self.addCleanup(r.close)
        waits = []
        with self.assertRaises(aw.DriverError) as cm:
            aw.kiosk_check_open(r.path, tries=4, backoff_s=0.05, sleep=waits.append)
        self.assertIn("shows no gale-web page", str(cm.exception))
        self.assertEqual((r.walks, waits), (1, []))
        with self.assertRaises(aw.DriverError):
            aw.kiosk_check_open("/nonexistent/k.sock", tries=4, timeout=1, sleep=waits.append)
        self.assertEqual(waits, [], "no socket: not tried again")

    def test_a_drop_after_an_answer_is_not_a_refusal(self):
        r = FakeRelay(self.PAGES, drop_after="Target.attachToTarget")
        self.addCleanup(r.close)
        waits = []
        with self.assertRaises(Exception) as cm:
            aw.kiosk_check_open(r.path, tries=4, backoff_s=0.05, sleep=waits.append)
        self.assertNotIsInstance(cm.exception, (aw.RelayBusy, aw.RelayRefused))
        self.assertEqual(waits, [])


if __name__ == "__main__":
    unittest.main()
