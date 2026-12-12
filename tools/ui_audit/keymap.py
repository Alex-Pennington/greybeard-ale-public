#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Key map audit of the gale-web operator interface (MARSCOMAP review, audit 2).

Reads apps/gale-web/src (read only) and writes docs/ui-review/keymap.md and keymap.json: every key
binding per screen (key, action, where the screen shows it as a hint, file:line), and the checks on
them: breaks of the rule "function keys are global, letter keys belong to the screen", letters whose
meaning changes between screens, keys with no mnemonic, and one command shown in several places on
one screen. Python 3 standard library only. The output holds no date and no host path, so the same
source gives byte-identical files.

  python3 -I tools/ui_audit/keymap.py            write both files
  python3 -I tools/ui_audit/keymap.py --check    write nothing; exit 1 if the files on disk differ
  python3 -I tools/ui_audit/keymap.py --src DIR --out DIR --core-ref SHA --core-repo DIR ...

THE SHEET AND THE CORE
  The screen style sheet (apps/gale-web/sheets/<profile>/*.json) is read once per profile: the screen
  table's labels, help, keys, F-keys and rail come from the sheet's text, key tables ("screens",
  "fkeys") and layout ("rail") where screens.ts does not write them, and every keysOf() and t() call
  elsewhere is read as what it draws, at its file:line (tools/ui_audit/sheet.py). Code not yet
  converted is read as written. The core spec is read from phoenix_nest_mars with git show at
  --core-ref (default: the core_ref the committed keymap.json records; tools/ui_audit/coreref.py),
  never from the checkout's working tree, and the SHA is written into the output.

HOW IT FINDS BINDINGS
  A small scanner masks comments and string contents (same length, so offsets and line numbers
  stay true), pairs every bracket, and splits each object literal into its top-level properties.
  Then it reads:
   1. screens.ts: SCREENS (id, label, key, fkey, layer, rail) and fkeyBar() (the F-key bar).
   2. keys.ts frameKey(): the frame's own keys, each checked by a regular expression on the source.
   3. screens/index.tsx: which component draws which screen id, and its file, so a binding in a
      file belongs to a screen.
   4. Inline actions: any object literal whose `key` is a literal key name and which has a `run`
      property (the shape of the Action type in state/context.ts). `bar: false` is read as not
      drawn on the action bar. An object inside `...( ... )` is marked conditional.
   5. Key tables (`NAME_KEYS` in screens/msg/keys.ts): each entry, joined to where a screen spreads
      it (`{ ...INBOX_KEYS.read, run }`), which supplies run, bar and conditional.
   6. Helpers that return an Action or Action[] (moveActions, undoAction): the keys they build,
      copied to each screen that calls them.
   7. MAIN's letters, built from SCREENS in Main.tsx, and its own extra actions.
   8. Field handlers: `onKeyDown` code that tests `e.key === '...'` (Enter in a box and the like),
      listed apart, because they are not on the action bar.
  "Where shown" is: the action bar (an Action with bar not false), the key rail (SCREENS entries
  with rail true, per layer), the F-key bar (fkeyBar), a hint in the body text of the screen's own
  file (`<b>k</b>` or `press k`), or a mention in another help string (`(P shows`, `; u puts`).

WHAT IT CANNOT SEE
  Keys built from data at run time (the dynamic key in Main.tsx is handled by reading SCREENS;
  any other is listed under blind spots). Whether a conditional action is offered at a given
  moment (only the `conditional` flag). Which of several modes of one screen is showing (it
  records a group per enclosing array; same-key bindings in different groups are modes). Keys
  typed into a text field (those are text). Browser or kiosk keys outside the page. Regular
  expression literals holding a quote, and a quote in JSX text, can confuse the masker; a file whose
  brackets do not pair is reported. Help strings are read as written, not as the core serves them.
  The core spec's Ctrl+K command line is looked for and, if absent, reported.

THE MNEMONIC RULE (kept here, MNEMONIC_RULE below; applied to the label as drawn plus its code in
brackets, stop words ignored): conventional names (Enter, Esc, Delete, Tab, arrows, Page keys, Home,
End, `/`, `?`, F-keys, Ctrl+Enter) pass; the key is the first letter of the first word of the label
(strong); of a later word (ok); a digit that is in the label (ok); a Shift variant of a lowercase
key whose action shares a word with this one (ok); a letter that is inside a word but not its first
letter (weak); otherwise none.

STANDARD BASIS: see BASIS_NOTE and QSL / CANCEL below. The script holds the citations it checked.
"""
import argparse
import bisect
import json
import os
import re
import sys

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from untag import untag  # noqa: E402  (the shared normalisation: matching ignores data-testid)
import coreref  # noqa: E402  (the core, pinned to one commit and read with git show)
import sheet as sheetmod  # noqa: E402  (the screen style sheet, put back where the code reads it)

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
DEFAULT_SRC = os.path.join(REPO, "apps", "gale-web", "src")
DEFAULT_OUT = os.path.join(REPO, "docs", "ui-review")

NAMED_KEY = re.compile(
    r"^(?:(?:Ctrl|Alt|Meta|Shift)\+)*(?:.|Enter|Escape|Delete|Tab|Backspace|Space|Home|End|"
    r"Arrow(?:Up|Down|Left|Right)|Page(?:Up|Down)|F(?:[1-9]|1[0-2]))$", re.S)
CONVENTIONAL = re.compile(
    r"^(?:(?:Ctrl|Alt|Meta|Shift)\+)*(?:Enter|Escape|Delete|Tab|Backspace|Space| |Home|End|"
    r"Arrow(?:Up|Down|Left|Right)|Page(?:Up|Down)|F(?:[1-9]|1[0-2])|/|\?)$")
STOP = {"a", "an", "the", "of", "to", "by", "for", "and", "or", "on", "in", "it", "is", "at", "as", "with", "this"}

MNEMONIC_RULE = (
    "pass: a conventional key name (Enter, Esc, Delete, Tab, arrows, Page keys, Home, End, /, ?, "
    "F-keys); strong: the key is the first letter of the label's first word; ok: the first letter "
    "of a later word, or a digit that is in the label, or a Shift variant of a lowercase key whose "
    "action shares a word; weak: the letter is inside a word but is no word's first letter; none: "
    "otherwise. Words come from the label as drawn plus its code in brackets; stop words "
    "(a, the, of, to, by, for, and, ...) are ignored.")

# Standards checked (text read with pdftotext from ~/msc-handoff/standards). Page numbers are PDF page numbers.
BASIS_NOTE = (
    "No standard in the library defines a key, a function key or a key mnemonic for an operator terminal. "
    "Searched (text of the PDFs): MIL-STD-188-141B, MIL-STD-187-721D, MIL-STD-188-110B, FED-STD-1045A/1047, "
    "ACP 121, 124, 125, 126, 127 (G) and its expanded training guide, ACP 131 (F), 167, 193, 201, STANAG 5066 "
    "v1.2 Main and Annexes A, B, C, F, G, H, I and STANAG 5066 v2, the NTIA ALE handbook, the NISP Baseline 16 catalogue, and "
    "the Army MARS AM 6 set (Net Plan SEP 2019 and the 4 Jan 2021 final; Annexes A, B Joint MARS Enterprise, B Sup 3, C, E, G, "
    "I Message Forms, I Text Message Formats and Reports, J Message Procedures; the TTP 60 m operations; the Region 4 appendix), for: function "
    "key, keystroke, hotkey, key binding, soft key, keyboard shortcut, mnemonic, keyboard, user interface. "
    "AM 6 Annex I Text Message Formats and Reports says members enter data into the supplied software and names no key or screen "
    "(introduction). AM 6 Annex J Message Procedures (FOUO, PDF p.1-3) was read for the same terms. "
    "Hits: MIL-STD-188-141B PDF p.246 and p.510 (operator interface for entering time of day and for a traffic "
    "request: no keys named); Appendix D Figure D-19 (a conceptual pop-up menu user interface for remote control, "
    "mouse-oriented: no keys); ACP 167 'Function Key' (teletypewriter CR, LF, FIGS: not a screen key); NISP: no "
    "terminal key standard. NOT SEARCHED, no text layer: ACP 127 US SUP-1 (K) Correction 1, STANAG 5066 v1.2 Annexes D "
    "and E, STANAG 4285 (scanned). Not searched, not about operator terms: AM 6 Annex D (frequencies). The FOUO AM 6 annexes are "
    "cited by locator only (title and page); no text of them is copied here.")
QSL = ("ACP 131(F), signal QSL 'Can you acknowledge receipt? / I am acknowledging receipt' (PDF p.35, printed "
       "page 2-25): the term 'QSL', not the key k")
CANCEL = ("ACP 127(G) para 424 'Method of cancelling transmissions' (PDF p.74): the term 'cancel', not the key x")
AKNLDG = ("AM 6 Net Plan Annex I, Text Message Formats and Reports, the ACKNOWLEDGE MESSAGE (AKNLDG) form, PDF p.5-6, "
          "and ACP 131(F), signal ZEV 'Request you acknowledge message.'; locator only (FOUO): AM 6 Net Plan Annex I, "
          "Message Forms, the same form, PDF p.5-6: the term, not the key")
TERM_BASIS = [(re.compile(r"\bQSL\b"), "ACP 131(F) QSL, PDF p.35 (term only)"), (re.compile(r"receipt", re.I), "AM 6 Annex I AKNLDG, PDF p.5-6; ACP 131(F) ZEV (term only)"),
              (re.compile(r"\bcancel", re.I), "ACP 127(G) para 424, PDF p.74 (term only)")]
MANUAL_NOTE = (
    "Predecessor context only (Message Machine Operator Instruction Manual, GRSS 2020, UserManual.pdf; "
    "not a standard): it is a mouse and button program; it names no key, function key or shortcut. "
    "MARSCOMAP kept its terms Machine Mode (PDF p.4, 13), Guard (p.9), Alias (p.9), Routing (p.4, 9), Pending "
    "(p.6, 12), Search (p.4, 10), QSL (p.9, 13), Processed (p.6, 10), Discard (p.11, 12), Retransmit (p.17) and "
    "Export (p.22), but none of the keys.")

SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2, "info": 3}


# ----------------------------------------------------------------------------------------------
# Scanner
# ----------------------------------------------------------------------------------------------
def mask(t):
    """Same text, comments blanked, string and template contents blanked (quotes kept)."""
    out = list(t)
    n = len(t)

    def blank(a, b):
        for k in range(a, min(b, n)):
            if out[k] != "\n":
                out[k] = " "

    modes = ["code"]
    depth = [0]
    i = 0
    while i < n:
        c = t[i]
        if modes[-1] == "tpl":
            if c == "\\":
                blank(i, i + 2)
                i += 2
            elif c == "`":
                modes.pop()
                i += 1
            elif c == "$" and t.startswith("${", i):
                blank(i, i + 2)
                modes.append("code")
                depth.append(0)
                i += 2
            else:
                blank(i, i + 1)
                i += 1
            continue
        if t.startswith("//", i):
            j = t.find("\n", i)
            j = n if j < 0 else j
            blank(i, j)
            i = j
        elif t.startswith("/*", i):
            j = t.find("*/", i + 2)
            j = n if j < 0 else j + 2
            blank(i, j)
            i = j
        elif c == "'" and i > 0 and (t[i - 1].isalnum() or t[i - 1] == "_") and \
                re.search(r"\b(?!(?:return|case|in|of|typeof|as|default|else|void|yield|await|instanceof|delete|new)$)\w+$", t[max(0, i - 12):i]):
            i += 1  # an apostrophe in JSX text or prose (station's), not a string
        elif c in "'\"":
            j = i + 1
            while j < n and t[j] != c and t[j] != "\n":
                j += 2 if t[j] == "\\" else 1
            blank(i + 1, j)
            i = j + 1
        elif c == "`":
            modes.append("tpl")
            i += 1
        else:
            if c == "{":
                depth[-1] += 1
            elif c == "}":
                if depth[-1] == 0 and len(modes) > 1:
                    blank(i, i + 1)
                    modes.pop()
                    depth.pop()
                    i += 1
                    continue
                depth[-1] -= 1
            i += 1
    return "".join(out)


class Src:
    """One source file: text, masked text, bracket pairs, line numbers."""

    def __init__(self, path, rel, text=None):
        self.rel = rel
        self.path = path
        if text is None:
            with open(path, encoding="utf-8") as f:
                text = f.read()
        self.text = text
        self.masked = mask(self.text)
        self.nl = [m.start() for m in re.finditer("\n", self.text)]
        self.pair = {}
        self.parent = {}
        self.kind = {}
        self.balanced = True
        stack = []
        close_of = {"(": ")", "[": "]", "{": "}"}
        for i, c in enumerate(self.masked):
            if c in close_of:
                self.parent[i] = stack[-1] if stack else None
                self.kind[i] = c
                stack.append(i)
            elif c in ")]}":
                if stack and close_of[self.kind[stack[-1]]] == c:
                    self.pair[stack.pop()] = i
                else:
                    self.balanced = False
        if stack:
            self.balanced = False

    def line(self, off):
        return bisect.bisect_right(self.nl, off - 1) + 1

    def loc(self, off):
        return "%s:%d" % (self.rel, self.line(off))

    def props(self, open_i):
        """Top-level properties of the object literal opening at open_i: [(name|None, value, offset)]."""
        close_i = self.pair.get(open_i)
        if close_i is None:
            return []
        segs = []
        d = 0
        start = open_i + 1
        for i in range(open_i + 1, close_i):
            c = self.masked[i]
            if c in "([{":
                d += 1
            elif c in ")]}":
                d -= 1
            elif c == "," and d == 0:
                segs.append((start, i))
                start = i + 1
        segs.append((start, close_i))
        out = []
        for a, b in segs:
            m = self.masked[a:b]
            if not m.strip():
                continue
            a2 = a + (len(m) - len(m.lstrip()))
            seg_m = self.masked[a2:b].rstrip()
            seg_t = self.text[a2:a2 + len(seg_m)]
            if seg_m.startswith("..."):
                out.append(("...", seg_t[3:].strip(), a2))
                continue
            mm = re.match(r"([A-Za-z_]\w*)\s*:(?!:)", seg_m)
            if mm:
                out.append((mm.group(1), seg_t[mm.end():].strip(), a2))
            else:
                mm = re.match(r"([A-Za-z_]\w*)$", seg_m)
                if mm:
                    out.append((mm.group(1), None, a2))
        return out

    def enclosing(self, off):
        """Open-bracket offsets enclosing off, innermost first."""
        chain = []
        best = None
        for o, c in self.pair.items():
            if o < off < c and (best is None or o > best):
                best = o
        p = best
        while p is not None:
            chain.append(p)
            p = self.parent.get(p)
        return chain

    def conditional(self, off):
        for o in self.enclosing(off):
            if self.kind[o] == "(":
                before = self.masked[:o].rstrip()
                if before.endswith("..."):
                    return True
        return False

    def group(self, off):
        """Line of the innermost enclosing array: bindings in one array are on one bar at once."""
        for o in self.enclosing(off):
            if self.kind[o] == "[":
                return self.line(o)
        return 0


def unq(s):
    """Literal string alternatives in a property value, or None."""
    if s is None:
        return None
    s = s.strip()
    m = re.fullmatch(r"'((?:[^'\\]|\\.)*)'|\"((?:[^\"\\]|\\.)*)\"", s, re.S)
    if m:
        v = m.group(1) if m.group(1) is not None else m.group(2)
        return [re.sub(r"\\(.)", r"\1", v)]
    alts = re.findall(r"(?:^|[?:])\s*(?:'((?:[^'\\]|\\.)*)'|\"((?:[^\"\\]|\\.)*)\")", s)
    vals = [re.sub(r"\\(.)", r"\1", a or b) for a, b in alts]
    if vals and ("?" in s):
        return vals
    return None


def label_of(s):
    a = unq(s)
    if a:
        return " | ".join(a)
    if s is None:
        return ""
    return "<dynamic: %s>" % re.sub(r"\s+", " ", s)[:50]


def read_tree(src, S):
    """Every source file, as the profile's sheet puts it back (sheet.py)."""
    files = {}
    for root, dirs, names in os.walk(src):
        dirs.sort()
        for n in sorted(names):
            if not n.endswith((".ts", ".tsx")) or ".test." in n or n.endswith(".d.ts"):
                continue
            p = os.path.join(root, n)
            rel = os.path.relpath(p, os.path.join(src, "..")).replace(os.sep, "/")
            rel = "apps/gale-web/" + rel if not rel.startswith("apps/") else rel
            k = os.path.relpath(p, src).replace(os.sep, "/")
            files[k] = Src(p, rel, S.text(k))
    return files


def objects_with(s, names):
    """Object literals in s whose top-level properties include all of names (or a spread named in names as '...')."""
    for o in sorted(s.kind):
        if s.kind[o] != "{" or o not in s.pair:
            continue
        before = s.masked[:o].rstrip()
        if before.endswith(")") and False:
            continue
        pr = s.props(o)
        have = {n for n, _, _ in pr}
        if all(n in have for n in names):
            yield o, pr


# ----------------------------------------------------------------------------------------------
# Reading the source
# ----------------------------------------------------------------------------------------------
def parse_screens(files, warn, S):
    """SCREENS and the F-key bar: from screens.ts's own literals, and from the sheet's text, key tables
    and rail where screens.ts does not write them (sheet.screens_table, sheet.fkey_bar)."""
    s = files["screens.ts"]
    raw = S.raw("screens.ts")
    screens = []
    for r in sheetmod.screens_table(raw, S.sheet):
        if r["where"] != "SCREENS":
            continue
        screens.append({"id": r["id"], "label": r["label"], "key": r["key"], "fkey": r["fkey"], "layer": r["layer"],
                        "rail": r["rail"], "help": r["help"], "loc": "%s:%d" % (s.rel, r["line"])})
    # the layer rule, copied: warn when the source changes
    expect = "s.layer === 'both' || s.layer === layer || (layer === 'station' && s.layer === 'operate')"
    if expect not in s.text:
        warn.append("screens.ts inLayer() changed: this script's copy of the layer rule is stale")
    fb = []
    for f in sheetmod.fkey_bar(raw, S.sheet):
        fb.append({"fkey": f["fkey"], "label_alts": f["labels"], "layer": f["layer"], "help": " | ".join(h or "" for h in f["helps"]),
                   "loc": "%s:%d" % (s.rel, f["line"])})
    if not screens or not fb:
        warn.append("screens.ts: the screen table or the F-key bar was not found")
    return screens, fb


def in_layer(sd, layer):
    return sd["layer"] == "both" or sd["layer"] == layer or (layer == "station" and sd["layer"] == "operate")


def fbar(fb, layer):
    out = []
    for f in fb:
        if f["layer"] == "both" or f["layer"] == layer:
            alts = f["label_alts"]
            label = alts[0]
            if len(alts) == 2:  # F8: layer === 'operate' ? 'Station setup' : 'Back to operate'
                label = alts[0] if layer == "operate" else alts[1]
            out.append({"fkey": f["fkey"], "label": label, "loc": f["loc"], "help": f["help"]})
    return out


def parse_index(files):
    s = files["screens/index.tsx"]
    comp_file = {}
    for m in re.finditer(r"import \{ (\w+) \} from '\./([^']+)';", s.text):
        base = m.group(2)
        for ext in (".tsx", ".ts"):
            k = "screens/" + base + ext
            if k in files:
                comp_file[m.group(1)] = k
    screen_file = {}
    for m in re.finditer(r"if \(id === '([^']+)'\) return <(\w+)", s.text):
        if m.group(2) in comp_file:
            screen_file[m.group(1)] = comp_file[m.group(2)]
    # DevConfirm is a lazy import (dev builds only); Placeholder draws any id index.tsx does not route.
    for sid, f in (("DEV-CONFIRM", "screens/DevConfirm.tsx"), ("(unrouted: Placeholder)", "screens/Placeholder.tsx")):
        if f in files:
            screen_file[sid] = f
    return screen_file


# Key table entries the new profile's sheet holds and classic's does not (src/sheet.test.ts NEW_ONLY): a screen reads
# one only where its layout names the part that uses it, so a profile without the entry never spreads it.
NEW_ONLY_KEYS = {("COMPOSE_KEYS", "more")}


def parse_key_tables(files):
    """NAME_KEYS tables: {table: {entry: def}} from every file under screens/ that exports one (the sheet's
    key words, as sheet.py puts them back), and SCREEN_KEYS {screen: table} from screens/msg/keys.ts."""
    tables = {}
    for f in sorted(files):
        if not f.startswith("screens/"):
            continue
        s = files[f]
        for m in re.finditer(r"export const (\w+_KEYS) = \{", s.text):
            if m.group(1) in tables:
                continue
            o = s.masked.index("{", m.end() - 1)
            t = tables.setdefault(m.group(1), {})
            for n, v, off in s.props(o):
                if v is None or not v.startswith("{"):
                    continue
                vo = s.masked.index("{", off)
                pr = {a: (b, c) for a, b, c in s.props(vo)}
                if "key" not in pr:
                    continue
                t[n] = {"key": (unq(pr["key"][0]) or ["?"])[0], "show": (unq(pr["show"][0]) or [None])[0] if "show" in pr else None,
                        "label": label_of(pr["label"][0]), "help": label_of(pr["help"][0]),
                        "changes": "changes" in pr and pr["changes"][0].strip() == "true",
                        "closesBox": "closesBox" in pr, "loc": s.loc(vo), "span": (f, vo, s.pair.get(vo, vo))}
    s = files["screens/msg/keys.ts"]
    screen_table = {}
    m = re.search(r"export const SCREEN_KEYS = \{", s.text)
    for mm in re.finditer(r"'([A-Z-]+)': (\w+_KEYS)", s.text[m.end():]):
        screen_table[mm.group(1)] = mm.group(2)
    return tables, screen_table


NAV_RE = [(re.compile(r"type:\s*'open',\s*screen:\s*'([A-Z-]+)'"), None), (re.compile(r"type:\s*'main'"), "MAIN"),
          (re.compile(r"type:\s*'back'"), "(back)"), (re.compile(r"type:\s*'guide'"), "(guide)")]


def nav_target(run):
    if not run:
        return None
    for rx, fixed in NAV_RE:
        m = rx.search(run)
        if m:
            return fixed or m.group(1)
    return None


def binding(screen, key, label, help_, loc, **kw):
    b = {"screen": screen, "key": key, "show": kw.get("show") or ("Space" if key == " " else None), "label": label, "help": help_,
         "changes": bool(kw.get("changes")), "bar": kw.get("bar", True), "unavailable": kw.get("unavailable"),
         "closesBox": bool(kw.get("closesBox")), "conditional": bool(kw.get("conditional")),
         "group": kw.get("group", 0), "via": kw.get("via"), "loc": loc, "target": kw.get("target"),
         "table_loc": kw.get("table_loc"), "table_span": kw.get("table_span")}
    return b


def raw_body(s, name):
    """Function `name`'s text in the file as written (before the sheet is put back), to its closing line."""
    try:
        with open(s.path, encoding="utf-8") as f:
            raw = f.read()
    except OSError:
        return ""
    m = re.search(r"(?:export )?function %s\(" % re.escape(name), raw)
    if not m:
        return ""
    end = raw.find("\n}\n", m.end())
    return raw[m.start():end if end >= 0 else len(raw)]


def scan_actions(files, screen_file, tables, screen_table, warn, sheet=None):
    """All screen bindings except MAIN's letters."""
    file_screens = {}
    for sid, f in screen_file.items():
        file_screens.setdefault(f, []).append(sid)
    out = []
    dynamic = []
    helpers = {}  # helper name -> [bindings]
    # helper definitions: functions returning Action or Action[]
    for f in sorted(files):
        s = files[f]
        if not f.startswith("screens/"):
            continue
        for m in re.finditer(r"(?:export )?function (\w+)\(", s.text):
            po = m.end() - 1
            pc = s.pair.get(po)
            if pc is None:
                continue
            tm = re.match(r"\s*:\s*Action(\[\])?\s*\{", s.text[pc + 1:])
            if not tm:
                continue
            o = pc + 1 + tm.end() - 1
            c = s.pair[o]
            body_t = s.text[o:c]
            hs = []
            for hm in re.finditer(r"hidden\('([^']+)',\s*'([^']+)'", body_t):
                hs.append(binding("(helper)", hm.group(1), hm.group(2), hm.group(2), s.loc(o + hm.start()), bar=False, via=m.group(1)))
            # hidden(LIST_KEYS.down, run): a table entry, not drawn on the bar
            for hm in re.finditer(r"hidden\((\w+_KEYS)\.(\w+),", body_t):
                d = tables.get(hm.group(1), {}).get(hm.group(2))
                if d is not None:
                    hs.append(binding("(helper)", d["key"], d["label"], d["help"], s.loc(o + hm.start()), bar=False,
                                      via=hm.group(1) + "." + hm.group(2), table_loc=d["loc"], table_span=d["span"]))
            # move('down', LIST_KEYS.down, run): a table entry, drawn on the bar when the layout list the
            # helper reads (layoutOf('msg-list.bar')) names it in this profile
            # The sheet puts layoutOf('name') back as [] (sheet.py), so the name is read from the file as written.
            lm = re.search(r"layoutOf\('([^']+)'\)", raw_body(s, m.group(1)))
            on_bar = set((sheet.layout(lm.group(1)) if sheet and lm else None) or [])
            for hm in re.finditer(r"\bmove\('(\w+)',\s*(\w+_KEYS)\.(\w+),", body_t):
                d = tables.get(hm.group(2), {}).get(hm.group(3))
                if d is not None:
                    hs.append(binding("(helper)", d["key"], d["label"], d["help"], s.loc(o + hm.start()), bar=hm.group(1) in on_bar,
                                      via=hm.group(2) + "." + hm.group(3), table_loc=d["loc"], table_span=d["span"]))
            # { ...LIST_KEYS.undo, help: ..., run }: a table entry, its own props over the table's
            for oo, pr in objects_with(s, ["...", "run"]):
                if not o < oo < c:
                    continue
                p = {a: (b, off) for a, b, off in pr}
                sp = re.fullmatch(r"(\w+_KEYS)\.(\w+)", p["..."][0])
                d = tables.get(sp.group(1), {}).get(sp.group(2)) if sp else None
                if d is None or "key" in p:
                    continue
                hs.append(binding("(helper)", d["key"], label_of(p["label"][0]) if "label" in p else d["label"],
                                  label_of(p["help"][0]) if "help" in p else d["help"], s.loc(oo), show=d["show"],
                                  changes=d["changes"] or ("changes" in p and p["changes"][0].strip() == "true"),
                                  via=sp.group(1) + "." + sp.group(2), table_loc=d["loc"], table_span=d["span"]))
            for oo, pr in objects_with(s, ["key", "run"]):
                if o < oo < c:
                    p = {a: (b, off) for a, b, off in pr}
                    k = unq(p["key"][0])
                    if k:
                        hs.append(binding("(helper)", k[0], label_of(p["label"][0]), label_of(p.get("help", (None,))[0]), s.loc(oo),
                                          changes=("changes" in p and p["changes"][0].strip() == "true"), via=m.group(1)))
            helpers[m.group(1)] = (f, o, c, hs)
    for f in sorted(files):
        s = files[f]
        if not f.startswith("screens/"):
            continue
        ids = file_screens.get(f, [])
        spans = [(v[1], v[2]) for v in helpers.values() if v[0] == f]
        for o, pr in objects_with(s, ["key", "run"]):
            if any(a < o < b for a, b in spans):
                continue
            p = {a: (b, off) for a, b, off in pr}
            ks = unq(p["key"][0])
            if ks is None:
                dynamic.append({"loc": s.loc(o), "key_expr": re.sub(r"\s+", " ", p["key"][0] or "(shorthand)")[:60]})
                continue
            if not all(NAMED_KEY.match(k) for k in ks):
                continue
            if not ids:
                warn.append("%s defines an action but no screen in index.tsx draws it" % s.loc(o))
                continue
            for k in ks:
                for sid in ids:
                    out.append(binding(sid, k, label_of(p["label"][0]), label_of(p.get("help", (None,))[0]), s.loc(o),
                                       show=(unq(p["show"][0]) or [None])[0] if "show" in p else None,
                                       changes=("changes" in p and p["changes"][0].strip() == "true"),
                                       bar=not ("bar" in p and p["bar"][0].strip() == "false"),
                                       unavailable=("unavailable" in p) or None,
                                       closesBox="closesBox" in p, conditional=s.conditional(o), group=s.group(o),
                                       target=nav_target(p["run"][0])))
        # key table entries spread into an action
        for o, pr in objects_with(s, ["..."]):
            for n, v, off in pr:
                if n != "...":
                    continue
                m = re.fullmatch(r"(\w+_KEYS)\.(\w+)", v)
                if not m or m.group(1) not in tables:
                    continue
                d = tables[m.group(1)].get(m.group(2))
                if d is None and (m.group(1), m.group(2)) in NEW_ONLY_KEYS:
                    continue   # the new profile's sheet only (a screen built in a chosen alternative); this profile's sheet has none
                if d is None:
                    warn.append("%s spreads %s.%s: not in the table" % (s.loc(off), m.group(1), m.group(2)))
                    continue
                p = {a: (b, off2) for a, b, off2 in pr}
                for sid in ids:
                    out.append(binding(sid, d["key"], d["label"], d["help"], s.loc(off), show=d["show"], changes=d["changes"],
                                       bar=not ("bar" in p and p["bar"][0].strip() == "false"),
                                       unavailable=("unavailable" in p) or None, closesBox=d["closesBox"],
                                       conditional=s.conditional(off), group=s.group(off), via=m.group(1) + "." + m.group(2),
                                       target=nav_target(p["run"][0]) if "run" in p else None, table_loc=d["loc"],
                                       table_span=d["span"]))
        # helper calls
        for name, (hf, ho, hc, hs) in helpers.items():
            if hf == f:
                continue
            for m in re.finditer(r"(?<![\w.])%s\(" % re.escape(name), s.masked):
                for sid in ids:
                    for h in hs:
                        b = dict(h)
                        b.update(screen=sid, loc=s.loc(m.start()), group=s.group(m.start()), conditional=s.conditional(m.start()),
                                 table_loc=h["loc"])
                        out.append(b)
    # table entries never spread: reported
    used = {(b["via"]) for b in out if b["via"]}
    # an entry handed to a helper that spreads it (moveActions' hidden(LIST_KEYS.down, run)) is spread too
    for f in sorted(files):
        if f.startswith("screens/"):
            used |= {"%s.%s" % hm.groups() for hm in re.finditer(r"\bhidden\((\w+_KEYS)\.(\w+),", files[f].text)}
            used |= {"%s.%s" % hm.groups()[1:] for hm in re.finditer(r"\bmove\('(\w+)',\s*(\w+_KEYS)\.(\w+),", files[f].text)}
    unused = []
    for tn, t in sorted(tables.items()):
        for en, d in sorted(t.items()):
            if "%s.%s" % (tn, en) not in used:
                unused.append("%s.%s (%s)" % (tn, en, d["loc"]))
    return out, dynamic, unused, helpers


def main_bindings(screens, files, warn):
    """MAIN's letters (Main.tsx builds one action per SCREENS entry with a key) and its own extra actions."""
    out = []
    s = files["screens/Main.tsx"]
    if "const entries = SCREENS.filter((s) => s.key && inLayer(s, state.layer));" not in s.text:
        warn.append("Main.tsx no longer builds MAIN's letters from SCREENS as this script reads it")
    loc = s.loc(s.text.index("const entries = SCREENS.filter"))
    for sd in screens:
        if sd["key"]:
            plain = re.sub(r"\s*\(.*\)$", "", sd["label"])
            layers = [l for l in ("operate", "station") if in_layer(sd, l)]
            b = binding("MAIN", sd["key"], plain, sd["label"] + ": " + sd["help"], loc, target=sd["id"])
            b["layers"] = layers
            b["full_label"] = sd["label"]
            b["screen_id"] = sd["id"]
            out.append(b)
    for m in re.finditer(r"actions\.push\(\{ key: '([^']+)', label: ([^,]+(?:\?[^,]+:[^,]+)?), help: ([^,]+), (changes: true, )?run", s.text):
        pass  # covered by objects_with above
    return out


def frame_keys(files, spec_lines, warn):
    k = files["keys.ts"]
    rows = []
    checks = [
        ("Ctrl+= / Ctrl++", "text bigger", r"e\.key === '=' \|\| e\.key === '\+'"),
        ("Ctrl+-", "text smaller", r"e\.key === '-' \|\| e\.key === '_'"),
        ("Ctrl+0", "text size as it was", r"e\.key === '0'\) return \{ kind: 'scale'"),
        ("Shift+F1", "Keys and states (HELP)", r"e\.key === 'F1' && e\.shiftKey"),
        ("F1..F12", "frame F-key (the screen's own F-key, see the F-key bar)", r"\^F\(\[1-9\]\|1\[0-2\]\)\$"),
        ("Ctrl+R/W/L/P/S/F", "swallowed (browser keys), unless the screen binds it", r"\['r', 'R', 'w', 'W', 'l', 'L', 'p', 'P', 's', 'S', 'f', 'F'\]"),
        ("Esc", "back one screen (in a field: leave the field; with a box open: close it)", r"e\.key === 'Escape'\) return \{ kind: 'back' \}"),
        ("?", "the guide page for this screen", r"e\.key === '\?'\) return \{ kind: 'guide' \}"),
        ("q", "the start screen (MAIN)", r"e\.key === 'q'\) return \{ kind: 'main' \}"),
        ("screen letters (MAIN only)", "open the screen the letter names", r"c\.screen === 'MAIN' && e\.key\.length === 1"),
    ]
    for key, what, rx in checks:
        m = re.search(rx, k.text)
        if not m:
            warn.append("keys.ts: pattern for %r not found" % key)
            continue
        rows.append({"key": key, "does": what, "loc": k.loc(m.start())})
    return rows


def field_handlers(files, screen_file):
    file_screens = {}
    for sid, f in screen_file.items():
        file_screens.setdefault(f, []).append(sid)
    out = []
    for f in sorted(files):
        if not f.startswith("screens/"):
            continue
        s = files[f]
        for m in re.finditer(r"\b(?:e|ev|event)\.key === '([^']+)'", s.text):
            ln = s.line(m.start())
            line = s.text.split("\n")[ln - 1]
            out.append({"screens": sorted(file_screens.get(f, [])) or ["(shared: %s)" % f], "key": m.group(1),
                        "loc": s.loc(m.start()), "code": re.sub(r"\s+", " ", line.strip())[:110]})
    return out


# ----------------------------------------------------------------------------------------------
# Judgement
# ----------------------------------------------------------------------------------------------
def words(label, full=None):
    t = " ".join(x for x in (label, full) if x)
    ws = re.findall(r"[A-Za-z0-9]+", t)
    return [w for w in ws if w.lower() not in STOP]


def mnemonic(b, siblings):
    key = b["show"] or b["key"]
    raw = b["key"]
    if CONVENTIONAL.match(raw):
        return {"level": "pass", "why": "conventional key name"}
    ch = raw.split("+")[-1]
    if len(ch) != 1:
        return {"level": "pass", "why": "named key"}
    if ch == "q" and b.get("target") == "MAIN":
        return {"level": "weak", "why": "q is the usual quit key; the label says Start"}
    ws = words(b["label"], b.get("full_label"))
    if not ws:
        return {"level": "none", "why": "no label"}
    first = ws[0]
    low = ch.lower()
    if first[0].lower() == low:
        return {"level": "strong", "why": "first letter of '%s'" % first}
    for w in ws[1:]:
        if w[0].lower() == low:
            return {"level": "ok", "why": "first letter of '%s'" % w}
    if ch.isdigit():
        if any(ch in w for w in ws):
            return {"level": "ok", "why": "digit is in the label"}
        return {"level": "none", "why": "a digit with no digit in the label"}
    if ch.isupper():
        for o in siblings:
            if o["key"] == ch.lower() and set(w.lower() for w in words(o["label"])) & set(w.lower() for w in ws):
                return {"level": "ok", "why": "Shift variant of %s '%s'" % (o["key"], o["label"])}
    for w in ws:
        if low in w.lower():
            return {"level": "weak", "why": "'%s' is inside '%s'" % (ch, w)}
    ids = [w for w in re.findall(r"[A-Za-z]+", b.get("screen_id", "")) if w[0].lower() == low]
    if ids:
        return {"level": "none", "why": "only the first letter of '%s' in the internal screen id %s, which the operator does not see" % (ids[0], b["screen_id"])}
    return {"level": "none", "why": "no word of the label starts with or holds '%s'" % ch}


def norm_label(l):
    return re.sub(r"\s*\(.*?\)", "", l).strip().lower()


def standard_basis(b):
    hits = [c for rx, c in TERM_BASIS if rx.search(b["label"] + " " + b.get("full_label", "") + " " + b.get("help", ""))]
    return " ; ".join(hits) if hits else "none found"


def spec_lists(core):
    """Keys the core spec names (gale-web-screens.md section 3) and where. None when the spec is absent."""
    t = core.text("docs/gale-web-screens.md") if core else None
    if t is None:
        return None
    lines = t.split("\n")
    for i, l in enumerate(lines):
        if l.startswith("Every key from gale-term-mm-bbs-screens.md v1.2 works the same here"):
            body = l + " " + lines[i + 1]
            m1 = re.search(r"single letters from the main screen:\s*([a-z ]+)", body)
            m2 = re.search(r"on screens:\s*([A-Za-z ,]+)", body)
            return {"main": m1.group(1).split(), "screens": [x for x in re.findall(r"\b[A-Za-z]\b", m2.group(1))],
                    "loc": "gale-web-screens.md:%d-%d" % (i + 1, i + 2),
                    "term_loc": spec_term_loc(core)}
    return None


def spec_term_loc(core):
    t = core.text("docs/gale-term-mm-bbs-screens.md")
    if t is None:
        return None
    lines = t.split("\n")
    out = {}
    for i, l in enumerate(lines):
        if l.startswith("## 2. Key map from main screen"):
            out["main"] = "gale-term-mm-bbs-screens.md:%d" % (i + 1)
        if l.startswith("Enter -> MSG-VIEW. `k` = QSL selected."):
            out["inbox"] = "gale-term-mm-bbs-screens.md:%d" % (i + 1)
    return out


def analyse(screens, fb, bindings, mains, frame, spec, warn):
    sid_def = {s["id"]: s for s in screens}
    all_b = mains + bindings
    by_screen = {}
    for b in all_b:
        by_screen.setdefault(b["screen"], []).append(b)
    for sid in by_screen:
        by_screen[sid].sort(key=lambda b: (b["loc"].rsplit(":", 1)[0], int(b["loc"].rsplit(":", 1)[1]), b["key"]))
    for sid, bl in by_screen.items():
        for b in bl:
            b["mnemonic"] = mnemonic(b, bl)
            b["standard_basis"] = standard_basis(b)
    # spec membership
    for b in all_b:
        if spec is None:
            b["in_core_spec"] = None
        elif b["screen"] == "MAIN":
            b["in_core_spec"] = b["key"] in spec["main"]
        else:
            b["in_core_spec"] = (b["key"] in spec["screens"]) or CONVENTIONAL.match(b["key"]) is not None or b["key"] in ("Ctrl+Enter",)
    findings = []

    def add(fid, sev, title, screen, locs, detail, purpose, basis, rank):
        findings.append({"id": fid, "severity": sev, "title": title, "screens": screen, "loc": locs, "detail": detail,
                         "there_for": purpose, "standard_basis": basis, "rank": rank})

    rail = {l: [s for s in screens if s["rail"] and in_layer(s, l)] for l in ("operate", "station")}

    # R1 rail letters against screen actions
    coll, dead = [], []
    rail_keys = {}
    for sid, bl in sorted(by_screen.items()):
        if sid == "MAIN" or sid not in sid_def:
            continue
        for l in ("operate", "station"):
            if not in_layer(sid_def[sid], l):
                continue
            for r in rail[l]:
                rk = r["key"]
                if not rk or len(rk) != 1:
                    continue
                if r["id"] == sid:
                    continue
                same = [b for b in bl if b["key"] == rk]
                if same:
                    for b in same:
                        if b["target"] == r["id"]:
                            continue
                        coll.append({"screen": sid, "layer": l, "key": rk, "rail_label": r["label"], "action": b["label"],
                                     "changes": b["changes"], "loc": b["loc"], "bar": b["bar"]})
                else:
                    dead.append({"screen": sid, "layer": l, "key": rk, "rail_label": r["label"]})
    rail_letters = {l: [r for r in rail[l] if r["key"] and len(r["key"]) == 1] for l in rail}
    n_pairs = len({(d["screen"], d["layer"]) for d in dead}) or 1
    seen = set()
    coll_u = []
    for c in coll:
        k = (c["screen"], c["key"], c["action"])
        if k not in seen:
            seen.add(k)
            coll_u.append(dict(c, layer="+".join(sorted({x["layer"] for x in coll if (x["screen"], x["key"], x["action"]) == k}, reverse=True))))
    coll_u.sort(key=lambda c: (c["screen"], c["key"], c["action"]))
    hi = [c for c in coll_u if c["changes"]]
    screens_hit = sorted({c["screen"] for c in coll_u})
    add("K1", "high", "A letter drawn on the key rail does something else on the screen you are on",
        "all screens with a rail", sorted({c["loc"] for c in hi})[:6],
        "The rail draws each start-screen letter beside its screen on every screen, but a letter opens a screen only on MAIN "
        "(keys.ts frameKey, MAIN only). On %d screens, %d rail letter and layer pairings are also a different action there; %d of them change "
        "state at once (examples: %s)." % (len(screens_hit), len(coll_u), len(hi),
                                         "; ".join("%s: rail '%s' = %s, here '%s'" % (c["screen"], c["rail_label"], c["key"], c["action"]) for c in hi[:4])),
        "The rail is the click-and-learn map of the start screen (gale-web-screens.md:40 section 2 item 2: the key map is always visible); "
        "its letters are the gale-term start-screen keys (gale-term-mm-bbs-screens.md section 2).",
        "none found", 1)
    add("K2", "high", "Rail letters that do nothing off the start screen",
        "all screens with a rail", ["apps/gale-web/src/keys.ts:%s" % (frame_loc(frame, "screen letters (MAIN only)") or "?")],
        "Across %d screen and layer pairs the rail draws %d letters that are bound to nothing on that screen (on average %d per screen of the %d-%d letters drawn); "
        "pressed there the key does nothing and says nothing (frameKey returns none). Press q first, then the letter." % (
            n_pairs, len(dead), round(len(dead) / max(n_pairs, 1)), min(len(letters_l) for letters_l in rail_letters.values()),
            max(len(letters_l) for letters_l in rail_letters.values())),
        "Same as K1.", "none found", 2)
    # F-keys
    st_only = [f for f in fb if f["layer"] == "station"]
    add("K3", "medium", "F-keys are global only in Station setup; in Operate five of them refuse",
        "all screens", [f["loc"] for f in st_only][:6],
        "F-keys %s are drawn only in the Station layer. Pressed in Operate each says 'is under Station setup: press F8 first' "
        "(frame/guards.ts fkeyCommand; screens.ts fkeyBar). HELP lists 'On every screen' F-keys by the layer in view. "
        "F8 changes its own label by layer, F1 is the guide and Shift+F1 is HELP." % ", ".join(f["fkey"] for f in st_only),
        "The layers keep Operate to inbox, read, compose, send, outbox and status (screens.ts header; gale-web-screens.md section 8).",
        "none found", 6)
    # letters in the frame
    add("K4", "low", "Two letter keys are global, which the rule gives to the screen: q and ?",
        "all screens", [frame_loc_full(frame, "q"), frame_loc_full(frame, "?")],
        "keys.ts takes q (start screen) and ? (guide) on every screen when the screen's own action list does not bind them. "
        "Also y is the only yes in a question (confirm/protected.ts), and it is RX LOG's key on MAIN and 'Copy groups' on MSG-VIEW "
        "and 'Leave, drop it' on COMPOSE; keys.ts QUESTION_SETTLE_MS exists because of that clash.",
        "q and ? are the escape routes a new operator needs; y is the keyboard-only yes of the safety rule (gale-web-screens.md section 4).",
        "none found", 10)
    # case pairs
    pairs = []
    for sid, bl in sorted(by_screen.items()):
        d = {}
        for b in bl:
            if len(b["key"]) == 1 and b["key"].isalpha():
                d.setdefault((b["key"].lower(), 0), []).append(b)
        for (low, g), items in sorted(d.items()):
            ks = sorted({i["key"] for i in items})
            if len(ks) > 1:
                lo = [i for i in items if i["key"] == low][0]
                up = [i for i in items if i["key"] != low][0]
                rel = bool(set(w.lower() for w in words(lo["label"])) & set(w.lower() for w in words(up["label"])))
                pairs.append({"screen": sid, "lower": low, "lower_label": lo["label"], "upper_label": up["label"], "related": rel,
                              "lower_help": lo["help"], "upper_help": up["help"],
                              "changes": lo["changes"] or up["changes"], "loc": up["loc"]})
    unrel = [p for p in pairs if not p["related"]]
    add("K5", "high", "Two actions differ only in letter case, and the pair is unrelated",
        ", ".join(sorted({p["screen"] for p in unrel})), [p["loc"] for p in unrel][:8],
        "; ".join("%s: %s '%s' / %s '%s'" % (p["screen"], p["lower"], p["lower_label"], p["lower"].upper(), p["upper_label"]) for p in unrel)
        + ". With Caps Lock on, one does the other's job. screens.ts says no two start-screen keys differ only in case; MAIN has t (TRAINING) and T (trim the scan).",
        "; ".join("%s %s: %s | %s %s: %s" % (p["screen"], p["lower"], p["lower_help"], p["screen"], p["lower"].upper(), p["upper_help"]) for p in unrel),
        "none found", 5)
    # mnemonic
    none_b = [b for b in all_b if b["mnemonic"]["level"] == "none"]
    weak_b = [b for b in all_b if b["mnemonic"]["level"] == "weak"]
    main_none = [b for b in none_b if b["screen"] == "MAIN"]
    add("K6", "medium", "Start-screen letters with no mnemonic",
        "MAIN (and the rail)", sorted({b["loc"] for b in main_none})[:1],
        "%d of MAIN's %d letters pass no mnemonic test: %s. Weak: %s." % (
            len(main_none), len([b for b in mains if len(b["key"]) == 1]),
            ", ".join("%s (%s)" % (b["key"], b["label"]) for b in main_none),
            ", ".join("%s (%s)" % (b["key"], b["label"]) for b in weak_b if b["screen"] == "MAIN")),
        "screens.ts comments say several are free letters picked for gale-term parity (v recordings, x settings, f forms, n details); the core spec lists only "
        "m p o c s a r b g u e for the start screen (gale-web-screens.md:53-54).",
        "none found; the start-screen letters m p o c s a r b g u e come from the core spec (gale-term-mm-bbs-screens.md section 2), not a standard", 4)
    other_none = [b for b in none_b if b["screen"] != "MAIN"]
    add("K7", "low", "Action keys on other screens with no mnemonic",
        "see list", sorted({b["loc"] for b in other_none})[:12],
        "; ".join("%s %s '%s'" % (b["screen"], b["key"], b["label"]) for b in other_none[:40]),
        "Each is an action of its screen; the label says what.", "none found for the keys; terms: QSL (ACP 131(F) PDF p.35), Cancel (ACP 127(G) para 424 PDF p.74)", 8)
    # duplicates of one command on one screen
    dups = []
    for sid in sorted(by_screen):
        if sid not in sid_def or sid == "guide":
            continue
        for l in ("operate", "station"):
            if not in_layer(sid_def[sid], l):
                continue
            tgt = {}
            for r in rail[l]:
                if r["id"] != sid:
                    tgt.setdefault(r["id"], []).append("rail %s" % (r["key"] or r["fkey"]))
            for f in fbar(fb, l):
                t = next((s["id"] for s in screens if s["fkey"] == f["fkey"]), None)
                if f["fkey"] == "F10":
                    t = "MAIN"
                if t and t != sid:
                    tgt.setdefault(t, []).append("F-key bar %s" % f["fkey"])
            for b in by_screen[sid]:
                if b["target"] and b["bar"] and (b["screen"] != "MAIN" or l in b.get("layers", [l])):
                    t = b["target"]
                    if t not in ("(back)", "(guide)"):
                        tgt.setdefault(t, []).append("action bar %s" % (b["show"] or b["key"]))
            for t, w in sorted(tgt.items()):
                if len(w) >= 2 and (sid != "MAIN" or True) and any(x.startswith("action bar") for x in w):
                    keys_ = {x.split(" ", 2)[-1] for x in w}
                    dups.append({"screen": sid, "layer": l, "command": t, "where": w, "different_keys": len(keys_) > 1})
    maxd = sorted(dups, key=lambda d: (-len(d["where"]), d["screen"], d["layer"], d["command"]))
    diff = [d for d in maxd if d["different_keys"]]
    ex = [d for d in diff if d["screen"] != "MAIN"][:2] + [d for d in diff if d["screen"] == "MAIN"][:1]
    add("K8", "medium", "One command shown in more than one place, under different keys",
        ", ".join(sorted({d["screen"] for d in dups})[:10]) + (" ..." if len({d["screen"] for d in dups}) > 10 else ""),
        sorted({"apps/gale-web/src/screens/msg/keys.ts:%s" % "?"})[:0] or ["see json: duplicates"],
        "%d screen and layer pairs show a command on the action bar and again on the rail or F-key bar; %d of them under different keys. Examples: %s. "
        "On MAIN every letter is drawn twice, on the rail and on the action bar, and five are drawn a third time in the sentence under the title." % (
            len(dups), len(diff), "; ".join("%s (%s): %s = %s" % (d["screen"], d["layer"], d["command"], ", ".join(d["where"])) for d in ex)),
        "The rail and F-key bar are the frame (gale-web-screens.md:36-46 section 2 items 2 and 6); the action bar is the screen's own.",
        "none found", 3)
    # Esc and other keys with several meanings
    esc = {}
    for b in all_b:
        if b["key"] == "Escape":
            esc.setdefault(norm_label(b["label"]), []).append(b["screen"])
    add("K9", "low", "Esc means Back, Close, Stay or Close, not saved depending on the screen",
        "many", [], "; ".join("'%s' on %d screens" % (k, len(set(v))) for k, v in sorted(esc.items(), key=lambda kv: (-len(set(kv[1])), kv[0]))),
        "A box closes first, then the screen goes back (gale-web-screens.md:57; keys.ts escClosesBox).", "none found", 9)
    # letters that change meaning
    meaning = {}
    for b in all_b:
        if len(b["key"]) == 1 and b["screen"] != "MAIN":
            meaning.setdefault(b["key"], {}).setdefault(norm_label(b["label"]), set()).add(b["screen"])
    for b in mains:
        meaning.setdefault(b["key"], {}).setdefault("MAIN opens " + norm_label(b["label"]), set()).add("MAIN")
    changing = {k: v for k, v in meaning.items() if len(v) > 1}
    # hidden keys
    hidden = [b for b in all_b if not b["bar"] and len(b["key"]) == 1]
    nohint = []
    for b in hidden:
        nohint.append(b)
    add("K10", "medium", "Keys that work but are not drawn on the action bar",
        ", ".join(sorted({b["screen"] for b in nohint})), sorted({b["loc"] for b in nohint})[:6],
        "; ".join("%s %s '%s'" % (b["screen"], b["key"], b["label"]) for b in nohint),
        "Filters and toggles kept off the bar to keep it short (screens/msg/keys.ts: bar false); the help line shows them on hover only.",
        "none found", 7)
    # same label different key
    lab = {}
    for b in all_b:
        if b["screen"] == "MAIN":
            continue
        lab.setdefault(norm_label(b["label"]), {}).setdefault(b["key"], set()).add(b["screen"])
    samelab = {k: v for k, v in lab.items() if len(v) > 1 and k not in ("back", "close", "stay", "save", "read again", "up", "down", "topic", "top", "end", "first", "last", "page up", "page down", "next tab", "previous tab")}
    add("K11", "low", "The same action has different keys on different screens",
        "many", [], "; ".join("%s: %s" % (k, ", ".join("%s on %s" % (kk, "/".join(sorted(vv))) for kk, vv in sorted(v.items())))
                              for k, v in sorted(samelab.items())),
        "Each screen's keys were chosen with its own gale-term view (gale-term-mm-bbs-screens.md).", "none found", 11)
    findings.sort(key=lambda f: (f["rank"], f["id"]))
    return {"by_screen": by_screen, "findings": findings, "rail_collisions": coll_u, "dead_rail": dead, "case_pairs": pairs,
            "changing": changing, "dups": maxd, "samelab": samelab, "mnemonic_none": none_b, "mnemonic_weak": weak_b}


def frame_loc(frame, key):
    for r in frame:
        if r["key"] == key:
            return r["loc"].split(":")[1]
    return None


def frame_loc_full(frame, key):
    for r in frame:
        if r["key"] == key:
            return r["loc"]
    return "keys.ts"


def hints(b, files, screen_file, all_by_screen):
    """Where a binding is shown, as text. Heuristic: see the docstring."""
    where = []
    if b["unavailable"]:
        where.append("action bar, greyed with its reason")
    elif b["bar"]:
        where.append("action bar: %s %s" % (b["show"] or b["key"], b["label"]))
    else:
        where.append("not drawn on the action bar")
    f = screen_file.get(b["screen"])
    if f and f in files:
        s = files[f]
        extra = files.get("screens/msg/keys.ts") if b["via"] else None
        k = re.escape(b["show"] or b["key"])
        rx = [r"<b>%s</b>" % k, r"[Pp]ress(?: <b>)? ?%s\b" % k]
        if len(b["key"]) == 1:
            rx.append(r"[(;.,] ?%s (?:shows|puts|brings|releases|reloads|stops|opens|adds|goes|plays|undoes)" % k)
        seen = set()
        # Matched with the tags taken out (untag keeps every newline, so a line number counts the same).
        body = untag(s.text)
        for r in rx:
            for m in re.finditer(r, body):
                line = body.count("\n", 0, m.start()) + 1
                if b["loc"].split(":")[0] == s.rel and abs(line - int(b["loc"].split(":")[1])) < 1:
                    continue
                seen.add(line)
        for ln in sorted(seen):
            where.append("body text %s:%d" % (s.rel, ln))
        if extra is not None and len(b["key"]) == 1:
            # the help strings of the key tables: msg/keys.ts, and the file of the table the binding comes
            # from. A table entry's own help is not a mention of it: its span is left out (its line, where
            # the binding names no span).
            span = b.get("table_span")
            own = int(b["table_loc"].rsplit(":", 1)[1]) if b.get("table_loc") and not span else -1
            extras = [extra] + ([files[span[0]]] if span and span[0] in files and files[span[0]] is not extra else [])
            for ex in extras:
                ex_t = ex.text
                hits = set()
                for r in rx[2:]:
                    for m in re.finditer(r, ex_t):
                        if span and ex.rel == files[span[0]].rel and span[1] <= m.start() <= span[2]:
                            continue
                        hits.add(ex_t.count("\n", 0, m.start()) + 1)
                hits = sorted(hits - {own})
                if hits:
                    where.append("named in help strings %s:%s" % (ex.rel, ",".join(str(x) for x in hits)))
    return where


# ----------------------------------------------------------------------------------------------
# Output
# ----------------------------------------------------------------------------------------------
def build(src, core, profile=None):
    warn = []
    S = sheetmod.Source(src, profile)
    files = read_tree(src, S)
    for f, s in sorted(files.items()):
        if not s.balanced and (f.startswith("screens/") or "/" not in f):
            warn.append("%s: brackets do not pair after masking; bindings there may be missed" % s.rel)
    screens, fb = parse_screens(files, warn, S)
    screen_file = parse_index(files)
    tables, screen_table = parse_key_tables(files)
    bindings, dynamic, unused, helpers = scan_actions(files, screen_file, tables, screen_table, warn, S.sheet)
    mains = main_bindings(screens, files, warn)
    spec = spec_lists(core)
    frame = frame_keys(files, spec, warn)
    handlers = field_handlers(files, screen_file)
    res = analyse(screens, fb, bindings, mains, frame, spec, warn)
    for sid, bl in res["by_screen"].items():
        for b in bl:
            b["shown"] = hints(b, files, screen_file, res["by_screen"])
    # key tables whose screen has no spread of an entry
    ctrlk = any("'k'" in files[f].text and "ctrlKey" in files[f].text and f == "keys.ts" and re.search(r"ctrlKey[^\n]*'k'", files[f].text)
                for f in files)
    # the rule's source
    k = files["keys.ts"]
    rule = {
        "sentence_found": False,
        "searched": "ROADMAP.md, docs/*.md, apps/gale-web/README.md, apps/gale-web/guide, apps/gale-web/src, the core spec gale-web-screens.md and gale-term-mm-bbs-screens.md for: function keys are global, letter keys, F-keys",
        "stated_in_pieces": [
            {"what": "F-keys open a screen 'from any screen'", "loc": next(s["loc"] for s in screens if s["id"] == "MAIN").split(":")[0] + ":14"},
            {"what": "Core spec section 3: 'F-keys as in section 2'; letters 'from the main screen'; 'Letters go to the focused text field when one has focus'",
             "loc": spec["loc"] if spec else "gale-web-screens.md:53-57 (spec not found here)"},
            {"what": "Letters open screens on MAIN only (c.screen === 'MAIN' && e.key.length === 1)", "loc": frame_loc_full(frame, "screen letters (MAIN only)")},
            {"what": "HELP lists the frame's keys 'On every screen' (FRAME_KEYS)", "loc": "apps/gale-web/src/screens/parity/Help.tsx:%d" % files["screens/parity/Help.tsx"].line(re.search(r"export const (?:FRAME_KEYS|frameKeys)\b", files["screens/parity/Help.tsx"].text).start())},
        ],
        "ctrl_k_in_source": bool(ctrlk),
    }
    return {"warnings": warn, "files": files, "screens": screens, "fb": fb, "tables": tables, "bindings": bindings, "mains": mains,
            "dynamic": dynamic, "unused": unused, "helpers": {k: v[3] for k, v in helpers.items()}, "frame": frame,
            "handlers": handlers, "res": res, "rule": rule, "spec": spec, "screen_file": screen_file,
            "core_ref": core.sha if core else None}


def esc_md(s):
    return str(s).replace("|", "\\|").replace("\n", " ")


def to_json(r):
    res = r["res"]
    out = {
        "generated_by": "tools/ui_audit/keymap.py",
        "core_ref": r["core_ref"],
        "warnings": r["warnings"],
        "rule": r["rule"],
        "mnemonic_rule": MNEMONIC_RULE,
        "standards": {"note": BASIS_NOTE, "predecessor_manual": MANUAL_NOTE},
        "core_spec_keys": r["spec"] and {"main": r["spec"]["main"], "screens": r["spec"]["screens"], "loc": r["spec"]["loc"]},
        "frame_keys": r["frame"],
        "fkey_bar": {l: fbar(r["fb"], l) for l in ("operate", "station")},
        "rail": {l: [{"key": s["key"] or s["fkey"], "screen": s["id"], "label": s["label"]} for s in r["screens"] if s["rail"] and in_layer(s, l)]
                 for l in ("operate", "station")},
        "findings": res["findings"],
        "rail_collisions": res["rail_collisions"],
        "dead_rail_keys": res["dead_rail"],
        "case_pairs": res["case_pairs"],
        "letters_changing_meaning": {k: {l: sorted(v) for l, v in sorted(d.items())} for k, d in sorted(res["changing"].items())},
        "duplicates": res["dups"],
        "same_action_different_key": {k: {kk: sorted(vv) for kk, vv in sorted(v.items())} for k, v in sorted(res["samelab"].items())},
        "screens": {sid: [{k: v for k, v in b.items() if k != "table_span"} for b in bl] for sid, bl in sorted(res["by_screen"].items())},
        "field_handlers": r["handlers"],
        "blind_spots": {"dynamic_keys": r["dynamic"], "key_table_entries_never_spread": r["unused"]},
    }
    return json.dumps(out, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def to_md(r):
    res = r["res"]
    L = []
    w = L.append
    w("# Key map of the MARSCOMAP operator interface\n")
    w("Written by `tools/ui_audit/keymap.py` from `apps/gale-web/src`; do not edit by hand. Rerun: `python3 -I tools/ui_audit/keymap.py` "
      "(`--check` compares). Data: `keymap.json`. Source locations are file:line in the repository.\n")
    w("Core spec read at phoenix_nest_mars %s (src/appliance-core/docs, with git show).\n" % (r["core_ref"] or "(not read)"))
    if r["warnings"]:
        w("**Script warnings:** " + "; ".join(r["warnings"]) + "\n")
    w("## 1. The rule and where it is stated\n")
    w("Rule (from the review brief): function keys are global; letter keys belong to the screen.\n")
    w("**NOT DETERMINABLE:** that sentence is not written in the repository or the core spec as such. Searched: %s. It is stated in pieces:\n" % r["rule"]["searched"])
    for p in r["rule"]["stated_in_pieces"]:
        w("- %s (`%s`)" % (p["what"], p["loc"]))
    w("- Ctrl+K command line (core spec section 3): %s.\n" % ("found in source" if r["rule"]["ctrl_k_in_source"] else "NOT in the source (keys.ts has no Ctrl+K); the spec promises it (gale-web-screens.md:58)"))
    w("## 2. Standards check (Alex's addendum)\n")
    w(BASIS_NOTE + "\n")
    w("Terms that do have a standard basis: **QSL**: %s. **Receipt** (Got it + receipt): %s. **Cancel**: %s. Every key in this audit is therefore marked `none found` for standard basis; the "
      "start-screen letters and message-screen keys named in the core spec are marked with that spec as their derivation (it is not a standard).\n" % (QSL, AKNLDG, CANCEL))
    w(MANUAL_NOTE + "\n")
    w("## 3. Findings, worst for a new operator first\n")
    w("| # | Severity | Finding | Where | What it says | What it is there for | Standard basis |")
    w("|---|---|---|---|---|---|---|")
    for f in res["findings"]:
        w("| %s | %s | %s | %s | %s | %s | %s |" % (f["id"], f["severity"], esc_md(f["title"]), esc_md(f["screens"] + (" ; " + ", ".join(f["loc"][:4]) if f["loc"] else "")),
                                                   esc_md(f["detail"]), esc_md(f["there_for"]), esc_md(f["standard_basis"])))
    w("")
    w("### 3.1 Rail letters against screen actions that change state (K1)\n")
    w("| Screen | Layer | Key | Rail says | The screen's own action | Changes state | file:line |")
    w("|---|---|---|---|---|---|---|")
    for c in res["rail_collisions"]:
        w("| %s | %s | %s | %s | %s | %s | %s |" % (c["screen"], c["layer"], c["key"], esc_md(c["rail_label"]), esc_md(c["action"]), "yes" if c["changes"] else "no", c["loc"]))
    w("")
    w("### 3.2 Case pairs (K5)\n")
    w("| Screen | Key | Lower | Upper | Related | file:line |")
    w("|---|---|---|---|---|---|")
    for p in res["case_pairs"]:
        w("| %s | %s | %s | %s | %s | %s |" % (p["screen"], p["lower"], esc_md(p["lower_label"]), esc_md(p["upper_label"]), "yes" if p["related"] else "NO", p["loc"]))
    w("")
    w("### 3.3 One command, several places (K8)\n")
    w("| Screen | Layer | Command | Shown as |")
    w("|---|---|---|---|")
    for d in res["dups"]:
        w("| %s | %s | %s | %s |" % (d["screen"], d["layer"], d["command"], esc_md(", ".join(d["where"]))))
    w("")
    w("### 3.4 Letters whose meaning changes between screens\n")
    w("| Key | Meanings (screens) |")
    w("|---|---|")
    for k, d in sorted(res["changing"].items()):
        w("| %s | %s |" % (k, esc_md("; ".join("%s: %s" % (l, "/".join(sorted(v))) for l, v in sorted(d.items())))))
    w("")
    w("### 3.5 Keys with no mnemonic, or a weak one\n")
    w("Rule: " + MNEMONIC_RULE + "\n")
    w("| Screen | Key | Action | Level | Why | file:line |")
    w("|---|---|---|---|---|---|")
    for b in res["mnemonic_none"] + res["mnemonic_weak"]:
        w("| %s | %s | %s | %s | %s | %s |" % (b["screen"], b["show"] or b["key"], esc_md(b["label"]), b["mnemonic"]["level"], esc_md(b["mnemonic"]["why"]), b["loc"]))
    w("")
    w("## 4. Frame keys (every screen)\n")
    w("| Key | What it does | file:line |")
    w("|---|---|---|")
    for f in r["frame"]:
        w("| %s | %s | %s |" % (esc_md(f["key"]), esc_md(f["does"]), f["loc"]))
    w("")
    for l in ("operate", "station"):
        w("### F-key bar, %s layer\n" % l)
        w("| F-key | Label | file:line |")
        w("|---|---|---|")
        for f in fbar(r["fb"], l):
            w("| %s | %s | %s |" % (f["fkey"], esc_md(f["label"]), f["loc"]))
        w("")
    for l in ("operate", "station"):
        w("### Key rail, %s layer (drawn on every screen; a letter opens its screen on MAIN only)\n" % l)
        w("| Rail key | Screen | Label |")
        w("|---|---|---|")
        for s in r["screens"]:
            if s["rail"] and in_layer(s, l):
                w("| %s | %s | %s |" % (s["key"] or s["fkey"], s["id"], esc_md(s["label"])))
        w("")
    w("## 5. Bindings per screen\n")
    w("`Where shown` is what the script can see (action bar, body text); every action's help line shows on hover. `Key in spec list` = that key letter is in the core spec's list (gale-web-screens.md:53-54; the letter only, not the action); "
      "`Std` = standard basis. Layer: `op` Operate, `st` Station, `both` is on MAIN's letters.\n")
    sd = {s["id"]: s for s in r["screens"]}
    for sid in sorted(res["by_screen"], key=lambda x: (x != "MAIN", x)):
        bl = res["by_screen"][sid]
        d = sd.get(sid)
        w("### %s%s\n" % (sid, " (%s)" % d["label"] if d else ""))
        if d:
            w("Layer: %s. File: %s.\n" % (d["layer"], "apps/gale-web/src/" + r["screen_file"].get(sid, "?") if sid != "MAIN" else "apps/gale-web/src/screens/Main.tsx"))
        w("| Key | Action | Changes | Where shown | Mnemonic | Key in spec list | Std | file:line |")
        w("|---|---|---|---|---|---|---|---|")
        for b in bl:
            lay = ""
            if sid == "MAIN":
                lay = " [%s]" % "+".join("op" if x == "operate" else "st" for x in b.get("layers", []))
            sp = "n/a" if b["in_core_spec"] is None else ("yes" if b["in_core_spec"] else "no")
            w("| %s | %s%s | %s | %s | %s (%s) | %s | %s | %s |" % (
                esc_md(b["show"] or b["key"]), esc_md(b["label"]) + (" (conditional)" if b["conditional"] else ""), lay, "yes" if b["changes"] else "",
                esc_md("; ".join(b["shown"])), b["mnemonic"]["level"], esc_md(b["mnemonic"]["why"]), sp, esc_md(b["standard_basis"]), b["loc"]))
        w("")
    w("## 6. Field handlers (keys inside a box, not on the action bar)\n")
    w("| Screen | Key | Code | file:line |")
    w("|---|---|---|---|")
    for h in r["handlers"]:
        w("| %s | %s | `%s` | %s |" % (esc_md(", ".join(h["screens"])), h["key"], esc_md(h["code"]), h["loc"]))
    w("")
    w("## 7. Blind spots\n")
    w("- Dynamic keys the script cannot read: %s." % ("; ".join("%s (key = `%s`)" % (d["loc"], d["key_expr"]) for d in r["dynamic"]) or "none"))
    w("- Key table entries no screen spreads: %s." % ("; ".join(r["unused"]) or "none"))
    w("- Conditional actions are listed whether or not they are on offer; a screen with several modes lists all modes' keys.")
    w("- Help strings are the source's, not the core's. Keys of the confirm panel (y, Esc, Tab; confirm/protected.ts, ConfirmPanel.tsx) are not screen bindings.")
    w("")
    return "\n".join(L)


# The per-binding detail: keymap.json keeps the findings and the counts; every screen's bindings and the rail's dead
# keys go to local/ui-audit/keymap.full.json.
DETAIL = {"screens": lambda s: {"count": len(s), "bindings": sum(len(b) for b in s.values())}, "dead_rail_keys": None}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--src", default=DEFAULT_SRC)
    ap.add_argument("--out", default=DEFAULT_OUT)
    ap.add_argument("--core-repo", default=coreref.DEFAULT_REPO, help="the phoenix_nest_mars repository (read only)")
    ap.add_argument("--core-ref", default=None, help="the commit to read the core spec at (default: the one the committed output records)")
    ap.add_argument("--no-core", action="store_true", help="read no core spec")
    ap.add_argument("--full-out", default=None, help="where keymap.full.json (every binding, untracked) goes")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    ref = a.core_ref or coreref.default_ref(os.path.join(a.out, "keymap.json"), os.path.join(DEFAULT_OUT, "keymap.json"))
    core = coreref.open_core(a.core_repo, ref, a.no_core)
    names = sheetmod.profiles(a.src)
    results = {}
    for p in names:
        r = build(a.src, core, p)
        results[p] = (to_md(r), json.loads(to_json(r)))
    md, data = sheetmod.combine(names, results, insert_after=3)
    tracked, full = sheetmod.split_full(data, DETAIL)
    js = json.dumps(tracked, indent=1, sort_keys=True, ensure_ascii=False) + "\n"

    paths = {os.path.join(a.out, "keymap.md"): md, os.path.join(a.out, "keymap.json"): js}
    if a.check:
        bad = [p for p, t in paths.items() if not os.path.exists(p) or open(p, encoding="utf-8").read() != t]
        for p in bad:
            print("differs: %s" % p)
        return 1 if bad else 0
    os.makedirs(a.out, exist_ok=True)
    for p, t in paths.items():
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            f.write(t)
        print("wrote %s" % os.path.relpath(p, REPO))
    print("wrote %s" % sheetmod.write_full(sheetmod.full_dir(a.full_out, a.out, DEFAULT_OUT), "keymap", full, indent=1, sort_keys=True))
    for wmsg in r["warnings"]:
        print("warning: %s" % wmsg, file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
