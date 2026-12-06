// The core's record rules, in one place: the station book, net schedules and the channel plan, as
// appliance-core 18d33ed checks them (src/ops.cpp book_put, sched_put,
// parse_days; src/channels.cpp valid_designator). The screens check with these before they ask,
// and the stub core answers with them. The core checks again; its word stands.

import { t } from '../sheet';

/** The core's book_key: capitals, runs of white space as one space, trimmed. */
export const bookKey = (v: unknown): string => String(v ?? '').trim().replace(/\s+/g, ' ').toUpperCase();

/** Every character a capital, a digit or one of `extra` (the core's chars_ok). */
export const charsOk = (v: string, extra: string): boolean => [...v].every((c) => /[A-Z0-9]/.test(c) || extra.includes(c));

/**
 * Near enough to the core's compose::looks_like_frequency for a check before asking: digits with a
 * decimal point, four digits or more, or a unit. It errs towards "looks like one".
 */
export const freqLike = (v: string): boolean => /\d+\.\d+|\d{4,}|[kKmM][hH][zZ]|\bHZ\b/i.test(v);

/** A channel designator: 1-12 of A-Z, 0-9 and -, with a letter, not like a frequency. */
export const designatorOk = (v: string): boolean => v.length >= 1 && v.length <= 12 && /^[A-Z0-9-]+$/.test(v) && /[A-Z]/.test(v) && !freqLike(v);
export const designatorRule = (): string => t('rule.designator');

/**
 * A channel's everyday label (an HFLink label): 1 to 16 letters, digits or - / . _, with a letter,
 * not like a frequency (appliance-core 34bf6ef channels.cpp valid_channel_label). Capitals.
 */
export const labelOk = (v: string): boolean => v.length >= 1 && v.length <= 16 && /^[A-Z0-9/._-]+$/.test(v) && /[A-Z]/.test(v) && !freqLike(v);
export const labelRule = (): string => t('rule.label');

/** A record name (book entry, net schedule): up to 64 of A-Z, 0-9, space, - / and . */
export const nameOk = (v: string): boolean => v.length >= 1 && v.length <= 64 && charsOk(v, ' -/.');

/** A book station's call: 2 to 12 of A-Z, 0-9 and - (the core's valid_call in ops.cpp). */
export const bookCallOk = (v: string): boolean => v.length >= 2 && v.length <= 12 && charsOk(v, '-');

const DAY_NAMES = ['SUN', 'MON', 'TUE', 'WED', 'THU', 'FRI', 'SAT'];
const DAY_FULL = ['SUNDAY', 'MONDAY', 'TUESDAY', 'WEDNESDAY', 'THURSDAY', 'FRIDAY', 'SATURDAY'];

/** The core's parse_days: DAILY, WEEKDAYS, WEEKENDS, MON..SUN or full names, 1-5 or L in front. */
export function parseDays(text: string): { days: string } | { error: string } {
  const out: string[] = [];
  const dayOf = (x: string) => {
    const i = DAY_NAMES.indexOf(x) >= 0 ? DAY_NAMES.indexOf(x) : DAY_FULL.indexOf(x);
    return i >= 0 ? DAY_NAMES[i] : '';
  };
  for (const tok of text.toUpperCase().split(/[,\s]+/).filter(Boolean)) {
    if (tok === 'DAILY') { out.push(...DAY_NAMES); continue; }
    if (tok === 'WEEKDAYS') { out.push(...DAY_NAMES.slice(1, 6)); continue; }
    if (tok === 'WEEKENDS') { out.push('SAT', 'SUN'); continue; }
    let d = dayOf(tok);
    let prefix = '';
    if (!d && tok.length > 3 && /^[1-5L]/.test(tok)) { prefix = tok[0]; d = dayOf(tok.slice(1)); }
    if (!d) return { error: t('rule.day-bad', { tok }) };
    out.push(prefix + d);
  }
  if (!out.length) return { error: t('rule.days-none') };
  return { days: [...new Set(out)].join(',') };
}
