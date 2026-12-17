// BOOK's ALE call (stage 4; the core's docs/api.md, "ALE calls"): l on the picked station asks one
// question naming the address, the service and the channel, the core prepares it first, and only
// the keyboard y places the call (ale_call_confirm); every other close cancels it. Collective calls
// have a separate set of options. The panel shows each call's state, the links,
// and the calls this station did not answer and why. r ends the call that is up, after its y.
// Against the stub core: nothing keys.
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { t as sheetText } from '../../sheet';
import { App } from '../../App';
import { makeApi } from '../../core/api';
import { StubCore, StubTransport } from '../../core/stub';
import { Confirmer, type ConfirmSpec } from '../../confirm/controller';
import { aleAddress, aleResult, aleView, answerLine, callLine, earlyUnbounded, liveCall, lqaText, noReplyStart } from '../../core/ale';
import { t, textIdOf } from '../../sheet';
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

const groupNote = () => sheetText('ale.no-group-calls');
const collectiveWhy = (name: string) => sheetText('ale.collective', { name, note: groupNote() });
const addressWhy = (name: string, call: string) => sheetText('ale.no-ale-address', {
  name, call, rule: sheetText('ale.rule-individual'),
});

describe('the ALE address an entry is called at', () => {
  it('its ALE address, else its call when that is an individual address; refuse invalid collectives', () => {
    expect(aleAddress(PEER)).toEqual({ to: 'STAB1' });
    expect(aleAddress({ ...PEER, ale: 'STAB9' })).toEqual({ to: 'STAB9' });
    expect(aleAddress({ ...PEER, kind: 'collective' })).toEqual({ why: collectiveWhy(PEER.name) });
    for (const ale of ['@A?', '@@@', 'NET@', 'STA?']) {
      expect(aleAddress({ ...PEER, ale })).toEqual({ why: sheetText('ale.group-address', { ale, note: groupNote() }) });
    }
    expect(aleAddress({ ...PEER, call: 'STA-B' })).toEqual({ why: addressWhy(PEER.name, 'STA-B') });
  });

  it('accepts collective destinations without offering or accepting individual options', () => {
    expect(aleAddress({ ...PEER, kind: 'collective', members: 'B;A' })).toEqual({ to: 'B,A' });
    for (const to of ['B,A', '@?@', '@A@', '@@?', '@@A', '@AB']) {
      const entry = { ...PEER, ale: to };
      expect(aleCallSpec(entry, String, () => {})).toMatchObject({ ale: { to } });
      expect(pickRows(null, entry.service, { to, lqaSelect: true, lqaPoll: true })).toEqual(pickRows(null, entry.service));
      for (const option of [{ followOn: 'voice' as const }, { lqaPoll: true }, { lqaSelect: true }])
        expect(aleCallSpec(entry, String, () => {}, '', option)).toBe(sheetText('ale.options'));
    }
  });

  it('ends the current RLSU claim even without a placed call in history', async () => {
    const linked = [{ claim: 'current', role: 'called', generation: '3g', to: 'X'.repeat(3) }];
    const r = rig();
    const released: string[] = [];
    r.api.ale_call_release = async (claim) => {
      released.push(claim);
      return { ok: true, released: true };
    };
    const current = liveCall(aleView({ ok: true, linked }))!;
    askAleEnd(r.ask, r.api, current, async () => undefined);
    await r.asked();
    expect(released).toEqual([]);
    await r.c.yes(r.c.open!);
    expect(released).toEqual(['current']);
    const calls = [{ claim: 'waiting', state: 'waiting' }];
    expect(liveCall(aleView({ ok: true, linked, calls }))?.claim).toBe('current');
  });

  it("the y's result and the panel's lines, in words", () => {
    expect(aleResult('STAB1', { ok: false, error: 'EMCON is on: no ALE call is placed until it is off; nothing sent' }).text)
      .toBe(sheetText('ale.not-placed', { to: 'STAB1', why: 'EMCON is on: no ALE call is placed until it is off; nothing sent' }));
    expect(aleResult('STAB1', { ok: true, granted: true, channel: 'PRAC-A', service: 'amateur' }).text).toBe(sheetText('ale.placed-calling', { to: 'STAB1', channel: 'PRAC-A', service: 'amateur' }));
    const v = aleView({ ok: true, ale: { radio: 'ft897d', service: 'amateur' }, calls: [
      { claim: 'C-2', to: 'STAB1', placed: '2099-12-31T15:01:00Z', service: 'amateur', channel: 'PRAC-A', state: 'failed', why: 'no response' },
      { claim: 'C-1', to: 'STAB1', placed: '2099-12-31T14:59:58Z', service: 'amateur', channel: 'PRAC-A', state: 'linked', since: '2099-12-31T15:00:00Z' }],
    linked: [], answers: [{ from: 'STAC1', service: 'amateur', result: 'refused', why: 'no standing grant for ale in service amateur' }] });
    expect(v.calls.map(callLine)).toEqual([
      sheetText('ale.call-failed', { head: placedHead('15:01:00Z'), why: 'no response', tail: '' }),
      linkedLine(noReplyStart()),
    ]);
    expect(answerLine(v.answers[0])).toBe(sheetText('ale.answer-refused', { from: 'STAC1', why: 'no standing grant for ale in service amateur' }));
    expect(liveCall(v)?.claim).toBe('C-1');
    expect(aleView({ ok: true, ale: { radio: null, why: 'no ale-link is set in gale-rx.conf' } }).none).toBe('no ale-link is set in gale-rx.conf');
    // A frequency in the controller's text is never shown.
    expect(JSON.stringify(aleView({ ok: true, ale: { radio: 'ft897d' }, calls: [{ claim: 'C', to: 'X1', state: 'failed', why: 'on 14.1045 MHz' }] }))).not.toMatch(/14\.1045/);
  });
});

const placedHead = (at: string) => sheetText('ale.call-head-placed', { to: 'STAB1', at });
const linkedLine = (reply: string) => sheetText('ale.call-linked', {
  head: placedHead('14:59:58Z'),
  where: sheetText('ale.call-where', { channel: 'PRAC-A', service: 'amateur' }),
  since: sheetText('ale.call-since', { at: '15:00:00Z' }),
  reply,
});
const replyLine = (ms: string, early: string, omitted: string[], late = '') => sheetText('ale.reply', {
  ms, early, late, twr: sheetText('ale.ms', { ms: '1306.7' }),
  not: sheetText('ale.not-counted', { not: omitted.map((term) => sheetText(term.includes('.') ? `ale.${term}` : `ale.term.${term}`)).join(', ') }),
});
const earlyFour = () => sheetText('ale.early-by', { ms: '4.0' });

describe("where the called station's reply started, beside Twr (greybeard-ale docs/ale-link.md, \"The reply's start\")", () => {
  const row = { claim: 'C-1', to: 'STAB1', placed: '2099-12-31T14:59:58Z', service: 'amateur', channel: 'PRAC-A', state: 'linked', since: '2099-12-31T15:00:00Z' };

  it('the call line shows it in ms with Twr beside it, and the terms not counted, in words', () => {
    const v = aleView({ ok: true, ale: { radio: 'ft897d' }, calls: [{ ...row, reply_ms: 1043.46, twr_ms: 1306.6667, reply_early_ms: 4, reply_unmeasured: ['rx_path', 'tx_start'] }] });
    expect(v.calls[0]).toMatchObject({ replyMs: 1043.46, twrMs: 1306.6667, earlyMs: 4, replyNot: ['rx_path', 'tx_start'] });
    expect(callLine(v.calls[0])).toBe(linkedLine(replyLine('1043.5', earlyFour(), ['rx_path', 'tx_start'])));
    // The call's end was the key's: no bound on reading early, and BOOK says so.
    const tail = aleView({ ok: true, ale: { radio: 'ft897d' }, calls: [{ ...row, reply_ms: 993.1, twr_ms: 1306.7, reply_early_ms: null, reply_unmeasured: ['rx_path', 'tx_tail'] }] });
    expect(callLine(tail.calls[0])).toBe(linkedLine(replyLine('993.1', earlyUnbounded(), ['rx_path', 'tx_tail'])));
    // After the link ends the line keeps it.
    const ended = aleView({ ok: true, ale: { radio: 'ft897d' }, calls: [{ ...row, state: 'ended', why: 'released', reply_ms: 812, twr_ms: 1306.7, reply_early_ms: 4, reply_unmeasured: ['rx_path', 'tx_start', 'first_word_lost'] }] });
    expect(callLine(ended.calls[0])).toBe(sheetText('ale.call-ended-why', {
      head: placedHead('14:59:58Z'), why: 'released',
      tail: '; ' + replyLine('812.0', earlyFour(), ['rx_path', 'tx_start', 'first_word_lost']),
    }));
  });

  it('the late terms the controller measured are shown beside the start, never taken off it', () => {
    const v = aleView({ ok: true, ale: { radio: 'ft897d' }, calls: [{ ...row, reply_ms: 1353.4, twr_ms: 1306.7, reply_early_ms: 4, reply_unmeasured: ['rx_path', 'tx_start'],
      reply_tx_start_ms: 45.2, reply_rx_path_ms: 12.34 }] });
    expect(v.calls[0]).toMatchObject({ replyMs: 1353.4, txStartMs: 45.2, rxPathMs: 12.34 });
    const late = sheetText('ale.measured-late', { late: [
      sheetText('ale.measured-term', { words: sheetText('ale.measured-tx-start'), ms: '45.2' }),
      sheetText('ale.measured-term', { words: sheetText('ale.measured-rx-path'), ms: '12.3' }),
    ].join(', ') });
    expect(callLine(v.calls[0])).toBe(linkedLine(replyLine('1353.4', earlyFour(), ['term-rest.rx_path', 'term-rest.tx_start'], late)));
    // One measured: only its words change. A measured term the controller does not name (the key's end) is not shown.
    const one = aleView({ ok: true, ale: { radio: 'ft897d' }, calls: [{ ...row, reply_ms: 993.1, twr_ms: 1306.7, reply_early_ms: null, reply_unmeasured: ['rx_path', 'tx_tail'],
      reply_tx_start_ms: 45.2, reply_rx_path_ms: 'x' }] });
    expect(callLine(one.calls[0])).toBe(linkedLine(replyLine('993.1', earlyUnbounded(), ['rx_path', 'tx_tail'])));
  });

  it('a linked call with none says so; a value that is not a number, or a term that is not a name, is not shown', () => {
    const v = aleView({ ok: true, ale: { radio: 'ft897d' }, calls: [{ ...row, reply_ms: null, twr_ms: null, reply_unmeasured: [] },
      { ...row, claim: 'C-2', reply_ms: '1043', twr_ms: 'x', reply_unmeasured: ['rx_path', '14.1045 MHz', 7] }] });
    expect(callLine(v.calls[0])).toBe(linkedLine(noReplyStart()));
    expect(v.calls[1]).toMatchObject({ replyMs: null, twrMs: null, replyNot: ['rx_path'] });
    expect(callLine(v.calls[1])).toBe(linkedLine(noReplyStart()));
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

const answerTail = (phases: [string, string][], sum: string, to: string, rx?: string, omitted?: string) => {
  const parts = [
    sheetText('ale.answer', { phases: phases.map(([name, ms]) => sheetText('ale.phase', {
      words: sheetText(`ale.phase.${name}`), ms,
    })).join(', ') }),
    sheetText('ale.answer-sum', { ms: sum, to: sheetText(`ale.answer-to-${to}`) }),
  ];
  if (rx) parts.push(sheetText('ale.answer-rx', { ms: rx }));
  if (omitted) parts.push(sheetText('ale.answer-not-counted', { what: sheetText(`ale.answer-not-${omitted}`) }));
  return '; ' + parts.join('; ');
};

describe("the called station's answer, phase by phase (greybeard-ale docs/ale-link.md, \"The answer's timing\")", () => {
  const ans = { from: 'STAC1', service: 'amateur', result: 'linked', why: '', at: '2099-12-31T15:00:00Z' };

  it("a radio head's answer: each phase from the one before, the sum to PTT on, the receive path, and what is not counted", () => {
    const v = aleView({ ok: true, ale: { radio: 'ft857d' }, answers: [{ ...ans, answer_tx_ms: 802, answer_order_ms: 3.14, answer_gate_ms: 63, answer_send_ms: 7,
      answer_ptt_ms: 175, answer_play_ms: null, answer_sum_ms: 1050.1, answer_rx_ms: 104.9 }] });
    expect(answerLine(v.answers[0])).toBe(sheetText('ale.answer-linked', {
      from: 'STAC1', service: 'amateur',
      tail: answerTail([['txMs', '802.0'], ['orderMs', '3.1'], ['gateMs', '63.0'], ['sendMs', '7.0'], ['pttMs', '175.0']],
        '1050.1', 'ptt', '104.9', 'ptt'),
    }));
  });

  it("a radio head's answer with the Pi's play start: the sum runs to the audio's start, and nothing is left uncounted", () => {
    const v = aleView({ ok: true, ale: { radio: 'ft857d' }, answers: [{ ...ans, answer_tx_ms: 790, answer_order_ms: 1, answer_gate_ms: null, answer_send_ms: 12,
      answer_ptt_ms: 172, answer_play_ms: 112.5, answer_sum_ms: 1087.5, answer_rx_ms: 104.9 }] });
    expect(answerLine(v.answers[0])).toBe(sheetText('ale.answer-linked', {
      from: 'STAC1', service: 'amateur',
      tail: answerTail([['txMs', '790.0'], ['orderMs', '1.0'], ['sendMs', '12.0'], ['pttMs', '172.0'], ['playMs', '112.5']],
        '1087.5', 'audio', '104.9'),
    }));
  });

  it("a gale-key station's answer runs to its player's start; an answer with no timing shows none; a refusal none", () => {
    const v = aleView({ ok: true, ale: { radio: 'ft897d' }, answers: [
      { ...ans, result: 'failed', why: 'no acknowledgment', answer_tx_ms: 801.5, answer_order_ms: 2, answer_play_ms: 255.25, answer_sum_ms: 1058.8 },
      { ...ans, answer_tx_ms: null, answer_sum_ms: null },
      { ...ans, result: 'refused', why: 'no standing grant for ale in service amateur', answer_sum_ms: 9 }] });
    expect(answerLine(v.answers[0])).toBe(sheetText('ale.answer-failed', {
      from: 'STAC1', why: 'no acknowledgment',
      tail: answerTail([['txMs', '801.5'], ['orderMs', '2.0'], ['playMs', '255.3']], '1058.8', 'player', undefined, 'player'),
    }));
    expect(answerLine(v.answers[1])).toBe(sheetText('ale.answer-linked', { from: 'STAC1', service: 'amateur', tail: '' }));
    expect(answerLine(v.answers[2])).toBe(sheetText('ale.answer-refused', { from: 'STAC1', why: 'no standing grant for ale in service amateur' }));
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
    expect(q.spec.question).toBe(sheetText('book-ale-call.ask', { to: 'STAB1' }));
    expect(q.lines.join('\n')).toContain(sheetText('ale.confirm-line', { channel: 'PRAC-HFL-2', service: 'amateur', control: 'local' }));
    expect(r.core.ale.sent).toEqual([]);
    await r.c.yes(q);
    expect(r.ops()).toEqual(['ale_call_prepare', 'ale_call_confirm']);
    expect(r.core.ale.sent).toEqual([{ cmd: 'claim', owner: 'core', service: 'amateur', kind: 'operator', to: 'STAB1', channel: 'PRAC-HFL-2' }]);
    expect(r.notes.at(-1)).toBe(sheetText('ale.placed-calling', { to: 'STAB1', channel: 'PRAC-HFL-2', service: 'amateur' }));
  });

  it('cancels the dialog when the core does not echo the requested role', async () => {
    const r = rig();
    const handle = r.core.handle.bind(r.core);
    r.core.handle = (request) => {
      const reply = handle(request);
      if (request.cmd === 'ale_call_prepare') {
        const confirm = { ...(reply.confirm as Record<string, unknown>) };
        delete confirm.follow_on;
        return { ...reply, confirm };
      }
      return reply;
    };
    r.ask(aleCallSpec(PEER, () => 'Amateur', () => undefined, '', 'voice') as ConfirmSpec);
    await r.asked();
    expect(r.c.open).toBeNull();
    expect(r.core.ale.sent).toEqual([]);
    expect(r.notes.at(-1)).toContain('The core did not confirm the selected follow-on role.');
  });

  it('the pick (BOOK picks the channel; MIL-STD-188-141B A.5.5.2.3): a channel of the service goes in the y and the claim; another is refused', async () => {
    const r = rig();
    expect((await r.api.channel_put({ name: 'PRAC-HFL-3', service: 'amateur' })).ok).toBe(true);
    const rows = pickRows(await r.api.channels_list(), 'amateur');
    expect(rows[0]).toEqual({ id: '', channel: '', text: pickDefault(), stored: '' });
    const other = rows.find((x) => x.channel && x.channel !== 'PRAC-HFL-2');
    expect(other).toBeTruthy();
    r.ask(aleCallSpec(PEER, () => 'Amateur', () => undefined, other!.channel) as ConfirmSpec);
    await r.asked();
    const q = r.c.open!;
    expect(q.lines.join('\n')).toContain(sheetText('ale.confirm-line', { channel: other!.channel, service: 'amateur', control: 'local' }));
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

  it('offers ranked calling and polling only when advertised', () => {
    const channels = { ok: true, channels: [{ name: 'TEST-CHANNEL', service: 'amateur' }] };
    expect(pickRows(channels, 'amateur').map((row) => row.id)).toEqual(['', 'TEST-CHANNEL']);
    const rows = pickRows(channels, 'amateur', { lqaSelect: true, lqaPoll: true });
    expect(rows).toContainEqual(expect.objectContaining({ lqaSelect: true, channel: '' }));
    const poll = rows.find((row) => row.lqaPoll && row.channel === 'TEST-CHANNEL');
    expect(poll).toBeDefined();
    const spec = aleCallSpec(PEER, () => 'Amateur', () => undefined, poll!.channel, poll);
    expect(spec).toHaveProperty('ale.lqa_poll', true);
  });

  it('a poll measures a named channel: no poll on the radio\'s channel as now, nor on the best channel by LQA', () => {
    const svc = PEER.service;
    const channels = { ok: true, channels: [{ name: 'CH-A', service: svc }, { name: 'CH-B', service: svc }] };
    const rows = pickRows(channels, svc, { lqaSelect: true, lqaPoll: true });
    expect(rows.map((row) => row.id)).toEqual(['', 'CH-A', 'CH-B', 'lqa-ranked', 'poll:CH-A', 'poll:CH-B']);
    // Every poll row names its channel, and none is a poll on the default or the ranked row.
    for (const row of rows.filter((x) => x.lqaPoll)) {
      expect(row.channel).not.toBe('');
      expect(row.lqaSelect).toBeUndefined();
      expect(row.text).toBe(t('book-ale-pick.poll', { channel: row.channel }));
    }
    expect(rows.map((row) => row.text)).not.toContain(t('book-ale-pick.poll', { channel: pickDefault() }));
    expect(rows.map((row) => row.text)).not.toContain(t('book-ale-pick.poll', { channel: t('book-ale-pick.ranked') }));
    // Polling alone: a poll on each channel and nothing else of LQA.
    expect(pickRows(channels, svc, { lqaPoll: true }).map((row) => row.id)).toEqual(['', 'CH-A', 'CH-B', 'poll:CH-A', 'poll:CH-B']);
  });

  it("the pick shows the stored LQA with the station beside each channel, so the choice by LQA is seen", () => {
    const svc = PEER.service;
    const channels = { ok: true, channels: [{ name: 'CH-A', service: svc }, { name: 'CH-B', service: svc }, { name: 'CH-C', service: svc }] };
    const store = [
      { service: svc, to: 'STAB1', channel: 'CH-A', failed: false, lqa: { rxBer: 3, rxSinad: 21, txBer: 4, txSinad: 18 } },
      { service: svc, to: 'STAB1', channel: 'CH-B', failed: true, lqa: null },
      { service: svc, to: 'OTHER1', channel: 'CH-C', failed: false, lqa: { rxBer: 1, rxSinad: 1, txBer: 1, txSinad: 1 } },
    ];
    const rows = pickRows(channels, svc, { lqaSelect: true, lqaPoll: true, store, to: 'STAB1' });
    const by = Object.fromEntries(rows.map((row) => [row.id, row.stored]));
    expect(by['CH-A']).toBe(lqaText('STAB1', store[0].lqa));
    expect(by['CH-A']).toBe('heard here BER 3, SINAD 21 dB; heard at STAB1 BER 4, SINAD 18 dB');
    expect(textIdOf(by['CH-A'])).toBe('ale.lqa');
    expect(by['CH-B']).toBe(t('book-ale-pick.lqa-failed'));
    // Another station's measurement is not this one's.
    expect(by['CH-C']).toBe(t('book-ale-pick.lqa-none'));
    expect(by['poll:CH-A']).toBe(by['CH-A']);
    expect(by['']).toBe('');
    expect(by['lqa-ranked']).toBe('');
    // Nothing of LQA advertised: no stored column words.
    expect(pickRows(channels, svc, { store, to: 'STAB1' }).every((row) => row.stored === '')).toBe(true);
  });

  it('a finished poll is a poll, with its measurement both ways, in the sheet\'s words and tagged by its entry', () => {
    const v = aleView({ ok: true, ale: { radio: 'ft897d', lqa_poll: true, lqa_select: true,
      lqa: [{ service: 'S1', to: 'STAB1', channel: 'CH-A', failed: false, lqa: { rx_ber: 3, rx_sinad: 21, tx_ber: 4, tx_sinad: 18 } },
        { service: 'S1', to: 'STAB1', channel: 'CH-B', failed: true, lqa: null }, { service: '', to: 'X', channel: 'Y', failed: true }] },
    calls: [
      { claim: 'C-3', to: 'STAB1', placed: '2099-12-31T15:02:00Z', service: 'S1', channel: 'CH-A', state: 'polled', why: '', lqa: { rx_ber: 3, rx_sinad: 21, tx_ber: 4, tx_sinad: 18 } },
      { claim: 'C-2', to: 'STAB1', placed: '2099-12-31T15:01:00Z', service: 'S1', channel: 'CH-A', state: 'polled', why: '', lqa: { rx_ber: 3, rx_sinad: null, tx_ber: 31, tx_sinad: 18 } },
      { claim: 'C-1', to: 'STAB1', placed: '2099-12-31T15:00:00Z', service: 'S1', channel: 'CH-A', state: 'polled', why: '', lqa: null }],
    linked: [], answers: [{ from: 'STAC1', service: 'S1', channel: 'CH-A', result: 'polled', why: '', lqa: { rx_ber: 5, rx_sinad: 12, tx_ber: 6, tx_sinad: 10 } }] });
    const lines = v.calls.map(callLine);
    expect(lines).toEqual([
      'ALE call to STAB1 (placed 15:02:00Z): LQA poll on CH-A (S1): heard here BER 3, SINAD 21 dB; heard at STAB1 BER 4, SINAD 18 dB',
      'ALE call to STAB1 (placed 15:01:00Z): LQA poll on CH-A (S1): heard here BER 3, SINAD ? dB; heard at STAB1 BER ?, SINAD 18 dB',
      'ALE call to STAB1 (placed 15:00:00Z): LQA poll on CH-A (S1): no measurement given']);
    for (const line of lines) expect(textIdOf(line)).toBe('ale.call-polled');
    // Not shown as an ended call.
    for (const line of lines) expect(line).not.toContain(': ended');
    const answer = answerLine(v.answers[0]);
    expect(answer).toBe('ALE LQA poll from STAC1 on CH-A (S1): heard here BER 5, SINAD 12 dB; heard at STAC1 BER 6, SINAD 10 dB');
    expect(textIdOf(answer)).toBe('ale.answer-polled');
    // The store: entries with a service, a station and a channel; failed carries no measurement.
    expect(v.store).toEqual([
      { service: 'S1', to: 'STAB1', channel: 'CH-A', failed: false, lqa: { rxBer: 3, rxSinad: 21, txBer: 4, txSinad: 18 } },
      { service: 'S1', to: 'STAB1', channel: 'CH-B', failed: true, lqa: null }]);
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
    expect(aleCallSpec({ ...PEER, kind: 'collective' }, () => 'Amateur', () => undefined)).toBe(sheetText('book-ale-call.refused-why', { why: collectiveWhy(PEER.name) }));
    r.core.emcon = true;
    r.ask(aleCallSpec(PEER, () => 'Amateur', () => undefined) as ConfirmSpec);
    await r.asked();
    expect(r.c.open).toBeNull();
    expect(r.notes.at(-1)).toBe(sheetText('confirm.refused', {
      refused: sheetText('book-ale-call.not-placed', { to: 'STAB1' }),
      why: 'EMCON is on: no ALE call is placed until it is off; nothing sent',
    }));
    r.core.emcon = false;
    r.core.ale.radio = '';
    r.core.ale.none = 'no ale-link is set in gale-rx.conf';
    r.ask(aleCallSpec(PEER, () => 'Amateur', () => undefined) as ConfirmSpec);
    await r.asked();
    expect(r.notes.at(-1)).toBe(sheetText('confirm.refused', {
      refused: sheetText('book-ale-call.not-placed', { to: 'STAB1' }),
      why: 'no ALE link control on this station: no ale-link is set in gale-rx.conf; not prepared',
    }));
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
    expect(r.c.open!.spec.question).toBe(sheetText('book-ale-end.ask', { to: 'STAB1' }));
    expect(r.core.ale.sent.map((x) => x.cmd)).toEqual(['claim']);
    await r.c.yes(r.c.open!);
    expect(r.core.ale.sent.at(-1)).toEqual({ cmd: 'release', claim: c.claim });
    expect(r.notes.at(-1)).toBe(sheetText('book-ale-end.ended', { to: 'STAB1' }));
  });
});

describe('BOOK on the screen', () => {
  const book = (core: StubCore) => {
    core.settings.book.push({ ...PEER, members: [], source: 'local' });
    render(<App transport={new StubTransport(core, 0)} initial={{ screen: 'BOOK', layer: 'station' }} />);
  };

  it('offers an advertised data follow-on and shows it before the y', async () => {
    const core = new StubCore();
    const api = makeApi(new StubTransport(core, 0));
    expect((await api.channel_put({ name: 'PRAC-HFL-2', service: PEER.service })).ok).toBe(true);
    core.ale.followOn = [{ service: PEER.service, channel: 'PRAC-HFL-2', role: 'data' }];
    book(core);
    await waitFor(() => expect(screen.getByTestId('book').textContent).toContain('PEER STATION'));
    await waitFor(() => expect(screen.getByTestId('book-ale-control').textContent).toContain('ALE link control:'));
    fireEvent.click(screen.getByText('PEER STATION'));
    fireEvent.keyDown(window, { key: 'l' });
    const picker = await screen.findByTestId('book-ale-pick');
    const option = within(picker).getByText('PRAC-HFL-2 · Data follow-on');
    fireEvent.click(option);
    fireEvent.keyDown(window, { key: 'Enter' });
    await waitFor(() => expect(screen.getByTestId('confirm').textContent).toContain('Data follow-on'));
    expect(core.calls.filter((x) => x.cmd === 'ale_call_prepare').at(-1)?.follow_on).toBe('data');
    expect(core.ale.sent).toEqual([]);
  });

  it('edits a destination in BOOK and shows the collective kind before confirmation', async () => {
    const core = new StubCore();
    book(core);
    await waitFor(() => expect(screen.getByTestId('book').textContent).toContain(PEER.name));
    fireEvent.keyDown(window, { key: 'Home' });
    fireEvent.keyDown(window, { key: 'l' });
    await screen.findByTestId('book-ale-pick');
    fireEvent.keyDown(window, { key: 't' });
    const input = await screen.findByTestId('book-to');
    fireEvent.change(input, { target: { value: '@?@' } });
    fireEvent.keyDown(input, { key: 'Enter' });
    fireEvent.keyDown(window, { key: 'Enter' });
    await waitFor(() => expect(screen.getByTestId('confirm').textContent).toContain(sheetText('ale.allcall')));
    expect(core.calls.find(x => x.cmd === 'ale_call_prepare')?.to).toBe('@?@');
    expect(core.ale.sent).toEqual([]);
  });

  it('l and r are on the rail; l on the picked station opens the question; the panel follows the call', async () => {
    const core = new StubCore();
    core.ale.linkMs = 0;
    book(core);
    await waitFor(() => expect(screen.getByTestId('book').textContent).toContain('PEER STATION'));
    expect(screen.getByTestId('action-l')).toBeTruthy();
    expect(screen.getByTestId('action-r')).toBeTruthy();
    await waitFor(() => expect(screen.getByTestId('book-ale-control').textContent).toBe(sheetText('book-ale-control', { radio: 'ft897d', service: sheetText('book-ale-control.service', { service: 'amateur' }) })));
    // Nothing picked: nothing asked.
    fireEvent.keyDown(window, { key: 'l' });
    expect(screen.queryByTestId('confirm')).toBeNull();
    // The book is sorted: PEER STATION, PRACTICE ALL (a collective), PRACTICE NCS (no ALE address), PRACTICE TWO.
    fireEvent.keyDown(window, { key: 'Home' });
    fireEvent.keyDown(window, { key: 'ArrowDown' });
    fireEvent.keyDown(window, { key: 'l' });
    await waitFor(() => expect(document.body.textContent).toContain(sheetText('ale.no-group-calls')));
    fireEvent.keyDown(window, { key: 'ArrowDown' });
    fireEvent.keyDown(window, { key: 'l' });
    await waitFor(() => expect(document.body.textContent).toContain(addressWhy('PRACTICE NCS', 'PRAC-NCS')));
    expect(screen.queryByTestId('confirm')).toBeNull();
    fireEvent.keyDown(window, { key: 'Home' });
    fireEvent.keyDown(window, { key: 'l' });
    // BOOK picks the channel: the pick opens with the radio's channel, as now, on top; Enter on it asks.
    await waitFor(() => expect(screen.getByTestId('book-ale-pick').textContent).toContain(pickDefault()));
    expect(screen.queryByTestId('confirm')).toBeNull();
    fireEvent.keyDown(window, { key: 'Enter' });
    await waitFor(() => expect(screen.getByTestId('confirm').textContent).toContain(sheetText('book-ale-call.ask', { to: 'STAB1' })));
    expect(screen.getByTestId('confirm').textContent).toContain(sheetText('ale.confirm-line', { channel: 'PRAC-HFL-2', service: 'amateur', control: 'local' }));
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
      .toBe(sheetText('ale.answer-refused', { from: 'STAC1', why: core.ale.answers[0].why })));
  });

  it('a finished poll shows as a poll with its measurement, tagged; the pick shows the stored LQA and no poll without a channel', async () => {
    const core = new StubCore();
    const svc = PEER.service;
    const read = core.ale.handle.bind(core.ale);
    // The controller's word through the core, as a station with polling and choice by LQA gives it after a poll.
    core.ale.handle = (cmd, s) => (cmd !== 'ale_calls' ? read(cmd, s) : {
      ok: true,
      ale: { radio: 'ft897d', running: true, service: svc, why: '', lqa_poll: true, lqa_select: true,
        lqa: [{ service: svc, to: 'STAB1', channel: 'PRAC-HFL-3', failed: false, lqa: { rx_ber: 3, rx_sinad: 21, tx_ber: 4, tx_sinad: 18 } }] },
      calls: [{ claim: 'C-1', to: 'STAB1', placed: '2099-12-31T15:02:00Z', service: svc, channel: 'PRAC-HFL-3', state: 'polled', why: '', since: '', at: '2099-12-31T15:02:09Z',
        reply_ms: null, twr_ms: null, reply_early_ms: null, reply_unmeasured: [], reply_tx_start_ms: null, reply_rx_path_ms: null,
        lqa: { rx_ber: 3, rx_sinad: 21, tx_ber: 4, tx_sinad: 18 } }],
      linked: [], answers: [],
    });
    // A channel of the service in the plan, so the pick has a named channel to show and to poll on.
    expect((await makeApi(new StubTransport(core, 0)).channel_put({ name: 'PRAC-HFL-3', service: svc })).ok).toBe(true);
    book(core);
    await waitFor(() => expect(screen.getByTestId('book-ale-call').textContent)
      .toBe(`ALE call to STAB1 (placed 15:02:00Z): LQA poll on PRAC-HFL-3 (${svc}): heard here BER 3, SINAD 21 dB; heard at STAB1 BER 4, SINAD 18 dB`));
    expect(screen.getByTestId('book-ale-call').getAttribute('data-text-id')).toBe('ale.call-polled');
    await waitFor(() => expect(screen.getByTestId('book').textContent).toContain('PEER STATION'));
    fireEvent.keyDown(window, { key: 'Home' });
    fireEvent.keyDown(window, { key: 'l' });
    await waitFor(() => expect(screen.getByTestId('book-ale-pick').textContent).toContain(t('book-ale-pick.ranked')));
    const pick = screen.getByTestId('book-ale-pick');
    const rows = [...pick.querySelectorAll('tr[data-id]')].map((tr) => tr.getAttribute('data-id'));
    expect(rows).toContain('poll:PRAC-HFL-3');
    expect(rows).not.toContain('poll:');
    expect(rows).not.toContain('poll:lqa-ranked');
    const cells = [...pick.querySelectorAll('tr[data-id="PRAC-HFL-3"] td')];
    expect(cells.map((td) => td.textContent)).toEqual(['PRAC-HFL-3', 'heard here BER 3, SINAD 21 dB; heard at STAB1 BER 4, SINAD 18 dB']);
    expect(cells[1].getAttribute('data-text-id')).toBe('ale.lqa');
    expect(pick.textContent).toContain(t('book-ale-pick.lqa-head'));
  });

  it('training: the panel says why, and nothing is asked of the controller', async () => {
    const core = new StubCore();
    core.training = true;
    book(core);
    await waitFor(() => expect(screen.getByTestId('book-ale-why').textContent).toContain('training: no ALE call is placed in practice'));
  });
});
