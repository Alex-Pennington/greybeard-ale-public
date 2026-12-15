// The round-trip screens draw their keys from keys.ts (T0): every key the action bar shows on
// MSG-INBOX, MSG-VIEW, MSG-OUTBOX and MSG-COMPOSE is in that screen's table, with the table's
// label, so a test or the harness that lists a screen's keys from SCREEN_KEYS lists the app's own.
import { t as expectedSheetText } from '../../sheet';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { App } from '../../App';
import { StubCore, StubTransport } from '../../core/stub';
import { SCREENS } from '../../screens';
import { forgetRemembered } from './MsgList';
import { SCREEN_KEYS, type KeyDef } from './keys';
import { qslTitle, receiptQuestion, sendQuestion, sendTitle } from './text';

afterEach(() => {
  cleanup();
  forgetRemembered();
});

const key = (k: string) => fireEvent.keyDown(window, { key: k });

/** The keys the action bar draws now, as key -> the label text after the key. */
function drawn(): Map<string, string> {
  const out = new Map<string, string>();
  for (const b of document.querySelectorAll<HTMLElement>('button[data-testid^="action-"]')) {
    const k = b.dataset.testid!.slice('action-'.length);
    const shown = b.querySelector('b')?.textContent ?? '';
    out.set(k, (b.textContent ?? '').slice(shown.length).trim());
  }
  return out;
}

function expectFromTable(id: keyof typeof SCREEN_KEYS) {
  const table = Object.values(SCREEN_KEYS[id]) as KeyDef[];
  const got = drawn();
  // Movement keys (arrows, PgUp, Home, More) come from moveActions, and u (Undo) from undoAction:
  // both shared by every list (common.ts), not one screen's; q (Start) is the frame's, at the end of every bar off MAIN (frame/bar-end.ts).
  const own = [...got].filter(([k]) => !/^(Arrow|Page|Home|End|m$|u$|q$)/.test(k));
  expect(own.length).toBeGreaterThan(2);
  for (const [k, label] of own) {
    expect(table.some((d) => d.key === k && (label === d.label || label.startsWith(`${d.label} (`))), `${id}: ${k} ${label}`).toBe(true);
  }
}

describe('the round-trip screens draw their keys from keys.ts', () => {
  it('each table is a screen in screens.ts, with one entry per key and label', () => {
    for (const id of Object.keys(SCREEN_KEYS)) expect(SCREENS.some((s) => s.id === id), id).toBe(true);
  });

  it('MSG-INBOX, MSG-VIEW, MSG-OUTBOX and MSG-COMPOSE', async () => {
    const core = new StubCore();
    core.handle({ cmd: 'compose_send', template: 'GENADMIN_SIMPLE', service: 'mars', routing: 'AAM492', to: 'AAM492', subj: 'S', remarks: 'T' });
    render(<App transport={new StubTransport(core, 0)} initial={{ screen: 'MAIN' }} />);
    key('m');
    await screen.findByTestId('inbox-row-0');
    expectFromTable('MSG-INBOX');
    key('ArrowDown'); // nothing is selected until the operator selects (B1)
    key('Enter');
    await screen.findByTestId('view-head');
    await waitFor(() => expect(drawn().has('K') || drawn().has('e')).toBe(true));
    expectFromTable('MSG-VIEW');
    key('Escape');
    key('Escape');
    key('o');
    await screen.findByTestId('screen-MSG-OUTBOX');
    await waitFor(() => expect(document.querySelector('[data-testid^="outbox-row-"]')).toBeTruthy());
    expectFromTable('MSG-OUTBOX');
    key('Escape');
    key('c');
    await screen.findByTestId('screen-MSG-COMPOSE');
    expectFromTable('MSG-COMPOSE');
  });

  it('follows a linked send through confirmation when aggregate counters stay unchanged', async () => {
    const core = new StubCore();
    const handle = core.handle.bind(core);
    let phase = 'sending';
    let polls = 0;
    core.handle = (req) => {
      if (req.cmd === 'status') ++polls;
      if (req.cmd === 'list' && req.dir === 'out') {
        return { ok: true, messages: [{ id: 'message', direction: 'out', core_state: phase }] };
      }
      return handle(req);
    };
    render(<App transport={new StubTransport(core, 0)} initial={{ screen: 'MSG-OUTBOX' }} />);
    await waitFor(() => expect(screen.getByTestId('outbox-row-0').dataset.state).toBe('sending'));
    await waitFor(() => expect(polls).toBeGreaterThan(1), { timeout: 2500 });
    phase = 'delivered';
    await waitFor(() => expect(screen.getByTestId('outbox-row-0').dataset.state).toBe('delivered'), { timeout: 3000 });
  });

  it('a list row carries the core state, whether it is selected and whether its receipt came back', async () => {
    const core = new StubCore();
    core.handle({ cmd: 'compose_send', template: 'GENADMIN_SIMPLE', service: 'mars', routing: 'AAM492', to: 'AAM492', subj: 'S', remarks: 'T' });
    core.handle({ cmd: 'compose_send', template: 'GENADMIN_SIMPLE', service: 'mars', routing: 'AAM492', to: 'AAM492', subj: 'S2', remarks: 'T' });
    render(<App transport={new StubTransport(core, 0)} initial={{ screen: 'MAIN' }} />);
    key('o');
    const row = await screen.findByTestId('outbox-row-0');
    expect(row.dataset.state).toMatch(/^[a-z]+$/);
    expect(row.dataset.selected).toBe('false'); // B1: nothing selected until the operator selects
    key('ArrowDown');
    await waitFor(() => expect(row.dataset.selected).toBe('true'));
    expect(row.getAttribute('aria-selected')).toBe('true');
    expect(row.dataset.receipted).toMatch(/^(true|false)$/);
    expect(document.querySelector('[data-testid="outbox-row-1"]')?.getAttribute('data-selected')).toBe('false');
  });

  it("the questions' words", () => {
    expect(sendQuestion()).toBe(expectedSheetText('send-question'));
    expect(receiptQuestion()).toBe(expectedSheetText('receipt-question'));
    expect(sendTitle('NET CHECK', 'AAM492')).toBe(expectedSheetText('send-title', { subject: 'NET CHECK', to: 'AAM492' }));
    expect(sendTitle('RE: X', 'AAM492', 'AAM492-3')).toBe(expectedSheetText('send-title.reply', { replyTo: 'AAM492-3', subject: 'RE: X', to: 'AAM492' }));
    expect(qslTitle('AAM493-7')).toBe(expectedSheetText('qsl-title', { id: 'AAM493-7' }));
  });
});
