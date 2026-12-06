#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""CMakeLists.txt GALE_REPLAY_ONLY: a build for another host links no SDRplay API, even on a host
that has it, and no librtlsdr either. GALE_SDRPLAY=OFF leaves the RSP2 out and keeps the RTL-SDR;
GALE_REQUIRE_RTLSDR stops the configure when librtlsdr is not there. Configures only (no
compile); reads the link line cmake wrote for ale-scan."""
import os
import shutil
import subprocess
import tempfile
import unittest

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
TMP = os.path.join(REPO, ".tmp")


@unittest.skipUnless(shutil.which("cmake"), "no cmake")
class ReplayOnly(unittest.TestCase):
    def configure(self, *flags, ok=True):
        os.makedirs(TMP, exist_ok=True)
        b = tempfile.mkdtemp(prefix="cmake_replay_only.", dir=TMP)
        self.addCleanup(shutil.rmtree, b, True)
        r = subprocess.run(["cmake", "-S", REPO, "-B", b, "-DCMAKE_BUILD_TYPE=Release", *flags],
                           capture_output=True, text=True, timeout=300)
        if not ok:
            self.assertNotEqual(r.returncode, 0, r.stdout)
            return r.stdout + r.stderr, None
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        link = None
        for root, _, files in os.walk(os.path.join(b, "CMakeFiles", "ale-scan.dir")):
            if "link.txt" in files:
                link = open(os.path.join(root, "link.txt")).read()
        self.assertIsNotNone(link, "no link line for ale-scan")
        return r.stdout, link

    def test_replay_only_links_no_sdrplay_whatever_the_host_has(self):
        out, link = self.configure("-DGALE_REPLAY_ONLY=ON")
        self.assertIn("GALE_REPLAY_ONLY: ale-scan builds with --replay only", out)
        self.assertNotIn("sdrplay", link.lower())
        self.assertNotIn("rtlsdr", link.lower())

    def test_the_rtlsdr_is_linked_where_found_and_alone_without_the_sdrplay_api(self):
        out, link = self.configure("-DGALE_SDRPLAY=OFF")
        self.assertIn("GALE_SDRPLAY off", out)
        self.assertNotIn("sdrplay", link.lower())
        if "librtlsdr: " in out:
            self.assertIn("rtlsdr", link)
        else:
            self.assertIn("librtlsdr not found", out)
            self.assertNotIn("rtlsdr", link.lower())

    def test_requiring_the_rtlsdr_with_replay_only_is_refused(self):
        out, _ = self.configure("-DGALE_REPLAY_ONLY=ON", "-DGALE_REQUIRE_RTLSDR=ON", ok=False)
        self.assertIn("GALE_REPLAY_ONLY keeps librtlsdr out", out)

    def test_the_default_still_uses_the_api_where_it_is_installed(self):
        out, link = self.configure()
        if "SDRplay API: " in out:
            self.assertIn("sdrplay_api", link)
        else:
            self.assertNotIn("sdrplay", link.lower())


if __name__ == "__main__":
    unittest.main()
