import { useCallback, useEffect, useRef, useState } from 'react';
import { bookKey } from '../../core/records';
import type { CoreReply } from '../../core/types';
import { readAgain } from '../../frame/read-again';
import css from '../../frame/frame.module.css';
import { useActions, useFrame, type Action } from '../../state/context';
import { useBackoffPolled } from '../rxlog/poll';
import { looksLikeFreq, safeText } from '../rxlog/rx';
import { SETTINGS_POLL_MS } from '../settings/parts';
import { askDutyOff, askDutyOn, askLogEntry, kindWord, LOG_KINDS } from './acts';
import { maybe, sheetKey } from '../compose/keys';
import { fmt, t, tt } from '../../sheet';

type LogKind = (typeof LOG_KINDS)[number];
type Edit = 'on' | 'off' | 'entry';

function utc(seconds: unknown) {
  if (typeof seconds !== 'number' || seconds <= 0) return '';
  const date = new Date(seconds * 1000);
  if (!Number.isFinite(date.getTime())) return '';
  const [day, time] = date.toISOString().slice(0, 16).split('T');
  return fmt('duty-utc', { date: day, time });
}

function StationLog({ reply }: { reply: CoreReply | null }) {
  if (!reply) return <p data-testid="duty-log-reading" {...tt('duty-log-reading')} />;
  if (!reply.ok) return <p data-testid="duty-log-error" className={css.errorText} {...tt('duty-log-error', { error: safeText(reply.error) })} />;
  const rows = Array.isArray(reply.entries) ? reply.entries as Record<string, unknown>[] : [];
  if (!rows.length) return <p data-testid="duty-log-none" {...tt('duty-log-none')} />;
  return <div className={css.listWrap} role="region" aria-label={t('duty-log-region')} tabIndex={0}>
    <table className={css.list} aria-label={t('duty-log-table')}>
      <thead><tr><th data-testid="duty-log-head-utc" {...tt('duty-log-head-utc')} /><th data-testid="duty-log-head-kind" {...tt('duty-log-head-kind')} /><th data-testid="duty-log-head-net" {...tt('duty-log-head-net')} /><th data-testid="duty-log-head-entry" {...tt('duty-log-head-entry')} /></tr></thead>
      <tbody>{rows.map((row) => {
        const kind = safeText(row.kind);
        return <tr key={String(row.id)}>
          <td data-testid="duty-log-cell-utc">{utc(row.at)}</td>
          <td data-testid="duty-log-cell-kind">{(maybe(`duty-kind.${kind}`) ?? kind) || t('compose-dash-en')}</td>
          <td data-testid="duty-log-cell-net">{[safeText(row.net), row.exercise === true ? t('duty-log-exercise') : ''].filter(Boolean).join(t('duty-log-net-sep')) || t('compose-dash-en')}</td>
          <td data-testid="duty-log-cell-entry" data-text-id="core">{safeText(row.text)}</td>
        </tr>;
      })}</tbody>
    </table>
  </div>;
}

export function Duty() {
  const { state } = useFrame();
  return <DutyScreen key={String(state.training)} />;
}

function DutyScreen() {
  const { api, ask, dispatch, say, state } = useFrame();
  const duty = useBackoffPolled(useCallback(() => api.duty_status(), [api]), SETTINGS_POLL_MS, state.link);
  const log = useBackoffPolled(useCallback(() => api.station_log(), [api]), SETTINGS_POLL_MS, state.link);
  const [edit, setEdit] = useState<Edit | null>(null);
  const [operator, setOperator] = useState('');
  const [kind, setKind] = useState<LogKind>('note');
  const [note, setNote] = useState('');
  const editor = useRef<HTMLDivElement>(null);
  const openedShift = useRef<{ operator: string; since: number } | null>(null);
  useEffect(() => { if (edit) editor.current?.querySelector<HTMLElement>('input, select, textarea')?.focus(); }, [edit]);

  const current = duty.reply;
  const shift = current?.ok && current.on_duty === true && typeof current.operator === 'string' && typeof current.since === 'number'
    ? { operator: current.operator, since: current.since } : null;
  const available = current?.ok && (current.on_duty === false || shift !== null);
  const turnover = current?.ok ? safeText(current.last_turnover) : '';
  const after = () => { void duty.load(); void log.load(); };
  const start = (mode: Edit) => {
    openedShift.current = mode === 'off' ? shift : null;
    setOperator('');
    setKind('note');
    setNote('');
    setEdit(mode);
  };
  const save = () => {
    const entry = note.trim();
    const sign = bookKey(operator);
    if (edit === 'on' && (!sign || new TextEncoder().encode(sign).length > 20)) {
      say(t('duty-say-operator'), true);
      return;
    }
    if (looksLikeFreq(entry) || (edit === 'on' && looksLikeFreq(sign))) {
      say(t('duty-say-freq'), true);
      return;
    }
    if (edit === 'entry' && !entry) {
      say(t('duty-say-text'), true);
      return;
    }
    if (edit === 'on') askDutyOn(ask, api, sign, entry, after);
    if (edit === 'off' && openedShift.current) askDutyOff(ask, api, openedShift.current, entry, after);
    if (edit === 'entry') askLogEntry(ask, api, kind, entry, after);
    setEdit(null);
  };

  const back: Action = { ...sheetKey('duty', 'back'), run: () => dispatch({ type: 'back' }) };
  useActions(edit ? [
    { ...sheetKey('duty', 'save', { changes: true }), run: save },
    { ...sheetKey('duty', 'close', { closesBox: true }), run: () => setEdit(null) },
  ] : [
    { ...sheetKey('duty', 'on', { changes: true,
      unavailable: !available ? t('duty-why-unavailable') : shift ? t('duty-why-on-duty') : undefined }),
      run: () => start('on') },
    { ...sheetKey('duty', 'off', { changes: true, unavailable: shift ? undefined : t('duty-why-no-shift') }), run: () => start('off') },
    { ...sheetKey('duty', 'entry', { changes: true }), run: () => start('entry') },
    { ...sheetKey('duty', 'read-again'), run: () => void readAgain(say, t('duty-read-again'), [duty.load(), log.load()]) },
    back,
  ]);

  return <section className={state.link === 'up' ? css.screen : `${css.screen} ${css.stale}`} data-testid="screen-DUTY">
    <h1 data-testid="duty-title" className={css.h1} {...tt('duty-title')} />
    {!current ? <p data-testid="duty-reading" {...tt('duty-reading')} /> : !available
      ? <p data-testid="duty-error" className={css.errorText} {...tt('duty-error', { error: safeText(current.error) })} />
      : shift ? <p><span data-testid="duty-on-duty" {...tt('duty-on-duty', { operator: safeText(shift.operator) })} /> {utc(shift.since) && <span data-testid="duty-on-since" {...tt('duty-on-since', { since: utc(shift.since) })} />}</p>
      : <p data-testid="duty-nobody" {...tt('duty-nobody')} />}
    {turnover && <p data-testid="duty-last-turnover" {...tt('duty-last-turnover', { turnover })} />}
    {edit && <div ref={editor} className={css.panel}>
      <div data-testid="duty-edit-title" className={css.panelTitle} {...tt(edit === 'on' ? 'duty-edit-title.on' : edit === 'off' ? 'duty-edit-title.off' : 'duty-edit-title.entry')} />
      {edit === 'on' && <label data-text-id="duty-edit-operator-label" data-testid="duty-edit-operator-label" className={css.fieldLabel}>{t('duty-edit-operator-label')} <input data-testid="duty-edit-operator" className={css.input} value={operator}
        onChange={(event) => setOperator(event.target.value)} /></label>}
      {edit === 'entry' && <label data-text-id="duty-edit-kind-label" data-testid="duty-edit-kind-label" className={css.fieldLabel}>{t('duty-edit-kind-label')} <select data-testid="duty-edit-kind" className={css.input} value={kind}
        onChange={(event) => setKind(event.target.value as LogKind)}>
        {LOG_KINDS.map((value) => <option key={value} value={value}>{kindWord(value)}</option>)}
      </select></label>}
      <p><label data-text-id={edit === 'on' ? 'duty-edit-note-label.on' : edit === 'off' ? 'duty-edit-note-label.off' : 'duty-edit-note-label.entry'} data-testid="duty-edit-note-label" className={css.fieldLabel}>{t(edit === 'on' ? 'duty-edit-note-label.on' : edit === 'off' ? 'duty-edit-note-label.off' : 'duty-edit-note-label.entry')}{' '}
        <textarea data-testid="duty-edit-note" className={css.input} rows={3} cols={48} value={note} onChange={(event) => setNote(event.target.value)} />
      </label></p>
    </div>}
    <h2 data-testid="duty-log-title" className={css.h1} {...tt('duty-log-title')} />
    <p data-testid="duty-log-hint" className={css.dim} {...tt('duty-log-hint')} />
    <StationLog reply={log.reply} />
  </section>;
}
