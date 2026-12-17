#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise the RadioBerry head with a TCP piHPSDR simulator and the draws857 station harness."""
from contextlib import contextmanager
import fcntl
import os
import time
import wave
import json
from pathlib import Path
import shutil
import socketserver
import subprocess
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
            if cmd in ("TX;", "RX;"):
                s.tx = int(cmd == "TX;")
            elif cmd.startswith("FA"):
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
        drv = radio_head.make_unit(row, {"radioberry-host": "test-pi"})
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
        drv = radio_head.make_unit(row, {"radioberry-host": "test-pi"})
        self.s.mode = 9
        with patch.object(drv, "_pi_run", return_value=json.dumps(self.order("read")[1])):
            self.assertIn("DIGU", radio_identify.check_unit("radioberry", row, "", drv))
        old = json.loads(json.dumps(TABLE))
        old["radios"][0].update(driver="draws-unit", ptt="draws-send")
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
                helper = helper.replace(str(pi.CONFIG), str(root)).replace(str(pi.LOCK), str(self.lock))
                helper = helper.replace("port=19090", f"port={self.s.server_address[1]}")
                helper = helper.replace("{st.st_uid}", "0")  # test user stands in for root
                self.marker = root / "tx-enabled"
                shutil.copy(case.f.tx_file, self.marker)
                (root / "channels").symlink_to(self.channels)
                self.played = root / "played.wav"
                player = root / "player"
                head.write(str(player), f"""#!/usr/bin/env python3
import sys
from pathlib import Path
Path({str(self.played)!r}).write_bytes(sys.stdin.buffer.read())
""", 0o755)
                (root / "radioberry.py").write_text(helper.replace('"aplay", "-q"', f'{str(player)!r}, "-q"'))
                fake = f"""#!/usr/bin/env python3
import os, sys
if "-O" in sys.argv:
    sys.exit(0)
assert sys.argv[-2] == "test-pi"
cmd = sys.argv[-1].split()
i = cmd.index({radio_head.RadioBerryUnit.PROGRAM!r})
assert "draws" not in sys.argv[-1]
os.execv(sys.executable, [sys.executable, "-I", {str(root / "radioberry.py")!r}] + cmd[i+1:])
"""
                head.write(case.f.ssh, fake, 0o755)
                os.unlink(case.f.send)
                os.unlink(case.f.envfile)
                case.env.pop("GALE_RX_DRAWS_SSH")
                case.env["GALE_RX_RB_SSH"] = case.f.ssh
                self.conf = {"radioberry-host": "test-pi", "radioberry-dry-run": "no",
                             "audio-source": "rtp:239.239.10.11:5554", "audio-card": "NoCard",
                             "draws-send": "", "draws-upstream-env": "", "preflight": "yes"}
                self.drv = radio_head.make_unit(TABLE["radios"][0], dict(self.conf, **{
                    "radio-table": case.radio_table, "channels-dir": case.channels_dir}),
                    ssh=case.f.ssh, owner_uid=os.getuid())
                self.wav = str(root / "burst.wav")
                with wave.open(self.wav, "wb") as w:
                    w.setparams((1, 2, 48000, 0, "NONE", ""))
                    w.writeframes(b"a\x10" * 4800)
                yield case
            finally:
                case.tearDown()

    def start(self, case):
        case.start(**self.conf)
        case.wait(lambda: case.unit_row()["radioChannel"] == "N1", "RadioBerry tuned", timeout=12)

    def test_controller_orders_one_verified_burst(self):
        with self.station() as case:
            self.start(case)
            client = case.client(13)
            client.send(b"1234", ttl=30)
            result = client.read(timeout=20)
            self.assertEqual(result, {"type": head.sis.S_MANAGEMENT_MSG_INDICATION, "data": b"1234"},
                             case.status()["last"])
            self.assertEqual(self.s.frames.count("TX;"), 1)
            self.assertEqual(self.s.frames.count("RX;"), 1)
            self.assertEqual(self.s.tx, 0)
            self.assertIn(b"1234", self.played.read_bytes())
            case.stop()
            log = Path(case.priv, "gale-rx.log").read_text()
            for field in ("cat_tune_ms", "head_tune_ms", "ptt_on", "ptt_off", "play_start"):
                self.assertIn(field, log)
            case.assert_no_frequency([("gale-rx.log", log)])

    def test_dial_changed_after_tuning_blocks_send(self):
        with self.station() as case:
            self.start(case)
            self.s.drift = 10
            client = case.client(13)
            client.send(b"1234", ttl=30)
            self.assertEqual(client.read(timeout=20)["type"], head.sis.S_UNIDATA_REQUEST_REJECTED)
            self.assertIn("read back differs", case.status()["last"][0]["why"])
            self.assertNotIn("TX;", self.s.frames)
            case.stop()

    def test_gate_clear_dry_run_and_withdrawn_go_never_key(self):
        with self.station():
            self.drv.tune(HZ, "DIG")
            self.assertTrue(self.drv.send(self.wav, 5, dry=True).dry)
            self.assertFalse(self.drv.send(self.wav, 5, go=self.wav + ".missing").keyed)
            gate = self.drv.gate("read")
            self.assertEqual(self.drv.gate("remove").kind, "absent")
            self.assertFalse(self.drv.send(self.wav, 5).keyed)
            self.drv.gate("write", gate.text)
            self.assertEqual(self.drv.gate("read").text, gate.text)
            self.assertNotIn("TX;", self.s.frames)

    def test_watchdog_releases_on_eof_and_timeout(self):
        for eof in (True, False):
            self.s.tx = 1
            # Fork in a single-threaded helper, as on the Pi. The server runs a thread here.
            code = f"""
import os, radioberry
pid, pipe = radioberry.watchdog({self.s.server_address[1]}, 0.1)
if {eof}:
    os.close(pipe)
_, status = os.waitpid(pid, 0)
assert status != 0
"""
            subprocess.run([sys.executable, "-B", "-c", code], cwd=ROOT / "tools", timeout=5, check=True)
            self.assertEqual(self.s.tx, 0)

    def test_no_key_for_late_changed_or_overscale_burst(self):
        with self.station():
            self.drv.tune(HZ, "DIG")
            self.assertFalse(self.drv.send(self.wav, 5, latest_go=time.time() - 1).keyed)
            self.assertFalse(self.drv.send(self.wav, 5, expected_sha="0" * 64).keyed)
            with wave.open(self.wav, "wb") as w:
                w.setparams((1, 2, 48000, 0, "NONE", ""))
                w.writeframes(b"\xff\x7f" * 4800)
            self.assertFalse(self.drv.send(self.wav, 5).keyed)
            self.assertNotIn("TX;", self.s.frames)

    def test_timed_go_and_verified_playback(self):
        with self.station():
            self.drv.tune(HZ, "DIG")
            go = Path(self.wav + ".go")
            go.write_text("wait\n")
            timer = threading.Timer(0.5, go.write_text, args=("go\n",))
            timer.start()
            self.addCleanup(timer.cancel)
            start = time.monotonic()
            out = self.drv.send(self.wav, 5, ale_answer=True, go=go, go_wait=True)
            self.assertTrue(out.keyed, out.why)
            self.assertGreaterEqual(time.monotonic() - start, 0.69)
            self.assertEqual(self.played.read_bytes(), Path(self.wav).read_bytes())
            self.assertEqual(out.tx["lead_ms"], 100)
            self.assertLess(out.tx["ptt_on"], out.tx["play_start"])
            self.assertLess(out.tx["play_start"], out.tx["ptt_off"])

    def test_player_failure_releases_and_reports_unknown(self):
        with self.station():
            self.drv.tune(HZ, "DIG")
            self.played.with_name("player").write_text("#!/bin/sh\nexit 1\n")
            self.assertIsNone(self.drv.send(self.wav, 5).keyed)
            self.assertEqual(self.s.tx, 0)
            self.assertEqual(self.s.frames.count("TX;"), 1)
            self.assertIn("RX;", self.s.frames)


if __name__ == "__main__":
    unittest.main()
