// SPDX-License-Identifier: GPL-3.0-or-later
// A frame recorder for a station's kiosk: Page.captureScreenshot at a steady pace, each frame a JPEG named by its
// capture time (epoch ms), and one JSON line per frame in frames.jsonl, so two kiosks sit on one clock (this host's).
// Plain JS on purpose: screenshots.ts imports it for the frames mode, and frames-tap.mjs loads it by node --import,
// where no TypeScript runs. It presses no key and reads nothing but the picture.
import { appendFileSync, mkdirSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';

export class FrameRecorder {
  /**
   * @param {{send: (method: string, params: object) => Promise<any>, dir: string, station: string,
   *          intervalMs?: number, quality?: number, now?: () => number}} o
   *   send: one DevTools call that returns the result object (it carries the session itself).
   */
  constructor(o) {
    this.send = o.send;
    this.station = o.station;
    this.dir = join(o.dir, o.station);
    this.log = join(o.dir, 'frames.jsonl');
    this.intervalMs = o.intervalMs ?? 1000;
    this.quality = o.quality ?? 60;
    this.now = o.now ?? Date.now;
    this.running = false;
    this.count = 0;
    this.errors = 0;
    this.loop = null;
  }

  start() {
    if (this.running) return;
    mkdirSync(this.dir, { recursive: true });
    this.running = true;
    this.loop = this.run();
  }

  async stop() {
    this.running = false;
    await this.loop;
  }

  async run() {
    while (this.running) {
      const t0 = this.now();
      try {
        const r = await this.send('Page.captureScreenshot', { format: 'jpeg', quality: this.quality });
        if (typeof r?.data !== 'string') throw new Error('Page.captureScreenshot gave no image');
        const t1 = this.now();
        // The page was drawn somewhere between the request and the answer: stamp the middle.
        const at = Math.round((t0 + t1) / 2);
        const file = `${this.station}/${at}.jpg`;
        writeFileSync(join(this.dir, `${at}.jpg`), Buffer.from(r.data, 'base64'));
        appendFileSync(this.log, JSON.stringify({ station: this.station, at, req: t0, done: t1, file }) + '\n');
        this.count++;
      } catch (e) {
        this.errors++;
        appendFileSync(this.log, JSON.stringify({ station: this.station, at: this.now(), error: String(e?.message ?? e).slice(0, 200) }) + '\n');
      }
      const wait = this.intervalMs - (this.now() - t0);
      if (this.running && wait > 0) await new Promise((r) => setTimeout(r, wait));
    }
  }
}
