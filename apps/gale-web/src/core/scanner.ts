// The scanner's status, the settings rows and gale-key's state, as gale-web reads them from the
// core (Application layer). Pure functions. Nothing here names a service: which services the
// station works, and every rule a send obeys, are core/services.ts's, from the core's
// services_list.
//
// Where the fields sit: the core relays the scanner's own status reply under `scanner`
// (screens/radio/Radio.tsx scannerOf). The fields are the scanner's, so they are read there first
// and at the reply's top level second (inference: the core may lift them).

import type { CoreReply } from './types';
import { safeText } from '../screens/rxlog/rx';
import { t } from '../sheet';
import { modeWords } from './services';

type O = Record<string, unknown>;
const obj = (v: unknown): O | null => (v && typeof v === 'object' && !Array.isArray(v) ? (v as O) : null);

/**
 * A core value as one line of text: the one safeText (screens/rxlog/rx.ts), never a copy, so every
 * scanner, log and label text here takes its hardening (paths and anything like a frequency out).
 */
export function coreText(v: unknown): string {
  return safeText(v);
}

/** A field of the scanner's status: in `scanner` first, then at the top of the reply. */
export function scannerField(r: CoreReply | null, key: string): unknown {
  const sc = obj(r?.scanner);
  if (sc && key in sc) return sc[key];
  return r ? r[key] : undefined;
}

/** A settings key as the core reads it: lower case, - for _ ("ptt_line" is "ptt-line"). */
const settingKey = (k: unknown) => String(k ?? '').trim().toLowerCase().replace(/_/g, '-');

/**
 * A settings_list reply's rows: the core's `settings` (the core's docs/api.md
 * "settings_list"), else `rows` (the earlier stub's shape).
 */
export function settingRows(r: CoreReply | null): O[] {
  if (!r?.ok) return [];
  const list = Array.isArray(r.settings) ? r.settings : Array.isArray(r.rows) ? r.rows : [];
  return (list as unknown[]).filter((x): x is O => !!x && typeof x === 'object');
}

/**
 * A settings row's value from a settings_list reply, or undefined (no row, no reply). The key
 * matches with - or _ (the core keys `ptt-line`, `engineering-readouts`).
 */
export function settingValue(r: CoreReply | null, key: string): string | undefined {
  const k = settingKey(key);
  const row = settingRows(r).find((x) => settingKey(x.key) === k);
  return row ? String(row.value ?? '') : undefined;
}

// --- Channels by label -----------------------------------------------------------------------

/**
 * The window's channels by name, in window order (the core's scanner_status at appliance-core
 * 6397d05, ask 38): `channels` is their names (the label, or `W<window>C<n>` for a channel with
 * none, 1-based), `channel_labels` the labels (null for none), `channel_count` how many. `channels`
 * is used when the core names them; else the labels, a null named as the core would. A `channels`
 * that is a number is a count, never drawn. Every name goes through coreText. channels_khz and
 * record_khz are never read.
 */
export function windowLabels(r: CoreReply | null): string[] {
  const win = scannerField(r, 'window');
  const w = typeof win === 'number' ? win : '?';
  const named = (l: unknown, i: number) => (l === null || l === undefined || l === '' ? `W${w}C${i + 1}` : coreText(l));
  const ch = scannerField(r, 'channels');
  if (Array.isArray(ch)) return ch.map(named);
  const labels = scannerField(r, 'channel_labels');
  if (Array.isArray(labels)) return labels.map(named);
  return [];
}

/**
 * The held recording's channel by name: the core's `hold.record_label` (6397d05), else its
 * `record_channel` (read as 1-based, as the core's W<w>C<n> is: inference) looked up in the window.
 */
export function recordLabel(r: CoreReply | null): string {
  const hold = obj(scannerField(r, 'hold'));
  if (!hold) return '';
  if (hold.record_label) return coreText(hold.record_label);
  const idx = hold.record_channel;
  if (typeof idx === 'number' && Number.isInteger(idx) && idx >= 1) {
    return windowLabels(r)[idx - 1] ?? `W${String(scannerField(r, 'window') ?? '?')}C${idx}`;
  }
  return '';
}

// --- The 15 s trim (section 7; the scanner's status: cycle_long, trim_available, trim_channels) --

export interface Trim {
  cycleS: number | null;
  cycleLong: boolean;
  available: boolean;
  /** The labels the trim keeps (the channels its rule keeps). */
  keeps: string[];
  /** The trim is on (core: trim_active, which persists). */
  active: boolean;
}

export function trimOf(r: CoreReply | null): Trim {
  const c = scannerField(r, 'cycle_s');
  const keeps = scannerField(r, 'trim_channels');
  return {
    cycleS: typeof c === 'number' && Number.isFinite(c) ? c : null,
    cycleLong: scannerField(r, 'cycle_long') === true,
    available: scannerField(r, 'trim_available') === true,
    keeps: Array.isArray(keeps) ? keeps.map(coreText).filter(Boolean) : [],
    active: scannerField(r, 'trim_active') === true,
  };
}

/** The offer is made: a long cycle, a trim to make, and none on. */
export function trimOffered(t: Trim): boolean {
  return t.cycleLong && t.available && !t.active;
}

// --- gale-key's state (appliance-core 270063f: status.keying) ----------------------------------

export interface Keying {
  /** answering, busy, not answering, not asked yet, or none (no gale-key here). */
  state: string;
  why: string;
  /** The standing modes on: machine, routing, auto_qsl, ale. */
  standing: string[];
  grants?: { service: string; mode: string }[];
  /** y dialogs holding a token now. */
  held: number;
}

/** status.keying, or null when the core gives none (a core before gale-key). */
export function keyingOf(st: unknown): Keying | null {
  const k = st && typeof st === 'object' ? (st as O).keying : null;
  if (!k || typeof k !== 'object') return null;
  const o = k as O;
  const grants = Array.isArray(o.grants) ? o.grants.flatMap((value: unknown) => {
    if (!value || typeof value !== 'object') return [];
    const row = value as O;
    return typeof row.service === 'string' && typeof row.mode === 'string' && row.service && row.mode
      ? [{ service: row.service, mode: row.mode }] : [];
  }) : undefined;
  return {
    state: coreText(o.controller ?? o.gale_key) || t('keying.unknown'),
    why: coreText(o.why),
    standing: Array.isArray(o.standing) ? o.standing.map(coreText).filter(Boolean) : [],
    ...(grants === undefined ? {} : { grants }),
    held: typeof o.held === 'number' ? o.held : 0,
  };
}

/** A mode in words as the sheet has it; a mode it has none for stays as the core named it. */
const modeWordsOf = (m: string): string => (['machine', 'routing', 'auto_qsl', 'ale'].includes(m) ? modeWords(m) : m);

/** The standing grants in words: "routing, auto-QSL", or "none". */
export function standingText(k: Keying | null): string {
  if (!k) return t('keying.not-known');
  return k.standing.length ? k.standing.map(modeWordsOf).join(', ') : t('keying.none');
}

/** Each active grant and the service that authorized it, when the controller reports both. */
export function standingByServiceText(k: Keying | null): string {
  return k?.grants
    ? k.grants.map(({ mode, service }) => t('keying.grant', { mode: modeWordsOf(mode), service })).join(', ') || t('keying.none')
    : standingText(k);
}
