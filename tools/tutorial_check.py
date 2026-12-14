#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""tools/tutorial_check.py: check the tutorial lesson files (tutorial/lessons/T*.md) against the real walks and screens.

  python3 -I tools/tutorial_check.py [--root DIR]

Each lesson starts with a front matter block (see tutorial/lessons/_template.md). The check fails when a lesson

  - misses a template field, or has an id that does not match its file name, or no lesson text placeholder;
  - names a screen id that apps/gale-web/src/screens.ts does not define;
  - names a walk-tasks section, or a step row, that docs/ui-review/walk-tasks.new.md does not hold, or a
    guide-page step that is not a line of its core guide page;
  - names a capture that apps/gale-web/e2e-roundtrip/screenshots.ts does not shoot (its SHOTS list, run by
    screenshots.spec.ts through tools/kiosk_screenshots.sh), unless it is marked "to add: <screen>";
  - names a capture whose screen is not one of the lesson's screens;
  - cites a block as FILE:LINE: text, and that line does not hold the text.

Per lesson it reports the existing stub e2e test or walk that covers it, or none. Stdlib only.
"""
import argparse
import glob
import os
import re
import sys

FIELDS = ("id", "title", "track", "task", "walk", "steps", "screens", "captures", "blocked")
LIST_FIELDS = ("steps", "screens", "captures")
TRACKS = ("member", "keymaster")
PLACEHOLDER = "waits until after stage 8"
WALK_TASKS = "docs/ui-review/walk-tasks.new.md"
SCREENS_TS = "apps/gale-web/src/screens.ts"
SHOTS_TS = "apps/gale-web/e2e-roundtrip/screenshots.ts"
GUIDE_DIR = "apps/gale-web/src/core/core-guide"
E2E_DIR = "apps/gale-web/e2e"
# Guide pages that stand in for a walk: the stub e2e that exercises each (file, a test title it holds).
PAGE_COVER = {
    "START": [("walk.spec.ts", "a fresh box: SETUP, then one message"), ("w4-guide.spec.ts", "the walkthrough, the contents")],
    "TRAINING": [("w4-training.spec.ts", "training on from the Station layer")],
    "GUIDE-ASK": [("guide-ask.spec.ts", "Ask from MAIN")],
}


def read(root, rel):
    with open(os.path.join(root, rel), encoding="utf-8") as f:
        return f.read()


def parse_lesson(text):
    """(fields, body) of a lesson; fields maps name to a string, or to a list for the list fields."""
    m = re.match(r"---\n(.*?)\n---\n(.*)\Z", text, re.S)
    if not m:
        return None, text
    fields, cur = {}, None
    for line in m.group(1).split("\n"):
        item = re.match(r"\s+-\s+(.*)$", line)
        if item and cur in LIST_FIELDS:
            fields[cur].append(item.group(1).strip())
            continue
        kv = re.match(r"([a-z]+):\s*(.*)$", line)
        if kv:
            cur = kv.group(1)
            fields[cur] = [] if cur in LIST_FIELDS else kv.group(2).strip()
    return fields, m.group(2)


def screen_ids(root):
    return set(re.findall(r"\bid: '([^']+)'", read(root, SCREENS_TS)))


def shots(root):
    return dict(re.findall(r"file: '([^']+)', screen: '([^']+)'", read(root, SHOTS_TS)))


def task_sections(root):
    """letter -> {row number -> (key cell, screen cell)} from the walk-tasks record."""
    out, cur = {}, None
    for line in read(root, WALK_TASKS).split("\n"):
        h = re.match(r"## ([a-z])\. ", line)
        if h:
            cur = h.group(1)
            out[cur] = {}
            continue
        r = re.match(r"\| (\d+) \|", line)
        if r and cur:
            cells = [c.strip() for c in line.split("|")[1:-1]]
            out[cur][int(r.group(1))] = (cells[1], cells[2])
    return out


def task_cover(root, letter):
    src = read(root, os.path.join(E2E_DIR, "walk.spec.ts"))
    m = re.search(r"new TaskWalk\(page, '%s'" % letter, src)
    if not m:
        return []
    titles = re.findall(r"test\('([^']*)'", src[: m.start()])
    return [("walk.spec.ts", titles[-1] if titles else "")]


def page_cover(root, page):
    out = []
    for f, title in PAGE_COVER.get(page, []):
        p = os.path.join(root, E2E_DIR, f)
        if os.path.exists(p) and title in read(root, os.path.join(E2E_DIR, f)):
            out.append((f, title))
    return out


def check_lesson(root, name, text, screens, shot_map, sections):
    """(errors, coverage, note) for one lesson file."""
    errs = []
    f, body = parse_lesson(text)
    if f is None:
        return [f"{name}: no front matter block (--- ... ---)"], [], ""
    for k in FIELDS:
        if k not in f:
            errs.append(f"{name}: missing field '{k}'")
        elif k != "blocked" and not f[k]:
            errs.append(f"{name}: field '{k}' is empty")
    if errs:
        return errs, [], ""
    if not name.startswith(f["id"] + "-"):
        errs.append(f"{name}: id '{f['id']}' does not start the file name")
    if f["track"] not in TRACKS:
        errs.append(f"{name}: track '{f['track']}' is not one of {', '.join(TRACKS)}")
    if PLACEHOLDER not in body:
        errs.append(f"{name}: no lesson text placeholder ('{PLACEHOLDER}')")
    for s in f["screens"]:
        if s not in screens:
            errs.append(f"{name}: screen '{s}' is not in {SCREENS_TS}")
    # The walk and its steps.
    cover, noted = [], ""
    walk = f["walk"]
    m = re.fullmatch(r"task ([a-z])", walk)
    p = re.fullmatch(r"(?:(to add) )?page ([A-Z][A-Z-]*)", walk)
    if m:
        letter = m.group(1)
        rows = sections.get(letter)
        if rows is None:
            errs.append(f"{name}: walk-tasks section '{letter}' not in {WALK_TASKS}")
        else:
            for st in f["steps"]:
                sm = re.match(r"(\d+): (.+)$", st)
                if not sm:
                    errs.append(f"{name}: step '{st}' is not 'N: key' for a walk-tasks section")
                elif int(sm.group(1)) not in rows:
                    errs.append(f"{name}: section {letter} has no step {sm.group(1)}")
                elif sm.group(2) not in rows[int(sm.group(1))][0]:
                    errs.append(f"{name}: section {letter} step {sm.group(1)} is not '{sm.group(2)}'")
        cover = task_cover(root, letter)
    elif p:
        page = p.group(2)
        path = os.path.join(GUIDE_DIR, page + ".page")
        if not os.path.exists(os.path.join(root, path)):
            errs.append(f"{name}: guide page {path} does not exist")
        else:
            page_text = read(root, path)
            for st in f["steps"]:
                frag = re.sub(r"^(to add: )", "", st) if p.group(1) else st
                if p.group(1) and frag == st:
                    errs.append(f"{name}: step '{st}' must start 'to add: ' (no walk yet)")
                if frag not in page_text:
                    errs.append(f"{name}: step '{frag}' is not a line of {path}")
        cover = page_cover(root, page)
        if p.group(1):
            noted = "no walk yet: the steps are to add"
    else:
        errs.append(f"{name}: walk '{walk}' is not 'task <letter>', 'page <NAME>' or 'to add page <NAME>'")
    # Captures.
    for c in f["captures"]:
        add = re.fullmatch(r"to add: (\S+)", c)
        if add:
            if add.group(1) not in screens:
                errs.append(f"{name}: capture to add names screen '{add.group(1)}', not in {SCREENS_TS}")
            elif add.group(1) not in f["screens"]:
                errs.append(f"{name}: capture to add '{add.group(1)}' is not one of the lesson's screens")
        elif c not in shot_map:
            errs.append(f"{name}: capture '{c}' is not a shot in {SHOTS_TS} (mark it 'to add: <screen>')")
        elif shot_map[c] not in f["screens"]:
            errs.append(f"{name}: capture '{c}' shows {shot_map[c]}, not one of the lesson's screens")
    # A cited block: FILE:LINE: text.
    if f["blocked"]:
        b = re.match(r"(\S+):(\d+): (.+)$", f["blocked"])
        if b:
            try:
                lines = read(root, b.group(1)).split("\n")
                if b.group(3) not in lines[int(b.group(2)) - 1]:
                    errs.append(f"{name}: {b.group(1)} line {b.group(2)} does not hold '{b.group(3)}'")
            except (OSError, IndexError):
                errs.append(f"{name}: cited block {b.group(1)}:{b.group(2)} cannot be read")
    return errs, cover, noted


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--root", default=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    a = ap.parse_args(argv)
    lessons = sorted(glob.glob(os.path.join(a.root, "tutorial", "lessons", "T*.md")))
    if not lessons:
        print("tutorial_check: no lessons under tutorial/lessons/", file=sys.stderr)
        return 1
    screens, shot_map, sections = screen_ids(a.root), shots(a.root), task_sections(a.root)
    bad = 0
    for path in lessons:
        name = os.path.basename(path)
        with open(path, encoding="utf-8") as fh:
            errs, cover, note = check_lesson(a.root, name, fh.read(), screens, shot_map, sections)
        cov = "; ".join(f'{f} "{t}"' for f, t in cover) or "none"
        extra = f" ({note})" if note else ""
        print(f"{name[:-3]}: {'FAIL' if errs else 'ok'}  covered by: {cov}{extra}")
        for e in errs:
            print(f"  {e}")
        bad += bool(errs)
    print(f"{len(lessons)} lessons, {bad} failing")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
