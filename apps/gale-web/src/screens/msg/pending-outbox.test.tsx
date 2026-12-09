// MSG-PENDING and MSG-OUTBOX rendered against the stub core: keys and mouse (jsdom events are untrusted, so
// a question opens here and its yes is proven in acts.test.ts and the Playwright walk).
import { screenDef } from '../../screens';
import { t as expectedSheetText } from '../../sheet';
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { App } from '../../App';
import { StubCore, StubTransport } from '../../core/stub';
import type { FrameState } from '../../state/frame';
import { forgetRemembered } from './MsgList';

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
const selected = (list: string) => document.querySelector(`[data-testid^="${list}-row-"][aria-selected="true"]`)?.getAttribute('data-id') ?? undefined;

const pendingCount = (n: number) => expectedSheetText('pending-counts-needs-action') + ' ' + n;
const outboxState = (state: 'written' | 'held') => expectedSheetText('out-state', {
  state: state.toUpperCase(), word: expectedSheetText(`out-state-${state}`),
});
const markAllLine = (n: number, list: 'pending' | 'errors', state: 'processed' | 'discarded') =>
  expectedSheetText('ask-mark-all.lines', {
    n, list: expectedSheetText(`ask-mark-all.list-${list}`), state: expectedSheetText(`ask-mark-all.state-${state}`),
  });

describe('MSG-PENDING (Station layer)', () => {
  it('is not open in Operate: p and F4 say press F8 first', async () => {
    setup();
    key('p');
    expect(screen.getByTestId('screen-id').textContent).toBe('MAIN');
    expect(screen.getByTestId('help-line').textContent).toBe(expectedSheetText('note.station-only', { what: screenDef('MSG-PENDING').label }));
    key('F4');
    expect(screen.getByTestId('screen-id').textContent).toBe('MAIN');
  });

  it('F8 then p: two lists, counts on top; Tab moves between them; X and D ask with the count', async () => {
    const { core } = setup();
    key('F8');
    key('p');
    await screen.findByTestId('pending-row-0');
    expect(screen.getByTestId('pending-counts-needs-action').textContent).toBe(pendingCount(3));
    expect(screen.getByTestId('pending-counts-format-errors').textContent).toBe(expectedSheetText('pending-counts-format-errors') + ' 1');
    expect(screen.getByTestId('errors-row-0').textContent).toContain('no BT line');
    expect(screen.getByTestId('action-X')).toBeTruthy();
    expect(screen.queryByTestId('action-D')).toBeNull();
    key('X');
    await waitFor(() => expect(screen.getByTestId('confirm').textContent).toContain(markAllLine(3, 'pending', 'processed') + expectedSheetText('ask-mark-all.ids', { ids: 'AAM493-7, AAM494-2, AAM495-11' })));
    fireEvent.keyDown(screen.getByTestId('confirm'), { key: 'Enter' });
    key('Tab');
    expect(screen.getByTestId('list-head-1').className).toMatch(/listHeadOn/);
    key('D');
    await waitFor(() => expect(screen.getByTestId('confirm').textContent).toContain(markAllLine(1, 'errors', 'discarded')));
    expect(screen.getByTestId('confirm').textContent).toContain(expectedSheetText('ask-mark-all.question-errors'));
    fireEvent.mouseDown(screen.getByTestId('confirm-yes'));
    expect(screen.getByTestId('confirm')).toBeTruthy();
    expect(calls(core, 'mark_all')).toHaveLength(0);
  });

  it('walk defect 5: the header counts a written message under Waiting, as the strip does, and names it', async () => {
    const core = new StubCore();
    core.handle({ cmd: 'compose_send', template: 'GENADMIN_SIMPLE', service: 'mars', routing: 'AAM492', to: 'AAM492', subj: 'S', remarks: 'T' });
    core.outbox[core.outbox.length - 1].core_state = 'written';
    setup({ screen: 'MSG-OUTBOX' }, core);
    await waitFor(() => expect(screen.getByTestId('outbox-row-0').textContent).toContain(outboxState('written')));
    await waitFor(() => expect(screen.getByTestId('outbox-counts').textContent).toBe(expectedSheetText('outbox-counts', {
      waiting: 1, written: expectedSheetText('outbox-counts.written', { n: 1 }), held: 0, failed: 0, unacked: '', receipted: '',
    })));
    expect(screen.getByTestId('st-queued').textContent).toBe(expectedSheetText('strip.waiting', { n: 1 }));
  });

  it('W1 review leftover 3: a selected message that leaves either list leaves nothing selected, and stays unselected when it comes back', async () => {
    const { core } = setup();
    key('F8');
    key('p');
    await screen.findByTestId('pending-row-0');
    key('ArrowDown');
    expect(selected('pending')).toBe('AAM493-7');
    // Done elsewhere (not by this screen): gone from the list on the next read.
    core.inbox[0].processed = true;
    core.inbox[0].state = 'PROC';
    key('g');
    await waitFor(() => expect(screen.getByTestId('pending-counts').textContent).toContain(pendingCount(2)));
    expect(selected('pending')).toBeUndefined();
    // Back again (marked new elsewhere): it shows, and nothing is selected; x refuses.
    core.inbox[0].processed = false;
    core.inbox[0].state = 'NEW';
    key('g');
    await waitFor(() => expect(screen.getByTestId('pending-counts').textContent).toContain(pendingCount(3)));
    expect(selected('pending')).toBeUndefined();
    key('x');
    expect(screen.getByTestId('help-line').textContent).toMatch(/pick a message first/);
    expect(calls(core, 'mark')).toHaveLength(0);
    // The same on the format errors list.
    key('Tab');
    key('ArrowDown');
    expect(selected('errors')).toBe('AAM496-3');
    core.errorRows[0].discarded = true;
    key('g');
    await waitFor(() => expect(screen.getByTestId('pending-counts-format-errors').textContent).toBe(expectedSheetText('pending-counts-format-errors') + ' 0'));
    core.errorRows[0].discarded = false;
    key('g');
    await waitFor(() => expect(screen.getByTestId('pending-counts-format-errors').textContent).toBe(expectedSheetText('pending-counts-format-errors') + ' 1'));
    expect(selected('errors')).toBeUndefined();
    key('d');
    expect(screen.getByTestId('help-line').textContent).toMatch(/pick a message first/);
    expect(calls(core, 'mark')).toHaveLength(0);
  });

  it('F8 back to Operate closes it', async () => {
    setup();
    key('F8');
    key('p');
    await screen.findByTestId('pending-row-0');
    key('F8');
    expect(screen.getByTestId('screen-id').textContent).toBe('MAIN');
  });
});

describe('MSG-OUTBOX', () => {
  it('o opens it; a queued message shows with its place; h holds at once, x asks; l and R are refused off the pinned route', async () => {
    const core = new StubCore();
    core.writes = false; // it stays queued: the stub's write tick (stub.ts writeTick) would make it written, which h refuses
    core.handle({ cmd: 'compose_send', template: 'GENADMIN_SIMPLE', service: 'mars', routing: 'AAM492', to: 'AAM492', subj: 'S', remarks: 'T' });
    setup({}, core);
    key('o');
    await screen.findByTestId('outbox-row-0');
    expect(screen.getByTestId('outbox-row-0').textContent).toMatch(/AAM491-17.*#1.*Waiting \(QUEUED\)/);
    key('h');
    expect(screen.getByTestId('help-line').textContent).toMatch(/pick a message first/); // nothing selected yet (B1)
    key('ArrowDown');
    key('h');
    await waitFor(() => expect(screen.getByTestId('outbox-row-0').textContent).toContain(outboxState('held')));
    expect(screen.queryByTestId('confirm')).toBeNull();
    expect(screen.getByTestId('help-line').textContent).toBe(expectedSheetText('do-hold.done', { id: 'AAM491-17', state: 'held' }));
    key('x');
    await waitFor(() => expect(screen.getByTestId('confirm').textContent).toContain(expectedSheetText('ask-cancel.title', { id: 'AAM491-17' })));
    fireEvent.keyDown(screen.getByTestId('confirm'), { key: 'n' });
    core.modem = 'STANAG 5066 node';
    for (const k of ['r', 'a']) {
      key(k);
      await waitFor(() => expect(screen.getByTestId('help-line').textContent).toBe(expectedSheetText('confirm.refused', {
        refused: expectedSheetText(k === 'r' ? 'ask-release.refused' : 'ask-requeue.refused'),
        why: expectedSheetText('gate.route-not-wav', { route: core.modem }),
      })));
    }
    expect(calls(core, 'hold')).toHaveLength(1);
    for (const c of ['cancel', 'release', 'requeue']) expect(calls(core, c)).toHaveLength(0);
  });

  it('W1 review leftover 3: a selected message the find box hides, or the core drops, stays unselected when it shows again', async () => {
    const core = new StubCore();
    core.writes = false; // both stay queued, so dropping one moves the queued count (stub.ts writeTick would make them written)
    for (const to of ['AAM492', 'AAM493']) core.handle({ cmd: 'compose_send', template: 'GENADMIN_SIMPLE', service: 'mars', routing: to, to, subj: 'S', remarks: 'T' });
    setup({ screen: 'MSG-OUTBOX' }, core);
    await screen.findByTestId('outbox-row-1');
    key('ArrowDown');
    expect(selected('outbox')).toBe('AAM491-18');
    // The find box hides it, then shows it again.
    fireEvent.change(screen.getByTestId('filter'), { target: { value: 'AAM491-17' } });
    await waitFor(() => expect(screen.queryByTestId('outbox-row-1')).toBeNull());
    expect(selected('outbox')).toBeUndefined();
    fireEvent.change(screen.getByTestId('filter'), { target: { value: '' } });
    await screen.findByTestId('outbox-row-1');
    expect(selected('outbox')).toBeUndefined();
    // The core drops it, then has it again.
    key('ArrowDown');
    expect(selected('outbox')).toBe('AAM491-18');
    // Dropped: the queued count moves 2 to 1, so the list reads itself again.
    let row = core.outbox[0];
    await act(async () => {
      row = core.outbox.shift()!;
    });
    await waitFor(() => expect(document.querySelector('[data-id="AAM491-18"]')).toBeNull(), { timeout: 2500 });
    expect(selected('outbox')).toBeUndefined();
    // Back: 1 to 2.
    await act(async () => {
      core.outbox.unshift(row);
    });
    await waitFor(() => expect(document.querySelector('[data-id="AAM491-18"]')).not.toBeNull(), { timeout: 2500 });
    expect(selected('outbox')).toBeUndefined();
    key('h');
    expect(screen.getByTestId('help-line').textContent).toMatch(/pick a message first/);
    expect(calls(core, 'hold')).toHaveLength(0);
  });

  it('#28 item 4: a key is offered only on a message the core takes it for: a written one has no h or l', async () => {
    const core = new StubCore();
    core.handle({ cmd: 'compose_send', template: 'GENADMIN_SIMPLE', service: 'mars', routing: 'AAM492', to: 'AAM492', subj: 'S', remarks: 'T' });
    core.outbox[0].core_state = 'written';
    setup({ screen: 'MSG-OUTBOX' }, core);
    await screen.findByTestId('outbox-row-0');
    // Nothing selected: every key is offered and says to pick one.
    for (const k of ['h', 'r', 'x', 'a']) expect(screen.getByTestId(`action-${k}`)).toBeTruthy();
    key('ArrowDown');
    await waitFor(() => expect(screen.queryByTestId('action-h')).toBeNull());
    expect(screen.queryByTestId('action-r')).toBeNull();
    expect(screen.getByTestId('action-x')).toBeTruthy();
    expect(screen.getByTestId('action-a')).toBeTruthy();
    key('h');
    key('r');
    expect(calls(core, 'hold')).toHaveLength(0);
    expect(calls(core, 'release')).toHaveLength(0);
  });

  it('#28 item 4: the stub refuses what the core refuses, in its words', () => {
    const core = new StubCore();
    core.handle({ cmd: 'compose_send', template: 'GENADMIN_SIMPLE', service: 'mars', routing: 'AAM492', to: 'AAM492', subj: 'S', remarks: 'T' });
    const m = core.outbox[0];
    m.core_state = 'written';
    expect(core.handle({ cmd: 'hold', id: m.id })).toMatchObject({ ok: false, error: `${m.id} is written; only queued traffic can be held` });
    expect(m.core_state).toBe('written');
    m.core_state = 'queued';
    expect(core.handle({ cmd: 'release', id: m.id })).toMatchObject({ ok: false, error: `${m.id} is queued, not held` });
    expect(core.handle({ cmd: 'requeue', id: m.id })).toMatchObject({ ok: false });
    m.core_state = 'acked';
    expect(core.handle({ cmd: 'cancel', id: m.id })).toMatchObject({ ok: false });
    // The in-box marks take a message received only (api_inbox.cpp incoming).
    for (const req of [{ cmd: 'tag', text: 'X' }, { cmd: 'correct', body: 'X' }, { cmd: 'qsl' }, { cmd: 'mark', state: 'processed' }]) {
      expect(core.handle({ ...req, id: m.id })).toMatchObject({ ok: false, error: 'that message is one this station sent; the in-box marks are for messages received' });
    }
  });

  it('nothing sent yet says so', async () => {
    setup({ screen: 'MSG-OUTBOX' });
    expect((await screen.findByTestId('outbox-empty')).textContent).toBe(expectedSheetText('outbox-empty'));
  });
});
