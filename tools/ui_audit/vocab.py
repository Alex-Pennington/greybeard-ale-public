#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Audit 1, Vocabulary: every string the MARSCOMAP operator interface shows, classified.

Run (stdlib only, no network, no browser, reads the UI source and writes two files):

    python3 -I tools/ui_audit/vocab.py                 # writes docs/ui-review/vocab.md and vocab.json
    python3 -I tools/ui_audit/vocab.py --out-dir DIR   # writes them elsewhere
    python3 -I tools/ui_audit/vocab.py --check         # exit 1 when the files on disk differ from a fresh run

The output carries no clock and no commit id: the same source gives the same bytes. `source_digest`
in vocab.json is a sha256 over the scanned files, so an old file is told from a new one by that.

WHAT IT READS
  The screen style sheet (apps/gale-web/sheets/<profile>/*.json), once per profile: each call that
  reads it (t, fmt, keysOf) is read as the words it draws, at the call's file:line, so a word in
  the sheet is attributed exactly as the literal it replaced (tools/ui_audit/sheet.py). Code not yet
  converted is read as written. The screen table's labels, help, keys and rail come from the sheet
  where screens.ts does not write them. Then
  apps/gale-web/src/**/*.ts(x), minus tests (*.test.*), the stub core (core/stub*.ts, which is
  fixture data behind ?stub=1 in dev builds), generated files (*.gen.ts), test-id tables,
  DevConfirm.tsx (dev build only) and src/sheet.ts (the sheet's loader: its strings are its errors on a
  broken sheet, which T0 refuses before a station sees one). Plus apps/gale-web/guide/*.page, the guide pages gale-web ships
  (TITLE, HELP, KEY and BEGIN_TEXT lines).

HOW A STRING IS FOUND
  A small lexer for TypeScript with JSX (no parser library): it skips comments, reads string
  literals, template literals (with their ${} parts, which are scanned in turn) and regex literals,
  and parses JSX elements, attributes and child text. Every string literal and template is kept
  with the context it sits in (the object key it is the value of, the call it is an argument of,
  the JSX attribute). JSX child text is joined into one string per run, with each {expression}
  shown as a {placeholder}; inline tags (b, kbd, code, span ...) stay inside their run.
  A literal is kept as operator-visible when
    - it is JSX text, or the value of a visible JSX attribute (title, placeholder, aria-label, ...), or
    - its object key is a visible one (label, help, text, why, note, ...), or it is an argument of
      say(), or
    - it reads as prose: it holds a space and a letter, or it is one capitalised or ALL-CAPS word,
      and it is not a path, a regex, an import, a comparison operand (=== 'x', case 'x'), an
      argument of a lookup call (includes, startsWith, getAttribute ...), or the value of an
      ignored key (type, kind, cmd, id, key, screen, className, data-testid ...).
  Keys and calls are listed in IGNORED_KEYS, VISIBLE_KEYS, IGNORED_CALLS below.

HOW A STRING IS ATTRIBUTED TO A SCREEN
  1. screens/index.tsx maps a screen id to its component and file. A file reached only from one
     screen's entry file through relative imports inside src/screens/ belongs to that screen.
  2. A file under src/screens/ reached from two or more entry files is SHARED; its strings are listed
     once, under SHARED, with the screens that reach it. (Reach is by import, so it can over-state:
     a screen may import a module and use one function of it.)
  3. Files outside src/screens/ belong to a frame surface, by FRAME_SURFACES and, inside
     frame/parts.tsx and radio-state.ts, by the enclosing top-level declaration: TITLE-BAR,
     STATUS-STRIP, KEY-RAIL, ACTION-BAR, HELP-LINE, F-KEY-BAR, BANDS (CORE DOWN, TRAINING, NO DATA),
     CONFIRM-PANEL (the question every protected act asks), CORE-TEXT (messages built from core
     replies in src/core), FRAME (the rest). Frame surfaces show on every screen.
  4. Guide pages are attributed by their SCREENS line.

WHAT IT CANNOT SEE
  - Strings made at run time from data: a template shows its static words and a {placeholder}; what
    fills it is not known here. The core-originated ones are listed by API field in the output
    (section "Strings that come from the core"), found from the field names in the placeholder
    expressions (error, why, reason, note, lines ...). The core's own text itself is not here.
  - The core's guide pages (the ones phoenix_nest_mars ships; gale-web draws them from guide_help
    and guide_get) and anything the core sends as `lines`.
  - Strings in CSS (content:), in the page's index.html title, in images, and in the fonts.
  - Visibility: a string in the source may be shown only in some state (an error, a rare mode).
    Each record carries file:line so the state can be read from the code.
  - The lexer is a lexer, not a type checker: a prose-looking string in a place no operator reads
    (an Error message nobody catches, a debug label) is kept, and a string held in a variable far
    from its use is kept under the declaration. Review the file:line before acting on a record.
  - The raw screen id the title bar draws (`def.id`) is added from the SCREENS table in screens.ts
    as a derived record, since it is data, not a literal at the point of use.

CLASSES (rules live in INTERNAL_RULES and STANDARD_TERMS below; a string takes the first class that
matches in this order: internal, standard, operator)
  internal  - process names, socket and log states, controller and core internals, hash and
              identifier forms, screen codes, API call and field names.
  standard  - terms a published standard defines. Each rule carries the citation (document,
              section, PDF page of the copy in ~/msc-handoff/standards) or "none found". A
              standard term is never proposed for change; where a new operator needs help, the
              finding says to define it on screen.
  operator  - everything else: plain words the operator is meant to read.
A string that matches both an internal and a standard rule is class internal and lists both.
"""
import argparse
import bisect
import hashlib
import html
import json
import os
import re
import sys

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import sheet as sheetmod  # noqa: E402  (the screen style sheet, put back where the code reads it)

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
SRC = os.path.join(REPO, "apps", "gale-web", "src")
GUIDE = os.path.join(REPO, "apps", "gale-web", "guide")
DEFAULT_OUT = os.path.join(REPO, "docs", "ui-review")

# --------------------------------------------------------------------------------------------
# What is and is not a visible string.
# --------------------------------------------------------------------------------------------

VISIBLE_KEYS = {
    "label", "help", "text", "title", "placeholder", "head", "heading", "why", "note", "hint", "show",
    "unavailable", "description", "desc", "summary", "legend", "caption", "message", "msg", "error",
    "warn", "reason", "prompt", "question", "body", "lead", "subtitle", "word", "words", "detail",
    "empty", "tip", "yes", "no", "cancel", "blurb", "next", "refusal", "line", "lines",
}
IGNORED_KEYS = {
    "type", "kind", "cmd", "dir", "id", "key", "testid", "classname", "class", "role", "screen", "layer",
    "theme", "step", "state", "mode", "view", "list", "field", "name", "dataset", "href", "src", "style",
    "method", "path", "from", "to", "rid", "token", "format", "status", "source", "scope", "op", "action",
    "on", "target", "value", "sort", "order", "tab", "topic", "page", "area", "stream", "color", "font",
}
IGNORED_CALLS_RE = re.compile(
    r"(^|\.)(includes|startsWith|endsWith|indexOf|lastIndexOf|test|match|matchAll|replace|replaceAll|split|"
    r"getAttribute|setAttribute|hasAttribute|removeAttribute|querySelector|querySelectorAll|closest|has|get|set|"
    r"delete|require|import|fetch|matchMedia|addEventListener|removeEventListener|getItem|setItem|removeItem|"
    r"padStart|padEnd|localeCompare|useRemembered|useState|useRef|useMemo|useCallback|createContext|"
    r"RegExp|expect|describe|it|log|warn|info|debug|setProperty|getPropertyValue|dispatchEvent|Event|"
    r"KeyboardEvent|MouseEvent|CustomEvent|Intl\.\w+|toLocaleString|toLocaleDateString|toLocaleTimeString|"
    r"mkdir|readFile|writeFile|join|resolve|\w*Storage\.\w+|sessionStorage|localStorage|"
    r"api\.\w+|call|request|send|makeApi|ask|unknownCmd|expectKeys|pin|use\w*)$"
)
VISIBLE_CALLS = {"say"}
VISIBLE_ATTRS = {
    "title", "placeholder", "aria-label", "aria-description", "aria-roledescription", "alt", "label", "help",
    "text", "heading", "summary", "hint", "legend", "caption", "message", "unavailable", "why", "note", "empty",
}
IGNORED_ATTRS = {
    "classname", "key", "type", "role", "id", "htmlfor", "name", "href", "src", "style", "ref", "tabindex",
    "autocomplete", "inputmode", "spellcheck", "autofocus", "value", "size", "rows", "cols", "maxlength",
    "min", "max", "step", "disabled", "checked", "readonly", "wrap", "target", "rel", "lang", "dir", "width",
    "height", "viewbox", "d", "fill", "stroke", "xmlns", "screen", "testid", "cls", "variant", "kind", "tone",
}
INLINE_TAGS = {"b", "i", "em", "strong", "kbd", "code", "span", "a", "small", "u", "mark", "abbr", "sub", "sup", "q"}
JSX_PREV_OK = {"(", ",", "=", "=>", "?", ":", ":key", "&&", "||", "??", "{", "[", "}", ";", "!", "return"}
KEYWORD_PREV = {"return", "default", "case", "yield", "await", "typeof", "of", "in", "else", "do", "void", "throw"}
REGEX_PREV_OK = {"(", ",", "=", ":", ":key", "[", "!", "&", "&&", "|", "||", "?", "??", "{", "}", ";", "=>", "return", "typeof",
                 "===", "!==", "==", "!=", "+", "-", "*", "%", "<", ">", "<=", ">=", "~", "^"}

EXCLUDED_FILE_RE = re.compile(
    r"(\.test\.tsx?$|(^|/)core/calls(\.guard)?\.ts$|\.gen\.ts$|(^|/)stub[^/]*\.ts$|(^|/)testid(\.gen)?\.ts$|(^|/)test-setup\.ts$|(^|/)DevConfirm\.tsx$|\.d\.ts$|^sheet\.ts$)"
)

TOKEN_RE = re.compile(r"=>|===|!==|==|!=|<=|>=|&&|\|\||\?\?|\.\.\.|\?\.|[-+*%&|^~!=<>.,;\[\]@#]")
IDENT_RE = re.compile(r"[A-Za-z_$][\w$]*")
NUM_RE = re.compile(r"\d[\w.]*")
TAG_RE = re.compile(r"[A-Za-z_$][\w$.:-]*")
ATTR_RE = re.compile(r"[A-Za-z_$][\w$:-]*")


PH_OPEN, PH_CLOSE = "\x01", "\x02"
PH_RE = re.compile("\x01[^\x02]*\x02")


def placeholder(expr):
    """A {placeholder} for an expression inside a string; a bare string literal stands for itself."""
    expr = re.sub(r"\s+", " ", expr).strip()
    m = re.fullmatch(r"(['\"])(.*)\1", expr)
    if m and "\\" not in m.group(2):
        return m.group(2)
    if "<" in expr and ">" in expr:
        expr = "..."
    if len(expr) > 40:
        expr = expr[:37] + "..."
    return PH_OPEN + expr.replace(PH_CLOSE, "") + PH_CLOSE


def shown(text):
    """The text as written to the report: placeholders as {expr}."""
    return text.replace(PH_OPEN, "{").replace(PH_CLOSE, "}")


class Rec:
    __slots__ = ("file", "line", "kind", "text", "key", "call", "attr", "cmp", "imp", "symbol", "fields")

    def __init__(self, file, line, kind, text, key="", call="", attr="", cmp=False, imp=False):
        self.file, self.line, self.kind, self.text = file, line, kind, text
        self.key, self.call, self.attr, self.cmp, self.imp = key, call, attr, cmp, imp
        self.symbol = ""
        self.fields = []


class Lexer:
    """Lexer for TS/TSX that records strings with the context they sit in."""

    def __init__(self, text, rel, tsx):
        self.t = text
        self.n = len(text)
        self.rel = rel
        self.tsx = tsx
        self.recs = []
        self.nl = [m.start() for m in re.finditer("\n", text)]

    def line(self, i):
        return bisect.bisect_left(self.nl, i) + 1

    def add(self, i, kind, text, **ctx):
        self.recs.append(Rec(self.rel, self.line(i), kind, text, **ctx))

    # -- strings ---------------------------------------------------------------------------
    def read_string(self, i):
        q = self.t[i]
        j = i + 1
        out = []
        while j < self.n and self.t[j] != q:
            if self.t[j] == "\\" and j + 1 < self.n:
                nxt = self.t[j + 1]
                out.append({"n": "\n", "t": "\t", "r": "\r"}.get(nxt, nxt))
                j += 2
                continue
            if self.t[j] == "\n":
                break
            out.append(self.t[j])
            j += 1
        return "".join(out), j + 1

    def template(self, i, ctx):
        """Read a template literal at i; scan its ${} parts. Returns the index after it."""
        j = i + 1
        parts = []
        while j < self.n and self.t[j] != "`":
            c = self.t[j]
            if c == "\\" and j + 1 < self.n:
                nxt = self.t[j + 1]
                parts.append({"n": "\n", "t": "\t"}.get(nxt, nxt))
                j += 2
            elif c == "$" and self.t.startswith("${", j):
                start = j + 2
                end = self.code(start, close="}", ctx=ctx)
                parts.append(placeholder(self.t[start:end - 1]))
                j = end
            else:
                parts.append(c)
                j += 1
        text = "".join(parts)
        self.add(i, "template", text, key=ctx.get("key", ""), call=ctx.get("call", ""), attr=ctx.get("attr", ""),
                 cmp=ctx.get("cmp", False), imp=ctx.get("imp", False))
        return j + 1

    # -- JS code ---------------------------------------------------------------------------
    def code(self, i, close=None, ctx=None):
        """Scan code from i. With close == '}' stop after the unmatched '}' and return that index."""
        t, n = self.t, self.n
        base = dict(ctx or {})
        depth = 0
        prev = ("start", "")
        prev2 = ("start", "")
        chain = ""
        calls = []
        ternary = 0

        def push(tok):
            nonlocal prev, prev2
            prev2, prev = prev, tok

        while i < n:
            c = t[i]
            if c in " \t\r\n":
                i += 1
                continue
            if t.startswith("//", i):
                j = t.find("\n", i)
                i = n if j < 0 else j
                continue
            if t.startswith("/*", i):
                j = t.find("*/", i + 2)
                i = n if j < 0 else j + 2
                continue
            if c in "'\"":
                s, j = self.read_string(i)
                cx = self.ctx_for(base, prev, prev2, calls)
                self.add(i, "literal", s, **cx)
                push(("str", s))
                i = j
                continue
            if c == "`":
                cx = self.ctx_for(base, prev, prev2, calls)
                i = self.template(i, cx)
                push(("str", "`"))
                continue
            if c == "{":
                depth += 1
                push(("p", "{"))
                i += 1
                continue
            if c == "}":
                if close == "}" and depth == 0:
                    return i + 1
                depth -= 1
                push(("p", "}"))
                i += 1
                continue
            if c == "(":
                calls.append(chain if prev[0] == "id" else "")
                push(("p", "("))
                i += 1
                continue
            if c == ")":
                if calls:
                    calls.pop()
                push(("p", ")"))
                i += 1
                continue
            if c == "<" and self.tsx and self.jsx_ok(prev) and i + 1 < n and (t[i + 1].isalpha() or t[i + 1] in ">_$"):
                i = self.jsx_element(i)
                push(("jsx", ""))
                continue
            if c == "/" and not t.startswith("//", i) and not t.startswith("/*", i) and self.regex_ok(prev):
                i = self.skip_regex(i)
                push(("re", ""))
                continue
            m = IDENT_RE.match(t, i)
            if m:
                w = m.group(0)
                chain = (chain + "." + w) if (prev == ("p", ".") and chain) else w
                push(("id", w))
                i = m.end()
                continue
            m = NUM_RE.match(t, i) if c.isdigit() else None
            if m:
                push(("num", m.group(0)))
                i = m.end()
                continue
            m = TOKEN_RE.match(t, i)
            if m:
                tok = m.group(0)
                if tok == "?":
                    ternary += 1
                    push(("p", "?"))
                else:
                    push(("p", tok))
                i = m.end()
                continue
            if c == ":":
                if ternary > 0:
                    ternary -= 1
                    push(("p", ":"))
                else:
                    push(("p", ":key"))
                i += 1
                continue
            push(("p", c))
            i += 1
        return i

    @staticmethod
    def ctx_for(base, prev, prev2, calls):
        cx = {"key": base.get("key", ""), "attr": base.get("attr", ""), "call": calls[-1] if calls else "",
              "cmp": False, "imp": False}
        if prev == ("p", ":key") and prev2[0] in ("id", "str"):
            cx["key"] = prev2[1]
        elif prev == ("p", "=") and prev2[0] == "id":
            cx["key"] = prev2[1]
        if prev[0] == "p" and prev[1] in ("===", "!==", "==", "!=") or prev == ("id", "case"):
            cx["cmp"] = True
        if prev == ("id", "from") or prev == ("id", "import") or (calls and calls[-1] in ("import", "require")):
            cx["imp"] = True
        return cx

    def jsx_ok(self, prev):
        if prev[0] == "start":
            return True
        if prev[0] == "p":
            return prev[1] in JSX_PREV_OK
        if prev[0] == "id":
            return prev[1] in KEYWORD_PREV
        return False

    @staticmethod
    def regex_ok(prev):
        if prev[0] == "start":
            return True
        if prev[0] == "p":
            return prev[1] in REGEX_PREV_OK
        if prev[0] == "id":
            return prev[1] in KEYWORD_PREV
        return False

    def skip_regex(self, i):
        j = i + 1
        in_class = False
        while j < self.n:
            c = self.t[j]
            if c == "\\":
                j += 2
                continue
            if c == "[":
                in_class = True
            elif c == "]":
                in_class = False
            elif c == "/" and not in_class:
                j += 1
                while j < self.n and self.t[j].isalpha():
                    j += 1
                return j
            elif c == "\n":
                return j
            j += 1
        return j

    # -- JSX -------------------------------------------------------------------------------
    def jsx_element(self, i, run=None):
        """Parse an element at '<'. Returns the index after it."""
        t, n = self.t, self.n
        i += 1
        if t.startswith(">", i):  # fragment
            name = ""
            i += 1
        else:
            m = TAG_RE.match(t, i)
            name = m.group(0) if m else ""
            i = m.end() if m else i
            # attributes
            while i < n:
                while i < n and t[i] in " \t\r\n":
                    i += 1
                if t.startswith("/>", i):
                    return i + 2
                if t.startswith(">", i):
                    i += 1
                    break
                if t.startswith("//", i):
                    j = t.find("\n", i)
                    i = n if j < 0 else j
                    continue
                if t.startswith("/*", i):
                    j = t.find("*/", i + 2)
                    i = n if j < 0 else j + 2
                    continue
                if t[i] == "{":
                    i = self.code(i + 1, close="}")
                    continue
                m = ATTR_RE.match(t, i)
                if not m:
                    i += 1
                    continue
                attr = m.group(0)
                i = m.end()
                while i < n and t[i] in " \t\r\n":
                    i += 1
                if i < n and t[i] == "=":
                    i += 1
                    while i < n and t[i] in " \t\r\n":
                        i += 1
                    if i < n and t[i] in "'\"":
                        q = t[i]
                        j = t.find(q, i + 1)
                        j = n if j < 0 else j
                        self.add(i, "jsx-attr", html.unescape(re.sub(r"\s+", " ", t[i + 1:j])).strip(), attr=attr)
                        i = j + 1
                    elif i < n and t[i] == "{":
                        i = self.code(i + 1, close="}", ctx={"attr": attr})
                    elif i < n and t[i] == "<":
                        i = self.jsx_element(i)
        # children
        inline = name in INLINE_TAGS and run is not None
        parts = run if inline else []
        first = [None]

        def flush():
            if inline:
                return
            txt = html.unescape(re.sub(r"\s+", " ", "".join(parts))).strip()
            parts.clear()
            bare = PH_RE.sub("", txt)
            if re.search(r"[A-Za-z]", bare):
                self.add(first[0] if first[0] is not None else i, "jsx-text", txt)
            first[0] = None

        while i < n:
            c = t[i]
            if c == "{":
                if first[0] is None:
                    first[0] = i
                j = i + 1
                k = j
                while k < n and t[k] in " \t\r\n":
                    k += 1
                if t.startswith("/*", k):  # {/* comment */}
                    e = t.find("*/", k)
                    i = t.find("}", e) + 1
                    continue
                end = self.code(j, close="}", ctx={"child": True})
                parts.append(placeholder(t[j:end - 1]))
                i = end
            elif c == "<":
                if t.startswith("</", i):
                    j = t.find(">", i)
                    flush()
                    return (n if j < 0 else j + 1)
                nm = TAG_RE.match(t, i + 1)
                tag = nm.group(0) if nm else ""
                if tag in INLINE_TAGS:
                    i = self.jsx_element(i, run=parts)
                else:
                    flush()
                    i = self.jsx_element(i)
            else:
                j = i
                while j < n and t[j] not in "{<":
                    j += 1
                seg = t[i:j]
                if first[0] is None and seg.strip():
                    first[0] = i + (len(seg) - len(seg.lstrip()))
                parts.append(seg)
                i = j
        flush()
        return i


# --------------------------------------------------------------------------------------------
# Visible or not.
# --------------------------------------------------------------------------------------------

PATHY_RE = re.compile(r"^(\.{0,2}/|https?:|wss?:|data:|[A-Za-z]:\\)|://|\.(css|tsx?|json|woff2?|png|svg)\b")
IDENT_ONLY_RE = re.compile(r"^[a-z0-9_$.:/#@-]+$")
SNAKE_RE = re.compile(r"^[A-Za-z0-9]+([_.:/-][A-Za-z0-9]+)+$")
CAPWORD_RE = re.compile(r"^[A-Z][a-z]{2,}$")
ALLCAPS_RE = re.compile(r"^[A-Z]{3,}$")


def visible_reason(r):
    """Why this record counts as something an operator may see, or '' when it does not."""
    txt = r.text
    bare = PH_RE.sub("", txt)
    if not re.search(r"[A-Za-z]", bare):
        return ""
    if r.kind in ("jsx-text", "guide"):
        return r.kind
    if r.imp or r.cmp:
        return ""
    if r.kind == "jsx-attr":
        a = r.attr.lower()
        if a in VISIBLE_ATTRS:
            return "attr:" + r.attr
        if a in IGNORED_ATTRS or a.startswith("data-") or a.startswith("on") or a.startswith("aria-") and a not in VISIBLE_ATTRS:
            return ""
        return "attr-prose:" + r.attr if looks_prose(txt) else ""
    # literal or template
    if r.attr:
        a = r.attr.lower()
        if a in VISIBLE_ATTRS:
            return "attr:" + r.attr
        if a in IGNORED_ATTRS or a.startswith("data-") or a.startswith("on"):
            return ""
    if r.call and IGNORED_CALLS_RE.search(r.call):
        return ""
    if r.call in VISIBLE_CALLS or r.call.endswith(".say"):
        return "call:say"
    k = r.key.lower()
    if k in IGNORED_KEYS:
        return ""
    if k in VISIBLE_KEYS:
        return "key:" + r.key
    return "prose" if looks_prose(txt) else ""


def looks_prose(s):
    s = PH_RE.sub("", s).strip()
    if not re.search(r"[A-Za-z]", s):
        return False
    if PATHY_RE.search(s):
        return False
    if s.startswith("^") or s.endswith("$") or "\\d" in s or "\\s" in s or "(?:" in s:
        return False
    if " " in s:
        if re.fullmatch(r"[A-Za-z0-9_.\- ]+", s) and not re.search(r"[A-Z][a-z]|[a-z]{3,}", s):
            return False
        return len(s) >= 3
    if CAPWORD_RE.match(s) or ALLCAPS_RE.match(s):
        return True
    return False


# --------------------------------------------------------------------------------------------
# Classifier data. Rules live here, not in notes.
# --------------------------------------------------------------------------------------------
# Each internal rule: id, category, regex, purpose (what the thing is there for), proposal (what to
# do for a new operator without losing the purpose), standard_basis (a citation, or "none found").

def R(rid, cat, rx, purpose, proposal, basis="none found", flags=re.I):
    return {"id": rid, "category": cat, "re": re.compile(rx, flags), "purpose": purpose, "proposal": proposal, "standard_basis": basis}


INTERNAL_RULES = [
    R("proc-gale-key", "process name", r"\bgale-key\b",
      "Names the one service that keys the transmitter; its state decides whether anything can go on the air.",
      "Show the state in operator words (for example 'Keying: ready / not answering / busy') and keep the service name in the help line and the guide."),
    R("proc-other", "process name", r"\b(gale-(rx|tx|term|web|voice|ctl|msg)|ale-(scan|engine|ctl)|sdrplay(\.service)?|appliance-core|systemd|chromium|marscom|munin|gangleri)\b",
      "Names the program or host that did a thing; it is how a technician finds the log.",
      "Keep on Station setup and HEALTH screens; drop from Operate text."),
    R("core-word", "core internal", r"\b(the )?(message )?core\b",
      "The word for the station program that holds messages and talks to the radio; used so a fault can be told apart from the screen's own.",
      "Say 'station program' (or 'the station') in Operate text; keep 'core' in Station setup and the guide."),
    R("controller", "controller internal", r"\bcontroller\b|\bstation controller\b",
      "Names the program that owns the keying limit and the radio; it explains why a send is held.",
      "Explain the limit ('keys left this hour') and keep 'controller' on engineering screens."),
    R("scanner-link", "socket and log state", r"\b(scanner (log|socket|link)|log:? running|link (up|down)|NOT ANSWERING|not answering|decoder link|front end|stream_unix|socket)\b",
      "Says whether the scan program is running and answering; it separates 'nothing heard' from 'nothing listening'.",
      "Replace with one operator sentence per state (see the state-word definitions); keep the raw words on HEALTH."),
    R("engine", "controller internal", r"\bengine\b|\bdecoder\b|\bmodem build\b",
      "The decoder behind the scanner; its state tells whether heard calls are being decoded.",
      "Keep on HEALTH; the title-bar state words already summarise it."),
    R("scan-window", "scanner internal", r"\bwindows? ?\d|\bwindows?\b|\bvisit\b|\bplan (window|switch)",
      "The scanner's unit of dwell: the group of channels it holds on; the Hold state and the h key are in terms of it.",
      "Say 'channel group' with its channels named; keep window numbers on RADIO."),
    R("scanner-telemetry", "scanner internal", r"\boverloads?\b|\brestarts?\b|\blost-sample\b|\bsats\b|\bidle_cpu\b|\bHigh CPU\b",
      "Scanner health counters shown on the status strip so a degrading front end is noticed.",
      "Leave on the strip only as one 'health' word that opens DETAILS; spell the counters out on DETAILS."),
    R("grant", "controller internal", r"\bstanding grants?\b|\bgrants?\b|\by held\b|\by dialog\b|\bprepare\b|\btoken\b",
      "gale-key's permission model: a protected act needs the operator's y, and the standing modes need a grant.",
      "Say what the act does and that it needs y; keep 'grant' in the guide."),
    R("store", "core internal", r"\bstore (drive|root)\b|\bstore not (mounted|writable)\b|\bno data store\b|\bmounted\b",
      "The station's data drive; the radio files live there and records are protected there.",
      "Say 'the data drive' and what stops working; keep 'mounted' in the NO DATA screen detail."),
    R("hash-id", "hash or identifier", r"\bsha-?256\b|\bhash\b|\b[0-9a-f]{12,}\b|\bprepare_id\b|\bout_id\b|\bmsg_id\b",
      "Identifies one message or burst exactly, for checking a copy.",
      "Show a short serial for the operator; keep the full id behind Enter on the record."),
    R("api-name", "API call or field name", r"\b[a-z]+(?:_[a-z0-9]+)+\b",
      "A core call or reply field named in text so a support person can match it to the API.",
      "Never in Operate text; keep in the guide's technical lines."),
    R("screen-code", "screen code", r"\b(?:MSG|BBS|FORM|TYPE|RX|NO|DEV)-[A-Z][A-Z-]*\b",
      "The screen id carried from gale-term's screen spec; the guide and the key help refer to a screen by it.",
      "Show the plain screen name in the title bar and keep the code second, as the rail already does ('Waiting to send (OUTBOX)')."),
    R("written", "core internal", r"\bwritten\b|\bwaiting for the key\b",
      "A burst the core has prepared and gale-key has not keyed yet; it is why 'waiting' counts two things.",
      "Say 'ready, waiting for your y' (what it is), keep 'written' in the outbox help."),
    R("unacked", "core internal", r"\bunacked\b|\bunacked_not_receipted\b",
      "The core's state for sent traffic with no frame acknowledgement.",
      "Show 'No frame ACK' (STANAG 5066 term) not 'unacked'."),
    R("core-state-word", "core internal",
      r"\((QUEUED|SENDING|SENT|DELIVERED|ACKED|FAILED|HELD|CANCELLED|EXPIRED|UNACKED|WRITTEN)\)",
      "The core's own state word, drawn in brackets after the plain word so a support person can match the row to the core's record.",
      "Keep the plain word first; move the bracket word to the help line or the record view. 'Failed (FAILED)' says the same thing twice."),
    R("screen-spec-code", "screen code", r"\((PROC|DISC|DELIV)\)",
      "The three-to-five letter state codes of gale-term's message screens (gale-term-mm-bbs-screens.md: state NEW / READ / QSL / PROC / DISC / DELIV).",
      "Keep the plain word ('Done', 'Discarded'); the code can sit in the help line."),
    R("hardware", "hardware name", r"\bRSP2\b|\bRTL-SDR\b|\bsdr\b", "Names the receiver fitted; a hardware fault message says which device to plug in.",
      "Operator term when it is the device the operator owns; no change."),
]
# the hardware rule is informational only: it lists the term but does not make a string internal.
INFORMATIONAL_RULE_IDS = {"hardware"}

# Standard terms. Citations are to the copies in ~/msc-handoff/standards (PDF page = page index in the file).
S = {
    "acp131": "ACP 131(F) Operating Signals",
    "acp127": "ACP 127(G) Tape Relay Procedures",
    "acp167": "ACP 167(I) Glossary of CE Terms",
    "141b": "MIL-STD-188-141B",
    "5066a": "STANAG 5066 v1.2 Annex A (SIS)",
    "5066c": "STANAG 5066 v1.2 Annex C (Data Link)",
    "nisp": "NISP Baseline 16 Catalogue (5 SEP 2024)",
    "acp126": "ACP 126(C)",
    "acp121": "ACP 121(I)",
    "am6j": "FOUO, locator only: AM 6 Net Plan Annex J, Message Procedures (MAR2016)",
    "am6i": "AM 6 Net Plan Annex I, Text Message Formats and Reports (SEP 2019)",
    "am6np": "AM 6 Net Plan (final, 4 Jan 2021)",
    "mm": "Message Machine Operator Instruction Manual (GRSS, 2020), predecessor context only",
}


def ST(sid, term, rx, cite, note="", predecessor="", flags=0):
    return {"id": sid, "term": term, "re": re.compile(rx, flags), "standard_basis": cite, "note": note, "predecessor": predecessor}


STANDARD_TERMS = [
    ST("qsl", "QSL", r"\bQSL\b", f"not found in AM 6 Annex I or the Net Plan; {S['acp131']}, operating signals table, PDF p.35: 'QSL: Can you acknowledge receipt? / I am acknowledging receipt'",
       "The receipt a station sends back. Defined as an operating signal; MARSCOMAP uses it as the name of the receipt.", f"{S['mm']}: QSL response, PDF p.9"),
    ST("dtg", "DTG", r"\bDTG\b|\bdate-time group\b", f"{S['acp127']}, para 113, PDF p.14 ('six digits followed by a zone suffix and the month expressed by the first three letters'); {S['acp127']}, Annex B, format line 5 'Precedence; Date-Time Group'; {S['acp167']}, 'Date-time Group (DTG)', PDF p.89; {S['am6j']}, J.1.3 The ACP Schematic, PDF p.6",
       "Six digits, a zone letter and a month. dtgText() in screens/msg/rows.ts draws DDHHMMZ with no month when the core gives no dtg (rows.ts, 'dtgText'): that differs from the standard form.", ""),
    ST("prec", "precedence (PREC, ROUTINE, PRIORITY, IMMEDIATE, FLASH)", r"\bPREC\b|\bprecedence\b|\b(ROUTINE|PRIORITY|IMMEDIATE|FLASH)\b",
       f"{S['acp127']}, Section VII para 150, PDF p.27 (para 150b: FLASH Z, IMMEDIATE O, PRIORITY P, ROUTINE R); {S['acp127']}, Annex B, format line 5 'Precedence; Date-Time Group'; {S['am6i']}, COMTRAFICSUM sets, PDF p.9 (precedence as RR, PP, OO); {S['acp167']}, 'Precedence Designations', PDF p.160; {S['am6j']}, J.1.1 and J.1.3, PDF p.2 and p.6",
       "'Urgency' is not a standard word; the standard word is 'precedence', and the interface shows both ('Urgency (PREC)', 'Priority (P)')."),
    ST("emcon", "EMCON", r"\bEMCON\b", f"{S['acp167']}, 'Emission Control (EMCON)', PDF p.102; not found in AM 6 Annexes B (and Sup 3), C, G, I, the Net Plan (SEP 2019 and 4 Jan 2021), the TTP 60 m or the Region 4 appendix (Annexes D and E not read)",
       "ACP 167 defines EMCON as selective control of emissions and 'Radio Silence' (PDF p.170) as all or certain radio equipment kept inoperative; the status strip says both, 'radio silence ON (EMCON)'."),
    ST("radio-silence", "radio silence", r"\bradio silence\b", f"{S['acp167']}, 'Radio Silence', PDF p.170; not found in the AM 6 documents listed under EMCON"),
    ST("ri", "routing indicator (RI)", r"\bRI\b|\brouting indicators?\b", f"{S['acp127']}, para 123, PDF p.15; {S['acp127']}, para 204a (routing indicators 'selected from the ACP 117 series'); {S['am6j']}, J.1.1, PDF p.2"),
    ST("serial", "serial (station serial number)", r"\bserial\b", f"{S['acp127']}, para 129 Station Serial Number, PDF p.16; {S['acp127']}, Annex B, format line 3 ('Routing indicator of station preparing message ... Station serial number'); {S['acp126']}, format line 3 ('Prosign DE; designation of station calling; transmission identification (station serial number)'); {S['am6j']}, J.1.3 The ACP Schematic, PDF p.6"),
    ST("svc", "service message (SVC)", r"\bSVC\b|\bservice message\b", f"{S['acp127']}, para 125 Service Message, PDF p.16; {S['acp127']}, paras 404-407 (service messages); {S['am6j']}, J.1.4.4 Service Messages, PDF p.5"),
    ST("ale", "ALE and its states (available, linking, linked, scanning)", r"\bALE\b|\blinked\b|\blinking\b|\bno link\b|\bscanning\b",
       f"{S['141b']} Appendix A, A.3.1 Terms (Available, Linking, Linked states; a scanning controller scans in the available state and stops when linking), PDF p.55",
       "'Linked' is a defined state; the interface shows 'no link' for 'not in the linked state'."),
    ST("lqa", "LQA", r"\bLQA\b|\blink quality\b", f"{S['141b']}, requirement for limited link quality analysis (LQA), PDF p.15"),
    ST("sounding", "sounding", r"\bsounding\b", f"{S['141b']}, automatic sounding requirement, PDF p.15"),
    ST("amd", "AMD (automatic message display)", r"\bAMD\b", f"{S['141b']}, A.5.7.2 AMD, listed PDF p.39"),
    ST("sis", "SIS (subnetwork interface sublayer)", r"\bSIS\b", f"{S['5066a']}, PDF p.1 onwards",
       "'SIS' in screen text names the interface to the data link, not an operator action."),
    ST("frame-ack", "frame ACK (data link acknowledgement)", r"\b(frame )?ACK(ed|nowledg\w*)?\b|\backed\b|\bno frame ACK\b",
       f"{S['5066c']}, PDF p.6 (Idle RQ: the local node waits for an acknowledgement of each I-frame); {S['5066a']}, 'Data Delivery Confirmation', PDF p.32 (None, Node-to-Node, Client-to-Client)",
       "'frame ACK' is the data link's acknowledgement; 'receipted'/QSL is the far station's end-to-end receipt. The two are different and the strip counts both. Inference: Node-to-Node confirmation matches 'frame ACK', Client-to-Client matches the QSL receipt; neither document maps them to these words."),
    ST("utc", "UTC / Zulu", r"\bUTC\b|\bZulu\b|\b\d{2}:\d{2}(:\d{2})?Z\b", f"{S['acp167']}, DTG definition (zone time suffix), PDF p.89; {S['nisp']}, UTC entry STD-00645, PDF p.252"),
    ST("net", "net / net control (NCS, Directed Net, Free Net)", r"\bnets?\b|\bnet control\b|\bNCS\b|\bdirected net\b|\bfree net\b",
       f"{S['am6np']}, access control section, PDF p.5 (Free Net, Net Control Station, Directed Net, listen-before-transmit); {S['acp131']}, contents 'Circuit discipline and net control', PDF p.5",
       "No AM 6 or ACP document read defines a 'net open / net due / next net' display."),
    ST("comtraf", "COMTRAFSTAT / COMTRAFSUM", r"\bCOMTRAF(STAT|SUM|ICSUM)\b",
       f"{S['am6i']}, COMMUNICATIONS TRAFFIC SUMMARY (COMTRAFICSUM), PDF p.9 (contents p.1); ACP 121, 127, 131, 167: no COMTRAFSTAT",
       "AM 6 spells the message type COMTRAFICSUM; the interface says COMTRAFSUM. COMTRAFSTAT is not found in AM 6 Annex I or in the ACP texts. Both spellings come from the core's screen spec and the predecessor.",
       f"{S['mm']}: 'Generate COMTRAFSTAT', PDF p.34"),
    ST("aknldg", "acknowledge message (AKNLDG, ZEV)", r"\bAKNLDG\b|\bZEV\b|\backnowledge\b",
       f"{S['acp131']}, ZEV 'Request you acknowledge message.'; {S['am6i']}, ACKNOWLEDGE MESSAGE (AKNLDG), PDF p.5 ('acknowledge receipt of a message'); {S['am6j']}, J.2 Common operating signals used in the handling of messages, PDF p.9",
       "In AM 6 an acknowledgement of a message is the AKNLDG message type; the interface's 'QSL receipt' is the ACP 131 operating signal. AM 6 Annex I does not use QSL."),
    ST("exercise", "exercise / training message (ZEU)", r"\bexercise\b|\bZEU\b",
       f"{S['acp131']}, ZEU 'Exercise (drill) message.'; {S['acp121']}, para 342a ('Exercise messages are identified by the word \"EXERCISE\" followed by the exercise identification'); {S['am6j']}, J.2 Common operating signals used in the handling of messages, PDF p.9; J.1.1.4 Exercise Messages and Notional Information, PDF p.2",
       "The interface says TRAINING and 'practice'; the standards say exercise."),
    ST("monthly-report", "monthly report", r"\bmonthly report\b|\bMONTHLY\b",
       f"{S['am6i']}, INDIVIDUAL MEMBER MONTHLY REPORT, PDF p.17",
       "AM 6 names it the individual member monthly report; the screen is 'Monthly station report'."),
    ST("machine-mode", "machine mode (BBS)", r"\bmachine mode\b|\bBBS\b", "none found", "", f"{S['mm']}: Machine Mode, contents PDF p.4"),
    ST("station-log", "station log", r"\bstation log\b", "none found", "", f"{S['mm']}: Station log, PDF p.34"),
    ST("pending", "pending (action queue)", r"\bpending\b", "none found", "", f"{S['mm']}: 'pending action queue', PDF p.6"),
    ST("wwv", "WWV (time station)", r"\bWWV\b", "none found", "A NIST time station, not in the ACP set or the NISP."),
    ST("gps", "GPS", r"\bGPS\b", "none found", f"{S['nisp']} has GPS-time and UTC entries (STD-00645, PDF p.252); no operator-display rule."),
    ST("marsservices", "MARS / SHARES / CFARS", r"\b(MARS|SHARES|CFARS)\b", "none found"),
]

SCREEN_CODE_PAREN_RE = re.compile(r"\(([A-Z][A-Z0-9 /-]+)\)")

# --------------------------------------------------------------------------------------------
# The title-bar state words. Anchors are searched in the source so the line numbers follow it.
# --------------------------------------------------------------------------------------------
# src/frame/radio-state.ts sets the word; Help.tsx STATE_LEGEND is what the interface says now.

STATE_DEFS = {
    "Incoming": {
        "set_anchor": ("apps/gale-web/src/frame/radio-state.ts", "return { word: 'Incoming'"),
        "core": "phoenix_nest_mars appliance-core docs/api.md, 'scanner_status': view `incoming` = a call to our own address in its service heard in the last 60 s, with incoming {caller, channel, service, end}.",
        "means": "Another station has just called this station's address on the air.",
        "do": "Nothing is needed to keep the station running. To see who called and on which channel, open CALLS (Station setup, k): the call is at the top as INCOMING. Answer and Decline are not available: the station answers by itself while ALE answers is on (SETTINGS, a). An ALE call is placed and ended in the Station book (l, r).",
        "standard_basis": "none found for the word. 141B A.3.1 defines the 'linking state' entered when an ALE call frame is received (PDF p.55), which is the nearest defined behaviour.",
        "available": "Answer / Decline: not available (no core command); Call: BOOK l",
    },
    "Hold": {
        "set_anchor": ("apps/gale-web/src/frame/radio-state.ts", "return { word: 'Hold'"),
        "core": "api.md 'scanner_status': view `hold` or `recording`; scanner.hold {window, left_s, record_channel?}. Ends by itself when left_s runs out (scanner_hold seconds, at most 900 in RADIO) or on scanner_release.",
        "means": "The scanner has stopped stepping through channels and is staying on one channel group on purpose, or recording one channel. It is listening, not transmitting.",
        "do": "Normally nothing: the hold ends by itself; the seconds left show when the pointer rests on the word (the reason text, radio-state.ts, 'left'). To end it now, open RADIO (Station setup, d) and press r (Release). Inference: calls on other channels are not heard while it lasts.",
        "standard_basis": "none found for 'Hold'. 141B A.3.1 says a scanning controller stops scanning only in the linking and linked states (PDF p.55); a hold set by the operator is not defined there.",
        "available": "yes (RADIO d, r).",
    },
    "Scanning": {
        "set_anchor": ("apps/gale-web/src/frame/radio-state.ts", "return { word: 'Scanning'"),
        "core": "api.md 'scanner_status' view `scanning`/`wwv`, or health.scanner_log.state `running`, or health.engine.connected (scannerUp in radio-state.ts).",
        "means": "The receiver is stepping through the channel plan and listening for calls. This is the normal working state.",
        "do": "Nothing. A call to this station changes the word to INCOMING.",
        "standard_basis": "MIL-STD-188-141B A.3.1, Available State: a controller programmed for multichannel scanning scans while in the available state (PDF p.55).",
        "available": "yes.",
    },
    "No radio": {
        "set_anchor": ("apps/gale-web/src/frame/radio-state.ts", "return { word: 'No radio'"),
        "core": "health.radio.radio == 'no radio' with `why`, from radio.json (station_view.cpp, 'Radio (the launcher's radio.json)'); the image launcher image/mkosi.extra/opt/greybeard-ale/libexec/ale-scan-launch writes it when ale-scan finds no RSP2 or the SDRplay API is absent. A scanner seen up wins over it.",
        "means": "The station program is running but no receiver is attached, so no call can be heard and nothing arrives by radio.",
        "do": "Read the reason beside the word (the launcher adds '(plug in the RSP2)'). Check the receiver's USB lead and power. The launcher looks for the device every 5 s and tries again 30 s after the last try once it is there, so no restart is needed. If the reason does not change after the device is attached, tell the station technician.",
        "standard_basis": "none found.",
        "available": "yes, hardware action.",
        "not_determinable": "Which launcher a dev box (Gangleri, Har) runs and whether it writes radio.json: not read; the image launcher's behaviour is cited from the repo. Whether COMPOSE refuses or queues a message with no radio: not read in this audit.",
    },
    "No data": {
        "set_anchor": ("apps/gale-web/src/frame/radio-state.ts", "return { word: 'No data'"),
        "core": "api.md 'A store that isn't there': every radio reply carries store {root, mounted, why?}; mounted false = the data drive is not mounted (noDataWhy in radio-state.ts).",
        "means": "The station's data drive is not mounted, so what the radio screens show is not what the box has stored: the radio cannot record, decode or log to it (NoData.tsx). Messages are not on that drive and still work (NoData.tsx).",
        "do": "Keep working on messages. Report it to the station technician; do not restart the box to clear it. The NO DATA screen (click the red band) says why.",
        "standard_basis": "none found.",
        "available": "yes.",
    },
    "Idle": {
        "set_anchor": ("apps/gale-web/src/frame/radio-state.ts", "return { word: 'Idle'"),
        "core": "Fallback in radioState(): the scanner is not seen up and no radio.json says 'no radio'; or the core serves no radio calls (an older core). The reason beside the word is the scanner's own state or error.",
        "means": "The station is not seen to be scanning, and the cause is neither a missing radio nor a missing drive. Inference: nothing is being decoded.",
        "do": "Read the reason beside the word. If it says the scanner stopped or no scanner answers, ask the technician to start the scanner (this interface has no start control: NOT DETERMINABLE whether the box restarts it by itself; the image launcher's header says the unit restarts only when the launcher exits non-zero, ale-scan-launch 'Restarts:').",
        "standard_basis": "none found. 141B 'Available State' (PDF p.55) is not idle: it is the state in which a controller scans.",
        "available": "no control for it on screen.",
    },
}
STATE_ORDER = ["Incoming", "Hold", "Scanning", "No radio", "No data", "Idle"]

# --------------------------------------------------------------------------------------------
# Surfaces.
# --------------------------------------------------------------------------------------------

FRAME_SURFACES = [
    # (path regex, default surface)
    (r"^App\.tsx$", "BANDS"),
    (r"^frame/parts\.tsx$", "FRAME"),
    (r"^frame/radio-state\.ts$", "FRAME"),
    (r"^frame/", "FRAME"),
    (r"^state/", "FRAME"),
    (r"^keys\.ts$", "FRAME"),
    (r"^screens\.ts$", "KEY-RAIL"),
    (r"^confirm/", "CONFIRM-PANEL"),
    (r"^core/", "CORE-TEXT"),
    (r"^main\.tsx$", "FRAME"),
]
SYMBOL_SURFACE = {
    ("frame/parts.tsx", "TitleBar"): "TITLE-BAR", ("frame/parts.tsx", "utcClock"): "TITLE-BAR",
    ("frame/parts.tsx", "RailEntry"): "KEY-RAIL", ("frame/parts.tsx", "KeyRail"): "KEY-RAIL",
    ("frame/parts.tsx", "ActionButton"): "ACTION-BAR", ("frame/parts.tsx", "ActionBar"): "ACTION-BAR",
    ("frame/parts.tsx", "HelpLine"): "HELP-LINE", ("frame/parts.tsx", "FKeyBar"): "F-KEY-BAR",
    ("frame/parts.tsx", "FKeyButton"): "F-KEY-BAR",
    ("frame/parts.tsx", "StatusStrip"): "STATUS-STRIP", ("frame/parts.tsx", "Counter"): "STATUS-STRIP",
    ("frame/parts.tsx", "capText"): "STATUS-STRIP", ("frame/parts.tsx", "netText"): "STATUS-STRIP",
    ("frame/parts.tsx", "countsText"): "STATUS-STRIP", ("frame/parts.tsx", "netWhere"): "STATUS-STRIP",
    ("frame/parts.tsx", "STRIP_HELP"): "STATUS-STRIP", ("frame/parts.tsx", "SCANNER_IN_TRAINING"): "STATUS-STRIP",
    ("frame/parts.tsx", "scannerText"): "STATUS-STRIP", ("frame/parts.tsx", "tunerText"): "STATUS-STRIP",
    ("frame/parts.tsx", "STATE_CLASS"): "TITLE-BAR", ("frame/parts.tsx", "useHelp"): "HELP-LINE",
    ("frame/radio-state.ts", "stripParts"): "STATUS-STRIP", ("frame/radio-state.ts", "age"): "STATUS-STRIP",
    ("frame/radio-state.ts", "radioState"): "TITLE-BAR", ("frame/radio-state.ts", "scannerUp"): "TITLE-BAR",
    ("frame/radio-state.ts", "noDataWhy"): "TITLE-BAR", ("frame/radio-state.ts", "StateWord"): "TITLE-BAR",
    ("frame/radio-state.ts", "pathless"): "TITLE-BAR",
    ("screens.ts", "fkeyBar"): "F-KEY-BAR", ("screens.ts", "SCREENS"): "KEY-RAIL",
    ("screens.ts", "FIRST_RUN_DEF"): "KEY-RAIL", ("screens.ts", "DEV_CONFIRM"): "KEY-RAIL",
}
FRAME_SURFACE_NAMES = ["TITLE-BAR", "STATUS-STRIP", "KEY-RAIL", "ACTION-BAR", "HELP-LINE", "F-KEY-BAR", "BANDS",
                       "CONFIRM-PANEL", "CORE-TEXT", "FRAME"]

DECL_RE = re.compile(r"^(?:export\s+)?(?:default\s+)?(?:async\s+)?(?:function\*?|const|let|class|interface|type|enum)\s+([A-Za-z_$][\w$]*)", re.M)

# Core-originated text: a field read off a reply-like variable, or a wrapper that cleans core text.
REPLY_PREFIX = r"(?:r|res|reply|rep|resp|st|status|health|scanner|slog|hs|sc|gps|wwv|keying|row|m|g|q|out|ans|got|body)"
REPLY_FIELDS = r"(?:error|why|reason|note|warning|lines|summary|confirm|detail|message|view|label|title|source)"
FIELD_ACCESS_RE = re.compile(r"\b" + REPLY_PREFIX + r"\??\.(" + REPLY_FIELDS + r")\b")
BARE_FIELD_RE = re.compile(r"^(error|why|reason|note|warning|detail|summary|message)$")
WRAPPER_RE = re.compile(r"\b(coreText|safeText|pathless|hidePaths|hideFreqs)\(")


def decl_index(text):
    return [(text.count("\n", 0, m.start()) + 1, m.group(1)) for m in DECL_RE.finditer(text)]


def symbol_at(decls, line):
    cur = ""
    for ln, name in decls:
        if ln <= line:
            cur = name
        else:
            break
    return cur


# --------------------------------------------------------------------------------------------
# Source reading.
# --------------------------------------------------------------------------------------------

def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def src_files():
    out = []
    for root, dirs, files in os.walk(SRC):
        dirs.sort()
        for fn in sorted(files):
            if not fn.endswith((".ts", ".tsx")):
                continue
            rel = os.path.relpath(os.path.join(root, fn), SRC).replace(os.sep, "/")
            if EXCLUDED_FILE_RE.search(rel):
                continue
            out.append(rel)
    return out


IMPORT_RE = re.compile(r"(?:from\s+|import\s*\(\s*|import\s+)['\"](\.[^'\"]*)['\"]")


def resolve(frm, spec, known):
    base = os.path.normpath(os.path.join(os.path.dirname(frm), spec)).replace(os.sep, "/")
    for cand in (base + ".ts", base + ".tsx", base + "/index.ts", base + "/index.tsx", base):
        if cand in known:
            return cand
    return None


def parse_screens_table(S):
    """SCREENS rows of screens.ts: id, label, key, fkey, layer (and the line); label and keys from the
    row where it writes them, else from the sheet."""
    return [{"id": r["id"], "label": r["label"] or "", "key": r["key"] or "", "fkey": r["fkey"] or "", "layer": r["layer"],
             "line": r["line"]}
            for r in sheetmod.screens_table(S.raw("screens.ts"), S.sheet) if r["where"] == "SCREENS"]


SLOT = re.compile(r"\{(\w+)\}")


def frags(text):
    """The literal pieces of a sheet value around its {slots}, longest first, blanks dropped."""
    return sorted((x.strip() for x in SLOT.split(text)[::2] if x.strip()), key=len, reverse=True)


def sheet_coverage_records(S, files, recs):
    """Every word of the sheet is accounted for. The inliner puts a value back where the screen reads its
    tag; a value no record carries (a tag reached through a variable, a table read by a helper) is
    listed here once, placed where it shows: the element its tag names (testid.gen.ts TESTID_SITES), else
    the first source line that writes the tag as a literal, else one that builds it from a prefix
    (`radio.viewword.${..}`), else the sheet line itself ("(sheet)"). Never dropped. Key tables'
    labels and helps the same way, placed by their table's name."""
    sheet = getattr(S, "sheet", None)
    if sheet is None:
        return []
    sites = {}
    for site in sheetmod.testid_sites(SRC):
        sites.setdefault(site["tag"], site)
    raws = [(f, S.raw(f) or "") for f in files]

    def place(tag):
        if tag in sites:
            return sites[tag]["file"], sites[tag]["line"], "testid"
        for q in ("'%s'" % tag, '"%s"' % tag, "`%s`" % tag):
            for f, raw in raws:
                i = raw.find(q)
                if i >= 0:
                    return f, raw.count("\n", 0, i) + 1, "literal tag"
        cut = [i for i, c in enumerate(tag) if c in ".-"]
        for i in reversed(cut):
            pre = "`" + tag[:i + 1] + "${"
            for f, raw in raws:
                j = raw.find(pre)
                if j >= 0:
                    return f, raw.count("\n", 0, j) + 1, "tag prefix"
        return None, None, "(sheet)"

    texts = [re.sub(r"\s+", " ", PH_RE.sub("\x03", r.text)).strip() for r in recs]
    exact = set(texts)

    def covered(v):
        # a record says the value whole: the same words, each {slot} any placeholder or words
        v = re.sub(r"\s+", " ", v).strip()
        fs = frags(v)
        if not fs:
            return True
        if not SLOT.search(v):
            return v in exact
        rx = re.compile("^" + ".*".join(re.escape(x) for x in SLOT.split(v)[::2]) + "$", re.S)
        return any(rx.match(t) for t in texts if fs[0] in t)

    entries = [(tag, v, tag, sheet.at.get(("text", tag))) for tag, v in sheet.text.items() if isinstance(v, str)]
    for table, acts in (sheet.sections.get("keys") or {}).items():
        for act, e in (acts or {}).items():
            for prop in ("label", "help"):
                if isinstance(e, dict) and isinstance(e.get(prop), str):
                    entries.append(("%s.%s.%s" % (table, act, prop), e[prop], table, sheet.key_at(table, act)))
    out = []
    for name, v, tag, at in entries:
        if covered(v):
            continue
        f, ln, how = place(tag)
        text = SLOT.sub(lambda m: PH_OPEN + m.group(1) + PH_CLOSE, v)
        if f is None:
            rec = Rec(at.rsplit(":", 1)[0] if at and ":" in at else "(sheet)", int(at.rsplit(":", 1)[1]) if at and ":" in at else 0,
                      "sheet", text)
            rec.symbol = "(sheet) " + name
        else:
            rec = Rec(f, ln, "sheet", text)
            rec.symbol = "%s (%s)" % (name, how)
        out.append(rec)
    return out


def sheet_frame_records(S):
    """The screen table's and the F-key bar's words that screens.ts reads from the sheet, as the records
    the literals were before the move: a label and a help per screen at its row, and a label and a help
    per F-key at its entry."""
    out = []
    raw = S.raw("screens.ts")
    for r in sheetmod.screens_table(raw, S.sheet):
        if r["label_from"] != "sheet":
            continue
        for key, text, ln in (("label", r["label"], r["line"]), ("help", r["help"], r["help_line"])):
            if text:
                rec = Rec("screens.ts", ln, "literal", text, key=key)
                rec.symbol = r["where"]
                out.append(rec)
    for f in sheetmod.fkey_bar(raw, S.sheet):
        if f["action"] is None:
            continue
        for key, vals in (("label", f["labels"]), ("help", f["helps"])):
            for text in vals:
                if text:
                    rec = Rec("screens.ts", f["line"], "literal", text, key=key)
                    rec.symbol = "fkeyBar"
                    out.append(rec)
    return out


def entry_map():
    """screen id -> entry file, from screens/index.tsx."""
    text = read(os.path.join(SRC, "screens", "index.tsx"))
    known = set(src_files())
    comp_file = {}
    for m in re.finditer(r"import \{ (\w+) \} from '(\./[^']+)'", text):
        f = resolve("screens/index.tsx", m.group(2), known)
        if f:
            comp_file[m.group(1)] = f
    ents = {}
    for m in re.finditer(r"if \(id === '([^']+)'\) return <(\w+)", text):
        if m.group(2) in comp_file:
            ents[m.group(1)] = comp_file[m.group(2)]
    return ents


def attribute_files(files):
    """file -> {'surface', 'screens'(reach), 'owner'} using entry reach inside src/screens/."""
    known = set(files)
    graph = {}
    for f in files:
        graph[f] = sorted({r for r in (resolve(f, s, known) for s in IMPORT_RE.findall(read(os.path.join(SRC, f)))) if r})
    ents = entry_map()
    reach = {sid: set() for sid in ents}
    for sid, entry in ents.items():
        stack = [entry]
        while stack:
            f = stack.pop()
            if f in reach[sid]:
                continue
            reach[sid].add(f)
            for g in graph[f]:
                if g.startswith("screens/") and g != "screens/index.tsx":
                    stack.append(g)
    entry_owner = {}
    for sid, f in sorted(ents.items()):
        entry_owner.setdefault(f, sid)
    by_file = {}
    for sid in sorted(reach):
        for f in reach[sid]:
            by_file.setdefault(f, set()).add(sid)
    info = {}
    for f in files:
        screens = sorted(by_file.get(f, ()))
        if f in entry_owner:
            info[f] = {"surface": entry_owner[f], "screens": sorted(set(screens) | {entry_owner[f]}), "shared": False}
        elif len(screens) == 1:
            info[f] = {"surface": screens[0], "screens": screens, "shared": False}
        elif len(screens) > 1:
            info[f] = {"surface": "SHARED", "screens": screens, "shared": True}
        else:
            surf = None
            for rx, s in FRAME_SURFACES:
                if re.search(rx, f):
                    surf = s
                    break
            if surf is None:
                surf = "UNATTRIBUTED" if f.startswith("screens/") else "FRAME"
            used = sorted({sid for sid, rs in reach.items() for r in rs if f in graph[r]})
            info[f] = {"surface": surf, "screens": used, "shared": False}
    return info, ents


def guide_records():
    recs = []
    if not os.path.isdir(GUIDE):
        return recs
    for fn in sorted(os.listdir(GUIDE)):
        if not fn.endswith(".page"):
            continue
        rel = "apps/gale-web/guide/" + fn
        lines = read(os.path.join(GUIDE, fn)).split("\n")
        screens = []
        for ln, line in enumerate(lines, 1):
            m = re.match(r"SCREENS\s+(.*)", line)
            if m:
                screens = m.group(1).split()
        in_text = False
        buf, start = [], 0

        def flush():
            nonlocal buf
            if buf:
                para = " ".join(x.strip() for x in buf if x.strip())
                if para:
                    r = Rec(rel, start, "guide", para)
                    r.symbol = ",".join(screens)
                    recs.append(r)
            buf = []

        for ln, line in enumerate(lines, 1):
            if line.startswith("BEGIN_TEXT"):
                in_text = True
                continue
            if line.startswith("END"):
                flush()
                in_text = False
                continue
            if in_text:
                if not line.strip():
                    flush()
                else:
                    if not buf:
                        start = ln
                    buf.append(line)
                continue
            m = re.match(r"(TITLE|HELP)\s+(.*)", line)
            if m:
                r = Rec(rel, ln, "guide", m.group(2).strip(), key=m.group(1).lower())
                r.symbol = ",".join(screens)
                recs.append(r)
                continue
            m = re.match(r"KEY\s+(\S+)\s+(.*)", line)
            if m:
                r = Rec(rel, ln, "guide", m.group(2).strip(), key="key-help")
                r.symbol = ",".join(screens)
                recs.append(r)
    return recs


# --------------------------------------------------------------------------------------------
# Classification.
# --------------------------------------------------------------------------------------------

def classify(text):
    """Class of one string. Placeholders are blanked first: a field name inside {…} is code, not a word shown."""
    text = PH_RE.sub(" ", text)
    internal, standard = [], []
    for rule in INTERNAL_RULES:
        m = rule["re"].search(text)
        if m:
            hit = {"rule": rule["id"], "category": rule["category"], "matched": m.group(0)}
            if rule["id"] in INFORMATIONAL_RULE_IDS:
                continue
            internal.append(hit)
    for term in STANDARD_TERMS:
        m = term["re"].search(text)
        if m:
            standard.append({"rule": term["id"], "term": term["term"], "matched": m.group(0)})
    # lower-case 'no data' and similar plain words must not trip api-name: only a real snake_case token counts
    internal = [h for h in internal if not (h["rule"] == "api-name" and (" " in h["matched"] or h["matched"].lower() in ("e_g",)))]
    cls = "internal" if internal else ("standard" if standard else "operator")
    return cls, internal, standard


def placeholder_fields(text):
    """API fields (or cleaning wrappers) whose value fills a {placeholder} in this string."""
    fields = set()
    for ph in re.findall("\x01([^\x02]*)\x02", text):
        for m in FIELD_ACCESS_RE.finditer(ph):
            fields.add(m.group(1))
        if BARE_FIELD_RE.match(ph.strip()):
            fields.add(ph.strip())
        for m in WRAPPER_RE.finditer(ph):
            fields.add("via " + m.group(1) + "()")
    return sorted(fields)


# --------------------------------------------------------------------------------------------
# Main.
# --------------------------------------------------------------------------------------------

def find_line(rel, needle, S=None):
    """The first line of rel (repo-relative) holding needle; a file under src/ as the sheet puts it back."""
    p = os.path.join(REPO, rel)
    if not os.path.exists(p):
        return None
    pre = "apps/gale-web/src/"
    text = S.text(rel[len(pre):]) if S is not None and rel.startswith(pre) else read(p)
    for ln, line in enumerate(text.split("\n"), 1):
        if needle in line:
            return ln
    return None


# Display maps whose key is drawn beside its word at run time: rows.ts draws `${word} (${KEY})`.
DERIVED_MAPS = [
    ("screens/msg/rows.ts", "OUT_STATE_WORDS", lambda k, v: f"{v} ({k.upper()})", "traffic-out state column, OUTBOX and MAIN"),
    ("screens/msg/rows.ts", "IN_STATE_WORDS", lambda k, v: f"{v} ({k})", "received state column, INBOX"),
    ("screens/msg/rows.ts", "PREC_WORDS", lambda k, v: f"{v} ({k})", "Urgency (PREC) column"),
]


# The same maps as the sheet holds them: one word per state (<prefix><state>), and the format that puts
# the word beside the state (fmt tag, its slots); placed at the line that reads the format.
SHEET_MAPS = {
    "OUT_STATE_WORDS": ("out-state-", "out-state", lambda k, w: {"word": w, "state": k.upper()}),
    "IN_STATE_WORDS": ("in-state-", "in-state", lambda k, w: {"word": w, "state": k}),
    "PREC_WORDS": ("prec-", "prec-word", lambda k, w: {"word": w, "letter": k}),
}


def sheet_map_records(S, rel, name):
    sheet = getattr(S, "sheet", None)
    if sheet is None or name not in SHEET_MAPS:
        return []
    prefix, fmt_tag, slots = SHEET_MAPS[name]
    fmt = sheet.text.get(fmt_tag)
    if not fmt:
        return []
    raw = S.raw(rel) or ""
    i = raw.find("t('%s'" % fmt_tag)
    ln = raw.count("\n", 0, i) + 1 if i >= 0 else 0
    out = []
    for tag, w in sheet.text.items():
        k = tag[len(prefix):]
        if tag.startswith(prefix) and re.fullmatch(r"[A-Za-z]\w*", k) and tag != fmt_tag:
            vals = slots(k, w)
            r = Rec(rel, ln, "derived:map", SLOT.sub(lambda m: str(vals.get(m.group(1), m.group(0))), fmt))
            r.symbol = name
            out.append(r)
    return out


def map_records(S):
    out = []
    for rel, name, fmt, where in DERIVED_MAPS:
        if not re.search(r"export const " + name + r"\b", S.raw(rel) or ""):
            out.extend(sheet_map_records(S, rel, name))
            continue
        lines = S.text(rel).split("\n")
        inside = False
        for ln, line in enumerate(lines, 1):
            if re.match(r"export const " + name + r"\b", line):
                inside = True
            if inside:
                for m in re.finditer(r"(?:^|[{,]\s*)(['\"]?)([A-Za-z]\w*)\1:\s*'([^']*)'", line):
                    r = Rec(rel, ln, "derived:map", fmt(m.group(2), m.group(3)))
                    r.symbol = name
                    out.append(r)
                if line.rstrip().endswith("};") or line.rstrip().endswith("} ;"):
                    inside = False
    return out


def source_digest(files):
    """sha256 over the scanned files as written, every profile's sheet files and the guide pages: one
    digest for the tree, whichever profile a run reads."""
    digest = hashlib.sha256()
    for f in files:
        digest.update(f.encode() + b"\0" + read(os.path.join(SRC, f)).encode())
    for p in sheetmod.profiles(SRC):
        for rel, text in (sheetmod.load(SRC, p).files if p else []):
            digest.update(rel.encode() + b"\0" + text.encode())
    for r in guide_records():
        digest.update((r.file + str(r.line) + r.text).encode())
    return digest.hexdigest()


def lex_file(S, f):
    """The records of one file, as the sheet puts it back: every variant read (a template tag that
    names several keys gives one variant per key), each record kept once."""
    recs, seen = [], set()
    marks = S.mark_lines(f) if f == "screens.ts" else set()
    for txt in S.variants(f):
        lx = Lexer(txt, f, f.endswith(".tsx"))
        lx.code(0)
        decls = decl_index(txt)
        for r in lx.recs:
            if r.line in marks:
                continue  # screens.ts reads its table from the sheet: sheet_frame_records() lists it
            k = (r.line, r.kind, r.text, r.key, r.call, r.attr, r.cmp, r.imp)
            if k in seen:
                continue
            seen.add(k)
            r.symbol = symbol_at(decls, r.line)
            recs.append(r)
    return recs


def collect(profile=None):
    S = sheetmod.Source(SRC, profile)
    files = src_files()
    info, ents = attribute_files(files)
    table = parse_screens_table(S)
    layer_of = {r["id"]: r["layer"] for r in table}
    layer_of["first-run"] = "both"
    recs = []
    for f in files:
        recs.extend(lex_file(S, f))
    if "screens.ts" in files:
        recs.extend(sheet_frame_records(S))
    g = guide_records()
    recs.extend(g)
    for row in table:  # derived: the title bar draws def.id raw
        r = Rec("screens.ts", row["line"], "derived:title-bar-id", row["id"])
        r.symbol = "SCREENS"
        recs.append(r)

    recs.extend(map_records(S))
    recs.extend(sheet_coverage_records(S, files, recs))

    out = []
    seen = set()
    for r in recs:
        if r.kind.startswith("derived:map"):
            why = "derived"
        elif r.kind == "sheet":
            why = "sheet: read by tag"
        elif r.kind == "derived:title-bar-id":
            why = "derived"
        else:
            why = visible_reason(r)
        if not why:
            continue
        key = (r.file, r.line, r.text)
        if key in seen:
            continue
        seen.add(key)
        rel = "screens.ts" if r.file == "screens.ts" else r.file
        if r.kind == "guide":
            surface = "GUIDE"
            screens = [s for s in r.symbol.split(",") if s]
            shared = False
            path = r.file
        else:
            fi = info.get(r.file, {"surface": "FRAME", "screens": [], "shared": False})
            surface = SYMBOL_SURFACE.get((r.file, r.symbol)) or fi["surface"]
            if r.kind == "derived:title-bar-id":
                surface = "TITLE-BAR"
            screens = fi["screens"]
            shared = fi["shared"]
            path = r.file if r.file.startswith("apps/") else "apps/gale-web/src/" + r.file
        if r.kind == "derived:title-bar-id":
            cls, internal, standard = classify("MSG-" + r.text if False else r.text)
            # the raw id is a screen code when it carries a message-machine prefix; the rest are bare words
            if re.match(r"^(MSG|BBS|FORM|TYPE|RX|NO)-", r.text) and not internal:
                internal = [{"rule": "screen-code", "category": "screen code", "matched": r.text}]
                cls = "internal"
        else:
            cls, internal, standard = classify(r.text)
        # a screen code in a parenthesis after a plain name is the procedure term the spec asks for
        flds = placeholder_fields(r.text) if r.kind in ("template", "jsx-text", "jsx-attr") else []
        out.append({
            "file": path, "line": r.line, "surface": surface, "screens": screens, "shared": shared,
            "kind": r.kind, "why_visible": why, "text": shown(r.text), "class": cls,
            "internal": internal, "standard": standard, "core_fields": flds,
            "symbol": r.symbol if r.kind != "guide" else "",
        })
    out.sort(key=lambda d: (d["surface"], d["file"], d["line"], d["text"]))
    return out, source_digest(files), table, layer_of, ents, S


def visibility(rec, layer_of):
    """1 = on every screen, 2 = an Operate screen, 3 = Station setup only, 4 = guide/other."""
    s = rec["surface"]
    if s in FRAME_SURFACE_NAMES and s not in ("CORE-TEXT", "CONFIRM-PANEL"):
        return 1
    if s in ("CORE-TEXT", "CONFIRM-PANEL", "SHARED"):
        scr = rec["screens"]
        if any(layer_of.get(x) in ("operate", "both") for x in scr) or s == "CONFIRM-PANEL":
            return 2
        return 3
    if s == "GUIDE":
        return 4
    lay = layer_of.get(s)
    return 2 if lay in ("operate", "both") else 3


def state_word_rows(S):
    rows = []
    for w in STATE_ORDER:
        d = STATE_DEFS[w]
        f, needle = d["set_anchor"]
        ln = find_line(f, needle, S)
        legend_ln = find_line("apps/gale-web/src/screens/parity/Help.tsx", f"['{w}',", S)
        legend, legend_at = None, None
        sheet = getattr(S, "sheet", None)
        if sheet is not None:
            # the legend is the sheet's: layout 'help-states', its words help-state.<name>.word, its meaning
            # help-state.<name>, placed where the sheet writes it
            for n in sheet.sections.get("layout", {}).get("help-states", []) or []:
                if sheet.text.get("help-state.%s.word" % n) == w and "help-state.%s" % n in sheet.text:
                    legend = sheet.text["help-state.%s" % n]
                    legend_at = sheet.at.get(("text", "help-state.%s" % n), "(sheet)")
        if legend is None and legend_ln:
            m = re.search(r"\['" + re.escape(w) + r"', (['\"])(.*)\1\],?\s*$", S.text("screens/parity/Help.tsx").split("\n")[legend_ln - 1])
            legend = m.group(2).replace("\\'", "'") if m else None
        rows.append({
            "word": w,
            "shown_as": "* " + w.upper(),
            "set_at": f"{f}:{ln}" if ln else "ANCHOR NOT FOUND: " + needle,
            "legend_now": legend,
            "legend_at": legend_at or (f"apps/gale-web/src/screens/parity/Help.tsx:{legend_ln}" if legend_ln else "ANCHOR NOT FOUND"),
            "core_source": d["core"], "means": d["means"], "do": d["do"],
            "standard_basis": d["standard_basis"], "available": d["available"],
            "not_determinable": d.get("not_determinable", ""),
        })
    # the title bar must show exactly the words the type allows
    m = re.search(r"export type StateWord = ([^;]+);", S.text("frame/radio-state.ts"))
    words = re.findall(r"'([^']+)'", m.group(1)) if m else []
    return rows, sorted(words)


def md_escape(s):
    return s.replace("|", "\\|").replace("\n", " ")


def build(recs, digest, table, layer_of, ents, S):
    rows, type_words = state_word_rows(S)
    internal = [r for r in recs if r["class"] == "internal"]
    # ranking of internal terms: where they show, how often
    by_term = {}
    for r in internal:
        for h in r["internal"]:
            t = by_term.setdefault(h["rule"], {"rule": h["rule"], "category": h["category"], "hits": []})
            t["hits"].append(r)
    rules = {x["id"]: x for x in INTERNAL_RULES}
    ranked = []
    for rid, t in by_term.items():
        vis = [visibility(r, layer_of) for r in t["hits"]]
        score = sum({1: 8, 2: 4, 3: 1, 4: 1}[v] for v in vis)
        ranked.append({"rule": rid, "category": t["category"], "hits": len(t["hits"]), "on_every_screen": vis.count(1),
                       "on_operate": vis.count(2), "station_only": vis.count(3), "in_guide": vis.count(4), "score": score,
                       "purpose": rules[rid]["purpose"], "proposal": rules[rid]["proposal"],
                       "standard_basis": rules[rid]["standard_basis"]})
    ranked.sort(key=lambda x: (-x["score"], x["rule"]))

    fields = {}
    for r in recs:
        for f in r["core_fields"]:
            fields.setdefault(f, []).append(f"{r['file']}:{r['line']}")
    stds = {}
    for r in recs:
        for h in r["standard"]:
            stds.setdefault(h["rule"], {"term": h["term"], "uses": []})["uses"].append(f"{r['file']}:{r['line']}")
    std_rows = []
    for term in STANDARD_TERMS:
        u = stds.get(term["id"], {"uses": []})["uses"]
        std_rows.append({"id": term["id"], "term": term["term"], "standard_basis": term["standard_basis"], "note": term["note"],
                         "predecessor_context": term["predecessor"], "uses": len(u), "first_uses": u[:5]})

    counts = {}
    for r in recs:
        c = counts.setdefault(r["surface"], {"operator": 0, "standard": 0, "internal": 0})
        c[r["class"]] += 1

    data = {
        "source_digest": digest,
        "strings": len(recs),
        "counts_by_surface": {k: counts[k] for k in sorted(counts)},
        "state_words": rows,
        "state_word_type_check": {"type_words": type_words, "defined_words": sorted(STATE_ORDER), "match": type_words == sorted(STATE_ORDER)},
        "internal_terms_ranked": ranked,
        "standard_terms": std_rows,
        "core_fields": {k: sorted(set(v)) for k, v in sorted(fields.items())},
        "screens": {r["id"]: {"label": r["label"], "layer": r["layer"], "key": r["key"], "fkey": r["fkey"]} for r in table},
        "records": recs,
    }
    return data


def render_md(d, layer_of):
    recs = d["records"]
    L = []
    w = L.append
    w("# Vocabulary audit (audit 1)")
    w("")
    w("Generated by `tools/ui_audit/vocab.py`; do not edit by hand. Rerun: `python3 -I tools/ui_audit/vocab.py`. "
      "What it reads, how a string is attributed to a screen and what it cannot see are in that file's docstring.")
    w("")
    w(f"Source digest `{d['source_digest'][:16]}`; {d['strings']} operator-visible strings found.")
    w("")
    w("Standards library read, AM 6 first (Alex, 2026-12-05: Annexes I and J and the Net Plan come before the generic ACPs): AM 6 Net Plan (4 Jan 2021) and Annex B (Sup 3), C, I (Message Forms and Text Message Formats), J; ACP 121(I), ACP 126(C), ACP 127(G), ACP 131(F), ACP 167(I), MIL-STD-188-141B, STANAG 5066 v1.2 (Annexes A, C), NISP Baseline 16 Catalogue (5 SEP 2024). "
      "Where a public source supports a point it is cited first; the FOUO annexes are cited by locator only (title, section, page). "
      "Page numbers are PDF page indexes in the copies under `~/msc-handoff/standards`. "
      "The NISP names the standards that govern a terminal's HF link (AComP-5066, PDF p.51 and p.262) and messaging (STANAG 4406); "
      "it holds no operator-display vocabulary. The Message Machine manual (GRSS, 2020) is predecessor context only and is never the basis of a finding.")
    w("")
    w("## Counts by surface")
    w("")
    w("| Surface | operator | standard | internal |")
    w("|---|---|---|---|")
    for k, c in d["counts_by_surface"].items():
        w(f"| {k} | {c['operator']} | {c['standard']} | {c['internal']} |")
    w("")

    w("## Title-bar state words")
    w("")
    tc = d["state_word_type_check"]
    w(f"The title bar shows `* WORD` from `StateWord` in `frame/radio-state.ts`. Words in the type: {', '.join(tc['type_words'])}. "
      f"Every word has a definition below: {'yes' if tc['match'] else 'NO - the type and STATE_DEFS differ'}.")
    w("")
    w("The interface's own text today is the legend on the HELP screen (shift+F1); the drafted text replaces it. "
      "Each draft says what the state means for the operator and what to do about it, from what the core reports.")
    w("")
    for s in d["state_words"]:
        w(f"### {s['shown_as']}")
        w("")
        w(f"- Set at: `{s['set_at']}`")
        w(f"- Said now ({s['legend_at']}): {s['legend_now']}")
        w(f"- Reported by the core: {s['core_source']}")
        w(f"- **Means:** {s['means']}")
        w(f"- **What to do:** {s['do']}")
        w(f"- Standard basis: {s['standard_basis']}")
        w(f"- Control on screen: {s['available']}")
        if s["not_determinable"]:
            w(f"- NOT DETERMINABLE: {s['not_determinable']}")
        w("")

    w("## Internal terms, ranked by how many operators meet them")
    w("")
    w("Score: 8 per hit on every screen (title bar, status strip, rail, bands), 4 per hit on an Operate screen, 1 per hit on Station setup or in the guide. "
      "Each rule says what the term is there for before any change is proposed. A standard term is never proposed for change.")
    w("")
    w("| Rule | Category | Hits | Every screen | Operate | Station | Guide | What it is there for | Proposal that keeps that | Standard basis |")
    w("|---|---|---|---|---|---|---|---|---|---|")
    for r in d["internal_terms_ranked"]:
        w(f"| {r['rule']} | {r['category']} | {r['hits']} | {r['on_every_screen']} | {r['on_operate']} | {r['station_only']} | {r['in_guide']} | "
          f"{md_escape(r['purpose'])} | {md_escape(r['proposal'])} | {md_escape(r['standard_basis'])} |")
    w("")

    w("## Internal terms by screen")
    w("")
    by = {}
    for r in recs:
        if r["class"] == "internal":
            by.setdefault(r["surface"], []).append(r)
    order = [s for s in FRAME_SURFACE_NAMES if s in by] + sorted(k for k in by if k not in FRAME_SURFACE_NAMES)
    for surf in order:
        items = by[surf]
        lay = layer_of.get(surf, "")
        head = f"### {surf}" + (f" ({lay})" if lay else "")
        w(head)
        w("")
        if surf == "SHARED":
            w("Files reached from two or more screens; the screens that reach each file are named.")
            w("")
        w("| file:line | term | string | standard basis |")
        w("|---|---|---|---|")
        for r in items:
            terms = ", ".join(f"{h['matched']} [{h['rule']}]" for h in r["internal"])
            basis = "; ".join(sorted({STD_BY_ID[h['rule']]["standard_basis"] for h in r["standard"]})) if r["standard"] else "none found"
            reach = f" (reached by {', '.join(r['screens'])})" if r["shared"] else ""
            w(f"| {r['file'].replace('apps/gale-web/', '')}:{r['line']} | {md_escape(terms)} | {md_escape(r['text'][:140])}{reach} | {md_escape(basis[:120])} |")
        w("")

    w("## Standard terms in use")
    w("")
    w("| Term | Standard basis | Uses | Note | Predecessor context |")
    w("|---|---|---|---|---|")
    for s in d["standard_terms"]:
        w(f"| {s['term']} | {md_escape(s['standard_basis'])} | {s['uses']} | {md_escape(s['note'])} | {md_escape(s['predecessor_context'])} |")
    w("")

    w("## Strings that come from the core")
    w("")
    w("Text built from a core reply. The words are the core's, not gale-web's; the field names are what the code reads. "
      "The count is the number of source sites that put the field on screen.")
    w("")
    w("| API field | Sites | First sites |")
    w("|---|---|---|")
    for k, v in d["core_fields"].items():
        w(f"| {k} | {len(v)} | {', '.join(v[:3])} |")
    w("")
    w("The core's guide pages (`guide_help`, `guide_get`) and any `lines` the core lays out are NOT DETERMINABLE from this repo.")
    w("")
    return "\n".join(L) + "\n"


STD_BY_ID = {t["id"]: t for t in STANDARD_TERMS}


# The per-string detail: vocab.json keeps the findings and the counts, the records go to local/ui-audit/vocab.full.json.
DETAIL = {"records": None}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out-dir", default=DEFAULT_OUT)
    ap.add_argument("--full-out", default=None, help="where vocab.full.json (every record, untracked) goes")
    ap.add_argument("--check", action="store_true", help="exit 1 when the files on disk differ from a fresh run")
    a = ap.parse_args(argv)
    names = sheetmod.profiles(SRC)
    results = {}
    for p in names:
        recs, digest, table, layer_of, ents, S = collect(p)
        d = build(recs, digest, table, layer_of, ents, S)
        results[p] = (render_md(d, layer_of), d)
    md, data = sheetmod.combine(names, results, insert_after=3)
    tracked, full = sheetmod.split_full(data, DETAIL)
    js = json.dumps(tracked, indent=1, sort_keys=True, ensure_ascii=False) + "\n"
    md_p = os.path.join(a.out_dir, "vocab.md")
    js_p = os.path.join(a.out_dir, "vocab.json")
    if a.check:
        ok = os.path.exists(md_p) and os.path.exists(js_p) and read(md_p) == md and read(js_p) == js
        print("vocab: up to date" if ok else "vocab: STALE, rerun tools/ui_audit/vocab.py")
        return 0 if ok else 1
    os.makedirs(a.out_dir, exist_ok=True)
    with open(md_p, "w", encoding="utf-8") as f:
        f.write(md)
    with open(js_p, "w", encoding="utf-8") as f:
        f.write(js)
    sheetmod.write_full(sheetmod.full_dir(a.full_out, a.out_dir, DEFAULT_OUT), "vocab", full, indent=1, sort_keys=True)
    print(f"vocab: {data['strings']} strings, {sum(c['internal'] for c in data['counts_by_surface'].values())} internal; wrote {md_p} and {js_p}")
    if not data["state_word_type_check"]["match"]:
        print("vocab: WARNING the StateWord type and STATE_DEFS differ", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
