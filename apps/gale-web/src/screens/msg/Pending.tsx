// MSG-PENDING, Needs action (spec gale-term-mm-bbs-screens.md v1.2 section 3; gale-term
// pending_key as built). A Station screen (spec section 8: v1.1 leaves it out of the Operate
// list). Two lists stacked: messages not yet processed, and messages that failed formatting.
// Tab moves between them. X (all done) and D (discard all) are protected questions.

import { useCallback, useEffect, useRef, useState } from 'react';
import { useActions, useFrame, type Action } from '../../state/context';
import { t, tt } from '../../sheet';
import { PENDING_KEYS } from './keys';
import { dash, errText } from './text';
import { readAgain } from '../../frame/read-again';
import css from '../../frame/frame.module.css';
import { askMarkAll } from './acts';
import { moveActions, refreshKey, selectionGone, undoAction } from './common';
import { doMark, type Undo } from './direct';
import { idCell, MsgList, partyCell, useRemembered, type Column } from './MsgList';
import { INBOX_COLUMNS } from './Inbox';
import { dtgText, LIST_LIMIT, rowsOf, type ErrorRow, type MsgRow } from './rows';

const ERROR_COLUMNS: Column<ErrorRow>[] = [
  { get head() { return t('msg-col-record'); }, cell: (m, n) => String(m.record ?? n + 1), right: true },
  { get head() { return t('msg-col-dtg'); }, cell: (m) => dtgText(m) },
  { get head() { return t('msg-col-from'); }, cell: (m) => partyCell(m, 'from') },
  { get head() { return t('msg-col-id'); }, cell: (m) => idCell(m) },
  { get head() { return t('msg-col-errors'); }, cell: (m) => (Array.isArray(m.errors) ? m.errors.join('; ') : String(m.errors ?? '')) },
];

export function Pending() {
  const { api, ask, dispatch, state, say } = useFrame();
  const [focus, setFocus] = useRemembered<0 | 1>('pending.focus', 0);
  // B1: each list's selection is a message id, made only by the operator (see Inbox.tsx).
  const [selIds, setSelIds] = useRemembered<[string | null, string | null]>('pending.sel', [null, null]);
  const [pending, setPending] = useState<MsgRow[] | null>(null);
  const [errors, setErrors] = useState<ErrorRow[]>([]);
  const [counts, setCounts] = useState<[number, number]>([0, 0]);
  const [last, setLast] = useState('');
  const [error, setError] = useState('');
  const live = useRef(true);
  const [undo, setUndo] = useState<Undo | null>(null);
  const took = (p: Promise<Undo | null>) => void p.then((u) => live.current && setUndo(u));

  const load = useCallback(async () => {
    const r = await api.pending({ limit: LIST_LIMIT });
    if (!live.current) return r;
    if (!r.ok) {
      setError(t('pending-error', { error: errText(r) }));
      setPending((p) => p ?? []);
      return r;
    }
    setError('');
    const p = rowsOf<MsgRow>(r, 'pending');
    const e = rowsOf<ErrorRow>(r, 'errors');
    setPending(p);
    setErrors(e);
    setCounts([Number(r.pending_count ?? p.length), Number(r.errors_count ?? e.length)]);
    setLast(String(r.last_processed ?? ''));
    return r;
  }, [api]);

  const key = refreshKey(state);
  useEffect(() => {
    live.current = true;
    void load();
    return () => {
      live.current = false;
    };
  }, [load, key]);

  const lists: [MsgRow[], ErrorRow[]] = [pending ?? [], errors];
  const n = lists[focus].length;
  const idx = (f: 0 | 1) => (selIds[f] === null ? -1 : (lists[f] as { id: string }[]).findIndex((x) => x.id === selIds[f]));
  const sel = idx(focus);
  const cur = sel >= 0 ? lists[focus][sel] : undefined;
  const pick = (f: 0 | 1, id: string | null) => setSelIds(f === 0 ? [id, selIds[1]] : [selIds[0], id]);
  const select = (i: number, f: 0 | 1 = focus) => pick(f, lists[f][i]?.id ?? null);
  useEffect(() => {
    if (pending === null) return;
    const gone: [string | null, string | null] = [
      selectionGone(selIds[0], lists[0]) ? null : selIds[0],
      selectionGone(selIds[1], lists[1]) ? null : selIds[1],
    ];
    if (gone[0] !== selIds[0] || gone[1] !== selIds[1]) setSelIds(gone);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pending, errors, selIds]);
  const after = () => void load();
  const open = (f: 0 | 1, i: number) => {
    const x = lists[f][i];
    if (x) dispatch({ type: 'open', screen: 'MSG-VIEW', msg: x.id });
  };
  const none = () => say(t('pending-pick-first'), true);

  const actions: Action[] = [
    { ...PENDING_KEYS.read, run: () => (cur ? open(focus, sel) : none()) },
    ...(focus === 0 ? [
      { ...PENDING_KEYS.done, run: (k) => (cur ? took(doMark(api, k, cur, 'processed', say, after)) : none()) },
      { ...PENDING_KEYS.allDone, run: () => askMarkAll(ask, api, 'pending', after) },
    ] : [
      { ...PENDING_KEYS.discard, run: (k) => (cur ? took(doMark(api, k, cur, 'discarded', say, after)) : none()) },
      { ...PENDING_KEYS.discardAll, run: () => askMarkAll(ask, api, 'errors', after) },
    ]) as Action[],
    { ...PENDING_KEYS.otherList, run: () => setFocus(focus === 0 ? 1 : 0) },
    undoAction(undo, setUndo, say),
    { ...PENDING_KEYS.readAgain, run: () => void readAgain(say, t('pending-read-again.what'), [load()]) },
    { ...PENDING_KEYS.back, run: () => dispatch({ type: 'back' }) },
    ...moveActions(sel, n, (i) => select(i)),
  ];
  useActions(actions);

  const head = (f: 0 | 1, words: string) => (
    <div className={focus === f ? `${css.listHead} ${css.listHeadOn}` : css.listHead} data-testid={`list-head-${f}`}
      onClick={() => setFocus(f)}>{words}</div>
  );

  return (
    <section className={state.link === 'up' ? css.screen : `${css.screen} ${css.stale}`} data-testid="screen-MSG-PENDING">
      <h1 data-testid="pending-title" className={css.h1} {...tt('pending-title')} />
      <div className={css.bar} data-testid="pending-counts">
        <span data-text-id="pending-counts-needs-action" data-testid="pending-counts-needs-action">{t('pending-counts-needs-action')} <b>{counts[0]}</b></span>
        <span data-text-id="pending-counts-format-errors" data-testid="pending-counts-format-errors">{t('pending-counts-format-errors')} <b>{counts[1]}</b></span>
        <span data-testid="pending-counts-last-done" {...tt('pending-counts-last-done', { last: last || dash() })} />
      </div>
      {error && <p className={css.errorText} data-testid="list-error" data-text-id="pending-error">{error}</p>}
      {pending === null ? <p data-testid="pending-reading" className={css.dim} {...tt('msg.reading')} /> : (
        <>
          {head(0, t('pending-list-head-0'))}
          <MsgList testid="pending" rows={lists[0]} columns={INBOX_COLUMNS} sel={idx(0)} active={focus === 0}
            onSelect={(i) => { setFocus(0); pick(0, lists[0][i]?.id ?? null); }} onOpen={(i) => open(0, i)} empty={t('pending-empty')} />
          {head(1, t('pending-list-head-1'))}
          <MsgList testid="errors" rows={lists[1]} columns={ERROR_COLUMNS} sel={idx(1)} active={focus === 1}
            onSelect={(i) => { setFocus(1); pick(1, lists[1][i]?.id ?? null); }} onOpen={(i) => open(1, i)} empty={t('pending-empty-errors')} />
        </>
      )}
    </section>
  );
}
