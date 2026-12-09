// What the Message Machine screens draw from a core row, as pure functions. Rows are the core's
// `list` / `pending` rows (docs/gale-term-calls.md, MSG-INBOX "Row fields"), checked against the
// real core: a row has no subject and no text; `get` carries the text.

import type { CoreReply } from '../../core/types';
import { hideFreqs } from '../../core/paths';
import { dash, heardHead, unknown } from './text';
import { fmt, sheet, t } from '../../sheet';
import { decodeBytesNote, NO_CHECK_WHY, noCheckLine } from '../check';

export interface MsgRow {
  record?: number;
  id: string;
  direction?: string;
  dtg?: string;
  prec?: string;
  from?: string;
  to?: string;
  serial?: string;
  type?: string;
  /** In-box workflow or forwarding label. */
  state?: string;
  /** The core's own state; for traffic out: queued, sending, sent, acked, failed, held, cancelled, expired. */
  core_state?: string;
  mine?: boolean;
  read?: boolean;
  processed?: boolean;
  discarded?: boolean;
  delivered?: boolean;
  delivery_state?: string;
  tag?: string;
  corrected?: boolean;
  created_at?: number;
  qsl?: string[];
  attempts?: number;
  /** A modem decode's heard block (docs/api.md, heard): modem, channel label, radio, size, text or bytes. */
  heard?: { waveform?: string; mode?: string; channel?: string; radio?: string; bytes?: number; text?: boolean };
  /** A modem decode (appliance-core 80f5721): `unverified: true`, core_state unverified. */
  unverified?: boolean;
  /** Its service (`service`; `world` for one release): nothing is sent or answered across services. */
  service?: string;
  world?: string;
  /** Traffic out: the far station's QSL receipt came back (Transport; the frame ACK is `acked`, Data link). */
  receipted?: boolean;
  /** Traffic out: who receipted it, when (unix seconds, UTC) and the received receipt's own row; null while none. */
  receipt?: { by?: string; at?: number; receipt_id?: string } | null;
  /** A received receipt: the id of our message it answers; "" for none. */
  receipt_for?: string;
}

/** A modem decode, stored as it came and checked by nothing (80f5721 docs/api.md, Modem decodes). */
export function isUnverified(m: { unverified?: unknown; core_state?: unknown }): boolean {
  return m.unverified === true || String(m.core_state ?? '').toLowerCase() === 'unverified';
}

/** A decode's sender or recipient that no header gave: the core's UNKNOWN (check.ts NO_HEADER). */
export function noHeader(m: { unverified?: unknown; core_state?: unknown }, party: unknown): boolean {
  return isUnverified(m) && String(party ?? '').trim().toUpperCase() === 'UNKNOWN';
}


/**
 * What MSG-VIEW says over a modem decode's bytes. The core stores every byte (80f5721): printable
 * ASCII and line feeds as they are, a backslash as \\, tab \t, carriage return \r, any other
 * byte \xNN. gale-web shows that text as it is, every line, nothing trimmed.
 */
export const unverifiedNote = (): string => t('view-unverified.note', { why: noCheckLine(NO_CHECK_WHY.decode), bytes: decodeBytesNote() });

/** How many bytes a decode's escaped body stands for (each escape is one byte). */
export function decodedBytes(body: string): number {
  let n = 0;
  for (let i = 0; i < body.length; i++) {
    if (body[i] === '\\' && i + 1 < body.length) {
      const c = body[i + 1];
      if (c === 'x' && /^[0-9a-fA-F]{2}$/.test(body.slice(i + 2, i + 4))) i += 3;
      else if (c === 't' || c === 'r' || c === '\\') i += 1;
    }
    n++;
  }
  return n;
}

/** A decode's body as lines: split on line feeds only; nothing dropped, trailing empty lines kept. */
export function decodeLines(body: unknown): string[] {
  return String(body ?? '').split('\n');
}

export interface ErrorRow {
  record?: number;
  id: string;
  dtg?: string;
  from?: string;
  raw?: string;
  errors?: string[] | string;
}

/** The rows of a reply's list, only well-formed ones (an object with an id). */
export function rowsOf<T extends { id: string }>(r: CoreReply, key: string): T[] {
  const v = r[key];
  return Array.isArray(v) ? (v.filter((x) => x && typeof x === 'object' && typeof (x as { id?: unknown }).id === 'string' && (x as { id: string }).id) as T[]) : [];
}

/** The precedence letters the core uses; their words are the sheet's (prec-<letter>). */
const PREC_LETTERS = ['R', 'P', 'O', 'Z'];

/** Plain words first, the procedure's letter second: "Priority (P)". */
export function precText(p: string | undefined): string {
  const k = String(p ?? '').slice(0, 1).toUpperCase();
  return PREC_LETTERS.includes(k) ? t('prec-word', { word: t(`prec-${k}`), letter: k }) : k || unknown();
}

/** The workflow states the core names; their words are the sheet's (in-state-<STATE>). */
const IN_STATES = ['NEW', 'READ', 'QSL', 'PROC', 'DISC'];

export function deliveryStateText(m: Pick<MsgRow, 'delivered' | 'delivery_state'>): string {
  if (m.delivered === true) return t('delivery-delivered');
  switch (m.delivery_state) {
    case 'forward_queued': return t('delivery-forward_queued');
    case 'next_hop_receipted': return t('delivery-next_hop_receipted');
    case 'unconfirmed': return t('delivery-unconfirmed');
    default: return '';
  }
}

export function inStateText(m: MsgRow): string {
  const state = String(m.state ?? m.core_state ?? unknown()).toUpperCase();
  const delivery = deliveryStateText(m);
  const unconfirmed = t('delivery-unconfirmed');
  if (state === 'DELIV') return delivery || unconfirmed;
  if (delivery && delivery !== unconfirmed && state !== 'DISC') return delivery;
  const workflow = IN_STATES.includes(state) ? t('in-state', { word: t(`in-state-${state}`), state }) : state;
  return delivery ? t('in-state.delivery', { workflow, delivery }) : workflow;
}

/**
 * Traffic out, by the core's state: plain words first, the core's word second. The words are the
 * sheet's (out-state-<state>). appliance-core 18d33ed ("Transmit: written, then sent"): written is
 * the burst in the outbox that nothing has keyed yet; it is sent only when gale-key says it keyed
 * it, failed ("not keyed: why") when gale-key refused.
 */
const OUT_STATES = ['queued', 'sending', 'sent', 'delivered', 'acked', 'failed', 'held', 'cancelled', 'expired', 'unacked', 'written'];

/**
 * What a state means to the operator and what to do (appliance-core 4477ef6, "States"), the sheet's
 * out-state-help-<state>. unacked: the operator's own message went out 1 + ack_retries times with no
 * ack; the core does not send it again by itself, R (requeue) does. An unknown state has no help.
 */
const OUT_HELP_STATES = ['queued', 'sending', 'sent', 'delivered', 'acked', 'failed', 'held', 'cancelled', 'expired', 'unacked', 'written'];

/** A station receipt came back for this traffic out. */
export function isReceipted(m: { receipted?: unknown; receipt?: unknown }): boolean {
  return m.receipted === true && !!m.receipt && typeof m.receipt === 'object';
}

/** Who receipted it and when, from the core's `receipt`: "STA-B at 2026-11-25 04:11Z"; '' when it is not receipted. */
export function receiptByText(m: MsgRow): string {
  if (!isReceipted(m)) return '';
  const r = m.receipt!;
  return t('receipt-by', { by: hideFreqs(r.by) || unknown(), when: whenText(r.at) });
}

/** The column and head word: "Receipted by STA-B at ...", or "-" / "none yet". */
export function receiptText(m: MsgRow, none = dash()): string {
  return isReceipted(m) ? t('receipt-from', { by: receiptByText(m) }) : none;
}

export function outStateHelp(m: MsgRow): string {
  if (isReceipted(m)) {
    const link = String(m.core_state ?? m.state ?? '').toLowerCase();
    const by = receiptByText(m);
    return link === 'unacked' ? t('receipt-help-unacked', { by }) : link === 'acked' ? t('receipt-help-acked', { by }) : t('receipt-from', { by });
  }
  const state = String(m.core_state ?? m.state ?? '').toLowerCase();
  return OUT_HELP_STATES.includes(state) ? t(`out-state-help-${state}`) : '';
}

/**
 * Whether this profile draws the "Arrived?" marks (the new profile): both profiles carry the entries
 * (the sheets hold the same tags); classic's switch, arrived.on, is empty and classic keeps its State and
 * Station receipt columns (decode.ts namesDecode is the same kind of switch).
 */
export const arrivedOn = (): boolean => !!sheet().text['arrived.on'];

/** Whether this profile writes MSG-VIEW's head as the message heading (view-heading.on, the same kind of switch). */
export const headingOn = (): boolean => !!sheet().text['view-heading.on'];

/**
 * The three marks of "Arrived?", each from its own core field, kept apart (PLAN.md, Choices made, E4):
 *  - the frame ACK (STANAG 5066 node to node): core_state acked is yes, unacked is no, any other state is "-";
 *  - delivery (the client to client side, Data Delivery Confirmation): delivered, or core_state delivered (5066 ARQ), else delivery_state;
 *  - the station receipt (ACP 131 QSL): the core's `receipt`, who and when.
 */
export function ackMark(m: Pick<MsgRow, 'core_state' | 'state'>): string {
  const s = String(m.core_state ?? m.state ?? '').toLowerCase();
  return s === 'acked' ? t('arrived-yes') : s === 'unacked' ? t('arrived-no') : dash();
}

export function deliveryMark(m: Pick<MsgRow, 'core_state' | 'state' | 'delivered' | 'delivery_state'>): string {
  // core_state delivered is the core's word that 5066 ARQ confirmed delivery (out-state-help-delivered).
  if (String(m.core_state ?? m.state ?? '').toLowerCase() === 'delivered') return t('delivery-delivered');
  return deliveryStateText(m) || dash();
}

export function receiptMark(m: MsgRow): string {
  return receiptByText(m) || dash();
}

/** The states R (requeue) takes: the core refuses any other (docs/api.md, hold, release, cancel, requeue). */
export const REQUEUE_STATES = ['unacked', 'failed', 'cancelled', 'held'] as const;

export function outStateText(m: MsgRow): string {
  const s = String(m.core_state ?? m.state ?? unknown()).toLowerCase();
  return OUT_STATES.includes(s) ? t('out-state', { word: t(`out-state-${s}`), state: s.toUpperCase() }) : s.toUpperCase();
}

/** A state's CSS hook: NEW bright, FAILED red, QSL green, HELD amber (spec section 1). */
export function stateTone(m: MsgRow): 'new' | 'failed' | 'qsl' | 'held' | 'onair' | null {
  const s = String(m.direction === 'out' ? m.core_state ?? '' : m.state ?? '').toUpperCase();
  if (m.direction === 'out' && isReceipted(m)) return 'qsl';
  if (s === 'NEW') return 'new';
  if (s === 'FAILED' || s === 'EXPIRED') return 'failed';
  if (s === 'QSL' || s === 'ACKED') return 'qsl';
  if (s === 'HELD' || s === 'UNACKED') return 'held';
  if (s === 'SENDING') return 'onair';
  return null;
}

/** The months of a DTG, as ACP 167(I) writes them (PDF p.89) and the core sends them. */
const DTG_MONTHS = ['JAN', 'FEB', 'MAR', 'APR', 'MAY', 'JUN', 'JUL', 'AUG', 'SEP', 'OCT', 'NOV', 'DEC'];

/**
 * The DTG as the core gives it, else the time filed in the sheet's DTG format (formats.msg-dtg), else
 * "-". The format is given every part of the DTG, DDHHMMZ MON YY (ACP 167(I), PDF p.89; the core's
 * form): each profile's format draws the parts it names.
 */
export function dtgText(m: { dtg?: string; created_at?: number }): string {
  if (m.dtg) return String(m.dtg);
  if (typeof m.created_at === 'number' && Number.isFinite(m.created_at)) {
    const d = new Date(m.created_at * 1000);
    const p = (n: number) => String(n).padStart(2, '0');
    return fmt('msg-dtg', {
      dd: p(d.getUTCDate()), hh: p(d.getUTCHours()), mm: p(d.getUTCMinutes()),
      mon: DTG_MONTHS[d.getUTCMonth()], yy: p(d.getUTCFullYear() % 100),
    });
  }
  return dash();
}

/** A UTC time from the core's seconds: "2026-11-25 04:11Z", or "-". */
export function whenText(v: unknown): string {
  if (typeof v !== 'number' || !Number.isFinite(v) || v <= 0) return dash();
  const iso = new Date(v * 1000).toISOString();
  return fmt('msg-when', { date: iso.slice(0, 10), time: iso.slice(11, 16) });
}

/** The time of day of a UTC time from the core's seconds: "04:11Z"; '' when there is none. */
export function whenTimeText(v: unknown): string {
  if (typeof v !== 'number' || !Number.isFinite(v) || v <= 0) return '';
  return fmt('msg-time', { time: new Date(v * 1000).toISOString().slice(11, 16) });
}

/** A message's text as lines: the core's \r\r\n line ends undone, trailing blank lines dropped. */
export function messageLines(body: unknown): string[] {
  const lines = String(body ?? '').replace(/\r+\n/g, '\n').replace(/\r/g, '\n').split('\n');
  while (lines.length && lines[lines.length - 1].trim() === '') lines.pop();
  return lines;
}

/**
 * The lines "copy groups" takes (gale-term copy_groups): lines of three or more groups, each
 * four or more letters and digits; when there are none, every line that is not blank.
 */
export function groupLines(body: unknown): { lines: string[]; groups: boolean } {
  const lines = messageLines(body);
  const groups = lines.filter((ln) => {
    const g = ln.trim().split(/\s+/);
    return ln.trim() !== '' && g.length >= 3 && g.every((x) => x.length >= 4 && /^[A-Za-z0-9]+$/.test(x));
  });
  return groups.length ? { lines: groups, groups: true } : { lines: lines.filter((l) => l.trim() !== ''), groups: false };
}

/** The whole row as one string, for the `/` filter. */
export function rowText(m: MsgRow): string {
  return [m.id, m.from, m.to, m.prec, m.state, m.core_state, m.dtg, m.serial, m.type, m.tag, isUnverified(m) ? t('msg.row-modem-decode') : ''].map((x) => String(x ?? '')).join(' ').toUpperCase();
}

export function filterRows<T extends MsgRow>(rows: T[], filter: string): T[] {
  const f = filter.trim().toUpperCase();
  return f ? rows.filter((m) => rowText(m).includes(f)) : rows;
}

/** The props MSG-VIEW draws, by name, in the core's order: an allowlist (gale-term PROP_KEYS). */
const PROP_NAMES = ['precedence', 'compress', 'encrypt', 'key', 'source', 'destination', 'ale', 'data_rate', 'interleave', 'checksum', 'props_note'];

/** Each prop's name as the core gives it and its label, the sheet's (view-prop-<name>). */
export function propKeys(): [string, string][] {
  return PROP_NAMES.map((k) => [k, t(`view-prop-${k}`)]);
}

export function propValue(v: unknown): string {
  if (typeof v === 'boolean') return v ? t('msg.yes') : t('msg.no');
  const s = String(v ?? '');
  return s === '' ? dash() : s;
}

/**
 * How a received message was heard, from `get`'s `reception` block (appliance-core docs/api.md,
 * "reception"), as lines "Label  value" for the details tab. A missing value is "-"; there is no
 * frequency in the block, and any dial-shaped word is hidden anyway. Nothing when the block is absent.
 */
export function receptionLines(r: unknown): string[] {
  if (!r || typeof r !== 'object') return [];
  const b = r as Record<string, unknown>;
  const v = (x: unknown) => (x === null || x === undefined || x === '' ? dash() : hideFreqs(x));
  const row = (label: string, value: string) => `${t(`view-heard-${label}`).padEnd(14)}${value}`;
  const report = String(b.report ?? '');
  const who = report === 'controller' ? t('view-heard-who-controller') : report === 'capture' ? t('view-heard-who-capture')
    : report === 'none' ? (b.why ? t('view-heard-who-none-why', { why: hideFreqs(b.why) }) : t('view-heard-who-none')) : v(report);
  const il = b.interleave === 'S' ? t('view-heard-il-S') : b.interleave === 'L' ? t('view-heard-il-L') : v(b.interleave);
  const quality = typeof b.quality_db === 'number' ? t('view-heard-db', { db: b.quality_db }) : b.quality_note ? hideFreqs(b.quality_note) : dash();
  return [
    heardHead(),
    row('reported-by', who),
    row('service', v(b.service)),
    row('channel', v(b.channel)),
    row('radio', v(b.radio)),
    row('waveform', v(b.waveform)),
    row('mode', v(b.mode)),
    row('data-rate', typeof b.rate_bps === 'number' ? t('view-heard-bps', { rate: b.rate_bps }) : dash()),
    row('interleave', il),
    row('quality', quality),
    row('started', v(b.start_utc)),
    row('ended', v(b.end_utc)),
  ];
}

/** The selection after a move, inside 0..n-1. */
export function moveSel(sel: number, n: number, by: number | 'home' | 'end'): number {
  if (n <= 0) return 0;
  if (by === 'home') return 0;
  if (by === 'end') return n - 1;
  return Math.max(0, Math.min(n - 1, sel + by));
}

/** Rows a PgUp/PgDn moves. */
export const PAGE_ROWS = 10;
/** Rows a list asks the core for at a time (gale-term MSG_LIST_N). */
export const LIST_LIMIT = 50;
/** The most rows one `list` may ask for: the real core refuses limit outside 1 to 1000. */
export const LIST_MAX = 1000;

/**
 * The rows one list read asks for: one page to append, else as many as are held (at least a page,
 * at most LIST_MAX). Written with no identifier before a colon: check-offline reads a minified
 * `name:` as a URL scheme when the minifier names a constant `ws`.
 */
export const pageLimit = (append: boolean, held: number): number => Math.max(LIST_LIMIT, append ? 0 : Math.min(LIST_MAX, held));
