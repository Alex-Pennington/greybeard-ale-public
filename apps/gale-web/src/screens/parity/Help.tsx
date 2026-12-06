// HELP, Keys and states: gale-term's F1 Help (tools/gale_term.py help_lines 1956-1980) for
// gale-web. Shift+F1 opens it over any screen, and the title bar's "Shift+F1 Keys" does too. It is
// made from gale-web's own key tables (screens.ts and the frame), not from the guide: the guide's
// pages are the core's, and this is the map of this screen's keys.
//  - the keys of the screen it was opened from, as that screen offered them then;
//  - the frame's keys on every screen, and the F-keys of this layer;
//  - the start screen's letters, by layer;
//  - the state legend: what each state word in the title bar means, and where it comes from.

import { useActions, useFrame } from '../../state/context';
import { fkeyBar, inLayer, screenDef, SCREENS } from '../../screens';
import css from '../../frame/frame.module.css';
import { layoutOf, t, tt } from '../../sheet';
import { keyed } from '../radio/words';

/** The state legend (gale_term.py:1975-1980), in the core's terms: the sheet's layout 'help-states' orders it, text help-state.<name> and help-state.<name>.word say it. */
export const stateLegend = (): [string, string][] => layoutOf('help-states').map((n) => [t(`help-state.${n}.word`), t(`help-state.${n}`)]);

/** The frame's keys on every screen: the sheet's layout 'help-frame' orders them, key table 'radio-HELP-frame' says them. */
export const frameKeys = (): [string, string][] => layoutOf('help-frame').map((n) => {
  const e = keyed('radio-HELP-frame', n);
  return [e.key, e.help];
});

export function Help() {
  const { dispatch, state } = useFrame();
  useActions([
    { ...keyed('radio-HELP', 'back'), run: () => dispatch({ type: 'back' }) },
  ]);
  const from = state.keysFor?.screen ?? 'MAIN';
  const own = (state.keysFor?.actions ?? []).filter((a) => a.key !== 'Escape' && a.key !== 'Esc');
  const letters = SCREENS.filter((s) => s.key && inLayer(s, state.layer));
  return (
    <section className={state.link === 'up' ? css.screen : `${css.screen} ${css.stale}`} data-testid="screen-HELP">
      <h1 data-testid="help-title" className={css.h1} {...tt('help-title')} />
      <div className={css.panes}>
        <div>
          <div className={css.panelTitle} data-testid="help-from" {...tt('help-from', { screen: screenDef(from).label })} />
          {own.length === 0 ? <p data-testid="help-own-hint" className={css.dim} {...tt('help-own-hint')} /> : (
            <table className={css.keyTable} data-testid="help-own"><tbody>
              {own.map((a) => <tr key={a.key}><td data-testid="help-own-key">{a.key}</td><td data-testid="help-own-what">{a.label}</td></tr>)}
            </tbody></table>
          )}
          <div data-testid="help-frame-title" className={css.panelTitle} {...tt('help-frame-title')} />
          <table className={css.keyTable} data-testid="help-frame"><tbody>
            {frameKeys().map(([k, w]) => <tr key={k}><td data-testid="help-frame-key">{k}</td><td data-testid="help-frame-what">{w}</td></tr>)}
            {fkeyBar(state.layer).filter((f) => !['F1', 'F8', 'F12'].includes(f.fkey)).map((f) => <tr key={f.fkey}><td data-testid="help-frame-key">{f.fkey}</td><td data-testid="help-frame-what">{f.help}</td></tr>)}
          </tbody></table>
        </div>
        <div>
          <div data-testid="help-states-title" className={css.panelTitle} {...tt('help-states-title')} />
          <table className={css.keyTable} data-testid="help-states"><tbody>
            {stateLegend().map(([k, w]) => <tr key={k}><td data-testid="help-states-word">{k.toUpperCase()}</td><td data-testid="help-states-what">{w}</td></tr>)}
          </tbody></table>
          <div data-testid="help-letters-title" className={css.panelTitle} {...tt(state.layer === 'operate' ? 'help-letters-title.operate' : 'help-letters-title.station')} />
          <table className={css.keyTable} data-testid="help-letters"><tbody>
            {letters.map((s) => <tr key={s.id}><td data-testid="help-letters-key">{s.key}</td><td data-testid="help-letters-what">{s.label}</td></tr>)}
          </tbody></table>
        </div>
      </div>
      <p data-testid="help-no-keying" className={css.dim} {...tt('help-no-keying')} />
    </section>
  );
}
