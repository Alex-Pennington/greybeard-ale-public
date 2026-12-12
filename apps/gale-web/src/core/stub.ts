// A stub core for dev and tests (spec section 5): it answers every call in api.ts from
// made-up fixtures. Calls are AAM49x and invented; no frequency, dial, channel or address
// appears anywhere. Selected by ?stub=1 in dev builds only (src/core/connect.ts); a
// production build never contains it.

import { REQUEST_TIMEOUT_MS } from './client';
import { scrub, scrubReply } from './secrets';
import type { CoreReply, CoreRequest, LinkState, Status, Transport } from './types';
import { airFrames, airPost } from './stub-air';
import { StubTuner, TUNER_CMDS } from './stub-tuner';
import { StubGuide, type HelpStatus } from './stub-guide';
import { StubRadio } from './stub-radio';
import { StubRx } from './stub-rx';
import { StubAudio } from './stub-audio';
import { StubSettings } from './stub-settings';
import { callList, stationRule, stationOrRiList, stationProblem } from './addresses';
import { StubForms } from './stub-forms';
import { StubSteps } from './stub-steps';
import { StubNets } from './stub-nets';
import { StubAle } from './stub-ale';
import { StubRoundtrip } from './stub-roundtrip';
import { bookKey } from './records';
import { CANCEL_FROM, HOLD_FROM, RELEASE_FROM, REQUEUE_FROM } from './outbox-states';
import { firstTable, STATION_LOG, TABLES, tableOf } from './stub-tables';

export const STUB_STATION = 'AAM491';
/** As the real core names its gale-tx route: `greybeard-ale 110a <mode> via <tx program>`. */
export const STUB_ROUTE = 'greybeard-ale 110a 600S via gale-tx';
const AIR_SERVICE = firstTable((table) => table.transmit && table.automatic_modes.includes('ale')).service;

/**
 * An in-box or out-box row as the real core's `list` gives it (checked against appliance-core
 * 76390b1): no subject and no text on the row; `get` carries the text.
 */
export interface Row {
  record: number;
  id: string;
  direction: 'in' | 'out';
  /** The core's DTG as it stores it: received ones as the heading's DDDHHMM. */
  dtg: string;
  prec: string;
  from: string;
  to: string;
  serial: string;
  type: string;
  /** Workflow or forwarding label. */
  state: string;
  /** received, or for traffic out: queued, sending, sent, acked, failed, held, cancelled, expired. */
  core_state: string;
  mine: boolean;
  read: boolean;
  processed: boolean;
  discarded: boolean;
  delivered: boolean;
  delivery_state?: 'forward_queued' | 'next_hop_receipted' | 'unconfirmed';
  format_error: boolean;
  enciphered: boolean;
  tag: string;
  corrected: boolean;
  created_at: number;
  qsl: string[];
  /** Not on the row the core lists: get's messages[0].body. */
  body: string;
  corrected_text: string;
  attempts: number;
  events: { seq: number; ts: number; text: string }[];
  /** A modem decode, flagged UNVERIFIED (80f5721): `unverified: true` on its list, get and search rows. */
  unverified?: boolean;
  /**
   * The message's service (the core's docs/api.md, "Services"): its destination's, or the one its
   * send named. The rows the practice traffic starts with name none and are the station log's
   * service (stub-tables.ts STATION_LOG). list and get give it as `service`, and as `world` for
   * one release.
   */
  service?: string;
  /**
   * The receipt K queued for this in-box row (core receipt fix 7a715fc): its out id, "" when none.
   * With one, the row takes no receipt; an n clears it.
   */
  receipt_id?: string;
  /** The frame's own acknowledgement and why (7a715fc): "" when there is none. */
  frame_ack?: string;
  frame_ack_reason?: string;
  /**
   * The receipt back (the core's final receipt-back contract, as the core Tyr relayed it 2026-11-30):
   * an out row is receipted when the other station's receipt for it came in. by is the station that
   * sent it, at Unix seconds UTC (a number), receipt_id the receipt's own row (CHAT-... for a plain
   * receipt); that row names the out id in receipt_for. state stays as the link left it.
   */
  receipted?: boolean;
  receipt?: { by: string; at: number; receipt_id: string } | null;
  receipt_for?: string;
  /** The air (?air=): a message received over it, the sender's own out id; a receipt queued for one, that id. */
  remoteOutId?: string;
  airReceiptFor?: string;
}

/**
 * How a received row was heard, on get only (core 1557139, "reception details"): the station
 * controller's report, the channel a label, never a frequency. The stub hears every row of its own
 * the same way. A modem decode has none.
 */
export function receptionOf(r: Row): Record<string, unknown> | null {
  if (r.direction !== 'in' || r.unverified) return null;
  const at = new Date(r.created_at * 1000);
  return {
    report: 'controller', service: (r.service ?? STATION_LOG.service) || null, channel: 'PRAC-A', radio: 'ft897d', // no service: null, as the core
    waveform: '110A', mode: '600S', rate_bps: 600, interleave: 'S', quality_db: null,
    quality_note: 'the modem does not report quality', start_utc: at.toISOString().replace(/\.\d+Z$/, 'Z'),
    end_utc: new Date(at.getTime() + 9000).toISOString().replace(/\.\d+Z$/, 'Z'),
  };
}

/** 7a715fc: an in-box row takes a receipt when it is mine, received, not a modem decode, has none yet, and is not itself a receipt. */
export function takesReceipt(r: Row): boolean {
  return r.direction === 'in' && r.mine && r.core_state === 'received' && !r.unverified && !r.receipt_id && !r.receipt_for;
}

/** The core's words for a service no table defines (src/services.cpp no_table). */
const noTable = (name: string) => `no table for service \`${/^[a-z][a-z0-9-]{0,15}$/.test(name) && name !== 'both' ? name : '(not a service name)'}\``;

const TEMPLATE_TITLE: Record<string, string> = { GENADMIN_SIMPLE: 'General admin message', FREE_FORM: 'Free form', PLAIN: 'Plain text', COMSPOT: 'Communications spot report' };

/** The stub's procedures, in the core's order (compose.cpp's procedure table): id, title, summary. */
const PROCS: readonly { id: string; title: string; summary: string }[] = [
  { id: '16L_P2P_FULL', title: '16L station to station, full', summary: 'Station to station, with the FM and TO lines.' },
  { id: 'ACP127_PLAINDRESS', title: 'ACP 127 plaindress', summary: 'Headquarters form: routing line, a DE line, ZNR UUUUU, the date-time group, then FM and TO.' },
  { id: 'PLAIN', title: 'Plain text', summary: 'Your text alone, as you write it: no ACP 127 envelope, no MSC digest, no signature and no cipher.' },
];

/** Each template's usual procedure and every procedure it may go in (compose.cpp's templates). */
const TEMPLATE_PROCS: Record<string, { usual: string; procs: string[] }> = {
  GENADMIN_SIMPLE: { usual: '16L_P2P_FULL', procs: ['16L_P2P_FULL'] },
  FREE_FORM: { usual: '16L_P2P_FULL', procs: ['16L_P2P_FULL', 'ACP127_PLAINDRESS'] },
  PLAIN: { usual: 'PLAIN', procs: ['PLAIN'] },
  COMSPOT: { usual: 'ACP127_PLAINDRESS', procs: ['16L_P2P_FULL', 'ACP127_PLAINDRESS'] },
};

/**
 * The procedure a request names, or the template's usual one; else the core's words for why not
 * (compose.cpp pick): no such procedure, or one the template isn't sent as.
 */
function pickProc(template: string, asked: unknown): { proc: string } | { error: string } {
  const t = TEMPLATE_PROCS[template];
  const proc = typeof asked === 'string' && asked !== '' ? asked : t.usual;
  const p = PROCS.find((x) => x.id === proc);
  if (!p) return { error: `There is no procedure called "${proc}".` };
  if (!t.procs.includes(proc)) return { error: `${TEMPLATE_TITLE[template]} isn't sent as ${p.title}. Use one of: ${t.procs.join(', ')}.` };
  return { proc };
}

/** How many bytes a decode's escaped body stands for (the core's api_inbox.cpp heard.bytes). */
function escapedBytes(body: string): number {
  let n = 0;
  for (let i = 0; i < body.length; i++, n++) {
    if (body[i] !== '\\' || i + 1 >= body.length) continue;
    i += body[i + 1] === 'x' ? 3 : 1;
  }
  return n;
}

/** The fields `list` and `pending` send for a row (the row without what only `get` carries). */
const LIST_KEYS = ['record', 'id', 'direction', 'dtg', 'prec', 'from', 'to', 'serial', 'type', 'state', 'core_state', 'mine', 'read',
  'processed', 'discarded', 'delivered', 'format_error', 'enciphered', 'tag', 'corrected', 'created_at', 'qsl'] as const;

export function listRow(r: Row): Record<string, unknown> {
  const row: Record<string, unknown> = Object.fromEntries(LIST_KEYS.map((k) => [k, Array.isArray(r[k]) ? [...(r[k] as string[])] : r[k]]));
  row.unverified = !!r.unverified;
  // A modem decode says how it was heard and what it holds (docs/api.md, heard): the reception's
  // waveform, mode, channel label and radio, the burst's size (each escape is one byte), text or not.
  if (r.unverified) row.heard = { waveform: '110A', mode: '600S', channel: 'PRAC-A', radio: 'ft897d', bytes: escapedBytes(r.body), text: !/\\x/.test(r.body) };
  row.delivery_state = deliveryState(r);
  row.state = dispositionLabel(r) ?? r.state;
  // 7a715fc's in-box fields: the receipt K queued, whether it takes one, and the frame's own acknowledgement.
  if (r.direction === 'out') {
    row.receipted = !!r.receipted;
    row.receipt = r.receipt ? { ...r.receipt } : null;
  }
  if (r.direction === 'in') {
    row.receipt_for = r.receipt_for ?? '';
    row.receipt_id = r.receipt_id ?? '';
    row.takes_receipt = takesReceipt(r);
    row.frame_ack = r.frame_ack ?? '';
    row.frame_ack_reason = r.frame_ack_reason ?? '';
  }
  // Every message carries its service; `world` is the same value for one release.
  row.service = row.world = r.service ?? STATION_LOG.service;
  return row;
}

/**
 * A modem decode as the core 80f5721 stores it (docs/api.md, Modem decodes): id DEC- and 12 hex
 * digits, from and to UNKNOWN, precedence R, core_state unverified, and every byte in the body:
 * printable ASCII and line feeds as they are, a backslash as \\, tab \t, CR \r, any other byte \xNN.
 */
export function decodeRow(record: number, hex12: string, body: string): Row {
  return {
    record, id: `DEC-${hex12}`, direction: 'in', dtg: '', prec: 'R', from: 'UNKNOWN', to: 'UNKNOWN', serial: '', type: '',
    state: 'NEW', core_state: 'unverified', mine: false, read: false, processed: false, discarded: false, delivered: false,
    format_error: false, enciphered: false, tag: '', corrected: false, created_at: T0 - 60, qsl: [], body, corrected_text: '',
    attempts: 0, events: [{ seq: record * 2, ts: T0 - 60, text: '110A decode: 41 bytes, payload PRACTICE.m110a.0.bin' }], unverified: true,
  };
}

const PREC_WORD: Record<string, string> = { R: 'ROUTINE', P: 'PRIORITY', O: 'IMMEDIATE', Z: 'FLASH' };
const MARKS = ['processed', 'discarded', 'reviewed', 'new'];

function deliveryState(r: Row): NonNullable<Row['delivery_state']> {
  return r.receipted ? 'next_hop_receipted' : r.delivery_state ?? 'unconfirmed';
}

function dispositionLabel(r: Row): string | undefined {
  if (r.discarded) return 'DISC';
  if (r.delivered) return 'DELIV';
  switch (deliveryState(r)) {
    case 'next_hop_receipted': return 'HOPRCPT';
    case 'forward_queued': return 'FWDQ';
  }
}

/** Read, processed and discarded are separate flags. Mark new clears all three and keeps the QSL. */
function derive(r: Row, station: string): string {
  const disposition = dispositionLabel(r);
  if (disposition) return disposition;
  if (r.processed) return 'PROC';
  if (r.qsl.includes(station)) return 'QSL';
  if (r.read) return 'READ';
  return 'NEW';
}
/** The practice traffic's originator words (the station log's table, stub-services.json). */
const ORIGINATOR = STATION_LOG.practice.originator ?? 'STATION';
const T0 = 1795579872; // a fixed practice time: the stub's rows never depend on the clock

/** A received message's text as the core stores it: 16L heading, lines ending \r\r\n. */
export function practiceBody(from: string, to: string, prec: string, serial: string, subj: string, text: string): string {
  const pp = prec + prec;
  return [
    'VZCZC', `${pp} ${to} DE ${from} #${serial} 3290411`, `FM ${ORIGINATOR} ${from}`, `TO ${to}`, 'BT', 'UNCLAS',
    `MSGID/GENADMIN/${ORIGINATOR} ${from}/${Number(serial)}//`, `SUBJ/${subj}//`, `GENTEXT/REMARKS/${text}//`, 'BT',
  ].join('\r\r\n') + '\r\r\n\n\n\nNNNN';
}

const SETUP_NEXT = 'This box has no station call yet. Fill in form SETUP (or setup_station call=YOUR-CALL) (letters A-Z, digits and -, at most 16). The box then makes its station keys and card.';

/** The SETUP form as the real core 76390b1 gives it in setup mode. */
export const SETUP_FORM = {
  title: 'Your station',
  summary: 'The first thing a box out of the can asks: your call. The box then makes its keys and card.',
  origin: 'built in',
  level_zero: true,
  fields: [{
    key: 'call', label: 'Station call', kind: 'text', mask: 'X', suffix: '', required: true, upper: true, secret: false, multi: false,
    check: 'station', max: 16, value: '',
    help: 'Your call, as the net knows you (AAM497). Letters, digits and -.\nIt can\'t be changed here once set, so check it before you send.',
  }],
  fixed: [] as { key: string; value: string }[],
  actions: [{ cmd: 'setup_station' }],
  next_forms: [{ form: 'CARD_SEND' }, { form: 'BOOK' }, { form: 'CHANNEL' }],
};

/** form_check's problems for SETUP, in the real core's words. */
function setupProblems(call: string): { field: string; problem: string }[] {
  if (!call.trim()) return [{ field: 'call', problem: 'this is needed' }];
  // The core's station address rule (core/addresses.ts).
  if (stationProblem(call)) return [{ field: 'call', problem: `${stationRule().replace('a station address', 'a station call')}` }];
  return [];
}

function inRow(record: number, from: string, serial: string, prec: string, state: string, subj: string, text: string): Row {
  return {
    record, id: `${from}-${Number(serial)}`, direction: 'in', dtg: '3290411', prec, from, to: STUB_STATION, serial, type: 'GENADMIN',
    state, core_state: 'received', mine: true, read: state !== 'NEW', processed: state === 'PROC', discarded: state === 'DISC',
    delivered: false, format_error: false, enciphered: false, tag: '', corrected: false, created_at: T0 - record * 600,
    qsl: state === 'QSL' ? [STUB_STATION] : [], body: practiceBody(from, STUB_STATION, prec, serial, subj, text), corrected_text: '',
    attempts: 0, events: [{ seq: record * 2, ts: T0 - record * 600, text: `received ${PREC_WORD[prec] ?? prec} from ${from}` }],
  };
}

/**
 * One part a station asked for again (the real core's Store::PartAsk): one row per request and
 * part. state: waiting (in the queue), flagged (asked again after two resends), held (sent into
 * the outbox for a net slot), sent, dropped.
 */
export interface PartAsk {
  request: string;
  station: string;
  kind: 'TAPE' | 'BUNDLE';
  tag: string;
  part: number;
  asked: number;
  state: 'waiting' | 'flagged' | 'held' | 'sent' | 'dropped';
  sentId: string;
  at: number;
}

interface ResendGroup {
  kind: string;
  tag: string;
  part: number;
  stations: string[];
  rows: [string, number][];
  first: number;
}

/** The core's time_text: YYYYMMDDHHMMZ. */
function timeText(t: number): string {
  return new Date(t * 1000).toISOString().replace(/[-:T]/g, '').slice(0, 12) + 'Z';
}

/** The core's like(): `%` is a wildcard; contains when asked, else the whole value. Case-blind. */
function like(v: string, p: string, contains: boolean): boolean {
  const re = p.toUpperCase().split('%').map((x) => x.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('.*');
  return new RegExp(contains ? re : `^${re}$`).test(v.toUpperCase());
}

/** The core's own clock, as far as the stub has one: a fixed practice time an hour after T0. */
const STUB_NOW = T0 + 3600;

/** The core reads `expr` into its own tree; the stub reads `field op value` joined by AND. */
function parseExpr(text: string): { ok: true; terms: [string, string, string][] } | { ok: false; error: string } {
  const terms: [string, string, string][] = [];
  let at = 0;
  for (const p of text.split(/\s+AND\s+/i)) {
    const m = /^\s*([a-z]+)\s*(=|!=|~)\s*("[^"]*"|\S+)\s*$/i.exec(p);
    if (!m || !['from', 'to', 'serial', 'dtg', 'type', 'prec', 'state', 'tag', 'id', 'key', 'text'].includes(m[1].toLowerCase())) {
      return { ok: false, error: `filter: expected field op value (at character ${at + 1})` };
    }
    terms.push([m[1].toLowerCase(), m[2], m[3].replace(/^"|"$/g, '')]);
    at += p.length + 5;
  }
  return { ok: true, terms };
}

/** The core the stub pretends to be. Tests reach it through window.__galeStub in dev. */
export class StubCore {
  station = STUB_STATION;
  modem = STUB_ROUTE;
  /**
   * Training is on: every reply but the two training calls carries "training": true. A test may
   * set it directly (one store, the flag only); the `training` call (W4) also gives the stub a
   * practice store of its own, as the real core's practice station (docs/guide.md, Training).
   */
  training = false;
  /** The practice station (W4): made by `training` on or reload, kept when training goes off. */
  practice: StubCore | null = null;
  /** W4: the next reload fails, as the real core's can; training is off after it. */
  failReload = false;
  /** The guide (W4): practice pages in the core's shapes (stub-guide.ts). */
  guide = new StubGuide();
  /** What the practice help runner answers help_ask with (#167); a test sets `not-reachable` or `refused`. */
  helpStatus: HelpStatus = 'answered';
  /** The radio side (80f5721): scanner, calls heard, stations heard, health, recordings (stub-radio.ts). */
  radio = new StubRadio();
  /** The modem receive side (asks 18 and 19, not in the core yet): rx_log and receivers_status (stub-rx.ts). */
  rx = new StubRx();
  /** The audio setup (issues #122, #123; stub-audio.ts). */
  audio = new StubAudio();
  /** The station's steps (the core's docs/api.md, "Steps", d158496): stub-steps.ts. */
  /** The nets (stub-nets.ts): net_list, net_open, net_checkin, net_checkout, net_close, net_status, net_callup. */
  netRecords = new StubNets({
    now: () => Math.floor(this.now() / 1000), station: () => this.station,
    openNet: () => ({ id: this.net, channel: this.netChannel, sitting_end: this.netSittingEnd }),
    setOpenNet: (id, channel) => {
      this.net = id;
      if (channel) this.netChannel = channel;
    },
    serviceOf: (channel) => TABLES.find((t) => t.practice.channel === channel)?.service ?? null,
  });
  steps = new StubSteps({
    now: () => this.now(), conn: () => this.conn, emcon: () => this.emcon, training: () => this.training,
    sendChannel: (svc) => (TABLES.some((t) => t.service === svc) ? this.sendChannel[svc] ?? '' : null),
    // The ALE ANSWER row: in the stub, the standing set stands for the controller's grants.
    ale: () => {
      const svcs = TABLES.filter((t) => t.transmit && t.automatic_modes.includes('ale')).map((t) => t.service);
      const granted = this.standing.has('ale') ? svcs : [];
      const ok = svcs.length > 0 && granted.length === svcs.length;
      return { ok, applies: svcs.length > 0, why: ok ? '' : svcs.length ? 'not granted: SETTINGS > STEPS > ALE ANSWER grants it' : 'not applicable: no service lists ale', services: svcs, granted };
    },
    // The ALE ANSWER step's act: gale-key's grant of ale (the stub's standing set).
    grantAle: () => void this.standing.add('ale'),
  });
  /** The operator's ALE call (the core's docs/api.md, "ALE calls"): stub-ale.ts. */
  ale = new StubAle({
    service: AIR_SERVICE,
    now: () => this.now(), conn: () => this.conn, emcon: () => this.emcon, training: () => this.training,
    sendChannel: (svc) => (TABLES.some((t) => t.service === svc) ? this.sendChannel[svc] ?? '' : null),
    channelOf: (svc, ch) => {
      const r = this.settings.handle({ cmd: 'channels_list' }) as { channels?: { name?: string; label?: string; service?: string | null }[] } | null;
      const want = ch.toUpperCase();
      const c = (r?.channels ?? []).find((x) => (x.label || '').toUpperCase() === want || (x.name || '').toUpperCase() === want);
      return c && c.service === svc ? (c.label || c.name || null) : null;
    },
  });
  /** The round-trip test, the kiosk's Run test entry (stub-roundtrip.ts). */
  roundtrip = new StubRoundtrip({
    now: () => this.now(), training: () => this.training, emcon: () => this.emcon,
    dummyOk: () => this.steps.dummyAt !== null,
  });
  /**
   * Station settings control (asks 24-31, not in the core yet): the settings table and the
   * schedule, channel, book and key-tape records (stub-settings.ts). The practice station has its
   * own: settings_set in training goes to the practice store, as every other call does.
   */
  settings = this.withServices(new StubSettings(STUB_STATION));

  /**
   * The settings row `services` reads and sets the radio side's services worked (the core tells
   * the station controller, which takes a service's channels out of the scan or puts them back).
   */
  withServices(st: StubSettings): StubSettings {
    st.op.services = {
      allowed: () => TABLES.filter((t) => t.can_turn_on).map((t) => t.service),
      worked: () => TABLES.filter((t) => this.radio.worked.has(t.service)).map((t) => t.service),
      set: (names) => {
        this.radio.worked = new Set(names);
        this.radio.window = 1;
      },
    };
    return st;
  }
  /** Forms, cards and keymasters (gale-term parity; stub-forms.ts). A send queues on this outbox. */
  forms: StubForms = (() => {
    const f = new StubForms();
    f.queue = (to, subject, service) => {
      const rt = this.block(service, to);
      return 'error' in rt ? rt : { id: this.outRow(to, 'R', subject, 'PRACTICE FORM TRAFFIC', 'queued', rt.service).id };
    };
    // A handout's tape goes into this station's keyring, sealed: never CNSA 2.0 compliant.
    f.openTape = (text) => {
      const r = this.settings.loadTape(text, true);
      return { added: r.added, already: r.already, expired: r.expired, compliance: r.compliance, cnsa2_compliant: r.cnsa2_compliant };
    };
    return f;
  })();
  /** This is the practice station (training on): it has no scanner socket of its own. */
  isPractice = false;
  /** The open net's id (station book on), and the scheduled net that matters now (docs/api.md status). */
  net = '';
  /**
   * The core's write tick (appliance-core core.cpp handle_tx_done, about 100 ms): a queued message's
   * burst is written to the outbox and the message becomes `written`, where gale-key keys it. false:
   * it never becomes written (tests: the wait times out).
   */
  writes = true;
  writeTickMs = 100;
  /**
   * The turnaround gap (core tx_gap): while the air is not clear a queued message is not written,
   * and its row says so with held_for_gap_s (docs/api.md, queue). Tests set the end (ms since epoch).
   */
  gapHeldUntil = 0;
  private gapLeftS(m: Row): number {
    const left = this.gapHeldUntil - Date.now();
    return m.direction === 'out' && m.core_state === 'queued' && left > 0 ? Math.ceil(left / 1000) : 0;
  }
  private writeTick(id: string): void {
    setTimeout(() => {
      const m = this.outbox.find((r) => r.id === id);
      if (m && this.gapLeftS(m) > 0) return this.writeTick(id);
      if (this.writes && m && m.core_state === 'queued') m.core_state = 'written';
    }, this.writeTickMs);
  }

  /** gale-key's result for a confirmed send: keyed (sent), or refused (failed, "not keyed: why"). */
  keyResult: 'keyed' | 'refused' = 'keyed';
  keySeq = 0;
  /** Every prepare, by id, and what became of it: prepared, confirmed or cancelled. */
  keyPrepared = new Map<string, { msg_id: string; burst: string; standing: string; service?: string; channel?: string; state: 'prepared' | 'confirmed' | 'cancelled'; conn: number; at: number }>();
  /** The connection the core sees now (StubTransport bumps it when the link drops). */
  conn = 0;
  /**
   * What an n undoes, by written message (appliance-core e582a25, docs/api.md key_cancel): a qsl
   * receipt is cancelled and the QSL mark its qsl set is cleared; a message release or requeue took
   * from held is held again. Undone on key_cancel, or when the connection closes; kept on the y.
   */
  undoOnNo = new Map<string, { kind: 'receipt'; source: string; setQsl: boolean } | { kind: 'held' }>();

  private undoNo(id: string): void {
    const u = this.undoOnNo.get(id);
    const m = this.outbox.find((r) => r.id === id);
    this.undoOnNo.delete(id);
    if (!u || !m || m.core_state !== 'written') return;
    if (u.kind === 'held') {
      m.core_state = 'held';
      return;
    }
    m.core_state = 'cancelled';
    const src = this.inbox.find((r) => r.id === u.source);
    // 7a715fc: after an n the row takes a receipt again.
    if (src && src.receipt_id === id) src.receipt_id = '';
    if (u.setQsl && src) {
      src.qsl = src.qsl.filter((x) => x !== this.station);
      src.state = derive(src, this.station);
    }
  }

  /** The connection closed (StubTransport): every y dialog held on it is dropped, and undoes as an n. */
  connectionClosed(): void {
    const was = this.conn++;
    for (const [k, v] of this.keyPrepared) {
      if (v.conn !== was || v.state !== 'prepared') continue;
      this.keyPrepared.set(k, { ...v, state: 'cancelled' });
      if (v.msg_id) this.undoNo(v.msg_id);
    }
  }
  /** The stub's clock for the 0.5 s rule (ms); tests move it on. */
  now: () => number = () => Date.now();
  /** Messages gale-key was asked to key; their result files come with deliverKeyResults(). */
  keyAsked: string[] = [];
  /** The standing modes on (status.keying.standing). */
  standing = new Set<string>();
  /** false: no row of the radio table names gale-key as its ptt (the controller keys the radios itself). */
  galeKeyFitted = true;
  /** The station controller's state as status.keying says it (`controller`; `gale_key` the same, one release). */
  galeKey: 'answering' | 'busy' | 'not answering' | 'not asked yet' | 'none' = 'answering';

  /**
   * gale-key's result files arrive (api.md 18d33ed, "Transmit: written, then sent"): each message
   * asked becomes sent (keyed) or failed (refused, "not keyed: why").
   */
  deliverKeyResults(): void {
    for (const id of this.keyAsked) {
      const m = this.outbox.find((r) => r.id === id);
      if (m && m.core_state === 'written') m.core_state = this.keyResult === 'keyed' ? 'sent' : 'failed';
      if (m && m.core_state === 'sent' && this.receiptsBack && !this.airOwn) this.receiptComesBack(m);
      if (m && m.core_state === 'sent' && this.airOwn) void this.airSend(m);
    }
    this.keyAsked = [];
  }

  /**
   * ?receipts=1, the round trip: a key's result comes 1 s after its y (deliverKeyResults, as gale-key's
   * result file would), and each message sent has its receipt come back receiptBackMs later.
   */
  receiptsBack = false;

  /**
   * The air (?air=OWN&peer=PEER): two stub stations, each a page, send to each other through the
   * dev server's /__stub_air (vite.config.ts stubAir), for the round-trip suite (ROADMAP 2026-11-30
   * 08:59Z, rule 2). A message sent goes to its addressee; one received there is a K-able in-box
   * row; its receipt, sent, comes back and the first station's out row is receipted. airOwn is this
   * station's address, "" off; the peer starts in the book under the practice air service.
   */
  airOwn = '';
  private airLast = 0;
  private airSeq = 0;

  startAir(own: string, peer: string): void {
    this.airOwn = own;
    if (peer && !this.settings.book.some((b) => b.call === peer)) {
      this.settings.book.push({ name: 'PEER STATION', kind: 'station', call: peer, ri: '', ale: peer, members: [], note: '', source: 'local', service: AIR_SERVICE });
    }
    setInterval(() => void this.airPull(), 1000);
  }

  private airHex(): string {
    return ((++this.airSeq * 0x9e3779b1 + Date.now()) >>> 0).toString(16).toUpperCase().padStart(8, '0');
  }

  /** A message of ours went: onto the air, to its addressee. */
  async airSend(m: Row): Promise<void> {
    const frame = { to: m.to, from: this.airOwn, kind: m.airReceiptFor ? 'receipt' : 'msg', out_id: m.id,
      receipt_for: m.airReceiptFor ?? '', service: m.service ?? AIR_SERVICE, body: m.body };
    await airPost(frame);
  }

  /** What the air brought for us: messages to the in box; receipts to the in box and our out rows. */
  async airPull(): Promise<void> {
    const r = await airFrames(this.airOwn, this.airLast);
    for (const f of r?.frames ?? []) {
      this.airLast = Math.max(this.airLast, f.n);
      const row = inRow(this.inbox.length + 1, f.from, String(this.serial++).padStart(4, '0'), 'R', 'NEW', f.kind === 'receipt' ? `QSL ${f.receipt_for}` : 'AIR', '');
      row.id = f.kind === 'receipt' ? `CHAT-${this.airHex()}` : `PLAIN-${this.airHex()}`;
      row.to = this.airOwn;
      row.body = f.body;
      row.service = f.service;
      row.created_at = Math.floor(this.now() / 1000);
      if (f.kind === 'receipt') {
        row.receipt_for = f.receipt_for;
        const m = this.outbox.find((x) => x.id === f.receipt_for);
        if (m) {
          m.receipted = true;
          m.receipt = { by: f.from, at: Math.floor(this.now() / 1000), receipt_id: row.id };
        }
      } else {
        row.remoteOutId = f.out_id;
      }
      this.inbox.unshift(row);
    }
  }
  /** ?refuse=SERVICE: gale-key refuses every key in that service at once ("" none). */
  refuseService = '';
  receiptBackMs = 2000;

  /**
   * The receiver's receipt for `m` arrives (the planned receipt-back fix): a received row naming m
   * in receipt_for, and m receipted, by the receiver's address, with that row's id.
   */
  receiptComesBack(m: Row): void {
    setTimeout(() => {
      if (m.receipted) return;
      const r = inRow(this.inbox.length + 1, m.to, String(this.serial++).padStart(4, '0'), 'R', 'NEW', `QSL ${m.id}`, `QSL ${m.id}`);
      // A plain receipt's own row id is CHAT- and 8 hex digits.
      r.id = `CHAT-${((this.serial * 0x9e3779b1) >>> 0).toString(16).toUpperCase().padStart(8, '0')}`;
      r.created_at = Math.floor(this.now() / 1000);
      r.receipt_for = m.id;
      this.inbox.unshift(r);
      m.receipted = true;
      m.receipt = { by: m.to, at: Math.floor(this.now() / 1000), receipt_id: r.id };
    }, this.receiptBackMs);
  }

  /** ?receipts=1: receipts come back, and one practice message already sent waits for its receipt. */
  practiceReceipts(): void {
    this.receiptsBack = true;
    const m = this.outRow('AAM492', 'R', 'NET CHECK-IN', 'ALL WELL HERE', 'sent');
    this.receiptComesBack(m);
  }
  /**
   * The ack clock of the operator's own message ran out (docs/api.md, States, 4477ef6): a sent
   * message with no ack is `unacked` and stays so until the operator requeues it.
   */
  noAck(id: string): void {
    const m = this.outbox.find((r) => r.id === id);
    if (m && m.core_state === 'sent') m.core_state = 'unacked';
  }
  /** The open net's channel (a designator; '' none) and its sitting's end (unix; 0 none), 18d33ed. */
  netChannel = 'PRAC-A';
  netSittingEnd = 0;
  nextNet: { name: string; state: string; start: number; end: number; net: string } | null = { name: 'PRACTICE NET', state: 'upcoming', start: T0 + 3600, end: T0 + 7200, net: '' };
  emcon = false;
  serial = 16;
  /** Rows one list call gives at most, whatever limit the request names (tests lower it to page). */
  pageMax = 50;
  /**
   * First start (api.md "First start"): a box with no call answers only setup_status and
   * setup_station until its call is given.
   */
  setupNeeded = false;
  /** Every request answered, in order, without rid. Tests read it. */
  calls: CoreRequest[] = [];
  /** Received, newest first (the core's order). */
  inbox: Row[] = [
    inRow(3, 'AAM493', '0007', 'R', 'NEW', 'NET CHECK-IN', 'PRACTICE TEXT ONE'),
    inRow(2, 'AAM494', '0002', 'P', 'READ', 'SUPPLY REPORT', 'PRACTICE TEXT TWO'),
    inRow(1, 'AAM495', '0011', 'R', 'QSL', 'WEEKLY STATUS', 'PRACTICE TEXT THREE'),
  ];
  /** Messages that failed formatting: pending's errors list. */
  errorRows: { record: number; id: string; dtg: string; from: string; raw: string; errors: string[]; discarded?: boolean }[] = [
    { record: 4, id: 'AAM496-3', dtg: '3290412', from: 'AAM496', raw: 'PRACTICE GARBLE', errors: ['no BT line'] },
  ];
  lastProcessed = '';
  /** Sent and waiting, newest first. */
  outbox: Row[] = [];
  /** The resend queue (parts_queue): empty until a test or ?resends=1 fills it (practiceResends). */
  partAsks: PartAsk[] = [];
  /** --parts-resend-per-hour: 0 is no cap. */
  partsPerHour = 12;
  /** Net schedules a NET send may name; the first is the next to sit. */
  nets: string[] = ['PRACTICE NET'];
  /** The core's log, oldest first: no id is an APP line, an id a message line, a dir an IN/OUT line. */
  logLines: { seq: number; ts: number; id: string; text: string; dir?: 'in' | 'out' }[] = [
    { seq: 1, ts: T0 - 4000, id: '', text: 'core started (practice)' },
    { seq: 2, ts: T0 - 1800, id: 'AAM495-11', text: 'received ROUTINE from AAM495', dir: 'in' },
    { seq: 3, ts: T0 - 1200, id: 'AAM494-2', text: 'received PRIORITY from AAM494', dir: 'in' },
    { seq: 4, ts: T0 - 1100, id: '', text: 'link check: no link data from greybeard-ale yet' },
    { seq: 5, ts: T0 - 600, id: 'AAM493-7', text: 'received ROUTINE from AAM493', dir: 'in' },
    { seq: 6, ts: T0 - 300, id: 'AAM494-2', text: 'tagged by the operator' },
  ];

  /** The store each request named (expect_store, 80f5721), by its place in `calls`. */
  expected: { at: number; cmd: string; expect_store: string }[] = [];

  /** Report files report_export wrote (MSG-REPORTS e), in order. Tests read it. */
  exported: string[] = [];

  /**
   * A practice modem decode in the in box (80f5721, Modem decodes), flagged UNVERIFIED, with a
   * tab, a carriage return and two bytes that aren't text, escaped as the core stores them.
   */
  practiceDecodes(): void {
    if (this.inbox.some((r) => r.unverified)) return;
    this.inbox.unshift(decodeRow(5, '0a1b2c3d4e5f', 'PRACTICE BURST TEXT\\tTAB\\r\\x00\\xffEND\nLINE TWO \\\\ BACKSLASH'));
  }

  /**
   * A practice message the operator held, in the outbox (?held=1): what a station's core has only
   * when a queued message is held before its burst is written, which no walk can make in time. For
   * release and requeue from held, and their n (e582a25: held again).
   */
  practiceHeld(): void {
    if (this.outbox.some((r) => r.core_state === 'held')) return;
    this.outRow('AAM492', 'R', 'PRACTICE HELD', 'PRACTICE HELD TRAFFIC', 'held');
  }

  /** Adds a log line, as the real core does when something happens. */
  addLog(text: string, id = '', dir?: 'in' | 'out'): void {
    const seq = (this.logLines.at(-1)?.seq ?? 0) + 1;
    this.logLines.push({ seq, ts: T0 + seq, id, text, ...(dir ? { dir } : {}) });
  }

  /**
   * A practice resend queue: this station sent tape PRAC1 (parts 1 to 4) to AAM492, AAM493 and
   * AAM494, and bundle PRAC2 (parts 1 to 3) to AAM495; they asked for parts again. AAM492 and
   * AAM493 asked for the same part 2 (one pooled send to ALL); AAM494 asked for part 4 again
   * after two resends (FLAGGED); AAM495's request was answered already (SENT).
   */
  practiceResends(): void {
    const sent = (to: string, kind: 'TAPE' | 'BUNDLE', tag: string, part: number) => {
      const row = this.outRow(to, 'R', `${kind} ${tag} PART ${part}`, `${kind} ${tag} PART ${part}`, 'acked');
      row.body = `${kind} ${tag} PART ${part}\r\r\nPRACTICE PART TEXT\r\r\nEND`;
    };
    for (const st of ['AAM492', 'AAM493', 'AAM494']) for (const n of [1, 2, 3, 4]) sent(st, 'TAPE', 'PRAC1', n);
    for (const n of [1, 2, 3]) sent('AAM495', 'BUNDLE', 'PRAC2', n);
    const ask = (request: string, station: string, kind: 'TAPE' | 'BUNDLE', tag: string, part: number, asked: number, state: PartAsk['state'] = 'waiting') =>
      this.partAsks.push({ request, station, kind, tag, part, asked, state, sentId: state === 'sent' ? `${this.station}-99` : '', at: state === 'sent' ? STUB_NOW - 7200 : 0 });
    ask('AAM492-41', 'AAM492', 'TAPE', 'PRAC1', 2, STUB_NOW - 3000);
    ask('AAM492-41', 'AAM492', 'TAPE', 'PRAC1', 3, STUB_NOW - 3000);
    ask('AAM493-12', 'AAM493', 'TAPE', 'PRAC1', 2, STUB_NOW - 2400);
    ask('AAM494-8', 'AAM494', 'TAPE', 'PRAC1', 4, STUB_NOW - 1800, 'flagged');
    ask('AAM495-30', 'AAM495', 'BUNDLE', 'PRAC2', 1, STUB_NOW - 9000, 'sent');
  }

  /** The core's resend_groups: waiting parts, one send per kind, tag and part, oldest ask first. */
  private resendGroups(): ResendGroup[] {
    const g = new Map<string, ResendGroup>();
    for (const a of this.partAsks) {
      if (a.state !== 'waiting') continue;
      const k = `${a.kind}|${a.tag}|${1000 + a.part}`;
      const r = g.get(k) ?? { kind: a.kind, tag: a.tag, part: a.part, stations: [], rows: [], first: 0 };
      if (!r.stations.includes(a.station)) r.stations.push(a.station);
      r.rows.push([a.request, a.part]);
      r.first = r.first ? Math.min(r.first, a.asked) : a.asked;
      g.set(k, r);
    }
    return [...g.entries()].sort(([a], [b]) => (a < b ? -1 : 1)).map(([, r]) => r).sort((a, b) => a.first - b.first);
  }

  /**
   * status.cap as the real core builds it (api_server.cpp, the per-hour airtime cap): the resend
   * queue's source, with resets_at when its oldest counted send ages out (0 when nothing counts).
   * Machine mode's source is not active in the stub.
   */
  private capBlock(): Status['cap'] {
    const cap = this.partsPerHour;
    const counted = this.partAsks.filter((a) => (a.state === 'sent' || a.state === 'held') && a.sentId && a.at > STUB_NOW - 3600 && a.at <= STUB_NOW);
    const used = new Set(counted.map((a) => a.sentId)).size;
    const oldest = counted.length ? Math.min(...counted.map((a) => a.at)) : 0;
    const resets = used > 0 && oldest > 0 ? oldest + 3600 : 0;
    const room = cap > 0 ? Math.max(0, cap - used) : -1;
    return {
      per_hour: cap > 0 ? cap : 0, used, room, resets_at: resets,
      sources: [
        { source: 'parts_resend', active: true, per_hour: cap > 0 ? cap : 0, used, room, resets_at: resets },
        { source: 'bbs_auto', active: false, per_hour: 12, used: 0, room: 12, resets_at: 0 },
      ],
    };
  }

  /** Resends counted against the cap in the hour before t (each send once). */
  private sentNear(t: number): number {
    return new Set(this.partAsks.filter((a) => (a.state === 'sent' || a.state === 'held') && a.sentId && a.at > t - 3600 && a.at <= t).map((a) => a.sentId)).size;
  }

  private queueSummary(gs: ResendGroup[]): string {
    if (!gs.length) return 'Resend queue: empty';
    const who = new Set(gs.flatMap((g) => g.stations));
    const byTag = new Map<string, number[]>();
    const kindOf = new Map<string, string>();
    for (const g of gs) {
      byTag.set(g.tag, [...(byTag.get(g.tag) ?? []), g.part]);
      kindOf.set(g.tag, g.kind === 'TAPE' ? 'tape' : 'bundle');
    }
    const list = [...byTag.entries()].sort(([a], [b]) => (a < b ? -1 : 1)).map(([tag, ps]) =>
      `${kindOf.get(tag)} ${tag} ${ps.length === 1 ? 'part' : 'parts'} ${ps.map((n, i) => (i === 0 ? '' : i + 1 === ps.length ? ' and ' : ', ') + n).join('')}`).join('; ');
    return `Resend queue: ${gs.length} ${gs.length === 1 ? 'send' : 'sends'} for ${who.size} ${who.size === 1 ? 'station' : 'stations'} (${list})`;
  }

  /** parts_queue as the real core: the summary, the pooled sends, the cap, and one row per request. */
  private partsQueue(req: CoreRequest): CoreReply {
    const gs = this.resendGroups();
    const cap = this.partsPerHour;
    const used = this.sentNear(STUB_NOW);
    const room = cap > 0 ? Math.max(0, cap - used) : -1;
    const inRoom = new Set(gs.flatMap((g, i) => (room < 0 || i < room ? g.rows.map(([r, n]) => `${r}|${n}`) : [])));
    const byReq = new Map<string, PartAsk[]>();
    for (const a of this.partAsks) byReq.set(a.request, [...(byReq.get(a.request) ?? []), a]);
    const label = (as: PartAsk[]) => {
      const st = new Set(as.map((a) => a.state));
      if (st.has('waiting')) return this.emcon ? 'HELD-EMCON' : as.some((a) => a.state === 'waiting' && inRoom.has(`${a.request}|${a.part}`)) ? 'WAIT' : 'HELD-CAP';
      if (st.has('flagged')) return 'FLAGGED';
      if (st.has('held')) return 'HELD-NET';
      if (st.has('sent')) return 'SENT';
      return 'DROPPED';
    };
    const all = [...byReq.values()].map((as) => ({ as, state: label(as), at: Math.max(...as.map((a) => a.at)) }));
    const open = all.filter((r) => r.state !== 'SENT' && r.state !== 'DROPPED');
    const done = all.filter((r) => r.state === 'SENT' || r.state === 'DROPPED').sort((a, b) => b.at - a.at);
    const limit = Number(req.limit ?? 100) || 100;
    const rows = [...open, ...done].slice(0, limit).map(({ as, state }) => {
      const a = as[0];
      const kind = a.kind === 'TAPE' ? 'tape' : 'bundle';
      const first = [...this.outbox].reverse().find((m) => m.to === a.station && m.body.startsWith(`${a.kind} ${a.tag} PART`));
      return {
        request: a.request, message: first?.id ?? '', kind, tag: a.tag, title: `${kind} ${a.tag}`, station: a.station,
        parts: as.map((x) => x.part).join(' '), asked: timeText(a.asked), age_s: Math.max(0, STUB_NOW - a.asked), state,
      };
    });
    return {
      ok: true, summary: this.queueSummary(gs), sends: gs.length, stations: new Set(gs.flatMap((g) => g.stations)).size,
      items: gs.map((g) => ({ kind: g.kind === 'TAPE' ? 'tape' : 'bundle', tag: g.tag, part: g.part, to: g.stations.length === 1 ? g.stations[0] : 'ALL', asked_by: [...g.stations] })),
      flagged: this.partAsks.filter((a) => a.state === 'flagged').map((a) => ({ station: a.station, tag: a.tag, part: a.part, request: a.request })),
      held: [], unchecked: 0, not_ours: 0, per_hour: cap, sent_last_hour: used, room, emcon: this.emcon, rows,
    };
  }

  /** parts_queue_send as the real core: one request (its flagged parts too) or the whole queue. */
  private partsQueueSend(req: CoreRequest): CoreReply {
    const only = req.request === undefined ? '' : String(req.request);
    if (only) {
      const mine = this.partAsks.filter((a) => a.request === only);
      if (!mine.length) return { ok: false, error: `no request ${only} in the resend queue` };
      for (const a of mine) if (a.state === 'flagged') a.state = 'waiting';
      if (!mine.some((a) => a.state === 'waiting')) return { ok: false, error: 'nothing left to send in that request: its parts were sent or dropped' };
    }
    let gs = this.resendGroups();
    if (only) gs = gs.filter((g) => g.rows.some(([r]) => r === only));
    const when = String(req.when ?? 'NOW').toUpperCase() || 'NOW';
    if (when !== 'NOW' && when !== 'NET') return { ok: false, error: 'when is NOW or NET' };
    if (!gs.length) return { ok: false, error: 'the resend queue is empty' };
    let goAt = STUB_NOW;
    let slot = '';
    if (when === 'NET') {
      const net = req.net === undefined ? '' : String(req.net);
      if (!this.nets.length) return { ok: false, error: 'no net is scheduled: send now, or add a net schedule' };
      if (net && !this.nets.includes(net)) return { ok: false, error: `no net schedule named ${net}` };
      slot = net || this.nets[0];
      goAt = STUB_NOW + 1800;
    } else if (this.emcon) {
      return { ok: false, error: 'EMCON is on, so nothing was sent. Send at the next net slot (when=NET), or when EMCON is lifted.' };
    }
    const cap = this.partsPerHour;
    const room = cap > 0 ? Math.max(0, cap - this.sentNear(goAt)) : gs.length;
    const held = goAt > STUB_NOW;
    const sent: Record<string, unknown>[] = [];
    const left: ResendGroup[] = [];
    const failed: string[] = [];
    const who = new Set<string>();
    // The parts calls take `service` (docs/api.md, "Services"): each send goes through the route
    // function, and one it refuses stays in the queue, named in `failed`.
    const named = this.requestService(req);
    if ('error' in named) return { ok: false, error: named.error };
    for (const g of gs) {
      if (sent.length >= room) {
        left.push(g);
        continue;
      }
      const to = g.stations.length === 1 ? g.stations[0] : 'ALL';
      const rt = this.block(named.service, to);
      if ('error' in rt) {
        failed.push(`${g.tag} part ${g.part}: ${rt.error}`);
        left.push(g);
        continue;
      }
      const out = this.outRow(to, 'R', `${g.kind} ${g.tag} PART ${g.part}`, `${g.kind} ${g.tag} PART ${g.part}`, held ? 'held' : 'queued', rt.service);
      for (const [r, n] of g.rows) {
        const a = this.partAsks.find((x) => x.request === r && x.part === n)!;
        a.state = held ? 'held' : 'sent';
        a.sentId = out.id;
        a.at = goAt;
      }
      g.stations.forEach((s) => who.add(s));
      sent.push({ id: out.id, tag: g.tag, part: g.part, to, stations: g.stations.length });
    }
    const reply: CoreReply = {
      ok: true, when, ...(only ? { request: only } : {}), ...(slot ? { net: slot } : {}), goes_at: timeText(goAt), sent,
      sends: sent.length, stations: who.size, held, left_for_cap: left.length - failed.length, failed, left: this.queueSummary(left),
    };
    if (left.length && cap > 0 && room === sent.length) reply.room_at = timeText(STUB_NOW + 3600);
    this.addLog(`${sent.length} part(s) from the resend queue ${held ? `held for the net slot at ${timeText(goAt)}` : 'sent'} for ${who.size} station(s)`);
    return reply;
  }

  /** parts_queue_drop as the real core: a request's parts still waiting or flagged are dropped. */
  private partsQueueDrop(req: CoreRequest): CoreReply {
    const rid = req.request === undefined ? '' : String(req.request);
    if (!rid) return { ok: false, error: 'give the request to drop (parts_queue rows[].request)' };
    const mine = this.partAsks.filter((a) => a.request === rid);
    if (!mine.length) return { ok: false, error: `no request ${rid} in the resend queue` };
    let dropped = 0;
    for (const a of mine) {
      if (req.part !== undefined && String(a.part) !== String(req.part)) continue;
      if (a.state !== 'waiting' && a.state !== 'flagged') continue;
      a.state = 'dropped';
      a.at = STUB_NOW;
      dropped++;
    }
    if (!dropped) return { ok: false, error: 'nothing left to drop in that request: its parts were sent or dropped' };
    return { ok: true, request: rid, station: mine[0].station, dropped };
  }

  /** search as the real core: case-blind; %-wildcards; filters OR'd; with none, discarded left out. */
  private search(req: CoreRequest): CoreReply {
    const s = (k: string) => (req[k] === undefined ? '' : String(req[k]).trim());
    const limit = req.limit === undefined ? 200 : Number(req.limit);
    if (!Number.isInteger(limit) || limit < 1 || limit > 5000) return { ok: false, error: 'limit must be 1 to 5000' };
    const filters = s('filters') ? s('filters').split(',').map((f) => f.trim().toUpperCase()) : [];
    if (filters.some((f) => !['DELIVERED', 'UNPROCESSED', 'PROCESSED', 'DISCARDED'].includes(f))) return { ok: false, error: 'filters: delivered, unprocessed, processed, discarded' };
    const ex = s('expr') ? parseExpr(s('expr')) : null;
    if (ex && !ex.ok) return { ok: false, error: ex.error };
    const types = s('types') ? s('types').split(',').map((t) => t.trim().toUpperCase()) : [];
    const said: string[] = [];
    if (s('sender')) said.push(`SENDER CONTAINS ${s('sender').toUpperCase()}`);
    if (s('serial')) said.push(`SERIAL = ${s('serial').toUpperCase()}`);
    if (s('dtg')) said.push(`DTG ${s('dtg').includes('%') ? '= ' : 'CONTAINS '}${s('dtg').toUpperCase()}`);
    if (s('recipient')) said.push(`RECIPIENT CONTAINS ${s('recipient').toUpperCase()}`);
    if (types.length) said.push(`TYPE IN ${types.join(',')}`);
    said.push(filters.length ? `(${[...new Set(filters)].sort().join(' OR ')})` : 'NOT DISCARDED');
    if (ex) said.push(`(${s('expr')})`);
    const field = (r: Row, f: string): string =>
      ({ from: r.from, to: r.to, serial: r.serial, dtg: r.dtg, type: r.type, prec: r.prec, state: r.state, tag: r.tag, id: r.id, key: '', text: r.body } as Record<string, string>)[f] ?? '';
    const got = this.inbox.filter((r) => {
      if (s('sender') && !like(r.from, s('sender'), true)) return false;
      if (s('serial') && !like(r.serial, s('serial'), false)) return false;
      if (s('dtg') && !like(r.dtg, s('dtg'), true)) return false;
      if (s('recipient') && !like(r.to, s('recipient'), true)) return false;
      if (types.length && !types.includes(r.type.toUpperCase())) return false;
      const kept = !filters.length ? !r.discarded
        : (filters.includes('DELIVERED') && r.delivered) || (filters.includes('UNPROCESSED') && !r.processed && !r.discarded) ||
          (filters.includes('PROCESSED') && r.processed) || (filters.includes('DISCARDED') && r.discarded);
      if (!kept) return false;
      if (ex?.ok) {
        for (const [f, op, v] of ex.terms) {
          const hit = like(field(r, f), v, op === '~');
          if (op === '!=' ? hit : !hit) return false;
        }
      }
      return true;
    });
    return { ok: true, filter: said.join(' AND '), more: got.length > limit, messages: got.slice(0, limit).map(listRow) };
  }

  /** log with a stream, as the real core: oldest first, after a line number, at most limit lines. */
  private logStream(req: CoreRequest): CoreReply {
    const stream = String(req.stream ?? '');
    if (!['io', 'app', 'msg'].includes(stream)) return { ok: false, error: 'stream is io, app or msg' };
    const after = Number(req.after ?? 0);
    const limit = Number(req.limit ?? 100);
    if (!Number.isFinite(after) || !Number.isInteger(limit) || limit < 1 || limit > 1000) return { ok: false, error: 'after and limit must be numbers (limit 1 to 1000)' };
    const q = String(req.q ?? '').trim().toUpperCase();
    const events: Record<string, unknown>[] = [];
    let last = after;
    for (const e of this.logLines) {
      if (e.seq <= after) continue;
      if (events.length >= limit) break;
      last = e.seq;
      if (stream === 'app' && (e.id || (q && !e.text.toUpperCase().includes(q)))) continue;
      if (stream === 'msg' && (!e.id || (q && !e.id.toUpperCase().includes(q) && !e.text.toUpperCase().includes(q)))) continue;
      if (stream === 'io' && (!e.dir || (q && !e.text.toUpperCase().includes(q) && !e.id.toUpperCase().includes(q)))) continue;
      events.push({ seq: e.seq, ts: e.ts, id: e.id, text: e.text, ...(stream === 'io' ? { dir: e.dir, ...(e.dir === 'out' ? { route: this.modem } : {}) } : {}) });
    }
    return { ok: true, stream, events, last };
  }

  /** report as the real core: UTC days, both included; lines of 69 or fewer; COMTRAFICSUM has a draft. */
  private report(req: CoreRequest): CoreReply {
    const kind = String(req.kind ?? '');
    if (!['station_log', 'comtrafstat', 'comtrafsum'].includes(kind)) return { ok: false, error: 'kind is station_log, comtrafstat or comtrafsum' };
    const day = (v: unknown) => (v === undefined || v === '' ? null : /^\d{4}-\d{2}-\d{2}$/.test(String(v)) ? String(v) : 'bad');
    const from = day(req.from) ?? '2026-11-25';
    const to = day(req.to) ?? from;
    if (from === 'bad') return { ok: false, error: 'from: a UTC day as YYYY-MM-DD' };
    if (to === 'bad') return { ok: false, error: 'to: a UTC day as YYYY-MM-DD' };
    if (to < from) return { ok: false, error: 'to is before from' };
    const per = req.lines_per_page === undefined ? 60 : Number(req.lines_per_page);
    if (!Number.isInteger(per) || per < 10 || per > 200) return { ok: false, error: 'lines_per_page must be 10 to 200' };
    let lines: string[];
    let draft: Record<string, unknown> | undefined;
    if (kind === 'station_log') {
      lines = [`STATION LOG ${this.station} ${from} TO ${to}`,
        ...[...this.inbox].reverse().map((r) => `${r.dtg} IN  ${r.prec} ${r.from} TO ${r.to} RECEIVED ${r.id}`),
        ...[...this.outbox].reverse().map((r) => `${r.dtg} OUT ${r.prec} ${r.from} TO ${r.to} ${r.core_state.toUpperCase()} ${r.id}`)];
    } else if (kind === 'comtrafstat') {
      const p = this.inbox.filter((r) => !r.processed && !r.discarded);
      const outgoing = this.outbox.filter((r) => ['queued', 'sending', 'held', 'written', 'sent', 'failed', 'expired'].includes(r.core_state));
      lines = [`COMTRAFSTAT ${this.station} AS OF 3290411Z NOV 26`, 'PENDING ACTION', ...(p.length ? p.map((r) => `  ${r.dtg} ${r.prec} ${r.from} NR ${r.serial} ${r.id}`) : ['  NONE']),
        'OUTGOING LINK STATUS', ...(outgoing.length ? outgoing.map((r) => `  ${r.dtg} ${r.prec} TO ${r.to} ${r.core_state.toUpperCase()} ${r.id}`) : ['  NONE']),
        `FORMATTING ERRORS ${this.errorRows.filter((e) => !e.discarded).length}`];
    } else {
      const n = this.inbox.length;
      const pend = this.inbox.filter((r) => !r.processed && !r.discarded).length;
      // 4477ef6: SENT counts a message that went on the air (sent, acknowledged, or unacked: a send is recorded);
      // one written and not keyed yet, queued or held is not sent.
      const wentOut = this.outbox.filter((r) => ['sent', 'acked', 'unacked'].includes(r.core_state)).length;
      lines = [`COMTRAFICSUM ${this.station} ${from} TO ${to}`, `RECEIVED  Z 0    O 0    P 1    R ${n - 1}    TOTAL ${n}`,
        `SENT      Z 0    O 0    P 0    R ${wentOut}    TOTAL ${wentOut}`, `LINK ACKNOWLEDGED ${this.outbox.filter((r) => r.core_state === 'acked').length}  FAILED OR EXPIRED ${this.outbox.filter((r) => ['failed', 'expired'].includes(r.core_state)).length}`,
        `OVERHEARD 0  FORMATTING ERRORS ${this.errorRows.length}`, `PROCESSED ${this.inbox.filter((r) => r.processed).length}  DISCARDED 0`, `PENDING ACTION NOW ${pend}`];
      // As the real core 76390b1: the draft's text is the report without its heading line.
      draft = { template: 'FREE_FORM', prec: 'R', subject: `COMTRAFICSUM ${from} TO ${to}`, text: lines.slice(1).map((l) => `${l}\n`).join('') };
    }
    // As the real core: every line of the text and of each page ends with a newline.
    const pages: string[] = [];
    for (let i = 0; i < lines.length; i += per) pages.push(lines.slice(i, i + per).map((l) => `${l}\n`).join(''));
    return { ok: true, kind, from, to, lines: lines.length, text: lines.map((l) => `${l}\n`).join(''), pages, ...(draft ? { draft } : {}) };
  }

  handle(req: CoreRequest): CoreReply {
    // `calls` holds each request's own fields; the store it expected, when it named one, is in
    // `expected` beside it (by its place in `calls`), so a test reads the call and its store apart.
    const { expect_store: named, ...own } = req;
    this.calls.push({ ...own } as CoreRequest);
    if (named !== undefined) this.expected.push({ at: this.calls.length - 1, cmd: req.cmd, expect_store: String(named) });
    const toggle = req.cmd === 'training' || req.cmd === 'training_status';
    // 80f5721 (api_server.cpp ApiServer::handle): a request may name the store it expects; the
    // other one in force refuses it, doing nothing. The training calls aren't held to it.
    const mode = this.training ? 'training' : 'real';
    const { expect_store: want, ...inner } = req;
    if (!toggle && want !== undefined && want !== '') {
      if (want !== 'real' && want !== 'training') return { ok: false, error: 'expect_store is real or training', store_mode: mode };
      if (want !== mode) {
        return {
          ok: false, error: `training is ${mode === 'training' ? 'on' : 'off'} now, so this was answered from the ${mode} store: nothing was done. Look again and send it once more.`,
          store_mismatch: true, expected: want, store_mode: mode,
        };
      }
    }
    // 0fb6c5b (api_server.cpp ApiServer::handle): the field is taken off the request once it is
    // checked, so no handler sees it; `inner` below is the request without it, bbs_set included.
    // W4: while training is on with a practice store, the practice station answers everything
    // but the training calls and the guide (api_server.cpp: those stay on the real station).
    const toPractice = this.training && this.practice && !toggle && !req.cmd.startsWith('guide_') && req.cmd !== 'help_ask';
    const reply = toPractice ? this.practice!.handle(inner as CoreRequest) : this.answer(inner as CoreRequest);
    if (this.training && !toggle) reply.training = true;
    // Every reply names the store that answered it (80f5721).
    reply.store_mode = toggle ? (this.training ? 'training' : 'real') : reply.training === true ? 'training' : 'real';
    return scrubReply(req.cmd, reply);
  }

  /**
   * The practice station (W4): this station's call, a loopback modem to TRAIN-NCS, and a few
   * made-up messages from it, as the real core fills its practice store with samples.
   */
  private makePractice(): StubCore {
    const p = new StubCore();
    p.station = this.station;
    p.modem = 'loopback';
    // The radio side reads the same files; the practice station has no scanner socket.
    p.radio = this.radio;
    p.rx = this.rx;
    p.settings = p.withServices(new StubSettings(this.station));
    p.settings.practiceStation = true;
    p.settings.served = this.settings.served;
    p.isPractice = true;
    p.inbox = [
      inRow(3, 'TRAIN-NCS', '0003', 'R', 'NEW', 'PRACTICE CHECK-IN', 'PRACTICE SAMPLE THREE'),
      inRow(2, 'TRAIN-NCS', '0002', 'P', 'NEW', 'PRACTICE NET NOTICE', 'PRACTICE SAMPLE TWO'),
      inRow(1, 'TRAIN-NCS', '0001', 'R', 'NEW', 'PRACTICE WELCOME', 'PRACTICE SAMPLE ONE'),
    ];
    p.errorRows = [];
    p.logLines = [{ seq: 1, ts: T0, id: '', text: 'practice station started' }];
    return p;
  }

  /** training and training_status: always the real station's answer (docs/api.md, Training). */
  private trainingCall(req: CoreRequest): CoreReply {
    if (req.cmd === 'training') {
      const on = String(req.on ?? '').toUpperCase();
      const reload = String(req.reload ?? '').toUpperCase();
      if (on && on !== 'Y' && on !== 'N') return { ok: false, error: 'on is Y or N' };
      if (on === 'N') this.training = false;
      else if (on === 'Y' || reload === 'Y') {
        if (reload === 'Y' && this.failReload) {
          this.failReload = false;
          this.training = false;
          this.practice = null;
          return { ok: false, error: "training didn't reload: the practice store couldn't be filled" };
        }
        if (!this.practice || reload === 'Y') this.practice = this.makePractice();
        this.training = true;
      }
    }
    const on = this.training;
    return {
      ok: true, on, since: on ? STUB_NOW : 0, samples: on && this.practice ? this.practice.inbox.length : on ? 3 : 0, practice_station: 'TRAIN-NCS',
      real: { received: this.inbox.length, queued: this.outbox.filter((m) => m.core_state === 'queued').length, unacked: 0, emcon: this.emcon },
    };
  }

  private find(id: string): Row | undefined {
    return this.inbox.find((r) => r.id === id) ?? this.outbox.find((r) => r.id === id);
  }

  /**
   * The in-box marks (mark, qsl, tag, correct) take a message received only, as the real core's
   * api_inbox.cpp incoming(): one this station sent is refused in its words (#28 item 3).
   */
  private incoming(id: string): { m: Row } | { error: string } {
    if (!id) return { error: 'give the message id' };
    const m = this.inbox.find((r) => r.id === id);
    if (m) return { m };
    if (this.outbox.some((r) => r.id === id)) return { error: 'that message is one this station sent; the in-box marks are for messages received' };
    return { error: 'no message with that id' };
  }

  private yes(v: unknown): boolean {
    return v === 'Y' || v === 'true' || v === true;
  }

  /** list's paging: up to limit rows after after_id, and whether more follow. */
  private page(rows: Row[], req: CoreRequest): CoreReply {
    // As the real core: limit 1 to 1000, and an after_id it does not hold is refused.
    const asked = req.limit === undefined ? this.pageMax : Number(req.limit);
    if (!Number.isInteger(asked) || asked < 1 || asked > 1000) return { ok: false, error: 'limit must be 1 to 1000' };
    const limit = Math.min(asked, this.pageMax);
    const after = req.after_id === undefined ? '' : String(req.after_id);
    const from = after ? rows.findIndex((r) => r.id === after) + 1 : 0;
    if (after && from === 0) return { ok: false, error: 'after_id: no message with that id' };
    const out = rows.slice(from, from + limit);
    return { ok: true, messages: out.map(listRow), more: from + limit < rows.length, last_id: out.at(-1)?.id ?? '' };
  }

  private outRow(to: string, prec: string, subj: string, text: string, state = 'queued', service = STATION_LOG.service): Row {
    const n = ++this.serial;
    const id = `${this.station}-${n}`;
    const serial = String(n).padStart(4, '0');
    const row: Row = {
      record: this.inbox.length + this.outbox.length + 10, id, direction: 'out', dtg: '3290411', prec, from: this.station, to, serial,
      type: 'GENADMIN', state: 'NEW', core_state: state, mine: false, read: false,
      processed: false, discarded: false, delivered: false, format_error: false, enciphered: false, tag: '', corrected: false,
      created_at: T0, qsl: [], body: practiceBody(this.station, to, prec, serial, subj, text), corrected_text: '', attempts: 0,
      events: [{ seq: 1, ts: T0, text: `queued ${PREC_WORD[prec] ?? prec} for ${to}` }],
      service,
    };
    this.outbox.unshift(row);
    if (state === 'queued') this.writeTick(row.id);
    return row;
  }

  private answer(req: CoreRequest): CoreReply {
    const s = (k: string) => (req[k] === undefined ? '' : String(req[k]));
    if (req.cmd === 'setup_status') {
      return this.setupNeeded
        ? { ok: true, setup_needed: true, next: 'Give this station its call sign.' }
        : { ok: true, setup_needed: false };
    }
    if (req.cmd === 'setup_station') return this.setupStation(s('call'));
    // In setup mode the form calls answer for SETUP only (docs/api.md, First start), as the
    // real core 76390b1 does: form_get, form_check, form_submit.
    if (this.setupNeeded && (req.cmd === 'form_get' || req.cmd === 'form_check' || req.cmd === 'form_submit')) {
      if (s('form') !== 'SETUP') return { ok: false, error: `form ${s('form')} isn't open yet: set up the station first (form SETUP)` };
      if (req.cmd === 'form_get') return { ok: true, form: 'SETUP', ...SETUP_FORM, prefilled: false };
      const problems = setupProblems(s('call'));
      if (req.cmd === 'form_check') return { ok: true, form: 'SETUP', ready: problems.length === 0, problems };
      if (problems.length) return { ok: false, form: 'SETUP', error: 'some fields need a look', problems };
      const result = this.setupStation(s('call'));
      if (!result.ok) return { ok: false, form: 'SETUP', error: String(result.error), problems: [] };
      return { ok: true, form: 'SETUP', action: 'setup_station', next: result.next, next_forms: [], result };
    }
    // The guide answers in setup mode too, from the built-in pages (docs/api.md, Guide).
    if (req.cmd === 'help_ask') return this.guide.ask(req, this.helpStatus);
    if (req.cmd.startsWith('guide_')) return this.guide.handle(req, { training: this.training, callSet: !this.setupNeeded, sentOwn: this.outbox.some((m) => m.core_state !== 'cancelled' && !/\b(TAPE|BUNDLE) \S+ PART \d/.test(m.body)) });
    if (this.setupNeeded) {
      if (req.cmd === 'status') return { ok: true, setup_needed: true, next: SETUP_NEXT };
      return { ok: false, error: 'this box has no station call yet: fill in form SETUP (or setup_station) first' };
    }
    switch (req.cmd) {
      case 'steps': case 'step_prepare': case 'step_confirm': case 'step_cancel':
        return this.steps.handle(req.cmd, s);
      case 'ale_calls': case 'ale_call_prepare': case 'ale_call_confirm': case 'ale_call_cancel': case 'ale_call_release':
        return this.ale.handle(req.cmd, s);
      case 'roundtrip_status': case 'roundtrip_start':
        return this.roundtrip.handle(req.cmd);
      case 'status':
        return this.status();
      case 'training_status':
      case 'training':
        return this.trainingCall(req);
      case 'emcon':
        // Without `on` it only reports. EMCON on turns every standing mode off, and gale-key revokes its grants
        // (the core's docs/api.md, "standing_prepare, standing_off"; core.cpp set_emcon): the stub's standing set
        // stands for both. Off grants nothing back: each mode waits for its own y again.
        if (s('on') === 'Y' || s('on') === 'N') this.emcon = s('on') === 'Y';
        if (this.emcon) this.standing.clear();
        return { ok: true, emcon: this.emcon };
      case 'list': {
        const dir = (pg: CoreReply) => (pg.ok ? { ...pg, dir: s('dir') === 'out' ? 'out' : 'in' } : pg);
        if (s('dir') === 'out') return dir(this.page(this.outbox, req));
        // As the real core: processed and discarded are hidden unless include_processed.
        const rows = this.inbox.filter((r) =>
          (this.yes(req.include_processed) || (!r.processed && !r.discarded)) &&
          (!this.yes(req.hide_delivered) || !r.delivered) &&
          (!this.yes(req.mine) || r.mine));
        return dir(this.page(rows, req));
      }
      case 'queue':
        return {
          ok: true,
          messages: this.outbox.filter((m) => m.core_state === 'queued').map((m) => ({
            id: m.id, direction: 'out', from: m.from, to: m.to, prec: m.prec, precedence: PREC_WORD[m.prec] ?? m.prec,
            state: m.core_state, attempts: m.attempts, sends: 0, created_at: m.created_at, updated_at: m.created_at,
            delivery_state: deliveryState(m), receipted: !!m.receipted, receipt: m.receipt ? { ...m.receipt } : null,
            ...(this.gapLeftS(m) ? { held_for_gap_s: this.gapLeftS(m) } : {}),
          })).reverse(),
        };
      case 'get': {
        const m = this.find(s('id'));
        if (!m) return { ok: false, error: 'no message with that id' };
        if (this.yes(req.read) && m.direction === 'in') {
          m.read = true;
          m.state = derive(m, this.station);
        }
        return {
          ok: true,
          messages: [{
            id: m.id, direction: m.direction, from: m.from, to: m.to, prec: m.prec, precedence: PREC_WORD[m.prec] ?? m.prec,
            state: m.core_state, attempts: m.attempts, sends: 0, created_at: m.created_at, updated_at: m.created_at, body: m.body,
            service: m.service ?? STATION_LOG.service, world: m.service ?? STATION_LOG.service,
            ...(m.direction === 'out' ? { delivery_state: deliveryState(m), receipted: !!m.receipted, receipt: m.receipt ? { ...m.receipt } : null } : {}),
            ...(this.gapLeftS(m) ? { held_for_gap_s: this.gapLeftS(m) } : {}),
            ...(m.direction === 'in' ? { receipt_for: m.receipt_for ?? '' } : {}),
          }],
          inbox: [listRow(m)],
          events: m.events.map((e) => ({ ...e })),
          props: {
            precedence: PREC_WORD[m.prec] ?? m.prec, compress: false, encrypt: false, key: '', source: m.from, destination: m.to,
            ale: m.from, data_rate: receptionOf(m) ? '600 bps' : '', interleave: receptionOf(m) ? 'short' : '', checksum: 'pass',
            props_note: "data rate and interleave belong to the modem; the core doesn't see them",
          },
          // How it was heard sits beside messages, not inside messages[0]: null when there is none
          // (api_inbox.cpp:1846, core-api.json get.reception).
          reception: receptionOf(m),
          decoded: '',
          decoded_note: 'Sent in the clear: nothing to decode.',
          corrected_text: m.corrected_text,
        };
      }
      case 'pending': {
        // Modem decodes aren't in pending (not a message to act on), nor its errors (80f5721).
        const rows = this.inbox.filter((r) => !r.processed && !r.discarded && !r.unverified);
        const errs = this.errorRows.filter((e) => !e.discarded);
        const limit = Math.max(1, Number(req.limit ?? 200) || 200);
        return {
          ok: true, pending_count: rows.length, errors_count: errs.length, last_processed: this.lastProcessed,
          pending: rows.slice(0, limit).map(listRow),
          errors: errs.slice(0, limit).map(({ discarded: _d, ...e }) => ({ ...e, errors: [...e.errors] })),
        };
      }
      case 'mark': {
        const st = s('state');
        if (!MARKS.includes(st)) return { ok: false, error: 'state is processed, discarded, reviewed or new' };
        const err = this.errorRows.find((e) => e.id === s('id'));
        if (err) {
          if (st === 'discarded') err.discarded = true;
          if (st === 'new') err.discarded = false;
          return { ok: true, id: err.id, state: err.discarded ? 'DISC' : 'NEW' };
        }
        const got = this.incoming(s('id'));
        if ('error' in got) return { ok: false, error: got.error };
        const m = got.m;
        if (st === 'new') {
          m.read = false;
          m.processed = false;
          m.discarded = false;
        } else if (st === 'reviewed') m.read = true;
        else if (st === 'processed') m.processed = true;
        else m.discarded = true;
        m.state = derive(m, this.station);
        if (st === 'processed') this.lastProcessed = m.id;
        return { ok: true, id: m.id, state: m.state };
      }
      case 'mark_all': {
        // As the real core 80f5721: it marks whatever is in the list now, and returns the ids it marked.
        const state = s('state');
        if (s('list') === 'errors') {
          const errs = this.errorRows.filter((e) => !e.discarded);
          for (const e of errs) e.discarded = true;
          return { ok: true, marked: errs.length, ids: errs.map((e) => e.id), state };
        }
        const rows = this.inbox.filter((r) => !r.processed && !r.discarded && !r.unverified);
        for (const r of rows) {
          if (state === 'discarded') r.discarded = true;
          else r.processed = true;
          r.state = derive(r, this.station);
        }
        if (rows.length) this.lastProcessed = rows.at(-1)!.id;
        return { ok: true, marked: rows.length, ids: rows.map((r) => r.id), state };
      }
      case 'qsl': {
        const got = this.incoming(s('id'));
        if ('error' in got) return { ok: false, error: got.error };
        const m = got.m;
        // A message that takes no receipt (a modem decode: only ACP 127 traffic takes one): send=Y
        // marks nothing and says why, marked false (fix/s3-core-qsl-noreceipt).
        // 7a715fc: every answer carries the frame's acknowledgement; one that sends nothing says why.
        const ack = { frame_ack: m.frame_ack ?? '', frame_ack_reason: m.frame_ack_reason ?? '' };
        if (this.yes(req.send) && m.unverified) return { ok: true, id: m.id, sent: false, out_id: '', marked: false, ...ack, not_sent: 'an unverified modem decode takes no receipt; K the message the core read from it' };
        // The receipt carries the source message's service, so a crossing is caught (api_inbox.cpp).
        // A refused receipt fails the call and leaves the QSL state as it was (2d007ad).
        const rtQsl = this.yes(req.send) ? this.route(m.service ?? STATION_LOG.service, m.from) : null;
        if (rtQsl && !rtQsl.ok) return { ok: false, error: `receipt refused: ${rtQsl.refusal}` };
        // After the route: a crossing is refused as before; then a row with a receipt already sends none.
        if (this.yes(req.send) && m.receipt_id) {
          const was = this.outbox.find((r) => r.id === m.receipt_id);
          return { ok: true, id: m.id, sent: false, out_id: '', marked: false, ...ack, not_sent: `a receipt for it was already sent: ${m.receipt_id} is ${was?.core_state ?? 'gone'}` };
        }
        const setQsl = !m.qsl.includes(this.station);
        if (setQsl) m.qsl.push(this.station);
        m.state = derive(m, this.station);
        if (!rtQsl) return { ok: true, id: m.id, sent: false, out_id: '', marked: true, ...ack };
        const out = this.outRow(m.from, 'R', 'QSL', `QSL ${m.id}`, 'queued', rtQsl.service);
        this.undoOnNo.set(out.id, { kind: 'receipt', source: m.id, setQsl });
        m.receipt_id = out.id;
        if (m.remoteOutId) out.airReceiptFor = m.remoteOutId;
        return { ok: true, id: m.id, sent: true, out_id: out.id, not_sent: '', ...(this.emcon ? { emcon: 'EMCON is on: the receipt waits in the outbox' } : {}), marked: true, ...ack };
      }
      case 'export':
        if (!this.find(s('id'))) return { ok: false, error: 'no message with that id' };
        return { ok: true, id: s('id'), folder: 'export', files: [`${s('id')}.txt`] };
      case 'report_export': {
        // 80f5721 api_inbox.cpp report_export: report's own errors, else KIND-FROM-TO.txt in the export
        // folder, KIND as report names it, lower case (api_inbox.cpp:1655; gale-term's name, tools/gale_term.py:4537).
        const r = this.answer({ ...req, cmd: 'report' });
        if (!r.ok) return r;
        const file = `${String(r.kind)}-${String(r.from)}-${String(r.to)}.txt`;
        this.exported.push(file);
        return { ok: true, kind: r.kind, from: r.from, to: r.to, folder: 'export', file, bytes: String(r.text ?? '').length };
      }
      case 'reply_draft': {
        // 80f5721 api_inbox.cpp reply_draft: nothing is sent or stored.
        const m = this.inbox.find((r) => r.id === s('id'));
        if (!m) return { ok: false, error: 'no received message with that id' };
        const subj = /SUBJ\/([^/\r\n]*)/.exec(m.body)?.[1] ?? '';
        const acp = m.type === 'GENADMIN';
        const to = m.from;
        return {
          // A reply carries the source message's service.
          ok: true, template: acp ? 'GENADMIN_SIMPLE' : 'FREE_FORM', procedure: '', service: m.service ?? STATION_LOG.service, to, to_station: m.from, subject: subj, prec: m.prec,
          values: { to, to_station: m.from, prec: m.prec, subj, ...(acp ? { routing: to } : {}) },
          in_reply_to: { id: m.id, from: m.from, subject: subj, serial: m.serial },
        };
      }
      case 'tag': {
        const got = this.incoming(s('id'));
        if ('error' in got) return { ok: false, error: got.error };
        const m = got.m;
        m.tag = s('text');
        return { ok: true, id: m.id, tag: m.tag };
      }
      case 'correct': {
        const got = this.incoming(s('id'));
        if ('error' in got) return { ok: false, error: got.error };
        const m = got.m;
        m.corrected_text = s('body');
        m.corrected = m.corrected_text !== '';
        return { ok: true, id: m.id, corrected: m.corrected };
      }
      case 'retransmit': {
        if (s('confirm') !== 'Y') return { ok: false, error: 'retransmit keys the radio: send confirm=Y once the operator has said yes' };
        const m = this.find(s('id'));
        if (!m) return { ok: false, error: 'no message with that id' };
        // The retransmit carries the source message's service, so a crossing is caught (api_inbox.cpp).
        const rtRt = this.route(m.service ?? STATION_LOG.service, s('to') || m.from);
        if (!rtRt.ok) return { ok: false, error: rtRt.refusal };
        const out = this.outRow(s('to') || m.from, m.prec, 'RETRANSMIT', m.id, 'queued', rtRt.service);
        return {
          ok: true, id: m.id, out_id: out.id, to: out.to, key: s('key'), route: this.modem,
          route_note: "everything goes out the station's one transmit route until transmit is unlocked",
        };
      }
      case 'station_card':
        return { ok: true, station: this.station, fingerprint: 'PRAC TICE FING ERPR', card: `PNA STATION CARD 1\nSTATION ${this.station}\nEND\n` };
      case 'search':
        return this.search(req);
      case 'log':
        if (req.stream !== undefined) return this.logStream(req);
        return { ok: true, events: this.logLines.filter((e) => e.seq > Number(req.after ?? 0)).map(({ dir: _d, ...e }) => ({ ...e })), last: this.logLines.at(-1)?.seq ?? 0 };
      case 'activity_counters':
        return {
          ok: true, session_since: T0 - 4000, watched_routes: 0, routing: false, stored: this.inbox.length,
          received_session: this.logLines.filter((e) => e.id && e.text.startsWith('received ')).length,
          processed_session: this.inbox.filter((r) => r.processed).length, duplicates_session: 0, purged_session: 0,
        };
      case 'report':
        return this.report(req);
      case 'bbs_get':
        return this.bbsGet();
      case 'bbs_set':
        return this.bbsSet(req);
      case 'purge':
        return this.purge(req);
      case 'guard_list':
        return { ok: true, items: [...this.guard] };
      case 'guard_set': {
        const items = s('items').split(',').map((x) => x.trim().toUpperCase()).filter(Boolean);
        const cm = items.find((x) => x.endsWith('-CM'));
        if (cm) return { ok: false, error: `guard list: give calls without -CM (${cm})` };
        this.guard = items;
        return { ok: true, items: [...this.guard] };
      }
      case 'alias_list':
        return { ok: true, aliases: this.aliases.map((a) => ({ ri: a.ri, members: [...a.members] })) };
      case 'alias_set': {
        const ri = s('ri').trim().toUpperCase();
        const members = s('members').split(';').map((x) => x.trim().toUpperCase()).filter(Boolean);
        if (!ri || !members.length) return { ok: false, error: 'give the RI and its members (A;B;C)' };
        this.aliases = [...this.aliases.filter((a) => a.ri !== ri), { ri, members }];
        return { ok: true };
      }
      case 'alias_del': {
        const ri = s('ri').trim().toUpperCase();
        if (!this.aliases.some((a) => a.ri === ri)) return { ok: false, error: `no alias ${ri}` };
        this.aliases = this.aliases.filter((a) => a.ri !== ri);
        return { ok: true };
      }
      case 'route_list':
        return {
          ok: true, routing: this.bbs.routing, broadcast_ri: this.bbs.broadcast_ri, auto_send: this.autoSendWhyNot() === '',
          auto_send_why_not: this.autoSendWhyNot(), rules: this.rules.map((r, i) => ({ ...r, ale: [...r.ale], pos: i + 1, service: r.service, world: r.service })),
          routed: this.routed.slice(-20).map((x) => ({ ...x })),
        };
      case 'route_set':
        return this.routeSet(req);
      case 'route_del': {
        const id = Number(s('id'));
        if (!this.rules.some((r) => r.id === id)) return { ok: false, error: `no rule ${s('id')}` };
        this.rules = this.rules.filter((r) => r.id !== id);
        return { ok: true };
      }
      case 'route_move': {
        const id = Number(s('id'));
        const i = this.rules.findIndex((r) => r.id === id);
        if (i < 0) return { ok: false, error: `no rule ${s('id')}` };
        const to = req.to !== undefined ? Math.max(0, Math.min(this.rules.length - 1, Number(req.to) - 1)) : s('dir') === 'up' ? Math.max(0, i - 1) : Math.min(this.rules.length - 1, i + 1);
        const [r] = this.rules.splice(i, 1);
        this.rules.splice(to, 0, r);
        return { ok: true };
      }
      case 'route_rerun':
        return this.routeRerun(req);
      case 'keys_list':
        return this.settings.handle(req)!;
      case 'identity_get':
        return this.identityGet(req);
      case 'identity_set':
        return this.identitySet(req);
      case 'parts_queue':
        return this.partsQueue(req);
      case 'parts_queue_send':
        return this.partsQueueSend(req);
      case 'parts_queue_drop':
        return this.partsQueueDrop(req);
      case 'parts_list': {
        // As the real core 76390b1: {hold_s, sets, requests[{id, from, kind, tag, missing, states}]};
        // open requests (a part waiting, flagged or held) unless all.
        const by = new Map<string, PartAsk[]>();
        for (const a of this.partAsks) by.set(a.request, [...(by.get(a.request) ?? []), a]);
        const requests = [...by.entries()]
          .filter(([, as]) => this.yes(req.all) || as.some((a) => a.state === 'waiting' || a.state === 'flagged' || a.state === 'held'))
          .map(([id, as]) => ({ id, from: as[0].station, kind: as[0].kind === 'TAPE' ? 'tape' : 'bundle', tag: as[0].tag, missing: as.map((a) => a.part), states: as.map((a) => a.state) }));
        return { ok: true, hold_s: 259200, sets: [], requests };
      }
      case 'hold':
      case 'release':
      case 'cancel':
      case 'requeue': {
        const m = this.outbox.find((r) => r.id === s('id'));
        if (!m) return { ok: false, error: `no message ${s('id')} of ours` };
        // The real core's states and words (core.cpp Core::hold, release, cancel, requeue; #28 item 4):
        // hold a queued message, release a held one, cancel a queued, held, written, sent, unacked or
        // failed one, requeue a failed, unacked, cancelled, expired, written or held one.
        // A station receipt stops retries of that copy.
        if (req.cmd === 'requeue' && m.receipted && m.receipt) return { ok: false, error: `receipted by ${m.receipt.by} at ${new Date(m.receipt.at * 1000).toISOString().slice(0, 16).replace('T', ' ')}Z: next hop receipted` };
        if (req.cmd === 'hold' && !HOLD_FROM.includes(m.core_state)) return { ok: false, error: `${m.id} is ${m.core_state}; only queued traffic can be held` };
        if (req.cmd === 'release' && !RELEASE_FROM.includes(m.core_state)) return { ok: false, error: `${m.id} is ${m.core_state}, not held` };
        if (req.cmd === 'requeue' && !REQUEUE_FROM.includes(m.core_state)) return { ok: false, error: `${m.id} is ${m.core_state}; only failed, unacked, cancelled, expired, written or held traffic can be requeued` };
        if (req.cmd === 'cancel' && !CANCEL_FROM.includes(m.core_state)) return { ok: false, error: `${m.id} is ${m.core_state}; only queued, held, written, sent, unacked or failed traffic can be cancelled` };
        const was = m.core_state;
        m.core_state = { hold: 'held', release: 'queued', cancel: 'cancelled', requeue: 'queued' }[req.cmd];
        if ((req.cmd === 'release' || req.cmd === 'requeue') && was === 'held') this.undoOnNo.set(m.id, { kind: 'held' });
        else this.undoOnNo.delete(m.id);
        // The core writes the burst again on its tick, and it waits for its key (written).
        if (m.core_state === 'queued') this.writeTick(m.id);
        return { ok: true, id: m.id, state: m.core_state };
      }
      case 'services_list': {
        const list = this.services();
        return { ok: true, services: list, worked: list.filter((x) => x.worked).map((x) => x.service) };
      }
      case 'compose_templates': {
        // Each procedure and template says the `services` it may go in (the core's docs/api.md,
        // "Services": a service offers only the formats its table lists).
        // Core ee0b898 (ROADMAP 2026-11-29 22:28Z): every format goes in every service, but a format
        // that is enciphered by definition (codress) only where the table's cipher lock allows it.
        const offers = (proc: string) => this.services().filter((x) => proc !== 'ACP127_CODRESS' || x.formats.includes(proc)).map((x) => x.service);
        // A template's services: those any of its procedures may go in.
        const tplOffers = (procs: string[]) => [...new Set(procs.flatMap(offers))];
        const tpl = (id: string, summary: string) => ({
          id, title: TEMPLATE_TITLE[id], summary, procedure: TEMPLATE_PROCS[id].usual, prec: 'R', procedures: TEMPLATE_PROCS[id].procs, services: tplOffers(TEMPLATE_PROCS[id].procs),
        });
        return {
          ok: true,
          procedures: PROCS.map((p) => ({ ...p, available: true, services: offers(p.id) })),
          templates: [
            tpl('GENADMIN_SIMPLE', 'A short administrative message: subject and remarks.'),
            tpl('FREE_FORM', 'Any text.'),
            tpl('PLAIN', 'Your text alone, with no set format, for a service that sends plain text.'),
            tpl('COMSPOT', 'Reports a communications event or your planned operations.'),
          ],
        };
      }
      case 'compose_form': {
        const t = s('template');
        const fields = this.templateFields(t);
        if (!fields) return { ok: false, error: `There is no template called "${t}".` };
        const pk = pickProc(t, req.procedure);
        if ('error' in pk) return { ok: false, error: pk.error };
        return { ok: true, template: t, title: TEMPLATE_TITLE[t], procedure: pk.proc, fields };
      }
      case 'form_list': case 'form_get': case 'form_check': case 'form_submit':
      case 'form_template_get': case 'form_template_put': case 'form_template_reset':
      case 'keymaster_list': case 'keymaster_accept': case 'keymaster_refuse':
      case 'cards_list': case 'card_check': case 'rally_status': case 'handout_import':
        return this.forms.handle(req) ?? { ok: false, error: `${req.cmd}: not in this core yet` };
      case 'send_voice':
        return { ok: false, error: "voice profile is not offered by the message's service" };
      case 'voice_audio':
        return { ok: false, error: 'no live speech for this message' };
      case 'capture_audio':
        return this.radio.handle(req, this.isPractice) ?? { ok: false, error: `unknown cmd ${req.cmd}` };
      case 'compose_check':
        return this.check(req, false);
      case 'compose_send':
        return this.check(req, true);
      case 'tuner_status':
      case 'tuner_recall':
      case 'tuner_bypass':
      case 'tuner_antenna':
      case 'tuner_set':
      case 'tuner_tune':
      case 'tuner_store':
        return this.tunerAnswer(req);
      case 'scanner_status': case 'scanner_hold': case 'scanner_release': case 'scanner_record': case 'scanner_plan':
      case 'word_feed': case 'heard_stations': case 'station_health': case 'captures_list':
        // station_health's radio_table is the controller's rows, the same ones receivers_status gives.
        this.radio.radioTable = () => this.rx.handle({ cmd: 'receivers_status' }) ?? { ok: false };
        return this.radio.handle(req, this.isPractice) ?? { ok: false, error: `${req.cmd}: not in this core yet` };
      case 'scanner_trim':
        return this.radio.handle(req, this.isPractice) ?? { ok: false, error: `unknown cmd ${req.cmd}` };
      // The operator's y (the core's docs/api.md, "key_prepare, key_confirm, key_cancel"; the errors
      // are the core's). A prepare names a message `written` in the outbox, by msg_id or burst; what
      // the core holds for it is bound to this connection (the stub's `conn`, bumped when the link
      // drops) and dropped with it; key_confirm under 0.5 s after it is refused, still held. Its
      // `confirm` is the summary the kiosk shows: the message's own service, the channel the station
      // controller chose for that service (a label, never a frequency), and `id`, whether the
      // service's table needs a station ID. No station-wide service is in it. key_confirm hands the
      // message down: it stays written until its result (deliverKeyResults).
      case 'key_prepare': {
        const msg = s('msg_id') || s('burst').replace(/\.wav$/, '');
        if (!msg) return { ok: false, error: 'give msg_id or burst: the written burst the y dialog keys' };
        const m = this.outbox.find((r) => r.id === msg);
        if (!m) return { ok: false, error: `no message or burst ${msg} of ours` };
        if (m.core_state !== 'written') return { ok: false, error: `${msg} is ${m.core_state}, not written: only a written burst is prepared` };
        if (this.emcon) return { ok: false, error: 'EMCON is on: nothing is keyed' };
        for (const [k, v] of this.keyPrepared) if (v.msg_id === msg && v.state === 'prepared') this.keyPrepared.set(k, { ...v, state: 'cancelled' });
        return { ok: true, ...this.keyPrepare(msg, m.service ?? STATION_LOG.service) };
      }
      case 'standing_prepare': {
        const mode = s('mode');
        if (!['machine', 'routing', 'auto_qsl', 'ale', 'ale_follow_on'].includes(mode)) return { ok: false, error: 'mode: machine, routing, auto_qsl or ale' };
        if (this.emcon) return { ok: false, error: 'EMCON is on: no standing grant' };
        // The mode's service is named; none is never read as any default (api_key.cpp).
        if (!s('service')) return { ok: false, error: 'give the service the mode is for (service)' };
        {
          const t = this.services().find((x) => x.service === s('service'));
          if (!t) return { ok: false, error: `refused: ${noTable(s('service'))}` };
          if (!t.worked) return { ok: false, error: `refused: the ${t.service} service is off on this station` };
          if (!t.automatic_modes.includes(mode)) return { ok: false, error: `refused: the ${t.service} service's table does not allow ${mode}` };
        }
        const id = `KP-${(++this.keySeq).toString(16).padStart(16, '0')}`;
        this.keyPrepared.set(id, { msg_id: '', burst: '', standing: mode, service: s('service'), state: 'prepared', conn: this.conn, at: this.now() });
        return { ok: true, prepare_id: id, expires_s: 120, confirm: { kind: 'standing', mode, service: s('service') } };
      }
      case 'standing_off': {
        // The core turns the mode off at once and revokes it (the core's api_key.cpp, standing_off).
        const mode = s('mode');
        if (!['machine', 'routing', 'auto_qsl', 'ale', 'ale_follow_on', 'all'].includes(mode)) return { ok: false, error: 'mode: machine, routing, auto_qsl, ale or all' };
        if (mode === 'all') this.standing.clear();
        else this.standing.delete(mode);
        const gk = { reached: true, answered: true, ok: true, accepted: true, exit: 0, reason: '' };
        return { ok: true, mode, on: false, controller: gk, gale_key: { ...gk } };
      }
      case 'key_confirm': {
        const id = s('prepare_id');
        if (!id) return { ok: false, error: 'give prepare_id' };
        const k = this.keyPrepared.get(id);
        if (!k || k.state !== 'prepared') return { ok: false, error: 'no such y dialog held (cancelled, used or expired): open it again' };
        if (k.conn !== this.conn) return { ok: false, error: 'that y dialog was opened on another connection: confirm it there, or open it again here' };
        if (s('confirm') !== 'Y') return { ok: false, error: 'confirm: Y, after the operator said yes (still held)' };
        if (this.now() - k.at < 500) return { ok: false, error: 'too soon after the prompt (under 0.5 s): gale-key would refuse it; still held' };
        k.state = 'confirmed';
        // The controller's reply, frequency-free; the same object as `gale_key` for one release.
        const keyed = this.keyResult === 'keyed';
        const gk = { reached: true, answered: true, ok: keyed, accepted: keyed, exit: keyed ? 0 : 3, reason: keyed ? '' : 'refused: practice refusal' };
        if (k.standing) {
          if (gk.ok) this.standing.add(k.standing);
          return { ok: true, kind: 'standing', mode: k.standing, service: k.service, on: gk.ok, controller: gk, gale_key: { ...gk } };
        }
        // The controller's channel for the service, read again just before the submit (api_key.cpp):
        // when the radio moved since the question, nothing is sent; the answer holds a new dialog
        // for the new channel, the old one is spent, and the kiosk asks the y again.
        const now = this.sendChannel[k.service ?? ''] ?? '';
        if (now !== k.channel) {
          return {
            ok: true, kind: 'air', msg_id: k.msg_id, burst: k.burst, asked: false, channel_was: k.channel, channel: now, ...this.keyPrepare(k.msg_id, k.service ?? ''),
            note: `the station controller's channel moved from ${k.channel} to ${now}: nothing sent; ask the y again`,
          };
        }
        this.keyAsked.push(k.msg_id);
        this.undoOnNo.delete(k.msg_id);
        // ?refuse=SERVICE: gale-key refuses a key in that service at once, as it did on Gangleri
        // 2026-11-30 08:49:26Z (no table for the service): the message fails, its event says why.
        if (this.refuseService && (k.service ?? '') === this.refuseService) {
          const m = this.outbox.find((r) => r.id === k.msg_id);
          if (m && m.core_state === 'written') {
            m.core_state = 'failed';
            m.events.push({ seq: (m.events.at(-1)?.seq ?? 0) + 1, ts: Math.floor(this.now() / 1000), text: `not keyed: gale-key: no table for ${this.refuseService}` });
          }
          this.keyAsked = this.keyAsked.filter((x) => x !== k.msg_id);
        }
        // ?receipts=1, the round trip: the key's result comes a second later, as gale-key's would.
        if (this.receiptsBack || this.airOwn) setTimeout(() => this.deliverKeyResults(), 1000);
        return { ok: true, kind: 'air', msg_id: k.msg_id, burst: k.burst, asked: true, controller: gk, gale_key: { ...gk }, note: "the message stays written until gale-key's BURST.key.json says keyed (sent) or refused (failed)" };
      }
      case 'key_cancel': {
        const id = s('prepare_id');
        if (!id) return { ok: false, error: 'give prepare_id' };
        const k = this.keyPrepared.get(id);
        const dropped = !!k && k.state === 'prepared' && k.conn === this.conn;
        if (dropped) {
          k!.state = 'cancelled';
          if (k!.msg_id) this.undoNo(k!.msg_id);
        }
        return { ok: true, prepare_id: id, dropped };
      }
      case 'net_list': case 'net_open': case 'net_checkin': case 'net_checkout': case 'net_close': case 'net_status': case 'net_callup':
        // Nets (18d33ed; docs/api.md "Nets"): net, a one-element list of the net's row, as the core answers.
        return this.netRecords.handle(req.cmd, { ...req, net: req.cmd === 'net_list' || req.cmd === 'net_open' ? req.net : s('net') || this.net }) ?? { ok: false, error: `unknown cmd ${req.cmd}` };
      case 'book_export':
        return this.settings.served ? { ok: true, csv: this.bookCsv() } : { ok: false, error: 'unknown cmd book_export' };
      case 'book_import':
        return this.settings.served ? this.bookImport(String(req.csv ?? ''), String(req.service ?? req.world ?? '')) : { ok: false, error: 'unknown cmd book_import' };
      case 'audio_status': case 'audio_set':
        return this.audio.handle(req) ?? { ok: false, error: `unknown cmd ${req.cmd}` };
      case 'rx_log': case 'receivers_status':
        return this.rx.handle(req) ?? { ok: false, error: `unknown cmd ${req.cmd}` };
      case 'settings_list': case 'settings_set': case 'settings_reset': case 'keying_settings': case 'sched_list': case 'sched_put': case 'sched_remove':
      case 'channels_list': case 'channel_put': case 'channel_remove': case 'channels_reload': case 'book_list': case 'book_put': case 'book_remove':
      case 'key_import': case 'key_open': case 'key_zeroize': case 'cipher_status': case 'cipher_install': case 'cipher_remove':
        return this.settings.handle(req) ?? { ok: false, error: `unknown cmd ${req.cmd}` };
      default:
        return { ok: false, error: `${req.cmd}: not in this core yet` };
    }
  }

  /**
   * A y dialog for one written message, held on this connection: bound to the message, its service
   * and the channel the station controller chooses for that service now. `confirm` is the summary
   * the kiosk shows.
   */
  private keyPrepare(msg: string, svc: string): { prepare_id: string; expires_s: number; confirm: Record<string, unknown> } {
    const id = `KP-${(++this.keySeq).toString(16).padStart(16, '0')}`;
    const channel = this.sendChannel[svc] ?? '';
    this.keyPrepared.set(id, { msg_id: msg, burst: `${msg}.wav`, standing: '', service: svc, channel, state: 'prepared', conn: this.conn, at: this.now() });
    const table = this.services().find((x) => x.service === svc);
    return { prepare_id: id, expires_s: 120, confirm: { kind: 'air', service: svc, channel, control: 'local', id: table?.station_id === true, ptt: 'rts', msg_id: msg, burst: `${msg}.wav` } };
  }

  /** false: identity_set's reload-identity to the scanner fails (the file is still written). */
  reloadIdentityOk = true;
  /** Services whose identity file isn't there (identity_get file_found false), by name. */
  identityMissing = new Set<string>();

  /** One service's identity entry, as identity_get gives it. */
  private identityOf(service: string): Record<string, unknown> {
    const found = !this.identityMissing.has(service);
    const a = found ? [...(this.radio.calls[service] ?? [])] : [];
    const t = tableOf(service)!;
    return { service, world: service, file_found: found, addresses: a, listen_only: t.listen_only_without_call && a.length === 0, own_error: this.radio.ownError[service] || null };
  }

  /** The service an identity call names, or the refusal (the core's docs/api.md, "identity_get, identity_set"). */
  private identityService(req: CoreRequest, needed: boolean): { service: string } | { error: string } {
    const named = this.requestService(req);
    if ('error' in named) return named;
    const withFile = TABLES.filter((t) => t.identity).map((t) => t.service);
    if (!named.service) {
      if (withFile.length === 1) return { service: withFile[0] };
      return needed ? { error: 'identity_set: name the service' } : { service: '' };
    }
    const t = tableOf(named.service);
    if (!t) return { error: noTable(named.service) };
    if (!t.identity) return { error: `the ${t.service} service keys without a call of its own: its calls are the station's own address` };
    return { service: t.service };
  }

  /**
   * identity_get {service} -> {ok, service, world, file_found, addresses[], listen_only,
   * own_error}; {} -> {ok, identities[]} (and, while exactly one service has a file, its fields
   * at the top, for one release). In training it reads the real file.
   */
  private identityGet(req: CoreRequest): CoreReply {
    const one = this.identityService(req, false);
    if ('error' in one) return { ok: false, error: one.error };
    if (one.service && (req.service !== undefined || req.world !== undefined)) return { ok: true, ...this.identityOf(one.service) };
    const ids = TABLES.filter((t) => t.identity).map((t) => this.identityOf(t.service));
    return { ok: true, identities: ids, ...(ids.length === 1 ? ids[0] : {}) };
  }

  /**
   * identity_set {service, addresses}: one string, the calls separated by spaces or commas, each
   * 1 to 15 of A-Z, 0-9 and @, case-folded, duplicates dropped, at most 32; "" is no call. The
   * core writes the service's file whole and sends the scanner reload-identity. Reply: {ok,
   * service, world, addresses[], listen_only, scanner_reloaded, scanner_own[]?, note?}. In
   * training (ask 39) it checks and writes nothing.
   */
  private identitySet(req: CoreRequest): CoreReply {
    const one = this.identityService(req, true);
    if ('error' in one) return { ok: false, error: one.error };
    const service = one.service;
    const list = callList(String(req.addresses ?? ''), 'addresses');
    if (typeof list === 'string') return { ok: false, error: list };
    const lo = tableOf(service)!.listen_only_without_call && list.length === 0;
    if (this.isPractice) {
      return { ok: true, training: true, service, world: service, addresses: list, listen_only: lo, written: false, scanner_reloaded: false,
        note: "training: the identity files belong to the whole box, so nothing was written; the real station's calls are unchanged" };
    }
    this.radio.calls[service] = list;
    delete this.radio.ownError[service];
    this.identityMissing.delete(service);
    if (!this.reloadIdentityOk) {
      return { ok: true, service, world: service, addresses: list, listen_only: lo, scanner_reloaded: false, note: 'the scanner could not be told: it reads the file at its next start' };
    }
    return { ok: true, service, world: service, addresses: list, listen_only: lo, scanner_reloaded: true, scanner_own: [...list] };
  }

  status(): Status {
    const count = (st: string) => this.outbox.filter((m) => m.core_state === st).length;
    return {
      ok: true,
      station: this.station,
      modem: this.modem,
      modem_ready: true,
      sending: '',
      queued: count('queued'),
      sent: count('sent'),
      acked: count('acked'),
      failed: count('failed'),
      unacked: count('unacked'),
      // The final receipt-back contract: receipted out rows, and of the unacked those with no receipt.
      receipted: this.outbox.filter((m) => m.receipted).length,
      unacked_not_receipted: this.outbox.filter((m) => m.core_state === 'unacked' && !m.receipted).length,
      held: count('held'),
      cancelled: count('cancelled'),
      // The stub hears no one else's traffic, garbles nothing and drops no frame.
      overheard: 0,
      garbled: 0,
      acks_waiting: 0,
      frames_dropped: 0,
      // 18d33ed: bursts written to the outbox that gale-key has not keyed yet.
      written: count('written'),
      // 270063f: whether the core can ask gale-key to key, the standing modes on, dialogs held.
      // `controller` is the station controller's state; `gale_key` the same for one release, `none` where no gale-key is fitted (core 23c80d4).
      ...({ keying: { controller: this.galeKey, gale_key: this.galeKeyFitted && this.galeKey !== 'none' ? this.galeKey : 'none', gale_key_fitted: this.galeKeyFitted && this.galeKey !== 'none', fitted: this.galeKeyFitted && this.galeKey !== 'none', ...(this.galeKeyFitted && this.galeKey !== 'none' ? {} : { gale_key_why: this.galeKey === 'none' ? 'no station controller is set up for this station' : "no gale-key: the station controller keys this station's radios" }), ...(this.galeKey === 'not answering' || this.galeKey === 'busy' ? { why: "gale-key isn't running (practice): nothing is keyed, bursts stay written" } : {}), standing: [...this.standing], held: [...this.keyPrepared.values()].filter((k) => k.state === 'prepared' && k.conn === this.conn).length } }),
      received: this.inbox.filter((r) => !r.unverified).length,
      unverified: this.inbox.filter((r) => r.unverified).length,
      emcon: this.emcon,
      cap: this.capBlock(),
      net: this.net,
      next_net: this.nextNet ? { ...this.nextNet } : null,
      link: {
        gate: false, stations: [{ station: 'AAM492', state: 'linked' }],
        ...(this.radio.scannerFitted ? { fitted: true } : { fitted: false, why: "no scanner is fitted: the station controller's radio table has no receiver that scans" }),
        ...(this.radio.socket && !this.isPractice ? { reachable: this.radio.answering, scanner: this.radio.state, plan: this.radio.planName(), clock: 'wwv', hold_window: this.radio.hold?.window ?? 0 } : {}),
      },
      clock: this.radio.clockFitted ? { fitted: true } : { fitted: false, why: 'no clock source is fitted: no scanner hears WWV and no GPS is read' },
      ...(this.tunerServed && this.tunerThere && this.tunerFitted ? { tuner: this.tunerForward ? this.tunerBlock ?? undefined : this.tuner.block() } : {}),
    } as Status;
  }

  /**
   * The second station profile (a radio head, `?profile=head`): one radio that transmits and receives,
   * keys itself (no gale-key), and has no scanner, tuner, clock source or GPS. The core says so
   * with `fitted: false` and a why on each part it does not have.
   */
  headProfile(): void {
    this.rx.head();
    this.radio.head();
    this.steps.head();
    // Har: the round-trip unit runs on Gangleri only (phoenix_nest_mars #8).
    this.roundtrip.hasUnit = false;
    // The station controller keys this station's radios itself: its keying is answering, and no gale-key is fitted.
    this.galeKeyFitted = false;
    this.tunerFitted = false;
  }

  // ---- TUNER (W3): the core forwards tuner_* to the tuner's socket (docs/ldg-tuner.md 5.7) ----

  /** false: a core without the tuner calls (76390b1): each answers "unknown cmd". */
  tunerServed = true;
  /** false: the core serves them, but the tuner's socket is not there. */
  tunerThere = true;
  /** false: no tuner is fitted (no tuner socket set): tuner_status answers ok with no block and `fitted: false`, status carries none. */
  tunerFitted = true;
  /** The stub's own tuner, modelled on section 5. */
  tuner = new StubTuner();
  /** Tests: forward each tuner_* request, as it came, to the real simulator instead. */
  tunerForward: ((req: CoreRequest) => Promise<CoreReply>) | null = null;
  /** The last block the forward gave: status carries it (a status read must not wait on the socket). */
  tunerBlock: Record<string, unknown> | null = null;

  private tunerRefused(): CoreReply | null {
    if (!this.tunerServed) return { ok: false, error: 'unknown cmd; use status, send, list, get (the stub as core 76390b1: no tuner calls)' };
    if (!this.tunerThere) return { ok: false, error: 'tuner: no socket (the tuner daemon is not running)' };
    return null;
  }

  /**
   * A tuner call as the core reads it (src/tuner.cpp): one flat object, each argument at the top
   * level. A nested value is refused as the core's parser refuses it (api_server.cpp
   * parse_flat_object), so a client that nests `args` fails here as it fails on the real core.
   */
  tunerFlat(req: CoreRequest): { cmd: string; args: Record<string, unknown> | undefined } | { error: string } {
    const { cmd, id: _id, expect_store: _store, ...rest } = req as CoreRequest & Record<string, unknown>;
    if (Object.values(rest).some((v) => v !== null && typeof v === 'object')) return { error: 'request must be one flat JSON object' };
    return { cmd, args: Object.keys(rest).length ? rest : undefined };
  }

  private tunerAnswer(req: CoreRequest): CoreReply {
    const no = this.tunerRefused();
    if (no) return no;
    if (!this.tunerFitted) {
      return req.cmd === 'tuner_status'
        ? { ok: true, tuner: null, fitted: false, why: 'no tuner is fitted: no tuner socket is set' }
        : { ok: false, error: 'no-tuner: no tuner is fitted: no tuner socket is set' };
    }
    if (this.tunerForward) return { ok: false, error: 'tuner: forwarded calls go through handleAsync' };
    const flat = this.tunerFlat(req);
    if ('error' in flat) return { ok: false, error: flat.error };
    const { cmd, args } = flat;
    const own = this.tunerArgs(cmd, args);
    if ('error' in own) return { ok: false, error: own.error };
    return this.tuner.request(own.args === undefined ? { cmd } : { cmd, args: own.args });
  }

  /**
   * As the core does (6397d05, "Tuner"): a channel goes by its designator and the core looks up
   * the frequency, which goes only to the local socket; a request holding freq_hz is refused.
   */
  tunerArgs(cmd: string, args: unknown): { args: unknown } | { error: string } {
    const a = args && typeof args === 'object' ? (args as Record<string, unknown>) : null;
    if (a && 'freq_hz' in a) return { error: `${cmd}: a frequency never comes in on this port; name the channel` };
    if (cmd === 'tuner_recall' && a && typeof a.channel === 'string') {
      const ch = this.settings.channels.find((c) => c.name === a.channel);
      if (!ch) return { error: `${cmd}: no channel ${a.channel} in the channel plan` };
      // The tuner departure (34bf6ef tuner.cpp): the plan's old column, or none for a channel entered by label.
      if (!ch.hz) return { error: `channel ${ch.name} has no frequency held for the tuner` };
      return { args: { freq_hz: ch.hz } };
    }
    return { args };
  }

  /** As handle(), but a tuner call is forwarded (and awaited) when tunerForward is set. */
  async handleAsync(req: CoreRequest): Promise<CoreReply> {
    // Only the operator's seven calls are forwarded: tuner_channel, tuner_pre_tx and tuner_post_tx
    // are the core's own (docs/ldg-tuner.md 5.7), so a client's answers "unknown cmd" as handle() does.
    if (typeof req.cmd === 'string' && (TUNER_CMDS as readonly string[]).includes(req.cmd) && this.tunerForward && !this.tunerRefused()) {
      const { expect_store: named, ...own } = req;
      this.calls.push({ ...own } as CoreRequest);
      const mode = this.training ? 'training' : 'real';
      if (named !== undefined) {
        this.expected.push({ at: this.calls.length - 1, cmd: req.cmd, expect_store: String(named) });
        // The core checks the store before it forwards anything (80f5721 ApiServer::handle).
        if (named !== mode) return { ok: false, error: `training is ${mode === 'training' ? 'on' : 'off'} now, so this was answered from the ${mode} store: nothing was done. Look again and send it once more.`, store_mismatch: true, expected: named, store_mode: mode };
      }
      const flat = this.tunerFlat(req);
      if ('error' in flat) return { ok: false, error: flat.error };
      const { cmd, args } = flat;
      const fwd = this.tunerArgs(cmd, args);
      if ('error' in fwd) return { ok: false, error: fwd.error };
      const r = await this.tunerForward(fwd.args === undefined ? { cmd } : { cmd, args: fwd.args });
      if (r && typeof r.tuner === 'object' && r.tuner) this.tunerBlock = r.tuner as Record<string, unknown>;
      const out: CoreReply = { ...r };
      if (this.training) out.training = true;
      out.store_mode = mode;
      return scrub(out) as CoreReply;
    }
    if (req.cmd === 'status' && this.tunerForward && this.tunerServed && this.tunerThere) {
      const r = await this.tunerForward({ cmd: 'tuner_status' });
      if (r && typeof r.tuner === 'object' && r.tuner) this.tunerBlock = r.tuner as Record<string, unknown>;
    }
    return this.handle(req);
  }

  // ---- BBS (W3): machine mode, the guard list, the RI alias map and the routing rules, as the
  // real core 76390b1 answers them (checked by hand against its line API) ----

  bbs = {
    machine_mode: false, accept: 'calls', ack: 'auto', ack_delay_ms: 2000, ack_to: '', commands_ct_only: true, max_errors: 3,
    accept_malformed: false, zee_multi: false, zee_max_bytes: 0, data_rate_bps: 600, duty_s: 120, remote_sync: false,
    purge_days: 30, auto_mark_days: 0, auto_per_hour: 12, routing: false, broadcast_ri: '',
  };
  guard: string[] = [STUB_STATION];
  aliases: { ri: string; members: string[] }[] = [];
  /** The routing rules. Each has its service: the core holds no rule without one (docs/api.md, "Services"). */
  rules: { id: number; match: string; route: string; ale: string[]; key: string; sched: string; compress: boolean; mark_processed: boolean; service: string }[] = [];
  private nextRule = 1;
  /**
   * route_list's `routed` (6397d05, audit A): the last routed messages, each with its rule, state
   * (due, queued, refused, failed), ale_pos (which of the rule's ALE addresses it is on, 0 the
   * first) and why. Tests set failed ones.
   */
  routed: { msg_id: string; rule: number; state: string; out_id: string; due: number; ale_pos: number; processed: boolean; why: string }[] = [];

  /**
   * The channel the station controller chooses for a send, by service (its `send_channel`): a
   * label, never a frequency. Made-up practice labels.
   */
  sendChannel: Record<string, string> = Object.fromEntries(TABLES.map((t) => [t.service, t.practice.channel]));

  /**
   * The core's one route function (src/route.cpp; docs/api.md, "Services"), in its own words. A
   * message's service is the one the send names, else its destination's book entry's. It is
   * refused with no service, with a service no table defines, and as a crossing when it differs
   * from the destination's, and while its service is off. Nothing else refuses a message for its
   * service.
   */
  route(service: string, to: string, send = true): { ok: true; service: string } | { ok: false; refusal: string } {
    const t = bookKey(to);
    const all = t === 'ALL';
    const entry = all || !t ? undefined : this.settings.book.find((b) => [b.name, b.call, b.ri, b.ale].includes(t));
    const dest = entry?.service ?? '';
    const svc = service || dest;
    const an = (x: string) => `${/^[aeiou]/.test(x) ? 'an' : 'a'} ${x}`;
    if (!svc) return { ok: false, refusal: all ? 'refused: a broadcast (ALL) needs its service named' : 'no service: an address not in the book needs the service picked at compose' };
    const tbl = this.services().find((x) => x.service === svc);
    if (!tbl) return { ok: false, refusal: `refused: ${noTable(svc)}` };
    if (dest && dest !== svc) return { ok: false, refusal: `refused: crossing: ${an(svc)} message to ${an(dest)} station (${entry!.name})` };
    // A send of a service that is off is refused; a record of it (a routing rule) is kept.
    if (send && !tbl.worked) return { ok: false, refusal: `refused: the ${svc} service is off on this station` };
    return { ok: true, service: svc };
  }

  /**
   * A station block (a card, a bundle or tape part, a resend: the core's send_block): ACP 127
   * plaindress, through the route function with the service the call names ("" takes the
   * destination's book entry's), then the service's formats. The service it goes in, or the
   * refusal in the core's words.
   */
  block(service: string, to: string): { service: string } | { error: string } {
    const rt = this.route(service.trim().toLowerCase(), to);
    if (!rt.ok) return { error: rt.refusal };
    // Core ee0b898 no longer gates on a table's formats (ROADMAP 2026-11-29 22:28Z).
    return { service: rt.service };
  }

  /**
   * A request's service: `service`, or `world` read as it for one release; both, differing, is
   * refused (api_server.cpp). "" when the request names none.
   */
  private requestService(req: CoreRequest): { service: string } | { error: string } {
    const low = (v: unknown) => (v === undefined || v === null ? '' : String(v).trim().toLowerCase());
    const service = low(req.service);
    const world = low(req.world);
    if (service && world && service !== world) return { error: `service ${service} and world ${world} differ: give service only` };
    return { service: service || world };
  }

  /** book_export: the book as CSV, a header row, the service column last. */
  bookCsv(): string {
    const q = (v: string) => (/[",\n]/.test(v) ? `"${v.replace(/"/g, '""')}"` : v);
    const rows = this.settings.book.map((b) => [b.name, 'station', b.call, '', '', '', b.note, b.service].map(q).join(','));
    return ['name,kind,call,ri,ale,members,note,service', ...rows].join('\n') + '\n';
  }

  /**
   * book_import {csv, source} (18d33ed): a header row; the columns name, kind, call, ri, ale,
   * members, note and service (`world` read as it, for one release) are taken, others listed in
   * dropped_columns; `service` in the call is the default for rows that name none; a row that doesn't check
   * out is listed in errors with its line number. Plain comma CSV only (the stub's own reader).
   */
  bookImport(csv: string, service = ''): CoreReply {
    const lines = csv.replace(/\r/g, '').split('\n').filter((l) => l.trim() !== '');
    if (!lines.length) return { ok: false, error: 'csv: empty' };
    const head = lines[0].split(',').map((h) => h.trim().toLowerCase());
    const KNOWN = ['name', 'kind', 'call', 'ri', 'ale', 'members', 'note', 'service', 'world'];
    if (!head.includes('name')) return { ok: false, error: 'csv: the header row has no name column' };
    const errors: { line: number; error: string }[] = [];
    let imported = 0;
    lines.slice(1).forEach((l, i) => {
      const cells = l.split(',');
      const v = (k: string) => (cells[head.indexOf(k)] ?? '').trim();
      const r = this.settings.handle({ cmd: 'book_put', name: v('name'), call: v('call') || v('name'), note: v('note'), service: v('service') || v('world') || service });
      if (r && r.ok) imported++;
      else errors.push({ line: i + 2, error: String(r?.error ?? 'refused') });
    });
    return { ok: true, imported, errors, dropped_columns: head.filter((h) => !KNOWN.includes(h)) };
  }

  /** Message ids the rules have routed (a real re-run routes each once). */
  routedIds = new Set<string>();
  /** bbs_set requests failed with this error, once each (tests: a refusal from the core). */
  bbsSetFails: string[] = [];

  private autoSendWhyNot(): string {
    if (!this.bbs.machine_mode) return 'machine mode is off';
    if (this.emcon) return 'EMCON is on';
    return '';
  }

  private bbsGet(): CoreReply {
    const zee = this.bbs.zee_max_bytes || Math.max(256, Math.min(8192, Math.floor((this.bbs.data_rate_bps * this.bbs.duty_s) / 8)));
    const why = this.autoSendWhyNot();
    return {
      ok: true, ...this.bbs, suffix: '-CM', machine_call: `${this.station}-CM`, zee_limit: zee,
      duplicates: 'an exact copy, or the same message id with the same sender and recipients (a re-file with a new FL2 is not a duplicate)',
      auto_sent_last_hour: 0, version: 'PNA MESSAGE CORE BBS 1', auto_send: why === '', auto_send_why_not: why,
    };
  }

  private bbsSet(req: CoreRequest): CoreReply {
    const fail = this.bbsSetFails.shift();
    if (fail) return { ok: false, error: fail };
    const next = { ...this.bbs } as Record<string, unknown>;
    const bool = (k: string, v: unknown) => {
      const t = String(v);
      if (['Y', 'true', 'yes', '1'].includes(t)) return true;
      if (['N', 'false', 'no', '0'].includes(t)) return false;
      throw new Error(`${k} must be true or false`);
    };
    const num = (k: string, v: unknown, lo: number, hi: number) => {
      const n = Number(v);
      if (!/^\d+$/.test(String(v)) || n < lo || n > hi) throw new Error(`${k} must be ${lo} to ${hi}`);
      return n;
    };
    try {
      for (const [k, v] of Object.entries(req)) {
        if (k === 'cmd') continue;
        switch (k) {
          case 'machine_mode': case 'commands_ct_only': case 'accept_malformed': case 'zee_multi': case 'routing':
            next[k] = bool(k, v);
            break;
          case 'remote_sync':
            bool(k, v);
            break; // refused either way for now: stays false
          case 'accept':
            if (!['calls', 'calls_ris', 'all'].includes(String(v))) throw new Error('accept must be calls, calls_ris or all');
            next[k] = String(v);
            break;
          case 'ack':
            if (!['auto', 'off'].includes(String(v))) throw new Error('ack must be auto or off');
            next[k] = String(v);
            break;
          case 'ack_to':
            if (String(v).toUpperCase() === 'ALL') throw new Error("ack_to can't be ALL: give one station, or leave it empty to answer the sender");
            next[k] = String(v).toUpperCase();
            break;
          case 'broadcast_ri':
            next[k] = String(v).toUpperCase();
            break;
          case 'ack_delay_ms': next[k] = num(k, v, 0, 600000); break;
          // The core's ranges (bbs.cpp:351-370 at 76390b1; see screens/bbs/fields.ts).
          case 'max_errors': next[k] = num(k, v, 0, 100); break;
          case 'zee_max_bytes': {
            const n = num(k, v, 0, 8192);
            if (n !== 0 && n < 256) throw new Error('zee_max_bytes must be 0 (worked out) or 256 to 8192');
            next[k] = n;
            break;
          }
          case 'data_rate_bps': next[k] = num(k, v, 50, 9600); break;
          case 'duty_s': next[k] = num(k, v, 5, 3600); break;
          case 'purge_days': next[k] = num(k, v, 1, 3650); break;
          case 'auto_mark_days': next[k] = num(k, v, 0, 3650); break;
          case 'auto_per_hour': next[k] = num(k, v, 0, 120); break;
          default:
            throw new Error(`unknown setting ${k}`);
        }
      }
    } catch (e) {
      return { ok: false, error: (e as Error).message };
    }
    this.bbs = next as typeof this.bbs;
    return this.bbsGet();
  }

  private routeSet(req: CoreRequest): CoreReply {
    const s = (k: string) => (req[k] === undefined ? undefined : String(req[k]));
    const id = s('id') === undefined ? null : Number(s('id'));
    const old = id === null ? null : this.rules.find((r) => r.id === id);
    if (id !== null && !old) return { ok: false, error: `no rule ${s('id')}` };
    const ale = s('ale') !== undefined ? s('ale')!.split(',').map((x) => x.trim().toUpperCase()).filter(Boolean) : old?.ale ?? [];
    if (!ale.length) return { ok: false, error: 'give at least one ALE address, in the order to call them' };
    // A rule's service is stored and is its guard (the core's src/bbs.cpp set_rule; docs/api.md,
    // "Services"): a rule that names no service is refused, never kept as any default; so is a service no
    // table defines, and an ALE address whose book entry is of another service (a crossing). A
    // change keeps the service of the rule it changes when it names none.
    const named = this.requestService(req);
    if ('error' in named) return { ok: false, error: named.error };
    const service = named.service || old?.service || '';
    if (!service) return { ok: false, error: 'refused: a routing rule needs its service' };
    if (!this.services().some((x) => x.service === service)) return { ok: false, error: `refused: ${noTable(service)}` };
    for (const a of ale) {
      const rt = this.route(service, a, false);
      if (!rt.ok) return { ok: false, error: `${rt.refusal} (ALE address ${a})` };
    }
    const key = s('key') !== undefined ? s('key')!.toUpperCase() : old?.key ?? '';
    if (key && !['PRAC1', 'PRACTICE-NET'].includes(key)) return { ok: false, error: `no key ${key} to send with on this station (our cipher's keys only: keys_list)` };
    const sched = s('sched') !== undefined ? s('sched')!.toUpperCase() : old?.sched ?? '';
    if (sched && !/^([01]\d|2[0-3])[0-5]\dZ$/.test(sched)) return { ok: false, error: 'sched: empty or HHMMZ' };
    const match = (s('match') ?? old?.match ?? '').toUpperCase();
    const route = s('route') ?? old?.route ?? '';
    if (!match || !route) return { ok: false, error: 'give match and route' };
    const yes = (v: string | undefined, d: boolean) => (v === undefined ? d : ['Y', 'true'].includes(v));
    const rule = {
      id: old?.id ?? this.nextRule++, match, route, ale, key, sched,
      compress: yes(s('compress'), old?.compress ?? false), mark_processed: yes(s('mark_processed'), old?.mark_processed ?? true), service,
    };
    this.rules = old ? this.rules.map((r) => (r.id === rule.id ? rule : r)) : [...this.rules, rule];
    return { ok: true, id: rule.id };
  }

  private routeRerun(req: CoreRequest): CoreReply {
    const dry = String(req.dry_run ?? 'true') !== 'false';
    const hit = (to: string) => this.rules.some((r) => (r.match.endsWith('*') ? to.startsWith(r.match.slice(0, -1)) : to === r.match));
    const items = this.inbox.filter((m) => !m.processed && !m.discarded && !this.routedIds.has(m.id) && hit(m.to)).map((m) => ({ id: m.id, to: m.to }));
    if (!dry) {
      for (const it of items) {
        this.routedIds.add(it.id);
        const rule = this.rules.find((r) => (r.match.endsWith('*') ? it.to.startsWith(r.match.slice(0, -1)) : it.to === r.match));
        this.routed.push({ msg_id: it.id, rule: rule?.id ?? 0, state: 'queued', out_id: '', due: 0, ale_pos: 0, processed: true, why: '' });
      }
    }
    return { ok: true, dry_run: dry, count: items.length, auto_send_why_not: this.autoSendWhyNot(), items };
  }

  /** Old messages purge would delete: the stub calls every processed or discarded in-box row old enough. */
  private purge(req: CoreRequest): CoreReply {
    const dry = String(req.dry_run ?? 'Y') !== 'N';
    const days = req.days === undefined ? this.bbs.purge_days : Number(req.days);
    if (!Number.isInteger(days) || days < 1 || days > 3650) return { ok: false, error: 'days must be 1 to 3650' };
    const old = this.inbox.filter((m) => m.processed || m.discarded);
    const items = old.map((m) => ({ id: m.id, direction: 'in', state: m.state, age_days: days + 1 }));
    if (!dry) this.inbox = this.inbox.filter((m) => !old.includes(m));
    const kept = { pending: this.inbox.filter((m) => !m.processed && !m.discarded).length, owed_qsl: 0, routing_due: 0, on_qru: 0, part_resend: 0 };
    return { ok: true, dry_run: dry, days, count: items.length, in: items.length, out: 0, purged: dry ? 0 : items.length, kept, items: items.slice(0, Number(req.limit ?? 200)) };
  }

  /** setup_station: refused once a call is set; the stub takes only made-up AAM49x calls. */
  private setupStation(call: string): CoreReply {
    if (!this.setupNeeded) return { ok: false, error: 'this station already has a call' };
    if (!/^AAM49\d$/.test(call)) return { ok: false, error: `"${call}" isn't a call this stub takes: use a made-up AAM49x call` };
    this.station = call;
    this.setupNeeded = false;
    const next = `Station ${call} is starting. Read your fingerprint to your keymaster by voice, and send your card (card_send).`;
    return { ok: true, call, keys_made: true, fingerprint: 'PRAC TICE FING ERPR', card: `PNA STATION CARD 1\nSTATION ${call}\nEND\n`, next };
  }

  /** GENADMIN_SIMPLE as the real core gives it (keys, kinds, required, defaults). */
  formFields() {
    const me = this.station;
    return [
      { key: 'prec', label: 'Precedence', kind: 'prec', required: true, default: 'R', hint: 'How urgent it is: R ROUTINE, P PRIORITY, O IMMEDIATE, Z FLASH.', example: 'R', choices: ['R', 'P', 'O', 'Z'] },
      { key: 'routing', label: 'Addressees (heading line)', kind: 'stations', required: true, default: '', hint: 'The call signs this goes to, separated by spaces.', example: 'AAM492' },
      { key: 'originator', label: 'Your call sign (after DE)', kind: 'call', required: true, default: me, hint: 'Your own call sign.', example: 'AAM491' },
      { key: 'from', label: 'From (FM line)', kind: 'address', required: true, default: `${ORIGINATOR} ${me}`, hint: 'Who the message is from.', example: `${ORIGINATOR} AAM491` },
      { key: 'to', label: 'To (TO lines)', kind: 'addresses', required: true, default: '', hint: 'Who the message is for, one per line.', example: 'AAM492' },
      { key: 'info', label: 'Info copies (INFO lines)', kind: 'addresses', required: false, default: '', hint: 'Anyone who gets a copy for information.', example: 'AAM493' },
      { key: 'channel', label: 'Channel letters', kind: 'text', required: false, default: '', hint: 'Three letters after VZCZC; most traffic leaves it empty.', example: 'MMM' },
      { key: 'to_station', label: 'Station to send to over the air', kind: 'call', required: false, default: '', hint: 'Empty: the first addressee.', example: 'AAM492' },
      { key: 'wrap', label: 'Break lines at 69 characters', kind: 'yn', required: false, default: 'N', hint: 'N sends each line as written.', example: 'N' },
      { key: 'exer', label: 'Exercise name', kind: 'text', required: false, default: '', hint: 'The exercise this belongs to, if any.', example: 'PRACTICE' },
      { key: 'msgid_from', label: 'Originator in the MSGID line', kind: 'text', required: true, default: `${ORIGINATOR} ${me}`, hint: 'Who the MSGID names.', example: `${ORIGINATOR} AAM491` },
      { key: 'subj', label: 'Subject', kind: 'text', required: true, default: '', hint: 'What the message is about, in a few words.', example: 'NET CHECK-IN' },
      { key: 'remarks', label: 'Remarks', kind: 'lines', required: true, default: '', hint: 'What you want to say. Each line goes as you write it.', example: 'ALL WELL HERE' },
    ];
  }

  /** FREE_FORM as the real core gives it: no subject field. */
  freeFormFields() {
    const keep = ['prec', 'routing', 'originator', 'from', 'to', 'info', 'channel', 'to_station', 'wrap'];
    return [
      ...this.formFields().filter((f) => keep.includes(f.key)),
      { key: 'text', label: 'Text', kind: 'lines', required: true, default: '', hint: 'The message itself.', example: 'ALL WELL HERE' },
    ];
  }

  /**
   * COMSPOT as the real core gives it (compose.cpp comspot): the envelope, then the event and its
   * place. Area and the remarks are required with no default; Text fills the remarks, and COMPOSE
   * asks the area. Every value here is made up.
   */
  comspotFields() {
    const keep = ['prec', 'routing', 'originator', 'from', 'to', 'info', 'channel', 'to_station', 'wrap', 'exer', 'msgid_from'];
    return [
      ...this.formFields().filter((f) => keep.includes(f.key)),
      { key: 'event', label: 'Event', kind: 'choice', required: true, default: 'ACTIVATION', hint: 'What kind of event this reports.', example: 'ACTIVATION', choices: ['ACTIVATION', 'OTHER'] },
      { key: 'start', label: 'Started', kind: 'dtg', required: true, default: '291200Z', hint: 'When it started or starts, as DDHHMMZ.', example: '291200Z' },
      { key: 'end', label: 'Ended', kind: 'dtg_or_dash', required: false, default: '-', hint: 'When it ended or ends, as DDHHMMZ, or - if open.', example: '291230Z' },
      { key: 'net', label: 'Net or event name', kind: 'text', required: false, default: '-', hint: 'The net or event. - if none.', example: 'PRACTICE NET' },
      { key: 'area', label: 'Area', kind: 'text', required: true, default: '', hint: 'Where: your region or area.', example: 'PRACTICE AREA' },
      { key: 'country', label: 'Country', kind: 'text', required: true, default: 'US', hint: 'Two-letter country code.', example: 'US' },
      { key: 'grid', label: 'Map grid', kind: 'text', required: false, default: '-', hint: 'A map grid square if your instructions ask for one, else -.', example: '-' },
      { key: 'remarks', label: 'Plan or remarks', kind: 'lines', required: true, default: '', hint: 'What you plan or report, one line each. Name channels by their designators.', example: 'PRAC-A AT 1201Z' },
    ];
  }

  /**
   * PLAIN as the real core gives it (compose.cpp, Env::Plain): the station it goes to and the text,
   * with no precedence, no subject and no line breaking.
   */
  plainFields() {
    return [
      { key: 'to_station', label: 'Station to send to over the air', kind: 'call', required: true, default: '', hint: 'The station this goes to: its call, a name in the station book, or ALL for every station listening.', example: 'PRAC-TWO' },
      { key: 'text', label: 'Text', kind: 'lines', required: true, default: '', hint: 'What you want to send, as it should arrive.', example: 'ALL WELL HERE' },
    ];
  }

  private templateFields(t: string) {
    return t === 'GENADMIN_SIMPLE' ? this.formFields() : t === 'FREE_FORM' ? this.freeFormFields() : t === 'PLAIN' ? this.plainFields() : t === 'COMSPOT' ? this.comspotFields() : null;
  }

  /**
   * services_list's services (the core's docs/api.md, "Services"): one entry per practice table
   * (stub-services.json), with what the station makes of it now: worked (the table's and the
   * operator's on/off together), keys, listen_only, its identity file's calls and error.
   */
  services() {
    return TABLES.map((t) => {
      const worked = t.can_turn_on && this.radio.worked.has(t.service);
      const id = t.identity ? this.identityOf(t.service) : null;
      const addresses = id ? (id.addresses as string[]) : [...this.radio.own];
      const listenOnly = t.listen_only_without_call && addresses.length === 0;
      const { practice: _p, ...cols } = t;
      // Core ee0b898 (ROADMAP 2026-11-29 22:28Z): a service's formats are computed, every procedure,
      // and a format enciphered by definition (codress) only where the table's cipher lock allows it.
      const formats = PROCS.map((p) => p.id).filter((id) => id !== 'ACP127_CODRESS' || t.formats.includes(id));
      return {
        ...cols, formats, worked, keys: worked && t.transmit && !listenOnly, listen_only: listenOnly,
        identity_found: id ? id.file_found === true : false, addresses, own_error: id ? id.own_error : null,
      };
    });
  }

  /** compose_check / compose_send as the real core answers them. */
  private check(req: CoreRequest, send: boolean): CoreReply {
    const t = String(req.template ?? '');
    const fields = this.templateFields(t);
    // `service` is the message's own, never a field of the form; `world` is read as it for one release.
    const named = this.requestService(req);
    if ('error' in named) return { ok: false, error: named.error };
    // The procedure the request names, else the template's usual one (compose.cpp pick).
    const pk = fields ? pickProc(t, req.procedure) : { error: `There is no template called "${t}".` };
    if (!fields || 'error' in pk) {
      const issues = [{ field: '', level: 'error', text: 'error' in pk ? pk.error : '', fix: 'Pick a template and a procedure from the lists.', example: '' }];
      return send ? { ok: false, error: 'the message has errors to fix first', ready: false, issues } : { ok: true, ready: false, procedure: '', issues };
    }
    const proc = pk.proc;
    const v = (k: string) => String(req[k] ?? fields.find((f) => f.key === k)?.default ?? '').trim();
    const issues: { field: string; level: string; text: string; fix: string; example: string }[] = [];
    for (const f of fields) {
      const val = v(f.key);
      if (f.required && !val) issues.push({ field: f.key, level: 'error', text: `${f.label} is empty.`, fix: f.hint, example: f.example });
      else if ((f.kind === 'stations' || f.kind === 'call') && val && val !== val.toUpperCase()) {
        issues.push({ field: f.key, level: 'error', text: `${f.label} must be in capitals.`, fix: 'Write them in capital letters.', example: val.toUpperCase() });
      } else if ((f.kind === 'stations' || f.kind === 'call') && val) {
        // The core's rules (core/addresses.ts): a heading's routing line takes station addresses
        // or RIs; a call field, a station address.
        const bad = f.kind === 'stations' ? stationOrRiList(val, f.label) : stationProblem(val, f.label) ?? [];
        if (typeof bad === 'string') issues.push({ field: f.key, level: 'error', text: `${bad}.`, fix: f.kind === 'stations' ? 'Station addresses (1 to 16 of A-Z, 0-9 and -) or RIs (3 to 12, with a letter).' : 'A station address: 1 to 16 of A-Z, 0-9 and -.', example: f.example });
      }
    }
    const ready = issues.length === 0;
    const to = v('to_station') || v('routing').split(/\s+/)[0] || '';
    if (!send) {
      return ready
        ? { ok: true, ready, procedure: proc, issues, preview: t === 'PLAIN' ? v('text') : proc === 'ACP127_PLAINDRESS' ? `VZCZC\r\r\n${v('prec')}${v('prec')} ${v('routing')}\r\r\nDE ${this.station}\r\r\nZNR UUUUU\r\r\nNNNN` : `VZCZC\r\r\n${v('prec')}${v('prec')} ${v('routing')} DE ${this.station}\r\r\nNNNN`, to_station: to, prec: v('prec'), to_targets: [to] }
        : { ok: true, ready, procedure: proc, issues };
    }
    if (!ready) return { ok: false, error: 'the message has errors to fix first', ready: false, issues };
    // The route function (api_server.cpp compose_send): the message's service, or the refusal. Then
    // the format: a service offers only the formats its table lists.
    const rt = this.route(named.service, to);
    if (!rt.ok) return { ok: false, error: rt.refusal };
    // Core ee0b898 no longer gates on a table's formats (ROADMAP 2026-11-29 22:28Z): any format goes in any service.
    const row = this.outRow(to, v('prec') || 'R', v('subj') || 'FREE FORM', v('remarks') || v('text'), 'queued', rt.service);
    return { ok: true, id: row.id, ids: [row.id], to_targets: [to], procedure: proc, message: row.body };
  }
}

/** The stub as a Transport: async replies, and a link that tests can take down. */
export class StubTransport implements Transport {
  private listeners = new Set<(s: LinkState) => void>();
  private _state: LinkState = 'up';
  /**
   * When true the core still acts on each request but its reply never arrives: the request
   * times out after `muteMs` (default: the request's own timeout), as a reply lost on the
   * wire would.
   */
  muteReplies = false;
  muteMs: number | null = null;
  /** With muteReplies: withhold only these calls' replies (all calls when empty). */
  muteCmds: string[] = [];

  constructor(readonly core: StubCore = new StubCore(), public latencyMs = 5) {}

  get state(): LinkState {
    return this._state;
  }

  /** Requests sent and not yet answered: a dropped link fails them all at once. */
  private pending = new Set<(r: CoreReply) => void>();

  /**
   * Take the stub link down (true) or bring it back (false). Going down fails every pending
   * request at once with delivery 'unknown', as WsTransport's onclose does, and the core
   * never acts on them: the stub can't succeed where the real core can't.
   */
  setDown(down: boolean): void {
    const s: LinkState = down ? 'down' : 'up';
    if (s === this._state) return;
    this._state = s;
    if (down) {
      // The core drops every y dialog held on the connection that closed (api.md 270063f).
      this.core.connectionClosed();
      const lost = [...this.pending];
      this.pending.clear();
      for (const fail of lost) fail({ ok: false, error: 'core down: connection lost', delivery: 'unknown' });
    }
    for (const l of this.listeners) l(s);
  }

  onState(listener: (s: LinkState) => void): () => void {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  }

  request(req: CoreRequest, timeoutMs: number = REQUEST_TIMEOUT_MS): Promise<CoreReply> {
    if (this._state !== 'up') return Promise.resolve({ ok: false, error: 'core down: not connected', delivery: 'not-sent' });
    const latency = this.latencyMs;
    return new Promise((resolve) => {
      let settled = false;
      const settle = (r: CoreReply) => {
        if (settled) return;
        settled = true;
        this.pending.delete(settle);
        resolve(r);
      };
      this.pending.add(settle);
      setTimeout(() => {
        if (settled) return; // the link dropped first: the core never saw it
        const go = (reply: CoreReply) => {
          if (this.muteReplies && (this.muteCmds.length === 0 || this.muteCmds.includes(req.cmd))) {
            const wait = Math.max(0, (this.muteMs ?? timeoutMs) - latency);
            setTimeout(() => settle({ ok: false, error: 'no reply from the core', delivery: 'unknown' }), wait);
          } else {
            settle(reply);
          }
        };
        // A tuner call the test forwards to the real simulator is awaited; the rest answer at once.
        if (this.core.tunerForward && (req.cmd === 'status' || req.cmd.startsWith('tuner_'))) {
          void this.core.handleAsync(req).then(go, (e: unknown) => go({ ok: false, error: `tuner: ${String(e)}` }));
        } else {
          const reply = this.core.handle(req);
          // A step that keys is answered when its key ends (core dbbece9: on its own thread, matched
          // by rid); every other call is answered meanwhile, each on its own timer.
          const key = req.cmd === 'step_confirm' ? this.core.steps.takeKey() : null;
          if (key) setTimeout(() => { key.end(); go(reply); }, key.ms);
          else go(reply);
        }
      }, latency);
    });
  }

  close(): void {}
}
