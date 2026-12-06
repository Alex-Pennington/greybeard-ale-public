// The stub core's station steps (the core's docs/api.md, "Steps", core d158496): steps,
// step_prepare, step_confirm and step_cancel, with the station controller's and gale-key's rules
// as greybeard-ale docs/gale-tx.md and docs/station-controller.md give them. Practice values only:
// nothing here keys or writes anything; the "markers" are fields of this object.
//
// Every refusal of the controller's comes in the core's one shape (6a92bde, docs/api.md "Steps"):
// {ok: false, error: "the station controller: <reason>", reason, exit}; a controller that does not
// answer, "the station controller isn't answering: <why>" (silent). The core's own refusals
// (training, EMCON, the typed answer, the dialog) are its own words.
//
// The second station profile (a radio head, head()): its radio keys itself and has no gale-key, so
// the controller answers steps itself. It makes the dummy-load step in gale-key's place, and its
// interlock is the unit's transmit gate (the Pi's tx-enabled file); bench, the PTT line and first
// on-air do not apply there, each with applies false and its why, and their prepares are refused
// with it (greybeard-ale docs/station-controller.md, "Local requests: the steps", "The dummy-load
// interlock"). headDry stands for draws-dry-run = yes: steps carries its note.

import type { CoreReply } from './types';

export type StepName = 'dummy_load' | 'bench' | 'ptt_line' | 'first_on_air' | 'ale_answer';
const STEPS: readonly StepName[] = ['dummy_load', 'bench', 'ptt_line', 'first_on_air', 'ale_answer'];
const KEYING: readonly StepName[] = ['bench', 'first_on_air'];
const PHRASE: Record<StepName, string> = { dummy_load: 'DUMMY LOAD', bench: 'y', ptt_line: 'IT KEYED', first_on_air: 'ON AIR', ale_answer: 'ALE ANSWER' };
/** The controller's question for ALE ANSWER (docs/station-controller.md, "Local requests: the steps"). */
export const ALE_ANSWER_QUESTION = "Answer ALE calls to this station's own address, under automatic control, until the run ends or it is turned off.";
const HOUR_MS = 3600_000;
/** The steps that do not apply on a radio head, with the controller's why (gale_rx.py UNIT_STEP_WHY). */
export const HEAD_WHY: Record<Exclude<StepName, 'dummy_load' | 'ale_answer'>, string> = {
  bench: 'not on the 857Draws unit: every key on it needs the dummy-load interlock, and a send from COMPOSE is its bench key',
  ptt_line: "not on the 857Draws unit: its PTT is the Pi's DRAWS hardware line, keyed by draws-send, and no gale-key keys it",
  first_on_air: 'not on the 857Draws unit: it is tested on the dummy load only (Alex, 2026-11-28), so every key on it needs the dummy-load interlock',
};
/** The ALE ANSWER row's why on a radio head (gale_rx.py). */
export const HEAD_ALE_WHY = "not applicable: draws-ssh-hold is not yes in gale-rx.conf: without the held-open connection the 857Draws unit cannot start an answer inside Twr";
export const HEAD_DUMMY_WHY = 'no tx-enabled file on the 857Draws unit: the dummy load has not been confirmed';
export const HEAD_DRY_NOTE = 'draws-dry-run = yes in gale-rx.conf: the unit keys nothing, whatever the interlock';
/** The controller's why when the antenna setup changed since the dummy load was confirmed (radio_mode.ANTENNA_CHANGED). */
export const ANTENNA_CHANGED = 'the antenna setup changed since the dummy load was confirmed: confirm it again';
export const TRAINING_WHY = 'training: the station\'s steps are not taken in practice';

interface Dialog {
  step: StepName;
  conn: number;
  at: number;
  phrase: string;
  service: string;
  channel: string;
  state: 'prepared' | 'spent';
}

/** What the stub core lends the steps: its clock, connection, EMCON, training and send channels. */
export interface StepsHost {
  now(): number;
  conn(): number;
  emcon(): boolean;
  training(): boolean;
  /** The service's send channel, or '' when it has none; null: no table for the service. */
  sendChannel(service: string): string | null;
  /** The controller's ALE ANSWER row (docs/station-controller.md, "Local requests: the steps"), when it has one. */
  ale?(): Record<string, unknown>;
  /** gale-key's grant of ale for a service: the ALE ANSWER step's act. */
  grantAle?(service: string): void;
}

const iso = (t: number) => new Date(t).toISOString();
const CTL = 'the station controller';
/** The controller's refusal, as the core passes it on: nothing nested. */
const refusal = (reason: string, extra: Record<string, unknown> = {}): CoreReply => ({ ok: false, error: `${CTL}: ${reason}`, reason, ...extra });

export class StubSteps {
  /** The markers and the key log, as gale-key keeps them: times in ms, or null. */
  dummyAt: number | null = null;
  /**
   * The antenna setup changed since the dummy load was confirmed (tests): the confirmation is void.
   * It holds until then, never lapsing by time (Alex, 2026-11-30).
   */
  antennaChanged = false;
  dummyAttested: 'agent' | 'root' = 'agent';
  bench: { at: number; result: 'keyed' | 'cut'; service: string; channel: string } | null = null;
  pttAt: number | null = null;
  onAirAt: number | null = null;
  /** A radio head (head()): no gale-key. */
  isHead = false;
  /** On a radio head, draws-dry-run = yes (tests). */
  headDry = false;
  /** How the next keying step's key ends (tests): keyed, or cut. */
  keyResult: 'keyed' | 'cut' = 'keyed';
  /** The step whose claim the controller holds (bench, first_on_air), from its prepare; ordered while it keys. */
  held: { step: StepName; service: string; channel: string; at: number; state?: 'prepared' | 'ordered' } | null = null;
  /**
   * How long a step that keys takes, in ms: its step_confirm is answered when the key ends, as the
   * core answers it on its own thread (core dbbece9, docs/api.md "rid"), while every other call is
   * answered meanwhile. StubTransport holds the reply this long (takeKey); 0 answers at once.
   */
  keyMs = 1000;
  /** The key under way: its end (what the key leaves behind), taken by StubTransport. */
  private keyEnd: { ms: number; end: () => void } | null = null;

  /** The key the last step_confirm started, for StubTransport to end after its time; null with none. */
  takeKey(): { ms: number; end: () => void } | null {
    const k = this.keyEnd;
    this.keyEnd = null;
    return k;
  }
  private dialogs = new Map<string, Dialog>();
  private seq = 0;
  /** Every request the controller was sent, for tests. */
  sent: Record<string, unknown>[] = [];
  /**
   * Tests: the controller does not answer. 'unreached': the request never reached it; 'unanswered':
   * it took the request and gave no answer (a key's result is then unknown).
   */
  silent: null | 'unreached' | 'unanswered' = null;

  constructor(private readonly h: StepsHost) {}

  head(): void {
    this.isHead = true;
  }

  private dummyOk(): boolean {
    return this.dummyAt !== null && !this.antennaChanged;
  }

  private benchWhy(): string {
    if (!this.bench) return 'no bench key in the key log';
    if (this.bench.result !== 'keyed') return 'the last bench key did not end cleanly with PTT off sent';
    if (this.h.now() - this.bench.at > HOUR_MS) return 'the last bench key is over an hour old: bench it again';
    return '';
  }

  private heldNow(): StubSteps['held'] {
    if (this.held && this.h.now() - this.held.at > 120_000) this.held = null; // the controller's hold_s
    return this.held;
  }

  /** The controller's steps reply (gale-key's, with held). */
  private stepsReply(): Record<string, unknown> {
    const now = this.h.now();
    const dOk = this.dummyOk();
    const bWhy = this.benchWhy();
    const pOk = this.pttAt !== null;
    const aOk = this.onAirAt !== null;
    const age = (t: number | null) => (t === null ? null : Math.max(0, Math.round((now - t) / 1000)));
    const held = this.heldNow();
    return {
      ok: true, ptt: 'rts',
      dummy_load: {
        ok: dOk, why: dOk ? '' : this.dummyAt === null ? 'the dummy load is not confirmed (the dummy-load step, on the kiosk)' : ANTENNA_CHANGED,
        written: this.dummyAt === null ? null : iso(this.dummyAt), age_s: age(this.dummyAt),
        left_s: null,
        attested: this.dummyAt === null ? null : this.dummyAttested,
      },
      bench: {
        ok: bWhy === '', why: bWhy, at: this.bench ? iso(this.bench.at) : null, age_s: this.bench ? age(this.bench.at) : null, ptt: this.bench ? 'rts' : null,
        service: this.bench?.service ?? null, channel: this.bench?.channel ?? null, result: this.bench?.result ?? null,
        keyed_s: this.bench ? (this.bench.result === 'keyed' ? 5.4 : 2.1) : null, unkey: this.bench ? 'sent' : null,
      },
      ptt_line: { ok: pOk, why: pOk ? '' : 'the PTT method in use (rts) has not been confirmed on the dummy-load bench (the bench step, then the PTT line step, made in the engineering kiosk: test-menu choice e12)', written: pOk ? iso(this.pttAt!) : null, ptt: pOk ? 'rts' : null, attested: pOk ? 'agent' : null },
      first_on_air: { ok: aOk, why: aOk ? '' : 'on-air keying is not enabled: the first on-air key is not recorded on this station (the first on-air step, on the kiosk)', written: aOk ? iso(this.onAirAt!) : null, attested: aOk ? 'agent' : null },
      // The first step not done, in table order; on air with the PTT line confirmed, the dummy-load
      // and bench steps are bench work only and skipped (docs/gale-tx.md, "The state reported up").
      next: aOk && pOk ? null : !dOk ? 'dummy_load' : bWhy !== '' ? 'bench' : !pOk ? 'ptt_line' : !aOk ? 'first_on_air' : null,
      held: held ? { step: held.step, claim: 'C-step1', service: held.service, channel: held.channel, state: held.state ?? 'prepared', left_s: Math.max(0, 120 - Math.round((now - held.at) / 1000)) } : null,
      ...(this.h.ale ? { ale_answer: this.h.ale() } : {}),
    };
  }

  /** The controller's steps on a radio head: the dummy load from its interlock, the other steps not applying, nothing held. */
  private headReply(): Record<string, unknown> {
    const now = this.h.now();
    const dOk = this.dummyOk();
    const no = (step: keyof typeof HEAD_WHY) => ({ ok: false, why: HEAD_WHY[step], applies: false });
    return {
      ok: true, ptt: null,
      dummy_load: {
        ok: dOk, applies: true,
        why: dOk ? '' : this.dummyAt === null ? HEAD_DUMMY_WHY : ANTENNA_CHANGED,
        written: this.dummyAt === null ? null : iso(this.dummyAt).replace(/\.\d+Z$/, 'Z'), age_s: this.dummyAt === null ? null : Math.max(0, Math.round((now - this.dummyAt) / 1000)),
        left_s: null,
        attested: this.dummyAt === null ? null : 'agent',
      },
      bench: { ...no('bench'), at: null, age_s: null, ptt: null, service: null, channel: null, result: null, keyed_s: null, unkey: null },
      ptt_line: { ...no('ptt_line'), written: null, ptt: null, attested: null }, first_on_air: { ...no('first_on_air'), written: null, attested: null },
      next: dOk ? null : 'dummy_load', held: null, ...(this.headDry ? { note: HEAD_DRY_NOTE } : {}),
      ale_answer: { ok: false, applies: false, why: HEAD_ALE_WHY, services: [], granted: [] },
    };
  }

  /** gale-key's gates for a prepare of `step`, or why not. */
  private gate(step: StepName): string {
    if (this.isHead) return step === 'dummy_load' ? '' : step === 'ale_answer' ? HEAD_ALE_WHY : HEAD_WHY[step];
    if (step === 'ale_answer') {
      const row = this.h.ale?.();
      if (!row) return 'this controller has no ALE ANSWER step';
      if (row.applies === false) return String(row.why ?? 'not applicable');
    }
    if (step === 'bench' && !this.dummyOk()) return 'the dummy load is not confirmed (the dummy-load step, on the kiosk)';
    if (step === 'ptt_line' && this.benchWhy()) return this.benchWhy();
    if (step === 'first_on_air') {
      if (this.pttAt === null) return 'the PTT method in use (rts) has not been confirmed on the dummy-load bench (the bench step, then the PTT line step, made in the engineering kiosk: test-menu choice e12)';
      if (this.onAirAt !== null) return 'the first on-air key is already recorded on this station';
    }
    return '';
  }

  private question(d: Dialog): string {
    switch (d.step) {
      case 'dummy_load': return "The radio's antenna output goes to a dummy load, now.";
      case 'ptt_line': return `On the bench key at ${iso(this.bench!.at)} (rts), the radio went to transmit and back.`;
      case 'bench': return `This keys the radio into the dummy load: a 1000 Hz tone for 5 s on ${d.channel} (${d.service}), PTT rts.`;
      case 'ale_answer': return ALE_ANSWER_QUESTION;
      default: return `This keys the radio ON AIR on ${d.channel} (${d.service}), PTT rts, the first time on this station.`;
    }
  }

  handle(cmd: string, s: (k: string) => string): CoreReply {
    if (this.h.training()) return { ok: false, error: TRAINING_WHY };
    switch (cmd) {
      case 'steps':
        if (this.silent) return { ok: false, error: `${CTL} isn't answering: no reply in 5 s` };
        this.sent.push({ cmd: 'steps' });
        return { ok: true, steps: this.isHead ? this.headReply() : this.stepsReply() };
      case 'step_prepare': return this.prepare(s);
      case 'step_confirm': return this.confirm(s);
      case 'step_cancel': return this.cancel(s('prepare_id'));
      default: return { ok: false, error: 'unknown cmd' };
    }
  }

  private prepare(s: (k: string) => string): CoreReply {
    const step = s('step') as StepName;
    if (!STEPS.includes(step)) return { ok: false, error: 'step is dummy_load, dummy_load_clear, bench, ptt_line, first_on_air or ale_answer' };
    const keying = KEYING.includes(step);
    const ale = step === 'ale_answer';
    const service = keying || ale ? s('service') : '';
    if (keying && !service) return { ok: false, error: `give the service the ${step} step keys in (service)` };
    if (ale && !service) return { ok: false, error: 'give the service the ALE answer is for (service)' };
    if (keying && this.h.emcon()) return { ok: false, error: 'EMCON is on: a step that keys is not prepared' };
    if (ale && this.h.emcon()) return { ok: false, error: 'EMCON is on: the ALE answer is not granted until it is off; nothing sent' };
    if (this.silent) return { ok: false, error: `${CTL} isn't answering: no reply in 45 s; not prepared` };
    this.sent.push({ cmd: 'step_prepare', step, ...(service ? { service } : {}), ...(s('channel') ? { channel: s('channel') } : {}) });
    if (this.isHead && step !== 'dummy_load') return refusal(step === 'ale_answer' ? HEAD_ALE_WHY : HEAD_WHY[step]);
    let channel = '';
    if (keying) {
      if (this.heldNow()) return refusal('a step is under way');
      const sc = this.h.sendChannel(service);
      if (sc === null) return refusal(`no table for service \`${service}\``);
      channel = s('channel') || sc;
      if (!channel) return refusal(`no channel for service ${service}`);
    }
    const why = this.gate(step);
    if (why) return refusal(why, { exit: 3 });
    // A new prepare of the same step drops the dialog held before it.
    for (const d of this.dialogs.values()) if (d.step === step && d.state === 'prepared') d.state = 'spent';
    const id = `SP-${(++this.seq).toString(16).padStart(16, '0')}`;
    const d: Dialog = { step, conn: this.h.conn(), at: this.h.now(), phrase: PHRASE[step], service, channel, state: 'prepared' };
    this.dialogs.set(id, d);
    if (keying) this.held = { step, service, channel, at: this.h.now() };
    const question = this.question(d);
    const confirm: Record<string, unknown> = { kind: 'step', step, question, phrase: d.phrase };
    if (keying) Object.assign(confirm, { service, channel, ptt: 'rts', tone_hz: 1000, tone_s: 5 });
    if (ale) Object.assign(confirm, { service });
    return { ok: true, prepare_id: id, expires_s: 120, question, phrase: d.phrase, confirm };
  }

  private confirm(s: (k: string) => string): CoreReply {
    const id = s('prepare_id');
    const d = this.dialogs.get(id);
    if (!d || d.state !== 'prepared' || this.h.now() - d.at > 120_000) return { ok: false, error: 'no such step dialog held (cancelled, used or expired): prepare the step again' };
    if (d.conn !== this.h.conn()) return { ok: false, error: 'that step dialog was prepared on another connection: prepare it again here' };
    if (s('confirm') !== 'Y') return { ok: false, error: 'confirm: Y, after the operator said yes (still held)' };
    if (this.h.now() - d.at < 500) return { ok: false, error: 'too soon after the prepare (under 0.5 s); still held' };
    if (KEYING.includes(d.step) && this.h.emcon()) return { ok: false, error: 'EMCON is on: nothing is keyed (still held)' };
    if (d.step === 'ale_answer' && this.h.emcon()) return { ok: false, error: 'EMCON is on: the ALE answer is not granted until it is off; nothing sent, still held' };
    d.state = 'spent';
    const answer = s('answer');
    if (answer !== d.phrase) {
      // The core's own check: the token is spent, and the core sends step_cancel (the claim is released).
      this.sent.push({ cmd: 'step_cancel' });
      if (KEYING.includes(d.step)) this.held = null;
      return { ok: false, error: `the typed answer is not the step's: nothing is keyed or written; prepare the step again` };
    }
    if (this.silent === 'unreached') {
      d.state = 'prepared';
      return { ok: false, error: `${CTL} isn't answering: no reply in 45 s; not sent` };
    }
    this.sent.push({ cmd: 'step', step: d.step, phrase: answer });
    if (this.silent === 'unanswered') {
      return { ok: false, error: `${CTL} isn't answering (no reply in ${KEYING.includes(d.step) ? 160 : 45} s)${KEYING.includes(d.step) ? ': the result is unknown: read steps before stepping again' : ''}` };
    }
    const now = this.h.now();
    if (d.step === 'dummy_load') {
      this.dummyAt = now;
      this.antennaChanged = false; // the confirmation is bound to the antenna setup now
      this.dummyAttested = 'agent';
      return { ok: true, step: d.step, marker: { name: 'DUMMY_LOAD_CONFIRMED', written: iso(now).replace(/\.\d+Z$/, 'Z') } };
    }
    if (d.step === 'ptt_line') {
      this.pttAt = now;
      return { ok: true, step: d.step, marker: { name: 'PTT_CONFIRMED', written: iso(now) } };
    }
    if (d.step === 'ale_answer') {
      this.h.grantAle?.(d.service);
      return { ok: true, step: d.step };
    }
    const clean = this.keyResult === 'keyed';
    // The key runs for keyMs: the step stays held, ordered, and what it leaves is written when it ends.
    const end = (): void => {
      this.held = null; // the key ends: the controller releases the claim
      if (d.step === 'bench') this.bench = { at: this.h.now(), result: clean ? 'keyed' : 'cut', service: d.service, channel: d.channel };
      else if (clean) this.onAirAt = this.h.now();
    };
    if (this.keyMs > 0 && this.held) {
      this.held = { ...this.held, state: 'ordered', at: now };
      this.keyEnd = { ms: this.keyMs, end };
    } else end();
    if (d.step === 'bench') {
      return clean ? { ok: true, step: d.step, exit: 0, reason: '', keyed: true, keyed_s: 5.4, unkey: 'sent' }
        : refusal('keyed, then cut short: EMCON is on', { exit: 4, keyed: true, keyed_s: 2.1, unkey: 'sent' });
    }
    if (!clean) return refusal('keyed, then cut short: EMCON is on', { exit: 4, keyed: true, keyed_s: 2.1, unkey: 'sent', marker: null, marker_why: 'the key did not end cleanly with PTT off sent: nothing is recorded' });
    return { ok: true, step: d.step, exit: 0, reason: '', keyed: true, keyed_s: 5.4, unkey: 'sent', marker: { name: 'ON_AIR_ENABLED', written: iso(now) }, marker_why: '' };
  }

  private cancel(id: string): CoreReply {
    const d = this.dialogs.get(id);
    if (d && d.conn !== this.h.conn()) return { ok: false, error: 'that step dialog was prepared on another connection' };
    if (d) d.state = 'spent';
    // The controller's own refusal: a step's key under way is released when the key ends.
    if (this.held?.state === 'ordered') return refusal("the step's key is under way: it is released when the key ends", { prepare_id: id, dropped: d !== undefined });
    if (this.silent) return { ok: false, error: `${CTL} isn't answering: no reply in 5 s`, prepare_id: id, dropped: d !== undefined };
    this.sent.push({ cmd: 'step_cancel' });
    const released = this.held !== null;
    this.held = null;
    return { ok: true, prepare_id: id, dropped: d !== undefined, released };
  }
}
