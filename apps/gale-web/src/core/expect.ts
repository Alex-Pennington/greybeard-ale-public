// The store a change is meant for (appliance-core 80f5721 docs/api.md, top): any request may carry
// `expect_store` ("real" or "training"), and the core refuses it, doing nothing, when the other
// store is in force (`store_mismatch: true`). This closes the gap confirm/store.ts named: a
// flip by another client between gale-web's store check and the change can no longer land the
// change in the other store.
//
// confirm/store.ts sentFor is the one place a change goes out after its store check (inStore's
// change, and every act Confirmer.yes runs). It runs the change inside withExpected; while one
// is open, api.ts stamps every change-making call it sends with the store expected. Reads are
// never stamped: the status poll and a screen's own reads run beside an act and must not be
// refused for it.
//
// Two changes in flight for different stores (a flip between two keypresses, both checked) is a
// clash: api.ts refuses the change itself, before anything is sent, rather than guess.

import { t } from '../sheet';

export type Store = 'real' | 'training';

/**
 * Changes sent without the stamp: none. Every change-making call carries `expect_store`.
 *
 * appliance-core 80f5721 handed the whole line, the field still in it, to the call's handler, so
 * bbs_set refused a stamped change ("unknown setting expect_store", src/bbs.cpp:376-379) and went
 * out unstamped here. appliance-core 0fb6c5b (the core repo's issue 3) takes the field off the request
 * once it is checked, for every call, before any handler sees it (src/api_server.cpp:2652-2666,
 * docs/api.md:14-16). So bbs_set is stamped like every other change. The list stays as the one
 * place to name a call the core cannot take the stamp on, should one ever appear.
 */
export const UNSTAMPED: Readonly<Record<string, string>> = {};

const open: Record<Store, number> = { real: 0, training: 0 };

export const storeName = (training: boolean): Store => (training ? 'training' : 'real');

/** The store the changes in flight are meant for, 'clash' when they disagree, or null. */
export function expectedStore(): Store | 'clash' | null {
  if (open.real > 0 && open.training > 0) return 'clash';
  if (open.real > 0) return 'real';
  if (open.training > 0) return 'training';
  return null;
}

/** Run `run` with every change it sends stamped with the store `training` names. */
export async function withExpected<T>(training: boolean, run: () => Promise<T>): Promise<T> {
  const s = storeName(training);
  open[s]++;
  try {
    return await run();
  } finally {
    open[s]--;
  }
}

/** The refusal api.ts gives for a change sent while two stores are expected at once. */
export const clash = (): string => t('core.clash');

/** Tests start clean. */
export function resetExpected(): void {
  open.real = 0;
  open.training = 0;
}
