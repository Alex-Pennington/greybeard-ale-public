#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests for scripts/store_first_run.sh: detection, display and refusal, on fake lsblk JSON.

  python3 -I tests/test_store_first_run.py

Every run sets STORE_LSBLK_JSON to a fixture in tests/data/store_first_run/, so the script
reads that file instead of the machine's disks and never goes past its display step: with
--dry-run it exits 0, and without it exits 3. PATH starts with a directory of stand-ins for
lsblk, wipefs, parted, mkfs.ext4, blkid, udevadm, findmnt, systemctl, mount and chown. Each
one only records that it was called, and the tests check that none was. The runs start a
new session, so the script has no terminal to read a confirmation from, except in the
confirmation tests: they run it on a pseudo-terminal of their own and answer the two erase
questions there. Nothing here formats, mounts or writes outside the repo's .tmp/.
"""
import os
import pty
import select
import time
import stat
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
SCRIPT = os.path.join(REPO, "scripts", "store_first_run.sh")
FIX = os.path.join(HERE, "data", "store_first_run")
TMP = os.path.join(REPO, ".tmp")
SHIMS = ["lsblk", "wipefs", "parted", "mkfs.ext4", "mkfs", "blkid", "udevadm", "findmnt",
         "systemctl", "mount", "chown", "sgdisk", "dd"]


class StoreFirstRun(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.scratch = tempfile.mkdtemp(prefix="store-first-run.", dir=TMP)
        cls.shim = os.path.join(cls.scratch, "bin")
        cls.marker = os.path.join(cls.scratch, "called")
        os.makedirs(cls.shim)
        for name in SHIMS:
            p = os.path.join(cls.shim, name)
            with open(p, "w") as f:
                f.write(f"#!/bin/sh\necho \"{name} $*\" >> '{cls.marker}'\nexit 1\n")
            os.chmod(p, stat.S_IRWXU)

    def run_script(self, fixture, *args):
        env = dict(os.environ)
        env["PATH"] = self.shim + os.pathsep + env.get("PATH", "")
        if fixture is not None:
            env["STORE_LSBLK_JSON"] = os.path.join(FIX, fixture + ".json")
        env.pop("SUDO_USER", None)
        r = subprocess.run(["bash", SCRIPT, *args], env=env, stdin=subprocess.DEVNULL,
                           capture_output=True, text=True, timeout=60, start_new_session=True)
        return r

    def assert_nothing_called(self):
        self.assertFalse(os.path.exists(self.marker),
                         "a disk tool was called: " + (open(self.marker).read()
                                                       if os.path.exists(self.marker) else ""))

    def tearDown(self):
        self.assert_nothing_called()

    # ---- found, and shown --------------------------------------------------------
    def test_found_shows_disk_and_what_is_erased(self):
        r = self.run_script("unmounted_exfat", "--dry-run")
        self.assertEqual(r.returncode, 0, r.stderr)
        out = r.stdout
        for want in ("/dev/sda", "model WDC WD2003FZEX-00SRLA0", "serial WD-WMC6N0J48614",
                     "2000.4 GB", "transport sata", "/dev/sda1", "fs exfat", "label Black",
                     "uuid 8AFE-6AA3", "a format ERASES everything on /dev/sda",
                     "dry run: nothing was changed"):
            self.assertIn(want, out)
        self.assertNotIn("nvme0n1", out)
        self.assertNotIn("Erase this disk", out + r.stderr)

    def test_ready_store_is_not_formatted(self):
        r = self.run_script("ready", "--dry-run")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('already carries ext4 "greybeard-store" on /dev/sda1', r.stdout)
        self.assertNotIn("ERASES", r.stdout)

    def test_ready_store_mounted_at_its_own_place_is_a_second_run(self):
        r = self.run_script("ready_mounted", "--dry-run")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("is not formatted", r.stdout)

    # ---- refusals ------------------------------------------------------------------
    REFUSALS = {
        "mounted_exfat": "/dev/sda1 is mounted at /media/station/Black",
        "nvme_match": "/dev/nvme1n1 is an NVMe device",
        "two_matches": "2 disks have serial WD-WMC6N0J48614",
        "none": "no disk has serial WD-WMC6N0J48614",
        "wrong_size": "no disk has serial WD-WMC6N0J48614",
        "ready_mounted_elsewhere": "/dev/sda1 is mounted at /mnt",
        "store_mounted_two_parts": "/dev/sda1 is mounted at /srv/greybeard-store",
        "lvm": "/dev/sda1 is in use by LVM",
        "luks": "/dev/sda1 is a LUKS volume",
        "swap": "/dev/sda2 is swap",
        "injected_label": "device sda1 has a control character in its label field",
        "null_serial": "no disk has serial WD-WMC6N0J48614",
        "old_mountpoint_key": "/dev/sda1 is mounted at /media/station/Black",
    }

    def test_refusals_dry_run(self):
        for fixture, why in self.REFUSALS.items():
            with self.subTest(fixture=fixture):
                r = self.run_script(fixture, "--dry-run")
                self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
                self.assertIn("refusing: ", r.stderr)
                self.assertIn(why, r.stderr)
                self.assertIn("nothing was changed", r.stderr)
                self.assertNotIn("dry run", r.stdout)

    def test_refusals_without_dry_run(self):
        for fixture, why in self.REFUSALS.items():
            with self.subTest(fixture=fixture):
                r = self.run_script(fixture)
                self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
                self.assertIn(why, r.stderr)
                self.assertNotIn("Erase this disk", r.stdout + r.stderr)

    def test_injected_label_forges_no_record(self):
        # The label carries "\nerase\t/dev/nvme0n1". It must refuse before anything is
        # shown, so no line of the output can be a forged record or name the NVMe.
        for args in (("--dry-run",), ()):
            with self.subTest(args=args):
                r = self.run_script("injected_label", *args)
                self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
                self.assertIn("control character", r.stderr)
                self.assertNotIn("ERASES", r.stdout)
                self.assertNotIn("/dev/nvme0n1", r.stdout)
                self.assertNotIn("Erase this disk", r.stdout + r.stderr)

    def test_old_mountpoint_key_unmounted_is_found(self):
        r = self.run_script("old_mountpoint_key_unmounted", "--dry-run")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("a format ERASES everything on /dev/sda", r.stdout)
        self.assertIn("/dev/sda1", r.stdout)

    def test_several_partitions_all_listed_for_erase(self):
        r = self.run_script("several_parts", "--dry-run")
        self.assertEqual(r.returncode, 0, r.stderr)
        # An ext4 "greybeard-store" among other partitions is not a ready store.
        self.assertNotIn("is not formatted", r.stdout)
        self.assertIn("(/dev/sda3 /dev/sda2 /dev/sda1)", r.stdout)
        for want in ("label System Reserved", "label Data", "label greybeard-store"):
            self.assertIn(want, r.stdout)

    def test_no_match_lists_the_disks_seen(self):
        r = self.run_script("none", "--dry-run")
        self.assertIn("disks seen (2):", r.stdout)
        self.assertIn("/dev/nvme0n1", r.stdout)
        self.assertIn("/dev/sdb", r.stdout)

    # ---- test input never acts -------------------------------------------------------
    def test_fixture_without_dry_run_stops_after_display(self):
        for fixture in ("ready", "ready_mounted"):
            with self.subTest(fixture=fixture):
                r = self.run_script(fixture)
                self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
                self.assertIn("test input never formats or mounts", r.stdout)
                self.assertNotIn("Erase this disk", r.stdout + r.stderr)

    def test_format_without_terminal_is_not_confirmed(self):
        r = self.run_script("unmounted_exfat")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("no terminal to confirm on", r.stderr)
        self.assertIn("nothing was changed", r.stderr)

    # ---- the erase confirmation, on a terminal (section 11, Finding 4) ------------------
    def run_on_tty(self, fixture, answers):
        """Run without --dry-run on a pty of its own; send each answer after its prompt."""
        env = dict(os.environ)
        env["PATH"] = self.shim + os.pathsep + env.get("PATH", "")
        env["STORE_LSBLK_JSON"] = os.path.join(FIX, fixture + ".json")
        env.pop("SUDO_USER", None)
        pid, fd = pty.fork()
        if pid == 0:
            os.execvpe("bash", ["bash", SCRIPT], env)
        out, pending, deadline = b"", list(answers), time.time() + 30
        prompts = [b"[y/N] ", b"anything else to stop: "]
        while time.time() < deadline:
            r, _, _ = select.select([fd], [], [], 0.5)
            if r:
                try:
                    chunk = os.read(fd, 4096)
                except OSError:
                    break
                if not chunk:
                    break
                out += chunk
            n = len(answers) - len(pending)
            if pending and n < len(prompts) and out.count(prompts[n]) > 0:
                os.write(fd, pending.pop(0).encode() + b"\n")
        _, status = os.waitpid(pid, 0)
        os.close(fd)
        return os.waitstatus_to_exitcode(status), out.decode(errors="replace")

    def test_erase_confirmed_by_yes_and_ERASE(self):
        rc, out = self.run_on_tty("unmounted_exfat", ["y", "ERASE"])
        self.assertEqual(rc, 3, out)
        self.assertIn("Erase this disk and make it the station data store? [y/N]", out)
        self.assertIn("type ERASE to erase /dev/sda (serial WD-WMC6N0J48614)", out)
        self.assertIn("erase confirmed for /dev/sda", out)
        self.assertIn("test input never formats or mounts", out)

    def test_erase_not_confirmed(self):
        cases = {
            "empty first answer": [""],
            "no": ["n"],
            "something else": ["sure"],
            "yes, then lower case erase": ["yes", "erase"],
            "yes, then the serial": ["y", "WD-WMC6N0J48614"],
            "yes, then nothing": ["y", ""],
            "yes, then ERASE with a space": ["y", " ERASE"],
        }
        for name, answers in cases.items():
            with self.subTest(case=name):
                rc, out = self.run_on_tty("unmounted_exfat", answers)
                self.assertEqual(rc, 1, out)
                self.assertIn("not confirmed; nothing was changed", out)
                self.assertNotIn("erase confirmed", out)

    def test_ready_store_asks_nothing_on_a_terminal(self):
        rc, out = self.run_on_tty("ready", [])
        self.assertEqual(rc, 3, out)
        self.assertNotIn("Erase this disk", out)

    def test_unreadable_json_refuses(self):
        bad = os.path.join(self.scratch, "bad.json")
        with open(bad, "w") as f:
            f.write("{not json")
        env = dict(os.environ, STORE_LSBLK_JSON=bad)
        env["PATH"] = self.shim + os.pathsep + env.get("PATH", "")
        r = subprocess.run(["bash", SCRIPT, "--dry-run"], env=env, stdin=subprocess.DEVNULL,
                           capture_output=True, text=True, timeout=60, start_new_session=True)
        self.assertEqual(r.returncode, 1)
        self.assertIn("cannot read the disks", r.stderr)

    def test_unknown_option(self):
        r = self.run_script("ready", "--erase")
        self.assertEqual(r.returncode, 2)

    # ---- the folders (sourced; made in a scratch tree, owned by whoever runs the tests) ----
    def make_dirs(self, root, host="gangleri"):
        import pwd, grp
        u = pwd.getpwuid(os.getuid()).pw_name
        g = grp.getgrgid(os.getgid()).gr_name
        r = subprocess.run(["bash", "-c", 'R=$1 U=$2 G=$3 H=$4; set --; source "$0" || exit 99; '
                            'HOST_NAME=$H; make_dirs "$R" "$U" "$G"',
                            SCRIPT, root, u, g, host], capture_output=True, text=True, timeout=30)
        return r

    def test_make_dirs_layout_modes_and_idempotence(self):
        root = tempfile.mkdtemp(prefix="store-root.", dir=self.scratch)
        r = self.make_dirs(root)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        base = os.path.join(root, "greybeard-ale", "gangleri")
        self.assertEqual(sorted(os.listdir(base)), ["captures", "scan-log", "words", "wwv-runs"])
        for d in [base] + [os.path.join(base, x) for x in os.listdir(base)]:
            self.assertEqual(stat.S_IMODE(os.stat(d).st_mode), 0o750, d)
            self.assertEqual(os.stat(d).st_uid, os.getuid(), d)
        for d in ("jobs/pending", "jobs/running", "jobs/done", "jobs/failed", "results", "greybeard-ale"):
            self.assertEqual(stat.S_IMODE(os.stat(os.path.join(root, d)).st_mode), 0o755, d)
        os.chmod(os.path.join(base, "words"), 0o777)
        r = self.make_dirs(root)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("words now mode 750", r.stdout)
        self.assertEqual(stat.S_IMODE(os.stat(os.path.join(base, "words")).st_mode), 0o750)
        r = self.make_dirs(root)
        self.assertEqual((r.returncode, r.stdout), (0, ""), "a second run changes nothing")

    def test_make_dirs_follows_no_symlink(self):
        root = tempfile.mkdtemp(prefix="store-root.", dir=self.scratch)
        elsewhere = tempfile.mkdtemp(prefix="elsewhere.", dir=self.scratch)
        os.makedirs(os.path.join(root, "greybeard-ale"))
        os.symlink(elsewhere, os.path.join(root, "greybeard-ale", "gangleri"))
        r = self.make_dirs(root)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("is a symlink or not a directory", r.stderr)
        self.assertEqual(os.listdir(elsewhere), [])

    def test_bad_host_name_refused(self):
        r = self.run_script("ready", "--dry-run", "--host", "../etc")
        self.assertEqual(r.returncode, 1)
        self.assertIn("is not a host name", r.stderr)

    def test_help(self):
        r = self.run_script(None, "--help")
        self.assertEqual(r.returncode, 0)
        self.assertIn("--dry-run", r.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
