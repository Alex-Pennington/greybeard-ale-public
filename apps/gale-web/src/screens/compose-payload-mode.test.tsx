import { t as expectedSheetText } from '../sheet';
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { App } from '../App';
import { StubCore, StubTransport } from '../core/stub';

afterEach(cleanup);

const clipLabel = () => expectedSheetText('compose-voice-clip-label', { name: 'Codec2 700C' });

function setup(payloadModes?: string[], voiceModes?: string[], voiceLimit?: number, configure?: (transport: StubTransport) => void) {
  class ModeCore extends StubCore {
    override services() {
      return super.services().map((service) => ({
        ...service, payload_modes: payloadModes, voice_modes: voiceModes, voice_clip_max_bytes: voiceLimit,
      }));
    }
  }
  const core = new ModeCore();
  const transport = new StubTransport(core, 0);
  configure?.(transport);
  render(<App transport={transport} initial={{ screen: 'MSG-COMPOSE' }} />);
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

    const picker = await screen.findByRole<HTMLSelectElement>('combobox', { name: expectedSheetText('compose-payload-mode-label') });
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
    expect(screen.queryByRole('combobox', { name: expectedSheetText('compose-payload-mode-label') })).toBeNull();
    expect(core.calls.filter((request) => request.cmd === 'compose_send').at(-1)).not.toHaveProperty('payload_mode');
  });
});

describe('Compose voice clips', () => {
  it('offers a Codec2 clip only for a service that offers its profile and bearer', async () => {
    const core = setup(['1200S'], ['codec2-700c']);
    await screen.findByTestId('shown-routing');
    enterRecipient(core);
    expect(await screen.findByLabelText(clipLabel())).toHaveProperty('type', 'file');
  });

  it('refuses a clip above the core-provided byte limit before sending', async () => {
    const limit = 1500;
    const core = setup(['1200S'], ['codec2-700c'], limit);
    await screen.findByTestId('shown-routing');
    enterRecipient(core);
    const clip = new File([new Uint8Array(limit + 1)], 'sample.c2');
    fireEvent.change(await screen.findByLabelText(clipLabel()), { target: { files: [clip] } });
    fireEvent.click(screen.getByTestId('compose-send-voice-clip'));
    await waitFor(() => expect(screen.getByTestId('help-line').textContent).toBe(expectedSheetText('compose-voice-too-big', { size: clip.size, limit })));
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
    fireEvent.change(await screen.findByLabelText(clipLabel()), { target: { files: [clip] } });
    fireEvent.click(screen.getByTestId('compose-send-voice-clip'));
    await waitFor(() => expect(core.calls.filter((request) => request.cmd === 'send_voice')).toHaveLength(1));
  });

  it('keeps a replacement clip when an older clip finishes writing', async () => {
    let release!: () => void;
    const pending = new Promise<void>((resolve) => { release = resolve; });
    const sent: unknown[] = [];
    const core = setup(['1200S'], ['codec2-700c'], 1500, (transport) => {
      const request = transport.request.bind(transport);
      transport.request = async (req, timeout) => {
        if (req.cmd !== 'send_voice') return request(req, timeout);
        sent.push(req.clip_b64);
        await pending;
        return { ok: true };
      };
    });
    await screen.findByTestId('shown-routing');
    enterRecipient(core);
    const bytes = new Uint8Array([1, 2, 3]);
    const original = new File([bytes], 'original.c2');
    Object.defineProperty(original, 'arrayBuffer', { value: async () => bytes.buffer });
    const input = await screen.findByLabelText(clipLabel());
    fireEvent.change(input, { target: { files: [original] } });
    fireEvent.click(screen.getByTestId('compose-send-voice-clip'));
    await waitFor(() => expect(sent).toEqual(['AQID']));

    const replacement = new File([new Uint8Array([4, 5, 6])], 'replacement.c2');
    fireEvent.change(input, { target: { files: [replacement] } });
    await act(async () => { release(); await pending; });
    expect(screen.getByRole('button', { name: expectedSheetText('compose-send-voice-clip-named', { name: replacement.name }) })).toBeTruthy();
  });

  it('leaves the clip unsent when the core has no current byte limit', async () => {
    const core = setup(['1200S'], ['codec2-700c']);
    await screen.findByTestId('shown-routing');
    enterRecipient(core);
    const clip = new File([new Uint8Array(64)], 'sample.c2');
    fireEvent.change(await screen.findByLabelText(clipLabel()), { target: { files: [clip] } });
    fireEvent.click(screen.getByTestId('compose-send-voice-clip'));
    await waitFor(() => expect(screen.getByTestId('help-line').textContent).toContain(expectedSheetText('compose-voice-limit-unavailable')));
    expect(core.calls.some((request) => request.cmd === 'send_voice')).toBe(false);
  });

  it('omits the clip field for a service without a voice profile', async () => {
    const core = setup(['1200S']);
    await screen.findByTestId('shown-routing');
    enterRecipient(core);
    await screen.findByLabelText(expectedSheetText('compose-payload-mode-label'));
    expect(screen.queryByLabelText(clipLabel())).toBeNull();
  });
});
