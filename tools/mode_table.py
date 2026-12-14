#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Last mode checks (#236). One JSON object per line so a run changes only its rows."""
import argparse
import contextlib
import csv
import datetime as dt
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
TABLE = ROOT / "docs/mode-table.jsonl"
LOCAL = ROOT / "local/test-results/modes"
PAIR = ("gangleri", "har")
RADIOS = "Gangleri FT-897D / Har FT-857D"
WAYS = ("A>B", "B>A")
WIDE = "110D >3 kHz"
NEVER_SENT = "never sent before 2026-12-13"
MEASUREMENT = "#131"
FIELDS = ("mode", "direction", "result", "utc", "greybeard_ale", "phoenix_nest_mars", "radio_pair", "log", "cause")
HASH = re.compile("[0-9a-f]{7,40}")


# Treat punctuation (including underscores in filenames) as token boundaries.
CALL = re.compile(
    r"(?<![a-z0-9])(?:[a-z]{1,4}\d{1,4}[a-z]{1,4}\d?|[a-z]{2,4}\d{1,4}|"
    r"\d[a-z]{1,4}\d{1,4}[a-z]{0,4}\d?|qq[mr9][a-z0-9]*)(?![a-z0-9])", re.I)
CHANNEL = re.compile(
    r"(?<![a-z0-9])(?:[pn]\d+|(?:channel|chan|ch)(?:[\s_:#=.-]+[a-z0-9]+|\d+[a-z0-9]*))(?![a-z0-9])", re.I)
FREQUENCY = re.compile(
    r"(?<![a-z0-9])(?:\d+(?:[.,]\d+)?\s*[mk]?hz|\d{1,3}\.\d{3,}|\d{4,5}\.\d+)(?![a-z0-9])", re.I)


def check_public(row):
    import gale_tx

    for field, value in row.items():
        if not isinstance(value, str):
            continue
        # These catalog bandwidths describe the waveform, not the dial.
        if field == "mode" and value == WIDE:
            continue
        if FREQUENCY.search(value) or CHANNEL.search(value):
            raise ValueError(f"unsafe frequency or channel in {field}")
        for match in CALL.finditer(value):
            word = match.group()
            if (word in gale_tx.APPD_MODES or word in gale_tx.APPC_MODES
                    or word == f"BW{gale_tx.APPD_BANDWIDTH_KHZ}kHz" or HASH.fullmatch(word)):
                continue
            raise ValueError(f"unsafe call sign in {field}")


def payload(mode):
    if mode.startswith("D"):
        import gale_tx
        # A bare number followed by kHz is masked as a dial in T1 summaries.
        return f"{mode} BW{gale_tx.APPD_BANDWIDTH_KHZ}kHz"
    return mode


def offered():
    import appa_tx
    import gale_tx as tx
    import gale_voice
    import payload_modes_leg
    import rlsu_leg
    import services
    import voice_leg

    data = set(tx.STANDARD + tx.HARRIS + tx.DIGITAL_VOICE + payload_modes_leg.DEFAULT_MODES)
    data.update(tx.APPC_MODES | tx.APPD_MODES)
    voices = set(voice_leg.PROFILES) | set(services.VOICE_MODES)
    voices.update("codec2-" + codec.lower() for codec in gale_voice.ENCODE_MODES)
    data.update(profile["send"] for profile in voice_leg.PROFILES.values())
    for path in (ROOT / "plans/services").glob("*.json"):
        radio = json.loads(path.read_text())["radio"]
        data.update(radio.get("payload_modes", []))
        voices.update(radio.get("voice_modes", []))
    modes = {payload(m) for m in data} | voices | {"ARQ " + m for m in appa_tx.MODES}
    modes.update((services.ALE_WAVEFORM, services.AQC_ALE_WAVEFORM, services.ALE_FOLLOW_ON_MODE,
                  rlsu_leg.PROTOCOL, WIDE))
    keys = {(mode, way) for mode in modes for way in WAYS}
    # A self-decode has no far station. Never displace an on-air direction with it.
    keys.update((m, "self") for m in set(tx.STANDARD) | set(appa_tx.MODES) | {payload("D0L")})
    return keys


def blank(key):
    row = dict.fromkeys(FIELDS)
    row.update(mode=key[0], direction=key[1], result="NOT RUN")
    if key[0] == WIDE:
        row.update(result="NOT APPLICABLE", measurement=MEASUREMENT)
    return row


def instant(value):
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?Z", value):
        raise ValueError("expected ISO 8601 UTC time")
    return dt.datetime.fromisoformat(value[:-1] + "+00:00")


def validate(row, seed=False):
    check_public(row)
    key = row["mode"], row["direction"]
    if key[0] == WIDE or row["result"] == "NOT APPLICABLE" or (row["result"] == "NOT RUN" and not row["utc"]):
        if key[0] != WIDE and row == dict(blank(key), cause=NEVER_SENT):
            return key
        if seed or row != blank(key):
            raise ValueError(f"{key}: invalid placeholder or missing measurement {MEASUREMENT}")
        return key
    instant(row["utc"])
    cause = row["cause"]
    valid_cause = cause is None if row["result"] == "PASS" else isinstance(cause, str) and cause.strip()
    if (set(row) - {"core_evidence"} != set(FIELDS)
            or (row.get("core_evidence") is not None and not isinstance(row["core_evidence"], str))
            or row["result"] not in ("PASS", "FAIL", "LINK QUALITY", "NOT RUN")
            or not HASH.fullmatch(row["greybeard_ale"] or "")
            or not (HASH.fullmatch(row["phoenix_nest_mars"] or "") or
                    (row["phoenix_nest_mars"] is None and row["radio_pair"] == "modem loopback"))
            or not isinstance(row["radio_pair"], str) or not row["radio_pair"].strip()
            or not re.fullmatch(r".+:[1-9]\d*", row["log"] or "")
            or not valid_cause):
        raise ValueError(f"{key}: invalid result, commits, radio pair, citation or cause")
    return key


def load_rows(path):
    rows = {}
    for line in path.read_text().splitlines() if path.exists() else []:
        row = json.loads(line)
        key = validate(row)
        if key in rows:
            raise ValueError(f"duplicate row {key}")
        rows[key] = row
    return rows


def read(path, sync=False):
    rows = load_rows(path)
    missing = offered() - rows.keys()
    if missing and not sync:
        raise ValueError(f"missing mode rows: {sorted(missing)}")
    rows.update((key, blank(key)) for key in missing)
    return rows


def update(events, path=TABLE, sync=False):
    # Lock a stable inode, separate from the atomically replaced table.
    LOCAL.mkdir(parents=True, exist_ok=True)
    with (LOCAL / "table.lock").open("a") as lock:
        import test_slot
        test_slot.wait_lock(lock.fileno(), 'mode table lock')
        rows = read(path, sync)
        for row in events:
            key = validate(row, seed=True)
            if key not in rows:
                raise ValueError(f"unknown mode/direction {key}")
            merge_rows(rows, {key: row})
        write_table(path, rows)


def seed_rows(path):
    catalog = {mode for mode, way in offered()}
    seen = set()
    directions = {"gangleri>har": "A>B", "har>gangleri": "B>A"}
    with path.open(newline="", encoding="utf-8") as stream:
        for item in csv.DictReader(stream, delimiter="\t"):
            check_public(item)
            mode = item["mode"]
            if item["family"].upper() == "ARQ" and not mode.startswith("ARQ "):
                mode = "ARQ " + mode
            elif item["family"].upper() == "VOICE":
                mode = mode.lower().replace(" ", "-")
            elif mode not in catalog and mode.startswith("D") and " " not in mode:
                mode = payload(mode)
            seen.add(mode)
            if mode not in catalog:
                continue
            if item["result"] == "NEVER SENT":
                for way in WAYS:
                    yield dict(blank((mode, way)), cause=NEVER_SENT)
                continue
            row = blank((mode, directions[item["direction"]]))
            row["result"] = item["result"]
            for field, column in (("utc", "log_written_utc"), ("greybeard_ale", "commit"),
                                  ("phoenix_nest_mars", "core_commit"), ("core_evidence", "core_evidence"),
                                  ("radio_pair", "radio_pair"), ("log", "evidence"), ("cause", "cause_as_recorded")):
                value = item[column]
                row[field] = None if value in ("", "-") else value
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}Z", row["utc"] or ""):
                row["utc"] = row["utc"][:-1] + ":00Z"
            if row["result"] == "PASS":
                row["cause"] = None
            yield row
    print("Seed only:", ", ".join(sorted(seen - catalog)) or "none")
    print("Catalog only:", ", ".join(sorted(catalog - seen)) or "none")


def merge_rows(rows, incoming):
    """Alex: "if a test passed once its recorded in to the skywaves table.
    it never gets reversed for a link quality fail later."

    PASS beats LINK QUALITY in either merge order. Otherwise prefer the
    newest result, keeping ties and preferring annotated placeholders.
    """
    changed = 0
    for key, row in incoming.items():
        old = rows.get(key)
        if old and old["result"] == "PASS" and row["result"] == "LINK QUALITY":
            continue
        if (old is None or
                (old["result"] == "LINK QUALITY" and row["result"] == "PASS") or
                (row["utc"] and (not old["utc"] or instant(row["utc"]) > instant(old["utc"]))) or
                (not old["utc"] and not old["cause"] and row["cause"])):
            rows[key] = row
            changed += 1
    return changed


def family(mode):
    if mode.startswith("ARQ "):
        return "ARQ"
    if mode.startswith(("codec2-", "melpe-")):
        return "Voice"
    if mode in {"ale", "aqc-ale", "ale_follow_on", "rlsu"}:
        return "Link setup"
    return "Payload"


def cell(value):
    if value is None:
        return "—"
    return (value.replace("&", "&amp;").replace("<", "&lt;").replace("\\", "\\\\")
            .replace("|", "\\|").replace("\r", "").replace("\n", "<br>"))


def markdown(rows):
    lines = ["# Last run by mode", "",
             "A is Gangleri or stand A. B is Har or stand B. See [the harness guide](harness.md#last-run-by-mode).",
             "", "For the historical seed, `core_commit` is the phoenix_nest_mars commit recorded by the last",
             "`--fresh` from the mode-matrix tree before each log. A core deployed from another tree",
             "in between would not be seen."]
    previous = None
    for mode, way in sorted(rows, key=lambda k: (family(k[0]), *k)):
        group = family(mode)
        if previous != group:
            lines.extend(["", "## " + group, "",
                          "| Mode | Direction | Result | UTC time | greybeard-ale commit | Core commit | Radio pair | log:line | Cause |",
                          "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"])
            previous = group
        row = rows[mode, way]
        values = [row[k][:8] if k in ("greybeard_ale", "phoenix_nest_mars") and row[k] else row[k]
                  for k in FIELDS]
        lines.append("| " + " | ".join(map(cell, values)) + " |")
    return "\n".join(lines) + "\n"


def write_table(path, rows, render=True):
    for row in rows.values():
        check_public(row)
    data = "".join(json.dumps(rows[k], ensure_ascii=False) + "\n" for k in sorted(rows))
    outputs = {path: data}
    if render:
        outputs[path.with_suffix(".md")] = markdown(rows)
    for target, content in outputs.items():
        with tempfile.NamedTemporaryFile("w", dir=target.parent, delete=False, encoding="utf-8") as tmp:
            tmp.write(content)
        os.chmod(tmp.name, 0o644)
        os.replace(tmp.name, target)


def publish():
    def git(*args, cwd=ROOT):
        return subprocess.check_output(["git", *args], cwd=cwd, text=True).strip()

    incoming = load_rows(TABLE)
    git("fetch", "--no-tags", "saga", "refs/heads/main:refs/remotes/saga/main")
    branch = "table/" + dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    parent = ROOT / ".claude/worktrees"
    parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=parent) as tmp:
        tree = Path(tmp) / "publish"
        git("worktree", "add", "-b", branch, tree, "saga/main")
        try:
            path = tree / "docs/mode-table.jsonl"
            rows = load_rows(path)
            changed = merge_rows(rows, incoming)
            write_table(path, rows)
            files = ["docs/mode-table.jsonl", "docs/mode-table.md"]
            git("add", "--", *files, cwd=tree)
            git("commit", "--only", "-m", "Update mode results (refs #236)", "--", *files, cwd=tree)
            commit = git("rev-parse", "HEAD", cwd=tree)
            git("push", "saga", "HEAD:refs/heads/" + branch, cwd=tree)
            git("restore", "--source=HEAD", "--staged", "--worktree", "--", *files)
            noun = "row" if changed == 1 else "rows"
            print(f"published {changed} {noun} to {branch} {commit}; checkout table restored")
        finally:
            git("worktree", "remove", "--force", tree)


def utc():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


class Run:
    def __init__(self, mask, table=TABLE, directory=LOCAL, env=os.environ):
        self.local_only = env.get("GALE_NO_TABLE") == "1"
        self.mask, self.table, self.directory = mask, table, directory
        self.rows = []
        self.core = os.getenv("GALE_CORE_COMMIT")
        self.commit = os.getenv("GALE_ALE_COMMIT")

    def record(self, mode, sender, result, cause=None, pair=None, silent=None):
        way = {"gangleri": "A>B", "har": "B>A", "a": "A>B", "b": "B>A", "self": "self"}[sender]
        station = sender in PAIR
        pair = pair or (RADIOS if station else "T1 stand A/B")
        commit, core = self.commit, self.core if pair != "modem loopback" else None
        row = blank((mode, way))
        row.update(result=result, utc=utc(), greybeard_ale=commit, phoenix_nest_mars=core,
                   radio_pair=pair, cause=self.mask(str(cause)) if cause else None)
        if silent:
            row["silent"] = silent
        self.rows.append(row)

    def finish(self):
        if not self.rows:
            return
        # Fetch provenance after timing-sensitive legs and their cleanup.
        station_versions = {}
        for row in self.rows:
            if row["radio_pair"] == RADIOS:
                import link_quality
                sender = PAIR[WAYS.index(row["direction"])]
                if sender not in station_versions:
                    station_versions[sender] = link_quality.run_on(sender, "versions") or {}
                versions = station_versions[sender]
                row.update(greybeard_ale=versions.get("ale"), phoenix_nest_mars=versions.get("core"))
            elif not row["greybeard_ale"]:
                if not self.commit:
                    self.commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
                row["greybeard_ale"] = self.commit
            if not HASH.fullmatch(row["greybeard_ale"] or "") or (
                    row["radio_pair"] != "modem loopback" and not HASH.fullmatch(row["phoenix_nest_mars"] or "")):
                raise ValueError(f"missing commit for {row['radio_pair']}, check the deploy manifest "
                                 "or set GALE_CORE_COMMIT for a supplied T1 binary")
        self.directory.mkdir(parents=True, exist_ok=True)
        # Random tempfile names can resemble calls or channel IDs in public citations.
        citation = self.directory / (uuid.uuid4().hex + ".jsonl")
        with citation.open("x", encoding="utf-8") as log:
            # Keep self-contained fixture logs relative to their table so scratch
            # directory names never become public text. Runner logs stay repo-relative.
            base = self.table.parent if citation.is_relative_to(self.table.parent) else ROOT
            path = os.path.relpath(citation, base)
            for n, row in enumerate(self.rows, 1):
                row["log"] = f"{path}:{n}"
                log.write(json.dumps(row) + "\n")
                # Frozen send evidence belongs only in the local citation.
                row.pop("silent", None)
        if self.local_only:
            catalog = offered()
            for row in self.rows:
                key = validate(row, seed=True)
                if key not in catalog:
                    raise ValueError(f"unknown mode/direction {key}")
            with (self.directory / "rows.jsonl").open("a", encoding="utf-8") as local:
                import test_slot
                test_slot.wait_lock(local.fileno(), "local mode rows lock")
                local.writelines(json.dumps(row) + "\n" for row in self.rows)
        else:
            update(self.rows, self.table)


# Enable writes only at runner entry points. Imported tests and preflight helpers are inert.
active = None


@contextlib.contextmanager
def recording(mask, **kwargs):
    global active
    previous = active
    active = run = Run(mask, **kwargs)
    try:
        yield run
    finally:
        active = previous
        if not os.getenv("GALE_REMOTE_MODE_ROWS"):
            run.finish()


def record(mode, sender, ok, error=None, miss=None, pair=None, silent=None):
    if active:
        active.record(mode, sender, "LINK QUALITY" if miss else "PASS" if ok else "FAIL",
                      miss or (None if ok else error), pair, silent)


def voice(case, profiles, ok, error=None, miss=None):
    if active:
        profile = case["profile"]
        for mode in (profile, profiles[profile]["send"]):
            record(mode, case["from"], ok, error, miss)


class Verdict:
    """Keep the leg's own failure or #190 judgement while forwarding its output."""
    def __init__(self, out):
        self.out, self.failure, self.miss = out, None, None

    def __call__(self, line):
        import link_quality
        if line.startswith("FAIL "):
            self.failure = self.failure or line
        if link_quality.is_line(line):
            self.miss = line
        self.out(line)

    def save(self, mode, sender, rc):
        record(mode, sender, rc == 0, self.failure or f"exit {rc}", None if rc else self.miss)


def phase(mode, sender, steps, pair=None, miss=None):
    if active and steps:
        bad = next((s for s in steps if s["result"] == "fail"), None)
        cause = ": ".join([bad.get("label", mode), *(bad.get("evidence") or [])]) if bad else None
        record(mode, sender, not bad, cause, miss=None if bad else miss, pair=pair)


def compose_report(path):
    """Playwright's JSON reporter preserves test.step(mode), including the failing step."""
    if not active or not path.exists():
        return
    import gale_tx
    for suite in json.loads(path.read_text())["suites"]:
        for spec in suite["specs"]:
            for test in spec["tests"]:
                for attempt in test["results"]:
                    for step in attempt.get("steps", []):
                        if step["title"] in gale_tx.STANDARD:
                            error = step.get("error")
                            record(step["title"], "self", not error, (error or {}).get("message") or error,
                                   pair="T1 self-receive")


def roundtrip(steps, station=False, miss=None):
    """BothWays stops at the first failed step. An unstarted leg has no verdict."""
    for n, sender in enumerate(PAIR if station else ("a", "b"), 1):
        leg = [s for s in steps if s["label"].startswith(f"leg {n}: ")]
        if not any("A sends to B" in s["label"] for s in leg):
            continue
        if miss and any("LINK QUALITY" in s["label"] for s in leg):
            record("600S", sender, False, miss=miss)
        else:
            phase("600S", sender, leg)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--table", type=Path, default=TABLE)
    parser.add_argument("action", choices=("print", "check", "sync", "import", "t3", "publish", "merge"))
    parser.add_argument("paths", nargs="*", type=Path)
    args = parser.parse_args()
    try:
        if args.action == "merge":
            base, ours, theirs = args.paths
            # Replay in time order so an intervening FAIL retires a base
            # PASS before a later LINK QUALITY. Stable sort keeps ours first on ties.
            candidates = [item for path in (ours, theirs, base) for item in load_rows(path).items()]
            earliest = dt.datetime.min.replace(tzinfo=dt.timezone.utc)
            rows = {}
            for key, row in sorted(candidates, key=lambda item: instant(item[1]["utc"]) if item[1]["utc"] else earliest):
                merge_rows(rows, {key: row})
            write_table(ours, rows, render=False)
        elif args.action == "publish":
            publish()
        elif args.action == "t3":
            import agent_walk
            summary = json.load(sys.stdin)
            with recording(agent_walk.mask, table=args.table):
                for item in summary["phases"]:
                    if item["name"].startswith("both ways, both kiosks through their relays"):
                        roundtrip(item["steps"], station=True, miss=next(iter(summary.get("link_quality") or []), None))
        elif args.action == "import":
            if len(args.paths) != 1:
                parser.error("import requires a JSON or TSV file")
            path = args.paths[0]
            if path.suffix == ".tsv":
                seed = seed_rows(path)
            else:
                seed = json.loads(path.read_text())
                if not isinstance(seed, list):
                    raise ValueError("expected a JSON array of cited rows")
            update(seed, args.table)
        elif args.action == "sync":
            update([], args.table, sync=True)
        else:
            rows = read(args.table)
            if args.action == "print":
                columns = (*FIELDS, "measurement", "core_evidence")
                print(*columns, sep="\t")
                for row in rows.values():
                    print(*(row.get(k) or "-" for k in columns), sep="\t")
            else:
                if args.table.with_suffix(".md").read_bytes() != markdown(rows).encode():
                    raise ValueError("stale Markdown table, run mode_table.py sync")
                print(f"{len(rows)} mode rows checked")
    except subprocess.CalledProcessError as e:
        parser.exit(1, f"mode table: git failed (exit {e.returncode})\n")
    except (ValueError, OSError, KeyError, TypeError) as e:
        parser.exit(1, f"mode table: {e}\n")


if __name__ == "__main__":
    main()
