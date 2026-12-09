"""The screen style sheet, as the UI audits read it (docs/ui-review/PLAN.md, Phase 0, design point 8).

gale-web keeps the operator's words, keys, layout and formats in a sheet per profile:
apps/gale-web/sheets/<profile>/<group>.json, joined by src/sheet.ts. A component draws a word with
t(tag, slots), a value format with fmt(kind, slots), a key table with keysOf(table) and a rail or
panel order with layoutOf(name). The audits read the source by lexing it, so this module puts the
sheet back where the code reads it: each call to one of those four functions, in a file that imports
it from the sheet module, is replaced by what it reads, written as the literal it stands for.

  t('tag')                     -> 'the words'            (in code)
  t('tag', { n: expr })        -> `the ${expr} words`    (a {n} slot takes the expression the call gives)
  {t('tag')}  (a JSX child)    -> the words              (JSX text, slots as {expr})
  attr={t('tag')}              -> attr="the words"
  ${t('tag')} (in a template)  -> the words              (inside the template, slots as ${expr})
  fmt('kind', { n: expr })     -> the format, the same way
  keysOf('table')              -> { action: { key: 'k', label: '...', help: '...' }, ... }
  layoutOf('name')             -> []                     (ids, not words: read with layout() below)

A tag given as a template (`screen-${id}`) names every key it matches. The file is then read once per
match: variant j puts the j-th matching key's words at every such call, so each word is seen once,
at the call that draws it. A tag given as an expression holding literals (cond ? 'a' : 'b') has each
literal that names a key replaced in place. A tag that names no key stays as it is.

Every replacement keeps the file's line count and the line of the call: the newlines inside the call
follow its replacement. So a word read from the sheet is cited at the file:line of the call that
draws it, in the file that draws it, which is where the literal stood before the move; an audit
attributes it to a screen exactly as it did the literal.

Phase 0.5: the sheet is primary. Sheet.at and Sheet.key_at give where each text entry and key-table
action is written, so an audit that reads a section directly (simplecase's key tables, vocab's state
legend and state maps, editable's fixed fields and settings rows) cites the sheet line. The inliner
stays, because every audit judges a word in its context (the element, the row, the bar it stands in)
and that context is the code's. It reads the code shapes the conversion wrote as the shapes they stand
for, so a word is seen once, where it shows:

  { ...keyDef('t', 'n'), run }        -> { key: .., show: .., label: .., help: .., run }  (key helpers)
  keyDef('t', p ? 'a' : 'b')          -> label: p ? 'A' : 'B' ...  (a name chosen by an expression)
  keyDef('t', `x-${m}`)               -> label: { a: 'A', b: 'B' }[m] ...  (a name built from a value)
  const k = keysOf('t'); k.n.label    -> the words; X_KEYS.n.label of a table another file exports too
  get send() { return {..}; }         -> send: {..},  (an alias getter table)
  const lbl = (k) => t(`set-${k}.label`); lbl('cap')   -> t(`set-cap.label`)  (one-word wrappers)
  function field(key, kind, more) { get label() { return t(`f.${key}`); } ... }; field('ack', 'choice')
                                      -> { key: 'ack', label: .., kind: 'choice', help: .. }  (a factory)

A word no read puts back (a tag reached through a variable) is listed by vocab's sheet coverage pass,
placed by its testid (testid.gen.ts), a literal of its tag, a tag prefix, or "(sheet)": never dropped.

A file that does not import from the sheet is read as it is: during the conversion the audits read
the sheet for converted text and the JSX for the rest, with the same code.

The frame's screen table (src/screens.ts) is data, not text: screens_table() and fkey_bar() read it,
from the row's own literals where they are written there and from the sheet where they are not.

Python 3 standard library only.
"""

import json
import os
import re

SECTIONS = ("formats", "keys", "layout", "look", "text")
# The language the audits read: standard English (apps/gale-web/src/sheet.ts DEFAULT_LANG).
DEFAULT_LANG = "en"
READERS = ("t", "fmt", "keysOf", "layoutOf")
# The key-table helpers over keyWords (src/sheet.ts) that screens call instead of keysOf, by the module
# each is imported from: helper(table, name, ...) reads keys.<table>.<name>. keyTable(table, {name:
# flags}) reads a whole table. A local alias, const c = (name, ...) => sheetKey('compose', name, ...),
# reads one table by name.
KEY_HELPERS = {"keyWords": "sheet", "keyed": "words", "keyDef": "keydef", "act": "keytab", "sheetKey": "keys",
               "keyTable": "keys"}
ANY_IMPORT_RE = re.compile(r"import\s*\{([^}]*)\}\s*from\s*['\"]([^'\"]+)['\"]")
ALIAS_RE = re.compile(r"const (\w+) = \((\w+)(?::[^,)]*)?(?:,\s*(\w+)\??(?::[^)]*)?)?\)\s*(?::[^=]*)?=>\s*"
                      r"(keyWords|keyed|keyDef|sheetKey)\('([^']+)',\s*\2(?:,\s*\3)?\)")
# helper(...).key: one prop read off a key-table helper's call (Inliner.key_member); not a method call.
KEY_MEMBER_RE = re.compile(r"\s*\.(key|show|label|help)\b(?!\s*\()")
GETTER_RE = re.compile(r"^([ \t]*)get (\w+)\(\) \{ return (\{ key: .*\}); \},?$", re.M)
WORD_GETTER_RE = re.compile(r"\bget (\w+)\(\) \{ return ('(?:[^'\\\n]|\\.)*'|\"(?:[^\"\\\n]|\\.)*\"|`[^`\n]*`); \}")
# function field(key: string, kind: K, more: {...} = {}): BbsField {   (a factory: Inliner.factories)
FACTORY_RE = re.compile(r"^function (\w+)\(((?:[^()]|\([^()]*\))*)\)[^{\n]*\{$", re.M)
# get label() { return t(`bbs-field.${key}`); },
GETTER_TPL_RE = re.compile(r"get (\w+)\(\)(?::[^{]*)? \{ return t\(`([^`]*)`\); \}")
# get choices(): .. { return choices?.map((c): [string, string] => [c, t(`bbs-field.${key}.${c}`)]); },
GETTER_MAP_RE = re.compile(r"get (\w+)\(\)(?::[^{]*)? \{ return (\w+)\?\.map\([^`]*t\(`([^`]*)`\)\]\); \}")
# const LABEL_TAG: Record<Asked, string> = { to_station: 'compose-to-label', ... };  (Inliner.tag_maps)
TAG_MAP_RE = re.compile(r"^(?:export )?const (\w+)(:[^=\n]*)?=\s*\{([^{}\n]*)\};", re.M)
# const lbl = (key: string): string => t(`set-${key}.label`); (one parameter, one slot in the tag)
WRAPPER_RE = re.compile(r"(?:export )?const (\w+) = \((\w+)(?::[^)]*)?\)(?::[^=]*)?\s*=>\s*t\(`([^`$]*\$\{\2\}[^`$]*)`\);")
PROFILES_RE = re.compile(r"export const PROFILES\s*=\s*\[([^\]]*)\]")
IMPORT_RE = re.compile(r"import\s*\{([^}]*)\}\s*from\s*['\"]((?:\.\.?/)+(?:[\w.-]+/)*sheet)['\"]")
IMPORT_NS_RE = re.compile(r"import\s*\*\s*as\s+(\w+)\s+from\s*['\"]((?:\.\.?/)+(?:[\w.-]+/)*sheet)['\"]")


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def web_dir(src_dir):
    return os.path.dirname(os.path.abspath(src_dir))


# ------------------------------------------------------------------------------------------------
# The sheet
# ------------------------------------------------------------------------------------------------
def profiles(src_dir):
    """The profiles src/sheet.ts names that have a sheet directory, in its order; [None] when the tree
    has no sheet (a tree from before Phase 0, or a test tree): the audits then read the source only."""
    p = os.path.join(src_dir, "sheet.ts")
    root = os.path.join(web_dir(src_dir), "sheets")
    if not os.path.isfile(p) or not os.path.isdir(root):
        return [None]
    m = PROFILES_RE.search(read(p))
    names = re.findall(r"'([^']+)'|\"([^\"]+)\"", m.group(1)) if m else []
    names = [a or b for a, b in names] or sorted(os.listdir(root))
    return [n for n in names if os.path.isdir(os.path.join(root, n))] or [None]


class Sheet:
    """One profile's sheet: its group files joined, as src/sheet.ts joins them."""

    def __init__(self, src_dir, profile):
        self.profile = profile
        self.sections = {s: {} for s in SECTIONS}
        self.at = {}  # (section, key) -> "apps/gale-web/{sheets,lang/en}/<profile>/<group>.json:<line>"
        self.at_entry = {}  # (section, key, entry) -> the same, one level down (keys.<table>.<action>)
        self.files = []  # (repo-relative path, text), for the digests
        # The profile's own files (keys, layout, look), then its words in the default language (text, formats): #166.
        for tree, place in (("sheets", ("sheets", profile)), ("lang", ("lang", DEFAULT_LANG, profile))):
            root = os.path.join(web_dir(src_dir), *place)
            if not os.path.isdir(root):
                continue  # a tree before #166 (a test tree) holds the words beside the keys
            for fn in sorted(os.listdir(root)):
                if not fn.endswith(".json"):
                    continue
                rel = "apps/gale-web/%s/%s" % ("/".join(place), fn)
                text = read(os.path.join(root, fn))
                self.files.append((rel, text))
                data = json.loads(text)
                lines = key_lines(text)
                for (section, k, sub), ln in key_lines(text, 3).items():
                    self.at_entry[(section, k, sub)] = "%s:%d" % (rel, ln)
                for section, entries in data.items():
                    if section not in SECTIONS:
                        raise ValueError("sheet %s/%s: unknown section '%s'" % (profile, fn, section))
                    for k, v in entries.items():
                        if k in self.sections[section]:
                            raise ValueError("sheet %s: %s.%s is in two files" % (profile, section, k))
                        self.sections[section][k] = v
                        self.at[(section, k)] = "%s:%d" % (rel, lines.get((section, k), 0))

    @property
    def text(self):
        return self.sections["text"]

    def layout(self, name):
        return self.sections["layout"].get(name)

    def keys(self, table):
        return self.sections["keys"].get(table)

    def key_at(self, table, action):
        """Where keys.<table>.<action> is written: "<sheet file>:<line>" (the table's line, or "(sheet)")."""
        return self.at_entry.get(("keys", table, action)) or self.at.get(("keys", table)) or "(sheet)"


def key_lines(text, depth=2):
    """(section, key) -> line, for a sheet in canonical form (two-space indent); with depth 3,
    (section, key, entry) -> line, one level down (a key table's actions)."""
    out, path = {}, []
    for i, ln in enumerate(text.split("\n"), 1):
        m = re.match(r'^( +)("(?:[^"\\]|\\.)*"):', ln)
        if not m or len(m.group(1)) % 2:
            continue
        d = len(m.group(1)) // 2
        if d > depth:
            continue
        path = path[:d - 1] + [json.loads(m.group(2))]
        if d == depth and len(path) == depth:
            out[tuple(path)] = i
    return out


def load(src_dir, profile):
    return Sheet(src_dir, profile) if profile else None


def testid_sites(src_dir):
    """TESTID_SITES of src/testid.gen.ts: [{tag, kind, file, line}], file relative to src/."""
    p = os.path.join(src_dir, "testid.gen.ts")
    if not os.path.isfile(p):
        return []
    out = []
    for m in re.finditer(r"\{ tag: '([^']+)', kind: '(\w+)', at: 'src/([^':]+):(\d+)' \}", read(p)):
        out.append({"tag": m.group(1), "kind": m.group(2), "file": m.group(3), "line": int(m.group(4))})
    return out


# ------------------------------------------------------------------------------------------------
# Scanning: comments and string contents blanked, same length, code inside ${} kept
# ------------------------------------------------------------------------------------------------
KEYWORDS_BEFORE_STRING = {"return", "case", "in", "of", "typeof", "as", "default", "else", "void", "yield", "await",
                          "instanceof", "delete", "new"}


def mask(t):
    out = list(t)
    n = len(t)

    def blank(a, b):
        for k in range(a, min(b, n)):
            if out[k] != "\n":
                out[k] = " "

    modes, depth = ["code"], [0]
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
            elif t.startswith("${", i):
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
        elif c == "'" and i > 0 and (t[i - 1].isalnum() or t[i - 1] == "_"):
            w = re.search(r"\w+$", t[max(0, i - 12):i])
            if w and w.group(0) in KEYWORDS_BEFORE_STRING:
                j = string_end(t, i)
                blank(i + 1, j - 1)
                i = j
            else:
                i += 1  # an apostrophe in JSX text (station's), not a string
        elif c in "'\"":
            j = string_end(t, i)
            blank(i + 1, j - 1)
            i = j
        elif c == "`":
            modes.append("tpl")
            i += 1
        else:
            if c == "{":
                depth[-1] += 1
            elif c == "}":
                if depth[-1] == 0 and len(modes) > 1:
                    modes.pop()
                    depth.pop()
                    i += 1
                    continue
                depth[-1] -= 1
            i += 1
    return "".join(out)


SPREAD_RE = re.compile(r"[ \t]*\{\s*\.\.\.\s*")
TT_RE = re.compile(r"(?<![\w$.])tt\(")
TAG_OPEN_RE = re.compile(r"<([A-Za-z][\w.]*)\b")


def unspread(t):
    """t with every text spread an element takes from the sheet put back as its child, the way the screen
    once wrote it (src/sheet.ts tt(), Task 0.4):

      <p a {...tt('x', s)} />                  -> <p a>{t('x', s)}</p>
      <p a {...(c ? tt('x') : tt('y'))} />     -> <p a>{c ? t('x') : t('y')}</p>

    tt() gives the element its words and the entry's data-text-id together; the words are the t() call's,
    and the id is a tag (untag takes it out). The child stands where the tag closes, so the lines the
    spread spans stay where they were."""
    if "tt(" not in t:
        return t
    m = mask(t)
    out, pos = [], 0
    for sm in SPREAD_RE.finditer(m):
        if sm.start() < pos:
            continue
        ob = m.index("{", sm.start())
        cb = close_of(m, ob)
        if cb < 0:
            continue
        a, b = sm.end(), cb
        expr_m = m[a:b].strip()
        if not TT_RE.search(m[a:b]):
            continue
        if expr_m.startswith("(") and close_of(m, m.index("(", a)) == b - (len(m[a:b]) - len(m[a:b].rstrip())) - 1:
            pa = m.index("(", a)
            a, b = pa + 1, close_of(m, pa)
        elif not (expr_m.startswith("tt(") and close_of(m, m.index("tt(", a) + 2) == cb - (len(m[sm.end():cb]) - len(m[sm.end():cb].rstrip())) - 1):
            continue
        tag = None
        for tm in TAG_OPEN_RE.finditer(m, 0, sm.start()):
            tag = tm
        if tag is None:
            continue
        # the end of the opening tag: '/>' (or '>') outside any brace
        j, depth, end, selfclose = cb + 1, 0, -1, False
        while j < len(m):
            c = m[j]
            if c in "{([":
                depth += 1
            elif c in "})]":
                depth -= 1
            elif depth == 0 and m.startswith("/>", j):
                end, selfclose = j, True
                break
            elif depth == 0 and c == ">":
                end = j
                break
            j += 1
        if end < 0 or not selfclose:
            continue
        rest = t[cb + 1:end].rstrip(" \t")
        child = TT_RE.sub("t(", t[a:b].strip())
        out.append(t[pos:sm.start()])
        out.append(rest)
        out.append(">{%s}</%s>" % (child, tag.group(1)))
        pos = end + 2
    out.append(t[pos:])
    return "".join(out)


def string_end(t, i):
    """Index after the quoted string starting at t[i] (a string ends at its quote or the line's end)."""
    q, j, n = t[i], i + 1, len(t)
    while j < n and t[j] != q and t[j] != "\n":
        j += 2 if t[j] == "\\" else 1
    return min(j + 1, n)


def close_of(m, i):
    """Index of the bracket closing the one at m[i] (m masked), or -1."""
    pairs = {"(": ")", "[": "]", "{": "}"}
    stack = []
    for j in range(i, len(m)):
        c = m[j]
        if c in pairs:
            stack.append(pairs[c])
        elif c in ")]}":
            if not stack or stack.pop() != c:
                return -1
            if not stack:
                return j
    return -1


def split_top(m, a, b):
    """Top-level comma-separated parts of m[a:b] as (start, end) spans."""
    out, d, s = [], 0, a
    for j in range(a, b):
        c = m[j]
        if c in "([{":
            d += 1
        elif c in ")]}":
            d -= 1
        elif c == "," and d == 0:
            out.append((s, j))
            s = j + 1
    out.append((s, b))
    return [(x, y) for x, y in out if m[x:y].strip()]


def split_parts(text):
    """Top-level comma-separated parts of text, as strings."""
    return [text[x:y] for x, y in split_top(text, 0, len(text))]


def strip_span(t, a, b):
    while a < b and t[a].isspace():
        a += 1
    while b > a and t[b - 1].isspace():
        b -= 1
    return a, b


def unquote(lit):
    """The value of a quoted string or a template with no ${}, or None."""
    lit = lit.strip()
    if len(lit) >= 2 and lit[0] == lit[-1] and lit[0] in "'\"`":
        body = lit[1:-1]
        if lit[0] == "`" and "${" in body:
            return None
        if (lit[0] in "'\"" and lit[0] in re.sub(r"\\.", "", body)) or "\n" in body and lit[0] != "`":
            return None
        return re.sub(r"\\(.)", lambda m: {"n": "\n", "t": "\t"}.get(m.group(1), m.group(1)), body)
    return None


def template_pattern(lit):
    """A regex for a template tag (`screen-${id}.help`), or None."""
    lit = lit.strip()
    if not (lit.startswith("`") and lit.endswith("`") and "${" in lit):
        return None
    parts = re.split(r"\$\{[^{}]*\}", lit[1:-1])
    return re.compile("".join(re.escape(p) + ("(.+?)" if k < len(parts) - 1 else "") for k, p in enumerate(parts)) + "$")


CMP_BEFORE_RE = re.compile(r"(?:===|!==|==|!=|\bcase)\s*$")
CMP_AFTER_RE = re.compile(r"^\s*(?:===|!==|==|!=)")


def choice_literals(src, masked):
    """The string literals of an expression that are choices of it ((s, e, value) spans): every literal
    but a comparison operand (x === 'a' ? 'tag-a' : 'tag-b' chooses 'tag-a' or 'tag-b', never 'a')."""
    out, i = [], 0
    while i < len(masked):
        if masked[i] in "'\"":
            e = string_end(src, i)
            val = unquote(src[i:e])
            if val is not None and not CMP_BEFORE_RE.search(masked[:i]) and not CMP_AFTER_RE.match(masked[e:]):
                out.append((i, e, val))
            i = e
            continue
        i += 1
    return out


# ------------------------------------------------------------------------------------------------
# Writing what a call reads, in the form of the place it stands in
# ------------------------------------------------------------------------------------------------
def js_string(s):
    if "'" in s and '"' not in s:
        return '"' + s.replace("\\", "\\\\").replace("\n", "\\n") + '"'
    return "'" + s.replace("\\", "\\\\").replace("'", "\\'").replace("\n", "\\n") + "'"


SLOT_RE = re.compile(r"\{(\w+)\}")


def render(text, slots, how):
    """text with its {slots} put in as the expressions the call gives, written for `how`:
    'js' (a string or a template literal), 'jsx' (JSX text), 'tpl' (inside a template), 'attr'."""
    parts, last = [], 0
    for m in SLOT_RE.finditer(text):
        parts.append(("s", text[last:m.start()]))
        parts.append(("e", slots.get(m.group(1), m.group(1)) if slots is not None else m.group(1)))
        last = m.end()
    parts.append(("s", text[last:]))
    has_expr = any(k == "e" for k, _ in parts)
    if how == "jsx":
        out = []
        for k, v in parts:
            if k == "s":
                # as the screens wrote JSX text: an apostrophe or quote as its entity (react/no-unescaped-entities)
                out.append(v.replace("{", "{'{'}").replace("}", "{'}'}").replace("<", "&lt;").replace(">", "&gt;")
                           .replace("'", "&apos;").replace('"', "&quot;"))
            else:
                out.append("{" + v + "}")
        return "".join(out)
    if how in ("tpl", "js-tpl"):
        out = []
        for k, v in parts:
            out.append(v.replace("\\", "\\\\").replace("`", "\\`").replace("${", "\\${") if k == "s" else "${" + v + "}")
        body = "".join(out)
        return body if how == "tpl" else "`" + body + "`"
    if how == "attr":
        if not has_expr and '"' not in text and "\n" not in text:
            return '"' + text + '"'
        return "{" + render(text, slots, "js") + "}"
    # js
    if not has_expr:
        return js_string(text)
    return render(text, slots, "js-tpl")


def keys_literal(table):
    out = []
    for action, e in table.items():
        name = action if re.fullmatch(r"[A-Za-z_$][\w$]*", action) else js_string(action)
        props = ", ".join("%s: %s" % (k, js_string(str(v))) for k, v in e.items())
        out.append("%s: { %s }" % (name, props))
    return "{ " + ", ".join(out) + " }"


class Inliner:
    """Puts one profile's sheet into the source of the files that read it. One per profile."""

    def __init__(self, sheet, tables=None, wrappers=None):
        self.sheet = sheet
        self._cache = {}
        # tables other files hold, by the name they export: {NAME: (table, {attr: entry})} (table_refs)
        self.tables = tables or {}
        # one-word wrappers over a template tag other files export: {NAME: template} (unwrap)
        self.wrappers = wrappers or {}

    def readers(self, text):
        """{local name: sheet function} imported from the sheet module, and namespace names."""
        names, spaces = {}, []
        for m in IMPORT_RE.finditer(text):
            for part in m.group(1).split(","):
                part = part.strip()
                if not part or part.startswith("type "):
                    continue
                a = re.fullmatch(r"(\w+)(?:\s+as\s+(\w+))?", part)
                if a and a.group(1) in READERS:
                    names[a.group(2) or a.group(1)] = a.group(1)
        for m in IMPORT_NS_RE.finditer(text):
            spaces.append(m.group(1))
        for m in ANY_IMPORT_RE.finditer(text):
            mod = m.group(2).rstrip("/").split("/")[-1]
            for part in m.group(1).split(","):
                a = re.fullmatch(r"(\w+)(?:\s+as\s+(\w+))?", part.strip())
                if a and KEY_HELPERS.get(a.group(1)) == mod:
                    names[a.group(2) or a.group(1)] = a.group(1)
        for h in KEY_HELPERS:
            if re.search(r"^export function %s\b" % h, text, re.M):
                names.setdefault(h, h)
        for m in ALIAS_RE.finditer(text):
            names[m.group(1)] = ("alias", m.group(4), m.group(5))
        return names, spaces

    def file(self, key, text):
        """(variants, marks) for one file's text: variants is a list of texts (one unless a template
        tag names several keys), marks the calls replaced: [{line, fn, tag, keys, resolved}]."""
        if key in self._cache and self._cache[key][0] == text:
            return self._cache[key][1]
        names, spaces = self.readers(text) if self.sheet else ({}, [])
        if self.sheet and any(re.search(r"\btt\b", m.group(1)) for m in IMPORT_RE.finditer(text)):
            text = unspread(text)
            names.setdefault("t", "t")
        self._file_names = names
        text = self.factories(text)
        text = self.tag_maps(text, names)
        text, wrapped = self.unwrap(text, names)
        if wrapped:
            names.setdefault("t", "t")
        if not names and not spaces:
            res = ([text], [])
        else:
            first, marks, n = self.transform(text, names, spaces, 0)
            variants = [first] + [self.transform(text, names, spaces, j)[0] for j in range(1, n)]
            res = (variants, marks)
        self._cache[key] = (text, res)
        return res

    def factories(self, text):
        """A field factory: function field(key, kind, more = {}) whose object reads its words through getters
        over a template tag (get label() { return t(`bbs-field.${key}`); }, and choices mapped the same
        way). Each call with a literal key (field('ack', 'choice', { choices: ['auto', 'off'] })) reads as
        the object it builds, its words the sheet's, in the shape the screen wrote before the sheet:
        { key: 'ack', label: '..', kind: 'choice', choices: [['auto', '..'], ['off', '..']], help: '..' }.
        The getters themselves read as code (no words of their own), so their tag is not read once per
        entry it could name. The text keeps its length in lines."""
        if not self.sheet:
            return text
        for fm in FACTORY_RE.finditer(text):
            name, params = fm.group(1), [x.split(":")[0].split("=")[0].strip() for x in split_parts(fm.group(2))]
            body_end = text.find("\n}", fm.end())
            body = text[fm.end():body_end]
            first = params[0] if params else None
            getters = {g.group(1): g.group(2) for g in GETTER_TPL_RE.finditer(body) if "${%s}" % first in g.group(2)}
            mapped = {g.group(1): (g.group(2), g.group(3)) for g in GETTER_MAP_RE.finditer(body) if "${%s}" % first in g.group(3)}
            if not getters and not mapped:
                continue
            word = self.sheet.text

            def obj(cm):
                args = split_parts(cm.group(1))
                lit = [re.fullmatch(r"'([\w.-]+)'", a.strip()) for a in args]
                if not lit or not lit[0]:
                    return cm.group(0)
                key = lit[0].group(1)
                parts = ["%s: %s" % (params[0], js_string(key))]
                if "label" in getters:
                    parts.append("label: %s" % js_string(word.get(getters["label"].replace("${%s}" % first, key), "")))
                more = ""
                for i, a in enumerate(args[1:], 1):
                    a = a.strip()
                    if a.startswith("{"):
                        more = a[1:-1].strip()
                    elif i < len(params):
                        parts.append("%s: %s" % (params[i], a))
                for prop, (inner, tpl) in mapped.items():
                    cm2 = re.search(r"\b%s:\s*\[([^\]]*)\]" % re.escape(inner), more)
                    if cm2:
                        cs = re.findall(r"'([\w.-]+)'", cm2.group(1))
                        var = re.search(r"\$\{(\w+)\}$", tpl)
                        parts.append("%s: [%s]" % (prop, ", ".join("[%s, %s]" % (js_string(c), js_string(word.get(
                            tpl.replace("${%s}" % first, key).replace("${%s}" % (var.group(1) if var else "c"), c), ""))) for c in cs)))
                        more = (more[:cm2.start()] + more[cm2.end():]).strip(" ,")
                if more:
                    parts.append(more)
                for prop, tpl in getters.items():
                    if prop != "label":
                        parts.append("%s: %s" % (prop, js_string(word.get(tpl.replace("${%s}" % first, key), ""))))
                return "{ %s }" % ", ".join(parts)
            head, tail = text[:body_end], text[body_end:]
            head = head[:fm.end()] + GETTER_TPL_RE.sub(lambda g: g.group(0).replace("t(`%s`)" % g.group(2), first), body)
            head = head[:fm.end()] + GETTER_MAP_RE.sub(lambda g: g.group(0).replace("t(`%s`)" % g.group(3), first), head[fm.end():])
            tail = re.sub(r"(?<![\w$.])%s\(((?:[^()]|\([^()]*\))*)\)" % re.escape(name), obj, tail)
            text = head + tail
        return text

    def tag_maps(self, text, names):
        """A map of tags read through a reader (const LABEL_TAG = { text: 'compose-text-label', .. };
        t(LABEL_TAG[k])) holds words, not tag names: each value reads as its tag's words, as a map of
        words did before the sheet. Only a map every value of which is a sheet text tag, read by a reader
        of the sheet in this file."""
        if not self.sheet or not names:
            return text
        readers = [n for n, v in names.items() if v == "t"]
        if not readers:
            return text
        words = self.sheet.text

        def one(m):
            vals = re.findall(r"""(\w+|'[^']*')\s*:\s*'([^']*)'""", m.group(3))
            if not vals or not all(v in words for _k, v in vals):
                return m.group(0)
            if not re.search(r"(?<![\w$.])(?:%s)\(%s\[" % ("|".join(map(re.escape, readers)), re.escape(m.group(1))), text):
                return m.group(0)
            body = re.sub(r"""((?:\w+|'[^']*')\s*:\s*)'([^']*)'""",
                          lambda g: g.group(1) + (js_string(words[g.group(2)]) if g.group(2) in words else "'%s'" % g.group(2)), m.group(3))
            return m.group(0).replace(m.group(3), body)
        return TAG_MAP_RE.sub(one, text)

    def unwrap(self, text, names):
        """A one-word wrapper over a template tag (const lbl = (key) => t(`set-${key}.label`)), called with a
        literal (lbl('cap')), reads as the call it stands for (t(`set-cap.label`)), so each call draws its
        own entry, where a screen once wrote the words. The file's own wrappers, and those it imports.
        Returns (text, whether any call was put back); the text keeps its length in lines."""
        local = {m.group(1): m.group(3) for m in WRAPPER_RE.finditer(text)}
        imported = {}
        for m in ANY_IMPORT_RE.finditer(text):
            for part in m.group(1).split(","):
                a = re.fullmatch(r"(\w+)(?:\s+as\s+(\w+))?", part.strip())
                if a and a.group(1) in self.wrappers:
                    imported[a.group(2) or a.group(1)] = self.wrappers[a.group(1)]
        wrappers = dict(imported, **local)
        if not wrappers:
            return text, False
        done = [False]

        def call(g):
            tpl = wrappers[g.group(1)]
            done[0] = True
            return "t(`%s`)" % re.sub(r"\$\{\w+\}", lambda _m: g.group(3).replace("`", ""), tpl, count=1)
        rx = re.compile(r"(?<![\w$.])(%s)\((['\"])([\w.-]+)\2\)" % "|".join(map(re.escape, sorted(wrappers, key=len, reverse=True))))
        return rx.sub(call, text), done[0]

    def inner_names(self):
        """The readers a call inside a call's slots goes by: the sheet's own names, and the names the file
        imports them as (import { t as say } from '../sheet': say('ale.unknown') in a slot is a read too)."""
        out = {r: r for r in READERS}
        out.update({k: v for k, v in (getattr(self, "_file_names", None) or {}).items() if v in READERS})
        return out

    def transform(self, text, names, spaces, j):
        m = mask(text)
        pat = r"(?<![\w$])(?:(%s)|(?:%s)\.(%s))\(" % (
            "|".join(map(re.escape, names)) or "(?!)", "|".join(map(re.escape, spaces)) or "(?!)", "|".join(READERS))
        out, marks, pos, most = [], [], 0, 1
        for c in re.finditer(pat, m):
            if c.start() < pos:
                continue
            if c.group(1) and m[:c.start()].endswith(".") and not m[:c.start()].endswith("..."):
                continue  # a method of something else (x.t(...)); a spread (...t(...)) is a call
            fn = names.get(c.group(1)) if c.group(1) else c.group(2)
            if fn is None:
                continue
            if re.search(r"\bfunction\s*$", m[:c.start()]):
                continue  # the helper's own definition
            po = c.end() - 1
            pc = close_of(m, po)
            if pc < 0:
                continue
            args = split_top(m, po + 1, pc)
            start, end = c.start(), pc + 1
            # the place the call stands in
            how = "js"
            b = m[:start].rstrip()
            a = m[end:].lstrip()
            if b.endswith("{") and a.startswith("}") and fn in ("t", "fmt") and not isinstance(fn, tuple):
                before_brace = m[:len(b) - 1]
                if before_brace.endswith("$"):
                    how, start, end = "tpl", len(b) - 2, end + (len(m[end:]) - len(a)) + 1
                elif before_brace.rstrip().endswith("="):
                    how, start, end = "attr", len(b) - 1, end + (len(m[end:]) - len(a)) + 1
                else:
                    how, start, end = "jsx", len(b) - 1, end + (len(m[end:]) - len(a)) + 1
            if isinstance(fn, tuple) or fn in KEY_HELPERS:
                # helper(...).label: one prop of the entry, read where the call stands, as its words
                mem = KEY_MEMBER_RE.match(m, end)
                val = self.key_member(text, m, fn, args, mem.group(1)) if mem else None
                if val is not None:
                    value, slots, mark = val
                    end = mem.end()
                    how = "js"
                    b = m[:start].rstrip()
                    a = m[end:].lstrip()
                    if b.endswith("{") and a.startswith("}"):
                        before_brace = m[:len(b) - 1]
                        if before_brace.endswith("$"):
                            how, start, end = "tpl", len(b) - 2, end + (len(m[end:]) - len(a)) + 1
                        elif before_brace.rstrip().endswith("="):
                            how, start, end = "attr", len(b) - 1, end + (len(m[end:]) - len(a)) + 1
                        else:
                            how, start, end = "jsx", len(b) - 1, end + (len(m[end:]) - len(a)) + 1
                    mark["line"] = text.count("\n", 0, c.start()) + 1
                    marks.append(mark)
                    out.append(text[pos:start])
                    out.append(render(value, slots, how) + "\n" * text.count("\n", start, end))
                    pos = end
                    continue
                # { ...helper(...), run }: the spread and the call give way to the props
                pre = m[:start].rstrip()
                spread = pre.endswith("...") and not pre.endswith("....") and pre[:-3].rstrip()[-1:] in ("{", ",")
                rep, mark = self.key_call(text, m, fn, args, spread)
                if rep is not None and spread:
                    start = len(pre) - 3
                n = 1
                if rep is None:
                    mark["line"] = text.count("\n", 0, c.start()) + 1
                    marks.append(mark)
                    continue  # read as written
            else:
                rep, mark, n = self.call(text, m, fn, args, how, j)
            most = max(most, n)
            mark["line"] = text.count("\n", 0, c.start()) + 1
            marks.append(mark)
            out.append(text[pos:start])
            out.append(rep + "\n" * text.count("\n", start, end))
            pos = end
        out.append(text[pos:])
        res = "".join(out)
        kf = [n for n, f in names.items() if f == "keysOf"]
        if kf:
            # a table held in a local (const k = keysOf('dev'); ... label: k.mark.label!): each read of it is
            # the entry's words, as the screen once wrote them
            local = {lm.group(1): (lm.group(2), {}) for lm in
                     re.finditer(r"\bconst (\w+) = (?:%s)\(\s*'([^']+)'\s*\)" % "|".join(map(re.escape, kf)), text)}
            if local:
                res = self.table_refs(res, local)
        if self.tables:
            res = self.table_refs(res)
        if any(isinstance(f, tuple) for f in names.values()):
            # a table of getters (get send() { return c('send'); }) reads as the table it once was
            res = GETTER_RE.sub(lambda g: "%s%s: %s," % (g.group(1), g.group(2), g.group(3)), res)
        # a getter that returns the words ({ get head() { return 'DTG'; }, cell }) reads as the prop it once was
        res = WORD_GETTER_RE.sub(lambda g: "%s: %s" % (g.group(1), g.group(2)), res)
        return res, marks, most

    def table_refs(self, res, tables=None):
        """Each read of an entry's words through a key table another file exports (INBOX_KEYS.find.key,
        LIST_KEYS.undo.help), or one a local holds (tables), put as those words: JSX text in a child, an
        attribute's value, a string elsewhere."""
        tables = self.tables if tables is None else tables
        rx = re.compile(r"(>\s*)?(=\s*)?(\{\s*)?\b(%s)\.(\w+)\.(key|show|label|help)\b!?(\s*\})?" %
                        "|".join(map(re.escape, sorted(tables, key=len, reverse=True))))

        def word(g):
            table, attrs = tables[g.group(4)]
            v = (self.sheet.keys(table) or {}).get(attrs.get(g.group(5), g.group(5)), {}).get(g.group(6))
            if v is None:
                return g.group(0)
            v = str(v)
            if g.group(3) and g.group(7):
                if g.group(1):  # a JSX child: {X.y.key} -> the words
                    return g.group(1) + render(v, None, "jsx")
                if g.group(2):  # an attribute: title={X.y.label} -> title="the words"
                    return g.group(2) + render(v, None, "attr")
            return (g.group(1) or "") + (g.group(2) or "") + (g.group(3) or "") + js_string(v) + (g.group(7) or "")
        return rx.sub(word, res)

    def slots(self, text, m, span, j=0):
        """{name: expression} of a slots object literal, its expressions inlined in turn; None when the
        slots are not an object literal; and the variants a template tag in them needs."""
        a, b = strip_span(m, *span)
        if not (m[a] == "{" and close_of(m, a) == b - 1):
            return None, 1
        out = {}
        for x, y in split_top(m, a + 1, b - 1):
            x, y = strip_span(m, x, y)
            seg_m, seg_t = m[x:y], text[x:y]
            k = re.match(r"([A-Za-z_$][\w$]*)\s*:", seg_m)
            q = re.match(r"(['\"])((?:(?!\1).)*)\1\s*:", seg_t)
            if k:
                out[k.group(1)] = seg_t[k.end():].strip()
            elif q:
                out[q.group(2)] = seg_t[q.end():].strip()
            elif re.fullmatch(r"[A-Za-z_$][\w$]*", seg_m.strip()):
                out[seg_m.strip()] = seg_m.strip()
        most = 1
        for k, v in out.items():
            # a template tag inside a slot (t('a', { w: t(`b-${s}`) })) names several keys: variant j reads
            # the j-th, as at the top level, and the call reports how many there are
            _v, _marks, n = self.transform(v, self.inner_names(), [], 0)
            v2 = _v if n <= 1 else self.transform(v, self.inner_names(), [], min(j, n - 1))[0]
            most = max(most, n)
            out[k] = re.sub(r"\s*\n\s*", " ", v2)
        return out, most

    def call(self, text, m, fn, args, how, j):
        """(replacement, mark, variants needed) for one call."""
        if not args:
            return "''" if how == "js" else "", {"fn": fn, "tag": "", "keys": [], "resolved": False}, 1
        a0 = strip_span(m, *args[0])
        tag_src = text[a0[0]:a0[1]]
        if fn == "layoutOf":
            name = unquote(tag_src)
            keys = [name] if name in self.sheet.sections["layout"] else []
            return "[]", {"fn": fn, "tag": tag_src, "keys": keys, "resolved": bool(keys)}, 1
        if fn == "keysOf":
            name = unquote(tag_src)
            table = self.sheet.keys(name) if name is not None else None
            if table is None:
                return "{}", {"fn": fn, "tag": tag_src, "keys": [], "resolved": False}, 1
            return keys_literal(table), {"fn": fn, "tag": tag_src, "keys": [name], "resolved": True}, 1
        section = self.sheet.sections["text" if fn == "t" else "formats"]
        slots, sv = self.slots(text, m, args[1], j) if len(args) > 1 else ({}, 1)
        name = unquote(tag_src)
        if name is not None:
            if name not in section:
                return self.keep(text, a0, how, tag_src), {"fn": fn, "tag": name, "keys": [], "resolved": False}, 1
            return render(section[name], slots, how), {"fn": fn, "tag": name, "keys": [name], "resolved": True}, sv
        rx = template_pattern(tag_src)
        if rx is not None:
            keys = sorted(k for k in section if rx.match(k))
            if not keys:
                return self.keep(text, a0, how, tag_src), {"fn": fn, "tag": tag_src, "keys": [], "resolved": False}, 1
            k = keys[min(j, len(keys) - 1)]
            return render(section[k], slots, how), {"fn": fn, "tag": tag_src, "keys": keys, "resolved": True}, max(len(keys), sv)
        # an expression: each literal in it that names a key (a choice, not a compared value) is replaced
        # by that key's words
        sub_m = m[a0[0]:a0[1]]
        pieces, last, keys = [], 0, []
        for i, e, val in choice_literals(tag_src, sub_m):
            if val in section:
                keys.append(val)
                pieces.append(tag_src[last:i])
                pieces.append(render(section[val], slots, "js"))
                last = e
        pieces.append(tag_src[last:])
        expr = "".join(pieces)
        mark = {"fn": fn, "tag": re.sub(r"\s+", " ", tag_src), "keys": keys, "resolved": bool(keys)}
        if how == "jsx" or how == "attr":
            return "{" + expr + "}", mark, 1
        if how == "tpl":
            return "${" + expr + "}", mark, 1
        return expr, mark, 1

    def key_props(self, table, name, slots):
        """An action's words as the props a screen once wrote, in its order: [(prop, source text)] for
        key, show (when the entry has one), label and help. None when the sheet has no such entry."""
        e = (self.sheet.keys(table) or {}).get(name)
        if e is None or "key" not in e:
            return None
        props = [("key", js_string(e["key"]))]
        if e.get("show"):
            props.append(("show", js_string(e["show"])))
        props.append(("label", render(e.get("label", ""), slots, "js")))
        props.append(("help", render(e.get("help", ""), slots, "js")))
        return props

    def key_entry(self, table, name, slots, extra):
        """An action's words as the object literal a screen once wrote: key, show, label, help, then the
        props the call adds (`extra`: [source text of each prop]). None when the sheet has no entry."""
        props = self.key_props(table, name, slots)
        if props is None:
            return None
        return "{ " + ", ".join(["%s: %s" % p for p in props] + extra) + " }"

    def chosen_props(self, table, name_src, sub_m, slots, text=""):
        """A name chosen by an expression (panel ? 'close' : 'back'): each prop's value is that
        expression with every literal naming an entry put as that entry's value, as a screen once wrote
        `label: panel ? 'Close' : 'Back'`. A prop every choice gives the same value is that value; one
        some choice lacks (show) takes undefined there. ([(prop, text)], names found) or (None, [])."""
        spans, found = [], []
        rx = template_pattern(name_src)
        if rx is not None:
            # a template name (`tape-${mode}`): each entry it names, looked up by the part that varies, as
            # a screen once wrote { load: 'Load', open: 'Open' }[mode]
            # an entry the file names by its own literal has a call of its own, so it is not one of these
            names = [k for k in (self.sheet.keys(table) or {}) if rx.match(k) and "'%s'" % k not in text]
            ents = [(rx.match(k).group(1), dict(self.key_props(table, k, slots) or [])) for k in names]
            ents = [(v, d) for v, d in ents if d]
            if not ents:
                return None, []
            expr = re.sub(r"\s+", " ", re.search(r"\$\{([^{}]*)\}", name_src).group(1)).strip()
            out = []
            for k in ("key", "show", "label", "help"):
                vals = [d.get(k, "undefined") for _, d in ents]
                if not any(k in d for _, d in ents):
                    continue
                if len(set(vals)) == 1:
                    out.append((k, vals[0]))
                else:
                    pairs = ", ".join("%s: %s" % (v if re.fullmatch(r"[A-Za-z_$][\w$]*", v) else js_string(v), x)
                                      for (v, _), x in zip(ents, vals))
                    out.append((k, "{ %s }[%s]" % (pairs, expr)))
            return out, [n for n in names]
        for i, e, val in choice_literals(name_src, sub_m):
            props = self.key_props(table, val, slots)
            if props is not None:
                spans.append((i, e, dict(props)))
                found.append(val)
        if not found:
            return None, []
        order = []
        for _, _, d in spans:
            for k in d:
                if k not in order:
                    order.append(k)
        out = []
        for k in ("key", "show", "label", "help"):
            if k not in order:
                continue
            vals = [d.get(k, "undefined") for _, _, d in spans]
            if len(set(vals)) == 1:
                out.append((k, vals[0]))
                continue
            pieces, last = [], 0
            for (a, b, _), v in zip(spans, vals):
                pieces.append(name_src[last:a])
                pieces.append(v)
                last = b
            pieces.append(name_src[last:])
            out.append((k, re.sub(r"\s+", " ", "".join(pieces)).strip()))
        return out, found

    def inline(self, src):
        """Source text with the sheet's readers in it read in turn, on one line."""
        out, _marks, _n = self.transform(src, self.inner_names(), [], 0)
        return re.sub(r"\s*\n\s*", " ", out)

    def obj_props(self, text, m, span):
        """The props of an object literal argument as source texts; a non-literal is spread."""
        a, b = strip_span(m, *span)
        if a < b and m[a] == "{" and close_of(m, a) == b - 1:
            return [self.inline(text[x:y].strip()) for x, y in split_top(m, a + 1, b - 1)]
        return ["..." + self.inline(text[a:b])] if a < b else []

    def key_member(self, text, m, fn, args, prop):
        """(value, slots, mark) for one prop read off a key-table helper's call (keyWords('t', 'n').key,
        keyDef('t', 'n', slots).label): the entry's value, its {slots} the call's. None when the name is
        not a literal, or the sheet has no such entry or prop."""
        src = lambda k: text[slice(*strip_span(m, *args[k]))] if len(args) > k else None
        if isinstance(fn, tuple):  # an alias: c(name, flags) for helper(table, name, flags)
            _, helper, table = fn
            name_k, slots_k = 0, None
        else:
            helper = fn
            table = unquote(src(0) or "")
            name_k, slots_k = 1, {"act": 4, "sheetKey": None}.get(helper, 2)
        if helper == "keyTable" or table is None or len(args) <= name_k:
            return None
        name = unquote(src(name_k) or "")
        e = (self.sheet.keys(table) or {}).get(name) if name is not None else None
        if e is None or "key" not in e or not isinstance(e.get(prop), str):
            return None
        slots = self.slots(text, m, args[slots_k])[0] if slots_k is not None and len(args) > slots_k else {}
        mark = {"fn": helper, "tag": "%s.%s" % (table, name), "keys": [table], "names": [name], "resolved": True}
        return e[prop], slots or {}, mark

    def key_call(self, text, m, fn, args, spread=False):
        """(replacement, mark) for a key-table helper's call. spread: the call is spread into an object
        literal ({ ...keyDef('t', 'n'), run }), and the replacement is the props alone."""
        src = lambda k: text[slice(*strip_span(m, *args[k]))] if len(args) > k else None
        if isinstance(fn, tuple):  # an alias: c(name, flags) for helper(table, name, flags)
            _, helper, table = fn
            name_k, extra_k, slots_k, run_k = 0, 1, None, None
        else:
            helper = fn
            table = unquote(src(0) or "")
            name_k, extra_k, slots_k, run_k = 1, None, 2, None
            if helper == "act":
                run_k, extra_k, slots_k = 2, 3, 4
            elif helper == "sheetKey":
                extra_k, slots_k = 2, None
        mark = {"fn": helper, "tag": table or "", "keys": [], "resolved": False}
        if table is None or self.sheet.keys(table) is None:
            return None, mark
        if helper == "keyTable":
            if len(args) < 2:
                return None, mark
            a, b = strip_span(m, *args[1])
            if not (m[a] == "{" and close_of(m, a) == b - 1):
                return None, mark
            out = []
            for x, y in split_top(m, a + 1, b - 1):
                x, y = strip_span(m, x, y)
                k = re.match(r"([A-Za-z_$][\w$]*)\s*:", m[x:y])
                if not k:
                    return None, mark
                fl = self.obj_props(text, m, (x + k.end(), y))
                ent = self.key_entry(table, k.group(1), {}, fl)
                if ent is None:
                    return None, mark
                out.append("%s: %s" % (k.group(1), ent))
            mark.update(keys=[table], names=[x.split(":", 1)[0] for x in out], resolved=True)
            return "{ " + ", ".join(out) + " }", mark
        slots = self.slots(text, m, args[slots_k])[0] if slots_k is not None and len(args) > slots_k else {}
        if slots is None:
            slots = {}
        extra = []
        if run_k is not None and len(args) > run_k:
            extra.append("run: " + self.inline(src(run_k)))
        if extra_k is not None and len(args) > extra_k:
            extra += self.obj_props(text, m, args[extra_k])
        if len(args) <= name_k:
            return None, mark
        a0 = strip_span(m, *args[name_k])
        name_src = text[a0[0]:a0[1]]
        name = unquote(name_src)
        if name is not None:
            props = self.key_props(table, name, slots)
            if props is None:
                return None, mark
            mark.update(tag="%s.%s" % (table, name), keys=[table], names=[name], resolved=True)
        else:
            # a name chosen by an expression (cond ? 'a' : 'b'): one object, each prop a choice
            props, found = self.chosen_props(table, name_src, m[a0[0]:a0[1]], slots, text)
            if props is None:
                return None, mark
            mark.update(tag="%s.%s" % (table, re.sub(r"\s+", " ", name_src)), keys=[table], names=found, resolved=True)
        body = ", ".join(["%s: %s" % p for p in props] + extra)
        # spread into an object literal ({ ...keyDef('t', 'n'), run }): the props as the screen once wrote them
        return (body if spread else "{ " + body + " }"), mark

    @staticmethod
    def keep(text, span, how, tag_src):
        """A tag the sheet has no entry for: the call reads as its tag, where the call stood."""
        if how == "jsx" or how == "attr":
            return "{" + tag_src + "}"
        if how == "tpl":
            return "${" + tag_src + "}"
        return tag_src


class Source:
    """The UI source of one profile: each file's text with the sheet put in (see the module doc).
    profile None reads the files as they are."""

    def __init__(self, src_dir, profile):
        self.src_dir = src_dir
        self.profile = profile
        self.sheet = load(src_dir, profile)
        self._raw = {}
        self.inliner = Inliner(self.sheet, self.exported_tables(), self.exported_wrappers()) if self.sheet else None

    def ui_files(self):
        out = []
        for root, dirs, names in os.walk(self.src_dir):
            dirs.sort()
            for n in sorted(names):
                if n.endswith((".ts", ".tsx")) and ".test." not in n:
                    out.append(os.path.relpath(os.path.join(root, n), self.src_dir).replace(os.sep, "/"))
        return out

    def exported_wrappers(self):
        """{NAME: template} of every exported one-word wrapper over a template tag (Inliner.unwrap)."""
        out = {}
        for rel in self.ui_files():
            for m in WRAPPER_RE.finditer(self.raw(rel) or ""):
                if m.group(0).startswith("export "):
                    out[m.group(1)] = m.group(3)
        return out

    def exported_tables(self):
        """The key tables a file exports for others to read: {NAME: (table, {attr: entry})}, from
        `export const NAME = keyTable('table', {...})` and from a table of getters over a one-table alias
        (`get send() { return c('send'); }` with const c = (n) => sheetKey('compose', n))."""
        out = {}
        for root, dirs, names in os.walk(self.src_dir):
            dirs.sort()
            for n in sorted(names):
                if not n.endswith((".ts", ".tsx")) or ".test." in n:
                    continue
                rel = os.path.relpath(os.path.join(root, n), self.src_dir).replace(os.sep, "/")
                text = self.raw(rel) or ""
                for m in re.finditer(r"export const (\w+) = keyTable\(\s*'([^']+)'", text):
                    out[m.group(1)] = (m.group(2), {})
                for am in ALIAS_RE.finditer(text):
                    for tm in re.finditer(r"export const (\w+) = \{((?:\s*get \w+\(\) \{ return %s\('\w+'[^\n]*\n)+)" %
                                          re.escape(am.group(1)), text):
                        attrs = dict(re.findall(r"get (\w+)\(\) \{ return %s\('(\w+)'" % re.escape(am.group(1)), tm.group(2)))
                        out[tm.group(1)] = (am.group(5), attrs)
        return out

    def raw(self, rel):
        if rel not in self._raw:
            p = os.path.join(self.src_dir, rel)
            self._raw[rel] = read(p) if os.path.isfile(p) else None
        return self._raw[rel]

    def variants(self, rel, text=None):
        text = self.raw(rel) if text is None else text
        if text is None:
            return []
        if not self.inliner:
            return [text]
        return self.inliner.file(rel, text)[0]

    def text(self, rel, text=None):
        v = self.variants(rel, text)
        return v[0] if v else None

    def marks(self, rel, text=None):
        text = self.raw(rel) if text is None else text
        if text is None or not self.inliner:
            return []
        return self.inliner.file(rel, text)[1]

    def mark_lines(self, rel):
        return {mk["line"] for mk in self.marks(rel)}

    def sheet_files(self):
        return list(self.sheet.files) if self.sheet else []


# ------------------------------------------------------------------------------------------------
# The frame's screen table and F-key bar (src/screens.ts)
# ------------------------------------------------------------------------------------------------
def objects(text):
    """Object literals of text with their top-level props: [(open, close, {name: (value_text, offset)})]."""
    m = mask(text)
    out = []
    for i, c in enumerate(m):
        if c != "{":
            continue
        e = close_of(m, i)
        if e < 0:
            continue
        props = {}
        for x, y in split_top(m, i + 1, e):
            x, y = strip_span(m, x, y)
            k = re.match(r"([A-Za-z_$][\w$]*)\s*:", m[x:y])
            if k:
                props[k.group(1)] = (text[x + k.end():y].strip(), x)
            elif re.fullmatch(r"[A-Za-z_$][\w$]*", m[x:y]):
                props[m[x:y]] = (None, x)
        out.append((i, e, props))
    return out


def literal_alts(v):
    """The literal value of a prop, or the two literal sides of a ternary, or None."""
    if v is None:
        return None
    u = unquote(v)
    if u is not None:
        return [u]
    alts = re.findall(r"[?:]\s*('(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\")", v)
    vals = [unquote(x) for x in alts]
    if "?" in v and len(vals) == 2 and all(x is not None for x in vals):
        return vals
    return None


def screens_table(text, sheet):
    """Every screen definition in screens.ts: [{id, layer, label, help, key, fkey, rail, line, where,
    label_from}]. where: SCREENS, DEV_CONFIRM or FIRST_RUN_DEF (the declaration that holds it). A value
    written in the row is read from the row; one the row does not write is read from the sheet (text
    screen-<id> and screen-<id>.help, key table "screens", layout "rail")."""
    if text is None:
        return []
    decls = [(mm.start(), mm.group(1)) for mm in re.finditer(r"^(?:export )?const (\w+)", text, re.M)]
    rows = []
    for o, e, props in objects(text):
        if "id" not in props or "layer" not in props:
            continue
        sid = (literal_alts(props["id"][0]) or [None])[0]
        if sid is None:
            continue
        where = ""
        for at, name in decls:
            if at < o:
                where = name
        if where not in ("SCREENS", "DEV_CONFIRM", "FIRST_RUN_DEF"):
            continue
        lit = lambda k: (literal_alts(props[k][0]) or [None])[0] if k in props else None
        row = {"id": sid, "layer": lit("layer"), "line": text.count("\n", 0, props["id"][1]) + 1, "where": where}
        row["label"], row["help"] = lit("label"), lit("help")
        row["label_from"] = "source" if row["label"] is not None else "sheet"
        row["key"], row["fkey"] = lit("key"), lit("fkey")
        row["rail"] = props["rail"][0].strip() == "true" if "rail" in props and props["rail"][0] else None
        row["help_line"] = text.count("\n", 0, props["help"][1]) + 1 if "help" in props else row["line"]
        if sheet:
            tx = sheet.text
            if row["label"] is None:
                row["label"] = tx.get("screen-%s" % sid)
            if row["help"] is None:
                row["help"] = tx.get("screen-%s.help" % sid)
            ks = (sheet.keys("screens") or {}).get(sid, {})
            if "key" not in props:
                row["key"] = ks.get("key")
            if "fkey" not in props:
                row["fkey"] = ks.get("fkey")
            if row["rail"] is None:
                row["rail"] = sid in (sheet.layout("rail") or [])
        row["rail"] = bool(row["rail"])
        rows.append(row)
    rows.sort(key=lambda r: r["line"])
    return rows


def fkey_bar(text, sheet):
    """The F-key bar of screens.ts, in bar order: [{fkey, layer, labels, helps, line}]. labels and helps
    hold one value, or two for F8 (the Operate layer's, then Station setup's). Read from fkeyBar()'s own
    literals (before the sheet) or from FKEY_ACTIONS and the sheet's key table "fkeys"."""
    if text is None:
        return []
    out = []
    m = re.search(r"const FKEY_ACTIONS\b", text)
    if m and sheet:
        table = sheet.keys("fkeys") or {}
        st = text.index("[", text.index("=", m.end()))
        en = close_of(mask(text), st)
        for o, e, props in objects(text):
            if not (st < o < en) or "action" not in props:
                continue
            action = (literal_alts(props["action"][0]) or [None])[0]
            layer = (literal_alts(props["layer"][0]) or [None])[0] if "layer" in props else None
            ln = text.count("\n", 0, o) + 1
            if action == "layer":
                ents = [table.get("layer-station", {}), table.get("layer-operate", {})]
            else:
                ents = [table.get(action, {})]
            out.append({"fkey": ents[0].get("key"), "layer": layer, "labels": [x.get("label") for x in ents],
                        "helps": [x.get("help") for x in ents], "line": ln, "action": action})
        return out
    fm = re.search(r"export function fkeyBar\(", text)
    if not fm:
        return []
    mk = mask(text)
    st = mk.index("{", text.index(")", fm.end()))
    en = close_of(mk, st)
    for o, e, props in objects(text):
        if not (st < o < en) or "fkey" not in props or "label" not in props:
            continue
        fk = (literal_alts(props["fkey"][0]) or [None])[0]
        if not fk:
            continue
        out.append({"fkey": fk, "layer": (literal_alts(props["layer"][0]) or [None])[0] if "layer" in props else None,
                    "labels": literal_alts(props["label"][0]) or [None],
                    "helps": literal_alts(props["help"][0]) or [None] if "help" in props else [None],
                    "line": text.count("\n", 0, o) + 1, "action": None,
                    "label_line": text.count("\n", 0, props["label"][1]) + 1,
                    "help_line": text.count("\n", 0, props["help"][1]) + 1 if "help" in props else None})
    return out


# ------------------------------------------------------------------------------------------------
# One run per profile
# ------------------------------------------------------------------------------------------------
def profile_line(names, same):
    if names == [None]:
        return "Sheet: none in this tree; the audit read the source only."
    if same:
        return "Sheet profiles read: %s; each gives these findings." % ", ".join(names)
    return "Sheet profiles read: %s; they differ, so each profile's findings follow in turn." % ", ".join(names)


def combine(names, results, insert_after=1):
    """One output from one run per profile. results: {profile: (md, data)}; data a dict. When every
    profile gives the same md and data, the output is that one, naming every profile read; otherwise it
    is the first profile's, then each other profile's whole md under a heading of its own, and its data
    under data["by_profile"]. insert_after: the line of the md after which the profile line goes."""
    first = names[0]
    md0, d0 = results[first]
    same = all(results[p] == results[first] for p in names[1:])
    lines = md0.split("\n")
    lines[insert_after:insert_after] = ["", profile_line(names, same)]
    md = "\n".join(lines)
    data = dict(d0)
    data["profiles"] = [p for p in names if p]
    if not same:
        data["by_profile"] = {}
        for p in names[1:]:
            mdp, dp = results[p]
            md += "\n---\n\n# Profile %s\n\n" % p + mdp
            data["by_profile"][p] = dp
    return md, data


FULL_OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "local", "ui-audit")


def full_dir(full_out, out, default_out):
    """Where the full file goes: --full-out when given; else local/ui-audit when the tracked files go to their usual
    place; else beside them, so a run into a scratch --out leaves no mark in the repository."""
    if full_out:
        return full_out
    return FULL_OUT if os.path.abspath(str(out)) == os.path.abspath(str(default_out)) else str(out)


def split_full(data, drop):
    """(tracked, full): tracked is data with the per-string, per-element detail taken out, full is data whole.
    drop maps a key to None (remove it) or to a function giving what stays in its place; it applies to the
    top level and to each data["by_profile"][profile]. The tracked file keeps the findings and the counts;
    the whole is written to local/ui-audit/<name>.full.json (untracked) by write_full."""
    import copy

    def strip(d):
        d = dict(d)
        for k, fn in drop.items():
            if k in d:
                if fn is None:
                    del d[k]
                else:
                    d[k] = fn(d[k])
        return d
    tracked = strip(data)
    if "by_profile" in data:
        tracked["by_profile"] = {p: strip(v) for p, v in data["by_profile"].items()}
    return tracked, copy.deepcopy(data)


def write_full(full_out, name, full, **dump):
    """Write <full_out>/<name>.full.json, the whole output the tracked JSON was cut from."""
    full_out = os.path.abspath(full_out)
    os.makedirs(full_out, exist_ok=True)
    p = os.path.join(full_out, name + ".full.json")
    with open(p, "w", encoding="utf-8") as f:
        f.write(json.dumps(full, ensure_ascii=False, **dump) + "\n")
    return p
