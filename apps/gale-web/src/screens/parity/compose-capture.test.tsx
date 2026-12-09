// B, Compose's template picker and precedence choice (gale_term.py:2099, 2177-2180), each checked
// by compose_check; and CAPTURES playback (A and S, gale_term.py:1964) against the stub's
// capture_audio, the core ask, with a stand-in for the browser's Web Audio.
import { fmt, t as expectedSheetText } from '../../sheet';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { App } from '../../App';
import { StubCore, StubTransport } from '../../core/stub';
import { CHANGING, PARITY_CHANGES, PARITY_READS, READ_ONLY } from '../../core/calls';
import type { FrameState } from '../../state/frame';
import { forgetRemembered } from '../msg/MsgList';
import { templateChoices } from '../Compose';
import { decodePcm, notServedAudio } from '../radio/player';
import { captureRows, usableId } from '../radio/Captures';

const realAudio = globalThis.AudioContext;
afterEach(() => {
  cleanup();
  forgetRemembered();
  (globalThis as { AudioContext?: unknown }).AudioContext = realAudio;
});

function setup(initial: Partial<FrameState> = {}, core = new StubCore()) {
  const t = new StubTransport(core, 0);
  render(<App transport={t} initial={{ screen: 'MAIN', ...initial }} />);
  return { core, t };
}
const key = (k: string, extra: Partial<KeyboardEventInit> = {}) => fireEvent.keyDown(window, { key: k, ...extra });
const help = () => screen.getByTestId('help-line').textContent;

describe('Compose: the template and the precedence (B)', () => {
  it('lists compose_templates, and a template whose procedure is not offered says why', () => {
    expect(templateChoices({
      procedures: [{ id: 'P1', available: true }, { id: 'P2', available: false, why_not: 'no key for today' }],
      templates: [{ id: 'A', title: 'Ay', procedure: 'P1', prec: 'R' }, { id: 'B', title: 'Bee', procedure: 'P2', prec: 'P' }],
    })).toEqual([
      { id: 'A', title: 'Ay', prec: 'R', available: true, why: '', procedure: 'P1' },
      { id: 'B', title: 'Bee', prec: 'P', available: false, why: 'no key for today', procedure: 'P2' },
    ]);
  });
  it('a new template reads its form; a precedence change goes in compose_check and the send', async () => {
    const { core } = setup({ screen: 'MSG-COMPOSE' });
    await screen.findByTestId('shown-prec');
    await waitFor(() => expect(screen.getByTestId('f-template').querySelectorAll('option').length).toBe(4));
    fireEvent.change(screen.getByTestId('f-to_station'), { target: { value: 'AAM492' } });
    fireEvent.change(screen.getByTestId('f-prec'), { target: { value: 'P' } });
    await waitFor(() => expect(core.calls.filter((c) => c.cmd === 'compose_check').at(-1)).toMatchObject({ prec: 'P', template: 'GENADMIN_SIMPLE' }));
    expect(screen.getByTestId('shown-prec').textContent).toMatch(/Priority \(PRECEDENCE P\)/);
    fireEvent.change(screen.getByTestId('f-template'), { target: { value: 'FREE_FORM' } });
    await waitFor(() => expect(core.calls.filter((c) => c.cmd === 'compose_form').at(-1)).toMatchObject({ template: 'FREE_FORM' }));
    await waitFor(() => expect(core.calls.filter((c) => c.cmd === 'compose_check').at(-1)).toMatchObject({ template: 'FREE_FORM' }));
    // The guide's message-type page follows the pick.
    key('F1');
    await waitFor(() => expect(screen.getByText(/This message type \(TYPE-FREE_FORM\)/)).toBeTruthy());
    expect(core.calls.filter((c) => (CHANGING as readonly string[]).includes(c.cmd))).toEqual([]);
  });
  it('N12: no template or precedence change while a question is open', async () => {
    setup({ screen: 'MSG-COMPOSE' });
    await screen.findByTestId('shown-prec');
    fireEvent.change(screen.getByTestId('f-to_station'), { target: { value: 'AAM492' } });
    fireEvent.change(screen.getByTestId('f-subject'), { target: { value: 'S' } });
    fireEvent.change(screen.getByTestId('f-text'), { target: { value: 'T' } });
    key('Enter', { ctrlKey: true });
    await screen.findByTestId('confirm');
    expect((screen.getByTestId('f-prec') as HTMLSelectElement).disabled).toBe(true);
    expect((screen.getByTestId('f-template') as HTMLSelectElement).disabled).toBe(true);
    fireEvent.change(screen.getByTestId('f-prec'), { target: { value: 'Z' } });
    expect(screen.getByTestId('shown-prec').textContent).toMatch(/Routine \(PRECEDENCE R\)/);
  });
  it('Alt+T and Alt+P go to the two choices', async () => {
    setup({ screen: 'MSG-COMPOSE' });
    await screen.findByTestId('shown-prec');
    key('t', { altKey: true });
    expect(document.activeElement?.getAttribute('data-testid')).toBe('f-template');
    key('p', { altKey: true });
    expect(document.activeElement?.getAttribute('data-testid')).toBe('f-prec');
  });
});

/** Web Audio, as much as the player uses, recording what was played. */
class FakeAudio {
  static played: number[] = [];
  currentTime = 0;
  destination = {};
  resume() { return Promise.resolve(); }
  close() { return Promise.resolve(); }
  createBuffer(_ch: number, frames: number) {
    const data = new Float32Array(frames);
    return { getChannelData: () => data, length: frames };
  }
  createBufferSource() {
    return { buffer: null as { length: number } | null, connect() {}, disconnect() {}, start() { FakeAudio.played.push(this.buffer!.length); }, stop() {} };
  }
}

describe('CAPTURES playback (the core ask; stub only)', () => {
  it('decodes 16-bit PCM; an unknown call is "not served by this core"', () => {
    const pcm = decodePcm({ ok: true, rate: 8000, channels: 1, pcm: btoa(String.fromCharCode(0x01, 0x00, 0xff, 0xff)), done: true });
    expect(typeof pcm === 'string' ? pcm : [...pcm.samples]).toEqual([1, -1]);
    expect(decodePcm({ ok: false, error: 'unknown cmd capture_audio' })).toBe(notServedAudio());
    expect(usableId('c0123456789abcdef')).toBe(true);
    expect(usableId('c0123456789abcdeg')).toBe(false);
    expect(decodePcm({ ok: true, rate: 3, pcm: '' })).toMatch(/no usable sound/);
  });
  it('a row takes the core\'s opaque id only; a name-like id is never used, and the name never kept', () => {
    const rows = captureRows({ captures: [{ id: 'cap1', name: '20261125T182647Z_X' }, { id: '7074kHz.wav', name: 'x' }, { name: 'y' }] });
    expect(rows.map((r) => r.audio)).toEqual(['cap1', null, null]);
    expect(JSON.stringify(rows)).not.toMatch(/20261125T182647Z_X|kHz/);
  });
  it('A plays the picked recording in chunks on the box\'s speakers; S stops; nothing changes', async () => {
    (globalThis as { AudioContext?: unknown }).AudioContext = FakeAudio;
    FakeAudio.played = [];
    const { core } = setup({ layer: 'station', screen: 'CAPTURES' });
    await screen.findByTestId('captures-list-row-0');
    key('A');
    expect(help()).toBe(expectedSheetText('captures.pick'));
    key('ArrowDown');
    key('A');
    expect(help()).toMatch(/still being written/);
    key('ArrowDown');
    key('A');
    await waitFor(() => expect(core.calls.filter((c) => c.cmd === 'capture_audio')).toHaveLength(1));
    expect(core.calls.find((c) => c.cmd === 'capture_audio')).toEqual({ cmd: 'capture_audio', id: 'cap1', from_s: 0, max_s: 30 });
    await waitFor(() => expect(FakeAudio.played).toEqual([240000]));
    expect(screen.getByTestId('captures-playing').textContent).toMatch(/on this box's speakers/);
    key('t');
    expect(screen.queryByTestId('captures-playing')).toBeNull();
    expect(core.calls.filter((c) => (CHANGING as readonly string[]).includes(c.cmd))).toEqual([]);
  });
  it('RX LOG: A plays the recording from where the burst is (burst_start_s), not from 0 (4477ef6)', async () => {
    (globalThis as { AudioContext?: unknown }).AudioContext = FakeAudio;
    FakeAudio.played = [];
    const { core } = setup({ layer: 'station', screen: 'RX-LOG' });
    await waitFor(() => expect(screen.getAllByTestId(/^rxlog-list-row-/).length).toBe(11));
    key('ArrowDown');
    key('ArrowDown');
    key('ArrowDown');
    key('Enter');
    await waitFor(() => expect(screen.getByTestId('rxlog-burst-capture').textContent).toContain(expectedSheetText('rxlog-burst-capture.burst-to', {
      start: fmt('rxlog-sec', { n: 8 }), end: fmt('rxlog-sec', { n: 9 }),
    })));
    key('A');
    await waitFor(() => expect(core.calls.filter((c) => c.cmd === 'capture_audio')).toHaveLength(1));
    expect(core.calls.find((c) => c.cmd === 'capture_audio')).toEqual({ cmd: 'capture_audio', id: 'cap1', from_s: 8, max_s: 30 });
    // The reply carries the 22 s that are left of the 30 s recording: 8 kHz mono.
    await waitFor(() => expect(FakeAudio.played).toEqual([176000]));
  });
  it('a burst with no place in its recording (null burst_start_s) plays from 0', async () => {
    (globalThis as { AudioContext?: unknown }).AudioContext = FakeAudio;
    FakeAudio.played = [];
    const core = new StubCore();
    core.rx.places = {};
    setup({ layer: 'station', screen: 'RX-LOG' }, core);
    await waitFor(() => expect(screen.getAllByTestId(/^rxlog-list-row-/).length).toBe(11));
    key('ArrowDown');
    key('ArrowDown');
    key('ArrowDown');
    key('Enter');
    await waitFor(() => expect(screen.getByTestId('rxlog-burst-capture').textContent).toContain(expectedSheetText('rxlog-burst-capture.channel', { channel: 'PRAC-A' })));
    key('A');
    await waitFor(() => expect(core.calls.filter((c) => c.cmd === 'capture_audio')).toHaveLength(1));
    expect(core.calls.find((c) => c.cmd === 'capture_audio')).toMatchObject({ id: 'cap1', from_s: 0 });
  });
  it('A steps forward by the seconds a reply carries, not by 30', async () => {
    (globalThis as { AudioContext?: unknown }).AudioContext = FakeAudio;
    FakeAudio.played = [];
    const core = new StubCore();
    core.radio.audioCapS = 12;
    setup({ layer: 'station', screen: 'CAPTURES' }, core);
    await screen.findByTestId('captures-list-row-0');
    key('ArrowDown');
    key('ArrowDown');
    key('A');
    await waitFor(() => expect(core.calls.filter((c) => c.cmd === 'capture_audio').length).toBeGreaterThan(1));
    const asked = core.calls.filter((c) => c.cmd === 'capture_audio');
    expect(asked[0]).toMatchObject({ from_s: 0, max_s: 30 });
    expect(asked[1]).toMatchObject({ from_s: 12, max_s: 30 });
  });
  it('a core with no capture id (0fb6c5b) says so and asks nothing', async () => {
    (globalThis as { AudioContext?: unknown }).AudioContext = FakeAudio;
    const core = new StubCore();
    core.radio.audio = false;
    setup({ layer: 'station', screen: 'CAPTURES' }, core);
    await screen.findByTestId('captures-list-row-1');
    key('ArrowDown');
    key('ArrowDown');
    key('A');
    expect(help()).toBe(notServedAudio());
    expect(screen.getByTestId('captures-play-note').textContent).toMatch(/not served by this core/);
    expect(core.calls.filter((c) => c.cmd === 'capture_audio')).toEqual([]);
  });
});

describe('the parity calls are listed (calls.ts)', () => {
  it('reads are reads and say why they write nothing; changes are asked, never DIRECT', () => {
    for (const [c, why] of Object.entries(PARITY_READS)) {
      expect(READ_ONLY as readonly string[], c).toContain(c);
      expect(why, c).toMatch(/nothing/);
    }
    for (const c of Object.keys(PARITY_CHANGES)) expect(CHANGING as readonly string[], c).toContain(c);
    expect(Object.keys(PARITY_CHANGES).sort()).toEqual(['card_check', 'form_template_put', 'form_template_reset', 'keymaster_accept', 'keymaster_refuse']);
  });
});
