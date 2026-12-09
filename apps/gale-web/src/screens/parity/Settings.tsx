// SETTINGS (station design of 2026-11-26; core asks 24 and 25): the station's settings, built
// from settings_list's rows, so a new setting needs a table row in the core and no gale-web
// release. Each row shows its group, label, value, what it may be, its class and its gate. An
// operator row is set with Enter, by its gate (screens/settings/acts.ts); a locked row is shown
// and never sent: Enter says why. n, c, b and p open SCHEDULE, CHANNELS, BOOK and STEPS. e turns radio silence
// (EMCON) on or off, each way with its own y (screens/settings/acts.ts askEmcon).
//
// The services the core lists (services_list), each with its state; `s` (or Enter on the core's
// `services` row) opens the pick: Up and Down move, Space turns the picked one off or on,
// Ctrl+Enter sets the services worked with one plain y (screens/settings/Services.tsx).
//
// The panels go in the order the sheet's layout `settings-panels` names: services, emcon, ale, find,
// table, box. Classic's order is the one the screen always had: services, radio silence, ALE answers,
// the settings table, then, read only, what this box runs with (BoxTable, below). The new profile puts
// radio silence and ALE answers first, adds the find box (`/` shows only the settings whose label holds
// what is typed, as MSG-INBOX's Find; the core's row order is kept) and moves "what this box runs with"
// to DETAILS (layout `details-panels`, where BoxTable, below, is drawn: it reads its own sources, so a
// screen that does not draw it makes none of those reads).
//
// Nothing in the box table is typed, and nothing changes. Station setup. Sources: status (route, link
// socket, cap), word_feed (word log, own-address file), heard_stations (LQA database or word log,
// favourites), station_health (`sources`, the files it read) and captures_list. Paths are shown as the
// core gives them; none carries a frequency.

import { Fragment, useCallback, useEffect, useRef, useState } from 'react';
import { hidePaths } from '../../core/paths';
import { useActions, useFrame, type Action } from '../../state/context';
import { readAgain } from '../../frame/read-again';
import { moveActions } from '../msg/common';
import { useRemembered } from '../msg/MsgList';
import { askAleFollowOnReplies, askAleAnswers, askEmcon, askReset, askServices, askSet } from '../settings/acts';
import { ServicesTable } from '../settings/Services';
import { autoServices, stationServices } from '../../core/services';

import { CallPrompt } from '../settings/Identity';
import { SettingDetail, SettingEditor, SettingTable, useSettingsList } from '../settings/parts';
import { availability, canonKey, groupLabels, grouped, settingsOf, type Setting } from '../settings/rows';
import { keyingFit, keyingWords } from '../../frame/fit';
import { MAIN_FEED_MS } from '../Main';
import { SCANNER_POLL_MS, HEALTH_POLL_MS, STATUS_POLL_MS } from '../../frame/polls';
import css from '../../frame/frame.module.css';
import { spanText, usePolled } from '../radio/common';
import { ownAddresses, ownAddressesText } from '../main/panels';
import type { CoreReply } from '../../core/types';
import { keyingOf } from '../../core/scanner';
import { layoutOf, t, textIdOf, tt } from '../../sheet';
import { keyed } from '../radio/words';

/** The controller's ALE ANSWER row from a steps reply ({ok, steps: {ale_answer}}), or null. */
export function aleAnswerRow(r: CoreReply | null): { ok?: unknown; applies?: unknown; why?: unknown } | null {
  const s = r && r.ok ? obj(r.steps) : null;
  return s ? obj(s.ale_answer) : null;
}

/** The settings rows only gale-key reads (keying_settings): the PTT line and keying by a CAT command. */
export const GALE_KEY_ROWS = ['ptt-line', 'cat-ptt'];

type O = Record<string, unknown>;
const obj = (v: unknown): O | null => (v && typeof v === 'object' ? (v as O) : null);

export const notServedByCore = (): string => t('set.not-served');

/** A settings row's label, from the sheet (set-<key>.label). */
const lbl = (key: string): string => t(`set-${key}.label`);

export interface SettingRow {
  key: string;
  label: string;
  value: string;
  /** false: the core serves nothing for it (a core ask). */
  served: boolean;
}

/** What a source line says: never its path, socket, file name or root (review B1). */
export const setWord = (): string => t('set.set');
export const notSetWord = (): string => t('set.not-set');

/** A source that is set but whose part HEALTH reads as not available (walk defect 12). */
export const setNoFile = (): string => t('set.set-no-file');

/** The station_health part a source feeds (station_view.cpp station_health), or null. */
function healthPart(h: O | null, k: string): O | null {
  if (!h) return null;
  switch (k) {
    case 'gps': return obj(obj(h.clock)?.gps);
    case 'health': return obj(h.health);
    case 'engine_status': return obj(h.engine);
    case 'scan_log': return obj(h.scanner_log);
    case 'radio': return obj(h.radio);
    case 'words': return obj(h.words_last_hour);
    default: return null;
  }
}

const ownRow = (feed: CoreReply | null): SettingRow => {
  const list = ownAddresses(feed);
  return list ? { key: 'own_addresses', label: lbl('own_addresses'), value: ownAddressesText(list), served: true } : { key: 'own_addresses', label: lbl('own_addresses'), value: notServedByCore(), served: false };
};

/** station_health's send_queue {available, why?}: the folder the core writes each burst into, said as there or not (never its path). */
function sendQueueRow(h: O | null): SettingRow {
  const q = obj(h?.send_queue);
  if (!q) return { key: 'send_queue', label: lbl('send_queue'), value: notServedByCore(), served: false };
  return { key: 'send_queue', label: lbl('send_queue'), value: q.available === true ? t('set-send_queue.there') : q.why ? t('radio.not-available', { why: hidePaths(String(q.why)) }) : t('set.not-available'), served: true };
}

/** The limits station_health's stale_after names, in the order shown; the word for each is the sheet's set-stale.<key>. */
const STALE_KEYS = ['clock_s', 'gps_s', 'health_s', 'engine_s', 'scanner_s'];

/** station_health's stale_after: the limits its stale marks are judged by, in seconds. */
function staleRow(h: O | null): SettingRow {
  const s = obj(h?.stale_after);
  if (!s) return { key: 'stale', label: lbl('stale'), value: notServedByCore(), served: false };
  const parts = STALE_KEYS.filter((k) => typeof s[k] === 'number').map((k) => t('set-stale.part', { word: t(`set-stale.${k}`), span: spanText(s[k]) }));
  return { key: 'stale', label: lbl('stale'), value: parts.join(', ') || t('set-stale.none'), served: true };
}

/** station_health's scan_plan {available, labels?, why?}: the plan the core names channels by, and how many channels it labels. */
function planLabelsRow(h: O | null): SettingRow {
  const p = obj(h?.scan_plan);
  if (!p) return { key: 'plan_labels', label: lbl('plan_labels'), value: notServedByCore(), served: false };
  return { key: 'plan_labels', label: lbl('plan_labels'), value: p.available === true ? t('set-plan_labels.count', { n: Array.isArray(p.labels) ? p.labels.length : String(p.labels ?? 0) }) : p.why ? t('radio.not-available', { why: hidePaths(String(p.why)) }) : t('set.not-available'), served: true };
}

/**
 * The data store row. The store block the radio replies carry says it is there (mounted or not). With no
 * block the store is not set, and the core's why is shown when it gives one: `store_why` beside the replies'
 * other fields, or a `why` on a store block that says it is not set (`set: false`). Never a path.
 */
export function storeRow(store: O | null, ...replies: (O | null)[]): SettingRow {
  const why = (v: unknown) => (typeof v === 'string' && v.trim() ? hidePaths(v.trim()) : '');
  if (store && store.set !== false) {
    const w = store.mounted === true ? '' : why(store.why);
    return { key: 'store', label: lbl('store'), value: store.mounted === true ? t('set-store.mounted') : w ? t('set-store.not-mounted.why', { why: w }) : t('set-store.not-mounted'), served: true };
  }
  const given = why(store?.why) || replies.map((x) => why(x?.store_why)).find(Boolean) || '';
  return { key: 'store', label: lbl('store'), value: given ? t('set-store.not-set.why', { why: given }) : notSetWord(), served: true };
}

/** The settings rows, from the core's replies; pure, for the tests. No path is ever in a value. */
export function settingRows(r: { status: O | null; feed: O | null; heard: O | null; health: O | null; captures: O | null }): SettingRow[] {
  const no = (key: string): SettingRow => ({ key, label: lbl(key), value: notServedByCore(), served: false });
  const said = (key: string, set: boolean): SettingRow => ({ key, label: lbl(key), value: set ? setWord() : notSetWord(), served: true });
  const link = obj(r.status?.link);
  const cap = obj(r.status?.cap);
  const src = obj(r.health?.sources);
  // Walk defect 12: a source is set (its path is configured) and can still have no file. The row
  // says both, from the same station_health reply HEALTH reads, so the two screens agree.
  const file = (k: string): SettingRow => {
    if (!src || src[k] === undefined) return no(k);
    const set = String(src[k] ?? '') !== '';
    const part = set ? healthPart(r.health, k) : null;
    return part && part.available === false ? { key: k, label: lbl(k), value: setNoFile(), served: true } : said(k, set);
  };
  const favs = Array.isArray(r.heard?.stations) ? (r.heard!.stations as O[]).filter((s) => s.favourite === true).length : null;
  // A `store` block on any reply means a store is set; no block and a `store_why` means it is not, and why (core 23c80d4).
  const replies = [r.health, r.feed, r.heard, r.captures];
  const store = replies.map((x) => obj(x?.store)).find((x) => x !== null) ?? null;
  const rows: SettingRow[] = [
    { key: 'station', label: lbl('station'), value: String(r.status?.station ?? '?'), served: r.status !== null },
    r.feed ? said('own_address', r.feed.own_address_file === true) : no('own_address'),
    ownRow(r.feed as CoreReply | null),
    r.heard ? said('favourites', r.heard.favourites_file === true) : no('favourites'),
    ...(favs !== null ? [{ key: 'favourite_count', label: lbl('favourite_count'), value: t('set-favourite_count.value', { n: favs }), served: true }] : []),
    { key: 'incoming', label: lbl('incoming'), value: t('set-incoming.value'), served: true },
    link ? said('control', !!link.source) : no('control'),
    r.status?.modem !== undefined ? { key: 'route', label: lbl('route'), value: String(r.status.modem || t('set-route.none')), served: true } : no('route'),
    sendQueueRow(r.health),
    { key: 'core', label: lbl('core'), value: t('set-core.value'), served: true },
    { key: 'poll', label: lbl('poll'), value: t('set-poll.value', { status: STATUS_POLL_MS / 1000, scanner: SCANNER_POLL_MS / 1000, health: HEALTH_POLL_MS / 1000, calls: MAIN_FEED_MS / 1000 }), served: true },
    staleRow(r.health),
    cap ? { key: 'cap', label: lbl('cap'), value: Number(cap.room) === -1 ? t('set-cap.none') : t('set-cap.value', { n: String(cap.per_hour) }), served: true } : no('cap'),
    r.feed ? said('words', r.feed.available !== false && !!r.feed.source) : file('words'),
    file('wwv_dir'),
    file('gps'),
    r.heard ? said('lqa', r.heard.source === 'lqa') : no('lqa'),
    file('health'),
    file('engine_status'),
    file('scan_log'),
    file('radio'),
    link ? said('plan', !!link.plan) : no('plan'),
    planLabelsRow(r.health),
    r.captures ? said('captures', r.captures.available !== false) : no('captures'),
    storeRow(store, ...replies),
  ];
  return rows;
}


export function Settings() {
  const { api, ask, dispatch, say, state } = useFrame();
  // The box table (classic) reads its own sources; g bumps this to make it read again.
  const [boxAgain, setBoxAgain] = useState(0);
  const filterRef = useRef<HTMLInputElement>(null);
  const [filter, setFilter] = useState('');
  // ALE answers, from the controller's ALE ANSWER row in steps: a grant the step made is the controller's
  // alone, so status.keying.standing never shows it (the core keeps no copy).
  const stepsRead = usePolled(useCallback(() => api.steps(), [api]), STATUS_POLL_MS, state.link);
  const list = useSettingsList(api, undefined, state.link);
  const shown = list.reply && !list.reply.ok && list.last ? list.last : list.reply;
  const avail = availability(shown, 'settings_list');
  const labels = groupLabels(shown);
  // The PTT line and keying by CAT are gale-key's: a station keyed another way (the radio table's ptt) has neither row, and says how it keys.
  const keyFit = keyingFit(state.radio.receivers, state.status);
  const all: Setting[] = grouped(settingsOf(shown), labels).flatMap((g) => g.rows).filter((r) => keyFit.viaGaleKey || !GALE_KEY_ROWS.includes(canonKey(r.key)));
  // Find: only where the sheet's panel order names it. The rows keep the core's order.
  const panelOrder = layoutOf('settings-panels');
  const canFind = panelOrder.includes('find');
  const needle = canFind ? filter.trim().toLowerCase() : '';
  const rows: Setting[] = needle ? all.filter((r) => r.label.toLowerCase().includes(needle)) : all;
  const [selKey, setSelKey] = useRemembered<string | null>('settings.sel', null);
  const sel = selKey === null ? -1 : rows.findIndex((r) => r.key === selKey);
  const [edit, setEdit] = useState<{ s: Setting; value: string } | null>(null);
  const [calls, setCalls] = useState(false);
  const sv = stationServices(state.radio.services);
  /** The services pick, while its box is open: the names to work. */
  const [want, setWant] = useState<Set<string> | null>(null);
  const [svcSel, setSvcSel] = useState(0);
  const openServices = () => {
    if (!sv.known) return say(t('settings.services-unknown', { why: sv.why }), true);
    if (!sv.list.length) return say(t('settings.no-service'), true);
    setWant(new Set(sv.list.filter((x) => x.worked).map((x) => x.service)));
    setSvcSel(0);
  };
  const toggle = (i: number) => {
    const x = sv.list[i];
    if (!x || !want) return;
    if (!x.canTurnOn) return say(t('settings.cant-turn-on', { name: x.name }), true);
    const next = new Set(want);
    if (next.has(x.service)) next.delete(x.service);
    else next.add(x.service);
    setWant(next);
  };
  const reloadServices = () => void api.services_list().then((r) => dispatch({ type: 'radio', services: r }));
  const setServices = () => {
    if (!want) return;
    const w = want;
    setWant(null);
    askServices(ask, api, sv.list, w, () => { reloadServices(); void list.load(); }, say);
  };
  useEffect(() => {
    if (edit) document.querySelector<HTMLElement>('[data-first="1"]')?.focus();
  }, [edit?.s.key]);

  const open = (s: Setting | undefined) => {
    if (!s) return say(t('settings.pick'), true);
    if (s.locked) return say(t('settings.locked', { label: s.label, why: s.why || t('settings.locked.default') }), true);
    // The services worked: the pick box, never the plain editor.
    if (s.key === 'services') return openServices();
    // A row with `call` is set by that call, not settings_set (docs/api.md, 6397d05).
    if (s.type === 'action') {
      if (/identity_set/.test(s.call)) return setCalls(true);
      if (/cipher_/.test(s.call)) {
        dispatch({ type: 'open', screen: 'KEYS' });
        return say(t('settings.cipher'));
      }
      return say(t('settings.row-set-with', { label: s.label, call: s.call || t('settings.set-with.default') }), true);
    }
    setEdit({ s, value: s.value === '' && s.choices.length ? s.choices[0] : s.value });
  };
  const save = () => {
    if (!edit) return;
    const v = edit.value.trim();
    if (v === edit.s.value) return say(t('settings.already', { label: edit.s.label, value: v || t('settings.already.empty') }));
    setEdit(null);
    askSet(ask, api, edit.s, v, () => void list.load(), say);
  };
  const go = (screen: string) => () => dispatch({ type: 'open', screen });
  // ALE answers (the standing grant of ale): offered where a worked service's table lists it.
  const aleRow = aleAnswerRow(stepsRead.reply);
  const aleOn = aleRow?.ok === true;
  const aleOffered = !!aleRow && aleRow.applies !== false && sv.known && autoServices(sv, 'ale').length > 0;
  const aleAnswers = () => (aleOffered || aleOn ? askAleAnswers(ask, api, aleOn, () => { void list.load(); void stepsRead.load(); })
    : say(t('settings.ale-none'), true));
  const followOnOn = keyingOf(state.status)?.standing.includes('ale_follow_on') === true;
  const followOnOffered = sv.known && autoServices(sv, 'ale_follow_on').length > 0;
  // Radio silence, from status (the status strip reads the same field).
  const emconOn = state.status?.emcon === true;
  const boxOpen = !!edit || calls || !!want;
  const back: Action = { ...keyed('radio-SETTINGS', boxOpen ? 'close' : 'back'), ...(boxOpen ? { closesBox: true as const } : {}),
    run: () => (edit ? setEdit(null) : calls ? setCalls(false) : want ? setWant(null) : dispatch({ type: 'back' })) };
  const actions: Action[] = calls ? [back] : want ? [
    { ...keyed('radio-SETTINGS', 'svc-toggle'), run: () => toggle(svcSel) },
    { ...keyed('radio-SETTINGS', 'svc-set'), changes: true, run: setServices },
    back,
    ...moveActions(svcSel, sv.list.length, setSvcSel),
  ] : edit ? [
    { ...keyed('radio-SETTINGS', 'save'), changes: true, run: save },
    back,
  ] : [
    { ...keyed('radio-SETTINGS', 'change'), changes: true, run: () => open(rows[sel]) },
    { ...keyed('radio-SETTINGS', 'reset'), changes: true,
      run: () => (rows[sel] ? askReset(ask, api, rows[sel], () => void list.load(), say) : say(t('settings.pick'), true)) },
    { ...keyed('radio-SETTINGS', 'services'), changes: true, run: openServices },
    { ...keyed('radio-SETTINGS', aleOn ? 'ale-off' : 'ale-on'), changes: true, run: aleAnswers },
    ...((followOnOffered || followOnOn) ? [{ ...keyed('radio-SETTINGS', followOnOn ? 'follow-on-off' : 'follow-on-on'),
      changes: true, run: () => askAleFollowOnReplies(ask, api, followOnOn, () => void list.load()) }] : []),
    { ...keyed('radio-SETTINGS', emconOn ? 'emcon-off' : 'emcon-on'), changes: true,
      run: () => askEmcon(ask, api, emconOn, () => { void list.load(); void stepsRead.load(); }) },
    ...(canFind ? [{ ...keyed('radio-SETTINGS', 'find'), run: () => filterRef.current?.focus() }] : []),
    { ...keyed('radio-SETTINGS', 'schedule'), run: go('SCHEDULE') },
    { ...keyed('radio-SETTINGS', 'channels'), run: go('CHANNELS') },
    { ...keyed('radio-SETTINGS', 'book'), run: go('BOOK') },
    { ...keyed('radio-SETTINGS', 'steps'), run: go('STEPS') },
    { ...keyed('radio-SETTINGS', 'again'), run: () => { setBoxAgain((n) => n + 1); void readAgain(say, t('settings.again'), [list.load(), stepsRead.load()]); } },
    back,
    ...moveActions(sel, rows.length, (i) => setSelKey(rows[i]?.key ?? null)),
  ];
  useActions(actions);
  const panels: Record<string, React.ReactNode> = {
    services: (
      <Fragment key="services">
        <h2 data-testid="settings-services-title" className={css.panelTitle} {...tt('settings-services-title')} />
        {sv.known ? (
          <div data-testid="settings-services">
            <ServicesTable list={sv.list} sel={want ? svcSel : -1} want={want} active={!!want}
              onSelect={(i) => { if (want) setSvcSel(i); }} onToggle={(i) => { if (want) { setSvcSel(i); toggle(i); } else openServices(); }} />
            <p data-testid="settings-services-hint" className={css.dim} {...tt(want ? 'settings-services-hint.pick' : 'settings-services-hint')} />
          </div>
        ) : <p className={css.dim} data-testid="settings-services-why">{sv.why}</p>}
      </Fragment>
    ),
    emcon: <p key="emcon" data-testid="settings-emcon">{t('settings-emcon.before')}<b {...tt(emconOn ? 'settings-emcon.on' : 'settings-emcon.off')} />{t(emconOn ? 'settings-emcon.after.off' : 'settings-emcon.after.on')}</p>,
    ale: (aleOffered || aleOn) ? <p key="ale" data-testid="settings-ale">{t('settings-ale.before')}<b {...tt(aleOn ? 'settings-ale.on' : 'settings-ale.off')} />{t(aleOn ? 'settings-ale.after.off' : 'settings-ale.after.on')}</p> : null,
    find: canFind ? (
      <p key="find" data-testid="settings-find">
        <label data-text-id="settings-find-label" data-testid="settings-find-label">
          <b>{keyed('radio-SETTINGS', 'find').key}</b> {t('settings-find-label')}{' '}
          <input ref={filterRef} className={css.filter} data-testid="settings-filter" aria-label={t('settings-filter.aria-label')} name="find" value={filter} spellCheck={false} autoComplete="off"
            onChange={(e) => setFilter(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && e.currentTarget.blur()} />
        </label>
      </p>
    ) : null,
    table: (
      <Fragment key="table">
        {!avail.ok && <p className={avail.missing ? css.dim : css.errorText} data-testid="settings-why">{avail.why}</p>}
        {!keyFit.viaGaleKey && <p data-testid="settings-keying" data-text-id={textIdOf(keyingWords(keyFit))}>{keyingWords(keyFit)}</p>}
        {all.length > 0 && <p className={css.dim} data-testid="settings-group" {...tt(sel >= 0 ? 'settings-group.picked' : 'settings-group', { groups: grouped(all, labels).map((g) => g.label).join(', '), picked: sel >= 0 ? `${labels[rows[sel].group] ?? rows[sel].group}, ${rows[sel].label}` : '' })} />}
        {rows.length > 0 && (
          <SettingTable testid="settings-rows" rows={rows} sel={sel} groupLabel={(g) => labels[g] ?? g} withGroup={false}
            onSelect={(i) => setSelKey(rows[i]?.key ?? null)} onOpen={(i) => { setSelKey(rows[i]?.key ?? null); open(rows[i]); }}
            empty={t('settings-rows.empty')} />
        )}
        {all.length > 0 && rows.length === 0 && <p className={css.dim} data-testid="settings-find-none" {...tt('settings-find-none')} />}
        <SettingDetail s={sel >= 0 ? rows[sel] : undefined} />
        <p data-testid="settings-hint" className={css.dim} {...tt('settings-hint')} />
      </Fragment>
    ),
    box: <BoxTable key="box" again={boxAgain} />,
  };
  return (
    <section className={state.link === 'up' ? css.screen : `${css.screen} ${css.stale}`} data-testid="screen-SETTINGS">
      <h1 data-testid="settings-title" className={css.h1} {...tt('settings-title')} />
      {edit && <SettingEditor s={edit.s} value={edit.value} onChange={(value) => setEdit({ ...edit, value })} onEnter={save} />}
      {calls && <CallPrompt focusFirst={false} onDone={() => setCalls(false)} />}
      {panelOrder.map((id) => panels[id] ?? null)}
    </section>
  );
}

type Reply = { reply: O | null };
/** A polled read's reply when it answered ok, else null. */
const okReply = (x: Reply): O | null => (x.reply && x.reply.ok ? x.reply : null);

/**
 * The table, with its title and hint. It reads the core's word feed, heard stations and captures once,
 * and again when the link comes up or `again` changes (a screen's read-again key).
 */
export function BoxTable({ again = 0 }: { again?: number }) {
  const { api, state } = useFrame();
  const feed = usePolled(useCallback(() => api.word_feed({ limit: 1 }), [api]), 0, state.link);
  const heard = usePolled(useCallback(() => api.heard_stations(1000), [api]), 0, state.link);
  const caps = usePolled(useCallback(() => api.captures_list(1), [api]), 0, state.link);
  useEffect(() => {
    if (again > 0) void Promise.all([feed.load(), heard.load(), caps.load()]);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [again]);
  const box = settingRows({ status: state.status, feed: okReply(feed), heard: okReply(heard), health: state.radio.health?.ok ? state.radio.health : null, captures: okReply(caps) });
  return (
    <>
      <h2 data-testid="settings-fixed-title" className={css.panelTitle} {...tt('settings-fixed-title')} />
      <p data-testid="settings-fixed-hint" {...tt('settings-fixed-hint')} />
      <table className={css.shown} data-testid="settings-table">
        <tbody>
          {box.map((r) => (
            <tr key={r.key} data-testid={`set-${r.key}`} data-served={r.served}>
              <th data-testid="settings-fixed-label">{r.label}</th>
              <td data-testid="settings-fixed-value" className={r.served ? undefined : css.dim}>{r.value}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}
