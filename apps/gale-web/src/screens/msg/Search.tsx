// MSG-SEARCH, Find a message (spec gale-term-mm-bbs-screens.md v1.2 section 3; gale-term
// search_key as built; docs/api.md search). A Station screen (spec section 8: search filters
// sit under the Station layer). Read-only: `search` writes nothing (calls.ts W2_READS).
//
// The fields are the spec's: sender, serial, DTG and recipient (% is a wildcard), type (a comma
// list), the four filter boxes, and the advanced expression the core parses itself. Ctrl+Enter,
// or Enter in a field, asks the core; the results are the in-box columns, and the line under
// them is the core's own effective filter. A bad expression comes back in the core's words,
// with the character where it went wrong. The selection is the operator's, by message id
// (W1 B1), and the last search is asked again when the screen comes back (Esc from MSG-VIEW).

import { useCallback, useEffect, useRef, useState } from 'react';
import { useActions, useFrame, type Action } from '../../state/context';
import { t, tt } from '../../sheet';
import { SEARCH_KEYS } from './keys';
import { errText } from './text';
import css from '../../frame/frame.module.css';
import { moveActions, selectionGone } from './common';
import { INBOX_COLUMNS } from './Inbox';
import { MsgList, useRemembered } from './MsgList';
import { rowsOf, type MsgRow } from './rows';

/** Rows one search asks for (gale-term MSG_LIST_N; the core allows 1 to 5000). */
export const SEARCH_LIMIT = 200;

/** The search fields; each label and help is the sheet's, read when drawn (s-<key>, s-<key>.help). */
export const SEARCH_FIELDS = [
  { key: 'sender', get label() { return t('s-sender'); }, get help() { return t('s-sender.help'); } },
  { key: 'serial', get label() { return t('s-serial'); }, get help() { return t('s-serial.help'); } },
  { key: 'dtg', get label() { return t('s-dtg'); }, get help() { return t('s-dtg.help'); } },
  { key: 'recipient', get label() { return t('s-recipient'); }, get help() { return t('s-recipient.help'); } },
  { key: 'types', get label() { return t('s-types'); }, get help() { return t('s-types.help'); } },
] as const;
export type SearchKey = (typeof SEARCH_FIELDS)[number]['key'];

/** The filter boxes, in the spec's order. With none ticked, the core leaves discarded ones out. */
export const SEARCH_FILTERS = [
  { key: 'delivered', get label() { return t('s-f-delivered'); } },
  { key: 'unprocessed', get label() { return t('s-f-unprocessed'); } },
  { key: 'processed', get label() { return t('s-f-processed'); } },
  { key: 'discarded', get label() { return t('s-f-discarded'); } },
] as const;

export interface SearchForm {
  vals: Record<SearchKey, string>;
  filters: string[];
  expr: string;
}

export const EMPTY_SEARCH: SearchForm = { vals: { sender: '', serial: '', dtg: '', recipient: '', types: '' }, filters: [], expr: '' };

/** The search call's fields: only what was filled in, filters in the spec's order. */
export function searchRequest(f: SearchForm) {
  const v = (k: SearchKey) => f.vals[k].trim() || undefined;
  const filters = SEARCH_FILTERS.map((x) => x.key).filter((k) => f.filters.includes(k)).join(',');
  return {
    sender: v('sender'), serial: v('serial'), dtg: v('dtg'), recipient: v('recipient'), types: v('types'),
    filters: filters || undefined, expr: f.expr.trim() || undefined, limit: SEARCH_LIMIT,
  };
}

export function Search() {
  const { api, dispatch, state, say, runKey } = useFrame();
  const [form, setForm] = useRemembered<SearchForm>('search.form', EMPTY_SEARCH);
  /** The form as last asked: asked again when the screen comes back. */
  const [asked, setAsked] = useRemembered<SearchForm | null>('search.asked', null);
  const [selId, setSelId] = useRemembered<string | null>('search.sel', null);
  const [rows, setRows] = useState<MsgRow[] | null>(null);
  const [effective, setEffective] = useState('');
  const [more, setMore] = useState(false);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const live = useRef(true);
  const first = useRef<HTMLInputElement>(null);

  const run = useCallback(async (f: SearchForm) => {
    setBusy(true);
    const r = await api.search(searchRequest(f));
    if (!live.current) return;
    setBusy(false);
    setAsked(f);
    if (!r.ok) {
      setRows([]);
      setMore(false);
      setEffective('');
      setError(errText(r));
      say(t('search-not-searched', { error: errText(r) }), true);
      return;
    }
    setError('');
    const got = rowsOf<MsgRow>(r, 'messages');
    setRows(got);
    setMore(r.more === true);
    setEffective(String(r.filter ?? ''));
    say(got.length ? t(r.more === true ? 'search-found-more' : 'search-found', { n: got.length }) : t('search-nothing-found'));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [api, say]);

  useEffect(() => {
    live.current = true;
    // No cursor in a field on open: the letter keys work at once, and / puts it there.
    if (asked) void run(asked);
    return () => {
      live.current = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [run]);

  const shown = rows ?? [];
  const sel = selId === null ? -1 : shown.findIndex((m) => m.id === selId);
  const cur = sel >= 0 ? shown[sel] : undefined;
  const select = (i: number) => setSelId(shown[i]?.id ?? null);
  useEffect(() => {
    if (rows !== null && selectionGone(selId, shown)) setSelId(null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [rows, selId]);
  const open = (i: number) => {
    const x = shown[i];
    if (x) dispatch({ type: 'open', screen: 'MSG-VIEW', msg: x.id });
  };

  const actions: Action[] = [
    { ...SEARCH_KEYS.search, run: () => void run(form) },
    { ...SEARCH_KEYS.read, run: () => (cur ? open(sel) : say(t('msg.pick-first'), true)) },
    { ...SEARCH_KEYS.fields, run: () => first.current?.focus() },
    { ...SEARCH_KEYS.newSearch, run: () => { setForm(EMPTY_SEARCH); first.current?.focus(); } },
    { ...SEARCH_KEYS.back, run: () => dispatch({ type: 'back' }) },
    ...moveActions(sel, shown.length, select),
  ];
  useActions(actions);

  const hover = (help: string | null) => dispatch({ type: 'hover', help });
  const enterSearches = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.ctrlKey && !e.altKey && !e.metaKey) {
      e.preventDefault();
      runKey(SEARCH_KEYS.search.key);
    }
  };

  return (
    <section className={state.link === 'up' ? css.screen : `${css.screen} ${css.stale}`} data-testid="screen-MSG-SEARCH">
      <h1 data-testid="search-title" className={css.h1} {...tt('search-title')} />
      <div className={css.form} data-testid="search-form">
        {SEARCH_FIELDS.map((f, i) => (
          <label key={f.key} style={{ display: 'contents' }}>
            <span data-testid="search-field-label" className={css.fieldLabel}>{f.label}</span>
            <input ref={i === 0 ? first : undefined} className={css.input} style={{ width: '30ch' }} data-testid={`s-${f.key}`} aria-label={f.label} name={f.key} value={form.vals[f.key]}
              spellCheck={false} autoComplete="off" onChange={(e) => setForm({ ...form, vals: { ...form.vals, [f.key]: e.target.value } })}
              onKeyDown={enterSearches} onFocus={() => hover(t('search-field-help', { label: f.label, help: f.help }))} onBlur={() => hover(null)} />
          </label>
        ))}
        <span data-testid="search-show-label" className={css.fieldLabel} {...tt('search-show-label')} />
        <div className={css.bar} style={{ margin: 0 }}>
          {SEARCH_FILTERS.map((f) => (
            <label data-testid="search-filter-chip" key={f.key} className={form.filters.includes(f.key) ? `${css.chip} ${css.chipOn}` : css.chip}>
              <input type="checkbox" data-testid={`s-f-${f.key}`} aria-label={t('search-filter-aria', { label: f.label })} name={`show-${f.key}`} checked={form.filters.includes(f.key)} onKeyDown={enterSearches}
                onChange={(e) => setForm({ ...form, filters: e.target.checked ? [...form.filters, f.key] : form.filters.filter((x) => x !== f.key) })}
                onFocus={() => hover(t('search-filter-help', { label: f.label }))} onBlur={() => hover(null)} />
              {' '}{f.label}
            </label>
          ))}
        </div>
        <label style={{ display: 'contents' }}>
          <span data-testid="search-advanced-label" className={css.fieldLabel} {...tt('s-expr')} />
          <input className={css.input} style={{ width: '60ch' }} data-testid="s-expr" aria-label={t('s-expr.aria-label')} name="expr" value={form.expr} spellCheck={false} autoComplete="off"
            onChange={(e) => setForm({ ...form, expr: e.target.value })} onKeyDown={enterSearches}
            onFocus={() => hover(t('s-expr.help'))}
            onBlur={() => hover(null)} />
        </label>
      </div>
      {error && <p className={css.errorText} data-testid="search-error" data-text-id="core">{error}</p>}
      {busy && <p data-testid="search-asking" className={css.dim} {...tt('msg.asking')} />}
      {rows !== null && (
        <>
          <MsgList testid="search" rows={shown} columns={INBOX_COLUMNS} sel={sel} onSelect={select} onOpen={open} empty={error ? t('search-empty-error') : t('search-nothing-found')} />
          {effective && (
            <p className={css.dim} data-testid="search-filter" {...tt('search-filter', { effective, more: more ? t('search-filter.more', { n: shown.length }) : '' })} />
          )}
        </>
      )}
    </section>
  );
}
