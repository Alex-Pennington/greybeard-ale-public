#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""The pre-deploy rehearsal of roadmap #18 stage 1: the real core and the real station controller
agree over STANAG 5066 SIS, on one host, with no radio (docs/station-controller.md, "The interface
to the networking controller" and "The send sequence"; decisions D11 and D13).

  python3 -I -m unittest discover -s tests -p test_rehearse_sis.py -v
  scripts/rehearse_sis.sh --core-repo DIR      builds the two programs below, then runs this

What is real: appliance-core (the message core, phoenix_nest_mars src/appliance-core), started
with the arguments scripts/install_core.sh's launcher gives it; tools/gale_rx.py, the station
controller; tools/gale_key.py, the PTT gate; tools/gale_tx.py with its m110a_tx_file backend; the
service table plans/services/amateur.json and the radio table plans/radios.json; the peer checks
on both sockets. Each of the three programs runs in a transient unit of this user's systemd
manager (systemd-run --user), so each has a control group of its own: the controller's core-unit
and gale-key's controller-unit name those units, and nothing about a peer is faked. On a station
the units are the system manager's; tests/test_install_core.py says what that difference is.

What is not: the radio is the FT-897D's CAT side on a pty (FakeFT897, tests/test_gale_rx.py), the
PTT port is a plain file that records each change of a line, and arecord and aplay are the fakes
of tests/test_gale_rx.py and tests/test_gale_key.py. The controller and gale-key run with
--test-fakes for those four things, and so that the tables and gale-key's markers may be this
user's and not root's; the core runs with --services-unlocked for the same reason. Each Python
program runs under the tests' device guard, which refuses every open of a real serial port or
sound device. Nothing here opens a device, keys anything or reaches another host.

The stand is started, set up through the core's API as the kiosk would (the call, the PTT line,
one channel, one station in the book), and then restarted in the installer's order: gale-rx,
gale-key, the core (docs/station-controller.md, "The restart order"). The order matters, and the
two other orders were tried on this stand (2026-11-27): a controller that starts while gale-key
does not answer has its first tune deferred by the keyed guard until the schedule's next tune
point (docs/rx-scheduler.md, "The keyed guard"), so it names no channel and the core's y is
refused, "no channel for service"; a gale-key that starts while the controller does not run
takes no order until it is restarted, and every send is rejected with its sentence. Then:

  1. the controller serves SIS to the core's unit, and the core binds SAP 13 on sis-amateur.sock;
  2. a message sent before the station's approvals are there: the core hands it down after the
     y, the controller builds the burst and orders gale-key, gale-key refuses at its marker gate,
     the controller answers S_UNIDATA_REQUEST_REJECTED, and the core marks the message failed
     with gale-key's sentence, read from the controller's status.last;
  3. EMCON on: the core's y is refused, nothing is handed down, and the message stays written;
  4. with the approvals there: the same send is keyed. The burst in the controller's spool is the
     WAV gale-tx builds from the core's frame, gale-key asserts the fake PTT line for it, the
     controller reports local transmission, and the core marks the message sent.

CoreVectors runs everywhere: the core's own SIS byte vectors, read by the controller's codec.

The rest is skipped when the core or gale-tx's backend is not built, or no user systemd manager
answers. scripts/rehearse_sis.sh builds both, into GALE_REHEARSE_BUILD:

  GALE_REHEARSE_BUILD   where the two programs are (default ~/.cache/greybeard-ale/rehearse)
  GALE_REHEARSE_CORE    the appliance-core binary (default BUILD/appliance-core)
  GALE_M110A_TX_FILE    gale-tx's 110A backend (default BUILD/m110a_tx_file)
  GALE_REHEARSE_REPORT  where the evidence lines are also written (default: printed only)
  GALE_REHEARSE_KEEP    set: the stand's directory, under TMPDIR, is left for reading

The call and the dial are made-up test values (tests/test_gale_key.py: N0CALL, and a dial inside
the 20 m data segment that is no one's channel).
"""
import hashlib
import json
import os
import pathlib
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from station_fixture import example_tree  # noqa: E402
EXAMPLE = example_tree()
REPO = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(REPO, "tools"))
sys.path.insert(0, HERE)

import gale_key  # noqa: E402
import sis  # noqa: E402
from test_gale_key import FAKE_APLAY, GUARD as KEY_GUARD  # noqa: E402
from test_gale_rx import FAKE_ARECORD, GUARD as RX_GUARD, FakeFT897, ask_unix, write  # noqa: E402

BUILD = os.environ.get("GALE_REHEARSE_BUILD") or os.path.expanduser("~/.cache/greybeard-ale/rehearse")
CORE = os.environ.get("GALE_REHEARSE_CORE") or os.path.join(BUILD, "appliance-core")
TX_FILE = os.environ.get("GALE_M110A_TX_FILE") or os.path.join(BUILD, "m110a_tx_file")
SERVICE = "amateur"
CALL = "N0CALL"  # the placeholder call of tests/test_gale_key.py
FAR = "FARAM"  # a made-up station in the book
CHANNEL = "TEST2B"
DIAL_KHZ = 14_070  # made up: tests/test_gale_key.py DATA_FREQ, inside the 20 m data segment
UNIX_PATH_MAX = 107


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def sha256_file(path):
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


def jsonl(path):
    try:
        return [json.loads(x) for x in pathlib.Path(path).read_text().splitlines() if x.strip()]
    except OSError:
        return []


class SpoolWatch:
    """Reads each burst WAV while it is in the controller's spool, and keeps its sha256 by name.
    Nothing but the order itself carries the sha256 the controller names, and no log has it, so
    the WAV gale-key is ordered to key is hashed here, between its build and its removal. A read
    counts only when the next one, 50 ms later, gives the same bytes."""

    def __init__(self, spool):
        self.spool, self.seen, self._stop, self._prev = spool, {}, False, {}
        self.t = threading.Thread(target=self._run, daemon=True)
        self.t.start()

    def _run(self):
        while not self._stop:
            for f in pathlib.Path(self.spool).glob("sis-*.wav"):
                try:
                    digest = hashlib.sha256(f.read_bytes()).hexdigest()
                except OSError:
                    continue
                if self._prev.get(f.name) == digest:
                    self.seen[f.name] = digest
                self._prev[f.name] = digest
            time.sleep(0.05)

    def close(self):
        self._stop = True
        self.t.join(2)


class CoreVectors(unittest.TestCase):
    """The core's SIS primitives, byte for byte as its own test gives them (phoenix_nest_mars
    src/appliance-core/tests/test_sis_controller.cpp at 06e936a, "the codec against Annex A v1.2"),
    read by the controller's codec, tools/sis.py. That the core reads the controller's answers is
    the rehearsal's to show: a confirm makes its message sent, and a reject failed."""

    def decode(self, hexed):
        r = sis.FrameReader()
        r.feed(bytes.fromhex(hexed))
        body = r.next()
        self.assertEqual((r.skipped, bytes(r.buf)), (0, b""))
        return sis.decode(body)

    def test_the_bind_the_core_sends(self):
        p = self.decode("90eb00000401d02000")
        self.assertEqual((p["type"], p["sap"], p["rank"]), (sis.S_BIND_REQUEST, 13, 0))
        self.assertEqual((p["st"]["tx_mode"], p["st"]["confirm"], p["st"]["retx"]), (sis.TX_NON_ARQ, 0, 0))

    def test_the_request_the_core_sends(self):
        # Priority 15 on SAP 13, the all-stations group address, non-ARQ, 600 s to live, "AB".
        p = self.decode("90eb00000e" "14" "fd" "ffffffff" "20" "00012c" "0002" "4142")
        self.assertEqual((p["type"], p["priority"], p["dest_sap"], p["dest_addr"]),
                         (sis.S_UNIDATA_REQUEST, 15, 13, 0xFFFFFFFF))
        self.assertEqual((p["st"]["tx_mode"], p["st"]["confirm"]), (sis.TX_NON_ARQ, 0))
        self.assertEqual((p["ttl"] * sis.TTL_UNIT_S, p["updu"]), (600, b"AB"))


class Rehearsal(unittest.TestCase):
    maxDiff = None
    evidence = []

    # ---- the stand ------------------------------------------------------------------------------
    @classmethod
    def setUpClass(cls):
        cls.run_bin, cls.ctl_bin = shutil.which("systemd-run"), shutil.which("systemctl")
        if not os.access(CORE, os.X_OK):
            raise unittest.SkipTest(f"no core binary at {CORE} (GALE_REHEARSE_CORE; scripts/rehearse_sis.sh builds it)")
        if not os.access(TX_FILE, os.X_OK):
            raise unittest.SkipTest(f"no gale-tx backend at {TX_FILE} (GALE_M110A_TX_FILE; scripts/rehearse_sis.sh "
                                    "builds it)")
        if not cls.run_bin or not cls.ctl_bin or subprocess.run(
                [cls.run_bin, "--user", "--collect", "--quiet", "--wait", "true"], capture_output=True,
                timeout=60).returncode != 0:
            raise unittest.SkipTest("no user systemd manager here to give each program a control group of its own")
        cls.units = []
        cls.radio = cls.spool = None
        cls.d = d = tempfile.mkdtemp(prefix="rs.")
        try:
            cls.build_stand(d)
        except BaseException:
            cls.tearDownClass()
            raise

    @classmethod
    def build_stand(cls, d):
        p = lambda *a: os.path.join(d, *a)  # noqa: E731
        cls.p = staticmethod(p)
        cls.run_dir, cls.local = p("run"), p("st", "local")
        cls.ctl_sock, cls.sis_sock = p("run", "control.sock"), p("run", f"sis-{SERVICE}.sock")
        cls.key_sock = p("gk", "key.sock")
        for s in (cls.ctl_sock, cls.sis_sock, cls.key_sock):
            assert len(s) <= UNIX_PATH_MAX, f"{s}: too long for a Unix socket; set TMPDIR to a short directory"
        for sub in ("run", "st/local", "db", "caps", "gk/state", "spool", "priv", "etc/services", "etc/channels", "bin",
                    "sched/net_plans", "asound/CODEC", "asound/FAKECARD"):
            os.makedirs(p(sub))
        os.chmod(p("priv"), 0o700)
        os.chmod(p("run"), 0o700)
        cls.port = free_port()
        tag = f"{os.getpid()}-{cls.port}"
        cls.unit = {k: f"gale-rehearse-{k}-{tag}.service" for k in ("ctl", "key", "core")}

        # The tables, as the installer writes them: the masters, writable by their owner alone.
        for sub in ("etc/services", "etc/channels"):
            os.chmod(p(sub), 0o755)
        for src, dst in ((os.path.join(REPO, "plans", "services", f"{SERVICE}.json"), p("etc/services", f"{SERVICE}.json")),
                         (os.path.join(EXAMPLE, "plans", "radios.json"), p("etc", "radios.json"))):
            shutil.copyfile(src, dst)
            os.chmod(dst, 0o644)
        os.makedirs(p("etc", "radios"), mode=0o755, exist_ok=True)  # the radios' data files, beside the table
        for n in os.listdir(os.path.join(REPO, "plans", "radios")):
            shutil.copyfile(os.path.join(REPO, "plans", "radios", n), p("etc", "radios", n))
            os.chmod(p("etc", "radios", n), 0o644)
        # The service's channel table of record (tools/channels.py): its one channel, by label, with its
        # dial. The core keeps no dial (channel_put takes the name and service only); the controller
        # reads the dial from here.
        write(p("etc/channels", f"{SERVICE}.json"), json.dumps({"version": 1, "service": SERVICE, "channels": [
            {"label": CHANNEL, "dial_hz": DIAL_KHZ * 1000, "mode": "USB"}]}) + "\n", 0o644)
        # The fakes: the sound card's name in a /proc/asound of our own, arecord and aplay.
        write(p("asound/CODEC/id"), "CODEC\n", 0o644)
        write(p("asound/FAKECARD/id"), "FAKECARD\n", 0o644)
        write(p("bin/arecord"), FAKE_ARECORD, 0o755)
        write(p("bin/aplay"), FAKE_APLAY, 0o755)
        write(p("rx_guard.py"), RX_GUARD, 0o644)
        write(p("key_guard.py"), KEY_GUARD, 0o644)
        # A schedule with no net: every slot parks (made up; a station's own schedule is not here).
        write(p("sched/net_schedule.txt"), "# DAY HHMM(Zulu) PLAN MODE -- rehearsal\nMON 0001 local/net_plans/scan.plan scan\n")
        write(p("sched/net_plans/scan.plan"), "# scan plan\nrate 8000000\nbw_khz 7000\ndwell 30\nwindow 7000000 7100000\n")
        # The radio rests on the dial of the service's one channel: the controller reads it as its
        # park, and names it by the channel table.
        cls.radio = FakeFT897(freq=DIAL_KHZ * 1000, mode=0x01)

        # gale-key's host file (scripts/install_gale_key.sh), with the controller's spool as its outbox.
        cls.plan = p("db", f"{CALL}.channels")
        write(p("gk/gale-key.conf"), "".join(f"{k} = {v}\n" for k, v in {
            "ptt-port": p("gk/ptt.fake"), "ptt-line": "rts", "cat-ptt": "off", "audio-card": "FAKECARD",
            "station-dir": p("st"), "state-dir": p("gk/state"), "socket": cls.key_sock,
            "unkey-socket": p("gk/unkey.sock"), "channel-plan": cls.plan, "outbox": p("spool"),
            "core-api": f"127.0.0.1:{cls.port}", "rx-socket": cls.ctl_sock, "controller-unit": cls.unit["ctl"]}.items()),
              0o644)
        pathlib.Path(p("gk/ptt.fake")).touch()
        cls.spool = SpoolWatch(p("spool"))
        # The controller's settings (gale-rx.conf), as scripts/install_rx_sched.sh and install_core.sh
        # leave them: core-unit names the core's unit, and core-cgroup is not set.
        write(p("priv/gale-rx.conf"), "".join(f"{k} = {v}\n" for k, v in {
            "cat-port": cls.radio.path, "cat-baud": "4800", "scu17-serial": "TEST0000", "audio-card": "CODEC",
            "decode": "no", "decode-unit": "none", "schedule-host": "local", "schedule-path": p("sched"),
            "store": p("store"), "terminal": "rehearse", "min-free-gb": "0", "host-conf": p("gk/gale-key.conf"),
            "gale-key-socket": cls.key_sock, "services-dir": p("etc/services"), "channels-dir": p("etc/channels"),
            "radio-table": p("etc/radios.json"),
            "control-socket": cls.ctl_sock, "core-unit": cls.unit["core"], "core-port": str(cls.port)}.items()))

        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "TMPDIR": d, "GALE_M110A_TX_FILE": TX_FILE,
               "GALE_RX_ASOUND": p("asound"), "GALE_RX_ARECORD": p("bin/arecord"), "GALE_RX_WORK": p("work"),
               "FAKE_ARECORD_STATE": p("arecord.state"), "FAKE_ARECORD_LOG": p("arecord.jsonl"),
               "GALE_KEY_ASOUND": p("asound"), "GALE_KEY_APLAY": p("bin/aplay"), "FAKE_APLAY_LOG": p("aplay.jsonl"),
               "FAKE_APLAY_SLEEP": "1.0", "GALE_KEY_TEST_MARKER_UID": str(os.getuid()),
               "GREYBEARD_SERVICES_DIR": p("etc/services"), "GREYBEARD_CHANNELS_DIR": p("etc/channels")}
        cls.env = env
        tools = os.path.join(REPO, "tools")
        cls.rx_argv = [sys.executable, "-I", p("rx_guard.py"), p("rx_guard.jsonl"), os.path.join(tools, "gale_rx.py"),
                       "--private", p("priv"), "--test-fakes"]
        cls.key_argv = [sys.executable, "-I", p("key_guard.py"), p("key_guard.jsonl"), os.path.join(tools, "gale_key.py"),
                        "--serve", "--conf", p("gk/gale-key.conf"), "--test-fakes"]
        # The core, with the arguments scripts/install_core.sh's launcher gives it (FIXED, SIS,
        # --station), from the station's local/ as the launcher's `cd`. Two more, for a test stand
        # only: where the tables are, and that they need not be root's.
        cls.core_argv = [CORE, "--db-dir", p("db"), "--captures", p("caps"), "--outbox", p("db/outbox"),
                         "--api-port", str(cls.port), "--link-socket", p("run/scan.sock"),
                         "--link", "controller", "--controller-socket", cls.ctl_sock, "--controller-sis-dir", cls.run_dir,
                         "--station", CALL, "--services-dir", p("etc/services"), "--services-unlocked"]

        # The stand's first start. gale-rx's schedule copy first, as its unit's first start has it.
        r = subprocess.run(cls.rx_argv + ["refresh-schedule"], env=dict(os.environ, **env), capture_output=True, text=True,
                           timeout=60)
        assert r.returncode == 0, r.stdout + r.stderr
        cls.start_unit("ctl", cls.rx_argv + ["run"], d)
        cls.start_unit("key", cls.key_argv, d)
        cls.start_unit("core", cls.core_argv, cls.local)
        cls.ready("core")
        # The station as the kiosk sets it up: the call, the PTT line, the far station, and the
        # service's one channel, by its label (channel_put takes no dial). The core writes the channel plan.
        for req in ({"cmd": "identity_set", "addresses": CALL}, {"cmd": "settings_set", "key": "ptt-line", "value": "RTS"},
                    {"cmd": "channel_put", "name": CHANNEL, "service": SERVICE},
                    {"cmd": "book_put", "name": FAR, "kind": "station", "service": SERVICE}):
            rep = cls.api(**req)
            assert rep.get("ok"), (req, rep)
        assert os.path.isfile(cls.plan), "the core wrote no channel plan"
        # The installer's restart, in its order (scripts/install_rx_root_gangleri.sh, step 10;
        # docs/station-controller.md, "The restart order"): gale-rx, then gale-key, then the core,
        # each by try-restart and each checked before the next. gale-key is running when gale-rx
        # tunes, so the keyed guard lets the tune through; gale-rx is running when gale-key asks
        # systemd for the controller's control group.
        for kind in ("ctl", "key", "core"):
            r = subprocess.run([cls.ctl_bin, "--user", "try-restart", cls.unit[kind]], capture_output=True, text=True,
                               timeout=120)
            assert r.returncode == 0, r.stdout + r.stderr
            cls.ready(kind)

    @classmethod
    def ready(cls, kind):
        if kind == "ctl":
            cls.wait(lambda: os.path.exists(cls.ctl_sock) and cls.ctl({"cmd": "radio"}).get("ok"), "the controller's radio")
        elif kind == "key":
            cls.wait(lambda: os.path.exists(cls.key_sock) and cls.key({"cmd": "status"}).get("ok"), "gale-key")
        else:
            cls.wait(lambda: cls.api(cmd="status").get("ok"), "the core's API")

    @classmethod
    def start_unit(cls, kind, argv, cwd):
        name = cls.unit[kind]
        log = cls.p(f"{kind}.log")
        r = subprocess.run([cls.run_bin, "--user", "--collect", "--quiet", "--unit=" + name, "--working-directory=" + cwd,
                            "-p", f"StandardOutput=append:{log}", "-p", f"StandardError=append:{log}",
                            *[f"--setenv={k}={v}" for k, v in cls.env.items()], "--", *argv],
                           capture_output=True, text=True, timeout=60)
        assert r.returncode == 0, r.stdout + r.stderr
        cls.units.append(name)

    @classmethod
    def tearDownClass(cls):
        for name in reversed(getattr(cls, "units", [])):
            subprocess.run([cls.ctl_bin, "--user", "stop", name], capture_output=True, timeout=60)
        if getattr(cls, "spool", None):
            cls.spool.close()
        if getattr(cls, "radio", None):
            cls.radio.close()
        if cls.evidence:
            text = "".join(line + "\n" for line in cls.evidence)
            sys.stderr.write("\n---- rehearsal evidence ----\n" + text)
            if os.environ.get("GALE_REHEARSE_REPORT"):
                pathlib.Path(os.environ["GALE_REHEARSE_REPORT"]).write_text(text)
        if getattr(cls, "d", None) and not os.environ.get("GALE_REHEARSE_KEEP"):
            shutil.rmtree(cls.d, ignore_errors=True)

    # ---- asking the three programs ----------------------------------------------------------------
    @classmethod
    def wait(cls, cond, what, timeout=60):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            try:
                if cond():
                    return
            except (OSError, ValueError):
                pass
            time.sleep(0.2)
        logs = "".join(f"\n-- {k}.log --\n" + "".join(pathlib.Path(cls.p(f"{k}.log")).read_text().splitlines(True)[-25:])
                       for k in ("ctl", "key", "core") if os.path.exists(cls.p(f"{k}.log")))
        raise AssertionError(f"timed out waiting for {what}{logs}")

    @classmethod
    def ctl(cls, req):
        return ask_unix(cls.ctl_sock, req)

    @classmethod
    def key(cls, req):
        return ask_unix(cls.key_sock, req)

    @classmethod
    def api(cls, _conn=None, **req):
        """One call of the core's local API (docs/api.md): one JSON object per line, each way. On
        a connection of its own unless _conn is given."""
        s = _conn or socket.create_connection(("127.0.0.1", cls.port), timeout=15)
        try:
            s.sendall(json.dumps(req).encode() + b"\n")
            buf = b""
            while b"\n" not in buf:
                chunk = s.recv(65536)
                if not chunk:
                    break
                buf += chunk
        finally:
            if _conn is None:
                s.close()
        return json.loads(buf.split(b"\n", 1)[0])

    @classmethod
    def note(cls, line):
        cls.evidence.append(line)

    def message(self, mid):
        return self.api(cmd="get", id=mid)["messages"][0]

    def rx_log(self):
        return jsonl(self.p("priv/gale-rx.log"))

    def sends_logged(self, since):
        """The controller's log of its sends from line `since` on: event, ok and result, as logged."""
        return [" ".join([e["event"]] + [f"{k}={e[k]}" for k in ("kind", "ok", "why_code", "why") if k in e])
                for e in self.rx_log()[since:] if e["event"].startswith("send-")]

    def core_lines(self, mid):
        """The core's own log lines for one message, without their time and station."""
        return [ln.split("] ", 1)[-1] for ln in pathlib.Path(self.p("core.log")).read_text().splitlines()
                if f"] {mid}: " in ln]

    def key_log(self):
        return jsonl(self.p("gk/state", gale_key.LOG_NAME))

    def ptt_log(self):
        return jsonl(self.p("gk/ptt.fake"))

    def compose(self, text):
        """The kiosk's send: compose_send of the plain format, then the message to `written`."""
        r = self.api(cmd="compose_send", template="PLAIN", to_station=FAR, text=text, service=SERVICE)
        self.assertTrue(r.get("ok"), r)
        mid = r["id"]
        self.wait(lambda: self.message(mid)["state"] == "written", f"{mid} written")
        return mid

    def frame_sha(self, mid):
        """The sha256 of the frame the core wrote for the message: the U_PDU, whole."""
        frames = sorted(pathlib.Path(self.p("db/outbox")).glob("*.frame"), key=lambda f: f.stat().st_mtime)
        self.assertTrue(frames, "the core wrote no frame")
        return sha256_file(frames[-1]), frames[-1]

    def y(self, mid):
        """The y dialog: key_prepare when it opens, key_confirm on the keyboard y. Both on one
        connection, as the kiosk has it: the core holds the dialog for the connection that
        opened it, and drops it when that connection closes."""
        with socket.create_connection(("127.0.0.1", self.port), timeout=15) as c:
            prep = self.api(c, cmd="key_prepare", msg_id=mid)
            if not prep.get("ok"):
                return prep, None
            time.sleep(0.7)  # the core refuses a y sooner than 0.5 s after the question
            return prep, self.api(c, cmd="key_confirm", prepare_id=prep["prepare_id"], confirm="Y")

    # ---- the rehearsal ----------------------------------------------------------------------------
    def test_1_the_controller_serves_the_core(self):
        # The core holds the channel the controller reads from the plan, in the same service.
        chans = [(c["name"], c["service"]) for c in self.api(cmd="channels_list")["channels"]]
        self.assertEqual(chans, [(CHANNEL, SERVICE)])
        # The controller finds the core's control group (asked again every 10 s) and serves it.
        self.wait(lambda: self.ctl({"cmd": "status"})["sis"] == {"sockets": [SERVICE], "why": ""}, "SIS served to the core")
        peer = [e for e in self.rx_log() if e["event"] == "sis-peer" and e.get("ok")]
        self.assertTrue(peer, "the controller never found the core's control group")
        self.assertTrue(peer[-1]["cgroup"].endswith("/" + self.unit["core"]), peer[0])
        def since_start():
            log = self.rx_log()
            return log[max(i for i, e in enumerate(log) if e["event"] == "start"):]
        self.wait(lambda: any(e["event"] == "sis-bound" and e.get("kind") == "operator" for e in since_start()),
                  "the core's bind of SAP 13")
        self.assertEqual([e for e in self.rx_log() if e["event"] == "sis-refused" and "does not run" in e.get("why", "")], [])
        # gale-key found the controller's control group the same way.
        st = self.key({"cmd": "status"})
        self.assertNotEqual(st.get("controller_cgroup"), "unresolved", st)
        # The controller put the radio on the service's channel, and says so.
        self.wait(lambda: self.ctl({"cmd": "status"})["send_channel"] == {SERVICE: CHANNEL}, "the send channel")
        st = self.ctl({"cmd": "status"})
        ft = next(r for r in st["radios"] if r["radio"] == "ft897d")
        self.assertEqual((ft["radioChannel"], ft["service"]), (CHANNEL, SERVICE))
        self.assertEqual(self.radio.set_modes(), {0x0A}, "DIG by CAT")
        self.note(f"1 controller status.sis: {json.dumps(st['sis'])}; send_channel: {json.dumps(st['send_channel'])}")
        self.note(f"1 controller log: sis-peer ok, cgroup ends /{self.unit['core']}; sis-bound kind=operator "
                  f"(SAP 13 on sis-{SERVICE}.sock)")

    def test_2_before_the_station_approvals_rejected_and_failed(self):
        n_rx, n_key = len(self.rx_log()), len(self.key_log())
        mid = self.compose("REHEARSAL REFUSED")
        sha, _ = self.frame_sha(mid)
        prep, conf = self.y(mid)
        self.assertTrue(prep.get("ok"), prep)
        self.assertTrue(conf.get("ok") and conf.get("asked"), conf)
        self.wait(lambda: self.message(mid)["state"] in ("failed", "sent"), f"{mid} answered")
        # The shipped service table has station_id disabled.
        self.assertEqual({k: prep["confirm"].get(k) for k in ("kind", "service", "channel", "id")},
                         {"kind": "air", "service": SERVICE, "channel": CHANNEL, "id": False})
        m = self.message(mid)
        last = self.ctl({"cmd": "status"})["last"][0]
        self.assertEqual((last["sha256"], last["service"], last["channel"], last["result"]), (sha, SERVICE, CHANNEL, "refused"))
        # gale-key's first marker gate: the PTT line was never confirmed on the bench (a root step).
        self.assertIn("has not been confirmed on the dummy-load bench", last["why"])
        self.assertEqual(m["state"], "failed", m)
        self.assertIn("not keyed: " + last["why"], m["last_error"])
        klog = self.key_log()[n_key:]
        self.assertEqual([r["event"] for r in klog], ["refused", "outbox-result"], klog)
        self.assertEqual((klog[1]["burst"], klog[1]["result"]), (f"sis-{sha[:16]}-{last['send']}.wav", "refused"))
        self.assertFalse([r for r in self.ptt_log() if r.get("ev", "").startswith("assert")], "PTT was asserted")
        self.assertEqual(self.sends_logged(n_rx), ["send-accepted kind=operator ok=True", "send-ordered kind=operator",
                                                   f"send-done kind=operator ok=False why_code=refused why={last['why']}"])
        self.note(f"2 core get {mid}: state={m['state']} last_error={m['last_error']!r}")
        self.note(f"2 core log: {self.core_lines(mid)[-1]}")
        self.note(f"2 core frame sha256: {sha}")
        self.note(f"2 controller status.last[0]: {json.dumps(last)}")
        self.note(f"2 controller log: {'; '.join(self.sends_logged(n_rx))}")
        for r in klog:
            self.note(f"2 gale-key log: {json.dumps(r)}")
        self.note("2 fake PTT line: never asserted")

    def test_3_emcon_on_nothing_is_handed_down(self):
        before = self.ctl({"cmd": "status"})["last"]
        mid = self.compose("REHEARSAL EMCON")
        self.assertTrue(self.api(cmd="emcon", on="Y").get("emcon"))
        try:
            prep, conf = self.y(mid)
            refusal = prep if conf is None else conf
            self.assertFalse(refusal.get("ok") and refusal.get("asked"), refusal)
            time.sleep(2)
            m = self.message(mid)
            self.assertEqual(m["state"], "written", m)
            self.assertEqual(self.ctl({"cmd": "status"})["last"], before, "nothing reached the controller")
        finally:
            self.assertFalse(self.api(cmd="emcon", on="N").get("emcon"))
        self.note(f"3 EMCON on: core {'key_prepare' if conf is None else 'key_confirm'} refused: "
                  f"{refusal.get('error')!r}; core get {mid}: state={m['state']}; controller status.last unchanged")

    def test_4_keyed_confirmed_and_sent(self):
        # The station's approvals, as the root steps leave them (gale-key --confirm-ptt-line,
        # --first-on-air): here this user's files, which gale-key believes under --test-fakes only.
        for name in (gale_key.PTT_CONFIRMED_NAME, gale_key.ON_AIR_NAME):
            gale_key.write_marker(self.p("gk/state", name), {"marker": name, "host": gale_key.host_name(),
                                                             "written": "rehearsal", "ptt": "rts"})
        n_rx, n_key, n_ptt = len(self.rx_log()), len(self.key_log()), len(self.ptt_log())
        mid = self.compose("REHEARSAL ONE")
        sha, frame = self.frame_sha(mid)
        # What gale-tx builds from that frame, built here a second time, as the controller runs it.
        wav = self.p("check.wav")
        r = subprocess.run([sys.executable, "-I", os.path.join(REPO, "tools", "gale_tx.py"), "--waveform", "110a", "--mode",
                            "600S", "--in", str(frame), "--out", wav], env=dict(os.environ, **self.env),
                           capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr)
        prep, conf = self.y(mid)
        self.assertTrue(prep.get("ok"), prep)
        self.assertTrue(conf.get("ok") and conf.get("asked"), conf)
        self.wait(lambda: self.message(mid)["state"] in ("failed", "sent"), f"{mid} answered", timeout=120)
        # The shipped service table has station_id disabled.
        self.assertEqual({k: prep["confirm"].get(k) for k in ("kind", "service", "channel", "id")},
                         {"kind": "air", "service": SERVICE, "channel": CHANNEL, "id": False})
        m = self.message(mid)
        self.assertEqual(m["state"], "sent", m)
        last = self.ctl({"cmd": "status"})["last"][0]
        self.assertEqual(last, {"send": last["send"], "sha256": sha, "service": SERVICE, "channel": CHANNEL,
                                "result": "keyed", "why": ""})
        burst = f"sis-{sha[:16]}-{last['send']}.wav"
        klog = self.key_log()[n_key:]
        self.assertEqual([r["event"] for r in klog], ["key-up", "key-down", "outbox-result"], klog)
        up, down, res = klog
        for r in (up, down):
            self.assertEqual((r["burst"], r["service"], r["channel"], r["kind"], r["control"], r["ptt"]),
                             (burst, SERVICE, CHANNEL, "air", "local", "rts"), r)
        self.assertEqual((down["reason"], down["unkey"], down["exit"], down["id_sent"]), ("played", "sent", 0, False), down)
        self.assertEqual((res["burst"], res["result"]), (burst, "keyed"))
        # The WAV gale-key was ordered to key, hashed while it lay in the spool, is the one gale-tx
        # builds from the core's frame. gale-key keys an order only when its WAV's bytes have the
        # sha256 the order names (tools/gale_key.py, order_sha256; tests/test_gale_key.py, WavSha256).
        self.assertEqual(self.spool.seen.get(burst), sha256_file(wav), sorted(self.spool.seen))
        ptt = [r.get("ev") for r in self.ptt_log()[n_ptt:]]
        self.assertEqual(ptt, ["assert-rts", "clear"])
        played = [r for r in jsonl(self.p("aplay.jsonl")) if "args" in r]
        self.assertEqual(len(played), 1, played)
        self.assertIn(burst[:-4], played[0]["args"][-1])
        self.assertEqual(self.sends_logged(n_rx), ["send-accepted kind=operator ok=True", "send-ordered kind=operator",
                                                   "send-done kind=operator ok=True why_code=keyed"])
        self.wait(lambda: not list(pathlib.Path(self.p("spool")).rglob("sis-*")), "the spool emptied")
        self.note(f"4 core get {mid}: state={m['state']} sends={m.get('sends')}")
        self.note(f"4 core log: {self.core_lines(mid)[-1]}")
        self.note(f"4 core frame sha256: {sha}")
        self.note(f"4 controller status.last[0]: {json.dumps(last)}")
        self.note(f"4 controller log: {'; '.join(self.sends_logged(n_rx))}")
        for r in klog:
            self.note(f"4 gale-key log: {json.dumps(r)}")
        self.note(f"4 burst WAV in the spool, sha256 {self.spool.seen[burst]}: equal to gale-tx 110a 600S of the core's frame")
        self.note(f"4 fake PTT line: {ptt}; fake aplay played {os.path.basename(played[0]['args'][-1])}")
        # No real device was opened by the controller or gale-key.
        self.assertEqual(jsonl(self.p("rx_guard.jsonl")) + jsonl(self.p("key_guard.jsonl")), [])
        self.note("4 device guard: no real serial port or sound device was opened")


if __name__ == "__main__":
    unittest.main()
