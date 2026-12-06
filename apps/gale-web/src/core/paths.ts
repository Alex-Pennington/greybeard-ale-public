// No path in the page (review B1, and the coordinator's ruling after it): a text the core sends
// (a reason, an error, a form problem) that holds a path is shown with each path replaced by
// "(path not shown)". A path is any run of non-space characters holding a '/'. A path the
// operator typed may stay in a question; this is for the core's own words.

import { t } from '../sheet';

/** What a hidden path is drawn as (hidePaths). */
export const pathNotShown = (): string => t('core.path-not-shown');

/** `v` as text, with every path in it replaced. */
export function hidePaths(v: unknown): string {
  return String(v ?? '').replace(/\S*\/\S*/g, t('core.path-not-shown'));
}

/**
 * What looks like a frequency: a number followed by Hz, kHz or MHz; a dial-like number with a
 * decimal point (3-5 digits before it); a MHz value with 1-2 digits before the point and 3-6 after
 * (independent review, 2026-11-26); and a bare whole number of 6-10 digits, a frequency in Hz.
 * The one pattern for every screen (rxlog/rx.ts safeText, settings rows, hideFreqs).
 */
export const FREQ = /\d[\d.,]*\s*(?:[kKmMgG]?Hz)\b|\b\d{3,5}\.\d{1,3}\b|\b\d{1,2}\.\d{3,6}\b|\b\d{6,10}\b/;

export const freqTokenNotShown = (): string => t('core.freq-not-shown');

/** A capture name's dial tag, the engine's `<stamp>_<dial>kHz`: the whole word goes. */
const DIAL_TAG = /\S*_\d+(?:\.\d+)?kHz\S*/g;
/** A number with a frequency unit: 1111.0 kHz, 1111000 Hz, 1.111 MHz (FREQ's unit form). */
const UNIT_FREQ = /\d[\d.,]*\s?[kKmMgG]?Hz\b/g;

/**
 * `v` as text, with every dial-shaped token replaced (Alex, 2026-11-26: frequencies show only in
 * the CHANNELS editor). For the core's free text: the core logs a capture's file name, which
 * carries the engine's <dial>kHz tag. Only dial shapes go: a capture name's tag (the whole name),
 * and a number with Hz, kHz, MHz or GHz. Not FREQ's bare-number forms: in free text they would eat
 * message ids, serials, byte counts, unix times and measurements (independent review, 2026-11-26).
 */
export function hideFreqs(v: unknown): string {
  const shown = t('core.freq-not-shown');
  return String(v ?? '').replace(DIAL_TAG, shown).replace(UNIT_FREQ, shown);
}
