// One message round trip between two stations, the same on every tier: A sends to B, A's outbox
// follows the core, B's inbox shows it, B opens it and MSG-VIEW shows how it was heard as the
// core's get gives it, B sends the receipt and its own row goes out, A's outbox and MSG-VIEW show the
// receipt, from B, as B's receipt row. The screens are read from
// what gale-web draws (row data-state and data-receipted, the frame's testids), each against the
// core's own reply, so the screen and the core are checked against each other at every step.
//
// A step that fails captures both stations (a picture where the adapter can take one, and always
// the text and DOM) and the run stops there; the result says which step, what it last saw and
// where the captures are. The files are A-<adapter>.* and B-<adapter>.*, no call in a name, so a
// masked summary still points at them.
import { mkdirSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { heardHead, receiptQuestion, sendQuestion } from '../src/screens/msg/text';
import { WRITTEN_WAIT_MS } from '../src/confirm/controller';
import { rowState, SCREEN_KEYS, VIEW_TABS } from '../src/screens/msg/keys';
import { goTo, row, screenId, sel, text, until, yes, type CallLog, type Station, type StationUI } from './station';
import { literal, pattern, words } from './sheet';

export interface RoundTripOptions {
  /** T3 only: snapshot the sender before queuing and once its row went out. */
  mark?: (sender: Station) => unknown;
  /** Where captures go. */
  dir: string;
  /** How A sends: through its screen (COMPOSE, Ctrl+Enter, y), or the line API. */
  send: 'ui' | 'api';
  /** How B sends the receipt: through its screen (K, y), or the line API (qsl send=Y). */
  receipt: 'ui' | 'api';
  /** Check the ARQ data and link confirmation without an operator receipt. */
  arqDataOnly?: boolean;
  /** Fixed-mode ARQ airtime relative to 600S, supplied by ale_leg. */
  arqAirFactor?: number;
  /**
   * The runner's observation timeouts for A's message and B's receipt confirmations (runner policy, not protocol):
   * ale_leg sets them from the node's own timers. The wait itself ends on the node's confirm or reject.
   */
  arqMessageObserveMs?: number;
  arqReceiptObserveMs?: number;
  /** CAS-1 precedes the first data transfer on a new physical link. */
  arqSetupMs?: number;
  arqLinkGone?: boolean;
  sisDelivery?: boolean;
  nonArq?: boolean;
  /** Put each station in the other's book first (a bench or loopback pair starts with an empty book). */
  book: boolean;
  /** The service the message goes in (the core's book and services). */
  service: string;
  subject: string;
  /** COMPOSE's text (its remarks); default 'ROUND TRIP'. */
  remarks?: string;
  /** How long each wait on a screen or the core may take. */
  waitMs: number;
  /** Self-check: this step fails on purpose, to prove a failure leaves its captures. */
  breakAt?: string;
}

export interface StepResult {
  before?: unknown;
  after?: unknown;
  start_ms?: number;
  end_ms?: number;
  name: string;
  ok: boolean;
  ms: number;
  note?: string;
  error?: string;
  captures?: string[];
}

export interface RoundTripResult {
  ok: boolean;
  a: string;
  b: string;
  adapters: { a: string; b: string };
  id: string | null;
  steps: StepResult[];
  calls: CallLog[];
}

export const STEPS = [
  'both stations up',
  'each station in the other\'s book',
  'A sends to B',
  "A's outbox follows the core",
  "B's inbox shows it",
  'B opens it (MSG-VIEW)',
  'MSG-VIEW shows how it was heard, as get gives it',
  'B sends the receipt',
  "B's core has the receipt out",
  "A's outbox shows the receipt",
] as const;

type Msg = Record<string, unknown> & { id: string };
const listRow = async (s: Station, dir: 'in' | 'out', id: string): Promise<Msg | undefined> => {
  const l = await s.api.call('list', { dir, include_processed: 'Y', limit: '200' });
  return (l.messages as Msg[]).find((m) => m.id === id);
};

/**
 * ROADMAP 4.1 rule 5: every cap is 60 s, and every wait fails at once on refused, failed, cancelled or
 * held. CAP_MS is the most any one wait of the round trip may take on the air (T3); capWait holds a
 * configured wait to it.
 */
export const CAP_MS = 60_000;
export const capWait = (ms: number): number => (Number.isFinite(ms) && ms > 0 ? Math.min(ms, CAP_MS) : CAP_MS);
export const FINAL_STATES = ['refused', 'failed', 'cancelled', 'held', 'expired'] as const;

/**
 * An out row that went on the air: `sent`, then `acked` when the far station's frame ACK comes back,
 * or `unacked` when none came (the core's docs/api.md, "States"). A wait for `sent` alone races the ACK.
 */
export const WENT_OUT = ['sent', 'delivered', 'acked', 'unacked'] as const;
/** How long a non-ARQ send's OUTBOX row is watched after it shows Sent, for any claim of delivery. */
export const NON_ARQ_DWELL_MS = 10_000;
/** The arqTrip step names the leg's gate (tools/ale_leg.py SIS_STEP_DELIVERED, SIS_STEP_SENT) requires by name. */
export const SIS_STEP_DELIVERED = 'A and B see ARQ delivery confirmed for the message and its receipt';
export const SIS_STEP_SENT = 'A sees Sent for the non-ARQ transmission';
export const SIS_STEP_LINK_GONE = 'A sees that the ARQ send failed because the ALE link is gone';
export const wentOut = (m: Record<string, unknown>): boolean => (WENT_OUT as readonly string[]).includes(rowState(m));

/** Throw at once when the row is in a final state: its id, the state and the core's last error. */
export function failFast(who: string, m: Record<string, unknown> | undefined | null): void {
  if (!m) return;
  const st = rowState(m);
  if ((FINAL_STATES as readonly string[]).includes(st)) {
    throw new Error(`${who}: ${String(m.id)} is ${st}${m.last_error ? ` (${String(m.last_error)})` : ''}: a final state ends the wait at once`);
  }
}

/**
 * Wait until station s's out row id is done(row), failing at once when it, or any watched out row
 * ([station, id]: the receipt the other station sends back), reaches a final state.
 */
export async function waitOut(s: Station, id: string, done: (m: Msg) => boolean, what: string, W: number,
  watch: readonly (readonly [Station, string])[] = []): Promise<Msg> {
  return until(what, async () => {
    const m = await listRow(s, 'out', id);
    failFast(`${s.name}`, await withReason(s, m));
    for (const [o, oid] of watch) failFast(`${o.name}`, await withReason(o, await listRow(o, 'out', oid)));
    return m && done(m) ? m : null;
  }, W, () => listRow(s, 'out', id));
}

/**
 * A list row in a final state, with the core's last_error. list with dir writes no last_error
 * (api_inbox.cpp write_item; core-api.json InboxRow); get's messages[0] does (Message).
 */
export async function withReason(s: Station, m: Msg | undefined): Promise<Msg | undefined> {
  if (!m || m.last_error || !(FINAL_STATES as readonly string[]).includes(rowState(m))) return m;
  const g = await s.api.call('get', { id: m.id });
  const e = (g.messages as Msg[] | undefined)?.[0]?.last_error;
  return e ? { ...m, last_error: e } : m;
}

/** A's core's log lines about the receipt it heard (get's events, Event.text), joined; '' when it has none. */
export async function receiptLog(s: Station, rid: string): Promise<string> {
  try {
    const g = await s.api.call('get', { id: rid });
    const ev = (g.events as { text?: string }[] | undefined) ?? [];
    return ev.map((x) => String(x.text ?? '')).filter((t) => /receipt/i.test(t)).join(' | ');
  } catch {
    return '';
  }
}

/** Wait until the screen's row shows the core's state now (each read against a fresh list row). */
async function rowShowsCore(s: Station, screen: string, dir: 'in' | 'out', id: string, W: number): Promise<string> {
  let core = '';
  await until(`${s.name}: ${screen} row ${id} shows the core's state`, async () => {
    const m = await listRow(s, dir, id);
    core = m ? rowState(m) : '';
    return !!m && (await row(s.ui, screen, id))?.state === core;
  }, W, async () => ({ core, screen: await row(s.ui, screen, id) }));
  return core;
}

/**
 * MSG-VIEW's title names message `id` once the message has loaded (View.tsx: view-title.from or .to, with any
 * party). view-title.open is left out on purpose: View draws it as the placeholder while the message has not
 * loaded, when the pane already carries data-tab="TEXT" with no lines, so a wait that took it read an empty pane.
 */
export function isViewOf(title: string | null, id: string): boolean {
  if (title === null) return false;
  return ['view-title.from', 'view-title.to'].some((tag) => new RegExp(`^${pattern(tag, { id }).source}$`).test(title));
}

/** Press ArrowDown until the row is the selected one (B1: nothing is selected until the operator moves). */
export async function select(s: Station, screen: string, id: string, max = 60): Promise<void> {
  if ((await row(s.ui, screen, id))?.selected === 'true') return;
  // From the first row down: a row selected earlier may sit below this one (common.ts moveActions: Home).
  await s.ui.key('Home');
  for (let i = 0; i < max; i++) {
    if ((await row(s.ui, screen, id))?.selected === 'true') return;
    await s.ui.key('ArrowDown'); // the list's shared move key (common.ts moveActions), not one screen's
  }
  throw new Error(`${s.name}: ${id} never became the selected row after ${max} ArrowDown`);
}

// The caption can still name the previous form while send() waits for the new fields.
export const COMPOSE_READY_EXPR = `document.querySelector(${JSON.stringify(sel('shown'))})?.getAttribute('data-compose-ready') ?? 'loading'`;

/** The help line COMPOSE gives when Ctrl+Enter came before its form or lists: nothing was sent (Compose.tsx:429, 436). */
export const STILL_LOADING = new RegExp(`^(${[words('compose-say-form-loading'), words('compose-say-lists-loading')].map(literal).join('|')})`);

/**
 * How long a Ctrl+Enter waits for the question: the Confirmer's own wait for the core to write what it queued
 * (WRITTEN_WAIT_MS, said on the help line while it lasts) and 10 s for the rest of its flight. Choice 6, 2026-12-04:
 * Har's core wrote a stage-5 send 16 s after queueing it, while it was receiving; the walk gave up at 10 s with
 * COMPOSE already empty and nothing said.
 */
export const QUESTION_WAIT_MS = WRITTEN_WAIT_MS + 10_000;
/** The help line when the Confirmer gave up on the core's write: queued, nothing prepared, no question (controller.ts waitWritten). */
export const WRITE_NOT_CONFIRMED = pattern('confirm.wait-not-confirmed');

/**
 * Send from COMPOSE as an operator does: Ctrl+Enter only once COMPOSE says its form and lists are in, then y
 * to its question. A help line that still says "still loading" after Ctrl+Enter means nothing was sent, so
 * Ctrl+Enter goes once more when COMPOSE is ready again (T3 run 20261130T174635Z: a Ctrl+Enter before the
 * form had loaded, and no question came).
 */
export async function composeSend(ui: StationUI, who: string, W: number, asked?: () => Promise<void>): Promise<string> {
  const ready = async () => {
    await until(`${who}: COMPOSE has its form and both lists`, async () => {
      const st = await ui.evaluate<string>(COMPOSE_READY_EXPR);
      if (st === 'blind') throw new Error(`${who}: COMPOSE can't read its form (blind-note): nothing to send`);
      return st === 'ready';
    }, W, () => ui.evaluate<string>(COMPOSE_READY_EXPR));
  };
  let note = '';
  for (let n = 0; ; n++) {
    await ready();
    await ui.key(SCREEN_KEYS['MSG-COMPOSE'].send.key);
    const got = await until(`${who}: the question "${sendQuestion()}", or the help line saying the form is still loading`, async () => {
      if ((await text(ui, 'confirm'))?.includes(sendQuestion())) return 'question';
      const help = (await text(ui, 'help-line')) ?? '';
      // Queued, and the core never wrote it: the screen's last word, and no question will come.
      if (WRITE_NOT_CONFIRMED.test(help)) throw new Error(`${who}: COMPOSE queued the message and no question came: ${help}`);
      return STILL_LOADING.test(help) ? 'loading' : false;
    }, QUESTION_WAIT_MS, async () => ({ question: await text(ui, 'confirm'), help: await text(ui, 'help-line') }));
    if (got === 'question') break;
    if (n >= 1) throw new Error(`${who}: COMPOSE still said the form was loading after a second Ctrl+Enter`);
    note = '; the first Ctrl+Enter found the form still loading (nothing sent), the second asked';
  }
  if (asked) await asked(); // the question as it shows, read before the y
  await yes(ui, sendQuestion());
  return note;
}

/** One line of the y question as the confirm panel draws it: the sheet entry it shows (data-text-id) and its words. */
export interface AskedLine { tag: string; text: string }

/** The y question's lines (ConfirmPanel.tsx: confirm-line, each with the entry it shows). */
export const QUESTION_LINES_EXPR = `[...document.querySelectorAll(${JSON.stringify(sel('confirm-line'))})].map((e) =>
  ({ tag: e.getAttribute('data-text-id') ?? '', text: e.textContent ?? '' }))`;

/**
 * The slot values of a sheet entry as drawn, by slot name, or null when the words are not that entry's. Only for an
 * entry whose slots each have words between them (confirm.keys-line: msg, service, channel).
 */
export function slotsOf(tag: string, shown: string): Record<string, string> | null {
  const names: string[] = [];
  const src = words(tag).split(/(\{\w+\})/).map((p) => {
    const m = /^\{(\w+)\}$/.exec(p);
    if (!m) return literal(p);
    names.push(m[1]);
    return '([^]*?)';
  }).join('');
  const m = new RegExp(`^${src}$`).exec(shown);
  return m ? Object.fromEntries(names.map((n, i) => [n, m[i + 1]])) : null;
}

/**
 * The y question of one send names the message's service, the channel the station controller chose and whether a
 * station ID goes out (confirm/controller.ts summaryLines; ROADMAP stage 1: "the y question named service AMATEUR,
 * the controller's channel and the station ID"). Read by tag and slot values, each against the core's API after the
 * send: the service is the message's (get), the channel is a channel of that service (channels_list, a label, never
 * a frequency), and the station ID line is the service's (services_list station_id). Throws naming what differs.
 */
export async function questionNames(a: Station, id: string, asked: AskedLine[]): Promise<string> {
  const tags = asked.map((l) => l.tag || '(untagged)').join(', ');
  const keys = asked.filter((l) => l.tag === 'confirm.keys-line');
  if (keys.length !== 1) throw new Error(`${a.name}: the y question has ${keys.length} key lines (confirm.keys-line), not one: ${tags}`);
  const s = slotsOf('confirm.keys-line', keys[0].text);
  if (!s) throw new Error(`${a.name}: the y question's key line is not confirm.keys-line's words: ${keys[0].text}`);
  if (s.msg !== id) throw new Error(`${a.name}: the y question keys ${s.msg}, and the message queued is ${id}`);
  const msg = ((await a.api.call('get', { id })).messages as Msg[] | undefined)?.[0];
  const service = typeof msg?.service === 'string' ? msg.service : '';
  if (!service) throw new Error(`${a.name}: the core's get gives no service for ${id}`);
  if (s.service !== service.toUpperCase()) {
    throw new Error(`${a.name}: the y question names service ${s.service}, and the core has ${id} in ${service.toUpperCase()}`);
  }
  const chans = ((await a.api.call('channels_list')).channels as { name?: string; label?: string; service?: string | null }[] | undefined) ?? [];
  const ch = chans.find((c) => c.label === s.channel || c.name === s.channel);
  if (!ch) throw new Error(`${a.name}: the y question names channel ${s.channel}, which the core's channels_list does not hold`);
  if (ch.service !== service) {
    throw new Error(`${a.name}: the y question names channel ${s.channel}, a ${String(ch.service).toUpperCase()} channel, for a ${service.toUpperCase()} message`);
  }
  const row = ((await a.api.call('services_list')).services as Record<string, unknown>[] | undefined)?.find((r) => r.service === service);
  if (!row) throw new Error(`${a.name}: the core's services_list has no ${service} row`);
  const idWords = words(row.station_id === true ? 'confirm.id-goes' : 'confirm.id-none');
  const idLines = asked.filter((l) => l.tag === 'confirm.station-id');
  const idPattern = new RegExp(`^${pattern('confirm.station-id', { id: idWords }).source}$`);
  if (idLines.length !== 1 || !idPattern.test(idLines[0].text)) {
    throw new Error(`${a.name}: the y question's station ID line is not "${idWords}" as ${service.toUpperCase()}'s ` +
      `station_id says: ${idLines.map((l) => l.text).join(' | ') || `none (${tags})`}`);
  }
  return `the y question named service ${s.service}, channel ${s.channel} and station ID ${idWords}, as the core's get, channels_list and services_list give them`;
}

/** Both stations' screens into dir, for a step that failed: A-<adapter>.* and B-<adapter>.*; the paths written. */
export async function captureBoth(a: Station, b: Station, dir: string): Promise<string[]> {
  const captures: string[] = [];
  mkdirSync(dir, { recursive: true });
  for (const [tag, s] of [['A', a], ['B', b]] as const) {
    try {
      captures.push(...(await s.ui.capture(dir, `${tag}-${s.ui.kind}`)));
    } catch (ce) {
      const f = join(dir, `${tag}-capture-failed.txt`);
      writeFileSync(f, String(ce));
      captures.push(f);
    }
  }
  return captures;
}

/**
 * The frame shows the station and its core up (the strip's station tag and st-core). Every walk waits for it before
 * COMPOSE: a page still starting can take COMPOSE's focus from To (choice 6, 2026-12-07: on a freshly opened page the
 * To field's focus never came).
 */
export async function frameUp(s: Station, W: number): Promise<void> {
  await until(`${s.name}: the frame shows the station and core up`, async () =>
    (await text(s.ui, 'station')) === s.name && (await text(s.ui, 'st-core')) === words('strip.core-up'), W,
    async () => ({ station: await text(s.ui, 'station'), core: await text(s.ui, 'st-core') }));
}

export async function roundTrip(a: Station, b: Station, o: RoundTripOptions, calls: CallLog[] = []): Promise<RoundTripResult> {
  const steps: StepResult[] = [];
  let id: string | null = null;
  let receiptId: string | null = null;
  const W = o.waitMs;

  const body: Record<(typeof STEPS)[number], () => Promise<string | void>> = {
    'both stations up': async () => {
      for (const s of [a, b]) await frameUp(s, W);
    },
    "each station in the other's book": async () => {
      if (!o.book) return 'skipped: the stations keep their own books';
      for (const [s, peer] of [[a, b], [b, a]] as const) {
        const r = await s.api.call('book_put', { name: peer.addr, kind: 'station', call: peer.addr, service: o.service });
        if (r.ok !== true) throw new Error(`${s.name} book_put ${peer.addr}: ${String(r.error)}`);
      }
    },
    'A sends to B': async () => {
      if (o.send === 'api') {
        const r = await a.api.call('compose_send', { template: 'GENADMIN_SIMPLE', service: o.service, routing: b.addr, to: b.addr, subj: o.subject, remarks: 'ROUND TRIP' });
        if (r.ok !== true) throw new Error(`${a.name} compose_send: ${String(r.error)}`);
        id = String(r.id);
        return `sent through the line API as ${id} (a loopback pair has no key calls, so its screen cannot send)`;
      }
      const sentAs = await composeTo(a, b, o.subject, o.remarks ?? 'ROUND TRIP', W);
      id = sentAs.id;
      return `sent from MSG-COMPOSE as ${id}${sentAs.note}`;
    },
    "A's outbox follows the core": async () => {
      await goTo(a.ui, 'MSG-OUTBOX');
      await waitOut(a, id!, wentOut, `${a.name}: the core has ${id} out (${WENT_OUT.join(', ')})`, W);
      return `data-state ${await rowShowsCore(a, 'MSG-OUTBOX', 'out', id!, W)}`;
    },
    "B's inbox shows it": async () => {
      await goTo(b.ui, 'MSG-INBOX');
      const got = await until(`${b.name}: the core has ${id} in`, () => listRow(b, 'in', id!), W);
      await until(`${b.name}: MSG-INBOX row ${id} shows the core's state`, async () => (await row(b.ui, 'MSG-INBOX', id!))?.state === rowState(got), W, () => row(b.ui, 'MSG-INBOX', id!));
      return `data-state ${rowState(got)}`;
    },
    'B opens it (MSG-VIEW)': async () => {
      await select(b, 'MSG-INBOX', id!);
      await b.ui.key(SCREEN_KEYS['MSG-INBOX'].read.key);
      await until(`${b.name}: MSG-VIEW opens`, async () => (await screenId(b.ui)) === 'MSG-VIEW', W, () => screenId(b.ui));
      await until(`${b.name}: MSG-VIEW shows it is from ${a.addr}`, async () => (await text(b.ui, 'view-from'))?.includes(a.addr), W, () => text(b.ui, 'view-from'));
    },
    'MSG-VIEW shows how it was heard, as get gives it': async () => {
      const g = await b.api.call('get', { id: id! });
      const heard = !!g.reception && typeof g.reception === 'object';
      const tab = () => b.ui.evaluate<string | null>(`document.querySelector(${JSON.stringify(sel('view-pane'))})?.dataset.tab ?? null`);
      const last = VIEW_TABS[VIEW_TABS.length - 1];
      for (let i = 0; i < VIEW_TABS.length && (await tab()) !== last; i++) await b.ui.key(SCREEN_KEYS['MSG-VIEW'].nextTab.key);
      await until(`${b.name}: MSG-VIEW on its ${last} tab`, async () => (await tab()) === last, W, tab);
      const pane = () => text(b.ui, 'view-pane');
      await until(heard ? `${b.name}: the ${last} tab shows "${heardHead()}" (get carries reception)` : `${b.name}: the ${last} tab shows no "${heardHead()}" (get carries none)`,
        async () => { const p = await pane(); return p !== null && p.includes(heardHead()) === heard; }, W, pane);
      return heard ? 'get carries reception, and MSG-VIEW shows it' : 'get carries no reception here (no capture or controller on this core), and MSG-VIEW shows none';
    },
    'B sends the receipt': async () => {
      if (o.receipt === 'api') {
        const r = await b.api.call('qsl', { id: id!, send: 'Y' });
        if (r.ok !== true || r.sent !== true) throw new Error(`${b.name} qsl send=Y: ${String(r.error ?? r.not_sent ?? 'not sent')}`);
        receiptId = r.out_id ? String(r.out_id) : null;
        return `queued through the line API as ${String(r.out_id)}`;
      }
      await b.ui.key(SCREEN_KEYS['MSG-VIEW'].gotItReceipt.key);
      await yes(b.ui, receiptQuestion());
      // The receipt's own out row, as the message names it (receipt_id): its wait below fails at once on it too.
      const kept = await until(`${b.name}: ${id} names its receipt`, async () => (await listRow(b, 'in', id!))?.receipt_id, W, () => listRow(b, 'in', id!));
      receiptId = String(kept);
      return `queued from MSG-VIEW (K, y) as ${receiptId}`;
    },
    "B's core has the receipt out": async () => {
      // Step 4: qsl's `sent` and the in row's receipt_id both hold while the receipt is only queued
      // (api_inbox.cpp qsl, kLiveReceipt); its own out row going out is what says it was sent.
      if (!receiptId) throw new Error(`${b.name}: no receipt id to follow`);
      const named = (await listRow(b, 'in', id!))?.receipt_id;
      if (named !== receiptId) throw new Error(`${b.name}: ${id}'s receipt_id is ${JSON.stringify(named)}, not ${receiptId}`);
      await goTo(b.ui, 'MSG-OUTBOX');
      await waitOut(b, receiptId, wentOut, `${b.name}: the core has the receipt ${receiptId} out (${WENT_OUT.join(', ')})`, W);
      return `${receiptId} data-state ${await rowShowsCore(b, 'MSG-OUTBOX', 'out', receiptId, W)}`;
    },
    "A's outbox shows the receipt": async () => {
      await goTo(a.ui, 'MSG-OUTBOX');
      let m: Msg;
      try {
        m = await waitOut(a, id!, (x) => x.receipted === true, `${a.name}: the core has the receipt for ${id}`, W, receiptId ? [[b, receiptId]] : []);
      } catch (e) {
        // Why it never came back, as A's core logged it: the receipt as A heard it (its own row, by
        // B's id when it came framed) and the core's line on it, e.g. "a receipt for no message of ours".
        const why = receiptId ? await receiptLog(a, receiptId) : '';
        throw new Error(`${e instanceof Error ? e.message : String(e)}${why ? `; ${a.name}'s core on the receipt ${receiptId}: ${why}` : ''}`);
      }
      // The receipt back (InboxRow.receipt, api_inbox.cpp write_item): from B. Its receipt_id is the
      // receipt as A stored it, which is B's out id only when it came framed (core.cpp receipt_in: f.id;
      // a plain chat is CHAT-<crc>), so it is checked as the core links it: A's in row of that id is
      // the receipt for this message (receipt_for, api_inbox.cpp bbs_view).
      const back = m.receipt as { by?: string; receipt_id?: string } | null | undefined;
      if (back?.by !== b.addr) throw new Error(`${a.name}: ${id} is receipted by ${JSON.stringify(back?.by)}, not ${b.addr}`);
      const rid = back?.receipt_id ? String(back.receipt_id) : '';
      const rx = rid ? await listRow(a, 'in', rid) : undefined;
      if (!rx || rx.receipt_for !== id) throw new Error(`${a.name}: ${id}'s receipt row ${JSON.stringify(rid)} is ${rx ? `the receipt for ${JSON.stringify(rx.receipt_for)}` : 'not in A\'s in rows'}, not for ${id}`);
      await until(`${a.name}: MSG-OUTBOX row ${id} shows the receipt`, async () => (await row(a.ui, 'MSG-OUTBOX', id!))?.receipted === 'true', W, () => row(a.ui, 'MSG-OUTBOX', id!));
      // A's MSG-VIEW of it names who receipted it and the receipt's row (View.tsx view-mark-receipt, under Arrived?: the default profile's block; classic's line is view-receipt).
      await select(a, 'MSG-OUTBOX', id!);
      await a.ui.key(SCREEN_KEYS['MSG-OUTBOX'].read.key);
      await until(`${a.name}: MSG-VIEW opens on ${id}`, async () => (await screenId(a.ui)) === 'MSG-VIEW', W, () => screenId(a.ui));
      const shown = () => text(a.ui, 'view-mark-receipt');
      await until(`${a.name}: MSG-VIEW's receipt names ${b.addr} and its row ${rid}`,
        async () => { const t = await shown(); return !!t && t.includes(b.addr) && t.includes(rid); }, W, shown);
      return `receipted by ${b.addr}, receipt row ${rid} (B sent ${receiptId})`;
    },
  };

  for (const [n, name] of STEPS.entries()) {
    const sender = name === 'A sends to B' ? a : name === 'B sends the receipt' ? b : null;
    const before = sender && o.mark ? o.mark(sender) : null;
    const t0 = Date.now();
    try {
      if (o.breakAt === name) throw new Error(`made to fail on purpose (breakAt "${name}"): the self-check that a failure leaves captures`);
      const note = await body[name]();
      const ms = Date.now() - t0;
      const sent = name === "A's outbox follows the core" ? a : name === "B's core has the receipt out" ? b : null;
      steps.push({ name, ok: true, ms, ...(note ? { note } : {}),
        ...(sender && o.mark ? { before, start_ms: t0 } : {}),
        ...(sent && o.mark ? { after: o.mark(sent) } : {}) });
    } catch (e) {
      const end = Date.now();
      const captures = await captureBoth(a, b, join(o.dir, `${String(n + 1).padStart(2, '0')}-failed`));
      steps.push({ name, ok: false, ms: Date.now() - t0, ...(o.mark ? { end_ms: end } : {}), error: e instanceof Error ? e.message : String(e), captures });
      break;
    }
  }
  return { ok: steps.length === STEPS.length && steps.every((s) => s.ok), a: a.name, b: b.name, adapters: { a: a.ui.kind, b: b.ui.kind }, id, steps, calls };
}

/**
 * A message from A to B from MSG-COMPOSE as an operator sends it: To, Subject, Remarks, then Ctrl+Enter and y
 * (composeSend). Its id, as the help line names it, and composeSend's note.
 */
/** The sheet entry the help line shows (its data-text-id), or null. */
export const HELP_TAG_EXPR = `document.querySelector(${JSON.stringify(sel('help-line'))})?.getAttribute('data-text-id') ?? null`;

/** How long the walk watches, after the refusal, for a question or a written message that must not come. */
export const CROSSING_HOLD_MS = 3_000;

/**
 * A send that would cross services is refused on the kiosk, before any y question and before anything is queued
 * (compose/service.ts addressService: "One send is one service: addresses of two services are refused here, before
 * any question"; Alex, 2026-11-29: there is no crossing between services). From a fresh COMPOSE, To names `to`, a
 * list of the book's addresses of two services; Ctrl+Enter must draw compose-say-mixed on the help line (read by its
 * tag), no question may show, then or for CROSSING_HOLD_MS after, and the core's out rows must be the same before and
 * after (list dir out). Throws naming what differs. Leaves COMPOSE for the outbox, so the To line goes with it.
 */
export async function crossingRefused(a: Station, to: string, W: number): Promise<string> {
  const outIds = async () => new Set(((await a.api.call('list', { dir: 'out', include_processed: 'Y', limit: '200' })).messages as Msg[] | undefined ?? []).map((m) => String(m.id)));
  const before = await outIds();
  await frameUp(a, W);
  if ((await screenId(a.ui)) === 'MSG-COMPOSE') await goTo(a.ui, 'MSG-OUTBOX');
  await goTo(a.ui, 'MSG-COMPOSE');
  await until(`${a.name}: COMPOSE's To field has the focus`, () => a.ui.evaluate<boolean>(`document.activeElement === document.querySelector(${JSON.stringify(sel('f-to_station'))})`), W);
  await a.ui.type(to);
  await a.ui.key('Tab');
  await a.ui.type('CROSSING');
  await a.ui.key('Tab');
  await a.ui.type('One To line naming two services');
  await until(`${a.name}: COMPOSE has its form and both lists`, async () => (await a.ui.evaluate<string>(COMPOSE_READY_EXPR)) === 'ready', W,
    () => a.ui.evaluate<string>(COMPOSE_READY_EXPR));
  await a.ui.key(SCREEN_KEYS['MSG-COMPOSE'].send.key);
  const asked = async () => {
    const q = await text(a.ui, 'confirm');
    if (q) throw new Error(`${a.name}: a send to two services' addresses drew a question: ${q}`);
  };
  await until(`${a.name}: the help line refuses the send to two services (compose-say-mixed)`, async () => {
    await asked();
    return (await a.ui.evaluate<string | null>(HELP_TAG_EXPR)) === 'compose-say-mixed';
  }, W, async () => `${await a.ui.evaluate<string | null>(HELP_TAG_EXPR)}: ${await text(a.ui, 'help-line')}`);
  const said = (await text(a.ui, 'help-line')) ?? '';
  for (const end = Date.now() + CROSSING_HOLD_MS; Date.now() < end; await new Promise((r) => setTimeout(r, 250))) await asked();
  const written = [...await outIds()].filter((id) => !before.has(id));
  if (written.length) throw new Error(`${a.name}: the send to two services was refused on the screen, and the core queued ${written.join(', ')}`);
  await goTo(a.ui, 'MSG-OUTBOX');
  return `refused on COMPOSE before any question (compose-say-mixed: ${said}); no question within ${CROSSING_HOLD_MS} ms; the core's out rows unchanged`;
}

export async function composeTo(a: Station, b: Station, subject: string, remarks: string, W: number, transport?: 'arq' | 'non-arq'): Promise<{ id: string; note: string }> {
  // A fresh form every time. COMPOSE puts the cursor in To only when it opens (Compose.tsx, its mount effect); after a
  // send it keeps its screen, empties its fields and leaves the cursor where it was; and opening the screen it shows
  // does nothing (state/frame.ts, 'open'). So a COMPOSE left showing by an earlier send is left first (choice 6,
  // 2026-12-01: the ALE leg's second message waited 60 s for the To field's focus).
  await frameUp(a, W);
  if ((await screenId(a.ui)) === 'MSG-COMPOSE') await goTo(a.ui, 'MSG-OUTBOX');
  await goTo(a.ui, 'MSG-COMPOSE');
  await until(`${a.name}: COMPOSE's To field has the focus`, () => a.ui.evaluate<boolean>(`document.activeElement === document.querySelector(${JSON.stringify(sel('f-to_station'))})`), W);
  await a.ui.type(b.addr);
  await a.ui.key('Tab');
  await a.ui.type(subject);
  await a.ui.key('Tab');
  await a.ui.type(remarks);
  if (transport) {
    const control = 'document.querySelector("#f-transport")';
    const focused = () => a.ui.evaluate<boolean>(`document.activeElement === ${control}`);
    for (let i = 0; i < 30 && !(await focused()); i++) await a.ui.key('Tab');
    if (!(await focused())) throw new Error('COMPOSE transport picker is unavailable');
    await a.ui.key('Home');
    await a.ui.key('ArrowDown');
    if (transport === 'non-arq') await a.ui.key('ArrowDown');
    await until('COMPOSE has the requested transport', async () =>
      await a.ui.evaluate<string>(`${control}?.value`) === transport, W);
  }
  const queued = new RegExp(`${a.name}-\\d+`);
  // An id the help line names before the send is an earlier one, never this message's.
  const stale = (await text(a.ui, 'help-line'))?.match(queued)?.[0];
  let asked: AskedLine[] = [];
  const note = await composeSend(a.ui, a.name, W, async () => { asked = await a.ui.evaluate<AskedLine[]>(QUESTION_LINES_EXPR); });
  const help = await until(`${a.name}: the help line names the queued message`, async () => {
    const m = (await text(a.ui, 'help-line'))?.match(queued);
    return m && m[0] !== stale ? m : null;
  }, W, () => text(a.ui, 'help-line'));
  return { id: help[0], note: `${note}; ${await questionNames(a, help[0], asked)}` };
}

/**
 * B receipts A's message id from its screens, as the round trip's B steps do: MSG-INBOX once the core has it in,
 * the row, MSG-VIEW (from A), K and y. The receipt's own out id, as the message names it.
 */
export async function receiptFromScreen(b: Station, a: Station, id: string, W: number): Promise<string> {
  await goTo(b.ui, 'MSG-INBOX');
  const got = await until(`${b.name}: the core has ${id} in`, () => listRow(b, 'in', id), W);
  await until(`${b.name}: MSG-INBOX row ${id} shows the core's state`, async () => (await row(b.ui, 'MSG-INBOX', id))?.state === rowState(got), W, () => row(b.ui, 'MSG-INBOX', id));
  await select(b, 'MSG-INBOX', id);
  await b.ui.key(SCREEN_KEYS['MSG-INBOX'].read.key);
  await until(`${b.name}: MSG-VIEW opens`, async () => (await screenId(b.ui)) === 'MSG-VIEW', W, () => screenId(b.ui));
  // The view is this message's (View.tsx's title names its id), not one an earlier receipt left open.
  const title = () => b.ui.evaluate<string | null>(`document.querySelector(${JSON.stringify(`${sel('screen-MSG-VIEW')} h1`)})?.textContent ?? null`);
  await until(`${b.name}: MSG-VIEW is ${id}'s`, async () => isViewOf(await title(), id), W, title);
  await until(`${b.name}: MSG-VIEW shows it is from ${a.addr}`, async () => (await text(b.ui, 'view-from'))?.includes(a.addr), W, () => text(b.ui, 'view-from'));
  await b.ui.key(SCREEN_KEYS['MSG-VIEW'].gotItReceipt.key);
  await yes(b.ui, receiptQuestion());
  const kept = await until(`${b.name}: ${id} names its receipt`, async () => (await listRow(b, 'in', id))?.receipt_id, W, () => listRow(b, 'in', id));
  return String(kept);
}

// ---- the ALE leg's 6c: a message by STANAG 5066 ARQ on the link (tools/ale_leg.py; docs/test-procedure.md, 4a) ------
/** The core's event lines for a frame that goes with ARQ, and for the node's confirm of the link transfer (phoenix_nest_mars
 * src/appliance-core/src/gale_key.cpp: send, "goes with ARQ"; on_sis, "5066 ARQ confirmed the link transfer"). The confirm proves the next-hop transfer only; delivery
 * to the far client is proved by the far station's receipt. */
export const ARQ_GOES = 'goes with ARQ';
export const ARQ_CONFIRMED = '5066 ARQ confirmed the link transfer';
/** COMPOSE's text for 6c: long enough that the message is at least 3 data frames of the node's 200 (max_segment). */
export const ARQ_REMARKS = Array.from({ length: 20 }, (_, i) => `ARQ LINE ${String.fromCharCode(65 + (i % 26))} QUICK BROWN FOX`).join(' ');

export const ARQ_STEPS = [
  'both stations up',
  'A sends to B',
  "A's MSG-VIEW: it goes with ARQ",
  "B's inbox shows it",
  "B's MSG-VIEW: the text whole and in order",
  // the receipt at once, before A's read of the confirm: the link stays busy, well inside the node's link_idle_ms
  // (28 s) and ale-link's Twa (30 s)
  'B sends the receipt',
  "A's MSG-VIEW: ARQ confirmed the link transfer",
  "B's MSG-VIEW: ARQ confirmed the receipt's link transfer",
  "A's outbox shows the receipt",
] as const;

/** A tab of MSG-VIEW on s's row id in screen, as the operator opens it: the row, Enter, Right to the tab. Its text.
 * MSG-VIEW reads the message once, on opening. */
export async function viewEvents(s: Station, screen: string, id: string, W: number, want: (typeof VIEW_TABS)[number] = 'EVENTS'): Promise<string | null> {
  if ((await screenId(s.ui)) === 'MSG-VIEW') await goTo(s.ui, screen === 'MSG-OUTBOX' ? 'MSG-INBOX' : 'MSG-OUTBOX');
  await goTo(s.ui, screen);
  await until(`${s.name}: ${screen} shows ${id}`, async () => !!(await row(s.ui, screen, id)), W, () => row(s.ui, screen, id));
  await select(s, screen, id);
  await s.ui.key(SCREEN_KEYS[screen as 'MSG-OUTBOX'].read.key);
  const title = () => s.ui.evaluate<string | null>(`document.querySelector(${JSON.stringify(`${sel('screen-MSG-VIEW')} h1`)})?.textContent ?? null`);
  await until(`${s.name}: MSG-VIEW opens on ${id}`, async () => (await screenId(s.ui)) === 'MSG-VIEW' && isViewOf(await title(), id), W, title);
  const tab = () => s.ui.evaluate<string | null>(`document.querySelector(${JSON.stringify(sel('view-pane'))})?.dataset.tab ?? null`);
  for (let i = 0; i < VIEW_TABS.length && (await tab()) !== want; i++) await s.ui.key(SCREEN_KEYS['MSG-VIEW'].nextTab.key);
  await until(`${s.name}: MSG-VIEW on its ${want} tab`, async () => (await tab()) === want, W, tab);
  return text(s.ui, 'view-pane');
}

/** Wait until MSG-VIEW's EVENTS on s's row id shows phrase, opening the view again each time (it reads once). */
export async function waitEvents(s: Station, screen: string, id: string, phrase: string, W: number,
  failOn: (m: Msg | undefined) => void = () => undefined): Promise<string> {
  let last: string | null = null;
  const end = Date.now() + W;
  return until(`${s.name}: MSG-VIEW's EVENTS on ${id} shows "${phrase}"`, async () => {
    const out = screen === 'MSG-OUTBOX' ? await withReason(s, await listRow(s, 'out', id)) : undefined;
    failOn(out);
    last = await viewEvents(s, screen, id, Math.max(1000, end - Date.now()));
    if (last?.includes(phrase)) return last;
    // A local SIS submission can ride established ARQ. Only the node knows
    // the air route. A delivered row can also precede the view's refresh.
    if (phrase === ARQ_CONFIRMED && out && rowState(out) === 'sent' && last !== null && !last.includes(ARQ_GOES)) {
      throw new Error('Core reports Sent and MSG-VIEW lacks the ARQ events. Check the controller route and node confirmation.');
    }
    await new Promise((r) => setTimeout(r, 1500));
    return null;
  }, W, async () => last);
}

/**
 * 6c: one message from A to B with ARQ on the ALE link, read from the screens at both ends (Alex, 2026-12-01: the ALE
 * leg is a walk): A sends from MSG-COMPOSE a text of at least 3 data frames; A's MSG-VIEW (EVENTS) says it goes with
 * ARQ, B's MSG-INBOX shows it and its MSG-VIEW (TEXT) holds the text whole, B receipts it at once (K, y), A's
 * MSG-VIEW says the 5066 node confirmed the link transfer (the next hop only, not delivery), B's MSG-VIEW of the
 * receipt says the same, and A's MSG-OUTBOX shows the receipt, which proves delivery. Each wait is capped (W, ROADMAP 4.1 rule 5) and fails at once on a final state.
 */
export async function arqTrip(a: Station, b: Station, o: RoundTripOptions): Promise<RoundTripResult> {
  const steps: StepResult[] = [];
  let id: string | null = null;
  let receiptId: string | null = null;
  const W = o.waitMs;
  const factor = o.arqAirFactor ?? 1;
  if (!Number.isSafeInteger(factor) || factor < 1) throw new Error("invalid ARQ airtime factor");
  const air = W * factor;
  // The confirm waits end on the node's confirm (EVENTS) or reject (a final state). Only the runner's observation
  // timeout bounds them, and it is never a protocol verdict.
  const observeWait = (ms?: number) => {
    if (ms !== undefined && (!Number.isSafeInteger(ms) || ms <= 0)) throw new Error("invalid ARQ observation timeout");
    return ms ?? air;
  };
  const waitConfirm = async (s: Station, id: string, ms: number, failOn: (m: Msg | undefined) => void): Promise<string> => {
    try {
      return await waitEvents(s, 'MSG-OUTBOX', id, ARQ_CONFIRMED, ms, failOn);
    } catch (e) {
      const text = e instanceof Error ? e.message : String(e);
      if (!text.includes(`shows "${ARQ_CONFIRMED}": not within`)) throw e;
      const last = await listRow(s, 'out', id).catch(() => undefined);
      throw new Error(`${s.name}: MSG-VIEW's EVENTS on ${id} shows "${ARQ_CONFIRMED}": observation timeout after ${ms} ms `
        + `(runner policy, not protocol); last request state: ${last ? rowState(last) : 'unread'}`);
    }
  };
  const setup = o.arqSetupMs ?? 0;
  if (!Number.isSafeInteger(setup) || setup < 0 || setup > CAP_MS) throw new Error("invalid ARQ setup wait");
  const inboxWait = setup + air;
  const final = (who: Station) => (m: Msg | undefined) => failFast(who.name, m);
  const body: Record<(typeof ARQ_STEPS)[number], () => Promise<string | void>> = {
    'both stations up': async () => {
      for (const s of [a, b]) await frameUp(s, W);
    },
    'A sends to B': async () => {
      const remarks = o.remarks ?? ARQ_REMARKS;
      const transport = o.nonArq ? 'non-arq' : o.sisDelivery || o.arqLinkGone ? 'arq' : undefined;
      const sentAs = await composeTo(a, b, o.subject, remarks, W, transport);
      id = sentAs.id;
      return `sent from MSG-COMPOSE as ${id}, its text ${remarks.length} characters${sentAs.note}`;
    },
    "A's MSG-VIEW: it goes with ARQ": async () => {
      await waitEvents(a, 'MSG-OUTBOX', id!, ARQ_GOES, W, final(a));
      return `EVENTS: "${ARQ_GOES}"`;
    },
    "B's inbox shows it": async () => {
      await goTo(b.ui, 'MSG-INBOX');
      const got = await until(`${b.name}: the core has ${id} in`, async () => {
        const incoming = await listRow(b, 'in', id!);
        if (!incoming && inboxWait > W) final(a)(await withReason(a, await listRow(a, 'out', id!)));
        return incoming;
      }, inboxWait);
      await until(`${b.name}: MSG-INBOX row ${id} shows the core's state`, async () => (await row(b.ui, 'MSG-INBOX', id!))?.state === rowState(got), W, () => row(b.ui, 'MSG-INBOX', id!));
      return `data-state ${rowState(got)}`;
    },
    "B's MSG-VIEW: the text whole and in order": async () => {
      // The text as sent, every character in its place; the core's form may break its lines, so spaces and line
      // ends are not compared.
      const sent = (o.remarks ?? ARQ_REMARKS).replace(/\s+/g, '');
      const shown = ((await viewEvents(b, 'MSG-INBOX', id!, W, 'TEXT')) ?? '').replace(/\s+/g, '');
      if (!shown.includes(sent)) {
        throw new Error(`${b.name}: MSG-VIEW's TEXT on ${id} does not hold the text as sent (${sent.length} characters but `
          + `spaces; the view holds ${shown.length}${shown ? `, from "${shown.slice(0, 40)}"` : ''})`);
      }
      return `TEXT holds the ${sent.length} characters sent (but spaces), in order`;
    },
    "A's MSG-VIEW: ARQ confirmed the link transfer": async () => {
      await waitConfirm(a, id!, observeWait(o.arqMessageObserveMs), final(a));
      return `EVENTS: "${ARQ_CONFIRMED}"`;
    },
    'B sends the receipt': async () => {
      receiptId = await receiptFromScreen(b, a, id!, W);
      return `queued from MSG-VIEW (K, y) as ${receiptId}`;
    },
    "B's MSG-VIEW: ARQ confirmed the receipt's link transfer": async () => {
      const ev = await waitConfirm(b, receiptId!, observeWait(o.arqReceiptObserveMs), final(b));
      return `EVENTS: "${ARQ_CONFIRMED}"${ev.includes(ARQ_GOES) ? `, after "${ARQ_GOES}"` : ''}`;
    },
    "A's outbox shows the receipt": async () => {
      await goTo(a.ui, 'MSG-OUTBOX');
      await waitOut(a, id!, (x) => x.receipted === true, `${a.name}: the core has the receipt for ${id}`, air, receiptId ? [[b, receiptId]] : []);
      await until(`${a.name}: MSG-OUTBOX row ${id} shows the receipt`, async () => (await row(a.ui, 'MSG-OUTBOX', id!))?.receipted === 'true', W, () => row(a.ui, 'MSG-OUTBOX', id!));
      return `receipted (B sent ${receiptId})`;
    },
  };
  const linkGone = SIS_STEP_LINK_GONE;
  const delivered = SIS_STEP_DELIVERED;
  const locallySent = SIS_STEP_SENT;
  const expectState = async (s: Station, msg: string, state: string, label: string) => {
    await goTo(s.ui, 'MSG-OUTBOX');
    await waitOut(s, msg, (m) => {
      const actual = rowState(m);
      if (state === 'sent' && actual === 'delivered') throw new Error('non-ARQ message claims delivery');
      return actual === state;
    }, label, W);
    await until(label, async () => {
      const shown = await row(s.ui, 'MSG-OUTBOX', msg);
      return shown?.state === state && shown.text.includes(label);
    }, W, () => row(s.ui, 'MSG-OUTBOX', msg));
  };
  const check = {
    ...body,
    [delivered]: async () => {
      await expectState(a, id!, 'delivered', words('out-state-delivered'));
      await expectState(b, receiptId!, 'delivered', words('out-state-delivered'));
    },
    [locallySent]: async () => {
      await expectState(a, id!, 'sent', words('out-state', { word: words('out-state-sent'), state: 'SENT' }));
      // Sent is not enough: the row must never claim delivery, in the core's row or on OUTBOX, for
      // NON_ARQ_DWELL_MS after it showed Sent (stage 4 item 5: a non-ARQ send is Sent, never Delivered).
      const end = Date.now() + NON_ARQ_DWELL_MS;
      do {
        const m = await listRow(a, 'out', id!);
        if (m && (rowState(m) === 'delivered' || m.delivered === true))
          throw new Error(`non-ARQ message claims delivery in the core's row (${rowState(m)}, delivered ${String(m.delivered)})`);
        const shown = await row(a.ui, 'MSG-OUTBOX', id!);
        if (!shown) throw new Error('OUTBOX no longer shows the non-ARQ message');
        if (shown.state === 'delivered' || /delivered/i.test(shown.text) || shown.text.includes(words('out-state-delivered')))
          throw new Error(`OUTBOX shows the non-ARQ message as delivered: ${shown.text}`);
        await sleep(250);
      } while (Date.now() < end);
      return `Sent, and not Delivered for ${NON_ARQ_DWELL_MS / 1000} s after`;
    },
    [linkGone]: async () => {
      await goTo(a.ui, 'MSG-OUTBOX');
      const failed = await until('the ARQ request fails', async () => {
        const m = await listRow(a, 'out', id!);
        const state = m && rowState(m);
        if (state && ['sent', 'acked', 'unacked', 'delivered'].includes(state))
          throw new Error(`ARQ request fell back to a plain frame (${state})`);
        return state === 'failed' && m;
      }, W, () => listRow(a, 'out', id!));
      if (!failed) throw new Error('missing failed message');
      await until('OUTBOX shows the failed ARQ send',
        async () => (await row(a.ui, 'MSG-OUTBOX', id!))?.state === 'failed', W);
      const events = await viewEvents(a, 'MSG-OUTBOX', id!, W);
      if (!events?.includes('no ALE link is up')) throw new Error('missing ALE link failure in MSG-VIEW');
    },
  };
  let required: readonly (keyof typeof check)[] = ARQ_STEPS;
  if (o.arqLinkGone) required = [ARQ_STEPS[0], ARQ_STEPS[1], linkGone];
  else if (o.nonArq) required = [ARQ_STEPS[0], ARQ_STEPS[1], ARQ_STEPS[3], ARQ_STEPS[4], locallySent];
  else if (o.sisDelivery) required = [...ARQ_STEPS, delivered];
  else if (o.arqDataOnly) required = ARQ_STEPS.filter((name) =>
    name !== 'B sends the receipt' && name !== "B's MSG-VIEW: ARQ confirmed the receipt's link transfer"
      && name !== "A's outbox shows the receipt");
  for (const [n, name] of required.entries()) {
    const t0 = Date.now();
    try {
      if (o.breakAt === name) throw new Error(`made to fail on purpose (breakAt "${name}"): the self-check that a failure leaves captures`);
      const note = await check[name]();
      steps.push({ name, ok: true, ms: Date.now() - t0, ...(note ? { note } : {}) });
    } catch (e) {
      const captures = await captureBoth(a, b, join(o.dir, `${String(n + 1).padStart(2, '0')}-failed`));
      steps.push({ name, ok: false, ms: Date.now() - t0, error: e instanceof Error ? e.message : String(e), captures });
      break;
    }
  }
  return { ok: steps.length === required.length && steps.every((s) => s.ok), a: a.name, b: b.name, adapters: { a: a.ui.kind, b: b.ui.kind }, id, steps, calls: [] };
}

/** One frame on an ALE link at a station, as its core reports it: its own message or receipt gone out, or one in. */
export interface KeepFrame {
  station: 'A' | 'B';
  own: boolean;
  what: string;
  /** When the core first reported it (Date.now() on the runner's host), read every KEEP_POLL_MS. */
  at_ms: number;
}

export interface KeepResult extends RoundTripResult {
  frames: KeepFrame[];
}

/**
 * keepLink's hooks for the ALE leg: done, once the traffic is over (the leg's r then needs the kiosks, so the runner
 * lets its relays go here, at once after the last exchange, so the leg can check both nodes before r); ended, polled
 * until it says the leg has pressed r, while each core is still read, so the frames reach r; endCapMs, the most that
 * wait takes; waits, the exchange's bounds (KEEP_WAITS; a test gives shorter ones).
 */
export interface KeepHooks {
  done?: () => Promise<void>;
  ended?: () => Promise<boolean>;
  endCapMs?: number;
  waits?: Partial<KeepWaits>;
}

/**
 * The bounds of one exchange (A's message k, B's receipt for it). A sends message k+1 once the receipt for message k
 * is in at A, or once the exchange is known lost, or at receiptMs after message k went out, whichever comes first, so
 * the link never waits on a loss and the worst gap between frames stays under Twa (30 s): lostAtBMs, message k not in
 * at B this long after it went out (lost on the air); receiptAirMs, B's receipt went out this long ago and A has not
 * matched it to the message; and a receipt row of B's in a final state.
 */
export interface KeepWaits {
  receiptMs: number;
  lostAtBMs: number;
  receiptAirMs: number;
}
export const KEEP_WAITS: KeepWaits = { receiptMs: 25_000, lostAtBMs: 10_000, receiptAirMs: 8_000 };

export const KEEP_POLL_MS = 1000;
const sleep = (ms: number) => new Promise<void>((r) => setTimeout(r, Math.max(0, ms)));

/** One exchange: A's message k, sent as id; outAt, when A's core first had it out; lost, why A gave up on it. */
interface Exchange { k: number; id: string; outAt?: number; lost?: string }

/**
 * Traffic that keeps an ALE link up (the ALE leg's 6b; MIL-STD-188-141B A.5.5.3.5.2, Twa), strictly alternating as
 * an ARQ exchange does: A sends a short message to B from MSG-COMPOSE; B receipts it from its screens as it comes in;
 * A sends the next only once that receipt is in at A, or the exchange is known lost, or the bound (KeepWaits) has
 * passed. So one station keys at a time, and neither keys into the other's burst (choice 6, 2026-12-01: Gangleri's
 * receipt and Har's next message were ordered 0.09 s apart, each into a channel that read clear). That avoids the
 * case in the test; it does not fix it: two stations ordering within their order-to-audio start-up (0.3 to 0.5 s)
 * both read clear, and the ARQ above the link must recover from it (docs/test-procedure.md, 4a, 6b).
 *
 * The sending goes on until untilMs, the last exchange finishing past it; then done runs at once. Each send, each
 * going out, each receipt and each receipt's coming back is a step; only a send that fails stops the sending, and a
 * lost exchange is a FAIL and the next goes on. Meanwhile each core is read every KEEP_POLL_MS for when each frame
 * went out or came in (frames), row by row, every row every read, a row in a final state noted and never ending the
 * read, until the leg's r (ended).
 */
export async function keepLink(a: Station, b: Station, o: RoundTripOptions, untilMs: number, hooks: KeepHooks = {},
  calls: CallLog[] = []): Promise<KeepResult> {
  const W = o.waitMs;
  const waits: KeepWaits = { ...KEEP_WAITS, ...hooks.waits };
  const steps: StepResult[] = [];
  const frames: KeepFrame[] = [];
  const exs: Exchange[] = [];
  const receipts = new Map<string, string>();  // A's message id: B's receipt's out id
  const finals = new Map<string, string>();    // a row in a final state: "<station>: <id> is <state> (<error>)"
  let failed = false;
  let sending = true;
  const step = async (name: string, fn: () => Promise<string | void>, stops = true) => {
    const t0 = Date.now();
    try {
      const note = await fn();
      steps.push({ name, ok: true, ms: Date.now() - t0, ...(note ? { note } : {}) });
    } catch (e) {
      if (stops) failed = true;
      const error = e instanceof Error ? e.message : String(e);
      const n = steps.length + 1;
      steps.push({ name, ok: false, ms: Date.now() - t0, error });  // first, so the run stops at once
      steps[n - 1].captures = await captureBoth(a, b, join(o.dir, `${String(n).padStart(2, '0')}-failed`));
    }
  };
  const seen = new Set<string>();
  const note = (station: 'A' | 'B', own: boolean, what: string, key: string) => {
    if (seen.has(key)) return;
    seen.add(key);
    frames.push({ station, own, what, at_ms: Date.now() });
  };
  const finalOf = (who: string, m: Msg | undefined) => {
    try {
      failFast(who, m);
    } catch (e) {
      if (m && !finals.has(`${who} ${m.id}`)) finals.set(`${who} ${m.id}`, e instanceof Error ? e.message : String(e));
    }
  };
  const rows = async (s: Station, dir: 'in' | 'out') =>
    ((await s.api.call('list', { dir, include_processed: 'Y', limit: '200' })).messages as Msg[]) ?? [];
  // One read of both cores; each list read on its own, so one that fails leaves the others' rows noted.
  const watch = async () => {
    const [ao, bi, bo] = await Promise.all([rows(a, 'out'), rows(b, 'in'), rows(b, 'out')].map((p) => p.catch(() => null)));
    for (const ex of exs) {
      const m = ao?.find((x) => x.id === ex.id);
      finalOf(a.name, m);
      if (m && wentOut(m)) {
        ex.outAt ??= Date.now();
        note('A', true, `message ${ex.k} went out`, `ao ${ex.id}`);
      }
      if (m && m.receipted === true) note('A', false, `the receipt for message ${ex.k} came in`, `ar ${ex.id}`);
      if (bi?.some((x) => x.id === ex.id)) note('B', false, `message ${ex.k} came in`, `bi ${ex.id}`);
      const rid = receipts.get(ex.id);
      const r = rid ? bo?.find((x) => x.id === rid) : undefined;
      finalOf(b.name, r);
      if (r && wentOut(r)) note('B', true, `the receipt for message ${ex.k} went out`, `bo ${ex.id}`);
    }
  };
  let watching = true;
  const watcher = (async () => {
    while (watching) {
      await watch().catch(() => undefined);
      await sleep(KEEP_POLL_MS);
    }
  })();
  const firstSeen = new Map<string, number>();  // B's receipt id: when it was first seen out
  // The receipt for ex at A, or why A stops waiting for it (thrown; the exchange is over).
  const receiptBack = async (ex: Exchange): Promise<string> => {
    const outAt = ex.outAt ?? Date.now();
    return until(`${a.name}: the receipt for ${ex.id} (message ${ex.k}) in, within ${waits.receiptMs} ms of it going out`, async () => {
      const m = await listRow(a, 'out', ex.id);
      if (m?.receipted === true) return 'in';
      const since = Date.now() - outAt;
      if (since > waits.lostAtBMs && !(await listRow(b, 'in', ex.id))) {
        throw new Error(`${ex.id} not in at ${b.name} ${waits.lostAtBMs} ms after it went out: lost on the air`);
      }
      const rid = receipts.get(ex.id);
      const r = rid ? await withReason(b, await listRow(b, 'out', rid)) : undefined;
      if (r) failFast(b.name, r);  // the receipt failed at B: the exchange is over
      if (rid && r && wentOut(r)) {
        if (!firstSeen.has(rid)) firstSeen.set(rid, Date.now());
        if (Date.now() - firstSeen.get(rid)! > waits.receiptAirMs) {
          const why = await receiptLog(a, rid);
          throw new Error(`${b.name}'s receipt ${rid} went out ${waits.receiptAirMs} ms ago but ${a.name} has not matched it to ${ex.id}`
            + (why ? `; ${a.name}'s core on the receipt: ${why}` : ''));
        }
      }
      return null;
    }, waits.receiptMs, async () => ({ a: await listRow(a, 'out', ex.id), b_receipt: receipts.get(ex.id) ?? null }));
  };
  const sender = (async () => {
    for (let k = 1; !failed && Date.now() < untilMs; k++) {
      await step(`A sends message ${k} to B`, async () => {
        if (o.send === 'api') {  // as roundTrip: a pair with no key calls sends through the line API
          const r = await a.api.call('compose_send', { template: 'GENADMIN_SIMPLE', service: o.service, routing: b.addr, to: b.addr, subj: `${o.subject} ${k}`, remarks: 'LINK TRAFFIC' });
          if (r.ok !== true) throw new Error(`${a.name} compose_send: ${String(r.error)}`);
          exs.push({ k, id: String(r.id) });
          return `sent through the line API as ${String(r.id)}`;
        }
        const got = await composeTo(a, b, `${o.subject} ${k}`, 'LINK TRAFFIC', W);
        exs.push({ k, id: got.id });
        // Off COMPOSE, as the round trip goes on to its outbox: the next message opens a fresh form.
        await goTo(a.ui, 'MSG-OUTBOX');
        return `sent from MSG-COMPOSE as ${got.id}${got.note}`;
      });
      const ex = exs[exs.length - 1];
      if (failed || !ex || ex.k !== k) break;
      let out = false;
      await step(`A's message ${k} went out`, async () => {
        const m = await waitOut(a, ex.id, wentOut, `${a.name}: the core has ${ex.id} out (${WENT_OUT.join(', ')})`, W);
        ex.outAt ??= Date.now();
        out = true;
        return `data-state ${rowState(m)}`;
      }, false);
      if (!out) {
        ex.lost = `${a.name}'s message ${ex.id} did not go out`;
        continue;
      }
      await step(`the receipt for message ${k} came in at A`, async () => {
        try {
          await receiptBack(ex);
        } catch (e) {
          ex.lost = e instanceof Error ? e.message : String(e);
          throw new Error(`${ex.lost}; ${a.name} sends the next`);
        }
        return `${Math.round((Date.now() - ex.outAt!) / 1000)} s after it went out`;
      }, false);
    }
    sending = false;
  })();
  const receiver = (async () => {
    for (let n = 0; ;) {
      const ex = exs[n];
      if (!ex) {
        if (!sending) break;
        await sleep(200);
        continue;
      }
      n++;
      await step(`B receipts message ${ex.k}`, async () => {
        // Only a message B has: one A has given up on (lost, or never out) is not waited for.
        await until(`${b.name}: the core has ${ex.id} in`, async () => {
          if (await listRow(b, 'in', ex.id)) return true;
          if (ex.lost) throw new Error(`${b.name}: ${ex.id} never came in: ${ex.lost}`);
          return null;
        }, W, () => listRow(b, 'in', ex.id));
        if (o.receipt === 'api') {
          const r = await b.api.call('qsl', { id: ex.id, send: 'Y' });
          if (r.ok !== true || r.sent !== true) throw new Error(`${b.name} qsl send=Y: ${String(r.error ?? r.not_sent ?? 'not sent')}`);
          receipts.set(ex.id, String(r.out_id));
          return `${ex.id} in; its receipt queued through the line API as ${String(r.out_id)}`;
        }
        const rid = await receiptFromScreen(b, a, ex.id, W);
        receipts.set(ex.id, rid);
        return `${ex.id} in; its receipt queued from MSG-VIEW (K, y) as ${rid}`;
      }, false);
    }
  })();
  await Promise.all([sender, receiver]);
  // The traffic is over: the kiosks go at once, so the leg can check both nodes before r.
  if (hooks.done) await hooks.done();
  const ends = (async () => {
    if (!hooks.ended) return;
    const end = Date.now() + (hooks.endCapMs ?? 120_000);
    while (Date.now() < end && !(await hooks.ended())) await sleep(250);
  })();
  if (!failed) {
    await step("every message of A's and every receipt of B's went out", async () => {
      const ids = exs.map((x) => x.id);
      await until('each message and each receipt out (sent, acked or unacked), or in a final state', async () => {
        await watch();
        return ids.every((id) => seen.has(`ao ${id}`) || finals.has(`${a.name} ${id}`))
          && [...receipts].every(([id, rid]) => seen.has(`bo ${id}`) || finals.has(`${b.name} ${rid}`));
      }, W, async () => ({ out: [...seen].filter((x) => x.startsWith('ao ') || x.startsWith('bo ')).length, of: exs.length + receipts.size }));
      if (finals.size) throw new Error([...finals.values()].join('; '));
      return `${exs.length} messages and ${receipts.size} receipts`;
    });
  }
  await ends;
  watching = false;
  await watcher;
  await watch().catch(() => undefined);
  frames.sort((x, y) => x.at_ms - y.at_ms);
  return { ok: !failed && steps.length > 0 && steps.every((s) => s.ok), a: a.name, b: b.name,
    adapters: { a: a.ui.kind, b: b.ui.kind }, id: exs[0]?.id ?? null, steps, calls, frames };
}

/**
 * The round trip both ways (stage 3's done-when): A to B, then the same from B to A, each with its
 * receipt. Leg 2 runs only after leg 1 passed, and skips the book (leg 1 put each station in the other's).
 * One result: each step named by its leg; the captures of each leg under dir/leg1 and dir/leg2.
 */
export async function bothWays(a: Station, b: Station, o: RoundTripOptions, calls: CallLog[] = [],
  trip: typeof roundTrip = roundTrip): Promise<RoundTripResult> {
  const leg1 = await trip(a, b, { ...o, dir: join(o.dir, 'leg1'), subject: `${o.subject} LEG1` }, calls);
  const legs = [['leg 1', leg1]] as [string, RoundTripResult][];
  if (leg1.ok) {
    // breakAt "leg 2: <step>" breaks that step of leg 2 (the self-check); any other breakAt is leg 1's.
    const { breakAt, ...rest } = o;
    const two = breakAt?.startsWith('leg 2: ') ? { breakAt: breakAt.slice(7) } : {};
    const leg2 = await trip(b, a, { ...rest, ...two, book: false, dir: join(o.dir, 'leg2'), subject: `${o.subject} LEG2` }, calls);
    legs.push(['leg 2', leg2]);
  }
  const steps = legs.flatMap(([n, r]) => r.steps.map((x) => ({ ...x, name: `${n}: ${x.name}` })));
  return { ok: legs.length === 2 && legs.every(([, r]) => r.ok), a: a.name, b: b.name, adapters: leg1.adapters, id: leg1.id, steps, calls };
}

/** The result as a few lines, for a log or a PR. */
export function resultText(r: RoundTripResult): string {
  const lines = [`round trip ${r.a} (${r.adapters.a}) -> ${r.b} (${r.adapters.b}): ${r.ok ? 'PASS' : 'FAIL'}${r.id ? `, message ${r.id}` : ''}`];
  for (const s of r.steps) lines.push(`  ${s.ok ? 'ok  ' : 'FAIL'} ${s.name} (${s.ms} ms)${s.note ? `: ${s.note}` : ''}${s.error ? `: ${s.error}` : ''}`);
  const failed = r.steps.find((s) => !s.ok);
  if (failed?.captures) lines.push(`  captures: ${failed.captures.join(', ')}`);
  lines.push(`  ${r.calls.length} API calls, every ok reply checked against core-api.json`);
  return lines.join('\n');
}

