// TUNER (W3) rendered against the stub core and its stub tuner, by keys and mouse. A Station
// screen (spec section 8). jsdom events are untrusted, so a question opens here and is never
// answered: the yes is proven in tuner.test.ts and the Playwright walk.
import { screenDef } from '../../screens';
import { t as expectedSheetText } from '../../sheet';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { App } from '../../App';
import { StubCore, StubTransport } from '../../core/stub';
import type { FrameState } from '../../state/frame';
import { forgetRemembered } from '../msg/MsgList';
import { keyWords, t as sheetT } from '../../sheet';

afterEach(() => {
  cleanup();
  forgetRemembered();
});

function setup(initial: Partial<FrameState> = {}, core = new StubCore()) {
  const t = new StubTransport(core, 0);
  render(<App transport={t} initial={{ screen: 'MAIN', ...initial }} />);
  return { core, t };
}
const key = (k: string) => fireEvent.keyDown(window, { key: k });
const help = () => screen.getByTestId('help-line').textContent;
const body = () => screen.getByTestId('tuner-body').textContent ?? '';
const changed = (core: StubCore) => core.calls.filter((c) => String(c.cmd).startsWith('tuner_') && c.cmd !== 'tuner_status');

describe('TUNER', () => {
  it('#9: the r help says what r does now: nothing recalled, why said, the transmit radio named by its label', () => {
    setup({ screen: 'TUNER', layer: 'station' });
    fireEvent.mouseEnter(screen.getByTestId('action-r'));
    expect(help()).toBe(keyWords('radio-TUNER', 'recall').help);
    expect(help()).not.toMatch(/does not know/);
  });

  it('l only after F8; the rail opens it; the status strip names the tuner', async () => {
    setup();
    key('l');
    expect(help()).toBe(sheetT('note.station-only', { what: screenDef('TUNER').label }));
    key('F8');
    key('l');
    expect(screen.getByTestId('screen-id').textContent).toBe('TUNER');
    await waitFor(() => expect(screen.getByTestId('st-tuner').textContent).toBe(sheetT('strip.tuner-ready-locked')));
    key('Escape');
    fireEvent.click(screen.getByTestId('rail-TUNER'));
    expect(screen.getByTestId('screen-id').textContent).toBe('TUNER');
  });

  it('draws the block from the core\'s status: relays, meter, last tune, why tuning is blocked', async () => {
    setup({ layer: 'station', screen: 'TUNER' });
    await waitFor(() => expect(body()).toContain(sheetT('tuner.line.present', { port: 'ok', ver: sheetT('tuner.line.version', { a: 1, b: 2 }) })));
    expect(body()).toContain(sheetT('tuner.line.relays', { L: '-', C: '-', hilo: '-', antenna: '-', bypass: '-' }));
    expect(body()).toContain(sheetT('tuner.line.tune.none'));
    expect(body()).toContain(sheetT('tuner.line.blocked-head'));
    expect(body()).toContain(sheetT('tuner.blocks.tx-locked', { why: 'TX is locked: transmit is pinned to gale-tx/WAV, and a tune is a transmit' }));
    expect(body()).toContain(sheetT('tuner.line.relays.allowed', { why: 'simulated: not keyed' }));
    expect(body()).not.toMatch(/Hz|freq/i);
  });

  it('b, 1 and 2 act at once; the screen shows the relays as sent', async () => {
    const { core } = setup({ layer: 'station', screen: 'TUNER' });
    await screen.findByTestId('tuner-body');
    key('2');
    await waitFor(() => expect(help()).toBe(sheetT('tuner.done', { what: sheetT('tuner.what.antenna', { port: 2 }) })));
    key('b');
    await waitFor(() => expect(help()).toBe(sheetT('tuner.done', { what: sheetT('tuner.what.bypass') })));
    await waitFor(() => expect(body()).toContain(sheetT('tuner.line.relays', { L: 0, C: 0, hilo: '-', antenna: 2, bypass: sheetT('tuner.yes') })));
    expect(changed(core)).toEqual([{ cmd: 'tuner_antenna', port: 2 }, { cmd: 'tuner_bypass' }]);
    expect(screen.queryByTestId('confirm')).toBeNull();
  });

  it('s asks; t says at once that tuning is blocked while TX is locked, with no chooser (walk defect 8); nothing goes', async () => {
    const { core } = setup({ layer: 'station', screen: 'TUNER' });
    await screen.findByTestId('tuner-body');
    key('s');
    await waitFor(() => expect(screen.getByTestId('confirm').textContent).toContain(sheetT('tuner.store.question')));
    fireEvent.keyDown(screen.getByTestId('confirm'), { key: 'y' }); // untrusted
    fireEvent.keyDown(screen.getByTestId('confirm'), { key: 'n' });
    await waitFor(() => expect(screen.queryByTestId('confirm')).toBeNull());
    key('t');
    expect(screen.queryByTestId('panel-tune')).toBeNull();
    expect(help()).toBe(sheetT('tuner.tune.blocked', { why: sheetT('tuner.blocks.tx-locked', { why: 'TX is locked: transmit is pinned to gale-tx/WAV, and a tune is a transmit' }) }));
    expect(screen.queryByTestId('confirm')).toBeNull();
    expect(changed(core)).toEqual([]);
  });

  it('t with the tuner absent says so at once (walk defect 8)', async () => {
    const core = new StubCore();
    core.tunerThere = false;
    setup({ layer: 'station', screen: 'TUNER' }, core);
    await waitFor(() => expect(body()).toContain(sheetT('tuner.line.absent-all')));
    // The body says absent before any tuner reply; t is drawn unavailable only once the reply has said so.
    await waitFor(() => expect(screen.getByTestId('action-t').getAttribute('aria-disabled')).toBe('true'));
    key('t');
    expect(screen.queryByTestId('panel-tune')).toBeNull();
    expect(help()).toBe(keyWords('radio-TUNER', 'tune').label + ': ' + sheetT('tuner.absent-why'));
    expect(changed(core)).toEqual([]);
  });

  it('with the tuner absent, r b 1 2 s and t are drawn unavailable with the reason and each says it without a call', async () => {
    const core = new StubCore();
    core.tunerThere = false;
    setup({ layer: 'station', screen: 'TUNER' }, core);
    await waitFor(() => expect(screen.getByTestId('action-r').getAttribute('aria-disabled')).toBe('true'));
    for (const k of ['r', 'b', '1', '2', 's', 't']) {
      const a = screen.getByTestId(`action-${k}`);
      expect(a.getAttribute('aria-disabled'), k).toBe('true');
      expect(a.textContent, k).toContain(`(${sheetT('tuner.absent-why')})`);
      key(k);
      expect(help(), k).toContain(sheetT('tuner.absent-why'));
    }
    // g (read again) and Esc stay live keys.
    expect(screen.getByTestId('action-g').getAttribute('aria-disabled')).toBeNull();
    expect(screen.getByTestId('action-g').textContent).not.toMatch(/absent/);
    expect(screen.queryByTestId('confirm')).toBeNull();
    expect(changed(core)).toEqual([]);
  });

  it('with the tuner there, its keys are live: nothing is drawn unavailable', async () => {
    setup({ layer: 'station', screen: 'TUNER' });
    await screen.findByTestId('tuner-body');
    for (const k of ['r', 'b', '1', '2', 's', 't']) expect(screen.getByTestId(`action-${k}`).getAttribute('aria-disabled'), k).toBeNull();
  });

  it('1 goes to the core flat, as the core reads it; a nested args request is refused as the core refuses it (walk defect 9)', async () => {
    const { core } = setup({ layer: 'station', screen: 'TUNER' });
    await screen.findByTestId('tuner-body');
    key('1');
    await waitFor(() => expect(help()).toBe(sheetT('tuner.done', { what: sheetT('tuner.what.antenna', { port: 1 }) })));
    expect(changed(core)).toEqual([{ cmd: 'tuner_antenna', port: 1 }]);
    expect(core.handle({ cmd: 'tuner_antenna', args: { port: 2 } } as never)).toMatchObject({ ok: false, error: 'request must be one flat JSON object' });
  });

  it('with the TX gate open, t then m asks the protected question with the route', async () => {
    const core = new StubCore();
    core.tuner.txUnlocked = true;
    setup({ layer: 'station', screen: 'TUNER' }, core);
    // t reads the block: wait until one with the TX gate open is drawn, not just the body.
    await waitFor(() => expect(body()).toContain(expectedSheetText('tuner.line.not-blocked')));
    key('t');
    key('m');
    await waitFor(() => expect(screen.getByTestId('confirm').textContent).toContain(sheetT('tuner.tune.line1', { kind: sheetT('tuner.kind.memory') })));
    expect(screen.getByTestId('confirm').textContent).toContain(sheetT('tuner.tune.line4', { modem: 'greybeard-ale 110a 600S via gale-tx' }));
    fireEvent.click(screen.getByTestId('confirm-yes'));
    expect(changed(core)).toEqual([]);
  });

  it('in training, the screen says so and every changing key is refused', async () => {
    const core = new StubCore();
    core.training = true;
    setup({ layer: 'station', screen: 'TUNER' }, core);
    await waitFor(() => expect(body()).toContain(sheetT('tuner.training')));
    expect(body()).toContain(sheetT('tuner.line.relays.training'));
    key('b');
    await waitFor(() => expect(help()).toBe(sheetT('tuner.what-why', { what: sheetT('tuner.what.bypass'), why: sheetT('tuner.training') })));
    key('t');
    expect(help()).toBe(sheetT('tuner.tune.training', { why: sheetT('tuner.training') }));
    expect(screen.queryByTestId('panel-tune')).toBeNull();
    expect(changed(core)).toEqual([]);
  });

  it('keyed: the body says the relays are refused now', async () => {
    const core = new StubCore();
    core.tuner.keyed = true;
    setup({ layer: 'station', screen: 'TUNER' }, core);
    await waitFor(() => expect(body()).toContain(sheetT('tuner.line.relays.keyed', { why: 'simulated: keyed' })));
    key('1');
    await waitFor(() => expect(help()).toBe(sheetT('tuner.what-refused', { what: sheetT('tuner.what.antenna', { port: 1 }), why: 'refused-keyed: simulated: keyed; ant1 refused' })));
  });

  it('a core without the tuner calls: "tuner not available from this core", and only g and Esc', async () => {
    const core = new StubCore();
    core.tunerServed = false;
    setup({ layer: 'station', screen: 'TUNER' }, core);
    await screen.findByTestId('tuner-not-served');
    expect(screen.getByTestId('tuner-not-served').textContent).toBe(sheetT('tuner.not-available'));
    expect(screen.queryByTestId('st-tuner')).toBeNull();
    expect(screen.getByTestId('action-bar').textContent).toBe(`g ${keyWords('radio-TUNER', 'ask-again').label}Esc ${keyWords('radio-TUNER', 'back').label}${keyWords('bar-end', 'main').key} ${keyWords('bar-end', 'main').label}`);
    key('b');
    key('g');
    await waitFor(() => expect(help()).toBe(sheetT('tuner.not-available')));
    expect(changed(core)).toEqual([]);
  });

  it('the tuner\'s socket gone: the core answers, the block is absent, and it says so', async () => {
    const core = new StubCore();
    core.tunerThere = false;
    setup({ layer: 'station', screen: 'TUNER' }, core);
    await waitFor(() => expect(body()).toContain(sheetT('tuner.line.absent', { where: sheetT('tuner.where.no-block') })));
    expect(body()).toContain(sheetT('tuner.line.last-reply', { why: 'tuner: no socket (the tuner daemon is not running)' }));
  });
});
