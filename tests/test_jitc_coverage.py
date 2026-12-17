"""Keep the ALE procedure inventory aligned with numbered citations and live checks."""
import ast
from collections import Counter
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "docs/evaluation/jitc-coverage.md"
WEB = "apps/gale-web/src/screens/main"
CITATION = re.compile(r"\bsubtest\s*#?\s*(\d+)\b", re.I)


def citations():
    for folder in ("tools", "tests", "apps/gale-web/src", "apps/gale-web/e2e-roundtrip"):
        for path in (ROOT / folder).rglob("*"):
            if path.suffix in {".py", ".ts", ".tsx"} and path.is_file():
                for number in CITATION.findall(path.read_text()):
                    yield number, path.relative_to(ROOT).as_posix()


class Coverage(unittest.TestCase):
    def test_procedure_table(self):
        rows = [line.strip("| ").split(" | ") for line in DOC.read_text().splitlines()
                if line.startswith("| ")]
        self.assertEqual([r[0] for r in rows[1:]], ["35 / 5", "35 / 6", "Scan", "Group call", "AllCall", "AnyCall"])
        for procedure, case, evidence in rows[1:]:
            if procedure in ("Group call", "AllCall", "AnyCall"):
                name = {"Group call": "star_group", "AllCall": "allcall", "AnyCall": "anycall"}[procedure]
                path = "tests/ale_link_test.cpp"
                self.assertEqual(evidence, f"Tested at T0 `{path}::test_{name}`")
                source = (ROOT / path).read_text()
                self.assertIn(f"static void test_{name}()", source)
                self.assertIn(f"test_{name}();", source.split("int main(")[1])
                continue
            if procedure == "Scan":
                self.assertIn("Ten channels at both 2 and 5 channels per second", case)
                self.assertIn("Partial (offline)", evidence)
                self.assertIn("`tests/control_socket_test.cpp::cue`", evidence)
                self.assertIn("static void cue()", (ROOT / "tests/control_socket_test.cpp").read_text())
                for path, cls, method in (
                    ("tests/test_ale_scan_source.py", "Source", "test_jitc_ten_channel_scan"),
                    ("tests/test_gale_rx.py", "ScanCue", "test_jitc_scan_release"),
                ):
                    self.assertIn(f"`{path}::{cls}.{method}`", evidence)
                    tree = ast.parse((ROOT / path).read_bytes())
                    suite = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == cls)
                    self.assertIn(method, [n.name for n in suite.body if isinstance(n, ast.FunctionDef)])
                continue
            if not procedure.startswith("35 /"):
                self.assertEqual(evidence, "GAP")
                continue
            number, step = re.fullmatch(r"(\d+) / (\d+)", procedure).groups()
            self.assertEqual(number, "35")
            state = {"5": "up", "6": "ended"}[step]
            self.assertIn(f"`{state}`", case)
            for path, function in (("tools/agent_walk.py", "run_ale_case"), ("tools/ale_leg.py", "after_grant")):
                self.assertIn(f"`{path}::{function}`", evidence)
                tree = ast.parse((ROOT / path).read_bytes())
                fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == function)
                self.assertTrue(any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                                    and n.func.id == "main_reads" and any(isinstance(a, ast.Constant)
                                    and a.value == state for a in n.args) for n in ast.walk(fn)), (path, state))
            self.assertIn(f"`{WEB}/link.test.tsx`", evidence)
        # One file-level citation plus one at each of the stand's two observations.
        expected = Counter({("35", "tools/agent_walk.py"): 3, ("35", "tools/ale_leg.py"): 1,
                         ("35", f"{WEB}/link.test.tsx"): 1, ("35", f"{WEB}/link.ts"): 1})
        self.assertEqual(Counter(citations()), expected)


if __name__ == "__main__":
    unittest.main()
