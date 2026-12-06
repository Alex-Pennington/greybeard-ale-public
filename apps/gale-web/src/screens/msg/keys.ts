// The keys of the round-trip screens, as data: what each key is, says and whether it changes
// something (asks first, or is refused while the core is down). The screens build their actions
// from these, so a test or the harness can list a screen's keys from the app itself, never from a
// copy. Which of them a screen offers at a moment still depends on the message (the screen's own
// code); the action bar draws each as action-<key>.
//
// A key's key, shown name, label and help are the screen style sheet's (keys.<table>.<action>,
// sheets/<profile>/msg.json), read when the key is used, so the profile chosen at start applies.
// What stays here is behaviour, not wording: whether the key changes something (`changes`) or
// closes a box (`closesBox`).
import type { Action } from '../../state/context';
import { keyWords } from '../../sheet';
import { COMPOSE_KEYS } from '../compose/keys';

/** One key: the Action without its run. */
export type KeyDef = Readonly<Omit<Action, 'run'>>;

/** What a key does besides being drawn: it changes something, or it closes a box. */
interface Flags { changes?: true; closesBox?: true }

/**
 * A key table of the sheet (keys.<table>) as an object of KeyDefs. Each is built from the sheet
 * when read, never at load, so the profile set at start decides. `flags` names the table's actions.
 */
export function keyTable<F extends Record<string, Flags>>(table: string, flags: F): { readonly [A in keyof F]: KeyDef } {
  const out = {} as { [A in keyof F]: KeyDef };
  for (const [name, fl] of Object.entries(flags)) {
    Object.defineProperty(out, name, {
      enumerable: true,
      get: (): KeyDef => {
        return { ...keyWords(table, name), ...fl };
      },
    });
  }
  return out;
}

/** MSG-INBOX (Inbox.tsx). */
export const INBOX_KEYS = keyTable('msg-inbox', {
  read: {}, gotItQsl: { changes: true }, gotItReceipt: { changes: true }, doneProcessed: { changes: true }, export: { changes: true },
  reply: {}, new: {}, find: {}, mineOnly: {}, hideDelivered: {}, showDone: {}, back: {},
});

/** MSG-VIEW (View.tsx). */
export const VIEW_KEYS = keyTable('msg-view', {
  setTheTag: { changes: true }, close: { closesBox: true }, saveTheCopy: { changes: true }, close2: { closesBox: true },
  sendItAgain: { changes: true }, close3: { closesBox: true }, gotItQsl: { changes: true }, gotItReceipt: { changes: true },
  done: { changes: true }, discard: { changes: true }, export: { changes: true }, copyGroups: {}, sendAgain: { changes: true },
  tag: {}, correct: {}, reply: {}, nextTab: {}, previousTab: {}, down: {}, up: {}, pageDown: {}, pageUp: {}, back: {},
});

/** MSG-OUTBOX (Outbox.tsx). */
export const OUTBOX_KEYS = keyTable('msg-outbox', {
  read: {}, hold: { changes: true }, release: { changes: true }, cancel: { changes: true }, sendAgain: { changes: true },
  export: { changes: true }, new: {}, find: {}, back: {},
});

// MSG-COMPOSE's keys are the sheet's (compose/keys.ts): the table is read when a screen builds its actions.
export { COMPOSE_KEYS };

/** Each round-trip screen's keys, by screen id (src/screens.ts). */
export const SCREEN_KEYS = {
  'MSG-INBOX': INBOX_KEYS,
  'MSG-VIEW': VIEW_KEYS,
  'MSG-OUTBOX': OUTBOX_KEYS,
  'MSG-COMPOSE': COMPOSE_KEYS,
} as const satisfies Record<string, Record<string, KeyDef>>;

/** The list movement keys (common.ts moveActions, not drawn on the action bar) and u, Undo. */
export const LIST_KEYS = keyTable('msg-list', { down: {}, up: {}, pageDown: {}, pageUp: {}, home: {}, end: {}, undo: { changes: true } });

/** MSG-ACTIVITY (Activity.tsx). */
export const ACTIVITY_KEYS = keyTable('msg-activity', {
  nextTab: {}, lastTab: {}, eventsOf: {}, clearView: {}, back: {}, up: {}, down: {}, pageUp: {}, pageDown: {}, first: {}, newest: {},
});

/** MSG-PENDING (Pending.tsx). */
export const PENDING_KEYS = keyTable('msg-pending', {
  read: {}, done: { changes: true }, allDone: { changes: true }, discard: { changes: true }, discardAll: { changes: true },
  otherList: {}, readAgain: {}, back: {},
});

/** MSG-SEARCH (Search.tsx). */
export const SEARCH_KEYS = keyTable('msg-search', { search: {}, read: {}, fields: {}, newSearch: {}, back: {} });

/** MSG-REPORTS (Reports.tsx): the export, the days and the page keys; the three reports' keys are REPORT_KINDS'. */
export const REPORTS_KEYS = keyTable('msg-reports', { export: { changes: true }, days: {}, pageDown: {}, pageUp: {}, back: {} });

/** MONTHLY (MonthlyReport.tsx). */
export const MONTHLY_KEYS = keyTable('msg-monthly', { read: {}, back: {} });

/** MSG-VIEW's tabs in order (ArrowRight moves to the next); PROPS ends with how it was heard. */
export const VIEW_TABS = ['TEXT', 'DECODED', 'EVENTS', 'PROPS'] as const;

/** A list row's data-state: the core's own state word, lower case (core_state, else state). */
export function rowState(r: object): string {
  const x = r as { core_state?: unknown; state?: unknown };
  return String(x.core_state ?? x.state ?? '').toLowerCase();
}
