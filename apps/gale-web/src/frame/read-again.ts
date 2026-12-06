// g, Read again, on every screen that has it (#28 item 6): the reads, then one line that says it
// read again, or what it could not read. A read already in flight answers null: it lands on its
// own, so it counts as read.

import type { CoreReply } from '../core/types';
import { hidePaths } from '../core/paths';
import { t } from '../sheet';

export function readAgainNote(what: string, got: (CoreReply | null | undefined | void)[]): { text: string; error: boolean } {
  const bad = got.filter((r): r is CoreReply => !!r && !r.ok);
  if (!bad.length) return { text: t('read-again.ok', { what }), error: false };
  return { text: t('read-again.bad', { what, error: hidePaths(bad[0].error ?? t('read-again.no-reply')) }), error: true };
}

export async function readAgain(
  say: (text: string, error?: boolean) => void,
  what: string,
  reads: Promise<CoreReply | null | undefined | void>[],
): Promise<void> {
  const n = readAgainNote(what, await Promise.all(reads));
  say(n.text, n.error);
}
