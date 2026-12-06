#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests for scripts/install_gale_term.sh against a fake host on this machine.

  python3 -I tests/test_install_gale_term.py

Every run uses --local --root DIR --no-systemctl, with DIR a new directory under the
repo's .tmp/: the host side runs with bash here, every host path (the drop-in under
/etc included) is under DIR, and no systemctl command runs. Nothing is written outside
.tmp/, and the scratch directories are left there for inspection.

The m110a_tx_file build (and the gale-tx check on the host) builds the modem source in this
repo, third_party/m110-modem at HEAD, and runs when cmake and g++ are on PATH. Without them,
that test is skipped and the others use --no-tx.

The Codec2 tests (--codec2-debs) run when GALE_CODEC2_DEBS (default .tmp/codec2-debs) holds
Ubuntu noble's codec2_1.2.0-2build1_amd64.deb and libcodec2-1.2_1.2.0-2build1_amd64.deb
(apt-get download codec2=1.2.0-2build1 libcodec2-1.2=1.2.0-2build1 there). The others use
--no-codec2.

The message core tests (--core) run when a phoenix_nest_mars checkout is there:
GALE_CORE_REPO, default ~/src/phoenix_nest_mars, at GALE_CORE_REF (default HEAD). They
build appliance-core once into .tmp/, then run the installed launcher here, which starts
the core on a free 127.0.0.1 port for a few seconds.

No process a test starts outlives it. Every test class derives from Reaped: after each test,
pass or fail (setUp's failures included), every process of this user whose program, working
directory or arguments lie under a scratch directory the test made (Fake's, and any other it
registers with reap_under) is stopped: SIGTERM to its process group, SIGKILL after 5 s.
tearDownModule sweeps every such directory once more. The fake systemctl starts the core with
default signal dispositions, as systemd does, and its stop ends with SIGKILL too.
"""
import ast
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
SCRIPT = os.path.join(REPO, "scripts", "install_gale_term.sh")
CORE_SCRIPT = os.path.join(REPO, "scripts", "install_core.sh")
TMP = os.path.join(REPO, ".tmp")
HAVE_BUILD = bool(shutil.which("cmake") and shutil.which("g++"))
CORE_REPO = os.environ.get("GALE_CORE_REPO", os.path.expanduser("~/src/phoenix_nest_mars"))
CORE_REF = os.environ.get("GALE_CORE_REF", "HEAD")
TOOLS = ["gale_term.py", "gale_ctl.py", "gale_msg.py", "lqa_db.py", "gale_key.py", "cat_guard.py", "radio_mode.py", "services.py",
         "gale_voice.py"]
C2DEBS = os.environ.get("GALE_CODEC2_DEBS", os.path.join(TMP, "codec2-debs"))
C2VER = "1.2.0-2build1"
C2NAMES = [f"codec2_{C2VER}_amd64.deb", f"libcodec2-1.2_{C2VER}_amd64.deb"]
HAVE_C2 = all(os.path.isfile(os.path.join(C2DEBS, n)) for n in C2NAMES)
C2FILES = {"usr/bin/c2enc", "usr/bin/c2dec", "usr/lib/x86_64-linux-gnu/libcodec2.so.1.2",
           "usr/share/doc/codec2/copyright", "usr/share/doc/libcodec2-1.2/copyright", "SOURCE"}
HOME = os.path.expanduser("~")
DROPIN = "etc/systemd/system/getty@tty1.service.d/gale-term.conf"
UNIT = "etc/systemd/system/appliance-core.service"
WANTS = "etc/systemd/system/multi-user.target.wants/appliance-core.service"
IMAGE_CORE_LAUNCH = os.path.join(REPO, "image", "mkosi.extra", "opt", "greybeard-ale", "libexec",
                                 "appliance-core-launch")
IMAGE_CORE_CONF = os.path.join(REPO, "image", "mkosi.extra", "opt", "greybeard-ale", "share", "appliance.conf")
# Keys both core launchers refuse in the member-editable appliance.conf, with a value for
# each: the programs the core starts, and the transmit route (the core sends only by
# gale-tx's burst WAV).
REFUSED_KEYS = (("tx-cmd", "/bin/true"), ("tx-arg", "--x"), ("advisor", "/bin/true"),
                ("link", "s5066"), ("s5066-peers", "peers.txt"), ("s5066-port", "5066"),
                ("s5066-sap", "3"), ("s5066-ttl", "60"), ("s5066-confirm", "node"),
                ("s5066-broadcast", "each"), ("appa-port", "3000"))
sys.path.insert(0, os.path.join(REPO, "tools"))
import gale_msg  # noqa: E402


def head():
    return subprocess.run(["git", "-C", REPO, "rev-parse", "HEAD"], capture_output=True, text=True,
                          check=True).stdout.strip()


# Every scratch directory made in this process whose processes are stopped after its test
# (Reaped) and at the module's end (tearDownModule).
REAP_BASES = []


def reap_under(base):
    """Register BASE: processes under it are stopped when the current test ends."""
    REAP_BASES.append(base)
    return base


def _ancestors():
    out, pid = set(), os.getpid()
    while pid > 1:
        out.add(pid)
        try:
            with open(f"/proc/{pid}/stat") as fh:
                pid = int(fh.read().rsplit(")", 1)[1].split()[1])
        except (OSError, ValueError, IndexError):
            break
    return out


def processes_under(base):
    """This user's live processes whose program, working directory or any argument lies
    under BASE: {pid: program name}. This process and its ancestors are never included."""
    b = os.path.realpath(base).rstrip("/") + "/"
    uid, skip, out = os.getuid(), _ancestors(), {}
    for d in os.listdir("/proc"):
        if not d.isdigit() or int(d) in skip:
            continue
        try:
            if os.stat(f"/proc/{d}").st_uid != uid:
                continue
            with open(f"/proc/{d}/stat") as fh:
                st = fh.read()
            if st.rsplit(")", 1)[1].split()[0] == "Z":  # a zombie: its parent reaps it
                continue
            hit = False
            for link in ("exe", "cwd"):
                try:
                    hit = hit or (os.readlink(f"/proc/{d}/{link}") + "/").startswith(b)
                except OSError:
                    pass
            if not hit:
                with open(f"/proc/{d}/cmdline", "rb") as fh:
                    argv = fh.read().split(b"\0")
                hit = any(x == b[:-1].encode() or b.encode() in x for x in argv)
            if hit:
                out[int(d)] = st[st.index("(") + 1:st.rindex(")")]
        except (OSError, ValueError, IndexError):
            continue
    return out


def _signal_groups(pids, sig):
    mine = os.getpgrp()
    for pid in pids:
        try:
            pg = os.getpgid(pid)
            if pg == mine:
                os.kill(pid, sig)
            else:
                os.killpg(pg, sig)
        except OSError:
            pass


def stop_processes(base, timeout=5.0):
    """Stop every process under BASE (processes_under): SIGTERM to each one's process group,
    SIGKILL to what is left after TIMEOUT seconds, until none is left (a process may start
    another while it goes: up to 5 rounds). Returns {pid: name} of what it found."""
    found = {}
    for _ in range(5):
        procs = processes_under(base)
        if not procs:
            break
        found.update(procs)
        _signal_groups(procs, signal.SIGTERM)
        end = time.monotonic() + timeout
        while time.monotonic() < end and processes_under(base):
            time.sleep(0.1)
        left = processes_under(base)
        if left:
            _signal_groups(left, signal.SIGKILL)
            end = time.monotonic() + 5
            while time.monotonic() < end and processes_under(base):
                time.sleep(0.1)
    if found:
        sys.stderr.write(f"\n[stopped {len(found)} process(es) under {base}: "
                         f"{', '.join(sorted(set(found.values())))}]\n")
    return found


class Reaped(unittest.TestCase):
    """After each test, pass or fail, stop every process under the scratch directories
    registered during it (Fake's, and reap_under's)."""

    def setUp(self):
        n = len(REAP_BASES)
        self.addCleanup(lambda: [stop_processes(b) for b in REAP_BASES[n:]])
        super().setUp()


def tearDownModule():
    for b in REAP_BASES:
        stop_processes(b)


class Fake:
    """One fake host root and one build directory, under .tmp/."""

    def __init__(self, build=None, data=True):
        os.makedirs(TMP, exist_ok=True)
        self.base = reap_under(tempfile.mkdtemp(prefix="install_gale_term.", dir=TMP))
        self.root = os.path.join(self.base, "root")
        self.build = build or os.path.join(self.base, "build")
        os.makedirs(self.root)
        if data:  # the host's data directory (--dir), there on a real unit
            os.makedirs(self.p("~/greybeard-ale/local"))

    def p(self, rel):
        """A host path under the fake root; rel starts with ~/ or is relative to /."""
        if rel.startswith("~/"):
            rel = os.path.join(HOME, rel[2:]).lstrip("/")
        return os.path.join(self.root, rel)

    def run(self, *args, tx=False, env=None, systemctl=False, codec2=None):
        """systemctl=True leaves out --no-systemctl: env must then put a fake systemctl
        (FakeSystemd) first on PATH. codec2: a directory for --codec2-debs; None gives
        --no-codec2."""
        cmd = ["bash", SCRIPT, "testhost", "--local", "--root", self.root, "--build-dir", self.build]
        if not systemctl:
            assert not env or "FAKE_STATE" not in env
            cmd.append("--no-systemctl")
        cmd += [] if tx else ["--no-tx"]
        cmd += ["--codec2-debs", codec2] if codec2 else ["--no-codec2"]
        return subprocess.run(cmd + list(args), capture_output=True, text=True, timeout=900, env=env)

    def backups(self):
        """The dated backup directories under ~/gale-term/prev/, oldest first."""
        prev = self.p("~/gale-term/prev")
        if not os.path.isdir(prev):
            return []
        return sorted(os.path.join(prev, d) for d in os.listdir(prev)
                      if os.path.isdir(os.path.join(prev, d)) and d[:2] == "20")

    def files(self):
        out = set()
        for d, _, fs in os.walk(self.root):
            for f in fs:
                out.add(os.path.relpath(os.path.join(d, f), self.root))
        return out


def script_tools():
    """The installer's TOOLS list: what it copies into ~/gale-term."""
    with open(SCRIPT) as f:
        m = re.search(r"^TOOLS=\(([^()]*)\)$", f.read(), re.M)
    return m.group(1).split() if m else []


# The shipped tools ~/gale-term runs as programs (gale-term itself; gale-key --unkey and gale-voice
# send, which it runs): their main() runs there. Every other shipped tool is only imported.
PROGRAMS = ("gale_term.py", "gale_key.py", "gale_voice.py")


def tools_imported(name):
    """The tools/ modules that tools/NAME imports, at any depth of the file, as file names; an
    import inside main() counts only when NAME is one of PROGRAMS, since an imported module's main()
    never runs (lqa_db.py's main() imports scan_set.py for --migrate-service, which gale-term does
    not run)."""
    with open(os.path.join(REPO, "tools", name)) as f:
        tree = ast.parse(f.read())
    skip = set()
    if name not in PROGRAMS:
        for node in tree.body:
            if isinstance(node, ast.FunctionDef) and node.name == "main":
                skip.update(id(n) for n in ast.walk(node))
    out = set()
    for node in ast.walk(tree):
        if id(node) in skip:
            continue
        if isinstance(node, ast.Import):
            mods = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            mods = [node.module]
        else:
            continue
        for mod in mods:
            f = mod.split(".")[0] + ".py"
            if os.path.isfile(os.path.join(REPO, "tools", f)):
                out.add(f)
    return sorted(out)


class Basics(Reaped):
    def test_tools_list(self):
        self.assertEqual(script_tools(), TOOLS)

    def test_an_imported_modules_main_is_not_followed(self):
        self.assertNotIn("scan_set.py", tools_imported("lqa_db.py"), "lqa_db's main() only")
        self.assertIn("gale_key.py", tools_imported("gale_term.py"))

    def test_every_tool_a_shipped_tool_imports_is_shipped(self):
        # ~/gale-term holds TOOLS and nothing else of tools/: a module one of them imports and
        # the installer does not copy stops gale-term at its first line.
        for t in TOOLS:
            for m in tools_imported(t):
                self.assertIn(m, TOOLS, f"{t} imports {m}, and the installer does not ship {m}")
        # gale_tx.py is installed alone, as ~/.local/bin/gale-tx.
        self.assertEqual(tools_imported("gale_tx.py"), [], "gale-tx is installed with no module beside it")

    def test_syntax(self):
        r = subprocess.run(["bash", "-n", SCRIPT], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        with open(SCRIPT) as f:
            self.assertIn("set -euo pipefail", f.read())

    def test_help(self):
        r = subprocess.run(["bash", SCRIPT, "--help"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        for word in ("--uninstall", "--remove-core", "--own-address", "--no-tx", "--no-codec2", "--codec2-debs",
                     "GALE_CODEC2_ROOT", "--core-port", "--core ", "--core-ref", "--root",
                     "--no-systemctl", "--local", "CPUQuota=25%", "no station"):
            self.assertIn(word, r.stdout)

    def test_own_address_non_ascii_refused(self):
        """In en_US.UTF-8, [A-Z] matches letters such as A-umlaut; the check is in LC_ALL=C."""
        env = dict(os.environ, LC_ALL="en_US.UTF-8", LANG="en_US.UTF-8")
        for addr in ("K\u00c4TEST", "K9\uff34EST", "\u00c9"):
            r = subprocess.run(["bash", SCRIPT, "testhost", "--local", "--root", TMP, "--own-address", addr,
                                "--no-systemctl", "--no-tx"], capture_output=True, text=True, env=env)
            self.assertEqual(r.returncode, 2, (addr, r.stdout, r.stderr))
            self.assertIn("must be an ALE address", r.stderr)

    def test_refusals(self):
        for args in ([], ["testhost", "--bogus"], ["testhost", "--local"],
                     ["testhost", "--local", "--root", "relative/dir"],
                     ["testhost", "--local", "--root", TMP, "--core-port", "x1"],
                     ["testhost", "--local", "--root", TMP, "--core", os.path.join(TMP, "no-such-core")],
                     ["testhost", "--local", "--root", TMP, "--core", REPO],
                     ["testhost", "--local", "--root", TMP, "--own-address", "k9test"],
                     ["testhost", "--local", "--root", TMP, "--own-address", "K9-TEST"],
                     ["testhost", "--local", "--root", TMP, "--own-address", "K9TEST56789ABCDE"],
                     ["testhost", "--local", "--root", TMP, "--own-address", ""],
                     ["testhost", "--local", "--root", TMP, "--uninstall", "--own-address", "K9TEST"],
                     ["testhost", "--local", "--root", TMP, "--remove-core", "--uninstall"],
                     ["testhost", "--local", "--root", TMP, "--remove-core", "--core", REPO],
                     ["testhost", "--local", "--root", TMP, "--codec2-debs", os.path.join(TMP, "no-such-debs")],
                     ["testhost", "--local", "--root", TMP, "--codec2-debs", TMP, "--no-codec2"],
                     ["testhost", "--local", "--root", TMP, "--uninstall", "--codec2-debs", TMP]):
            # --no-systemctl (and --no-tx) on every case with a host, so that a refusal
            # that fails to happen still runs no systemctl command here.
            guard = ["--no-systemctl", "--no-tx"] if args[:1] == ["testhost"] else []
            r = subprocess.run(["bash", SCRIPT] + args + guard, capture_output=True, text=True)
            self.assertEqual(r.returncode, 2, (args, r.stdout, r.stderr))


class Install(Reaped):
    def setUp(self):
        super().setUp()
        self.f = Fake()

    def check_ok(self, r):
        self.assertEqual(r.returncode, 0, f"stdout:\n{r.stdout}\nstderr:\n{r.stderr}")

    def dropin(self):
        with open(self.f.p(DROPIN)) as fh:
            return fh.read()

    def test_install_no_tx(self):
        r = self.f.run()
        self.check_ok(r)
        self.assertIn("staged copy: gale_term.py --once rc 0", r.stdout)
        self.assertIn("installed copy: gale_term.py --once rc 0", r.stdout)
        self.assertIn("staged copy: gale_key.py --help, gale_voice.py --help rc 0", r.stdout)
        gt = self.f.p("~/gale-term")
        for t in TOOLS:
            with open(os.path.join(gt, t), "rb") as a, open(os.path.join(REPO, "tools", t), "rb") as b:
                self.assertEqual(a.read(), b.read(), t)
        with open(os.path.join(gt, "DEPLOYED_COMMIT")) as fh:
            lines = fh.read().splitlines()
        self.assertEqual(lines[0], head())
        self.assertIn("modem=none", lines)
        self.assertFalse(os.path.exists(self.f.p("~/.local/bin/gale-tx")))
        self.assertFalse(any(".incoming." in x for x in self.f.files()))

        d = self.dropin()
        self.assertIn("ExecStart=\n", d)
        want = (f"ExecStart=/usr/bin/python3 -I {gt}/gale_term.py --dir {self.f.p('~/greybeard-ale/local')} "
                f"--gps {self.f.p('~/gps-pps/out/status.json')} "
                f"--control {self.f.p('run/user/%d/ale-scan.sock' % os.getuid())}\n")
        self.assertIn(want, d)
        for line in ("Environment=TERM=linux HOME=%s LANG=C.UTF-8" % HOME, "Nice=10", "Restart=always",
                     "WorkingDirectory=%s" % gt, "User=%s" % os.environ.get("USER", "")):
            self.assertIn(line + "\n", d)
        self.assertNotIn("--core-port", d)
        # --no-codec2: no Codec2 and no GALE_CODEC2_ROOT.
        self.assertNotIn("GALE_CODEC2_ROOT", d)
        self.assertFalse(any("codec2" in x for x in self.f.files()), self.f.files())

    def test_not_x86_64_refused(self):
        """Codec2's packages are amd64: another machine type is refused before anything changes."""
        fake = os.path.join(self.f.base, "fakebin")
        os.makedirs(fake)
        with open(os.path.join(fake, "uname"), "w") as fh:
            fh.write("#!/bin/sh\necho aarch64\n")
        os.chmod(os.path.join(fake, "uname"), 0o755)
        r = self.f.run(codec2=self.f.base, env=dict(os.environ, PATH=fake + os.pathsep + os.environ["PATH"]))
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("testhost is aarch64", r.stderr)
        self.assertIn("nothing was changed", r.stderr)
        self.assertFalse(os.path.exists(self.f.p("~/gale-term")))

    def test_options(self):
        r = self.f.run("--core-port", "7400", "--dir", "~/elsewhere", "--gps", "/srv/gps.json",
                       "--control", "/run/scan.sock")
        self.check_ok(r)
        d = self.dropin()
        self.assertIn(f"--dir {self.f.p('~/elsewhere')} ", d)
        self.assertIn(f"--gps {self.f.p('srv/gps.json')} ", d)
        self.assertIn(f"--control {self.f.p('run/scan.sock')} --core-port 7400\n", d)

    def test_prev_and_reinstall(self):
        self.check_ok(self.f.run())
        gt = self.f.p("~/gale-term")
        with open(os.path.join(gt, "gale_term.py"), "a") as fh:
            fh.write("# marker: the copy before\n")
        old_dropin = self.dropin()
        with open(os.path.join(gt, "prev", "keep.txt"), "w") as fh:
            fh.write("left alone\n")
        self.check_ok(self.f.run())
        bk = self.f.backups()
        self.assertEqual(len(bk), 1, bk)
        with open(os.path.join(bk[0], "gale_term.py")) as fh:
            self.assertTrue(fh.read().endswith("# marker: the copy before\n"))
        with open(os.path.join(gt, "gale_term.py")) as fh:
            self.assertNotIn("# marker", fh.read())
        with open(os.path.join(bk[0], "gale-term.conf")) as fh:
            self.assertEqual(fh.read(), old_dropin)
        self.assertTrue(os.path.exists(os.path.join(bk[0], "DEPLOYED_COMMIT")))
        self.assertTrue(os.path.exists(os.path.join(gt, "prev", "keep.txt")))

    def test_backups_are_never_overwritten(self):
        """Each run backs up into a new directory: not one already there, even with the
        same second's name, and not the previous run's."""
        self.check_ok(self.f.run())
        prev = self.f.p("~/gale-term/prev")
        now = time.time()
        taken = [time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(now + i)) for i in range(0, 30)]
        for name in taken:
            os.makedirs(os.path.join(prev, name))
            with open(os.path.join(prev, name, "gale_term.py"), "w") as fh:
                fh.write("earlier " + name)
        self.check_ok(self.f.run())
        self.check_ok(self.f.run())
        for name in taken:
            with open(os.path.join(prev, name, "gale_term.py")) as fh:
                self.assertEqual(fh.read(), "earlier " + name)
        new = [b for b in self.f.backups() if os.path.basename(b) not in taken]
        self.assertEqual(len(new), 2, self.f.backups())
        self.assertTrue(all("-" in os.path.basename(b) for b in new), new)
        for b in new:
            self.assertTrue(os.path.exists(os.path.join(b, "gale-term.conf")))

    def test_broken_copy_is_not_installed(self):
        """When the staged copy's --once fails, nothing is replaced and no drop-in is written.
        A python3 that exits 1 stands in for a gale_term.py that fails on the host."""
        self.check_ok(self.f.run())
        gt = self.f.p("~/gale-term")
        os.remove(self.f.p(DROPIN))
        with open(os.path.join(gt, "DEPLOYED_COMMIT"), "rb") as fh:
            before = fh.read()
        fake = os.path.join(self.f.base, "fakebin")
        os.makedirs(fake)
        with open(os.path.join(fake, "python3"), "w") as fh:
            fh.write("#!/bin/sh\nexit 1\n")
        os.chmod(os.path.join(fake, "python3"), 0o755)
        r = self.f.run(env=dict(os.environ, PATH=fake + os.pathsep + os.environ["PATH"]))
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("nothing replaced", r.stderr)
        with open(os.path.join(gt, "DEPLOYED_COMMIT"), "rb") as fh:
            self.assertEqual(fh.read(), before)
        self.assertFalse(os.path.exists(self.f.p(DROPIN)))

    def test_uninstall(self):
        self.check_ok(self.f.run())
        d = self.dropin()
        r = self.f.run("--uninstall")
        self.check_ok(r)
        self.assertFalse(os.path.exists(self.f.p(DROPIN)))
        self.assertFalse(os.path.exists(os.path.dirname(self.f.p(DROPIN))))
        with open(os.path.join(self.f.backups()[-1], "gale-term.conf")) as fh:
            self.assertEqual(fh.read(), d)
        self.assertTrue(os.path.exists(self.f.p("~/gale-term/gale_term.py")))
        r = self.f.run("--uninstall")
        self.check_ok(r)
        self.assertIn("no drop-in", r.stdout)

    def own_file(self):
        return self.f.p("~/greybeard-ale/local/own_address.txt")

    def test_own_address_absent_is_written(self):
        r = self.f.run("--own-address", "K9TEST")
        self.check_ok(r)
        self.assertIn("wrote " + self.own_file() + ": K9TEST", r.stdout)
        with open(self.own_file()) as fh:
            self.assertEqual(fh.read(), "K9TEST\n")
        self.assertFalse(os.path.exists(self.own_file() + ".new"))

    def test_own_address_longest(self):
        self.check_ok(self.f.run("--own-address", "K9TEST56789ABCD"))
        with open(self.own_file()) as fh:
            self.assertEqual(fh.read(), "K9TEST56789ABCD\n")

    def test_own_address_same_is_left(self):
        with open(self.own_file(), "w") as fh:
            fh.write("K9TEST\n")
        before = os.stat(self.own_file()).st_mtime_ns
        r = self.f.run("--own-address", "K9TEST")
        self.check_ok(r)
        self.assertIn("already says K9TEST", r.stdout)
        self.assertEqual(os.stat(self.own_file()).st_mtime_ns, before)

    def test_own_address_different_is_refused(self):
        """A different file is not overwritten, and nothing else is changed either."""
        for other in ("K9OTHER\n", "# ours\nK9TEST\n", "K9TEST"):
            with open(self.own_file(), "w") as fh:
                fh.write(other)
            r = self.f.run("--own-address", "K9TEST")
            self.assertEqual(r.returncode, 1, (other, r.stdout, r.stderr))
            self.assertIn("not overwritten", r.stderr)
            with open(self.own_file()) as fh:
                self.assertEqual(fh.read(), other)
            self.assertFalse(os.path.exists(self.f.p("~/gale-term")))
            self.assertFalse(os.path.exists(self.f.p(DROPIN)))

    def test_own_address_needs_the_data_dir(self):
        f = Fake(data=False)
        r = f.run("--own-address", "K9TEST")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("no data directory", r.stderr)
        self.assertFalse(os.path.exists(f.p("~/gale-term")))

    def test_unclear_scanner_state_refuses(self):
        """A health check that cannot run, or answers anything but a state, refuses before
        any change."""
        for extra, words in (({"FAKE_SCAN_STATE": "unknown"}, "is not clear"),
                             ({"FAKE_SCAN_STATE": ""}, "is not clear"),
                             ({"FAKE_USER_BUS": "1"}, "is not clear")):
            f = Fake()
            sd = FakeSystemd(f, **extra)
            r = f.run(systemctl=True, env=sd.env)
            self.assertEqual(r.returncode, 1, (extra, r.stdout, r.stderr))
            self.assertIn(words, r.stderr)
            self.assertIn("nothing was changed", r.stderr)
            self.assertEqual(sd.changes(), [], extra)
            self.assertFalse(os.path.exists(f.p("~/gale-term")), extra)

    def test_clear_but_inactive_scanner_is_not_refused(self):
        f = Fake()
        sd = FakeSystemd(f, FAKE_SCAN_STATE="inactive")
        r = f.run(systemctl=True, env=sd.env)
        self.check_ok(r)
        self.assertIn("warning: ale-scan was not active before this run", r.stdout)

    def test_no_own_address_leaves_file_alone(self):
        self.check_ok(self.f.run())
        self.assertFalse(os.path.exists(self.own_file()))

    @unittest.skipUnless(HAVE_BUILD, "no cmake or g++ on PATH")
    def test_install_tx(self):
        r = self.f.run(tx=True)
        self.check_ok(r)
        self.assertIn("gale-tx with the new m110a_tx_file: WAV written", r.stdout)
        with open(self.f.p("~/.local/bin/gale-tx"), "rb") as a, \
                open(os.path.join(REPO, "tools", "gale_tx.py"), "rb") as b:
            self.assertEqual(a.read(), b.read())
        self.assertTrue(os.access(self.f.p("~/.local/bin/gale-tx"), os.X_OK))
        self.assertTrue(os.access(self.f.p("~/.local/lib/greybeard-ale/m110a_tx_file"), os.X_OK))
        # The modem's id is the git tree hash of third_party/m110-modem at HEAD, not a commit.
        modem = subprocess.run(["git", "-C", REPO, "rev-parse", "HEAD:third_party/m110-modem"], capture_output=True,
                               text=True).stdout.strip()
        self.assertRegex(modem, "^[0-9a-f]{40}$")
        with open(self.f.p("~/gale-term/DEPLOYED_COMMIT")) as fh:
            self.assertIn(f"modem={modem}", fh.read().splitlines())
        self.assertFalse(any(".txcheck." in x for x in self.f.files()))
        # Again: the first gale-tx and m110a_tx_file go to prev/.
        self.check_ok(self.f.run(tx=True))
        self.assertTrue(os.path.exists(os.path.join(self.f.backups()[-1], "gale-tx")))
        self.assertTrue(os.path.exists(os.path.join(self.f.backups()[-1], "m110a_tx_file")))


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def stop_popen(p, timeout=5.0):
    """Stop P, a Popen started with start_new_session=True, and its whole process group:
    SIGTERM, then SIGKILL after TIMEOUT seconds. Closes its stdout."""
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(p.pid, sig)
        except OSError:
            break
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            try:
                os.killpg(p.pid, 0)
            except OSError:
                break
            p.poll()
            time.sleep(0.05)
        else:
            continue
        break
    try:
        p.wait(timeout)
    except subprocess.TimeoutExpired:
        p.kill()
        p.wait()
    if p.stdout:
        p.stdout.close()


FAKE_GALE_TX = """#!/usr/bin/env python3
# Stand-in for gale-tx: writes 1000 bytes to --out, sends nothing anywhere.
import sys
a = sys.argv[1:]
open(a[a.index("--out") + 1], "wb").write(b"RIFF" + bytes(996))
"""

# A fake systemctl: records every call (one line, its arguments) in FAKE_STATE/calls.
# restart appliance-core.service runs the unit file's ExecStart (under FAKE_ROOT) in the
# background, as systemd would: its own process group (recorded in FAKE_STATE/core.pgids),
# default signal dispositions and no blocked signal, whatever its caller ignored (the switch
# ignores SIGTERM, SIGHUP and SIGINT while it finishes). stop, and the stop before a restart,
# send SIGTERM to every group it started, then SIGKILL after 5 s, as systemd's stop ends
# with SIGKILL to the unit's cgroup; is-active and show MainPID follow the main process.
# Every --user unit reads as active (FAKE_SCAN_STATE sets ale-scan's answer); `--user cat`
# says "No files found" unless FAKE_USER_CORE (a unit is there) or FAKE_USER_CAT_ERROR.
# FAKE_USER_BUS: every --user call fails as with no user bus.
FAKE_SYSTEMCTL = r'''#!/usr/bin/env python3
import os, signal, subprocess, sys, time
st, root = os.environ["FAKE_STATE"], os.environ["FAKE_ROOT"]
a = sys.argv[1:]
with open(os.path.join(st, "calls"), "a") as f:
    f.write(" ".join(a) + "\n")
pidf = os.path.join(st, "core.pid")
def pid():
    try:
        p = int(open(pidf).read())
        os.kill(p, 0)
        return p
    except (OSError, ValueError):
        return 0
def groups():
    try:
        return {int(x) for x in open(os.path.join(st, "core.pgids")).read().split()}
    except (OSError, ValueError):
        return set()
def alive(g):
    try:
        os.killpg(g, 0)
        return True
    except OSError:
        return False
def stop():
    for sig, wait in ((signal.SIGTERM, 50), (signal.SIGKILL, 20)):
        live = [g for g in groups() if alive(g)]
        if not live:
            return
        for g in live:
            try:
                os.killpg(g, sig)
            except OSError:
                pass
        for _ in range(wait):
            if not any(alive(g) for g in live):
                return
            time.sleep(0.1)
def as_systemd():
    for s in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT, signal.SIGQUIT, signal.SIGPIPE):
        signal.signal(s, signal.SIG_DFL)
    signal.pthread_sigmask(signal.SIG_SETMASK, [])
if a[0] == "--user":
    if os.environ.get("FAKE_USER_BUS"):
        sys.stderr.write("Failed to connect to bus: No medium found\n")
        sys.exit(1)
    if a[1] == "is-active":
        state = os.environ.get("FAKE_SCAN_STATE", "active") if a[-1] == "ale-scan" else "active"
        print(state)
        sys.exit(0 if state == "active" else 3)
    if a[1] == "cat":
        if os.environ.get("FAKE_USER_CORE"):
            print("[Service]")
            sys.exit(0)
        if os.environ.get("FAKE_USER_CAT_ERROR"):
            sys.stderr.write("Failed to get properties: Access denied\n")
            sys.exit(1)
        sys.stderr.write(f"No files found for {a[-1]}.\n")
        sys.exit(1)
    sys.exit(0)
cmd, unit = a[0], a[-1]
if cmd == "restart" and unit == "appliance-core.service":
    stop()
    with open(os.path.join(root, "etc/systemd/system/appliance-core.service")) as f:
        exe = [l.split("=", 1)[1].strip() for l in f if l.startswith("ExecStart=")][0]
    log = open(os.path.join(st, "core.log"), "a")
    env = {k: v for k, v in os.environ.items() if k != "NOTIFY_SOCKET"}
    p = subprocess.Popen([exe], stdout=log, stderr=log, stdin=subprocess.DEVNULL, start_new_session=True, env=env,
                         preexec_fn=as_systemd)
    open(pidf, "w").write(str(p.pid))
    with open(os.path.join(st, "core.pgids"), "a") as f:
        f.write(f"{p.pid}\n")
elif cmd == "stop" and unit == "appliance-core.service":
    stop()
elif cmd == "is-active":
    ok = bool(pid()) if unit == "appliance-core.service" else True
    print("active" if ok else "failed")
    sys.exit(0 if ok else 3)
elif cmd == "show":
    print(pid() if "MainPID" in a else "")
sys.exit(0)
'''

FAKE_JOURNALCTL = r'''#!/bin/sh
# Fake journalctl: the fake core's output.
tail -n 20 "$FAKE_STATE/core.log" 2>/dev/null
'''


class Reaping(Reaped):
    """The cleanup itself: a core that ignores SIGTERM (as one started under the switch did,
    which ignores TERM, HUP and INT while it finishes) is stopped all the same, and the fake
    systemctl starts the core with default dispositions, as systemd does."""

    def standin(self, f):
        exe = f.p("~/.local/lib/greybeard-ale/appliance-core")
        os.makedirs(os.path.dirname(exe), exist_ok=True)
        with open("/usr/bin/sleep", "rb") as a, open(exe, "wb") as b:
            b.write(a.read())
        os.chmod(exe, 0o755)
        return exe

    def test_deaf_core_is_stopped(self):
        f = Fake()
        exe = self.standin(f)
        ign = lambda: [signal.signal(x, signal.SIG_IGN) for x in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT)]
        p = subprocess.Popen([exe, "300"], preexec_fn=ign, start_new_session=True)
        self.addCleanup(p.wait)
        with open(f"/proc/{p.pid}/status") as fh:
            ign_mask = int([l for l in fh if l.startswith("SigIgn:")][0].split()[1], 16)
        self.assertTrue(ign_mask & (1 << (signal.SIGTERM - 1)), "the stand-in ignores SIGTERM")
        self.assertEqual(list(processes_under(f.base)), [p.pid])
        t = time.monotonic()
        found = stop_processes(f.base, timeout=1.0)
        self.assertEqual(list(found), [p.pid])
        self.assertLess(time.monotonic() - t, 8)
        self.assertEqual(p.wait(5), -signal.SIGKILL, "SIGTERM did nothing; SIGKILL stopped it")
        self.assertEqual(processes_under(f.base), {})

    def test_fake_systemctl_starts_the_core_as_systemd_does(self):
        f = Fake()
        exe = self.standin(f)
        launch = f.p("~/.local/lib/greybeard-ale/appliance-core-launch")
        with open(launch, "w") as fh:
            fh.write(f"#!/bin/bash\nexec {exe} 300\n")
        os.chmod(launch, 0o755)
        os.makedirs(os.path.dirname(f.p(UNIT)))
        with open(f.p(UNIT), "w") as fh:
            fh.write(f"[Service]\nExecStart={launch}\n")
        sd = FakeSystemd(f)
        self.addCleanup(sd.stop)
        # The caller ignores TERM, HUP and INT, as the switch does.
        ign = lambda: [signal.signal(x, signal.SIG_IGN) for x in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT)]
        subprocess.run(["systemctl", "restart", "appliance-core.service"], env=sd.env, preexec_fn=ign, check=True)
        pid = int(subprocess.run(["systemctl", "show", "-p", "MainPID", "appliance-core.service"], env=sd.env,
                                 capture_output=True, text=True).stdout)
        for _ in range(50):
            if os.path.realpath(f"/proc/{pid}/exe") == os.path.realpath(exe):
                break
            time.sleep(0.05)
        with open(f"/proc/{pid}/status") as fh:
            ign_mask = int([l for l in fh if l.startswith("SigIgn:")][0].split()[1], 16)
        self.assertEqual(ign_mask & ((1 << (signal.SIGTERM - 1)) | (1 << (signal.SIGHUP - 1)) | (1 << (signal.SIGINT - 1))),
                         0, "the core does not inherit its caller's ignored signals")
        subprocess.run(["systemctl", "stop", "appliance-core.service"], env=sd.env, check=True)
        self.assertEqual(processes_under(f.base), {})


class FrozenHost(Reaped):
    """gale-term is frozen: every mode refuses, before any change, on a host with the gale-web
    kiosk's unit or with a core unit written by scripts/install_core.sh."""

    KIOSK = "etc/systemd/system/gale-kiosk.service"
    MODES = ([], ["--uninstall"], ["--remove-core"])

    def setUp(self):
        super().setUp()
        self.f = Fake()
        self.put(DROPIN, "[Service]\nExecStart=\nExecStart=/usr/bin/python3 -I gale_term.py\n")

    def put(self, rel, text):
        os.makedirs(os.path.dirname(self.f.p(rel)), exist_ok=True)
        with open(self.f.p(rel), "w") as fh:
            fh.write(text)

    def refused(self, words):
        before = {x: open(self.f.p(x), "rb").read() for x in self.f.files()}
        for mode in self.MODES:
            with self.subTest(mode=mode):
                sd = FakeSystemd(self.f)
                r = self.f.run(*mode, systemctl=True, env=sd.env)
                self.assertEqual(r.returncode, 1, (mode, r.stdout, r.stderr))
                self.assertIn(words, r.stderr)
                self.assertIn("gale-term is frozen", r.stderr)
                self.assertIn("Nothing was changed", r.stderr)
                self.assertIn("docs/gale-kiosk.md", r.stderr)
                self.assertEqual(sd.changes(), [], mode)
                self.assertEqual({x: open(self.f.p(x), "rb").read() for x in self.f.files()}, before, mode)
                self.assertFalse(os.path.exists(self.f.p("~/gale-term")))
                os.rename(sd.state, sd.state + f".{len(mode)}{mode[0] if mode else ''}")
                os.rename(os.path.join(self.f.base, "fakesystemd"),
                          os.path.join(self.f.base, f"fakesystemd.{len(mode)}{mode[0] if mode else ''}"))

    def test_kiosk_host_refused(self):
        self.put(self.KIOSK, "[Unit]\nDescription=gale-web kiosk (cage and chromium) on tty1\n")
        self.refused("runs the gale-web kiosk")
        r = self.f.run("--uninstall")
        self.assertIn("scripts/install_gale_kiosk.sh testhost --uninstall gives tty1 back to gale-term's getty",
                      r.stderr)

    def test_install_core_unit_refused(self):
        self.put(UNIT, "# The MARS message core. Written by greybeard-ale\n# scripts/install_core.sh at abc1234."
                       "\n[Service]\nExecStart=/bin/true\n")
        self.refused("was written by scripts/install_core.sh")

    def test_own_core_unit_still_uninstalls(self):
        """A core unit this installer wrote (install_gale_term.sh --core) is still its own."""
        self.put(UNIT, "# The MARS message core. Written by greybeard-ale\n# scripts/install_gale_term.sh at abc1234."
                       "\n[Service]\nExecStart=/bin/true\n")
        r = self.f.run("--uninstall")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse(os.path.exists(self.f.p(UNIT)))
        self.assertFalse(os.path.exists(self.f.p(DROPIN)))


@unittest.skipUnless(HAVE_C2, f"no Codec2 debs in {C2DEBS}")
class Codec2(Reaped):
    def setUp(self):
        super().setUp()
        self.f = Fake()
        self.c2 = self.f.p(f"~/.local/lib/greybeard-ale/codec2-{C2VER}")

    def tree(self, d):
        out = set()
        for dp, _, fs in os.walk(d):
            for n in fs:
                out.add(os.path.relpath(os.path.join(dp, n), d))
        return out

    def test_install_and_reinstall(self):
        r = self.f.run(codec2=C2DEBS)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("Codec2 1.2.0-2build1 staged from", r.stdout)
        self.assertIn(f"staged copy: Codec2 encodes and decodes on testhost", r.stdout)
        self.assertIn(f"installed Codec2 in {self.c2}", r.stdout)
        self.assertIn(f"gale_voice.py with {self.c2}: encodes and decodes", r.stdout)
        self.assertEqual(self.tree(self.c2), C2FILES)
        for b in ("c2enc", "c2dec"):
            self.assertTrue(os.access(os.path.join(self.c2, "usr/bin", b), os.X_OK), b)
        self.assertEqual(os.stat(os.path.join(self.c2, "usr/lib/x86_64-linux-gnu/libcodec2.so.1.2")).st_mode & 0o777, 0o644)
        with open(os.path.join(self.c2, "SOURCE")) as fh:
            src = fh.read()
        self.assertIn("f0451cae1f1b832577cafc8b4271e59152bad85d5e1e99f67e5fd37595ad1cca", src)
        self.assertIn("675a16e7260cc6773a325b9688c29f29fb7089f5780bc5360154ed6136d6331b", src)
        with open(self.f.p(DROPIN)) as fh:
            self.assertIn(f"Environment=TERM=linux HOME={HOME} LANG=C.UTF-8 GALE_CODEC2_ROOT={self.c2}\n", fh.read())
        files = self.f.files()
        self.assertFalse(any(".incoming." in x or ".voicecheck." in x for x in files), files)
        # The installed gale-term finds this Codec2 through the drop-in's GALE_CODEC2_ROOT.
        env = dict(os.environ, GALE_CODEC2_ROOT=self.c2, PATH="/usr/bin:/bin")
        p = subprocess.run([sys.executable, "-I", "-c", "import sys; sys.path.insert(0, sys.argv[1]); import gale_voice; "
                            "print(gale_voice.coder('c2enc')[0]); print(gale_voice.found())", self.f.p("~/gale-term")],
                           capture_output=True, text=True, env=env)
        self.assertEqual(p.stdout.split(), [os.path.join(self.c2, "usr/bin/c2enc"), "True"], p.stderr)

        # Again: the same files are left as they are, and nothing is moved aside.
        r = self.f.run(codec2=C2DEBS)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("the same files; left", r.stdout)
        lib = os.path.dirname(self.c2)
        self.assertEqual([n for n in os.listdir(lib) if n.startswith("codec2-")], [f"codec2-{C2VER}"])

        # A directory with other files is moved aside, never removed, and a fresh one installed.
        with open(os.path.join(self.c2, "SOURCE"), "a") as fh:
            fh.write("changed\n")
        r = self.f.run(codec2=C2DEBS)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("moved the Codec2 that was there, with other files, to", r.stdout)
        prev = [n for n in os.listdir(lib) if n.startswith(f"codec2-{C2VER}.prev-")]
        self.assertEqual(len(prev), 1, os.listdir(lib))
        with open(os.path.join(lib, prev[0], "SOURCE")) as fh:
            self.assertTrue(fh.read().endswith("changed\n"))
        self.assertEqual(self.tree(self.c2), C2FILES)

    def test_no_codec2_reinstall_says_voice_is_off(self):
        self.assertEqual(self.f.run(codec2=C2DEBS).returncode, 0)
        r = self.f.run()  # --no-codec2
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn(f"--no-codec2: the Voice view is off on testhost now (no GALE_CODEC2_ROOT in the drop-in); "
                      f"the Codec2 installed before is left in {self.c2}", r.stdout)
        self.assertEqual(self.tree(self.c2), C2FILES)
        with open(self.f.p(DROPIN)) as fh:
            self.assertNotIn("GALE_CODEC2_ROOT", fh.read())
        # Without a Codec2 there, nothing is said about it.
        r = Fake().run()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("Voice view is off", r.stdout)

    def test_wrong_checksum_refused(self):
        bad = os.path.join(self.f.base, "debs")
        os.makedirs(bad)
        for n in C2NAMES:
            with open(os.path.join(C2DEBS, n), "rb") as a, open(os.path.join(bad, n), "wb") as b:
                b.write(a.read())
        with open(os.path.join(bad, C2NAMES[0]), "ab") as fh:
            fh.write(b"\0")
        r = self.f.run(codec2=bad)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("its SHA256 is not the one pinned for codec2", r.stderr)
        self.assertFalse(os.path.exists(self.f.p("~/gale-term")))
        self.assertFalse(os.path.exists(self.c2))

    def test_missing_deb_refused(self):
        part = os.path.join(self.f.base, "debs")
        os.makedirs(part)
        with open(os.path.join(C2DEBS, C2NAMES[0]), "rb") as a, open(os.path.join(part, C2NAMES[0]), "wb") as b:
            b.write(a.read())
        r = self.f.run(codec2=part)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn(f"no {os.path.join(part, C2NAMES[1])}", r.stderr)
        self.assertFalse(os.path.exists(self.f.p("~/gale-term")))


class FakeSystemd:
    """A fake systemctl and journalctl first on PATH, recording every systemctl call."""

    def __init__(self, fake, **extra):
        self.state = os.path.join(fake.base, "systemd")
        bin_ = os.path.join(fake.base, "fakesystemd")
        os.makedirs(self.state)
        os.makedirs(bin_)
        for name, text in (("systemctl", FAKE_SYSTEMCTL), ("journalctl", FAKE_JOURNALCTL)):
            with open(os.path.join(bin_, name), "w") as fh:
                fh.write(text)
            os.chmod(os.path.join(bin_, name), 0o755)
        self.env = dict(os.environ, PATH=bin_ + os.pathsep + os.environ["PATH"], FAKE_STATE=self.state,
                        FAKE_ROOT=fake.root, **extra)

    def calls(self):
        try:
            with open(os.path.join(self.state, "calls")) as fh:
                return fh.read().splitlines()
        except FileNotFoundError:
            return []

    def changes(self):
        """The calls that change something (not is-active, show or cat)."""
        return [c for c in self.calls() if c.split()[0] not in ("is-active", "show", "--user")]

    def stop(self):
        """Stop every core this fake started: SIGTERM to each process group, SIGKILL after 5 s."""
        try:
            with open(os.path.join(self.state, "core.pgids")) as fh:
                groups = {int(x) for x in fh.read().split()}
        except (OSError, ValueError):
            return
        for sig in (signal.SIGTERM, signal.SIGKILL):
            live = []
            for g in groups:
                try:
                    os.killpg(g, sig)
                    live.append(g)
                except OSError:
                    pass
            end = time.monotonic() + 5
            while live and time.monotonic() < end:
                live = [g for g in live if _group_alive(g)]
                time.sleep(0.05)
            if not live:
                return


def _group_alive(g):
    try:
        os.killpg(g, 0)
        return True
    except OSError:
        return False


def make_core_repo(cpp, extra_cmake=""):
    """A throwaway phoenix_nest_mars-shaped git repo whose appliance-core is CPP."""
    d = tempfile.mkdtemp(prefix="install_gale_term.fakecore.", dir=TMP)
    src = os.path.join(d, "src", "appliance-core")
    os.makedirs(src)
    with open(os.path.join(src, "CMakeLists.txt"), "w") as fh:
        fh.write("cmake_minimum_required(VERSION 3.16)\nproject(fake CXX)\n" + extra_cmake
                 + "add_executable(appliance-core main.cpp)\n")
    with open(os.path.join(src, "main.cpp"), "w") as fh:
        fh.write(cpp)
    g = ["git", "-C", d, "-c", "user.name=test", "-c", "user.email=test@invalid"]
    for c in (["init", "-q"], ["add", "src"], ["commit", "-q", "-m", "fake core"]):
        subprocess.run(g + c, check=True, capture_output=True)
    return d


FAKE_CORE = """#!/bin/bash
# Stands in for appliance-core: --check passes; a start stays up until stopped.
for a in "$@"; do [ "$a" = --check ] && { echo "appliance-core settings"; exit 0; }; done
exec sleep 60
"""


class ImageCoreLaunch(Reaped):
    """The image's libexec/appliance-core-launch, run here with its two paths (G and L)
    moved under .tmp/ and a fake appliance-core: what it refuses before it starts the core.
    The real image runs it in scripts/test_image_qemu.sh."""

    def setUp(self):
        super().setUp()
        os.makedirs(TMP, exist_ok=True)
        self.base = reap_under(tempfile.mkdtemp(prefix="image_core_launch.", dir=TMP))
        self.g = os.path.join(self.base, "opt")
        self.l = os.path.join(self.base, "local")
        for d in ("bin", "share"):
            os.makedirs(os.path.join(self.g, d))
        os.makedirs(self.l)
        core = os.path.join(self.g, "bin", "appliance-core")
        with open(core, "w") as fh:
            fh.write(FAKE_CORE)
        os.chmod(core, 0o755)
        with open(IMAGE_CORE_CONF) as src, open(os.path.join(self.g, "share", "appliance.conf"), "w") as dst:
            dst.write(src.read())
        with open(os.path.join(self.l, "own_address.txt"), "w") as fh:
            fh.write("K9TEST\n")
        with open(IMAGE_CORE_LAUNCH) as fh:
            text = fh.read()
        for old, new in (("\nG=/opt/greybeard-ale\n", f"\nG={self.g}\n"),
                         ("\nL=/var/lib/gale/local\n", f"\nL={self.l}\n")):
            self.assertEqual(text.count(old), 1, old)
            text = text.replace(old, new)
        self.launcher = os.path.join(self.base, "appliance-core-launch")
        with open(self.launcher, "w") as fh:
            fh.write(text)
        os.chmod(self.launcher, 0o755)
        self.procs = []

    def tearDown(self):
        for p in self.procs:
            stop_popen(p)

    def launch(self):
        env = {k: v for k, v in os.environ.items() if k != "NOTIFY_SOCKET"}
        # Its own process group: the launcher execs the stand-in core (sleep), whose program and
        # arguments name nothing under self.base, so it is stopped by its group (stop_popen).
        p = subprocess.Popen([self.launcher], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env,
                             start_new_session=True)
        self.procs.append(p)
        return p.stdout.readline().strip()

    def write_conf(self, extra):
        with open(IMAGE_CORE_CONF) as fh:
            conf = fh.read()
        with open(os.path.join(self.l, "appliance.conf"), "w") as fh:
            fh.write(conf + extra)

    def test_shipped_settings_start(self):
        line = self.launch()
        self.assertTrue(line.startswith("appliance-core starting: "), line)
        self.assertNotIn("--link ", line + " ")
        self.assertIn("--tx-cmd " + os.path.join(self.g, "bin", "gale-tx"), line)

    def test_refuses_programs_and_route_in_file(self):
        for key, value in REFUSED_KEYS:
            for spelling in (f"{key} = {value}\n", f"  {key}={value}  # a note\n"):
                with self.subTest(line=spelling):
                    self.write_conf(spelling)
                    cj = os.path.join(self.l, "core.json")
                    if os.path.exists(cj):
                        os.remove(cj)
                    line = self.launch()
                    self.assertEqual(line, f"appliance-core not started; bad settings: {key} is set in "
                                           "local/appliance.conf; the image fixes it: remove that line")
                    for _ in range(50):  # written just after that line
                        if os.path.exists(cj):
                            break
                        time.sleep(0.1)
                    with open(cj) as fh:
                        self.assertIn('"core": "bad settings"', fh.read())

    def set_core_check(self, lines):
        """The stand-in core's --check prints LINES (one per line) and exits 0."""
        core = os.path.join(self.g, "bin", "appliance-core")
        body = "".join(f"echo {line!r}\n" for line in lines)
        with open(core, "w") as fh:
            fh.write("#!/bin/bash\nfor a in \"$@\"; do [ \"$a\" = --check ] && { " + body.replace("\n", "; ")
                     + "exit 0; }; done\nexec sleep 60\n")

    def test_check_with_an_error_first_is_refused_with_that_error(self):
        """#22: an error said before the settings line is refused, and shown."""
        self.set_core_check(["appliance-core: cannot read /nowhere/x.conf", "appliance-core settings"])
        line = self.launch()
        self.assertEqual(line, "appliance-core not started; bad settings: appliance-core: cannot read /nowhere/x.conf")
        cj = os.path.join(self.l, "core.json")
        for _ in range(50):  # written just after that line
            if os.path.exists(cj):
                break
            time.sleep(0.1)
        with open(cj) as fh:
            self.assertIn('"core": "bad settings"', fh.read())

    def test_check_with_service_lines_before_the_settings_line_starts(self):
        """The core's services: lines come first since core faca6e2; they are skipped."""
        self.set_core_check(["services: amateur (table ok)", "services: mars (table ok)", "appliance-core settings"])
        self.assertTrue(self.launch().startswith("appliance-core starting: "))

    def test_check_with_service_lines_and_then_an_error_is_refused(self):
        self.set_core_check(["services: amateur (table ok)", "appliance-core: no such table", "appliance-core settings"])
        self.assertEqual(self.launch(), "appliance-core not started; bad settings: appliance-core: no such table")

    def test_link_keys_not_refused(self):
        """Settings whose names start like a refused key, and a note naming one: none is
        refused."""
        for extra in ("link-gate = no\n", "link-wait = 30\n", "link-poll-ms = 2000\n",
                      "link-socket = /nowhere\n", "# link = s5066\n", "tx-mode = 600S\n"):
            with self.subTest(extra=extra):
                self.write_conf(extra)
                line = self.launch()
                self.assertTrue(line.startswith("appliance-core starting: "), line)

    def test_both_launchers_refuse_the_same_keys(self):
        # The installers' launcher is written by scripts/install_core.sh, which
        # install_gale_term.sh sources for its --core stage.
        with open(CORE_SCRIPT) as fh:
            installer = fh.read()
        with open(IMAGE_CORE_LAUNCH) as fh:
            image = fh.read()
        want = "REFUSED='" + "|".join(k for k, _ in REFUSED_KEYS) + "'\n"
        self.assertEqual(image.count(want), 1)
        self.assertEqual(installer.count(want), 1)
        # Neither launcher's fixed list holds a route. The installers' adds one after it, and
        # only one: the station controller's link (SIS), for a core that has it
        # (tests/test_install_core.py, Controller).
        for text in (image, installer):
            fixed = text[text.index("FIXED=("):]
            fixed = fixed[:fixed.index(")\n")]
            self.assertNotIn("--link ", fixed)
            self.assertNotIn("--s5066", fixed)
            self.assertNotIn("--appa", fixed)
        self.assertIn('if [ ${#SIS[@]} -gt 0 ]; then FIXED+=("${SIS[@]}"); else FIXED+=(--tx-cmd "$TX"); fi\n', installer)


class CoreBuildGuards(Reaped):
    """The build and the staged check refuse before anything on the host is changed."""

    def untouched(self, f):
        self.assertFalse(os.path.exists(f.p("~/gale-term/gale_term.py")))
        self.assertFalse(os.path.exists(f.p("~/.local/lib/greybeard-ale/appliance-core")))
        self.assertFalse(os.path.exists(f.p(UNIT)))
        self.assertFalse(os.path.exists(f.p(DROPIN)))
        self.assertEqual(f.backups(), [])

    def test_staged_check_fails(self):
        repo = make_core_repo("int main() { return 1; }\n")
        f = Fake()
        r = f.run("--core", repo, "--own-address", "K9TEST")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("the staged appliance-core --check failed", r.stderr)
        self.untouched(f)
        self.assertFalse(os.path.exists(f.p("~/greybeard-ale/local/own_address.txt")))

    def test_march_native_refused(self):
        repo = make_core_repo("int main() { return 0; }\n", "add_compile_options(-march=native)\n")
        f = Fake()
        r = f.run("--core", repo, "--own-address", "K9TEST")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("-march=native", r.stderr)
        self.untouched(f)


@unittest.skipUnless(os.path.isfile(os.path.join(CORE_REPO, "src", "appliance-core", "CMakeLists.txt")),
                     f"no phoenix_nest_mars checkout at {CORE_REPO}")
class Core(Reaped):
    """--core: the core is built once (a shared build directory), then each test has its
    own fake host. Tests that start the core use FakeSystemd, or run the launcher here
    as the unit would.

    This is a test stand with no station controller, so every install here is given
    --no-controller (BURST): a core that has the controller's link keeps the burst path these
    tests are about (gale-tx's WAV in the core's outbox), and a core from before the link is
    started as it always was. The controller's link, and what the installer does for it, are
    tests/test_install_core.py's BothInstallers and Controller, with stand-in cores."""

    BURST = ["--no-controller"]

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.build = tempfile.mkdtemp(prefix="install_gale_term.corebuild.", dir=TMP)
        cls.core_commit = subprocess.run(["git", "-C", CORE_REPO, "rev-parse", CORE_REF + "^{commit}"],
                                         capture_output=True, text=True, check=True).stdout.strip()

    def setUp(self):
        super().setUp()
        self.f = Fake(build=self.build)
        self.port = free_port()
        self.procs = []
        self.sd = None

    def tearDown(self):
        if self.sd:
            self.sd.stop()
        for p in self.procs:
            stop_popen(p)

    def run_core(self, *args, own="K9TEST", **kw):
        a = ["--core", CORE_REPO, "--core-ref", CORE_REF, "--core-port", str(self.port), *self.BURST]
        if own:
            a += ["--own-address", own]
        return self.f.run(*a, *args, **kw)

    def install(self, *args, **kw):
        r = self.run_core(*args, **kw)
        self.assertEqual(r.returncode, 0, f"stdout:\n{r.stdout}\nstderr:\n{r.stderr}")
        return r

    def fake_systemd(self, **extra):
        self.sd = FakeSystemd(self.f, **extra)
        return self.sd

    def data(self, rel=""):
        return os.path.join(self.f.p("~/greybeard-ale/local"), rel)

    def lib(self, rel=""):
        return os.path.join(self.f.p("~/.local/lib/greybeard-ale"), rel)

    def launch(self):
        """Run the installed launcher as the unit would; return (process, first stdout line)."""
        env = {k: v for k, v in os.environ.items() if k != "NOTIFY_SOCKET"}
        p = subprocess.Popen([self.lib("appliance-core-launch")], stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, text=True, env=env, start_new_session=True)
        self.procs.append(p)
        return p, p.stdout.readline().strip()

    def core_json(self):
        with open(self.data("core.json")) as fh:
            return fh.read()

    def wait_status(self):
        for _ in range(50):
            st = gale_msg.status(self.port)
            if st.get("ok"):
                return st
            time.sleep(0.1)
        self.fail(f"the core did not answer on 127.0.0.1:{self.port}: {st}")

    def read(self, path):
        with open(path, "rb") as fh:
            return fh.read()

    def assert_only_allowed_calls(self, calls):
        """System calls touch appliance-core and getty@tty1 only (and daemon-reload);
        --user calls are is-active on the scanner's units and cat appliance-core only."""
        self.assertTrue(calls)
        for c in calls:
            w = c.split()
            if w[0] == "--user":
                self.assertIn((w[1], w[-1]), {("is-active", "ale-scan"), ("is-active", "ale-engine-link"),
                                              ("cat", "appliance-core.service")}, c)
            elif w != ["daemon-reload"]:
                self.assertIn(w[0], ("restart", "stop", "disable", "is-active", "show"), c)
                self.assertIn(w[-1], ("appliance-core.service", "getty@tty1.service"), c)

    # ---- the install, with --no-systemctl ----------------------------------------------
    def test_install(self):
        r = self.install()
        self.assertIn("staged copy: appliance-core --check runs", r.stdout)
        self.assertIn("--no-systemctl: daemon-reload, restart appliance-core and its checks skipped", r.stdout)
        for f in ("appliance-core", "appliance-core-launch"):
            self.assertTrue(os.access(self.lib(f), os.X_OK), f)
        self.assertTrue(os.path.isfile(self.lib("appliance.conf.default")))
        unit = self.read(self.f.p(UNIT)).decode()
        for line in ("User=%s" % os.environ.get("USER", ""), "Nice=10", "CPUQuota=25%", "Restart=on-failure",
                     "ExecStart=%s" % self.lib("appliance-core-launch"), "WantedBy=multi-user.target",
                     "Environment=HOME=%s LANG=C.UTF-8" % HOME):
            self.assertIn(line + "\n", unit)
        for key in ("After=", "Wants=", "Requires=", "BindsTo=", "PartOf="):
            self.assertNotIn("\n" + key, unit)
        self.assertEqual(os.readlink(self.f.p(WANTS)), "../appliance-core.service")
        self.assertIn(f" --core-port {self.port}\n", self.read(self.f.p(DROPIN)).decode())
        self.assertIn(f"core={self.core_commit}", self.read(self.f.p("~/gale-term/DEPLOYED_COMMIT")).decode().splitlines())
        launcher = self.read(self.lib("appliance-core-launch")).decode()
        self.assertIn(f"PORT={self.port}\n", launcher)
        self.assertIn(f"TX={self.f.p('~/.local/bin/gale-tx')}\n", launcher)
        self.assertFalse(any(".incoming." in x for x in self.f.files()))
        # --no-tx with --core: neither gale-tx nor m110a_tx_file is built, copied or run.
        self.assertFalse(os.path.exists(self.f.p("~/.local/bin/gale-tx")))
        self.assertFalse(os.path.exists(self.lib("m110a_tx_file")))
        self.assertNotIn("gale-tx with the new", r.stdout)

    def test_core_port_default(self):
        r = self.f.run("--core", CORE_REPO, "--core-ref", CORE_REF, "--own-address", "K9TEST", *self.BURST)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn(" --core-port 4100\n", self.read(self.f.p(DROPIN)).decode())

    def test_refuses_without_a_station(self):
        r = self.run_core(own=None)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("no station", r.stderr)
        self.assertFalse(os.path.exists(self.f.p(UNIT)))
        self.assertFalse(os.path.exists(self.f.p("~/gale-term")))
        # A station in the settings file is enough.
        with open(self.data("appliance.conf"), "w") as fh:
            fh.write("station = K9CONF\ntx-mode = 600S\n")
        self.install(own=None)

    def test_refuses_without_the_data_dir(self):
        f = Fake(build=self.build, data=False)
        r = f.run("--core", CORE_REPO, "--core-ref", CORE_REF, "--core-port", str(self.port), *self.BURST)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("no data directory", r.stderr)
        self.assertFalse(os.path.exists(f.p("~/gale-term")))

    def test_refuses_a_port_in_use(self):
        s = socket.socket()
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(("127.0.0.1", self.port))
        s.listen(1)
        try:
            r = self.run_core()
        finally:
            s.close()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn(f"port {self.port}", r.stderr)
        self.assertFalse(os.path.exists(self.f.p(UNIT)))
        self.assertFalse(os.path.exists(self.f.p("~/gale-term")))

    # ---- the launcher, run here --------------------------------------------------------
    def test_no_station(self):
        self.install()
        os.remove(self.data("own_address.txt"))
        p, line = self.launch()
        self.assertIn("no station", line)
        self.assertIn('"core": "no station"', self.core_json())
        self.assertIsNone(p.poll(), "the launcher must stay up in the no-station state")
        self.assertFalse(gale_msg.status(self.port).get("ok"))
        self.assertTrue(os.path.isfile(self.data("appliance.conf")))

    def test_refuses_programs_in_file(self):
        self.install()
        for key, value in REFUSED_KEYS:
            with open(self.data("appliance.conf"), "w") as fh:
                fh.write(f"station = K9TEST\ntx-mode = 600S\n{key} = {value}\n")
            p, line = self.launch()
            self.assertIn(f"bad settings: {key} is set", line)
            self.assertIn('"core": "bad settings"', self.core_json())
            self.assertIsNone(p.poll())
            p.terminate()
            p.wait(5)

    def test_runs_without_link_socket_and_fixed_places_win(self):
        """No scanner socket; an outbox named in the file is ignored, and a send leaves the
        burst only in DIR/core/outbox."""
        self.install()
        elsewhere = os.path.join(self.f.base, "elsewhere")
        conf = self.read(self.lib("appliance.conf.default")).decode()
        with open(self.data("appliance.conf"), "w") as fh:
            fh.write(conf + f"outbox = {elsewhere}\napi-port = 1\n")
        tx = self.f.p("~/.local/bin/gale-tx")
        os.makedirs(os.path.dirname(tx), exist_ok=True)
        with open(tx, "w") as fh:
            fh.write(FAKE_GALE_TX)
        os.chmod(tx, 0o755)
        self.assertFalse(os.path.exists(self.f.p("run/user/%d/ale-scan.sock" % os.getuid())))

        p, line = self.launch()
        self.assertTrue(line.startswith("appliance-core starting: "), line)
        self.assertIn(f"--outbox {self.data('core/outbox')} ", line)
        self.assertIn("--station K9TEST", line)
        self.assertEqual(self.wait_status().get("station"), "K9TEST")
        self.assertIn('"core": "running"', self.core_json())
        r = gale_msg.send(self.port, "STA-B", "R", "INSTALL TEST")
        self.assertTrue(r.get("ok"), r)
        out = self.data("core/outbox")
        for _ in range(50):
            if any(n.endswith(".wav") for n in os.listdir(out)):
                break
            time.sleep(0.1)
        self.assertTrue(any(n.endswith(".wav") for n in os.listdir(out)), os.listdir(out))
        self.assertFalse(os.path.exists(elsewhere))
        self.assertIsNone(p.poll(), "the core must keep running with no link socket")

    # ---- with a fake systemctl ------------------------------------------------------------
    def test_systemctl_calls_and_order(self):
        sd = self.fake_systemd()
        r = self.install(systemctl=True, env=sd.env)
        self.assertIn(f"appliance-core: active, answering on 127.0.0.1:{self.port}", r.stdout)
        for u in ("ale-scan", "ale-engine-link"):
            self.assertIn(f"{u} on testhost before: active", r.stdout)
            self.assertIn(f"{u} on testhost after: active", r.stdout)
        self.assert_only_allowed_calls(sd.calls())
        self.assertEqual(sd.changes(), ["daemon-reload", "restart appliance-core.service",
                                        "daemon-reload", "restart getty@tty1.service"])
        self.assertIn("--user cat appliance-core.service", sd.calls())
        self.assertEqual(self.wait_status().get("station"), "K9TEST")
        # Again (a reinstall): the port is held by this installer's own core, which is allowed.
        r = self.install(systemctl=True, env=sd.env)
        self.assert_only_allowed_calls(sd.calls())
        self.assertEqual(self.wait_status().get("station"), "K9TEST")

    def test_core_failure_leaves_tty1_as_it_was(self):
        """gale-term without the core first; then a core that never answers (a settings
        file it refuses): the run stops with the journal, and tty1's drop-in and gale-term's
        files are byte for byte as they were, and getty@tty1 is not restarted."""
        r = self.f.run()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        before = {p: self.read(self.f.p(p)) for p in (DROPIN, "~/gale-term/gale_term.py", "~/gale-term/DEPLOYED_COMMIT")}
        with open(self.data("appliance.conf"), "w") as fh:
            fh.write("station = K9TEST\ntx-mode = 600S\ntx-arg = --x\n")
        sd = self.fake_systemd(GALE_CORE_WAIT_S="2")
        r = self.run_core(systemctl=True, env=sd.env)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("nothing listened on 127.0.0.1:", r.stderr)
        self.assertIn("appliance-core not started; bad settings: tx-arg is set", r.stderr)  # the journal
        self.assertIn("tty1 was not touched", r.stderr)
        for p, data in before.items():
            self.assertEqual(self.read(self.f.p(p)), data, p)
        self.assertNotIn("restart getty@tty1.service", sd.calls())
        self.assert_only_allowed_calls(sd.calls())
        # The failed core is stopped and disabled, not left restarting; its files stay.
        self.assertEqual(sd.changes(), ["daemon-reload", "restart appliance-core.service",
                                        "stop appliance-core.service", "disable -q appliance-core.service"])
        self.assertIn("stopped and disabled appliance-core", r.stderr)
        self.assertEqual(subprocess.run(["systemctl", "is-active", "appliance-core.service"], env=sd.env,
                                        capture_output=True, text=True).stdout.strip(), "failed")
        self.assertTrue(os.path.exists(self.lib("appliance-core")))
        self.assertTrue(os.path.exists(self.f.p(UNIT)))

    def test_user_unit_refused(self):
        sd = self.fake_systemd(FAKE_USER_CORE="1")
        r = self.run_core(systemctl=True, env=sd.env)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("user unit appliance-core", r.stderr)
        self.assertEqual(sd.changes(), [])
        self.assertFalse(os.path.exists(self.f.p("~/gale-term")))
        self.assertFalse(os.path.exists(self.f.p(UNIT)))

    def test_user_unit_check_error_refused(self):
        sd = self.fake_systemd(FAKE_USER_CAT_ERROR="1")
        r = self.run_core(systemctl=True, env=sd.env)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("cannot check for a user unit appliance-core", r.stderr)
        self.assertIn("Access denied", r.stderr)
        self.assertEqual(sd.changes(), [])
        self.assertFalse(os.path.exists(self.f.p("~/gale-term")))
        self.assertFalse(os.path.exists(self.f.p(UNIT)))

    def test_remove_core(self):
        sd = self.fake_systemd()
        self.install(systemctl=True, env=sd.env)
        self.wait_status()
        unit, dropin = self.read(self.f.p(UNIT)), self.read(self.f.p(DROPIN))
        n = len(sd.calls())
        r = self.f.run("--remove-core", systemctl=True, env=sd.env)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        new = sd.calls()[n:]
        self.assert_only_allowed_calls(new)
        self.assertEqual([c for c in new if c.split()[0] not in ("is-active", "show", "--user")],
                         ["stop appliance-core.service", "disable -q appliance-core.service",
                          "daemon-reload", "restart getty@tty1.service"])
        self.assertFalse(os.path.exists(self.f.p(UNIT)))
        self.assertFalse(os.path.lexists(self.f.p(WANTS)))
        d = self.read(self.f.p(DROPIN)).decode()
        self.assertNotIn("--core-port", d)
        self.assertEqual(d, dropin.decode().replace(f" --core-port {self.port}", ""))
        bk = self.f.backups()[-1]
        self.assertEqual(self.read(os.path.join(bk, "appliance-core.service")), unit)
        self.assertEqual(self.read(os.path.join(bk, "gale-term.conf")), dropin)
        self.assertTrue(os.path.exists(self.lib("appliance-core")))
        self.assertTrue(os.path.exists(self.data("core")))
        self.assertFalse(gale_msg.status(self.port).get("ok"))

    def test_uninstall(self):
        self.install()
        unit = self.read(self.f.p(UNIT))
        r = self.f.run("--uninstall")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse(os.path.exists(self.f.p(UNIT)))
        self.assertFalse(os.path.lexists(self.f.p(WANTS)))
        self.assertFalse(os.path.exists(self.f.p(DROPIN)))
        self.assertEqual(self.read(os.path.join(self.f.backups()[-1], "appliance-core.service")), unit)
        self.assertTrue(os.path.exists(self.lib("appliance-core")))
        r = self.f.run("--uninstall")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("no appliance-core unit", r.stdout)

    def test_reinstall_keeps_settings_and_backs_up(self):
        self.install()
        with open(self.data("appliance.conf"), "w") as fh:
            fh.write("station = MINE\n")
        self.install()
        self.assertEqual(self.read(self.data("appliance.conf")), b"station = MINE\n")
        bk = self.f.backups()[-1]
        for f in ("appliance-core", "appliance-core-launch", "appliance.conf.default", "appliance-core.service",
                  "gale-term.conf", "gale_term.py", "DEPLOYED_COMMIT"):
            self.assertTrue(os.path.exists(os.path.join(bk, f)), f)


if __name__ == "__main__":
    unittest.main(verbosity=2)
