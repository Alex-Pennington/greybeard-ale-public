// T1's multi-service case, on the controller stand (tests/rt_services.py runs it, tools/agent_walk.py t1 calls it):
// both stations work the three test services (tests/rt_stand.py), each from an address of its own. No service is
// named here: the runner gives each step its service. Each test writes its result to $GALE_RT_OUT/<name>.json, which
// rt_services.py reads.
//
//   GALE_RT_CASE_STEP        crossing: A's COMPOSE refuses a To line naming book addresses of two services
//                            (GALE_RT_CROSSING_TO), before any question, and the core queues nothing (crossingRefused)
//                            send: A sends to B in GALE_RT_SERVICE from the screens, B receipts it (roundTrip, one way)
//   GALE_A / GALE_B, GALE_A_ADDR / GALE_B_ADDR (each station's address in GALE_RT_SERVICE), GALE_A_URL / GALE_B_URL,
//   GALE_A_API / GALE_B_API, GALE_RT_SERVICE, GALE_RT_WAIT_MS, GALE_RT_OUT: as roundtrip.spec.ts reads them.
import { mkdirSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { expect, test } from '@playwright/test';
import { capWait, crossingRefused, resultText, roundTrip } from './roundtrip';
import { lineApi, PlaywrightUI, type CallLog, type Station } from './station';
import { words } from './sheet';

const env = (k: string, d = '') => process.env[k] || d;
const STEP = env('GALE_RT_CASE_STEP');
const OUT = () => env('GALE_RT_OUT', join('test-results', 'roundtrip'));
const W = () => capWait(Number(env('GALE_RT_WAIT_MS')));

function station(n: 'A' | 'B', page: PlaywrightUI, calls: CallLog[]): Station {
  const name = env(`GALE_${n}`);
  return { name, addr: env(`GALE_${n}_ADDR`, name), ui: page, api: lineApi(name, Number(env(`GALE_${n}_API`)), calls) };
}

function save(name: string, r: unknown): void {
  mkdirSync(OUT(), { recursive: true });
  writeFileSync(join(OUT(), `${name}.json`), JSON.stringify(r, null, 2));
}

test('T1 services: a To line naming two services is refused on COMPOSE, nothing queued', async ({ browser }) => {
  test.skip(STEP !== 'crossing', "the controller stand's multi-service case only (GALE_RT_CASE_STEP=crossing)");
  const to = env('GALE_RT_CROSSING_TO');
  expect(to.split(/\s+/).length).toBeGreaterThan(1);
  const ui = await PlaywrightUI.open(browser, env('GALE_A_URL'));
  const a = station('A', ui, []);
  const t0 = Date.now();
  try {
    // The frame up first, as the round trip's first step waits for it: a page still starting can take COMPOSE's focus.
    await expect(ui.page.getByTestId('station')).toHaveText(a.name, { timeout: W() });
    await expect(ui.page.getByTestId('st-core')).toHaveText(words('strip.core-up'), { timeout: W() });
    const note = await crossingRefused(a, to, W());
    save('crossing', { ok: true, ms: Date.now() - t0, note });
  } catch (e) {
    save('crossing', { ok: false, ms: Date.now() - t0, error: e instanceof Error ? e.message : String(e) });
    throw e;
  }
});

test("T1 services: A sends to B in the run's service from the screens, B receipts it", async ({ browser }) => {
  test.skip(STEP !== 'send', "the controller stand's multi-service case only (GALE_RT_CASE_STEP=send)");
  const service = env('GALE_RT_SERVICE');
  expect(service).not.toBe('');
  const calls: CallLog[] = [];
  const a = station('A', await PlaywrightUI.open(browser, env('GALE_A_URL')), calls);
  const b = station('B', await PlaywrightUI.open(browser, env('GALE_B_URL')), calls);
  // The book entries are the runner's (rt_services.py): each station holds the other's address in this service, and
  // A also B's in the others, as the crossing step needs.
  const r = await roundTrip(a, b, {
    dir: join(OUT(), service), send: 'ui', receipt: 'ui', book: false, service,
    subject: `SERVICE TRIP ${Date.now() % 100000}`, waitMs: W(),
  }, calls);
  save(service, r);
  console.log(resultText(r));
  expect(r.steps.filter((s) => !s.ok)).toEqual([]);
  expect(r.ok).toBe(true);
});
