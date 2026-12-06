// The modem receive side, as gale-web reads it: rx_log lines (docs/rx-events.md, frozen) and
// receivers_status rows (core asks 18 and 19, the core repo's issue 3). Pure functions, so the
// tests read them without a screen. Neither call is in the core yet; the shapes are the stub's
// (core/stub-rx.ts), and everything here takes a missing field, a missing call or a missing file
// and says why instead of failing.
//
// Wording follows the survey of MSC Chat's receive display: the list's time is dd-hhmmZ (UTC),
// the burst view's the full time to the ms; the mode is the waveform then the decoder's mode
// (110A 600L); quality is N dB. The result words are the frozen ones (rx-events.md; check.ts says how
// a screen shows them: no screen shows the word UNVERIFIED, Alex 2026-11-26) (real, content
// wrong, no decode, not checked), never MSC's PASS/FAIL.
//
// No value here may show a frequency: the writer refuses one, and safeText drops any that gets
// through. Streams are plan labels plus an index (rsp2:scan:3), never a dial. No radio is named
// here: the receivers are whatever the core's radios[] and the receive log's streams name.

import type { CoreReply } from '../../core/types';
import { FREQ, hidePaths } from '../../core/paths';
import { RESULT_UNCHECKED, resultMark, resultWord } from '../check';
import { fmt, sheet, t } from '../../sheet';

type O = Record<string, unknown>;
const obj = (v: unknown): O | null => (v && typeof v === 'object' && !Array.isArray(v) ? (v as O) : null);

export const EVENTS = ['heard', 'decoded', 'failed', 'checked', 'cue', 'follow', 'lost'] as const;
export const RESULTS = ['real', 'UNVERIFIED', 'content wrong', 'no decode', 'not checked'] as const;

export interface RxRow {
  /** The row's key in the list: its place in the log as read, never shown. */
  id: string;
  t: string;
  /** The stream as the decoder wrote it (`ft897:park`); the screens show `radio_stream` when the core names one. */
  stream: string;
  /** The radio the core says made the line, by its name in the controller's radio table; absent when it does not settle it. */
  radio?: string;
  /** The stream headed by `radio` (`draws857:park`); absent with no radio. */
  radio_stream?: string;
  src: string;
  event: string;
  waveform?: string;
  mode?: string;
  quality_db?: number;
  eom?: boolean;
  bytes?: number;
  sha256?: string;
  result?: string;
  why?: string;
  ref?: string;
  decoder?: string;
}

/** A text that looks like it holds a frequency (FREQ). */
export function looksLikeFreq(v: unknown): boolean {
  return FREQ.test(String(v ?? ''));
}
/** The words that stand where a value looked like a frequency. */
export const freqNotShown = (): string => t('rxlog.freq-not-shown');
/** freqNotShown as it read when this file loaded: for callers that compare against a constant (the sheet may change the words per profile; use freqNotShown). */

/** A core value as one line of text, with paths and anything like a frequency taken out. */
export function safeText(v: unknown): string {
  const s = hidePaths(String(v ?? '').replace(/\s+/g, ' ').trim());
  return FREQ.test(s) ? freqNotShown() : s;
}

const str = (v: unknown): string | undefined => (typeof v === 'string' && v !== '' ? v : undefined);
const num = (v: unknown): number | undefined => (typeof v === 'number' && Number.isFinite(v) ? v : undefined);

/** One rx_log line as a row, or null when it has no time, stream or event. */
export function rxRow(x: unknown, id: string): RxRow | null {
  const o = obj(x);
  if (!o) return null;
  const t = str(o.t);
  const stream = str(o.stream);
  const event = str(o.event);
  if (!t || !stream || !event) return null;
  return {
    id, t, stream, event, src: str(o.src) ?? '', radio: str(o.radio), radio_stream: str(o.radio_stream),
    waveform: str(o.waveform), mode: str(o.mode), quality_db: num(o.quality_db),
    eom: typeof o.eom === 'boolean' ? o.eom : undefined, bytes: num(o.bytes), sha256: str(o.sha256),
    result: str(o.result), why: str(o.why), ref: str(o.ref), decoder: str(o.decoder),
  };
}

const ms = (t: string): number => {
  const n = Date.parse(t);
  return Number.isFinite(n) ? n : NaN;
};

/** The list's time: dd-hhmmZ (UTC), as MSC Chat shows it. "-" when the time can't be read. */
export function shortTime(t: string): string {
  const n = ms(t);
  if (!Number.isFinite(n)) return '-';
  const d = new Date(n).toISOString();
  return fmt('rxlog-time-short', { dd: d.slice(8, 10), hh: d.slice(11, 13), mm: d.slice(14, 16) });
}

/** The burst view's time: YYYY-MM-DD HH:MM:SS.mmmZ (UTC). */
export function fullTime(t: string): string {
  const n = ms(t);
  if (!Number.isFinite(n)) return safeText(t) || '-';
  const iso = new Date(n).toISOString();
  return fmt('rxlog-time-full', { date: iso.slice(0, 10), time: iso.slice(11) });
}

/** Waveform then mode: "110A 600L"; either alone; "-" for neither. */
export function modeText(r: Pick<RxRow, 'waveform' | 'mode'>): string {
  const s = [r.waveform, r.mode].filter(Boolean).map(safeText).join(' ');
  return s || '-';
}

/** Quality: "17.2 dB", "12 dB"; "-" for none. */
export function qualityText(q: number | undefined): string {
  if (q === undefined) return '-';
  return fmt('rxlog-quality', { n: Math.round(q * 10) / 10 });
}

export type Tone = 'heard' | 'real' | 'decoded' | 'bad' | null;

/**
 * The row's colour. failed and lost are red whatever the result; then the result: real green,
 * decoded with no check the screen's own colour, content wrong and no decode red; then heard orange. Anything else (cue,
 * follow, not checked) takes the screen's own colour.
 */
export function toneOf(r: Pick<RxRow, 'event' | 'result'>): Tone {
  if (r.event === 'failed' || r.event === 'lost') return 'bad';
  if (r.result === 'real') return 'real';
  if (r.result === RESULT_UNCHECKED) return 'decoded';
  if (r.result === 'content wrong' || r.result === 'no decode') return 'bad';
  if (r.event === 'heard') return 'heard';
  return null;
}

/** What the call's reply says about itself: served, available, why. */
export interface Availability {
  ok: boolean;
  why: string;
  /** The core has no such call ("unknown cmd"): the screens back off to RX_BACKOFF_MS. */
  missing: boolean;
}

/** The core answered "unknown cmd": it has no such call. */
export function unknownCmd(r: CoreReply | null): boolean {
  return r !== null && !r.ok && /^unknown (cmd|command)/i.test(hidePaths(r.error ?? ''));
}

/** rx_log's or receivers_status's reply as available or not, and why not, in plain words. */
export function availability(r: CoreReply | null, call: 'rx_log' | 'receivers_status'): Availability {
  if (r === null) return { ok: false, why: t('radio.reading'), missing: false };
  if (unknownCmd(r)) return { ok: false, why: t('rxlog.avail.no-call', { call, ask: call === 'rx_log' ? 18 : 19 }), missing: true };
  if (!r.ok) return { ok: false, why: t('radio.not-available', { why: safeText(r.error ?? t('radio.no-reply')) }), missing: false };
  if (r.available === false) return { ok: false, why: t('radio.not-available', { why: safeText(r.why ?? t('radio.no-data')) }), missing: false };
  return { ok: true, why: '', missing: false };
}

/**
 * Why rx_log has no line, in the core's words, when it is available and has none: a log with no line
 * yet reads available with a why ("no receive event has been written yet"). '' when it has lines,
 * is not available, or gives no why.
 */
export function emptyWhy(r: CoreReply | null): string {
  if (!r?.ok || r.available === false || (Array.isArray(r.lines) && r.lines.length > 0)) return '';
  return typeof r.why === 'string' ? safeText(r.why) : '';
}

/** rx_log's lines as rows, keyed by `base` plus place. Lines that don't parse are dropped. */
export function rxRows(r: CoreReply | null, base = 'rx'): RxRow[] {
  const v = r?.lines;
  if (!Array.isArray(v)) return [];
  const out: RxRow[] = [];
  v.forEach((x, n) => {
    const row = rxRow(x, `${base}-${n}`);
    if (row) out.push(row);
  });
  return out;
}

/**
 * A line's identity: every field that tells two lines apart. The same line read twice (an
 * inclusive cursor, a whole read after a tail) has the same key.
 */
export function lineKey(r: RxRow): string {
  return [r.t, r.stream, r.event, r.ref ?? '', r.result ?? '', r.waveform ?? '', r.mode ?? '', r.quality_db ?? '', r.why ?? '', r.sha256 ?? ''].join('\u001f');
}

/**
 * Lines with one copy of each (by lineKey, the first kept), each with a stable id in words (the
 * list's hover help shows it): the same line keeps its id across reads, so the pick stays on it.
 */
export function deduped(rows: RxRow[]): RxRow[] {
  const keys = new Set<string>();
  const ids = new Map<string, number>();
  const out: RxRow[] = [];
  for (const r of rows) {
    const k = lineKey(r);
    if (keys.has(k)) continue;
    keys.add(k);
    const base = `${r.t} ${safeText(r.stream)} ${safeText(r.event)}${r.result ? ` ${safeText(r.result)}` : ''}`;
    const n = ids.get(base) ?? 0;
    ids.set(base, n + 1);
    out.push({ ...r, id: n ? `${base} (${n + 1})` : base });
  }
  return out;
}

/** Newest first: by time, then by the order the core sent them. */
export function newestFirst(rows: RxRow[]): RxRow[] {
  return rows.map((r, n) => ({ r, n })).sort((a, b) => (ms(b.r.t) - ms(a.r.t)) || (a.n - b.n)).map((x) => x.r);
}

/** The stream a screen shows: the core's `radio_stream` (headed by the radio's name), else the stream as written. */
export const shownStream = (r: Pick<RxRow, 'stream' | 'radio_stream'>): string => r.radio_stream || r.stream;

/** A stream's head: the receiver word the receive log gives it (`rsp2` of `rsp2:scan:3`). Read from the line, never from a list here. */
export const streamHead = (stream: string): string => stream.split(':')[0];

/** The stream filter's steps: all, each radio seen (a line's head, headed by its radio), then each stream seen. */
export function streamChoices(rows: RxRow[]): string[] {
  const seen = [...new Set(rows.map(shownStream))].sort();
  const heads = [...new Set(seen.map(streamHead))].sort();
  return ['', ...heads, ...seen.filter((s) => !heads.includes(s))];
}

/**
 * A row passes the filters: stream ('' all; a radio's name, or one of its streams, both as shown:
 * the core's `radio_stream`), result ('' all).
 */
export function passes(r: RxRow, stream: string, result: string): boolean {
  const shown = shownStream(r);
  if (stream && shown !== stream && !shown.startsWith(`${stream}:`)) return false;
  if (result && r.result !== result) return false;
  return true;
}

/** The next step of a filter, round to '' (all) after the last. */
export function nextChoice(choices: readonly string[], cur: string): string {
  const i = choices.indexOf(cur);
  return choices[(i + 1) % choices.length] ?? '';
}

/** The newest line of each stream head the log names (the radio's name; the receive log's word for a receiver). */
export function newestPerHead(rows: RxRow[]): Record<string, RxRow> {
  const out: Record<string, RxRow> = {};
  for (const r of newestFirst(rows)) {
    const head = streamHead(shownStream(r));
    if (!out[head]) out[head] = r;
  }
  return out;
}

/** One line in a sentence: "23-0101Z rsp2:scan:1 checked 110A 600L 17.2 dB decoded ✓". */
export function lineText(r: RxRow): string {
  return [shortTime(r.t), safeText(shownStream(r)), safeText(r.event), r.waveform || r.mode ? modeText(r) : '', r.quality_db !== undefined ? qualityText(r.quality_db) : '',
    r.result ? safeText(resultWord(r.result)) : '', resultMark(r.result)]
    .filter(Boolean).join(' ');
}

/** A line's why, for a list: none for a decode with no check (its reason is the burst view's). */
export function listWhy(r: Pick<RxRow, 'result' | 'why'>): string {
  return r.why && r.result !== RESULT_UNCHECKED ? safeText(r.why) : '';
}

export interface ReceiverRow {
  /** The radio the row is for, by its name in the controller's radio table: the key (core 23c80d4). */
  radio: string;
  /** The stream heads its recordings carry (`streams`); empty when none is read. */
  streams: string[];
  available: boolean;
  state: string;
  label: string;
  why: string;
  /** Unix seconds, or null. */
  since: number | null;
}

/** The states the ask names (the sheet's rxlog.state.<state>); undefined for any other, which is shown as sent. */
export const stateWord = (state: string): string | undefined => (Object.hasOwn(sheet().text, `rxlog.state.${state}`) ? t(`rxlog.state.${state}`) : undefined);

const sinceOf = (v: unknown): number | null => {
  if (typeof v === 'number' && Number.isFinite(v) && v > 0) return v;
  if (typeof v === 'string') {
    const n = Date.parse(v);
    return Number.isFinite(n) ? n / 1000 : null;
  }
  return null;
};

/**
 * receivers_status's `receivers[]` rows: one row per receiving radio, keyed by `radio`, each with its
 * `streams`. A core before `radio` (one release) names the row by `receiver` (or `name`), as a list
 * of rows or as an object keyed by it. No receiver is expected: a reply that is not available has no
 * rows, and `why` is its reason.
 */
export function receiverRows(r: CoreReply | null): ReceiverRow[] {
  const a = availability(r, 'receivers_status');
  if (!a.ok) return [];
  const raw = r?.ok ? r.receivers : undefined;
  const named: [string, O][] = [];
  if (Array.isArray(raw)) {
    for (const x of raw) {
      const o = obj(x);
      const rc = o ? safeText(o.radio ?? o.receiver ?? o.name ?? '') : '';
      if (o && rc) named.push([rc, o]);
    }
  } else if (obj(raw)) {
    for (const [rc, v] of Object.entries(raw as O)) {
      const o = obj(v);
      if (o) named.push([safeText(typeof o.radio === 'string' && o.radio ? o.radio : rc), o]);
    }
  }
  return named.map(([rc, o]) => {
    const streams = Array.isArray(o.streams) ? o.streams.filter((x): x is string => typeof x === 'string' && x !== '').map(safeText) : [];
    if (o.available === false) return { radio: rc, streams, available: false, state: '', label: '', why: t('radio.not-available', { why: safeText(o.why ?? t('radio.no-data')) }), since: null };
    return { radio: rc, streams, available: true, state: safeText(o.state), label: safeText(o.label), why: safeText(o.why), since: sinceOf(o.since) };
  });
}

/**
 * The transmit radio's label from receivers_status, for TUNER (in place of TUNER_NO_CHANNEL), or
 * null: the row of `radios[]` with `transmit` true (its name, channel and state). Only a core that
 * serves no `radios` falls back to the `receivers[]` row that names its radio (the controller's own row), kept one release.
 */
export function txRadioLabel(r: CoreReply | null): { radio: string; label: string; state: string } | null {
  if (r?.ok && Array.isArray(r.radios) && r.radios.length) {
    const o = r.radios.map(obj).find((x) => x && x.transmit === true);
    const label = o ? safeText(o.channel) : '';
    return label ? { radio: safeText(o?.radio), label, state: safeText(o?.state) } : null;
  }
  // Only a core before radios[] (and before `radio` on every receivers[] row): the row that names its radio is the controller's own.
  const o = r?.ok && !Array.isArray(r.radios) && Array.isArray(r.receivers) ? r.receivers.map(obj).find((x) => x && typeof x.radio === 'string' && x.available !== false) : null;
  const label = o ? safeText(o.label) : '';
  return o && label ? { radio: safeText(o.radio ?? o.receiver), label, state: safeText(o.state) } : null;
}

/** A burst's recording, as rx_log {ref} names it. The file name is never kept: only its id. */
export interface BurstCapture {
  /** The opaque id for capture_audio, when the core gave one. */
  id: string | null;
  /** The head of the burst's lines' stream (the receive log's word for the receiver). */
  source: string;
  /** The radio that made it, by its name in the controller's radio table; '' when the core does not settle it. */
  radio: string;
  start: number | null;
  seconds: number | null;
  channel: string;
  /** Where the burst sits in the recording, in seconds from its start; null when no listing places it. */
  burstStartS: number | null;
  burstEndS: number | null;
}

export function burstCapture(r: CoreReply | null): BurstCapture | null {
  const c = obj(r?.capture);
  if (!c) return null;
  const start = sinceOf(c.start);
  return {
    id: typeof c.id === 'string' ? c.id : null,
    source: safeText(c.source),
    radio: typeof c.radio === 'string' ? safeText(c.radio) : '',
    start,
    seconds: num(c.seconds) ?? null,
    channel: safeText(c.channel),
    burstStartS: num(c.burst_start_s) !== undefined && num(c.burst_start_s)! >= 0 ? num(c.burst_start_s)! : null,
    burstEndS: num(c.burst_end_s) !== undefined && num(c.burst_end_s)! >= 0 ? num(c.burst_end_s)! : null,
  };
}
