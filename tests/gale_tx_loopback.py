#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Loopback proof for tools/gale_tx.py, every mode it offers.

For each mode: a seeded random payload -> gale-tx -> 8 kHz WAV -> tools/m110a_check.py
with each receiver given -> the payload back bit-exact, success=1, eom=1. Each mode is
received clean and again with white noise added at 10 dB SNR in 3 kHz (noise power in
a 3 kHz band = signal power / 10, the signal measured over the burst alone), 18 dB for
4800S, which is uncoded, and -5 dB for 75S and 75L. Also checks
--carrier 1500 for one mode of each backend, and the refusals: 110D, 4800L, an unknown mode,
an empty payload, a payload holding the EOM, and a missing backend, each with the right
exit status and no output file.

4800S is uncoded 8PSK: 10 dB is below what it can carry, so it is tested at 18 dB.
75S and 75L carry far below 10 dB, so they are tested at -5 dB, and their payload starts with
the test prefix "DE AAM402 " (tools/gale_ctl.py TEST_PREFIX).

  gale_tx_loopback.py --rx M110A_RX [--rx M110A_RX ...] [--tx-file PATH] [--harris-tx PATH]
                      [--work DIR] [--jobs N] [--modes 2400S,600H]

One line per check, starting "ok  " or "FAIL", then "PASS" or "FAIL: k of n".
Exit 0 only when every check passed.
"""
import argparse
import concurrent.futures
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
from scipy.io import wavfile

ROOT = Path(__file__).resolve().parent.parent
GALE_TX = ROOT / "tools" / "gale_tx.py"
CHECK = ROOT / "tools" / "m110a_check.py"
# 75S and 75L last: the seeds of the modes before them stay as they were.
MODES = ("150S", "150L", "300S", "300L", "600S", "600L", "1200S", "1200L", "2400S", "2400L", "4800S",
         "600H", "1200H", "75S", "75L")
SNR_DB = 10.0
# 4800S is uncoded 8PSK: BER 5e-7 in theory and 0 measured at 18 dB (modem docs/TX_CHAIN.md, 4800S BER table).
SNR_DB_4800S = 18.0
# 75 bps through m110a_rx, AWGN: 6 of 6 seeds exact at -6 and -5 dB, 75S and 75L; at -7 dB 75S
# gives 5 of 6 (modem d787ae9 docs/m110a-75bps.md, the "route=I/Q -> m110a_rx" table). -5 dB
# keeps a 1 dB margin over the lowest all-exact point.
SNR_DB_75 = -5.0
SNR_DB_BY_MODE = {"4800S": SNR_DB_4800S, "75S": SNR_DB_75, "75L": SNR_DB_75}
TEST_PREFIX = b"DE AAM402 "  # tools/gale_ctl.py TEST_PREFIX: the 75 bps payloads start with it
LEAD_MS = TAIL_MS = 200
PAYLOAD_BYTES = 120


def gale_tx(env, *args):
    return subprocess.run([sys.executable, "-I", str(GALE_TX), *map(str, args)], capture_output=True, text=True,
                          env=env, timeout=600)


def receive(rx, wav, env):
    p = subprocess.run([sys.executable, "-I", str(CHECK), "--rx", str(rx), str(wav)], capture_output=True,
                       text=True, env=env, timeout=1800)
    js = wav.with_suffix(".m110a.json")
    if p.returncode != 0 or not js.exists():
        return None, f"m110a_check exit {p.returncode}"
    return json.loads(js.read_text())["messages"], ""


def verdict(msgs, payload, mode):
    ok = [m for m in msgs or [] if m.get("success") == 1]
    if len(ok) != 1:
        return False, f"{len(ok)} decoded of {len(msgs or [])} preambles"
    m = ok[0]
    good = m.get("mode") == mode and m.get("eom") == 1 and m.get("hex") == payload.hex()
    return good, (f"mode={m.get('mode')} success=1 eom={m.get('eom')} bytes={m.get('bytes')} "
                  f"bit-exact={m.get('hex') == payload.hex()} snr_db={m.get('snr_db')}")


def add_noise(src, dst, seed, snr_db):
    sr, x = wavfile.read(src)
    x = x.astype(float)
    a, b = LEAD_MS * sr // 1000, len(x) - TAIL_MS * sr // 1000
    p = np.mean(x[a:b] ** 2)
    # White noise over 0-4 kHz: a 3 kHz band holds 3/4 of its power.
    sigma = np.sqrt(p / 10 ** (snr_db / 10) * (sr / 2) / 3000)
    y = x + np.random.default_rng(seed).normal(0, sigma, len(x))
    wavfile.write(dst, sr, (y / np.max(np.abs(y)) * 20000).astype("<i2"))


def one_mode(mode, i, a, env):
    work = Path(a.work) / mode
    work.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(1000 + i)
    while True:  # a payload that does not itself hold the EOM pattern (gale-tx refuses those)
        payload = rng.integers(0, 256, PAYLOAD_BYTES, dtype=np.uint8).tobytes()
        if mode in ("75S", "75L"):
            payload = TEST_PREFIX + payload[len(TEST_PREFIX):]
        if b"\xd2\xa6\xa5\x4d" not in payload:
            break
    (work / "p.bin").write_bytes(payload)
    out = work / "burst.wav"
    r = gale_tx(env, "--waveform", "110a", "--mode", mode, "--in", work / "p.bin", "--out", out,
                "--lead-ms", LEAD_MS, "--tail-ms", TAIL_MS)
    lines = []
    if r.returncode != 0:
        return [(False, f"{mode} gale-tx exit {r.returncode}: {r.stderr.strip()}")]
    s = json.loads(r.stdout)
    sr, x = wavfile.read(out)
    fmt = sr == 8000 and x.ndim == 1 and x.dtype == np.int16
    lines.append((fmt and s["bytes"] == PAYLOAD_BYTES and s["mode"] == mode,
                  f"{mode} gale-tx: {sr} Hz {x.dtype} {'mono' if x.ndim == 1 else 'multi'} {s['seconds']} s, "
                  f"peak {20 * np.log10(np.max(np.abs(x)) / 32767):.1f} dBFS"))
    snr_db = SNR_DB_BY_MODE.get(mode, SNR_DB)
    add_noise(out, work / "noisy.wav", 2000 + i, snr_db)
    for k, rx in enumerate(a.rx):
        for name, wav in (("clean", out), (f"{snr_db:g} dB", work / "noisy.wav")):
            tag = work / f"rx{k}_{wav.stem}.wav"
            if tag.exists():
                tag.unlink()
            os.link(wav, tag)  # m110a_check writes its JSON beside the WAV: one name per receiver
            msgs, err = receive(rx, tag, env)
            good, why = verdict(msgs, payload, mode) if err == "" else (False, err)
            lines.append((good, f"{mode} rx{k} {name}: {why}"))
    return lines


def carrier(a, env):
    """--carrier 1500 for one mode of each backend, received with m110a_check --offset-hz -300."""
    work = Path(a.work) / "carrier"
    work.mkdir(parents=True, exist_ok=True)
    payload = bytes(range(1, 101))
    (work / "p.bin").write_bytes(payload)
    lines = []
    for mode in ("2400L", "600H"):
        out = work / f"{mode}.wav"
        r = gale_tx(env, "--waveform", "110a", "--mode", mode, "--carrier", 1500, "--in", work / "p.bin",
                    "--out", out)
        if r.returncode != 0:
            lines.append((False, f"{mode} carrier 1500: gale-tx exit {r.returncode}"))
            continue
        p = subprocess.run([sys.executable, "-I", str(CHECK), "--rx", str(a.rx[0]), "--offset-hz", "-300", str(out)],
                           capture_output=True, text=True, env=env, timeout=1800)
        js = out.with_suffix(".m110a.json")
        msgs = json.loads(js.read_text())["messages"] if p.returncode == 0 and js.exists() else None
        good, why = verdict(msgs, payload, mode)
        lines.append((good, f"{mode} carrier 1500 Hz, rx0 clean: {why}"))
    return lines


def refusals(a, env):
    work = Path(a.work) / "refuse"
    work.mkdir(parents=True, exist_ok=True)
    (work / "p.bin").write_bytes(b"hello")
    (work / "empty.bin").write_bytes(b"")
    (work / "eom.bin").write_bytes(b"ab\xd2\xa6\xa5\x4dcd")
    bad_env = dict(env, GALE_M110A_TX_FILE=str(work / "absent"), GALE_M110A_TX=str(work / "absent"))
    cases = [
        ("110D refused", env, ["--waveform", "110d", "--wid", "7", "--interleaver", "L"], "p.bin", 2),
        ("4800L refused", env, ["--waveform", "110a", "--mode", "4800L"], "p.bin", 2),
        ("unknown mode refused", env, ["--waveform", "110a", "--mode", "9600S"], "p.bin", 2),
        ("empty payload refused", env, ["--waveform", "110a", "--mode", "2400S"], "empty.bin", 2),
        ("EOM inside payload refused", env, ["--waveform", "110a", "--mode", "2400S"], "eom.bin", 2),
        ("missing backend fails", bad_env, ["--waveform", "110a", "--mode", "2400S"], "p.bin", 1),
        ("missing Harris backend fails", bad_env, ["--waveform", "110a", "--mode", "600H"], "p.bin", 1),
    ]
    lines = []
    for name, e, args, src, want in cases:
        out = work / f"{name.split()[0]}.wav"
        r = gale_tx(e, *args, "--in", work / src, "--out", out)
        good = r.returncode == want and not out.exists() and r.stdout == "" and r.stderr.startswith("gale-tx: ")
        lines.append((good, f"{name}: exit {r.returncode}, {r.stderr.strip()[:90]}"))
    return lines


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rx", action="append", required=True, help="m110a_rx to receive with (repeatable)")
    ap.add_argument("--tx-file", help="m110a_tx_file (gale-tx's default when not given)")
    ap.add_argument("--harris-tx", help="the modem repo's m110a_tx (gale-tx's default when not given)")
    ap.add_argument("--work", default=str(ROOT / "local" / "gale_tx_loopback"))
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("--modes", help="comma-separated subset of " + ",".join(MODES))
    a = ap.parse_args()
    for rx in a.rx:
        if not os.access(rx, os.X_OK):
            sys.exit(f"m110a_rx not found at {rx}")
    env = dict(os.environ)
    if a.tx_file:
        env["GALE_M110A_TX_FILE"] = a.tx_file
    if a.harris_tx:
        env["GALE_M110A_TX"] = a.harris_tx
    modes = a.modes.split(",") if a.modes else MODES
    for i, rx in enumerate(a.rx):
        print(f"rx{i} = {rx}")
    results = refusals(a, env) + carrier(a, env)
    with concurrent.futures.ThreadPoolExecutor(a.jobs) as ex:
        for lines in ex.map(lambda im: one_mode(im[1], im[0], a, env), enumerate(modes)):
            results += lines
    for good, line in results:
        print(("ok  " if good else "FAIL") + "  " + line)
    n, k = len(results), sum(g for g, _ in results)
    print("PASS" if k == n else f"FAIL: {k} of {n}")
    return 0 if k == n else 1


if __name__ == "__main__":
    sys.exit(main())
