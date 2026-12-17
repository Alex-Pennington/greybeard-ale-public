"""The station records are guarded in the deploy code (Alex, 2026-12-10, ROADMAP.md "Landing order": "Guard the code").

  python3 -I tests/test_store_guard.py

Corrected the same day: "recordings are not station records". T0 runs it. It fails when deploy code reaches into a
station record outside what --fresh may write:
  - tools/fresh_station.py: STATION_RECORDS (station_records) names the records, the core's db-dir and its backups;
    recordings and working data (words, scan-log, captures, wwv-runs, spool, lqa, health, jobs, results) are not;
    store_write refuses a write into a record but the db-dir --fresh replaces and this run's backup (store_allowed);
    every write call in the file passes its path through Station.w or store_write (a new one that does not fails
    here, with its line).
  - tools/deploy_station.py and the station maps under deploy/: they never name the store.
  - the per-run check measures the db-dir and earlier backups by lstat.
No station, no ssh.
"""
import ast
import os
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from station_fixture import example_tree  # noqa: E402
sys.path.insert(0, os.path.join(ROOT, "tools"))

import fresh_station as fs  # noqa: E402

# The calls that write, and which of their positional arguments are the paths written (None: the first).
OS_WRITES = {"open": (0,), "makedirs": (0,), "mkdir": (0,), "rename": (0, 1), "replace": (0, 1), "unlink": (0,), "remove": (0,),
             "rmdir": (0,), "removedirs": (0,), "chmod": (0,), "chown": (0,), "lchown": (0,), "symlink": (1,),
             "link": (1,), "truncate": (0,), "utime": (0,), "mkfifo": (0,), "mknod": (0,)}
SHUTIL_WRITES = {"copy": (1,), "copy2": (1,), "copyfile": (1,), "copytree": (1,), "move": (0, 1), "rmtree": (0,),
                 "copymode": (1,), "copystat": (1,), "chown": (0,)}
METHOD_WRITES = {"install_bytes": (0,), "move_aside": (0,), "write_text": None, "write_bytes": None}
GUARDS = ("w", "store_write")


def _guarded(node):
    """True when node is a call to self.w(...) or store_write(...)."""
    if not isinstance(node, ast.Call):
        return False
    f = node.func
    return (isinstance(f, ast.Name) and f.id in GUARDS) or (isinstance(f, ast.Attribute) and f.attr in GUARDS)


def _open_writes(call):
    mode = call.args[1] if len(call.args) > 1 else next((k.value for k in call.keywords if k.arg == "mode"), None)
    return isinstance(mode, ast.Constant) and isinstance(mode.value, str) and any(c in mode.value for c in "wax+")


def unguarded_writes(src, name="<src>"):
    """['name:line: call'] for each write call whose path is not passed through the guard."""
    bad = []
    for node in ast.walk(ast.parse(src)):
        if not isinstance(node, ast.Call):
            continue
        f, which = node.func, None
        if isinstance(f, ast.Name) and f.id == "open":
            which = (0,) if _open_writes(node) else None
        elif isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and f.value.id == "os":
            which = OS_WRITES.get(f.attr)
        elif isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and f.value.id == "shutil":
            which = SHUTIL_WRITES.get(f.attr)
        elif isinstance(f, ast.Attribute) and f.attr in METHOD_WRITES:
            which = METHOD_WRITES[f.attr]
            if which is None:   # pathlib: the path is the object the method is called on
                if not _guarded(f.value):
                    bad.append(f"{name}:{node.lineno}: {ast.unparse(node)[:120]}")
                continue
        if not which:
            continue
        for i in which:
            if i < len(node.args) and not _guarded(node.args[i]):
                bad.append(f"{name}:{node.lineno}: {ast.unparse(node)[:120]}")
                break
    return bad


class StationRecords(unittest.TestCase):
    """STATION_RECORDS (Alex, 2026-12-10: "recordings are not station records"): the core's db-dir and its backups."""
    ROOT = "/srv/greybeard-store"
    DB = ROOT + "/greybeard-ale/har/core-db"
    BK = ROOT + "/greybeard-ale/har/core-backups/20261210T000000Z-fresh"

    def test_the_records_are_the_db_dir_and_its_backups_and_nothing_else(self):
        self.assertEqual(fs.station_records(self.DB), [self.DB, self.ROOT + "/greybeard-ale/har/core-backups"])
        self.assertEqual(fs.store_allowed(self.DB, self.BK), [self.DB, self.BK])

    def test_a_write_into_a_record_outside_this_run_s_db_dir_and_backup_is_refused(self):
        recs, ok = fs.station_records(self.DB), fs.store_allowed(self.DB, self.BK)
        for p in (self.ROOT + "/greybeard-ale/har/core-backups/20261201T000000Z-fresh/db-dir/x.db",
                  self.ROOT + "/greybeard-ale/har/core-backups", self.DB + "/../core-backups/old/x"):
            with self.assertRaises(fs.Failed, msg=p):
                fs.store_write(p, ok, recs, self.ROOT)
        for p in (self.DB + "/x.db", self.BK + "/setup/a", "/etc/greybeard-ale/gale-rx.conf"):
            self.assertEqual(fs.store_write(p, ok, recs, self.ROOT), p)

    def test_recordings_and_working_data_are_not_records(self):
        recs, ok = fs.station_records(self.DB), fs.store_allowed(self.DB, self.BK)
        for sub in ("words/words-20261210.jsonl", "scan-log/x.log", "captures/a.wav", "wwv-runs/r.json",
                    "amateur/spool/x", "lqa/lqa.sqlite", "health/health.json", "rx897/a.wav", "rsp2-trace/x.iq"):
            p = f"{self.ROOT}/greybeard-ale/har/{sub}"
            self.assertEqual(fs.store_write(p, ok, recs, self.ROOT), p, sub)
        for p in (self.ROOT + "/jobs/pending/x", self.ROOT + "/results/x"):
            self.assertEqual(fs.store_write(p, ok, recs, self.ROOT), p)

    def test_before_the_db_dir_is_known_the_whole_store_is_kept_from(self):
        self.assertRaises(fs.Failed, fs.store_write, self.ROOT + "/greybeard-ale/har/words/x", [], None, self.ROOT)

    def test_the_station_side_refuses_through_its_own_guard(self):
        with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR") or None) as root:
            st = object.__new__(fs.Station)
            st.sys = type("Sys", (), {"store_root": root})()
            self.assertRaises(fs.Failed, st.w, os.path.join(root, "anything"))   # before the plan names the db-dir
            st.db, st.bk = os.path.join(root, "s", "core-db"), os.path.join(root, "s", "core-backups", "u-fresh")
            self.assertEqual(st.w(os.path.join(st.db, "a.db")), os.path.join(st.db, "a.db"))
            self.assertRaises(fs.Failed, st.w, os.path.join(root, "s", "core-backups", "older", "a.db"))
            self.assertEqual(st.w(os.path.join(root, "s", "captures", "a.wav")), os.path.join(root, "s", "captures", "a.wav"))


class EveryWriteIsGuarded(unittest.TestCase):
    def test_every_write_in_fresh_station_goes_through_the_guard(self):
        path = os.path.join(ROOT, "tools", "fresh_station.py")
        with open(path) as f:
            bad = unguarded_writes(f.read(), "tools/fresh_station.py")
        self.assertEqual(bad, [], "a write that does not pass its path through Station.w or store_write")

    def test_the_scan_catches_a_new_unguarded_write(self):
        src = ("def f(self, p):\n    os.makedirs(self.w(p))\n    with open(p, 'w') as fh:\n        pass\n"
               "    shutil.copy2(p, self.w(p))\n    os.rename(self.w(p), p)\n    ds.install_bytes(p, b'', 0, 0, 0, None)\n")
        bad = unguarded_writes(src)
        self.assertEqual(sorted(int(b.split(":")[1]) for b in bad), [3, 6, 7], bad)

    def test_deploy_station_and_the_station_maps_never_name_the_store(self):
        hits = []
        with open(os.path.join(ROOT, "tools", "deploy_station.py")) as f:
            for n, ln in enumerate(f, 1):
                if fs.STORE_ROOT in ln or "greybeard-store" in ln:
                    hits.append(f"tools/deploy_station.py:{n}")
        for dp, _, fns in os.walk(os.path.join(example_tree(), "deploy", "stations")):
            for fn in fns:
                p = os.path.join(dp, fn)
                try:
                    with open(p, errors="replace") as f:
                        for n, ln in enumerate(f, 1):
                            if fs.STORE_ROOT in ln:
                                hits.append(f"{os.path.relpath(p, ROOT)}:{n}")
                except OSError:
                    continue
        self.assertEqual(hits, [], "deploy code or a station map names the station store")


class OnlyRecordsAreMeasured(unittest.TestCase):
    def test_the_per_run_check_lists_the_db_and_earlier_backups_without_reading_files(self):
        with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR") or None) as root:
            db, backups = fs.station_records(os.path.join(root, "core-db"))
            earlier = os.path.join(backups, "20261201T000000Z-fresh")
            current = os.path.join(backups, "20261210T000000Z-fresh")
            for directory in (db, earlier, current, os.path.join(root, "captures")):
                os.makedirs(directory)
                with open(os.path.join(directory, "fixture"), "wb") as fh:
                    fh.write(b"fixture")

            with mock.patch("builtins.open", side_effect=AssertionError("a file was read")), mock.patch.object(
                    fs, "sha_file", side_effect=AssertionError("a file was hashed")):
                roots = [db, *fs.earlier_backups(backups, current)]
                self.assertEqual(roots, [db, earlier])
                before = {path: fs.measure_records(path) for path in roots}
                for path, records in before.items():
                    self.assertEqual(set(records), {"fixture"})
                    self.assertEqual(fs.record_breaches(records, path), [])


if __name__ == "__main__":
    unittest.main()
