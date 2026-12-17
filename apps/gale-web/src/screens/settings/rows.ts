// Station settings control as gale-web reads it (core asks 24-31, the core repo's issue 3; the
// design of 2026-11-26). Pure functions, so the tests read them without a screen. None of these
// calls is in the core yet: the shapes are the stub's (core/stub-settings.ts), and everything here
// takes a missing field, a missing call or a refusal and says why instead of failing.
//
// Every core text goes through safeText (screens/rxlog/rx.ts): paths out, and anything that looks
// like a frequency is not shown. No screen shows a frequency: CHANNELS included (the core keeps
// channel labels only, appliance-core 34bf6ef).

import type { CoreReply } from '../../core/types';
import { freqNotShown, looksLikeFreq, safeText, unknownCmd } from '../rxlog/rx';
import { stationProblem } from '../../core/addresses';
import { t } from '../../sheet';

type O = Record<string, unknown>;
const obj = (v: unknown): O | null => (v && typeof v === 'object' && !Array.isArray(v) ? (v as O) : null);
const num = (v: unknown): number | undefined => (typeof v === 'number' && Number.isFinite(v) ? v : undefined);

/** The core's row types (docs/api.md, settings_list): `call` is the station call; `action` is set by another call. */
export type SettingType = 'int' | 'choice' | 'bool' | 'text' | 'call' | 'list' | 'action';
export type Gate = 'none' | 'confirm' | 'traffic';

export interface Setting {
  /** The row's key in the list (its setting key). */
  id: string;
  key: string;
  group: string;
  label: string;
  type: SettingType;
  min?: number;
  max?: number;
  choices: string[];
  unit: string;
  /** "locked": the kiosk shows it and can't change it. A class gale-web can't read is locked. */
  locked: boolean;
  gate: Gate;
  guide: string;
  value: string;
  why: string;
  /** now or restart: when a change takes effect. */
  applies: 'now' | 'restart';
  /** operator, command line, config or default: where the value came from. */
  source: string;
  def: string;
  /** The saved value differs from the one in force since start. */
  pendingRestart: boolean;
  help: string;
  /** Said on the question for a gated row (the core's own words). */
  warning: string;
  /** An action row: the call that sets it (identity_set; cipher_install, cipher_remove). */
  call: string;
}

/** A key as the core reads it: lower case, - for _ ("ptt_line" is "ptt-line"). */
export const canonKey = (k: string) => k.trim().toLowerCase().replace(/_/g, '-');

/** The ask each call came with on the core repo's issue 3. */
export const ASK: Record<string, number> = {
  settings_list: 34, settings_set: 34, settings_reset: 34, keying_settings: 36, identity_get: 33, identity_set: 33, sched_list: 28, sched_put: 28, sched_remove: 27,
  channels_list: 29, channel_put: 29, channel_remove: 27, book_list: 27, book_put: 27, book_remove: 27,
  key_import: 31, key_open: 31, key_zeroize: 31,
};

export interface Availability {
  ok: boolean;
  why: string;
  /** The core has no such call ("unknown cmd"): asked again only every RX_BACKOFF_MS. */
  missing: boolean;
}

/** A read's reply as available or not, and why not, in plain words. */
export function availability(r: CoreReply | null, call: string): Availability {
  if (!r) return { ok: false, why: t('settings.reading'), missing: false };
  if (unknownCmd(r)) return { ok: false, why: t('settings.unavailable.no-call', { call, ask: ASK[call] ?? '?' }), missing: true };
  if (!r.ok) return { ok: false, why: t('settings.unavailable', { why: safeText(r.error ?? t('settings.no-reply')) }), missing: false };
  if (r.available === false) return { ok: false, why: t('settings.unavailable', { why: safeText(r.why ?? t('settings.no-data')) }), missing: false };
  return { ok: true, why: '', missing: false };
}

const TYPES: readonly SettingType[] = ['int', 'choice', 'bool', 'text', 'call', 'list', 'action'];
const GATES: readonly Gate[] = ['none', 'confirm', 'traffic'];

/**
 * Host plumbing (Alex, v1.9: "Only host plumbing"): host files, never set from the kiosk,
 * whatever class the core gives them. gale-web holds this floor itself (independent review).
 */
export const HOST_PLUMBING = ['store-root', 'db-dir', 'gale-dir', 'web-root', 'keying-file', 'own-address', 'link', 'link-socket', 'tx-cmd', 'tx-arg', 'advisor', 'advisor-arg'] as const;
/** The core's host-plumbing groups (settings.cpp make_table): every row in them is the host's. */
export const HOST_GROUPS = ['paths', 'ports', 'link', 'programs'] as const;
export const hostWhy = () => t('settings.host-why');
/**
 * The core's two Traffic rows that start with link- and are the operator's (settings.cpp, 18d33ed:
 * group Traffic, class operator): not host plumbing, so not caught by the link- rule.
 */
const LINK_TRAFFIC = new Set(['link-gate', 'link-wait']);
const isPlumbing = (key: string, group = '') => {
  const k = canonKey(key);
  return (HOST_PLUMBING as readonly string[]).includes(k) || /^s5066-/.test(k) || /-port$/.test(k) || (/^link-/.test(k) && !LINK_TRAFFIC.has(k)) || /-(dir|file|socket|own-address|words)$/.test(k)
    || (HOST_GROUPS as readonly string[]).includes(group.trim().toLowerCase());
};

/**
 * The least gate gale-web asks for these keys, whatever the core says (independent review): they
 * can put traffic on the air, key the radio, or throw traffic away.
 */
export const MIN_GATE: Readonly<Record<string, Gate>> = {
  'tx-mode': 'confirm', 'ptt-line': 'confirm', 'cat-ptt': 'confirm',
  station: 'confirm', 'expire-h': 'confirm', 'parts-hold-h': 'confirm',
};
const RANK: Record<Gate, number> = { none: 0, confirm: 1, traffic: 2 };
const stronger = (a: Gate, b: Gate | undefined): Gate => (b !== undefined && RANK[b] > RANK[a] ? b : a);

/** A key, label or unit that names a frequency: the row is never drawn (independent review, blocker 1). */
const FREQ_WORDS = /hz|freq|dial|qrg/i;

/**
 * One settings_list row, or null: without a key, or when it could show a frequency (its key,
 * label or unit names one, or its value, a choice or its range looks like one, alone or with its
 * unit). No screen shows a frequency. A class or gate it can't read errs safe: locked, confirm.
 */
export function settingOf(x: unknown): Setting | null {
  const o = obj(x);
  if (!o || typeof o.key !== 'string' || o.key === '') return null;
  const raw = (v: unknown) => (v === undefined || v === null ? '' : String(v));
  const unitRaw = raw(o.unit);
  if ([o.key, raw(o.label), unitRaw].some((t) => FREQ_WORDS.test(t) || looksLikeFreq(t))) return null;
  const choicesRaw = Array.isArray(o.choices) ? o.choices.map(raw) : [];
  const joined = [raw(o.value), ...choicesRaw, raw(o.min), raw(o.max)].filter(Boolean).flatMap((v) => [v, `${v} ${unitRaw}`, `${v}${unitRaw}`]);
  if (joined.some(looksLikeFreq)) return null;
  const key = safeText(o.key);
  const type = TYPES.includes(o.type as SettingType) ? (o.type as SettingType) : 'text';
  const group = safeText(o.group ?? '') || t('settings.group-other');
  const plumbing = isPlumbing(key, group);
  const gate = stronger(GATES.includes(o.gate as Gate) ? (o.gate as Gate) : 'confirm', MIN_GATE[canonKey(key)]);
  const value = Array.isArray(o.value) ? o.value.map(raw).join(', ') : raw(o.value);
  return {
    id: key, key, group, label: safeText(o.label ?? '') || key, type,
    min: num(o.min), max: num(o.max),
    choices: choicesRaw.length ? choicesRaw.map((c) => safeText(c)).filter(Boolean) : type === 'bool' ? ['yes', 'no'] : [],
    unit: safeText(unitRaw), locked: plumbing || o.class !== 'operator', gate, guide: safeText(o.guide ?? ''),
    value: safeText(value), why: plumbing ? hostWhy() : safeText(o.why ?? (o.class === 'locked' ? o.help : '') ?? ''),
    applies: o.applies === 'now' ? 'now' : 'restart', source: safeText(o.source ?? ''), def: safeText(o.default ?? ''),
    pendingRestart: o.pending_restart === true, help: safeText(o.help ?? ''), warning: safeText(o.warning ?? ''),
    call: type === 'action' ? safeText(o.call ?? '') : '',
  };
}

/** settings_list's `settings` as rows (the core's docs/api.md, 6397d05). */
/** Rows the core has retired: never drawn, whatever the core sends (the core's docs/api.md, "settings_list"). */
export const RETIRED = new Set(['world', 'tx-world', 'parts-resend-per-hour']);

export function settingsOf(r: CoreReply | null): Setting[] {
  if (!r?.ok || !Array.isArray(r.settings)) return [];
  return r.settings.map(settingOf).filter((x): x is Setting => x !== null && !RETIRED.has(canonKey(x.key)));
}

/** The group labels settings_list gave, by id. */
export function groupLabels(r: CoreReply | null): Record<string, string> {
  const out: Record<string, string> = {};
  if (r?.ok && Array.isArray(r.groups)) for (const g of r.groups) { const o = obj(g); if (o && typeof o.id === 'string') out[safeText(o.id)] = safeText(o.label ?? o.id); }
  return out;
}

/** Rows in the groups' order (as listed, then any other), each group's rows as the core gave them. */
export function grouped(rows: Setting[], labels: Record<string, string>): { group: string; label: string; rows: Setting[] }[] {
  const order = [...Object.keys(labels), ...rows.map((r) => r.group).filter((g) => !(g in labels))];
  const seen = new Set<string>();
  const out: { group: string; label: string; rows: Setting[] }[] = [];
  for (const g of order) {
    if (seen.has(g)) continue;
    seen.add(g);
    const rs = rows.filter((r) => r.group === g);
    if (rs.length) out.push({ group: g, label: labels[g] ?? g, rows: rs });
  }
  return out;
}

/** The value as shown: with its unit, "-" for empty. The joined text goes through safeText again. */
export function valueText(s: Pick<Setting, 'value' | 'unit'>): string {
  if (s.value === '') return t('settings.none');
  return safeText(s.unit ? `${s.value} ${s.unit}` : s.value);
}

/** What may be typed: the range, the choices, on or off. */
export function rangeText(s: Setting): string {
  if (s.type === 'int') {
    const r = s.min !== undefined && s.max !== undefined ? t('settings.range.between', { min: s.min, max: s.max }) : s.min !== undefined ? t('settings.range.min', { min: s.min }) : s.max !== undefined ? t('settings.range.max', { max: s.max }) : t('settings.range.int');
    return safeText(s.unit ? `${r} ${s.unit}` : r);
  }
  if (s.type === 'bool') return t('settings.range.bool');
  if (s.type === 'choice') return safeText(s.choices.join(', '));
  if (s.type === 'call') return t('settings.range.call');
  if (s.type === 'action') return s.call ? t('settings.set-with', { call: s.call }) : t('settings.none');
  if (s.type === 'list') return t('settings.range.list');
  return t('settings.range.text');
}

/** The gate in plain words (the guide page says the same). */
export const gateWords = (g: Gate): string => (g === 'none' ? t('settings.gate.none') : g === 'confirm' ? t('settings.gate.confirm') : t('settings.gate.traffic'));

/** Why a value can't be sent for this row, or null. gale-web's own check; the core checks again. */
export function valueProblem(s: Setting, value: string): string | null {
  if (s.locked || isPlumbing(s.key, s.group)) return t('settings.problem.locked', { why: isPlumbing(s.key, s.group) ? hostWhy() : s.why || lockedWhy() });
  if (s.type === 'action') return t('settings.problem.action', { label: s.label, call: s.call || t('settings.its-own-call') });
  // A value that looks like a frequency is never sent from here, nor from any screen.
  if (looksLikeFreq(value) || looksLikeFreq(s.unit ? `${value} ${s.unit}` : value)) return freqNotShown();
  // The core's address rules (core/addresses.ts).
  if (s.type === 'call' || canonKey(s.key) === 'station') return stationProblem(value, t('settings.station-call'));
  if (s.type === 'int') {
    if (!/^-?\d+$/.test(value) || !Number.isSafeInteger(Number(value))) return t('settings.range.int');
    const n = Number(value);
    if (s.min !== undefined && n < s.min) return t('settings.problem.min', { min: s.min });
    if (s.max !== undefined && n > s.max) return t('settings.problem.max', { max: s.max });
    return null;
  }
  if (s.type === 'bool' || s.type === 'choice') return s.choices.includes(value) ? null : t('settings.problem.choice', { choices: s.choices.join(', ') });
  if (/[\x00-\x1f]/.test(value)) return t('settings.problem.line');
  if (value.length > 200) return t('settings.problem.long');
  return null;
}

/** Why a locked row cannot be changed, when the core gave no reason. */
export const lockedWhy = () => t('settings.locked-why-default');

/** The next choice round (a bool's on and off): what t on BOOK sets. */
export function otherChoice(s: Setting): string {
  if (!s.choices.length) return s.value;
  const i = s.choices.indexOf(s.value);
  return s.choices[(i + 1) % s.choices.length];
}

/** A refusal or failure in plain words; "unknown" when no reply came, so the core may have done it. */
export function failText(r: CoreReply, refused: string, what: string): string {
  if (r.delivery === 'unknown') return t('settings.fail.unknown', { what, err: safeText(r.error ?? t('settings.no-reply')) });
  if (unknownCmd(r)) return t('settings.fail.no-call', { refused });
  return t('settings.fail.error', { refused, err: safeText(r.error ?? t('settings.no-reply')) });
}
