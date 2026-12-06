// Stage 7's voice walk (e2e-roundtrip/voice.ts; docs/gale-voice.md, "The station voice step"), both ways, each profile
// in the runner's plan (GALE_RT_VOICE_PLAN), its result in $GALE_RT_OUT/<test>.json.
//   T3 voice: both kiosks through their relays (GALE_A_RELAY, GALE_B_RELAY), as tools/voice_leg.py runs it from
//             choice 6 after T3. It keys radios: nothing here starts it, and agent_walk t1 never sets the relays.
//   T1 voice: the same walk on the local audio stand (tests/voice_stand_test.py --kiosk), each station's page
//             behind a stand-in relay, so the walk uses only the calls the kiosk relay allows.
import { join } from 'node:path';
import { readFileSync } from 'node:fs';
import { expect, test, type Page } from '@playwright/test';
import { relayMethods, KioskRelay, RelayUI } from './relay';
import { CAP_MS } from './roundtrip';
import { standInRelay } from './standin';
import { goTo, lineApi, PlaywrightUI, type Station } from './station';
import { clipFileName, readPlan, saveVoice, voiceWalk, type VoiceCase } from './voice';
import { words } from './sheet';

test.use({ screenshot: 'off', video: 'off', trace: 'off' });

const env = (k: string, d = '') => process.env[k] || d;
const node = (n: 'A' | 'B') => ({
  name: env(`GALE_${n}`, env(`GALE_${n}_ADDR`)), addr: env(`GALE_${n}_ADDR`), url: env(`GALE_${n}_URL`),
  api: Number(env(`GALE_${n}_API`)),
});
const OUT = () => env('GALE_RT_OUT', join('test-results', 'roundtrip'));

test('T3 voice: both kiosks through their relays', async () => {
  test.skip(!process.env.GALE_A_RELAY || !process.env.GALE_B_RELAY || !process.env.GALE_RT_VOICE_PLAN,
    'T3 only: GALE_A_RELAY, GALE_B_RELAY and GALE_RT_VOICE_PLAN');
  const cases = readPlan(process.env.GALE_RT_VOICE_PLAN!);
  const [A, B] = [node('A'), node('B')];
  const relays = [await KioskRelay.connect(process.env.GALE_A_RELAY!), await KioskRelay.connect(process.env.GALE_B_RELAY!)];
  try {
    const a: Station = { name: A.name, addr: A.addr, ui: new RelayUI(await relays[0].attach(new URL(A.url).origin)), api: lineApi(A.name, A.api) };
    const b: Station = { name: B.name, addr: B.addr, ui: new RelayUI(await relays[1].attach(new URL(B.url).origin)), api: lineApi(B.name, B.api) };
    const r = await voiceWalk([a, b], cases, CAP_MS, join(OUT(), 'voice-t3'));
    saveVoice(OUT(), 'voice-t3', r);
    expect(r.cases.filter((c) => !c.ok).map((c) => `${c.direction} ${c.profile}`)).toEqual([]);
  } finally {
    for (const x of relays) await x.close();
  }
});

// The relay's socket for the stand-in: Linux's abstract namespace, never a file path (roundtrip.spec.ts standInSock).
const standInSock = (name: string) => `\0gale-voice-${process.pid}-${name}`;

async function checkClipLimit(sender: Station, receiver: Station, page: Page, c: VoiceCase, service: string) {
  const listed = await sender.api.call('services_list');
  const rows = listed.services as { service: string; voice_clip_max_bytes?: number | null }[] | undefined;
  const limit = rows?.find((row) => row.service === service)?.voice_clip_max_bytes;
  if (typeof limit !== 'number' || !Number.isSafeInteger(limit) || limit < 1) {
    throw new Error('the stand core did not report a voice clip size limit');
  }
  const original = readFileSync(c.clip);
  const header = c.profile.startsWith('melpe-') ? 6 : 7;
  const frames = original.subarray(header);
  const oversized = Buffer.concat([original.subarray(0, header),
    ...Array.from({ length: Math.floor((limit - header) / frames.length) + 1 }, () => frames)]);
  await goTo(sender.ui, 'MSG-COMPOSE');
  await page.getByTestId('f-to_station').fill(receiver.addr);
  await page.getByTestId('f-voice-clip').setInputFiles({
    name: clipFileName(c.profile), mimeType: 'application/octet-stream', buffer: oversized,
  });
  await page.getByTestId('compose-send-voice-clip').click();
  await expect(page.getByTestId('help-line')).toHaveText(words('compose-voice-too-big', { size: oversized.length, limit }));
  const refused = await sender.api.call('send_voice', {
    to: receiver.addr, service, profile: c.profile, clip_b64: oversized.toString('base64'),
  });
  expect(refused.ok).toBe(false);
  expect(refused.error).toBe(`voice clip exceeds this service's limit of ${limit} bytes`);
}

test('T1 voice: both stations through stand-in relays, on the local audio stand', async ({ browser }) => {
  test.skip(!!process.env.GALE_A_RELAY || !process.env.GALE_RT_VOICE_PLAN, 'requires the local audio stand (GALE_RT_VOICE_PLAN, no relays)');
  const cases = readPlan(process.env.GALE_RT_VOICE_PLAN!);
  const service = env('GALE_RT_SERVICE', 'mars');
  const nodes = [node('A'), node('B')];
  const seen: string[] = [];
  const servers = [];
  const relays: KioskRelay[] = [];
  try {
    const stations: Station[] = [];
    const pages: Page[] = [];
    for (const [i, n] of nodes.entries()) {
      const page = (await PlaywrightUI.open(browser, n.url)).page;
      pages.push(page);
      const sock = standInSock(String(i));
      servers.push(await standInRelay(page, sock, seen));
      relays.push(await KioskRelay.connect(sock));
      stations.push({ name: n.name, addr: n.addr, ui: new RelayUI(await relays[i].attach(new URL(n.url).origin)), api: lineApi(n.name, n.api) });
    }
    // A stand starts with empty books: each station in the other's, as --fresh leaves the stations' books.
    for (const [i, s] of stations.entries()) {
      const far = stations[1 - i].addr;
      expect((await s.api.call('book_put', { name: far, call: far, kind: 'station', service })).ok).toBe(true);
    }
    for (const c of cases) {
      await checkClipLimit(stations[c.direction], stations[1 - c.direction], pages[c.direction], c, service);
    }
    const r = await voiceWalk([stations[0], stations[1]], cases, CAP_MS, join(OUT(), 'voice-t1'));
    saveVoice(OUT(), 'voice-t1', r);
    expect(r.cases.filter((c) => !c.ok).map((c) => `${c.direction} ${c.profile}`)).toEqual([]);
    // The walk used nothing the kiosk relay refuses.
    expect([...new Set(seen)].filter((m) => !relayMethods().has(m))).toEqual([]);
  } finally {
    for (const x of relays) await x.close();
    for (const s of servers) await new Promise((r) => s.close(r));
  }
});
