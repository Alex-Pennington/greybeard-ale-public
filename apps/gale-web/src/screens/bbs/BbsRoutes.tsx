// BBS-ROUTES, Pass traffic on (ROUTING): a Station screen (gale-term-mm-bbs-screens.md v1.2
// BBS-ROUTES; gale-term routes_key as built; docs/api.md Routing rules).
//
// Top: routing ON or OFF and the broadcast RI. The rules, in order: the first that matches wins.
// a adds a rule and Enter edits the selected one, in a panel in place; Del removes; + and - move
// it at once (u moves it back; direct.ts); R re-runs the rules over held traffic (the dry run's
// count first; the real run is traffic); o turns routing OFF at once, or ON after its protected
// question; B sets the broadcast RI. Every other change asks one question (acts.ts). This screen only edits the ordered ALE address list: the core
// hands it to greybeard-ale's link controller. Nothing here calls, links or tunes.
//
// Services (greybeard-ale roadmap #18, stage 1; the core's docs/api.md, "Services" and "Routing
// rules"): every rule has its service, and routes only traffic of that service. The core refuses a
// rule without one, and a rule with an ALE address of another service. So the rule's service is
// its ALE addresses' (their address book entries'), else the operator's pick from the services the
// core lists, as on COMPOSE (compose/service.ts). It is shown in the list, in the panel and in the
// question, and it goes in route_set as `service`. None is ever assumed.

import { keyingOf, standingByServiceText } from '../../core/scanner';
import { stationProblem } from '../../core/addresses';
import { useCallback, useEffect, useRef, useState } from 'react';
import { useActions, useFrame, type Action, type Keypress } from '../../state/context';
import css from '../../frame/frame.module.css';
import { moveActions, undoAction } from '../msg/common';
import type { Undo } from '../msg/direct';
import { doRouteMove, doRoutingOff } from './direct';
import { MsgList, useRemembered, type Column } from '../msg/MsgList';
import type { CoreReply } from '../../core/types';
import { askBroadcast, askRerun, askRouteDel, askRouteSet, askRoutingOn, type Rule } from './acts';
import { keyDef } from './keydef';
import { layoutOf, t, tt } from '../../sheet';
import { bookAddrs, choiceText, sendable, serviceChoice, servicesOf, type BookAddr, type ServiceRow } from '../compose/service';

type Shown = Rule & { id: string };
/** `service`: the operator's pick, or the service of the rule being changed; '' when none is picked. */
type Form = { id: string | null; service: string; match: string; route: string; ale: string; key: string; sched: string; compress: boolean; mark_processed: boolean };
type Panel = { kind: 'rule'; form: Form } | { kind: 'broadcast'; text: string } | null;

const yn = (v: boolean) => t(v ? 'bbs-value.yes' : 'bbs-value.no');
/** The rules list's columns, by id: what each shows. Which, and in what order, is the sheet's layout (bbs-routes.columns). */
const CELLS: Record<string, Pick<Column<Shown>, 'cell' | 'right'>> = {
  pos: { cell: (r, n) => String(r.pos ?? n + 1), right: true },
  match: { cell: (r) => r.match },
  route: { cell: (r) => r.route },
  ale: { cell: (r) => r.ale.join(', ') },
  key: { cell: (r) => r.key || t('bbs-value.none') },
  sched: { cell: (r) => r.sched || t('bbs-value.none') },
  compress: { cell: (r) => yn(r.compress) },
  processed: { cell: (r) => yn(r.mark_processed) },
};

const HHMMZ = /^([01]\d|2[0-3])[0-5]\dZ$/;

/** A rule from route_list, typed. */
function ruleOf(x: Record<string, unknown>): Shown {
  const ale = Array.isArray(x.ale) ? (x.ale as unknown[]).map(String) : String(x.ale ?? '').split(',').filter(Boolean);
  return {
    id: String(x.id), pos: Number(x.pos) || undefined, service: String(x.service ?? x.world ?? '').trim().toLowerCase(), match: String(x.match ?? ''), route: String(x.route ?? ''), ale,
    key: String(x.key ?? ''), sched: String(x.sched ?? ''), compress: x.compress === true, mark_processed: x.mark_processed !== false,
  };
}

/**
 * A rule's service, from its ALE addresses: their address book entries' (one service, or it is
 * refused), else the pick (the operator's, or the service of the rule being changed), else the one
 * service this station sends in. `text` is what the panel and the question show.
 */
export function ruleService(ale: string, picked: string, book: readonly BookAddr[] | null, services: readonly ServiceRow[]):
  { ok: true; service: string; text: string; from: 'book' | 'pick' | 'only' } | { ok: false; why: string; pick: boolean } {
  const c = serviceChoice(ale, picked, book, services);
  if (c.kind === 'mixed') return { ok: false, why: t('bbs-routes.mixed', { services: c.services.join(', ') }), pick: false };
  const notHeld = t(book === null ? 'bbs-routes.book-unread' : 'bbs-routes.not-held');
  if (c.kind === 'none') return { ok: false, why: t(c.canPick ? 'bbs-routes.none-pick' : 'bbs-routes.none-no-service', { notHeld }), pick: c.canPick };
  return { ok: true, service: c.service, text: choiceText(c, services, notHeld), from: c.kind };
}

/** The form checked as gale-term route_edit checks it: the rule (its service apart, ruleService), or why not. */
export function checkRule(f: Omit<Form, 'service'>, keys: readonly string[]): { ok: true; rule: Omit<Rule, 'id' | 'pos' | 'service'> & { id?: string } } | { ok: false; why: string } {
  const match = f.match.trim().toUpperCase();
  const route = f.route.trim();
  const ale = f.ale.split(',').map((x) => x.trim().toUpperCase()).filter(Boolean);
  const key = f.key.trim().toUpperCase();
  const sched = f.sched.trim().toUpperCase();
  if (!match || !route) return { ok: false, why: t('bbs-routes.need-both') };
  if (!ale.length) return { ok: false, why: t('bbs-routes.need-ale') };
  const bad = ale.map((a) => stationProblem(a, t('bbs-routes.noun-ale'))).find(Boolean);
  if (bad) return { ok: false, why: bad };
  if (key && !keys.includes(key)) return { ok: false, why: t('bbs-routes.bad-key', { key }) };
  if (sched && sched !== 'NONE' && !HHMMZ.test(sched)) return { ok: false, why: t('bbs-routes.bad-sched') };
  return {
    ok: true,
    rule: { ...(f.id !== null ? { id: f.id } : {}), match, route, ale, key, sched: sched === 'NONE' ? '' : sched, compress: f.compress, mark_processed: f.mark_processed },
  };
}

const EMPTY: Form = { id: null, service: '', match: '', route: '', ale: '', key: '', sched: '', compress: false, mark_processed: true };

export function BbsRoutes() {
  const { api, ask, dispatch, state, say, runKey } = useFrame();
  const [list, setList] = useState<CoreReply | null>(null);
  const [rules, setRules] = useState<Shown[] | null>(null);
  const [keys, setKeys] = useState<string[]>([]);
  /** The address book (book_list): undefined until it answers, null when it can't be read. */
  const [book, setBook] = useState<BookAddr[] | null | undefined>(undefined);
  /** The services the core lists (services_list): null until it answers. */
  const [services, setServices] = useState<ServiceRow[] | null>(null);
  const [error, setError] = useState('');
  const [selId, setSelId] = useRemembered<string | null>('routes.sel', null);
  const [panel, setPanel] = useState<Panel>(null);
  const [undo, setUndo] = useState<Undo | null>(null);
  const live = useRef(true);

  const load = useCallback(async () => {
    const r = await api.route_list();
    const k = await api.keys_list();
    if (!live.current) return;
    if (k.ok && Array.isArray(k.keys)) {
      setKeys([...new Set((k.keys as Record<string, unknown>[]).flatMap((x) => ['indicator', 'net', 'name'].map((f) => String(x?.[f] ?? '')).filter(Boolean)))].sort());
    }
    if (!r.ok) {
      setError(t('bbs-routes.unread', { why: String(r.error ?? t('bbs.no-reply')) }));
      setList(null);
      setRules((old) => old ?? []);
      return;
    }
    setError('');
    setList(r);
    setRules(Array.isArray(r.rules) ? (r.rules as Record<string, unknown>[]).filter((x) => x && x.id !== undefined).map(ruleOf) : []);
  }, [api]);

  useEffect(() => {
    live.current = true;
    void load();
    // The address list and the services list say which service a rule's ALE addresses belong to.
    void api.book_list().then((r) => { if (live.current) setBook(bookAddrs(r)); });
    void api.services_list().then((r) => { if (live.current) setServices(servicesOf(r)); });
    return () => {
      live.current = false;
    };
  }, [load, api]);
  useEffect(() => {
    if (panel) document.querySelector<HTMLElement>('[data-first="1"]')?.focus();
  }, [panel?.kind]);

  const shown = rules ?? [];
  const sel = selId === null ? -1 : shown.findIndex((x) => x.id === selId);
  const cur = sel >= 0 ? shown[sel] : undefined;
  const select = (i: number) => setSelId(shown[i]?.id ?? null);
  useEffect(() => {
    if (rules && selId !== null && sel < 0) setSelId(null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [rules]);

  const after = () => void load();
  const took = (p: Promise<Undo | null>) => void p.then((u) => live.current && setUndo(u));
  // + and -: at once (direct.ts); the selection follows the rule it moved, by id.
  const move = (r: Shown, dir: 'up' | 'down', k: Keypress) => took(doRouteMove(api, k, r, dir, say, () => void load()));
  const none = () => say(t('bbs-routes.pick-rule'), true);
  const routingOn = list?.routing === true;

  /** Both lists have answered: until then no service is read from them, and no rule is saved. */
  const listsRead = book !== undefined && services !== null;
  const serviceName = (sv: string) => (services ?? []).find((x) => x.service === sv)?.name ?? sv;
  const saveRule = () => {
    if (panel?.kind !== 'rule') return;
    const c = checkRule(panel.form, keys);
    if (!c.ok) return say(t('bbs-routes.not-saved', { why: c.why }), true);
    // The service, before any question: a rule is of one service, and none is ever assumed.
    if (!listsRead) return say(t('bbs-routes.loading'), true);
    const sv = ruleService(c.rule.ale.join(','), panel.form.service, book, services);
    if (!sv.ok) return say(t('bbs-routes.not-saved', { why: sv.why }), true);
    setPanel(null);
    askRouteSet(ask, api, { ...c.rule, service: sv.service }, after, sv.text);
  };
  const edit = (r: Shown) => setPanel({ kind: 'rule', form: { id: r.id, service: r.service, match: r.match, route: r.route, ale: r.ale.join(','), key: r.key, sched: r.sched, compress: r.compress, mark_processed: r.mark_processed } });

  const back: Action = { ...keyDef('bbs-routes', panel ? 'close' : 'back'), run: () => (panel ? setPanel(null) : dispatch({ type: 'back' })) };
  const actions: Action[] = panel
    ? [{ ...keyDef('bbs-routes', panel.kind === 'rule' ? 'save-rule' : 'set-it'), changes: true,
      run: panel.kind === 'rule' ? saveRule : () => { setPanel(null); askBroadcast(ask, api, panel.text, after); } }, back]
    : [
      { ...keyDef('bbs-routes', 'add'), changes: true, run: () => setPanel({ kind: 'rule', form: { ...EMPTY } }) },
      { ...keyDef('bbs-routes', 'edit'), changes: true, run: () => (cur ? edit(cur) : none()) },
      { ...keyDef('bbs-routes', 'remove'), changes: true, run: () => (cur ? askRouteDel(ask, api, cur, after) : none()) },
      { ...keyDef('bbs-routes', 'up'), changes: true,
        run: (k) => (!cur ? none() : sel === 0 ? say(t('bbs-routes.first-already')) : move(cur, 'up', k)) },
      { ...keyDef('bbs-routes', 'down'), changes: true,
        run: (k) => (!cur ? none() : sel === shown.length - 1 ? say(t('bbs-routes.last-already')) : move(cur, 'down', k)) },
      undoAction(undo, setUndo, say),
      { ...keyDef('bbs-routes', 'rerun'), changes: true, run: () => askRerun(ask, api, after) },
      { ...keyDef('bbs-routes', routingOn ? 'routing-off' : 'routing-on'), changes: true,
        run: (k) => (!list ? say(t('bbs-routes.not-read'), true) : routingOn ? void doRoutingOff(api, k, say, after) : askRoutingOn(ask, api, after)) },
      { ...keyDef('bbs-routes', 'broadcast'), changes: true, run: () => setPanel({ kind: 'broadcast', text: String(list?.broadcast_ri ?? '') }) },
      { ...keyDef('bbs-routes', 'again'), run: after },
      back,
      ...moveActions(sel, shown.length, select),
    ];
  useActions(actions);

  const enterRuns = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.ctrlKey) {
      e.preventDefault();
      runKey('Ctrl+Enter');
    }
  };
  const form = panel?.kind === 'rule' ? panel.form : null;
  // The rule's service as the panel shows it, and the pick when its ALE addresses do not say:
  // the services this station sends in, and the rule's own when it is none of them.
  const sv = form && listsRead ? ruleService(form.ale, form.service, book, services) : null;
  const picks = [...sendable(services ?? []), ...(form?.service && !sendable(services ?? []).some((x) => x.service === form.service) ? [{ service: form.service, name: serviceName(form.service) }] : [])];
  const pickShown = !!form && listsRead && picks.length > 1 && (sv?.ok ? sv.from !== 'book' : sv?.pick === true);
  const serviceText = !form ? '' : !listsRead ? t('bbs-routes.service-reading')
    : !form.ale.trim() ? t('bbs-routes.service-of-ale')
    : sv?.ok ? sv.text : sv ? t('bbs-routes.service-unknown', { why: sv.why }) : '';
  const cellOf = { ...CELLS, service: { cell: (r: Shown) => (r.service ? serviceName(r.service) : t('bbs-routes.service-none')) } } as Record<string, Pick<Column<Shown>, 'cell' | 'right'>>;
  const columns: Column<Shown>[] = layoutOf('bbs-routes.columns').map((c) => ({ head: t(`bbs-routes.col.${c}`), ...cellOf[c] }));
  const setForm = (f: Partial<Form>) => panel?.kind === 'rule' && setPanel({ kind: 'rule', form: { ...panel.form, ...f } });
  const box = (k: 'match' | 'route' | 'ale' | 'sched', width: string, first = false) => {
    const label = t(`f-rule-${k}.label`);
    const help = t(`f-rule-${k}.help`);
    return (
    <label data-testid="panel-rule-field-label" className={css.fieldLabel} key={k}>
      {label}{' '}
      <input data-first={first ? '1' : undefined} className={css.input} style={{ width }} data-testid={`f-rule-${k}`} value={form ? form[k] : ''} spellCheck={false} autoComplete="off"
        title={help} onChange={(e) => setForm({ [k]: e.target.value })} onKeyDown={enterRuns}
        onFocus={() => dispatch({ type: 'hover', help })} onBlur={() => dispatch({ type: 'hover', help: null })} />
    </label>
    );
  };
  return (
    <section className={state.link === 'up' ? css.screen : `${css.screen} ${css.stale}`} data-testid="screen-BBS-ROUTES">
      <h1 data-testid="routes-title" className={css.h1} {...tt('routes-title')} />
      <p data-text-id="routes-standing" className={css.dim} data-testid="routes-standing">{t('routes-standing')}<b>{standingByServiceText(keyingOf(state.status))}</b></p>
      <div className={css.bar} data-testid="routes-top">
        <span data-testid="routes-top-routing">{t('routes-top-routing')}<b data-testid="routes-routing" className={routingOn ? css.errorText : undefined} {...(list ? tt(routingOn ? 'bbs-value.on' : 'bbs-value.off') : tt('bbs-routes.unknown'))} />{t('routes-top-routing.key')}</span>
        <span data-testid="routes-top-broadcast-ri">{t('routes-top-broadcast-ri')}<b data-testid="routes-broadcast">{String(list?.broadcast_ri || t('bbs-value.none'))}</b>{t('routes-top-broadcast-ri.key')}</span>
        {list?.auto_send_why_not ? <span className={css.dim} data-testid="routes-why-not" {...tt('routes-why-not', { why: String(list.auto_send_why_not) })} /> : null}
      </div>
      <p data-testid="routes-hint" className={css.dim} {...tt('routes-hint')} />
      {panel?.kind === 'broadcast' && (
        <div className={css.panel} data-testid="panel-broadcast">
          <div data-testid="panel-broadcast-title" className={css.panelTitle} {...tt('panel-broadcast-title')} />
          <input data-first="1" className={css.input} style={{ width: '22ch' }} data-testid="f-broadcast" value={panel.text} spellCheck={false} autoComplete="off"
            onChange={(e) => setPanel({ kind: 'broadcast', text: e.target.value })} onKeyDown={enterRuns} />
        </div>
      )}
      {form && (
        <div className={css.panel} data-testid="panel-rule">
          <div data-testid="panel-rule-title" className={css.panelTitle} {...(form.id === null ? tt('panel-rule-title.new') : tt('panel-rule-title.edit', { id: form.id }))} />
          <div data-testid="panel-rule-match-bar" className={css.bar}>
            {box('match', '14ch', true)}
            {box('route', '14ch')}
            {box('ale', '30ch')}
          </div>
          <div data-testid="panel-rule-schedule-bar" className={css.bar}>
            <label data-text-id="panel-rule-key-label" data-testid="panel-rule-key-label" className={css.fieldLabel}>{t('panel-rule-key-label')}{' '}
              <select className={css.input} data-testid="f-rule-key" value={form.key} onChange={(e) => setForm({ key: e.target.value })} onKeyDown={enterRuns}>
                <option value="" {...tt('f-rule-key.none')} />
                {keys.map((k) => <option key={k} value={k}>{k}</option>)}
              </select>
            </label>
            {box('sched', '8ch')}
            <label data-text-id="panel-rule-compress-label" data-testid="panel-rule-compress-label" className={css.fieldLabel}><input type="checkbox" data-testid="f-rule-compress" checked={form.compress} onChange={(e) => setForm({ compress: e.target.checked })} onKeyDown={enterRuns} /> {t('panel-rule-compress-label')}</label>
            <label data-text-id="panel-rule-mark-processed-label" data-testid="panel-rule-mark-processed-label" className={css.fieldLabel}><input type="checkbox" data-testid="f-rule-proc" checked={form.mark_processed} onChange={(e) => setForm({ mark_processed: e.target.checked })} onKeyDown={enterRuns} /> {t('panel-rule-mark-processed-label')}</label>
          </div>
          <div className={css.bar}>
            <span data-testid="rule-service" {...tt('rule-service', { text: serviceText })} />
            {pickShown && (
              <label data-text-id="panel-rule-service-label" data-testid="panel-rule-service-label" className={css.fieldLabel}>{t('panel-rule-service-label')}{' '}
                <select className={css.input} data-testid="f-rule-service" value={form.service} onChange={(e) => setForm({ service: e.target.value })} onKeyDown={enterRuns}
                  title={t('f-rule-service.title')}
                  onFocus={() => dispatch({ type: 'hover', help: t('f-rule-service.help') })} onBlur={() => dispatch({ type: 'hover', help: null })}>
                  <option value="" {...tt('f-rule-service.pick')} />
                  {picks.map((x) => <option key={x.service} value={x.service}>{x.name}</option>)}
                </select>
              </label>
            )}
          </div>
        </div>
      )}
      {error && <p className={css.errorText} data-testid="list-error">{error}</p>}
      {rules === null ? <p data-testid="routes-reading" className={css.dim} {...tt('routes-reading')} /> : (
        <MsgList testid="routes" rows={shown} columns={columns} sel={sel} onSelect={select} onOpen={(i) => { select(i); edit(shown[i]); }} empty={t('bbs-routes.empty')} />
      )}
    </section>
  );
}
