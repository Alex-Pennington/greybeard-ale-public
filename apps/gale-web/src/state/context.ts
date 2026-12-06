import { createContext, useContext, useEffect, useLayoutEffect } from 'react';
import type { Api } from '../core/api';
import type { FrameAction, FrameState } from './frame';
import type { ConfirmSpec } from '../confirm/controller';

/**
 * The keypress (W4 re-check): what the frame believed when a key was taken, handed to the
 * action's `run` by the frame and made nowhere else (calls.guard.ts). `training` is the store the
 * frame was showing; confirm/store.ts inStore checks the core still answers from it before a
 * change made at once is sent.
 */
export interface Keypress {
  readonly training: boolean;
}

/** One action-bar entry: the key first, then plain words (`k QSL`). */
export interface Action {
  /** The key as the frame names it: 'x', 'X', 'Escape', 'Ctrl+Enter', 'F8'. */
  key: string;
  /** What the action bar shows for the key, when not the key itself. */
  show?: string;
  label: string;
  help: string;
  /** k: the frame's keypress, taken as the key (or click) was handled. */
  run: (k: Keypress) => void;
  /** Changes something in the core: refused while the core is down (spec section 5). */
  changes?: boolean;
  /**
   * false: the key works but is not drawn on the action bar (list movement: arrows, PgUp,
   * PgDn, Home, End). The screen shows those keys in its own words.
   */
  bar?: boolean;
  /**
   * The key does nothing now, and this is why (TUNER with no tuner daemon). The bar draws it
   * greyed with the reason, and a press or a click says the reason: no call is made.
   */
  unavailable?: string;
  /**
   * Escape only: this Esc closes a box (an edit, a filter, a hold or tag box). One Esc does it,
   * from inside the box's field too (#28 item 5). Without it, Esc in a field only leaves the field.
   */
  closesBox?: true;
}

export interface FrameCtx {
  state: FrameState;
  /** A question is open: everything under it is inert (rail, counters, F-key bar). */
  questionOpen: boolean;
  dispatch: (a: FrameAction) => void;
  api: Api;
  ask: (spec: ConfirmSpec) => void;
  setActions: (actions: Action[]) => void;
  say: (text: string, error?: boolean, detail?: string) => void;
  /**
   * Run this screen's action for `key` through the frame's checks (question open, layer,
   * first start, core down): what a key inside a field (Enter in a one-line box) uses.
   */
  runKey: (key: string) => void;
  /**
   * This showing's keypress: what the frame believed when the screen was shown (a new showing on
   * every open and on every training flip). For a change the opening itself makes (MSG-VIEW's
   * read-on-open).
   */
  shown: Keypress;
}

export const FrameContext = createContext<FrameCtx | null>(null);

export function useFrame(): FrameCtx {
  const c = useContext(FrameContext);
  if (!c) throw new Error('useFrame outside the frame');
  return c;
}

/** A screen declares its action bar; the frame draws it and routes its keys. */
export function useActions(actions: Action[]): void {
  const { setActions } = useFrame();
  // A layout effect (review N8): the frame's action ref holds this render's closures before the
  // browser paints, so no key pressed after a paint can reach an older closure.
  useLayoutEffect(() => {
    setActions(actions);
  });
  useEffect(() => () => setActions([]), [setActions]);
}
