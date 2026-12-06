import { describe, expect, it } from 'vitest';
import { frameReducer, initialFrame, SCALE_MAX, SCALE_MIN } from './frame';

describe('frameReducer', () => {
  it('starts in the Operate layer, amber, 100 %', () => {
    expect(initialFrame.layer).toBe('operate');
    expect(initialFrame.theme).toBe('amber');
    expect(initialFrame.scale).toBe(100);
  });
  it('F12 cycles amber, green, day', () => {
    let s = initialFrame;
    const seen = [];
    for (let i = 0; i < 4; i++) {
      s = frameReducer(s, { type: 'theme' });
      seen.push(s.theme);
    }
    expect(seen).toEqual(['green', 'day', 'amber', 'green']);
  });
  it('text size steps 10 % and stays in bounds; Ctrl+0 resets', () => {
    let s = frameReducer(initialFrame, { type: 'scale', by: 1 });
    expect(s.scale).toBe(110);
    for (let i = 0; i < 30; i++) s = frameReducer(s, { type: 'scale', by: 1 });
    expect(s.scale).toBe(SCALE_MAX);
    for (let i = 0; i < 30; i++) s = frameReducer(s, { type: 'scale', by: -1 });
    expect(s.scale).toBe(SCALE_MIN);
    expect(frameReducer(s, { type: 'scale', by: 0 }).scale).toBe(100);
  });
  it('Esc goes back one screen; q goes to MAIN and clears the stack', () => {
    let s = frameReducer(initialFrame, { type: 'open', screen: 'MSG-INBOX' });
    s = frameReducer(s, { type: 'open', screen: 'MSG-COMPOSE' });
    expect(frameReducer(s, { type: 'back' }).screen).toBe('MSG-INBOX');
    const m = frameReducer(s, { type: 'main' });
    expect(m.screen).toBe('MAIN');
    expect(m.stack).toEqual([]);
  });
  it('F8 toggles the layer', () => {
    const s = frameReducer(initialFrame, { type: 'layer' });
    expect(s.layer).toBe('station');
    expect(frameReducer(s, { type: 'layer' }).layer).toBe('operate');
  });
  it('the guide remembers the screen it was opened from', () => {
    const s = frameReducer(frameReducer(initialFrame, { type: 'open', screen: 'MSG-COMPOSE' }), { type: 'guide' });
    expect(s.screen).toBe('guide');
    expect(s.guideFor).toBe('MSG-COMPOSE');
  });
});

describe('B2: leaving the Station layer leaves the Station screen', () => {
  const station = () => {
    let s = frameReducer(initialFrame, { type: 'layer' });
    s = frameReducer(s, { type: 'open', screen: 'MSG-INBOX' });
    s = frameReducer(s, { type: 'open', screen: 'BBS-SETUP' });
    return s;
  };
  it('F8 back to Operate closes a Station screen and lands on MAIN', () => {
    const s = frameReducer(station(), { type: 'layer' });
    expect(s.layer).toBe('operate');
    expect(s.screen).toBe('MAIN');
    expect(s.stack).toEqual([]);
  });
  it('Esc never returns to a Station screen in Operate', () => {
    let s = frameReducer(initialFrame, { type: 'layer' });
    s = frameReducer(s, { type: 'open', screen: 'BBS-SETUP' });
    s = frameReducer(s, { type: 'open', screen: 'MSG-INBOX' });
    s = frameReducer(s, { type: 'layer' });
    expect(s.screen).toBe('MSG-INBOX');
    expect(s.stack).toEqual(['MAIN']);
    s = frameReducer(s, { type: 'back' });
    expect(s.screen).toBe('MAIN');
    expect(frameReducer(s, { type: 'back' }).screen).toBe('MAIN');
  });
  it('a stack that still holds a Station entry skips it on Esc', () => {
    const s = { ...initialFrame, screen: 'MSG-OUTBOX', stack: ['MAIN', 'BBS-GUARD'] };
    expect(frameReducer(s, { type: 'back' }).screen).toBe('MAIN');
  });
  it('a Station screen never opens in Operate', () => {
    expect(frameReducer(initialFrame, { type: 'open', screen: 'BBS-ROUTES' }).screen).toBe('MAIN');
  });
  it('the guide for a Station screen closes when the layer goes back', () => {
    let s = frameReducer(frameReducer(initialFrame, { type: 'layer' }), { type: 'open', screen: 'RESENDS' });
    s = frameReducer(s, { type: 'guide' });
    s = frameReducer(s, { type: 'layer' });
    expect(s.screen).toBe('MAIN');
  });
});

describe('N10: first start', () => {
  it('setup shows only first-run, and nothing navigates away', () => {
    let s = frameReducer(initialFrame, { type: 'setup', on: true });
    expect(s.screen).toBe('first-run');
    for (const a of [{ type: 'open', screen: 'MSG-COMPOSE' }, { type: 'main' }, { type: 'back' }, { type: 'layer' }] as const) {
      s = frameReducer(s, a);
      expect(s.screen).toBe('first-run');
    }
    // W4: the guide opens from first start; from the guide nothing opens but the way back.
    const g = frameReducer(s, { type: 'guide' });
    expect([g.screen, g.guideFor]).toEqual(['guide', 'first-run']);
    for (const a of [{ type: 'open', screen: 'MSG-COMPOSE' }, { type: 'layer' }, { type: 'guide' }] as const) expect(frameReducer(g, a).screen).toBe('guide');
    expect(frameReducer(g, { type: 'back' }).screen).toBe('first-run');
    expect(frameReducer(g, { type: 'main' }).screen).toBe('first-run');
    expect(frameReducer(s, { type: 'setup', on: false }).screen).toBe('MAIN');
  });
  it('first-run never opens by itself', () => {
    expect(frameReducer(initialFrame, { type: 'open', screen: 'first-run' }).screen).toBe('MAIN');
  });
});

describe('W4: training, from the core\'s word', () => {
  const st = (training?: boolean) => ({ ok: true, station: 'AAM491', ...(training ? { training: true } : {}) });
  it('a status the practice station answered turns it on, and shows the screen afresh; MSG-VIEW goes back to the in box', () => {
    const s0 = { ...initialFrame, screen: 'MSG-VIEW', stack: ['MAIN', 'MSG-INBOX', 'MSG-VIEW'], msg: 'AAM493-7', draft: { to: 'AAM492' } };
    const s1 = frameReducer(s0, { type: 'status', status: st(true) });
    expect([s1.training, s1.screen, s1.msg, s1.draft, s1.inst]).toEqual([true, 'MSG-INBOX', null, null, s0.inst + 1]);
    expect(s1.stack).toEqual(['MAIN', 'MSG-INBOX']);
    const same = frameReducer(s1, { type: 'status', status: st(true) });
    expect(same.inst).toBe(s1.inst);
    const s2 = frameReducer(s1, { type: 'status', status: st(false) });
    expect([s2.training, s2.inst]).toEqual([false, s1.inst + 1]);
  });
  it('a failed status, or setup mode, says nothing about training', () => {
    const on = frameReducer(initialFrame, { type: 'training', on: true });
    expect(frameReducer(on, { type: 'status', status: { ok: false, error: 'x' } }).training).toBe(true);
    expect(frameReducer(on, { type: 'status', status: { ok: true, setup_needed: true } }).training).toBe(true);
  });
});
