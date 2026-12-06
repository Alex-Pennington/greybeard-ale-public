#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Judge the soft-only words tools/soft_onair.py found: real, or suspect.

  soft_onair_judge.py --detail DETAIL.jsonl --lqa lqa.sqlite [--list]

DETAIL is soft_onair.py --detail output. Each capture WAV has its sidecar beside it
(<name>.json: utc_start_unix, khz). LQA is the engine's database from the same host and
period (its `words` table is the engine's own live hard decoding of the same channel).

A soft-only word counts as REAL when one of these holds:
  E  engine: the engine's live log holds the same 24-bit word on the same channel within
     0.1 s of the capture's start time plus the word's offset;
  G  grid: the same 24-bit word was decoded hard in the same capture, and the soft word lies
     on the 392 ms word grid (within 30 ms) of a hard word of that value no more than 10 s
     away;
  A  address heard elsewhere: the same 24-bit word was decoded hard somewhere else (another
     capture, or anywhere in the engine's log), and the soft word lies on the 392 ms grid of
     any hard word in its own capture no more than 10 s away.
  H  handshake response: the word is in a run of two or more soft-only words that lie on one
     392 ms grid of their own (within 30 ms), the run holds at least one address word
     (TO, TIS, TWAS, FROM), and every address word in it carries characters some address
     word decoded hard in the same capture carries (the called station answering on its
     own timing).
A word ale-rx types UNKNOWN (characters outside its word type's set) is never real.
Otherwise it is SUSPECT. A soft-only word within 0.2 s of a hard-only word is also counted
as a SUBSTITUTION (the two decoders disagree on that slot), whatever its verdict.

Prints counts only, unless --list, which prints each soft-only word with its evidence and
the decoded characters: that output carries addresses, so keep it out of git.
"""
import argparse
import json
import os
import sqlite3
import sys


WORD_S = 0.392
ENGINE_S = 0.1
GRID_S = 0.03
NEAR_S = 10.0


def on_grid(t, hard_ts):
    for h in hard_ts:
        d = t - h
        if abs(d) <= NEAR_S:
            k = round(d / WORD_S)
            if abs(d - k * WORD_S) <= GRID_S:
                return True
    return False


ADDR = {"TO", "TIS", "TWAS", "FROM"}


def handshake_runs(soft_only, hard):
    """Times of soft-only words that belong to a run meeting criterion H."""
    hard_addr = {w["chars"] for w in hard if w["type"] in ADDR}
    ws = sorted((w for w in soft_only if w["type"] != "UNKNOWN"), key=lambda w: w["t"])
    runs, cur = [], []
    for w in ws:
        if cur:
            d = w["t"] - cur[-1]["t"]
            k = round(d / WORD_S)
            if not (1 <= k <= 3 and abs(d - k * WORD_S) <= GRID_S):
                runs.append(cur)
                cur = []
        cur.append(w)
    if cur:
        runs.append(cur)
    out = set()
    for r in runs:
        addr = [w for w in r if w["type"] in ADDR]
        if len(r) >= 2 and addr and all(w["chars"] in hard_addr for w in addr):
            out |= {w["t"] for w in r}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--detail", required=True)
    ap.add_argument("--lqa", required=True)
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--service", "--world", dest="service", required=True, metavar="S",
                    help="the service whose LQA words are read (--world: the same, for one release)")
    a = ap.parse_args()
    caps = {}
    for line in open(a.detail):
        d = json.loads(line)
        caps.setdefault(d["capture"], []).append(d)
    db = sqlite3.connect(f"file:{a.lqa}?mode=ro", uri=True)
    # The words table's service column is still named world (tools/lqa_db.py). A database from
    # before it, or a row with none, is read by no service: lqa_db.py --migrate-service tags them.
    if "world" in {r[1] for r in db.execute("pragma table_info(words)")}:
        eng = db.execute("select unix, khz, word from words where world = ?", (a.service,)).fetchall()
    else:
        eng = []
        print("the LQA database is from before services: no engine words (lqa_db.py --migrate-service)",
              file=sys.stderr)
    heard = {x[2] for x in eng} | {w["word"] for ws in caps.values() for w in ws if w["mode"] == "hard"}
    n = {"soft_only": 0, "E": 0, "G": 0, "A": 0, "H": 0, "real": 0, "suspect": 0, "unknown_type": 0,
         "suspect_off_grid": 0, "substitution": 0}
    for c in sorted(caps):
        ws = caps[c]
        side = ws[0]["file"][:-4] + ".json"
        if not os.path.exists(side):  # not a radio capture (e.g. decoded speech audio)
            n.setdefault("skipped_no_sidecar", []).append(c)
            continue
        meta = json.load(open(side))
        t0, khz = meta["utc_start_unix"], meta["khz"]
        hard = [w for w in ws if w["mode"] == "hard"]
        hard_only = [w for w in hard if w["tag"] == "hard-only"]
        hs = handshake_runs([w for w in ws if w["tag"] == "soft-only"], hard)
        for w in ws:
            if w["tag"] != "soft-only":
                continue
            n["soft_only"] += 1
            t = t0 + w["t"]
            e = any(x[2] == w["word"] and abs(x[1] - khz) < 0.01 and abs(x[0] - t) <= ENGINE_S for x in eng)
            g = on_grid(w["t"], [h["t"] for h in hard if h["word"] == w["word"]])
            sub = any(abs(h["t"] - w["t"]) <= 0.2 for h in hard_only)
            grid_any = on_grid(w["t"], [h["t"] for h in hard])
            ok = w["type"] != "UNKNOWN"
            r = ok and grid_any and w["word"] in heard
            n["E"] += ok and e
            n["G"] += ok and g and not e
            hk = ok and w["t"] in hs
            n["A"] += r and not (e or g)
            n["H"] += hk and not (e or g or r)
            real = ok and (e or g or r or hk)
            n["real" if real else "suspect"] += 1
            n["unknown_type"] += not ok
            n["suspect_off_grid"] += not real and not grid_any
            n["substitution"] += sub
            if a.list:
                print(json.dumps({"capture": c, "t": w["t"], "type": w["type"], "chars": w["chars"],
                                  "word": w["word"], "fec": w["fec"], "votes": w["votes"],
                                  "sinad": w["sinad"], "engine": e, "same_word_hard_on_grid": g, "heard_elsewhere": w["word"] in heard,
                                  "on_any_hard_grid": grid_any, "handshake": hk, "substitution": sub,
                                  "verdict": "real" if real else "suspect"}))
    print(json.dumps(n))
    return 0


if __name__ == "__main__":
    sys.exit(main())
