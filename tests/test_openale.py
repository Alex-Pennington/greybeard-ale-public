# SPDX-License-Identifier: GPL-3.0-or-later
"""Run the openALE detector and word-position regressions in unit:ale."""
import os
from pathlib import Path
import subprocess
import unittest


class OpenALE(unittest.TestCase):
    def test_sample_positions(self):
        build = Path(os.environ.get("GALE_TEST_BUILD") or Path(__file__).resolve().parents[1] / "build")
        subprocess.run([build / "ale_stage1_test"], check=True)


if __name__ == "__main__":
    unittest.main()
