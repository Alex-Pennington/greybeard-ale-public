// B1 (W1 review): the selection is the operator's, by message id. An arrival never moves it; a
// selected message that leaves the list leaves nothing selected; nothing acts on a message the
// operator did not select. Arrivals are injected into the stub while a list is shown.
import { t as expectedSheetText } from '../../sheet';
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { App } from '../../App';
import type { CoreReply, CoreRequest } from '../../core/types';
import { StubCore, StubTransport, type Row } from '../../core/stub';
import type { FrameState } from '../../state/frame';
import { forgetRemembered } from './MsgList';
import { t } from '../../sheet';

afterEach(() => {
  cleanup();
  forgetRemembered();
});

function setup(initial: Partial<FrameState>, core = new StubCore()) {
  render(<App transport={new StubTransport(core, 0)} initial={{ screen: 'MAIN', ...initial }} />);
  return core;
}
const key = (k: string) => fireEvent.keyDown(window, { key: k });
const selected = (list: string) => document.querySelector(`[data-testid^="${list}-row-"][aria-selected="true"]`)?.getAttribute('data-id') ?? null;
const calls = (core: StubCore, cmd: string) => core.calls.filter((c) => c.cmd === cmd);
const LATER = { timeout: 3000 };

/** A Flash from AAM492 arrives: newest first, so it lands on row 0. */
function flash(core: StubCore, n: number): Row {
  const r: Row = { ...core.inbox[0], id: `AAM492-${n}`, from: 'AAM492', prec: 'Z', record: 10 + n, state: 'NEW', read: false, processed: false, discarded: false, qsl: [], events: [] };
  act(() => {
    core.inbox.unshift(r);
  });
  return r;
}

describe('MSG-INBOX', () => {
  it('opens with nothing selected, and nothing acts until the operator selects', async () => {
    const core = setup({ screen: 'MSG-INBOX' });
    await screen.findByTestId('inbox-row-0');
    expect(selected('inbox')).toBeNull();
    for (const k of ['x', 'k', 'e', 'Enter', 'K', 'r']) {
      key(k);
      expect(screen.getByTestId('help-line').textContent, k).toMatch(/pick a message first/);
    }
    expect(screen.queryByTestId('confirm')).toBeNull();
    for (const c of ['mark', 'qsl', 'export', 'get']) expect(calls(core, c), c).toHaveLength(0);
  });

  it('a Flash that arrives on row 0 never moves the selection; x acts on the one selected', async () => {
    const core = setup({ screen: 'MSG-INBOX' });
    await screen.findByTestId('inbox-row-0');
    key('ArrowDown');
    expect(selected('inbox')).toBe('AAM493-7');
    flash(core, 8);
    await waitFor(() => expect(screen.getByTestId('inbox-row-0').getAttribute('data-id')).toBe('AAM492-8'), LATER);
    expect(selected('inbox')).toBe('AAM493-7');
    key('x');
    await waitFor(() => expect(screen.getByTestId('help-line').textContent).toBe(expectedSheetText('do-mark.done', { id: 'AAM493-7', state: 'processed' })));
    expect(calls(core, 'mark').map((c) => c.id)).toEqual(['AAM493-7']);
    expect(core.inbox.find((m) => m.id === 'AAM492-8')!.processed).toBe(false);
  });

  it('a selected message that leaves the list leaves nothing selected, never its neighbour', async () => {
    const core = setup({ screen: 'MSG-INBOX' });
    await screen.findByTestId('inbox-row-0');
    key('ArrowDown');
    key('ArrowDown');
    expect(selected('inbox')).toBe('AAM494-2');
    act(() => {
      core.inbox[1].processed = true; // done elsewhere (gale-term on tty2)
    });
    flash(core, 9); // and the counters move, so the list reads again
    await waitFor(() => expect(document.querySelector('[data-id="AAM494-2"]')).toBeNull(), LATER);
    expect(selected('inbox')).toBeNull();
    key('x');
    expect(screen.getByTestId('help-line').textContent).toMatch(/pick a message first/);
    expect(calls(core, 'mark')).toHaveLength(0);
  });
});

describe('MSG-PENDING', () => {
  it('an arrival never moves the selection; x marks the one selected', async () => {
    const core = setup({ screen: 'MSG-PENDING', layer: 'station' });
    await screen.findByTestId('pending-row-0');
    expect(selected('pending')).toBeNull();
    key('x');
    expect(screen.getByTestId('help-line').textContent).toMatch(/pick a message first/);
    key('ArrowDown');
    expect(selected('pending')).toBe('AAM493-7');
    flash(core, 7);
    await waitFor(() => expect(screen.getByTestId('pending-row-0').getAttribute('data-id')).toBe('AAM492-7'), LATER);
    expect(selected('pending')).toBe('AAM493-7');
    key('x');
    await waitFor(() => expect(calls(core, 'mark').map((c) => c.id)).toEqual(['AAM493-7']));
    expect(core.inbox.find((m) => m.id === 'AAM492-7')!.processed).toBe(false);
  });
});

describe('MSG-OUTBOX', () => {
  it('refreshes an open Outbox when ARQ delivery is confirmed', async () => {
    class DeliveryCore extends StubCore {
      override handle(req: CoreRequest): CoreReply {
        const reply = super.handle(req);
        return req.cmd === 'status'
          ? { ...reply, delivered: this.outbox.filter((msg) => msg.core_state === 'delivered').length }
          : reply;
      }
    }
    const core = new DeliveryCore();
    core.writes = false;
    const to = core.inbox[0].from;
    core.handle({ cmd: 'compose_send', template: 'GENADMIN_SIMPLE', service: 'mars', routing: to, to, subj: 'ONE', remarks: 'T' });
    const message = core.outbox[0];
    message.core_state = 'written';
    setup({ screen: 'MSG-OUTBOX' }, core);
    expect((await screen.findByTestId('outbox-row-0')).getAttribute('data-state')).toBe('written');
    await waitFor(() => expect(screen.getByTestId('st-core').textContent).toBe(t('strip.core-up')));
    act(() => { message.core_state = 'delivered'; });
    await waitFor(() => {
      const row = screen.getByTestId('outbox-row-0');
      expect(row.getAttribute('data-state')).toBe('delivered');
      expect(row.textContent).toContain(expectedSheetText('out-state-delivered'));
      // The State cell never adds a delivery word beside "Delivered by 5066 ARQ"; the new profile's
      // Delivery mark says Delivered (arrived.on), not Unconfirmed.
      expect(row.querySelectorAll('td')[6].textContent).not.toContain('Unconfirmed');
      expect(row.querySelector('[data-mark="delivery"]')?.textContent).toBe(expectedSheetText('delivery-delivered'));
    }, LATER);
  });

  it('a new message queued above the selection never moves it; h holds the one selected', async () => {
    const core = new StubCore();
    core.writes = false; // it stays queued: the stub's write tick (stub.ts writeTick) would make it written, which h is not offered on
    core.handle({ cmd: 'compose_send', template: 'GENADMIN_SIMPLE', service: 'mars', routing: 'AAM492', to: 'AAM492', subj: 'ONE', remarks: 'T' });
    setup({ screen: 'MSG-OUTBOX' }, core);
    await screen.findByTestId('outbox-row-0');
    key('h');
    expect(screen.getByTestId('help-line').textContent).toMatch(/pick a message first/);
    key('ArrowDown');
    expect(selected('outbox')).toBe('AAM491-17');
    act(() => {
      core.handle({ cmd: 'compose_send', template: 'GENADMIN_SIMPLE', service: 'mars', routing: 'AAM493', to: 'AAM493', subj: 'TWO', remarks: 'T' });
    });
    await waitFor(() => expect(screen.getByTestId('outbox-row-0').getAttribute('data-id')).toBe('AAM491-18'), LATER);
    expect(selected('outbox')).toBe('AAM491-17');
    key('h');
    await waitFor(() => expect(calls(core, 'hold').map((c) => c.id)).toEqual(['AAM491-17']));
    expect(core.outbox.find((m) => m.id === 'AAM491-18')!.core_state).toBe('queued');
  });
});

describe('mark all in MSG-PENDING', () => {
  it('the question names the ids; one that arrives before the y is not marked', async () => {
    const core = setup({ screen: 'MSG-PENDING', layer: 'station' });
    await screen.findByTestId('pending-row-0');
    key('X');
    const q = await screen.findByTestId('confirm');
    expect(q.textContent).toContain('AAM493-7, AAM494-2, AAM495-11.');
    flash(core, 8);
    // The yes is a trusted key (the walk); here: Esc, and nothing was marked.
    fireEvent.keyDown(q, { key: 'Escape' });
    expect(calls(core, 'mark')).toHaveLength(0);
    expect(calls(core, 'mark_all')).toHaveLength(0);
  });
});
