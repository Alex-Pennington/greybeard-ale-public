#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""tools/proofs_report.py never puts Signalogic audio on the page, whatever the inbox says.

  python3 -I tests/test_proofs_signalogic_guard.py [-v]

Signalogic's samples (set T13) give no right to copy. The made inbox here holds a T13 set
whose JSON lists audio anyway, a set under another id that names Signalogic, a set that
points at a file inside the Signalogic folder, and an ordinary set whose audio must stay.
The guard is checked on its own and through a whole page build.
"""
import contextlib
import io
import json
import shutil
import struct
import sys
import tempfile
import unittest
import wave
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "tools"))
import proofs_report as pr  # noqa: E402


def wav(p):
    with wave.open(str(p), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(struct.pack("<800h", *([500, -500] * 400)))


def item(name, files):
    return {"name": name, "mode": "m", "status": "pass", "decoded": "d",
            "audio": [{"label": f"L{k}", "file": f} for k, f in enumerate(files)]}


class Guard(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.sig = self.tmp / "signalogic"
        (self.sig / "melp").mkdir(parents=True)
        wav(self.sig / "melp" / "theirs.wav")
        self.inbox = self.tmp / "inbox"
        self.inbox.mkdir()
        for n in ("ours.wav", "t13_a.wav", "t13_b.wav", "named.wav"):
            wav(self.inbox / n)
        sets = {
            "t13.json": {"id": "T13", "order": 45, "title": "MELPe coder against an independent maker's samples",
                         "items": [item("eng_m", ["t13_a.wav", "t13_b.wav"]), item("eng_f", ["t13_a.wav"])]},
            "t13b.json": {"id": "T13X", "order": 46, "title": "Second look", "decoder": "MELPe, against SIGNALOGIC decodes",
                          "items": [item("fr_m", ["named.wav"])]},
            "t20.json": {"id": "T20", "order": 47, "title": "Points into the folder",
                         "items": [item("x", [str(self.sig / "melp" / "theirs.wav"), "ours.wav"])]},
            "t21.json": {"id": "T21", "order": 48, "title": "Ordinary set", "items": [item("y", ["ours.wav"])]},
        }
        for n, s in sets.items():
            (self.inbox / n).write_text(json.dumps(s))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def check_sets(self, sets):
        by = {s["id"]: s for s in sets}
        for sid in ("T13", "T13X"):
            for it in by[sid]["items"]:
                self.assertNotIn("audio", it, f"{sid} {it['name']} kept audio")
        self.assertEqual([a["label"] for a in by["T20"]["items"][0]["audio"]], ["L1"])
        self.assertEqual([a["label"] for a in by["T21"]["items"][0]["audio"]], ["L0"])

    def test_guard_on_loaded_inbox(self):
        sets = pr.load_inbox(self.inbox)
        self.assertEqual(pr.drop_signalogic_audio(sets, str(self.sig)), 5)
        self.check_sets(sets)

    def test_t13_id_alone_is_enough(self):
        s = [{"id": "t13", "title": "anything", "items": [item("a", [str(self.inbox / "ours.wav")])]}]
        pr.drop_signalogic_audio(s, str(self.sig))
        self.assertNotIn("audio", s[0]["items"][0])

    def test_page(self):
        """The whole page build, with the two sets it decodes itself (T1, T2) stubbed out."""
        vectors = ROOT / "sources" / "external" / "wave-owl__ale-core" / "vectors"
        if not vectors.is_dir():
            self.skipTest("Wave-owl vectors are absent from sources/ in this checkout")
        out = self.tmp / "out"
        saved = (pr.set_ale_vectors, pr.set_join, sys.argv)
        stub = {"items": [{"name": "v", "mode": "m", "status": "pass", "decoded": "d"}]}
        pr.set_ale_vectors = lambda *a: dict(stub, id="T1", order=10, title="T1")
        pr.set_join = lambda *a: dict(stub, id="T2", order=20, title="T2")
        sys.argv = ["proofs_report.py", "--out", str(out), "--inbox", str(self.inbox), "--no-chain",
                    "--signalogic-dir", str(self.sig)]
        err = io.StringIO()
        try:
            with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
                pr.main()
        finally:
            pr.set_ale_vectors, pr.set_join, sys.argv = saved
        self.assertEqual(err.getvalue().count("audio dropped"), 5)
        files = json.loads((out / "files.json").read_text())
        self.assertEqual(len(files), 2, files)
        self.assertTrue(all(k.startswith(("audio/t20-", "audio/t21-")) for k in files), files)
        self.assertEqual(sorted(p.name for p in (out / "audio").iterdir()), sorted(Path(k).name for k in files))
        self.check_sets(json.loads((out / "proofs.json").read_text())["sets"])
        page = (out / "index.html").read_text()
        t13 = page[page.index('id="t13"'):page.index('id="t13x"')]
        self.assertNotIn("<audio", t13)


if __name__ == "__main__":
    unittest.main()
