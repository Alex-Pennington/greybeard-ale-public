import { useCallback, useEffect, useRef, useState } from 'react';
import { bookKey, designatorOk, freqLike, nameOk } from '../../core/records';
import type { CoreReply } from '../../core/types';
import { readAgain } from '../../frame/read-again';
import css from '../../frame/frame.module.css';
import { useActions, useFrame, type Action } from '../../state/context';
import { moveActions } from '../msg/common';
import { MsgList, type Column } from '../msg/MsgList';
import { useBackoffPolled } from '../rxlog/poll';
import { safeText } from '../rxlog/rx';
import { slotRows, STATE_WORDS } from '../settings/Schedule';
import { RecordPanel, SETTINGS_POLL_MS, type FieldDef } from '../settings/parts';
import { askCallup, askCheckIn, askCheckOut, askCloseNet, askOpenNet, askScheduledNet } from './acts';
import { sheetKey } from '../compose/keys';
import { layoutOf, t, tt } from '../../sheet';

type NetRow = {
  id: string;
  name: string;
  channel: string;
  ncs: string;
  service: string;
  roster: string[];
  missing: string[];
  open: boolean;
};

type CheckIn = {
  id: string;
  via: string;
  traffic: number;
  remark: string;
  offRoster: boolean;
  out: boolean;
};

type Edit = { mode: 'open' | 'in'; values: Record<string, string> };
// The boxes' words are the sheet's, read when the screen draws (the profile is chosen at start).
const netFields = (): FieldDef[] => [
  { key: 'name', label: t('net-field.name') },
  { key: 'roster', label: t('net-field.roster'), hint: t('net-field.roster.hint'), width: 30 },
  { key: 'channel', label: t('net-field.channel'), hint: t('net-field.channel.hint'), width: 12 },
  { key: 'ncs', label: t('net-field.ncs') },
  { key: 'exercise', label: t('net-field.exercise'), choices: ['no', 'yes'], choiceLabel: (c) => t(`net-field.exercise.${c}`) },
  { key: 'note', label: t('net-field.note'), width: 28 },
];
const stationFields = (): FieldDef[] => [
  { key: 'station', label: t('net-field.station') },
  { key: 'traffic', label: t('net-field.traffic'), width: 5 },
  { key: 'remark', label: t('net-field.remark'), width: 26 },
];

const text = (value: unknown) => {
  const label = safeText(value);
  return freqLike(label) ? '' : label;
};
const strings = (value: unknown) => Array.isArray(value) ? value.map(text).filter(Boolean) : [];
const objects = (value: unknown) => Array.isArray(value)
  ? value.filter((row): row is Record<string, unknown> => Boolean(row && typeof row === 'object'))
  : [];

function nets(reply: CoreReply | null, key: 'net' | 'nets'): NetRow[] {
  if (!reply?.ok) return [];
  return objects(reply[key]).map((row) => ({
    id: safeText(row.id), name: text(row.name), ncs: text(row.ncs), channel: text(row.channel),
    service: safeText(row.service), open: row.open === true, roster: strings(row.roster), missing: strings(row.missing),
  })).filter((row) => row.id);
}

function checkins(reply: CoreReply | null): CheckIn[] {
  if (!reply?.ok) return [];
  return objects(objects(reply.net)[0]?.checkins).map((row) => ({
    id: text(row.station), via: safeText(row.via), traffic: Number(row.traffic),
    remark: text(row.remark), offRoster: row.in_roster === false, out: Number(row.out_at) > 0,
  })).filter((row) => row.id);
}

// Each table's columns, by id; which show and in what order is the sheet's layout (net-columns and the others).
const netColumns = (): Column<NetRow>[] => {
  const all: Record<string, Column<NetRow>> = {
    name: { head: t('net-list-head.name'), cell: (row) => row.name },
    channel: { head: t('net-list-head.channel'), cell: (row) => row.channel || t('compose-dash-en') },
    status: { head: t('net-list-head.status'), cell: (row) => t(row.open ? 'net-list-cell.open' : 'net-list-cell.closed') },
  };
  return layoutOf('net-columns').map((id) => all[id]);
};
const stationColumns = (): Column<CheckIn>[] => {
  const all: Record<string, Column<CheckIn>> = {
    station: { head: t('net-checkins-head.station'), cell: (row) => row.id },
    via: { head: t('net-checkins-head.via'), cell: (row) => row.via === 'radio' ? t('net-checkins-cell.radio') : row.via === 'manual' ? t('net-checkins-cell.manual') : t('compose-dash-en') },
    roster: { head: t('net-checkins-head.roster'), cell: (row) => t(row.offRoster ? 'net-checkins-cell.off-roster' : 'net-checkins-cell.on-roster') },
    traffic: { head: t('net-checkins-head.traffic'), cell: (row) => Number.isFinite(row.traffic) ? row.traffic : t('compose-dash-en'), right: true },
    status: { head: t('net-checkins-head.status'), cell: (row) => t(row.out ? 'net-checkins-cell.out' : 'net-checkins-cell.in') },
    remark: { head: t('net-checkins-head.remark'), cell: (row) => row.remark },
  };
  return layoutOf('net-checkin-columns').map((id) => all[id]);
};
const slotColumns = (): Column<ReturnType<typeof slotRows>[number]>[] => {
  const all: Record<string, Column<ReturnType<typeof slotRows>[number]>> = {
    name: { head: t('net-schedule-head.name'), cell: (row) => text(row.name) },
    time: { head: t('net-schedule-head.time'), cell: (row) => row.time },
    channel: { head: t('net-schedule-head.channel'), cell: (row) => text(row.channel) },
    roster: { head: t('net-schedule-head.roster'), cell: (row) => text(row.roster) },
    state: { head: t('net-schedule-head.state'), cell: (row) => STATE_WORDS[row.state] ?? t('compose-dash-en') },
  };
  return layoutOf('net-slot-columns').map((id) => all[id]);
};

export function Net() {
  const { state } = useFrame();
  return <NetScreen key={String(state.training)} />;
}

function NetScreen() {
  const { api, state } = useFrame();
  const list = useBackoffPolled(useCallback(() => api.net_list(), [api]), SETTINGS_POLL_MS, state.link);
  const rows = nets(list.reply ?? list.last, 'nets');
  const [picked, setPicked] = useState<string | null>(null);
  const current = picked ?? rows.find((row) => row.open)?.id ?? rows[0]?.id;
  return <NetDetail key={current ?? ''} current={current} rows={rows} setPicked={setPicked}
    list={list} />;
}

function NetDetail({ current, rows, setPicked, list }: {
  current?: string;
  rows: NetRow[];
  setPicked: (id: string) => void;
  list: { reply: CoreReply | null; load: () => Promise<CoreReply | null> };
}) {
  const { api, ask, dispatch, runKey, say, state } = useFrame();
  const detail = useBackoffPolled(useCallback(() => current ? api.net_status(current) : Promise.resolve(null), [api, current]), SETTINGS_POLL_MS, state.link);
  const net = nets(detail.reply, 'net')[0];
  const stations = checkins(detail.reply);
  const [pickedStation, setPickedStation] = useState<string | null>(null);
  const [edit, setEdit] = useState<Edit | null>(null);
  const editor = useRef<HTMLDivElement>(null);
  useEffect(() => { if (edit) editor.current?.querySelector<HTMLElement>('[data-first]')?.focus(); }, [edit?.mode]);

  const [schedule, setSchedule] = useState(false);
  const [pickedSlot, setPickedSlot] = useState<string | null>(null);
  const slots = useBackoffPolled(useCallback(() => schedule ? api.sched_list() : Promise.resolve(null), [api, schedule]), SETTINGS_POLL_MS, state.link);
  const slotList = slotRows(slots.reply);
  const slot = slotList.find((row) => row.id === pickedSlot);
  const afterOpen = (reply: CoreReply) => {
    if (reply.ok && typeof reply.id === 'string') {
      setPicked(reply.id);
      setSchedule(false);
    }
    void list.load();
  };
  const afterChange = () => { void list.load(); void detail.load(); };
  const pick = (index: number) => { if (rows[index]) setPicked(rows[index].id); };
  const pickSlot = (index: number) => { if (slotList[index]) setPickedSlot(slotList[index].id); };
  const pickStation = (index: number) => { if (stations[index]) setPickedStation(stations[index].id); };
  const netIndex = rows.findIndex((row) => row.id === current);
  const slotIndex = slotList.findIndex((row) => row.id === pickedSlot);
  const stationIndex = stations.findIndex((row) => row.id === pickedStation);
  const back: Action = {
    ...sheetKey('net', edit || schedule ? 'back-to-nets' : 'back', edit ? { closesBox: true } : {}),
    run: () => { if (edit) setEdit(null); else if (schedule) setSchedule(false); else dispatch({ type: 'back' }); },
  };
  const openSlot = (selected: typeof slot) => {
    if (!selected) return say(t('net-say-pick-slot'), true);
    askScheduledNet(ask, api, { name: text(selected.name), channel: text(selected.channel), roster: text(selected.roster) }, afterOpen);
  };
  const save = () => {
    if (!edit) return;
    const v = edit.values;
    if (edit.mode === 'open') {
      const name = bookKey(v.name), ncs = bookKey(v.ncs), channel = bookKey(v.channel);
      const roster = (v.roster ?? '').split(',').map(bookKey).filter(Boolean);
      const note = (v.note ?? '').trim();
      if (!nameOk(name) || freqLike(name)) return say(t('net-say-name'), true);
      if (channel && !designatorOk(channel)) return say(t('net-say-channel'), true);
      if ((ncs && (!nameOk(ncs) || freqLike(ncs))) || roster.some((id) => !nameOk(id) || freqLike(id))) return say(t('net-say-stations'), true);
      if (note && (note.length > 80 || freqLike(note))) return say(t('net-say-note'), true);
      setEdit(null);
      askOpenNet(ask, api, { name, ...(roster.length ? { roster: roster.join(',') } : {}), ...(channel ? { channel } : {}),
        ...(ncs ? { ncs } : {}), ...(note ? { note } : {}), ...(v.exercise === 'yes' ? { exercise: true } : {}) }, afterOpen);
    } else if (net?.open) {
      const station = bookKey(v.station);
      const traffic = Number(v.traffic || '0');
      const remark = (v.remark ?? '').trim();
      if (!nameOk(station) || freqLike(station)) return say(t('net-say-station'), true);
      if (!Number.isSafeInteger(traffic) || traffic < 0 || traffic > 2147483647) return say(t('net-say-traffic'), true);
      if (remark.length > 80 || freqLike(remark)) return say(t('net-say-remark'), true);
      setEdit(null);
      askCheckIn(ask, api, { net: net.id, station, traffic, remark }, afterChange);
    }
  };
  const callup = (who: 'missing' | 'all') => {
    if (!net?.open) return;
    if (!net.service) return say(t('net-say-no-service'), true);
    if (who === 'missing' && !net.missing.length) return say(t('net-say-none-missing'), true);
    askCallup(ask, api, net, who);
  };
  const openWhy = net?.open ? undefined : t('net-why-pick-open');
  const actions: Action[] = edit ? [
    { ...sheetKey('net', 'save', { changes: true }), run: save },
    back,
  ] : schedule ? [
    { ...sheetKey('net', 'open-slot', { changes: true }), run: () => openSlot(slot) },
    { ...sheetKey('net', 'read-again-schedule'), run: () => void readAgain(say, t('net-read-again.schedule'), [slots.load()]) },
    back,
    ...moveActions(slotIndex, slotList.length, pickSlot),
  ] : [
    { ...sheetKey('net', 'open-by-hand', { changes: true }), run: () => setEdit({ mode: 'open', values: { exercise: 'no' } }) },
    { ...sheetKey('net', 'schedule'), run: () => setSchedule(true) },
    { ...sheetKey('net', 'check-in', { changes: true, unavailable: openWhy }), run: () => setEdit({ mode: 'in', values: {} }) },
    { ...sheetKey('net', 'check-out', { changes: true,
      unavailable: openWhy ?? (stations[stationIndex] && !stations[stationIndex].out ? undefined : t('net-why-pick-checked-in')) }),
      run: () => { if (net && pickedStation) askCheckOut(ask, api, net.id, pickedStation, afterChange); } },
    { ...sheetKey('net', 'call-missing', { changes: true, unavailable: openWhy }), run: () => callup('missing') },
    { ...sheetKey('net', 'call-roster', { changes: true, unavailable: openWhy }), run: () => callup('all') },
    { ...sheetKey('net', 'close', { changes: true, unavailable: openWhy }), run: () => { if (net) askCloseNet(ask, api, net, afterChange); } },
    { ...sheetKey('net', 'read-again'), run: () => void readAgain(say, t('net-read-again.nets'), [list.load(), detail.load()]) },
    back,
    ...moveActions(netIndex, rows.length, pick),
    ...['pick-station-prev', 'pick-station-next'].map((name, i): Action => ({
      ...sheetKey('net', name, { bar: false }),
      run: () => pickStation(Math.max(0, Math.min(stations.length - 1, stationIndex < 0 ? 0 : stationIndex + (i ? 1 : -1)))),
    })),
  ];
  useActions(actions);

  const error = schedule ? slots.reply : detail.reply?.ok === false ? detail.reply : list.reply;
  return (
    <section className={state.link === 'up' ? css.screen : `${css.screen} ${css.stale}`} data-testid="screen-NET">
      <h1 data-testid="net-title" className={css.h1} {...tt('net-title')} />
      {error?.ok === false && <p data-testid="net-error" className={css.errorText}>{text(error.error) || t('net-error')}</p>}
      {edit ? (
        <div ref={editor}>
          <RecordPanel testid="net-edit" title={t(edit.mode === 'open' ? 'net-edit.new' : 'net-edit.check-in')}
            fields={edit.mode === 'open' ? netFields() : stationFields()} values={edit.values}
            onChange={(values) => setEdit({ ...edit, values })} onEnter={() => runKey('Ctrl+Enter')} />
        </div>
      ) : schedule ? (
        <MsgList testid="net-schedule" rows={slotList} columns={slotColumns()} sel={slotIndex} onSelect={pickSlot}
          onOpen={(index) => openSlot(slotList[index])} empty={t(slots.reply ? 'net-schedule.empty' : 'net-schedule.reading')} />
      ) : (
        <>
          <MsgList testid="net-list" rows={rows} columns={netColumns()} sel={netIndex} onSelect={pick} onOpen={pick}
            empty={t(list.reply ? 'net-list.empty' : 'net-list.reading')} />
          {net && <>
            <p data-testid="net-channel" {...tt('net-channel', { channel: net.channel || t('compose-dash-en'), ncs: net.ncs || t('compose-dash-en') })} />
            <p data-testid="net-roster" {...tt('net-roster', { roster: net.roster.join(', ') || t('net-none') })} />
            <p data-testid="net-missing" {...tt('net-missing', { missing: net.missing.join(', ') || t('net-none') })} />
            {!net.open && <p data-testid="net-closed" {...tt('net-closed')} />}
            <h2 data-testid="net-check-ins-title" className={css.h1} {...tt('net-check-ins-title')} />
            <MsgList testid="net-checkins" rows={stations} columns={stationColumns()} sel={stationIndex}
              onSelect={pickStation} onOpen={pickStation} empty={t('net-checkins.empty')} />
          </>}
        </>
      )}
    </section>
  );
}
