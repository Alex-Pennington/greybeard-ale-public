// The receipt back (core branch fix/s3-core-receipt-back, docs/api.md "A receipt back: receipted"):
// an out row says whether the far station's QSL receipt came back, by whom and when, apart from the
// frame ACK; the receipt's own row says which message it receipts; get's `reception` block shows on
// a received row's details with no frequency in it.
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { App } from '../../App';
import { StubCore, StubTransport } from '../../core/stub';
import type { FrameState } from '../../state/frame';
import { forgetRemembered } from './MsgList';
import { countsText } from '../../frame/parts';
import { outboxCounts } from './Outbox';
import { isReceipted, outStateHelp, receiptText, receptionLines, stateTone } from './rows';

afterEach(() => {
  cleanup();
  forgetRemembered();
});

function setup(initial: Partial<FrameState>, core: StubCore) {
  render(<App transport={new StubTransport(core, 0)} initial={{ screen: 'MAIN', ...initial }} />);
}
/** A message composed to `to` and marked sent; the row filed (the newest). */
function sentRow(core: StubCore, to: string) {
  core.handle({ cmd: 'compose_send', template: 'GENADMIN_SIMPLE', service: 'mars', routing: to, to, subj: 'S', remarks: 'T' });
  const m = core.outbox[0];
  m.core_state = 'sent';
  return m;
}
/** A message sent, then its receipt came back (the stub's round trip, run at once). */
async function receiptedCore(linkState: 'sent' | 'unacked' | 'acked' = 'unacked'): Promise<{ core: StubCore; out: string; back: string }> {
  const core = new StubCore();
  core.receiptBackMs = 0;
  const m = sentRow(core, 'AAM492');
  m.core_state = linkState;
  core.receiptComesBack(m);
  await new Promise((r) => setTimeout(r, 10));
  return { core, out: m.id, back: m.receipt!.receipt_id };
}

describe('the receipt on a row', () => {
  const at = Date.UTC(2026, 10, 25, 4, 11) / 1000;
  const m = { id: 'STA-A-7', core_state: 'unacked', receipted: true, receipt: { by: 'STA-B', at, receipt_id: 'CHAT-1' } };
  it('says who and when, and keeps the station receipt distinct from a frame ACK', () => {
    expect(isReceipted(m)).toBe(true);
    expect(receiptText(m)).toBe('Station receipt (QSL) from STA-B at 2026-11-25 04:11Z');
    expect(outStateHelp(m)).toMatch(/Station receipt \(QSL\) from STA-B at 2026-11-25 04:11Z; no frame ACK came back/);
    expect(outStateHelp(m)).not.toMatch(/send it again/);
    expect(stateTone({ ...m, direction: 'out' })).toBe('qsl');
  });
  it('an unreceipted row says nothing of it and keeps its own help', () => {
    const n = { id: 'X', core_state: 'unacked', receipted: false, receipt: null };
    expect(isReceipted(n)).toBe(false);
    expect(receiptText(n)).toBe('-');
    expect(receiptText(n, 'none yet')).toBe('none yet');
    expect(outStateHelp(n)).toMatch(/no frame ACK came back/);
  });
});

describe('the reception lines', () => {
  const r = { report: 'controller', service: 'S', channel: 'PRAC-A', radio: 'ft897d', waveform: '110A', mode: '600S', rate_bps: 600, interleave: 'L', quality_db: 14, start_utc: '2026-11-25T04:10:00Z', end_utc: '2026-11-25T04:10:09Z' };
  it('names the channel label, waveform, mode, rate, interleave, quality and times', () => {
    const t = receptionLines(r).join('\n');
    for (const re of [/Channel +PRAC-A/, /Waveform +110A/, /Mode +600S/, /Data rate +600 bps/, /Interleave +long \(L\)/, /Quality +14 dB/, /Started +2026-11-25T04:10:00Z/, /Ended +2026-11-25T04:10:09Z/, /Reported by +the station controller/]) expect(t).toMatch(re);
  });
  it('gives the quality note when there is no figure, and why when nothing reported', () => {
    expect(receptionLines({ ...r, quality_db: null, quality_note: 'the modem does not report quality' }).join('\n')).toMatch(/Quality +the modem does not report quality/);
    const none = receptionLines({ report: 'none', why: 'no controller report', service: 'S', channel: null, mode: null, rate_bps: null, interleave: null, quality_db: null, start_utc: null, end_utc: null }).join('\n');
    expect(none).toMatch(/Reported by +nothing: no controller report/);
    expect(none).toMatch(/Channel +-$/m);
    expect(none).toMatch(/Data rate +-$/m);
  });
  it('shows no frequency even if one slipped in, and nothing when the block is absent', () => {
    expect(receptionLines({ ...r, channel: '7102.5 kHz' }).join('\n')).not.toMatch(/7102/);
    expect(receptionLines(null)).toEqual([]);
  });
});

describe('OUTBOX and MSG-VIEW, with the stub', () => {
  it('OUTBOX: the receipted row names who and when beside the link state; the help line describes a station receipt', async () => {
    const { core, out } = await receiptedCore('unacked');
    setup({ screen: 'MSG-OUTBOX' }, core);
    await screen.findByTestId('outbox-row-0');
    const row = screen.getByTestId('outbox-row-0').textContent ?? '';
    expect(row).toContain('No frame ACK (UNACKED) · Next hop receipted');
    expect(row).toMatch(/Station receipt \(QSL\) from AAM492 at \d{4}-\d\d-\d\d \d\d:\d\dZ/);
    fireEvent.keyDown(window, { key: 'ArrowDown' });
    expect(screen.getByTestId('outbox-state-help').textContent).toContain(`${out}: Station receipt (QSL) from AAM492`);
  });
  it('OUTBOX: a row with no receipt shows a dash', async () => {
    const core = new StubCore();
    sentRow(core, 'AAM492');
    setup({ screen: 'MSG-OUTBOX' }, core);
    await screen.findByTestId('outbox-row-0');
    expect(screen.getByTestId('outbox-row-0').textContent).not.toMatch(/Receipted/);
  });
  it('MSG-VIEW out: State is the link, Receipt (QSL) is its own line, with the receipt row', async () => {
    const { core, out, back } = await receiptedCore('acked');
    setup({ screen: 'MSG-VIEW', msg: out }, core);
    await waitFor(() => expect(screen.getByTestId('view-receipt').textContent).toMatch(/^Station receipt \(QSL\) from AAM492 at /));
    expect(screen.getByTestId('view-receipt').textContent).toContain(`its row ${back}`);
    expect(screen.getByTestId('view-delivery').textContent).toBe('Next hop receipted');
    expect(screen.getByTestId('view-state').textContent).toMatch(/^Frame ACK received \(ACKED\)/);
  });
  it('MSG-VIEW out, no receipt yet: says none yet', async () => {
    const core = new StubCore();
    const m = sentRow(core, 'AAM492');
    setup({ screen: 'MSG-VIEW', msg: m.id }, core);
    await waitFor(() => expect(screen.getByTestId('view-receipt').textContent).toBe('none yet'));
  });
  it('MSG-VIEW on the receipt row: says which message it receipts, and PROPS shows how it was heard', async () => {
    const { core, out, back } = await receiptedCore('sent');
    setup({ screen: 'MSG-VIEW', msg: back }, core);
    await waitFor(() => expect(screen.getByTestId('view-receipt-for').textContent).toMatch(new RegExp(`^${out}`)));
    expect(screen.queryByTestId('view-receipt')).toBeNull();
    fireEvent.click(screen.getByTestId('tab-PROPS'));
    const pane = screen.getByTestId('view-pane').textContent ?? '';
    expect(pane).toMatch(/How it was heard/);
    expect(pane).toMatch(/Channel +PRAC-A/);
    expect(pane).toMatch(/Waveform +110A/);
    expect(pane).toMatch(/Data rate +600 bps/);
    expect(pane).toMatch(/Quality +the modem does not report quality/);
    expect(pane).not.toMatch(/kHz|MHz/);
  });
  it('MSG-VIEW out: the details carry no reception block', async () => {
    const { core, out } = await receiptedCore('sent');
    setup({ screen: 'MSG-VIEW', msg: out }, core);
    await screen.findByTestId('view-receipt');
    fireEvent.click(screen.getByTestId('tab-PROPS'));
    expect(screen.getByTestId('view-pane').textContent).not.toMatch(/How it was heard/);
  });
});

describe('the counts and R on a receipted row', () => {
  it('No frame ACK counts the ones with no receipt, and Receipted N follows; an older core gives only unacked', () => {
    expect(outboxCounts({ queued: 0, unacked: 3, unacked_not_receipted: 1, receipted: 2 })).toMatch(/No frame ACK 1 \(R sends them again\)   Receipted 2$/);
    expect(outboxCounts({ queued: 0, unacked: 2, unacked_not_receipted: 0, receipted: 2 })).not.toMatch(/No frame ACK/);
    expect(outboxCounts({ queued: 0, unacked: 2 })).toMatch(/No frame ACK 2/);
    expect(countsText({ received: 1, acked: 0, unacked: 3, unacked_not_receipted: 1, receipted: 2 })).toBe('in 1  acked 0  no frame ACK 1  receipted 2');
    expect(countsText({ received: 1, unacked: 2 })).toBe('in 1  acked 0  no frame ACK 2');
  });
  it('the stub carries both counts', async () => {
    const { core } = await receiptedCore('unacked');
    sentRow(core, 'AAM493').core_state = 'unacked';
    expect(core.handle({ cmd: 'status' })).toMatchObject({ unacked: 2, receipted: 1, unacked_not_receipted: 1 });
  });
  it('OUTBOX header shows the counts the stub gives', async () => {
    const { core } = await receiptedCore('unacked');
    setup({ screen: 'MSG-OUTBOX' }, core);
    await screen.findByTestId('outbox-row-0');
    await waitFor(() => expect(screen.getByTestId('outbox-counts').textContent).toMatch(/Receipted 1/));
    expect(screen.getByTestId('outbox-counts').textContent).not.toMatch(/No frame ACK/);
  });
  it('R on a receipted row: the core refuses, and the line carries its words with no question; nothing is requeued', async () => {
    const { core, out } = await receiptedCore('unacked');
    setup({ screen: 'MSG-OUTBOX' }, core);
    await screen.findByTestId('outbox-row-0');
    fireEvent.keyDown(window, { key: 'ArrowDown' });
    expect(screen.getByTestId('outbox-state-help').textContent).not.toMatch(/\bR\b|send it again/);
    fireEvent.keyDown(window, { key: 'R' });
    // A traffic act writes first (requeue), then asks to key: the core's refusal comes before any question.
    await waitFor(() => expect(screen.getByTestId('help-line').textContent).toMatch(/not requeued: receipted by AAM492 at \d{4}-\d\d-\d\d \d\d:\d\dZ: next hop receipted/));
    expect(screen.queryByTestId('confirm')).toBeNull();
    expect(core.outbox.find((m) => m.id === out)!.core_state).toBe('unacked');
  });
});
