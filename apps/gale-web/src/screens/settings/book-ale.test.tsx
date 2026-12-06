// BOOK's ALE call (stage 4; the core's docs/api.md, "ALE calls"): l on the picked station asks one
// question naming the address, the service and the channel, the core prepares it first, and only
// the keyboard y places the call (ale_call_confirm); every other close cancels it. A collective, a
// group, AllCall or AnyCall address is never called. The panel shows each call's state, the links,
// and the calls this station did not answer and why. r ends the call that is up, after its y.
// Against the stub core: nothing keys.
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { App } from '../../App';
import { makeApi } from '../../core/api';
import { StubCore, StubTransport } from '../../core/stub';
import { Confirmer, type ConfirmSpec } from '../../confirm/controller';
import { aleAddress, aleResult, aleView, answerLine, callLine, earlyUnbounded, liveCall, noReplyStart } from '../../core/ale';
import { STUB_EARLY_MS, STUB_REPLY_MS, STUB_TWR_MS } from '../../core/stub-ale';
import { forgetRemembered } from '../msg/MsgList';
import { aleCallSpec, askAleEnd, pickDefault, pickRows } from './Book';
import type { Entry } from './acts';

afterEach(() => {
  cleanup();
  forgetRemembered();
});

const PEER: Entry = { name: 'PEER STATION', kind: 'station', call: 'STAB1', ri: '', ale: '', members: '', note: '', service: 'amateur' };

function rig() {
  const core = new StubCore();
  const api = makeApi(new StubTransport(core, 0));
  const notes: string[] = [];
  let last: Promise<void> = Promise.resolve();
  const c = new Confirmer({ api, link: () => 'up', show: () => undefined, say: (x) => notes.push(x), where: () => 'here' });
  const ask = (s: ConfirmSpec) => { last = c.ask(s); };
  const ops = () => core.calls.filter((x) => x.cmd.startsWith('ale_call')).map((x) => x.cmd);
  return { core, api, c, ask, asked: () => last, notes, ops };
}

describe('the ALE address an entry is called at', () => {
  it('its ALE address, else its call when that is an individual address; never a group', () => {
    expect(aleAddress(PEER)).toEqual({ to: 'STAB1' });
    expect(aleAddress({ ...PEER, ale: 'STAB9' })).toEqual({ to: 'STAB9' });
    expect('why' in aleAddress({ ...PEER, kind: 'collective' }) && aleAddress({ ...PEER, kind: 'collective' })).toMatchObject({ why: expect.stringContaining('group call') });
    for (const ale of ['@?@', '@@?', 'NET@', 'STA?']) expect(aleAddress({ ...PEER, ale })).toMatchObject({ why: expect.stringContaining('AllCall') });
    expect(aleAddress({ ...PEER, call: 'STA-B' })).toMatchObject({ why: expect.stringContaining('give it an ALE address') });
  });

  it("the y's result and the panel's lines, in words", () => {
    expect(aleResult('STAB1', { ok: false, error: 'EMCON is on: no ALE call is placed until it is off; nothing sent' }).text)
      .toBe('ALE call to STAB1: not placed: EMCON is on: no ALE call is placed until it is off; nothing sent');
    expect(aleResult('STAB1', { ok: true, granted: true, channel: 'PRAC-A', service: 'amateur' }).text).toMatch(/^ALE call to STAB1: placed, calling on PRAC-A \(amateur\)/);
    const v = aleView({ ok: true, ale: { radio: 'ft897d', service: 'amateur' }, calls: [
      { claim: 'C-2', to: 'STAB1', placed: '2099-12-31T15:01:00Z', service: 'amateur', channel: 'PRAC-A', state: 'failed', why: 'no response' },
      { claim: 'C-1', to: 'STAB1', placed: '2099-12-31T14:59:58Z', service: 'amateur', channel: 'PRAC-A', state: 'linked', since: '2099-12-31T15:00:00Z' }],
    linked: [], answers: [{ from: 'STAC1', service: 'amateur', result: 'refused', why: 'no standing grant for ale in service amateur' }] });
    expect(v.calls.map(callLine)).toEqual(['ALE call to STAB1 (placed 15:01:00Z): failed: no response',
      `ALE call to STAB1 (placed 14:59:58Z): linked on PRAC-A (amateur) since 15:00:00Z; ${noReplyStart()}`]);
    expect(answerLine(v.answers[0])).toBe('ALE call from STAC1: not answered: no standing grant for ale in service amateur');
    expect(liveCall(v)?.claim).toBe('C-1');
    expect(aleView({ ok: true, ale: { radio: null, why: 'no ale-link is set in gale-rx.conf' } }).none).toBe('no ale-link is set in gale-rx.conf');
    // A frequency in the controller's text is never shown.
    expect(JSON.stringify(aleView({ ok: true, ale: { radio: 'ft897d' }, calls: [{ claim: 'C', to: 'X1', state: 'failed', why: 'on 14.1045 MHz' }] }))).not.toMatch(/14\.1045/);
  });
});

describe("where the called station's reply started, beside Twr (greybeard-ale docs/ale-link.md, \"The reply's start\")", () => {
  const row = { claim: 'C-1', to: 'STAB1', placed: '2099-12-31T14:59:58Z', service: 'amateur', channel: 'PRAC-A', state: 'linked', since: '2099-12-31T15:00:00Z' };

  it('the call line shows it in ms with Twr beside it, and the terms not counted, in words', () => {
    const v = aleView({ ok: true, ale: { radio: 'ft897d' }, calls: [{ ...row, reply_ms: 1043.46, twr_ms: 1306.6667, reply_early_ms: 4, reply_unmeasured: ['rx_path', 'tx_start'] }] });
    expect(v.calls[0]).toMatchObject({ replyMs: 1043.46, twrMs: 1306.6667, earlyMs: 4, replyNot: ['rx_path', 'tx_start'] });
    expect(callLine(v.calls[0])).toBe('ALE call to STAB1 (placed 14:59:58Z): linked on PRAC-A (amateur) since 15:00:00Z; '
      + "reply started 1043.5 ms after the call (Twr 1306.7 ms; reads early by at most 4.0 ms; not counted: the receive path, the call's player start-up)");
    // The call's end was the key's: no bound on reading early, and BOOK says so.
    const tail = aleView({ ok: true, ale: { radio: 'ft897d' }, calls: [{ ...row, reply_ms: 993.1, twr_ms: 1306.7, reply_early_ms: null, reply_unmeasured: ['rx_path', 'tx_tail'] }] });
    expect(callLine(tail.calls[0])).toContain(`reply started 993.1 ms after the call (Twr 1306.7 ms; ${earlyUnbounded()}; not counted: the receive path, the call's key tail)`);
    // After the link ends the line keeps it.
    const ended = aleView({ ok: true, ale: { radio: 'ft897d' }, calls: [{ ...row, state: 'ended', why: 'released', reply_ms: 812, twr_ms: 1306.7, reply_early_ms: 4, reply_unmeasured: ['rx_path', 'tx_start', 'first_word_lost'] }] });
    expect(callLine(ended.calls[0])).toBe('ALE call to STAB1 (placed 14:59:58Z): ended: released; reply started 812.0 ms after the call '
      + "(Twr 1306.7 ms; reads early by at most 4.0 ms; not counted: the receive path, the call's player start-up, a reply whose first word was lost)");
  });

  it('the late terms the controller measured are shown beside the start, never taken off it', () => {
    const v = aleView({ ok: true, ale: { radio: 'ft897d' }, calls: [{ ...row, reply_ms: 1353.4, twr_ms: 1306.7, reply_early_ms: 4, reply_unmeasured: ['rx_path', 'tx_start'],
      reply_tx_start_ms: 45.2, reply_rx_path_ms: 12.34 }] });
    expect(v.calls[0]).toMatchObject({ replyMs: 1353.4, txStartMs: 45.2, rxPathMs: 12.34 });
    expect(callLine(v.calls[0])).toBe('ALE call to STAB1 (placed 14:59:58Z): linked on PRAC-A (amateur) since 15:00:00Z; reply started 1353.4 ms after the call '
      + "(Twr 1306.7 ms; reads early by at most 4.0 ms; measured late: the call's player start-up to its sound card's start 45.2 ms, "
      + "the receive path from its capture to ale-link 12.3 ms; not counted: the receive path before its capture, the call's player start-up past its sound card's start)");
    // One measured: only its words change. A measured term the controller does not name (the key's end) is not shown.
    const one = aleView({ ok: true, ale: { radio: 'ft897d' }, calls: [{ ...row, reply_ms: 993.1, twr_ms: 1306.7, reply_early_ms: null, reply_unmeasured: ['rx_path', 'tx_tail'],
      reply_tx_start_ms: 45.2, reply_rx_path_ms: 'x' }] });
    expect(callLine(one.calls[0])).toContain(`(Twr 1306.7 ms; ${earlyUnbounded()}; not counted: the receive path, the call's key tail)`);
  });

  it('a linked call with none says so; a value that is not a number, or a term that is not a name, is not shown', () => {
    const v = aleView({ ok: true, ale: { radio: 'ft897d' }, calls: [{ ...row, reply_ms: null, twr_ms: null, reply_unmeasured: [] },
      { ...row, claim: 'C-2', reply_ms: '1043', twr_ms: 'x', reply_unmeasured: ['rx_path', '14.1045 MHz', 7] }] });
    expect(callLine(v.calls[0])).toMatch(/; reply start: not given by the station controller$/);
    expect(v.calls[1]).toMatchObject({ replyMs: null, twrMs: null, replyNot: ['rx_path'] });
    expect(callLine(v.calls[1])).toMatch(/; reply start: not given by the station controller$/);
  });

  it("the stub core gives a linked call's practice reply start, as the core gives the controller's", async () => {
    const r = rig();
    r.core.ale.linkMs = 0;
    const spec = aleCallSpec(PEER, () => 'Amateur', () => undefined);
    r.ask(spec as ConfirmSpec);
    await r.asked();
    await r.c.yes(r.c.open!);
    const v = aleView(await r.api.ale_calls());
    expect(v.calls[0]).toMatchObject({ state: 'linked', replyMs: STUB_REPLY_MS, twrMs: STUB_TWR_MS, earlyMs: STUB_EARLY_MS, replyNot: ['rx_path', 'tx_start'] });
  });
});

describe("the called station's answer, phase by phase (greybeard-ale docs/ale-link.md, \"The answer's timing\")", () => {
  const ans = { from: 'STAC1', service: 'amateur', result: 'linked', why: '', at: '2099-12-31T15:00:00Z' };

  it("a radio head's answer: each phase from the one before, the sum to PTT on, the receive path, and what is not counted", () => {
    const v = aleView({ ok: true, ale: { radio: 'ft857d' }, answers: [{ ...ans, answer_tx_ms: 802, answer_order_ms: 3.14, answer_gate_ms: 63, answer_send_ms: 7,
      answer_ptt_ms: 175, answer_play_ms: null, answer_sum_ms: 1050.1, answer_rx_ms: 104.9 }] });
    expect(answerLine(v.answers[0])).toBe('ALE call from STAC1: answered, linked (amateur); the answer: '
      + "ale-link's frame +802.0 ms, the order +3.1 ms, the DUMMY LOAD attestation read back +63.0 ms, draws-send started +7.0 ms, PTT on (the Pi's clock) +175.0 ms; "
      + "1050.1 ms from the call's decoded end to PTT on; the call's end decoded late by the receive path, at least 104.9 ms (the sender's clock); "
      + 'not counted: PTT on to the audio');
  });

  it("a radio head's answer with the Pi's play start: the sum runs to the audio's start, and nothing is left uncounted", () => {
    const v = aleView({ ok: true, ale: { radio: 'ft857d' }, answers: [{ ...ans, answer_tx_ms: 790, answer_order_ms: 1, answer_gate_ms: null, answer_send_ms: 12,
      answer_ptt_ms: 172, answer_play_ms: 112.5, answer_sum_ms: 1087.5, answer_rx_ms: 104.9 }] });
    expect(answerLine(v.answers[0])).toBe('ALE call from STAC1: answered, linked (amateur); the answer: '
      + "ale-link's frame +790.0 ms, the order +1.0 ms, draws-send started +12.0 ms, PTT on (the Pi's clock) +172.0 ms, the player started +112.5 ms; "
      + "1087.5 ms from the call's decoded end to the audio's start; the call's end decoded late by the receive path, at least 104.9 ms (the sender's clock)");
  });

  it("a gale-key station's answer runs to its player's start; an answer with no timing shows none; a refusal none", () => {
    const v = aleView({ ok: true, ale: { radio: 'ft897d' }, answers: [
      { ...ans, result: 'failed', why: 'no acknowledgment', answer_tx_ms: 801.5, answer_order_ms: 2, answer_play_ms: 255.25, answer_sum_ms: 1058.8 },
      { ...ans, answer_tx_ms: null, answer_sum_ms: null },
      { ...ans, result: 'refused', why: 'no standing grant for ale in service amateur', answer_sum_ms: 9 }] });
    expect(answerLine(v.answers[0])).toBe('ALE call from STAC1: answered, then failed: no acknowledgment; the answer: '
      + "ale-link's frame +801.5 ms, the order +2.0 ms, the player started +255.3 ms; 1058.8 ms from the call's decoded end to the player's start; "
      + "not counted: the player's start-up");
    expect(answerLine(v.answers[1])).toBe('ALE call from STAC1: answered, linked (amateur)');
    expect(answerLine(v.answers[2])).toBe('ALE call from STAC1: not answered: no standing grant for ale in service amateur');
  });
});

describe('the ALE call: prepared before its question, placed only by the keyboard y', () => {
  it('l: the question names the address, service and channel; the y places one operator claim', async () => {
    const r = rig();
    const spec = aleCallSpec(PEER, () => 'Amateur', () => undefined);
    expect(typeof spec).not.toBe('string');
    r.ask(spec as ConfirmSpec);
    await r.asked();
    const q = r.c.open!;
    expect(r.ops()).toEqual(['ale_call_prepare']);
    expect(q.prepareIds[0]).toMatch(/^AC-/);
    expect(q.spec.question).toBe('Place an ALE call to STAB1?');
    expect(q.lines.join('\n')).toContain('On channel PRAC-HFL-2 (amateur), keyed by gale-key under your control (local), never under ALE answers.');
    expect(r.core.ale.sent).toEqual([]);
    await r.c.yes(q);
    expect(r.ops()).toEqual(['ale_call_prepare', 'ale_call_confirm']);
    expect(r.core.ale.sent).toEqual([{ cmd: 'claim', owner: 'core', service: 'amateur', kind: 'operator', to: 'STAB1', channel: 'PRAC-HFL-2' }]);
    expect(r.notes.at(-1)).toMatch(/^ALE call to STAB1: placed, calling on PRAC-HFL-2 \(amateur\)/);
  });

  it('the pick (BOOK picks the channel; MIL-STD-188-141B A.5.5.2.3): a channel of the service goes in the y and the claim; another is refused', async () => {
    const r = rig();
    expect((await r.api.channel_put({ name: 'PRAC-HFL-3', service: 'amateur' })).ok).toBe(true);
    const rows = pickRows(await r.api.channels_list(), 'amateur');
    expect(rows[0]).toEqual({ id: '', channel: '', text: pickDefault() });
    const other = rows.find((x) => x.channel && x.channel !== 'PRAC-HFL-2');
    expect(other).toBeTruthy();
    r.ask(aleCallSpec(PEER, () => 'Amateur', () => undefined, other!.channel) as ConfirmSpec);
    await r.asked();
    const q = r.c.open!;
    expect(q.lines.join('\n')).toContain(`On channel ${other!.channel} (amateur)`);
    await r.c.yes(q);
    expect(r.core.ale.sent).toEqual([{ cmd: 'claim', owner: 'core', service: 'amateur', kind: 'operator', to: 'STAB1', channel: other!.channel }]);
    // A channel that is not one of the service's: refused at the prepare; nothing asked, nothing placed.
    const p = await r.api.ale_call_prepare({ service: 'amateur', to: 'STAB1', channel: 'NOT-A-CHANNEL' });
    expect(p.ok).toBe(false);
    expect(String(p.error)).toContain('is not a channel of amateur in the channel plan');
    // The rows: the service's channels only, each once, by label, else designator.
    expect(pickRows({ ok: true, channels: [{ name: 'A', label: 'L1', service: 'amateur' }, { name: 'B', label: 'L1', service: 'amateur' },
      { name: 'C', label: 'M1', service: 'mars' }, { name: 'D2', label: '', service: 'amateur' }] }, 'amateur').map((x) => x.channel)).toEqual(['', 'L1', 'D2']);
    expect(pickRows({ ok: false }, 'amateur').map((x) => x.channel)).toEqual(['']);
  });

  it('No, or a drop, cancels it; nothing is placed', async () => {
    const r = rig();
    r.ask(aleCallSpec(PEER, () => 'Amateur', () => undefined) as ConfirmSpec);
    await r.asked();
    r.c.no();
    await new Promise((x) => setTimeout(x, 0));
    expect(r.ops()).toEqual(['ale_call_prepare', 'ale_call_cancel']);
    expect(r.core.ale.sent).toEqual([]);
  });

  it('refused before any question: EMCON, a collective, no ALE link control; the screen says why', async () => {
    const r = rig();
    expect(aleCallSpec({ ...PEER, kind: 'collective' }, () => 'Amateur', () => undefined)).toMatch(/^ALE call: not placed: .*group calls, AllCall and AnyCall are not placed/);
    r.core.emcon = true;
    r.ask(aleCallSpec(PEER, () => 'Amateur', () => undefined) as ConfirmSpec);
    await r.asked();
    expect(r.c.open).toBeNull();
    expect(r.notes.at(-1)).toBe('ALE call to STAB1: not placed: EMCON is on: no ALE call is placed until it is off; nothing sent');
    r.core.emcon = false;
    r.core.ale.radio = '';
    r.core.ale.none = 'no ale-link is set in gale-rx.conf';
    r.ask(aleCallSpec(PEER, () => 'Amateur', () => undefined) as ConfirmSpec);
    await r.asked();
    expect(r.notes.at(-1)).toMatch(/not placed: no ALE link control on this station: no ale-link is set/);
    expect(r.core.ale.sent).toEqual([]);
  });

  it('r: ends the call that is up, after its own y', async () => {
    const r = rig();
    r.ask(aleCallSpec(PEER, () => 'Amateur', () => undefined) as ConfirmSpec);
    await r.asked();
    await r.c.yes(r.c.open!);
    const c = liveCall(aleView(await r.api.ale_calls()))!;
    askAleEnd(r.ask, r.api, c, async () => undefined);
    await r.asked();
    expect(r.c.open!.spec.question).toBe('End the ALE link to STAB1?');
    expect(r.core.ale.sent.map((x) => x.cmd)).toEqual(['claim']);
    await r.c.yes(r.c.open!);
    expect(r.core.ale.sent.at(-1)).toEqual({ cmd: 'release', claim: c.claim });
    expect(r.notes.at(-1)).toBe('ALE link to STAB1: ended');
  });
});

describe('BOOK on the screen', () => {
  const book = (core: StubCore) => {
    core.settings.book.push({ ...PEER, members: [], source: 'local' });
    render(<App transport={new StubTransport(core, 0)} initial={{ screen: 'BOOK', layer: 'station' }} />);
  };

  it('l and r are on the rail; l on the picked station opens the question; the panel follows the call', async () => {
    const core = new StubCore();
    core.ale.linkMs = 0;
    book(core);
    await waitFor(() => expect(screen.getByTestId('book').textContent).toContain('PEER STATION'));
    expect(screen.getByTestId('action-l')).toBeTruthy();
    expect(screen.getByTestId('action-r')).toBeTruthy();
    await waitFor(() => expect(screen.getByTestId('book-ale-control').textContent).toBe('ALE link control: ft897d, amateur'));
    // Nothing picked: nothing asked.
    fireEvent.keyDown(window, { key: 'l' });
    expect(screen.queryByTestId('confirm')).toBeNull();
    // The book is sorted: PEER STATION, PRACTICE ALL (a collective), PRACTICE NCS (no ALE address), PRACTICE TWO.
    fireEvent.keyDown(window, { key: 'Home' });
    fireEvent.keyDown(window, { key: 'ArrowDown' });
    fireEvent.keyDown(window, { key: 'l' });
    await waitFor(() => expect(document.body.textContent).toContain('group calls, AllCall and AnyCall are not placed'));
    fireEvent.keyDown(window, { key: 'ArrowDown' });
    fireEvent.keyDown(window, { key: 'l' });
    await waitFor(() => expect(document.body.textContent).toContain('give it an ALE address'));
    expect(screen.queryByTestId('confirm')).toBeNull();
    fireEvent.keyDown(window, { key: 'Home' });
    fireEvent.keyDown(window, { key: 'l' });
    // BOOK picks the channel: the pick opens with the radio's channel, as now, on top; Enter on it asks.
    await waitFor(() => expect(screen.getByTestId('book-ale-pick').textContent).toContain(pickDefault()));
    expect(screen.queryByTestId('confirm')).toBeNull();
    fireEvent.keyDown(window, { key: 'Enter' });
    await waitFor(() => expect(screen.getByTestId('confirm').textContent).toContain('Place an ALE call to STAB1?'));
    expect(screen.getByTestId('confirm').textContent).toContain('On channel PRAC-HFL-2 (amateur)');
    // n: cancelled, nothing placed.
    fireEvent.keyDown(screen.getByTestId('confirm'), { key: 'n' });
    await waitFor(() => expect(screen.queryByTestId('confirm')).toBeNull());
    expect(core.ale.sent).toEqual([]);
    expect(core.calls.filter((x) => x.cmd.startsWith('ale_call_')).map((x) => x.cmd)).toEqual(['ale_call_prepare', 'ale_call_cancel']);
  });

  it("a call this station did not answer shows, with the controller's why", async () => {
    const core = new StubCore();
    core.ale.answers = [{ from: 'STAC1', service: 'amateur', result: 'refused', why: 'no standing grant for ale in service amateur: the operator turns ALE answers on with a y', at: '' }];
    book(core);
    await waitFor(() => expect(screen.getByTestId('book-ale-answer').textContent)
      .toBe('ALE call from STAC1: not answered: no standing grant for ale in service amateur: the operator turns ALE answers on with a y'));
  });

  it('training: the panel says why, and nothing is asked of the controller', async () => {
    const core = new StubCore();
    core.training = true;
    book(core);
    await waitFor(() => expect(screen.getByTestId('book-ale-why').textContent).toContain('training: no ALE call is placed in practice'));
  });
});
