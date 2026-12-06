#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""End-to-end test of the receive chain, without a radio:

  speech (synthetic vowel, pitch glide) -> MELPe 2400 encode -> 110A modulate (2400L)
  -> 8 kHz channel audio + noise -> tools/m110a_check.py (m110a_rx) -> payload bytes
  -> MELPe decode -> compare with decoding the original bits directly

Uses the private tools built on saga: the MELPe reference coder
(~/.local/lib/greybeard-ale/melpe-build/melpe) and m110a_tx_file / m110a_rx built
from third_party/m110-modem.

  chain_test.py [--snr-db 10] [--mode 2400L] [--rate 2400] [--keep DIR]

--keep DIR leaves three 8 kHz WAVs there for listening: speech_in.wav (the speech
given to the coder), channel.wav (the 110A signal in noise, as the receiver gets it)
and speech_out.wav (the speech decoded from the received bits).
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile

import numpy as np
from scipy.io import wavfile
from scipy.signal import lfilter, resample_poly

LIB = os.environ.get("GALE_LIB") or os.path.expanduser("~/.local/lib/greybeard-ale")
MELPE = f"{LIB}/melpe-build/melpe"
TX = f"{LIB}/m110a_tx_file"
CHECK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools", "m110a_check.py")


def speech(fs=8000, secs=3.0, seed=1):
    rng = np.random.default_rng(seed)
    n = int(secs * fs)
    f0 = np.linspace(100, 160, n)
    ph = np.cumsum(f0 / fs)
    src = (np.diff(np.floor(ph), prepend=0) > 0).astype(float)
    for fc, bw in ((600, 80), (1300, 120), (2500, 200)):
        r = np.exp(-np.pi * bw / fs)
        th = 2 * np.pi * fc / fs
        src = lfilter([1 - r], [1, -2 * r * np.cos(th), r * r], src)
    src = src / np.max(np.abs(src)) * 12000
    x = np.concatenate([np.zeros(fs // 2), src, np.zeros(fs // 2)]) + rng.normal(0, 30, n + fs)
    return x.astype("<i2")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--snr-db", type=float, default=10)
    ap.add_argument("--mode", default="2400L")
    ap.add_argument("--rate", type=int, default=2400)
    ap.add_argument("--keep")
    a = ap.parse_args()
    with tempfile.TemporaryDirectory() as d:
        speech().tofile(f"{d}/in.raw")
        b = ["-b", "56"] if a.rate != 600 else []
        subprocess.run([MELPE, *b, "-q", "-r", str(a.rate), "-m", "A", "-i", f"{d}/in.raw", "-o", f"{d}/v.bit"],
                       check=True, capture_output=True)
        bits = open(f"{d}/v.bit", "rb").read()
        subprocess.run([MELPE, *b, "-q", "-r", str(a.rate), "-m", "S", "-i", f"{d}/v.bit", "-o", f"{d}/ref.raw"],
                       check=True, capture_output=True)
        subprocess.run([TX, a.mode, f"{d}/v.bit", f"{d}/tx48.pcm"], check=True, capture_output=True)
        tx = np.fromfile(f"{d}/tx48.pcm", dtype="<i2").astype(float)
        audio = resample_poly(tx, 1, 6)  # 48 kHz -> 8 kHz channel audio
        rng = np.random.default_rng(2)
        p = np.mean(audio ** 2)
        lead = np.zeros(8000 * 2)
        sig = np.concatenate([lead, audio, lead])
        noise = rng.normal(0, np.sqrt(p * 3000 / 8000 / 10 ** (a.snr_db / 10) * 8000 / 3000 * 3000 / 4000), len(sig))
        y = sig + noise
        y = y / np.max(np.abs(y)) * 20000
        wavfile.write(f"{d}/cap.wav", 8000, y.astype("<i2"))
        subprocess.run([sys.executable, "-I", CHECK, f"{d}/cap.wav"], check=True, capture_output=True)
        res = json.load(open(f"{d}/cap.m110a.json"))
        got = [m for m in res["messages"] if m.get("success")]
        print(f"MELPe {a.rate} bps: {len(bits)} bytes; 110A {a.mode} at {a.snr_db:g} dB SNR in 3 kHz: "
              f"{res['preambles']} preamble(s), {len(got)} decoded")
        if not got:
            return 1
        rx = bytes.fromhex(got[0].get("hex", ""))
        same = rx[:len(bits)] == bits
        print(f"payload: {len(rx)} bytes received, MELPe bits {'identical' if same else 'DIFFER'}"
              + ("" if same else f" ({sum(x != y for x, y in zip(rx, bits))} bytes differ)"))
        open(f"{d}/rx.bit", "wb").write(rx[:len(bits)])
        subprocess.run([MELPE, *b, "-q", "-r", str(a.rate), "-m", "S", "-i", f"{d}/rx.bit", "-o", f"{d}/out.raw"],
                       check=True, capture_output=True)
        ref = np.fromfile(f"{d}/ref.raw", dtype="<i2")
        out = np.fromfile(f"{d}/out.raw", dtype="<i2")
        k = min(len(ref), len(out))
        if a.keep:
            os.makedirs(a.keep, exist_ok=True)
            wavfile.write(f"{a.keep}/speech_in.wav", 8000, speech())
            wavfile.write(f"{a.keep}/channel.wav", 8000, y.astype("<i2"))
            wavfile.write(f"{a.keep}/speech_out.wav", 8000, out)
        print(f"speech out: {len(out)} samples, {'identical to' if np.array_equal(ref[:k], out[:k]) else 'differs from'}"
              f" decoding the sent bits directly")
        return 0 if same else 1


if __name__ == "__main__":
    sys.exit(main())
