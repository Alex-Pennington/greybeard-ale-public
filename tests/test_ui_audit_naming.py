#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""tools/ui_audit/naming.py: runs on made-up UI source, flags what it should, and is deterministic.

  python3 -I tests/test_ui_audit_naming.py
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SCRIPT = os.path.join(REPO, "tools", "ui_audit", "naming.py")
TMP = os.path.join(REPO, ".tmp")
sys.path.insert(0, os.path.join(REPO, "tools", "ui_audit"))
import sheet as sheetmod  # noqa: E402  (the sheet put back where the code reads it, as the audit reads it)
from untag import untag  # noqa: E402

SCREENS_TS = """export const SCREENS = [
  { id: 'MSG-OUTBOX', label: 'Waiting to send (OUTBOX)', key: 'o', fkey: 'F5', layer: 'operate', help: 'Messages waiting to go.' },
  { id: 'RESENDS', label: 'Parts asked for again (RESENDS)', key: 'e', fkey: 'F11', layer: 'station', help: 'Parts.' },
];
export function fkeyBar(layer) {
  const keys = [
    { fkey: 'F5', label: 'Waiting to send', layer: 'both', help: 'x' },
    { fkey: 'F11', label: 'Resends', layer: 'station', help: 'x' },
  ];
  return keys;
}
"""
SETTINGS_TSX = """export function Settings() {
  const emconOn = true; const bbsOn = true;
  return (<section>
    <h1 className={css.h1}>Settings (SETTINGS)</h1>
    <p>Radio silence (EMCON): <b>{emconOn ? 'ON' : 'off'}</b></p>
    <p>Machine mode: {bbsOn ? 'yes' : 'no'} and {bbsOn ? 'Y' : 'N'}</p>
  </section>);
}
"""

# The same screens, converted to the sheet (docs/ui-review/PLAN.md, Phase 0): screens.ts reads its labels,
# help, keys and rail from sheets/<profile>/frame.json, and Settings.tsx draws its words with t().
SHEET_SCREENS_TS = """import { keysOf, layoutOf, t } from './sheet';
function fromSheet(b) {
  return {
    id: b.id, layer: b.layer,
    get label() { return t(`screen-${b.id}`); },
    get help() { return t(`screen-${b.id}.help`); },
    get key() { return keysOf('screens')[b.id]?.key; },
    get fkey() { return keysOf('screens')[b.id]?.fkey; },
    get rail() { return layoutOf('rail').includes(b.id); },
  };
}
export const SCREENS = ([
  { id: 'MSG-OUTBOX', layer: 'operate' },
  { id: 'RESENDS', layer: 'station' },
]).map(fromSheet);
const FKEY_ACTIONS = [
  { action: 'outbox', layer: 'both' },
  { action: 'resends', layer: 'station' },
];
export function fkeyBar(layer) {
  const table = keysOf('fkeys');
  return FKEY_ACTIONS.map((k) => table[k.action]);
}
"""
SHEET_SETTINGS_TSX = """import { t } from '../sheet';
export function Settings() {
  const emconOn = true; const bbsOn = true;
  return (<section>
    <h1 className={css.h1}>{t('settings-title')}</h1>
    <p>{t('settings-emcon')} <b>{emconOn ? 'ON' : 'off'}</b></p>
    <p>{t('settings-bbs')} {bbsOn ? 'yes' : 'no'} and {bbsOn ? 'Y' : 'N'}</p>
  </section>);
}
"""
SHEET_TS = "export const PROFILES = ['classic', 'new'] as const;\n"
FRAME_JSON = {
    "formats": {},
    "keys": {
        "fkeys": {"outbox": {"help": "x", "key": "F5", "label": "Waiting to send"},
                  "resends": {"help": "x", "key": "F11", "label": "Resends"}},
        "screens": {"MSG-OUTBOX": {"fkey": "F5", "key": "o"}, "RESENDS": {"fkey": "F11", "key": "e"}},
    },
    "layout": {"rail": ["MSG-OUTBOX", "RESENDS"]},
    "look": {},
    "text": {
        "screen-MSG-OUTBOX": "Waiting to send (OUTBOX)", "screen-MSG-OUTBOX.help": "Messages waiting to go.",
        "screen-RESENDS": "Parts asked for again (RESENDS)", "screen-RESENDS.help": "Parts.",
        "settings-bbs": "Machine mode:", "settings-emcon": "Radio silence (EMCON):", "settings-title": "Settings (SETTINGS)",
    },
}


def write_sheet_tree(root, new_text=None):
    """A gale-web tree converted to the sheet: root/src and root/sheets/{classic,new}/frame.json."""
    src = os.path.join(root, "src")
    os.makedirs(os.path.join(src, "screens"))
    for rel, text in (("screens.ts", SHEET_SCREENS_TS), ("sheet.ts", SHEET_TS), ("screens/Settings.tsx", SHEET_SETTINGS_TSX)):
        with open(os.path.join(src, rel), "w") as f:
            f.write(text)
    for prof in ("classic", "new"):
        d = os.path.join(root, "sheets", prof)
        os.makedirs(d)
        sheet = json.loads(json.dumps(FRAME_JSON))
        if prof == "new" and new_text:
            sheet["text"].update(new_text)
        with open(os.path.join(d, "frame.json"), "w") as f:
            json.dump(sheet, f, indent=2, sort_keys=True)
    return src


def findings(out):
    """naming.json's findings with line anchors and the profile list taken out. A word screens.ts reads
    from the sheet is cited at its sheet line, so a citation's file is taken out with its line."""
    with open(os.path.join(out, "naming.full.json")) as f:
        d = json.load(f)
    d.pop("profiles", None)
    d.pop("by_profile", None)
    return json.loads(re.sub(r'"line": \d+', '"line": 0', re.sub(r'apps/gale-web/[\w./-]+\.(?:tsx?|json):\d+', "(cited)", json.dumps(d))))


def cites(d):
    """Every (file:line, string) naming.json cites: feature and polysemy hits, menu labels, and what a
    screen-name row found."""
    for f in d["features"]:
        for n in f["names"]:
            for h in n["hits"]:
                yield h["where"], h["text"]
    for p in d["polysemy"]:
        for s_ in p["senses"]:
            for h in s_["hits"]:
                yield h["where"], h["text"]
    for r in d["screen_names"]:
        yield r["menu_at"], r["menu_label"]
        if r["found_at"]:
            yield r["found_at"], r["found"]
    for v in d["values"]["sites"]:
        yield "%s:%d" % (v["file"], v["line"]), v["snippet"] if v["how"] == "wording" else ""


def first_chars(text):
    """A string's first characters as the source holds them: its first literal run, before a slot (~)
    or between a heading's alternatives (|), up to 12 characters; "" when it is all slots."""
    runs = [x.strip() for x in re.split(r"[~|]", text) if x.strip()]
    return runs[0][:12] if runs else ""


def misplaced(src, out):
    """The citations of naming.json in out whose line does not hold the string's first characters. A
    source line is read as the audit reads it, with the sheet's words put back where the code reads
    them (tools/ui_audit/sheet.py keeps the line of each call); a sheet line is read as written."""
    with open(os.path.join(out, "naming.full.json")) as f:
        d = json.load(f)
    names = sheetmod.profiles(src)
    runs = [(names[0], d)] + [(p, dp) for p, dp in d.get("by_profile", {}).items()]
    web = os.path.dirname(os.path.abspath(src))
    bad = []
    for prof, dd in runs:
        S = sheetmod.Source(src, prof)
        cache = {}
        for where, text in cites(dd):
            probe = first_chars(text)
            if not probe:
                continue
            path, ln = where.rsplit(":", 1)
            if path not in cache:
                if path.startswith("apps/gale-web/src/"):
                    cache[path] = [untag(v).split("\n") for v in S.variants(path[len("apps/gale-web/src/"):])]
                else:
                    with open(os.path.join(web, path[len("apps/gale-web/"):]), encoding="utf-8") as f:
                        cache[path] = [f.read().split("\n")]
            ln = int(ln)
            if not any(ln <= len(v) and probe in v[ln - 1] for v in cache[path]):
                bad.append("%s: %r" % (where, text[:60]))
    return sorted(set(bad))


def run(src, out, *extra):
    return subprocess.run([sys.executable, "-I", SCRIPT, "--src", src, "--out", out, *extra],
                          capture_output=True, text=True)


class NamingAudit(unittest.TestCase):
    def setUp(self):
        os.makedirs(TMP, exist_ok=True)
        self.root = tempfile.mkdtemp(dir=TMP)
        self.src = os.path.join(self.root, "src")
        os.makedirs(os.path.join(self.src, "screens"))
        with open(os.path.join(self.src, "screens.ts"), "w") as f:
            f.write(SCREENS_TS)
        with open(os.path.join(self.src, "screens", "Settings.tsx"), "w") as f:
            f.write(SETTINGS_TSX)

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def test_runs_and_flags(self):
        out = os.path.join(self.root, "out")
        r = run(self.src, out)
        self.assertEqual(r.returncode, 0, r.stderr)
        md = open(os.path.join(out, "naming.md")).read()
        # the F-key label differs from the menu label
        self.assertIn("F-key bar label differs", md)
        self.assertIn("Resends", md)
        # three spellings of yes/no or on/off in the source
        for sp in ("ON / off", "yes / no", "Y / N"):
            self.assertIn(sp, md)

    def test_deterministic(self):
        a, b = os.path.join(self.root, "a"), os.path.join(self.root, "b")
        self.assertEqual(run(self.src, a).returncode, 0)
        self.assertEqual(run(self.src, b).returncode, 0)
        for n in ("naming.md", "naming.json"):
            self.assertEqual(open(os.path.join(a, n)).read(), open(os.path.join(b, n)).read(), n)

    def test_check_flags_stale(self):
        out = os.path.join(self.root, "out")
        run(self.src, out)
        self.assertEqual(run(self.src, out, "--check").returncode, 0)
        with open(os.path.join(self.src, "screens", "Settings.tsx"), "a") as f:
            f.write("const z = x ? 'enabled' : 'disabled';\n")
        self.assertEqual(run(self.src, out, "--check").returncode, 1)

    def test_sheet_tree_gives_the_findings_of_the_literal_tree(self):
        """Converted to the sheet, the same screens give the same findings: only line anchors move."""
        lit, sh = os.path.join(self.root, "lit"), os.path.join(self.root, "sh")
        self.assertEqual(run(self.src, lit).returncode, 0)
        src = write_sheet_tree(os.path.join(self.root, "tree"))
        r = run(src, sh)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(findings(lit), findings(sh))
        md = open(os.path.join(sh, "naming.md")).read()
        self.assertIn("Sheet profiles read: classic, new; each gives these findings.", md)
        self.assertIn("F-key bar label differs", md)
        with open(os.path.join(sh, "naming.json")) as f:
            self.assertEqual(json.load(f)["profiles"], ["classic", "new"])
        with open(os.path.join(lit, "naming.json")) as f:
            self.assertEqual(json.load(f)["profiles"], [])  # no sheet in the tree: the source only

    def test_profiles_that_differ_are_reported_each(self):
        src = write_sheet_tree(os.path.join(self.root, "tree"), new_text={"screen-RESENDS": "Resends (RESENDS)"})
        out = os.path.join(self.root, "out")
        self.assertEqual(run(src, out).returncode, 0)
        md = open(os.path.join(out, "naming.md")).read()
        self.assertIn("they differ, so each profile's findings follow in turn", md)
        self.assertIn("# Profile new", md)
        with open(os.path.join(out, "naming.full.json")) as f:
            d = json.load(f)
        self.assertIn("new", d["by_profile"])
        self.assertNotEqual(d["screen_names"], d["by_profile"]["new"]["screen_names"])

    def test_mixed_spellings_compare_the_words(self):
        """A spelling and itself with a parenthesised note are one spelling; different words are two."""
        sys.path.insert(0, os.path.join(REPO, "tools", "ui_audit"))
        import naming
        self.assertEqual(naming.spelling_words("ON / OFF (in a button label)"), naming.spelling_words("ON / OFF"))
        self.assertEqual(naming.spelling_words("yes (noted; sent uncompressed) / no"), "yes / no")
        self.assertNotEqual(naming.spelling_words("ON / off (mixed case in one value)"), naming.spelling_words("ON / OFF"))
        self.assertNotEqual(naming.spelling_words("auto QSL / off (choice)"), naming.spelling_words("ON / OFF"))

    def test_cited_line_holds_the_string(self):
        """A quote that does not close on its line (an apostrophe in JSX text) moves no later citation."""
        with open(os.path.join(self.src, "screens", "Settings.tsx"), "w") as f:
            f.write(SETTINGS_TSX.replace("<section>", "<section>\n    <p>It can't be read here.</p>\n    <p>Nor can't this.</p>"))
        out = os.path.join(self.root, "out")
        self.assertEqual(run(self.src, out).returncode, 0)
        self.assertEqual(misplaced(self.src, out), [])
        with open(os.path.join(out, "naming.full.json")) as f:
            d = json.load(f)
        rs = [h["where"] for f in d["features"] if f["id"] == "radio-silence" for n in f["names"] for h in n["hits"]]
        self.assertEqual(rs, ["apps/gale-web/src/screens/Settings.tsx:7"])  # the JSX text two apostrophes below

    def test_sheet_words_are_cited_where_the_sheet_holds_them(self):
        """screens.ts's labels and F-key words read from the sheet are cited at their sheet lines."""
        src = write_sheet_tree(os.path.join(self.root, "tree"))
        out = os.path.join(self.root, "out")
        self.assertEqual(run(src, out).returncode, 0)
        self.assertEqual(misplaced(src, out), [])
        md = open(os.path.join(out, "naming.md")).read()
        self.assertIn("sheets/classic/frame.json:", md)

    def test_real_tree_cites_the_right_lines(self):
        """Every line the findings cite holds its string. The hits are in the full file, which is not checked in:
        a fresh run on the real source writes it beside the scratch output."""
        src = os.path.join(REPO, "apps", "gale-web", "src")
        out = os.path.join(self.root, "real")
        self.assertEqual(run(src, out).returncode, 0)
        self.assertEqual(misplaced(src, out), [])

    def test_real_tree_is_current(self):
        """The checked-in findings match a fresh run on the real UI source."""
        r = run(os.path.join(REPO, "apps", "gale-web", "src"), os.path.join(REPO, "docs", "ui-review"), "--check")
        self.assertEqual(r.returncode, 0, "docs/ui-review is stale: rerun tools/ui_audit/naming.py\n" + r.stderr)


if __name__ == "__main__":
    unittest.main()
