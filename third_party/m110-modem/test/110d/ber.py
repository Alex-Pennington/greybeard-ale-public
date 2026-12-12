#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Measure decoded BER against the complete known payload of an Appendix D capture."""

import argparse
from decimal import Decimal
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import score


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rx", required=True)
    parser.add_argument("--wav", required=True)
    parser.add_argument("--expected", type=Path, required=True, help="complete transmitted payload bytes")
    parser.add_argument("--wid", type=int, choices=range(14), required=True)
    parser.add_argument("--interleaver", default="long", choices=("ultra-short", "short", "medium", "long"))
    parser.add_argument("--max-ber", type=Decimal, required=True)
    parser.add_argument("--timeout", type=float, default=600)
    args = parser.parse_args()
    if not args.max_ber.is_finite() or not 0 <= args.max_ber <= 1:
        parser.error("--max-ber must be between zero and one")
    try:
        expected = args.expected.read_bytes()
        if not expected:
            parser.error("the reference payload is empty")
        decoded = score.run_one(args.rx, args.wav, timeout=args.timeout)
        received = score.unescape(decoded.get("text", "")).encode("latin-1")
    except (OSError, subprocess.SubprocessError, UnicodeError) as exc:
        print(f"BER measurement failed: {exc}", file=sys.stderr)
        return 2

    error_bits = sum((a ^ b).bit_count() for a, b in zip(expected, received))
    compared_bits = min(len(expected), len(received)) * 8
    missing_bits = max(0, len(expected) - len(received)) * 8
    extra_bits = max(0, len(received) - len(expected)) * 8
    valid_mode = (decoded.get("_rc") == 0 and decoded.get("wid_checksum") == "ok"
                  and decoded.get("wid") == str(args.wid)
                  and decoded.get("interleaver") == args.interleaver)
    ber = Decimal(error_bits) / compared_bits if compared_bits else None
    print(f"compared_bits={compared_bits} error_bits={error_bits} "
          f"missing_bits={missing_bits} extra_bits={extra_bits} "
          f"mode_ok={int(valid_mode)} ber={ber if ber is not None else 'unavailable'}")
    return int(not valid_mode or bool(missing_bits or extra_bits)
               or ber is None or ber > args.max_ber)


if __name__ == "__main__":
    sys.exit(main())
