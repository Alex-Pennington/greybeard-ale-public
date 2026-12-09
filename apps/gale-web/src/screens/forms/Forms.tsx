// FORMS: every form the core has (form_list; docs/api.md "Forms", docs/forms.md), gale-term's
// forms view (`f`). Station setup. Enter opens one in FORM-EDIT; E edits its template in place and
// R puts it back as built, each after one question (form_template_put, form_template_reset); j
// opens the keymaster choice (KEYS). First start's SETUP is not listed: it has its own screen.

import { useCallback, useEffect, useRef, useState } from 'react';
import { useActions, useFrame, type Action } from '../../state/context';
import css from '../../frame/frame.module.css';
import { MsgList, type Column } from '../msg/MsgList';
import { moveActions } from '../msg/common';
import { askTemplatePut, askTemplateReset } from './gates';
import { hidePaths } from '../../core/paths';
import { keyDef } from '../bbs/keydef';
import { layoutOf, t, tt } from '../../sheet';

export interface FormRow {
  id: string;
  title: string;
  summary: string;
  origin: string;
  order: number;
  changed: boolean;
}

/** form_list's forms, by their order, SETUP left out. */
export function formRows(r: Record<string, unknown> | null): FormRow[] {
  const v = r?.forms;
  if (!Array.isArray(v)) return [];
  return v.filter((x) => x && typeof x === 'object').map((x) => {
    const o = x as Record<string, unknown>;
    return { id: String(o.id ?? ''), title: String(o.title ?? ''), summary: String(o.summary ?? ''), origin: String(o.origin ?? ''), order: Number(o.order ?? 0), changed: o.changed === true };
  }).filter((f) => f.id && f.id !== 'SETUP').sort((a, b) => a.order - b.order || a.id.localeCompare(b.id));
}

export function Forms() {
  const { api, ask, dispatch, say, state } = useFrame();
  const [reply, setReply] = useState<Record<string, unknown> | null>(null);
  const [sel, setSel] = useState(-1);
  const [tpl, setTpl] = useState<{ form: string; text: string; origin: string } | null>(null);
  const live = useRef(true);
  const box = useRef<HTMLTextAreaElement>(null);

  const load = useCallback(async () => {
    const r = await api.form_list();
    if (live.current) setReply(r);
  }, [api]);
  useEffect(() => {
    live.current = true;
    void load();
    return () => {
      live.current = false;
    };
  }, [load]);

  const rows = formRows(reply?.ok ? reply : null);
  const cur = sel >= 0 && sel < rows.length ? rows[sel] : null;
  const pick = () => {
    if (!cur) say(t('forms.pick-form'), true);
    return cur;
  };
  const open = (i = sel) => {
    const f = i >= 0 && i < rows.length ? rows[i] : null;
    if (!f) return say(t('forms.pick-form'), true);
    dispatch({ type: 'open', screen: 'FORM-EDIT', form: f.id });
  };
  const editTemplate = async () => {
    const f = pick();
    if (!f) return;
    const r = await api.form_template_get(f.id);
    if (!live.current) return;
    if (!r.ok) return say(t('forms.template-unread', { form: f.id, why: hidePaths(r.error ?? t('bbs.no-reply')) }), true);
    setTpl({ form: f.id, text: String(r.text ?? ''), origin: String(r.origin ?? '') });
    box.current?.focus();
  };
  const putTemplate = () => {
    if (!tpl) return;
    if (!tpl.text.trim()) return say(t('forms.template-empty'), true);
    askTemplatePut(ask, api, tpl.form, tpl.text, (ok) => {
      // A successful reply closes only the version the operator confirmed.
      if (ok && live.current) setTpl((current) => current === tpl ? null : current);
      void load();
    });
  };
  const reset = () => {
    const f = pick();
    if (!f) return;
    if (f.origin === 'built in' && !f.changed) return say(t('forms.built-in', { form: f.id }));
    askTemplateReset(ask, api, f.id, () => void load());
  };

  const actions: Action[] = tpl ? [
    { ...keyDef('forms', 'keep'), changes: true, run: putTemplate },
    { ...keyDef('forms', 'close'), run: () => setTpl(null) },
  ] : [
    { ...keyDef('forms', 'fill'), run: () => open() },
    { ...keyDef('forms', 'edit'), run: () => void editTemplate() },
    { ...keyDef('forms', 'put-back'), changes: true, run: reset },
    { ...keyDef('forms', 'keymasters'), run: () => dispatch({ type: 'open', screen: 'KEYS' }) },
    { ...keyDef('forms', 'again'), run: () => void load() },
    { ...keyDef('forms', 'back'), run: () => dispatch({ type: 'back' }) },
    ...moveActions(sel, rows.length, setSel),
  ];
  useActions(actions);

  const cells = [
    { id: 'form', cell: (f: FormRow) => f.id }, { id: 'what', cell: (f: FormRow) => f.title },
    { id: 'template', cell: (f: FormRow) => (f.changed ? t('forms.changed', { origin: f.origin }) : f.origin) },
  ];
  const cols: Column<FormRow>[] = layoutOf('forms.columns').map((c) => ({ head: t(`forms.col.${c}`), cell: cells.find((x) => x.id === c)!.cell }));
  return (
    <section className={state.link === 'up' ? css.screen : `${css.screen} ${css.stale}`} data-testid="screen-FORMS">
      <h1 data-testid="forms-title" className={css.h1} {...tt('forms-title')} />
      {reply && !reply.ok && <p data-testid="forms-error" className={css.errorText} {...tt('forms-error', { why: hidePaths(reply.error ?? t('bbs.no-reply')) })} />}
      <MsgList rows={rows} columns={cols} sel={sel} onSelect={setSel} onOpen={(i) => open(i)} testid="forms-list" empty={t(reply ? 'forms.empty' : 'forms.reading')} />
      {cur && <p className={css.dim} data-testid="forms-summary" data-text-id="core">{cur.summary}</p>}
      {tpl && (
        <div className={css.panel} data-testid="tpl-panel">
          <div data-testid="tpl-panel-title" className={css.panelTitle} {...tt('tpl-panel-title', { form: tpl.form, origin: tpl.origin })} />
          <textarea ref={box} className={css.textarea} data-testid="f-template" rows={14} spellCheck={false} value={tpl.text}
            onChange={(e) => setTpl({ ...tpl, text: e.target.value })} />
        </div>
      )}
    </section>
  );
}
