#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Naming audit of the MARSCOMAP operator interface (apps/gale-web), audit 3 of the UI review.

Reads the UI source and writes docs/ui-review/naming.md and docs/ui-review/naming.json:

  A. Features with more than one name across the menu, the title bar, the screen heading, the
     action bars and body text. The grouping is the FEATURES table below; each group states its basis.
  B. Screens whose heading, title-bar label and F-key label differ (SCREEN_NAME_CHECKS).
  C. Every different spelling of a yes/no or on/off value, with file:line and screen (VALUE_FAMILIES).
  D. Words that mean more than one thing (POLYSEMY).

Python 3 standard library only. Deterministic: sorted input, no clock, no absolute paths in the output.

  python3 -I tools/ui_audit/naming.py                 # write both files
  python3 -I tools/ui_audit/naming.py --check         # exit 1 if the files on disk differ from a fresh run
  python3 -I tools/ui_audit/naming.py --src DIR --out DIR

What it reads: the screen style sheet (apps/gale-web/sheets/<profile>/*.json), once per profile, where
the code reads it: each t(), fmt() and keysOf() call is read as the words it draws, at its file:line
(tools/ui_audit/sheet.py), and the screen table's labels, help and F-keys come from the sheet where
screens.ts does not write them. Code not yet converted is read as written. So: operator-visible text
in apps/gale-web/src, outside tests, generated files, the sheet's loader (src/sheet.ts) and
the stub core's data (stub-*.ts are scanned separately and labelled "stub core": they stand in for
the real core's replies, so a spelling there is the core's, not the UI's, until checked against the core).
Strings come from a small lexer (comments dropped; quoted, template and JSX text kept). It is a
heuristic: it does not run the UI. Text the core sends at run time (guide pages, message bodies, error
text) is not in this source and is not seen.
"""
import argparse
import json
import os
import re
import sys

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from untag import untag  # noqa: E402  (the shared normalisation: matching ignores data-testid)
import sheet as sheetmod  # noqa: E402  (the screen style sheet, put back where the code reads it)

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
DEFAULT_SRC = os.path.join("apps", "gale-web", "src")
DEFAULT_OUT = os.path.join("docs", "ui-review")

# ---------------------------------------------------------------------------------------------
# Which screen a source file draws. Basis: apps/gale-web/src/screens/index.tsx (Screen(): id ->
# component) and the import paths there. A file with no entry is "(frame)" if under frame/ or
# App.tsx, "(confirm)" under confirm/, "(core adapter)" under core/, "(shared)" otherwise.
# ---------------------------------------------------------------------------------------------
FILE_SCREENS = {
    "screens/Main.tsx": "MAIN", "screens/main/": "MAIN",
    "screens/Compose.tsx": "MSG-COMPOSE", "screens/compose/": "MSG-COMPOSE",
    "screens/Setup.tsx": "first-run", "screens/Station.tsx": "STATION",
    "screens/msg/Inbox.tsx": "MSG-INBOX", "screens/msg/Outbox.tsx": "MSG-OUTBOX",
    "screens/msg/Pending.tsx": "MSG-PENDING", "screens/msg/View.tsx": "MSG-VIEW",
    "screens/msg/Search.tsx": "MSG-SEARCH", "screens/msg/Activity.tsx": "MSG-ACTIVITY",
    "screens/msg/MonthlyReport.tsx": "MONTHLY", "screens/msg/Reports.tsx": "MSG-REPORTS",
    "screens/resends/": "RESENDS", "screens/bbs/BbsSetup.tsx": "BBS-SETUP",
    "screens/bbs/BbsGuard.tsx": "BBS-GUARD", "screens/bbs/BbsRoutes.tsx": "BBS-ROUTES",
    "screens/bbs/fields.ts": "BBS-SETUP", "screens/bbs/acts.ts": "BBS-SETUP/BBS-ROUTES",
    "screens/bbs/direct.ts": "BBS-SETUP/BBS-ROUTES",
    "screens/tuner/": "TUNER", "screens/training/": "TRAINING",
    "screens/radio/Radio.tsx": "RADIO", "screens/radio/RadioRows.tsx": "RADIO",
    "screens/radio/trim.ts": "RADIO", "screens/radio/acts.ts": "RADIO", "screens/radio/direct.ts": "RADIO",
    "screens/radio/Calls.tsx": "CALLS", "screens/radio/Heard.tsx": "HEARD",
    "screens/radio/Health.tsx": "HEALTH", "screens/radio/Captures.tsx": "CAPTURES",
    "screens/radio/player.ts": "CAPTURES",
    "screens/rxlog/": "RX-LOG", "screens/parity/Details.tsx": "DETAILS",
    "screens/parity/Settings.tsx": "SETTINGS", "screens/settings/acts.ts": "SETTINGS",
    "screens/settings/rows.ts": "SETTINGS", "screens/settings/Identity.tsx": "SETTINGS",
    "screens/settings/Schedule.tsx": "SCHEDULE", "screens/settings/Book.tsx": "BOOK",
    "screens/parity/Help.tsx": "HELP", "screens/parity/NoData.tsx": "NO-DATA",
    "screens/forms/Forms.tsx": "FORMS", "screens/forms/FormEdit.tsx": "FORM-EDIT",
    "screens/forms/gates.ts": "FORMS/FORM-EDIT", "screens/keys/": "KEYS", "screens/net/": "NET",
    "screens/duty/": "DUTY", "screens/chat/": "CHAT", "screens/channels/": "CHANNELS",
    "screens/steps/": "STEPS", "screens/guide/": "guide", "screens/DevConfirm.tsx": "DEV-CONFIRM",
    "screens.ts": "(menu)",
}


def screen_of(rel):
    best = ""
    for k in FILE_SCREENS:
        if (rel == k or (k.endswith("/") and rel.startswith(k))) and len(k) > len(best):
            best = k
    if best:
        return FILE_SCREENS[best]
    if rel.startswith("frame/") or rel == "App.tsx":
        return "(frame)"
    if rel.startswith("confirm/"):
        return "(confirm)"
    if rel.startswith("core/"):
        return "(core adapter)"
    if rel.startswith("screens/msg/"):
        return "(msg shared)"
    return "(shared)"


def is_stub(rel):
    return os.path.basename(rel).startswith("stub")


def skip_file(rel):
    b = os.path.basename(rel)
    if re.search(r"\.(test|spec)\.tsx?$", b) or b.endswith(".gen.ts") or b.endswith(".guard.ts"):
        return True
    if b in ("core-api.gen.ts", "contract.ts", "testid.ts", "testid.gen.ts"):
        return True
    if rel == "sheet.ts":
        return True  # the sheet's loader: its strings are its errors on a broken sheet
    return not b.endswith((".ts", ".tsx"))


# ---------------------------------------------------------------------------------------------
# The lexer. Walks TypeScript/TSX once. Collects string literals, template literals (static parts,
# ${...} replaced by "~") and, for .tsx, JSX text. Comments are dropped. Returns [(line, text, prop)]
# where prop is the identifier before the string ("label", "help", "title", ...) or "" or "jsx".
# ---------------------------------------------------------------------------------------------
def lex(src, tsx):
    out = []
    masked = []  # same length as src: strings and comments blanked, newlines kept
    i, n, line = 0, len(src), 1
    last_sig = ""  # last significant char, for regex-literal detection
    last_word = ""

    def blank(seg):
        return "".join(c if c == "\n" else " " for c in seg)

    def prop_before(pos):
        m = re.search(r"([A-Za-z_][\w]*)\s*[:=]\s*\(?\s*$", src[max(0, pos - 80):pos])
        return m.group(1) if m else ""

    def template(start):
        # returns (end_index, text) for a template literal beginning at src[start] == "`"
        j, parts, depth = start + 1, [], 0
        buf = []
        while j < n:
            c = src[j]
            if c == "\\":
                buf.append(src[j + 1] if j + 1 < n else "")
                j += 2
                continue
            if c == "`":
                parts.append("".join(buf))
                return j + 1, "".join(parts)
            if c == "$" and j + 1 < n and src[j + 1] == "{":
                buf.append("~")
                j += 2
                depth = 1
                while j < n and depth:
                    d = src[j]
                    if d == "`":
                        j, _ = template(j)
                        continue
                    if d == "'" or d == '"':
                        q = d
                        j += 1
                        while j < n and src[j] != q:
                            j += 2 if src[j] == "\\" else 1
                        j += 1
                        continue
                    if d == "{":
                        depth += 1
                    elif d == "}":
                        depth -= 1
                    j += 1
                continue
            buf.append(c)
            j += 1
        return n, "".join(buf)

    while i < n:
        c = src[i]
        if c == "\n":
            line += 1
            masked.append(c)
            i += 1
            continue
        if c == "/" and i + 1 < n and src[i + 1] == "/":
            j = src.find("\n", i)
            j = n if j < 0 else j
            masked.append(blank(src[i:j]))
            i = j
            continue
        if c == "/" and i + 1 < n and src[i + 1] == "*":
            j = src.find("*/", i + 2)
            j = n if j < 0 else j + 2
            seg = src[i:j]
            masked.append(blank(seg))
            line += seg.count("\n")
            i = j
            continue
        if c in "'\"":
            j = i + 1
            buf = []
            while j < n and src[j] != c and src[j] != "\n":
                if src[j] == "\\" and j + 1 < n:
                    buf.append(src[j + 1])
                    j += 2
                else:
                    buf.append(src[j])
                    j += 1
            # a JSX attribute value is also a string; the caller sees prop = attribute name
            out.append((line, "".join(buf), prop_before(i)))
            closed = j < n and src[j] == c
            masked.append(c + blank(src[i + 1:j]) + (c if closed else ""))
            # a quote that does not close on its line (an apostrophe in JSX text) ends at the newline,
            # and the newline is left to the loop, which counts it
            i = j + 1 if closed else j
            last_sig = c
            continue
        if c == "`":
            j, text = template(i)
            seg = src[i:j]
            out.append((line, text, prop_before(i)))
            masked.append(blank(seg))
            line += seg.count("\n")
            i = j
            last_sig = "`"
            continue
        if c == "/" and last_sig in "(,=:[!&|?{};" + "" and last_sig != "":
            # regex literal
            j = i + 1
            incls = False
            while j < n and src[j] != "\n":
                if src[j] == "\\":
                    j += 2
                    continue
                if src[j] == "[":
                    incls = True
                elif src[j] == "]":
                    incls = False
                elif src[j] == "/" and not incls:
                    break
                j += 1
            end = j if j < n and src[j] == "\n" else j + 1  # leave a newline to the loop, which counts it
            masked.append(blank(src[i:end]))
            i = end
            last_sig = ")"
            continue
        masked.append(c)
        if not c.isspace():
            last_sig = c
        i += 1

    m = "".join(masked)
    if tsx:
        # JSX text: after the end of a tag (open, close or self-closing) or a closing brace of a
        # JSX expression, up to the next "<" or "{".
        tag_end = re.compile(
            r"(?:<[A-Za-z][\w.]*(?:\s+[\w:-]+(?:=(?:\{(?:[^{}]|\{(?:[^{}]|\{[^{}]*\})*\})*\}|\"[^\"\n]*\"|'[^'\n]*'))?)*\s*/?>)"
            r"|(?:</[\w.]*>)|(?:<>)|(?:</>)", re.S)
        for mt in tag_end.finditer(m):
            s = mt.end()
            e = s
            while e < len(m) and m[e] not in "<{":
                e += 1
            txt = m[s:e]
            if re.search(r"[A-Za-z]{2}", txt) and not re.search(r"[=;]|=>|&&|\|\||\)\s*\{|\buse[A-Z]|\(null\)|\.includes", txt):
                lead = txt[:len(txt) - len(txt.lstrip())]
                ln = m.count("\n", 0, s + len(lead)) + 1
                out.append((ln, re.sub(r"\s+", " ", txt).strip(), "jsx"))
    return out, m


# ---------------------------------------------------------------------------------------------
# Headings: the text inside <h1>, <h2> and class panelTitle elements, as written (expressions as "~").
# ---------------------------------------------------------------------------------------------
HEAD_RE = re.compile(r"<(h1|h2)\b[^>]*>(.*?)</\1>|className=\{[^}]*\bpanelTitle\b[^}]*\}[^>]*>([^<]*)", re.S)


def headings(src, masked_unused=None):
    res = []
    for m in HEAD_RE.finditer(src):
        raw = m.group(2) if m.group(2) is not None else m.group(3)
        txt = re.sub(r"\{`([^`]*)`\}", lambda k: re.sub(r"\$\{[^}]*\}", "~", k.group(1)), raw)
        txt = re.sub(r"\{'([^']*)'\}", r"\1", txt)
        txt = re.sub(r"\{[^{}]*\?[^{}]*'([^']*)'\s*:\s*'([^']*)'[^{}]*\}", r"\1|\2", txt)
        txt = re.sub(r"\{[^{}]*\}", "~", txt)
        txt = re.sub(r"\s+", " ", txt).strip()
        ln = src.count("\n", 0, m.start()) + 1
        res.append((ln, txt, m.group(1) or "panelTitle"))
    return res


def collect(src_dir, S):
    files = []
    for root, dirs, fs in os.walk(src_dir):
        dirs.sort()
        for f in sorted(fs):
            full = os.path.join(root, f)
            rel = os.path.relpath(full, src_dir).replace(os.sep, "/")
            if not skip_file(rel):
                files.append((rel, full))
    items = []
    for rel, full in files:
        origin = "stub core" if is_stub(rel) else "ui"
        marks = frame_sheet_lines(src_dir, S) if rel == "screens.ts" else set()
        seen = set()
        for n, src in enumerate(S.variants(rel)):
            src = untag(src)
            got = []
            strs, masked = lex(src, rel.endswith(".tsx"))
            for ln, text, prop in strs:
                got.append((ln, text, prop))
            if rel.endswith(".tsx"):
                for ln, text, kind in headings(src):
                    got.append((ln, text, "heading:" + kind))
            # one read of a file per key a template tag names: a string the first read has, or one an
            # earlier read added, is not added again (the first read keeps its repeats, as written)
            for ln, text, prop in got:
                if ln in marks:
                    continue  # screens.ts reads its table from the sheet: frame_items() lists it
                if n and (ln, text, prop) in seen:
                    continue
                items.append({"file": "apps/gale-web/src/" + rel, "rel": rel, "line": ln, "text": text,
                              "prop": prop, "screen": screen_of(rel), "origin": origin})
            seen.update(got)
    if any(rel == "screens.ts" for rel, _ in files):
        items.extend(frame_items(S))
    # screens.ts: the screen a line describes is the id on that line; F-key bar lines are the bar's own.
    sp = os.path.join(src_dir, "screens.ts")
    if os.path.exists(sp):
        ls = open(sp, encoding="utf-8").read().split("\n")
        fl = fkey_lines_of(src_dir, S)
        for it in items:
            if it["rel"] != "screens.ts":
                continue
            ln = it["line"]
            if ln in fl:
                it["screen"] = "(F-key bar)"
                continue
            m = re.search(r"\bid: '([^']+)'", ls[ln - 1]) if ln <= len(ls) else None
            it["screen"] = m.group(1) if m else "(menu)"
    items.sort(key=lambda d: (d["rel"], d["line"], d["prop"], d["text"]))
    return items




# ---------------------------------------------------------------------------------------------
# Operator-visible text. A string counts when it is in a UI file (frame/, screens/, confirm/, App.tsx,
# screens.ts) or one of the few core adapters that build operator wording, and is not a code token.
# ---------------------------------------------------------------------------------------------
UI_CORE = ("core/scanner.ts", "core/services.ts", "core/steps.ts", "core/training.ts",
           "core/outbox-states.ts", "core/expect.ts")
IGNORE_PROPS = {"data-testid", "testid", "className", "id", "htmlFor", "type", "kind", "key", "role", "style",
                "step", "layer", "fkey", "Layer", "name", "autoComplete", "href", "src", "show"}


def operator_text(it):
    if it["origin"] != "ui":
        return False
    rel = it["rel"]
    if rel.startswith("core/") and rel not in UI_CORE:
        return False
    if it["prop"] in IGNORE_PROPS:
        return False
    t = it["text"]
    if re.match(r"^[./@]", t) or (re.fullmatch(r"[\w./-]+", t) and ("." in t or "/" in t)):
        return False
    return bool(re.search(r"[A-Za-z]", t))


def surface_of(it, fkey_lines):
    rel, prop = it["rel"], it["prop"]
    if prop == "heading:h1":
        return "screen heading"
    if prop.startswith("heading:"):
        return "panel heading"
    if rel == "screens.ts":
        if it["line"] in fkey_lines:
            return "F-key bar" if prop == "label" else "F-key help"
        if prop == "label":
            return "menu + title bar"
        if prop == "help":
            return "help line (menu)"
        return "body text"
    if rel == "frame/parts.tsx" and prop in ("", "label", "jsx", "help"):
        return "status strip / frame"
    if prop == "label":
        return "action bar"
    if prop == "help":
        return "help line"
    return "body text"


def fkey_lines_of(src_dir, S):
    """Lines of screens.ts that hold the F-key bar's own labels: fkeyBar()'s body, and the entries of
    FKEY_ACTIONS where the bar's words are the sheet's."""
    p = os.path.join(src_dir, "screens.ts")
    ls = open(p, encoding="utf-8").read().split("\n")
    start = next((i for i, l in enumerate(ls) if l.startswith("export function fkeyBar")), len(ls))
    end = next((i for i in range(start, len(ls)) if ls[i].startswith("}")), len(ls))
    out = set(range(start + 1, end + 2))
    for f in sheetmod.fkey_bar("\n".join(ls), S.sheet):
        if f["action"] is not None:
            out.add(f["line"])
    return out


def frame_sheet_lines(src_dir, S):
    """Lines of screens.ts whose strings are the sheet's reads, not words: the calls that read the
    sheet and, when the F-key bar's words are the sheet's, fkeyBar() and the FKEY_ACTIONS entries (their
    strings are action names and layers). frame_items() lists the words those lines draw."""
    out = set(S.mark_lines("screens.ts"))
    if any(f["action"] is not None for f in sheetmod.fkey_bar(S.raw("screens.ts"), S.sheet)):
        out |= fkey_lines_of(src_dir, S)
    return out


def sheet_at(S, *path):
    """Where the sheet entry at path (section, key, ...) is written: "<sheet file>:<line>", the line that
    holds its words; "" when the sheet has no such entry."""
    if not S.sheet:
        return ""
    for rel, text in S.sheet.files:
        ln = sheetmod.key_lines(text, len(path)).get(tuple(path))
        if ln:
            return "%s:%d" % (rel, ln)
    return ""


def fkey_entries(f):
    """The sheet's key-table actions an F-key of fkey_bar() reads, in the order of its labels."""
    return ["layer-station", "layer-operate"] if f["action"] == "layer" else [f["action"]]


def frame_items(S):
    """The screen table's and the F-key bar's words that screens.ts reads from the sheet, as the items
    the literals were before the move: a label and a help per screen at its row, and a label and a
    help per F-key at its entry. Each is cited ("at") at the sheet line that holds its words; its
    row's line stays its line, which says which screen and which surface it is on."""
    out = []
    raw = S.raw("screens.ts")
    for r in sheetmod.screens_table(raw, S.sheet):
        if r["label_from"] != "sheet":
            continue
        for prop, text, ln, tag in (("label", r["label"], r["line"], "screen-%s" % r["id"]),
                                    ("help", r["help"], r["help_line"], "screen-%s.help" % r["id"])):
            if text:
                out.append({"file": "apps/gale-web/src/screens.ts", "rel": "screens.ts", "line": ln, "text": text,
                            "prop": prop, "screen": "(menu)", "origin": "ui", "at": sheet_at(S, "text", tag)})
    for f in sheetmod.fkey_bar(raw, S.sheet):
        if f["action"] is None:
            continue
        for prop, vals in (("label", f["labels"]), ("help", f["helps"])):
            for text, action in zip(vals, fkey_entries(f)):
                if text:
                    out.append({"file": "apps/gale-web/src/screens.ts", "rel": "screens.ts", "line": f["line"],
                                "text": text, "prop": prop, "screen": "(menu)", "origin": "ui",
                                "at": sheet_at(S, "keys", "fkeys", action, prop)})
    return out


# ---------------------------------------------------------------------------------------------
# A. FEATURES. One row per feature the operator can name. Each name is a regex; a hit is one
# operator-visible string that uses that name. Basis: the feature is one thing in the source (same
# core call or same screen); the basis line says which. Standard: what the standards library says
# (page numbers are PDF page indexes in the file named; "none found" means a search of
# ACP 121/125/127/131/167, MIL-STD-188-141B, STANAG 5066 Main and MIL-STD-187-721D text found no term).
# ---------------------------------------------------------------------------------------------
F_ = []


def feature(fid, title, basis, names, standard, ruling=""):
    F_.append({"id": fid, "title": title, "basis": basis, "names": names, "standard": standard, "ruling": ruling})


feature("radio-silence", "Radio silence / EMCON",
        "One control: core call `emcon` (core/api.ts:256), SETTINGS e, status strip st-emcon.",
        [("radio silence", r"[Rr]adio silence|RADIO SILENCE"),
         ("EMCON alone", r"^(?!.*[Rr]adio silence).*\bEMCON\b"),
         ("silence (bare)", r"(?<![Rr]adio )\b[Ss]ilence\b")],
        "ACP 167(I) pdf p170 defines Radio Silence and pdf p102 defines Emission Control (EMCON) as two terms; "
        "MIL-STD-188-141B pdf p329 (AMD table) names the state \"Commencing EMCON\". The standards name both; "
        "none makes one a synonym of the other.",
        "Converge on the one fixed pairing the UI already uses most, \"Radio silence (EMCON)\", at every place; both terms are standard.")
feature("inbox", "Received messages list",
        "One screen: MSG-INBOX (screens.ts:27), F3, MAIN panel \"Received\".",
        [("Received (INBOX)", r"Received \(INBOX\)"), ("INBOX/Inbox", r"\b(INBOX|Inbox|inbox)\b"),
         ("Received messages / messages received", r"[Rr]eceived messages|messages received|messages that came in"),
         ("incoming", r"\b[Ii]ncoming (message|traffic)")],
        "none found (no standard names a message list screen). ACP 167 pdf p39 defines Acknowledgement, not an inbox.")
feature("precedence", "Precedence (message urgency)",
        "One field: the message precedence (Routine, Priority, Immediate, Flash): Compose's PRECEDENCE field, the INBOX/OUTBOX column, MSG-VIEW's row, the SEARCH field `prec`.",
        [("Urgency", r"\b[Uu]rgency\b"), ("Precedence", r"\b[Pp]recedence\b|\bPRECEDENCE\b")],
        "ACP 127(G) pdf p27 (PRECEDENCE: ROUTINE, PRIORITY, IMMEDIATE, FLASH with prosign letters; para 150b: FLASH Z, IMMEDIATE O, PRIORITY P, ROUTINE R) and Annex B, format line 5 \"Precedence; Date-Time Group\"; ACP 121(I) pdf p37-39; ACP 167(I) pdf p160 defines Precedence; "
        "AM 6 Net Plan Annex I (Text Message Formats and Reports, SEP 2019, Distribution A) pdf p21; locator only (FOUO): AM 6 Net Plan Annex J (Message Procedures, MAR2016) pdf p6. No standard uses \"urgency\" for it.",
        "The standard's name is precedence. \"Urgency\" is a plain-English rename of a standard term: converge on \"Precedence\" everywhere.")
feature("outbox", "Messages waiting to go",
        "One screen: MSG-OUTBOX (screens.ts:34), F5, status strip counter st-queued.",
        [("Waiting to send (OUTBOX)", r"Waiting to send"), ("OUTBOX/Outbox", r"\b(OUTBOX|Outbox|outbox)\b"),
         ("waiting N (strip)", r"^waiting "), ("the queue / send queue", r"\b(the|send|resend) queue\b"),
         ("Messages waiting to go", r"[Ww]aiting to go")],
        "none found.")
feature("activity", "Message activity log",
        "One screen: MSG-ACTIVITY (screens.ts:39), F7.",
        [("What happened (ACTIVITY)", r"What happened \(ACTIVITY\)"), ("What happened (IN/OUT)", r"What happened \(IN/OUT\)"),
         ("ACTIVITY", r"\bACTIVITY\b")],
        "none found.")
feature("resends", "Parts asked for again",
        "One screen: RESENDS (screens.ts:44), F11.",
        [("Parts asked for again (RESENDS)", r"Parts asked for again"), ("Resends / RESENDS", r"\b(Resends|RESENDS)\b|resend queue"),
         ("send it again", r"[Ss]end (it|them) again")],
        "ACP 167(I) pdf p174: \"Retransmission. The repetition of a message which was previously transmitted\"; locator only (FOUO): AM 6 Net Plan Annex J (Message Procedures, MAR2016) pdf p9; "
        "the UI uses RETRANSMIT (View) for whole messages and RESENDS for parts: two names for related acts.")
feature("book", "Station / address book",
        "One store: the core's station book (core/calls.ts book_list); BOOK screen and the address lookups in Compose, FormEdit, BBS-ROUTES read the same call.",
        [("Station book", r"[Ss]tation book|\bBOOK\b"), ("address book", r"[Aa]ddress book")],
        "none found.")
feature("heard", "Stations heard",
        "Same core view as HEARD (screens.ts:50); MAIN panel \"Contacts\" (screens/Main.tsx:231) draws the heard list (hd = heard data), DETAILS panel \"Stations heard best\".",
        [("Stations heard", r"Stations heard|stations heard"), ("Contacts", r"\bContacts\b")],
        "none found. (LQA is a standard term: MIL-STD-188-141B pdf p10.)")
feature("machine-mode", "Machine mode (BBS)",
        "One screen: BBS-SETUP (screens.ts:46) and the core call bbs_set machine_mode.",
        [("Answer by itself", r"Answer by itself"), ("Machine mode / MACHINE MODE", r"[Mm]achine mode|MACHINE MODE"),
         ("BBS", r"\bBBS\b")],
        "none found. Predecessor term: the Message Machine manual (UserManual.pdf, \"MACHINE MODE\", line 400 of its text) uses Machine Mode; context only, not a standard.")
feature("guard", "Guard list",
        "One screen: BBS-GUARD (screens.ts:47).",
        [("Calls we deliver for", r"[Cc]alls we deliver for|delivers? for"), ("Guard list / GUARD LIST", r"[Gg]uard list|GUARD LIST")],
        "none found.")
feature("routing", "Routing rules",
        "One screen: BBS-ROUTES (screens.ts:48), F9.",
        [("Pass traffic on", r"[Pp]ass traffic on"), ("Routing / ROUTING", r"\bRouting\b|\bROUTING\b|\brouting\b")],
        "ACP 127(G) uses routing line / routing indicator (RI) for message routing (pdf p28); no term for the rule list. ACP 193(A) is the ALE ground routing protocol.")
feature("training", "Training (practice) mode",
        "One mode: core call `training` (core/training.ts), TRAINING screen, title-bar TRAINING.",
        [("Practice traffic / practice store", r"\b[Pp]ractice\b"), ("Training / TRAINING", r"\bTraining\b|\bTRAINING\b|\btraining\b"),
         ("Exercise", r"\bExercise\b")],
        "ACP 167(I) pdf p202 defines \"Training. The process in which a receiving modem achieves equalization with a transmitting modem\"; "
        "pdf p106 defines \"Exercise, Communications\" for traffic sent to evaluate procedures and training. "
        "TRAINING for practice traffic collides with the standard's modem meaning; the standard's term for practice traffic is exercise. "
        "AM 6 Net Plan Annex I (Text Message Formats and Reports, SEP 2019, Distribution A) pdf p3.",
        "Converge on the standard's term for practice traffic, exercise. The UI already uses \"Exercise\" in the SCHEDULE column.")
feature("scanner", "The radio / scanner",
        "One subsystem: the scanner (screens.ts:53 RADIO), title-bar state word, MAIN strip.",
        [("scanner", r"\b[Ss]canner\b"), ("radio side", r"\bradio side\b"), ("RADIO (id)", r"\(RADIO\)|\bRADIO\b")],
        "MIL-STD-188-141B pdf p113 uses scanning/sounding for the ALE scan; the state words Scanning and Hold come from gale-term (screens/parity/Help.tsx:15).")
feature("settings", "Settings / setup",
        "Station configuration: SETTINGS (screens.ts:62), layer F8 \"Station setup\", first-run SETUP, STATION screen.",
        [("Settings / SETTINGS", r"\bSettings\b|\bSETTINGS\b|\bsettings\b"), ("Station setup", r"[Ss]tation setup"),
         ("SETUP / First start", r"\bSETUP\b|First start"), ("set up (verb)", r"\bset up\b")],
        "none found.")
feature("key-service", "The keying service",
        "One daemon: gale-key (frame/fit.ts, screens/Station.tsx).",
        [("gale-key", r"\bgale-key\b"), ("keying service", r"keying service"), ("the key", r"waiting for the key|written and waiting for the key")],
        "none found. NISP baseline (nisp.txt pdf p51) lists STANAG 5066 as the HF link standard; a \"controller\" is not named there as a UI term.")
feature("call-sign", "Call sign",
        "The station identity string.",
        [("call sign", r"\b[Cc]all signs?\b"), ("callsign", r"\b[Cc]allsigns?\b"), ("call (alone)", r"\b(Your|This|its|own|the) call\b|\bcall not set|\bMachine call\b|^Call$")],
        "ACP 167(I) pdf p59 spells it \"Call Sign\" (two words), as does AM 6 Net Plan of 4 Jan 2021 pdf p4 (4.1.1; section 4.1 is headed \"Radio Station Call Signs\") and AR 25-6 (3 Jan 2014), which also spells it as two words. Locator only (FOUO): AM 6 Net Plan Annex A (Army MARS Call Sign System, APR2018) A.1.2, pdf p1.")
feature("receipt", "Receipt / acknowledgement",
        "One act: the station receipt (QSL) and the frame ACK.",
        [("QSL", r"\bQSL\b|auto QSL"), ("receipt", r"\breceipts?\b"), ("ACK", r"\bACKs?\b"), ("acknowledge", r"[Aa]cknowledg")],
        "ACP 131(F) pdf p35: QSL = \"I am acknowledging receipt\"; ACP 167(I) pdf p39 defines Acknowledgement. A frame ACK is a 5066/ARQ term (S5066 Main pdf p3). ACP 131(F) ZEV: \"Request you acknowledge message.\" Locator only (FOUO): AM 6 Net Plan Annex J (Message Procedures, MAR2016) pdf p9.")
feature("recordings", "Recordings",
        "One screen: CAPTURES (screens.ts:57).",
        [("Recordings", r"\bRecordings?\b|\brecordings?\b"), ("CAPTURES / captures", r"\bCAPTURES\b|\b[Cc]aptures?\b")],
        "none found.")


# ---------------------------------------------------------------------------------------------
# D. Words that carry more than one meaning (polysemy). Senses are hand-written regexes.
# ---------------------------------------------------------------------------------------------
POLYSEMY = [
    ("key", "\"key\" for a keyboard key, for keying the transmitter, and for a cryptographic key",
     [("keyboard key", r"key map|\bShift\+F1 Keys|[Pp]ress [A-Za-z] |\bF-key|keys on the left|keyboard"),
      ("keying the transmitter", r"\bkeys? the radio|\bkeyed\b|\bkeying\b|never keys|keys nothing|\bkeys? (it|both|in)\b"),
      ("cryptographic key / keymaster", r"[Kk]eymaster|key tape|fingerprint|\bKey:|\bkey (is|for) "),
      ("gale-key (the service)", r"gale-key")],
     "ACP 167(I) pdf p59-60 defines \"Call Sign\"; no standard fixes a UI word for keyboard key vs keying (keying = transmitter on, ACP 125/131 use PTT/transmit)."),
    ("link", "\"link\" for the radio link to a station and for the connection to the message core",
     [("ALE link to a station", r"\blinked\b|\bno link\b|\(LINK\)|Link control|ALE link"),
      ("core / scanner connection", r"link (up|DOWN)|CORE DOWN|decoder link|\bthe link\b"),
      ("link-gate setting", r"[Ll]ink-gate|[Ss]end only with a link")],
     "MIL-STD-188-141B pdf p55 (Linked State) fixes link for ALE only."),
    ("training", "\"training\" for the practice store and, in the standard, modem equalization",
     [("practice store / mode", r"\b[Tt]raining\b|TRAINING"), ("modem training (standard sense)", r"equaliz|modem training")],
     "ACP 167(I) pdf p202."),
    ("call", "\"call\" for an ALE call, a call sign, and a station's machine call",
     [("an ALE call (event)", r"\bcalls? (heard|to|from)\b|\bCalls\b|called this station"),
      ("a call sign (identity)", r"\b(Your|This|its|own|the) call\b|call not set|\bMachine call\b"),
      ("to call (act)", r"\bl calls\b|call-up|\bCall\b(?! sign)")],
     "ACP 167(I) pdf p59: Call Sign. 141B: ALE call."),
    ("message", "\"message\" vs \"traffic\" vs \"tape\" for what is sent",
     [("message", r"\bmessages?\b"), ("traffic", r"\btraffic\b"), ("tape / bundle", r"\btapes?\b|\bbundles?\b")],
     "ACP 167(I) pdf p202: \"Traffic (Communication). All transmitted and received messages.\" pdf p140: Message."),
]


# ---------------------------------------------------------------------------------------------
# C. VALUES. Every yes/no and on/off spelling the operator sees. Two detectors:
#   1. a ternary of two string literals whose words are boolean words (generic, finds new spellings);
#   2. VALUE_RULES: literal sites that are not ternaries.
# ---------------------------------------------------------------------------------------------
BOOL_WORDS = {"yes", "no", "y", "n", "on", "off", "enabled", "disabled", "ok", "✓", "✗",
              "[x]", "[ ]", "active", "inactive"}
# a spelling's family: what the value answers
FAMILY = {
    "yesno": "yes/no (a field's answer)",
    "onoff": "on/off (a mode's state)",
    "mark": "pass/fail mark",
    "other": "other two-state wording",
}


def bool_side(x):
    """One side of a ternary is a boolean word, optionally followed by ':' text or '(...)'."""
    m = re.match(r"^(\S+?)(?::.*|\s*\(.*)?$", x.strip())
    return bool(m) and m.group(1).lower().strip("[]") in BOOL_WORDS and not re.match(r"^(no|yes|on|off)\s+\w", x.strip(), re.I) or x.strip() in ("✓", "✗")


def family_of(a, b):
    w = {a.split(" ")[0].lower().strip("[]"), b.split(" ")[0].lower().strip("[]")}
    if w & {"yes", "no", "y", "n"}:
        return "yesno"
    if w & {"on", "off", "enabled", "disabled", "active", "inactive"}:
        return "onoff"
    if w & {"✓", "✗", "ok"}:
        return "mark"
    return "other"


VALUE_RULES = [
    # (family, spelling, file regex, line regex, what it shows)
    ("yesno", "Yes / No (button labels)", r"^confirm/ConfirmPanel\.tsx$", r"Yes: keyboard only|No \(default\)", "the confirm question's two buttons"),
    ("yesno", "y key = yes, any other key = no", r"^(screens/parity/Help\.tsx|confirm/ConfirmPanel\.tsx)$", r"yes to a question|press y on the keyboard", "the answer key for every question"),
    ("yesno", "yes / no (SETTINGS bool rows)", r"^screens/settings/rows\.ts$", r"\['yes', 'no'\]|'yes or no'", "a bool settings row's value and its entry hint (values come from the core: api.md:1132)"),
    ("yesno", "Y / N (typed answer on forms)", r"^screens/forms/", r"\bY/N\b|'Y'|'N'|yesno", "a yes/no form field"),
    ("mark", "✓ / ✗ (byte check)", r"^screens/check\.ts$", r"CHECK_MARK = ", "the re-encode byte check on a message"),
    ("onoff", "ON / off (mixed case in one value)", r"^screens/parity/Settings\.tsx$", r"\? 'ON' : 'off'", "radio silence and ALE answers state"),
    ("onoff", "auto QSL / off (choice)", r"^screens/bbs/fields\.ts$", r"\['auto', 'auto QSL'\], \['off', 'off'\]", "the Acknowledge field"),
    ("onoff", "ON / OFF (in a button label)", r"^screens/bbs/BbsRoutes\.tsx$", r"'Routing OFF' : 'Routing ON'", "action-bar label"),
    ("other", "[x] work / [ ] off (service pick)", r"^screens/settings/Services\.tsx$", r"\[x\] work", "which services are picked"),
    ("other", "KEYED / not keyed", r"^screens/radio/RadioRows\.tsx$", r"'KEYED' : 'not keyed'", "whether a radio is keyed"),
    ("other", "by itself / by hand (auto open)", r"^screens/settings/Schedule\.tsx$", r"'by itself' : 'by hand'", "net auto-open"),
    ("other", "On roster / Off roster", r"^screens/net/Net\.tsx$", r"'Off roster' : 'On roster'", "net check-in roster"),
    ("other", "working-state words (running, stopped)", r"^screens/radio/Captures\.tsx$|^frame/radio-state\.ts$", r"'stopped'|'running'", "player / scanner log state"),
]

TERN = re.compile(r"\?\s*(?:\(?)\s*(['\"`])((?:(?!\1).){1,40})\1\s*:\s*(['\"`])((?:(?!\3).){1,40})\3")


def nocomment_lines(src, rel):
    _, masked = lex(src, rel.endswith(".tsx"))
    # masked has strings blanked; we need strings kept, so rebuild: blank only comments
    out, i, n = [], 0, len(src)
    res = []
    while i < n:
        c = src[i]
        if c in "'\"`":
            q, j = c, i + 1
            while j < n and src[j] != q:
                j += 2 if src[j] == "\\" else 1
                if q != "`" and j < n and src[j] == "\n":
                    break
            res.append(src[i:j + 1])
            i = j + 1
            continue
        if c == "/" and i + 1 < n and src[i + 1] == "/":
            j = src.find("\n", i)
            j = n if j < 0 else j
            res.append(" " * (j - i))
            i = j
            continue
        if c == "/" and i + 1 < n and src[i + 1] == "*":
            j = src.find("*/", i + 2)
            j = n if j < 0 else j + 2
            res.append("".join("\n" if ch == "\n" else " " for ch in src[i:j]))
            i = j
            continue
        res.append(c)
        i += 1
    return "".join(res).split("\n")


def ui_files(src_dir):
    for root, dirs, fs in os.walk(src_dir):
        dirs.sort()
        for f in sorted(fs):
            rel = os.path.relpath(os.path.join(root, f), src_dir).replace(os.sep, "/")
            if skip_file(rel):
                continue
            core_ok = (not rel.startswith("core/")) or rel in UI_CORE or is_stub(rel)
            if core_ok:
                yield rel, os.path.join(root, f)


def value_sites(src_dir, S):
    sites = []
    for rel, full in ui_files(src_dir):
        src = untag(S.text(rel))
        lines = nocomment_lines(src, rel)
        origin = "stub core" if is_stub(rel) else "ui"
        for ln, line in enumerate(lines, 1):
            for m in TERN.finditer(line):
                a, b = m.group(2), m.group(4)
                if a != b and bool_side(a) and (bool_side(b) or b in ("-", "?")) or a != b and bool_side(b) and a in ("-", "?"):
                    sites.append({"family": family_of(a, b), "spelling": "%s / %s" % (a, b), "file": "apps/gale-web/src/" + rel,
                                  "line": ln, "screen": screen_of(rel), "origin": origin, "how": "ternary",
                                  "snippet": line.strip()[:160]})
            if not is_stub(rel):
                for fam, sp, frx, lrx, what in VALUE_RULES:
                    if re.search(frx, rel) and re.search(lrx, line):
                        sites.append({"family": fam, "spelling": sp, "file": "apps/gale-web/src/" + rel, "line": ln,
                                      "screen": screen_of(rel), "origin": "ui", "how": "rule: " + what,
                                      "snippet": line.strip()[:160]})
            if is_stub(rel):
                # stub core's own value spellings: bool settings 'yes'/'no', pick on/off (mirrors the core)
                if re.search(r"'bool', 'no'|'bool', 'yes'|\['on', 'off'\]|'bool'", line) and "op(" in line:
                    sites.append({"family": "yesno" if "'bool'" in line else "onoff",
                                  "spelling": "yes / no (core bool setting, stub)" if "'bool'" in line else "on / off (core pick setting, stub)",
                                  "file": "apps/gale-web/src/" + rel, "line": ln, "screen": "SETTINGS", "origin": "stub core",
                                  "how": "stub core row", "snippet": line.strip()[:160]})
    # prose spellings in operator text
    return sites


def prose_sites(items):
    """ON/OFF words and on/off phrases in operator wording (not code)."""
    out = []
    pats = [("onoff", "ON / OFF (upper case in wording)", re.compile(r"\b(ON|OFF)\b(?! AIR)")),
            ("onoff", "on / off (lower case in wording)", re.compile(r"\b(is|are|was|turn(?:ed|s)?|stays?|while|now)\s+(on|off)\b")),
            ("yesno", "yes / no (lower case in wording)", re.compile(r"\byes or no\b|\byes/no\b|\bYes: |\bYes\b"))]
    for it in items:
        if not operator_text(it) or it["prop"].startswith("heading:"):
            continue
        for fam, sp, rx in pats:
            if rx.search(it["text"]):
                f_, l_ = loc(it).rsplit(":", 1)
                out.append({"family": fam, "spelling": sp, "file": f_, "line": int(l_), "screen": it["screen"],
                            "origin": "ui", "how": "wording", "snippet": it["text"][:160]})
    return out


# ---------------------------------------------------------------------------------------------
# B. Screen names: the menu label (= title bar), heading, F-key label and cross-references.
# ---------------------------------------------------------------------------------------------
def parse_screens(src_dir, S):
    """The screens with a label (each row of SCREENS and DEV_CONFIRM; first start has no row of its own
    form) and the F-key bar, from screens.ts's literals or, where it does not write them, the sheet."""
    txt = open(os.path.join(src_dir, "screens.ts"), encoding="utf-8").read()
    out = []
    for r in sheetmod.screens_table(txt, S.sheet):
        if r["where"] == "FIRST_RUN_DEF" or not r["label"]:
            continue
        at = sheet_at(S, "text", "screen-%s" % r["id"]) if r["label_from"] == "sheet" else ""
        out.append({"id": r["id"], "label": r["label"], "key": r["key"], "fkey": r["fkey"], "line": r["line"],
                    "at": at or "apps/gale-web/src/screens.ts:%d" % r["line"]})
    fbar = []
    for f in sheetmod.fkey_bar(txt, S.sheet):
        if not f["fkey"] or not f["labels"][0]:
            continue
        at = sheet_at(S, "keys", "fkeys", fkey_entries(f)[0], "label") if f["action"] is not None else ""
        fbar.append({"fkey": f["fkey"], "label": " | ".join(f["labels"]), "line": f["line"],
                     "at": at or "apps/gale-web/src/screens.ts:%d" % f.get("label_line", f["line"])})
    return out, sorted(fbar, key=lambda d: int(d["fkey"][1:]))


def plain(label):
    return re.sub(r"\s*\([^)]*\)\s*$", "", label).strip()


def term(label):
    m = re.search(r"\(([^)]*)\)\s*$", label)
    return m.group(1) if m else ""


def alts(text):
    if "{" in text:
        return [a.replace("$~", "~") for a in re.findall(r"['`]([^'`]+)['`]", text)]
    return [text.replace("$~", "~")]


def screen_name_checks(src_dir, items, S):
    screens, fbar = parse_screens(src_dir, S)
    heads = {}
    for it in items:
        if it["prop"] == "heading:h1" and not it["screen"].startswith("("):
            heads.setdefault(it["screen"], []).append(it)
    res = []
    for s in screens:
        h = heads.get(s["id"], [])
        for hh in h[:1]:
            names = alts(hh["text"])
            ok = any(re.sub(r"[ ~]+", " ", n).strip() == s["label"] or n.startswith(s["label"]) for n in names)
            if not ok:
                res.append({"kind": "heading differs from menu/title-bar label", "screen": s["id"], "menu_label": s["label"],
                            "menu_at": s["at"],
                            "found": hh["text"], "found_at": "%s:%d" % (hh["file"], hh["line"])})
        if not h and s["id"] not in ("MSG-VIEW", "FORM-EDIT", "guide", "first-run", "HELP"):
            res.append({"kind": "no h1 heading found (heading comes from Placeholder or is dynamic)", "screen": s["id"],
                        "menu_label": s["label"], "menu_at": s["at"], "found": "", "found_at": ""})
    byf = {s["fkey"]: s for s in screens if s["fkey"] and s["id"] != "guide"}
    for f in fbar:
        s = byf.get(f["fkey"])
        if s and plain(s["label"]).lower() != f["label"].lower():
            res.append({"kind": "F-key bar label differs from the screen's menu label", "screen": s["id"], "menu_label": s["label"],
                        "menu_at": s["at"], "found": f["label"],
                        "found_at": f["at"]})
    # cross-references "Name (TERM)" in operator text
    terms = {term(s["label"]): s for s in screens if term(s["label"])}
    plains = {plain(s["label"]): s for s in screens}
    xref = re.compile(r"((?:[A-Z][\w']*|[a-z']+)(?: [\w'/-]+){0,4}) \(([A-Z][A-Z0-9 /-]+)\)")
    for it in items:
        if not operator_text(it) or it["rel"] == "screens.ts" and it["prop"] == "label":
            continue
        for m in xref.finditer(it["text"]):
            lead, t = m.group(1), m.group(2)
            if t not in terms:
                for pn, s in plains.items():
                    if len(pn.split()) >= 2 and lead.endswith(pn) and t not in terms:
                        res.append({"kind": "cross-reference names a screen with a term that is not its own", "screen": s["id"],
                                    "menu_label": s["label"], "menu_at": s["at"],
                                    "found": "%s (%s)" % (pn, t), "found_at": "%s:%d" % (it["file"], it["line"])})
    seen, uniq = set(), []
    for r in res:
        k = (r["kind"], r["screen"], r["found"], r["found_at"])
        if k not in seen:
            seen.add(k)
            uniq.append(r)
    uniq.sort(key=lambda r: (r["kind"], r["screen"], r["found_at"]))
    return uniq, screens, fbar


# ---------------------------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------------------------
NAV = ("menu + title bar", "title bar", "F-key bar", "screen heading")
LOC_CAP = 6  # examples per name in the Markdown; the JSON keeps every location


def loc(it):
    """Where a string is cited: the line that holds it (a word screens.ts reads from the sheet: its sheet line)."""
    return it.get("at") or "%s:%d" % (it["file"], it["line"])


def hits_for(items, fkeys):
    """Every operator string, with its surface; plus the title bar's copy of each menu label."""
    rows = []
    for it in items:
        if not operator_text(it):
            continue
        rows.append(dict(it, surface=surface_of(it, fkeys)))
        if it["rel"] == "screens.ts" and it["prop"] == "label" and it["line"] not in fkeys:
            # the title bar draws the menu label (frame/parts.tsx, screen-label): cited where the label is written
            rows.append(dict(it, surface="title bar", at=loc(it), screen=it["text"]))
    return rows


def run_features(rows):
    out = []
    for f in F_:
        names = []
        for nm, rx in f["names"]:
            names.append({"name": nm, "rx": re.compile(rx), "hits": []})
        for r in rows:
            if r["surface"] == "help line (menu)" and r["rel"] == "screens.ts" and False:
                continue
            for n in names:  # first name that matches owns the string
                if n["rx"].search(r["text"]):
                    if any(h["where"] == loc(r) and h["text"] == r["text"][:140] and h["surface"] == r["surface"] for h in n["hits"]):
                        break
                    n["hits"].append({"surface": r["surface"], "where": loc(r), "screen": r["screen"], "text": r["text"][:140]})
                    break
        used = [n for n in names if n["hits"]]
        nav_names = sorted({n["name"] for n in used for h in n["hits"] if h["surface"] in NAV})
        by_screen = {}
        for n in used:
            for h in n["hits"]:
                if h["screen"].startswith("(") or h["surface"] == "title bar":
                    continue
                by_screen.setdefault(h["screen"], set()).add(n["name"])
        same_screen = {k: sorted(v) for k, v in sorted(by_screen.items()) if len(v) >= 2}
        flagged = len(used) >= 2
        tier = "A" if len(nav_names) >= 2 else ("B" if same_screen else "C")
        out.append({"id": f["id"], "feature": f["title"], "basis": f["basis"], "standard": f["standard"], "ruling": f["ruling"],
                    "flagged": flagged, "tier": tier if flagged else "-", "navigation_names": nav_names,
                    "same_screen": same_screen,
                    "names": [{"name": n["name"], "count": len(n["hits"]),
                               "surfaces": sorted({h["surface"] for h in n["hits"]}),
                               "hits": n["hits"]} for n in used]})
    out.sort(key=lambda d: (not d["flagged"], d["tier"], -len(d["names"]), d["id"]))
    return out


def run_polysemy(rows):
    out = []
    for pid, title, senses, std in POLYSEMY:
        res = []
        for nm, rx in senses:
            r = re.compile(rx)
            hs = [{"where": loc(x), "screen": x["screen"], "text": x["text"][:120]} for x in rows if r.search(x["text"])]
            res.append({"sense": nm, "count": len(hs), "hits": hs})
        out.append({"id": pid, "title": title, "standard": std, "senses": res,
                    "senses_in_use": sum(1 for x in res if x["count"])})
    return out


def spelling_words(spelling):
    """A spelling's words, without its parenthesised notes: 'ON / OFF (in a button label)' -> 'ON / OFF'."""
    return re.sub(r"\s+", " ", re.sub(r"\s*\([^)]*\)", "", spelling)).strip()


def run_values(src_dir, items, S):
    sites = value_sites(src_dir, S) + prose_sites(items)
    # a line found by both a rule and the ternary detector keeps the rule's wording (not the spelling twice)
    ruled = {(s_["file"], s_["line"]) for s_ in sites if s_["how"].startswith("rule:")}
    sites = [s_ for s_ in sites if not (s_["how"] == "ternary" and (s_["file"], s_["line"]) in ruled
                                        and any(r["file"] == s_["file"] and r["line"] == s_["line"] and r["family"] == s_["family"]
                                                for r in sites if r["how"].startswith("rule:")))]
    sites.sort(key=lambda d: (d["family"], d["spelling"], d["file"], d["line"], d["snippet"]))
    uniq, seen = [], set()
    for s_ in sites:
        k = (s_["family"], s_["spelling"], s_["file"], s_["line"], s_["how"])
        if k not in seen:
            seen.add(k)
            uniq.append(s_)
    screens = {}
    for s_ in uniq:
        if s_["origin"] != "ui" or s_["how"] == "wording" or s_["screen"].startswith("("):
            continue
        screens.setdefault(s_["screen"], {}).setdefault(s_["family"], set()).add(s_["spelling"])
    # Two spellings differ when their words do: a parenthesised part is this audit's note on where the
    # spelling is drawn ("(in a button label)") or a note beside the value ("(noted; sent uncompressed)"),
    # not a different spelling of the value.
    mixed = {sc: {f: sorted(v) for f, v in d.items() if len({spelling_words(x) for x in v}) >= 2 and f in ("yesno", "onoff")}
             for sc, d in screens.items()}
    mixed = {sc: d for sc, d in sorted(mixed.items()) if d}
    # one line that renders two conventions (a renderer with a special case)
    byline = {}
    for s_ in uniq:
        if s_["origin"] == "ui" and s_["how"] != "wording":
            byline.setdefault((s_["file"], s_["line"]), []).append(s_)
    twoconv = [{"where": "%s:%d" % k, "screen": v[0]["screen"], "spellings": sorted({x["spelling"] for x in v}), "snippet": v[0]["snippet"]}
               for k, v in sorted(byline.items()) if len({x["family"] for x in v}) >= 2]
    return uniq, {}, mixed, twoconv


def build(src_dir, profile=None):
    S = sheetmod.Source(src_dir, profile)
    items = collect(src_dir, S)
    fkeys = fkey_lines_of(src_dir, S)
    rows = hits_for(items, fkeys)
    features = run_features(rows)
    names_chk, screens, fbar = screen_name_checks(src_dir, items, S)
    sites, _fam, mixed, twoconv = run_values(src_dir, items, S)
    return {"features": features, "screen_names": names_chk, "polysemy": run_polysemy(rows),
            "values": {"sites": sites, "mixed_on_one_screen": mixed, "one_renderer_two_conventions": twoconv},
            "counts": {"operator_strings": len(rows), "files": len({i["rel"] for i in items})}}


# ---------------------------------------------------------------------------------------------
# What each flagged feature is there for, and what to converge on. Written once, here, with its
# source. A suggestion to remove or hide something states what the thing is for first.
# ---------------------------------------------------------------------------------------------
RECS = {
    "settings": "FOR: the F-key label \"Station setup\" names a layer: it switches between the Operate layer and the Station layer, which adds the setup screens (screens.ts:3-5, 141-143); SETTINGS holds the operator settings (screens.ts:62); SETUP is the first-start form that gives a new box its call (screens.ts:84-89, Setup.tsx:177). Three near-names for three things. Suggest: keep three names that do not overlap (layer / screen / first start); the first-start heading drops \"(SETUP)\" or the layer drops \"setup\".",
    "resends": "FOR: RESENDS lists parts of long tapes and bundles other stations asked for (screens.ts:44). The menu says \"Parts asked for again\", the F11 key and body text say \"Resends\". Suggest: one name on menu, title bar, F-key bar and heading. For the act itself the standard term is retransmission (ACP 167 p174); MSG-VIEW already says RETRANSMIT.",
    "guard": "FOR: BBS-GUARD edits the list of calls and RIs this station delivers for (screens.ts:47). Menu says \"Calls we deliver for (GUARD LIST)\"; in-screen headings and body say \"Guard list\". Suggest: one name in the menu and the heading.",
    "heard": "FOR: the MAIN panel \"Contacts\" (Main.tsx:231) draws the heard list, the same data as HEARD. Suggest: call the panel what the screen it opens is called.",
    "routing": "FOR: BBS-ROUTES holds the routing rules and the routing ON/OFF switch (screens.ts:48). Menu: \"Pass traffic on (ROUTING)\"; F9 key and body: \"Routing\". Suggest: one name for menu, title bar, F-key and heading. ACP 127(G) p28 uses \"routing line\" and \"routing indicator\" for message routing.",
    "outbox": "FOR: MSG-OUTBOX lists messages waiting, on the air, sent or failed (screens.ts:34). Names in use: \"Waiting to send\", OUTBOX, \"waiting N\" (strip), \"the queue\", \"send queue\". Suggest: \"Waiting to send (OUTBOX)\" everywhere the screen is named; the status strip counter \"waiting N\" and the \"queue\" wording describe the same list and should use its name.",
    "receipt": "FOR: QSL is the station receipt (screens/msg/View.tsx:\"Station receipt (QSL)\"), ACK the frame acknowledgement (frame/parts.tsx:323). They are two acts in the source. The bbs field \"Acknowledge\" (fields.ts:39) offers the choice \"auto QSL\". Suggest: use QSL where a station receipt is meant (ACP 131(F) p35), and ACK only for the frame ACK; do not label a QSL choice \"Acknowledge\".",
    "activity": "FOR: MSG-ACTIVITY shows every message in and out, live (screens.ts:39). bbs/acts.ts:102 and :151 call it \"What happened (IN/OUT)\", which is not its id. Suggest: correct the two cross-references to the screen's own name.",
    "precedence": "FOR: the field that tells the receiving operator the order in which to handle a message (ACP 167 p160). Compose labels it \"Urgency (PRECEDENCE)\" (Compose.tsx:771), INBOX and OUTBOX columns say \"Urgency (PREC)\" (Inbox.tsx:26, Outbox.tsx:78), MSG-VIEW says \"Precedence\" (rows.ts:249) and the action label says \"Urgency\" (keys.ts:76). Suggest: \"Precedence\" in all five, with the four values Routine, Priority, Immediate, Flash as the standard names them; drop \"Urgency\".",
    "inbox": "FOR: MSG-INBOX lists messages that came in (screens.ts:27). Names in use: \"Received (INBOX)\", INBOX, \"Received messages\". Suggest: \"Received (INBOX)\" wherever the screen is named.",
    "machine-mode": "FOR: BBS-SETUP decides whether other stations can pull traffic from this one (screens.ts:46). Menu: \"Answer by itself (MACHINE MODE)\"; body: \"Machine mode\", \"BBS\". Suggest: one plain name and one term. \"Machine mode\" is the predecessor software's term (context only); no standard fixes it.",
    "scanner": "FOR: RADIO shows what the scanner is doing (screens.ts:53); MAIN's strip and state-word help say \"the radio side\" for the same thing. Suggest: \"scanner\" everywhere the scanner is meant; \"radio side\" only when the whole radio subsystem is.",
    "training": "FOR: TRAINING turns on a practice store where nothing goes on the air (screens.ts:45). Names: \"Practice traffic (TRAINING)\" in the menu, \"Training\" in the title bar badge and body, \"practice store\" in body. Standard: ACP 167 p202 gives \"Training\" the meaning of modem equalization, and p106 gives \"Exercise, Communications\" for practice traffic; SCHEDULE already has an \"Exercise\" column. Suggest: Alex decides whether to move to the standard's \"Exercise\"; do not invent a third word.",
    "call-sign": "FOR: the station's identity string. Names: \"call sign\" (5 uses) and bare \"call\" (34). ACP 167 p59 says \"Call Sign\". Suggest: \"call sign\" wherever the identity is meant; \"call\" remains for an ALE call.",
    "radio-silence": "FOR: one switch, core call emcon (core/api.ts:256). The strip says \"radio silence ON (EMCON)\" when on and \"EMCON off\" when off (frame/parts.tsx:315): the word changes with the state. Suggest: one pairing, \"Radio silence (EMCON)\", in both states (ACP 167 p170 and p102 define both terms; 141B p329 names the state \"Commencing EMCON\").",
    "recordings": "FOR: CAPTURES lists the recordings the radio made (screens.ts:57). Menu: \"Recordings (CAPTURES)\"; some body text says \"captures\". Suggest: \"Recordings\" in body text.",
    "book": "FOR: one station book; BOOK edits it, Compose, FormEdit and BBS-ROUTES read it. Menu \"Station book (BOOK)\"; Compose/FormEdit/BBS-ROUTES say \"address book\". Suggest: one name.",
    "key-service": "FOR: gale-key is the station's keying service (frame/parts.tsx:319-321). The waiting counter's help says \"waiting for the key\" (frame/parts.tsx:311). Suggest: \"gale-key\" as the one name.",
}

NOT_DETERMINABLE = [
    "Text the core sends at run time (guide pages, error replies, message bodies, state words the core supplies) is not in the UI source; the audit cannot see it. The stub core (core/stub-*.ts, core/stub.ts) stands in for the core; its spellings are listed as \"stub core\" and are the real core's only to the extent the stub mirrors docs/api.md. api.md:1132 (read-only, phoenix_nest_mars) says a bool setting's type is yes/no.",
    "Which spelling an operator actually sees on a setting row depends on the core's `choices` for that row; the UI draws the core's value (screens/settings/rows.ts:138 falls back to yes/no for a bool).",
    "Whether a standard binds the on/off or yes/no spelling of a field in a terminal appliance: none found in ACP 121, 125, 127, 131, 167, MIL-STD-188-141B, STANAG 5066 Main or MIL-STD-187-721D text. ACP 131(F) pdf p175-176 fixes AFFIRMATIVE (Yes) and NEGATIVE (No) as operating signals for procedure, which is not a field format. The NISP baseline catalogue (352 pp) was searched only for which standards govern the HF link (STANAG 5066, ACP 127, MIL-STD-188-141); it does not specify UI wording.",
    "AM 6 documents: several are FOUO. Where a public source supports a point it is cited first (ACP 121, 126, 127, 131, AM 6 Net Plan of 4 Jan 2021); the FOUO annexes are cited by locator only (title, annex and PDF page); no text, frequency or call sign from them is copied into this file. EMCON, radio silence, QSL, inbox/outbox, machine mode and on/off rest on the ACP/MIL-STD basis above.",
    "The standards page numbers are PDF page indexes in the library files (pdftotext), not the printed page numbers.",
]


def _ex(hits, n=LOC_CAP):
    return "; ".join("`%s` [%s]" % (h["where"].replace("apps/gale-web/src/", ""), h["screen"]) for h in hits[:n]) + \
           (" (+%d more in the JSON)" % (len(hits) - n) if len(hits) > n else "")


def render_md(d):
    L = []
    w = L.append
    fl = [f for f in d["features"] if f["flagged"]]
    w("# Naming consistency: MARSCOMAP operator interface (UI review, audit 3)")
    w("")
    w("Generated by `tools/ui_audit/naming.py` from `apps/gale-web/src`. Rerun after any UI change:")
    w("")
    w("    python3 -I tools/ui_audit/naming.py          # rewrites this file and naming.json")
    w("    python3 -I tools/ui_audit/naming.py --check  # exit 1 if either file is stale")
    w("")
    w("Do not edit by hand. `file:line` locations are in the repository; `[SCREEN]` is the screen id the file draws (from `screens/index.tsx`).")
    w("")
    w("Read %d operator strings in %d source files. %d features have more than one name; %d screens have a heading, F-key label or cross-reference that differs from the menu label; %d value spellings in use." %
      (d["counts"]["operator_strings"], d["counts"]["files"], len(fl), len(d["screen_names"]),
       len({(s["family"], s["spelling"]) for s in d["values"]["sites"] if s["origin"] == "ui" and s["how"] != "wording"})))
    w("")
    w("Tiers: **A** two names for one feature in navigation (menu, title bar, F-key bar, heading): the operator cannot tell the places are the same. **B** two names on one screen. **C** different names on different screens.")
    w("")
    w("## A. Features with more than one name")
    w("")
    w("| Tier | Feature | Names (hits) | Where the names differ | Standard basis |")
    w("|---|---|---|---|---|")
    for f in fl:
        nm = "; ".join("%s (%d)" % (n["name"], n["count"]) for n in f["names"])
        where = ""
        if f["navigation_names"]:
            where = "nav: " + ", ".join(f["navigation_names"])
        if f["same_screen"]:
            sc = list(f["same_screen"].items())[:2]
            where += ("; " if where else "") + "same screen: " + "; ".join("%s: %s" % (k, " + ".join(v)) for k, v in sc)
        w("| %s | %s | %s | %s | %s |" % (f["tier"], f["feature"], nm.replace("|", "/"), where.replace("|", "/") or "different screens", f["standard"].replace("|", "/")))
    w("")
    w("### Detail and what to converge on")
    w("")
    for f in fl:
        w("#### %s (tier %s)" % (f["feature"], f["tier"]))
        w("")
        w("Basis for grouping: %s" % f["basis"])
        w("")
        w("Standard basis: %s" % f["standard"])
        if f["ruling"]:
            w("")
            w("Standard says: %s" % f["ruling"])
        w("")
        w("| Name | Hits | Surfaces | Examples |")
        w("|---|---|---|---|")
        for n in f["names"]:
            w("| %s | %d | %s | %s |" % (n["name"].replace("|", "/"), n["count"], ", ".join(n["surfaces"]), _ex(n["hits"]).replace("|", "/")))
        w("")
        if f["id"] in RECS:
            w("Suggestion: " + RECS[f["id"]])
            w("")
    w("## B. Screen names: menu, title bar, F-key bar, heading, cross-references")
    w("")
    w("The title bar shows the screen id and the menu label (`frame/parts.tsx:48-49` reads `screens.ts`), so the menu and the title bar cannot differ. The rows below are where something else differs from that label.")
    w("")
    w("| Screen | Check | Menu / title bar says | Elsewhere says | Menu at | Found at | Standard basis |")
    w("|---|---|---|---|---|---|---|")
    for r in d["screen_names"]:
        w("| %s | %s | %s | %s | `%s` | `%s` | none found |" % (r["screen"], r["kind"], r["menu_label"], r["found"].replace("|", "/"),
                                                         r["menu_at"].replace("apps/gale-web/src/", ""), r["found_at"].replace("apps/gale-web/src/", "")))
    w("")
    w("`Operate|Station setup` on MAIN is the layer name; MAIN's menu label is \"Start (MAIN)\" and F10 is \"Start\". Three names for one screen (Main.tsx:176, screens.ts:26, screens.ts:149). FOR: the heading tells the operator which layer is showing (screens.ts:3-5); the title-bar badge already says it on every screen (frame/parts.tsx:50).")
    w("")
    w("## C. Yes/no and on/off spellings")
    w("")
    w("Standard basis: none found for any on-screen display of a yes/no or on/off value. ACP 131(F) pdf p175-176 fixes AFFIRMATIVE (Yes) / NEGATIVE (No) as operating signals for procedure, not as a field format. For message form fields: no public source found; locator only (FOUO): AM 6 Net Plan Annex I (Message Forms, DEC 2017) pdf p21. See NOT DETERMINABLE.")
    w("")
    fam = {}
    for s_ in d["values"]["sites"]:
        fam.setdefault(s_["family"], {}).setdefault(s_["spelling"], []).append(s_)
    for fk in ("yesno", "onoff", "mark", "other"):
        if fk not in fam:
            continue
        w("### %s" % FAMILY[fk])
        w("")
        w("| Spelling | Sites | Origin | Examples (file:line [screen]) |")
        w("|---|---|---|---|")
        for sp, ss in sorted(fam[fk].items(), key=lambda kv: (-len(kv[1]), kv[0])):
            org = ",".join(sorted({x["origin"] for x in ss}))
            ex = "; ".join("`%s` [%s]" % (x["file"].replace("apps/gale-web/src/", "") + ":%d" % x["line"], x["screen"]) for x in ss[:4])
            if len(ss) > 4:
                ex += " (+%d)" % (len(ss) - 4)
            w("| %s | %d | %s | %s |" % (sp.replace("|", "/"), len(ss), org, ex))
        w("")
    w("### Mixed spellings on one screen")
    w("")
    w("| Screen | Family | Spellings in use on it |")
    w("|---|---|---|")
    for sc, dd in d["values"]["mixed_on_one_screen"].items():
        for f_, sp in dd.items():
            w("| %s | %s | %s |" % (sc, FAMILY[f_], "; ".join(sp).replace("|", "/")))
    w("")
    w("")
    w("### One line, two conventions")
    w("")
    w("| Where | Screen | Spellings |")
    w("|---|---|---|")
    for t_ in d["values"]["one_renderer_two_conventions"]:
        w("| `%s` | %s | %s |" % (t_["where"].replace("apps/gale-web/src/", ""), t_["screen"], "; ".join(t_["spellings"]).replace("|", "/")))
    w("")
    w("## D. One word, several meanings")
    w("")
    for p_ in d["polysemy"]:
        w("**%s**: %s. Standard basis: %s" % (p_["id"], p_["title"], p_["standard"]))
        w("")
        w("| Sense | Hits | Examples |")
        w("|---|---|---|")
        for sn in p_["senses"]:
            w("| %s | %d | %s |" % (sn["sense"], sn["count"], _ex(sn["hits"], 3).replace("|", "/")))
        w("")
    w("## NOT DETERMINABLE")
    w("")
    for x in NOT_DETERMINABLE:
        w("- " + x)
    w("")
    w("## Method")
    w("")
    w("- Strings: a lexer drops comments and keeps quoted, template and JSX text. Heuristic; it does not run the UI.")
    w("- Lines: each string is cited at the line that holds it. A word a component reads from the sheet is cited at the call that draws it, where the sheet's words are put back (`tools/ui_audit/sheet.py`). A word `screens.ts` reads from the sheet (a menu label or help, an F-key label or help) is cited at its sheet line; the title bar draws the menu label, so it is cited there too. Where every profile gives the same findings, the first profile's sheet is cited, and each other profile's sheet holds the same words at the same line.")
    w("- Features: the `FEATURES` table in the script. A string counts under the first name whose pattern it matches. A feature is flagged when two or more of its names have a hit.")
    w("- Values: two-literal ternaries whose sides are boolean words (finds new spellings), plus `VALUE_RULES` for the rest, plus wording (`is on`, `ON`, `yes or no`).")
    w("- Standards: citations were read from pdftotext of the files in `~/msc-handoff/standards`; the script holds them as text and does not read the PDFs.")
    return "\n".join(L) + "\n"


def render_json(d):
    return json.dumps(d, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def same_words(names, results):
    """results, with each profile that gives the first profile's findings but for the sheet it cites
    (sheets/<profile>/) given the first's: the same line of its own sheet holds the same words."""
    def neutral(p):
        if not p:
            return None
        md, d = results[p]
        return (md + render_json(d)).replace("apps/gale-web/sheets/%s/" % p, "apps/gale-web/sheets/<profile>/").replace(
            "apps/gale-web/lang/en/%s/" % p, "apps/gale-web/lang/en/<profile>/")
    first = names[0]
    return {p: results[first] if p and neutral(p) == neutral(first) else results[p] for p in names}


def _features_summary(fs):
    """Each feature with its names counted, not cited: the hits (file:line and string) stay in the full file."""
    return [dict(f, names=[{k: v for k, v in n.items() if k != "hits"} for n in f["names"]]) for f in fs]


def _values_summary(v):
    return {k: x for k, x in v.items() if k != "sites"}


# The per-string detail: naming.json keeps the counts and each feature's names; the hits, the polysemy rows and the
# value sites go to local/ui-audit/naming.full.json.
DETAIL = {"features": _features_summary, "polysemy": None, "values": _values_summary}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--src", default=os.path.join(REPO, DEFAULT_SRC))
    ap.add_argument("--out", default=os.path.join(REPO, DEFAULT_OUT))
    ap.add_argument("--full-out", default=None, help="where naming.full.json (every hit, untracked) goes")
    ap.add_argument("--check", action="store_true", help="exit 1 if the files on disk differ from a fresh run")
    a = ap.parse_args(argv)
    names = sheetmod.profiles(a.src)
    results = {p: (render_md(x), x) for p in names for x in [build(a.src, p)]}
    md, d = sheetmod.combine(names, same_words(names, results), insert_after=1)
    tracked, full = sheetmod.split_full(d, DETAIL)
    files = {"naming.md": md, "naming.json": render_json(tracked)}
    if a.check:
        bad = [n for n, t in files.items() if not os.path.exists(os.path.join(a.out, n)) or open(os.path.join(a.out, n), encoding="utf-8").read() != t]
        for n in bad:
            print("stale: %s" % n, file=sys.stderr)
        return 1 if bad else 0
    os.makedirs(a.out, exist_ok=True)
    for n, t in files.items():
        with open(os.path.join(a.out, n), "w", encoding="utf-8") as fh:
            fh.write(t)
    sheetmod.write_full(sheetmod.full_dir(a.full_out, a.out, os.path.join(REPO, DEFAULT_OUT)), "naming", full, indent=1, sort_keys=True)
    print("wrote %s (%d features flagged, %d screen-name rows, %d value sites)" % (
        a.out, sum(1 for f in d["features"] if f["flagged"]), len(d["screen_names"]), len(d["values"]["sites"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
