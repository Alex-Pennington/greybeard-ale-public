// The key tables of the compose group (COMPOSE, MAIN, NET, DUTY, CHAT), read from the profile's sheet
// (keys.<table>.<action>: key, show, label, help). What a key does stays in the screen's code; what it
// is and says is the sheet's. MSG-COMPOSE's table is COMPOSE_KEYS, which msg/keys.ts lists with the
// other round-trip screens' (SCREEN_KEYS).
import { keyWords, sheet, t } from '../../sheet';
import type { Action } from '../../state/context';

/** One key: the Action without its run. */
export type SheetKey = Readonly<Omit<Action, 'run'>>;

/** What a key adds that the sheet does not hold: it is behaviour, not words. */
interface KeyFlags { changes?: boolean; closesBox?: true; bar?: boolean; unavailable?: string }

/** The sheet's key, label and help for one action of a key table (keyWords), with the flags the screen gives it. */
export function sheetKey(table: string, name: string, flags: KeyFlags = {}): SheetKey {
  return { ...keyWords(table, name), ...flags };
}

/** The words of a tag when the sheet has an entry for it, else undefined (for a word the core names: a value a table does not list). */
export function maybe(tag: string, slots?: Record<string, string | number>): string | undefined {
  return sheet().text[tag] === undefined ? undefined : t(tag, slots);
}

const c = (name: string, flags?: KeyFlags) => sheetKey('compose', name, flags);

/** MSG-COMPOSE (Compose.tsx). Read when a screen builds its actions, so each profile's keys show. */
export const COMPOSE_KEYS = {
  get leaveDropIt() { return c('leaveDropIt'); },
  get stay() { return c('stay'); },
  get stay2() { return c('stay2'); },
  get send() { return c('send', { changes: true }); },
  get pasteCopied() { return c('pasteCopied'); },
  get template() { return c('template'); },
  get procedure() { return c('procedure'); },
  get urgency() { return c('urgency'); },
  get back() { return c('back'); },
  /** The key that opens the folded rows; only a profile that folds them has it (the layout's `fold`). */
  get more() { return c('more'); },
} satisfies Record<string, SheetKey>;

