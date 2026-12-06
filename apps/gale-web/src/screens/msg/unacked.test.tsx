// The `unacked` state (appliance-core 4477ef6, "States"): the operator's own message went out with no
// ack, and stays unacked until the operator requeues it. Every screen that shows message states knows
// it: OUTBOX (label, help, R), MSG-VIEW, the status counts, TRAINING's real line, and the stub serves
// it (requeue, cancel, status, COMTRAFSTAT's WRITTEN and UNACKED lines, COMTRAFSUM's SENT).
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { App } from '../../App';
import { StubCore, StubTransport } from '../../core/stub';
import type { FrameState } from '../../state/frame';
import { forgetRemembered } from './MsgList';
import { outboxCounts } from './Outbox';
import { outStateHelp, outStateText, REQUEUE_STATES, stateTone } from './rows';
import { realText } from '../training/acts';
import { countsText } from '../../frame/parts';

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
/** compose_send, and the id of the row it filed (the newest). */
function send(core: StubCore, to: string): string {
  core.handle({ cmd: 'compose_send', template: 'GENADMIN_SIMPLE', service: 'mars', routing: to, to, subj: 'S', remarks: 'T' });
  return core.outbox[0].id;
}

/** A message sent and never acked: sent by the key result, then the ack clock runs out. */
function unackedCore(): { core: StubCore; id: string } {
  const core = new StubCore();
  const id = send(core, 'AAM492');
  core.outbox.find((m) => m.id === id)!.core_state = 'sent';
  core.noAck(id);
  return { core, id };
}

describe('unacked: the words', () => {
  it('has a label, a help line and an amber tone, and R takes it', () => {
    const m = { id: 'X-1', core_state: 'unacked' };
    expect(outStateText(m)).toBe('No frame ACK (UNACKED)');
    expect(outStateHelp(m)).toMatch(/no frame ACK came back.*send it again \(R\)/);
    expect(stateTone({ ...m, direction: 'out' })).toBe('held');
    expect(REQUEUE_STATES).toContain('unacked');
    expect(outboxCounts({ queued: 0, unacked: 2 })).toMatch(/No frame ACK 2 \(R sends them again\)/);
    expect(outboxCounts({ queued: 1 })).not.toMatch(/No frame ACK \d/);
    expect(countsText({ unacked: 1 })).toMatch(/no frame ACK 1/);
    expect(realText({ ok: true, real: { received: 0, queued: 0, unacked: 2 } })).toMatch(/2 no frame ACK \(R in Waiting to send sends them again\)/);
  });
});

describe('unacked: OUTBOX', () => {
  it('lists it, says what it is, and R asks to send it again, saying no frame ACK came', async () => {
    const { core, id } = unackedCore();
    setup({ screen: 'MSG-OUTBOX' }, core);
    await screen.findByTestId('outbox-row-0');
    expect(screen.getByTestId('outbox-row-0').textContent).toMatch(/No frame ACK \(UNACKED\)/);
    await waitFor(() => expect(screen.getByTestId('outbox-counts').textContent).toMatch(/No frame ACK 1/));
    key('ArrowDown');
    expect(screen.getByTestId('outbox-state-help').textContent).toMatch(new RegExp(`^${id}: went out and no frame ACK came back`));
    key('R');
    await waitFor(() => expect(screen.getByTestId('confirm').textContent).toMatch(/Send AAM491-\d+ again \(REQUEUE\)/));
    expect(screen.getByTestId('confirm').textContent).toMatch(/went out and no frame ACK came back/);
  });
  it('MSG-VIEW shows the state with its help', async () => {
    const { core, id } = unackedCore();
    setup({ screen: 'MSG-VIEW', msg: id }, core);
    await waitFor(() => expect(screen.getByTestId('view-state').textContent).toMatch(/^No frame ACK \(UNACKED\) - went out and no frame ACK came back/));
  });
});

describe('unacked: the stub as the core serves it', () => {
  it('requeue takes an unacked message (and a failed, cancelled or held one), and refuses a queued or sent one', () => {
    const { core, id } = unackedCore();
    expect(core.handle({ cmd: 'status' }).unacked).toBe(1);
    expect(core.handle({ cmd: 'requeue', id })).toMatchObject({ ok: true, state: 'queued' });
    expect(core.handle({ cmd: 'status' }).unacked).toBe(0);
    expect(core.handle({ cmd: 'requeue', id })).toMatchObject({ ok: false, error: expect.stringMatching(/is queued; only failed, unacked, cancelled, expired, written or held traffic can be requeued$/) });
    core.outbox.find((m) => m.id === id)!.core_state = 'sent';
    expect(core.handle({ cmd: 'requeue', id }).ok).toBe(false);
    core.noAck(id);
    expect(core.handle({ cmd: 'cancel', id })).toMatchObject({ ok: true, state: 'cancelled' });
  });
  it('a sent message stays sent until its ack clock runs out; only a sent one goes unacked', () => {
    const { core, id } = unackedCore();
    core.noAck(id);
    expect(core.outbox.find((m) => m.id === id)!.core_state).toBe('unacked');
    const q = send(core, 'AAM493');
    core.noAck(q);
    expect(core.outbox.find((m) => m.id === q)!.core_state).not.toBe('unacked');
  });
  it('COMTRAFSTAT shows the outgoing link status and includes written traffic', () => {
    const { core, id } = unackedCore();
    const wid = send(core, 'AAM493');
    core.outbox.find((m) => m.id === wid)!.core_state = 'written';
    const aid = send(core, 'AAM494');
    core.outbox.find((m) => m.id === aid)!.core_state = 'acked';
    const cid = send(core, 'AAM495');
    core.outbox.find((m) => m.id === cid)!.core_state = 'cancelled';
    const text = String(core.handle({ cmd: 'report', kind: 'comtrafstat' }).text);
    expect(text).toMatch(new RegExp(`WRITTEN ${wid}\\n`));
    expect(text).not.toMatch(new RegExp(`UNACKED ${id}\\n`));
    expect(text).not.toMatch(new RegExp(`ACKED ${aid}\n`.replace(/^/, '(?<!UN)')));
    expect(text).not.toMatch(new RegExp(`CANCELLED ${cid}`));
  });
  it('COMTRAFSUM counts unacked traffic as sent, with separate link and failure totals', () => {
    const { core } = unackedCore();
    const text = String(core.handle({ cmd: 'report', kind: 'comtrafsum' }).text);
    expect(text).toMatch(/^SENT +Z 0 +O 0 +P 0 +R 1 +TOTAL 1$/m);
    expect(text).toMatch(/^LINK ACKNOWLEDGED 0 +FAILED OR EXPIRED 0$/m);
  });
});
