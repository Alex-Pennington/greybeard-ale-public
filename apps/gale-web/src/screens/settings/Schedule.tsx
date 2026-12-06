// SCHEDULE, the net schedule (Alex's ruling 1 of 2026-11-26: the core's net schedule is the one
// schedule). sched_list gives every schedule with its current sitting; a adds, Enter edits one
// prefilled, Del removes; each asks one question (acts.ts). A schedule's channel is a designator
// from the channel plan, never a frequency, and its note may not look like one.
//
// The core's shapes at appliance-core 18d33ed (docs/api.md "Net schedules", api_ops.cpp
// write_sched). The core writes no gale-rx schedule file (ask 28 is not in it), so the screen
// claims none. A core without sched_list answers "unknown cmd": the screen says so and asks again
// only every RX_BACKOFF_MS.

import { useCallback, useEffect, useState } from 'react';
import { useActions, useFrame, type Action } from '../../state/context';
import { t, tt } from '../../sheet';
import { act } from './keytab';
import { readAgain } from '../../frame/read-again';
import css from '../../frame/frame.module.css';
import { moveActions } from '../msg/common';
import { MsgList, useRemembered, type Column } from '../msg/MsgList';
import { useBackoffPolled } from '../rxlog/poll';
import { safeText } from '../rxlog/rx';
import { bookKey, designatorOk, freqLike, nameOk, parseDays } from '../../core/records';
import { askSchedPut, askSchedRemove, type Slot } from './acts';
import { RecordPanel, SETTINGS_POLL_MS, type FieldDef } from './parts';
import { availability } from './rows';

type Row = Slot & { id: string; state: string };

const list = (v: unknown): string => (Array.isArray(v) ? v.map((x) => safeText(x)).filter(Boolean).join(',') : safeText(v));
const yes = (v: unknown) => v === true || v === 'Y' || v === 'yes' || v === 'true' || v === 1;

/** sched_list's schedules as rows; one with no name is dropped. Every text through safeText. */
export function slotRows(r: { ok: boolean; schedules?: unknown } | null): Row[] {
  if (!r?.ok || !Array.isArray(r.schedules)) return [];
  const out: Row[] = [];
  for (const x of r.schedules) {
    if (!x || typeof x !== 'object') continue;
    const o = x as Record<string, unknown>;
    const name = safeText(o.name);
    if (!name) continue;
    out.push({
      id: name, name, days: safeText(o.days), time: safeText(o.time), minutes: Number(o.minutes) || 0, channel: safeText(o.channel), roster: list(o.roster),
      ncs: safeText(o.ncs), exercise: yes(o.exercise), note: safeText(o.note), auto_open: yes(o.auto_open), state: safeText(o.state),
    });
  }
  return out;
}

/** A sitting's state in plain words: upcoming, due (started and not opened), open. */
export const STATE_WORDS: Record<string, string> = {
  get upcoming() { return t('sched-state.upcoming'); },
  get due() { return t('sched-state.due'); },
  get open() { return t('sched-state.open'); },
  get none() { return t('sched-state.none'); },
};
export const stateWord = (state: string): string => STATE_WORDS[state] ?? (state || t('settings.none'));

const COLS = (): Column<Row>[] => [
  { head: t('sched-col.net'), cell: (r) => r.name },
  { head: t('sched-col.days'), cell: (r) => r.days || t('settings.none') },
  { head: t('sched-col.start'), cell: (r) => (r.time ? t('sched-col.start-time', { time: r.time }) : t('settings.none')) },
  { head: t('sched-col.min'), cell: (r) => String(r.minutes || t('settings.none')), right: true },
  { head: t('sched-col.channel'), cell: (r) => r.channel || t('settings.none') },
  { head: t('sched-col.ncs'), cell: (r) => r.ncs || t('settings.none') },
  { head: t('sched-col.roster'), cell: (r) => r.roster || t('settings.none') },
  { head: t('sched-col.exercise'), cell: (r) => (r.exercise ? t('sched-choice.yes') : t('sched-col.exercise.no')) },
  { head: t('sched-col.opens'), cell: (r) => (r.auto_open ? t('sched-choice.by-itself') : t('sched-choice.by-hand')) },
  { head: t('sched-col.now'), cell: (r) => stateWord(r.state) },
];

/** A box's choices are codes the code compares (no, yes, by itself, by hand); the words shown are the sheet's. */
const choiceWords = (c: string): string => (c === 'yes' ? t('sched-choice.yes') : c === 'no' ? t('sched-choice.no') : c === 'by itself' ? t('sched-choice.by-itself') : t('sched-choice.by-hand'));

const FIELDS = (isNew: boolean): FieldDef[] => [
  { key: 'name', label: t('sched-field.name'), width: 24, fixed: !isNew },
  { key: 'days', label: t('sched-field.days'), width: 20, hint: t('sched-field.days.hint') },
  { key: 'time', label: t('sched-field.time'), width: 6, hint: t('sched-field.time.hint') },
  { key: 'minutes', label: t('sched-field.minutes'), width: 5 },
  { key: 'channel', label: t('sched-field.channel'), width: 12, hint: t('sched-field.channel.hint') },
  { key: 'ncs', label: t('sched-field.ncs'), width: 12 },
  { key: 'roster', label: t('sched-field.roster'), width: 30, hint: t('sched-field.roster.hint') },
  { key: 'exercise', label: t('sched-field.exercise'), choices: ['no', 'yes'], choiceLabel: choiceWords },
  { key: 'auto_open', label: t('sched-field.opens'), choices: ['by itself', 'by hand'], choiceLabel: choiceWords },
  { key: 'note', label: t('sched-field.note'), width: 40 },
];

/** The boxes as a schedule, or why not: the core's own rules (core/records.ts). The core checks again. */
export function slotOf(v: Record<string, string>): Slot | string {
  const name = bookKey(v.name);
  if (!nameOk(name)) return t('sched-problem.name');
  const days = parseDays(v.days ?? '');
  if ('error' in days) return days.error;
  const time = (v.time ?? '').trim();
  if (!/^([01]\d|2[0-3])[0-5]\d$/.test(time)) return t('sched-problem.start');
  const mt = (v.minutes ?? '').trim();
  const minutes = mt === '' ? 60 : Number(mt);
  if (!Number.isInteger(minutes) || minutes < 5 || minutes > 1440) return t('sched-problem.minutes');
  const channel = bookKey(v.channel);
  if (channel && !designatorOk(channel)) return t('sched-problem.channel');
  const ncs = bookKey(v.ncs);
  if (ncs && !nameOk(ncs)) return t('sched-problem.ncs');
  const roster = (v.roster ?? '').split(',').map(bookKey).filter(Boolean);
  if (roster.some((r) => !nameOk(r))) return t('sched-problem.roster');
  const note = (v.note ?? '').trim();
  if (note.length > 80 || /[\x00-\x1f]/.test(note)) return t('sched-problem.note');
  if (freqLike(note)) return t('sched-problem.note-freq');
  return { name, days: days.days, time, minutes, channel, ncs, roster: roster.join(','), exercise: v.exercise === 'yes', note, auto_open: v.auto_open !== 'by hand' };
}

const boxes = (s: Slot): Record<string, string> => ({
  name: s.name, days: s.days, time: s.time, minutes: String(s.minutes), channel: s.channel, ncs: s.ncs, roster: s.roster,
  exercise: s.exercise ? 'yes' : 'no', auto_open: s.auto_open ? 'by itself' : 'by hand', note: s.note,
});

export function Schedule() {
  const { api, ask, dispatch, say, state } = useFrame();
  const list = useBackoffPolled(useCallback(() => api.sched_list(), [api]), SETTINGS_POLL_MS, state.link);
  const shown = list.reply && !list.reply.ok && list.last ? list.last : list.reply;
  const avail = availability(shown, 'sched_list');
  const rows = slotRows(shown);
  const [selId, setSelId] = useRemembered<string | null>('schedule.sel', null);
  const sel = selId === null ? -1 : rows.findIndex((r) => r.id === selId);
  const [edit, setEdit] = useState<{ isNew: boolean; values: Record<string, string> } | null>(null);
  useEffect(() => {
    if (edit) document.querySelector<HTMLElement>('[data-first="1"]')?.focus();
  }, [edit?.isNew, edit?.values.name]);

  const after = () => void list.load();
  const cur = sel >= 0 ? rows[sel] : undefined;
  const none = () => say(t('sched-say.pick'), true);
  const save = () => {
    if (!edit) return;
    const s = slotOf(edit.values);
    if (typeof s === 'string') return say(t('sched-say.not-saved', { why: s }), true);
    if (edit.isNew && rows.some((r) => r.name === s.name)) return say(t('sched-say.exists', { name: s.name }), true);
    setEdit(null);
    askSchedPut(ask, api, s, edit.isNew, after);
  };
  const back: Action = act('schedule', edit ? 'close' : 'back', () => (edit ? setEdit(null) : dispatch({ type: 'back' })), edit ? { closesBox: true as const } : {});
  const ready = () => avail.ok || (shown?.ok ?? false);
  const actions: Action[] = edit ? [
    act('schedule', 'save', save, { changes: true }),
    back,
  ] : [
    act('schedule', 'add', () => (ready() ? setEdit({ isNew: true, values: { days: 'DAILY', minutes: '60', exercise: 'no', auto_open: 'by hand' } }) : say(t('sched-say.cant-add', { why: avail.why }), true)), { changes: true }),
    act('schedule', 'edit', () => (cur ? setEdit({ isNew: false, values: boxes(cur) }) : none()), { changes: true }),
    act('schedule', 'remove', () => (cur ? askSchedRemove(ask, api, cur.name, after) : none()), { changes: true }),
    act('schedule', 'reread', () => void readAgain(say, t('sched-say.what'), [list.load()])),
    back,
    ...moveActions(sel, rows.length, (i) => setSelId(rows[i]?.id ?? null)),
  ];
  useActions(actions);
  return (
    <section className={state.link === 'up' ? css.screen : `${css.screen} ${css.stale}`} data-testid="screen-SCHEDULE">
      <h1 data-testid="schedule-title" className={css.h1} {...tt('schedule-title')} />
      {edit && <RecordPanel testid="schedule-edit" title={edit.isNew ? t('schedule-edit.new') : t('schedule-edit.of', { name: edit.values.name })} fields={FIELDS(edit.isNew)} values={edit.values}
        onChange={(values) => setEdit({ ...edit, values })} onEnter={save} />}
      {!avail.ok && <p className={avail.missing ? css.dim : css.errorText} data-testid="schedule-why">{avail.why}</p>}
      <MsgList testid="schedule" rows={rows} columns={COLS()} sel={sel} onSelect={(i) => setSelId(rows[i]?.id ?? null)}
        onOpen={(i) => { setSelId(rows[i]?.id ?? null); setEdit({ isNew: false, values: boxes(rows[i]) }); }}
        empty={avail.ok ? t('schedule.empty') : t('schedule.nothing')} />
      <p data-testid="schedule-hint" className={css.dim} {...tt('schedule-hint')} />
    </section>
  );
}
