// Services on every send path (station design v1.9, HARD RULE: "no automated route between
// MARS and HFN. The kiosk has no forward action; nothing gateways or auto-copies traffic either
// way. Each send path gets a test that a cross-world item is refused."), on a real Confirmer and
// the stub core, whose practice tables (core/stub-services.json) name the services. Then the
// names check, the trim, LISTEN ONLY and the services on the status line, the reference log
// beside COMPOSE, labels, and the engineering readouts. Every call, label and name is made up.
import { t as expectedSheetText } from '../sheet';
import { withYes } from '../core/yes';
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join, relative } from 'node:path';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { App } from '../App';
import { makeApi } from '../core/api';
import { StubCore, StubTransport } from '../core/stub';
import type { CoreReply, CoreRequest } from '../core/types';
import { Confirmer, waitingKey, type ConfirmSpec } from '../confirm/controller';
import { listenOnlyWhy, stationServices } from '../core/services';
import { askQslReceipt, askRelease, askRequeue, askRetransmit, type Ask } from './msg/acts';
import { openReply } from './msg/reply';
import { askResend, askResendAll, type ResendRow } from './resends/acts';
import { askBbsSave, askRoutingOn } from './bbs/acts';
import { routedFor, routedText } from './msg/routed';
import { entryOf } from './settings/Book';
import { draftOf as bbsDraftOf } from './bbs/fields';
import { askSubmit, type FormField as FormDef } from './forms/gates';
import { askTrim } from './radio/trim';
import { referenceLog } from './compose/reference';
import { servicesOf } from '../core/services';
import { engineeringOn } from './radio/engineering';
import type { FrameState } from '../state/frame';
import { t as sheetT } from '../sheet';
import { openMore } from './compose/test-more';

// Words in the profile in force, as a pattern part.
const esc = (s: string): string => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');

afterEach(() => {
  cleanup();
});

function rig(world: 'mars' | 'amateur' | 'both' = 'mars') {
  const core = new StubCore();
  core.radio.worked = new Set(world === 'both' ? ['mars', 'amateur'] : [world]);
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
  /** Every reply to `cmd` gets `service` on each row of `key`. */
  const tag = (cmd: string, key: string, w: string) => {
    const h = core.handle.bind(core);
    core.handle = (req: CoreRequest): CoreReply => {
      const r = h(req);
      if (req.cmd === cmd && Array.isArray(r[key])) r[key] = (r[key] as Record<string, unknown>[]).map((x) => ({ ...x, service: w, world: w }));
      return r;
    };
  };
  return { core, api, c, ask, asked, notes, calls, tag };
}
const noop = () => undefined;
const IN = { id: 'AAM493-7', from: 'AAM493', to: 'AAM491' };
const serviceOff = (what: string, name: string) => sheetT('services.refuse-off', { what, name });
const serviceOffPattern = (name: string) => new RegExp(esc(serviceOff('\u0000', name)).replace('\u0000', '.+'));
const sentRefusal = (why: string) => sheetT('confirm.refused', { refused: sheetT('ask.refused-not-sent'), why });

async function queued(r: ReturnType<typeof rig>, state = 'held'): Promise<string> {
  // Written while its service was worked; the station may work another one by the time it is asked.
  const was = r.core.radio.worked;
  r.core.radio.worked = new Set(['mars', 'amateur']);
  const q = await withYes(() => r.api.compose_send({ template: 'GENADMIN_SIMPLE', service: 'mars', routing: 'AAM492', to: 'AAM492', subj: 'S', remarks: 'T' }));
  r.core.radio.worked = was;
  const row = r.core.outbox.find((m) => m.id === String(q.id))!;
  row.core_state = state;
  return row.id;
}

interface Path {
  name: string;
  /** The call that must never be made. */
  call: string;
  /** Run the path on an item of `item` world, the station being `station`. */
  run: (r: ReturnType<typeof rig>, item: 'mars' | 'amateur') => Promise<void>;
}

const PATHS: Path[] = [
  { name: 'MSG-VIEW / INBOX K: QSL with the receipt', call: 'qsl', run: async (r, w) => askQslReceipt(r.ask, r.api, { ...IN, service: w }, noop) },
  {
    name: 'MSG-VIEW T: send it again (retransmit)', call: 'retransmit',
    run: async (r, w) => askRetransmit(r.ask, r.api, { ...IN, service: w }, { to: 'AAM492', de: '', ale: '', key: '', compress: false, lines: '' }, noop),
  },
  { name: 'OUTBOX l: release', call: 'release', run: async (r, w) => askRelease(r.ask, r.api, { id: await queued(r), to: 'AAM492', service: w }, noop) },
  { name: 'OUTBOX R: requeue', call: 'requeue', run: async (r, w) => askRequeue(r.ask, r.api, { id: await queued(r, 'cancelled'), to: 'AAM492', service: w }, noop) },
  {
    name: 'RESENDS s: one request', call: 'parts_queue_send',
    run: async (r, w) => {
      const row = ((await r.api.parts_queue(1000)).rows as ResendRow[]).find((x) => x.request === 'AAM492-41')!;
      askResend(r.ask, r.api, row, { when: 'NOW', net: '' }, noop, () => ({ service: w, text: w }));
    },
  },
  {
    name: 'RESENDS A: every request', call: 'parts_queue_send',
    run: async (r, w) => {
      askResendAll(r.ask, r.api, { when: 'NOW', net: '' }, noop, () => ({ service: w, text: w }));
    },
  },
  {
    name: 'FORMS: a form that queues traffic (CARD_SEND)', call: 'form_submit',
    run: async (r, w) => {
      const fields = ((await r.api.form_get({ form: 'CARD_SEND' })).fields ?? []) as FormDef[];
      askSubmit(r.ask, r.api, { form: 'CARD_SEND', title: 'Send your card', origin: 'built in', fields, values: { to: 'AAM492' }, fixed: {}, service: w, refuse: noop, after: noop });
    },
  },
];

describe('every send path refuses an item of a service the station does not work now (HARD RULE)', () => {
  for (const p of PATHS) {
    it(`${p.name}: an item of a service turned off is refused before any question; nothing is sent`, async () => {
      const r = rig('mars');
      await p.run(r, 'amateur');
      await r.asked();
      expect(r.c.open).toBeNull();
      expect(r.notes.at(-1)).toMatch(serviceOffPattern('Amateur'));
      expect(r.calls(p.call).filter((x) => p.call !== 'qsl' || x.send === 'Y')).toEqual([]);
    });
    it(`${p.name}: either way round`, async () => {
      const r = rig('amateur');
      await p.run(r, 'mars');
      await r.asked();
      expect(r.c.open).toBeNull();
      expect(r.notes.at(-1)).toMatch(serviceOffPattern('MARS'));
      expect(r.calls(p.call)).toEqual([]);
    });
    it(`${p.name}: an item that names no service is refused, never read as a default`, async () => {
      const r = rig('both');
      await p.run(r, '' as never);
      await r.asked();
      expect(r.c.open).toBeNull();
      expect(r.calls(p.call).filter((x) => p.call !== 'qsl' || x.send === 'Y')).toEqual([]);
    });
  }
  it('the same world asks as before (the control case)', async () => {
    const r = rig('mars');
    askQslReceipt(r.ask, r.api, { ...IN, service: 'mars' }, noop);
    await r.asked();
    expect(r.c.open?.spec.title).toMatch(/QSL/);
  });
  it('after the y: the station no longer works the service of what was asked, so nothing is keyed; the message stays written', async () => {
    const r = rig('mars');
    askRetransmit(r.ask, r.api, { ...IN, service: 'mars' }, { to: 'AAM492', de: '', ale: '', key: '', compress: false, lines: '' }, noop);
    await r.asked();
    const q = r.c.open!;
    expect(q).not.toBeNull();
    r.core.radio.worked = new Set(['amateur']);
    await r.c.yes(q);
    expect(r.notes.at(-1)).toMatch(new RegExp(`^${esc(sentRefusal(serviceOff(IN.id, 'MARS')))}; \\S+ ${esc(waitingKey())}`));
    expect(r.calls('key_confirm')).toEqual([]);
  });
  it("BBS: routing ON and machine mode ON ask where a worked service's table lists the mode, and say the y is a standing grant for it", async () => {
    const r = rig('both');
    askRoutingOn(r.ask, r.api, noop);
    await r.asked();
    const q = r.c.open!;
    expect(q.lines[0]).toBe(sheetT('services.standing-line', { names: "MARS", mode: "routing" }));
    r.c.no();
    const held = bbsDraftOf(await r.api.bbs_get());
    askBbsSave(r.ask, r.api, held, { ...held, machine_mode: true }, noop, (x) => r.notes.push(x));
    await r.asked();
    expect(r.c.open!.lines[0]).toBe(sheetT('services.standing-line', { names: 'MARS', mode: sheetT('bbs-acts.mm-standing') }));
  });
  it('BBS: auto-QSL turned on is the traffic gate with the standing grant; its bbs_set is held to the y', async () => {
    const r = rig('mars');
    const held = bbsDraftOf(await r.api.bbs_get());
    askBbsSave(r.ask, r.api, { ...held, ack: 'off' }, { ...held, ack: 'auto' }, noop, (x) => r.notes.push(x));
    await r.asked();
    const q = r.c.open!;
    expect(q.spec.gate).toBe('traffic');
    expect(q.lines[0]).toBe(sheetT('services.standing-line', { names: 'MARS', mode: sheetT('mode.auto_qsl') }));
    expect((await r.api.bbs_set({ ack: 'auto' })).no_yes).toBe(true);
  });
  it("BBS: routing ON, a routing run, machine mode ON and auto-QSL are refused where no worked service's table lists the mode", async () => {
    for (const how of ['no automatic modes'] as const) {
      const r = rig('amateur');
      askRoutingOn(r.ask, r.api, noop);
      await r.asked();
      expect(r.c.open, how).toBeNull();
      expect(r.notes.at(-1), how).toBe(sheetT('confirm.refused', {
        refused: sheetT('bbs-acts.ron-refused'),
        why: sheetT('services.refuse-no-mode', { what: sheetT('bbs-acts.ron-service'), mode: sheetT('mode.routing') }),
      }));
      const held = bbsDraftOf(await r.api.bbs_get());
      askBbsSave(r.ask, r.api, held, { ...held, machine_mode: true }, noop, (x) => r.notes.push(x));
      await r.asked();
      expect(r.c.open, how).toBeNull();
      expect(r.notes.at(-1), how).toBe(sheetT('confirm.refused', {
        refused: sheetT('bbs-acts.mm-refused'),
        why: sheetT('services.refuse-no-mode', { what: sheetT('bbs-acts.mm-service'), mode: sheetT('mode.machine') }),
      }));
      askBbsSave(r.ask, r.api, { ...held, ack: 'off' }, { ...held, ack: 'auto' }, noop, (x) => r.notes.push(x));
      await r.asked();
      expect(r.c.open, how).toBeNull();
      expect(r.notes.at(-1), how).toMatch(new RegExp(esc(sheetT('services.refuse-no-mode', {
        what: '\u0000', mode: sheetT('mode.auto_qsl'),
      })).replace('\u0000', '.+')));
      expect(r.calls('bbs_set'), how).toEqual([]);
    }
  });
  it("a MARS message sent on to an amateur station: the core's route function refuses the crossing, the line shows its words as they come, and nothing else is tried", async () => {
    const r = rig('both');
    r.core.settings.book.push({ name: 'PRACTICE HAM', kind: 'station', call: 'PRAC-HAM', ri: '', ale: '', members: [], note: '', source: 'local', service: 'amateur' });
    const before = r.core.outbox.length;
    askRetransmit(r.ask, r.api, { ...IN, service: 'mars' }, { to: 'PRAC-HAM', de: '', ale: '', key: '', compress: false, lines: '' }, noop);
    await r.asked();
    // The write comes first: the core refuses it there, so nothing is asked or prepared.
    expect(r.c.open).toBeNull();
    expect(r.notes.at(-1)).toBe(sentRefusal('refused: crossing: a mars message to an amateur station (PRACTICE HAM)'));
    expect(r.calls('retransmit')).toHaveLength(1);
    expect(r.core.outbox).toHaveLength(before);
  });
  it('a station heard on the amateur channels is no longer refused for it: the send goes in the service of what is sent', async () => {
    const r = rig('both');
    askRetransmit(r.ask, r.api, { ...IN, service: 'mars' }, { to: 'N0HAM1', de: '', ale: '', key: '', compress: false, lines: '' }, noop);
    await r.asked();
    expect(r.c.open).not.toBeNull();
    expect(r.c.open!.lines.join('\n')).toMatch(/service MARS, on channel PRAC-A \(the station controller's choice\)/);
  });
  it('MSG r: no reply is drafted to a message of the other world', async () => {
    const r = rig('mars');
    const said: string[] = [];
    const opened: unknown[] = [];
    const marsOnly = stationServices(await r.api.services_list());
    await openReply(r.api, (a) => opened.push(a), (x) => said.push(x), { ...IN, service: 'amateur' }, marsOnly);
    expect(said[0]).toBe(sheetT('reply.service-off', { id: IN.id, name: 'Amateur' }));
    expect(opened).toEqual([]);
    expect(r.calls('reply_draft')).toEqual([]);
    await openReply(r.api, (a) => opened.push(a), (x) => said.push(x), { ...IN, service: 'mars' }, marsOnly);
    expect(opened[0]).toMatchObject({ type: 'open', screen: 'MSG-COMPOSE', draft: { replyTo: 'AAM493-7', service: 'mars' } });
    // A station that works both services drafts a reply in the service of the message it answers.
    r.core.radio.worked = new Set(['mars', 'amateur']);
    await openReply(r.api, (a) => opened.push(a), (x) => said.push(x), { ...IN, service: 'amateur' }, stationServices(await r.api.services_list()));
    expect(opened[1]).toMatchObject({ type: 'open', screen: 'MSG-COMPOSE', draft: { replyTo: 'AAM493-7' } });
    // A message that names no service: no reply (never read as a default).
    await openReply(r.api, (a) => opened.push(a), (x) => said.push(x), { ...IN }, stationServices(await r.api.services_list()));
    expect(said.at(-1)).toBe(sheetT('reply.no-service', { id: "AAM493-7" }));
    // And none while the services list says nothing (fail closed).
    await openReply(r.api, (a) => opened.push(a), (x) => said.push(x), { ...IN, service: 'mars' }, stationServices(null));
    expect(said.at(-1)).toBe(sheetT('reply.unreadable'));
  });
  it("LISTEN ONLY: a service whose table needs a call has none, so even its own item is refused", async () => {
    const r = rig('amateur');
    r.core.radio.calls.amateur = [];
    askQslReceipt(r.ask, r.api, { ...IN, service: 'amateur' }, noop);
    await r.asked();
    expect(r.c.open).toBeNull();
    expect(r.notes.at(-1)).toBe(sentRefusal(listenOnlyWhy('Amateur')));
  });
  it('every traffic ask in the screens names its service (a source check)', () => {
    const SRC = join(__dirname, '..');
    const files: string[] = [];
    const walk = (d: string) => {
      for (const f of readdirSync(d)) {
        const p = join(d, f);
        if (statSync(p).isDirectory()) walk(p);
        else if (/\.tsx?$/.test(f) && !/\.test\.tsx?$/.test(f)) files.push(p);
      }
    };
    walk(join(SRC, 'screens'));
    const missing: string[] = [];
    for (const f of files) {
      const rel = relative(SRC, f);
      // SETTINGS rows belong to the settings work: no item crosses there (service 'none' by default).
      if (rel.startsWith('screens/settings/')) continue;
      const lines = readFileSync(f, 'utf8').split('\n');
      lines.forEach((l, i) => {
        if (/^\s*gate: 'traffic'/.test(l) && !lines.slice(i, i + 6).some((x) => /^\s*service: /.test(x))) missing.push(`${rel}:${i + 1}`);
      });
    }
    expect(missing).toEqual([]);
  });
});

describe('MSG-COMPOSE: the send names its service', () => {
  const setup = (world: 'mars' | 'amateur' | 'both', initial: Partial<FrameState> = {}) => {
    const core = new StubCore();
    core.radio.worked = new Set(world === 'both' ? ['mars', 'amateur'] : [world]);
    render(<App transport={new StubTransport(core, 0)} initial={{ screen: 'MSG-COMPOSE', ...initial }} />);
    return core;
  };
  const fill = (to: string, subject: string, text: string) => {
    fireEvent.change(screen.getByTestId('f-to_station'), { target: { value: to } });
    fireEvent.change(screen.getByTestId('f-subject'), { target: { value: subject } });
    fireEvent.change(screen.getByTestId('f-text'), { target: { value: text } });
    fireEvent.keyDown(screen.getByTestId('f-text'), { key: 'Enter', ctrlKey: true });
  };
  // The send's service is its address's (the book entry's): PRAC-TWO is a MARS station in the stub's book.
  it('a message to an address of a service that is off is refused; nothing is sent', async () => {
    const core = setup('amateur');
    await openMore();
    await screen.findByTestId('shown-service');
    fireEvent.change(screen.getByTestId('f-to_station'), { target: { value: 'PRAC-TWO' } });
    await waitFor(() => expect(screen.getByTestId('shown-service').textContent).toBe(sheetT('shown-service-label') + sheetT('compose-service-book', { name: 'MARS' })));
    await screen.findByTestId('shown-routing');
    fill('PRAC-TWO', 'HELLO', 'PRACTICE');
    const what = sheetT('compose-ask-what-message', { to: 'PRAC-TWO' });
    await waitFor(() => expect(screen.getByTestId('help-line').textContent).toBe(sentRefusal(serviceOff(what, 'MARS'))));
    expect(screen.queryByTestId('confirm')).toBeNull();
    expect(core.calls.filter((x) => x.cmd === 'compose_send')).toEqual([]);
  });
  it("a reply sent to an address of another service than the message it answers is refused (reply path)", async () => {
    const core = setup('both', { draft: { to: 'PRAC-TWO', subject: 'RE', replyTo: 'HAM-1', service: 'amateur' } });
    await openMore();
    await waitFor(() => expect(screen.getByTestId('shown-service').textContent).toBe(sheetT('shown-service-label') + sheetT('compose-service-book', { name: 'MARS' })));
    fill('PRAC-TWO', 'RE', 'PRACTICE');
    const what = sheetT('compose-ask-what-reply', { to: 'PRAC-TWO', replyTo: 'HAM-1' });
    await waitFor(() => expect(screen.getByTestId('help-line').textContent).toBe(sentRefusal(sheetT('services.refuse-crossing', {
      what, a: 'Amateur', b: 'MARS', note: sheetT('services.no-crossing'),
    }))));
    expect(core.calls.filter((x) => x.cmd === 'compose_send')).toEqual([]);
  });
});

describe("a send in one service: the check for another service's private names (names_private, on the Confirmer)", () => {
  const amateurSend = (r: ReturnType<typeof rig>, text: string) => r.ask({
    title: 'amateur send', gate: 'traffic', lines: [], question: 'Send it?', refused: sheetT('ask.refused-not-sent'),
    service: { items: ['amateur'], what: 'this amateur text', text: () => text },
    act: async () => ({ text: 'sent' }),
  });
  it("the private service's calls, book station, channel or net in it leads the question", async () => {
    const r = rig('amateur');
    amateurSend(r, 'QSY FROM PRAC-A AFTER PRACTICE NET, PRAC-NCS, AAM491');
    await r.asked();
    // AAM491 is the station's own address: the calls of a service whose table names no identity file.
    const names = [
      ['AAM491', 'call'], ['PRAC-A', 'channel'], ['PRAC-NCS', 'call'], ['PRACTICE NET', 'net'],
    ].map(([name, kind]) => sheetT('others.found-name', { name, service: 'MARS', kind: sheetT(`others.kind-${kind}`) })).join(', ');
    expect(r.c.open!.lines[0]).toBe(sheetT('others.found', { send: 'AMATEUR', names }));
  });
  it('none in it: a plain question', async () => {
    const r = rig('amateur');
    amateurSend(r, 'GOOD SIGNAL HERE');
    await r.asked();
    expect(r.c.open!.lines.join('\n')).not.toContain("ANOTHER SERVICE'S NAME");
  });
  it('LISTEN ONLY refuses it', async () => {
    const r = rig('amateur');
    r.core.radio.calls.amateur = [];
    amateurSend(r, 'HELLO');
    await r.asked();
    expect(r.notes.at(-1)).toBe(sentRefusal(listenOnlyWhy('Amateur')));
  });
});

describe("dual-use compose: each other worked service's word log beside COMPOSE, read only", () => {
  it("shown when the station works more than one service; an item older than its table's reference_old_s carries \"old\"; nothing is filled in", async () => {
    const core = new StubCore();
    core.radio.worked = new Set(['mars', 'amateur']);
    render(<App transport={new StubTransport(core, 0)} initial={{ screen: 'MSG-COMPOSE' }} />);
    await screen.findByTestId('compose-dual');
    await waitFor(() => expect(document.querySelectorAll('[data-service="amateur"] [data-testid="reference-log-row"]')).toHaveLength(3));
    expect(document.querySelectorAll('[data-service="amateur"] [data-testid="reference-old"]')).toHaveLength(1);
    expect(document.querySelector('[data-testid="reference-log"][data-service="amateur"]')!.textContent).toContain('PRACTICE HAM CHECK IN');
    expect(core.calls.filter((x) => x.cmd === 'word_feed' && x.service === 'amateur').length).toBeGreaterThan(0);
    expect((screen.getByTestId('f-text') as HTMLTextAreaElement).value).toBe('');
    // A message to an address of one service: only the other service's log shows.
    fireEvent.change(screen.getByTestId('f-to_station'), { target: { value: 'PRAC-TWO' } });
    await waitFor(() => expect([...document.querySelectorAll('[data-testid="reference-log"]')].map((x) => x.getAttribute('data-service'))).toEqual(['amateur']));
  });
  it("the pane's label is the table's display_name from services_list, whichever service it shows, and the message's own service has no pane", async () => {
    const core = new StubCore();
    core.radio.worked = new Set(['mars', 'amateur']);
    const rows = servicesOf(core.handle({ cmd: 'services_list' }));
    render(<App transport={new StubTransport(core, 0)} initial={{ screen: 'MSG-COMPOSE' }} />);
    await screen.findByTestId('compose-dual');
    for (const x of rows.filter((y) => y.worked)) {
      const pane = document.querySelector(`[data-testid="reference-log"][data-service="${x.service}"]`);
      if (pane) expect(pane.textContent).toContain(`${x.name} log (read only)`);
    }
    // A message to an address of one service: the pane is the other service's, labelled with its own name.
    fireEvent.change(screen.getByTestId('f-to_station'), { target: { value: 'PRAC-TWO' } });
    const amateur = rows.find((x) => x.service === 'amateur')!;
    await waitFor(() => expect(screen.getByTestId('reference-log').textContent).toContain(`${amateur.name} log (read only)`));
    expect(document.querySelectorAll('[data-testid="reference-log"]')).toHaveLength(1);
  });
  it('not shown on a station that works one service', async () => {
    const core = new StubCore();
    render(<App transport={new StubTransport(core, 0)} initial={{ screen: 'MSG-COMPOSE' }} />);
    await screen.findByTestId('shown-routing');
    await waitFor(() => expect(core.calls.some((x) => x.cmd === 'services_list')).toBe(true));
    expect(screen.queryByTestId('reference-log')).toBeNull();
  });
  it("another service's words are never shown in a service's log; the old mark is the table's", () => {
    const now = 1_800_000_000;
    const [, ham] = servicesOf(new StubCore().handle({ cmd: 'services_list' }));
    const r = { ok: true, available: true, service: 'amateur', transmissions: [{ end: now - 10, caller: 'AAM492', channel: 'PRAC-A', amd: ['OTHER TEXT'], service: 'mars' }] };
    expect(referenceLog(r, ham, now)).toMatchObject({ ok: true, rows: [] });
    expect(referenceLog({ ok: true, service: 'mars', transmissions: [] }, ham, now).why).toMatch(/another service's log/);
    const t = { ok: true, service: 'amateur', transmissions: [{ service: 'amateur', end: now - ham.referenceOldS! - 1, caller: 'N0HAM1', channel: 'PRAC-HFL-1', amd: [] }] };
    expect(referenceLog(t, ham, now).rows[0]).toMatchObject({ caller: 'N0HAM1', old: true });
    expect(referenceLog(t, { ...ham, referenceOldS: null }, now).rows[0].old).toBe(false);
    expect(referenceLog({ ok: false, error: 'unknown cmd word_feed' }, ham, now)).toMatchObject({ ok: false, missing: true });
  });
});

describe('the 15 s trim', () => {
  it('the question says what is sent; after the y the core sends the scanner `trim on`, and T on RADIO offers trim off', async () => {
    const r = rig('both');
    r.core.radio.dwellS = 3;
    askTrim(r.ask, r.api, true, noop);
    await r.asked();
    const q = r.c.open!;
    expect(q.lines.join('\n')).toContain('PRAC-HFL-2, PRAC-HFL-3');
    expect(q.lines.join('\n')).toContain(sheetT('radio.trim.on.l1', { cycle: 21, names: 'Amateur', rules: sheetT('radio.trim.rule-item', { name: 'Amateur', rule: sheetT('radio.trim.rule.auto_only') }) }));
    expect(q.lines.join('\n')).toContain(sheetT('radio.trim.left', { others: 'MARS' }));
    expect(q.lines.at(-1)).toBe(sheetT('radio.trim.on.l4', { names: "Amateur" }));
    expect(r.calls('scanner_trim')).toEqual([]);
    await r.c.yes(q);
    expect(r.calls('scanner_trim')).toEqual([{ cmd: 'scanner_trim', on: 'Y', service: 'amateur' }]);
    expect(r.core.radio.orders.at(-1)).toBe('trim on');
    expect((await r.api.scanner_status()).scanner).toMatchObject({ trim_active: true, trim_available: false });
    askTrim(r.ask, r.api, false, noop);
    await r.asked();
    expect(r.c.open!.lines.at(-1)).toContain('scanner_trim off');
    await r.c.yes(r.c.open!);
    expect(r.core.radio.orders.at(-1)).toBe('trim off');
  });
  it('not offered where no service worked has a trim rule', async () => {
    const r = rig('mars');
    r.core.radio.dwellS = 6;
    askTrim(r.ask, r.api, true, noop);
    await r.asked();
    expect(r.c.open).toBeNull();
    expect(r.notes.at(-1)).toBe(sheetT('radio.trim.err.no-rule'));
  });
  it('not offered when the cycle is short', async () => {
    const r = rig('both');
    askTrim(r.ask, r.api, true, noop);
    await r.asked();
    expect(r.c.open).toBeNull();
    expect(r.notes.at(-1)).toContain(expectedSheetText('radio.trim.err.not-offered'));
  });
  it('MAIN offers it while the scanner says the cycle is long, and asks only on Alt+T, never by itself', async () => {
    const core = new StubCore();
    core.radio.worked = new Set(['mars', 'amateur']);
    core.radio.dwellS = 3;
    render(<App transport={new StubTransport(core, 0)} />);
    await waitFor(() => expect(screen.getByTestId('main-trim').textContent).toBe(sheetT('radio.trim.line.offer', { cycle: 21, names: 'Amateur' })));
    expect(screen.queryByTestId('confirm')).toBeNull();
    fireEvent.keyDown(window, { key: 't', altKey: true });
    expect((await screen.findByTestId('confirm')).textContent).toContain(sheetT('radio.trim.title.on'));
    expect(core.calls.filter((x) => x.cmd === 'scanner_trim')).toEqual([]);
  });
});

describe('the services and LISTEN ONLY on the status line and MAIN', () => {
  it('a service with no call is LISTEN ONLY on the strip; MAIN names the services worked', async () => {
    const core = new StubCore();
    core.radio.worked = new Set(['amateur']);
    core.radio.calls.amateur = [];
    render(<App transport={new StubTransport(core, 0)} />);
    await waitFor(() => expect(screen.getByTestId('st-services').textContent).toBe(sheetT('services.strip-listen-only', { name: 'AMATEUR' })));
    expect(screen.getByTestId('main-services').textContent).toBe(sheetT('main-services') + 'Amateur');
    // LISTEN ONLY itself is the CallPrompt's, once per service.
    expect(screen.getAllByTestId('listen-only')).toHaveLength(1);
  });
  it('MARS + AMATEUR, with no transmit service named: a send carries its own; a third table shows with no kiosk change', async () => {
    const core = new StubCore();
    core.radio.worked = new Set(['mars', 'amateur']);
    render(<App transport={new StubTransport(core, 0)} />);
    await waitFor(() => expect(screen.getByTestId('st-services').textContent).toBe('MARS + AMATEUR'));
    expect(screen.getByTestId('main-services').textContent).toBe(sheetT('main-services') + 'MARS, Amateur');
    expect(screen.queryByTestId('main-world')).toBeNull();
  });
});

describe('RADIO: labels, and the engineering readouts', () => {
  it("the window's channels by label (never a frequency); Decoder and Visits hidden while engineering readouts are off", async () => {
    const core = new StubCore();
    core.radio.worked = new Set(['amateur']);
    render(<App transport={new StubTransport(core, 0)} initial={{ screen: 'RADIO', layer: 'station' }} />);
    await waitFor(() => expect(screen.getByTestId('radio-channels').textContent).toBe('PRAC-HFL-1, PRAC-HFL-2'));
    expect(screen.queryByTestId('radio-eng-decoder')).toBeNull();
    expect(screen.queryByTestId('radio-eng-visits')).toBeNull();
    expect(screen.getByTestId('screen-RADIO').textContent).not.toMatch(/kHz|MHz/);
  });
  it('shown with the engineering_readouts row on', async () => {
    const core = new StubCore();
    // The core's row (core/stub-optable.ts), turned on as the operator would.
    core.settings.op.op['engineering-readouts'] = 'yes';
    render(<App transport={new StubTransport(core, 0)} initial={{ screen: 'RADIO', layer: 'station' }} />);
    await screen.findByTestId('radio-eng-decoder');
    expect(screen.getByTestId('radio-eng-visits')).toBeTruthy();
  });
  it('engineeringOn: off unless the row is there and on', () => {
    expect(engineeringOn(null)).toBe(false);
    expect(engineeringOn({ ok: false, error: 'unknown cmd settings_list' })).toBe(false);
    expect(engineeringOn({ ok: true, rows: [] })).toBe(false);
    expect(engineeringOn({ ok: true, rows: [{ key: 'engineering_readouts', value: 'off' }] })).toBe(false);
    expect(engineeringOn({ ok: true, rows: [{ key: 'engineering_readouts', value: 'on' }] })).toBe(true);
  });
});

describe('the core shapes of appliance-core 6397d05', () => {
  it('ask 38: scanner_status names channels (label or W<w>C<n>) with channel_labels and channel_count; word_feed rows, incoming and last_word carry service', async () => {
    const r = rig('mars');
    const sc = (await r.api.scanner_status()).scanner as Record<string, unknown>;
    expect(sc).toMatchObject({ channels: ['PRAC-A', 'PRAC-B'], channel_labels: ['PRAC-A', 'PRAC-B'], channel_count: 2 });
    expect(JSON.stringify(sc)).not.toMatch(/khz/i);
    const f = await r.api.word_feed({ service: 'mars', limit: 5 });
    expect(f.service).toBe('mars');
    expect((f.transmissions as { service: string }[]).every((x) => x.service === 'mars')).toBe(true);
    expect(f.last_word).toMatchObject({ service: 'mars' });
    expect(await r.api.word_feed({ service: 'moon' })).toMatchObject({ ok: false, error: 'no table for service `moon`' });
  });
  it('every message says its service (and world, for one release); a rule keeps the service it was given', async () => {
    const r = rig('mars');
    expect(((await r.api.list({ dir: 'in' })).messages as { service: string; world: string }[]).every((m) => m.service === 'mars' && m.world === 'mars')).toBe(true);
    // The core no longer refuses a rule for being amateur: the rule's service is stored, and is its guard.
    expect((await r.api.route_set({ match: 'X*', route: 'R', ale: 'AAM492', world: 'amateur' } as never)).ok).toBe(true);
    expect(((await r.api.route_list()).rules as { service: string }[]).at(-1)!.service).toBe('amateur');
  });
  it('B: book entries carry service; book_put takes it; the BOOK boxes read it from the services the core lists', async () => {
    const r = rig('both');
    const svc = servicesOf(await r.api.services_list());
    expect(entryOf({ name: 'HAM ONE', call: 'N0HAM1', note: '', service: 'amateur' }, svc)).toMatchObject({ name: 'HAM ONE', call: 'N0HAM1', note: '', service: 'amateur' });
    expect(entryOf({ name: 'X', call: 'AAM499', note: '', service: 'moon' }, svc)).toBe(sheetT('book-problem.service-table', { service: 'moon' }));
    expect(entryOf({ name: 'X', call: 'AAM499', note: '', service: '' }, svc)).toBe(sheetT('book-problem.service'));
    await r.api.book_put({ name: 'HAM ONE', call: 'N0HAM9', service: 'amateur' });
    expect(((await r.api.book_list()).entries as { name: string; service: string }[]).find((e) => e.name === 'HAM ONE')?.service).toBe('amateur');
    // The book marks it amateur: a message to it is amateur, and a MARS one is a crossing.
    expect(r.core.route('', 'N0HAM9')).toEqual({ ok: true, service: 'amateur' });
    expect(r.core.route('mars', 'N0HAM9')).toEqual({ ok: false, refusal: 'refused: crossing: a mars message to an amateur station (HAM ONE)' });
  });
  it('A: a routed message shows its state, why and which ALE address it is on', () => {
    const reply = { ok: true, rules: [{ id: 3, ale: ['AAM492', 'AAM493', 'AAM494'] }], routed: [{ msg_id: 'M-1', rule: 3, state: 'failed', ale_pos: 2, why: 'no address left' }] };
    const l = routedFor(reply, 'M-1')!;
    expect(l.failed).toBe(true);
    expect(routedText(l)).toBe([sheetT('routed.rule', { rule: 3 }), 'FAILED', sheetT('routed.pos-of', { n: 3, of: 3 }), sheetT('routed.why', { why: 'no address left' })].join(', '));
    expect(routedFor(reply, 'M-2')).toBeNull();
  });
  it('C: tuner_recall goes by channel; a request holding freq_hz is refused by the core', async () => {
    const r = rig('mars');
    expect(r.core.tunerArgs('tuner_recall', { channel: 'PRAC-A' })).toEqual({ args: { freq_hz: 1_111_000 } });
    expect(r.core.tunerArgs('tuner_recall', { freq_hz: 1 })).toEqual({ error: expect.stringMatching(/never comes in on this port/) });
  });
});
