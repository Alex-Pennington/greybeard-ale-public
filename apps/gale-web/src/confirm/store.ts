// The store rule for changes made at once, with no question (W4 re-check blocker): the same rule
// Confirmer.yes keeps for every asked act, here for every DIRECT change and the one UNASKED one.
//
// A key that changes something at once is pressed against the store the frame believes is
// answering (the frame's keypress, k.training). The frame hears of a training flip from the next
// reply, up to a second later, so another client, gale-term or that lag can leave the key aimed
// at the other store, and both stores number their rules and messages alike. So before the
// change goes, the core's status is read again; if training is not what it was at the keypress,
// or the status can't be read, nothing is done and the line names the store the key was about.
//
// The core closes the rest (appliance-core 80f5721): every change sent through sentFor carries
// `expect_store`, and the core refuses it, doing nothing, when the other store is in force
// (core/expect.ts). A flip by another client between the re-read and the change is refused by
// the core instead of landing in the other store.
//
// calls.guard.ts refuses a DIRECT or UNASKED change made any other way: it must be the body of
// the arrow handed to inStore, whose second argument is exactly k.training, k the frame's keypress.

import type { Api } from '../core/api';
import type { CoreReply } from '../core/types';
import { withExpected } from '../core/expect';
import { t } from '../sheet';

/** Which store, in words. */
export const storeWords = (training: boolean) => t(training ? 'store.practice' : 'store.own');

/**
 * The gap the core closed (80f5721): appliance-core 76390b1 could not refuse a request meant for
 * the other store. 80f5721 takes `expect_store` on any request and refuses it with
 * `store_mismatch` when the other store is in force; sentFor sends every change with it.
 */
export const CORE_STORE_GAP = 'closed by the core 80f5721: every change carries expect_store, and the core refuses it when the other store answers';

/**
 * The one place a change sent after a store check goes out: inStore's change and every act
 * Confirmer.yes runs. Every change-making call `send` makes carries `expect_store` for
 * `training` (core/expect.ts, api.ts stamped), so the core refuses it if the store moved.
 */
export function sentFor<T>(training: boolean, send: () => Promise<T>): Promise<T> {
  return withExpected(training, send);
}

/** The core refused a change for the other store (store_mismatch): the reason, in words. */
export function storeRefused(r: CoreReply): string | null {
  if (r.store_mismatch !== true) return null;
  const now = r.store_mode === 'training' ? true : r.store_mode === 'real' ? false : null;
  return now === null
    ? t('store.refused-other', { error: String(r.error ?? t('store.mismatch')) })
    : t(now ? 'store.refused-on' : 'store.refused-off', { store: storeWords(!now) });
}

/** The refusal, in words: the reason only; the caller puts its own "not marked" before it. */
export function storeMoved(training: boolean): string {
  return t(training ? 'store.moved-off' : 'store.moved-on', { store: storeWords(training) });
}

/**
 * Make `run`'s change only if the store answering now is the one the key was pressed against.
 * Resolves to `run`'s reply, or to a refusal (ok false, with `store` saying why).
 */
export async function inStore(api: Api, training: boolean, run: () => Promise<CoreReply>): Promise<CoreReply> {
  const st = await api.status();
  if (!st.ok) {
    return { ok: false, store: 'unknown', error: t('store.status-unread', { error: String(st.error ?? t('store.no-reply')) }) };
  }
  if ((st.training === true) !== training) return { ok: false, store: 'moved', error: storeMoved(training) };
  const r = await sentFor(training, run);
  const why = storeRefused(r);
  return why ? { ...r, store: 'moved', error: why } : r;
}
