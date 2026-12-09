// The screen style sheet (ui-review PLAN.md, Phase 0; #166). The operator's screen is two axes.
//
//   profile   sheets/<profile>/<group>.json: the keys, the layout (rail and panel order) and the look
//             (colours and font), each keyed by a stable tag. classic and new are profiles.
//   language  lang/<code>/<profile>/<group>.json: the words (text) and the value formats (formats), the
//             same tags in each language. en is standard English and the default language. A language
//             other than en may also word the label and help of a key (keys: table, action, label, help; #165),
//             because a key's words are the language's and its key is the profile's. A profile
//             words each language its own way (new corrects words classic keeps), so a language holds
//             one set of files per profile it words.
//
// One core settings row, screen-profile, names both: "<profile>:<lang>" (screenRow). An unknown profile
// or an unknown language shows the default. An entry a language does not have is drawn in the default
// language, and the entries drawn that way are recorded (fallbackDrawn, data-text-lang on tt()).
//
// A group is one file of each tree, joined here; a key written in two files is an error. So several
// people can change different screens without touching the same lines. Every shipped file is imported
// by name below (not globbed), with the JSON import attribute: the round-trip harness imports
// screens.ts in Node, whose ES modules load JSON only that way. A test-only language is added at run
// time (registerLanguage) and is never in the bundle.
//
// The sheets are part of the bundle (Vite imports them at build time): nothing is fetched at run time.

import classicBbs from '../sheets/classic/bbs.json' with { type: 'json' };
import classicCompose from '../sheets/classic/compose.json' with { type: 'json' };
import classicFrame from '../sheets/classic/frame.json' with { type: 'json' };
import classicMsg from '../sheets/classic/msg.json' with { type: 'json' };
import classicRadio from '../sheets/classic/radio.json' with { type: 'json' };
import classicSettings from '../sheets/classic/settings.json' with { type: 'json' };
import newBbs from '../sheets/new/bbs.json' with { type: 'json' };
import newCompose from '../sheets/new/compose.json' with { type: 'json' };
import newFrame from '../sheets/new/frame.json' with { type: 'json' };
import newMsg from '../sheets/new/msg.json' with { type: 'json' };
import newRadio from '../sheets/new/radio.json' with { type: 'json' };
import newSettings from '../sheets/new/settings.json' with { type: 'json' };
import enClassicBbs from '../lang/en/classic/bbs.json' with { type: 'json' };
import enClassicCompose from '../lang/en/classic/compose.json' with { type: 'json' };
import enClassicFrame from '../lang/en/classic/frame.json' with { type: 'json' };
import enClassicMsg from '../lang/en/classic/msg.json' with { type: 'json' };
import enClassicRadio from '../lang/en/classic/radio.json' with { type: 'json' };
import enClassicSettings from '../lang/en/classic/settings.json' with { type: 'json' };
import enNewBbs from '../lang/en/new/bbs.json' with { type: 'json' };
import enNewCompose from '../lang/en/new/compose.json' with { type: 'json' };
import enNewFrame from '../lang/en/new/frame.json' with { type: 'json' };
import enNewMsg from '../lang/en/new/msg.json' with { type: 'json' };
import enNewRadio from '../lang/en/new/radio.json' with { type: 'json' };
import enNewSettings from '../lang/en/new/settings.json' with { type: 'json' };
import steNewBbs from '../lang/ste/new/bbs.json' with { type: 'json' };
import steNewCompose from '../lang/ste/new/compose.json' with { type: 'json' };
import steNewFrame from '../lang/ste/new/frame.json' with { type: 'json' };
import steNewMsg from '../lang/ste/new/msg.json' with { type: 'json' };
import steNewRadio from '../lang/ste/new/radio.json' with { type: 'json' };
import steNewSettings from '../lang/ste/new/settings.json' with { type: 'json' };

export const PROFILES = ['classic', 'new'] as const;
export type Profile = (typeof PROFILES)[number];
/** The profile a box shows until the core's screen-profile row names one (PLAN.md, "Choices made"). */
export const DEFAULT_PROFILE: Profile = 'new';
/** The language shipped: standard English. The default, and where an entry a language lacks is read. */
export const DEFAULT_LANG = 'en';
/** The core's settings row that selects the profile and the language: "<profile>:<lang>". */
export const SCREEN_PROFILE_KEY = 'screen-profile';

/**
 * One action of a key table: its key (or F-key), the key the action bar shows when it is not the key
 * itself (Esc for Escape), and the label and help the bar and rail show.
 */
export interface KeyEntry { key?: string; fkey?: string; show?: string; label?: string; help?: string }

/** One action's words from a key table, as a screen's action takes them. */
export interface KeyWords { key: string; show?: string; label: string; help: string }

/** A whole sheet: every section a flat map from a tag (or a table or a kind) to its value. */
export interface Sheet {
  /** Value formats by kind, with {slot}s: the clock, a DTG, last heard. */
  formats: Record<string, string>;
  /** Key tables by name; each maps an action to its key, label and help. */
  keys: Record<string, Record<string, KeyEntry>>;
  /** The rail (screen ids in rail order) and panel orders, by name. */
  layout: Record<string, string[]>;
  /** CSS custom properties by look: "base" for every theme, then one map per colour theme. */
  look: Record<string, Record<string, string>>;
  /** Every string the operator sees, by tag; <tag>.<what> for any other string an element shows. */
  text: Record<string, string>;
}

const SECTIONS = ['formats', 'keys', 'layout', 'look', 'text'] as const;
/** What a profile's files hold, and what a language's files hold. */
const PROFILE_SECTIONS = ['keys', 'layout', 'look'] as const;
const LANG_SECTIONS = ['formats', 'text'] as const;
/** What the files of a language other than the default hold: also the label and help of a key (#165). */
const LANG_SECTIONS_OTHER = ['formats', 'keys', 'text'] as const;

/** The files of each profile, by group. A group's file is the same name in every profile. */
const FILES: Record<Profile, Record<string, unknown>> = {
  classic: { bbs: classicBbs, compose: classicCompose, frame: classicFrame, msg: classicMsg, radio: classicRadio, settings: classicSettings },
  new: { bbs: newBbs, compose: newCompose, frame: newFrame, msg: newMsg, radio: newRadio, settings: newSettings },
};

/** The files of each language, by profile and group (lang/<code>/<profile>/<group>.json). */
type LangFiles = Partial<Record<string, Record<string, unknown>>>;
const LANGS: Record<string, LangFiles> = {
  en: {
    classic: { bbs: enClassicBbs, compose: enClassicCompose, frame: enClassicFrame, msg: enClassicMsg, radio: enClassicRadio, settings: enClassicSettings },
    new: { bbs: enNewBbs, compose: enNewCompose, frame: enNewFrame, msg: enNewMsg, radio: enNewRadio, settings: enNewSettings },
  },
  // Simplified Technical English (ASD-STE100, #165): words the new profile only; classic is English in it.
  ste: {
    new: { bbs: steNewBbs, compose: steNewCompose, frame: steNewFrame, msg: steNewMsg, radio: steNewRadio, settings: steNewSettings },
  },
};

/**
 * One set of files joined into one sheet. A key in two files, or a section the set does not hold, throws.
 * `sections` is what the set may hold: a profile's files hold PROFILE_SECTIONS, a language's LANG_SECTIONS.
 */
export function joinSheet(label: string, files: Record<string, unknown>, sections: readonly string[] = SECTIONS): Sheet {
  const out: Sheet = { formats: {}, keys: {}, layout: {}, look: {}, text: {} };
  const from: Record<string, string> = {};
  for (const [group, raw] of Object.entries(files)) {
    for (const [section, entries] of Object.entries(raw as Record<string, Record<string, unknown>>)) {
      if (!sections.includes(section)) throw new Error(`sheet ${label}/${group}: unknown section '${section}'`);
      const into = out[section as keyof Sheet] as Record<string, unknown>;
      for (const [k, v] of Object.entries(entries)) {
        const at = `${section}.${k}`;
        if (at in from) throw new Error(`sheet ${label}: ${at} is in both ${from[at]}.json and ${group}.json`);
        from[at] = group;
        into[k] = v;
      }
    }
  }
  return out;
}

/** A profile's own sheet: its keys, layout and look. */
const PROFILE_SHEETS: Record<Profile, Sheet> = {
  classic: joinSheet('classic', FILES.classic, PROFILE_SECTIONS),
  new: joinSheet('new', FILES.new, PROFILE_SECTIONS),
};

/** One language's words for a profile: its text and formats, or null when the language has none for it. */
function langSheet(code: string, p: Profile): Sheet | null {
  const files = LANGS[code]?.[p];
  return files ? joinSheet(`${code}/${p}`, files, code === DEFAULT_LANG ? LANG_SECTIONS : LANG_SECTIONS_OTHER) : null;
}

/** A sheet as the screens read it, and which of its words came from the default language. */
export interface Composed extends Sheet {
  /** The text tags and formats.<kind> names this language lacks, drawn in the default language. */
  fromDefault: ReadonlySet<string>;
}

/** A profile's sheet in a language: the profile's own sections, and the language's words over the default's. */
function compose(p: Profile, code: string): Composed {
  const base = langSheet(DEFAULT_LANG, p) ?? joinSheet(`${DEFAULT_LANG}/${p}`, {}, LANG_SECTIONS);
  const own = code === DEFAULT_LANG ? null : langSheet(code, p);
  const fromDefault = new Set<string>();
  const words = (kind: 'text' | 'formats'): Record<string, string> => {
    if (!own) return base[kind];
    const out = { ...base[kind] };
    for (const k of Object.keys(base[kind])) {
      if (Object.hasOwn(own[kind], k)) out[k] = own[kind][k];
      else if (code !== DEFAULT_LANG) fromDefault.add(kind === 'text' ? k : `formats.${k}`);
    }
    return out;
  };
  const text = words('text');
  const formats = words('formats');
  // The label and help of a key: the language's words over the profile's own, the key itself the profile's.
  let keys = PROFILE_SHEETS[p].keys;
  if (own) {
    keys = {};
    for (const [table, actions] of Object.entries(PROFILE_SHEETS[p].keys)) {
      keys[table] = {};
      for (const [name, e] of Object.entries(actions)) {
        const mine = own.keys[table]?.[name] as Pick<KeyEntry, 'label' | 'help'> | undefined;
        const entry: KeyEntry = { ...e };
        for (const w of ['label', 'help'] as const) {
          if (e[w] === undefined) continue;
          if (mine?.[w] !== undefined) entry[w] = mine[w];
          else fromDefault.add(`keys.${table}.${name}.${w}`);
        }
        keys[table][name] = entry;
      }
    }
  } else if (code !== DEFAULT_LANG) {
    for (const [table, actions] of Object.entries(keys)) {
      for (const [name, e] of Object.entries(actions)) for (const w of ['label', 'help'] as const) if (e[w] !== undefined) fromDefault.add(`keys.${table}.${name}.${w}`);
    }
  }
  if (!own && code !== DEFAULT_LANG) {
    for (const k of Object.keys(base.text)) fromDefault.add(k);
    for (const k of Object.keys(base.formats)) fromDefault.add(`formats.${k}`);
  }
  return { ...PROFILE_SHEETS[p], keys, text, formats, fromDefault };
}

/** Each profile's sheet in the default language. */
export const SHEETS: Record<Profile, Sheet> = {
  classic: compose('classic', DEFAULT_LANG),
  new: compose('new', DEFAULT_LANG),
};

const COMPOSED = new Map<string, Composed>();

/** The languages the bundle has words for: en, and any a test registered (registerLanguage). */
export function languages(): string[] { return Object.keys(LANGS); }

/**
 * Add a language at run time. Only a test or a dev build calls it, with a language that must not ship
 * (the test language, apps/gale-web/tests/test-lang): a production build holds en and nothing else.
 */
export function registerLanguage(code: string, files: LangFiles): void {
  LANGS[code] = files;
  for (const k of [...COMPOSED.keys()]) if (k.endsWith(`:${code}`)) COMPOSED.delete(k);
}

let chosen: Profile | null = null;
let chosenLang: string | null = null;

/** Set the profile the screens draw (null: the default). Read once at start; tests set it per case. */
export function setProfile(p: Profile | null): void { chosen = p; }

/** Set the language the screens draw (null: the default). An unknown language is the default. */
export function setLang(l: string | null): void { chosenLang = l; }

export function profile(): Profile { return chosen ?? DEFAULT_PROFILE; }

/** The language the screens draw: the one set, when the bundle has words for it, else the default. */
export function lang(): string { return chosenLang !== null && Object.hasOwn(LANGS, chosenLang) ? chosenLang : DEFAULT_LANG; }

export function sheet(): Composed {
  const k = `${profile()}:${lang()}`;
  let s = COMPOSED.get(k);
  if (!s) COMPOSED.set(k, (s = compose(profile(), lang())));
  return s;
}

export function isProfile(p: unknown): p is Profile { return (PROFILES as readonly unknown[]).includes(p); }

/** The screen-profile row's value as the screens take it. */
export interface ScreenRow {
  profile: Profile;
  lang: string;
  /** The row named a profile or a language the bundle does not have, and the default is shown in its place. */
  unknown: boolean;
}

/**
 * The profile and the language the core's screen-profile row names ("<profile>:<lang>"). A profile or a
 * language the bundle does not have is the default (unknown says so); a row that is not there, or has no
 * language part, gives the default for what it does not name.
 */
export function screenRow(value: string | null | undefined): ScreenRow {
  const [p = '', l = '', ...rest] = (value ?? '').trim().toLowerCase().split(':');
  const known = isProfile(p);
  const knownLang = l === '' ? true : Object.hasOwn(LANGS, l);
  return {
    profile: known ? p : DEFAULT_PROFILE,
    lang: knownLang && l !== '' ? l : DEFAULT_LANG,
    unknown: (value ?? '').trim() !== '' && (!known || !knownLang || rest.length > 0),
  };
}

/** Make the screens draw what the row names. True when that changed the profile or the language. */
export function applyScreenRow(value: string | null | undefined): boolean {
  const before = `${profile()}:${lang()}`;
  const r = screenRow(value);
  setProfile(r.profile);
  setLang(r.lang);
  return before !== `${profile()}:${lang()}`;
}

/**
 * The screen-profile row value the stub's URL asks for: ?profile=classic|new and ?lang=<code> (the
 * parameter is a comma list, and head, the stub's second station in core/connect.ts, is the stub's own and
 * is passed over here). It sets the stub core's own row, as an operator would set the core's: gale-web
 * reads the row, never the URL (PLAN.md design point 6). null: the URL names neither, so the stub's row
 * keeps its default. Outside the stub the parameters do nothing.
 */
export function stubScreenRow(search: string): string | null {
  const q = new URLSearchParams(search);
  if (q.get('stub') !== '1') return null;
  const p = (q.get('profile') ?? '').split(',').find(isProfile);
  const l = (q.get('lang') ?? '').trim();
  if (p === undefined && l === '') return null;
  return `${p ?? DEFAULT_PROFILE}:${l === '' ? DEFAULT_LANG : l}`;
}

const PROD = (import.meta as { env?: { PROD?: boolean } }).env?.PROD === true;

function missing(what: string): string {
  // A tag with no entry is caught by T0 (gen-testids check) before it reaches a station. On a station
  // the screen still draws, with the tag in place of the words; anywhere else it is an error.
  if (PROD) return what;
  throw new Error(`sheet ${profile()}: no ${what}`);
}

/** Put each {slot} the slots name into s; a {word} the slots do not name stays as it is. */
export function fill(s: string, slots?: Record<string, string | number>): string {
  if (!slots) return s;
  return s.replace(/\{(\w+)\}/g, (m, k: string) => (Object.hasOwn(slots, k) ? String(slots[k]) : m));
}

/**
 * The words t() has drawn, each with the one tag that drew it ('' when two tags drew the same words),
 * so an output whose text is made elsewhere (the help line, a question) can name the entry it shows
 * (textIdOf). Bounded: the oldest are dropped first.
 */
const DRAWN = new Map<string, string>();
const DRAWN_MAX = 4000;

function drawn(s: string, tag: string): string {
  const was = DRAWN.get(s);
  if (was === undefined) {
    if (DRAWN.size >= DRAWN_MAX) DRAWN.delete(DRAWN.keys().next().value as string);
    DRAWN.set(s, tag);
  } else if (was !== tag && was !== '') DRAWN.set(s, '');
  return s;
}

/** The text tags drawn in the default language because the language shown lacks them, in the order first drawn. */
const FALLBACK = new Set<string>();

/** The entries drawn so far that the language shown did not have: the default language's words stood in. */
export function fallbackDrawn(): string[] { return [...FALLBACK]; }

/** Forget the entries drawn from the default (a test, or a change of language). */
export function clearFallback(): void { FALLBACK.clear(); }

/** True when the entry is drawn in the default language because the language shown lacks it. */
export function isFallback(tag: string): boolean { return sheet().fromDefault.has(tag); }

/** The operator's words for a tag, with its slots filled in. */
export function t(tag: string, slots?: Record<string, string | number>): string {
  const sh = sheet();
  const s = sh.text[tag];
  if (s === undefined) return missing(`text '${tag}'`);
  if (sh.fromDefault.has(tag)) FALLBACK.add(tag);
  return drawn(fill(s, slots), tag);
}

/** The props of an element that draws one sheet entry: data-text-id names the entry, children its words. */
export interface TextProps { 'data-text-id': string; 'data-text-lang'?: string; children: string }

/**
 * An output that shows one sheet entry (PLAN.md design point 4): spread on the element,
 * `<h1 data-testid="inbox-title" {...tt('inbox-title')} />`. The words are t()'s; data-text-id names
 * the entry, so a test or an agent checks which entry is shown, and its slots, never the words.
 */
export function tt(tag: string, slots?: Record<string, string | number>): TextProps {
  const children = t(tag, slots);
  // An entry the language lacks is drawn in the default language, and the element says so.
  return isFallback(tag) ? { 'data-text-id': tag, 'data-text-lang': DEFAULT_LANG, children } : { 'data-text-id': tag, children };
}

/** An output that shows text the core sent, drawn as it came: data-text-id="core" (design point 4). */
export function coreText(text: string): TextProps {
  return { 'data-text-id': 'core', children: text };
}

/**
 * The entry whose words are exactly `text`, for an output whose text is made away from the element (a
 * result on the help line, a line of a question): the tag t() drew those words with, or undefined when
 * no one entry did (core text, words joined from several entries, or two entries with the same words).
 */
export function textIdOf(text: string | null | undefined): string | undefined {
  if (!text) return undefined;
  return DRAWN.get(text) || undefined;
}

/** A value drawn in a format of the sheet (formats.<kind>), from its parts. */
export function fmt(kind: string, slots: Record<string, string | number>): string {
  const sh = sheet();
  const s = sh.formats[kind];
  if (s !== undefined && sh.fromDefault.has(`formats.${kind}`)) FALLBACK.add(`formats.${kind}`);
  return s === undefined ? missing(`format '${kind}'`) : fill(s, slots);
}

/** A key table by name: action -> key, label, help. */
export function keysOf(table: string): Record<string, KeyEntry> {
  return sheet().keys[table] ?? (missing(`key table '${table}'`) as unknown as Record<string, KeyEntry>);
}

/**
 * The action `name` of key table `table`: its key, shown key, label and help, the slots filled into
 * the label and the help. Every screen group's key helper reads through this one. A missing entry
 * (or one with no key) throws in dev and tests; a production build draws the tag in its place.
 */
export function keyWords(table: string, name: string, slots?: Record<string, string | number>): KeyWords {
  const e = keysOf(table)[name];
  if (!e || e.key === undefined) {
    if (!PROD) throw new Error(`sheet ${profile()}: no key '${name}' in key table '${table}'`);
    return { key: name, label: `${table}.${name}`, help: `${table}.${name}` };
  }
  const sh = sheet();
  for (const w of ['label', 'help']) if (sh.fromDefault.has(`keys.${table}.${name}.${w}`)) FALLBACK.add(`keys.${table}.${name}.${w}`);
  return { key: e.key, ...(e.show ? { show: e.show } : {}), label: fill(e.label ?? '', slots), help: fill(e.help ?? '', slots) };
}

/** A layout list by name: the rail's screen ids, or a screen's panel order. */
export function layoutOf(name: string): string[] {
  return sheet().layout[name] ?? (missing(`layout '${name}'`) as unknown as string[]);
}

/** The CSS custom properties of a colour theme: the look's base, then the theme's own. */
export function look(theme: string): Record<string, string> {
  const l = sheet().look;
  return { ...(l.base ?? {}), ...(l[theme] ?? {}) };
}

/** Set a theme's custom properties on the page (CSSOM, which the CSP allows; no inline style text). */
export function applyLook(theme: string, el: HTMLElement = document.documentElement): void {
  for (const [k, v] of Object.entries(look(theme))) el.style.setProperty(k, v);
}
