// First start (SETUP): the only screen a box with no call shows (coordinator ruling on W1,
// point 8). It draws the core's SETUP form (form_get), checks it as typed (form_check) and sets
// the call with form_submit, which runs setup_station (docs/api.md "First start"; checked
// against appliance-core 76390b1, which serves these calls in setup mode for SETUP only). A
// core that serves no form gets one field and setup_station itself.
//
// One decision on the panel: the call. Setting it is one question with a keyboard y, because it
// can't be changed here once set; the box then makes its keys and card. A secret field is never
// drawn (fieldSecret). The fingerprint is shown to be read aloud; the card text never is.

import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { useActions, useFrame } from '../state/context';
import { fieldSecret, blindNote } from '../core/secrets';
import type { CoreReply } from '../core/types';
import { unknownSend } from '../confirm/controller';
import css from '../frame/frame.module.css';
import { t, tt } from '../sheet';
import { act } from './settings/keytab';

export const SETUP_FORM_ID = 'SETUP';

export interface SetupField {
  key: string;
  label: string;
  kind?: string;
  required?: boolean;
  upper?: boolean;
  secret?: boolean;
  check?: string;
  max?: number;
  help?: string;
  value?: string;
  has_value?: boolean;
  again?: string;
  _blind?: boolean;
}

interface Problem {
  field: string;
  problem: string;
}

/** The field a core without forms asks for: setup_station's call. */
export const callOnly = (): SetupField[] => [{
  key: 'call', label: t('setup-call-only.label'), required: true, upper: true, max: 16,
  help: t('setup-call-only.help'),
}];

/** The line the act leaves on the help line: the call, and the fingerprint to read aloud. */
export function setupNote(r: CoreReply, call: string): { text: string; error?: boolean } {
  if (r.delivery === 'unknown') {
    // The core closes the port when it starts the station; a lost reply may still have set it.
    return { text: t('setup-note.unknown', { unknown: unknownSend().split(':')[0] }), error: true };
  }
  if (!r.ok) {
    const p = Array.isArray(r.problems) ? (r.problems as Problem[]).map((x) => x.problem).join('; ') : '';
    return { text: t('setup-note.not-set', { why: p || String(r.error ?? t('settings.no-reply')) }), error: true };
  }
  const res = (r.result && typeof r.result === 'object' ? r.result : r) as Record<string, unknown>;
  const fp = String(res.fingerprint ?? '');
  return { text: t('setup-note.done', { call: String(res.call ?? call), fingerprint: fp ? t('setup-note.fingerprint', { fingerprint: fp }) : '' }) };
}

export function Setup() {
  const { api, ask, dispatch, runKey, state } = useFrame();
  const [fields, setFields] = useState<SetupField[] | null>(null);
  const [form, setForm] = useState<{ title: string; summary: string; fixed: { key: string; value: string }[] } | null>(null);
  const [withForm, setWithForm] = useState(true);
  const [blind, setBlind] = useState(false);
  const [vals, setVals] = useState<Record<string, string>>({});
  const [problems, setProblems] = useState<Problem[]>([]);
  const live = useRef(true);

  useEffect(() => {
    live.current = true;
    api.form_get({ form: SETUP_FORM_ID }).then((r) => {
      if (!live.current) return;
      const fs = r.ok && Array.isArray(r.fields) ? (r.fields as SetupField[]).filter((f) => f && typeof f.key === 'string') : null;
      if (fs && fs.length) {
        setFields(fs);
        setForm({ title: String(r.title ?? t('setup-title.default')), summary: String(r.summary ?? ''), fixed: Array.isArray(r.fixed) ? (r.fixed as { key: string; value: string }[]) : [] });
        setVals(Object.fromEntries(fs.map((f) => [f.key, fieldSecret(f, fs) ? '' : String(f.value ?? '')])));
      } else if (r.ok) {
        // A SETUP form we can't read: every typed field hidden, as gale-term does.
        setBlind(true);
        setWithForm(false);
        setFields(callOnly().map((f) => ({ ...f, _blind: true })));
      } else {
        // No forms on this core: the one field setup_station takes.
        setWithForm(false);
        setFields(callOnly());
      }
    });
    return () => {
      live.current = false;
    };
  }, [api]);

  // The cursor is in the first field from the first frame: a layout effect, so it is there when
  // the field is, not after a later passive flush (#12: a test and a fast typist saw the body).
  useLayoutEffect(() => {
    document.querySelector<HTMLElement>('[data-testid^="setup-f-"]')?.focus();
  }, [fields]);

  const all = fields ?? [];
  const fieldsToSend = () => ({ form: SETUP_FORM_ID, ...vals });
  const call = (vals.call ?? '').trim();

  const checkTyped = async () => {
    if (!withForm || !fields) return;
    const r = await api.form_check(fieldsToSend());
    if (live.current && r.ok) setProblems(Array.isArray(r.problems) ? (r.problems as Problem[]) : []);
  };

  // The call is set: the STATION screen shows it and the fingerprint once the station is up.
  const firstStartDone = (r: CoreReply, c: string) => {
    if (!r.ok) return;
    const res = (r.result && typeof r.result === 'object' ? r.result : r) as Record<string, unknown>;
    dispatch({ type: 'firstStart', done: { call: String(res.call ?? c), fingerprint: String(res.fingerprint ?? ''), next: String(res.next ?? r.next ?? '') } });
  };

  const submit = () => {
    if (!fields) return;
    if (withForm) {
      ask({
        title: t('setup-ask.title', { call: call || '?' }),
        lines: [t('setup-ask.l1', { call: call || '?' }), t('setup-ask.l2')],
        question: t('setup-ask.ask'),
        refused: t('setup-ask.refused'),
        // The SETUP form runs setup_station (0fb6c5b forms/SETUP.form:7): keys and a card, no traffic.
        notTraffic: 'SETUP runs setup_station: it makes the station keys and card and queues nothing',
        check: async () => {
          const r = await api.form_check(fieldsToSend());
          if (!r.ok) return { ok: false, text: t('setup-note.not-set', { why: String(r.error ?? t('settings.no-reply')) }) };
          const ps = Array.isArray(r.problems) ? (r.problems as Problem[]) : [];
          if (live.current) setProblems(ps);
          if (r.ready === true) return { ok: true };
          const first = ps[0];
          const f = all.find((x) => x.key === first?.field);
          return { ok: false, text: first ? t('setup-ask.problem', { field: f?.label ?? first.field, problem: first.problem }) : t('setup-ask.not-ready') };
        },
        act: async () => {
          const r = await api.form_submit(fieldsToSend());
          if (!r.ok && Array.isArray(r.problems) && live.current) setProblems(r.problems as Problem[]);
          firstStartDone(r, call);
          return setupNote(r, call);
        },
      });
    } else {
      ask({
        title: t('setup-ask.title', { call: call || '?' }),
        lines: [t('setup-ask.l1', { call: call || '?' }), t('setup-ask.l2')],
        question: t('setup-ask.ask'),
        refused: t('setup-ask.refused'),
        check: async () => (call ? { ok: true } : { ok: false, text: t('setup-ask.needed') }),
        act: async () => {
          const r = await api.setup_station(call);
          firstStartDone(r, call);
          return setupNote(r, call);
        },
      });
    }
  };

  useActions([
    act('setup', 'set', submit, { changes: true }),
  ]);

  const problemFor = (k: string) => problems.find((p) => p.field === k);

  return (
    <section className={state.link === 'up' ? css.screen : `${css.screen} ${css.stale}`} data-testid="screen-first-run">
      <h1 data-testid="setup-title" className={css.h1} {...tt('setup-title', { title: form?.title ?? t('setup-title.default') })} />
      <p data-testid="setup-summary">{form?.summary || t('setup-summary')}</p>
      {blind && <p className={css.errorText} data-testid="blind-note">{blindNote()}</p>}
      {fields === null ? <p data-testid="setup-reading" className={css.dim} {...tt('setup-reading')} /> : (
        <div className={css.form}>
          {all.map((f) => {
            const secret = fieldSecret(f, all);
            const p = problemFor(f.key);
            return [
              <label data-testid="setup-field-label" key={`l-${f.key}`} className={css.fieldLabel} htmlFor={`setup-${f.key}`}>{f.label}</label>,
              <input key={`i-${f.key}`} id={`setup-${f.key}`} data-testid={`setup-f-${f.key}`} className={secret ? `${css.input} ${css.secret}` : css.input}
                autoComplete="off" spellCheck={false} maxLength={f.max ?? undefined} value={vals[f.key] ?? ''}
                placeholder={secret && f.has_value ? t('setup-secret.placeholder') : undefined}
                onFocus={() => dispatch({ type: 'hover', help: t('setup-field.help', { label: f.label, help: String(f.help ?? '').replace(/\n/g, ' ') }) })}
                onBlur={() => void checkTyped()}
                onChange={(e) => setVals({ ...vals, [f.key]: f.upper ? e.target.value.toUpperCase() : e.target.value })}
                onKeyDown={(e) => {
                  // Enter goes through the frame's checks, as Ctrl+Enter does (review N5).
                  if (e.key === 'Enter' && !e.ctrlKey && !e.altKey) {
                    e.preventDefault();
                    runKey('Ctrl+Enter');
                  }
                }} />,
              p ? <div key={`p-${f.key}`} className={css.issue} data-testid={`setup-problem-${f.key}`} {...tt('setup-problem', { label: f.label, problem: p.problem })} /> : null,
            ];
          })}
        </div>
      )}
      {form && form.fixed.length > 0 && (
        <table className={css.shown} data-testid="setup-fixed">
          <caption data-testid="setup-fixed-caption" {...tt('setup-fixed-caption')} />
          <tbody>{form.fixed.map((x) => <tr key={x.key}><th data-testid="setup-fixed-key">{x.key}</th><td data-testid="setup-fixed-value">{fieldSecret({ key: x.key }) ? t('setup-secret.placeholder') : String(x.value)}</td></tr>)}</tbody>
        </table>
      )}
      <p data-testid="setup-enter-hint" className={css.dim} {...tt('setup-enter-hint')} />
    </section>
  );
}
