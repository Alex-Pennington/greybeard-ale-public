#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise the RadioBerry head with a TCP piHPSDR simulator and the draws857 station harness."""
from contextlib import contextmanager
import fcntl
import json
from pathlib import Path
import shutil
import socketserver
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "tools")]
import test_radio_head as head
import radioberry as pi
import radio_head
import radio_identify
import radio_mode

TABLE = json.loads((ROOT / "examples/plans/radios-radioberry.json").read_text())
PROFILE = ROOT / "plans/heads/radioberry.json"
HZ = head.T.NET_HZ


class CAT(socketserver.StreamRequestHandler):
    def handle(self):
        s = self.server
        frame = b""
        while (b := self.rfile.read(1)):
            frame += b
            if b != b";":
                continue
            cmd, frame = frame.decode(), b""
            s.frames.append(cmd)
            if cmd.startswith("FA"):
                s.hz = int(cmd[2:-1]) + s.error
            elif cmd == "MD9;":
                s.mode = 9
            elif cmd == "IF;":
                # piHPSDR rigctl.c: VFO A, step, RIT, flags, TX, mode, split, CTCSS.
                self.wfile.write(f"IF{s.hz:011d}0100+00000{s.rit}{s.xit}000{s.tx}{s.mode}00{s.split}0010;".encode())
            else:
                self.wfile.write(s.replies.get(cmd, b"?;"))
                if cmd == "ZZFH;":
                    s.hz += s.drift


def server(case):
    s = socketserver.ThreadingTCPServer(("127.0.0.1", 0), CAT)
    s.frames, s.hz, s.mode = [], HZ, 2
    s.error = s.drift = s.rit = s.xit = s.tx = s.split = 0
    s.replies = {"FR;": b"FR0;", "ZZFL;": b"ZZFL00300;", "ZZFH;": b"ZZFH03300;"}
    threading.Thread(target=s.serve_forever, args=(0.02,), daemon=True).start()
    case.addCleanup(s.server_close)
    case.addCleanup(s.shutdown)
    return s


class RadioBerry(unittest.TestCase):
    def setUp(self):
        self.s = server(self)
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.channels, self.lock = Path(d.name, "hz"), Path(d.name, "lock")
        self.channels.write_text(f"# authorised\n{HZ} N1 TEST\n")

    def order(self, request=str(HZ)):
        return pi.run(request, self.channels, self.lock, PROFILE, self.s.server_address[1])

    def test_tune_readback_and_timing(self):
        code, result = self.order()
        self.assertEqual(code, 0)
        self.assertEqual((result["hz"], result["mode"]), (HZ, "DIG"))
        self.assertGreater(result["cat_tune_ms"], 0)
        fa = f"FA{HZ:011d};"
        self.assertEqual(self.s.frames, ["IF;", "FR;", fa, "MD9;", fa, "IF;", "FR;", "ZZFL;", "ZZFH;"])
        self.s.frames.clear()
        self.assertEqual(self.order("read")[1]["hz"], HZ)
        self.assertEqual(self.s.frames, ["IF;", "FR;", "ZZFL;", "ZZFH;"])

    def test_no_writes_while_keyed_or_offset(self):
        for flag in ("tx", "split", "rit", "xit"):
            setattr(self.s, flag, 1)
            self.assertEqual(self.order(), (7, None))
            setattr(self.s, flag, 0)
        self.s.replies["FR;"] = b"FR1;"
        self.assertEqual(self.order(), (7, None))
        self.assertTrue(set(self.s.frames) <= {"IF;", "FR;"})

    def test_lock_and_list_before_cat(self):
        with self.lock.open("a") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            self.assertEqual(self.order(), (6, None))
        self.assertEqual(self.order(str(HZ + 10)), (8, None))
        self.assertEqual(self.order("TX;"), (2, None))
        self.channels.unlink()
        self.assertEqual(self.order(), (8, None))
        self.assertFalse(self.s.frames)

    def test_bad_filters_and_dial(self):
        for cmd, value in (("ZZFH;", b"ZZFH02700;"), ("ZZFL;", b"ZZFL00700;"), ("ZZFL;", b"ZZFH00300;")):
            with patch.dict(self.s.replies, {cmd: value}):
                self.assertEqual(self.order(), (7, None))
        self.s.error = 1
        self.assertEqual(self.order()[1]["hz"], HZ + 1)

    def test_head_selection_and_no_yaesu_fallback(self):
        row = TABLE["radios"][0]
        drv = radio_head.make_unit(row, {"draws-upstream-env": "unused"})
        self.assertIsInstance(drv, radio_head.RadioBerryUnit)
        with self.assertRaises(pi.rd.Refused):
            drv.read_eeprom([0])
        with self.assertRaises(pi.rd.Refused):
            drv.tune(HZ, "USB")
        with patch.object(drv, "_pi_run", return_value='{"hz":12345678,"mode":"DIG","cat_tune_ms":120}'):
            self.assertNotEqual(drv.tune(HZ, "DIG")[0], HZ)
            self.assertIsNone(drv.last)
        self.assertIsNotNone(radio_head.settable(HZ + 1, "DIG", row))
        self.assertIsNotNone(radio_head.settable(HZ + 1, "DIG", head.UNIT_TABLE["radios"][0]))

    def test_identity_and_head_change_voids_confirmation(self):
        row = TABLE["radios"][0]
        drv = radio_head.make_unit(row, {"draws-upstream-env": "unused"})
        self.s.mode = 9
        with patch.object(drv, "_pi_run", return_value=json.dumps(self.order("read")[1])):
            self.assertIn("DIGU", radio_identify.check_unit("radioberry", row, "", drv))
        old = json.loads(json.dumps(TABLE))
        del old["radios"][0]["head_model"]
        self.assertNotEqual(radio_mode.antenna_setup(old, radio="radioberry"),
                            radio_mode.antenna_setup(TABLE, radio="radioberry"))

    def test_pi_cat_cannot_key_or_change_filters(self):
        driver = pi.rd.PiHPSDR(pi.rd.parse_radio_file(PROFILE.read_bytes(), PROFILE.name), object())
        for frame in (b"TX;", b"ZZTX1;", b"ZZFH03300;", b"MD2;", b"IF;TX;"):
            with self.assertRaises(pi.rd.Refused):
                driver.check_frame(frame)

    @contextmanager
    def station(self):
        # Use the original harness's gate, operator send and confirmation checks. Replace
        # the fake SSH tune answer with the actual Pi helper on this test's TCP endpoint.
        case = head.Run("test_operator_send_tunes_sends_and_is_confirmed_after_draws_send")
        with patch.object(head, "UNIT", "radioberry"), patch.object(head, "UNIT_TABLE", TABLE):
            case.setUp()
            try:
                self.channels.write_text(f"{HZ} N1 TEST\n{head.T.PARK_HZ} P1 TEST\n")
                # Stage exactly the Pi files, substituting the test lock, list and loopback port.
                root = Path(case.f.pi)
                for name in ("radio_drivers.py", "cat_guard.py", "radio_mode.py"):
                    shutil.copy(ROOT / "tools" / name, root)
                shutil.copy(PROFILE, root)
                helper = (ROOT / "tools/radioberry.py").read_text()
                helper = helper.replace(str(pi.CHANNELS), str(self.channels)).replace(str(pi.LOCK), str(self.lock))
                (root / "radioberry.py").write_text(helper.replace("port=19090", f"port={self.s.server_address[1]}"))
                fake = head.FAKE_SSH.split('if mode == "hang":')[0] + f"""
assert a[-1] == "exec /usr/bin/python3 -I {radio_head.RadioBerryUnit.PROGRAM}"
import subprocess
sys.exit(subprocess.run([sys.executable, "-I", {str(root / "radioberry.py")!r}],
                        input=hz + "\\n", text=True).returncode)
"""
                head.write(case.f.ssh, fake, 0o755)
                yield case
            finally:
                case.tearDown()

    def test_controller_orders_one_verified_burst(self):
        with self.station() as case:
            case.test_operator_send_tunes_sends_and_is_confirmed_after_draws_send()
            self.assertIn("read", [call["stdin_hz"] for call in case.tunes()])
            self.assertIn("MD9;", self.s.frames)
            log = Path(case.priv, "gale-rx.log").read_text()
            self.assertIn("cat_tune_ms", log)
            self.assertIn("head_tune_ms", log)
            case.assert_no_frequency([("gale-rx.log", log)])

    def test_dial_changed_after_tuning_blocks_send(self):
        with self.station() as case:
            case.start(until=case.on_net)
            # After the tune's final filter reply, move the dial before the claim's fresh IF read.
            self.s.drift = 10
            client = case.client(13)
            client.send(b"one frame", ttl=30)
            self.assertEqual(client.read(timeout=30)["type"], head.sis.S_UNIDATA_REQUEST_REJECTED)
            self.assertIn("read back differs", case.status()["last"][0]["why"])
            self.assertEqual(case.sends(), [])
            case.stop()


if __name__ == "__main__":
    unittest.main()
