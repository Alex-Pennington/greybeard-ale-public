#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""The tester's own page: what the long-running scanner on this Pi is doing (Tyr, Alex 2026-12-05).

  python3 -I view.py

run.sh starts it, as marscom, in ~/ale-scan. The Pi is headless, so the page is open to the tester's home LAN (Alex,
2026-12-07): http://<the Pi's LAN address>:8731/ or http://<hostname>.local:8731/ from any machine on his home
network, and http://127.0.0.1:8731/ on the Pi itself. It takes no arguments. Standard library only.

  Listens on 0.0.0.0:8731, every IPv4 address of the Pi, so a new DHCP lease needs no restart.
  Clients: only loopback 127.0.0.0/8, the private LANs 10.0.0.0/8, 172.16.0.0/12 and 192.168.0.0/16, and link-local
            169.254.0.0/16. Every other client, the marscom tunnel's 100.64.0.0/10 included, has its connection
            closed before its request is read.
  Host:     must be <name>:8731, where <name> is 127.0.0.1, localhost, this Pi's hostname, <hostname>.local, or an
            IPv4 address of this Pi (case-insensitive), read again on every request; anything else is 404. This keeps
            a page from another site out through DNS rebinding.

  GET /         one page, refreshed by a meta refresh every 10 s, no script and nothing loaded from elsewhere:
                whether ale-scan is running and since when (from run.sh's own lines in ale-scan.log), the newest
                WWV or clock line ale-scan wrote, and the log's last 40 lines, HTML-escaped.
  GET /healthz  "ok".
Anything else is 404. It reads only ale-scan.log beside this file, and /proc/net/fib_trie for this Pi's addresses; it
writes nothing and takes no path from a request.

Deployed by tools/tester_scan.py from deploy/tester-scan/view.py.
"""
import html
import http.server
import ipaddress
import os
import re
import socket
import sys
import threading

HOST = "0.0.0.0"
TEST_HOST = "127.0.0.1"  # the tests bind loopback only
PORT = 8731
HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(HERE, "ale-scan.log")
TAIL_LINES = 40
TAIL_MAX_BYTES = 1 << 20
REFRESH_S = 10
TITLE = "MARSCOM: your station"
SCANNING = "Your station is scanning HFN"
STOPPED = "Your station's scanner is stopped"
FIB_TRIE = "/proc/net/fib_trie"
TUNNEL = ipaddress.IPv4Network("100.64.0.0/10")  # the marscom WireGuard tunnel's range (CGNAT), never served
LANS = tuple(ipaddress.IPv4Network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))

# run.sh's own lines: "<UTC> run.sh: ale-scan starting", "... ale-scan exited N; restarting in 30 s", "... stopped"
RUNNER_RE = re.compile(rb"^(\S+) run\.sh: (ale-scan starting|ale-scan exited -?\d+; restarting in 30 s|stopped)$")
# ale-scan's own lines about WWV and the clock; its words are JSON on stdout and never start with "ale-scan: "
WWV_RE = re.compile(rb"^ale-scan: .*(?:\bWWV\b|\bwwv\b|\bclock\b)")


def check_address(host):
    """The address this page binds: 0.0.0.0. The tests bind 127.0.0.1; any other is refused."""
    if host not in (HOST, TEST_HOST):
        raise ValueError(f"view.py binds {HOST} only, not {host!r}")
    return host


def client_allowed(addr):
    """True for a client on loopback (127/8), a private LAN (10/8, 172.16/12, 192.168/16) or link-local (169.254/16);
    False for any other address, the tunnel's 100.64.0.0/10 among them, and for anything that is not IPv4."""
    try:
        ip = ipaddress.IPv4Address(addr)
    except ValueError:
        return False
    if ip in TUNNEL:
        return False
    return ip.is_loopback or ip.is_link_local or (ip.is_private and any(ip in n for n in LANS))


def parse_fib_trie(text):
    """This machine's own IPv4 addresses: every "/32 host LOCAL" entry in /proc/net/fib_trie's text."""
    out, last = set(), None
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("|-- "):
            last = line[4:]
        elif line.startswith("/32 host LOCAL") and last is not None:
            out.add(last)
    return out


def local_addresses(path=FIB_TRIE):
    """This machine's IPv4 addresses now, read from /proc/net/fib_trie; an unreadable file gives none."""
    try:
        with open(path, encoding="ascii", errors="replace") as f:
            return parse_fib_trie(f.read())
    except OSError:
        return set()


def host_allowed(host, hostname, addresses):
    """True when the Host header is <name>:8731 and <name> (case-insensitive) is 127.0.0.1, localhost, hostname,
    <hostname>.local or one of addresses (this machine's IPv4 addresses). Anything else is False."""
    name, sep, port = (host or "").rpartition(":")
    if not sep or port != str(PORT):
        return False
    name = name.lower()
    names = {"127.0.0.1", "localhost"}
    hostname = (hostname or "").lower()
    if hostname:
        names |= {hostname, hostname + ".local"}
    if name in names:
        return True
    try:
        ip = ipaddress.IPv4Address(name)
    except ValueError:
        return False
    return str(ip) == name and name in addresses


class LogState:
    """The newest run.sh line and the newest WWV line in ale-scan.log, read once and then only as the log grows. A
    new file (run.sh moved the old one to ale-scan.log.1) or a shorter one is read again from its start."""

    def __init__(self, path):
        self.path = path
        self.lock = threading.Lock()
        self.ino = None
        self.pos = 0
        self.runner = None
        self.wwv = None

    def update(self):
        with self.lock:
            try:
                st = os.stat(self.path)
            except OSError:
                self.ino, self.pos, self.runner, self.wwv = None, 0, None, None
                return self.runner, self.wwv
            if st.st_ino != self.ino or st.st_size < self.pos:
                self.ino, self.pos, self.runner, self.wwv = st.st_ino, 0, None, None
            try:
                with open(self.path, "rb") as f:
                    f.seek(self.pos)
                    while True:
                        line = f.readline()
                        if not line.endswith(b"\n"):
                            break  # a partial last line is read when it is whole
                        self.pos += len(line)
                        line = line.rstrip(b"\r\n")
                        m = RUNNER_RE.match(line)
                        if m:
                            self.runner = (m.group(1).decode("ascii", "replace"), m.group(2).decode("ascii", "replace"))
                        elif WWV_RE.match(line):
                            self.wwv = line.decode("utf-8", "replace")
            except OSError:
                pass
            return self.runner, self.wwv


def tail(path, n=TAIL_LINES, limit=TAIL_MAX_BYTES):
    """The last n lines of path, as text; at most `limit` bytes from its end are read."""
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            end = f.tell()
            start, data = end, b""
            while start > 0 and data.count(b"\n") <= n and end - start < limit:
                step = min(8192, start, limit - (end - start))
                start -= step
                f.seek(start)
                data = f.read(step) + data
    except OSError:
        return []
    lines = data.decode("utf-8", "replace").splitlines()
    if start > 0 and lines:
        lines = lines[1:]  # the first may be cut
    return lines[-n:]


def page(runner, wwv, lines):
    """The page, as text. Every value from the log is escaped."""
    e = html.escape
    running = runner is not None and runner[1] == "ale-scan starting"
    out = ["<!DOCTYPE html>", '<html lang="en">', "<head>", '<meta charset="utf-8">',
           f'<meta http-equiv="refresh" content="{REFRESH_S}">', f"<title>{e(TITLE)}</title>",
           "<style>body{font-family:sans-serif;margin:1em}pre{white-space:pre-wrap;word-break:break-all}</style>",
           "</head>", "<body>", f"<h1>{e(SCANNING if running else STOPPED)}</h1>"]
    if runner is not None:
        out.append(f"<p>Since {e(runner[0])}.</p>")
    out.append("<h2>WWV clock</h2>")
    out.append(f"<p>{e(wwv)}</p>" if wwv else "<p>No WWV clock line yet.</p>")
    out.append(f"<h2>Scanner log, last {TAIL_LINES} lines</h2>")
    out.append("<pre>" + "\n".join(e(x) for x in lines) + "</pre>" if lines else "<p>No log yet.</p>")
    out += ["</body>", "</html>", ""]
    return "\n".join(out)


class Handler(http.server.BaseHTTPRequestHandler):
    server_version = "marscom-view"
    sys_version = ""
    timeout = 10
    state = None  # a LogState, set by make_server

    def log_message(self, fmt, *args):
        pass  # a request line names nothing worth keeping

    def send(self, code, body, ctype):
        data = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def not_found(self):
        self.send(404, "not found\n", "text/plain; charset=utf-8")

    def __getattr__(self, name):
        if name.startswith("do_"):
            return self.not_found  # every other method: 404, never 501
        raise AttributeError(name)

    def do_GET(self):
        if not host_allowed(self.headers.get("Host", ""), socket.gethostname(), local_addresses()):
            return self.not_found()
        if self.path == "/healthz":
            return self.send(200, "ok\n", "text/plain; charset=utf-8")
        if self.path == "/":
            runner, wwv = self.state.update()
            return self.send(200, page(runner, wwv, tail(self.state.path)), "text/html; charset=utf-8")
        return self.not_found()


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def verify_request(self, request, client_address):
        """A client off loopback and the private LANs has its connection closed before its request is read."""
        return client_allowed(client_address[0])


def make_server(host=HOST, port=PORT, log=LOG):
    """The server, bound to 0.0.0.0 (the tests give 127.0.0.1) and nothing else. port is PORT; the tests give 0."""
    check_address(host)
    handler = type("BoundHandler", (Handler,), {"state": LogState(log)})
    srv = Server((host, port), handler)
    if srv.server_address[0] != host:
        srv.server_close()
        raise ValueError(f"view.py bound {srv.server_address[0]!r}, not {host}")
    return srv


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv:
        sys.stderr.write("view.py takes no arguments: it serves %s:%d to loopback and the private LAN only\n"
                         % (HOST, PORT))
        return 2
    srv = make_server()
    try:
        srv.serve_forever()
    finally:
        srv.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
