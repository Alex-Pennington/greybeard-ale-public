// CAPTURES, Recordings (appliance-core 80f5721 captures_list; gale-term's Captures view). A
// Station screen. Nothing here changes anything.
//
// Playback (coordinator ruling 2026-11-25, Alex: "Play in the browser"): A plays the picked
// recording through this box's speakers and S stops it, gale-term's A and S (gale_term.py:1964).
// The sound comes from capture_audio by the row's opaque id (player.ts), a core ask: the stub
// serves it, and a core that gives no id or has no such call says "not served by this core".
//
// Each recording, newest first: when it started, how long, why it recorded (a call, a data
// burst, a net or an operator's order), its channel by name, the window and clock, lost samples,
// and whether a modem decoded anything in it. Source is the radio that made it, by its name in the
// controller's radio table (any name: Gangleri's, Har's), with the service and the stream. With two
// or more recordings folders the core sends no source and says why (`source_why`); the folders it
// read are listed under the rows (`folders[]`, never a path). A recording with no sidecar yet is OPEN
// (being written, or cut off).
//
// The file name is never shown. The engine names a capture by its start time and its dial
// (greybeard-ale src/ale_engine.cpp names the tag "<dial>kHz"; src/data_capture.h start()), and
// the core passes the name through as it is. So only the leading time stamp is read from it.

import { useCallback, useEffect, useRef, useState } from 'react';
import { useActions, useFrame, type Action } from '../../state/context';
import { readAgain } from '../../frame/read-again';
import css from '../../frame/frame.module.css';
import { MsgList, type Column } from '../msg/MsgList';
import { moveActions } from '../msg/common';
import { channelText, dayTimeText, missing, noReply, notServed, notServedText, spanText, storeLine, usePolled } from './common';
import { CHUNK_S, decodePcm, MAX_PLAY_S, notServedAudio, Player, roundS } from './player';
import { hidePaths } from '../../core/paths';
import { safeText } from '../rxlog/rx';
import { fmt, sheet, t, tt } from '../../sheet';
import { keyed } from './words';

export const CAPTURES_POLL_MS = 10_000;
export const CAPTURES_LIMIT = 50;

export interface CaptureRow {
  id: string;
  /** The core's opaque id for capture_audio (the core ask), or null: never a file name, never drawn. */
  audio: string | null;
  /** The start, from the sidecar or the name's time stamp; null when neither gives one. */
  when: number | null;
  size?: number | null;
  open?: boolean;
  /** The radio that made it, by its name in the controller's radio table; null when the core does not settle it (source_why). */
  source?: string | null;
  /** The service whose folder or sidecar it is (the core's table, never a name known here), or null. */
  service?: string | null;
  /** A radio recording's stream as its listing names it, or null. */
  stream?: string | null;
  seconds?: number;
  trigger?: string;
  channel?: string;
  window?: number;
  clock?: string;
  lost_s?: number;
  modems?: boolean;
  payloads?: number;
  /**
   * A MELPe voice decode written beside a recording, not a recording (<capture>.m<n>.melpe<rate>.wav,
   * n the burst; tools/modem_verdict.py): the core lists it as one with no sidecar, so with no channel
   * and OPEN. On Gangleri on 2026-11-26 every blank-channel row was one (28 of 50 rows; the store held
   * no recording without a sidecar). It takes its recording's channel from the same list, and is
   * never OPEN.
   */
  decodeOf?: boolean;
}

/**
 * The recording a MELPe voice decode was made from: the name with its .m<n>.melpe<rate> (also
 * .m<n>a / .m<n>d) and .wav taken off, or null for a name that is not a decode. Read only to match two rows;
 * the name is never drawn.
 */
export function derivedFrom(name: unknown): string | null {
  const m = /^(.+?)\.m\d+[a-z]?\.melpe\d+(?:\.wav)?$/.exec(String(name ?? ''));
  return m ? m[1] : null;
}

const stemOf = (name: unknown): string => String(name ?? '').replace(/\.wav$/, '');

/** The leading YYYYMMDDTHHMMSSZ of a capture name, as Unix seconds; the rest is never read. */
export function nameTime(name: unknown): number | null {
  const m = /^(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})(\d{2})Z/.exec(String(name ?? ''));
  if (!m) return null;
  const t = Date.UTC(+m[1], +m[2] - 1, +m[3], +m[4], +m[5], +m[6]);
  return Number.isFinite(t) ? t / 1000 : null;
}

/** A capture id gale-web will send: opaque, never a name or a dial (review N9). */
export function usableId(id: string): boolean {
  // The core's own id is `c` and 16 hex digits (sha256 of the name): digits in a row are expected.
  if (/^c[0-9a-f]{16}$/.test(id)) return true;
  return /^[A-Za-z0-9_-]{1,64}$/.test(id) && !/\d{4,}/.test(id) && !/hz/i.test(id);
}

/** captures_list's rows, without the file name. */
export function captureRows(r: Record<string, unknown> | null): CaptureRow[] {
  const v = r?.captures;
  if (!Array.isArray(v)) return [];
  const items = v.filter((x) => x && typeof x === 'object') as Record<string, unknown>[];
  // A recording's channel by its name, for the voice decodes written beside it.
  const channelOf = new Map<string, unknown>();
  for (const x of items) if (derivedFrom(x.name) === null && x.channel) channelOf.set(stemOf(x.name), x.channel);
  return items.map((x, n) => {
    const { name, start, id, ...rest } = x;
    const when = typeof start === 'number' && start > 0 ? start : nameTime(name);
    // The core ask's id is opaque. One that could carry a file name or a dial is never used (review
    // N9): anything but letters, digits, - and _, a run of 4 or more digits, or "hz" in any case.
    const audio = typeof id === 'string' && usableId(id) ? id : null;
    const row = { ...(rest as Omit<CaptureRow, 'id' | 'when' | 'audio'>), when, audio, id: `cap-${n}-${String(when ?? '')}` } as CaptureRow;
    const from = derivedFrom(name);
    if (from !== null) {
      row.decodeOf = true;
      row.open = false;
      if (!row.channel && typeof channelOf.get(from) === 'string') row.channel = channelOf.get(from) as string;
    }
    return row;
  });
}

/** Why a recording was made, in words (the sheet's captures.trigger.<trigger>); undefined for a trigger it has none for. */
export const triggerWord = (trigger: string): string | undefined => (Object.hasOwn(sheet().text, `captures.trigger.${trigger}`) ? t(`captures.trigger.${trigger}`) : undefined);

/** Said under the list when no row carries a source and the core gave no reason. */
export const noSourceNote = (): string => t('captures-no-source.none');

/** The radio that made a recording, by the name the core gives (never one known here), else "-". */
export function sourceText(v: unknown): string {
  return typeof v === 'string' && v !== '' ? safeText(v) : '-';
}

/** The note under the list when a row has no source: the core's `source_why`, else NO_SOURCE_NOTE; '' when every row has one. */
export function sourceNote(r: Record<string, unknown> | null, rows: CaptureRow[]): string {
  if (!rows.length || rows.every((c) => typeof c.source === 'string' && c.source !== '')) return '';
  const why = typeof r?.source_why === 'string' && r.source_why !== '' ? safeText(r.source_why) : '';
  return why ? t('captures-no-source.why', { why }) : noSourceNote();
}

export interface CaptureFolder {
  kind: string;
  service: string;
  source: string;
  fallback: boolean;
  there: boolean;
}

/** captures_list's folders[]: every folder the core read, `{kind, service, source, fallback, there}`; never a path. */
export function captureFolders(r: Record<string, unknown> | null): CaptureFolder[] {
  const v = r?.folders;
  if (!Array.isArray(v)) return [];
  return v.filter((x) => x && typeof x === 'object' && !Array.isArray(x)).map((x) => {
    const o = x as Record<string, unknown>;
    const s = (k: string) => (typeof o[k] === 'string' ? safeText(o[k]) : '');
    return { kind: s('kind'), service: s('service'), source: s('source'), fallback: o.fallback === true, there: o.there === true };
  });
}

/** One folder as a phrase: "scanner folder of <service>, radio <source>, the fallback, not there". */
export function folderText(f: CaptureFolder): string {
  return [f.service ? t('captures.folder.kind.service', { kind: f.kind || '?', service: f.service }) : t('captures.folder.kind', { kind: f.kind || '?' }), f.source ? t('captures.folder.radio', { source: f.source }) : '', f.fallback ? t('captures.folder.fallback') : '', t(f.there ? 'captures.folder.there' : 'captures.folder.not-there')]
    .filter(Boolean).join(', ');
}

export function sizeText(b: unknown): string {
  const n = Number(b);
  if (b === null || b === undefined || !Number.isFinite(n)) return '-';
  if (n < 1024) return fmt('captures-size-b', { n });
  if (n < 1024 * 1024) return fmt('captures-size-kib', { n: Math.round(n / 1024) });
  return fmt('captures-size-mib', { n: (n / 1024 / 1024).toFixed(1) });
}

export function Captures() {
  const { api, dispatch, state, say } = useFrame();
  const read = useCallback(() => api.captures_list(CAPTURES_LIMIT), [api]);
  const { reply, last, load } = usePolled(read, CAPTURES_POLL_MS);
  const [sel, setSel] = useState(-1);
  const shown = reply?.ok ? reply : last;
  const rows = captureRows(shown);
  useEffect(() => {
    if (sel >= rows.length) setSel(rows.length ? rows.length - 1 : -1);
  }, [rows.length, sel]);

  // Playback: one recording at a time, fetched in chunks while the last one plays.
  const player = useRef<Player | null>(null);
  const [playing, setPlaying] = useState<string | null>(null);
  useEffect(() => () => player.current?.close(), []);
  const stop = (quiet = false) => {
    player.current?.stop();
    setPlaying(null);
    if (!quiet) say(t('radio.stopped'));
  };
  const play = async () => {
    const c = sel >= 0 && sel < rows.length ? rows[sel] : null;
    if (!c) return say(t('captures.pick'), true);
    if (c.open) return say(t('captures.still-open'), true);
    if (!c.audio) return say(notServedAudio(), true);
    if (!Player.available()) return say(t('radio.played.no-browser-sound'), true);
    player.current ??= new Player();
    const p = player.current;
    const gen = p.begin();
    const label = t('captures.rec-label', { when: dayTimeText(c.when) });
    setPlaying(label);
    say(t('captures.playing-say', { label }));
    // The next piece starts at from_s + seconds: what the reply carries, not what was asked for.
    for (let from = 0; from < MAX_PLAY_S; ) {
      const r = await api.capture_audio({ id: c.audio, from_s: from, max_s: CHUNK_S });
      if (p.gen !== gen) return;
      const pcm = decodePcm(r);
      if (typeof pcm === 'string') {
        setPlaying(null);
        return say(pcm, true);
      }
      p.queue(pcm);
      if (pcm.done || pcm.samples.length === 0 || !(pcm.seconds > 0)) break;
      from = roundS(from + pcm.seconds);
    }
  };

  const actions: Action[] = [
    { ...keyed('radio-CAPTURES', 'play'), run: () => void play() },
    { ...keyed('radio-CAPTURES', 'stop'), run: () => stop() },
    { ...keyed('radio-CAPTURES', 'again'), run: () => void readAgain(say, t('radio.again.captures'), [load()]) },
    { ...keyed('radio-CAPTURES', 'back'), run: () => dispatch({ type: 'back' }) },
    ...moveActions(sel, rows.length, setSel),
  ];
  useActions(actions);

  const served = !notServed(reply);
  const note = sourceNote(shown, rows);
  const folders = captureFolders(shown);
  const store = storeLine(shown);
  const absent = shown ? missing(shown) : null;
  const cols: Column<CaptureRow>[] = [
    { head: t('captures-list.head.started'), cell: (c) => dayTimeText(c.when) },
    { head: t('captures-list.head.source'), cell: (c) => sourceText(c.source) },
    { head: t('captures-list.head.service'), cell: (c) => (c.service ? safeText(c.service) : '-') },
    { head: t('captures-list.head.stream'), cell: (c) => (c.stream ? safeText(c.stream) : '-') },
    { head: t('captures-list.head.length'), cell: (c) => (c.open ? t('captures-list.open') : spanText(c.seconds)), right: true },
    { head: t('captures-list.head.why'), cell: (c) => (c.decodeOf ? t('captures-list.why.decoded') : c.open ? t('captures-list.why.open') : triggerWord(String(c.trigger)) ?? String(c.trigger || '-')) },
    { head: t('captures-list.head.channel'), cell: (c) => channelText(c.channel) },
    { head: t('captures-list.head.window'), cell: (c) => (c.window === undefined ? '-' : String(c.window)), right: true },
    { head: t('captures-list.head.clock'), cell: (c) => (c.clock === 'wwv' ? t('captures-list.clock.wwv') : c.clock === 'host' ? t('captures-list.clock.host') : '-') },
    { head: t('captures-list.head.lost'), cell: (c) => (c.lost_s ? t('captures-list.lost', { s: String(c.lost_s) }) : ''), right: true },
    { head: t('captures-list.head.decoded'), cell: (c) => (c.payloads ? t('captures-list.decoded.bursts', { n: c.payloads }) : c.modems ? t('captures-list.decoded.none') : '-') },
    { head: t('captures-list.head.size'), cell: (c) => sizeText(c.size), right: true },
  ];

  return (
    <section className={state.link === 'up' && (reply === null || reply.ok) ? css.screen : `${css.screen} ${css.stale}`} data-testid="screen-CAPTURES">
      <h1 data-testid="captures-title" className={css.h1} {...tt('captures-title')} />
      {store && <p className={css.errorText} data-testid="captures-store">{store}</p>}
      {!served && <p className={css.errorText} data-testid="captures-not-served">{notServedText()}</p>}
      {reply && !reply.ok && served && <p data-testid="captures-error" className={css.errorText} {...tt('captures-error', { why: hidePaths(reply.error ?? noReply()) })} />}
      {absent && <p className={css.dim} data-testid="captures-absent">{absent}</p>}
      {shown?.ok && typeof shown.total === 'number' && <p className={css.dim} data-testid="captures-total" {...tt(shown.total > rows.length ? 'captures-total.newest' : 'captures-total', { total: shown.total, shown: rows.length })} />}
      <MsgList rows={rows} columns={cols} sel={sel} onSelect={setSel} onOpen={setSel} testid="captures-list"
        empty={shown?.ok ? t('captures-list.empty') : t('radio.reading')} />
      {note && <p className={css.dim} data-testid="captures-no-source">{note}</p>}
      {folders.length > 0 && (
        <div className={css.dim} data-testid="captures-folders">
          {t('captures-folders')}
          {folders.map((f, i) => <div key={i} data-testid="captures-folder">{folderText(f)}</div>)}
        </div>
      )}
      {playing && <p className={css.screenId} data-testid="captures-playing" {...tt('captures-playing', { label: playing })} />}
      <p className={css.dim} data-testid="captures-play-note" {...(rows.some((c) => c.audio) ? tt('captures-play-note') : tt('captures-play-note.no-audio', { why: notServedAudio() }))} />
    </section>
  );
}
