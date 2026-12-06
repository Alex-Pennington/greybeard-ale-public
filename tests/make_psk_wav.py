#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Make a 110A-like test WAV: random 8-PSK at 2400 baud on an 1800 Hz carrier,
root-raised-cosine shaped, in white noise, 8 kHz mono. Not a real 110A frame
(no preamble or interleaving): a stand-in with the same spectrum, for testing
data-transmission capture.

usage: make_psk_wav.py OUT.wav [--secs 12] [--lead 3] [--snr-db 15] [--seed 1]
"""
import argparse
import wave

import numpy as np


def rrc(beta, sps, span):
    t = np.arange(-span * sps, span * sps + 1) / sps
    h = np.zeros_like(t)
    for i, x in enumerate(t):
        if abs(x) < 1e-9:
            h[i] = 1 - beta + 4 * beta / np.pi
        elif abs(abs(x) - 1 / (4 * beta)) < 1e-9:
            h[i] = beta / np.sqrt(2) * ((1 + 2 / np.pi) * np.sin(np.pi / (4 * beta)) + (1 - 2 / np.pi) * np.cos(np.pi / (4 * beta)))
        else:
            h[i] = (np.sin(np.pi * x * (1 - beta)) + 4 * beta * x * np.cos(np.pi * x * (1 + beta))) / (np.pi * x * (1 - (4 * beta * x) ** 2))
    return h / np.sqrt(np.sum(h ** 2))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--secs", type=float, default=12)
    ap.add_argument("--lead", type=float, default=3, help="noise-only seconds before and after")
    ap.add_argument("--snr-db", type=float, default=15)
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()
    rng = np.random.default_rng(a.seed)
    fs, baud, fc = 48000, 2400, 1800  # build at 48 kHz (20 samples/symbol), then decimate to 8 kHz
    sps = fs // baud
    nsym = int(a.secs * baud)
    sym = np.exp(2j * np.pi * rng.integers(0, 8, nsym) / 8)
    up = np.zeros(nsym * sps, complex)
    up[::sps] = sym
    bb = np.convolve(up, rrc(0.35, sps, 6), mode="same")
    t = np.arange(len(bb)) / fs
    s = np.real(bb * np.exp(2j * np.pi * fc * t))[::6]
    s /= np.sqrt(np.mean(s ** 2))
    lead = int(a.lead * 8000)
    x = np.concatenate([np.zeros(lead), s, np.zeros(lead)])
    noise = rng.normal(0, 10 ** (-a.snr_db / 20), len(x))  # white over 0-4 kHz
    y = x + noise
    y = y / np.max(np.abs(y)) * 0.5
    with wave.open(a.out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes((y * 32767).astype("<i2").tobytes())
    print(f"{a.out}: {len(y) / 8000:.1f} s, 8-PSK {a.secs:g} s from {a.lead:g} s, SNR {a.snr_db:g} dB")


if __name__ == "__main__":
    main()
