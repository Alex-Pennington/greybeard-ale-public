// The end of every action bar off MAIN, from the sheet (PLAN.md, Phase 5, Frame A): with the rail on MAIN only, each
// other screen's bar ends in "q Start", so the way home is drawn where the rail's entry for MAIN used to be. The sheet's
// layout "bar-end" names the entries and the key table "bar-end" holds their keys and words; a profile whose layout is
// empty (classic) draws its bars as the screens write them.

import type { Action } from '../state/context';
import { keyWords, layoutOf, type KeyWords } from '../sheet';

/**
 * `actions` with the sheet's bar-end entries added after them, off MAIN and off first start. An entry whose key a
 * screen already binds (a screen that draws its own q Start) is not added twice.
 */
export function withBarEnd(actions: Action[], screen: string, setup: boolean, run: () => void): Action[] {
  const names = layoutOf('bar-end');
  if (names.length === 0 || setup || screen === 'MAIN') return actions;
  // The one entry the layout can name today is main (q Start); each is read from the key table by its own name.
  const words: KeyWords[] = names.includes('main') ? [keyWords('bar-end', 'main')] : [];
  const extra = words
    .filter((w) => !actions.some((a) => a.key === w.key))
    .map((w): Action => ({ key: w.key, label: w.label, help: w.help, run }));
  return extra.length ? [...actions, ...extra] : actions;
}
