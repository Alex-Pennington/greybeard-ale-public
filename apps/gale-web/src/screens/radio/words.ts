// The radio group's words from the sheet (src/sheet.ts): an action's key, bar label and help from a
// key table (sheets/<profile>/radio.json, keys.<table>.<action>), the same for every screen of the
// group. A label or help may hold {slots}.

import { keyWords } from '../../sheet';
import type { Action } from '../../state/context';

type Slots = Record<string, string | number>;

/** key, show, label and help of one action of key table `table`; the slots fill the label and the help. */
export function keyed(table: string, name: string, slots?: Slots): Pick<Action, 'key' | 'label' | 'help'> & { show?: string } {
  return keyWords(table, name, slots);
}
