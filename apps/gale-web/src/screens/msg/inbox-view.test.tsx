// MSG-INBOX and MSG-VIEW rendered against the stub core: keys and mouse (jsdom events are untrusted, so
// a question opens here and its yes is proven in acts.test.ts and the Playwright walk).
import { t as expectedSheetText } from '../../sheet';
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { App } from '../../App';
import { StubCore, StubTransport } from '../../core/stub';
import type { FrameState } from '../../state/frame';
import { forgetRemembered } from './MsgList';
import { groupLines, messageLines } from './rows';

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
const key = (k: string, extra: Partial<KeyboardEventInit> = {}) => fireEvent.keyDown(window, { key: k, ...extra });
const idOf = (testid: string) => screen.getByTestId(testid).getAttribute('data-id');
const selected = (list: string) => document.querySelector(`[data-testid^="${list}-row-"][aria-selected="true"]`)?.getAttribute('data-id');

const workflowText = (state: 'NEW' | 'READ') =>
  expectedSheetText('in-state', { word: expectedSheetText(`in-state-${state}`), state });

describe('MSG-INBOX', () => {
  it('m opens it from MAIN; rows newest first in the spec columns, in plain words first', async () => {
    setup();
    key('m');
    await screen.findByTestId('inbox-row-0');
    expect(screen.getByTestId('screen-id').textContent).toBe('MSG-INBOX');
    const heads = [...document.querySelectorAll('[data-testid="inbox"] th')].map((x) => x.textContent);
    expect(heads).toEqual(
      ['record', 'dtg', 'prec', 'from', 'to', 'id', 'state'].map((column) => expectedSheetText(`msg-col-${column}`)),
    );
    expect(idOf('inbox-row-0')).toBe('AAM493-7');
    expect(screen.getByTestId('inbox-row-0').textContent).toContain(workflowText('NEW'));
    expect(screen.getByTestId('inbox-row-1').textContent).toContain(expectedSheetText('prec-word', { word: expectedSheetText('prec-P'), letter: 'P' }));
  });

  it('Down, Up, End and Home move the selection; Enter opens MSG-VIEW and marks it read, without a question', async () => {
    const { core } = setup({ screen: 'MSG-INBOX' });
    await screen.findByTestId('inbox-row-0');
    expect(selected('inbox')).toBeUndefined(); // B1: nothing is selected until the operator selects
    key('Enter');
    expect(screen.getByTestId('help-line').textContent).toBe(expectedSheetText('msg.pick-first'));
    key('ArrowDown');
    expect(selected('inbox')).toBe('AAM493-7');
    key('ArrowDown');
    expect(selected('inbox')).toBe('AAM494-2');
    key('End');
    expect(selected('inbox')).toBe('AAM495-11');
    key('Home');
    expect(selected('inbox')).toBe('AAM493-7');
    key('Enter');
    await screen.findByTestId('view-head');
    expect(screen.getByTestId('screen-id').textContent).toBe('MSG-VIEW');
    expect(screen.queryByTestId('confirm')).toBeNull();
    expect(calls(core, 'get').map((c) => c.read)).toEqual(['Y']);
    expect(core.inbox[0].state).toBe('READ');
    await waitFor(() => expect(screen.getByTestId('view-state').textContent).toBe(expectedSheetText('in-state.delivery', { workflow: workflowText('READ'), delivery: expectedSheetText('delivery-unconfirmed') })));
    key('Escape');
    await screen.findByTestId('inbox-row-0');
    expect(selected('inbox')).toBe('AAM493-7');
  });

  it('a click selects a row and a double click opens it', async () => {
    setup({ screen: 'MSG-INBOX' });
    await screen.findByTestId('inbox-row-2');
    fireEvent.click(screen.getByTestId('inbox-row-2'));
    expect(selected('inbox')).toBe('AAM495-11');
    fireEvent.doubleClick(screen.getByTestId('inbox-row-1'));
    await screen.findByTestId('view-head');
    expect(screen.getByRole('heading').textContent).toContain('AAM494-2');
  });

  it('M, D and P ask the core again with the toggle; P shows the done ones', async () => {
    const { core } = setup({ screen: 'MSG-INBOX' });
    await screen.findByTestId('inbox-row-0');
    core.inbox[2].processed = true;
    core.inbox[2].state = 'PROC';
    key('M');
    await waitFor(() => expect(calls(core, 'list').at(-1)).toMatchObject({ mine: 'Y', hide_delivered: 'N', include_processed: 'N' }));
    await waitFor(() => expect(screen.queryByTestId('inbox-row-2')).toBeNull());
    key('P');
    await screen.findByTestId('inbox-row-2');
    fireEvent.click(screen.getByTestId('toggle-D'));
    await waitFor(() => expect(calls(core, 'list').at(-1)).toMatchObject({ mine: 'Y', hide_delivered: 'Y', include_processed: 'Y' }));
    expect(screen.getByTestId('toggle-P').getAttribute('aria-pressed')).toBe('true');
  });

  it('Down on the last row asks the next page with after_id', async () => {
    const core = new StubCore();
    core.pageMax = 2;
    setup({ screen: 'MSG-INBOX' }, core);
    await screen.findByTestId('inbox-row-1');
    expect(screen.getByTestId('more')).toBeTruthy();
    expect(screen.queryByTestId('inbox-row-2')).toBeNull();
    key('ArrowDown');
    key('ArrowDown');
    key('ArrowDown');
    await screen.findByTestId('inbox-row-2');
    expect(calls(core, 'list').some((c) => c.after_id === 'AAM494-2')).toBe(true);
    expect(selected('inbox')).toBe('AAM494-2');
  });

  it('/ focuses the find box; typing filters the rows; Esc leaves the box', async () => {
    setup({ screen: 'MSG-INBOX' });
    await screen.findByTestId('inbox-row-0');
    key('/');
    expect(document.activeElement).toBe(screen.getByTestId('filter'));
    fireEvent.change(screen.getByTestId('filter'), { target: { value: 'aam495' } });
    expect(screen.queryByTestId('inbox-row-1')).toBeNull();
    expect(idOf('inbox-row-0')).toBe('AAM495-11');
    fireEvent.keyDown(screen.getByTestId('filter'), { key: 'Escape' });
    expect(document.activeElement).not.toBe(screen.getByTestId('filter'));
  });

  it('k, x and e act at once with one line and no question; u puts x back; K asks, and is refused off the pinned route', async () => {
    const { core } = setup({ screen: 'MSG-INBOX' });
    await screen.findByTestId('inbox-row-0');
    key('ArrowDown');
    key('k');
    await waitFor(() => expect(screen.getByTestId('help-line').textContent).toBe(expectedSheetText('do-qsl.done', { id: 'AAM493-7' })));
    expect(screen.queryByTestId('confirm')).toBeNull();
    expect(calls(core, 'qsl')).toEqual([{ cmd: 'qsl', id: 'AAM493-7' }]);
    key('e');
    await waitFor(() => expect(screen.getByTestId('help-line').textContent).toContain(expectedSheetText('do-export.done', { id: 'AAM493-7', files: 'AAM493-7.txt' })));
    key('x');
    await waitFor(() => expect(screen.getByTestId('help-line').textContent).toBe(expectedSheetText('do-mark.done', { id: 'AAM493-7', state: 'processed' })));
    await waitFor(() => expect(screen.queryByTestId('inbox-row-2')).toBeNull());
    expect(screen.queryByTestId('confirm')).toBeNull();
    key('u');
    await waitFor(() => expect(screen.getByTestId('help-line').textContent).toMatch(/^AAM493-7 is back/));
    await screen.findByTestId('inbox-row-2');
    key('u');
    expect(screen.getByTestId('help-line').textContent).toBe(expectedSheetText('undo.nothing'));
    // x took AAM493-7 out of the list, so nothing is selected now (B1): select it again.
    key('K');
    expect(screen.getByTestId('help-line').textContent).toBe(expectedSheetText('msg.pick-first'));
    key('ArrowDown');
    key('K');
    await waitFor(() => expect(screen.getByTestId('confirm').textContent).toContain(expectedSheetText('qsl-title', { id: 'AAM493-7' })));
    fireEvent.keyDown(screen.getByTestId('confirm'), { key: 'n' });
    core.modem = 'STANAG 5066 node';
    key('K');
    await waitFor(() => expect(screen.getByTestId('help-line').textContent).toBe(expectedSheetText('confirm.refused', {
      refused: expectedSheetText('ask.refused-not-sent'), why: expectedSheetText('gate.route-not-wav', { route: core.modem }),
    })));
    // The first K wrote the receipt before its question (gale-key); n left it written, never keyed.
    // Two qsl calls: k (marked, nothing sent) and K's write (send Y).
    expect(calls(core, 'qsl').map((x) => x.send)).toEqual([undefined, 'Y']);
    expect(core.outbox).toHaveLength(1);
    expect(calls(core, 'key_confirm')).toHaveLength(0);
  });

  it('r opens MSG-COMPOSE as a reply (reply_draft): To and Subject filled, the cursor in Text', async () => {
    setup({ screen: 'MSG-INBOX' });
    await screen.findByTestId('inbox-row-0');
    key('ArrowDown');
    key('ArrowDown');
    key('r');
    await screen.findByTestId('shown-routing');
    expect(screen.getByRole('heading').textContent).toBe(expectedSheetText('compose-title-reply', { replyTo: 'AAM494-2' }));
    expect((screen.getByTestId('f-to_station') as HTMLInputElement).value).toBe('AAM494');
    expect((screen.getByTestId('f-subject') as HTMLInputElement).value).toBe('SUPPLY REPORT');
    expect(document.activeElement).toBe(screen.getByTestId('f-text'));
  });

  it('a message that arrives shows without a key', async () => {
    const { core } = setup({ screen: 'MSG-INBOX' });
    await screen.findByTestId('inbox-row-2');
    const extra = { ...core.inbox[0], id: 'AAM492-9', from: 'AAM492', record: 9, events: [] };
    act(() => {
      core.inbox.unshift(extra);
    });
    await screen.findByTestId('inbox-row-3', {}, { timeout: 2500 });
    expect(idOf('inbox-row-0')).toBe('AAM492-9');
  });
});

describe('MSG-VIEW', () => {
  async function openView(core = new StubCore()) {
    const s = setup({ screen: 'MSG-VIEW', msg: 'AAM493-7' }, core);
    await screen.findByTestId('view-head');
    return s;
  }

  it('TEXT shows the message as lines; Right and Left and a click move the tabs', async () => {
    await openView();
    expect(screen.getByTestId('view-pane').textContent).toContain('SUBJ/NET CHECK-IN//');
    expect(screen.getByTestId('view-pane').textContent).not.toMatch(/\r/);
    key('ArrowRight');
    expect(screen.getByTestId('view-pane').getAttribute('data-tab')).toBe('DECODED');
    expect(screen.getByTestId('view-pane').textContent).toBe('Sent in the clear: nothing to decode.');
    key('ArrowRight');
    expect(screen.getByTestId('view-pane').textContent).toMatch(/received ROUTINE from AAM493/);
    key('ArrowLeft');
    key('ArrowLeft');
    key('ArrowLeft');
    expect(screen.getByTestId('view-pane').getAttribute('data-tab')).toBe('PROPS');
    fireEvent.click(screen.getByTestId('tab-TEXT'));
    expect(screen.getByTestId('view-pane').getAttribute('data-tab')).toBe('TEXT');
  });

  it('PROPS draws only the props it names: a prop the core adds later never shows', async () => {
    const core = new StubCore();
    const handle = core.handle.bind(core);
    core.handle = (req) => {
      const r = handle(req);
      if (req.cmd === 'get') (r.props as Record<string, unknown>).key_blob = 'XYZZY-MATERIAL';
      return r;
    };
    await openView(core);
    fireEvent.click(screen.getByTestId('tab-PROPS'));
    expect(screen.getByTestId('view-pane').textContent).toMatch(/Checksum +pass/);
    expect(document.body.textContent).not.toContain('XYZZY');
  });

  it('t opens a tag box in place; Enter sets it at once; u puts the old tag back', async () => {
    const { core } = await openView();
    key('t');
    const box = await screen.findByTestId('f-tag');
    expect(document.activeElement).toBe(box);
    expect(screen.queryByRole('dialog')).toBeNull();
    fireEvent.change(box, { target: { value: 'PRACTICE TAG' } });
    fireEvent.keyDown(box, { key: 'Enter' });
    expect(screen.queryByTestId('confirm')).toBeNull();
    await waitFor(() => expect(screen.getByTestId('view-tag').textContent).toBe('PRACTICE TAG'));
    expect(screen.queryByTestId('panel-tag')).toBeNull();
    expect(screen.getByTestId('help-line').textContent).toBe(expectedSheetText('do-tag.set'));
    key('u');
    await waitFor(() => expect(screen.getByTestId('view-tag').textContent).toBe('-'));
    expect(calls(core, 'tag').map((c) => c.text)).toEqual(['PRACTICE TAG', '']);
  });

  it('T opens the send-again panel filled in (To the sender, DE this station, keys by name); Ctrl+Enter asks a traffic question', async () => {
    const { core } = await openView();
    await waitFor(() => expect(screen.getByTestId('station').textContent).toBe('AAM491'));
    key('a');
    await screen.findByTestId('panel-transmit');
    expect((screen.getByTestId('f-tx-to') as HTMLInputElement).value).toBe('AAM493');
    await waitFor(() => expect((screen.getByTestId('f-tx-de') as HTMLInputElement).value).toBe('AAM491'));
    await waitFor(() => expect(screen.getByTestId('f-tx-key').textContent).toContain('PRACTICE-NET'));
    fireEvent.keyDown(screen.getByTestId('f-tx-to'), { key: 'Enter', ctrlKey: true });
    await waitFor(() => expect(screen.getByTestId('confirm').textContent).toContain(expectedSheetText('gate.wav-queued')));
    expect(screen.getByTestId('confirm').textContent).toContain(expectedSheetText('ask-retransmit.title', { id: 'AAM493-7', to: 'AAM493' }));
    // Written before the question (gale-key); nothing is keyed before the y.
    expect(calls(core, 'retransmit')).toHaveLength(1);
    expect(calls(core, 'key_confirm')).toHaveLength(0);
  });

  it('C opens the corrected-copy editor holding the text; Ctrl+Enter saves at once; u removes it', async () => {
    const { core } = await openView();
    key('c');
    const ed = await screen.findByTestId('f-correct');
    expect((ed as HTMLTextAreaElement).value).toContain('GENTEXT/REMARKS/PRACTICE TEXT ONE//');
    fireEvent.change(ed, { target: { value: 'PRACTICE FIX' } });
    fireEvent.keyDown(ed, { key: 'Enter', ctrlKey: true });
    await waitFor(() => expect(screen.getByTestId('view-pane').textContent).toContain('the corrected copy (C)'));
    expect(screen.queryByTestId('confirm')).toBeNull();
    key('u');
    await waitFor(() => expect(screen.getByTestId('view-pane').textContent).not.toContain('the corrected copy (C)'));
    expect(core.inbox[0].corrected).toBe(false);
  });

  it('y copies the groups to the clipboard, and says so', async () => {
    const writeText = vi.fn(() => Promise.resolve());
    Object.defineProperty(navigator, 'clipboard', { value: { writeText }, configurable: true });
    await openView();
    key('y');
    await waitFor(() => expect(screen.getByTestId('help-line').textContent).toMatch(/copied \d+ line\(s\) of text/));
    expect(writeText).toHaveBeenCalledWith(expect.stringContaining('SUBJ/NET CHECK-IN//'));
  });

  it('a message sent from here (out) has no QSL, done or reply keys', async () => {
    const core = new StubCore();
    core.writes = false; // it stays queued: the stub's write tick (stub.ts writeTick) would make it written
    core.handle({ cmd: 'compose_send', template: 'GENADMIN_SIMPLE', service: 'mars', routing: 'AAM492', to: 'AAM492', subj: 'S', remarks: 'T' });
    setup({ screen: 'MSG-VIEW', msg: 'AAM491-17' }, core);
    await screen.findByTestId('view-head');
    // #28 item 3: the tag and the corrected copy are in-box marks too, which the core refuses on it.
    for (const k of ['k', 'K', 'x', 'd', 'r', 't', 'c']) expect(screen.queryByTestId(`action-${k}`)).toBeNull();
    key('t');
    key('c');
    expect(screen.queryByTestId('panel-tag')).toBeNull();
    expect(screen.queryByTestId('f-tag')).toBeNull();
    expect(calls(core, 'tag')).toHaveLength(0);
    expect(calls(core, 'correct')).toHaveLength(0);
    expect(screen.getByTestId('view-state').textContent).toContain(expectedSheetText('out-state', { word: expectedSheetText('out-state-queued'), state: 'QUEUED' }));
  });

  it('#28 item 5: one Esc in the tag box closes it, and nothing is set; the next Esc goes back', async () => {
    const { core } = await openView();
    key('t');
    const box = await screen.findByTestId('f-tag');
    expect(document.activeElement).toBe(box);
    fireEvent.keyDown(box, { key: 'Escape' });
    await waitFor(() => expect(screen.queryByTestId('f-tag')).toBeNull());
    expect(screen.getByTestId('screen-id').textContent).toBe('MSG-VIEW');
    expect(calls(core, 'tag')).toHaveLength(0);
    key('Escape');
    await waitFor(() => expect(screen.getByTestId('screen-id').textContent).not.toBe('MSG-VIEW'));
  });

  it('#28: a modem decode has no K (the core gives it no receipt and would mark it QSL with no y); k stays', async () => {
    const core = new StubCore();
    core.practiceDecodes();
    const id = core.inbox.find((r) => r.unverified)!.id;
    setup({ screen: 'MSG-VIEW', msg: id }, core);
    await screen.findByTestId('view-head');
    expect(screen.queryByTestId('action-K')).toBeNull();
    expect(screen.getByTestId('action-k')).toBeTruthy();
    key('K');
    expect(calls(core, 'qsl')).toHaveLength(0);
  });

  it('fix/s3-core-qsl-noreceipt: qsl send=Y on a message that takes no receipt marks nothing (marked false); send=N marks (marked true)', () => {
    const core = new StubCore();
    core.practiceDecodes();
    const dec = core.inbox.find((r) => r.unverified)!;
    expect(core.handle({ cmd: 'qsl', id: dec.id, send: 'Y' })).toMatchObject({ ok: true, sent: false, marked: false, not_sent: 'an unverified modem decode takes no receipt; K the message the core read from it' });
    expect(dec.qsl).not.toContain(core.station);
    expect(core.handle({ cmd: 'qsl', id: dec.id, send: 'N' })).toMatchObject({ ok: true, marked: true });
    expect(dec.qsl).toContain(core.station);
  });

  it('a message the core does not have says so', async () => {
    setup({ screen: 'MSG-VIEW', msg: 'AAM499-1' });
    expect((await screen.findByTestId('view-error')).textContent).toMatch(/can't open AAM499-1: no message with that id/);
  });
});

describe('rows helpers', () => {
  it('message lines undo the core\'s \\r\\r\\n and drop trailing blank lines', () => {
    expect(messageLines('A\r\r\nB\r\r\n\n\n\n')).toEqual(['A', 'B']);
  });
  it('copy groups takes lines of three or more groups of four, else the text', () => {
    expect(groupLines('VZCZC\nABCD 1234 WXYZ\nHI')).toEqual({ lines: ['ABCD 1234 WXYZ'], groups: true });
    expect(groupLines('ONE\n\nTWO')).toEqual({ lines: ['ONE', 'TWO'], groups: false });
  });
});
