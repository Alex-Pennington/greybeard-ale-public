#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic voiced speech for trigger tests: syllables of pitched vowels (glottal
pulse train, 90-200 Hz, through three formants that move between vowels), in white
noise at a given SNR, band-limited to an SSB voice channel. 8 kHz mono WAV.

usage: make_speech_wav.py OUT.wav [--secs 15] [--speech-from 3] [--speech-to 12] [--snr-db 10] [--seed 1]
"""
import argparse
import wave

import numpy as np
from scipy.signal import butter, lfilter

VOWELS = [(730, 1090, 2440), (270, 2290, 3010), (300, 870, 2240), (530, 1840, 2480), (640, 1190, 2390)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--secs", type=float, default=15)
    ap.add_argument("--speech-from", type=float, default=3)
    ap.add_argument("--speech-to", type=float, default=12)
    ap.add_argument("--snr-db", type=float, default=10)
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()
    fs = 8000
    rng = np.random.default_rng(a.seed)
    n = int(a.secs * fs)
    sp = np.zeros(n)
    k = int(a.speech_from * fs)
    while k < a.speech_to * fs:
        ln = int(rng.uniform(0.12, 0.32) * fs)
        f0 = rng.uniform(90, 200) * np.linspace(1.05, 0.95, ln)
        src = (np.diff(np.floor(np.cumsum(f0 / fs)), prepend=0) > 0).astype(float)
        for fc in VOWELS[rng.integers(len(VOWELS))]:
            r = np.exp(-np.pi * 100 / fs)
            th = 2 * np.pi * min(fc, 3400) / fs
            src = lfilter([1 - r], [1, -2 * r * np.cos(th), r * r], src)
        seg = src * np.hanning(ln) * rng.uniform(0.5, 1.0)
        sp[k:k + ln] += seg[: max(0, min(ln, n - k))]
        k += ln + int(rng.uniform(0.04, 0.25) * fs)
    b, aa = butter(4, [300 / 4000, 2800 / 4000], "band")
    sp = lfilter(b, aa, sp)
    on = sp[int(a.speech_from * fs):int(a.speech_to * fs)]
    p = np.mean(on ** 2) if len(on) else 1
    noise = rng.normal(0, np.sqrt(p / 10 ** (a.snr_db / 10)), n)
    y = sp + noise
    y = y / np.max(np.abs(y)) * 0.5
    with wave.open(a.out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(fs)
        w.writeframes((y * 32767).astype("<i2").tobytes())
    print(f"{a.out}: voiced speech {a.speech_from:g}-{a.speech_to:g} s at {a.snr_db:g} dB SNR")


if __name__ == "__main__":
    main()
