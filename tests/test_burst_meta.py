# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline burst capture, store guard, private export and recording backfill."""
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import struct
import sys
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest import mock
import wave

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import ale_ctl
import ale_rlsu
import burst_meta as meta
import burst_meta_backfill as cli
import gale_flac
import gale_rx as rx
import mode_table


class BurstMetadata(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR"))
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.conf = dict(rx.DEFAULTS, store=tmp.name, terminal="fake",
                         **{"min-free-gb": "0", "radio-table": str(self.root / "absent")})
        self.term = self.root / "greybeard-ale/fake"
        self.term.mkdir(parents=True)
        self.day = Path(rx.recordings_dir(self.conf)) / "rec/2026-12-14"
        self.day.mkdir(parents=True)
        self.file = self.day / "20261214T010000Z_park.wav"
        self.guard = self.enterContext(mock.patch.object(rx, "_fake_mounted", return_value=True))
        self.radio = mock.Mock(offers_tx_meter=True)
        self.runner = SimpleNamespace(pdir=tmp.name, conf=self.conf, cat=self.radio, cat_stopped=False,
                                      seg=SimpleNamespace(path=str(self.file)), unit=lambda: False,
                                      log=mock.Mock(), channels=1, host={})
        with mock.patch.object(threading.Thread, "start"):
            self.runner.metadata = self.c = meta.Collector(rx, self.runner)

    def test_feedback_samples_and_failed_read(self):
        for n, sample in enumerate([dict(ptt_tx=True, alc=2, po=7, swr=1), OSError()]):
            self.c.start(("data", n), "600S", "test", self.file)
            loop = rx.AlcFeedback(self.runner)
            self.radio.read_tx_meter.side_effect = [dict(ptt_tx=False), sample]
            loop.begin(n, "110a", {"channel": "N1"})
            loop.poll(loop.due)
            self.c.finish(("data", n), dict(keyed=True, keyed_s=2.5, peak_dbfs=-7, ptt_on=100))
            row = self.c.build(*self.c.jobs.get_nowait())
            self.assertEqual((row["drive_dbfs"], row["keyed_s"]), (-7, 2.5))
            self.assertEqual(row["utc"], meta.utc(100))
            self.assertEqual(row["mode"], "600S")
            self.assertEqual(row["service"], "test")
            self.assertTrue(row["recording"].endswith(self.file.name))
            for k in ("alc", "po", "swr"):
                if n:
                    self.assertIsNone(row[k])
                    self.assertIn("failed", row["reasons"][k])
                else:
                    self.assertEqual(row[k], sample[k])
        self.c.start(("ale", 1), "RLSU", "test", self.file, observe=True)
        self.c.finish(("ale", 1), {"keyed": False})
        self.assertTrue(self.c.jobs.empty())

    def test_live_decoded_and_undecoded(self):
        label = self.file.stem
        self.runner.channel_of = lambda svc, channel: (dict(dial_hz=len(channel)), None)
        self.c.start(("data", 1), "ALE", "svc", self.file, channel=label)
        self.c.finish(("data", 1), {"keyed": True})
        tx = self.c.build(*self.c.jobs.get_nowait())
        self.assertEqual((tx["channel"], tx["dial_hz"]), (label, len(label)))
        for t, amp in ((99, 100), (100.5, 1000)):
            self.c.pcm(struct.pack("<h", amp) * 100, t)
        for decoded in (True, False):
            m = dict(mode="D7S", carrier_sample_utc=100, no_carrier_sample_utc=101)
            if decoded:
                m.update(snr_db=18.5, input_level_dbfs=-23.4)
            self.c.heard(m, decoded, "svc", label)
            row = self.c.build(*self.c.jobs.get_nowait())
            self.assertEqual((row["channel"], row["dial_hz"]), (label, len(label)))
            self.assertEqual(set(row), set(meta.FIELDS))
            self.assertIs(row["decoded"], decoded)
            self.assertAlmostEqual(row["floor_dbfs"], -50.31, places=2)
            self.assertAlmostEqual(row["level_dbfs"], -23.4 if decoded else -30.31, places=2)
            self.assertAlmostEqual(row["snr_db"], 18.5 if decoded else 19.956, places=2)
            self.assertEqual(row["utc"], meta.utc(100))
            self.assertNotIn("data_b64", row)
        self.assertIsNone(meta.receive({}, False)["snr_db"])
        self.runner.radios = {"primary": {}}
        self.runner.cat_radio = lambda: "primary"
        self.runner.tuned = (len(label), "USB")
        self.runner.radio_at = lambda radio: ({}, False)
        self.runner.own_transmission = lambda *args: False
        rx.Runner.observe_rx(self.runner, dict(m, radio="primary"), True)
        parked = self.c.build(*self.c.jobs.get_nowait())
        self.assertEqual((parked["channel"], parked["dial_hz"]), (None, len(label)))
        self.c.heard(dict(m, waveform="110D", snr_db=12.5), True, "svc")
        self.c.jobs.put(None)
        self.c.process()
        args, fields = self.runner.log.call_args
        self.assertEqual(args, ("appd-meta",))
        self.assertEqual(set(fields), {"mode", "carrier_sample_utc", *meta.RX})
        self.assertEqual((fields["mode"], fields["carrier_sample_utc"], fields["snr_db"]), ("D7S", 100, 12.5))

    def test_database_guard_and_export(self):
        self.guard.return_value = False
        with self.assertRaises(OSError):
            meta.database(rx, self.conf)
        self.assertFalse((self.term / "burst-meta.sqlite").exists())
        self.guard.return_value = True
        with closing(meta.database(rx, self.conf)) as db:
            self.assertEqual(db.execute("PRAGMA journal_mode").fetchone(), ("wal",))
            self.assertEqual(db.execute("SELECT version FROM schema_version").fetchall(), [(2,)])
            for t in [99, 100, 101]:
                row = meta.record(t, "tx", "ALE", "svc", self.file.name, meta.transmit([], -10, 2))
                meta.append(db, row)
            for sql in ("UPDATE bursts SET mode='other'", "DELETE FROM bursts"):
                with self.assertRaises(sqlite3.IntegrityError):
                    db.execute(sql)
            db.execute("INSERT OR REPLACE INTO bursts SELECT * FROM bursts")
            self.assertEqual(db.execute("SELECT count(*) FROM bursts").fetchone()[0], 3)
        dest = self.root / "copy.jsonl"
        with closing(meta.database(rx, self.conf, read=True)) as db:
            meta.export(db, meta.utc(100), meta.utc(101), dest)
            with self.assertRaises(FileExistsError):
                meta.export(db, meta.utc(100), meta.utc(101), dest)
        self.assertEqual(json.loads(dest.read_text())["utc"], meta.utc(100))
        self.assertEqual(dest.stat().st_mode & 0o777, 0o600)

    def test_migrate_v1_and_fill_from_log(self):
        path = self.term / "burst-meta.sqlite"
        path.touch(mode=0o600)
        with closing(sqlite3.connect(path)) as db:
            db.executescript("""
                CREATE TABLE schema_version(version INTEGER PRIMARY KEY CHECK(version=1));
                INSERT INTO schema_version VALUES(1);
                CREATE TABLE bursts(
                    id TEXT PRIMARY KEY NOT NULL, utc TEXT NOT NULL, source TEXT NOT NULL, direction TEXT NOT NULL,
                    mode TEXT, service TEXT, recording TEXT, alc REAL, po REAL, swr REAL, drive_dbfs REAL,
                    keyed_s REAL, level_dbfs REAL, floor_dbfs REAL, snr_db REAL, sinad_db REAL, decoded INTEGER,
                    reasons TEXT NOT NULL) WITHOUT ROWID;
                CREATE TRIGGER immutable_update BEFORE UPDATE ON bursts
                    BEGIN SELECT RAISE(ABORT,'append only'); END;
            """)
            origin = meta.stamp("2026-12-14T01:00:00Z")
            recording = str(self.file.relative_to(self.term))
            with db:
                for i in range(3):
                    db.execute("""INSERT INTO bursts(id,utc,source,direction,mode,service,recording,snr_db,reasons)
                                  VALUES(?,?,'live','rx','ALE','svc',?,?,'{}')""",
                               (str(i), meta.utc(origin + i), recording, i))
            before = db.execute("SELECT * FROM bursts ORDER BY id").fetchall()
        with closing(meta.database(rx, self.conf)) as db:
            rows = db.execute("SELECT * FROM bursts ORDER BY id").fetchall()
            self.assertEqual(rows, [r + (None, None) for r in before])
            self.assertEqual(db.execute("SELECT version FROM schema_version").fetchone(), (2,))
        label, dial = self.file.stem, len(recording)
        log = self.root / "observations.jsonl"
        log.write_text(json.dumps(dict(utc=meta.utc(origin + 1), channel=label, dial_hz=dial,
                                       mode="ALE", service="svc", recording=recording)))
        with wave.open(str(self.file), "wb") as f:
            f.setparams((1, 2, 8000, 0, "NONE", ""))
            f.writeframes(bytes(48000))
        self.assertEqual(cli.backfill(self.conf, self.day.name, list(cli.read_runs([log]))), 0)
        with closing(meta.database(rx, self.conf)) as db:
            rows = db.execute("SELECT * FROM bursts WHERE source='live' ORDER BY id").fetchall()
            self.assertEqual([r[:-2] for r in rows], before)
            self.assertEqual([r[-2:] for r in rows], [(None, None), (label, dial), (None, None)])
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("UPDATE bursts SET channel=NULL")

    def test_lqa_survives_restart_and_shares_fifo(self):
        label = self.file.stem
        dial = len(label)
        self.runner.channel_of = lambda svc, channel: (dict(dial_hz=dial), None)
        manager = ale_ctl.Manager(self.runner)
        claim = dict(service="svc", to="peer", ale_channel=label, lqa_poll=True, ale="linking")
        manager.claim_for = lambda peer: claim
        manager.note = lambda *args: manager.last.insert(0, {})
        self.runner.release = mock.Mock()
        manager.on_polled("peer", "caller rx=1/2 tx=3/4")
        manager.remember_link_quality(claim, "5/6", "7/8")
        manager.remember_link_quality(claim, "9/10", "31/31")
        self.assertEqual(manager.lqa_memory[("svc", "peer", label)][1], ((5, 6), (7, 8)))
        self.c.jobs.put(None)
        self.c.process()
        with mock.patch.object(threading.Thread, "start"):
            self.runner.metadata = meta.Collector(rx, self.runner)
        self.assertFalse(ale_ctl.Manager(self.runner).lqa_memory)
        self.runner.metadata.flush_once()
        with closing(meta.database(rx, self.conf)) as db:
            rows = db.execute("SELECT kind,rx_ber,rx_sinad,tx_ber,tx_sinad FROM lqa ORDER BY rx_ber").fetchall()
            self.assertEqual(rows, [("poll", 1, 2, 3, 4), ("call", 5, 6, 7, 8), ("call", 9, 10, None, None)])
            self.assertEqual(db.execute("SELECT DISTINCT service,peer,channel,dial_hz FROM lqa").fetchall(),
                             [("svc", "peer", label, dial)])
            for sql in ("DELETE FROM lqa", "UPDATE lqa SET rx_ber=0"):
                with self.assertRaises(sqlite3.IntegrityError):
                    db.execute(sql)
                db.rollback()
            page = db.execute("PRAGMA page_size").fetchone()[0]
            limit = db.execute("PRAGMA page_count").fetchone()[0] * page
            with db:
                db.execute("UPDATE burst_retention SET limit_bytes=?", (limit,))
            with self.assertLogs(meta.__name__, level="WARNING"):
                meta.append(db, meta.record(1, "rx", "ALE", "x" * (page * 2), None, {}))
            self.assertEqual(db.execute("SELECT count(*) FROM bursts").fetchone(), (0,))
            self.assertEqual(db.execute("SELECT count(*) FROM lqa").fetchone(), (3,))
            # An older LQA row must also yield to a more recent burst.
            with db:
                db.execute("UPDATE burst_retention SET limit_bytes=?", (limit + page * 10,))
            meta.append(db, meta.record(2, "rx", "ALE", "svc", None, {}))
            self.runner.metadata.lqa("svc", "peer" * page, label, ((1, 2), (3, 4)), "poll")
            _, row = self.runner.metadata.jobs.get_nowait()
            row["utc"] = meta.utc(1)
            meta.append(db, row)
            with db:
                db.execute("UPDATE burst_retention SET limit_bytes=?", (limit,))
            with self.assertLogs(meta.__name__, level="WARNING"):
                meta._prune(db)
            self.assertEqual(db.execute("SELECT utc FROM bursts").fetchall(), [(meta.utc(2),)])
            self.assertEqual(db.execute("SELECT count(*) FROM lqa").fetchone(), (3,))

    def test_fifo_size_limit(self):
        self.file.write_bytes(b"recording")
        self.file.with_suffix(".json").write_bytes(b"{}")

        def other_files():
            return {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in self.root.rglob("*")
                    if p.is_file() and p != self.term / "burst-meta.sqlite"}

        untouched = other_files()
        with closing(meta.database(rx, self.conf)) as db:
            self.assertEqual(db.execute("SELECT limit_bytes FROM burst_retention").fetchone(), (2000000000,))
            page = db.execute("PRAGMA page_size").fetchone()[0]

            def observation(t, pages):
                return meta.record(t, "rx", "ALE", "x" * (pages * page), str(self.file),
                                   dict(decoded=True, snr_db=10.25))

            for t in (104, 101, 103, 100, 102):
                meta.append(db, observation(t, 2))
            limit = db.execute("PRAGMA page_count").fetchone()[0] * page
            with db:
                db.execute("UPDATE burst_retention SET limit_bytes=?", (limit,))
            db.text_factory = bytes
            before = db.execute("SELECT * FROM bursts ORDER BY utc").fetchall()

        with closing(meta.database(rx, self.conf)) as db:
            with self.assertLogs(meta.__name__, level="WARNING") as logs:
                self.assertEqual(meta.append(db, observation(105, 4)), 1)
            self.assertEqual([r.getMessage() for r in logs.records],
                             [f"burst-meta-prune removed=2 oldest={meta.utc(100)} newest={meta.utc(101)}"])
            path = self.term / "burst-meta.sqlite"
            self.assertLessEqual(path.stat().st_size + Path(str(path) + "-wal").stat().st_size, limit)
            db.text_factory = bytes
            after = db.execute("SELECT * FROM bursts ORDER BY utc").fetchall()
            self.assertEqual(after[:-1], before[2:])
            self.assertEqual(after[-1][1], meta.utc(105).encode())
            for sql in ("DELETE FROM bursts", "UPDATE bursts SET mode='other'", "UPDATE bursts SET dial_hz=NULL"):
                with self.assertRaises(sqlite3.IntegrityError):
                    db.execute(sql)
        self.assertEqual(other_files(), untouched)

    def test_checkpoint_before_pruning_and_failed_delete(self):
        with closing(meta.database(rx, self.conf)) as db:
            row = meta.record(100, "tx", "ALE", "svc", None, {})
            meta.append(db, row)
            limit = db.execute("PRAGMA page_count").fetchone()[0] * db.execute("PRAGMA page_size").fetchone()[0]
            with db:
                db.execute("UPDATE burst_retention SET limit_bytes=?", (limit,))
            with self.assertNoLogs(meta.__name__):
                self.assertEqual(meta.append(db, row), 0)
            self.assertEqual(db.execute("SELECT id FROM bursts").fetchone(), (row["id"],))
            db.execute("""CREATE TEMP TRIGGER fail_prune AFTER DELETE ON bursts
                          BEGIN SELECT RAISE(ABORT,'failed prune'); END""")
            with db:
                db.execute("UPDATE burst_retention SET limit_bytes=1")
            with self.assertNoLogs(meta.__name__), self.assertRaisesRegex(sqlite3.IntegrityError, "failed prune"):
                meta._prune(db)
            db.execute("DROP TRIGGER fail_prune")
            with self.assertRaisesRegex(sqlite3.IntegrityError, "append only"):
                db.execute("DELETE FROM bursts")

    def test_legacy_database_prune_guard(self):
        path = self.term / "burst-meta.sqlite"
        path.touch(mode=0o600)
        with closing(sqlite3.connect(path)) as db:
            db.executescript("""
                PRAGMA auto_vacuum=NONE;
                CREATE TABLE schema_version(version INTEGER PRIMARY KEY);
                INSERT INTO schema_version VALUES(1);
                CREATE TABLE bursts(id TEXT PRIMARY KEY, utc TEXT);
                CREATE TRIGGER immutable_delete BEFORE DELETE ON bursts
                  BEGIN SELECT RAISE(ABORT,'append only'); END;
                INSERT INTO bursts VALUES('legacy','2026-12-14T00:00:00.000000Z');
            """)
        with closing(meta.database(rx, self.conf)) as db:
            self.assertEqual(db.execute("PRAGMA auto_vacuum").fetchone(), (2,))
            self.assertEqual(db.execute("SELECT id,channel,dial_hz FROM bursts").fetchone(), ("legacy", None, None))
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("DELETE FROM bursts")
            db.rollback()
            with db:
                db.execute("UPDATE burst_retention SET limit_bytes=1")
            with self.assertLogs(meta.__name__, level="WARNING"):
                meta._prune(db)
            self.assertEqual(db.execute("SELECT count(*) FROM bursts").fetchone(), (0,))

    def test_backfill_in_place(self):
        with wave.open(str(self.file), "wb") as f:
            f.setparams((1, 2, 8000, 0, "NONE", ""))
            for amp in (100, 100, 1000, 100, 100, 2000, 100):
                f.writeframes(struct.pack("<hh", amp, -amp) * 4000)
        before = self.file.read_bytes()
        self.file.with_suffix(".json").write_text(json.dumps(dict(service="svc", designator=self.file.stem, closed=True)))
        self.file.with_suffix(".results.json").write_text(json.dumps(dict(m110a=dict(messages=[
            dict(mode="600S", start_s=2, end_s=3, success=1)]))))
        files = set(self.day.iterdir())
        runs = [dict(mode="75S", utc="2026-12-14T01:00:05Z", decoded=False)]
        self.assertEqual(cli.backfill(self.conf, self.day.name, runs), 2)
        self.assertEqual(cli.backfill(self.conf, self.day.name, runs), 0)
        self.assertEqual(set(self.day.iterdir()), files)
        self.assertEqual(self.file.read_bytes(), before)
        with closing(meta.database(rx, self.conf, read=True)) as db:
            rows = [dict(zip(meta.FIELDS, x)) for x in db.execute("SELECT * FROM bursts ORDER BY utc")]
        self.assertEqual([r["decoded"] for r in rows], [1, 0])
        self.assertEqual([r["channel"] for r in rows], [self.file.stem] * 2)
        for r in rows:
            self.assertEqual(r["source"], "backfill")
            for k in meta.TX:
                self.assertIsNone(r[k])
                self.assertEqual(json.loads(r["reasons"])[k], "not recorded at the time")
            self.assertGreater(r["snr_db"], 19)
            self.assertLess(r["floor_dbfs"], r["level_dbfs"])

    def test_unreported_flac_candidate_and_payload_result(self):
        path = self.file.with_suffix(".flac")
        with closing(gale_flac.FlacWriter(path, 48000, 1)) as writer:
            for amp in (50, 50, 500, 50, 50, 1500, 50):
                writer.write(struct.pack("<hh", amp, -amp) * 24000)
        path.with_suffix(".results.json").write_text(json.dumps(dict(m110a=dict(messages=[
            dict(start_s=2, end_s=3, success=1, payload_sha256="abcdef123456" + "0" * 52)]))))
        result = self.root / "payload-air.json"
        result.write_text(json.dumps(dict(steps=[dict(mode="600S", ok=True, note="core holds DEC-abcdef123456: ok")])))
        before = path.read_bytes()
        self.assertEqual(cli.backfill(self.conf, self.day.name, list(cli.read_runs([result]))), 2)
        self.assertEqual(path.read_bytes(), before)
        with closing(meta.database(rx, self.conf, read=True)) as db:
            self.assertEqual(db.execute("SELECT mode,decoded FROM bursts ORDER BY utc").fetchall(),
                             [("600S", 1), (None, None)])

    def test_passive_meter_does_not_hold_completion(self):
        key = ("ale", 7)
        self.radio.cat_lock = threading.RLock()
        entered, release = threading.Event(), threading.Event()

        def slow_read():
            entered.set()
            release.wait(2)
            return dict(ptt_tx=True, po=7, alc=1, swr=0)

        self.radio.read_tx_meter.side_effect = slow_read
        self.c.start(key, "ALE", "svc", self.file, observe=True, claim="hold")
        self.c.radio_report("hold")
        self.assertTrue(self.c.meters.empty())
        self.c.radio_report("hold")
        worker = threading.Thread(target=self.c.observe, daemon=True)
        worker.start()
        try:
            self.assertTrue(entered.wait(1))
            self.c.finish(key, dict(keyed=True, keyed_s=1))
            row = self.c.build(*self.c.jobs.get_nowait())
            self.assertIsNone(row["po"])
            self.assertIn("po", row["reasons"])
        finally:
            release.set()
            self.c.meters.put(None)
            worker.join(1)

    def test_private_queue_recovers_after_guard_refusal(self):
        self.c.heard(dict(waveform="110D", input_level_dbfs=-20, snr_db=13), False, "svc")
        self.c.jobs.put(None)
        self.c.process()
        self.guard.return_value = False
        with self.assertRaises(OSError):
            self.c.flush_once()
        self.assertEqual(len(list(self.c.pending.glob("*.json"))), 1)
        self.guard.return_value = True
        self.c.flush_once()
        self.assertEqual(list(self.c.pending.iterdir()), [])
        with closing(meta.database(rx, self.conf, read=True)) as db:
            self.assertEqual(db.execute("SELECT mode,decoded,snr_db FROM bursts").fetchall(), [("110D", 0, 13)])

    def test_rlsu_call_and_scan_share_one_key(self):
        endpoint = ale_rlsu.Endpoint.__new__(ale_rlsu.Endpoint)
        endpoint.clock = lambda sample: 100 + sample / 48000
        endpoint.metadata, endpoint.client = mock.Mock(), mock.Mock()
        endpoint.mine, endpoint.attempt = 1, {"phase": "test"}
        endpoint.receive(dict(verdict="pass", start_sample=0, end_sample=24000,
                              pdu=dict(pdu="RLSU_Scanning_Call", called_address=1)))
        endpoint.receive(dict(verdict="pass", start_sample=24000, end_sample=48000, snr_db=12,
                              pdu=dict(pdu="RLSU_Call")))
        endpoint.metadata.put.assert_called_once()
        report = endpoint.metadata.put.call_args.args[0]
        self.assertEqual((report["carrier_sample_utc"], report["no_carrier_sample_utc"]), (100, 101))
        self.assertEqual(report["snr_db"], 12)
        self.assertTrue(report["metadata_only"])

    def test_unit_peak_and_ptt_duration(self):
        self.runner.unit = lambda: True
        with wave.open(str(self.file), "wb") as f:
            f.setparams((1, 2, 8000, 0, "NONE", ""))
            f.writeframes(struct.pack("<hh", 16384, -16384) * 4000)
        key = ("ale", 9)
        self.c.start(key, "ALE", "svc", self.file, observe=True)
        self.c.finish(key, {"keyed": True}, {"ptt_on": meta.utc(100), "ptt_off": meta.utc(101.5)})
        self.c.jobs.put(None)
        self.c.process()
        self.c.flush_once()
        with closing(meta.database(rx, self.conf, read=True)) as db:
            peak, seconds, alc = db.execute("SELECT drive_dbfs,keyed_s,alc FROM bursts").fetchone()
            self.assertAlmostEqual(peak, -6.021, places=3)
            self.assertEqual(seconds, 1.5)
            self.assertIsNone(alc)

    def test_public_table_excludes_private_rows(self):
        run = mode_table.Run(str)
        run.core, run.commit = "a" * 40, "b" * 40
        run.record("600S", "gangleri", "PASS")
        row = dict(run.rows[0], log="proof:1")
        mode_table.validate(row)
        self.assertNotIn(self.file.name, json.dumps(row))
        for extra in (dict(recording=str(self.file)), dict(frequency=12345678), dict(channel="N1")):
            with self.assertRaises(ValueError):
                mode_table.validate(dict(row, **extra))


if __name__ == "__main__":
    unittest.main()
