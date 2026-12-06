# SPDX-License-Identifier: GPL-3.0-or-later
"""tools/sdr_input.py: the SDR input from the radio table's receive-only ale-scan row."""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "tools"))
import sdr_input  # noqa: E402

SCANNER = {"radio": "rsp2", "driver": "ale-scan", "receive": True, "transmit": False}
KEYED = {"radio": "ft897d", "driver": "gale-rx", "receive": True, "transmit": True}


class SdrInput(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR"))
        self.addCleanup(self.d.cleanup)
        self.path = os.path.join(self.d.name, "radios.json")

    def table(self, *rows):
        with open(self.path, "w") as f:
            json.dump({"version": 1, "radios": list(rows)}, f)

    def run_main(self):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = sdr_input.main(["--table", self.path])
        return rc, out.getvalue(), err.getvalue()

    def test_the_row_s_letter(self):
        for letter in ("H", "A", "B", "C"):
            self.table(KEYED, dict(SCANNER, sdrInput=letter))
            self.assertEqual(self.run_main(), (0, letter + "\n", ""))

    def test_no_column_no_row_or_no_table_is_the_model_s_default(self):
        self.table(KEYED, SCANNER)
        self.assertEqual(self.run_main(), (0, "", ""))
        self.table(KEYED)
        self.assertEqual(self.run_main(), (0, "", ""))
        os.unlink(self.path)
        self.assertEqual(self.run_main(), (0, "", ""))

    def test_the_keyed_radio_s_column_is_not_the_sdr_s(self):
        self.table(dict(KEYED, sdrInput="B"), SCANNER)
        self.assertEqual(self.run_main(), (0, "", ""))

    def test_a_bad_letter_two_scanners_or_a_bad_table_refuse(self):
        for rows in ((dict(SCANNER, sdrInput="Z"),), (dict(SCANNER, sdrInput="a"),),
                     (dict(SCANNER, sdrInput=1),), (SCANNER, dict(SCANNER, radio="rsp3"))):
            self.table(*rows)
            rc, out, err = self.run_main()
            self.assertEqual((rc, out), (2, ""), rows)
            self.assertTrue(err.startswith("sdr_input: "), err)
        with open(self.path, "w") as f:
            f.write("{not json")
        self.assertEqual(self.run_main()[0], 2)


if __name__ == "__main__":
    unittest.main()
