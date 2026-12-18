// The round trip's own rules, without a station or a browser (they run in every T1): ROADMAP 4.1 rule
// 5 (every cap 60 s; a wait fails at once on refused, failed, cancelled or held) and both ways (stage
// 3's done-when: A to B, then B to A). The stations here are fakes: a screen that answers the frame's
// testids, and a core that answers from a table. No call, address or frequency is real.
import { mkdtempSync, readFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { expect, test, type Page } from '@playwright/test';
import { screenDef } from '../src/screens';
import { ARQ_CONFIRMED, ARQ_GOES, ARQ_REMARKS, ARQ_STEPS, arqTrip, bothWays, CAP_MS, capWait, COMPOSE_READY_EXPR, composeSend, composeTo, CROSSING_HOLD_MS, crossingRefused, failFast, HELP_TAG_EXPR, FINAL_STATES, isViewOf, keepLink, QUESTION_LINES_EXPR, QUESTION_WAIT_MS, questionNames, roundTrip, slotsOf, STEPS, STILL_LOADING, waitOut, WENT_OUT, WRITE_NOT_CONFIRMED, type AskedLine, type RoundTripOptions, type RoundTripResult } from './roundtrip';
import { receiptQuestion, sendQuestion } from '../src/screens/msg/text';
import { words } from './sheet';
import { summaryLines, WRITTEN_WAIT_MS, writePending } from '../src/confirm/controller';
import { t, textIdOf } from '../src/sheet';
import { addressService, type BookAddr } from '../src/screens/compose/service';
import { SCREEN_KEYS } from '../src/screens/msg/keys';
import { PlaywrightUI, screenId, sel, SEEN_EXPR, type Reply, type Station, type StationUI } from './station';
import { clipRows, receivedClip, RECEIVED_MATCH, voiceFailure, waitForSpeech } from './voice';

const screenIdOf = (ui: StationUI) => screenId(ui);

const dir = () => mkdtempSync(join(process.env.TMPDIR || tmpdir(), 'rt-logic-'));

test('Playwright failure capture writes the screen text and DOM', async () => {
  const page = {
    async evaluate(expr: string) {
      return expr === SEEN_EXPR
        ? { screen: 'MSG-OUTBOX', text: 'Visible outbox text' }
        : '<html><body>Visible outbox text</body></html>';
    },
  } as unknown as Page;
  const output = dir();
  const files = await new PlaywrightUI(page).capture(output, 'B-playwright');
  expect(files).toEqual([join(output, 'B-playwright.txt'), join(output, 'B-playwright.html')]);
  const [txt, html] = files;
  expect(readFileSync(txt, 'utf8')).toContain('\n\nVisible outbox text\n');
  expect(readFileSync(html, 'utf8')).toContain('<body>Visible outbox text</body>');
});

/** A screen that shows its station up, on whatever screen is asked for, and captures nothing. */
function fakeUI(name: string): StationUI {
  return {
    kind: 'playwright',
    async evaluate<T>(expr: string): Promise<T> {
      const id = /data-testid=\\?"([^"\\]+)\\?"/.exec(expr)?.[1];
      const v = id === 'station' ? name : id === 'st-core' ? words('strip.core-up') : id === 'screen-id' ? 'MSG-OUTBOX' : null;
      return v as T;
    },
    async key() {},
    async type() {},
    async capture() { return []; },
  };
}

/** A core whose out rows are the table given; compose_send answers with id. */
function fakeStation(name: string, out: Record<string, unknown>[], id = `${name}-1`): Station & { asked: string[] } {
  const asked: string[] = [];
  return {
    name,
    addr: name,
    asked,
    ui: fakeUI(name),
    api: {
      async call(cmd: string): Promise<Reply> {
        asked.push(cmd);
        if (cmd === 'compose_send') return { ok: true, id };
        if (cmd === 'list') return { ok: true, messages: out };
        return { ok: true };
      },
    } as Station['api'],
  };
}

const opts = (extra: Partial<RoundTripOptions> = {}): RoundTripOptions => ({
  dir: dir(), send: 'api', receipt: 'api', book: false, service: 'svc', subject: 'LOGIC', waitMs: CAP_MS, ...extra,
});

test('voice receive reports an arrived clip and a definitive decoder refusal immediately', async () => {
  const commands: string[] = [];
  const far: Pick<Station, 'name' | 'api'> = {
    name: 'far bench',
    api: { async call(cmd) {
      commands.push(cmd);
      return cmd === 'get' ? { ok: true } : { ok: false, error: 'c2dec not found' };
    } },
  };
  await expect(waitForSpeech(far, 'fixture', Date.now())).rejects.toThrow('clip arrived, speech decode failed: c2dec not found');
  expect(commands).toEqual(['get', 'voice_audio']);
});

test('voice failure line (#118) says whether the clip arrived and whether it decoded', () => {
  expect(voiceFailure('far bench', false, 'waiting for the expected clip')).toBe('far bench: clip did not arrive at the far core, speech not decoded');
  expect(voiceFailure('far bench', true, 'no live speech for this message')).toBe('far bench: clip arrived, speech not decoded (no live speech for this message)');
});

// #164: on the air the far clip is found by the send it belongs to, not by its bytes. A clip with a two-byte error has
// another DEC- id than the clip sent; message matching still finds it, and says which failure when it cannot.
function farCore(rows: { id: string; service: string; profile: string; report?: string }[]): Pick<Station, 'name' | 'api'> {
  return {
    name: 'far bench',
    api: { async call(cmd: string, f?: Record<string, unknown>): Promise<Reply> {
      if (cmd === 'list') return { ok: true, messages: rows.map((r) => ({ id: r.id, direction: 'in' })) };
      const r = rows.find((x) => x.id === f?.id);
      if (cmd === 'get' && r)
        return { ok: true, reception: { report: r.report ?? 'controller', service: r.service, voice: { profile: r.profile } } };
      return { ok: false, error: 'no message with that id' };
    } } as Station['api'],
  };
}

test('voice on the air (#164): the clip of the send is found with a two-byte error, by the send, not by its hash', async () => {
  const sent = 'DEC-0123456789ab';            // the clip sent
  const got = 'DEC-ba9876543210';             // the same clip with two bytes changed on the air
  const before = new Set(['DEC-000000000001']);
  const far = farCore([{ id: 'DEC-000000000001', service: 'svc', profile: 'melpe-2400' },
    { id: got, service: 'svc', profile: 'melpe-2400' }, { id: 'DEC-000000000002', service: 'svc', profile: 'melpe-600' }]);
  expect(await receivedClip(far, 'svc', 'melpe-2400', before, 500)).toBe(got);
  // exact matching, the old leg, never finds the clip sent: the far core does not hold it
  expect((await far.api.call('get', { id: sent })).ok).toBe(false);
  // not yet reported by the controller: not this send's clip yet
  expect(clipRows([{ id: got, reception: { report: 'none', service: 'svc', voice: { profile: 'melpe-2400' } } }], before, 'svc', 'melpe-2400')).toEqual([]);
});

test('voice on the air (#164): zero rows and ambiguous fail, each by name, with the fields matched on', async () => {
  const none = farCore([{ id: 'DEC-000000000003', service: 'other', profile: 'melpe-2400' }]);
  await expect(receivedClip(none, 'svc', 'melpe-2400', new Set(), 300)).rejects.toThrow(`zero rows match this send's clip`);
  await expect(receivedClip(none, 'svc', 'melpe-2400', new Set(), 300)).rejects.toThrow(`matched on ${RECEIVED_MATCH}`);
  const two = farCore([{ id: 'DEC-000000000004', service: 'svc', profile: 'melpe-2400' }, { id: 'DEC-000000000005', service: 'svc', profile: 'melpe-2400' }]);
  await expect(receivedClip(two, 'svc', 'melpe-2400', new Set(), 300)).rejects.toThrow('ambiguous: 2 rows match');
  await expect(receivedClip(two, 'svc', 'melpe-2400', new Set(), 300)).rejects.toThrow(`matched on ${RECEIVED_MATCH}`);
});

test('rule 5: every cap is 60 s, and a longer wait is held to it', () => {
  expect(CAP_MS).toBe(60_000);
  expect(capWait(300_000)).toBe(60_000);
  expect(capWait(20_000)).toBe(20_000);
  expect(capWait(Number('not a number'))).toBe(60_000);
  expect(capWait(0)).toBe(60_000);
});

test('rule 5: a row in a final state fails at once, by state or by core_state', () => {
  expect([...FINAL_STATES]).toEqual(['refused', 'failed', 'cancelled', 'held', 'expired']);
  for (const st of FINAL_STATES) {
    expect(() => failFast('A', { id: 'X-1', state: st, last_error: 'the gate is closed' })).toThrow(`X-1 is ${st} (the gate is closed)`);
    expect(() => failFast('A', { id: 'X-1', core_state: st.toUpperCase() })).toThrow(`X-1 is ${st}`);
  }
  for (const st of ['queued', 'sending', 'sent', '']) expect(() => failFast('A', { id: 'X-1', state: st })).not.toThrow();
  expect(() => failFast('A', undefined)).not.toThrow();
});

test("rule 5: A's outbox wait ends at once on a refused send, not at its cap", async () => {
  for (const st of FINAL_STATES) {
    const a = fakeStation('QQ9AAA', [{ id: 'QQ9AAA-1', state: st, last_error: 'not keyed' }]);
    const b = fakeStation('QQ9BBB', []);
    const t0 = Date.now();
    const r = await roundTrip(a, b, opts());
    expect(Date.now() - t0).toBeLessThan(5_000);
    const bad = r.steps.find((s) => !s.ok)!;
    expect(bad.name).toBe("A's outbox follows the core");
    expect(bad.error).toContain(`QQ9AAA-1 is ${st} (not keyed)`);
  }
});

test("rule 5: the receipt wait ends at once when the other station's receipt fails", async () => {
  const a = fakeStation('QQ9AAA', [{ id: 'QQ9AAA-1', state: 'sent', receipted: false }]);
  const b = fakeStation('QQ9BBB', [{ id: 'QQ9BBB-7', state: 'failed', last_error: 'no channel' }]);
  const t0 = Date.now();
  await expect(waitOut(a, 'QQ9AAA-1', (m) => m.receipted === true, 'the receipt', CAP_MS, [[b, 'QQ9BBB-7']])).rejects.toThrow('QQ9BBB-7 is failed (no channel)');
  expect(Date.now() - t0).toBeLessThan(5_000);
  // Without a final state it waits, and gives up at its cap with what it last saw.
  await expect(waitOut(a, 'QQ9AAA-1', (m) => m.receipted === true, 'the receipt', 300)).rejects.toThrow('the receipt: not within 300 ms');
});

function fakeTrip(okFor: (a: string) => boolean, seen: [string, string, RoundTripOptions][]) {
  return async (a: Station, b: Station, o: RoundTripOptions): Promise<RoundTripResult> => {
    seen.push([a.name, b.name, o]);
    const ok = okFor(a.name) && !(STEPS as readonly string[]).includes(o.breakAt ?? '');  // as roundTrip: only a step's name breaks it
    const steps = STEPS.slice(0, ok ? STEPS.length : 2).map((name, i) => ({ name, ok: ok || i < 1, ms: 1 }));
    return { ok, a: a.name, b: b.name, adapters: { a: a.ui.kind, b: b.ui.kind }, id: `${a.name}-1`, steps, calls: [] };
  };
}

test('both ways: leg 2 is B to A, after leg 1, with no book step and its own captures', async () => {
  const a = fakeStation('QQ9AAA', []);
  const b = fakeStation('QQ9BBB', []);
  const seen: [string, string, RoundTripOptions][] = [];
  const o = opts({ book: true });
  const r = await bothWays(a, b, o, [], fakeTrip(() => true, seen));
  expect(seen.map(([x, y]) => `${x}>${y}`)).toEqual(['QQ9AAA>QQ9BBB', 'QQ9BBB>QQ9AAA']);
  expect(seen[0][2].book).toBe(true);
  expect(seen[1][2].book).toBe(false);
  expect(seen[0][2].dir).toBe(join(o.dir, 'leg1'));
  expect(seen[1][2].dir).toBe(join(o.dir, 'leg2'));
  expect(r.ok).toBe(true);
  expect(r.steps).toHaveLength(2 * STEPS.length);
  expect(r.steps[0].name).toBe(`leg 1: ${STEPS[0]}`);
  expect(r.steps[STEPS.length].name).toBe(`leg 2: ${STEPS[0]}`);
});

test('both ways: a failed leg 1 stops the run; leg 2 never starts', async () => {
  const seen: [string, string, RoundTripOptions][] = [];
  const r = await bothWays(fakeStation('QQ9AAA', []), fakeStation('QQ9BBB', []), opts(), [], fakeTrip((x) => x !== 'QQ9AAA', seen));
  expect(seen).toHaveLength(1);
  expect(r.ok).toBe(false);
  expect(r.steps.every((s) => s.name.startsWith('leg 1: '))).toBe(true);
});

test('both ways: a failed leg 2 fails the run, named by its leg', async () => {
  const seen: [string, string, RoundTripOptions][] = [];
  const r = await bothWays(fakeStation('QQ9AAA', []), fakeStation('QQ9BBB', []), opts({ breakAt: `leg 2: ${STEPS[1]}` }), [], fakeTrip(() => true, seen));
  expect(seen).toHaveLength(2);
  expect(seen[0][2].breakAt).toBe(`leg 2: ${STEPS[1]}`);
  expect(seen[1][2].breakAt).toBe(STEPS[1]);
  expect(r.ok).toBe(false);
  expect(r.steps.find((s) => !s.ok)!.name).toBe(`leg 2: ${STEPS[1]}`);
});

// ---- the whole round trip on a fake pair: the core's rows as api_inbox.cpp write_item gives them
// (list with dir: core_state, receipt_id, receipted, receipt; no last_error, which only get's
// messages[0] carries), and a screen that draws each row from its own core, as MsgList does. ----

type Row = Record<string, unknown> & { id: string };
interface FakeCore { name: string; out: Map<string, Row>; in: Map<string, Row>; err: Map<string, string> }
/** The question's lines as ConfirmPanel draws them for a prepare's confirm summary (summaryLines, each tagged by the
 * sheet entry it shows, as ConfirmPanel's data-text-id). */
const drawn = (confirm: Record<string, unknown>): AskedLine[] =>
  summaryLines({ ok: true, confirm, expires_s: 30 }).map((text) => ({ tag: textIdOf(text) ?? '', text }));

/** The stand-in cores' channels and services (labels only, never a frequency): ars sends with its station ID. */
const STAND_CHANNELS = [
  { name: 'TEST1A', label: 'TEST1A', service: 'ars' },
  { name: 'TESTM1', label: 'TESTM1', service: 'amars' },
  { name: 'TESTF1', label: 'TESTF1', service: 'afmars' },
];
const STAND_SERVICES = [
  { service: 'ars', station_id: true },
  { service: 'amars', station_id: false },
  { service: 'afmars', station_id: false },
];
const standLists = (cmd: string): Reply | null =>
  cmd === 'channels_list' ? { ok: true, channels: STAND_CHANNELS } : cmd === 'services_list' ? { ok: true, services: STAND_SERVICES } : null;

/** The y question of a stand-in kiosk's send of message id: ars, on TEST1A, its station ID going out. */
const sendLines = (id: string): AskedLine[] => drawn({ msg_id: id, service: 'ars', channel: 'TEST1A', id: true });

/** A stand-in station that says the id its next send will get, so its kiosk can draw the question first. */
type Peeks = Station & { peekId?: () => string };

interface PairOpts {
  outState?: string; receiptState?: string; receiptErr?: string; receiptBy?: string; receiptFor?: string;
  /** A station's address in the service, by its call, where it is not the call (an identity file's). */
  addr?: Record<string, string>;
  /** The receipt reaches A and A's core matches it to no message of its own (logged, not receipted). */
  unmatched?: boolean;
}

const FKEYS: Record<string, string> = Object.fromEntries(
  ['MSG-INBOX', 'MSG-OUTBOX', 'MSG-COMPOSE'].map((id) => [screenDef(id).fkey!, id]));

/** A screen on core c: the frame's testids, MsgList rows by data-id, MSG-VIEW of the row last read. */
function pairUI(c: FakeCore, peer: string): StationUI {
  let screen = 'MAIN';
  let lastRow = '';
  return {
    kind: 'playwright',
    async evaluate<T>(expr: string): Promise<T> {
      const rid = /data-id=\\"([^"\\]+)\\"/.exec(expr)?.[1];
      if (rid) {
        lastRow = rid;
        const on = /screen-(MSG-[A-Z]+)/.exec(expr)?.[1];
        const m = (on === 'MSG-OUTBOX' ? c.out : c.in).get(rid);
        return (m && on === screen ? { state: String(m.core_state).toLowerCase(), selected: 'true', receipted: String(m.receipted === true), text: rid } : null) as T;
      }
      if (expr.includes('dataset.tab')) return 'PROPS' as T;
      const id = /data-testid=\\?"([^"\\]+)\\?"/.exec(expr)?.[1];
      const back = c.out.get(lastRow)?.receipt as { by: string; receipt_id: string } | null | undefined;
      const v: Record<string, string | null> = {
        station: c.name, 'st-core': words('strip.core-up'), 'screen-id': screen, 'view-from': peer, 'view-pane': '',
        'view-mark-receipt': back ? `${words('receipt-by', { by: back.by, when: '00:00Z' })}${words('view-receipt.row', { row: back.receipt_id })}` : words('view-receipt.none'),
      };
      return (id && id in v ? v[id] : null) as T;
    },
    async key(k: string) {
      if (k in FKEYS) screen = FKEYS[k];
      else if (k === 'Enter' && screen.startsWith('MSG-')) screen = 'MSG-VIEW';
    },
    async type() {},
    async capture() { return []; },
  };
}

/** Two fake cores wired to each other: compose_send lands in the peer's in rows, qsl send=Y receipts it. */
function fakePair(an: string, bn: string, o: PairOpts = {}): [Station, Station] {
  const cores: Record<string, FakeCore> = {};
  for (const n of [an, bn]) cores[n] = { name: n, out: new Map(), in: new Map(), err: new Map() };
  let seq = 0;
  const station = (me: string, peer: string): Station => {
    const c = cores[me];
    const p = cores[peer];
    const mine = o.addr?.[me] ?? me;
    const theirs = o.addr?.[peer] ?? peer;
    return {
      name: me,
      addr: mine,
      ui: pairUI(c, theirs),
      api: {
        async call(cmd: string, args: Record<string, string> = {}): Promise<Reply> {
          // The peer is known in this service by its address, not its call.
          if (cmd === 'book_put') return args.name === theirs ? { ok: true } : { ok: false, error: `${args.name} is not ${peer}'s address` };
          if (cmd === 'compose_send' && args.to !== theirs) return { ok: false, error: `refused: ${args.to} is no station of the book` };
          if (cmd === 'compose_send') {
            const id = `${me}-${++seq}`;
            c.out.set(id, { id, core_state: o.outState ?? 'acked', receipted: false, receipt: null });
            p.in.set(id, { id, core_state: 'received', receipt_id: '' });
            return { ok: true, id };
          }
          if (cmd === 'list') return { ok: true, messages: [...(args.dir === 'in' ? c.in : c.out).values()] };
          const lists = standLists(cmd);
          if (lists) return lists;
          if (cmd === 'get') {
            const m = c.out.get(args.id) ?? c.in.get(args.id);
            return { ok: true, messages: m ? [{ ...m, service: 'ars', ...(c.err.has(m.id) ? { last_error: c.err.get(m.id) } : {}) }] : [],
              ...(m?.events ? { events: m.events } : {}) };
          }
          if (cmd === 'qsl') {
            const out = `${me}-${++seq}`;
            c.out.set(out, { id: out, core_state: o.receiptState ?? 'sent' });
            if (o.receiptErr) c.err.set(out, o.receiptErr);
            c.in.get(args.id)!.receipt_id = out;
            if (o.unmatched) {
              // As the core at ebb2e76 does when the receipt names the sender's call, not its address.
              p.in.set(out, { id: out, core_state: 'received', receipt_id: '', events: [{ seq: 1, ts: 1,
                text: `a receipt for no message of ours (QSL from ${me}): nothing changes; no message of ours went to ${me}` }] });
              return { ok: true, id: args.id, marked: true, sent: true, out_id: out };
            }
            // A stores the receipt under an id of its own (a plain chat's CHAT-<crc>), linked by receipt_for.
            const rx = `CHAT-${out}`;
            p.in.set(rx, { id: rx, core_state: 'received', receipt_id: '', receipt_for: o.receiptFor ?? args.id });
            Object.assign(p.out.get(args.id)!, { receipted: true, receipt: { by: o.receiptBy ?? mine, at: 1, receipt_id: rx } });
            return { ok: true, id: args.id, marked: true, sent: true, out_id: out };
          }
          return { ok: true };
        },
      } as Station['api'],
      peekId: () => `${me}-${seq + 1}`,
    } as Peeks;
  };
  return [station(an, bn), station(bn, an)];
}

test('the whole round trip on a fake pair: B\'s receipt goes out, A\'s row and MSG-VIEW name B and its receipt', async () => {
  for (const outState of WENT_OUT) {
    const [a, b] = fakePair('QQ9AAA', 'QQ9BBB', { outState });
    const r = await roundTrip(a, b, opts({ book: true, waitMs: 3_000 }));
    expect(r.steps.filter((s) => !s.ok)).toEqual([]);
    expect(r.steps.map((s) => s.name)).toEqual([...STEPS]);
    // A sent row that the far station's frame ACK already moved on still counts as out (no race on 'sent').
    expect(r.steps.find((s) => s.name === "A's outbox follows the core")!.note).toBe(`data-state ${outState}`);
    expect(r.steps.find((s) => s.name === "B's core has the receipt out")!.note).toBe('QQ9BBB-2 data-state sent');
    expect(r.steps.find((s) => s.name === "A's outbox shows the receipt")!.note).toBe('receipted by QQ9BBB, receipt row CHAT-QQ9BBB-2 (B sent QQ9BBB-2)');
  }
});

test("step 4: B's receipt in a final state fails at once, with the reason get gives", async () => {
  const [a, b] = fakePair('QQ9AAA', 'QQ9BBB', { receiptState: 'failed', receiptErr: 'no channel' });
  const t0 = Date.now();
  const r = await roundTrip(a, b, opts({ waitMs: CAP_MS }));
  expect(Date.now() - t0).toBeLessThan(5_000);
  const bad = r.steps.find((s) => !s.ok)!;
  expect(bad.name).toBe("B's core has the receipt out");
  expect(bad.error).toContain('QQ9BBB-2 is failed (no channel)');
});

test('step 5: a receipt from some other station fails, by name', async () => {
  const [a, b] = fakePair('QQ9AAA', 'QQ9BBB', { receiptBy: 'QQ9CCC' });
  const r = await roundTrip(a, b, opts({ waitMs: 3_000 }));
  const bad = r.steps.find((s) => !s.ok)!;
  expect(bad.name).toBe("A's outbox shows the receipt");
  expect(bad.error).toContain('receipted by "QQ9CCC", not QQ9BBB');
});

test("step 5: a receipt row that answers another message fails, naming both", async () => {
  const [a, b] = fakePair('QQ9AAA', 'QQ9BBB', { receiptFor: 'QQ9AAA-99' });
  const r = await roundTrip(a, b, opts({ waitMs: 3_000 }));
  const bad = r.steps.find((s) => !s.ok)!;
  expect(bad.name).toBe("A's outbox shows the receipt");
  expect(bad.error).toContain('receipt row "CHAT-QQ9BBB-2" is the receipt for "QQ9AAA-99", not for QQ9AAA-1');
});

test('a station is known by its address in the service, which need not be its call', async () => {
  // Both ways: A's address is not its call (an identity file's), B's is.
  for (const [an, bn] of [['QQ9STA', 'QQ9BBB'], ['QQ9BBB', 'QQ9STA']]) {
    const [a, b] = fakePair(an, bn, { addr: { 'QQ9STA': 'QQ9ADR' } });
    const r = await roundTrip(a, b, opts({ book: true, waitMs: 3_000 }));
    expect(r.steps.filter((s) => !s.ok)).toEqual([]);
    expect(r.steps.find((s) => s.name === "A's outbox shows the receipt")!.note).toContain(`receipted by ${b.addr},`);
  }
  // A harness that takes the call for the address fails at the book, by name.
  const [a, b] = fakePair('QQ9STA', 'QQ9BBB', { addr: { 'QQ9STA': 'QQ9ADR' } });
  const r = await roundTrip(b, { ...a, addr: a.name }, opts({ book: true, waitMs: 3_000 }));
  expect(r.steps.find((s) => !s.ok)!.error).toContain("QQ9STA is not QQ9STA's address");
});

test("step 5: a receipt A's core matches to no message fails with the core's own line on it", async () => {
  const [a, b] = fakePair('QQ9AAA', 'QQ9BBB', { unmatched: true });
  const r = await roundTrip(a, b, opts({ waitMs: 1_500 }));
  const bad = r.steps.find((s) => !s.ok)!;
  expect(bad.name).toBe("A's outbox shows the receipt");
  expect(bad.error).toContain("QQ9AAA's core on the receipt QQ9BBB-2: a receipt for no message of ours");
});

test('rule 5: expired is a final state', () => {
  expect(() => failFast('A', { id: 'X-1', core_state: 'expired' })).toThrow('X-1 is expired');
});

test('COMPOSE readiness follows the send guard even with the previous caption and both lists', () => {
  const read = new Function('document', `return ${COMPOSE_READY_EXPR}`);
  for (const state of ['loading', 'blind', 'ready']) {
    const shown = {
      querySelector: () => ({ textContent: `${words('shown-caption')}: Previous form` }),
      getAttribute: (name: string) => name === 'data-lists' ? 'read' : name === 'data-compose-ready' ? state : null,
    };
    expect(read({ querySelector: (selector: string) => selector === sel('shown') ? shown : null })).toBe(state);
  }
});

/**
 * COMPOSE as the app draws it while its form loads: COMPOSE_READY_EXPR reads 'loading' for the first
 * `loadingReads` reads, then 'ready'. A Ctrl+Enter before then gets the app's own "still loading" help line
 * (Compose.tsx:429) and no question; one after it gets the question, and y closes it.
 */
function composeUI(loadingReads: number, earlyEnterAt = -1) {
  let reads = 0;
  let question: string | null = null;
  let help = '';
  const keys: string[] = [];
  const ui: StationUI = {
    kind: 'playwright',
    async evaluate<T>(expr: string): Promise<T> {
      if (expr === COMPOSE_READY_EXPR) {
        reads += 1;
        return (reads > loadingReads ? 'ready' : 'loading') as T;
      }
      const id = /data-testid=\\?"([^"\\]+)\\?"/.exec(expr)?.[1];
      return (id === 'confirm' ? question : id === 'help-line' ? help : null) as T;
    },
    async key(k: string) {
      keys.push(`${k}@${reads}`);
      if (k === 'y') question = null;
      else if (reads > loadingReads && keys.length - 1 !== earlyEnterAt) question = sendQuestion();
      else help = words('compose-say-form-loading');
    },
    async type() {},
    async capture() { return []; },
  };
  return { ui, keys };
}

test('A sends: Ctrl+Enter waits until COMPOSE says its form and lists are in (T3 run 20261130T174635Z)', async () => {
  const { ui, keys } = composeUI(5);
  const note = await composeSend(ui, 'QQ9AAA', CAP_MS);
  // One Ctrl+Enter, pressed only after the sixth read, the first that said ready; then y.
  expect(keys).toEqual(['Ctrl+Enter@6', 'y@6']);
  expect(note).toBe('');
});

test('A sends: a Ctrl+Enter COMPOSE still answers "still loading" sent nothing, so it goes once more when ready', async () => {
  expect(STILL_LOADING.test(words('compose-say-form-loading'))).toBe(true);
  expect(STILL_LOADING.test(words('compose-say-lists-loading'))).toBe(true);
  const { ui, keys } = composeUI(0, 0);   // ready at once, but the first Ctrl+Enter finds the form loading
  const note = await composeSend(ui, 'QQ9AAA', CAP_MS);
  expect(keys.filter((k) => k.startsWith('Ctrl+Enter'))).toHaveLength(2);
  expect(keys[keys.length - 1].startsWith('y@')).toBe(true);
  expect(note).toContain('still loading (nothing sent)');
});

test('A sends: COMPOSE that never loads fails at the cap, with no Ctrl+Enter pressed', async () => {
  const { ui, keys } = composeUI(Number.MAX_SAFE_INTEGER);
  await expect(composeSend(ui, 'QQ9AAA', 300)).rejects.toThrow('QQ9AAA: COMPOSE has its form and both lists: not within 300 ms');
  expect(keys).toEqual([]);
});

/**
 * COMPOSE after its Ctrl+Enter, as the Confirmer runs a burst send: the message is queued and the form empties at
 * once, the help line says the core has not written it yet, and the question shows after questionAfterMs, or the
 * help line ends on refusal instead.
 */
function queuedUI(questionAfterMs: number, refusal?: string) {
  let enteredAt = 0;
  let answered = false;
  const keys: string[] = [];
  const ui: StationUI = {
    kind: 'playwright',
    async evaluate<T>(expr: string): Promise<T> {
      if (expr === COMPOSE_READY_EXPR) return 'ready' as T;
      const id = /data-testid=\\?"([^"\\]+)\\?"/.exec(expr)?.[1];
      const since = enteredAt ? Date.now() - enteredAt : -1;
      const asking = since >= questionAfterMs && !answered && !refusal;
      if (id === 'confirm') return (asking ? sendQuestion() : null) as T;
      if (id === 'help-line') {
        if (since < 0) return 'Text: What you want to say.' as T;
        if (refusal && since >= questionAfterMs) return refusal as T;
        return `${words('compose-note-queued', { id: 'QQ9AAA-11', to: 'QQ9BBB' })}; ${writePending(['QQ9AAA-11'])}` as T;
      }
      return null as T;
    },
    async key(k: string) {
      keys.push(k);
      if (k === 'Ctrl+Enter') enteredAt = Date.now();
      if (k === 'y') answered = true;
    },
    async type() {},
    async capture() { return []; },
  };
  return { ui, keys };
}

test('A sends: the question that comes after the core is slow to write is still taken (choice 6, 2026-12-04)', async () => {
  // Har's core wrote a stage-5 send 16 s after queueing it; the Confirmer waits WRITTEN_WAIT_MS for it, saying so.
  expect(QUESTION_WAIT_MS).toBeGreaterThan(WRITTEN_WAIT_MS);
  test.setTimeout(QUESTION_WAIT_MS + 10_000);
  const { ui, keys } = queuedUI(10_500);
  await composeSend(ui, 'QQ9AAA', CAP_MS);
  expect(keys).toEqual(['Ctrl+Enter', 'y']);
});

test("A sends: the screen's word that the core never wrote the message fails at once, with that word", async () => {
  const refusal = `${words('compose-note-queued', { id: 'QQ9AAA-11', to: 'QQ9BBB' })}; ${words('confirm.wait-not-confirmed', { id: 'QQ9AAA-11' })}`;
  expect(WRITE_NOT_CONFIRMED.test(refusal)).toBe(true);
  const { ui, keys } = queuedUI(300, refusal);
  const t0 = Date.now();
  await expect(composeSend(ui, 'QQ9AAA', CAP_MS)).rejects.toThrow(`QQ9AAA: COMPOSE queued the message and no question came: ${refusal}`);
  expect(Date.now() - t0).toBeLessThan(5_000);
  expect(keys).toEqual(['Ctrl+Enter']);
});

// ---- the ALE leg's 6b (roundtrip.ts keepLink): strictly alternating, as an ARQ exchange: A sends message k+1 only
// once B's receipt for message k is in at A, or the exchange is known lost, or its bound has passed; and each core's
// report of each frame is kept, row by row, for the leg's gaps (MIL-STD-188-141B A.5.5.3.5.2) ----

/** Short exchange bounds for the fakes (roundtrip.ts KeepWaits). */
const QUICK = { receiptMs: 2_000, lostAtBMs: 400, receiptAirMs: 500 };

test('keepLink: A sends, B receipts each, and every frame is reported at both stations', async () => {
  const [a, b] = fakePair('QQ9AAA', 'QQ9BBB', { outState: 'sent' });
  const t0 = Date.now();
  const r = await keepLink(a, b, opts({ waitMs: 3_000 }), t0 + 900);
  expect(r.steps.filter((s) => !s.ok)).toEqual([]);
  expect(r.ok).toBe(true);
  const sends = r.steps.filter((s) => s.name.startsWith('A sends message '));
  const rcpts = r.steps.filter((s) => s.name.startsWith('B receipts message '));
  expect(sends.length).toBeGreaterThanOrEqual(3);
  expect(rcpts.length).toBe(sends.length);
  const backs = r.steps.filter((s) => s.name.startsWith('the receipt for message '));
  expect(backs.length).toBe(sends.length);
  expect(r.steps[r.steps.length - 1].name).toBe("every message of A's and every receipt of B's went out");
  const at = (st: 'A' | 'B', own: boolean) => r.frames.filter((f) => f.station === st && f.own === own).length;
  expect([at('A', true), at('A', false), at('B', false), at('B', true)]).toEqual(Array(4).fill(sends.length));
  expect(r.frames.map((f) => f.at_ms)).toEqual([...r.frames.map((f) => f.at_ms)].sort((x, y) => x - y));
});

test('keepLink reports a receipt rejected by the receiving core', async () => {
  const [a, b] = fakePair('QQ9AAA', 'QQ9BBB', { outState: 'sent', unmatched: true });
  const r = await keepLink(a, b, opts({ waitMs: 3_000 }), Date.now() + 300, { waits: QUICK });
  const error = r.steps.find((s) => s.name === 'the receipt for message 1 came in at A')!.error;
  expect(r.ok).toBe(false);
  expect(error).toContain('a receipt for no message of ours');
  expect(error).not.toContain('lost on the air');
});

test('keepLink: a receipt in a final state fails the run at once, naming it', async () => {
  const [a, b] = fakePair('QQ9AAA', 'QQ9BBB', { outState: 'sent', receiptState: 'failed', receiptErr: 'no channel' });
  const t0 = Date.now();
  const r = await keepLink(a, b, opts({ waitMs: CAP_MS }), t0 + 300);
  expect(Date.now() - t0).toBeLessThan(10_000);
  expect(r.ok).toBe(false);
  const bad = r.steps.find((s) => !s.ok)!;
  expect(bad.name).toBe("every message of A's and every receipt of B's went out");
  expect(bad.error).toContain('is failed');
});

// ---- keepLink through the screens, twice and more in a row (choice 6, 2026-12-01: the second message waited 60 s for
// COMPOSE's To field). The screens here behave as gale-web's do where a repeat depends on it: COMPOSE puts the cursor
// in To only when it opens (Compose.tsx, its mount effect) and keeps its screen after a send, its fields empty and
// the cursor where it was; opening the screen already showing does nothing (state/frame.ts 'open'); a screen change
// clears the help line's note; MSG-VIEW opens on the selected row and its title names that row's id; a question
// takes only y. The cores are fakePair's, behind the line API the screens call. ----

/** A kiosk over station s's core (s.api): COMPOSE, MSG-OUTBOX, MSG-INBOX and MSG-VIEW, driven by keys only. */
function kioskUI(s: Station, peerAddr: string, book?: BookAddr[]): StationUI & { log: string[] } {
  let screen = 'MAIN';
  let focus = '';
  const fields = ['to_station', 'subject', 'text'];
  let typed: Record<string, string> = {};
  let note: string | null = null;
  let question: { text: string; lines?: AskedLine[]; act: () => Promise<void> } | null = null;
  let sel = 0;
  let viewing: string | null = null;
  const log: string[] = [];
  const inRows = async () => (((await s.api.call('list', { dir: 'in', include_processed: 'Y', limit: '200' })).messages ?? []) as Row[])
    .filter((m) => !m.id.startsWith('CHAT-'));
  const open = (to: string) => {
    if (to === screen) return;  // state/frame.ts 'open': the same screen again opens nothing
    screen = to;
    note = null;
    if (to === 'MSG-COMPOSE') { focus = 'to_station'; typed = {}; }  // Compose.tsx: the cursor in To when it opens
  };
  return {
    kind: 'playwright',
    log,
    async evaluate<T>(expr: string): Promise<T> {
      if (expr === QUESTION_LINES_EXPR) return (question?.lines ?? []) as T;
      if (expr === HELP_TAG_EXPR) return (textIdOf(note) ?? null) as T;
      if (expr === COMPOSE_READY_EXPR) return (screen === 'MSG-COMPOSE' ? 'ready' : 'loading') as T;
      if (expr.includes('document.activeElement ===')) return (screen === 'MSG-COMPOSE' && expr.includes('f-to_station') && focus === 'to_station') as T;
      const rid = /data-id=\\"([^"\\]+)\\"/.exec(expr)?.[1];
      if (rid) {
        const rows = await inRows();
        const i = rows.findIndex((m) => m.id === rid);
        return (screen === 'MSG-INBOX' && i >= 0 && /screen-MSG-INBOX/.test(expr)
          ? { state: String(rows[i].core_state).toLowerCase(), selected: String(i === sel), receipted: 'false', text: rid } : null) as T;
      }
      if (expr.includes('screen-MSG-VIEW') && expr.includes(' h1')) return (screen === 'MSG-VIEW' && viewing ? words('view-title.from', { party: peerAddr, id: viewing }) : null) as T;
      const id = /data-testid=\\?"([^"\\]+)\\?"/.exec(expr)?.[1];
      const v: Record<string, string | null> = {
        // The frame's strip, as the kiosk draws it once its core is up (roundtrip.ts frameUp).
        station: s.name, 'st-core': words('strip.core-up'),
        'screen-id': screen, confirm: question?.text ?? null, 'help-line': note ?? `the ${screen} screen`,
        'view-from': screen === 'MSG-VIEW' ? peerAddr : null,
      };
      return (id && id in v ? v[id] : null) as T;
    },
    async key(k: string) {
      log.push(`${screen}:${k}`);
      if (question) {
        const q = question;
        question = null;
        if (k === 'y') await q.act();
        return;
      }
      if (k in FKEYS) return open(FKEYS[k]);
      if (screen === 'MSG-COMPOSE' && k === 'Tab') { focus = fields[Math.min(fields.indexOf(focus) + 1, fields.length - 1)]; return; }
      if (screen === 'MSG-COMPOSE' && k === SCREEN_KEYS['MSG-COMPOSE'].send.key) {
        // Compose.tsx: addresses of two services are refused on the help line, before any question
        const addr = book ? addressService(typed.to_station ?? '', book) : null;
        if (addr?.kind === 'mixed') { note = t('compose-say-mixed', { services: addr.services.join(', ') }); return; }
        question = { text: `Send to ${typed.to_station}? ${sendQuestion()}`, lines: sendLines((s as Peeks).peekId?.() ?? ''), act: async () => {
          const r = await s.api.call('compose_send', { to: typed.to_station ?? '', subj: typed.subject ?? '' });
          typed = {};  // Compose.tsx: the fields empty, the cursor left where it was
          note = r.ok ? words('compose-note-queued', { id: String(r.id), to: peerAddr }) : words('compose-say-not-sent', { why: String(r.error) });
        } };
        return;
      }
      if (screen === 'MSG-INBOX' && k === 'Home') { sel = 0; return; }
      if (screen === 'MSG-INBOX' && k === 'ArrowDown') { sel += 1; return; }
      if (screen === 'MSG-INBOX' && k === SCREEN_KEYS['MSG-INBOX'].read.key) {
        viewing = (await inRows())[sel]?.id ?? null;
        screen = 'MSG-VIEW';
        note = null;
        return;
      }
      if (screen === 'MSG-VIEW' && k === SCREEN_KEYS['MSG-VIEW'].gotItReceipt.key && viewing) {
        const id = viewing;
        question = { text: receiptQuestion(), act: async () => { await s.api.call('qsl', { id, send: 'Y' }); } };
      }
    },
    async type(t: string) {
      if (screen === 'MSG-COMPOSE' && focus) typed[focus] = (typed[focus] ?? '') + t;
    },
    async capture() { return []; },
  };
}

function kioskPair(): [Station, Station, ReturnType<typeof kioskUI>, ReturnType<typeof kioskUI>] {
  const [a, b] = fakePair('QQ9AAA', 'QQ9BBB', { outState: 'sent' });
  const ua = kioskUI(a, b.addr);
  const ub = kioskUI(b, a.addr);
  return [{ ...a, ui: ua }, { ...b, ui: ub }, ua, ub];
}

test('keepLink through the screens: a fresh COMPOSE for every message, and each receipt from its own MSG-VIEW', async () => {
  const [a, b, ua, ub] = kioskPair();
  const t0 = Date.now();
  const r = await keepLink(a, b, opts({ send: 'ui', receipt: 'ui', waitMs: 2_000 }), t0 + 2_500);
  expect(r.steps.filter((s) => !s.ok)).toEqual([]);
  const sends = r.steps.filter((s) => s.name.startsWith('A sends message '));
  expect(sends.length).toBeGreaterThanOrEqual(3);  // the screen path three times and more in a row
  const ids = sends.map((s) => /as (QQ9AAA-\d+)(;|$)/.exec(s.note ?? '')?.[1]);
  for (const s of sends) expect(s.note).toContain('the y question named service ARS, channel TEST1A and station ID');
  expect(new Set(ids).size).toBe(sends.length);  // every message its own id, none read off an earlier help line
  const rcpts = r.steps.filter((s) => s.name.startsWith('B receipts message '));
  expect(rcpts.length).toBe(sends.length);
  // each receipt answered its own message, from that message's MSG-VIEW
  for (const [i, s] of rcpts.entries()) expect(s.note).toContain(`${ids[i]} in; its receipt queued from MSG-VIEW (K, y)`);
  // A left COMPOSE after each send, so every message opened a fresh form
  expect(ua.log.filter((x) => x.startsWith('MSG-COMPOSE:') && x.endsWith(':' + screenDef('MSG-OUTBOX').fkey))).toHaveLength(sends.length);
  expect(ub.log.filter((x) => x === `MSG-VIEW:${SCREEN_KEYS['MSG-VIEW'].gotItReceipt.key}`)).toHaveLength(rcpts.length);
  expect(r.ok).toBe(true);
});

test('composeTo opens a fresh COMPOSE when one is left showing, and never takes an earlier id from the help line', async () => {
  const [a, b, ua] = kioskPair();
  const first = await composeTo(a, b, 'ONE', 'LINK TRAFFIC', 2_000);
  expect(first.id).toBe('QQ9AAA-1');
  expect(await screenIdOf(ua)).toBe('MSG-COMPOSE');  // the send leaves COMPOSE showing, its note naming QQ9AAA-1
  const second = await composeTo(a, b, 'TWO', 'LINK TRAFFIC', 2_000);
  expect(second.id).toBe('QQ9AAA-2');
});

test('a keepLink step that fails captures both stations', async () => {
  const [a, b] = kioskPair();
  const shots: string[] = [];
  for (const s of [a, b]) s.ui.capture = async (dir: string, name: string) => { shots.push(`${dir}/${name}`); return [`${dir}/${name}.txt`]; };
  b.api.call = async () => ({ ok: true, messages: [] });  // B's core never has the message in
  const o = opts({ send: 'ui', receipt: 'ui', waitMs: 800 });
  const r = await keepLink(a, b, o, Date.now() + 300, { waits: { receiptMs: 3_000, lostAtBMs: 1_500, receiptAirMs: 1_000 } });
  const bad = r.steps.find((s) => !s.ok)!;
  expect(bad.name).toBe('B receipts message 1');
  expect(bad.captures).toEqual([`${o.dir}/03-failed/A-playwright.txt`, `${o.dir}/03-failed/B-playwright.txt`]);
});

test("keepLink: A's next message waits until the one before has gone out, and the frames are read until the leg's r", async () => {
  const [a, b] = fakePair('QQ9AAA', 'QQ9BBB', { outState: 'queued' });
  const t0 = Date.now();
  // A's controller keys each message 700 ms after the core takes it: its row goes queued, then sent.
  const keyer = setInterval(async () => {
    for (const m of ((await a.api.call('list', { dir: 'out' })).messages as Record<string, unknown>[])) {
      m.at ??= Date.now();
      if (Date.now() - (m.at as number) >= 700) m.core_state = 'sent';
    }
  }, 50);
  let r: Awaited<ReturnType<typeof keepLink>>;
  const events: string[] = [];
  try {
    r = await keepLink(a, b, opts({ waitMs: 3_000 }), t0 + 1_000, {
      done: async () => { events.push('done'); },
      ended: async () => { events.push('ended?'); return Date.now() - t0 > 2_600; },
    });
  } finally {
    clearInterval(keyer);
  }
  expect(r.steps.filter((s) => !s.ok)).toEqual([]);
  const names = r.steps.map((s) => s.name).filter((n) => n.startsWith('A sends message') || n.startsWith("A's message"));
  // each send, then its going out, then the next send: never two sends with none gone out between
  for (let i = 0; i < names.length; i += 2) {
    expect(names[i]).toBe(`A sends message ${i / 2 + 1} to B`);
    expect(names[i + 1]).toBe(`A's message ${i / 2 + 1} went out`);
  }
  expect(r.steps.find((s) => s.name === "A's message 1 went out")!.ms).toBeGreaterThanOrEqual(500);
  expect(events[0]).toBe('done');
  expect(events.length).toBeGreaterThan(2);  // the cores read on until the leg said r
  expect(Date.now() - t0).toBeGreaterThanOrEqual(2_600);
});

test('keepLink: a message lost on the air is a FAIL, and B still receipts every later one', async () => {
  const [a, b] = fakePair('QQ9AAA', 'QQ9BBB', { outState: 'sent' });
  const ids: string[] = [];
  type Call = (cmd: string, args?: Record<string, string>) => Promise<Reply>;
  const send = a.api.call.bind(a.api) as Call;
  a.api.call = (async (cmd: string, args?: Record<string, string>) => {
    const r = await send(cmd, args);
    if (cmd === 'compose_send' && r.ok) ids.push(String(r.id));
    return r;
  }) as Station['api']['call'];
  const list = b.api.call.bind(b.api) as Call;
  b.api.call = (async (cmd: string, args?: Record<string, string>) => {
    const r = await list(cmd, args);
    // B never hears A's second message
    if (cmd === 'list' && args?.dir === 'in') return { ...r, messages: (r.messages as { id: string }[]).filter((m) => m.id !== ids[1]) };
    return r;
  }) as Station['api']['call'];
  const t0 = Date.now();
  const r = await keepLink(a, b, opts({ waitMs: 3_000 }), t0 + 1_200, { waits: QUICK });
  expect(r.ok).toBe(false);
  const rc = r.steps.filter((s) => s.name.startsWith('B receipts message '));
  expect(rc.length).toBeGreaterThanOrEqual(3);
  expect(rc.map((s) => s.ok)).toEqual(rc.map((s) => s.name !== 'B receipts message 2'));
  expect(rc.find((s) => !s.ok)!.error).toContain(`QQ9BBB: ${ids[1]} never came in: ${ids[1]} not in at QQ9BBB 400 ms after it went out: lost on the air`);
  // A gave up on the lost one at its bound (lostAtBMs), not at the step's cap, and went on
  const back2 = r.steps.find((s) => s.name === 'the receipt for message 2 came in at A')!;
  expect(back2.ok).toBe(false);
  expect(back2.error).toContain('QQ9AAA sends the next');
  expect(back2.ms).toBeLessThan(1_500);
  expect(r.steps.filter((s) => s.name.startsWith('A sends message ')).length).toBe(rc.length);
});

test('keepLink alternates: A sends message k+1 only once the receipt for message k is in at A', async () => {
  const [a, b] = fakePair('QQ9AAA', 'QQ9BBB', { outState: 'sent' });
  type Call = (cmd: string, args?: Record<string, string>) => Promise<Reply>;
  const log: [string, number][] = [];
  const callA = a.api.call.bind(a.api) as Call;
  a.api.call = (async (cmd: string, args?: Record<string, string>) => {
    const r = await callA(cmd, args);
    if (cmd === 'compose_send') log.push([`send ${String(r.id)}`, Date.now()]);
    return r;
  }) as Station['api']['call'];
  const callB = b.api.call.bind(b.api) as Call;
  b.api.call = (async (cmd: string, args?: Record<string, string>) => {
    if (cmd === 'qsl') await new Promise((x) => setTimeout(x, 600));  // B's operator takes 0.6 s over each receipt
    const r = await callB(cmd, args);
    if (cmd === 'qsl') log.push([`receipt ${String(args?.id)}`, Date.now()]);
    return r;
  }) as Station['api']['call'];
  const r = await keepLink(a, b, opts({ waitMs: 3_000 }), Date.now() + 1_500, { waits: QUICK });
  expect(r.steps.filter((s) => !s.ok)).toEqual([]);
  expect(log.length).toBeGreaterThanOrEqual(4);
  // send, receipt, send, receipt ...: never two sends with no receipt between
  expect(log.map(([w]) => w.split(' ')[0])).toEqual(log.map((_, i) => (i % 2 ? 'receipt' : 'send')));
  for (let i = 1; i < log.length; i += 2) expect(log[i][0]).toBe(`receipt ${log[i - 1][0].slice(5)}`);
  const names = r.steps.map((s) => s.name);
  for (let k = 1; names.includes(`A sends message ${k + 1} to B`); k++) {
    expect(names.indexOf(`the receipt for message ${k} came in at A`)).toBeLessThan(names.indexOf(`A sends message ${k + 1} to B`));
  }
});

test('keepLink reads every row every time: a failed receipt row is noted, and every later frame is still reported', async () => {
  const [a, b] = fakePair('QQ9AAA', 'QQ9BBB', { outState: 'sent' });
  type Call = (cmd: string, args?: Record<string, string>) => Promise<Reply>;
  const callB = b.api.call.bind(b.api) as Call;
  let first = '';
  b.api.call = (async (cmd: string, args?: Record<string, string>) => {
    const r = await callB(cmd, args);
    if (cmd === 'qsl' && !first) first = String(r.out_id);
    if (cmd === 'list' && args?.dir === 'out') {
      return { ...r, messages: (r.messages as { id: string }[]).map((m) => (m.id === first ? { ...m, core_state: 'failed' } : m)) };
    }
    return r;
  }) as Station['api']['call'];
  const t0 = Date.now();
  const r = await keepLink(a, b, opts({ waitMs: 3_000 }), t0 + 2_500, { waits: QUICK, ended: async () => Date.now() - t0 > 3_500 });
  const sends = r.steps.filter((s) => s.name.startsWith('A sends message ')).length;
  expect(sends).toBeGreaterThanOrEqual(3);
  const at = (st: 'A' | 'B', own: boolean) => r.frames.filter((f) => f.station === st && f.own === own).length;
  // every message out and in, and every receipt back at A; at B every receipt out but the failed one
  expect([at('A', true), at('A', false), at('B', false), at('B', true)]).toEqual([sends, sends, sends, sends - 1]);
  // the frames run on past the traffic until the leg's r (ended)
  expect(Math.max(...r.frames.map((f) => f.at_ms))).toBeGreaterThan(t0);
  const bad = r.steps.find((s) => !s.ok)!;
  expect(bad.name).toBe("every message of A's and every receipt of B's went out");
  expect(bad.error).toContain(`QQ9BBB: ${first} is failed`);
});

// ---- 6c, a message by ARQ on the link (roundtrip.ts arqTrip): kiosks whose MSG-VIEW reads the message once, on opening,
// as View.tsx does, with its EVENTS from the core; the core notes "goes with ARQ" at the send and the confirm later. ----

interface ArqCore { name: string; out: Map<string, Row & { events: string[] }>; in: Map<string, Row> }

function arqPair(o: { plainReceipt?: boolean; staleReceipt?: boolean; inboxAfterMs?: number; deliverAfterMs?: number | null; receiptAfterMs?: number; outState?: string; garble?: (t: string) => string } = {}): [Station, Station, Record<string, string>] {
  const cores: Record<string, ArqCore> = {};
  const typedText: Record<string, string> = {};
  for (const n of ['QQ9AAA', 'QQ9BBB']) cores[n] = { name: n, out: new Map(), in: new Map() };
  let seq = 0;
  const deliver = (c: ArqCore, id: string, delay = o.deliverAfterMs) => {
    c.out.get(id)!.events.push(ARQ_GOES);
    if (delay !== null) setTimeout(() => { const m = c.out.get(id)!; m.events.push(ARQ_CONFIRMED); m.core_state = 'sent'; }, delay ?? 300);
  };
  const station = (me: string, peer: string): Station => {
    const c = cores[me];
    const p = cores[peer];
    let screen = 'MAIN';
    let focus = '';
    let typed: Record<string, string> = {};
    let note: string | null = null;
    let question: { text: string; lines?: AskedLine[]; act: () => void } | null = null;
    let sel = 0;
    let viewing: { id: string; dir: 'in' | 'out'; events: string[] } | null = null;
    let tab = 0;
    const rows = (scr: string) => [...(scr === 'MSG-OUTBOX' ? c.out : c.in).values()];
    const ui: StationUI = {
      kind: 'playwright',
      async evaluate<T>(expr: string): Promise<T> {
        if (expr === QUESTION_LINES_EXPR) return (question?.lines ?? []) as T;
        if (expr === COMPOSE_READY_EXPR) return (screen === 'MSG-COMPOSE' ? 'ready' : 'loading') as T;
        if (expr.includes('document.activeElement ===')) return (screen === 'MSG-COMPOSE' && focus === 'to_station') as T;
        const rid = /data-id=\\"([^"\\]+)\\"/.exec(expr)?.[1];
        if (rid) {
          const on = /screen-(MSG-[A-Z]+)/.exec(expr)?.[1] ?? '';
          const list = rows(on);
          const i = list.findIndex((m) => m.id === rid);
          return (on === screen && i >= 0 ? { state: String(list[i].core_state).toLowerCase(), selected: String(i === sel),
            receipted: String(list[i].receipted === true), text: rid } : null) as T;
        }
        if (expr.includes('screen-MSG-VIEW') && expr.includes(' h1')) return (screen === 'MSG-VIEW' && viewing ? words(viewing.dir === 'in' ? 'view-title.from' : 'view-title.to', { party: peer, id: viewing.id }) : null) as T;
        if (expr.includes('dataset.tab')) return (screen === 'MSG-VIEW' ? ['TEXT', 'DECODED', 'EVENTS', 'PROPS'][tab] : null) as T;
        const id = /data-testid=\\?"([^"\\]+)\\?"/.exec(expr)?.[1];
        const v: Record<string, string | null> = {
          station: me, 'st-core': words('strip.core-up'), 'screen-id': screen, confirm: question?.text ?? null, 'help-line': note ?? `the ${screen} screen`,
          'view-from': screen === 'MSG-VIEW' ? peer : null,
          'view-pane': screen === 'MSG-VIEW' && viewing && tab === 2 ? viewing.events.map((e) => `00:00:00  ${e}`).join('\n') || 'no events'
            : screen === 'MSG-VIEW' && viewing && tab === 0 ? `HEADER\n${(o.garble ?? ((t: string) => t))(typedText[viewing.id] ?? '').replace(/(.{60})/g, '$1\n')}` : null,
        };
        return (id && id in v ? v[id] : null) as T;
      },
      async key(k: string) {
        if (question) { const q = question; question = null; if (k === 'y') q.act(); return; }
        if (k in FKEYS) { if (FKEYS[k] !== screen) { screen = FKEYS[k]; note = null; sel = -1; if (screen === 'MSG-COMPOSE') { focus = 'to_station'; typed = {}; } } return; }
        if (screen === 'MSG-COMPOSE' && k === 'Tab') { focus = focus === 'to_station' ? 'subject' : 'text'; return; }
        if (screen === 'MSG-COMPOSE' && k === SCREEN_KEYS['MSG-COMPOSE'].send.key) {
          question = { text: `Send? ${sendQuestion()}`, lines: sendLines(`${me}-${seq + 1}`), act: () => {
            const id = `${me}-${++seq}`;
            typedText[id] = typed.text ?? '';
            c.out.set(id, { id, core_state: o.outState ?? 'queued', receipted: false, events: [] });
            const receive = () => p.in.set(id, { id, core_state: 'received', receipt_id: '' });
            if (o.inboxAfterMs) setTimeout(receive, o.inboxAfterMs);
            else receive();
            deliver(c, id);
            typed = {};
            note = words('compose-note-queued', { id, to: peer });
          } };
          return;
        }
        if (k === 'Home') { sel = 0; return; }
        if (k === 'ArrowDown') { sel += 1; return; }
        if ((screen === 'MSG-INBOX' || screen === 'MSG-OUTBOX') && k === 'Enter') {
          const m = rows(screen)[sel];
          if (!m) return;
          const dir = screen === 'MSG-OUTBOX' ? 'out' : 'in';
          viewing = { id: m.id, dir, events: [...((m as { events?: string[] }).events ?? [])] };  // read once, on opening
          if (o.staleReceipt && dir === 'out' && m.core_state === 'delivered') {
            c.out.get(m.id)!.events.push(ARQ_CONFIRMED); // arrives after the view snapshot
          }
          screen = 'MSG-VIEW';
          tab = 0;
          return;
        }
        if (screen === 'MSG-VIEW' && k === SCREEN_KEYS['MSG-VIEW'].nextTab.key) { tab = (tab + 1) % 4; return; }
        if (screen === 'MSG-VIEW' && k === 'K' && viewing?.dir === 'in') {
          const id = viewing.id;
          question = { text: receiptQuestion(), act: () => {
            const out = `${me}-${++seq}`;
            c.out.set(out, { id: out, core_state: 'queued', receipted: false, events: [] });
            c.in.get(id)!.receipt_id = out;
            if (o.plainReceipt) c.out.get(out)!.core_state = 'sent';
            else if (o.staleReceipt) {
              c.out.get(out)!.core_state = 'delivered';
            } else deliver(c, out, o.receiptAfterMs);
            Object.assign(p.out.get(id)!, { receipted: true });
          } };
        }
      },
      async type(t: string) { if (screen === 'MSG-COMPOSE' && focus) typed[focus] = (typed[focus] ?? '') + t; },
      async capture() { return []; },
    };
    return {
      name: me, addr: me, ui,
      api: {
        async call(cmd: string, args: Record<string, string> = {}): Promise<Reply> {
          if (cmd === 'list') return { ok: true, messages: [...(args.dir === 'in' ? c.in : c.out).values()] };
          const lists = standLists(cmd);
          if (lists) return lists;
          if (cmd === 'get') return { ok: true, messages: [c.out.get(args.id) ?? c.in.get(args.id)].filter(Boolean).map((m) => ({ ...m, service: 'ars' })) };
          return { ok: true };
        },
      } as Station['api'],
    };
  };
  return [station('QQ9AAA', 'QQ9BBB'), station('QQ9BBB', 'QQ9AAA'), typedText];
}

test('6c: late CAS setup leaves the first 1200S burst time for a selective retry', async () => {
  const [a, b] = arqPair({ inboxAfterMs: 3_500 });
  const r = await arqTrip(a, b, opts({ send: 'ui', receipt: 'ui', waitMs: 2_500, arqAirFactor: 1, arqSetupMs: 2_500 }));
  expect(r.steps.filter((s) => !s.ok)).toEqual([]);
});

test('6c: a 75S transfer can reach the inbox after the ordinary wait', async () => {
  const [a, b] = arqPair({ inboxAfterMs: 1_500 });
  const r = await arqTrip(a, b, opts({ send: 'ui', receipt: 'ui', waitMs: 500, arqAirFactor: 8 }));
  expect(r.steps.filter((s) => !s.ok)).toEqual([]);
});

test('6c: a message and its receipt by ARQ, each read from MSG-VIEW\'s EVENTS, opened again until the confirm shows', async () => {
  const [a, b, typed] = arqPair({ deliverAfterMs: 400 });
  const r = await arqTrip(a, b, opts({ send: 'ui', receipt: 'ui', waitMs: 4_000 }));
  expect(r.steps.filter((s) => !s.ok)).toEqual([]);
  expect(r.steps.map((s) => s.name)).toEqual([...ARQ_STEPS]);
  // at least 3 data frames of 200 bytes: the text alone is over 400 characters
  expect(ARQ_REMARKS.length).toBeGreaterThan(400);
  expect(typed[r.id!]).toBe(ARQ_REMARKS);
  expect(r.steps.find((s) => s.name === "A's MSG-VIEW: ARQ confirmed the link transfer")!.note).toBe(`EVENTS: "${ARQ_CONFIRMED}"`);
  expect(r.steps.find((s) => s.name === "B's MSG-VIEW: ARQ confirmed the receipt's link transfer")!.note).toBe(`EVENTS: "${ARQ_CONFIRMED}", after "${ARQ_GOES}"`);
});

test('6c: both confirmations can arrive after the ordinary wait, inside the observation timeout', async () => {
  const [a, b] = arqPair({ deliverAfterMs: 2_000, receiptAfterMs: 5_000 });
  const r = await arqTrip(a, b, opts({ send: 'ui', receipt: 'ui', waitMs: 500, arqMessageObserveMs: 5_000, arqReceiptObserveMs: 5_000 }));
  expect(r.steps.filter((s) => !s.ok)).toEqual([]);
});

test('6c: a delivered row with stale EVENTS still needs the visible confirmation', async () => {
  const [a, b] = arqPair({ staleReceipt: true, deliverAfterMs: 0 });
  const r = await arqTrip(a, b, opts({ send: 'ui', receipt: 'ui', waitMs: 4_000 }));
  expect(r.steps.filter((s) => !s.ok)).toEqual([]);
});

test('6c: a local receipt without ARQ events fails the screen proof without inferring the air route', async () => {
  const [a, b] = arqPair({ plainReceipt: true });
  const r = await arqTrip(a, b, opts({ send: 'ui', receipt: 'ui', waitMs: 4_000, arqAirFactor: 2 }));
  const bad = r.steps.find((s) => !s.ok)!;
  expect(bad.name).toBe("B's MSG-VIEW: ARQ confirmed the receipt's link transfer");
  expect(bad.error).toContain('Core reports Sent');
  expect(bad.error).not.toContain('sent without ARQ');
});

test('6c: a text that reaches B out of order fails on B\'s TEXT, before A waits for the confirm', async () => {
  const [a, b] = arqPair({ garble: (t) => t.slice(200, 400) + t.slice(0, 200) + t.slice(400) });
  const r = await arqTrip(a, b, opts({ send: 'ui', receipt: 'ui', waitMs: 2_000 }));
  const bad = r.steps.find((s) => !s.ok)!;
  expect(bad.name).toBe("B's MSG-VIEW: the text whole and in order");
  expect(bad.error).toContain('does not hold the text as sent');
});

test('6c: no confirm from the node ends in an observation timeout on its own step with the request state, and nothing after it runs', async () => {
  const [a, b] = arqPair({ deliverAfterMs: null });
  const r = await arqTrip(a, b, opts({ send: 'ui', receipt: 'ui', waitMs: 2_000 }));
  const bad = r.steps.find((s) => !s.ok)!;
  expect(bad.name).toBe("A's MSG-VIEW: ARQ confirmed the link transfer");
  expect(bad.error).toContain(`shows "${ARQ_CONFIRMED}": observation timeout after 2000 ms (runner policy, not protocol); last request state: `);
  expect(r.steps.length).toBe(ARQ_STEPS.indexOf("A's MSG-VIEW: ARQ confirmed the link transfer") + 1);
});

test('6c: an out row in a final state fails the ARQ wait at once, not at its cap', async () => {
  const [a, b] = arqPair({ deliverAfterMs: null, outState: 'failed' });
  const t0 = Date.now();
  const r = await arqTrip(a, b, opts({ send: 'ui', receipt: 'ui', waitMs: 20_000 }));
  const bad = r.steps.find((s) => !s.ok)!;
  expect(bad.name).toBe("A's MSG-VIEW: it goes with ARQ");
  expect(bad.error).toContain('is failed');
  expect(Date.now() - t0).toBeLessThan(10_000);
});

test('isViewOf takes the loaded titles and not the placeholder drawn before the message loads', () => {
  const id = '4711';
  expect(isViewOf(words('view-title.from', { party: 'PEER', id }), id)).toBe(true);
  expect(isViewOf(words('view-title.to', { party: 'PEER', id }), id)).toBe(true);
  expect(isViewOf(words('view-title.open', { id }), id)).toBe(false);
  expect(isViewOf(words('view-title.from', { party: 'PEER', id: '4712' }), id)).toBe(false);
  expect(isViewOf(null, id)).toBe(false);
});

// ---- the y question names the service, the channel and the station ID (ROADMAP stage 1), each read by tag and slot
// value against the core's API. The lines are gale-web's own (summaryLines, tagged as ConfirmPanel tags them); the
// core is a table. Channel labels only, never a frequency. ----

/** A core with one message of `service`, the channels and services_list rows given. */
function namesCore(service: string, stationId: boolean): Station {
  const chans = STAND_CHANNELS;
  const rows = STAND_SERVICES.map((r) => (r.service === service ? { ...r, station_id: stationId } : r));
  return {
    name: 'QQ9AAA', addr: 'QQ9AAA', ui: fakeUI('QQ9AAA'),
    api: { async call(cmd: string, args: Record<string, string> = {}): Promise<Reply> {
      if (cmd === 'get') return { ok: true, messages: [{ id: args.id, service }] };
      if (cmd === 'channels_list') return { ok: true, channels: chans };
      if (cmd === 'services_list') return { ok: true, services: rows };
      return { ok: true };
    } } as Station['api'],
  };
}

test('the y question: its key line reads back as its slots, by the sheet entry', () => {
  const [keys] = drawn({ msg_id: 'QQ9AAA-1', service: 'ars', channel: 'TEST1A', id: true });
  expect(keys.tag).toBe('confirm.keys-line');
  expect(slotsOf('confirm.keys-line', keys.text)).toEqual({ msg: 'QQ9AAA-1', service: 'ARS', channel: 'TEST1A' });
  expect(slotsOf('confirm.keys-line', 'some other words')).toBeNull();
  expect(QUESTION_LINES_EXPR).toContain('data-testid=\\"confirm-line\\"');
});

test('the y question names the service, the channel and the station ID the core gives, in each service', async () => {
  for (const [service, channel, sid] of [['ars', 'TEST1A', true], ['amars', 'TESTM1', false], ['afmars', 'TESTF1', false]] as const) {
    const a = namesCore(service, sid);
    const note = await questionNames(a, 'QQ9AAA-1', drawn({ msg_id: 'QQ9AAA-1', service, channel, id: sid }));
    expect(note).toBe(`the y question named service ${service.toUpperCase()}, channel ${channel} and station ID ` +
      `${words(sid ? 'confirm.id-goes' : 'confirm.id-none')}, as the core's get, channels_list and services_list give them`);
  }
});

test('the y question fails on a service, a channel or a station ID the core does not give, or a line missing', async () => {
  const a = namesCore('ars', true);
  const ok = { msg_id: 'QQ9AAA-1', service: 'ars', channel: 'TEST1A', id: true };
  const fails = async (asked: AskedLine[], why: string) => { await expect(questionNames(a, 'QQ9AAA-1', asked)).rejects.toThrow(why); };
  await fails(drawn({ ...ok, service: 'amars' }), 'names service AMARS, and the core has QQ9AAA-1 in ARS');
  await fails(drawn({ ...ok, channel: 'TESTM1' }), 'a AMARS channel, for a ARS message');
  await fails(drawn({ ...ok, channel: 'NOWHERE' }), "which the core's channels_list does not hold");
  await fails(drawn({ ...ok, id: false }), 'station ID line is not');
  await fails(drawn({ ...ok, id: undefined }), 'station ID line is not');
  await fails(drawn({ ...ok, msg_id: 'QQ9AAA-9' }), 'keys QQ9AAA-9, and the message queued is QQ9AAA-1');
  await fails(drawn(ok).slice(1), 'has 0 key lines');
  await fails(drawn(ok).slice(0, 1), 'station ID line is not');
});

// ---- a send that would cross services is refused on the kiosk, before any question and before anything is queued:
// COMPOSE's check is gale-web's own (compose/service.ts addressService), over a book of test service addresses, made up.

const CROSSING_BOOK: BookAddr[] = [
  { name: 'QQ9BBB', call: 'QQ9BBB', ri: '', ale: '', service: 'ars' },
  { name: 'QQMBBB', call: 'QQMBBB', ri: '', ale: '', service: 'amars' },
  { name: 'QQFBBB', call: 'QQFBBB', ri: '', ale: '', service: 'afmars' },
];

test('crossing: a To line naming two services is refused on COMPOSE, with no question and nothing queued', async () => {
  const [a, b] = fakePair('QQ9AAA', 'QQ9BBB', { outState: 'sent' });
  const ua = kioskUI(a, b.addr, CROSSING_BOOK);
  const at = { ...a, ui: ua };
  const note = await crossingRefused(at, 'QQ9BBB QQFBBB', 2_000);
  expect(note).toContain('refused on COMPOSE before any question (compose-say-mixed: ');
  expect(note).toContain(`no question within ${CROSSING_HOLD_MS} ms; the core's out rows unchanged`);
  expect(ua.log.filter((k) => k === 'MSG-COMPOSE:y')).toEqual([]);
  expect(((await a.api.call('list', { dir: 'out' })).messages as unknown[]).length).toBe(0);
  // one service in To goes on to its question as before
  expect((await composeTo(at, b, 'ONE', 'LINK TRAFFIC', 2_000)).id).toBe('QQ9AAA-1');
});

test('crossing: a question for a To line of two services fails the step, and so does a message queued', async () => {
  const [a, b] = fakePair('QQ9AAA', 'QQ9BBB', { outState: 'sent' });
  // a COMPOSE that does not check the services asks as for any send
  await expect(crossingRefused({ ...a, ui: kioskUI(a, b.addr) }, 'QQ9BBB QQMBBB', 1_000)).rejects.toThrow("a send to two services' addresses drew a question");
  // the screen refuses, and the core queues a message all the same
  type Call = (cmd: string, args?: Record<string, string>) => Promise<Reply>;
  const call = a.api.call.bind(a.api) as Call;
  let n = 0;
  a.api.call = (async (cmd: string, args?: Record<string, string>) => {
    if (cmd === 'list' && n++ > 0) return { ok: true, messages: [{ id: 'QQ9AAA-9', core_state: 'queued' }] };
    return call(cmd, args);
  }) as Station['api']['call'];
  await expect(crossingRefused({ ...a, ui: kioskUI(a, b.addr, CROSSING_BOOK) }, 'QQ9BBB QQMBBB', 1_000)).rejects.toThrow('and the core queued QQ9AAA-9');
});
