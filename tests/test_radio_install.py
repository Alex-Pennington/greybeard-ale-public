#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests for tools/radio_install.py, the radio-side installer (greybeard-ale-public#93).

  python3 -I -m unittest discover -s tests -p test_radio_install.py

No radio, no sudo, no systemd and no real port is reached. Each test builds a fake root under this checkout's
.t/tmp (by-id links, /proc/asound, /sys/bus/usb) and runs the installer against it with --root. The radio's CAT
side is a fake serial port under the real family driver (Yaesu 5-byte) or a stand-in driver, and udevadm's answer
is a table. Serials, ports and frequencies are made-up test values.
"""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(REPO, "tools"))

import radio_drivers  # noqa: E402
import radio_install as ri  # noqa: E402

SCRATCH = os.path.join(REPO, ".t", "tmp")
CAT = "usb-Test_Dual_UART_TESTSER1-if00-port0"
PTT = "usb-Test_Dual_UART_TESTSER1-if01-port0"
PROPS = {CAT: {"ID_VENDOR_ID": "aaaa", "ID_MODEL_ID": "bbbb", "ID_SERIAL_SHORT": "TESTSER1", "ID_USB_INTERFACE_NUM": "00"},
         PTT: {"ID_VENDOR_ID": "aaaa", "ID_MODEL_ID": "bbbb", "ID_SERIAL_SHORT": "TESTSER1", "ID_USB_INTERFACE_NUM": "01"}}


def put(path, text=""):
    with open(path, "w") as f:
        f.write(text)


def read(path):
    with open(path, "rb") as f:
        return f.read()


class FakePort:
    """A serial port that answers Read Frequency & Mode (03) with a made-up dial in DIG, and nothing else."""

    def __init__(self):
        self.buf, self.timeout, self.sent = b"", None, []

    def write(self, b):
        self.sent.append(bytes(b))
        if bytes(b)[-1:] == b"\x03":
            self.buf = bytes.fromhex("0070000000")[:4] + b"\x0a"
        return len(b)

    def flush(self):
        pass

    def reset_input_buffer(self):
        self.buf = b""

    def read(self, n):
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def close(self):
        pass


class FakeDrv:
    def __init__(self, mode="DIG", exc=None):
        self.mode, self.exc = mode, exc

    def read(self):
        if self.exc:
            raise self.exc
        return 7_000_000, self.mode

    def close(self):
        pass


def yaesu_opener(spec, path):
    return radio_drivers.open_driver(spec, port=FakePort())


class Base(unittest.TestCase):
    def setUp(self):
        os.makedirs(SCRATCH, exist_ok=True)
        self.root = tempfile.mkdtemp(prefix="ri-root.", dir=SCRATCH)
        self.addCleanup(shutil.rmtree, self.root, True)
        self.byid = os.path.join(self.root, "dev/serial/by-id")
        os.makedirs(self.byid)
        for n in (CAT, PTT):
            put(os.path.join(self.byid, n))
        card = os.path.join(self.root, "proc/asound/card1")
        for sub in ("pcm0c", "pcm0p"):
            os.makedirs(os.path.join(card, sub))
        put(os.path.join(card, "id"), "CODEC\n")
        put(os.path.join(card, "usbid"), "0000:0000\n")
        os.symlink(card, os.path.join(self.root, "proc/asound/CODEC"))
        self.home = os.path.join(self.root, "home/member")
        os.makedirs(self.home)

    def add_sdr(self, api=True, device=True):
        if device:
            d = os.path.join(self.root, "sys/bus/usb/devices/1-2")
            os.makedirs(d, exist_ok=True)
            put(os.path.join(d, "idVendor"), "1df7\n")
        if api:
            d = os.path.join(self.root, "usr/local/lib")
            os.makedirs(d, exist_ok=True)
            put(os.path.join(d, "libsdrplay_api.so.3.15"))

    def hooks(self, **kw):
        h = {"missing_packages": lambda: [], "udev_props": lambda p: dict(PROPS[os.path.basename(p)]),
             "opener": yaesu_opener}
        h.update(kw)
        return h

    def go(self, *argv, hooks=None, root=True):
        args = list(argv)
        if root:
            args += ["--root", self.root, "--home", "/home/member", "--user", "member", "--terminal", "term1"]
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = ri.main(args, hooks if hooks is not None else self.hooks())
            except SystemExit as e:  # argparse
                code = e.code
        return code, out.getvalue(), err.getvalue()

    def goj(self, *argv, **kw):
        code, out, err = self.go(*argv, "--json", **kw)
        return code, json.loads(out), err

    def path(self, p):
        return self.root + p

    def table(self):
        return json.loads(read(self.path("/etc/greybeard-ale/radios.json")))

    def tree(self):
        out = []
        for top in ("etc", "usr", "var"):
            for d, _, files in os.walk(self.path("/" + top)):
                out += [os.path.join(d, f) for f in files]
        return sorted(out)


class ListAndRefusals(Base):
    def test_list_prints_the_models(self):
        code, out, _ = self.go("--list", root=False)
        self.assertEqual(code, 0)
        for m in ("ft897d", "ic7300", "ts590sg"):
            self.assertIn(m, out)
        code, res, _ = self.goj("--list", root=False)
        rows = {r["radio"]: r for r in res["radios"]}
        self.assertTrue(rows["ft897d"]["transmit"])       # a walked family
        self.assertFalse(rows["ic7300"]["transmit"])      # an unwalked family: receive only
        self.assertEqual(rows["ic7300"]["family"], "icom-civ")

    def test_unknown_model_is_refused_with_nothing_changed(self):
        code, res, _ = self.goj("--radio", "no-such-radio", "--ptt-line", "rts")
        self.assertEqual(code, 2)
        self.assertFalse(res["ok"])
        self.assertIn("--list", res["error"])
        self.assertEqual(self.tree(), [])

    def test_no_model_given_is_refused(self):
        # No family has an identity command in the drivers' allow-list, so the model must be named.
        code, res, _ = self.goj()
        self.assertEqual(code, 2)
        self.assertIn("--radio", res["error"])

    def test_transmitting_radio_needs_the_ptt_line(self):
        code, res, _ = self.goj("--radio", "ft897d")
        self.assertEqual(code, 2)
        self.assertIn("--ptt-line", res["error"])

    def test_missing_packages_are_named_never_installed(self):
        code, res, _ = self.goj("--radio", "ft897d", "--ptt-line", "rts", hooks=self.hooks(missing_packages=lambda: ["numpy"]))
        self.assertEqual(code, 2)
        self.assertIn("apt-get install", res["error"])
        self.assertEqual(self.tree(), [])

    def test_root_slash_is_not_a_test_root(self):
        code, res, _ = self.goj("--radio", "ft897d", "--ptt-line", "rts", "--root", "/", root=False)
        self.assertEqual(code, 2)


class NotFound(Base):
    def test_no_radio_port_present(self):
        for n in (CAT, PTT):
            os.remove(os.path.join(self.byid, n))
        code, res, _ = self.goj("--radio", "ft897d", "--ptt-line", "rts")
        self.assertEqual(code, 3)
        self.assertIn("no USB serial port", res["error"])
        self.assertEqual(self.tree(), [])

    def test_radio_does_not_answer(self):
        def silent(spec, path):
            return FakeDrv(exc=radio_drivers.CatError("no answer to Read Frequency & Mode (0 of 5 bytes)"))
        code, res, _ = self.goj("--radio", "ft897d", "--ptt-line", "rts", hooks=self.hooks(opener=silent))
        self.assertEqual(code, 3)
        self.assertIn("no radio answered", res["error"])
        self.assertEqual(self.tree(), [])

    def test_no_sound_card(self):
        os.remove(os.path.join(self.root, "proc/asound/CODEC"))
        code, res, _ = self.goj("--radio", "ft897d", "--ptt-line", "rts")
        self.assertEqual(code, 3)
        self.assertIn("sound card", res["error"])

    def test_two_serial_devices_are_not_guessed(self):
        put(os.path.join(self.byid, "usb-Other_Thing_X-if00-port0"))
        code, res, _ = self.goj("--radio", "ft897d", "--ptt-line", "rts")
        self.assertEqual(code, 3)
        self.assertIn("--cat-port", res["error"])


class Install(Base):
    def test_dry_run_prints_every_change_and_makes_none(self):
        code, out, _ = self.go("--radio", "ft897d", "--ptt-line", "rts", "--dry-run")
        self.assertEqual(code, 0)
        self.assertIn("dry run: nothing changed", out)
        for want in ("/etc/greybeard-ale/radios.json", "/etc/greybeard-ale/radios/ft897d.json",
                     "/usr/local/lib/greybeard-ale/gale_key.py", "gale-key.service", "gale-rx.service",
                     "99-greybeard-radio-ports.rules", "/var/lib/gale-key"):
            self.assertIn(want, out)
        self.assertEqual(self.tree(), [])
        self.assertFalse(os.path.exists(self.path("/etc")))
        code, res, _ = self.goj("--radio", "ft897d", "--ptt-line", "rts", "--dry-run")
        self.assertTrue(res["dry_run"])
        self.assertTrue(all(c["action"] in ("create", "run") for c in res["changes"]))

    def test_five_byte_yaesu_row(self):
        code, res, err = self.goj("--radio", "ft897d", "--ptt-line", "rts")
        self.assertEqual(code, 0, err)
        self.assertTrue(res["ok"])
        # A 5-byte Yaesu has no identity command: the model is the argument's, and the result says so.
        self.assertIn("no identity command", res["radio"]["identity"])
        self.assertTrue(res["radio"]["checked"])
        t = self.table()
        self.assertEqual([r["radio"] for r in t["radios"]], ["ft897d"])  # no SDR: one row only
        row = t["radios"][0]
        self.assertEqual((row["driver"], row["ptt"], row["driver_file"], row["transmit"]), ("gale-rx", "gale-key", "ft897d.json", True))
        self.assertEqual(row["cat_port"], "/dev/serial/by-id/" + CAT)
        self.assertEqual(row["ptt_port"], "/dev/serial/by-id/" + PTT)
        self.assertEqual(read(os.path.join(REPO, "plans/radios/ft897d.json")), read(self.path("/etc/greybeard-ale/radios/ft897d.json")))
        conf = read(self.path("/etc/greybeard-ale/gale-key.conf")).decode()
        self.assertIn("ptt-line = rts", conf)
        self.assertIn("audio-card = CODEC", conf)
        self.assertIn("cat-ptt = off", conf)
        rules = read(self.path("/etc/udev/rules.d/99-greybeard-radio-ports.rules")).decode()
        self.assertIn("setfacl -m u:member:rw", rules)
        self.assertIn('GROUP:="gale-ptt"', rules)
        self.assertIn('ENV{ID_SERIAL_SHORT}!="TESTSER1"', rules)
        unit = read(self.path("/etc/systemd/system/gale-rx.service")).decode()
        self.assertIn("Environment=GALE_RX_AUDIO_CARD=CODEC", unit)
        self.assertIn("User=member", unit)
        self.assertTrue(os.path.exists(self.path("/home/member/.local/lib/greybeard-ale/rx-sched/gale_rx.py")))
        self.assertTrue(any("decoders are not built" in w for w in res["warnings"]))
        self.assertIn("ready for the steps", res["next"])

    def test_never_keys_and_writes_no_marker(self):
        self.goj("--radio", "ft897d", "--ptt-line", "dtr")
        self.assertEqual(os.listdir(self.path("/var/lib/gale-key")), [])
        text = " ".join(self.tree())
        for marker in ("DUMMY_LOAD_CONFIRMED", "PTT_CONFIRMED", "ON_AIR_ENABLED"):
            self.assertNotIn(marker, text)
        # The check reads the dial and sends no PTT frame (08 or 88).
        port = FakePort()
        drv = radio_drivers.open_driver(json.loads(read(os.path.join(REPO, "plans/radios/ft897d.json"))), port=port)
        ri.check_radio({"spec": drv.spec}, "x", lambda s, p: drv)
        self.assertTrue(all(f[-1:] == b"\x03" for f in port.sent) and port.sent)

    def test_family_with_identity_and_an_unwalked_family_is_receive_only(self):
        # IDENTITY maps a family to a function that asks the radio its model; the answer must match the data file.
        ident = {"icom-civ": lambda drv: "Icom IC-7300"}
        h = self.hooks(opener=lambda s, p: FakeDrv("USB"), identity=ident)
        code, res, err = self.goj("--radio", "ic7300", hooks=h)
        self.assertEqual(code, 0, err)
        self.assertEqual(res["radio"]["identity"], "Icom IC-7300")
        self.assertFalse(res["radio"]["transmit"])
        row = self.table()["radios"][0]
        self.assertEqual((row["transmit"], row["ptt"]), (False, None))
        self.assertNotIn("ptt_port", row)
        self.assertFalse(os.path.exists(self.path("/etc/systemd/system/gale-key.service")))
        self.assertTrue(any("receive-only" in w for w in res["warnings"]))

    def test_identity_that_disagrees_is_refused(self):
        h = self.hooks(opener=lambda s, p: FakeDrv("USB"), identity={"icom-civ": lambda drv: "Icom IC-9700"})
        code, res, _ = self.goj("--radio", "ic7300", hooks=h)
        self.assertEqual(code, 3)
        self.assertIn("IC-9700", res["error"])
        self.assertEqual(self.tree(), [])

    def test_rerun_changes_nothing(self):
        self.goj("--radio", "ft897d", "--ptt-line", "rts")
        files = self.tree()
        stamps = {f: (os.lstat(f).st_mtime_ns, None if os.path.islink(f) else read(f)) for f in files}
        code, res, _ = self.goj("--radio", "ft897d", "--ptt-line", "rts")
        self.assertEqual(code, 0)
        self.assertTrue(all(c["action"] in ("unchanged", "run") for c in res["changes"]), res["changes"])
        self.assertEqual(self.tree(), files)
        self.assertEqual({f: (os.lstat(f).st_mtime_ns, None if os.path.islink(f) else read(f)) for f in files}, stamps)
        self.assertFalse(os.path.exists(self.path("/var/backups")))

    def test_a_changed_file_is_backed_up_before_it_is_replaced(self):
        self.goj("--radio", "ft897d", "--ptt-line", "rts")
        code, res, _ = self.goj("--radio", "ft897d", "--ptt-line", "dtr")
        self.assertEqual(code, 0)
        self.assertIn("ptt-line = dtr", read(self.path("/etc/greybeard-ale/gale-key.conf")).decode())
        backups = [os.path.join(d, f) for d, _, fs in os.walk(self.path("/var/backups")) for f in fs]
        self.assertTrue(any(b.endswith("gale-key.conf") and "ptt-line = rts" in read(b).decode() for b in backups))


class Sdr(Base):
    def test_no_sdrplay_present(self):
        code, res, _ = self.goj("--radio", "ft897d", "--ptt-line", "rts")
        self.assertEqual(code, 0)
        self.assertFalse(res["sdr"]["row"])
        self.assertTrue(any("no SDRplay" in w for w in res["warnings"]))
        self.assertEqual(len(self.table()["radios"]), 1)

    def test_sdrplay_without_its_api_is_reported_not_fetched(self):
        self.add_sdr(api=False)
        code, res, _ = self.goj("--radio", "ft897d", "--ptt-line", "rts")
        self.assertEqual(code, 0)
        self.assertEqual((res["sdr"]["device"], res["sdr"]["api"], res["sdr"]["row"]), (True, False, False))
        self.assertTrue(any("hand install" in w for w in res["warnings"]))
        self.assertEqual(len(self.table()["radios"]), 1)

    def test_sdrplay_and_api_make_the_receiver_row(self):
        self.add_sdr()
        code, res, err = self.goj("--radio", "ft897d", "--ptt-line", "rts", "--sdr-input", "B")
        self.assertEqual(code, 0, err)
        rows = {r["radio"]: r for r in self.table()["radios"]}
        self.assertEqual(set(rows), {"ft897d", "sdr"})
        self.assertEqual((rows["sdr"]["driver"], rows["sdr"]["transmit"], rows["sdr"]["sdrInput"]), ("ale-scan", False, "B"))


class Cli(unittest.TestCase):
    def test_list_json_from_the_command_line(self):
        r = subprocess.run([sys.executable, "-I", os.path.join(REPO, "tools", "radio_install.py"), "--list", "--json"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(json.loads(r.stdout)["radios"])

    def test_unknown_model_exit_code(self):
        r = subprocess.run([sys.executable, "-I", os.path.join(REPO, "tools", "radio_install.py"), "--radio", "nope"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)


if __name__ == "__main__":
    unittest.main()
