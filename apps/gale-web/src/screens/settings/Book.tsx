// BOOK, the station book (the design of 2026-11-26). book_list gives every entry in full; a adds,
// Enter edits an entry prefilled, Del removes; each asks one question (acts.ts). An entry is a
// station (call, RI, ALE address) or a collective (members), in one service: any the core has a
// table for (services_list), never a name here. A message to the station goes in its service, and
// one of another service is refused as a crossing (the core's docs/api.md, "Services"). An entry
// moved between services is typed first.
//
// The ALE call (stage 4; the core's docs/api.md, "ALE calls"; greybeard-ale
// docs/station-controller.md, "ALE link control"): l on the picked entry places a 2G ALE call to its
// ALE address (else its call, when that is an individual address): one question naming the address,
// the service and the channel, then the keyboard y, and the core sends the station controller an
// operator claim with to. Its frames key through gale-key under the operator's control, the same gate
// as any send, never under ALE answers. The address editor also accepts collective calls.
// The panel below the book reads ale_calls: each call placed here (calling,
// linked, or failed and why), with where the called station's reply started beside Twr once the core
// gives it, the links now, and the calls to this station it answered or did not answer and why. r ends
// the call placed here that is up (its TWAS), after one question.
//
// BOOK picks the channel (Alex, 2026-12-01; the calling station chooses the channel it calls on,
// MIL-STD-188-141B A.5.5.2.3): l first opens the pick, the radio's channel as now (the controller's send
// channel) at the top and each channel of the entry's service below it; Enter on a row asks the question
// for that channel, and the core prepares the call there. Esc closes the pick; nothing is asked.
//
// The core's shapes at appliance-core 18d33ed (docs/api.md "Address book", "Services"). The option
// to add calls heard to the book by itself (ask 30) is not in the core's settings table: BOOK says
// so, and t sends nothing until a row comes. A core without book_list answers "unknown cmd": the
// screen says so and asks again only every RX_BACKOFF_MS.

import { useCallback, useEffect, useState } from 'react';
import { useActions, useFrame, type Action } from '../../state/context';
import { t, textIdOf, tt } from '../../sheet';
import { act } from './keytab';
import { readAgain } from '../../frame/read-again';
import css from '../../frame/frame.module.css';
import { moveActions } from '../msg/common';
import { MsgList, useRemembered, type Column } from '../msg/MsgList';
import { useBackoffPolled } from '../rxlog/poll';
import { safeText } from '../rxlog/rx';
import { bookCallOk, bookKey, charsOk, freqLike, nameOk } from '../../core/records';
import { askBookImport, askBookPut, askBookRemove, askSet, type Entry } from './acts';
import { RecordPanel, SETTINGS_POLL_MS, useSettingsList, type FieldDef } from './parts';
import { availability, canonKey, lockedWhy, otherChoice, settingsOf, valueText } from './rows';
import { itemService, sendable, serviceKey, serviceName, stationServices, type ServiceRow } from '../../core/services';
import { aleKind } from '../../core/ale-address';
import { aleAddress, aleView, answerLine, callLine, clockText, followOnWords, liveCall, lqaText, type AleCall, type AleLqaStored, type FollowOnChoice, type FollowOnRole } from '../../core/ale';
import type { Api } from '../../core/api';
import type { ConfirmSpec } from '../../confirm/controller';

/** How often BOOK reads the ALE calls (a call links or fails within seconds). */
export const ALE_POLL_MS = 2_000;

/** service: as the core gave it (`service`, or `world` for one release); '' when it gave none (review should-fix 9). */
type Row = Entry & { id: string; source: string };

/**
 * The option t turns on and off (ask 30), as the core would key it. The core's table at 18d33ed
 * has no such row: BOOK says so and t sends nothing.
 */
export const AUTO_ADD = 'book-auto-add-heard';
export const autoAddMissing = () => t('book-auto.missing');

const list = (v: unknown): string => (Array.isArray(v) ? v.map((x) => safeText(x)).filter(Boolean).join(';') : safeText(v));

/** book_list's entries as rows; one with no name is dropped. Every text through safeText. */
export function entryRows(r: { ok: boolean; entries?: unknown } | null): Row[] {
  if (!r?.ok || !Array.isArray(r.entries)) return [];
  const out: Row[] = [];
  for (const x of r.entries) {
    if (!x || typeof x !== 'object') continue;
    const o = x as Record<string, unknown>;
    const name = safeText(o.name);
    if (!name) continue;
    out.push({
      id: name, name, kind: safeText(o.kind) === 'collective' ? 'collective' : 'station', call: safeText(o.call), ri: safeText(o.ri), ale: safeText(o.ale),
      members: list(o.members), note: safeText(o.note), source: safeText(o.source), service: itemService(o),
    });
  }
  return out;
}

const kindWord = (k: string): string => (k === 'collective' ? t('book-kind.collective') : t('book-kind.station'));

const COLS = (): Column<Row>[] => [
  { head: t('book-col.name'), cell: (r) => r.name },
  { head: t('book-col.kind'), cell: (r) => kindWord(r.kind) },
  { head: t('book-col.call'), cell: (r) => r.call || t('settings.none') },
  { head: t('book-col.ri'), cell: (r) => r.ri || t('settings.none') },
  { head: t('book-col.ale'), cell: (r) => r.ale || t('settings.none') },
  { head: t('book-col.members'), cell: (r) => r.members.split(';').filter(Boolean).join(', ') || t('settings.none') },
  { head: t('book-col.service'), cell: (r) => r.service || '?' },
  { head: t('book-col.note'), cell: (r) => r.note || t('settings.none') },
  { head: t('book-col.from'), cell: (r) => r.source || t('settings.none') },
];

const FIELDS = (isNew: boolean, kind: string, services: readonly ServiceRow[], service: string): FieldDef[] => [
  { key: 'name', label: t('book-field.name'), width: 24, fixed: !isNew },
  { key: 'kind', label: t('book-field.kind'), choices: ['station', 'collective'], choiceLabel: kindWord },
  ...(kind === 'collective'
    ? [{ key: 'members', label: t('book-field.members'), width: 40, hint: t('book-field.members.hint') }]
    : [{ key: 'call', label: t('book-field.call'), width: 12, hint: t('book-field.call.hint') }, { key: 'ri', label: t('book-field.ri'), width: 12 }, { key: 'ale', label: t('book-field.ale'), width: 15 }]),
  // The services the core has a table for. An entry whose service the core didn't give, or names
  // one with no table here, starts empty, and a save needs one.
  {
    key: 'service', label: t('book-field.service'),
    choices: [...(service && services.some((x) => x.service === service) ? [] : ['']), ...services.map((x) => x.service)],
    choiceLabel: (c) => (c ? serviceName(services, c) : t('book-field.service.pick')),
  },
  { key: 'note', label: t('book-field.note'), width: 40 },
];

/** The boxes as an entry, or why not: the core's own rules (core/records.ts). The core checks again. */
export function entryOf(v: Record<string, string>, services: readonly ServiceRow[]): Entry | string {
  const name = bookKey(v.name);
  if (!nameOk(name)) return t('book-problem.name');
  const kind = v.kind === 'collective' ? 'collective' : 'station';
  const note = (v.note ?? '').trim();
  const service = serviceKey(v.service);
  if (!service) return t('book-problem.service');
  if (!services.some((x) => x.service === service)) return t('book-problem.service-table', { service: safeText(service) });
  if (note.length > 80 || /[\x00-\x1f]/.test(note)) return t('book-problem.note');
  if (freqLike(note)) return t('book-problem.note-freq');
  if (kind === 'collective') {
    const members = (v.members ?? '').replace(/,/g, ';').split(';').map(bookKey).filter(Boolean);
    if (!members.length) return t('book-problem.members-none');
    if (members.includes(name)) return t('book-problem.members-self');
    if (members.some((m) => !nameOk(m))) return t('book-problem.members');
    return { name, kind, call: '', ri: '', ale: '', members: members.join(';'), note, service };
  }
  const call = bookKey(v.call) || name;
  if (!bookCallOk(call)) return t('book-problem.call', { call });
  const ri = bookKey(v.ri);
  if (ri && (ri.length < 3 || ri.length > 12 || !charsOk(ri, '-'))) return t('book-problem.ri');
  const ale = bookKey(v.ale);
  if (ale && (ale.length > 15 || !charsOk(ale, '@?'))) return t('book-problem.ale');
  return { name, kind, call, ri, ale, members: '', note, service };
}

/**
 * BOOK l: the question that places an ALE call to an entry (the Confirmer prepares it with the core,
 * then ale_call_confirm after the keyboard y), or why the entry cannot be called.
 */
export function aleCallSpec(e: Entry, name: (service: string) => string, done: () => void, channel = '', pick: FollowOnRole | (LqaChoice & { followOn?: FollowOnRole }) = {}): ConfirmSpec | string {
  const lqa = typeof pick === 'string' ? { followOn: pick } : pick;
  const a = aleAddress(e);
  if ('why' in a) return t('book-ale-call.refused-why', { why: a.why });
  const kind = aleKind(a.to);
  const where = channel ? t('book-ale-call.on-channel', { channel }) : '';
  if (kind !== 'individual' && (lqa.followOn || lqa.lqaPoll || lqa.lqaSelect)) return t('ale.options');
  if (!e.service) return t('book-ale-call.no-service', { to: a.to, name: e.name });
  return {
    title: t('book-ale-call.title', { to: a.to }),
    lines: [kind !== 'individual'
      ? t('ale.collective-line', { kind: kind === 'group' ? t('ale.group') : kind === 'allcall' ? t('ale.allcall') : t('ale.anycall'), to: a.to, service: name(e.service), channel: where })
      : t('book-ale-call.line', { name: e.name, to: a.to, service: name(e.service), channel: where })],
    question: t('book-ale-call.ask', { to: a.to }),
    refused: t('book-ale-call.not-placed', { to: a.to }),
    ale: { to: a.to, service: e.service, ...(channel ? { channel } : {}), ...(lqa.followOn ? { followOn: lqa.followOn } : {}), ...(lqa.lqaPoll ? { lqa_poll: true } : {}), ...(lqa.lqaSelect ? { lqa_select: true } : {}), done },
  };
}

/** The pick's first row: the call goes where it would without one (the controller's send channel). */
export const pickDefault = () => t('book-ale-pick.default');

type LqaChoice = { lqaSelect?: boolean; lqaPoll?: boolean };
/** What the pick shows of the controller's LQA store: the store, and the station the call is to. */
type LqaStore = { to?: string; store?: readonly AleLqaStored[]; choices?: readonly FollowOnChoice[] };
/** A pick row; stored: the controller's stored LQA with the station on the row's channel, in words ('' for none). */
type PickRow = { id: string; channel: string; text: string; stored: string; followOn?: FollowOnRole } & LqaChoice;

/** The stored LQA with `to` on `channel` in `service`, in words: the measurement, no response, or none stored. */
function storedText(lqa: LqaStore, service: string, channel: string): string {
  const e = (lqa.store ?? []).find((x) => x.service === service && x.to === lqa.to && x.channel === channel);
  if (!e) return t('book-ale-pick.lqa-none');
  return e.failed ? t('book-ale-pick.lqa-failed') : lqaText(e.to, e.lqa);
}

/**
 * BOOK l's pick: the default row, then the labels of the service's channels channels_list gives, in order; with LQA
 * selection advertised, the best channel by LQA; with polling advertised, a poll on each of those channels. A poll
 * measures one named channel (MIL-STD-187-721D 5.4.3.1), so there is no poll on the default row or on the best
 * channel by LQA: neither names a channel before the y. With either advertised, each channel row shows the stored
 * LQA with the station there, so the choice by LQA can be seen.
 */
export function pickRows(r: { ok: boolean; channels?: unknown } | null, service: string, lqa: LqaChoice & LqaStore = {}): PickRow[] {
  if (lqa.to !== undefined && aleKind(lqa.to) !== 'individual') lqa = {};
  const shown = lqa.lqaSelect || lqa.lqaPoll;
  const out: PickRow[] = [{ id: '', channel: '', text: pickDefault(), stored: '' }];
  const named: PickRow[] = [];
  const channels = r?.ok && Array.isArray(r.channels) ? r.channels : [];
  for (const x of channels) {
    if (!x || typeof x !== 'object') continue;
    const o = x as Record<string, unknown>;
    if (itemService(o) !== service) continue;
    const label = safeText(o.label) || safeText(o.name);
    if (label && !freqLike(label) && !named.some((p) => p.channel === label))
      named.push({ id: label, channel: label, text: label, stored: shown ? storedText(lqa, service, label) : '' });
  }
  out.push(...named);
  for (const choice of lqa.choices ?? []) {
    if (choice.service !== service || !named.some((row) => row.channel === choice.channel)) continue;
    const id = JSON.stringify([choice.channel, choice.role]);
    if (!out.some((row) => row.id === id)) out.push({
      id, channel: choice.channel, followOn: choice.role, stored: '',
      text: t('book-ale-pick.follow-on', { channel: choice.channel, role: followOnWords(choice.role) }),
    });
  }
  if (lqa.lqaSelect)
    out.push({ id: 'lqa-ranked', channel: '', text: t('book-ale-pick.ranked'), stored: '', lqaSelect: true });
  if (lqa.lqaPoll)
    out.push(...named.map((row) => ({ ...row, id: 'poll:' + row.id, text: t('book-ale-pick.poll', { channel: row.text }), lqaPoll: true })));
  return out;
}

/** The pick's columns: the row, and the stored LQA beside it when the pick offers LQA. */
const PICK_COLS = (stored: boolean): Column<PickRow>[] => [
  { head: t('book-ale-pick.head'), cell: (r) => r.text },
  ...(stored ? [{ head: t('book-ale-pick.lqa-head'), cell: (r: PickRow) => r.stored }] : []),
];

/** BOOK r: confirm release of the active ALE claim through its owning modem. */
export function askAleEnd(ask: (s: ConfirmSpec) => void, api: Api, c: Pick<AleCall, 'claim' | 'to'>, reload: () => Promise<unknown>): void {
  ask({
    title: t('book-ale-end.title', { to: c.to }),
    lines: [t('book-ale-end.line')],
    question: t('book-ale-end.ask', { to: c.to }),
    refused: t('book-ale-end.not-ended', { to: c.to }),
    act: async () => {
      const r = await api.ale_call_release(c.claim);
      await reload();
      if (!r.ok) return { text: t('book-ale-end.failed', { to: c.to, err: safeText(r.error ?? t('settings.no-reply')) }), error: true };
      return { text: r.released === true ? t('book-ale-end.ended', { to: c.to }) : t('book-ale-end.ending', { to: c.to, why: safeText(r.why) || t('book-ale-end.under-way') }) };
    },
  });
}

const boxes = (e: Row): Record<string, string> => ({ name: e.name, kind: e.kind, call: e.call, ri: e.ri, ale: e.ale, members: e.members, note: e.note, service: e.service });

export function Book() {
  const { api, ask, dispatch, say, state } = useFrame();
  const list = useBackoffPolled(useCallback(() => api.book_list(), [api]), SETTINGS_POLL_MS, state.link);
  const sets = useSettingsList(api, undefined, state.link);
  const shown = list.reply && !list.reply.ok && list.last ? list.last : list.reply;
  const avail = availability(shown, 'book_list');
  const rows = entryRows(shown);
  const sv = stationServices(state.radio.services);
  // A new entry starts in the one service this station sends in, else none (a pick is needed).
  const only = sendable(sv.list);
  const newService = only.length === 1 ? only[0].service : '';
  const setRows = settingsOf(sets.reply?.ok ? sets.reply : sets.last);
  const auto = setRows.find((s) => canonKey(s.key) === AUTO_ADD);
  const [selId, setSelId] = useRemembered<string | null>('book.sel', null);
  const sel = selId === null ? -1 : rows.findIndex((r) => r.id === selId);
  const [edit, setEdit] = useState<{ isNew: boolean; values: Record<string, string> } | null>(null);
  /** BOOK l's pick of channel: its rows and the picked one, while it is open. */
  const [pick, setPick] = useState<{ rows: ReturnType<typeof pickRows>; sel: number; to: string; editing?: boolean; channels: Awaited<ReturnType<Api["channels_list"]>> } | null>(null);
  /** BOOK X and I (18d33ed): the book as CSV, shown read only; or CSV typed or pasted to import. */
  const [csvPane, setCsvPane] = useState<{ kind: 'export' | 'import'; text: string } | null>(null);
  useEffect(() => {
    if (csvPane?.kind === 'import') document.querySelector<HTMLElement>('[data-testid="f-book-import"]')?.focus();
  }, [csvPane?.kind]);
  useEffect(() => {
    if (edit) document.querySelector<HTMLElement>('[data-first="1"]')?.focus();
  }, [edit?.isNew, edit?.values.name]);

  const aleRead = useBackoffPolled(useCallback(() => api.ale_calls(), [api]), ALE_POLL_MS, state.link);
  const ale = aleView(aleRead.reply);
  const after = () => void list.load();
  const cur = sel >= 0 ? rows[sel] : undefined;
  const aleCall = async () => {
    if (!cur) return none();
    // Resolve the names of book members in order and in this service.
    const members = cur.members.split(';').map(member => {
      const station = rows.find(row => row.name === member && row.service === cur.service && row.kind === 'station');
      const address = station && aleAddress(station);
      return address && 'to' in address && aleKind(address.to) === 'individual' ? address.to : '';
    });
    const spec = aleCallSpec(cur.kind === 'collective' ? { ...cur, members: members.join(';') } : cur, (k) => serviceName(sv, k), () => void aleRead.load());
    if (typeof spec === 'string') return say(spec, true);
    const r = await api.channels_list();
    setPick({ channels: r, to: spec.ale!.to, rows: pickRows(r, cur.service, { lqaSelect: ale.lqaSelect, lqaPoll: ale.lqaPoll, store: ale.store, to: spec.ale?.to, choices: ale.followOn }), sel: 0 });
  };
  const pickAsk = () => {
    if (!pick || !cur) return setPick(null);
    if (!aleKind(pick.to)) return say(t('ale.no-group-calls'), true);
    const spec = aleCallSpec({ ...cur, kind: 'station', ale: pick.to }, (k) => serviceName(sv, k), () => void aleRead.load(), pick.rows[pick.sel]?.channel ?? '', pick.rows[pick.sel]);
    setPick(null);
    if (typeof spec === 'string') return say(spec, true);
    ask(spec);
  };
  const aleEnd = () => {
    const c = liveCall(ale);
    if (!c) return say(ale.ok ? t('book-say.no-call') : t('book-say.ale-unread', { why: ale.why }), true);
    askAleEnd(ask, api, c, () => aleRead.load());
  };
  const none = () => say(t('book-say.pick'), true);
  const save = () => {
    if (!edit) return;
    const e = entryOf(edit.values, sv.list);
    if (typeof e === 'string') return say(t('book-say.not-saved', { why: e }), true);
    if (edit.isNew && rows.some((r) => r.name === e.name)) return say(t('book-say.exists', { name: e.name }), true);
    const old = edit.isNew ? null : rows.find((r) => r.name === e.name) ?? null;
    setEdit(null);
    askBookPut(ask, api, e, old, (k) => serviceName(sv, k), after);
  };
  const toggle = () => {
    if (!auto) return say(t('settings.unavailable', { why: availability(sets.reply, 'settings_list').why || autoAddMissing() }), true);
    if (auto.locked) return say(t('book-say.locked', { label: auto.label, why: auto.why || lockedWhy() }), true);
    askSet(ask, api, auto, otherChoice(auto), () => void sets.load(), say);
  };
  const exportCsv = async () => {
    const r = await api.book_export();
    if (!r.ok) return say(t('book-say.not-exported', { err: safeText(r.error ?? t('settings.no-reply')) }), true);
    // Each cell through safeText (review nit): a cell that looks like a frequency or a path is not
    // shown, and only that cell, never the whole row.
    setCsvPane({ kind: 'export', text: String(r.csv ?? '').split('\n').map((l) => l.split(',').map((c) => (c ? safeText(c) : c)).join(',')).join('\n') });
  };
  const importCsv = () => {
    if (!csvPane || csvPane.kind !== 'import') return;
    if (!csvPane.text.trim()) return say(t('book-say.csv-empty'), true);
    const csv = csvPane.text;
    setCsvPane(null);
    askBookImport(ask, api, csv, after);
  };
  const back: Action = act('book', edit || csvPane ? 'close' : 'back', () => (edit ? setEdit(null) : csvPane ? setCsvPane(null) : dispatch({ type: 'back' })), edit || csvPane ? { closesBox: true as const } : {});
  const actions: Action[] = pick ? [
    act('book', 'pick-to', () => setPick({ ...pick, editing: true })),
    act('book', 'pick-ask', pickAsk, { changes: true }),
    act('book', 'pick-close', () => setPick(null), { closesBox: true as const }),
    ...moveActions(pick.sel, pick.rows.length, (i) => setPick({ ...pick, sel: i })),
  ] : csvPane ? [
    ...(csvPane.kind === 'import' ? [act('book', 'import-save', importCsv, { changes: true })] : []),
    back,
  ] : edit ? [
    act('book', 'save', save, { changes: true }),
    back,
  ] : [
    act('book', 'add', () => (avail.ok ? setEdit({ isNew: true, values: { kind: 'station', service: newService } }) : say(t('book-say.cant-add', { why: avail.why }), true)), { changes: true }),
    act('book', 'edit', () => (cur ? setEdit({ isNew: false, values: boxes(cur) }) : none()), { changes: true }),
    act('book', 'remove', () => (cur ? askBookRemove(ask, api, cur.name, after) : none()), { changes: true }),
    act('book', 'export', () => void exportCsv()),
    act('book', 'import', () => (avail.ok ? setCsvPane({ kind: 'import', text: '' }) : say(t('book-say.cant-import', { why: avail.why }), true)), { changes: true }),
    act('book', 'ale-call', () => void aleCall(), { changes: true }),
    act('book', 'end-link', aleEnd, { changes: true }),
    act('book', 'add-heard', toggle, { changes: true }),
    act('book', 'reread', () => void readAgain(say, t('book-say.what'), [list.load(), sets.load(), aleRead.load()])),
    back,
    ...moveActions(sel, rows.length, (i) => setSelId(rows[i]?.id ?? null)),
  ];
  useActions(actions);
  return (
    <section className={state.link === 'up' ? css.screen : `${css.screen} ${css.stale}`} data-testid="screen-BOOK">
      <h1 data-testid="book-title" className={css.h1} {...tt('book-title')} />
      {edit && <RecordPanel testid="book-edit" title={edit.isNew ? t('book-edit.new') : t('book-edit.of', { name: edit.values.name })}
        fields={FIELDS(edit.isNew, edit.values.kind ?? 'station', sv.list, edit.values.service ?? '')}
        values={edit.values} onChange={(values) => setEdit({ ...edit, values })} onEnter={save} />}
      {csvPane && (
        <div className={css.panel} data-testid={`book-${csvPane.kind}`}>
          <div data-testid="book-csv-title" className={css.panelTitle} {...(csvPane.kind === 'export' ? tt('book-csv-title.export') : tt('book-csv-title.import'))} />
          {csvPane.kind === 'export'
            ? <pre className={css.preview} data-testid="book-export-text">{csvPane.text}</pre>
            : <textarea className={css.textarea} rows={8} spellCheck={false} data-testid="f-book-import" data-first="1" value={csvPane.text} onChange={(e) => setCsvPane({ kind: 'import', text: e.target.value })} />}
        </div>
      )}
      <p data-testid="book-auto">
        {t('book-auto')} <b>{auto ? valueText(auto) : '?'}</b>
        {auto?.locked ? <span data-testid="book-auto-locked" className={css.dim} {...tt('book-auto-locked', { why: auto.why ? t('book-auto-locked.why', { why: auto.why }) : '' })} /> : auto ? <span data-testid="book-auto-hint" className={css.dim} {...tt('book-auto-hint')} /> : <span data-testid="book-auto-unavailable" className={css.dim} {...tt('book-auto-unavailable', { why: availability(sets.reply, 'settings_list').why || autoAddMissing() })} />}
      </p>
      {!avail.ok && <p className={avail.missing ? css.dim : css.errorText} data-testid="book-why">{avail.why}</p>}
      {pick && (
        <div className={css.panel} data-testid="book-ale-pick">
          <div data-testid="book-ale-pick-title" className={css.panelTitle} {...tt('book-ale-pick-title')} />
          {pick.editing ? <label>
            <span data-testid="book-to-label" {...tt('ale.destination')} />
            <input autoFocus data-testid="book-to" value={pick.to}
            onFocus={e => e.target.select()} onChange={e => {
              const to = e.target.value.toUpperCase();
              setPick({ ...pick, to, sel: 0, rows: pickRows(pick.channels, cur?.service ?? '', {
                to, lqaSelect: ale.lqaSelect, lqaPoll: ale.lqaPoll, store: ale.store, choices: ale.followOn }) });
            }} onKeyDown={e => {
              if (e.key === 'Enter') {
                e.preventDefault();
                e.stopPropagation();
                setPick({ ...pick, editing: false });
              }
            }} /></label> : <div data-testid="book-ale-destination">{pick.to}</div>}
          <MsgList testid="book-ale-pick-list" rows={pick.rows} columns={PICK_COLS(aleKind(pick.to) === 'individual' && (ale.lqaSelect || ale.lqaPoll))} sel={pick.sel} onSelect={(i) => setPick({ ...pick, sel: i })}
            onOpen={(i) => setPick({ ...pick, sel: i })} empty={t('book-ale-pick-list.empty')} />
        </div>
      )}
      <MsgList testid="book" rows={rows} columns={COLS()} sel={sel} active={!pick} onSelect={(i) => setSelId(rows[i]?.id ?? null)}
        onOpen={(i) => { setSelId(rows[i]?.id ?? null); setEdit({ isNew: false, values: boxes(rows[i]) }); }}
        empty={avail.ok ? t('book.empty') : t('book.nothing')} />
      <div className={css.panel} data-testid="book-ale">
        <div data-testid="book-ale-title" className={css.panelTitle} {...tt('book-ale-title')} />
        {!ale.ok ? <p className={css.dim} data-testid="book-ale-why" {...tt('book-ale-why', { why: ale.why })} />
          : (
            <>
              <p className={ale.none ? css.dim : undefined} data-testid="book-ale-control" {...(ale.none ? tt('book-ale-control.none', { why: ale.none }) : tt('book-ale-control', { radio: ale.radio, service: ale.service ? t('book-ale-control.service', { service: ale.service }) : '' }))} />
              {ale.calls.map((c) => { const line = callLine(c); return <p key={`c-${c.claim}`} className={c.state === 'failed' ? css.errorText : undefined} data-testid="book-ale-call" data-text-id={textIdOf(line)}>{line}</p>; })}
              {ale.linked.map((l) => <p key={`l-${l.to}-${l.role}`} data-testid="book-ale-link" {...tt('book-ale-link', { to: l.to, role: l.role === 'called' ? t('book-ale-link.called') : t('book-ale-link.placed'), channel: l.channel || '?', service: l.service || '?', since: l.since ? t('book-ale-link.since', { time: clockText(l.since) }) : '' })} />)}
              {ale.answers.map((x, i) => { const line = answerLine(x); return <p key={`a-${i}`} className={x.result === 'refused' ? css.errorText : undefined} data-testid="book-ale-answer" data-text-id={textIdOf(line)}>{line}</p>; })}
              {!ale.calls.length && !ale.linked.length && !ale.answers.length && <p data-testid="book-ale-none" className={css.dim} {...tt('book-ale-none')} />}
            </>
          )}
      </div>
    </section>
  );
}
