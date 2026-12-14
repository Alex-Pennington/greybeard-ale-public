// Screen ids, keys and layers. Ids and keys are gale-term-mm-bbs-screens.md v1.2's; the
// F-keys are gale-web-screens.md section 2's. Section 8 (v1.1) splits them into two layers:
// Operate (the default: inbox, read, compose, send, outbox, status) and Station (setup,
// behind F8). Labels put plain words first and the procedure term second.
//
// A screen's label and help, its key and F-key, and whether it is on the rail come from the
// profile's sheet (src/sheet.ts): text screen-<ID> and screen-<ID>.help, key table "screens",
// layout "rail". This file keeps what is not the operator's to read: the id, layer and step.

import { keysOf, layoutOf, t } from './sheet';

export type Layer = 'operate' | 'station';

export interface ScreenDef {
  id: string;
  /** Plain words first, the procedure term second. */
  label: string;
  /** Single letter from the main screen (v1.2 section 2). */
  key?: string;
  /** F-key from any screen (gale-web section 2). */
  fkey?: string;
  /** Which layer shows it. 'both' is always shown. */
  layer: Layer | 'both';
  help: string;
  /** The build step that brings its contents (gale-web section 7). */
  step: string;
  /** Shown on the key-map rail. MSG-VIEW opens from a list, never from the rail. */
  rail: boolean;
}

/** What a screen is, apart from what the sheet says about it. */
interface ScreenBase { id: string; layer: Layer | 'both'; step: string }

/** A screen as the components read it: the base, with the sheet's words, keys and rail read on use. */
function fromSheet(b: ScreenBase): ScreenDef {
  return {
    id: b.id, layer: b.layer, step: b.step,
    get label() { return t(`screen-${b.id}`); },
    get help() { return t(`screen-${b.id}.help`); },
    get key() { return keysOf('screens')[b.id]?.key; },
    get fkey() { return keysOf('screens')[b.id]?.fkey; },
    get rail() { return layoutOf('rail').includes(b.id); },
  };
}

export const SCREENS: ScreenDef[] = ([
  { id: 'MAIN', layer: 'both', step: 'W0' },
  { id: 'MSG-INBOX', layer: 'operate', step: 'W1' },
  { id: 'MSG-VIEW', layer: 'operate', step: 'W1' },
  { id: 'MSG-COMPOSE', layer: 'operate', step: 'W1' },
  { id: 'NET', layer: 'operate', step: 'NET' },
  { id: 'DUTY', layer: 'operate', step: 'DUTY' },
  { id: 'MONTHLY', layer: 'operate', step: 'MONTHLY' },
  { id: 'CHAT', layer: 'operate', step: 'CHAT' },
  { id: 'MSG-OUTBOX', layer: 'operate', step: 'W1' },
  { id: 'STATION', layer: 'both', step: 'W1' },
  { id: 'MSG-PENDING', layer: 'station', step: 'W1' },
  { id: 'MSG-SEARCH', layer: 'station', step: 'W2' },
  { id: 'MSG-ACTIVITY', layer: 'station', step: 'W2' },
  { id: 'MSG-REPORTS', layer: 'station', step: 'W2' },
  { id: 'BBS-SETUP', layer: 'station', step: 'W3' },
  { id: 'BBS-GUARD', layer: 'station', step: 'W3' },
  { id: 'BBS-ROUTES', layer: 'station', step: 'W3' },
  { id: 'TUNER', layer: 'station', step: 'W3' },
  { id: 'RESENDS', layer: 'station', step: 'W2' },
  { id: 'TRAINING', layer: 'station', step: 'W4' },
  // The radio side (appliance-core 80f5721 docs/api.md "The radio side"; gale-term's Incoming,
  // Contacts, Details and Captures views). Ids are the core's guide pages (guide/RADIO.page and
  // the rest). All five are Station setup: spec section 8 keeps Operate to inbox, read, compose,
  // send, outbox and status. Keys are letters free on MAIN: k calls, w who was heard, d the
  // scanner, h health, v recordings (gale-term's v).
  { id: 'CALLS', layer: 'station', step: 'R1' },
  { id: 'HEARD', layer: 'station', step: 'R1' },
  { id: 'RADIO', layer: 'station', step: 'R1' },
  { id: 'HEALTH', layer: 'station', step: 'R1' },
  { id: 'CAPTURES', layer: 'station', step: 'R1' },
  // The modem receive log (station design v0.2, phase 1, item 4): every receive stream's events,
  // both receivers merged (rx_log, a core ask). Station setup with the radio screens; y is free.
  { id: 'RX-LOG', layer: 'station', step: 'V2' },
  // gale-term parity (gale-term's Details, Settings, F1 Help, forms and keymaster views, and its
  // data-error screen). DETAILS is status, so both layers; the rest of setup is Station setup.
  // Keys are letters free on MAIN in any case (Caps Lock: no two screen keys differ only in
  // case): n details (the radio side now; gale-term's i is STATION here), x settings (gale-term's O
  // is o, OUTBOX, here), f forms (gale-term f), j keymasters and cards.
  { id: 'DETAILS', layer: 'both', step: 'P1' },
  { id: 'SETTINGS', layer: 'station', step: 'S1' },
  // Station settings control (the design of 2026-11-26; core asks 24-31). The records keep their
  // own screens, each with list, prefilled edit and remove. MAIN has no free letter left for
  // them (z aside), so they open from SETTINGS (n, c, b) and from the rail.
  { id: 'SCHEDULE', layer: 'station', step: 'S1' },
  { id: 'CHANNELS', layer: 'station', step: 'S1' },
  { id: 'BOOK', layer: 'station', step: 'S1' },
  // The station's steps (stage 3 item 3; the core's docs/api.md, "Steps"): the dummy-load, first on-air and
  // ALE ANSWER steps in place of the root CLI steps (bench and PTT are the engineering kiosk's, 2026-12-04). No MAIN letter is free: it opens from SETTINGS (p) and the rail.
  { id: 'STEPS', layer: 'station', step: 'S3' },
  { id: 'FORMS', layer: 'station', step: 'P1' },
  { id: 'FORM-EDIT', layer: 'station', step: 'P1' },
  { id: 'KEYS', layer: 'station', step: 'P1' },
  { id: 'HELP', layer: 'both', step: 'P1' },
  { id: 'NO-DATA', layer: 'both', step: 'P1' },
  { id: 'guide', layer: 'both', step: 'W4' },
] as ScreenBase[]).map(fromSheet);

/**
 * Dev build only; `vite build` replaces import.meta.env.DEV with false and drops it. The ?. lets
 * Node (the round-trip harness imports this file, where import.meta.env is undefined) read it too.
 */
const DEV_CONFIRM: ScreenDef | null = import.meta.env?.DEV
  ? fromSheet({ id: 'DEV-CONFIRM', layer: 'both', step: 'W0' })
  : null;

/** First start (gale-term's first-run): shown only while the core has no call. */
export const FIRST_RUN_DEF: ScreenDef = fromSheet({ id: 'first-run', layer: 'both', step: 'W1' });

/**
 * The core's screen id for `?` on a gale-web screen (W4; docs/guide.md: MSG-*, BBS-*, MAIN,
 * FORM-<id>, TYPE-<id>). First start is the SETUP form's page, as gale-term's CORE_SCREEN has it.
 * Every other id goes as it is: the core answers a screen with no page of its own with MAIN's,
 * found false.
 */
export function coreScreenId(id: string, form: string | null = null): string {
  if (id === 'FORM-EDIT' && form) return `FORM-${form}`;
  return id === FIRST_RUN_DEF.id ? 'FORM-SETUP' : id;
}

/** The gale-web screen a core screen id names (a walkthrough step's screen), or null. */
export function screenForCore(core: string): string | null {
  const s = SCREENS.find((x) => x.id === core && x.id !== 'guide');
  return s ? s.id : null;
}

export function screenDef(id: string): ScreenDef {
  if (id === FIRST_RUN_DEF.id) return FIRST_RUN_DEF;
  return SCREENS.find((s) => s.id === id) ?? (DEV_CONFIRM && id === DEV_CONFIRM.id ? DEV_CONFIRM : SCREENS[0]);
}

export function inLayer(s: ScreenDef, layer: Layer): boolean {
  return s.layer === 'both' || s.layer === layer || (layer === 'station' && s.layer === 'operate');
}

export interface FKey {
  fkey: string;
  label: string;
  /** Operate shows only the F-keys whose layer is operate or both. */
  layer: Layer | 'both';
  help: string;
}

/** The F-key bar's actions, in bar order, with the layer each shows in; key, label and help are the sheet's. */
const FKEY_ACTIONS: { action: string; layer: Layer | 'both' }[] = [
  { action: 'guide', layer: 'both' },
  { action: 'compose', layer: 'both' },
  { action: 'inbox', layer: 'both' },
  { action: 'pending', layer: 'station' },
  { action: 'outbox', layer: 'both' },
  { action: 'search', layer: 'station' },
  { action: 'activity', layer: 'station' },
  // F8 changes layer: from Operate it opens station setup, from Station setup it goes back.
  { action: 'layer', layer: 'both' },
  { action: 'routes', layer: 'station' },
  { action: 'main', layer: 'both' },
  { action: 'emcon', layer: 'both' },
  { action: 'theme', layer: 'both' },
];

export function fkeyBar(layer: Layer): FKey[] {
  const table = keysOf('fkeys');
  return FKEY_ACTIONS.filter((k) => k.layer === 'both' || k.layer === layer).map((k) => {
    const e = table[k.action === 'layer' ? (layer === 'operate' ? 'layer-station' : 'layer-operate') : k.action] ?? {};
    return { fkey: e.key ?? '', label: e.label ?? '', layer: k.layer, help: e.help ?? '' };
  });
}

/** The screen an F-key opens, or null (F1 guide, F8 layer, EMCON and F12 theme are frame keys). */
export function screenForFKey(fkey: string): string | null {
  return SCREENS.find((s) => s.fkey === fkey && s.id !== 'guide')?.id ?? null;
}

export function screenForLetter(key: string, layer: Layer): string | null {
  const s = SCREENS.find((x) => x.key === key);
  return s && inLayer(s, layer) ? s.id : null;
}
