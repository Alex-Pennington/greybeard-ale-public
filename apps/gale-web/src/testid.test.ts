// The testids the tests ask for are ones the app draws (T0). src/testid.gen.ts is read from the
// components by scripts/gen-testids.mjs; a test that names an id the app never writes fails here,
// not as a timeout on a station.
import { execFileSync } from 'node:child_process';
import { readdirSync, readFileSync } from 'node:fs';
import { join, relative } from 'node:path';
import { describe, expect, it } from 'vitest';
import { TESTID_PATTERNS, TESTID_SITES, TESTIDS } from './testid.gen';
import { isTestId } from './testid';

const ROOT = join(__dirname, '..');

/**
 * Ids a test checks are gone, that no component writes any more: each check is true by default, so
 * it is listed here on purpose rather than passed by the checker. services.test.tsx checks the old
 * "World" line (main-world) does not come back.
 */
const GONE_ON_PURPOSE = new Set(['main-world']);

function* files(dir: string, re: RegExp): Generator<string> {
  for (const e of readdirSync(dir, { withFileTypes: true })) {
    const p = join(dir, e.name);
    if (e.isDirectory()) { if (e.name !== 'node_modules') yield* files(p, re); }
    else if (re.test(e.name)) yield p;
  }
}

/** Every literal testid a test or a Playwright spec asks for, with where. */
function asked(): { id: string; at: string }[] {
  const out: { id: string; at: string }[] = [];
  const sources = [
    ...files(join(ROOT, 'src'), /\.test\.tsx?$/),
    ...files(join(ROOT, 'e2e'), /\.ts$/),
    ...files(join(ROOT, 'e2e-real'), /\.ts$/),
  ];
  const res = [
    /\b(?:get|query|find)(?:All)?ByTestId\(\s*'([^'$`]+)'/g,
    /\b(?:get|query|find)(?:All)?ByTestId\(\s*"([^"$`]+)"/g,
    /\[data-testid="([^"$`]+)"\]/g,
    /\[data-testid='([^'$`]+)'\]/g,
  ];
  for (const f of sources) {
    const text = readFileSync(f, 'utf8');
    for (const re of res) for (const m of text.matchAll(re)) {
      const line = text.slice(0, m.index).split('\n').length;
      out.push({ id: m[1], at: `${relative(ROOT, f)}:${line}` });
    }
  }
  return out;
}

describe('testids', () => {
  it('src/testid.gen.ts is current with the components', () => {
    execFileSync('node', ['scripts/gen-testids.mjs', 'check'], { cwd: ROOT, stdio: 'pipe' });
  }, 60_000); // a TypeScript-program check: more than 5 s while other runs load the host
  it('every testid a test asks for is one the app draws', () => {
    const all = asked();
    expect(all.length).toBeGreaterThan(500);
    const unknown = all.filter((a) => !isTestId(a.id) && !GONE_ON_PURPOSE.has(a.id)).map((a) => `${a.at}: ${a.id}`);
    expect(unknown).toEqual([]);
  });
  it('the checker refuses an id the app never writes', () => {
    expect(TESTIDS.length).toBeGreaterThan(300);
    expect(TESTID_PATTERNS).toContain('screen-*');
    expect(isTestId('screen-MSG-OUTBOX')).toBe(true);
    expect(isTestId('frame')).toBe(true);
    expect(isTestId('no-such-testid-here')).toBe(false);
  });
  it('the literal allowlist stays short: placeholders and joiners only', async () => {
    // The real tree's sheet checks run in the check above (gen-testids check exits 1 on a fault).
    expect((await checker()).LITERAL_ALLOW.length).toBeLessThanOrEqual(12);
  });
  it('every tag is recorded with its kind and the file:line that draws it', () => {
    expect(TESTID_SITES.length).toBeGreaterThan(900);
    const kind = (tag: string) => [...new Set(TESTID_SITES.filter((x) => x.tag === tag).map((x) => x.kind))];
    expect(kind('f-to_station')).toEqual(['input']);
    expect(kind('help-line')).toEqual(['output']);
    expect(kind('rail-*')).toEqual(['input']);
    expect(kind('rail-entry-label')).toEqual(['output']);
    // Each file:line names the line that writes the tag: data-testid, a testid prop, or a spread of an object with one.
    const lines = new Map<string, string[]>();
    const wrong = TESTID_SITES.filter((x) => {
      const [file, n] = x.at.split(':');
      if (!lines.has(file)) lines.set(file, readFileSync(join(ROOT, file), 'utf8').split('\n'));
      const line = lines.get(file)![Number(n) - 1] ?? '';
      return !/data-testid|testid|\{\.\.\.[A-Za-z_]\w*\}/.test(line);
    }).map((x) => `${x.at}: ${x.tag}`);
    expect(wrong).toEqual([]);
  });
});

// The sheet checks of gen-testids.mjs check (ui-review PLAN.md, Task 0.3): a fixture tree that passes
// every check, and one fault per check, each caught at the file:line or sheet key that holds it.

interface Fault { check: string; at: string; msg: string }
type Files = Record<string, Record<string, { file: string; text: string }>>;
interface Tree { src: { file: string; text: string }[]; sheets: Files; langs?: Record<string, Files>; css: { file: string; text: string }[] }
interface Checker {
  LITERAL_ALLOW: string[];
  sheetChecks(t?: Tree, held?: { check: string; file: string; match: RegExp }[]): { faults: Fault[]; held: Fault[]; stats: { allowlist: number } };
}

/** The checker, imported by a path tsc does not follow (it is plain JS, with no types). */
async function checker(): Promise<Checker> {
  const path = join(ROOT, 'scripts', 'gen-testids.mjs');
  return (await import(/* @vite-ignore */ path)) as Checker;
}

const sortDeep = (v: unknown): unknown => (Array.isArray(v) ? v.map(sortDeep)
  : v && typeof v === 'object' ? Object.fromEntries(Object.keys(v).sort().map((k) => [k, sortDeep((v as Record<string, unknown>)[k])])) : v);
const json = (v: unknown) => `${JSON.stringify(sortDeep(v), null, 2)}\n`;

const SHEET = {
  formats: { clock: '{hh}Z' },
  keys: {
    demo: { back: { key: 'Escape', label: 'Back' }, save: { key: 's', label: 'Save' } },
    fkeys: { guide: { key: 'F1', label: 'Guide' } },
  },
  layout: { rail: ['DEMO'] },
  look: { amber: { '--bg': '#000000', '--fg': '#ffffff' }, base: { '--font': 'mono' } },
  text: { 'demo-count': '{n} messages', 'demo-title': 'Demo' },
};

const DEMO = [
  "import { fmt, keysOf, layoutOf, t } from './sheet';",
  "import { keyDef } from './keydef';",
  'export function Demo({ n, run }: { n: number; run: () => void }) {',
  '  useActions([',
  "    { ...keyDef('demo', 'save'), run },",
  "    { ...keyDef('demo', 'back'), run },",
  '  ]);',
  "  const g = keysOf('fkeys').guide;",
  '  return (',
  '    <div data-testid="demo">',
  `      <h1 data-testid="demo-title" data-text-id="demo-title">{t('demo-title')}</h1>`,
  `      <p data-testid="demo-count" data-text-id="demo-count">{t('demo-count', { n })}</p>`,
  `      <span data-testid="demo-clock">{fmt('clock', { hh: 1 })} {g.label} {layoutOf('rail').length}</span>`,
  '    </div>',
  '  );',
  '}',
  '',
].join('\n');

const part = (sheet: typeof SHEET, names: string[]) => Object.fromEntries(Object.entries(sheet).filter(([k]) => names.includes(k)));

/**
 * The fixture tree, with the sheet of each profile and the component changed as a case asks. A profile's
 * file holds keys, layout and look, and its English file (group "en/frame") text and formats, as the real tree
 * does. `text` replaces a profile's English file as written (a case of canonical form); `zz` adds a second
 * language of `edit`ed words, each profile's file made from the English ones.
 */
function fixture(o: { demo?: string; classic?: (s: typeof SHEET) => void; next?: (s: typeof SHEET) => void; text?: Record<string, string>; zz?: (s: typeof SHEET, profile: string) => void } = {}): Tree {
  const sheet = (edit?: (s: typeof SHEET) => void) => { const s = structuredClone(SHEET); edit?.(s); return s; };
  const files = (p: 'classic' | 'new', edit?: (s: typeof SHEET) => void): Record<string, { file: string; text: string }> => {
    const s = sheet(edit);
    return {
      frame: { file: `sheets/${p}/frame.json`, text: json(part(s, ['keys', 'layout', 'look'])) },
      'en/frame': { file: `lang/en/${p}/frame.json`, text: o.text?.[p] ?? json(part(s, ['formats', 'text'])) },
    };
  };
  const langs: Record<string, Files> = {};
  if (o.zz) {
    const z = (p: 'classic' | 'new') => { const s = sheet(p === 'classic' ? o.classic : o.next); o.zz?.(s, p); return { frame: { file: `lang/zz/${p}/frame.json`, text: json(part(s, ['formats', 'text'])) } }; };
    langs.zz = { classic: z('classic'), new: z('new') };
  }
  return {
    src: [{ file: 'src/Demo.tsx', text: o.demo ?? DEMO }],
    sheets: { classic: files('classic', o.classic), new: files('new', o.next) },
    ...(o.zz ? { langs } : {}),
    css: [{ file: 'src/theme.css', text: ':root {\n  color: var(--fg);\n  background: var(--bg);\n}\n' }],
  };
}

/** The 1-based line of the first line holding `needle`. */
const line = (text: string, needle: string) => text.split('\n').findIndex((x) => x.includes(needle)) + 1;

async function faults(t: Tree): Promise<Fault[]> {
  return (await checker()).sheetChecks(t, []).faults;
}

describe('the sheet checks (gen-testids check)', () => {
  it('the fixture passes every check', async () => {
    expect(await faults(fixture())).toEqual([]);
  });

  it('1 missing tag: an output with no data-testid, and a t() that names no entry', async () => {
    const demo = DEMO.replace('<h1 data-testid="demo-title" data-text-id="demo-title">', '<h1 data-text-id="demo-title">').replace("t('demo-count'", "t('demo-counts'");
    const f = await faults(fixture({ demo }));
    expect(new Set(f.map((x) => x.check))).toEqual(new Set(['missing-tag']));
    expect(f.map((x) => x.at)).toContain(`src/Demo.tsx:${line(demo, '<h1 ')}`);
    expect(f.find((x) => /demo-counts/.test(x.msg))?.at).toBe(`src/Demo.tsx:${line(demo, 'demo-counts')}`);
  });

  it('2 unused tag: a text entry and a key-table action no component reads', async () => {
    const edit = (s: typeof SHEET) => {
      (s.text as Record<string, string>)['demo-gone'] = 'Gone';
      (s.keys.demo as Record<string, { key: string; label: string }>).purge = { key: 'P', label: 'Purge' };
    };
    const t = fixture({ classic: edit, next: edit });
    const f = await faults(t);
    expect(new Set(f.map((x) => x.check))).toEqual(new Set(['unused-tag']));
    expect(f.map((x) => x.at).sort()).toEqual([
      `lang/en/classic/frame.json:${line(t.sheets.classic['en/frame'].text, '"demo-gone"')}`,
      `sheets/classic/frame.json:${line(t.sheets.classic.frame.text, '"purge"')}`,
    ].sort());
  });

  it('3 literal: operator words written in JSX or a key table, not read from the sheet', async () => {
    const demo = DEMO.replace("{t('demo-title')}", 'Demo').replace("{ ...keyDef('demo', 'back'), run },", "{ ...keyDef('demo', 'back'), label: 'Go back', run },");
    const f = await faults(fixture({ demo }));
    expect(new Set(f.map((x) => x.check))).toEqual(new Set(['literal']));
    expect(f.map((x) => x.at).sort()).toEqual([`src/Demo.tsx:${line(demo, '>Demo<')}`, `src/Demo.tsx:${line(demo, 'Go back')}`].sort());
  });

  it('3 literal: the allowlist passes a joiner, never a word', async () => {
    const demo = DEMO.replace("{t('demo-title')}", "{t('demo-title')}{', '}");
    expect(await faults(fixture({ demo }))).toEqual([]);
  });

  it('4 slots: a call that gives the wrong slots, and a profile whose entry uses a slot its call does not give', async () => {
    const demo = DEMO.replace("t('demo-count', { n })", "t('demo-count', { m: n })");
    const f = await faults(fixture({ demo }));
    expect(new Set(f.map((x) => x.check))).toEqual(new Set(['slots']));
    expect(new Set(f.map((x) => x.at))).toEqual(new Set([`src/Demo.tsx:${line(demo, 'm: n')}`]));
    expect(f.map((x) => x.msg).join('\n')).toMatch(/does not give \{n\}.*in classic/);
    // new uses a slot the call does not give: caught at the call, in new.
    const g = await faults(fixture({ next: (s) => { s.text['demo-count'] = '{n} messages of {total}'; } }));
    expect(new Set(g.map((x) => x.check))).toEqual(new Set(['slots']));
    expect(g.map((x) => x.at)).toEqual([`src/Demo.tsx:${line(DEMO, "t('demo-count', { n })")}`]);
    expect(g.map((x) => x.msg).join('\n')).toMatch(/does not give \{total\}.*in new/);
  });

  it('4 slots: a profile may use fewer of its call\'s slots than another profile', async () => {
    // new's words use none of the slots classic uses: the call gives {n}, which classic uses.
    expect(await faults(fixture({ next: (s) => { s.text['demo-count'] = 'Messages'; } }))).toEqual([]);
    // Both profiles use a subset of the call's slots, and every given slot is used by one of them.
    const demo = DEMO.replace("t('demo-count', { n })", "t('demo-count', { n, total: 2 })");
    expect(await faults(fixture({ demo, next: (s) => { s.text['demo-count'] = '{total} in all'; } }))).toEqual([]);
  });

  it('4 slots: a call that gives a slot no profile\'s entry uses', async () => {
    const demo = DEMO.replace("t('demo-count', { n })", "t('demo-count', { n, total: 2 })");
    const f = await faults(fixture({ demo }));
    expect(new Set(f.map((x) => x.check))).toEqual(new Set(['slots']));
    expect(f).toHaveLength(1);
    expect(f[0].at).toBe(`src/Demo.tsx:${line(demo, 'total: 2')}`);
    expect(f[0].msg).toMatch(/gives \{total\}, which no entry it names holds in any profile/);
  });

  it('4 slots: an entry no call site shows keeps the same slots in every profile', async () => {
    // A tag the checker cannot read (a variable) may draw any entry no readable call names.
    const unread = DEMO.replace("{g.label} {layoutOf('rail').length}", "{g.label} {layoutOf('rail').length} {t(TAG)}").replace("import { keyDef } from './keydef';", "import { keyDef } from './keydef';\nconst TAG = 'demo-spare';");
    const spare = (s: typeof SHEET) => { (s.text as Record<string, string>)['demo-spare'] = 'Spare'; };
    expect(await faults(fixture({ demo: unread, classic: spare, next: spare }))).toEqual([]);
    const t = fixture({ demo: unread, classic: spare, next: (s) => { (s.text as Record<string, string>)['demo-spare'] = 'Spare {n}'; } });
    const f = await faults(t);
    expect(f.map((x) => x.check)).toEqual(['slots']);
    expect(f[0].at).toBe(`lang/en/new/frame.json:${line(t.sheets.new['en/frame'].text, '"demo-spare"')}`);
    expect(f[0].msg).toMatch(/text 'demo-spare' has slots \{n\} in new, \{\} in classic, and no call site shows its slots/);
    // Slots spread from another object: the exact tag keeps the same slots.
    const spread = DEMO.replace("t('demo-count', { n })", "t('demo-count', { ...{ n } })");
    const g = await faults(fixture({ demo: spread, next: (s) => { s.text['demo-count'] = 'Messages'; } }));
    expect(g.map((x) => x.check)).toEqual(['slots']);
    expect(g[0].msg).toMatch(/text 'demo-count' has slots \{\} in new, \{n\} in classic/);
    // A key's label, help and show.
    const h = await faults(fixture({ next: (s) => { (s.keys.demo.save as Record<string, string>).help = 'Save {what}'; } }));
    expect(h.some((x) => x.check === 'slots' && /key demo\.save\.help has slots \{what\} in new, \{\} in classic/.test(x.msg))).toBe(true);
  });

  it('4 slots: a slot in a key\'s words needs a key helper call that gives it', async () => {
    const withSlot = (s: typeof SHEET) => { (s.keys.demo.save as Record<string, string>).help = 'Save {what}'; };
    const f = await faults(fixture({ classic: withSlot, next: withSlot }));
    expect(f.map((x) => x.check)).toEqual(['slots', 'slots']);
    expect(f[0].msg).toMatch(/key demo\.save uses \{what\}, which a key helper call naming it does not give, in classic/);
    // An action no key helper call names gives no slot either.
    const none = DEMO.replace("    { ...keyDef('demo', 'save'), run },\n", '').replace("keysOf('fkeys').guide;", "keysOf('fkeys').guide; void keysOf('demo').save;");
    const g = await faults(fixture({ demo: none, classic: withSlot, next: withSlot }));
    expect(g.filter((x) => x.check === 'slots').map((x) => x.msg)).toContainEqual(expect.stringMatching(/key demo\.save uses \{what\}, which no key helper call naming it gives, in classic/));
    const demo = DEMO.replace("keyDef('demo', 'save')", "keyDef('demo', 'save', { what: 'it' })");
    expect(await faults(fixture({ demo, classic: withSlot, next: withSlot }))).toEqual([]);
  });

  it('5 key collision: two actions of one list on one key, in one profile only', async () => {
    const f = await faults(fixture({ next: (s) => { s.keys.demo.back.key = 's'; } }));
    expect(new Set(f.map((x) => x.check))).toEqual(new Set(['key-collision']));
    expect(f).toHaveLength(1);
    expect(f[0].at).toBe(`src/Demo.tsx:${line(DEMO, "'back'")}`);
    expect(f[0].msg).toMatch(/demo\.back and demo\.save .* both s .*in new$/);
  });

  it('5 key collision: an action on a frame F-key', async () => {
    const edit = (s: typeof SHEET) => { s.keys.demo.save.key = 'F1'; };
    const f = await faults(fixture({ classic: edit, next: edit }));
    expect(new Set(f.map((x) => x.check))).toEqual(new Set(['key-collision']));
    expect(f.map((x) => x.at)).toContain(`src/Demo.tsx:${line(DEMO, "'save'")}`);
  });

  it('6 contrast: a text colour below 4.5:1 on its background, per theme and profile', async () => {
    const t = fixture({ classic: (s) => { s.look.amber['--fg'] = '#444444'; } });
    const f = await faults(t);
    expect(new Set(f.map((x) => x.check))).toEqual(new Set(['contrast']));
    expect(f).toHaveLength(1);
    expect(f[0].at).toBe(`sheets/classic/frame.json:${line(t.sheets.classic.frame.text, '"amber"')}`);
    expect(f[0].msg).toMatch(/^--fg on --bg is 2\.\d\d:1 in classic theme amber/);
  });

  it('7 canonical: unsorted keys, a 4-space indent, no trailing newline, a key in one profile only', async () => {
    const good = json(part(SHEET, ['formats', 'text']));
    const cases: [string, string, RegExp][] = [
      ['unsorted', good.replace('"demo-count": "{n} messages",\n    "demo-title": "Demo"', '"demo-title": "Demo",\n    "demo-count": "{n} messages"'), /not canonical/],
      ['indent', good.replace(/^ {2}"/gm, '    "'), /not canonical/],
      ['newline', good.slice(0, -1), /trailing newline/],
    ];
    for (const [name, text, re] of cases) {
      expect(text, name).not.toBe(good);
      const f = await faults(fixture({ text: { new: text } }));
      expect(new Set(f.map((x) => x.check)), name).toEqual(new Set(['canonical']));
      expect(f[0].at, name).toMatch(/^lang\/en\/new\/frame\.json:\d+$/);
      expect(f.map((x) => x.msg).join('\n'), name).toMatch(re);
    }
    const t = fixture({ next: (s) => { delete (s.formats as Record<string, string>).clock; } });
    const f = (await faults(t)).filter((x) => x.check === 'canonical');
    expect(f.map((x) => x.at)).toEqual([`lang/en/classic/frame.json:${line(t.sheets.classic['en/frame'].text, '"clock"')}`]);
    expect(f[0].msg).toBe('formats.clock is in classic, not in new');
  });

  it('7 canonical: a profile file that holds words, and a language file that holds keys', async () => {
    const t = fixture();
    t.sheets.classic.frame.text = json(SHEET);
    t.sheets.new['en/frame'].text = json({ ...part(SHEET, ['formats', 'text']), keys: SHEET.keys });
    const f = (await faults(t)).filter((x) => x.check === 'canonical' && /^a (language|profile) file holds/.test(x.msg));
    expect(f.map((x) => x.msg).sort()).toEqual([
      'a language file holds text and formats, not keys',
      'a profile file holds keys, layout and look, not formats',
      'a profile file holds keys, layout and look, not text',
    ]);
    expect(f.map((x) => x.at.split(':')[0]).sort()).toEqual(['lang/en/new/frame.json', 'sheets/classic/frame.json', 'sheets/classic/frame.json']);
  });

  it('9 languages: a language that leaves entries out passes, and its profile may be left out', async () => {
    const left = (s: typeof SHEET) => { delete (s.text as Record<string, string>)['demo-title']; };
    expect(await faults(fixture({ zz: (s, p) => { if (p === 'new') left(s); } }))).toEqual([]);
    const t = fixture({ zz: () => undefined });
    delete t.langs!.zz.classic;
    expect(await faults(t)).toEqual([]);
  });

  it('9 languages: an entry the default language does not have, and one with other slots', async () => {
    const t = fixture({ zz: (s, p) => { if (p === 'new') { (s.text as Record<string, string>)['demo-extra'] = 'Extra'; s.text['demo-count'] = '{n} of {total}'; } } });
    const f = await faults(t);
    expect(f.map((x) => x.check).sort()).toEqual(['slots', 'unused-tag']);
    const zz = t.langs!.zz.new.frame;
    expect(f.find((x) => x.check === 'unused-tag')?.at).toBe(`lang/zz/new/frame.json:${line(zz.text, '"demo-extra"')}`);
    expect(f.find((x) => x.check === 'unused-tag')?.msg).toMatch(/text 'demo-extra' is in zz, and no entry of en has it/);
    expect(f.find((x) => x.check === 'slots')?.at).toBe(`lang/zz/new/frame.json:${line(zz.text, '"demo-count"')}`);
    expect(f.find((x) => x.check === 'slots')?.msg).toMatch(/text 'demo-count' has slots \{n, total\} in zz, \{n\} in en \(new\)/);
  });

  it('9 languages: a language file that is not canonical, holds a section of a profile, or names no profile', async () => {
    const t = fixture({ zz: () => undefined });
    t.langs!.zz.new.frame.text = t.langs!.zz.new.frame.text.replace(/^ {2}"/gm, '    "');
    t.langs!.zz.other = { frame: { file: 'lang/zz/other/frame.json', text: json({ text: {} }) } };
    t.langs!.zz.classic.frame.text = json({ ...part(SHEET, ['formats', 'text']), look: SHEET.look });
    const f = await faults(t);
    expect(new Set(f.map((x) => x.check))).toEqual(new Set(['canonical']));
    expect(f.map((x) => x.msg).sort()).toEqual([
      'a language file holds text, formats and keys, not look',
      expect.stringMatching(/^not canonical /),
      'zz words a profile that does not exist: other',
    ]);
  });

  it('9 languages: a language may word the label and help of a key, and only those, with the profile\'s slots', async () => {
    const t = fixture({ zz: () => undefined });
    const keys = (v: unknown) => { const f = t.langs!.zz.new.frame; f.text = json({ ...JSON.parse(f.text), keys: v }); };
    keys({ ghost: { act: { label: 'Go' } } });
    expect((await faults(t)).map((x) => `${x.check}: ${x.msg}`)).toEqual(["unused-tag: key 'ghost.act' is in zz, and no key of the new profile has it"]);
    const all = SHEET.keys as unknown as Record<string, Record<string, { label: string; help?: string }>>;
    const table = Object.keys(all)[0];
    const act = Object.keys(all[table])[0];
    keys({ [table]: { [act]: { key: 'q' } } });
    expect((await faults(t)).map((x) => x.msg)).toEqual([`key '${table}.${act}' in zz holds key; a language words label and help only`]);
    keys({ [table]: { [act]: { label: all[table][act].label, help: all[table][act].help } } });
    expect(await faults(t)).toEqual([]);
  });

  it('8 text id: an output whose own text is one t() and that names no entry (data-text-id)', async () => {
    const demo = DEMO.replace(' data-text-id="demo-count"', '');
    const f = await faults(fixture({ demo }));
    expect(f.map((x) => x.check)).toEqual(['text-id']);
    expect(f[0].at).toBe(`src/Demo.tsx:${line(demo, 'data-testid="demo-count"')}`);
  });

  it('a held fault is printed apart, and a held entry that matches no fault fails', async () => {
    const m = await checker();
    const t = fixture({ classic: (s) => { s.look.amber['--fg'] = '#444444'; } });
    const r = m.sheetChecks(t, [{ check: 'contrast', file: 'sheets/classic/frame.json', match: /^--fg on --bg / }]);
    expect(r.faults).toEqual([]);
    expect(r.held).toHaveLength(1);
    const s = m.sheetChecks(fixture(), [{ check: 'contrast', file: 'sheets/classic/frame.json', match: /^--fg on --bg / }]);
    expect(s.faults.map((x) => x.check)).toEqual(['held']);
  });
});
