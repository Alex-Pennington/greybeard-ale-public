// What the list screens share: list movement keys (drawn on the action bar as the profile's layout
// msg-list.bar says), and the key that
// tells a list to read itself again when the core's counters move.

import type { Action, Keypress } from '../../state/context';
import type { FrameState } from '../../state/frame';
import { moveSel, PAGE_ROWS } from './rows';
import type { Undo } from './direct';
import { LIST_KEYS } from './keys';
import { layoutOf, t } from '../../sheet';

/**
 * Up/Down/PgUp/PgDn/Home/End on a list of n rows. `atEnd` runs when Down or PgDn is pressed on
 * the last row (the next page, after_id).
 */
export function moveActions(sel: number, n: number, select: (i: number) => void, atEnd?: () => void): Action[] {
  const go = (by: number | 'home' | 'end') => () => {
    if (n <= 0) return;
    // Nothing selected yet: the first move selects the first row (End: the last).
    if (sel < 0) {
      select(by === 'end' ? n - 1 : 0);
      return;
    }
    if (typeof by === 'number' && by > 0 && sel >= n - 1 && atEnd) {
      atEnd();
      return;
    }
    select(moveSel(sel, n, by));
  };
  // The movement keys the action bar draws are the profile's (layout msg-list.bar); the rest work
  // but are not drawn.
  const onBar = layoutOf('msg-list.bar');
  const move = (name: string, k: Omit<Action, 'run'>, run: () => void): Action => ({ ...k, run, ...(onBar.includes(name) ? {} : { bar: false }) });
  const hidden = (k: Omit<Action, 'run'>, run: () => void): Action => ({ ...k, run, bar: false });
  return [
    move('down', LIST_KEYS.down, go(1)),
    hidden(LIST_KEYS.up, go(-1)),
    hidden(LIST_KEYS.pageDown, go(PAGE_ROWS)),
    hidden(LIST_KEYS.pageUp, go(-PAGE_ROWS)),
    hidden(LIST_KEYS.home, go('home')),
    hidden(LIST_KEYS.end, go('end')),
  ];
}

/**
 * B1: the selected message is no longer in the list (processed elsewhere, filtered out, gone
 * from the core). The selection then goes to nothing, never to a neighbour.
 */
export function selectionGone(selId: string | null, rows: readonly { id: string }[]): boolean {
  return selId !== null && !rows.some((r) => r.id === selId);
}

/**
 * Changes when the core's counters do (received, queued, sent, failed, held), or the link comes
 * back: a list reads itself again then, so a message that arrives shows without a key.
 */
export function refreshKey(s: FrameState): string {
  const st: Record<string, unknown> = s.status ?? {};
  return [s.link, st.received, st.queued, st.written, st.sent, st.delivered, st.acked, st.receipted, st.failed, st.held, st.unacked, st.cancelled, st.unverified].map((x) => String(x ?? '')).join('|');
}

/**
 * The last direct change's undo (direct.ts), and the u key that runs it. A direct act hands
 * its undo to `took`; u runs it once. Nothing to undo says so.
 */
export function undoAction(undo: Undo | null, setUndo: (u: Undo | null) => void, say: (t: string, e?: boolean) => void): Action {
  return {
    ...LIST_KEYS.undo,
    help: undo ? t('undo.help', { label: undo.label }) : LIST_KEYS.undo.help,
    run: (k: Keypress) => {
      if (!undo) {
        say(t('undo.nothing'));
        return;
      }
      setUndo(null);
      // The u keypress (W4 re-check: confirm/store.ts).
      void undo.run(k);
    },
  };
}
