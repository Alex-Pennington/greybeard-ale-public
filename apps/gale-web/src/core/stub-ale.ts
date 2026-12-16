// The stub core's ALE calls (the core's docs/api.md, "ALE calls"): ale_call_prepare,
// ale_call_confirm, ale_call_cancel, ale_calls and ale_call_release, with the core's rules (an
// address check, EMCON, the y's connection, its 0.5 s and 120 s, training) and a practice
// controller behind them: a call links after linkMs, or fails with `answer`'s why. Practice values
// only: nothing here keys anything.

import { aleKind } from './ale-address';
import type { CoreReply } from './types';

export const ALE_TRAINING = 'training: no ALE call is placed in practice';
/** A practice reply start for a call that linked, and Twr (10 Tw, MIL-STD-188-141B Appendix A). */
export const STUB_REPLY_MS = 1043.5;
export const STUB_TWR_MS = 1306.7;
export const STUB_EARLY_MS = 4.0;
/** The answer's phases an answers row carries (the core's AleAnswer), each null when the controller gave none. */
const ANSWER_KEYS = ['answer_tx_ms', 'answer_order_ms', 'answer_gate_ms', 'answer_send_ms', 'answer_ptt_ms', 'answer_play_ms', 'answer_sum_ms', 'answer_rx_ms'] as const;

export interface AleHost {
  service: string;
  now(): number;
  conn(): number;
  emcon(): boolean;
  training(): boolean;
  /** The service's send channel, or '' when it has none; null: no table for the service. */
  sendChannel(service: string): string | null;
  /** The label of the service's channel the operator picked (by label or designator), or null when it is not one. */
  channelOf?(service: string, channel: string): string | null;
}

interface Dialog { fields: { call?: string; amd?: string }; followOn: string; to: string; service: string; channel: string; conn: number; at: number; state: 'prepared' | 'spent' }
interface Call { claim: string; to: string; service: string; channel: string; placed: number; state: 'calling' | 'linked' | 'failed' | 'ended'; why: string; since: number; at: number }

export class StubAle {
  /** The radio ALE link control runs on, or '' (with `none`, why there is none). */
  radio = 'ft897d';
  followOn: { service: string; channel: string; role: 'data' | 'voice' }[] = [];
  none = '';
  /** How the next call ends after linkMs (tests): linked, or failed with this why. */
  answer: 'linked' | string = 'linked';
  linkMs = 1500;
  /**
   * Calls to this station, answered, ended or refused (tests put them here), newest first; channel the label it was
   * answered on ('' when not given); answer_* the answer's phases, null when not given.
   */
  answers: ({ from: string; service: string; channel?: string; result: string; why: string; at: string } & Partial<Record<(typeof ANSWER_KEYS)[number], number | null>>)[] = [];
  /** Links to this station that it answered, up now (tests put them here): ale_calls' linked rows with role called. */
  answered: { to: string; service: string; channel: string; since: string }[] = [];
  /** Every request the controller was sent, for tests. */
  sent: Record<string, unknown>[] = [];
  private dialogs = new Map<string, Dialog>();
  private calls: Call[] = [];
  private seq = 0;

  constructor(private readonly h: AleHost) {}

  handle(cmd: string, s: (k: string) => string, req: Record<string, unknown> = {}): CoreReply {
    if (this.h.training()) return { ok: false, error: ALE_TRAINING };
    switch (cmd) {
      case 'ale_call_prepare': return this.prepare(s('service'), 'to' in req ? req.to : s('to'), s('channel'), s('follow_on'), req);
      case 'ale_call_confirm': return this.confirm(s('prepare_id'), s('confirm'));
      case 'ale_call_cancel': return this.cancel(s('prepare_id'));
      case 'ale_call_release': return this.release(s('claim'));
      case 'ale_calls': return this.read();
      default: return { ok: false, error: 'unknown cmd' };
    }
  }

  private prepare(service: string, to: unknown, pick: string, followOn: string, req: Record<string, unknown>): CoreReply {
    if (!service) return { ok: false, error: 'give the service the ALE call is in (service)' };
    const kind = aleKind(to);
    if (!kind || typeof to !== 'string') return { ok: false, error: 'Invalid ALE address or list. Use one kind, unique addresses, at most 12 words and 5 different first words.' };
    const poll = req.lqa_poll === true || req.lqa_poll === 'Y';
    const select = req.lqa_select === true || req.lqa_select === 'Y';
    if (kind !== 'individual' && (followOn || 'follow_on' in req || poll || select))
      return { ok: false, error: 'follow_on, lqa_poll and lqa_select require an individual ALE call' };
    const amd = req.amd;
    if ('amd' in req && (typeof amd !== 'string' || !/^[ -_]{1,90}$/.test(amd) || poll || followOn))
      return { ok: false, error: 'AMD requires 1 to 90 Expanded-64 characters without polling or follow-on' };
    const fields = { ...(typeof amd === 'string' ? { amd } : {}), ...(kind === 'individual' ? {} : { call: kind }) };
    if (this.h.emcon()) return { ok: false, error: 'EMCON is on: no ALE call is placed until it is off; nothing sent' };
    const send = this.h.sendChannel(service);
    if (send === null) return { ok: false, error: `refused: no table for service \`${service}\`` };
    // The operator's pick (BOOK picks the channel; MIL-STD-188-141B A.5.5.2.3): a channel of the service, else refused.
    const picked = pick ? this.h.channelOf?.(service, pick) ?? null : null;
    if (pick && !picked) return { ok: false, error: `channel \`${pick}\` is not a channel of ${service} in the channel plan; not prepared` };
    const channel = picked ?? send;
    if (!this.radio) return { ok: false, error: `no ALE link control on this station: ${this.none || 'no reason given'}; not prepared` };
    if (!channel) return { ok: false, error: `the station controller names no send channel for ${service}: no ALE call in it; not prepared` };
    for (const d of this.dialogs.values()) if (d.conn === this.h.conn()) d.state = 'spent';
    const id = `AC-${(++this.seq).toString(16).padStart(16, '0')}`;
    this.dialogs.set(id, { fields, to, service, channel, followOn, conn: this.h.conn(), at: this.h.now(), state: 'prepared' });
    return { ok: true, prepare_id: id, expires_s: 120, confirm: { kind: 'ale_call', to, service, channel, control: 'local', ...fields, ...(fields.amd ? { text: 'AMD: ' + fields.amd } : {}), ...(followOn ? { follow_on: followOn } : {}) } };
  }

  private confirm(id: string, y: string): CoreReply {
    if (y !== 'Y' && y !== 'y') return { ok: false, error: "confirm=Y is the operator's y; nothing sent, the dialog is still held" };
    if (this.h.emcon()) return { ok: false, error: 'EMCON is on: no ALE call is placed until it is off; nothing sent, still held' };
    const d = this.dialogs.get(id);
    if (!d || d.state !== 'prepared' || this.h.now() - d.at > 120_000) return { ok: false, error: 'no such y dialog held (cancelled, used or expired): open it again' };
    if (d.conn !== this.h.conn()) return { ok: false, error: 'that y dialog was opened on another connection: confirm it there, or open it again here' };
    if (this.h.now() - d.at < 500) return { ok: false, error: 'too soon after the prompt (under 0.5 s): gale-key would refuse it; still held' };
    d.state = 'spent';
    const claim = `C-${(this.seq * 4099).toString(16)}`;
    this.sent.push({ cmd: 'claim', owner: 'core', service: d.service, kind: 'operator', to: d.to, channel: d.channel, ...(d.fields.call ? { confirmed: true } : {}), ...d.fields, ...(d.followOn ? { follow_on: d.followOn } : {}) });
    this.calls.unshift({ claim, to: d.to, service: d.service, channel: d.channel, placed: this.h.now(), state: 'calling', why: '', since: 0, at: 0 });
    this.calls.splice(8);
    return { ok: true, kind: 'ale_call', claim, to: d.to, service: d.service, channel: d.channel, granted: true, ...(d.fields.call ? { call: d.fields.call } : {}) };
  }

  private cancel(id: string): CoreReply {
    const d = this.dialogs.get(id);
    if (d && d.conn !== this.h.conn()) return { ok: false, error: 'that ALE call was prepared on another connection: cancel it there; nothing sent' };
    const dropped = d !== undefined && d.state === 'prepared';
    if (d) d.state = 'spent';
    return { ok: true, prepare_id: id, dropped };
  }

  /** Each call's state as the controller's status gives it now. */
  private tick(): void {
    const now = this.h.now();
    for (const c of this.calls) {
      if (c.state !== 'calling' || now - c.placed < this.linkMs) continue;
      if (aleKind(c.to) === 'allcall') Object.assign(c, { state: 'ended', why: 'AllCall sent', at: now });
      else if (this.answer === 'linked') Object.assign(c, { state: 'linked', since: now });
      else Object.assign(c, { state: 'failed', why: this.answer, at: now });
    }
  }

  private read(): CoreReply {
    this.tick();
    const iso = (t: number) => new Date(t).toISOString().replace(/\.\d+Z$/, 'Z');
    return {
      ok: true,
      // Practice keeps no LQA store and polls nothing.
      ale: { radio: this.radio, running: this.radio !== '', service: this.radio ? this.h.service : '', why: this.radio ? '' : this.none, follow_on: this.followOn, lqa: [] },
      // A call that linked carries a practice reply start beside Twr, as the core gives the controller's.
      calls: this.calls.map((c) => ({
        claim: c.claim, to: c.to, service: c.service, channel: c.channel, placed: iso(c.placed), state: c.state, why: c.why, since: c.state === 'linked' ? iso(c.since) : '',
        at: c.at ? iso(c.at) : '',
        ...(c.since ? { reply_ms: STUB_REPLY_MS, twr_ms: STUB_TWR_MS, reply_early_ms: STUB_EARLY_MS, reply_unmeasured: ['rx_path', 'tx_start'] }
          : { reply_ms: null, twr_ms: null, reply_early_ms: null, reply_unmeasured: [] }),
        // Practice measures nothing: no late term is measured.
        reply_tx_start_ms: null, reply_rx_path_ms: null, lqa: null,
      })),
      linked: [
        ...this.calls.filter((c) => c.state === 'linked').map((c) => ({ to: c.to, role: 'caller', service: c.service, channel: c.channel, since: iso(c.since) })),
        ...this.answered.map((l) => ({ ...l, role: 'called' })),
      ],
      answers: this.answers.map((x) => ({ ...Object.fromEntries(ANSWER_KEYS.map((k) => [k, null])), channel: '', lqa: null, ...x })),
    };
  }

  private release(claim: string): CoreReply {
    const c = this.calls.find((x) => x.claim === claim);
    if (!c) return { ok: false, error: `claim ${claim} is not an ALE call placed here: nothing sent` };
    this.sent.push({ cmd: 'release', claim });
    Object.assign(c, { state: 'ended', why: 'released', at: this.h.now() });
    return { ok: true, claim, to: c.to, released: true, why: '' };
  }
}
