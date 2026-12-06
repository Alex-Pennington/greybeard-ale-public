// What this station is fitted with, as the core says it (Application layer). Nothing above the
// Data link may care which radio is fitted, so every screen asks here and none names a radio:
//
//  - the radios are receivers_status `radios[]` (the station controller's radio table): each row's
//    `roles` (what it does: transmit, receive), `receive`, `ptt`, `driver` and `scans` as the core
//    passes them on (core 23c80d4 docs/api.md). `role` is kept one release and only says whether the
//    radio transmits: it is read only by a core that has no `roles`;
//  - a scanner is fitted when a row says `scans: true`, or until the core says otherwise: `status`
//    link, station_health `scanner` and scanner_status `{fitted: false, why}` are the core's own word
//    and win. A receive-only radio that names a driver is not a scanner: `scans` is the word;
//  - a tuner is fitted when the core's tuner_status or status carries a tuner block, or says
//    `fitted: false`;
//  - the station keys through gale-key unless the transmit row's `ptt` names another program.
//
// Every answer is "fitted" while the core says nothing (a core before the fields, no reply yet): a
// station is never hidden on silence, only on the core's word or on a radio table that is there and
// says so. "Not fitted" is how the station is built, not a fault: callers never draw it red.

import type { CoreReply } from '../core/types';
import { safeText } from '../screens/rxlog/rx';
import { t } from '../sheet';

type O = Record<string, unknown>;
const obj = (v: unknown): O | null => (v && typeof v === 'object' && !Array.isArray(v) ? (v as O) : null);
const text = (v: unknown): string => (typeof v === 'string' ? safeText(v) : '');

export interface Fit {
  fitted: boolean;
  /** Why not, in the core's words when it gave them; '' when fitted. */
  why: string;
}

const FITTED: Fit = { fitted: true, why: '' };

/** The core's own `fitted: false` on a block, with its why; null when the block says nothing or says fitted. */
export function notFitted(block: unknown): string | null {
  const b = obj(block);
  if (!b || b.fitted !== false) return null;
  return text(b.why) || t('fit.not-fitted');
}

export interface RadioFact {
  radio: string;
  /** What the radio does, in the core's order: "transmit", "receive". */
  roles: string[];
  /** Where the core read the roles from ("radio table", "status"); '' when it does not say. */
  rolesFrom: string;
  /** Why the roles are the controller's word alone (`roles_why`); '' when the radio table gave them. */
  rolesWhy: string;
  /** The roles in words: "transmit and receive", "receive". */
  role: string;
  transmit: boolean;
  receive: boolean;
  /** The program that drives it, when the core names one. */
  driver: string;
  /** The program or line that keys it, from the radio table's ptt; '' when the core gives none. */
  ptt: string;
  /** The core's `scans: true`: the radio the scanner runs. */
  scans: boolean;
  /** The core said `scans` on this row (true or false), so a table of rows with none is a core before the field. */
  scansSaid: boolean;
}

/** The roles of a row: the core's `roles`, else (a core before it) the one-word `role` and `transmit`/`receive`. */
export function rolesOf(o: O): string[] {
  if (Array.isArray(o.roles)) return o.roles.filter((x): x is string => typeof x === 'string' && x !== '').map(safeText);
  const given = text(o.role);
  const transmit = o.transmit === true || /\btransmit\b/.test(given);
  const receive = o.receive === false ? false : o.receive === true || /\breceive\b/.test(given) || !transmit || given === '';
  return [...(transmit ? ['transmit'] : []), ...(receive ? ['receive'] : [])];
}

/** receivers_status `radios[]` as facts, in the core's order; null when the reply has no radios list. */
export function radioFacts(r: CoreReply | null): RadioFact[] | null {
  if (!r?.ok || !Array.isArray(r.radios)) return null;
  const out: RadioFact[] = [];
  for (const x of r.radios) {
    const o = obj(x);
    const radio = o ? text(o.radio) : '';
    if (!o || !radio) continue;
    const roles = rolesOf(o);
    out.push({
      radio, roles, rolesFrom: text(o.roles_from), rolesWhy: text(o.roles_why), role: roles.join(t('fit.role-join')) || t('fit.role-none'),
      transmit: roles.includes('transmit'), receive: roles.includes('receive'),
      driver: text(o.driver), ptt: text(o.ptt),
      scans: o.scans === true, scansSaid: typeof o.scans === 'boolean',
    });
  }
  return out;
}

export const noScannerWhy = (): string => t('fit.no-scanner');

/**
 * Whether a scanner is fitted: the core's word first (status link, station_health scanner,
 * scanner_status), then the radio table's `scans`; fitted when neither says (a core before `scans`).
 */
export function scannerFit(receivers: CoreReply | null, health: CoreReply | null, scanner: CoreReply | null, status: CoreReply | null = null): Fit {
  const said = notFitted(health?.ok ? health.scanner : null) ?? (scanner?.ok ? notFitted(scanner) : null) ?? notFitted(status?.link);
  if (said !== null) return { fitted: false, why: said };
  const facts = radioFacts(receivers);
  if (facts && facts.length && facts.some((f) => f.scansSaid) && !facts.some((f) => f.scans)) return { fitted: false, why: noScannerWhy() };
  return FITTED;
}

export const noTunerWhy = (): string => t('fit.no-tuner');

/** Whether a tuner is fitted: tuner_status (`fitted: false`, or ok with a null tuner block) and status.tuner. */
export function tunerFit(tuner: CoreReply | null, status: CoreReply | null): Fit {
  if (obj(status?.tuner)) return FITTED;
  if (tuner?.ok) {
    const why = notFitted(tuner);
    if (why !== null) return { fitted: false, why };
    if (obj(tuner.tuner)) return FITTED;
    if ('tuner' in tuner && tuner.tuner === null) return { fitted: false, why: text(tuner.why) || noTunerWhy() };
  }
  return FITTED;
}

export interface Keying {
  /** The transmit row, when the radio table has one. */
  radio: string;
  /** false: the radio table says another program keys it. true: gale-key, or the core says nothing. */
  viaGaleKey: boolean;
  /** The radio table's ptt for the transmit row; '' when none. */
  ptt: string;
  /** The core's reason no gale-key is fitted (`gale_key_why`), else the keying block's why; '' when none. */
  why: string;
}

/**
 * How the station keys. The core's status says `keying.gale_key: none` when no gale-key is set up
 * for the station; the transmit row's `ptt` names the program that keys it. Either says the station
 * does not key through gale-key. Silence keeps gale-key's screens as they were.
 */
export function keyingFit(receivers: CoreReply | null, status: CoreReply | null): Keying {
  const tx = radioFacts(receivers)?.find((f) => f.transmit);
  const gk = obj(status?.keying);
  const none = gk !== null && (gk.gale_key === 'none' || gk.controller === 'none' || gk.gale_key_fitted === false || gk.fitted === false);
  const ptt = tx?.ptt ?? '';
  const viaGaleKey = ptt ? /^gale-key$/i.test(ptt) : !none;
  return { radio: tx?.radio ?? '', viaGaleKey, ptt, why: text(gk?.gale_key_why) };
}

/** One line on how a station that does not key through gale-key keys, from the radio table's ptt. */
export function keyingWords(k: Keying): string {
  const who = k.radio ? `${k.radio}` : t('fit.transmit-radio');
  return k.ptt
    ? t('fit.keying-no-key-ptt', { who, ptt: k.ptt })
    : k.why ? t('fit.keying-no-key-why', { why: k.why })
      : t('fit.keying-no-key');
}
