// The kiosk screenshots (screenshots.ts): not part of any walk, and skipped unless asked for.
//
//   GALE_SHOT_OUT     the directory the PNGs and captions.txt go to
//   GALE_SHOT_RELAY   a station's kiosk walk socket (forwarded here) and GALE_SHOT_ORIGIN its gale-web origin: a station
//   GALE_SHOT_FRAMES  SECONDS: take frames (JPEGs and frames.jsonl) for that long instead of the ten screens, with
//                     GALE_SHOT_STATION naming the station in the log and GALE_SHOT_MS the pace (1000 ms)
//   GALE_SHOT_URL     a gale-web page this run opens (the stub, or a core's): the same calls through the stand-in relay
//
// tools/kiosk_screenshots.sh runs it for a station.
import { test, type Browser, type Page } from '@playwright/test';
import { KioskRelay } from './relay';
import { standInRelay } from './standin';
import { PlaywrightUI } from './station';
import { recordFrames, takeShots } from './screenshots';

const OUT = process.env.GALE_SHOT_OUT;
const RELAY = process.env.GALE_SHOT_RELAY;
const URL_ = process.env.GALE_SHOT_URL;

test('kiosk screenshots', async ({ playwright }) => {
  test.skip(!OUT || !(RELAY || URL_), 'GALE_SHOT_OUT and GALE_SHOT_RELAY (with GALE_SHOT_ORIGIN) or GALE_SHOT_URL are not set');
  let sock = RELAY!;
  let stub: Page | undefined;
  let browser: Browser | null = null;
  let server: { close(cb: () => void): void } | null = null;
  if (!RELAY) {
    browser = await playwright.chromium.launch(process.env.GALE_CHROME ? { executablePath: process.env.GALE_CHROME } : {});
    const page: Page = (await PlaywrightUI.open(browser, URL_!)).page;
    if (process.env.GALE_TUTORIAL_SHOTS === '1') {
      if (new URL(URL_!).searchParams.get('stub') !== '1') throw new Error('Expected ?stub=1');
      stub = page;
    }
    sock = `\0gale-shot-${process.pid}`;
    server = await standInRelay(page, sock, []);
  }
  const relay = await KioskRelay.connect(sock);
  try {
    const origin = RELAY ? process.env.GALE_SHOT_ORIGIN! : new URL(URL_!).origin;
    const cdp = await relay.attach(origin);
    if (process.env.GALE_SHOT_FRAMES) {
      const n = await recordFrames(cdp, OUT!, process.env.GALE_SHOT_STATION ?? 'station', Number(process.env.GALE_SHOT_FRAMES),
        Number(process.env.GALE_SHOT_MS) || 1000);
      console.log(`${n} frame(s) in ${OUT}`);
    } else {
      const files = await takeShots(cdp, OUT!, stub);
      console.log(files.join('\n'));
    }
  } finally {
    await relay.close();
    if (server) await new Promise<void>((r) => server!.close(r));
    await browser?.close();
  }
});
