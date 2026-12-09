#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Drain the scanner's output into bounded active and previous logs."""

import os
import re
import sys

LIMIT = 50 * 1024 * 1024
CHUNK = 64 * 1024
RUNNER_LINE = re.compile(rb"^\S+ run\.sh: (ale-scan starting|ale-scan exited -?\d+; restarting in 30 s|stopped)\r?\n$")


def drain(source, path, limit=LIMIT):
    marker = b""
    log = open(path, "ab", buffering=0)
    try:
        size = log.tell()
        for chunk in iter(lambda: source.readline(min(CHUNK, limit)), b""):
            status_line = RUNNER_LINE.fullmatch(chunk)
            if size and size + len(chunk) > limit:
                log.close()
                os.replace(path, path + ".1")
                log = open(path, "ab", buffering=0)
                size = 0
                # The local page can still recover the scanner state from the new log.
                if marker and not status_line and len(marker) + len(chunk) <= limit:
                    log.write(marker)
                    size = len(marker)
            log.write(chunk)
            size += len(chunk)
            if status_line:
                marker = chunk
    finally:
        log.close()


if __name__ == "__main__":
    drain(sys.stdin.buffer, "ale-scan.log")
