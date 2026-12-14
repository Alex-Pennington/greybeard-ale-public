# SPDX-License-Identifier: GPL-3.0-or-later
"""Inspect the actual factory inputs without downloading, compiling or starting a VM."""
import filecmp
import json
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[1]


class FactoryProfile(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        # Model a pinned checkout with a downstream sibling, even when the
        # harness puts its temporary directories inside its own worktree.
        self.pin = self.base / "pin"
        for path in ("image", "apps/gale-web/kiosk"):
            shutil.copytree(REPO / path, self.pin / path)
        (self.pin / "scripts").mkdir()
        for name in ("build_image.sh", "install_gale_kiosk.sh", "image_profile.py", "profile_boot_check.py"):
            shutil.copy2(REPO / "scripts" / name, self.pin / "scripts")
        self.profile = self.base / "external profile"
        shutil.copytree(REPO / "tests/fixtures/image-profile", self.profile)
        self.work = self.base / "build area"

    def build(self, *options, error=False):
        before = {p: p.stat().st_mtime_ns for p in self.pin.rglob("*")}
        result = subprocess.run(
            ["bash", self.pin / "scripts/build_image.sh", "--worktree", "--config-only",
             "--work-dir", self.work, *options], cwd=self.base, capture_output=True, text=True)
        self.assertEqual(before, {p: p.stat().st_mtime_ns for p in self.pin.rglob("*")})
        if error:
            self.assertNotEqual(result.returncode, 0)
            return result.stderr
        self.assertEqual(result.returncode, 0, result.stderr)
        plan = Path(result.stdout.strip())
        self.assertEqual(plan.parent, self.work / "tmp")
        for name in ("cloud", "buildvm", "image"):
            self.assertTrue((self.work / name).is_dir())
        self.assertEqual(list((self.work / "cloud").iterdir()), [])
        self.assertEqual(list((self.work / "buildvm").iterdir()), [self.work / "buildvm/lock"])
        return plan

    def test_vm_memory(self):
        for options, expected in [((), "5120"), (("--profile", self.profile), "12288"),
                                  (("--vm-mem", "14336", "--profile", self.profile), "14336"),
                                  (("--vm-mem", "6144"), "6144")]:
            with self.subTest(options=options):
                self.assertEqual((self.build(*options) / "vm-mem").read_text().strip(), expected)

    def test_default(self):
        plan = self.build()
        source = self.pin / "image"
        image = plan / "image"
        files = lambda root: sorted(p.relative_to(root) for p in root.rglob("*") if p.is_file())
        self.assertEqual(files(source), files(image))
        for name in files(source):
            self.assertTrue(filecmp.cmp(source / name, image / name, shallow=False), name)
        self.assertEqual((plan / "targets").read_text().split(), ["ale-scan", "ale-engine"])
        tools = ("gale_term.py gale_ctl.py gale_msg.py lqa_db.py repair_captures.py daylog.py "
                 "ale_health.py gps_pps.py gale_key.py cat_guard.py radio_mode.py services.py "
                 "gale_voice.py sdr_input.py").split()
        self.assertEqual((plan / "install.list").read_text().splitlines(), [
            "755 bld/ale-scan opt/greybeard-ale/bin/ale-scan",
            "755 bld/ale-engine opt/greybeard-ale/bin/ale-engine",
            *[f"644 src/tools/{t} opt/greybeard-ale/tools/{t}" for t in tools],
            "644 src/LICENSE opt/greybeard-ale/LICENSE"])

    def test_profile(self):
        plan = self.build("--profile", self.profile)
        self.assertEqual((plan / "targets").read_text(), "ale-engine\n")
        self.assertEqual((plan / "install.list").read_text().splitlines(), [
            "755 bld/ale-engine opt/greybeard-ale/bin/ale-engine",
            "644 src/tools/sdr_input.py opt/greybeard-ale/tools/sdr_input.py",
            "644 src/LICENSE opt/greybeard-ale/LICENSE"])
        image = plan / "image"
        extra = image / "mkosi.extra"
        systemd = extra / "usr/lib/systemd"
        conf = (image / "mkosi.conf").read_text().split()
        for package in ("curl", "cage", "polkitd", "libpam-systemd"):
            self.assertIn(package, conf)
        self.assertIn("useradd --system --user-group", (image / "mkosi.postinst").read_text())
        for path in extra.rglob("*"):
            self.assertNotRegex(str(path.relative_to(extra)), r"gale[-_]term|appliance[-.]")
        for path in [image / "mkosi.postinst", *systemd.rglob("*.service"), *systemd.rglob("*.preset")]:
            active = "\n".join(line for line in path.read_text().splitlines() if not line.startswith("#"))
            self.assertNotRegex(active, r"gale[-_]term|appliance-core")
        preset = (systemd / "system-preset/20-screen.preset").read_text()
        for name in ("screen.service", "gale-kiosk.service"):
            self.assertIn("enable " + name, preset)
            self.assertIn("systemctl preset " + name, (image / "mkosi.postinst").read_text())
            self.assertTrue((systemd / "system" / name).is_file())
        self.assertEqual((extra / "opt/screen/status").read_text(), "ok\n")
        check = (systemd / "system/gale-boot-check.service").read_text()
        self.assertIn("After=screen.service gale-kiosk.service", check)
        self.assertIn("gale-boot-check http://127.0.0.1:4101/status screen.service gale-kiosk.service", check)
        self.assertTrue((extra / "opt/greybeard-ale/libexec/gale-boot-check").stat().st_mode & 0o111)
        kiosk = (systemd / "system/gale-kiosk.service").read_text()
        self.assertIn("TTYPath=/dev/tty1", kiosk)
        self.assertIn("GALE_KIOSK_URL=http://127.0.0.1:4101/", kiosk)
        self.assertNotIn("index.html", kiosk)
        self.assertTrue((extra / "etc/pam.d/gale-kiosk").is_file())
        self.assertTrue((extra / "opt/gale/kiosk/gale-kiosk-launch").stat().st_mode & 0o111)

    def test_kiosk_url(self):
        config = self.profile / "profile.json"
        data = json.loads(config.read_text())
        data["kiosk_url"] = "http://127.0.0.1:8200/"
        config.write_text(json.dumps(data))
        extra = self.build("--profile", self.profile) / "image/mkosi.extra"
        for path in ("opt/gale/kiosk/wait.js", "opt/gale/kiosk/wait.html",
                     "etc/chromium/policies/managed/gale-kiosk.json", "usr/lib/systemd/system/gale-kiosk.service"):
            self.assertIn("127.0.0.1:8200", (extra / path).read_text())
            self.assertNotIn("127.0.0.1:4101", (extra / path).read_text())

    def test_refusals(self):
        link = self.base / "alias"
        link.symlink_to(self.pin)
        for option in ("--work-dir", "--vm-dir", "--out"):
            self.assertIn("outside", self.build("--profile", self.profile, option, link / "bad", error=True))
        self.assertIn("excludes", self.build("--profile", self.profile, "--core", ".", error=True))
        config = self.profile / "profile.json"
        config.write_text(config.read_text().replace("sdr_input.py", "../escape.py"))
        self.assertIn("invalid tools", self.build("--profile", self.profile, error=True))

    def test_health_requires_both_units_and_status(self):
        sample = runpy.run_path(str(self.pin / "scripts/profile_boot_check.py"))["sample"]
        active = "ActiveState=active\nSubState=running\nMainPID=42\nNRestarts=0\n"
        with patch("subprocess.check_output") as show, patch("http.client.HTTPConnection") as http, \
                patch("subprocess.run") as browser:
            browser.return_value.returncode = 0
            response = http.return_value.getresponse.return_value
            response.status = 200
            args = ("http://127.0.0.1:4101/status", ["screen.service", "gale-kiosk.service"])
            show.side_effect = ["inactive", "inactive", active, active]
            self.assertEqual(sample(*args), [("42", "0"), ("42", "0")])
            http.return_value.request.assert_called_once_with("GET", "/status")
            show.side_effect = ["inactive", "inactive", active, active.replace("running", "dead")]
            with self.assertRaisesRegex(ValueError, "gale-kiosk"):
                sample(*args)
            show.side_effect = ["inactive", "inactive", active, active]
            browser.return_value.returncode = 1
            with self.assertRaisesRegex(ValueError, "chromium"):
                sample(*args)
            browser.assert_called_with(
                ["pgrep", "-u", "gale-kiosk", "-x", "chromium"],
                stdout=subprocess.DEVNULL)
            browser.return_value.returncode = 0
            show.side_effect = ["inactive", "inactive", active, active]
            response.status = 503
            with self.assertRaisesRegex(ValueError, "503"):
                sample(*args)


if __name__ == "__main__":
    unittest.main()
