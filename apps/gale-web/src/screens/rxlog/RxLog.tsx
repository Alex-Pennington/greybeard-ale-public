// RX LOG, Modem receive log (station design v0.2, phase 1, item 4). A Station screen, key y. It
// only reads: nothing here changes anything, sends anything or keys anything.
//
// A live tail of every receive stream, every receiver's streams merged, newest first (rx_log, core ask 18;
// docs/rx-events.md): time, stream, event, waveform and mode, quality, result and why, each row
// coloured by its event or result (rx.ts toneOf). s steps the stream filter (all, each stream head,
// each stream), r the result filter (all, then each frozen result word), c clears both.
//
// Enter opens the picked line's burst: its lines with the full time and why, the recording it
// came from (start, source, channel; never its file name, which carries the dial), and playback
// in the browser when the core serves the sound. Esc closes it.
//
// A failed burst is a line like any other: it never switches the screen, never selects itself and
// never opens anything. Only the operator's Enter opens a burst.
//
// The core serves no rx_log yet: a core without it answers "unknown cmd", and the screen says
// "not available" with why. The shapes read are the stub's (core/stub-rx.ts).

import { useCallback, useEffect, useRef, useState } from 'react';
import { useActions, useFrame, type Action } from '../../state/context';
import { readAgain } from '../../frame/read-again';
import css from '../../frame/frame.module.css';
import own from './rxlog.module.css';
import { MsgList, useRemembered, type Column } from '../msg/MsgList';
import { moveActions } from '../msg/common';
import { dayTimeText, spanText } from '../radio/common';
import { CHUNK_S, decodePcm, MAX_PLAY_S, Player, roundS } from '../radio/player';
import { usableId } from '../radio/Captures';
import type { CoreReply } from '../../core/types';
import {
  availability, burstCapture, deduped, fullTime, listWhy, modeText, newestFirst, nextChoice, passes, qualityText, RESULTS, rxRows, safeText,
  shortTime, shownStream, streamChoices, emptyWhy, toneOf, type Availability, type BurstCapture, type RxRow, type Tone,
} from './rx';
import { nextWait } from './poll';
import { checkLegendShort, checkDetail, RESULT_FILTER_WORDS, RESULT_UNCHECKED, resultMark, resultWord } from '../check';
import { fmt, t, tt } from '../../sheet';
import { keyed } from '../radio/words';
import { notServedAudio } from '../radio/player';

export const RXLOG_POLL_MS = 2000;
/** Lines read at first, and kept at most. */
export const RXLOG_LIMIT = 200;
export const RXLOG_KEEP = 500;
/** What a burst's play line says when the core serves no sound. */
export const playbackNotYet = (): string => t('rxlog.playback-not-yet');

export const TONE_CLASS: Record<NonNullable<Tone> | 'plain', string | undefined> = {
  heard: own.heard, real: own.real, decoded: undefined, bad: own.bad, plain: own.plain,
};
export const toneClass = (r: Pick<RxRow, 'event' | 'result'>) => TONE_CLASS[toneOf(r) ?? 'plain'];

/**
 * The tail: the newest RXLOG_LIMIT lines first, then only the lines after the reply's cursor,
 * every RXLOG_POLL_MS (every RX_BACKOFF_MS while the core has no rx_log). A reply with no cursor,
 * or one saying more lines followed than it sent, is read whole again. Lines are kept one copy
 * each (rx.ts deduped), so a cursor the core treats as inclusive never doubles the boundary line,
 * and a line keeps its id across reads, so the pick stays on it. One read in flight at a time: a
 * whole read asked for meanwhile (g) runs as soon as it ends. The last lines stay while a read
 * fails.
 */
function useRxTail(read: (since: string | null) => Promise<CoreReply>, link: string) {
  const [rows, setRows] = useState<RxRow[]>([]);
  const [avail, setAvail] = useState<Availability>({ ok: false, why: t('radio.reading'), missing: false });
  const [failed, setFailed] = useState(false);
  /** The core's why when the log is available and has no line yet. */
  const [why, setWhy] = useState('');
  const cursor = useRef<string | null>(null);
  const busy = useRef(false);
  const wantWhole = useRef(false);
  const live = useRef(true);
  const load = useCallback(async (whole = false): Promise<CoreReply | null> => {
    if (whole) wantWhole.current = true;
    if (busy.current) return null;
    busy.current = true;
    let r: CoreReply | null = null;
    try {
      if (wantWhole.current) {
        wantWhole.current = false;
        cursor.current = null;
      }
      const since = cursor.current;
      r = await read(since);
      if (!live.current) return r;
      const a = availability(r, 'rx_log');
      setAvail(a);
      setFailed(!r.ok);
      if (a.ok && Array.isArray(r.lines) && r.lines.length > 0) setWhy('');
      else if (a.ok && since === null) setWhy(emptyWhy(r));
      if (!a.ok) {
        // A core without the call, or no files: nothing to show. A failed read keeps the lines.
        if (r.ok || a.missing) {
          setRows([]);
          cursor.current = null;
        }
        return r;
      }
      const got = rxRows(r);
      const next = typeof r.cursor === 'string' && r.cursor !== '' ? r.cursor : null;
      if (since !== null && next !== null && r.more !== true) {
        setRows((old) => deduped(newestFirst([...got, ...old])).slice(0, RXLOG_KEEP));
      } else {
        setRows(deduped(newestFirst(got)).slice(0, RXLOG_KEEP));
      }
      cursor.current = since !== null && r.more === true ? null : next;
      return r;
    } finally {
      busy.current = false;
      if (wantWhole.current && live.current) void load();
    }
  }, [read]);
  useEffect(() => {
    live.current = true;
    let t: ReturnType<typeof setTimeout> | null = null;
    const tick = async (whole: boolean) => {
      const r = await load(whole);
      if (live.current) t = setTimeout(() => void tick(false), nextWait(r, RXLOG_POLL_MS));
    };
    void tick(true);
    return () => {
      live.current = false;
      if (t) clearTimeout(t);
    };
  }, [load, link]);
  return { rows, avail, failed, load, why };
}

interface Burst {
  row: RxRow;
  /** rx_log {ref}'s reply, null while it is read or when the line has no ref. */
  reply: CoreReply | null;
  capture: BurstCapture | null;
  /** The id capture_audio takes, when the core gave one. */
  audio: string | null;
}

/** Seconds into a recording, whole: "512 s". */
const secText = (n: number): string => fmt('rxlog-sec', { n: Math.round(n) });

export const streamAll = (): string => t('rxlog.stream-all');
export const resultAll = (): string => t('rxlog.result-all');

export function RxLog() {
  const { api, dispatch, state, say } = useFrame();
  const read = useCallback((since: string | null) => api.rx_log(since === null ? { limit: RXLOG_LIMIT } : { since, limit: RXLOG_KEEP }), [api]);
  const { rows, avail, failed, load, why } = useRxTail(read, state.link);
  const [stream, setStream] = useRemembered('rxlog.stream', '');
  const [result, setResult] = useRemembered('rxlog.result', '');
  const [selKey, setSelKey] = useRemembered<string | null>('rxlog.sel', null);
  const [burst, setBurst] = useState<Burst | null>(null);

  const shown = rows.filter((r) => passes(r, stream, result));
  const sel = selKey === null ? -1 : shown.findIndex((r) => r.id === selKey);
  const setSel = (n: number) => setSelKey(n >= 0 && n < shown.length ? shown[n].id : null);
  const cur = sel >= 0 ? shown[sel] : undefined;

  // Playback: one recording at a time, in chunks, as CAPTURES plays it (player.ts).
  const player = useRef<Player | null>(null);
  const [playing, setPlaying] = useState(false);
  useEffect(() => () => player.current?.close(), []);
  const stop = (quiet = false) => {
    player.current?.stop();
    setPlaying(false);
    if (!quiet) say(t('radio.stopped'));
  };
  const play = async () => {
    const b = burst;
    if (!b?.capture) return say(t('rxlog.no-recording'), true);
    if (!b.audio) return say(playbackNotYet(), true);
    if (!Player.available()) return say(t('radio.played.no-browser-sound'), true);
    player.current ??= new Player();
    const p = player.current;
    const gen = p.begin();
    setPlaying(true);
    // Bursts sit hundreds of seconds into an hour-long recording: start at the burst, not at 0.
    const begin = b.capture.burstStartS ?? 0;
    say(t(begin > 0 ? 'rxlog.playing-say.from-burst' : 'rxlog.playing-say', { when: dayTimeText(b.capture.start), in: secText(begin) }));
    // The next piece starts at from_s + seconds: what the reply carries, not what was asked for.
    for (let from = roundS(begin); from < begin + MAX_PLAY_S; ) {
      const r = await api.capture_audio({ id: b.audio, from_s: from, max_s: CHUNK_S });
      if (p.gen !== gen) return;
      const pcm = decodePcm(r);
      if (typeof pcm === 'string') {
        setPlaying(false);
        return say(pcm === notServedAudio() ? playbackNotYet() : pcm, true);
      }
      p.queue(pcm);
      if (pcm.done || pcm.samples.length === 0 || !(pcm.seconds > 0)) break;
      from = roundS(from + pcm.seconds);
    }
  };

  const openBurst = async (row: RxRow | undefined) => {
    if (!row) return say(t('rxlog.pick-line'), true);
    stop(true);
    if (!row.ref) return setBurst({ row, reply: null, capture: null, audio: null });
    setBurst({ row, reply: null, capture: null, audio: null });
    const r = await api.rx_log({ ref: row.ref });
    const capture = r.ok ? burstCapture(r) : null;
    // The core's capture carries the id capture_audio takes (never a file name).
    const audio = capture?.id && usableId(capture.id) ? capture.id : null;
    setBurst((b) => (b && b.row.id === row.id ? { row, reply: r, capture, audio } : b));
  };

  const closeBurst = () => {
    stop(true);
    setBurst(null);
  };

  const streams = streamChoices(rows);
  const results = ['', ...RESULTS];
  const actions: Action[] = burst
    ? [
      { ...keyed('radio-RX-LOG', 'play'), run: () => void play() },
      { ...keyed('radio-RX-LOG', 'stop'), run: () => stop() },
      { ...keyed('radio-RX-LOG', 'close'), run: closeBurst },
    ]
    : [
      { ...keyed('radio-RX-LOG', 'open'), run: () => void openBurst(cur) },
      { ...keyed('radio-RX-LOG', 'stream'), run: () => setStream(nextChoice(streams, stream)) },
      { ...keyed('radio-RX-LOG', 'result'), run: () => setResult(nextChoice(results, result)) },
      { ...keyed('radio-RX-LOG', 'clear'), run: () => { setStream(''); setResult(''); } },
      { ...keyed('radio-RX-LOG', 'again'), run: () => void readAgain(say, t('radio.again.rxlog'), [load(true)]) },
      { ...keyed('radio-RX-LOG', 'back'), run: () => dispatch({ type: 'back' }) },
      ...moveActions(sel, shown.length, setSel),
    ];
  useActions(actions);

  const cols: Column<RxRow>[] = [
    { head: t('rxlog-list.head.time'), cell: (r) => shortTime(r.t) },
    { head: t('rxlog-list.head.stream'), cell: (r) => safeText(shownStream(r)) },
    { head: t('rxlog-list.head.event'), cell: (r) => safeText(r.event) },
    { head: t('rxlog-list.head.waveform-mode'), cell: (r) => modeText(r) },
    { head: t('rxlog-list.head.quality'), cell: (r) => qualityText(r.quality_db), right: true },
    { head: t('rxlog-list.head.result'), cell: (r) => (r.result ? safeText(resultWord(r.result)) : '-') },
    { head: '', cell: (r) => <span data-testid="rxlog-mark">{resultMark(r.result)}</span> },
    { head: t('rxlog-list.head.why'), cell: (r) => listWhy(r) },
  ];
  const stale = state.link !== 'up' || failed;

  return (
    <section className={stale ? `${css.screen} ${css.stale}` : css.screen} data-testid="screen-RX-LOG">
      <h1 data-testid="rxlog-title" className={css.h1} {...tt('rxlog-title')} />
      {!avail.ok && <p className={avail.why === t('radio.reading') ? css.dim : css.errorText} data-testid="rxlog-absent">{avail.why}</p>}
      {burst ? <BurstView burst={burst} playing={playing} /> : (
        <>
          <p className={own.filters} data-testid="rxlog-filters">
            <span data-testid="rxlog-stream" {...tt('rxlog-stream', { stream: stream ? safeText(stream) : streamAll() })} />
            <span data-testid="rxlog-result" {...tt('rxlog-result', { result: result ? RESULT_FILTER_WORDS[result] ?? result : resultAll() })} />
            <span className={css.dim} data-testid="rxlog-count" {...tt(stream || result ? 'rxlog-count.filtered' : 'rxlog-count', { shown: shown.length, all: rows.length })} />
          </p>
          <div className={own.fillLast}>
            <MsgList rows={shown} columns={cols} sel={sel} onSelect={setSel} onOpen={(n) => void openBurst(shown[n])} testid="rxlog-list"
              rowClass={toneClass} scrollOn={selKey}
              empty={avail.ok ? (rows.length ? t('rxlog-list.empty.filtered') : why || t('rxlog-list.empty')) : ''} />
          </div>
          <p className={css.dim} data-testid="rxlog-legend" {...tt('rxlog-legend', { legend: checkLegendShort() })} />
        </>
      )}
    </section>
  );
}

/**
 * The burst view's why: for a line with a content verdict, what its mark means (or, with no check,
 * why: the line's own why), then the line's own why; for any other line, its why.
 */
export function burstWhy(l: Pick<RxRow, 'result' | 'why'> & Partial<Pick<RxRow, 'src' | 'event'>>): string {
  const why = l.why ? safeText(l.why) : '';
  if (l.result === RESULT_UNCHECKED) return checkDetail(l.result, why);
  if (l.src === 'live' && l.event === 'checked' && l.result === 'real') return why;
  if (l.result === 'real' || l.result === 'content wrong') return [checkDetail(l.result, ''), why].filter(Boolean).join('; ');
  return why;
}

function BurstView({ burst, playing }: { burst: Burst; playing: boolean }) {
  const { row, reply, capture, audio } = burst;
  const lines = reply?.ok ? newestFirst(rxRows(reply, 'burst')).reverse() : [row];
  const a = reply ? availability(reply, 'rx_log') : null;
  return (
    <div className={own.burst} data-testid="rxlog-burst">
      <div className={css.panelTitle} data-testid="rxlog-burst-title" {...tt(row.ref ? 'rxlog-burst-title' : 'rxlog-burst-title.none', { ref: row.ref ? safeText(row.ref) : '', stream: safeText(shownStream(row)) })} />
      {row.ref && reply === null && <p data-testid="rxlog-burst-reading" className={css.dim} {...tt('rxlog-burst-reading')} />}
      {a && !a.ok && <p className={css.errorText} data-testid="rxlog-burst-error">{a.why}</p>}
      <table className={`${css.list} ${own.burstLines}`} data-testid="rxlog-burst-lines">
        <thead>
          <tr><th data-testid="rxlog-burst-lines-head-time-utc" {...tt('rxlog-burst-lines-head-time-utc')} /><th data-testid="rxlog-burst-lines-head-event" {...tt('rxlog-burst-lines-head-event')} /><th data-testid="rxlog-burst-lines-head-waveform-mode" {...tt('rxlog-burst-lines-head-waveform-mode')} /><th data-testid="rxlog-burst-lines-head-quality" className={css.right} {...tt('rxlog-burst-lines-head-quality')} /><th data-testid="rxlog-burst-lines-head-result" {...tt('rxlog-burst-lines-head-result')} /><th></th><th data-testid="rxlog-burst-lines-head-why" {...tt('rxlog-burst-lines-head-why')} /></tr>
        </thead>
        <tbody>
          {lines.map((l, n) => (
            <tr key={n} className={toneClass(l)} data-testid={`rxlog-burst-line-${n}`}>
              <td data-testid="rxlog-burst-cell-time">{fullTime(l.t)}</td>
              <td data-testid="rxlog-burst-cell-event">{safeText(l.event)}</td>
              <td data-testid="rxlog-burst-cell-mode">{modeText(l)}</td>
              <td data-testid="rxlog-burst-cell-quality" className={css.right}>{qualityText(l.quality_db)}</td>
              <td data-testid="rxlog-burst-cell-result">{l.result ? safeText(resultWord(l.result)) : '-'}</td>
              <td data-testid="rxlog-burst-cell-why">{resultMark(l.result)}</td>
              <td data-testid={`rxlog-burst-why-${n}`}>{burstWhy(l)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {lines.some((l) => l.bytes !== undefined || l.decoder) && (
        <p className={css.dim} data-testid="rxlog-burst-detail">
          {lines.filter((l) => l.bytes !== undefined || l.decoder).slice(-1).map((l) => [
            l.bytes !== undefined ? t('rxlog-burst-detail.bytes', { n: l.bytes }) : '', l.eom === true ? t('rxlog-burst-detail.eom') : l.eom === false ? t('rxlog-burst-detail.no-eom') : '',
            l.sha256 ? t('rxlog-burst-detail.sha', { sha: safeText(l.sha256) }) : '', l.decoder ? t('rxlog-burst-detail.decoder', { decoder: safeText(l.decoder) }) : '', l.src ? t('rxlog-burst-detail.src', { src: safeText(l.src) }) : '',
          ].filter(Boolean).join(', '))}
        </p>
      )}
      <div data-testid="rxlog-burst-recording-title" className={css.panelTitle} {...tt('rxlog-burst-recording-title')} />
      <p data-testid="rxlog-burst-capture" {...(!row.ref ? tt('rxlog-burst-capture.none')
          : reply === null ? tt('radio.reading')
            : capture ? tt('rxlog-burst-capture', {
              who: capture.radio ? (capture.source && capture.source !== capture.radio ? t('rxlog-burst-capture.who-source', { radio: capture.radio, source: capture.source }) : capture.radio) : capture.source || t('rxlog-burst-capture.unknown-source'),
              when: dayTimeText(capture.start),
              span: capture.seconds !== null ? t('rxlog-burst-capture.span', { span: spanText(capture.seconds) }) : '',
              channel: capture.channel ? t('rxlog-burst-capture.channel', { channel: capture.channel }) : '',
              burst: capture.burstStartS !== null ? t(capture.burstEndS !== null ? 'rxlog-burst-capture.burst-to' : 'rxlog-burst-capture.burst', { start: secText(capture.burstStartS), end: capture.burstEndS !== null ? secText(capture.burstEndS) : '' }) : '',
            })
              : tt('rxlog-burst-capture.not-named', { why: safeText(reply.why ?? t(reply.ok ? 'rxlog-burst-capture.no-recording' : 'rxlog-burst-capture.unreadable')) }))} />
      <p className={audio ? undefined : css.dim} data-testid="rxlog-burst-play">
        {capture && audio ? t(playing ? 'rxlog-burst-play.playing' : 'rxlog-burst-play') : capture ? playbackNotYet() : row.ref && reply !== null ? t('rxlog-burst-play.nothing') : ''}
      </p>
      <p data-testid="rxlog-burst-hint" className={css.dim} {...tt('rxlog-burst-hint')} />
    </div>
  );
}
