// What one form_submit asks before it runs (gale-term's form gates, tools/gale_term.py:2731-2741,
// 3270-3300). form_submit runs the form's call at once, so every submit is one question with a
// keyboard y, and the question is chosen by the call the form runs:
//  - a call that queues traffic for the air (bundle_send, card_send, parts_request, parts_resend,
//    parts_queue_send, and net_tape unless its `send` goes as N): the traffic gate. Offered only
//    on the core's pinned gale-tx WAV route or loopback, never in training; the route is asked
//    again after the y. It says the traffic is queued as WAV and not keyed.
//  - a keymaster acceptance (keymaster_accept, and card_check unless its `keymaster` goes as N):
//    the question names the one station accepted.
//  - a keymaster refusal: names the station.
//  - a template change (form_template_put, form_template_reset).
//  - every other call: one plain question.
//
// Which call a form runs. gale-web reads the call of a built-in form from appliance-core 0fb6c5b's
// own templates (forms/*.form, line 7 of each, below), and only for a form whose origin is "built
// in". form_get also names the form's calls (`actions`, each `cmd` and its `when`: forms.cpp:796-
// 801), and they must agree with that map, or the form counts as unknown. A form changed on this
// box or taken from a bundle, or one whose calls disagree, may run any call a form may run
// (docs/forms.md "Calls a form may run"), so it is asked as the strongest kind (review N10): the
// traffic gate, the core's check inside the question, and the question names every kind of
// change it could make: queue traffic, accept a keymaster, delete (purge) or drop traffic.
//
// What the question shows is what form_submit acts on (review N6; forms.cpp, 0fb6c5b):
//  - only the template's own fields are read from the request (810-813);
//  - each value is trimmed (not a block of text), put in capitals for an upper, choice or yes/no
//    field, YES and NO read as Y and N, and an empty field the request leaves out takes its
//    default (621-634);
//  - the call is the first ACTION whose WHEN matches (833-837);
//  - the template's fixed values (SET) go first and win over a field of the same key (843-844);
//  - a field typed again to match another (again=), the WHEN field, an empty field and a nosend
//    field are not sent; a field sent under another name (as=) goes under it (845-852).
// form_get does not say which fields are nosend, fill or as= (write_field, forms.cpp:337-367), so
// the question says so where it could matter. The core ask: a read that names the request a form
// would run (README, core asks).
//
// Services (greybeard-ale roadmap #18, stage 1; the core's docs/api.md, "Services"): a send carries
// its own service, and form_submit passes its `service` to the call the form runs. So a form asked
// with the traffic gate (it queues traffic, or gale-web can't tell what it runs) goes with the
// service the screen settled: the address book's for the stations the form names
// (formDestinations), else the operator's pick (compose/service.ts). None is ever assumed: with no
// service it is refused before any question. A form that queues nothing carries none.
//
// The deciding values (KEYMASTER answer, CARD_CHECK keymaster, NET_TAPE send) are read from what
// gale-web sends: the editor sends every field it shows, and a template can't fix a trust answer
// (docs/forms.md, "the member's choices stay theirs"). Anything other than the exact safe value
// takes the stricter question.

import { writtenIds } from '../../confirm/controller';
import type { Api } from '../../core/api';
import type { ConfirmSpec } from '../../confirm/controller';
import { keyingLine } from '../../confirm/gate';
import { sendNote } from '../../confirm/controller';
import { fieldSecret } from '../../core/secrets';
import type { CoreReply } from '../../core/types';
import { fingerprintProblem } from '../keys/fingerprint';
import { hidePaths } from '../../core/paths';
import { t } from '../../sheet';

export type Ask = (spec: ConfirmSpec) => void;

/** The call each built-in form runs, from appliance-core 0fb6c5b forms/<ID>.form:7 (KEYMASTER: 7-8). */
export const BUILT_IN_ACTION: Readonly<Record<string, string>> = {
  SETUP: 'setup_station', CARD_SEND: 'card_send', CARD_SAVE: 'station_card', CARD_LOAD: 'card_import',
  CARD_CHECK: 'card_check', BOOK: 'book_put', CHANNEL: 'channel_put', SCHEDULE: 'sched_put',
  BUNDLE_MAKE: 'bundle_make', BUNDLE_SEND: 'bundle_send', BUNDLE_LOAD: 'bundle_load',
  HANDOUT_LOAD: 'handout_import', KEYMASTER: 'keymaster_accept|keymaster_refuse', KEY_OPEN: 'key_open',
  NET_TAPE: 'net_tape', PARTS_ASK: 'parts_request', PARTS_REPEAT: 'parts_resend', PARTS_QUEUE: 'parts_queue_send',
  BACKUP: 'station_backup', RESTORE: 'station_restore', FORM_EDIT: 'form_template_put', FORM_RESET: 'form_template_reset',
};

/** gale_term.py:2731 TRAFFIC_ACTIONS, and parts_queue_send, which gale-web's calls.ts counts as traffic. */
export const TRAFFIC_ACTIONS = ['bundle_send', 'card_send', 'parts_request', 'parts_resend', 'parts_queue_send'] as const;
export const TEMPLATE_ACTIONS = ['form_template_put', 'form_template_reset'] as const;
/**
 * Calls a built-in form runs that the settings design gives a confirm gate (2026-11-26 design;
 * v1.9): a channel's transmit antenna, a key tape opened, a handout (which can
 * install a cipher module), a station restore. The form's id is typed before the y, as on the
 * settings screens' own paths (screens/settings/acts.ts), so a form can't get round the gate.
 */
export const CONFIRM_ACTIONS = ['channel_put', 'key_open', 'handout_import', 'station_restore'] as const;
export const wavNotKeyed = (): string => t('forms-gates.wav-not-keyed');

export type GateKind = 'plain' | 'traffic' | 'keymaster' | 'refuse' | 'template' | 'unknown';

export interface Gate {
  kind: GateKind;
  /** The call the form runs, as far as gale-web knows it ('?' when it can't). */
  action: string;
  /** The station a keymaster question names. */
  station?: string;
}

export interface FormField {
  key: string;
  label: string;
  kind: string;
  mask?: string;
  suffix?: string;
  required?: boolean;
  upper?: boolean;
  secret?: boolean;
  multi?: boolean;
  check?: string;
  max?: number;
  again?: string;
  source?: string;
  default?: string;
  choices?: { value: string; label: string }[];
  help?: string;
  value?: string;
  has_value?: boolean;
}

/** form_get's `actions`: each call the form may run, with its WHEN as `key=VALUE` (forms.cpp:796-801). */
export interface FormAction {
  cmd: string;
  when?: string;
}

/** The calls a built-in form's template names, as BUILT_IN_ACTION has them ("a|b" for several). */
export function actionNames(actions: readonly FormAction[]): string {
  return actions.map((a) => a.cmd).join('|');
}

/** The key of the field that picks the call (an ACTION's WHEN), or null. */
export function whenKey(actions: readonly FormAction[]): string | null {
  const w = actions.find((a) => a.when)?.when;
  return w ? w.split('=')[0] : null;
}

/**
 * The question a submit of `form` with `values` gets. `origin` is form_get's, and `actions` its
 * calls when the core named them: a built-in form whose calls disagree with BUILT_IN_ACTION counts
 * as unknown.
 */
export function formGate(form: string, origin: string, values: Record<string, string>, fixed: Record<string, string> = {}, actions: readonly FormAction[] | null = null): Gate {
  const builtIn = origin === 'built in' && Object.hasOwn(BUILT_IN_ACTION, form) && (actions === null || actionNames(actions) === BUILT_IN_ACTION[form]);
  if (!builtIn) return { kind: 'unknown', action: '?' };
  const v = (k: string) => (Object.hasOwn(fixed, k) ? fixed[k] : values[k] ?? '').trim().toUpperCase();
  if (form === 'KEYMASTER') {
    if (v('answer') === 'REFUSE') return { kind: 'refuse', action: 'keymaster_refuse', station: values.station };
    return { kind: 'keymaster', action: 'keymaster_accept', station: values.station };
  }
  const action = BUILT_IN_ACTION[form];
  if (action === 'card_check') return v('keymaster') === 'N' ? { kind: 'plain', action } : { kind: 'keymaster', action, station: values.station };
  if (action === 'net_tape') return v('send') === 'N' ? { kind: 'plain', action } : { kind: 'traffic', action };
  if ((TRAFFIC_ACTIONS as readonly string[]).includes(action)) return { kind: 'traffic', action };
  if ((TEMPLATE_ACTIONS as readonly string[]).includes(action)) return { kind: 'template', action };
  return { kind: 'plain', action };
}

/** A field's value as the question shows it: a secret never, a block of text by its size. */
export function shownValue(f: FormField, value: string, all: readonly FormField[]): string {
  if (fieldSecret(f, all)) return t(value ? 'forms-gates.set-hidden' : f.has_value ? 'forms-gates.held-hidden' : 'forms-gates.none');
  if (f.kind === 'textblock') return value ? t('forms-gates.block-size', { lines: value.split('\n').length, chars: value.length }) : t('forms-gates.none');
  return value === '' ? t('forms-gates.none') : value;
}

/** A value as the core reads it (forms.cpp:621-634): trimmed, capitals for upper, choice and yes/no, YES/NO as Y/N. */
export function coreValue(f: FormField, v: string): string {
  let x = f.kind === 'textblock' ? v : v.trim();
  if (f.upper || f.kind === 'choice' || f.kind === 'yesno') x = x.toUpperCase();
  if (f.kind === 'yesno') x = x === 'YES' ? 'Y' : x === 'NO' ? 'N' : x;
  return x;
}

/**
 * What form_submit acts on, line by line (review N6; forms.cpp:810-852): the template's fixed
 * values first, then each field as the core reads it, and which fields are not sent.
 */
export function valueLines(fields: readonly FormField[], values: Record<string, string>, fixed: Record<string, string>, when: string | null = null): string[] {
  const out: string[] = [];
  for (const [k, val] of Object.entries(fixed)) {
    const f = fields.find((x) => x.key === k);
    out.push(t('forms-gates.fixed-line', { label: f ? f.label : k, value: val, typed: f ? t('forms-gates.fixed-typed') : '' }));
  }
  for (const f of fields) {
    if (Object.hasOwn(fixed, f.key)) continue;
    const v = coreValue(f, values[f.key] ?? '');
    if (f.again) {
      out.push(t('forms-gates.again-line', { label: f.label, value: fieldSecret(f, fields) ? t('forms-gates.typed-again') : shownValue(f, v, fields), again: f.again }));
    } else if (when && f.key === when) {
      out.push(t('forms-gates.when-line', { label: f.label, value: v || t('forms-gates.none') }));
    } else if (v === '') {
      out.push(t('forms-gates.empty-line', { label: f.label, rest: f.default ? t('forms-gates.empty-default', { value: shownValue(f, f.default, fields) }) : t('forms-gates.empty-keeps') }));
    } else {
      out.push(t('forms-gates.value-line', { label: f.label, value: shownValue(f, v, fields) }));
    }
  }
  return out;
}

/**
 * The stations a form names, as the core reads them (capitals), one space between them: the values
 * of its station picks (`source` @stations or @stations+: CARD_SEND and BUNDLE_SEND's To, NET_TAPE's
 * members) and of a field called `to`. A value the template fixes wins over what is typed. "" when
 * the form names none gale-web can read (a parts form names a request or a part, not a station).
 */
export function formDestinations(fields: readonly FormField[], values: Record<string, string>, fixed: Record<string, string>): string {
  const out: string[] = [];
  for (const f of fields) {
    if (f.key !== 'to' && !(f.source ?? '').startsWith('@stations')) continue;
    const v = Object.hasOwn(fixed, f.key) ? fixed[f.key] : values[f.key] ?? '';
    out.push(...v.toUpperCase().split(/[\s,;]+/).filter(Boolean));
  }
  return out.join(' ');
}

/** Names a field may not take: they are the request's own (a template field so named is never sent). */
export const RESERVED = ['cmd', 'form', 'rid', 'expect_store'] as const;

/** The request form_check and form_submit get: the form, then each field's value at the top level (docs/api.md, Forms). */
export function formRequest(form: string, values: Record<string, string>): Record<string, string> & { form: string } {
  const req: Record<string, string> & { form: string } = { form };
  for (const [k, v] of Object.entries(values)) if (!(RESERVED as readonly string[]).includes(k)) req[k] = v;
  return req;
}

/** The core's form_check problems, as one line. */
export function problemsText(r: CoreReply): string {
  const p = Array.isArray(r.problems) ? (r.problems as { field?: string; problem?: string }[]) : [];
  return p.map((x) => `${x.field ? t('forms-gates.problem-field', { field: x.field }) : ''}${hidePaths(x.problem ?? '')}`).join('; ');
}

/** form_submit's reply in one line (the result's blobs never: their size only). */
export function submitNote(r: CoreReply, form: string, traffic: boolean): { text: string; error?: boolean } {
  if (!r.ok && r.problems) return { text: t('forms-gates.not-run', { why: problemsText(r) || hidePaths(r.error ?? t('forms-gates.need-look')) }), error: true };
  if (traffic) return sendNote(r, t('forms-gates.traffic-done', { form, action: String(r.action ?? t('forms-gates.run')), wav: wavNotKeyed() }), t('forms-gates.not-run-short'));
  if (!r.ok) return { text: r.delivery === 'unknown' ? t('forms-gates.lost', { why: hidePaths(r.error ?? t('bbs.no-reply')) }) : t('forms-gates.not-run', { why: hidePaths(r.error ?? t('bbs.no-reply')) }), error: true };
  const nd = Array.isArray(r.not_done) && r.not_done.length ? t('forms-gates.not-done', { list: (r.not_done as unknown[]).map(String).join(', ') }) : '';
  return { text: t('forms-gates.done', { form, action: String(r.action ?? t('forms-gates.run')), notDone: nd, next: r.next ? t('forms-gates.done-next', { next: hidePaths(r.next) }) : '' }), error: nd !== '' };
}

/**
 * The messages a form's call wrote (gale-key prepares each): form_submit returns the call's own
 * reply as `result` (api.md "Forms"), so its ids are there (`ids`, `out_id` or `id`, or each
 * station's `sent[].ids` for a bundle), else at the top of the reply.
 */
export function formIds(r: CoreReply): string[] {
  if (!r.ok) return [];
  const inner = r.result && typeof r.result === 'object' ? (r.result as Record<string, unknown>) : (r as Record<string, unknown>);
  if (Array.isArray(inner.sent)) {
    return (inner.sent as { ids?: unknown }[]).flatMap((x) => (Array.isArray(x?.ids) ? x.ids.map(String) : [])).filter(Boolean);
  }
  const one = { ...inner, ok: true } as CoreReply;
  return writtenIds(one, one.out_id !== undefined ? 'out_id' : 'id');
}

/**
 * The one question before form_submit. `check` reads form_check inside the question's own flight
 * and refuses with the core's problems before anything is asked; `after` gets the reply.
 */
export function askSubmit(ask: Ask, api: Api, p: {
  form: string; title: string; origin: string; fields: readonly FormField[]; values: Record<string, string>; fixed: Record<string, string>;
  /** form_get's actions, when the core named them. */
  actions?: readonly FormAction[] | null;
  /**
   * The service the form's traffic goes in, as the screen settled it (the stations' address book
   * entries', else the operator's pick). Needed by a form asked with the traffic gate; a form that
   * queues nothing carries none.
   */
  service?: string;
  /** The service as the screen shows it (its name, and where it came from). */
  serviceText?: string;
  after: (r: CoreReply) => void;
  /** A refusal before any question: the line to show. */
  refuse: (text: string) => void;
}): void {
  const g = formGate(p.form, p.origin, p.values, p.fixed, p.actions ?? null);
  // A fingerprint (check=fingerprint) is refused here when it is empty where one is needed (an
  // acceptance, a card check) or short at all, before any question (review N4), as KEYS does.
  for (const f of p.fields) {
    if (f.check !== 'fingerprint') continue;
    const v = (p.values[f.key] ?? '').trim();
    const needed = g.kind === 'keymaster' || g.action === 'card_check';
    if (!v && !needed) continue;
    const why = fingerprintProblem(v);
    if (why) {
      p.refuse(t('forms-gates.refuse-field', { label: f.label, why }));
      return;
    }
  }
  const traffic = g.kind === 'traffic' || g.kind === 'unknown';
  // A send carries its service, and none is ever assumed.
  if (traffic && !p.service) {
    p.refuse(t('forms-gates.refuse-service', { form: p.form, verb: t(g.kind === 'traffic' ? 'forms-gates.queues' : 'forms-gates.may-queue') }));
    return;
  }
  // What form_check reads, and what form_submit gets: the same fields, with the service for a
  // send (the core passes it to the form's call, unless a field of the form names one itself).
  const req = formRequest(p.form, p.values);
  const sent = traffic && !('service' in req) && !('world' in req) ? { ...req, service: p.service! } : req;
  const serviceLine = t('forms-gates.service-line', { service: p.serviceText || p.service || '' });
  const values = valueLines(p.fields, p.values, p.fixed, whenKey(p.actions ?? []) ?? (p.form === 'KEYMASTER' ? 'answer' : null));
  const check = async () => {
    const r = await api.form_check(req);
    if (!r.ok) return { ok: false as const, text: t('forms-gates.not-run', { why: hidePaths(r.error ?? t('bbs.no-reply')) }) };
    if (r.ready !== true) return { ok: false as const, text: t('forms-gates.not-run', { why: problemsText(r) || t('forms-gates.not-ready') }) };
    return { ok: true as const };
  };
  const title = t('forms-gates.title', { title: p.title, form: p.form });
  if (g.kind === 'traffic' || g.kind === 'unknown') {
    const lines = (m: string | null) => [
      ...(g.kind === 'unknown'
        ? [
          t('forms-gates.unknown-origin', { origin: p.origin || '?' }),
          t('forms-gates.unknown-names', { calls: p.actions && p.actions.length ? p.actions.map((a) => (a.when ? t('forms-gates.call-when', { cmd: a.cmd, when: a.when }) : a.cmd)).join(', ') : t('forms-gates.no-call') }),
          // gale-key: what it writes is not keyed by this y; it waits in OUTBOX for its own.
          t('forms-gates.unknown-outbox'),
        ]
        : [t('forms-gates.queues-line', { title: p.title, action: g.action, wav: wavNotKeyed() })]),
      keyingLine(m ?? ''),
      serviceLine,
      t('forms-gates.check-ready'),
      ...values,
      t('forms-gates.parts-line'),
    ];
    if (g.kind === 'unknown') {
      // N10 (coordinator ruling): an unknown-origin form takes a typed check, its ID, before the y,
      // and runs only after it: gale-web can't tell what it runs, so it never runs before a question.
      ask({
        title,
        gate: 'traffic',
        service: { items: [p.service], what: t('forms-gates.what-form', { form: p.form }), text: () => Object.values(req).join('\n') },
        typed: p.form,
        check: check,
        lines,
        question: t('forms-gates.type-question', { form: p.form }),
        refused: t('forms-gates.refused'),
        act: async () => {
          const r = await api.form_submit(sent);
          p.after(r);
          return submitNote(r, p.form, true);
        },
      });
      return;
    }
    ask({
      title,
      gate: 'traffic',
      service: { items: [p.service], what: t('forms-gates.what-form', { form: p.form }), text: () => Object.values(req).join('\n') },
      check: check,
      lines,
      question: t('forms-gates.queue-question'),
      refused: t('forms-gates.refused'),
      // A built-in form whose call queues traffic (gale-key): it writes; the question keys it.
      write: async () => {
        const r = await api.form_submit(sent);
        p.after(r);
        return { ...submitNote(r, p.form, true), ids: formIds(r) };
      },
    });
    return;
  }
  const st = String(g.station || '?');
  const lines = g.kind === 'keymaster'
    ? [t('keys-acts.accept-line', { station: st }), t('keys-acts.accept-only', { station: st })]
    : g.kind === 'refuse'
      ? [t('keys-acts.refuse-line', { station: st })]
      : g.kind === 'template'
        ? [t('forms-gates.template-line', { what: t(g.action === 'form_template_reset' ? 'forms-gates.put-back' : 'forms-gates.changed'), action: g.action })]
        : [t('forms-gates.plain-line', { title: p.title, action: g.action })];
  ask({
    title,
    // A built-in form whose call 0fb6c5b names queues nothing (calls.ts TRAFFIC_UNLESS_SAID).
    // A template literal, not a bare t(): the calls guard (core/calls.guard.ts saysNotTraffic) reads only a string or a template as a reason.
    notTraffic: `${t('forms-gates.not-traffic', { form: p.form, action: g.action })}`,
    typed: (CONFIRM_ACTIONS as readonly string[]).includes(g.action) ? p.form : undefined,
    check: check,
    lines: () => [...lines, t('forms-gates.check-ready'), ...values],
    question: g.kind === 'keymaster' ? t('keys-acts.accept-question', { station: st }) : g.kind === 'refuse' ? t('keys-acts.refuse-question', { station: st }) : g.kind === 'template' ? t('forms-gates.change-question')
      : (CONFIRM_ACTIONS as readonly string[]).includes(g.action) ? t('forms-gates.type-question', { form: p.form }) : t('forms-gates.run-question'),
    refused: t('forms-gates.refused'),
    act: async () => {
      const r = await api.form_submit(req);
      p.after(r);
      return submitNote(r, p.form, false);
    },
  });
}

/** FORMS E: keep a changed template (form_template_put), after one question. */
export function askTemplatePut(ask: Ask, api: Api, form: string, text: string, after: (ok: boolean) => void): void {
  ask({
    title: t('forms-gates.put-title', { form }),
    lines: () => [t('forms-gates.put-line', { form }), t('forms-gates.put-effect'), t('forms-gates.put-size', { lines: text.split('\n').length, chars: text.length })],
    question: t('forms-gates.change-question'),
    refused: t('forms-gates.put-refused'),
    act: async () => {
      const r = await api.form_template_put({ form, text });
      after(r.ok);
      if (r.ok) return { text: t('forms-gates.put-done', { form, result: String(r.result ?? t('forms-gates.kept')) }) };
      return { text: r.delivery === 'unknown' ? t('forms-gates.put-lost', { why: hidePaths(r.error ?? t('bbs.no-reply')) }) : t('forms-gates.put-failed', { why: hidePaths(r.error ?? t('bbs.no-reply')) }), error: true };
    },
  });
}

/** FORMS R: put a template back as built (form_template_reset), after one question. */
export function askTemplateReset(ask: Ask, api: Api, form: string, after: (ok: boolean) => void): void {
  ask({
    title: t('forms-gates.reset-title', { form }),
    lines: () => [t('forms-gates.reset-line', { form }), t('forms-gates.reset-removed')],
    question: t('forms-gates.reset-question'),
    refused: t('forms-gates.reset-refused'),
    act: async () => {
      const r = await api.form_template_reset(form);
      after(r.ok);
      if (r.ok) return { text: t('forms-gates.put-done', { form, result: String(r.result ?? t('forms-gates.put-back-word')) }) };
      return { text: t('forms-gates.reset-failed', { why: hidePaths(r.error ?? t('bbs.no-reply')) }), error: true };
    },
  });
}
