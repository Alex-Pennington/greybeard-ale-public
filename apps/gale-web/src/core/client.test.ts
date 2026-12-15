import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ridOf, WsTransport, type SocketLike } from './client';

class FakeSocket implements SocketLike {
  readyState = 0;
  sent: string[] = [];
  onopen: ((ev: unknown) => void) | null = null;
  onclose: ((ev: unknown) => void) | null = null;
  onerror: ((ev: unknown) => void) | null = null;
  onmessage: ((ev: { data: unknown }) => void) | null = null;
  constructor(readonly url: string) {}
  send(d: string) { this.sent.push(d); }
  close() { this.readyState = 3; this.onclose?.({}); }
  open() { this.readyState = 1; this.onopen?.({}); }
  reply(obj: unknown) { this.onmessage?.({ data: JSON.stringify(obj) }); }
}

let sockets: FakeSocket[] = [];
const factory = (u: string) => {
  const s = new FakeSocket(u);
  sockets.push(s);
  return s;
};

beforeEach(() => {
  sockets = [];
  vi.useFakeTimers();
});
afterEach(() => vi.useRealTimers());

describe('WsTransport', () => {
  it('connects to ws://127.0.0.1:4101/ws by default and adds a rid per request', async () => {
    const t = new WsTransport(undefined, factory);
    expect(sockets[0].url).toBe('ws://127.0.0.1:4101/ws');
    sockets[0].open();
    const p1 = t.request({ cmd: 'status' });
    const p2 = t.request({ cmd: 'list', dir: 'in' });
    const [a, b] = sockets[0].sent.map((s) => JSON.parse(s));
    expect(a).toEqual({ cmd: 'status', rid: 1 });
    expect(b).toEqual({ cmd: 'list', dir: 'in', rid: 2 });
    sockets[0].reply({ ok: true, rid: 2, messages: [] });
    sockets[0].reply({ ok: true, rid: 1, station: 'AAM491' });
    expect(await p1).toEqual({ ok: true, station: 'AAM491' });
    expect(await p2).toEqual({ ok: true, messages: [] });
  });

  it('reads the core UPS endpoint even while the socket is connecting', async () => {
    const t = new WsTransport(undefined, factory);
    const power = { state: 'on-battery', charge_pct: 84 };
    const read = vi.fn().mockResolvedValueOnce({ ok: true, json: async () => power })
      .mockResolvedValueOnce({ ok: false }).mockRejectedValueOnce(new Error('offline'));
    vi.stubGlobal('fetch', read);
    try {
      expect(await t.powerStatus()).toEqual(power);
      expect(read).toHaveBeenCalledWith('/power/status.json', expect.objectContaining({ cache: 'no-store' }));
      expect(await t.powerStatus()).toBeUndefined();
      expect(await t.powerStatus()).toBeUndefined();
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it('treats a frame without rid as a push, never as a reply', async () => {
    const t = new WsTransport(undefined, factory);
    sockets[0].open();
    const pushes: unknown[] = [];
    t.onPush((f) => pushes.push(f));
    const p = t.request({ cmd: 'status' });
    sockets[0].reply({ ok: true, note: 'push' });
    sockets[0].reply({ ok: true, rid: 1 });
    expect(await p).toEqual({ ok: true });
    expect(pushes).toEqual([{ ok: true, note: 'push' }]);
  });

  it('removes hidden keys (frequency, passphrase, secret) from every reply', async () => {
    const t = new WsTransport(undefined, factory);
    sockets[0].open();
    const p = t.request({ cmd: 'get', id: 'AAM492-1' });
    sockets[0].reply({ ok: true, rid: 1, frequencies: ['x'], need_frequency: true, nested: [{ passphrase: 'x', keep: 1 }], secret_key: 'x' });
    expect(await p).toEqual({ ok: true, nested: [{ keep: 1 }] });
  });

  it('times out a request after 5 s and drops the late reply', async () => {
    const t = new WsTransport(undefined, factory);
    sockets[0].open();
    const p = t.request({ cmd: 'search' });
    vi.advanceTimersByTime(5000);
    const r = await p;
    expect(r.ok).toBe(false);
    expect(String(r.error)).toMatch(/no reply/);
    sockets[0].reply({ ok: true, rid: 1 }); // late: ignored, no throw
  });

  it('goes down on close, fails pending requests, refuses new ones and reconnects every 2 s', async () => {
    const t = new WsTransport(undefined, factory);
    const states: string[] = [];
    t.onState((s) => states.push(s));
    sockets[0].open();
    const p = t.request({ cmd: 'status' });
    sockets[0].close();
    expect((await p).ok).toBe(false);
    expect(t.state).toBe('down');
    expect((await t.request({ cmd: 'status' })).error).toMatch(/core down/);
    vi.advanceTimersByTime(1999);
    expect(sockets.length).toBe(1);
    vi.advanceTimersByTime(1);
    expect(sockets.length).toBe(2);
    sockets[1].close();
    vi.advanceTimersByTime(2000);
    expect(sockets.length).toBe(3);
    sockets[2].open();
    expect(t.state).toBe('up');
    expect(states).toEqual(['up', 'down', 'up']);
    t.close();
  });
});

describe('rid matching (N4, M20)', () => {
  it('takes rid echoed as a number or a string of digits', async () => {
    const t = new WsTransport(undefined, factory);
    sockets[0].open();
    const p1 = t.request({ cmd: 'status' });
    const p2 = t.request({ cmd: 'status' });
    sockets[0].reply({ ok: true, rid: '2', n: 2 });
    sockets[0].reply({ ok: true, rid: 1, n: 1 });
    expect(await p1).toEqual({ ok: true, n: 1 });
    expect(await p2).toEqual({ ok: true, n: 2 });
  });
  it('anything else is a push, never a reply', () => {
    for (const rid of ['02', '2.0', ' 2', '2a', -1, 0, 1.5, null, true, '']) expect(ridOf(rid), String(rid)).toBeNull();
  });
  it('a late reply is never taken for another request', async () => {
    const t = new WsTransport(undefined, factory);
    sockets[0].open();
    const p1 = t.request({ cmd: 'search' }, 100);
    vi.advanceTimersByTime(100);
    expect((await p1).delivery).toBe('unknown');
    const p2 = t.request({ cmd: 'status' });
    let settled = false;
    void p2.then(() => { settled = true; });
    sockets[0].reply({ ok: true, rid: 1, late: true });
    sockets[0].reply({ ok: true, rid: '1', late: true });
    await Promise.resolve();
    expect(settled).toBe(false);
    sockets[0].reply({ ok: true, rid: 2, mine: true });
    expect(await p2).toEqual({ ok: true, mine: true });
  });
  it('marks why a reply is missing: never sent, or unknown', async () => {
    const t = new WsTransport(undefined, factory);
    expect((await t.request({ cmd: 'status' })).delivery).toBe('not-sent');
    sockets[0].open();
    const p = t.request({ cmd: 'compose_send' });
    sockets[0].close();
    expect((await p).delivery).toBe('unknown');
  });
  it('a core reply cannot claim a delivery of its own', async () => {
    const t = new WsTransport(undefined, factory);
    sockets[0].open();
    const p = t.request({ cmd: 'status' });
    sockets[0].reply({ ok: false, rid: 1, error: 'x', delivery: 'not-sent' });
    expect((await p).delivery).toBeUndefined();
  });
});

describe('a call that waits on the station controller (core dbbece9, docs/api.md "rid")', () => {
  it('step_confirm carries a rid and waits its own time; steps sent after it is answered first, each matched by rid', async () => {
    const t = new WsTransport('ws://x/ws', factory, 2000);
    sockets[0].open();
    const key = t.request({ cmd: 'step_confirm', prepare_id: 'SP-1', answer: 'y', confirm: 'Y' }, 160_000);
    const poll = t.request({ cmd: 'steps' }, 5_000);
    const [a, b] = sockets[0].sent.map((x) => JSON.parse(x));
    expect(a).toMatchObject({ cmd: 'step_confirm', rid: 1 });
    expect(b).toEqual({ cmd: 'steps', rid: 2 });
    // The core answers the poll while the key runs, on its own thread for the key.
    sockets[0].reply({ rid: 2, ok: true, steps: { ok: true, held: { step: 'bench', state: 'ordered' } } });
    expect(await poll).toMatchObject({ ok: true, steps: { held: { state: 'ordered' } } });
    // Past the poll's 5 s, the key's 160 s still stands.
    vi.advanceTimersByTime(60_000);
    let done = false;
    void key.then(() => { done = true; });
    await Promise.resolve();
    expect(done).toBe(false);
    sockets[0].reply({ rid: 1, ok: true, step: 'bench', keyed: true, keyed_s: 5.4, unkey: 'sent' });
    expect(await key).toMatchObject({ ok: true, step: 'bench', keyed: true });
    for (const cmd of ['key_confirm', 'step_prepare']) {
      void t.request({ cmd }, 45_000);
      expect(JSON.parse(sockets[0].sent.at(-1)!)).toMatchObject({ cmd, rid: expect.any(Number) });
    }
  });
});
