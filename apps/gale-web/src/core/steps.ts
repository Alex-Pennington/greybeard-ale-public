// The station's steps (Application layer): the bench, dummy-load, confirm-PTT and first on-air
// steps, as gale-web reads them from the core (the core's docs/api.md, "Steps", core
// d158496; greybeard-ale docs/gale-tx.md, "The steps on the screen"). Pure functions.
//
// Alex, 2026-11-29: the steps are attested by an agent, by walk. The agent walking this screen
// makes each step's act and types its answer. It gives DUMMY LOAD only on Alex's word, in its
// session, that the radio feeds the dummy load, and ON AIR only on his word that it is on its
// antenna (docs/gale-tx.md, "Who attests, and how"). The screen says so on each question.
//
// No call and no frequency is shown. Every text from the core goes through safeText, except the
// step's audio tone ("a 1000 Hz tone"), which is not a radio frequency and is shown as the core
// gives it.

import type { CoreReply } from './types';
import { safeText } from '../screens/rxlog/rx';
import { t } from '../sheet';

type O = Record<string, unknown>;
const obj = (v: unknown): O | null => (v && typeof v === 'object' && !Array.isArray(v) ? (v as O) : null);
const num = (v: unknown): number | null => (typeof v === 'number' && Number.isFinite(v) ? v : null);

export type StepName = 'dummy_load' | 'bench' | 'ptt_line' | 'first_on_air' | 'ale_answer';
export const STEP_NAMES: readonly StepName[] = ['dummy_load', 'bench', 'ptt_line', 'first_on_air', 'ale_answer'];
/**
 * The rows of the operator kiosk's STEPS screen. Alex, 2026-12-04: BENCH and PTT LINE leave the operator
 * kiosk for the engineering kiosk (greybeard-ale scripts/test-menu.sh e12, tools/bench_steps.py); the core
 * and the station controller keep both steps, and steps still reports them.
 */
export const OPERATOR_STEPS: readonly StepName[] = ['dummy_load', 'first_on_air', 'ale_answer'];
/** The steps the engineering kiosk makes: not rows of STEPS, named with engineeringText() where the screen says them. */
export const ENGINEERING_STEPS: readonly StepName[] = ['bench', 'ptt_line'];
const engineeringText = (): string => t('step.engineering');
/** A step's name as the screen says it: an engineering step says where it is made. */
export function stepNamed(step: StepName): string {
  return ENGINEERING_STEPS.includes(step) ? t('step.named-engineering', { label: STEP_LABEL[step], where: engineeringText() }) : STEP_LABEL[step];
}
/** The steps that key the radio: they need a service. */
export const KEYING: readonly StepName[] = ['bench', 'first_on_air'];
/**
 * The steps made in one service: those that key, and ALE ANSWER, the grant of the standing mode
 * `ale` for one service (the core's docs/api.md, "Steps": `service` is required). ALE ANSWER keys
 * nothing itself.
 */
export const FOR_SERVICE: readonly StepName[] = ['bench', 'first_on_air', 'ale_answer'];
/**
 * The steps that are a grant, not a precondition of keying: ALE ANSWER is turned off when each test
 * run ends (ROADMAP 4.1 rule 8), so it is never named under "Not done" or counted in "Every step is done".
 */
export const GRANTS: readonly StepName[] = ['ale_answer'];
/** The prefix of a step's prepare id (the core's docs/api.md, "step_prepare"). */
export const STEP_ID_PREFIX = 'SP-';

export const STEP_LABEL: Record<StepName, string> = {
  get dummy_load() { return t('step.label.dummy_load'); },
  get bench() { return t('step.label.bench'); },
  get ptt_line() { return t('step.label.ptt_line'); },
  get first_on_air() { return t('step.label.first_on_air'); },
  get ale_answer() { return t('step.label.ale_answer'); },
};

/** What the agent attests, said on each step's question (docs/gale-tx.md, "Who attests, and how"). */
export const STEP_ATTEST: Record<StepName, string> = {
  get dummy_load() { return t('step.attest.dummy_load'); },
  get bench() { return t('step.attest.bench'); },
  get ptt_line() { return t('step.attest.ptt_line'); },
  get first_on_air() { return t('step.attest.first_on_air'); },
  get ale_answer() { return t('step.attest.ale_answer'); },
};

const TONE = /\ba (\d{3,4}) Hz tone\b/g;

/**
 * A step's text from the core as one line: safeText, but a step's audio tone (300 to 3000 Hz, "a
 * 1000 Hz tone") is kept, since it is not a radio frequency (the core's docs/api.md, "Steps").
 */
export function stepText(v: unknown): string {
  const s = String(v ?? '');
  const out: string[] = [];
  let at = 0;
  for (const m of s.matchAll(TONE)) {
    const hz = Number(m[1]);
    if (hz < 300 || hz > 3000) continue;
    out.push(safeText(s.slice(at, m.index)), m[0]);
    at = (m.index ?? 0) + m[0].length;
  }
  out.push(safeText(s.slice(at)));
  return out.filter((x) => x !== '').join(' ').replace(/\s+([.,;:])/g, '$1').trim();
}

export interface StepRow {
  step: StepName;
  label: string;
  ok: boolean;
  why: string;
  /** When its marker was written (dummy_load, ptt_line, first_on_air), or the bench key's time. */
  when: string;
  /** How old, in s (dummy_load, bench), or null. */
  age_s: number | null;
  /**
   * Always null for the dummy load now: its confirmation holds until it is cleared or the antenna
   * setup changes, never by time (Alex, 2026-11-30). Read only so an older controller's value shows nothing.
   */
  left_s: number | null;
  /** agent, root, or '' with no marker. */
  attested: string;
  /** More, on one line: the bench key's result, the PTT line confirmed. */
  detail: string;
  /** ALE ANSWER: the services whose table lists ale, and those it is granted in (the controller's row). */
  services: string[];
  granted: string[];
  /**
   * False when the step does not apply on this station: on a radio head (the 857Draws unit) only the
   * dummy-load step is made, and the other rows say why (greybeard-ale docs/station-controller.md,
   * "Local requests: the steps"). True when the controller does not say.
   */
  applies: boolean;
}

export interface Held {
  step: string;
  service: string;
  channel: string;
  state: string;
  left_s: number | null;
}

export interface StepsView {
  /** The steps could be read; else `why`. */
  ok: boolean;
  why: string;
  rows: StepRow[];
  next: StepName | null;
  held: Held | null;
  ptt: string;
  /** The controller's note on the steps, or '': on a radio head, that draws-dry-run is on. */
  note: string;
}

/**
 * The core's steps reply as rows. A refusal (6a92bde: ok false, `error` "the station controller:
 * <reason>", or "... isn't answering: <why>") gives no state: `why` says why, and the screen lists
 * the four steps each with that why. d158496 nested the controller's refusal (ok true, steps.ok
 * false with its `reason`); it is read the same way while that core is still on a station.
 */
export function stepsView(r: CoreReply | null): StepsView {
  const none = (why: string): StepsView => ({ ok: false, why, rows: [], next: null, held: null, ptt: '', note: '' });
  if (!r) return none(t('step.not-read'));
  if (!r.ok) return none(safeText(r.error ?? t('step.no-reply')) || t('step.no-reply'));
  const s = obj(r.steps);
  if (!s) return none(t('step.no-steps'));
  if (s.ok === false) return none(t('step.controller-refused', { reason: safeText(s.reason ?? s.error ?? t('step.no-reason')) }));
  const rows: StepRow[] = [];
  for (const step of STEP_NAMES) {
    // An older controller gives no ALE ANSWER row: it does not apply, with that why.
    const o = obj(s[step]) ?? (step === 'ale_answer' ? { ok: false, applies: false, why: noAleRow() } : {});
    const age = num(o.age_s);
    let detail = '';
    if (step === 'bench' && o.at) {
      const ks = num(o.keyed_s);
      const q = t('step.unknown');
      detail = t(ks !== null ? 'step.bench-detail-keyed' : 'step.bench-detail', { result: safeText(o.result) || q, ks: ks ?? '', unkey: safeText(o.unkey) || q, ptt: safeText(o.ptt) || q, channel: safeText(o.channel) || q, service: safeText(o.service) || q });
    }
    if (step === 'ptt_line' && o.ptt) detail = t('step.ptt-detail', { ptt: safeText(o.ptt) });
    const granted = names(o.granted);
    if (step === 'ale_answer' && granted.length) detail = t('step.granted-in', { services: granted.join(', ') });
    rows.push({
      step, label: STEP_LABEL[step], ok: o.ok === true, why: safeText(o.why),
      when: whenText(step === 'bench' ? o.at : o.written), age_s: age, left_s: num(o.left_s),
      attested: safeText(o.attested), detail, services: names(o.services), granted, applies: o.applies !== false,
    });
  }
  const n = String(s.next ?? '');
  const h = obj(s.held);
  return {
    ok: true, why: '', rows, next: (STEP_NAMES as readonly string[]).includes(n) ? (n as StepName) : null,
    held: h ? { step: safeText(h.step), service: safeText(h.service), channel: safeText(h.channel), state: safeText(h.state), left_s: num(h.left_s) } : null,
    ptt: safeText(s.ptt),
    note: safeText(s.note),
  };
}

/** A UTC stamp from the core as the screen shows it: 2026-11-29 16:34Z. Anything else as safeText gives it. */
export function whenText(v: unknown): string {
  const s = safeText(v);
  const m = /^(\d{4}-\d\d-\d\d)T(\d\d:\d\d)(?::\d\d(?:\.\d+)?)?Z$/.exec(s);
  return m ? `${m[1]} ${m[2]}Z` : s;
}

/** A duration in s as words: 50 s, 12 min, 2 h. */
export function ageText(s: number | null): string {
  if (s === null) return t('step.age-none');
  if (s < 120) return t('step.age-s', { n: Math.round(s) });
  if (s < 7200) return t('step.age-min', { n: Math.round(s / 60) });
  return t('step.age-h', { n: Math.round(s / 3600) });
}

/** The steps needed only for bench work once the station is on air (docs/gale-tx.md). */
export const BENCH_ONLY: readonly StepName[] = ['dummy_load', 'bench'];
const benchOnlyText = (): string => t('step.bench-only');
/** A row that does not apply on this station (a radio head's bench, PTT line and first on-air). */
const notHereText = (): string => t('step.not-here');
/** A controller that gives no ALE ANSWER row (one older than the step): the row does not apply, and says so. */
const noAleRow = (): string => t('step.no-ale-row');

const names = (v: unknown): string[] => (Array.isArray(v) ? v.map((x) => safeText(x)).filter(Boolean)
  : typeof v === 'string' && v ? v.split(/[,\s]+/).map((x) => safeText(x)).filter(Boolean) : []);

/** True when the first on-air key is recorded: the station keys on air. */
export function onAir(v: StepsView): boolean {
  return v.ok && v.rows.some((r) => r.step === 'first_on_air' && r.ok);
}

/**
 * A row's state in words, as the screen's State column shows it. On air, a dummy-load or bench row
 * not done is "for bench work only": an air key needs neither (docs/gale-tx.md).
 */
export function stateText(r: StepRow, air = false): string {
  if (!r.applies) return notHereText();
  if (!r.ok && air && BENCH_ONLY.includes(r.step)) return benchOnlyText();
  if (r.ok) {
    if (r.step === 'dummy_load') return dummyHolds(r);
    if (r.step === 'bench') return t('step.state-bench-done', { age: ageText(r.age_s) });
    if (r.step === 'ale_answer') return t('step.state-granted');
    return t('step.state-done');
  }
  return t('step.state-not-done');
}

/**
 * The dummy-load confirmation holding, in words: it holds until it is cleared or the antenna setup
 * changes (Alex, 2026-11-30), so the screen says when it was confirmed, never a time left.
 */
export function dummyHolds(r: StepRow): string {
  return r.when ? t('step.dummy-holds-when', { when: r.when }) : t('step.dummy-holds');
}

/** What a prepare asks: its question, the typed answer it wants, and the summary lines. */
export interface Prepared {
  id: string;
  question: string;
  phrase: string;
  lines: string[];
}

/** A step's prepare reply, read: question and phrase at the top level, else in `confirm`. null: not usable. */
export function prepared(step: StepName, p: CoreReply): Prepared | null {
  const id = typeof p.prepare_id === 'string' ? p.prepare_id : '';
  const c = obj(p.confirm) ?? {};
  const question = stepText(p.question ?? c.question);
  const phrase = typeof p.phrase === 'string' ? p.phrase : typeof c.phrase === 'string' ? c.phrase : '';
  if (!id.startsWith(STEP_ID_PREFIX) || !question || !phrase || (c.step !== undefined && c.step !== step)) return null;
  const lines: string[] = [];
  const where = [c.service ? t('step.where-service', { service: safeText(c.service) }) : '', c.channel ? t('step.where-channel', { channel: safeText(c.channel) }) : '', c.ptt ? t('step.where-ptt', { ptt: safeText(c.ptt) }) : '']
    .filter(Boolean).join(', ');
  // tone_hz never arrives: the client drops every reply key naming hz (core/secrets.ts). The tone is
  // in the question's own words.
  const tone = num(c.tone_hz) !== null && num(c.tone_s) !== null ? t('step.tone', { hz: num(c.tone_hz)!, s: num(c.tone_s)! }) : '';
  if (where || tone) lines.push(`${where}${where && tone ? ': ' : ''}${tone}.`);
  lines.push(STEP_ATTEST[step]);
  const exp = num(p.expires_s);
  if (exp !== null) lines.push(t('step.holds-for', { s: Math.round(exp) }));
  return { id, question, phrase, lines };
}

/** A step's act's reply in words, and whether it did what it was asked. */
export function stepResult(step: StepName, r: CoreReply): { ok: boolean; text: string } {
  const name = STEP_LABEL[step];
  const marker = obj(r.marker);
  const mark = marker ? t('step.marker-written', { name: safeText(marker.name), written: safeText(marker.written) }) : '';
  const ks = num(r.keyed_s);
  if (r.ok === true) {
    if (step === 'bench') return { ok: true, text: t(ks !== null ? 'step.bench-ok-s' : 'step.bench-ok', { name, ks: ks ?? '', unkey: safeText(r.unkey) || t('step.sent') }) };
    if (step === 'first_on_air') {
      const keyed = t(ks !== null ? 'step.air-keyed-s' : 'step.air-keyed', { name, ks: ks ?? '', unkey: safeText(r.unkey) || t('step.sent') });
      return marker ? { ok: true, text: `${keyed}; ${mark}` } : { ok: false, text: t('step.not-recorded', { keyed, why: safeText(r.marker_why) || t('step.no-marker') }) };
    }
    return { ok: true, text: `${t('step.done', { name })}${mark ? `; ${mark}` : ''}` };
  }
  // The core's words first: "the station controller: <reason>" says who refused (6a92bde).
  const why = stepText(r.error ?? r.reason ?? t('step.no-reply')) || t('step.no-reason');
  const unanswered = r.delivery === 'unknown' || (/^the station controller isn't answering/.test(String(r.error ?? '')) && !/; not sent$/.test(String(r.error ?? '')));
  if (unanswered && KEYING.includes(step)) {
    return { ok: false, text: t('step.unknown-result', { name, why }) };
  }
  if (r.keyed === true) return { ok: false, text: t(ks !== null ? 'step.keyed-then-s' : 'step.keyed-then', { name, ks: ks ?? '', why, unkey: safeText(r.unkey) || t('step.unknown') }) };
  return { ok: false, text: t('step.not-done-why', { name, why }) };
}
