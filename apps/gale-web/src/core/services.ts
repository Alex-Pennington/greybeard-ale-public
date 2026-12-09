// The services this station works, as the core lists them (Application layer: the operator's
// screens). Roadmap greybeard-ale #18, section 2: "One system, any number of services. A service
// is a name plus a logic table. The table is data. No program carries service rules in code", and
// no program accepts a fixed list of names. The kiosk "shows the services the core lists".
//
// The one source is the core's services_list (the core's docs/api.md, "Services"): one
// entry per service table, with the columns that carry no frequency. Nothing here names a service
// or holds a service's rule: every rule the screens apply is a column of that list.
//
// Routing is the only guard between services, and the core's route function is where a crossing
// is refused for good. The check here (serviceRefusal) only stops one before anything is written,
// and before the y question, with the reason on screen. It fails closed: while the list can't be
// read, nothing is sent.

import type { CoreReply } from './types';
import { safeText } from '../screens/rxlog/rx';
import { t } from '../sheet';

type O = Record<string, unknown>;
const rows = (v: unknown): O[] => (Array.isArray(v) ? (v as unknown[]).filter((x): x is O => !!x && typeof x === 'object') : []);
const strs = (v: unknown): string[] => (Array.isArray(v) ? v.filter((x): x is string => typeof x === 'string' && x !== '') : []);

/** A service name as the core keys it: trimmed, lower case. '' for none. */
export function serviceKey(v: unknown): string {
  return typeof v === 'string' ? v.trim().toLowerCase() : '';
}

/** One service as services_list gives it: the table's columns the kiosk reads (never a frequency). */
export interface ServiceRow {
  /** The service's name as the core keys it: what a send carries. */
  service: string;
  /** `display_name`: what the kiosk shows. */
  name: string;
  /** The station works it (the table's `worked`, less the operator's off). */
  worked: boolean;
  /** It may transmit from this station; false: it only receives. */
  transmit: boolean;
  /** A send of it can key now: worked, may transmit, and not listen only (`keys`). */
  keys: boolean;
  /** It needs a call and has none: it receives and never keys (`listen_only`, the rule in force now). */
  listenOnly: boolean;
  /** The table's rule: with no call, it only listens (`listen_only_without_call`). */
  listenOnlyWithoutCall: boolean;
  /** The table names an identity file: identity_get and identity_set work for it (`identity`). */
  identity: boolean;
  /** The identity file is there (`identity_found`). */
  identityFound: boolean;
  /** Its own calls, from its identity file (`addresses`). */
  addresses: string[];
  /** Why the identity file could not be read, or '' (`own_error`). */
  ownError: string;
  /** A station ID goes out. */
  stationId: boolean;
  /** The compose formats (procedure ids) it may send. */
  formats: string[];
  /** Traffic may be enciphered. */
  encryption: boolean;
  /** The acknowledgement behaviour (`acks`): `none`, or the core's. */
  acks: string;
  /** The service’s waveform capabilities (`waveforms`). */
  waveforms: string[];
  payloadModes: string[];
  voiceModes: string[];
  /** Maximum clip bytes on this service's current voice send path. */
  voiceClipMaxBytes: number | null;
  /** The label of the channel the radio rests on for it, or '' (`park_channel`; never a frequency). */
  parkChannel: string;
  /** The automatic modes it allows (`routing`, `machine`, `auto_qsl`, `ale`: the answer to an ALE call). */
  automaticModes: string[];
  /** The table lets the operator turn it on (`can_turn_on`); false: SETTINGS can only show it. */
  canTurnOn: boolean;
  /**
   * Older than this many seconds, a reference item of this service (its word log beside compose)
   * carries the "old" mark (`reference_old_s`); null: never marked.
   */
  referenceOldS: number | null;
  /** Its own names (calls, channels, nets) must not go out in another service's send unasked (`names_private`). */
  namesPrivate: boolean;
  /** The trim rule the scanner offers for it (`trim`), or null. */
  trim: string | null;
}

/** services_list's services, in the core's order; none when the reply can't be read. */
export function servicesOf(r: CoreReply | null): ServiceRow[] {
  if (!r?.ok) return [];
  return rows(r.services).filter((o) => serviceKey(o.service) !== '').map((o) => ({
    service: serviceKey(o.service),
    name: safeText(o.display_name) || safeText(o.service),
    worked: o.worked === true,
    transmit: o.transmit === true,
    keys: o.keys === true,
    listenOnly: o.listen_only === true,
    listenOnlyWithoutCall: o.listen_only_without_call === true,
    identity: o.identity === true,
    identityFound: o.identity_found === true,
    addresses: strs(o.addresses).map((a) => safeText(a)).filter(Boolean),
    ownError: o.own_error ? safeText(o.own_error) : '',
    stationId: o.station_id === true,
    formats: strs(o.formats),
    encryption: o.encryption === true,
    acks: safeText(o.acks) || 'none',
    waveforms: strs(o.waveforms),
    payloadModes: strs(o.payload_modes),
    voiceModes: strs(o.voice_modes),
    voiceClipMaxBytes: typeof o.voice_clip_max_bytes === 'number' && Number.isSafeInteger(o.voice_clip_max_bytes) &&
      o.voice_clip_max_bytes > 0 ? o.voice_clip_max_bytes : null,
    parkChannel: safeText(o.park_channel),
    automaticModes: strs(o.automatic_modes),
    canTurnOn: o.can_turn_on === true,
    referenceOldS: typeof o.reference_old_s === 'number' && Number.isFinite(o.reference_old_s) && o.reference_old_s > 0 ? o.reference_old_s : null,
    namesPrivate: o.names_private === true,
    trim: typeof o.trim === 'string' && o.trim !== '' ? o.trim : null,
  }));
}

/** The services a message can be sent in from this station: worked, and allowed to transmit. */
export function sendable(list: readonly ServiceRow[]): ServiceRow[] {
  return list.filter((s) => s.worked && s.transmit);
}

/** What the station's services are, as the frame last read them. */
export interface StationServices {
  /** The list was read. While it isn't, every send is refused (fail closed). */
  known: boolean;
  /** Why the list can't be read, or "". */
  why: string;
  /** Every service the core has a table for, worked or not, in the core's order. */
  list: ServiceRow[];
}

/** The station's services from a services_list reply, failing closed. */
export function stationServices(r: CoreReply | null): StationServices {
  if (r === null) return { known: false, why: t('services.not-read'), list: [] };
  if (!r.ok) {
    const e = safeText(r.error ?? t('services.no-reply'));
    return { known: false, why: /^unknown (cmd|command)/i.test(e) ? t('services.no-call') : t('services.unreadable', { error: e }), list: [] };
  }
  if (!Array.isArray(r.services)) return { known: false, why: t('services.no-list'), list: [] };
  return { known: true, why: '', list: servicesOf(r) };
}

/** The services the station works, in the core's order. */
export function worked(s: StationServices): ServiceRow[] {
  return s.list.filter((x) => x.worked);
}

/** A service's display name: the table's, else its key; '?' for none. */
export function serviceName(s: StationServices | readonly ServiceRow[], service: string): string {
  const list = Array.isArray(s) ? (s as readonly ServiceRow[]) : (s as StationServices).list;
  const k = serviceKey(service);
  return list.find((x) => x.service === k)?.name ?? (k ? safeText(k) : t('services.unknown'));
}

/**
 * An item's service: its `service`, else `world` (the alias, for one release). '' when it names
 * none: such an item is refused, never read as any service (roadmap #18, section 2: "A value no
 * table defines is refused", never read as any default).
 */
export function itemService(v: unknown): string {
  if (v && typeof v === 'object' && !Array.isArray(v)) {
    const o = v as O;
    return serviceKey(o.service) || serviceKey(o.world);
  }
  return serviceKey(v);
}

/** The core's automatic modes, by their keys (the table's `automatic_modes`). */
export type AutoMode = 'routing' | 'machine' | 'auto_qsl' | 'ale' | 'ale_follow_on';

/** What a send says about the service of what it sends (ConfirmSpec.service). */
export interface ServiceSpec {
  /**
   * The service of each thing the send carries or answers: a service name, or a record with
   * `service` (or `world`). A function is read after the question's check, so a check that reads
   * the items can fill it. `{auto}`: an automatic sender (routing, machine answers, auto-QSL),
   * allowed where a service the station works lists that mode in `automatic_modes`.
   */
  items: readonly unknown[] | (() => readonly unknown[]) | { auto: AutoMode };
  /**
   * A mode this question turns on (routing, machine mode, auto-QSL): its y is a standing grant, and
   * the question says so (standingLine), for the send's service.
   */
  standing?: string;
  /** The thing in words: "this message", "the reply's original". */
  what: string;
  /** The text going out, checked for other services' names (confirm/other-names.ts). */
  text?: () => string;
}

/** The automatic modes the core names, and the sheet's tag for each one's words. */
const MODE_TAGS: Record<string, string> = { machine: 'mode.machine', routing: 'mode.routing', auto_qsl: 'mode.auto_qsl', ale: 'mode.ale', ale_follow_on: 'mode.ale_follow_on' };

/** An automatic mode in words. */
export function modeWords(m: string): string {
  return Object.hasOwn(MODE_TAGS, m) ? t(MODE_TAGS[m]) : safeText(m);
}

/** The mode a question's words name (a ConfirmSpec's `standing`): the reverse of modeWords, null for none. */
export function modeOfWords(words: string): AutoMode | null {
  return (Object.keys(MODE_TAGS) as AutoMode[]).find((m) => modeWords(m) === words) ?? null;
}

/** The worked services that allow an automatic mode. */
export function autoServices(s: StationServices, mode: AutoMode): ServiceRow[] {
  return worked(s).filter((x) => x.transmit && x.automaticModes.includes(mode));
}

export const isAuto = (items: ServiceSpec['items']): items is { auto: AutoMode } => !!items && typeof items === 'object' && !Array.isArray(items) && 'auto' in items;

/** The items' services, in order ('' where an item names none). */
function itemsOf(s: StationServices, spec: ServiceSpec): string[] {
  if (isAuto(spec.items)) return autoServices(s, spec.items.auto).map((x) => x.service);
  const items = typeof spec.items === 'function' ? spec.items() : spec.items;
  return items.map(itemService);
}

/**
 * The service a send goes in: the service of what it carries. null when it carries nothing (a
 * tune, a setting), names no service, or (an automatic sender) no worked service allows the mode.
 * serviceRefusal says when a send's items are of two services.
 */
export function sendService(s: StationServices, spec: ServiceSpec | 'none' | undefined): string | null {
  if (!spec || spec === 'none') return null;
  const first = itemsOf(s, spec)[0];
  return first ? first : null;
}

/** LISTEN ONLY for one service, in words. */
export function listenOnlyWhy(name: string): string {
  return t('services.listen-only', { name });
}

/**
 * Why a send is refused for its service, or null. A send goes in one service: every item it
 * carries is of that service (else it is a crossing), the station works it, it may transmit here,
 * and it has its call. `spec` 'none' (or undefined): the act sends no item (a tune); it is refused
 * only when no service the station works may key.
 */
export function serviceRefusal(s: StationServices, spec: ServiceSpec | 'none' | undefined): string | null {
  if (!s.known) return t('services.refuse-unknown', { why: s.why });
  const on = worked(s);
  if (!spec || spec === 'none') {
    if (!on.length) return t('services.refuse-none-worked');
    if (on.every((x) => !x.transmit || x.listenOnly)) {
      const lo = on.filter((x) => x.transmit && x.listenOnly);
      return lo.length ? listenOnlyWhy(lo.map((x) => x.name).join(', ')) : t('services.refuse-none-transmit');
    }
    return null;
  }
  if (isAuto(spec.items)) {
    const mode = spec.items.auto;
    const can = autoServices(s, mode).filter((x) => !x.listenOnly);
    if (!can.length) return t('services.refuse-no-mode', { what: spec.what, mode: modeWords(mode) });
    return null;
  }
  let service = '';
  for (const k of itemsOf(s, spec)) {
    if (!k) return t('services.refuse-no-service', { what: spec.what });
    const row = s.list.find((x) => x.service === k);
    if (!row) return t('services.refuse-no-table', { what: spec.what, service: safeText(k) });
    if (service && k !== service) return t('services.refuse-crossing', { what: spec.what, a: serviceName(s, k), b: serviceName(s, service), note: t('services.no-crossing') });
    service = k;
  }
  if (!service) return null;
  const row = s.list.find((x) => x.service === service)!;
  if (!row.worked) {
    return row.canTurnOn
      ? t('services.refuse-off', { what: spec.what, name: row.name })
      : t('services.refuse-not-worked', { what: spec.what, name: row.name, note: t('services.no-crossing') });
  }
  if (!row.transmit) return t('services.refuse-receive-only', { what: spec.what, name: row.name });
  if (row.listenOnly) return listenOnlyWhy(row.name);
  if (!row.keys) return t('services.refuse-cannot-key', { what: spec.what, name: row.name });
  return null;
}

/** The line a mode's question carries: its y is a standing grant (Alex: "Standing y per mode"). */
export function standingLine(mode: string, names: readonly string[]): string {
  return t('services.standing-line', { names: names.join(', ') || t('services.no-service'), mode });
}

/**
 * The status strip's service part: the worked services by name, each LISTEN ONLY where it needs a
 * call and has none; null before the list is read. `bad` when one is listen only, or none is worked.
 */
export function serviceStrip(s: StationServices): { text: string; bad: boolean } | null {
  if (!s.known) return null;
  const on = worked(s);
  if (!on.length) return { text: t('services.none-worked'), bad: true };
  const text = on.map((x) => (x.listenOnly ? t('services.strip-listen-only', { name: x.name.toUpperCase() }) : x.name.toUpperCase())).join(' + ');
  return { text, bad: on.some((x) => x.listenOnly) };
}
