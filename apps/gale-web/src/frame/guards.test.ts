// G8 and G15: the frame's guards, driven directly.
import { describe, expect, it } from 'vitest';
import { actionRefusal, fkeyCommand, refuseDown, refuseLayer, refuseQuestion, type GuardCtx } from './guards';
import { t } from '../sheet';

const ctx = (over: Partial<GuardCtx> = {}): GuardCtx => ({ questionOpen: false, screen: 'MAIN', layer: 'operate', link: 'up', setup: false, ...over });

describe('actionRefusal (G8)', () => {
  it('refuses every screen action while a question is open', () => {
    expect(actionRefusal(ctx({ questionOpen: true }), false)).toBe(refuseQuestion());
    expect(actionRefusal(ctx({ questionOpen: true, screen: 'MSG-COMPOSE' }), true)).toBe(refuseQuestion());
  });
  it("refuses a Station screen's actions outside the Station layer", () => {
    expect(actionRefusal(ctx({ screen: 'BBS-SETUP' }), false)).toBe(refuseLayer());
    expect(actionRefusal(ctx({ screen: 'BBS-SETUP', layer: 'station' }), false)).toBeNull();
  });
  it('refuses a change while the core is down, but not a plain move', () => {
    expect(actionRefusal(ctx({ link: 'down' }), true)).toBe(refuseDown());
    expect(actionRefusal(ctx({ link: 'down' }), false)).toBeNull();
  });
  it('refuses everything in first start', () => {
    expect(actionRefusal(ctx({ setup: true }), false)).not.toBeNull();
  });
  it('lets an ordinary action run', () => {
    expect(actionRefusal(ctx({ screen: 'MSG-COMPOSE' }), true)).toBeNull();
  });
});

describe('fkeyCommand (G15)', () => {
  const ALL = ['F1', 'F2', 'F3', 'F4', 'F5', 'F6', 'F7', 'F8', 'F9', 'F10', 'F11', 'F12'];
  it('in first start only F12 (theme) does anything', () => {
    for (const f of ALL) expect(fkeyCommand(f, ctx({ setup: true })), f).toEqual(f === 'F12' ? { kind: 'theme' } : { kind: 'none' });
  });
  it('under a question no F-key does anything', () => {
    for (const f of ALL) expect(fkeyCommand(f, ctx({ questionOpen: true })), f).toEqual({ kind: 'none' });
  });
  it.each(['operate', 'station'] as const)('F11 selects the EMCON toggle in %s', (layer) => {
    expect(fkeyCommand('F11', ctx({ layer }))).toEqual({ kind: 'emcon' });
  });
  it('Operate: Station F-keys say press F8; the rest act', () => {
    expect(fkeyCommand('F4', ctx())).toEqual({ kind: 'station-only', fkey: 'F4' });
    expect(fkeyCommand('F2', ctx())).toEqual({ kind: 'open', screen: 'MSG-COMPOSE' });
    expect(fkeyCommand('F8', ctx())).toEqual({ kind: 'layer' });
    expect(fkeyCommand('F1', ctx())).toEqual({ kind: 'guide' });
    expect(fkeyCommand('F10', ctx())).toEqual({ kind: 'main' });
    expect(fkeyCommand('F4', ctx({ layer: 'station' }))).toEqual({ kind: 'open', screen: 'MSG-PENDING' });
  });
});

describe('W4: the guide in first start', () => {
  it('reads only: a key that changes something is refused there; one that reads is let through', () => {
    const g = ctx({ setup: true, screen: 'guide' });
    expect(actionRefusal(g, true)).toBe(t('refuse.first-start'));
    expect(actionRefusal(g, false)).toBeNull();
    expect(actionRefusal(ctx({ setup: true, screen: 'MAIN' }), false)).toBe(t('refuse.first-start'));
  });
  it('F1 opens it from the first-start screen only', () => {
    expect(fkeyCommand('F1', ctx({ setup: true, screen: 'first-run' }))).toEqual({ kind: 'guide' });
    expect(fkeyCommand('F1', ctx({ setup: true, screen: 'guide' }))).toEqual({ kind: 'none' });
  });
});
