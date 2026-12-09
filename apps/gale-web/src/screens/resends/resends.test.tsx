// RESENDS (W2) rendered against the stub's pooled resend queue, by keys and mouse. A Station
// screen (spec section 8). jsdom events are untrusted, so a question opens here and is never
// answered: the yes is proven in acts.test.ts and the Playwright walk.
import { screenDef } from '../../screens';
import { t as expectedSheetText } from '../../sheet';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { App } from '../../App';
import { StubCore, StubTransport } from '../../core/stub';
import { CHANGING } from '../../core/calls';
import type { FrameState } from '../../state/frame';
import { forgetRemembered } from '../msg/MsgList';
import { t as sheetT } from '../../sheet';

const stateWords = (state: string) => sheetT('resends.state-text', { state, word: sheetT(`resends.state.${state}`) });
const resendRow = (station: string, parts: string) => sheetT('resends-acts.row', {
  what: 'tape PRAC1', word: sheetT(parts.includes(' ') ? 'resends-acts.parts' : 'resends-acts.part'), parts, station,
});
const room = () => sheetT('resends-acts.room', { room: 12, per: 12 });
const whenNet = (net: string) => sheetT('resends-acts.when-net', { net });
const emconRefusal = () => sheetT('resends-acts.not-sent', { why: sheetT('resends-acts.emcon-now') });

afterEach(() => {
  cleanup();
  forgetRemembered();
});

function setup(initial: Partial<FrameState> = {}, core = new StubCore()) {
  const t = new StubTransport(core, 0);
  render(<App transport={t} initial={{ screen: 'MAIN', ...initial }} />);
  return { core, t };
}
const calls = (core: StubCore, cmd: string) => core.calls.filter((c) => c.cmd === cmd);
const changes = (core: StubCore) => core.calls.filter((c) => (CHANGING as readonly string[]).includes(c.cmd));
const key = (k: string, extra: Partial<KeyboardEventInit> = {}) => fireEvent.keyDown(window, { key: k, ...extra });
const selected = (list: string) => document.querySelector(`[data-testid^="${list}-row-"][aria-selected="true"]`)?.getAttribute('data-id') ?? undefined;
const help = () => screen.getByTestId('help-line').textContent;

describe('in the Station layer (spec section 8)', () => {
  it.each([['e', 'F11', 'RESENDS']])('%s / %s: %s only after F8', (letter, fkey, id) => {
    setup();
    key(letter!);
    expect(screen.getByTestId('screen-id').textContent).toBe('MAIN');
    expect(help()).toBe(sheetT('note.station-only', { what: screenDef(id).label }));
    if (fkey) {
      key(fkey);
      expect(screen.getByTestId('screen-id').textContent).toBe('MAIN');
    }
    key('F8');
    key(letter!);
    expect(screen.getByTestId('screen-id').textContent).toBe(id);
    key('F8');
    expect(screen.getByTestId('screen-id').textContent).toBe('MAIN');
  });
});

describe('RESENDS', () => {
  const resends = () => {
    const core = new StubCore();
    core.practiceResends();
    return setup({ layer: 'station', screen: 'RESENDS' }, core);
  };

  it('rows, open ones first, oldest ask first; the summary and this hour\'s room; nothing selected', async () => {
    resends();
    await screen.findByTestId('resends-row-3');
    expect([0, 1, 2, 3].map((i) => screen.getByTestId(`resends-row-${i}`).getAttribute('data-id'))).toEqual(['AAM492-41', 'AAM493-12', 'AAM494-8', 'AAM495-30']);
    expect(screen.getByTestId('resends-row-0').textContent).toContain('tape PRAC1AAM4922 3');
    expect(screen.getByTestId('resends-row-0').textContent).toContain(stateWords('WAIT'));
    expect(screen.getByTestId('resends-row-2').textContent).toContain(stateWords('FLAGGED'));
    expect(screen.getByTestId('resends-summary').textContent).toMatch(/Resend queue: 2 sends for 2 stations \(tape PRAC1 parts 2 and 3\)/);
    expect(screen.getByTestId('resends-room').textContent).toBe(sheetT('resends-acts.room', { room: "12", per: "12" }));
    expect(selected('resends')).toBeUndefined();
  });

  it('s, d and Enter want a selected row; s asks with the route and the room; Enter opens the message', async () => {
    const { core } = resends();
    await screen.findByTestId('resends-row-0');
    for (const k of ['s', 'd', 'Enter']) {
      key(k);
      expect(help()).toContain(expectedSheetText('resends.pick-request'));
    }
    key('ArrowDown');
    key('s');
    await waitFor(() => expect(screen.getByTestId('confirm').textContent).toContain(sheetT('resends-acts.send-resend', { row: resendRow('AAM492', '2 3'), request: 'AAM492-41' })));
    expect(screen.getByTestId('confirm').textContent).toContain(sheetT('resends-acts.send-cap', { cap: room(), when: sheetT('resends-acts.when-now') }));
    fireEvent.mouseDown(screen.getByTestId('confirm-yes'));
    // The resend was written before the question (gale-key); a click never keys it.
    expect(calls(core, 'parts_queue_send')).toHaveLength(1);
    expect(calls(core, 'key_confirm')).toHaveLength(0);
    fireEvent.keyDown(screen.getByTestId('confirm'), { key: 'n' });
    key('Enter');
    await screen.findByTestId('view-head');
    expect(screen.getByRole('heading').textContent).toMatch(/To AAM492: AAM491-17/);
  });

  it("a resend's service: the address book's for the station that asked, else the operator's pick; the list names it and the send carries it", async () => {
    const core = new StubCore();
    core.practiceResends();
    core.radio.worked = new Set(['mars', 'amateur']);
    core.settings.book.push({ name: 'PRACTICE FOUR', kind: 'station', call: 'AAM494', ri: '', ale: '', members: [], note: '', source: 'local', service: 'mars' });
    setup({ layer: 'station', screen: 'RESENDS' }, core);
    await screen.findByTestId('resends-row-0');
    await waitFor(() => expect(document.querySelector('[data-id="AAM494-8"]')!.textContent).toMatch(/MARS$/));
    expect(document.querySelector('[data-id="AAM492-41"]')!.textContent).toMatch(/pick it$/);
    // A station the book does not hold, and two services to send in: nothing goes until the pick.
    fireEvent.click(document.querySelector('[data-id="AAM492-41"]')!);
    key('s');
    await waitFor(() => expect(help()).toBe(sheetT('resends-acts.not-sent', { why: sheetT('resends.none-pick', { notHeld: sheetT('resends.not-held', { station: 'AAM492' }) }) })));
    expect(screen.queryByTestId('confirm')).toBeNull();
    expect(calls(core, 'parts_queue_send')).toHaveLength(0);
    fireEvent.change(screen.getByTestId('resends-service'), { target: { value: 'mars' } });
    expect(document.querySelector('[data-id="AAM492-41"]')!.textContent).toMatch(/MARS \(picked\)$/);
    key('s');
    await waitFor(() => expect(screen.getByTestId('confirm').textContent).toContain(sheetT('resends-acts.send-service', { service: sheetT('compose-service-picked', { name: 'MARS', why: sheetT('resends.not-held', { station: 'AAM492' }) }) })));
    expect(calls(core, 'parts_queue_send')).toEqual([{ cmd: 'parts_queue_send', request: 'AAM492-41', when: 'NOW', service: 'mars' }]);
  });

  it('one service worked: it is the resend\'s, with no pick; before the lists answer, s says they are still loading', async () => {
    const { core } = resends();
    await screen.findByTestId('resends-row-0');
    await waitFor(() => expect(screen.getByTestId('resends-row-0').textContent).toMatch(/MARS$/));
    expect(screen.queryByTestId('resends-service')).toBeNull();
    key('ArrowDown');
    key('s');
    await waitFor(() => expect(screen.getByTestId('confirm').textContent).toContain(sheetT('resends-acts.send-service', { service: sheetT('compose-service-only', { name: 'MARS', why: sheetT('resends.not-held', { station: 'AAM492' }) }) })));
    expect(calls(core, 'parts_queue_send').map((c) => c.service)).toEqual(['mars']);
    cleanup();
    forgetRemembered();
    const c2 = new StubCore();
    c2.practiceResends();
    const t = new StubTransport(c2, 0);
    t.muteReplies = true;
    t.muteCmds = ['book_list', 'services_list'];
    t.muteMs = 60_000;
    render(<App transport={t} initial={{ screen: 'RESENDS', layer: 'station' }} />);
    await screen.findByTestId('resends-row-0');
    key('ArrowDown');
    key('s');
    await waitFor(() => expect(help()).toBe(sheetT('resends-acts.not-sent', { why: sheetT('resends.loading') })));
    expect(calls(c2, 'parts_queue_send')).toHaveLength(0);
  });

  it('A names exactly which requests and the room, keyboard y only; w moves the sends to the net slot', async () => {
    const { core } = resends();
    await screen.findByTestId('resends-row-0');
    key('w');
    expect(screen.getByTestId('resends-when').textContent).toBe(sheetT('resends-when.net'));
    fireEvent.change(screen.getByTestId('resends-net'), { target: { value: 'PRACTICE NET' } });
    key('A');
    const list = [
      sheetT('resends-acts.all-row', { request: 'AAM492-41', row: resendRow('AAM492', '2 3') }),
      sheetT('resends-acts.all-row', { request: 'AAM493-12', row: resendRow('AAM493', '2') }),
    ].join(', ');
    const named = sheetT('resends-acts.all-named', { n: 2, list, more: '' });
    await waitFor(() => expect(screen.getByTestId('confirm').textContent).toContain(sheetT('resends-acts.all-head-net', { sends: 2, named })));
    expect(screen.getByTestId('confirm').textContent).toContain(sheetT('resends-acts.all-room', { room: room() }));
    expect(screen.getByTestId('confirm').textContent).toContain(whenNet('PRACTICE NET'));
    fireEvent.keyDown(screen.getByTestId('confirm'), { key: 'y' }); // untrusted: not a yes
    fireEvent.click(screen.getByTestId('confirm-yes'));
    expect(screen.getByTestId('confirm')).toBeTruthy();
    expect(calls(core, 'parts_queue_send')).toHaveLength(0);
  });

  it('under EMCON, s and A NOW are refused before any question; d still asks; a SENT row has nothing to send or drop', async () => {
    const core = new StubCore();
    core.practiceResends();
    core.emcon = true;
    setup({ layer: 'station', screen: 'RESENDS' }, core);
    await screen.findByTestId('resends-row-0');
    expect(screen.getByTestId('resends-row-0').textContent).toContain(stateWords('HELD-EMCON'));
    key('ArrowDown');
    for (const k of ['s', 'A']) {
      key(k);
      await waitFor(() => expect(help()).toBe(emconRefusal()));
      expect(screen.queryByTestId('confirm')).toBeNull();
    }
    key('d');
    await waitFor(() => expect(screen.getByTestId('confirm').textContent).toContain(sheetT('resends-acts.drop-title', { row: resendRow('AAM492', '2 3') })));
    fireEvent.keyDown(screen.getByTestId('confirm'), { key: 'Escape' });
    key('End');
    key('s');
    expect(help()).toBe(sheetT('resends.nothing-to-send', { request: 'AAM495-30', state: stateWords('SENT') }));
    key('d');
    expect(help()).toBe(sheetT('resends.nothing-to-drop', { request: 'AAM495-30', state: stateWords('SENT') }));
    expect(changes(core)).toEqual([]);
  });

  it('EMCON on the status strip refuses s and A NOW even when the last queue read predates it', async () => {
    const core = new StubCore();
    core.practiceResends();
    const handle = core.handle.bind(core);
    core.handle = (req) => {
      const out = handle(req);
      if (req.cmd === 'parts_queue') out.emcon = false; // a queue read from before EMCON came on
      return out;
    };
    setup({ layer: 'station', screen: 'RESENDS' }, core);
    await screen.findByTestId('resends-row-0');
    core.emcon = true;
    await waitFor(() => expect(screen.getByTestId('st-emcon').textContent).toMatch(/EMCON\)/));
    key('ArrowDown');
    for (const k of ['s', 'A']) {
      key(k);
      expect(help()).toBe(emconRefusal());
      expect(screen.queryByTestId('confirm')).toBeNull();
    }
  });

  it('w moves s to the net slot too', async () => {
    resends();
    await screen.findByTestId('resends-row-0');
    key('w');
    key('ArrowDown');
    key('s');
    await waitFor(() => expect(screen.getByTestId('confirm').textContent).toContain(whenNet(sheetT('resends.next-to-sit'))));
  });

  it('a selected request the core no longer lists leaves nothing selected, and stays so when it is back', async () => {
    const { core } = resends();
    await screen.findByTestId('resends-row-0');
    key('ArrowDown');
    expect(selected('resends')).toBe('AAM492-41');
    const mine = core.partAsks.filter((a) => a.request === 'AAM492-41');
    core.partAsks = core.partAsks.filter((a) => a.request !== 'AAM492-41');
    key('g');
    await waitFor(() => expect(document.querySelector('[data-id="AAM492-41"]')).toBeNull());
    expect(selected('resends')).toBeUndefined();
    core.partAsks.unshift(...mine);
    key('g');
    await waitFor(() => expect(document.querySelector('[data-id="AAM492-41"]')).not.toBeNull());
    expect(selected('resends')).toBeUndefined();
    key('s');
    expect(help()).toContain(expectedSheetText('resends.pick-request'));
  });

  it('in training, s is refused by the traffic gate; nothing asks', async () => {
    const core = new StubCore();
    core.practiceResends();
    core.training = true;
    setup({ layer: 'station', screen: 'RESENDS' }, core);
    await screen.findByTestId('resends-row-0');
    key('ArrowDown');
    key('s');
    await waitFor(() => expect(help()).toBe(sheetT('confirm.refused', { refused: sheetT('resends-acts.send-refused'), why: sheetT('gate.training-refused') })));
    expect(screen.queryByTestId('confirm')).toBeNull();
  });

  it('N7: d asks about the row the operator selected, never the first row', async () => {
    resends();
    await screen.findByTestId('resends-row-1');
    key('ArrowDown');
    key('ArrowDown');
    expect(selected('resends')).toBe('AAM493-12');
    key('d');
    await waitFor(() => expect(screen.getByTestId('confirm').textContent).toMatch(/request AAM493-12/));
    expect(screen.getByTestId('confirm').textContent).not.toMatch(/AAM492-41/);
    // By the mouse too: a click on the third row, then d.
    fireEvent.keyDown(screen.getByTestId('confirm'), { key: 'n' });
    fireEvent.click(screen.getByTestId('resends-row-2'));
    expect(selected('resends')).toBe('AAM494-8');
    key('d');
    await waitFor(() => expect(screen.getByTestId('confirm').textContent).toMatch(/request AAM494-8/));
    expect(screen.getByTestId('confirm').textContent).not.toMatch(/AAM492-41|AAM493-12/);
  });

  it('nothing asked for says so', async () => {
    setup({ layer: 'station', screen: 'RESENDS' });
    expect((await screen.findByTestId('resends-empty')).textContent).toBe(sheetT('resends.empty'));
    expect(screen.getByTestId('resends-summary').textContent).toMatch(/Resend queue: empty/);
  });
});
