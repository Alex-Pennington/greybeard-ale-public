// A station of the round trip: its screen (ui) and its core's line API (api). The same scenario
// (roundtrip.ts) runs on any pair of stations, whatever drives their screens:
//  - PlaywrightUI: a browser Playwright starts (T1 on a real core --loopback-pair; T2 on a bench);
//  - RelayUI (relay.ts): the kiosk's own chromium through gale-kiosk-walk-relay (T3), with only the
//    calls that relay allows.
// Every screen, key, testid and question word comes from gale-web's own source (screens.ts,
// keys.ts, testid.ts, text.ts, protected.ts), and every API reply is checked against
// core-api.json as it arrives, so a field read from the wrong place fails here, by name.
import { mkdirSync, writeFileSync } from 'node:fs';
import net from 'node:net';
import { join } from 'node:path';
import { expect, type Browser, type Locator, type Page } from '@playwright/test';
// ws, not the global: Node 20 (saga) has no global WebSocket; Node 22 does.
import { WebSocket } from 'ws';
import { ARM_MS } from '../src/confirm/protected';
import { CORE_WS_URL } from '../src/core/client';
import { conform } from '../src/core/contract';
import type { ContractCommand } from '../src/core/core-api.gen';
import { screenDef } from '../src/screens';
import { tid } from '../src/testid';

export type Reply = Record<string, unknown>;

/** A station's screen: read by evaluating in the page, driven by trusted keys. */
export interface StationUI {
  readonly kind: 'playwright' | 'relay';
  /** The value of a JavaScript expression in the page (by value; a promise is awaited). */
  evaluate<T>(expr: string): Promise<T>;
  /** One key as agent_walk writes it: 'y', 'K', 'Enter', 'Ctrl+Enter', 'F5'. */
  key(k: string): Promise<void>;
  /** Text, one key per character. */
  type(text: string): Promise<void>;
  /** What the screen shows now, as files dir/name.*; the paths written. */
  capture(dir: string, name: string): Promise<string[]>;
}

/** A station's core: one request on its line API, the reply checked against the contract. */
export interface StationAPI {
  call(cmd: ContractCommand, args?: Record<string, string>): Promise<Reply>;
}

export interface Station {
  /** The station's call: what the frame shows (status.station) and what its message ids start with. */
  name: string;
  /**
   * Its address in the run's service: what the other station types in To, books it under, and sees
   * as the sender and the receipting station. A station has an address per service it works, and it
   * is its call only where the service's table names no identity file (the core's service_address).
   */
  addr: string;
  ui: StationUI;
  api: StationAPI;
}

/** One API call, for the summary: which station, which command, how it went. */
export interface CallLog {
  station: string;
  cmd: string;
  ok: boolean;
  ms: number;
}

/** A reply that breaks core-api.json: the run stops on it (T3 run 5's reception was one). */
export class ContractBreak extends Error {}

/** The line API at host:port (one JSON object per line, one request per connection). */
export function lineApi(station: string, port: number, log: CallLog[] = [], host = '127.0.0.1', timeoutMs = 15_000): StationAPI {
  const one = (req: Reply) => new Promise<Reply>((resolve, reject) => {
    const s = net.connect(port, host, () => s.write(JSON.stringify(req) + '\n'));
    let buf = '';
    const timer = setTimeout(() => { s.destroy(); reject(new Error(`${station} ${String(req.cmd)}: no answer from the core in ${timeoutMs} ms`)); }, timeoutMs);
    s.on('data', (d) => {
      buf += d.toString();
      const n = buf.indexOf('\n');
      if (n < 0) return;
      clearTimeout(timer);
      s.end();
      try { resolve(JSON.parse(buf.slice(0, n)) as Reply); } catch (e) { reject(e); }
    });
    s.on('error', (e) => { clearTimeout(timer); reject(e); });
  });
  return {
    async call(cmd, args = {}) {
      const t0 = Date.now();
      const r = await one({ cmd, ...args });
      log.push({ station, cmd, ok: r.ok === true, ms: Date.now() - t0 });
      if (r.ok === true) {
        const errs = conform(cmd, r);
        if (errs.length) throw new ContractBreak(`${station} ${cmd}: the reply breaks core-api.json: ${errs.slice(0, 5).join('; ')}`);
      }
      return r;
    },
  };
}

// ---- reading the screen ----------------------------------------------------------------------

/** A testid's CSS selector; the id must be one gale-web draws (tid throws otherwise). */
export const sel = (id: string) => `[data-testid="${tid(id)}"]`;
const js = (v: unknown) => JSON.stringify(v);

/** A testid's text, or null when the screen does not show it. */
export function text(ui: StationUI, id: string): Promise<string | null> {
  return ui.evaluate<string | null>(`document.querySelector(${js(sel(id))})?.textContent ?? null`);
}

/** A list row's attributes (MsgList: data-state, data-selected, data-receipted), by message id. */
export interface RowSeen { state: string; selected: string; receipted: string; text: string }
export function row(ui: StationUI, screen: string, id: string): Promise<RowSeen | null> {
  return ui.evaluate<RowSeen | null>(`(() => {
    const r = document.querySelector(${js(`${sel(`screen-${screen}`)} [data-id="${id}"]`)});
    return r ? { state: r.dataset.state ?? '', selected: r.dataset.selected ?? '', receipted: r.dataset.receipted ?? '', text: r.textContent ?? '' } : null;
  })()`);
}

/** Wait until check() gives a value that is not false, null or undefined; fail with what it last saw. */
export async function until<T>(what: string, check: () => Promise<T | false | null | undefined>, timeoutMs = 20_000, seen?: () => Promise<unknown>): Promise<T> {
  const end = Date.now() + timeoutMs;
  for (;;) {
    const v = await check();
    if (v !== false && v !== null && v !== undefined) return v;
    if (Date.now() > end) {
      const last = seen ? await seen().catch((e) => `(could not read: ${String(e)})`) : undefined;
      throw new Error(`${what}: not within ${timeoutMs} ms${last === undefined ? '' : `; last seen ${js(last)}`}`);
    }
    await new Promise((r) => setTimeout(r, 100));
  }
}

/** The screen id the frame shows. */
export const screenId = (ui: StationUI) => text(ui, 'screen-id');

/** Go to a screen by its F-key from screens.ts (any screen, either layer), and wait for it. */
/**
 * A screen's rail entry, in the layer that holds it. The new profile draws the rail on MAIN only (PLAN.md, Phase 7,
 * Frame A), so from another screen go to MAIN first (F10); F8 changes the layer when the entry is not shown.
 */
export async function railEntry(page: Page, id: string): Promise<Locator> {
  if ((await page.getByTestId('rail').count()) === 0) {
    await page.keyboard.press('F10');
    await expect(page.getByTestId('rail')).toBeVisible();
  }
  const entry = page.getByTestId(`rail-${id}`);
  if (!(await entry.isVisible())) await page.keyboard.press('F8');
  return entry;
}

export async function goTo(ui: StationUI, id: string): Promise<void> {
  const fkey = screenDef(id).fkey;
  if (!fkey) throw new Error(`${id} has no F-key in screens.ts`);
  if ((await screenId(ui)) === id) return;
  await ui.key(fkey);
  await until(`screen ${id} after ${fkey}`, async () => (await screenId(ui)) === id, 10_000, () => screenId(ui));
}

/**
 * Answer the open question yes, as an operator does: the question holds `words`, then a keyboard y
 * after ARM_MS (protected.ts; a y sooner is typed ahead and dropped), then the question is gone.
 */
export async function yes(ui: StationUI, words: string): Promise<void> {
  const q = () => text(ui, 'confirm');
  await until(`the question "${words}"`, async () => (await q())?.includes(words), 10_000, q);
  await new Promise((r) => setTimeout(r, ARM_MS + 150));
  await ui.key('y');
  await until('the question to close after y', async () => (await q()) === null, 10_000, q);
}

/** What the screen shows, as text: the frame's lines and the page text, for a capture. */
export const SEEN_EXPR = `(() => {
  const t = (id) => document.querySelector('[data-testid="' + id + '"]')?.textContent ?? null;
  return { url: location.href, screen: t('screen-id'), station: t('station'), core: t('st-core'), layer: t('layer'),
    help: t('help-line'), question: t('confirm'), focus: document.activeElement?.getAttribute('data-testid') ?? document.activeElement?.tagName ?? null,
    text: (document.body?.innerText ?? '').slice(0, 20000) };
})()`;

/** The page's text and DOM to dir/name.txt and .html; the paths written. */
export async function writeSeen(ui: StationUI, dir: string, name: string, note = ''): Promise<string[]> {
  mkdirSync(dir, { recursive: true });
  const seen = await ui.evaluate<Record<string, unknown>>(SEEN_EXPR);
  const html = await ui.evaluate<string>(`document.documentElement.outerHTML.slice(0, 400000)`);
  const txt = join(dir, `${name}.txt`);
  const dom = join(dir, `${name}.html`);
  const { text: body, ...frame } = seen;
  writeFileSync(txt, `${note ? `${note}\n` : ''}${JSON.stringify(frame, null, 2)}\n\n${String(body)}\n`);
  writeFileSync(dom, html);
  return [txt, dom];
}

// ---- Playwright ------------------------------------------------------------------------------

const PW_MODS: Record<string, string> = { Ctrl: 'Control', Alt: 'Alt', Shift: 'Shift', Meta: 'Meta' };

/** A station screen in a browser Playwright drives (T1, T2). Keys are trusted keyboard events. */
export class PlaywrightUI implements StationUI {
  readonly kind = 'playwright' as const;
  constructor(readonly page: Page) {}

  /**
   * A station's gale-web, served by its own core at url. The built app dials CORE_WS_URL (its own
   * station's core, the kiosk's case); the second station of a loopback pair serves on another
   * port, so its page's socket is carried to that core's own /ws, the page and its CSP unchanged.
   */
  static async open(browser: Browser, url: string): Promise<PlaywrightUI> {
    const page = await (await browser.newContext({ viewport: { width: 1280, height: 720 } })).newPage();
    const own = new URL(url);
    if (own.port !== new URL(CORE_WS_URL).port) {
      const target = `ws://${own.host}/ws`;
      await page.routeWebSocket(CORE_WS_URL, (ws) => {
        const core = new WebSocket(target);
        const early: string[] = [];
        core.onopen = () => { for (const m of early.splice(0)) core.send(m); };
        core.onmessage = (m) => ws.send(String(m.data));
        core.onclose = () => ws.close();
        core.onerror = () => ws.close();
        ws.onMessage((m) => { const t = typeof m === 'string' ? m : m.toString(); if (core.readyState === WebSocket.OPEN) core.send(t); else early.push(t); });
        ws.onClose(() => core.close());
      });
    }
    await page.goto(url);
    return new PlaywrightUI(page);
  }
  evaluate<T>(expr: string): Promise<T> {
    return this.page.evaluate(expr) as Promise<T>;
  }
  async key(k: string): Promise<void> {
    const parts = k.length > 1 && k.includes('+') ? k.split('+') : [k];
    await this.page.keyboard.press(parts.map((p, i) => (i < parts.length - 1 ? PW_MODS[p] ?? p : p)).join('+'));
  }
  async type(t: string): Promise<void> {
    await this.page.keyboard.type(t);
  }
  async capture(dir: string, name: string): Promise<string[]> {
    mkdirSync(dir, { recursive: true });
    const png = join(dir, `${name}.png`);
    await this.page.screenshot({ path: png, fullPage: true });
    return [png, ...(await writeSeen(this, dir, name))];
  }
}
