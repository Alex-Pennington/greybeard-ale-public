// The operator's ALE call (Data link: link control, MIL-STD-188-141B D.4.2.8.1), as gale-web reads
// it from the core (the core's docs/api.md, "ALE calls"; greybeard-ale docs/station-controller.md,
// "ALE link control"). Pure functions: the address an entry is called at, the y's summary, the
// result of the y, and the BOOK panel's lines from ale_calls.
//
// A call is an operator transmission: one question, the keyboard y, then the core's claim with `to`;
// the controller keys each frame through gale-key under control local, never under the standing
// grant `ale` (which covers only the answer to a call to this station). Collective calls use the same confirmation.

import { aleKind } from './ale-address';
import type { CoreReply } from './types';
import { coreText } from './scanner';
import { fmt, t as say } from '../sheet';

type O = Record<string, unknown>;
const obj = (v: unknown): O | null => (v && typeof v === 'object' && !Array.isArray(v) ? (v as O) : null);
const arr = (v: unknown): O[] => (Array.isArray(v) ? v.map(obj).filter((x): x is O => x !== null) : []);
const t = (v: unknown): string => coreText(v ?? '');
const num = (v: unknown): number | null => (typeof v === 'number' && Number.isFinite(v) ? v : null);
const names = (v: unknown): string[] => (Array.isArray(v) ? v.filter((x): x is string => typeof x === 'string' && /^[a-z_]{1,32}$/.test(x)) : []);

export type FollowOnRole = 'data' | 'voice';
export interface FollowOnChoice { service: string; channel: string; role: FollowOnRole }
export const isFollowOnRole = (v: unknown): v is FollowOnRole => v === 'data' || v === 'voice';
export const followOnWords = (role: FollowOnRole): string => say(role === 'data' ? 'ale.follow-on.data' : 'ale.follow-on.voice');

/** The prefix of an ALE call's prepare id (the core's docs/api.md, "ale_call_prepare"). */
export const ALE_ID_PREFIX = 'AC-';
/** An individual ALE address: 1 to 15 of A-Z and 0-9 (the core's and the controller's own rule). */
const INDIVIDUAL = /^[A-Z0-9]{1,15}$/;
const individualRule = (): string => say('ale.rule-individual');
const noGroupCalls = (): string => say('ale.no-group-calls');

/** What BOOK needs of an entry to call it. */
export interface Callable {
  name: string;
  kind: string;
  call: string;
  ale: string;
  members?: string;
}

/**
 * The address an entry is called at: its ALE address, else its call when that is an individual
 * address (a station's ALE address is its service address, which the book holds as its call). Or
 * why it cannot be called.
 */
export function aleAddress(e: Callable): { to: string } | { why: string } {
  if (e.kind === 'collective' && e.members) {
    const to = e.members.replace(/;/g, ',');
    if (aleKind(to) === 'group') return { to };
  }
  if (e.kind === 'collective') return { why: say('ale.collective', { name: e.name, note: noGroupCalls() }) };
  if (e.ale) {
    if (aleKind(e.ale)) return { to: e.ale };
    if (/[@?,]/.test(e.ale)) return { why: say('ale.group-address', { ale: e.ale, note: noGroupCalls() }) };
    return INDIVIDUAL.test(e.ale) ? { to: e.ale } : { why: say('ale.not-individual', { ale: e.ale, rule: individualRule() }) };
  }
  if (INDIVIDUAL.test(e.call)) return { to: e.call };
  return { why: say('ale.no-ale-address', { name: e.name, call: e.call || say('ale.none-call'), rule: individualRule() }) };
}

/** The y's summary lines, from the prepare's `confirm`: where the call goes and how it keys. */
export function aleLines(p: CoreReply): string[] {
  const c = obj(p.confirm) ?? {};
  const lines = [say('ale.confirm-line', { channel: t(c.channel) || say('ale.unknown'), service: t(c.service) || say('ale.unknown'), control: t(c.control) || say('ale.local') })];
  if (c.call === 'group' || c.call === 'allcall' || c.call === 'anycall') lines.push(say('ale.' + c.call));
  if (isFollowOnRole(c.follow_on)) lines.push(followOnWords(c.follow_on));
  if (c.lqa_poll === true) lines.push(say('ale.confirm-poll'));
  if (c.lqa_select === true) lines.push(say(c.lqa_ranked === true ? 'ale.confirm-ranked' : 'ale.confirm-lqa-default'));
  const exp = typeof p.expires_s === 'number' ? p.expires_s : null;
  if (exp !== null) lines.push(say('ale.holds-for', { s: Math.round(exp) }));
  return lines;
}

/** The y's act's reply in words: placed (calling, or waiting for the radio), or not and why. */
export function aleResult(to: string, r: CoreReply): { ok: boolean; text: string } {
  if (r.ok !== true) return { ok: false, text: say('ale.not-placed', { to, why: t(r.error ?? say('ale.no-reply')) || say('ale.no-reason') }) };
  if (r.granted === false) return { ok: true, text: say('ale.placed-waiting', { to, waiting: t(r.waiting) || say('ale.in-line') }) };
  return { ok: true, text: say('ale.placed-calling', { to, channel: t(r.channel) || say('ale.unknown'), service: t(r.service) || say('ale.unknown') }) };
}

/**
 * An LQA measurement both ways (the core's AleLqa; MIL-STD-188-141B Table A-XIII): rx how this station heard the
 * other, tx how the other heard this station. BER is the table's code, SINAD dB; each 0 to 30, null when not given.
 */
export interface AleLqa {
  rxBer: number | null;
  rxSinad: number | null;
  txBer: number | null;
  txSinad: number | null;
}

/** An entry of the station controller's LQA store (the core's AleLqaStored): failed, or its measurement. */
export interface AleLqaStored {
  service: string;
  to: string;
  channel: string;
  failed: boolean;
  lqa: AleLqa | null;
}

const code = (v: unknown): number | null => (typeof v === 'number' && Number.isInteger(v) && v >= 0 && v <= 30 ? v : null);
function lqaOf(v: unknown): AleLqa | null {
  const o = obj(v);
  return o ? { rxBer: code(o.rx_ber), rxSinad: code(o.rx_sinad), txBer: code(o.tx_ber), txSinad: code(o.tx_sinad) } : null;
}

export interface AleCall {
  claim: string;
  to: string;
  /** When the y placed it, as the core gives it (ISO 8601). */
  placed: string;
  service: string;
  channel: string;
  state: string;
  why: string;
  since: string;
  /** When the controller gave the outcome state is read from: for ended or failed, the link's end or the call's failure ('' when none). */
  at: string;
  /**
   * Where the called station's reply started, ms after the call left the air, as the station
   * controller measured it here (the core's AleCallState reply_ms; greybeard-ale docs/ale-link.md,
   * "The reply's start"); null until it gives one.
   */
  replyMs: number | null;
  /** Twr beside it (twr_ms), ms; null with replyMs. */
  twrMs: number | null;
  /** The most replyMs can read early (reply_early_ms), ms; null with a replyMs: not bounded. */
  earlyMs: number | null;
  /** The terms not in replyMs, as the controller names them (reply_unmeasured). */
  replyNot: string[];
  /**
   * The late terms the controller measured (reply_tx_start_ms, reply_rx_path_ms), ms; null: not measured. The
   * call's player start-up to its sound card's start, and the receive path's least lag to ale-link. replyMs is not
   * moved by them (greybeard-ale docs/ale-link.md, "The reply's start").
   */
  txStartMs: number | null;
  rxPathMs: number | null;
  /** A completed LQA poll's measurement (state polled), or null. */
  lqa: AleLqa | null;
}

/**
 * A call to this station, answered or not, with the answer phase by phase as the controller timed it (the core's
 * AleAnswer; greybeard-ale docs/ale-link.md, "The answer's timing"): each ms from the stamp before it, null where it
 * gave none.
 */
export interface AleAnswerRow {
  from: string;
  service: string;
  /** The label the call was answered on; '' for a call not answered (or a core older than the field). */
  channel: string;
  result: string;
  why: string;
  at: string;
  /** The call's decoded end to ale-link's answer frame. */
  txMs: number | null;
  /** To the controller's order. */
  orderMs: number | null;
  /** To the DUMMY LOAD attestation read back (a radio head). */
  gateMs: number | null;
  /** To draws-send's start (a radio head). */
  sendMs: number | null;
  /** To the Pi's PTT on (a radio head, the Pi's clock). */
  pttMs: number | null;
  /** To gale-key's player start, or on a radio head to the Pi's play start (draws-txwav's play_start, the Pi's clock). */
  playMs: number | null;
  /** The call's decoded end to the last of them. */
  sumMs: number | null;
  /** The receive path's least lag to ale-link, on the sender's clock. */
  rxMs: number | null;
  /** An LQA poll this station answered (result polled): the measurement, or null. */
  lqa: AleLqa | null;
}

export interface AleView {
  /** ale_calls was read; else `why`. */
  ok: boolean;
  why: string;
  /** The radio ALE link control runs on, or '' with `none` saying why there is none. */
  radio: string;
  service: string;
  none: string;
  lqaPoll: boolean;
  lqaSelect: boolean;
  /** The controller's LQA store (ale.lqa), read only: BOOK's pick shows it beside each channel. */
  store: AleLqaStored[];
  calls: AleCall[];
  followOn: FollowOnChoice[];
  linked: { claim: string; to: string; role: string; service: string; channel: string; since: string }[];
  answers: AleAnswerRow[];
}

export function aleView(r: CoreReply | null): AleView {
  const empty = { lqaPoll: false, lqaSelect: false, store: [], radio: '', service: '', none: '', calls: [], followOn: [], linked: [], answers: [] };
  if (!r) return { ok: false, why: say('ale.not-read'), ...empty };
  if (!r.ok) return { ok: false, why: t(r.error ?? say('ale.no-reply')) || say('ale.no-reply'), ...empty };
  const a = obj(r.ale) ?? {};
  return {
    ok: true, why: '', radio: t(a.radio), service: t(a.service), none: t(a.radio) ? '' : t(a.why) || say('ale.no-link-control'),
    followOn: arr(a.follow_on).flatMap((row) => {
      const service = t(row.service), channel = t(row.channel);
      return service && channel && isFollowOnRole(row.role) ? [{ service, channel, role: row.role }] : [];
    }),
    lqaPoll: a.lqa_poll === true, lqaSelect: a.lqa_select === true,
    store: arr(a.lqa).map((e) => ({ service: t(e.service), to: t(e.to), channel: t(e.channel), failed: e.failed === true, lqa: e.failed === true ? null : lqaOf(e.lqa) }))
      .filter((e) => e.service && e.to && e.channel),
    calls: arr(r.calls).map((c) => ({
      claim: t(c.claim), to: t(c.to), placed: t(c.placed), service: t(c.service), channel: t(c.channel), state: t(c.state), why: t(c.why), since: t(c.since), at: t(c.at),
      replyMs: num(c.reply_ms), twrMs: num(c.twr_ms), earlyMs: num(c.reply_early_ms), replyNot: names(c.reply_unmeasured),
      txStartMs: num(c.reply_tx_start_ms), rxPathMs: num(c.reply_rx_path_ms), lqa: lqaOf(c.lqa),
    })),
    linked: arr(r.linked).map((l) => ({ claim: t(l.claim), to: t(l.to), role: t(l.role), service: t(l.service), channel: t(l.channel), since: t(l.since) })),
    answers: arr(r.answers).map((x) => ({
      from: t(x.from), service: t(x.service), channel: t(x.channel), result: t(x.result), why: t(x.why), at: t(x.at),
      txMs: num(x.answer_tx_ms), orderMs: num(x.answer_order_ms), gateMs: num(x.answer_gate_ms), sendMs: num(x.answer_send_ms),
      pttMs: num(x.answer_ptt_ms), playMs: num(x.answer_play_ms), sumMs: num(x.answer_sum_ms), rxMs: num(x.answer_rx_ms),
      lqa: lqaOf(x.lqa),
    })),
  };
}

/** An ISO 8601 time as its time of day: 2026-11-30T15:00:01Z is 15:00:01Z. Anything else as it is. */
export function clockText(v: string): string {
  const m = /T(\d\d):(\d\d):(\d\d)(?:\.\d+)?Z$/.exec(v);
  return m ? fmt('clock', { hh: m[1], mm: m[2], ss: m[3] }) : v;
}

/** The terms the controller leaves out of the reply's start, in words (greybeard-ale docs/ale-link.md). */
const REPLY_TERMS: Record<string, string> = {
  get rx_path() { return say('ale.term.rx_path'); },
  get tx_start() { return say('ale.term.tx_start'); },
  get tx_tail() { return say('ale.term.tx_tail'); },
  get decoder_refine() { return say('ale.term.decoder_refine'); },
  get first_word_lost() { return say('ale.term.first_word_lost'); },
};
export const noReplyStart = (): string => say('ale.no-reply-start');

/** A term's words once part of it is measured: the part still not counted. */
const REPLY_TERMS_REST: Record<string, string> = {
  get rx_path() { return say('ale.term-rest.rx_path'); },
  get tx_start() { return say('ale.term-rest.tx_start'); },
};
/** The measured late terms, in words, each followed by its value (reply_tx_start_ms, reply_rx_path_ms). */
const measuredTxStart = (): string => say('ale.measured-tx-start');
const measuredRxPath = (): string => say('ale.measured-rx-path');

/** The words for a start whose early reading has no bound (the call's end was the key's, not its player's). */
export const earlyUnbounded = (): string => say('ale.early-unbounded');

/**
 * The reply's start beside Twr and the most it can read early, as BOOK shows it: "reply started 1043.5 ms
 * after the call (Twr 1306.7 ms; reads early by at most 4.0 ms; measured late: the call's player start-up to its
 * sound card's start 45.2 ms; not counted: the receive path, the call's player start-up past its sound card's
 * start)"; '' when the core gave none. A measured late term is shown beside the start, never taken off it.
 */
export function replyText(c: AleCall): string {
  if (c.replyMs === null) return '';
  const measured: Record<string, number | null> = { tx_start: c.txStartMs, rx_path: c.rxPathMs };
  const not = c.replyNot.map((x) => (measured[x] != null ? REPLY_TERMS_REST[x] : REPLY_TERMS[x]) ?? x).join(', ');
  const late = [
    ...(c.replyNot.includes('tx_start') && c.txStartMs !== null ? [say('ale.measured-term', { words: measuredTxStart(), ms: c.txStartMs.toFixed(1) })] : []),
    ...(c.replyNot.includes('rx_path') && c.rxPathMs !== null ? [say('ale.measured-term', { words: measuredRxPath(), ms: c.rxPathMs.toFixed(1) })] : []),
  ].join(', ');
  const early = c.earlyMs === null ? earlyUnbounded() : say('ale.early-by', { ms: c.earlyMs.toFixed(1) });
  return say('ale.reply', {
    ms: c.replyMs.toFixed(1), twr: c.twrMs === null ? say('ale.unknown') : say('ale.ms', { ms: c.twrMs.toFixed(1) }), early,
    late: late ? say('ale.measured-late', { late }) : '', not: not ? say('ale.not-counted', { not }) : '',
  });
}

/**
 * An LQA measurement both ways in words, with `to` the other station: "heard here BER 3, SINAD 21 dB; heard at X BER
 * 4, SINAD 18 dB"; a value not given reads as the unknown word; no measurement at all says so.
 */
export function lqaText(to: string, q: AleLqa | null): string {
  if (!q) return say('ale.lqa-none');
  const v = (x: number | null) => (x === null ? say('ale.unknown') : String(x));
  return say('ale.lqa', { to: to || say('ale.unknown'), rx_ber: v(q.rxBer), rx_sinad: v(q.rxSinad), tx_ber: v(q.txBer), tx_sinad: v(q.txSinad) });
}

/**
 * One call placed here, as BOOK shows it, with when it was placed so each call reads apart:
 * "ALE call to X (placed 15:00:01Z): linked on CH (S) since T; reply started N ms after the call (Twr M ms; ...)",
 * or failed and why. A linked call with no reply start from the core says so.
 */
export function callLine(c: AleCall): string {
  const head = c.placed ? say('ale.call-head-placed', { to: c.to, at: clockText(c.placed) }) : say('ale.call-head', { to: c.to });
  const where = c.channel ? say('ale.call-where', { channel: c.channel, service: c.service || say('ale.unknown') }) : '';
  const reply = replyText(c);
  const tail = reply ? `; ${reply}` : '';
  if (c.state === 'linked') return say('ale.call-linked', { head, where, since: c.since ? say('ale.call-since', { at: clockText(c.since) }) : '', reply: reply || noReplyStart() });
  if (c.state === 'calling') return say('ale.call-calling', { head, where });
  if (c.state === 'waiting') return c.why ? say('ale.call-waiting-why', { head, why: c.why }) : say('ale.call-waiting', { head });
  if (c.state === 'failed') return say('ale.call-failed', { head, why: c.why || say('ale.no-reason'), tail });
  // An individual LQA poll ends the exchange with its measurement (MIL-STD-187-721D 5.4.3.1): a poll, not an ended call.
  if (c.state === 'polled') return say('ale.call-polled', { head, where, lqa: lqaText(c.to, c.lqa) });
  return c.why ? say('ale.call-ended-why', { head, why: c.why, tail }) : say('ale.call-ended', { head, tail });
}

/** The answer's phases in words, in order, each as "<words> +N ms" (answerTiming). */
const ANSWER_PHASES: [keyof AleAnswerRow, string][] = [
  ['txMs', 'ale.phase.txMs'],
  ['orderMs', 'ale.phase.orderMs'],
  ['gateMs', 'ale.phase.gateMs'],
  ['sendMs', 'ale.phase.sendMs'],
  ['pttMs', 'ale.phase.pttMs'],
  ['playMs', 'ale.phase.playMs'],
];

/**
 * The answer phase by phase, as BOOK shows it on the called station (greybeard-ale docs/ale-link.md, "The answer's
 * timing"): "the answer: ale-link's frame +802.0 ms, the order +3.1 ms, ...; 1050.1 ms from the call's decoded end
 * to PTT on; the call's end decoded late by the receive path, at least 104.9 ms (the sender's clock); not counted:
 * PTT on to the audio". Each phase runs from the one before it; '' when the controller timed none.
 */
export function answerTiming(x: AleAnswerRow): string {
  const phases = ANSWER_PHASES.filter(([k]) => x[k] !== null).map(([k, w]) => say('ale.phase', { words: say(w), ms: (x[k] as number).toFixed(1) }));
  if (!phases.length && x.sumMs === null && x.rxMs === null) return '';
  // a radio head with its play start measured: the sum runs to the audio's start, and nothing is left uncounted
  const to = say(x.pttMs !== null && x.playMs !== null ? 'ale.answer-to-audio' : x.pttMs !== null ? 'ale.answer-to-ptt'
    : x.playMs !== null ? 'ale.answer-to-player' : 'ale.answer-to-order');
  const not = x.pttMs !== null && x.playMs !== null ? '' : x.pttMs !== null ? say('ale.answer-not-ptt')
    : x.playMs !== null ? say('ale.answer-not-player') : '';
  return [
    say('ale.answer', { phases: phases.join(', ') || say('ale.no-phase') }),
    ...(x.sumMs !== null ? [say('ale.answer-sum', { ms: x.sumMs.toFixed(1), to })] : []),
    ...(x.rxMs !== null ? [say('ale.answer-rx', { ms: x.rxMs.toFixed(1) })] : []),
    ...(not ? [say('ale.answer-not-counted', { what: not })] : []),
  ].join('; ');
}

/** A call to this station, as BOOK shows it: answered (with its answer's timing), or not answered and why (no ALE answers grant). */
export function answerLine(x: AleAnswerRow): string {
  if (x.result === 'refused') return say('ale.answer-refused', { from: x.from, why: x.why || say('ale.no-reason') });
  if (x.result === 'polled') {
    const where = x.channel ? say('ale.call-where', { channel: x.channel, service: x.service || say('ale.unknown') }) : '';
    return say('ale.answer-polled', { from: x.from, where, lqa: lqaText(x.from, x.lqa) });
  }
  const timing = answerTiming(x);
  const tail = timing ? `; ${timing}` : '';
  if (x.result === 'linked') return say('ale.answer-linked', { from: x.from, service: x.service || say('ale.unknown'), tail });
  if (x.result === 'failed') return say('ale.answer-failed', { from: x.from, why: x.why || say('ale.no-reason'), tail });
  return x.why ? say('ale.answer-ended-why', { from: x.from, why: x.why, tail }) : say('ale.answer-ended', { from: x.from, tail });
}

/** Prefer the current controller claim. Older cores only expose claims in call history. */
export function liveCall(v: AleView): Pick<AleCall, 'claim' | 'to'> | null {
  return v.linked.find((l) => l.claim) ?? v.calls.find((c) => c.state === 'linked')
    ?? v.calls.find((c) => c.state === 'calling' || c.state === 'waiting') ?? null;
}
