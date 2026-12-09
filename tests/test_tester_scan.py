#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""tools/tester_scan.py, deploy/tester-scan/run.sh and deploy/tester-scan/view.py.

  python3 -I tests/test_tester_scan.py [-v]

No station and no real private dir. The page is served in-process on 127.0.0.1 (it listens on 0.0.0.0 on the
station) with an ephemeral port. The station
is a scratch home under this checkout's .t/: a fake ssh runs each remote command there with bash (HOME set to it),
and a fake scp copies into it; a fake crontab keeps the crontab in a file there. run.sh is the real one, started and
stopped by tester_scan's own commands; on PATH, a python3 wrapper stands in for the page (a sleep that holds the
lock, so nothing binds 127.0.0.1:8731 here) and for the station's /healthz read, and the cross-built ale-scan is a
file with an AArch64 header, which fails to run here, so run.sh logs its exit and waits to restart it.
"""
import http.client
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import unittest.mock

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(REPO, "tools"))
sys.path.insert(0, os.path.join(REPO, "deploy", "tester-scan"))
import station_char as sc  # noqa: E402
import tester_scan as ts  # noqa: E402
import view  # noqa: E402

SCRATCH = os.path.join(REPO, ".t")
os.environ[sc.TESTERS_ENV] = os.path.join(SCRATCH, "no-testers-root", "stations")  # never this host's checkout
LABEL = "alpha-test"
ALIAS = "tester-example"
RUN_SH = os.path.join(REPO, "deploy", "tester-scan", "run.sh")

FAKE_SSH = r"""
import json, os, subprocess, sys
argv = sys.argv[1:]
with open(os.environ["FAKE_LOG"], "a") as f:
    f.write(json.dumps(["ssh", *argv]) + "\n")
if os.environ.get("FAKE_FAIL") == "unreachable":
    sys.exit(255)
i = 0
while argv[i] == "-o":
    i += 2
if argv[i] != os.environ["FAKE_ALIAS"] or len(argv) != i + 2:
    sys.exit(254)
if argv[i + 1] == "uname -m":
    print(os.environ.get("FAKE_ARCH", "aarch64"))
    sys.exit(0)
sys.exit(subprocess.run(["bash", "-c", argv[i + 1]], cwd=os.environ["FAKE_HOME"],
                        env=dict(os.environ, HOME=os.environ["FAKE_HOME"])).returncode)
"""
FAKE_SCP = r"""
import json, os, shutil, sys
argv = sys.argv[1:]
with open(os.environ["FAKE_LOG"], "a") as f:
    f.write(json.dumps(["scp", *argv]) + "\n")
rest, i = [], 0
while i < len(argv):
    if argv[i] == "-o":
        i += 2
        continue
    if argv[i] not in ("-q", "-p"):
        rest.append(argv[i])
    i += 1
alias = os.environ["FAKE_ALIAS"] + ":"
if not rest[-1].startswith(alias) or os.environ.get("FAKE_FAIL") == "copy":
    sys.exit(1)
dst = os.path.join(os.environ["FAKE_HOME"], rest[-1][len(alias):])
for src in rest[:-1]:
    shutil.copy2(src, dst)
"""
FAKE_CRONTAB = """#!/bin/sh
f="$HOME/.fake-crontab"
case "$1" in
-l) [ -f "$f" ] || { echo "no crontab for $(id -un)" >&2; exit 1; }; cat "$f" ;;
-) cat > "$f" ;;
*) exit 2 ;;
esac
"""
# The page and the station's /healthz read; anything else is this host's python.
FAKE_PYTHON3 = """#!/bin/sh
if [ "$1" = -I ] && [ "$2" = view.py ]; then
    : > "$HOME/page-started"
    exec sleep 120
fi
if [ "$1" = -I ] && [ "$2" = -c ]; then
    case "$3" in *127.0.0.1:8731/healthz*)
        [ -n "$FAKE_PAGE_DOWN" ] && exit 1
        echo ok; exit 0 ;;
    esac
fi
exec "%s" "$@"
""" % sys.executable


# The runner as Tyr installed it by hand on the first tester Pi, before this tool.
HAND_RUNNER = '#!/bin/bash\n# Keeps ale-scan scanning HFN on this RTL-SDR and logging, for marscom (Tyr, Alex 2026-12-05).\n# Started by cron @reboot and by hand; one copy only. Restarts the scanner 30 s after it stops.\n# The log is text only (frames and the scanner\'s own lines); at 50 MB it moves to ale-scan.log.1.\ncd "$HOME/ale-scan" || exit 1\nexec 9>run.lock\nflock -n 9 || exit 0\nwhile true; do\n    if [ -f ale-scan.log ] && [ "$(stat -c %s ale-scan.log)" -gt 52428800 ]; then\n        mv -f ale-scan.log ale-scan.log.1\n    fi\n    printf \'%s run.sh: ale-scan starting\\n\' "$(date -u +%FT%TZ)" >> ale-scan.log\n    ./ale-scan --source rtlsdr --plan hfn-rtlsdr >> ale-scan.log 2>&1\n    rc=$?\n    printf \'%s run.sh: ale-scan exited %s; restarting in 30 s\\n\' "$(date -u +%FT%TZ)" "$rc" >> ale-scan.log\n    sleep 30\ndone\n'


def aarch64_elf(path, machine=183):
    head = bytearray(64)
    head[:7] = b"\x7fELF\x02\x01\x01"
    head[18:20] = machine.to_bytes(2, "little")
    with open(path, "wb") as f:
        f.write(bytes(head))
    os.chmod(path, 0o755)


def holders(home):
    """The pids that hold home's ale-scan/run.lock open."""
    lock = os.path.join(home, "ale-scan", "run.lock")
    found = set()
    for pid in filter(str.isdigit, os.listdir("/proc")):
        try:
            fds = os.listdir(f"/proc/{pid}/fd")
        except OSError:
            continue
        for fd in fds:
            try:
                if os.readlink(f"/proc/{pid}/fd/{fd}") == lock:
                    found.add(int(pid))
            except OSError:
                pass
    return found


def read(path):
    with open(path) as f:
        return f.read()


def write(path, text, mode=0o644):
    with open(path, "w") as f:
        f.write(text)
    os.chmod(path, mode)
    return path


# ---------------------------------------------------------------- the page

class Page(unittest.TestCase):
    """view.py served in-process on 127.0.0.1 (0.0.0.0 on the station), an ephemeral port, its log a scratch file."""

    def setUp(self):
        os.makedirs(SCRATCH, exist_ok=True)
        self.tmp = tempfile.TemporaryDirectory(dir=SCRATCH, prefix="tester-scan-view-")
        self.log = os.path.join(self.tmp.name, "ale-scan.log")
        self.srv = view.make_server(host="127.0.0.1", port=0, log=self.log)
        self.port = self.srv.server_address[1]
        self.thread = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.tmp.cleanup()

    def get(self, path, method="GET", host="127.0.0.1:8731"):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
        c.putheader("Host", host)
        c.endheaders()
        r = c.getresponse()
        body = r.read().decode("utf-8")
        c.close()
        return r.status, r.getheader("Content-Type"), body

    def log_lines(self, *lines, mode="w"):
        with open(self.log, mode) as f:
            f.write("".join(x + "\n" for x in lines))

    def test_listens_on_every_ipv4_address(self):
        self.assertEqual((view.HOST, view.PORT, ts.PORT), ("0.0.0.0", 8731, 8731))
        srv = view.make_server(port=0, log=self.log)
        try:
            self.assertEqual(srv.socket.getsockname()[0], "0.0.0.0")
        finally:
            srv.server_close()
        for other in ("", "localhost", "::", "::1", "192.0.2.5", "127.0.0.2", "100.98.0.1"):
            with self.assertRaises(ValueError, msg=other):
                view.make_server(host=other, port=0, log=self.log)

    def test_clients_on_loopback_and_the_private_lan_only(self):
        for addr in ("127.0.0.1", "127.1.2.3", "10.0.0.1", "10.255.255.254", "172.16.0.1", "172.31.255.254",
                     "192.168.0.1", "192.168.1.50", "169.254.10.20"):
            self.assertTrue(view.client_allowed(addr), addr)
        for addr in ("100.98.0.1", "100.98.0.7", "100.64.0.1", "100.127.255.254", "8.8.8.8", "1.1.1.1",
                     "172.15.255.255", "172.32.0.1", "192.169.0.1", "11.0.0.1", "192.0.2.5", "198.51.100.1",
                     "203.0.113.1", "198.18.0.1", "0.0.0.0", "240.0.0.1", "255.255.255.255", "224.0.0.1",
                     "::1", "fe80::1", "fd00::1", "::ffff:192.168.1.5", "", "localhost", "192.168.1", None):
            self.assertFalse(view.client_allowed(addr), addr)

    def test_a_refused_client_is_dropped_before_its_request(self):
        with unittest.mock.patch.object(view, "client_allowed", return_value=False) as allowed:
            with self.assertRaises((http.client.RemoteDisconnected, ConnectionError)):
                self.get("/healthz")
        allowed.assert_called_with("127.0.0.1")
        self.assertEqual(self.get("/healthz")[0::2], (200, "ok\n"))

    def test_host_rule(self):
        addrs = {"127.0.0.1", "192.168.1.20", "100.98.0.7"}
        for host in ("127.0.0.1:8731", "localhost:8731", "LocalHost:8731", "tester-pi:8731", "TESTER-PI:8731",
                     "tester-pi.local:8731", "Tester-Pi.LOCAL:8731", "192.168.1.20:8731"):
            self.assertTrue(view.host_allowed(host, "Tester-Pi", addrs), host)
        for host in ("evil.example:8731", "EVIL.example:8731", "tester-pi.evil.example:8731",
                     "tester-pi.local.evil:8731", "evil.local:8731", "192.168.1.21:8731", "10.0.0.1:8731",
                     "0.0.0.0:8731", "127.0.0.2:8731",
                     "tester-pi:80", "tester-pi", "127.0.0.1", "localhost", "127.0.0.1:80", "127.0.0.1:08731",
                     "127.0.0.1:8731:8731", ":8731", "[::1]:8731", "192.168.001.20:8731", "", None):
            self.assertFalse(view.host_allowed(host, "Tester-Pi", addrs), host)
        self.assertFalse(view.host_allowed(":8731", "", addrs))
        self.assertFalse(view.host_allowed(".local:8731", "", addrs))
        self.assertTrue(view.host_allowed("localhost:8731", "", set()))

    def test_this_machines_addresses_from_fib_trie(self):
        trie = """Main:
  +-- 0.0.0.0/0 3 0 5
     |-- 0.0.0.0
        /0 universe UNICAST
     +-- 127.0.0.0/8 2 0 2
        +-- 127.0.0.0/31 1 0 0
           |-- 127.0.0.0
              /8 host LOCAL
           |-- 127.0.0.1
              /32 host LOCAL
        |-- 127.255.255.255
           /32 link BROADCAST
     |-- 100.98.0.7
        /32 host LOCAL
     +-- 192.168.1.0/24 2 0 2
        |-- 192.168.1.0
           /24 link UNICAST
        |-- 192.168.1.20
           /32 host LOCAL
        |-- 192.168.1.255
           /32 link BROADCAST
Local:
  +-- 0.0.0.0/0 3 0 5
     |-- 192.168.1.20
        /32 host LOCAL
"""
        self.assertEqual(view.parse_fib_trie(trie), {"127.0.0.1", "100.98.0.7", "192.168.1.20"})
        self.assertEqual(view.local_addresses(os.path.join(self.tmp.name, "none")), set())
        path = os.path.join(self.tmp.name, "fib_trie")
        with open(path, "w") as f:
            f.write(trie)
        self.assertEqual(view.local_addresses(path), {"127.0.0.1", "100.98.0.7", "192.168.1.20"})

    def test_host_read_at_request_time(self):
        self.log_lines("2026-12-05T10:00:00Z run.sh: ale-scan starting")
        with unittest.mock.patch.object(view.socket, "gethostname", return_value="Tester-Pi"), \
                unittest.mock.patch.object(view, "local_addresses", return_value={"127.0.0.1", "192.168.1.20"}):
            for host in ("tester-pi:8731", "tester-pi.local:8731", "192.168.1.20:8731"):
                self.assertEqual(self.get("/", host=host)[0], 200, host)
            self.assertEqual(self.get("/", host="192.168.1.21:8731")[0], 404)
        with unittest.mock.patch.object(view.socket, "gethostname", return_value="other-pi"), \
                unittest.mock.patch.object(view, "local_addresses", return_value={"127.0.0.1", "192.168.1.21"}):
            self.assertEqual(self.get("/", host="192.168.1.20:8731")[0], 404)
            self.assertEqual(self.get("/", host="tester-pi.local:8731")[0], 404)
            self.assertEqual(self.get("/", host="192.168.1.21:8731")[0], 200)
            self.assertEqual(self.get("/", host="other-pi.local:8731")[0], 200)

    def test_takes_no_arguments(self):
        for argv in (["--port", "80"], ["0.0.0.0"], ["8731"]):
            with unittest.mock.patch("sys.stderr"):
                self.assertEqual(view.main(argv), 2)

    def test_only_get_slash_and_healthz(self):
        self.log_lines("2026-12-05T10:00:00Z run.sh: ale-scan starting")
        self.assertEqual(self.get("/healthz")[0::2], (200, "ok\n"))
        status, ctype, body = self.get("/")
        self.assertEqual((status, ctype), (200, "text/html; charset=utf-8"))
        for path in ("/x", "/healthz/", "/?a=1", "/index.html", "/ale-scan.log", "/../ale-scan.log",
                     "//etc/passwd", "/healthz?x", "%2e%2e/ale-scan.log"):
            self.assertEqual(self.get(path)[0], 404, path)
        for method in ("POST", "PUT", "DELETE", "HEAD", "OPTIONS", "PATCH", "TRACE", "BREW"):
            self.assertEqual(self.get("/", method=method)[0], 404, method)

    def test_another_host_header_is_404(self):
        self.log_lines("2026-12-05T10:00:00Z run.sh: ale-scan starting")
        for host in ("evil.example:8731", "rebind.attacker.example:8731", "127.0.0.1", "127.0.0.1:80", "",
                     "localhost"):
            self.assertEqual(self.get("/", host=host)[0], 404, host)
        self.assertEqual(self.get("/", host="localhost:8731")[0], 200)
        self.assertEqual(self.get("/", host=f"{socket.gethostname().upper()}.local:8731")[0], 200)
        for addr in sorted(view.local_addresses()):
            self.assertEqual(self.get("/", host=f"{addr}:8731")[0], 200, addr)

    def test_scanning_and_since_from_the_runners_line(self):
        self.log_lines("2026-12-05T09:00:00Z run.sh: ale-scan starting",
                       "ale-scan: no RTL-SDR found",
                       "2026-12-05T09:00:01Z run.sh: ale-scan exited 1; restarting in 30 s",
                       "2026-12-05T09:00:31Z run.sh: ale-scan starting",
                       '{"utc": "x", "khz": 7102.0, "type": "TIS", "chars": "NOCALL"}')
        body = self.get("/")[2]
        self.assertIn("<h1>Your station is scanning HFN</h1>", body)
        self.assertIn("<p>Since 2026-12-05T09:00:31Z.</p>", body)

    def test_stopped_after_an_exit_or_a_stop(self):
        self.log_lines("2026-12-05T09:00:31Z run.sh: ale-scan starting",
                       "2026-12-05T11:00:00Z run.sh: ale-scan exited 1; restarting in 30 s")
        body = self.get("/")[2]
        self.assertIn("<h1>Your station&#x27;s scanner is stopped</h1>", body)
        self.assertIn("<p>Since 2026-12-05T11:00:00Z.</p>", body)
        self.log_lines("2026-12-05T11:00:30Z run.sh: ale-scan starting", "2026-12-05T12:00:00Z run.sh: stopped",
                       mode="a")
        body = self.get("/")[2]
        self.assertIn("scanner is stopped</h1>", body)
        self.assertIn("<p>Since 2026-12-05T12:00:00Z.</p>", body)

    def test_no_log_is_stopped(self):
        status, _, body = self.get("/")
        self.assertEqual(status, 200)
        self.assertIn("scanner is stopped</h1>", body)
        self.assertNotIn("Since", body)
        self.assertIn("<p>No log yet.</p>", body)
        self.assertIn("<p>No WWV clock line yet.</p>", body)

    def test_a_partial_line_waits_and_a_new_log_is_read_from_its_start(self):
        with open(self.log, "w") as f:
            f.write("2026-12-05T09:00:00Z run.sh: ale-scan starting\n2026-12-05T09:05:00Z run.sh: ale-scan exi")
        self.assertIn("scanning HFN</h1>", self.get("/")[2])
        with open(self.log, "a") as f:
            f.write("ted 0; restarting in 30 s\n")
        self.assertIn("scanner is stopped</h1>", self.get("/")[2])
        # run.sh moves the log aside at a restart: a new file
        os.rename(self.log, self.log + ".1")
        self.log_lines("2026-12-05T09:05:30Z run.sh: ale-scan starting")
        body = self.get("/")[2]
        self.assertIn("scanning HFN</h1>", body)
        self.assertIn("Since 2026-12-05T09:05:30Z.", body)

    def test_escapes_html(self):
        self.log_lines("2026-12-05T09:00:00Z run.sh: ale-scan starting",
                       '<script>alert("x")</script> & <b>bold</b>',
                       "ale-scan: WWV CONFIRMED: clock offset +0.400 ms, sigma 1.0 ms <img src=x onerror=y>")
        body = self.get("/")[2]
        self.assertNotIn("<script", body)
        self.assertNotIn("<b>", body)
        self.assertNotIn("<img", body)
        self.assertIn("&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt; &amp; &lt;b&gt;bold&lt;/b&gt;", body)
        self.assertIn("<p>ale-scan: WWV CONFIRMED: clock offset +0.400 ms, sigma 1.0 ms &lt;img src=x onerror=y&gt;</p>",
                      body)

    def test_the_newest_wwv_line_and_not_a_words_clock_field(self):
        self.log_lines("2026-12-05T09:00:00Z run.sh: ale-scan starting",
                       "ale-scan: plan has a wwv block but no --wwv-live: skipping clock sync",
                       "ale-scan: WWV band scan, C/N0 dB-Hz: 5.0 MHz 41 10.0 MHz 48",
                       '{"utc": "x", "khz": 7102.0, "type": "TIS", "chars": "NOCALL", "clock": "wwv"}',
                       "ale-scan: rtlsdr: direct sampling 2, gain 0.0 dB")
        body = self.get("/")[2]
        self.assertIn("<h2>WWV clock</h2>\n<p>ale-scan: WWV band scan, C/N0 dB-Hz: 5.0 MHz 41 10.0 MHz 48</p>", body)

    def test_the_last_40_lines(self):
        self.log_lines("2026-12-05T09:00:00Z run.sh: ale-scan starting", *("line %03d" % i for i in range(500)))
        body = self.get("/")[2]
        pre = re.search(r"<pre>(.*)</pre>", body, re.S).group(1).split("\n")
        self.assertEqual(pre, ["line %03d" % i for i in range(460, 500)])
        self.assertIn("<h2>Scanner log, last 40 lines</h2>", body)

    def test_plain_page_with_a_refresh_and_nothing_else(self):
        self.log_lines("2026-12-05T09:00:00Z run.sh: ale-scan starting")
        body = self.get("/")[2]
        self.assertIn('<meta http-equiv="refresh" content="10">', body)
        self.assertIn("<title>MARSCOM: your station</title>", body)
        for bad in ("<script", "<form", "<input", "<button", "<link", "<iframe", "src=", "href=", "http://",
                    "https://", "javascript"):
            self.assertNotIn(bad, body.lower())

    def test_tail_reads_from_the_end(self):
        self.log_lines(*("x" * 100 for _ in range(50000)))
        self.assertEqual(view.tail(self.log), ["x" * 100] * 40)
        self.assertEqual(view.tail(os.path.join(self.tmp.name, "none")), [])


# ---------------------------------------------------------------- the tool, against a fake station

class Station(unittest.TestCase):
    """tester_scan against a scratch station home, with ssh, scp, crontab and python3 faked on PATH."""

    def setUp(self):
        os.makedirs(SCRATCH, exist_ok=True)
        self.tmp = tempfile.TemporaryDirectory(dir=SCRATCH, prefix="tester-scan-")
        self.root = os.path.join(self.tmp.name, "stations")
        self.home = os.path.join(self.tmp.name, "station-home")
        self.bin = os.path.join(self.tmp.name, "bin")
        self.pi = os.path.join(self.tmp.name, "pi-scan")
        for d in (self.home, self.bin, self.pi):
            os.makedirs(d)
        for name, body in (("ssh", FAKE_SSH), ("scp", FAKE_SCP)):
            write(os.path.join(self.bin, name), f"#!{sys.executable} -I\n{body}", 0o755)
        write(os.path.join(self.bin, "crontab"), FAKE_CRONTAB, 0o755)
        write(os.path.join(self.bin, "python3"), FAKE_PYTHON3, 0o755)
        aarch64_elf(os.path.join(self.pi, "ale-scan"))
        self.log = os.path.join(self.tmp.name, "calls.log")
        self.env = {"PATH": self.bin + os.pathsep + os.environ.get("PATH", ""), "FAKE_LOG": self.log,
                    "FAKE_HOME": self.home, "FAKE_ALIAS": ALIAS, "GALE_PI_OUT": self.pi,
                    "TMPDIR": self.tmp.name}
        quiet = lambda _: None  # noqa: E731
        sc.cmd_new(self.root, LABEL, out=quiet)
        sc.cmd_set(self.root, LABEL, "receiver.kind", "rtl-sdr", out=quiet)
        sc.cmd_set(self.root, LABEL, "access.ssh_host", ALIAS, out=quiet)

    def tearDown(self):
        subprocess.run(["bash", "-c", ts.STOP], env=dict(os.environ, **self.env, HOME=self.home),
                       capture_output=True, timeout=60)
        self.tmp.cleanup()

    def tool(self, *argv, **env):
        lines = []
        with unittest.mock.patch.dict(os.environ, {**self.env, **env}):
            rc = ts.main(["--private-root", self.root, *argv], out=lines.append)
        return rc, lines

    def calls(self):
        return [json.loads(x) for x in read(self.log).splitlines()] if os.path.exists(self.log) else []

    def crontab(self):
        p = os.path.join(self.home, ".fake-crontab")
        return read(p) if os.path.exists(p) else None

    def wait_for(self, pred, what, timeout=15):
        end = time.time() + timeout
        while time.time() < end:
            if pred():
                return
            time.sleep(0.1)
        self.fail(what)

    def scan_log(self):
        p = os.path.join(self.home, "ale-scan", "ale-scan.log")
        return read(p) if os.path.exists(p) else ""

    SSH = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "-o", "ServerAliveInterval=30"]

    def test_finds_a_tester_station_in_the_testers_root(self):
        os.makedirs(os.path.join(self.tmp.name, "checkout"))
        troot = os.path.join(self.tmp.name, "checkout", "stations")
        quiet = lambda _: None  # noqa: E731
        for argv in (["new", "tester-one", "--tester"], ["set", "tester-one", "receiver.kind", "rtl-sdr"],
                     ["set", "tester-one", "access.ssh_host", ALIAS]):
            self.assertEqual(sc.main(["--testers-root", troot, *argv], out=quiet), 0, argv)
        self.assertTrue(os.path.isfile(os.path.join(troot, "tester-one", "profile.json")))

        def status(argv, **env):
            lines = []
            with unittest.mock.patch.dict(os.environ, {**self.env, **env}):
                rc = ts.main(argv, out=lines.append)
            return rc, lines

        self.assertEqual(status(["--testers-root", troot, "status", "tester-one"]),
                         (0, ["tester-one: installed no"]))
        self.assertEqual(status(["status", "tester-one"], **{sc.TESTERS_ENV: troot}),
                         (0, ["tester-one: installed no"]))
        rc, lines = status(["status", "tester-one"])  # the module's scratch testers root does not hold it
        self.assertEqual(rc, 2)
        self.assertIn("no instance tester-one", lines[-1])
        rc, lines = status(["--private-root", self.root, "--testers-root", troot, "status", "tester-one"])
        self.assertEqual(rc, 2)  # an explicit --private-root wins
        self.assertEqual(status(["--private-root", self.root, "--testers-root", troot, "status", LABEL]),
                         (0, [f"{LABEL}: installed no"]))

    def test_install_on_x86_copies_the_matching_binary(self):
        x86 = os.path.join(self.tmp.name, "x86")
        os.mkdir(x86)
        aarch64_elf(os.path.join(x86, "ale-scan"), machine=62)
        rc, lines = self.tool("install", LABEL, FAKE_ARCH="x86_64", GALE_X86_OUT=x86)
        self.assertEqual(rc, 0, lines)
        copied = [call for call in self.calls() if call[0] == "scp"][0]
        self.assertIn(os.path.join(x86, "ale-scan"), copied)
        self.assertNotIn(os.path.join(self.pi, "ale-scan"), copied)

    def test_install_refuses_arm_binary_for_x86_before_stopping(self):
        rc, lines = self.tool("install", LABEL, FAKE_ARCH="x86_64", GALE_X86_OUT=self.pi)
        self.assertEqual(rc, 2)
        self.assertIn("is not an x86-64 ELF", lines[-1])
        self.assertEqual(self.calls(), [self.SSH + [ALIAS, sc.SCAN_ARCH_PROBE]])

    def test_install_runs_these_steps_with_the_host_literal(self):
        rc, lines = self.tool("install", LABEL)
        self.assertEqual(rc, 0, lines)
        calls = self.calls()
        self.assertEqual(calls, [
            self.SSH + [ALIAS, sc.SCAN_ARCH_PROBE],
            self.SSH + [ALIAS, ts.STOP],
            self.SSH + [ALIAS, ts.PREP],
            ["scp", "-q", "-p", *self.SSH[1:], os.path.join(self.pi, "ale-scan"),
             os.path.join(REPO, "plans", "amateur", "hfn-rtlsdr"), RUN_SH,
             ts.LOG_WRITER, os.path.join(REPO, "deploy", "tester-scan", "view.py"), f"{ALIAS}:ale-scan/"],
            self.SSH + [ALIAS, ts.CRON],
            self.SSH + [ALIAS, ts.START],
        ])
        for c in calls:
            self.assertEqual(sum(a == ALIAS or a.startswith(ALIAS + ":") for a in c), 1, c)
            self.assertFalse([a for a in c[-1:] if ALIAS in a and c[0] == "ssh"], c)  # not inside a remote command
        self.assertEqual(lines, [f"{LABEL}: not installed",
                                 f"{LABEL}: copied ale-scan, hfn-rtlsdr, run.sh, rotate_log.py and view.py to ~/ale-scan",
                                 f"{LABEL}: crontab @reboot line set",
                                 f"{LABEL}: started; the page is http://<the station's LAN address>:8731/ or "
                                 "http://<hostname>.local:8731/ from the tester's home network, "
                                 "http://127.0.0.1:8731/ on the station"])
        d = os.path.join(self.home, "ale-scan")
        self.assertEqual(sorted(x for x in os.listdir(d) if not x.endswith((".log", ".lock"))),
                         ["ale-scan", "hfn-rtlsdr", "rotate_log.py", "run.sh", "view.py"])
        for x in ("run.sh", "ale-scan"):
            self.assertTrue(os.access(os.path.join(d, x), os.X_OK), x)
        self.assertEqual(self.crontab(), ts.CRON_LINE + "\n")
        self.assertEqual(ts.CRON_LINE, "@reboot $HOME/ale-scan/run.sh >/dev/null 2>&1")
        self.assertTrue(holders(self.home))
        self.wait_for(lambda: os.path.exists(os.path.join(self.home, "page-started")), "the page was not started")
        self.wait_for(lambda: "run.sh: ale-scan starting" in self.scan_log(), "run.sh logged no start")

    def test_install_again_stops_the_running_scanner_and_keeps_the_crontab(self):
        self.assertEqual(self.tool("install", LABEL)[0], 0)
        before = holders(self.home)
        self.assertTrue(before)
        rc, lines = self.tool("install", LABEL)
        self.assertEqual(rc, 0, lines)
        self.assertEqual(lines[0], f"{LABEL}: stopped the running scanner")
        self.assertEqual(lines[2], f"{LABEL}: crontab @reboot line kept")
        self.assertEqual(self.crontab(), ts.CRON_LINE + "\n")
        after = holders(self.home)
        self.assertTrue(after)
        self.assertFalse(before & after)
        self.assertIn("run.sh: stopped", self.scan_log())

    def test_crontab_keeps_other_lines_and_replaces_an_older_runner_line(self):
        os.makedirs(os.path.join(self.home, "ale-scan"))
        other = "MAILTO=\"\"\n0 * * * * echo hourly\n"
        write(os.path.join(self.home, ".fake-crontab"), other + "@reboot /home/marscom/ale-scan/run.sh\n")
        self.assertEqual(self.tool("install", LABEL)[0], 0)
        self.assertEqual(self.crontab(), other + ts.CRON_LINE + "\n")
        rc, lines = self.tool("install", LABEL)
        self.assertEqual(lines[2], f"{LABEL}: crontab @reboot line kept")
        self.assertEqual(self.crontab(), other + ts.CRON_LINE + "\n")
        # the line twice is put right to once
        write(os.path.join(self.home, ".fake-crontab"), other + ts.CRON_LINE + "\n" + ts.CRON_LINE + "\n")
        rc, lines = self.tool("install", LABEL)
        self.assertEqual(lines[2], f"{LABEL}: crontab @reboot line set")
        self.assertEqual(self.crontab(), other + ts.CRON_LINE + "\n")

    def test_stop_ends_runner_page_and_scanner_and_start_brings_them_back(self):
        self.assertEqual(self.tool("install", LABEL)[0], 0)
        self.wait_for(lambda: os.path.exists(os.path.join(self.home, "page-started")), "the page was not started")
        self.assertEqual(self.tool("stop", LABEL), (0, [f"{LABEL}: stopped"]))
        self.assertEqual(holders(self.home), set())
        self.assertRegex(self.scan_log().splitlines()[-1], r"^\S+Z run\.sh: stopped$")
        self.assertEqual(self.tool("stop", LABEL), (0, [f"{LABEL}: not running"]))
        os.unlink(os.path.join(self.home, "page-started"))
        self.assertEqual(self.tool("start", LABEL), (0, [f"{LABEL}: started"]))
        self.assertEqual(self.tool("start", LABEL), (0, [f"{LABEL}: already running"]))
        self.wait_for(lambda: os.path.exists(os.path.join(self.home, "page-started")), "the page was not restarted")

    def test_stop_ends_a_runner_started_by_hand_too(self):
        """The runner Tyr installed by hand before this tool: no process group of its own, found by the lock."""
        self.assertEqual(self.tool("install", LABEL)[0], 0)
        self.assertEqual(self.tool("stop", LABEL)[0], 0)
        d = os.path.join(self.home, "ale-scan")
        write(os.path.join(d, "run.sh"), HAND_RUNNER, 0o755)
        p = subprocess.Popen(["bash", "-c", "./run.sh"], cwd=d, env=dict(os.environ, **self.env, HOME=self.home),
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.wait_for(lambda: holders(self.home), "the old runner did not take its lock")
        self.assertEqual(self.tool("stop", LABEL), (0, [f"{LABEL}: stopped"]))
        self.assertEqual(holders(self.home), set())
        p.wait(timeout=10)

    def test_status_prints_no_log_line(self):
        self.assertEqual(self.tool("status", LABEL), (0, [f"{LABEL}: installed no"]))
        self.assertEqual(self.tool("install", LABEL)[0], 0)
        with open(os.path.join(self.home, "ale-scan", "ale-scan.log"), "a") as f:
            f.write('{"type": "TIS", "chars": "NOCALL"}\n')
        size = os.path.getsize(os.path.join(self.home, "ale-scan", "ale-scan.log"))
        rc, lines = self.tool("status", LABEL)
        self.assertEqual(rc, 0)
        self.assertEqual(lines[:2], [f"{LABEL}: installed yes", f"{LABEL}: running yes"])
        self.assertRegex(lines[2], rf"^{LABEL}: scanner (yes|no)$")  # the AArch64 stand-in cannot run here
        self.assertRegex(lines[3], rf"^{LABEL}: log \d+ bytes$")
        self.assertGreaterEqual(int(lines[3].split()[2]), size)
        self.assertEqual(lines[4], f"{LABEL}: page /healthz ok")
        self.assertNotIn("NOCALL", "\n".join(lines))
        self.assertEqual(self.tool("status", LABEL, FAKE_PAGE_DOWN="1")[1][4], f"{LABEL}: page /healthz unreachable")
        self.tool("stop", LABEL)
        self.assertEqual(self.tool("status", LABEL)[1][1], f"{LABEL}: running no")

    def test_refusals_before_any_remote_change(self):
        os.unlink(os.path.join(self.pi, "ale-scan"))
        rc, lines = self.tool("install", LABEL)
        self.assertEqual(rc, 2)
        self.assertIn("build it with tools/build_pi_scan.sh", lines[0])
        shutil.copy("/bin/true", os.path.join(self.pi, "ale-scan"))
        self.assertIn("is not an AArch64 ELF", self.tool("install", LABEL)[1][0])
        quiet = lambda _: None  # noqa: E731
        aarch64_elf(os.path.join(self.pi, "ale-scan"))
        sc.cmd_set(self.root, LABEL, "receiver.kind", "rsp2", out=quiet)
        self.assertIn("not rtl-sdr", self.tool("install", LABEL)[1][0])
        sc.cmd_set(self.root, LABEL, "receiver.kind", "rtl-sdr", out=quiet)
        sc.cmd_set(self.root, LABEL, "access.ssh_host", "unknown", out=quiet)
        for cmd in ("install", "status", "stop", "start"):
            rc, lines = self.tool(cmd, LABEL)
            self.assertEqual(rc, 2)
            self.assertIn("access.ssh_host is unknown", lines[0])
        self.assertEqual(self.tool("status", "no-such")[0], 2)
        self.assertEqual(self.calls(), [self.SSH + [ALIAS, sc.SCAN_ARCH_PROBE]] * 2)

    def test_unreachable_is_refused(self):
        for cmd in ("install", "status", "stop", "start"):
            rc, lines = self.tool(cmd, LABEL, FAKE_FAIL="unreachable")
            self.assertEqual(rc, 2, cmd)
            self.assertIn("cannot be reached over ssh (exit 255)", lines[-1])
            self.assertNotIn(ALIAS, "\n".join(lines))

    def test_start_when_not_installed_is_refused(self):
        rc, lines = self.tool("start", LABEL)
        self.assertEqual((rc, lines), (2, ["refused: the long-running scanner is not installed on the station"]))


class Host(unittest.TestCase):
    def test_the_host_is_one_literal_argv_element(self):
        self.assertEqual(ts.ssh_argv(ALIAS, "true")[-2:], [ALIAS, "true"])
        self.assertEqual(ts.scp_argv(ALIAS, ["a"])[-1], f"{ALIAS}:ale-scan/")
        for bad in ("a b", "$(touch x)", "`id`", "192.0.2.5", "-oProxyCommand=x", "host;rm", "user@host", "",
                    "Host", "h", "a" * 64, "~", "${HOME}"):
            with self.assertRaises(sc.Refused, msg=bad):
                ts.ssh_argv(bad, "true")
            with self.assertRaises(sc.Refused, msg=bad):
                ts.scp_argv(bad, ["a"])

    def test_remote_commands_name_no_host(self):
        for cmd in (ts.STOP, ts.START, ts.PREP, ts.CRON, ts.STATUS):
            self.assertNotIn(ALIAS, cmd)
            self.assertNotRegex(cmd, r"\bsudo\b")
            self.assertLessEqual(set(re.findall(r"\b\d{1,3}(?:\.\d{1,3}){3}\b", cmd)), {"127.0.0.1"})


class Runner(unittest.TestCase):
    def test_rotates_while_the_scanner_is_still_running(self):
        with tempfile.TemporaryDirectory() as home:
            scan = os.path.join(home, "ale-scan")
            os.mkdir(scan)
            shutil.copy(RUN_SH, scan)
            logger = os.path.join(REPO, "deploy", "tester-scan", "rotate_log.py")
            shutil.copy(logger, scan)
            write(os.path.join(scan, "view.py"), "import time; time.sleep(30)\n")
            write(os.path.join(scan, "ale-scan"),
                  "#!/bin/sh\nprintf '%2048s\\n' bench-frame\nprintf '%s\\n' still-scanning\nexec sleep 30\n",
                  0o755)
            log = os.path.join(scan, "ale-scan.log")
            with open(log, "wb") as f:
                f.truncate(50 * 1024 * 1024 - 1024)
            with subprocess.Popen([os.path.join(scan, "run.sh")], env={**os.environ, "HOME": home},
                                  start_new_session=True, stdout=subprocess.DEVNULL,
                                  stderr=subprocess.DEVNULL) as proc:
                try:
                    deadline = time.monotonic() + 5
                    while time.monotonic() < deadline:
                        if os.path.isfile(log + ".1") and "still-scanning" in view.tail(log):
                            break
                        time.sleep(0.05)
                    self.assertTrue(os.path.isfile(log + ".1"), "no rotation during the live scan")
                    self.assertIn("still-scanning", view.tail(log))
                    self.assertEqual(view.LogState(log).update()[0][1], "ale-scan starting")
                    self.assertLessEqual(os.path.getsize(log), 50 * 1024 * 1024)
                    self.assertLessEqual(os.path.getsize(log + ".1"), 50 * 1024 * 1024)
                    self.assertIsNone(proc.poll())
                finally:
                    os.killpg(proc.pid, signal.SIGTERM)
                    proc.wait(timeout=5)
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline and not any("run.sh: stopped" in line for line in view.tail(log)):
                time.sleep(0.05)
            self.assertTrue(any("run.sh: stopped" in line for line in view.tail(log)))

    def test_bash_parses_it(self):
        p = subprocess.run(["bash", "-n", RUN_SH], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)

    def test_shellcheck_is_clean(self):
        if not shutil.which("shellcheck"):
            self.skipTest("shellcheck not installed")
        p = subprocess.run(["shellcheck", "-s", "bash", RUN_SH], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)

    def test_it_is_executable_and_runs_the_hfn_plan_on_the_rtl_sdr(self):
        self.assertTrue(os.access(RUN_SH, os.X_OK))
        text = read(RUN_SH)
        self.assertIn("./ale-scan --source rtlsdr --plan hfn-rtlsdr >&8 2>&1 &", text)
        self.assertIn("python3 -I view.py", text)
        self.assertIn("flock -n 9 || exit 0", text)


if __name__ == "__main__":
    unittest.main()
