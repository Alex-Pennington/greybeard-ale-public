#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""python3 -I tests/test_pc_ale_pi.py"""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import pc_ale_pi as pi  # noqa: E402

sc = pi.sc
LABEL = "alpha-test"


class Pi(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR") or pi.ts.REPO)
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.root = str(self.base / "stations")
        self.enterContext(patch.dict(os.environ, {"GALE_PI_OUT": tmp.name, sc.TESTERS_ENV: tmp.name + "/unused"}))
        sc.cmd_new(self.root, LABEL, out=lambda _: None)
        for key, value in (("access.ssh_host", "tester-example"), ("radio.family", "icom-pcr"),
                           ("radio.data_file", "pcr2500.json"), ("cat.port", "/dev/example"),
                           ("sound_card.device", "plughw:CARD=EXAMPLE,DEV=0")):
            self.field(key, value)
        for name in ("ale-engine", "ale-scan"):
            (self.base / name).write_bytes(b"\x7fELF\x02\x01" + bytes(12) + b"\xb7\x00")
        self.host_rc = 0
        self.arch = "aarch64"
        self.enterContext(patch.object(pi.ts, "remote_input", side_effect=self.probe))
        self.enterContext(patch.object(pi.ts, "stop", side_effect=AssertionError))
        self.enterContext(patch.object(pi, "upload", side_effect=AssertionError))
        self.files = {}
        render = pi.payload

        def capture(*args):
            self.files = render(*args)
            return self.files

        self.enterContext(patch.object(pi, "payload", side_effect=capture))

    def field(self, key, value):
        sc.cmd_set(self.root, LABEL, key, value, out=lambda _: None)

    def probe(self, host, command, data, step):
        self.assertEqual(host, "tester-example")
        if "uname -m" in command:
            return 0, self.arch + " operator /home/operator"
        self.assertIn("test -x", command)
        self.source = data.strip()
        return self.host_rc, ""

    def dry(self, *options, rc=0):
        lines = []
        result = pi.main(["--private-root", self.root, "install", LABEL, "--dry-run",
                          "--station-address", "EXAMPLE", *options], out=lines.append)
        self.assertEqual(result, rc, lines)
        return "\n".join(lines)

    def test_default(self):
        preview = self.dry()
        self.assertEqual(self.source, "/home/operator/pc-ale-2/src")
        for name in pi.ALL.split():
            self.assertIn(name, preview)
            self.assertIn(b"User=operator\n", self.files[name])
        for name in ("radio_cat.py", "radio_drivers.py", "radio_mode.py", "cat_guard.py", "pcr2500.json"):
            self.assertIn("scan/" + name, self.files)
        self.assertIn(b"--listen 127.0.0.1:7373", self.files["ale-engine.service"])
        scan = self.files["ale-scan.service"]
        self.assertIn(b"--source cat-audio --plan hfn-amateur", scan)
        self.assertIn(b"--cat-port /dev/example --audio-device plughw:CARD=EXAMPLE,DEV=0", scan)
        self.assertIn(b"--port 4101 --screen-dir", self.files["pcale-host.service"])
        self.assertNotIn("EXAMPLE", preview)
        self.assertNotIn("/dev/example", preview)
        self.assertNotIn("etc/snapshot.env", self.files)
        self.assertTrue(preview.endswith(pi.CORE))
        self.assertEqual(self.files["etc/station.conf"].decode(), """station = EXAMPLE
emcon = on
db-dir = /home/operator/pc-ale-2/run/local
gale-dir = /home/operator/pc-ale-2/run/local
words = /home/operator/pc-ale-2/run/local/words.jsonl
link-socket = /home/operator/pc-ale-2/run/ale-scan.sock
spectrum = off
""")

    def test_plan_ignores_extra_groups(self):
        self.field(pi.ts.EXTRA_FILE, str(self.base / "missing.qrg"))
        self.field(pi.ts.EXTRA_GROUPS, "Extra")
        self.field(pi.ts.EXTRA_SERVICE, "mars")
        with patch.object(pi.ts, "extra_sets", side_effect=AssertionError):
            self.dry()
        lines = self.files["scan/hfn-amateur"].decode().splitlines()
        self.assertIn("receiver audio", lines)
        channels = [s.split() for s in lines if s.startswith("chan ")]
        self.assertEqual({c[3] for c in channels}, {"amateur"})
        hfn = Path(pi.ts.PLAN).read_text().splitlines()
        self.assertEqual([c[1] for c in channels], [s.split()[1] for s in hfn if s.startswith("chan ")])

    def test_options(self):
        path = self.base / "list"
        path.write_text("private list")
        preview = self.dry("--pcale-src", "/opt/example", "--favourites", str(path),
                           "--exclude-addresses", str(path), "--spectrum", "on",
                           "--snapshot-url", "https://example.invalid/post")
        self.assertTrue(preview.endswith(pi.ALL))
        self.assertNotIn("example.invalid", preview)
        self.assertNotIn("private list", preview)
        self.assertIn(b"/opt/example/tools/pcale-snapshot.mjs --url ${SNAPSHOT_URL}", self.files[pi.SNAP])
        self.assertIn(b"https://example.invalid/post", self.files["etc/snapshot.env"])
        self.assertIn(b"spectrum = on", self.files["etc/station.conf"])
        for key in ("favourites", "exclude-addresses"):
            self.assertEqual(self.files[f"etc/{key}.txt"], b"private list")
            self.assertIn(f"{key} = /home/operator/pc-ale-2/etc/{key}.txt", preview)

    def test_refuse_host(self):
        self.host_rc = 1
        self.assertIn("scripts/build-host.sh", self.dry(rc=2))
        self.arch = "x86_64"
        self.assertIn("AArch64", self.dry(rc=2))

    def test_refuse_binaries(self):
        for name in ("ale-engine", "ale-scan"):
            path = self.base / name
            old = path.read_bytes()
            path.write_bytes(old[:18] + b"\x3e\x00")
            self.assertIn(name, self.dry(rc=2))
            path.write_bytes(old)

    def test_refuse_missing_receiver_fields(self):
        for key in ("cat.port", "sound_card.device", "radio.data_file", "radio.family"):
            with self.subTest(key=key):
                _, profile, _ = sc.load_instance(self.root, LABEL)
                section, field = key.split(".")
                profile[section][field] = sc.UNKNOWN
                with patch.object(pi.ts, "station", return_value=("tester-example", profile)):
                    self.assertIn("refused", self.dry(rc=2))

    def test_refuse_injection(self):
        self.dry("--station-address", "EXAMPLE\nemcon = off", rc=2)
        self.dry("--snapshot-url", "https://example.invalid/\nOTHER=value", rc=2)
        self.dry("--pcale-src", "/opt/example\nExecStart=bad", rc=2)


if __name__ == "__main__":
    unittest.main()
