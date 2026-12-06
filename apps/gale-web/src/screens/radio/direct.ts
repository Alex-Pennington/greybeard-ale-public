// RADIO's changes made at once, with no question (calls.ts DIRECT): h, H hold and r release, as
// gale-term's h, H and R are (tools/gale_term.py order). An order to the scanner changes only
// where the radio listens: it transmits nothing, queues nothing and deletes nothing, every hold
// ends by itself (at most 900 s), and the other key undoes it. This is the only file allowed to
// make them outside ask(), and calls.guard.ts checks it.
//
// The store: each goes through confirm/store.ts inStore with the frame's keypress, and carries
// expect_store (appliance-core 80f5721). In training the practice station has no scanner socket,
// so the core refuses every order there and says why.

import type { Api } from '../../core/api';
import type { CoreReply } from '../../core/types';
import { inStore } from '../../confirm/store';
import type { Keypress } from '../../state/context';
import { hidePaths } from '../../core/paths';
import { t } from '../../sheet';
import { noReply } from './common';

export type Say = (text: string, error?: boolean) => void;

/** At most 900 s (the scanner's limit); without seconds the scanner holds 600. */
export const HOLD_MAX_S = 900;
export const HOLD_DEFAULT_S = 600;

const err = (r: CoreReply) => hidePaths(r.error ?? noReply());

/** The note for an order's reply: the scanner's own words, or why it was refused. */
function orderNote(r: CoreReply, done: string, refused: string): { text: string; error: boolean } {
  if (r.ok) return { text: t('radio.order.ok', { done }), error: false };
  if (r.delivery === 'unknown') return { text: t('radio.order.unknown', { why: err(r) }), error: true };
  return { text: t('radio.order.refused', { refused, why: err(r) }), error: true };
}

/** h and H: hold plan window `window`, for `seconds` (default 600). r releases it. */
export async function doHold(api: Api, k: Keypress, window: number, seconds: number | undefined, say: Say, after: () => void): Promise<void> {
  const r = await inStore(api, k.training, () => api.scanner_hold({ window, seconds }));
  after();
  const n = orderNote(r, t('radio.hold.done', { window, seconds: r.ok ? String(r.seconds ?? seconds ?? HOLD_DEFAULT_S) : String(seconds ?? HOLD_DEFAULT_S) }), t('radio.hold.refused'));
  say(n.text, n.error);
}

/** r: scan again. h holds again. */
export async function doRelease(api: Api, k: Keypress, say: Say, after: () => void): Promise<void> {
  const r = await inStore(api, k.training, () => api.scanner_release());
  after();
  const n = orderNote(r, t('radio.release.done'), t('radio.release.refused'));
  say(n.text, n.error);
}

/** H's typed text: "WINDOW [SECONDS]", as gale-term's prompt. */
export function parseHold(text: string, windows: number | null): { ok: true; window: number; seconds?: number } | { ok: false; why: string } {
  const parts = text.trim().split(/\s+/).filter(Boolean);
  if (parts.length < 1 || parts.length > 2) return { ok: false, why: t('radio.hold.why.args') };
  const w = Number(parts[0]);
  if (!/^\d+$/.test(parts[0]) || w < 1) return { ok: false, why: t('radio.hold.why.window') };
  if (windows !== null && w > windows) return { ok: false, why: t('radio.hold.why.plan', { n: windows }) };
  if (parts.length === 1) return { ok: true, window: w };
  const s = Number(parts[1]);
  if (!/^\d+(\.\d+)?$/.test(parts[1]) || !(s > 0) || s > HOLD_MAX_S) return { ok: false, why: t('radio.why.seconds', { max: HOLD_MAX_S }) };
  return { ok: true, window: w, seconds: s };
}
