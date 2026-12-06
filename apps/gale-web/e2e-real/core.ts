// Helpers for the real-core walks: one request to a core's line API, the screen opened from the
// core's own web port, and a trusted keyboard y on the open question.
import net from 'node:net';
import { expect, type Page } from '@playwright/test';

export const API = Number(process.env.GALE_API ?? 4110);
export const PEER_API = Number(process.env.GALE_PEER_API ?? 4111);
export const ME = process.env.GALE_STATION ?? 'AAM491';
export const PEER = process.env.GALE_PEER ?? 'AAM492';

/** One request to a core's line API (one JSON object per line). */
export function line(port: number, req: Record<string, string>): Promise<Record<string, unknown>> {
  return new Promise((resolve, reject) => {
    const s = net.connect(port, '127.0.0.1', () => s.write(JSON.stringify(req) + '\n'));
    let buf = '';
    s.on('data', (d) => {
      buf += d.toString();
      const n = buf.indexOf('\n');
      if (n >= 0) {
        s.end();
        resolve(JSON.parse(buf.slice(0, n)));
      }
    });
    s.on('error', reject);
  });
}

export async function yes(page: Page, text?: string | RegExp): Promise<void> {
  const q = page.getByTestId('confirm');
  await expect(q).toBeFocused();
  if (text) await expect(q).toContainText(text);
  await page.waitForTimeout(400);
  await page.keyboard.press('y');
  await expect(q).toHaveCount(0);
}

export async function open(page: Page): Promise<void> {
  await page.goto('/');
  await expect(page.getByTestId('st-core')).toHaveText('core up');
  await expect(page.getByTestId('station')).toHaveText(ME);
}

/**
 * One connection to the core (the core 76390b1 segfaults when training is toggled while a second
 * connection makes requests: api_server.cpp:2608-2612). The page's own WebSocket goes through
 * this proxy, and `send` puts a request on that same connection, as another client's would, so a
 * training toggle never runs beside another connection's request. Register before page.goto.
 */
export async function sameConnection(page: Page): Promise<{ send: (req: Record<string, string>) => Promise<Record<string, unknown>> }> {
  let server: import('@playwright/test').WebSocketRoute | null = null;
  let n = 0;
  const waiting = new Map<string, (r: Record<string, unknown>) => void>();
  await page.routeWebSocket(/\/ws$/, (ws) => {
    const s = ws.connectToServer();
    server = s;
    ws.onMessage((m) => s.send(m));
    s.onMessage((m) => {
      const text = typeof m === 'string' ? m : m.toString();
      try {
        const r = JSON.parse(text) as Record<string, unknown>;
        const done = typeof r.rid === 'string' ? waiting.get(r.rid) : undefined;
        if (done) {
          waiting.delete(r.rid as string);
          return done(r);
        }
      } catch {
        // not ours: pass it on
      }
      ws.send(m);
    });
  });
  return {
    send: (req) => new Promise((resolve, reject) => {
      if (!server) return reject(new Error('the page has no connection to the core yet'));
      const rid = `probe-${++n}`;
      waiting.set(rid, resolve);
      server.send(JSON.stringify({ ...req, rid }));
    }),
  };
}
