// Issue #126: MAIN's Received rows name a modem decode on the line (new profile) and open its
// details by click, by Up, Down and Enter, and by double click; the in box's id tag says the same.
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { App } from '../App';
import { StubCore, StubTransport } from '../core/stub';
import { setProfile } from '../sheet';
import type { FrameState } from '../state/frame';
import { forgetRemembered } from './msg/MsgList';
import { heardOf, heardSlots, popupLines, sizeText } from './decode';
import { t } from '../sheet';

afterEach(() => {
  cleanup();
  forgetRemembered();
  setProfile(null);
});

function setup(core: StubCore, initial: Partial<FrameState> = {}) {
  render(<App transport={new StubTransport(core, 0)} initial={{ screen: 'MAIN', ...initial }} />);
}
const key = (k: string) => fireEvent.keyDown(window, { key: k });

describe('the decode line and details words', () => {
  it('reads a core heard block, and shows nothing it does not have', () => {
    expect(heardOf({ heard: { waveform: '110A', mode: '600S', channel: 'PRAC-A', radio: 'ft897d', bytes: 23, text: false } }))
      .toEqual({ waveform: '110A', mode: '600S', channel: 'PRAC-A', radio: 'ft897d', bytes: 23, text: false });
    expect(heardOf({})).toBeNull();
    expect(sizeText(1)).toBe('1 byte');
    expect(sizeText(23)).toBe('23 bytes');
    const h = heardOf({ heard: { waveform: '', mode: '', channel: 'PRAC-A', radio: '', bytes: -1, text: true } })!;
    expect(heardSlots(h)).toMatchObject({ waveform: '?', channel: 'PRAC-A', size: '?' });
    const lines = popupLines('DEC-1', h, '', '?').map((l) => l.text);
    expect(lines).toContain('Modem: ?');
    expect(lines).toContain('Radio: ?');
  });
  it('a frequency in a label is never shown', () => {
    expect(heardOf({ heard: { waveform: '110A', channel: '14.1 MHz', bytes: 1 } })!.channel).not.toMatch(/14\.1/);
  });
});

describe('MAIN, Received (new profile)', () => {
  it('names a decode: time, waveform, channel label, size, no content check', async () => {
    const core = new StubCore();
    core.practiceDecodes();
    setup(core);
    const line = await screen.findByTestId('main-received-heard');
    expect(line.textContent).toMatch(/^\d\d:\d\dZ {2}110A {2}PRAC-A {2}50 bytes, no content check$/);
    expect(screen.getByTestId('main-received').textContent).not.toMatch(/MODEM|modem decode/);
  });

  it('click picks a row; Down and Up move the pick; Enter opens the details, Esc closes them', async () => {
    const core = new StubCore();
    core.practiceDecodes();
    setup(core);
    await screen.findByTestId('main-received-heard');
    const rows = () => screen.getByTestId('main-received').querySelectorAll('[data-id]');
    expect([...rows()].every((r) => r.getAttribute('data-selected') === 'false')).toBe(true);
    key('ArrowDown');
    expect(rows()[0].getAttribute('data-selected')).toBe('true');
    key('ArrowDown');
    expect(rows()[1].getAttribute('data-selected')).toBe('true');
    key('ArrowUp');
    expect(rows()[0].getAttribute('data-selected')).toBe('true');
    fireEvent.click(rows()[2]);
    expect(rows()[2].getAttribute('data-selected')).toBe('true');
    expect(screen.queryByTestId('main-decode')).toBeNull();
    // The decode's row: Enter opens its details.
    const dec = [...rows()].find((r) => r.getAttribute('data-id') === 'DEC-0a1b2c3d4e5f')!;
    fireEvent.click(dec);
    key('Enter');
    const pop = await screen.findByTestId('main-decode');
    const text = (id: string) => within(pop).getByTestId(`main-decode-${id}`).textContent;
    expect(text('title')).toBe('Modem decode DEC-0a1b2c3d4e5f');
    expect(text('modem')).toBe('Modem: 110A, mode 600S');
    expect(text('channel')).toBe('Channel: PRAC-A');
    expect(text('radio')).toBe('Radio: ft897d');
    expect(text('content')).toBe('Content: bytes that are not text, 50 bytes');
    expect(text('check')).toMatch(/no content check/i);
    expect(text('time')).toMatch(/^Heard: \d{4}-\d\d-\d\d \d\d:\d\dZ$/);
    expect(pop.textContent).not.toMatch(/\d+\.\d+ ?(MHz|kHz)/i);
    // Esc closes them, and a second Esc is not taken as a screen change.
    key('Escape');
    await waitFor(() => expect(screen.queryByTestId('main-decode')).toBeNull());
    expect(screen.getByTestId('screen-MAIN')).toBeTruthy();
  });

  it('double click opens the details, and Enter in them opens the decode in MSG-VIEW', async () => {
    const core = new StubCore();
    core.practiceDecodes();
    setup(core);
    await screen.findByTestId('main-received-heard');
    const dec = [...screen.getByTestId('main-received').querySelectorAll('[data-id]')].find((r) => r.getAttribute('data-id') === 'DEC-0a1b2c3d4e5f')!;
    fireEvent.doubleClick(dec);
    await screen.findByTestId('main-decode');
    // While the details are open the screen's letter keys do nothing.
    key('c');
    expect(screen.getByTestId('main-decode')).toBeTruthy();
    key('Enter');
    await screen.findByTestId('screen-MSG-VIEW');
  });

  it('the Open button opens MSG-VIEW and Close closes the details', async () => {
    const core = new StubCore();
    core.practiceDecodes();
    setup(core);
    await screen.findByTestId('main-received-heard');
    const dec = [...screen.getByTestId('main-received').querySelectorAll('[data-id]')].find((r) => r.getAttribute('data-id') === 'DEC-0a1b2c3d4e5f')!;
    fireEvent.doubleClick(dec);
    fireEvent.click(await screen.findByTestId('main-decode-close'));
    expect(screen.queryByTestId('main-decode')).toBeNull();
    fireEvent.doubleClick(dec);
    fireEvent.click(await screen.findByTestId('main-decode-view'));
    await screen.findByTestId('screen-MSG-VIEW');
  });
});

describe('the in box id tag', () => {
  it('names the waveform, channel label and size', async () => {
    const core = new StubCore();
    core.practiceDecodes();
    setup(core, { screen: 'MSG-INBOX' });
    const row = await screen.findByTestId('inbox-row-0');
    expect(within(row).getByTestId('decode-tag').textContent).toBe('110A · PRAC-A · 50 bytes, no content check');
  });
});

describe('classic keeps its own line', () => {
  it('the Received line and the id tag are today\'s, with the details still reachable', async () => {
    setProfile('classic');
    const core = new StubCore();
    core.settings.op.op['screen-profile'] = 'classic:en';
    core.practiceDecodes();
    setup(core);
    const chip = await screen.findByTestId('main-received-chip');
    expect(screen.getByTestId('main-received').textContent).toMatch(/MODEM/);
    expect(screen.queryByTestId('main-received-heard')).toBeNull();
    expect(chip.textContent).toBe(t('main-received-nocheck', { id: 'DEC-0a1b2c3d4e5f' }));
    fireEvent.click(chip);
    await screen.findByTestId('screen-MSG-VIEW');
  });
});
