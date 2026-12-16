// Choice 6's payload mode step, the walk (tools/payload_modes_leg.py; docs/test-procedure.md, "Choice 6: payload modes
// on the air"): A's kiosk sends one short plain message to B in each payload mode its service's table lists, each keyed
// into the dummy load, and B's core holds that message's decode in that mode, every byte the one A sent.
// T1 keys the same modes on its self-receive stand (payload-modes.spec.ts); this is the two-station walk.
//
// The content check is the bytes themselves. A plain message goes on the air as its text and nothing else, so B's core
// names the decode DEC- and the sha256 of exactly those bytes (core.cpp decode_in), and its decode line gives the full
// sha256 and the byte count. B's receive path decodes live (ROADMAP §3): the live decoder hands the burst to the core over
// SIS, and nothing on that path re-encodes it, so B's rx_log never carries a verdict for it. A modem's own quality, or a
// recording decoded minutes later, is never taken for a check here.
//
// Every act is a key on A's kiosk; every result is read by tag: the y question by the entry its payload line draws
// (compose-ask-payload-mode), and B's decode by its core's get. No call, address or frequency is written here.
import { createHash } from 'node:crypto';
import { mkdirSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { SCREEN_KEYS } from '../src/screens/msg/keys';
import { COMPOSE_READY_EXPR, composeSend, failFast } from './roundtrip';
import { goTo, screenId, sel, text, until, type Reply, type Station, type StationUI } from './station';
import { literal, lead, words } from './sheet';

/** The plain template (compose_templates' id), as T1's payload-mode case sends. */
export const TEMPLATE = 'PLAIN';
/** What every message of the walk starts with (payload_modes_leg.py MARK). */
export const MARK = 'PAYLOAD STEP ';
/** The body: short, and plain; the mode in it so a decode names what was sent, and the run's tag so no earlier run's
 * decode of the same text can stand for this one (the core keeps one row per decoded sha256).
 * Prefix the tag so it cannot be a bare number or supply a unit to the step number (e.g. 1 KC0Q5C). */
export const body = (mode: string, n: number, tag: string): string => `${MARK}${mode} ${n} T${tag}`;
/** A run's tag: the walk's start time, base 36, upper case (plain text, a few bytes of air). */
export const runTag = (now = Date.now()): string => now.toString(36).toUpperCase().slice(-6);
/** B's decode of one send, from y: the longest mode (75 bps, long interleave) is about 30 s of air for this body,
 * plus the controller's queue and the far modem's decode. */
export const RX_WAIT_MS = 180_000;
/** A focus or a pick: Tab presses at most. */
const MAX_TABS = 40;
/** A select's options, read again this often while the core's list has not filled it. */
const OPTIONS_POLL_MS = 200;

type HeardLookup = (sha: string) => Promise<Record<string, unknown> | undefined>;

export interface PayloadStep { name: string; mode: string; ok: boolean; id?: string; note?: string; error?: string; tag?: string }
export interface PayloadResult { ok: boolean; steps: PayloadStep[]; ids: string[] }

export const ACTIVE_EXPR = 'document.activeElement?.getAttribute(\'data-testid\') ?? null';
export const valueExpr = (id: string): string => `document.querySelector(${JSON.stringify(sel(id))})?.value ?? null`;
export const optionsExpr = (id: string): string =>
  `[...(document.querySelector(${JSON.stringify(sel(id))})?.options ?? [])].map((o) => o.value)`;

/** The y question shows the payload mode picked (Compose.tsx: compose-ask-payload-mode). */
export const modeAsked = (confirm: string | null, mode: string): boolean =>
  (confirm ?? '').includes(words('compose-ask-payload-mode', { mode }));

/** The sha256 of a body's bytes as the air carries them (UTF-8), lower-case hex. */
export const sha256 = (t: string): string => createHash('sha256').update(Buffer.from(t, 'utf8')).digest('hex');
/** The far core's id for the decode of exactly these bytes: DEC- and its sha256's first 12 (core.cpp decode_in). */
export const decodedId = (t: string): string => `DEC-${sha256(t).slice(0, 12)}`;

/** The reports a reception block is judged on (api.md, "reception"): the controller's heard entry, or a capture's
 * listing. A live decode's row starts with report "none" ("no report yet": the core reads the controller's status at
 * once and again 2 s later), waveform "110A (assumed)" and mode null; that is the core waiting, not what was heard. */
export const REPORTED = ['controller', 'capture'];

export function usesHeard(mode: string): boolean {
  return /^[CD]/.test(mode);
}

/** One reading of B's core's get for the decode of text sent in mode: null while it is not there yet (no row, or no
 * report in its reception block yet); passed only when the core's decode line gives the full sha256 and the byte count
 * of text, and the reported reception names the waveform and mode. Appendix C and Appendix D use the report directly from gale-rx. */
export function decodeCheck(r: Reply, text: string, mode: string, heard?: Record<string, unknown>): { passed: boolean; why: string } | null {
  if (r.ok !== true) return null;
  const waveform = mode.startsWith('C') ? '110B-AppC' : mode.startsWith('D') ? '110D' : '110A';
  const rec = usesHeard(mode) ? heard : r.reception as Record<string, unknown> | undefined;
  if (!rec || (waveform === '110A' && !REPORTED.includes(String(rec.report)))) return null;
  const sha = sha256(text);
  const bytes = Buffer.byteLength(text, 'utf8');
  const lines = (Array.isArray(r.events) ? r.events : []).map((e) => String((e as { text?: unknown }).text ?? ''));
  const decode = lines.find((l) => /modem decode: /.test(l));
  if (!decode) return { passed: false, why: 'the core holds the row but no modem decode line for it' };
  if (!decode.includes(`sha256 ${sha}`)) return { passed: false, why: 'its decoded bytes are not the bytes sent (sha256 differs)' };
  if (!new RegExp(`\\b${bytes} bytes\\b`).test(decode)) return { passed: false, why: `its decode is not ${bytes} bytes` };
  // The 600V and 1200V preambles use the modem's Harris receive labels.
  const rxMode = /^(600|1200)V$/.test(mode) ? mode.replace(/V$/, 'H') : mode;
  if (rec.waveform !== waveform || rec.mode !== rxMode) {
    return { passed: false, why: `the reception names ${String(rec.waveform ?? '?')} ${String(rec.mode)}, not ${waveform} ${rxMode}` };
  }
  return { passed: true, why: `all ${bytes} bytes are the ones sent (sha256 ${sha.slice(0, 12)}), ${waveform} ${rxMode}` };
}

async function focus(ui: StationUI, id: string, W: number): Promise<void> {
  for (let i = 0; i < MAX_TABS && (await ui.evaluate<string | null>(ACTIVE_EXPR)) !== id; i++) await ui.key('Tab');
  await until(`COMPOSE's ${id} has the focus`, async () => (await ui.evaluate<string | null>(ACTIVE_EXPR)) === id, W,
    () => ui.evaluate<string | null>(ACTIVE_EXPR));
}

/** A select's value picked by keys as an operator does: focused, Home, then ArrowDown to it. Its options come from the
 * core's answers (compose_templates, services_list), so a list read before they arrive holds only the form's current
 * value (Compose.tsx): the walk waits up to W for value to be offered, as an operator waits for the list to fill. */
async function choose(ui: StationUI, id: string, value: string, W: number): Promise<void> {
  await focus(ui, id, W);
  const end = Date.now() + W;
  let options = await ui.evaluate<string[]>(optionsExpr(id));
  while (!options.includes(value) && Date.now() < end) {
    await new Promise((r) => setTimeout(r, OPTIONS_POLL_MS));
    options = await ui.evaluate<string[]>(optionsExpr(id));
  }
  const n = options.indexOf(value);
  if (n < 0) throw new Error(`COMPOSE's ${id} does not offer ${value} within ${W} ms (it offers ${options.join(', ') || 'nothing'})`);
  await ui.key('Home');
  for (let i = 0; i < n; i++) await ui.key('ArrowDown');
  await until(`COMPOSE's ${id} reads ${value}`, async () => (await ui.evaluate<string | null>(valueExpr(id))) === value, W,
    () => ui.evaluate<string | null>(valueExpr(id)));
}

/** One send: A to B in mode, keyed into the dummy load; B's core holds its decode in that mode, byte for byte. */
export async function sendInMode(a: Station, b: Station, mode: string, n: number, W: number, rxWaitMs = RX_WAIT_MS,
  tag = runTag(), heard?: HeardLookup, checkChannel?: () => Promise<void>): Promise<{ id: string; note: string }> {
  const sent = body(mode, n, tag);
  const dec = decodedId(sent);
  const lookup = usesHeard(mode) ? heard : undefined;
  // A row already there would be an earlier decode of the same bytes: the core would not store this one again.
  if ((await b.api.call('get', { id: dec })).ok === true) throw new Error(`${b.name}: its core already holds ${dec}, before this send`);
  if ((await screenId(a.ui)) === 'MSG-COMPOSE') await goTo(a.ui, 'MSG-OUTBOX');
  await goTo(a.ui, 'MSG-COMPOSE');
  await until(`${a.name}: COMPOSE's To has the focus`, async () => (await a.ui.evaluate<string | null>(ACTIVE_EXPR)) === 'f-to_station', W);
  await a.ui.key(SCREEN_KEYS['MSG-COMPOSE'].template.key);
  await choose(a.ui, 'f-template', TEMPLATE, W);
  await until(`${a.name}: COMPOSE has the ${TEMPLATE} form`, async () => (await a.ui.evaluate<string>(COMPOSE_READY_EXPR)) === 'ready', W);
  await focus(a.ui, 'f-to_station', W);
  await a.ui.type(b.addr);
  await focus(a.ui, 'f-text', W);
  await a.ui.type(sent);
  await choose(a.ui, 'f-payload-mode', mode, W);
  const queued = new RegExp(`${literal(lead('compose-note-queued'))}(\\S+)`);
  const stale = (await text(a.ui, 'help-line'))?.match(queued)?.[1];
  let asked = '';
  const note = await composeSend(a.ui, a.name, W, async () => {
    asked = (await text(a.ui, 'confirm')) ?? '';
    // No y on a question that keys another mode: the question stays open, and the runner brings the kiosk home.
    if (!modeAsked(asked, mode)) throw new Error(`${a.name}: the y question does not name payload mode ${mode}: ${asked}`);
    await checkChannel?.();
  });
  const id = await until(`${a.name}: the help line names the queued message`, async () => {
    const m = (await text(a.ui, 'help-line'))?.match(queued);
    return m && m[1] !== stale ? m[1] : null;
  }, W, () => text(a.ui, 'help-line'));
  const got = await until(`${b.name}: its core holds the ${mode} decode of the bytes sent, ${dec}`, async () => {
    const m = ((await a.api.call('get', { id })).messages as Record<string, unknown>[] | undefined)?.[0];
    failFast(a.name, m);
    const row = await b.api.call('get', { id: dec });
    const reception = row.ok && lookup ? await lookup(sha256(sent)) : undefined;
    return decodeCheck(row, sent, mode, reception);
  }, rxWaitMs, async () => {
    const r = await b.api.call('get', { id: dec });
    return r.ok === true ? { reception: r.reception ?? null } : { row: 'none' };
  });
  if (!got.passed) throw new Error(`${b.name}: the ${mode} decode ${dec} fails the content check: ${got.why}`);
  return { id, note: `the y question named ${mode}${note}; ${b.name}'s core holds ${dec}: ${got.why}` };
}

/** Every mode in turn, A to B; it stops at the first that fails. The result names each mode's step and the ids sent. */
export async function payloadModes(a: Station, b: Station, modes: string[], W: number, dir?: string,
  tag = runTag(), heard?: HeardLookup, checkChannel?: () => Promise<void>): Promise<PayloadResult> {
  const r: PayloadResult = { ok: false, steps: [], ids: [] };
  if (!modes.length) {
    r.steps.push({ name: `${a.name} to ${b.name}: the service's payload modes`, mode: '', ok: false, error: 'the table lists no payload mode' });
    return r;
  }
  for (const [n, mode] of modes.entries()) {
    const name = `${a.name} to ${b.name} in ${mode}`;
    try {
      const got = await sendInMode(a, b, mode, n + 1, W, RX_WAIT_MS, tag, heard, checkChannel);
      r.ids.push(got.id);
      r.steps.push({ name, mode, ok: true, id: got.id, note: got.note });
    } catch (e) {
      r.steps.push({ name, mode, tag, ok: false, error: String((e as Error).message ?? e).slice(0, 600) });
      if (dir) await Promise.all([a.ui.capture(dir, `A-${mode}`), b.ui.capture(dir, `B-${mode}`)]).catch(() => undefined);
      for (const later of modes.slice(n + 1)) r.steps.push({ name: `${a.name} to ${b.name} in ${later}`, mode: later, ok: false, error: 'not run: an earlier mode failed' });
      return r;
    }
  }
  r.ok = true;
  return r;
}

/** The result, for the runner: dir/<name>.json. */
export function savePayload(dir: string, name: string, r: PayloadResult): void {
  mkdirSync(dir, { recursive: true });
  writeFileSync(join(dir, `${name}.json`), JSON.stringify(r, null, 2));
}
