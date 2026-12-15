// The frame's guards as pure functions, so each can be tested on its own (review G8, G15).

import { inLayer, screenDef, screenForFKey, type Layer } from '../screens';
import type { LinkState } from '../core/types';
import { keysOf, t } from '../sheet';

export interface GuardCtx {
  /** A question is open or being asked. */
  questionOpen: boolean;
  screen: string;
  layer: Layer;
  link: LinkState;
  setup: boolean;
}

export const refuseQuestion = (): string => t('refuse.question');
export const refuseLayer = (): string => t('refuse.layer');
export const refuseDown = (): string => t('refuse.down');
export const refuseFirstStart = (): string => t('refuse.first-start');

/** Why a screen's action may not run now, or null when it may. */
export function actionRefusal(c: GuardCtx, changes: boolean | undefined): string | null {
  if (c.questionOpen) return refuseQuestion();
  // First start: only the SETUP screen's own keys act (setting the call).
  if (c.setup) {
    // W4: the guide opens from the first-start screen; it only reads.
    if (c.screen === 'guide') return changes ? refuseFirstStart() : null;
    return c.screen === 'first-run' ? (changes && c.link !== 'up' ? refuseDown() : null) : refuseFirstStart();
  }
  // A Station screen's keys act only in the Station layer (spec section 8).
  if (!inLayer(screenDef(c.screen), c.layer)) return refuseLayer();
  if (changes && c.link !== 'up') return refuseDown();
  return null;
}

export type FKeyCmd =
  | { kind: 'none' }
  | { kind: 'emcon' }
  | { kind: 'theme' }
  | { kind: 'guide' }
  | { kind: 'layer' }
  | { kind: 'main' }
  | { kind: 'open'; screen: string }
  | { kind: 'station-only'; fkey: string };

/** What an F-key does now. Under a question nothing; in first start only F12 (theme). */
export function fkeyCommand(fkey: string, c: GuardCtx): FKeyCmd {
  if (c.questionOpen) return { kind: 'none' };
  if (fkey === 'F12') return { kind: 'theme' };
  // W4: F1 opens the guide from the first-start screen too.
  if (c.setup) return fkey === 'F1' && c.screen === 'first-run' ? { kind: 'guide' } : { kind: 'none' };
  if (fkey === keysOf('fkeys').emcon.key) return { kind: 'emcon' };
  if (fkey === 'F1') return { kind: 'guide' };
  if (fkey === 'F8') return { kind: 'layer' };
  if (fkey === 'F10') return { kind: 'main' };
  const id = screenForFKey(fkey);
  if (!id) return { kind: 'none' };
  if (!inLayer(screenDef(id), c.layer)) return { kind: 'station-only', fkey };
  return { kind: 'open', screen: id };
}
