// NO-DATA: gale-term's draw_data_error (tools/gale_term.py:8054-8068), the one full screen for a
// box without its data partition: the reason, what it means, the clock. gale-web's stand-in for
// the data partition is the core's store drive (store-root): every radio reply says whether it is
// mounted (docs/api.md, "A store that isn't there"). It opens by itself from the start screen when
// the drive goes unmounted (App.tsx), and from the band every screen shows meanwhile. Messages
// still work: the store drive holds the radio's files, not the message store.

import { useEffect, useState } from 'react';
import { useActions, useFrame } from '../../state/context';
import { radioState } from '../../frame/radio-state';
import { utcClock } from '../../frame/parts';
import css from '../../frame/frame.module.css';
import { textIdOf, tt } from '../../sheet';
import { keyed } from '../radio/words';

export function NoData() {
  const { dispatch, state } = useFrame();
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const t = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(t);
  }, []);
  useActions([
    { ...keyed('radio-NO-DATA', 'go-on'), run: () => dispatch({ type: 'back' }) },
    { ...keyed('radio-NO-DATA', 'back'), run: () => dispatch({ type: 'back' }) },
  ]);
  const rs = radioState(state.radio.scanner, state.radio.health);
  return (
    <section className={state.link === 'up' ? css.screen : `${css.screen} ${css.stale}`} data-testid="screen-NO-DATA">
      <h1 data-testid="no-data-title" className={`${css.h1} ${css.errorText}`} {...tt('no-data-title')} />
      {rs.noData ? (
        <>
          <p className={`${css.errorText} ${css.bigWord}`} data-testid="nodata-why" data-text-id={textIdOf(rs.noData)}>{rs.noData}</p>
          <p data-testid="no-data-why" {...tt('no-data-why')} />
          <p data-testid="no-data-messages" {...tt('no-data-messages')} />
        </>
      ) : (
        <p data-testid="nodata-ok" {...tt('nodata-ok')} />
      )}
      <p className={css.dim} data-testid="nodata-clock" {...tt('nodata-clock', { clock: utcClock(now) })} />
    </section>
  );
}
