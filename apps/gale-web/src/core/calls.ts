// Which core calls change something, and which only read. One list, so a new screen adds to
// it on purpose: src/core/calls.guard.test.ts fails when a file under src/screens/ or
// src/frame/ makes a change-making call anywhere but inside an `act` passed to ask() (the
// Confirmer's question), and when a call in api.ts is in neither list.

import { CORE_CALLS, type CoreCall } from './api';
import { CONTRACT, CONTRACT_COMMANDS, type ContractCommand } from './core-api.gen';

/**
 * Calls that only read. A screen may make them anywhere. Not a hand list: every command the core's
 * contract (core-api.json) classes "read" and that changes nothing in any form; the ones that change
 * with a field are READ_ONLY_UNLESS. (From the contract's own list, not CORE_CALLS: api.ts imports
 * this file, so CORE_CALLS isn't there yet while this one loads.)
 */
export const READ_ONLY: readonly ContractCommand[] = CONTRACT_COMMANDS.filter((c) => CONTRACT[c].class === 'read' && !CONTRACT[c].change_when);

/**
 * `get` reads, unless it carries `read` (it marks the message read): with `read` it is a
 * change. `station_card` with `out` writes the card to a file. `link_format` with
 * `format` sets the peer's link mode. The contract's change_when lists these fields.
 * Changes go through ask() except in the place UNASKED names.
 */
export const READ_ONLY_UNLESS = { get: 'read', station_card: 'out', link_format: 'format' } as const satisfies Partial<Record<CoreCall, string>>;

/**
 * Changes made without a question. Each names the field that makes the call a change, the one
 * function in src/screens/ allowed to make it (calls.guard.ts checks the name, and that only
 * one function has it), and why no question is asked.
 *
 * get read=Y, marking a message read (W1 decision):
 *  - It is the act of opening the message. docs/gale-term-calls.md (MSG-VIEW, Open) gives the
 *    open as `get` with `read` Y, and gale-term marks read on open without a question
 *    (tools/gale_term.py view_get).
 *  - It turns NEW into READ in this station's store and nothing else. It queues nothing,
 *    keys nothing, deletes nothing, and the row stays in the inbox.
 *  - A y on every open would add a question to the commonest act on the Operate layer, which
 *    section 8 ("one decision per panel") forbids, and teach members to press y without
 *    reading.
 */
export const UNASKED = {
  get: {
    field: 'read',
    only: 'markReadOnOpen',
    why: 'opening a message marks it read (gale-term-calls.md MSG-VIEW Open; gale-term view_get); it queues, keys and deletes nothing',
  },
} as const satisfies Partial<Record<CoreCall, { field: string; only: string; why: string }>>;

/**
 * Changes made at once, with no question (coordinator ruling on W1, point 1): reversible
 * changes that send nothing. Each gets a one-line result on the help line, and an undo where
 * the core allows one. Each names the only screen files that may make it outside ask()
 * (calls.guard.ts checks the file), and the reason. A call here that also sits in TRAFFIC_WHEN
 * is direct only without that field: qsl with send is traffic and is still asked.
 * Still asked with y: cancel (drops traffic), mark_all (protected), purge, setup_station,
 * form_submit and parts_queue_drop (W2), and every TRAFFIC / TRAFFIC_WHEN call, which keep the
 * traffic gate.
 */
const OWNER = ['screens/msg/direct.ts'] as const;
const WHY = 'queues, keys and deletes nothing; reversible';
/**
 * TUNER relays (W3; docs/ldg-tuner.md section 3 rules 2 and 4, gale-term tuner_relay): r, b, 1
 * and 2 are plain keys. The tuner daemon refuses every relay command while the radio is keyed,
 * while the tuner reads forward power, or while it cannot tell, checked again before each
 * frame, and a relay change puts no RF anywhere. Another relay key undoes it. Made only in
 * screens/tuner/direct.ts, which refuses them in training (ldg-tuner/1 cannot tell a simulated
 * tuner from the real one).
 */
const TUNER_OWNER = ['screens/tuner/direct.ts'] as const;
/**
 * BBS (coordinator ruling on W3, point 2): turning things OFF reduces risk, so routing OFF and
 * machine mode OFF act at once, as gale-term's do, and a rule moves one place at a press with u
 * to move it back. Made only in screens/bbs/direct.ts. A direct bbs_set may carry only
 * machine_mode and routing, each the literal false (`onlyOff`): the guard refuses anything else,
 * so the OFF lane can never turn anything ON or change another setting.
 */
const BBS_OWNER = ['screens/bbs/direct.ts'] as const;
/**
 * RADIO (appliance-core 80f5721, scanner_hold and scanner_release): h holds the window shown and
 * r releases it, at once, as gale-term's h and R do (tools/gale_term.py order). An order to the
 * scanner only changes where it listens: it transmits nothing, queues nothing and deletes
 * nothing, every hold ends by itself (at most 900 s), and the other key undoes it. Made only in
 * screens/radio/direct.ts. Record (c) and plan (p) are asked: a recording is written to the store,
 * and a plan switch changes every window the scanner visits.
 */
const RADIO_OWNER = ['screens/radio/direct.ts'] as const;
/**
 * RADIO's audio levels (issues #122, #123; the core's audio_set): + and - move the picked level of a
 * radio's sound card, at once. A level changes the card's mixer only: it transmits nothing, queues
 * and deletes nothing, the controller refuses it while the radio is keyed, and the other key puts
 * it back. Made only in screens/radio/audio.ts.
 */
const AUDIO_OWNER = ['screens/radio/audio.ts'] as const;
const RADIO_WHY = 'an order to the scanner: it changes only where the radio listens, transmits, queues and deletes nothing, and ends by itself';
const TUNER_WHY = 'keys nothing and puts no RF on the antenna: the tuner refuses a relay change while keyed or reading RF (docs/ldg-tuner.md rule 2); another relay key undoes it';
export const DIRECT = {
  qsl: { files: OWNER, why: `${WHY}: marks it QSL by this station here (no send); the QSL stays shown on the message` },
  mark: { files: OWNER, why: `${WHY}: one message's state; undone by mark new or reviewed (u)` },
  tag: { files: OWNER, why: `${WHY}: the operator tag; undone by setting the old tag again (u)` },
  correct: { files: OWNER, why: `${WHY}: a corrected copy beside the original, which is kept; undone by the old copy (u)` },
  hold: { files: OWNER, why: `${WHY}: keeps a queued message from going; undone by release (l, asked: it is traffic)` },
  // W2 check (MSG-REPORTS e): the core's export_msg (appliance-core 76390b1 src/api_inbox.cpp)
  // writes only <the store's folder>/export/<id>.txt and <id>.corrected.txt, with the id made
  // safe (letters, digits, - and _ only), so nothing lands outside the core's own export area.
  export: { files: OWNER, why: `${WHY}: writes the message (and its corrected copy) to the core's own export folder, <store>/export/<id>.txt, and nowhere else; the store is unchanged` },
  // MSG-REPORTS e (80f5721 api_inbox.cpp report_export): the report's text, written only to the
  // station's own export folder as KIND-FROM-TO.txt (gale-term's name); the store is unchanged.
  report_export: { files: OWNER, why: `${WHY}: writes the report shown to the core's own export folder, as KIND-FROM-TO.txt (an older file of that name is replaced), and nowhere else; the store is unchanged` },
  scanner_hold: { files: RADIO_OWNER, why: `${RADIO_WHY} (at most 900 s); r releases it` },
  scanner_release: { files: RADIO_OWNER, why: `${RADIO_WHY}: the scanner scans again; h holds again` },
  audio_set: { files: AUDIO_OWNER, why: "a level on the radio's sound card: the card's mixer only, nothing transmits, queues or deletes, the controller refuses it while the radio is keyed, and the other key puts it back" },
  bbs_set: { files: BBS_OWNER, onlyOff: ['machine_mode', 'routing'], why: 'turns machine mode or routing OFF and nothing else: it stops automatic sends and sends, keys and deletes nothing; ON again is the protected question' },
  route_move: { files: BBS_OWNER, why: `${WHY}: moves one rule one place (first match wins); sends nothing; u moves it back` },
  tuner_bypass: { files: TUNER_OWNER, why: `${TUNER_WHY} (TUNER b: bypass)` },
  tuner_antenna: { files: TUNER_OWNER, why: `${TUNER_WHY} (TUNER 1, 2: antenna port)` },
  tuner_recall: { files: TUNER_OWNER, why: `${TUNER_WHY} (TUNER r: the relays held for a channel; rule 4 allows it RF-free)` },
} as const satisfies Partial<Record<CoreCall, { files: readonly string[]; why: string; onlyOff?: readonly string[] }>>;

/**
 * Why each read W2 uses writes nothing the operator would call a change (checked against
 * appliance-core 76390b1): a screen may make these anywhere, as READ_ONLY says.
 */
/** W3 reads, checked against appliance-core 76390b1. */
export const W3_READS = {
  parts_list: "RESENDS d: every request a station sent, each part's own state (missing[i], states[i]); it takes incoming requests into the queue once each first, as parts_queue does (api_server.cpp sync_asks), and writes nothing else",
  tuner_status: "TUNER: the tuner's block; the daemon does no serial I/O for it (docs/ldg-tuner.md 5.3)",
} as const satisfies Partial<Record<CoreCall, string>>;

export const W2_READS = {
  search: 'MSG-SEARCH: reads the in-box rows that match; the core parses expr into its own tree and nothing is written (api_inbox.cpp search)',
  log: 'MSG-ACTIVITY: reads the log after a line number, by stream; nothing is written (api_inbox.cpp log_stream)',
  activity_counters: 'MSG-ACTIVITY: counts rows and events since the core started; nothing is written',
  report: 'MSG-REPORTS: builds the report text (and the COMTRAFICSUM draft) from the store; nothing is written and nothing is sent',
  parts_queue: 'RESENDS: reads the resend queue. It first takes requests that came in into the queue, once each (api_server.cpp sync_asks): bookkeeping that queues, keys and sends nothing, and a second read changes nothing more',
} as const satisfies Partial<Record<CoreCall, string>>;

/**
 * The radio side (appliance-core 80f5721 docs/api.md "The radio side", src/station_view.cpp):
 * reads, each checked against the source. None of them writes anything.
 */
export const RADIO_READS = {
  scanner_status: "RADIO: the scanner's last status reply, as the core polls it, with its channels named; nothing is written and nothing is sent to the scanner",
  word_feed: 'CALLS: the ALE transmissions in the newest word log, read only; nothing is written',
  heard_stations: 'HEARD: the stations heard, from the LQA database opened read only (else the word log), and the favourites file, read only; nothing is written',
  station_health: 'HEALTH: the clock, GPS, health, engine and scanner-log files, read only; nothing is written',
  captures_list: "CAPTURES: the capture folder's listing and sidecars, read only; nothing is written and nothing is played",
  reply_draft: 'MSG-VIEW and MSG-INBOX r: a reply filled in for MSG-COMPOSE from the message; nothing is sent or stored (api_inbox.cpp reply_draft)',
} as const satisfies Partial<Record<CoreCall, string>>;

/** The radio side's changes: hold and release DIRECT, record and plan asked, report export DIRECT. */
export const RADIO_CHANGES = {
  scanner_hold: 'RADIO h: hold the window shown (600 s) or, with H, a window and seconds typed: DIRECT, r releases it',
  scanner_release: 'RADIO r: scan again: DIRECT, h holds again',
  audio_set: 'RADIO + and -: move the picked audio level of a radio by 5: DIRECT, the other key puts it back',
  scanner_record: 'RADIO c: record a channel, by its name, for up to 900 s: asked (a recording is written to the store)',
  report_export: 'MSG-REPORTS e: writes the report to the export folder: DIRECT, in screens/msg/direct.ts',
} as const satisfies Partial<Record<CoreCall, string>>;

/**
 * Change-making calls that queue traffic for the air (W1). The ask() around each must carry
 * gate: 'traffic' (pinned gale-tx WAV route or loopback, never in training, the route asked
 * again after the y): calls.guard.ts fails otherwise.
 *  - compose_send: a new message.
 *  - retransmit: a received message sent on again (MSG-VIEW T).
 *  - release: a held message goes back in the queue to be sent.
 *  - requeue: an unacked, failed, cancelled or held message goes back in the queue to be sent (unacked:
 *    the operator's own message that went out with no ack; the core leaves it until it is requeued).
 *  - parts_queue_send (W2, RESENDS s and A): parts other stations asked for go out again, now or
 *    held for a net slot. The core obeys EMCON (a NOW send is refused) and the hourly cap, and
 *    keeps the pinned route; the traffic gate refuses it in training as well.
 * parts_queue_drop (RESENDS d) is CHANGING and asked, not traffic: it drops a station's request
 * so those parts are not resent, and sends nothing.
 */
export const TRAFFIC = ['compose_send', 'send_voice', 'retransmit', 'release', 'requeue', 'parts_queue_send', 'tuner_tune', 'roundtrip_start', 'net_callup', 'send_chat'] as const satisfies readonly CoreCall[];

/**
 * W3: calls that are a read when their field is the literal `true`, and a change otherwise.
 * The guard counts the call as a read only when the object literal's last word on the field is
 * `true` and nothing (a spread, a computed key) can come after it.
 *  - route_rerun dry_run true: the core runs the rules over held traffic and routes nothing
 *    (docs/api.md, Routing rules; checked against 76390b1: dry_run true answers count and items).
 *  - purge dry_run true: counts what would go and deletes nothing (docs/api.md, purge).
 */
export const READ_WHEN_TRUE = { route_rerun: 'dry_run', purge: 'dry_run' } as const satisfies Partial<Record<CoreCall, string>>;

/**
 * W3: traffic unless the field is the literal `true`: route_rerun without dry_run true routes
 * held traffic onto its routes, and each routed message may go on the air (gale-term
 * routes_rerun: traffic=True, always). The ask() around it must say gate: 'traffic'.
 */
export const TRAFFIC_UNLESS_TRUE = { route_rerun: 'dry_run' } as const satisfies Partial<Record<CoreCall, string>>;

/**
 * W3: protected fields. A call carrying one of these fields with anything but an "off" value
 * (a literal false or undefined, or a choice between them) turns an automatic sender on, so
 * the ask() around it must say gate: 'traffic' (keyboard y only, the pinned route, never in
 * training, the route asked again after the y; spec section 4 and gale-term-mm-bbs-screens.md
 * section 5). A spread before the field's last word, or a computed key, counts as on.
 *  - bbs_set machine_mode: other stations pull traffic and the radio answers by itself.
 *  - bbs_set routing: matching traffic is sent on by the rules, by itself.
 * Every other bbs_set field is an asked change with no gate (BBS-SETUP s, BBS-ROUTES B).
 */
export const PROTECTED_WHEN = { bbs_set: ['machine_mode', 'routing'] } as const satisfies Partial<Record<CoreCall, readonly string[]>>;

/**
 * W3: protected calls that delete in bulk. The ask() around each must carry a `check`: the
 * dry run read inside the question's own flight, so the question names what goes as it is now
 * (gale-term purge_start: dry run first). Every answer is a keyboard y (confirm/protected.ts).
 *  - purge (dry_run not true): deletes every processed or discarded message older than N days.
 */
export const PROTECTED = ['purge'] as const satisfies readonly CoreCall[];

/**
 * Traffic only when the named field is there and not a literal false: qsl with send queues
 * the receipt to the sender (gale-term K). qsl without send only marks it QSL here.
 */
export const TRAFFIC_WHEN = { qsl: 'send' } as const satisfies Partial<Record<CoreCall, string>>;

/**
 * gale-term parity (review N7, N10): form_submit runs whatever call the form names, at once. The
 * guard counts it as traffic, so the ask() around it must say gate: 'traffic', unless that ask
 * says why it queues nothing, in this field, as a plain string (screens/forms/gates.ts does for a
 * built-in form whose call 0fb6c5b names and which queues nothing). Either way the ask carries a
 * check: the core's form_check, inside the question's own flight.
 */
export const TRAFFIC_UNLESS_SAID = { form_submit: 'notTraffic', settings_set: 'notTraffic' } as const satisfies Partial<Record<CoreCall, string>>;

/** Calls that change the store, the station, the queue or the air. Only inside ask()'s act. */
export const CHANGING = [
  'setup_station',
  'training', 'emcon',
  'guide_page_put', 'guide_page_reset',
  'mark', 'mark_all', 'qsl', 'export', 'retransmit', 'tag', 'correct',
  'bbs_set', 'purge', 'guard_set', 'alias_set', 'alias_del',
  'route_set', 'route_del', 'route_move', 'route_rerun',
  'parts_queue_send', 'parts_queue_drop',
  'hold', 'release', 'cancel', 'requeue',
  'compose_send', 'send_voice', 'send_chat', 'net_callup', 'net_open', 'net_checkin', 'net_checkout', 'net_close', 'sched_open',
  'duty_on', 'duty_off', 'log_add',
  'form_submit',
  'tuner_recall', 'tuner_bypass', 'tuner_antenna', 'tuner_set', 'tuner_tune', 'tuner_store',
  'scanner_hold', 'scanner_release', 'scanner_record', 'audio_set',
  'report_export',
  'form_template_put', 'form_template_reset', 'keymaster_accept', 'keymaster_refuse', 'card_check',
  'settings_set', 'sched_put', 'sched_remove', 'channel_put', 'channel_remove', 'channels_reload', 'book_put', 'book_remove',
  'key_import', 'key_open', 'key_zeroize', 'cipher_install', 'cipher_remove', 'identity_set', 'settings_reset',
  'scanner_trim', 'book_import',
  'key_prepare', 'key_confirm', 'key_cancel', 'standing_prepare', 'standing_off',
  'step_prepare', 'step_confirm', 'step_cancel',
  'roundtrip_start',
  'ale_call_prepare', 'ale_call_confirm', 'ale_call_cancel', 'ale_call_release',
] as const satisfies readonly CoreCall[];

/**
 * W3: why each BBS and TUNER change is classed as it is (gale-term-mm-bbs-screens.md v1.2
 * section 3 and 5, docs/ldg-tuner.md section 3, gale-term as built). Every one is made only
 * inside an act passed to ask(), except the TUNER relays in DIRECT.
 */
export const W3_CHANGES = {
  bbs_set: 'BBS-SETUP s, BBS-ROUTES o ON and B: an asked change; turning machine_mode or routing ON is protected (PROTECTED_WHEN). Only the fields changed are sent, after bbs_get is read again inside the act. OFF is DIRECT (screens/bbs/direct.ts), literal false only',
  purge: 'BBS-SETUP P: deletes old processed and discarded messages: protected (PROTECTED); the dry run (READ_WHEN_TRUE) is read in the question\'s own check. In training it purges the practice store only, and the question says so',
  guard_set: 'BBS-GUARD a, Enter, Del: replaces the guard list: asked',
  alias_set: 'BBS-GUARD a, Enter (alias pane): sets one RI alias: asked',
  alias_del: 'BBS-GUARD Del (alias pane): removes one RI alias: asked',
  route_set: 'BBS-ROUTES a, Enter: adds or edits a rule (the ordered ALE address list is only stored; no ALE call, link or tune): asked',
  route_del: 'BBS-ROUTES Del: removes a rule: asked',
  route_move: 'BBS-ROUTES + and -: moves a rule one place (first match wins): DIRECT, u moves it back; sends nothing',
  route_rerun: 'BBS-ROUTES R: the dry run is a read; the real run is TRAFFIC (TRAFFIC_UNLESS_TRUE)',
  tuner_store: 'TUNER s: writes the tuner memory for its channel over what it held: asked',
  tuner_tune: 'TUNER t: a tune puts RF on the antenna, a transmit: TRAFFIC, refused in training and while the tuner says TX is locked',
  tuner_set: 'not used by any screen: asked if one ever does',
} as const satisfies Partial<Record<CoreCall, string>>;

/**
 * W4: the guide and training calls, checked against appliance-core 76390b1 (src/guide.cpp
 * handle, src/api_server.cpp ApiServer::handle).
 */
export const W4_READS = {
  guide_help: "? on a screen: that screen's page (and on MSG-COMPOSE the message type's), read from the station's pages; nothing is written",
  guide_get: 'a guide page by id (a see-also link, a walkthrough step, the contents): read only',
  guide_list: 'the guide contents: every page, form page and message-type page, by id; read only',
  guide_start: 'the first-start walkthrough: each step ticked from what the station holds, and the next one; read only',
  guide_page_get: "a written page's source text, to edit it; nothing is written",
  help_ask: "GUIDE's Ask (#167): the operator's question and the screen snapshot go to the station's help runner; the core says it changes nothing, keys nothing and sends no message",
} as const satisfies Partial<Record<CoreCall, string>>;

export const W4_CHANGES = {
  guide_page_put: "Guide E (Station layer): writes a guide page on this box, used at once in place of the built-in one: asked. The core takes the page id from the text, refuses FORM- and TYPE- pages and any text with a frequency. Guide calls answer from the real station's pages even in training, so the question says so there",
  guide_page_reset: 'Guide R (Station layer): puts a page back as built, dropping the one written on this box: asked',
  training: "TRAINING t and R (Station layer): turns training on or off, or empties the practice store and fills it again (reload; with training off it turns training on too): asked. Always answered by the real station. Nothing is sent in training: the traffic gate refuses every traffic question there",
} as const satisfies Partial<Record<CoreCall, string>>;

/**
 * gale-term parity: the reads, each checked against appliance-core 0fb6c5b. None writes anything.
 */
export const PARITY_READS = {
  form_list: 'FORMS: every form, its title, summary, origin and order; read from the templates, nothing is written (forms.cpp form_list)',
  form_template_get: "FORM E: a form's template text, to edit it; nothing is written (forms.cpp:762)",
  keymaster_list: 'KEYS: the keymasters accepted, refused and waiting for an answer; nothing is written (api_server.cpp keymaster_list)',
  cards_list: "KEYS: this station's fingerprint and the cards held, checked or not; nothing is written (api_server.cpp cards_list)",
  rally_status: 'KEYS: the station, its keys now and the next step; nothing is written (api_server.cpp rally_status)',
  capture_audio: "CAPTURES A: a recording's sound, read from the store and played on this box's speakers; nothing is written, and nothing is sent to the radio (the core serves it; the stub answers a practice tone)",
} as const satisfies Partial<Record<CoreCall, string>>;

/**
 * The sound card of each radio and its levels (issues #122, #123): read from the live system by the
 * station controller, through the core.
 */
export const AUDIO_READS = {
  audio_status: "RADIO: the sound card of each radio and its capture and playback levels, read from the live system by the station controller; nothing is written and nothing is sent to a radio",
} as const satisfies Partial<Record<CoreCall, string>>;

/**
 * The modem receive side (station design v0.2 phase 1; core asks 18 and 19, appliance-core
 * issue 3). Not in the core yet: the shapes gale-web reads are the stub's (core/stub-rx.ts).
 */
export const RX_READS = {
  rx_log: "RX LOG and MAIN's strip: the modem RX event files, read only, newest first; with ref, one burst's lines and the recording it came from. Nothing is written",
  receivers_status: "RADIO and TUNER: each receiver's state, label and why, from the scanner and gale-rx's status file, read only; nothing is written and nothing is sent to a receiver",
} as const satisfies Partial<Record<CoreCall, string>>;

/**
 * gale-term parity: the changes, each one question with a keyboard y (gale_term.py:2731-2741,
 * 3277-3300, 3532-3583). None is DIRECT. form_submit (already CHANGING) is asked the same way,
 * with the traffic gate when the form's call queues traffic (screens/forms/gates.ts).
 */
export const PARITY_CHANGES = {
  form_template_put: "FORM E: keeps a changed template on this box, in use at once: asked (gale-term's template question)",
  form_template_reset: 'FORM R: drops the template changed on this box, so the built-in one is used again: asked',
  keymaster_accept: "KEYS a: accepts a station as this box's keymaster, its fingerprint typed as read to the member: asked, naming the one station",
  keymaster_refuse: 'KEYS x: refuses a station as keymaster; handouts waiting on it are dropped: asked',
  card_check: 'KEYS c: marks a card checked by the fingerprint read by voice (keymaster N: never an acceptance): asked',
} as const satisfies Partial<Record<CoreCall, string>>;

/**
 * Station settings control (the design of 2026-11-26): the core's own calls, in its shapes at
 * appliance-core 18d33ed (docs/api.md). The core puts no class on the schedule, channel and book
 * records (ask 26 is not in it); gale-web never sends a change for a settings row it was told is
 * locked, and no reply it reads carries a frequency.
 */
export const SETTINGS_READS = {
  settings_list: "SETTINGS, BOOK, STATION: the settings table's rows (group, label, type, range, unit, class, gate, guide page) with their values; nothing is written",
  sched_list: "SCHEDULE: the core's net schedules, each with its current sitting; nothing is written",
  channels_list: "CHANNELS: the channel plan by designator (label, service, use, source, antenna ports), never a frequency or a mode; nothing is written",
  book_list: 'BOOK: the station book, every entry in full; nothing is written',
  cipher_status: "KEYS: what is in the cipher slot (name, version, usable, why); nothing is written",
  identity_get: "MAIN, STATION: a service's own calls and listen_only, from its identity file; nothing is written",
  keying_settings: 'STATION: the keying file gale-key reads (PTT line, CAT PTT, worlds, readouts, station); nothing is written',
} as const satisfies Partial<Record<CoreCall, string>>;

/**
 * The changes: each one question with a keyboard y. A row's gate says how strong: none, one y;
 * confirm, the value or name typed first, then y; traffic, the traffic gate as well (pinned route,
 * never in training). settings_set is TRAFFIC_UNLESS_SAID: its ask says gate traffic or why not.
 */
export const SETTINGS_CHANGES = {
  settings_set: "SETTINGS, BOOK t, STATION: sets one setting, applied live (never appliance.conf): asked, by the row's gate. A row the core says is locked is never sent",
  sched_put: "SCHEDULE a, Enter: adds or changes a net schedule (its channel a designator, never a frequency): asked. Nothing is keyed",
  sched_remove: 'SCHEDULE Del: removes a net schedule: asked',
  channel_put: "CHANNELS a, Enter: adds or changes a channel's label, service, use and antenna ports, never a frequency or a mode; a new channel or a new transmit antenna has the designator typed first (gate confirm): asked",
  channel_remove: 'CHANNELS Del: removes a channel from the plan: asked; a channel of the table of record is not removed here',
  channels_reload: "CHANNELS r: the station controller reads the channel table of record again and the core's labels and naming file follow it; the table itself is never written, and no dial is sent: asked",
  book_put: 'BOOK a, Enter: adds or changes a station book entry, with its service: asked; an entry moved between services is typed first (gate confirm)',
  book_remove: 'BOOK Del: removes a station book entry: asked',
  key_import: "KEYS L: loads a key tape from its text: LOAD typed, then asked (gate confirm); the text is never drawn",
  key_open: 'KEYS O: opens a sealed key tape from a stored message or its text: OPEN typed, then asked (gate confirm)',
  key_zeroize: "KEYS Z: wipes one key or a whole tape: its indicator typed, then asked (gate confirm)",
  cipher_install: 'KEYS I: installs a cipher module from a folder: INSTALL typed, then asked (v1.9: operator, typed confirm)',
  cipher_remove: 'KEYS R: takes the installed cipher module out (pna-aes is back in the slot): REMOVE typed, then asked',
  settings_reset: "SETTINGS r: drops the operator's value, so the config's or the default stands again: asked, by the row's gate",
  identity_set: "MAIN's call prompt, STATION a: this station's call in one service, written to that service's identity file: the call typed, then asked. Empty is listen only where its table says so",
} as const satisfies Partial<Record<CoreCall, string>>;

/**
 * The two worlds (station design v1.9, section 7). channels_list is a read the core already
 * serves (tools/core_channels.py:161); scanner_trim is a core ask, stubbed (core/stub-worlds.ts).
 */
export const WORLD_READS = {
  net_status: "the status line: the open net's channel and the end of its sitting (appliance-core 18d33ed); nothing is written",
  book_export: 'BOOK X: the station book as CSV, a world column on each row (18d33ed); shown on screen, nothing is written',
  services_list: "COMPOSE: the services the core has a table for (name, worked, transmit, formats, listen only, station ID), never a frequency; the kiosk shows them and never edits them. Nothing is written",
  book_list: "COMPOSE: the address book, read for the service of the address typed in To; nothing is written",
  channels_list: "the names check of a send: every channel the core holds, by name, label and service; the core sends no frequency and nothing is written",
} as const satisfies Partial<Record<CoreCall, string>>;

/**
 * gale-key's send contract (stub shapes until appliance-core's gale-key branch):
 * made only by confirm/controller.ts around a traffic question, never by a screen.
 */
export const KEY_CHANGES = {
  key_prepare: "after a burst send's write, before its y question: the core asks gale-key to prepare the written burst (by msg_id) and holds the token on this connection; returns gale-key's confirm summary, no frequency, shown in the question. Keys nothing",
  key_confirm: 'only from the act after the keyboard y (api.ts sendGate holds it to the y): gale-key keys the prepared send, or grants the standing mode',
  key_cancel: 'every other close of the question (no, Esc, dropped, refused after the y, the act failing): the prepare is dropped; keys nothing',
  standing_prepare: "before a mode's question (machine mode, routing, auto-QSL, ALE answers ON): gale-key prepares the standing grant; key_confirm grants it after the y. Keys nothing",
  step_prepare: "STEPS Enter: before a step's question, the core asks the station controller to prepare it (for bench and first_on_air the controller claims and tunes the radio) and holds gale-key's token on this connection; returns the question and its typed answer, no frequency. Keys nothing",
  step_confirm: "only from the act after the typed answer and the keyboard y (api.ts sendGate holds it to the y): the dummy-load or confirm-PTT step's marker is written, or the bench or first on-air step keys the radio",
  step_cancel: "every other close of a step's question (no, Esc, dropped, refused after the y): the token is dropped and the controller releases a held step's claim; keys nothing",
  ale_call_prepare: "BOOK l: before an ALE call's question, the core reads the station controller's status and holds the y on this connection; returns the address, service and channel the call goes on, no frequency. Keys nothing",
  ale_call_confirm: "only from the act after the keyboard y (api.ts sendGate holds it to the y): the core sends the controller one operator claim with to, whose frames gale-key keys under control local",
  ale_call_cancel: "every other close of an ALE call's question (no, Esc, dropped, refused after the y): the core drops the y; nothing is sent",
} as const satisfies Partial<Record<CoreCall, string>>;

/** The operator's ALE call (the core's docs/api.md, "ALE calls"): its read, and the end of a link. */
export const ALE_CALLS = {
  ale_calls: "BOOK: the calls placed here and their state (calling, linked, failed and why), the links now, and the calls to this station answered or not answered and why, from the station controller's status; labels and addresses only, nothing is written",
  ale_call_release: "BOOK r, only from the act after the keyboard y (api.ts sendGate holds it to the y): the controller keys the TWAS under the call's claim and ends the link",
} as const satisfies Partial<Record<CoreCall, string>>;

/** The steps on the screen (the core's docs/api.md, "Steps"): the one read. */
export const STEP_READS = {
  steps: "STEPS: each step's state (the dummy-load interlock and its age, the last bench key, PTT confirmed, first on-air, who attested, the step held, the next step), from the station controller and gale-key; no call and no frequency; nothing is written",
  roundtrip_status: "STEPS: the round-trip test's last preflight and last run (the harness's summaries under /var/lib/gale-roundtrip, already masked) and gale-roundtrip.service's state; nothing is written",
} as const satisfies Partial<Record<CoreCall, string>>;

/** The round-trip test (ROADMAP 4.1 rule 9): its one change. */
export const ROUNDTRIP_CHANGES = {
  roundtrip_start: "STEPS r, only from the act after the keyboard y (api.ts sendGate: TRAFFIC): the core starts gale-roundtrip.service, which keys both radios into their dummy loads; refused in training, under EMCON and while the dummy load is not confirmed",
} as const satisfies Partial<Record<CoreCall, string>>;

export const WORLD_CHANGES = {
  book_import: 'BOOK I: adds or replaces book entries from CSV typed or pasted on the panel, a world column on each row (18d33ed): asked; the core lists the rows it refused',
  scanner_trim: "MAIN and RADIO T: trims the scan of each service with a trim rule to what its rule keeps, or turns the trim off: asked. The core forwards `trim on|off` to the scanner's control socket; a service with no trim rule and net slots are never trimmed, nothing is transmitted, and the trim stays on until turned off",
} as const satisfies Partial<Record<CoreCall, string>>;

export function isReadOnly(call: string): boolean {
  return (READ_ONLY as readonly string[]).includes(call) || call in READ_ONLY_UNLESS;
}

export { CORE_CALLS };
