#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""One content check for both radios: tools/content_check.py, as gale-rx (FT-897D recordings)
and modem_verdict (RSP2 captures) call it, and modem_verdict's Appendix C and RX event lines.

  python3 -I tests/test_content_check.py

The inputs are tests/test_gale_rx.py's own: its harness (Base), its key-up recording and its
fakes (FAKE_M110A_LEAD for m110a_rx, FAKE_RC_RX for the modem's re-encode check, FAKE_APPC for
appc_rx). gale-rx decodes the recording; the same audio, as the 8 kHz WAV gale-rx's decoder
made of it (gale_rx.to_8k_mono), goes to modem_verdict as a capture. Both must give the same
verdict in the same words. Fixtures live under a fresh directory in $TMPDIR. The capture's
dial tag is "0.0kHz", a placeholder that is no channel.
"""
import ast
import hashlib
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(REPO, "tools"))
sys.path.insert(0, HERE)
import content_check  # noqa: E402
import gale_rx  # noqa: E402
import rx_events  # noqa: E402
import test_gale_rx as tg  # noqa: E402

VERDICT = os.path.join(REPO, "tools", "modem_verdict.py")
STEM = "20261123T010100Z_0.0kHz"
# What a content verdict says, compared between the two callers (cut_s is each caller's own copy).
SAME = ("verdict", "why", "checked_bytes", "payload_bytes", "checked_blocks", "payload_blocks", "verified_bytes",
        "data_minus_probe", "blocks")


class Callers(tg.Base):
    """The same recording through gale-rx and through modem_verdict."""

    def both(self, **env):
        res, ms, _ = tg.Decode.keyup_decoded(self, **env)
        self.assertEqual(len(ms), 1)
        flac = [os.path.join(r, f) for r, _, fs in os.walk(self.priv) for f in fs if f.endswith(".flac")][0]
        caps = os.path.join(self.d, "captures")
        os.makedirs(caps, exist_ok=True)
        wav = os.path.join(caps, STEM + ".wav")
        gale_rx.to_8k_mono(flac, wav)
        with open(wav[:-4] + ".json", "w") as f:
            json.dump({"window": 3, "trigger": "data"}, f)
        out = self.verdict(wav, env)
        mv = [v for v in out["verdicts"] if v["waveform"] == "110A"]
        self.assertEqual(len(mv), 1)
        return ms[0], mv[0], self.events()

    def verdict(self, wav, env, *extra):
        e = dict(self.env, GALE_LIB=self.d, GALE_STORE=os.path.join(self.d, "no-store"),
                 GALE_RX_EVENTS_FALLBACK=os.path.join(self.d, "modem-rx"), GALE_TERMINAL="gangleri", GALE_RX_EVENTS="1")
        e.update(env)
        none = os.path.join(self.d, "absent")
        p = subprocess.run([sys.executable, "-I", VERDICT, "--m110a", self.fakes["m110a_rx"], "--m110d", none,
                            "--appc", none, *extra, wav], capture_output=True, text=True, env=e, timeout=300)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        return json.loads(pathlib.Path(wav[:-4] + ".modems.json").read_text())

    def events(self):
        d = os.path.join(self.d, "modem-rx")
        if not os.path.isdir(d):
            return []
        return jsonl(d)

    def assert_same(self, g, m, result):
        """gale-rx's message g and modem_verdict's verdict m: the same check record, and the same
        content.verdict and why, as gale-rx's listing makes them (burst_result, then
        rx_events.plain: feat/v02-gale-rx-store recording_bursts and publish_capture)."""
        gc, mc = g["content"], m["content"]["check"]
        self.assertEqual({k: gc.get(k) for k in SAME}, {k: mc.get(k) for k in SAME})
        self.assertEqual(g["real"], m["real"])
        word, why = content_check.burst_result(g["success"], gc)
        self.assertEqual({"verdict": word, "why": rx_events.plain(why)},
                         {"verdict": m["content"]["verdict"], "why": m["content"]["why"]})
        self.assertEqual((m["result"], m["why"]), (m["content"]["verdict"], m["content"]["why"]))
        self.assertEqual(m["result"], result)
        self.assertIn(m["content"]["verdict"], content_check.RESULTS)

    def assert_lines(self, ev, result):
        self.assertEqual([(e["event"], e["result"]) for e in ev], [("decoded", "UNVERIFIED"), ("checked", result)])
        for e in ev:
            self.assertEqual((e["stream"], e["src"], e["waveform"], e["mode"], e["ref"]),
                             ("rsp2:scan:3", "capture", "110A", "300L", "20261123T010100Z#110A.1"))
            self.assertNotIn("kHz", json.dumps(e))
            self.assertRegex(e["decoder"], r"^m110a_rx@")

    def test_real_burst(self):
        g, m, ev = self.both()
        self.assertEqual((g["content"]["verdict"], g["real"]), ("content ok", True))
        self.assert_same(g, m, "real")
        self.assert_lines(ev, "real")

    def test_unverified_burst(self):
        g, m, ev = self.both(FAKE_RC_TRUNC="360")
        self.assertEqual((g["content"]["verdict"], g["real"]), ("content ok on a prefix", False))
        self.assert_same(g, m, "UNVERIFIED")
        self.assertEqual(m["why"], "content check: content ok on a prefix")
        self.assert_lines(ev, "UNVERIFIED")

    def test_content_wrong_burst(self):
        g, m, ev = self.both(FAKE_RC_ROWS="0.968,0.982;0.930,0.850;0.968,0.982")
        self.assertEqual((g["content"]["verdict"], g["real"]), ("content wrong", False))
        self.assert_same(g, m, "content wrong")
        self.assert_lines(ev, "content wrong")
        # stored and marked, never sent on: the payload stays beside the capture, unlisted, and the
        # verdict says so in gale-rx's keys and words
        for k in ("payload_file", "sha256", "payload_kind", "payload_bits"):
            self.assertNotIn(k, m)
        self.assertEqual(m["withheld"], {"payload_bytes": 540, "why": "content wrong: marked, never sent on; "
                                                                      "the payload stays beside the recording"})
        kept = os.path.join(self.d, "captures", STEM + ".m110a.1.bin")
        self.assertEqual(os.path.getsize(kept), 540)
        self.assertEqual(pathlib.Path(kept).read_bytes(), pathlib.Path(gale_rx_payload(self, g)).read_bytes(),
                         "the same bytes gale-rx kept")
        self.assertNotIn("sha256", ev[1], "no hash of a withheld payload in the log")

    def test_listed_bursts_carry_gale_rx_keys(self):
        _, m, _ = self.both()
        for k in ("waveform", "mode", "start_s", "end_s", "quality_db", "eom", "bytes", "success", "result", "why",
                  "content", "payload_file", "payload_bytes", "sha256", "payload_kind"):
            self.assertIn(k, m)
        self.assertNotIn("withheld", m)

    def test_no_check_installed_is_unverified_in_both(self):
        os.unlink(self.fakes["reencode_check.py"])
        res, ms, _ = tg.Decode.keyup_decoded(self)
        # keyup_decoded wrote the check back; remove it again for modem_verdict
        os.unlink(self.fakes["reencode_check.py"])
        g = ms[0]
        flac = [os.path.join(r, f) for r, _, fs in os.walk(self.priv) for f in fs if f.endswith(".flac")][0]
        os.makedirs(os.path.join(self.d, "captures"))
        wav = os.path.join(self.d, "captures", STEM + ".wav")
        gale_rx.to_8k_mono(flac, wav)
        m = [v for v in self.verdict(wav, {})["verdicts"] if v["waveform"] == "110A"][0]
        self.assertEqual(m["content"]["check"], {"verdict": "not checked", "why": "re-encode check not installed"})
        self.assertEqual(m["content"]["verdict"], "UNVERIFIED")
        self.assertEqual(content_check.burst_result(g["success"], m["content"]["check"]), (m["result"], m["why"]))
        self.assertEqual((m["result"], m["real"]), ("UNVERIFIED", False))

    def test_preamble_without_a_decode_is_one_failed_line(self):
        tg.write(self.fakes["m110a_rx"], tg.FAKE_M110A_CUT, 0o755)
        os.makedirs(os.path.join(self.d, "captures"))
        wav = os.path.join(self.d, "captures", STEM + ".wav")
        import numpy as np
        from scipy.io import wavfile
        x = np.random.default_rng(1).normal(0, 3000, 8000 * 5).astype("<i2")
        wavfile.write(wav, 8000, x)
        out = self.verdict(wav, {"FAKE_CUT_NEED": "1000", "FAKE_CUT_SHORT": "nosuccess"})
        v = out["verdicts"]
        self.assertEqual([(x["waveform"], x["success"], x["result"]) for x in v], [("110A", 0, "no decode")])
        self.assertEqual(v[0]["content"], {"verdict": "no decode", "why": "preamble found, not decoded"})
        ev = self.events()
        self.assertEqual([(e["event"], e["result"], e["why"]) for e in ev],
                         [("failed", "no decode", "preamble found, not decoded")])
        self.assertEqual(ev[0]["stream"], "rsp2:scan", "no window in the sidecar: no index")

    def test_events_only_when_asked(self):
        tg.write(self.fakes["m110a_rx"], tg.FAKE_M110A_CUT, 0o755)
        os.makedirs(os.path.join(self.d, "captures"))
        wav = os.path.join(self.d, "captures", STEM + ".wav")
        import numpy as np
        from scipy.io import wavfile
        wavfile.write(wav, 8000, np.random.default_rng(1).normal(0, 3000, 8000 * 5).astype("<i2"))
        self.verdict(wav, {"FAKE_CUT_NEED": "1000", "FAKE_CUT_SHORT": "nosuccess", "GALE_RX_EVENTS": "0"})
        self.verdict(wav, {"FAKE_CUT_NEED": "1000", "FAKE_CUT_SHORT": "nosuccess", "GALE_RX_EVENTS": ""})
        self.assertEqual(self.events(), [])
        self.verdict(wav, {"FAKE_CUT_NEED": "1000", "FAKE_CUT_SHORT": "nosuccess", "GALE_RX_EVENTS": ""}, "--events")
        self.assertEqual([e["event"] for e in self.events()], ["failed"])

    def test_deploy_writes_no_events_on_munin(self):
        # munin gets overflow decode only (Tyr, 2026-11-26): no RX event writer there.
        self.assertNotIn("GALE_RX_EVENTS=1", pathlib.Path(REPO, "scripts", "deploy_engine.sh").read_text())


class Copy(unittest.TestCase):
    def test_the_copy_m110a_check_decoded(self):
        import modem_verdict
        self.assertEqual(modem_verdict.m110a_copy(12.0, 20.0), (0.0, 20.0))
        self.assertEqual(modem_verdict.m110a_copy(299.0, 900.0), (0.0, 300.0))
        self.assertEqual(modem_verdict.m110a_copy(300.0, 900.0), (280.0, 580.0))
        self.assertEqual(modem_verdict.m110a_copy(590.0, 900.0), (560.0, 860.0))
        for s in (0.0, 150.0, 299.9, 300.0, 579.9, 580.0, 899.0):
            a0, end = modem_verdict.m110a_copy(s, 900.0)
            self.assertTrue(a0 <= s < end, s)
            if a0 > 0:  # no earlier piece holds it
                self.assertGreaterEqual(s, (a0 - 280) + 300, "the piece before ends before s")


class LiveCopy(unittest.TestCase):
    """The live decoder's copy (tools/live_110a.py Checker): no start of the check's decoder to give
    (start_s None), so the check's message is the one whose bytes are the burst's, in its mode; the
    same verdicts follow, from the same function."""

    DATA = b"DE AAM402 live copy " + bytes(range(20))

    def msg(self, data, start, mode="600S", window=None, tail=True):
        bb = content_check.block_bytes(mode)
        whole = len(data) // bb
        return {"start_s": start, "mode": mode, "bytes": len(data),
                "sha": hashlib.sha256(data).hexdigest()[:12], "skipped": False,
                "blocks": [(0.99, 0.99)] * whole, "garbled": False,
                "window": window or {1: "real", 2: "real"},
                "tail_blocks": [(whole + 1, 0.99, 0.99), (whole + 2, 0.99, 0.99)] if tail else [],
                "tail": "checked" if tail else None}

    def check(self, msgs, data=DATA, mode="600S"):
        with mock.patch.object(content_check, "run_content_check", return_value=(0, None, msgs)):
            return content_check.content_check({"bin-dir": "unused"}, None, {"start_s": None, "mode": mode},
                                               data, 0.0, 9.0)

    def test_the_message_with_the_burst_s_bytes_is_checked(self):
        other = self.msg(b"another message, decoded first in the cut", 0.4)
        c = self.check([other, self.msg(self.DATA, 3.1)])
        self.assertEqual(c["verdict"], "content ok")
        self.assertTrue(content_check.is_real(c))

    def test_not_verifiable_stays_so(self):
        c = self.check([self.msg(self.DATA, 3.1, window={1: "NOT VERIFIABLE: x", 2: "real"})])
        self.assertEqual(c["verdict"], content_check.CONTENT_UNVERIFIABLE)
        self.assertEqual(content_check.burst_result(1, c)[0], content_check.UNVERIFIED)

    def test_other_bytes_or_no_message_is_never_real(self):
        c = self.check([self.msg(b"another message entirely, nothing like it", 3.1)])
        self.assertEqual((c["verdict"], c["why"]), ("not checked", content_check.OTHER_BYTES))
        c = self.check([])
        self.assertEqual((c["verdict"], c["why"]), ("not checked", "the check found no message in the burst's audio"))
        c = self.check([self.msg(self.DATA, 3.1)], mode="1200S")  # the burst was another mode
        self.assertFalse(content_check.is_real(c))

    def test_a_recording_s_message_is_still_chosen_by_its_start(self):
        with mock.patch.object(content_check, "run_content_check",
                               return_value=(0, None, [self.msg(self.DATA, 3.1)])):
            c = content_check.content_check({"bin-dir": "unused"}, None, {"start_s": 9.0, "mode": "600S"},
                                            self.DATA, 0.0, 20.0)
        self.assertEqual((c["verdict"], c["why"]), ("not checked", "the check found no message at gale-rx's start"))


class AppendixC(tg.Base):
    def capture(self, secs=20):
        import numpy as np
        from scipy.io import wavfile
        caps = os.path.join(self.d, "captures")
        os.makedirs(caps, exist_ok=True)
        wav = os.path.join(caps, STEM + ".wav")
        wavfile.write(wav, 8000, np.random.default_rng(2).normal(0, 30, 8000 * secs).astype("<i2"))
        return wav

    def run_verdict(self, wav, **env):
        e = dict(self.env, GALE_LIB=self.d, GALE_STORE=os.path.join(self.d, "no-store"),
                 GALE_RX_EVENTS_FALLBACK=os.path.join(self.d, "modem-rx"), GALE_RX_EVENTS="1", **env)
        none = os.path.join(self.d, "absent")
        p = subprocess.run([sys.executable, "-I", VERDICT, "--m110a", none, "--m110d", none,
                            "--appc", self.fakes["appc_rx"], wav], capture_output=True, text=True, env=e, timeout=120)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        return json.loads(pathlib.Path(wav[:-4] + ".modems.json").read_text())

    def test_appc_bursts_as_gale_rx_reads_them(self):
        wav = self.capture()
        out = self.run_verdict(wav, FAKE_APPC="two")
        v = out["verdicts"]
        self.assertEqual([(x["waveform"], x["mode"], x["success"], x["result"]) for x in v],
                         [("110B-AppC", "3200L", 1, "UNVERIFIED"), ("110B-AppC", "3200L", 0, "no decode")])
        self.assertEqual(v[0]["payload_file"], STEM + ".appc.1.bin")
        self.assertEqual(pathlib.Path(self.d, "captures", v[0]["payload_file"]).read_bytes(), b"APPC-CLEAN-PAYLOAD")
        self.assertNotIn("payload_file", v[1], "a burst that is not clean keeps no payload")
        self.assertEqual(v[0]["why"], "modem quality only: no content check for this waveform")
        self.assertEqual(v[0]["content"], {"verdict": "UNVERIFIED", "why": v[0]["why"]})
        self.assertEqual(v[1]["content"], {"verdict": "no decode", "why": v[1]["why"]})
        self.assertTrue(v[1]["why"].startswith("not clean: signal_lost"))
        self.assertEqual((out["appc"]["detected"], out["appc"]["received"], out["appc"]["ok"]), (2, 1, True))
        self.assertNotIn("bursts", out["appc"])
        self.assertEqual(sorted(os.listdir(os.path.join(self.d, "captures"))),
                         sorted([STEM + x for x in (".wav", ".modems.json", ".appc.1.bin")]),
                         "appc_rx's work directory is removed")
        ev = jsonl(os.path.join(self.d, "modem-rx"))
        self.assertEqual([(e["event"], e["result"], e["ref"]) for e in ev],
                         [("decoded", "UNVERIFIED", "20261123T010100Z#110B-AppC.1"),
                          ("failed", "no decode", "20261123T010100Z#110B-AppC.2")])
        self.assertTrue(ev[0]["sha256"] and ev[0]["eom"] is True and ev[1]["eom"] is False)

    def test_real_appc_burst_from_the_build(self):
        """A 3200L burst written by the repo's appc_tx (test WAV writer, keys nothing) and read by
        the built appc_rx: one decoded burst, its payload byte for byte."""
        build = os.environ.get("GALE_TEST_BUILD") or os.path.join(REPO, "build")
        rx, tx = os.path.join(build, "appc_rx"), os.path.join(build, "appc_tx")
        if not (os.access(rx, os.X_OK) and os.access(tx, os.X_OK)):
            self.skipTest(f"no appc_rx and appc_tx in {build} (cmake --build build --target appc_rx appc_tx)")
        caps = os.path.join(self.d, "captures")
        os.makedirs(caps)
        payload = bytes(range(256)) * 2
        src = os.path.join(self.d, "payload.bin")
        pathlib.Path(src).write_bytes(payload)
        wav = os.path.join(caps, STEM + ".wav")
        p = subprocess.run([tx, "--mode", "3200L", "--in", src, "--out", wav, "--out-rate", "8000", "--pad-s", "2",
                            "--channel", "awgn", "--snr", "25"], capture_output=True, text=True, timeout=120)
        self.assertEqual(p.returncode, 0, p.stderr)
        tg.write(self.fakes["appc_rx"], f"#!/bin/sh\nexec {rx} \"$@\"\n", 0o755)
        out = self.run_verdict(wav)
        v = out["verdicts"]
        self.assertEqual([(x["mode"], x["success"], x["result"], x.get("payload_bytes")) for x in v],
                         [("3200L", 1, "UNVERIFIED", 512)])
        self.assertEqual(pathlib.Path(caps, v[0]["payload_file"]).read_bytes(), payload)

    def test_appc_missing_is_reported(self):
        wav = self.capture()
        os.unlink(self.fakes["appc_rx"])
        out = self.run_verdict(wav)
        self.assertEqual(out["appc"], {"missing": True})

    def test_appc_in_pieces_through_gale_rx(self):
        import modem_verdict
        wav = pathlib.Path(self.capture(20))
        with mock.patch.dict(gale_rx.DEFAULTS, {"appc-piece-s": "8", "appc-overlap-s": "3"}), \
                mock.patch.dict(os.environ, FAKE_APPC="pieces"), \
                mock.patch.object(gale_rx, "appc_lines", wraps=gale_rx.appc_lines) as lines:
            out = modem_verdict.verdict(wav, os.path.join(self.d, "absent"), os.path.join(self.d, "absent"),
                                        appc=self.fakes["appc_rx"])
        self.assertGreater(lines.call_count, 1, "gale-rx's own piece runner")
        self.assertEqual(out["appc"]["pieces"], lines.call_count)
        self.assertTrue(all(v["waveform"] == "110B-AppC" for v in out["verdicts"]))
        self.assertEqual([f for f in os.listdir(wav.parent) if f.startswith(".appc-")], [])


DEPLOY = os.path.join(REPO, "scripts", "deploy_engine.sh")
INSTALL = os.path.join(REPO, "scripts", "install_rx_sched.sh")


def gale_rx_payload(test, g):
    """The path of gale-rx's payload file for message g, in the test's private recordings."""
    for r, _, fs in os.walk(test.priv):
        if g["payload_file"] in fs:
            return os.path.join(r, g["payload_file"])
    raise AssertionError("gale-rx's payload file not found")


def jsonl(d):
    """Every line of every file in d, parsed."""
    out = []
    for f in sorted(os.listdir(d)):
        with open(os.path.join(d, f)) as fh:
            out += [json.loads(x) for x in fh]
    return out


def shipped_modules():
    """The Python files deploy_engine.sh puts in the engine's bin directory."""
    src = pathlib.Path(DEPLOY).read_text()
    names = set(re.findall(r'put "\$REPO/tools/([a-z0-9_]+\.py)"', src))
    for loop in re.findall(r"for f in ([^;]+); do\n\s+put \"\$REPO/tools/\$f\"", src):
        names |= set(loop.split())
    return sorted(names)


class Deploy(unittest.TestCase):
    def test_munin_gets_overflow_decode_only(self):
        """Tyr, 2026-11-26: no modem verdict, no gale-rx code and no RX event writer on munin."""
        code = "\n".join(ln for ln in pathlib.Path(DEPLOY).read_text().splitlines() if not ln.lstrip().startswith("#"))
        self.assertEqual(shipped_modules(), [])
        for word in ("gale_rx.py", "cat_guard.py", "radio_mode.py", "modem_verdict", "GALE_RX_EVENTS", "--on-capture",
                     "m110a_rx", "appc_rx"):
            self.assertNotIn(word, code, word)
        self.assertIn("disable --now ale-verdict-pending.service", code)


class Paths(unittest.TestCase):
    """munin's engine deploy and gale-rx's install never share a path."""

    def test_the_two_deploys_are_disjoint(self):
        # The scripts' code, without their comments (deploy_engine.sh's names the other path).
        def code(path):
            return "\n".join(ln for ln in pathlib.Path(path).read_text().splitlines() if not ln.lstrip().startswith("#"))
        dep, ins = code(DEPLOY), code(INSTALL)
        self.assertIn("BIN=greybeard-ale/bin\n", dep)
        self.assertIn("LIB=${GALE_RX_LIB:-$HOME/.local/lib/greybeard-ale/rx-sched}\n", ins)
        engine, rxsched = "greybeard-ale/bin", ".local/lib/greybeard-ale/rx-sched"
        self.assertFalse(engine.startswith(rxsched) or rxsched.startswith(engine))
        # The unit's ExecStart is built from LIBX: %h/... for a user unit, $HOME/... for the system unit.
        self.assertIn("ExecStart=/usr/bin/python3 -I $LIBX/gale_rx.py run", ins)
        self.assertIn("LIBX='%h/.local/lib/greybeard-ale/rx-sched'\n", ins)
        self.assertIn('LIBX="$HOME/.local/lib/greybeard-ale/rx-sched"\n', ins)
        for line in re.findall(r"^ExecStart=.*$", dep, re.M) + re.findall(r'HOOK=.*$', dep, re.M):
            if "python3" in line:
                self.assertIn("/usr/bin/python3 -I %h/$BIN/", line)
        for s in (dep, ins):
            self.assertNotIn("PYTHONPATH", s)
            self.assertNotIn("WorkingDirectory", s)
        self.assertNotIn("rx-sched", dep)
        self.assertNotIn("greybeard-ale/bin", ins)

    def test_each_tool_puts_only_its_own_directory_on_the_path(self):
        for n in ("gale_rx.py", "modem_verdict.py", "content_check.py", "rx_events.py", "m110a_check.py", "daylog.py"):
            src = pathlib.Path(REPO, "tools", n).read_text()
            for line in src.splitlines():
                if "sys.path.insert(" in line:
                    arg = line.split("sys.path.insert(0, ", 1)[1]
                    self.assertTrue(arg.startswith(("HERE)", "str(Path(__file__).resolve().parent))")), f"{n}: {line}")


if __name__ == "__main__":
    unittest.main(verbosity=1)
