// GUIDE (W4): `?` or F1 on any screen. Every word of a page comes from the core (docs/api.md
// Guide, docs/guide.md): gale-web draws the page's `lines`, laid out by the core, and holds no
// guide text of its own (gale-term's rule as built). Topics, Left/Right:
//  - This screen: guide_help {screen} for the screen the guide was opened from, by its core id
//    (screens.ts coreScreenId: first start is FORM-SETUP). A screen with no page of its own gets
//    the core's MAIN page, found false, and the screen says so.
//  - This message type: on MSG-COMPOSE, guide_help's `type` page for the template being written.
//  - First start: guide_start, the seven steps ticked from what the station holds. Enter opens a
//    step's page.
//  - All pages: guide_list, every screen, topic, form (FORM-) and message type (TYPE-) page.
//    Enter opens one.
// Every topic leads with the next step (guide_start `next`), and n goes there: to the screen when
// gale-web has it in this layer (the first message: New message), else to its page. 1 to 9 open
// a page's see-also pages; Esc goes back through the pages opened here, then to the screen.
// Station layer only: E edits the page shown and R puts it back as built (acts.ts, one question
// each). Form and message-type pages are made from their template and can't be edited.

import { useCallback, useEffect, useRef, useState } from 'react';
import { useActions, useFrame, type Action } from '../../state/context';
import { coreScreenId, inLayer, screenDef, screenForCore } from '../../screens';
import { FIRST_RUN } from '../../state/frame';
import { TEMPLATE as COMPOSE_TEMPLATE } from '../Compose';
import type { CoreReply } from '../../core/types';
import css from '../../frame/frame.module.css';
import { askPagePut, askPageReset, madePage } from './acts';
import { keyDef } from '../bbs/keydef';
import { layoutOf, t, tt } from '../../sheet';

export const guideNotServed = (): string => t('guide.not-served');

type TopicKey = 'screen' | 'type' | 'start' | 'contents';
interface Topic {
  key: TopicKey;
  label: string;
}

/** A page as the core gives it; only what the screen draws. */
export interface Page {
  id: string;
  title: string;
  kind: string;
  origin: string;
  see: string[];
  lines: string[];
}

export function pageOf(p: unknown): Page | null {
  if (!p || typeof p !== 'object') return null;
  const o = p as Record<string, unknown>;
  const lines = Array.isArray(o.lines) ? o.lines.map((l) => String(l).replace(/\r$/, '')) : String(o.text ?? '').split('\n');
  return {
    id: String(o.id ?? ''), title: String(o.title ?? ''), kind: String(o.kind ?? ''), origin: String(o.origin ?? ''),
    see: Array.isArray(o.see) ? o.see.map(String) : [], lines,
  };
}

/** A reply's failure in words: the guide not served at all, or the core's own reason. */
function failure(r: CoreReply): string {
  const e = String(r.error ?? t('bbs.no-reply'));
  return /^unknown (cmd|command)/i.test(e) ? guideNotServed() : t('guide.failure', { why: e });
}

interface Step {
  n: number;
  id: string;
  title: string;
  screen: string;
  how: string;
  done: boolean;
}

function stepsOf(r: CoreReply | null): Step[] {
  if (!r?.ok || !Array.isArray(r.steps)) return [];
  return (r.steps as Record<string, unknown>[]).map((s) => ({
    n: Number(s.n ?? 0), id: String(s.id ?? ''), title: String(s.title ?? ''), screen: String(s.screen ?? ''), how: String(s.how ?? ''), done: s.done === true,
  }));
}

interface Entry {
  id: string;
  title: string;
  kind: string;
  origin: string;
}

function entriesOf(r: CoreReply | null): Entry[] {
  if (!r?.ok || !Array.isArray(r.pages)) return [];
  return (r.pages as Record<string, unknown>[]).map((p) => ({ id: String(p.id ?? ''), title: String(p.title ?? ''), kind: String(p.kind ?? ''), origin: String(p.origin ?? '') }));
}

/** May this page be edited on the box? A written page (screen, topic, start), not a made one. */
export function editable(p: Page | null): boolean {
  return !!p && !!p.id && !madePage(p.id) && p.kind !== 'form' && p.kind !== 'type';
}

export function Guide() {
  const { api, ask, dispatch, state, say } = useFrame();
  const from = state.guideFor ?? 'MAIN';
  const core = coreScreenId(from, state.form);
  const type = from === 'MSG-COMPOSE' ? state.draft?.template ?? COMPOSE_TEMPLATE : '';
  const topics: Topic[] = [
    { key: 'screen', label: t('guide.topic-screen', { core }) },
    ...(type ? [{ key: 'type' as const, label: t('guide.topic-type', { type }) }] : []),
    { key: 'start', label: t('guide.topic-start') },
    { key: 'contents', label: t('guide.topic-contents') },
  ];
  const [ti, setTi] = useState(() => (from === FIRST_RUN ? topics.findIndex((x) => x.key === 'start') : 0));
  const topic = topics[Math.min(ti, topics.length - 1)].key;
  const [help, setHelp] = useState<CoreReply | null>(null);
  const [start, setStart] = useState<CoreReply | null>(null);
  const [list, setList] = useState<CoreReply | null>(null);
  /** Pages opened here (a step, a contents entry, a see-also), newest last: Esc goes back through them. */
  const [opened, setOpened] = useState<{ id: string; reply: CoreReply | null }[]>([]);
  const [sel, setSel] = useState(0);
  const [editor, setEditor] = useState<{ id: string; text: string } | null>(null);
  const live = useRef(true);
  const pane = useRef<HTMLPreElement | null>(null);

  const loadHelp = useCallback(async () => {
    const r = await api.guide_help(type ? { screen: core, type } : { screen: core });
    if (live.current) setHelp(r);
  }, [api, core, type]);
  const loadStart = useCallback(async () => {
    const r = await api.guide_start();
    if (live.current) setStart(r);
  }, [api]);
  const loadPage = useCallback(async (id: string) => {
    const r = await api.guide_get(id);
    if (live.current) setOpened((o) => o.map((x) => (x.id === id && x.reply === null ? { id, reply: r } : x)));
  }, [api]);

  useEffect(() => {
    live.current = true;
    void loadHelp();
    void loadStart();
    return () => {
      live.current = false;
    };
  }, [loadHelp, loadStart]);

  useEffect(() => {
    if (topic === 'contents' && list === null) {
      void api.guide_list().then((r) => live.current && setList(r));
    }
  }, [api, topic, list]);

  const top = opened.at(-1) ?? null;
  // What is shown: a page opened here, or the topic's own.
  let reply: CoreReply | null = null;
  let page: Page | null = null;
  if (top) {
    reply = top.reply;
    page = reply?.ok && reply.found !== false ? pageOf(reply.page) : null;
  } else if (topic === 'screen') {
    reply = help;
    page = help?.ok ? pageOf(help.page) : null;
  } else if (topic === 'type') {
    reply = help;
    page = help?.ok ? pageOf(help.type) : null;
  } else if (topic === 'start') {
    reply = start;
    page = start?.ok ? pageOf(start.page) : null;
  } else {
    reply = list;
  }
  const steps = stepsOf(start);
  const entries = entriesOf(list);
  const listing = !top && (topic === 'start' ? steps : topic === 'contents' ? entries : null);
  const count = listing ? listing.length : 0;

  const open = (id: string) => {
    if (!id) return;
    setOpened((o) => [...o, { id, reply: null }]);
    void loadPage(id);
    setSel(0);
  };
  const reload = () => {
    if (top) {
      setOpened((o) => o.map((x, i) => (i === o.length - 1 ? { id: x.id, reply: null } : x)));
      void loadPage(top.id);
    } else if (topic === 'screen' || topic === 'type') void loadHelp();
    else if (topic === 'start') void loadStart();
  };

  // The next step (section 8: the guide tells the member what to do next).
  const nextScreen = start?.ok ? String(start.next_screen ?? '') : '';
  const nextTitle = start?.ok ? String(start.next_title ?? '') : '';
  const goScreen = screenForCore(nextScreen);
  const goNext = () => {
    if (!start?.ok || !String(start.next ?? '')) return say(t('guide.all-done'));
    if (goScreen && inLayer(screenDef(goScreen), state.layer)) return dispatch({ type: 'open', screen: goScreen });
    open(nextScreen);
  };

  const scroll = (by: 'up' | 'down' | 'pgup' | 'pgdn' | 'home' | 'end') => {
    // In a list, the arrows, Home and End pick; PgUp and PgDn scroll the page under it (the
    // walkthrough's START page), or page the list when there is none.
    if (listing && (by === 'up' || by === 'down' || by === 'home' || by === 'end' || !page)) {
      const last = Math.max(0, count - 1);
      const next = by === 'up' ? sel - 1 : by === 'down' ? sel + 1 : by === 'pgup' ? sel - 10 : by === 'pgdn' ? sel + 10 : by === 'home' ? 0 : last;
      setSel(Math.max(0, Math.min(last, next)));
      return;
    }
    const p = pane.current;
    if (!p) return;
    const line = parseFloat(getComputedStyle(p).lineHeight) || 20;
    if (by === 'home') p.scrollTop = 0;
    else if (by === 'end') p.scrollTop = p.scrollHeight;
    else p.scrollTop += (by === 'up' ? -line : by === 'down' ? line : by === 'pgup' ? -p.clientHeight : p.clientHeight);
  };
  const enter = () => {
    if (!listing || count === 0) return;
    if (topic === 'start') open(steps[sel].screen);
    else open(entries[sel].id);
  };

  const station = state.layer === 'station' && !state.setup;
  const canEdit = station && editable(page);
  const startEdit = async () => {
    if (!page) return;
    const r = await api.guide_page_get(page.id);
    if (!live.current) return;
    if (!r.ok) return say(t('guide.cant-edit', { id: page.id, why: String(r.error ?? t('bbs.no-reply')) }), true);
    setEditor({ id: page.id, text: String(r.text ?? '') });
  };

  let actions: Action[];
  if (editor) {
    actions = [
      {
        ...keyDef('guide', 'save-page'), changes: true,
        run: () => askPagePut(ask, api, editor.id, editor.text, (ok) => {
          setEditor((current) => !ok || current === editor ? null : current);
          reload();
        }),
      },
      { ...keyDef('guide', 'close-editor'), run: () => { setEditor(null); say(t('guide.editor-closed')); } },
    ];
  } else {
    actions = [
      { ...keyDef('guide', 'topic-prev'), bar: false, run: () => { setOpened([]); setSel(0); setTi((i) => (i + topics.length - 1) % topics.length); } },
      { ...keyDef('guide', 'topic-next'), bar: false, run: () => { setOpened([]); setSel(0); setTi((i) => (i + 1) % topics.length); } },
      { ...keyDef('guide', 'up'), bar: false, run: () => scroll('up') },
      { ...keyDef('guide', 'down'), bar: false, run: () => scroll('down') },
      { ...keyDef('guide', 'page-up'), bar: false, run: () => scroll('pgup') },
      { ...keyDef('guide', 'page-down'), bar: false, run: () => scroll('pgdn') },
      { ...keyDef('guide', 'top'), bar: false, run: () => scroll('home') },
      { ...keyDef('guide', 'end'), bar: false, run: () => scroll('end') },
      ...(listing ? [{ ...keyDef('guide', 'open'), run: enter }] : []),
      ...(page ? page.see.slice(0, 9).map((id, i): Action => ({ key: String(i + 1), label: id, help: t('guide.see-help', { id }), bar: false, run: () => open(id) })) : []),
      ...(start?.ok && String(start.next ?? '') ? [{ ...keyDef('guide', 'next', { title: nextTitle }), run: goNext }] : []),
      ...(canEdit ? [
        { ...keyDef('guide', 'edit'), changes: true, run: () => void startEdit() },
        { ...keyDef('guide', 'put-back'), changes: true, run: () => page && askPageReset(ask, api, page.id, reload) },
      ] : []),
      {
        ...keyDef('guide', opened.length ? 'back-page' : 'back'),
        run: () => (opened.length ? setOpened((o) => o.slice(0, -1)) : dispatch({ type: 'back' })),
      },
      ...(state.setup ? [] : [{ ...keyDef('guide', 'start'), run: () => dispatch({ type: 'main' }) }]),
    ];
  }
  useActions(actions);

  const shownFrom = from === FIRST_RUN ? t('screen-first-run') : screenDef(from).label;
  return (
    <section className={state.link === 'up' ? css.screen : `${css.screen} ${css.stale}`} data-testid="screen-guide">
      <h1 data-testid="guide-title" className={css.h1} {...tt('guide-title', { from: shownFrom })} />
      <div className={css.tabs} role="tablist">
        {topics.map((tp, i) => (
          <button type="button" key={tp.key} role="tab" aria-selected={tp.key === topic} data-testid={`guide-topic-${tp.key}`}
            className={tp.key === topic ? `${css.tab} ${css.tabOn}` : css.tab}
            onClick={() => { setOpened([]); setSel(0); setTi(i); }}>
            {tp.label}
          </button>
        ))}
      </div>
      <p data-testid="guide-next">
        {start === null ? t('guide-next.reading')
          : !start.ok ? failure(start)
            : String(start.next ?? '') ? <>{t('guide-next.label')}<b>{nextTitle}</b>{t('guide-next.screen', { screen: nextScreen })}<b {...tt('guide-next.n')} />{t('guide-next.goes')}</>
              : <>{t('guide-next.plain', { title: nextTitle || t('guide-next.done') })}</>}
      </p>
      {top && <p className={css.dim} data-testid="guide-opened" {...tt('guide-opened', { id: top.id })} />}
      {reply === null && !editor && <p data-testid="guide-reading" className={css.dim} {...tt('guide-reading')} />}
      {reply && !reply.ok && <p className={css.errorText} data-testid="guide-error">{failure(reply)}</p>}
      {reply?.ok && top && reply.found === false && <p className={css.errorText} data-testid="guide-error" {...tt('guide-error.no-page', { id: top.id })} />}
      {reply?.ok && !top && topic === 'screen' && help?.found === false && (
        <p className={css.dim} data-testid="guide-not-found" {...tt('guide-not-found.screen', { core, page: page?.id || 'MAIN' })} />
      )}
      {reply?.ok && !top && topic === 'type' && !page && <p className={css.dim} data-testid="guide-not-found" {...tt('guide-not-found.type', { type })} />}
      {editor ? (
        <div className={css.panel} data-testid="guide-editor">
          <div data-testid="guide-editor-title" className={css.panelTitle} {...tt('guide-editor-title', { id: editor.id })} />
          <textarea className={css.preview} data-testid="guide-editor-text" rows={18} cols={80} value={editor.text} autoFocus spellCheck={false}
            onChange={(e) => setEditor({ id: editor.id, text: e.target.value })} />
        </div>
      ) : (
        <>
          {listing && topic === 'start' && (
            <div className={css.listWrap} data-testid="guide-steps">
              <table className={css.list}>
                <tbody>
                  {steps.map((s, i) => (
                    <tr key={s.id} className={i === sel ? css.selRow : undefined} aria-selected={i === sel} data-testid={`guide-step-${s.id}`}
                      onClick={() => setSel(i)} onDoubleClick={() => open(s.screen)}>
                      {layoutOf('guide-steps').map((c) => <td key={c} data-testid={`guide-steps-cell-${c}`} data-text-id={c === 'done' ? (s.done ? 'guide-steps.done' : 'guide-steps.open') : undefined}>{c === 'done' ? t(s.done ? 'guide-steps.done' : 'guide-steps.open') : c === 'n' ? s.n : c === 'title' ? s.title : s.screen}</td>)}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {listing && topic === 'contents' && (
            <div className={css.listWrap} data-testid="guide-contents">
              <table className={css.list}>
                <thead><tr>{layoutOf('guide-contents').map((c) => <th key={c} data-testid={`guide-contents-head-${c}`} {...tt(`guide-contents-head-${c}`)} />)}</tr></thead>
                <tbody>
                  {entries.map((e, i) => (
                    <tr key={e.id} className={i === sel ? css.selRow : undefined} aria-selected={i === sel} data-testid={`guide-entry-${e.id}`}
                      onClick={() => setSel(i)} onDoubleClick={() => open(e.id)}>
                      {layoutOf('guide-contents').map((c) => <td key={c} data-testid={`guide-contents-cell-${c}`}>{c === 'page' ? e.id : c === 'title' ? e.title : c === 'kind' ? e.kind : e.origin}</td>)}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {page && (
            <pre className={css.pane} ref={pane} data-testid="guide-page" data-page={page.id} data-text-id="core">
              {page.lines.join('\n')}
            </pre>
          )}
          {page && page.see.length > 0 && (
            <p className={css.bar} data-testid="guide-see">
              {t('guide-see')}{' '}
              {page.see.slice(0, 9).map((id, i) => (
                <button type="button" key={id} className={css.chip} data-testid={`guide-see-${id}`} onClick={() => open(id)} {...tt('guide-see.chip', { n: i + 1, id })} />
              ))}
            </p>
          )}
          {page && canEdit && <p data-testid="guide-page-origin" className={css.dim} {...tt('guide-page-origin', { origin: page.origin || '?' })} />}
        </>
      )}
    </section>
  );
}
