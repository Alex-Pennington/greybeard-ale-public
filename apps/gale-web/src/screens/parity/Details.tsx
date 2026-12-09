// DETAILS, gale-term's Details view (tools/gale_term.py, the `i` view: Clock, GPS, Health, Calls,
// LQA) on one screen, from the core: the clock, GPS and health from the frame's station_health
// read, the newest calls (word_feed) and the stations heard best (heard_stations, the LQA
// database or the word log). Both layers: it is status, and it only reads. In Station setup h, k
// and w open the full HEALTH, CALLS and HEARD screens. One key gets here: n on the start screen,
// and a click on the title bar's state word or any radio part of the status strip.
// (The key is n: I would be i, STATION, with Caps Lock on.)
// The new profile's layout `details-panels` adds, last, "what this box runs with" (BoxTable in parity/Settings.tsx), which
// classic keeps on SETTINGS: read only, from what the core serves, and it reads its own sources.

import { notFitted } from '../../frame/fit';
import { Fragment, useCallback, useState } from 'react';
import { useActions, useFrame, type Action } from '../../state/context';
import { pathless, radioState } from '../../frame/radio-state';
import css from '../../frame/frame.module.css';
import { agoText, channelText, clockText, signalQualityText, usePolled } from '../radio/common';
import { clockLine, gpsLines } from '../radio/Health';
import { txRows } from '../radio/Calls';
import { layoutOf, t, tt } from '../../sheet';
import { keyed } from '../radio/words';
import { BoxTable } from './Settings';

export const DETAILS_FEED_MS = 2000;
export const DETAILS_HEARD_MS = 10_000;
export const DETAILS_ROWS = 8;

type O = Record<string, unknown>;
const obj = (v: unknown): O | null => (v && typeof v === 'object' ? (v as O) : null);

export function Details() {
  const { api, dispatch, state } = useFrame();
  const readFeed = useCallback(() => api.word_feed({ limit: DETAILS_ROWS }), [api]);
  const readHeard = useCallback(() => api.heard_stations(DETAILS_ROWS * 4), [api]);
  const feed = usePolled(readFeed, DETAILS_FEED_MS, state.link);
  const heard = usePolled(readHeard, DETAILS_HEARD_MS, state.link);
  const station = state.layer === 'station';
  const [boxAgain, setBoxAgain] = useState(0);
  const actions: Action[] = [
    ...(station ? [
      { ...keyed('radio-DETAILS', 'health'), run: () => dispatch({ type: 'open', screen: 'HEALTH' }) },
      { ...keyed('radio-DETAILS', 'calls'), run: () => dispatch({ type: 'open', screen: 'CALLS' }) },
      { ...keyed('radio-DETAILS', 'stations'), run: () => dispatch({ type: 'open', screen: 'HEARD' }) },
    ] : []),
    { ...keyed('radio-DETAILS', 'again'), run: () => { void feed.load(); void heard.load(); setBoxAgain((n) => n + 1); } },
    { ...keyed('radio-DETAILS', 'back'), run: () => dispatch({ type: 'back' }) },
  ];
  useActions(actions);

  const h = state.radio.health;
  const rs = radioState(state.radio.scanner, h);
  const clock = obj(h?.clock);
  const hs = obj(h?.health);
  const fd = feed.reply?.ok ? feed.reply : feed.last;
  const hd = heard.reply?.ok ? heard.reply : heard.last;
  const calls = txRows(fd).slice(0, DETAILS_ROWS);
  const stations = (Array.isArray(hd?.stations) ? (hd!.stations as O[]) : [])
    .filter((s) => s && s.last_heard !== null && s.last_heard !== undefined)
    .sort((a, b) => Number(b.best_sinad ?? -99) - Number(a.best_sinad ?? -99))
    .slice(0, DETAILS_ROWS);
  const now = Math.floor(Date.now() / 1000);
  const healthText = !h ? t('radio.reading') : !h.ok ? t('details-health-value.unreadable', { why: String(h.error ?? t('radio.no-reply')) })
    : !hs || hs.available === false ? t('radio.not-available', { why: pathless(hs?.why, t('radio.no-data')) })
      : Array.isArray(hs.problems) && hs.problems.length ? t('details-health-value.problems', { state: String(hs.state ?? '?'), problems: (hs.problems as unknown[]).map(String).join('; ') }) : t('details-health-value.ok', { state: String(hs.state ?? '?') });

  return (
    <section className={state.link === 'up' ? css.screen : `${css.screen} ${css.stale}`} data-testid="screen-DETAILS">
      <h1 data-testid="details-title" className={css.h1} {...tt('details-title')} />
      {layoutOf('details-panels').map((id) => ({
        table: <Fragment key="table">
      <table className={css.shown} data-testid="details-table">
        <tbody>
          <tr data-testid="details-state"><th data-testid="details-state-label" {...tt('details-state-label')} /><td data-testid="details-state-value" {...tt('details-state-value', { word: rs.word ?? '-', why: rs.why })} /></tr>
          {notFitted(clock) === null && <tr data-testid="details-clock"><th data-testid="details-clock-label" {...tt('details-clock-label')} /><td data-testid="details-clock-value">{h?.ok ? clockLine(clock) : '-'}</td></tr>}
          {notFitted(clock) === null && notFitted(obj(clock?.gps)) === null && <tr data-testid="details-gps"><th data-testid="details-gps-label" {...tt('details-gps-label')} /><td data-testid="details-gps-value">{h?.ok ? gpsLines(obj(clock?.gps)).join('; ') : '-'}</td></tr>}
          <tr data-testid="details-health"><th data-testid="details-health-label" {...tt('details-health-label')} /><td data-testid="details-health-value">{healthText}</td></tr>
        </tbody>
      </table>
        </Fragment>,
        panes: <Fragment key="panes">
      <div className={css.panes}>
        <div className={css.panel} data-testid="details-calls">
          <div data-testid="details-calls-title" className={css.panelTitle} {...tt('details-calls-title')} />
          {calls.length === 0 && <div data-testid="details-calls-none" className={css.dim} {...(fd ? (fd.available === false ? tt('radio.not-available', { why: pathless(fd.why, t('details-calls-none.no-log')) }) : tt('details-calls-none')) : tt('radio.reading'))} />}
          {calls.map((c) => (
            <div data-testid="details-calls-line" key={c.id} {...tt('details-calls-line', { time: clockText(c.end).slice(0, 8), caller: String(c.caller || '?'), called: c.called?.length ? t('details-calls-line.called', { called: c.called.join(',') }) : '', channel: channelText(c.channel), quality: signalQualityText(c.sinad, c.signal_sinad_score) })} />
          ))}
        </div>
        <div className={css.panel} data-testid="details-lqa">
          <div data-testid="details-lqa-title" className={css.panelTitle} {...(hd?.source ? tt('details-lqa-title.source', { source: String(hd.source) }) : tt('details-lqa-title'))} />
          {stations.length === 0 && <div data-testid="details-lqa-none" className={css.dim} {...(hd ? tt('details-lqa-none') : tt('radio.reading'))} />}
          {stations.map((s) => (
            <div data-testid="details-lqa-line" key={String(s.address)}>{s.favourite === true ? '* ' : '  '}{t('details-lqa-line', { address: String(s.address), quality: signalQualityText(s.best_sinad, s.best_signal_sinad_score), channel: channelText(s.last_channel), ago: agoText(now - Number(s.last_heard)) })}</div>
          ))}
        </div>
      </div>
        </Fragment>,
        box: <BoxTable key="box" again={boxAgain} />,
      } as Record<string, React.ReactNode>)[id] ?? null)}
      <p data-testid="details-hint" className={css.dim} {...tt(station ? 'details-hint.station' : 'details-hint')} />
    </section>
  );
}
