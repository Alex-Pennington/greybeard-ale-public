#!/usr/bin/env python3
"""The MIL-STD-188-110D Appendix D interop set, both ways: one command, exit 0 pass, 1 fail.

Usage:
  python3 -I test/110d/interop.py --tx BIN/m110d_tx --rx BIN/m110d_rx --work DIR
      [--set <test-set dir>] [--subset full|quick] [--rates 48000,8000] [--jobs N] [--keep]

Three parts. Each runs when its inputs are there; every part that runs must pass.

  tx   Our transmitter makes each case of the set's matrix and our receiver decodes it: every
       Waveform ID 0-13 (75 to 16000 bit/s) with every interleaver it has at 3 kHz (55 cases),
       and the five variants (PN continuous on WID 3 and 13, the single-symbol fixed preamble,
       the long preamble, no EOM). Each case carries its own self-identifying message, made
       here, of the set's length (about 100 characters). Pass: the WID and interleaver as sent,
       the EOM found (or, for no-EOM, not found), and the decoded text equal to the message
       (no-EOM: the message, then only zero bytes). Run at each rate in --rates.
  set  --set only. The recordings of the set (another transmitter) decoded by our receiver,
       checked against the set's README.md as test/110d/score.py checks them: WID and
       interleaver, the expected text as a prefix, the EOM as the row says.
  match --set only. For each recording, our transmitter remakes the same case (WID,
       interleaver, preamble, PN alignment, EOM, the 2 s lead and 1 s tail of the set) with the
       message the receiver decoded from that recording, and the two waveforms are compared:
       the normalised correlation at the best lag must reach --match-min (default 0.98). This
       checks every reading of the standard the transmitter makes against the other
       transmitter, sample by sample, not only that our own receiver accepts it.

--subset quick runs, in the tx part, the SHORT interleaver of every WID and the five variants
(19 cases), at the first rate only; it is the subset the modem's ctest runs
(appd_interop_quick). The set part and the match part need --set; without it they are
reported as not run.

Recordings are read where they are and never copied into the repository; everything
written goes under --work/interop.<pid> and that directory is deleted at the end unless --keep. Nothing from the test set
is copied into this repository: its expected text is read from its README.md at run time.
"""
import argparse
import concurrent.futures
import os
import re
import shutil
import subprocess
import sys
import wave

IL_CODE = {"ultra-short": "us", "short": "s", "medium": "m", "long": "l"}
IL_SHORT = {"us": "USHORT", "s": "SHORT", "m": "MEDIUM", "l": "LONG"}
RATE = [75, 150, 300, 600, 1200, 1600, 3200, 4800, 6400, 8000, 9600, 12000, 16000, 2400]
MOD = ["Walsh"] + ["BPSK"] * 5 + ["QPSK", "8PSK", "16QAM", "32QAM", "64QAM", "64QAM", "256QAM", "QPSK"]
FORBIDDEN = ("/home", "/tmp", ".internal")


def case_matrix():
    """The set's 60 cases: (num, wid, il, superframes, tlc, single_fixed, pn, eom, variant)."""
    cases = []
    n = 0
    for w in range(14):
        for il in (["s", "m", "l"] if w == 0 else ["us", "s", "m", "l"]):
            n += 1
            cases.append(dict(num=n, wid=w, il=il, sf=3, tlc=4, single=False, pn="restart", eom=True, variant=""))
    for w, il, sf, tlc, single, pn, eom, v in (
            (3, "l", 3, 4, False, "continuous", True, "STD-AMB-001"),
            (13, "l", 3, 4, False, "continuous", True, "STD-AMB-001"),
            (3, "l", 1, 4, True, "restart", True, "single-fixed"),
            (3, "l", 8, 8, False, "restart", True, "long-preamble"),
            (3, "l", 3, 4, False, "restart", False, "no-EOM")):
        n += 1
        cases.append(dict(num=n, wid=w, il=il, sf=sf, tlc=tlc, single=single, pn=pn, eom=eom, variant=v))
    return cases


def message(c):
    """A self-identifying message for one case, about 100 characters, as the set's are."""
    pre = f"SF{c['sf']} TLC{c['tlc']} {'single' if c['single'] else 'nine'}-fixed"
    head = (f"110D AppD two-way {c['num']:02d}/60 WID{c['wid']:02d} {RATE[c['wid']]}bps {MOD[c['wid']]} "
            f"{IL_SHORT[c['il']]} {pre} PN-{c['pn']} EOM-{'on' if c['eom'] else 'off'} ")
    tail = "the quick brown fox jumps over the lazy dog 0123456789"
    return (head + tail)[:110]


def tx_args(c):
    a = ["--wid", str(c["wid"]), "--interleaver", c["il"], "--superframes", str(c["sf"]), "--tlc", str(c["tlc"]),
         "--pn", c["pn"]]
    if c["single"]:
        a.append("--single-fixed")
    if not c["eom"]:
        a.append("--no-eom")
    return a


def rx_decode(rx, path):
    p = subprocess.run([rx, path], capture_output=True, text=True, timeout=600)
    kv = {}
    for line in p.stdout.splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            kv[k] = v
    return kv


def unescape(s):
    return re.sub(r"\\x([0-9a-fA-F]{2})", lambda m: chr(int(m.group(1), 16)), s)


def check(kv, wid, il_name, eom, want, prefix=False):
    """(pass, detail) for one decode against what was sent."""
    got_wid, got_il = kv.get("wid", "-"), kv.get("interleaver", "-")
    got_eom = kv.get("eom") == "1"
    text = unescape(kv.get("text", ""))
    why = []
    if got_wid != str(wid) or got_il != il_name:
        why.append(f"id {got_wid}/{got_il}")
    if got_eom != eom:
        why.append(f"eom {int(got_eom)}")
    if prefix or not eom:
        ok_text = text.startswith(want) and (eom or prefix or set(text[len(want):]) <= {"\x00"})
    else:
        ok_text = text == want
    if not ok_text:
        why.append("text")
    return not why, " ".join(why) or "ok"


def run_tx_case(a, c, rate):
    want = message(c)
    path = os.path.join(a.work, f"tx_{c['num']:02d}_{rate}.wav")
    p = subprocess.run([a.tx, *tx_args(c), "--rate", str(rate), "--text", want, "-o", path],
                       capture_output=True, text=True, timeout=600)
    if p.returncode != 0:
        return c, rate, False, f"tx exit {p.returncode}: {p.stderr.strip()[:200]}"
    kv = rx_decode(a.rx, path)
    if not a.keep:
        os.remove(path)
    il_name = {v: k for k, v in IL_CODE.items()}[c["il"]]
    ok, why = check(kv, c["wid"], il_name, c["eom"], want)
    return c, rate, ok, why


def parse_readme(path):
    """The set's Files table: number, file, WID, interleaver, preamble, PN, EOM, variant, text."""
    rows = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            if not line.startswith("| ") or "`" not in line:
                continue
            cells = [x.strip() for x in line.strip().strip("|").split("|")]
            if len(cells) < 12 or not cells[0].isdigit():
                continue
            m = re.search(r"`([^`]*)`\s*\|\s*$", line)
            pre = re.match(r"SF(\d+) TLC(\d+) (nine|single)-fixed", cells[6])
            if not m or not pre:
                continue
            rows.append(dict(num=int(cells[0]), file=cells[1].strip("`"), wid=int(cells[2]), il_name=cells[5],
                             il=IL_CODE.get(cells[5], "?"), sf=int(pre.group(1)), tlc=int(pre.group(2)),
                             single=pre.group(3) == "single", pn=cells[7], eom=cells[8] == "on",
                             variant=cells[9], text=m.group(1)))
    return rows


def read_wav(path):
    import numpy as np
    with wave.open(path, "rb") as w:
        fs, ch = w.getframerate(), w.getnchannels()
        x = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").reshape(-1, ch)[:, 0] / 32768.0
    return fs, x


def correlate(x, y):
    """Normalised correlation of y against x at the best lag (FFT), and that lag in samples."""
    import numpy as np
    n = len(x) + len(y)
    nf = 1 << (n - 1).bit_length()
    c = np.fft.irfft(np.fft.rfft(x, nf) * np.conj(np.fft.rfft(y, nf)), nf)
    k = int(np.argmax(np.abs(c)))
    lag = k if k < nf // 2 else k - nf
    return float(abs(c[k]) / (np.linalg.norm(x) * np.linalg.norm(y) + 1e-30)), lag


def run_set_row(a, r):
    path = os.path.join(a.set, r["file"])
    kv = rx_decode(a.rx, path)
    ok, why = check(kv, r["wid"], r["il_name"], r["eom"], r["text"], prefix=True)
    res = dict(row=r, set_ok=ok, set_why=why)
    if not a.match:
        return res
    text = unescape(kv.get("text", ""))
    if not r["eom"]:
        text = text.rstrip("\x00")
    if not ok:
        res.update(match=None, match_why="no decoded message to remake")
        return res
    c = dict(wid=r["wid"], il=r["il"], sf=r["sf"], tlc=r["tlc"], single=r["single"], pn=r["pn"], eom=r["eom"])
    fs, x = read_wav(path)
    ours = os.path.join(a.work, f"match_{r['num']:02d}.wav")
    p = subprocess.run([a.tx, *tx_args(c), "--rate", str(fs), "--text", text, "--lead", "2", "--tail", "1", "-o", ours],
                       capture_output=True, text=True, timeout=600)
    if p.returncode != 0:
        res.update(match=None, match_why=f"tx exit {p.returncode}")
        return res
    _, y = read_wav(ours)
    if not a.keep:
        os.remove(ours)
    rho, lag = correlate(x, y)
    res.update(match=rho, lag=lag, match_why=f"rho {rho:.4f} lag {lag}", len_diff=len(x) - len(y))
    return res


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--tx", required=True)
    ap.add_argument("--rx", required=True)
    ap.add_argument("--work", required=True, help="scratch directory (created; never /tmp on saga)")
    ap.add_argument("--set", help="the interop test-set directory (README.md and the 60 WAVs)")
    ap.add_argument("--subset", choices=("full", "quick"), default="full")
    ap.add_argument("--rates", default="48000,8000")
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 2)
    ap.add_argument("--match-min", type=float, default=0.98)
    ap.add_argument("--no-match", dest="match", action="store_false")
    ap.add_argument("--keep", action="store_true", help="keep the WAVs under --work")
    a = ap.parse_args()
    for b in (a.tx, a.rx):
        if not os.access(b, os.X_OK):
            print(f"interop: not executable: {b}", file=sys.stderr)
            return 2
    rates = [int(r) for r in a.rates.split(",") if r]
    cases = case_matrix()
    if a.subset == "quick":
        cases = [c for c in cases if c["il"] == "s" or c["variant"]]
        rates = rates[:1]
    a.work = os.path.join(a.work, f"interop.{os.getpid()}")  # only this run's own files are deleted
    os.makedirs(a.work, exist_ok=True)
    fail = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, a.jobs)) as ex:
        # tx: our transmitter -> our receiver
        futs = [ex.submit(run_tx_case, a, c, r) for r in rates for c in cases]
        res = sorted((f.result() for f in futs), key=lambda t: (t[1], t[0]["num"]))
        print(f"tx: our transmitter -> our receiver, {len(cases)} cases x {len(rates)} rate(s)")
        for c, rate, ok, why in res:
            if not ok:
                print(f"  FAIL {c['num']:02d} WID{c['wid']:02d} {IL_SHORT[c['il']]} {c['variant'] or '-'} @{rate}: {why}")
        for rate in rates:
            n_ok = sum(1 for c, r, ok, _ in res if r == rate and ok)
            print(f"tx PASS @{rate} Hz: {n_ok}/{len(cases)}")
        tx_fail = sum(1 for *_, ok, _ in res if not ok)
        fail += tx_fail
        # set and match: the other transmitter's recordings
        if a.set:
            rows = parse_readme(os.path.join(a.set, "README.md"))
            if len(rows) != 60:
                print(f"set: README.md lists {len(rows)} rows, not 60", file=sys.stderr)
                return 2
            out = sorted((f.result() for f in [ex.submit(run_set_row, a, r) for r in rows]),
                         key=lambda d: d["row"]["num"])
            n_set = sum(1 for d in out if d["set_ok"])
            print("set: the set's recordings -> our receiver")
            for d in out:
                if not d["set_ok"]:
                    print(f"  FAIL {d['row']['num']:02d} {d['row']['file']}: {d['set_why']}")
            print(f"set PASS: {n_set}/60")
            fail += 60 - n_set
            if a.match:
                vals = [d["match"] for d in out if d.get("match") is not None]
                n_m = sum(1 for v in vals if v >= a.match_min)
                print(f"match: our transmitter's remake of each recording, correlation >= {a.match_min}")
                for d in out:
                    if d.get("match") is None or d["match"] < a.match_min:
                        print(f"  FAIL {d['row']['num']:02d} {d['row']['file']}: {d.get('match_why')}")
                if vals:
                    print(f"match correlation: min {min(vals):.4f}, median {sorted(vals)[len(vals) // 2]:.4f}, "
                          f"max {max(vals):.4f}")
                low = sorted((d for d in out if d.get("match") is not None), key=lambda d: d["match"])[:3]
                print("match lowest: " + ", ".join(f"{d['row']['num']:02d} {d['match']:.4f}" for d in low))
                print(f"match PASS: {n_m}/60")
                fail += 60 - n_m
            else:
                print("match: not run (--no-match)")
        else:
            print("set: not run (no --set)")
            print("match: not run (no --set)")
    if not a.keep:
        shutil.rmtree(a.work, ignore_errors=True)
    print(f"interop: {'PASS' if fail == 0 else 'FAIL'} ({fail} failing)")
    return 0 if fail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
