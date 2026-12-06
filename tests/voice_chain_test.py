#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""M7 Codec2 exit test, as a replay of the whole chain on one host (no radio, no unit).

  speech WAV -> tools/gale_voice.py encode (Codec2 1200, .c2 header) -> sent bits
  -> gale-voice send -> tools/gale_tx.py -> 110A burst WAV (the outbox file)
  -> that WAV as a capture -> tools/modem_verdict.py (m110a_check, m110a_rx) -> received bits
  -> gale-voice decode -> received speech

Checks, for every 110A mode gale-voice offers (1200S, 1200L, 2400S), clean and with white
noise at --snr-db in 3 kHz (as tests/gale_tx_loopback.py adds it):
  - the verdict: one burst, success=1, eom=1, the mode sent;
  - the received bits against the sent bits: bit errors counted, 0 to pass;
  - the received speech against a direct decode of the sent bits (no modem): the samples
    identical, 0 to pass.
Once, before the modes: gale-voice's own decode against c2dec run by hand on the same bits
(the wrapper changes no sample), and the sent bits against c2enc run by hand.

The speech is synthetic: tests/make_speech_wav.py (this repository, GPL-3.0-or-later),
voiced syllables from a glottal pulse train through three formants, at 40 dB SNR. No
recording of a person is used, so the sample has no licence beyond this repository's.

  voice_chain_test.py --rx M110A_RX [--tx-file M110A_TX_FILE] [--work DIR]
                      [--modes 1200S,1200L,2400S] [--secs 20] [--snr-db 10]

Codec2 comes from tools/gale_voice.py's lookup (GALE_CODEC2_ROOT, GALE_C2ENC/GALE_C2DEC,
or PATH). One line per check, "ok  " or "FAIL", then "PASS" or "FAIL: k of n". Exit 0
only when every check passed; 3 when Codec2 or a modem program is missing.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import wave
from pathlib import Path

import numpy as np
from scipy.io import wavfile

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import gale_voice  # noqa: E402

PY = [sys.executable, "-I"]
VOICE = ROOT / "tools" / "gale_voice.py"
VERDICT = ROOT / "tools" / "modem_verdict.py"
SPEECH = ROOT / "tests" / "make_speech_wav.py"
FAKE_KHZ = 1234.5  # a made-up channel, as tests/test_gale_term.py uses
LEAD_MS = TAIL_MS = 200


def run(cmd, env=None, timeout=1800):
    return subprocess.run([str(c) for c in cmd], capture_output=True, text=True, env=env, timeout=timeout)


def samples(path):
    with wave.open(str(path), "rb") as w:
        return np.frombuffer(w.readframes(w.getnframes()), dtype="<i2")


def bit_errors(a, b):
    """Bits that differ between a and b, counting every bit of a length difference."""
    n = min(len(a), len(b))
    x = np.frombuffer(a[:n], dtype=np.uint8) ^ np.frombuffer(b[:n], dtype=np.uint8)
    return int(np.unpackbits(x).sum()) + 8 * abs(len(a) - len(b))


def add_noise(src, dst, seed, snr_db):
    """White noise at snr_db in 3 kHz over the burst (gale_tx_loopback.py's rule)."""
    sr, x = wavfile.read(src)
    x = x.astype(float)
    a, b = LEAD_MS * sr // 1000, len(x) - TAIL_MS * sr // 1000
    p = np.mean(x[a:b] ** 2)
    sigma = np.sqrt(p / 10 ** (snr_db / 10) * (sr / 2) / 3000)
    y = x + np.random.default_rng(seed).normal(0, sigma, len(x))
    wavfile.write(dst, sr, (y / np.max(np.abs(y)) * 20000).astype("<i2"))


def as_capture(wav, cap_dir, t0):
    """Copy a burst WAV into cap_dir as an ale-engine capture with its sidecar."""
    name = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(t0)) + "_1234.5kHz"
    dst = cap_dir / (name + ".wav")
    shutil.copy(wav, dst)
    sr, x = wavfile.read(dst)
    (cap_dir / (name + ".json")).write_text(json.dumps(
        {"utc_start_unix": t0, "seconds": round(len(x) / sr, 2), "trigger": "after-link", "rate": sr,
         "khz": FAKE_KHZ}))
    return dst


def receive(cap, rx, env):
    """modem_verdict.py over one capture: (verdicts, payload bytes or None, why)."""
    r = run(PY + [VERDICT, "--m110a", rx, "--m110d", cap.parent / "no-m110d", "--offset-hz", "0", cap], env=env)
    js = cap.with_suffix(".modems.json")
    if r.returncode != 0 or not js.exists():
        return [], None, f"modem_verdict exit {r.returncode}: {(r.stderr or r.stdout).strip()[-120:]}"
    vs = [v for v in json.loads(js.read_text())["verdicts"] if v.get("waveform") == "110A"]
    ok = [v for v in vs if v.get("success") == 1 and v.get("payload_file")]
    if len(ok) != 1:
        return vs, None, f"{len(ok)} decoded of {len(vs)} bursts"
    return vs, (cap.parent / ok[0]["payload_file"]).read_bytes(), ""


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rx", required=True, help="m110a_rx")
    ap.add_argument("--tx-file", help="m110a_tx_file (gale-tx's default when not given)")
    ap.add_argument("--work", default=str(ROOT / "local" / "voice_chain"))
    ap.add_argument("--codec2-mode", default=gale_voice.CODEC2_MODE)
    ap.add_argument("--modes", default=",".join(gale_voice.MODES))
    ap.add_argument("--secs", type=float, default=20.0, help="speech length, s")
    ap.add_argument("--snr-db", type=float, default=10.0, help="noise case, dB in 3 kHz")
    a = ap.parse_args()
    if not gale_voice.found():
        print("Codec2 not found: c2enc and c2dec (apt install codec2, or GALE_CODEC2_ROOT)", file=sys.stderr)
        return 3
    if not os.access(a.rx, os.X_OK):
        print(f"m110a_rx not found at {a.rx}", file=sys.stderr)
        return 3
    env = dict(os.environ)
    if a.tx_file:
        env["GALE_M110A_TX_FILE"] = a.tx_file
    work = Path(a.work) / time.strftime("%Y%m%dT%H%M%SZ")
    work.mkdir(parents=True, exist_ok=False)
    results = []

    def check(good, line):
        results.append((bool(good), line))

    # The speech sample and the sent bits.
    sp = work / "speech.wav"
    r = run(PY + [SPEECH, sp, "--secs", a.secs, "--speech-from", 0.3, "--speech-to", a.secs - 0.3,
                  "--snr-db", 40, "--seed", 7], env=env)
    if r.returncode != 0:
        print(f"make_speech_wav failed: {r.stderr.strip()}", file=sys.stderr)
        return 1
    sent = work / "sent.c2"
    profile = [] if a.codec2_mode == gale_voice.CODEC2_MODE else ["--codec2-mode", a.codec2_mode]
    r = run(PY + [VOICE, "encode", sp, sent, *profile], env=env)
    if r.returncode != 0:
        print(f"gale-voice encode exit {r.returncode}: {r.stderr.strip()}", file=sys.stderr)
        return 1
    inf = json.loads(r.stdout)
    sent_bits = sent.read_bytes()
    check(inf["codec2"] == a.codec2_mode, f"encoded requested Codec2 mode {a.codec2_mode}")
    print(f"speech: tests/make_speech_wav.py --secs {a.secs:g} --seed 7, synthetic (GPL-3.0-or-later)")
    print(f"sent: Codec2 {inf['codec2']} {inf['frames']} frames, {inf['seconds']} s, {len(sent_bits)} bytes "
          f"({8 * (len(sent_bits) - gale_voice.HEADER_BYTES) / inf['seconds']:.0f} bps of frames)")
    direct = work / "direct.wav"
    r = run(PY + [VOICE, "decode", sent, direct], env=env)
    check(r.returncode == 0, f"direct decode of the sent bits: exit {r.returncode}")
    # Cross-checks against the coders run by hand: the wrapper changes no bit and no sample.
    c2enc, cenv = gale_voice.coder("c2enc")
    c2dec, _ = gale_voice.coder("c2dec")
    pcm = work / "speech.raw"
    pcm.write_bytes(samples(sp).tobytes())
    run([c2enc, a.codec2_mode, pcm, work / "hand.c2"], env=cenv)
    check((work / "hand.c2").exists() and (work / "hand.c2").read_bytes() == sent_bits,
          "sent bits equal c2enc run by hand")
    run([c2dec, a.codec2_mode, work / "hand.c2", work / "hand.raw"], env=cenv)
    hand = np.fromfile(work / "hand.raw", dtype="<i2") if (work / "hand.raw").exists() else np.zeros(0, "<i2")
    ref = samples(direct) if direct.exists() else np.zeros(0, "<i2")
    check(len(ref) > 0 and np.array_equal(ref, hand),
          f"direct decode equals c2dec run by hand: {len(ref)} samples")

    caps = work / "captures"
    caps.mkdir()
    t0 = int(time.time()) - 3600
    for i, mode in enumerate(a.modes.split(",")):
        base = work / f"out-{mode}"
        r = run(PY + [VOICE, "send", "--in", sp, "--mode", mode, "--payload", f"{base}.bin", "--out", f"{base}.wav",
                      "--gale-tx", ROOT / "tools" / "gale_tx.py", *profile], env=env)
        if r.returncode != 0:
            check(False, f"{mode} gale-voice send exit {r.returncode}: {r.stderr.strip()[-120:]}")
            continue
        s = json.loads(r.stdout.strip().splitlines()[-1])
        check(Path(f"{base}.bin").read_bytes() == sent_bits and s["mode"] == mode,
              f"{mode} outbox: payload is the sent bits, WAV {s['seconds']} s")
        add_noise(f"{base}.wav", f"{base}.noisy.wav", 100 + i, a.snr_db)
        for k, (label, wav) in enumerate((("clean", f"{base}.wav"), (f"{a.snr_db:g} dB", f"{base}.noisy.wav"))):
            cap = as_capture(wav, caps, t0 + 120 * (2 * i + k))
            vs, got, why = receive(cap, a.rx, env)
            if got is None:
                check(False, f"{mode} {label}: {why}")
                continue
            v = [v for v in vs if v.get("success") == 1][0]
            check(v.get("eom") == 1 and v.get("mode") == mode,
                  f"{mode} {label}: verdict success=1 eom={v.get('eom')} mode={v.get('mode')} "
                  f"quality {v.get('quality_db')} dB")
            be = bit_errors(sent_bits, got)
            check(be == 0, f"{mode} {label}: bit errors {be} of {8 * len(sent_bits)} "
                           f"(received {len(got)} bytes, sent {len(sent_bits)})")
            out = cap.with_suffix(".voice.wav")
            r = run(PY + [VOICE, "decode", cap.parent / v["payload_file"], out], env=env)
            rx = samples(out) if r.returncode == 0 else np.zeros(0, "<i2")
            same = len(rx) == len(ref) and np.array_equal(rx, ref)
            diff = int(np.max(np.abs(rx.astype(int) - ref.astype(int)))) if len(rx) == len(ref) and len(rx) else None
            check(same, f"{mode} {label}: received speech vs direct decode: {len(rx)} vs {len(ref)} samples, "
                        f"identical={same}, max |diff| {diff}")
    for good, line in results:
        print(("ok  " if good else "FAIL") + "  " + line)
    n, k = len(results), sum(g for g, _ in results)
    print(f"work: {work}")
    print("PASS" if k == n else f"FAIL: {k} of {n}")
    return 0 if k == n else 1


if __name__ == "__main__":
    sys.exit(main())
