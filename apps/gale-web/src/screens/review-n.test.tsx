// W1 review, non-blocking points N4, N5, N6 and N9, rendered against the stub.
import { t as expectedSheetText } from '../sheet';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { openMore } from './compose/test-more';
import { App } from '../App';
import { StubCore, StubTransport } from '../core/stub';
import { frameReducer, initialFrame, type FrameState } from '../state/frame';
import { forgetRemembered } from './msg/MsgList';

afterEach(() => {
  cleanup();
  forgetRemembered();
});

function setup(initial: Partial<FrameState>, core = new StubCore()) {
  const t = new StubTransport(core, 0);
  render(<App transport={t} initial={initial} />);
  return { core, t };
}
const key = (k: string, extra: Partial<KeyboardEventInit> = {}) => fireEvent.keyDown(window, { key: k, ...extra });

describe('N4: send again says which text goes', () => {
  it('with a corrected copy, the panel and the question say the corrected copy is sent', async () => {
    const core = new StubCore();
    core.inbox[0].corrected = true;
    core.inbox[0].corrected_text = 'PRACTICE FIX';
    setup({ screen: 'MSG-VIEW', msg: 'AAM493-7' }, core);
    await screen.findByTestId('view-head');
    await waitFor(() => expect(screen.getByTestId('station').textContent).toBe('AAM491'));
    key('a');
    expect((await screen.findByTestId('tx-sends')).textContent).toBe(expectedSheetText('view-sends.corrected'));
    fireEvent.keyDown(screen.getByTestId('f-tx-to'), { key: 'Enter', ctrlKey: true });
    expect((await screen.findByTestId('confirm')).textContent).toContain(expectedSheetText('view-sends.corrected'));
  });
  it('without one, it says the message as received', async () => {
    setup({ screen: 'MSG-VIEW', msg: 'AAM493-7' });
    await screen.findByTestId('view-head');
    key('a');
    expect((await screen.findByTestId('tx-sends')).textContent).toBe(expectedSheetText('view-sends.received'));
  });
});

describe('N5: Enter in the tag box goes through the frame\'s checks', () => {
  it('with the core down, Enter sets nothing and says why', async () => {
    const { core, t } = setup({ screen: 'MSG-VIEW', msg: 'AAM493-7' });
    await screen.findByTestId('view-head');
    key('t');
    const box = await screen.findByTestId('f-tag');
    fireEvent.change(box, { target: { value: 'PRACTICE TAG' } });
    t.setDown(true);
    fireEvent.keyDown(box, { key: 'Enter' });
    await waitFor(() => expect(screen.getByTestId('help-line').textContent).toMatch(/core is down/));
    expect(core.calls.filter((c) => c.cmd === 'tag')).toHaveLength(0);
  });
});

describe('N6: the fingerprint stays on screen after first start, and can be reached again', () => {
  it('when setup ends with a first start done, the frame lands on STATION, not MAIN', () => {
    let s = frameReducer({ ...initialFrame, setup: true, screen: 'first-run' }, { type: 'firstStart', done: { call: 'AAM497', fingerprint: 'AB12', next: 'Send your card.' } });
    s = frameReducer(s, { type: 'setup', on: false });
    expect(s.screen).toBe('STATION');
    expect(frameReducer({ ...initialFrame, setup: true, screen: 'first-run' }, { type: 'setup', on: false }).screen).toBe('MAIN');
  });
  it('STATION after first start: call and fingerprint until Enter; then MAIN, and i brings it back', async () => {
    setup({ screen: 'STATION', firstStart: { call: 'AAM491', fingerprint: 'PRAC TICE FING ERPR', next: 'Station AAM491 is starting.' } });
    expect((await screen.findByTestId('station-fresh')).textContent).toContain('AAM491');
    await waitFor(() => expect(screen.getByTestId('station-fingerprint').textContent).toBe('PRAC TICE FING ERPR'));
    expect(screen.getByTestId('station-next').textContent).toContain('Station AAM491 is starting.');
    expect(document.body.textContent).not.toContain('PNA STATION CARD');
    key('q'); // q is start from anywhere; the screen stays until Enter
    await waitFor(() => expect(screen.getByTestId('screen-id').textContent).toBe('MAIN'));
    key('i');
    await screen.findByTestId('station-fingerprint');
    expect(screen.queryByTestId('station-fresh')).not.toBeNull();
    key('Enter');
    await waitFor(() => expect(screen.getByTestId('screen-id').textContent).toBe('MAIN'));
    key('i');
    await waitFor(() => expect(screen.getByTestId('station-fingerprint').textContent).toBe('PRAC TICE FING ERPR'));
    expect(screen.queryByTestId('station-fresh')).toBeNull();
  });
});

describe('N9: Compose\'s Key line comes from the template', () => {
  it('a template with a key field shows its name (a secret one "set, not shown"); without one, a plain signed message', async () => {
    const core = new StubCore();
    const base = core.formFields.bind(core);
    core.formFields = () => [...base(), { key: 'key', label: 'Key name', kind: 'key', required: false, default: 'PRACTICE-NET', hint: '', example: '' }] as ReturnType<StubCore['formFields']>;
    setup({ screen: 'MSG-COMPOSE' }, core);
    await openMore();
    expect(screen.getByTestId('shown').textContent).toContain('PRACTICE-NET');
    expect(screen.queryByTestId('shown-key')).not.toBeNull(); // the template's own row (shown-key from its key)
    for (const [k, v] of [['f-to_station', 'AAM492'], ['f-subject', 'S'], ['f-text', 'T']]) fireEvent.change(screen.getByTestId(k), { target: { value: v } });
    fireEvent.keyDown(screen.getByTestId('f-text'), { key: 'Enter', ctrlKey: true });
    expect((await screen.findByTestId('confirm')).textContent).toContain('Key: PRACTICE-NET (Key name)');
  });
  it('the real GENADMIN_SIMPLE has none: a plain message, signed by this station', async () => {
    setup({ screen: 'MSG-COMPOSE' });
    await screen.findByTestId('shown-routing');
    for (const [k, v] of [['f-to_station', 'AAM492'], ['f-subject', 'S'], ['f-text', 'T']]) fireEvent.change(screen.getByTestId(k), { target: { value: v } });
    fireEvent.keyDown(screen.getByTestId('f-text'), { key: 'Enter', ctrlKey: true });
    expect((await screen.findByTestId('confirm')).textContent).toContain(expectedSheetText('compose-key-plain'));
  });
});
