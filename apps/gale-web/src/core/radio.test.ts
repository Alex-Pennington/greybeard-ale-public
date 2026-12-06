// The calls appliance-core 80f5721 added, as gale-web makes them and the stub answers them:
// the radio side (scanner_status and the four orders, word_feed, heard_stations, station_health,
// captures_list), report_export, reply_draft, mark_all's ids, store_mode on every reply, and
// expect_store: stamped on every change sent through confirm/store.ts sentFor, refused by the core
// when the other store answers.
import { afterEach, describe, expect, it } from 'vitest';
import { makeApi, stamped } from './api';
import { clash, expectedStore, resetExpected, withExpected } from './expect';
import { StubCore, StubTransport } from './stub';
import { trainingOf } from './training';
import { inStore, sentFor, storeRefused } from '../confirm/store';
import type { CoreReply } from './types';
import { t } from '../sheet';

afterEach(() => resetExpected());

const fixed = 1_795_600_000;
function core(): StubCore {
  const c = new StubCore();
  c.radio.now = () => fixed;
  c.radio.practice();
  return c;
}
/** Every key at any depth. */
function keysOf(v: unknown, out: string[] = []): string[] {
  if (Array.isArray(v)) v.forEach((x) => keysOf(x, out));
  else if (v && typeof v === 'object') for (const [k, x] of Object.entries(v)) { out.push(k); keysOf(x, out); }
  return out;
}

describe('expect_store and store_mode (80f5721 docs/api.md, top)', () => {
  it('every stub reply names the store that answered it', () => {
    const c = core();
    expect(c.handle({ cmd: 'status' }).store_mode).toBe('real');
    expect(c.handle({ cmd: 'nonsense' }).store_mode).toBe('real');
    c.handle({ cmd: 'training', on: 'Y' });
    expect(c.handle({ cmd: 'status' }).store_mode).toBe('training');
    expect(c.handle({ cmd: 'training_status' }).store_mode).toBe('training');
  });
  it('a request for the other store is refused, and nothing is done', () => {
    const c = core();
    const r = c.handle({ cmd: 'mark', id: 'AAM493-7', state: 'processed', expect_store: 'training' });
    expect(r).toMatchObject({ ok: false, store_mismatch: true, expected: 'training', store_mode: 'real' });
    expect(c.inbox.find((m) => m.id === 'AAM493-7')!.processed).toBe(false);
    expect(c.handle({ cmd: 'mark', id: 'AAM493-7', state: 'processed', expect_store: 'real' }).ok).toBe(true);
    expect(c.handle({ cmd: 'status', expect_store: 'both' })).toMatchObject({ ok: false, error: 'expect_store is real or training' });
    // The training calls aren't held to it.
    expect(c.handle({ cmd: 'training_status', expect_store: 'training' }).ok).toBe(true);
  });
  it('trainingOf reads store_mode first, so a refusal (which has no training flag) still tells the store', () => {
    expect(trainingOf('mark', { ok: false, store_mismatch: true, store_mode: 'training' })).toBe(true);
    expect(trainingOf('mark', { ok: true, store_mode: 'real', training: true })).toBe(false);
    expect(trainingOf('mark', { ok: true, training: true })).toBe(true);
  });
  it('a change is stamped only inside sentFor; reads never are', async () => {
    expect(stamped({ cmd: 'mark', id: 'x' })).toEqual({ cmd: 'mark', id: 'x' });
    await withExpected(true, async () => {
      expect(expectedStore()).toBe('training');
      expect(stamped({ cmd: 'mark', id: 'x' })).toEqual({ cmd: 'mark', id: 'x', expect_store: 'training' });
      expect(stamped({ cmd: 'scanner_hold', window: 1 })).toMatchObject({ expect_store: 'training' });
      expect(stamped({ cmd: 'get', id: 'x', read: 'Y' })).toMatchObject({ expect_store: 'training' });
      expect(stamped({ cmd: 'get', id: 'x' })).toEqual({ cmd: 'get', id: 'x' });
      expect(stamped({ cmd: 'status' })).toEqual({ cmd: 'status' });
      expect(stamped({ cmd: 'training', on: 'N' })).toEqual({ cmd: 'training', on: 'N' });
    });
    expect(expectedStore()).toBeNull();
  });
  it('bbs_set is stamped like every change: the core 0fb6c5b takes the field off before bbs_set sees it (phoenix_nest_mars#3)', async () => {
    const c = core();
    // The stub, as 0fb6c5b: a stamped bbs_set for the store in force is made.
    expect(c.handle({ cmd: 'bbs_set', purge_days: 31, expect_store: 'real' })).toMatchObject({ ok: true, store_mode: 'real' });
    // For the other store it is refused and does nothing.
    expect(c.handle({ cmd: 'bbs_set', purge_days: 45, expect_store: 'training' })).toMatchObject({ ok: false, store_mismatch: true });
    expect(c.handle({ cmd: 'bbs_get' })).toMatchObject({ purge_days: 31 });
    // gale-web stamps it inside sentFor, as every other change.
    const api = makeApi(new StubTransport(c, 0));
    const r = await sentFor(false, () => api.bbs_set({ purge_days: 32 }));
    expect(r.ok, String(r.error)).toBe(true);
    expect(c.expected.filter((e) => e.cmd === 'bbs_set').at(-1)).toMatchObject({ expect_store: 'real' });
    expect(c.handle({ cmd: 'bbs_get' })).toMatchObject({ purge_days: 32 });
    await withExpected(true, async () => {
      expect(stamped({ cmd: 'bbs_set', routing: false })).toEqual({ cmd: 'bbs_set', routing: false, expect_store: 'training' });
      expect(stamped({ cmd: 'route_move', id: '1', dir: 'up' })).toMatchObject({ expect_store: 'training' });
    });
  });
  it('two stores expected at once: the change is refused before it is sent', async () => {
    const t = new StubTransport(core(), 0);
    const api = makeApi(t);
    let r: CoreReply | null = null;
    await withExpected(false, () => withExpected(true, async () => {
      r = await api.mark({ id: 'AAM493-7', state: 'processed' });
    }));
    expect(r).toMatchObject({ ok: false, error: clash(), delivery: 'not-sent' });
    expect(t.core.calls.filter((c) => c.cmd === 'mark')).toEqual([]);
  });
  it('sentFor sends the act with the store it was asked about; the core refuses it if the store moved', async () => {
    const c = core();
    const api = makeApi(new StubTransport(c, 0));
    const r = await sentFor(false, () => api.mark({ id: 'AAM493-7', state: 'processed' }));
    expect(r.ok).toBe(true);
    expect(c.expected).toEqual([{ at: c.calls.findIndex((x) => x.cmd === 'mark'), cmd: 'mark', expect_store: 'real' }]);
    // Another client turns training on between the check and the change: the core refuses it.
    c.handle({ cmd: 'training', on: 'Y' });
    const r2 = await sentFor(false, () => api.mark({ id: 'AAM494-2', state: 'processed' }));
    expect(r2).toMatchObject({ ok: false, store_mismatch: true });
    expect(storeRefused(r2)).toBe(t('store.refused-on', { store: t('store.own') }));
    expect(c.inbox.find((m) => m.id === 'AAM494-2')!.processed).toBe(false);
  });
  it('inStore says the store moved in words when the core refuses the change', async () => {
    const c = core();
    const api = makeApi(new StubTransport(c, 0));
    // The status read says real; the flip lands between it and the change.
    const r = await inStore(api, false, () => {
      c.handle({ cmd: 'training', on: 'Y' });
      return api.mark({ id: 'AAM493-7', state: 'processed' });
    });
    expect(r).toMatchObject({ ok: false, store: 'moved' });
    expect(String(r.error)).toContain(t('store.refused-on', { store: '' }).split(',')[0]);
  });
});

describe('the radio side in the stub (80f5721 src/station_view.cpp shapes)', () => {
  it('reports whole-signal scores separately from SINAD, including unknown', () => {
    const c = core();
    const feed = c.handle({ cmd: 'word_feed' });
    expect(feed).toMatchObject({ last_word: { sinad: 16, signal_sinad_score: 24, signal_sinad_valid: true } });
    expect(feed.transmissions).toEqual(expect.arrayContaining([expect.objectContaining({ caller: 'AAM493', signal_sinad_score: 31 })]));
    expect(c.handle({ cmd: 'heard_stations' }).stations).toEqual(expect.arrayContaining([
      expect.objectContaining({ address: 'AAM492', best_sinad: 16, best_signal_sinad_score: 27 }),
      expect.objectContaining({ address: 'AAM493', best_signal_sinad_score: 31 }),
    ]));
  });
  it('no reply carries a frequency key; channels are names', () => {
    const c = core();
    for (const cmd of ['scanner_status', 'word_feed', 'heard_stations', 'station_health', 'captures_list']) {
      const r = c.handle({ cmd });
      expect(r.ok, cmd).toBe(true);
      for (const k of keysOf(r)) expect(k.toLowerCase(), `${cmd}: ${k}`).not.toMatch(/hz|freq/);
    }
  });
  it('scanner_status: the view, the plan, the window and its channels by name; INCOMING for a call to us in the last minute', () => {
    const c = core();
    const r = c.handle({ cmd: 'scanner_status' });
    expect(r).toMatchObject({ ok: true, source: true, reachable: true, view: 'incoming', incoming: { caller: 'AAM492', channel: 'PRAC-A' } });
    // appliance-core 6397d05 (ask 38): channels by name, channel_labels, channel_count, with their
    // services; no world field (retired: the services worked are in services_list).
    expect(r.scanner).toMatchObject({ state: 'scan', plan: 'day', windows: 3, window: 1, channels: ['PRAC-A', 'PRAC-B'], channel_labels: ['PRAC-A', 'PRAC-B'], channel_count: 2, channel_services: ['mars', 'mars'], services: ['mars'], hold: null, order_pending: false });
    expect(r.scanner).not.toHaveProperty('world');
    expect(r.scanner).not.toHaveProperty('channel_worlds');
    expect(JSON.stringify(r)).not.toMatch(/khz/i);
    c.radio.txs = c.radio.txs.filter((x) => !x.called.includes('AAM491'));
    expect(c.handle({ cmd: 'scanner_status' }).view).toBe('scanning');
    c.radio.socket = false;
    expect(c.handle({ cmd: 'scanner_status' })).toMatchObject({ ok: true, source: false, view: 'no scanner', scanner: null });
  });
  it('the orders: the core refuses a bad window, seconds or channel before sending, and scanner_plan always; the scanner answers the rest', () => {
    const c = core();
    expect(c.handle({ cmd: 'scanner_hold', window: 0 }).ok).toBe(false);
    expect(c.handle({ cmd: 'scanner_hold', window: 1, seconds: 901 }).error).toMatch(/at most 900/);
    expect(c.handle({ cmd: 'scanner_record', channel: '', seconds: 10 }).error).toMatch(/by its name/);
    expect(c.handle({ cmd: 'scanner_plan', name: 'night' })).toMatchObject({ ok: false, error: 'the scan plan comes from the service tables' });
    expect(c.radio.orders).toEqual([]);
    expect(c.handle({ cmd: 'scanner_hold', window: 2, seconds: 300 })).toMatchObject({ ok: true, order: 'hold', window: 2, seconds: 300 });
    expect(c.handle({ cmd: 'scanner_status' }).scanner).toMatchObject({ state: 'held', hold: { window: 2, left_s: 300 } });
    expect(c.handle({ cmd: 'scanner_release' })).toMatchObject({ ok: true, order: 'release' });
    expect(c.handle({ cmd: 'scanner_record', channel: 'PRAC-D', seconds: 60 })).toMatchObject({ ok: true, order: 'record', window: 3 });
    expect(c.radio.orders).toEqual(['hold 2 300', 'release', 'record PRAC-D 60']);
  });
  it('in training the practice station has no scanner socket: no scanner, orders refused, the files the same', () => {
    const c = core();
    c.handle({ cmd: 'training', on: 'Y' });
    expect(c.handle({ cmd: 'scanner_status' })).toMatchObject({ view: 'no scanner', training: true });
    expect(c.handle({ cmd: 'scanner_release' })).toMatchObject({ ok: false, error: expect.stringMatching(/no scanner socket/) });
    expect((c.handle({ cmd: 'word_feed' }).transmissions as unknown[]).length).toBe(5);
    expect(c.radio.socket).toBe(true);
  });
  it('word_feed: newest first, the incoming call, limit and since', () => {
    const c = core();
    const r = c.handle({ cmd: 'word_feed', limit: 2 });
    const txs = r.transmissions as { caller: string; end: number }[];
    expect(txs.map((t) => t.caller)).toEqual(['AAM492', 'AAM492']);
    expect(txs[0].end).toBeGreaterThan(txs[1].end);
    expect(r.incoming).toMatchObject({ caller: 'AAM492', called: ['AAM491'] });
    expect((c.handle({ cmd: 'word_feed', since: fixed - 100 }).transmissions as unknown[]).length).toBe(1);
  });
  it('heard_stations: most recent first, favourites starred, a favourite not heard last with last_heard null', () => {
    const r = core().handle({ cmd: 'heard_stations' });
    const st = r.stations as { address: string; favourite: boolean; name: string; last_heard: number | null }[];
    expect(st.map((s) => s.address)).toEqual(['AAM492', 'AAM493', 'AAM494', 'AAM495', 'AAM499']);
    expect(st[0]).toMatchObject({ favourite: true, name: 'Net Control' });
    expect(st.at(-1)).toMatchObject({ address: 'AAM499', favourite: true, last_heard: null });
    expect(r.source).toBe('word log');
  });
  it('station_health and captures_list answer in the core\'s parts', () => {
    const c = core();
    const h = c.handle({ cmd: 'station_health' });
    expect(Object.keys(h)).toEqual(expect.arrayContaining(['clock', 'health', 'engine', 'scanner_log', 'radio', 'words_last_hour', 'scanner', 'sources']));
    const cl = c.handle({ cmd: 'captures_list', limit: 2 });
    expect(cl).toMatchObject({ ok: true, total: 4 }); // three RSP2 captures and one FT-897D recording (v0.2, ask 20)
    expect((cl.captures as unknown[]).length).toBe(2);
  });
  it('the real shapes: every captures_list row has an id; scanner_trim answers {trim_active, windows, channels}; rx_log has an opaque cursor and a name-free capture', () => {
    const c = core();
    c.radio.worked = new Set(['mars', 'amateur']);
    const rows = c.handle({ cmd: 'captures_list', limit: 10 }).captures as { id?: string }[];
    expect(rows.every((x) => typeof x.id === 'string')).toBe(true);
    const t = c.handle({ cmd: 'scanner_trim', on: 'Y' });
    expect(Object.keys(t)).toEqual(expect.arrayContaining(['ok', 'trim_active', 'windows', 'channels']));
    expect(Object.keys(t)).not.toContain('trim_channels');
    expect(t).toMatchObject({ ok: true, trim_active: true });
    expect(typeof t.windows).toBe('number');
    expect(typeof t.channels).toBe('number');
    const log = c.handle({ cmd: 'rx_log', limit: 2 });
    expect(typeof log.cursor).toBe('string');
    expect(Number.isNaN(Number(log.cursor))).toBe(true);
    expect(c.handle({ cmd: 'rx_log', since: log.cursor })).toMatchObject({ ok: true, lines: [] });
    expect(c.handle({ cmd: 'rx_log', since: '7' })).toMatchObject({ ok: false });
    const ref = (log.lines as { ref?: string }[]).find((l) => l.ref)?.ref ?? (c.handle({ cmd: 'rx_log', limit: 20 }).lines as { ref?: string }[]).find((l) => l.ref)!.ref;
    const burst = c.handle({ cmd: 'rx_log', ref });
    expect(Object.keys(burst.capture as object)).not.toContain('name');
    expect(burst.capture).toMatchObject({ id: expect.any(String) });
  });
  it('the store line: an unmounted store drive rides on every radio reply', () => {
    const c = core();
    c.radio.storeMounted = false;
    for (const cmd of ['scanner_status', 'word_feed', 'heard_stations', 'station_health', 'captures_list']) {
      expect(c.handle({ cmd }).store, cmd).toMatchObject({ mounted: false });
    }
  });
});

describe('report_export, reply_draft, mark_all ids, modem decodes and status (80f5721)', () => {
  it('report_export writes KIND-FROM-TO.txt, with report\'s own errors', () => {
    const c = core();
    expect(c.handle({ cmd: 'report_export', kind: 'station_log', from: '2026-11-01', to: '2026-11-25' }))
      .toMatchObject({ ok: true, kind: 'station_log', folder: 'export', file: 'station_log-2026-11-01-2026-11-25.txt' });
    expect(c.exported).toEqual(['station_log-2026-11-01-2026-11-25.txt']);
    expect(c.handle({ cmd: 'report_export', kind: 'nonsense' }).ok).toBe(false);
    expect(c.exported).toHaveLength(1);
  });
  it('reply_draft fills a reply and stores nothing', () => {
    const c = core();
    const before = c.outbox.length;
    const r = c.handle({ cmd: 'reply_draft', id: 'AAM494-2' });
    expect(r).toMatchObject({ ok: true, template: 'GENADMIN_SIMPLE', to: 'AAM494', to_station: 'AAM494', subject: 'SUPPLY REPORT', prec: 'P', in_reply_to: { id: 'AAM494-2' } });
    expect(r.values).toMatchObject({ to: 'AAM494', subj: 'SUPPLY REPORT', prec: 'P', routing: 'AAM494' });
    expect(c.outbox.length).toBe(before);
  });
  it('mark_all returns the ids it marked; a modem decode is not in pending', () => {
    const c = core();
    c.practiceDecodes();
    const p = c.handle({ cmd: 'pending' });
    expect((p.pending as { id: string }[]).map((x) => x.id)).not.toContain('DEC-0a1b2c3d4e5f');
    const r = c.handle({ cmd: 'mark_all', list: 'pending', state: 'processed' });
    expect(r).toMatchObject({ ok: true, marked: 3 });
    expect([...(r.ids as string[])].sort()).toEqual(['AAM493-7', 'AAM494-2', 'AAM495-11']);
  });
  it('a modem decode lists as unverified, from UNKNOWN; status counts it apart', () => {
    const c = core();
    c.practiceDecodes();
    const row = (c.handle({ cmd: 'list', dir: 'in' }).messages as Record<string, unknown>[])[0];
    expect(row).toMatchObject({ id: 'DEC-0a1b2c3d4e5f', unverified: true, core_state: 'unverified', from: 'UNKNOWN' });
    expect(c.handle({ cmd: 'status' })).toMatchObject({ unverified: 1, received: 3 });
  });
  it('status carries net, next_net and the acked, received and unacked counts', () => {
    const s = core().handle({ cmd: 'status' });
    for (const k of ['net', 'next_net', 'acked', 'received', 'unacked']) expect(s, k).toHaveProperty(k);
    expect(s.next_net).toMatchObject({ name: 'PRACTICE NET', state: 'upcoming' });
  });
});
