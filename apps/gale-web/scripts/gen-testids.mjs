#!/usr/bin/env node
// Every data-testid gale-web can draw, read from its own source, so a test names an id the app
// really has. Not a hand list: this walks src/ for the ids the components write.
//
//   node scripts/gen-testids.mjs        write src/testid.gen.ts
//   node scripts/gen-testids.mjs check  fail when src/testid.gen.ts is stale
//
// An id written as a literal (data-testid="x", testid="x", testid: 'x') goes in TESTIDS. An id
// built from a template (data-testid={`screen-${id}`}) goes in TESTID_PATTERNS, each ${...} any
// non-empty text. src/testid.test.ts fails when a test asks for an id that matches neither.
//
// The tag (ui-review PLAN.md, Phase 0, design point 4): every input and output carries a
// data-testid. TESTID_SITES records each tag's kind and the file:line that draws it, read from the
// components' syntax tree. `check` also fails on an input or output drawn with no tag:
//   input   <input>, <textarea>, <select>, <button>, or any element with an onClick, onDoubleClick,
//           onKeyDown or onChange handler;
//   output  any other element with text of its own: a JSX text child, or a {...} child that holds
//           no JSX. Phrasing elements (<b>, <kbd>, ...) inside a tagged element are part of that
//           element's output, and an <option> is part of its <select>. An element that spreads
//           {...tt(...)} or {...coreText(...)} (src/sheet.ts) shows the text those give it.
// A tagged element that is neither (a screen, a panel, a table) is recorded as an output.
//
// The text id (design point 4): an output whose own text is one sheet entry names it with
// data-text-id. `check` fails on an element whose only text child is {t(...)} (or a choice between
// t() calls) and that carries no data-text-id. Draw a whole-text element with {...tt(...)}, which
// sets data-text-id and the words together; an element that also holds child elements (a label
// round its box, a lead before a <b>value</b>) names the entry with data-text-id beside its {t()}.
import { existsSync, readdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join, relative } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import ts from 'typescript';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const SRC = join(ROOT, 'src');
const OUT = join(SRC, 'testid.gen.ts');

function* walk(dir) {
  for (const e of readdirSync(dir, { withFileTypes: true })) {
    const p = join(dir, e.name);
    if (e.isDirectory()) yield* walk(p);
    else if (/\.tsx?$/.test(e.name) && !/\.(test|spec)\.tsx?$/.test(e.name) && !/\.gen\.ts$/.test(e.name)) yield p;
  }
}

const LITERAL = [
  /data-testid="([^"]+)"/g,
  /data-testid=\{'([^']+)'\}/g,
  /\btestid(?:=|:\s*)["']([^"']+)["']/g,
  /\btestid=\{["']([^"']+)["']\}/g,
];

/** The data-testid={...} expressions on a line, as written. */
function testidExprs(line) {
  const out = [];
  for (let i = line.indexOf('data-testid={'); i >= 0; i = line.indexOf('data-testid={', i + 1)) {
    let depth = 0;
    let j = i + 'data-testid='.length;
    for (; j < line.length; j++) {
      if (line[j] === '{') depth++;
      else if (line[j] === '}' && --depth === 0) break;
    }
    out.push(line.slice(i + 'data-testid={'.length, j));
  }
  return out;
}

/** The component sources of src/ (not tests, not generated files): { file, text }, file relative to the app. */
export function sources(root = ROOT) {
  return [...walk(join(root, 'src'))].map((p) => ({ file: relative(root, p), text: readFileSync(p, 'utf8') }));
}

export function scan(srcs = sources()) {
  const ids = new Set();
  const patterns = new Set();
  for (const { text } of srcs) {
    for (const re of LITERAL) for (const m of text.matchAll(re)) ids.add(m[1]);
    // A file that writes an id from a variable (data-testid={testid}, a helper's argument) or
    // passes one down (testid={`st-${k}`}) names its ids as plain strings: take its kebab-case
    // string literals and its `prefix-${...}` templates. This errs toward too many ids, never
    // too few; a test can still only name a string that is in the app's own source.
    if (/data-testid=\{[A-Za-z_]/.test(text) || /\btestid=\{`/.test(text)) {
      for (const m of text.matchAll(/(['"])([a-z][a-z0-9]*(?:-[a-z0-9]+)+)\1/g)) ids.add(m[2]);
      for (const m of text.matchAll(/`([a-z][a-z0-9]*-[^`]*\$\{[^`]*)`/g)) {
        if (/^[a-z0-9${}.\-_ A-Za-z]+$/.test(m[1]) && !/\s/.test(m[1])) patterns.add(m[1].replace(/\$\{[^}]*\}/g, '*'));
      }
    }
    for (const line of text.split('\n')) {
      for (const expr of testidExprs(line)) {
        for (const m of expr.matchAll(/`([^`]*)`/g)) {
          if (!m[1].includes('${')) { ids.add(m[1]); continue; }
          // `${testid}-x` builds on a prop the caller set; the prop's own ids are literals above.
          patterns.add(m[1].replace(/\$\{[^}]*\}/g, '*'));
        }
        for (const m of expr.matchAll(/'([^']+)'/g)) ids.add(m[1]);
      }
    }
  }
  return { ids: [...ids].sort(), patterns: [...patterns].sort() };
}

const PARSED = new Map();

/** A source file's syntax tree (TSX for .tsx), parsed once per file and text. */
function parse(file, text) {
  const k = `${file}\0${text}`;
  if (!PARSED.has(k)) PARSED.set(k, ts.createSourceFile(file, text, ts.ScriptTarget.Latest, true, file.endsWith('.tsx') ? ts.ScriptKind.TSX : ts.ScriptKind.TS));
  return PARSED.get(k);
}

/** The 1-based line a node starts on. */
function lineOf(sf, n) {
  return sf.getLineAndCharacterOfPosition(n.getStart(sf)).line + 1;
}

const INPUT_TAGS = new Set(['input', 'textarea', 'select', 'button']);
const HANDLERS = /^on(Click|DoubleClick|KeyDown|Change)$/;
const PHRASING = new Set(['b', 'i', 'em', 'strong', 'code', 'kbd', 'small', 'abbr', 'br', 'sup', 'sub', 'wbr', 'u', 's',
  'mark', 'q', 'var', 'samp', 'option', 'optgroup']);

/** A data-testid's expression as a tag: a literal, a template with each ${...} as *, or {expr}. */
function tagOf(init, sf) {
  if (!init) return null;
  if (ts.isStringLiteral(init)) return init.text;
  const e = ts.isJsxExpression(init) ? init.expression : init;
  if (!e) return null;
  if (ts.isStringLiteral(e) || ts.isNoSubstitutionTemplateLiteral(e)) return e.text;
  if (ts.isTemplateExpression(e)) return e.head.text + e.templateSpans.map((x) => '*' + x.literal.text).join('');
  return `{${e.getText(sf)}}`;
}

/** Whether a JSX child is text the element shows: JSX text, or an expression with no JSX in it. */
function showsText(c, sf) {
  if (ts.isJsxText(c)) return c.text.trim() !== '';
  if (!ts.isJsxExpression(c) || !c.expression) return false;
  if (/^(props\.)?children$/.test(c.expression.getText(sf))) return false;
  let jsx = false;
  const v = (x) => { if (ts.isJsxElement(x) || ts.isJsxSelfClosingElement(x) || ts.isJsxFragment(x)) jsx = true; else if (!jsx) ts.forEachChild(x, v); };
  v(c.expression);
  return !jsx;
}

/** Whether an expression is a t() call, or a choice (a ? b : c) between t() calls. */
function isT(e) {
  if (!e) return false;
  if (ts.isParenthesizedExpression(e)) return isT(e.expression);
  if (ts.isConditionalExpression(e)) return isT(e.whenTrue) && isT(e.whenFalse);
  return ts.isCallExpression(e) && ts.isIdentifier(e.expression) && e.expression.text === 't';
}

/** Whether an element spreads the props of one sheet entry or of core text: {...tt(...)}, {...coreText(...)}. */
function spreadsText(o) {
  return o.attributes.properties.some((a) => ts.isJsxSpreadAttribute(a) && /^\(?\s*[^]*\b(tt|coreText)\(/.test(a.expression.getText()));
}

/**
 * Every element site in src/: { tag, kind, at } for each tagged input or output, and the untagged
 * ones. An id passed down (testid="x" on a component, testid: 'x' in a data row) is recorded where
 * it is written, with the kind of the element that draws it.
 */
export function sites(srcs = sources()) {
  const tagged = [];
  const untagged = [];
  const unnamed = [];         // an element whose only text is one sheet entry, with no data-text-id
  const passed = [];          // { tag, at, comp } a component prop, or { tag, at, member: true } a data row
  const compKind = new Map(); // component name -> kind of the element its testid prop reaches
  const memberKinds = new Set(); // kinds of elements drawn with data-testid={x.testid}
  for (const { file, text } of srcs) {
    const sf = parse(file, text);
    const at = (n) => `${file}:${lineOf(sf, n)}`;
    // An object spread into an element ({...props}) tags it when the object is written with 'data-testid'.
    const spreadTag = (o) => {
      for (const a of o.attributes.properties) {
        if (!ts.isJsxSpreadAttribute(a) || !ts.isIdentifier(a.expression)) continue;
        const m = text.match(new RegExp(`(?:const|let)\\s+${a.expression.text}\\s*=\\s*\\{[^]*?'data-testid':\\s*([^,}\\n]+)`));
        if (m) return `{${m[1].trim()}}`;
      }
      return null;
    };
    const visit = (n, comp, inTagged) => {
      if (ts.isFunctionDeclaration(n) && n.name) comp = n.name.text;
      else if (ts.isVariableDeclaration(n) && ts.isIdentifier(n.name) && n.initializer
        && (ts.isArrowFunction(n.initializer) || ts.isFunctionExpression(n.initializer))) comp = n.name.text;
      if (ts.isPropertyAssignment(n) && n.name.getText(sf) === 'testid') {
        const tag = tagOf(n.initializer, sf);
        if (tag && !tag.startsWith('{')) passed.push({ tag, at: at(n), member: true });
      }
      if (ts.isJsxElement(n) || ts.isJsxSelfClosingElement(n)) {
        const o = ts.isJsxElement(n) ? n.openingElement : n;
        const name = o.tagName.getText(sf);
        const attr = (k) => o.attributes.properties.find((a) => ts.isJsxAttribute(a) && a.name.getText(sf) === k);
        if (!/^[a-z]/.test(name)) {
          const p = attr('testid');
          const tag = p && tagOf(p.initializer, sf);
          if (tag && !tag.startsWith('{')) passed.push({ tag, at: at(p), comp: name });
          ts.forEachChild(n, (c) => visit(c, comp, inTagged));
          return;
        }
        const tid = attr('data-testid');
        const tag = tid ? tagOf(tid.initializer, sf) : spreadTag(o);
        const interactive = INPUT_TAGS.has(name) || o.attributes.properties.some((a) => ts.isJsxAttribute(a) && HANDLERS.test(a.name.getText(sf)));
        const shows = (ts.isJsxElement(n) && n.children.some((c) => showsText(c, sf))) || spreadsText(o);
        if (ts.isJsxElement(n) && !attr('data-text-id')) {
          // Its own text (beside any child element, and a {' '}) is one t() entry: a label round its box,
          // a lead before a <b>value</b>, or the whole element.
          const own = n.children.filter((c) => (ts.isJsxText(c) ? c.text.trim() !== ''
            : ts.isJsxExpression(c) && !!c.expression && !(ts.isStringLiteral(c.expression) && c.expression.text.trim() === '')));
          if (own.length === 1 && ts.isJsxExpression(own[0]) && isT(own[0].expression)) unnamed.push({ el: name, at: at(o) });
        }
        const kind = interactive ? 'input' : 'output';
        if (tag) {
          tagged.push({ tag, kind, at: at(tid ?? o) });
          if (/^\{(props\.)?testid\}$/.test(tag) && comp) compKind.set(comp, compKind.get(comp) === 'input' ? 'input' : kind);
          if (/^\{[A-Za-z_]\w*(\?)?\.testid\}$/.test(tag)) memberKinds.add(kind);
        } else if ((interactive || shows) && !(PHRASING.has(name) && inTagged)) {
          untagged.push({ el: name, kind, at: at(o) });
        }
        ts.forEachChild(n, (c) => visit(c, comp, inTagged || !!tag));
        return;
      }
      ts.forEachChild(n, (c) => visit(c, comp, inTagged));
    };
    visit(sf, null, false);
  }
  const memberKind = memberKinds.has('input') ? 'input' : 'output';
  for (const p of passed) tagged.push({ tag: p.tag, kind: p.member ? memberKind : (compKind.get(p.comp) ?? 'output'), at: p.at });
  // A {variable} site is where a passed-down tag lands; the passed tags above name it.
  const byKey = (a, b) => (a.tag < b.tag ? -1 : a.tag > b.tag ? 1 : a.at.localeCompare(b.at, 'en', { numeric: true }));
  return { tagged: tagged.sort(byKey), untagged, unnamed };
}

export function generate(srcs = sources()) {
  const { ids, patterns } = scan(srcs);
  const { tagged } = sites(srcs);
  const q = (s) => `'${s.replace(/\\/g, '\\\\').replace(/'/g, "\\'")}'`;
  return [
    '// Generated by scripts/gen-testids.mjs from the data-testid values in src/. Do not edit;',
    '// run `node scripts/gen-testids.mjs` after adding or renaming an id.',
    '',
    `/** Every data-testid gale-web writes as a literal (${ids.length}). */`,
    'export const TESTIDS = [',
    ...ids.map((id) => `  ${q(id)},`),
    '] as const;',
    '',
    '/** A literal data-testid. */',
    'export type LiteralTestId = (typeof TESTIDS)[number];',
    '',
    `/** The data-testid templates gale-web builds (${patterns.length}): each * is any non-empty text. */`,
    'export const TESTID_PATTERNS = [',
    ...patterns.map((p) => `  ${q(p)},`),
    '] as const;',
    '',
    '/** What a tag is: an input the operator acts on, or an output that shows him something. */',
    "export type TagKind = 'input' | 'output';",
    '',
    '/**',
    ` * Every place a tag is drawn (${tagged.length}): the tag (a literal, a template with * for each \${...},`,
    ' * or {expression} where a passed-down tag lands), its kind, and the file:line that draws it.',
    ' */',
    'export const TESTID_SITES: readonly { tag: string; kind: TagKind; at: string }[] = [',
    ...tagged.map((t) => `  { tag: ${q(t.tag)}, kind: '${t.kind}', at: ${q(t.at)} },`),
    '];',
    '',
  ].join('\n');
}

// ---------------------------------------------------------------------------------------------------
// The sheet checks (ui-review PLAN.md, Phase 0, design point 7; Task 0.3). `check` runs them after the
// tag check, over the components (src/, not tests), the sheets (sheets/<profile>/<group>.json) and the
// style sheets (src/**/*.css). Each returns faults { check, at, msg }, `at` a file:line (or the sheet
// key's file:line), so a fault names where to fix it:
//
//   missing-tag    an input or output with no data-testid; a t() or fmt() call that names no entry
//   text-id        an output whose own text is one sheet entry, drawn with t() and no data-text-id
//   unused-tag     a text, key, format or layout entry no component reads
//   literal        an operator string written in a component, not read from the sheet
//   slots          a t(), tt() or fmt() call that does not give a {name} some profile's entry holds,
//                  or gives one no profile's entry holds (profiles may use different subsets); an
//                  entry no call site shows (spread slots, an unread tag, a key's words) whose
//                  {names} differ between profiles; a key's {name} that no key helper call gives
//   key-collision  two actions of one action list bound to one key, or an action on a frame F-key
//   contrast       a text colour on its background below WCAG 2.x AA (4.5:1), per theme and profile
//   canonical      a sheet not in canonical form, or the profiles not holding the same keys
//
// The checks read the source as text and syntax, as the tag check above does; they never run it.

/** Every .css file under src/: { file, text }. */
export function styleSources(root = ROOT) {
  const out = [];
  const go = (dir) => {
    for (const e of readdirSync(dir, { withFileTypes: true })) {
      const p = join(dir, e.name);
      if (e.isDirectory()) go(p);
      else if (e.name.endsWith('.css')) out.push({ file: relative(root, p), text: readFileSync(p, 'utf8') });
    }
  };
  go(join(root, 'src'));
  return out.sort((a, b) => a.file.localeCompare(b.file));
}

/** The language shipped and the default: where an entry another language lacks is read (src/sheet.ts DEFAULT_LANG). */
export const DEFAULT_LANG = 'en';

/** What a profile's files hold, and what a language's files hold (src/sheet.ts). */
const PROFILE_SECTIONS = ['keys', 'layout', 'look'];
const LANG_SECTIONS = ['text', 'formats'];
/** What a language other than the default also holds: the label and help of a key (src/sheet.ts, #165). */
const LANG_SECTIONS_OTHER = ['text', 'formats', 'keys'];

/** The .json files of a directory, as { group: { file, text } }; [] when it is not there. */
function jsonFiles(root, rel) {
  const dir = join(root, rel);
  const out = {};
  if (!existsSync(dir)) return out;
  for (const f of readdirSync(dir).filter((x) => x.endsWith('.json')).sort()) {
    out[f.slice(0, -'.json'.length)] = { file: `${rel}/${f}`, text: readFileSync(join(dir, f), 'utf8') };
  }
  return out;
}

/** The directories of a directory: [] when it is not there. */
function subdirs(root, rel) {
  const dir = join(root, rel);
  if (!existsSync(dir)) return [];
  return readdirSync(dir, { withFileTypes: true }).filter((e) => e.isDirectory()).map((e) => e.name).sort();
}

/**
 * Each profile's sheet files, as written: { [profile]: { [group]: { file, text } } }. A profile's own files
 * are sheets/<profile>/<group>.json (keys, layout, look); its default-language words are
 * lang/en/<profile>/<group>.json, under the group name en/<group> (text, formats). The checks over entries
 * and keys read both, as src/sheet.ts joins them.
 */
export function sheetSources(root = ROOT) {
  const out = {};
  for (const p of subdirs(root, 'sheets')) {
    out[p] = jsonFiles(root, `sheets/${p}`);
    for (const [g, f] of Object.entries(jsonFiles(root, `lang/${DEFAULT_LANG}/${p}`))) out[p][`${DEFAULT_LANG}/${g}`] = f;
  }
  return out;
}

/**
 * The languages other than the default, as written: { [code]: { [profile]: { [group]: { file, text } } } }.
 * The shipped ones are lang/<code>/<profile>/<group>.json. The test languages (tests/test-lang, never shipped)
 * are checked the same way: they prove a language can pass every check.
 */
export function langSources(root = ROOT) {
  const out = {};
  for (const base of ['lang', 'tests/test-lang']) {
    for (const code of subdirs(root, base).filter((c) => base !== 'lang' || c !== DEFAULT_LANG)) {
      out[code] = {};
      for (const p of subdirs(root, `${base}/${code}`)) out[code][p] = jsonFiles(root, `${base}/${code}/${p}`);
    }
  }
  return out;
}

/** The whole tree the checks read. Tests pass a tree of their own. */
export function tree(root = ROOT) {
  return { src: sources(root), sheets: sheetSources(root), langs: langSources(root), css: styleSources(root) };
}

const SECTIONS = ['formats', 'keys', 'layout', 'look', 'text'];
const SLOT = /\{(\w+)\}/g;
const slotsIn = (s) => new Set([...String(s).matchAll(SLOT)].map((m) => m[1]));
const setStr = (s) => `{${[...s].sort().join(', ')}}`;

/** The line each key of a JSON text is written on: 'a\0b\0c' (the path of keys) -> line. */
function keyLines(text) {
  const out = new Map();
  const stack = [];
  let pending = null;
  let line = 1;
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (c === '\n') line++;
    else if (c === '"') {
      let j = i + 1;
      for (; j < text.length && text[j] !== '"'; j++) if (text[j] === '\\') j++;
      const s = JSON.parse(text.slice(i, j + 1));
      let k = j + 1;
      while (k < text.length && /\s/.test(text[k])) k++;
      if (text[k] === ':') {
        pending = s;
        out.set([...stack.filter((x) => x !== null), s].join('\0'), line);
      }
      i = j;
    } else if (c === '{' || c === '[') { stack.push(pending); pending = null; }
    else if (c === '}' || c === ']') stack.pop();
  }
  return out;
}

/** A value in canonical form: keys sorted, one entry per line, a two-space indent. */
function canonical(v, ind = '') {
  const inner = ind + '  ';
  if (Array.isArray(v)) return v.length ? `[\n${v.map((x) => inner + canonical(x, inner)).join(',\n')}\n${ind}]` : '[]';
  if (v && typeof v === 'object') {
    const ks = Object.keys(v).sort();
    return ks.length ? `{\n${ks.map((k) => `${inner}${JSON.stringify(k)}: ${canonical(v[k], inner)}`).join(',\n')}\n${ind}}` : '{}';
  }
  return JSON.stringify(v);
}

/** Every key path of a parsed sheet file (objects only; a list is one value). */
function keyPaths(v, pre = [], out = []) {
  if (v && typeof v === 'object' && !Array.isArray(v)) {
    for (const [k, x] of Object.entries(v)) { out.push([...pre, k].join('\0')); keyPaths(x, [...pre, k], out); }
  }
  return out;
}

/**
 * Each profile's sheet, joined as src/sheet.ts joins it, with where each entry is written:
 * { [profile]: { s: { formats, keys, layout, look, text }, at(section, key, action?) -> file:line } }.
 * A file that does not parse is left out here; the canonical check reports it.
 */
export function joinSheets(sheets) {
  const out = {};
  for (const [p, groups] of Object.entries(sheets)) {
    const s = Object.fromEntries(SECTIONS.map((x) => [x, {}]));
    const where = new Map();
    for (const { file, text } of Object.values(groups)) {
      let raw;
      try { raw = JSON.parse(text); } catch { continue; }
      const lines = keyLines(text);
      for (const [section, entries] of Object.entries(raw)) {
        if (!s[section] || !entries || typeof entries !== 'object') continue;
        for (const [k, v] of Object.entries(entries)) {
          s[section][k] = v;
          where.set(`${section}\0${k}`, `${file}:${lines.get(`${section}\0${k}`) ?? 1}`);
          if (section === 'keys' && v && typeof v === 'object') {
            for (const a of Object.keys(v)) where.set(`${section}\0${k}\0${a}`, `${file}:${lines.get(`${section}\0${k}\0${a}`) ?? 1}`);
          }
        }
      }
    }
    out[p] = { s, at: (...path) => where.get(path.join('\0')) ?? `sheets/${p}` };
  }
  return out;
}

/** The faults of one sheet file's form: canonical JSON (sorted keys, 2-space indent, trailing newline). */
function formFaults(file, text, add) {
  let v;
  try { v = JSON.parse(text); } catch (e) { add(`${file}:1`, `not JSON: ${e.message}`); return null; }
  const want = canonical(v) + '\n';
  if (text !== want) {
    const a = text.split('\n');
    const b = want.split('\n');
    let i = 0;
    while (i < a.length && a[i] === b[i]) i++;
    const why = i >= b.length - 1 && text.startsWith(want.slice(0, -1)) ? 'no trailing newline, or text after the end'
      : `want ${JSON.stringify(b[i] ?? '')}`;
    add(`${file}:${i + 1}`, `not canonical (sorted keys, 2-space indent, trailing newline): ${why}`);
  }
  return v;
}

/** A file holds the sections its tree allows: a profile's keys, layout and look; a language's text and formats. */
function sectionFaults(file, v, lines, allowed, what, add) {
  for (const sec of Object.keys(v)) {
    if (!allowed.includes(sec)) add(`${file}:${lines.get(sec) ?? 1}`, `${what} holds ${allowed.join(', ').replace(/, ([^,]*)$/, ' and $1')}, not ${sec}`);
  }
}

/**
 * What the new profile's sheets hold that classic's do not (the sheet test's NEW_ONLY, src/sheet.test.ts): a screen built
 * in a chosen alternative (UI review Phase 7) adds its keys and layout lists, which classic, pinned to its snapshot, never
 * gains. A path or its descendants, dotted. Words are never listed: both profiles word every entry.
 */
const NEW_ONLY = [
  'keys.compose.more', // MSG-COMPOSE (E15): the key that opens the folded rows
  'layout.compose-standard', // MSG-COMPOSE (E15): the fields the standards set, which stay in view
];
const newOnly = (path) => NEW_ONLY.some((x) => path === x || path.startsWith(`${x}.`));

/** Check 7: each sheet file is canonical JSON in its own tree, and every profile holds the same files and keys. */
export function checkCanonical(sheets) {
  const faults = [];
  const add = (at, msg) => faults.push({ check: 'canonical', at, msg });
  const parsed = {};
  for (const [p, groups] of Object.entries(sheets)) {
    parsed[p] = {};
    for (const [g, { file, text }] of Object.entries(groups)) {
      const v = formFaults(file, text, add);
      if (v === null) continue;
      const lines = keyLines(text);
      parsed[p][g] = { file, v, lines };
      if (g.startsWith(`${DEFAULT_LANG}/`)) sectionFaults(file, v, lines, LANG_SECTIONS, 'a language file', add);
      else sectionFaults(file, v, lines, PROFILE_SECTIONS, 'a profile file', add);
    }
  }
  const profiles = Object.keys(parsed);
  const groups = new Set(profiles.flatMap((p) => Object.keys(sheets[p])));
  for (const g of [...groups].sort()) {
    for (const p of profiles) {
      if (!sheets[p][g]) add(`sheets/${p}`, `has no ${g}.json, which ${profiles.filter((q) => sheets[q][g]).join(', ')} has`);
    }
    const have = profiles.filter((p) => parsed[p][g]);
    const paths = Object.fromEntries(have.map((p) => [p, new Set(keyPaths(parsed[p][g].v))]));
    for (const p of have) {
      for (const q of have) {
        if (p === q) continue;
        for (const k of paths[p]) {
          if (!paths[q].has(k) && !(p === 'new' && q === 'classic' && newOnly(k.split('\0').join('.')))) add(`${parsed[p][g].file}:${parsed[p][g].lines.get(k) ?? 1}`, `${k.split('\0').join('.')} is in ${p}, not in ${q}`);
        }
      }
    }
  }
  return faults;
}

/**
 * Check 9 (#166): each language other than the default. Its files are canonical, hold text, formats and the label and help of keys only, and
 * word only profiles that exist. It may leave an entry out (the screens then draw the default's and say so), but
 * it may not hold an entry the default language does not have (an unused tag), and an entry it has names the
 * same {slots} as the default's, in any order. The colours are the profile's, so contrast is checked once per
 * profile (check 6), whatever the language.
 */
export function checkLanguages(joined, langs) {
  const faults = [];
  const add = (check, at, msg) => faults.push({ check, at, msg });
  for (const [code, profiles] of Object.entries(langs ?? {})) {
    for (const [p, groups] of Object.entries(profiles)) {
      if (!joined[p]) { add('canonical', `${Object.values(groups)[0]?.file ?? code}:1`, `${code} words a profile that does not exist: ${p}`); continue; }
      const seen = {};
      for (const { file, text } of Object.values(groups)) {
        const v = formFaults(file, text, (at, msg) => add('canonical', at, msg));
        if (v === null) continue;
        const lines = keyLines(text);
        sectionFaults(file, v, lines, LANG_SECTIONS_OTHER, 'a language file', (at, msg) => add('canonical', at, msg));
        for (const [table, acts] of Object.entries(v.keys ?? {})) {
          for (const [a, e] of Object.entries(acts ?? {})) {
            const at = `${file}:${lines.get(`keys\0${table}\0${a}`) ?? 1}`;
            const name = `key '${table}.${a}'`;
            if (seen[`keys.${table}.${a}`]) add('canonical', at, `${name} is in two ${code} files`);
            seen[`keys.${table}.${a}`] = true;
            const base = joined[p].s.keys[table]?.[a];
            if (base === undefined) { add('unused-tag', at, `${name} is in ${code}, and no key of the ${p} profile has it`); continue; }
            for (const w of Object.keys(e ?? {})) {
              if (w !== 'label' && w !== 'help') { add('canonical', at, `${name} in ${code} holds ${w}; a language words label and help only`); continue; }
              if (base[w] === undefined) { add('unused-tag', at, `${name} has no ${w} in the ${p} profile`); continue; }
              const x = [...slotsIn(e[w])].sort().join(', ');
              const y = [...slotsIn(base[w])].sort().join(', ');
              if (x !== y) add('slots', at, `${name} ${w} has slots {${x}} in ${code}, {${y}} in the ${p} profile`);
            }
          }
        }
        for (const sec of LANG_SECTIONS) {
          for (const [k, w] of Object.entries(v[sec] ?? {})) {
            const at = `${file}:${lines.get(`${sec}\0${k}`) ?? 1}`;
            const name = sec === 'text' ? `text '${k}'` : `format '${k}'`;
            if (seen[`${sec}.${k}`]) add('canonical', at, `${name} is in two ${code} files`);
            seen[`${sec}.${k}`] = true;
            const en = joined[p].s[sec][k];
            if (en === undefined) { add('unused-tag', at, `${name} is in ${code}, and no entry of ${DEFAULT_LANG} has it (${p})`); continue; }
            const a = [...slotsIn(w)].sort().join(', ');
            const b = [...slotsIn(en)].sort().join(', ');
            if (a !== b) add('slots', at, `${name} has slots {${a}} in ${code}, {${b}} in ${DEFAULT_LANG} (${p})`);
          }
        }
      }
    }
  }
  return faults;
}

/** A tag argument as the entries it names: a literal, a template (each ${...} any text), or a ?: of those. */
function tagsNamed(arg, keys) {
  if (!arg) return null;
  if (ts.isParenthesizedExpression(arg)) return tagsNamed(arg.expression, keys);
  if (ts.isStringLiteral(arg) || ts.isNoSubstitutionTemplateLiteral(arg)) return { tags: [arg.text], literal: true };
  if (ts.isTemplateExpression(arg)) {
    const esc = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    const re = new RegExp(`^${esc(arg.head.text)}${arg.templateSpans.map((x) => `.+${esc(x.literal.text)}`).join('')}$`);
    return { tags: keys.filter((k) => re.test(k)), literal: false, pattern: arg.getText() };
  }
  if (ts.isConditionalExpression(arg)) {
    const a = tagsNamed(arg.whenTrue, keys);
    const b = tagsNamed(arg.whenFalse, keys);
    if (!a || !b) return null;
    return { tags: [...a.tags, ...b.tags], literal: a.literal && b.literal, parts: [a, b] };
  }
  return null;
}

/** The slot names an object literal gives, or null when it cannot be read (a spread, a computed name, a variable). */
function slotsGiven(arg) {
  if (!arg) return new Set();
  if (!ts.isObjectLiteralExpression(arg)) return null;
  const out = new Set();
  for (const p of arg.properties) {
    if (ts.isShorthandPropertyAssignment(p)) out.add(p.name.text);
    else if (ts.isPropertyAssignment(p) && (ts.isIdentifier(p.name) || ts.isStringLiteral(p.name))) out.add(p.name.text);
    else return null;
  }
  return out;
}

/** The local names a file imports from the sheet module, by the export they stand for. */
function sheetImports(sf) {
  const out = new Map();
  for (const st of sf.statements) {
    if (!ts.isImportDeclaration(st) || !ts.isStringLiteral(st.moduleSpecifier)) continue;
    if (!/(^|\/)sheet$/.test(st.moduleSpecifier.text)) continue;
    const nb = st.importClause?.namedBindings;
    if (!nb || !ts.isNamedImports(nb)) continue;
    for (const e of nb.elements) out.set(e.name.text, (e.propertyName ?? e.name).text);
  }
  return out;
}

/**
 * Checks 1 (its sheet half) and 4: each t(tag, slots) and fmt(kind, slots) names an entry in every
 * profile, gives every {name} that any profile's entry holds, and gives none that no profile's entry
 * holds. An entry may use any subset of the slots its call gives, so profiles may differ in which
 * slots their words use (Phase 1: a profile is free in its wording). A call that names one of several
 * entries (tag ? 'a' : 'b') gives every slot of each and none that no profile's entry holds; a tag
 * built from a template (`prec-${k}`) gives none that no entry it matches holds, in any profile. A tag
 * held in a variable, or slots spread from another object, cannot be read: those calls are counted,
 * not judged at the call. tt() is judged as t() is.
 *
 * Where no call site shows the slots, the entry keeps the same {names} in every profile:
 * - an entry a call with spread slots names (its exact tags);
 * - an entry a call whose tag cannot be read may draw: every entry of that section (text, or formats
 *   for fmt) that no call with a readable tag names. Such calls draw from a table or a variable
 *   (t(MODE_TAGS[m]), t(tag)), whose entries the readable calls do not reach;
 * - a key table's label, help and show.
 * And a {name} in a key's label, help or show, in any profile, needs a key helper call that names the
 * action and gives it (keyWords, keyed and keyDef take the slots third, act fifth; sheetKey and a
 * one-table alias give none); a call whose slots cannot be read does not count, and every readable
 * call must give it.
 */
const KEY_SLOT_ARG = new Map([['keyWords', 2], ['keyed', 2], ['keyDef', 2], ['act', 4], ['sheetKey', -1]]);

export function checkSlots(srcs, joined, resolver = keyResolver(srcs)) {
  const faults = [];
  const profiles = Object.keys(joined);
  const stats = { calls: 0, unread: 0 };
  // Entries a call with a readable tag names; exact tags of calls whose slots cannot be read; and
  // whether a call whose tag cannot be read draws from a section.
  const namedBy = { text: new Set(), formats: new Set() };
  const spreadTags = { text: new Set(), formats: new Set() };
  const unreadTag = { text: false, formats: false };
  // At each call.
  const lists = new Map();
  const keyList = (p, section) => {
    const k = `${p}\0${section}`;
    if (!lists.has(k)) lists.set(k, Object.keys(joined[p].s[section]));
    return lists.get(k);
  };
  for (const { file, text } of srcs) {
    if (!/\b(t|tt|fmt)\b/.test(text)) continue;
    const sf = parse(file, text);
    const imp = sheetImports(sf);
    const fns = new Map([...imp].filter(([, ex]) => ex === 't' || ex === 'tt' || ex === 'fmt'));
    if (!fns.size) continue;
    const visit = (n) => {
      if (ts.isCallExpression(n) && ts.isIdentifier(n.expression) && fns.has(n.expression.text)) {
        const section = fns.get(n.expression.text) === 'fmt' ? 'formats' : 'text';
        const fn = fns.get(n.expression.text);
        stats.calls++;
        const at = `${file}:${lineOf(sf, n)}`;
        const given = slotsGiven(n.arguments[1]);
        // Every slot any profile's entry for the names holds: a given slot outside it is drawn nowhere.
        const used = new Set();
        for (const p of profiles) {
          const nm = tagsNamed(n.arguments[0], keyList(p, section));
          if (!nm) break;
          for (const tag of nm.tags) if (tag in joined[p].s[section]) for (const x of slotsIn(joined[p].s[section][tag])) used.add(x);
        }
        let named = null;
        const extraSeen = new Set();
        for (const p of profiles) {
          const entries = joined[p].s[section];
          named = tagsNamed(n.arguments[0], keyList(p, section));
          if (!named) break;
          if (!named.tags.length) {
            faults.push({ check: 'missing-tag', at, msg: `${fn}(${named.pattern}) names no ${section} entry in ${p}` });
            continue;
          }
          const missing = named.tags.filter((tag) => !(tag in entries));
          for (const tag of missing) faults.push({ check: 'missing-tag', at, msg: `${fn}('${tag}') names no ${section} entry in ${p}` });
          if (!given || missing.length) continue;
          const name = named.literal ? named.tags.map((x) => `'${x}'`).join(' or ') : named.pattern;
          // A slot no profile's entry it names holds is drawn nowhere.
          const extra = [...given].filter((x) => !used.has(x) && !extraSeen.has(x));
          for (const x of extra) extraSeen.add(x);
          if (extra.length) faults.push({ check: 'slots', at, msg: `${fn}(${name}) gives ${setStr(extra)}, which no entry it names holds in any profile` });
          // A slot an entry holds and the call does not give is drawn as {name}. A template may name
          // entries the code never reaches with it, so only literal tags are judged for this.
          if (!named.literal) continue;
          for (const tag of named.tags) {
            const lack = [...slotsIn(entries[tag])].filter((x) => !given.has(x));
            if (lack.length) faults.push({ check: 'slots', at, msg: `${fn}('${tag}') does not give ${setStr(lack)}, which the entry (${joined[p].at(section, tag)}) holds, in ${p}` });
          }
        }
        if (!named) unreadTag[section] = true;
        else for (const tag of named.tags) { namedBy[section].add(tag); if (!given) spreadTags[section].add(tag); }
        if (!named || !given) stats.unread++;
      }
      ts.forEachChild(n, visit);
    };
    visit(sf);
  }
  // Where no call site shows the slots: the same {names} in every profile.
  const sameIn = (name, path, get) => {
    const [first, ...rest] = profiles;
    const str = (v) => (typeof v === 'string' ? v : '');
    const a = slotsIn(str(get(joined[first].s)));
    for (const p of rest) {
      const b = slotsIn(str(get(joined[p].s)));
      if (a.size !== b.size || [...a].some((x) => !b.has(x))) {
        faults.push({ check: 'slots', at: joined[p].at(...path), msg: `${name} has slots ${setStr(b)} in ${p}, ${setStr(a)} in ${first}, and no call site shows its slots` });
      }
    }
  };
  if (profiles.length > 1) {
    for (const section of ['text', 'formats']) {
      const keys = Object.keys(joined[profiles[0]].s[section]);
      const equal = new Set(spreadTags[section]);
      if (unreadTag[section]) for (const k of keys) if (!namedBy[section].has(k)) equal.add(k);
      for (const k of [...equal].sort()) sameIn(`${section === 'text' ? 'text' : 'format'} '${k}'`, [section, k], (s) => s[section][k]);
    }
    for (const [tb, acts] of Object.entries(joined[profiles[0]].s.keys)) {
      for (const a of Object.keys(acts ?? {})) {
        for (const prop of ['label', 'help', 'show']) sameIn(`key ${tb}.${a}.${prop}`, ['keys', tb, a], (s) => s.keys[tb]?.[a]?.[prop]);
      }
    }
  }
  // A {name} in a key's words needs a key helper call that gives it.
  const keyCalls = new Map(); // table\0action -> [Set of given slots, or null when unreadable]
  for (const { file, sf } of resolver.trees) {
    const al = resolver.aliases.get(file) ?? new Map();
    const visit = (n) => {
      if (ts.isCallExpression(n) && ts.isIdentifier(n.expression)) {
        const f = n.expression.text;
        let table = null;
        let actArg = null;
        let given = new Set();
        if (KEY_SLOT_ARG.has(f) && n.arguments[0] && ts.isStringLiteral(n.arguments[0])) {
          table = n.arguments[0].text;
          actArg = n.arguments[1];
          const i = KEY_SLOT_ARG.get(f);
          given = i < 0 ? new Set() : slotsGiven(n.arguments[i]);
        } else if (al.has(f)) {
          table = al.get(f);
          actArg = n.arguments[0];
        }
        const named = table !== null && actArg ? tagsNamed(actArg, []) : null;
        if (named && named.literal) {
          const acts = named.parts ? named.parts.flatMap((x) => x.tags) : named.tags;
          for (const a of acts) {
            const k = `${table}\0${a}`;
            if (!keyCalls.has(k)) keyCalls.set(k, []);
            keyCalls.get(k).push(given);
          }
        }
      }
      ts.forEachChild(n, visit);
    };
    visit(sf);
  }
  for (const p of profiles) {
    for (const [tb, acts] of Object.entries(joined[p].s.keys)) {
      for (const [a, e] of Object.entries(acts ?? {})) {
        const want = new Set();
        for (const prop of ['label', 'help', 'show']) if (e && typeof e[prop] === 'string') for (const x of slotsIn(e[prop])) want.add(x);
        if (!want.size) continue;
        const readable = (keyCalls.get(`${tb}\0${a}`) ?? []).filter(Boolean);
        const lack = readable.length ? [...want].filter((x) => readable.some((g) => !g.has(x))) : [...want];
        if (lack.length) {
          faults.push({ check: 'slots', at: joined[p].at('keys', tb, a), msg: `key ${tb}.${a} uses ${setStr(lack)}, which ${readable.length ? 'a key helper call naming it does not give' : 'no key helper call naming it gives'}, in ${p}` });
        }
      }
    }
  }
  return { faults, stats };
}

/** Whether `word` is written in `text` as a string: 'word', "word" or `word`. */
const quoted = (text, word) => text.includes(`'${word}'`) || text.includes(`"${word}"`) || text.includes(`\`${word}\``);

/** Whether a template in `text` builds `word` from a prefix of it cut at a . or - (`radio.viewword.${..}`). */
function prefixed(text, word) {
  for (let i = 0; i < word.length; i++) if ((word[i] === '.' || word[i] === '-') && text.includes(`\`${word.slice(0, i + 1)}\${`)) return true;
  return false;
}

/** The key-table objects the components build: NAME -> table, from keyTable('t', ..) and getter tables. */
const KEY_HELPERS = new Set(['keyWords', 'keyed', 'keyDef', 'sheetKey', 'act']);

/**
 * How the components name a key-table action, read from their syntax: the helpers over keyWords
 * (helper('table', 'action', ..)), one-table aliases (const c = (name) => sheetKey('compose', name)),
 * and key-table objects (X = keyTable('table', { action: .. }) and objects of getters over a helper or
 * an alias). Object names are global, because the tables are exported and spread in other files.
 */
function keyResolver(srcs) {
  const objects = new Map(); // NAME -> Map(member -> { table, action })
  const aliases = new Map(); // file -> Map(name -> table)
  const trees = srcs.map(({ file, text }) => ({ file, sf: parse(file, text) }));
  for (const { file, sf } of trees) {
    const al = new Map();
    const visit = (n) => {
      if (ts.isVariableDeclaration(n) && ts.isIdentifier(n.name) && n.initializer && ts.isArrowFunction(n.initializer)) {
        const f = n.initializer;
        const body = ts.isCallExpression(f.body) ? f.body : null;
        const p0 = f.parameters[0]?.name;
        if (body && ts.isIdentifier(body.expression) && KEY_HELPERS.has(body.expression.text) && p0 && ts.isIdentifier(p0)
          && body.arguments[0] && ts.isStringLiteral(body.arguments[0]) && body.arguments[1] && ts.isIdentifier(body.arguments[1])
          && body.arguments[1].text === p0.text) al.set(n.name.text, body.arguments[0].text);
      }
      ts.forEachChild(n, visit);
    };
    visit(sf);
    aliases.set(file, al);
  }
  const resolveCall = (file, c) => {
    if (!ts.isCallExpression(c) || !ts.isIdentifier(c.expression)) return null;
    const name = c.expression.text;
    const al = aliases.get(file);
    if (KEY_HELPERS.has(name) && c.arguments[0] && ts.isStringLiteral(c.arguments[0])) return { table: c.arguments[0].text, name: c.arguments[1] };
    if (al?.has(name)) return { table: al.get(name), name: c.arguments[0] };
    return null;
  };
  for (const { file, sf } of trees) {
    const visit = (n) => {
      if (ts.isVariableDeclaration(n) && ts.isIdentifier(n.name) && n.initializer) {
        let init = n.initializer;
        while (ts.isSatisfiesExpression(init) || ts.isAsExpression(init)) init = init.expression;
        const m = new Map();
        if (ts.isCallExpression(init) && ts.isIdentifier(init.expression) && init.expression.text === 'keyTable'
          && init.arguments[0] && ts.isStringLiteral(init.arguments[0]) && init.arguments[1] && ts.isObjectLiteralExpression(init.arguments[1])) {
          for (const p of init.arguments[1].properties) if (p.name && ts.isIdentifier(p.name)) m.set(p.name.text, { table: init.arguments[0].text, action: p.name.text });
        } else if (ts.isObjectLiteralExpression(init)) {
          for (const p of init.properties) {
            if (!ts.isGetAccessorDeclaration(p) || !p.name || !ts.isIdentifier(p.name)) continue;
            const ret = p.body?.statements.find(ts.isReturnStatement)?.expression;
            const r = ret && resolveCall(file, ret);
            if (r && r.name && ts.isStringLiteral(r.name)) m.set(p.name.text, { table: r.table, action: r.name.text });
          }
        }
        if (m.size) objects.set(n.name.text, m);
      }
      ts.forEachChild(n, visit);
    };
    visit(sf);
  }
  /** An action-list element as the actions it can be: [{ table, action }], or null when not a sheet action. */
  const element = (file, e) => {
    const names = (table, arg) => {
      if (!arg) return null;
      const t = tagsNamed(arg, []);
      if (t && t.literal) return t.parts ? t.parts.flatMap((x) => x.tags) : t.tags;
      if (ts.isStringLiteral(arg)) return [arg.text];
      return null;
    };
    const fromExpr = (x) => {
      const r = resolveCall(file, x);
      if (r) { const ns = names(r.table, r.name); return ns && ns.map((a) => ({ table: r.table, action: a })); }
      if (ts.isPropertyAccessExpression(x) && ts.isIdentifier(x.expression) && objects.has(x.expression.text)) {
        const hit = objects.get(x.expression.text).get(x.name.text);
        return hit ? [hit] : null;
      }
      return null;
    };
    const direct = fromExpr(e);
    if (direct) return { acts: direct, key: null };
    if (!ts.isObjectLiteralExpression(e)) return null;
    let acts = null;
    let key = null;
    for (const p of e.properties) {
      if (ts.isSpreadAssignment(p)) acts = fromExpr(p.expression) ?? acts;
      else if (ts.isPropertyAssignment(p) && p.name.getText() === 'key' && ts.isStringLiteral(p.initializer)) key = p.initializer.text;
    }
    return acts ? { acts, key } : null;
  };
  return { trees, objects, aliases, element };
}

/**
 * Check 5: per profile, no two actions of one action list share a key, and no action takes a key the
 * frame binds on every screen (key table 'fkeys'). An action list is an array literal of actions: its
 * elements are drawn and routed together. A list built in parts (a ?: of two arrays, a spread of a
 * conditional array) is judged part by part, because the parts are shown in turn, never together.
 */
export function checkKeys(srcs, joined, resolver = keyResolver(srcs)) {
  const faults = [];
  const stats = { lists: 0 };
  const lists = [];
  for (const { file, sf } of resolver.trees) {
    const visit = (n) => {
      if (ts.isArrayLiteralExpression(n)) {
        const els = [];
        for (const e of n.elements) {
          if (ts.isSpreadElement(e)) continue;
          const r = resolver.element(file, e);
          if (r) els.push({ ...r, at: `${file}:${lineOf(sf, e)}` });
        }
        if (els.length) lists.push({ at: `${file}:${lineOf(sf, n)}`, els });
      }
      ts.forEachChild(n, visit);
    };
    visit(sf);
  }
  stats.lists = lists.filter((l) => l.els.length > 1).length;
  for (const [p, { s }] of Object.entries(joined)) {
    const fkeys = new Map(Object.entries(s.keys.fkeys ?? {}).map(([a, e]) => [e?.key, a]));
    for (const l of lists) {
      const keysOf = l.els.map((el) => new Set(el.key !== null ? [el.key]
        : el.acts.map((a) => s.keys[a.table]?.[a.action]?.key).filter((k) => typeof k === 'string')));
      const name = (el) => el.acts.map((a) => `${a.table}.${a.action}`).join(' | ');
      for (let i = 0; i < l.els.length; i++) {
        for (const k of keysOf[i]) {
          if (fkeys.has(k) && !l.els[i].acts.some((a) => a.table === 'fkeys')) {
            faults.push({ check: 'key-collision', at: l.els[i].at, msg: `${name(l.els[i])} takes ${k}, the frame's ${fkeys.get(k)} key, in ${p}` });
          }
        }
        for (let j = i + 1; j < l.els.length; j++) {
          const both = [...keysOf[i]].filter((k) => keysOf[j].has(k));
          for (const k of both) {
            faults.push({ check: 'key-collision', at: l.els[j].at, msg: `${name(l.els[j])} and ${name(l.els[i])} (${l.els[i].at}) are both ${k} in one action list (${l.at}), in ${p}` });
          }
        }
      }
    }
  }
  return { faults, stats };
}

/**
 * Check 2: every text, key, format and layout entry is read by a component. An entry is read when a
 * component writes its name as a string ('tag'), or builds it from a prefix cut at a . or -
 * (`radio.viewword.${w}`), as the vocab audit's sheet coverage pass places a word
 * (tools/ui_audit/sheet.py, vocab.py sheet_coverage_records). The names a layout lists count as
 * written wherever the layout is read (layoutOf('help-frame') lists actions of 'radio-HELP-frame').
 * A key-table action is read when a file that names its table (a string, or a key-table object or
 * alias over it) names the action: a string, a member (.action), or a property (action:). This errs
 * toward "read", never toward a false fault.
 */
export function checkUnused(srcs, joined, resolver = keyResolver(srcs)) {
  const faults = [];
  // Every string the components write, and every template's text before its first ${...}.
  const strings = new Set();
  const heads = new Set();
  for (const { sf } of resolver.trees) {
    const visit = (n) => {
      if (ts.isStringLiteral(n) || ts.isNoSubstitutionTemplateLiteral(n)) strings.add(n.text);
      else if (ts.isTemplateExpression(n)) heads.add(n.head.text);
      ts.forEachChild(n, visit);
    };
    visit(sf);
  }
  const writes = (word) => strings.has(word);
  const builds = (word) => {
    for (let i = 0; i < word.length; i++) if ((word[i] === '.' || word[i] === '-') && heads.has(word.slice(0, i + 1))) return true;
    return false;
  };
  const reported = new Set();
  for (const [p, { s, at }] of Object.entries(joined)) {
    const listed = new Set();
    for (const [name, list] of Object.entries(s.layout)) if (writes(name) && Array.isArray(list)) for (const x of list) listed.add(String(x));
    const read = (word) => writes(word) || builds(word) || listed.has(word);
    const add = (path, msg) => {
      const key = path.join('\0');
      if (reported.has(key)) return;
      reported.add(key);
      faults.push({ check: 'unused-tag', at: at(...path), msg: `${msg} (${p})` });
    };
    for (const k of Object.keys(s.text)) if (!read(k)) add(['text', k], `text '${k}' is read by no component`);
    for (const k of Object.keys(s.formats)) if (!read(k)) add(['formats', k], `format '${k}' is read by no component`);
    for (const k of Object.keys(s.layout)) if (!writes(k)) add(['layout', k], `layout '${k}' is read by no component`);
    for (const [table, acts] of Object.entries(s.keys)) {
      const names = [...resolver.objects].filter(([, m]) => [...m.values()].some((x) => x.table === table)).map(([n]) => n);
      for (const [file, al] of resolver.aliases) for (const [n, tb] of al) if (tb === table) names.push(n);
      const files = srcs.filter((x) => quoted(x.text, table) || names.some((n) => new RegExp(`\\b${n}\\b`).test(x.text)));
      if (!files.length) { add(['keys', table], `key table '${table}' is read by no component`); continue; }
      for (const a of Object.keys(acts ?? {})) {
        const esc = a.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
        const member = /^[A-Za-z_]\w*$/.test(a) ? new RegExp(`(?:\\.${esc}\\b|[{,\\s]${esc}\\s*:)`) : null;
        const ok = listed.has(a) || files.some((x) => quoted(x.text, a) || prefixed(x.text, a) || (member && member.test(x.text)));
        if (!ok) add(['keys', table, a], `key ${table}.${a} is read by no component`);
      }
    }
  }
  return { faults };
}

/**
 * The literals a component may write without the sheet: placeholders and joiners, which carry no
 * words. Matched after trimming. Keep this list short: a word belongs in the sheet.
 */
export const LITERAL_ALLOW = [
  '-', // an empty value
  '?', // an unknown value
  ',', // joins a list
  ';', // joins a list
  '*', // marks a changed field
  ':', // between a label and its value
  '/', // between two values (sent / due)
  '(', ')', // around a value
];

/**
 * The files whose literals are the screens' words: not the stub (src/core/stub*.ts), which stands in
 * for the core and so writes the core's text (design point 4: core text is drawn as the core sends it,
 * never from a sheet), and not src/sheet.ts, whose strings are tags.
 */
const LITERAL_SCOPE = (file) => !/^src\/core\/stub[\w-]*\.ts$/.test(file) && file !== 'src/sheet.ts';

/** Props whose string is operator text, on a JSX element or in a key table or action object. */
const TEXT_PROPS = new Set(['label', 'help', 'title', 'placeholder', 'aria-label', 'alt']);

/** The literal strings an expression puts on the screen: literals, template text, either side of ?:, ??, || and +. */
function shownLiterals(e, out = []) {
  if (!e) return out;
  if (ts.isParenthesizedExpression(e)) return shownLiterals(e.expression, out);
  if (ts.isStringLiteral(e) || ts.isNoSubstitutionTemplateLiteral(e)) out.push({ s: e.text, n: e });
  else if (ts.isTemplateExpression(e)) {
    out.push({ s: e.head.text, n: e });
    for (const x of e.templateSpans) { shownLiterals(x.expression, out); out.push({ s: x.literal.text, n: e }); }
  } else if (ts.isConditionalExpression(e)) { shownLiterals(e.whenTrue, out); shownLiterals(e.whenFalse, out); }
  else if (ts.isBinaryExpression(e) && [ts.SyntaxKind.QuestionQuestionToken, ts.SyntaxKind.BarBarToken, ts.SyntaxKind.PlusToken].includes(e.operatorToken.kind)) {
    shownLiterals(e.left, out); shownLiterals(e.right, out);
  } else if (ts.isBinaryExpression(e) && e.operatorToken.kind === ts.SyntaxKind.AmpersandAmpersandToken) shownLiterals(e.right, out);
  return out;
}

/** JSX text as the page shows it: a run across lines is trimmed line by line and joined with spaces. */
function jsxText(raw) {
  if (!raw.includes('\n')) return raw;
  return raw.split('\n').map((x) => x.trim()).filter(Boolean).join(' ');
}

/**
 * Check 3: no operator string is written in a component. Operator text is JSX text, a string a JSX
 * child expression shows, the label, help, title, placeholder, aria-label or alt prop of an element,
 * and the label, help or title of an object (a key table, an action). Each is read from the sheet
 * with t(); only LITERAL_ALLOW passes.
 */
export function checkLiterals(srcs) {
  const faults = [];
  const allow = new Set(LITERAL_ALLOW.map((x) => x.trim()));
  for (const { file, text } of srcs) {
    if (!LITERAL_SCOPE(file)) continue;
    const sf = parse(file, text);
    const add = (s, n, where) => {
      const v = s.trim();
      if (!v || allow.has(v)) return;
      faults.push({ check: 'literal', at: `${file}:${lineOf(sf, n)}`, msg: `${JSON.stringify(s)} ${where} is not from the sheet` });
    };
    const visit = (n) => {
      if (ts.isJsxText(n)) add(jsxText(n.text), n, 'is JSX text');
      else if (ts.isJsxExpression(n) && n.expression && (ts.isJsxElement(n.parent) || ts.isJsxFragment(n.parent))) {
        for (const x of shownLiterals(n.expression)) add(x.s, x.n, 'is shown by a JSX child');
      } else if (ts.isJsxAttribute(n) && TEXT_PROPS.has(n.name.getText(sf)) && n.initializer) {
        const e = ts.isStringLiteral(n.initializer) ? n.initializer : n.initializer.expression;
        for (const x of shownLiterals(e)) add(x.s, x.n, `is the ${n.name.getText(sf)} prop`);
      } else if (ts.isPropertyAssignment(n) && ['label', 'help', 'title'].includes(n.name.getText(sf).replace(/['"]/g, ''))) {
        for (const x of shownLiterals(n.initializer)) add(x.s, x.n, `is the ${n.name.getText(sf)} of an object`);
      }
      ts.forEachChild(n, visit);
    };
    visit(sf);
  }
  return { faults, allowed: LITERAL_ALLOW.length };
}

/** A #rgb or #rrggbb colour's relative luminance (WCAG 2.x). */
function luminance(hex) {
  const h = hex.length === 4 ? hex.slice(1).split('').map((c) => c + c).join('') : hex.slice(1);
  const [r, g, b] = [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16) / 255)
    .map((c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

/** The WCAG 2.x contrast ratio of two colours. */
export function contrast(a, b) {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}

/** WCAG 2.x AA, normal text (SC 1.4.3). */
export const AA = 4.5;

/**
 * The text and background pairs the style sheets draw with the look's colours: a rule that sets
 * both a text colour and a background is a pair. A text colour set alone is drawn on the surfaces,
 * the backgrounds a rule paints without a text colour of its own (::before and ::after marks hold
 * no text); a --<name>-fg colour is drawn only on the background it is set with.
 */
export function colourPairs(css) {
  const pairs = new Map(); // 'fg\0bg' -> at
  const alone = [];
  const surfaces = new Set();
  const withBg = new Map();
  for (const { file, text } of css) {
    const clean = text.replace(/\/\*[^]*?\*\//g, (m) => m.replace(/[^\n]/g, ' '));
    for (const m of clean.matchAll(/([^{}]+)\{([^{}]*)\}/g)) {
      const sel = m[1].trim();
      const line = clean.slice(0, m.index + m[0].indexOf('{')).split('\n').length;
      const at = `${file}:${line}`;
      const fg = [...m[2].matchAll(/(?:^|[;\s])color:\s*var\((--[\w-]+)\)/g)].map((x) => x[1]);
      const bg = [...m[2].matchAll(/background(?:-color)?:\s*var\((--[\w-]+)\)/g)].map((x) => x[1]);
      if (fg.length && bg.length) {
        for (const f of fg) for (const b of bg) { pairs.set(`${f}\0${b}`, pairs.get(`${f}\0${b}`) ?? at); if (!withBg.has(f)) withBg.set(f, new Set()); withBg.get(f).add(b); }
      } else if (fg.length) for (const f of fg) alone.push({ f, at });
      else if (bg.length && !/::?(before|after)\b/.test(sel)) for (const b of bg) surfaces.add(b);
    }
  }
  for (const { f, at } of alone) {
    if (/-fg$/.test(f)) continue;
    for (const b of surfaces) if (!pairs.has(`${f}\0${b}`)) pairs.set(`${f}\0${b}`, at);
  }
  return [...pairs].map(([k, at]) => { const [fg, bg] = k.split('\0'); return { fg, bg, at }; })
    .sort((a, b) => (a.fg + a.bg).localeCompare(b.fg + b.bg));
}

/**
 * Faults the sheet checks find in today's screens, held for a ruling: each is printed on every run and
 * does not fail it. An entry names the check, the file the fault is reported at, and the fault's
 * words, never a line number, so it survives an edit above it. An entry that no longer matches a
 * fault fails the run, so the list cannot outlive the fault it holds.
 */
export const HELD = [
  // WCAG 2.x 1.4.3, white on #d24bd2 3.70:1, TRAINING badge, amber and green themes; fix scheduled
  // with the look work. (.training and .trainingBand inherit the root's 16px at scale 1, bold: normal
  // text, so 4.5:1 applies, not the large-text 3:1.)
  { check: 'contrast', file: 'sheets/classic/frame.json', match: /^--magenta-fg on --magenta is 3\.70:1 in classic theme (amber|green) / },
  { check: 'contrast', file: 'sheets/new/frame.json', match: /^--magenta-fg on --magenta is 3\.70:1 in new theme (amber|green) / },
];

/** Check 6: every pair, per profile and theme, meets AA. A colour that is not #rgb or #rrggbb is a fault. */
export function checkContrast(css, joined) {
  const faults = [];
  const pairs = colourPairs(css);
  let n = 0;
  for (const [p, { s, at }] of Object.entries(joined)) {
    const base = s.look.base ?? {};
    for (const [theme, own] of Object.entries(s.look)) {
      if (theme === 'base') continue;
      const v = { ...base, ...own };
      for (const { fg, bg, at: css } of pairs) {
        const a = v[fg];
        const b = v[bg];
        if (a === undefined || b === undefined) {
          faults.push({ check: 'contrast', at: at('look', theme), msg: `${fg} on ${bg} (${css}): theme ${theme} sets no ${a === undefined ? fg : bg}, in ${p}` });
          continue;
        }
        if (![a, b].every((c) => /^#([0-9a-f]{3}|[0-9a-f]{6})$/i.test(c))) {
          faults.push({ check: 'contrast', at: at('look', theme), msg: `${fg} on ${bg}: ${a} on ${b} is not a #rgb or #rrggbb colour, in ${p}` });
          continue;
        }
        n++;
        const r = contrast(a, b);
        if (r < AA) {
          faults.push({ check: 'contrast', at: at('look', theme), msg: `${fg} on ${bg} is ${r.toFixed(2)}:1 in ${p} theme ${theme} (${a} on ${b}, drawn at ${css}); AA wants ${AA}:1` });
        }
      }
    }
  }
  return { faults, stats: { pairs: pairs.length, judged: n } };
}

/** Every sheet check over a tree. Faults matched by `held` are returned apart, as held. */
export function sheetChecks(t = tree(), held = HELD) {
  const joined = joinSheets(t.sheets);
  const resolver = keyResolver(t.src);
  const slots = checkSlots(t.src, joined, resolver);
  const keys = checkKeys(t.src, joined, resolver);
  const lits = checkLiterals(t.src);
  const contrastR = checkContrast(t.css, joined);
  const tagSites = sites(t.src);
  const all = [
    ...tagSites.untagged.map((u) => ({ check: 'missing-tag', at: u.at, msg: `<${u.el}> is an ${u.kind} with no data-testid` })),
    ...tagSites.unnamed.map((u) => ({ check: 'text-id', at: u.at, msg: `<${u.el}> draws one sheet entry with t() and no data-text-id: draw it with {...tt(...)}` })),
    ...checkUnused(t.src, joined, resolver).faults,
    ...lits.faults,
    ...slots.faults,
    ...keys.faults,
    ...contrastR.faults,
    ...checkCanonical(t.sheets),
    ...checkLanguages(joined, t.langs),
  ];
  const kept = [];
  const heldOut = [];
  const used = new Set();
  for (const f of all) {
    const h = held.findIndex((x) => x.check === f.check && f.at.split(':')[0] === x.file && x.match.test(f.msg));
    if (h >= 0) { heldOut.push(f); used.add(h); } else kept.push(f);
  }
  for (const [i, h] of held.entries()) {
    if (!used.has(i)) kept.push({ check: 'held', at: 'scripts/gen-testids.mjs', msg: `HELD entry ${h.check} ${h.file} ${h.match} matches no fault: remove it` });
  }
  return {
    faults: kept,
    held: heldOut,
    stats: { slots: slots.stats, keys: keys.stats, contrast: contrastR.stats, allowlist: lits.allowed, langs: [DEFAULT_LANG, ...Object.keys(t.langs ?? {})] },
  };
}

function main() {
  const mode = process.argv[2] ?? 'gen';
  if (mode === 'gen') {
    writeFileSync(OUT, generate());
    console.log(`wrote ${relative(ROOT, OUT)}`);
  } else if (mode === 'check') {
    let now = '';
    try { now = readFileSync(OUT, 'utf8'); } catch { /* missing */ }
    const t = tree();
    if (now !== generate(t.src)) {
      console.error(`${relative(ROOT, OUT)} is stale: run node scripts/gen-testids.mjs`);
      process.exit(1);
    }
    const r = sheetChecks(t);
    for (const f of r.held) console.log(`held: ${f.at}: [${f.check}] ${f.msg}`);
    if (r.faults.length) {
      for (const f of r.faults) console.error(`${f.at}: [${f.check}] ${f.msg}`);
      const by = {};
      for (const f of r.faults) by[f.check] = (by[f.check] ?? 0) + 1;
      console.error(`${r.faults.length} fault(s): ${Object.entries(by).map(([k, v]) => `${k} ${v}`).join(', ')}`);
      process.exit(1);
    }
    const st = r.stats;
    console.log(`${relative(ROOT, OUT)} is current; every input and output carries a tag; every output of one sheet entry names it`);
    console.log(`sheet checks pass: ${st.slots.calls} t()/fmt() calls (${st.slots.unread} not readable), ${st.keys.lists} action lists, `
      + `languages ${st.langs.join(', ')} (each against ${DEFAULT_LANG}: form, slots, unused entries), ${st.contrast.pairs} colour pairs (${st.contrast.judged} judged), literal allowlist ${st.allowlist}, ${r.held.length} held`);
  } else {
    console.error('usage: gen-testids.mjs [gen|check]');
    process.exit(2);
  }
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) main();
