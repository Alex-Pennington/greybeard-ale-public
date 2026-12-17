// BBS-SETUP, Answer by itself (MACHINE MODE): a Station screen (spec gale-web-screens.md section
// 8; gale-term-mm-bbs-screens.md v1.2 BBS-SETUP; gale-term draw_bbs / bbs_key as built).
//
// The settings bbs_get gives, one per row. Up and Down pick a field (nothing is picked until the
// operator moves or clicks). Enter or Space changes it on the screen only: a yes/no flips, a
// choice moves on, a number or a call opens a box in place. A changed field is marked *. s saves
// the changed fields, and only those, after one question (acts.ts askBbsSave); turning machine
// mode ON is the protected question. P purges old messages after its dry run (askPurge). g reads
// the settings again and drops what was changed here. If bbs_get can't be read, nothing can be
// saved.

import { keyingOf, standingByServiceText } from '../../core/scanner';
import { useCallback, useEffect, useRef, useState } from 'react';
import { useActions, useFrame, type Action, type Keypress } from '../../state/context';
import css from '../../frame/frame.module.css';
import { moveActions } from '../msg/common';
import type { CoreReply } from '../../core/types';
import { BBS_FIELDS, draftAfterSave, draftOf, machineOnText, parseField, valueTag, valueText, type BbsValues } from './fields';
import { askBbsSave, askPurge, bbsChanges } from './acts';
import { doMachineOff } from './direct';
import { keyDef } from './keydef';
import { t, textIdOf, tt } from '../../sheet';

type Panel = { kind: 'edit'; key: string; text: string } | { kind: 'purge'; text: string } | null;

export function BbsSetup() {
  const { api, ask, dispatch, state, say, runKey, questionOpen } = useFrame();
  const [held, setHeld] = useState<CoreReply | null>(null);
  const [draft, setDraft] = useState<BbsValues>({});
  const [error, setError] = useState('');
  const [selKey, setSelKey] = useState<string | null>(null);
  const [panel, setPanel] = useState<Panel>(null);
  const live = useRef(true);

  // keep: false takes the core's values (open, g); true keeps the draft whole; a draft (the one a
  // save was asked with) takes the core's values but keeps each field changed since (draftAfterSave).
  const load = useCallback(async (keep: boolean | BbsValues) => {
    const r = await api.bbs_get();
    if (!live.current) return;
    if (!r.ok) {
      setHeld(null);
      setError(t('bbs-setup.unread', { why: String(r.error ?? t('bbs.no-reply')) }));
      return;
    }
    setError('');
    setHeld(r);
    if (keep === false) setDraft(draftOf(r));
    else if (keep !== true) setDraft((now) => draftAfterSave(draftOf(r), keep, now));
  }, [api]);

  useEffect(() => {
    live.current = true;
    void load(false);
    return () => {
      live.current = false;
    };
  }, [load]);

  useEffect(() => {
    if (panel) document.querySelector<HTMLElement>('[data-first="1"]')?.focus();
  }, [panel?.kind]);

  const heldVals = held ? draftOf(held) : {};
  const changes = held ? bbsChanges(heldVals, draft) : {};
  const sel = selKey === null ? -1 : BBS_FIELDS.findIndex((f) => f.key === selKey);
  const cur = sel >= 0 ? BBS_FIELDS[sel] : undefined;
  // The row picked now, for a key the frame runs before React draws the new selection (a double
  // click selects, then runs Enter through the frame, which hands it the keypress).
  const picked = useRef<number | null>(null);
  const select = (i: number) => {
    picked.current = i;
    setSelKey(BBS_FIELDS[i]?.key ?? null);
  };

  const change = (i: number, k: Keypress) => {
    const f = BBS_FIELDS[i];
    if (!f) return say(t('bbs-setup.pick-field'), true);
    if (!held) return say(t('bbs-setup.not-read'), true);
    if (f.kind === 'fixed') return say(t('bbs-setup.fixed', { label: f.label.trim() }));
    const v = draft[f.key];
    // Machine mode OFF goes at once (coordinator ruling on W3, point 2); ON waits for s and its question.
    if (f.key === 'machine_mode' && held.machine_mode === true) {
      void doMachineOff(api, k, say, () => void load(true).then(() => setDraft((d) => ({ ...d, machine_mode: false }))));
      return;
    }
    if (f.kind === 'bool') setDraft({ ...draft, [f.key]: !v });
    else if (f.kind === 'choice') {
      const vals = (f.choices ?? []).map(([k]) => k);
      setDraft({ ...draft, [f.key]: vals[(vals.indexOf(String(v)) + 1) % vals.length] });
    } else setPanel({ kind: 'edit', key: f.key, text: v === undefined ? '' : String(v) });
  };

  const afterSave = (reply: CoreReply) => {
    // Compare edits against the saved values immediately. Missing fields wait for the reload.
    if (reply.ok && live.current) setHeld((prev) => prev && { ...prev, ...reply });
    void load(draft);
  };

  const applyEdit = () => {
    if (panel?.kind !== 'edit') return;
    const f = BBS_FIELDS.find((x) => x.key === panel.key)!;
    const p = parseField(f, panel.text);
    if (!p.ok) return say(p.why, true);
    setDraft({ ...draft, [f.key]: p.value });
    setPanel(null);
    say(t('bbs-setup.set-done', { label: f.label.trim(), value: valueText(f.key, p.value) }));
  };

  const startPurge = () => {
    if (panel?.kind !== 'purge') return;
    const days = panel.text.trim();
    if (days && !(/^\d+$/.test(days) && Number(days) >= 1 && Number(days) <= 3650)) return say(t('bbs-setup.days'), true);
    setPanel(null);
    askPurge(ask, api, days ? Number(days) : undefined, () => void load(true));
  };

  const back: Action = { ...keyDef('bbs-setup', panel ? 'close' : 'back'), run: () => (panel ? setPanel(null) : dispatch({ type: 'back' })) };
  const actions: Action[] = panel?.kind === 'edit'
    ? [{ ...keyDef('bbs-setup', 'set-it'), run: applyEdit }, back]
    : panel?.kind === 'purge'
      ? [{ ...keyDef('bbs-setup', 'count-ask'), changes: true, run: startPurge }, back]
      : [
        { ...keyDef('bbs-setup', 'change'), run: (k) => change(picked.current ?? sel, k) },
        { ...keyDef('bbs-setup', 'flip'), bar: false, run: (k) => (cur && (cur.kind === 'bool' || cur.kind === 'choice') ? change(picked.current ?? sel, k) : undefined) },
        { ...keyDef('bbs-setup', 'save'), changes: true, run: () => (held ? askBbsSave(ask, api, heldVals, draft, afterSave, say) : say(t('bbs-setup.not-saved'), true)) },
        { ...keyDef('bbs-setup', 'purge'), changes: true, run: () => setPanel({ kind: 'purge', text: String(draft.purge_days ?? heldVals.purge_days ?? '') }) },
        { ...keyDef('bbs-setup', 'again'), run: () => { void load(false); say(t('bbs-setup.read-again')); } },
        back,
        ...moveActions(sel, BBS_FIELDS.length, select),
      ];
  useActions(actions);

  const editField = panel?.kind === 'edit' ? BBS_FIELDS.find((x) => x.key === panel.key) : undefined;
  const enterRuns = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.ctrlKey) {
      e.preventDefault();
      runKey('Ctrl+Enter');
    }
  };
  return (
    <section className={state.link === 'up' ? css.screen : `${css.screen} ${css.stale}`} data-testid="screen-BBS-SETUP">
      <h1 data-testid="bbs-title" className={css.h1} {...tt('bbs-title')} />
      <p data-text-id="bbs-standing" className={css.dim} data-testid="bbs-standing">{t('bbs-standing')}<b>{standingByServiceText(keyingOf(state.status))}</b></p>
      {error && <p className={css.errorText} data-testid="bbs-error">{error}</p>}
      {held && (
        <p className={css.dim} data-testid="bbs-auto" {...tt('bbs-auto', { version: String(held.version ?? ''), auto: held.auto_send === true ? t('bbs-auto.on') : String(held.auto_send_why_not || t('bbs-auto.off')), sent: String(held.auto_sent_last_hour ?? 0) })} />
      )}
      {panel?.kind === 'edit' && editField && (
        <div className={css.panel} data-testid="panel-bbs-edit">
          <div data-testid="panel-bbs-edit-title" className={css.panelTitle} {...tt('panel-bbs-edit-title', { label: editField.label.trim(), help: editField.help })} />
          <input data-first="1" className={css.input} style={{ width: '24ch' }} data-testid="f-bbs-value" value={panel.text} spellCheck={false} autoComplete="off"
            onChange={(e) => setPanel({ ...panel, text: e.target.value })} onKeyDown={enterRuns} />
        </div>
      )}
      {panel?.kind === 'purge' && (
        <div className={css.panel} data-testid="panel-purge">
          <div data-testid="panel-purge-title" className={css.panelTitle} {...tt('panel-purge-title', { days: String(heldVals.purge_days ?? '?') })} />
          <input data-first="1" className={css.input} style={{ width: '8ch' }} data-testid="f-purge-days" value={panel.text} spellCheck={false} autoComplete="off"
            onChange={(e) => setPanel({ kind: 'purge', text: e.target.value })} onKeyDown={enterRuns} />
        </div>
      )}
      {held && (
        <table className={css.list} data-testid="bbs-fields">
          <tbody>
            {BBS_FIELDS.map((f, i) => {
              const v = f.kind === 'fixed' ? held[f.key] : draft[f.key];
              const changed = f.key in changes;
              return (
                <tr key={f.key} className={i === sel ? css.selRow : undefined} aria-selected={i === sel} data-testid={`bbs-row-${f.key}`}
                  onClick={() => !questionOpen && select(i)} onDoubleClick={() => { if (!questionOpen) { select(i); runKey('Enter'); } }}
                  onMouseEnter={() => dispatch({ type: 'hover', help: t('bbs-setup.row-help', { label: f.label.trim(), help: f.help }) })} onMouseLeave={() => dispatch({ type: 'hover', help: null })}>
                  <td data-testid="bbs-field-label" style={{ whiteSpace: 'pre' }}>{f.label}</td>
                  <td data-testid="bbs-field-changed">{changed ? t('bbs-setup.changed-mark') : ''}</td>
                  {f.kind === 'fixed'
                    ? <td className={css.dim} data-testid={`bbs-val-${f.key}`} {...tt(`bbs-field.${f.key}.value`, { value: valueText(f.key, v as unknown) })} />
                    : <td data-testid={`bbs-val-${f.key}`} data-text-id={valueTag(f.key, v as unknown) ?? textIdOf(valueText(f.key, v as unknown))}>{valueText(f.key, v as unknown)}</td>}
                </tr>
              );
            })}
          </tbody>
        </table>
      )}
      {draft.machine_mode === true && <p className={css.errorText} data-testid="bbs-machine-on" data-text-id={textIdOf(machineOnText())}>{machineOnText()}</p>}
      {Object.keys(changes).length > 0 && <p data-testid="bbs-changed" {...tt('bbs-changed', { count: Object.keys(changes).length })} />}
    </section>
  );
}
