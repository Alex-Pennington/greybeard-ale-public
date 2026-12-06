// CAPTURES playback (coordinator ruling 2026-11-25, Alex: "Play in the browser"): the kiosk plays
// a recording through the box's own speakers, with Web Audio. Nothing here reaches the radio:
// the sound goes to the browser's audio output, and gale-web has no keying path.
//
// appliance-core 0fb6c5b serves no recording's sound (docs/api.md:735 "Playback isn't ruled on and
// isn't offered"; its web server serves only the web root, src/web_server.cpp). The call below is
// the core ask, served by the stub core only:
//   capture_audio {id, from_s, max_s} -> {ok, id, rate, channels, from_s, seconds, total_s, done,
//   pcm}: the recording's samples as 16-bit little-endian PCM in base64, at most max_s seconds a
//   reply (a WebSocket frame holds 1 MiB). `id` is the opaque id captures_list gives each row.
// No file name, path, WAV header or sidecar crosses: the engine puts the dial in the file name
// (greybeard-ale src/ale_engine.cpp), so the page never holds one, and none is ever sent.
// A row without an id (0fb6c5b's captures_list) is never asked for: "not served by this core".

import type { CoreReply } from '../../core/types';
import { t } from '../../sheet';

/** Why a recording can't be played when the core serves no sound. */
export const notServedAudio = (): string => t('radio.audio.not-served');
/** Seconds of sound a reply carries: 30 s of 8 kHz mono is about 640 KB of base64, under the 1 MiB frame. */
export const CHUNK_S = 30;
/** A hold or recording is at most 900 s (docs/api.md, scanner_record). */
export const MAX_PLAY_S = 900;

/**
 * A position in a recording in seconds, rounded to milliseconds. A sum of floats reads
 * 76.80000000000001, and the core refuses a number over 16 characters: every from_s goes through here.
 */
export const roundS = (s: number): number => Math.round(s * 1000) / 1000;

export interface Pcm {
  rate: number;
  channels: number;
  /** Interleaved, as sent. */
  samples: Int16Array;
  done: boolean;
  seconds: number;
}

/** capture_audio's reply as samples, or why it can't be played. */
export function decodePcm(r: CoreReply): Pcm | string {
  if (!r.ok) {
    const e = String(r.error ?? t('radio.no-reply'));
    return /^unknown (cmd|command)/i.test(e) ? notServedAudio() : t('radio.played.err', { why: e });
  }
  const rate = Number(r.rate);
  const channels = Number(r.channels ?? 1);
  if (!Number.isInteger(rate) || rate < 1000 || rate > 192000 || !Number.isInteger(channels) || channels < 1 || channels > 2) return t('radio.played.no-sound');
  const b64 = String(r.pcm ?? '');
  let bin = '';
  try {
    bin = atob(b64);
  } catch {
    return t('radio.played.partial');
  }
  const n = Math.floor(bin.length / 2);
  const samples = new Int16Array(n);
  for (let i = 0; i < n; i++) {
    const v = bin.charCodeAt(2 * i) | (bin.charCodeAt(2 * i + 1) << 8);
    samples[i] = v >= 0x8000 ? v - 0x10000 : v;
  }
  return { rate, channels, samples, done: r.done === true, seconds: Number(r.seconds ?? n / channels / rate) };
}

type AudioCtor = new () => AudioContext;

/** Plays PCM chunks one after another on the browser's audio output. One recording at a time. */
export class Player {
  private ctx: AudioContext | null = null;
  private nodes: AudioBufferSourceNode[] = [];
  private at = 0;
  /** Bumped on every play and stop: a fetch for an old play is dropped. */
  gen = 0;

  /** The browser has sound (a kiosk does; a test page without Web Audio does not). */
  static available(): boolean {
    return typeof globalThis.AudioContext === 'function';
  }

  begin(): number {
    this.stop();
    if (!this.ctx) {
      const Ctor = globalThis.AudioContext as unknown as AudioCtor;
      this.ctx = new Ctor();
    }
    void this.ctx.resume();
    this.at = this.ctx.currentTime + 0.05;
    return ++this.gen;
  }

  /** Queue one chunk after the last. Returns when it ends, in the context's seconds. */
  queue(pcm: Pcm): number {
    const ctx = this.ctx!;
    const frames = Math.floor(pcm.samples.length / pcm.channels);
    if (frames === 0) return this.at;
    const buf = ctx.createBuffer(pcm.channels, frames, pcm.rate);
    for (let c = 0; c < pcm.channels; c++) {
      const out = buf.getChannelData(c);
      for (let i = 0; i < frames; i++) out[i] = pcm.samples[i * pcm.channels + c] / 32768;
    }
    const src = ctx.createBufferSource();
    src.buffer = buf;
    src.connect(ctx.destination);
    src.start(this.at);
    this.nodes.push(src);
    this.at += frames / pcm.rate;
    return this.at;
  }

  /** Seconds of sound still queued. */
  ahead(): number {
    return this.ctx ? Math.max(0, this.at - this.ctx.currentTime) : 0;
  }

  stop(): void {
    this.gen++;
    for (const n of this.nodes) {
      try {
        n.stop();
      } catch {
        // not started yet, or ended
      }
      n.disconnect();
    }
    this.nodes = [];
  }

  close(): void {
    this.stop();
    void this.ctx?.close();
    this.ctx = null;
  }
}
