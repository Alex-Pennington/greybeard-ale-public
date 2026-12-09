// UI review Phase 7, E4 and E16 (docs/ui-review/PLAN.md, Choices made): the new profile's OUTBOX has one
// "Arrived?" column group with three marks (the frame ACK, delivery, the station receipt), MSG-VIEW of a
// message sent has the same three in a block, and MSG-VIEW's head is written as the message heading
// (precedence and DTG, from, to; AM 6 Net Plan Annex J, J.1.3, Table J-1, format lines 5 to 7). classic
// keeps its State and Station receipt columns and its head lines.
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { App } from '../../App';
import { StubCore, StubTransport } from '../../core/stub';
import type { FrameState } from '../../state/frame';
import { setProfile as setSheetProfile, t } from '../../sheet';
import type { Profile } from '../../sheet';
import { forgetRemembered } from './MsgList';
import { ackMark, arrivedOn, deliveryMark, headingOn, receiptMark, whenText } from './rows';

afterEach(() => {
  cleanup();
  forgetRemembered();
  setProfile(null);
});

/** The profile the box shows: the sheet for the words, the core's screen-profile row for the app. */
let shown: Profile | null = null;
function setProfile(p: Profile | null) {
  shown = p;
  setSheetProfile(p);
}
function setup(initial: Partial<FrameState>, core: StubCore) {
  if (shown === 'classic') core.settings.op.op['screen-profile'] = 'classic:en';
  render(<App transport={new StubTransport(core, 0)} initial={{ screen: 'MAIN', ...initial }} />);
}
function sentRow(core: StubCore, to: string, state: 'sent' | 'unacked' | 'acked' | 'queued') {
  core.handle({ cmd: 'compose_send', template: 'GENADMIN_SIMPLE', service: 'mars', routing: to, to, subj: 'S', remarks: 'T' });
  const m = core.outbox[0];
  m.core_state = state;
  return m;
}
async function receipted(state: 'unacked' | 'acked') {
  const core = new StubCore();
  core.receiptBackMs = 0;
  const m = sentRow(core, 'AAM492', state);
  core.receiptComesBack(m);
  await new Promise((r) => setTimeout(r, 10));
  return { core, m };
}
const mark = (row: HTMLElement, which: string) => row.querySelector(`[data-mark="${which}"]`)?.textContent;
const at = Date.UTC(2026, 10, 25, 4, 11) / 1000;

describe('the three marks, each from its own core field', () => {
  it('the frame ACK mark: acked is yes, unacked is no, any other state is a dash', () => {
    expect(ackMark({ core_state: 'acked' })).toBe(t('arrived-yes'));
    expect(ackMark({ core_state: 'unacked' })).toBe(t('arrived-no'));
    for (const s of ['queued', 'sent', 'written', 'failed', 'delivered']) expect(ackMark({ core_state: s })).toBe('-');
  });
  it('the delivery mark: delivered, ARQ delivered, then delivery_state; a dash for none', () => {
    expect(deliveryMark({ delivered: true })).toBe(t('delivery-delivered'));
    expect(deliveryMark({ core_state: 'delivered' })).toBe(t('delivery-delivered'));
    expect(deliveryMark({ delivery_state: 'forward_queued' })).toBe(t('delivery-forward_queued'));
    expect(deliveryMark({ delivery_state: 'next_hop_receipted' })).toBe(t('delivery-next_hop_receipted'));
    expect(deliveryMark({ delivery_state: 'unconfirmed' })).toBe(t('delivery-unconfirmed'));
    expect(deliveryMark({})).toBe('-');
  });
  it('the receipt mark: who and when from the core receipt, else a dash; a frame ACK alone is not one', () => {
    expect(receiptMark({ id: 'X', core_state: 'acked', receipted: false, receipt: null })).toBe('-');
    expect(receiptMark({ id: 'X', core_state: 'unacked', receipted: true, receipt: { by: 'AAM492', at, receipt_id: 'AAM492-9' } }))
      .toBe(t('receipt-by', { by: 'AAM492', when: whenText(at) }));
  });
  it('the profiles carry the switches: new on, classic off', () => {
    setProfile('new');
    expect([arrivedOn(), headingOn()]).toEqual([true, true]);
    setProfile('classic');
    expect([arrivedOn(), headingOn()]).toEqual([false, false]);
  });
});

describe('MSG-OUTBOX (new profile)', () => {
  beforeEach(() => setProfile('new'));
  it('heads the three marks under Arrived?, in the order frame ACK, delivery, station receipt; no Station receipt column of its own', async () => {
    const core = new StubCore();
    sentRow(core, 'AAM492', 'sent');
    setup({ screen: 'MSG-OUTBOX' }, core);
    await screen.findByTestId('outbox-row-0');
    expect(screen.getByTestId('msg-list-group').textContent).toBe(t('arrived-col'));
    expect(screen.getByTestId('msg-list-group').getAttribute('colspan')).toBe('3');
    const heads = screen.getAllByTestId('msg-list-head').map((h) => h.textContent);
    expect(heads.slice(-3)).toEqual([t('arrived-ack'), t('arrived-delivery'), t('arrived-receipt')]);
    expect(heads.filter((h) => h === t('arrived-receipt'))).toHaveLength(1);
  });
  it('a receipted row with no frame ACK: no, Next hop receipted, who and when; State is the link state alone', async () => {
    const { core, m } = await receipted('unacked');
    setup({ screen: 'MSG-OUTBOX' }, core);
    const row = await screen.findByTestId('outbox-row-0');
    expect(mark(row, 'ack')).toBe(t('arrived-no'));
    expect(mark(row, 'delivery')).toBe(t('delivery-next_hop_receipted'));
    expect(mark(row, 'receipt')).toBe(t('receipt-by', { by: 'AAM492', when: whenText(m.receipt?.at) }));
    expect(row.querySelectorAll('td')[6].textContent).toBe(t('out-state', { word: t('out-state-unacked'), state: 'UNACKED' }));
    fireEvent.keyDown(window, { key: 'ArrowDown' });
    expect(screen.getByTestId('outbox-state-help').textContent).toContain(t('receipt-help-unacked', { by: t('receipt-by', { by: 'AAM492', when: whenText(m.receipt?.at) }) }));
  });
  it('a frame ACK with no receipt: yes, Unconfirmed, a dash; the help names the mark under Arrived?', async () => {
    const core = new StubCore();
    const m = sentRow(core, 'AAM492', 'acked');
    setup({ screen: 'MSG-OUTBOX' }, core);
    const row = await screen.findByTestId('outbox-row-0');
    expect(mark(row, 'ack')).toBe(t('arrived-yes'));
    expect(mark(row, 'delivery')).toBe(t('delivery-unconfirmed'));
    expect(mark(row, 'receipt')).toBe('-');
    fireEvent.keyDown(window, { key: 'ArrowDown' });
    const help = screen.getByTestId('outbox-state-help').textContent ?? '';
    expect(help).toContain(m.id);
    expect(help).toContain(t('out-state-help-acked'));
    expect(t('out-state-help-acked')).toContain(t('arrived-col'));
    expect(t('out-state-help-acked')).not.toMatch(/Receipt column/);
  });
  it('a row not yet sent: dashes for the frame ACK and the receipt', async () => {
    const core = new StubCore();
    core.writes = false;
    sentRow(core, 'AAM492', 'queued');
    setup({ screen: 'MSG-OUTBOX' }, core);
    const row = await screen.findByTestId('outbox-row-0');
    expect(mark(row, 'ack')).toBe('-');
    expect(mark(row, 'receipt')).toBe('-');
  });
});

describe('MSG-OUTBOX (classic)', () => {
  beforeEach(() => setProfile('classic'));
  it('keeps one Station receipt column and draws no Arrived? group', async () => {
    const { core } = await receipted('unacked');
    setup({ screen: 'MSG-OUTBOX' }, core);
    const row = await screen.findByTestId('outbox-row-0');
    expect(screen.queryByTestId('msg-list-group')).toBeNull();
    expect(screen.getAllByTestId('msg-list-head').map((h) => h.textContent).at(-1)).toBe(t('msg-col-receipt'));
    expect(row.querySelector('[data-mark]')).toBeNull();
  });
});

describe('MSG-VIEW, a message sent (new profile)', () => {
  beforeEach(() => setProfile('new'));
  it('draws Arrived? with the three marks; the head no longer holds the receipt and delivery lines', async () => {
    const { core, m } = await receipted('acked');
    setup({ screen: 'MSG-VIEW', msg: m.id }, core);
    await waitFor(() => expect(screen.getByTestId('view-mark-receipt').textContent)
      .toBe(t('receipt-by', { by: 'AAM492', when: whenText(m.receipt?.at) }) + t('view-receipt.row', { row: m.receipt!.receipt_id })));
    expect(screen.getByTestId('view-arrived-title').textContent).toBe(t('arrived-col'));
    expect(screen.getByTestId('view-mark-ack').textContent).toBe(t('arrived-yes'));
    expect(screen.getByTestId('view-mark-delivery').textContent).toBe(t('delivery-next_hop_receipted'));
    expect(screen.getByTestId('view-mark-ack-label').textContent).toBe(t('arrived-ack'));
    expect(screen.getByTestId('view-mark-delivery-label').textContent).toBe(t('arrived-delivery'));
    expect(screen.getByTestId('view-mark-receipt-label').textContent).toBe(t('arrived-receipt'));
    expect(screen.queryByTestId('view-receipt')).toBeNull();
    expect(screen.queryByTestId('view-delivery')).toBeNull();
  });
  it('no receipt yet: none yet', async () => {
    const core = new StubCore();
    const m = sentRow(core, 'AAM492', 'unacked');
    setup({ screen: 'MSG-VIEW', msg: m.id }, core);
    await waitFor(() => expect(screen.getByTestId('view-mark-receipt').textContent).toBe(t('view-receipt.none')));
    expect(screen.getByTestId('view-mark-ack').textContent).toBe(t('arrived-no'));
  });
  it('a message received has no Arrived? block', async () => {
    const core = new StubCore();
    setup({ screen: 'MSG-VIEW', msg: core.inbox[0].id }, core);
    await screen.findByTestId('view-heading');
    expect(screen.queryByTestId('view-arrived')).toBeNull();
  });
});

describe('MSG-VIEW, the head', () => {
  it('new: the heading holds precedence, DTG, from, to, in that order; the rest of the head follows without them', async () => {
    setProfile('new');
    const core = new StubCore();
    const row = core.inbox[0];
    setup({ screen: 'MSG-VIEW', msg: row.id }, core);
    const heading = await screen.findByTestId('view-heading');
    const ids = [...heading.querySelectorAll('[data-testid]')].map((e) => e.getAttribute('data-testid'));
    expect(ids).toEqual([
      'view-head-prec-label', 'view-head-prec', 'view-head-dtg-label', 'view-head-dtg',
      'view-head-from-label', 'view-from', 'view-head-to-label', 'view-to',
    ]);
    expect(screen.getByTestId('view-head-prec-label').textContent).toBe(t('view-head-prec-label'));
    expect(screen.getByTestId('view-head-prec').textContent).toMatch(/\([RPOZ]\)$/);
    expect(screen.getByTestId('view-from').textContent).toBe(row.from);
    expect(screen.getByTestId('view-to').textContent).toBe(row.to);
    const head = screen.getByTestId('view-head');
    expect(head.contains(screen.getByTestId('view-from'))).toBe(false);
    expect(head.contains(screen.getByTestId('view-head-dtg'))).toBe(false);
    expect(head.contains(screen.getByTestId('view-head-record'))).toBe(true);
    expect(head.contains(screen.getByTestId('view-state'))).toBe(true);
    expect(heading.compareDocumentPosition(head) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });
  it('classic: no heading block; DTG, From and To stay in the head in today\'s order', async () => {
    setProfile('classic');
    const core = new StubCore();
    setup({ screen: 'MSG-VIEW', msg: core.inbox[0].id }, core);
    const head = await screen.findByTestId('view-head');
    expect(screen.queryByTestId('view-heading')).toBeNull();
    expect(screen.queryByTestId('view-head-prec')).toBeNull();
    const ids = [...head.querySelectorAll('[data-testid]')].map((e) => e.getAttribute('data-testid'));
    expect(ids.slice(0, 10)).toEqual([
      'view-head-record-label', 'view-head-record', 'view-head-dtg-label', 'view-head-dtg', 'view-head-received-label', 'view-head-received',
      'view-head-stored-label', 'view-head-stored', 'view-head-from-label', 'view-from',
    ]);
  });
  it('new, a message sent: the heading names From and To for it too', async () => {
    setProfile('new');
    const core = new StubCore();
    const m = sentRow(core, 'AAM492', 'sent');
    setup({ screen: 'MSG-VIEW', msg: m.id }, core);
    await waitFor(() => expect(screen.getByTestId('view-to').textContent).toBe('AAM492'));
    expect(screen.getByTestId('view-heading').contains(screen.getByTestId('view-from'))).toBe(true);
  });
});
