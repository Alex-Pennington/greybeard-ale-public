// The RESENDS gates (W2), on a real Confirmer and the stub's pooled resend queue: s and A are
// traffic (the pinned gale-tx WAV route or loopback, never in training, the route asked again
// after the y), refused NOW under EMCON, and reach the core only after the yes. A names exactly
// the rows it sends and this hour's room, and sends each of them by its request id. d asks and
// is not traffic.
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
    expect(r.notes.at(-1)).toMatch(/^not sent: the core's route is not gale-tx WAV files/);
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
    expect(r.notes.at(-1)).toBe(`not sent: ${emconNow()}`);
    await run(r, NET);
    await r.asked();
    expect(r.c.open).not.toBeNull();
    expect(r.c.open!.lines.join('\n')).toMatch(/When: at the net slot \(the next to sit\)/);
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

describe('RESENDS s', () => {
  it('sends the one request by id, NOW, and says what went', async () => {
    const r = rig();
    askResend(r.ask, r.api, await r.row('AAM492-41'), NOW, noop);
    await r.asked();
    expect(r.c.open!.lines.join('\n')).toMatch(/Resend tape PRAC1 parts 2 3 for AAM492, as asked in request AAM492-41\./);
    // Written before the question: what went is in the question; the y keys it.
    expect(r.calls('parts_queue_send')).toEqual([{ cmd: 'parts_queue_send', request: 'AAM492-41', when: 'NOW', service: 'mars' }]);
    expect(r.c.open!.lines).toContain('request AAM492-41: 2 send(s) for 2 station(s)');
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
    expect(r.c.open!.lines.join('\n')).toMatch(/asked again after two resends \(FLAGGED\): this sends it once more/);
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
    expect(r.notes.at(-1)).toMatch(/^unknown: check Waiting to send \(OUTBOX\)/);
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
    expect(r.notes.at(-1)).toBe('not sent: AAM493 is not in the address book: pick the service for it first');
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
    expect(r2.notes.at(-1)).toBe('not sent: request AAM493-12: AAM493 is not in the address book: pick the service for it first');
    expect(r2.calls('parts_queue_send')).toHaveLength(0);
  });
  it('A: requests of two services are refused as one send (one send is one service)', async () => {
    const r = rig();
    r.core.radio.worked = new Set(['mars', 'amateur']);
    askResendAll(r.ask, r.api, NOW, noop, (st) => (st === 'AAM493' ? { service: 'amateur', text: 'Amateur (from the address book)' } : { service: 'mars', text: 'MARS (from the address book)' }));
    await r.asked();
    expect(r.c.open).toBeNull();
    expect(r.notes.at(-1)).toMatch(new RegExp(`^not sent: crossing: ${sheetT('resends-acts.all-what').replace(/[.*+?^${}()|[\]\\]/g, '\\$&')} is Amateur, and what it goes with is MARS`));
    expect(r.calls('parts_queue_send')).toHaveLength(0);
  });
});

describe('RESENDS A: exactly the rows it names, and the cap room', () => {
  it('names the waiting requests, not the flagged one, the pooled send count and the room', async () => {
    const r = rig();
    askResendAll(r.ask, r.api, NOW, noop);
    await r.asked();
    const text = r.c.open!.lines.join('\n');
    expect(text).toMatch(/^2 send\(s\) go now, for these 2 request\(s\), and only these: AAM492-41 \(tape PRAC1 parts 2 3 for AAM492\), AAM493-12 \(tape PRAC1 part 2 for AAM493\)\./m); // part 2 (pooled, to ALL) and part 3
    expect(text).toMatch(/^Room this hour: 12 of 12\.$/m);
    expect(text).toMatch(/Left for you \(asked for again after two resends, FLAGGED; s sends each\): AAM494-8: part 4 waits for you\./);
    expect(r.c.open!.spec.question).toBe('Send exactly these?');
  });

  it('sends each named request by id, skipping one a pooled send already answered; never the flagged one', async () => {
    const r = rig();
    askResendAll(r.ask, r.api, NOW, noop);
    await r.asked();
    expect(r.calls('parts_queue_send')).toEqual([{ cmd: 'parts_queue_send', request: 'AAM492-41', when: 'NOW', service: 'mars' }]);
    expect(r.c.open!.lines).toContain('resend all: 2 send(s); 1 request(s) already answered by a pooled send or no longer waiting');
    await r.c.yes(r.c.open!);
    expect(r.core.partAsks.find((a) => a.request === 'AAM494-8')!.state).toBe('flagged');
  });

  it('a waiting request that also has a flagged part is left out and named: sending it by id would send that part too', async () => {
    const r = rig();
    r.core.partAsks.push({ request: 'AAM492-41', station: 'AAM492', kind: 'TAPE', tag: 'PRAC1', part: 4, asked: 1, state: 'flagged', sentId: '', at: 0 });
    expect((await r.row('AAM492-41')).state).toBe('WAIT');
    askResendAll(r.ask, r.api, NOW, noop);
    await r.asked();
    const text = r.c.open!.lines.join('\n');
    expect(text).toMatch(/^1 send\(s\) go now, for these 1 request\(s\), and only these: AAM493-12 /m);
    // W2 review N6: AAM492-41 is left, but AAM493-12's pooled send for part 2 answers its part 2 too.
    expect(text).toMatch(/Left for you .*: AAM492-41: part 4 waits for you, part 2 goes anyway, in the pooled send for AAM493-12, part 3 stays waiting; AAM494-8: part 4 waits for you\./);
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
    expect(r.notes.at(-1)).toMatch(/^unknown: check Waiting to send \(OUTBOX\) and RESENDS: no reply for request AAM492-41; 0 send\(s\) went before it/);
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
      expect(text, done).toMatch(/^Room this hour: 1 of 2\. When: now\.$/m);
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
    expect(r.c.open!.lines.join('\n')).toMatch(new RegExp(`^1 send\\(s\\) go now; 1 waits: press s or A again after ${at} \\(HELD-CAP\\)\\. For these 2 request\\(s\\)`, 'm'));
    expect(r.c.open!.lines.join('\n')).toMatch(/^Room this hour: 1 of 2\.$/m);
    const wrote = r.c.open!.lines.find((l) => l.startsWith('resend all:'))!;
    expect(wrote).toMatch(/resend all: 1 send\(s\);.*1 waits: press s or A again after \d\d:\d\dZ$/);
    expect(wrote).not.toMatch(/until|by itself/);
  });

  it('nothing waiting: nothing is asked', async () => {
    const r = rig();
    for (const a of r.core.partAsks) if (a.state === 'waiting') a.state = 'sent';
    askResendAll(r.ask, r.api, NOW, noop);
    await r.asked();
    expect(r.c.open).toBeNull();
    expect(r.notes.at(-1)).toBe('nothing sent: what waits was asked for again after two resends (FLAGGED: AAM494-8); s sends each');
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
    expect(r.c.open!.lines.join('\n')).toMatch(/Nothing is sent\./);
    expect(r.calls('parts_queue_drop')).toHaveLength(0);
    await r.c.yes(r.c.open!);
    expect(r.calls('parts_queue_drop')).toEqual([{ cmd: 'parts_queue_drop', request: 'AAM494-8' }]);
    expect(r.notes.at(-1)).toBe('dropped 1 part(s) AAM494 asked for (request AAM494-8)');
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
    expect(r.notes.at(-1)).toMatch(/request AAM492-41: 0 send\(s\) for 0 station\(s\); 2 wait: press s or A again after \d\d:\d\dZ$/);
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
    expect(r.c.open!.lines.join('\n')).toMatch(/Room this hour: 1 of 2: 1 go now \(HELD-CAP for the rest\); 1 waits: press s or A again after \d\d:\d\dZ\. When: now\./);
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
    expect(r.notes.at(-1)).toBe('not sent: nothing left to send in AAM493-12 (SENT)');
  });
  it('N3: s reads EMCON from the queue as it is now, not as the screen last read it', async () => {
    const r = rig();
    const stale = await r.row('AAM492-41');
    r.core.emcon = true;
    askResend(r.ask, r.api, stale, NOW, noop);
    await r.asked();
    expect(r.c.open).toBeNull();
    expect(r.notes.at(-1)).toBe(`not sent: ${emconNow()}`);
  });
  it('N3: the question shows the row as it is now (FLAGGED since the screen read it)', async () => {
    const r = rig();
    const stale = await r.row('AAM493-12');
    r.core.partAsks.find((a) => a.request === 'AAM493-12')!.state = 'flagged';
    askResend(r.ask, r.api, stale, NOW, noop);
    await r.asked();
    expect(r.c.open!.lines.join('\n')).toMatch(/asked again after two resends \(FLAGGED\): this sends it once more/);
  });
  it('N6: d names only the parts the core will drop, and says the rest are not touched', async () => {
    const r = rig();
    // AAM492-41: part 2 sent already, part 3 waiting, part 4 flagged.
    r.core.partAsks.find((a) => a.request === 'AAM492-41' && a.part === 2)!.state = 'sent';
    r.core.partAsks.push({ request: 'AAM492-41', station: 'AAM492', kind: 'TAPE', tag: 'PRAC1', part: 4, asked: 1, state: 'flagged', sentId: '', at: 0 });
    askDrop(r.ask, r.api, await r.row('AAM492-41'), noop);
    await r.asked();
    const text = r.c.open!.lines.join('\n');
    expect(text).toMatch(/^Drop parts 3 4 of tape PRAC1 that AAM492 asked for in request AAM492-41 \(part 3 waiting, part 4 asked for again \(FLAGGED\)\): they are not resent to it\.$/m);
    expect(text).toMatch(/^Not touched: part 2 sent\.$/m);
    expect(r.calls('parts_list').map((c) => c.all)).toEqual(['Y']);
    await r.c.yes(r.c.open!);
    expect(r.notes.at(-1)).toBe('dropped 2 part(s) AAM492 asked for (request AAM492-41)');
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
    expect(r.notes.at(-1)).toBe('not dropped: nothing left to drop in AAM493-12: part 2 sent');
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
    expect(text).toMatch(/^Drop part 3 of tape PRAC1 that AAM492 asked for in request AAM492-41 \(part 3 waiting\): it is not resent to it\.$/m);
    expect(text).toMatch(/^Not touched: part 2 sent\.$/m);
    r.c.no();
    askDrop(r.ask, r.api, await r.row('AAM492-50'), noop);
    await r.asked();
    expect(r.c.open!.lines[0]).toBe('Drop part 2 of tape PRAC1 that AAM492 asked for in request AAM492-50 (part 2 waiting): it is not resent to it.');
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
    expect(r.c.open!.lines[0]).toBe('Drop part 3 of tape PRAC1 that AAM496 asked for in request AAM496-7 (part 3 waiting): it is not resent to it.');
    expect(r.c.open!.lines[1]).toBe('Not touched: part 1 held for the net slot, part 2 dropped.');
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
    expect(r.notes.at(-1)).toMatch(/^not dropped: the parts list can't be read/);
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

