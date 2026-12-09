// What appliance-core 80f5721 offers where gale-web already had a place for it: modem decodes in
// the in box with every byte shown and no UNVERIFIED anywhere (Alex 2026-11-26, screens/check.ts); r (Reply) through reply_draft; the status
// strip's net and counts. The store stamp and the refusal are in core/radio.test.ts.
import { t as expectedSheetText } from '../../sheet';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { App } from '../../App';
import { StubCore, StubTransport } from '../../core/stub';
import type { FrameState } from '../../state/frame';
import { forgetRemembered } from './MsgList';
import { draftOf } from './reply';
import { decodedBytes, decodeLines, inStateText, isUnverified, rowText } from './rows';
import { buildRequest } from '../Compose';
import { countsText, netText, scannerText } from '../../frame/parts';
import { t } from '../../sheet';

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

describe('modem decodes: no content check, every byte shown', () => {
  it('the in box row never says UNVERIFIED; the filter finds a decode by "modem decode"', async () => {
    const core = new StubCore();
    core.practiceDecodes();
    setup({ screen: 'MSG-INBOX' }, core);
    const row = await screen.findByTestId('inbox-row-0');
    expect(row.textContent).toMatch(/DEC-0a1b2c3d4e5f/);
    expect(row.textContent).toMatch(/New \(NEW\)/);
    expect(row.textContent).not.toMatch(/unverified/i);
    expect(row.className).not.toMatch(/tHeld/);
    fireEvent.change(screen.getByTestId('filter'), { target: { value: 'modem decode' } });
    expect(screen.getAllByTestId(/^inbox-row-\d+$/)).toHaveLength(1);
  });
  it('MSG-VIEW says why there is no content check over the bytes, counts them, and hides none (escapes and trailing lines kept)', async () => {
    const core = new StubCore();
    core.practiceDecodes();
    setup({ screen: 'MSG-VIEW', msg: 'DEC-0a1b2c3d4e5f' }, core);
    const note = await screen.findByTestId('view-unverified');
    const noteText = t('view-unverified.note', {
      why: t('check.no-check-line', { prefix: t('check.words-none'), why: t('check.why-decode') }),
      bytes: t('check.decode-bytes-note'),
    });
    expect(note.textContent).toBe(t('view-unverified', { note: noteText, bytes: 50 }));
    expect(note.textContent).not.toMatch(/unverified/i);
    const pane = await screen.findByTestId('view-pane');
    await waitFor(() => expect(pane.textContent).toBe('PRACTICE BURST TEXT\\tTAB\\r\\x00\\xffEND\nLINE TWO \\\\ BACKSLASH'));
  });
  it('offers speech playback only when reception carries a voice profile', async () => {
    const core = new StubCore();
    core.practiceDecodes();
    const handle = core.handle.bind(core);
    core.handle = (req) => {
      const reply = handle(req);
      if (req.cmd === 'get' && reply.ok) {
        return { ...reply, reception: { report: 'controller',
          voice: { profile: 'codec2-700c', seconds: 3, boot: 'BENCHBOOT', seq: 7 } } };
      }
      return reply;
    };
    setup({ screen: 'MSG-VIEW', msg: 'DEC-0a1b2c3d4e5f' }, core);
    expect((await screen.findByTestId('view-voice')).textContent).toContain('Codec2 700C');
    expect(screen.getByRole('button', { name: t('view-voice-play') })).toBeTruthy();
  });
  it('r on a decode says there is no known sender, and drafts nothing', async () => {
    const core = new StubCore();
    core.practiceDecodes();
    setup({ screen: 'MSG-VIEW', msg: 'DEC-0a1b2c3d4e5f' }, core);
    await screen.findByTestId('view-unverified');
    key('r');
    await waitFor(() => expect(help()).toBe(expectedSheetText('reply.decode')));
    expect(core.calls.filter((c) => c.cmd === 'reply_draft')).toEqual([]);
  });
  it('the row helpers', () => {
    expect(isUnverified({ core_state: 'unverified' })).toBe(true);
    expect(isUnverified({ unverified: true })).toBe(true);
    expect(isUnverified({ core_state: 'received' })).toBe(false);
    expect(inStateText({ id: 'x', state: 'READ' })).toBe('Read (READ)');
    expect(rowText({ id: 'DEC-1', unverified: true })).toMatch(/MODEM DECODE/);
    expect(rowText({ id: 'DEC-1', unverified: true })).not.toMatch(/UNVERIFIED/);
    expect(decodedBytes('A\\x00\\t\\\\B')).toBe(5);
    expect(decodeLines('a\n\n')).toEqual(['a', '', '']);
  });
});

describe('r (Reply) through reply_draft', () => {
  it('opens MSG-COMPOSE with To, Subject and urgency the core filled in, and sends nothing', async () => {
    const { core } = setup({ screen: 'MSG-INBOX' });
    await screen.findByTestId('inbox-row-0');
    key('ArrowDown');
    key('ArrowDown'); // AAM494-2, PRIORITY, SUPPLY REPORT
    key('r');
    await waitFor(() => expect(screen.getByTestId('screen-id').textContent).toBe('MSG-COMPOSE'));
    expect(screen.getByRole('heading').textContent).toBe(expectedSheetText('compose-title-reply', { replyTo: 'AAM494-2' }));
    expect((screen.getByTestId('f-to_station') as HTMLInputElement).value).toBe('AAM494');
    expect((screen.getByTestId('f-subject') as HTMLInputElement).value).toBe('SUPPLY REPORT');
    expect(core.calls.filter((c) => c.cmd === 'reply_draft')).toEqual([{ cmd: 'reply_draft', id: 'AAM494-2' }]);
    expect(core.calls.filter((c) => c.cmd === 'compose_send')).toEqual([]);
  });
  it('a core without reply_draft: the reply opens as before, To set to the sender', async () => {
    const core = new StubCore();
    const real = core.handle.bind(core);
    core.handle = (req) => (req.cmd === 'reply_draft' ? { ok: false, error: 'unknown cmd; use status' } : real(req));
    setup({ screen: 'MSG-INBOX' }, core);
    await screen.findByTestId('inbox-row-0');
    key('ArrowDown');
    key('r');
    await waitFor(() => expect(screen.getByTestId('screen-id').textContent).toBe('MSG-COMPOSE'));
    expect((screen.getByTestId('f-to_station') as HTMLInputElement).value).toBe('AAM493');
  });
  it('the draft: the core\'s values go under the member\'s fields; FREE_FORM takes the over-the-air call', () => {
    const d = draftOf({ ok: true, template: 'GENADMIN_SIMPLE', procedure: '', to: 'MARS STATION AAM494', to_station: 'AAM494', subject: 'S', prec: 'P', values: { to: 'MARS STATION AAM494', routing: 'MARS STATION AAM494', subj: 'S', prec: 'P', nested: { x: 1 } } }, 'AAM494-2');
    expect(d).toEqual({ to: 'MARS STATION AAM494', subject: 'S', prec: 'P', template: 'GENADMIN_SIMPLE', procedure: undefined, values: { to: 'MARS STATION AAM494', routing: 'MARS STATION AAM494', subj: 'S', prec: 'P' }, replyTo: 'AAM494-2' });
    expect(draftOf({ ok: true, template: 'FREE_FORM', to: 'X', to_station: 'AAM495' }, 'i').to).toBe('AAM495');
    const fields = [{ key: 'routing', label: 'R', kind: 'text' }, { key: 'subj', label: 'S', kind: 'text' }, { key: 'remarks', label: 'T', kind: 'lines', required: true }, { key: 'prec', label: 'P', kind: 'choice', default: 'R' }];
    expect(buildRequest('GENADMIN_SIMPLE', fields, { to_station: 'AAM494', subject: 'NEW SUBJ', text: 'hi' }, 'P', { routing: 'OLD', in_reply: 'AAM494-2', prec: 'P' }))
      .toEqual({ template: 'GENADMIN_SIMPLE', routing: 'AAM494', subj: 'NEW SUBJ', remarks: 'hi', prec: 'P', in_reply: 'AAM494-2' });
  });
});

describe('the status strip words', () => {
  it('net, next net, counts and the scanner', () => {
    expect(netText('NET-3', null)).toBe(t('strip.net-open', { net: 'NET-3' }));
    expect(netText('', { name: 'TUESDAY NET', state: 'due', start: Date.UTC(2026, 10, 25, 19, 0) / 1000 })).toBe(t('strip.net-due-at', { name: 'TUESDAY NET', at: '19:00Z' }));
    expect(netText(undefined, { name: 'TUESDAY NET', state: 'upcoming', start: Date.UTC(2026, 10, 25, 19, 0) / 1000 })).toBe(t('strip.net-next-at', { name: 'TUESDAY NET', at: '19:00Z' }));
    expect(netText(undefined, null)).toBeNull();
    expect(countsText({ received: 4, acked: 2, unacked: 1 })).toBe([
      t('strip.counts-in', { n: 4 }), t('strip.counts-acked', { n: 2 }), t('strip.counts-no-ack', { n: 1 }),
    ].join(t('strip.counts-sep')));
    expect(scannerText({ scanner: 'held', hold_window: 2 })).toBe(expectedSheetText('strip.scanner-hold', { window: '2' }));
    expect(scannerText({ scanner: 'scan', reachable: false })).toBe(expectedSheetText('strip.scanner-not-answering'));
    expect(scannerText(undefined)).toBeNull();
    // Walk defect 11: in training the practice station answers status and has no scanner.
    expect(scannerText({ scanner: 'scan', reachable: false }, true)).toBe(t('strip.scanner-training'));
    expect(scannerText(undefined, true)).toBe(t('strip.scanner-training'));
  });
});
