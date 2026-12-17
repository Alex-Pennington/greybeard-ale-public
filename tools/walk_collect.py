#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""walk_collect: gather a user hardware walk's output into one run directory, and check one (docs/user-hardware-walks.md).

  python3 -I tools/walk_collect.py [--t0 [DIR]] [--m4 [DIR]]... [--export FILE]... [--out-root DIR]
  python3 -I tools/walk_collect.py --check DIR [--against REF]

Collect copies the tools' own output files, unedited, into results/hardware-walks/<hardware-slug>/<run>/ in this
checkout, and writes manifest.json and SHA256SUMS beside them. The participant chooses which outputs to collect, by
flag; every value in the manifest is read from this machine or from those files, and nothing is typed in.

  --t0 [DIR]     tools/agent_walk.py t0's summary: DIR/last.json (its tier must be T0) and DIR/last.txt.
                 DIR defaults to local/test-results/T0, the tool's fixed summary directory. Copied to t0/.
  --m4 [DIR]     a scripts/m4_measure.sh report directory: m4-report.json and m4-report.txt from a full run, or
                 step0-pc.json and step0-pc.txt from --pc --out DIR (--pc writes no file without --out). Only
                 those four names are copied, never the run's logs or bundle. Without DIR, the newest full-run
                 report under local/m4/reports/ by its own when_utc. Repeatable. Copied to m4/<DIR's name>/.
  --export FILE  tools/station_char.py's public export, from export LABEL --public --out DIR: LABEL-YYYYMMDDTHHMMZ.json
                 with call null. It must validate against templates/station-characterization/export.schema.json.
                 A private export (a call in it) and the private instance (--private-root's profile.json and
                 results.json) are refused: the instance lives outside the repo by design. Repeatable. Copied to
                 export/.
  --out-root DIR where the run goes instead of results/hardware-walks/ (the tests use it).

<run> is the collection's UTC minute, YYYYMMDDTHHMMZ, the form the export's name uses. An existing run directory is
refused, never overwritten: a new run is a new directory. An audio, I/Q or capture file (by extension or by its
first bytes) is refused, as the project keeps recordings out of every submission.

The hardware slug is built from what the machine reports, never typed: the board (the collected m4 reports'
host.cpu.board, else /proc/device-tree/model, else DMI's sys_vendor and product_name), the CPU model (the reports'
host.cpu.model, else lscpu and /proc/cpuinfo as tools/m4_measure.py reads them) and the architecture (the reports',
else uname). Lowercase, [a-z0-9-], at most 64 characters: a longer one is cut at a hyphen and ends in 8 hex of the
full slug's sha256. With no board and no CPU name it is unidentified-<arch>, and the manifest says so. No output a
participant can produce today names the radio, so the radio is not in the slug; the manifest says that too.

manifest.json holds: the collector and its version; the run and the collection time; the slug and each field it was
built from with its source; the kernel, the OS (/etc/os-release PRETTY_NAME) and Python; this checkout's commit
(git rev-parse HEAD) and whether tracked files differ from it (git status, before the run is written); and per tool
its files, its result and the exit code that result implies, each read from the tool's own output.
SHA256SUMS has one line per file in the run but itself, in sha256sum's format: sha256sum -c SHA256SUMS checks it.

--check DIR runs the page's intake checks on a run directory: DIR is <slug>/<run> and matches its manifest; it
holds only regular .json and .txt files besides SHA256SUMS, and no symlink; SHA256SUMS lists every file and each
matches; the manifest's commit is a commit of this repository; each .json parses; a station_char export validates
against export.schema.json (by station_char's own validator) with call null; no private instance file; no audio,
I/Q or capture file. --against REF also checks that the change from REF to HEAD only adds files under DIR.
Exit 0 every check passes, 1 a check failed, 2 refused (nothing written) or a bad command line.
"""
import argparse
import datetime
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))  # python3 -I leaves the script's directory off sys.path
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import m4_measure  # noqa: E402  (its CPU and board readers, so the slug reads the machine as the reports do)
import station_char  # noqa: E402  (its export validator)

REPO = os.path.dirname(HERE)
COLLECTOR_VERSION = 1
MANIFEST_VERSION = 1
OUT_ROOT = os.path.join(REPO, "results", "hardware-walks")
T0_DIR = os.path.join(REPO, "local", "test-results", "T0")
M4_REPORTS = os.path.join(REPO, "local", "m4", "reports")
M4_FILES = ("m4-report.json", "m4-report.txt", "step0-pc.json", "step0-pc.txt")
RUN_RE = re.compile(r"^\d{8}T\d{4}Z$")
SLUG_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
SLUG_MAX = 64
EXPORT_NAME_RE = re.compile(r"^[a-z][a-z0-9-]{1,31}-\d{8}T\d{4}Z\.json$")
ALLOWED_EXT = (".json", ".txt")
PRIVATE_NAMES = ("profile.json", "results.json")
# audio, I/Q and sample files: never in a submission (CLAUDE.md, Hosts and recordings)
AUDIO_EXT = (".wav", ".wave", ".flac", ".raw", ".iq", ".npy", ".npz", ".cs8", ".cs16", ".cf32", ".cu8", ".cs32",
             ".cfile", ".c64", ".s16", ".s8", ".u8", ".pcm", ".au", ".aif", ".aiff", ".ogg", ".oga", ".opus", ".mp3",
             ".m4a", ".sigmf-data", ".sdriq", ".bin", ".dat")
AUDIO_MAGIC = ((b"RIFF", "RIFF (WAV)"), (b"fLaC", "FLAC"), (b"\x93NUMPY", "numpy samples"), (b"OggS", "Ogg"),
               (b"ID3", "MP3"), (b"FORM", "AIFF"), (b".snd", "Sun audio"), (b"PK\x03\x04", "zip (npz)"))
# DMI strings a firmware leaves unset
DMI_JUNK = {"", "to be filled by o.e.m.", "system product name", "system manufacturer", "default string",
            "not applicable", "not specified", "none", "o.e.m.", "oem", "unknown", "x.x", "type1productconfigid"}
SLUG_DROP = {"r", "tm", "cpu", "processor", "inc", "corporation", "corp", "ltd", "co", "with"}
SUMS = "SHA256SUMS"
MANIFEST = "manifest.json"


class Refused(Exception):
    pass


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def read(path):
    return m4_measure.read(path)


def audio_reason(path):
    """Why path is an audio, I/Q or capture file, or None."""
    name = os.path.basename(path).lower()
    for ext in AUDIO_EXT:
        if name.endswith(ext):
            return f"its name ends in {ext}"
    try:
        with open(path, "rb") as f:
            head = f.read(8)
    except OSError:
        return None
    for magic, what in AUDIO_MAGIC:
        if head.startswith(magic):
            return f"it starts as a {what} file"
    return None


# ---------------------------------------------------------------- the checkout

def git(*args):
    try:
        p = subprocess.run(["git", "-C", REPO, *args], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    return p


def checkout_state():
    """{"commit": HEAD's full sha or None, "dirty": tracked files differ from it (results/hardware-walks aside)}."""
    p = git("rev-parse", "HEAD")
    sha = p.stdout.strip() if p and p.returncode == 0 else None
    s = git("status", "--porcelain", "--untracked-files=no", "--", ".", ":(exclude)results/hardware-walks")
    dirty = bool(s.stdout.strip()) if s and s.returncode == 0 else None
    return {"commit": sha, "dirty": dirty}


def is_commit(sha):
    if not isinstance(sha, str) or not re.fullmatch(r"[0-9a-f]{40}", sha):
        return False
    p = git("cat-file", "-e", f"{sha}^{{commit}}")
    return bool(p) and p.returncode == 0


# ---------------------------------------------------------------- the hardware slug

def dmi_board(root="/sys/class/dmi/id"):
    """The DMI maker and product, without the strings an unset firmware carries, or None."""
    parts = []
    for key in ("sys_vendor", "product_name"):
        v = read(os.path.join(root, key)).strip()
        if v.lower() not in DMI_JUNK:
            parts.append(v)
    return " ".join(parts) or None


def live_hardware(dt_model="/proc/device-tree/model", dmi_root="/sys/class/dmi/id"):
    """{field: (value, source)} read from this machine as tools/m4_measure.py reads it, DMI added for the board."""
    out = {}
    board = m4_measure.board_model(dt_model)
    if board:
        out["board"] = (board, dt_model)
    else:
        board = dmi_board(dmi_root)
        if board:
            out["board"] = (board, f"{dmi_root}/sys_vendor, product_name")
    cpu = m4_measure.cpu_facts(m4_measure.sh(["lscpu"]), read("/proc/cpuinfo"),
                               read("/sys/devices/system/cpu/cpu0/cpufreq/cpuinfo_max_freq"))
    model = m4_measure.cpu_name(cpu.get("model"))
    if model:
        out["cpu_model"] = (model, "lscpu, /proc/cpuinfo")
    out["arch"] = (cpu.get("arch") or os.uname().machine, "lscpu" if cpu.get("arch") else "uname")
    return out


def report_hardware(reports):
    """{field: (value, source)} from the collected m4 reports' host.cpu, in the order given."""
    out = {}
    for rel, doc in reports:
        cpu = (doc.get("host") or {}).get("cpu") or {}
        for field, key in (("board", "board"), ("cpu_model", "model"), ("arch", "arch")):
            v = cpu.get(key)
            if field == "cpu_model":
                v = m4_measure.cpu_name(v)
            if v and field not in out:
                out[field] = (v, f"{rel} host.cpu.{key}")
    return out


def slug_part(text):
    text = text.lower().replace("®", " ").replace("™", " ")
    words = [w for w in re.split(r"[^a-z0-9]+", text) if w and w not in SLUG_DROP]
    return words


def make_slug(board, cpu_model, arch):
    """The hardware slug from the board, CPU model and architecture (any may be None). Deterministic."""
    words = slug_part(board or "")
    # a maker the board and the CPU both name reads once; numbers always stay
    words += [w for w in slug_part(cpu_model or "") if not (w.isalpha() and w in words)]
    identified = bool(words)
    if not identified:
        words = ["unidentified"]
    words += slug_part(arch or "unknown-arch")
    slug = "-".join(words)
    if len(slug) > SLUG_MAX:
        tag = hashlib.sha256(slug.encode()).hexdigest()[:8]
        cut = slug[:SLUG_MAX - len(tag) - 1]
        cut = cut[:cut.rfind("-")] if "-" in cut else cut
        slug = f"{cut.strip('-')}-{tag}"
    return slug, identified


def hardware(reports, live=None):
    """The manifest's hardware block and the slug: the reports' fields first, this machine's for what they lack."""
    fields = report_hardware(reports)
    for k, v in (live if live is not None else live_hardware()).items():
        fields.setdefault(k, v)
    get = lambda k: fields.get(k, (None, None))  # noqa: E731
    slug, identified = make_slug(get("board")[0], get("cpu_model")[0], get("arch")[0])
    block = {}
    for k in ("board", "cpu_model", "arch"):
        block[k], block[k + "_from"] = get(k)
    block["radio"] = None
    block["radio_why"] = "no output a participant can produce today names the radio"
    block["slug_note"] = None if identified else "neither the board nor the CPU could be read: the slug is the architecture only"
    return slug, block


# ---------------------------------------------------------------- the sources

def plan_t0(d):
    j = os.path.join(d, "last.json")
    if not os.path.isfile(j):
        raise Refused(f"--t0: {j} does not exist; run python3 tools/agent_walk.py t0 first")
    try:
        s = load_json(j)
    except (OSError, ValueError) as e:
        raise Refused(f"--t0: {j} does not parse: {e}")
    if s.get("tier") != "T0":
        raise Refused(f"--t0: {j} is tier {s.get('tier')!r}, not T0")
    files = [(j, "t0/last.json")]
    t = os.path.join(d, "last.txt")
    if os.path.isfile(t):
        files.append((t, "t0/last.txt"))
    result = s.get("result")
    entry = {"tool": "tools/agent_walk.py t0", "files": [r for _, r in files], "suite": s.get("suite"),
             "run_id": s.get("run_id"), "ended": s.get("ended"), "result": result,
             "exit": {"pass": 0, "fail": 1}.get(result), "exit_from": "last.json result (its header: exit 0 pass, 1 fail)",
             "commit": ((s.get("versions") or {}).get("commits") or {}).get("runner")}
    return files, entry, None


def newest_m4_report(root=M4_REPORTS):
    best = None
    for name in sorted(os.listdir(root)) if os.path.isdir(root) else []:
        j = os.path.join(root, name, "m4-report.json")
        try:
            when = load_json(j).get("when_utc") or ""
        except (OSError, ValueError):
            continue
        if best is None or when > best[0]:
            best = (when, os.path.join(root, name))
    if best is None:
        raise Refused(f"--m4: no m4-report.json under {root}; give the report directory (--pc writes one only with --out)")
    return best[1]


def plan_m4(d):
    if not os.path.isdir(d):
        raise Refused(f"--m4: {d} is not a directory")
    present = [n for n in M4_FILES if os.path.isfile(os.path.join(d, n))]
    jsons = [n for n in present if n.endswith(".json")]
    if not jsons:
        raise Refused(f"--m4: {d} holds neither m4-report.json nor step0-pc.json")
    sub = "m4/" + os.path.basename(os.path.normpath(d))
    files = [(os.path.join(d, n), f"{sub}/{n}") for n in present]
    entries, reports = [], []
    for n in jsons:
        path, rel = os.path.join(d, n), f"{sub}/{n}"
        try:
            rep = load_json(path)
        except (OSError, ValueError) as e:
            raise Refused(f"--m4: {path} does not parse: {e}")
        reports.append((rel, rep))
        overall = rep.get("overall")
        step0 = n.startswith("step0")
        entries.append({
            "tool": "scripts/m4_measure.sh --pc" if step0 else
                    ("scripts/m4_measure.sh --modems-only" if rep.get("kind") == "modems-live" else "scripts/m4_measure.sh"),
            "files": [r for p, r in files if os.path.basename(p).split(".")[0] == n.split(".")[0]],
            "when_utc": rep.get("when_utc"), "result": overall,
            "exit": None if overall is None else (1 if overall == "FAIL" else 0),
            "exit_from": f"{n} overall (exit 1 only on FAIL)" if overall is not None else
                         f"{n} has no overall: its finish step did not run"})
    return files, entries, reports


def plan_export(path):
    name = os.path.basename(path)
    if name in PRIVATE_NAMES:
        raise Refused(f"--export: {name} is the station's private instance; collect the public export "
                      "(station_char.py export LABEL --public --out DIR) instead")
    if not EXPORT_NAME_RE.match(name):
        raise Refused(f"--export: {name} is not named LABEL-YYYYMMDDTHHMMZ.json, as export --public names it")
    try:
        doc = load_json(path)
    except (OSError, ValueError) as e:
        raise Refused(f"--export: {path} does not parse: {e}")
    errs = export_errors(doc)
    if errs:
        raise Refused(f"--export: {name}: " + "; ".join(errs))
    counts = {}
    for r in doc["rows"]:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    rel = f"export/{name}"
    entry = {"tool": "tools/station_char.py export --public", "files": [rel], "label": doc["label"],
             "generated_utc": doc["generated_utc"], "template_version": doc["template_version"],
             "rows": dict(sorted(counts.items())), "result": None, "exit": 0,
             "exit_from": "the file exists: export writes it only after it validates"}
    return [(path, rel)], entry


def export_errors(doc):
    errs = station_char.validate(doc, station_char.template("export.schema.json"))
    if not errs and doc.get("call") is not None:
        errs.append("call is not null: this is the private export; use export LABEL --public")
    return errs


def os_name():
    for line in read("/etc/os-release").splitlines():
        if line.startswith("PRETTY_NAME="):
            return line.split("=", 1)[1].strip().strip('"')
    return None


# ---------------------------------------------------------------- collect

def collect(t0=None, m4=(), exports=(), out_root=OUT_ROOT, now=None, live=None, out=print):
    files, tools, reports = [], [], []
    if t0:
        f, e, _ = plan_t0(t0)
        files += f
        tools.append(e)
    for d in m4:
        f, es, reps = plan_m4(d)
        files += f
        tools += es
        reports += reps
    for p in exports:
        f, e = plan_export(p)
        files += f
        tools.append(e)
    if not files:
        raise Refused("nothing to collect: give --t0, --m4 or --export")
    rels = [r for _, r in files]
    if len(set(rels)) != len(rels):
        raise Refused("two sources give the same file name in the run: " + ", ".join(sorted({r for r in rels if rels.count(r) > 1})))
    for src, _ in files:
        why = audio_reason(src)
        if why:
            raise Refused(f"{src} looks like an audio, I/Q or capture file ({why}); recordings stay out of a submission")
    now = now or datetime.datetime.now(datetime.timezone.utc)
    run = now.strftime("%Y%m%dT%H%MZ")
    slug, hw = hardware(reports, live)
    state = checkout_state()
    run_dir = os.path.join(out_root, slug, run)
    os.makedirs(os.path.dirname(run_dir), exist_ok=True)
    try:
        os.mkdir(run_dir)
    except FileExistsError:
        raise Refused(f"{run_dir} exists; a new run is a new directory, nothing was overwritten")
    try:
        sums = []
        for src, rel in files:
            dst = os.path.join(run_dir, rel)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            before = sha256(src)
            shutil.copyfile(src, dst)
            if sha256(dst) != before:
                raise Refused(f"{src} changed while it was copied")
            sums.append((before, rel))
        manifest = {"manifest_version": MANIFEST_VERSION,
                    "collector": {"tool": "tools/walk_collect.py", "version": COLLECTOR_VERSION},
                    "run": run, "collected_utc": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "hardware_slug": slug, "hardware": hw,
                    "machine": {"kernel": os.uname().release, "os": os_name(), "python": platform.python_version()},
                    "checkout": state, "tools": tools}
        with open(os.path.join(run_dir, MANIFEST), "x", encoding="utf-8") as f:
            json.dump(manifest, f, indent=1, ensure_ascii=False)
            f.write("\n")
        sums.append((sha256(os.path.join(run_dir, MANIFEST)), MANIFEST))
        with open(os.path.join(run_dir, SUMS), "x", encoding="utf-8") as f:
            f.writelines(f"{h}  {rel}\n" for h, rel in sorted(sums, key=lambda x: x[1]))
    except BaseException:
        shutil.rmtree(run_dir, ignore_errors=True)   # only the directory this run made
        raise
    out(run_dir)
    for _, rel in sorted(sums, key=lambda x: x[1]):
        out(f"  {rel}")
    if state["dirty"]:
        out("note: tracked files differ from the commit; the manifest records dirty: true")
    return run_dir


# ---------------------------------------------------------------- check

def check(d, against=None, out=print):
    """The intake checks on run directory d. Returns the number of failures."""
    fails = []

    def res(ok, what):
        out(("ok   " if ok else "FAIL ") + what)
        if not ok:
            fails.append(what)
        return ok

    d = os.path.abspath(d)
    if not os.path.isdir(d):
        res(False, f"{d} is a directory")
        return 1
    run, slug = os.path.basename(d), os.path.basename(os.path.dirname(d))
    res(bool(RUN_RE.match(run)), f"the run directory's name {run} is YYYYMMDDTHHMMZ")
    res(bool(SLUG_RE.match(slug)) and len(slug) <= SLUG_MAX, f"its parent {slug} is a hardware slug ([a-z0-9-], at most {SLUG_MAX})")

    found, odd = [], []
    for root, dirs, names in os.walk(d):
        for n in dirs + names:
            p = os.path.join(root, n)
            rel = os.path.relpath(p, d)
            if os.path.islink(p):
                odd.append(f"{rel} is a symlink")
            elif n in names and not os.path.isfile(p):
                odd.append(f"{rel} is not a regular file")
            elif n in names:
                found.append(rel)
    res(not odd, "no symlink or special file" + (": " + "; ".join(odd) if odd else ""))
    others = [r for r in found if r != SUMS and not r.endswith(ALLOWED_EXT)]
    res(not others, "every file but SHA256SUMS is .json or .txt" + (": not " + ", ".join(others) if others else ""))
    audio = [f"{r} ({audio_reason(os.path.join(d, r))})" for r in found if audio_reason(os.path.join(d, r))]
    res(not audio, "no audio, I/Q or capture file" + (": " + ", ".join(audio) if audio else ""))
    private = [r for r in found if os.path.basename(r) in PRIVATE_NAMES]
    res(not private, "no private instance file (profile.json, results.json)" + (": " + ", ".join(private) if private else ""))

    listed, bad_lines = {}, []
    if res(SUMS in found, "SHA256SUMS is present"):
        with open(os.path.join(d, SUMS), encoding="utf-8", errors="replace") as f:
            for i, line in enumerate(f, 1):
                m = re.fullmatch(r"([0-9a-f]{64}) [ *](.+)", line.rstrip("\n"))
                rel = m and os.path.normpath(m.group(2))
                if not m or rel.startswith(("/", "..")) or rel != m.group(2) or rel in listed:
                    bad_lines.append(str(i))
                else:
                    listed[rel] = m.group(1)
        res(not bad_lines, "each SHA256SUMS line is a sha256 and a path inside the run, once" +
            (": not lines " + ", ".join(bad_lines) if bad_lines else ""))
        unlisted = sorted(set(found) - set(listed) - {SUMS})
        res(not unlisted, "SHA256SUMS lists every file" + (": not " + ", ".join(unlisted) if unlisted else ""))
        missing = sorted(set(listed) - set(found))
        res(not missing, "every file SHA256SUMS lists is present" + (": not " + ", ".join(missing) if missing else ""))
        wrong = sorted(r for r in set(listed) & set(found) if sha256(os.path.join(d, r)) != listed[r])
        res(not wrong, "every file matches its sha256" + (": not " + ", ".join(wrong) if wrong else ""))

    parsed, unparsed = {}, []
    for r in found:
        if r.endswith(".json"):
            try:
                parsed[r] = load_json(os.path.join(d, r))
            except (OSError, ValueError) as e:
                unparsed.append(f"{r} ({e})")
    res(not unparsed, "each .json parses" + (": not " + "; ".join(unparsed) if unparsed else ""))

    man = parsed.get(MANIFEST)
    if res(isinstance(man, dict), "manifest.json is present and an object"):
        res(man.get("run") == run and man.get("hardware_slug") == slug,
            "the manifest's run and hardware_slug are the directory's names")
        commit = (man.get("checkout") or {}).get("commit")
        res(is_commit(commit), f"the manifest's commit {commit} is a commit of this repository")
        if (man.get("checkout") or {}).get("dirty"):
            out("note the manifest records a checkout whose tracked files differed from that commit")
        named = sorted({f for t in man.get("tools") or [] for f in t.get("files") or []} - set(found))
        res(not named, "every file the manifest names is present" + (": not " + ", ".join(named) if named else ""))

    for r, doc in sorted(parsed.items()):
        if r.startswith("export/") or (isinstance(doc, dict) and {"template_version", "generated_utc", "rows"} <= set(doc)):
            errs = export_errors(doc) if isinstance(doc, dict) else ["not an object"]
            res(not errs, f"{r} validates against export.schema.json with call null" + (": " + "; ".join(errs[:5]) if errs else ""))

    if against:
        top = git("rev-parse", "--show-toplevel")
        prefix = os.path.relpath(d, top.stdout.strip()) + "/" if top and top.returncode == 0 else None
        p = git("diff", "--name-status", "--no-renames", f"{against}...HEAD")
        if res(p is not None and p.returncode == 0 and prefix is not None and not prefix.startswith(".."),
               f"the change from {against} to HEAD can be read, and {d} is in this checkout"):
            outside = [line for line in p.stdout.splitlines()
                       if not (line.startswith("A\t") and line.split("\t", 1)[1].startswith(prefix))]
            res(not outside, f"the change from {against} only adds files under {prefix}" +
                (": also " + "; ".join(x.replace("\t", " ") for x in outside[:10]) if outside else ""))

    out(f"check: {'PASS' if not fails else f'FAIL ({len(fails)})'}")
    return len(fails)


# ---------------------------------------------------------------- main

def main(argv=None, out=print):
    ap = argparse.ArgumentParser(prog="walk_collect.py", description=__doc__.split("\n")[0])
    ap.add_argument("--t0", nargs="?", const=T0_DIR, metavar="DIR")
    ap.add_argument("--m4", nargs="?", action="append", const="", default=[], metavar="DIR")
    ap.add_argument("--export", action="append", default=[], metavar="FILE")
    ap.add_argument("--out-root", default=OUT_ROOT, metavar="DIR")
    ap.add_argument("--check", metavar="DIR")
    ap.add_argument("--against", metavar="REF")
    a = ap.parse_args(argv)
    try:
        if a.check:
            if a.t0 or a.m4 or a.export:
                raise Refused("--check takes no source flags")
            return 1 if check(a.check, a.against, out=out) else 0
        if a.against:
            raise Refused("--against goes with --check")
        m4 = [d or newest_m4_report() for d in a.m4]
        collect(a.t0, m4, a.export, a.out_root, out=out)
        return 0
    except Refused as e:
        print(f"walk_collect: refused: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
