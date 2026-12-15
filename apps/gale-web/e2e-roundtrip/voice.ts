// Stage 7's voice walk between two stations (docs/gale-voice.md, "The station voice step"), the same on every tier:
// T3 drives both kiosks through their relays (tools/voice_leg.py runs it from choice 6), and T1 runs the same walk
// through stand-in relays on the local audio stand (tests/voice_stand_test.py --kiosk).
//
// At the sending station: MSG-COMPOSE, the far station's address in To, the voice profile, the clip, Send voice clip,
// then y to the normal send question, which must name the profile's payload mode. At the far station: the core has
// the decoded clip ready for playback, MSG-INBOX, the clip's row, Enter (MSG-VIEW), then Play speech. Every act is a
// key, as an operator presses it, but one: a kiosk has no file chooser a walk can work, so the clip is put in
// COMPOSE's clip field from the page, as a chooser would put it. Screens are read as text. The core's line API is
// read only, to confirm what a screen showed and to time the far core's playback-ready.
//
// The clip's speech is compared with a direct decode by the runner (voice_leg.py, voice_stand_test.py), from the far
// core's voice_audio, after this walk ends.
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { sendQuestion } from '../src/screens/msg/text';
import { lead, literal, words } from './sheet';
import { rowState, SCREEN_KEYS } from '../src/screens/msg/keys';
import { voiceProfile } from '../src/core/voice';
import { captureBoth, CAP_MS, COMPOSE_READY_EXPR, isViewOf, select, type StepResult } from './roundtrip';
import { goTo, row, screenId, sel, text, until, yes, type Station, type StationUI } from './station';

/** One send: a direction of the pair (0: A to B, 1: B to A), its profile, the clip file and its decoded id. */
export interface VoiceCase {
  direction: 0 | 1;
  profile: string;
  /** The kiosk's name for the profile (core/voice.ts), e.g. "MELPe 600". */
  name: string;
  /** The payload mode the send question names (core/voice.ts mode), e.g. "600V". */
  mode: string;
  /** The encoded clip, on the runner's disk. */
  clip: string;
  /** The far core's id for the clip's decode: DEC- and its sha256's first 12 (core.cpp decode_in). */
  decoded: string;
  /**
   * How the far station's clip is found. exact (the default, T1's clean air): the row `decoded`, the clip byte for byte.
   * message (on the air, #164): the clip of this send, whatever bytes the air gave it (receivedClip).
   */
  match?: 'exact' | 'message';
  /** The run's service: message matching reads it in the far reception. */
  service?: string;
}

/**
 * What message matching reads (#164): the far core records no sender and no serial for a voice clip (its DEC- row has
 * no source, and the clip carries no message id), so the clip of a send is the far core's one in-box DEC- row that is
 * new since the send and whose reception gives these.
 */
export const RECEIVED_MATCH = 'new since the send, reception.report controller, reception.service, reception.voice.profile';

type InRow = { id: string; reception: Record<string, unknown> | null };

/** The far core's in-box DEC- ids now: the send's clip is one that is not among them. */
export async function inboxDecodes(b: Pick<Station, 'api'>): Promise<Set<string>> {
  const rows = ((await b.api.call('list', { limit: '1000' })).messages as Row[] | undefined) ?? [];
  return new Set(rows.filter((m) => m.direction === 'in' && String(m.id).startsWith('DEC-')).map((m) => m.id));
}

/** The rows of `rows` that are this send's clip by RECEIVED_MATCH. */
export function clipRows(rows: InRow[], before: Set<string>, service: string, profile: string): string[] {
  return rows.filter((r) => {
    const rec = r.reception ?? {};
    const voice = (rec.voice ?? {}) as Record<string, unknown>;
    return !before.has(r.id) && rec.report === 'controller' && rec.service === service && voice.profile === profile;
  }).map((r) => r.id);
}

/**
 * The far core's clip of this send (message matching): waits until exactly one new DEC- row matches RECEIVED_MATCH,
 * and gives its id. More than one fails at once as ambiguous; none by the cap fails as zero rows. Each failure names
 * which, and the fields it matched on.
 */
export async function receivedClip(b: Pick<Station, 'name' | 'api'>, service: string, profile: string,
  before: Set<string>, capMs = CAP_MS): Promise<string> {
  const reception = new Map<string, Record<string, unknown> | null>();
  let seen: string[] = [];
  const found = await until(`${b.name}: the far core has this send's clip`, async () => {
    const now = await inboxDecodes(b);
    const rows: InRow[] = [];
    for (const id of now) {
      if (before.has(id)) continue;
      // a reception waits for the controller's report: read again until it is controller
      if ((reception.get(id) as Record<string, unknown> | undefined)?.report !== 'controller') {
        const got = await b.api.call('get', { id });
        reception.set(id, got.ok === true ? (got.reception as Record<string, unknown> | null) ?? null : null);
      }
      rows.push({ id, reception: reception.get(id) ?? null });
    }
    seen = rows.map((r) => r.id);
    const ids = clipRows(rows, before, service, profile);
    if (ids.length > 1)
      throw new Error(`${b.name}: ambiguous: ${ids.length} rows match this send's clip (${ids.join(', ')}), matched on ${RECEIVED_MATCH}`);
    return ids.length === 1 ? ids[0] : false;
  }, capMs, async () => ({ newDecodes: seen }), ).catch((e: unknown) => {
    const why = String(e instanceof Error ? e.message : e);
    if (why.includes('ambiguous')) throw e;
    throw new Error(`${b.name}: zero rows match this send's clip (new DEC- rows: ${seen.join(', ') || 'none'}), ` +
      `matched on ${RECEIVED_MATCH} in ${service}, profile ${profile} (${why})`);
  });
  return found;
}

export interface VoiceCaseResult {
  direction: number;
  profile: string;
  ok: boolean;
  /** From y on the send question to the far core's playback-ready (voice_audio answers), in ms; null when not reached. */
  ready_ms: number | null;
  /** Wall clock bounds for this send's decoder evidence, in Unix milliseconds. */
  sent_ms: number;
  end_ms: number;
  /** The far core's id for the clip it got: `decoded`, or under message matching the row receivedClip found. */
  received: string | null;
  steps: StepResult[];
}

export interface VoiceResult {
  ok: boolean;
  adapters: { a: string; b: string };
  cases: VoiceCaseResult[];
}

export const VOICE_STEPS = [
  'the sender selects the clip and sends it (Send voice clip, y)',
  "the sender's core sends it, without a claim of delivery",
  "the far core has the decoded clip ready for playback",
  'the far station opens the clip (MSG-VIEW)',
  'the far station plays it (Play speech)',
] as const;

/** The file name the clip goes in under: never the source's own name (the source clip is a station value). */
export const clipFileName = (profile: string): string => `source-clip${voiceProfile(profile)?.suffix ?? ''}`;

const js = (v: unknown) => JSON.stringify(v);
const COMPOSE = sel('screen-MSG-COMPOSE');
const PROFILE_SELECT = `document.querySelector(${js(`${COMPOSE} ${sel('f-voice-profile')}`)})`;
const CLIP_INPUT = `document.querySelector(${js(`${COMPOSE} #f-voice-clip`)})`;
const SEND_BUTTON = `document.querySelector(${js(`${COMPOSE} ${sel('compose-send-voice-clip')}`)})`;
const PLAY_BUTTON = `document.querySelector(${js(`${sel('view-voice')} button`)})`;

/** Tab until the element expr names has the focus (an operator's Tab through the form); throws when it never does. */
async function tabTo(ui: StationUI, expr: string, what: string, max = 60): Promise<void> {
  const focused = () => ui.evaluate<boolean>(`(() => { const e = ${expr}; return !!e && document.activeElement === e; })()`);
  for (let i = 0; i < max && !(await focused()); i++) await ui.key('Tab');
  if (!(await focused())) throw new Error(`${what} never took the focus after ${max} Tab`);
}

/** COMPOSE's voice profile, as an operator picks it: the picker (only when the service enables more than one),
 * Home, then ArrowDown to the profile. With one profile, the clip field's label must name it. */
async function pickProfile(ui: StationUI, c: VoiceCase, W: number): Promise<string> {
  const options = await ui.evaluate<string[] | null>(`(() => { const s = ${PROFILE_SELECT}; return s ? [...s.options].map((o) => o.value) : null; })()`);
  if (options) {
    const at = options.indexOf(c.profile);
    if (at < 0) throw new Error(`COMPOSE does not offer ${c.name} (it offers ${options.join(', ')})`);
    await tabTo(ui, PROFILE_SELECT, "COMPOSE's voice profile picker");
    await ui.key('Home');
    for (let i = 0; i < at; i++) await ui.key('ArrowDown');
    await until(`COMPOSE's voice profile is ${c.name}`, () => ui.evaluate<boolean>(`${PROFILE_SELECT}?.value === ${js(c.profile)}`), W,
      () => ui.evaluate<string | null>(`${PROFILE_SELECT}?.value ?? null`));
  }
  const label = () => ui.evaluate<string | null>(`document.querySelector(${js(`${COMPOSE} label[for="f-voice-clip"]`)})?.textContent ?? null`);
  await until(`COMPOSE's clip field is ${c.name}'s`, async () => (await label()) === words('compose-voice-clip-label', { name: c.name }), W, label);
  return options ? `picked ${c.name} of ${options.length} profiles` : `${c.name}, the only profile`;
}

/** The clip into COMPOSE's clip field, as a file chooser puts it there: the file, then the field's change. */
async function placeClip(ui: StationUI, c: VoiceCase, W: number): Promise<void> {
  const b64 = readFileSync(c.clip).toString('base64');
  const name = clipFileName(c.profile);
  const n = await ui.evaluate<number>(`(() => {
    const input = ${CLIP_INPUT};
    if (!input || input.disabled) return -1;
    const bytes = Uint8Array.from(atob(${js(b64)}), (ch) => ch.charCodeAt(0));
    const dt = new DataTransfer();
    dt.items.add(new File([bytes], ${js(name)}));
    input.files = dt.files;
    input.dispatchEvent(new Event('change', { bubbles: true }));
    return input.files.length;
  })()`);
  if (n !== 1) throw new Error(n < 0 ? "COMPOSE shows no clip field it takes a clip in" : 'the clip field took no file');
  const button = () => ui.evaluate<string | null>(`${SEND_BUTTON}?.textContent ?? null`);
  await until('Send voice clip names the clip', async () => (await button()) === words('compose-send-voice-clip-named', { name }), W, button);
}

type Row = Record<string, unknown> & { id: string; state?: string };
const outRows = async (s: Station): Promise<Row[]> =>
  ((await s.api.call('list', { dir: 'out', include_processed: 'Y', limit: '200' })).messages as Row[] | undefined) ?? [];

/** The sender's half: up to y on the send question. The new out row's id and the moment y was answered. */
async function send(a: Station, b: Station, c: VoiceCase, W: number): Promise<{ id: string; at: number; note: string }> {
  // A fresh COMPOSE: it puts the cursor in To only when it opens (roundtrip.ts composeTo).
  if ((await screenId(a.ui)) === 'MSG-COMPOSE') await goTo(a.ui, 'MSG-OUTBOX');
  await goTo(a.ui, 'MSG-COMPOSE');
  await until(`${a.name}: COMPOSE's To field has the focus`, () => a.ui.evaluate<boolean>(`document.activeElement === document.querySelector(${js(sel('f-to_station'))})`), W);
  await a.ui.type(b.addr);
  await until(`${a.name}: COMPOSE has its form and both lists`, async () => (await a.ui.evaluate<string>(COMPOSE_READY_EXPR)) === 'ready', W,
    () => a.ui.evaluate<string>(COMPOSE_READY_EXPR));
  const picked = await pickProfile(a.ui, c, W);
  await placeClip(a.ui, c, W);
  const before = new Set((await outRows(a)).map((m) => m.id));
  await tabTo(a.ui, SEND_BUTTON, 'Send voice clip');
  await a.ui.key('Enter');
  const q = () => text(a.ui, 'confirm');
  // The kiosk writes the burst (and the core waits for it to be written) before it asks: a longer clip takes longer
  // (the source clip at MELPe 1200, 4.7 KB, took over 10 s on the stand), so the wait is the run's cap.
  const asked = await until(`${a.name}: the question "${sendQuestion()}"`, async () => {
    if ((await q())?.includes(sendQuestion())) return q();
    const help = (await text(a.ui, 'help-line')) ?? '';
    // "failed in the core" is the core's word for a send it could not take.
    if (new RegExp(`failed in the core|^${literal(lead('compose-say-not-sent'))}`).test(help)) throw new Error(`the kiosk asked nothing: ${help}`);
    return false;
  }, W,
    async () => ({ question: await q(), help: await text(a.ui, 'help-line') }));
  if (!asked?.includes(`${c.name}`) || !asked.includes(words('compose-ask-payload-mode', { mode: c.mode })))
    throw new Error(`the send question does not name ${c.name} on payload mode ${c.mode}`);
  await yes(a.ui, sendQuestion());
  const at = Date.now();
  const id = await until(`${a.name}: the core has the voice clip out`, async () =>
    (await outRows(a)).find((m) => !before.has(m.id))?.id, W, async () => (await outRows(a)).slice(0, 3).map((m) => m.id));
  return { id, at, note: `${picked}; the question names ${c.name} and payload mode ${c.mode}; sent as ${id}` };
}

/** The sender's local result: Sent (the voice profile asks no ARQ and no receipt); a claim of delivery fails. */
async function sentLocally(a: Station, id: string): Promise<string> {
  const state = await until(`${a.name}: ${id} is sent`, async () => {
    const m = (await outRows(a)).find((x) => x.id === id);
    // the core's state (core_state), never the list's display state (NEW, READ): roundtrip.ts reads it so too
    const st = m ? rowState(m) : '';
    if (['delivered', 'acked'].includes(st)) throw new Error(`${id} claims delivery (${st}): a voice clip asks no ARQ and no receipt`);
    if (['refused', 'failed', 'cancelled', 'held', 'expired'].includes(st)) throw new Error(`${id} ended ${st}: ${String(m?.last_error ?? '')}`);
    return st === 'sent' ? st : false;
  }, CAP_MS, async () => { const m = (await outRows(a)).find((x) => x.id === id); return m ? rowState(m) : null; });
  return `${id} ${state}`;
}

/** The failure line of the voice step: whether the clip arrived at the far core, and whether it decoded (issue #118). */
export function voiceFailure(name: string, arrived: boolean, decoder: string): string {
  return arrived ? `${name}: clip arrived, speech not decoded (${decoder})` : `${name}: clip did not arrive at the far core, speech not decoded`;
}

/** The far station's half: the core's playback-ready, then MSG-INBOX, the row, Enter, and Play speech. */
export async function waitForSpeech(b: Pick<Station, 'name' | 'api'>, decoded: string, at: number): Promise<number> {
  let arrived = false;
  let decoder = 'waiting for the expected clip';
  await until(`${b.name}: the far core has ${decoded}'s speech`, async () => {
    arrived ||= (await b.api.call('get', { id: decoded })).ok === true;
    if (!arrived) return false;
    const reply = await b.api.call('voice_audio', { id: decoded, from_sample: '0', max_samples: '320' });
    if (reply.ok === true) return true;
    decoder = String(reply.error ?? 'the audio API refused playback');
    if (!['no live speech for this message', 'the voice decoder is busy'].includes(decoder))
      throw new Error(`${b.name}: clip arrived, speech decode failed: ${decoder}`);
    return false;
  }, CAP_MS, async () => ({ expectedClipArrived: arrived, speechDecoded: false, decoder })).catch((e) => {
    const m = String(e instanceof Error ? e.message : e);
    throw new Error(m.includes(': not within ') ? `${voiceFailure(b.name, arrived, decoder)}; ${m}` : m);
  });
  return Date.now() - at;
}

async function openClip(b: Station, c: VoiceCase, id: string, W: number): Promise<string> {
  if ((await screenId(b.ui)) === 'MSG-INBOX') await goTo(b.ui, 'MSG-OUTBOX');
  await goTo(b.ui, 'MSG-INBOX');
  await until(`${b.name}: MSG-INBOX shows ${id}`, async () => !!(await row(b.ui, 'MSG-INBOX', id)), W, () => row(b.ui, 'MSG-INBOX', id));
  await select(b, 'MSG-INBOX', id);
  await b.ui.key(SCREEN_KEYS['MSG-INBOX'].read.key);
  const title = () => b.ui.evaluate<string | null>(`document.querySelector(${js(`${sel('screen-MSG-VIEW')} h1`)})?.textContent ?? null`);
  await until(`${b.name}: MSG-VIEW is ${id}'s`, async () => (await screenId(b.ui)) === 'MSG-VIEW' && isViewOf(await title(), id), W, title);
  const shown = await until(`${b.name}: MSG-VIEW shows ${c.name} speech`, async () => {
    const t = await text(b.ui, 'view-voice');
    return t?.includes(words('view-voice-name', { name: c.name })) ? t : false;
  }, W, () => text(b.ui, 'view-voice'));
  return shown.trim();
}

async function play(b: Station, W: number): Promise<string> {
  const PLAY = words('view-voice-play');
  const STOP = words('view-voice-play.stop');
  await tabTo(b.ui, PLAY_BUTTON, PLAY);
  const label = () => b.ui.evaluate<string | null>(`${PLAY_BUTTON}?.textContent ?? null`);
  if ((await label()) !== PLAY) throw new Error(`the button reads ${await label()}, not ${PLAY}`);
  await b.ui.key('Enter');
  await until(`${b.name}: ${PLAY} starts (the button reads ${STOP})`, async () => {
    const help = (await text(b.ui, 'help-line')) ?? '';
    // Every "not played" line of the sheet starts with the same words (view-voice.no-sound before its colon).
    if (help.startsWith(words('view-voice.no-sound').split(':')[0])) throw new Error(help);
    return (await label()) === STOP;
  }, W, async () => ({ button: await label(), help: await text(b.ui, 'help-line') }));
  return `the button reads ${STOP} while it plays`;
}

/** One send and its playback, each step a StepResult; the walk stops at the first that fails, capturing both. */
export async function voiceCase(a: Station, b: Station, c: VoiceCase, W: number, dir: string): Promise<VoiceCaseResult> {
  const steps: StepResult[] = [];
  let ready: number | null = null;
  let received: string | null = null;
  let id = '';
  let at = 0;
  let before = new Set<string>();
  const step = async (name: string, fn: () => Promise<string>): Promise<boolean> => {
    const t0 = Date.now();
    try {
      const note = await fn();
      steps.push({ name, ok: true, ms: Date.now() - t0, note });
      return true;
    } catch (e) {
      const where = join(dir, `${c.direction}-${c.profile}`);
      const captures = await captureBoth(a, b, where).catch(() => []);
      steps.push({ name, ok: false, ms: Date.now() - t0, error: String(e instanceof Error ? e.message : e).slice(0, 500), captures });
      return false;
    }
  };
  const byMessage = c.match === 'message';
  const ok = await step(VOICE_STEPS[0], async () => {
    if (byMessage) before = await inboxDecodes(b);   // the far in-box before the send: its clip is new since
    const r = await send(a, b, c, W); id = r.id; at = r.at; return r.note;
  })
    && await step(VOICE_STEPS[1], () => sentLocally(a, id))
    && await step(VOICE_STEPS[2], async () => {
      const got = byMessage ? await receivedClip(b, c.service ?? '', c.profile, before) : c.decoded;
      ready = await waitForSpeech(b, got, at);
      received = got;
      const how = byMessage ? (got === c.decoded ? `${got}, byte for byte the clip sent` :
        `${got}, the clip of ${id} (its bytes differ from the clip sent, ${c.decoded}); matched on ${RECEIVED_MATCH}`) : got;
      return `${how}; ${ready} ms after y`;
    })
    && await step(VOICE_STEPS[3], () => openClip(b, c, received ?? c.decoded, W))
    && await step(VOICE_STEPS[4], () => play(b, W));
  return { direction: c.direction, profile: c.profile, ok, ready_ms: ready, sent_ms: at, end_ms: Date.now(), received, steps };
}

/** Every case in order, each from its direction's sender; a failed case does not stop the next. */
export async function voiceWalk(pair: [Station, Station], cases: VoiceCase[], W: number, dir: string): Promise<VoiceResult> {
  const out: VoiceCaseResult[] = [];
  for (const c of cases) {
    const [a, b] = c.direction === 0 ? pair : [pair[1], pair[0]];
    out.push(await voiceCase(a, b, c, W, dir));
  }
  return { ok: out.length > 0 && out.every((r) => r.ok), adapters: { a: pair[0].ui.kind, b: pair[1].ui.kind }, cases: out };
}

/** The plan the runner wrote (GALE_RT_VOICE_PLAN): { cases: VoiceCase[] }. */
export function readPlan(path: string): VoiceCase[] {
  const p = JSON.parse(readFileSync(path, 'utf8')) as { cases?: VoiceCase[] };
  if (!Array.isArray(p.cases) || !p.cases.length) throw new Error('the voice plan holds no case');
  return p.cases;
}

export function saveVoice(outDir: string, name: string, r: VoiceResult): void {
  mkdirSync(outDir, { recursive: true });
  writeFileSync(join(outDir, `${name}.json`), JSON.stringify(r, null, 2));
  for (const c of r.cases)
    console.log(`${c.ok ? 'PASS' : 'FAIL'} direction ${c.direction + 1} ${c.profile}: ${c.steps.map((s) => `${s.ok ? 'ok' : 'FAILED'} ${s.name}${s.error ? ` (${s.error})` : ''}`).join('; ')}` +
      (c.ready_ms === null ? '' : `; y to playback-ready ${c.ready_ms} ms`));
}
