// TRAINING acts (W4) on a real Confirmer and the stub core: one question each, the change only
// after the yes, training_status read in the check and again after the y.
import { t as expectedSheetText } from '../../sheet';
import { describe, expect, it } from 'vitest';
import { makeApi } from '../../core/api';
import { StubCore, StubTransport } from '../../core/stub';
import { Confirmer, type ConfirmSpec } from '../../confirm/controller';
import { askReload, askTraining, notServed, realText, type Ask } from './acts';
import { t as sheetT } from '../../sheet';

const ownCounts = (received: number, waiting: number, written?: number) =>
  sheetT('training-real.counts', {
    received, waiting, unacked: 0, again: '', emcon: '',
    key: written ? sheetT('training-real.key', { n: written }) : '',
  }) + sheetT(written === undefined ? 'training-real.leaves' : 'training-real.leaves-decodes');

function rig(core = new StubCore()) {
  const t = new StubTransport(core, 0);
  const api = makeApi(t);
  const notes: string[] = [];
  let last: Promise<void> = Promise.resolve();
  const c = new Confirmer({ api, link: () => 'up', show: () => undefined, say: (x) => notes.push(x), where: () => 'here' });
  const ask: Ask = (s: ConfirmSpec) => {
    last = c.ask(s);
  };
  const changes = () => core.calls.filter((x) => x.cmd === 'training');
  return { core, api, c, ask, asked: () => last, notes, changes };
}
const noop = () => undefined;

describe('TRAINING t: on and off', () => {
  it('on: one question naming the practice store; nothing changes before the yes', async () => {
    const r = rig();
    askTraining(r.ask, r.api, true, noop);
    await r.asked();
    expect(r.c.open!.spec.question).toBe(sheetT('training-ask.on.ask'));
    expect(r.c.open!.spec.gate).toBeUndefined();
    expect(r.c.open!.lines.join('\n')).toMatch(/practice store of made-up traffic/);
    expect(r.c.open!.lines.join('\n')).toContain(expectedSheetText('training-ask.on.l2'));
    expect(r.changes()).toEqual([]);
    expect(r.core.training).toBe(false);
    await r.c.yes(r.c.open!);
    expect(r.changes()).toEqual([{ cmd: 'training', on: 'Y' }]);
    expect(r.core.training).toBe(true);
    expect(r.notes.at(-1)).toBe(sheetT('training-ask.done-on', { n: 3 }));
  });
  it('off: names what waits in the station\'s own store; No changes nothing', async () => {
    const r = rig();
    await r.api.training({ on: true });
    askTraining(r.ask, r.api, false, noop);
    await r.asked();
    expect(r.c.open!.spec.question).toBe(sheetT('training-ask.off.ask'));
    expect(r.c.open!.lines.at(-1)).toBe(sheetT('training-ask.off.l3', { real: ownCounts(3, 0) }));
    r.c.no();
    expect(r.core.training).toBe(true);
    askTraining(r.ask, r.api, false, noop);
    await r.asked();
    await r.c.yes(r.c.open!);
    expect(r.core.training).toBe(false);
    expect(r.notes.at(-1)).toBe(sheetT('training-ask.done-off'));
  });
  it('already in the state asked for: nothing is asked', async () => {
    const r = rig();
    askTraining(r.ask, r.api, false, noop);
    await r.asked();
    expect(r.c.open).toBeNull();
    expect(r.notes.at(-1)).toBe(sheetT('training-ask.already-off'));
  });
  it('training moved between the question and the y: nothing is done', async () => {
    const r = rig();
    askTraining(r.ask, r.api, true, noop);
    await r.asked();
    r.core.handle({ cmd: 'training', on: 'Y' });
    const before = r.changes().length;
    await r.c.yes(r.c.open!);
    expect(r.changes()).toHaveLength(before);
    expect(r.notes.at(-1)).toBe(sheetT('confirm.training-flipped-on', { refused: sheetT('training-ask.refused-on'), store: sheetT('store.own') }));
  });
  it('a core without the training calls: not available, nothing asked', async () => {
    const core = new StubCore();
    const real = core.handle.bind(core);
    core.handle = (req) => (req.cmd.startsWith('training') ? { ok: false, error: 'unknown cmd' } : real(req));
    const r = rig(core);
    askTraining(r.ask, r.api, true, noop);
    await r.asked();
    expect(r.c.open).toBeNull();
    expect(r.notes.at(-1)).toBe(`${sheetT('training-ask.refused-on')}: ${notServed()}`);
  });
  it('a core that answers ok but still says the old state: not turned on, in its words', async () => {
    const core = new StubCore();
    const real = core.handle.bind(core);
    core.handle = (req) => (req.cmd === 'training' ? { ok: true, on: false } : real(req));
    const r = rig(core);
    askTraining(r.ask, r.api, true, noop);
    await r.asked();
    await r.c.yes(r.c.open!);
    expect(r.notes.at(-1)).toBe(sheetT('training-ask.still-off', { refused: sheetT('training-ask.refused-on') }));
  });
  it('a lost reply after the y says unknown, never "not turned on"', async () => {
    const r = rig();
    askTraining(r.ask, r.api, true, noop);
    await r.asked();
    const t = (r.api.transport as StubTransport);
    t.muteReplies = true;
    t.muteMs = 5;
    t.muteCmds = ['training'];
    await r.c.yes(r.c.open!);
    expect(r.notes.at(-1)?.startsWith(sheetT('training-ask.unknown-on', { err: '' }).split(' (')[0])).toBe(true);
  });
});

describe('walk defect 10: the real store line says what the core leaves out', () => {
  it('counts a written message under waiting to send when the core gives written', () => {
    expect(realText({ ok: true, real: { received: 0, queued: 0, written: 1, unacked: 0 } }))
      .toBe(ownCounts(0, 1, 1));
  });
  it('says written messages are in no count when the core gives none', () => {
    expect(realText({ ok: true, real: { received: 0, queued: 0, unacked: 0 } }))
      .toBe(ownCounts(0, 0));
  });
});

describe('TRAINING R: start the practice over (reload)', () => {
  it('in training: one question; after the yes the practice store is new', async () => {
    const r = rig();
    await r.api.training({ on: true });
    const first = ((await r.api.list({ dir: 'in' })).messages as { id: string }[])[0].id;
    await r.api.mark({ id: first, state: 'processed' });
    expect(((await r.api.list({ dir: 'in' })).messages as unknown[])).toHaveLength(2);
    askReload(r.ask, r.api, noop);
    await r.asked();
    expect(r.c.open!.lines.join('\n')).not.toMatch(/turns it on/);
    await r.c.yes(r.c.open!);
    expect(r.changes().at(-1)).toEqual({ cmd: 'training', reload: 'Y' });
    expect(((await r.api.list({ dir: 'in' })).messages as unknown[])).toHaveLength(3);
    expect(r.notes.at(-1)).toBe(sheetT('training-reload.done', { n: 3, on: '' }));
  });
  it('with training off: the question says it turns training on, and it does', async () => {
    const r = rig();
    askReload(r.ask, r.api, noop);
    await r.asked();
    expect(r.c.open!.lines.at(-1)).toBe(sheetT('training-reload.l3'));
    await r.c.yes(r.c.open!);
    expect(r.core.training).toBe(true);
    expect(r.notes.at(-1)).toBe(sheetT('training-reload.done', { n: 3, on: sheetT('training-reload.done-on') }));
  });
  it('a reload that fails says so, and that training is off now', async () => {
    const r = rig();
    await r.api.training({ on: true });
    askReload(r.ask, r.api, noop);
    await r.asked();
    r.core.failReload = true;
    await r.c.yes(r.c.open!);
    expect(r.notes.at(-1)).toBe(sheetT('training-reload.failed', { refused: sheetT('training-reload.refused'), why: "training didn't reload: the practice store couldn't be filled", where: sheetT('training-reload.where-off') }));
    expect(r.core.training).toBe(false);
  });
  it('training flipped between the question and the y: nothing is done', async () => {
    const r = rig();
    askReload(r.ask, r.api, noop);
    await r.asked();
    r.core.handle({ cmd: 'training', on: 'Y' });
    await r.c.yes(r.c.open!);
    expect(r.changes().filter((x) => x.reload)).toEqual([]);
    expect(r.notes.at(-1)).toBe(sheetT('confirm.training-flipped-on', { refused: sheetT('training-reload.refused'), store: sheetT('store.own') }));
  });
});

describe('nothing is sent in training: the traffic gate, on the practice store', () => {
  it('a send asked in training is refused before any question', async () => {
    const r = rig();
    await r.api.training({ on: true });
    r.ask({ title: 't', gate: 'traffic', lines: [], question: 'q', refused: 'not sent', act: async () => ({ text: 'sent' }) });
    await r.asked();
    expect(r.c.open).toBeNull();
    expect(r.notes.at(-1)?.startsWith(`not sent: ${sheetT('gate.training-refused')}`)).toBe(true);
  });
  it('training turned on after the question: the y refuses it (the route is asked again)', async () => {
    const r = rig();
    let acted = false;
    r.ask({ title: 't', gate: 'traffic', lines: [], question: 'q', refused: 'not sent', act: async () => { acted = true; return { text: 'sent' }; } });
    await r.asked();
    expect(r.c.open).not.toBeNull();
    await r.api.training({ on: true });
    await r.c.yes(r.c.open!);
    expect(acted).toBe(false);
    expect(r.notes.at(-1)).toBe(sheetT('confirm.training-flipped-on', { refused: 'not sent', store: sheetT('store.own') }));
  });
});
