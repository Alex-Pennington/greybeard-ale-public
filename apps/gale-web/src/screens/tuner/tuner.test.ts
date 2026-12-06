// TUNER (W3) acts on a real Confirmer, against the stub tuner (modelled on docs/ldg-tuner.md
// section 5) and against the real simulator, tools/ldg_tuner.py serve --simulate, which the stub
// core forwards each tuner call to as it came, as gale-term's tests do. No port is opened and
// nothing keys.
import { afterAll, beforeAll, describe, expect, it } from 'vitest';
import { makeApi } from '../../core/api';
import { StubCore, StubTransport } from '../../core/stub';
import { Confirmer, type ConfirmSpec } from '../../confirm/controller';
import { TunerSim, type SimOptions } from '../../../e2e/tuner-sim';
import { askStore, askTune, type Ask } from './acts';
import { doAntenna, doBypass, doRecall } from './direct';
import { checked, notServed, rev3, rule7, tunerNotAvailable, tunerTraining, type Block } from './common';
import { channelLines } from './Tuner';
import { t as sheetT } from '../../sheet';

type Mode = 'stub' | 'sim';

/** The simulators each describe needs, started once and stopped after. */
const sims = new Map<string, TunerSim>();
async function simFor(o: SimOptions): Promise<TunerSim> {
  const k = JSON.stringify(o);
  if (!sims.has(k)) sims.set(k, await new TunerSim(o).start());
  return sims.get(k)!;
}
afterAll(async () => {
  for (const s of sims.values()) await s.close();
});

async function rig(mode: Mode, o: SimOptions = {}) {
  const core = new StubCore();
  let sim: TunerSim | null = null;
  if (mode === 'sim') {
    sim = await simFor(o);
    sim.forwarded.length = 0;
    core.tunerForward = (req) => sim!.request(req) as never;
  } else {
    core.tuner.keyed = o.keyed ?? false;
    core.tuner.txUnlocked = o.txUnlocked ?? false;
    const fwd = (o.sims ?? []).find((x) => x.startsWith('fwd_w='));
    if (fwd) core.tuner.fwdW = Number(fwd.slice(6));
  }
  /** A call only the core makes (section 5.7), sent as its forwarder would: never by gale-web. */
  const coreCall = async (cmd: string, args?: Record<string, number>): Promise<Record<string, unknown>> => {
    const req = args ? { cmd, args } : { cmd };
    return sim ? sim.request(req) : (core.tuner.request(req) as unknown as Record<string, unknown>);
  };
  const t = new StubTransport(core, 0);
  const api = makeApi(t);
  const notes: string[] = [];
  let last: Promise<void> = Promise.resolve();
  const c = new Confirmer({ api, link: () => 'up', show: () => undefined, say: (x) => notes.push(x), where: () => 'here' });
  const ask: Ask = (s: ConfirmSpec) => {
    last = c.ask(s);
  };
  let block: Block | null = null;
  let served: boolean | null = null;
  const seen = (s: boolean, b: Block | null) => {
    served = s;
    if (b) block = b;
  };
  const say = (x: string) => notes.push(x);
  /** The tuner requests the core received (and forwarded, for the simulator). */
  const tuner = () => core.calls.filter((x) => String(x.cmd).startsWith('tuner_')).map((x) => ({ ...x }));
  const changed = () => tuner().filter((x) => x.cmd !== 'tuner_status');
  return { core, t, api, c, ask, asked: () => last, notes, seen, say, tuner, changed, sim, coreCall, get block() { return block; }, get served() { return served; } };
}

describe.each<Mode>(['stub', 'sim'])('TUNER against the %s tuner', (mode) => {
  beforeAll(async () => {
    if (mode === 'sim') for (const o of [{}, { keyed: true }, { txUnlocked: true }]) await simFor(o);
  }, 60_000);

  it('tuner_status answers in section 5\'s shape: ldg-tuner/1, the block, no frequency', async () => {
    const r = await rig(mode);
    const reply = await r.api.tuner_status();
    const c = checked(reply);
    expect(c.served).toBe(true);
    expect(c.ok).toBe(true);
    expect(reply.protocol).toBe('ldg-tuner/1');
    expect(c.block).toMatchObject({ protocol: 'ldg-tuner/1', present: true, tx_locked: true, keyed: false });
    expect(JSON.stringify(reply)).not.toMatch(/freq|hz/i);
    expect(r.tuner()).toEqual([{ cmd: 'tuner_status' }]);
  });

  it('b and 2 act at once: flat to the core, section 5.2\'s {cmd, args} shape to the daemon, with an integer port', async () => {
    const r = await rig(mode);
    await doBypass(r.api, { training: r.core.training }, r.say, r.seen);
    expect(r.notes.at(-1)).toBe('bypass: done');
    await doAntenna(r.api, { training: r.core.training }, 2, r.say, r.seen);
    expect(r.notes.at(-1)).toBe('antenna 2: done');
    expect(r.changed()).toEqual([{ cmd: 'tuner_bypass' }, { cmd: 'tuner_antenna', port: 2 }]);
    if (r.sim) expect(r.sim.cmds('tuner_bypass', 'tuner_antenna')).toEqual([{ cmd: 'tuner_bypass' }, { cmd: 'tuner_antenna', args: { port: 2 } }]);
    expect((r.block!.relays as Record<string, unknown>).antenna).toBe(2);
    expect((r.block!.relays as Record<string, unknown>).bypass).toBe(true);
  });

  it('keyed: the tuner refuses a relay change, and the refusal is shown as it gives it', async () => {
    const r = await rig(mode, { keyed: true });
    await doAntenna(r.api, { training: r.core.training }, 1, r.say, r.seen);
    expect(r.notes.at(-1)).toMatch(/^antenna 1 refused: refused-keyed: .*keyed; ant1 refused$/);
    await doBypass(r.api, { training: r.core.training }, r.say, r.seen);
    expect(r.notes.at(-1)).toMatch(/^bypass refused: refused-keyed: .*keyed; bypass refused$/);
  });

  it('W4 re-check: a relay key pressed while the frame showed training never reaches the real tuner when training went off first', async () => {
    const r = await rig(mode);
    // The key is pressed against the practice store (training true); another client turns it off.
    await doBypass(r.api, { training: true }, r.say, r.seen);
    expect(r.notes.at(-1)).toBe(`bypass: ${sheetT('store.moved-off', { store: sheetT('store.practice') })}`);
    await doAntenna(r.api, { training: true }, 2, r.say, r.seen);
    expect(r.notes.at(-1)).toBe(`antenna 2: ${sheetT('store.moved-off', { store: sheetT('store.practice') })}`);
    await doRecall(r.api, { training: true }, 'PRAC-A', r.say, r.seen);
    expect(r.notes.at(-1)).toBe(`recall: ${sheetT('store.moved-off', { store: sheetT('store.practice') })}`);
    expect(r.changed()).toEqual([]);
    if (r.sim) expect(r.sim.cmds('tuner_bypass', 'tuner_antenna', 'tuner_recall')).toEqual([]);
  });

  it('training: every key that changes the tuner is refused, and nothing reaches the tuner', async () => {
    const r = await rig(mode);
    r.core.training = true;
    await doBypass(r.api, { training: r.core.training }, r.say, r.seen);
    expect(r.notes.at(-1)).toBe(`bypass: ${tunerTraining()}`);
    await doAntenna(r.api, { training: r.core.training }, 1, r.say, r.seen);
    expect(r.notes.at(-1)).toBe(`antenna 1: ${tunerTraining()}`);
    await doRecall(r.api, { training: r.core.training }, null, r.say, r.seen);
    expect(r.notes.at(-1)).toBe(`recall: ${tunerTraining()}`);
    askStore(r.ask, r.api, r.seen);
    await r.asked();
    expect(r.c.open).toBeNull();
    expect(r.notes.at(-1)).toBe(`store: ${tunerTraining()}`);
    askTune(r.ask, r.api, 'memory', r.seen);
    await r.asked();
    expect(r.c.open).toBeNull();
    expect(r.notes.at(-1)).toBe(`tune: ${tunerTraining()}`);
    expect(r.changed()).toEqual([]);
  });

  it('r: the channel is not known here, so nothing is recalled and it says why', async () => {
    const r = await rig(mode);
    r.core.rx.ft897Status = false;
    r.core.rx.radios[0] = { ...r.core.rx.radios[0], channel: null };
    await doRecall(r.api, { training: r.core.training }, null, r.say, r.seen);
    expect(r.notes.at(-1)).toMatch(/^recall: gale-web doesn't know the transmit radio's channel/);
    expect(r.changed()).toEqual([]);
  });

  it('r: with the transmit radio label from receivers_status, it names the radio and the label and still recalls nothing', async () => {
    const r = await rig(mode);
    await doRecall(r.api, { training: r.core.training }, null, r.say, r.seen);
    expect(r.notes.at(-1)).toBe("recall: ft897d is on PRAC-NET:2 (net), by its label: gale-web never holds the channel's value, so nothing recalled");
    expect(r.core.calls.some((x) => x.cmd === 'tuner_recall')).toBe(false);
    expect(r.changed()).toEqual([]);
  });

  it('r: a core without radios[] falls back to the receivers[] row that names its radio', async () => {
    const r = await rig(mode);
    // A core before radios[] and before `radio` on each receivers[] row: only the controller's own radio's row names it.
    r.core.rx.radiosServed = false;
    r.core.rx.receivers = [
      { receiver: 'rsp2', available: true, state: 'scanning', label: 'scan:1', why: 'x' },
      { receiver: 'ft897', radio: 'ft897d', available: true, state: 'net', label: 'PRAC-NET:2', why: 'y' },
    ] as never;
    await doRecall(r.api, { training: r.core.training }, null, r.say, r.seen);
    expect(r.notes.at(-1)).toMatch(/^recall: ft897d is on PRAC-NET:2 \(net\), by its label/);
  });

  it('s asks one question; the store goes only after the yes; No stores nothing', async () => {
    const r = await rig(mode);
    askStore(r.ask, r.api, r.seen);
    await r.asked();
    expect(r.c.open!.spec.gate).toBeUndefined();
    expect(r.c.open!.lines.join('\n')).toMatch(/Nothing goes on the air\./);
    r.c.no();
    expect(r.changed()).toEqual([]);
    askStore(r.ask, r.api, r.seen);
    await r.asked();
    await r.c.yes(r.c.open!);
    expect(r.notes.at(-1)).toBe('store: done');
    expect(r.changed()).toEqual([{ cmd: 'tuner_store' }]);
  });

  it('t while TX is locked (pinned to gale-tx/WAV): refused before the question; no tune is sent', async () => {
    const r = await rig(mode);
    askTune(r.ask, r.api, 'full', r.seen);
    await r.asked();
    expect(r.c.open).toBeNull();
    expect(r.notes.at(-1)).toBe('tune refused: refused-tx-locked: TX is locked: transmit is pinned to gale-tx/WAV, and a tune is a transmit');
    expect(r.changed()).toEqual([]);
  });

  it('t off the pinned route: refused before the question', async () => {
    const r = await rig(mode, { txUnlocked: true });
    r.core.modem = 'STANAG 5066 node';
    askTune(r.ask, r.api, 'full', r.seen);
    await r.asked();
    expect(r.c.open).toBeNull();
    expect(r.notes.at(-1)).toMatch(/^tune refused: the core's route is not gale-tx WAV files/);
    expect(r.changed()).toEqual([]);
  });

  it('t with the TX gate open (a configuration, not today): protected; confirm "Y" goes only after the yes', async () => {
    const r = await rig(mode, { txUnlocked: true });
    askTune(r.ask, r.api, 'memory', r.seen);
    await r.asked();
    expect(r.c.open!.spec.gate).toBe('traffic');
    expect(r.c.open!.lines[0]).toBe('A memory tune puts RF on the antenna: it is a transmit.');
    expect(r.changed()).toEqual([]);
    await r.c.yes(r.c.open!);
    expect(r.changed()).toEqual([{ cmd: 'tuner_tune', kind: 'memory', confirm: 'Y' }]);
    expect(r.notes.at(-1)).toBe('memory tune: ok');
    expect((r.block!.last_tune as Record<string, unknown>).ok).toBe(true);
  });

  it('t: training coming on after the question refuses it after the y; no tune is sent', async () => {
    const r = await rig(mode, { txUnlocked: true });
    askTune(r.ask, r.api, 'full', r.seen);
    await r.asked();
    r.core.training = true;
    await r.c.yes(r.c.open!);
    expect(r.notes.at(-1)).toBe(sheetT('confirm.training-flipped-on', { refused: 'tune refused', store: sheetT('store.own') }));
    expect(r.changed()).toEqual([]);
  });
});

/** The range's lower bound, as docs/ldg-tuner.md 5.8 uses it: a format example, not a channel. */
const LOWER_BOUND_HZ = 1_800_000;
const FWD40 = { txUnlocked: true, sims: ['fwd_w=40'] };

describe.each<Mode>(['stub', 'sim'])('TUNER per-channel antennas (contract_rev 3) against the %s tuner', (mode) => {
  beforeAll(async () => {
    if (mode === 'sim') for (const o of [{}, { keyed: true }, FWD40]) await simFor(o);
  }, 60_000);

  /** A fresh simulator per test where state matters: the channel outlives a request. */
  async function fresh(o: SimOptions = {}) {
    if (mode === 'sim') {
      const k = JSON.stringify(o);
      await sims.get(k)?.close();
      sims.delete(k);
    }
    return rig(mode, o);
  }

  it('the core names a channel: the block carries rev 3\'s fields and no frequency; the view draws them', async () => {
    const r = await fresh();
    const ch = await r.coreCall('tuner_channel', { freq_hz: LOWER_BOUND_HZ, ant_rx: 1, ant_tx: 2 });
    expect(ch.ok).toBe(true);
    expect(ch.result).toMatchObject({ antenna: 1, role: 'ant_rx', switched: true });
    const c = checked(await r.api.tuner_status());
    expect(c.block!.contract_rev).toBe(3);
    expect(c.block!.channel).toEqual({ ant_rx: 1, ant_tx: 2, recalled_on: 1, post_tx_pending: false, post_tx_pending_since: null });
    expect((c.block!.relays as Record<string, unknown>).port_by).toBe('channel');
    expect(JSON.stringify(c.block)).not.toMatch(/freq|hz|1800000/i);
    expect(channelLines(c.block).map(([t]) => t)).toEqual([
      "Antenna  1, set by the core's channel change (tuner_channel, ant_rx)",
      'Channel antennas: RX 1 / TX 2   tuner on antenna 1   recalled on 1',
    ]);
    const pre = await r.coreCall('tuner_pre_tx');
    expect(pre.result).toMatchObject({ antenna: 2, role: 'ant_tx', switched: true });
    expect(rev3(pre.tuner as Block)).toEqual({ portBy: 'pre_tx', pending: false, since: null });
    expect(channelLines(pre.tuner as Block).map(([t]) => t)).toContain("  on ant_tx for a transmit: the core's tuner_post_tx puts ant_rx (1) back");
    const post = await r.coreCall('tuner_post_tx');
    expect(post.result).toMatchObject({ antenna: 1, role: 'ant_rx', switched: true });
    expect(rev3(post.tuner as Block)?.portBy).toBe('post_tx');
    expect(r.changed()).toEqual([]); // gale-web sent none of these: the core did
  });

  it('pre_tx or post_tx before any channel: refused-no-channel', async () => {
    const r = await fresh();
    const pre = await r.coreCall('tuner_pre_tx');
    expect((pre.error as Record<string, unknown>).code).toBe('refused-no-channel');
    expect(rule7(pre.tuner as Block)).toEqual({ served: true, rev: 3, channel: null });
  });

  it('keyed: the channel is kept and its switch refused; a refused return to ant_rx stays pending since its first try', async () => {
    const r = await fresh({ keyed: true });
    const ch = await r.coreCall('tuner_channel', { freq_hz: LOWER_BOUND_HZ, ant_rx: 1, ant_tx: 2 });
    expect((ch.error as Record<string, unknown>).code).toBe('refused-keyed');
    expect(rule7(ch.tuner as Block).channel).toEqual({ ant_rx: 1, ant_tx: 2, recalled_on: null });
    const p1 = await r.coreCall('tuner_post_tx');
    expect((p1.error as Record<string, unknown>).code).toBe('refused-keyed');
    const s1 = rev3(p1.tuner as Block)!;
    expect(s1.pending).toBe(true);
    expect(s1.since).toMatch(/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z$/);
    const p2 = await r.coreCall('tuner_post_tx');
    expect(rev3(p2.tuner as Block)).toEqual(s1);
    const lines = channelLines(p2.tuner as Block).map(([t]) => t);
    expect(lines).toContain(`  RX on antenna -: return to ant_rx pending since ${s1.since!.slice(11, 19)}Z`);
  });

  it('1 under a channel whose ant_rx is 2: done, and said to be an override', async () => {
    const r = await fresh();
    await r.coreCall('tuner_channel', { freq_hz: LOWER_BOUND_HZ, ant_rx: 2, ant_tx: 2 });
    await doAntenna(r.api, { training: r.core.training }, 1, r.say, r.seen);
    expect(r.notes.at(-1)).toBe("antenna 1: done; it isn't this channel's ant_rx (2), so the next channel change puts ant_rx back");
    expect(rev3(r.block)?.portBy).toBe('operator');
    expect(channelLines(r.block).map(([t]) => t)).toContain('  an override: the next channel change puts ant_rx (2) back');
  });

  it('s off the channel\'s ant_tx: the question names ant_tx; the tuner refuses it (refused-antenna)', async () => {
    const r = await fresh();
    await r.coreCall('tuner_channel', { freq_hz: LOWER_BOUND_HZ, ant_rx: 1, ant_tx: 2 });
    askStore(r.ask, r.api, r.seen);
    await r.asked();
    expect(r.c.open!.lines.at(-1)).toBe("Memories are per antenna port: a store goes on this channel's ant_tx (2), and the daemon refuses it on any other port.");
    await r.c.yes(r.c.open!);
    expect(r.notes.at(-1)).toMatch(/^store refused: refused-antenna: store goes on the channel's ant_tx \(2\), and the tuner is on antenna 1/);
    expect(r.changed()).toEqual([{ cmd: 'tuner_store' }]);
  });

  it('forward power 40 W (--sim fwd_w=40): relays refused-keyed; a tune refused-power after the y', async () => {
    const r = await rig(mode, FWD40);
    await doBypass(r.api, { training: r.core.training }, r.say, r.seen);
    expect(r.notes.at(-1)).toBe('bypass refused: refused-keyed: the tuner reads forward power (40.00 W): RF is on; bypass refused');
    askTune(r.ask, r.api, 'memory', r.seen);
    await r.asked();
    expect(r.c.open!.spec.gate).toBe('traffic');
    await r.c.yes(r.c.open!);
    expect(r.notes.at(-1)).toBe('memory tune refused: refused-power: the tuner reads 40.00 W forward: a tune runs at 25 W or less (FT-897D roll-back unconfirmed); tune refused');
  });
});

describe('TUNER, stub only', () => {
  it('t: the TX gate shut after the question refuses the tune after the y', async () => {
    const r = await rig('stub', { txUnlocked: true });
    askTune(r.ask, r.api, 'full', r.seen);
    await r.asked();
    r.core.tuner.txUnlocked = false;
    await r.c.yes(r.c.open!);
    expect(r.notes.at(-1)).toMatch(/^tune refused: refused-tx-locked: /);
    expect(r.changed()).toEqual([]);
  });

  it('a core without the tuner calls (as 76390b1): tuner not available from this core', async () => {
    const r = await rig('stub');
    r.core.tunerServed = false;
    const reply = await r.api.tuner_status();
    expect(notServed(reply)).toBe(true);
    await doBypass(r.api, { training: r.core.training }, r.say, r.seen);
    expect(r.notes.at(-1)).toBe(tunerNotAvailable());
    expect(r.served).toBe(false);
    askTune(r.ask, r.api, 'full', r.seen);
    await r.asked();
    expect(r.c.open).toBeNull();
    expect(r.notes.at(-1)).toBe(tunerNotAvailable());
  });

  it('a reply that is not ldg-tuner/1 is not believed', () => {
    expect(checked({ ok: true, protocol: 'ldg-tuner/2', result: {} }).why).toMatch(/not ldg-tuner\/1/);
    expect(checked({ ok: true, result: {} }).why).toMatch(/protocol none, not ldg-tuner\/1/);
    expect(notServed({ ok: false, error: 'unknown cmd; use status, send, list' })).toBe(true);
    expect(notServed({ ok: false, error: { code: 'unknown-cmd', reason: 'x' } as unknown as string })).toBe(true);
    expect(notServed({ ok: false, error: 'tuner: no socket' })).toBe(false);
  });
});
