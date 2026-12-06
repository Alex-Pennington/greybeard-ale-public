// The stub core's modem receive side (dev and tests only): rx_log and receivers_status, in the
// shapes asked of the core (the core repo's issue 3, asks 18 and 19, station design v0.2). The
// core does not serve either call yet; when it does, check these shapes against it.
//
// Lines follow docs/rx-events.md (frozen): t (UTC, ms), stream (rsp2:LABEL[:INDEX] or
// ft897:LABEL[:INDEX], a plan label, never a frequency), src, event, and the optional waveform,
// mode, quality_db, eom, bytes, sha256, result, why, ref and decoder. Every value is made up: no
// frequency, call sign, schedule or key appears anywhere.
//
// rx_log {since?, limit?, stream?, result?} -> {ok, available, lines (newest first), cursor, more}
//   since: the cursor a reply gave (opaque text: never read as a number); only lines after it come back. stream: one stream, or a
//   receiver (rsp2, ft897) for all of its streams. result: one result word.
// rx_log {ref} -> {ok, ref, lines (oldest first), capture: {id, source, start, seconds?, channel?}
//   | null, why?}: one burst and the recording it came from (no file name; id is capture_audio's).
// receivers_status -> {ok, radios: [{radio, role, transmit, driver, channel, service, state, since, mode,
//   mode_why, claim, keyed, why, age_s}], status_at, status_age_s, status_ok, radios_why?,
//   receivers: [{receiver, available, state?, label?, why, since?}]}
//   radios: one row per row of the station controller's status.radios, in its order (appliance-core
//   api.md, receivers_status at 62c4d50); with status_ok false the rows are the last answered ones.
//   receivers: the older form, kept one release (the RSP2's plan window).
// A missing folder or file: available false, with why.

import type { CoreReply, CoreRequest } from './types';
import { firstTable } from './stub-tables';

export interface RxLine {
  t: string;
  stream: string;
  src: 'live' | 'capture' | 'recording';
  event: 'heard' | 'decoded' | 'failed' | 'checked' | 'cue' | 'follow' | 'lost';
  waveform?: string;
  mode?: string;
  quality_db?: number;
  eom?: boolean;
  bytes?: number;
  sha256?: string;
  result?: 'real' | 'UNVERIFIED' | 'content wrong' | 'no decode' | 'not checked';
  why?: string;
  ref?: string;
  decoder?: string;
}

export interface RxCapture {
  id?: string;
  /** The stream head the burst's lines have (the receive log's word for the receiver). */
  source: string;
  /** The radio that made it, by its name in the controller's table; null when the controller does not settle it. */
  radio: string | null;
  start: number;
  seconds: number;
  channel?: string;
}

/** Where each burst sits in its recording, by ref, in seconds from the recording's start: [start, end]. */
export type BurstPlaces = Record<string, [number, number]>;

/** One row of receivers_status.receivers: one per receiving radio, keyed by `radio` (core 23c80d4). */
export interface RxReceiver {
  /** The radio's name in the controller's radio table: the key. */
  radio: string;
  /** The stream heads its recordings carry (the receive log's word for them); empty when none is read. */
  streams: string[];
  /** Kept one release: the first of `streams`, else the radio's name. */
  receiver: string;
  available: boolean;
  state?: string;
  label?: string;
  why: string;
  since?: number;
}

/** The core's mode_why words, as station_view.cpp mode_why gives them (appliance-core 62c4d50). */
export const MODE_WHY = {
  noMode: "the station controller's status does not report a mode",
  noCat: 'no mode is read: the station controller has no CAT on this radio, its driver runs it',
  desync: 'no mode: CAT stopped after CAT-DESYNC, until the station controller restarts and tunes it',
  notTuned: 'no mode yet: the station controller has not tuned this radio yet',
  either: 'no mode: the station controller has not tuned this radio yet, or its CAT stopped (CAT-DESYNC)',
} as const;

/** One row of receivers_status.radios, as the core serves it (appliance-core docs/api.md). */
export interface RxRadio {
  radio: string;
  /** What it does, `transmit` then `receive`, from the radio table (`roles_from` "radio table"). */
  roles: ('transmit' | 'receive')[];
  roles_from: 'radio table' | 'status';
  /** Only with roles_from "status": why the roles are the controller's word alone. */
  roles_why?: string;
  /** Kept one release: says only whether the radio transmits. */
  role: 'transmit' | 'receive';
  transmit: boolean;
  receive: boolean | null;
  driver: string | null;
  /** true: the radio the scanner runs (never "a driver that does not transmit"). */
  scans: boolean;
  /** The radio table's ptt: the program that keys it. */
  ptt?: string | null;
  channel: string | null;
  service: string | null;
  state: string | null;
  since: string | null;
  mode: string | null;
  mode_why: string | null;
  claim: { claim: string; owner: string; service: string | null; kind: string; priority: number; since: string | null; keyed: boolean } | null;
  keyed: boolean;
  why: string;
  age_s: number | null;
}

/** A Unix time as the schema's t: YYYY-MM-DDTHH:MM:SS.mmmZ. */
export function isoMs(unix: number): string {
  return new Date(unix * 1000).toISOString();
}

/** A capture's UTC start as a ref's source part: 20261123T010100Z. */
export function refStart(unix: number): string {
  return new Date(Math.floor(unix) * 1000).toISOString().replace(/[-:]/g, '').replace(/\.\d+Z$/, 'Z');
}

const MAX_LIMIT = 500;

/** The cursor as the core writes it: opaque text (where each folder's newest day file had got to). */
const CURSOR_PREFIX = 'rx-day:';
const cursorOf = (seq: number) => `${CURSOR_PREFIX}${seq.toString(36)}`;
/** The place a cursor names, or null when it is not one this stub gave. */
function cursorSeq(c: string): number | null {
  if (!c.startsWith(CURSOR_PREFIX)) return null;
  const n = parseInt(c.slice(CURSOR_PREFIX.length), 36);
  return Number.isInteger(n) && n >= 0 ? n : null;
}

export class StubRx {
  /** The time lines are made against; tests fix it. */
  now: () => number = () => Math.floor(Date.now() / 1000);
  /** false: a core before ask 18 and 19 (each call answers "unknown cmd"). */
  served = true;
  /** false: a core before `radios[]` (receivers_status answers the older `receivers[]` alone). */
  radiosServed = true;
  /** false: the modem-rx folder isn't there yet (rx_log answers available false). */
  files = true;
  /** false: gale-rx's rx897/status.json isn't there yet (the ft897 row is available false). */
  ft897Status = true;
  /** true: `since` is inclusive, so the line at the cursor comes back again (tests: dedup). */
  inclusiveCursor = false;
  /** true: the next tail reply (with since) says more lines followed than it sent, once. */
  moreNext = false;
  /** Lines in the order written (oldest first), each with its place, for the cursor. */
  lines: { seq: number; line: RxLine }[] = [];
  captures: RxCapture[] = [];
  /** Where each burst sits in its recording (rx_log {ref}'s burst_start_s and burst_end_s); no entry: null. */
  places: BurstPlaces = {};
  receivers: RxReceiver[] = [];
  /** The controller's radio table as receivers_status.radios serves it (age_s is filled in on the way out). */
  radios: RxRadio[] = [];
  /** false: the controller stopped answering; the rows stay and status_ok is false. */
  statusOk = true;
  /** Seconds since the status the rows came from was read. */
  statusAgeS = 2;
  /** Why radios is empty, when it is (no controller-socket, or no answer yet). */
  radiosWhy = 'no controller-socket is set';
  private seq = 0;

  constructor() {
    this.practice();
  }

  /** Add a line, as a decoder writing one; returns it. */
  emit(line: RxLine): RxLine {
    this.lines.push({ seq: ++this.seq, line: { ...line } });
    return line;
  }

  /**
   * The practice log: an RSP2 capture with a 110A burst checked real, one UNVERIFIED and one not
   * decoded; an FT-897D net recording with a burst whose content check failed; heard, cue, follow
   * and lost lines. The RSP2 capture's start matches the stub radio's cap1, so the burst view finds
   * it in captures_list (StubRadio.practice).
   */
  practice(): void {
    const t = this.now();
    this.lines = [];
    this.seq = 0;
    const rsp2Start = t - 25;
    const ft897Start = t - 7200;
    const r1 = refStart(rsp2Start);
    const r2 = refStart(ft897Start);
    this.captures = [
      { id: 'cap1', source: 'rsp2', radio: 'rsp2', start: rsp2Start, seconds: 30, channel: 'PRAC-A' },
      { id: 'cap4', source: 'ft897', radio: 'ft897d', start: ft897Start, seconds: 120, channel: 'PRAC-NET' },
    ];
    this.places = { [`${r1}#110A.1`]: [8, 9], [`${r1}#110D.1`]: [14, 15], [`${r1}#110A.2`]: [20, 21], [`${r2}#110A.1`]: [48, 51] };
    const at = (s: number) => isoMs(s + 0.123);
    const lines: RxLine[] = [
      { t: at(ft897Start - 40), stream: 'ft897:PRAC-NET', src: 'live', event: 'cue', result: 'not checked', why: 'the scanner heard traffic on the net channel' },
      { t: at(ft897Start - 30), stream: 'ft897:PRAC-NET', src: 'live', event: 'follow', result: 'not checked', why: 'following the net for 900 s' },
      { t: at(ft897Start), stream: 'ft897:PRAC-NET', src: 'recording', event: 'heard', why: 'recording opened on traffic', ref: `${r2}#110A.1` },
      { t: at(ft897Start + 50), stream: 'ft897:PRAC-NET', src: 'recording', event: 'decoded', waveform: '110A', mode: '600L', quality_db: 11.4, eom: true, bytes: 312, sha256: '0123456789abcdef', result: 'UNVERIFIED', why: 'decoded; the content check runs next', ref: `${r2}#110A.1`, decoder: 'm110a_rx@1a2b3c4' },
      { t: at(ft897Start + 51), stream: 'ft897:PRAC-NET', src: 'recording', event: 'checked', waveform: '110A', mode: '600L', quality_db: 11.4, bytes: 312, sha256: '0123456789abcdef', result: 'content wrong', why: 'block 3 does not fit the signal: stored and marked, never sent on', ref: `${r2}#110A.1`, decoder: 'm110a_rx@1a2b3c4' },
      { t: at(ft897Start + 900), stream: 'ft897:PRAC-NET', src: 'live', event: 'lost', result: 'not checked', why: 'no traffic for 120 s: back to the arbiter' },
      { t: at(rsp2Start), stream: 'rsp2:scan:1', src: 'capture', event: 'heard', why: 'capture opened on a data burst', ref: `${r1}#110A.1` },
      { t: at(rsp2Start + 8), stream: 'rsp2:scan:1', src: 'capture', event: 'decoded', waveform: '110A', mode: '600L', quality_db: 17.2, eom: true, bytes: 45, sha256: 'fedcba9876543210', result: 'UNVERIFIED', why: 'decoded; the content check runs next', ref: `${r1}#110A.1`, decoder: 'm110a_rx@1a2b3c4' },
      { t: at(rsp2Start + 9), stream: 'rsp2:scan:1', src: 'capture', event: 'checked', waveform: '110A', mode: '600L', quality_db: 17.2, bytes: 45, sha256: 'fedcba9876543210', result: 'real', why: 'content check verified every byte', ref: `${r1}#110A.1`, decoder: 'm110a_rx@1a2b3c4' },
      { t: at(rsp2Start + 14), stream: 'rsp2:scan:1', src: 'capture', event: 'decoded', waveform: '110D', mode: 'WID3 L', quality_db: 9.8, bytes: 120, sha256: 'abcdef0123456789', result: 'UNVERIFIED', why: 'decoded; 110D has no content check', ref: `${r1}#110D.1`, decoder: 'm110d_rx@5e6f7a8' },
      { t: at(rsp2Start + 20), stream: 'rsp2:scan:1', src: 'capture', event: 'failed', waveform: '110A', mode: '300L', quality_db: 3.1, result: 'no decode', why: 'preamble found; lost sync in block 2', ref: `${r1}#110A.2`, decoder: 'm110a_rx@1a2b3c4' },
    ];
    for (const l of lines) this.emit(l);
    this.receivers = [
      { radio: 'rsp2', streams: ['rsp2'], receiver: 'rsp2', available: true, state: 'scanning', label: 'scan:1', why: 'scanning the day plan, window 1', since: t - 600 },
      { radio: 'ft897d', streams: ['ft897'], receiver: 'ft897', available: true, state: 'net', label: 'PRAC-NET:2', why: 'on the scheduled net channel', since: t - 7300 },
    ];
    this.radios = [
      {
        radio: 'ft897d', roles: ['transmit', 'receive'], roles_from: 'radio table', role: 'transmit', transmit: true, receive: true, driver: 'gale-rx', ptt: 'gale-key', scans: false, channel: 'PRAC-NET:2', service: firstTable((x) => x.can_turn_on).service, state: 'net',
        since: isoMs(t - 7300).slice(0, 19) + 'Z', mode: 'DIG', mode_why: null, claim: null, keyed: false, why: '', age_s: null,
      },
      {
        radio: 'rsp2', roles: ['receive'], roles_from: 'radio table', role: 'receive', transmit: false, receive: true, driver: 'ale-scan', ptt: null, scans: true, channel: null, service: null, state: 'parked',
        since: isoMs(t - 600).slice(0, 19) + 'Z', mode: null, mode_why: MODE_WHY.noCat, claim: null, keyed: false, why: '', age_s: null,
      },
    ];
    this.statusOk = true;
    this.statusAgeS = 2;
  }

  /**
   * The second station profile: one radio that transmits and receives, keys itself and has no scanner
   * (a radio head). Its table is one row, one receivers[] row, and the log holds the one radio's
   * own streams (head `ft897` as its recorder writes it, the core naming the radio `draws857`).
   */
  head(): void {
    const t = this.now();
    // The unit's recorder still heads its streams `ft897` (core 23c80d4); the core names the radio on each line.
    this.receivers = [{ radio: 'draws857', streams: ['ft897'], receiver: 'ft897', available: true, state: 'parked', label: 'PRAC-NET:2', why: 'parked by the operator', since: t - 7300 }];
    this.radios = [{
      radio: 'draws857', roles: ['transmit', 'receive'], roles_from: 'radio table', role: 'transmit', transmit: true, receive: true, driver: 'draws-unit', ptt: 'draws-send', scans: false, channel: 'PRAC-NET:2',
      service: firstTable((x) => x.can_turn_on).service, state: 'parked', since: isoMs(t - 7300).slice(0, 19) + 'Z', mode: 'DIG', mode_why: null, claim: null, keyed: false, why: '', age_s: null,
    }];
    this.lines = this.lines.filter((x) => x.line.stream.startsWith('ft897:'));
    this.captures = this.captures.filter((c) => c.source === 'ft897').map((c) => ({ ...c, radio: 'draws857' }));
  }

  /** The radio a stream's head belongs to, as the core settles it: the receivers[] row whose `streams` carry it, else the radio of that name; null if neither. */
  radioOf(stream: string): string | null {
    const head = stream.split(':')[0];
    const row = this.receivers.find((r) => (r.streams ?? []).includes(head));
    if (row) return row.radio;
    return this.radios.some((r) => r.radio === head) ? head : null;
  }

  /** A line as the core sends it: with `radio` and `radio_stream` (the stream headed by the radio), null with no radio. */
  private named(l: RxLine): Record<string, unknown> {
    const radio = this.radioOf(l.stream);
    return { ...l, radio, radio_stream: radio ? `${radio}${l.stream.slice(l.stream.indexOf(':'))}` : null };
  }

  private takeMore(): boolean {
    const m = this.moreNext;
    this.moreNext = false;
    return m;
  }

  handle(req: CoreRequest, store: Record<string, unknown> = {}): CoreReply | null {
    if (req.cmd !== 'rx_log' && req.cmd !== 'receivers_status') return null;
    if (!this.served) return { ok: false, error: `unknown cmd ${req.cmd}` };
    if (req.cmd === 'receivers_status') {
      return {
        ok: true,
        receivers: this.receivers.map((r) => (r.receiver === 'ft897' && !this.ft897Status
          ? { radio: r.radio, streams: [...(r.streams ?? [])], receiver: r.receiver, available: false, why: 'no rx897 status file yet (gale-rx writes it in phase 2)' }
          : { ...r, ...(r.streams ? { streams: [...r.streams] } : {}) })),
        ...(this.radiosServed ? {
          radios: this.radios.map((r) => ({ ...r, age_s: this.radios.length ? this.statusAgeS : null })),
          status_at: this.radios.length ? this.now() - this.statusAgeS : null,
          status_age_s: this.radios.length ? this.statusAgeS : null,
          status_ok: this.statusOk,
          ...(this.radios.length ? {} : { radios_why: this.radiosWhy }),
        } : {}),
        ...store,
      };
    }
    if (!this.files) return { ok: true, available: false, why: 'no modem-rx folder on the store yet', lines: [], ...store };
    if (req.ref !== undefined) {
      const ref = String(req.ref);
      const lines = this.lines.filter((x) => x.line.ref === ref).map((x) => this.named(x.line));
      if (!lines.length) return { ok: false, error: 'ref: no burst with that ref in the log' };
      const start = ref.split('#')[0];
      const cap = this.captures.find((c) => refStart(c.start) === start);
      return {
        ok: true, available: true, ref, lines,
        capture: cap ? {
          id: cap.id, source: cap.source, radio: cap.radio, start: cap.start, seconds: cap.seconds, channel: cap.channel,
          burst_start_s: this.places[ref]?.[0] ?? null, burst_end_s: this.places[ref]?.[1] ?? null,
        } : null,
        ...(cap ? {} : { why: 'the recording it came from is not in the capture folders' }),
        ...store,
      };
    }
    const limit = Math.min(MAX_LIMIT, Math.max(1, Number(req.limit ?? 100) || 100));
    const at = req.since === undefined || req.since === '' ? 0 : cursorSeq(String(req.since));
    if (at === null) return { ok: false, error: 'since: a cursor from an earlier rx_log reply' };
    const since = at;
    const stream = req.stream === undefined ? '' : String(req.stream);
    const result = req.result === undefined ? '' : String(req.result);
    const all = this.lines
      .filter((x) => (this.inclusiveCursor ? x.seq >= since : x.seq > since))
      .filter((x) => !stream || [x.line.stream, String(this.named(x.line).radio_stream ?? '')].some((s) => s === stream || s.startsWith(`${stream}:`)))
      .filter((x) => !result || x.line.result === result)
      .reverse();
    const out = all.slice(0, limit);
    return {
      ok: true, available: true, lines: out.map((x) => this.named(x.line)),
      ...(out.length === 0 && !this.lines.length ? { why: 'no receive event has been written yet' } : {}),
      cursor: cursorOf(this.seq), more: all.length > limit || (since > 0 && this.takeMore()), ...store,
    };
  }
}
