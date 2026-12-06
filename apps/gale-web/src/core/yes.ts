// The operator's keyboard y, enforced at the call that sends (Alex via the coordinator,
// 2026-11-26: every operator y for a send is enforced in one place, at the call that sends to the
// core, so no screen can reach a send call without it).
//
// The one place is core/api.ts `send` (sendGate): every request the line API carries passes
// there, and a request that sends (isSend) goes out only while a y is open. A y is opened only by
// Confirmer.yes (confirm/controller.ts), around the act of the question the operator answered
// with a physical keyboard y (confirm/protected.ts judgeKey). That question already carried the
// traffic gate, the service check and the check for other services' private names, so the y covers
// them. calls.guard.test.ts holds withYes to controller.ts.
//
// Limit, stated plainly: the browser has no per-call async context, so "open" is a count of acts
// running after their y, as core/expect.ts counts the store stamp. While one act runs, a send from
// elsewhere in the page would pass this gate; the static guard (calls.guard.ts: a send only inside
// an act given to ask()) and one-question-at-a-time (the Confirmer) close that. gale-key's
// per-send confirmation token, when its shape is known, goes through the core on the same path.

import { t } from '../sheet';

let open = 0;

/** Run `run` (the act after a keyboard y) with sends allowed. Only Confirmer.yes calls it. */
export async function withYes<T>(run: () => Promise<T>): Promise<T> {
  open++;
  try {
    return await run();
  } finally {
    open--;
  }
}

let writing = 0;

/**
 * Run `run` (a burst send's write, before its question) with writes allowed and nothing else:
 * with a core that has gale-key's calls the write keys nothing (the core writes the burst,
 * `written`), and the y comes at the key step. Only Confirmer.ask calls it, and only after the service
 * and names checks. api.ts sendGate lets only isWrite requests through it.
 */
export async function withWrite<T>(run: () => Promise<T>): Promise<T> {
  writing++;
  try {
    return await run();
  } finally {
    writing--;
  }
}

/** A burst send's write is open (withWrite). */
export function writeOpen(): boolean {
  return writing > 0;
}

/** A keyboard y is open: an act after its y is running. */
export function yesOpen(): boolean {
  return open > 0;
}

/** The refusal for a send made with no y open. Nothing went to the core. */
export const noYes = (): string => t('core.no-yes');

/** Tests start clean. */
export function resetYes(): void {
  open = 0;
  writing = 0;
}
