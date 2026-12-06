// What the settings screens share: the settings list read (backing off on "unknown cmd", as RX
// LOG's calls do), the setting table, and the one-row editor.

import { useCallback } from 'react';
import type { Api } from '../../core/api';
import css from '../../frame/frame.module.css';
import { useBackoffPolled } from '../rxlog/poll';
import { MsgList, type Column } from '../msg/MsgList';
import { rangeText, valueText, type Setting } from './rows';
import { t, textIdOf, tt } from '../../sheet';

/** How often the settings screens read again: values set elsewhere (another client) show. */
export const SETTINGS_POLL_MS = 30_000;

/** settings_list for one group or all, every SETTINGS_POLL_MS; RX_BACKOFF_MS after "unknown cmd". */
export function useSettingsList(api: Api, group: string | undefined, link: unknown) {
  return useBackoffPolled(useCallback(() => api.settings_list(group ? { group } : {}), [api, group]), SETTINGS_POLL_MS, link);
}

export const SETTING_COLS = (groupLabel: (g: string) => string, withGroup: boolean): Column<Setting>[] => [
  ...(withGroup ? [{ head: t('setting-col.group'), cell: (r: Setting) => groupLabel(r.group) }] : []),
  { head: t('setting-col.setting'), cell: (r) => r.label },
  { head: t('setting-col.value'), cell: (r) => (r.type === 'action' ? (actionWhere(r) ?? t('settings.none')) : `${valueText(r)}${r.pendingRestart ? t('setting-col.next-start') : ''}`) },
  { head: t('setting-col.may-be'), cell: (r) => (r.locked ? t('settings.none') : rangeText(r)) },
  // Class and gate in one column, so the table fits 1280x720: "locked", or "operator, confirm".
  { head: t('setting-col.class-gate'), cell: (r) => (r.locked ? t('setting-col.locked') : t('setting-col.operator', { gate: r.gate })) },
];

export function SettingTable({ rows, sel, onSelect, onOpen, testid, groupLabel, withGroup = true, empty }: {
  rows: Setting[]; sel: number; onSelect: (n: number) => void; onOpen: (n: number) => void; testid: string;
  groupLabel: (g: string) => string; withGroup?: boolean; empty: string;
}) {
  return (
    <MsgList rows={rows} columns={SETTING_COLS(groupLabel, withGroup)} sel={sel} onSelect={onSelect} onOpen={onOpen} testid={testid} empty={empty}
      rowClass={(r) => (r.locked ? css.dim : undefined)} />
  );
}

/** Where an action row is set (the core's `call`): the service calls box, or KEYS. */
export function actionWhere(s: Setting): string | null {
  if (s.type !== 'action') return null;
  if (/identity_set/.test(s.call)) return t('setting-where.calls');
  if (/cipher_/.test(s.call)) return t('setting-where.keys');
  return s.call ? t('settings.set-with', { call: s.call }) : null;
}

/** The picked row in words: help, the core's warning, where its value came from, its default, when it applies. */
export function SettingDetail({ s }: { s: Setting | undefined }) {
  if (!s) return null;
  const bits = [
    s.help,
    s.warning ? t('setting-detail.warning', { warning: s.warning }) : '',
    s.type === 'action' ? '' : t('setting-detail.from', {
      source: s.source || '?', def: s.def ? t('setting-detail.default', { def: s.def }) : '', applies: t(s.applies === 'now' ? 'setting-detail.at-once' : 'setting-detail.at-next-start'),
      pending: s.pendingRestart ? t('setting-detail.pending') : '',
    }),
  ].filter(Boolean);
  return <p className={css.dim} data-testid="setting-detail">{bits.join(' ')}</p>;
}

/** The box for one row's new value: a list for choices and on/off, a line for the rest. Enter asks. */
export function SettingEditor({ s, value, onChange, onEnter }: { s: Setting; value: string; onChange: (v: string) => void; onEnter: () => void }) {
  const enter = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.ctrlKey) {
      e.preventDefault();
      onEnter();
    }
  };
  return (
    <div className={css.panel} data-testid="setting-edit">
      <div data-testid="setting-edit-title" className={css.panelTitle} {...tt('setting-edit-title', { label: s.label, value: valueText(s) })} />
      <label data-testid="setting-edit-value-label" className={css.fieldLabel} htmlFor="f-setting" {...tt('setting-edit-value-label', { range: rangeText(s) })} />{' '}
      {s.type === 'bool' || s.type === 'choice' ? (
        <select id="f-setting" data-first="1" data-testid="f-setting" className={css.input} value={value} onChange={(e) => onChange(e.target.value)} onKeyDown={enter}>
          {s.choices.map((c) => <option key={c} value={c}>{c}</option>)}
        </select>
      ) : (
        <input id="f-setting" data-first="1" data-testid="f-setting" className={css.input} style={{ width: '40ch' }} value={value} spellCheck={false} autoComplete="off"
          onChange={(e) => onChange(e.target.value)} onKeyDown={enter} />
      )}
      {s.unit && <span data-testid="setting-edit-unit" className={css.dim}> {s.unit}</span>}
    </div>
  );
}

export interface FieldDef {
  key: string;
  label: string;
  width?: number;
  /** A list to pick from in place of a line. */
  choices?: string[];
  /** A choice's words, when its value is a key (a service's display name). */
  choiceLabel?: (c: string) => string;
  /** The record's key, fixed once it exists: shown, not typed. */
  fixed?: boolean;
  /** Grey text in an empty box: what goes there. */
  hint?: string;
}

/** A record's boxes, prefilled for an edit. Enter in any box asks (Ctrl+Enter, the screen's Save). */
export function RecordPanel({ title, fields, values, onChange, onEnter, testid }: {
  title: string; fields: FieldDef[]; values: Record<string, string>; onChange: (v: Record<string, string>) => void; onEnter: () => void; testid: string;
}) {
  const enter = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.ctrlKey) {
      e.preventDefault();
      onEnter();
    }
  };
  const first = fields.find((f) => !f.fixed)?.key;
  return (
    <div className={css.panel} data-testid={testid}>
      <div data-testid="edit-panel-title" className={css.panelTitle} {...tt('edit-panel-title', { title })} />
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.5em 2ch' }}>
        {fields.map((f) => (
          <label data-testid="edit-panel-field-label" data-text-id={textIdOf(f.label)} key={f.key} className={css.fieldLabel}>{f.label}{' '}
            {f.choices ? (
              <select data-first={f.key === first ? '1' : undefined} data-testid={`f-${f.key}`} className={css.input} value={values[f.key] ?? ''} disabled={f.fixed}
                onChange={(e) => onChange({ ...values, [f.key]: e.target.value })} onKeyDown={enter}>
                {f.choices.map((c) => <option key={c} value={c}>{f.choiceLabel ? f.choiceLabel(c) : c}</option>)}
              </select>
            ) : (
              <input data-first={f.key === first ? '1' : undefined} data-testid={`f-${f.key}`} className={css.input} style={{ width: `${f.width ?? 16}ch` }}
                value={values[f.key] ?? ''} readOnly={f.fixed} placeholder={f.hint} spellCheck={false} autoComplete="off"
                onChange={(e) => onChange({ ...values, [f.key]: e.target.value })} onKeyDown={enter} />
            )}
          </label>
        ))}
      </div>
    </div>
  );
}
