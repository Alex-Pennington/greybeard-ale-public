#!/usr/bin/env python3
"""Audit 4, Simple case: what a new operator meets on the way to eight routine tasks.

Reads the operator UI source (apps/gale-web/src) and nothing else at run time. For each task it
walks a route of screens and keys, kept below as data, and counts for every screen on the route
what is visible before the operator can act: keys offered, fields, rows and words. It counts how
many of each the routine case needs, from a "needed" judgement kept as data beside every element,
with its reason and its standard basis.

Every element names the source it stands on by an anchor: a string that must appear in the named
file. The script finds the anchor's line at run time, so each file:line in the output is the line
in the tree it read. An anchor that is no longer in the file is reported as STALE and its element
is counted as it was written here; rerun after a UI change and read the STALE list first.

Words of the frame (title bar, key rail, F-key bar, help line) are computed from
apps/gale-web/src/screens.ts on each run, with the labels, help, keys and rail it reads from the screen
style sheet (apps/gale-web/sheets/<profile>/*.json). The audit runs once per profile; every file it
cites is read as that profile's sheet puts it back (tools/ui_audit/sheet.py: each t(), fmt() and
keysOf() call read as the words it draws, at its own line), so an anchor finds the words where the
code draws them. Code not yet converted is read as written. Words of a screen body are counted from the text given
with each element, which is the source's own wording; data values (a call, a DTG, a message's
text) are not words of the screen and are counted as rows or fields only.

Definitions (also written into the output):
  keys offered  buttons the operator can see that take a key: key-rail entries, action-bar keys,
                F-key bar keys.
  fields        labelled values and boxes the operator reads or fills: inputs and pickers,
                label-value pairs, table columns, status-strip counters, title-bar items.
  rows          lines of the screen body: list or table data rows, and each line of fixed text.
  words         whitespace-separated words of the visible text, keys and labels included.

Usage:
  python3 tools/ui_audit/simplecase.py              write docs/ui-review/simplecase.{json,md}
  python3 tools/ui_audit/simplecase.py --stdout     print the JSON, write nothing
  python3 tools/ui_audit/simplecase.py --check      exit 1 when the files on disk differ

Python 3 standard library only.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent))
from untag import untag  # noqa: E402  (the shared normalisation: matching ignores data-testid)
import sheet as sheetmod  # noqa: E402  (the screen style sheet, put back where the code reads it)

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "apps" / "gale-web" / "src"
OUT = ROOT / "docs" / "ui-review"
ROADMAP = ROOT / "ROADMAP.md"

# --------------------------------------------------------------------------------------------
# Standards cited. Pages are the page labels printed on the page, read from the PDFs in
# ~/msc-handoff/standards on saga with pdftotext. Only what was read is cited.
# --------------------------------------------------------------------------------------------
STD = {
    "acp127_lines": "ACP 127(G) Annex B, schematic diagram of message format, pp. B-1 to B-4: format line 3 "
                    "(DE, station serial number, filing time), 5 (precedence, date-time group), 6 (FM, "
                    "originator), 7 (TO, action addressees), 12 (text, classification first)",
    "acp127_mandatory": "ACP 127(G) para 145.b, p. 1-15: format lines 1, 2, 3, 11, 12, 13 and 16 are mandatory "
                        "in abbreviated plaindress; 6 to 9 omitted only when lines 2 and 3 identify addressee and "
                        "originator",
    "acp127_prec": "ACP 127(G) paras 150-151, Section VII Precedence, p. 1-17: precedence designations indicate the "
                   "relative order in which messages are handled (FLASH, IMMEDIATE, PRIORITY, ROUTINE)",
    "acp127_dtg": "ACP 127(G) para 113, Date-Time Group, p. 1-4",
    "acp127_info": "ACP 127(G) Annex B, format line 8 (INFO), p. B-3, and para 144.b, p. 1-15: line 8 left out "
                   "when there are no INFO addressees",
    "acp127_ti": "ACP 127(G) Annex B, format line 1 (transmission identification), p. B-1; the core's own note "
                 "(compose.cpp envelope()) that 16L traffic leaves the channel letters empty",
    "acp126_receipt": "ACP 126(C) para 201.bb(4), p. 2-19: 'A call followed by R and identification data means, "
                      "I have received the message(s) indicated' (identification: originator and DTG, or NR)",
    "acp126_responsible": "ACP 126(C) para 401.b, p. 4-1: a station receiving a message is responsible for it "
                          "until a receipt is obtained or delivery is accomplished",
    "acp131_qsl": "ACP 131(F), Q-code QSL, p. 2-25: 'I am acknowledging receipt'",
    "acp121_ack": "ACP 121(I) paras 379-380, p. 2-1: an acknowledgement says the message was received and "
                  "understood; electronic silence is not broken to send it",
    "acp167_emcon": "ACP 167(I), Emission Control (EMCON), p. 2-65",
    "141b_ack": "MIL-STD-188-141B A.5.5.3.4, p. 130: the calling station's ALE controller 'shall alert its "
                "operator that a correct response has been received' and enter the linked state",
    "141b_term": "MIL-STD-188-141B A.5.5.3.5 and A.5.5.3.5.1, p. 131: link termination; 'A means shall be "
                 "provided for operators to manually reset a station'",
    "nisp": "NISP Baseline 16 (5 Sep 2024): names CCEB ACP 127(G) for message text formats (p. 77) and "
            "AComP-5066 (STANAG 5066) for BLOS transmission services (p. 51); it names no operator-interface "
            "or human-factors standard (searched: human factor, usability, operator interface, MIL-STD-1472, "
            "ISO 9241)",
    "am6_i_genadmin": "AM 6 Net Plan Annex I, Text Message Formats and Reports (SEP 2019, Distribution A), Table 1 "
                      "GENADMIN Schematic, p. I-3: Security Warning (Mandatory), MSGID (Mandatory; names the "
                      "originator's PLA or RI), SUBJ (Mandatory for GENADMIN), GENTEXT (Mandatory); EXER or OPER, "
                      "REF, POC and AKNLDG optional",
    "am6_i_plaindress": "AM 6 Net Plan Annex I, Text Message Formats and Reports (SEP 2019), p. I-2: full 16-line "
                        "plaindress 'no longer necessary or desirable in the modern environment'",
    "am6_j_lines": "ACP 127(G) Annex B, schematic diagram of message format: format line 5 'Precedence; Date-Time Group', "
                   "line 6 'Prosign FM; originator's designation', line 7 'Prosign TO'; para 142b: 'All format lines do "
                   "not necessarily appear in every message.'; locator only (FOUO): AM 6 Net Plan Annex J, Message "
                   "Procedures (MAR 2016), Table J-1, Contrast of ACP-125, ACP-126 and ACP-127 Schematic Diagrams, "
                   "p. J-5; J.1.3 The ACP Schematic, p. J-3",
    "spec8": "core spec gale-web-screens.md section 8 (phoenix_nest_mars saga/feat/appliance-core): a member "
             "sends by filling only To, Subject and Text; the rest is filled in and shown, not asked",
    "none": "none found",
}


# --------------------------------------------------------------------------------------------
# Reading the source
# --------------------------------------------------------------------------------------------
class Source:
    """The UI source as read once, with anchors resolved to line numbers."""

    def __init__(self, root: Path, profile: str | None = None):
        self.root = root
        self.sheet_src = sheetmod.Source(str(root), profile)
        self.files: dict[str, list[str]] = {}
        self.stale: list[dict] = []
        self.read: set[str] = set()
        # Files read only for citations (ROADMAP.md): the digest covers the lines they gave the audit,
        # not the whole file, so an edit elsewhere in them leaves the output current.
        self.cited_only: set[str] = set()
        self.used: dict[str, set[int]] = {}

    def lines(self, rel: str) -> list[str]:
        if rel not in self.files:
            p = self.root / rel
            text = p.read_text(encoding="utf-8") if p.exists() else None
            if text is not None and rel.endswith((".ts", ".tsx")):
                text = self.sheet_src.text(rel, text)
            self.files[rel] = text.splitlines() if text is not None else []
            self.read.add(rel)
        return self.files[rel]

    def find(self, rel: str, anchor: str, after: str | None = None) -> int | None:
        """The 1-based line of the first line holding `anchor` (after the line holding `after`)."""
        ls = self.lines(rel)
        start = 0
        if after is not None:
            a = next((i for i, x in enumerate(ls) if after in untag(x, keep=after)), None)
            if a is None:
                return None
            self.used.setdefault(rel, set()).add(a + 1)
            start = a + 1
        for i in range(start, len(ls)):
            if anchor in untag(ls[i], keep=anchor):
                self.used.setdefault(rel, set()).add(i + 1)
                return i + 1
        return None

    def cite(self, rel: str, anchor: str, after: str | None = None, who: str = "") -> str:
        n = self.find(rel, anchor, after)
        short = f"apps/gale-web/src/{rel}" if not rel.startswith(("ROADMAP", "docs/", "tools/")) else rel
        if n is None:
            self.stale.append({"file": short, "anchor": anchor, "element": who})
            return f"{short}:STALE"
        return f"{short}:{n}"

    def digest(self) -> str:
        """A hash of what the audit read: each UI source file whole, and of a cited-only file the lines
        it cited, with their numbers (a moved citation changes the output anyway)."""
        h = hashlib.sha256()
        for rel in sorted(self.read):
            h.update(rel.encode())
            if rel in self.cited_only:
                ls = self.files[rel]
                for n in sorted(self.used.get(rel, ())):
                    h.update(f"\n{n}:{ls[n - 1]}".encode())
            else:
                h.update("\n".join(self.files[rel]).encode())
        for prof in sheetmod.profiles(str(self.root)):  # every profile's sheet: one digest for the tree
            for rel, text in (sheetmod.load(str(self.root), prof).files if prof else []):
                h.update(rel.encode())
                h.update(text.encode())
        return h.hexdigest()[:16]


def words(text: str) -> int:
    return sum(1 for t in text.split() if re.search(r"[A-Za-z0-9]", t))


def js_str(field: str, line: str) -> str | None:
    """The value of `field: '...'` or `field: "..."` on one source line."""
    m = re.search(field + r":\s*'((?:[^'\\]|\\.)*)'", line) or re.search(field + r':\s*"((?:[^"\\]|\\.)*)"', line)
    return m.group(1).replace("\\'", "'") if m else None


# --------------------------------------------------------------------------------------------
# The frame, computed from screens.ts and frame/parts.tsx
# --------------------------------------------------------------------------------------------
def parse_screens(src: Source) -> list[dict]:
    """SCREENS rows: from screens.ts's literals, or the sheet where the row does not write them."""
    src.lines("screens.ts")
    S = src.sheet_src
    out = []
    for r in sheetmod.screens_table(S.raw("screens.ts"), S.sheet):
        if r["where"] != "SCREENS":
            continue
        # `key` is the screen's letter only. A screen with an F-key and no letter (MAIN, guide) has no
        # key: Main.tsx's action bar draws only screens with a letter (SCREENS.filter((s) => s.key)).
        out.append({k: r[k] for k in ("id", "label", "key", "fkey", "layer", "help", "rail", "line")})
    return out


def in_layer(s: dict, layer: str) -> bool:
    return s["layer"] == "both" or s["layer"] == layer or (layer == "station" and s["layer"] == "operate")


def parse_fkeys(src: Source, layer: str) -> list[dict]:
    """The F-key bar of one layer: from fkeyBar()'s literals, or FKEY_ACTIONS and the sheet's "fkeys"."""
    src.lines("screens.ts")
    S = src.sheet_src
    out = []
    for f in sheetmod.fkey_bar(S.raw("screens.ts"), S.sheet):
        labels = f["labels"]
        label = labels[0] if len(labels) == 1 or layer == "operate" else labels[1]
        out.append({"fkey": f["fkey"], "label": label, "layer": f["layer"], "line": f["line"]})
    return [k for k in out if k["layer"] in ("both", layer)]


# The status strip's counters that are always drawn (frame/parts.tsx StatusStrip), each with the
# words it shows in the routine case: the core up, nothing waiting, no link, EMCON off. The values
# are representative, not measured; the walk (review/ui-walk) reads them off the screen.
STRIP_ALWAYS = [
    ("st-queued", "waiting 0", "waiting count; opens OUTBOX"),
    ("st-onair", "on air -", "what is on the air now"),
    ("st-failed", "FAILED 0", "failed sends"),
    ("st-link", "no link", "stations linked now: the new profile reads ale_calls (the station controller's view), classic reads status.link (ale-scan's socket)"),
    ("st-emcon", "EMCON off", "radio silence state, from status.emcon"),
    ("st-cap", "auto room 6 of 6 this hour", "automatic-send room this hour"),
    ("st-counts", "in 3  acked 0  no frame ACK 0", "traffic counts"),
    ("st-core", "core up", "the connection to the core"),
]
# Drawn only when the core reports the part (parts.tsx): gale-key, services, net, scanner, the
# radio strip parts (clock, GPS, health, overloads, gaps, idle CPU) and the tuner. Not counted.
STRIP_SOMETIMES = ["st-gale-key", "st-services", "st-net", "st-scanner", "st-<radio strip part>", "st-tuner"]


def frame_elements(src: Source, screens: list[dict], screen_id: str, layer: str, needed_keys: set[str],
                   needed_strip: set[str]) -> list[dict]:
    """The frame around a screen, as elements, from the source."""
    sdef = next((s for s in screens if s["id"] == screen_id), None)
    els: list[dict] = []
    label = sdef["label"] if sdef else screen_id
    # Title bar (parts.tsx TitleBar): id, label, layer badge, state word, Shift+F1 Keys, station, clock.
    title_bits = [
        ("screen id", screen_id, "screen-id"),
        ("screen label", label, "screenLabel"),
        ("layer badge", "Operate" if layer == "operate" else "Station setup", "data-testid=\"layer\""),
        ("state word", "* SCANNING", "data-testid=\"state-word\""),
        ("keys button", "Shift+F1 Keys", "Shift+F1 Keys"),
        ("station call", "AAM491", "data-testid=\"station\""),
        ("UTC clock", "12:00:00Z", "data-testid=\"clock\""),
    ]
    for what, text, anchor in title_bits:
        els.append({
            "id": f"title:{what}", "part": "title bar", "kind": "field", "n": 1, "text": text,
            "basis": src.cite("frame/parts.tsx", anchor, who=f"title:{what}"),
            "needed": False, "why": "frame; not used by the routine case of this task", "std": STD["none"],
        })
    # Key rail (parts.tsx KeyRail): every rail screen of the layer. TUNER only where a tuner is
    # fitted (frame/fit.ts); it is left out here.
    rail = [s for s in screens if s["rail"] and in_layer(s, layer) and s["id"] != "TUNER"]
    for s in rail:
        k = s["key"] or s["fkey"] or ""
        els.append({
            "id": f"rail:{s['id']}", "part": "key rail", "kind": "key", "n": 1, "text": f"{k} {s['label']}",
            "basis": f"apps/gale-web/src/screens.ts:{s['line']}",
            "needed": f"rail:{s['id']}" in needed_keys,
            "why": "the key the route takes" if f"rail:{s['id']}" in needed_keys else "another screen's key",
            "std": STD["none"],
        })
    heads = ["Keys"] + (["Station setup"] if any(s["layer"] == "station" for s in rail) else []) + (["F8: station setup"] if layer == "operate" else [])
    for h in heads:
        els.append({"id": f"rail-head:{h}", "part": "key rail", "kind": "row", "n": 1, "text": h,
                    "basis": src.cite("frame/parts.tsx", h, who=f"rail-head:{h}"),
                    "needed": h == "F8: station setup" and "F8" in needed_keys,
                    "why": "says how to reach Station setup" if h.startswith("F8") else "rail heading",
                    "std": STD["none"]})
    # F-key bar (screens.ts fkeyBar).
    for f in parse_fkeys(src, layer):
        nk = f"fkey:{f['fkey']}" in needed_keys or (f["fkey"] == "F8" and "F8" in needed_keys)
        els.append({"id": f"fkey:{f['fkey']}", "part": "F-key bar", "kind": "key", "n": 1, "text": f"{f['fkey']} {f['label']}",
                    "basis": f"apps/gale-web/src/screens.ts:{f['line']}", "needed": nk,
                    "why": "the key the route takes" if nk else "a global key", "std": STD["none"]})
    # Help line (parts.tsx HelpLine): the screen's help until a note or a hover replaces it.
    els.append({"id": "help line", "part": "help line", "kind": "row", "n": 1, "text": (sdef or {}).get("help") or "",
                "basis": f"apps/gale-web/src/screens.ts:{sdef['line']}" if sdef else src.cite("frame/parts.tsx", "export function HelpLine"),
                "needed": False, "why": "help; the task can be done without reading it", "std": STD["none"]})
    # Status strip (parts.tsx StatusStrip), always-drawn counters.
    for tid, text, what in STRIP_ALWAYS:
        nk = tid in needed_strip
        els.append({"id": f"strip:{tid}", "part": "status strip", "kind": "field", "n": 1, "text": text,
                    "basis": src.cite("frame/parts.tsx", f'testid="{tid}"', who=tid), "needed": nk,
                    "why": f"{what}; the task reads it" if nk else what,
                    "std": STD["141b_ack"] if tid == "st-link" and nk else STD["acp167_emcon"] if tid == "st-emcon" and nk else STD["none"]})
    return els


def action_bar(src: Source, rel: str, items: list[tuple[str, str, str, bool, str]], after: str | None = None) -> list[dict]:
    """Action-bar keys: (key shown, label, anchor in rel, needed, why). Label from the anchor line when present.
    An anchor given as ("sheet", basis) is a key table entry read from the sheet (keys_from): its label
    is the sheet's, and its basis the sheet's line for it."""
    out = []
    for key, label, anchor, needed, why in items:
        lab = label
        if isinstance(anchor, tuple):
            basis = anchor[1]
        else:
            n = src.find(rel, anchor, after)
            if n is not None:
                got = js_str("label", src.lines(rel)[n - 1])
                if got:
                    lab = got
            basis = src.cite(rel, anchor, after, who=f"action:{key}")
        out.append({"id": f"action:{key}", "part": "action bar", "kind": "key", "n": 1, "text": f"{key} {lab}",
                    "basis": basis, "needed": needed,
                    "why": why or ("the key the route takes" if needed else "another act on this screen"),
                    "std": STD["none"]})
    return out


def keys_from(src: Source, rel: str, const: str, keys: list[str], needed: set[str], hidden: set[str] = frozenset()) -> list[tuple]:
    """Action-bar items from a key table (`const`, exported by screens/msg/keys.ts or compose/keys.ts):
    each entry's shown key and label straight from the sheet's key table it names (keys.<table>.<name>),
    cited at the sheet's line for it. A tree with no sheet reads the table's own lines in rel."""
    S = src.sheet_src
    ref = S.inliner.tables.get(const) if S.inliner else None
    items = []
    for name in keys:
        if name in hidden:
            continue
        if ref is not None:
            table, attrs = ref
            entry = attrs.get(name, name)
            e = (S.sheet.keys(table) or {}).get(entry, {})
            shown = e.get("show") or e.get("key") or name
            items.append((shown, e.get("label") or name, ("sheet", S.sheet.key_at(table, entry)), name in needed, ""))
            continue
        n = src.find(rel, f"  {name}: {{", after=f"export const {const}")
        ln = src.lines(rel)[n - 1] if n else ""
        shown = js_str("show", ln) or js_str("key", ln) or name
        items.append((shown, js_str("label", ln) or name, f"  {name}: {{", name in needed, ""))
    return items


def el(src: Source, rel: str, anchor: str, eid: str, kind: str, n: int | None, text: str, needed: bool | int,
       why: str, std: str, part: str = "body", after: str | None = None) -> dict:
    """One body element. needed may be an int: how many of its n are needed."""
    return {"id": eid, "part": part, "kind": kind, "n": n, "text": text,
            "basis": src.cite(rel, anchor, after, who=eid), "needed": needed, "why": why, "std": std}


# --------------------------------------------------------------------------------------------
# Data drawn from the stub core (the routine-case fixture). Counted from the stub's source.
# --------------------------------------------------------------------------------------------
def stub_counts(src: Source) -> dict:
    ls = src.lines("core/stub.ts")
    start = next((i for i, x in enumerate(ls) if "inbox: Row[] = [" in x), None)
    inbox = 0
    if start is not None:
        for x in ls[start + 1:]:
            if x.strip().startswith("];"):
                break
            inbox += x.count("inRow(")
    opt = src.lines("core/stub-optable.ts")
    settings = sum(1 for x in opt if re.match(r"^\s+(op|num|pick|locked)\(", x))
    svc_path = SRC / "core" / "stub-services.json"
    tables = json.loads(svc_path.read_text())["services"] if svc_path.exists() else []
    services = len(tables)
    # The services the stub works at start: the first table it can turn on (core/stub-radio.ts, `worked`).
    worked = [t.get("display_name") or t["service"] for t in tables if t.get("can_turn_on")][:1]
    src.read.add("core/stub-services.json")
    src.files.setdefault("core/stub-services.json", svc_path.read_text().splitlines() if svc_path.exists() else [])
    return {
        "inbox_rows": inbox,
        "inbox_basis": src.cite("core/stub.ts", "inbox: Row[] = ["),
        "settings_rows": settings,
        "settings_basis": src.cite("core/stub-optable.ts", "op('calling'"),
        "services": services,
        "worked_names": worked,
        "services_basis": "apps/gale-web/src/core/stub-services.json",
    }


# The settings screen's read-only "What this box runs with" table (parity/Settings.tsx settingRows):
# one row per entry of its rows array, counted from the source.
def box_rows(src: Source) -> int:
    ls = src.lines("screens/parity/Settings.tsx")
    a = next((i for i, x in enumerate(ls) if "const rows: SettingRow[] = [" in x), None)
    if a is None:
        return 0
    n = 0
    for x in ls[a + 1:]:
        if x.strip().startswith("];"):
            break
        if x.strip() and not x.strip().startswith("//"):
            n += 1
    return n


# --------------------------------------------------------------------------------------------
# Screens: what each shows before the operator acts. Each returns body elements and action bar.
# --------------------------------------------------------------------------------------------
def main_screen(src: Source, layer: str, screens: list[dict], need: set[str]) -> list[dict]:
    """MAIN (screens/Main.tsx) in the routine state: scanner up, no call in, three messages in."""
    R = "screens/Main.tsx"
    P = "screens/main/panels.ts"
    sc = stub_counts(src)
    # MAIN's heading, as the profile's sheet words it (classic names the layer; new says Start).
    sheet_words = src.sheet_src.sheet.text if src.sheet_src.sheet else {}
    heading = sheet_words.get("main-title.operate" if layer == "operate" else "main-title.station",
                              "Operate" if layer == "operate" else "Station setup")
    els = [
        el(src, R, 'data-testid="main-title"', "heading", "row", 1,
           heading, False,
           "MAIN's heading; the title bar's badge names the layer", STD["none"]),
        el(src, R, 'data-testid="main-services"', "services line", "field", 1,
           "Services: " + ", ".join(sc["worked_names"]), False,
           "the services this station works (services_list); no task here acts on it", STD["none"]),
    ]
    if layer == "operate":
        els.append(el(src, R, "To send a message, press <b>c</b>", "operate hint", "row", 1,
                      "To send a message, press c or F2. Received messages: m. Waiting to send: o. Details: n.",
                      "hint" in need, "tells the new operator the key for reading, sending and the outbox", STD["none"]))
    else:
        els.append(el(src, R, "Station setup. These change how the station runs.", "station hint", "row", 1,
                      "Station setup. These change how the station runs. F8 goes back to the operate keys.", False,
                      "says what the layer is", STD["none"]))
    els += [
        el(src, R, 'data-testid="main-rx"', "receiver strip", "row", 1, "", False,
           "the newest RX LOG line per radio of the controller's table (counted as one radio)", STD["none"]),
        el(src, P, "'Scanning - waiting for incoming calls...'", "incoming panel", "row", 4,
           "Scanning Scanning - waiting for incoming calls... window 1/1: own addresses: station AAM491", False,
           "the Incoming panel: title, scanner state, window, own addresses", STD["none"]),
        el(src, R, "nothing yet, from the word log (AMD) or the in box", "received panel", "row", 2 + min(sc["inbox_rows"], 8),
           "Received (3) core log", "received" in need,
           f"title, one row per message (stub: {sc['inbox_rows']} in, {sc['inbox_basis']}; at most 8), core log line",
           STD["none"]),
        el(src, R, "Contacts{hd?.source ?", "contacts panel", "row", 11, "Contacts (lqa) · SINAD/141B",
           11 if "contacts" in need else False,
           "title and up to 10 stations heard, newest first, each with how long ago (panels.ts contactRows max 10)",
           STD["none"]),
        el(src, R, 'data-testid="call-inactive" aria-disabled="true">[ Call ]', "call panel: inactive Call", "row", 2,
           "Call [ Call ] from the Station book: F8, x, b, then l", False,
           "the Call panel's title and an inactive [ Call ] with the route to the Station book, where l places a call (gale-term's draw_call shape)", STD["none"]),
        el(src, R, 'data-testid="call-none">no call in progress', "call panel: no call", "row", 1, "no call in progress",
           1 if "link" in need else False, "says no link or call is in progress", STD["141b_ack"] if "link" in need else STD["none"]),
        el(src, "screens/main/link.ts", "none: 'ALE link: none'", "call panel: ALE link line", "row", 1,
           "ALE link: none", 1 if "link" in need else False,
           "the ALE link line from ale_calls: link up, calling, ended or failed",
           STD["141b_ack"] if "link" in need else STD["none"]),
        el(src, R, 'data-testid="main-signal"', "signal strip", "field", 3, "CH PRAC-A w1/1 SINAD - SYNC none", False,
           "channel, SINAD and clock sync of the scanner", STD["none"]),
    ]
    # Action bar: every screen letter of the layer, plain words only (Main.tsx), then ? Guide.
    items = []
    for s in screens:
        if s["key"] and in_layer(s, layer):
            lab = re.sub(r"\s*\(.*\)$", "", s["label"])
            k = s["key"]
            items.append({"id": f"action:{k}", "part": "action bar", "kind": "key", "n": 1, "text": f"{k} {lab}",
                          "basis": f"apps/gale-web/src/screens.ts:{s['line']}", "needed": f"key:{k}" in need,
                          "why": "the key the route takes" if f"key:{k}" in need else "another screen's key",
                          "std": STD["none"]})
    items.append(el(src, R, "actions.push({ key: '?', label: 'Guide'", "action:?", "key", 1, "? Guide", False,
                    "the guide page", STD["none"], part="action bar"))
    return els + items


def inbox_screen(src: Source) -> list[dict]:
    R = "screens/msg/Inbox.tsx"
    sc = stub_counts(src)
    cols = [("#", False, "the store's record number", "none"),
            ("DTG", True, "identifies the message with its originator", "acp127_dtg"),
            ("Urgency (PREC)", True, "precedence orders handling", "acp127_prec"),
            ("From", True, "the originator", "acp127_lines"),
            ("To", False, "the action addressee; shown again on MSG-VIEW", "acp127_lines"),
            ("Message (MSG ID)", False, "the core's id for the message; / finds by it", "none"),
            ("State", True, "New, Read, Got it: which ones still need reading", "none")]
    els = [el(src, R, "<h1 className={css.h1}>Received (INBOX)</h1>", "heading", "row", 1, "Received (INBOX)", False,
              "the screen's name; the title bar says it too", STD["none"])]
    for letter, words_, anchor in (("M", "Mine only", "chip('mine', 'M'"), ("D", "Confirmed delivery hidden", "chip('hide_delivered', 'D'"),
                                   ("P", "Done shown", "chip('include_processed', 'P'")):
        els.append(el(src, R, anchor, f"toggle {letter}", "field", 1, f"{letter} {words_}", False,
                      "a list filter; off in the routine case", STD["none"]))
    els.append(el(src, R, 'aria-label="Find in Received"', "find box", "field", 1, "/ Find", False,
                  "filters the list by what is typed", STD["none"]))
    for head, need, why, std in cols:
        els.append(el(src, R, f"head: '{head}'", f"column {head}", "field", 1, head, need, why,
                      STD[std] if need or std != "none" else STD["none"]))
    els.append({"id": "message rows", "part": "body", "kind": "row", "n": sc["inbox_rows"], "text": "",
                "basis": sc["inbox_basis"], "needed": sc["inbox_rows"],
                "why": "one row per message received; the operator picks one", "std": STD["none"]})
    keys = keys_from(src, "screens/msg/keys.ts", "INBOX_KEYS",
                     ["read", "gotItQsl", "gotItReceipt", "doneProcessed", "export", "reply", "new", "find", "back"], {"read"})
    keys.insert(5, ("u", "Undo", "export function undoAction", False, "undo the last change made here"))
    bar = []
    for shown, label, anchor, need, why in keys:
        rel = "screens/msg/common.ts" if anchor == "export function undoAction" else "screens/msg/keys.ts"
        after = None if rel.endswith("common.ts") else "export const INBOX_KEYS"
        bar += action_bar(src, rel, [(shown, label, anchor, need, why or ("opens the picked message" if need else ""))], after)
    return els + bar


def view_screen(src: Source) -> list[dict]:
    R = "screens/msg/View.tsx"
    pairs = [("Record (#)", False, "the store's record number", "none"),
             ("DTG", True, "the date-time group", "acp127_dtg"),
             ("Received", False, "when the core stored it as received", "none"),
             ("Stored", False, "when the core last updated it", "none"),
             ("From", True, "the originator", "acp127_lines"),
             ("To", True, "the action addressee", "acp127_lines"),
             ("State", False, "the in-box workflow state; opening it marks it Read", "none"),
             ("Tag", False, "the operator's own tag", "none"),
             ("Got it by (QSL)", False, "who marked it QSL", "acp131_qsl")]
    els = [el(src, R, 'data-testid="view-title"', "heading", "row", 1, "From AAM493: AAM493-3", False,
              "names the sender and the message id; the head says both again", STD["none"])]
    for label, need, why, std in pairs:
        els.append(el(src, R, f"<span>{label}</span>", f"head {label}", "field", 1, label, need, why,
                      STD[std] if (need or std != "none") else STD["none"]))
    els.append(el(src, "screens/msg/rows.ts", "const PROP_NAMES = ['precedence'", "precedence (PROPS tab only)", "field", 0,
                  "", False, "precedence is not in the head: only the PROPS tab and INBOX's column show it", STD["acp127_lines"]))
    els.append(el(src, R, 'role="tablist"', "tabs", "key", 4,
                  "As received (TEXT) Deciphered (DECODED) What happened (EVENTS) Details (PROPS)", 1,
                  "four tabs; the routine case reads the first, open by default", STD["none"]))
    els.append(el(src, R, 'data-testid="view-pane"', "message text", "row", 1, "", 1,
                  "the message as received (data rows: its lines); classification is its first element",
                  STD["acp127_lines"]))
    names = ["gotItQsl", "gotItReceipt", "done", "discard", "export", "copyGroups", "sendAgain", "tag", "correct", "reply", "back"]
    keys = keys_from(src, "screens/msg/keys.ts", "VIEW_KEYS", names, set())
    keys.insert(5, ("u", "Undo", "export function undoAction", False, "undo the last change made here"))
    bar = []
    for shown, label, anchor, need, why in keys:
        rel = "screens/msg/common.ts" if anchor == "export function undoAction" else "screens/msg/keys.ts"
        after = None if rel.endswith("common.ts") else "export const VIEW_KEYS"
        bar += action_bar(src, rel, [(shown, label, anchor, need, why)], after)
    return els + bar


def compose_screen(src: Source) -> list[dict]:
    R = "screens/Compose.tsx"
    els = [el(src, R, ": 'New message (COMPOSE)'}</h1>", "heading", "row", 1, "New message (COMPOSE)", False,
              "the screen's name; the title bar says it too", STD["none"])]
    for label, anchor, std in (("To (call sign)", "htmlFor=\"f-to\"", "am6_j_lines"),
                               ("Subject", "htmlFor=\"f-subject\"", "am6_i_genadmin"),
                               ("Text", "htmlFor=\"f-text\"", "am6_i_genadmin")):
        els.append(el(src, R, anchor, f"input {label}", "field", 1, label, True,
                      "asked of the member (spec section 8)", STD[std] + "; " + STD["spec8"]))
    els += [
        el(src, R, 'htmlFor="f-transport">Transport', "picker Transport", "field", 1, "Transport Automatic (ARQ if linked)", False,
           "on the controller route only: ARQ, non-ARQ or automatic; its default works", STD["none"]),
        el(src, R, "Kind of message (TEMPLATE)", "picker Template", "field", 1, "Kind of message (TEMPLATE) General admin message (GENADMIN_SIMPLE)",
           False, "the form; its default works for a routine message", STD["none"]),
        el(src, R, "Procedure (PROCEDURE)</label>", "picker Procedure", "field", 1, "Procedure (PROCEDURE) 16L station to station, full, the usual one",
           False, "the envelope; its default works", STD["acp127_mandatory"]),
        el(src, R, "Urgency (PRECEDENCE)</label>", "picker Urgency", "field", 1, "Urgency (PRECEDENCE) Routine (PRECEDENCE R)",
           False, "precedence is mandatory in the message; Routine is the default, so it is shown, not needed to act",
           STD["acp127_lines"]),
        el(src, R, "Filled in for you (shown, not asked)", "shown caption", "row", 1, "Filled in for you (shown, not asked): General admin message",
           False, "the table's caption", STD["none"]),
    ]
    # The shown table: GENADMIN_SIMPLE's fields not asked (the stub's formFields, which mirrors the
    # real core's keys), the two addressee keys To fills, and the frame's own rows.
    shown = [
        ("Addressees (heading line)", "core/stub.ts", "{ key: 'routing', label: 'Addressees (heading line)'", "the called stations (format line 2)", "acp127_lines", True),
        ("To (TO lines)", "core/stub.ts", "{ key: 'to', label: 'To (TO lines)'", "action addressees (format line 7)", "am6_j_lines", True),
        ("Precedence", "core/stub.ts", "{ key: 'prec', label: 'Precedence'", "format line 5", "am6_j_lines", True),
        ("Your call sign (after DE)", "core/stub.ts", "{ key: 'originator', label: 'Your call sign (after DE)'", "format line 3, DE", "acp127_lines", True),
        ("From (FM line)", "core/stub.ts", "{ key: 'from', label: 'From (FM line)'", "format line 6", "am6_j_lines", True),
        ("Info copies (INFO lines)", "core/stub.ts", "{ key: 'info', label: 'Info copies (INFO lines)'", "format line 8, only when there are INFO addressees", "acp127_info", False),
        ("Channel letters", "core/stub.ts", "{ key: 'channel', label: 'Channel letters'", "letters after VZCZC; 16L leaves them empty", "acp127_ti", False),
        ("Station to send to over the air", "core/stub.ts", "{ key: 'to_station', label: 'Station to send to over the air'", "the link-level addressee; empty means the first addressee", "none", False),
        ("Break lines at 69 characters", "core/stub.ts", "{ key: 'wrap', label: 'Break lines at 69 characters'", "line breaking, N by default", "none", False),
        ("Exercise name", "core/stub.ts", "{ key: 'exer', label: 'Exercise name'", "an EXER line, optional, empty by default", "am6_i_genadmin", False),
        ("Originator in the MSGID line", "core/stub.ts", "{ key: 'msgid_from', label: 'Originator in the MSGID line'", "the MSGID set's originator", "am6_i_genadmin", True),
        ("Classification", R, 'data-testid="shown-class"><th>Classification</th>', "the security warning, first element of the text (format line 12)", "am6_i_genadmin", True),
        ("Date-time group", R, 'data-testid="shown-dtg"><th>Date-time group</th>', "format line 5", "am6_j_lines", True),
        ("Serial", R, 'data-testid="shown-serial"><th>Serial</th>', "station serial number (format line 3)", "acp127_lines", True),
        ("Route", R, 'data-testid="shown-route"><th>Route</th>', "the core's pinned route", "none", False),
        ("Service", R, 'data-testid="shown-service"><th>Service</th>', "the service the send goes in", "none", False),
        ("Key", R, 'data-testid="shown-key"><th>Key</th>', "the key: none, a plain message", "none", False),
    ]
    for label, rel, anchor, why, std, std_req in shown:
        e = el(src, rel, anchor, f"shown {label}", "field", 1, label, False,
               (why + "; required by the standard, filled in and shown; not needed to act" if std_req else why + "; not needed to act"),
               STD[std])
        e["standard_required"] = std_req
        els.append(e)
    keys = keys_from(src, "screens/msg/keys.ts", "COMPOSE_KEYS", ["send", "pasteCopied", "template", "procedure", "urgency", "back"], {"send"})
    bar = []
    for shown_, label, anchor, need, why in keys:
        bar += action_bar(src, "screens/msg/keys.ts", [(shown_, label, anchor, need, why or ("sends; one question with y" if need else ""))], "export const COMPOSE_KEYS")
    return els + bar


def send_question(src: Source) -> list[dict]:
    R = "screens/Compose.tsx"
    C = "confirm/ConfirmPanel.tsx"
    return [
        el(src, "screens/msg/text.ts", "return replyTo ? `Reply to ${replyTo}: send", "question title", "row", 1,
           'send "NET CHECK" to AAM492', 1, "names subject and addressee", STD["acp127_lines"]),
        el(src, "confirm/gate.ts", "return `This will key the radio on ${modem}.`", "keying line", "row", 1,
           "On your y the core hands it to the station controller over STANAG 5066 SIS, and the controller has gale-key key the radio (EMCON, the caps and the approvals still apply). Nothing is keyed before the y.",
           1, "says the y keys the radio (core spec section 4)", STD["none"]),
        el(src, R, "pinned by the core`", "route line", "row", 1, "Route: controller, pinned by the core", False,
           "the route the core pinned", STD["none"]),
        # Cut before the label's end: classic writes "Urgency:", new "Urgency (PRECEDENCE):" (Task 1.7).
        el(src, R, "`To: ${to}   Urgency", "to and urgency line", "row", 1,
           "To: AAM492 Urgency: Routine (PRECEDENCE R) Form: General admin message Procedure: 16L station to station, full", 1,
           "addressee and precedence checked before the y", STD["acp127_lines"]),
        el(src, R, "`Key: ${keyText}`", "key line", "row", 1, "Key: none (a plain message, signed by this station)", False,
           "the key; none for a plain message", STD["none"]),
        el(src, "screens/msg/text.ts", "export const sendQuestion = (): string => 'Send it?'", "question", "row", 1, "Send it?", 1,
           "the question", STD["none"]),
        el(src, C, "<b>N</b> No (default)", "no button", "key", 1, "N No (default)", False, "the default answer", STD["none"]),
        el(src, C, "<b>y</b> Yes: keyboard only", "yes button", "key", 1, "y Yes: keyboard only", True, "the answer the task gives", STD["none"]),
    ]


def outbox_screen(src: Source) -> list[dict]:
    R = "screens/msg/Outbox.tsx"
    cols = [("#", False, "the store's record number", "none"),
            ("DTG", True, "identifies the message with its originator", "acp126_receipt"),
            ("Urgency (PREC)", False, "precedence; not needed to see arrival", "none"),
            ("To", True, "who it was sent to", "acp126_receipt"),
            ("Message (MSG ID)", False, "the core's id; the receipt's row names it", "none"),
            ("Next to go", False, "place in the sending order", "none"),
            ("State", True, "the link's state: sent, frame ACK, delivered by 5066 ARQ", "acp126_responsible"),
            ("Station receipt (QSL)", True, "the far station's receipt, who and when", "acp126_receipt")]
    els = [el(src, R, "<h1 className={css.h1}>Waiting to send (OUTBOX)</h1>", "heading", "row", 1, "Waiting to send (OUTBOX)", False,
              "the screen's name", STD["none"]),
           el(src, R, 'data-testid="outbox-counts"', "counts", "field", 1, "Waiting 0 Held 0 Failed 0 Receipted 1", False,
              "the outbox's counts", STD["none"]),
           el(src, R, 'aria-label="Find in Waiting to send"', "find box", "field", 1, "/ Find", False, "filters the list", STD["none"])]
    for head, need, why, std in cols:
        els.append(el(src, R, f"head: '{head}'", f"column {head}", "field", 1, head, need, why,
                      STD[std] if (need or std != "none") else STD["none"]))
    els.append({"id": "message rows", "part": "body", "kind": "row", "n": 1, "text": "",
                "basis": src.cite(R, "empty={filter ? 'no message holds that"), "needed": 1,
                "why": "the routine case: the one message sent (the stub's outbox starts empty)", "std": STD["none"]})
    keys = keys_from(src, "screens/msg/keys.ts", "OUTBOX_KEYS", ["read", "hold", "release", "cancel", "sendAgain", "export", "new", "find", "back"], set())
    bar = []
    for shown, label, anchor, need, why in keys:
        bar += action_bar(src, "screens/msg/keys.ts", [(shown, label, anchor, need, why)], "export const OUTBOX_KEYS")
    return els + bar


def settings_screen(src: Source, need: set[str]) -> list[dict]:
    R = "screens/parity/Settings.tsx"
    sc = stub_counts(src)
    nbox = box_rows(src)
    setting = "setting" in need
    els = [
        el(src, R, "<h1 className={css.h1}>Settings (SETTINGS)</h1>", "heading", "row", 1, "Settings (SETTINGS)", False, "the screen's name", STD["none"]),
        el(src, R, "<h2 className={css.panelTitle}>Services</h2>", "services heading", "row", 1, "Services", False, "heading", STD["none"]),
        {"id": "services table", "part": "body", "kind": "row", "n": sc["services"], "text": "", "basis": sc["services_basis"],
         "needed": False, "why": "one row per service the core lists, with its state", "std": STD["none"]},
        el(src, R, "s turns a service off or on. A service off has its channels out", "services note", "row", 1,
           "s turns a service off or on. A service off has its channels out of the scan and every send of it refused; its records stay.",
           False, "how to turn a service off or on", STD["none"]),
        el(src, R, 'data-testid="settings-emcon">Radio silence (EMCON):', "EMCON line", "field", 1,
           "Radio silence (EMCON): off (e turns it on: while on, nothing is sent and every standing grant is revoked).",
           "emcon" in need, "radio silence state and its key", STD["acp167_emcon"]),
        el(src, R, 'data-testid="settings-group"', "group line", "row", 1,
           "Rows go by group: Station, Services, Keying, Display, Traffic, Book.", False, "the groups the rows go in", STD["none"]),
        el(src, "screens/settings/parts.tsx", "{ head: 'Setting', cell:", "settings columns", "field", 4,
           "Setting Value May be Class, gate", 2 if setting else False,
           "Setting and Value are read to change a setting; May be and Class, gate say what it takes", STD["none"]),
        {"id": "settings rows", "part": "body", "kind": "row", "n": sc["settings_rows"], "text": "", "basis": sc["settings_basis"],
         "needed": 1 if setting else False, "why": f"one row per operator setting (stub: {sc['settings_rows']}); the task needs the one it changes",
         "std": STD["none"]},
        el(src, R, "Every setting is yours to change: some at once, some at the next start.", "settings note", "row", 1,
           "Every setting is yours to change: some at once, some at the next start. A row marked locked is one this box refuses: Enter says why. r drops your value.",
           False, "how the table works", STD["none"]),
        el(src, R, "<h2 className={css.panelTitle}>What this box runs with</h2>", "box heading", "row", 1, "What this box runs with", False, "heading", STD["none"]),
        el(src, R, "Read only: they come with the unit, and nothing is typed here.", "box note", "row", 1,
           "Read only: they come with the unit, and nothing is typed here.", False, "says the table below is read only", STD["none"]),
        el(src, R, "const rows: SettingRow[] = [", "box table", "row", nbox, "", False,
           f"{nbox} read-only rows of what the box runs with (gale-term's settings view)", STD["none"]),
    ]
    items = [("Enter", "Change", "{ key: 'Enter', label: 'Change'", setting, "opens the picked setting's box" if setting else ""),
             ("r", "Reset", "{ key: 'r', label: 'Reset'", False, ""),
             ("s", "Services", "{ key: 's', label: 'Services'", False, ""),
             ("a", "ALE answers ON", "{ key: 'a', label: aleOn", False, ""),
             ("e", "Radio silence ON", "{ key: 'e', label: emconOn", "emcon" in need, "turns radio silence on, one question" if "emcon" in need else ""),
             ("n", "Schedule", "{ key: 'n', label: 'Schedule'", False, ""),
             ("c", "Channels", "{ key: 'c', label: 'Channels'", False, ""),
             ("b", "Book", "{ key: 'b', label: 'Book'", False, ""),
             ("p", "Steps", "{ key: 'p', label: 'Steps'", False, ""),
             ("g", "Read again", "{ key: 'g', label: 'Read again'", False, ""),
             ("Esc", "Back", "const back: Action = { key: 'Escape'", False, "")]
    bar = action_bar(src, R, items)
    for b in bar:
        if b["id"] == "action:a":
            b["text"] = "a ALE answers ON"
        if b["id"] == "action:e":
            b["text"] = "e Radio silence ON"
        if b["id"] == "action:Esc":
            b["text"] = "Esc Back"
    return els + bar


def keys_screen(src: Source, after: bool = False) -> list[dict]:
    """KEYS before the load (L is the key) or after it (Keys now and Keys held confirm it)."""
    R = "screens/keys/Keys.tsx"
    els = [
        el(src, R, "<h1 className={css.h1}>Keymasters and cards (KEYS)</h1>", "heading", "row", 1, "Keymasters and cards (KEYS)", False, "the screen's name", STD["none"]),
        el(src, R, 'data-testid="keys-rally"', "rally line", "row", 1, "station AAM491 PRAC TICE FING ERPR, keys now 1, cards 3. Next:", False,
           "the station's fingerprint and counts (rally_status)", STD["none"]),
        el(src, R, 'data-testid="keys-now">Keys now:', "keys now line", "field", 1, "Keys now: PRA01 (PRACTICE-NET, not CNSA 2.0 compliant).", after,
           "the keys current now (rally_status keys_now): what confirms the loaded key is in use", STD["none"]),
        el(src, R, 'data-testid="keys-tape">', "keys held and cipher slot", "field", 2,
           "Keys held: PRA01 (PRACTICE-NET, not CNSA 2.0 compliant). Cipher slot: pna-aes (built in).", 1 if after else False,
           "keys held (keys_list) shows the tape loaded; the cipher slot is not needed to load a tape", STD["none"]),
        el(src, R, "const cols: Column<KeyRow>[] =", "list columns", "field", 4, "List Station Fingerprint Note", False,
           "the keymasters and cards: not needed to load a plain tape", STD["none"]),
        {"id": "keymaster and card rows", "part": "body", "kind": "row", "n": None, "text": "",
         "basis": src.cite("screens/keys/acts.ts", "export function keyRows"), "needed": False,
         "why": "one row per keymaster and card held: data-dependent, NOT DETERMINABLE from source (the walk counts it)",
         "std": STD["none"]},
    ]
    items = [("a", "Accept", "{ key: 'a', label: 'Accept'", False, ""),
             ("x", "Refuse", "{ key: 'x', label: 'Refuse'", False, ""),
             ("c", "Check a card", "{ key: 'c', label: 'Check a card'", False, ""),
             ("L", "Load tape", "{ key: 'L', label: 'Load tape'", not after, "opens the paste box" if not after else ""),
             ("O", "Open tape", "{ key: 'O', label: 'Open tape'", False, ""),
             ("Z", "Zeroize", "{ key: 'Z', label: 'Zeroize'", False, ""),
             ("I", "Install cipher", "{ key: 'I', label: 'Install cipher'", False, ""),
             ("R", "Remove cipher", "{ key: 'R', label: 'Remove cipher'", False, ""),
             ("g", "Read again", "{ key: 'g', label: 'Read again'", False, ""),
             ("Esc", "Back", "{ key: 'Escape', show: 'Esc', label: 'Back'", False, "")]
    return els + action_bar(src, R, items)


def keys_load_box(src: Source) -> list[dict]:
    R = "screens/keys/Keys.tsx"
    A = "screens/settings/acts.ts"
    return [
        el(src, R, 'data-testid="keys-tape-typing-title"', "paste box title", "row", 1,
           "Paste the key tape (it is not shown). Ctrl+Enter asks.", True, "says what to do", STD["none"]),
        el(src, R, 'data-testid="f-tape"', "paste box", "field", 1, "", True, "the tape's text, masked", STD["none"]),
        el(src, R, "run: tapeGo }", "action:Ctrl+Enter", "key", 1, "Ctrl+Enter Load", True, "asks", STD["none"], part="action bar"),
        el(src, R, "{ key: 'Escape', show: 'Esc', label: 'Close', help: 'Close the box without a change.'", "action:Esc", "key", 1, "Esc Close", False, "closes the box", STD["none"], part="action bar"),
        el(src, A, "title: 'Load a key tape',", "question title", "row", 1, "Load a key tape", 1, "the question's title", STD["none"], part="question"),
        el(src, A, "lines: () => [`Load the key tape pasted on KEYS", "question lines", "row", 2,
           "Load the key tape pasted on KEYS (12 line(s); it is not shown). Its keys go into use on this box.", 2,
           "what is loaded, and that its keys go into use", STD["none"], part="question"),
        el(src, "confirm/ConfirmPanel.tsx", "`Type ${expect} on the keyboard, then Enter: ${typed}_`", "typed line", "field", 1,
           "Type LOAD on the keyboard, then Enter:", True, "the typed word", STD["none"], part="question"),
        el(src, A, "then y to load it.`", "question", "row", 1, "Type LOAD, Enter, then y to load it.", 1, "the question", STD["none"], part="question"),
        el(src, "confirm/ConfirmPanel.tsx", "<b>N</b> No (default)", "no button", "key", 1, "N No (default)", False, "the default", STD["none"], part="question"),
        el(src, "confirm/ConfirmPanel.tsx", "<b>y</b> Yes: keyboard only", "yes button", "key", 1, "y Yes: keyboard only", True, "the answer", STD["none"], part="question"),
    ]


def emcon_question(src: Source) -> list[dict]:
    A = "screens/settings/acts.ts"
    return [
        el(src, A, "'Radio silence OFF (EMCON) (SETTINGS)' : 'Radio silence ON (EMCON) (SETTINGS)'", "question title", "row", 1,
           "Radio silence ON (EMCON) (SETTINGS)", 1, "names the act", STD["acp167_emcon"], part="question"),
        el(src, A, "export const emconOnLines = () => [", "question lines", "row", 3,
           "Radio silence: nothing is sent, acks included, until it is turned off. It holds across a restart. "
           "Every standing grant is revoked: machine mode, auto-QSL, routing and ALE answers, in the core and at the station controller and gale-key. "
           "Each grant is given again with its own y after radio silence is off.", 1,
           "what EMCON does; the first line is what the routine case needs", STD["acp121_ack"], part="question"),
        el(src, A, "'Turn radio silence (EMCON) OFF?' : 'Turn radio silence (EMCON) ON?'", "question", "row", 1, "Turn radio silence (EMCON) ON?", 1, "the question", STD["none"], part="question"),
        el(src, "confirm/ConfirmPanel.tsx", "<b>N</b> No (default)", "no button", "key", 1, "N No (default)", False, "the default", STD["none"], part="question"),
        el(src, "confirm/ConfirmPanel.tsx", "<b>y</b> Yes: keyboard only", "yes button", "key", 1, "y Yes: keyboard only", True, "the answer", STD["none"], part="question"),
    ]


def setting_edit(src: Source) -> list[dict]:
    P = "screens/settings/parts.tsx"
    A = "screens/settings/acts.ts"
    return [
        el(src, P, "{s.label}: now {valueText(s)}. Enter asks.", "editor title", "row", 1, "Station name: now NONE. Enter asks.", 1, "the setting and its value now", STD["none"]),
        el(src, P, 'htmlFor="f-setting">New value ({rangeText(s)})', "new value box", "field", 1, "New value (text)", True, "the value typed", STD["none"]),
        el(src, "screens/parity/Settings.tsx", "{ key: 'Ctrl+Enter', label: 'Set', help: \"Asks first, by the setting's gate.", "action:Ctrl+Enter", "key", 1, "Ctrl+Enter Set", False, "Enter in the box does the same", STD["none"], part="action bar"),
        el(src, "screens/parity/Settings.tsx", "const back: Action = { key: 'Escape'", "action:Esc", "key", 1, "Esc Close", False, "closes the box", STD["none"], part="action bar"),
        el(src, A, "title: `Setting ${s.label}`,", "question title", "row", 1, "Setting Station name", 1, "names the setting", STD["none"], part="question"),
        el(src, A, "const setLines = (s: Setting, value: string) => [", "question lines", "row", 3,
           "Station name: NONE becomes HOME. The core applies it at once; appliance.conf is never written. Gate: none.", 2,
           "the change and when it takes effect (applies); the gate line is not needed", STD["none"], part="question"),
        el(src, A, "question: s.gate === 'confirm' ? `Type ${value}, Enter, then y to set it.` : 'Set it?'", "question", "row", 1, "Set it?", 1, "the question", STD["none"], part="question"),
        el(src, "confirm/ConfirmPanel.tsx", "<b>N</b> No (default)", "no button", "key", 1, "N No (default)", False, "the default", STD["none"], part="question"),
        el(src, "confirm/ConfirmPanel.tsx", "<b>y</b> Yes: keyboard only", "yes button", "key", 1, "y Yes: keyboard only", True, "the answer", STD["none"], part="question"),
    ]


def setting_after(src: Source) -> list[dict]:
    A = "screens/settings/acts.ts"
    P = "screens/settings/parts.tsx"
    return [
        el(src, A, "parts.push(r.restart_needed === true ?", "result note", "row", 1,
           "Station name is HOME; in force now", 1,
           "settings_set's reply on the help line: saved, and in force now or at the next start. It goes at the next key (App.tsx clearNote)",
           STD["none"], part="help line"),
        el(src, P, "`${valueText(r)}${r.pendingRestart ?", "value column", "field", 1, "HOME", 1,
           "the row's value as settings_list reads it again; '(next start)' while pending_restart", STD["none"]),
        el(src, P, "`From: ${s.source || '?'}", "detail line", "row", 1,
           "From: operator; applies at once.", 1, "for the picked row: where the value came from (operator = saved) and when it applies",
           STD["none"]),
    ]


def heard_screen(src: Source) -> list[dict]:
    R = "screens/radio/Heard.tsx"
    cols = [("''", "", False, "favourite star"), ("'Station'", "Station", True, "the station"),
            ("'Name'", "Name", False, "favourite's name"), ("'Last heard'", "Last heard", True, "how long ago, not a date"),
            ("'Channel'", "Channel", False, "last channel"), ("'Last day'", "Last day", False, "times heard in the last day"),
            ("'In all'", "In all", False, "times heard in all"), ("'Channels'", "Channels", False, "how many channels"),
            ("'Best SINAD'", "Best SINAD", False, "best SINAD"), ("'Best 141B'", "Best 141B", False, "best 141B score")]
    els = [el(src, R, "<h1 className={css.h1}>Stations heard (HEARD)</h1>", "heading", "row", 1, "Stations heard (HEARD)", False, "the screen's name", STD["none"]),
           el(src, R, 'data-testid="heard-source"', "source line", "row", 1, "from the link quality database", False, "where the list comes from", STD["none"])]
    for anchor, head, need, why in cols:
        els.append(el(src, R, f"{{ head: {anchor}, cell:", f"column {head or 'star'}", "field", 1, head, need, why, STD["none"]))
    els.append(el(src, R, "* a favourite. The favourites come with the box", "favourites note", "row", 1,
                  "* a favourite. The favourites come with the box (favourites.txt) and are not changed here.", False, "explains the star", STD["none"]))
    els.append({"id": "station rows", "part": "body", "kind": "row", "n": None, "text": "",
                "basis": src.cite("core/stub-radio.ts", "case 'heard_stations'"), "needed": 1,
                "why": "one row per station heard: data-dependent, NOT DETERMINABLE from source", "std": STD["none"]})
    items = [("Enter", "Its calls", "{ key: 'Enter', label: 'Its calls'", False, ""),
             ("f", "Favourites only", "{ key: 'f', label: favOnly", False, ""),
             ("g", "Read again", "{ key: 'g', label: 'Read again'", False, ""),
             ("Esc", "Back", "{ key: 'Escape', show: 'Esc', label: 'Back'", False, "")]
    bar = action_bar(src, R, items)
    for b in bar:
        if b["id"] == "action:f":
            b["text"] = "f Favourites only"
    return els + bar


# --------------------------------------------------------------------------------------------
# The tasks: each a route of steps. A step is a screen (or a question panel) and the keys the
# operator presses on it to move on.
# --------------------------------------------------------------------------------------------
def tasks(src: Source, screens: list[dict]) -> list[dict]:
    F = lambda sid, layer, keys=(), strip=(): frame_elements(src, screens, sid, layer, set(keys), set(strip))  # noqa: E731
    rm = lambda: src.cite("ROADMAP.md", "**4. Modem work finished")  # noqa: E731
    out = []

    out.append({
        "id": "a", "task": "read a received message",
        "keys": ["m", "Down", "Enter"],
        "keys_note": "Nothing is picked when INBOX opens (Inbox.tsx B1): Enter alone says 'pick a message first'. Down is not on the action bar (common.ts moveActions bar:false). F3 opens INBOX from any screen.",
        "backed_by": [("list {dir:'in'}", src.cite("screens/msg/Inbox.tsx", "api.list({ dir: 'in'")),
                      ("get {id, read:true} (opening marks it read)", src.cite("screens/msg/View.tsx", "api.get({ id, read: true })"))],
        "available": True,
        "steps": [
            {"screen": "MAIN", "layer": "operate", "press": "m", "elements": F("MAIN", "operate", {"key:m"}) + [e for e in main_screen(src, "operate", screens, {"hint", "key:m", "received"}) if e["part"] != "frame"]},
            {"screen": "MSG-INBOX", "layer": "operate", "press": "Down, Enter", "elements": F("MSG-INBOX", "operate") + inbox_screen(src)},
            {"screen": "MSG-VIEW", "layer": "operate", "press": "(read)", "elements": F("MSG-VIEW", "operate") + view_screen(src)},
        ],
    })
    out.append({
        "id": "b", "task": "send a routine message to one station",
        "keys": ["c", "(type To)", "Tab", "(type Subject)", "Tab", "(type Text)", "Ctrl+Enter", "y"],
        "keys_note": "Five keys beyond typing: c, Tab, Tab, Ctrl+Enter, y. COMPOSE opens with the cursor in To (Compose.tsx refs[firstField] focus). Core spec section 8's bar: under 10.",
        "backed_by": [("compose_form / compose_check / compose_send", src.cite("screens/Compose.tsx", "const chk = await api.compose_check(req);")),
                      ("the send question's y, then the controller keys", src.cite("confirm/gate.ts", "export function keyingLine"))],
        "available": True,
        "steps": [
            {"screen": "MAIN", "layer": "operate", "press": "c", "elements": F("MAIN", "operate", {"key:c"}) + main_screen(src, "operate", screens, {"hint", "key:c"})},
            {"screen": "MSG-COMPOSE", "layer": "operate", "press": "type To, Tab, Subject, Tab, Text, Ctrl+Enter", "elements": F("MSG-COMPOSE", "operate") + compose_screen(src)},
            {"screen": "send question", "layer": "operate", "press": "y", "elements": send_question(src)},
        ],
    })
    out.append({
        "id": "c", "task": "confirm a sent message arrived",
        "keys": ["o"],
        "keys_note": "o or F5 from MAIN; the status strip's counters open OUTBOX by a click. The receipt shows in the row with nothing picked.",
        "backed_by": [("list {dir:'out'}: receipted, receipt {by, at, receipt_id}, core_state, delivery_state",
                       src.cite("core/core-api.json", '"InboxRow": {')),
                      ("status.receipted (the strip's 'receipted N')", src.cite("frame/parts.tsx", "receipted ${n(st?.receipted)}"))],
        "available": True,
        "steps": [
            {"screen": "MAIN", "layer": "operate", "press": "o", "elements": F("MAIN", "operate", {"key:o"}) + main_screen(src, "operate", screens, {"hint", "key:o"})},
            {"screen": "MSG-OUTBOX", "layer": "operate", "press": "(read the row)", "elements": F("MSG-OUTBOX", "operate") + outbox_screen(src)},
        ],
    })
    out.append({
        "id": "d", "task": "see whether the station is linked",
        "keys": [],
        "keys_note": "No key: MAIN's ALE link line and the status strip both say it. They read two sources: the strip status.link.stations (ale-scan's socket, core api.md 'link'), MAIN ale_calls (the station controller).",
        "backed_by": [("ale_calls.linked (MAIN's link line)", src.cite("screens/main/link.ts", "export function linkRows")),
                      ("status.link.stations[].state 'linked' (status strip)", src.cite("frame/parts.tsx", "filter((x) => x.state === 'linked')"))],
        "available": True,
        "not_available_part": {
            "what": "Answer and Decline on an incoming call",
            "why": "MAIN says 'Answer and Decline: not available' (panels.ts). The core's command list has ale_call_prepare/confirm/cancel/release and no answer or decline command; answering is the standing 'ale' grant (SETTINGS a). ROADMAP.md names no Answer/Decline item as not built: NOT DETERMINABLE from the roadmap which stage owns them.",
            "basis": [src.cite("screens/main/panels.ts", "'Answer and Decline: not available"),
                      src.cite("core/core-api.json", '"ale_call_prepare": {"class": "change"}'),
                      src.cite("ROADMAP.md", "The standing mode `ale` is ruled")],
        },
        "steps": [
            {"screen": "MAIN", "layer": "operate", "press": "(read)", "elements": F("MAIN", "operate", (), {"st-link"}) + main_screen(src, "operate", screens, {"link"})},
        ],
    })
    out.append({
        "id": "e", "task": "turn radio silence (EMCON) on",
        "keys": ["F8", "x", "e", "y"],
        "keys_note": "x on the Operate layer is refused: 'Settings (SETTINGS) is under Station setup: press F8 first' (App.tsx). The strip's EMCON counter shows the state on every screen but opens nothing (parts.tsx: no screen prop).",
        "backed_by": [("emcon {on}", src.cite("core/api.ts", "emcon: (on: boolean) => call('emcon', { on })")),
                      ("status.emcon (strip and SETTINGS line)", src.cite("frame/parts.tsx", 'testid="st-emcon"'))],
        "available": True,
        "steps": [
            {"screen": "MAIN", "layer": "operate", "press": "F8", "elements": F("MAIN", "operate", {"F8"}) + main_screen(src, "operate", screens, set())},
            {"screen": "MAIN", "layer": "station", "press": "x", "elements": F("MAIN", "station", {"key:x"}) + main_screen(src, "station", screens, {"key:x"})},
            {"screen": "SETTINGS", "layer": "station", "press": "e", "elements": F("SETTINGS", "station") + settings_screen(src, {"emcon"})},
            {"screen": "EMCON question", "layer": "station", "press": "y", "elements": emcon_question(src)},
        ],
    })
    out.append({
        "id": "f", "task": "find a station heard today",
        "keys": [],
        "keys_note": "MAIN's Contacts shows the 10 heard last, each 'N s/min/h/days ago' (radio/common.ts agoText: hours up to 36 h). No screen gives the UTC date of last heard, so 'today' is worked out against the title-bar clock. Beyond 10 stations: F8, w (HEARD).",
        "backed_by": [("heard_stations: address, last_heard (Unix s), heard_24h", src.cite("screens/radio/Heard.tsx", "last_heard?: number | null;"))],
        "available": True,
        "steps": [
            {"screen": "MAIN", "layer": "operate", "press": "(read Contacts)", "elements": F("MAIN", "operate") + main_screen(src, "operate", screens, {"contacts"})},
        ],
        "alternative": [
            {"screen": "HEARD", "layer": "station", "press": "F8, w", "elements": F("HEARD", "station") + heard_screen(src)},
        ],
    })
    out.append({
        "id": "g", "task": "load or replace a key, and confirm on screen that it is the one in use",
        "keys": ["F8", "j", "L", "(paste)", "Ctrl+Enter", "LOAD", "Enter", "y"],
        "keys_note": "The result line 'loaded: tape T for NET: n key(s) added' is on the help line and goes at the next key. KEYS reads again after (Keys.tsx after()): 'Keys now' and 'Keys held' then show it. Which key a send uses is the template's key field (COMPOSE's Key row), not KEYS: whether 'Keys now' is the key a given send uses is NOT DETERMINABLE from KEYS alone.",
        "backed_by": [("key_import {text}: tape, net, added, already, expired", src.cite("core/core-api.json", '"key_import": {')),
                      ("rally_status.keys_now (current now)", src.cite("core/core-api.json", '"rally_status": {')),
                      ("keys_list (held, usable)", src.cite("core/core-api.json", '"keys_list": {'))],
        "available": True,
        "steps": [
            {"screen": "MAIN", "layer": "operate", "press": "F8", "elements": F("MAIN", "operate", {"F8"}) + main_screen(src, "operate", screens, set())},
            {"screen": "MAIN", "layer": "station", "press": "j", "elements": F("MAIN", "station", {"key:j"}) + main_screen(src, "station", screens, {"key:j"})},
            {"screen": "KEYS", "layer": "station", "press": "L", "elements": F("KEYS", "station") + keys_screen(src, after=False)},
            {"screen": "KEYS load box and question", "layer": "station", "press": "paste, Ctrl+Enter, LOAD, Enter, y", "elements": keys_load_box(src)},
            {"screen": "KEYS after", "layer": "station", "press": "(read Keys now)", "elements": F("KEYS", "station") + keys_screen(src, after=True)},
        ],
    })
    out.append({
        "id": "h", "task": "change a setting, and confirm on screen that it was saved and when it takes effect",
        "keys": ["F8", "x", "Down x n", "Enter", "(type)", "Enter", "y"],
        "keys_note": "Nothing is picked when SETTINGS opens; Down picks the first row, Up and Down are not on the action bar. 'When it takes effect' shows in the question ('The core applies it at once' / 'from the next start'), in the result on the help line (goes at the next key), and for the picked row in the detail line ('applies at once' / 'at the next start'; '(next start)' in Value while pending).",
        "backed_by": [("settings_list rows: value, source, applies, pending_restart", src.cite("screens/settings/rows.ts", "pendingRestart: o.pending_restart === true")),
                      ("settings_set reply: changed, applies, restart_needed", src.cite("screens/settings/acts.ts", "parts.push(r.restart_needed === true"))],
        "available": True,
        "steps": [
            {"screen": "MAIN", "layer": "operate", "press": "F8", "elements": F("MAIN", "operate", {"F8"}) + main_screen(src, "operate", screens, set())},
            {"screen": "MAIN", "layer": "station", "press": "x", "elements": F("MAIN", "station", {"key:x"}) + main_screen(src, "station", screens, {"key:x"})},
            {"screen": "SETTINGS", "layer": "station", "press": "Down x n, Enter", "elements": F("SETTINGS", "station") + settings_screen(src, {"setting"})},
            {"screen": "SETTINGS editor and question", "layer": "station", "press": "type, Enter, y", "elements": setting_edit(src)},
            {"screen": "SETTINGS after", "layer": "station", "press": "(read)", "elements": setting_after(src)},
        ],
    })
    _ = rm
    return out


# --------------------------------------------------------------------------------------------
# Counting
# --------------------------------------------------------------------------------------------
KIND_TO_COUNT = {"key": "keys", "field": "fields", "row": "rows"}


def count_step(elements: list[dict]) -> dict:
    c = {"keys": 0, "fields": 0, "rows": 0, "words": 0, "unknown_rows": 0}
    nd = {"keys": 0, "fields": 0, "rows": 0, "words": 0}
    for e in elements:
        bucket = KIND_TO_COUNT[e["kind"]]
        n = e["n"]
        if n is None:
            c["unknown_rows"] += 1
            n_eff = 0
        else:
            n_eff = n
        c[bucket] += n_eff
        w = words(e["text"])
        c["words"] += w
        need = e["needed"]
        if need is True:
            nd[bucket] += n_eff if n_eff else (1 if e["n"] is None else 0)
            nd["words"] += w
        elif isinstance(need, int) and not isinstance(need, bool) and need > 0:
            nd[bucket] += need
            nd["words"] += w if need >= (n_eff or 1) else round(w * need / max(n_eff, 1))
    return {"visible": c, "needed": nd}


# --------------------------------------------------------------------------------------------
# Findings: ranked by how badly each blocks a new operator. Each names screen and source.
# --------------------------------------------------------------------------------------------
def findings(src: Source) -> list[dict]:
    S = src.cite
    shown = [e for e in compose_screen(src) if "standard_required" in e]
    req = [e["text"] for e in shown if e["standard_required"]]
    opt = [e["text"] for e in shown if not e["standard_required"]]
    return [
        {"rank": 1, "task": "a, c, h", "screen": "MSG-INBOX, MSG-OUTBOX, SETTINGS (every list)",
         "finding": "A list opens with nothing picked, and the keys that pick (Up, Down) are not on the action bar. Enter, the bar's first key, answers 'pick a message first'. A new operator reading the bar has no visible way to pick a row by keyboard.",
         "there_for": "B1: an arrival never moves the selection, so a key never acts on a message the operator did not pick (Inbox.tsx comment). Up/Down are declared bar:false in common.ts; the source gives no reason (NOT DETERMINABLE why).",
         "source": [S("screens/msg/common.ts", "const hidden = (k: Omit<Action, 'run'>, run: () => void): Action"),
                    S("screens/msg/Inbox.tsx", "B1: the selection is a message id"),
                    S("screens/msg/Inbox.tsx", "say('pick a message first: Up and Down move")],
         "suggestion": "Keep B1. Show one bar item 'Up/Down Pick' on list screens; it adds a hint, not a control, and needs nothing from the core.",
         "standard_basis": STD["none"]},
        {"rank": 2, "task": "e, f, g, h", "screen": "MAIN (Operate) -> Station setup",
         "finding": "Four of the eight tasks (radio silence, stations heard beyond MAIN's ten, keys, settings) are only on the Station setup layer. Their letters on Operate MAIN answer 'is under Station setup: press F8 first'. Radio silence's state is on every screen's strip, but the strip item opens nothing.",
         "there_for": "Core spec section 8 keeps Operate to inbox, read, compose, send, outbox and status, and puts everything else behind F8 so a member is not shown it.",
         "source": [S("App.tsx", "is under Station setup: press F8 first"),
                    S("frame/parts.tsx", 'testid="st-emcon"'),
                    S("screens.ts", "{ id: 'SETTINGS'")],
         "suggestion": "No layout change proposed here (the layer split is the spec's). Candidate for the plan: let the strip's EMCON item open SETTINGS as the other counters open their screens; the core already backs emcon and status.emcon.",
         "standard_basis": STD["acp167_emcon"] + "; " + STD["acp121_ack"] + " (EMCON is an operating condition the operator must be able to set and see; neither says where)"},
        {"rank": 4, "task": "d", "screen": "every screen (status strip) and MAIN (link line)",
         "finding": "'Is the station linked' has two answers from two sources: the strip's 'linked X / no link' from status.link (ale-scan's socket) and MAIN's 'ALE link up / ALE link: none' from ale_calls (the station controller). Inference, not measured: they can disagree, and a new operator has no way to know which one rules.",
         "there_for": "MAIN's line is the stage 4 141B operator alert, read from ale_calls as BOOK reads it (link.ts header). Why the strip reads status.link instead is not stated in the source: NOT DETERMINABLE.",
         "source": [S("frame/parts.tsx", "filter((x) => x.state === 'linked')"), S("screens/main/link.ts", "export function linkRows")],
         "suggestion": "Measure first (the walk can read both). If they can disagree, the plan names one source for 'linked' and the other screen shows it from the same field. No new control.",
         "standard_basis": STD["141b_ack"]},
        {"rank": 5, "task": "c", "screen": "MSG-OUTBOX and MSG-VIEW (out)",
         "finding": "Arrival is shown in three terms in one row: the link's state ('Frame ACK received (ACKED)', 'Delivered by 5066 ARQ'), a delivery state ('Delivered', 'Next hop receipted', 'Queued for forwarding') and the 'Station receipt (QSL)' column. Only the last is the far station's receipt. A new operator has to know which one answers 'did it arrive'.",
         "there_for": "Each is a different layer's fact the core reports (frame ACK, 5066 ARQ confirm, ACP receipt). ROADMAP RC-06/RC-07: 'Delivered' shows for queued forwarding and for a next-hop receipt; fix the wording and the state (core).",
         "source": [S("screens/msg/rows.ts", "const OUT_STATES = ["), S("screens/msg/Outbox.tsx", "{ head: 'Station receipt (QSL)'"),
                    S("ROADMAP.md", "*Core, RC-06 and RC-07:*")],
         "suggestion": "Not a removal: all three are core facts. Candidate: order the row so 'Station receipt (QSL)' reads first, and put the help line's state meaning on the row (outStateHelp exists).",
         "standard_basis": STD["acp126_receipt"] + "; " + STD["acp126_responsible"] + "; " + STD["acp131_qsl"]},
        {"rank": 6, "task": "b", "screen": "MSG-COMPOSE",
         "finding": f"To send, the member fills 3 fields; the screen also shows 4 pickers and a 'Filled in for you' table of {len(shown)} rows. {len(req)} of them are elements the standards make part of the message and are not reduction candidates ({', '.join(req)}); {len(opt)} are not ({', '.join(opt)}).",
         "there_for": "Section 8: everything not asked is shown, so the member sees what the core will send.",
         "source": [S("screens/Compose.tsx", "Filled in for you (shown, not asked)"), S("core/stub.ts", "formFields() {")],
         "suggestion": f"Keep the {len(req)} standard rows shown. The other {len(opt)} could fold under one line ('{len(opt)} more, filled in') in a mockup, opened by a key; no core change. Annex I's own note that full plaindress is no longer needed supports showing less of the envelope.",
         "standard_basis": STD["am6_i_genadmin"] + "; " + STD["am6_j_lines"] + "; " + STD["acp127_lines"] + "; " + STD["am6_i_plaindress"] + "; " + STD["spec8"]},
        {"rank": 7, "task": "e, h", "screen": "SETTINGS",
         "finding": "Turning radio silence on needs one line and one key on a screen that first shows a services table, a settings table with 4 columns, notes, and a read-only table of what the box runs with: about 60 rows before the EMCON line's neighbours are read.",
         "there_for": "SETTINGS is the station's one settings screen, built from settings_list so a new setting needs no gale-web release; the read-only table is gale-term's settings view.",
         "source": [S("screens/parity/Settings.tsx", 'data-testid="settings-emcon">Radio silence (EMCON):'), S("screens/parity/Settings.tsx", "<h2 className={css.panelTitle}>What this box runs with</h2>")],
         "suggestion": "Candidate for a mockup: the EMCON line first on SETTINGS (it is already first after Services). The read-only table belongs with DETAILS or HEALTH; the vocabulary/read-only audits decide.",
         "standard_basis": STD["acp167_emcon"]},
        {"rank": 8, "task": "a", "screen": "MSG-VIEW",
         "finding": "The message head shows 9 label-value pairs but not its precedence; precedence is only in the PROPS tab and INBOX's column. Received and Stored times sit beside the DTG.",
         "there_for": "The head is gale-term's view head; precedence lives in the core's props block.",
         "source": [S("screens/msg/View.tsx", "<span>Record (#)</span>"), S("screens/msg/rows.ts", "const PROP_NAMES = ['precedence'")],
         "suggestion": "Add precedence to the head from the in-box row the screen already has (row.prec); no core change. Candidates to fold: Record (#), Stored.",
         "standard_basis": STD["am6_j_lines"] + "; " + STD["acp127_lines"] + "; " + STD["acp127_prec"]},
        {"rank": 9, "task": "h, g", "screen": "help line",
         "finding": "The result of a change ('in force now', 'RESTART NEEDED', 'loaded: n key(s) added') is a note on the help line and goes at the next key. For settings the screen keeps it (Value column, detail line for the picked row); for a key tape KEYS keeps 'Keys now' and 'Keys held' but not which tape was just loaded.",
         "there_for": "The help line carries act results as notes, cleared on the next key (App.tsx); the reason for clearing is not stated in the source (inference: so an old result is not read as new).",
         "source": [S("App.tsx", "if (s.note && cmd.kind !== 'scale') rawDispatch({ type: 'clearNote' });"), S("screens/settings/acts.ts", "if (r.ok) return { text: `loaded: ${tapeLine(r)}` };")],
         "suggestion": "No change to the note. KEYS could mark the keys of the tape just loaded in 'Keys held' (keys_list has tape and from); no core change.",
         "standard_basis": STD["none"]},
        {"rank": 10, "task": "f", "screen": "MAIN Contacts, HEARD",
         "finding": "'Heard today' is not shown as a date: last heard is 'N h ago' up to 36 h, then days. HEARD's 'Last day' column counts the last 24 h, not the UTC day. HEARD's source comment calls it 'An Operate screen' while screens.ts puts it on Station setup.",
         "there_for": "Ago text reads fast for recent stations (gale-term's Contacts).",
         "source": [S("screens/radio/common.ts", "if (s < 36 * 3600) return `${Math.round(s / 3600)} h ago`;"), S("screens/radio/Heard.tsx", "the LQA panel in the Details view). An Operate screen."),
                    S("screens.ts", "{ id: 'HEARD'")],
         "suggestion": "Show last heard as HH:MMZ for today and DD HH:MMZ before (heard_stations gives Unix seconds). Fix the comment or the layer; the naming audit decides which.",
         "standard_basis": STD["none"]},
    ]


# --------------------------------------------------------------------------------------------
# Output
# --------------------------------------------------------------------------------------------
def build(profile: str | None = None) -> tuple[dict, Source]:
    src = Source(SRC, profile)
    # ROADMAP.md and the stub are read through the same reader, rooted at the repo for ROADMAP.
    src.files["ROADMAP.md"] = ROADMAP.read_text(encoding="utf-8").splitlines() if ROADMAP.exists() else []
    src.read.add("ROADMAP.md")
    src.cited_only.add("ROADMAP.md")
    screens = parse_screens(src)
    ts = tasks(src, screens)
    rows = []
    for t in ts:
        steps = []
        tot_v = {"keys": 0, "fields": 0, "rows": 0, "words": 0, "unknown_rows": 0}
        tot_n = {"keys": 0, "fields": 0, "rows": 0, "words": 0}
        for s in t["steps"]:
            c = count_step(s["elements"])
            for k in tot_v:
                tot_v[k] += c["visible"][k]
            for k in tot_n:
                tot_n[k] += c["needed"][k]
            steps.append({"screen": s["screen"], "layer": s["layer"], "press": s["press"], "counts": c,
                          "elements": s["elements"]})
        alt = []
        for s in t.get("alternative", []):
            alt.append({"screen": s["screen"], "layer": s["layer"], "press": s["press"], "counts": count_step(s["elements"]),
                        "elements": s["elements"]})
        rows.append({
            "id": t["id"], "task": t["task"], "available": t["available"],
            "keys_pressed": t["keys"], "keystrokes_beyond_typing": sum(1 for k in t["keys"] if not k.startswith("(") and k != "LOAD"),
            "keys_note": t["keys_note"],
            "backed_by": [{"call": c, "basis": b} for c, b in t["backed_by"]],
            "not_available_part": t.get("not_available_part"),
            "steps": steps, "alternative": alt,
            "total_visible": tot_v, "total_needed": tot_n,
        })
    data = {
        "audit": "4, simple case",
        "source_digest": None,
        "definitions": {
            "keys": "buttons that take a key: key-rail entries, action-bar keys, F-key bar keys, question buttons",
            "fields": "labelled values and boxes: inputs, pickers, label-value pairs, table columns, status-strip counters, title-bar items",
            "rows": "lines of the screen body: list or table data rows, and each line of fixed text",
            "words": "whitespace-separated words of the visible text, keys and labels included; data values (calls, DTGs, message text) are not counted",
            "needed": "what the routine case reads or presses to finish the task; each element says why, and its standard basis",
            "routine fixture": "the stub core's seed data (apps/gale-web/src/core/stub*.ts): 3 messages in, the one message sent out, scanner up, no call, EMCON off; status-strip values representative, not measured",
            "not counted": "status-strip items drawn only when fitted (" + ", ".join(STRIP_SOMETIMES) + "); the TUNER rail entry; COMPOSE's payload-mode and voice pickers (shown only when the service's table offers them)",
        },
        "standards_read": sorted(set(v for k, v in STD.items() if k not in ("none",))),
        "tasks": rows,
        "findings": findings(src),
        "stale_anchors": [],
    }
    data["stale_anchors"] = sorted({json.dumps(x, sort_keys=True) for x in src.stale})
    data["stale_anchors"] = [json.loads(x) for x in data["stale_anchors"]]
    data["source_digest"] = src.digest()
    return data, src


def md_table(rows: list[list[str]]) -> str:
    out = ["| " + " | ".join(rows[0]) + " |", "|" + "|".join("---" for _ in rows[0]) + "|"]
    out += ["| " + " | ".join(r) + " |" for r in rows[1:]]
    return "\n".join(out)


def esc(s: str) -> str:
    return s.replace("|", "\\|").replace("\n", " ")


def render_md(d: dict) -> str:
    L: list[str] = []
    L.append("# UI review, audit 4: the simple case")
    L.append("")
    L.append("Written by `tools/ui_audit/simplecase.py` from the gale-web source. Do not edit by hand: change the "
             "script's data and run it again. Source digest `" + d["source_digest"] + "`.")
    L.append("")
    L.append("For each routine task: the route a new operator takes, and on each screen of it what is visible "
             "before the operator can act, beside what the routine case needs. Every element in the JSON carries "
             "its file:line, why it is needed or not, and its standard basis.")
    L.append("")
    L.append("## How the counts are made")
    L.append("")
    for k, v in d["definitions"].items():
        L.append(f"- **{k}**: {v}.")
    L.append("")
    if d["stale_anchors"]:
        L.append("## STALE anchors")
        L.append("")
        L.append("These anchors are no longer in the source; their elements are counted as written in the script.")
        L.append("")
        for s in d["stale_anchors"]:
            L.append(f"- `{s['file']}`: `{esc(s['anchor'])}` ({s['element']})")
        L.append("")
    L.append("## Per task")
    L.append("")
    rows = [["Task", "Keys pressed (beyond typing)", "Screens", "Keys offered (needed)", "Fields (needed)", "Rows (needed)", "Words (needed)", "Available"]]
    for t in d["tasks"]:
        v, n = t["total_visible"], t["total_needed"]
        unk = f" + {v['unknown_rows']} list(s) of unknown length" if v["unknown_rows"] else ""
        rows.append([f"{t['id']}. {t['task']}", str(t["keystrokes_beyond_typing"]), str(len(t["steps"])),
                     f"{v['keys']} ({n['keys']})", f"{v['fields']} ({n['fields']})", f"{v['rows']}{unk} ({n['rows']})",
                     f"{v['words']} ({n['words']})", "yes" + ("; part not available" if t["not_available_part"] else "")])
    L.append(md_table(rows))
    L.append("")
    L.append("Counts add every step of the route, the frame included (title bar, key rail, action bar, help line, "
             "status strip, F-key bar), because the frame is on screen before the operator acts.")
    L.append("")
    for t in d["tasks"]:
        L.append(f"### {t['id']}. {t['task']}")
        L.append("")
        L.append(f"Keys: `{' '.join(t['keys_pressed']) or '(none)'}`. {t['keys_note']}")
        L.append("")
        L.append("What the core backs:")
        L.append("")
        for b in t["backed_by"]:
            L.append(f"- `{b['call']}` ({b['basis']})")
        if t["not_available_part"]:
            na = t["not_available_part"]
            L.append(f"- **Not available:** {na['what']}. {na['why']} ({', '.join(na['basis'])})")
        L.append("")
        srows = [["Step", "Layer", "Press", "Keys", "Fields", "Rows", "Words"]]
        for s in t["steps"] + [dict(x, screen=x["screen"] + " (alternative)") for x in t["alternative"]]:
            v, n = s["counts"]["visible"], s["counts"]["needed"]
            unk = f" + {v['unknown_rows']}?" if v["unknown_rows"] else ""
            srows.append([s["screen"], s["layer"], esc(s["press"]), f"{v['keys']} ({n['keys']})", f"{v['fields']} ({n['fields']})",
                          f"{v['rows']}{unk} ({n['rows']})", f"{v['words']} ({n['words']})"])
        L.append(md_table(srows))
        L.append("")
        L.append("Needed on this route, with standard basis:")
        L.append("")
        seen = set()
        for s in t["steps"]:
            for e in s["elements"]:
                if e["needed"] and e["needed"] is not False:
                    key = (s["screen"], e["id"])
                    if key in seen:
                        continue
                    seen.add(key)
                    L.append(f"- {s['screen']} / {e['part']} / {esc(e['id'])}: {esc(e['why'])}. `{e['basis']}`. Standard: {esc(e['std'])}")
        L.append("")
    L.append("## Findings, ranked by how badly they block a new operator")
    L.append("")
    frows = [["#", "Task", "Screen", "Finding", "What it is there for", "Suggestion", "Source", "Standard basis"]]
    for f in d["findings"]:
        frows.append([str(f["rank"]), f["task"], esc(f["screen"]), esc(f["finding"]), esc(f["there_for"]), esc(f["suggestion"]),
                      "<br>".join(f"`{x}`" for x in f["source"]), esc(f["standard_basis"])])
    L.append(md_table(frows))
    L.append("")
    L.append("## Standards read")
    L.append("")
    for s in d["standards_read"]:
        L.append(f"- {s}")
    L.append("")
    L.append("ACP 127 US SUP-1 (K) in the library is the one-page correction message only (its text says the ACP 127 "
             "format is no longer used within the DoD); the supplement itself is not in the library, so nothing here "
             "cites it. Message Machine's manual (UserManual.pdf) was read for context only and is not a basis.")
    L.append("")
    return "\n".join(L)


# The per-element detail: simplecase.json keeps each task without its steps, and the findings; the steps go to
# local/ui-audit/simplecase.full.json. --stdout prints the whole.
DETAIL = {"tasks": lambda ts: [{k: v for k, v in t.items() if k != "steps"} for t in ts]}


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--stdout", action="store_true", help="print the JSON; write nothing")
    ap.add_argument("--check", action="store_true", help="exit 1 when docs/ui-review differs from a fresh run")
    ap.add_argument("--out-dir", type=Path, default=OUT)
    ap.add_argument("--full-out", default=None, help="where simplecase.full.json (every step and element, untracked) goes")
    a = ap.parse_args(argv)
    a.out_dir = a.out_dir.resolve()
    names = sheetmod.profiles(str(SRC))
    results = {}
    for p in names:
        d, _ = build(p)
        results[p] = (render_md(d) + "\n", d)
    md, data = sheetmod.combine(names, results, insert_after=1)
    tracked, full = sheetmod.split_full(data, DETAIL)
    js = json.dumps(tracked, indent=1, sort_keys=False, ensure_ascii=False) + "\n"
    if a.stdout:
        sys.stdout.write(json.dumps(data, indent=1, sort_keys=False, ensure_ascii=False) + "\n")
        return 0
    jp, mp = a.out_dir / "simplecase.json", a.out_dir / "simplecase.md"
    if a.check:
        same = jp.exists() and mp.exists() and jp.read_text(encoding="utf-8") == js and mp.read_text(encoding="utf-8") == md
        print("simplecase: up to date" if same else "simplecase: docs/ui-review differs from a fresh run")
        return 0 if same else 1
    a.out_dir.mkdir(parents=True, exist_ok=True)
    jp.write_text(js, encoding="utf-8")
    mp.write_text(md, encoding="utf-8")
    sheetmod.write_full(sheetmod.full_dir(a.full_out, a.out_dir, OUT), "simplecase", full, indent=1, sort_keys=False)
    print(f"wrote {jp} and {mp}; stale anchors: {len(data['stale_anchors'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
