// MSG-ACTIVITY, What happened (spec gale-term-mm-bbs-screens.md v1.2 section 3; gale-term
// activity_poll as built; docs/api.md log streams and activity counters). A Station screen.
// Read-only: `log` and `activity_counters` write nothing (calls.ts W2_READS).
//
// Three tabs: IN/OUT (traffic in and out), APP (the core's own lines) and EVENTS (the lines of
// the messages that match a search). Each tab tails the core's log every 2 s with `after`, the
// last line number seen, while the screen is shown (spec section 5). `c` clears the view only;
// the core keeps its log. The view follows the newest line until the operator scrolls up, and
// End follows it again.

import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react';
import { useActions, useFrame, type Action } from '../../state/context';
import css from '../../frame/frame.module.css';
import { useRemembered } from './MsgList';
import type { CoreReply } from '../../core/types';
import { hideFreqs } from '../../core/paths';
import { fmt, t, textIdOf, tt } from '../../sheet';
import { ACTIVITY_KEYS } from './keys';
import { dash, errText, unknown } from './text';

export const ACTIVITY_POLL_MS = 2000;
/** Lines kept per tab (gale-term ACT_KEEP). */
export const ACTIVITY_KEEP = 2000;

/** The three tabs; each label is the sheet's, read when drawn (atab-<stream>). */
export const ACTIVITY_TABS = [
  { stream: 'io', get label() { return t('atab-io'); } },
  { stream: 'app', get label() { return t('atab-app'); } },
  { stream: 'msg', get label() { return t('atab-msg'); } },
] as const;
export type Stream = (typeof ACTIVITY_TABS)[number]['stream'];

export interface LogLine {
  seq: number;
  ts?: number;
  id?: string;
  text?: string;
  dir?: string;
  route?: string;
}

interface Tail {
  lines: LogLine[];
  after: number;
}

const EMPTY_TAILS: Record<Stream, Tail> = { io: { lines: [], after: 0 }, app: { lines: [], after: 0 }, msg: { lines: [], after: 0 } };

/** One line as the screen shows it: time, then direction and route on IN/OUT, the message id, the text. */
export function activityLine(e: LogLine, stream: Stream): string {
  const when = typeof e.ts === 'number' && Number.isFinite(e.ts) ? fmt('activity-time', { time: new Date(e.ts * 1000).toISOString().slice(11, 19) }) : t('activity-time-none');
  const parts = [when];
  if (stream === 'io') parts.push(String(e.dir ?? unknown()).toUpperCase().padEnd(3), e.route ? String(e.route) : dash());
  if (e.id) parts.push(String(e.id));
  parts.push(hideFreqs(e.text).split(/\s+/).join(' '));
  return parts.join(t('activity-line-join'));
}

/** The counters line, plain words first: what the core counted since it started. */
export function countersText(c: CoreReply | null): string {
  if (!c) return t('activity-counters.none');
  if (!c.ok) return t('activity-counters.error', { error: errText(c) });
  const n = (k: string) => (typeof c[k] === 'number' ? String(c[k]) : unknown());
  return t('activity-counters', {
    received: n('received_session'), done: n('processed_session'), duplicates: n('duplicates_session'), purged: n('purged_session'),
    stored: n('stored'), routes: n('watched_routes'), routing: t(c.routing === true ? 'msg.on' : 'msg.off'),
  });
}

export function Activity() {
  const { api, dispatch, state, say } = useFrame();
  const [tab, setTab] = useRemembered<number>('activity.tab', 0);
  const [q, setQ] = useRemembered<string>('activity.q', '');
  const [tails, setTailsMem] = useRemembered<Record<Stream, Tail>>('activity.tails', EMPTY_TAILS);
  const tailsRef = useRef(tails);
  const setTails = (t: Record<Stream, Tail>) => {
    tailsRef.current = t;
    setTailsMem(t);
  };
  const [typed, setTyped] = useState(q);
  const [counters, setCounters] = useState<CoreReply | null>(null);
  const [error, setError] = useState('');
  const [follow, setFollow] = useState(true);
  const live = useRef(true);
  /** Bumped when the tab, the search or the link changes: an older poll's reply is dropped. */
  const gen = useRef(0);
  const inFlight = useRef(false);
  const pane = useRef<HTMLPreElement>(null);
  const box = useRef<HTMLInputElement>(null);
  const stream = ACTIVITY_TABS[tab].stream;

  const poll = useCallback(async (s: Stream, query: string, g: number) => {
    if (s === 'msg' && !query) {
      setError('');
      return;
    }
    if (inFlight.current) return; // one at a time: a slow reply never doubles lines
    inFlight.current = true;
    const before = tailsRef.current[s];
    const r = await api.log({ stream: s, after: before.after, limit: 200, q: s === 'msg' ? query : undefined });
    inFlight.current = false;
    if (!live.current || g !== gen.current) return;
    // A core whose log has no streams answers every log call as the plain log (gale-term).
    if (r.ok && r.stream !== s) {
      setError(t('activity-error.stream', { stream: s }));
      return;
    }
    if (!r.ok) {
      setError(t('activity-error', { error: errText(r) }));
      return;
    }
    setError('');
    const cur = tailsRef.current[s];
    const got = Array.isArray(r.events) ? (r.events as LogLine[]).filter((e) => e && typeof e === 'object' && Number(e.seq) > cur.after) : [];
    const last = Number.isFinite(Number(r.last)) ? Math.max(cur.after, Number(r.last)) : cur.after;
    if (got.length || last !== cur.after) {
      setTails({ ...tailsRef.current, [s]: { lines: [...cur.lines, ...got].slice(-ACTIVITY_KEEP), after: last } });
    }
    const c = await api.activity_counters();
    if (live.current && g === gen.current) setCounters(c);
  }, [api]);

  // Tail the shown tab every 2 s while the core is up; at once on a tab or search change.
  useEffect(() => {
    live.current = true;
    const g = ++gen.current;
    inFlight.current = false;
    if (state.link !== 'up') return () => {
      live.current = false;
    };
    void poll(stream, q, g);
    const timer = setInterval(() => void poll(stream, q, g), ACTIVITY_POLL_MS);
    return () => {
      live.current = false;
      clearInterval(timer);
    };
  }, [poll, stream, q, state.link]);

  const lines = tails[stream].lines;
  useLayoutEffect(() => {
    const p = pane.current;
    if (p && follow) p.scrollTop = p.scrollHeight;
  }, [lines.length, follow, stream]);

  const scroll = (by: number | 'top' | 'end') => {
    const p = pane.current;
    if (!p) return;
    if (by === 'end') {
      setFollow(true);
      p.scrollTop = p.scrollHeight;
      return;
    }
    const line = parseFloat(getComputedStyle(p).lineHeight) || 20;
    p.scrollTop = by === 'top' ? 0 : p.scrollTop + by * line;
    setFollow(p.scrollTop + p.clientHeight >= p.scrollHeight - 2);
  };
  const page = () => Math.max(1, Math.floor((pane.current?.clientHeight ?? 200) / (parseFloat(getComputedStyle(pane.current ?? document.body).lineHeight) || 20)) - 1);
  const toTab = (i: number) => {
    setTab((i + ACTIVITY_TABS.length) % ACTIVITY_TABS.length);
    setFollow(true);
  };
  const search = () => {
    const v = typed.trim();
    setTails({ ...tailsRef.current, msg: { lines: [], after: 0 } });
    setQ(v);
    setTab(2);
    setFollow(true);
    box.current?.blur();
    say(v ? t('activity-search.say', { q: v }) : t('activity-search.none'), !v);
  };

  const actions: Action[] = [
    { ...ACTIVITY_KEYS.nextTab, run: () => toTab(tab + 1) },
    { ...ACTIVITY_KEYS.lastTab, run: () => toTab(tab - 1) },
    { ...ACTIVITY_KEYS.eventsOf, run: () => box.current?.focus() },
    { ...ACTIVITY_KEYS.clearView, run: () => {
      setTails({ ...tailsRef.current, [stream]: { ...tailsRef.current[stream], lines: [] } });
      say(t('activity-cleared'));
    } },
    { ...ACTIVITY_KEYS.back, run: () => dispatch({ type: 'back' }) },
    { ...ACTIVITY_KEYS.up, bar: false, run: () => scroll(-1) },
    { ...ACTIVITY_KEYS.down, bar: false, run: () => scroll(1) },
    { ...ACTIVITY_KEYS.pageUp, bar: false, run: () => scroll(-page()) },
    { ...ACTIVITY_KEYS.pageDown, bar: false, run: () => scroll(page()) },
    { ...ACTIVITY_KEYS.first, bar: false, run: () => scroll('top') },
    { ...ACTIVITY_KEYS.newest, bar: false, run: () => scroll('end') },
  ];
  useActions(actions);

  const idle = stream === 'msg' && !q;
  return (
    <section className={state.link === 'up' ? css.screen : `${css.screen} ${css.stale}`} data-testid="screen-MSG-ACTIVITY">
      <h1 data-testid="activity-title" className={css.h1} {...tt('activity-title')} />
      <p className={css.dim} data-testid="activity-counters" data-text-id={textIdOf(countersText(counters))}>{countersText(counters)}</p>
      <div className={css.tabs} role="tablist">
        {ACTIVITY_TABS.map((x, i) => (
          <button type="button" role="tab" key={x.stream} aria-selected={i === tab} className={i === tab ? `${css.tab} ${css.tabOn}` : css.tab}
            data-testid={`atab-${x.stream}`} onClick={() => toTab(i)}
            onMouseEnter={() => dispatch({ type: 'hover', help: t('atab.help', { label: x.label }) })}
            onMouseLeave={() => dispatch({ type: 'hover', help: null })}>
            {x.label}
          </button>
        ))}
        <span data-testid="activity-live" className={css.dim} {...tt(follow ? 'activity-live' : 'activity-live.scrolled')} />
      </div>
      <div className={css.bar}>
        <label data-text-id="activity-events-label" data-testid="activity-events-label">
          <b>{ACTIVITY_KEYS.eventsOf.key}</b> {t('activity-events-label')}{' '}
          <input ref={box} className={css.filter} data-testid="activity-q" value={typed} spellCheck={false} autoComplete="off"
            onChange={(e) => setTyped(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && (e.preventDefault(), search())} />
        </label>
        {q && <span data-testid="activity-showing-q" {...tt('activity-showing-q', { q })} />}
      </div>
      {error && <p className={css.errorText} data-testid="activity-error" data-text-id="activity-error">{error}</p>}
      <pre ref={pane} className={css.pane} data-testid="activity-pane" data-stream={stream} data-text-id={idle ? 'activity-idle' : lines.length ? undefined : 'activity-nothing'}
        onScroll={(e) => setFollow(e.currentTarget.scrollTop + e.currentTarget.clientHeight >= e.currentTarget.scrollHeight - 2)}>
        {idle ? t('activity-idle') : lines.length ? lines.map((e) => activityLine(e, stream)).join('\n') : t('activity-nothing')}
      </pre>
    </section>
  );
}
