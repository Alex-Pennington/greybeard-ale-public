// TUNER (W3) rendered against the stub core and its stub tuner, by keys and mouse. A Station
// screen (spec section 8). jsdom events are untrusted, so a question opens here and is never
// answered: the yes is proven in tuner.test.ts and the Playwright walk.
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { App } from '../../App';
import { StubCore, StubTransport } from '../../core/stub';
import type { FrameState } from '../../state/frame';
import { forgetRemembered } from '../msg/MsgList';
import { t as sheetT } from '../../sheet';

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
    expect(help()).toBe("The relays held for the channel the radio is on (no RF). gale-web never holds the value for that channel, so it recalls nothing and says why, naming the transmit radio and its label when the core gives them.");
    expect(help()).not.toMatch(/does not know/);
  });

  it('l only after F8; the rail opens it; the status strip names the tuner', async () => {
    setup();
    key('l');
    expect(help()).toMatch(/under Station setup: press F8 first/);
    key('F8');
    key('l');
    expect(screen.getByTestId('screen-id').textContent).toBe('TUNER');
    await waitFor(() => expect(screen.getByTestId('st-tuner').textContent).toBe('tuner ready, TX locked'));
    key('Escape');
    fireEvent.click(screen.getByTestId('rail-TUNER'));
    expect(screen.getByTestId('screen-id').textContent).toBe('TUNER');
  });

  it('draws the block from the core\'s status: relays, meter, last tune, why tuning is blocked', async () => {
    setup({ layer: 'station', screen: 'TUNER' });
    await waitFor(() => expect(body()).toMatch(/Tuner {4}present, port ok {2}version 1 2 \(raw\)/));
    expect(body()).toMatch(/Relays {3}L - {3}C - {3}Hi\/Lo - {3}antenna - {3}bypass - {3}\(as sent; no read-back\)/);
    expect(body()).toMatch(/Tune {5}last: none since the daemon started/);
    expect(body()).toMatch(/Tuning blocked\s*TX locked: TX is locked: transmit is pinned to gale-tx\/WAV, and a tune is a transmit/);
    expect(body()).toMatch(/allowed now: not keyed \(simulated: not keyed\)/);
    expect(body()).not.toMatch(/Hz|freq/i);
  });

  it('b, 1 and 2 act at once; the screen shows the relays as sent', async () => {
    const { core } = setup({ layer: 'station', screen: 'TUNER' });
    await screen.findByTestId('tuner-body');
    key('2');
    await waitFor(() => expect(help()).toBe('antenna 2: done'));
    key('b');
    await waitFor(() => expect(help()).toBe('bypass: done'));
    await waitFor(() => expect(body()).toMatch(/antenna 2 {3}bypass yes/));
    expect(changed(core)).toEqual([{ cmd: 'tuner_antenna', port: 2 }, { cmd: 'tuner_bypass' }]);
    expect(screen.queryByTestId('confirm')).toBeNull();
  });

  it('s asks; t says at once that tuning is blocked while TX is locked, with no chooser (walk defect 8); nothing goes', async () => {
    const { core } = setup({ layer: 'station', screen: 'TUNER' });
    await screen.findByTestId('tuner-body');
    key('s');
    await waitFor(() => expect(screen.getByTestId('confirm').textContent).toMatch(/Store them\?/));
    fireEvent.keyDown(screen.getByTestId('confirm'), { key: 'y' }); // untrusted
    fireEvent.keyDown(screen.getByTestId('confirm'), { key: 'n' });
    await waitFor(() => expect(screen.queryByTestId('confirm')).toBeNull());
    key('t');
    expect(screen.queryByTestId('panel-tune')).toBeNull();
    expect(help()).toBe('tune: tuning blocked: TX locked: TX is locked: transmit is pinned to gale-tx/WAV, and a tune is a transmit');
    expect(screen.queryByTestId('confirm')).toBeNull();
    expect(changed(core)).toEqual([]);
  });

  it('t with the tuner absent says so at once (walk defect 8)', async () => {
    const core = new StubCore();
    core.tunerThere = false;
    setup({ layer: 'station', screen: 'TUNER' }, core);
    await waitFor(() => expect(body()).toMatch(/Tuning blocked\s*tuner absent/));
    // The body says absent before any tuner reply; t is drawn unavailable only once the reply has said so.
    await waitFor(() => expect(screen.getByTestId('action-t').getAttribute('aria-disabled')).toBe('true'));
    key('t');
    expect(screen.queryByTestId('panel-tune')).toBeNull();
    expect(help()).toBe('Tune (a transmit): tuner absent');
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
      expect(a.textContent, k).toMatch(/\(tuner absent\)/);
      key(k);
      expect(help(), k).toMatch(/: tuner absent$/);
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
    await waitFor(() => expect(help()).toBe('antenna 1: done'));
    expect(changed(core)).toEqual([{ cmd: 'tuner_antenna', port: 1 }]);
    expect(core.handle({ cmd: 'tuner_antenna', args: { port: 2 } } as never)).toMatchObject({ ok: false, error: 'request must be one flat JSON object' });
  });

  it('with the TX gate open, t then m asks the protected question with the route', async () => {
    const core = new StubCore();
    core.tuner.txUnlocked = true;
    setup({ layer: 'station', screen: 'TUNER' }, core);
    // t reads the block: wait until one with the TX gate open is drawn, not just the body.
    await waitFor(() => expect(body()).toMatch(/not blocked by the tuner/));
    key('t');
    key('m');
    await waitFor(() => expect(screen.getByTestId('confirm').textContent).toMatch(/A memory tune puts RF on the antenna: it is a transmit\./));
    expect(screen.getByTestId('confirm').textContent).toMatch(/Route: greybeard-ale 110a 600S via gale-tx, pinned by the core\./);
    fireEvent.click(screen.getByTestId('confirm-yes'));
    expect(changed(core)).toEqual([]);
  });

  it('in training, the screen says so and every changing key is refused', async () => {
    const core = new StubCore();
    core.training = true;
    setup({ layer: 'station', screen: 'TUNER' }, core);
    await waitFor(() => expect(body()).toContain(sheetT('tuner.training')));
    expect(body()).toMatch(new RegExp(`Relays \\(r b 1 2\\)\\s*${sheetT('tuner.line.relays.training').trim().replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}`));
    key('b');
    await waitFor(() => expect(help()?.startsWith(`bypass: ${sheetT('tuner.training')}`)).toBe(true));
    key('t');
    expect(help()?.startsWith(`tune: ${sheetT('tuner.training')}`)).toBe(true);
    expect(screen.queryByTestId('panel-tune')).toBeNull();
    expect(changed(core)).toEqual([]);
  });

  it('keyed: the body says the relays are refused now', async () => {
    const core = new StubCore();
    core.tuner.keyed = true;
    setup({ layer: 'station', screen: 'TUNER' }, core);
    await waitFor(() => expect(body()).toMatch(/refused now: keyed: simulated: keyed/));
    key('1');
    await waitFor(() => expect(help()).toBe('antenna 1 refused: refused-keyed: simulated: keyed; ant1 refused'));
  });

  it('a core without the tuner calls: "tuner not available from this core", and only g and Esc', async () => {
    const core = new StubCore();
    core.tunerServed = false;
    setup({ layer: 'station', screen: 'TUNER' }, core);
    await screen.findByTestId('tuner-not-served');
    expect(screen.getByTestId('tuner-not-served').textContent).toBe('tuner not available from this core');
    expect(screen.queryByTestId('st-tuner')).toBeNull();
    expect(screen.getByTestId('action-bar').textContent).toBe('g Ask againEsc Back');
    key('b');
    key('g');
    await waitFor(() => expect(help()).toBe('tuner not available from this core'));
    expect(changed(core)).toEqual([]);
  });

  it('the tuner\'s socket gone: the core answers, the block is absent, and it says so', async () => {
    const core = new StubCore();
    core.tunerThere = false;
    setup({ layer: 'station', screen: 'TUNER' }, core);
    await waitFor(() => expect(body()).toMatch(/Tuner {4}absent: no tuner block in the core's status \(the tuner's socket is not there\)/));
    expect(body()).toMatch(/last reply: tuner: no socket/);
  });
});
