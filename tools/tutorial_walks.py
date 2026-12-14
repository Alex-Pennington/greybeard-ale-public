#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Run the lessons' covering Playwright tests against the stub core."""
import glob
import json
import os
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import agent_walk
import t1_inputs
import tutorial_check as tc


def lesson_walks(root):
    walks = {}
    for path in sorted(glob.glob(os.path.join(root, "tutorial/lessons/T*.md"))):
        name = os.path.basename(path)[:-3]
        fields, _ = tc.parse_lesson(tc.read(root, os.path.relpath(path, root)))
        walk = (fields or {}).get("walk", "")
        if name.startswith("T11-") and walk.startswith("to add page "):
            walks[name] = None
        elif re.fullmatch("task [a-z]", walk):
            walks[name] = tc.task_cover(root, walk[-1])
        elif walk.startswith("page "):
            # Require every declared test, even if one title has disappeared from its file.
            walks[name] = tc.PAGE_COVER.get(walk.removeprefix("page "), [])
        else:
            walks[name] = []
    return walks


def run_specs(covers, work):
    # Run once so walk.spec.ts can compare the complete task record in its afterAll.
    inputs = t1_inputs.resolve(use_running=True, logdir=work, out=lambda *_: None)
    report = os.path.join(work, "walks.json")
    env = dict(os.environ, **inputs["env"], GALE_TASK_WALK_CHECK="1", PLAYWRIGHT_JSON_OUTPUT_FILE=report)
    files = sorted({re.escape(file) + "$" for file, _ in covers})
    titles = "|".join(sorted({re.escape(title) for _, title in covers}))
    with agent_walk.t0_e2e_ports_lock():
        result = subprocess.run(
            ["node_modules/.bin/playwright", "test", *files, "--grep", titles,
             "--reporter=json", "--output", os.path.join(work, "results")],
            cwd=t1_inputs.GALE_WEB, env=env, timeout=agent_walk.T0_E2E_TIMEOUT_S)
    with open(report, encoding="utf-8") as f:
        return result.returncode, json.load(f)


def specs(suite):
    yield from suite.get("specs", [])
    for child in suite.get("suites", []):
        yield from specs(child)


def passed(spec):
    return bool(spec["tests"]) and all(
        test["status"] == "expected" and test["results"] and test["results"][-1]["status"] == "passed"
        for test in spec["tests"])


def main():
    walks = lesson_walks(t1_inputs.REPO)
    covers = {(file, title) for group in walks.values() if group for file, title in group if title}
    results = {}
    failed = False
    if covers:
        try:
            with tempfile.TemporaryDirectory(prefix="tutorial-walks-") as work:
                rc, report = run_specs(covers, work)
            failed = bool(rc or report.get("errors"))
            for spec in specs(report):
                for file, title in covers:
                    if spec["file"] == file and spec["title"].startswith(title):
                        key = (file, title)
                        results[key] = results.get(key, True) and passed(spec)
            if failed:
                print(f"Playwright failed (exit {rc})", file=sys.stderr)
        except (OSError, ValueError, subprocess.TimeoutExpired, t1_inputs.InputsMissing) as exc:
            print(f"Playwright unavailable: {exc}", file=sys.stderr)
            failed = True
    else:
        print("No runnable lesson walks", file=sys.stderr)
        failed = True
    for name, group in walks.items():
        if group is None:
            print(f"{name}: none (to add)")
            continue
        red = [f'{file} "{title}"' for file, title in group if not results.get((file, title))]
        if red or not group:
            failed = True
            print(f"{name}: FAIL  {', '.join(red) or 'missing walk'}")
        else:
            print(f"{name}: PASS")
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
