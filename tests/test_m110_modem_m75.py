"""Run the m75 group of the vendored modem suite."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import m110_modem  # noqa: E402

if __name__ == '__main__':
    sys.exit(m110_modem.main('m75'))
