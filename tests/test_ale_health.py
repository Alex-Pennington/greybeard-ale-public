#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""tools/ale_health.py on a host with a scanner and on one with none (--no-scanner), and the
station records script's GALE_NO_SCANNER. Runs the script as a process on a directory under .tmp/."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
TMP = os.path.join(REPO, ".tmp")
HEALTH = os.path.join(REPO, "tools", "ale_health.py")


class AleHealth(unittest.TestCase):
    def setUp(self):
        os.makedirs(TMP, exist_ok=True)
        self.d = tempfile.mkdtemp(prefix="ale_health.", dir=TMP)
        self.addCleanup(shutil.rmtree, self.d, True)

    def run_it(self, *args):
        r = subprocess.run([sys.executable, "-I", HEALTH, "--dir", self.d, *args], capture_output=True, text=True, timeout=30)
        with open(os.path.join(self.d, "health.json")) as f:
            return r, json.load(f)

    def test_a_host_with_a_scanner_and_no_engine_status_warns(self):
        r, h = self.run_it()
        self.assertEqual(r.returncode, 3)  # ale_health.WARN_EXIT: a warn, not a crash (exit 1)
        self.assertEqual(h["state"], "warn")
        self.assertTrue(any("no engine status file" in p for p in h["problems"]))

    def test_no_scanner_is_ok_and_says_so(self):
        r, h = self.run_it("--no-scanner")
        self.assertEqual((r.returncode, h["state"], h["problems"]), (0, "ok", []))
        self.assertIn("none on this host", h["scanner"])

    def test_no_scanner_skips_the_engine_and_front_end_checks_even_with_a_status_file(self):
        with open(os.path.join(self.d, "engine_status.json"), "w") as f:
            json.dump({"t": 1, "connected": False, "last_frame": 0, "visits": 0, "words": 0, "connects": 0,
                       "audio_channel_s": 0}, f)
        r, h = self.run_it("--no-scanner")
        self.assertEqual((r.returncode, h["problems"]), (0, []))

    def test_the_front_end_message_names_no_host(self):
        with open(os.path.join(self.d, "engine_status.json"), "w") as f:
            json.dump({"t": __import__("time").time(), "connected": False, "last_frame": 0, "visits": 0,
                       "words": 0, "connects": 0, "audio_channel_s": 0}, f)
        _, h = self.run_it()
        self.assertIn("front end (ale-scan) not connected", h["problems"])
        self.assertFalse(any("Gangleri" in p for p in h["problems"]))

    def test_the_records_script_passes_no_scanner_from_its_environment(self):
        # The same stand-in layout as tests/test_ale_scan_gangleri.py StationRecords, reduced to one run.
        repo = os.path.join(self.d, "repo")
        for sub in ("scripts", "tools"):
            os.makedirs(os.path.join(repo, sub))
        for n in ("ale_records_station.sh", "lib_store.sh"):
            shutil.copy(os.path.join(REPO, "scripts", n), os.path.join(repo, "scripts"))
        with open(os.path.join(repo, "tools", "ale_health.py"), "w") as f:
            f.write("import os, sys\nopen(os.path.join(os.path.dirname(__file__), '..', 'health.args'), 'a')"
                    ".write(' '.join(sys.argv[1:]) + '\\n')\n")
        bindir = os.path.join(self.d, "bin")
        os.makedirs(bindir)
        with open(os.path.join(bindir, "mountpoint"), "w") as f:
            f.write("#!/bin/sh\nexit 1\n")
        os.chmod(os.path.join(bindir, "mountpoint"), 0o755)
        for env_extra, want in (({}, False), ({"GALE_NO_SCANNER": "1"}, True)):
            e = {k: v for k, v in os.environ.items() if not k.startswith("GALE_")}
            e.update(PATH=bindir + os.pathsep + e.get("PATH", "/usr/bin:/bin"), HOME=self.d, **env_extra)
            subprocess.run(["bash", os.path.join(repo, "scripts", "ale_records_station.sh"), "health"], env=e,
                           cwd=repo, capture_output=True, text=True, timeout=30)
            with open(os.path.join(repo, "health.args")) as f:
                last = f.read().splitlines()[-1]
            self.assertEqual("--no-scanner" in last, want, last)


if __name__ == "__main__":
    unittest.main()
