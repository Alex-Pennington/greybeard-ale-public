// The stub core's operator settings (dev and tests only), mirroring appliance-core's own
// (appliance-core 6397d05: src/settings.cpp make_table, settings_list,
// settings_set; docs/api.md "settings_list, settings_set, settings_reset, keying_settings").
// The rows, groups, gates and replies are the core's; the values are made up.
//
// settings_list {group?, all?} -> {ok, settings[], file}; a row is {key, group, label, type,
//   class, gate, applies, choices?, min?, max?, unit?, value, default, source, pending_restart,
//   help?, warning?}, or for an action row `call` in place of value..pending_restart. Locked
//   rows (host plumbing) only with all "Y".
// settings_set {key, value, confirm?} -> {ok, key, value, changed, applies, restart_needed,
//   also_set[{key, value}]?, keys_made?, fingerprint?, note?}; a gated change without confirm
//   "Y" -> {ok:false, confirm_needed:true, key, value, warning, error}. `key` takes - or _.
// settings_reset {key} -> as settings_set, with the operator's value dropped.
// keying_settings -> {ok, keying: {version, ptt_line, cat_ptt, engineering_readouts, screen_profile, station,
//   updated_at}, file} (no `world`: retired).
// settings_set {key: "services", value: "a b"}: the services worked (group Services), at once and
//   with no gate; the reply adds services[], turned_on[], turned_off[] and controller.

import type { CoreReply, CoreRequest } from './types';

export interface OpRow {
  key: string;
  group: string;
  label: string;
  type: 'text' | 'int' | 'bool' | 'choice' | 'call' | 'list' | 'action';
  choices?: string[];
  min?: number;
  max?: number;
  unit?: string;
  class: 'operator' | 'locked';
  gate: 'none' | 'confirm';
  applies: 'now' | 'restart';
  def: string;
  help?: string;
  warning?: string;
  /** Action rows: the call that sets it. */
  call?: string;
}

const op = (key: string, group: string, label: string, type: OpRow['type'], def: string, help: string): OpRow =>
  ({ key, group, label, type, class: 'operator', gate: 'none', applies: 'restart', def, help });
const num = (key: string, group: string, label: string, min: number, max: number, unit: string, def: string, help: string): OpRow =>
  ({ ...op(key, group, label, 'int', def, help), min, max, ...(unit ? { unit } : {}) });
const pick = (key: string, group: string, label: string, choices: string[], def: string, help: string): OpRow =>
  ({ ...op(key, group, label, 'choice', def, help), choices });
const locked = (key: string, group: string, type: OpRow['type'] = 'text'): OpRow =>
  ({ ...op(key, group, key, type, '', 'Host plumbing: set in appliance.conf, not from the kiosk.'), class: 'locked' });

/** The core's table (settings.cpp make_table), in the kiosk's order. */
export function opTable(): OpRow[] {
  return [
    { ...op('station', 'Station', 'Station call', 'call', '', 'This station\'s call: letters A-Z, digits and -, at most 16.'), gate: 'confirm',
      warning: 'A new call starts its own message store at the next start; the old one is kept. New station keys are made for it: read the new fingerprint to your keymaster by voice.' },
    op('tx-mode', 'Station', 'Modem mode', 'text', '', 'The gale-tx mode the station sends in, like 600S.'),
    { ...op('service-calls', 'Station', 'Service calls', 'action', '', "The calls this station answers to and identifies with in each service whose table names an identity file."), call: 'identity_set' },
    { ...op('cipher', 'Station', 'Cipher', 'action', '', "Install or remove the station's cipher module."), call: 'cipher_install, cipher_remove' },
    { ...op('services', 'Services', 'Services worked', 'list', '', 'The services this station works, from those whose table lets it. A service off has its channels out of the scan and every send of it refused; nothing is ever forwarded or copied between services.'),
      applies: 'now' },
    { ...pick('ptt-line', 'Keying', 'PTT line', ['RTS', 'DTR'], '', "The interface's serial line that keys the radio. It must match switch S1001 in the SCU-17. The radio isn't keyed until this is set."), applies: 'now' },
    { ...op('cat-ptt', 'Keying', 'Key by CAT command', 'bool', 'no', 'Key the radio with a CAT command in place of the PTT line. Off unless you turn it on.'), gate: 'confirm', applies: 'now',
      warning: "CAT keying goes over the CAT line: a kill switch on the PTT line won't stop it." },
    { ...op('engineering-readouts', 'Display', 'Engineering readouts', 'bool', 'no', "Developer and engineer readouts on the operator's screens. Off unless turned on."), applies: 'now' },
    // The screens' profile and language in one row, "<profile>:<lang>" (the core's key, matched with - or _;
    // gale-web's sheet.ts screenRow). A language ships as one more choice; a test-only language is never one.
    { ...pick('screen-profile', 'Display', 'Screens', ['new:en', 'classic:en', 'new:ste'], 'new:en', "The operator screens' profile and language. A language the screens lack shows English."), applies: 'now' },
    op('no-acks', 'Traffic', "Don't answer with ACKs", 'bool', 'no', 'Received messages are not answered with an ACK.'),
    num('max-attempts', 'Traffic', 'Tries before a message fails', 1, 20, '', '3', 'Modem failures before a message is marked failed.'),
    num('ack-timeout', 'Traffic', 'Wait for an ACK', 0, 3600, 's', '120', 'Seconds to wait for an ACK before sending again; 0 never sends again.'),
    num('ack-retries', 'Traffic', 'Sends again without an ACK', 0, 10, '', '2', 'Sends after the first before a message waits as unacked.'),
    num('tx-gap', 'Traffic', 'Quiet time before keying', 0, 120, 's', '6', 'Quiet seconds after any send or receive before the station sends.'),
    op('link-gate', 'Traffic', 'Send only with a link', 'bool', 'no', 'Hold each message until the radio reports a link to its station.'),
    num('link-wait', 'Traffic', 'Give up without a link', 0, 86400, 's', '0', 'With send only with a link: give up on a message after this long; 0 waits.'),
    op('handling', 'Traffic', 'Handling times', 'list', '10,30,180,360', 'Minutes before an unsent FLASH, IMMEDIATE, PRIORITY and ROUTINE message is logged as late (four numbers; 0 turns one off).'),
    num('expire-h', 'Traffic', 'Expire after', 0, 720, 'h', '0', 'Hours after filing that a message still queued, held or unacked expires; 0 never.'),
    num('parts-hold-h', 'Traffic', 'Hold incomplete parts', 0, 720, 'h', '72', 'Hours to hold a message sent in parts for its missing parts; 0 holds forever.'),
    num('parts-resend-per-hour', 'Traffic', 'Parts sent again per hour', 0, 600, '', '12', 'Parts sent again from the resend queue, at most this many an hour; 0 no cap.'),
    pick('raw-rx-log', 'Traffic', 'Keep every burst heard', ['on', 'off'], 'on', 'Keep each burst as heard, one file a day.'),
    ...['db-dir', 'outbox', 'captures', 'gale-dir', 'words', 'own-address', 'store-root', 'keying-file', 'web-root'].map((k) => locked(k, 'Paths')),
    ...['api-port', 'web-port', 's5066-port', 'appa-port'].map((k) => locked(k, 'Ports', 'int')),
    ...['link', 'link-socket', 'tuner-socket', 's5066-peers'].map((k) => locked(k, 'Link')),
    ...['tx-cmd', 'tx-arg', 'advisor', 'advisor-arg'].map((k) => locked(k, 'Programs')),
  ];
}

// No `tx-world`: the row retired (the core's docs/api.md, "Services": a send carries its own service).
const KEYING = new Set(['ptt-line', 'cat-ptt', 'engineering-readouts', 'screen-profile']);

/** The stub core's services worked, as the settings row `services` reads and sets them. */
export interface ServicesHook {
  /** The services a table lets on (the row's choices, and its default). */
  allowed: () => string[];
  worked: () => string[];
  set: (names: string[]) => void;
}

/** The core's settings calls, on made-up values. */
export class StubOpSettings {
  table: OpRow[] = opTable();
  /** Where each value came from, as the core's Start: config, then the operator's (settings_set). */
  config: Record<string, string> = { station: 'AAM491', 'tx-mode': '600S' };
  op: Record<string, string> = {};
  /** The values in force at start: a restart row whose value differs is pending_restart. */
  started: Record<string, string> = {};
  /** The services worked (the stub core sets it): none, and the row says so. */
  services: ServicesHook = { allowed: () => [], worked: () => [], set: () => undefined };
  /** The keying file's writes, and what was written last. */
  keyingWrites = 0;
  /** A careless core that puts made-up frequencies in rows and refusals (tests only). */
  leak = false;
  now: () => number = () => Math.floor(Date.now() / 1000);

  constructor(station = 'AAM491') {
    this.config.station = station;
    for (const r of this.table) this.started[r.key] = this.value(r.key);
  }

  find(key: string): OpRow | undefined {
    const k = key.trim().toLowerCase().replace(/_/g, '-');
    return [...this.table, ...(this.leak ? LEAK_ROWS : [])].find((r) => r.key === k);
  }

  value(key: string, source?: { v: string }): string {
    for (const [m, name] of (key === 'services' ? [] : [[this.op, 'operator'], [this.config, 'config']] as const)) {
      if (Object.hasOwn(m, key)) {
        if (source) source.v = name;
        return m[key];
      }
    }
    if (key === 'services') {
      const w = this.services.worked();
      if (source) source.v = w.join(' ') === this.services.allowed().join(' ') ? 'default' : 'operator';
      return w.join(' ');
    }
    if (source) source.v = 'default';
    return this.find(key)?.def ?? '';
  }

  /** Lock a row, as a core whose table marks it locked would (tests). */
  lock(key: string): void {
    const r = this.find(key);
    if (r) r.class = 'locked';
  }

  keying(): Record<string, unknown> {
    const ptt = this.value('ptt-line');
    return {
      version: 1, ptt_line: ptt === '' ? null : ptt, cat_ptt: this.value('cat-ptt') === 'yes',
      engineering_readouts: this.value('engineering-readouts') === 'yes', screen_profile: this.value('screen-profile'), station: this.value('station'), updated_at: this.now(),
    };
  }

  private row(r: OpRow): Record<string, unknown> {
    const out: Record<string, unknown> = { key: r.key, group: r.group, label: r.label, type: r.type, class: r.class, gate: r.gate, applies: r.applies };
    if (r.choices) out.choices = [...r.choices];
    if (r.key === 'services') out.choices = this.services.allowed();
    if (r.type === 'int') Object.assign(out, { min: r.min, max: r.max });
    if (r.unit) out.unit = r.unit;
    if (r.type === 'action') out.call = r.call;
    else {
      const src = { v: '' };
      const v = this.value(r.key, src);
      Object.assign(out, { value: v, default: r.key === 'services' ? this.services.allowed().join(' ') : r.def, source: src.v, pending_restart: r.applies === 'restart' && this.started[r.key] !== v });
    }
    if (r.help) out.help = r.help;
    if (r.warning) out.warning = r.warning;
    return out;
  }

  /** settings.cpp check: why `v` doesn't fit, or null; the value as the core keeps it in norm. */
  check(r: OpRow, value: string): { norm: string } | { err: string } {
    const v = value.trim();
    if (/["\n\r]/.test(v)) return { err: 'no quotes or line breaks' };
    if (r.type === 'int') {
      if (!/^\d{1,9}$/.test(v)) return { err: `a whole number from ${r.min} to ${r.max}` };
      const n = Number(v);
      if (n < (r.min ?? 0) || n > (r.max ?? 0)) return { err: `from ${r.min} to ${r.max}` };
      return { norm: String(n) };
    }
    if (r.type === 'bool') {
      const l = v.toLowerCase();
      return l === 'yes' || l === 'no' ? { norm: l } : { err: 'yes or no' };
    }
    if (r.type === 'choice') {
      const c = r.choices?.find((x) => x.toLowerCase() === v.toLowerCase());
      return c ? { norm: c } : { err: `one of ${(r.choices ?? []).join(', ')}` };
    }
    if (r.type === 'call') {
      const u = v.toUpperCase();
      return /^[A-Z0-9-]{1,16}$/.test(u) ? { norm: u } : { err: 'letters A-Z, digits and -, at most 16' };
    }
    return { norm: v };
  }

  /**
   * settings_set {key: "services"} (the core's docs/api.md, "Turning a service off and on"): the
   * names to work, spaces or commas; each must have a table that lets it on, else it is refused,
   * naming it, and nothing changes. At once, no gate.
   */
  private setServices(value: string, missing: boolean): CoreReply {
    if (missing) return { ok: false, error: "value: the services to work (settings_list shows each one's range)" };
    const names = [...new Set(value.toLowerCase().split(/[,\s]+/).filter(Boolean))];
    const allowed = this.services.allowed();
    for (const n of names) {
      if (!allowed.includes(n)) return { ok: false, error: `services: the ${n} service's table is not worked on this station: it cannot be turned on` };
    }
    const before = this.services.worked();
    this.services.set(names);
    const now = this.services.worked();
    return {
      ok: true, key: 'services', value: now.join(' '), changed: now.join(' ') !== before.join(' '), applies: 'now', restart_needed: false,
      services: now, turned_on: now.filter((x) => !before.includes(x)), turned_off: before.filter((x) => !now.includes(x)), controller: 'told',
    };
  }

  handle(req: CoreRequest): CoreReply | null {
    const s = (k: string) => (req[k] === undefined || req[k] === null ? '' : String(req[k]));
    if (req.cmd === 'settings_list') {
      const group = s('group').toLowerCase();
      const all = s('all') === 'Y' || s('all') === 'true';
      const rows = [...this.table, ...(this.leak ? LEAK_ROWS : [])].filter((r) => (r.class !== 'locked' || all) && (!group || r.group.toLowerCase() === group));
      return { ok: true, settings: rows.map((r) => this.row(r)), file: 'operator-settings' };
    }
    if (req.cmd === 'keying_settings') return { ok: true, keying: this.keying(), file: 'keying.json' };
    if (req.cmd !== 'settings_set' && req.cmd !== 'settings_reset') return null;
    const reset = req.cmd === 'settings_reset';
    const r = this.find(s('key'));
    if (!r) return { ok: false, error: `key: no setting ${s('key')} (settings_list)` };
    if (r.class === 'locked') return { ok: false, error: `${r.key} is host plumbing: it is set in appliance.conf, not from the kiosk` };
    if (r.type === 'action') return { ok: false, error: `${r.key} is set with ${r.call}` };
    if (this.leak) return { ok: false, error: `${r.key}: the radio is on 1111.111 MHz, refused` };
    if (r.key === 'services') return this.setServices(reset ? this.services.allowed().join(' ') : s('value'), req.value === undefined && !reset);
    let norm = '';
    if (!reset) {
      if (req.value === undefined) return { ok: false, error: 'value: the new value (settings_list shows each one\'s range)' };
      const c = this.check(r, s('value'));
      if ('err' in c) return { ok: false, error: `${r.key}: ${c.err}` };
      norm = c.norm;
    }
    const before = { ...this.op };
    const old = this.value(r.key);
    if (reset) delete this.op[r.key];
    else this.op[r.key] = norm;
    const nowV = this.value(r.key);
    const confirmed = s('confirm') === 'Y' || s('confirm') === 'true';
    const gated = r.gate === 'confirm' && nowV !== old && (r.key !== 'cat-ptt' || nowV === 'yes');
    const also: { key: string; value: string }[] = [];
    if (gated && !confirmed) {
      this.op = before;
      return { ok: false, confirm_needed: true, key: r.key, value: nowV, warning: r.warning || 'This change needs your yes.', error: 'send it again with confirm=Y to set it' };
    }
    const note = '';
    if (KEYING.has(r.key)) this.keyingWrites++;
    return {
      ok: true, key: r.key, value: nowV, changed: nowV !== old, applies: r.applies, restart_needed: r.applies === 'restart' && this.started[r.key] !== nowV,
      ...(also.length ? { also_set: also } : {}),
      ...(r.key === 'station' && nowV !== old && nowV ? { keys_made: true, fingerprint: 'PRAC NEWK EYSF INGR' } : {}),
      ...(note ? { note } : {}),
    };
  }
}

/** A careless core's rows (StubOpSettings.leak): each would show a made-up frequency if drawn. */
const LEAK_ROWS: OpRow[] = [
  { ...op('dial-hz', 'Traffic', 'Dial', 'int', '1111111', ''), min: 0, max: 9 },
  { ...op('net-qrg', 'Traffic', 'Net channel', 'int', '1111', ''), unit: 'kHz', min: 0, max: 9999 },
  op('calling', 'Traffic', 'Calling 1.111 MHz', 'text', 'x', ''),
  op('spot', 'Traffic', 'Spot', 'text', '11.1111', ''),
  { ...op('spot-unit', 'Traffic', 'Spot', 'int', '11', ''), unit: 'MHz', min: 0, max: 99 },
  { ...pick('band', 'Traffic', 'Band', ['1111 kHz', 'off'], 'off', '') },
  // Not a frequency: it is drawn, and its refusal (which names one) must not be.
  pick('leak-plain', 'Traffic', 'Plain row', ['a', 'b'], 'a', ''),
];
