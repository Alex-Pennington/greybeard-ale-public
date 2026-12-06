// BBS-SETUP's fields (spec gale-term-mm-bbs-screens.md v1.2, BBS-SETUP; gale-term BBS_FIELDS as
// built; docs/api.md Settings, checked against core 76390b1's bbs_get). Plain words first.
//
// W3 review N6: every number's range is the core's own, from bbs_set's checks in
// appliance-core/src/bbs.cpp at 76390b1 (Settings set, the as_int calls):
//   ack_delay_ms    0 to 600000        bbs.cpp:342
//   max_errors      0 to 100           bbs.cpp:351
//   zee_max_bytes   0, or 256 to 8192  bbs.cpp:354 (8192 is kMaxBody, frame.h:36)
//   data_rate_bps   50 to 9600         bbs.cpp:358
//   duty_s          5 to 3600          bbs.cpp:361
//   purge_days      1 to 3650          bbs.cpp:364
//   auto_mark_days  0 to 3650          bbs.cpp:367
//   auto_per_hour   0 to 120           bbs.cpp:370
import { stationProblem } from '../../core/addresses';
import { t } from '../../sheet';

/** What turning machine mode ON means, in words. */
export const machineOnText = (): string => t('bbs-machine-on');

export type BbsValue = string | number | boolean;
export type BbsValues = Record<string, BbsValue>;

export interface BbsField {
  key: string;
  label: string;
  /** bool: Enter or Space flips it. choice: Enter or Space moves to the next. num, text: Enter opens a box. fixed: shown only. */
  kind: 'bool' | 'num' | 'text' | 'choice' | 'fixed';
  choices?: [string, string][];
  help: string;
  /** num: the core's range (bbs_set refuses outside it). */
  min?: number;
  max?: number;
  /** num: 0 is taken as well as min to max (zee_max_bytes: 0 is "worked out"). */
  orZero?: boolean;
}

/**
 * A field as the sheet words it: label and help (bbs-field.<key>, bbs-field.<key>.help) and each
 * choice's words (bbs-field.<key>.<choice>), read when used, so the profile in force is the one drawn.
 */
function field(key: string, kind: BbsField['kind'], more: { choices?: string[]; min?: number; max?: number; orZero?: boolean } = {}): BbsField {
  const { choices, ...rest } = more;
  return Object.assign({
    key,
    kind,
    get label() { return t(`bbs-field.${key}`); },
    get help() { return t(`bbs-field.${key}.help`); },
    get choices(): [string, string][] | undefined { return choices?.map((c): [string, string] => [c, t(`bbs-field.${key}.${c}`)]); },
  }, rest);
}

export const BBS_FIELDS: BbsField[] = [
  field('machine_mode', 'bool'),
  field('machine_call', 'fixed'),
  field('accept', 'choice', { choices: ['calls', 'calls_ris', 'all'] }),
  field('ack', 'choice', { choices: ['auto', 'off'] }),
  field('ack_delay_ms', 'num', { min: 0, max: 600000 }),
  field('ack_to', 'text'),
  field('commands_ct_only', 'bool'),
  field('max_errors', 'num', { min: 0, max: 100 }),
  field('accept_malformed', 'bool'),
  field('zee_multi', 'bool'),
  field('zee_max_bytes', 'num', { min: 256, max: 8192, orZero: true }),
  field('zee_limit', 'fixed'),
  field('data_rate_bps', 'num', { min: 50, max: 9600 }),
  field('duty_s', 'num', { min: 5, max: 3600 }),
  field('remote_sync', 'fixed'),
  field('duplicates', 'fixed'),
  field('purge_days', 'num', { min: 1, max: 3650 }),
  field('auto_mark_days', 'num', { min: 0, max: 3650 }),
  field('auto_per_hour', 'num', { min: 0, max: 120 }),
];

/** The fields the screen may change (not fixed). */
export const BBS_EDITABLE = BBS_FIELDS.filter((f) => f.kind !== 'fixed').map((f) => f.key);

/** A value in words: ON/OFF for machine mode, Y/N for the rest, a choice's plain words. */
export function valueText(key: string, v: unknown): string {
  const f = BBS_FIELDS.find((x) => x.key === key);
  if (typeof v === 'boolean') return key === 'machine_mode' ? t(v ? 'bbs-value.on' : 'bbs-value.off') : t(v ? 'bbs-value.yes' : 'bbs-value.no');
  if (v === undefined || v === null || v === '') return t('bbs-value.none');
  const c = f?.choices?.find(([k]) => k === v);
  return c ? c[1] : String(v);
}

/**
 * The sheet entry valueText draws for a value, or undefined for the core's own value. A cell names
 * its entry from this, not from its words, since two entries may draw the same words (OFF).
 */
export function valueTag(key: string, v: unknown): string | undefined {
  const f = BBS_FIELDS.find((x) => x.key === key);
  if (typeof v === 'boolean') return key === 'machine_mode' ? (v ? 'bbs-value.on' : 'bbs-value.off') : v ? 'bbs-value.yes' : 'bbs-value.no';
  if (v === undefined || v === null || v === '') return 'bbs-value.none';
  return f?.choices?.some(([k]) => k === v) ? `bbs-field.${key}.${String(v)}` : undefined;
}

/** The editable values bbs_get gave, typed as the core gives them. */
export function draftOf(held: Record<string, unknown>): BbsValues {
  const out: BbsValues = {};
  for (const k of BBS_EDITABLE) {
    const v = held[k];
    if (typeof v === 'string' || typeof v === 'number' || typeof v === 'boolean') out[k] = v;
  }
  return out;
}

/**
 * The draft once a save's reload lands: the core's values (`fresh`), except a field changed on the
 * screen since the save was asked with `asked`. The question closes at the y and the screen takes
 * keys while the save and its reload are on their way, so an edit made then is kept, not dropped.
 */
export function draftAfterSave(fresh: BbsValues, asked: BbsValues, now: BbsValues): BbsValues {
  const out = { ...fresh };
  for (const k of BBS_EDITABLE) if (k in now && now[k] !== asked[k]) out[k] = now[k];
  return out;
}

/** A typed value for a num or text field: the value, or why not. */
export function parseField(f: BbsField, text: string): { ok: true; value: BbsValue } | { ok: false; why: string } {
  const v0 = text.trim();
  const label = f.label.trim();
  if (f.kind === 'num') {
    if (!/^\d+$/.test(v0)) return { ok: false, why: t('bbs-parse.digits', { label }) };
    const n = Number(v0);
    if (f.orZero && n === 0) return { ok: true, value: 0 };
    if ((f.min !== undefined && n < f.min) || (f.max !== undefined && n > f.max)) {
      return { ok: false, why: t(f.orZero ? 'bbs-parse.range-or-zero' : 'bbs-parse.range', { label, min: f.min ?? '', max: f.max ?? '' }) };
    }
    return { ok: true, value: n };
  }
  const v = v0.toUpperCase();
  if (f.key === 'ack_to' && v === 'ALL') return { ok: false, why: t('bbs-parse.ack-to-all') };
  if (f.key === 'ack_to' && v) {
    const bad = stationProblem(v, t('bbs-parse.ack-to-noun'));
    if (bad) return { ok: false, why: bad };
  }
  return { ok: true, value: v };
}
