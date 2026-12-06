#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Pull the test sets kept outside this repo into local/testdata/ and check their sha256.

  fetch_testdata.py [--dest local/testdata] [--sets T5,T7,T8,T9,T13] [--check] [--offline]
                    [--modem ~/pennington_m110a_demod] [--nas //192.168.5.111/uror]
                    [--cred ~/.smbcredentials] [--via HOST]

The sets (docs/integration-plan.md, "Test files we hold"):
  T5   110D Appendix D interop set   copied from the modem repo's excluded_from_git/ (read only)
  T7   Harris RT-1694D MELP voice    copied from the modem repo's excluded_from_git/ (read only)
  T8   110B Appendix C recordings    from uror groupsio/DVdevelopment/, checked against the
                                     MANIFEST.tsv kept beside them there
  T9   3G ALE bursts                 from uror groupsio/MARS-S4538-3G-ALE/ (one zip, checked
                                     against MANIFEST.tsv there, then unpacked)
  T13  Signalogic MELPe samples      located in ~/.local/share/greybeard-ale/testdata/signalogic,
                                     never copied: their page gives no right to copy

Each set lands in DEST/<ID>/ with a SHA256SUMS file beside it. For a set whose source has no
hash list (T5, T7, T13) SHA256SUMS is written the first time the set is seen, and every
later run checks the source and the copy against it, so a changed source file is caught.
For T8 and T9 the hashes come from uror's MANIFEST.tsv each run. Nothing here goes into git:
local/ is ignored, and the sets hold private and third-party material.

--via HOST (or GALE_TESTDATA_VIA) pulls every source through HOST over ssh, for a machine
that holds neither the modem repo's excluded_from_git/ nor uror's credentials (munin pulls
through saga): T5 and T7 are copied with rsync from HOST's modem repo into DEST/.via/ and
checked as above, and smbclient runs on HOST with HOST's credential file, which never leaves
it. --modem and --cred then name paths on HOST (relative paths from its home directory).

--check verifies what is already in DEST and fetches nothing. --offline skips the uror sets
(reported as "not fetched"). Prints one line per set. Exit 0 when every set asked for is
present and matches, 1 otherwise.
"""
import argparse
import csv
import hashlib
import io
import os
import shlex
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SIGNALOGIC = Path(os.path.expanduser("~/.local/share/greybeard-ale/testdata/signalogic"))
UROR_SETS = {
    "T8": {"base": "groupsio/DVdevelopment", "folder": "MS110B Appendix C wavform .wav files depository",
           "pick": lambda name: name.lower().endswith(".wav")},
    "T9": {"base": "groupsio/MARS-S4538-3G-ALE", "folder": "S4538 .wav files",
           "pick": lambda name: name == "3G_ALE_wav_files.zip", "unzip": True},
}
ALL = ["T5", "T7", "T8", "T9", "T13"]


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def read_sums(p):
    sums = {}
    if p.exists():
        for line in p.read_text().splitlines():
            if line.strip():
                h, name = line.split("  ", 1)
                sums[name] = h
    return sums


def write_sums(p, sums):
    tmp = p.with_suffix(".tmp")
    tmp.write_text("".join(f"{h}  {n}\n" for n, h in sorted(sums.items())))
    os.replace(tmp, p)


def local_files(src, pattern):
    """Paths of the set's files under src, relative to it (no hidden files or folders)."""
    out = []
    for f in src.rglob("*"):
        rel = f.relative_to(src)
        if f.is_file() and not any(x.startswith(".") for x in rel.parts) and pattern(f.name):
            out.append(str(rel))
    return sorted(out)


def fetch_local(sid, src, dest, pattern, check, copy=True):
    """A set from a local folder: copy it (unless copy is False) and check it against SHA256SUMS."""
    d = dest / sid
    sums_p = d / "SHA256SUMS"
    sums = read_sums(sums_p)
    if check:
        if not sums:
            return "missing", "no SHA256SUMS yet: run without --check"
        root = d if copy else Path((d / "LOCATION").read_text().strip())
        bad = [n for n, h in sums.items() if not (root / n).is_file() or sha256(root / n) != h]
        return ("MISMATCH", f"{len(bad)} file(s) differ: {', '.join(bad[:3])}") if bad else ("ok", f"{len(sums)} files")
    if not src.is_dir():
        return "missing", f"source not found: {src}"
    names = local_files(src, pattern)
    if not names:
        return "missing", f"no files in {src}"
    d.mkdir(parents=True, exist_ok=True)
    if not copy:
        (d / "LOCATION").write_text(str(src) + "\n")
    new = {n: sha256(src / n) for n in names}
    if sums:
        changed = [n for n in names if n in sums and sums[n] != new[n]]
        gone = [n for n in sums if n not in new]
        if changed or gone:
            return "MISMATCH", f"source differs from SHA256SUMS: {len(changed)} changed, {len(gone)} gone"
    added = [n for n in names if n not in sums]
    if copy:
        for n in names:
            if not (d / n).is_file() or sha256(d / n) != new[n]:
                (d / n).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(src / n, d / n)
                if sha256(d / n) != new[n]:
                    return "MISMATCH", f"{n}: copy does not match its source"
    sums.update(new)
    write_sums(sums_p, sums)
    return "ok", f"{len(names)} files" + (f", {len(added)} newly recorded in SHA256SUMS" if added else "")


def smb(a, commands, binary=False):
    cmd = ["smbclient", a.nas, "-A", a.cred, "-c", commands]
    if a.via:  # on HOST, with HOST's credential file; -E keeps stdout for the file itself
        cmd = ["ssh", "-o", "BatchMode=yes", a.via, shlex.join(cmd[:-2] + ["-E"] + cmd[-2:])]
    r = subprocess.run(cmd, capture_output=True, text=not binary)
    if r.returncode != 0:
        err = r.stderr or r.stdout
        err = err.decode(errors="replace") if binary else err
        raise RuntimeError(f"smbclient failed ({r.returncode}): {err.strip()[:200]}")
    return r.stdout


def smb_get(a, remote_dir, name, local):
    """Fetch one file. smbclient takes \\ separators; names here hold spaces, never quotes."""
    rd = remote_dir.replace("/", "\\")
    if a.via:
        tmp = local.with_name(local.name + ".part")
        tmp.write_bytes(smb(a, f'cd "{rd}"; get "{name}" -', binary=True))
        os.replace(tmp, local)
        return
    smb(a, f'cd "{rd}"; lcd "{local.parent}"; get "{name}" "{local.name}"')


def via_mirror(a, src, dest, sid):
    """With --via, copy HOST:src/ into DEST/.via/<sid>/ and return that folder."""
    if not a.via:
        return src
    m = dest / ".via" / sid
    m.mkdir(parents=True, exist_ok=True)
    r = subprocess.run(["rsync", "-a", "--delete", "-e", "ssh -o BatchMode=yes", f"{a.via}:{src}/", f"{m}/"],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"rsync from {a.via} failed ({r.returncode}): {r.stderr.strip()[:200]}")
    return m


def fetch_uror(sid, a, dest, check):
    spec = UROR_SETS[sid]
    d = dest / sid
    raw = d / "raw"
    if check:
        sums = read_sums(d / "SHA256SUMS")
        if not sums:
            return "missing", "not fetched yet"
        bad = [n for n, h in sums.items() if not (raw / n).is_file() or sha256(raw / n) != h]
        return ("MISMATCH", f"{len(bad)} file(s) differ") if bad else ("ok", f"{len(sums)} files")
    if a.offline:
        return ("ok", "offline; kept from an earlier fetch") if (d / "SHA256SUMS").exists() else ("missing", "not fetched (--offline)")
    raw.mkdir(parents=True, exist_ok=True)
    man = raw / ".MANIFEST.tsv"
    smb_get(a, spec["base"], "MANIFEST.tsv", man)
    rows = [r for r in csv.DictReader(io.StringIO(man.read_text(encoding="utf-8")), delimiter="\t")
            if r["folder_path"] == spec["folder"] and spec["pick"](r["file_name"])]
    man.unlink()
    if not rows:
        return "missing", "no matching rows in uror's MANIFEST.tsv"
    sums = {}
    for r in rows:
        name, want = r["file_name"], r["sha256"].strip().lower()
        if "/" in name or "\\" in name or name.startswith("."):
            return "MISMATCH", f"refusing manifest name {name!r}"
        p = raw / name
        if not p.is_file() or sha256(p) != want:
            smb_get(a, f"{spec['base']}/{spec['folder']}", name, p)
        if sha256(p) != want:
            return "MISMATCH", f"{name}: sha256 differs from uror's MANIFEST.tsv"
        sums[name] = want
        if spec.get("unzip"):
            out = d / "files"
            out.mkdir(exist_ok=True)
            with zipfile.ZipFile(p) as z:
                for m in z.infolist():
                    parts = Path(m.filename).parts
                    if m.is_dir() or m.filename.startswith("/") or ".." in parts:
                        continue
                    target = out / Path(*parts)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with z.open(m) as fi, open(target, "wb") as fo:
                        shutil.copyfileobj(fi, fo)
    write_sums(d / "SHA256SUMS", sums)
    return "ok", f"{len(sums)} file(s) match uror's MANIFEST.tsv"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dest", default=str(ROOT / "local" / "testdata"))
    ap.add_argument("--sets", default=",".join(ALL))
    ap.add_argument("--check", action="store_true", help="verify DEST only; fetch nothing")
    ap.add_argument("--offline", action="store_true", help="skip the sets on uror")
    ap.add_argument("--modem", help="the modem repo (default ~/pennington_m110a_demod)")
    ap.add_argument("--signalogic", default=str(SIGNALOGIC))
    ap.add_argument("--nas", default="//192.168.5.111/uror")
    ap.add_argument("--cred", help="smbclient credential file (default ~/.smbcredentials)")
    ap.add_argument("--via", default=os.environ.get("GALE_TESTDATA_VIA", ""),
                    help="pull every source through this ssh host (paths are on that host)")
    a = ap.parse_args()
    home = "" if a.via else "~/"  # through ssh, relative paths start in HOST's home directory
    a.modem = a.modem or os.path.expanduser(home + "pennington_m110a_demod")
    a.cred = a.cred or os.path.expanduser(home + ".smbcredentials")
    dest = Path(a.dest)
    dest.mkdir(parents=True, exist_ok=True)
    ex = Path(a.modem) / "excluded_from_git"
    wav = lambda n: n.lower().endswith(".wav")  # noqa: E731
    bad = 0
    for sid in [s.strip().upper() for s in a.sets.split(",") if s.strip()]:
        try:
            if sid == "T5":
                src = ex / "interop-110D-AppD-2026-09-08"
                st, msg = fetch_local(sid, src if a.check else via_mirror(a, src, dest, sid), dest,
                                      lambda n: wav(n) or n == "README.md", a.check)
            elif sid == "T7":
                src = ex / "harris-melpe-wavs"
                st, msg = fetch_local(sid, src if a.check else via_mirror(a, src, dest, sid), dest, wav, a.check)
            elif sid == "T13":
                st, msg = fetch_local(sid, Path(a.signalogic), dest, lambda n: True, a.check, copy=False)
                if st == "ok":
                    msg += ", located, not copied"
            elif sid in UROR_SETS:
                st, msg = fetch_uror(sid, a, dest, a.check)
            else:
                st, msg = "missing", "unknown set"
        except (OSError, RuntimeError, zipfile.BadZipFile) as e:
            st, msg = "missing", str(e)[:200]
        bad += st != "ok"
        print(f"{sid:4s} {st:9s} {msg}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
