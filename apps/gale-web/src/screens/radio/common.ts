// What the radio-side screens share (RADIO, CALLS, HEARD, HEALTH, CAPTURES; appliance-core
// 80f5721 docs/api.md "The radio side"): ages and times in words, the store line, and the
// channel as the core names it. Channels come by name only: the core turns every frequency
// into a name before it leaves (a channel-plan designator, a scan-plan label, a W<w>C<c>
// place, or "unlisted"), and core/secrets.ts drops any key a frequency could hide in.

import { useCallback, useEffect, useRef, useState } from 'react';
import type { CoreReply } from '../../core/types';
import { hidePaths } from '../../core/paths';
import { fmt, sheet, t } from '../../sheet';

/** How long ago, in plain words: "20 s ago", "15 min ago", "3 h ago", "2 days ago". */
export function agoText(seconds: unknown): string {
  const s = Number(seconds);
  if (seconds === null || seconds === undefined || !Number.isFinite(s)) return '-';
  if (s < 0) return t('radio.ago.just-now');
  if (s < 90) return fmt('radio-ago-s', { n: Math.round(s) });
  if (s < 90 * 60) return fmt('radio-ago-min', { n: Math.round(s / 60) });
  if (s < 36 * 3600) return fmt('radio-ago-h', { n: Math.round(s / 3600) });
  return fmt('radio-ago-days', { n: Math.round(s / 86400) });
}

/**
 * When a station was last heard (Unix seconds, against `now`), in the profile's form
 * (formats.radio-heard-form). "ago": the age, as agoText, with no hover. "time": the time, HH:MMZ for
 * today (UTC) and DD HH:MMZ before that, with the age as the hover text (ui-review PLAN.md, Task 1.12).
 */
export function heardText(last: unknown, now: number): { text: string; hover?: string } {
  const n = Number(last);
  const ago = agoText(now - n);
  if (sheet().formats['radio-heard-form'] !== 'time') return { text: ago };
  if (last === null || last === undefined || !Number.isFinite(n) || n <= 0) return { text: '-' };
  const iso = new Date(n * 1000).toISOString();
  const today = iso.slice(0, 10) === new Date(now * 1000).toISOString().slice(0, 10);
  const text = today
    ? fmt('radio-heard-today', { hh: iso.slice(11, 13), mm: iso.slice(14, 16) })
    : fmt('radio-heard-day', { dd: iso.slice(8, 10), hh: iso.slice(11, 13), mm: iso.slice(14, 16) });
  return { text, hover: ago };
}

/** A Unix time as HH:MM:SSZ (UTC), or "-". */
export function clockText(v: unknown): string {
  const n = Number(v);
  if (v === null || v === undefined || !Number.isFinite(n) || n <= 0) return '-';
  return fmt('radio-clock-z', { hms: new Date(n * 1000).toISOString().slice(11, 19) });
}

/** A Unix time as YYYY-MM-DD HH:MMZ (UTC), or "-". */
export function dayTimeText(v: unknown): string {
  const n = Number(v);
  if (v === null || v === undefined || !Number.isFinite(n) || n <= 0) return '-';
  const iso = new Date(n * 1000).toISOString();
  return fmt('radio-daytime-z', { day: iso.slice(0, 10), hm: iso.slice(11, 16) });
}

/** Seconds as "45 s", "10 min", "1 h 5 min". */
export function spanText(seconds: unknown): string {
  const s = Number(seconds);
  if (seconds === null || seconds === undefined || !Number.isFinite(s) || s < 0) return '-';
  if (s < 120) return fmt('radio-span-s', { n: Math.round(s * 10) / 10 });
  if (s < 3600) return fmt('radio-span-min', { n: Math.round(s / 60) });
  return fmt('radio-span-h', { h: Math.floor(s / 3600), m: Math.round((s % 3600) / 60) });
}

/** SINAD in dB, one decimal, or "-". */
export function sinadText(v: unknown): string {
  const n = Number(v);
  return v === null || v === undefined || v === '' || !Number.isFinite(n) ? '-' : fmt('radio-sinad', { n: n.toFixed(1) });
}

/** SINAD's number alone, one decimal, or "-". */
function sinadNumber(v: unknown): string {
  const n = Number(v);
  return v === null || v === undefined || v === '' || !Number.isFinite(n) ? '-' : n.toFixed(1);
}

/** Appendix A's integer display score. Missing, invalid, and 31 mean unknown. */
export function signalScoreText(score: unknown, valid: boolean = true): string {
  return valid && typeof score === 'number' && Number.isInteger(score) && score >= 0 && score <= 30
    ? String(score) : t('radio.score.unknown');
}

export function signalQualityText(sinad: unknown, score: unknown, valid = true): string {
  return fmt('radio-signal-quality', { sinad: sinadText(sinad), score: signalScoreText(score, valid) });
}

/** Use the three cells occupied by " dB" for the slash and score. */
export function compactSignalQualityText(sinad: unknown, score: unknown, valid = true): string {
  const reading = sinadNumber(sinad);
  const quality = signalScoreText(score, valid);
  return fmt('radio-signal-compact', { reading, score: quality === t('radio.score.unknown') ? t('radio.score.unknown-short') : quality });
}

/** A channel as the core named it; "-" for none. Never a frequency: the core sends names only. */
export function channelText(v: unknown): string {
  const s = String(v ?? '').trim();
  return s === '' ? '-' : s;
}

/**
 * The store line (80f5721: every radio reply carries `store {root, mounted, why?}` when
 * store-root is set). A drive that isn't mounted means what the screen shows is not the store.
 */
export function storeLine(r: CoreReply | null): string | null {
  const st = r?.store;
  if (!st || typeof st !== 'object') return null;
  const s = st as { mounted?: unknown; why?: unknown };
  if (s.mounted === true) return null;
  return s.why ? t('radio.store.not-mounted.why', { why: hidePaths(s.why) }) : t('radio.store.not-mounted');
}

/** A core without the radio calls (before 80f5721) answers "unknown cmd". */
export function notServed(r: CoreReply | null): boolean {
  return r !== null && !r.ok && /^unknown (cmd|command)/i.test(hidePaths(r.error ?? ''));
}

/** What a reply with no error text says. */
export const noReply = (): string => t('radio.no-reply');

/** The line a screen draws when the core has no radio calls. */
export const notServedText = (): string => t('radio.not-served');

/** A part that has no file (`available: false`): its reason, in the core's words. */
export function missing(part: unknown): string | null {
  if (!part || typeof part !== 'object') return t('radio.no-data');
  const p = part as { available?: unknown; why?: unknown };
  return p.available === false ? t('radio.not-available', { why: hidePaths(p.why ?? t('radio.no-data')) }) : null;
}

/**
 * A screen's read, again every `everyMs` while the screen is open (the spec's 2 s for live
 * tails). A slow reply never doubles: one read in flight at a time. The last good reply stays
 * while a read fails (the screen greys it, as on CORE DOWN).
 */
export function usePolled(read: () => Promise<CoreReply>, everyMs: number, key: unknown = null) {
  const [reply, setReply] = useState<CoreReply | null>(null);
  const [last, setLast] = useState<CoreReply | null>(null);
  const live = useRef(true);
  const inFlight = useRef(false);
  const load = useCallback(async () => {
    if (inFlight.current) return null;
    inFlight.current = true;
    try {
      const r = await read();
      if (live.current) {
        setReply(r);
        if (r.ok) setLast(r);
      }
      return r;
    } finally {
      inFlight.current = false;
    }
  }, [read]);
  useEffect(() => {
    live.current = true;
    void load();
    const timer = everyMs > 0 ? setInterval(() => void load(), everyMs) : null;
    return () => {
      live.current = false;
      if (timer) clearInterval(timer);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [load, everyMs, key]);
  return { reply, last, load };
}
