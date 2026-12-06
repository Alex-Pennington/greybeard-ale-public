// CALLS, Calls heard (appliance-core 80f5721 word_feed; gale-term's Incoming panel, its Calls
// panel in the Details view and the AMD text in Messages). An Operate screen: who is calling is
// part of a normal net. It only reads.
//
// It reads word_feed every 2 s: every ALE transmission in the newest word log, newest first,
// with its time, channel (by name), caller, who was called, kind, SINAD, words and words decoded
// across lost samples, and the short messages (AMD) sent in it. A call to this station in the
// last minute shows at the top as INCOMING. `/` filters by station; HEARD's Enter opens it on one
// station. Enter shows the picked transmission in full; s opens HEARD.

import { useCallback, useEffect, useState } from 'react';
import { useActions, useFrame, type Action } from '../../state/context';
import { readAgain } from '../../frame/read-again';
import css from '../../frame/frame.module.css';
import { MsgList, useRemembered, type Column } from '../msg/MsgList';
import { moveActions } from '../msg/common';
import { agoText, channelText, clockText, missing, noReply, notServed, notServedText, signalQualityText, signalScoreText, sinadText, storeLine, usePolled } from './common';
import { incomingCall } from '../main/panels';
import { hidePaths } from '../../core/paths';
import { sheet, t, tt } from '../../sheet';
import { keyed } from './words';

export const CALLS_POLL_MS = 2000;
export const CALLS_LIMIT = 200;

export interface TxRow {
  id: string;
  start?: number;
  end?: number;
  channel?: string;
  caller?: string;
  called?: string[];
  kind?: string;
  words?: number;
  sinad?: number;
  signal_sinad_score?: number;
  gaps?: number;
  open?: boolean;
  amd?: string[];
}

/** A transmission's kind in words (the sheet's calls.kind.<kind>); undefined for a kind it has none for. */
export const kindWord = (kind: string): string | undefined => (Object.hasOwn(sheet().text, `calls.kind.${kind}`) ? t(`calls.kind.${kind}`) : undefined);

/** word_feed's transmissions as rows, each with an id of its own for the list. */
export function txRows(r: Record<string, unknown> | null): TxRow[] {
  const v = r?.transmissions;
  if (!Array.isArray(v)) return [];
  return v.filter((x) => x && typeof x === 'object').map((x, n) => {
    const t = x as Omit<TxRow, 'id'>;
    return { ...t, called: Array.isArray(t.called) ? t.called.map(String) : [], amd: Array.isArray(t.amd) ? t.amd.map(String) : [], id: `${String(t.start ?? n)}-${String(t.caller ?? '')}-${n}` };
  });
}

/** A transmission matches a station filter when it called or was called by it. */
export function txMatches(t: TxRow, station: string): boolean {
  const f = station.trim().toUpperCase();
  if (!f) return true;
  return String(t.caller ?? '').toUpperCase().includes(f) || (t.called ?? []).some((c) => c.toUpperCase().includes(f));
}

export function Calls() {
  const { api, dispatch, state, say } = useFrame();
  const read = useCallback(() => api.word_feed({ limit: CALLS_LIMIT }), [api]);
  const { reply, last, load } = usePolled(read, CALLS_POLL_MS);
  const [station, setStation] = useRemembered('calls.station', '');
  const [sel, setSel] = useState(-1);
  const [detail, setDetail] = useState(false);
  const [filtering, setFiltering] = useState(false);

  const shown = reply?.ok ? reply : last;
  const rows = txRows(shown).filter((t) => txMatches(t, station));
  const cur = sel >= 0 ? rows[sel] : undefined;
  useEffect(() => {
    if (sel >= rows.length) setSel(rows.length ? rows.length - 1 : -1);
  }, [rows.length, sel]);

  const served = !notServed(reply);
  const actions: Action[] = filtering
    ? [{ ...keyed('radio-CALLS', 'done'), closesBox: true, run: () => setFiltering(false) }]
    : [
      { ...keyed('radio-CALLS', 'details'), run: () => (cur ? setDetail(!detail) : say(t('radio.pick-tx'), true)) },
      { ...keyed('radio-CALLS', 'stations'), run: () => dispatch({ type: 'open', screen: 'HEARD' }) },
      { ...keyed('radio-CALLS', 'filter'), run: () => setFiltering(true) },
      ...(station ? [{ ...keyed('radio-CALLS', 'all'), run: () => setStation('') } as Action] : []),
      { ...keyed('radio-CALLS', 'again'), run: () => void readAgain(say, t('radio.again.calls'), [load()]) },
      { ...keyed('radio-CALLS', 'back'), run: () => dispatch({ type: 'back' }) },
      ...moveActions(sel, rows.length, setSel),
    ];
  useActions(actions);

  const now = Date.now() / 1000;
  const inc = incomingCall(shown);
  const store = storeLine(shown);
  const absent = shown ? missing(shown) : null;
  const lh = shown?.last_hour && typeof shown.last_hour === 'object' ? (shown.last_hour as Record<string, unknown>) : null;
  const cols: Column<TxRow>[] = [
    { head: t('calls-list.head.time'), cell: (x) => <>{clockText(x.end)}{x.open ? t('calls-list.on-air') : ''}</> },
    { head: t('calls-list.head.channel'), cell: (x) => channelText(x.channel) },
    { head: t('calls-list.head.caller'), cell: (x) => String(x.caller || '-') },
    { head: t('calls-list.head.called'), cell: (x) => (x.called?.length ? x.called.join(' ') : '-') },
    { head: t('calls-list.head.kind'), cell: (x) => kindWord(String(x.kind)) ?? String(x.kind ?? '-') },
    { head: t('calls-list.head.sinad'), cell: (x) => sinadText(x.sinad), right: true },
    { head: t('calls-list.head.141b'), cell: (x) => signalScoreText(x.signal_sinad_score), right: true },
    { head: t('calls-list.head.words'), cell: (x) => (x.gaps ? t('calls-list.words.lost', { words: String(x.words ?? '-'), n: x.gaps }) : String(x.words ?? '-')), right: true },
    { head: t('calls-list.head.amd'), cell: (x) => (x.amd?.length ? x.amd.join(' / ') : '') },
  ];

  return (
    <section className={state.link === 'up' && (reply === null || reply.ok) ? css.screen : `${css.screen} ${css.stale}`} data-testid="screen-CALLS">
      <h1 data-testid="calls-title" className={css.h1} {...tt('calls-title')} />
      {store && <p className={css.errorText} data-testid="calls-store">{store}</p>}
      {!served && <p className={css.errorText} data-testid="calls-not-served">{notServedText()}</p>}
      {reply && !reply.ok && served && <p data-testid="calls-error" className={css.errorText} {...tt('calls-error', { why: hidePaths(reply.error ?? noReply()) })} />}
      {inc && (
        <p className={`${css.panelTitle} ${css.tNew}`} data-testid="calls-incoming" {...tt('calls-incoming', { caller: inc.caller, called: inc.called.join(' ') || t('calls-incoming.this-station'), channel: channelText(inc.channel), quality: signalQualityText(inc.sinad, inc.score), ago: agoText(now - inc.end) })} />
      )}
      {shown?.ok && shown.own_address_file === false && <p className={css.dim} data-testid="calls-no-own" {...tt('calls-no-own')} />}
      {absent && <p className={css.dim} data-testid="calls-absent" {...tt('calls-absent', { why: absent })} />}
      {(filtering || station) && (
        <p>
          <label data-testid="calls-station-label" className={css.fieldLabel} htmlFor="calls-station" {...tt('calls-station-label')} />
          <input id="calls-station" className={css.input} style={{ width: '16ch' }} data-testid="calls-filter" value={station} autoFocus={filtering}
            spellCheck={false} autoComplete="off" onChange={(e) => setStation(e.target.value.toUpperCase())}
            onKeyDown={(e) => e.key === 'Enter' && (e.preventDefault(), setFiltering(false), (e.currentTarget as HTMLInputElement).blur())} />
          {station && <span data-testid="calls-showing" className={css.dim} {...tt('calls-showing', { station })} />}
        </p>
      )}
      <MsgList rows={rows} columns={cols} sel={sel} onSelect={setSel} onOpen={(n) => { setSel(n); setDetail(true); }} testid="calls-list"
        empty={shown?.ok ? (station ? t('calls-list.empty.station', { station }) : t('calls-list.empty')) : t('radio.reading')} />
      {detail && cur && (
        <div className={css.panel} data-testid="calls-detail">
          <div data-testid="calls-detail-title" className={css.panelTitle} {...tt('calls-detail-title', { kind: kindWord(String(cur.kind)) ?? String(cur.kind), caller: String(cur.caller || '?') })} />
          <div data-testid="calls-detail-time" {...tt(cur.open ? 'calls-detail-time.open' : 'calls-detail-time', { start: clockText(cur.start), end: clockText(cur.end), channel: channelText(cur.channel) })} />
          <div data-testid="calls-detail-called" {...tt(cur.gaps ? 'calls-detail-called.gaps' : 'calls-detail-called', { called: cur.called?.length ? cur.called.join(', ') : t('calls-detail-called.none'), quality: signalQualityText(cur.sinad, cur.signal_sinad_score), words: String(cur.words ?? 0), gaps: cur.gaps ?? 0 })} />
          {cur.amd?.length ? <div data-testid="calls-detail-amd" {...tt('calls-detail-amd', { amd: cur.amd.join(' / ') })} /> : null}
        </div>
      )}
      {lh && <p className={css.dim} data-testid="calls-hour" {...tt(lh.partial === true ? 'calls-hour.partial' : 'calls-hour', { words: String(lh.words ?? 0), gaps: String(lh.gaps ?? 0), local: String(lh.local ?? 0) })} />}
    </section>
  );
}
