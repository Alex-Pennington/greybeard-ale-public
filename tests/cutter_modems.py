#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Measure interface 1 (channel audio) with the modems: the same test signals scored as
8 kHz audio straight into the modem, and after a trip through wideband I/Q and the
scanner's channel cutter (integration plan, stage 2).

  T5   the 110D Appendix D interop set: each file resampled to 8 kHz (the modem repo's
       test/110d/score.py --resample 8000), placed as USB in wideband I/Q
       (tests/make_iq.py), cut back out with tests/channel_cut (gale::Channel, as ale-scan
       does), and scored with score.py against README.md like the original set.
  T10  the chain test's three 110A modes carrying MELPe (2400L at 10 dB, 1200L at 6 dB,
       600L at 0 dB SNR in 3 kHz): white noise added to the audio (direct), or added to
       the I/Q at the same SNR in the 3 kHz above the dial (cutter); decoded with
       tools/m110a_check.py and compared bit for bit with the MELPe bits sent.

  cutter_modems.py --cut build/channel_cut --rx110d DIR/m110d_rx --rx110a DIR/m110a_rx
                   --modem-src DIR --set local/testdata/T5 --work DIR [--jobs N]
                   [--only T5,T10] [--offset-hz F] [--rate R]

--offset-hz places the signal F Hz above its dial (a station off frequency) and passes F to
the modem as ALE would measure it (tools/modem_verdict.py's correction), to check that the
correction recovers it. Prints one line per measure, e.g. "T5 cutter: 60/60 files", and a
JSON line of all results last. Exit 0 when every measure ran (whatever it scored), 1
otherwise. Test-only frequencies; nothing from the test sets is printed but counts.
"""
import argparse
import concurrent.futures
import json
import os
import shutil
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np
from scipy.io import wavfile
from scipy.signal import resample_poly

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "tools"))
import modem_verdict  # noqa: E402

LIB = Path(os.environ.get("GALE_LIB") or os.path.expanduser("~/.local/lib/greybeard-ale"))
MELPE, TX = LIB / "melpe-build" / "melpe", LIB / "m110a_tx_file"
CENTER_KHZ, DIAL_KHZ = 5000.0, 5300.0   # test-only frequencies
LEVEL_DBFS = -30.0


def run(cmd, **kw):
    return subprocess.run([str(c) for c in cmd], capture_output=True, text=True, timeout=1800, **kw)


def through_cutter(a, wav8, out_wav, snr_db=None, level=LEVEL_DBFS, offset_hz=0.0, tag="x"):
    """wav8 (8 kHz) -> USB in wideband I/Q at the dial (+offset_hz) -> channel_cut -> out_wav.
    snr_db: SNR in the 3 kHz above the dial, from white I/Q noise; None: noise at -60 dBFS
    and the signal at `level`."""
    with wave.open(str(wav8)) as w:
        secs = w.getnframes() / w.getframerate()
    if snr_db is None:
        noise = -60.0
    else:  # noise at -30 dBFS per complex sample, the signal set from it (no clipping)
        noise = -30.0
        level = noise + snr_db + 10 * np.log10(3000 / a.rate)
    iq = Path(a.work) / f"{tag}.cs16"
    dial = DIAL_KHZ + offset_hz / 1e3
    r = run([sys.executable, "-I", HERE / "make_iq.py", iq, "--rate", a.rate, "--center-khz", CENTER_KHZ,
             "--secs", f"{secs + 2.0:.3f}", "--noise-dbfs", f"{noise:.2f}", f"{wav8}:{dial:.6f}:{level}:0.5"])
    if r.returncode:
        raise RuntimeError(f"make_iq: {r.stderr.strip()[-200:]}")
    try:
        r = run([a.cut, iq, a.rate, CENTER_KHZ * 1e3, DIAL_KHZ * 1e3, out_wav])
        if r.returncode:
            raise RuntimeError(f"channel_cut: {r.stderr.strip()[-200:]}")
    finally:
        iq.unlink(missing_ok=True)


def score_t5(a, setdir, proofs, extra=()):
    run([sys.executable, "-I", Path(a.modem_src) / "test" / "110d" / "score.py", "--rx", a.rx110d, "--set", setdir,
         "--jobs", a.jobs, "--proofs", proofs, *extra])
    p = Path(proofs) / "t5.json"
    if not p.exists():
        raise RuntimeError("score.py wrote no proofs")
    items = json.loads(p.read_text())["items"]
    return sum(i["status"] == "pass" for i in items), len(items), items


def m_t5(a, res):
    work = Path(a.work) / "t5"
    w8, cut = work / "w8", work / "cut"
    for d in (w8, cut):
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir(parents=True)
    ok, n, _ = score_t5(a, a.set, work / "p48")
    res["T5.direct48k"] = (ok, n)
    print(f"T5 direct, 48 kHz files: {ok}/{n}", flush=True)
    ok, n, _ = score_t5(a, a.set, work / "p8", ["--resample", "8000", "--workdir", w8])
    res["T5.direct8k"] = (ok, n)
    print(f"T5 direct, resampled to 8 kHz: {ok}/{n}", flush=True)
    shutil.copy(Path(a.set) / "README.md", cut / "README.md")
    wavs = sorted(w8.glob("*.wav"))

    def one(i_w):
        i, w = i_w
        through_cutter(a, w, cut / w.name, offset_hz=a.offset_hz, tag=f"t5_{i}")
        if a.offset_hz:
            sr, x = wavfile.read(cut / w.name)
            wavfile.write(cut / w.name, sr, modem_verdict.shift_audio(x, -a.offset_hz))

    with concurrent.futures.ThreadPoolExecutor(a.jobs) as ex:
        list(ex.map(one, enumerate(wavs)))
    ok, n, items = score_t5(a, cut, work / "pcut")
    res["T5.cutter"] = (ok, n)
    lost = [i["mode"] for i in items if i["status"] != "pass"]
    print(f"T5 through the channel cutter{f' at {a.offset_hz:+g} Hz, corrected' if a.offset_hz else ''}: "
          f"{ok}/{n}" + (f"; lost: {'; '.join(lost)}" if lost else ""), flush=True)


T10_MODES = (("2400L", 2400, 10.0), ("1200L", 1200, 6.0), ("600L", 600, 0.0))


def chain_signal(work, mode, rate):
    """The chain test's signal: MELPe bits of a synthetic vowel, 110A-modulated at 8 kHz."""
    sys.path.insert(0, str(HERE))
    import chain_test
    b = ["-b", "56"] if rate != 600 else []
    chain_test.speech().tofile(work / "in.raw")
    r = run([MELPE, *b, "-q", "-r", rate, "-m", "A", "-i", work / "in.raw", "-o", work / f"{mode}.bit"])
    if r.returncode:
        raise RuntimeError("melpe encode failed")
    r = run([TX, mode, work / f"{mode}.bit", work / f"{mode}.pcm"])
    if r.returncode:
        raise RuntimeError("m110a_tx_file failed")
    audio = resample_poly(np.fromfile(work / f"{mode}.pcm", dtype="<i2").astype(float), 1, 6)
    lead = np.zeros(8000 * 2)
    return (work / f"{mode}.bit").read_bytes(), np.concatenate([lead, audio, lead])


def decode_110a(a, wav, offset_hz=0.0):
    v = modem_verdict.run_m110a(a.rx110a, str(wav), offset_hz)
    return [m for m in v.get("messages", []) if m.get("success")]


def m_t10(a, res):
    work = Path(a.work) / "t10"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    for k in ("T10.direct", "T10.cutter"):
        res[k] = (0, len(T10_MODES))
    rng = np.random.default_rng(2)
    for mode, rate, snr in T10_MODES:
        bits, sig = chain_signal(work, mode, rate)
        p = np.mean(sig[sig != 0] ** 2)
        noise = rng.normal(0, np.sqrt(p / 10 ** (snr / 10) * 4 / 3), len(sig))  # 3 kHz of 4 kHz
        y = sig + noise
        y = y / np.max(np.abs(y)) * 20000
        direct = work / f"{mode}_direct.wav"
        wavfile.write(direct, 8000, y.astype("<i2"))
        clean = work / f"{mode}_clean.wav"
        wavfile.write(clean, 8000, (sig / np.max(np.abs(sig)) * 20000).astype("<i2"))
        cut = work / f"{mode}_cut.wav"
        through_cutter(a, clean, cut, snr_db=snr, offset_hz=a.offset_hz, tag=f"t10_{mode}")
        line = []
        for key, wav, off in (("T10.direct", direct, 0.0), ("T10.cutter", cut, a.offset_hz)):
            got = decode_110a(a, wav, off)
            same = bool(got) and bytes.fromhex(got[0].get("hex", ""))[:len(bits)] == bits
            v, n = res[key]
            res[key] = (v + same, n)
            line.append(f"{key.split('.')[1]} {'bit-exact' if same else ('decoded, bits differ' if got else 'not decoded')}")
        print(f"T10 {mode} at {snr:g} dB: " + ", ".join(line), flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cut", default=str(ROOT / "build" / "channel_cut"))
    ap.add_argument("--rx110d", required=True)
    ap.add_argument("--rx110a", required=True)
    ap.add_argument("--modem-src", required=True)
    ap.add_argument("--set", help="the T5 set (README.md and the 60 WAVs)")
    ap.add_argument("--work", required=True)
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("--only", default="T5,T10")
    ap.add_argument("--offset-hz", type=float, default=0.0)
    ap.add_argument("--rate", type=int, default=2000000)
    a = ap.parse_args()
    Path(a.work).mkdir(parents=True, exist_ok=True)
    res, failed = {}, []
    for name, f in (("T5", m_t5), ("T10", m_t10)):
        if name not in a.only.split(","):
            continue
        try:
            f(a, res)
        except (RuntimeError, OSError, subprocess.TimeoutExpired, ValueError, KeyError) as e:
            print(f"{name}: NOT MEASURED: {type(e).__name__}: {e}"[:200], flush=True)
            failed.append(name)
    print(json.dumps({k: list(v) for k, v in res.items()}))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
