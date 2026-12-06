// The confirm primitive's rules (spec section 4; gale-term's mm_ask/mm_answer as built).
//
// Every confirm defaults to No, and only a physical keyboard y answers yes:
//  - a KeyboardEvent with isTrusted true and key y, delivered to the confirm panel (the panel
//    takes focus when it opens and the handler sits on the panel, so a y anywhere else does
//    nothing);
//  - not an autorepeat (event.repeat), not part of an IME composition, no Ctrl/Alt/Meta;
//  - not sooner than ARM_MS after the panel opened. A y that was typed ahead, already on its
//    way before the question showed, lands inside that window and is ignored. This is the
//    browser form of gale-term's "keys typed ahead are dropped before every question".
//    A paste never arrives as a keydown at all, so it cannot answer.
// A click on Yes, a touch or a synthetic event (dispatchEvent: isTrusted false) answers
// nothing; the panel flashes "press y on the keyboard". Enter answers No, as in gale-term
// (spec: "Enter on the default does nothing" — nothing is done). Esc, n and every other
// key answer No. A click on No, or a right click, answers No.

import { t } from '../sheet';

export const ARM_MS = 300;

export type Verdict =
  | 'yes' // do the one thing asked about
  | 'no' // close, nothing done
  | 'press-y' // stays open: flash "press y on the keyboard"
  | 'early' // stays open: a y typed ahead of the question, dropped
  | 'ignore'; // stays open: modifier keys, Tab, repeats, composition

export interface KeyLike {
  key: string;
  isTrusted: boolean;
  repeat?: boolean;
  isComposing?: boolean;
  ctrlKey?: boolean;
  altKey?: boolean;
  metaKey?: boolean;
  timeStamp: number;
}

const MODIFIER_KEYS = new Set(['Shift', 'Control', 'Alt', 'Meta', 'CapsLock', 'AltGraph', 'Fn', 'OS', 'Dead', 'Unidentified', 'Process']);

/** What one keydown on the confirm panel means. `openedAt` is on the event.timeStamp clock. */
export function judgeKey(ev: KeyLike, openedAt: number, armMs: number = ARM_MS): Verdict {
  if (ev.isComposing || MODIFIER_KEYS.has(ev.key)) return 'ignore';
  if (ev.key === 'Tab') return 'ignore';
  if (ev.ctrlKey || ev.altKey || ev.metaKey) return 'ignore';
  if (ev.key === 'y' || ev.key === 'Y') {
    if (!ev.isTrusted) return 'press-y';
    if (ev.repeat) return 'ignore';
    if (ev.timeStamp - openedAt < armMs) return 'early';
    return 'yes';
  }
  return 'no';
}

/** A click never says yes: on Yes it flashes the hint, on No it answers No. */
export function judgeClick(target: 'yes' | 'no'): Verdict {
  return target === 'yes' ? 'press-y' : 'no';
}


/**
 * A typed check (coordinator ruling on N10): a question that names what must be typed first (an
 * unknown-origin form's ID) takes that text, from trusted keydowns on the panel only, before any
 * y counts. Enter with the text exact moves on to the y, armed afresh, so a y typed with the text
 * is dropped as early; Enter with anything else flashes, Esc answers No, Backspace takes one back.
 * A paste or a synthetic key types nothing: a paste never arrives as a keydown, and an untrusted
 * key only flashes.
 */
export type TypingStep =
  | { kind: 'typing'; buffer: string }
  | { kind: 'done' } // the text is exact: on to the y
  | { kind: 'mismatch'; buffer: string }
  | { kind: 'untrusted'; buffer: string }
  | { kind: 'no' }
  | { kind: 'ignore'; buffer: string };

export function judgeTyping(ev: KeyLike, buffer: string, expect: string): TypingStep {
  if (ev.isComposing || MODIFIER_KEYS.has(ev.key) || ev.key === 'Tab' || ev.repeat) return { kind: 'ignore', buffer };
  if (ev.ctrlKey || ev.altKey || ev.metaKey) return { kind: 'ignore', buffer };
  if (ev.key === 'Escape') return { kind: 'no' };
  if (!ev.isTrusted) return { kind: 'untrusted', buffer };
  if (ev.key === 'Backspace') return { kind: 'typing', buffer: buffer.slice(0, -1) };
  if (ev.key === 'Enter') return buffer === expect ? { kind: 'done' } : { kind: 'mismatch', buffer };
  if (ev.key.length === 1 && buffer.length < 64) return { kind: 'typing', buffer: buffer + ev.key.toUpperCase() };
  return { kind: 'ignore', buffer };
}

// The flash words are the sheet's (confirm.type-it, confirm.not-exact), read at each use.
export const typeIt = (): string => t('confirm.type-it');
export const notExact = (): string => t('confirm.not-exact');
