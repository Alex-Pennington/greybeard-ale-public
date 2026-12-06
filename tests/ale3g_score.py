#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Score ale3g-detect and ale3g-decode (3G ALE, docs/ale3g.md). Prints no file names.

  ale3g_score.py t9 DETECT DIR [--truth tests/ale3g_truth.json]
      DIR holds the T9 WAV files (local/testdata/T9/files). Each file is found by its sha256
      in the truth file; a burst is found when a detection of the same type starts within the
      truth's tolerance of it. Every other detection is false (a mistyped burst counts once as
      not found and once as false). One line per file, then
      "T9 3G bursts: found F/N, false X".
  ale3g_score.py noise DETECT MAKE_ALE_WAV WORK [--mins 30]
      white noise alone (make_ale_wav --pad, seed 99): "noise: X bursts in M min".
  ale3g_score.py files DETECT DIR
      every WAV under DIR (e.g. the T1 2G ALE vectors): "files: X bursts in N files (M min)".
  ale3g_score.py decode DECODE DIR [--truth tests/ale3g_truth.json] [--proofs OUT.json]
      ale3g-decode on each T9 file. A truth burst is decoded when a decode line of its type
      starts within the tolerance and its verdict is "pass" (every check passed; for BW2,
      every packet's CRC-32). One line per file, then
      "T9 3G decoded: pass P/N, partial Q, check failed F, no check C, not decoded D;
       BW2 packets X/Y". --proofs writes the decoded text per file in the proofs inbox shape
      (tools/proofs_report.py); the on-air recordings get counts only, never their contents.

Exit 0 when the scoring ran (whatever it found), 1 when a file could not be read or a truth
file is missing from DIR.
"""
import argparse
import hashlib
import json
import subprocess
import sys
import wave
from pathlib import Path

HERE = Path(__file__).resolve().parent


def detect(exe, wav):
    r = subprocess.run([str(exe), str(wav)], capture_output=True, text=True, timeout=1800)
    if r.returncode:
        raise RuntimeError(f"ale3g-detect exit {r.returncode}")
    return [json.loads(line) for line in r.stdout.splitlines() if line.strip()]


def minutes(wav):
    with wave.open(str(wav)) as w:
        return w.getnframes() / w.getframerate() / 60


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def t9(a):
    truth = json.loads(Path(a.truth).read_text())
    tol = truth["start_tolerance_s"]
    by_hash = {sha256(p): p for p in Path(a.dir).iterdir() if p.is_file() and p.suffix.lower() == ".wav"}
    found = total = false = 0
    bad = False
    print(f"{'file':44s} {'bursts':>6s} {'found':>5s} {'false':>5s}  detected")
    for f in truth["files"]:
        total += len(f["bursts"])
        p = by_hash.get(f["sha256"])
        if p is None:
            print(f"{f['label']:44s} {len(f['bursts']):6d}   not in the set")
            bad = True
            continue
        got = detect(a.detect, p)
        used = set()
        n = 0
        for typ, start in f["bursts"]:
            for i, d in enumerate(got):
                if i not in used and d["mode"] == typ and abs(d["start_s"] - start) <= tol:
                    used.add(i)
                    n += 1
                    break
        x = len(got) - len(used)
        found += n
        false += x
        types = " ".join(d["mode"] for d in got)
        print(f"{f['label']:44s} {len(f['bursts']):6d} {n:5d} {x:5d}  {types}")
    print(f"T9 3G bursts: found {found}/{total}, false {false}")
    return 1 if bad else 0


def summary(d):
    """One line of decoded text for a passing burst (test files only)."""
    m, p = d["mode"], d.get("pdu", {})
    if m == "BW5":
        t = f"{p['protocol']} {p['type']} from {p['src']} to {p['dest']}"
        return t + (f", {p['traffic']}" if "traffic" in p else "") + (f", {p['reason']}" if "reason" in p else "")
    if m == "BW1":
        return f"{p.get('pdu')} " + ", ".join(f"{k} {v}" for k, v in p.items() if k != "pdu")
    if m == "BW2":
        ok = [x for x in p["packets"] if x["crc"] == "pass"]
        return f"HDL_DATA, {len(ok)} of {p['num_packets']} packets pass their CRC-32 (233 bytes each)"
    if m == "BW3":
        return f"LDL_DATA, {p['n']} bytes, {p['packet']} packet, CRC-32 passes"
    return m


def decode(a):
    truth = json.loads(Path(a.truth).read_text())
    tol = truth["start_tolerance_s"]
    by_hash = {sha256(p): p for p in Path(a.dir).iterdir() if p.is_file() and p.suffix.lower() == ".wav"}
    kinds = ["pass", "partial", "fail", "no_check", "not_decoded"]
    tot = {k: 0 for k in kinds}
    total = pk_ok = pk_all = 0
    bad = False
    items = []
    print(f"{'file':44s} {'bursts':>6s} {'pass':>4s} {'part':>4s} {'fail':>4s} {'nochk':>5s} {'notdec':>6s}  verdicts")
    for f in truth["files"]:
        total += len(f["bursts"])
        p = by_hash.get(f["sha256"])
        if p is None:
            print(f"{f['label']:44s} {len(f['bursts']):6d}   not in the set")
            bad = True
            continue
        r = subprocess.run([str(a.decode), str(p)], capture_output=True, text=True, timeout=1800)
        if r.returncode:
            raise RuntimeError(f"ale3g-decode exit {r.returncode}")
        got = [json.loads(line) for line in r.stdout.splitlines() if line.strip()]
        used, row, verdicts, texts = set(), {k: 0 for k in kinds}, [], []
        for typ, start in f["bursts"]:
            v = "not_decoded"
            for i, d in enumerate(got):
                if i not in used and d["mode"] == typ and abs(d["start_s"] - start) <= tol:
                    used.add(i)
                    v = d["verdict"]
                    if typ == "BW2":
                        pk_ok += d["crc_pass"]
                        pk_all += d["crc_total"]
                    if v == "pass" or (v == "partial" and typ == "BW2"):
                        texts.append(summary(d))
                    break
            row[v] += 1
            verdicts.append(f"{typ}:{v}")
        for k in kinds:
            tot[k] += row[k]
        print(f"{f['label']:44s} {len(f['bursts']):6d} {row['pass']:4d} {row['partial']:4d} {row['fail']:4d} "
              f"{row['no_check']:5d} {row['not_decoded']:6d}  {' '.join(verdicts)}")
        onair = f["label"].startswith("On-air")
        status = "pass" if row["pass"] == len(f["bursts"]) else "partial" if row["pass"] + row["partial"] else "none"
        items.append({"name": f["label"], "mode": " ".join(t for t, _ in f["bursts"]), "status": status,
                      "decoded": (f"{row['pass']} of {len(f['bursts'])} bursts decoded with every check passing"
                                  + ("" if onair else (": " + "; ".join(texts) if texts else ""))),
                      "detail": ("On-air recording: counts only, no contents. " if onair else "")
                                + " ".join(verdicts)})
    print(f"T9 3G decoded: pass {tot['pass']}/{total}, partial {tot['partial']}, check failed {tot['fail']}, "
          f"no check {tot['no_check']}, not decoded {tot['not_decoded']}; BW2 packets {pk_ok}/{pk_all}")
    if a.proofs:
        out = {"id": "T9", "order": 90, "title": "T9: 3G ALE (STANAG 4538) bursts",
               "what": "The 12 T9 recordings: 39 bursts of BW1 to BW6.",
               "decoder": "build/ale3g-decode (docs/ale3g.md)",
               "note": "A burst is decoded only when its CRC (or the standard's own check) passes.",
               "items": items}
        Path(a.proofs).parent.mkdir(parents=True, exist_ok=True)
        Path(a.proofs).write_text(json.dumps(out, indent=1) + "\n")
    return 1 if bad else 0


def noise(a):
    w = Path(a.work)
    w.mkdir(parents=True, exist_ok=True)
    wav = w / f"noise_{a.mins}m.wav"
    r = subprocess.run([str(a.make), "--pad", str(a.mins * 60), str(wav), "0", "0", "99"],
                       capture_output=True, text=True)
    if r.returncode:
        print(f"make_ale_wav exit {r.returncode}", file=sys.stderr)
        return 1
    got = detect(a.detect, wav)
    print(f"noise: {len(got)} bursts in {minutes(wav):.1f} min")
    return 0


def files(a):
    wavs = sorted(p for p in Path(a.dir).rglob("*") if p.is_file() and p.suffix.lower() == ".wav")
    n = sum(len(detect(a.detect, p)) for p in wavs)
    print(f"files: {n} bursts in {len(wavs)} files ({sum(minutes(p) for p in wavs):.1f} min)")
    return 0


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("t9")
    p.add_argument("detect")
    p.add_argument("dir")
    p.add_argument("--truth", default=str(HERE / "ale3g_truth.json"))
    p = sub.add_parser("noise")
    p.add_argument("detect")
    p.add_argument("make")
    p.add_argument("work")
    p.add_argument("--mins", type=int, default=30)
    p = sub.add_parser("decode")
    p.add_argument("decode")
    p.add_argument("dir")
    p.add_argument("--truth", default=str(HERE / "ale3g_truth.json"))
    p.add_argument("--proofs")
    p = sub.add_parser("files")
    p.add_argument("detect")
    p.add_argument("dir")
    a = ap.parse_args()
    try:
        return {"t9": t9, "noise": noise, "files": files, "decode": decode}[a.cmd](a)
    except (RuntimeError, OSError, wave.Error) as e:
        print(f"ale3g_score: {type(e).__name__}: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
