// Another service's private names in a send (Application layer). Station design v1.9 (Alex's
// rule: one service's outgoing sends are checked against another's calls, channel and net names,
// and a match needs a keyboard y before it sends). As a table rule (roadmap greybeard-ale #18, 3.3):
// a service whose table sets `names_private` keeps its names out of every other service's send
// unasked. A send in service S is checked against the names of every other service that sets it;
// a match leads the y question, so the keyboard y is given knowing it.
//
// Read inside the question's own flight (confirm/controller.ts), every source a read. For each
// other service P that sets `names_private` (the core's services_list: "its book's stations and
// nets must never go out in a send of another service"):
//  - its book's stations: book_list, every entry of P, by name, call, RI and ALE address;
//  - its nets: sched_list, every net of P, and every net that names no service (a name whose
//    service can't be told is checked, never let through);
//  - its channels: channels_list, every channel of P by name and label, and the window's labels
//    from scanner status whose `channel_services` entry is P;
//  - its own calls: P's `addresses` in services_list, or, when P's table names no identity file,
//    the station's own address (settings row `own-addresses`), which are then P's calls.
// The message center's `station` call belongs to no service and is never counted. The send's
// own service's calls are never counted. A source the core can't give is named in the question
// as not checked, never silently skipped.

import type { Api } from '../core/api';
import type { CoreReply } from './../core/types';
import { scannerField, settingRows, windowLabels, coreText } from '../core/scanner';
import { isStationAddress } from '../core/addresses';
import { itemService, serviceKey, type StationServices } from '../core/services';
import { t } from '../sheet';

type O = Record<string, unknown>;
const rows = (r: CoreReply, key: string): O[] => (Array.isArray(r[key]) ? (r[key] as unknown[]).filter((x): x is O => !!x && typeof x === 'object') : []);

export type NameKind = 'call' | 'station' | 'channel' | 'net';

export interface OtherNames {
  /** Upper case name to what it is and whose: a call, a book station's name, a channel name or label, or a net name. */
  names: Map<string, { kind: NameKind; service: string }>;
  /** Sources that could not be read, in words: the question says so. */
  unread: string[];
}

/** The services whose names a send in `service` is checked against: the others that set names_private. */
export function privateOthers(s: StationServices, service: string): { service: string; name: string }[] {
  return s.list.filter((x) => x.namesPrivate && x.service !== serviceKey(service)).map((x) => ({ service: x.service, name: x.name }));
}

/**
 * The window's channel services, in window order: scanner `channel_services` (the core passes an
 * older scanner's field on under this name); '' where it says none.
 */
export function windowServices(r: CoreReply | null): string[] {
  const v = scannerField(r, 'channel_services');
  const n = windowLabels(r).length;
  const a = Array.isArray(v) ? v : [];
  return Array.from({ length: n }, (_, i) => serviceKey(a[i]));
}

export async function otherNames(api: Api, s: StationServices, service: string, scanner: CoreReply | null): Promise<OtherNames> {
  const names: OtherNames['names'] = new Map();
  const unread: string[] = [];
  const others = privateOthers(s, service);
  if (!others.length) return { names, unread };
  const theirs = new Set(others.map((x) => x.service));
  // A net with no service is credited to the first private service: it is checked, and the
  // question says whose it may be.
  const anyOther = others[0].service;
  const self = s.list.find((x) => x.service === serviceKey(service));
  const mine = new Set((self?.addresses ?? []).map((c) => c.toUpperCase()));
  const add = (v: unknown, kind: NameKind, whose: string) => {
    const nm = coreText(v).toUpperCase();
    // A safeText placeholder ("(not shown: ...)") is never a name (review nit).
    if (nm.startsWith('(')) return;
    // A call is counted only when it is a station address by the core's rule (core/addresses.ts).
    if (kind === 'call' && !isStationAddress(nm)) return;
    if (nm.length >= 2 && !mine.has(nm) && !names.has(nm)) names.set(nm, { kind, service: whose });
  };
  for (const o of s.list.filter((x) => theirs.has(x.service))) for (const a of o.addresses) add(a, 'call', o.service);
  const noFile = s.list.filter((x) => theirs.has(x.service) && !x.identity);
  const [settings, book, chans, sched] = await Promise.all([
    noFile.length ? api.settings_list() : Promise.resolve<CoreReply>({ ok: true, settings: [] }),
    api.book_list(), api.channels_list(), api.sched_list(),
  ]);
  if (settings.ok) {
    for (const r of settingRows(settings)) {
      const k = String(r.key ?? '').toLowerCase().replace(/_/g, '-');
      if (k !== 'own-addresses' && k !== 'own-address') continue;
      // Each one on its own: one bad entry doesn't drop the good ones (add checks each).
      for (const a of String(r.value ?? '').toUpperCase().split(/[,\s]+/)) if (a) add(a, 'call', noFile[0].service);
    }
  } else unread.push(t('others.unread-address'));
  if (book.ok) {
    for (const e of rows(book, 'entries')) {
      const k = itemService(e);
      if (!theirs.has(k)) continue;
      add(e.name, 'station', k);
      for (const f of [e.call, e.ri, e.ale]) if (f) add(f, 'call', k);
    }
  } else unread.push(t('others.unread-book'));
  if (chans.ok) {
    for (const c of rows(chans, 'channels')) {
      const k = itemService(c);
      if (!theirs.has(k)) continue;
      add(c.name, 'channel', k);
      if (c.label) add(c.label, 'channel', k);
    }
  } else unread.push(t('others.unread-channels'));
  if (!scanner?.ok || !scanner.scanner) unread.push(t('others.unread-window'));
  const labels = windowLabels(scanner);
  const svc = windowServices(scanner);
  labels.forEach((l, i) => {
    // A channel with no label is named W<window>C<n> by the core (and here): never a name.
    if (theirs.has(svc[i]) && !/^W[\d?]+C\d+$/i.test(l)) add(l, 'channel', svc[i]);
  });
  if (sched.ok) {
    for (const n of rows(sched, 'schedules')) {
      const k = itemService(n);
      if (k === serviceKey(service)) continue;
      if (!k || theirs.has(k)) add(n.name, 'net', k || anyOther);
    }
  } else unread.push(t('others.unread-schedule'));
  return { names, unread };
}

/**
 * Text folded for the name match (review nit): Unicode NFKC (full-width and look-alike forms to
 * plain), upper case, and every run of anything but A-Z and 0-9 to one space, so punctuation or
 * spacing in either the text or the name never hides a match.
 */
export function foldName(s: string): string {
  return ` ${s.normalize('NFKC').toUpperCase().replace(/[^A-Z0-9]+/g, ' ').trim()} `;
}

/** Every place a name stands as a whole word (letters and digits around it end it) in `text`. */
export function namesIn(text: string, names: OtherNames['names']): { name: string; kind: NameKind; service: string }[] {
  const folded = foldName(text);
  const out: { name: string; kind: NameKind; service: string }[] = [];
  for (const [name, v] of names) {
    if (name.startsWith('(')) continue;
    const n = foldName(name);
    if (n.trim().length < 2) continue;
    if (folded.includes(n)) out.push({ name, ...v });
  }
  return out.sort((a, b) => a.name.localeCompare(b.name));
}

/** The question's lines for the names found: first, so they are read before the y. */
export function otherLines(found: { name: string; kind: NameKind; service: string }[], unread: string[], sendName: string, nameOf: (service: string) => string): string[] {
  const out: string[] = [];
  if (found.length) {
    const kindWord = (k: NameKind) => t(k === 'call' ? 'others.kind-call' : k === 'station' ? 'others.kind-station' : k === 'channel' ? 'others.kind-channel' : 'others.kind-net');
    out.push(t('others.found', { send: sendName.toUpperCase(), names: found.map((f) => t('others.found-name', { name: f.name, service: nameOf(f.service), kind: kindWord(f.kind) })).join(', ') }));
    out.push(t('others.goes-out', { send: sendName }));
  }
  if (unread.length) out.push(t('others.not-checked', { what: unread.join(', ') }));
  return out;
}
