// The asked changes of SETTINGS, SCHEDULE, CHANNELS, BOOK, STATION and the key tape on KEYS
// (the design of 2026-11-26; the core's shapes at appliance-core 18d33ed). Each is one question with a keyboard y. A row's
// gate says how strong (rows.ts GATE_WORDS):
//  - none: one question;
//  - confirm: the value, name or word typed on the panel first (ConfirmSpec.typed), then y;
//  - traffic: as confirm, and the traffic gate too (pinned route, never in training).
// settings_set carries a check, inside the question's own flight: the row is read again, and a
// row that is locked now, or gone, stops the question (calls.ts TRAFFIC_UNLESS_SAID). A locked row
// never reaches here: the screens refuse it with the core's reason first.
//
// No question, note or error here names a frequency: CHANNELS' typed frequency stays in its own
// box on that screen, never in the question or the line after it, and no reply carries one.

import type { Api } from '../../core/api';
import type { ConfirmSpec } from '../../confirm/controller';
import { safeText } from '../rxlog/rx';
import { callList } from '../../core/addresses';
import { servicesOf } from '../../core/services';
import { failText, gateWords, settingsOf, valueProblem, valueText, type Setting } from './rows';
import { t } from '../../sheet';

export type Ask = (spec: ConfirmSpec) => void;
type Done = { text: string; error?: boolean };

/** settings_set's check: the row read again; locked or gone now stops the question. */
function rowCheck(api: Api, s: Setting, value: string) {
  return async (): Promise<{ ok: true } | { ok: false; text: string; error?: boolean }> => {
    const r = await api.settings_list({ group: s.group });
    if (!r.ok) return { ok: false, text: failText(r, t('act.refused.set'), t('act.what.read')), error: true };
    const now = settingsOf(r).find((x) => x.key === s.key);
    if (!now) return { ok: false, text: t('act.set.gone', { label: s.label }), error: true };
    const bad = valueProblem(now, value);
    if (bad) return { ok: false, text: t('act.set.refused', { why: bad }), error: true };
    if (now.gate !== s.gate) return { ok: false, text: t('act.set.gate-changed', { label: s.label }), error: true };
    return { ok: true };
  };
}

const appliesLine = (s: Setting) => t(s.applies === 'now' ? 'act.applies.now' : 'act.applies.restart');

const setLines = (s: Setting, value: string) => [
  t('act.set.becomes', { label: s.label, now: valueText(s), next: valueText({ value, unit: s.unit }) }),
  appliesLine(s),
  // A gated row's warning, in the core's own words (settings_list's `warning`).
  ...(s.warning && s.gate !== 'none' ? [t('act.core-says', { warning: s.warning })] : []),
  t('act.set.gate', { gate: gateWords(s.gate) }),
];

/**
 * The line after settings_set's or settings_reset's reply (docs/api.md, 6397d05): applies,
 * restart_needed, also_set, keys_made and fingerprint for a new station call, note. A reply of
 * confirm_needed (the core wanted a yes this question did not carry) says the core's warning.
 */
function setDone(r: Awaited<ReturnType<Api['settings_set']>>, s: Setting, value: string, after: () => void, reset = false): Done {
  after();
  if (!r.ok && r.confirm_needed === true) {
    return { text: t('act.set.yes-first', { warning: safeText(r.warning ?? t('act.set.needs-yes')) }), error: true };
  }
  if (!r.ok) return { text: failText(r, reset ? t('act.refused.reset') : t('act.refused.set'), reset ? t('act.what.reset') : t('act.what.set')), error: true };
  const parts = [t(reset ? 'act.set.is-reset' : 'act.set.is', { label: s.label, value: valueText({ value: safeText(r.value ?? value), unit: s.unit }) })];
  if (r.changed === false) parts[0] += t('act.set.already');
  parts.push(r.restart_needed === true ? t('act.set.restart') : r.applies === 'now' ? t('act.set.now') : t('act.set.kept'));
  if (Array.isArray(r.also_set) && r.also_set.length) {
    const also = (r.also_set as unknown[]).map((x) => (x && typeof x === 'object' ? `${safeText((x as Record<string, unknown>).key)} ${safeText((x as Record<string, unknown>).value)}` : safeText(x))).join(', ');
    parts.push(t('act.set.also', { also }));
  }
  if (r.keys_made === true || r.fingerprint) parts.push(t('act.set.keys-made', { fingerprint: safeText(r.fingerprint ?? '?') }));
  if (r.note) parts.push(safeText(r.note));
  return { text: parts.join('; ') };
}

/** Set one setting to `value`, by its gate. A gated row is sent with confirm Y: the typed yes. */
export function askSet(ask: Ask, api: Api, s: Setting, value: string, after: () => void, say: (t: string, e?: boolean) => void): void {
  const bad = valueProblem(s, value);
  if (bad) return say(t('act.set.refused', { why: bad }), true);
  if (s.gate === 'traffic') {
    ask({
      title: t('act.set.title', { label: s.label }),
      gate: 'traffic',
      typed: value,
      check: rowCheck(api, s, value),
      lines: () => [...setLines(s, value), t('act.set.traffic')],
      question: t('act.type.set', { word: value }),
      refused: t('act.refused.set'),
      act: async () => setDone(await api.settings_set({ key: s.key, value, confirm: 'Y' }), s, value, after),
    });
    return;
  }
  ask({
    title: t('act.set.title', { label: s.label }),
    notTraffic: "the row's gate is none or confirm: the core's settings table says it queues nothing",
    typed: s.gate === 'confirm' ? value : undefined,
    check: rowCheck(api, s, value),
    lines: () => setLines(s, value),
    question: s.gate === 'confirm' ? t('act.type.set', { word: value }) : t('act.set.ask'),
    refused: t('act.refused.set'),
    act: async () => setDone(await api.settings_set(s.gate === 'confirm' ? { key: s.key, value, confirm: 'Y' } : { key: s.key, value }), s, value, after),
  });
}

/** r: drop the operator's value (settings_reset), so the config's or the default stands; by the row's gate. */
export function askReset(ask: Ask, api: Api, s: Setting, after: () => void, say: (t: string, e?: boolean) => void): void {
  const bad = valueProblem(s, s.value);
  if (bad && (s.locked || s.type === 'action')) return say(t('act.reset.refused', { why: bad }), true);
  if (s.source !== 'operator') return say(t('act.reset.no-value', { label: s.label, source: s.source || t('act.reset.default') }));
  const gated = s.gate !== 'none';
  ask({
    title: t('act.reset.title', { label: s.label }),
    typed: gated ? 'RESET' : undefined,
    lines: () => [
      t('act.reset.drops', { label: s.label, now: valueText(s), stands: s.def ? t('act.reset.stands-def', { def: valueText({ value: s.def, unit: s.unit }) }) : t('act.reset.stands-config') }),
      appliesLine(s),
      ...(s.warning && gated ? [t('act.core-says', { warning: s.warning })] : []),
    ],
    question: gated ? t('act.reset.type', { word: 'RESET' }) : t('act.reset.ask'),
    refused: t('act.refused.reset'),
    act: async () => setDone(await api.settings_reset(gated ? { key: s.key, confirm: 'Y' } : { key: s.key }), s, s.def, after, true),
  });
}

// ---- SCHEDULE ----------------------------------------------------------------------------------

/** One net schedule as sched_put takes it (docs/api.md "Net schedules"). `roster` is a comma list. */
export interface Slot { name: string; days: string; time: string; minutes: number; channel: string; roster: string; ncs: string; exercise: boolean; note: string; auto_open: boolean }

export function askSchedPut(ask: Ask, api: Api, slot: Slot, isNew: boolean, after: () => void): void {
  ask({
    title: t('act.sched.title', { name: slot.name }),
    lines: () => [
      isNew ? t('act.sched.add', { name: slot.name }) : t('act.sched.change', { name: slot.name }),
      t('act.sched.when', { days: slot.days, time: slot.time, minutes: slot.minutes, channel: slot.channel || t('act.sched.no-channel'), ncs: slot.ncs ? t('act.sched.ncs', { ncs: slot.ncs }) : '', exercise: slot.exercise ? t('act.sched.exercise') : '' }),
      t('act.sched.roster', { roster: slot.roster || t('act.none'), opens: slot.auto_open ? t('act.sched.opens-auto') : t('act.sched.opens-hand') }),
      t('act.nothing-keyed'),
    ],
    question: isNew ? t('act.ask.add') : t('act.ask.change'),
    refused: t('act.refused.saved'),
    act: async () => {
      const r = await api.sched_put({
        name: slot.name, days: slot.days, time: slot.time, minutes: slot.minutes, channel: slot.channel, roster: slot.roster, ncs: slot.ncs,
        exercise: slot.exercise, note: slot.note, auto_open: slot.auto_open,
      });
      after();
      if (r.ok) return { text: t(isNew ? 'act.sched.added' : 'act.sched.saved', { name: slot.name }) };
      return { text: failText(r, t('act.refused.saved'), t('act.what.saved')), error: true };
    },
  });
}

export function askSchedRemove(ask: Ask, api: Api, name: string, after: () => void): void {
  ask({
    title: t('act.sched.title', { name }),
    lines: () => [t('act.sched.remove', { name }), t('act.sched.stays-open')],
    question: t('act.ask.remove'),
    refused: t('act.refused.removed'),
    act: async () => {
      const r = await api.sched_remove(name);
      after();
      if (r.ok) return { text: t('act.sched.removed', { name }) };
      return { text: failText(r, t('act.refused.removed'), t('act.what.removed')), error: true };
    },
  });
}

// ---- CHANNELS ----------------------------------------------------------------------------------

/** One channel as channel_put takes it (appliance-core 34bf6ef): its label entry, no frequency and no mode. */
export interface ChannelEdit { name: string; label: string; use: string; ant_rx: number; ant_tx: number; service: string }

/**
 * Add or change a channel's label entry. A new channel, or one whose transmit antenna changes, is
 * gate confirm (the settings design's gate on a channel's transmit antenna): the designator typed
 * first. Any other change is one y. Nothing here carries a frequency or a mode: the station
 * controller's channel table holds them.
 */
export function askChannelPut(ask: Ask, api: Api, c: ChannelEdit, old: { ant_tx: number } | null, after: () => void): void {
  const typed = old === null || old.ant_tx !== c.ant_tx ? c.name : undefined;
  ask({
    title: t('act.chan.title', { name: c.name }),
    typed,
    lines: () => [
      old === null ? t('act.chan.add', { name: c.name }) : t('act.chan.change', { name: c.name }),
      t('act.chan.line', { label: c.label || t('act.none'), use: c.use || t('act.none'), rx: c.ant_rx, tx: c.ant_tx, was: old && old.ant_tx !== c.ant_tx ? t('act.chan.was', { was: old.ant_tx }) : '', service: c.service }),
      t('act.chan.table'),
    ],
    question: typed ? t('act.type.save', { word: c.name }) : t('act.ask.save'),
    refused: t('act.refused.saved'),
    act: async () => {
      const r = await api.channel_put({ name: c.name, label: c.label, use: c.use, ant_rx: c.ant_rx, ant_tx: c.ant_tx, service: c.service });
      if (!r.ok) return { text: failText(r, t('act.refused.saved'), t('act.what.saved')), error: true };
      after();
      const what = r.result === 'added' ? t('act.chan.result.added') : r.result === 'same' ? t('act.chan.result.same') : t('act.chan.result.saved');
      return { text: t('act.chan.result', { name: c.name, what }) };
    },
  });
}

export function askChannelRemove(ask: Ask, api: Api, name: string, after: () => void): void {
  ask({
    title: t('act.chan.title', { name }),
    lines: () => [t('act.chan.remove', { name }), t('act.chan.remove-note')],
    question: t('act.ask.remove'),
    refused: t('act.refused.removed'),
    act: async () => {
      const r = await api.channel_remove(name);
      after();
      if (r.ok) return { text: t('act.chan.removed', { name }) };
      return { text: failText(r, t('act.refused.removed'), t('act.what.removed')), error: true };
    },
  });
}

const names = (v: unknown): string[] =>
  Array.isArray(v) ? v.map((x) => safeText(typeof x === 'object' && x ? (x as Record<string, unknown>).name : x)).filter(Boolean) : [];
const count = (v: unknown): number => (typeof v === 'number' && Number.isFinite(v) && v >= 0 ? Math.floor(v) : 0);

/**
 * The reload's reply as one line (the core's docs/api.md, `channels_reload`): counts and
 * designators only, every text through safeText. No frequency is in the reply.
 */
export function reloadText(r: Record<string, unknown>): string {
  const parts = [t('act.reload.counts', { added: count(r.added), changed: count(r.replaced), same: count(r.same) })];
  const moved = names(r.moved);
  if (moved.length) parts.push(t('act.reload.moved', { names: moved.join(' ') }));
  const notLoadable = names(r.not_loadable);
  if (notLoadable.length) parts.push(t('act.reload.not-loadable', { names: notLoadable.join(' ') }));
  const gone = names(r.not_in_record);
  if (gone.length) parts.push(t('act.reload.gone', { names: gone.join(' ') }));
  const nf = r.names_file as Record<string, unknown> | null | undefined;
  if (nf && typeof nf === 'object') parts.push(t('act.reload.naming', { rows: count(nf.rows) }));
  return parts.join('; ');
}

/** The operator's reload of the channel table of record: one y. Nothing is keyed, nothing is sent. */
export function askChannelsReload(ask: Ask, api: Api, after: () => void): void {
  ask({
    title: t('act.reload.title'),
    lines: () => [t('act.reload.l1'), t('act.reload.l2'), t('act.reload.l3'), t('act.reload.l4')],
    question: t('act.reload.ask'),
    refused: t('act.refused.reloaded'),
    act: async () => {
      const r = await api.channels_reload();
      after();
      if (!r.ok) return { text: failText(r, t('act.refused.reloaded'), t('act.what.reloaded')), error: true };
      return { text: reloadText(r as Record<string, unknown>) };
    },
  });
}

// ---- BOOK --------------------------------------------------------------------------------------

/** One book entry as book_put takes it (docs/api.md "Address book", "Services"). `members` is a ; list. */
export interface Entry { name: string; kind: 'station' | 'collective'; call: string; ri: string; ale: string; members: string; note: string; service: string }

/**
 * Add or change an entry. One moved between services is typed first (gate confirm). The entry's
 * service is where a message to it goes (the core's docs/api.md, "Services"): a message takes the
 * service of its destination's book entry, and one of another service is refused as a crossing.
 * The question says so, for the entry's own service. `nameOf`: a service's display name.
 */
export function askBookPut(ask: Ask, api: Api, e: Entry, old: { service: string } | null, nameOf: (service: string) => string, after: () => void): void {
  const moved = old !== null && old.service !== e.service;
  const typed = moved ? e.name : undefined;
  const who = e.kind === 'collective' ? t('act.book.who-collective', { members: e.members.split(';').filter(Boolean).join(', ') }) : t('act.book.who-station', { call: e.call || e.name, ri: e.ri ? t('act.book.ri', { ri: e.ri }) : '', ale: e.ale ? t('act.book.ale', { ale: e.ale }) : '' });
  ask({
    title: t('act.book.title', { name: e.name }),
    typed,
    lines: () => [
      old ? t('act.book.change', { name: e.name }) : t('act.book.add', { name: e.name }),
      t('act.book.who', { who, note: e.note ? t('act.book.note', { note: e.note }) : '' }),
      t('act.book.service', { service: nameOf(e.service), was: moved ? t('act.book.was', { was: nameOf(old!.service) || t('act.none') }) : '' }),
    ],
    question: typed ? t('act.type.save', { word: e.name }) : old ? t('act.ask.change') : t('act.ask.add'),
    refused: t('act.refused.saved'),
    act: async () => {
      const r = await api.book_put({
        name: e.name, kind: e.kind, ...(e.kind === 'station' ? { call: e.call, ri: e.ri, ale: e.ale } : { members: e.members }), note: e.note, service: e.service,
      });
      after();
      if (r.ok) return { text: t(old ? 'act.book.saved' : 'act.book.added', { name: e.name }) };
      return { text: failText(r, t('act.refused.saved'), t('act.what.saved')), error: true };
    },
  });
}

/**
 * BOOK I (appliance-core 18d33ed): add or replace entries from CSV, with a service column. One
 * question naming how many rows; the core says how many it took, which rows it refused (by line)
 * and which columns it left out.
 */
export function askBookImport(ask: Ask, api: Api, csv: string, after: () => void): void {
  const rows = csv.replace(/\r/g, '').split('\n').filter((l) => l.trim() !== '').length - 1;
  ask({
    title: t('act.import.title'),
    lines: () => [t(rows === 1 ? 'act.import.line.one' : 'act.import.line', { n: Math.max(0, rows) })],
    question: t('act.import.ask'),
    refused: t('act.refused.imported'),
    act: async () => {
      const r = await api.book_import({ csv, source: 'gale-web' });
      after();
      if (!r.ok) return { text: failText(r, t('act.refused.imported'), t('act.what.imported')), error: true };
      const errs = Array.isArray(r.errors) ? (r.errors as { line?: unknown; error?: unknown }[]) : [];
      const dropped = Array.isArray(r.dropped_columns) ? (r.dropped_columns as unknown[]).map(safeText) : [];
      const bits = [t('act.import.done', { n: String(r.imported ?? 0) })];
      if (errs.length) bits.push(t('act.import.refused', { lines: errs.map((e) => t('act.import.line-err', { line: String(e.line ?? '?'), err: safeText(e.error) })).join(', ') }));
      if (dropped.length) bits.push(t('act.import.dropped', { columns: dropped.join(', ') }));
      return { text: bits.join('; '), error: errs.length > 0 };
    },
  });
}

export function askBookRemove(ask: Ask, api: Api, name: string, after: () => void): void {
  ask({
    title: t('act.book.title', { name }),
    lines: () => [t('act.book.remove', { name })],
    question: t('act.ask.remove'),
    refused: t('act.refused.removed'),
    act: async () => {
      const r = await api.book_remove(name);
      after();
      if (r.ok) return { text: t('act.book.removed', { name }) };
      return { text: failText(r, t('act.refused.removed'), t('act.what.removed')), error: true };
    },
  });
}

// ---- KEYS: the key tape and the cipher slot (ask 31; v1.9: operator, behind a typed confirm) ----
// Shapes from the core's docs/api.md ("Net keys", "The cipher slot"). No question, note or error
// here draws a tape's text: it is key material. The result names the CNSA 2.0 label the tape's
// keys hold here, `compliance` as the core words it, beside the tape.

const tapeLine = (r: Record<string, unknown>) => {
  const n = (k: string) => (typeof r[k] === 'number' ? r[k] as number : 0);
  const label = typeof r.compliance === 'string' && r.compliance ? t('act.keys.compliance', { label: safeText(r.compliance) }) : '';
  return t('act.keys.tape', {
    tape: r.tape ? t('act.keys.tape-named', { tape: safeText(r.tape) }) : t('act.keys.tape-bare'), net: r.net ? t('act.keys.for', { net: safeText(r.net) }) : '', label,
    added: n('added'), already: n('already'), expired: n('expired'),
  });
};

export function askKeyImport(ask: Ask, api: Api, text: string, after: () => void): void {
  ask({
    title: t('act.keys.load.title'),
    typed: 'LOAD',
    lines: () => [t('act.keys.load.l1', { n: text.split('\n').length }), t('act.keys.load.l2')],
    question: t('act.keys.load.type', { word: 'LOAD' }),
    refused: t('act.refused.loaded'),
    act: async () => {
      const r = await api.key_import(text);
      after();
      if (r.ok) return { text: t('act.keys.loaded', { tape: tapeLine(r) }) };
      return { text: failText(r, t('act.refused.loaded'), t('act.what.loaded')), error: true };
    },
  });
}

/** O: a sealed tape, by the stored message holding it (`id`) or its pasted text. */
export function askKeyOpen(ask: Ask, api: Api, from: { id: string } | { text: string }, after: () => void): void {
  ask({
    title: t('act.keys.open.title'),
    typed: 'OPEN',
    lines: () => ['id' in from ? t('act.keys.open.l1-id', { id: from.id }) : t('act.keys.open.l1-text'),
      t('act.keys.open.l2')],
    question: t('act.keys.open.type', { word: 'OPEN' }),
    refused: t('act.refused.opened'),
    act: async () => {
      const r = await api.key_open(from);
      after();
      if (r.ok) return { text: t('act.keys.opened', { tape: tapeLine(r), from: r.from ? t(r.from_checked === true ? 'act.keys.opened-from-checked' : 'act.keys.opened-from-unchecked', { from: safeText(r.from) }) : '' }) };
      // A long tape with parts missing (docs/api.md "Net keys"): what is held and what is not.
      const parts = Array.isArray(r.missing_parts) ? t('act.keys.missing', {
        tag: safeText(r.tag ?? '?'), from: r.from ? t('act.keys.missing-from', { from: safeText(r.from) }) : '', have: typeof r.have === 'number' ? r.have : '?', parts: typeof r.parts === 'number' ? r.parts : '?',
        missing: (r.missing_parts as unknown[]).map((x) => safeText(x)).join(', '),
      }) : '';
      return { text: `${failText(r, t('act.refused.opened'), t('act.what.opened'))}${parts}`, error: true };
    },
  });
}

/** Z: wipe one key (its indicator) or a whole tape; the indicator or tape is typed again. */
export function askKeyZeroize(ask: Ask, api: Api, which: string, after: () => void): void {
  ask({
    title: t('act.keys.zero.title', { which }),
    typed: which,
    lines: () => [t('act.keys.zero.l1', { which }), t('act.keys.zero.l2')],
    question: t('act.keys.zero.type', { word: which }),
    refused: t('act.refused.zeroized'),
    act: async () => {
      const r = await api.key_zeroize(which);
      after();
      if (r.ok) return { text: t('act.keys.zeroized', { which, wiped: typeof r.zeroized === 'number' ? t('act.keys.wiped', { n: r.zeroized }) : '' }) };
      return { text: failText(r, t('act.refused.zeroized'), t('act.what.zeroized')), error: true };
    },
  });
}

const slotLine = (r: Record<string, unknown>) => t('act.cipher.slot', {
  name: safeText(r.name ?? '?'), version: r.version ? ` ${safeText(r.version)}` : '', builtin: r.builtin === true ? t('act.cipher.builtin') : '', usable: r.usable === false ? t('act.cipher.not-usable') : '',
});

export function askCipherInstall(ask: Ask, api: Api, path: string, after: () => void): void {
  ask({
    title: t('act.cipher.install.title'),
    typed: 'INSTALL',
    lines: () => [t('act.cipher.install.l1'), t('act.cipher.install.l2')],
    question: t('act.cipher.install.type', { word: 'INSTALL' }),
    refused: t('act.refused.installed'),
    act: async () => {
      const r = await api.cipher_install(path);
      after();
      if (r.ok) return { text: t('act.cipher.slot-line', { slot: slotLine(r) }) };
      return { text: failText(r, t('act.refused.installed'), t('act.what.installed')), error: true };
    },
  });
}

export function askCipherRemove(ask: Ask, api: Api, now: string, after: () => void): void {
  ask({
    title: t('act.cipher.remove.title'),
    typed: 'REMOVE',
    lines: () => [t('act.cipher.remove.l1', { now: now || t('act.cipher.installed') }), t('act.cipher.remove.l2')],
    question: t('act.cipher.remove.type', { word: 'REMOVE' }),
    refused: t('act.refused.removed'),
    act: async () => {
      const r = await api.cipher_remove();
      after();
      if (r.ok) return { text: t('act.cipher.slot-line', { slot: slotLine(r) }) };
      return { text: failText(r, t('act.refused.removed'), t('act.what.removed')), error: true };
    },
  });
}

// ---- A service's own calls (station design v1.9; each service's identity file) -------------

/**
 * The typed calls, or why not: identity_set's own rule (core/addresses.ts callList: 1 to 15 of
 * A-Z, 0-9 and @, up to 32). `name`: the service's display name, for the words.
 */
export function callsOf(text: string, name = ''): string[] | string {
  const what = name ? t('act.ident.what', { name }) : t('act.ident.what-bare');
  const list = callList(text, what);
  if (typeof list === 'string') return list;
  if (!list.length) return t('act.ident.type', { what });
  return list;
}

/** Set this station's calls in one service: its identity file, then reload-identity. */
export function askIdentitySet(ask: Ask, api: Api, svc: { service: string; name: string; listenOnlyWithoutCall?: boolean }, calls: string[], after: (written: boolean) => void): void {
  const joined = calls.join(' ');
  ask({
    title: t('act.ident.title', { name: svc.name, call: calls[0] }),
    typed: calls[0],
    lines: () => [
      t('act.ident.becomes', { name: svc.name, calls: calls.join(', ') }),
      t('act.ident.writes', { name: svc.name }),
      ...(svc.listenOnlyWithoutCall ? [t('act.ident.listen-only', { name: svc.name })] : []),
    ],
    question: t('act.type.set', { word: calls[0] }),
    refused: t('act.refused.set'),
    act: async () => {
      const r = await api.identity_set(svc.service, joined);
      after(r.ok && r.training !== true && r.written !== false);
      if (!r.ok) return { text: failText(r, t('act.refused.set'), t('act.what.set')), error: true };
      // In training the core writes nothing (ask 39): said plainly, as a refusal.
      if (r.training === true || r.written === false) return { text: t('act.ident.training', { note: r.note ? t('act.note', { note: safeText(r.note) }) : '' }), error: true };
      const got = Array.isArray(r.addresses) ? (r.addresses as unknown[]).map((x) => safeText(x)).join(', ') : calls.join(', ');
      const scanner = r.scanner_reloaded === true ? t('act.ident.scanner-has') : t('act.ident.scanner-not-told', { note: r.note ? t('act.note', { note: safeText(r.note) }) : '' });
      const err = r.scanner_own_error ? t('act.ident.scanner-says', { err: safeText(r.scanner_own_error) }) : '';
      return { text: t('act.ident.set', { name: svc.name, got, scanner, err }), error: r.scanner_reloaded !== true || !!err };
    },
  });
}

// ---- The services worked (the core's docs/api.md, "Turning a service off and on") ------------

/**
 * Turn services off and on: settings_set {key: "services", value} with the names to work. It
 * applies now and keys nothing (the core gives the row no gate); asked with a plain y, as every
 * change is. Only a service whose table lets it on (`can_turn_on`) can be named; the core refuses
 * any other, naming it, and nothing changes.
 */
export function askServices(ask: Ask, api: Api, list: readonly { service: string; name: string; worked: boolean; canTurnOn: boolean }[], want: ReadonlySet<string>, after: () => void, say: (t: string, e?: boolean) => void): void {
  const bad = list.filter((x) => want.has(x.service) && !x.canTurnOn);
  if (bad.length) return say(t('act.svc.cant-on', { names: bad.map((x) => x.name).join(', ') }), true);
  const on = list.filter((x) => want.has(x.service) && !x.worked);
  const off = list.filter((x) => !want.has(x.service) && x.worked);
  if (!on.length && !off.length) return say(t('act.svc.as-picked'));
  const value = list.filter((x) => want.has(x.service)).map((x) => x.service).join(' ');
  const name = (k: string) => list.find((x) => x.service === k)?.name ?? safeText(k);
  ask({
    title: t('act.svc.title'),
    notTraffic: 'turning a service off or on keys nothing: the core gives the row no gate',
    // Inside the question's flight: the list again, so a service the table no longer lets on, or a
    // list that changed since it was read, stops the question.
    check: async () => {
      const r = await api.services_list();
      if (!r.ok) return { ok: false, text: failText(r, t('act.refused.set'), t('act.what.read-services')), error: true };
      const now = servicesOf(r);
      const gone = [...want].filter((k) => !now.some((x) => x.service === k && x.canTurnOn));
      if (gone.length) return { ok: false, text: t('act.svc.cant-on-now', { names: gone.map(name).join(', ') }), error: true };
      if (now.filter((x) => x.worked).map((x) => x.service).join(' ') !== list.filter((x) => x.worked).map((x) => x.service).join(' ')) {
        return { ok: false, text: t('act.svc.changed'), error: true };
      }
      return { ok: true };
    },
    lines: () => [
      ...(on.length ? [t('act.svc.turned-on', { names: on.map((x) => x.name).join(', ') })] : []),
      ...(off.length ? [t('act.svc.turned-off', { names: off.map((x) => x.name).join(', ') })] : []),
      t('act.svc.works', { names: list.filter((x) => want.has(x.service)).map((x) => x.name).join(', ') || t('act.svc.works-none') }),
    ],
    question: t('act.set.ask'),
    refused: t('act.refused.set'),
    act: async () => {
      const r = await api.settings_set({ key: 'services', value });
      after();
      if (!r.ok) return { text: failText(r, t('act.refused.set'), t('act.what.set')), error: true };
      const names = (v: unknown) => (Array.isArray(v) ? (v as unknown[]).map((x) => name(String(x))).join(', ') : '');
      const parts = [t('act.svc.worked', { names: names(r.services) || t('act.none') })];
      if (names(r.turned_on)) parts.push(t('act.svc.on', { names: names(r.turned_on) }));
      if (names(r.turned_off)) parts.push(t('act.svc.off', { names: names(r.turned_off) }));
      const told = r.controller === 'told';
      parts.push(told ? t('act.svc.told') : t('act.svc.not-told', { why: safeText(r.controller ?? t('act.svc.no-word')) }));
      return { text: parts.join('; '), error: !told };
    },
  });
}

/**
 * SETTINGS e: radio silence (EMCON) ON or OFF (the core's docs/api.md, "emcon"; 141B D.5.2.7, the standard's
 * radio silence). Each way is one question with the keyboard y. ON: nothing is sent, acks included, and every
 * standing grant is revoked, in the core and at gale-key and the station controller. OFF: the queue goes out again;
 * no grant comes back by itself.
 */
export const emconOnLines = () => [t('act.emcon.on.l1'), t('act.emcon.on.l2'), t('act.emcon.on.l3')];
export const emconOffLines = () => [t('act.emcon.off.l1'), t('act.emcon.off.l2')];

export function askEmcon(ask: Ask, api: Api, on: boolean, after: () => void): void {
  ask({
    title: on ? t('act.emcon.off.title') : t('act.emcon.on.title'),
    notTraffic: on
      ? 'turning radio silence off queues nothing and grants nothing: what goes was asked with its own y'
      : 'turning radio silence on keys nothing: it stops every send and revokes every standing grant',
    lines: () => (on ? emconOffLines() : emconOnLines()),
    question: on ? t('act.emcon.off.ask') : t('act.emcon.on.ask'),
    refused: on ? t('act.emcon.off.refused') : t('act.emcon.on.refused'),
    act: async () => {
      const r = await api.emcon(!on);
      after();
      if (!r.ok) return { text: failText(r, on ? t('act.emcon.off.refused') : t('act.emcon.on.refused'), on ? t('act.emcon.off.what') : t('act.emcon.on.what')), error: true };
      return r.emcon === true
        ? { text: t('act.emcon.on.done') }
        : { text: t('act.emcon.off.done') };
    },
  });
}

/**
 * SETTINGS a: ALE answers ON or OFF (docs/station-controller.md, "The called station's answer").
 * ON is a standing grant of `ale` (Alex, 2026-11-30): the traffic gate, then standing_prepare and,
 * after the y, key_confirm, for the one worked service whose table lists ale. It covers one frame
 * only: the answer to an individual ALE call to this station's own address, inside the reply
 * window, under EMCON, the hourly cap and the automatic-control segments. OFF is standing_off
 * {mode: ale}, asked with a plain y; the core revokes the grant.
 */
export const aleAnswersOnLines = () => [t('act.ale.on.l1'), t('act.ale.on.l2'), t('act.ale.on.l3')];

export function askAleAnswers(ask: Ask, api: Api, on: boolean, after: () => void): void {
  if (!on) {
    ask({
      title: t('act.ale.on.title'),
      gate: 'traffic',
      service: { items: { auto: 'ale' }, what: t('act.ale.on.what'), standing: t('act.ale.on.standing') },
      lines: () => aleAnswersOnLines(),
      question: t('act.ale.on.ask'),
      refused: t('act.ale.on.refused'),
      act: async () => {
        after();
        return { text: t('act.ale.on.done') };
      },
    });
    return;
  }
  ask({
    title: t('act.ale.off.title'),
    notTraffic: 'turning ALE answers off keys nothing: an ALE call to this station is no longer answered',
    lines: () => [t('act.ale.off.l1')],
    question: t('act.ale.off.ask'),
    refused: t('act.ale.off.refused'),
    act: async () => {
      const r = await api.standing_off('ale');
      after();
      if (!r.ok) return { text: failText(r, t('act.ale.off.not-off'), t('act.ale.off.what')), error: true };
      return { text: t('act.ale.off.done') };
    },
  });
}

export function askAleFollowOnReplies(ask: Ask, api: Api, on: boolean, after: () => void): void {
  const name = t('mode.ale_follow_on');
  ask({
    title: name,
    ...(!on ? { gate: 'traffic', service: { items: { auto: 'ale_follow_on' }, what: name, standing: name } } : {}),
    lines: () => [t(on ? 'act.ale-follow-on.off.line' : 'act.ale-follow-on.on.line')],
    question: t(on ? 'act.ale-follow-on.off.ask' : 'act.ale-follow-on.on.ask'),
    refused: t('act.ale-follow-on.unchanged'),
    act: async () => {
      if (on) {
        const result = await api.standing_off('ale_follow_on');
        if (!result.ok) return { text: failText(result, t('act.ale-follow-on.unchanged'), name), error: true };
      }
      after();
      return { text: t(on ? 'act.ale-follow-on.off.done' : 'act.ale-follow-on.on.done') };
    },
  });
}
