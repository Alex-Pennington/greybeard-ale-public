import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { App } from '../App';
import { StubCore, StubTransport } from '../core/stub';

afterEach(cleanup);

function setup(payloadModes?: string[], voiceModes?: string[], voiceLimit?: number) {
  class ModeCore extends StubCore {
    override services() {
      return super.services().map((service) => ({
        ...service, payload_modes: payloadModes, voice_modes: voiceModes, voice_clip_max_bytes: voiceLimit,
      }));
    }
  }
  const core = new ModeCore();
  render(<App transport={new StubTransport(core, 0)} initial={{ screen: 'MSG-COMPOSE' }} />);
  return core;
}

function enterRecipient(core: StubCore) {
  const recipient = core.settings.book.find((row) => row.kind === 'station' && row.service === 'mars' && row.call);
  expect(recipient).toBeDefined();
  fireEvent.change(screen.getByTestId('f-to_station'), { target: { value: recipient?.call } });
}

function prepareSend() {
  fireEvent.change(screen.getByTestId('f-subject'), { target: { value: 'MODE CHECK' } });
  fireEvent.change(screen.getByTestId('f-text'), { target: { value: 'SYNTHETIC PAYLOAD' } });
  fireEvent.keyDown(screen.getByTestId('f-text'), { key: 'Enter', ctrlKey: true });
}

describe('Compose payload modes', () => {
  it('offers exactly the configured payload modes and sends the selected mode', async () => {
    const core = setup(['75S', '75L', '600S']);
    await screen.findByTestId('shown-routing');
    enterRecipient(core);

    const picker = await screen.findByRole<HTMLSelectElement>('combobox', { name: 'Payload mode' });
    expect([...picker.options].map((option) => option.value)).toEqual(['75S', '75L', '600S']);
    expect(picker.value).toBe('75S');
    fireEvent.change(picker, { target: { value: '75L' } });
    prepareSend();
    await screen.findByTestId('confirm');
    expect(core.calls.filter((request) => request.cmd === 'compose_send').at(-1)).toMatchObject({ payload_mode: '75L' });
  });
  it('omits the picker and the request field for a legacy service', async () => {
    const core = setup();
    await screen.findByTestId('shown-routing');
    enterRecipient(core);
    prepareSend();
    await screen.findByTestId('confirm');
    expect(screen.queryByRole('combobox', { name: 'Payload mode' })).toBeNull();
    expect(core.calls.filter((request) => request.cmd === 'compose_send').at(-1)).not.toHaveProperty('payload_mode');
  });
});

describe('Compose voice clips', () => {
  it('offers a Codec2 clip only for a service that offers its profile and bearer', async () => {
    const core = setup(['1200S'], ['codec2-700c']);
    await screen.findByTestId('shown-routing');
    enterRecipient(core);
    expect(await screen.findByLabelText('Codec2 700C clip')).toHaveProperty('type', 'file');
  });

  it('refuses a clip above the core-provided byte limit before sending', async () => {
    const limit = 1500;
    const core = setup(['1200S'], ['codec2-700c'], limit);
    await screen.findByTestId('shown-routing');
    enterRecipient(core);
    const clip = new File([new Uint8Array(limit + 1)], 'sample.c2');
    fireEvent.change(await screen.findByLabelText('Codec2 700C clip'), { target: { files: [clip] } });
    fireEvent.click(screen.getByRole('button', { name: /Send voice clip/ }));
    await waitFor(() => expect(screen.getByTestId('help-line').textContent).toMatch(/1500 bytes/));
    expect(screen.queryByTestId('confirm')).toBeNull();
    expect(core.calls.some((request) => request.cmd === 'send_voice')).toBe(false);
  });

  it('allows a clip exactly at the core-provided limit', async () => {
    const limit = 1500;
    const core = setup(['1200S'], ['codec2-700c'], limit);
    await screen.findByTestId('shown-routing');
    enterRecipient(core);
    const bytes = new Uint8Array(limit);
    const clip = new File([bytes], 'sample.c2');
    Object.defineProperty(clip, 'arrayBuffer', { value: async () => bytes.buffer });
    fireEvent.change(await screen.findByLabelText('Codec2 700C clip'), { target: { files: [clip] } });
    fireEvent.click(screen.getByRole('button', { name: /Send voice clip/ }));
    await waitFor(() => expect(core.calls.filter((request) => request.cmd === 'send_voice')).toHaveLength(1));
  });

  it('leaves the clip unsent when the core has no current byte limit', async () => {
    const core = setup(['1200S'], ['codec2-700c']);
    await screen.findByTestId('shown-routing');
    enterRecipient(core);
    const clip = new File([new Uint8Array(64)], 'sample.c2');
    fireEvent.change(await screen.findByLabelText('Codec2 700C clip'), { target: { files: [clip] } });
    fireEvent.click(screen.getByRole('button', { name: /Send voice clip/ }));
    await waitFor(() => expect(screen.getByTestId('help-line').textContent).toMatch(/size limit is unavailable/));
    expect(core.calls.some((request) => request.cmd === 'send_voice')).toBe(false);
  });

  it('omits the clip field for a service without a voice profile', async () => {
    const core = setup(['1200S']);
    await screen.findByTestId('shown-routing');
    enterRecipient(core);
    await screen.findByLabelText('Payload mode');
    expect(screen.queryByLabelText('Codec2 700C clip')).toBeNull();
  });
});
