#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""tools/ui_audit/sheet.py: the UI audits read the screen style sheet where the code reads it, and the
source as written where it does not (the JSX fallback during the conversion).

  python3 -I tests/test_ui_sheet.py
"""
import json
import os
import shutil
import sys
import tempfile
import unittest

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(REPO, "tools", "ui_audit"))
import sheet  # noqa: E402

TMP = os.path.join(REPO, ".tmp")

TEXT = {
    "title": "Waiting to send (OUTBOX)",
    "hint": "Press {key} to send; {n} waiting.",
    "said": "It's {word}",
    "a": "Alpha words", "b": "Bravo words",
    "row-one": "First row", "row-two": "Second row",
    "fld.ack": "Acknowledge", "fld.ack.help": "What comes back.", "fld.ack.auto": "auto QSL", "fld.ack.off": "off",
    "fld.history": "History size", "fld.history.help": "Rows to retain.",
    "set-history.label": "History size", "set-poll.label": "Read every",
}
SHEET = {
    "formats": {"clock": "{hh}:{mm}Z"},
    "keys": {"bar": {"send": {"help": "Send it.", "key": "s", "label": "Send"}},
             "list": {"back": {"help": "Back one screen.", "key": "Escape", "label": "Back", "show": "Esc"},
                      "close": {"help": "Close it.", "key": "Escape", "label": "Close", "show": "Esc"}}},
    "layout": {"rail": ["MAIN", "MSG-OUTBOX"]},
    "look": {},
    "text": TEXT,
}


class Tree(unittest.TestCase):
    """A small gale-web tree: src/sheet.ts naming the profiles, and sheets/<profile>/<group>.json."""

    def setUp(self):
        os.makedirs(TMP, exist_ok=True)
        self.root = tempfile.mkdtemp(dir=TMP)
        self.addCleanup(shutil.rmtree, self.root, True)
        self.src = os.path.join(self.root, "src")
        os.makedirs(self.src)
        with open(os.path.join(self.src, "sheet.ts"), "w") as f:
            f.write("export const PROFILES = ['classic', 'new'] as const;\n")
        for p in ("classic", "new"):
            os.makedirs(os.path.join(self.root, "sheets", p))
            with open(os.path.join(self.root, "sheets", p, "frame.json"), "w") as f:
                json.dump(SHEET, f, indent=2, sort_keys=True)
                f.write("\n")
            with open(os.path.join(self.root, "sheets", p, "msg.json"), "w") as f:
                json.dump({"formats": {}, "keys": {}, "layout": {}, "look": {}, "text": {}}, f, indent=2)

    def source(self, profile="classic"):
        return sheet.Source(self.src, profile)

    def inline(self, code, profile="classic"):
        return self.source(profile).variants("x.tsx", code)


class SheetLoad(Tree):
    def test_profiles_come_from_sheet_ts(self):
        self.assertEqual(sheet.profiles(self.src), ["classic", "new"])

    def test_no_sheet_reads_the_source_only(self):
        os.remove(os.path.join(self.src, "sheet.ts"))
        self.assertEqual(sheet.profiles(self.src), [None])
        S = sheet.Source(self.src, None)
        code = "import { t } from './sheet';\nconst a = t('title');\n"
        self.assertEqual(S.variants("x.ts", code), [code])

    def test_group_files_join_and_cite_their_line(self):
        s = sheet.load(self.src, "classic")
        self.assertEqual(s.text["title"], TEXT["title"])
        rel, line = s.at[("text", "title")].rsplit(":", 1)
        self.assertEqual(rel, "apps/gale-web/sheets/classic/frame.json")
        with open(os.path.join(self.root, "sheets", "classic", "frame.json")) as f:
            self.assertIn('"title"', f.read().split("\n")[int(line) - 1])

    def test_a_key_in_two_files_is_refused(self):
        with open(os.path.join(self.root, "sheets", "classic", "msg.json"), "w") as f:
            json.dump({"text": {"title": "again"}}, f)
        with self.assertRaises(ValueError):
            sheet.load(self.src, "classic")


class Inline(Tree):
    def test_jsx_child_attribute_and_code(self):
        code = ("import { t } from '../sheet';\n"
                "export const A = () => <h1 title={t('a')}>{t('title')}</h1>;\n"
                "const s = t('b');\n")
        out = self.inline(code)
        self.assertEqual(len(out), 1)
        self.assertIn('<h1 title="Alpha words">Waiting to send (OUTBOX)</h1>', out[0])
        self.assertIn("const s = 'Bravo words';", out[0])

    def test_slots_take_the_calls_expressions(self):
        code = ("import { t } from './sheet';\n"
                "const h = t('hint', { key: k.show, n });\n"
                "const j = <p>{t('hint', { key: 'y', n: list.length })}</p>;\n"
                "const q = `x ${t('said', { word: w })} y`;\n")
        out = self.inline(code)[0]
        self.assertIn("const h = `Press ${k.show} to send; ${n} waiting.`;", out)
        self.assertIn("<p>Press {'y'} to send; {list.length} waiting.</p>", out)
        self.assertIn("const q = `x It's ${w} y`;", out)

    def test_a_ternary_tag_has_each_named_key_replaced(self):
        code = "import { t } from './sheet';\nconst x = <b>{t(on ? 'a' : 'b')}</b>;\n"
        self.assertIn("<b>{on ? 'Alpha words' : 'Bravo words'}</b>", self.inline(code)[0])

    def test_a_template_tag_gives_one_variant_per_key(self):
        code = "import { t } from './sheet';\nexport const label = (id) => t(`row-${id}`);\n"
        out = self.inline(code)
        self.assertEqual(len(out), 2)
        self.assertEqual(sorted(v.split("=> ")[1].strip() for v in out), ["'First row';", "'Second row';"])

    def test_keys_layout_and_formats(self):
        code = ("import { fmt, keysOf, layoutOf } from './sheet';\n"
                "const k = keysOf('bar');\nconst r = layoutOf('rail');\nconst c = fmt('clock', { hh, mm });\n")
        out = self.inline(code)[0]
        self.assertIn("const k = { send: { help: 'Send it.', key: 's', label: 'Send' } };", out)
        self.assertIn("const r = [];", out)
        self.assertIn("const c = `${hh}:${mm}Z`;", out)

    def test_lines_hold_and_marks_name_the_call(self):
        code = ("import { t } from './sheet';\n"
                "const h = t(\n  'hint',\n  { key: 'k', n: 2 },\n);\n"
                "const after = 1;\n")
        S = self.source()
        out = S.variants("x.ts", code)[0]
        self.assertEqual(out.count("\n"), code.count("\n"))
        self.assertEqual(out.split("\n")[5], "const after = 1;")
        mk = S.marks("x.ts", code)
        self.assertEqual([(m["line"], m["fn"], m["tag"], m["resolved"]) for m in mk], [(2, "t", "hint", True)])

    def test_unconverted_code_is_read_as_written(self):
        code = "export const A = () => <h1>Waiting to send (OUTBOX)</h1>;\nconst t = (x) => x; t('a');\n"
        self.assertEqual(self.inline(code), [code])

    def test_a_local_t_is_not_the_sheets(self):
        code = "import { keysOf } from './sheet';\nconst t = (x) => x;\nconst y = t('a');\n"
        self.assertIn("const y = t('a');", self.inline(code)[0])

    def test_an_unknown_tag_stays_as_written(self):
        code = "import { t } from './sheet';\nconst y = t('no-such-tag');\n"
        self.assertIn("const y = 'no-such-tag';", self.inline(code)[0])

    def test_each_profile_reads_its_own_sheet(self):
        p = os.path.join(self.root, "sheets", "new", "frame.json")
        with open(p) as f:
            d = json.load(f)
        d["text"]["title"] = "Outbox"
        with open(p, "w") as f:
            json.dump(d, f)
        code = "import { t } from './sheet';\nconst y = t('title');\n"
        self.assertIn("'Waiting to send (OUTBOX)'", self.inline(code, "classic")[0])
        self.assertIn("'Outbox'", self.inline(code, "new")[0])


class DirectRead(Tree):
    """The audits read the sheet's sections directly: where each entry is written, and the code shapes
    that read it (factories, one-word wrappers, key helpers spread or chosen, local tables)."""

    def test_key_at_names_the_entry_line(self):
        S = self.source()
        at = S.sheet.key_at("list", "close")
        f, ln = at.rsplit(":", 1)
        self.assertTrue(f.endswith("sheets/classic/frame.json"), at)
        lines = open(os.path.join(self.root, "sheets", "classic", "frame.json")).read().split("\n")
        self.assertEqual(lines[int(ln) - 1].strip(), '"close": {')
        self.assertEqual(S.sheet.key_at("list", "nothing"), S.sheet.at[("keys", "list")])
        self.assertEqual(S.sheet.key_at("none", "nothing"), "(sheet)")

    def test_key_lines_one_level_down(self):
        text = json.dumps({"keys": {"t": {"a": {"key": "x"}, "b": {}}}}, indent=2)
        got = sheet.key_lines(text, 3)
        self.assertEqual(got[("keys", "t", "a")], 4)
        self.assertEqual(got[("keys", "t", "b")], 7)
        self.assertEqual(sheet.key_lines(text)[("keys", "t")], 3)

    def test_a_field_factory_reads_as_the_objects_it_builds(self):
        code = ("import { t } from './sheet';\n"
                "function field(key: string, kind: K, more: { choices?: string[]; min?: number } = {}): F {\n"
                "  const { choices, ...rest } = more;\n"
                "  return Object.assign({\n"
                "    key,\n"
                "    kind,\n"
                "    get label() { return t(`fld.${key}`); },\n"
                "    get help() { return t(`fld.${key}.help`); },\n"
                "    get choices(): [string, string][] | undefined { return choices?.map((c): [string, string] => [c, t(`fld.${key}.${c}`)]); },\n"
                "  }, rest);\n"
                "}\n"
                "export const FIELDS = [\n"
                "  field('ack', 'choice', { choices: ['auto', 'off'] }),\n"
                "  field('history', 'num', { min: 0, max: 120 }),\n"
                "];\n")
        out = self.inline(code)
        self.assertEqual(len(out), 1, "the getters' tags are not read once per entry")
        self.assertEqual(len(out[0].split("\n")), len(code.split("\n")))
        self.assertIn("{ key: 'ack', label: 'Acknowledge', kind: 'choice', choices: [['auto', 'auto QSL'], ['off', 'off']], "
                      "help: 'What comes back.' }", out[0])
        self.assertIn("{ key: 'history', label: 'History size', kind: 'num', min: 0, max: 120, help: 'Rows to retain.' }", out[0])
        self.assertIn("get label() { return key; }", out[0])

    def test_a_one_word_wrapper_reads_as_its_call(self):
        code = ("import { t } from './sheet';\n"
                "const lbl = (key: string): string => t(`set-${key}.label`);\n"
                "const rows = [{ label: lbl('history') }, { label: lbl('poll') }];\n")
        out = self.inline(code)
        self.assertIn("const rows = [{ label: 'History size' }, { label: 'Read every' }];", out[0])

    def test_a_spread_key_helper_gives_the_props(self):
        code = ("import { keyDef } from './keydef';\n"
                "const a = [{ ...keyDef('list', 'back'), run }];\n")
        out = self.inline(code)[0]
        self.assertIn("{ key: 'Escape', show: 'Esc', label: 'Back', help: 'Back one screen.', run }", out)

    def test_a_text_spread_reads_as_its_words_in_the_element(self):
        code = ("import { t, tt } from './sheet';\n"
                "export const A = () => <h1 data-testid=\"a\" className={c} {...tt('title')} />;\n"
                "export const B = ({ n }) => <p data-testid=\"b\" {...(n ? tt('hint', { key: 'k', n }) : tt('a'))} />;\n"
                "export const C = () => <th data-testid=\"c\" {...tt('row-one')} /><td>{t('row-two')}</td>;\n")
        out = self.inline(code)[0]
        self.assertIn("<h1 data-testid=\"a\" className={c}>Waiting to send (OUTBOX)</h1>", out)
        self.assertIn("<p data-testid=\"b\">{n ? `Press ${'k'} to send; ${n} waiting.` : 'Alpha words'}</p>", out)
        self.assertIn("<th data-testid=\"c\">First row</th><td>Second row</td>", out)
        self.assertEqual(out.count("\n"), code.count("\n"))

    def test_a_text_spread_on_several_lines_keeps_the_line_count(self):
        code = ("import { tt } from './sheet';\n"
                "export const A = ({ c }) => <p data-testid=\"a\" {...(c ? tt('a')\n"
                "  : tt('b'))} />;\n"
                "const after = 1;\n")
        out = self.inline(code)[0]
        self.assertEqual(out.count("\n"), code.count("\n"))
        self.assertEqual(out.split("\n")[3], "const after = 1;")
        self.assertIn("'Bravo words'", out)

    def test_a_spread_of_something_else_is_left_alone(self):
        code = "import { tt } from './sheet';\nexport const A = (p) => <p {...p} data-testid=\"a\" />;\n"
        self.assertEqual(self.inline(code)[0], code)

    def test_a_prop_read_off_a_key_helper_is_its_words(self):
        code = ("import { keyWords } from '../sheet';\n"
                "import { keyDef } from './keydef';\n"
                "export const A = () => <p>Press <b>{keyWords('bar', 'send').key}</b> then go.</p>;\n"
                "const h = keyDef('list', 'back').help;\n"
                "const k = `${keyWords('list', 'close').show} closes`;\n")
        out = self.inline(code)[0]
        self.assertIn("<p>Press <b>s</b> then go.</p>", out)
        self.assertIn("const h = 'Back one screen.';", out)
        self.assertIn("const k = `Esc closes`;", out)
        self.assertEqual(out.count("\n"), code.count("\n"))

    def test_a_chosen_name_gives_each_prop_as_a_choice(self):
        code = ("import { keyDef } from './keydef';\n"
                "const a = keyDef('list', panel ? 'close' : 'back');\n")
        out = self.inline(code)[0]
        self.assertIn("label: panel ? 'Close' : 'Back'", out)
        self.assertIn("key: 'Escape'", out)
        self.assertNotIn("key: panel", out)

    def test_a_comparison_operand_is_not_a_tag(self):
        code = ("import { t } from './sheet';\n"
                "const w = t(mode === 'a' ? 'a' : 'b');\n")
        out = self.inline(code)[0]
        self.assertIn("mode === 'a'", out)
        self.assertIn("'Alpha words'", out)

    def test_an_aliased_reader_inside_slots_is_read(self):
        code = ("import { t as say } from './sheet';\n"
                "const w = say('said', { word: x || say('a') });\n")
        out = self.inline(code)[0]
        self.assertIn("Alpha words", out)
        self.assertNotIn("'a'", out)

    def test_a_map_of_tags_reads_as_words(self):
        code = ("import { t } from './sheet';\n"
                "const TAGS: Record<string, string> = { one: 'row-one', two: 'row-two' };\n"
                "const w = (k: string) => t(TAGS[k]);\n"
                "const NOT: Record<string, string> = { one: 'row-one', x: 'not-a-tag' };\n")
        out = self.inline(code)[0]
        self.assertIn("{ one: 'First row', two: 'Second row' }", out)
        self.assertIn("{ one: 'row-one', x: 'not-a-tag' }", out)

    def test_a_local_table_is_read_through(self):
        code = ("import { keysOf } from './sheet';\n"
                "const k = keysOf('list');\n"
                "export const B = () => <b title={k.close.help}>{k.close.show}</b>;\n")
        out = self.inline(code)[0]
        self.assertIn('<b title="Close it.">Esc</b>', out)


class FrameTable(Tree):
    SHEET_FORM = """import { keysOf, layoutOf, t } from './sheet';
export const SCREENS: ScreenDef[] = ([
  { id: 'MAIN', layer: 'both', step: 'W0' },
  { id: 'MSG-OUTBOX', layer: 'operate', step: 'W1' },
] as ScreenBase[]).map(fromSheet);
const FKEY_ACTIONS = [
  { action: 'send', layer: 'both' },
];
"""
    LITERAL_FORM = """export const SCREENS: ScreenDef[] = [
  { id: 'MAIN', label: 'Start (MAIN)', fkey: 'F10', layer: 'both', rail: true, step: 'W0', help: 'Start.' },
];
export function fkeyBar(layer: Layer): FKey[] {
  const keys: FKey[] = [
    { fkey: 'F1', label: 'Guide', layer: 'both', help: 'The guide.' },
    {
      fkey: 'F8',
      label: layer === 'operate' ? 'Station setup' : 'Back to operate',
      layer: 'both',
      help: layer === 'operate' ? 'Setup.' : 'Back.',
    },
  ];
  return keys;
}
"""

    def test_screens_from_the_sheet(self):
        d = json.loads(json.dumps(SHEET))
        d["text"].update({"screen-MAIN": "Start (MAIN)", "screen-MAIN.help": "Start.", "screen-MSG-OUTBOX": "Waiting (OUTBOX)"})
        d["keys"]["screens"] = {"MSG-OUTBOX": {"key": "o", "fkey": "F5"}}
        d["keys"]["fkeys"] = {"send": {"help": "Send it.", "key": "F2", "label": "Send"}}
        with open(os.path.join(self.root, "sheets", "classic", "frame.json"), "w") as f:
            json.dump(d, f)
        s = sheet.load(self.src, "classic")
        rows = sheet.screens_table(self.SHEET_FORM, s)
        self.assertEqual([(r["id"], r["label"], r["key"], r["fkey"], r["rail"], r["line"], r["label_from"]) for r in rows],
                         [("MAIN", "Start (MAIN)", None, None, True, 3, "sheet"),
                          ("MSG-OUTBOX", "Waiting (OUTBOX)", "o", "F5", True, 4, "sheet")])
        bar = sheet.fkey_bar(self.SHEET_FORM, s)
        self.assertEqual([(f["fkey"], f["labels"], f["line"]) for f in bar], [("F2", ["Send"], 7)])

    def test_screens_from_the_rows_literals(self):
        rows = sheet.screens_table(self.LITERAL_FORM, None)
        self.assertEqual([(r["id"], r["label"], r["fkey"], r["rail"], r["label_from"]) for r in rows],
                         [("MAIN", "Start (MAIN)", "F10", True, "source")])
        bar = sheet.fkey_bar(self.LITERAL_FORM, None)
        self.assertEqual([(f["fkey"], f["labels"], f["helps"]) for f in bar],
                         [("F1", ["Guide"], ["The guide."]), ("F8", ["Station setup", "Back to operate"], ["Setup.", "Back."])])


class Combine(unittest.TestCase):
    def test_one_output_when_the_profiles_agree(self):
        md, d = sheet.combine(["classic", "new"], {"classic": ("# T\nbody\n", {"x": 1}), "new": ("# T\nbody\n", {"x": 1})})
        self.assertEqual(md, "# T\n\nSheet profiles read: classic, new; each gives these findings.\nbody\n")
        self.assertEqual(d, {"x": 1, "profiles": ["classic", "new"]})

    def test_each_profile_when_they_differ(self):
        md, d = sheet.combine(["classic", "new"], {"classic": ("# T\nA\n", {"x": 1}), "new": ("# T\nB\n", {"x": 2})})
        self.assertIn("they differ", md)
        self.assertIn("# Profile new\n\n# T\nB\n", md)
        self.assertEqual(d["by_profile"], {"new": {"x": 2}})


if __name__ == "__main__":
    unittest.main()
