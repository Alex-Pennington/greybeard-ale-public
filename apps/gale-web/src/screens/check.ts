// The content check, as every screen shows it. Alex, 2026-11-26: "unverified in this context is
// ambuguious and it takes up a lot of screen space". So no screen shows the word UNVERIFIED. A list
// shows a one-character mark, and only when a check exists: ✓ when the content checked whole,
// ✗ when it is wrong, and nothing when no check was possible. Why there was no check lives in the
// detail view, never in a list.
//
// THE ONE PLACE FOR THE WORDING is now the sheet (check.* in the frame group's text). The objects below
// read it through getters, and the strings and lists through functions, so each word is the current
// profile's at the moment a screen draws it.

import { t } from '../sheet';

/** The marks, one character each. */
export const CHECK_MARK = {
  get whole(): string { return t('check.mark-whole'); },
  get wrong(): string { return t('check.mark-wrong'); },
};

/**
 * What each mark means, for legends and the detail view. ✓ must not over-claim: the re-encode
 * check rules out gross errors, not a few wrong bytes (docs/integration-plan.md, Byte check).
 */
export const CHECK_WORDS = {
  get whole(): string { return t('check.words-whole'); },
  get wholeNot(): string { return t('check.words-whole-not'); },
  get wholeLimit(): string { return t('check.words-whole-limit'); },
  get wrong(): string { return t('check.words-wrong'); },
  get none(): string { return t('check.words-none'); },
};

/** Why there was no check, one short line each. */
export const NO_CHECK_WHY = {
  /** A modem decode in the in box: the core stores the bytes and compares them with nothing. */
  get decode(): string { return t('check.why-decode'); },
  /** The modem build that decoded the burst writes no check. */
  get build(): string { return t('check.why-build'); },
  /** Too weak a signal to check the content (some blocks not whole). */
  get snr(): string { return t('check.why-snr'); },
  /** Some blocks checked whole, not all. */
  blocks: (whole: number, of: number): string => t('check.why-blocks', { whole, of }),
  /** The mode sends no check data. */
  get mode(): string { return t('check.why-mode'); },
  /** The log line gives no reason. */
  get none(): string { return t('check.why-none'); },
};

/**
 * A modem decode's sender or recipient when the decode holds no message header (the core stores
 * UNKNOWN; coordinator's ruling 2026-11-26): a dim mark in a list, a line in the detail view.
 */
export const NO_HEADER = {
  get mark(): string { return t('check.header-mark'); },
  get detail(): string { return t('check.header-detail'); },
};

/** The in box's word for a modem decode, where a list names what a row is (MAIN's Received). */
export const decodeSource = (): string => t('check.decode-source');

/** What MSG-VIEW says under the no-check line, over a decode's bytes. */
export const decodeBytesNote = (): string => t('check.decode-bytes-note');

/** The legend for the marks, three lines. */
export const checkLegend = (): readonly [string, string, string] => [
  t('check.legend-whole', { mark: CHECK_MARK.whole, words: CHECK_WORDS.whole, note: CHECK_WORDS.wholeNot }),
  t('check.legend-wrong', { mark: CHECK_MARK.wrong, words: CHECK_WORDS.wrong }),
  t('check.legend-none', { words: CHECK_WORDS.none }),
];

/** RX LOG's one-line legend under the list. */
export const checkLegendShort = (): string => t('check.legend-short', { whole_mark: CHECK_MARK.whole, whole: CHECK_WORDS.whole, wrong_mark: CHECK_MARK.wrong, wrong: CHECK_WORDS.wrong, none: CHECK_WORDS.none });

/** The detail view's line for a burst's check: what the mark means, or why there is none. */
export function checkDetail(result: string | undefined, why: string | null | undefined): string {
  if (result === 'real') return t('check.detail-whole', { mark: CHECK_MARK.whole, words: CHECK_WORDS.whole, limit: CHECK_WORDS.wholeLimit });
  if (result === 'content wrong') return t('check.mark-words', { mark: CHECK_MARK.wrong, words: CHECK_WORDS.wrong });
  return noCheckLine(why);
}

/** The detail line for no check. */
export function noCheckLine(why: string | null | undefined): string {
  const w = String(why ?? '').trim();
  return t('check.no-check-line', { prefix: CHECK_WORDS.none, why: w || NO_CHECK_WHY.none });
}

/**
 * The rx_log result words (docs/rx-events.md, frozen) and what a screen makes of them. The
 * three that say a burst decoded (real, UNVERIFIED, content wrong) show as "decoded" and leave
 * the verdict to the mark; the others show as they are.
 */
export const RESULT_UNCHECKED = 'UNVERIFIED';
const DECODED = new Set(['real', RESULT_UNCHECKED, 'content wrong']);

/** The mark for an rx_log result: ✓, ✗, or '' (no check). */
export function resultMark(result: string | undefined): string {
  if (result === 'real') return CHECK_MARK.whole;
  if (result === 'content wrong') return CHECK_MARK.wrong;
  return '';
}

/** The word a list shows for an rx_log result; never UNVERIFIED. */
export function resultWord(result: string | undefined): string {
  if (!result) return '';
  return DECODED.has(result) ? t('check.decoded') : result;
}

/** The RX LOG result filter's words: what each step shows. */
export const RESULT_FILTER_WORDS: Record<string, string> = {
  get real(): string { return t('check.mark-words', { mark: CHECK_MARK.whole, words: CHECK_WORDS.whole }); },
  get [RESULT_UNCHECKED](): string { return t('check.filter-none', { none: CHECK_WORDS.none }); },
  get 'content wrong'(): string { return t('check.mark-words', { mark: CHECK_MARK.wrong, words: CHECK_WORDS.wrong }); },
};
