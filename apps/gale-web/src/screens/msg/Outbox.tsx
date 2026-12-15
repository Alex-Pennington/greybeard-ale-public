// MSG-OUTBOX, Waiting to send (spec gale-term-mm-bbs-screens.md v1.2 section 3; gale-term
// outbox_op as built). Traffic out from `list` dir out, newest first, with its place in the
// sending order from `queue`. Hold and cancel ask one question; release and requeue put it back
// on the air, so they are traffic: the pinned route, never in training, asked again after the y.

import { OUTBOX_KEYS, rowState } from './keys';
import { useCallback, useEffect, useRef, useState } from 'react';
import { useActions, useFrame, type Action, type Keypress } from '../../state/context';
import { t, tt } from '../../sheet';
import css from '../../frame/frame.module.css';
import { askCancel, askKeyWritten, askRelease, askRequeue } from './acts';
import { CANCEL_FROM, HOLD_FROM, RELEASE_FROM, REQUEUE_FROM } from '../../core/outbox-states';
import { doExport, doHold } from './direct';
import { moveActions, refreshKey, selectionGone } from './common';
import { MsgList, useRemembered, type Column } from './MsgList';
import { dash, errText, unknown } from './text';
import { ackMark, arrivedOn, deliveryMark, deliveryStateText, dtgText, filterRows, LIST_LIMIT, outStateHelp, outStateText, pageLimit, precText, receiptMark, receiptText, rowsOf, type MsgRow } from './rows';

/**
 * The header's counts. Waiting counts what the status strip's "waiting" counts: queued, and
 * written but not keyed yet (status written, 18d33ed); the written part is named beside it, as
 * the list names those rows "Waiting for the key" (walk defect 5).
 */
export function outboxCounts(st: { queued?: number; written?: number; held?: number; failed?: number; unacked?: number; unacked_not_receipted?: number; receipted?: number } | null | undefined): string {
  const n = (v: unknown) => (typeof v === 'number' ? v : 0);
  const w = n(st?.written);
  const noAck = typeof st?.unacked_not_receipted === 'number' ? st.unacked_not_receipted : n(st?.unacked);
  return t('outbox-counts', {
    waiting: n(st?.queued) + w, written: w ? t('outbox-counts.written', { n: w }) : '', held: n(st?.held), failed: n(st?.failed),
    unacked: noAck ? t('outbox-counts.unacked', { n: noAck }) : '', receipted: n(st?.receipted) ? t('outbox-counts.receipted', { n: n(st?.receipted) }) : '',
  });
}

export function Outbox() {
  const { api, ask, dispatch, state, say } = useFrame();
  const [filter, setFilter] = useRemembered('outbox.filter', '');
  const [selId, setSelId] = useRemembered<string | null>('outbox.sel', null);
  const [rows, setRows] = useState<MsgRow[] | null>(null);
  const [place, setPlace] = useState<Record<string, number>>({});
  const [more, setMore] = useState(false);
  const [error, setError] = useState('');
  const lastId = useRef('');
  /** Rows held now: reading again asks for as many, so pages already read stay. */
  const held = useRef(0);
  const live = useRef(true);
  const filterRef = useRef<HTMLInputElement>(null);

  const load = useCallback(async (append = false) => {
    const [r, q] = await Promise.all([
      api.list({ dir: 'out', limit: pageLimit(append, held.current), after_id: append && lastId.current ? lastId.current : undefined }),
      api.queue(LIST_LIMIT),
    ]);
    if (!live.current) return;
    if (!r.ok) {
      setError(t('outbox-error', { error: errText(r) }));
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
    setPlace(q.ok ? Object.fromEntries(rowsOf<MsgRow>(q, 'messages').map((m, i) => [m.id, i + 1])) : {});
  }, [api]);

  // A linked transfer may finish between status polls without changing the
  // aggregate counts. Follow active rows on each successful status read.
  const active = rows?.some((m) => ['queued', 'sending'].includes(rowState(m)));
  const key = active ? state.status : refreshKey(state);
  useEffect(() => {
    live.current = true;
    void load();
    return () => {
      live.current = false;
    };
  }, [load, key, state.link]);

  const columns: Column<MsgRow>[] = [
    { head: t('msg-col-record'), cell: (m, n) => String(m.record ?? n + 1), right: true },
    { head: t('msg-col-dtg'), cell: (m) => dtgText(m) },
    { head: t('msg-col-prec'), cell: (m) => precText(m.prec) },
    { head: t('msg-col-to'), cell: (m) => m.to ?? unknown() },
    { head: t('msg-col-id'), cell: (m) => m.id },
    { head: t('msg-col-next'), cell: (m) => (place[m.id] ? t('outbox-next', { n: place[m.id] }) : dash()), right: true },
    { head: t('msg-col-state'), cell: (m) => {
      const label = outStateText(m);
      // The new profile's Delivery mark says it: State is the link's state alone.
      if (arrivedOn()) return label;
      const delivery = deliveryStateText(m);
      return delivery && (String(m.core_state ?? m.state).toLowerCase() !== 'delivered' || delivery !== t('delivery-unconfirmed'))
        ? t('in-state.delivery', { workflow: label, delivery }) : label;
    } },
    // classic: one Station receipt column. The new profile: Arrived?, the three facts kept apart (E4).
    ...(arrivedOn() ? [
      { head: t('arrived-ack'), group: t('arrived-col'), mark: 'ack', cell: (m: MsgRow) => ackMark(m) },
      { head: t('arrived-delivery'), group: t('arrived-col'), mark: 'delivery', cell: (m: MsgRow) => deliveryMark(m) },
      { head: t('arrived-receipt'), group: t('arrived-col'), mark: 'receipt', cell: (m: MsgRow) => receiptMark(m) },
    ] : [{ head: t('msg-col-receipt'), cell: (m: MsgRow) => receiptText(m) }]),
  ];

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

  // A key is offered only on a message the core takes it for (#28 item 4); with nothing selected
  // each is offered and says to pick one.
  const may = (states: readonly string[]) => !m || states.includes(String(m.core_state ?? m.state ?? '').toLowerCase());
  const actions: Action[] = [
    { ...OUTBOX_KEYS.read, run: need(() => open(sel)) },
    ...(may(HOLD_FROM) ? [{ ...OUTBOX_KEYS.hold, run: need((x, k) => void doHold(api, k, x, say, after)) }] : []),
    ...(may(RELEASE_FROM) ? [{ ...OUTBOX_KEYS.release, run: need((x) => askRelease(ask, api, x, after)) }] : []),
    ...(may(CANCEL_FROM) ? [{ ...OUTBOX_KEYS.cancel, run: need((x) => askCancel(ask, api, x, after)) }] : []),
    ...(may(REQUEUE_FROM) ? [{ ...OUTBOX_KEYS.sendAgain, run: need((x) => (String(x.core_state ?? x.state ?? '').toLowerCase() === 'written' ? askKeyWritten(ask, x, after) : askRequeue(ask, api, x, after))) }] : []),
    { ...OUTBOX_KEYS.export, run: need((x, k) => void doExport(api, k, x, say)) },
    { ...OUTBOX_KEYS.new, run: () => dispatch({ type: 'open', screen: 'MSG-COMPOSE' }) },
    { ...OUTBOX_KEYS.find, run: () => filterRef.current?.focus() },
    { ...OUTBOX_KEYS.back, run: () => dispatch({ type: 'back' }) },
    ...moveActions(sel, shown.length, select, more && !filter ? () => void load(true) : undefined),
  ];
  useActions(actions);

  const st = state.status;
  return (
    <section className={state.link === 'up' ? css.screen : `${css.screen} ${css.stale}`} data-testid="screen-MSG-OUTBOX">
      <h1 data-testid="outbox-title" className={css.h1} {...tt('outbox-title')} />
      <div className={css.bar}>
        <span data-testid="outbox-counts">{outboxCounts(st)}</span>
        {st?.emcon && <span data-testid="outbox-emcon" className={css.errorText} {...tt('outbox-emcon')} />}
        <label data-text-id="outbox-find-label" data-testid="outbox-find-label">
          <b>{OUTBOX_KEYS.find.key}</b> {t('outbox-find-label')}{' '}
          <input ref={filterRef} className={css.filter} data-testid="filter" aria-label={t('outbox-filter.aria-label')} name="find" value={filter} spellCheck={false} autoComplete="off"
            onChange={(e) => setFilter(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && e.currentTarget.blur()} />
        </label>
        {more && <span data-testid="more" {...tt('msg.more')} />}
      </div>
      {error && <p className={css.errorText} data-testid="list-error" data-text-id="outbox-error">{error}</p>}
      {m && outStateHelp(m) && <p className={css.dim} data-testid="outbox-state-help" {...tt('outbox-state-help', { id: m.id, help: outStateHelp(m) })} />}
      {rows === null ? <p data-testid="outbox-reading" className={css.dim} {...tt('msg.reading')} /> : (
        <MsgList testid="outbox" rows={shown} columns={columns} sel={sel} onSelect={select} onOpen={open}
          empty={filter ? t('msg.empty-filtered') : t('outbox-empty')} />
      )}
    </section>
  );
}
