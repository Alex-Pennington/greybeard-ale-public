// MSG-INBOX, Received (spec gale-term-mm-bbs-screens.md v1.2 section 3; gale-term box_key as
// built). Every message received, newest first, from `list` dir in. The toggles M, D and P ask
// again; Down on the last row asks the next page (after_id). Every change asks one question.

import { INBOX_KEYS } from './keys';
import { useStationServices } from '../radio/engineering';
import { useCallback, useEffect, useRef, useState } from 'react';
import { useActions, useFrame, type Action, type Keypress } from '../../state/context';
import { t, tt } from '../../sheet';
import css from '../../frame/frame.module.css';
import { askQslReceipt } from './acts';
import { moveActions, refreshKey, selectionGone, undoAction } from './common';
import { doExport, doMark, doQsl, type Undo } from './direct';
import { idCell, MsgList, partyCell, useRemembered, type Column } from './MsgList';
import { openReply } from './reply';
import { errText } from './text';
import { dtgText, filterRows, inStateText, isUnverified, pageLimit, precText, rowsOf, type MsgRow } from './rows';

interface Toggles {
  mine: boolean;
  hide_delivered: boolean;
  include_processed: boolean;
}

/** The in-box columns. Each head is read from the sheet when the list draws (msg-col-<name>). */
export const INBOX_COLUMNS: Column<MsgRow>[] = [
  { get head() { return t('msg-col-record'); }, cell: (m, n) => String(m.record ?? n + 1), right: true },
  { get head() { return t('msg-col-dtg'); }, cell: (m) => dtgText(m) },
  { get head() { return t('msg-col-prec'); }, cell: (m) => precText(m.prec) },
  { get head() { return t('msg-col-from'); }, cell: (m) => partyCell(m, 'from') },
  { get head() { return t('msg-col-to'); }, cell: (m) => partyCell(m, 'to') },
  { get head() { return t('msg-col-id'); }, cell: (m) => idCell(m) },
  { get head() { return t('msg-col-state'); }, cell: (m) => inStateText(m) },
];

export function Inbox() {
  const { api, ask, dispatch, state, say } = useFrame();
  const services = useStationServices();
  const [tg, setTg] = useRemembered<Toggles>('inbox.toggles', { mine: false, hide_delivered: false, include_processed: false });
  const [filter, setFilter] = useRemembered('inbox.filter', '');
  const [selId, setSelId] = useRemembered<string | null>('inbox.sel', null);
  const [rows, setRows] = useState<MsgRow[] | null>(null);
  const [more, setMore] = useState(false);
  const [error, setError] = useState('');
  const lastId = useRef('');
  /** Rows held now: reading again asks for as many, so pages already read stay. */
  const held = useRef(0);
  const live = useRef(true);
  const filterRef = useRef<HTMLInputElement>(null);
  const [undo, setUndo] = useState<Undo | null>(null);
  const took = (p: Promise<Undo | null>) => void p.then((u) => live.current && setUndo(u));

  const load = useCallback(async (append = false) => {
    const r = await api.list({ dir: 'in', ...tg, limit: pageLimit(append, held.current), after_id: append && lastId.current ? lastId.current : undefined });
    if (!live.current) return;
    if (!r.ok) {
      setError(t('inbox-error', { error: errText(r) }));
      if (!append) setRows((old) => old ?? []);
      return;
    }
    setError('');
    const got = rowsOf<MsgRow>(r, 'messages');
    setRows((old) => {
      const next = append ? [...(old ?? []), ...got.filter((g) => !(old ?? []).some((o) => o.id === g.id))] : got;
      held.current = next.length;
      return next;
    });
    setMore(r.more === true);
    if (got.length || !append) lastId.current = String(r.last_id ?? got.at(-1)?.id ?? '');
  }, [api, tg]);

  const key = refreshKey(state);
  useEffect(() => {
    live.current = true;
    void load();
    return () => {
      live.current = false;
    };
  }, [load, key]);

  const shown = filterRows(rows ?? [], filter);
  // B1: the selection is a message id, made only by the operator. Nothing is selected until
  // a key, a click or opening a message selects one; an arrival never moves it; a selected
  // message that leaves the list leaves nothing selected (selectionGone, below).
  const sel = selId === null ? -1 : shown.findIndex((m) => m.id === selId);
  const m: MsgRow | undefined = sel >= 0 ? shown[sel] : undefined;
  const select = (i: number) => setSelId(shown[i]?.id ?? null);
  useEffect(() => {
    if (rows !== null && selectionGone(selId, shown)) setSelId(null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [rows, filter, selId]);
  const after = () => void load();
  const need = (f: (m: MsgRow, k: Keypress) => void) => (k: Keypress) => (m ? f(m, k) : say(t('msg.pick-first'), true));
  const open = (i: number) => {
    const x = shown[i];
    if (x) dispatch({ type: 'open', screen: 'MSG-VIEW', msg: x.id });
  };
  const toggle = (k: keyof Toggles) => () => setTg({ ...tg, [k]: !tg[k] });

  const actions: Action[] = [
    { ...INBOX_KEYS.read, run: need(() => open(sel)) },
    { ...INBOX_KEYS.gotItQsl, run: need((x, k) => took(doQsl(api, k, x, say, after))) },
    // A modem decode takes no receipt (the core marks it QSL and sends none, with no y): K is not
    // offered on one; k marks it QSL (#28).
    ...(m && isUnverified(m) ? [] : [{ ...INBOX_KEYS.gotItReceipt, run: need((x) => askQslReceipt(ask, api, x, after)) }]),
    { ...INBOX_KEYS.doneProcessed, run: need((x, k) => took(doMark(api, k, x, 'processed', say, after))) },
    { ...INBOX_KEYS.export, run: need((x, k) => took(doExport(api, k, x, say))) },
    undoAction(undo, setUndo, say),
    { ...INBOX_KEYS.reply, run: need((x) => void openReply(api, dispatch, say, x, services)) },
    { ...INBOX_KEYS.new, run: () => dispatch({ type: 'open', screen: 'MSG-COMPOSE' }) },
    { ...INBOX_KEYS.find, run: () => filterRef.current?.focus() },
    { ...INBOX_KEYS.mineOnly, run: toggle('mine'), bar: false },
    { ...INBOX_KEYS.hideDelivered, run: toggle('hide_delivered'), bar: false },
    { ...INBOX_KEYS.showDone, run: toggle('include_processed'), bar: false },
    { ...INBOX_KEYS.back, run: () => dispatch({ type: 'back' }) },
    ...moveActions(sel, shown.length, select, more && !filter ? () => void load(true) : undefined),
  ];
  useActions(actions);

  // The chip's letter is its key (the key table's), its words and help the sheet's (toggle-<letter>).
  const chip = (k: keyof Toggles, letter: string) => (
    <button type="button" className={tg[k] ? `${css.chip} ${css.chipOn}` : css.chip} data-testid={`toggle-${letter}`} aria-pressed={tg[k]}
      onClick={toggle(k)} onMouseEnter={() => dispatch({ type: 'hover', help: t(`toggle-${letter}.help`) })} onMouseLeave={() => dispatch({ type: 'hover', help: null })}>
      <b>{letter}</b> {t(`toggle-${letter}`)}{tg[k] ? t('msg.chip-on') : ''}
    </button>
  );

  return (
    <section className={state.link === 'up' ? css.screen : `${css.screen} ${css.stale}`} data-testid="screen-MSG-INBOX">
      <h1 data-testid="inbox-title" className={css.h1} {...tt('inbox-title')} />
      <div data-testid="inbox-chips" className={css.bar}>
        {chip('mine', INBOX_KEYS.mineOnly.key)}
        {chip('hide_delivered', INBOX_KEYS.hideDelivered.key)}
        {chip('include_processed', INBOX_KEYS.showDone.key)}
        <label data-text-id="inbox-find-label" data-testid="inbox-find-label">
          <b>{INBOX_KEYS.find.key}</b> {t('inbox-find-label')}{' '}
          <input ref={filterRef} className={css.filter} data-testid="filter" aria-label={t('inbox-filter.aria-label')} name="find" value={filter} spellCheck={false} autoComplete="off"
            onChange={(e) => setFilter(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && e.currentTarget.blur()} />
        </label>
        {more && <span data-testid="more" {...tt('msg.more')} />}
      </div>
      {error && <p className={css.errorText} data-testid="list-error" data-text-id="inbox-error">{error}</p>}
      {rows === null ? <p data-testid="inbox-reading" className={css.dim} {...tt('msg.reading')} /> : (
        <MsgList testid="inbox" rows={shown} columns={INBOX_COLUMNS} sel={sel} onSelect={select} onOpen={open}
          empty={filter ? t('msg.empty-filtered') : t('inbox-empty')} />
      )}
    </section>
  );
}
