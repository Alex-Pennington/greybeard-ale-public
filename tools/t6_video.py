#!/usr/bin/env python3 -I
# SPDX-License-Identifier: GPL-3.0-or-later
"""T6 video: stamp (menu output with times) now; subtitles and mux are added below."""
import sys
import time


def stamp():
    for line in sys.stdin:
        sys.stdout.write(f'{time.time():.3f} {line}')
        sys.stdout.flush()


if __name__ == '__main__':
    if sys.argv[1:2] == ['stamp']:
        stamp()
