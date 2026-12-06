// A fingerprint read aloud (docs/api.md "Other stations' cards": four groups of four; case and
// spaces don't matter). It is typed as read, never pasted or dropped in (review N5), and an empty
// or short one is refused here, before any question (review N4). The core compares it with the
// card it holds.

import type { ClipboardEvent, DragEvent } from 'react';
import { t } from '../../sheet';

/** Letters and digits in a full fingerprint: four groups of four. */
export const FP_CHARS = 16;

/** Why `fp` can't go, or null. */
export function fingerprintProblem(fp: string): string | null {
  const bare = fp.replace(/\s+/g, '');
  if (!bare) return t('keys-fp.none');
  if (!/^[A-Za-z0-9]+$/.test(bare)) return t('keys-fp.chars');
  if (bare.length < FP_CHARS) return t('keys-fp.short', { n: bare.length, max: FP_CHARS });
  if (bare.length > FP_CHARS) return t('keys-fp.long', { n: bare.length, max: FP_CHARS });
  return null;
}

export const noPaste = (): string => t('keys-fp.no-paste');

/** Props for a fingerprint box: no paste, no drop. `say` puts the reason on the help line. */
export function typedOnly(say: (t: string, e?: boolean) => void) {
  const refuse = (e: ClipboardEvent | DragEvent) => {
    e.preventDefault();
    say(noPaste(), true);
  };
  return { onPaste: refuse, onDrop: refuse, onDragOver: (e: DragEvent) => e.preventDefault(), autoComplete: 'off', spellCheck: false };
}
