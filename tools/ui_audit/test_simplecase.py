"""tools/ui_audit/simplecase.py runs, is deterministic, and its committed output is current.

Run: python3 -m unittest discover -s tools/ui_audit -p 'test_simplecase.py'
"""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SCRIPT = HERE / "simplecase.py"


def run(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-I", str(SCRIPT), *args], cwd=ROOT, capture_output=True, text=True, timeout=120)


class SimpleCase(unittest.TestCase):
    def test_runs_and_is_deterministic(self):
        a, b = run("--stdout"), run("--stdout")
        self.assertEqual(a.returncode, 0, a.stderr)
        self.assertEqual(a.stdout, b.stdout, "two runs over the same tree differ")
        d = json.loads(a.stdout)
        self.assertEqual([t["id"] for t in d["tasks"]], list("abcdefgh"))

    def test_every_anchor_is_in_the_source(self):
        d = json.loads(run("--stdout").stdout)
        self.assertEqual(d["stale_anchors"], [], "the UI changed under the audit: update the script's anchors")

    def test_needed_never_exceeds_visible(self):
        d = json.loads(run("--stdout").stdout)
        for t in d["tasks"]:
            for s in t["steps"]:
                v, n = s["counts"]["visible"], s["counts"]["needed"]
                for k in ("keys", "fields", "rows", "words"):
                    self.assertLessEqual(n[k], v[k] + 0, f"{t['id']} {s['screen']} {k}")

    def test_every_element_has_a_basis_and_a_standard_column(self):
        d = json.loads(run("--stdout").stdout)
        for t in d["tasks"]:
            for s in t["steps"]:
                for e in s["elements"]:
                    self.assertTrue(e["basis"], e["id"])
                    self.assertTrue(e["std"], e["id"])
        for f in d["findings"]:
            self.assertTrue(f["source"] and f["standard_basis"] and f["there_for"], f["rank"])

    def test_committed_output_is_current(self):
        r = run("--check")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


class RoadmapEdits(unittest.TestCase):
    """The digest covers the ROADMAP.md lines the audit cites, not the whole file. Run on a copy of
    the tree under local/ (git-ignored), never /tmp."""

    def setUp(self):
        base = ROOT / "local" / "test-simplecase"
        base.mkdir(parents=True, exist_ok=True)
        self.tmp = Path(tempfile.mkdtemp(dir=base))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        shutil.copytree(ROOT / "apps" / "gale-web" / "src", self.tmp / "apps" / "gale-web" / "src")
        (self.tmp / "tools" / "ui_audit").mkdir(parents=True)
        shutil.copy2(SCRIPT, self.tmp / "tools" / "ui_audit" / "simplecase.py")
        shutil.copy2(SCRIPT.parent / "untag.py", self.tmp / "tools" / "ui_audit" / "untag.py")
        shutil.copy2(SCRIPT.parent / "sheet.py", self.tmp / "tools" / "ui_audit" / "sheet.py")
        shutil.copytree(ROOT / "apps" / "gale-web" / "sheets", self.tmp / "apps" / "gale-web" / "sheets")
        shutil.copytree(ROOT / "apps" / "gale-web" / "lang", self.tmp / "apps" / "gale-web" / "lang")
        (self.tmp / "docs" / "ui-review").mkdir(parents=True)
        for f in ("simplecase.md", "simplecase.json"):
            shutil.copy2(ROOT / "docs" / "ui-review" / f, self.tmp / "docs" / "ui-review" / f)
        self.roadmap = self.tmp / "ROADMAP.md"
        shutil.copy2(ROOT / "ROADMAP.md", self.roadmap)

    def check(self) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, "-I", str(self.tmp / "tools" / "ui_audit" / "simplecase.py"), "--check"],
                              cwd=self.tmp, capture_output=True, text=True, timeout=120)

    def test_copy_is_current(self):
        r = self.check()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_unrelated_roadmap_edit_leaves_check_green(self):
        with self.roadmap.open("a", encoding="utf-8") as f:
            f.write("\nAn unrelated paragraph another session added.\n")
        r = self.check()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_moving_roadmap_citations_down_twenty_lines_keeps_check_green(self):
        text = self.roadmap.read_text(encoding="utf-8")
        self.roadmap.write_text("\n" * 20 + text, encoding="utf-8")
        r = self.check()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_removing_a_cited_roadmap_line_makes_check_stale(self):
        lines = self.roadmap.read_text(encoding="utf-8").splitlines(keepends=True)
        cited = next(line for line in lines if "*Core, RC-06 and RC-07:*" in line)
        lines.remove(cited)
        self.roadmap.write_text("".join(lines), encoding="utf-8")
        r = self.check()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)

    def test_edit_to_a_cited_roadmap_line_makes_check_stale(self):
        text = self.roadmap.read_text(encoding="utf-8")
        anchor = "*Core, RC-06 and RC-07:*"
        self.assertIn(anchor, text)
        self.roadmap.write_text(text.replace(anchor, anchor + " (edited)", 1), encoding="utf-8")
        r = self.check()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
