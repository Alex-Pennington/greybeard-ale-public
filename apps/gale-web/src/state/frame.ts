// Frame state: React context + useReducer (spec section 0). The layer lives here so every
// later screen reads the same one (spec section 8).

import { inLayer, screenDef, type Layer } from '../screens';
import type { CoreReply, LinkState, Status } from '../core/types';

/**
 * The radio side as the frame last read it (App.tsx polls it on every screen): scanner_status
 * and station_health. The header's state word, the status strip's clock, GPS and health, and the
 * no-data band read it (frame/radio-state.ts). null until the first reply.
 */
export interface RadioRead {
  scanner: CoreReply | null;
  health: CoreReply | null;
  /** services_list (core/services.ts): the services this station works, for every send's check. */
  services: CoreReply | null;
  /** receivers_status: the station controller's radio table (frame/fit.ts says what is fitted from it). */
  receivers: CoreReply | null;
  /** tuner_status: whether a tuner is fitted (frame/fit.ts tunerFit). */
  tuner: CoreReply | null;
}

/** What the key reference (HELP) shows for the screen it was opened from. */
export interface KeysFor {
  screen: string;
  actions: { key: string; label: string }[];
}

export const THEMES = ['amber', 'green', 'day'] as const;
export type Theme = (typeof THEMES)[number];

/** Text size in percent, steps of 10 (spec section 1). */
export const SCALE_MIN = 60;
export const SCALE_MAX = 200;
export const SCALE_STEP = 10;

/**
 * What MSG-COMPOSE opens with: a reply (To set to the sender) or a draft (COMTRAFICSUM, W2).
 * Only what the member fills in, plus the template and precedence a draft names.
 */
export interface Draft {
  to?: string;
  subject?: string;
  text?: string;
  /** The message this answers: Compose is headed "Reply to <id>". */
  replyTo?: string;
  template?: string;
  prec?: string;
  /**
   * The procedure: the one the message came in (reply_draft), or the operator's pick on COMPOSE.
   * Left off, the template's usual one. It goes in compose_form, compose_check and compose_send.
   */
  procedure?: string;
  /** The form's starting values by template key (reply_draft `values`): under the member's fields. */
  values?: Record<string, string>;
  /** The service of the message this answers (its `service`, or `world` for one release): the send refuses another service's. */
  service?: string;
}

export interface FrameState {
  screen: string;
  /** Screens Esc goes back to, oldest first. */
  stack: string[];
  layer: Layer;
  theme: Theme;
  scale: number;
  link: LinkState;
  status: Status | null;
  /** One line under the action bar: a result or a refusal. */
  /** A result on the help line; `detail` is core text shown as its hover. */
  note: { text: string; error: boolean; detail?: string } | null;
  /** Help for the item under the mouse or the focused field. */
  hover: string | null;
  /** The screen the guide was opened from. */
  guideFor: string | null;
  /** First start: the core has no call yet. Only the first-run screen shows. */
  setup: boolean;
  /**
   * Bumped every time a screen is shown, even the same id again: a question asked on one
   * showing of a screen is never answered on another (confirm/controller.ts).
   */
  inst: number;
  /** The message MSG-VIEW shows (its id), set when a list opens it. */
  msg: string | null;
  /** What MSG-COMPOSE starts from; every open of Compose sets it, so an old one never returns. */
  draft: Draft | null;
  /**
   * First start just set the call: the STATION screen shows it, with the fingerprint, until
   * the operator moves on (review N6). Cleared when they do.
   */
  firstStart: { call: string; fingerprint: string; next: string } | null;
  /**
   * Training is on: the core's practice station answers (W4). Set from every reply the core
   * gives (core/training.ts trainingOf: "training": true on each one while it is on, and the
   * training calls' own `on`), so the banner and the store in use change together.
   */
  training: boolean;
  /** The radio side's last reads (App.tsx), for the header, the status strip and the no-data band. */
  radio: RadioRead;
  /** The form FORM-EDIT shows (its id), set when FORMS opens it. */
  form: string | null;
  /** The screen the key reference was opened from, and its keys then. */
  keysFor: KeysFor | null;
}

export const initialFrame: FrameState = {
  screen: 'MAIN',
  stack: [],
  layer: 'operate',
  theme: 'amber',
  scale: 100,
  link: 'connecting',
  status: null,
  note: null,
  hover: null,
  guideFor: null,
  setup: false,
  inst: 0,
  msg: null,
  draft: null,
  firstStart: null,
  training: false,
  radio: { scanner: null, health: null, services: null, receivers: null, tuner: null },
  form: null,
  keysFor: null,
};

/** The first-run screen's id, as gale-term's. */
export const FIRST_RUN = 'first-run';

export type FrameAction =
  | { type: 'open'; screen: string; msg?: string; draft?: Draft; form?: string }
  | { type: 'back' }
  | { type: 'main' }
  | { type: 'guide' }
  | { type: 'layer'; layer?: Layer }
  | { type: 'theme' }
  | { type: 'scale'; by: 1 | -1 | 0 }
  | { type: 'link'; link: LinkState }
  | { type: 'status'; status: Status | null }
  | { type: 'note'; text: string; error?: boolean; detail?: string }
  | { type: 'clearNote' }
  | { type: 'hover'; help: string | null }
  | { type: 'setup'; on: boolean }
  | { type: 'firstStart'; done: FrameState['firstStart'] }
  | { type: 'training'; on: boolean }
  | { type: 'radio'; scanner?: CoreReply | null; health?: CoreReply | null; services?: CoreReply | null; receivers?: CoreReply | null; tuner?: CoreReply | null }
  | { type: 'keys'; keysFor: KeysFor }
  /** `procedure` '': the template's usual one. */
  | { type: 'draftSet'; template?: string; prec?: string; procedure?: string };

/** May screen `id` show in `layer`? The guide follows the screen it is for. */
export function screenAllowed(id: string, layer: Layer, guideFor: string | null = null): boolean {
  if (id === 'guide') return guideFor === null || guideFor === FIRST_RUN || screenAllowed(guideFor, layer);
  if (id === FIRST_RUN) return false; // only the core's setup mode shows it
  return inLayer(screenDef(id), layer) && screenDef(id).id === id;
}

const NAVIGATION = new Set<FrameAction['type']>(['open', 'back', 'main', 'guide', 'layer', 'keys']);

/**
 * W4: training was turned on or off, so another store answers now. Every open screen is shown
 * afresh (a new showing: it reads again, and a question asked on the old one is never answered),
 * and what it held from the other store is dropped: the message MSG-VIEW was showing (it goes
 * back to the in box), MSG-VIEW in the Esc stack, and Compose's draft (as gale-term
 * training_seen does).
 */
function flipTraining(s: FrameState, on: boolean): FrameState {
  if (on === s.training) return s;
  return {
    ...s,
    training: on,
    screen: s.screen === 'MSG-VIEW' ? 'MSG-INBOX' : s.screen,
    stack: s.stack.filter((id) => id !== 'MSG-VIEW'),
    msg: null,
    draft: null,
    hover: null,
    inst: s.inst + 1,
  };
}

/** First start lets the guide open from its own screen, and Esc or q come back from it (W4). */
function setupGuideMove(s: FrameState, a: FrameAction): boolean {
  if (a.type === 'guide') return s.screen === FIRST_RUN;
  if (a.type === 'back' || a.type === 'main') return s.screen === 'guide';
  return false;
}

export function frameReducer(s: FrameState, a: FrameAction): FrameState {
  const next = step(s, a);
  if (next !== s && (next.screen !== s.screen || next.layer !== s.layer || next.setup !== s.setup)) {
    return { ...next, inst: s.inst + 1 };
  }
  return next;
}

function step(s: FrameState, a: FrameAction): FrameState {
  if (a.type === 'setup') {
    if (a.on === s.setup) return s;
    return a.on
      ? { ...s, setup: true, screen: FIRST_RUN, stack: [], guideFor: null, layer: 'operate', hover: null }
      : { ...s, setup: false, screen: s.firstStart ? 'STATION' : 'MAIN', stack: [], guideFor: null, hover: null };
  }
  // First start: nothing leaves the first-run screen until the core has a call, but its guide.
  if (s.setup && NAVIGATION.has(a.type)) {
    if (!setupGuideMove(s, a)) return s;
    if (a.type === 'guide') return { ...s, guideFor: FIRST_RUN, screen: 'guide', stack: [FIRST_RUN], hover: null, note: null };
    return { ...s, screen: FIRST_RUN, stack: [], hover: null, note: null };
  }
  switch (a.type) {
    case 'open': {
      // A screen outside the layer never opens (spec section 8): F8 first.
      if (!screenAllowed(a.screen, s.layer)) return s;
      const msg = a.msg ?? s.msg;
      const draft = a.screen === 'MSG-COMPOSE' ? a.draft ?? null : s.draft;
      const form = a.form ?? s.form;
      if (a.screen === s.screen) {
        // The same screen again: only a different message or form, or a new draft, opens it afresh.
        if (msg === s.msg && form === s.form && a.draft === undefined) return s;
        return { ...s, msg, draft, form, hover: null, note: null, inst: s.inst + 1 };
      }
      return { ...s, screen: a.screen, msg, draft, form, stack: [...s.stack, s.screen].slice(-32), hover: null, note: null };
    }
    case 'back': {
      const stack = s.stack.filter((id) => screenAllowed(id, s.layer, id === 'guide' ? s.guideFor : null));
      if (stack.length === 0) return s.screen === 'MAIN' ? s : { ...s, screen: 'MAIN', stack: [], hover: null, note: null };
      return { ...s, screen: stack[stack.length - 1], stack: stack.slice(0, -1), hover: null, note: null };
    }
    case 'main':
      return { ...s, screen: 'MAIN', stack: [], hover: null, note: null };
    case 'guide':
      if (s.screen === 'guide') return s;
      return { ...s, guideFor: s.screen, screen: 'guide', stack: [...s.stack, s.screen].slice(-32), hover: null, note: null };
    case 'layer': {
      const layer = a.layer ?? (s.layer === 'operate' ? 'station' : 'operate');
      if (layer === s.layer) return s;
      if (layer === 'station') return { ...s, layer, hover: null };
      // Back to Operate: every Station screen closes, on screen and in the Esc stack, and
      // the operator lands on an Operate screen (spec section 8).
      const stack = s.stack.filter((id) => id !== 'guide' && screenAllowed(id, 'operate'));
      const keep = s.screen !== 'guide' && screenAllowed(s.screen, 'operate');
      return {
        ...s,
        layer,
        screen: keep ? s.screen : 'MAIN',
        stack: keep ? stack : [],
        guideFor: null,
        hover: null,
      };
    }
    case 'theme':
      return { ...s, theme: THEMES[(THEMES.indexOf(s.theme) + 1) % THEMES.length] };
    case 'scale': {
      const scale = a.by === 0 ? 100 : Math.min(SCALE_MAX, Math.max(SCALE_MIN, s.scale + a.by * SCALE_STEP));
      return { ...s, scale };
    }
    case 'link':
      return { ...s, link: a.link };
    case 'status':
      // A status the practice station answered says training on every reply (W4).
      return a.status?.ok && a.status.setup_needed !== true ? flipTraining({ ...s, status: a.status }, a.status.training === true) : { ...s, status: a.status };
    case 'training':
      return flipTraining(s, a.on);
    case 'note':
      return { ...s, note: { text: a.text, error: a.error ?? false, ...(a.detail ? { detail: a.detail } : {}) } };
    case 'clearNote':
      return { ...s, note: null };
    case 'hover':
      return { ...s, hover: a.help };
    case 'firstStart':
      return { ...s, firstStart: a.done };
    case 'radio':
      return {
        ...s,
        radio: {
          scanner: a.scanner === undefined ? s.radio.scanner : a.scanner,
          health: a.health === undefined ? s.radio.health : a.health,
          services: a.services === undefined ? s.radio.services : a.services,
          receivers: a.receivers === undefined ? s.radio.receivers : a.receivers,
          tuner: a.tuner === undefined ? s.radio.tuner : a.tuner,
        },
      };
    case 'draftSet':
      // Compose's template, procedure and precedence pick (B): kept with the draft, so the guide's type page
      // and a return to Compose name the one picked. Not a navigation: the screen stays as it is.
    {
      const d: Draft = { ...(s.draft ?? {}) };
      // Another template: the procedure a reply named was for the old one, so the template's usual one is used.
      if (a.template !== undefined && a.template !== d.template) {
        d.template = a.template;
        delete d.procedure;
      }
      if (a.procedure === '') delete d.procedure;
      else if (a.procedure !== undefined) d.procedure = a.procedure;
      if (a.prec !== undefined) d.prec = a.prec;
      return { ...s, draft: d };
    }
    case 'keys': {
      // The key reference opens over any screen (Shift+F1), as the guide does.
      if (s.screen === 'HELP') return { ...s, keysFor: a.keysFor };
      return { ...s, keysFor: a.keysFor, screen: 'HELP', stack: [...s.stack, s.screen].slice(-32), hover: null, note: null };
    }
  }
}

/** Training is on, by the core's last word (every reply says it: "training": true). */
export function trainingOn(s: FrameState): boolean {
  return s.training;
}
