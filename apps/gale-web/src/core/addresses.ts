// The core's address rules, in one place (coordinator, from Alex, 2026-11-26). Every place
// gale-web checks an address uses these: first start (setup), the forms' station fields,
// identity_set, own addresses, the station book, compose's to and from, retransmit, and the BBS
// guard list, alias map, routes and ack-to. The stub core uses them too, so it answers as the core.
//  - A station or ALE address: 1-16 characters of A-Z, 0-9 and '-'.
//  - An RI: 3-12 characters of A-Z, 0-9 and '-', at least one letter, no leading or trailing '-'.
// Lowercase is not an address: a screen puts what is typed into capitals before it checks.

import { t } from '../sheet';

export const STATION_MAX = 16;
export const RI_MIN = 3;
export const RI_MAX = 12;

const STATION = /^[A-Z0-9-]{1,16}$/;
const RI = /^(?=[A-Z0-9-]*[A-Z])[A-Z0-9][A-Z0-9-]{1,10}[A-Z0-9]$/;

export const stationRule = (): string => t('rule.station');
const riRule = (): string => t('rule.ri');

export function isStationAddress(v: string): boolean {
  return STATION.test(v);
}

export function isRi(v: string): boolean {
  return RI.test(v);
}

/** Why `v` is not a station address, or null. `what` names the field in the line. */
export function stationProblem(v: string, what = 'address'): string | null {
  if (v === '') return t('rule.empty', { what });
  if (v !== v.toUpperCase()) return t('rule.not-capitals', { what, value: v });
  return isStationAddress(v) ? null : t('rule.not-rule', { what, value: v, rule: stationRule() });
}

export function riProblem(v: string, what = 'RI'): string | null {
  if (v === '') return t('rule.empty', { what });
  if (v !== v.toUpperCase()) return t('rule.not-capitals', { what, value: v });
  return isRi(v) ? null : t('rule.not-rule', { what, value: v, rule: riRule() });
}

/** A station address or an RI (the guard list holds both). */
export function stationOrRiProblem(v: string, what = 'call or RI'): string | null {
  if (v !== '' && v === v.toUpperCase() && (isStationAddress(v) || isRi(v))) return null;
  return v === '' ? t('rule.empty', { what }) : t('rule.neither', { what, value: v, station: stationRule(), ri: riRule() });
}

/** Addresses separated by commas or spaces: the list, or why not. `max` caps how many. */
export function stationList(text: string, what = 'addresses', max = 16): string[] | string {
  const list = text.split(/[,\s]+/).filter(Boolean);
  for (const a of list) {
    const p = stationProblem(a, what);
    if (p) return p;
  }
  if (list.length > max) return t('rule.up-to', { what, max });
  return list;
}

/**
 * A service's own calls (identity_set; the core's docs/api.md "identity_get, identity_set"): each
 * 1 to 15 of A-Z, 0-9 and @, case-folded, duplicates dropped, at most 32. Its own rule, not the
 * station address rule: @ is ALE's fill. The same for every service: the core's rule, not a table's.
 */
const CALL = /^[A-Z0-9@]{1,15}$/;
export const CALLS_MAX = 32;
export const callRule = (): string => t('rule.call');

export function isCallAddress(v: string): boolean {
  return CALL.test(v);
}

/** The typed calls (spaces or commas), case-folded and without duplicates, or why not. */
export function callList(text: string, what = 'call'): string[] | string {
  const out: string[] = [];
  for (const a of text.toUpperCase().split(/[,\s]+/).filter(Boolean)) {
    if (!isCallAddress(a)) return t('rule.not-rule', { what, value: a, rule: callRule() });
    if (!out.includes(a)) out.push(a);
  }
  if (out.length > CALLS_MAX) return t('rule.up-to', { what, max: CALLS_MAX });
  return out;
}

/** Station addresses or RIs, separated by spaces or commas (a heading's routing line), or why not. */
export function stationOrRiList(text: string, what = 'addresses'): string[] | string {
  const list = text.split(/[,\s]+/).filter(Boolean);
  for (const a of list) {
    const p = stationOrRiProblem(a, what);
    if (p) return p;
  }
  return list;
}
