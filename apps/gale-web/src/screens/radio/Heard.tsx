// HEARD, Stations heard (appliance-core 80f5721 heard_stations; gale-term's Contacts panel and
// the LQA panel in the Details view). An Operate screen. It only reads.
//
// Every station heard, the most recent first: last heard, its channel (by name), how often in the
// last day and in all, on how many channels, best SINAD. Favourites are starred with their name;
// one not heard yet is listed last. The favourites list comes with the box (favourites.txt): the
// core does not edit it (docs/api.md heard_stations), so it is not edited here either. f shows the
// favourites only; Enter opens CALLS on the picked station.

import { useCallback, useEffect, useState } from 'react';
import { useActions, useFrame, type Action } from '../../state/context';
import { readAgain } from '../../frame/read-again';
import css from '../../frame/frame.module.css';
import { MsgList, remember, useRemembered, type Column } from '../msg/MsgList';
import { moveActions } from '../msg/common';
import { channelText, heardText, missing, noReply, notServed, notServedText, signalScoreText, sinadText, storeLine, usePolled } from './common';
import { hidePaths } from '../../core/paths';
import { sheet, t, tt } from '../../sheet';
import { keyed } from './words';

export const HEARD_POLL_MS = 10_000;

export interface StationRow {
  id: string;
  address: string;
  name?: string;
  favourite?: boolean;
  last_heard?: number | null;
  last_channel?: string;
  heard_24h?: number;
  heard?: number;
  channels?: number;
  best_sinad?: number | null;
  best_signal_sinad_score?: number;
}

export function stationRows(r: Record<string, unknown> | null): StationRow[] {
  const v = r?.stations;
  if (!Array.isArray(v)) return [];
  return v.filter((x) => x && typeof x === 'object' && typeof (x as { address?: unknown }).address === 'string')
    .map((x) => ({ ...(x as Omit<StationRow, 'id'>), id: String((x as { address: string }).address) }));
}

/** Where the list came from, in words (the sheet's heard-source.<source>); undefined for a source it has none for. */
export const sourceWord = (source: string): string | undefined => {
  const tag = `heard-source.${source.replace(/ /g, '-')}`;
  return Object.hasOwn(sheet().text, tag) ? t(tag) : undefined;
};

export function Heard() {
  const { api, dispatch, state, say } = useFrame();
  const read = useCallback(() => api.heard_stations(), [api]);
  const { reply, last, load } = usePolled(read, HEARD_POLL_MS);
  const [favOnly, setFavOnly] = useRemembered('heard.fav', false);
  const [sel, setSel] = useState(-1);

  const shown = reply?.ok ? reply : last;
  const rows = stationRows(shown).filter((s) => !favOnly || s.favourite === true);
  const cur = sel >= 0 ? rows[sel] : undefined;
  useEffect(() => {
    if (sel >= rows.length) setSel(rows.length ? rows.length - 1 : -1);
  }, [rows.length, sel]);

  const open = (s: StationRow | undefined) => {
    if (!s) return say(t('radio.pick-station'), true);
    remember('calls.station', s.address);
    dispatch({ type: 'open', screen: 'CALLS' });
  };
  const served = !notServed(reply);
  const actions: Action[] = [
    { ...keyed('radio-HEARD', 'open'), run: () => open(cur) },
    { ...keyed('radio-HEARD', favOnly ? 'fav-all' : 'fav'), run: () => setFavOnly(!favOnly) },
    { ...keyed('radio-HEARD', 'again'), run: () => void readAgain(say, t('radio.again.heard'), [load()]) },
    { ...keyed('radio-HEARD', 'back'), run: () => dispatch({ type: 'back' }) },
    ...moveActions(sel, rows.length, setSel),
  ];
  useActions(actions);

  const now = Date.now() / 1000;
  const cols: Column<StationRow>[] = [
    { head: '', cell: (s) => (s.favourite ? '*' : '') },
    { head: t('heard-list.head.station'), cell: (s) => s.address },
    { head: t('heard-list.head.name'), cell: (s) => s.name || '' },
    { head: t('heard-list.head.last-heard'), cell: (s) => (s.last_heard === null || s.last_heard === undefined ? t('heard-list.never') : heardText(s.last_heard, now).text),
      title: (s) => (s.last_heard === null || s.last_heard === undefined ? undefined : heardText(s.last_heard, now).hover) },
    { head: t('heard-list.head.channel'), cell: (s) => channelText(s.last_channel) },
    { head: t('heard-list.head.last-day'), cell: (s) => String(s.heard_24h ?? 0), right: true },
    { head: t('heard-list.head.in-all'), cell: (s) => String(s.heard ?? 0), right: true },
    { head: t('heard-list.head.channels'), cell: (s) => String(s.channels ?? 0), right: true },
    { head: t('heard-list.head.best-sinad'), cell: (s) => sinadText(s.best_sinad), right: true },
    { head: t('heard-list.head.best-141b'), cell: (s) => signalScoreText(s.best_signal_sinad_score), right: true },
  ];
  const store = storeLine(shown);
  const absent = shown ? missing(shown) : null;

  return (
    <section className={state.link === 'up' && (reply === null || reply.ok) ? css.screen : `${css.screen} ${css.stale}`} data-testid="screen-HEARD">
      <h1 data-testid="heard-title" className={css.h1} {...tt('heard-title')} />
      {store && <p className={css.errorText} data-testid="heard-store">{store}</p>}
      {!served && <p className={css.errorText} data-testid="heard-not-served">{notServedText()}</p>}
      {reply && !reply.ok && served && <p data-testid="heard-error" className={css.errorText} {...tt('heard-error', { why: hidePaths(reply.error ?? noReply()) })} />}
      {absent && <p className={css.dim} data-testid="heard-absent">{absent}</p>}
      {shown?.ok && shown.source ? <p className={css.dim} data-testid="heard-source">{sourceWord(String(shown.source)) ?? String(shown.source)}{favOnly ? t('heard-source.fav') : ''}</p> : null}
      {shown?.ok && shown.favourites_file === false && <p data-testid="heard-no-favourites" className={css.dim} {...tt('heard-no-favourites')} />}
      <MsgList rows={rows} columns={cols} sel={sel} onSelect={setSel} onOpen={(n) => open(rows[n])} testid="heard-list"
        empty={shown?.ok ? t(favOnly ? 'heard-list.empty.fav' : 'heard-list.empty') : t('radio.reading')} />
      <p data-testid="heard-favourites-hint" className={css.dim} {...tt('heard-favourites-hint')} />
    </section>
  );
}
