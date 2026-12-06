// W4: every reply says which store answered it (core/training.ts), in the real core's shapes
// (api_server.cpp mark_training; the training calls answer `on` from the real station).
import { describe, expect, it } from 'vitest';
import { trainingOf, TrainingWatch } from './training';
import { StubCore, StubTransport } from './stub';

describe('trainingOf: which store answered', () => {
  it('a reply the practice station gave says training: true; the real station gives no flag', () => {
    expect(trainingOf('list', { ok: true, training: true })).toBe(true);
    expect(trainingOf('list', { ok: false, error: 'x', training: true })).toBe(true);
    expect(trainingOf('list', { ok: true })).toBe(false);
    expect(trainingOf('bbs_get', { ok: false, error: 'no' })).toBe(false);
    expect(trainingOf('guide_help', { ok: true, training: false })).toBe(false);
  });
  it('the training calls say `on`, answered by the real station; a refusal tells nothing', () => {
    expect(trainingOf('training', { ok: true, on: true })).toBe(true);
    expect(trainingOf('training_status', { ok: true, on: false })).toBe(false);
    expect(trainingOf('training', { ok: false, error: "training didn't reload: x" })).toBeNull();
    expect(trainingOf('training_status', { ok: true })).toBeNull();
  });
  it('a reply the client made (not sent, no reply) tells nothing', () => {
    expect(trainingOf('list', { ok: false, error: 'core down', delivery: 'not-sent' })).toBeNull();
    expect(trainingOf('status', { ok: false, error: 'no reply', delivery: 'unknown' })).toBeNull();
  });
  it('setup mode has no practice station', () => {
    expect(trainingOf('status', { ok: true, setup_needed: true })).toBe(false);
  });
});

describe('TrainingWatch', () => {
  it('passes every reply through unchanged and reports each one\'s word, in order', async () => {
    const core = new StubCore();
    const seen: boolean[] = [];
    const t = new TrainingWatch(new StubTransport(core, 0), (on) => seen.push(on));
    expect((await t.request({ cmd: 'status' })).station).toBe('AAM491');
    expect((await t.request({ cmd: 'training', on: 'Y' })).on).toBe(true);
    expect((await t.request({ cmd: 'status' })).training).toBe(true);
    await t.request({ cmd: 'training', on: 'X' });
    expect((await t.request({ cmd: 'training_status' })).on).toBe(true);
    await t.request({ cmd: 'training', on: 'N' });
    expect(seen).toEqual([false, true, true, true, false]);
  });
  it('the stub\'s practice station answers in training, the station\'s own store again after', async () => {
    const core = new StubCore();
    const t = new TrainingWatch(new StubTransport(core, 0), () => undefined);
    const from = async () => ((await t.request({ cmd: 'list', dir: 'in' })).messages as { from: string }[]).map((m) => m.from);
    expect(await from()).toEqual(['AAM493', 'AAM494', 'AAM495']);
    await t.request({ cmd: 'training', on: 'Y' });
    expect(await from()).toEqual(['TRAIN-NCS', 'TRAIN-NCS', 'TRAIN-NCS']);
    // The practice store stays when training goes off; reload makes it new.
    const first = ((await t.request({ cmd: 'list', dir: 'in' })).messages as { id: string }[])[0].id;
    await t.request({ cmd: 'mark', id: first, state: 'processed' });
    await t.request({ cmd: 'training', on: 'N' });
    expect(await from()).toEqual(['AAM493', 'AAM494', 'AAM495']);
    await t.request({ cmd: 'training', on: 'Y' });
    expect(await from()).toHaveLength(2);
    await t.request({ cmd: 'training', reload: 'Y' });
    expect(await from()).toHaveLength(3);
  });
  it('reload with training off turns it on (as the real core); a reload that fails leaves it off', async () => {
    const core = new StubCore();
    const t = new StubTransport(core, 0);
    expect((await t.request({ cmd: 'training', reload: 'Y' })).on).toBe(true);
    core.failReload = true;
    const r = await t.request({ cmd: 'training', reload: 'Y' });
    expect(r.ok).toBe(false);
    expect((await t.request({ cmd: 'training_status' })).on).toBe(false);
  });
});
