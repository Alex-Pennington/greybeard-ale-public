#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Build a wideband CS16 I/Q test file from 8 kHz ALE audio WAVs.

Each signal is placed as USB at a dial frequency, as a radio tuned there would
send it, then summed with white noise and an optional carrier.

usage: make_iq.py OUT.cs16 --rate 2000000 --center-khz 4900 [--secs 12]
                  [--noise-dbfs -60] [--carrier-khz K --carrier-dbfs D]
                  WAV:DIAL_KHZ[:LEVEL_DBFS[:START_S]] ...
"""
import argparse
import wave

import numpy as np
from scipy.signal import hilbert, resample_poly


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--rate", type=int, required=True)
    ap.add_argument("--center-khz", type=float, required=True)
    ap.add_argument("--secs", type=float, default=12.0)
    ap.add_argument("--noise-dbfs", type=float, default=-60.0, help="noise power per complex sample")
    ap.add_argument("--carrier-khz", type=float)
    ap.add_argument("--carrier-dbfs", type=float, default=-20.0)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("signals", nargs="*")
    a = ap.parse_intermixed_args()

    n = int(a.secs * a.rate)
    rng = np.random.default_rng(a.seed)
    sigma = 10 ** (a.noise_dbfs / 20) / np.sqrt(2)
    x = np.empty(n, dtype=np.complex64)
    x.real = rng.normal(0, sigma, n).astype(np.float32)
    x.imag = rng.normal(0, sigma, n).astype(np.float32)

    for spec in a.signals:
        parts = spec.split(":")
        path, dial = parts[0], float(parts[1])
        level = float(parts[2]) if len(parts) > 2 else -30.0
        start = float(parts[3]) if len(parts) > 3 else 0.5
        with wave.open(path) as w:
            assert w.getframerate() == 8000 and w.getnchannels() == 1 and w.getsampwidth() == 2
            audio = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float64)
        audio /= np.sqrt(np.mean(audio ** 2)) + 1e-12
        analytic = hilbert(audio).astype(np.complex64)          # positive frequencies only: USB
        up = resample_poly(analytic, a.rate // 8000, 1).astype(np.complex64)  # at the I/Q rate
        i0 = int(start * a.rate)
        m = min(len(up), n - i0)
        f = (dial - a.center_khz) * 1e3
        amp = np.float32(10 ** (level / 20) / np.sqrt(2))
        step = 1 << 22
        for k in range(0, m, step):                              # mix in chunks: bounded memory
            e = min(m, k + step)
            ph = 2 * np.pi * f * (np.arange(i0 + k, i0 + e) / a.rate)
            x[i0 + k:i0 + e] += amp * up[k:e] * np.exp(1j * ph).astype(np.complex64)
        del up, analytic

    if a.carrier_khz is not None:
        f = (a.carrier_khz - a.center_khz) * 1e3
        amp = np.float32(10 ** (a.carrier_dbfs / 20))
        for k in range(0, n, 1 << 22):
            e = min(n, k + (1 << 22))
            x[k:e] += amp * np.exp(2j * np.pi * f * (np.arange(k, e) / a.rate)).astype(np.complex64)

    peak = max(float(np.max(np.abs(x.real))), float(np.max(np.abs(x.imag))))
    if peak >= 1.0:
        raise SystemExit(f"clips: peak {peak:.2f} of full scale")
    out = np.empty(2 * n, dtype="<i2")
    out[0::2] = np.round(x.real * 32767)
    out[1::2] = np.round(x.imag * 32767)
    out.tofile(a.out)
    print(f"{a.out}: {n} samples at {a.rate} S/s, peak {peak:.2f} FS")


if __name__ == "__main__":
    main()
