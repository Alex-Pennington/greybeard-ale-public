// The walk and the specs address the screen by tag (ui-review PLAN.md, Phase 0, design point 9 and
// Task 0.4). An element is found by its data-testid. What it shows is checked by the sheet entry it
// names (data-text-id) and that entry's slots, never by words written into a spec. Where a spec must
// still read words (a result joined from several entries, a row), it takes them from the sheet of the
// profile under test, so a wording change in one profile breaks no test.
//
// The profile and the language under test are the ones the dev server's stub core has in its screen-profile
// row: VITE_GALE_PROFILE and VITE_GALE_LANG (src/core/connect.ts), else the defaults; a test pins its own
// (pinProfile, pinLang), which openStub asks the stub for with ?profile= and ?lang=. The built app on :4173
// (a production build, no stub) reads the real core's row and has none: it draws the defaults.
import { expect, type Locator, type Page } from '@playwright/test';
import { readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { DEFAULT_LANG, DEFAULT_PROFILE, fill, fmt, isProfile, keyWords, type KeyWords, lang, profile, type Profile, PROFILES, registerLanguage, setLang, setProfile, SHEETS, sheet, t } from '../src/sheet';

/**
 * The test languages, read from apps/gale-web/tests/test-lang as src/test-lang.ts reads them in the browser
 * (Node has no import.meta.glob). A language that must not ship is added here so a spec can pin it.
 */
const TEST_LANG_DIR = fileURLToPath(new URL('../tests/test-lang', import.meta.url));
for (const code of readdirSync(TEST_LANG_DIR)) {
  const files: Record<string, Record<string, unknown>> = {};
  for (const p of readdirSync(join(TEST_LANG_DIR, code))) {
    files[p] = Object.fromEntries(readdirSync(join(TEST_LANG_DIR, code, p)).map((f) => [f.slice(0, -'.json'.length),
      JSON.parse(readFileSync(join(TEST_LANG_DIR, code, p, f), 'utf8')) as unknown]));
  }
  registerLanguage(code, files);
}

const env: unknown = process.env.VITE_GALE_PROFILE;
/** The profile the dev server (:5173) draws in this run. */
export const PROFILE: Profile = isProfile(env) ? env : DEFAULT_PROFILE;
/** The language the dev server (:5173) draws in this run. */
export const LANG: string = process.env.VITE_GALE_LANG || DEFAULT_LANG;
setProfile(PROFILE);
setLang(LANG);

/** The profiles the task walk walks, in the order it writes their records (src/sheet.ts). */
export { PROFILES };

let pinned: Profile | null = null;
let pinnedLang: string | null = null;

/**
 * Pin the profile (and the language) of the test now running: its words come from that sheet, and openStub asks
 * the stub for it with ?profile= and ?lang=, so the walk needs no VITE_GALE_PROFILE. null puts back the run's own.
 */
export function pinProfile(p: Profile | null, l: string | null = null): void {
  pinned = p;
  pinnedLang = l;
  setProfile(p ?? PROFILE);
  setLang(l ?? LANG);
}

/** The ?profile= and ?lang= query of the pinned profile and language, '' when none is pinned. */
export const pinnedQuery = (): string => (pinned ? `&profile=${pinned}` : '') + (pinnedLang ? `&lang=${pinnedLang}` : '');

/** The test language (tests/test-lang): a language that is no operator's choice. */
export const TEST_LANG = 'zz';

/** The language under test now. */
export const langUnderTest = (): string => lang();

type Slots = Record<string, string | number>;

/** The words of a sheet entry in the profile under test, its slots filled in. */
export const words = (tag: string, slots?: Slots): string => t(tag, slots);

/**
 * The words of an entry in the default language, in the profile under test. A box with no station call yet
 * refuses settings_list (the core's first start), so the screens draw the default language until the row is read
 * after the call is set (App.tsx).
 */
export function wordsInDefaultLang(tag: string, slots?: Slots): string {
  const was = lang();
  setLang(DEFAULT_LANG);
  try {
    return t(tag, slots);
  } finally {
    setLang(was);
  }
}

/** A value in one of the sheet's formats (formats.<kind>), in the profile under test. */
export const format = (kind: string, slots: Slots): string => fmt(kind, slots);

/** One action of a key table (key, label, help), in the profile under test. */
export const key = (table: string, name: string, slots?: Slots): KeyWords => keyWords(table, name, slots);

/** The words of an entry in the production build's profile (the app on :4173). */
export const builtWords = (tag: string, slots?: Slots): string => fill(SHEETS[DEFAULT_PROFILE].text[tag] ?? missing(tag), slots);

function missing(tag: string): never {
  throw new Error(`sheet ${DEFAULT_PROFILE}: no text '${tag}'`);
}

const esc = (s: string): string => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');

/**
 * The words of an entry as a pattern, for a slot whose value the spec cannot know (a time, a count):
 * each slot named in `slots` is its value, and any other {slot} matches any text.
 */
export function wordsLike(tag: string, slots: Slots = {}): RegExp {
  const parts = words(tag).split(/(\{\w+\})/);
  return new RegExp(parts.map((p) => {
    const m = /^\{(\w+)\}$/.exec(p);
    if (!m) return esc(p);
    return Object.hasOwn(slots, m[1]) ? esc(String(slots[m[1]])) : '[^]*?';
  }).join(''));
}

/** The elements that show one sheet entry (or core text, 'core'), anywhere under `within`. */
export const shows = (within: Page | Locator, tag: string): Locator => within.locator(`[data-text-id="${tag}"]`);

/**
 * The element shows the entry `tag` with these slots: it names the entry (data-text-id) and its text
 * is the entry's words with the slots filled in, in the profile under test.
 */
export async function expectEntry(loc: Locator, tag: string, slots?: Slots, o: { timeout?: number } = {}): Promise<void> {
  await expect(loc).toHaveAttribute('data-text-id', tag, o);
  await expect(loc).toHaveText(words(tag, slots), o);
}

/**
 * The element shows the entry `tag` with the slots it names; a slot it does not name may hold any
 * value (wordsLike).
 */
export async function expectEntryLike(loc: Locator, tag: string, slots: Slots = {}, o: { timeout?: number } = {}): Promise<void> {
  await expect(loc).toHaveAttribute('data-text-id', tag, o);
  await expect(loc).toHaveText(wordsLike(tag, slots), o);
}

/** The element holds, somewhere in its text, the words of entry `tag` (a line joined from several entries). */
export async function expectHolds(loc: Locator, tag: string, slots?: Slots, o: { timeout?: number } = {}): Promise<void> {
  await expect(loc).toContainText(words(tag, slots), o);
}

/** The element does not hold the words of entry `tag`. */
export async function expectNotHolds(loc: Locator, tag: string, slots?: Slots): Promise<void> {
  await expect(loc).not.toContainText(words(tag, slots));
}

/** A string as a pattern that matches it literally. */
export const literal = (s: string): string => esc(s);

/** `s` up to (not including) the first `sep`; all of `s` when it has none. */
export function upTo(s: string, sep: string): string {
  const i = s.indexOf(sep);
  return i < 0 ? s : s.slice(0, i);
}

/** `s` after the first `sep`; all of `s` when it has none. */
export function after(s: string, sep: string): string {
  const i = s.indexOf(sep);
  return i < 0 ? s : s.slice(i + sep.length);
}

/** The first sentence of `s`: up to and including the first full stop that ends it. */
export function firstSentence(s: string): string {
  const m = /^[^]*?\.(?=\s|$)/.exec(s);
  return m ? m[0] : s;
}

/** An entry's words before its first {slot}. */
export const lead = (tag: string): string => upTo(words(tag), '{');

/** A value format's words (formats.<kind>), with its {slots} unfilled. */
export function formatOf(kind: string): string {
  const f = sheet().formats[kind];
  if (f === undefined) throw new Error(`sheet ${profile()}: no format '${kind}'`);
  return f;
}

/** Words after their last {slot}. */
const tailOf = (w: string): string => w.slice(w.lastIndexOf('}') + 1);

/** An entry's words after its last {slot}. */
export const tail = (tag: string): string => tailOf(words(tag));

/** A value format's words after its last {slot} (" min ago" of "{n} min ago"). */
export const formatTail = (kind: string): string => tailOf(formatOf(kind));

/** The term an entry gives in brackets at its end ("... (DTG)" gives DTG). */
export function term(tag: string, slots?: Slots): string {
  const m = /\(([^()]+)\)\s*\.?$/.exec(words(tag, slots));
  if (!m) throw new Error(`sheet ${profile()}: '${tag}' ends in no bracketed term`);
  return m[1];
}

/**
 * The words of an entry as a pattern whose slots are patterns of their own (slots given as RegExp
 * keep their source) and whose runs of two or more spaces match any white space.
 */
export function pattern(tag: string, slots: Record<string, string | number | RegExp> = {}): RegExp {
  return patternOf(words(tag), slots);
}

/** A value format as a pattern, as pattern() makes one of an entry. */
export const formatPattern = (kind: string, slots: Record<string, string | number | RegExp> = {}): RegExp => patternOf(formatOf(kind), slots);

function patternOf(w: string, slots: Record<string, string | number | RegExp>): RegExp {
  return new RegExp(w.split(/(\{\w+\})/).map((p) => {
    const m = /^\{(\w+)\}$/.exec(p);
    if (!m) return esc(p).replace(/ {2,}/g, '\\s+');
    const v = slots[m[1]];
    return v === undefined ? '[^]*?' : v instanceof RegExp ? v.source : esc(String(v));
  }).join(''));
}

/** A string as a pattern: literal, except that a run of two or more spaces matches any white space. */
export const spaced = (s: string): RegExp => new RegExp(esc(s).replace(/ {2,}/g, '\\s+'));
