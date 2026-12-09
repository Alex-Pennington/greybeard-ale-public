import { voiceProfile } from '../core/voice';
// MSG-COMPOSE, New message (W1, replacing W0's shell). Spec section 8: the member fills in only
// To, Subject and Text; everything else is filled in for them and shown, never asked. The one
// exception: a required field those three don't fill and the core gives an empty default for
// (COMSPOT's area) is asked too, below Text, by the core's label, hint and example (askedFields). The real
// core's GENADMIN_SIMPLE (checked against appliance-core 76390b1) asks for the addressees twice
// (the heading line `routing` and the TO lines `to`), the subject as `subj` and the text as
// `remarks`: To fills both addressee fields, and memberMap() says which key each member field
// fills, for whatever template a draft names. A template with no subject field (FREE_FORM) gets
// the subject as the text's first line, as gale-term does for the COMTRAFICSUM draft.
//
// B (gale-term parity, gale_term.py:2099, 2177-2180): a template picker (compose_templates, read
// once) and a precedence choice (the template's prec field and its choices), below Text so the
// send walk's keys are unchanged; Alt+t and Alt+p go to them. Each change runs compose_check, and
// the core's issues show as for any field. The pick is kept with the draft (frame draftSet), so the
// guide's message-type page names it.
//
// The procedure (stage 3; the core's docs/api.md, compose_templates and compose_form): a third
// choice, below the template, on Alt+R. It offers the procedures the template lists that the
// service's formats (services_list `formats`) allow, and starts on the template's usual one. A pick
// goes in compose_form, compose_check and compose_send as `procedure`; a new template goes back to
// its usual one (frame draftSet).
//
// The send is one question through the Confirmer: compose_check runs inside the question's own
// flight, then the traffic gate (pinned gale-tx WAV route or loopback, never in training), then
// a trusted keyboard y, then the route again. Leaving the screen during the check drops it.
//
// Services (greybeard-ale roadmap #18, stage 1; the core's docs/api.md, "Services"): a send carries
// its own service, and no station-wide switch chooses it. The service is the address's: its book
// entry's, else the operator's pick from the services the core lists (compose/service.ts). It is
// shown with the rest that is filled in, it goes in the request as `service`, and the form follows
// it: the core computes a service's formats (every format, except one enciphered by definition in a
// service locked to plaintext) and sends them in services_list (compose_templates `services`), so an
// address of a plain-text service gets the plain form. The question names the send's service and,
// for a reply, the answered message's (core/services.ts). When this station works more than one
// service, each other service's word log shows beside the form, read only
// (compose/ReferenceLog.tsx). A send's text is checked for other services' private names before
// its question (confirm/other-names.ts).

import { sendQuestion, sendTitle } from './msg/text';
import { COMPOSE_KEYS, maybe } from './compose/keys';
import { layoutOf, t, textIdOf, tt } from '../sheet';
import { useStationServices } from './radio/engineering';
import { stationOrRiList } from '../core/addresses';
import { Fragment, useEffect, useRef, useState, type ReactNode } from 'react';
import { useFrame, useActions } from '../state/context';
import { trainingOn } from '../state/frame';
import { isControllerRoute, keyingLine } from '../confirm/gate';
import { sendNote, writtenIds } from '../confirm/controller';
import { blindNote, fieldSecret } from '../core/secrets';
import { getClip } from './msg/clip';
import css from '../frame/frame.module.css';
import { ReferenceLogPane } from './compose/ReferenceLog';
import { referenceServices } from './compose/reference';
import { worked } from '../core/services';
import { addressService, bookAddrs, sendable, servicesOf, type BookAddr, type ServiceRow } from './compose/service';

export const TEMPLATE = 'GENADMIN_SIMPLE';
/** The only fields a member is asked for (spec section 8), by their screen names. */
export const ASKED = ['to_station', 'subject', 'text'] as const;
type Asked = (typeof ASKED)[number];

export interface FormField {
  key: string;
  label: string;
  kind: string;
  required?: boolean;
  default?: string;
  hint?: string;
  example?: string;
  secret?: boolean;
  check?: string;
  as?: string;
  again?: string;
}

export interface Issue {
  field: string;
  level: string;
  text: string;
  fix: string;
  example?: string;
}

/** Which template keys each member field fills. */
export interface MemberMap {
  to: string[];
  subject: string | null;
  text: string | null;
}

/**
 * To fills the heading-line addressees and the TO lines when the template has them (the real
 * GENADMIN_SIMPLE requires both), else the over-the-air station. Subject is `subj` or `subject`.
 * Text is `remarks` or `text`, else the first required several-line field.
 */
export function memberMap(fields: readonly FormField[]): MemberMap {
  const has = (k: string) => fields.some((f) => f.key === k);
  const addr = ['routing', 'to'].filter(has);
  const to = addr.length ? addr : has('to_station') ? ['to_station'] : [];
  const subject = ['subj', 'subject'].find(has) ?? null;
  const text = ['remarks', 'text'].find(has) ?? fields.find((f) => f.kind === 'lines' && f.required && !to.includes(f.key))?.key ?? null;
  return { to, subject, text };
}

/**
 * The template's keys as the member's fields fill them, over the starting values a draft brings
 * (reply_draft `values`, 80f5721), over the template's defaults.
 */
export function buildRequest(template: string, fields: readonly FormField[], vals: Record<Asked, string>, prec?: string, base: Record<string, string> = {}, more: Record<string, string> = {}): Record<string, string> & { template: string } {
  const map = memberMap(fields);
  const req: Record<string, string> & { template: string } = { template };
  for (const f of fields) req[f.key] = String(f.default ?? '');
  for (const [k, v] of Object.entries(base)) if (k !== 'template' && k !== 'cmd') req[k] = v;
  // The asked fields (askedFields), as typed; a key the form doesn't list is never taken.
  for (const f of askedFields(fields, map)) if (f.key in more) req[f.key] = more[f.key];
  if (prec && fields.some((f) => f.key === 'prec')) req.prec = prec;
  const to = vals.to_station.trim();
  for (const k of map.to) req[k] = to;
  let text = vals.text;
  if (map.subject) req[map.subject] = vals.subject.trim();
  else if (vals.subject.trim()) text = `${vals.subject.trim()}\n${text}`;
  if (map.text) req[map.text] = text;
  return req;
}

/**
 * The fields asked beyond To, Subject and Text (spec section 8's one exception): required, not
 * filled by those three, and with an empty core default, so nothing else would give them a value.
 * In the core's order. The precedence has its own choice and is never one of them.
 */
export function askedFields(fields: readonly FormField[], map: MemberMap = memberMap(fields)): FormField[] {
  const filled = new Set([...map.to, map.subject, map.text].filter((k): k is string => k !== null));
  return fields.filter((f) => f.required && String(f.default ?? '') === '' && !filled.has(f.key) && f.key !== 'prec');
}

/** The member field a core issue belongs to, or null when it is about a field not asked. */
export function issueField(field: string, map: MemberMap): Asked | null {
  if (map.to.includes(field)) return 'to_station';
  if (field && field === map.subject) return 'subject';
  if (field && field === map.text) return 'text';
  return null;
}

/**
 * A core issue in the member's words: an issue about a template field that a member field
 * fills names the member field ("Addressees (heading line) is empty." reads "To (call sign) is
 * empty."), since the member never sees the template's label.
 */
export function issueText(i: Issue, fields: readonly FormField[], map: MemberMap): string {
  const k = issueField(i.field, map);
  const label = fields.find((f) => f.key === i.field)?.label;
  const text = k && label && i.text.startsWith(label) ? labelOf(k) + i.text.slice(label.length) : i.text;
  return `${text} ${i.fix}`.trim();
}

/** What the shown table draws for a value: a secret never. */
export const secretShown = () => t('shown-secret');

/** A shown, not asked, value: plain words first, the procedure term second. */
export function shownValue(key: string, value: string): string {
  if (key === 'prec') return t('shown-prec', { word: maybe(`shown-prec-word.${value}`) ?? value, value });
  if (key === 'class') return t('shown-class', { word: maybe(`shown-class-word.${value}`) ?? value, value });
  if (key === 'dtg') return t('shown-dtg', { value });
  if (key === 'wrap') return t(value === 'Y' ? 'shown-wrap-yes' : 'shown-wrap-no');
  return value === '' ? t('shown-none') : value;
}

/** COMPOSE's own question before Esc drops a typed message (walk defect 19). */
export const leaveQuestion = () => t('compose-leave-title');

/** The member field's label, by its screen name. */
const LABEL_TAG: Record<Asked, string> = { to_station: 'compose-to-label', subject: 'compose-subject-label', text: 'compose-text-label' };
const labelOf = (k: Asked) => t(LABEL_TAG[k]);
const EMPTY: Record<Asked, string> = { to_station: '', subject: '', text: '' };

/** compose_templates' templates, with whether their usual procedure is offered now. */
export interface TemplateChoice {
  id: string;
  title: string;
  prec: string;
  available: boolean;
  why: string;
  /** The usual procedure (compose_templates `procedure`): the one the form takes until another is picked. */
  procedure: string;
  /** Every procedure it may go in (compose_templates `procedures`); left off by a core that names none. */
  procedures?: string[];
  /** The services it may go in (compose_templates `services`); left off by a core that names none. */
  services?: string[];
}

export function templateChoices(r: Record<string, unknown> | null): TemplateChoice[] {
  if (!r || !Array.isArray(r.templates)) return [];
  const procs = new Map<string, Record<string, unknown>>();
  if (Array.isArray(r.procedures)) for (const p of r.procedures as Record<string, unknown>[]) if (p && p.id) procs.set(String(p.id), p);
  return (r.templates as Record<string, unknown>[]).filter((row) => row && row.id).map((row) => {
    const pr = procs.get(String(row.procedure ?? ''));
    return {
      id: String(row.id), title: String(row.title ?? row.id), prec: String(row.prec ?? ''), available: pr ? pr.available !== false : true, why: pr && pr.available === false ? String(pr.why_not ?? t('compose-not-available')) : '',
      procedure: String(row.procedure ?? ''),
      ...(Array.isArray(row.procedures) ? { procedures: (row.procedures as unknown[]).map(String) } : {}),
      ...(Array.isArray(row.services) ? { services: (row.services as unknown[]).map(String) } : {}),
    };
  });
}

/** compose_templates' procedures: id and title as the core gives them, and whether it is offered now. */
export interface ProcedureChoice {
  id: string;
  title: string;
  summary: string;
  available: boolean;
  why: string;
}

export function procedureChoices(r: Record<string, unknown> | null): ProcedureChoice[] {
  if (!r || !Array.isArray(r.procedures)) return [];
  return (r.procedures as Record<string, unknown>[]).filter((p) => p && p.id).map((p) => ({
    id: String(p.id), title: String(p.title ?? p.id), summary: String(p.summary ?? ''),
    available: p.available !== false, why: p.available === false ? String(p.why_not ?? t('compose-not-available')) : '',
  }));
}

/**
 * The procedures COMPOSE offers for a template in a service: the template's own list, in the
 * core's order, less any the service's formats (services_list `formats`, which the core works out)
 * leave out. With no service settled yet, or a service whose formats the core does not name, the
 * template's list is offered and the core's check is the guard. A template with no list offers its
 * usual procedure alone.
 */
export function offeredProcedures(t: TemplateChoice | undefined, formats: readonly string[] | null): string[] {
  if (!t) return [];
  const list = t.procedures?.length ? t.procedures : t.procedure ? [t.procedure] : [];
  return formats && formats.length ? list.filter((p) => formats.includes(p)) : list;
}

export function Compose() {
  const { api, ask, dispatch, state, say, questionOpen } = useFrame();
  const draft = state.draft;
  const template = draft?.template ?? TEMPLATE;
  const [templates, setTemplates] = useState<TemplateChoice[]>([]);
  const [procs, setProcs] = useState<ProcedureChoice[]>([]);
  const pickRefs = { template: useRef<HTMLSelectElement>(null), procedure: useRef<HTMLSelectElement>(null), prec: useRef<HTMLSelectElement>(null) };
  const [fields, setFields] = useState<FormField[] | null>(null);
  /** The service the form on screen was fetched for ('' none): its defaults are that service's. */
  const [formFor, setFormFor] = useState('');
  /** The template and procedure the form on screen is for: a fetch for another service alone keeps it shown. */
  const formOf = useRef('');
  const [title, setTitle] = useState('');
  /** The procedure compose_form says the form is in: shown until compose_templates answers. */
  const [formProc, setFormProc] = useState('');
  /** The address book (book_list): undefined until it answers, null when it can't be read. */
  const [book, setBook] = useState<BookAddr[] | null | undefined>(undefined);
  /** The services the core lists (services_list): null until it answers. */
  const [services, setServices] = useState<ServiceRow[] | null>(null);
  /** The operator's pick for an address the book does not hold; a reply starts from the service of what it answers. */
  const [transport, setTransport] = useState('');
  const [picked, setPicked] = useState(draft?.service ?? '');
  const voiceInput = useRef<HTMLInputElement>(null);
  const voiceSelection = useRef(0);
  const [voiceFile, setVoiceFile] = useState<{ service: string; profile: string; file: File }>();
  const [voicePick, setVoicePick] = useState("");
  const [modePick, setModePick] = useState<{ service: string; mode: string }>();
  const [vals, setVals] = useState<Record<Asked, string>>({
    to_station: (draft?.to ?? '').toUpperCase(), subject: draft?.subject ?? '', text: draft?.text ?? '',
  });
  /** What is typed in the asked fields (askedFields), by template key; started afresh with each form. */
  const [more, setMore] = useState<Record<string, string>>({});
  const [moreOpen, setMoreOpen] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [issues, setIssues] = useState<Issue[]>([]);
  const [preview, setPreview] = useState('');
  const live = useRef(true);
  const draftRevision = useRef(0);
  /** The member field the cursor was last in: Ctrl+Shift+V pastes there. */
  // The first field the member still has to fill: To, else Subject, else Text (a reply_draft
  // fills To and Subject).
  const firstField: Asked = !draft?.to ? 'to_station' : !draft?.subject ? 'subject' : 'text';
  const lastField = useRef<Asked>(firstField);
  const refs = { to_station: useRef<HTMLInputElement>(null), subject: useRef<HTMLInputElement>(null), text: useRef<HTMLTextAreaElement>(null) };

  useEffect(() => {
    let on = true;
    api.compose_templates().then((r) => {
      if (on && r.ok) {
        setTemplates(templateChoices(r));
        setProcs(procedureChoices(r));
      }
    });
    // The address list and the services list say which service an address belongs to. Taken
    // whenever the screen is still shown (`live`), so the first answer is never thrown away.
    api.book_list().then((r) => {
      if (live.current) setBook(bookAddrs(r));
    });
    api.services_list().then((r) => {
      if (live.current) setServices(servicesOf(r));
    });
    return () => {
      on = false;
    };
  }, [api]);

  // The cursor is in the first field the member has to fill, from the first frame, before the
  // form's defaults arrive, so the first keys typed are never lost; nothing moves it afterwards.
  useEffect(() => {
    refs[firstField].current?.focus();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const all = fields ?? [];
  const map = memberMap(all);
  // The template could not be read: every typed field is hidden, as gale-term does.
  const blind = loadError !== null;
  const asked = askedFields(all, map);
  const filled = new Set([...map.to, map.subject, map.text, ...asked.map((f) => f.key)].filter((k): k is string => k !== null));
  const keysFor = (k: Asked): string[] => (k === 'to_station' ? map.to : [k === 'subject' ? map.subject : map.text].filter((x): x is string => x !== null));
  const secretAsked = (k: Asked) => blind || all.some((f) => keysFor(k).includes(f.key) && fieldSecret(f, all));
  const anySecret = blind || all.some((f) => fieldSecret(f, all));
  const shown = all.filter((f) => !filled.has(f.key));
  // A profile whose layout names `fold` in compose-shown folds the rows after it under one line, opened by one key;
  // compose-standard then lists the core's fields the standards set, which stay in view (UI review E15). Classic has no `fold`.
  const shownLayout = layoutOf('compose-shown');
  const foldAt = shownLayout.indexOf('fold');
  const folds = foldAt >= 0;
  const standard = folds ? layoutOf('compose-standard') : [];
  const shownStandard = shown.filter((f) => !folds || standard.includes(f.key));
  const shownMore = shown.filter((f) => folds && !standard.includes(f.key));
  const derived = all.filter((f) => map.to.includes(f.key));
  const precField = all.find((f) => f.key === 'prec');
  const prec = draft?.prec ?? String(precField?.default ?? 'R');
  const precChoices: string[] = Array.isArray((precField as { choices?: unknown } | undefined)?.choices) ? ((precField as unknown as { choices: unknown[] }).choices).map(String) : ['R', 'P', 'O', 'Z'];
  const modem = String(state.status?.modem ?? '');
  // The Key line comes from the template (review N9): its key field when it has one (a key name
  // only, never key material; a secret one is "set, not shown"), else a plain signed message.
  const keyField = all.find((f) => f.key === 'key' || f.kind === 'key');
  const keyText = keyField
    ? t('compose-key-line', { value: fieldSecret(keyField, all) ? secretShown() : String(keyField.default ?? '') || t('shown-none'), label: keyField.label })
    : t('compose-key-plain');
  const has = (k: string) => all.some((f) => f.key === k);
  const station = useStationServices();
  // The message's service, from the address typed: its book entry's; else the operator's pick, or
  // the one service this station can send in when there is only one.
  const toTyped = vals.to_station.trim();
  const addr = addressService(toTyped, book ?? []);
  /** Both lists have answered: until then no service is read from them, and nothing is sent. */
  const listsRead = book !== undefined && services !== null;
  const canSend = sendable(services ?? []);
  const only = canSend.length === 1 ? canSend[0].service : '';
  // No service is read before both lists have answered: a reply's own (the pick it starts from)
  // would move the form to that service's, and back when the address book says otherwise.
  const service = !listsRead ? '' : addr.kind === 'book' ? addr.service : addr.kind === 'unlisted' ? picked || only : '';
  const serviceName = (sv: string) => (services ?? []).find((x) => x.service === sv)?.name ?? sv;
  const notHeld = book === null ? t('compose-not-held-unreadable') : t('compose-not-held', { to: toTyped });
  const serviceText = !listsRead ? t('compose-service-loading')
    : addr.kind === 'empty' ? t('compose-service-empty')
    : addr.kind === 'mixed' ? t('compose-service-mixed', { services: addr.services.join(', ') })
    : addr.kind === 'book' ? t('compose-service-book', { name: serviceName(service) })
    : picked ? t('compose-service-picked', { name: serviceName(picked), why: notHeld })
    : only ? t('compose-service-only', { name: serviceName(only), why: notHeld })
    : t('compose-service-unknown', { why: notHeld });

  // The form, for the message's service (the core's docs/api.md, compose_form `service`): its
  // defaults are that service's, its own address in the originator's lines. Every key but the
  // member's own goes in the request as the form gives it, so a form fetched for no service would
  // send the station's call as the originator in every service. It is fetched again when the
  // service changes; with no service yet (no To) it is the form for none, and still composes.
  useEffect(() => {
    let on = true;
    live.current = true;
    const of = `${template}\u0000${draft?.procedure ?? ''}`;
    // Another service alone keeps the form shown and what is typed in it; a new template or
    // procedure starts afresh.
    const fresh = formOf.current !== of;
    if (fresh) {
      setFields(null);
      // A form fetched again starts unblinded: an error belongs to the form it was given for.
      setLoadError(null);
    }
    api.compose_form({ template, procedure: draft?.procedure, ...(service ? { service } : {}) }).then((r) => {
      if (!on || !live.current) return;
      if (!r.ok) {
        setLoadError(String(r.error ?? t('compose-no-reply')));
        formOf.current = '';
      } else {
        const got = (r.fields as FormField[]) ?? [];
        // The asked fields start from a draft's values (reply_draft), else empty: never a made-up
        // default. For another service alone, what is typed stays.
        setMore((was) => Object.fromEntries(askedFields(got).map((f) => [f.key, (!fresh ? was[f.key] : undefined) ?? draft?.values?.[f.key] ?? ''])));
        setLoadError(null);
        setFields(got);
        setFormFor(service);
        formOf.current = of;
        setTitle(String(r.title ?? template));
        setFormProc(String(r.procedure ?? ''));
      }
    });
    return () => {
      on = false;
      live.current = false;
    };
  }, [api, template, draft?.procedure, service]);
  /** The form on screen is for the message's service: until then its defaults are another's. */
  const formReady = fields !== null && formFor === service;
  const tpl = templates.find((t) => t.id === template);
  /** The template may go in the message's service; one whose services the core doesn't name is left to the core. */
  const offered = (t: TemplateChoice) => !service || !t.services || t.services.includes(service);
  // The procedure: the draft's (a reply's, or the operator's pick), else the template's usual one.
  const serviceRow = services?.find((row) => row.service === service);
  const formats = serviceRow?.formats ?? null;
  const payloadModes = serviceRow?.payloadModes ?? [];
  const voiceModes = draft?.replyTo ? [] : (serviceRow?.voiceModes ?? []).filter((id) =>
    voiceProfile(id) && (id !== 'codec2-700c' || payloadModes.includes('1200S')));
  const voiceId = voiceModes.includes(voicePick) ? voicePick : voiceModes[0];
  const voice = voiceProfile(voiceId);
  const clip = voice && voiceFile?.service === service && voiceFile.profile === voiceId ? voiceFile.file : undefined;
  const payloadMode = modePick?.service === service && payloadModes.includes(modePick.mode)
    ? modePick.mode : payloadModes[0] ?? '';
  const procOffered = offeredProcedures(tpl, formats);
  const procedure = draft?.procedure || tpl?.procedure || formProc;
  const procOf = (id: string) => procs.find((p) => p.id === id);
  const procName = (id: string) => (procOf(id) ? t('compose-proc-name', { title: procOf(id)!.title, id }) : id);

  // The form follows the service: when the service does not offer the template, the usual one if
  // it does, else the first it offers. Never under an open question.
  useEffect(() => {
    if (!service || questionOpen || !tpl || offered(tpl)) return;
    const next = templates.find((t) => t.id === TEMPLATE && offered(t)) ?? templates.find((t) => t.available && offered(t));
    if (!next) return;
    setIssues([]);
    setPreview('');
    dispatch({ type: 'draftSet', template: next.id, prec: next.prec || undefined });
    say(t('compose-say-template-follows', { title: next.title, service: serviceName(service), was: tpl.title }));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [service, template, templates, questionOpen]);

  // The procedure follows the service the same way: one the service leaves out goes back to the
  // template's usual one if the service takes it, else the first it takes. Never under an open question.
  useEffect(() => {
    if (!service || questionOpen || !tpl || !offered(tpl) || !procedure || procOffered.includes(procedure) || !procOffered.length) return;
    const next = procOffered.includes(tpl.procedure) ? tpl.procedure : procOffered[0];
    setIssues([]);
    setPreview('');
    dispatch({ type: 'draftSet', procedure: next === tpl.procedure ? '' : next });
    say(t('compose-say-procedure-follows', { name: procName(next), service: serviceName(service), was: procName(procedure) }));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [service, template, procedure, templates, services, questionOpen]);

  // The procedure goes in the request only when one is picked (or a reply names one): left out, the
  // core uses the template's usual one, which is what COMPOSE shows.
  const fieldsToSend = (form: readonly FormField[] = all) => {
    const req = buildRequest(template, form, vals, draft?.prec, draft?.values, more);
    if (draft?.procedure) req.procedure = draft.procedure;
    if (payloadMode) {
      req.service = service;
      req.payload_mode = payloadMode;
    }
    return transport && isControllerRoute(modem) ? { ...req, transport } : req;
  };
  const fieldIssue = (k: Asked) => issues.find((i) => i.level === 'error' && issueField(i.field, map) === k);
  const otherIssues = issues.filter((i) => i.level === 'error' && issueField(i.field, map) === null && !(i.field === 'prec' && has('prec')) && !asked.some((f) => f.key === i.field));

  // Leaving a field checks the message as typed (compose_check: a read), so a problem shows
  // beside its field before the member asks to send.
  // A new template or precedence is checked at once, when the form for it has come.
  useEffect(() => {
    void checkTyped();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [fields, draft?.prec]);

  const checkTyped = async () => {
    if (!formReady || !(vals.to_station || vals.subject || vals.text || Object.values(more).some(Boolean))) return;
    const r = await api.compose_check(fieldsToSend());
    if (!live.current || !r.ok) return;
    setIssues(Array.isArray(r.issues) ? (r.issues as Issue[]) : []);
    setPreview(r.ready === true && !anySecret ? String(r.preview ?? '') : '');
  };

  const send = () => {
    // The form first, as checkTyped waits for it: without its fields the request has no address
    // keys, and the core's check would name a field the member did fill. No question, nothing sent.
    if (!fields || loadError !== null) {
      return say(loadError !== null ? t('compose-say-form-unreadable', { error: loadError }) : t('compose-say-form-loading'), true);
    }
    const to = vals.to_station.trim();
    // To fills the heading's routing line: station addresses or RIs (core/addresses.ts), before any question.
    const toBad = stationOrRiList(to.toUpperCase(), t('compose-field-to'));
    if (typeof toBad === 'string') return say(t('compose-say-not-sent', { why: toBad }), true);
    // The service, before any question: one send is one service, and none is ever assumed.
    if (!listsRead) return say(t('compose-say-lists-loading'), true);
    if (addr.kind === 'mixed') return say(t('compose-say-mixed', { services: addr.services.join(', ') }), true);
    if (addr.kind === 'unlisted' && !service) {
      return say(canSend.length ? t('compose-say-pick-service', { why: notHeld }) : t('compose-say-no-service', { why: notHeld }), true);
    }
    if (service && tpl && !offered(tpl)) return say(t('compose-say-template-refused', { service: serviceName(service), title: tpl.title }), true);
    if (service && tpl && procedure && !procOffered.includes(procedure)) return say(t('compose-say-procedure-refused', { service: serviceName(service), name: procName(procedure) }), true);
    // An empty To carries no service: the core's check says To is empty, beside the field.
    const reqOf = (form: readonly FormField[]) => (service ? { ...fieldsToSend(form), service } : fieldsToSend(form));
    // The form for this service, as for no other: its defaults carry the service's own address. A
    // send made before the form for a new service has come fetches that form inside the question's
    // check, before anything is checked or written.
    let req = reqOf(all);
    const stale = !formReady;
    const submittedRevision = draftRevision.current;
    ask({
      title: sendTitle(vals.subject.trim(), to, draft?.replyTo),
      gate: 'traffic',
      // The message's service (its address's), and the answered message's: they are one, or it is a crossing.
      service: { items: draft?.replyTo ? [service, draft.service] : [service], what: draft?.replyTo ? t('compose-ask-what-reply', { to, replyTo: draft.replyTo }) : t('compose-ask-what-message', { to }), text: () => Object.values(req).join('\n') },
      check: async () => {
        if (stale) {
          const f = await api.compose_form({ template, procedure: draft?.procedure, ...(service ? { service } : {}) });
          if (!f.ok) return { ok: false, text: t('compose-say-form-unreadable', { error: String(f.error ?? t('compose-no-reply')) }) };
          req = reqOf((f.fields as FormField[]) ?? []);
        }
        const chk = await api.compose_check(req);
        if (!chk.ok) return { ok: false, text: t('compose-say-not-sent', { why: String(chk.error ?? t('compose-no-reply')) }) };
        const got = Array.isArray(chk.issues) ? (chk.issues as Issue[]) : [];
        if (live.current) setIssues(got);
        if (chk.ready === true) return { ok: true };
        const first = got.find((i) => i.level === 'error');
        const f = first ? issueField(first.field, map) : null;
        if (f) refs[f].current?.focus();
        else if (first && asked.some((x) => x.key === first.field)) document.getElementById(`f-more-${first.field}`)?.focus();
        return { ok: false, text: first ? t('compose-say-not-sent', { why: issueText(first, all, map) }) : t('compose-say-not-ready') };
      },
      lines: (m) => [
        keyingLine(m ?? ''),
        t('compose-ask-route', { route: String(m) }),
        t('compose-ask-to-line', { to, urgency: shownValue('prec', prec), form: title || template, procedure: procName(procedure) || t('compose-ask-usual-procedure') }),
        ...(transport ? [t('compose-ask-transport', { transport: transport.toUpperCase() })] : []),
        ...(payloadMode ? [t('compose-ask-payload-mode', { mode: payloadMode })] : []),
        t('compose-ask-key', { key: keyText }),
      ],
      question: sendQuestion(),
      refused: t('compose-refused'),
      // A burst send (gale-key): it writes the message; the question keys it (confirm/controller.ts).
      write: async () => {
        const r = await api.compose_send(req);
        // The write can finish after the operator has started revising the draft.
        if (r.ok && live.current && draftRevision.current !== submittedRevision) {
          const hidden = (Object.keys(vals) as Asked[]).filter(secretAsked);
          const hiddenMore = asked.filter((f) => fieldSecret(f, all)).map((f) => f.key);
          // Clear submitted hidden values that have not been replaced.
          if (hidden.length) setVals((current) => {
            const next = { ...current };
            for (const key of hidden) if (next[key] === vals[key]) next[key] = '';
            return next;
          });
          if (hiddenMore.length) setMore((current) => {
            const next = { ...current };
            for (const key of hiddenMore) if (next[key] === more[key]) next[key] = '';
            return next;
          });
        } else if (r.ok && live.current) {
          setVals(EMPTY);
          setMore(Object.fromEntries(asked.map((f) => [f.key, ''])));
          setPicked('');
          setTransport('');
          setModePick(undefined);
          setIssues([]);
          setPreview('');
        } else if (!r.ok && Array.isArray(r.issues) && live.current) setIssues(r.issues as Issue[]);
        return { ...sendNote(r, t('compose-note-queued', { id: String(r.id), to })), ids: writtenIds(r, 'id') };
      },
    });
  };

  const sendVoice = () => {
    const to = vals.to_station.trim().toUpperCase();
    if (!voice || !clip || !service || !/^[A-Z0-9-]{1,16}$/.test(to)) {
      say(t('compose-say-voice-pick'), true);
      return;
    }
    if (clip.size === 0) {
      say(t('compose-say-voice-empty'), true);
      return;
    }
    const submittedSelection = voiceSelection.current;
    ask({
      title: t('compose-voice-title', { to }),
      gate: 'traffic',
      service: { items: [service], what: t('compose-voice-what', { to }), text: () => to },
      check: async () => {
        const limit = servicesOf(await api.services_list()).find((row) => row.service === service)?.voiceClipMaxBytes;
        if (limit == null) return { ok: false, text: t('compose-voice-limit-unavailable') };
        if (clip.size > limit) {
          return { ok: false, text: t('compose-voice-too-big', { size: clip.size, limit }) };
        }
        return { ok: true };
      },
      lines: () => [t('compose-ask-to', { to }), t('compose-voice-line', { name: voice.name, mode: voice.mode })],
      question: sendQuestion(),
      refused: t('compose-refused'),
      write: async () => {
        let data: ArrayBuffer;
        try {
          data = await clip.arrayBuffer();
        } catch {
          return { error: true, ids: [], text: t('compose-voice-unreadable') };
        }
        const clip_b64 = btoa(String.fromCharCode(...new Uint8Array(data)));
        const reply = await api.send_voice({ to, service, profile: voiceId, clip_b64 });
        // The operator can select another file before the core finishes the first write.
        if (reply.ok && live.current && voiceSelection.current === submittedSelection) {
          setVoiceFile(undefined);
          if (voiceInput.current) voiceInput.current.value = '';
        }
        return { ...sendNote(reply, t('compose-voice-queued', { to })), ids: writtenIds(reply, 'id') };
      },
    });
  };

  // Ctrl+Shift+V: the groups MSG-VIEW's y copied, from the app's own buffer (clip.ts), at the
  // cursor: every line into Text, the first line into To or Subject, never into a hidden field.
  const paste = () => {
    const k = lastField.current;
    const clip = getClip();
    if (!clip) return say(t('compose-say-nothing-copied'), true);
    if (secretAsked(k)) return say(t('compose-say-paste-hidden', { label: labelOf(k) }), true);
    const text = k === 'text' ? clip : clip.split('\n')[0];
    const el = refs[k].current;
    const cur = vals[k];
    const at = el && document.activeElement === el ? [el.selectionStart ?? cur.length, el.selectionEnd ?? cur.length] : [cur.length, cur.length];
    const next = cur.slice(0, at[0]) + (k === 'to_station' ? text.toUpperCase() : text) + cur.slice(at[1]);
    set(k, next);
    el?.focus();
    say(t('compose-say-pasted', { lines: k === 'text' ? clip.split('\n').length : 1, label: labelOf(k) }));
  };

  // No pick changes under an open question (review N12): the question names the template and
  // precedence it was asked about, and the act sends those.
  const pickTemplate = (id: string) => {
    if (questionOpen) return say(t('compose-say-answer-first'), true);
    if (id === template) return;
    const pick = templates.find((x) => x.id === id);
    if (pick && !pick.available) say(t('compose-say-template-why', { id: pick.id, why: pick.why }), true);
    setIssues([]);
    setPreview('');
    // A new template starts from its own usual precedence.
    ++draftRevision.current;
    dispatch({ type: 'draftSet', template: id, prec: pick?.prec || undefined });
  };
  const pickProcedure = (id: string) => {
    if (questionOpen) return say(t('compose-say-answer-first'), true);
    if (id === procedure) return;
    const p = procOf(id);
    if (p && !p.available) return say(t('compose-say-procedure-unavailable', { name: procName(id), why: p.why }), true);
    setIssues([]);
    setPreview('');
    // The template's usual one is kept as no pick, so the draft names a procedure only when it is another.
    ++draftRevision.current;
    dispatch({ type: 'draftSet', procedure: id === tpl?.procedure ? '' : id });
  };
  const pickPrec = (p: string) => {
    if (questionOpen) return say(t('compose-say-answer-first'), true);
    ++draftRevision.current;
    dispatch({ type: 'draftSet', prec: p });
  };

  // Walk defect 19: a draft is not kept once COMPOSE closes (frame.ts: every open of Compose sets
  // it afresh), so Esc with anything typed beyond what the draft started with asks first, here on
  // the screen: y leaves, n or Esc stays. It is not a core question (confirm/controller.ts): it
  // sends and stores nothing, and it works with the core down or a send question in flight.
  const [leaving, setLeaving] = useState(false);
  // The labels of what is typed beyond what the draft started with: the member's fields, then the asked ones.
  const typedFields = (): string[] => [
    ...(Object.keys(vals) as Asked[]).filter((k) => vals[k].trim() !== (k === 'to_station' ? (draft?.to ?? '').toUpperCase() : (k === 'subject' ? draft?.subject : draft?.text) ?? '').trim()).map((k) => labelOf(k)),
    ...asked.filter((f) => (more[f.key] ?? '').trim() !== (draft?.values?.[f.key] ?? '').trim()).map((f) => f.label),
  ];
  const leave = () => {
    if (!typedFields().length) return dispatch({ type: 'back' });
    setLeaving(true);
    say(t('compose-say-leave', { question: leaveQuestion() }));
  };
  const stay = () => {
    setLeaving(false);
    say(t('compose-say-stayed'));
  };

  useActions(leaving ? [
    { ...COMPOSE_KEYS.leaveDropIt, run: () => dispatch({ type: 'back' }) },
    { ...COMPOSE_KEYS.stay, run: stay },
    { ...COMPOSE_KEYS.stay2, run: stay },
  ] : [
    { ...COMPOSE_KEYS.send, run: send },
    { ...COMPOSE_KEYS.pasteCopied, run: paste },
    { ...COMPOSE_KEYS.template, run: () => pickRefs.template.current?.focus() },
    { ...COMPOSE_KEYS.procedure, run: () => pickRefs.procedure.current?.focus() },
    { ...COMPOSE_KEYS.urgency, run: () => pickRefs.prec.current?.focus() },
    ...(folds ? [{ ...COMPOSE_KEYS.more, run: () => setMoreOpen((o) => !o) }] : []),
    { ...COMPOSE_KEYS.back, run: leave },
  ]);

  const focusHelp = (k: Asked) => () => {
    lastField.current = k;
    const f = all.find((x) => keysFor(k).includes(x.key));
    dispatch({ type: 'hover', help: f?.hint ? t('compose-help-field', { label: labelOf(k), hint: f.hint }) + (f.example ? t('compose-help-example', { example: f.example }) : '') : labelOf(k) });
  };
  // A pick is for the address it was made for: another address in To is asked afresh.
  const set = (k: Asked, v: string) => {
    ++draftRevision.current;
    if (k === 'to_station' && v.trim() !== vals.to_station.trim()) {
      setPicked('');
      setModePick(undefined);
    }
    setVals({ ...vals, [k]: v });
  };
  const issueLine = (k: Asked) => {
    const i = fieldIssue(k);
    return i ? <div className={css.issue} data-testid={`issue-${k}`} data-text-id="core">{issueText(i, all, map)}</div> : null;
  };

  // The form's parts by id; which show and in what order is the sheet's layout (compose-fields).
  const formParts: Record<string, ReactNode> = {
    'to': (
      <>
        <label data-testid="compose-to-label" className={css.fieldLabel} htmlFor="f-to">{labelOf('to_station')}</label>
        <input id="f-to" ref={refs.to_station} data-testid="f-to_station" className={secretAsked('to_station') ? `${css.input} ${css.secret}` : css.input} autoComplete="off" spellCheck={false}
          value={vals.to_station} onFocus={focusHelp('to_station')} onBlur={() => void checkTyped()}
          onChange={(e) => set('to_station', e.target.value.toUpperCase())} />
        {issueLine('to_station')}
      </>
    ),
    'service': (
      <>
        {listsRead && addr.kind === 'unlisted' && !only && canSend.length > 0 && (
          <>
            <label data-testid="compose-service-label" className={css.fieldLabel} htmlFor="f-service" {...tt('compose-service-label', { to: toTyped })} />
            <select id="f-service" data-testid="f-service" className={css.input} value={picked} disabled={questionOpen}
              onFocus={() => dispatch({ type: 'hover', help: t('compose-help-service') })}
              onChange={(e) => {
                ++draftRevision.current;
                setPicked(e.target.value);
                setModePick(undefined);
              }}>
              <option value="" {...tt('f-service-pick')} />
              {canSend.map((x) => <option key={x.service} value={x.service}>{x.name}</option>)}
            </select>
          </>
        )}
      </>
    ),
    'subject': (
      <>
        <label data-testid="compose-subject-label" className={css.fieldLabel} htmlFor="f-subject">{labelOf('subject')}</label>
        <input id="f-subject" ref={refs.subject} data-testid="f-subject" className={secretAsked('subject') ? `${css.input} ${css.secret}` : css.input} autoComplete="off" spellCheck={false}
          value={vals.subject} onFocus={focusHelp('subject')} onBlur={() => void checkTyped()} onChange={(e) => set('subject', e.target.value)} />
        {issueLine('subject')}
      </>
    ),
    'text': (
      <>
        <label data-testid="compose-text-label" className={css.fieldLabel} htmlFor="f-text">{labelOf('text')}</label>
        <textarea id="f-text" ref={refs.text} data-testid="f-text" className={secretAsked('text') ? `${css.textarea} ${css.secret}` : css.textarea} rows={6} spellCheck={false}
          value={vals.text} onFocus={focusHelp('text')} onBlur={() => void checkTyped()} onChange={(e) => set('text', e.target.value)} />
        {issueLine('text')}
      </>
    ),
    'asked': (
      <>
        {asked.map((f) => {
          // Spec section 8's one exception (askedFields): the core's label, hint and example.
          const id = `f-more-${f.key}`;
          const hidden = blind || fieldSecret(f, all);
          const choices = Array.isArray((f as { choices?: unknown }).choices) ? ((f as unknown as { choices: unknown[] }).choices).map(String) : null;
          const props = {
            id, 'data-testid': id, value: more[f.key] ?? '', spellCheck: false, disabled: questionOpen,
            onFocus: () => dispatch({ type: 'hover', help: (t('compose-help-field', { label: f.label, hint: f.hint ?? '' }) + (f.example ? t('compose-help-example', { example: f.example }) : '')).trim() }),
            onBlur: () => void checkTyped(),
          };
          const put = (v: string) => {
            ++draftRevision.current;
            setMore({ ...more, [f.key]: v });
          };
          const issue = issues.find((i) => i.level === 'error' && i.field === f.key);
          return (
            <div key={f.key} style={{ display: 'contents' }}>
              <label data-testid="compose-more-label" data-text-id="core" className={css.fieldLabel} htmlFor={id}>{f.label}</label>
              {choices ? (
                <select {...props} className={css.input} onChange={(e) => put(e.target.value)}>
                  <option value="" {...tt('f-more-pick')} />
                  {choices.map((c) => <option key={c} value={c}>{c}</option>)}
                </select>
              ) : ['lines', 'strips', 'addresses', 'metars', 'groups'].includes(f.kind) ? (
                <textarea {...props} className={hidden ? `${css.textarea} ${css.secret}` : css.textarea} rows={3} onChange={(e) => put(e.target.value)} />
              ) : (
                <input {...props} className={hidden ? `${css.input} ${css.secret}` : css.input} autoComplete="off" onChange={(e) => put(e.target.value)} />
              )}
              {issue && <div className={css.issue} data-testid={`issue-more-${f.key}`} data-text-id="core">{issue.text} {issue.fix}</div>}
            </div>
          );
        })}
      </>
    ),
    'transport': (
      <>
        {isControllerRoute(modem) && (
          <>
            <label data-testid="compose-transport-label" className={css.fieldLabel} htmlFor="f-transport" {...tt('compose-transport-label')} />
            <select id="f-transport" data-testid="f-transport" className={css.input} value={transport} disabled={questionOpen}
              onChange={(e) => {
                ++draftRevision.current;
                setTransport(e.target.value);
              }}>
              <option value="" {...tt('f-transport-auto')} />
              <option value="arq" {...tt('f-transport-arq')} />
              <option value="non-arq" {...tt('f-transport-non-arq')} />
            </select>
          </>
        )}
      </>
    ),
    'payload-mode': (
      <>
        {payloadModes.length > 0 && (
          <>
            <label data-testid="compose-payload-mode-label" className={css.fieldLabel} htmlFor="f-payload-mode" {...tt('compose-payload-mode-label')} />
            <select data-testid="f-payload-mode" id="f-payload-mode" className={css.input} value={payloadMode} disabled={questionOpen}
              onChange={(e) => {
                ++draftRevision.current;
                setModePick({ service, mode: e.target.value });
              }}>
              {payloadModes.map((mode) => <option key={mode} value={mode}>{mode}</option>)}
            </select>
          </>
        )}
      </>
    ),
    'voice': (
      <>
        {voice && (
          <>
            {voiceModes.length > 1 && (
              <label data-text-id="compose-voice-profile-label" data-testid="compose-voice-profile-label" className={css.fieldLabel}>{t('compose-voice-profile-label')}
                <select data-testid="f-voice-profile" value={voiceId} disabled={questionOpen} onChange={(e) => setVoicePick(e.target.value)}>
                  {voiceModes.map((id) => <option key={id} value={id}>{voiceProfile(id)?.name}</option>)}
                </select>
              </label>
            )}
            <label data-testid="compose-voice-clip-label" className={css.fieldLabel} htmlFor="f-voice-clip" {...tt('compose-voice-clip-label', { name: voice.name })} />
            <input data-testid="f-voice-clip" key={service + voiceId} ref={voiceInput} id="f-voice-clip" type="file" accept={voice.suffix} disabled={questionOpen}
              onChange={(e) => {
                ++voiceSelection.current;
                const file = e.currentTarget.files?.[0];
                setVoiceFile(file ? { service, profile: voiceId, file } : undefined);
              }} />
            <button data-testid="compose-send-voice-clip" type="button" disabled={!clip || questionOpen} onClick={sendVoice} {...(clip ? tt('compose-send-voice-clip-named', { name: clip.name }) : tt('compose-send-voice-clip'))} />
          </>
        )}
      </>
    ),
    'template': (
      <>
        <label data-testid="compose-template-label" className={css.fieldLabel} htmlFor="f-template" {...tt('compose-template-label')} />
        <select id="f-template" ref={pickRefs.template} data-testid="f-template" className={css.input} value={template} disabled={questionOpen}
          onFocus={() => dispatch({ type: 'hover', help: t('compose-help-template') })}
          onChange={(e) => pickTemplate(e.target.value)}>
          {!templates.some((t) => t.id === template) && <option value={template}>{template}</option>}
          {templates.map((tc) => <option key={tc.id} value={tc.id}>{t('f-template-option', { title: tc.title, id: tc.id })}{tc.available ? '' : t('f-template-not-available')}{offered(tc) ? '' : t('f-template-not-for', { service: serviceName(service) })}</option>)}
        </select>
      </>
    ),
    'procedure': (
      <>
        <label data-testid="compose-procedure-label" className={css.fieldLabel} htmlFor="f-procedure" {...tt('compose-procedure-label')} />
        <select id="f-procedure" ref={pickRefs.procedure} data-testid="f-procedure" className={css.input} value={procedure} disabled={questionOpen}
          onFocus={() => dispatch({ type: 'hover', help: t('compose-help-procedure') + (procOf(procedure)?.summary ? t('compose-help-procedure-summary', { name: procName(procedure), summary: procOf(procedure)!.summary }) : '') + t('compose-help-procedure-tail') })}
          onChange={(e) => pickProcedure(e.target.value)}>
          {!procOffered.includes(procedure) && procedure && <option value={procedure}>{procName(procedure)}</option>}
          {procOffered.map((id) => <option key={id} value={id}>{procName(id)}{id === tpl?.procedure ? t('f-procedure-usual') : ''}{procOf(id) && !procOf(id)!.available ? t('f-procedure-unavailable', { why: procOf(id)!.why }) : ''}</option>)}
        </select>
      </>
    ),
    'precedence': (
      <>
        {has('prec') && (
          <>
            <label data-testid="compose-precedence-label" className={css.fieldLabel} htmlFor="f-prec" {...tt('compose-precedence-label')} />
            <select id="f-prec" ref={pickRefs.prec} data-testid="f-prec" className={css.input} value={prec} disabled={questionOpen}
              onFocus={() => dispatch({ type: 'hover', help: precField?.hint ? t('compose-help-urgency', { hint: precField.hint }) : t('compose-help-urgency-plain') })}
              onChange={(e) => pickPrec(e.target.value)}>
              {precChoices.map((c) => <option key={c} value={c}>{shownValue('prec', c)}</option>)}
            </select>
            {issues.filter((i) => i.field === 'prec' && i.level !== 'tip').map((i, n) => <div key={n} className={css.issue} data-testid="issue-prec" data-text-id="core">{i.text} {i.fix}</div>)}
          </>
        )}
      </>
    ),
  };
  // The shown table's rows by id, in the order the sheet's layout gives (compose-shown); the ids after `fold` only while it is open.
  const shownIds = shownLayout.filter((_, i) => !folds || i <= foldAt || moreOpen);
  const shownParts: Record<string, ReactNode> = {
    'derived': (
      <>
          {derived.map((f) => (
            <tr key={f.key} data-testid={`shown-${f.key}`}>
              <th data-testid="shown-derived-label" data-text-id="core">{f.label}</th>
              <td data-testid="shown-derived-value">{fieldSecret(f, all) ? secretShown() : t('shown-derived-value', { to: vals.to_station.trim() || t('compose-unknown') })}</td>
            </tr>
          ))}
      </>
    ),
    'shown': (
      <>
          {shown.map((f) => (
            <tr key={f.key} data-testid={`shown-${f.key}`}>
              <th data-testid="shown-field-label" data-text-id="core">{f.label}</th>
              <td data-testid="shown-field-value">{fieldSecret(f, all) ? secretShown() : shownValue(f.key, f.key !== 'prec' ? String(f.default ?? '') : prec)}</td>
            </tr>
          ))}
      </>
    ),
    'shown-standard': (
      <>
          {shownStandard.map((f) => (
            <tr key={f.key} data-testid={`shown-${f.key}`}>
              <th data-testid="shown-field-label" data-text-id="core">{f.label}</th>
              <td data-testid="shown-field-value">{fieldSecret(f, all) ? secretShown() : shownValue(f.key, f.key !== 'prec' ? String(f.default ?? '') : prec)}</td>
            </tr>
          ))}
      </>
    ),
    'shown-more': (
      <>
          {shownMore.map((f) => (
            <tr key={f.key} data-testid={`shown-${f.key}`}>
              <th data-testid="shown-field-label" data-text-id="core">{f.label}</th>
              <td data-testid="shown-field-value">{fieldSecret(f, all) ? secretShown() : shownValue(f.key, String(f.default ?? ''))}</td>
            </tr>
          ))}
      </>
    ),
    'fold': (
      <>
          {folds && (
            <tr data-testid="shown-more">
              <th data-testid="shown-more-label" {...tt('shown-more-label', { n: shownMore.length + 2 + (keyField ? 0 : 1) })} />
              <td data-testid="shown-more-value" {...tt(moreOpen ? 'shown-more-closes' : 'shown-more-opens', { key: COMPOSE_KEYS.more.show ?? COMPOSE_KEYS.more.key })} />
            </tr>
          )}
      </>
    ),
    'class': (
      <>
          {!has('class') && <tr data-testid="shown-class"><th data-testid="shown-class-label" {...tt('shown-class-label')} /><td data-testid="shown-class-value" {...tt('shown-class-value')} /></tr>}
      </>
    ),
    'dtg': (
      <>
          {!has('dtg') && <tr data-testid="shown-dtg"><th data-testid="shown-dtg-label" {...tt('shown-dtg-label')} /><td data-testid="shown-dtg-value" {...tt('shown-dtg-value')} /></tr>}
      </>
    ),
    'from': (
      <>
          {!has('from') && <tr data-testid="shown-from"><th data-testid="shown-from-label" {...tt('shown-from-label')} /><td data-testid="shown-from-value" {...tt('shown-from-value', { station: state.status?.station ?? t('compose-unknown') })} /></tr>}
      </>
    ),
    'serial': (
      <>
          <tr data-testid="shown-serial"><th data-testid="shown-serial-label" {...tt('shown-serial-label')} /><td data-testid="shown-serial-value" {...tt('shown-serial-value')} /></tr>
      </>
    ),
    'route': (
      <>
          <tr data-testid="shown-route"><th data-testid="shown-route-label" {...tt('shown-route-label')} /><td data-testid="shown-route-value" {...tt('shown-route-value', { route: modem || t('compose-unknown') })} /></tr>
      </>
    ),
    'service': (
      <>
          <tr data-testid="shown-service"><th data-testid="shown-service-label" {...tt('shown-service-label')} /><td data-testid="shown-service-value" data-text-id={textIdOf(serviceText)}>{serviceText}</td></tr>
      </>
    ),
    'key': (
      <>
          {!keyField && <tr data-testid="shown-key"><th data-testid="shown-key-label" {...tt('shown-key-label')} /><td data-testid="shown-key-value" {...tt('shown-key-value')} /></tr>}
      </>
    ),
    'training': (
      <>
          {trainingOn(state) && <tr><th data-testid="shown-training-label" {...tt('shown-training-label')} /><td data-testid="shown-training-value" {...tt('shown-training-value')} /></tr>}
      </>
    ),
  };

  const form = (
    <section className={state.link === 'up' ? css.screen : `${css.screen} ${css.stale}`} data-testid="screen-MSG-COMPOSE">
      <h1 data-testid="compose-title" className={css.h1} {...(draft?.replyTo ? tt('compose-title-reply', { replyTo: draft.replyTo }) : tt('compose-title'))} />
      {leaving && (
        <div className={css.panel} data-testid="compose-leave" role="alertdialog" aria-label={t('compose-leave-aria')}>
          <div data-testid="compose-leave-title" className={css.panelTitle}>{leaveQuestion()}</div>
          <div data-testid="compose-leave-typed" {...tt('compose-leave-typed', { typed: typedFields().join(', ') })} />
          <div data-testid="compose-leave-keys"><b {...tt('compose-leave-keys-y')} />{t('compose-leave-keys-leaves')}<b {...tt('compose-leave-keys-n')} />{t('compose-leave-keys-or')}<b {...tt('compose-leave-keys-esc')} />{t('compose-leave-keys-stays')}</div>
        </div>
      )}
      {loadError && <p data-testid="compose-error" className={css.errorText} {...tt('compose-error', { error: loadError })} />}
      {blind && <p className={css.errorText} data-testid="blind-note">{blindNote()}</p>}
      <div data-testid="compose-form" className={css.form}>
        {layoutOf('compose-fields').map((id) => <Fragment key={id}>{formParts[id]}</Fragment>)}
      </div>
      {otherIssues.length > 0 && (
        <ul className={css.errorText} data-testid="issues-other">
          {otherIssues.map((i, n) => <li data-testid="issues-other-item" data-text-id="core" key={n}>{i.text} {i.fix}</li>)}
        </ul>
      )}
      <table className={css.shown} data-testid="shown" data-lists={listsRead ? 'read' : 'loading'}>
        <caption data-testid="shown-caption">{t('shown-caption')}{title ? t('shown-caption-title', { title }) : ''}</caption>
        <tbody>
          {shownIds.map((id) => <Fragment key={id}>{shownParts[id]}</Fragment>)}
        </tbody>
      </table>
      {preview && <pre className={css.preview} data-testid="preview" data-text-id="core">{preview.replace(/\r+\n/g, '\n')}</pre>}
    </section>
  );
  const refs2 = station.known ? referenceServices(worked(station), service) : [];
  if (!refs2.length) return form;
  // Dual-use compose: each other service's log beside the form, read only.
  return (
    <div style={{ display: 'grid', gridTemplateColumns: 'minmax(0, 3fr) minmax(0, 2fr)', gap: '1ch', alignItems: 'start' }} data-testid="compose-dual">
      {form}
      <div>{refs2.map((x) => <ReferenceLogPane key={x.service} svc={x} />)}</div>
    </div>
  );
}
