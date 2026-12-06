#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""The tester's own page: what the long-running scanner on this Pi is doing (Tyr, Alex 2026-12-05).

  python3 -I view.py

run.sh starts it, as marscom, in ~/ale-scan. It serves http://127.0.0.1:8731/ to the Pi's own browser and binds
127.0.0.1 only; it refuses any other address and takes no arguments. Standard library only.

  GET /         one page, refreshed by a meta refresh every 10 s, no script and nothing loaded from elsewhere:
                whether ale-scan is running and since when (from run.sh's own lines in ale-scan.log), the newest
                WWV or clock line ale-scan wrote, and the log's last 40 lines, HTML-escaped.
  GET /healthz  "ok".
Anything else is 404, and so is a request whose Host is not this page's own address. It reads only ale-scan.log
beside this file; it writes nothing and takes no path from a request.

Deployed by tools/tester_scan.py from deploy/tester-scan/view.py.
"""
import html
import http.server
import os
import re
import sys
import threading

HOST = "127.0.0.1"
PORT = 8731
HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(HERE, "ale-scan.log")
TAIL_LINES = 40
TAIL_MAX_BYTES = 1 << 20
REFRESH_S = 10
TITLE = "MARSCOM: your station"
SCANNING = "Your station is scanning HFN"
STOPPED = "Your station's scanner is stopped"
HOSTS = {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}

# run.sh's own lines: "<UTC> run.sh: ale-scan starting", "... ale-scan exited N; restarting in 30 s", "... stopped"
RUNNER_RE = re.compile(rb"^(\S+) run\.sh: (ale-scan starting|ale-scan exited -?\d+; restarting in 30 s|stopped)$")
# ale-scan's own lines about WWV and the clock; its words are JSON on stdout and never start with "ale-scan: "
WWV_RE = re.compile(rb"^ale-scan: .*(?:\bWWV\b|\bwwv\b|\bclock\b)")


def check_address(host):
    """The one address this page binds: 127.0.0.1. Any other is refused."""
    if host != HOST:
        raise ValueError(f"view.py binds {HOST} only, not {host!r}")
    return host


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
        if self.headers.get("Host", "") not in HOSTS:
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


def make_server(host=HOST, port=PORT, log=LOG):
    """The server, bound to 127.0.0.1 and nothing else. port is PORT; the tests give 0."""
    check_address(host)
    handler = type("BoundHandler", (Handler,), {"state": LogState(log)})
    srv = Server((host, port), handler)
    if srv.server_address[0] != HOST:
        srv.server_close()
        raise ValueError(f"view.py bound {srv.server_address[0]!r}, not {HOST}")
    return srv


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv:
        sys.stderr.write("view.py takes no arguments: it serves http://%s:%d/ only\n" % (HOST, PORT))
        return 2
    srv = make_server()
    try:
        srv.serve_forever()
    finally:
        srv.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
