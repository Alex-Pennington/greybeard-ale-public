// TUNER (W3): how gale-web reads the core's tuner replies (docs/ldg-tuner.md section 5; gale-term
// tuner_call, tuner_err, tuner_not_served as built). The core forwards each tuner_* call to the
// tuner daemon's socket as it came and returns the daemon's reply: protocol ldg-tuner/1, ok,
// result or error {code, reason}, and the tuner block. A core without the calls answers its own
// "unknown cmd". No reply carries a frequency, and nothing here draws one.

import type { CoreReply } from '../../core/types';
import { sheet, t } from '../../sheet';

export const TUNER_PROTOCOL = 'ldg-tuner/1';
export const tunerNotAvailable = (): string => t('tuner.not-available');
export const tunerTraining = (): string => t('tuner.training');
export const tunerNoChannel = (): string => t('tuner.no-channel');

export type Block = Record<string, unknown>;

/** The core has no such call: its own "unknown cmd", or the daemon's unknown-cmd passed through. */
export function notServed(r: CoreReply): boolean {
  if (r.ok) return false;
  const e = r.error as unknown;
  if (e && typeof e === 'object') return (e as { code?: unknown }).code === 'unknown-cmd';
  return /^unknown cmd\b/i.test(String(e ?? ''));
}

/** A reply's error as one line: section 5.5's {code, reason}, or the core's own text. */
export function tunerErr(r: CoreReply): string {
  const e = r.error as unknown;
  if (e && typeof e === 'object') {
    const o = e as { code?: unknown; reason?: unknown };
    return `${String(o.code ?? '?')}: ${String(o.reason ?? '')}`.replace(/: $/, '');
  }
  return String(e ?? t('radio.no-reply'));
}

/**
 * A tuner reply checked: not served, a protocol other than ldg-tuner/1, or the reply itself.
 * `served` false only when the core says it has no such call.
 */
export function checked(r: CoreReply): { served: boolean; ok: boolean; reply: CoreReply; why: string; block: Block | null } {
  if (notServed(r)) return { served: false, ok: false, reply: r, why: tunerNotAvailable(), block: null };
  if (('protocol' in r || r.ok) && r.protocol !== TUNER_PROTOCOL) {
    return { served: true, ok: false, reply: r, why: t('tuner.protocol', { protocol: String(r.protocol ?? t('tuner.protocol.none')), want: TUNER_PROTOCOL }), block: null };
  }
  const block = r.tuner && typeof r.tuner === 'object' ? (r.tuner as Block) : null;
  return { served: true, ok: r.ok, reply: r, why: r.ok ? '' : tunerErr(r), block };
}

/** Why a tune can't be asked now by the tuner's own block, or null (gale-term tuner_gate). */
export function tuneBlocked(b: Block | null): string | null {
  if (!b) return t('tuner.blocked.no-block');
  if (b.tx_locked !== false) return t('tuner.blocked.tx-locked', { why: String(b.tx_why || t('tuner.blocked.tx-locked.default')) });
  if (b.present !== true) return t('tuner.blocked.absent', { why: String(b.port_error || b.port || t('tuner.blocked.absent.default')) });
  return null;
}

/** A UTC time from the block (YYYY-MM-DDTHH:MM:SS.mmmZ) as HH:MM:SSZ. */
export function atText(v: unknown): string {
  const s = String(v ?? '');
  return s.length >= 19 && s[10] === 'T' ? `${s.slice(11, 19)}Z` : s || '-';
}

export function num(v: unknown, digits: number): string {
  return typeof v === 'number' && Number.isFinite(v) ? v.toFixed(digits) : '-';
}

// ---- Rule 7: per-channel antennas (docs/ldg-tuner.md section 3 rule 7, 5.4, 5.7; gale-term
// tuner_rule7, tuner_rev3, tuner_override_words as built) ----
//
// Each channel names ant_rx and ant_tx, 1 or 2. The core sends tuner_channel on a channel change
// and tuner_pre_tx and tuner_post_tx around each transmit. They are the core's calls, not the
// operator's: gale-web has no key for them and api.ts has no function for them (TUNER_CORE_CALLS).
// The screen shows the channel block only. It never carries a frequency, and nothing here draws one.

/** The core's own tuner calls (section 5.7). No key sends them and api.ts has none of them. */
export const TUNER_CORE_CALLS = ['tuner_channel', 'tuner_pre_tx', 'tuner_post_tx'] as const;
/** The revision inside ldg-tuner/1 that serves rule 7 (section 5.2). */
export const TUNER_RULE7_REV = 2;
/** relays.port_by and the channel's post_tx_pending (section 5.7). */
export const TUNER_PORT_BY_REV = 3;
/** Rule 2: the daemon refuses a relay command at this forward power or more. */
export const TUNER_RF_ON_W = 0.1;
export const tunerNoRule7 = (rev: string) => t('tuner.no-rule7', { rev });

/** The values relays.port_by may take (section 5.7's table); the words for each are the sheet's tuner.port-by.<value>. */
export const TUNER_PORT_BY_KEYS = ['channel', 'pre_tx', 'post_tx', 'operator', 'recall', 'unknown'] as const;
export type PortBy = (typeof TUNER_PORT_BY_KEYS)[number];
/** relays.port_by in plain words, after "Antenna  <port>, " (section 5.7's table). */
export const portByWords = (by: PortBy): string => t(`tuner.port-by.${by}`);

/** The refusals contract_rev 2 adds (section 5.5), in plain words beside the daemon's own text: the sheet's tuner.plain.<code>, or null. */
export const tunerPlain = (code: string): string | null => (Object.hasOwn(sheet().text, `tuner.plain.${code}`) ? t(`tuner.plain.${code}`) : null);

export type Port = 1 | 2;
export interface Channel {
  ant_rx: Port | null;
  ant_tx: Port | null;
  recalled_on: Port | null;
}

const portOf = (v: unknown): Port | null => (v === 1 || v === 2 ? v : null);

/** The block's contract_rev as an integer, or null when absent (rev 1). */
export function contractRev(b: Block | null): number | null {
  const v = b?.contract_rev;
  return typeof v === 'number' && Number.isInteger(v) ? v : null;
}

/**
 * served: contract_rev 2 or more. channel: {ant_rx, ant_tx, recalled_on}, each 1, 2 or null, or
 * null when no channel is named yet (or the rule is not served).
 */
export function rule7(b: Block | null): { served: boolean; rev: number | null; channel: Channel | null } {
  const rev = contractRev(b);
  const served = rev !== null && rev >= TUNER_RULE7_REV;
  const ch = served ? b?.channel : null;
  if (!ch || typeof ch !== 'object' || Array.isArray(ch)) return { served, rev, channel: null };
  const c = ch as Record<string, unknown>;
  return { served, rev, channel: { ant_rx: portOf(c.ant_rx), ant_tx: portOf(c.ant_tx), recalled_on: portOf(c.recalled_on) } };
}

/** The port the daemon last sent (relays.antenna): 1, 2 or null. */
export function tunerPort(b: Block | null): Port | null {
  const rl = b?.relays;
  return rl && typeof rl === 'object' ? portOf((rl as Record<string, unknown>).antenna) : null;
}

/**
 * contract_rev 3's fields, or null before rev 3: port_by (one of TUNER_PORT_BY's keys, "unknown"
 * for anything else), pending (true only when the channel says so) and since (its UTC, or null).
 */
export function rev3(b: Block | null): { portBy: PortBy; pending: boolean; since: string | null } | null {
  const rev = contractRev(b);
  if (rev === null || rev < TUNER_PORT_BY_REV) return null;
  const rl = (b?.relays && typeof b.relays === 'object' ? b.relays : {}) as Record<string, unknown>;
  const by = typeof rl.port_by === 'string' && (TUNER_PORT_BY_KEYS as readonly string[]).includes(rl.port_by) ? (rl.port_by as PortBy) : 'unknown';
  const ch = (b?.channel && typeof b.channel === 'object' ? b.channel : {}) as Record<string, unknown>;
  const pending = ch.post_tx_pending === true;
  const since = pending && typeof ch.post_tx_pending_since === 'string' ? ch.post_tx_pending_since : null;
  return { portBy: by, pending, since };
}

/**
 * With a channel named and the tuner on a port that isn't its ant_rx: what that means. With
 * port_by (rev 3), the core's tuner_pre_tx onto ant_tx is the pre-transmit switch and anything
 * else is an override. Without it (rev 2) the pre-transmit switch is inferred: on ant_tx with this
 * channel's recall run there. null when the tuner is on ant_rx.
 */
export function overrideWords(ch: Channel | null, port: Port | null, portBy: PortBy | null): string | null {
  if (!ch || ch.ant_rx === null || port === null || port === ch.ant_rx) return null;
  const transmit = portBy === null ? port === ch.ant_tx && ch.recalled_on === port : port === ch.ant_tx && portBy === 'pre_tx';
  return t(transmit ? 'tuner.override.transmit' : 'tuner.override.override', { rx: ch.ant_rx });
}

/** The meter's forward power, when it reads RF on (rule 2): the watts, else null. */
export function rfOn(b: Block | null): number | null {
  const mt = b?.meter;
  if (!mt || typeof mt !== 'object') return null;
  const w = (mt as Record<string, unknown>).fwd_w;
  return typeof w === 'number' && Number.isFinite(w) && w >= TUNER_RF_ON_W ? w : null;
}
