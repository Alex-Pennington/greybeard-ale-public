// Dev build only (?stub=1&screen=DEV-CONFIRM): two protected acts against the stub core, so
// the walk can prove a click and a synthetic y cannot confirm before W1 brings the real ones.
// screens/index.tsx reaches it only when import.meta.env.DEV, so `vite build` drops it.

import { useFrame, useActions } from '../state/context';
import { keyingLine } from '../confirm/gate';
import { sendNote, writtenIds } from '../confirm/controller';
import css from '../frame/frame.module.css';
import { keysOf, t, tt } from '../sheet';

export function DevConfirm() {
  const { api, ask, dispatch, state } = useFrame();
  const k = keysOf('dev-confirm');
  useActions([
    {
      key: k.mark.key!, label: k.mark.label!, help: k.mark.help!, changes: true,
      run: () => ask({
        title: t('dev-confirm.mark-title'),
        lines: [t('dev-confirm.mark-line')],
        question: t('dev-confirm.mark-question'),
        refused: t('dev-confirm.mark-refused'),
        act: async () => {
          const r = await api.mark_all({ list: 'pending', state: 'processed' });
          return r.ok ? { text: t('dev-confirm.marked', { n: String(r.marked) }) } : { text: t('dev-confirm.not-marked', { error: String(r.error) }), error: true };
        },
      }),
    },
    {
      key: k.transmit.key!, label: k.transmit.label!, help: k.transmit.help!, changes: true,
      run: () => ask({
        title: t('dev-confirm.tx-title'),
        gate: 'traffic',
        service: 'none',
        lines: (modem) => [keyingLine(modem ?? ''), t('dev-confirm.tx-route', { route: String(modem) }), t('dev-confirm.tx-to'), t('dev-confirm.tx-key')],
        question: t('dev-confirm.tx-question'),
        refused: t('dev-confirm.tx-refused'),
        write: async () => {
          const st = await api.status();
          const r = await api.retransmit({ id: 'AAM493-7', to: 'AAM492', route: String(st.modem ?? ''), confirm: 'Y' });
          return { ...sendNote(r, t('dev-confirm.queued', { id: String(r.out_id) })), ids: writtenIds(r, 'out_id') };
        },
      }),
    },
    { key: k.back.key!, show: t('placeholder.key-esc'), label: k.back.label!, help: k.back.help!, run: () => dispatch({ type: 'back' }) },
  ]);
  return (
    <section className={state.link === 'up' ? css.screen : `${css.screen} ${css.stale}`} data-testid="screen-DEV-CONFIRM">
      <h1 data-testid="dev-confirm-title" className={css.h1} {...tt('dev-confirm.title')} />
      <p data-testid="dev-confirm-keys" {...tt('dev-confirm.keys')} />
    </section>
  );
}
