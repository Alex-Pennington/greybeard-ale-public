// The W1 traffic gates, on a real Confirmer and the stub core: every act that queues traffic
// (qsl with send, retransmit, release, requeue) is offered only on the pinned gale-tx WAV route
// or loopback, never in training, and is refused after the y when the route changed. The acts
// that queue nothing open on any route. Each act's call reaches the core only after the yes.
import { withYes } from '../../core/yes';
import { describe, expect, it } from 'vitest';
import { makeApi, type Api } from '../../core/api';
import { STUB_ROUTE, StubCore, StubTransport } from '../../core/stub';
import { Confirmer, type ConfirmSpec } from '../../confirm/controller';
import { t } from '../../sheet';
import { loopbackPractice, trainingRefused, wavQueued } from '../../confirm/gate';
import { askCancel, askMarkAll, askQslReceipt, askRelease, askRequeue, askRetransmit, type Ask } from './acts';
import { doQsl } from './direct';
import { t as sheetT } from '../../sheet';

function rig() {
  const core = new StubCore();
  const t = new StubTransport(core, 0);
  const api = makeApi(t);
  const notes: string[] = [];
  let last: Promise<void> = Promise.resolve();
  const c = new Confirmer({ api, link: () => 'up', show: () => undefined, say: (x) => notes.push(x), where: () => 'here' });
  const ask: Ask = (s: ConfirmSpec) => {
    last = c.ask(s);
  };
  const asked = () => last;
  const calls = (cmd: string) => core.calls.filter((x) => x.cmd === cmd);
  return { core, api, c, ask, asked, notes, calls };
}

/** An out-box row: composed and queued on the stub. */
async function queued(api: Api): Promise<string> {
  const r = await withYes(() => api.compose_send({ template: 'GENADMIN_SIMPLE', service: 'mars', routing: 'AAM492', to: 'AAM492', subj: 'S', remarks: 'T' }));
  return String(r.id);
}

const IN = { id: 'AAM493-7', from: 'AAM493', to: 'AAM491', service: 'mars' };
const noop = () => undefined;

interface TrafficCase {
  name: string;
  call: string;
  run: (ask: Ask, api: Api, id: string) => void;
  prep: (r: ReturnType<typeof rig>) => Promise<string>;
}

const TRAFFIC_CASES: TrafficCase[] = [
  { name: 'K: QSL and send the receipt', call: 'qsl', prep: async () => IN.id, run: (ask, api, id) => askQslReceipt(ask, api, { ...IN, id }, noop) },
  {
    name: 'T: send it again (retransmit)', call: 'retransmit', prep: async () => IN.id,
    run: (ask, api, id) => askRetransmit(ask, api, { ...IN, id }, { to: 'AAM492', de: '', ale: '', key: '', compress: false, lines: '' }, noop),
  },
  {
    name: 'l: release a held message', call: 'release',
    prep: async (r) => {
      const id = await queued(r.api);
      r.core.outbox.find((m) => m.id === id)!.core_state = 'held';
      return id;
    },
    run: (ask, api, id) => askRelease(ask, api, { id, to: 'AAM492', service: 'mars' }, noop),
  },
  {
    name: 'R: requeue a cancelled message', call: 'requeue',
    prep: async (r) => {
      const id = await queued(r.api);
      r.core.outbox.find((m) => m.id === id)!.core_state = 'cancelled';
      return id;
    },
    run: (ask, api, id) => askRequeue(ask, api, { id, to: 'AAM492', service: 'mars' }, noop),
  },
];

describe.each(TRAFFIC_CASES)('traffic gate: $name', ({ call, run, prep }) => {
  it('is refused before the question on a route that is not the pinned gale-tx WAV route', async () => {
    const r = rig();
    const id = await prep(r);
    r.core.modem = 'STANAG 5066 node';
    run(r.ask, r.api, id);
    await r.asked();
    expect(r.c.open).toBeNull();
    expect(r.notes.at(-1)).toContain(t('gate.route-not-wav', { route: 'STANAG 5066 node' }));
    expect(r.calls(call)).toHaveLength(0);
  });

  it('is refused in training', async () => {
    const r = rig();
    const id = await prep(r);
    r.core.training = true;
    run(r.ask, r.api, id);
    await r.asked();
    expect(r.c.open).toBeNull();
    expect(r.notes.at(-1)).toContain(trainingRefused());
    expect(r.calls(call)).toHaveLength(0);
  });

  // gale-key (Alex's ruling, 2026-11-26): the request writes before the question and keys nothing;
  // only key_confirm, which keys, goes after the keyboard y.
  it('on the gale-tx route says audio is queued and the radio is not keyed; it writes first, and keys only after the yes', async () => {
    const r = rig();
    const id = await prep(r);
    run(r.ask, r.api, id);
    await r.asked();
    const q = r.c.open!;
    expect(q.spec.gate).toBe('traffic');
    expect(q.modem).toBe(STUB_ROUTE);
    expect(q.lines[0]).toBe(wavQueued());
    expect(q.lines.join(' ')).not.toMatch(/will key the radio/);
    expect(r.calls(call)).toHaveLength(1);
    expect(r.calls('key_confirm')).toHaveLength(0);
    await r.c.yes(q);
    expect(r.calls('key_confirm')).toHaveLength(1);
  });

  it('is refused after the y when the route changed since the question: nothing keyed, the prepare dropped', async () => {
    const r = rig();
    const id = await prep(r);
    run(r.ask, r.api, id);
    await r.asked();
    r.core.modem = 'loopback';
    await r.c.yes(r.c.open!);
    expect(r.notes.at(-1)).toMatch(/route changed since the question/);
    expect(r.calls('key_confirm')).toHaveLength(0);
    await new Promise((res) => setTimeout(res, 0));
    expect(r.calls('key_cancel').filter((x) => x.prepare_id !== 'gale-web-probe')).toHaveLength(1);
  });

  it('is refused after the y when training came on since the question', async () => {
    const r = rig();
    const id = await prep(r);
    run(r.ask, r.api, id);
    await r.asked();
    r.core.training = true;
    await r.c.yes(r.c.open!);
    expect(r.notes.at(-1)).toContain(sheetT('confirm.training-flipped-on', { refused: '', store: sheetT('store.own') }).slice(2)); // B1: the store check after the y refuses first
    expect(r.calls('key_confirm')).toHaveLength(0);
  });

  it('on loopback says it is practice', async () => {
    const r = rig();
    const id = await prep(r);
    r.core.modem = 'loopback';
    run(r.ask, r.api, id);
    await r.asked();
    expect(r.c.open!.lines[0]).toBe(loopbackPractice());
  });
});

describe('what the traffic acts send, after the yes', () => {
  it('K sends qsl with send Y; k sends qsl with no send at all', async () => {
    const r = rig();
    askQslReceipt(r.ask, r.api, IN, noop);
    await r.asked();
    expect(r.c.open!.written).toEqual(['AAM491-17']);
    await r.c.yes(r.c.open!);
    expect(r.notes.at(-1)).toContain(`${t('ask-qsl.queued', { id: 'AAM493-7', out: 'AAM491-17' })}. ${t('confirm.asked-of-gale-key', { what: 'AAM491-17', note: '\u0000' }).split('\u0000')[0]}`);
    await doQsl(r.api, { training: r.core.training }, IN, (x) => r.notes.push(x), noop);
    expect(r.calls('qsl').map((x) => x.send)).toEqual(['Y', undefined]);
    expect(r.notes.at(-1)).toBe(t('do-qsl.done', { id: 'AAM493-7' }));
  });

  it('T sends retransmit with confirm Y and the values typed, never a route', async () => {
    const r = rig();
    askRetransmit(r.ask, r.api, IN, { to: 'aam492', de: 'AAM491', ale: '', key: 'PRACTICE-NET', compress: true, lines: '3-5' }, noop);
    await r.asked();
    expect(r.c.open!.lines.join('\n')).toMatch(/To: AAM492/);
    await r.c.yes(r.c.open!);
    const [req] = r.calls('retransmit');
    expect(req).toMatchObject({ id: IN.id, to: 'AAM492', de: 'AAM491', key: 'PRACTICE-NET', compress: 'Y', lines: '3-5', confirm: 'Y' });
    expect(req).not.toHaveProperty('route');
    expect(req).not.toHaveProperty('ale');
  });

  it('T with no recipient asks nothing', async () => {
    const r = rig();
    askRetransmit(r.ask, r.api, IN, { to: ' ', de: '', ale: '', key: '', compress: false, lines: '' }, noop);
    await r.asked();
    expect(r.c.open).toBeNull();
    expect(r.notes.at(-1)).toBe(sheetT('ask-retransmit.no-recipient'));
  });

  it('a lost reply on a traffic write says unknown, check the outbox, and asks nothing', async () => {
    const r = rig();
    const id = await queued(r.api);
    r.core.outbox.find((m) => m.id === id)!.core_state = 'held';
    const t = new StubTransport(r.core, 0);
    const api = makeApi(t);
    const c = new Confirmer({ api, link: () => 'up', show: () => undefined, say: (x) => r.notes.push(x), where: () => 'here' });
    t.muteReplies = true;
    t.muteMs = 5;
    t.muteCmds = ['release'];
    let p: Promise<void> = Promise.resolve();
    askRelease((s) => { p = c.ask(s); }, api, { id, to: 'AAM492', service: 'mars' }, noop);
    await p;
    expect(c.open).toBeNull();
    expect(r.notes.at(-1)).toContain(sheetT('confirm.unknown-send'));
  });
});

describe('the changes still asked that queue nothing open on any route, and ask first', () => {
  const cases: [string, string, (ask: Ask, api: Api, id: string) => void][] = [
    ['x cancel (drops traffic)', 'cancel', (ask, api, id) => askCancel(ask, api, { id, to: 'AAM492', service: 'mars' }, noop)],
  ];
  it.each(cases)('%s', async (_n, call, run) => {
    const r = rig();
    const id = await queued(r.api);
    r.core.modem = 'STANAG 5066 node';
    run(r.ask, r.api, id);
    await r.asked();
    expect(r.c.open, 'asks first').not.toBeNull();
    expect(r.c.open!.spec.gate).toBeUndefined();
    expect(r.calls(call)).toHaveLength(0);
    await r.c.yes(r.c.open!);
    expect(r.calls(call)).toHaveLength(1);
  });
});

describe('B1: mark all and discard all act on exactly the ids the question named', () => {
  const arrive = (core: StubCore, id: string) => {
    const r = { ...core.inbox[0], id, from: 'AAM492', record: 9, state: 'NEW', read: false, processed: false, discarded: false, qsl: [], events: [] };
    core.inbox.unshift(r);
  };
  it('a message that arrives between the question and the y is not marked', async () => {
    const r = rig();
    askMarkAll(r.ask, r.api, 'pending', noop);
    await r.asked();
    const q = r.c.open!;
    expect(q.lines[0]).toBe(t('ask-mark-all.lines', { n: 3, list: t('ask-mark-all.list-pending'), state: t('ask-mark-all.state-processed') }));
    expect(q.lines[1]).toBe(t('ask-mark-all.ids', { ids: 'AAM493-7, AAM494-2, AAM495-11' }));
    arrive(r.core, 'AAM492-8');
    await r.c.yes(q);
    expect(r.calls('mark_all')).toHaveLength(0);
    expect(r.calls('mark').map((c) => c.id)).toEqual(['AAM493-7', 'AAM494-2', 'AAM495-11']);
    expect(r.core.inbox.find((m) => m.id === 'AAM492-8')!.processed).toBe(false);
    expect(r.notes.at(-1)).toBe(t('ask-mark-all.done', { done: 3, state: t('ask-mark-all.state-processed') }));
  });
  it('discard all: the format errors shown, each by id', async () => {
    const r = rig();
    askMarkAll(r.ask, r.api, 'errors', noop);
    await r.asked();
    r.core.errorRows.push({ record: 5, id: 'AAM496-4', dtg: '3290413', from: 'AAM496', raw: 'GARBLE', errors: ['no BT line'] });
    await r.c.yes(r.c.open!);
    expect(r.calls('mark')).toEqual([{ cmd: 'mark', id: 'AAM496-3', state: 'discarded' }]);
    expect(r.core.errorRows.find((e) => e.id === 'AAM496-4')!.discarded).toBeFalsy();
  });
  it('nothing to mark asks nothing; more than one read holds is refused', async () => {
    const r = rig();
    for (const m of r.core.inbox) m.processed = true;
    askMarkAll(r.ask, r.api, 'pending', noop);
    await r.asked();
    expect(r.c.open).toBeNull();
    expect(r.notes.at(-1)).toBe(sheetT('ask-mark-all.none-pending'));
    const r2 = rig();
    const handle = r2.core.handle.bind(r2.core);
    r2.core.handle = (req) => {
      const x = handle(req);
      if (req.cmd === 'pending') x.pending_count = 5000;
      return x;
    };
    askMarkAll(r2.ask, r2.api, 'pending', noop);
    await r2.asked();
    expect(r2.c.open).toBeNull();
    expect(r2.notes.at(-1)).toMatch(/5000 are waiting, more than one question marks/);
  });
});
