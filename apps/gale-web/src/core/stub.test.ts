import { describe, expect, it } from 'vitest';
import { withYes } from './yes';
import { CORE_CALLS, encode, makeApi } from './api';
import { receptionOf, STUB_ROUTE, StubCore, StubTransport } from './stub';
import { hiddenKey } from './secrets';
import netCapture from '../../tests/fixtures/core-fdf8b9b4db77/net.jsonl?raw';
import dutyCapture from '../../tests/fixtures/core-fdf8b9b4db77/duty-log.jsonl?raw';
import chatCapture from '../../tests/fixtures/core-fdf8b9b4db77/chat-plain.jsonl?raw';
import reportCapture from '../../tests/fixtures/core-fdf8b9b4db77/report-monthly.jsonl?raw';
import { recording } from '../../tests/net-replay';

describe('the stub core', () => {
  it('every call has a dev stub or a recorded successful reply (net, duty, monthly report and chat replays)', () => {
    const core = new StubCore();
    // The net, duty, monthly report and chat walks replay the pinned core at its line API. The dev stub
    // keeps its existing status-strip support without a second implementation of those screens.
    const netCalls = new Set(['net_list', 'net_open', 'net_checkin', 'net_checkout', 'net_close', 'net_callup', 'sched_open']);
    const dutyCalls = new Set(['duty_on', 'duty_off', 'duty_status', 'log_add', 'station_log']);
    const captured = recording(netCapture);
    const wire = dutyCapture.trimEnd().split('\n').map((line) => JSON.parse(line));
    const chatWire = chatCapture.trimEnd().split('\n').map((line) => JSON.parse(line));
    const reportWire = reportCapture.trimEnd().split('\n').map((line) => JSON.parse(line));
    for (const cmd of CORE_CALLS) {
      if (netCalls.has(cmd)) {
        expect(captured.some(({ request, reply }) => request.cmd === cmd && reply.ok), cmd).toBe(true);
        continue;
      }
      if (cmd === 'report_monthly') {
        expect(reportWire.some((request, i) => i % 2 === 0 && request.cmd === cmd && reportWire[i + 1].ok), cmd).toBe(true);
        continue;
      }
      if (cmd === 'link_format' || cmd === 'send_chat') {
        expect(chatWire.some((request, i) => i % 2 === 0 && request.cmd === cmd && chatWire[i + 1].ok), cmd).toBe(true);
        continue;
      }
      if (dutyCalls.has(cmd)) {
        expect(wire.some((request, i) => i % 2 === 0 && request.cmd === cmd && wire[i + 1].ok), cmd).toBe(true);
        continue;
      }
      const r = core.handle({ cmd, id: 'AAM493-7', confirm: 'Y', dir: 'in' });
      expect(String(r.error ?? ''), cmd).not.toMatch(/not in this core yet/);
    }
  });

  it('uses only made-up AAM49x calls and carries no hidden keys: no reply has a frequency, channels_list included', () => {
    const core = new StubCore();
    // ACP127_PLAINDRESS is a procedure id (services_list `formats`), not a call.
    const all = JSON.stringify(CORE_CALLS.map((cmd) => core.handle({ cmd, dir: 'in', id: 'AAM493-7' }))).replace(/ACP127_PLAINDRESS/g, '');
    for (const call of all.match(/\bA[A-Z]{2}\d[A-Z0-9]*/g) ?? []) expect(call).toMatch(/^AAM49\d/);
    const keys = all.match(/"([^"]+)":/g) ?? [];
    for (const k of keys) expect(hiddenKey(k)).toBe(false);
    expect(JSON.stringify(core.handle({ cmd: 'channels_list' }))).not.toMatch(/1111000|2222000|3333500/);
  });

  it('queues a composed message and counts it on status', async () => {
    const core = new StubCore();
    core.writes = false; // it stays queued: the write tick (writeTick) would make it written before status is read
    const t = new StubTransport(core, 0);
    const api = makeApi(t);
    const bad = await withYes(() => api.compose_send({ template: 'GENADMIN_SIMPLE', service: 'mars', routing: '', to: '', subj: 'S', remarks: 'T' }));
    expect(bad.ok).toBe(false);
    const r = await withYes(() => api.compose_send({ template: 'GENADMIN_SIMPLE', service: 'mars', routing: 'AAM492', to: 'AAM492', subj: 'S', remarks: 'T' }));
    expect(r.ok).toBe(true);
    expect(r.id).toBe('AAM491-17');
    expect((await api.status()).queued).toBe(1);
  });

  it('marks every reply while training is on', async () => {
    const t = new StubTransport(new StubCore(), 0);
    const api = makeApi(t);
    await api.training({ on: true });
    expect((await api.status()).training).toBe(true);
  });

  it('refuses everything while its link is down', async () => {
    const t = new StubTransport(new StubCore(), 0);
    t.setDown(true);
    expect((await makeApi(t).status()).ok).toBe(false);
  });
});

describe('encode', () => {
  it('sends yes/no as Y/N and drops undefined fields', () => {
    expect(encode('list', { dir: 'in', mine: true, hide_delivered: false, limit: 20, after_id: undefined })).toEqual({ cmd: 'list', dir: 'in', mine: 'Y', hide_delivered: 'N', limit: 20 });
  });
});

describe('Q2: the stub link fails pending requests as the real client does', () => {
  it('a request in flight when the link drops fails at once, unknown, and the core never acted', async () => {
    const core = new StubCore();
    const t = new StubTransport(core, 50);
    const p = withYes(() => makeApi(t).compose_send({ template: 'GENADMIN_SIMPLE', service: 'mars', routing: 'AAM492', to: 'AAM492', subj: 'S', remarks: 'T' }));
    t.setDown(true);
    const r = await p;
    expect(r.ok).toBe(false);
    expect(r.delivery).toBe('unknown');
    t.setDown(false);
    await new Promise((res) => setTimeout(res, 80));
    expect(core.outbox.length).toBe(0);
    expect(core.calls.filter((c) => c.cmd === 'compose_send').length).toBe(0);
  });
  it('a drop and return inside one reply time still fails the request', async () => {
    const t = new StubTransport(new StubCore(), 30);
    const p = makeApi(t).status();
    t.setDown(true);
    t.setDown(false);
    expect((await p).ok).toBe(false);
  });
});

describe('W1: the stub answers as the real core (appliance-core 76390b1)', () => {
  const core = () => new StubCore();
  it('list hides processed and discarded unless include_processed, and pages with after_id', () => {
    const c = core();
    c.inbox[1].processed = true;
    expect((c.handle({ cmd: 'list', dir: 'in' }).messages as { id: string }[]).map((m) => m.id)).toEqual(['AAM493-7', 'AAM495-11']);
    expect((c.handle({ cmd: 'list', dir: 'in', include_processed: 'Y' }).messages as unknown[]).length).toBe(3);
    const p1 = c.handle({ cmd: 'list', dir: 'in', include_processed: 'Y', limit: 2 });
    expect(p1).toMatchObject({ more: true, last_id: 'AAM494-2' });
    const p2 = c.handle({ cmd: 'list', dir: 'in', include_processed: 'Y', limit: 2, after_id: 'AAM494-2' });
    expect(p2).toMatchObject({ more: false, last_id: 'AAM495-11' });
  });
  it('list refuses a limit outside 1 to 1000 and an after_id it does not hold', () => {
    // Every reply ends with store_mode (80f5721).
    expect(core().handle({ cmd: 'list', dir: 'in', limit: 1001 })).toEqual({ ok: false, error: 'limit must be 1 to 1000', store_mode: 'real' });
    expect(core().handle({ cmd: 'list', dir: 'in', limit: 0 })).toEqual({ ok: false, error: 'limit must be 1 to 1000', store_mode: 'real' });
    expect(core().handle({ cmd: 'list', dir: 'in', after_id: 'AAM499-1' })).toEqual({ ok: false, error: 'after_id: no message with that id', store_mode: 'real' });
  });
  it('a row carries no subject and no text; get carries the text with \\r\\r\\n line ends', () => {
    const c = core();
    const row = (c.handle({ cmd: 'list', dir: 'in' }).messages as Record<string, unknown>[])[0];
    expect(row).not.toHaveProperty('subject');
    expect(row).not.toHaveProperty('body');
    const g = c.handle({ cmd: 'get', id: 'AAM493-7' });
    expect((g.messages as { body: string }[])[0].body).toContain('SUBJ/NET CHECK-IN//\r\r\n');
    expect(Object.keys(g).sort()).toEqual(['corrected_text', 'decoded', 'decoded_note', 'events', 'inbox', 'messages', 'ok', 'props', 'reception', 'store_mode']);
  });
  it('retransmit is refused without confirm Y, and names the pinned route itself', () => {
    const c = core();
    expect(c.handle({ cmd: 'retransmit', id: 'AAM493-7', to: 'AAM492' }).ok).toBe(false);
    expect(c.handle({ cmd: 'retransmit', id: 'AAM493-7', to: 'AAM492', confirm: 'Y' })).toMatchObject({ ok: true, route: STUB_ROUTE });
  });
  it('GENADMIN_SIMPLE has the real keys: no class, no dtg', () => {
    const keys = core().formFields().map((f) => f.key);
    expect(keys).toEqual(['prec', 'routing', 'originator', 'from', 'to', 'info', 'channel', 'to_station', 'wrap', 'exer', 'msgid_from', 'subj', 'remarks']);
  });
  it('the gale-tx route reads as the real core names it', () => {
    expect(STUB_ROUTE).toBe('greybeard-ale 110a 600S via gale-tx');
  });
});

// Roadmap #18 stage 1, item 6: the stub follows the core (phoenix_nest_mars docs/api.md, "Services"
// and "Keying: the core asks the station controller"). The refusals' words are the core's own
// (src/route.cpp, src/api_server.cpp). Every call, name and label here is made up.
describe('the stub follows the core: a send carries its own service', () => {
  const HAM = { name: 'PRACTICE HAM', kind: 'station' as const, call: 'PRAC-HAM', ri: '', ale: '', members: [], note: '', source: 'local', service: 'amateur' as const };
  const rig = (world: 'mars' | 'amateur' | 'both' = 'both') => {
    const core = new StubCore();
    core.radio.worked = new Set(world === 'both' ? ['mars', 'amateur'] : [world]);
    core.settings.book.push({ ...HAM, members: [] });
    const api = makeApi(new StubTransport(core, 0));
    const send = (f: Record<string, string>) => withYes(() => api.compose_send({ template: 'GENADMIN_SIMPLE', subj: 'S', remarks: 'T', ...f }));
    const plain = (f: Record<string, string>) => withYes(() => api.compose_send({ template: 'PLAIN', text: 'PRACTICE TEXT', ...f }));
    return { core, api, send, plain };
  };

  it('a message takes the service of its destination\'s book entry, or the one the send names; each message says its service', async () => {
    const r = rig();
    const ham = await r.plain({ to_station: 'PRAC-HAM' });
    expect(ham).toMatchObject({ ok: true, procedure: 'PLAIN', to_targets: ['PRAC-HAM'] });
    const mars = await r.send({ routing: 'AAM492', to: 'AAM492', service: 'mars' });
    expect(mars.ok).toBe(true);
    const rows = ((await r.api.list({ dir: 'out' })).messages ?? []) as Record<string, unknown>[];
    expect(rows.find((m) => m.id === ham.id)).toMatchObject({ service: 'amateur', world: 'amateur' });
    expect(rows.find((m) => m.id === mars.id)).toMatchObject({ service: 'mars', world: 'mars' });
    // `world` is read as `service` for one release; both, differing, is refused.
    expect((await r.send({ routing: 'AAM492', to: 'AAM492', world: 'mars' })).ok).toBe(true);
    expect(await r.send({ routing: 'AAM492', to: 'AAM492', service: 'mars', world: 'amateur' })).toMatchObject({ ok: false, error: 'service mars and world amateur differ: give service only' });
  });

  it('refuses only what the core refuses: a crossing, no service, a service with no table (no format gate since core ee0b898)', async () => {
    const r = rig();
    const before = r.core.outbox.length;
    expect(await r.plain({ to_station: 'PRAC-HAM', service: 'mars' })).toMatchObject({ ok: false, error: 'refused: crossing: a mars message to an amateur station (PRACTICE HAM)' });
    expect(await r.plain({ to_station: 'PRAC-TWO', service: 'amateur' })).toMatchObject({ ok: false, error: 'refused: crossing: an amateur message to a mars station (PRACTICE TWO)' });
    expect(await r.send({ routing: 'AAM492', to: 'AAM492' })).toMatchObject({ ok: false, error: 'no service: an address not in the book needs the service picked at compose' });
    expect(await r.plain({ to_station: 'ALL' })).toMatchObject({ ok: false, error: 'refused: a broadcast (ALL) needs its service named' });
    expect(await r.send({ routing: 'AAM492', to: 'AAM492', service: 'moon' })).toMatchObject({ ok: false, error: 'refused: no table for service `moon`' });
    expect(r.core.outbox).toHaveLength(before);
  });

  it('no longer refuses a send because it is amateur: a station heard on the amateur channels, a receipt and a retransmit go in their own service', async () => {
    const r = rig();
    // Heard on the amateur channels and not in the book: the service the operator picked stands.
    expect((await r.plain({ to_station: 'N0HAM1', service: 'amateur' })).ok).toBe(true);
    expect((await r.send({ routing: 'N0HAM1', to: 'N0HAM1', service: 'mars' })).ok).toBe(true);
    const m = r.core.inbox.find((x) => x.id === 'AAM493-7')!;
    m.service = 'amateur';
    const q = await withYes(() => r.api.qsl({ id: m.id, send: true }));
    expect(q).toMatchObject({ ok: true, sent: true });
    expect(r.core.outbox.find((x) => x.id === q.out_id)!.service).toBe('amateur');
    const t = await withYes(() => r.api.retransmit({ id: m.id, to: 'PRAC-HAM', confirm: 'Y' }));
    expect(t.ok).toBe(true);
    expect(r.core.outbox.find((x) => x.id === t.out_id)!.service).toBe('amateur');
    // Each carries the source message's service, so a crossing is caught by the route function.
    expect(await withYes(() => r.api.retransmit({ id: m.id, to: 'PRAC-TWO', confirm: 'Y' }))).toMatchObject({ ok: false, error: 'refused: crossing: an amateur message to a mars station (PRACTICE TWO)' });
    r.core.settings.book.push({ ...HAM, name: 'PRACTICE HAM 3', call: 'AAM493', members: [] });
    m.service = 'mars';
    expect(await withYes(() => r.api.qsl({ id: m.id, send: true }))).toMatchObject({ ok: false, error: 'receipt refused: refused: crossing: a mars message to an amateur station (PRACTICE HAM 3)' });
    // reply_draft gives the source message's service.
    expect(await r.api.reply_draft(m.id)).toMatchObject({ ok: true, service: 'mars' });
  });

  it('a routing rule needs its service: none named is refused, never kept as MARS; a change keeps it; no ALE address of another service', async () => {
    const r = rig();
    const set = (f: Record<string, string>) => r.core.handle({ cmd: 'route_set', match: 'PRAC*', route: 'PRACTICE', ale: 'PRAC9', ...f });
    // The core's words (src/bbs.cpp set_rule): a new rule that names no service is refused.
    expect(set({})).toMatchObject({ ok: false, error: 'refused: a routing rule needs its service' });
    expect(r.core.rules).toEqual([]);
    expect(set({ service: 'amateur' }).ok).toBe(true);
    expect(set({ world: 'mars' }).ok).toBe(true);
    expect(set({ service: 'moon' })).toMatchObject({ ok: false, error: 'refused: no table for service `moon`' });
    // A change keeps what it does not name (docs/api.md, "Routing rules"): the rule's service too.
    expect(r.core.handle({ cmd: 'route_set', id: String(r.core.rules[0].id), route: 'P2' }).ok).toBe(true);
    const rules = (await r.api.route_list()).rules as Record<string, unknown>[];
    expect(rules.map((x) => [x.route, x.service, x.world])).toEqual([['P2', 'amateur', 'amateur'], ['PRACTICE', 'mars', 'mars']]);
    // An ALE address whose book entry is of another service is a crossing; the rule is not kept.
    expect(set({ service: 'amateur', ale: 'PRAC9,PRAC2' })).toMatchObject({ ok: false, error: 'refused: crossing: an amateur message to a mars station (PRACTICE TWO) (ALE address PRAC2)' });
    expect(r.core.rules).toHaveLength(2);
  });

  it('forms and resends that queue traffic take `service` and go through the route function: none, for an address the book does not hold, is refused', async () => {
    const r = rig();
    const svc = (id: unknown) => r.core.outbox.find((x) => x.id === id)!.service;
    // card_send through its form: form_submit passes its `service` to the call the form runs.
    const card = (f: Record<string, string>) => withYes(() => r.api.form_submit({ form: 'CARD_SEND', to: 'AAM492', ...f }));
    expect(await card({})).toMatchObject({ ok: false, action: 'card_send', error: 'no service: an address not in the book needs the service picked at compose' });
    const sent = await card({ service: 'mars' });
    expect(sent).toMatchObject({ ok: true, action: 'card_send' });
    expect(svc((sent.result as { id: string }).id)).toBe('mars');
    expect(r.core.forms.ran.at(-1)).toEqual({ action: 'card_send', fields: { to: 'AAM492', service: 'mars' } });
    // A station block goes as ACP 127 plaindress; since core ee0b898 no table's format list gates it.
    expect(await card({ service: 'amateur' })).toMatchObject({ ok: true, action: 'card_send' });
    // A destination the book holds needs none named; another service is a crossing.
    r.core.settings.book.push({ ...HAM, name: 'PRACTICE THREE', call: 'AAM493', service: 'mars', members: [] });
    const three = await withYes(() => r.api.form_submit({ form: 'CARD_SEND', to: 'AAM493' }));
    expect(svc((three.result as { id: string }).id)).toBe('mars');
    expect(await withYes(() => r.api.form_submit({ form: 'CARD_SEND', to: 'AAM493', service: 'amateur' }))).toMatchObject({ ok: false, error: 'refused: crossing: an amateur message to a mars station (PRACTICE THREE)' });
    // A bundle: each station's copy goes, or says why not.
    const bundle = await withYes(() => r.api.form_submit({ form: 'BUNDLE_SEND', to: 'AAM492 AAM493' }));
    expect(bundle.result).toMatchObject({ ok: true, sent: [{ station: 'AAM493' }], failed: ['AAM492: no service: an address not in the book needs the service picked at compose'] });
    // The resend queue: a pooled send to ALL is a broadcast, which needs its service named.
    r.core.practiceResends();
    const before = r.core.outbox.length;
    const none = await withYes(() => r.api.parts_queue_send({ request: 'AAM492-41', when: 'NOW' }));
    expect(none).toMatchObject({ ok: true, sends: 0, sent: [], failed: ['PRAC1 part 2: refused: a broadcast (ALL) needs its service named', 'PRAC1 part 3: no service: an address not in the book needs the service picked at compose'] });
    expect(r.core.outbox).toHaveLength(before);
    const went = await withYes(() => r.api.parts_queue_send({ request: 'AAM492-41', when: 'NOW', service: 'mars' }));
    expect(went).toMatchObject({ ok: true, sends: 2, failed: [] });
    for (const x of went.sent as { id: string }[]) expect(svc(x.id)).toBe('mars');
  });

  it("the y: key_prepare's confirm carries the message's service, the channel the controller chose (a label) and whether its table needs a station ID", async () => {
    const r = rig();
    const ham = await r.plain({ to_station: 'PRAC-HAM' });
    const mars = await r.send({ routing: 'PRAC-TWO', to: 'PRAC-TWO' });
    await new Promise((x) => setTimeout(x, r.core.writeTickMs + 20));
    const hp = await r.api.key_prepare({ msg_id: String(ham.id) });
    expect(hp).toMatchObject({ ok: true, expires_s: 120, confirm: { kind: 'air', service: 'amateur', channel: 'PRAC-HFL-2', id: true, msg_id: ham.id } });
    const mp = await r.api.key_prepare({ msg_id: String(mars.id) });
    expect(mp.confirm).toMatchObject({ kind: 'air', service: 'mars', channel: 'PRAC-A', id: false });
    for (const p of [hp, mp]) {
      expect(Object.keys(p.confirm as object)).not.toContain('world');
      expect(JSON.stringify(p)).not.toMatch(/tx.world|kHz|MHz|\d{4}\.\d/i);
    }
    // key_confirm: the controller's reply as `controller`, and as `gale_key` for one release.
    await new Promise((x) => setTimeout(x, 520));
    const k = await withYes(() => r.api.key_confirm({ prepare_id: String(hp.prepare_id), confirm: 'Y' }));
    expect(k).toMatchObject({ ok: true, kind: 'air', msg_id: ham.id, asked: true, controller: { reached: true, answered: true, ok: true, accepted: true, reason: '' } });
    expect(k.gale_key).toEqual(k.controller);
  });

  it('the radio moved since the question: key_confirm sends nothing and answers asked false with the new channel and a new dialog; the old one is spent', async () => {
    const r = rig();
    const mars = await r.send({ routing: 'PRAC-TWO', to: 'PRAC-TWO' });
    await new Promise((x) => setTimeout(x, r.core.writeTickMs + 20));
    const p = await r.api.key_prepare({ msg_id: String(mars.id) });
    expect(p.confirm).toMatchObject({ channel: 'PRAC-A' });
    r.core.sendChannel.mars = 'PRAC-B'; // the controller's send_channel for the service, read again at the y
    await new Promise((x) => setTimeout(x, 520));
    const k = await withYes(() => r.api.key_confirm({ prepare_id: String(p.prepare_id), confirm: 'Y' }));
    expect(k).toMatchObject({
      ok: true, kind: 'air', msg_id: mars.id, asked: false, channel_was: 'PRAC-A', channel: 'PRAC-B', expires_s: 120,
      confirm: { kind: 'air', service: 'mars', channel: 'PRAC-B', id: false, msg_id: mars.id },
      note: "the station controller's channel moved from PRAC-A to PRAC-B: nothing sent; ask the y again",
    });
    expect(k.prepare_id).toMatch(/^KP-/);
    expect(k.prepare_id).not.toBe(p.prepare_id);
    expect(k).not.toHaveProperty('controller');
    expect(r.core.keyAsked).toEqual([]);
    expect(r.core.outbox.find((x) => x.id === mars.id)!.core_state).toBe('written');
    // The old dialog is spent; the new one is held, under the same 0.5 s rule, and hands the message down.
    expect(await withYes(() => r.api.key_confirm({ prepare_id: String(p.prepare_id), confirm: 'Y' }))).toMatchObject({ ok: false, error: 'no such y dialog held (cancelled, used or expired): open it again' });
    expect(await withYes(() => r.api.key_confirm({ prepare_id: String(k.prepare_id), confirm: 'Y' }))).toMatchObject({ ok: false, error: 'too soon after the prompt (under 0.5 s): gale-key would refuse it; still held' });
    await new Promise((x) => setTimeout(x, 520));
    expect(await withYes(() => r.api.key_confirm({ prepare_id: String(k.prepare_id), confirm: 'Y' }))).toMatchObject({ ok: true, kind: 'air', msg_id: mars.id, asked: true });
    expect(r.core.keyAsked).toEqual([mars.id]);
  });

  it('a standing grant is for one service: none named is refused, never read as MARS', async () => {
    const r = rig();
    expect(r.core.handle({ cmd: 'standing_prepare', mode: 'routing' })).toMatchObject({ ok: false, error: 'give the service the mode is for (service)' });
    const p = await r.api.standing_prepare('routing', 'mars');
    expect(p).toMatchObject({ ok: true, confirm: { kind: 'standing', mode: 'routing', service: 'mars' } });
    expect(Object.keys(p.confirm as object)).not.toContain('world');
    await new Promise((x) => setTimeout(x, 520));
    expect(await withYes(() => r.api.key_confirm({ prepare_id: String(p.prepare_id), confirm: 'Y' }))).toMatchObject({ ok: true, kind: 'standing', mode: 'routing', service: 'mars', on: true });
  });

  it('a box with no station call refuses settings_list, as the real core does at first start', async () => {
    const r = rig();
    r.core.setupNeeded = true;
    expect(await r.api.settings_list()).toMatchObject({ ok: false });
  });

  it('no station-wide transmit service and no world: no tx-world or world row, none in the keying file; the services row in their place', async () => {
    const r = rig();
    const rows = (await r.api.settings_list({ all: true })).settings as Record<string, unknown>[];
    expect(rows.map((x) => x.key)).not.toContain('tx-world');
    expect(rows.map((x) => x.key)).not.toContain('world');
    expect(rows.find((x) => x.key === 'services')).toMatchObject({ group: 'Services', gate: 'none', applies: 'now', value: 'mars amateur', choices: ['mars', 'amateur'] });
    expect((await withYes(() => r.api.settings_set({ key: 'tx-world', value: 'mars', confirm: 'Y' }))).ok).toBe(false);
    expect((await withYes(() => r.api.settings_set({ key: 'world', value: 'amateur', confirm: 'Y' }))).ok).toBe(false);
    const keying = (await r.api.keying_settings()).keying as Record<string, unknown>;
    expect(Object.keys(keying).sort()).toEqual(['cat_ptt', 'engineering_readouts', 'ptt_line', 'screen_profile', 'station', 'updated_at', 'version']);
  });

  it('a service turned off: listed, worked false, every send of it refused before anything is written; on again, it goes', async () => {
    const r = rig();
    const off = await withYes(() => r.api.settings_set({ key: 'services', value: 'mars' }));
    expect(off).toMatchObject({ ok: true, key: 'services', services: ['mars'], turned_on: [], turned_off: ['amateur'], controller: 'told' });
    const list = await r.api.services_list();
    expect(list).toMatchObject({ ok: true, worked: ['mars'] });
    expect((list.services as Record<string, unknown>[]).find((x) => x.service === 'amateur')).toMatchObject({ worked: false, can_turn_on: true, keys: false });
    expect(await r.plain({ to_station: 'PRAC-HAM' })).toMatchObject({ ok: false, error: 'refused: the amateur service is off on this station' });
    // The scan drops its channels.
    expect((r.core.handle({ cmd: 'scanner_status' }).scanner as Record<string, unknown>).services).toEqual(['mars']);
    // A name with no table is refused, and nothing changes.
    expect(await withYes(() => r.api.settings_set({ key: 'services', value: 'mars moon' }))).toMatchObject({ ok: false });
    expect((await r.api.services_list()).worked).toEqual(['mars']);
    expect((await withYes(() => r.api.settings_set({ key: 'services', value: 'mars amateur' })))).toMatchObject({ ok: true, turned_on: ['amateur'] });
    expect((await r.plain({ to_station: 'PRAC-HAM' })).ok).toBe(true);
  });
});

// Core receipt fix 7a715fc, as the stub follows it: an in-box row says whether it takes a receipt,
// K sets receipt_id and the row takes none, a second K says why nothing is sent, and n gives it back.
describe('the K contract (7a715fc)', () => {
  const row = (core: StubCore, id: string) =>
    (core.handle({ cmd: 'list', dir: 'in', limit: 50 }) as unknown as { messages: Record<string, unknown>[] }).messages.find((m) => m.id === id)!;
  it('a K-able row: mine, received, takes_receipt, no receipt_id, the frame_ack fields', () => {
    const r = row(new StubCore(), 'AAM493-7');
    expect(r).toMatchObject({ mine: true, core_state: 'received', takes_receipt: true, receipt_id: '', frame_ack: '', frame_ack_reason: '' });
    const out = (new StubCore().handle({ cmd: 'list', dir: 'out', limit: 5 }) as unknown as { messages: Record<string, unknown>[] }).messages;
    for (const m of out) expect(m).not.toHaveProperty('takes_receipt');
  });
  it('K: receipt_id set, takes_receipt false, the answer carries frame_ack; a second K is refused with why', () => {
    const core = new StubCore();
    const k = core.handle({ cmd: 'qsl', id: 'AAM493-7', send: 'Y' }) as Record<string, unknown>;
    expect(k).toMatchObject({ ok: true, id: 'AAM493-7', sent: true, marked: true, frame_ack: '', frame_ack_reason: '' });
    expect(row(core, 'AAM493-7')).toMatchObject({ receipt_id: k.out_id, takes_receipt: false });
    const again = core.handle({ cmd: 'qsl', id: 'AAM493-7', send: 'Y' }) as Record<string, unknown>;
    expect(again).toMatchObject({ ok: true, sent: false, out_id: '', not_sent: `a receipt for it was already sent: ${String(k.out_id)} is queued` });
  });
  it('n: the receipt is cancelled and the row takes a receipt again', async () => {
    const core = new StubCore();
    core.writeTickMs = 0;
    const k = core.handle({ cmd: 'qsl', id: 'AAM493-7', send: 'Y' }) as Record<string, unknown>;
    await new Promise((r) => setTimeout(r, 10));
    const p = core.handle({ cmd: 'key_prepare', msg_id: String(k.out_id) }) as Record<string, unknown>;
    expect(p.ok).toBe(true);
    expect(core.handle({ cmd: 'key_cancel', prepare_id: String(p.prepare_id) }).ok).toBe(true);
    const out = (core.handle({ cmd: 'list', dir: 'out', limit: 1 }) as unknown as { messages: Record<string, unknown>[] }).messages[0];
    expect(out).toMatchObject({ id: k.out_id, core_state: 'cancelled' });
    expect(row(core, 'AAM493-7')).toMatchObject({ receipt_id: '', takes_receipt: true });
  });
});

// Core 1557139's reception block on get, and the planned receipt-back fields, as the stub follows them.
describe('reception and the receipt back', () => {
  const get = (core: StubCore, id: string) => core.handle({ cmd: 'get', id }) as unknown as {
    messages: Record<string, unknown>[]; props: Record<string, unknown>; reception: Record<string, unknown> | null };
  it('a received row: reception by the controller on get, a channel label, and props filled; list has none', () => {
    const core = new StubCore();
    const g = get(core, 'AAM493-7');
    expect(g.messages[0]).not.toHaveProperty('reception');
    expect(g.reception).toMatchObject({ report: 'controller', channel: 'PRAC-A', waveform: '110A', mode: '600S', rate_bps: 600, interleave: 'S', quality_db: null, quality_note: 'the modem does not report quality' });
    expect(g.props).toMatchObject({ data_rate: '600 bps', interleave: 'short' });
    const row = (core.handle({ cmd: 'list', dir: 'in', limit: 5 }) as unknown as { messages: Record<string, unknown>[] }).messages[0];
    expect(row).not.toHaveProperty('reception');
    core.practiceDecodes();
    expect(get(core, 'DEC-0a1b2c3d4e5f').reception).toBeNull();
  });
  it('a received row with no service: its reception service reads null, as the core writes it', () => {
    const r = { direction: 'in', unverified: false, created_at: 1, service: '' } as unknown as Parameters<typeof receptionOf>[0];
    expect(receptionOf(r)).toMatchObject({ report: 'controller', service: null });
  });
  it('an out row is not receipted until its receipt comes back; then the receipt row names it', async () => {
    const core = new StubCore();
    core.receiptBackMs = 0;
    core.practiceReceipts();
    const out = core.outbox[core.outbox.length - 1];
    expect(get(core, out.id).messages[0]).toMatchObject({ receipted: false, receipt: null });
    await new Promise((r) => setTimeout(r, 10));
    const g = get(core, out.id).messages[0] as { receipted: boolean; receipt: { by: string; receipt_id: string } };
    expect(g).toMatchObject({ receipted: true, receipt: { by: 'AAM492' } });
    // The final contract: at is Unix seconds, a number; a plain receipt's own row is CHAT- and 8 hex.
    expect(typeof (g.receipt as unknown as { at: unknown }).at).toBe('number');
    expect(g.receipt.receipt_id).toMatch(/^CHAT-[0-9A-F]{8}$/);
    expect(core.handle({ cmd: 'status' })).toMatchObject({ receipted: 1, unacked_not_receipted: 0 });
    const back = get(core, g.receipt.receipt_id);
    expect(back.messages[0]).toMatchObject({ receipt_for: out.id });
    expect(back.reception).toMatchObject({ report: 'controller' });
    const listed = (core.handle({ cmd: 'list', dir: 'out', limit: 50 }) as unknown as { messages: Record<string, unknown>[] }).messages.find((m) => m.id === out.id);
    expect(listed).toMatchObject({ receipted: true, receipt: { by: 'AAM492', receipt_id: g.receipt.receipt_id } });
  });
});

// ?refuse=SERVICE: gale-key refuses a key in that service at once, as on Gangleri 2026-11-30 08:49:26Z.
describe('a refused key (?refuse=SERVICE)', () => {
  const keyed = async (refuse: string) => {
    const core = new StubCore();
    core.writeTickMs = 0;
    core.refuseService = refuse;
    const k = core.handle({ cmd: 'qsl', id: 'AAM493-7', send: 'Y' }) as Record<string, unknown>;
    await new Promise((r) => setTimeout(r, 10));
    const p = core.handle({ cmd: 'key_prepare', msg_id: String(k.out_id) }) as Record<string, unknown>;
    await new Promise((r) => setTimeout(r, 600));   // gale-key's 0.5 s floor after the prompt
    expect(core.handle({ cmd: 'key_confirm', prepare_id: String(p.prepare_id), confirm: 'Y' }).ok).toBe(true);
    return core.handle({ cmd: 'get', id: String(k.out_id) }) as unknown as { messages: { state: string }[]; events: { text: string }[] };
  };
  it('the message fails at once, and its last event says why', async () => {
    const g = await keyed('mars');
    expect(g.messages[0].state).toBe('failed');
    expect(g.events.at(-1)!.text).toBe('not keyed: gale-key: no table for mars');
  });
  it('another service is keyed as before', async () => {
    expect((await keyed('amateur')).messages[0].state).toBe('written');
  });
});

describe("the stub's nets, in the shapes the pinned core answers (net.jsonl)", () => {
  it('open, check in, call up the missing, check out, close; net is a one-element list; a closed net takes no check-in', () => {
    const core = new StubCore();
    const ask = (req: Record<string, unknown>) => core.handle(req as never) as Record<string, unknown>;
    expect(ask({ cmd: 'net_list' }).nets).toEqual([]);
    const o = ask({ cmd: 'net_open', name: 'practice net', channel: 'PRAC-A', roster: 'STA-B,STA-C,STA-D' });
    expect(o).toMatchObject({ ok: true, id: 'NET-1' });
    expect((o.net as unknown[]).length).toBe(1);
    expect(core.net).toBe('NET-1');
    expect(ask({ cmd: 'net_open', name: 'TWO' }).error).toBe('a net is already open: close it first');
    expect(ask({ cmd: 'net_checkin', net: 'NET-1', station: 'STA-C', traffic: 1, remark: 'READY' }).ok).toBe(true);
    const st = ask({ cmd: 'net_status', net: 'NET-1' }).net as Record<string, unknown>[];
    expect(st[0]).toMatchObject({ name: 'PRACTICE NET', open: true, checked_in: 1, missing: ['STA-B', 'STA-D'] });
    const c = ask({ cmd: 'net_callup', net: 'NET-1', who: 'missing', channel: 'ABC' });
    expect(c).toMatchObject({ ok: true, to_station: 'ALL', called: ['STA-B', 'STA-D'] });
    expect(String(c.message)).toMatch(/^VZCZCABC001\r\r\nSTA-B STA-D DE /);
    expect(ask({ cmd: 'net_callup', net: 'NET-1', channel: 'CH01' }).error).toBe('format line 1: channel must be 3 letters');
    expect(ask({ cmd: 'net_checkout', net: 'NET-1', station: 'STA-C' }).ok).toBe(true);
    const closed = (ask({ cmd: 'net_close', net: 'NET-1' }).net as Record<string, unknown>[])[0];
    expect(closed).toMatchObject({ open: false, checked_in: 1 });
    expect(core.net).toBe('');
    expect(ask({ cmd: 'net_checkin', net: 'NET-1', station: 'STA-D' }).error).toBe('that net is closed');
    expect(ask({ cmd: 'net_status', net: 'NET-999' }).error).toBe('no such net');
  });
});
