// The screen style sheet (ui-review PLAN.md, Phase 0). One sheet per profile holds everything the
// operator sees that is not the core's: the words (text), the key tables (keys), the rail and panel
// order (layout), the value formats (formats) and the colours and font (look), each keyed by a stable
// tag. The components read them only through this module, so the words have one home.
//
// A profile's sheet is a directory, sheets/<profile>/, of one file per screen group. Each file holds
// the five sections for its group's screens, and the files are joined here; a key written in two
// files is an error. So several people can change different screens without touching the same
// lines. Every file is imported by name below (not globbed), with the JSON import attribute: the
// round-trip harness imports screens.ts in Node, whose ES modules load JSON only that way.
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

export const PROFILES = ['classic', 'new'] as const;
export type Profile = (typeof PROFILES)[number];
/** The profile a box shows until the core's screen-profile row names one (PLAN.md, "Choices made"). */
export const DEFAULT_PROFILE: Profile = 'new';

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

/** The files of each profile, by group. A group's file is the same name in every profile. */
const FILES: Record<Profile, Record<string, unknown>> = {
  classic: { bbs: classicBbs, compose: classicCompose, frame: classicFrame, msg: classicMsg, radio: classicRadio, settings: classicSettings },
  new: { bbs: newBbs, compose: newCompose, frame: newFrame, msg: newMsg, radio: newRadio, settings: newSettings },
};

/** One profile's files joined into one sheet. A key in two files, or an unknown section, throws. */
export function joinSheet(profile: string, files: Record<string, unknown>): Sheet {
  const out: Sheet = { formats: {}, keys: {}, layout: {}, look: {}, text: {} };
  const from: Record<string, string> = {};
  for (const [group, raw] of Object.entries(files)) {
    for (const [section, entries] of Object.entries(raw as Record<string, Record<string, unknown>>)) {
      if (!(SECTIONS as readonly string[]).includes(section)) throw new Error(`sheet ${profile}/${group}: unknown section '${section}'`);
      const into = out[section as keyof Sheet] as Record<string, unknown>;
      for (const [k, v] of Object.entries(entries)) {
        const at = `${section}.${k}`;
        if (at in from) throw new Error(`sheet ${profile}: ${at} is in both ${from[at]}.json and ${group}.json`);
        from[at] = group;
        into[k] = v;
      }
    }
  }
  return out;
}

export const SHEETS: Record<Profile, Sheet> = {
  classic: joinSheet('classic', FILES.classic),
  new: joinSheet('new', FILES.new),
};

let chosen: Profile | null = null;

/** Set the profile the screens draw (null: the default). Read once at start; tests set it per case. */
export function setProfile(p: Profile | null): void { chosen = p; }

export function profile(): Profile { return chosen ?? DEFAULT_PROFILE; }

export function sheet(): Sheet { return SHEETS[profile()]; }

export function isProfile(p: unknown): p is Profile { return (PROFILES as readonly unknown[]).includes(p); }

/**
 * The screen profile the stub's ?profile= names. The parameter is a comma list: classic or new
 * selects the screens' profile, and head (the stub's second station, core/connect.ts) is the stub's
 * own and is passed over here. Outside the stub the parameter does nothing (PLAN.md design point 6).
 */
export function stubProfile(search: string): Profile | null {
  const p = new URLSearchParams(search);
  if (p.get('stub') !== '1') return null;
  return (p.get('profile') ?? '').split(',').find(isProfile) ?? null;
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

/** The operator's words for a tag, with its slots filled in. */
export function t(tag: string, slots?: Record<string, string | number>): string {
  const s = sheet().text[tag];
  return s === undefined ? missing(`text '${tag}'`) : drawn(fill(s, slots), tag);
}

/** The props of an element that draws one sheet entry: data-text-id names the entry, children its words. */
export interface TextProps { 'data-text-id': string; children: string }

/**
 * An output that shows one sheet entry (PLAN.md design point 4): spread on the element,
 * `<h1 data-testid="inbox-title" {...tt('inbox-title')} />`. The words are t()'s; data-text-id names
 * the entry, so a test or an agent checks which entry is shown, and its slots, never the words.
 */
export function tt(tag: string, slots?: Record<string, string | number>): TextProps {
  return { 'data-text-id': tag, children: t(tag, slots) };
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
  const s = sheet().formats[kind];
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
