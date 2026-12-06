// Stage 5's station step, the sender's half (e2e-roundtrip/standing.ts; docs/test-procedure.md, "Choice 6: the station
// runs itself"): A sends to B, and B's core receipts it by itself under its standing grants. The runner grants them on
// B's kiosk before, and restores them after; its result goes in $GALE_RT_OUT/<test>.json.
//   T3 standing: A's kiosk through its relay (GALE_A_RELAY), as tools/standing_leg.py runs it from choice 6. B's kiosk
//                is never touched here. It keys radios: nothing here starts it, and agent_walk t1 never sets the relay.
//   T1 standing: the same walk on the reply-windows stand (tools/agent_walk.py t1), A's page behind a stand-in relay,
//                so the walk uses only the calls the kiosk relay allows.
import { join } from 'node:path';
import { expect, test } from '@playwright/test';
import { relayMethods, KioskRelay, RelayUI } from './relay';
import { CAP_MS } from './roundtrip';
import { standInRelay } from './standin';
import { saveStanding, standingCase } from './standing';
import { lineApi, PlaywrightUI, type Station } from './station';

test.use({ screenshot: 'off', video: 'off', trace: 'off' });

const env = (k: string, d = '') => process.env[k] || d;
const node = (n: 'A' | 'B') => ({
  name: env(`GALE_${n}`, env(`GALE_${n}_ADDR`)), addr: env(`GALE_${n}_ADDR`), url: env(`GALE_${n}_URL`),
  api: Number(env(`GALE_${n}_API`)),
});
const OUT = () => env('GALE_RT_OUT', join('test-results', 'roundtrip'));
const STEP = process.env.GALE_RT_STANDING_STEP === '1';

// B's ui is never driven: the far station acts with no operator. Its slot is a stand-in that refuses every act.
const noUI = (who: string) => new Proxy({}, { get: (_t, p) => (p === 'kind' ? 'none' : async () => { throw new Error(`${who}'s kiosk is not touched in this step`); }) });

test('T3 standing: the sending kiosk through its relay, the far station untouched', async () => {
  test.skip(!STEP || !process.env.GALE_A_RELAY, 'T3 only: GALE_RT_STANDING_STEP and GALE_A_RELAY');
  const [A, B] = [node('A'), node('B')];
  const relay = await KioskRelay.connect(process.env.GALE_A_RELAY!);
  try {
    const a: Station = { name: A.name, addr: A.addr, ui: new RelayUI(await relay.attach(new URL(A.url).origin)), api: lineApi(A.name, A.api) };
    const b = { name: B.name, addr: B.addr, ui: noUI(B.name), api: lineApi(B.name, B.api) } as unknown as Station;
    const r = await standingCase(a, b, CAP_MS, join(OUT(), 'standing-t3'), env('GALE_RT_SERVICE'));
    saveStanding(OUT(), 'standing-t3', r);
    expect(r.steps.filter((s) => !s.ok).map((s) => s.name)).toEqual([]);
  } finally {
    await relay.close();
  }
});

// The relay's socket for the stand-in: Linux's abstract namespace, never a file path (roundtrip.spec.ts standInSock).
const standInSock = (name: string) => `\0gale-standing-${process.pid}-${name}`;

test('T1 standing: the sending page through a stand-in relay, the far station untouched', async ({ browser }) => {
  test.skip(!STEP || !!process.env.GALE_A_RELAY, 'T1 only: GALE_RT_STANDING_STEP on the stand, no relays');
  const [A, B] = [node('A'), node('B')];
  const seen: string[] = [];
  const page = (await PlaywrightUI.open(browser, A.url)).page;
  const sock = standInSock('a');
  const server = await standInRelay(page, sock, seen);
  const relay = await KioskRelay.connect(sock);
  try {
    const a: Station = { name: A.name, addr: A.addr, ui: new RelayUI(await relay.attach(new URL(A.url).origin)), api: lineApi(A.name, A.api) };
    const b = { name: B.name, addr: B.addr, ui: noUI(B.name), api: lineApi(B.name, B.api) } as unknown as Station;
    const r = await standingCase(a, b, CAP_MS, join(OUT(), 'standing-t1'), env('GALE_RT_SERVICE'));
    saveStanding(OUT(), 'standing-t1', r);
    expect(r.steps.filter((s) => !s.ok).map((s) => s.name)).toEqual([]);
    expect([...new Set(seen)].filter((m) => !relayMethods().has(m))).toEqual([]);
  } finally {
    await relay.close();
    await new Promise((r) => server.close(r));
  }
});
