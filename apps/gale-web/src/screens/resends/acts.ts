// RESENDS acts (spec gale-term-mm-bbs-screens.md v1.2, RESENDS; gale-term resends_send and
// resends_drop as built; docs/api.md parts_queue). Every one asks one question through ask(),
// answered only by a keyboard y (src/confirm/protected.ts):
//  - s (askResend): one row. parts_queue_send is TRAFFIC (calls.ts), so its ask carries
//    gate: 'traffic': the pinned gale-tx WAV route or loopback, never in training, the route
//    asked again after the y.
//  - A (askResendAll): every eligible row. Protected, traffic, and exact (W1 B1's rule): the
//    core's send-all takes no ids and sends whatever waits when it runs, so the question reads
//    the queue inside its own flight, names exactly which rows it sends,
//    and the act sends each of those by its request id. A request that comes in after the
//    question is not sent by it (a pooled send still answers every station that asked for
//    that same part: that is one transmission).
//  - d (askDrop): one row's parts are dropped and never resent. Asked; not traffic.
// EMCON: a send NOW is refused here before any question (the core refuses it too); a send at
// the next net slot is held for the slot.
// Training: the traffic gate
// refuses the sends.
// Services (greybeard-ale roadmap #18, stage 1; the core's docs/api.md, "Services"): the parts
// calls take `service`, and a pooled send to ALL is refused without one. A resend goes in the
// service of the station that asked, as the screen settles it (ServiceOf: its address book
// entry's, else the operator's pick). The question names it and parts_queue_send carries it; a
// station with none known is refused before any question, and none is ever assumed.

import type { Api } from '../../core/api';
import type { ConfirmSpec } from '../../confirm/controller';
import { sendNote, unknownSend } from '../../confirm/controller';
import { keyingLine } from '../../confirm/gate';
import type { CoreReply } from '../../core/types';
import { t } from '../../sheet';

export type Ask = (spec: ConfirmSpec) => void;

/** One row of parts_queue: one request a station sent. */
export interface ResendRow {
  request: string;
  message?: string;
  kind?: string;
  tag?: string;
  title?: string;
  station?: string;
  parts?: string;
  asked?: string;
  age_s?: number;
  state?: string;
}

/**
 * The service a resend to `station` goes in, as the screen settled it: the service and how it
 * shows (its name, and where it came from), or why none is known.
 */
export type ServiceOf = (station: string) => { service: string; text: string } | { why: string };

/** One pooled send waiting in the queue (parts_queue items). */
export interface ResendItem {
  kind?: string;
  tag?: string;
  part?: number;
  to?: string;
  asked_by?: string[];
}

export interface When {
  when: 'NOW' | 'NET';
  /** A net schedule's name; empty: the next to sit. */
  net: string;
}

/** Rows A sends: they have a part waiting in the queue (the core's send-all sends those). */
export const ELIGIBLE = ['WAIT', 'HELD-EMCON'] as const;
/** Rows with something left to drop: a part waiting or flagged. */
export const DROPPABLE = ['WAIT', 'HELD-EMCON', 'FLAGGED'] as const;
/** The most rows one read of the queue holds (the core's limit; A names them all). */
export const QUEUE_READ = 1000;

export const emconNow = (): string => t('resends-acts.emcon-now');

const err = (r: CoreReply) => String(r.error ?? t('bbs.no-reply'));

/** A row in words: "tape PRAC1 parts 2 3 for AAM492". */
export function rowText(r: ResendRow): string {
  const parts = String(r.parts ?? '').trim();
  return t('resends-acts.row', { what: r.title || `${r.kind ?? ''} ${r.tag ?? ''}`.trim() || r.request, word: t(parts.includes(' ') ? 'resends-acts.parts' : 'resends-acts.part'), parts: parts || '?', station: r.station ?? '?' });
}

export function whenText(w: When): string {
  return w.when === 'NOW' ? t('resends-acts.when-now') : t('resends-acts.when-net', { net: w.net || t('resends.next-to-sit') });
}

/** What a send did, in one line (gale-term resend_result). */
export function sendResult(r: CoreReply, what: string): string {
  const parts = [t('resends-acts.result', { what, sends: String(r.sends ?? 0), stations: String(r.stations ?? 0) })];
  if (r.held === true) parts.push(t('resends-acts.result-held', { net: r.net ? t('resends-acts.result-net', { net: String(r.net) }) : '' }));
  if (Array.isArray(r.failed) && r.failed.length) parts.push(t('resends-acts.result-failed', { list: r.failed.map(String).join('; ') }));
  return parts.join('; ');
}

/** Pooled sends (queue items) that answer any of these rows: what A sends, counted once each. */
export function sendsFor(rows: readonly ResendRow[], items: readonly ResendItem[]): ResendItem[] {
  return items.filter((it) => rows.some((r) =>
    String(r.tag) === String(it.tag) && String(r.kind ?? '').toLowerCase() === String(it.kind ?? '').toLowerCase() &&
    String(r.parts ?? '').split(/\s+/).includes(String(it.part)) && (it.asked_by ?? []).includes(String(r.station))));
}

/** The rows of a parts_queue reply that name a request. */
function rowsOf(q: CoreReply): ResendRow[] {
  return Array.isArray(q.rows) ? (q.rows as ResendRow[]).filter((x) => x && typeof x.request === 'string' && x.request) : [];
}

/** Rows s may send: a part waiting or flagged. */
export const SENDABLE = ['WAIT', 'HELD-EMCON', 'FLAGGED'] as const;

/**
 * Where a request's parts stand in one fresh read of the queue (W2 review N6): `waiting` are in a
 * pooled send (items asked_by the station, same kind and tag), `flagged` were asked for again
 * after two resends (the queue's flagged list names the request), and `done` is the rest (sent,
 * held for a net slot, or dropped). `known` is false when the core gives no flagged list: then
 * the parts not waiting can't be told apart.
 */
export function partsOf(row: ResendRow, q: CoreReply): { waiting: number[]; flagged: number[]; done: number[]; known: boolean } {
  const all = String(row.parts ?? '').split(/\s+/).filter(Boolean).map(Number).filter(Number.isInteger);
  const items = Array.isArray(q.items) ? (q.items as ResendItem[]) : [];
  const same = (it: { kind?: string; tag?: string }) => String(it.tag) === String(row.tag) && String(it.kind ?? '').toLowerCase() === String(row.kind ?? '').toLowerCase();
  const waiting = all.filter((n) => items.some((it) => same(it) && Number(it.part) === n && (it.asked_by ?? []).includes(String(row.station))));
  const known = Array.isArray(q.flagged);
  const flaggedList = known ? (q.flagged as { request?: string | number; part?: unknown }[]) : [];
  const flagged = all.filter((n) => !waiting.includes(n) && flaggedList.some((f) => String(f?.request ?? '') === row.request && Number(f?.part) === n));
  const done = all.filter((n) => !waiting.includes(n) && !flagged.includes(n));
  return { waiting, flagged, done, known };
}

const partWord = (ns: number[]) => t('resends-acts.part-word', { word: t(ns.length === 1 ? 'resends-acts.part' : 'resends-acts.parts'), list: ns.join(' ') });

/**
 * s: send one row's parts (its flagged ones too: the operator chose to). Traffic. The question
 * reads the queue inside its own check (W2 review N3), so what it says (the row's state, its
 * parts, EMCON) is the queue as it is when the question opens, not as the
 * screen last read it.
 */
export function askResend(ask: Ask, api: Api, row: ResendRow, w: When, after: () => void, serviceOf: ServiceOf): void {
  let cur: ResendRow = row;
  let service = '';
  let serviceText = '';
  ask({
    title: t('resends-acts.send-title', { row: rowText(row) }),
    gate: 'traffic',
    // Read after the check: the service of the station that asked, as the queue names it now.
    service: { items: () => [service], what: t('resends-acts.what-request', { request: row.request }) },
    // At the net slot the parts are held, not keyed now: asked as before, y then the write.
    holds: w.when === 'NET',
    check: async () => {
      const r = await api.parts_queue(QUEUE_READ);
      if (!r.ok) return { ok: false, text: t('resends-acts.not-sent', { why: err(r) }) };
      const now = rowsOf(r).find((x) => x.request === row.request);
      if (!now) return { ok: false, text: t('resends-acts.gone', { request: row.request }) };
      if (!(SENDABLE as readonly string[]).includes(String(now.state))) return { ok: false, text: t('resends-acts.nothing-left', { request: row.request, state: String(now.state ?? '?') }) };
      if (w.when === 'NOW' && r.emcon === true) return { ok: false, text: t('resends-acts.not-sent', { why: emconNow() }) };
      // The service, before any question: a send carries its own, and none is ever assumed.
      const sv = serviceOf(String(now.station ?? ''));
      if ('why' in sv) return { ok: false, text: t('resends-acts.not-sent', { why: sv.why }) };
      service = sv.service;
      serviceText = sv.text;
      cur = now;
      return { ok: true };
    },
    lines: (modem) => [
      keyingLine(modem ?? ''),
      t('resends-acts.send-resend', { row: rowText(cur), request: cur.request }),
      t('resends-acts.send-pooled'),
      t('resends-acts.send-service', { service: serviceText }),
      ...(cur.state === 'FLAGGED' ? [t('resends-acts.send-flagged')] : []),
      whenText(w),
      t('resends-acts.send-route', { modem: String(modem) }),
    ],
    question: t('resends-acts.send-question'),
    refused: t('resends-acts.send-refused'),
    // A burst send (gale-key): it writes the parts; the question keys them (confirm/controller.ts).
    write: async () => {
      const r = await api.parts_queue_send({ request: row.request, when: w.when, net: w.net || undefined, service });
      after();
      return r.ok ? { text: sendResult(r, t('resends-acts.what-request', { request: row.request })), ids: resendIds(r, w) } : { ...sendNote(r, ''), ids: [] };
    },
  });
}

/** The states parts_queue_drop drops (api_server.cpp parts_queue_drop): the rest are not touched. */
export const DROPPED_STATES = ['waiting', 'flagged', 'unchecked', 'not_ours'] as const;
/** A part's state in words (resends-acts.state.<state>); a state the sheet has no words for shows as the core gave it. */
const STATE_WORDS = ['waiting', 'flagged', 'unchecked', 'not_ours', 'held', 'sent', 'dropped'];
const stateWord = (s: string): string => (STATE_WORDS.includes(s) ? t(`resends-acts.state.${s}`) : s);

/** One request's parts with each one's own state, from parts_list (coordinator ruling on W3, point 3). */
export function requestParts(list: CoreReply, request: string): { part: number; state: string }[] | null {
  const reqs = Array.isArray(list.requests) ? (list.requests as { id?: unknown; missing?: unknown; states?: unknown }[]) : [];
  const r = reqs.find((x) => String(x?.id ?? '') === request);
  if (!r || !Array.isArray(r.missing)) return null;
  const states = Array.isArray(r.states) ? r.states : [];
  return (r.missing as unknown[]).map((n, i) => ({ part: Number(n), state: String(states[i] ?? '?') }));
}

/**
 * d: drop one row: its parts still waiting or flagged are not resent. Asked; sends nothing. The
 * question reads parts_list in its own check, each part's own state, and names exactly the parts
 * the core drops (W2 review N6; coordinator ruling on W3, point 3): sent, held and dropped parts
 * are named as not touched.
 */
export function askDrop(ask: Ask, api: Api, row: ResendRow, after: () => void): void {
  let drop: { part: number; state: string }[] = [];
  let keep: { part: number; state: string }[] = [];
  const words = (ps: { part: number; state: string }[]) => ps.map((p) => t('resends-acts.part-state', { part: p.part, state: stateWord(p.state) })).join(', ');
  ask({
    title: t('resends-acts.drop-title', { row: rowText(row) }),
    check: async () => {
      const r = await api.parts_list({ all: true });
      if (!r.ok) return { ok: false, text: t('resends-acts.drop-unread', { why: err(r) }) };
      const parts = requestParts(r, row.request);
      if (!parts) return { ok: false, text: t('resends-acts.drop-gone', { request: row.request }) };
      drop = parts.filter((p) => (DROPPED_STATES as readonly string[]).includes(p.state));
      keep = parts.filter((p) => !(DROPPED_STATES as readonly string[]).includes(p.state));
      if (!drop.length) return { ok: false, text: t('resends-acts.drop-nothing', { request: row.request, parts: words(keep) }) };
      return { ok: true };
    },
    lines: () => [
      t('resends-acts.drop-line', { parts: partWord(drop.map((p) => p.part)), what: row.title || `${row.kind ?? ''} ${row.tag ?? ''}`.trim(), station: row.station ?? '?', request: row.request, words: words(drop), verb: t(drop.length === 1 ? 'resends-acts.it-is' : 'resends-acts.they-are') }),
      ...(keep.length ? [t('resends-acts.drop-kept', { words: words(keep) })] : []),
      t('resends-acts.drop-nothing-sent'),
    ],
    question: t('resends-acts.drop-question'),
    refused: t('resends-acts.drop-refused'),
    act: async () => {
      const r = await api.parts_queue_drop(row.request);
      after();
      return r.ok
        ? { text: t('resends-acts.dropped', { n: String(r.dropped ?? ''), station: String(r.station ?? row.station ?? ''), request: row.request }) }
        : { text: t('resends-acts.not-dropped', { why: err(r) }), error: true };
    },
  });
}

/**
 * A leaves a request with a flagged part for the operator, but a named row's pooled send still
 * answers that request's waiting part for the same tape part (W2 review N6). So it names, per
 * request left, the parts that wait for the operator and the parts that go anyway.
 */
function leftWords(l: ResendRow, named: readonly ResendRow[], q: CoreReply): string {
  const p = partsOf(l, q);
  const goes = p.waiting.filter((n) => named.some((r) => {
    const rp = partsOf(r, q);
    return String(r.tag) === String(l.tag) && String(r.kind ?? '').toLowerCase() === String(l.kind ?? '').toLowerCase() && rp.waiting.includes(n);
  }));
  const stays = p.waiting.filter((n) => !goes.includes(n));
  const verb = (ns: number[], one: string, many: string) => t('resends-acts.verb', { parts: partWord(ns), verb: t(ns.length === 1 ? one : many) });
  const bits = [t('resends-acts.left-head', { request: l.request, what: p.flagged.length ? verb(p.flagged, 'resends-acts.waits-for-you', 'resends-acts.wait-for-you') : t('resends-acts.flagged-waits') })];
  if (goes.length) bits.push(t('resends-acts.left-goes', { what: verb(goes, 'resends-acts.goes', 'resends-acts.go'), requests: named.filter((r) => partsOf(r, q).waiting.some((n) => goes.includes(n))).map((r) => r.request).join(', ') }));
  if (stays.length) bits.push(t('resends-acts.left-stays', { what: verb(stays, 'resends-acts.stays', 'resends-acts.stay') }));
  return bits.join(', ');
}

/**
 * A: send every eligible row, protected. The question reads the queue first and names the rows,
 * the sends; the act sends each named row by its request id, reading the
 * queue again before each so a row an earlier pooled send already answered is not sent twice.
 */
export function askResendAll(ask: Ask, api: Api, w: When, after: () => void, serviceOf: ServiceOf): void {
  /** Each named request's service, as settled in the check. */
  const services = new Map<string, { service: string; text: string }>();
  let rows: ResendRow[] = [];
  let left: ResendRow[] = [];
  let q: CoreReply | null = null;
  let sends = 0;
  ask({
    title: t('resends-acts.all-title'),
    gate: 'traffic',
    // Read after the check: the service of every row it would send. One send is one service, so
    // rows of two services refuse them all.
    service: { items: () => rows.map((x) => services.get(x.request)?.service), what: t('resends-acts.all-what') },
    holds: w.when === 'NET',
    check: async () => {
      const r = await api.parts_queue(QUEUE_READ);
      if (!r.ok) return { ok: false, text: t('resends-acts.not-sent', { why: err(r) }) };
      if (w.when === 'NOW' && r.emcon === true) return { ok: false, text: t('resends-acts.not-sent', { why: emconNow() }) };
      const all = Array.isArray(r.rows) ? (r.rows as ResendRow[]).filter((x) => x && typeof x.request === 'string' && x.request) : [];
      const flagged = new Set(Array.isArray(r.flagged) ? (r.flagged as { request?: string | number }[]).map((f) => String(f?.request ?? '')) : []);
      const open = all.filter((x) => (ELIGIBLE as readonly string[]).includes(String(x.state)));
      // A request with a part asked for again after two resends is the operator's call (spec):
      // A leaves it, since sending it by id would send that part too. s sends it.
      rows = open.filter((x) => !flagged.has(x.request));
      left = all.filter((x) => flagged.has(x.request) && (x.state === 'FLAGGED' || (ELIGIBLE as readonly string[]).includes(String(x.state))));
      if (rows.length === 0) return { ok: false, text: left.length ? t('resends-acts.all-flagged', { list: left.map((x) => x.request).join(', ') }) : t('resends-acts.all-none'), error: !!left.length };
      // The service of each, before any question: a send carries its own, and none is ever assumed.
      services.clear();
      for (const x of rows) {
        const sv = serviceOf(String(x.station ?? ''));
        if ('why' in sv) return { ok: false, text: t('resends-acts.all-no-service', { request: x.request, why: sv.why }) };
        services.set(x.request, sv);
      }
      q = r;
      sends = sendsFor(rows, Array.isArray(r.items) ? (r.items as ResendItem[]) : []).length;
      return { ok: true };
    },
    lines: (modem) => {
      const named = t('resends-acts.all-named', { n: rows.length, list: rows.slice(0, 6).map((x) => t('resends-acts.all-row', { request: x.request, row: rowText(x) })).join(', '), more: rows.length > 6 ? t('resends-acts.all-more', { more: rows.length - 6 }) : '' });
      // W2 review N2: the headline says how many go now and how many wait.
      const head = w.when === 'NET'
        ? t('resends-acts.all-head-net', { sends, named })
        : t('resends-acts.all-head-all', { sends, named });
      return [
        keyingLine(modem ?? ''),
        head,
        t('resends-acts.send-service', { service: [...new Set(rows.map((x) => services.get(x.request)?.text ?? t('resends.unknown')))].join('; ') }),
        t('resends-acts.all-pooled'),
        ...(left.length ? [t('resends-acts.all-left', { list: left.map((x) => leftWords(x, rows, q!)).join('; ') })] : []),
        t('resends-acts.all-when-route', { when: whenText(w), modem: String(modem) }),
      ];
    },
    question: t('resends-acts.all-question'),
    refused: t('resends-acts.send-refused'),
    write: async () => {
      const ids: string[] = [];
      let sent = 0;
      let answered = 0;
      const failed: string[] = [];
      for (const row of rows) {
        // Read the queue again: a pooled send may already have answered this row, and a row
        // that has gained a flagged part is left for the operator (s).
        const now = await api.parts_queue(QUEUE_READ);
        if (!now.ok) {
          failed.push(t('resends-acts.failed-item', { request: row.request, why: err(now) }));
          if (now.delivery) break; // the core is gone: stop, don't send blind
          continue;
        }
        const cur = (Array.isArray(now.rows) ? (now.rows as ResendRow[]) : []).find((x) => x.request === row.request);
        const flaggedNow = Array.isArray(now.flagged) && (now.flagged as { request?: string | number }[]).some((f) => String(f?.request ?? '') === row.request);
        if (!cur || !(ELIGIBLE as readonly string[]).includes(String(cur.state)) || flaggedNow) {
          answered++;
          continue;
        }
        const sv = services.get(row.request);
        if (!sv) {
          failed.push(t('resends-acts.failed-no-service', { request: row.request }));
          continue;
        }
        const r = await api.parts_queue_send({ request: row.request, when: w.when, net: w.net || undefined, service: sv.service });
        if (!r.ok) {
          if (r.delivery === 'unknown') {
            after();
            return { text: t('resends-acts.all-lost', { unknown: unknownSend(), request: row.request, sent }), error: true, ids };
          }
          failed.push(t('resends-acts.failed-item', { request: row.request, why: err(r) }));
          continue;
        }
        sent += Number(r.sends ?? 0);
        ids.push(...resendIds(r, w));
      }
      after();
      const parts = [t('resends-acts.all-done', { sent, held: w.when === 'NET' ? t('resends-acts.all-done-held') : '' })];
      if (answered) parts.push(t('resends-acts.all-answered', { n: answered }));
      if (failed.length) parts.push(t('resends-acts.all-failed', { list: failed.join(', ') }));
      return { text: parts.join('; '), error: failed.length > 0, ids };
    },
  });
}

/**
 * The out messages a resend wrote, for gale-key to prepare (the reply's `sent[].id`). A NET send is
 * held for its net slot, so nothing is keyed now and none is named.
 */
export function resendIds(r: CoreReply, w: When): string[] {
  if (!r.ok || w.when === 'NET' || !Array.isArray(r.sent)) return [];
  return (r.sent as { id?: unknown }[]).map((x) => String(x?.id ?? '')).filter(Boolean);
}
