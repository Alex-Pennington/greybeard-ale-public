// TRAINING, Practice traffic (W4): a Station screen (gale-web-screens.md section 7, W4 "training
// mode banner and store"; docs/guide.md, Training mode; gale-term T as built). Training is
// entered and left here only, behind one question each (acts.ts).
//
// It shows training_status: on or off, since when, the sample messages played in, the practice
// net control, and the station's own traffic waiting outside (`real`). Keys: t on or off, R start
// the practice over, g read again. While training is on the title bar says TRAINING on every
// screen and nothing is sent (confirm/gate.ts). When it flips, every screen reads again from the
// store now in use (state/frame.ts flipTraining).

import { useCallback, useEffect, useRef, useState } from 'react';
import { useActions, useFrame, type Action } from '../../state/context';
import type { CoreReply } from '../../core/types';
import css from '../../frame/frame.module.css';
import { askReload, askTraining, notServed as notServedText, realText } from './acts';
import { fmt, t, tt } from '../../sheet';
import { act } from '../settings/keytab';

function sinceText(v: unknown): string {
  const n = Number(v);
  if (!Number.isFinite(n) || n <= 0) return t('settings.none');
  return fmt('training-since', { at: new Date(n * 1000).toISOString().slice(0, 16).replace('T', ' ') });
}

export function Training() {
  const { api, ask, dispatch, state, say } = useFrame();
  const [st, setSt] = useState<CoreReply | null>(null);
  const live = useRef(true);

  const load = useCallback(async () => {
    const r = await api.training_status();
    if (live.current) setSt(r);
    return r;
  }, [api]);

  useEffect(() => {
    live.current = true;
    void load();
    return () => {
      live.current = false;
    };
  }, [load]);

  const after = () => void load();
  const on = st?.ok ? st.on === true : state.training;
  const notServed = st !== null && !st.ok && /^unknown (cmd|command)/i.test(String(st.error ?? ''));
  const actions: Action[] = notServed
    ? []
    : [
      act('training', on ? 'leave' : 'enter', () => askTraining(ask, api, !on, after), { changes: true }),
      act('training', 'again', () => askReload(ask, api, after), { changes: true }),
    ];
  actions.push(
    act('training', 'reread', () => void load().then((r) => !r.ok && say(t('training-say.unread', { err: String(r.error ?? t('settings.no-reply')) }), true))),
    act('training', 'back', () => dispatch({ type: 'back' })),
  );
  useActions(actions);

  return (
    <section className={state.link === 'up' ? css.screen : `${css.screen} ${css.stale}`} data-testid="screen-TRAINING">
      <h1 data-testid="training-title" className={css.h1} {...tt('training-title')} />
      {st === null && <p data-testid="training-reading" className={css.dim} {...tt('settings.reading')} />}
      {notServed && <p className={css.errorText} data-testid="training-not-served">{notServedText()}</p>}
      {st && !st.ok && !notServed && <p data-testid="training-error" className={css.errorText} {...tt('training-say.unread', { err: String(st.error ?? t('settings.no-reply')) })} />}
      {st?.ok && (
        <table className={css.shown} data-testid="training-state">
          <tbody>
            <tr><th data-testid="training-state-head-on" {...tt('training-state-head-on')} /><td data-testid="training-on" {...(on ? tt('training-on.on') : tt('training-on.off'))} /></tr>
            <tr><th data-testid="training-state-head-since" {...tt('training-state-head-since')} /><td data-testid="training-state-cell-since">{on ? sinceText(st.since) : t('settings.none')}</td></tr>
            <tr><th data-testid="training-state-head-sample-messages" {...tt('training-state-head-sample-messages')} /><td data-testid="training-samples">{String(st.samples ?? 0)}</td></tr>
            <tr><th data-testid="training-state-head-practice-net-control" {...tt('training-state-head-practice-net-control')} /><td data-testid="training-state-cell-practice-station">{String(st.practice_station ?? t('settings.none'))}</td></tr>
            <tr><th data-testid="training-state-head-store" {...tt('training-state-head-store')} /><td data-testid="training-real">{realText(st)}</td></tr>
          </tbody>
        </table>
      )}
      <p data-testid="training-hint" className={css.dim} {...tt('training-hint')} />
    </section>
  );
}
