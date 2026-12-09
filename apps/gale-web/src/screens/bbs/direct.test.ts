// The BBS direct lane (coordinator ruling on W3, point 2), on the stub core: machine mode OFF and
// routing OFF at once, never ON; a rule moves one place at a press, and u moves it back. Nothing
// asks, and nothing is sent.
import { describe, expect, it } from 'vitest';
import { makeApi } from '../../core/api';
import { StubCore, StubTransport } from '../../core/stub';
import { doMachineOff, doRouteMove, doRoutingOff } from './direct';
import { t as sheetT } from '../../sheet';

function rig() {
  const core = new StubCore();
  const api = makeApi(new StubTransport(core, 0));
  const notes: [string, boolean | undefined][] = [];
  const say = (t: string, e?: boolean) => notes.push([t, e]);
  const sets = () => core.calls.filter((c) => c.cmd === 'bbs_set').map(({ cmd: _c, ...f }) => f);
  const rule = (id: number, match: string) => ({ id, match, route: 'P', ale: ['AAM493'], key: '', sched: '', compress: false, mark_processed: true, service: 'mars' });
  core.rules = [rule(1, 'AAM49*'), rule(2, 'AAM5*'), rule(3, 'AAM6*')];
  const order = () => core.rules.map((r) => r.id);
  const sent = () => core.calls.filter((c) => ['compose_send', 'retransmit', 'route_rerun', 'parts_queue_send', 'release', 'requeue'].includes(String(c.cmd)));
  return { core, api, notes, say, sets, order, sent };
}

describe('the BBS OFF lane', () => {
  it('machine mode OFF at once: machine_mode N and nothing else', async () => {
    const r = rig();
    r.core.bbs.machine_mode = true;
    r.core.bbs.routing = true;
    let after = 0;
    await doMachineOff(r.api, { training: r.core.training }, r.say, () => { after++; });
    expect(r.sets()).toEqual([{ machine_mode: 'N' }]);
    expect(r.core.bbs).toMatchObject({ machine_mode: false, routing: true });
    expect(r.notes.at(-1)![0]).toContain(sheetT('bbs-direct.machine-off', { practice: '' }).split(':')[0]);
    expect(after).toBe(1);
  });
  it('routing OFF at once: routing N and nothing else', async () => {
    const r = rig();
    r.core.bbs.routing = true;
    r.core.bbs.machine_mode = true;
    await doRoutingOff(r.api, { training: r.core.training }, r.say, () => undefined);
    expect(r.sets()).toEqual([{ routing: 'N' }]);
    expect(r.core.bbs).toMatchObject({ machine_mode: true, routing: false });
  });
  it('OFF when already OFF stays OFF (never turns anything ON)', async () => {
    const r = rig();
    await doMachineOff(r.api, { training: r.core.training }, r.say, () => undefined);
    await doRoutingOff(r.api, { training: r.core.training }, r.say, () => undefined);
    expect(r.core.bbs).toMatchObject({ machine_mode: false, routing: false });
    expect(r.sets()).toEqual([{ machine_mode: 'N' }, { routing: 'N' }]);
  });
  it('a refusal from the core is shown', async () => {
    const r = rig();
    r.core.bbsSetFails = ['practice refusal'];
    await doRoutingOff(r.api, { training: r.core.training }, r.say, () => undefined);
    expect(r.notes.at(-1)).toEqual([sheetT('bbs-direct.not-changed', { why: 'practice refusal' }), true]);
  });
});

describe('the rule move and its undo', () => {
  it('+ moves one place at once; u moves it back; nothing is sent', async () => {
    const r = rig();
    const u = await doRouteMove(r.api, { training: r.core.training }, { id: '2', match: 'AAM5*' }, 'down', r.say, () => undefined);
    expect(r.order()).toEqual([1, 3, 2]);
    expect(r.notes.at(-1)![0]).toBe(sheetT('bbs-direct.moved', { match: 'AAM5*', dir: sheetT('bbs-direct.dir-down'), practice: '' }));
    expect(u!.label).toBe(sheetT('bbs-direct.undo-label', { match: 'AAM5*', back: sheetT('bbs-direct.dir-up') }));
    await u!.run({ training: r.core.training });
    expect(r.order()).toEqual([1, 2, 3]);
    expect(r.notes.at(-1)![0]).toBe(sheetT('bbs-direct.moved-back', { match: 'AAM5*', back: sheetT('bbs-direct.dir-up'), practice: '' }));
    expect(r.core.calls.filter((c) => c.cmd === 'route_move').map(({ cmd: _c, ...f }) => f)).toEqual([{ id: '2', dir: 'down' }, { id: '2', dir: 'up' }]);
    expect(r.sent()).toEqual([]);
  });
  it('- then u: back where it was', async () => {
    const r = rig();
    const u = await doRouteMove(r.api, { training: r.core.training }, { id: '3', match: 'AAM6*' }, 'up', r.say, () => undefined);
    expect(r.order()).toEqual([1, 3, 2]);
    await u!.run({ training: r.core.training });
    expect(r.order()).toEqual([1, 2, 3]);
  });
  it('the undo moves the same rule by id, even when the list changed meanwhile', async () => {
    const r = rig();
    const u = await doRouteMove(r.api, { training: r.core.training }, { id: '1', match: 'AAM49*' }, 'down', r.say, () => undefined);
    expect(r.order()).toEqual([2, 1, 3]);
    r.core.rules.unshift({ ...r.core.rules[0], id: 9, match: 'AAM7*' });
    await u!.run({ training: r.core.training });
    expect(r.order()).toEqual([9, 1, 2, 3]);
  });
  it('a refused move gives no undo', async () => {
    const r = rig();
    expect(await doRouteMove(r.api, { training: r.core.training }, { id: '99', match: 'X' }, 'up', r.say, () => undefined)).toBeNull();
    expect(r.notes.at(-1)).toEqual([sheetT('bbs-direct.not-moved', { why: 'no rule 99' }), true]);
  });
});

// W4 re-check: a change made at once is aimed at the store the frame showed at the keypress.
// Training flipped by another client before the change goes: nothing in either store changes.
describe('W4 re-check: every change made at once checks the store first (confirm/store.ts)', () => {
  const practiceRig = () => {
    const r = rig();
    r.core.handle({ cmd: 'training', on: 'Y' });
    const rule = (id: number, match: string) => ({ id, match, route: 'P', ale: ['AAM493'], key: '', sched: '', compress: false, mark_processed: true, service: 'mars' });
    r.core.practice!.rules = [rule(1, 'AAM493'), rule(2, 'AAM494')];
    r.core.rules = [rule(1, 'AAM493'), rule(2, 'AAM494')];
    return r;
  };
  const orders = (r: ReturnType<typeof rig>) => [r.core.rules.map((x) => x.match), r.core.practice!.rules.map((x) => x.match)];
  it('the probe: a rule moved in training, training turned off from outside first: neither store\'s rules move', async () => {
    const r = practiceRig();
    // The key is pressed while the frame shows training (true); another client turns it off.
    r.core.handle({ cmd: 'training', on: 'N' });
    const u = await doRouteMove(r.api, { training: true }, { id: '2', match: 'AAM494' }, 'up', r.say, () => undefined);
    expect(u).toBeNull();
    expect(r.notes.at(-1)![0]).toBe(sheetT('bbs-direct.not-moved', { why: sheetT('store.moved-off', { store: sheetT('store.practice') }) }));
    expect(orders(r)).toEqual([['AAM493', 'AAM494'], ['AAM493', 'AAM494']]);
    expect(r.core.calls.filter((c) => c.cmd === 'route_move')).toEqual([]);
  });
  it('the other way: a key pressed against the station\'s own store, training turned on first', async () => {
    const r = practiceRig();
    r.core.handle({ cmd: 'training', on: 'N' });
    r.core.handle({ cmd: 'training', on: 'Y' });
    const u = await doRouteMove(r.api, { training: false }, { id: '2', match: 'AAM494' }, 'up', r.say, () => undefined);
    expect(u).toBeNull();
    expect(r.notes.at(-1)![0]).toBe(sheetT('bbs-direct.not-moved', { why: sheetT('store.moved-on', { store: sheetT('store.own') }) }));
    expect(orders(r)).toEqual([['AAM493', 'AAM494'], ['AAM493', 'AAM494']]);
  });
  it('an undo is checked at its own keypress', async () => {
    const r = practiceRig();
    const u = await doRouteMove(r.api, { training: true }, { id: '2', match: 'AAM494' }, 'up', r.say, () => undefined);
    expect(orders(r)[1]).toEqual(['AAM494', 'AAM493']);
    r.core.handle({ cmd: 'training', on: 'N' });
    await u!.run({ training: true });
    expect(r.notes.at(-1)![0]).toBe(sheetT('bbs-direct.not-moved-back', { why: sheetT('store.moved-off', { store: sheetT('store.practice') }) }));
    expect(orders(r)).toEqual([['AAM493', 'AAM494'], ['AAM494', 'AAM493']]);
  });
  it('machine mode OFF and routing OFF check it too', async () => {
    const r = practiceRig();
    r.core.bbs.routing = true;
    r.core.bbs.machine_mode = true;
    r.core.handle({ cmd: 'training', on: 'N' });
    await doRoutingOff(r.api, { training: true }, r.say, () => undefined);
    await doMachineOff(r.api, { training: true }, r.say, () => undefined);
    expect(r.notes.map((n) => n[0])).toEqual([
      sheetT('bbs-direct.not-changed', { why: sheetT('store.moved-off', { store: sheetT('store.practice') }) }),
      sheetT('bbs-direct.not-changed', { why: sheetT('store.moved-off', { store: sheetT('store.practice') }) }),
    ]);
    expect([r.core.bbs.routing, r.core.bbs.machine_mode]).toEqual([true, true]);
  });
  it('a status that can\'t be read refuses: which store would change is not known', async () => {
    const r = practiceRig();
    const real = r.core.handle.bind(r.core);
    r.core.handle = (req) => (req.cmd === 'status' ? { ok: false, error: 'busy' } : real(req));
    await doRouteMove(r.api, { training: true }, { id: '2', match: 'AAM494' }, 'up', r.say, () => undefined);
    expect(r.notes.at(-1)![0]).toBe(sheetT('bbs-direct.not-moved', { why: sheetT('store.status-unread', { error: 'busy' }) }));
    expect(orders(r)).toEqual([['AAM493', 'AAM494'], ['AAM493', 'AAM494']]);
  });
});
