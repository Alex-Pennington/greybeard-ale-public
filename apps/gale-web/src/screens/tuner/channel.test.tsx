// TUNER's channel view (rule 7, contract_rev 3; docs/ldg-tuner.md 5.4 and 5.7; gale-term
// tuner_lines as built), rendered against the stub core and its stub tuner. The core's own calls
// (tuner_channel, tuner_pre_tx, tuner_post_tx) are sent here as the core's forwarder would, on the
// stub tuner itself: no key sends them, and the client cannot. Display only. No text on the
// screen carries a frequency.
import { t as expectedSheetText } from '../../sheet';
import { cleanup, fireEvent, render, screen, waitFor as rtlWaitFor } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { App } from '../../App';
import { makeApi } from '../../core/api';
import { StubCore, StubTransport } from '../../core/stub';
import type { FrameState } from '../../state/frame';
import { forgetRemembered } from '../msg/MsgList';
import { channelLines } from './Tuner';
import { overrideWords, rev3, rule7, TUNER_CORE_CALLS } from './common';
import { t as sheetT } from '../../sheet';

/** The block follows the core's status, polled every 1 s: wait up to 3 s, as training.test.tsx does. */
const waitFor = <T,>(f: () => T) => rtlWaitFor(f, { timeout: 3000 });

afterEach(() => {
  cleanup();
  forgetRemembered();
});

/** The range's lower bound, as docs/ldg-tuner.md 5.8 uses it: a format example, not a channel. */
const LOWER_BOUND_HZ = 1_800_000;

function setup(core = new StubCore(), initial: Partial<FrameState> = {}) {
  const t = new StubTransport(core, 0);
  render(<App transport={t} initial={{ screen: 'TUNER', layer: 'station', ...initial }} />);
  return { core, t };
}
const key = (k: string) => fireEvent.keyDown(window, { key: k });
const help = () => screen.getByTestId('help-line').textContent;
const pane = () => screen.getByTestId('tuner-channel').textContent ?? '';
const body = () => screen.getByTestId('tuner-body').textContent ?? '';
const screenText = () => screen.getByTestId('screen-TUNER').textContent ?? '';
/** What the core's forwarder sends (section 5.7), straight to the stub tuner. */
const core7 = (core: StubCore, cmd: string, args?: Record<string, number>) => core.tuner.request(args ? { cmd, args } : { cmd });
const named = (core: StubCore, rx: 1 | 2, tx: 1 | 2) => core7(core, 'tuner_channel', { freq_hz: LOWER_BOUND_HZ, ant_rx: rx, ant_tx: tx });
const operatorCalls = (core: StubCore) => core.calls.filter((c) => String(c.cmd).startsWith('tuner_') && c.cmd !== 'tuner_status');

const antennaLine = (port: number | string, by: string) =>
  sheetT('tuner.ch.antenna', { port, by: sheetT(`tuner.port-by.${by}`) });
const channelLine = (port: number, recalled: boolean) => sheetT('tuner.ch.line', {
  rx: 1, tx: 2, port, recalled: recalled ? sheetT('tuner.ch.recalled', { port }) : sheetT('tuner.ch.not-recalled'),
});
const overrideLine = (reason: 'transmit' | 'override') =>
  sheetT('tuner.ch.override', { words: sheetT(`tuner.override.${reason}`, { rx: 1 }) });
const pendingLine = (since: unknown) => sheetT('tuner.ch.pending', {
  port: 2, role: sheetT('tuner.ch.role-tx'), since: String(since).slice(11, 19) + 'Z',
});

describe('TUNER channel view', () => {
  it('rev 3 with no channel named: the port and who set it, and "none named yet"', async () => {
    setup();
    await waitFor(() => expect(pane()).toContain(antennaLine('-', 'unknown')));
    expect(pane()).toContain(expectedSheetText('tuner.ch.none'));
    expect(body()).not.toMatch(/refused-antenna/);
  });

  it('a channel with ant_rx 1 and ant_tx 2: RX, TX, the port, recalled on; tune and store blocked off ant_tx', async () => {
    const core = new StubCore();
    expect(named(core, 1, 2).ok).toBe(true);
    setup(core);
    await waitFor(() => expect(pane()).toContain(channelLine(1, true)));
    expect(pane()).toContain(antennaLine(1, 'channel'));
    expect(body()).toContain(sheetT('tuner.blocks.not-on-tx', { tx: 2 }));
    expect(screenText()).not.toMatch(/hz|freq|1800000|1\.8/i);
  });

  it('the core\'s pre-transmit switch: on ant_tx, set by tuner_pre_tx, and post_tx puts ant_rx back', async () => {
    const core = new StubCore();
    named(core, 1, 2);
    expect(core7(core, 'tuner_pre_tx').result).toMatchObject({ antenna: 2, role: 'ant_tx', switched: true });
    setup(core);
    await waitFor(() => expect(pane()).toContain(antennaLine(2, 'pre_tx')));
    expect(pane()).toContain(overrideLine('transmit'));
    expect(body()).not.toMatch(/refused-antenna/);
    expect(core7(core, 'tuner_post_tx').ok).toBe(true);
    await waitFor(() => expect(pane()).toContain(antennaLine(1, 'post_tx')));
    expect(pane()).not.toMatch(/pending|override|for a transmit/);
  });

  it('a refused return to ant_rx: pending since its first try, the reason on the error row; cleared by an ok post_tx', async () => {
    const core = new StubCore();
    named(core, 1, 2);
    core7(core, 'tuner_pre_tx');
    core.tuner.keyed = true;
    expect(core7(core, 'tuner_post_tx').ok).toBe(false);
    const first = (core.tuner.block().channel as Record<string, unknown>).post_tx_pending_since;
    core.tuner.now += 30;
    core7(core, 'tuner_post_tx'); // a retry keeps the first try's time
    expect((core.tuner.block().channel as Record<string, unknown>).post_tx_pending_since).toBe(first);
    setup(core);
    await waitFor(() => expect(pane()).toContain(pendingLine(first)));
    expect(body()).toMatch(/Error {4}last: refused-keyed: simulated: keyed; ant1 refused/);
    core.tuner.keyed = false;
    expect(core7(core, 'tuner_post_tx').ok).toBe(true);
    key('g');
    await waitFor(() => expect(pane()).not.toMatch(/pending/));
  });

  it('1 and 2 under a channel: the operator\'s override, said on the help line and in the pane', async () => {
    const core = new StubCore();
    named(core, 1, 2);
    setup(core);
    await waitFor(() => expect(pane()).toContain(sheetT('tuner.ch.recalled', { port: 1 })));
    key('2');
    await waitFor(() => expect(help()).toBe(sheetT('tuner.antenna.override', { what: sheetT('tuner.what.antenna', { port: 2 }), rx: 1 })));
    await waitFor(() => expect(pane()).toContain(antennaLine(2, 'operator')));
    expect(pane()).toContain(channelLine(2, false));
    expect(pane()).toContain(overrideLine('override'));
    key('1');
    await waitFor(() => expect(help()).toBe(sheetT('tuner.done', { what: sheetT('tuner.what.antenna', { port: 1 }) })));
    expect(operatorCalls(core)).toEqual([{ cmd: 'tuner_antenna', port: 2 }, { cmd: 'tuner_antenna', port: 1 }]);
  });

  it('rev 2: no port_by line; the pre-transmit switch is inferred from the recall on ant_tx', async () => {
    const core = new StubCore();
    core.tuner.contractRev = 2;
    named(core, 1, 2);
    core7(core, 'tuner_pre_tx');
    setup(core);
    await waitFor(() => expect(pane()).toContain(channelLine(2, true)));
    expect(pane()).not.toMatch(/^Antenna /m);
    expect(pane()).not.toMatch(/set by/);
    expect(pane()).toContain(overrideLine('transmit'));
  });

  it('a daemon before rev 2: the rule is not served, and says which revision it is', async () => {
    const core = new StubCore();
    core.tuner.contractRev = null;
    setup(core);
    await waitFor(() => expect(pane()).toBe(sheetT('tuner.ch.no-rule7', { why: sheetT('tuner.no-rule7', { rev: sheetT('tuner.ch.rev-absent') }) })));
  });

  it('forward power read (fwd_w): relays refused now, and a relay key gets the tuner\'s refusal', async () => {
    const core = new StubCore();
    core.tuner.fwdW = 3;
    setup(core);
    const rfLine = sheetT('tuner.line.relays.rf', { w: '3.00', at: '\u0000' });
    const timePattern = rfLine.split('\u0000').map((part) => part.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('\\d{2}:\\d{2}:\\d{2}Z');
    await waitFor(() => expect(body()).toContain(sheetT('tuner.line.relays-head')));
    expect(body()).toMatch(new RegExp(timePattern));
    key('1');
    await waitFor(() => expect(help()).toBe(sheetT('tuner.what-refused', { what: sheetT('tuner.what.antenna', { port: 1 }), why: 'refused-keyed: the tuner reads forward power (3.00 W): RF is on; ant1 refused' })));
  });

  it('a refusal the rev 2 daemon added shows in plain words beside its own text', async () => {
    const core = new StubCore();
    core.tuner.txUnlocked = true;
    named(core, 1, 2);
    expect((core.tuner.request({ cmd: 'tuner_store' }).error as unknown as { code: string }).code).toBe('refused-antenna');
    setup(core);
    await waitFor(() => expect(body()).toMatch(/Error {4}last: refused-antenna: store goes on the channel's ant_tx \(2\)/));
    expect(body()).toContain(expectedSheetText('tuner.plain.refused-antenna'));
  });

  it('s: the question names the channel\'s ant_tx, read afresh in its check', async () => {
    const core = new StubCore();
    setup(core);
    await screen.findByTestId('tuner-channel');
    named(core, 1, 2); // named after the screen was drawn
    key('s');
    await waitFor(() => expect(screen.getByTestId('confirm').textContent).toContain(sheetT('tuner.store.line4', { tx: 2 })));
    fireEvent.keyDown(screen.getByTestId('confirm'), { key: 'n' });
    expect(operatorCalls(core)).toEqual([]);
  });

  it('in training the view still shows the antennas, and every changing key is refused', async () => {
    const core = new StubCore();
    named(core, 1, 2);
    core.training = true;
    setup(core);
    await waitFor(() => expect(pane()).toContain(channelLine(1, true)));
    key('2');
    await waitFor(() => expect(help()).toBe(sheetT('tuner.what-why', { what: sheetT('tuner.what.antenna', { port: 2 }), why: sheetT('tuner.training') })));
    expect(operatorCalls(core)).toEqual([]);
    expect(core.tuner.relays.antenna).toBe(1);
  });

  it('the core\'s calls are not the operator\'s: no api function, no key, and the stub core neither answers nor forwards them', async () => {
    const core = new StubCore();
    const api = makeApi(new StubTransport(core, 0)) as unknown as Record<string, unknown>;
    for (const c of TUNER_CORE_CALLS) expect(api[c], c).toBeUndefined();
    let forwarded = 0;
    core.tunerForward = async () => {
      forwarded += 1;
      return { ok: true, protocol: 'ldg-tuner/1', result: {} };
    };
    for (const c of TUNER_CORE_CALLS) {
      const r = await core.handleAsync({ cmd: c });
      expect(r.ok, c).toBe(false);
      expect(String(r.error), c).toMatch(/not in this core|unknown cmd/);
    }
    expect(forwarded).toBe(0);
    setup(new StubCore());
    await screen.findByTestId('tuner-channel');
    const bar = screen.getByTestId('action-bar').textContent ?? '';
    expect(bar).not.toMatch(/channel|pre|post/i);
  });
});

describe('channel helpers (gale-term tuner_rule7, tuner_rev3, tuner_override_words)', () => {
  it('reads only 1 and 2 as ports, and rev 3 fields only from rev 3', () => {
    expect(rule7({ contract_rev: 3, channel: { ant_rx: true, ant_tx: '2', recalled_on: 2 } }).channel).toEqual({ ant_rx: null, ant_tx: null, recalled_on: 2 });
    expect(rule7({ contract_rev: 1, channel: { ant_rx: 1, ant_tx: 2, recalled_on: 1 } })).toEqual({ served: false, rev: 1, channel: null });
    expect(rev3({ contract_rev: 2, relays: { port_by: 'pre_tx' } })).toBeNull();
    expect(rev3({ contract_rev: 3, relays: { port_by: 'someone' }, channel: null })).toEqual({ portBy: 'unknown', pending: false, since: null });
    expect(rev3({ contract_rev: 3, relays: { port_by: 'toString' } })?.portBy).toBe('unknown');
    expect(rev3({ contract_rev: 3, relays: {}, channel: { post_tx_pending: 'yes', post_tx_pending_since: '2026-11-25T18:00:00.000Z' } })).toEqual({ portBy: 'unknown', pending: false, since: null });
  });

  it('override words: none on ant_rx; a transmit only on ant_tx by pre_tx (rev 3) or with its recall (rev 2)', () => {
    const ch = { ant_rx: 1 as const, ant_tx: 2 as const, recalled_on: 2 as const };
    expect(overrideWords(ch, 1, 'channel')).toBeNull();
    expect(overrideWords(ch, 2, 'pre_tx')).toBe(sheetT('tuner.override.transmit', { rx: 1 }));
    expect(overrideWords(ch, 2, 'operator')).toBe(sheetT('tuner.override.override', { rx: 1 }));
    expect(overrideWords(ch, 2, null)).toBe(sheetT('tuner.override.transmit', { rx: 1 }));
    expect(overrideWords({ ...ch, recalled_on: null }, 2, null)).toBe(sheetT('tuner.override.override', { rx: 1 }));
    expect(channelLines(null)).toEqual([]);
  });
});
