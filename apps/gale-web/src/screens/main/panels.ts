// The start screen's panels, as gale-term's main view draws them (tools/gale_term.py
// draw_incoming 1641-1690, draw_messages 1692-1700, draw_signal 1801-1822), from what the core
// serves: scanner_status and station_health (the frame's reads), word_feed, heard_stations,
// the in box (list) and the core log. Pure functions, so the tests read them without a screen.
//
// Channels go by the core's name only (a designator, a plan label, W<w>C<c> or unlisted); the
// core never sends a frequency, and core/secrets.ts drops any key one could hide in.

import { windowLabels } from '../../core/scanner';
import type { CoreReply } from '../../core/types';
import type { RadioState } from '../../frame/radio-state';
import { agoText, clockText, compactSignalQualityText, heardText, signalQualityText, sinadText } from '../radio/common';
import { hideFreqs } from '../../core/paths';
import { decodeSource } from '../check';
import { heardOf, type Heard } from '../decode';
import { t } from '../../sheet';

const unk = (): string => t('compose-unknown');

type O = Record<string, unknown>;
const obj = (v: unknown): O | null => (v && typeof v === 'object' ? (v as O) : null);
const arr = (v: unknown): unknown[] => (Array.isArray(v) ? v : []);

export interface PanelRow {
  text: string;
  tone?: 'incoming' | 'accent' | 'error' | 'dim' | 'idle';
  testid?: string;
  title?: string;
}

/** Favourite names by address, from heard_stations (`favourite`, `name`). */
export function favouriteNames(heard: CoreReply | null): Record<string, string> {
  const out: Record<string, string> = {};
  for (const s of arr(heard?.stations)) {
    const o = obj(s);
    if (o && o.favourite === true && o.name) out[String(o.address)] = String(o.name);
  }
  return out;
}

export interface ContactRow {
  address: string;
  favourite: boolean;
  name: string;
  /** Unix seconds; null for a favourite not heard yet. */
  last: number | null;
  /** Best SINAD in dB, or null. */
  sinad: number | null;
  score: unknown;
}

/**
 * Contacts (gale_term.py contacts 1456-1481, draw_contacts 1754-1780; docs/gale-term.md
 * "Contacts"): the stations heard, the most recent first, with last heard and best SINAD, from
 * heard_stations (the LQA database, else the word log). Favourites are starred; a favourite not
 * heard yet is listed last.
 */
export function contactRows(heard: CoreReply | null, max = 10): ContactRow[] {
  const rows: ContactRow[] = [];
  for (const s of arr(heard?.stations)) {
    const o = obj(s);
    if (!o || typeof o.address !== 'string' || !o.address) continue;
    const last = typeof o.last_heard === 'number' && Number.isFinite(o.last_heard) && o.last_heard > 0 ? o.last_heard : null;
    rows.push({
      address: o.address, favourite: o.favourite === true, name: typeof o.name === 'string' ? o.name : '', last,
      score: o.best_signal_sinad_score,
      sinad: typeof o.best_sinad === 'number' && Number.isFinite(o.best_sinad) ? o.best_sinad : null,
    });
  }
  // A stable sort: heard by last heard, newest first; the favourites not heard yet after them.
  const order = rows.map((r, i) => [r, i] as const).sort(([a, i], [b, j]) => {
    if ((a.last === null) !== (b.last === null)) return a.last === null ? 1 : -1;
    return (b.last ?? 0) - (a.last ?? 0) || i - j;
  });
  return order.map(([r]) => r).slice(0, max);
}

/** One Contacts row's text after the star and the station: last heard and best SINAD. */
export function contactText(c: ContactRow, now: number): string {
  return t('main-contact-text', { last: c.last === null ? t('compose-dash') : heardText(c.last, now).text, signal: compactSignalQualityText(c.sinad, c.score) });
}

/** One Contacts row's hover text: the SINAD title, then the age when the row shows a time (Task 1.12). */
export function contactTitle(c: ContactRow, now: number): string {
  const sinad = t('main-sinad-title', { quality: signalQualityText(c.sinad, c.score) });
  const ago = c.last === null ? undefined : heardText(c.last, now).hover;
  return ago ? [sinad, ago].join('; ') : sinad;
}

/** The newest call to us, with its SINAD: word_feed's `incoming` joined to its transmission. */
export function incomingCall(feed: CoreReply | null): { caller: string; called: string[]; channel: string; end: number; start: number | null; sinad: number | null; score: unknown } | null {
  const inc = obj(feed?.incoming);
  if (!inc) return null;
  const end = Number(inc.end ?? 0);
  const tx = arr(feed?.transmissions).map(obj).find((t) => t && Number(t.end) === end && t.caller === inc.caller && t.channel === inc.channel);
  return {
    caller: String(inc.caller || unk()), called: arr(inc.called).map(String), channel: String(inc.channel || unk()), end,
    start: tx ? Number(tx.start) : null, sinad: tx && typeof tx.sinad === 'number' ? tx.sinad : null, score: tx?.signal_sinad_score,
  };
}

/** The scanner's window in words (gale_term.py window_line): the window, its channels by name, held or recording. */
export function windowLine(scanner: CoreReply | null, feed: CoreReply | null, now: number): string {
  const sc = obj(scanner?.scanner);
  if (sc && sc.state === 'wwv') return t('main-window-wwv');
  if (sc && typeof sc.window === 'number' && sc.window > 0) {
    // Labels only (v1.9: each service's channel labels, never a frequency; core/scanner.ts).
    const names = windowLabels(scanner).join(', ');
    const st = String(sc.state ?? '');
    return t('main-window', { window: sc.window, windows: String(sc.windows ?? unk()), state: st === 'held' || st === 'recording' ? t('main-window.state', { state: st }) : '', names: names ? t('main-window.names', { names }) : '' });
  }
  const w = obj(feed?.last_word);
  if (w) return t('main-window-last', { window: String(w.window ?? unk()), channel: String(w.channel || unk()), ago: agoText(now - Number(w.unix ?? now)) });
  return t('main-window-unknown');
}

export interface OwnAddresses {
  /** The service whose identity file it is; null for the station's own (`own-address`). */
  service: string | null;
  /** The file was found. */
  file: boolean;
  addresses: string[];
}

/** word_feed's own_addresses[]: our own addresses, the station's then each service's (the calls a call to which is INCOMING). null: the core serves none. */
export function ownAddresses(feed: CoreReply | null): OwnAddresses[] | null {
  if (!feed?.ok || !Array.isArray(feed.own_addresses)) return null;
  return feed.own_addresses.map(obj).filter((o): o is Record<string, unknown> => o !== null).map((o) => ({
    service: typeof o.service === 'string' && o.service !== '' ? o.service : null,
    file: o.file === true,
    addresses: arr(o.addresses).map(String).filter(Boolean),
  }));
}

/** The addresses as one line: "station AAM491; <service> AAM491, AAM492"; a source whose file is not there says so. */
export function ownAddressesText(list: OwnAddresses[]): string {
  const parts = list.map((x) => t('main-own-entry', { service: x.service ?? t('main-own-station'), addresses: x.addresses.length ? x.addresses.join(', ') : t(x.file ? 'main-own-none-listed' : 'main-own-no-file') }));
  return parts.length ? parts.join(t('main-own-sep')) : t('main-own-none');
}

/**
 * The Incoming panel (gale_term.py draw_incoming): its title and rows. Titled Incoming when a call
 * to us is in, Scanning while the scanner is up, else Incoming.
 */
export function incomingPanel(rs: RadioState, scanner: CoreReply | null, feed: CoreReply | null, heard: CoreReply | null, now: number): { title: string; rows: PanelRow[] } {
  const rows: PanelRow[] = [];
  const inc = rs.word === 'Incoming' ? incomingCall(feed) : null;
  const title = inc || rs.word === 'Incoming' ? t('main-incoming-title') : rs.word === 'Scanning' || rs.word === 'Hold' ? t('main-incoming-title.scanning') : t('main-incoming-title');
  if (rs.noData) {
    rows.push({ text: t('inc-nodata', { why: rs.noData }), tone: 'error', testid: 'inc-nodata' });
    rows.push({ text: t('inc-nodata.note'), tone: 'dim' });
  }
  if (rs.word === 'Incoming') {
    const scInc = obj(scanner?.incoming);
    const caller = inc?.caller ?? String(scInc?.caller || unk());
    const to = inc?.called.join(',') || t('inc-call.this-station');
    rows.push({ text: t('inc-call', { caller, to }), tone: 'incoming', testid: 'inc-call' });
    const name = favouriteNames(heard)[caller];
    const at = inc?.start ?? inc?.end ?? Number(scInc?.end ?? 0);
    const channel = inc?.channel ?? String(scInc?.channel || unk());
    rows.push({
      text: t('inc-detail', { time: clockText(at), channel, signal: compactSignalQualityText(inc?.sinad, inc?.score), ago: agoText(now - (inc?.end ?? Number(scInc?.end ?? now))), name: name ? t('inc-detail.name', { name }) : '' }),
      title: t('main-sinad-title', { quality: signalQualityText(inc?.sinad, inc?.score) }),
      testid: 'inc-detail',
    });
    rows.push({ text: t('inc-call.answer'), tone: 'dim' });
  } else if (rs.word === 'Scanning' || rs.word === 'Hold') {
    rows.push({ text: rs.word === 'Hold' ? t('inc-scanning.hold', { why: rs.why }) : t('inc-scanning'), tone: 'accent', testid: 'inc-scanning' });
    rows.push({ text: windowLine(scanner, feed, now), testid: 'inc-window' });
  } else if (rs.word === 'No radio') {
    rows.push({ text: t('inc-noradio', { why: rs.why }), tone: 'error', testid: 'inc-noradio' });
    rows.push({ text: t('inc-noradio.note'), tone: 'dim' });
  } else if (rs.word === 'Idle') {
    rows.push({ text: t('inc-idle'), tone: 'idle', testid: 'inc-idle' });
    rows.push({ text: rs.why, tone: 'dim' });
  } else if (rs.word === null) {
    rows.push({ text: t('main-incoming-reading'), tone: 'dim' });
  }
  if (rs.word !== 'Incoming' && feed?.ok) {
    // The addresses a call to which is INCOMING: the core's own_addresses[], else whether the file is there.
    const own = ownAddresses(feed);
    rows.push({ text: own ? t('inc-own', { addresses: ownAddressesText(own) }) : feed.own_address_file === true ? t('inc-own.set') : t('inc-own.none'), tone: 'dim', testid: 'inc-own' });
  }
  return { title, rows };
}

export interface ReceivedRow {
  t: number;
  from: string;
  what: string;
  source: string; // AMD, MSG, or the in box's word for a modem decode (decodeSource())
  id: string;
  /** A modem decode's heard block (the core's list row), null for any other row or a core that sends none. */
  heard: Heard | null;
  /** The row's service as the core names it, '' for none. */
  service: string;
}

/** The core's DDDHHMM received DTG as Unix seconds in the current UTC year, else 0. */
function dtgTime(v: unknown, year: number): number {
  const m = /^(\d{3})(\d{2})(\d{2})$/.exec(String(v ?? ''));
  if (!m) return 0;
  return Date.UTC(year, 0, Number(m[1]), Number(m[2]), Number(m[3])) / 1000;
}

/**
 * Received (gale_term.py:1432-1446): the short messages (AMD) from the word log, merged with the
 * core's in box, newest first. AMD lines are marked AMD; modem decodes MODEM (check.ts decodeSource()).
 */
export function receivedRows(feed: CoreReply | null, inbox: CoreReply | null, now: number, max = 8): ReceivedRow[] {
  const out: ReceivedRow[] = [];
  for (const t of arr(feed?.transmissions)) {
    const o = obj(t);
    if (!o) continue;
    for (const [n, a] of arr(o.amd).entries()) {
      out.push({ t: Number(o.start ?? 0), from: String(o.caller || unk()), what: String(a), source: 'AMD', id: `amd-${String(o.start)}-${n}`, heard: null, service: '' });
    }
  }
  const year = new Date(now * 1000).getUTCFullYear();
  for (const m of arr(inbox?.messages)) {
    const o = obj(m);
    if (!o) continue;
    const at = typeof o.created_at === 'number' ? o.created_at : dtgTime(o.dtg, year);
    const unverified = o.unverified === true || o.core_state === 'unverified';
    const id = String(o.id ?? '');
    out.push({
      t: at, from: String(o.from || unk()), what: unverified ? t('main-received-nocheck', { id }) : `${String(o.prec || '')} ${String(o.type || t('main-received-message'))} ${id}`.trim(),
      source: unverified ? decodeSource() : 'MSG', id,
      heard: unverified ? heardOf(o) : null, service: String(o.service ?? o.world ?? ''),
    });
  }
  return out.sort((a, b) => b.t - a.t).slice(0, max);
}

/** One core log line (gale_term.py core_log_line): time, message id, text, with no frequency (hideFreqs). */
export function logLineText(e: unknown): string {
  const o = obj(e);
  if (!o) return '';
  const tm = clockText(o.ts).slice(0, 5);
  const id = String(o.id ?? '');
  return t('main-log-line', { time: tm === '-' ? t('main-log-notime') : tm, id: id ? `${id} ` : '', text: hideFreqs(o.text).split(/\s+/).join(' ') });
}

export interface SignalPart {
  text: string;
  tone?: 'dim' | 'error' | 'accent';
  title?: string;
  testid: string;
}

/** The signal strip (gale_term.py draw_signal, sync_text): CH, SINAD, SYNC. */
export function signalParts(scanner: CoreReply | null, feed: CoreReply | null, health: CoreReply | null): SignalPart[] {
  const sc = obj(scanner?.scanner);
  const lw = obj(feed?.last_word);
  let ch: SignalPart;
  if (sc && sc.state === 'wwv') ch = { text: t('sig-ch.wwv'), testid: 'sig-ch' };
  else if (sc && windowLabels(scanner).length) {
    const names = windowLabels(scanner);
    ch = { text: t('sig-ch.window', { name: names[0], more: names.length > 1 ? t('sig-ch.more', { n: names.length - 1 }) : '', window: String(sc.window ?? unk()), windows: String(sc.windows ?? unk()) }), testid: 'sig-ch' };
  } else if (lw) ch = { text: t('sig-ch.last', { channel: String(lw.channel || unk()) }), testid: 'sig-ch' };
  else ch = { text: t('sig-ch'), tone: 'dim', testid: 'sig-ch' };
  const valid = lw?.signal_sinad_valid === true;
  const sinad: SignalPart = {
    text: t('sig-sinad', { quality: compactSignalQualityText(lw?.sinad, lw?.signal_sinad_score, valid) }),
    title: t('main-sinad-title', { quality: signalQualityText(lw?.sinad, lw?.signal_sinad_score, valid) }),
    tone: sinadText(lw?.sinad) === '-' ? 'dim' : undefined,
    testid: 'sig-sinad',
  };
  const clock = obj(health?.clock);
  const wwv = obj(clock?.wwv);
  const gps = obj(clock?.gps);
  let sync: SignalPart;
  if ((sc && sc.state === 'wwv') || wwv?.sync_running === true) {
    sync = { text: t('sig-sync.syncing', { min: wwv?.sync_min !== undefined ? t('sig-sync.min', { n: Math.round(Number(wwv.sync_min)) }) : '' }), tone: 'accent', testid: 'sig-sync' };
  } else if (clock?.set_by === 'wwv' && wwv) {
    sync = { text: t('sig-sync.wwv', { ago: agoText(wwv.age_s), stale: wwv.stale === true ? t('sig-sync.stale') : '' }), tone: wwv.stale === true ? 'error' : undefined, testid: 'sig-sync' };
  } else if (clock?.set_by === 'gps') sync = { text: t('sig-sync.gps', { source: String(gps?.source ?? unk()) }), tone: 'accent', testid: 'sig-sync' };
  else sync = { text: health?.ok ? t('sig-sync.none') : t('sig-sync'), tone: health?.ok ? 'error' : 'dim', testid: 'sig-sync' };
  return [ch, sinad, sync];
}
