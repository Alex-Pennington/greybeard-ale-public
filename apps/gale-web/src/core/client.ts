// The WebSocket client for the core (spec section 5). The core serves the same JSON as
// its line API on 4100, one object per text frame. The client adds "rid" to each request
// and matches the reply by the echoed rid. A frame without rid is a push: none exist yet,
// so it is handed to onPush listeners and otherwise ignored.

import { scrub, scrubReply } from './secrets';
import { t } from '../sheet';
import type { CoreReply, CoreRequest, LinkState, Power, Transport } from './types';

export const CORE_WS_URL = 'ws://127.0.0.1:4101/ws';
/** gale-term waits 5 s on a call (MM_TIMEOUT_S): search, report and re-run read the whole store. */
export const REQUEST_TIMEOUT_MS = 5000;
/** Spec section 5: reconnect every 2 s while down. */
export const RECONNECT_MS = 2000;

export interface SocketLike {
  readyState: number;
  send(data: string): void;
  close(): void;
  onopen: ((ev: unknown) => void) | null;
  onclose: ((ev: unknown) => void) | null;
  onerror: ((ev: unknown) => void) | null;
  onmessage: ((ev: { data: unknown }) => void) | null;
}

export type SocketFactory = (url: string) => SocketLike;

const OPEN = 1;

/** The echoed rid, as a number or a string of digits; anything else is a push. */
export function ridOf(rid: unknown): number | null {
  if (typeof rid === 'number' && Number.isSafeInteger(rid) && rid > 0) return rid;
  if (typeof rid === 'string' && /^[1-9][0-9]{0,14}$/.test(rid)) return Number(rid);
  return null;
}

interface Pending {
  /** The request's cmd: the one call allowed a frequency is scrubbed by its own rule (secrets.ts). */
  cmd: string;
  resolve: (r: CoreReply) => void;
  timer: ReturnType<typeof setTimeout>;
}

export class WsTransport implements Transport {
  private sock: SocketLike | null = null;
  private nextRid = 1;
  private pending = new Map<number, Pending>();
  private listeners = new Set<(s: LinkState) => void>();
  private pushListeners = new Set<(frame: unknown) => void>();
  private retry: ReturnType<typeof setTimeout> | null = null;
  private closed = false;
  private _state: LinkState = 'connecting';

  constructor(
    private readonly url: string = CORE_WS_URL,
    private readonly factory: SocketFactory = (u) => new WebSocket(u) as unknown as SocketLike,
    private readonly reconnectMs: number = RECONNECT_MS,
  ) {
    this.connect();
  }

  // The core serves the UPS separately from its WebSocket status reply (docs/gale-power.md).
  async powerStatus(): Promise<Power | undefined> {
    try {
      const response = await fetch('/power/status.json', { cache: 'no-store', signal: AbortSignal.timeout(1800) });
      if (!response.ok) return undefined;
      const block = await response.json();
      return typeof block?.state === 'string' ? block : undefined;
    } catch {
      return undefined;
    }
  }

  get state(): LinkState {
    return this._state;
  }

  onState(listener: (s: LinkState) => void): () => void {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  }

  onPush(listener: (frame: unknown) => void): () => void {
    this.pushListeners.add(listener);
    return () => this.pushListeners.delete(listener);
  }

  request(req: CoreRequest, timeoutMs: number = REQUEST_TIMEOUT_MS): Promise<CoreReply> {
    if (!this.sock || this.sock.readyState !== OPEN || this._state !== 'up') {
      return Promise.resolve({ ok: false, error: t('core.down-not-connected'), delivery: 'not-sent' });
    }
    const rid = this.nextRid++;
    return new Promise<CoreReply>((resolve) => {
      const timer = setTimeout(() => {
        this.pending.delete(rid);
        resolve({ ok: false, error: t('core.no-reply-in', { s: Math.round(timeoutMs / 1000) }), delivery: 'unknown' });
      }, timeoutMs);
      this.pending.set(rid, { cmd: req.cmd, resolve, timer });
      try {
        this.sock!.send(JSON.stringify({ ...req, rid }));
      } catch {
        clearTimeout(timer);
        this.pending.delete(rid);
        resolve({ ok: false, error: t('core.down-send-failed'), delivery: 'not-sent' });
      }
    });
  }

  close(): void {
    this.closed = true;
    if (this.retry) clearTimeout(this.retry);
    this.sock?.close();
    this.failAll('closed');
  }

  private setState(s: LinkState): void {
    if (s === this._state) return;
    this._state = s;
    for (const l of this.listeners) l(s);
  }

  private connect(): void {
    if (this.closed) return;
    let sock: SocketLike;
    try {
      sock = this.factory(this.url);
    } catch {
      this.lost();
      return;
    }
    this.sock = sock;
    sock.onopen = () => this.setState('up');
    sock.onmessage = (ev) => this.frame(ev.data);
    sock.onerror = () => undefined; // onclose follows and does the work
    sock.onclose = () => {
      if (this.sock === sock) this.lost();
    };
  }

  private lost(): void {
    this.sock = null;
    this.failAll(t('core.down-connection-lost'));
    this.setState('down');
    if (!this.closed && !this.retry) {
      this.retry = setTimeout(() => {
        this.retry = null;
        this.connect();
      }, this.reconnectMs);
    }
  }

  private failAll(why: string): void {
    for (const [rid, p] of this.pending) {
      clearTimeout(p.timer);
      p.resolve({ ok: false, error: why, delivery: 'unknown' });
      this.pending.delete(rid);
    }
  }

  private frame(data: unknown): void {
    if (typeof data !== 'string') return;
    let obj: unknown;
    try {
      obj = JSON.parse(data);
    } catch {
      return;
    }
    if (!obj || typeof obj !== 'object') return;
    const rid = ridOf((obj as { rid?: unknown }).rid);
    if (rid === null) {
      for (const l of this.pushListeners) l(scrub(obj));
      return;
    }
    const p = this.pending.get(rid);
    if (!p) return; // late reply after its timeout: dropped
    clearTimeout(p.timer);
    this.pending.delete(rid);
    const reply = scrubReply(p.cmd, obj) as CoreReply & { rid?: number };
    delete reply.rid;
    delete reply.delivery; // the client's word, never the core's
    if (typeof reply.ok !== 'boolean') reply.ok = false;
    p.resolve(reply);
  }
}
