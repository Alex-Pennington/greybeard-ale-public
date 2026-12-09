// TRAINING (W4) in the App against the stub core: entered and left only from the Station layer,
// behind one question; TRAINING in the title bar on every screen while it is on, driven by the
// replies; and when it flips, every open screen reads again from the store now in use (the BBS
// screens too), MSG-VIEW goes back to the in box, and a question asked on the old store closes.
// jsdom events are untrusted, so a question opens here and is never answered: the yes is proven
// in acts.test.ts and the Playwright walks.
import { screenDef } from '../../screens';
import { t as expectedSheetText } from '../../sheet';
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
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
const key = (k: string, extra: Partial<KeyboardEventInit> = {}) => fireEvent.keyDown(window, { key: k, ...extra });
const id = () => screen.getByTestId('screen-id').textContent;
const help = () => screen.getByTestId('help-line').textContent;
const flip = async (core: StubCore, on: boolean) => {
  // Another session (or gale-term) turns training on or off: the frame learns it from the next reply.
  act(() => void core.handle({ cmd: 'training', on: on ? 'Y' : 'N' }));
  await waitFor(() => expect(screen.queryByTestId('training') !== null).toBe(on), { timeout: 3000 });
};

describe('walk defect 11: the strip in training', () => {
  it('says the scanner is not read in training, never NOT ANSWERING, and back to the scanner after', async () => {
    const core = new StubCore();
    core.radio.practice();
    setup({}, core);
    await waitFor(() => expect(screen.getByTestId('st-scanner').textContent).toBe('scanning'));
    await flip(core, true);
    await waitFor(() => expect(screen.getByTestId('st-scanner').textContent).toBe(sheetT('strip.scanner-training')));
    expect(screen.getByTestId('status-strip').textContent).not.toMatch(/NOT ANSWERING/);
    await flip(core, false);
    await waitFor(() => expect(screen.getByTestId('st-scanner').textContent).toBe('scanning'));
  });
});

describe('TRAINING is a Station screen', () => {
  it('t opens it only after F8; t there asks, and nothing changes before the yes', async () => {
    const { core } = setup();
    key('t');
    expect(id()).toBe('MAIN');
    expect(help()).toBe(sheetT('note.station-only', { what: screenDef('TRAINING').label }));
    key('F8');
    key('t');
    expect(id()).toBe('TRAINING');
    await waitFor(() => expect(screen.getByTestId('training-on').textContent).toBe(sheetT('training-on.off')));
    expect(screen.getByTestId('training-real').textContent).toBe(sheetT('training-real.counts', {
      received: 3, waiting: 0, key: '', unacked: 0, again: '', emcon: '',
    }) + sheetT('training-real.leaves'));
    key('t');
    const q = await screen.findByTestId('confirm');
    expect(q.textContent).toContain(sheetT('training-ask.on.ask'));
    fireEvent.keyDown(q, { key: 'y' }); // untrusted: nothing
    expect(core.training).toBe(false);
    expect(core.calls.filter((c) => c.cmd === 'training')).toEqual([]);
  });
  it('R asks to start the practice over, and says it turns training on', async () => {
    setup({ layer: 'station', screen: 'TRAINING' });
    await screen.findByTestId('training-state');
    key('R');
    const q = await screen.findByTestId('confirm');
    expect(q.textContent).toContain(expectedSheetText('training-reload.ask'));
    expect(q.textContent).toContain(sheetT('training-reload.l3'));
  });
  it('in the Operate layer there is no way in or out', async () => {
    setup({ layer: 'operate', screen: 'MAIN' });
    expect(screen.queryByTestId('action-t')).toBeNull();
    expect(screen.queryByTestId('rail-TRAINING')).toBeNull();
  });
});

describe('the TRAINING banner follows the replies', () => {
  it('shows in the title bar on every screen while training is on, and goes when it goes off', async () => {
    const { core } = setup({ layer: 'station' });
    expect(screen.queryByTestId('training')).toBeNull();
    await flip(core, true);
    expect(screen.getByTestId('training-band').textContent).toContain(sheetT('band.training'));
    for (const k of ['m', 'F5', 'F2', 'F8']) {
      key('Escape');
      key(k);
      expect(screen.getByTestId('training').textContent).toBe('TRAINING');
    }
    await flip(core, false);
    expect(screen.queryByTestId('training-band')).toBeNull();
  });
});

describe('when training flips, every open screen reads again from the store now in use', () => {
  it('the in box shows the practice traffic, then the station\'s own again', async () => {
    const { core } = setup({ screen: 'MSG-INBOX' });
    await waitFor(() => expect(screen.getByTestId('inbox-row-0').textContent).toContain('AAM493'));
    await flip(core, true);
    await waitFor(() => expect(screen.getByTestId('inbox-row-0').textContent).toContain('TRAIN-NCS'));
    await flip(core, false);
    await waitFor(() => expect(screen.getByTestId('inbox-row-0').textContent).toContain('AAM493'));
  });
  it('MSG-VIEW goes back to the in box: its message is in the other store', async () => {
    const { core } = setup({ screen: 'MSG-INBOX' });
    await screen.findByTestId('inbox-row-0');
    key('ArrowDown');
    key('Enter');
    await screen.findByTestId('view-head');
    expect(id()).toBe('MSG-VIEW');
    await flip(core, true);
    expect(id()).toBe('MSG-INBOX');
    await waitFor(() => expect(screen.getByTestId('inbox-row-0').textContent).toContain('TRAIN-NCS'));
  });
  it('BBS-SETUP reads the practice store\'s settings', async () => {
    const core = new StubCore();
    core.bbs.purge_days = 45;
    setup({ layer: 'station', screen: 'BBS-SETUP' }, core);
    await waitFor(() => expect(screen.getByTestId('bbs-val-purge_days').textContent).toBe('45'));
    await flip(core, true);
    await waitFor(() => expect(screen.getByTestId('bbs-val-purge_days').textContent).toBe('30'));
    await flip(core, false);
    await waitFor(() => expect(screen.getByTestId('bbs-val-purge_days').textContent).toBe('45'));
  });
  it('a question asked on the old store is closed, and says why', async () => {
    const { core } = setup({ layer: 'station', screen: 'TRAINING' });
    await screen.findByTestId('training-state');
    key('t');
    await screen.findByTestId('confirm');
    await flip(core, true);
    await waitFor(() => expect(screen.queryByTestId('confirm')).toBeNull());
    expect(help()).toBe(sheetT('confirm.closed-training-on'));
  });
  it('a draft open in Compose is dropped', async () => {
    const { core } = setup({ screen: 'MSG-COMPOSE', draft: { to: 'AAM492', subject: 'PRACTICE DRAFT' } });
    await waitFor(() => expect((screen.getByTestId('f-subject') as HTMLInputElement).value).toBe('PRACTICE DRAFT'));
    await flip(core, true);
    await waitFor(() => expect((screen.getByTestId('f-subject') as HTMLInputElement).value).toBe(''));
  });
});
