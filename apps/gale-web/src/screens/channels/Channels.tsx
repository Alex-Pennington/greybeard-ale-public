// CHANNELS, the core's channel plan by designator. The core keeps labels only (appliance-core
// 34bf6ef docs/api.md, "Station files"; #18 section 2): a channel's frequency and mode are the
// station controller's channel table, so this screen never asks for, shows or sends a frequency,
// and never sends a mode. It edits each channel's label, service, use and tuner antenna ports. a
// adds a channel, Enter edits one, Del removes; each asks one question. A new channel, or a change
// of its transmit antenna, is gate confirm (the designator typed first); any other change is one y.
//
// The table of record (stage 3; greybeard-ale docs/station-controller.md, "The view and the
// reload"): every row of the station controller's table shows with its mode and its source (the
// table of record, or entered by hand), from channels_list. r reloads the table into the core's
// labels and the naming file, through the core to the controller: one y, no terminal. The table
// is shipped and locked (docs/services.md, "Where the tables live"): no screen edits a channel's
// dial. A row of the table keeps the table's service and is not removed here.
//
// Every channel has its service (the core's docs/api.md, "Services": channel_put needs one for a
// new channel, a service with a table), picked from the services the core lists; the list shows
// it. A core without channels_list answers "unknown cmd": the screen says so and asks again only
// every RX_BACKOFF_MS.

import { useCallback, useEffect, useState } from 'react';
import { useActions, useFrame, type Action } from '../../state/context';
import { t, textIdOf, tt } from '../../sheet';
import { act } from '../settings/keytab';
import { readAgain } from '../../frame/read-again';
import css from '../../frame/frame.module.css';
import { moveActions } from '../msg/common';
import { MsgList, useRemembered, type Column } from '../msg/MsgList';
import { useBackoffPolled } from '../rxlog/poll';
import { safeText } from '../rxlog/rx';
import { designatorOk, designatorRule, labelRule, labelOk } from '../../core/records';
import { askChannelPut, askChannelRemove, askChannelsReload, type ChannelEdit } from '../settings/acts';
import { SETTINGS_POLL_MS } from '../settings/parts';
import { availability } from '../settings/rows';
import { itemService, sendable, serviceKey, stationServices, type ServiceRow } from '../../core/services';

export interface ChannelRow {
  id: string;
  name: string;
  /** Its everyday label (an HFLink label), or ''. */
  label: string;
  use: string;
  source: string;
  ant_rx: number;
  ant_tx: number;
  /** Its service (`service`, `world` for one release); '' when the core gives none. */
  service: string;
  /** The table of record's mode for it (USB, ...), or '' when the table has no such row. */
  mode: string;
  /** A row of the station controller's table of record. */
  inRecord: boolean;
  /** In the core's plan (false: a row of the table the core has not loaded yet). */
  held: boolean;
  /** false: a row of the table whose label is not a designator the core takes, so no reload loads it. */
  loadable: boolean;
}

export const SOURCE_RECORD = 'table of record';

/** The Source column: the table of record, the table's row edited by hand, or the core's own word. */
export function sourceText(r: Pick<ChannelRow, 'source' | 'inRecord' | 'held' | 'loadable'>): string {
  if (!r.held) return r.loadable ? t('channels-source.not-loaded') : t('channels-source.not-designator');
  if (r.inRecord) return r.source === SOURCE_RECORD ? SOURCE_RECORD : t('channels-source.edited');
  return r.source || t('settings.none');
}

/** channels_list's `record`: the table of record's state, as one line (no frequency in it). */
export function recordText(r: { ok: boolean; record?: unknown } | null): string {
  if (!r?.ok) return '';
  const o = r.record;
  if (!o || typeof o !== 'object') return t('channels-record.not-asked');
  const x = o as Record<string, unknown>;
  const state = safeText(x.state);
  if (state !== SOURCE_RECORD) return t('channels-record.none', { why: safeText(x.why) || state || t('channels-record.no-reason') });
  const n = typeof x.count === 'number' && Number.isFinite(x.count) ? Math.max(0, Math.floor(x.count)) : 0;
  const at = safeText(x.loaded_at);
  const refused = Array.isArray(x.refused) ? x.refused.map((f) => safeText((f as Record<string, unknown>)?.file)).filter(Boolean) : [];
  return t('channels-record', { n, read: at ? t('channels-record.read', { at }) : '', refused: refused.length ? t('channels-record.refused', { files: refused.join(' ') }) : '' });
}

const ant = (v: unknown) => (v === 2 || v === '2' ? 2 : 1);

/** The antenna ports a channel can name (ant_rx, ant_tx): data, so each option's value is its text. */
const ANTENNA_PORTS = ['1', '2'] as const;

/** channels_list's channels as rows; every text through safeText. */
export function channelRows(r: { ok: boolean; channels?: unknown } | null): ChannelRow[] {
  if (!r?.ok || !Array.isArray(r.channels)) return [];
  const out: ChannelRow[] = [];
  for (const x of r.channels) {
    if (!x || typeof x !== 'object') continue;
    const o = x as Record<string, unknown>;
    const name = safeText(o.name);
    if (!name) continue;
    const service = itemService(o);
    // A channel the table of record holds in two services is listed once per service (core 40807ee): the row's key is both.
    out.push({
      id: `${name} (${service || 'no service'})`, name, label: safeText(o.label), use: safeText(o.use), source: safeText(o.source), ant_rx: ant(o.ant_rx), ant_tx: ant(o.ant_tx), service,
      mode: safeText(o.mode), inRecord: o.in_record === true, held: o.held !== false, loadable: o.loadable !== false,
    });
  }
  return out;
}

const COLS = (): Column<ChannelRow>[] => [
  { head: t('channels-col.designator'), cell: (r) => r.name },
  { head: t('channels-col.label'), cell: (r) => r.label || t('settings.none') },
  { head: t('channels-col.use'), cell: (r) => r.use || t('settings.none') },
  { head: t('channels-col.service'), cell: (r) => r.service || '?' },
  { head: t('channels-col.mode'), cell: (r) => r.mode || t('settings.none') },
  { head: t('channels-col.ant-rx'), cell: (r) => String(r.ant_rx), right: true },
  { head: t('channels-col.ant-tx'), cell: (r) => String(r.ant_tx), right: true },
  { head: t('channels-col.source'), cell: (r) => sourceText(r) },
];

type Edit = { old: Pick<ChannelRow, 'name' | 'service' | 'ant_tx' | 'inRecord'> | null; name: string; label: string; use: string; ant_rx: string; ant_tx: string; service: string };

type OpenEdit = Edit & { instance: symbol };

const editOf = (r: ChannelRow | null, newService = ''): OpenEdit => ({
  instance: Symbol(), old: r, name: r?.name ?? '', label: r?.label ?? '', use: r?.use ?? '', ant_rx: String(r?.ant_rx ?? 1), ant_tx: String(r?.ant_tx ?? 1),
  service: r ? r.service : newService,
});

/** The boxes as a channel_put, or why not. A refusal names the field only. */
export function channelOf(e: Edit, names: string[], services: readonly ServiceRow[] = []): ChannelEdit | string {
  const name = e.name.trim().toUpperCase();
  if (!designatorOk(name)) return designatorRule();
  const service = serviceKey(e.service);
  if (!service) return t('channels-problem.service');
  if (!services.some((x) => x.service === service)) return t('channels-problem.service-table', { service: safeText(service) });
  if (e.old?.inRecord && service !== e.old.service) return t('channels-problem.service-record', { name: e.old.name });
  if (!e.old && names.includes(name)) return t('channels-problem.exists', { name });
  const label = e.label.trim().toUpperCase();
  if (label && !labelOk(label)) return labelRule();
  const use = e.use.trim().toUpperCase();
  if (use.length > 40 || !/^[A-Z0-9 ,/-]*$/.test(use)) return t('channels-problem.use');
  return { name, label, use, ant_rx: Number(e.ant_rx) === 2 ? 2 : 1, ant_tx: Number(e.ant_tx) === 2 ? 2 : 1, service };
}

export function Channels() {
  const { api, ask, dispatch, say, state } = useFrame();
  const list = useBackoffPolled(useCallback(() => api.channels_list(), [api]), SETTINGS_POLL_MS, state.link);
  const shown = list.reply && !list.reply.ok && list.last ? list.last : list.reply;
  const avail = availability(shown, 'channels_list');
  const rows = channelRows(shown);
  const sv = stationServices(state.radio.services);
  // A new channel starts in the one service this station sends in, else none (a pick is needed).
  const one = sendable(sv.list);
  const newService = one.length === 1 ? one[0].service : '';
  const [selId, setSelId] = useRemembered<string | null>('channels.sel', null);
  const sel = selId === null ? -1 : rows.findIndex((r) => r.id === selId);
  const [edit, setEdit] = useState<OpenEdit | null>(null);
  useEffect(() => {
    if (edit) document.querySelector<HTMLElement>('[data-first="1"]')?.focus();
  }, [edit?.old?.name, edit === null]);

  const after = () => void list.load();
  const cur = sel >= 0 ? rows[sel] : undefined;
  const none = () => say(t('channels-say.pick'), true);
  const notHeld = (r: ChannelRow) => say(r.loadable ? t('channels-say.not-held', { name: r.name }) : t('channels-say.not-held-label', { name: r.name }), true);
  const open = (r: ChannelRow) => (r.held ? setEdit(editOf(r)) : notHeld(r));
  const remove = (r: ChannelRow) => {
    if (!r.held) return notHeld(r);
    if (r.inRecord) return say(t('channels-say.record-remove', { name: r.name }), true);
    askChannelRemove(ask, api, r.name, after);
  };
  const save = () => {
    if (!edit) return;
    const c = channelOf(edit, rows.map((r) => r.name), sv.list);
    if (typeof c === 'string') return say(t('channels-say.not-saved', { why: c }), true);
    askChannelPut(ask, api, c, edit.old, () => {
      setEdit((current) => {
        if (current === edit) return null;
        // The previous save can finish while the operator is editing again. For the same
        // channel, use what was saved as the basis for the next confirmation.
        if (current?.instance !== edit.instance || current.name.trim().toUpperCase() !== c.name) return current;
        return { ...current, old: { name: c.name, service: c.service, ant_tx: c.ant_tx, inRecord: edit.old?.inRecord ?? false } };
      });
      after();
    });
  };
  const back: Action = act('channels', edit ? 'close' : 'back', () => (edit ? setEdit(null) : dispatch({ type: 'back' })), edit ? { closesBox: true as const } : {});
  const actions: Action[] = edit ? [
    act('channels', 'save', save, { changes: true }),
    back,
  ] : [
    act('channels', 'add', () => (avail.ok ? setEdit(editOf(null, newService)) : say(t('channels-say.cant-add', { why: avail.why }), true)), { changes: true }),
    act('channels', 'edit', () => (cur ? open(cur) : none()), { changes: true }),
    act('channels', 'remove', () => (cur ? remove(cur) : none()), { changes: true }),
    act('channels', 'reload', () => (avail.ok ? askChannelsReload(ask, api, after) : say(t('channels-say.cant-reload', { why: avail.why }), true)), { changes: true }),
    act('channels', 'reread', () => void readAgain(say, t('channels-say.what'), [list.load()])),
    back,
    ...moveActions(sel, rows.length, (i) => setSelId(rows[i]?.id ?? null)),
  ];
  useActions(actions);
  const enter = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.ctrlKey) {
      e.preventDefault();
      save();
    }
  };
  return (
    <section className={state.link === 'up' ? css.screen : `${css.screen} ${css.stale}`} data-testid="screen-CHANNELS">
      <h1 data-testid="channels-title" className={css.h1} {...tt('channels-title')} />
      {edit && (
        <div className={css.panel} data-testid="channels-edit">
          <div data-testid="channels-edit-title" className={css.panelTitle} {...(edit.old ? tt('channels-edit-title.of', { name: edit.old.name }) : tt('channels-edit-title.new'))} />
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.5em 2ch' }}>
            <label data-text-id="channels-edit-designator-label" data-testid="channels-edit-designator-label" className={css.fieldLabel}>{t('channels-edit-designator-label')}{' '}
              <input data-first={edit.old ? undefined : '1'} data-testid="f-name" className={css.input} style={{ width: '14ch' }} value={edit.name} readOnly={edit.old !== null}
                spellCheck={false} autoComplete="off" onChange={(e) => setEdit({ ...edit, name: e.target.value })} onKeyDown={enter} />
            </label>
            <label data-text-id="channels-edit-label-label" data-testid="channels-edit-label-label" className={css.fieldLabel}>{t('channels-edit-label-label')}{' '}
              <input data-first={edit.old ? '1' : undefined} data-testid="f-label" className={css.input} style={{ width: '18ch' }} value={edit.label}
                spellCheck={false} autoComplete="off" onChange={(e) => setEdit({ ...edit, label: e.target.value })} onKeyDown={enter} />
            </label>
            <label data-text-id="channels-edit-use-label" data-testid="channels-edit-use-label" className={css.fieldLabel}>{t('channels-edit-use-label')}{' '}
              <input data-testid="f-use" className={css.input} style={{ width: '12ch' }} value={edit.use}
                spellCheck={false} autoComplete="off" onChange={(e) => setEdit({ ...edit, use: e.target.value })} onKeyDown={enter} />
            </label>
            <label data-text-id="channels-edit-service-label" data-testid="channels-edit-service-label" className={css.fieldLabel}>{t('channels-edit-service-label')}{' '}
              <select data-testid="f-service" className={css.input} value={edit.service} disabled={!!edit.old?.inRecord} onChange={(e) => setEdit({ ...edit, service: e.target.value })} onKeyDown={enter}>
                {!sv.list.some((x) => x.service === edit.service) && <option value="" {...tt('channels-edit-service.pick')} />}
                {sv.list.map((x) => <option key={x.service} value={x.service}>{x.name}</option>)}
              </select>
            </label>
            <label data-text-id="channels-edit-ant-rx-label" data-testid="channels-edit-ant-rx-label" className={css.fieldLabel}>{t('channels-edit-ant-rx-label')}{' '}
              <select data-testid="f-ant_rx" className={css.input} value={edit.ant_rx} onChange={(e) => setEdit({ ...edit, ant_rx: e.target.value })} onKeyDown={enter}>
                {ANTENNA_PORTS.map((n) => <option key={n} value={n}>{n}</option>)}
              </select>
            </label>
            <label data-text-id="channels-edit-ant-tx-label" data-testid="channels-edit-ant-tx-label" className={css.fieldLabel}>{t('channels-edit-ant-tx-label')}{' '}
              <select data-testid="f-ant_tx" className={css.input} value={edit.ant_tx} onChange={(e) => setEdit({ ...edit, ant_tx: e.target.value })} onKeyDown={enter}>
                {ANTENNA_PORTS.map((n) => <option key={n} value={n}>{n}</option>)}
              </select>
            </label>
          </div>
        </div>
      )}
      {!avail.ok && <p className={avail.missing ? css.dim : css.errorText} data-testid="channels-why">{avail.why}</p>}
      {avail.ok && <p className={css.dim} data-testid="channels-record" data-text-id={textIdOf(recordText(shown))}>{recordText(shown)}</p>}
      <MsgList testid="channels" rows={rows} columns={COLS()} sel={sel} onSelect={(i) => setSelId(rows[i]?.id ?? null)}
        onOpen={(i) => { setSelId(rows[i]?.id ?? null); if (rows[i]) open(rows[i]); }}
        empty={avail.ok ? t('channels.empty') : t('channels.nothing')} />
      <p data-testid="channels-hint" className={css.dim} {...tt('channels-hint')} />
    </section>
  );
}
