import { useFrame, useActions } from '../state/context';
import { screenDef } from '../screens';
import css from '../frame/frame.module.css';
import { keysOf, t, tt } from '../sheet';

/** A screen whose contents arrive in a later build step. The frame around it is complete. */
export function Placeholder({ id }: { id: string }) {
  const { state, dispatch } = useFrame();
  const s = screenDef(id);
  const k = keysOf('placeholder');
  useActions([
    { key: k.back.key!, show: t('placeholder.key-esc'), label: k.back.label!, help: k.back.help!, run: () => dispatch({ type: 'back' }) },
    { key: k.main.key!, label: k.main.label!, help: k.main.help!, run: () => dispatch({ type: 'main' }) },
    { key: k.guide.key!, label: k.guide.label!, help: k.guide.help!, run: () => dispatch({ type: 'guide' }) },
  ]);
  return (
    <section className={state.link === 'up' ? css.screen : `${css.screen} ${css.stale}`} data-testid={`screen-${id}`}>
      <h1 data-testid="placeholder-title" className={css.h1}>{s.label}</h1>
      <p data-testid="placeholder-help">{s.help}</p>
      <p data-testid="placeholder-step" className={css.dim} {...tt('placeholder.step', { step: s.step })} />
    </section>
  );
}
