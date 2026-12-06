#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Words found and false words against SNR, on synthetic ALE in white noise.

  snr_sweep.py ALE_RX MAKE_ALE_WAV WORKDIR [--snrs -4,-6,...] [--tx 40] [--seeds 3] [--noise-mins 30]

MAKE_ALE_WAV is tests/make_ale_wav.cpp built. Each point is --seeds files of --tx
transmissions (TO x2, TIS x2). Found = transmitted words decoded in order (LCS);
false = decoded words never sent. --noise-mins of noise alone (SNR -60 dB) gives
the false-word rate with nothing on air.
"""
import argparse
import json
import subprocess
from pathlib import Path


def lcs(a, b):
    prev = [0] * (len(b) + 1)
    for x in a:
        cur = [0]
        for j, y in enumerate(b):
            cur.append(prev[j] + 1 if x == y else max(prev[j + 1], cur[j]))
        prev = cur
    return prev[-1]


def run(rx, wav):
    out = subprocess.run([rx, str(wav)], capture_output=True, text=True, check=True).stdout
    return [json.loads(l)["word"] for l in out.splitlines() if l.strip()]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("rx")
    ap.add_argument("gen")
    ap.add_argument("work")
    ap.add_argument("--snrs", default="-2,-4,-5,-6,-7,-8,-9,-10")
    ap.add_argument("--tx", type=int, default=40)
    ap.add_argument("--seeds", type=int, default=3)
    ap.add_argument("--noise-mins", type=float, default=30)
    a = ap.parse_args()
    w = Path(a.work)
    w.mkdir(parents=True, exist_ok=True)
    print(f"{'SNR dB':>7s} {'sent':>5s} {'found':>6s} {'%':>6s} {'false':>6s}")
    for snr in [float(s) for s in a.snrs.split(",")]:
        sent = found = false = 0
        for seed in range(1, a.seeds + 1):
            wav = w / f"s{snr:g}_{seed}.wav"
            txt = wav.with_suffix(".txt")
            if not wav.exists():
                txt.write_text(subprocess.run([a.gen, str(wav), str(snr), str(a.tx), str(seed)],
                                              capture_output=True, text=True, check=True).stdout)
            exp = txt.read_text().split()
            got = run(a.rx, wav)
            sent += len(exp)
            found += lcs(exp, got)
            false += sum(1 for x in got if x not in exp)
        print(f"{snr:7g} {sent:5d} {found:6d} {100 * found / sent:6.1f} {false:6d}")
    if a.noise_mins > 0:
        # ~3.2 s per transmission; enough transmissions of -60 dB signal to fill the time.
        n = max(1, int(a.noise_mins * 60 / 4.2))
        wav = w / f"noise_{a.noise_mins:g}m.wav"
        if not wav.exists():
            subprocess.run([a.gen, str(wav), "-60", str(n), "99"], capture_output=True, check=True)
        got = run(a.rx, wav)
        print(f"noise only, {a.noise_mins:g} min: {len(got)} false word(s)")


if __name__ == "__main__":
    main()
