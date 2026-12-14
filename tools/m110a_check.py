#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Look for MIL-STD-188-110A messages in captured channel audio with m110a_rx.

For each 8 kHz USB audio WAV: turn it into complex I/Q at 96 kS/s with the dial
(suppressed carrier) at +10 kHz, run pennington_m110a_demod's m110a_rx in AUTO
mode over the whole file, and write CAPTURE.m110a.json next to it:
  {"m110a_rx": "...", "preambles": N, "decoded": K,
   "messages": [{start_s, end_s, mode, success, bytes, snr_db, quality_db, eom, text, hex,
                 voice, melpe_audio: [CAPTURE.mN.melpe2400.wav, ...]}]}
Each decoded message is run through the MELPe reference decoder (a private tool on
saga) by its mode, and the audio written beside the capture for listening:
  1200H         MELPe 1200 between the Harris 54-bit header and 108-bit trailer
  600H, 2400V   no decoder; "voice" says so and melpe_audio is empty
  other modes   MELPe 2400, 1200 and 600 over the whole payload
"voice" says in words what was done. One output line per decoded message, starting
with two spaces; Harris modes add [voice].

  m110a_check.py [--rx PATH] [--offset-hz F] CAPTURE.wav ...
--offset-hz F: the station sits F Hz above the dial (ALE's offset_hz); m110a_rx is told so.
m110a_rx default: ~/.local/lib/greybeard-ale/m110a-build/bin/m110a_rx (built from
third_party/m110-modem by scripts/install_dev_modem.sh, on saga).
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile

import numpy as np
from scipy.io import wavfile
from scipy.signal import hilbert, resample_poly

RX = os.path.expanduser("~/.local/lib/greybeard-ale/m110a-build/bin/m110a_rx")
MELPE = os.path.join(os.environ.get("GALE_LIB") or os.path.expanduser("~/.local/lib/greybeard-ale"),
                     "melpe-build", "melpe")
RATE, OFFSET = 96000, 10000.0

MSG = re.compile(r"^msg=\d+ (.*)$")
KV = re.compile(r'(\w+)=("[^"]*"|\S+)')


def to_iq(wav, out):
    sr, x = wavfile.read(wav)
    if sr != 8000:
        raise ValueError(f"{wav}: {sr} Hz, want 8000")
    z = resample_poly(hilbert(x.astype(float) / 32768), RATE // sr, 1)
    z *= np.exp(2j * np.pi * OFFSET * np.arange(len(z)) / RATE)
    np.stack([z.real, z.imag], 1).astype("<f4").tofile(out)


def parse(text):
    msgs, cur = [], None
    for line in text.splitlines():
        m = MSG.match(line.strip())
        if m:
            cur = {k: v.strip('"') for k, v in KV.findall(m.group(1))}
            msgs.append(cur)
        elif cur is not None and line.startswith("  text="):
            cur["text"] = line.split("=", 1)[1].strip().strip('"')
        elif cur is not None and line.startswith("  hex="):
            cur["hex"] = line.split("=", 1)[1].strip()
    keep = ("start_s", "end_s", "mode", "success", "bytes", "snr_db", "quality_db", "eom", "err", "text", "hex")
    out = []
    for m in msgs:
        r = {k: m[k] for k in keep if k in m}
        for k in ("start_s", "end_s", "snr_db", "quality_db"):
            if k in r:
                r[k] = float(r[k])
        for k in ("success", "bytes", "eom"):
            if k in r:
                r[k] = int(r[k])
        out.append(r)
    return out


CHUNK_S, OVERLAP_S = 300, 20  # long recordings (nets) go through in pieces


def run_rx(rx, x, sr, offset_hz=0.0, strict=False):
    """m110a_rx over audio samples x; returns (exit, text). offset_hz: the station's carrier
    offset as ALE measured it (+ = above the dial); m110a_rx looks for the dial there."""
    with tempfile.NamedTemporaryFile(suffix=".cf32") as t:
        z = resample_poly(hilbert(x.astype(float) / 32768), RATE // sr, 1)
        z *= np.exp(2j * np.pi * OFFSET * np.arange(len(z)) / RATE)
        np.stack([z.real, z.imag], 1).astype("<f4").tofile(t.name)
        p = subprocess.run([rx, "--format", "cf32", "--rate", str(RATE), "--offset", f"{OFFSET + offset_hz:.1f}",
                            "--dial", "0", t.name], capture_output=True, text=True, timeout=1800)
    # AUTO returns 1 on a completed scan with no successes, including silent input.
    if strict and not (p.returncode == 1 and re.search(
            r"m110a_rx: \d+ preamble\(s\) found, 0 decoded with success\n?\Z", p.stderr)):
        p.check_returncode()
    return p.returncode, p.stdout + p.stderr


# Harris RT-1694D voice modes (pennington_m110a_demod docs/harris-melpe.md). Every stream
# opens with this 54-bit header and ends in a 108-bit trailer, neither vocoder data; bits
# are read LSB first from the hex= bytes. 1200H carries standard MELPe 1200 between them;
# 600H and 2400V carry Harris formats no decoder here knows.
HARRIS_HEADER = "011111011010100110011010100100000100111110000011110010"
HARRIS_TRAILER_BITS = 108
MELPE1200_BITS, MELPE1200_BYTES = 81, 11  # one 67.5 ms frame; the coder's -b 54 packing
HARRIS_MODES = ("600H", "1200H", "2400V")
NO_DECODER = {"600H": "no decoder for 600H (Harris 600 bps voice; the format is not known)",
              "2400V": "no decoder for 2400V (Harris 2400 bps voice; not standard MELPe 2400)"}
NO_CODER = "not decoded: no MELPe reference coder on this host (bits and mode only)"


def melpe(rate, bits, out_raw, density=None):
    """The reference coder's synthesis over a bit file; True when it wrote audio."""
    with tempfile.TemporaryDirectory() as td:
        with open(f"{td}/in.bit", "wb") as f:
            f.write(bits)
        b =["-b", str(density)] if density else []
        r = subprocess.run([MELPE, *b, "-q", "-r", str(rate), "-m", "S", "-i", f"{td}/in.bit",
                            "-o", out_raw], capture_output=True, timeout=300)
    return r.returncode == 0 and os.path.exists(out_raw) and os.path.getsize(out_raw) > 0


def harris1200_frames(data):
    """1200H payload bytes -> the MELPe 1200 bit file (-b 54 packing), or None when the
    stream does not open with the Harris header."""
    bits = np.unpackbits(np.frombuffer(data, dtype=np.uint8), bitorder="little")
    h = np.frombuffer(HARRIS_HEADER.encode(), dtype=np.uint8) - ord("0")
    if len(bits) <= len(h) + HARRIS_TRAILER_BITS or not np.array_equal(bits[:len(h)], h):
        return None
    v = bits[len(h):len(bits) - HARRIS_TRAILER_BITS]
    k = len(v) // MELPE1200_BITS
    f = v[:k * MELPE1200_BITS].reshape(k, MELPE1200_BITS)
    pad = np.zeros((k, MELPE1200_BYTES * 8 - MELPE1200_BITS), dtype=np.uint8)
    return np.packbits(np.concatenate([f, pad], 1), axis=1, bitorder="little").tobytes()


def voice_audio(m, base):
    """Decode message m's bytes as voice by its mode; write BASE.melpeRATE.wav files.

    Sets m["melpe_audio"] (file names) and m["voice"] (what was done, in words).
    1200H: MELPe 1200 between the Harris header and trailer. 600H, 2400V: no decoder.
    Any other mode (standard 110A): MELPe at 2400, 1200 and 600 bps, for a listen to
    tell voice from other data."""
    data, mode = bytes.fromhex(m["hex"]), m.get("mode", "")
    outs = []
    with tempfile.TemporaryDirectory() as td:
        if mode in NO_DECODER:
            m["voice"] = NO_DECODER[mode]
        elif mode == "1200H":
            frames = harris1200_frames(data)
            if frames is None:
                m["voice"] = "1200H without the Harris header: not decoded"
            elif melpe(1200, frames, f"{td}/out.raw"):
                outs.append((1200, f"{td}/out.raw"))
                m["voice"] = (f"MELPe 1200, {len(frames) // MELPE1200_BYTES} frames after the Harris "
                              "54-bit header, before the 108-bit trailer")
            else:
                m["voice"] = "1200H: the MELPe coder failed"
        else:
            for rate in (2400, 1200, 600):
                if melpe(rate, data, f"{td}/{rate}.raw", None if rate == 600 else 56):
                    outs.append((rate, f"{td}/{rate}.raw"))
            m["voice"] = "MELPe 2400, 1200 and 600 tried (standard 110A: voice not known)"
        names = []
        for rate, raw in outs:
            out = f"{base}.melpe{rate}.wav"
            wavfile.write(out, 8000, np.fromfile(raw, dtype="<i2"))
            names.append(os.path.basename(out))
    m["melpe_audio"] = names
    return m


def check(rx, wav, offset_hz=0.0):
    sr, x = wavfile.read(wav)
    if sr != 8000:
        raise ValueError(f"{wav}: {sr} Hz, want 8000")
    msgs, rc = [], 0
    step = (CHUNK_S - OVERLAP_S) * sr
    for start in range(0, max(1, len(x) - OVERLAP_S * sr), step):
        piece = x[start:start + CHUNK_S * sr]
        if len(piece) < sr:
            break
        code, text = run_rx(rx, piece, sr, offset_hz)
        rc = rc or code
        for m in parse(text):
            for k in ("start_s", "end_s"):
                if k in m:
                    m[k] += start / sr
            # A message inside the overlap is seen twice; keep the first.
            if not any(abs(m.get("start_s", 0) - o.get("start_s", 0)) < 1 for o in msgs):
                msgs.append(m)
    res = {"m110a_rx": rx, "exit": rc, "offset_hz": offset_hz, "preambles": len(msgs),
           "decoded": sum(m.get("success", 0) for m in msgs), "messages": msgs,
           "chunked": len(x) > CHUNK_S * sr}
    # Voice over the data, decoded by the mode m110a_rx reports (voice_audio). The
    # reference coder is a private tool on saga only and is never shipped: elsewhere
    # (munin) the bits and the mode stand, and "voice" says the audio was not made.
    res["melpe"] = os.access(MELPE, os.X_OK)
    for i, m in enumerate(msgs):
        if m.get("success") and m.get("hex"):
            if res["melpe"]:
                voice_audio(m, f"{wav[:-4]}.m{i + 1}")
            else:
                m["voice"] = NO_DECODER.get(m.get("mode", ""), NO_CODER)
                m["melpe_audio"] = []
    with open(wav[:-4] + ".m110a.json", "w") as f:
        json.dump(res, f, indent=1)
    return res


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rx", default=RX)
    ap.add_argument("--offset-hz", type=float, default=0.0,
                    help="station carrier offset, Hz (+ = above the dial), as ALE measured it")
    ap.add_argument("wavs", nargs="+")
    a = ap.parse_args()
    if not os.access(a.rx, os.X_OK):
        sys.exit(f"m110a_rx not found at {a.rx}")
    for w in a.wavs:
        r = check(a.rx, w, a.offset_hz)
        print(f"{os.path.basename(w)[:16]}: {r['preambles']} preamble(s), {r['decoded']} decoded"
              + "".join(f"\n  {m.get('mode')} {m.get('bytes', 0)} bytes: {m.get('text', '')[:60]}"
                        + (f" [{m['voice']}]" if m.get("mode") in HARRIS_MODES and "voice" in m else "")
                        for m in r["messages"] if m.get("success")))


if __name__ == "__main__":
    main()
