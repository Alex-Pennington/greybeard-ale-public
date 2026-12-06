// A key of a screen's key table in the sheet (src/sheet.ts, keys.<table>.<action>): its key, the
// words the action bar shows for it, its label and its help. What the key does stays in the screen.
// The sheet's keyWords reads it; this name stays for the bbs screens.

import { keyWords, type KeyWords } from '../../sheet';

export type KeyDef = KeyWords;

/** The action `name` of key table `table`, its label and help with the slots filled in. */
export function keyDef(table: string, name: string, slots?: Record<string, string | number>): KeyDef {
  return keyWords(table, name, slots);
}
