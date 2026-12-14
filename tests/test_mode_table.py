# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline #236 checks, including the legs' actual report paths."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import agent_walk
import appa_tx
import gale_tx
import link_quality
import mode_table as mt
import payload_modes_leg as payload
import voice_leg


class ModeTable(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.directory = Path(scratch.name)
        self.table = self.directory / "table.jsonl"
        mt.update([], self.table, sync=True)

    def cli(self, *args):
        return subprocess.run([sys.executable, "-I", ROOT / "tools/mode_table.py", "--table", self.table, *args],
                              capture_output=True, text=True)

    def test_tsv_and_markdown(self):
        seed = self.directory / "fixture.tsv"
        seed.write_text(
            "family\tmode\tdirection\tresult\tlog_written_utc\tcommit\tservice\tevidence\tcause_as_recorded\tcore_commit\tcore_evidence\tradio_pair\n"
            "payload\tD1S\thar>gangleri\tFAIL\t2026-12-01T12:00:00Z\tabcdef1234\tx\tx.log:7\tbad | link\t123456789\tfresh:4\tpair\n"
            "ARQ\t75S\tgangleri>har\tPASS\t2026-12-01T12:01:00Z\tabcdef1234\tx\tx.log:8\t-\t123456789\tfresh:4\tpair\n"
            "voice\tCodec2 700C\thar>gangleri\tPASS\t2026-12-01T12:02Z\tabcdef1234\tx\tx.log:9\tstep order\t123456789\tfresh:4\tpair\n"
            "payload\tD7S\tgangleri>har\tNOT RUN\t2026-12-01T12:03Z\tabcdef1234\tx\tx.log:10\tharness fault\t123456789\tfresh:4\tpair\n"
            "voice\tmelpe-600\t-\tNEVER SENT\t-\t-\t-\t-\t-\t-\t-\t-\n")
        result = self.cli("import", seed)
        self.assertEqual(result.returncode, 0, result.stderr)
        rows = mt.read(self.table)
        self.assertEqual(rows["D1S BW3kHz", "B>A"]["core_evidence"], "fresh:4")
        self.assertEqual(rows["ARQ 75S", "A>B"]["result"], "PASS")
        voice = rows["codec2-700c", "B>A"]
        self.assertEqual((voice["utc"], voice["cause"]), ("2026-12-01T12:02:00Z", None))
        skipped = rows["D7S BW3kHz", "A>B"]
        self.assertEqual((skipped["result"], skipped["cause"], skipped["log"]), ("NOT RUN", "harness fault", "x.log:10"))
        for way in mt.WAYS:
            self.assertEqual(rows["melpe-600", way], dict(mt.blank(("melpe-600", way)), cause=mt.NEVER_SENT))
        md = self.table.with_suffix(".md")
        self.assertIn(r"| abcdef12 | 12345678 | pair | x.log:7 | bad \| link |", md.read_text())
        self.assertEqual(self.cli("check").returncode, 0)
        md.write_text(md.read_text() + "\n")
        self.assertIn("stale Markdown", self.cli("check").stderr)

    def test_long_cause_round_trip(self):
        cause = "decoder lost sync, " * 40 + "delivery ends after 0 bytes"
        with self.fake():
            mt.record("75S", "self", False, cause, pair="modem loopback")
        self.assertEqual(mt.read(self.table)["75S", "self"]["cause"], cause)

        seed = self.directory / "long.tsv"
        seed.write_text(
            "family\tmode\tdirection\tresult\tlog_written_utc\tcommit\tservice\tevidence\tcause_as_recorded\tcore_commit\tcore_evidence\tradio_pair\n"
            f"payload\t75S\thar>gangleri\tFAIL\t2026-12-01T12:00Z\tabcdef1234\tx\tx.log:7\t{cause}\t123456789\tfresh:4\tpair\n")
        result = self.cli("import", seed)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(mt.read(self.table)["75S", "B>A"]["cause"], cause)
        self.assertEqual(self.table.with_suffix(".md").read_text().count(cause), 2)

    def test_public_fields(self):
        row = dict(mt.blank(("75S", "A>B")), result="FAIL", utc="2026-12-01T00:00:00Z",
                   greybeard_ale="abc123de", phoenix_nest_mars="12345678", log="run.log:1",
                   radio_pair="FT-897D (SCU-17) / FT-857D (857Draws unit)",
                   cause="DEC-eb5276f4e449 burst 14109 (16000 bps) quality 7.0 dB, commit abc123de")
        mt.update([row], self.table)
        self.assertEqual(self.cli("check").returncode, 0)
        before = self.table.read_bytes()
        for token in ("Q9ZZZ/P", "qq0qq", "9Q1ABC", "QZA77", "QXQ1234", "QQQQ12QQ", "9QQ123", "9QZ12QZ",
                      "QQM901", "QQM9QZ", "QQMAA1", "QQRBB2", "QQ9AAA1",
                      "7074500 Hz", "7074.5kHz", "7 MHz", "7.0745", "14109.0",
                      "channel 7", "chan=blue", "CH#4", "ch12", "P1", "n1"):
            with self.subTest(token=token), self.assertRaisesRegex(ValueError, "unsafe"):
                mt.update([dict(row, cause=f"heard ({token})")], self.table)
        self.assertEqual(self.table.read_bytes(), before)
        for field in (*mt.FIELDS, "core_evidence", "measurement"):
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "unsafe"):
                mt.validate(dict(row, **{field: "run_QQMAA1.log:1"}))

    def test_generated_citations_exclude_scratch_names(self):
        for name in ("tmpa1234xyz", "tmp1234", "tmpab12cd", "tmp_p1", "pytest-7/tmpq1abc"):
            with self.subTest(name=name):
                root = self.directory / name
                run = mt.Run(str, table=root / "table.jsonl", directory=root / "modes", env={})
                run.commit, run.core = "aaaaaaa", "bbbbbbb"
                run.record("75S", "a", "PASS")
                root.mkdir(parents=True)
                run.table.write_bytes(self.table.read_bytes())
                run.finish()
                citation = mt.read(run.table)["75S", "A>B"]["log"]
                self.assertRegex(citation, r"^modes/[0-9a-f]{32}\.jsonl:1$")

    def test_caller_citations_and_cause_still_checked(self):
        for field in ("log", "core_evidence", "cause"):
            for token in ("Q9ZZZ", "tmpa1234xyz", "P1", "7.0745"):
                with self.subTest(field=field, token=token), self.assertRaisesRegex(ValueError, "unsafe"):
                    mt.check_public({field: f"local/test-results/modes/{token}/{'a'*32}.jsonl:1"})

    def test_public_import_check_and_publish(self):
        seed = self.directory / "seed.tsv"
        seed.write_text("family\tmode\tdirection\tresult\tcause_as_recorded\n"
                        "payload\t75S\tgangleri>har\tPASS\tQQMAA1\n")
        self.assertIn("unsafe", self.cli("import", seed).stderr)
        rows = mt.read(self.table)
        rows["75S", "A>B"].update(result="FAIL", utc="2026-12-01T00:00:00Z", greybeard_ale="a"*40,
                                  phoenix_nest_mars="b"*40, radio_pair="pair", log="log:1",
                                  cause="decode", core_evidence="fresh/P1.log")
        with self.assertRaisesRegex(ValueError, "unsafe"):
            mt.write_table(self.table, rows)
        self.table.write_text("".join(json.dumps(row) + "\n" for row in rows.values()))
        self.table.with_suffix(".md").write_text(mt.markdown(rows))
        self.assertIn("unsafe", self.cli("check").stderr)
        with mock.patch.object(mt, "TABLE", self.table), mock.patch.object(subprocess, "check_output") as git:
            with self.assertRaisesRegex(ValueError, "unsafe"):
                mt.publish()
            git.assert_not_called()

    def test_checked_in_table_is_public(self):
        rows = mt.read(mt.TABLE)
        self.assertEqual(mt.TABLE.with_suffix(".md").read_bytes(), mt.markdown(rows).encode())

    def test_merge_results(self):
        key = ("75S", "A>B")
        passed = dict(mt.blank(key), result="PASS", utc="2026-12-01T00:00:00Z", log="log:1",
                      greybeard_ale="a"*40, phoenix_nest_mars="b"*40, radio_pair="pair")
        newer = dict(passed, utc="2026-12-02T00:00:00Z", log="log:2", greybeard_ale="c"*40)
        miss = dict(newer, result="LINK QUALITY", cause="no decode")
        failed = dict(newer, result="FAIL", cause="decode")
        skipped = dict(newer, result="NOT RUN", cause="skipped")
        for old, incoming, expected in [
                (passed, miss, passed), (miss, passed, passed),
                (passed, newer, newer), (newer, passed, newer),
                (passed, failed, failed), (passed, skipped, skipped),
                (dict(miss, utc=passed["utc"]), newer, newer)]:
            with self.subTest(old=old["result"], incoming=incoming["result"], utc=incoming["utc"]):
                rows = {key: old.copy()}
                self.assertEqual(mt.merge_rows(rows, {key: incoming}), int(expected != old))
                self.assertEqual(rows[key], expected)

    def test_merge_driver(self):
        base, ours, theirs = [self.directory / p for p in ("base", "ours", "theirs")]
        key = ("75S", "A>B")
        event = dict(mt.blank(key), result="PASS", utc="2026-12-01T00:00:00Z", greybeard_ale="a"*40,
                     phoenix_nest_mars="b"*40, radio_pair="pair", log="log:1")
        newer = dict(event, utc="2026-12-01T00:00:00.1Z")
        mt.write_table(ours, {key: event}, render=False)
        mt.write_table(theirs, {key: newer}, render=False)
        other = ("75S", "B>A")
        mt.write_table(base, {other: mt.blank(other)}, render=False)
        result = self.cli("merge", base, ours, theirs)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(mt.load_rows(ours), {key: newer, other: mt.blank(other)})

        miss = dict(newer, result="LINK QUALITY", cause="no decode", log="log:2")
        failed = dict(event, result="FAIL", cause="decode", utc="2026-12-01T00:00:00.05Z")
        for left, right, expected in [(event, miss, event), (miss, event, event),
                                      (miss, failed, miss), (failed, miss, miss)]:
            with self.subTest(ours=left["result"], theirs=right["result"]):
                for path, row in [(base, event), (ours, left), (theirs, right)]:
                    mt.write_table(path, {key: row}, render=False)
                result = self.cli("merge", base, ours, theirs)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(mt.load_rows(ours), {key: expected})

    def prepare_publish(self):
        root = self.directory / "caller"
        table = root / "docs/mode-table.jsonl"
        table.parent.mkdir(parents=True)
        remote = self.directory / "saga.git"

        def git(*args):
            return subprocess.check_output(["git", *args], cwd=root, text=True).strip()

        git("init", "-q", "-b", "runner")
        git("config", "user.name", "Test")
        git("config", "user.email", "test@example.invalid")
        git("init", "-q", "--bare", remote)
        git("remote", "add", "saga", remote)
        key = ("75S", "A>B")
        event = dict(mt.blank(key), result="PASS", utc="2026-12-01T00:00:00Z", greybeard_ale="a"*40,
                     phoenix_nest_mars="b"*40, radio_pair="pair", log="log:1")
        mt.update([event], table, sync=True)
        git("add", "docs")
        git("commit", "-qm", "base")
        git("push", "-q", "saga", "HEAD:main")
        (root / "unrelated").touch()
        git("add", "unrelated")
        reverse = dict(event, direction="B>A")
        mt.update([reverse], table)
        rows = mt.read(table)
        rows[key]["utc"] = "2025-01-01T00:00:00Z"
        mt.write_table(table, rows)
        git("add", "--", "docs/mode-table.jsonl")
        self.enterContext(mock.patch.object(mt, "ROOT", root))
        self.enterContext(mock.patch.object(mt, "TABLE", table))
        rows[key] = event
        return git, remote, rows

    def test_publish(self):
        git, remote, rows = self.prepare_publish()
        with mock.patch("builtins.print") as out:
            mt.publish()
        branch, commit = git("for-each-ref", "--format=%(refname:short) %(objectname)", "refs/heads/table/").split()
        out.assert_called_once_with(f"published 1 row to {branch} {commit}; checkout table restored")
        self.assertEqual(git("status", "--short", "--", "docs/mode-table.*"), "")
        self.assertEqual(git("--git-dir", remote, "rev-parse", branch), commit)
        self.assertEqual(git("diff", "--name-only", "HEAD", commit).splitlines(),
                         ["docs/mode-table.jsonl", "docs/mode-table.md"])
        published = git("show", commit + ":docs/mode-table.jsonl")
        self.assertEqual([json.loads(line) for line in published.splitlines()], [rows[k] for k in sorted(rows)])
        self.assertEqual(git("show", commit + ":docs/mode-table.md"), mt.markdown(rows).strip())
        self.assertEqual(git("branch", "--show-current"), "runner")
        self.assertEqual(git("diff", "--cached", "--name-only"), "unrelated")

    def test_failed_push_preserves_table(self):
        git, remote, _ = self.prepare_publish()
        git("remote", "set-url", "--push", "saga", self.directory / "missing.git")
        files = (mt.TABLE, mt.TABLE.with_suffix(".md"))
        before = [path.read_bytes() for path in files]
        status = git("status", "--short")
        with mock.patch.object(sys, "argv", ["mode_table.py", "publish"]), self.assertRaises(SystemExit) as error:
            mt.main()
        self.assertEqual(error.exception.code, 1)
        self.assertTrue(git("branch", "--list", "table/*"))
        self.assertFalse(git("--git-dir", remote, "branch", "--list", "table/*"))
        self.assertEqual([path.read_bytes() for path in files], before)
        self.assertEqual(git("status", "--short"), status)

    def test_derived(self):
        keys = mt.offered()
        for way in mt.WAYS:
            for m in gale_tx.APPD_MODES | gale_tx.APPC_MODES | set(gale_tx.STANDARD):
                self.assertIn((mt.payload(m), way), keys)
            for m in appa_tx.MODES:
                self.assertIn(("ARQ " + m, way), keys)
            for m in voice_leg.PROFILES:
                self.assertIn((m, way), keys)
        # Remote T1 returns the rows inside its masked summary.
        for mode, way in keys:
            if mode != mt.WIDE:
                self.assertEqual(agent_walk.mask_deep(mode), mode)
        with mock.patch.dict(appa_tx.MODES, {"999S": (999, 99)}):
            with self.assertRaisesRegex(ValueError, "999S"):
                mt.read(self.table)

    def test_missing_and_uncited(self):
        lines = self.table.read_text().splitlines()
        self.table.write_text("\n".join(lines[1:]))
        result = self.cli("check")
        self.assertEqual(result.returncode, 1)
        self.assertIn("missing mode", result.stderr)
        self.assertEqual(self.cli("sync").returncode, 0)
        self.table.write_text(self.table.read_text().replace("#131", ""))
        self.assertEqual(self.cli("check").returncode, 1)

    def fake(self):
        return mt.recording(str, table=self.table, directory=self.directory / "modes", env={})

    def test_local_rows_append_without_changing_table(self):
        paths = (self.table, self.table.with_suffix(".md"))
        before = [path.read_bytes() for path in paths]
        with mock.patch.dict("os.environ", GALE_NO_TABLE="1", GALE_ALE_COMMIT="a"*40):
            for ok in (True, False):
                with mt.recording(str, table=self.table, directory=self.directory / "modes"):
                    mt.record("75S", "self", ok, "decode", pair="modem loopback")
        self.assertEqual([path.read_bytes() for path in paths], before)
        rows = (self.directory / "modes" / "rows.jsonl").read_text().splitlines()
        self.assertEqual([json.loads(line)["result"] for line in rows], ["PASS", "FAIL"])

    @mock.patch.object(link_quality, "run_on", return_value={"ale": "a"*40, "core": "b"*40})
    def test_payload_and_seed(self, _):
        before = mt.read(self.table)
        steps = [{"mode": "75L", "ok": True}, {"mode": "75S", "ok": False, "error": "bad bytes"},
                 {"mode": "600S", "ok": False, "error": payload.NOT_RUN}]
        with self.fake():
            payload.report({"steps": steps}, 1, "log", *mt.PAIR, lambda _: None)
        rows = mt.read(self.table)
        key = ("75S", "A>B")
        self.assertEqual({k for k in rows if rows[k] != before[k]}, {key, ("75L", "A>B")})
        row = rows[key]
        self.assertEqual((row["result"], row["cause"]), ("FAIL", "bad bytes"))
        path, line = row["log"].rsplit(":", 1)
        self.assertEqual(json.loads((self.table.parent / path).read_text().splitlines()[int(line)-1]), row)
        seed = self.directory / "seed.json"
        new = dict(row, utc="2099-01-01T00:00:00Z", result="PASS", cause=None, log="seed.log:7")
        seed.write_text(json.dumps([new, row, dict(new, log="equal.log:1")]))
        self.assertEqual(self.cli("import", seed).returncode, 0)
        rows[key] = new
        self.assertEqual(mt.read(self.table), rows)
        seed.write_text(json.dumps([dict(new, greybeard_ale="main")]))
        self.assertEqual(self.cli("import", seed).returncode, 1)

    @mock.patch.object(link_quality, "run_on", return_value={"ale": "abcdeff", "core": "1234567"})
    def test_link_and_voice(self, _):
        miss = link_quality.line("har to gangleri", "no decode", "keyed")
        c = {"from": "har", "to": "gangleri", "direction": 1, "profile": "melpe-600"}
        with self.fake(), mock.patch.object(payload, "air_miss", return_value=miss):
            payload.report({"steps": [{"mode": "D1S", "ok": False}]}, 1, "log", "har", "gangleri", lambda _: None)
            voice_leg.report([c], {"cases": [dict(c, ok=True, ready_ms=1)]},
                             lambda _: (False, ["wrong speech"]), lambda _: None)
        rows = mt.read(self.table)
        self.assertEqual(rows["D1S BW3kHz", "B>A"]["result"], "LINK QUALITY")
        self.assertEqual(rows["melpe-600", "B>A"]["cause"], "wrong speech")
        self.assertEqual(rows["600V", "B>A"]["result"], "FAIL")

    @mock.patch.object(link_quality, "run_on", return_value={"ale": "abcdeff", "core": "1234567"})
    def test_only_newer_fake_run_replaces_the_direction(self, _):
        for second, ok, expected in [(1, True, "PASS"), (3, False, "FAIL"), (2, True, "FAIL")]:
            with self.fake(), mock.patch.object(mt, "utc", return_value=f"2026-12-13T00:00:0{second}Z"):
                payload.report({"steps": [{"mode": "75S", "ok": ok, "error": None if ok else "decode"}]},
                               int(not ok), "log", *mt.PAIR, lambda _: None)
            rows = mt.read(self.table)
            self.assertEqual(rows["75S", "A>B"]["result"], expected)
            self.assertEqual(rows["75S", "B>A"]["result"], "NOT RUN")

    def test_deployed_versions(self):
        path = self.directory / "deploy.json"
        path.write_text(json.dumps({"checkouts": {"greybeard-ale": {"commit": "a"*40},
                                                 "phoenix_nest_mars": {"commit": "b"*40}}}))
        script = link_quality.STATION_PY.replace("/var/lib/greybeard-ale/deploy-manifest.json", str(path))
        got = subprocess.run([sys.executable, "-I", "-", "versions"], input=script, check=True,
                             text=True, capture_output=True)
        self.assertEqual(json.loads(got.stdout), {"ale": "a"*40, "core": "b"*40})

    @mock.patch.object(link_quality, "run_on", return_value={"ale": "abcdeff", "core": "1234567"})
    def test_t3_reverse_miss(self, _):
        with self.fake():
            mt.roundtrip([{"label": "leg 1: A sends to B", "result": "pass"},
                          {"label": "leg 2: A sends to B", "result": "pass"},
                          {"label": "leg 2: B inbox (LINK QUALITY, #190)", "result": "pass"}],
                         station=True, miss="no decode")
        rows = mt.read(self.table)
        self.assertEqual(rows["600S", "A>B"]["result"], "PASS")
        self.assertEqual(rows["600S", "B>A"]["result"], "LINK QUALITY")

    def test_aqc_cases_are_independent(self):
        a, b = mock.Mock(k="a"), mock.Mock(k="b")
        summary = {"phases": [], "first_failure": None}
        # Normal setup, baseline links and releases, then AQC fails at the call.
        case = agent_walk._AqcCase
        with (self.fake() as run, mock.patch.dict(sys.modules, rt_stand=mock.Mock()),
              mock.patch.object(case, "grant_ale", return_value=(True, "ok")),
              mock.patch.object(case, "radio", return_value={}),
              mock.patch.object(case, "addr", return_value="peer"),
              mock.patch.object(case, "call", side_effect=[("claim", "ok"), (None, "timeout")]),
              mock.patch.object(case, "links", side_effect=[[{"role": "caller"}], [{"role": "called"}]]),
              mock.patch.object(case, "status", return_value={}),
              mock.patch.object(case, "wait_for", return_value=True),
              mock.patch.object(case, "release", return_value="ok"),
              mock.patch.object(case, "rest_text", return_value="ok")):
            run.commit, run.core = "aaaaaaa", "bbbbbbb"
            agent_walk.run_aqc_case(summary, self.directory, mock.Mock(st=[a, b]), lambda _: None)
        rows = mt.read(self.table)
        self.assertEqual(rows["ale", "A>B"]["result"], "PASS")
        self.assertEqual(rows["aqc-ale", "A>B"]["result"], "FAIL")
        self.assertIn("timeout", rows["aqc-ale", "A>B"]["cause"])

    def test_t1(self):
        with self.fake() as run:
            run.commit, run.core = "aaaaaaa", "bbbbbbb"
            mt.phase("ale_follow_on", "b", [{"result": "fail", "label": "move", "evidence": ["timeout"]}])
            mt.phase("aqc-ale", "a", [{"result": "pass"}])
            report = self.directory / "report.json"
            report.write_text(json.dumps({"suites": [{"specs": [{"tests": [{"results": [
                {"steps": [{"title": "75S"}, {"title": "75L", "error": {"message": "decode"}}]}]}]}]}]}))
            mt.compose_report(report)
        rows = mt.read(self.table)
        self.assertEqual(rows["ale_follow_on", "B>A"]["cause"], "move: timeout")
        self.assertEqual(rows["aqc-ale", "A>B"]["result"], "PASS")
        self.assertEqual(rows["75L", "self"]["result"], "FAIL")
        self.assertEqual(rows["75S", "self"]["result"], "PASS")


if __name__ == "__main__":
    unittest.main()
