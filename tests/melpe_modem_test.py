#!/usr/bin/env python3
"""Send real streaming MELPe frames through the serial-tone burst builder."""
import argparse
import math
import os
from pathlib import Path
import struct
import tempfile

from gale_tx_loopback import gale_tx, receive, verdict
from melpe_stream_test import run


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--library", type=Path, required=True)
    parser.add_argument("--rx", type=Path, required=True)
    parser.add_argument("--tx-file", type=Path, required=True)
    args = parser.parse_args()
    env = dict(os.environ, GALE_M110A_TX_FILE=str(args.tx_file.resolve()))
    for rate, frame, detected in ((600, 720, "600H"), (1200, 540, "1200H"), (2400, 180, "2400V")):
        mode = f"{rate}V"
        count = frame * 24
        pcm = b"".join(struct.pack("<h", round(7000 * math.sin(i * 2 * math.pi * 177 / 8000)))
                       for i in range(count))
        library = args.library.resolve()
        payload = run(library, "encoder", rate, 73, pcm)
        expected = run(library, "decoder", rate, 3, payload)
        with tempfile.TemporaryDirectory(prefix="melpe-air-") as directory:
            bits = Path(directory) / "clip.bin"
            out = Path(directory) / "burst.wav"
            bits.write_bytes(payload)
            tx = gale_tx(env, "--waveform", "110a", "--mode", mode, "--digital-voice", "--in", bits, "--out", out)
            if tx.returncode != 0:
                raise AssertionError(f"{mode} burst build exit {tx.returncode}: {tx.stderr.strip()}")
            messages, error = receive(args.rx.resolve(), out, env)
            if error:
                raise AssertionError(error)
            ok, evidence = verdict(messages, payload, detected)
            if not ok:
                raise AssertionError(evidence)
            decoded = bytes.fromhex(next(m["hex"] for m in messages if m.get("success") == 1))
            if run(library, "decoder", rate, 3, decoded) != expected:
                raise AssertionError(f"{mode} decoded speech differs from the direct decode")
            print(f"{mode}: {evidence}, {count} playback samples identical")


if __name__ == "__main__":
    main()
