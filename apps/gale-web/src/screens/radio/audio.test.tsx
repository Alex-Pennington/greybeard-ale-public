// RADIO's sound cards and levels (#122, #123) in the App against the stub core: the card of each
// radio read from the core, the picked level, ] and [ moving it at once through inStore, and the
// controller's refusals and a core without the call.
import { t } from '../../sheet';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { App } from '../../App';
import { StubCore, StubTransport } from '../../core/stub';
import { forgetRemembered } from '../msg/MsgList';
import { clampPercent, pickLevels, audioRadios } from './audio';
import { CHANGING } from '../../core/calls';

afterEach(() => {
  cleanup();
  forgetRemembered();
});

function setup(core = new StubCore()) {
  core.radio.now = () => Math.floor(Date.now() / 1000);
  core.radio.practice();
  render(<App transport={new StubTransport(core, 0)} initial={{ screen: 'RADIO', layer: 'station' }} />);
  return core;
}
const key = (k: string) => fireEvent.keyDown(window, { key: k });
const cell = (radio: string, d: 'capture' | 'playback') => screen.getByTestId(`radio-audio-${radio}-${d}`).textContent ?? '';
const audioCalls = (c: StubCore) => c.calls.filter((x) => x.cmd === 'audio_set');

describe('RADIO: sound cards and levels', () => {
  it('shows the card each radio reads from the core, with both levels, and says why the RSP2 has none', async () => {
    setup();
    await waitFor(() => expect(screen.getByTestId('radio-audio')).toBeTruthy());
    expect(screen.getByTestId('radio-audio-ft897d-card').textContent).toBe('CODEC');
    expect(cell('ft897d', 'capture')).toContain('Mic 47%');
    expect(cell('ft897d', 'playback')).toContain('Speaker 49%');
    expect(screen.getByTestId('radio-audio-rsp2-card').textContent).toBe('-');
    expect(screen.getByTestId('radio-audio-rsp2-why').textContent).toMatch(/own driver/);
  });

  it('picks the receive level first; a picks the next; ] and [ move the picked level by 5 at once, with no question', async () => {
    const core = setup();
    await waitFor(() => expect(screen.getByTestId('radio-audio')).toBeTruthy());
    expect(cell('ft897d', 'capture')).toBe(t('radio-audio-picked', { level: 'Mic 47%' }));
    key(']');
    await waitFor(() => expect(cell('ft897d', 'capture')).toContain('Mic 52%'));
    expect(audioCalls(core)).toHaveLength(1);
    expect(audioCalls(core)[0]).toMatchObject({ cmd: 'audio_set', radio: 'ft897d', direction: 'capture', percent: 52, control: 'Mic' });
    expect(screen.queryByTestId('confirm-question')).toBeNull();
    key('a');
    key('[');
    await waitFor(() => expect(cell('ft897d', 'playback')).toContain('Speaker 44%'));
    expect(core.audio.levels.capture.percent).toBe(52);
    expect(core.audio.held.playback).toBe(44);
    expect(screen.getByTestId('help-line').textContent).toBe(t('radio.audio.done', { radio: 'FT897D', dir: t('radio.audio.dir.playback'), percent: '44' }));
  });

  it('a level stays between 0 and 100', () => {
    expect([clampPercent(-3), clampPercent(104), clampPercent(49.6)]).toEqual([0, 100, 50]);
  });

  it("the controller's refusal is shown as it gave it, and the level on the screen is the card's", async () => {
    const core = new StubCore();
    core.audio.keyed = true;
    setup(core);
    await waitFor(() => expect(screen.getByTestId('radio-audio')).toBeTruthy());
    key(']');
    await waitFor(() => expect(screen.getByTestId('help-line').textContent).toContain('keyed'));
    expect(cell('ft897d', 'capture')).toContain('Mic 47%');
  });

  it('a core with no station controller says why; a core without the call draws no audio part', async () => {
    const core = new StubCore();
    core.audio.controller = false;
    setup(core);
    await waitFor(() => expect(screen.getByTestId('radio-audio-error').textContent).toMatch(/controller-socket/));
    expect(screen.queryByTestId('radio-audio')).toBeNull();
  });

  it('audio_set is a change, and the reads and the rows are plain', () => {
    expect(CHANGING as readonly string[]).toContain('audio_set');
    const rows = audioRadios({ ok: true, radios: [{ radio: 'x', capture: { control: 'Mic', percent: 5 }, playback: null }] } as never);
    expect(pickLevels(rows).map((p) => `${p.radio} ${p.direction}`)).toEqual(['x capture']);
    expect(audioRadios(null)).toEqual([]);
    expect(audioRadios({ ok: false } as never)).toEqual([]);
  });
});
