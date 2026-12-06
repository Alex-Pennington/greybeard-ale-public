// The stub core's station settings control (dev and tests only): the settings table, the record
// calls, the key tape and the cipher slot, in the core's own shapes (appliance-core 18d33ed and
// the stage 2 services shape, src/appliance-core/docs/api.md, and the handlers in api_ops.cpp and
// ops.cpp where the doc is short). Every value is made up: no real frequency, call sign, address,
// schedule line or key.
//
// settings_list, settings_set, settings_reset, keying_settings: in stub-optable.ts, which mirrors
//   the core's settings.cpp.
// Net schedules ("Net schedules"; api_ops.cpp write_sched):
//   sched_list -> {ok, schedules: [{name, days, time, minutes, roster[], exercise, ncs, note,
//     auto_open, channel, state: upcoming|due|open|none, start?, end?, net?}]}
//   sched_put {name, days, time, minutes?, roster?, exercise?, ncs?, note?, auto_open?, channel?}
//     -> {ok, schedules: [the saved one]}; channel is a designator, never a frequency
//   sched_remove {name} -> {ok}; "no schedule by that name"
// The channel plan ("Station files"; the core keeps labels only, appliance-core 34bf6ef
// api_ops.cpp channel_put): no reply carries a frequency or a mode.
//   channels_list -> {ok, channels: [{name, label, service, world, use, source, ant_rx, ant_tx}]}
//     (its service: the channel's own, else the practice plan's that holds it, else null)
//   channel_put {name, label?, service?, use?, ant_rx?, ant_tx?} -> {ok, name, result:
//     added|replaced|same, use, ant_rx, ant_tx, service, world, label}; an older client's
//     frequency, unit or mode is ignored (never read or stored) and the reply adds ignored[] and
//     note. Left out, label, service, use and each port keep the channel's; label sent empty clears it.
//   channel_remove {name} -> {ok}; "no such channel in the plan"
// The table of record (stage 3; greybeard-ale docs/station-controller.md, "The view and the
// reload", and the core ask written there): the station controller's rows by label, service and
// mode, never a dial. channels_list adds to each plan row `mode`, `in_record` and `held` (true), and
// lists each row of the table the plan does not hold (held false; loadable false for a label that
// is not a designator), with `record` {state, loaded_at, count, refused[], why?}.
//   channels_reload -> {ok, added, replaced, same, moved[{name, from, to}], not_loadable[label],
//     not_in_record[name], names_file{rows, written_at}}; the controller's refusal as the error.
//   A row of the table keeps the table's service (channel_put refuses a change) and is not removed.
// The station book ("Address book", "Services"):
//   book_list -> {ok, entries: [{name, kind, call, ri, ale, members[], note, source, service, world}]}
//   book_put {name, kind?, call?, ri?, ale?, members?, note?, service} -> {ok} (`world` read as
//     `service` for one release; a service with no table is refused)
//   book_remove {name} -> {ok}; "no such name in the book"
// Key tape and cipher slot ("Net keys", "The cipher slot"; unchanged from 6397d05 to 18d33ed):
//   key_import {text} -> {ok, net, tape, added, already, expired, compliance, cnsa2_compliant}
//   key_open {id | text} -> the same, plus from, from_checked
//   key_zeroize {which} (a key's indicator or a whole tape) -> {ok, zeroized}
//   keys_list -> {ok, keys: [{indicator, net, tape, from, until, state, check, cipher, usable,
//     compliance, cnsa2_compliant}]}
//   The CNSA 2.0 label (docs/api.md "Net keys", docs/crypto.md "CNSA 2.0 label"): `compliance` in
//   plain words, `cnsa2_compliant` the same as a bool. Compliant only for a plain tape loaded by
//   hand (key_import) whose "# COMPLIANCE:" line says CNSA 2.0 COMPLIANT; a sealed tape (key_open,
//   a handout's) and a key held before the label are not. A label is only ever lowered.
//   In training these four work on the practice station's keyring and say training: true.
//   cipher_status -> {ok, usable, name, version, builtin, output, key_bytes, source, set_hash, why?}
//   cipher_install {path} -> as cipher_status; cipher_remove -> as cipher_status (pna-aes back in
//   the slot), and with no module installed: ok false, "no installed cipher module". Both are
//   refused in training (the slot is the real station's).
//
// The core has no class on these records (asks 26, 28 and 30 are not in it): no record call is
// refused as locked, sched_put writes no gale-rx schedule file, and the book has no add-heard row.

import type { CoreReply, CoreRequest } from './types';
import { StubOpSettings } from './stub-optable';
import { serviceOfChannel, STATION_LOG, tableOf } from './stub-tables';
import { bookCallOk, bookKey, charsOk, designatorOk, designatorRule, freqLike, labelRule, labelOk, nameOk, parseDays } from './records';

export interface SchedRec { name: string; days: string; time: string; minutes: number; roster: string[]; exercise: boolean; ncs: string; note: string; auto_open: boolean; channel: string }
/**
 * `hz` is a plan file's old frequency column, carried over as the core carries it: only the tuner
 * departure reads it (stub.ts tunerArgs, as the core's tuner_recall does), never a reply. A channel
 * entered here has none: channel_put never takes one.
 */
export interface ChannelRec { name: string; hz?: number; label: string; use: string; source: string; ant_rx: number; ant_tx: number; service?: string }
/** A row of the station controller's table of record, as its `channels` reply gives it: no dial. */
export interface RecordRow { label: string; service: string; mode: string; use?: string; ant_rx?: number; ant_tx?: number }
export const SOURCE_RECORD = 'table of record';
export interface BookRec { name: string; kind: 'station' | 'collective'; call: string; ri: string; ale: string; members: string[]; note: string; source: string; service: string }

/** The core's two labels, in its words (keys.h compliance_text), with the bool beside them. */
export const label = (cnsa2: boolean) => ({ compliance: cnsa2 ? 'CNSA 2.0 compliant' : 'not CNSA 2.0 compliant', cnsa2_compliant: cnsa2 });
/** A held key, as keys_list gives it. */
export interface KeyRec { indicator: string; net: string; tape: string; from: string; until: string; state: string; check: string; cipher: string; usable: boolean; compliance: string; cnsa2_compliant: boolean }
/**
 * The label a tape's text earns by a plain load (keys.cpp earned_compliance, Route::Plain): every
 * "# COMPLIANCE:" line says CNSA 2.0 COMPLIANT, and there is one. A sealed route earns none.
 */
function tapeSaysCompliant(text: string): boolean {
  const said = [...text.matchAll(/^#\s*COMPLIANCE:(.*)$/gim)].map((m) => m[1].trim().toUpperCase());
  return said.length > 0 && said.every((x) => x === 'CNSA 2.0 COMPLIANT');
}

const truthy = (v: string) => ['true', '1', 'Y', 'y', 'yes'].includes(v);

export class StubSettings {
  /** false: a core without these calls (each answers "unknown cmd"). */
  served = true;
  /**
   * true: a careless core that puts made-up frequencies where none belongs (tests only: the
   * no-frequency walk). Rows keyed, labelled or valued like one, refusals naming one, a book note,
   * a schedule note and a channel use holding one. gale-web must show none of them.
   */
  leak = false;
  /** The operator settings table (stub-optable.ts, the core's settings.cpp). */
  op: StubOpSettings;
  /** The practice station's (training on): cipher_install and cipher_remove are refused. */
  practiceStation = false;
  schedules: SchedRec[] = [];
  channels: ChannelRec[] = [];
  /** The station controller's table of record; `controller` false: it is not answering. */
  record: RecordRow[] = [];
  recordAt = '2026-11-29T15:00:00.000Z';
  controller = true;
  /** true: the controller refuses a reload (a claim is held or a send waits). */
  recordBusy = false;
  book: BookRec[] = [];
  /** keys_list's keys (the core's docs/api.md "Net keys"; core-api.json KeyRow). */
  keys: KeyRec[] = [];
  /** The cipher slot (docs/api.md "The cipher slot"). */
  cipher: Record<string, unknown> = StubSettings.builtin();

  static builtin(): Record<string, unknown> {
    return { usable: true, name: 'pna-aes', version: '1', builtin: true, output: 'bytes', key_bytes: 32, source: 'built in', set_hash: 'PRAC-SET-1' };
  }

  constructor(station = 'AAM491') {
    this.op = new StubOpSettings(station);
    this.practice();
  }

  /** Made-up records: no real frequency, call, schedule line or key. */
  practice(): void {
    this.schedules = [
      { name: 'PRACTICE NET', days: 'SUN,MON,TUE,WED,THU,FRI,SAT', time: '0100', minutes: 60, roster: ['PRAC-NCS', 'PRAC-TWO'], exercise: false, ncs: 'PRAC-NCS', note: '', auto_open: true, channel: 'PRAC-B' },
      { name: 'PRACTICE DRILL', days: 'SAT', time: '1400', minutes: 30, roster: [], exercise: true, ncs: '', note: 'practice only', auto_open: false, channel: '' },
    ];
    // Obviously made-up frequencies (repeated digits), as a plan file written before the labels
    // change carries them: for the tuner departure only, never in a reply.
    this.channels = [
      { name: 'PRAC-A', hz: 1_111_000, label: 'PRAC-NET-A', use: 'NET', source: 'entered by hand', ant_rx: 1, ant_tx: 1 },
      { name: 'PRAC-B', hz: 2_222_000, label: '', use: 'SCAN', source: 'entered by hand', ant_rx: 1, ant_tx: 2 },
      { name: 'PRAC-C', hz: 3_333_500, label: '', use: 'SCAN', source: 'frequency card', ant_rx: 2, ant_tx: 1 },
    ];
    // Made-up rows of the station controller's table: one the plan does not hold yet, one whose
    // label is not a designator the core takes. Neither carries a dial.
    const svc = serviceOfChannel('PRAC-A') || STATION_LOG.service;
    this.record = [
      { label: 'PRAC-R', service: svc, mode: 'USB', use: 'NET' },
      { label: 'Prac wide', service: svc, mode: 'LSB' },
    ];
    this.book = [
      { name: 'PRACTICE NCS', kind: 'station', call: 'PRAC-NCS', ri: 'PRACNCS', ale: '', members: [], note: 'net control', source: 'local', service: STATION_LOG.service },
      { name: 'PRACTICE TWO', kind: 'station', call: 'PRAC-TWO', ri: '', ale: 'PRAC2', members: [], note: '', source: 'local', service: STATION_LOG.service },
      { name: 'PRACTICE ALL', kind: 'collective', call: '', ri: '', ale: '', members: ['PRACTICE NCS', 'PRACTICE TWO'], note: '', source: 'local', service: STATION_LOG.service },
    ];
    // Held before the label: not compliant (docs/crypto.md, CNSA 2.0 label).
    this.keys = [{ indicator: 'PRAC1', net: 'PRACTICE-NET', tape: 'PRAC', from: 'PRAC-KM', until: '2099-01-01', state: 'current', check: 'PRAC CHEK', cipher: 'pna-aes', usable: true, ...label(false) }];
  }

  /**
   * Loads a made-up tape (its name from a "TAPE NAME" line, else the next practice name) and gives
   * the reply's tape fields with the label its keys hold here. `sealed`: it came through X25519
   * (key_open, a handout), so not compliant whatever its text says; a key held compliant is lowered.
   */
  loadTape(text: string, sealed: boolean): { net: string; tape: string; added: number; already: number; expired: number; compliance: string; cnsa2_compliant: boolean } {
    const named = /^TAPE ([A-Z0-9-]{1,12})$/m.exec(text.toUpperCase());
    const tape = named ? named[1] : `PRAC${this.keys.length + 1}`;
    const earned = !sealed && tapeSaysCompliant(text);
    const held = this.keys.filter((k) => k.tape === tape);
    if (!held.length) this.keys.push({ indicator: `${tape}01`, net: `${tape}-NET`, tape, from: 'PRAC-KM', until: '2099-01-01', state: 'current', check: 'PRAC CHEK', cipher: 'pna-aes', usable: true, ...label(earned) });
    // Only ever lowered: a key held arriving again keeps its label unless this route lowers it.
    for (const k of held) if (!earned) Object.assign(k, label(false));
    const now = held.length ? held.every((k) => k.cnsa2_compliant) : earned;
    return { net: `${tape}-NET`, tape, added: held.length ? 0 : 1, already: held.length, expired: 0, ...label(now) };
  }

  /** The sitting the core would give a schedule: upcoming, from today's or tomorrow's start (days not read). */
  private sitting(r: SchedRec): Record<string, unknown> {
    const now = Math.floor(Date.now() / 1000);
    const day = Math.floor(now / 86400) * 86400;
    let start = day + Number(r.time.slice(0, 2)) * 3600 + Number(r.time.slice(2)) * 60;
    if (start + r.minutes * 60 <= now) start += 86400;
    return { state: start <= now ? 'due' : 'upcoming', start, end: start + r.minutes * 60, net: '' };
  }

  private schedOut(r: SchedRec): Record<string, unknown> {
    return { name: r.name, days: r.days, time: r.time, minutes: r.minutes, roster: [...r.roster], exercise: r.exercise, ncs: r.ncs, note: r.note, auto_open: r.auto_open, channel: r.channel, service: serviceOfChannel(r.channel) || null, ...this.sitting(r) };
  }

  /** One channel as channels_list gives it: no frequency and no mode. */
  private channelOut(c: ChannelRec): Record<string, unknown> {
    const service = c.service || serviceOfChannel(c.name) || null;
    const rec = this.controller ? this.recordOf(c.name, service ?? '') : undefined;
    return { name: c.name, label: c.label, service, world: service, use: c.use, source: c.source, ant_rx: c.ant_rx, ant_tx: c.ant_tx, mode: rec?.mode ?? null, in_record: !!rec, held: true };
  }

  /** The table of record's row for a designator in a service, or undefined. */
  private recordOf(name: string, service: string): RecordRow | undefined {
    return this.record.find((r) => r.label.toUpperCase() === name && r.service === service);
  }

  /** channels_list's `record`: the table's state, from the controller's channels reply. */
  private recordState(): Record<string, unknown> {
    if (!this.controller) return { state: 'not answering', why: "the station controller isn't answering: the table of record is not shown" };
    return { state: SOURCE_RECORD, loaded_at: this.recordAt, count: this.record.length, refused: [] };
  }

  /** The table's rows the plan does not hold, as channels_list lists them. */
  private recordOnly(): Record<string, unknown>[] {
    if (!this.controller) return [];
    return this.record.filter((r) => !this.channels.some((c) => c.name === r.label.toUpperCase())).map((r) => {
      const name = r.label.toUpperCase();
      const loadable = designatorOk(name);
      return {
        name: loadable ? name : r.label, label: '', service: r.service, world: r.service, use: r.use ?? '', source: SOURCE_RECORD,
        ant_rx: r.ant_rx ?? 1, ant_tx: r.ant_tx ?? 1, mode: r.mode, in_record: true, held: false, loadable,
      };
    });
  }

  /** channels_reload: the controller reads its table again; the plan's label entries follow it. */
  private reload(): CoreReply {
    if (!this.controller) return { ok: false, error: "the station controller isn't answering: nothing reloaded" };
    if (this.recordBusy) return { ok: false, error: 'the station controller: a claim is held or a send waits: reload when the radios are free' };
    let added = 0, replaced = 0, same = 0;
    const moved: { name: string; from: string; to: string }[] = [];
    const notLoadable: string[] = [];
    for (const r of this.record) {
      const name = r.label.toUpperCase();
      if (!designatorOk(name)) { notLoadable.push(r.label); continue; }
      const old = this.channels.find((c) => c.name === name);
      const oldService = old ? old.service || serviceOfChannel(name) : '';
      if (old && oldService && oldService !== r.service) moved.push({ name, from: oldService, to: r.service });
      // A label the operator gave is kept; a row with none takes the designator.
      const rec: ChannelRec = {
        name, ...(old?.hz ? { hz: old.hz } : {}), label: old?.label || (labelOk(name) ? name : ''), use: r.use ?? old?.use ?? '',
        source: SOURCE_RECORD, ant_rx: r.ant_rx ?? old?.ant_rx ?? 1, ant_tx: r.ant_tx ?? old?.ant_tx ?? 1, service: r.service,
      };
      if (!old) { added++; this.channels = [...this.channels, rec]; continue; }
      const unchanged = old.source === SOURCE_RECORD && old.label === rec.label && old.use === rec.use && old.ant_rx === rec.ant_rx && old.ant_tx === rec.ant_tx && oldService === rec.service;
      if (unchanged) { same++; continue; }
      replaced++;
      this.channels = this.channels.map((c) => (c.name === name ? rec : c));
    }
    const notInRecord = this.channels.filter((c) => c.source === SOURCE_RECORD && !this.recordOf(c.name, c.service || serviceOfChannel(c.name))).map((c) => c.name);
    this.recordAt = new Date().toISOString();
    const usb = this.record.filter((r) => r.mode === 'USB' && !/\s/.test(r.label)).length;
    return { ok: true, added, replaced, same, moved, not_loadable: notLoadable, not_in_record: notInRecord, names_file: { rows: usb, written_at: this.recordAt } };
  }

  private training<T extends CoreReply>(r: T): T {
    return this.practiceStation ? { ...r, training: true } : r;
  }

  static readonly CALLS = ['settings_list', 'settings_set', 'settings_reset', 'keying_settings', 'sched_list', 'sched_put', 'sched_remove', 'channels_list', 'channel_put', 'channel_remove',
    'channels_reload', 'book_list', 'book_put', 'book_remove', 'key_import', 'key_open', 'key_zeroize', 'keys_list', 'cipher_status', 'cipher_install', 'cipher_remove'];

  handle(req: CoreRequest): CoreReply | null {
    if (!StubSettings.CALLS.includes(req.cmd)) return null;
    if (!this.served) return { ok: false, error: `unknown cmd ${req.cmd}` };
    const has = (k: string) => req[k] !== undefined && req[k] !== null;
    const s = (k: string) => (has(k) ? String(req[k]).trim() : '');
    switch (req.cmd) {
      case 'settings_list': case 'settings_set': case 'settings_reset': case 'keying_settings':
        this.op.leak = this.leak;
        return this.op.handle(req);
      case 'sched_list': {
        const leaky: SchedRec[] = this.leak ? [{ name: 'LEAKY NET', days: 'MON', time: '0200', minutes: 30, roster: [], exercise: false, ncs: '', note: 'calls on 1111111', auto_open: false, channel: '' }] : [];
        return { ok: true, schedules: [...this.schedules, ...leaky].sort((a, b) => a.name.localeCompare(b.name)).map((x) => this.schedOut(x)) };
      }
      case 'sched_put': {
        const name = bookKey(req.name);
        if (!name) return { ok: false, error: 'name: give the net a name' };
        if (!nameOk(name)) return { ok: false, error: 'name: up to 64 capital letters, digits, spaces and - / .' };
        const days = parseDays(s('days'));
        if ('error' in days) return { ok: false, error: days.error };
        if (!/^([01]\d|2[0-3])[0-5]\d$/.test(s('time'))) return { ok: false, error: 'time: write the start as HHMM in UTC, like 1900' };
        const minutes = s('minutes') === '' ? 60 : Number(s('minutes'));
        if (!Number.isInteger(minutes)) return { ok: false, error: 'minutes must be a number' };
        if (minutes < 5 || minutes > 1440) return { ok: false, error: 'minutes: a net runs 5 to 1440 minutes' };
        if (s('note').length > 80) return { ok: false, error: 'note: keep it to 80 characters' };
        const channel = bookKey(req.channel);
        if (channel && !designatorOk(channel)) return { ok: false, error: "channel: the channel's designator (CH01, P1), never a frequency" };
        const rec: SchedRec = {
          name, days: days.days, time: s('time'), minutes, roster: s('roster').split(',').map(bookKey).filter(Boolean),
          exercise: truthy(s('exercise')), ncs: bookKey(req.ncs), note: s('note'), auto_open: truthy(s('auto_open')), channel,
        };
        const old = this.schedules.findIndex((x) => x.name === name);
        if (old >= 0) this.schedules[old] = rec;
        else this.schedules.push(rec);
        return { ok: true, schedules: [this.schedOut(rec)] };
      }
      case 'sched_remove': {
        const name = bookKey(req.name);
        if (!this.schedules.some((x) => x.name === name)) return { ok: false, error: 'no schedule by that name' };
        this.schedules = this.schedules.filter((x) => x.name !== name);
        return { ok: true };
      }
      case 'channels_list': {
        const leaky = this.leak ? [{ name: 'PRAC-LEAK', label: '', use: '1111.111', source: 'entered by hand', ant_rx: 1, ant_tx: 1, service: null, world: null }] : [];
        return { ok: true, channels: [...this.channels.map((c) => this.channelOut(c)), ...this.recordOnly(), ...leaky], record: this.recordState() };
      }
      case 'channels_reload':
        return this.reload();
      case 'channel_put': {
        // As the core's api_ops.cpp channel_put (34bf6ef): an older client's frequency, unit and
        // mode are ignored, never read or stored, and the reply says which.
        const ignored = ['frequency', 'unit', 'mode'].filter((k) => req[k] !== undefined);
        const name = s('name').toUpperCase();
        const old = this.channels.find((x) => x.name === name);
        let service = '';
        if (has('service') || has('world')) {
          service = (s('service') || s('world')).toLowerCase();
          if (!tableOf(service)) return { ok: false, error: `service: ${service ? `no table for service \`${service}\`` : 'no service named'}` };
        }
        let label = old?.label ?? '';
        if (has('label')) {
          label = s('label').toUpperCase();
          if (label && !labelOk(label)) return { ok: false, error: labelRule() };
        }
        let use = has('use') ? s('use').toUpperCase() : old?.use ?? '';
        if (freqLike(use)) use = '';
        use = use.slice(0, 40);
        const port = (k: 'ant_rx' | 'ant_tx'): number | string => {
          if (!has(k)) return old ? old[k] : 1;
          const v = s(k);
          return v === '' || v === '1' ? 1 : v === '2' ? 2 : `${k}: the tuner port, 1 or 2`;
        };
        const ant_rx = port('ant_rx');
        const ant_tx = port('ant_tx');
        if (typeof ant_rx === 'string') return { ok: false, error: ant_rx };
        if (typeof ant_tx === 'string') return { ok: false, error: ant_tx };
        if (!service && old) service = old.service || serviceOfChannel(name);
        if (!designatorOk(name)) return { ok: false, error: designatorRule() };
        const held = old ? old.service || serviceOfChannel(name) : '';
        if (old && this.controller && this.recordOf(name, held) && service !== held) {
          return { ok: false, error: `channel ${name} is a channel of the table of record, in service ${held}: the table gives its service` };
        }
        if (!service) return { ok: false, error: `channel ${name}: give its service; none is never read as any service` };
        // The plan's old frequency column is carried over unchanged; a new channel has none.
        const rec: ChannelRec = { name, ...(old?.hz ? { hz: old.hz } : {}), label, use, source: 'entered by hand', ant_rx, ant_tx, service };
        const same = !!old && old.use === use && old.ant_rx === ant_rx && old.ant_tx === ant_tx && (old.service || serviceOfChannel(name)) === service && old.label === label;
        if (!same) this.channels = old ? this.channels.map((x) => (x.name === name ? rec : x)) : [...this.channels, rec];
        return {
          ok: true, name, result: same ? 'same' : old ? 'replaced' : 'added', use, ant_rx, ant_tx, service, world: service, label,
          ...(ignored.length ? { ignored, note: "frequency and mode are the station controller's: not stored" } : {}),
        };
      }
      case 'channel_remove': {
        const name = s('name').toUpperCase();
        const gone = this.channels.find((x) => x.name === name);
        if (!gone) return { ok: false, error: 'no such channel in the plan' };
        if (this.controller && this.recordOf(name, gone.service || serviceOfChannel(name))) {
          return { ok: false, error: `channel ${name} is a channel of the table of record: it leaves with the table` };
        }
        this.channels = this.channels.filter((x) => x.name !== name);
        return { ok: true };
      }
      case 'book_list': {
        const leaky: BookRec[] = this.leak ? [{ name: 'LEAKY', kind: 'station', call: 'AAM499', ri: '', ale: '', members: [], note: 'calls on 1111 kHz', source: 'local', service: STATION_LOG.service }] : [];
        // Every entry carries `service`; `world` is the same value for one release (docs/api.md, "Services").
        return { ok: true, entries: [...this.book, ...leaky].sort((a, b) => a.name.localeCompare(b.name)).map((x) => ({ ...x, world: x.service, members: [...x.members] })) };
      }
      case 'book_put': {
        const name = bookKey(req.name);
        const members = s('members').replace(/,/g, ';').split(';').map(bookKey).filter(Boolean);
        const kind = s('kind') ? bookKey(req.kind).toLowerCase() : members.length ? 'collective' : 'station';
        let call = bookKey(req.call);
        const ri = bookKey(req.ri);
        const ale = bookKey(req.ale);
        // `service`, or `world` read as it for one release.
        const service = (s('service') || s('world')).trim().toLowerCase();
        if (!service) return { ok: false, error: 'service: the service of the entry (a table name)' };
        if (!tableOf(service)) return { ok: false, error: `no table for service \`${service}\`` };
        if (!nameOk(name)) return { ok: false, error: 'name: use letters, digits, spaces, - / or ., up to 64' };
        if (s('note').length > 80) return { ok: false, error: 'note: keep it to 80 characters' };
        if (kind === 'station') {
          if (!call) call = name;
          if (!bookCallOk(call)) return { ok: false, error: 'call: 2 to 12 letters, digits or -' };
          if (members.length) return { ok: false, error: 'members: only a collective has members' };
        } else if (kind === 'collective') {
          if (!members.length) return { ok: false, error: 'members: a collective needs at least one' };
          if (members.includes(name)) return { ok: false, error: "members: a collective can't hold itself" };
          call = '';
        } else {
          return { ok: false, error: 'kind: station or collective' };
        }
        if (ri && (ri.length < 3 || ri.length > 12 || !charsOk(ri, '-'))) return { ok: false, error: 'ri: 3 to 12 letters, digits or -' };
        if (ale && (ale.length > 15 || !charsOk(ale, '@?'))) return { ok: false, error: 'ale: up to 15 letters, digits, @ or ?' };
        const rec: BookRec = { name, kind: kind as BookRec['kind'], call, ri, ale, members, note: s('note'), source: 'local', service };
        const old = this.book.findIndex((x) => x.name === name);
        if (old >= 0) this.book[old] = rec;
        else this.book.push(rec);
        return { ok: true };
      }
      case 'book_remove': {
        const name = bookKey(req.name);
        if (!this.book.some((x) => x.name === name)) return { ok: false, error: 'no such name in the book' };
        this.book = this.book.filter((x) => x.name !== name);
        return { ok: true };
      }
      case 'keys_list':
        return this.training({ ok: true, keys: this.keys.map((k) => ({ ...k })) });
      case 'key_import':
      case 'key_open': {
        const text = s('text');
        const id = req.cmd === 'key_open' ? s('id') : '';
        if (!text && !id) return { ok: false, error: req.cmd === 'key_open' ? 'give id (a stored message) or text (the sealed tape)' : 'text: the key tape' };
        if (id && id !== 'PRAC-SEALED-1') return { ok: false, error: `no stored message ${id} holds a sealed tape` };
        const r = { ok: true, ...this.loadTape(text, req.cmd === 'key_open') };
        return this.training(req.cmd === 'key_open' ? { ...r, from: 'PRAC-KM', from_checked: true } : r);
      }
      case 'key_zeroize': {
        const which = s('which').toUpperCase();
        if (!which) return { ok: false, error: "which: a key's indicator, or a whole tape" };
        const gone = this.keys.filter((k) => k.indicator === which || k.tape === which);
        if (!gone.length) return { ok: false, error: `no key or tape ${which} held` };
        this.keys = this.keys.filter((k) => !gone.includes(k));
        return this.training({ ok: true, zeroized: gone.length });
      }
      case 'cipher_status':
        return { ok: true, ...this.cipher };
      case 'cipher_install': {
        if (this.practiceStation) return { ok: false, error: "cipher_install: refused in training: the slot is the real station's" };
        if (!s('path')) return { ok: false, error: 'path: the folder holding the module' };
        if (s('path').includes('bad')) return { ok: false, error: 'the module failed a slot check: set hash does not match' };
        this.cipher = { usable: true, name: 'prac-cipher', version: '2', builtin: false, output: 'bytes', key_bytes: 32, source: 'installed here', set_hash: 'PRAC-SET-2' };
        return { ok: true, ...this.cipher };
      }
      case 'cipher_remove': {
        if (this.practiceStation) return { ok: false, error: "cipher_remove: refused in training: the slot is the real station's" };
        if (this.cipher.builtin === true) return { ok: false, error: 'no installed cipher module' };
        this.cipher = StubSettings.builtin();
        return { ok: true, ...this.cipher };
      }
      default:
        return null;
    }
  }
}
