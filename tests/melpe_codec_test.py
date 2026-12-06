#!/usr/bin/env python3
"""Exercise the real MELPe command-line coder at each supported rate."""
import argparse
import math
from pathlib import Path
import struct
import subprocess
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("coder", type=Path)
    args = parser.parse_args()
    coder = args.coder.resolve()

    with tempfile.TemporaryDirectory(prefix="gale-melpe-") as directory:
        work = Path(directory)
        samples = (round(7000 * math.sin(i * 2 * math.pi * 177 / 8000))
                   for i in range(8000 * 2))
        (work / "in.raw").write_bytes(b"".join(struct.pack("<h", x) for x in samples))
        for rate in (600, 1200, 2400):
            for mode, source, output in (("A", "in.raw", "clip.bit"), ("S", "clip.bit", "out.raw")):
                subprocess.run([str(coder), "-q", "-r", str(rate), "-m", mode, "-i", source, "-o", output],
                               cwd=work, check=True, timeout=20)
            coded = (work / "clip.bit").read_bytes()
            decoded = (work / "out.raw").read_bytes()
            if not coded or not 30000 <= len(decoded) <= 34000 or not any(decoded):
                raise AssertionError(f"{rate}: invalid codec output")
            print(f"{rate}: {len(coded)} coded bytes, {len(decoded) // 2} decoded samples")


if __name__ == "__main__":
    main()
