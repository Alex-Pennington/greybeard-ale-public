// The kiosk's own chromium as a station screen (T3), through gale-kiosk-walk-relay: the screen the
// operator sees, read with Runtime.evaluate and driven with Input.dispatchKeyEvent, and nothing the
// relay does not already allow. The relay's list is read from the relay itself (METHODS in
// kiosk/gale-kiosk-walk-relay), so this adapter cannot drift from it: a call outside it throws here,
// the way the relay refuses it on the station.
//
// A capture from the kiosk (RelayUI.capture) is its text and DOM. A picture is Page.captureScreenshot,
// which the relay allows since the kiosk screenshots (screenshots.spec.ts); a station's relay allows it
// once the kiosk has restarted on the new relay.
import { readFileSync } from 'node:fs';
import net from 'node:net';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { writeSeen, type StationUI } from './station';

/** One DevTools session: a call and its result. */
export interface Cdp {
  send(method: string, params?: Record<string, unknown>): Promise<Record<string, unknown>>;
}

const RELAY = join(dirname(fileURLToPath(import.meta.url)), '..', 'kiosk', 'gale-kiosk-walk-relay');

/** The DevTools methods gale-kiosk-walk-relay lets a walk call (its METHODS), read from its source. */
export function relayMethods(source = readFileSync(RELAY, 'utf8')): Set<string> {
  const m = source.match(/^METHODS = frozenset\(\(([\s\S]*?)\)\)/m);
  if (!m) throw new Error('kiosk/gale-kiosk-walk-relay: no METHODS = frozenset((...)) found');
  const out = new Set([...m[1].matchAll(/'([A-Za-z]+\.[A-Za-z]+)'/g)].map((x) => x[1]));
  if (!out.size) throw new Error('kiosk/gale-kiosk-walk-relay: METHODS is empty');
  return out;
}

/** A session that refuses, as the relay does, every method the relay does not allow. */
export function guardToRelay(cdp: Cdp, allowed = relayMethods()): Cdp {
  return {
    send(method, params) {
      if (!allowed.has(method)) return Promise.reject(new Error(`walk relay: ${method} is not allowed`));
      return cdp.send(method, params);
    },
  };
}

// ---- keys, as agent_walk.py's key_events writes them ---------------------------------------------

const NAMED: Record<string, [string, string, number, string | null]> = {
  Enter: ['Enter', 'Enter', 13, '\r'], Escape: ['Escape', 'Escape', 27, null], Tab: ['Tab', 'Tab', 9, null],
  Backspace: ['Backspace', 'Backspace', 8, null], Delete: ['Delete', 'Delete', 46, null], Space: [' ', 'Space', 32, ' '],
  ArrowUp: ['ArrowUp', 'ArrowUp', 38, null], ArrowDown: ['ArrowDown', 'ArrowDown', 40, null],
  ArrowLeft: ['ArrowLeft', 'ArrowLeft', 37, null], ArrowRight: ['ArrowRight', 'ArrowRight', 39, null],
  Home: ['Home', 'Home', 36, null], End: ['End', 'End', 35, null], PageUp: ['PageUp', 'PageUp', 33, null], PageDown: ['PageDown', 'PageDown', 34, null],
};
for (let i = 1; i <= 12; i++) NAMED[`F${i}`] = [`F${i}`, `F${i}`, 111 + i, null];
const MODS: Record<string, number> = { Alt: 1, Ctrl: 2, Meta: 4, Shift: 8 };
const SHIFTED = '~!@#$%^&*()_+{}|:"<>?';

/** Input.dispatchKeyEvent parameters for one key ('y', 'K', 'Ctrl+Enter', 'F5'): down, then up. */
export function keyEvents(token: string): Record<string, unknown>[] {
  let mods = 0;
  let name = token;
  if (token.length > 1 && token.includes('+')) {
    const parts = token.split('+');
    if (parts[parts.length - 1] === '') parts.splice(-2, 2, '+');
    for (const m of parts.slice(0, -1)) {
      if (!(m in MODS)) throw new Error(`unknown modifier in ${token}`);
      mods |= MODS[m];
    }
    name = parts[parts.length - 1];
    if (name.length === 1 && /[a-z]/i.test(name) && !(mods & 8)) name = name.toLowerCase();
  }
  let key: string; let code: string; let vk: number; let text: string | null;
  if (name in NAMED) {
    [key, code, vk, text] = NAMED[name];
    if (mods & 7) text = null;
  } else if (name.length === 1) {
    key = name;
    if (/[a-z]/i.test(name)) { code = `Key${name.toUpperCase()}`; vk = name.toUpperCase().charCodeAt(0); }
    else if (/[0-9]/.test(name)) { code = `Digit${name}`; vk = name.charCodeAt(0); }
    else if (name === ' ') { code = 'Space'; vk = 32; }
    else { code = ''; vk = 0; }
    if (/[A-Z]/.test(name) || SHIFTED.includes(name)) mods |= 8;
    text = mods & 7 ? null : name;
  } else {
    throw new Error(`unknown key ${token}`);
  }
  const base = { key, code, windowsVirtualKeyCode: vk, nativeVirtualKeyCode: vk, modifiers: mods };
  const down = text ? { type: 'keyDown', ...base, text, unmodifiedText: text } : { type: 'rawKeyDown', ...base };
  return [down, { type: 'keyUp', ...base }];
}

/**
 * How many of type()'s key events go to the relay before the first is answered. The relay and chromium take a walk's
 * calls in the order sent, so the keys reach the page in the text's order; the window only stops each key waiting out
 * a round trip of its own. Choice 6, 2026-12-03: saga reaches Gangleri's relay over wg0 at about 73 ms a round trip,
 * so 539 characters (1078 events plus the To and Subject) took 95 s one at a time, and the link idled down before the
 * send. Kept small enough that the window's last event is answered well inside the relay's ANSWER_S (8 s).
 */
export const TYPE_WINDOW = 32;

/** A station screen through the kiosk relay's calls only. */
export class RelayUI implements StationUI {
  readonly kind = 'relay' as const;
  constructor(readonly cdp: Cdp, readonly typeWindow = TYPE_WINDOW) {}
  async evaluate<T>(expr: string): Promise<T> {
    const r = await this.cdp.send('Runtime.evaluate', { expression: expr, returnByValue: true, awaitPromise: true });
    const ex = r.exceptionDetails as { text?: string; exception?: { description?: string } } | undefined;
    if (ex) throw new Error(`page: ${ex.exception?.description ?? ex.text ?? 'an exception'}`.slice(0, 300));
    return (r.result as { value?: T } | undefined)?.value as T;
  }
  async key(k: string): Promise<void> {
    for (const e of keyEvents(k)) await this.cdp.send('Input.dispatchKeyEvent', e);
  }
  /** The text's keys in order, up to typeWindow of them unanswered at once (TYPE_WINDOW); the first refusal throws,
   * once every key sent is answered, and no key after it is sent. */
  async type(t: string): Promise<void> {
    const events = [...t].flatMap((ch) => keyEvents(ch === ' ' ? 'Space' : ch));
    const open = new Set<Promise<void>>();
    let failed: { e: unknown } | null = null;
    for (const e of events) {
      if (failed) break;
      const p: Promise<void> = this.cdp.send('Input.dispatchKeyEvent', e).then(
        () => { open.delete(p); },
        (err) => { failed ??= { e: err }; open.delete(p); });
      open.add(p);
      if (open.size >= this.typeWindow) await Promise.race(open);
    }
    await Promise.all(open);
    if (failed) throw (failed as { e: unknown }).e;
  }
  capture(dir: string, name: string): Promise<string[]> {
    return writeSeen(this, dir, name, 'kiosk relay: the screen as text and DOM (a picture is Page.captureScreenshot, e2e-roundtrip/screenshots.ts).');
  }
}

/**
 * The relay's socket (on the station, /run/gale-kiosk-walk/walk.sock, forwarded over ssh): DevTools
 * messages each ended by a \0, one walk at a time. attach() takes the page the operator sees, at the
 * station's own gale-web origin, as agent_walk's KioskCDP does: no new tab, no navigation, nothing
 * added to the page, and detach() leaves the kiosk as it was.
 */
export class KioskRelay {
  private nid = 0;
  private buf = '';
  private waiting = new Map<number, (m: Record<string, unknown>) => void>();
  private session: string | null = null;
  private constructor(private sock: net.Socket) {
    sock.on('data', (d) => {
      this.buf += d.toString();
      for (let i = this.buf.indexOf('\0'); i >= 0; i = this.buf.indexOf('\0')) {
        const msg = JSON.parse(this.buf.slice(0, i)) as Record<string, unknown>;
        this.buf = this.buf.slice(i + 1);
        const done = typeof msg.id === 'number' ? this.waiting.get(msg.id) : undefined;
        if (done) { this.waiting.delete(msg.id as number); done(msg); }
      }
    });
    sock.on('close', () => {
      for (const done of this.waiting.values()) done({ error: { message: 'the relay connection closed' } });
      this.waiting.clear();
    });
  }

  static connect(path: string, timeoutMs = 10_000): Promise<KioskRelay> {
    return new Promise((resolve, reject) => {
      const s = net.connect(path);
      const timer = setTimeout(() => { s.destroy(); reject(new Error(`the kiosk's walk socket did not answer in ${timeoutMs} ms`)); }, timeoutMs);
      s.once('connect', () => { clearTimeout(timer); resolve(new KioskRelay(s)); });
      s.once('error', (e) => { clearTimeout(timer); reject(e); });
    });
  }

  private call(method: string, params: Record<string, unknown> = {}, session = true, timeoutMs = 15_000): Promise<Record<string, unknown>> {
    const id = ++this.nid;
    const msg: Record<string, unknown> = { id, method, params };
    if (session && this.session) msg.sessionId = this.session;
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => { this.waiting.delete(id); reject(new Error(`${method}: the relay did not answer in ${timeoutMs} ms`)); }, timeoutMs);
      this.waiting.set(id, (m) => {
        clearTimeout(timer);
        const err = m.error as { message?: string } | undefined;
        if (err) reject(new Error(`${method}: ${err.message ?? JSON.stringify(err)}`));
        else resolve((m.result as Record<string, unknown>) ?? {});
      });
      this.sock.write(JSON.stringify(msg) + '\0');
    });
  }

  /** Attach to the kiosk page at origin (the station's gale-web); the session for RelayUI. */
  async attach(origin: string): Promise<Cdp> {
    const targets = (await this.call('Target.getTargets', {}, false)).targetInfos as { type: string; url: string; targetId: string }[];
    const pages = targets.filter((t) => t.type === 'page');
    const page = pages.find((t) => t.url.startsWith(origin));
    if (!page) throw new Error(`the kiosk shows no gale-web page at ${origin} (${pages.length} page target(s))`);
    this.session = (await this.call('Target.attachToTarget', { targetId: page.targetId, flatten: true }, false)).sessionId as string;
    for (const m of ['Page.enable', 'Runtime.enable', 'Network.enable']) await this.call(m);
    return guardToRelay({ send: (method, params) => this.call(method, params) });
  }

  /** Detach and close (shutdown first, so the relay, one walk at a time, sees the walk go). */
  async close(): Promise<void> {
    if (this.session) await this.call('Target.detachFromTarget', { sessionId: this.session }, false, 3_000).catch(() => undefined);
    this.session = null;
    await new Promise<void>((r) => this.sock.end(r));
    this.sock.destroy();
  }
}
