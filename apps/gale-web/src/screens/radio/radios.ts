// RADIO's radio rows, from receivers_status `radios[]` (appliance-core docs/api.md, receivers_status;
// station controller status.radios). Layer: Application. One row per entry, in the core's order:
// never one radio, no radio named here. Every text goes through safeText, so no frequency shows.
//
// receivers[] is read only when radios[] is absent (a core before radios[], one release): see
// rxlog/rx.ts receiverRows. Roles are the core's `roles` (what the radio does); `role` is read only from a core without it. What is fitted, and how the station keys, is frame/fit.ts.

import type { CoreReply } from '../../core/types';
import { safeText, unknownCmd } from '../rxlog/rx';
import { rolesOf } from '../../frame/fit';
import { sheet, t } from '../../sheet';
import { noReply } from './common';

type O = Record<string, unknown>;
const obj = (v: unknown): O | null => (v && typeof v === 'object' && !Array.isArray(v) ? (v as O) : null);
const text = (v: unknown): string => (typeof v === 'string' ? safeText(v) : '');

/** The controller's source words (the sheet's radio.state.<word>), as the core passes them on; undefined for any other word, which shows as sent. */
export const radioStateWord = (state: string): string | undefined => (Object.hasOwn(sheet().text, `radio.state.${state}`) ? t(`radio.state.${state}`) : undefined);

export interface RadioClaim {
  claim: string;
  owner: string;
  service: string;
  kind: string;
  priority: number | null;
  /** Unix seconds, or null. */
  since: number | null;
  keyed: boolean;
}

export interface RadioRow {
  radio: string;
  /** What it does, from the core's `roles` in its order: ["transmit", "receive"]. */
  roles: string[];
  /** The roles in words: "transmit and receive". */
  role: string;
  /** Why the roles are the controller's alone (`roles_why`, with `roles_from` "status"); '' when the radio table gave them. */
  rolesWhy: string;
  /** The program that drives it ('' none), and whether it is the radio the scanner runs (the core's `scans`). */
  driver: string;
  scans: boolean;
  /** How the radio table says it is keyed (its ptt), '' when the core gives none. */
  ptt: string;
  channel: string;
  service: string;
  state: string;
  /** Unix seconds, or null. */
  since: number | null;
  /** The text of `since` when it does not read as a time. */
  sinceText: string;
  mode: string;
  /** In plain words, why there is no mode; '' when there is one. */
  modeWhy: string;
  claim: RadioClaim | null;
  keyed: boolean | null;
  why: string;
}

export interface RadiosView {
  /** The rows, in the core's order. */
  rows: RadioRow[];
  /** false: the controller stopped answering; the rows are the last answered ones. */
  ok: boolean;
  /** Seconds since the status the rows came from was read, or null. */
  ageS: number | null;
  /** Why there is nothing, or why the rows are stale; '' when neither. */
  why: string;
}

/** The controller's UTC text ("2026-11-29 12:00:00", with or without T and Z) as unix seconds. */
export function utcSeconds(v: unknown): number | null {
  if (typeof v === 'number' && Number.isFinite(v) && v > 0) return v;
  if (typeof v !== 'string') return null;
  let s = v.trim();
  if (/^\d{4}-\d\d-\d\d[ T]\d\d:\d\d(:\d\d)?$/.test(s)) s = `${s.replace(' ', 'T')}Z`;
  else if (/^\d{4}-\d\d-\d\d \d\d:\d\d(:\d\d)?(\.\d+)?Z$/.test(s)) s = s.replace(' ', 'T');
  const n = Date.parse(s);
  return Number.isFinite(n) ? n / 1000 : null;
}

function claimOf(v: unknown): RadioClaim | null {
  const o = obj(v);
  if (!o) return null;
  return {
    claim: text(o.claim), owner: text(o.owner), service: text(o.service), kind: text(o.kind),
    priority: typeof o.priority === 'number' && Number.isFinite(o.priority) ? o.priority : null,
    since: utcSeconds(o.since), keyed: o.keyed === true,
  };
}

function rowOf(x: unknown): RadioRow | null {
  const o = obj(x);
  if (!o || typeof o.radio !== 'string' || o.radio === '') return null;
  const mode = text(o.mode);
  const roles = rolesOf(o);
  const since = utcSeconds(o.since);
  return {
    radio: safeText(o.radio),
    roles, role: roles.join(t('radio.roles.sep')) || t('radio.roles.none'),
    rolesWhy: text(o.roles_from) === 'radio table' ? '' : text(o.roles_why),
    driver: text(o.driver), scans: o.scans === true,
    ptt: text(o.ptt),
    channel: text(o.channel), service: text(o.service), state: text(o.state),
    since, sinceText: since === null ? text(o.since) : '',
    mode,
    modeWhy: mode ? '' : text(o.mode_why) || t('radio.mode.none'),
    claim: claimOf(o.claim),
    keyed: typeof o.keyed === 'boolean' ? o.keyed : null,
    why: text(o.why),
  };
}

/**
 * receivers_status's `radios` as rows, with whether the controller still answers. A core without
 * the call, or without `radios` (the older form), says so; with no controller the core's own
 * radios_why is the reason.
 */
export function radiosView(r: CoreReply | null): RadiosView {
  if (r === null) return { rows: [], ok: true, ageS: null, why: t('radio.reading') };
  if (unknownCmd(r)) return { rows: [], ok: false, ageS: null, why: t('radio.view.no-call') };
  if (!r.ok) return { rows: [], ok: false, ageS: null, why: t('radio.not-available', { why: safeText(r.error ?? noReply()) }) };
  if (!Array.isArray(r.radios)) return { rows: [], ok: false, ageS: null, why: t('radio.view.no-radios') };
  const rows = r.radios.map(rowOf).filter((x): x is RadioRow => x !== null);
  const ok = r.status_ok !== false;
  const ageS = typeof r.status_age_s === 'number' && Number.isFinite(r.status_age_s) ? r.status_age_s : null;
  const given = text(r.radios_why);
  if (!rows.length) return { rows, ok: false, ageS, why: given || t('radio.view.none-reported') };
  return { rows, ok, ageS, why: ok ? '' : given || t('radio.view.not-answering') };
}
