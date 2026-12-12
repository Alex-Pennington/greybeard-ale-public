// One typed function per core call named in gale-term-mm-bbs-screens.md v1.2 and
// gale-term-calls.md (spec gale-web-screens.md section 5), plus the compose, outbox and
// training calls gale-term already uses. Same names, same fields. Values go as the line API
// takes them: yes/no as "Y"/"N" (gale-term-calls.md, "How to call").

import type { CoreReply, CoreRequest, Status, Transport } from './types';
import type { ContractCommand } from './core-api.gen';
import type { AutoMode } from './services';
import { clash, expectedStore, UNSTAMPED } from './expect';
import { noYes, writeOpen, yesOpen } from './yes';
// calls.ts imports this module too; its lists are read only when a request is made, never while
// the modules load, so the cycle is safe.
import * as calls from './calls';

type Fields = Record<string, string | number | boolean | undefined>;

export function encode(cmd: string, fields: Fields = {}): CoreRequest {
  const req: CoreRequest = { cmd };
  for (const [k, v] of Object.entries(fields)) {
    if (v === undefined) continue;
    req[k] = typeof v === 'boolean' ? (v ? 'Y' : 'N') : v;
  }
  return req;
}

/** The core waits up to help-timeout-s (330 s by default) for the help runner (docs/api.md, help_ask): wait a little longer. */
export const HELP_ASK_TIMEOUT_MS = 340_000;

/** Every call gale-web may make. A name not here is never sent; a name the core's contract (core-api.json) lacks does not compile. */
export const CORE_CALLS = [
  'setup_status', 'setup_station',
  'status', 'training', 'training_status', 'emcon',
  'guide_help', 'guide_get', 'guide_list', 'guide_start', 'guide_page_get', 'guide_page_put', 'guide_page_reset', 'help_ask',
  'list', 'pending', 'mark', 'mark_all', 'get', 'qsl', 'export', 'retransmit', 'tag', 'correct',
  'search', 'log', 'activity_counters', 'report',
  'bbs_get', 'bbs_set', 'purge', 'guard_list', 'guard_set', 'alias_list', 'alias_set', 'alias_del',
  'route_list', 'route_set', 'route_del', 'route_move', 'route_rerun', 'keys_list',
  'parts_queue', 'parts_queue_send', 'parts_queue_drop', 'parts_list',
  'queue', 'hold', 'release', 'cancel', 'requeue',
  'compose_templates', 'compose_form', 'compose_check', 'compose_send', 'send_voice',
  'form_get', 'form_check', 'form_submit',
  'station_card',
  // TUNER (W3): the LDG AT-200PC, through the core, docs/ldg-tuner.md section 5.3's names.
  'tuner_status', 'tuner_recall', 'tuner_bypass', 'tuner_antenna', 'tuner_set', 'tuner_tune', 'tuner_store',
  // The radio side (appliance-core 80f5721 docs/api.md, "The radio side"): the scanner, the
  // calls heard, the stations heard, station health and the recordings list.
  'scanner_status', 'scanner_hold', 'scanner_release', 'scanner_record',
  'word_feed', 'heard_stations', 'station_health', 'captures_list',
  // 80f5721: MSG-REPORTS e, and a reply filled in for MSG-COMPOSE.
  'report_export', 'reply_draft',
  // gale-term parity (appliance-core 0fb6c5b, docs/api.md "Forms", "Other stations' cards",
  // "Choosing keymasters", "This station's keys"): the forms list and editor, the form templates,
  // and the keymaster choice.
  'form_list', 'form_template_get', 'form_template_put', 'form_template_reset',
  'keymaster_list', 'keymaster_accept', 'keymaster_refuse', 'cards_list', 'card_check', 'rally_status',
  // CAPTURES playback: a core ask, served by the stub only (README, "Captures playback"). A core
  // without it answers "unknown cmd"; 0fb6c5b's captures_list gives no id, so gale-web never asks.
  'capture_audio', 'voice_audio',
  // The modem receive side (station design v0.2, phase 1; core asks 18 and 19 on
  // the core repo's issue 3): the RX event log and the two receivers' state. Not in the core
  // yet: a core without them answers "unknown cmd", and the screens say "not available".
  'rx_log', 'receivers_status',
  // The sound card of each radio and its levels (issues #122, #123; the core's docs/api.md "audio_status, audio_set").
  'audio_status', 'audio_set',
  // Station settings control (the design of 2026-11-26): the core's own calls, in its shapes at
  // appliance-core 18d33ed (docs/api.md). A core without one answers
  // "unknown cmd", and the screen says "not available".
  'settings_list', 'settings_set',
  'sched_list', 'sched_put', 'sched_remove',
  'channels_list', 'channel_put', 'channel_remove',
  // CHANNELS without a terminal (stage 3; greybeard-ale docs/station-controller.md, "The view and
  // the reload"): the core asks the station controller to read the channel table of record again
  // and loads its labels. A core without it answers "unknown cmd".
  'channels_reload',
  'book_list', 'book_put', 'book_remove',
  'key_import', 'key_open', 'key_zeroize',
  // Station design v1.9 (Alex, 2026-11-26: "Only host plumbing"): the cipher slot is operator,
  // behind a typed confirm (the core's existing calls); identity_set sets a service's own calls
  // (its table's identity file).
  'cipher_status', 'cipher_install', 'cipher_remove', 'identity_set',
  // The core's own (appliance-core 6397d05, docs/api.md): asks 33-36.
  'identity_get', 'settings_reset', 'keying_settings',
  // Services (station design v1.9, section 7). channels_list (listed above) also names each
  // channel's service for the names check (confirm/other-names.ts). scanner_trim: the core
  // forwards it to the scanner's control socket as `trim on|off`; status gains trim_active.
  'scanner_trim',
  // appliance-core 18d33ed: the open net's record (channel, sitting_end), and the station book's
  // CSV export and import, each with a service column.
  'net_status', 'net_list', 'net_open', 'net_checkin', 'net_checkout', 'net_close', 'net_callup', 'sched_open',
  'book_export', 'book_import',
  'duty_status', 'duty_on', 'duty_off', 'log_add', 'station_log',
  'report_monthly',
  'link_format', 'send_chat',
  // gale-key's send contract (the coordinator, 2026-11-26): the core asks gale-key and holds the
  // token, which never reaches the browser. Stubbed until appliance-core
  // feat/appliance-core-gale-key lands. Only confirm/controller.ts makes them.
  'key_prepare', 'key_confirm', 'key_cancel',
  // A standing mode's y dialog (machine, routing, auto_qsl), then key_confirm (core 270063f).
  'standing_prepare', 'standing_off',
  // The station's steps (the core's docs/api.md, "Steps", core d158496; greybeard-ale
  // docs/gale-tx.md, "The steps on the screen"): steps reads; step_prepare, step_confirm (after the
  // y, with the typed answer) and step_cancel are made by confirm/controller.ts alone.
  'steps', 'step_prepare', 'step_confirm', 'step_cancel',
  // The round-trip test (ROADMAP 4.1 rule 9; Core asks): roundtrip_status reads the harness's summaries
  // and the unit's state; roundtrip_start, after the y, starts gale-roundtrip.service (it keys both radios).
  'roundtrip_status', 'roundtrip_start',
  // The operator's ALE call (the core's docs/api.md, "ALE calls"; link control, 141B D.4.2.8.1):
  // ale_calls reads; ale_call_prepare, ale_call_confirm (after the y) and ale_call_cancel are made by
  // confirm/controller.ts alone; ale_call_release (BOOK r, after its y) ends the link with a TWAS.
  'ale_calls', 'ale_call_prepare', 'ale_call_confirm', 'ale_call_cancel', 'ale_call_release',
  // Services (the core's docs/api.md, "Services"; greybeard-ale roadmap #18): the service tables'
  // columns that carry no frequency. The kiosk shows the list and never edits it.
  'services_list',
] as const satisfies readonly ContractCommand[];

export type CoreCall = (typeof CORE_CALLS)[number];
export type TunerCall = Extract<CoreCall, `tuner_${string}`>;

/**
 * ale_call_prepare's request (the core's docs/api.md, "ale_call_prepare"). channel: the operator's pick
 * of one of the service's channels; left out, the controller's send channel. lqa_poll: an individual LQA
 * poll; lqa_select: the controller picks the channel by LQA. Each only when ale_calls.ale advertises it;
 * lqa_select and channel are not sent together.
 */
export type AleCallPrepare = { service: string; to: string; channel?: string; follow_on?: 'data' | 'voice'; lqa_poll?: boolean; lqa_select?: boolean };

/** docs/ldg-tuner.md 5.6: a client waits at least 30 s; gale-term waits 35. */
export const TUNER_TIMEOUT_MS = 35_000;

/**
 * The steps' waits (the core's docs/api.md, "Steps"): steps 5 s; a prepare 45 s (the controller may
 * claim and tune the radio first); a step's act 45 s, or 160 s for one that keys (bench,
 * first_on_air), which is answered when its key ends (the core waits 160 s for it).
 */
export const STEPS_TIMEOUT_MS = 5_000;
export const STEP_PREPARE_TIMEOUT_MS = 45_000;
export const STEP_TIMEOUT_MS = 45_000;
export const STEP_KEY_TIMEOUT_MS = 160_000;
/** The steps that key the radio. */
export const KEYING_STEPS: readonly string[] = ['bench', 'first_on_air'];
/**
 * The ALE call's waits (the core's docs/api.md, "ALE calls"): ale_calls and the prepare read the
 * controller's status (5 s); the confirm and the release wait on its claim or release (15 s).
 */
export const ALE_READ_TIMEOUT_MS = 10_000;
export const ALE_ACT_TIMEOUT_MS = 20_000;

/**
 * The store stamp (core/expect.ts): a change-making call sent inside confirm/store.ts sentFor
 * carries `expect_store`, so the core refuses it if the other store is in force. `training`
 * itself is never held to a store by the core and is not stamped. Reads are never stamped, and
 * neither is a change the core refuses with the field in it (core/expect.ts UNSTAMPED).
 * Two stores expected at once: the change is refused here and nothing is sent.
 */
function changes(req: CoreRequest): boolean {
  if (req.cmd === 'training') return false;
  if (Object.hasOwn(UNSTAMPED, req.cmd)) return false;
  if ((calls.CHANGING as readonly string[]).includes(req.cmd)) return true;
  // Conditional changes such as get with read or link_format with format.
  const f = (calls.READ_ONLY_UNLESS as Record<string, string>)[req.cmd];
  return f !== undefined && req[f] !== undefined && req[f] !== 'N' && req[f] !== false;
}

export function stamped(req: CoreRequest): CoreRequest | CoreReply {
  if (!changes(req)) return req;
  const want = expectedStore();
  if (want === null) return req;
  if (want === 'clash') return { ok: false, error: clash(), store_mismatch: true, delivery: 'not-sent' };
  return { ...req, expect_store: want };
}

const isRequest = (x: CoreRequest | CoreReply): x is CoreRequest => typeof (x as CoreRequest).cmd === 'string';

/** A field's value is on: anything but missing, N, false, or "false". */
const on = (v: unknown) => v !== undefined && v !== null && v !== 'N' && v !== false && v !== 'false' && v !== '';

/**
 * A request that sends: queues traffic for the air, keys, turns an automatic sender on, or runs a
 * form (which may queue traffic). calls.ts lists: TRAFFIC; TRAFFIC_WHEN (qsl with send);
 * TRAFFIC_UNLESS_TRUE (route_rerun not a dry run); PROTECTED_WHEN (bbs_set turning machine mode or
 * routing on); bbs_set turning auto-QSL on (ack auto); form_submit.
 */
export function isSend(req: CoreRequest): boolean {
  if ((calls.TRAFFIC as readonly string[]).includes(req.cmd)) return true;
  if (req.cmd === 'form_submit') return true;
  const when = (calls.TRAFFIC_WHEN as Record<string, string>)[req.cmd];
  if (when !== undefined && on(req[when])) return true;
  const unless = (calls.TRAFFIC_UNLESS_TRUE as Record<string, string>)[req.cmd];
  if (unless !== undefined && req[unless] !== 'true' && req[unless] !== true && req[unless] !== 'Y') return true;
  const prot = (calls.PROTECTED_WHEN as Record<string, readonly string[]>)[req.cmd];
  if (prot !== undefined && prot.some((f) => on(req[f]))) return true;
  // Auto-QSL turned on (bbs_set ack auto) sends receipts by itself: a mode, held to the y as well.
  if (req.cmd === 'bbs_set' && req.ack === 'auto') return true;
  // gale-key's confirm keys the radio (or grants a standing mode): only after the y.
  if (req.cmd === 'key_confirm') return true;
  // A step's act writes a root-held approval or keys the radio: only after the y.
  if (req.cmd === 'step_confirm') return true;
  // An ALE call keys the radio (the call), and ending it keys the TWAS: only after the y.
  if (req.cmd === 'ale_call_confirm' || req.cmd === 'ale_call_release') return true;
  // Review should-fix 4: settings_set can put traffic on the air (calls.ts TRAFFIC_UNLESS_SAID),
  // and only the core's row knows its gate, so every settings_set is held to the y. Every one is
  // asked anyway (SETTINGS_CHANGES: none is direct). settings_reset puts a row back to the config's
  // or the default value, so the same holds for it.
  return req.cmd === 'settings_set' || req.cmd === 'settings_reset';
}

/**
 * THE ONE PLACE the operator's keyboard y is enforced for a send (core/yes.ts): a request that
 * sends goes to the core only while an act after a keyboard y runs (Confirmer.yes withYes).
 * Without one it is refused here, and nothing reaches the core.
 */
export function sendGate(req: CoreRequest): CoreReply | null {
  if (!isSend(req) || yesOpen()) return null;
  // A burst send's write, before its question, with a core that has gale-key's calls: it writes
  // and keys nothing (core/yes.ts withWrite). Nothing else passes there.
  if (writeOpen() && isWrite(req)) return null;
  return { ok: false, error: noYes(), no_yes: true, delivery: 'not-sent' };
}

/** A request that writes a burst for gale-key and keys nothing by itself (with a core that has the key calls). */
export function isWrite(req: CoreRequest): boolean {
  if (['compose_send', 'send_voice', 'net_callup', 'send_chat', 'retransmit', 'release', 'requeue', 'parts_queue_send', 'form_submit'].includes(req.cmd)) return true;
  return req.cmd === 'qsl' && on(req.send);
}

/** How long a call the core said it lacks is not asked again (as rxlog/poll.ts RX_BACKOFF_MS). */
export const MISSING_MS = 60_000;

export function makeApi(t: Transport) {
  const send = (req: CoreRequest, timeoutMs?: number): Promise<CoreReply> => {
    const refused = sendGate(req);
    if (refused) return Promise.resolve(refused);
    const s = stamped(req);
    return isRequest(s) ? t.request(s, timeoutMs) : Promise.resolve(s);
  };
  const call = (cmd: CoreCall, fields?: Fields, timeoutMs?: number): Promise<CoreReply> =>
    send(encode(cmd, fields), timeoutMs);
  // The core takes one flat JSON object and reads each tuner argument at the top level
  // (src/tuner.cpp, req["port"]); it nests them under `args` only when it forwards to the daemon.
  // A request with `args: {...}` is refused, "request must be one flat JSON object" (walk defect 9).
  // Walk defect 17: a call this core said it lacks ("unknown cmd") is not asked again for
  // MISSING_MS; the remembered reply comes back at once. The pollers' own backoff (rxlog/poll.ts)
  // lived in each poller, so every return to MAIN and every RX LOG open asked rx_log again at once.
  // Kept per makeApi, so per connection: a reload asks afresh.
  const missing = new Map<string, { until: number; reply: CoreReply }>();
  const unlessMissing = (name: string, go: () => Promise<CoreReply>): Promise<CoreReply> => {
    const known = missing.get(name);
    if (known && Date.now() < known.until) return Promise.resolve(known.reply);
    return go().then((r) => {
      if (!r.ok && /^unknown (cmd|command)/i.test(String(r.error ?? ''))) missing.set(name, { until: Date.now() + MISSING_MS, reply: r });
      else missing.delete(name);
      return r;
    });
  };
  const tuner = (cmd: TunerCall, args?: Record<string, string | number>): Promise<CoreReply> =>
    send(args ? { cmd, ...args } : { cmd }, TUNER_TIMEOUT_MS);

  return {
    transport: t,
    call,
    // first start
    setup_status: () => call('setup_status'),
    setup_station: (callSign: string) => call('setup_station', { call: callSign }),
    // every screen
    status: () => call('status') as Promise<Status>,
    // The first training on, and every reload, plays the sample traffic in (gale-term TRAINING_TIMEOUT_S, 30 s).
    training: (f: { on?: boolean; reload?: boolean }) => call('training', f, 30_000),
    training_status: () => call('training_status'),
    emcon: (on: boolean) => call('emcon', { on }),
    // guide (W4; docs/api.md Guide, docs/guide.md): every page comes with `lines`, laid out by the core
    guide_help: (f: { screen: string; type?: string }) => call('guide_help', f),
    guide_get: (id: string) => call('guide_get', { id }),
    guide_list: () => call('guide_list'),
    guide_start: () => call('guide_start'),
    guide_page_get: (id: string) => call('guide_page_get', { id }),
    guide_page_put: (text: string) => call('guide_page_put', { text }),
    guide_page_reset: (id: string) => call('guide_page_reset', { id }),
    // GUIDE's Ask (#167): the question and the screen snapshot (the JSON text of {id, lines, elements}); a follow-up carries the answer's thread, and a picked choice its number; the runner can take minutes
    help_ask: (question: string, screen: string, follow?: { thread: string; choice?: number }) =>
      call('help_ask', follow ? { question, screen, thread: follow.thread, ...(follow.choice ? { choice: follow.choice } : {}) } : { question, screen }, HELP_ASK_TIMEOUT_MS),
    // Message list. Omit dir for full message rows with bodies.
    list: (f: { dir?: 'in' | 'out'; mine?: boolean; hide_delivered?: boolean; include_processed?: boolean; limit?: number; after_id?: string }) =>
      call('list', f),
    pending: (f: { limit?: number; all?: boolean } = {}) => call('pending', f),
    mark: (f: { id: string; state: 'processed' | 'discarded' | 'reviewed' | 'new' }) => call('mark', f),
    mark_all: (f: { list: 'pending' | 'errors'; state: 'processed' | 'discarded' }) => call('mark_all', f),
    get: (f: { id: string; read?: boolean }) => call('get', f),
    qsl: (f: { id: string; send?: boolean }) => call('qsl', f),
    export: (id: string) => call('export', { id }),
    // route: optional. The core sends on its one pinned transmit route whatever is named
    // (its route_note), and gale-web never names a route the core did not offer.
    retransmit: (f: { id: string; to: string; ale?: string; de?: string; key?: string; compress?: boolean; lines?: string; prec?: string; route?: string; confirm: 'Y' }) =>
      call('retransmit', f),
    tag: (f: { id: string; text: string }) => call('tag', f),
    correct: (f: { id: string; body: string }) => call('correct', f),
    search: (f: { sender?: string; serial?: string; dtg?: string; recipient?: string; types?: string; filters?: string; expr?: string; limit?: number }) =>
      call('search', f),
    // Without stream: the plain log, every line (docs/api.md, log); MAIN reads its newest line.
    log: (f: { stream?: 'io' | 'app' | 'msg'; after?: number; limit?: number; q?: string }) => call('log', f),
    activity_counters: () => call('activity_counters'),
    report: (f: { kind: 'station_log' | 'comtrafstat' | 'comtrafsum'; from?: string; to?: string; lines_per_page?: number }) =>
      call('report', f),
    // BBS
    bbs_get: () => call('bbs_get'),
    bbs_set: (f: Fields) => call('bbs_set', f),
    purge: (f: { dry_run: boolean; days?: number; limit?: number }) => call('purge', f),
    guard_list: () => call('guard_list'),
    guard_set: (items: string) => call('guard_set', { items }),
    alias_list: () => call('alias_list'),
    alias_set: (f: { ri: string; members: string }) => call('alias_set', f),
    alias_del: (ri: string) => call('alias_del', { ri }),
    route_list: () => call('route_list'),
    // `service`: the rule's own service. The core refuses a rule without one ("Services": a routing rule
    // needs its service), and a rule routes only traffic of that service.
    route_set: (f: { id?: string; service: string; match: string; route: string; ale?: string; key?: string; sched?: string; compress?: boolean; mark_processed?: boolean }) =>
      call('route_set', f),
    route_del: (id: string) => call('route_del', { id }),
    route_move: (f: { id: string; dir?: 'up' | 'down'; to?: number }) => call('route_move', f),
    // The core reads dry_run as true unless it is exactly "false" (docs/api.md, Routing rules).
    route_rerun: (f: { dry_run: boolean }) => call('route_rerun', { dry_run: f.dry_run ? 'true' : 'false' }),
    keys_list: () => call('keys_list'),
    // resends
    parts_queue: (limit?: number) => call('parts_queue', { limit }),
    // `service`: the service the resend goes in (the parts calls take `service`; a pooled send to ALL needs it named).
    parts_queue_send: (f: { request?: string; when: 'NOW' | 'NET'; net?: string; service?: string }) => call('parts_queue_send', f),
    parts_queue_drop: (request: string) => call('parts_queue_drop', { request }),
    // Every request a station sent, with each part's own state (missing[i], states[i]); all: closed ones too.
    parts_list: (f: { all?: boolean } = {}) => call('parts_list', f),
    // out box
    queue: (limit?: number) => call('queue', { limit }),
    hold: (id: string) => call('hold', { id }),
    release: (id: string) => call('release', { id }),
    cancel: (id: string) => call('cancel', { id }),
    requeue: (id: string) => call('requeue', { id }),
    // compose
    // services_list {} -> {ok, services: [{service, display_name, worked, transmit, formats,
    // encryption, automatic_modes, listen_only, station_id}]}: the services this core has a table for.
    services_list: () => call('services_list'),
    compose_templates: () => call('compose_templates'),
    // `service`: the message's own service, when COMPOSE knows it. The form's defaults are that
    // service's (its own address for the originator); left off, the station's call.
    compose_form: (f: { template: string; procedure?: string; service?: string }) => call('compose_form', f),
    // `service`: the message's own service (the address's book entry, else the operator's pick at
    // compose). The core refuses a crossing; there is no station-wide transmit switch.
    compose_check: (f: Fields & { template: string; service?: string }) => call('compose_check', f),
    compose_send: (f: Fields & { template: string; service?: string }) => call('compose_send', f),
    // forms (docs/api.md Forms): in setup mode the core answers them for SETUP only
    form_get: (f: Fields & { form: string }) => call('form_get', f),
    form_check: (f: Fields & { form: string }) => call('form_check', f),
    form_submit: (f: Fields & { form: string }) => call('form_submit', f, 30_000),
    // this station: its call and fingerprint (the card text is never drawn). Without `out`: a read.
    station_card: () => call('station_card'),
    // TUNER (W3, docs/ldg-tuner.md section 5): the core forwards each tuner_* request to the
    // tuner's socket as it came, so it goes in section 5.2's shape, {cmd, args}, with the
    // arguments in their JSON types (an integer stays an integer). A tuner call waits 35 s
    // (section 5.6: at least 30; gale-term TUNER_TIMEOUT_S).
    tuner_status: () => tuner('tuner_status'),
    // By the channel's designator (appliance-core 6397d05: the core looks the frequency up and
    // sends it only to the tuner's socket; a request holding freq_hz is refused).
    tuner_recall: (a: { channel: string }) => tuner('tuner_recall', a),
    tuner_bypass: () => tuner('tuner_bypass'),
    tuner_antenna: (a: { port: 1 | 2 }) => tuner('tuner_antenna', a),
    tuner_set: (a: { L: number; C: number; hilo: 'hi' | 'lo' }) => tuner('tuner_set', a),
    tuner_tune: (a: { kind: 'memory' | 'full'; confirm: 'Y' }) => tuner('tuner_tune', a),
    tuner_store: () => tuner('tuner_store'),
    // The radio side (80f5721 docs/api.md, "The radio side"; src/station_view.cpp). Channels come
    // by name, never by frequency. Each order is forwarded to the scanner's control socket and
    // returns the scanner's own reply; none of them transmits.
    scanner_status: () => call('scanner_status'),
    scanner_hold: (f: { window: number; seconds?: number }) => call('scanner_hold', f),
    audio_status: () => call('audio_status'),
    audio_set: (f: { radio: string; direction: 'capture' | 'playback'; percent: number; control?: string }) => call('audio_set', f),
    scanner_release: () => call('scanner_release'),
    scanner_record: (f: { channel: string; seconds: number }) => call('scanner_record', f),
    // service: one service's word log (the core's docs/api.md "word_feed"); none: the station's own log.
    word_feed: (f: { limit?: number; since?: number; incoming_s?: number; service?: string } = {}) => call('word_feed', f),
    heard_stations: (limit?: number) => call('heard_stations', { limit }),
    station_health: () => call('station_health'),
    captures_list: (limit?: number) => call('captures_list', { limit }),
    // MSG-REPORTS e: the same fields as report; writes KIND-FROM-TO.txt to the export folder.
    report_export: (f: { kind: 'station_log' | 'comtrafstat' | 'comtrafsum'; from?: string; to?: string }) => call('report_export', f),
    // A reply to a received message, filled in for MSG-COMPOSE; nothing is sent or stored.
    reply_draft: (id: string) => call('reply_draft', { id }),
    // Forms (docs/api.md, Forms; api_forms.cpp, forms.cpp): every level-zero document. form_submit
    // runs the form's call at once, so it is only ever made after one question (screens/forms).
    form_list: (f: { level?: 'zero' } = {}) => call('form_list', f),
    form_template_get: (form: string) => call('form_template_get', { form }),
    form_template_put: (f: { form: string; text: string }) => call('form_template_put', f),
    form_template_reset: (form: string) => call('form_template_reset', { form }),
    // Cards and keymasters (docs/api.md, Other stations' cards; Choosing keymasters).
    keymaster_list: () => call('keymaster_list'),
    keymaster_accept: (f: { station: string; fingerprint: string; how: 'by voice' | 'in person' }) => call('keymaster_accept', f),
    keymaster_refuse: (station: string) => call('keymaster_refuse', { station }),
    cards_list: () => call('cards_list'),
    card_check: (f: { station: string; fingerprint: string }) => call('card_check', { ...f, keymaster: 'N' }),
    rally_status: () => call('rally_status'),
    // CAPTURES playback (the core ask; stub only): a recording's sound by the opaque id
    // captures_list gives, as 16-bit PCM in base64, never its file name, path or header.
    send_voice: (f: { to: string; service: string; profile: string; clip_b64: string }) => call('send_voice', f),
    voice_audio: (f: { id: string; from_sample: number; max_samples: number }) => call('voice_audio', f),
    capture_audio: (f: { id: string; from_s?: number; max_s?: number }) => call('capture_audio', f.from_s === undefined ? f : { ...f, from_s: Math.round(f.from_s * 1000) / 1000 }),
    // RX LOG (ask 18): the modem receive events, newest first, every stream merged; `since` is the
    // cursor an earlier reply gave. With `ref`: one burst's lines and the recording it came from.
    rx_log: (f: { since?: string; limit?: number; stream?: string; result?: string; ref?: string } = {}) => unlessMissing('rx_log', () => call('rx_log', f)),
    // RADIO, TUNER (ask 19): the radios[] of the controller's radio table, and the older receivers[]: state, label, why, since.
    receivers_status: () => call('receivers_status'),
    // SETTINGS (asks 24, 25): the settings table's rows with their values, one group or all; and one
    // value set, which the core checks against the row, refuses for a locked key, and applies live.
    // (the core's docs/api.md "settings_list, settings_set, settings_reset, keying_settings", 6397d05)
    settings_list: (f: { group?: string; all?: boolean } = {}) => call('settings_list', f),
    // confirm Y: the operator's yes to a gated row (station, world, cat-ptt turned on).
    settings_set: (f: { key: string; value: string; confirm?: 'Y' }) => call('settings_set', f),
    settings_reset: (f: { key: string; confirm?: 'Y' }) => call('settings_reset', f),
    // What gale-key reads: the keying file's object. Never a frequency.
    keying_settings: () => call('keying_settings'),
    // SCHEDULE: the core's net schedules ("Net schedules"). Each schedule comes with its current
    // sitting (state, start, end, net). `channel` is a designator from the channel plan, never a
    // frequency; `roster` is a comma list. The core writes no gale-rx schedule file (ask 28).
    sched_list: () => call('sched_list'),
    sched_put: (f: { name: string; days: string; time: string; minutes?: number; roster?: string; exercise?: boolean; ncs?: string; note?: string; auto_open?: boolean; channel?: string }) =>
      call('sched_put', f),
    sched_remove: (name: string) => call('sched_remove', { name }),
    // CHANNELS: the channel plan by designator; the core keeps labels only (appliance-core 34bf6ef
    // docs/api.md, "Station files"). No reply carries a frequency: that is the station controller's
    // channel table. channels_list gives each row's `mode`, `in_record` and `held` from the
    // controller's table of record, which the core passes on and never stores, and `record`, the
    // table's state (stage 3, the core's docs/api.md "channels_list"). channel_put takes the label, service, use and antenna ports; each
    // left out keeps the channel's, and a label sent empty clears it. This client never sends a
    // frequency, unit or mode (the core ignores one for a release, naming it in `ignored`).
    channels_list: () => call('channels_list'),
    channel_put: (f: { name: string; label?: string; service?: string; use?: string; ant_rx?: number; ant_tx?: number }) =>
      call('channel_put', f),
    channel_remove: (name: string) => call('channel_remove', { name }),
    // The operator's reload of the channel table of record, through the core to the controller. It
    // carries nothing: the table is the station's, and no call writes it.
    channels_reload: () => call('channels_reload'),
    // BOOK: the station book ("Address book", "Worlds"). `members` is a ; or , list (collectives).
    book_list: () => call('book_list'),
    book_put: (f: { name: string; kind?: 'station' | 'collective'; call?: string; ri?: string; ale?: string; members?: string; note?: string; service: string }) =>
      call('book_put', f),
    book_remove: (name: string) => call('book_remove', { name }),
    // KEYS, the key tape (ask 31; the core's docs/api.md "Net keys", read at fb1ec9f): load a tape
    // from its text, open a sealed tape from a stored message or its text, wipe a key or a tape.
    key_import: (text: string) => call('key_import', { text }),
    key_open: (f: { id: string } | { text: string }) => call('key_open', f),
    key_zeroize: (which: string) => call('key_zeroize', { which }),
    // KEYS, the cipher slot (docs/api.md "The cipher slot"): status, install from a folder, remove.
    cipher_status: () => call('cipher_status'),
    cipher_install: (path: string) => call('cipher_install', { path }),
    cipher_remove: () => call('cipher_remove'),
    // Each service's own calls (the core's docs/api.md "identity_get, identity_set"): {} gives identities[].
    identity_get: (service?: string) => call('identity_get', service ? { service } : {}),
    identity_set: (service: string, addresses: string) => call('identity_set', { service, addresses }),
    // channels_list (above) also gives each channel's service and label. scanner_trim: the 15 s
    // trim, on or off, by each service's trim rule (never a service with none, or net slots); the
    // scanner's reply comes back.
    scanner_trim: (f: { on: boolean; service?: string }) => call('scanner_trim', f),
    // Nets (18d33ed): the net with its channel (a designator) and sitting_end (0: none), check-ins.
    net_status: (net: string) => call('net_status', { net }),
    net_list: (limit = 20) => call('net_list', { limit }),
    net_open: (f: { name: string; roster?: string; channel?: string; ncs?: string; note?: string; exercise?: boolean }) => call('net_open', f),
    net_checkin: (f: { net: string; station: string; traffic: number; remark: string }) => call('net_checkin', f),
    net_checkout: (f: { net: string; station: string }) => call('net_checkout', f),
    net_close: (net: string) => call('net_close', { net }),
    net_callup: (f: { net: string; who: 'all' | 'missing'; service: string }) => call('net_callup', f),
    sched_open: (name: string) => call('sched_open', { name }),
    duty_status: () => call('duty_status'),
    duty_on: (f: { operator: string; note: string }) => call('duty_on', f),
    duty_off: (turnover: string) => call('duty_off', { turnover }),
    log_add: (f: { kind: 'note' | 'comspot' | 'beadwindow'; text: string }) => call('log_add', f),
    station_log: (limit = 200) => call('station_log', { limit }),
    report_monthly: (month?: string) => call('report_monthly', { month }),
    link_format: (f: { station?: string } = {}) => call('link_format', { station: f.station }),
    send_chat: (f: { service: string; call: string; station: string; text: string; to_station: string }) => call('send_chat', f),
    // BOOK (18d33ed, ask 37): the book as CSV, columns name, kind, call, ri, ale, members, note, service.
    book_export: () => call('book_export'),
    book_import: (f: { csv: string; source: string }) => call('book_import', f),
    // The operator's y (the core's docs/api.md, "key_prepare, key_confirm, key_cancel"): prepare
    // {msg_id} or {burst} of a message `written` -> {prepare_id, expires_s, confirm: {kind, service,
    // channel (the label the station controller chose), id (whether a station ID goes out), and,
    // without the controller link, control, ptt and burst}}; confirm {prepare_id, confirm: Y} ->
    // {kind, msg_id, asked, controller: {reached, answered, ok, accepted, reason}, note} (held to
    // the y, sendGate; `gale_key` is the same object for one release; when the radio moved since the
    // question: asked false with channel_was, channel and a new dialog, prepare_id, expires_s and
    // confirm, which the Confirmer asks the y again with); cancel {prepare_id} -> {prepare_id,
    // dropped}. Whatever the core holds for the y stays in the core, bound to this connection
    // (core/client.ts, the one WebSocket).
    key_prepare: (f: { msg_id: string } | { burst: string }) => call('key_prepare', f),
    key_confirm: (f: { prepare_id: string; confirm: 'Y' }) => call('key_confirm', f),
    key_cancel: (prepareId: string) => call('key_cancel', { prepare_id: prepareId }),
    // A mode on, for one service: standing_prepare {mode, service} -> {prepare_id, expires_s,
    // confirm: {kind: standing, mode, service}}, then key_confirm. `service` is required: the core
    // never gives a missing one a default. A mode goes off with bbs_set (the core revokes it in gale-key),
    // or with standing_off {mode} -> {mode, on: false, controller, gale_key}: ale, the answer to an
    // ALE call (docs/station-controller.md, "The called station's answer"), has no bbs_set field.
    standing_prepare: (mode: AutoMode, service: string) => call('standing_prepare', { mode, service }),
    standing_off: (mode: AutoMode | 'all') => call('standing_off', { mode }),
    // The station's steps (the core's docs/api.md, "Steps"). steps: {ok, steps: the controller's
    // reply}, or ok false with the controller's refusal. step_prepare {step, service?, channel?} ->
    // {prepare_id "SP-...", expires_s, question, phrase, confirm: {kind: step, step, question,
    // phrase, service?, channel?, ptt?, tone_hz?, tone_s?}}; step_confirm {prepare_id, answer,
    // confirm: Y} (held to the y, sendGate); step_cancel {prepare_id}. The token stays in the core,
    // bound to this connection, as key_prepare's.
    steps: () => call('steps', undefined, STEPS_TIMEOUT_MS),
    step_prepare: (f: { step: string; service?: string; channel?: string }) => call('step_prepare', f, STEP_PREPARE_TIMEOUT_MS),
    step_confirm: (f: { prepare_id: string; answer: string; confirm: 'Y' }, keying: boolean) =>
      call('step_confirm', f, keying ? STEP_KEY_TIMEOUT_MS : STEP_TIMEOUT_MS),
    step_cancel: (prepareId: string) => call('step_cancel', { prepare_id: prepareId }),
    // The operator's ALE call (the core's docs/api.md, "ALE calls"). ale_call_prepare {service, to}
    // -> {prepare_id "AC-...", expires_s, confirm: {kind: ale_call, to, service, channel, control}};
    // ale_call_confirm {prepare_id, confirm: Y} (held to the y, sendGate) -> {claim, to, service,
    // channel, granted, waiting?}; ale_call_cancel {prepare_id}; ale_calls -> {ale, calls, linked,
    // answers}; ale_call_release {claim} (held to the y: it keys the TWAS). The y dialog stays in the
    // core, bound to this connection, as key_prepare's.
    ale_calls: () => call('ale_calls', undefined, ALE_READ_TIMEOUT_MS),
    // channel: the operator's pick of one of the service's channels (BOOK picks the channel; Alex, 2026-12-01;
    // MIL-STD-188-141B A.5.5.2.3); left out, the controller's send channel.
    ale_call_prepare: (f: AleCallPrepare) => call('ale_call_prepare', f, ALE_READ_TIMEOUT_MS),
    ale_call_confirm: (f: { prepare_id: string; confirm: 'Y' }) => call('ale_call_confirm', f, ALE_ACT_TIMEOUT_MS),
    ale_call_cancel: (prepareId: string) => call('ale_call_cancel', { prepare_id: prepareId }),
    ale_call_release: (claim: string) => call('ale_call_release', { claim }, ALE_ACT_TIMEOUT_MS),
    roundtrip_status: () => call('roundtrip_status'),
    roundtrip_start: (f: { confirm: 'Y' }) => call('roundtrip_start', f),
  };
}

export type Api = ReturnType<typeof makeApi>;
