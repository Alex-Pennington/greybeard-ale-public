"""Check the per-block LAN log for a synthetic 2400S burst with coded-bit flips."""

import re
import subprocess
import sys
import unittest


class BlockErrorsTest(unittest.TestCase):
    def test_log_counts_injected_errors_by_block(self):
        for receiver in ("stream", "whole"):
            with self.subTest(receiver=receiver):
                result = subprocess.run(
                    [FIXTURE, receiver], check=True, capture_output=True, text=True
                )
                counts = re.findall(
                    r"rx: burst 1 block (\d+): block quality -?[\d.]+ dB, "
                    r"FEC hard-decision mismatches (\d+)",
                    result.stderr,
                )
                self.assertEqual(
                    counts, [("0", "1"), ("1", "0"), ("2", "3"), ("3", "1")],
                    result.stderr,
                )
                self.assertIn("2400S, 530 bytes", result.stderr)
                if receiver == "stream":
                    self.assertIn("3 blocks, 530 bytes delivered", result.stderr)


if __name__ == "__main__":
    FIXTURE = sys.argv.pop(1)
    unittest.main()
