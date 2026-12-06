// The stub tuner (W3, dev and tests only): an LDG AT-200PC daemon as docs/ldg-tuner.md section 5
// gives it, protocol ldg-tuner/1, answering the seven tuner_* calls the core forwards. It opens
// nothing and keys nothing. Its replies have section 5.2's shape (protocol, id, ok, cmd, result
// or error {code, reason}, and the tuner block of section 5.4). No reply carries a frequency.
// In the tests that need the real thing, the stub core forwards to tools/ldg_tuner.py serve
// --simulate instead (StubCore.tunerForward).
//
// contract_rev 3 (section 5.2's table; the training stub, a coordinator reading of the W-next
// brief): rule 7's channel block (ant_rx, ant_tx, recalled_on, post_tx_pending and its since),
// relays.port_by, and the meter's fwd_w as the simulator's --sim fwd_w gives it (rule 2 refuses a
// relay at 0.1 W or more, rule 3 a tune above 25 W). tuner_channel, tuner_pre_tx and
// tuner_post_tx are the core's calls (section 5.7): this class answers them, but the stub core
// never routes them from a client, so only a test drives them, through request() here.

import type { CoreReply, CoreRequest } from './types';

export const TUNER_PROTOCOL = 'ldg-tuner/1';
export const TUNER_CMDS = ['tuner_status', 'tuner_recall', 'tuner_bypass', 'tuner_antenna', 'tuner_set', 'tuner_tune', 'tuner_store'] as const;
/** The core's own calls (section 5.7): answered here for the tests, never routed from a client. */
export const TUNER_CORE_CMDS = ['tuner_channel', 'tuner_pre_tx', 'tuner_post_tx'] as const;
/** Rule 3: a tune runs at 25 W or less. */
export const MAX_TUNE_W = 25;
/** As the daemon gives it (section 5.5, refused-tx-locked). */
export const TX_LOCKED_WHY = 'TX is locked: transmit is pinned to gale-tx/WAV, and a tune is a transmit';

type Arg = 'int' | 'str';
/** Section 5.3: each command's arguments, exactly. */
const ARGS: Record<string, Record<string, Arg>> = {
  tuner_status: {}, tuner_bypass: {}, tuner_store: {},
  tuner_recall: { freq_hz: 'int' }, tuner_antenna: { port: 'int' },
  tuner_set: { L: 'int', C: 'int', hilo: 'str' }, tuner_tune: { kind: 'str', confirm: 'str' },
  tuner_pre_tx: {}, tuner_post_tx: {},
};
/** Optional arguments (section 5.3): tuner_channel's ant_rx and ant_tx. */
const OPTIONAL: Record<string, Record<string, Arg>> = {
  tuner_channel: { ant_rx: 'int', ant_tx: 'int' },
};
ARGS.tuner_channel = { freq_hz: 'int' };

export interface Relays {
  L: number | null;
  C: number | null;
  hilo: 'hi' | 'lo' | null;
  antenna: 1 | 2 | null;
  bypass: boolean | null;
  source: 'set' | 'unknown';
  /** contract_rev 3: who sent antenna (section 5.7's table). */
  port_by: 'channel' | 'pre_tx' | 'post_tx' | 'operator' | 'recall' | 'unknown';
}

/** Rule 7's channel, as the block shows it: never a frequency. */
export interface StubChannel {
  ant_rx: 1 | 2;
  ant_tx: 1 | 2;
  recalled_on: 1 | 2 | null;
  post_tx_pending: boolean;
  post_tx_pending_since: string | null;
}

const at = (t: number) => new Date(t * 1000).toISOString();

export class StubTuner {
  present = true;
  /** The keyed probe's verdict (section 4); true refuses every relay command. */
  keyed = false;
  /** The configuration's tx-unlocked (rule 3): no by default, and nothing here opens it. */
  txUnlocked = false;
  /** What a tune ends in (the simulator's tune_result): ok, no-rf, rf-lost, above-threshold, timeout. */
  tuneResult: 'ok' | 'no-rf' | 'rf-lost' | 'above-threshold' | 'timeout' = 'ok';
  relays: Relays = { L: null, C: null, hilo: null, antenna: null, bypass: null, source: 'unknown', port_by: 'unknown' };
  /** The block's contract_rev: 3 now; 2 drops port_by and post_tx_pending; null drops all of rule 7 (rev 1). */
  contractRev: number | null = 3;
  /** The forward power the tuner reads, W (the simulator's fwd_w). */
  fwdW = 0;
  /** Rule 7's channel: null until the first tuner_channel. */
  channel: StubChannel | null = null;
  lastTune: Record<string, unknown> | null = null;
  lastError: Record<string, unknown> | null = null;
  /** Every request answered, as it came. */
  seen: CoreRequest[] = [];
  /** A fixed practice clock. */
  now = 1795583472;

  block(): Record<string, unknown> {
    const rev = this.contractRev;
    const { port_by: portBy, ...relays } = this.relays;
    const ch = this.channel;
    const rule7 = rev !== null && rev >= 2
      ? {
          contract_rev: rev,
          channel: ch === null ? null : rev >= 3 ? { ...ch } : { ant_rx: ch.ant_rx, ant_tx: ch.ant_tx, recalled_on: ch.recalled_on },
        }
      : {};
    return {
      protocol: TUNER_PROTOCOL, ...rule7, present: this.present, port: this.present ? 'ok' : 'absent',
      port_error: this.present ? null : 'tuner port open failed: practice (stub)', version: this.present ? [1, 2] : null,
      auto_tune: 'off-sent', live: 'off-sent', keyed: this.keyed, keyed_why: this.keyed ? 'simulated: keyed' : 'simulated: not keyed',
      tx_locked: !this.txUnlocked, tx_why: this.txUnlocked ? 'TX is unlocked (configuration tx-unlocked = yes)' : TX_LOCKED_WHY,
      relays: rev !== null && rev >= 3 ? { ...relays, port_by: portBy } : relays,
      meter: { fwd_w: this.fwdW, ref_w: 0, swr_raw: [0, 0], swr_from_fwd_ref: this.fwdW > 0 ? 1 : null, at: at(this.now) },
      last_tune: this.lastTune ? { ...this.lastTune } : null, last_error: this.lastError ? { ...this.lastError } : null,
      busy: null, live_frames_discarded: 0, stray_frames: 0, unverified: ['opcode numbers read as decimal (stub)'],
    };
  }

  private reply(cmd: string | null, body: { result: Record<string, unknown> } | { code: string; reason: string }, id: unknown): CoreReply {
    const base = { protocol: TUNER_PROTOCOL, id: id ?? null, cmd };
    if ('result' in body) return { ...base, ok: true, result: body.result, tuner: this.block() };
    this.lastError = { code: body.code, reason: body.reason, at: at(this.now) };
    // Section 5.2: a tuner error is {code, reason}, not the core's own string (tuner/acts.ts reads it).
    return { ...base, ok: false, error: { code: body.code, reason: body.reason }, tuner: this.block() } as unknown as CoreReply;
  }

  /** One request line, one reply (section 5.2). */
  request(req: CoreRequest): CoreReply {
    this.seen.push(JSON.parse(JSON.stringify(req)) as CoreRequest);
    const cmd = typeof req.cmd === 'string' ? req.cmd : null;
    const extra = Object.keys(req).filter((k) => !['id', 'cmd', 'args'].includes(k));
    if (extra.length) return this.reply(cmd, { code: 'bad-request', reason: `unknown request key ${extra[0]}` }, req.id);
    const known = (TUNER_CMDS as readonly string[]).includes(String(cmd)) || ((TUNER_CORE_CMDS as readonly string[]).includes(String(cmd)) && this.contractRev !== null && this.contractRev >= 2);
    if (!cmd || !known) return this.reply(cmd, { code: 'unknown-cmd', reason: `no command ${String(cmd)}` }, req.id);
    const r = this.answer(cmd, req);
    // Section 5.7: a tuner_post_tx that does not answer ok leaves the return to ant_rx owed, since
    // its first try, until a tuner_post_tx or a tuner_channel answers ok.
    if (this.channel && cmd === 'tuner_post_tx' && !r.ok && !this.channel.post_tx_pending) {
      this.channel = { ...this.channel, post_tx_pending: true, post_tx_pending_since: at(this.now) };
      r.tuner = this.block();
    }
    if (this.channel && (cmd === 'tuner_post_tx' || cmd === 'tuner_channel') && r.ok) {
      this.channel = { ...this.channel, post_tx_pending: false, post_tx_pending_since: null };
      r.tuner = this.block();
    }
    return r;
  }

  private answer(cmd: string, req: CoreRequest): CoreReply {
    const want = { ...ARGS[cmd], ...(OPTIONAL[cmd] ?? {}) };
    const need = Object.keys(ARGS[cmd]);
    const args = (req.args ?? {}) as Record<string, unknown>;
    if (typeof args !== 'object' || Array.isArray(args)) return this.reply(cmd, { code: 'refused-args', reason: 'args must be an object' }, req.id);
    const keys = Object.keys(args);
    if (need.some((k) => !keys.includes(k)) || keys.some((k) => !(k in want))) {
      return this.reply(cmd, { code: 'refused-args', reason: `${cmd} takes ${Object.keys(want).join(', ') || 'no arguments'}` }, req.id);
    }
    for (const [k, t] of Object.entries(want)) {
      if (!(k in args)) continue;
      const v = args[k];
      if (t === 'int' ? !(typeof v === 'number' && Number.isInteger(v)) : typeof v !== 'string') {
        return this.reply(cmd, { code: 'refused-args', reason: `${k} must be ${t === 'int' ? 'an integer' : 'a string'}` }, req.id);
      }
    }
    const absent = () => this.reply(cmd, { code: 'tuner-absent', reason: 'the tuner is absent (tuner port open failed: practice (stub))' }, req.id);
    /** Rule 2, before a relay command: refused while keyed or while the tuner reads forward power. */
    const rule2 = (op: string): CoreReply | null => {
      if (this.keyed) return this.reply(cmd, { code: 'refused-keyed', reason: `simulated: keyed; ${op} refused` }, req.id);
      if (this.fwdW >= 0.1) return this.reply(cmd, { code: 'refused-keyed', reason: `the tuner reads forward power (${this.fwdW.toFixed(2)} W): RF is on; ${op} refused` }, req.id);
      return null;
    };
    const relay = (op: string, done: () => Record<string, unknown>) => {
      if (!this.present) return absent();
      // An operator relay command moves the relays outside the channel's sequence (rule 7).
      if (this.channel) this.channel = { ...this.channel, recalled_on: null };
      return rule2(op) ?? this.reply(cmd, { result: done() }, req.id);
    };
    /** Rule 7: the channel's ant_rx or ant_tx, then the (stub's empty) recall on it. */
    const channelPort = (role: 'ant_rx' | 'ant_tx', by: 'channel' | 'pre_tx' | 'post_tx') => {
      const ch = this.channel!;
      const port = ch[role];
      if (this.relays.antenna === port && ch.recalled_on === port) return this.reply(cmd, { result: { antenna: port, role, switched: false, recall: null } }, req.id);
      this.channel = { ...ch, recalled_on: null };
      if (!this.present) return absent();
      const switched = this.relays.antenna !== port;
      if (switched) {
        const no = rule2(`ant${port}`);
        if (no) return no;
        this.relays = { ...this.relays, antenna: port, source: 'set', port_by: by };
      } else if (by === 'pre_tx') this.relays = { ...this.relays, port_by: 'pre_tx' };
      this.channel = { ...this.channel!, recalled_on: port };
      return this.reply(cmd, { result: { antenna: port, role, switched, recall: { source: 'none', applied: false } } }, req.id);
    };
    /** Rule 7: a tune and a store go on the channel's ant_tx. */
    const onAntTx = (what: string): CoreReply | null => {
      const ch = this.channel;
      if (!ch || this.relays.antenna === ch.ant_tx) return null;
      return this.reply(cmd, { code: 'refused-antenna', reason: `${what} goes on the channel's ant_tx (${ch.ant_tx}), and the tuner is on antenna ${this.relays.antenna ?? 'unknown'}: send tuner_pre_tx with RF off first` }, req.id);
    };
    switch (cmd) {
      case 'tuner_status':
        return this.reply(cmd, { result: {} }, req.id);
      case 'tuner_recall': {
        const hz = args.freq_hz as number;
        if (hz < 1800000 || hz > 54000000) return this.reply(cmd, { code: 'refused-args', reason: 'freq_hz must be 1800000 to 54000000' }, req.id);
        return relay('recall', () => ({ source: 'none', applied: false }));
      }
      case 'tuner_bypass':
        return relay('bypass', () => {
          this.relays = { ...this.relays, L: 0, C: 0, bypass: true, source: 'set' };
          return { bypass: true };
        });
      case 'tuner_antenna': {
        const port = args.port as number;
        if (port !== 1 && port !== 2) return this.reply(cmd, { code: 'refused-args', reason: 'port must be 1 or 2' }, req.id);
        return relay(`ant${port}`, () => {
          this.relays = { ...this.relays, antenna: port, source: 'set', port_by: 'operator' };
          return { antenna: port };
        });
      }
      case 'tuner_set': {
        const L = args.L as number;
        const C = args.C as number;
        const hilo = args.hilo as string;
        if (L < 0 || L > 127 || C < 0 || C > 127 || (hilo !== 'hi' && hilo !== 'lo')) return this.reply(cmd, { code: 'refused-args', reason: 'L and C 0 to 127, hilo hi or lo' }, req.id);
        return relay('set_l', () => {
          this.relays = { ...this.relays, L, C, hilo, bypass: false, source: 'set' };
          return { L, C, hilo };
        });
      }
      case 'tuner_tune': {
        const kind = args.kind as string;
        if (kind !== 'memory' && kind !== 'full') return this.reply(cmd, { code: 'refused-args', reason: 'kind must be memory or full' }, req.id);
        if (args.confirm !== 'Y') return this.reply(cmd, { code: 'refused-confirm', reason: 'tuner_tune needs confirm "Y" (the operator\'s keyboard y)' }, req.id);
        if (!this.txUnlocked) return this.reply(cmd, { code: 'refused-tx-locked', reason: TX_LOCKED_WHY }, req.id);
        if (!this.present) return absent();
        const notTx = onAntTx('tune');
        if (notTx) return notTx;
        if (this.fwdW > MAX_TUNE_W) return this.reply(cmd, { code: 'refused-power', reason: `the tuner reads ${this.fwdW.toFixed(2)} W forward: a tune runs at ${MAX_TUNE_W} W or less (FT-897D roll-back unconfirmed); tune refused` }, req.id);
        if (this.tuneResult === 'ok') {
          this.lastTune = { kind, ok: true, reason: null, at: at(this.now) };
          return this.reply(cmd, { result: { kind, ok: true, reason: null, at: at(this.now) } }, req.id);
        }
        this.lastTune = { kind, ok: false, reason: this.tuneResult, at: at(this.now), bypass: 'sent' };
        this.relays = { ...this.relays, L: 0, C: 0, bypass: true, source: 'set' };
        if (this.channel) this.channel = { ...this.channel, recalled_on: null };
        return this.reply(cmd, { code: 'tune-failed', reason: `tune failed: ${this.tuneResult}; bypass sent` }, req.id);
      }
      case 'tuner_store':
        if (!this.present) return absent();
        return onAntTx('store') ?? this.reply(cmd, { result: { stored: true } }, req.id);
      case 'tuner_channel': {
        const hz = args.freq_hz as number;
        if (hz < 1800000 || hz > 54000000) return this.reply(cmd, { code: 'refused-args', reason: 'freq_hz must be 1800000 to 54000000' }, req.id);
        const rx = args.ant_rx ?? 1;
        const tx = args.ant_tx ?? 1;
        if ((rx !== 1 && rx !== 2) || (tx !== 1 && tx !== 2)) return this.reply(cmd, { code: 'refused-args', reason: 'ant_rx and ant_tx are 1 or 2' }, req.id);
        // Kept before any switch; the frequency is not kept here at all (the stub recalls nothing).
        const old = this.channel;
        this.channel = { ant_rx: rx, ant_tx: tx, recalled_on: null, post_tx_pending: old?.post_tx_pending ?? false, post_tx_pending_since: old?.post_tx_pending_since ?? null };
        return channelPort('ant_rx', 'channel');
      }
      case 'tuner_pre_tx':
      case 'tuner_post_tx':
        if (!this.channel) return this.reply(cmd, { code: 'refused-no-channel', reason: `${cmd} needs a channel: send tuner_channel first` }, req.id);
        return cmd === 'tuner_pre_tx' ? channelPort('ant_tx', 'pre_tx') : channelPort('ant_rx', 'post_tx');
    }
    return this.reply(cmd, { code: 'internal', reason: 'unreachable' }, req.id);
  }
}
