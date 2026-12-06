// BBS-GUARD, Calls we deliver for (GUARD LIST): a Station screen (gale-term-mm-bbs-screens.md
// v1.2 BBS-GUARD; gale-term guard_key as built; docs/api.md Guard list and RI alias map).
//
// Left: the guard list (this station's calls and RIs it delivers for). Right: the RI alias map
// (a collective RI and its members). Tab moves between them. a adds, Enter edits, Del removes;
// each asks one question (acts.ts). Typing is in a box in place; Enter or Ctrl+Enter there asks.
// The selection is the operator's, by call or RI, in each pane.

import { useCallback, useEffect, useRef, useState } from 'react';
import { useActions, useFrame, type Action } from '../../state/context';
import css from '../../frame/frame.module.css';
import { moveActions } from '../msg/common';
import { MsgList, useRemembered, type Column } from '../msg/MsgList';
import { askAliasDel, askAliasSet, askGuardSet } from './acts';
import { riProblem, stationOrRiProblem } from '../../core/addresses';
import { keyDef } from './keydef';
import { layoutOf, t, tt } from '../../sheet';

type Alias = { id: string; ri: string; members: string[] };
type Item = { id: string };
type Panel = { kind: 'guard'; old: string | null; text: string } | { kind: 'alias'; old: string | null; ri: string; members: string } | null;


/** The columns of each list: which, and in what order, the sheet's layout says (bbs-guard.guard-columns, .alias-columns). */
const GUARD_CELLS = [{ id: 'id', cell: (r: Item) => r.id }];
const ALIAS_CELLS = [{ id: 'ri', cell: (r: Alias) => r.ri }, { id: 'members', cell: (r: Alias) => r.members.join(', ') }];
const guardCols = (): Column<Item>[] => layoutOf('bbs-guard.guard-columns').map((c) => ({ head: t(`bbs-guard.col.${c}`), cell: GUARD_CELLS.find((x) => x.id === c)!.cell }));
const aliasCols = (): Column<Alias>[] => layoutOf('bbs-guard.alias-columns').map((c) => ({ head: t(`bbs-guard.col.${c}`), cell: ALIAS_CELLS.find((x) => x.id === c)!.cell }));

export function BbsGuard() {
  const { api, ask, dispatch, state, say, runKey } = useFrame();
  const [items, setItems] = useState<string[] | null>(null);
  const [aliases, setAliases] = useState<Alias[] | null>(null);
  const [errors, setErrors] = useState<[string, string]>(['', '']);
  const [pane, setPane] = useRemembered<0 | 1>('guard.pane', 0);
  const [selG, setSelG] = useRemembered<string | null>('guard.sel', null);
  const [selA, setSelA] = useRemembered<string | null>('alias.sel', null);
  const [panel, setPanel] = useState<Panel>(null);
  const live = useRef(true);

  const load = useCallback(async () => {
    const g = await api.guard_list();
    const a = await api.alias_list();
    if (!live.current) return;
    const gi = g.ok ? (Array.isArray(g.items) ? (g.items as unknown[]).map(String) : String(g.items ?? '').split(',')).map((x) => x.trim()).filter(Boolean) : null;
    const al = a.ok && Array.isArray(a.aliases)
      ? (a.aliases as { ri?: unknown; members?: unknown }[]).filter((x) => x && x.ri).map((x) => {
        const m = Array.isArray(x.members) ? (x.members as unknown[]).map(String) : String(x.members ?? '').split(';');
        return { id: String(x.ri), ri: String(x.ri), members: m.map((y) => y.trim()).filter(Boolean) };
      })
      : null;
    setItems(gi);
    setAliases(al);
    setErrors([g.ok ? '' : t('bbs-guard.unread-guard', { why: String(g.error ?? t('bbs.no-reply')) }), a.ok ? '' : t('bbs-guard.unread-alias', { why: String(a.error ?? t('bbs.no-reply')) })]);
  }, [api]);

  useEffect(() => {
    live.current = true;
    void load();
    return () => {
      live.current = false;
    };
  }, [load]);
  useEffect(() => {
    if (panel) document.querySelector<HTMLElement>('[data-first="1"]')?.focus();
  }, [panel?.kind, panel?.old]);

  const gRows: Item[] = (items ?? []).map((id) => ({ id }));
  const aRows: Alias[] = aliases ?? [];
  const gSel = selG === null ? -1 : gRows.findIndex((x) => x.id === selG);
  const aSel = selA === null ? -1 : aRows.findIndex((x) => x.id === selA);
  // A selection that left the list selects nothing, never a neighbour.
  useEffect(() => {
    if (items && selG !== null && gSel < 0) setSelG(null);
    if (aliases && selA !== null && aSel < 0) setSelA(null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [items, aliases]);

  const after = () => void load();
  const none = () => say(t('bbs-guard.pick-one'), true);

  const saveGuard = () => {
    if (panel?.kind !== 'guard' || items === null) return;
    const v = panel.text.trim().toUpperCase();
    const vBad = stationOrRiProblem(v);
    if (vBad) return say(vBad, true);
    if (v.endsWith('-CM')) return say(t('bbs-guard.no-cm'), true);
    if (items.includes(v) && v !== panel.old) return say(t('bbs-guard.already', { call: v }), true);
    const next = panel.old === null ? [...items, v] : items.map((x) => (x === panel.old ? v : x));
    setPanel(null);
    askGuardSet(ask, api, items, next, panel.old === null ? t('bbs-guard.what-add', { call: v }) : t('bbs-guard.what-edit', { old: panel.old, call: v }), after);
  };
  const saveAlias = () => {
    if (panel?.kind !== 'alias') return;
    const ri = panel.ri.trim().toUpperCase();
    const members = panel.members.split(/[;,\s]+/).map((x) => x.trim().toUpperCase()).filter(Boolean);
    const riBad = riProblem(ri, t('bbs-guard.noun-ri'));
    if (riBad) return say(riBad, true);
    if (!members.length) return say(t('bbs-guard.members-hint'), true);
    const mBad = members.map((m) => stationOrRiProblem(m, t('bbs-guard.noun-member'))).find(Boolean);
    if (mBad) return say(mBad, true);
    setPanel(null);
    askAliasSet(ask, api, ri, members, after);
  };

  const back: Action = { ...keyDef('bbs-guard', panel ? 'close' : 'back'), run: () => (panel ? setPanel(null) : dispatch({ type: 'back' })) };
  let actions: Action[];
  if (panel) {
    actions = [{ ...keyDef('bbs-guard', 'save'), changes: true, run: panel.kind === 'guard' ? saveGuard : saveAlias }, back];
  } else if (pane === 0) {
    const cur = gSel >= 0 ? gRows[gSel] : undefined;
    actions = [
      { ...keyDef('bbs-guard', 'g-add'), changes: true, run: () => (items === null ? say(t('bbs-guard.not-read'), true) : setPanel({ kind: 'guard', old: null, text: '' })) },
      { ...keyDef('bbs-guard', 'g-edit'), changes: true, run: () => (cur ? setPanel({ kind: 'guard', old: cur.id, text: cur.id }) : none()) },
      { ...keyDef('bbs-guard', 'g-remove'), changes: true, run: () => (cur && items ? askGuardSet(ask, api, items, items.filter((x) => x !== cur.id), t('bbs-guard.what-take-off', { call: cur.id }), after) : none()) },
      { ...keyDef('bbs-guard', 'g-tab'), run: () => setPane(1) },
      { ...keyDef('bbs-guard', 'again'), run: after },
      back,
      ...moveActions(gSel, gRows.length, (i) => setSelG(gRows[i]?.id ?? null)),
    ];
  } else {
    const cur = aSel >= 0 ? aRows[aSel] : undefined;
    actions = [
      { ...keyDef('bbs-guard', 'a-add'), changes: true, run: () => setPanel({ kind: 'alias', old: null, ri: '', members: '' }) },
      { ...keyDef('bbs-guard', 'a-edit'), changes: true, run: () => (cur ? setPanel({ kind: 'alias', old: cur.ri, ri: cur.ri, members: cur.members.join(';') }) : none()) },
      { ...keyDef('bbs-guard', 'a-remove'), changes: true, run: () => (cur ? askAliasDel(ask, api, cur.ri, after) : none()) },
      { ...keyDef('bbs-guard', 'a-tab'), run: () => setPane(0) },
      { ...keyDef('bbs-guard', 'again'), run: after },
      back,
      ...moveActions(aSel, aRows.length, (i) => setSelA(aRows[i]?.id ?? null)),
    ];
  }
  useActions(actions);

  const enterRuns = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.ctrlKey) {
      e.preventDefault();
      runKey('Ctrl+Enter');
    }
  };
  return (
    <section className={state.link === 'up' ? css.screen : `${css.screen} ${css.stale}`} data-testid="screen-BBS-GUARD">
      <h1 data-testid="guard-title" className={css.h1} {...tt('guard-title')} />
      {panel?.kind === 'guard' && (
        <div className={css.panel} data-testid="panel-guard">
          <div data-testid="panel-guard-title" className={css.panelTitle} {...(panel.old === null ? tt('panel-guard-title.add') : tt('panel-guard-title.edit', { old: panel.old }))} />
          <input data-first="1" className={css.input} style={{ width: '22ch' }} data-testid="f-guard" value={panel.text} spellCheck={false} autoComplete="off"
            onChange={(e) => setPanel({ ...panel, text: e.target.value })} onKeyDown={enterRuns} />
        </div>
      )}
      {panel?.kind === 'alias' && (
        <div className={css.panel} data-testid="panel-alias">
          <div data-testid="panel-alias-title" className={css.panelTitle} {...(panel.old === null ? tt('panel-alias-title.add') : tt('panel-alias-title.edit', { old: panel.old }))} />
          <label data-text-id="panel-alias-ri-label" data-testid="panel-alias-ri-label" className={css.fieldLabel}>{t('panel-alias-ri-label')}{' '}
            <input data-first={panel.old === null ? '1' : undefined} readOnly={panel.old !== null} className={css.input} style={{ width: '22ch' }} data-testid="f-alias-ri" value={panel.ri} spellCheck={false} autoComplete="off"
              onChange={(e) => setPanel({ ...panel, ri: e.target.value })} onKeyDown={enterRuns} />
          </label>{' '}
          <label data-text-id="panel-alias-members-label" data-testid="panel-alias-members-label" className={css.fieldLabel}>{t('panel-alias-members-label')}{' '}
            <input data-first={panel.old !== null ? '1' : undefined} className={css.input} style={{ width: '40ch' }} data-testid="f-alias-members" value={panel.members} spellCheck={false} autoComplete="off"
              onChange={(e) => setPanel({ ...panel, members: e.target.value })} onKeyDown={enterRuns} />
          </label>
        </div>
      )}
      <div style={{ display: 'grid', gridTemplateColumns: 'minmax(0, 1fr) minmax(0, 2fr)', gap: '2ch' }}>
        <div data-testid="guard-pane" data-active={pane === 0 || undefined}>
          <h2 data-testid="guard-pane-title" className={pane === 0 ? css.panelTitle : css.dim} onClick={() => setPane(0)}>{t('guard-pane-title')}{pane === 0 ? t('bbs-guard.pane-marker') : ''}</h2>
          {errors[0] && <p className={css.errorText} data-testid="guard-error">{errors[0]}</p>}
          {items === null && !errors[0] ? <p data-testid="guard-pane-reading" className={css.dim} {...tt('guard-pane-reading')} /> : (
            <MsgList testid="guard" rows={gRows} columns={guardCols()} sel={gSel} active={pane === 0}
              onSelect={(i) => { setPane(0); setSelG(gRows[i]?.id ?? null); }} onOpen={(i) => { setPane(0); setSelG(gRows[i]?.id ?? null); setPanel({ kind: 'guard', old: gRows[i].id, text: gRows[i].id }); }}
              empty={t('bbs-guard.guard-empty')} />
          )}
        </div>
        <div data-testid="alias-pane" data-active={pane === 1 || undefined}>
          <h2 data-testid="alias-pane-title" className={pane === 1 ? css.panelTitle : css.dim} onClick={() => setPane(1)}>{t('alias-pane-title')}{pane === 1 ? t('bbs-guard.pane-marker') : ''}</h2>
          {errors[1] && <p className={css.errorText} data-testid="alias-error">{errors[1]}</p>}
          {aliases === null && !errors[1] ? <p data-testid="alias-pane-reading" className={css.dim} {...tt('alias-pane-reading')} /> : (
            <MsgList testid="alias" rows={aRows} columns={aliasCols()} sel={aSel} active={pane === 1}
              onSelect={(i) => { setPane(1); setSelA(aRows[i]?.id ?? null); }} onOpen={(i) => { setPane(1); setSelA(aRows[i]?.id ?? null); setPanel({ kind: 'alias', old: aRows[i].ri, ri: aRows[i].ri, members: aRows[i].members.join(';') }); }}
              empty={t('bbs-guard.alias-empty')} />
          )}
        </div>
      </div>
    </section>
  );
}
