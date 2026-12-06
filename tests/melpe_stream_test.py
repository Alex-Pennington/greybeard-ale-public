#!/usr/bin/env python3
"""Exercise the recovered MELPe streaming API in isolated codec processes."""
import argparse
import math
from pathlib import Path
import struct
import subprocess
import sys


def run(path, role, rate, chunk, source):
    return subprocess.run([sys.executable, str(Path(__file__).resolve().parents[1] / "tools" / "gale_melpe.py"),
                           str(path), role, str(rate), str(chunk)], input=source, stdout=subprocess.PIPE,
                          check=True, timeout=20).stdout


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("library", type=Path)
    args = parser.parse_args()
    path = args.library.resolve()
    for rate, frame in ((600, 720), (1200, 540), (2400, 180)):
        count = 24 * frame
        pcm = b"".join(struct.pack("<h", round(7000 * math.sin(i * 2 * math.pi * 177 / 8000)))
                       for i in range(count))
        coded = run(path, "encoder", rate, 73, pcm)
        assert coded and coded == run(path, "encoder", rate, frame, pcm), rate
        decoded = run(path, "decoder", rate, 3, coded)
        assert len(decoded) == 2 * count and any(decoded), rate
        assert decoded == run(path, "decoder", rate, len(coded), coded), rate
        print(f"{rate}: fragmented and frame-aligned output agree, {count} decoded samples")


if __name__ == "__main__":
    main()
