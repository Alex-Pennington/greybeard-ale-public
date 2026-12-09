// The RESENDS gates (W2), on a real Confirmer and the stub's pooled resend queue: s and A are
// traffic (the pinned gale-tx WAV route or loopback, never in training, the route asked again
// after the y), refused NOW under EMCON, and reach the core only after the yes. A names exactly
// the rows it sends and this hour's room, and sends each of them by its request id. d asks and
// is not traffic.
import { t as expectedSheetText } from '../../sheet';
import { withYes } from '../../core/yes';
import { describe, expect, it } from 'vitest';
import { makeApi } from '../../core/api';
import { STUB_ROUTE, StubCore, StubTransport } from '../../core/stub';
import { Confirmer, type ConfirmSpec } from '../../confirm/controller';
import { t } from '../../sheet';
import { trainingRefused, wavQueued } from '../../confirm/gate';
import { askDrop, askResend as askResendOf, askResendAll as askResendAllOf, emconNow, resetsText, sendsFor, type Ask, type ResendRow, type ServiceOf, type When } from './acts';
import { t as sheetT } from '../../sheet';

function rig() {
  const core = new StubCore();
  core.practiceResends();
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
  const queue = async () => api.parts_queue(1000);
  const row = async (request: string) => ((await queue()).rows as ResendRow[]).find((x) => x.request === request)!;
  return { core, t, api, c, ask, asked, notes, calls, queue, row };
}

/** Every station's service as RESENDS would settle it here: MARS, from the address book. */
const MARS: ServiceOf = () => ({ service: 'mars', text: 'MARS (from the address book)' });
const askResend = (ask: Ask, api: ReturnType<typeof makeApi>, row: ResendRow, w: When, after: () => void, of: ServiceOf = MARS) => askResendOf(ask, api, row, w, after, of);
const askResendAll = (ask: Ask, api: ReturnType<typeof makeApi>, w: When, after: () => void, of: ServiceOf = MARS) => askResendAllOf(ask, api, w, after, of);

const NOW: When = { when: 'NOW', net: '' };
const NET: When = { when: 'NET', net: '' };
const noop = () => undefined;

const SENDS: [string, (r: ReturnType<typeof rig>, w: When) => Promise<void>][] = [
  ['s: one row', async (r, w) => askResend(r.ask, r.api, await r.row('AAM492-41'), w, noop)],
  ['A: every eligible row', async (r, w) => askResendAll(r.ask, r.api, w, noop)],
];

describe.each(SENDS)('RESENDS traffic gate: %s', (_name, run) => {
  it('is refused before the question off the pinned gale-tx WAV route', async () => {
    const r = rig();
    r.core.modem = 'STANAG 5066 node';
    await run(r, NOW);
    await r.asked();
    expect(r.c.open).toBeNull();
    expect(r.notes.at(-1)).toBe(t('resends-acts.send-refused') + ': ' + t('gate.route-not-wav', { route: 'STANAG 5066 node' }));
    expect(r.calls('parts_queue_send')).toHaveLength(0);
  });

  it('is refused in training', async () => {
    const r = rig();
    r.core.training = true;
    await run(r, NOW);
    await r.asked();
    expect(r.c.open).toBeNull();
    expect(r.notes.at(-1)).toContain(trainingRefused());
    expect(r.calls('parts_queue_send')).toHaveLength(0);
  });

  it('is refused NOW under EMCON, before the question; at the net slot it asks', async () => {
    const r = rig();
    r.core.emcon = true;
    await run(r, NOW);
    await r.asked();
    expect(r.c.open).toBeNull();
    expect(r.notes.at(-1)).toBe(t('resends-acts.not-sent', { why: emconNow() }));
    await run(r, NET);
    await r.asked();
    expect(r.c.open).not.toBeNull();
    expect(r.c.open!.lines.join('\n')).toContain(t('resends-acts.when-net', { net: t('resends.next-to-sit') }));
    await r.c.yes(r.c.open!);
    expect(r.calls('parts_queue_send').every((x) => x.when === 'NET')).toBe(true);
    expect(r.core.partAsks.filter((a) => a.state === 'held').length).toBeGreaterThan(0);
    expect(r.core.partAsks.filter((a) => a.state === 'sent' && a.request !== 'AAM495-30')).toHaveLength(0);
  });

  // gale-key (Alex's ruling, 2026-11-26): a NOW resend writes before the question and keys nothing;
  // only key_confirm, which keys, goes after the keyboard y.
  it('says audio is queued and the radio is not keyed, names the room; it writes first, and keys only after the yes', async () => {
    const r = rig();
    await run(r, NOW);
    await r.asked();
    const q = r.c.open!;
    expect(q.spec.gate).toBe('traffic');
    expect(q.modem).toBe(STUB_ROUTE);
    expect(q.lines[0]).toBe(wavQueued());
    expect(q.lines.join('\n')).toMatch(/Room this hour: 12 of 12/);
    expect(r.calls('parts_queue_send').length).toBeGreaterThan(0);
    expect(r.calls('key_confirm')).toHaveLength(0);
    await r.c.yes(q);
    expect(r.calls('key_confirm').length).toBeGreaterThan(0);
  });

  it('is refused after the y when the route changed, or training came on', async () => {
    for (const change of [(c: StubCore) => { c.modem = 'loopback'; }, (c: StubCore) => { c.training = true; }]) {
      const r = rig();
      await run(r, NOW);
      await r.asked();
      change(r.core);
      await r.c.yes(r.c.open!);
      expect(['route changed since the question', sheetT('confirm.training-flipped-on', { refused: '', store: '' }).slice(2).split(', which')[0]].some((w) => r.notes.at(-1)!.includes(w))).toBe(true);
      expect(r.calls('key_confirm')).toHaveLength(0);
    }
  });
});

const partState = (part: number, state: string) =>
  t('resends-acts.part-state', { part, state: t(`resends-acts.state.${state}`) });

function dropLine(station: string, request: string, parts: number[], words: string) {
  return t('resends-acts.drop-line', {
    station, request, what: 'tape PRAC1', words,
    parts: t('resends-acts.part-word', {
      word: t(parts.length === 1 ? 'resends-acts.part' : 'resends-acts.parts'), list: parts.join(' '),
    }),
    verb: t(parts.length === 1 ? 'resends-acts.it-is' : 'resends-acts.they-are'),
  });
}

const namedRequests = (...requests: [string, string, string][]) => t('resends-acts.all-named', {
  n: requests.length, more: '',
  list: requests.map(([request, station, parts]) => t('resends-acts.all-row', {
    request, row: t('resends-acts.row', {
      what: 'tape PRAC1', word: t(parts.includes(' ') ? 'resends-acts.parts' : 'resends-acts.part'), parts, station,
    }),
  })).join(', '),
});
const bothRequests = () => namedRequests(['AAM492-41', 'AAM492', '2 3'], ['AAM493-12', 'AAM493', '2']);
const partVerb = (part: number, verb: string) => t('resends-acts.verb', {
  parts: t('resends-acts.part-word', { word: t('resends-acts.part'), list: part }),
  verb: t(`resends-acts.${verb}`),
});
const flaggedRequest = (request: string) => t('resends-acts.left-head', { request, what: partVerb(4, 'waits-for-you') });

describe('RESENDS s', () => {
  it('sends the one request by id, NOW, and says what went', async () => {
    const r = rig();
    askResend(r.ask, r.api, await r.row('AAM492-41'), NOW, noop);
    await r.asked();
    expect(r.c.open!.lines).toContain(t('resends-acts.send-resend', {
      row: t('resends-acts.row', { what: 'tape PRAC1', word: t('resends-acts.parts'), parts: '2 3', station: 'AAM492' }),
      request: 'AAM492-41',
    }));
    // Written before the question: what went is in the question; the y keys it.
    expect(r.calls('parts_queue_send')).toEqual([{ cmd: 'parts_queue_send', request: 'AAM492-41', when: 'NOW', service: 'mars' }]);
    expect(r.c.open!.lines).toContain(t('resends-acts.result', { what: t('resends-acts.what-request', { request: 'AAM492-41' }), sends: 2, stations: 2 }));
    await r.c.yes(r.c.open!);
    // The send result's own words, between its {what} and {note} where the profile draws them.
    expect(r.notes.at(-1)).toContain(t('confirm.asked-of-gale-key', { what: '\u0000', note: '\u0000' }).split('\u0000').find((x) => x.length > 2) ?? '');
    // Pooled: part 2 answered AAM493 too.
    expect((await r.row('AAM493-12')).state).toBe('SENT');
  });

  it('a FLAGGED row says it goes once more; NET names the net', async () => {
    const r = rig();
    askResend(r.ask, r.api, await r.row('AAM494-8'), { when: 'NET', net: 'PRACTICE NET' }, noop);
    await r.asked();
    expect(r.c.open!.lines.join('\n')).toContain(expectedSheetText('resends-acts.send-flagged'));
    await r.c.yes(r.c.open!);
    expect(r.calls('parts_queue_send')).toEqual([{ cmd: 'parts_queue_send', request: 'AAM494-8', when: 'NET', net: 'PRACTICE NET', service: 'mars' }]);
    expect(r.notes.at(-1)).toContain(sheetT('resends-acts.result-held', { net: ' (PRACTICE NET)' }));
  });

  it('a lost reply says unknown, check the outbox', async () => {
    const r = rig();
    const row = await r.row('AAM492-41');
    r.t.muteReplies = true;
    r.t.muteMs = 5;
    r.t.muteCmds = ['parts_queue_send'];
    askResend(r.ask, r.api, row, NOW, noop);
    await r.asked();
    expect(r.c.open).toBeNull();
    expect(r.notes.at(-1)).toContain(t('confirm.unknown-send'));
  });
});

describe('RESENDS: a resend carries its service (the core\'s docs/api.md, "Services": the parts calls take `service`)', () => {
  const BY_STATION: ServiceOf = (st) => (st === 'AAM493' ? { why: 'AAM493 is not in the address book: pick the service for it first' } : { service: 'mars', text: 'MARS (from the address book)' });
  it('s: the service of the station that asked is in the question and in the request, and the message is of it', async () => {
    const r = rig();
    askResend(r.ask, r.api, await r.row('AAM492-41'), NOW, noop);
    await r.asked();
    expect(r.c.open!.lines).toContain('Service: MARS (from the address book).');
    expect(r.calls('parts_queue_send').map((x) => x.service)).toEqual(['mars']);
    expect(r.core.outbox.slice(0, 2).map((x) => x.service)).toEqual(['mars', 'mars']);
  });
  it('s: a station with no service known is refused before any question, and nothing is sent', async () => {
    const r = rig();
    askResend(r.ask, r.api, await r.row('AAM493-12'), NOW, noop, BY_STATION);
    await r.asked();
    expect(r.c.open).toBeNull();
    expect(r.notes.at(-1)).toBe(t('resends-acts.not-sent', { why: 'AAM493 is not in the address book: pick the service for it first' }));
    expect(r.calls('parts_queue_send')).toHaveLength(0);
  });
  it('A: every request goes with its station\'s service; one with none known refuses them all', async () => {
    const r = rig();
    askResendAll(r.ask, r.api, NOW, noop);
    await r.asked();
    expect(r.c.open!.lines).toContain('Service: MARS (from the address book).');
    expect(r.calls('parts_queue_send').map((x) => [x.request, x.service])).toEqual([['AAM492-41', 'mars']]);
    r.c.no();
    const r2 = rig();
    askResendAll(r2.ask, r2.api, NOW, noop, BY_STATION);
    await r2.asked();
    expect(r2.c.open).toBeNull();
    expect(r2.notes.at(-1)).toBe(t('resends-acts.all-no-service', { request: 'AAM493-12', why: 'AAM493 is not in the address book: pick the service for it first' }));
    expect(r2.calls('parts_queue_send')).toHaveLength(0);
  });
  it('A: requests of two services are refused as one send (one send is one service)', async () => {
    const r = rig();
    r.core.radio.worked = new Set(['mars', 'amateur']);
    askResendAll(r.ask, r.api, NOW, noop, (st) => (st === 'AAM493' ? { service: 'amateur', text: 'Amateur (from the address book)' } : { service: 'mars', text: 'MARS (from the address book)' }));
    await r.asked();
    expect(r.c.open).toBeNull();
    expect(r.notes.at(-1)).toBe(t('resends-acts.send-refused') + ': ' + t('services.refuse-crossing', {
      what: t('resends-acts.all-what'), a: 'Amateur', b: 'MARS', note: t('services.no-crossing'),
    }));
    expect(r.calls('parts_queue_send')).toHaveLength(0);
  });
});

describe('RESENDS A: exactly the rows it names, and the cap room', () => {
  it('names the waiting requests, not the flagged one, the pooled send count and the room', async () => {
    const r = rig();
    askResendAll(r.ask, r.api, NOW, noop);
    await r.asked();
    expect(r.c.open!.lines).toContain(t('resends-acts.all-head-all', { sends: 2, named: bothRequests() }));
    expect(r.c.open!.lines).toContain(t('resends-acts.all-room', { room: t('resends-acts.room', { room: 12, per: 12 }) }));
    expect(r.c.open!.lines).toContain(t('resends-acts.all-left', { list: flaggedRequest('AAM494-8') }));
    expect(r.c.open!.spec.question).toBe(sheetT('resends-acts.all-question'));
  });

  it('sends each named request by id, skipping one a pooled send already answered; never the flagged one', async () => {
    const r = rig();
    askResendAll(r.ask, r.api, NOW, noop);
    await r.asked();
    expect(r.calls('parts_queue_send')).toEqual([{ cmd: 'parts_queue_send', request: 'AAM492-41', when: 'NOW', service: 'mars' }]);
    expect(r.c.open!.lines).toContain([t('resends-acts.all-done', { sent: 2, held: '' }), t('resends-acts.all-answered', { n: 1 })].join('; '));
    await r.c.yes(r.c.open!);
    expect(r.core.partAsks.find((a) => a.request === 'AAM494-8')!.state).toBe('flagged');
  });

  it('a waiting request that also has a flagged part is left out and named: sending it by id would send that part too', async () => {
    const r = rig();
    r.core.partAsks.push({ request: 'AAM492-41', station: 'AAM492', kind: 'TAPE', tag: 'PRAC1', part: 4, asked: 1, state: 'flagged', sentId: '', at: 0 });
    expect((await r.row('AAM492-41')).state).toBe('WAIT');
    askResendAll(r.ask, r.api, NOW, noop);
    await r.asked();
    expect(r.c.open!.lines).toContain(t('resends-acts.all-head-all', { sends: 1, named: namedRequests(['AAM493-12', 'AAM493', '2']) }));
    // W2 review N6: AAM492-41 is left, but AAM493-12's pooled send for part 2 answers its part 2 too.
    const left = [
      flaggedRequest('AAM492-41'),
      t('resends-acts.left-goes', { what: partVerb(2, 'goes'), requests: 'AAM493-12' }),
      t('resends-acts.left-stays', { what: partVerb(3, 'stays') }),
    ].join(', ');
    expect(r.c.open!.lines).toContain(t('resends-acts.all-left', { list: [left, flaggedRequest('AAM494-8')].join('; ') }));
    expect(r.calls('parts_queue_send').map((x) => x.request)).toEqual(['AAM493-12']);
    expect(r.core.partAsks.filter((a) => a.state === 'flagged')).toHaveLength(2);
    // What the question said is what the core did.
    const mine = (n: number) => r.core.partAsks.find((a) => a.request === 'AAM492-41' && a.part === n)!.state;
    expect([mine(2), mine(3), mine(4)]).toEqual(['sent', 'waiting', 'flagged']);
  });

  it('a named request that gains a flagged part during the write is left for the operator, not sent', async () => {
    const r = rig();
    r.core.partAsks.push({ request: 'AAM495-31', station: 'AAM495', kind: 'BUNDLE', tag: 'PRAC2', part: 3, asked: 1, state: 'waiting', sentId: '', at: 0 });
    // The write reads the queue again before each request: a part flagged after the first send
    // keeps the second from going.
    const handle = r.core.handle.bind(r.core);
    r.core.handle = (req) => {
      const out = handle(req);
      if (req.cmd === 'parts_queue_send' && req.request === 'AAM492-41') {
        r.core.partAsks.push({ request: 'AAM495-31', station: 'AAM495', kind: 'BUNDLE', tag: 'PRAC2', part: 2, asked: 1, state: 'flagged', sentId: '', at: 0 });
      }
      return out;
    };
    askResendAll(r.ask, r.api, NOW, noop);
    await r.asked();
    expect(r.calls('parts_queue_send').map((x) => x.request)).toEqual(['AAM492-41']);
    expect(r.core.partAsks.filter((a) => a.request === 'AAM495-31').map((a) => a.state)).toEqual(['waiting', 'flagged']);
  });

  it('a lost reply part way stops A: unknown, check the outbox and RESENDS; nothing more is sent blind', async () => {
    const r = rig();
    r.core.partAsks.push({ request: 'AAM495-31', station: 'AAM495', kind: 'BUNDLE', tag: 'PRAC2', part: 3, asked: 1, state: 'waiting', sentId: '', at: 0 });
    r.t.muteReplies = true;
    r.t.muteMs = 5;
    r.t.muteCmds = ['parts_queue_send'];
    askResendAll(r.ask, r.api, NOW, noop);
    await r.asked();
    expect(r.c.open).toBeNull();
    expect(r.calls('parts_queue_send')).toHaveLength(1);
    expect(r.notes.at(-1)).toBe(t('resends-acts.all-lost', { unknown: t('confirm.unknown-send'), request: 'AAM492-41', sent: 0 }));
  });

  it('a FLAGGED row is never sent by A, even from a core that gives no flagged list', async () => {
    const r = rig();
    const handle = r.core.handle.bind(r.core);
    r.core.handle = (req) => {
      const out = handle(req);
      if (req.cmd === 'parts_queue') delete out.flagged;
      return out;
    };
    askResendAll(r.ask, r.api, NOW, noop);
    await r.asked();
    expect(r.c.open!.lines.join('\n')).not.toMatch(/AAM494-8/);
    await r.c.yes(r.c.open!);
    expect(r.calls('parts_queue_send').map((x) => x.request)).not.toContain('AAM494-8');
    expect(r.core.partAsks.find((a) => a.request === 'AAM494-8')!.state).toBe('flagged');
  });

  it('W3 minor: with no flagged list, s counts only the parts still to go: a part already sent or held is not counted', async () => {
    for (const done of ['sent', 'held'] as const) {
      const r = rig();
      const handle = r.core.handle.bind(r.core);
      r.core.handle = (req) => {
        const out = handle(req);
        if (req.cmd === 'parts_queue') delete out.flagged;
        return out;
      };
      // Part 3 of AAM492-41 went already (outside this hour); part 2 waits. Room for 1 this hour.
      const p3 = r.core.partAsks.find((a) => a.request === 'AAM492-41' && a.part === 3)!;
      Object.assign(p3, { state: done, sentId: 'AAM491-77', at: p3.asked - 7200 });
      r.core.partsPerHour = 2;
      r.core.partAsks.find((a) => a.request === 'AAM495-30')!.at = r.core.partAsks[0].asked + 2000;
      askResend(r.ask, r.api, await r.row('AAM492-41'), NOW, noop);
      await r.asked();
      const text = r.c.open!.lines.join('\n');
      expect(r.c.open!.lines, done).toContain(t('resends-acts.send-cap', { cap: t('resends-acts.room', { room: 1, per: 2 }), when: t('resends-acts.when-now') }));
      expect(text, done).not.toMatch(/waits?:/);
      expect(r.calls('parts_list'), done).toHaveLength(1);
    }
  });
  it('W3 N5: s takes the reset time from the core\'s status cap (parts_resend), and says nothing goes by itself', async () => {
    const r = rig();
    r.core.partsPerHour = 1;
    const at = r.core.partAsks.find((a) => a.request === 'AAM495-30')!;
    at.at = r.core.partAsks[0].asked + 2000;
    const st = await r.api.status();
    expect(resetsText((st.cap as { resets_at: number }).resets_at)).toBe(resetsText(at.at + 3600));
    askResend(r.ask, r.api, await r.row('AAM492-41'), NOW, noop);
    await r.asked();
    // No room: nothing is written to key, so nothing is asked; the line says what waits.
    expect(r.c.open).toBeNull();
    // The time is the core's own, from the send's reply (room_at), now that the send comes first.
    expect(r.notes.at(-1)).toMatch(/2 wait: press s or A again after \d\d:\d\dZ/);
    expect(r.notes.at(-1)).not.toMatch(/until|by itself/);
  });
  it('a request that comes in after the question is not sent by it', async () => {
    const r = rig();
    askResendAll(r.ask, r.api, NOW, noop);
    await r.asked();
    r.core.partAsks.push({ request: 'AAM495-31', station: 'AAM495', kind: 'BUNDLE', tag: 'PRAC2', part: 3, asked: 1, state: 'waiting', sentId: '', at: 0 });
    await r.c.yes(r.c.open!);
    expect(r.calls('parts_queue_send').map((x) => x.request)).toEqual(['AAM492-41']);
    expect(r.calls('parts_queue_send').every((x) => x.request !== undefined)).toBe(true);
    expect(r.core.partAsks.find((a) => a.request === 'AAM495-31')!.state).toBe('waiting');
  });

  it('with room for 1 this hour, it says 1 goes now and the rest wait for the cap', async () => {
    const r = rig();
    r.core.partsPerHour = 2; // AAM495-30's send an hour ago aged out; give it one inside the hour
    r.core.partAsks.find((a) => a.request === 'AAM495-30')!.at = r.core.partAsks[0].asked + 2000;
    const q = await r.queue();
    expect(q.room).toBe(1);
    askResendAll(r.ask, r.api, NOW, noop);
    await r.asked();
    // W3 review N5: what waits doesn't go by itself; the operator presses again after the reset.
    const at = resetsText(r.core.partAsks.find((a) => a.request === 'AAM495-30')!.at + 3600);
    const wait = t('resends-acts.wait', { n: 1, verb: t('resends-acts.waits'), at });
    expect(r.c.open!.lines).toContain(t('resends-acts.all-head-some', { room: 1, wait, named: bothRequests() }));
    expect(r.c.open!.lines).toContain(t('resends-acts.all-room', { room: t('resends-acts.room', { room: 1, per: 2 }) }));
    const done = t('resends-acts.all-done', { sent: 1, held: '' });
    const wrote = r.c.open!.lines.find((l) => l.startsWith(done))!;
    const replyAt = wrote.match(/\b\d{2}:\d{2}Z\b/)?.[0];
    expect(replyAt).toBeDefined();
    expect(wrote).toBe([done, t('resends-acts.all-answered', { n: 1 }), t('resends-acts.wait', { n: 1, verb: t('resends-acts.waits'), at: replyAt ?? '' })].join('; '));
    expect(wrote).not.toMatch(/until|by itself/);
  });

  it('nothing waiting: nothing is asked', async () => {
    const r = rig();
    for (const a of r.core.partAsks) if (a.state === 'waiting') a.state = 'sent';
    askResendAll(r.ask, r.api, NOW, noop);
    await r.asked();
    expect(r.c.open).toBeNull();
    expect(r.notes.at(-1)).toBe(sheetT('resends-acts.all-flagged', { list: "AAM494-8" }));
  });

  it('counts pooled sends once: two stations asking for one part is one send', () => {
    const rows: ResendRow[] = [
      { request: 'a', kind: 'tape', tag: 'T', station: 'S1', parts: '2' },
      { request: 'b', kind: 'tape', tag: 'T', station: 'S2', parts: '2 5' },
    ];
    const items = [
      { kind: 'tape', tag: 'T', part: 2, to: 'ALL', asked_by: ['S1', 'S2'] },
      { kind: 'tape', tag: 'T', part: 5, to: 'S2', asked_by: ['S2'] },
      { kind: 'tape', tag: 'T', part: 7, to: 'S3', asked_by: ['S3'] },
      { kind: 'bundle', tag: 'T', part: 2, to: 'S1', asked_by: ['S1'] },
    ];
    expect(sendsFor(rows, items)).toHaveLength(2);
  });
});

describe('RESENDS d', () => {
  it('asks on any route (it sends nothing), and drops only after the yes', async () => {
    const r = rig();
    r.core.modem = 'STANAG 5066 node';
    askDrop(r.ask, r.api, await r.row('AAM494-8'), noop);
    await r.asked();
    expect(r.c.open).not.toBeNull();
    expect(r.c.open!.spec.gate).toBeUndefined();
    expect(r.c.open!.lines).toContain(t('resends-acts.drop-nothing-sent'));
    expect(r.calls('parts_queue_drop')).toHaveLength(0);
    await r.c.yes(r.c.open!);
    expect(r.calls('parts_queue_drop')).toEqual([{ cmd: 'parts_queue_drop', request: 'AAM494-8' }]);
    expect(r.notes.at(-1)).toBe(sheetT('resends-acts.dropped', { n: "1", station: "AAM494", request: "AAM494-8" }));
    expect((await r.row('AAM494-8')).state).toBe('DROPPED');
    expect(r.calls('parts_queue_send')).toHaveLength(0);
  });

  it('No drops nothing', async () => {
    const r = rig();
    askDrop(r.ask, r.api, await r.row('AAM492-41'), noop);
    await r.asked();
    r.c.no();
    expect(r.calls('parts_queue_drop')).toHaveLength(0);
  });
});

describe('W2 review leftovers (N2, N3, N6, N7)', () => {
  const capFull = (r: ReturnType<typeof rig>) => {
    // A cap of 1 this hour, used by AAM495-30's send inside the hour: room 0.
    r.core.partsPerHour = 1;
    r.core.partAsks.find((a) => a.request === 'AAM495-30')!.at = r.core.partAsks[0].asked + 2000;
  };
  it('N2: with no room this hour, s says nothing goes now and it will wait for the cap', async () => {
    const r = rig();
    capFull(r);
    expect((await r.queue()).room).toBe(0);
    askResend(r.ask, r.api, await r.row('AAM492-41'), NOW, noop);
    await r.asked();
    // No room: nothing is written to key, so nothing is asked; the line says what waits.
    expect(r.c.open).toBeNull();
    const at = r.notes.at(-1)?.match(/\b\d{2}:\d{2}Z\b/)?.[0];
    expect(at).toBeDefined();
    expect(r.notes.at(-1)).toBe([
      t('resends-acts.result', { what: t('resends-acts.what-request', { request: 'AAM492-41' }), sends: 0, stations: 0 }),
      t('resends-acts.wait', { n: 2, verb: t('resends-acts.wait-pl'), at: at ?? '' }),
    ].join('; '));
  });
  it('N2: with no room this hour, A\'s headline says nothing goes now and all wait', async () => {
    const r = rig();
    capFull(r);
    askResendAll(r.ask, r.api, NOW, noop);
    await r.asked();
    // No room: nothing is written to key, so nothing is asked; the line says what waits.
    expect(r.c.open).toBeNull();
    expect(r.notes.at(-1)).toMatch(/resend all: 0 send\(s\).*wait: press s or A again after \d\d:\d\dZ/);
    expect(r.notes.at(-1)).not.toMatch(/are sent/);
  });
  it('N2: s with room for 1 of its 2 parts says 1 goes now and 1 waits', async () => {
    const r = rig();
    r.core.partsPerHour = 2;
    r.core.partAsks.find((a) => a.request === 'AAM495-30')!.at = r.core.partAsks[0].asked + 2000;
    askResend(r.ask, r.api, await r.row('AAM492-41'), NOW, noop);
    await r.asked();
    const at = resetsText(r.core.partAsks.find((a) => a.request === 'AAM495-30')!.at + 3600);
    expect(r.c.open!.lines).toContain(t('resends-acts.send-cap', {
      cap: t('resends-acts.cap-some', {
        base: t('resends-acts.room', { room: 1, per: 2 }), room: 1,
        wait: t('resends-acts.wait', { n: 1, verb: t('resends-acts.waits'), at }),
      }),
      when: t('resends-acts.when-now'),
    }));
  });
  it('N3: s reads the queue in its own check: a row answered since the screen read it is refused, not asked', async () => {
    const r = rig();
    const stale = await r.row('AAM493-12');
    await withYes(() => r.api.parts_queue_send({ request: 'AAM492-41', when: 'NOW', service: 'mars' })); // pools part 2: answers AAM493-12 too
    const before = r.calls('parts_queue').length;
    askResend(r.ask, r.api, stale, NOW, noop);
    await r.asked();
    expect(r.calls('parts_queue').length).toBe(before + 1);
    expect(r.c.open).toBeNull();
    expect(r.notes.at(-1)).toBe(t('resends-acts.nothing-left', { request: 'AAM493-12', state: 'SENT' }));
  });
  it('N3: s reads EMCON from the queue as it is now, not as the screen last read it', async () => {
    const r = rig();
    const stale = await r.row('AAM492-41');
    r.core.emcon = true;
    askResend(r.ask, r.api, stale, NOW, noop);
    await r.asked();
    expect(r.c.open).toBeNull();
    expect(r.notes.at(-1)).toBe(t('resends-acts.not-sent', { why: emconNow() }));
  });
  it('N3: the question shows the row as it is now (FLAGGED since the screen read it)', async () => {
    const r = rig();
    const stale = await r.row('AAM493-12');
    r.core.partAsks.find((a) => a.request === 'AAM493-12')!.state = 'flagged';
    askResend(r.ask, r.api, stale, NOW, noop);
    await r.asked();
    expect(r.c.open!.lines.join('\n')).toContain(expectedSheetText('resends-acts.send-flagged'));
  });
  it('N6: d names only the parts the core will drop, and says the rest are not touched', async () => {
    const r = rig();
    // AAM492-41: part 2 sent already, part 3 waiting, part 4 flagged.
    r.core.partAsks.find((a) => a.request === 'AAM492-41' && a.part === 2)!.state = 'sent';
    r.core.partAsks.push({ request: 'AAM492-41', station: 'AAM492', kind: 'TAPE', tag: 'PRAC1', part: 4, asked: 1, state: 'flagged', sentId: '', at: 0 });
    askDrop(r.ask, r.api, await r.row('AAM492-41'), noop);
    await r.asked();
    const text = r.c.open!.lines.join('\n');
    expect(text).toContain(dropLine('AAM492', 'AAM492-41', [3, 4], [partState(3, 'waiting'), partState(4, 'flagged')].join(', ')));
    expect(text).toContain(t('resends-acts.drop-kept', { words: partState(2, 'sent') }));
    expect(r.calls('parts_list').map((c) => c.all)).toEqual(['Y']);
    await r.c.yes(r.c.open!);
    expect(r.notes.at(-1)).toBe(sheetT('resends-acts.dropped', { n: "2", station: "AAM492", request: "AAM492-41" }));
    const st = (n: number) => r.core.partAsks.find((a) => a.request === 'AAM492-41' && a.part === n)!.state;
    expect([st(2), st(3), st(4)]).toEqual(['sent', 'dropped', 'dropped']);
  });
  it('N6: d on a row with nothing left to drop is refused in its check', async () => {
    const r = rig();
    const stale = await r.row('AAM493-12');
    for (const a of r.core.partAsks) if (a.request === 'AAM493-12') a.state = 'sent';
    askDrop(r.ask, r.api, stale, noop);
    await r.asked();
    expect(r.c.open).toBeNull();
    expect(r.notes.at(-1)).toBe(t('resends-acts.drop-nothing', { request: 'AAM493-12', parts: partState(2, 'sent') }));
  });
  it('ruling 3: d reads each part\'s own state (parts_list), right even when one station asks twice for the same part', async () => {
    const r = rig();
    // AAM492 asked for part 2 in AAM492-41 (sent since) and again in AAM492-50 (waiting). The
    // queue's pooled send for part 2 names AAM492, but only AAM492-50's part 2 is waiting.
    r.core.partAsks.find((a) => a.request === 'AAM492-41' && a.part === 2)!.state = 'sent';
    r.core.partAsks.push({ request: 'AAM492-50', station: 'AAM492', kind: 'TAPE', tag: 'PRAC1', part: 2, asked: 2, state: 'waiting', sentId: '', at: 0 });
    askDrop(r.ask, r.api, await r.row('AAM492-41'), noop);
    await r.asked();
    const text = r.c.open!.lines.join('\n');
    expect(text).toContain(dropLine('AAM492', 'AAM492-41', [3], partState(3, 'waiting')));
    expect(text).toContain(t('resends-acts.drop-kept', { words: partState(2, 'sent') }));
    r.c.no();
    askDrop(r.ask, r.api, await r.row('AAM492-50'), noop);
    await r.asked();
    expect(r.c.open!.lines[0]).toBe(dropLine('AAM492', 'AAM492-50', [2], partState(2, 'waiting')));
    await r.c.yes(r.c.open!);
    expect(r.core.partAsks.filter((a) => a.part === 2 && a.station === 'AAM492').map((a) => `${a.request}:${a.state}`)).toEqual(['AAM492-41:sent', 'AAM492-50:dropped']);
  });
  it('ruling 3: held and already-dropped parts are named as not touched; only the waiting one is dropped', async () => {
    const r = rig();
    const push = (part: number, state: 'waiting' | 'held' | 'dropped') =>
      r.core.partAsks.push({ request: 'AAM496-7', station: 'AAM496', kind: 'TAPE', tag: 'PRAC1', part, asked: 3, state, sentId: '', at: 0 });
    push(1, 'held');
    push(2, 'dropped');
    push(3, 'waiting');
    askDrop(r.ask, r.api, await r.row('AAM496-7'), noop);
    await r.asked();
    expect(r.c.open!.lines[0]).toBe(dropLine('AAM496', 'AAM496-7', [3], partState(3, 'waiting')));
    expect(r.c.open!.lines[1]).toBe(t('resends-acts.drop-kept', { words: [partState(1, 'held'), partState(2, 'dropped')].join(', ') }));
    await r.c.yes(r.c.open!);
    expect(r.core.partAsks.filter((a) => a.request === 'AAM496-7').map((a) => a.state)).toEqual(['held', 'dropped', 'dropped']);
  });
  it('ruling 3: the parts list unreadable: d is refused, nothing guessed', async () => {
    const r = rig();
    r.t.muteReplies = true;
    r.t.muteCmds = ['parts_list'];
    r.t.muteMs = 5;
    askDrop(r.ask, r.api, await r.row('AAM492-41'), noop);
    await r.asked();
    expect(r.c.open).toBeNull();
    expect(r.notes.at(-1)).toBe(t('resends-acts.drop-unread', { why: 'no reply from the core' }));
  });
  it('N7: d drops the row it was given, not the first one in the queue', async () => {
    const r = rig();
    const rows = (await r.queue()).rows as ResendRow[];
    expect(rows[0].request).toBe('AAM492-41');
    askDrop(r.ask, r.api, await r.row('AAM493-12'), noop);
    await r.asked();
    expect(r.c.open!.lines.join('\n')).toMatch(/request AAM493-12/);
    expect(r.c.open!.lines.join('\n')).not.toMatch(/AAM492-41/);
    await r.c.yes(r.c.open!);
    expect(r.calls('parts_queue_drop')).toEqual([{ cmd: 'parts_queue_drop', request: 'AAM493-12' }]);
    expect(r.core.partAsks.filter((a) => a.request === 'AAM492-41').map((a) => a.state)).toEqual(['waiting', 'waiting']);
    expect(r.core.partAsks.find((a) => a.request === 'AAM493-12')!.state).toBe('dropped');
  });
});

