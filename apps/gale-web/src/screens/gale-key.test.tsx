// gale-key's send contract on the Confirmer (stub shapes; the coordinator's contract as corrected
// by the core and gale-key owner, 2026-11-26), the independent review's cases, and the
// appliance-core 18d33ed shapes: the open net's channel and sitting end, `written`, and the station
// book's CSV with a service column. Every value is made up.
import { t as expectedSheetText } from '../sheet';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { App } from '../App';
import { makeApi } from '../core/api';
import { StubCore, StubTransport } from '../core/stub';
import { connLost, Confirmer, KEY_MIN_MS, KEY_PROBE_ID, keyCallsMissing, noKeyCalls, oneAtATime, waitingKey, type ConfirmSpec, type WriteResult } from '../confirm/controller';
import type { CoreReply, CoreRequest } from '../core/types';
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join, relative } from 'node:path';
import { otherNames } from '../confirm/other-names';
import { checkSource } from '../core/calls.guard';
import { stationServices } from '../core/services';
import { noYes } from '../core/yes';
import type { LinkState } from '../core/types';
import { countsText, netWhere } from '../frame/parts';
import { askQslReceipt, askRelease, askRequeue, type Ask } from './msg/acts';
import { withYes } from '../core/yes';
import { askRoutingOn } from './bbs/acts';
import { outStateText } from './msg/rows';
import { askBookImport } from './settings/acts';
import { setProfile, t } from '../sheet';

// Words in the profile in force, as a pattern part; the send result's words before the core's note.
const esc = (s: string): string => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
const askedHead = (what: string): string => t('confirm.asked-of-gale-key', { what, note: '\u0000' }).split('\u0000')[0];

const receiptQueued = (out: string) => t('ask-qsl.queued', { id: 'AAM493-7', out });
const refused = () => t('ask.refused-not-sent');
const pendingWritePattern = () => esc(t('confirm.write-pending', { ids: '\u0000' })).replace('\u0000', 'AAM491-\\d+');

const keySummary = (msg: string, service: string, channel: string) => t('confirm.keys-line', { msg, service, channel });
const stationIdSummary = (sendsId: boolean, more = '') => t('confirm.station-id', {
  id: t(sendsId ? 'confirm.id-goes' : 'confirm.id-none'), more, exp: ' ' + t('confirm.answer-within', { s: 120 }),
});
const netLocation = (channel: string) => t('strip.net-on', { channel }) + t('strip.net-sitting', { end: '21:00Z' });

afterEach(() => {
  cleanup();
});

function rig(writtenWaitMs?: number) {
  const core = new StubCore();
  const api = makeApi(new StubTransport(core, 0));
  const notes: string[] = [];
  /** Each result's hover (core text), beside its words. */
  const details: (string | undefined)[] = [];
  let link: LinkState = 'up';
  let last: Promise<void> = Promise.resolve();
  const c = new Confirmer({ api, link: () => link, show: () => undefined, say: (x, _e, d) => { notes.push(x); details.push(d); }, where: () => 'here', writtenWaitMs });
  const ask: Ask = (s: ConfirmSpec) => {
    last = c.ask(s);
  };
  const asked = () => last;
  const ops = () => core.calls.filter((x) => (x.cmd.startsWith('key_') || x.cmd === 'standing_prepare') && x.prepare_id !== KEY_PROBE_ID).map(({ cmd, prepare_id: _p, expect_store: _e, ...f }) => ({ cmd, ...f }));
  const calls = (cmd: string) => core.calls.filter((x) => x.cmd === cmd);
  return { core, api, c, ask, asked, notes, details, ops, calls, setLink: (l: LinkState) => { link = l; } };
}
const noop = () => undefined;
const IN = { id: 'AAM493-7', from: 'AAM493', to: 'AAM491', service: 'mars' };
const flush = () => new Promise((r) => setTimeout(r, 0));

describe('gale-key: write, then prepare by msg_id, then one y that keys', () => {
  it('the request writes first (no y, nothing keyed), the question shows the summary, and the y confirms what was written', async () => {
    const r = rig();
    askQslReceipt(r.ask, r.api, IN, noop);
    await r.asked();
    const q = r.c.open!;
    // Step 1: the receipt is written before the question, and is `written`, not sent.
    expect(r.calls('qsl')).toHaveLength(1);
    const out = q.written[0];
    expect(r.core.outbox.find((m) => m.id === out)!.core_state).toBe('written');
    // Step 2: one prepare, by its msg_id; the summary is in the question, with no frequency.
    expect(r.ops()).toEqual([{ cmd: 'key_prepare', msg_id: out }]);
    expect(q.lines.join('\n')).toContain(t('confirm.written-line', { ids: out }));
    expect(q.lines.slice(-2)).toEqual([
      keySummary(out, 'MARS', 'PRAC-A'),
      stationIdSummary(false, t('confirm.control', { value: 'local' }) + t('confirm.ptt', { value: 'RTS' })),
    ]);
    expect(q.lines.join('\n')).not.toMatch(/kHz|MHz|\d{4}\.\d/);
    // Step 3: the y keys it; nothing else runs again. The message stays written until gale-key's
    // result file says keyed (sent).
    await r.c.yes(q);
    expect(r.ops().map((x) => x.cmd)).toEqual(['key_prepare', 'key_confirm']);
    expect(r.calls('qsl')).toHaveLength(1);
    expect(r.notes.at(-1)).toBe(`${receiptQueued(out)}. ${t('confirm.asked-of-gale-key', { what: out, note: "the message stays written until gale-key's BURST.key.json says keyed (sent) or refused (failed)" })}`);
    expect(r.core.outbox.find((m) => m.id === out)!.core_state).toBe('written');
    r.core.deliverKeyResults();
    expect(r.core.outbox.find((m) => m.id === out)!.core_state).toBe('sent');
  });
  it('n: key_cancel; the core cancels the receipt and clears the QSL mark K set (e582a25), and the line says so', async () => {
    const r = rig();
    askQslReceipt(r.ask, r.api, IN, noop);
    await r.asked();
    const out = r.c.open!.written[0];
    expect(r.core.inbox.find((m) => m.id === IN.id)!.qsl).toContain(r.core.station);
    r.c.no();
    await waitFor(() => expect(r.notes.at(-1)).toBe(`${t('confirm.no-not-keyed')}; ${t('confirm.undone-receipt', { id: out })}`));
    expect(r.ops().map((x) => x.cmd)).toEqual(['key_prepare', 'key_cancel']);
    expect(r.core.outbox.find((m) => m.id === out)!.core_state).toBe('cancelled');
    expect(r.core.inbox.find((m) => m.id === IN.id)!.qsl).not.toContain(r.core.station);
  });
  it('n on a release from held: the core holds it again (e582a25), and the line says so; a y keeps it going', async () => {
    const r = rig();
    r.core.handle({ cmd: 'compose_send', template: 'GENADMIN_SIMPLE', service: 'mars', routing: 'AAM492', to: 'AAM492', subj: 'S', remarks: 'T' });
    const m = r.core.outbox[0];
    m.core_state = 'held';
    askRelease(r.ask, r.api, { id: m.id, to: m.to, service: 'mars', core_state: 'held' }, noop);
    await r.asked();
    expect(r.c.open!.lines).toContain(t('ask-release.line', { id: m.id, to: m.to }));
    r.c.no();
    await waitFor(() => expect(r.notes.at(-1)).toBe(`${t('confirm.no-not-keyed')}; ${t('confirm.undone-held', { id: m.id })}`));
    expect(m.core_state).toBe('held');
    // A requeue from held, n: held again too.
    askRequeue(r.ask, r.api, { id: m.id, to: m.to, service: 'mars', core_state: 'held' }, noop);
    await r.asked();
    r.c.no();
    await waitFor(() => expect(r.notes.at(-1)).toBe(`${t('confirm.no-not-keyed')}; ${t('confirm.undone-held', { id: m.id })}`));
    expect(m.core_state).toBe('held');
  });
  it('K on a message that takes no receipt: no question, nothing marked, and the line says why and offers k', async () => {
    const r = rig();
    r.core.practiceDecodes();
    const dec = r.core.inbox.find((m) => m.unverified)!;
    askQslReceipt(r.ask, r.api, { id: dec.id, from: dec.from, to: dec.to, service: 'mars' }, noop);
    await r.asked();
    expect(r.c.open).toBeNull();
    await waitFor(() => expect(r.notes.at(-1)).toBe(t('ask-qsl.no-receipt', { id: dec.id, why: 'an unverified modem decode takes no receipt; K the message the core read from it' })));
    expect(dec.qsl).not.toContain(r.core.station);
    expect(r.ops()).toEqual([]);
  });
  it('n on a compose send: the message stays written, "Waiting for the key", with no read', async () => {
    const r = rig();
    const spec: ConfirmSpec = { title: 'Send', lines: [], question: 'Send it?', gate: 'traffic', service: 'none', write: async () => {
      const w = await r.api.compose_send({ template: 'GENADMIN_SIMPLE', service: 'mars', routing: 'AAM492', to: 'AAM492', subj: 'S', remarks: 'T', confirm: 'Y' });
      return { text: 'queued', ids: [String(w.id ?? w.out_id ?? '')] };
    } };
    r.ask(spec);
    await r.asked();
    const out = r.c.open!.written[0];
    r.c.no();
    await flush();
    expect(r.notes.at(-1)).toBe(`${t('confirm.no-not-keyed')}; ${out} ${waitingKey()}`);
    expect(r.core.outbox.find((m) => m.id === out)!.core_state).toBe('written');
    expect(outStateText({ id: out, core_state: 'written' })).toBe(t('out-state', { word: t('out-state-written'), state: 'WRITTEN' }));
  });
  it('review blocker 1: the link down at the y cancels the prepare (inside the try), and the message stays written', async () => {
    const r = rig();
    askQslReceipt(r.ask, r.api, IN, noop);
    await r.asked();
    const q = r.c.open!;
    r.setLink('down');
    await r.c.yes(q);
    await flush();
    expect(r.ops().map((x) => x.cmd)).toEqual(['key_prepare', 'key_cancel']);
    expect(r.core.keyPrepared.get(q.prepareIds[0])!.state).toBe('cancelled');
    expect(r.notes.at(-1)).toMatch(new RegExp(`^${esc(t('confirm.refused-core-down', { refused: refused() }))}; .* ${esc(waitingKey())}`));
  });
  it('the question closed another way (a store change, first start): key_cancel', async () => {
    const r = rig();
    askQslReceipt(r.ask, r.api, IN, noop);
    await r.asked();
    const id = r.c.open!.prepareIds[0];
    r.c.cancel('question closed');
    await flush();
    expect(r.core.keyPrepared.get(id)!.state).toBe('cancelled');
  });
  it('refused after the y (the route changed): key_cancel, never key_confirm', async () => {
    const r = rig();
    askQslReceipt(r.ask, r.api, IN, noop);
    await r.asked();
    r.core.modem = 'some other route';
    await r.c.yes(r.c.open!);
    await flush();
    expect(r.ops().map((x) => x.cmd)).toEqual(['key_prepare', 'key_cancel']);
  });
  it("Alex's ruling: a core without gale-key's key calls refuses every burst send, and nothing is written", async () => {
    for (const reply of [
      { ok: false, error: 'unknown cmd; use status, scanner_status, scanner_hold, list, get, send' },
      { ok: false, error: 'request timed out', delivery: 'unknown' },
      { ok: true },
    ]) {
      const r = rig();
      const h = r.core.handle.bind(r.core);
      r.core.handle = (req: CoreRequest) => (req.cmd === 'key_cancel' ? (reply as never) : h(req));
      askQslReceipt(r.ask, r.api, IN, noop);
      await r.asked();
      expect(r.c.open, JSON.stringify(reply)).toBeNull();
      expect(r.notes.at(-1)!.includes(noKeyCalls()), r.notes.at(-1)).toBe(true);
      expect(r.calls('qsl')).toEqual([]);
    }
  });
  it('keyCallsMissing: only an ok reply with `dropped` means the key calls are there', () => {
    expect(keyCallsMissing({ ok: true, prepare_id: 'gale-web-probe', dropped: false })).toBeNull();
    expect(keyCallsMissing({ ok: false, error: 'unknown cmd; use status, list' })).toBe(noKeyCalls());
    expect(keyCallsMissing({ ok: false, error: 'Unknown command' })).toBe(noKeyCalls());
    expect(keyCallsMissing({ ok: false, error: 'training is on: no keying' })).toBe(t('confirm.no-key-calls-answered', { base: noKeyCalls(), error: 'training is on: no keying' }));
    expect(keyCallsMissing({ ok: true })).toBe(noKeyCalls());
  });
  it('second review 2: a reconnect between the probe and the write refuses it; nothing is written', async () => {
    const r = rig();
    const h = r.core.handle.bind(r.core);
    r.core.handle = (req: CoreRequest) => {
      const out = h(req);
      if (req.cmd === 'key_cancel' && req.prepare_id === KEY_PROBE_ID) r.c.connectionLost();
      return out;
    };
    askQslReceipt(r.ask, r.api, IN, noop);
    await r.asked();
    expect(r.c.open).toBeNull();
    expect(r.notes.at(-1)).toBe(`${refused()}: ${connLost()}`);
    expect(r.calls('qsl')).toEqual([]);
  });
  it('second review 3: the core writes on its own tick; the prepare waits for `written`', async () => {
    const r = rig();
    r.core.writeTickMs = 400;
    askQslReceipt(r.ask, r.api, IN, noop);
    await r.asked();
    const out = r.c.open!.written[0];
    const firstPrepare = r.core.calls.findIndex((x) => x.cmd === 'key_prepare');
    expect(r.core.calls.slice(0, firstPrepare).filter((x) => x.cmd === 'get' && x.id === out).length).toBeGreaterThan(1);
    expect(r.ops()).toEqual([{ cmd: 'key_prepare', msg_id: out }]);
  });
  it('a write the core has not made yet is said while it waits, before the question (choice 6, 2026-12-04)', async () => {
    const r = rig();
    r.core.writeTickMs = 600;
    askQslReceipt(r.ask, r.api, IN, noop);
    // The receipt is queued (the form would be empty by now) and not yet written: no question, and the line says why.
    await waitFor(() => expect(r.calls('qsl')).toHaveLength(1));
    await waitFor(() => {
      const out = r.core.outbox[0].id;
      expect(r.notes.at(-1)).toBe([receiptQueued(out), t('confirm.write-pending', { ids: out })].join('; '));
    });
    expect(r.c.open).toBeNull();
    expect(r.ops()).toEqual([]);
    await r.asked();
    expect(r.c.open).not.toBeNull();
    expect(r.ops().map((x) => x.cmd)).toEqual(['key_prepare']);
  });
  it('a write made on the core\'s usual tick says nothing extra', async () => {
    const r = rig();
    askQslReceipt(r.ask, r.api, IN, noop);
    await r.asked();
    expect(r.c.open).not.toBeNull();
    expect(r.notes.filter((x) => new RegExp(pendingWritePattern()).test(x))).toEqual([]);
  });
  it('keeps waiting when the core still reports the message queued past the reply deadline', async () => {
    const r = rig(600);
    r.core.writeTickMs = 1_100;
    askQslReceipt(r.ask, r.api, IN, noop);
    await waitFor(() => expect(r.notes.at(-1)).toMatch(new RegExp(pendingWritePattern())));
    expect(r.c.open).toBeNull();
    expect(r.ops()).toEqual([]);
    await r.asked();
    expect(r.c.open).not.toBeNull();
    expect(r.c.open!.written).toHaveLength(1);
    expect(r.ops().map((x) => x.cmd)).toEqual(['key_prepare']);
  });
  it('a write the core holds for the turnaround gap past the wait is said to be held for it, then the question follows (#127)', async () => {
    const r = rig(600);
    r.core.gapHeldUntil = Date.now() + 1_800;
    askQslReceipt(r.ask, r.api, IN, noop);
    await waitFor(() => expect(r.notes.at(-1)).toMatch(new RegExp(esc(t('confirm.write-held-gap', { ids: '\u0000' })).replace('\u0000', 'AAM491-\\d+'))));
    expect(r.c.open).toBeNull();
    expect(r.ops()).toEqual([]);
    expect(r.notes.some((x) => new RegExp(esc(t('confirm.wait-not-confirmed', { id: '\u0000' })).replace('\u0000', 'AAM491-\\d+')).test(x))).toBe(false);
    await r.asked();
    expect(r.c.open!.written).toHaveLength(1);
    expect(r.ops().map((x) => x.cmd)).toEqual(['key_prepare']);
  });
  it('does not prepare a queued message on a replacement connection', async () => {
    const r = rig();
    r.core.writes = false;
    askQslReceipt(r.ask, r.api, IN, noop);
    await waitFor(() => expect(r.notes.at(-1)).toMatch(new RegExp(pendingWritePattern())));
    r.c.connectionLost();
    await r.asked();
    expect(r.c.open).toBeNull();
    expect(r.ops()).toEqual([]);
    expect(r.notes.at(-1)).toContain(connLost());
    expect(r.notes.at(-1)).toMatch(new RegExp(esc(t('confirm.ids-stay-outbox', { ids: '\u0000' })).replace('\u0000', 'AAM491-\\d+')));
  });
  it('second review 3: written not confirmed in time: no prepare, no question, and it says so', async () => {
    const r = rig(600);
    r.api.get = async () => ({ ok: false, error: 'no reply' });
    askQslReceipt(r.ask, r.api, IN, noop);
    await r.asked();
    expect(r.c.open).toBeNull();
    expect(r.ops()).toEqual([]);
    expect(r.notes.at(-1)).toMatch(new RegExp(`${esc(t('confirm.wait-not-confirmed', { id: '\u0000' })).replace('\u0000', 'AAM491-\\d+')}$`));
  });
  it('second review 5: a release while a standing grant is on says the grant may key it before the y', async () => {
    const r = rig();
    r.core.standing.add('routing');
    const q = await withYes(() => r.api.compose_send({ template: 'GENADMIN_SIMPLE', service: 'mars', routing: 'AAM492', to: 'AAM492', subj: 'S', remarks: 'T' }));
    r.core.outbox.find((m) => m.id === String(q.id))!.core_state = 'held';
    askRelease(r.ask, r.api, { id: String(q.id), to: 'AAM492', service: 'mars' }, noop);
    await r.asked();
    expect(r.c.open!.lines.join('\n')).toContain(expectedSheetText('confirm.standing-may-key-is', { grants: 'routing' }));
  });
  it('second review nit: one confirm went, then the connection was lost: the line says which', async () => {
    const r = rig();
    r.ask({
      title: 't', gate: 'traffic', service: { items: ['mars'], what: 'x' }, lines: [], question: 'q', refused: 'not sent',
      write: async () => {
        const a = await r.api.compose_send({ template: 'GENADMIN_SIMPLE', service: 'mars', routing: 'AAM492', to: 'AAM492', subj: 'A', remarks: 'T' });
        const b = await r.api.compose_send({ template: 'GENADMIN_SIMPLE', service: 'mars', routing: 'AAM493', to: 'AAM493', subj: 'B', remarks: 'T' });
        return { text: 'two written', ids: [String(a.id), String(b.id)] };
      },
    });
    await r.asked();
    const q = r.c.open!;
    const [first, second] = q.written;
    const h = r.core.handle.bind(r.core);
    r.core.handle = (req: CoreRequest) => {
      const out = h(req);
      if (req.cmd === 'key_confirm') r.core.conn++;
      return out;
    };
    await r.c.yes(q);
    const why = t('confirm.not-keyed', { error: 'that y dialog was opened on another connection: confirm it there, or open it again here' });
    const result = t('confirm.lost-then', { done: '\u0000', lost: connLost(), why });
    const pattern = esc(result).replace('\u0000', esc(askedHead(first)) + '.*');
    expect(r.notes.at(-1)).toMatch(new RegExp(`^${pattern}; ${esc(second)} ${esc(waitingKey())}$`));
  });
  it('a write that writes nothing: no prepare, no question (never confirm a send that queued nothing)', async () => {
    const r = rig();
    r.ask({
      title: 't', gate: 'traffic', service: { items: ['mars'], what: 'x' }, lines: [], question: 'q', refused: 'not sent',
      write: async (): Promise<WriteResult> => ({ text: 'nothing to send', ids: [] }),
    });
    await r.asked();
    expect(r.c.open).toBeNull();
    expect(r.ops()).toEqual([]);
    expect(r.notes.at(-1)).toBe('nothing to send');
  });
  it('an unbound prepare is refused by the core, and the Confirmer never sends one', async () => {
    const r = rig();
    expect((await r.api.call('key_prepare', {})).error).toBe('give msg_id or burst: the written burst the y dialog keys');
    expect((await r.api.key_prepare({ msg_id: 'NOT-WRITTEN' })).error).toMatch(/no message or burst NOT-WRITTEN/);
    r.core.calls.length = 0;
    askQslReceipt(r.ask, r.api, IN, noop);
    await r.asked();
    for (const p of r.ops().filter((x) => x.cmd === 'key_prepare')) expect(Object.keys(p)).toEqual(['cmd', 'msg_id']);
  });
  it('a mode turned on prepares its standing grant before the question, keeps the standing line, and grants after the act', async () => {
    const r = rig();
    askRoutingOn(r.ask, r.api, noop);
    await r.asked();
    expect(r.ops()).toEqual([{ cmd: 'standing_prepare', mode: 'routing', service: 'mars' }]);
    expect(r.c.open!.lines.join('\n')).toContain(t('confirm.standing-grant', { mode: 'routing', service: 'MARS', exp: ` ${t('confirm.answer-within', { s: 120 })}` }));
    expect(r.c.open!.lines[0]).toBe(t('services.standing-line', { names: 'MARS', mode: 'routing' }));
    await r.c.yes(r.c.open!);
    expect(r.calls('bbs_set')).toHaveLength(1);
    expect(r.ops().map((x) => x.cmd)).toEqual(['standing_prepare', 'key_confirm']);
    expect(r.notes.at(-1)?.endsWith(t('confirm.granted', { what: t('confirm.standing-grant-for', { mode: 'routing' }) }))).toBe(true);
    expect([...r.core.standing]).toEqual(['routing']);
  });
  it('a traffic question with no burst and no mode (a tune, a setting) never prepares', async () => {
    const r = rig();
    r.ask({ title: 't', gate: 'traffic', service: 'none', lines: [], question: 'q', act: async () => ({ text: 'done' }) });
    await r.asked();
    await r.c.yes(r.c.open!);
    expect(r.ops()).toEqual([]);
  });
  it('a second send while an act runs after its y is refused: one question at a time', async () => {
    const r = rig();
    let release: () => void = noop;
    const held = new Promise<void>((res) => { release = res; });
    r.ask({
      title: 'first', gate: 'traffic', service: 'none', lines: [], question: 'q', refused: 'not done',
      act: async () => {
        await held;
        return { text: 'first done' };
      },
    });
    await r.asked();
    const running = r.c.yes(r.c.open!);
    await flush();
    askQslReceipt(r.ask, r.api, IN, noop);
    await r.asked();
    expect(r.notes.at(-1)).toBe(`${refused()}: ${oneAtATime()}`);
    expect(r.calls('qsl')).toEqual([]);
    release();
    await running;
  });
  it('gale-key refusing: its reason is shown, and the message stays written', async () => {
    const r = rig();
    r.core.keyResult = 'refused';
    askQslReceipt(r.ask, r.api, IN, noop);
    await r.asked();
    const out = r.c.open!.written[0];
    await r.c.yes(r.c.open!);
    expect(r.notes.at(-1)).toBe(`${receiptQueued(out)}. ${t('confirm.refused-what', { who: 'gale-key', what: out, reason: 'refused: practice refusal' })}; ${out} ${waitingKey()}`);
  });
  it('the 0.5 s rule: key_confirm is held until KEY_MIN_MS after the prepare, never sent sooner', async () => {
    const r = rig();
    askQslReceipt(r.ask, r.api, IN, noop);
    await r.asked();
    const t0 = Date.now();
    await r.c.yes(r.c.open!);
    const k = r.core.calls.find((x) => x.cmd === 'key_confirm');
    expect(k).toBeDefined();
    expect(Date.now() - t0).toBeGreaterThanOrEqual(KEY_MIN_MS - 100);
    expect(r.notes.at(-1)).not.toMatch(/too soon/);
  });
  it('(b) the WebSocket reconnecting while a y question is open closes it: "connection lost, open it again"; no confirm, no retry', async () => {
    const r = rig();
    askQslReceipt(r.ask, r.api, IN, noop);
    await r.asked();
    const out = r.c.open!.written[0];
    r.c.connectionLost();
    expect(r.c.open).toBeNull();
    expect(r.notes.at(-1)).toBe(`${connLost()}; ${out} ${waitingKey()}`);
    await flush();
    expect(r.ops().map((x) => x.cmd)).toEqual(['key_prepare']);
  });
  it('(b) in the app: the link dropping with a key question open closes it with those words', async () => {
    const core = new StubCore();
    const t = new StubTransport(core, 0);
    render(<App transport={t} initial={{ screen: 'MSG-INBOX' }} />);
    await screen.findByTestId('inbox-row-0');
    fireEvent.keyDown(window, { key: 'ArrowDown' });
    fireEvent.keyDown(window, { key: 'K' });
    await screen.findByTestId('confirm');
    t.setDown(true);
    await waitFor(() => expect(screen.queryByTestId('confirm')).toBeNull());
    expect(screen.getByTestId('help-line').textContent).toMatch(new RegExp(`^${esc(connLost())}; `));
    t.setDown(false);
  });
  it('(c) the core no longer holds the dialog on this connection: the same words, and nothing is retried', async () => {
    for (const gone of ['held', 'another']) {
      const r = rig();
      askQslReceipt(r.ask, r.api, IN, noop);
      await r.asked();
      const q = r.c.open!;
      if (gone === 'held') r.core.keyPrepared.get(q.prepareIds[0])!.state = 'cancelled';
      else r.core.conn++;
      await r.c.yes(q);
      expect(r.notes.at(-1), gone).toContain(connLost());
      expect(r.notes.at(-1), gone).toContain(t('confirm.not-keyed', {
        error: gone === 'held'
          ? 'no such y dialog held (cancelled, used or expired): open it again'
          : 'that y dialog was opened on another connection: confirm it there, or open it again here',
      }));
      expect(r.core.calls.filter((x) => x.cmd === 'key_confirm'), gone).toHaveLength(1);
    }
  });
  it('(a) only core/client.ts opens a socket to the core: prepare, confirm and cancel ride its one WebSocket', () => {
    const SRC = join(__dirname, '..');
    const openers: string[] = [];
    const walk = (d: string) => {
      for (const f of readdirSync(d)) {
        const p = join(d, f);
        if (statSync(p).isDirectory()) walk(p);
        else if (/\.tsx?$/.test(f) && !/\.test\.tsx?$/.test(f) && /new\s+(WebSocket|EventSource|XMLHttpRequest)\s*\(|\bfetch\s*\(|sendBeacon\s*\(/.test(readFileSync(p, 'utf8'))) openers.push(relative(SRC, p));
      }
    };
    walk(SRC);
    // core/stub-air.ts is the stub's air to the dev server (vite.config.ts stubAir), dev only: no core.
    expect(openers).toEqual(['core/client.ts', 'core/stub-air.ts']);
  });
  it('key_confirm made without a y is refused at the send; nothing reaches the core', async () => {
    const r = rig();
    expect(await r.api.key_confirm({ prepare_id: 'KP-9', confirm: 'Y' })).toMatchObject({ ok: false, error: noYes() });
    expect(r.ops()).toEqual([]);
  });
  it('the guard: a screen never makes a key call, only confirm/controller.ts', () => {
    const src = (call: string) => `import type { Api } from '../core/api';\nexport function f(api: Api) { void api.${call}; }\n`;
    for (const c of ["key_prepare({ msg_id: 'X' })", "key_confirm({ prepare_id: 'X', confirm: 'Y' })", "key_cancel('X')"]) {
      expect(checkSource('src/screens/planted.tsx', src(c)).map((v) => v.what), c).toEqual([expect.stringMatching(/changes something/)]);
    }
  });
});

// Roadmap #18 stage 1, item 6 (the core's docs/api.md, "key_prepare, key_confirm, key_cancel: the
// operator's y"): the prepare's `confirm` carries `service`, `channel` (the label the station
// controller chose) and `id` (whether the service's table needs a station ID).
describe('the y question: the service, the channel the controller chose, and the station ID', () => {
  /** Every reply to `cmd` is passed through `f` (a core answering in the shape under test). */
  const answer = (r: ReturnType<typeof rig>, cmd: string, f: (reply: CoreReply, req: CoreRequest) => CoreReply) => {
    const h = r.core.handle.bind(r.core);
    r.core.handle = (req: CoreRequest): CoreReply => (req.cmd === cmd ? f(h(req), req) : h(req));
  };
  const both = () => {
    const r = rig();
    r.core.radio.worked = new Set(['mars', 'amateur']);
    return r;
  };

  it('shows the three from the confirm, the channel as a label, and names no transmit world', async () => {
    const r = both();
    // The controller link: no WAV and no gale-key token, so no control, PTT or burst in the summary.
    answer(r, 'key_prepare', (p, req) => (p.ok ? { ...p, confirm: { kind: 'air', service: 'amateur', channel: 'PRAC-HFL-2', id: true, msg_id: req.msg_id } } : p));
    askQslReceipt(r.ask, r.api, { ...IN, service: 'amateur' }, noop);
    await r.asked();
    const q = r.c.open!;
    const out = q.written[0];
    expect(q.lines.slice(-2)).toEqual([
      keySummary(out, 'AMATEUR', 'PRAC-HFL-2'),
      stationIdSummary(true),
    ]);
    expect(q.lines.join('\n')).not.toMatch(/transmit world|tx.world|transmits|kHz|MHz|\d{4}\.\d/i);
  });

  it('no station-wide transmit setting is read: a station that works both sends either service, with no tx-world row in the core', async () => {
    const r = both();
    r.core.settings.op.table = r.core.settings.op.table.filter((x) => x.key !== 'tx-world');
    for (const w of ['mars', 'amateur'] as const) {
      askQslReceipt(r.ask, r.api, { ...IN, service: w }, noop);
      await r.asked();
      expect(r.c.open, w).not.toBeNull();
      r.c.no();
      // The settings are read only for the names check (a private service's own address), never to pick a service.
      if (w === 'mars') expect(r.calls('settings_list')).toEqual([]);
    }
  });

  it("a mode's standing grant is asked for its service, and its line names it", async () => {
    const r = both();
    answer(r, 'standing_prepare', (p, req) => (p.ok ? { ...p, confirm: { kind: 'standing', mode: req.mode, service: req.service } } : p));
    askRoutingOn(r.ask, r.api, noop);
    await r.asked();
    expect(r.ops()).toEqual([{ cmd: 'standing_prepare', mode: 'routing', service: 'mars' }]);
    expect(r.c.open!.lines).toContain(t('confirm.standing-grant', { mode: 'routing', service: 'MARS', exp: ` ${t('confirm.answer-within', { s: 120 })}` }));
  });

  // The core's docs/api.md, "key_prepare, key_confirm, key_cancel", with the controller: key_confirm
  // reads the controller's channel again; when the radio moved, nothing is sent, the call answers
  // `asked: false` with the new channel and a new dialog (the old one is spent), "and the kiosk
  // asks the y again".
  const cancels = (r: ReturnType<typeof rig>) => r.core.calls.filter((x) => x.cmd === 'key_cancel' && x.prepare_id !== KEY_PROBE_ID).map((x) => x.prepare_id);
  it('the radio moved since the question (asked false): the kiosk asks the y again by itself, showing the new channel, and only a second y keys', async () => {
    const r = both();
    askQslReceipt(r.ask, r.api, IN, noop);
    await r.asked();
    const q = r.c.open!;
    const out = q.written[0];
    expect(q.lines).toContain(keySummary(out, 'MARS', 'PRAC-A'));
    r.core.sendChannel.mars = 'PRAC-B'; // the radio moves on its schedule, after the question
    await r.c.yes(q);
    // Nothing was sent, and a new question is open: the first y is never carried over to the new channel.
    expect(r.core.keyAsked).toEqual([]);
    const again = r.c.open!;
    expect(again).not.toBeNull();
    expect(again.seq).not.toBe(q.seq);
    expect(again.written).toEqual([out]);
    expect(again.prepareIds).toHaveLength(1);
    expect(again.prepareIds).not.toEqual(q.prepareIds);
    expect(again.spec.title).toBe(q.spec.title);
    expect(again.lines).toEqual([
      t('confirm.moved-line', { was: 'PRAC-A', now: 'PRAC-B', msg: out }),
      keySummary(out, 'MARS', 'PRAC-B'),
      stationIdSummary(false, t('confirm.control', { value: 'local' }) + t('confirm.ptt', { value: 'RTS' })),
    ]);
    expect(r.c.busy).toBe(true);
    // The old dialog is spent in the core, and the new one is held: neither is cancelled.
    await flush();
    expect(cancels(r)).toEqual([]);
    await r.c.yes(again);
    expect(r.core.keyAsked).toEqual([out]);
    expect(r.c.open).toBeNull();
    expect(r.notes.at(-1)).toBe(`${receiptQueued(out)}. ${t('confirm.asked-of-gale-key', { what: out, note: "the message stays written until gale-key's BURST.key.json says keyed (sent) or refused (failed)" })}`);
    expect(r.calls('key_confirm').map((x) => x.prepare_id)).toEqual([q.prepareIds[0], again.prepareIds[0]]);
    await flush();
    expect(cancels(r)).toEqual([]);
  });

  it('No on the question asked again drops the new dialog; the message stays written. If the radio moves again, it is asked again', async () => {
    const r = both();
    askQslReceipt(r.ask, r.api, IN, noop);
    await r.asked();
    const q = r.c.open!;
    const out = q.written[0];
    r.core.sendChannel.mars = 'PRAC-B';
    await r.c.yes(q);
    const second = r.c.open!;
    r.core.sendChannel.mars = 'PRAC-C';
    await r.c.yes(second);
    const third = r.c.open!;
    expect(third.lines[0]).toBe(t('confirm.moved-line', { was: 'PRAC-B', now: 'PRAC-C', msg: out }));
    expect(third.lines[1]).toBe(keySummary(out, 'MARS', 'PRAC-C'));
    r.c.no();
    await waitFor(() => expect(r.notes.at(-1)).toBe(`${t('confirm.no-not-keyed')}; ${t('confirm.undone-receipt', { id: out })}`));
    expect(cancels(r)).toEqual([third.prepareIds[0]]);
    expect(r.core.keyAsked).toEqual([]);
    expect(r.core.outbox.find((m) => m.id === out)!.core_state).toBe('cancelled');
  });

  it('two messages in one question, one keyed and one moved: asked again for the moved one only, and the last line says both', async () => {
    const r = both();
    const send = () => r.api.compose_send({ template: 'GENADMIN_SIMPLE', service: 'mars', routing: 'PRAC-TWO', to: 'PRAC-TWO', subj: 'S', remarks: 'T' });
    r.ask({
      title: 'two sends', gate: 'traffic', lines: [], question: 'Send them?', refused: 'not sent',
      service: { items: ['mars'], what: 'these messages' },
      write: async () => {
        const a = await send();
        const b = await send();
        return { text: 'queued two', ids: [String(a.id), String(b.id)] };
      },
    });
    await r.asked();
    const q = r.c.open!;
    const [a, b] = q.written;
    // The radio moves after the first message is handed down.
    answer(r, 'key_confirm', (k) => {
      r.core.sendChannel.mars = 'PRAC-B';
      return k;
    });
    await r.c.yes(q);
    expect(r.core.keyAsked).toEqual([a]);
    const again = r.c.open!;
    expect(again.written).toEqual([b]);
    expect(again.lines.slice(0, 2)).toEqual([
      t('confirm.moved-line', { was: 'PRAC-A', now: 'PRAC-B', msg: b }),
      t('confirm.first-y-stands', { said: t('confirm.asked-of-gale-key', { what: a, note: "the message stays written until gale-key's BURST.key.json says keyed (sent) or refused (failed)" }) }),
    ]);
    await r.c.yes(again);
    expect(r.core.keyAsked).toEqual([a, b]);
    expect(r.notes.at(-1)).toMatch(new RegExp(`^queued two\\. ${esc(askedHead(a))}.*\\. ${esc(askedHead(b))}`));
  });

  it('the screen changed while the y was being confirmed: the y is not asked again on another screen; the new dialog is dropped and the message stays written', async () => {
    const core = new StubCore();
    core.radio.worked = new Set(['mars', 'amateur']);
    const api = makeApi(new StubTransport(core, 0));
    const notes: string[] = [];
    let where = 'MSG-VIEW';
    const c = new Confirmer({ api, link: () => 'up', show: () => undefined, say: (x) => notes.push(x), where: () => where });
    let last: Promise<void> = Promise.resolve();
    askQslReceipt((s2) => { last = c.ask(s2); }, api, IN, noop);
    await last;
    const q = c.open!;
    const out = q.written[0];
    core.sendChannel.mars = 'PRAC-B';
    const h = core.handle.bind(core);
    core.handle = (req: CoreRequest): CoreReply => {
      if (req.cmd === 'key_confirm') where = 'MAIN'; // the operator left while the y was on its way
      return h(req);
    };
    await c.yes(q);
    expect(c.open).toBeNull();
    expect(notes.at(-1)).toBe(
      receiptQueued(out) + '. ' +
      t('confirm.not-keyed-moved', { what: out, was: 'PRAC-A', now: 'PRAC-B' }) +
      t('confirm.not-asked-again', { why: t('confirm.why-screen-changed') }) + `; ${out} ${waitingKey()}`,
    );
    await flush();
    const dropped = core.calls.filter((x) => x.cmd === 'key_cancel' && x.prepare_id !== KEY_PROBE_ID).map((x) => x.prepare_id);
    expect(dropped).toHaveLength(1);
    expect(dropped).not.toEqual(q.prepareIds);
    expect(core.keyAsked).toEqual([]);
  });

  it('asked false with no new dialog in the answer: nothing to ask again with; not keyed, and the message stays written', async () => {
    const r = both();
    askQslReceipt(r.ask, r.api, IN, noop);
    await r.asked();
    const q = r.c.open!;
    const out = q.written[0];
    answer(r, 'key_confirm', (k) => (k.ok ? { ok: true, kind: 'air', msg_id: out, asked: false, channel_was: 'PRAC-A', channel: 'PRAC-B' } : k));
    await r.c.yes(q);
    expect(r.c.open).toBeNull();
    expect(r.notes.at(-1)).toBe(`${receiptQueued(out)}. ${t('confirm.not-keyed-moved', { what: out, was: 'PRAC-A', now: 'PRAC-B' })}; ${out} ${waitingKey()}`);
  });

  it("key_confirm's `controller` (the station controller's reply) is read; a refusal shows its reason", async () => {
    const r = both();
    askQslReceipt(r.ask, r.api, IN, noop);
    await r.asked();
    const q = r.c.open!;
    answer(r, 'key_confirm', ({ gale_key: _g, ...k }) => (k.ok ? { ...k, controller: { reached: true, answered: true, ok: false, accepted: false, reason: 'refused: practice controller refusal' } } : k));
    await r.c.yes(q);
    const out = q.written[0];
    expect(r.notes.at(-1)).toContain(t('confirm.refused-what', { who: 'gale-key', what: out, reason: 'refused: practice controller refusal' }));
    expect(r.notes.at(-1)).toContain(`${out} ${waitingKey()}`);
  });
});

describe('review: fail closed, and say what was not checked', () => {
  it("fail closed: a services list that can't be read refuses every send before anything is written", async () => {
    const r = rig();
    const h = r.core.handle.bind(r.core);
    r.core.handle = (req) => (req.cmd === 'services_list' ? { ok: false, error: 'no reply' } : h(req));
    askQslReceipt(r.ask, r.api, IN, noop);
    await r.asked();
    expect(r.c.open).toBeNull();
    expect(r.notes.at(-1)).toBe(refused() + ': ' + t('services.refuse-unknown', { why: t('services.unreadable', { error: 'no reply' }) }));
    expect(r.calls('qsl').filter((x) => x.send === 'Y')).toEqual([]);
  });
  it('should-fix 7: a name source that fails is named as not checked, never skipped in silence', async () => {
    const r = rig();
    r.core.radio.worked = new Set(['amateur']);
    r.core.settings.served = false;
    const failing = { ...r.api, status: async () => ({ ok: false, error: 'no reply' }) } as typeof r.api;
    const sv = stationServices(await r.api.services_list());
    const known = await otherNames(failing, sv, 'amateur', { ok: false, error: 'no reply' });
    expect(known.unread).toEqual(expect.arrayContaining([
      expectedSheetText('others.unread-address'), expectedSheetText('others.unread-book'), expectedSheetText('others.unread-channels'), expectedSheetText('others.unread-schedule'),
      expectedSheetText('others.unread-window'),
    ]));
  });
  it('should-fix 8: a send whose text gale-web does not hold says "Not checked"', async () => {
    const r = rig();
    r.core.radio.worked = new Set(['amateur']);
    r.ask({ title: 't', gate: 'traffic', service: { items: ['amateur'], what: 'request R-1' }, lines: [], question: 'q', act: async () => ({ text: '' }) });
    await r.asked();
    expect(r.c.open!.lines[0]).toBe(t('others.not-held', { what: 'request R-1' }));
  });
});

describe('gale-key on the status line and the BBS screens (status.keying, 270063f)', () => {
  it('the status line says gale-key\'s state; the BBS screens name the standing grants', async () => {
    const core = new StubCore();
    core.galeKey = 'not answering';
    core.standing.add('routing');
    render(<App transport={new StubTransport(core, 0)} initial={{ screen: 'BBS-ROUTES', layer: 'station' }} />);
    await waitFor(() => expect(screen.getByTestId('st-gale-key').textContent).toBe(t('strip.gale-key', { state: 'not answering' })));
    expect(screen.getByTestId('routes-standing').textContent).toBe(t('routes-standing') + 'routing');
  });
  it('none: a station with no gale-key shows nothing for it', async () => {
    const core = new StubCore();
    core.galeKey = 'none';
    render(<App transport={new StubTransport(core, 0)} />);
    await screen.findByTestId('st-services');
    expect(screen.queryByTestId('st-gale-key')).toBeNull();
  });
});

describe('appliance-core 18d33ed: written, nets, book CSV', () => {
  it('written reads "waiting for the key", never sent; status counts it', () => {
    expect(outStateText({ id: 'X', core_state: 'written' })).toBe(t('out-state', { word: t('out-state-written'), state: 'WRITTEN' }));
    const baseCounts = [
      t('strip.counts-in', { n: 1 }), t('strip.counts-acked', { n: 0 }), t('strip.counts-no-ack', { n: 0 }),
    ];
    expect(countsText({ received: 1, acked: 0, unacked: 0, written: 2 })).toBe([...baseCounts, t('strip.counts-written', { n: 2 })].join(t('strip.counts-sep')));
    expect(countsText({ received: 1 })).toBe(baseCounts.join(t('strip.counts-sep')));
  });
  it("the open net's channel and the end of its sitting", () => {
    expect(netWhere({ ok: true, net: { id: 'NET-3', channel: 'PRAC-A', sitting_end: Date.UTC(2026, 10, 26, 21, 0) / 1000 } })).toBe(netLocation('PRAC-A'));
    // As the core answers it (docs/api.md, "Nets"): a one-element list of the net's row.
    expect(netWhere({ ok: true, net: [{ id: 'NET-3', channel: 'CH01', sitting_end: Date.UTC(2026, 10, 26, 21, 0) / 1000 }] })).toBe(netLocation('CH01'));
    expect(netWhere({ ok: true, net: { id: 'NET-3', channel: '', sitting_end: 0 } })).toBe('');
    expect(netWhere({ ok: false, error: 'unknown cmd net_status' })).toBe('');
  });
  it('the status line shows them for the open net', async () => {
    const core = new StubCore();
    core.net = 'NET-3';
    core.netSittingEnd = Date.UTC(2026, 10, 26, 21, 0) / 1000;
    render(<App transport={new StubTransport(core, 0)} />);
    await waitFor(() => expect(screen.getByTestId('st-net').textContent).toBe(t('strip.net-open', { net: 'NET-3' }) + netLocation('PRAC-A')));
  });
  it('book export carries service; import takes it (and world, for one release), after one question, and names refused rows and left-out columns', async () => {
    const r = rig();
    expect(String((await r.api.book_export()).csv).split('\n')[0]).toBe('name,kind,call,ri,ale,members,note,service');
    askBookImport(r.ask, r.api, 'name,call,note,world,phone\nHAM ONE,N0HAM9,,amateur,x\nBAD NAME!,AAM499,,mars,x\n', noop);
    await r.asked();
    expect(r.c.open!.lines[0]).toBe(t('act.import.line', { n: 2 }));
    expect(r.calls('book_import')).toEqual([]);
    await r.c.yes(r.c.open!);
    expect(r.notes.at(-1)).toMatch(new RegExp('^' + [
      esc(t('act.import.done', { n: 1 })),
      esc(t('act.import.refused', { lines: t('act.import.line-err', { line: 3, err: '\u0000' }) })).replace('\u0000', '.+'),
      esc(t('act.import.dropped', { columns: 'phone' })),
    ].join('; ') + '$'));
    expect(String((await r.api.book_export()).csv)).toContain('HAM ONE,station,N0HAM9,,,,,amateur');
  });
});

// Task 1.3 step 1 (ui-review PLAN.md, E6): the send result in operator words; the core's note, unchanged, goes to
// the help line's hover in a profile whose words do not draw it, and stays in the words where they do.
describe('the send result and the core\'s note', () => {
  afterEach(() => setProfile(null));
  const NOTE = "the message stays written until gale-key's BURST.key.json says keyed (sent) or refused (failed)";
  for (const p of ['classic', 'new'] as const) {
    it(`${p}: the note is ${p === 'new' ? 'the hover' : 'in the words, with no hover'}`, async () => {
      setProfile(p);
      const r = rig();
      askQslReceipt(r.ask, r.api, IN, noop);
      await r.asked();
      const q = r.c.open!;
      const out = q.written[0];
      await r.c.yes(q);
      expect(r.notes.at(-1)).toContain(t('confirm.asked-of-gale-key', { what: out, note: NOTE }));
      if (p === 'new') {
        expect(r.notes.at(-1)).not.toContain(NOTE);
        expect(r.details.at(-1)).toBe(NOTE);
      } else {
        expect(r.notes.at(-1)).toContain(NOTE);
        expect(r.details.at(-1)).toBeUndefined();
      }
    });
  }
});
