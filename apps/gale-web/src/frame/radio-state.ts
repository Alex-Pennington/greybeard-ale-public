// The radio side in a word, as gale-term's header and status line say it (tools/gale_term.py
// model(), 1385-1431; status_segs(), 1820-1858), from what the core serves on every screen:
// scanner_status and station_health (appliance-core 0fb6c5b docs/api.md, "The radio side").
//
// gale-term reads the files itself; gale-web reads the core's view of the same files. Each rule
// below names the gale-term line it follows and the core field that stands in for gale-term's own
// read. Channels never appear here: the core sends names only, and none is drawn.

import type { CoreReply } from '../core/types';
import { hidePaths } from '../core/paths';
import { notFitted } from './fit';
import { t } from '../sheet';

/**
 * The header's state word. gale-term's states (gale_term.py:1430-1431) are Linked, No data,
 * Incoming, Scanning, No radio and Idle; Linked waits for link control (gale-term: "never before
 * stage 6"), so gale-web has no Linked either. Hold is gale-web's own split of Scanning: gale-term
 * shows a held window inside the Scanning panel (window_line, "held"), and the core names it as a
 * view of its own (scanner_status view `hold`, `recording`).
 */
export type StateWord = 'No data' | 'Incoming' | 'Hold' | 'Scanning' | 'No radio' | 'Idle';

/** The state word as the operator reads it: the sheet's words for the word's id (the id is what code and tests name). */
export const stateWordText = (w: StateWord): string => t(w === 'Incoming' ? 'rstate.word.Incoming' : w === 'Hold' ? 'rstate.word.Hold' : w === 'Scanning' ? 'rstate.word.Scanning'
  : w === 'No data' ? 'rstate.word.No data' : w === 'No radio' ? 'rstate.word.No radio' : 'rstate.word.Idle');

export interface RadioState {
  /** null: nothing read yet. */
  word: StateWord | null;
  /** Why, in plain words: the reason gale-term puts beside it (up_why, no_radio, no_data). */
  why: string;
  /** The store drive is not mounted: the core's own words, else null (no-data band, NO-DATA screen). */
  noData: string | null;
  /** The core serves no radio calls (a core before 80f5721). */
  notServed: boolean;
}

type O = Record<string, unknown>;
const obj = (v: unknown): O | null => (v && typeof v === 'object' ? (v as O) : null);
const unknownCmd = (r: CoreReply | null) => r !== null && !r.ok && /^unknown (cmd|command)/i.test(String(r.error ?? ''));

/**
 * No data: gale-term's --dir check (dir_problem, gale_term.py:1426-1428) is the data partition
 * the terminal logs to. The core's stand-in is the store drive: with store-root set, every radio
 * reply carries `store {root, mounted, why?}`, and mounted false means what is shown is not the
 * store (docs/api.md, "A store that isn't there").
 */
export function noDataWhy(...replies: (CoreReply | null)[]): string | null {
  for (const r of replies) {
    const st = obj(r?.store);
    if (st && st.mounted === false) {
      // Never the store's root or any path (review B1): the core's own why only when it has none.
      const why = String(st.why ?? '');
      return why && !hasPath(why) ? why : st.writable === false ? t('rstate.store-not-writable') : t('rstate.store-not-mounted');
    }
  }
  return null;
}

/** A text that may hold a path: any '/' (review B1). Such text is never drawn. */
export function hasPath(text: string): boolean {
  return text.includes('/');
}

/** The core's reason with every path in it replaced by "(path not shown)"; `fallback` when it has none. */
export function pathless(text: unknown, fallback: string): string {
  const s = String(text ?? '');
  return s ? hidePaths(s) : fallback;
}

/** The scanner is up (gale_term.py:1395-1406): its socket answers, its log runs, or the engine is connected. */
function scannerUp(scanner: CoreReply | null, health: CoreReply | null): { up: boolean; why: string } {
  const view = String(scanner?.view ?? '');
  if (scanner?.ok && scanner.reachable === true && view !== 'no scanner' && view !== 'stopping') {
    return { up: true, why: t('rstate.scanner-view', { view: view || t('rstate.unknown') }) };
  }
  const slog = obj(health?.scanner_log);
  if (slog && slog.available !== false && slog.state === 'running') return { up: true, why: t('rstate.scanner-log-running') };
  const engine = obj(health?.engine);
  if (engine && engine.available !== false && engine.connected === true) return { up: true, why: t('rstate.engine-connected') };
  if (slog && slog.available !== false && slog.state) return { up: false, why: t('rstate.scanner-state', { state: String(slog.state) }) };
  if (engine && engine.available !== false && engine.connected === false) return { up: false, why: t('rstate.engine-not-connected') };
  if (scanner?.ok && (scanner.view === 'no scanner' || scanner.source === false)) return { up: false, why: t('rstate.no-scanner', { why: pathless(scanner.why ?? scanner.error, t('rstate.no-scanner-socket')) }) };
  if (scanner && !scanner.ok) return { up: false, why: t('rstate.scanner-error', { error: pathless(scanner.error, t('rstate.no-reply')) }) };
  return { up: false, why: t('rstate.no-scanner-seen') };
}

/** The state word from the two reads, gale-term's precedence (gale_term.py:1430) with Hold inside Scanning. */
export function radioState(scanner: CoreReply | null, health: CoreReply | null): RadioState {
  if (scanner === null && health === null) return { word: null, why: t('rstate.not-read'), noData: null, notServed: false };
  if (unknownCmd(scanner) && unknownCmd(health)) {
    return { word: 'Idle', why: t('rstate.no-calls'), noData: null, notServed: true };
  }
  const noData = noDataWhy(scanner, health);
  if (noData) return { word: 'No data', why: noData, noData, notServed: false };
  // Incoming: a call to one of our own addresses in the last 60 s (the core's scanner_status
  // view, as gale-term's --incoming-s, default 60).
  const inc = obj(scanner?.incoming);
  if (scanner?.ok && scanner.view === 'incoming') {
    return { word: 'Incoming', why: inc ? t('rstate.call-from', { caller: String(inc.caller || t('rstate.unknown')), channel: String(inc.channel || t('rstate.unknown')) }) : t('rstate.call-here'), noData, notServed: false };
  }
  const { up, why } = scannerUp(scanner, health);
  if (up) {
    const view = String(scanner?.view ?? '');
    if (view === 'hold' || view === 'recording') {
      const sc = obj(scanner?.scanner);
      const hold = obj(sc?.hold);
      return { word: 'Hold', why: `${t(view === 'recording' ? 'rstate.recording-window' : 'rstate.holding-window', { window: String(hold?.window ?? sc?.window ?? t('rstate.unknown')) })}${hold?.left_s !== undefined ? t('rstate.hold-left', { s: String(hold.left_s) }) : ''}`, noData, notServed: false };
    }
    return { word: 'Scanning', why, noData, notServed: false };
  }
  // No radio: the launcher waits without a radio and says why (radio.json); a scanner seen up wins.
  const radio = obj(health?.radio);
  if (radio && radio.radio === 'no radio') return { word: 'No radio', why: pathless(radio.why, t('rstate.path-fallback-radio')), noData, notServed: false };
  return { word: 'Idle', why, noData, notServed: false };
}

/** How long ago, short: "45 s", "17 min", "3 h". */
function age(s: unknown): string {
  const n = Number(s);
  if (s === null || s === undefined || !Number.isFinite(n)) return t('rstate.unknown');
  if (n < 90) return t('rstate.age-s', { n: Math.round(n) });
  if (n < 5400) return t('rstate.age-min', { n: Math.round(n / 60) });
  return t('rstate.age-h', { n: Math.round(n / 3600) });
}

export interface StripPart {
  key: 'clock' | 'wwvsync' | 'gps' | 'health' | 'idle-cpu' | 'overloads' | 'gaps';
  text: string;
  bad: boolean;
}

/**
 * The status line's radio parts (gale_term.py:1820-1858), from station_health: the clock and
 * what set it, a WWV reading in progress, GPS, the health check, overloads and restarts, and
 * words decoded across lost samples in the last hour. Empty when the core serves no health.
 *
 * A part the core says is not fitted (`fitted: false` on the clock, WWV or GPS block, or no scanner
 * fitted: `scannerFitted` false; or `status`'s own `clock {fitted: false}`, `statusClock`) is left out,
 * never drawn as a fault (frame/fit.ts).
 */
export function stripParts(health: CoreReply | null, state: RadioState, scannerFitted = true, statusClock: unknown = null): StripPart[] {
  if (!health?.ok) return [];
  const out: StripPart[] = [];
  const clock = obj(health.clock);
  const wwv = obj(clock?.wwv);
  const gps = obj(clock?.gps);
  const clockFitted = notFitted(clock) === null && notFitted(statusClock) === null;
  const gpsFitted = clockFitted && notFitted(gps) === null;
  const by = String(clock?.set_by ?? 'none');
  if (clockFitted) {
    if (by === 'wwv' && wwv) out.push({ key: 'clock', text: t(wwv.stale === true ? 'strip.clock-wwv-stale' : 'strip.clock-wwv', { age: age(wwv.age_s) }), bad: wwv.stale === true });
    else if (by === 'gps') out.push({ key: 'clock', text: t('strip.clock-gps', { source: String(gps?.source ?? t('rstate.unknown')) }), bad: false });
    else out.push({ key: 'clock', text: t('strip.clock-not-set'), bad: true });
  }
  if (clockFitted && notFitted(wwv) === null && wwv?.sync_running === true) out.push({ key: 'wwvsync', text: t('strip.wwv-sync', { min: Math.round(Number(wwv.sync_min ?? 0)) }), bad: false });
  if (!gpsFitted) { /* no GPS is fitted: not an item */ }
  else if (!gps || gps.available === false) out.push({ key: 'gps', text: t('strip.gps-why', { why: pathless(gps?.why, t('strip.gps-no-data')) }), bad: false });
  else if (gps.fresh !== true) out.push({ key: 'gps', text: t('strip.gps-stale', { age: age(gps.age_s) }), bad: true });
  else out.push({ key: 'gps', text: typeof gps.sats === 'number' ? t(gps.fix === true ? 'strip.gps-fix-sats' : 'strip.gps-no-fix-sats', { sats: gps.sats }) : t(gps.fix === true ? 'strip.gps-fix' : 'strip.gps-no-fix'), bad: gps.fix !== true });
  const idleCpu = obj(health.idle_cpu);
  if (typeof idleCpu?.process === 'string' && idleCpu.process) {
    out.push({ key: 'idle-cpu', text: t('strip.idle-cpu', { process: idleCpu.process }), bad: true });
  }
  const hs = obj(health.health);
  const slog = scannerFitted ? obj(health.scanner_log) : null;
  if (hs && hs.available !== false && hs.state) {
    const n = Array.isArray(hs.problems) ? hs.problems.length : 0;
    out.push({ key: 'health', text: n ? t('strip.health-problems', { state: String(hs.state), n }) : t('strip.health', { state: String(hs.state) }), bad: String(hs.state) !== 'ok' || hs.stale === true });
  } else if (state.noData) out.push({ key: 'health', text: t('strip.no-data-store'), bad: true });
  else if (state.word === 'No radio') out.push({ key: 'health', text: t('strip.no-radio'), bad: true });
  else if (slog && slog.available !== false && slog.state) {
    const link = t(slog.link === 'up' ? 'strip.link-up' : slog.link === 'down' ? 'strip.link-down' : 'strip.link-unknown');
    out.push({ key: 'health', text: t('strip.scanner-link', { state: String(slog.state), link }), bad: slog.state !== 'running' || slog.link === 'down' });
  } else out.push({ key: 'health', text: t('strip.health-no-data'), bad: false });
  const over = slog && slog.available !== false ? Number(slog.overloads ?? 0) + Number(slog.restarts ?? 0) : 0;
  if (over > 0) out.push({ key: 'overloads', text: t('strip.overloads', { n: over }), bad: true });
  const words = obj(health.words_last_hour);
  const gaps = words && words.available !== false ? Number(words.gaps ?? 0) : 0;
  if (gaps > 0) out.push({ key: 'gaps', text: t('strip.gaps', { n: gaps }), bad: true });
  return out;
}
