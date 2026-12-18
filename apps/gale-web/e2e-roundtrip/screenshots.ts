// Pictures of a station's main screens, for the public site, through the kiosk relay's calls only
// (Runtime.evaluate, Input.dispatchKeyEvent, Page.captureScreenshot). Read-only: it opens screens by their
// keys, takes the picture and goes back to MAIN. It presses no key that sends, grants, keys, changes a
// setting or answers a question, and it stops at once if a question is open. Run by screenshots.spec.ts.
import type { Page } from '@playwright/test';
import { mkdirSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { RelayUI, type Cdp } from './relay';
import { screenId, text, until, type StationUI } from './station';
import { words } from './sheet';
import { FrameRecorder } from './frames.mjs';

export interface Shot {
  file: string;
  /** The screen id the frame must show. */
  screen: string;
  /** From MAIN: one key that opens the screen (a letter or an F-key), or Shift+F1. */
  key: string;
  layer: 'operate' | 'station';
  /** What the screen shows, in plain words: no call, frequency or host. */
  caption: string;
}

// No key here is y, n or Enter: those answer a question, so RX LOG (y) and DETAILS (n) are not shot. STATION opens by i.
export const SHOTS: Shot[] = [
  { file: '01-main.png', screen: 'MAIN', key: 'F10', layer: 'operate', caption: 'The start screen: the keys down the left open each part of the station.' },
  { file: '02-inbox.png', screen: 'MSG-INBOX', key: 'F3', layer: 'operate', caption: 'The inbox: messages that came in, newest first.' },
  { file: '03-compose.png', screen: 'MSG-COMPOSE', key: 'F2', layer: 'operate', caption: 'A new message: To, Subject and Text, with the rest filled in for the operator.' },
  { file: '04-outbox.png', screen: 'MSG-OUTBOX', key: 'F5', layer: 'operate', caption: 'The outbox: messages waiting to go, on the air, sent or failed.' },
  { file: '05-station.png', screen: 'STATION', key: 'i', layer: 'operate', caption: "This station: its fingerprint, to read to a keymaster, its settings, and each service's own addresses." },
  { file: '06-help.png', screen: 'HELP', key: 'Shift+F1', layer: 'operate', caption: 'Every key, and what the state words in the title bar mean.' },
  { file: '07-radio.png', screen: 'RADIO', key: 'd', layer: 'station', caption: 'The scanner: what the radio is doing now, scanning, holding or recording.' },
  { file: '08-heard.png', screen: 'HEARD', key: 'w', layer: 'station', caption: 'Stations heard: the most recent first, with favourites starred.' },
  { file: '09-machine-mode.png', screen: 'BBS-SETUP', key: 'b', layer: 'station', caption: 'Machine mode: whether the station answers by itself, and what other stations may pull from it.' },
  { file: '10-settings.png', screen: 'SETTINGS', key: 'x', layer: 'station', caption: 'Settings: what the operator may change, and what is locked.' },
];

// Only a verified dev stub may open messages or restart at SETUP. Never send
// these sequences through a station relay.
const LESSON_SHOTS = [
  ...SHOTS.filter(s => ['MAIN', 'MSG-INBOX', 'MSG-COMPOSE', 'MSG-OUTBOX', 'HEARD', 'SETTINGS'].includes(s.screen)),
  { file: '11-msg-view.png', screen: 'MSG-VIEW', key: 'F3', layer: 'operate', caption: 'Read a received message.' },
  { file: '12-keys.png', screen: 'KEYS', key: 'j', layer: 'station', caption: 'Compare the keys held with the keys in use.' },
  { file: '13-training.png', screen: 'TRAINING', key: 't', layer: 'station', caption: 'Check the practice store before you start.' },
  { file: '14-first-run.png', screen: 'first-run', key: '', layer: 'operate', caption: 'First start asks for the station call.' },
  { file: '15-guide.png', screen: 'guide', key: 'F1', layer: 'operate', caption: 'The first seven steps in GUIDE.' },
  { file: '16-ask.png', screen: 'guide', key: 'F1', layer: 'operate', caption: 'Ask a question about MAIN.' },
  { file: '17-receipt.png', screen: 'MSG-VIEW', key: 'F5', layer: 'operate', caption: 'Check the station receipt on a sent message.' },
] satisfies Shot[];

async function prepareLesson(page: Page, ui: StationUI, shot: Shot) {
  const fresh = shot.screen === 'first-run';
  await page.goto(new URL('/?stub=1&profile=new&lang=en' + (shot.key === 'F5' ? '&receipts=1' : '') + (fresh ? '&fresh=1' : ''), page.url()).href);
  await page.getByTestId(fresh ? 'setup-f-call' : 'screen-MAIN').waitFor();
  if (!await page.evaluate(() => '__galeStub' in window)) throw new Error('Tutorial pictures require the stub');
  if (fresh) return;
  await noQuestion(ui);
  if (shot.key === 'F5') {
    await page.getByTestId('st-counts').filter({ hasText: /receipted 1/ }).waitFor();
  }
  await toLayer(ui, shot.layer);
  if (shot.screen !== 'MAIN') await ui.key(shot.key);
  if (shot.screen === 'MSG-VIEW') {
    await page.getByTestId(shot.key === 'F3' ? 'inbox-row-0' : 'outbox-row-0').waitFor();
    await ui.key('ArrowDown');
    await noQuestion(ui);
    await ui.key('Enter');
  } else if (shot.screen === 'guide') {
    await page.getByTestId('guide-topic-screen').waitFor();
    await ui.key(shot.file === '16-ask.png' ? 'ArrowLeft' : 'ArrowRight');
    await page.getByTestId(shot.file === '16-ask.png' ? 'guide-ask-input' : 'guide-step-SETUP').waitFor();
  }
}

// Mask the stub fixtures in the rendered text, including polls between paints.
// Each shot gets a fresh document so the observer never affects the next walk.
async function maskFixtures(page: Page) {
  await page.evaluate(() => {
    const mask = () => {
      const nodes = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
      for (let node = nodes.nextNode(); node; node = nodes.nextNode()) {
        const before = node.nodeValue ?? '';
        const after = before.replace(/AAM\d+|TRAIN-NCS|PRAC-[A-Z]+|[sS]can:\d+|CHAT-[A-F0-9]+|PRAC\d+|(?:[A-Z0-9]{4} ){3}[A-Z0-9]{4}/g,
          value => 'X'.repeat(value.length));
        if (after !== before) node.nodeValue = after;
      }
    };
    mask();
    new MutationObserver(mask).observe(document.body, { subtree: true, childList: true, characterData: true });
  });
}

const LAYER_TEXT = { operate: words('layer.operate'), station: words('layer.station') } as const;
const SETTLE_MS = 1500;
const pause = (ms: number) => new Promise((r) => setTimeout(r, ms));

async function noQuestion(ui: StationUI): Promise<void> {
  const q = await text(ui, 'confirm');
  if (q !== null) throw new Error(`a question is open on the station (${q.slice(0, 80)}): nothing pressed`);
}

async function layer(ui: StationUI): Promise<'operate' | 'station'> {
  const t = await text(ui, 'layer');
  if (t === LAYER_TEXT.operate) return 'operate';
  if (t === LAYER_TEXT.station) return 'station';
  throw new Error(`the frame shows no layer (${String(t)})`);
}

async function toLayer(ui: StationUI, want: 'operate' | 'station'): Promise<void> {
  if ((await layer(ui)) === want) return;
  await noQuestion(ui);
  await ui.key('F8');
  await until(`the ${want} layer after F8`, async () => (await layer(ui)) === want, 10_000, () => text(ui, 'layer'));
}

async function toMain(ui: StationUI): Promise<void> {
  if ((await screenId(ui)) === 'MAIN') return;
  await ui.key('F10');
  await until('MAIN after F10', async () => (await screenId(ui)) === 'MAIN', 10_000, () => screenId(ui));
}

/** One picture, as PNG bytes, by Page.captureScreenshot. */
async function picture(cdp: Cdp): Promise<Buffer> {
  const r = await cdp.send('Page.captureScreenshot', { format: 'png' });
  if (typeof r.data !== 'string') throw new Error('Page.captureScreenshot gave no image');
  return Buffer.from(r.data, 'base64');
}

/** Take SHOTS from the station behind cdp into dir, with captions.txt; the files written. Leaves MAIN and the layer as found. */
export async function takeShots(cdp: Cdp, dir: string, stub?: Page): Promise<string[]> {
  const ui = new RelayUI(cdp);
  mkdirSync(dir, { recursive: true });
  await until('the frame', async () => await screenId(ui), 20_000);
  await noQuestion(ui);
  const startLayer = await layer(ui);
  const written: string[] = [];
  const captions: string[] = [];
  try {
    await toMain(ui);
    for (const s of stub ? LESSON_SHOTS : SHOTS) {
      if (stub) await prepareLesson(stub, ui, s);
      else {
        await toLayer(ui, s.layer);
        await toMain(ui);
        await noQuestion(ui);
        if (s.screen !== 'MAIN') await ui.key(s.key);
      }
      await until(`screen ${s.screen} after ${s.key}`, async () => (await screenId(ui)) === s.screen, 10_000, () => screenId(ui));
      await pause(SETTLE_MS);
      await noQuestion(ui);
      if (stub) await maskFixtures(stub);
      writeFileSync(join(dir, s.file), await picture(cdp));
      written.push(join(dir, s.file));
      captions.push(`${s.file}: ${s.caption}`);
    }
  } finally {
    // Back to the start screen and the layer found, whether the run passed or failed. A question open stops this too.
    if (!stub && (await text(ui, 'confirm').catch(() => 'x')) === null) {
      await toMain(ui).catch(() => undefined);
      await toLayer(ui, startLayer).catch(() => undefined);
    }
  }
  const cap = join(dir, 'captions.txt');
  writeFileSync(cap, captions.join('\n') + '\n');
  return [...written, cap];
}

/**
 * Frames, not shots: the kiosk's picture every intervalMs for seconds, as JPEGs named by capture time (epoch ms) in
 * dir/STATION/, with one line per frame in dir/frames.jsonl (frames.mjs). It presses no key and changes nothing, so it
 * runs beside an operator or an idle station. A walk that holds the relay cannot run this beside it: during T3 and the
 * ALE leg the same recorder rides inside the walk (frames-tap.mjs). Returns the frames taken.
 */
export async function recordFrames(cdp: Cdp, dir: string, station: string, seconds: number, intervalMs = 1000): Promise<number> {
  const rec = new FrameRecorder({ send: (method, params) => cdp.send(method, params), dir, station, intervalMs });
  rec.start();
  await pause(seconds * 1000);
  await rec.stop();
  if (!rec.count) throw new Error(`no frame was taken from ${station} (${rec.errors} error(s), see frames.jsonl)`);
  return rec.count;
}
