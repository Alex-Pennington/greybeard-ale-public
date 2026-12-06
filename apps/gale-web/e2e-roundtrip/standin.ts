// A stand-in for gale-kiosk-walk-relay, for the tests that run the relay path off the air (T1): the round trip's
// relay tests (roundtrip.spec.ts) and the voice walk's (voice.spec.ts).
import net from 'node:net';
import type { CDPSession, Page } from '@playwright/test';
import { relayMethods } from './relay';

/**
 * A stand-in for gale-kiosk-walk-relay on this machine: its socket framing (\0-ended DevTools
 * messages), its getTargets and flat attach, and its refusal of every method not in its METHODS
 * (read from the relay's own source). Behind it is the page's own DevTools session, where the
 * station's relay has the kiosk chromium's pipe.
 */
export async function standInRelay(page: Page, sock: string, seen: string[]): Promise<net.Server> {
  const allowed = relayMethods();
  const cdp: CDPSession = await page.context().newCDPSession(page);
  const server = net.createServer((c) => {
    let buf = '';
    c.on('data', async (d) => {
      buf += d.toString();
      for (let i = buf.indexOf('\0'); i >= 0; i = buf.indexOf('\0')) {
        const m = JSON.parse(buf.slice(0, i)) as { id: number; method: string; params?: Record<string, unknown> };
        buf = buf.slice(i + 1);
        seen.push(m.method);
        const answer = (body: Record<string, unknown>) => c.write(JSON.stringify({ id: m.id, ...body }) + '\0');
        if (!allowed.has(m.method)) { answer({ error: { code: -32601, message: `walk relay: ${m.method} is not allowed` } }); continue; }
        if (m.method === 'Target.getTargets') { answer({ result: { targetInfos: [{ targetId: 'kiosk', type: 'page', url: page.url() }] } }); continue; }
        if (m.method === 'Target.attachToTarget') { answer({ result: { sessionId: 'walk' } }); continue; }
        if (m.method === 'Target.detachFromTarget') { answer({ result: {} }); continue; }
        try {
          answer({ result: await cdp.send(m.method as 'Runtime.evaluate', m.params as never) });
        } catch (e) {
          answer({ error: { message: String(e) } });
        }
      }
    });
  });
  await new Promise<void>((r) => server.listen(sock, r));
  return server;
}
