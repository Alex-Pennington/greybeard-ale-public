#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""110D WID 0 (75 bit/s Walsh) on ITU Poor at its Table D-LXIV value, -1 dB (greybeard-ale #23).

  python3 -I tests/test_m110d_wid0_poor.py --modem-bin DIR [--seeds N] [--seed-start S] [--bytes B]
                                           [--jobs J] [--work DIR]

DIR or DIR/bin holds m110d_tx, m110d_chan and m110d_rx (tests/rt_stand.py build_modem makes them).
Each seed sends one WID 0 transmission in the condition of MIL-STD-188-110D D.6.1: the Long
interleaver and a 20-super-frame preamble (m110d_tx), B payload bytes drawn from the seed. It goes
through m110d_chan's Poor preset (ITU-R F.1487 Mid-Latitude Disturbed: two independent equal
Rayleigh paths 2 ms apart, 1 Hz fading) at -1 dB average SNR in 3 kHz with that seed, and m110d_rx
decodes it. A seed passes when the decode reports WID 0, the Long interleaver and every payload bit
right: no wrong, missing or extra bit. Exit 0 when every seed passes, 1 when one fails, 2 when the
programs are missing.

Table D-LXIV asks for coded BER <= 1.0E-5 over at least 5 hours. The default run (4 seeds of 576
bytes, 8 Long blocks each, 18,432 bits) is the short gate T1 runs on the receiver gale-rx deploys;
the 5-hour measurement is in third_party/m110-modem/docs/110d-appd.md, "WID 0 on ITU Poor (#23)".
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
import tempfile

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "third_party" / "m110-modem" / "test" / "110d"))
import score  # noqa: E402

PROGRAMS = ("m110d_tx", "m110d_chan", "m110d_rx")
SNR_DB = -1.0  # Table D-LXIV, WID 0, "Poor" channel


def bin_dir(d):
    for c in (Path(d), Path(d) / "bin"):
        if all(os.access(c / n, os.X_OK) for n in PROGRAMS):
            return c
    return None


def one(binp, work, seed, nbytes):
    d = work / f"s{seed}"
    d.mkdir(parents=True, exist_ok=True)
    r = random.Random(seed)
    sent = bytes(r.randrange(256) for _ in range(nbytes))
    payload, clean, faded = d / "payload.raw", d / "clean.wav", d / "faded.wav"
    payload.write_bytes(sent)
    tx = subprocess.run([str(binp / "m110d_tx"), "--wid", "0", "--interleaver", "l", "--superframes", "20",
                         "--lead", "2", "--tail", "2", "--in", str(payload), "-o", str(clean)],
                        capture_output=True, text=True)
    if tx.returncode:
        return seed, False, f"m110d_tx exit {tx.returncode}: {tx.stderr.strip()[-200:]}"
    ch = subprocess.run([str(binp / "m110d_chan"), "--preset", "poor", "--snr", str(SNR_DB), "--seed", str(seed),
                         str(clean), str(faded)], capture_output=True, text=True)
    if ch.returncode:
        return seed, False, f"m110d_chan exit {ch.returncode}: {ch.stderr.strip()[-200:]}"
    clean.unlink(missing_ok=True)
    try:
        kv = score.run_one(str(binp / "m110d_rx"), str(faded), timeout=600)
    except subprocess.TimeoutExpired:
        return seed, False, "m110d_rx timed out"
    got = score.unescape(kv.get("text", "")).encode("latin-1", "replace")
    wrong = sum((a ^ b).bit_count() for a, b in zip(sent, got))
    missing = max(0, len(sent) - len(got)) * 8
    extra = max(0, len(got) - len(sent)) * 8
    mode = kv.get("_rc") == 0 and kv.get("wid") == "0" and kv.get("interleaver") == "long"
    note = (f"rc={kv.get('_rc')} wid={kv.get('wid', '-')} interleaver={kv.get('interleaver', '-')} "
            f"bits={len(sent) * 8} wrong={wrong} missing={missing} extra={extra}")
    ok = mode and not (wrong or missing or extra)
    if ok:
        faded.unlink(missing_ok=True)
        payload.unlink(missing_ok=True)
    return seed, ok, note


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--modem-bin", required=True)
    ap.add_argument("--seeds", type=int, default=4)
    ap.add_argument("--seed-start", type=int, default=1)
    ap.add_argument("--bytes", type=int, default=576, help="payload bytes per seed (72 per Long block)")
    ap.add_argument("--jobs", type=int, default=min(4, os.cpu_count() or 1))
    ap.add_argument("--work", help="scratch directory (default: a new one under $TMPDIR, removed after); "
                                   "a failing seed's files stay in it")
    a = ap.parse_args()
    binp = bin_dir(a.modem_bin)
    if not binp:
        print(f"neither {a.modem_bin} nor {a.modem_bin}/bin holds all of {', '.join(PROGRAMS)}", file=sys.stderr)
        return 2
    made = not a.work
    work = Path(tempfile.mkdtemp(prefix="wid0-poor.") if made else a.work)
    work.mkdir(parents=True, exist_ok=True)
    seeds = range(a.seed_start, a.seed_start + a.seeds)
    try:
        with ThreadPoolExecutor(max_workers=max(1, a.jobs)) as ex:
            results = list(ex.map(lambda s: one(binp, work, s, a.bytes), seeds))
    finally:
        if made:
            shutil.rmtree(work, ignore_errors=True)
    for seed, ok, note in results:
        print(f"{'PASS' if ok else 'FAIL'} seed {seed}: {note}")
    passed = sum(ok for _, ok, _ in results)
    print(f"WID 0 Long, 20 super-frames, ITU Poor at {SNR_DB:g} dB (Table D-LXIV): {passed}/{len(results)} seeds "
          f"with no bit wrong, missing or extra ({len(results) * a.bytes * 8} bits)")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
