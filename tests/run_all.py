#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Score every test set and compare with tests/baseline.json. Called by tests/run_all.sh,
which builds everything first; see there for the environment it sets.

  run_all.py --build DIR --modem-src DIR --modem-bin DIR --data DIR --work DIR
             [--baseline tests/baseline.json] [--jobs N] [--only KEY,...] [--record]

One row per measure. A row is worse when its value moves the wrong way from the baseline
(fewer found, more false), when its "of" changes (the set itself changed), or when it
could not be measured at all (missing data, a crash). A row that needs the private MELPe
reference coder is SKIP on a host without it (it stays on saga): neither passed nor worse,
and counted in the summary. Exit 0 when no row is worse, 1
otherwise. --record writes the baseline from this run instead of comparing.

No file names from the test sets are printed: T8 and T9 names carry recording details.
"""
import argparse
import concurrent.futures
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PY = [sys.executable, "-I"]
LIB = Path(os.environ.get("GALE_LIB") or os.path.expanduser("~/.local/lib/greybeard-ale"))
MELPE = LIB / "melpe-build" / "melpe"
SKIP_CODER = "SKIP (needs the private MELPe coder; saga only)"
SKIP_DATA = "SKIP (test set not fetched: needs uror)"
SKIP_SOURCES = "SKIP (sources/ not present: the wave-owl vectors are under it)"
# Soft decisions as measured for the scanner: ale-rx --soft with the max-fec chosen by the
# tests/snr_sweep.py sweep (12: 0 false words at every SNR and in 30 min of noise, the most
# words at -7 to -9 dB; 24 gave the same counts).
SOFT_ARGS = ["--soft", "--max-fec", "12"]


class Missing(Exception):
    pass


class Skip(Exception):
    """A row that cannot run on this host: neither passed nor worse. verdict is shown in its place."""
    verdict = SKIP_CODER


class SkipNoData(Skip):
    """A row whose test set is kept outside the repo and is not here: SKIP, not NOT MEASURED."""
    verdict = SKIP_DATA


class SkipNoSources(Skip):
    """A row that reads the wave-owl vectors under sources/, in a tree without sources/ (the public repo)."""
    verdict = SKIP_SOURCES


def needs_sources(f):
    """A measure that reads the wave-owl vectors: SKIP where sources/ is not present at all."""
    def g(c):
        if not (ROOT / "sources").exists():
            raise SkipNoSources("sources/ not present")
        return f(c)
    return g


def needs_coder(f):
    """A measure that needs the private MELPe reference coder: SKIP where it is not installed."""
    def g(c):
        if not os.access(MELPE, os.X_OK):
            raise Skip(f"no {MELPE}")
        return f(c)
    return g


def run(cmd, timeout=1800, **kw):
    cmd = [str(Path(c).resolve()) if isinstance(c, Path) else str(c) for c in cmd]  # absolute: cwd may change
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, **kw)


def grab(pattern, text, what):
    m = re.search(pattern, text, re.M)
    if not m:
        raise Missing(f"{what}: no result line")
    return m


def unittest_counts(r, what):
    """Passed and total from a unittest run (skipped tests do not count as passed)."""
    txt = r.stdout + r.stderr
    n = int(grab(r"^Ran (\d+) tests?", txt, what).group(1))
    bad = sum(int(x) for x in re.findall(r"(?:failures|errors|skipped|unexpected successes)=(\d+)", txt))
    return n - bad, n


class Ctx:
    def __init__(self, a):
        self.a = a
        self.build = Path(a.build)
        self.vectors = ROOT / "sources" / "external" / "wave-owl__ale-core" / "vectors"
        self.data = Path(a.data)
        self.work = Path(a.work)
        self.mbin = Path(a.modem_bin)
        self.msrc = Path(a.modem_src)

    def need(self, *paths):
        for p in paths:
            if not Path(p).exists():
                raise Missing(f"not found: {p}")


# --- the measures -------------------------------------------------------------------
# Each returns {key: (value, of)}. Keys are stable: the baseline is keyed by them.

def soft_rx(c):
    """An ale-rx with SOFT_ARGS, for scorers that take a program path. Written aside and moved
    into place: several soft measures run at once, and one may be running it while another writes."""
    w = c.work / "ale-rx-soft"
    tmp = w.with_name(f"{w.name}.{threading.get_ident()}")
    tmp.write_text(f'#!/bin/sh\nexec "{c.build.resolve() / "ale-rx"}" {" ".join(SOFT_ARGS)} "$@"\n')
    tmp.chmod(0o755)
    os.replace(tmp, w)
    return w


def m_t1_with(key, soft):
    @needs_sources
    def f(c):
        rx = soft_rx(c) if soft else c.build / "ale-rx"
        r = run(PY + [HERE / "score_vectors.py", rx, c.vectors])
        m = grab(r"ale-rx: (\d+)/(\d+) words found .*?, (\d+) false", r.stdout, "score_vectors")
        return {f"{key}.found": (int(m[1]), int(m[2])), f"{key}.false": (int(m[3]), int(m[2]))}
    return f


m_t1 = m_t1_with("T1", False)


@needs_sources
def m_t2(c):
    d = c.work / "join"
    r = run(PY + [HERE / "make_join_vectors.py", c.vectors, d])
    if r.returncode:
        raise Missing("make_join_vectors failed")
    r = run(PY + [HERE / "score_join.py", c.build / "ale-rx", d])
    m = grab(r"TOTAL found (\d+)/(\d+), false (\d+)", r.stdout, "score_join")
    return {"T2.found": (int(m[1]), int(m[2])), "T2.false": (int(m[3]), int(m[2]))}


def m_t3_point(snr, key="T3", soft=False):
    """T3 at one SNR: tests/snr_sweep.py's 3 seeds x 40 transmissions (480 words). soft: through
    ale-rx with SOFT_ARGS, rows under key (T3soft)."""
    def f(c):
        rx = soft_rx(c) if soft else c.build / "ale-rx"
        r = run(PY + [HERE / "snr_sweep.py", rx, c.build / "make_ale_wav", c.work / f"snr{'soft' if soft else ''}{snr}",
                      f"--snrs={snr}", "--noise-mins", "0"])
        m = grab(rf"^\s*{snr}\s+(\d+)\s+(\d+)\s+[\d.]+\s+(\d+)\s*$", r.stdout, f"snr_sweep {snr} dB")
        return {f"{key}.{snr}dB.found": (int(m[2]), int(m[1])), f"{key}.{snr}dB.false": (int(m[3]), int(m[1]))}
    return f


def m_t3_noise_with(key, extra):
    """T3 noise: the same 30 min file tests/snr_sweep.py --noise-mins 30 makes and scores
    (signal at -60 dB, seed 99); every word found in it is false. Run on its own so it
    shares the job slots with the SNR points. extra: ale-rx options (SOFT_ARGS)."""
    return lambda c: m_t3_noise(c, key, extra)


def m_t3_noise(c, key="T3.noise30min.false", extra=()):
    mins = 30
    d = c.work / ("noise_soft" if extra else "noise")
    d.mkdir(parents=True, exist_ok=True)
    wav = d / f"noise_{mins}m.wav"
    r = run([c.build / "make_ale_wav", wav, "-60", str(max(1, int(mins * 60 / 4.2))), "99"])
    if r.returncode:
        raise Missing("make_ale_wav failed")
    r = run([c.build / "ale-rx", *extra, wav])
    if r.returncode:
        raise Missing(f"ale-rx exit {r.returncode}")
    return {key: (sum(1 for l in r.stdout.splitlines() if l.strip()), 0)}


def m_gap(name):
    """tests/first_word_after_gap.py on one vector: of 64 delays, how many lose a word."""
    @needs_sources
    def f(c):
        r = run(PY + [HERE / "first_word_after_gap.py", c.build / "ale-rx", c.vectors, name])
        m = grab(rf"^{name}: \d+ words; delays that lose words: (\d+) of (\d+)", r.stdout, "first_word_after_gap")
        return {f"gap.{name}.delays_losing_words": (int(m[1]), int(m[2]))}
    return f


@needs_sources
def m_replay(c):
    r = run(PY + [HERE / "replay_lost_word.py", c.build / "ale-scan", c.vectors])
    rows = re.findall(r"file \d+ s: (\d+) of 22 words", r.stdout)
    if not rows:
        raise Missing("replay_lost_word: no result lines")
    return {"replay.cases_all_words": (sum(int(x) == 22 for x in rows), len(rows))}


def m_bin(name):
    def f(c):
        b = c.build / name
        c.need(b)
        r = run([b])
        return {f"{name}.pass": (int(r.returncode == 0 and "all passed" in r.stdout), 1)}
    return f


def m_unittest(key, script, *args):
    def f(c):
        r = run(PY + [HERE / script, *args])
        return {key: unittest_counts(r, script)}
    return f


@needs_coder
def m_chain(c):
    ok = 0
    for mode, rate, snr in (("2400L", 2400, 10), ("1200L", 1200, 6), ("600L", 600, 0)):
        r = run(PY + [HERE / "chain_test.py", "--mode", mode, "--rate", str(rate), "--snr-db", str(snr)])
        ok += r.returncode == 0 and "MELPe bits identical" in r.stdout
    return {"T10.modes_bit_exact": (ok, 3)}


def m_gale_tx(c):
    """tests/gale_tx_loopback.py: tools/gale_tx.py for every mode, clean and at 10 dB, back
    through m110a_check and m110a_rx bit-exact with EOM; refusals; --carrier. Checks passed
    of checks run (4800S, uncoded, at 18 dB instead of 10; 75S and 75L at -5 dB)."""
    c.need(c.mbin / "m110a_rx", c.mbin / "m110a_tx", LIB / "m110a_tx_file")
    r = run(PY + [HERE / "gale_tx_loopback.py", "--rx", c.mbin / "m110a_rx", "--harris-tx", c.mbin / "m110a_tx",
                  "--tx-file", LIB / "m110a_tx_file", "--work", c.work / "gale_tx", "--jobs", "1"])
    lines = r.stdout.splitlines()
    ok = sum(l.startswith("ok  ") for l in lines)
    n = ok + sum(l.startswith("FAIL  ") for l in lines)
    if not n:
        raise Missing(f"gale_tx_loopback: no checks ran (exit {r.returncode}: {r.stderr.strip()[-120:]})")
    return {"gale_tx.checks_ok": (ok, n)}


def m_engine_stop(c):
    r = run(PY + [HERE / "engine_stop_test.py", c.build / "ale-engine"])
    return {"engine_stop.pass": (int(r.returncode == 0 and "PASS" in r.stdout), 1)}


def m_scan_retune(c):
    r = run(PY + [HERE / "scan_retune_test.py", c.build / "ale-scan"], timeout=120)
    return {"scan_retune.pass": (int(r.returncode == 0 and "PASS" in r.stdout), 1)}


@needs_sources
def m_engine_reconnect(c):
    r = run(PY + [HERE / "engine_reconnect_test.py", c.build], timeout=900)
    return {"engine_reconnect.pass": (int(r.returncode == 0 and "PASS" in r.stdout), 1)}


def m_wwv_block(c):
    r = run(PY + [HERE / "wwv_block_test.py", c.build], timeout=600)
    return {"wwv_block.pass": (int(r.returncode == 0 and "PASS" in r.stdout), 1)}


@needs_sources
def m_engine_tail(c):
    r = run(PY + [HERE / "engine_tail_test.py", c.build, c.vectors], timeout=600)
    return {"engine_tail.pass": (int(r.returncode == 0 and "PASS" in r.stdout), 1)}


def m_engine_hook(c):
    r = run(PY + [HERE / "engine_hook_test.py", c.build / "ale-engine"])
    return {"engine_hook.pass": (int(r.returncode == 0 and "PASS" in r.stdout), 1)}


def proofs_counts(p, what, r):
    """The items of a scorer's proofs file. When there is none, say why: the scorer's exit
    status and the last line it wrote to stderr (its full output is kept beside it)."""
    (p.parent / "scorer.log").write_text(f"exit {r.returncode}\n--- stdout\n{r.stdout}\n--- stderr\n{r.stderr}")
    if not p.exists():
        tail = [l for l in r.stderr.splitlines() if l.strip()][-1:] or ["(no stderr)"]
        raise Missing(f"{what}: no proofs file written (exit {r.returncode}: {tail[0][:120]})")
    items = json.loads(p.read_text())["items"]
    return items


def m_t5(c):
    c.need(c.mbin / "m110d_rx", c.data / "T5" / "README.md")
    out = c.work / "t5"
    out.mkdir(parents=True, exist_ok=True)
    r = run(PY + [c.msrc / "test" / "110d" / "score.py", "--rx", c.mbin / "m110d_rx", "--set", c.data / "T5",
              "--jobs", str(c.a.jobs), "--proofs", out])
    items = proofs_counts(out / "t5.json", "110d score.py", r)
    return {"T5.pass": (sum(i["status"] == "pass" for i in items), len(items))}


@needs_coder
def m_t7(c):
    melpe = MELPE
    c.need(c.mbin / "m110a_rx", c.mbin / "harris_score", melpe, c.data / "T7")
    out = c.work / "t7"
    out.mkdir(parents=True, exist_ok=True)
    # Run from out with relative output paths: the MELPe reference coder aborts ("buffer
    # overflow detected") on a file name over about 100 characters, and the scorer hands it
    # names under its work folder. Relative names stay short wherever the repo lives.
    r = run(PY[:1] + ["-I", "-B", c.msrc / "test" / "harris" / "score.py", "--melpe", melpe, "--rx", c.mbin / "m110a_rx",
                  "--score", c.mbin / "harris_score", "--set", c.data / "T7", "--payload", "payload",
                  "--audio", "audio", "--work", "w", "--jobs", str(c.a.jobs), "--proofs", "."], cwd=out)
    items = proofs_counts(out / "t7.json", "harris score.py", r)
    return {"T7.speech": (sum(i["status"] == "pass" for i in items), len(items)),
            "T7.bits": (sum(i["status"] in ("pass", "partial") for i in items), len(items))}


@needs_coder
@needs_sources
def m_e2e(c):
    """tests/e2e_replay_test.py: ALE call, 110A carrying MELPe and 110D on one channel,
    through ale-scan --replay, the engine and its capture hook. Checks passed of checks run."""
    melpe = LIB / "melpe-build" / "melpe"
    c.need(c.mbin / "m110a_rx", c.mbin / "m110d_rx", melpe, LIB / "m110a_tx_file", c.data / "T5" / "README.md")
    r = run(PY + [HERE / "e2e_replay_test.py", "--build", c.build, "--rx110a", c.mbin / "m110a_rx",
                  "--rx110d", c.mbin / "m110d_rx", "--modem-src", c.msrc, "--t5", c.data / "T5"])
    lines = r.stdout.splitlines()
    ok = sum(l.startswith("ok  ") for l in lines)
    n = ok + sum(l.startswith("FAIL") for l in lines)
    if not n:
        raise Missing("e2e_replay_test: no checks ran")
    return {"e2e_replay.checks_ok": (ok, n)}


@needs_coder
def m_cutter(c):
    """tests/cutter_modems.py: T5 and T10 through wideband I/Q and the channel cutter."""
    c.need(c.build / "channel_cut", c.mbin / "m110a_rx", c.mbin / "m110d_rx", c.data / "T5" / "README.md")
    r = run(PY + [HERE / "cutter_modems.py", "--cut", c.build / "channel_cut", "--rx110d", c.mbin / "m110d_rx",
                  "--rx110a", c.mbin / "m110a_rx", "--modem-src", c.msrc, "--set", c.data / "T5",
                  "--work", c.work / "cutter", "--jobs", str(c.a.jobs)])
    res = json.loads(r.stdout.strip().splitlines()[-1]) if r.stdout.strip() else {}
    if "T5.cutter" not in res or "T10.cutter" not in res:
        raise Missing("cutter_modems: a measure did not run")
    return {"T5.cutter": tuple(res["T5.cutter"]), "T10.cutter": tuple(res["T10.cutter"])}


def m_nodecoder(key, sub, exts):
    """A set with no decoder yet: a row that fails today, so the gap shows in the table."""
    def f(c):
        d = c.data / sub
        files = [p for p in d.rglob("*") if p.is_file() and p.suffix.lower() in exts] if d.is_dir() else []
        if not files:
            raise Missing(f"no files in {d}: run tools/fetch_testdata.py")
        return {key: (0, len(files))}
    return f


def m_appc_unit(c):
    """appc_test: the 110B Appendix C receiver's table checks, the known answers measured on real
    air (scrambler form, FEC taps), the low-SNR end-of-burst case and loopback of all 31 modes."""
    b = c.build / "appc_test"
    c.need(b)
    r = run([b])
    m = grab(r"^loopback (\d+)/(\d+) modes exact and clean; (\d+) failures total", r.stdout, "appc_test")
    return {"appc.unit.pass": (int(r.returncode == 0 and m[3] == "0"), 1)}


def m_t8(c):
    """T8: the two 110B Appendix C recordings through appc_rx. A file counts as decoded when
    appc_rx reports a clean burst in it: EOM found, and every interleaver block re-encodes inside
    the calibrated limits (the pass test of docs/integration-plan.md: the payload is not known)."""
    d = c.data / "T8" / "raw"
    files = sorted(p for p in d.rglob("*") if p.is_file() and p.suffix.lower() == ".wav") if d.is_dir() else []
    if not files:
        raise SkipNoData(f"no files in {d}: run tools/fetch_testdata.py")
    rx = c.build / "appc_rx"
    c.need(rx)
    ok = 0
    for f in files:
        r = run([rx, f], timeout=3600)
        if r.returncode:
            raise Missing("appc_rx failed on a T8 file")
        lines = [json.loads(x) for x in r.stdout.splitlines() if x.startswith("{")]
        ok += any(x.get("type") == "burst" and x.get("clean") is True and x.get("eom") is True for x in lines)
    return {"T8.decoded": (ok, len(files))}


def m_ale3g_t9(c):
    """tests/ale3g_score.py t9: 3G ALE bursts in T9 found and typed (docs/ale3g.md). T9 lives on
    uror; without it the rows are SKIP, not worse."""
    d = c.data / "T9" / "files"
    if not d.is_dir() or not any(d.iterdir()):
        raise SkipNoData(f"no {d}: run tools/fetch_testdata.py")
    c.need(c.build / "ale3g-detect")
    r = run(PY + [HERE / "ale3g_score.py", "t9", c.build / "ale3g-detect", d])
    m = grab(r"^T9 3G bursts: found (\d+)/(\d+), false (\d+)", r.stdout, "ale3g_score t9")
    if r.returncode:
        raise Missing("ale3g_score t9: a truth file is not in the set")
    return {"ale3g.T9.found": (int(m[1]), int(m[2])), "ale3g.T9.false": (int(m[3]), int(m[2]))}


def m_ale3g_t9_decode(c):
    """tests/ale3g_score.py decode: T9 bursts decoded with every check passing (docs/ale3g.md),
    and the BW2 packets whose CRC-32 passes. T9 lives on uror; without it the rows are SKIP."""
    d = c.data / "T9" / "files"
    if not d.is_dir() or not any(d.iterdir()):
        raise SkipNoData(f"no {d}: run tools/fetch_testdata.py")
    c.need(c.build / "ale3g-decode")
    r = run(PY + [HERE / "ale3g_score.py", "decode", c.build / "ale3g-decode", d])
    m = grab(r"^T9 3G decoded: pass (\d+)/(\d+),.*BW2 packets (\d+)/(\d+)", r.stdout, "ale3g_score decode")
    if r.returncode:
        raise Missing("ale3g_score decode: a truth file is not in the set")
    return {"T9.decoded": (int(m[1]), int(m[2])), "ale3g.T9.bw2_packets": (int(m[3]), int(m[4]))}


def m_ale3g_noise(c):
    """ale3g-detect on 30 min of white noise alone (make_ale_wav --pad 1800, seed 99)."""
    c.need(c.build / "ale3g-detect", c.build / "make_ale_wav")
    r = run(PY + [HERE / "ale3g_score.py", "noise", c.build / "ale3g-detect", c.build / "make_ale_wav",
                  c.work / "ale3g_noise"])
    m = grab(r"^noise: (\d+) bursts in", r.stdout, "ale3g_score noise")
    return {"ale3g.noise30min.false": (int(m[1]), 0)}


def gen_tools(c):
    c.need(c.build / "ale3g-gen", c.build / "ale3g-detect", c.build / "ale3g-decode")
    return [c.build / "ale3g-gen", c.build / "ale3g-detect", c.build / "ale3g-decode"]


def m_ale3g_gen_awgn(c):
    """tests/ale3g_gen_score.py roundtrip: every burst ale3g-gen makes (22), clean and in white
    noise at 20 and 6 dB (5 seeds), through ale3g-detect and ale3g-decode (docs/ale3g.md)."""
    r = run(PY + [HERE / "ale3g_gen_score.py", "roundtrip", *gen_tools(c), c.work / "ale3g_gen_awgn",
                  "--snr", "clean,20,6", "--seeds", "5", "--jobs", "2"])
    out, wrong, mist, false, n = {}, 0, 0, 0, 0
    for snr, key in (("clean", "clean"), ("20", "awgn20dB"), ("6", "awgn6dB")):
        m = grab(rf"^gen roundtrip awgn {snr}: found (\d+)/(\d+), decoded (\d+)/\d+, wrong (\d+), mistyped (\d+), "
                 rf"false (\d+)", r.stdout, "ale3g_gen_score roundtrip")
        out[f"ale3g.gen.{key}.decoded"] = (int(m[3]), int(m[2]))
        wrong, mist, false, n = wrong + int(m[4]), mist + int(m[5]), false + int(m[6]), n + int(m[2])
    out["ale3g.gen.awgn.wrong"] = (wrong, n)
    out["ale3g.gen.awgn.mistyped"] = (mist, n)
    out["ale3g.gen.awgn.false"] = (false, n)
    return out


def m_ale3g_gen_watterson(c):
    """ale3g_gen_score.py roundtrip on the CCIR good Watterson channel (0.5 ms, 0.1 Hz) at 20 dB."""
    r = run(PY + [HERE / "ale3g_gen_score.py", "roundtrip", *gen_tools(c), c.work / "ale3g_gen_good",
                  "--channel", "good", "--snr", "20", "--seeds", "5", "--jobs", "2"])
    m = grab(r"^gen roundtrip good 20: found (\d+)/(\d+), decoded (\d+)/\d+, wrong (\d+), mistyped (\d+), false (\d+)",
             r.stdout, "ale3g_gen_score roundtrip")
    n = int(m[2])
    return {"ale3g.gen.good20dB.decoded": (int(m[3]), n), "ale3g.gen.good20dB.wrong": (int(m[4]), n)}


def m_ale3g_gen_fading(c):
    """ale3g_gen_score.py roundtrip on the CCIR moderate (1 ms, 0.5 Hz) and poor (2 ms, 1 Hz)
    Watterson channels at 20 dB, 5 seeds: where the detector mistyped BW1 and BW0 (docs/ale3g.md)."""
    out, wrong = {}, 0
    for ch in ("moderate", "poor"):
        r = run(PY + [HERE / "ale3g_gen_score.py", "roundtrip", *gen_tools(c), c.work / f"ale3g_gen_{ch}",
                      "--channel", ch, "--snr", "20", "--seeds", "5", "--jobs", "2"])
        m = grab(rf"^gen roundtrip {ch} 20: found (\d+)/(\d+), decoded (\d+)/\d+, wrong (\d+), mistyped (\d+), "
                 rf"false (\d+)", r.stdout, "ale3g_gen_score roundtrip")
        n = int(m[2])
        out[f"ale3g.gen.{ch}20dB.decoded"] = (int(m[3]), n)
        out[f"ale3g.gen.{ch}20dB.mistyped"] = (int(m[5]), n)
        wrong += int(m[4]) + int(m[6])
    out["ale3g.gen.fading.wrong_or_false"] = (wrong, 2 * n)
    return out


def m_ale3g_gen_retx(c):
    """ale3g_gen_score.py retx: SUITE's BW2 datagrams and BW3 packets sent 4 times in one
    recording, as HDL and LDL resend them (13.6.5, 13.7.3, 7.1.5.2, 7.2.5.2), white noise at
    13, 0 and -3 dB, 5 seeds: delivered by combining the transmissions (docs/ale3g.md). 0 dB is
    where a BW3 packet a single block leaves ambiguous was once decoded with the wrong block."""
    r = run(PY + [HERE / "ale3g_gen_score.py", "retx", *gen_tools(c), c.work / "ale3g_gen_retx",
                  "--snr", "13,0,-3", "--seeds", "5", "--tx", "4", "--jobs", "2"])
    out, wrong, n_all = {}, 0, 0
    for snr, typ, k, key in (("13", "BW2", 2, "ale3g.gen.retx13dB.bw2_after2"),
                             ("0", "BW2", 4, None), ("0", "BW3", 4, None),
                             ("-3", "BW3", 4, "ale3g.gen.retx_minus3dB.bw3_after4")):
        m = grab(rf"^gen retx awgn {snr} {typ}: datagrams after 1..4 transmissions (\d+)/(\d+) (\d+)/\d+ (\d+)/\d+ "
                 rf"(\d+)/\d+, wrong (\d+), mistyped (\d+), false (\d+)", r.stdout, "ale3g_gen_score retx")
        after = [int(m[1]), int(m[3]), int(m[4]), int(m[5])]  # delivered within 1, 2, 3, 4 transmissions
        if key:
            out[key] = (after[k - 1], int(m[2]))
        wrong += int(m[6]) + int(m[7]) + int(m[8])
        n_all += int(m[2])
    out["ale3g.gen.retx.wrong_or_false"] = (wrong, n_all)
    return out


def m_ale3g_gen_noise(c):
    """ale3g_gen_score.py noise: 30 min of white noise with generated bursts at 12, 6, 3, 0 dB."""
    r = run(PY + [HERE / "ale3g_gen_score.py", "noise", *gen_tools(c), c.work / "ale3g_gen_noise"])
    m = grab(r"^gen noise: (\d+) bursts in [\d.]+ min: found (\d+)/\d+, decoded (\d+)/\d+, wrong (\d+), "
             r"mistyped (\d+), false (\d+)", r.stdout, "ale3g_gen_score noise")
    n = int(m[1])
    return {"ale3g.gen.noise30min.found": (int(m[2]), n), "ale3g.gen.noise30min.decoded": (int(m[3]), n),
            "ale3g.gen.noise30min.wrong": (int(m[4]), n), "ale3g.gen.noise30min.mistyped": (int(m[5]), n),
            "ale3g.gen.noise30min.false": (int(m[6]), n)}


def m_ale3g_gen_zero(c):
    """ale3g_gen_score.py zero: the all-zero BW5, BW1 and BW0 payloads and a near-zero BW5, clean.
    Each passes its CRC (13.3); the all-zero BW5 is no PDU (5.3) and must fail, the others pass."""
    c.need(c.build / "ale3g-gen", c.build / "ale3g-decode")
    r = run(PY + [HERE / "ale3g_gen_score.py", "zero", c.build / "ale3g-gen", c.build / "ale3g-decode",
                  c.work / "ale3g_gen_zero"])
    m = grab(r"^gen zero: as the standard allows (\d+)/(\d+)", r.stdout, "ale3g_gen_score zero")
    return {"ale3g.gen.zero_pdus": (int(m[1]), int(m[2]))}


def m_ale3g_gen_silence(c):
    """ale3g_gen_score.py silence: BW0 and BW1 whose data carries no signal (cut where the data
    starts, silent or noise data) must not pass, though their all-zero decode passes its CRC
    (13.3); real ones, all-zero or not, clean, 6 and 0 dB, and a BW0 cut halfway, must."""
    c.need(c.build / "ale3g-gen", c.build / "ale3g-decode")
    r = run(PY + [HERE / "ale3g_gen_score.py", "silence", c.build / "ale3g-gen", c.build / "ale3g-decode",
                  c.work / "ale3g_gen_silence"])
    m = grab(r"^gen silence: as expected (\d+)/(\d+)", r.stdout, "ale3g_gen_score silence")
    return {"ale3g.gen.silence": (int(m[1]), int(m[2]))}


def m_ale3g_interop(c):
    """ale3g_gen_score.py interop: the T9 bursts that decode, regenerated by ale3g-gen from their
    decoded fields, symbol by symbol against the recording. T9 lives on uror; without it SKIP."""
    d = c.data / "T9" / "files"
    if not d.is_dir() or not any(d.iterdir()):
        raise SkipNoData(f"no {d}: run tools/fetch_testdata.py")
    c.need(c.build / "ale3g-gen", c.build / "ale3g-decode")
    r = run(PY + [HERE / "ale3g_gen_score.py", "interop", c.build / "ale3g-gen", c.build / "ale3g-decode", d])
    m = grab(r"^T9 interop: data symbols (\d+)/(\d+) in (\d+) bursts \(preamble \d+/\d+\), fields equal (\d+)/(\d+)",
             r.stdout, "ale3g_gen_score interop")
    if r.returncode:
        raise Missing("ale3g_gen_score interop: a truth file is not in the set, or a length differs")
    return {"ale3g.T9.interop_symbols": (int(m[1]), int(m[2])), "ale3g.T9.interop_fields": (int(m[4]), int(m[5]))}


@needs_sources
def m_ale3g_t1(c):
    """ale3g-detect on the T1 2G ALE vectors: every burst it reports there is false."""
    c.need(c.build / "ale3g-detect", c.vectors)
    r = run(PY + [HERE / "ale3g_score.py", "files", c.build / "ale3g-detect", c.vectors])
    m = grab(r"^files: (\d+) bursts in (\d+) files", r.stdout, "ale3g_score files")
    return {"ale3g.T1.false": (int(m[1]), int(m[2]))}


# (name shown while running, function, its row keys): longest first, so the two job slots
# finish together. CPU seconds on saga (ale-rx decodes at about 2.4x real time on one
# core): noise 760, gap 430/340/280/170, T3 points 210 each, gps host 190 (mostly
# waiting), engine reconnect 210 (mostly waiting: real-time replays), T1 140, replay 150,
# T7 75; the rest under 40 each. About 50 min in all.
MEASURES = [
    ("T3 30 min of noise", m_t3_noise, ["T3.noise30min.false"]),
    ("T3 30 min of noise, soft", m_t3_noise_with("T3soft.noise30min.false", SOFT_ARGS), ["T3soft.noise30min.false"]),
    ("gap link_terminate", m_gap("link_terminate"), ["gap.link_terminate.delays_losing_words"]),
    ("gap handshake", m_gap("handshake"), ["gap.handshake.delays_losing_words"]),
    ("gap call_amd", m_gap("call_amd"), ["gap.call_amd.delays_losing_words"]),
    ("T3 -6 dB", m_t3_point("-6"), ["T3.-6dB.found", "T3.-6dB.false"]),
    ("T3 -7 dB", m_t3_point("-7"), ["T3.-7dB.found", "T3.-7dB.false"]),
    # #3: the soft gate. -2 and -4 dB are where soft decisions once passed false words (a window half
    # on noise, half on a strong word); -8 dB is where soft showed its gain (94.2 % against 20.8 % hard).
    ("T3 -2 dB, soft", m_t3_point("-2", "T3soft", True), ["T3soft.-2dB.found", "T3soft.-2dB.false"]),
    ("T3 -4 dB, soft", m_t3_point("-4", "T3soft", True), ["T3soft.-4dB.found", "T3soft.-4dB.false"]),
    ("T3 -8 dB, soft", m_t3_point("-8", "T3soft", True), ["T3soft.-8dB.found", "T3soft.-8dB.false"]),
    ("gps host", m_unittest("gps_host.tests_ok", "test_gps_pps_host.py"), ["gps_host.tests_ok"]),
    ("engine reconnect", m_engine_reconnect, ["engine_reconnect.pass"]),
    ("engine tail on stop", m_engine_tail, ["engine_tail.pass"]),
    ("WWV block guard", m_wwv_block, ["wwv_block.pass"]),
    ("gap call_lqa", m_gap("call_lqa"), ["gap.call_lqa.delays_losing_words"]),
    ("T1 ALE vectors", m_t1, ["T1.found", "T1.false"]),
    ("T1 ALE vectors, soft", m_t1_with("T1soft", True), ["T1soft.found", "T1soft.false"]),
    ("replay lost word", m_replay, ["replay.cases_all_words"]),
    ("interface 1 cutter", m_cutter, ["T5.cutter", "T10.cutter"]),
    ("e2e replay", m_e2e, ["e2e_replay.checks_ok"]),
    ("T7 Harris", m_t7, ["T7.speech", "T7.bits"]),
    ("T5 110D", m_t5, ["T5.pass"]),
    ("T2 joined late", m_t2, ["T2.found", "T2.false"]),
    ("T10 chain", m_chain, ["T10.modes_bit_exact"]),
    ("gale-tx loopback", m_gale_tx, ["gale_tx.checks_ok"]),
    ("gps firmware", m_unittest("gps_fw.tests_ok", "test_gps_pps_firmware.py"), ["gps_fw.tests_ok"]),
    ("engine stop", m_engine_stop, ["engine_stop.pass"]),
    ("scanner retune refused", m_scan_retune, ["scan_retune.pass"]),
    ("engine hook", m_engine_hook, ["engine_hook.pass"]),
    ("repair captures", m_unittest("repair_captures.tests_ok", "test_repair_captures.py"), ["repair_captures.tests_ok"]),
    ("m110a_check", needs_coder(m_unittest("m110a_check.tests_ok", "test_m110a_check.py")),
     ["m110a_check.tests_ok"]),
    ("proofs Signalogic guard", m_unittest("proofs_guard.tests_ok", "test_proofs_signalogic_guard.py"),
     ["proofs_guard.tests_ok"]),
    ("LDG tuner", m_unittest("ldg_tuner.tests_ok", "test_ldg_tuner.py"), ["ldg_tuner.tests_ok"]),
    ("power primitive", m_unittest("power_primitive.tests_ok", "test_power_primitive.py"), ["power_primitive.tests_ok"]),
    ("tuner primitive", m_unittest("tuner_primitive.tests_ok", "test_tuner_primitive.py"), ["tuner_primitive.tests_ok"]),
    ("gale-tx service tag", m_unittest("gale_tx_world.tests_ok", "test_gale_tx.py"), ["gale_tx_world.tests_ok"]),
    ("harness: worse rows, bad sha256", m_unittest("harness.tests_ok", "test_run_all_harness.py"), ["harness.tests_ok"]),
    ("clock count", m_bin("clock_count_test"), ["clock_count_test.pass"]),
    ("rsp2 stream", m_bin("rsp2_stream_test"), ["rsp2_stream_test.pass"]),
    ("control socket", m_bin("control_socket_test"), ["control_socket_test.pass"]),
    ("T8 Appendix C", m_t8, ["T8.decoded"]),
    ("appc unit and loopback", m_appc_unit, ["appc.unit.pass"]),
    ("T9 3G ALE decoded", m_ale3g_t9_decode, ["T9.decoded", "ale3g.T9.bw2_packets"]),
    ("3G bursts, 30 min of noise", m_ale3g_noise, ["ale3g.noise30min.false"]),
    ("3G bursts in T1 (2G ALE)", m_ale3g_t1, ["ale3g.T1.false"]),
    ("3G bursts in T9", m_ale3g_t9, ["ale3g.T9.found", "ale3g.T9.false"]),
    ("3G generator, AWGN", m_ale3g_gen_awgn,
     ["ale3g.gen.clean.decoded", "ale3g.gen.awgn20dB.decoded", "ale3g.gen.awgn6dB.decoded", "ale3g.gen.awgn.wrong",
      "ale3g.gen.awgn.mistyped", "ale3g.gen.awgn.false"]),
    ("3G generator, Watterson good", m_ale3g_gen_watterson, ["ale3g.gen.good20dB.decoded", "ale3g.gen.good20dB.wrong"]),
    ("3G generator, Watterson moderate and poor", m_ale3g_gen_fading,
     ["ale3g.gen.moderate20dB.decoded", "ale3g.gen.moderate20dB.mistyped", "ale3g.gen.poor20dB.decoded",
      "ale3g.gen.poor20dB.mistyped", "ale3g.gen.fading.wrong_or_false"]),
    ("3G generator, retransmissions combined", m_ale3g_gen_retx,
     ["ale3g.gen.retx13dB.bw2_after2", "ale3g.gen.retx_minus3dB.bw3_after4", "ale3g.gen.retx.wrong_or_false"]),
    ("3G generator, 30 min of noise", m_ale3g_gen_noise,
     ["ale3g.gen.noise30min.found", "ale3g.gen.noise30min.decoded", "ale3g.gen.noise30min.wrong",
      "ale3g.gen.noise30min.mistyped", "ale3g.gen.noise30min.false"]),
    ("3G generator interop with T9", m_ale3g_interop, ["ale3g.T9.interop_symbols", "ale3g.T9.interop_fields"]),
    ("3G generator, all-zero PDUs", m_ale3g_gen_zero, ["ale3g.gen.zero_pdus"]),
    ("3G generator, no signal in BW0 and BW1 data", m_ale3g_gen_silence, ["ale3g.gen.silence"]),
]
# Rows where a smaller value is better; every other row is better larger.
LOWER = re.compile(r"\.false$|losing|\.wrong$|\.mistyped$")
LABELS = {
    "T1.found": "T1 ALE vectors: words found", "T1.false": "T1 ALE vectors: false words",
    "T1soft.found": "T1 ALE vectors, soft (max-fec 12): words found",
    "T1soft.false": "T1 ALE vectors, soft (max-fec 12): false words",
    "T2.found": "T2 joined late: words found", "T2.false": "T2 joined late: false words",
    "T3.-6dB.found": "T3 ALE at -6 dB: words found", "T3.-6dB.false": "T3 ALE at -6 dB: false words",
    "T3.-7dB.found": "T3 ALE at -7 dB: words found", "T3.-7dB.false": "T3 ALE at -7 dB: false words",
    "T3.noise30min.false": "T3 30 min of noise: false words",
    "T3soft.noise30min.false": "T3 30 min of noise, soft (max-fec 12): false words",
    "T3soft.-2dB.found": "T3 ALE at -2 dB, soft (max-fec 12): words found",
    "T3soft.-2dB.false": "T3 ALE at -2 dB, soft (max-fec 12): false words",
    "T3soft.-4dB.found": "T3 ALE at -4 dB, soft (max-fec 12): words found",
    "T3soft.-4dB.false": "T3 ALE at -4 dB, soft (max-fec 12): false words",
    "T3soft.-8dB.found": "T3 ALE at -8 dB, soft (max-fec 12): words found",
    "T3soft.-8dB.false": "T3 ALE at -8 dB, soft (max-fec 12): false words",
    "harness.tests_ok": "harness: worse row exits 1, bad sha256 refused",
    "gap.handshake.delays_losing_words": "first word after gap, handshake: delays losing a word",
    "gap.call_amd.delays_losing_words": "first word after gap, call_amd: delays losing a word",
    "gap.call_lqa.delays_losing_words": "first word after gap, call_lqa: delays losing a word",
    "gap.link_terminate.delays_losing_words": "first word after gap, link_terminate: delays losing a word",
    "replay.cases_all_words": "scanner replay: cases with every word",
    "clock_count_test.pass": "clock count test", "rsp2_stream_test.pass": "RSP2 stream test",
    "control_socket_test.pass": "ale-scan control socket test",
    "gale_tx.checks_ok": "gale-tx loopback (every 110A mode, clean and 10 dB, 4800S 18 dB, 75S/75L -5 dB): checks",
    "gps_fw.tests_ok": "GPS PPS firmware tests", "gps_host.tests_ok": "GPS PPS host tests",
    "T10.modes_bit_exact": "T10 chain: modes bit-exact", "m110a_check.tests_ok": "m110a_check tests",
    "engine_stop.pass": "engine closes captures on stop",
    "engine_reconnect.pass": "scanner keeps every word across an engine restart",
    "engine_tail.pass": "scanner stop: a lagging engine records every sample sent",
    "scan_retune.pass": "scanner rides through a refused retune",
    "wwv_block.pass": "WWV block sheds ALE on engine loss, retries a failed block soon",
    "repair_captures.tests_ok": "repair_captures finishes unclosed captures",
    "engine_stop.pass": "engine closes captures on stop", "engine_hook.pass": "engine runs the capture hook cleanly",
    "proofs_guard.tests_ok": "proofs: no Signalogic audio",
    "ldg_tuner.tests_ok": "LDG AT-200PC tuner driver and daemon (simulator)",
    "power_primitive.tests_ok": "power primitive (#129): simulator and no-UPS providers, states, status line",
    "tuner_primitive.tests_ok": "tuner primitive (#111): simulator and LDG providers, RF-off refusals, scan-plan check",
    "gale_tx_world.tests_ok": "gale-tx tags a burst with its service; --tx-world retired (#18 section 2)",
    "T5.pass": "T5 110D interop: files decoded", "T5.cutter": "T5 110D through the channel cutter",
    "T10.cutter": "T10 chain through the channel cutter: bit-exact",
    "e2e_replay.checks_ok": "end-to-end replay (ALE, 110A+MELPe, 110D): checks", "T7.speech": "T7 Harris: decoded to speech",
    "T7.bits": "T7 Harris: decoded to bits", "T8.decoded": "T8 Appendix C: decoded clean with EOM (appc_rx)",
    "appc.unit.pass": "appc_test: tables, real-air known answers, loopback",
    "T9.decoded": "T9 3G ALE: bursts decoded, every check passed",
    "ale3g.T9.bw2_packets": "T9 3G ALE: BW2 packets passing their CRC-32",
    "ale3g.T9.found": "T9 3G ALE: bursts found and typed",
    "ale3g.T9.false": "T9 3G ALE: false bursts",
    "ale3g.noise30min.false": "3G bursts in 30 min of noise",
    "ale3g.T1.false": "3G bursts in T1 (2G ALE vectors)",
    "ale3g.gen.clean.decoded": "3G generator: bursts decoded, fields equal, clean",
    "ale3g.gen.awgn20dB.decoded": "3G generator: bursts decoded, 20 dB AWGN (5 seeds)",
    "ale3g.gen.awgn6dB.decoded": "3G generator: bursts decoded, 6 dB AWGN (5 seeds)",
    "ale3g.gen.awgn.wrong": "3G generator: check passed, fields wrong (AWGN rows)",
    "ale3g.gen.awgn.mistyped": "3G generator: bursts of another type (AWGN rows)",
    "ale3g.gen.awgn.false": "3G generator: detections where none was sent (AWGN)",
    "ale3g.gen.good20dB.decoded": "3G generator: bursts decoded, Watterson good, 20 dB",
    "ale3g.gen.good20dB.wrong": "3G generator: fields wrong, Watterson good, 20 dB",
    "ale3g.gen.moderate20dB.decoded": "3G generator: bursts decoded, Watterson moderate, 20 dB",
    "ale3g.gen.moderate20dB.mistyped": "3G generator: bursts of another type, Watterson moderate, 20 dB",
    "ale3g.gen.poor20dB.decoded": "3G generator: bursts decoded, Watterson poor, 20 dB",
    "ale3g.gen.poor20dB.mistyped": "3G generator: bursts of another type, Watterson poor, 20 dB",
    "ale3g.gen.fading.wrong_or_false": "3G generator: fields wrong or false detections, moderate and poor",
    "ale3g.gen.retx13dB.bw2_after2": "3G generator: BW2 datagrams delivered within 2 transmissions, 13 dB",
    "ale3g.gen.retx_minus3dB.bw3_after4": "3G generator: BW3 packets delivered within 4 transmissions, -3 dB",
    "ale3g.gen.retx.wrong_or_false": "3G generator: retransmissions, fields wrong, mistyped or false",
    "ale3g.gen.noise30min.found": "3G generator in 30 min of noise: bursts found",
    "ale3g.gen.noise30min.decoded": "3G generator in 30 min of noise: bursts decoded",
    "ale3g.gen.noise30min.wrong": "3G generator in 30 min of noise: fields wrong",
    "ale3g.gen.noise30min.mistyped": "3G generator in 30 min of noise: bursts mistyped",
    "ale3g.gen.noise30min.false": "3G generator in 30 min of noise: false detections",
    "ale3g.gen.zero_pdus": "3G generator: all-zero PDUs decoded as 5.3, 6.3, 7.1.4 allow",
    "ale3g.gen.silence": "3G generator: BW0/BW1 data without signal, as expected",
    "ale3g.T9.interop_symbols": "T9 3G: regenerated data symbols agreeing with the recording",
    "ale3g.T9.interop_fields": "T9 3G: regenerated bursts whose fields equal the decode",
}
ORDER = list(LABELS)


def git_head(d):
    r = run(["git", "-C", d, "rev-parse", "--short=7", "HEAD"])
    return r.stdout.strip() if r.returncode == 0 else "unknown"


def modem_id(d):
    """The modem tree's id for the baseline: its HEAD when it is a repo of its own, else (the modem
    in this repo, third_party/m110-modem) the git tree hash of the directory."""
    if (Path(d) / ".git").exists():
        return git_head(d)
    r = run(["git", "-C", d, "rev-parse", "--short=7", "HEAD:./"])
    return r.stdout.strip() if r.returncode == 0 else "unknown"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--build", required=True)
    ap.add_argument("--modem-src", required=True)
    ap.add_argument("--modem-bin", required=True)
    ap.add_argument("--data", required=True)
    ap.add_argument("--work", required=True)
    ap.add_argument("--baseline", default=str(HERE / "baseline.json"))
    ap.add_argument("--jobs", type=int, default=max(2, (os.cpu_count() or 4) // 2))
    ap.add_argument("--only", help="comma-separated measure names (substring match); others are not compared")
    ap.add_argument("--record", action="store_true")
    a = ap.parse_args()
    c = Ctx(a)
    # Each run starts from an empty work folder (made audio from an older build is not reused).
    if c.work.is_dir() and c.work.name == "run_all":
        shutil.rmtree(c.work)
    c.work.mkdir(parents=True, exist_ok=True)
    todo = [m for m in MEASURES if not a.only or any(s.strip().lower() in m[0].lower() for s in a.only.split(","))]
    t0 = time.time()
    got, errors, skipped = {}, {}, {}  # skipped: row key -> verdict

    def one(m):
        name, f, _ = m
        t = time.time()
        try:
            rows = f(c)
        except Skip as e:
            return name, None, e, time.time() - t
        except (Missing, subprocess.TimeoutExpired, OSError, ValueError, KeyError) as e:
            return name, None, f"{type(e).__name__}: {e}"[:160], time.time() - t
        return name, rows, None, time.time() - t

    with concurrent.futures.ThreadPoolExecutor(max(1, a.jobs)) as ex:
        for name, rows, err, dt in ex.map(one, todo):
            if isinstance(err, Skip):
                print(f"  {name:28s} {dt:6.0f} s  SKIP: {err}", file=sys.stderr, flush=True)
                skipped.update({k: err.verdict for k in next(m[2] for m in todo if m[0] == name)})
                continue
            print(f"  {name:28s} {dt:6.0f} s" + (f"  NOT MEASURED: {err}" if err else ""), file=sys.stderr, flush=True)
            if rows:
                got.update(rows)
            else:
                errors[name] = err

    base_p = Path(a.baseline)
    base = json.loads(base_p.read_text()) if base_p.exists() else {"rows": {}}
    if a.record:
        rows = {k: {"value": v, "of": n} for k, (v, n) in sorted(got.items())}
        if a.only:
            rows = {**base.get("rows", {}), **rows}
        if skipped:  # skipped rows keep their baseline, rather than drop out of it
            rows = dict(sorted({**rows, **{k: v for k, v in base.get("rows", {}).items() if k in skipped}}.items()))
        out = {"recorded": time.strftime("%Y-%m-%d", time.gmtime()),
               "greybeard_ale": git_head(ROOT), "modem": modem_id(c.msrc),
               "note": "Recorded by tests/run_all.sh --record. Lower is better for *.false and losing rows; "
                       "higher for the rest. T8 is scored by appc_rx: a file counts when it decodes clean with EOM.",
               "rows": rows}
        base_p.write_text(json.dumps(out, indent=1) + "\n")
        print(f"baseline written: {base_p} ({len(rows)} rows)", file=sys.stderr)
    brows = base.get("rows", {})
    asked = {k for m in todo for k in m[2]} | set(got)
    if not a.only:
        asked |= set(brows)  # a baseline row no measure gives any more is not measured: worse
    keys = sorted(asked, key=lambda k: (ORDER.index(k) if k in ORDER else len(ORDER), k))
    worse = better = nskip = 0
    print(f"{'row':54s} {'now':>11s} {'baseline':>11s}  verdict")
    print("-" * 88)
    for k in keys:
        now = got.get(k)
        b = brows.get(k)
        fmt = lambda v, n: f"{v}/{n}" if n else f"{v}"  # noqa: E731
        ns = fmt(*now) if now else "-"
        bs = fmt(b["value"], b["of"]) if b else "-"
        if k in skipped:
            verdict, nskip = skipped[k], nskip + 1
        elif a.record:
            verdict = "recorded" if now else "NOT MEASURED"
            worse += now is None
        elif now is None:
            verdict, worse = "NOT MEASURED", worse + 1
        elif b is None:
            verdict = "new (no baseline)"
        elif now[1] != b["of"]:
            verdict, worse = "WORSE (set changed: re-record)", worse + 1
        elif now[0] == b["value"]:
            verdict = "same"
        elif (now[0] < b["value"]) == bool(LOWER.search(k)):
            verdict, better = "better", better + 1
        else:
            verdict, worse = "WORSE", worse + 1
        print(f"{LABELS.get(k, k):54s} {ns:>11s} {bs:>11s}  {verdict}")
    print("-" * 88)
    print(f"{len(got)} rows measured in {time.time() - t0:.0f} s; {worse} worse, {better} better"
          + (f"; {nskip} skipped (the private MELPe coder, a test set or sources/ is not on this host)" if nskip else "")
          + (f"; not measured: {', '.join(errors)}" if errors else "")
          + (f"; baseline {base.get('recorded', '?')} (greybeard-ale {base.get('greybeard_ale', '?')}, "
             f"modem {base.get('modem', '?')})" if brows and not a.record else ""))
    if better and not a.record:
        print("rows got better: re-record the baseline with tests/run_all.sh --record once merged")
    return 1 if worse else 0


if __name__ == "__main__":
    sys.exit(main())
