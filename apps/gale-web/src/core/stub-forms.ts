// The stub core's forms, cards and keymasters (dev and tests only), in the shapes appliance-core
// 0fb6c5b answers (docs/api.md "Forms", "Other stations' cards", "Choosing keymasters"; forms.cpp,
// api_forms.cpp). A few practice forms stand in for the core's built-ins, with the same ids,
// fields and calls (forms/<ID>.form), plus one form changed on this box (WX_NET, origin "edited
// here"). Every station is AAM49x and invented; every fingerprint is made up.

import { stationProblem } from './addresses';
import { label } from './stub-settings';
import { TABLES } from './stub-tables';
import type { CoreReply, CoreRequest } from './types';

interface StubField {
  key: string;
  label: string;
  kind: 'text' | 'textblock' | 'choice' | 'yesno' | 'time' | 'pattern';
  required?: boolean;
  upper?: boolean;
  secret?: boolean;
  multi?: boolean;
  check?: string;
  again?: string;
  default?: string;
  source?: string;
  max?: number;
  choices?: { value: string; label: string }[];
  help?: string;
}

interface StubForm {
  id: string;
  title: string;
  summary: string;
  order: number;
  /** The call it runs; KEYMASTER's depends on its answer. */
  action: string;
  fields: StubField[];
  next: string[];
  origin: string;
  text?: string;
  /** SET lines: fixed values, shown to the member, that win over a field of the same key (forms.cpp:843-844). */
  sets?: Record<string, string>;
}

interface Card {
  station: string;
  fingerprint: string;
  checked: boolean;
  keymaster: boolean;
  source: string;
}

const yn = [{ value: 'Y', label: 'Y' }, { value: 'N', label: 'N' }];
const norm = (fp: string) => fp.replace(/\s+/g, '').toUpperCase();
const FP = /^[A-Z0-9]{4}( ?[A-Z0-9]{4}){3}$/;

export class StubForms {
  station = 'AAM491';
  fingerprint = 'AB12 CD34 EF56 GH78';
  cards: Card[] = [
    { station: 'AAM492', fingerprint: 'K7QM 2XRD 9FTA HW3C', checked: true, keymaster: true, source: 'handout' },
    { station: 'AAM493', fingerprint: 'P4ZT 8WQN 3LKM 6RVB', checked: false, keymaster: false, source: 'air' },
    { station: 'AAM495', fingerprint: 'M2NX 7QPL 4TRS 9WYZ', checked: false, keymaster: false, source: 'handout' },
  ];
  undecided: { station: string; fingerprint: string; from_handout_by: string; question: string }[] = [
    { station: 'AAM495', fingerprint: 'M2NX 7QPL 4TRS 9WYZ', from_handout_by: 'AAM492', question: 'AAM495 M2NX 7QPL 4TRS 9WYZ wants to be your keymaster. Accept?' },
  ];
  refused: { station: string; fingerprint: string }[] = [];
  /** Templates changed on this box, by form id. */
  edited: Record<string, string> = {};
  /** Every form_submit that ran, as the call and its fields: tests read what would have gone. */
  ran: { action: string; fields: Record<string, string> }[] = [];
  /**
   * Queue a message for `to` (the stub core's outbox): card_send, bundle_send, net_tape send. It
   * goes in `service` ("" takes the destination's book entry's), through the core's route function:
   * the id, or the refusal.
   */
  queue: (to: string, subject: string, service: string) => { id: string } | { error: string } = () => ({ id: '' });
  /**
   * Open a handout's sealed tape into the keyring (the stub core's StubSettings.loadTape, sealed):
   * its counts and the CNSA 2.0 label its keys hold here, never compliant (sealed with X25519).
   */
  openTape: (text: string) => { added: number; already: number; expired: number; compliance: string; cnsa2_compliant: boolean } =
    () => ({ added: 1, already: 0, expired: 0, ...label(false) });

  /** `@services`: the services with a table (the core's api_forms.cpp choices). */
  private servicesChoices(): { value: string; label: string }[] {
    return TABLES.map((t) => ({ value: t.service, label: t.display_name }));
  }

  private stations(): { value: string; label: string }[] {
    return ['AAM492', 'AAM493', 'AAM494', 'AAM495'].map((s) => ({ value: s, label: s }));
  }

  forms(): StubForm[] {
    const cards = this.cards.map((c) => ({ value: c.station, label: c.station }));
    const unchecked = this.cards.filter((c) => !c.checked).map((c) => ({ value: c.station, label: c.station }));
    const fp = (help: string): StubField => ({ key: 'fingerprint', label: 'Fingerprint read to you', kind: 'pattern', upper: true, check: 'fingerprint', help });
    const list: StubForm[] = [
      { id: 'CARD_SEND', title: 'Send your card', summary: 'Sends this station\'s card to a station, as a plain message.', order: 10, action: 'card_send', origin: 'built in', next: ['CARD_CHECK'],
        fields: [{ key: 'to', label: 'To', kind: 'choice', required: true, source: '@stations', choices: this.stations() }] },
      { id: 'CARD_CHECK', title: 'Check a card by voice', summary: 'Marks a card checked when the fingerprint read to you matches.', order: 22, action: 'card_check', origin: 'built in', next: ['KEYMASTER', 'BUNDLE_SEND'],
        fields: [
          { key: 'station', label: 'Station', kind: 'choice', required: true, source: '@cards_unchecked', choices: unchecked },
          { ...fp('Four groups of four, as the other operator reads them.'), required: true },
          { key: 'keymaster', label: 'Also accept them as your keymaster', kind: 'yesno', default: 'N', choices: yn },
        ] },
      { id: 'BOOK', title: 'Station book entry', summary: 'A name in the station book for a call.', order: 30, action: 'book_put', origin: 'built in', next: [],
        fields: [
          { key: 'name', label: 'Name', kind: 'text', required: true, upper: true, max: 24 },
          { key: 'call', label: 'Call', kind: 'text', required: true, upper: true, check: 'station' },
          // The core's BOOK form (forms/BOOK.form): its service, from the services with a table.
          { key: 'service', label: 'Service', kind: 'choice', required: true, source: '@services', choices: this.servicesChoices() },
        ] },
      { id: 'BUNDLE_SEND', title: 'Send a startup bundle', summary: 'Sends a bundle to each station, as signed plain traffic, in parts when large.', order: 44, action: 'bundle_send', origin: 'built in', next: [],
        fields: [
          { key: 'to', label: 'To', kind: 'choice', multi: true, required: true, source: '@stations+', choices: this.stations() },
          { key: 'text', label: 'Bundle text', kind: 'textblock', help: 'Paste a bundle, or leave it empty: each station gets its own copy.' },
        ] },
      { id: 'BACKUP', title: 'Back up this station', summary: 'The station keys and held cards, enciphered with a passphrase.', order: 60, action: 'station_backup', origin: 'built in', next: [],
        fields: [
          { key: 'passphrase', label: 'Passphrase', kind: 'text', required: true, secret: true, check: 'passphrase' },
          { key: 'passphrase2', label: 'Passphrase again', kind: 'text', required: true, secret: true, again: 'passphrase' },
          { key: 'out', label: 'Write it to', kind: 'text', check: 'path' },
        ] },
      { id: 'KEYMASTER', title: 'Accept or refuse a keymaster', summary: 'Your choice of whose authority this box takes key tapes from.', order: 70, action: 'keymaster_accept', origin: 'built in', next: [],
        fields: [
          { key: 'station', label: 'Station', kind: 'choice', required: true, source: '@cards', choices: cards },
          { key: 'answer', label: 'Your answer', kind: 'choice', required: true, choices: [{ value: 'ACCEPT', label: 'ACCEPT' }, { value: 'REFUSE', label: 'REFUSE' }] },
          fp('Needed to accept: four groups of four, read off their screen.'),
          { key: 'how', label: 'How you checked it', kind: 'choice', default: 'BY VOICE', choices: [{ value: 'BY VOICE', label: 'BY VOICE' }, { value: 'IN PERSON', label: 'IN PERSON' }] },
        ] },
      { id: 'HANDOUT_LOAD', title: 'Load a handout', summary: 'Loads a member handout from a stick: cards, and a sealed tape. Nothing opens until you accept its keymaster.', order: 82, action: 'handout_import', origin: 'built in', next: ['KEYMASTER'],
        fields: [{ key: 'file', label: 'Handout file', kind: 'text', required: true, check: 'path' }] },
      { id: 'NET_TAPE', title: 'Issue a key tape', summary: 'Makes a key tape for a net and seals a copy to each member.', order: 80, action: 'net_tape', origin: 'built in', next: [],
        fields: [
          { key: 'net', label: 'Net', kind: 'text', required: true, upper: true, max: 40 },
          { key: 'members', label: 'Members', kind: 'choice', multi: true, required: true, source: '@stations+', choices: this.stations() },
          { key: 'days', label: 'Days', kind: 'pattern', default: '31', check: 'number' },
          { key: 'send', label: 'Send the sealed tapes now', kind: 'yesno', default: 'Y', choices: yn },
        ] },
      { id: 'WX_NET', title: 'Weather net report', summary: 'A form changed on this box.', order: 90, action: 'book_put', origin: 'edited here', next: [], sets: { note: 'SET BY THE FORM' },
        fields: [
          { key: 'name', label: 'Name', kind: 'text', required: true, upper: true },
          { key: 'note', label: 'Note', kind: 'text' },
        ] },
    ];
    return list.map((f) => (this.edited[f.id] ? { ...f, origin: 'edited here', text: this.edited[f.id] } : f));
  }

  private find(id: string): StubForm | undefined {
    return this.forms().find((f) => f.id === id);
  }

  private problems(f: StubForm, req: CoreRequest): { field: string; problem: string }[] {
    const out: { field: string; problem: string }[] = [];
    const v = (k: string) => String(req[k] ?? '').trim();
    for (const x of f.fields) {
      const val = v(x.key);
      if (x.required && !val) {
        out.push({ field: x.key, problem: `${x.label} is empty.` });
        continue;
      }
      if (!val) continue;
      if (x.check === 'fingerprint' && !FP.test(val.toUpperCase())) out.push({ field: x.key, problem: `${x.label}: four groups of four letters or digits.` });
      if (x.check === 'passphrase' && val.length < 12) out.push({ field: x.key, problem: `${x.label}: 12 characters or more.` });
      if (x.again && val !== v(x.again)) out.push({ field: x.key, problem: `${x.label} doesn't match.` });
      if (x.check === 'number' && !/^\d+$/.test(val)) out.push({ field: x.key, problem: `${x.label}: digits only.` });
      if (x.check === 'station') {
        // The core's station address rule (core/addresses.ts).
        const p = stationProblem(val, x.label);
        if (p) out.push({ field: x.key, problem: `${p}.` });
      }
      if (x.choices && x.kind !== 'text') {
        const parts = x.multi ? val.split(/[\s,]+/) : [val];
        for (const p of parts) if (!x.choices.some((c) => c.value === p)) out.push({ field: x.key, problem: `${x.label}: ${p} is not one of the choices.` });
      }
    }
    if (f.id === 'KEYMASTER' && v('answer') === 'ACCEPT' && !v('fingerprint')) out.push({ field: 'fingerprint', problem: 'Fingerprint read to you is needed to accept.' });
    return out;
  }

  private card(station: string): Card | undefined {
    return this.cards.find((c) => c.station === station);
  }

  accept(station: string, fingerprint: string, how: string): CoreReply {
    const c = this.card(station);
    if (!c) return { ok: false, error: `no card held for ${station}` };
    if (how !== 'by voice' && how !== 'in person') return { ok: false, error: 'how: by voice or in person' };
    if (norm(fingerprint) !== norm(c.fingerprint)) return { ok: false, error: `the fingerprint doesn't match the card held for ${station}: nothing was accepted` };
    c.checked = true;
    c.keymaster = true;
    this.undecided = this.undecided.filter((u) => u.station !== station);
    this.refused = this.refused.filter((u) => u.station !== station);
    return { ok: true, station, keymaster: true, handouts: [] };
  }

  refuse(station: string): CoreReply {
    const c = this.card(station);
    if (!c) return { ok: false, error: `no card held for ${station}` };
    const dropped = this.undecided.filter((u) => u.station === station).length;
    c.keymaster = false;
    this.undecided = this.undecided.filter((u) => u.station !== station);
    if (!this.refused.some((r) => r.station === station)) this.refused.push({ station, fingerprint: c.fingerprint });
    return { ok: true, station, keymaster: false, handouts_dropped: dropped, next: 'Nothing more from this station is taken as a keymaster.' };
  }

  check(station: string, fingerprint: string, keymaster: string): CoreReply {
    const c = this.card(station);
    if (!c) return { ok: false, error: `no card held for ${station}` };
    if (norm(fingerprint) !== norm(c.fingerprint)) return { ok: false, error: `the fingerprint doesn't match the card held for ${station}` };
    c.checked = true;
    if (keymaster.toUpperCase() === 'Y') return this.accept(station, fingerprint, 'by voice');
    return { ok: true, station, checked: true };
  }

  handle(req: CoreRequest): CoreReply | null {
    const s = (k: string) => String(req[k] ?? '');
    switch (req.cmd) {
      case 'form_list':
        return { ok: true, forms: this.forms().map((f) => ({ id: f.id, title: f.title, summary: f.summary, level_zero: true, order: f.order, origin: f.origin, changed: f.origin !== 'built in' })) };
      case 'form_get': {
        const f = this.find(s('form'));
        if (!f) return { ok: false, error: `no form called ${s('form')}` };
        return {
          ok: true, form: f.id, title: f.title, summary: f.summary, origin: f.origin, prefilled: false,
          fixed: Object.entries(f.sets ?? {}).map(([key, value]) => ({ key, value })),
          actions: f.id === 'KEYMASTER' ? [{ cmd: 'keymaster_accept', when: 'answer=ACCEPT' }, { cmd: 'keymaster_refuse', when: 'answer=REFUSE' }] : [{ cmd: f.action }],
          next_forms: f.next,
          fields: f.fields.map((x) => ({ mask: '', suffix: '', required: false, upper: false, secret: false, multi: false, check: '', max: 0, again: '', source: '', default: '', help: '', value: '', ...x, ...(x.secret ? { has_value: false } : {}) })),
        };
      }
      case 'form_check': {
        const f = this.find(s('form'));
        if (!f) return { ok: false, error: `no form called ${s('form')}` };
        const problems = this.problems(f, req);
        return { ok: true, form: f.id, ready: problems.length === 0, problems };
      }
      case 'form_submit':
        return this.submit(req);
      case 'form_template_get': {
        const f = this.find(s('form'));
        if (!f) return { ok: false, error: `no form called ${s('form')}` };
        return { ok: true, form: f.id, text: f.text ?? `FORM ${f.id}\nTITLE ${f.title}\nACTION ${f.action}\n`, origin: f.origin, builtin: f.origin === 'built in', changed: f.origin !== 'built in' };
      }
      case 'form_template_put': {
        const text = s('text');
        if (!/^FORM \S+/m.test(text)) return { ok: false, error: 'line 1: a template starts with FORM and its id' };
        if (/\d{4,5}\.\d/.test(text)) return { ok: false, error: 'a template may not hold a frequency' };
        const same = this.edited[s('form')] === text;
        this.edited[s('form')] = text;
        return { ok: true, form: s('form'), result: same ? 'same' : 'replaced' };
      }
      case 'form_template_reset': {
        const had = s('form') in this.edited;
        delete this.edited[s('form')];
        return { ok: true, form: s('form'), result: had ? 'built in again' : 'built in again' };
      }
      case 'keymaster_list':
        return {
          ok: true,
          accepted: this.cards.filter((c) => c.keymaster).map((c) => ({ station: c.station, fingerprint: c.fingerprint, source: c.source })),
          refused: this.refused.map((r) => ({ ...r })),
          undecided: this.undecided.map((u) => ({ ...u })),
        };
      case 'keymaster_accept':
        return this.accept(s('station'), s('fingerprint'), s('how'));
      case 'keymaster_refuse':
        return this.refuse(s('station'));
      case 'cards_list':
        return { ok: true, station: this.station, fingerprint: this.fingerprint, cards: this.cards.map((c) => ({ ...c, added: 1795600000 })) };
      case 'card_check':
        return this.check(s('station'), s('fingerprint'), s('keymaster'));
      case 'handout_import':
        return this.handout(req);
      case 'rally_status':
        return {
          ok: true, station: this.station, fingerprint: this.fingerprint,
          keymasters: this.cards.filter((c) => c.keymaster).map((c) => ({ station: c.station, fingerprint: c.fingerprint })),
          cards: this.cards.length, keys_now: [{ indicator: 'PRAC1', net: 'PRACTICE-NET', check: 'PRACTICE', ...label(false) }],
          undecided: this.undecided.map((u) => ({ station: u.station, fingerprint: u.fingerprint, question: u.question })),
          next: this.undecided.length ? this.undecided[0].question : 'Nothing waits on you.',
        };
      default:
        return null;
    }
  }

  /**
   * handout_import {text | id | file | packet} (docs/api.md, api_server.cpp handout_reply): a
   * practice handout from AAM492 for PRACTICE-NET. Its tape opens only once AAM492 is accepted as
   * keymaster; until then it waits on the member. An opened tape is sealed: not CNSA 2.0 compliant.
   */
  private handout(req: Record<string, unknown>): CoreReply {
    const src = ['text', 'id', 'file', 'packet'].find((k) => String(req[k] ?? '') !== '');
    if (!src) return { ok: false, error: 'give the handout: text, id, file or packet' };
    const by = 'AAM492';
    const km = this.cards.find((c) => c.station === by);
    const fingerprint = km?.fingerprint ?? 'K7QM 2XRD 9FTA HW3C';
    const choice = km?.keymaster ? 'accepted' : this.refused.some((r) => r.station === by) ? 'refused' : 'undecided';
    const opened = choice === 'accepted';
    return {
      ok: true, net: 'PRACTICE-NET', by, issued: '202612010000Z', cards: opened ? 1 : 0, stale: false,
      keymasters: [by],
      keymaster_choices: [{ station: by, fingerprint, choice, ...(choice === 'undecided' ? { question: `${by} ${fingerprint} wants to be your keymaster. Accept?` } : {}) }],
      waiting_on_member: choice === 'undecided',
      tape_opened: opened,
      ...(opened ? this.openTape('TAPE PRAH') : {}),
      ...(choice === 'undecided' ? { next: `Accept or refuse ${by} as your keymaster (KEYMASTER)` } : {}),
      refused: [],
    };
  }

  private submit(req: CoreRequest): CoreReply {
    const s = (k: string) => String(req[k] ?? '');
    const f = this.find(s('form'));
    if (!f) return { ok: false, error: `no form called ${s('form')}` };
    const problems = this.problems(f, req);
    if (problems.length) return { ok: false, form: f.id, error: 'some fields need a look', problems };
    // As the core builds the call (forms.cpp:843-852): SET first, winning; the WHEN field and the
    // typed-again fields are not sent; an empty field is not sent.
    const fields: Record<string, string> = { ...(f.sets ?? {}) };
    for (const x of f.fields) {
      if (x.again || (f.id === 'KEYMASTER' && x.key === 'answer') || Object.hasOwn(fields, x.key)) continue;
      if (s(x.key) !== '') fields[x.key] = s(x.key);
    }
    const action = f.id === 'KEYMASTER' ? (s('answer') === 'REFUSE' ? 'keymaster_refuse' : 'keymaster_accept') : f.action;
    // The form's call carries the service the form was submitted with (the core's api_forms.cpp;
    // docs/api.md, "Services"), unless the call names one itself. `world` is read as it for one release.
    const service = s('service') || s('world');
    if (service && !Object.hasOwn(fields, 'service') && !Object.hasOwn(fields, 'world')) fields.service = service;
    const svc = fields.service ?? fields.world ?? '';
    this.ran.push({ action, fields });
    let result: CoreReply;
    switch (action) {
      case 'card_send':
      case 'bundle_send': {
        const to = (fields.to ?? '').split(/[\s,]+/).filter(Boolean);
        const got = to.map((t) => ({ station: t, q: this.queue(t, action === 'card_send' ? 'STATION CARD' : 'STARTUP BUNDLE PART 1 OF 1', svc) }));
        if (action === 'card_send') {
          const q = got[0]?.q ?? { error: 'give the station to send to (to)' };
          result = 'error' in q ? { ok: false, error: q.error } : { ok: true, id: q.id };
          break;
        }
        // A bundle: each station's copy goes, or `failed` says why not (api_server.cpp bundle_send).
        const went = got.filter((x) => 'id' in x.q);
        result = {
          ok: true, by: this.station, parts: went.length, sent: went.map((x) => ({ station: x.station, tag: 'BND1', parts: 1, ids: [(x.q as { id: string }).id] })),
          failed: got.filter((x) => 'error' in x.q).map((x) => `${x.station}: ${(x.q as { error: string }).error}`),
        };
        break;
      }
      case 'net_tape': {
        const members = (fields.members ?? '').split(/[\s,]+/).filter(Boolean);
        const send = (fields.send ?? 'Y').toUpperCase() === 'Y';
        // A copy that can't be sent says why (api_server.cpp net_tape: `id` empty, `error`).
        const copy = (m: string) => {
          const q = this.queue(m, 'KEY TAPE', svc);
          return 'error' in q ? { id: '', parts: 1, ids: [], error: q.error } : { id: q.id, parts: 1, ids: [q.id] };
        };
        result = { ok: true, net: fields.net, tape: 'PRA', sealed: members.map((m) => ({ station: m, checked: this.card(m)?.checked === true, text: 'SEALED PRACTICE TAPE', ...(send ? copy(m) : {}) })), no_card: [] };
        break;
      }
      case 'card_check':
        result = this.check(fields.station ?? '', fields.fingerprint ?? '', fields.keymaster ?? 'N');
        break;
      case 'keymaster_accept':
        result = this.accept(fields.station ?? '', fields.fingerprint ?? '', (fields.how ?? 'BY VOICE').toLowerCase());
        break;
      case 'keymaster_refuse':
        result = this.refuse(fields.station ?? '');
        break;
      case 'station_backup':
        result = { ok: true, backup: 'PRACTICE BACKUP TEXT, ENCIPHERED', cards: this.cards.length };
        break;
      case 'handout_import':
        result = this.handout(fields);
        break;
      default:
        result = { ok: true };
    }
    if (!result.ok) return { ok: false, form: f.id, action, error: String(result.error), problems: [], result };
    return { ok: true, form: f.id, action, not_done: [], next: f.next.length ? `Next: ${f.next.join(' or ')}` : '', next_forms: f.next, result };
  }
}
