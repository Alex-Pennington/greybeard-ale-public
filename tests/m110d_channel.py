#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Deterministic Appendix D channel gate and full-duration measurement for T1."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timezone
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "third_party/m110-modem/test/110d"))
import channel
import score

# Table D-XV payload rates, indexed by WID (same order as wid_data_rate).
RATES = (75, 150, 300, 600, 1200, 1600, 3200, 4800, 6400, 8000, 9600, 12000, 16000, 2400)
# Table D-LXIV AWGN rows 7 through 10 and 12, Poor row 3.
GATE = {7: "8PSK", 8: "16QAM", 9: "32QAM", 10: "64QAM", 12: "256QAM", 3: "BPSK"}


@dataclass(frozen=True)
class Cell:
    name: str
    wid: int
    args: tuple
    seconds: int
    seeds: range

    @property
    def snr(self):
        return self.args[self.args.index("--snr") + 1]


def cells(full):
    matrix = channel.matrices()
    # D.6.1 Table D-LXIV, each WID's AWGN and Poor columns in channel.py.
    # Six or thirty ten-minute bursts per cell, as in the #243 measurement.
    awgn, poor = matrix["table"]
    for wid in range(len(RATES)) if full else GATE:
        for condition, name, seeds in ((awgn, "AWGN", range(7201, 7207)),
                                       (poor, "Poor", range(7001, 7031))):
            if not full and (condition is poor) != (wid == 3):
                continue
            args = condition.args({"wid": wid})
            if args is not None:  # No Poor requirement for rows 11 and 12.
                yield Cell(name, wid, tuple(args), 600 if full else 60, seeds if full else seeds[:1])
    if full:
        # D.6.4, WID 10, five continuous minutes per sign. Reuse the matrix
        # presets so the offset and sweep definitions live in one place.
        plus, minus = [c for c in matrix["fading"] if c.label.startswith("D.6.4")]
        for sign, condition in (("+", plus), ("-", minus)):
            yield Cell("D.6.4 " + sign, 10, tuple(condition.args({})), 300, range(7401, 7405))
        # D.6.5, WID 10 AWGN at 24 dB, one hour total.
        sweep, = [c for c in matrix["drift"] if "D.6.5" in c.label and c.label.endswith("@24")]
        yield Cell("D.6.5", 10, tuple(sweep.args({})), 600, range(7601, 7607))


def burst(bins, cell, seed):
    payload = random.Random(seed).randbytes(cell.seconds * RATES[cell.wid] // 8)
    with tempfile.TemporaryDirectory(prefix="appd-") as work:
        clean, impaired = Path(work, "clean.wav"), Path(work, "impaired.wav")
        subprocess.run([bins / "m110d_tx", "--wid", str(cell.wid), "--interleaver", "long",
                        "--superframes", "20", "--rate", "9600", "--lead", "1", "--tail", "1",
                        "-o", clean], input=payload, check=True, capture_output=True)
        subprocess.run([bins / "m110d_chan", *cell.args, "--seed", str(seed), clean, impaired],
                       check=True, capture_output=True)
        fields = score.run_one(str(bins / "m110d_rx"), str(impaired))
    data = score.unescape(fields.get("text", "")).encode("latin-1")
    complete = (fields["_rc"] == 0 and fields.get("wid_checksum") == "ok"
                and fields.get("wid") == str(cell.wid) and fields.get("interleaver") == "long"
                and fields.get("eom") == "1" and len(data) == len(payload))
    return complete, sum((x ^ y).bit_count() for x, y in zip(data, payload)), 8 * min(len(data), len(payload))


def passed(cell, complete, wrong, bits):
    # Table D-LXIV (every listed WID row) and D.6.5 require coded BER <= 1e-5.
    # D.6.4 tests synchronization only. Never score a truncated decode as a pass.
    return complete and bits > 0 and (cell.name.startswith("D.6.4") or wrong * 100000 <= bits)


def measure(bins, full):
    start = time.monotonic()
    cases = list(cells(full))
    ok = True
    print("### Appendix D", "full run" if full else "gate", datetime.now(timezone.utc).date(),
          os.getenv("GALE_ALE_COMMIT", "")[:12])
    print("\nLong, 20 superframes. Counts cover complete and partial decodes.\n")
    print("| Case | WID | SNR dB | Complete | Compared bits | Wrong | BER | Result |")
    print("|---|---:|---:|---:|---:|---:|---:|---|")
    with ThreadPoolExecutor(max_workers=4 if full else 2) as pool:
        runs = {c: [pool.submit(burst, bins, c, seed) for seed in c.seeds] for c in cases}
        for c, futures in runs.items():
            done = wrong = bits = 0
            failed = []
            for seed, future in zip(c.seeds, futures):
                try:
                    complete, errors, compared = future.result()
                except (OSError, subprocess.SubprocessError) as exc:
                    print(f"FAIL {c.name} WID {c.wid} seed {seed}: {exc}", file=sys.stderr)
                    complete, errors, compared = False, 0, 0
                done += complete
                wrong += errors
                bits += compared
                if not complete:
                    failed.append(str(seed))
            valid = passed(c, not failed, wrong, bits)
            ok &= valid
            result = "PASS" if valid else "FAIL"
            if failed:
                result += " incomplete seeds " + ", ".join(failed)
            ber = f"{wrong / bits:.2e}" if bits else "unavailable"
            name = c.name if full else f"{c.name} {GATE[c.wid]}"
            print(f"| {name} | {c.wid} | {c.snr} | {done}/{len(futures)} | {bits:,} | {wrong:,} | {ber} | {result} |",
                  flush=True)
    print(f"\nElapsed {time.monotonic() - start:.1f} s.")
    return int(not ok)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--modem-bin", type=Path, required=True)
    parser.add_argument("--full", action="store_true")
    args = parser.parse_args()
    sys.exit(measure(args.modem_bin, args.full))
