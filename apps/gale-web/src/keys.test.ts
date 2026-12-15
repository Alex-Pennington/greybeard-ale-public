import { describe, expect, it } from 'vitest';
import { frameKey, QUESTION_SETTLE_MS, type KeyCtx } from './keys';
import { fkeyBar, SCREENS } from './screens';

const ctx = (over: Partial<KeyCtx> = {}): KeyCtx => ({ screen: 'MAIN', layer: 'operate', inField: false, actionKeys: [], ...over });

describe('frameKey', () => {
  it('main-screen letters open Operate screens in Operate', () => {
    expect(frameKey({ key: 'm' }, ctx())).toEqual({ kind: 'open', screen: 'MSG-INBOX' });
    expect(frameKey({ key: 'c' }, ctx())).toEqual({ kind: 'open', screen: 'MSG-COMPOSE' });
    expect(frameKey({ key: 'o' }, ctx())).toEqual({ kind: 'open', screen: 'MSG-OUTBOX' });
  });
  it('Station letters are refused in Operate and work after F8', () => {
    for (const k of ['p', 's', 'a', 'r', 'b', 'g', 'u', 'e']) {
      expect(frameKey({ key: k }, ctx()).kind).toBe('station-only');
      expect(frameKey({ key: k }, ctx({ layer: 'station' })).kind).toBe('open');
    }
  });
  it('letters open nothing away from MAIN (each screen has its own letters)', () => {
    expect(frameKey({ key: 'm' }, ctx({ screen: 'MSG-OUTBOX' })).kind).toBe('none');
  });
  it('letters go to a focused field; Esc leaves the field first', () => {
    expect(frameKey({ key: 'q' }, ctx({ inField: true }))).toEqual({ kind: 'none' });
    expect(frameKey({ key: 'Escape' }, ctx({ inField: true }))).toEqual({ kind: 'blur' });
    // #28 item 5: in a box whose Esc closes it, one Esc in its field closes it.
    expect(frameKey({ key: 'Escape' }, ctx({ inField: true, actionKeys: ['Escape'], escClosesBox: true }))).toEqual({ kind: 'close' });
    expect(frameKey({ key: 'Escape' }, ctx({ inField: true, actionKeys: ['Escape'] }))).toEqual({ kind: 'blur' });
    expect(frameKey({ key: 'Enter', ctrlKey: true }, ctx({ inField: true, actionKeys: ['Ctrl+Enter'] }))).toEqual({ kind: 'action', key: 'Ctrl+Enter' });
  });
  it('Ctrl+= Ctrl+- Ctrl+0 size the text; F-keys are frame keys everywhere', () => {
    expect(frameKey({ key: '=', ctrlKey: true }, ctx({ inField: true }))).toEqual({ kind: 'scale', by: 1 });
    expect(frameKey({ key: '-', ctrlKey: true }, ctx())).toEqual({ kind: 'scale', by: -1 });
    expect(frameKey({ key: '0', ctrlKey: true }, ctx())).toEqual({ kind: 'scale', by: 0 });
    expect(frameKey({ key: 'F12' }, ctx({ inField: true }))).toEqual({ kind: 'fkey', fkey: 'F12' });
  });
  it('browser back keys are swallowed', () => {
    expect(frameKey({ key: 'ArrowLeft', altKey: true }, ctx()).kind).toBe('block');
    expect(frameKey({ key: 'BrowserBack' }, ctx()).kind).toBe('block');
  });
  it('Shift+F1 is the key reference on every screen, in a field too; F1 alone stays the guide', () => {
    expect(frameKey({ key: 'F1', shiftKey: true }, ctx()).kind).toBe('keys');
    expect(frameKey({ key: 'F1', shiftKey: true }, ctx({ screen: 'MSG-COMPOSE', inField: true })).kind).toBe('keys');
    expect(frameKey({ key: 'F1' }, ctx())).toEqual({ kind: 'fkey', fkey: 'F1' });
  });
  it('Esc back, ? guide, q main', () => {
    expect(frameKey({ key: 'Escape' }, ctx({ screen: 'MSG-INBOX' })).kind).toBe('back');
    expect(frameKey({ key: '?' }, ctx()).kind).toBe('guide');
    expect(frameKey({ key: 'q' }, ctx({ screen: 'MSG-INBOX' })).kind).toBe('main');
  });
});

describe('just after a question closes', () => {
  // On MAIN the screen letters are also action keys (screens/Main.tsx).
  const main: KeyCtx = { screen: 'MAIN', layer: 'station', inField: false, actionKeys: SCREENS.filter((s) => s.key).map((s) => s.key!).concat('?') };
  it('a screen letter on MAIN is swallowed for QUESTION_SETTLE_MS, then opens its screen', () => {
    expect(QUESTION_SETTLE_MS).toBe(500);
    expect(frameKey({ key: 'y' }, { ...main, sinceQuestionMs: 0 })).toEqual({ kind: 'block' });
    expect(frameKey({ key: 'y' }, { ...main, sinceQuestionMs: 499 })).toEqual({ kind: 'block' });
    expect(frameKey({ key: 'd' }, { ...main, sinceQuestionMs: 100 })).toEqual({ kind: 'block' });
    expect(frameKey({ key: 'y' }, { ...main, sinceQuestionMs: 500 })).toEqual({ kind: 'action', key: 'y' });
    expect(frameKey({ key: 'y' }, main)).toEqual({ kind: 'action', key: 'y' });
    expect(frameKey({ key: 'y' }, { ...main, actionKeys: [], sinceQuestionMs: 600 })).toEqual({ kind: 'open', screen: 'RX-LOG' });
  });
  it('only screen letters: q, ?, Esc and the F-keys still work at once', () => {
    const c = { ...main, sinceQuestionMs: 10 };
    expect(frameKey({ key: 'q' }, c)).toEqual({ kind: 'main' });
    expect(frameKey({ key: '?' }, c)).toEqual({ kind: 'action', key: '?' });
    expect(frameKey({ key: 'Escape' }, c)).toEqual({ kind: 'back' });
    expect(frameKey({ key: 'F3' }, c)).toEqual({ kind: 'fkey', fkey: 'F3' });
  });
  it('a y on another screen is that screen\'s own key, not blocked', () => {
    expect(frameKey({ key: 'y' }, { screen: 'RX-LOG', layer: 'station', inField: false, actionKeys: ['y'], sinceQuestionMs: 0 })).toEqual({ kind: 'action', key: 'y' });
  });
});

describe('screens and layers (spec section 8)', () => {
  it('keeps every v1.2 key and screen id', () => {
    const keys = Object.fromEntries(SCREENS.filter((s) => s.key).map((s) => [s.key, s.id]));
    expect(keys).toEqual({
      m: 'MSG-INBOX', p: 'MSG-PENDING', o: 'MSG-OUTBOX', c: 'MSG-COMPOSE', s: 'MSG-SEARCH', a: 'MSG-ACTIVITY',
      r: 'MSG-REPORTS', b: 'BBS-SETUP', g: 'BBS-GUARD', u: 'BBS-ROUTES', e: 'RESENDS',
      i: 'STATION', // added by gale-web (review N6): this station's call and fingerprint; not a v1.2 key
      l: 'TUNER', // W3: gale-term's TUNER key (docs/gale-term.md, Keys); not a v1.2 key
      t: 'TRAINING', // W4: the core's TRAINING guide page names t; gale-term's T; not a v1.2 key
      // The radio side (appliance-core 80f5721), Station setup; none is a v1.2 key.
      k: 'CALLS', w: 'HEARD', d: 'RADIO', h: 'HEALTH', v: 'CAPTURES',
      // gale-term parity: n details, x settings, f forms (gale-term f), j keymasters and cards.
      // None is a v1.2 key.
      n: 'DETAILS', x: 'SETTINGS', f: 'FORMS', j: 'KEYS',
      // Station design v0.2 (Alex's ruling, item 4): y opens the modem receive log. Not a v1.2 key.
      y: 'RX-LOG',
      z: 'NET',
      '0': 'DUTY',
      '1': 'MONTHLY',
      '2': 'CHAT',
    });
  });
  it('no two screen keys differ only in case (Caps Lock)', () => {
    const keys = SCREENS.filter((s) => s.key).map((s) => s.key!.toLowerCase());
    expect(new Set(keys).size).toBe(keys.length);
    // Nor do they take the frame's own letter q (start). y, the question's yes, opens RX LOG by
    // the station design v0.2 ruling: the panel takes its own keys while it is open, RX LOG only
    // reads, and a screen letter just after a question closes is swallowed (QUESTION_SETTLE_MS).
    expect(keys).not.toContain('q');
  });
  it('Operate shows inbox, read, compose, outbox, net, duty, monthly report and chat (plus start and guide)', () => {
    const op = SCREENS.filter((s) => s.layer === 'operate').map((s) => s.id);
    expect(op.sort()).toEqual(['CHAT', 'DUTY', 'MONTHLY', 'MSG-COMPOSE', 'MSG-INBOX', 'MSG-OUTBOX', 'MSG-VIEW', 'NET']);
  });
  it('the Operate F-key bar hides the Station keys; Station shows all twelve', () => {
    expect(fkeyBar('operate').map((k) => k.fkey)).toEqual(['F1', 'F2', 'F3', 'F5', 'F8', 'F10', 'F11', 'F12']);
    expect(fkeyBar('station').map((k) => k.fkey)).toEqual(['F1', 'F2', 'F3', 'F4', 'F5', 'F6', 'F7', 'F8', 'F9', 'F10', 'F11', 'F12']);
  });
  it('every label puts plain words first and the MARS term second, in brackets', () => {
    for (const s of SCREENS) expect(s.label, s.id).toMatch(/^[A-Z][a-z].* \([A-Z][A-Z -]+\)$/);
  });
});
