// Pictures of a station's main screens, for the public site, through the kiosk relay's calls only
// (Runtime.evaluate, Input.dispatchKeyEvent, Page.captureScreenshot). Read-only: it opens screens by their
// keys, takes the picture and goes back to MAIN. It presses no key that sends, grants, keys, changes a
// setting or answers a question, and it stops at once if a question is open. Run by screenshots.spec.ts.
import { mkdirSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { RelayUI, type Cdp } from './relay';
import { screenId, text, until, type StationUI } from './station';
import { words } from './sheet';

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
export async function takeShots(cdp: Cdp, dir: string, shots = SHOTS): Promise<string[]> {
  const ui = new RelayUI(cdp);
  mkdirSync(dir, { recursive: true });
  await until('the frame', async () => await screenId(ui), 20_000);
  await noQuestion(ui);
  const startLayer = await layer(ui);
  const written: string[] = [];
  const captions: string[] = [];
  try {
    await toMain(ui);
    for (const s of shots) {
      await toLayer(ui, s.layer);
      await toMain(ui);
      await noQuestion(ui);
      if (s.screen !== 'MAIN') await ui.key(s.key);
      await until(`screen ${s.screen} after ${s.key}`, async () => (await screenId(ui)) === s.screen, 10_000, () => screenId(ui));
      await pause(SETTLE_MS);
      await noQuestion(ui);
      writeFileSync(join(dir, s.file), await picture(cdp));
      written.push(join(dir, s.file));
      captions.push(`${s.file}: ${s.caption}`);
    }
  } finally {
    // Back to the start screen and the layer found, whether the run passed or failed. A question open stops this too.
    if ((await text(ui, 'confirm').catch(() => 'x')) === null) {
      await toMain(ui).catch(() => undefined);
      await toLayer(ui, startLayer).catch(() => undefined);
    }
  }
  const cap = join(dir, 'captions.txt');
  writeFileSync(cap, captions.join('\n') + '\n');
  return [...written, cap];
}
