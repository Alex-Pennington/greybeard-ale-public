// The screen snapshot GUIDE's Ask sends (#167, docs/design.md of greybeard-guide-agent, point 2):
// the core screen id, the screen's visible text lines in reading order, and each visible element's
// data-testid with its text. No image. The core puts the lines and elements on as given
// (docs/api.md, help_ask: "gale-web leaves those out of the snapshot"). Text is deny by default:
// only the interface families of ALLOWED_TEXT_TESTIDS give text or lines, so message text, key
// material, a recording, a frequency, a channel, a call sign or a serial never leaves.
//
// The screen is gone from the page by the time GUIDE shows, so the snapshot is taken as GUIDE opens
// (App.tsx dispatch) and kept here until Ask sends it.

import { scrub } from '../core/secrets';

export interface SnapshotElement {
  testid: string;
  text: string;
}

export interface ScreenSnapshot {
  id: string;
  lines: string[];
  elements: SnapshotElement[];
}

/**
 * The testid prefixes left out of the snapshot, with everything under an element that has one: its
 * text, its lines and every element inside it. The one list. A prefix is read against the ids
 * gale-web draws (testid.gen.ts: screen-test checks each prefix names at least one).
 */
export const EXCLUDED_TESTID_PREFIXES: readonly string[] = [
  // Message text, in either direction.
  'view-', 'shown-', 'chat-', 'msg-list-', 'msg-col-', 'pending-list', 'search-found',
  'resends-summary', 'compose-fields', 'compose-shown', 'compose-help-example', 'compose-voice-', 'compose-dual',
  'rxlog-', 'main-rx', 'main-received', 'main-decode', 'main-incoming', 'main-log', 'decode-', 'received-', 'report-',
  'duty-log-', 'activity-pane', 'health-scanlog', 'bbs-row-', 'bbs-val-',
  // Key material and key tapes.
  'keys-', 'f-tape', 'f-fingerprint', 'station-fingerprint',
  // Recordings and what was heard.
  'captures-', 'heard-', 'calls-', 'details-calls', 'details-lqa',
  // Frequencies and channels.
  'channels-', 'radio-radio-', 'radio-receiver-', 'radio-channels', 'radio-window', 'radio-plan', 'radio-order', 'panel-radio-',
  'main-signal', 'main-ale', 'book-ale', 'ale-', 'f-radio',
  // Call signs, names and serials.
  'main-call', 'main-last-call', 'main-contacts', 'station-call', 'station-service-call', 'call-', 'f-call-', 'f-service-call',
  'book-', 'net-roster', 'net-checkins', 'duty-on-duty', 'details-gps', 'health-gps', 'health-radios',
  // GUIDE's own elements are never part of what it asks about.
  'guide-',
];

export function excludedTestId(testid: string): boolean {
  return EXCLUDED_TESTID_PREFIXES.some((p) => testid.startsWith(p));
}

/**
 * The interface families whose text is sent: deny by default (#167). An element's text goes out only
 * when its testid matches one of these. Every other element goes out as its testid with empty text,
 * and its text is on no line. One `*` at the start or the end is a wildcard; a rule without one is
 * the whole id. Each rule is read against the ids gale-web draws (screen-test checks each names at
 * least one). EXCLUDED_TESTID_PREFIXES still wins: an excluded family never gives text.
 */
export const ALLOWED_TEXT_TESTIDS: readonly string[] = [
  // Screen titles, field and column labels, captions and legends.
  '*-title', '*-label', '*-caption', '*-legend', '*-heading', '*.label',
  // Hints and help lines the sheet supplies.
  '*-hint', '*-help', '*.help',
  // The action bar, function-key hints, tab names, topic and screen names.
  'action-bar', 'action-*', 'fkey-*', 'atab-*', 'topic-next', 'topic-prev', 'screen-name',
];

function matches(rule: string, testid: string): boolean {
  if (rule.startsWith('*')) return testid.endsWith(rule.slice(1));
  if (rule.endsWith('*')) return testid.startsWith(rule.slice(0, -1));
  return testid === rule;
}

/** Whether the text under this testid is sent: on the allow-list and not in an excluded family. */
export function allowedTextTestId(testid: string): boolean {
  return !excludedTestId(testid) && ALLOWED_TEXT_TESTIDS.some((r) => matches(r, testid));
}

// A frequency written in digits (the compose check's own shape: a number with a decimal point and
// three or more places, or grouped thousands). Words with one are never sent, whatever element holds them.
const FREQUENCY = /\b\d{1,3}(?:[.,]\d{3})+\b|\b\d+\.\d{3,}\b/;

const BLOCK = new Set(['ADDRESS', 'ARTICLE', 'ASIDE', 'BR', 'DD', 'DIV', 'DL', 'DT', 'FIELDSET', 'FOOTER', 'FORM', 'H1', 'H2', 'H3', 'H4', 'H5', 'H6', 'HEADER', 'HR', 'LI',
  'MAIN', 'NAV', 'OL', 'P', 'PRE', 'SECTION', 'TABLE', 'TBODY', 'THEAD', 'TR', 'UL']);
// Their text is the operator's to type, or a choice list: never read from them.
const UNREAD = new Set(['INPUT', 'TEXTAREA', 'SELECT', 'OPTION', 'SCRIPT', 'STYLE', 'SVG']);

function hidden(el: Element): boolean {
  if ((el as HTMLElement).hidden || el.getAttribute('aria-hidden') === 'true') return true;
  const cs = el.ownerDocument.defaultView?.getComputedStyle(el);
  return !!cs && (cs.display === 'none' || cs.visibility === 'hidden');
}

interface Walk {
  lines: string[];
  cur: string;
  elements: SnapshotElement[] | null;
}

// Whether the text at this point is read: off (outside any allowed element), on, or blocked (inside an
// excluded family, where nothing is read whatever the elements below are called).
type Read = 'off' | 'on' | 'blocked';

function flush(w: Walk): void {
  const line = w.cur.replace(/\s+/g, ' ').trim();
  if (line && !FREQUENCY.test(line)) w.lines.push(line);
  w.cur = '';
}

function walk(node: Node, w: Walk, read: Read): void {
  if (node.nodeType === 3) {
    if (read === 'on') w.cur += node.nodeValue ?? '';
    return;
  }
  if (node.nodeType !== 1) return;
  const el = node as Element;
  const testid = el.getAttribute('data-testid');
  if (testid && testid.startsWith('guide-')) return;
  if (hidden(el)) return;
  let here = read;
  if (testid) here = excludedTestId(testid) || read === 'blocked' ? 'blocked' : allowedTextTestId(testid) ? 'on' : 'off';
  const block = BLOCK.has(el.tagName);
  if (block && here === 'on') flush(w);
  if (testid && w.elements) w.elements.push({ testid, text: here === 'on' && !UNREAD.has(el.tagName) ? textOf(el) : '' });
  if (UNREAD.has(el.tagName)) return;
  if (el.tagName === 'PRE' && here === 'on') {
    for (const l of (el.textContent ?? '').split('\n')) {
      w.cur = l;
      flush(w);
    }
  } else {
    for (const c of Array.from(el.childNodes)) walk(c, w, here);
  }
  if (here === 'on' && (el.tagName === 'TD' || el.tagName === 'TH')) w.cur += ' ';
  if (block && here === 'on') flush(w);
}

function textOf(el: Element): string {
  const w: Walk = { lines: [], cur: '', elements: null };
  for (const c of Array.from(el.childNodes)) walk(c, w, 'on');
  flush(w);
  const text = w.lines.join(' ');
  return FREQUENCY.test(text) ? '' : text;
}

/** The snapshot of what `root` shows, under the core screen id `id`. A null root is an empty screen. */
export function snapshotOf(root: Element | null, id: string): ScreenSnapshot {
  const w: Walk = { lines: [], cur: '', elements: [] };
  if (root) walk(root, w, 'off');
  flush(w);
  return scrub({ id, lines: w.lines, elements: w.elements ?? [] });
}

let remembered: { from: string; snapshot: ScreenSnapshot } | null = null;

/** GUIDE is opening from screen `from`: take what it shows now, as core screen `core`. */
export function rememberScreen(from: string, root: Element | null, core: string): void {
  remembered = { from, snapshot: snapshotOf(root, core) };
}

/** The snapshot taken as GUIDE opened from `from`, or an empty one under `core` when none was taken. */
export function rememberedScreen(from: string, core: string): ScreenSnapshot {
  return remembered && remembered.from === from ? remembered.snapshot : { id: core, lines: [], elements: [] };
}

export function forgetScreen(): void {
  remembered = null;
}
