// An action as the action bar draws it, from a key table of the sheet (keys.<table>.<action>): the
// key, the shown key (Esc for Escape) and the label and help the bar and the help line say. The
// screens of this group (SETTINGS, SCHEDULE, BOOK, CHANNELS, STATION, STEPS, TRAINING, SETUP) keep
// only what an action does; which key does it, and what it is called, is the sheet's (keyWords).

import type { Action } from '../../state/context';
import { keyWords } from '../../sheet';

/** One action of a table, with what it does (`run`) and whatever else the screen adds (changes, closesBox, bar). */
export function act(table: string, id: string, run: Action['run'], extra: Partial<Omit<Action, 'key' | 'show' | 'label' | 'help' | 'run'>> = {}, slots?: Record<string, string | number>): Action {
  return { ...keyWords(table, id, slots), run, ...extra };
}
