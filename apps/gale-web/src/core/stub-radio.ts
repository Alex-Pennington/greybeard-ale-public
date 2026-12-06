// The stub core's radio side (dev and tests only), in the shapes appliance-core 80f5721 answers
// (docs/api.md "The radio side: scanner, calls heard, health, recordings", src/station_view.cpp):
// scanner_status and the scanner orders, word_feed, heard_stations, station_health and
// captures_list. Every station is AAM49x and invented. Channels are practice plan labels
// (PRAC-A and the rest); no frequency, dial or channel number appears anywhere.

import type { CoreReply, CoreRequest } from './types';
import { serviceOfChannel, TABLES, tableOf, type StubTable } from './stub-tables';

/**
 * The scan plans are each practice table's (stub-services.json `practice.plans`): labels only,
 * made up. The scanner visits the windows of every service worked, in table order, each in its
 * current plan; a service's channels marked `auto` are the ones its trim rule (`auto_only`) keeps.
 */
/** The scanner's cycle_long: a full pass over the windows takes longer than this. */
export const CYCLE_LONG_S = 15;

const MAX_S = 900;
/** In every stub capture_audio reply: scripts/check-offline.mjs fails a build that holds it (review N11). */
export const STUB_AUDIO_MARK = 'gale-web stub capture_audio: practice tone';
const valid = (s: string) => /^[A-Za-z0-9._+-]{1,64}$/.test(s) && !s.startsWith('.');
const decimal = (v: unknown) => (typeof v === 'number' ? v : /^\d+(\.\d+)?$/.test(String(v ?? '')) ? Number(v) : NaN);

const LEGACY_RADIO = { radio: 'rsp2', why: '' };

export interface StubTx {
  start: number;
  end: number;
  channel: string;
  caller: string;
  called: string[];
  kind: 'sounding' | 'call' | 'call-partial' | 'call-end' | 'unknown';
  words: number;
  sinad: number;
  signal_sinad_score: number;
  gaps: number;
  amd: string[];
}

export class StubRadio {
  /** The time the radio side reads ages against; tests fix it. */
  now: () => number = () => Math.floor(Date.now() / 1000);
  /** false: no link-socket (the core says "no scanner" and refuses orders). */
  socket = true;
  /** false: the socket is set but the scanner isn't answering (the last reply stays, stale). */
  answering = true;
  /** Our own addresses (own_address.txt): a call to one is INCOMING. */
  own = ['AAM491'];
  /**
   * Each service's own calls, for a table that names an identity file (the core's docs/api.md,
   * "identity_get, identity_set"). Empty: with listen_only_without_call, listen only. Made up:
   * N0CALL is the placeholder call, never a real one. identity_set writes it.
   */
  calls: Record<string, string[]> = Object.fromEntries(TABLES.filter((t) => t.identity).map((t) => [t.service, [...(t.practice.calls ?? [])]]));
  /** A service's identity file could not be read or used (its own_error), by service. */
  ownError: Record<string, string> = {};
  /**
   * The services the operator works (the settings row `services`). The practice station starts
   * with its first table's alone (as the stub always started); SETTINGS turns the others on.
   */
  worked = new Set(TABLES.filter((t) => t.can_turn_on).slice(0, 1).map((t) => t.service));
  /** Each service's current scan plan: its first. */
  plans: Record<string, string> = Object.fromEntries(TABLES.map((t) => [t.service, Object.keys(t.practice.plans)[0] ?? '']));
  /** The favourites file (ADDRESS [name]). */
  favourites: Record<string, string> = { AAM492: 'Net Control', AAM499: 'Alternate NCS' };
  /** The word log is there. */
  words = true;
  /** The LQA database is there (else heard_stations builds from the word log). */
  lqa = false;
  /**
   * CAPTURES playback (the core ask; README "Captures playback"): true gives each recording an
   * opaque `id` and answers capture_audio with a practice tone. false is appliance-core 0fb6c5b:
   * no id, and capture_audio is "unknown cmd".
   */
  audio = true;
  /** A reply carries at most this many seconds, whatever max_s asks (the real core's frame cap: 46 s at 8 kHz). null: max_s alone. */
  audioCapS: number | null = null;
  /** The store drive (store-root): null is not set; false is set but not mounted. */
  storeMounted: boolean | null = null;
  window = 1;
  state: 'scan' | 'held' | 'recording' | 'wwv' | 'starting' | 'stopping' = 'scan';
  hold: { window: number; left_s: number; record_label?: string; record_channel?: number } | null = null;
  /** The 15 s trim (scanner_trim): a service with a trim rule cut to what its rule keeps. */
  trimActive = false;
  /** Seconds on each window (the practice plans' 2 s dwell). */
  dwellS = 2;
  orderPending = false;
  planPending = false;
  /** Orders the scanner was sent, as the line the core forwards (kHz never appear: labels only). */
  orders: string[] = [];
  /** The next order fails with this error, once (tests: a refusal from the scanner). */
  failNext: string | null = null;
  /** Ages, in seconds before now, of the practice transmissions. */
  txs: StubTx[] = [];
  /** The word log of each service that keeps its own (a table's `practice.log` own), by service. */
  serviceTxs: Record<string, StubTx[]> = {};
  /**
   * captures_list's rows (appliance-core 4477ef6): `source` is the radio's name in the controller's
   * table (null when two or more recordings folders exist: `sourceWhy` says why), `service` and
   * `stream` as the sidecar and the listing give them. undefined leaves a field off.
   */
  captures: { id: string; name: string; size: number; open: boolean; source?: string | null; service?: string | null; stream?: string | null; radio_stream?: string | null; start?: number; seconds?: number; trigger?: string; channel?: string; window?: number; clock?: string; lost_s?: number; modems: boolean; payloads: number }[] = [];
  /** captures_list's reply-level `source_why` when every row's source is null (two or more recordings folders). */
  sourceWhy: string | null = null;
  /** The folders captures_list read (`folders[]`, never a path). */
  folders: { kind: 'scanner' | 'radio'; service: string | null; source: string | null; fallback: boolean; there: boolean }[] = [];
  /**
   * The station controller's radio table as receivers_status serves it; the stub core sets it
   * (stub.ts), so station_health's `radio_table` is the same rows. null: no controller.
   */
  radioTable: (() => CoreReply) | null = null;
  /**
   * station_health's other new parts (appliance-core 4477ef6): the limits the stale marks go by,
   * the send queue folder, and the scan plan's labels. null leaves one off, as an older core does.
   */
  staleAfter: { clock_s: number; gps_s: number; health_s: number; engine_s: number; scanner_s: number } | null = { clock_s: 28800, gps_s: 10, health_s: 900, engine_s: 60, scanner_s: 120 };
  sendQueue: { available: boolean; why?: string } | null = { available: true };
  scanPlan: { available: boolean; labels?: number; why?: string } | null = { available: true, labels: 12 };
  /** false: the core says no scanner is fitted (station_health scanner {fitted: false, why}). */
  scannerFitted = true;
  /** false: the core says no clock source is fitted (station_health clock {fitted: false, why}). */
  clockFitted = true;
  /** false: no `radio_table` (a core before 4477ef6: the one-release `radio` row alone). */
  radioTableServed = true;
  /** Each service's own identity file's addresses are served in word_feed's own_addresses[] (4477ef6). false: not served. */
  ownAddressesServed = true;
  health = {
    wwvFixAge: 600 as number | null,
    gps: true,
    healthState: 'ok',
    problems: [] as string[],
    engineConnected: true,
    scanLog: true,
    /** The one-release `radio` row of a core before 4477ef6; a test that sets its own gets it as given, never the controller's rows. */
    radio: LEGACY_RADIO,
  };

  constructor() {
    this.practice();
  }

  /** The practice calls: a call to us 20 s ago, soundings and calls between AAM49x stations. */
  practice(): void {
    const t = this.now();
    const tx = (age: number, len: number, channel: string, caller: string, called: string[], kind: StubTx['kind'], sinad: number, amd: string[] = [], gaps = 0, score = 31): StubTx =>
      ({ start: t - age - len, end: t - age, channel, caller, called, kind, words: Math.max(3, Math.round(len * 2)), sinad, gaps, amd, signal_sinad_score: score });
    this.txs = [
      tx(3600 * 3, 3, 'PRAC-C', 'AAM495', [], 'sounding', 9.5),
      tx(3000, 4, 'PRAC-B', 'AAM494', ['AAM493'], 'call', 11.2, [], 2),
      tx(900, 3, 'PRAC-A', 'AAM493', [], 'sounding', 14.1),
      tx(600, 5, 'PRAC-A', 'AAM492', ['AAM494'], 'call', 15.3, ['PRACTICE NET AT 1900Z'], 0, 27),
      tx(20, 4, 'PRAC-A', 'AAM492', ['AAM491'], 'call', 16.0, [], 0, 24),
    ];
    // The logs of the services that keep their own: their tables' practice words (one older
    // than its reference_old_s, so the "old" mark shows).
    this.serviceTxs = Object.fromEntries(TABLES.filter((x) => x.practice.log === 'own').map((x) => [x.service,
      (x.practice.words ?? []).map((w) => tx(w.age, w.len, w.channel, w.caller, [...w.called], w.kind, w.sinad, [...w.amd]))]));
    this.captures = [
      { id: 'cap1', name: '20261125T182647Z_PRACTICE', size: 960044, open: false, source: 'rsp2', service: serviceOfChannel('PRAC-A') || null, stream: null, start: t - 25, seconds: 30, trigger: 'data', channel: 'PRAC-A', window: 1, clock: 'wwv', modems: true, payloads: 1 },
      { id: 'cap2', name: '20261125T170102Z_PRACTICE', size: 480044, open: false, source: 'rsp2', service: serviceOfChannel('PRAC-B') || null, stream: null, start: t - 5400, seconds: 15, trigger: 'net', channel: 'operator-PRAC-B', window: 1, clock: 'wwv', modems: false, payloads: 0 },
      { id: 'cap3', name: '20261125T183001Z_PRACTICE', size: 44, open: true, source: 'rsp2', service: serviceOfChannel('PRAC-A') || null, stream: null, modems: false, payloads: 0 },
      // gale-rx's FT-897D net recording (ask 20: rx897/captures/), the one the practice RX log's
      // content-wrong burst came from (stub-rx.ts).
      { id: 'cap4', name: '20261125T163000Z_PRACTICE', size: 1920044, open: false, source: 'ft897d', service: serviceOfChannel('PRAC-NET') || null, stream: 'ft897:PRAC-NET', radio_stream: 'ft897d:PRAC-NET', start: t - 7200, seconds: 120, trigger: 'net', channel: 'PRAC-NET', clock: 'wwv', modems: true, payloads: 1 },
    ];
    this.sourceWhy = null;
    this.folders = [
      { kind: 'scanner', service: null, source: 'rsp2', fallback: false, there: true },
      { kind: 'radio', service: serviceOfChannel('PRAC-NET') || null, source: 'ft897d', fallback: false, there: true },
    ];
  }

  /**
   * Two or more recordings folders (4477ef6): no row names its radio, and the reply says why
   * (the core's own words are not given in api.md: these are the stub's).
   */
  twoFolders(): void {
    this.sourceWhy = 'two or more recordings folders exist, so the radio that made a recording is not settled';
    for (const c of this.captures) c.source = null;
    this.folders = [...this.folders, { kind: 'radio', service: null, source: null, fallback: false, there: true }];
  }

  private store(): Record<string, unknown> {
    // With no store-root the core carries `store_why` and no `store` block; a `store` block always means a store is set.
    if (this.storeMounted === null) return { store_why: 'no store-root is set: the core does not check that a data store is mounted' };
    return { store: { root: '/srv/practice-store', mounted: this.storeMounted, ...(this.storeMounted ? {} : { why: 'the store drive is not mounted on /srv/practice-store' }) } };
  }

  /** The tables of the services worked, in table order. */
  workedTables(): StubTable[] {
    return TABLES.filter((t) => this.worked.has(t.service));
  }

  /** The windows the scanner visits now, each channel with its service. */
  windowsNow(): { label: string; service: string }[][] {
    return this.workedTables().flatMap((t) => (t.practice.plans[this.plans[t.service]] ?? [])
      .map((w) => w.filter((l) => !(this.trimActive && t.trim === 'auto_only') || t.practice.auto.includes(l)).map((label) => ({ label, service: t.service })))
      .filter((w) => w.length));
  }

  /** The scanner's plan word: each worked service's plan, joined. */
  planName(): string {
    return this.workedTables().map((t) => this.plans[t.service]).join('+');
  }

  private serviceFields(windows: { label: string; service: string }[][]): Record<string, unknown> {
    const here = windows[this.window - 1] ?? [];
    const trimmed = this.workedTables().filter((t) => t.trim === 'auto_only');
    const ofTrimmed = new Set(trimmed.map((t) => t.service));
    // What the scanner visits now of the services with a trim rule: a trim to make while one is not kept.
    const all = windows.flat().filter((c) => ofTrimmed.has(c.service)).map((c) => c.label);
    const keeps = trimmed.flatMap((t) => t.practice.auto);
    const cycle = windows.length * this.dwellS;
    const long = cycle > CYCLE_LONG_S;
    return {
      // The core's names (appliance-core 6397d05, ask 38): channels by name (a label, or W<w>C<n>
      // for none), channel_labels (null for none), channel_count; no khz anywhere. Each channel's
      // service (channel_services), and the services the scanner runs.
      channels: here.map((c, i) => c.label || `W${this.window}C${i + 1}`), channel_labels: here.map((c) => c.label || null),
      channel_count: here.length, channel_services: here.map((c) => c.service), services: this.workedTables().map((t) => t.service),
      cycle_s: cycle, cycle_long: long,
      trim_available: long && all.some((l) => !keeps.includes(l)), trim_channels: [...keeps], trim_active: this.trimActive,
    };
  }

  private scannerBlock(): Record<string, unknown> {
    const windows = this.windowsNow();
    return {
      state: this.state, plan: this.planName(), windows: windows.length, window: this.window,
      ...this.serviceFields(windows),
      visit: 12, visit_s: 3.5, visits: 340, stream_unix: this.now(), hold: this.hold ? { ...this.hold } : null,
      order_pending: this.orderPending, plan_pending: this.planPending, engine: 'remote', visit_remote: true, clock: 'wwv',
      clock_counter: true, wwv_blocks: 6, last_wwv_unix: this.now() - 600, plan_switches: 0, note: '',
    };
  }

  /** A channel's service, by the practice plans; '' for none. */
  serviceOf(label: string): string {
    return serviceOfChannel(label);
  }

  private incoming(within = 60): StubTx | null {
    const t = this.now();
    let inc: StubTx | null = null;
    for (const x of this.txs) {
      if (t - x.end > within || (x.kind !== 'call' && x.kind !== 'call-partial')) continue;
      if (x.called.some((c) => this.own.includes(c)) && (!inc || x.end > inc.end)) inc = x;
    }
    return inc;
  }

  /**
   * practice: the practice station answers (training on). It has no scanner socket of its own
   * (80f5721 src/training.cpp sets no link monitor), so scanner_status says "no scanner" and
   * orders are refused; the files (word log, health, captures) are the same ones.
   */
  handle(req: CoreRequest, practice = false): CoreReply | null {
    if (practice && this.socket) {
      this.socket = false;
      try {
        return this.handle(req, false);
      } finally {
        this.socket = true;
      }
    }
    const s = (k: string) => String(req[k] ?? '');
    switch (req.cmd) {
      case 'scanner_status': {
        if (!this.socket) return { ok: true, source: false, view: 'no scanner', why: 'no scanner socket is set (link-socket)', scanner: null, ...this.store() };
        const inc = this.words ? this.incoming() : null;
        const t = this.now();
        const view = inc ? 'incoming' : !this.answering ? 'no scanner' : this.state === 'held' ? 'hold' : this.state === 'scan' ? 'scanning' : this.state;
        return {
          ok: true, source: true, reachable: this.answering, polled_at: t, last_ok_at: this.answering ? t : t - 30,
          ...(this.answering ? {} : { error: 'connect: no such file', scanner_stale: true }),
          ...(inc ? { incoming: { caller: inc.caller, channel: inc.channel, service: this.serviceOf(inc.channel), world: this.serviceOf(inc.channel), end: inc.end } } : {}),
          scanner: this.scannerBlock(), view, ...this.store(),
        };
      }
      case 'scanner_hold':
      case 'scanner_release':
      case 'scanner_record':
        return this.order(req.cmd, s);
      // Retired (the core's docs/api.md, "scanner_plan retires"): the scan set is the tables' and
      // the services worked.
      case 'scanner_plan':
        return { ok: false, error: 'the scan plan comes from the service tables' };
      case 'scanner_trim':
        return this.trim(s('on'), s('service'));
      case 'word_feed': {
        // `service` (`world` for one release): that service's log; none: the station's own log,
        // each row with its service. A service with no table is refused, the reads included.
        const want = s('service') || s('world');
        const tbl = want ? tableOf(want) : undefined;
        if (want && !tbl) return { ok: false, error: `no table for service \`${want}\`` };
        const t = this.now();
        const limit = Math.min(500, Math.max(1, Number(req.limit ?? 50) || 50));
        const row = (x: StubTx, sv: string | null) => ({ ...x, called: [...x.called], amd: [...x.amd], open: t - x.end <= 5, service: sv, world: sv });
        if (tbl && tbl.practice.log === 'own') {
          return {
            ok: true, available: true, service: tbl.service, world: tbl.service, source: `${tbl.service} words-20261125.jsonl`, identity_file: tbl.identity ? true : null,
            transmissions: [...(this.serviceTxs[tbl.service] ?? [])].sort((a, b) => b.end - a.end).slice(0, limit).map((x) => row(x, tbl.service)),
            incoming: null, last_word: null, ...this.ownAddressesField(), ...this.store(),
          };
        }
        if (!this.words) return { ok: true, available: false, why: 'no word log at /var/lib/gale/local/words.jsonl', transmissions: [], incoming: null, last_word: null, ...this.store() };
        const since = Number(req.since ?? 0) || 0;
        const within = Math.min(3600, Math.max(1, Number(req.incoming_s ?? 60) || 60));
        const rows = [...this.txs].sort((a, b) => b.end - a.end).filter((x) => x.end >= since && (!tbl || this.serviceOf(x.channel) === tbl.service)).slice(0, limit);
        const inc = this.incoming(within);
        const last = [...this.txs].sort((a, b) => b.end - a.end)[0];
        const sv = (ch: string) => this.serviceOf(ch) || null;
        return {
          ok: true, available: true, source: 'words-20261125.jsonl', own_address_file: this.own.length > 0,
          service: tbl ? tbl.service : null, world: tbl ? tbl.service : null,
          transmissions: rows.map((x) => row(x, sv(x.channel))),
          incoming: inc ? { caller: inc.caller, called: [...inc.called], channel: inc.channel, service: sv(inc.channel), world: sv(inc.channel), end: inc.end } : null,
          last_word: last ? { unix: last.end, channel: last.channel, service: sv(last.channel), world: sv(last.channel), window: 1, sinad: last.sinad, signal_sinad_score: last.signal_sinad_score, signal_sinad_valid: last.signal_sinad_score !== 31, engine: 'remote' } : null,
          last_hour: { words: 42, gaps: 2, local: 0, partial: false },
          ...this.ownAddressesField(),
          ...this.store(),
        };
      }
      case 'heard_stations': {
        const limit = Math.min(1000, Math.max(1, Number(req.limit ?? 200) || 200));
        if (!this.lqa && !this.words) {
          return { ok: true, available: false, source: '', why: 'no LQA database and no word log at /var/lib/gale/local/words.jsonl', favourites_file: true, stations: this.unheard(new Set()), ...this.store() };
        }
        const t = this.now();
        const by = new Map<string, { address: string; last: number; channel: string; n24: number; n: number; chans: Set<string>; sinad: number; score: number | null }>();
        for (const x of this.txs) {
          if (!x.caller) continue;
          const r = by.get(x.caller) ?? { address: x.caller, last: 0, channel: '', n24: 0, n: 0, chans: new Set<string>(), sinad: -1, score: null };
          if (x.end >= r.last) {
            r.last = x.end;
            r.channel = x.channel;
          }
          r.n++;
          if (x.start > t - 86400) r.n24++;
          r.chans.add(x.channel);
          r.sinad = Math.max(r.sinad, x.sinad);
          if (x.signal_sinad_score !== 31) r.score = Math.max(r.score ?? 0, x.signal_sinad_score);
          by.set(x.caller, r);
        }
        const rows = [...by.values()].sort((a, b) => b.last - a.last).slice(0, limit);
        const heard = new Set(rows.map((r) => r.address));
        return {
          ok: true, available: true, source: this.lqa ? 'lqa' : 'word log', favourites_file: true,
          stations: [
            ...rows.map((r) => ({
              address: r.address, name: this.favourites[r.address] ?? '', favourite: r.address in this.favourites, last_heard: r.last,
              last_channel: r.channel, heard_24h: r.n24, heard: r.n, channels: r.chans.size, best_sinad: r.sinad, best_signal_sinad_score: r.score ?? 31, service: this.serviceOf(r.channel) || null,
            })),
            ...this.unheard(heard),
          ],
          ...this.store(),
        };
      }
      case 'station_health':
        return this.healthReply();
      case 'captures_list': {
        const limit = Math.min(200, Math.max(1, Number(req.limit ?? 20) || 20));
        const sorted = [...this.captures].sort((a, b) => (a.name < b.name ? 1 : -1));
        return {
          ok: true, available: true, total: sorted.length,
          captures: sorted.slice(0, limit).map(({ id, ...c }) => ({ radio_stream: null, ...c, ...(this.audio ? { id } : {}) })),
          ...(this.sourceWhy ? { source_why: this.sourceWhy } : {}),
          folders: this.folders.map((f) => ({ ...f })), ...this.store(),
        };
      }
      case 'capture_audio':
        return this.audio ? this.captureAudio(req) : { ok: false, error: 'unknown cmd capture_audio' };
      default:
        return null;
    }
  }

  /**
   * The core ask's capture_audio, as the stub answers it: a practice tone as long as the recording,
   * 16-bit little-endian PCM in base64, at most max_s seconds a reply. No name, path or header.
   */
  private captureAudio(req: CoreRequest): CoreReply {
    const c = this.captures.find((x) => x.id === String(req.id ?? ''));
    if (!c) return { ok: false, error: 'id: no recording with that id' };
    if (c.open) return { ok: false, error: 'that recording is still being written' };
    const rate = 8000;
    const total = Number(c.seconds ?? 0);
    const from = Math.max(0, Number(req.from_s ?? 0) || 0);
    const max = Math.min(60, this.audioCapS ?? 60, Math.max(1, Number(req.max_s ?? 30) || 30));
    const secs = Math.max(0, Math.min(max, total - from));
    const n = Math.round(secs * rate);
    let bin = '';
    for (let i = 0; i < n; i++) {
      const t = (from * rate + i) / rate;
      const v = Math.round(Math.sin(2 * Math.PI * 600 * t) * 6000) & 0xffff;
      bin += String.fromCharCode(v & 0xff, v >> 8);
    }
    return { ok: true, id: c.id, rate, channels: 1, from_s: from, seconds: secs, total_s: total, done: from + secs >= total, pcm: btoa(bin), stub: STUB_AUDIO_MARK };
  }

  /** word_feed's own_addresses[] (4477ef6): the station's own, then one per service whose table names an identity file. */
  private ownAddressesField(): Record<string, unknown> {
    if (!this.ownAddressesServed) return {};
    return {
      own_addresses: [
        { service: null, file: this.own.length > 0, addresses: [...this.own] },
        ...TABLES.filter((t) => t.identity).map((t) => ({ service: t.service, file: !this.ownError[t.service], addresses: [...(this.calls[t.service] ?? [])] })),
      ],
    };
  }

  private unheard(heard: Set<string>) {
    return Object.entries(this.favourites).filter(([a]) => !heard.has(a)).map(([address, name]) => ({
      address, name, favourite: true, last_heard: null, last_channel: '', heard_24h: 0, heard: 0, channels: 0, best_sinad: null, best_signal_sinad_score: 31,
    }));
  }

  private order(cmd: string, s: (k: string) => string): CoreReply {
    // The core's own refusals, before anything is sent (station_view.cpp handle).
    let line = '';
    if (cmd === 'scanner_release') line = 'release';
    if (cmd === 'scanner_hold') {
      const w = decimal(s('window'));
      if (!Number.isInteger(w) || w < 1) return { ok: false, error: 'window: the plan window to hold, a whole number from 1 (scanner_status windows)' };
      line = `hold ${w}`;
      if (s('seconds') !== '') {
        const sec = decimal(s('seconds'));
        if (!(sec > 0 && sec <= MAX_S)) return { ok: false, error: 'seconds: above 0 and at most 900 (every hold ends; without it, 600)' };
        line += ` ${s('seconds')}`;
      }
    }
    if (cmd === 'scanner_record') {
      const sec = decimal(s('seconds'));
      if (!(sec > 0 && sec <= MAX_S)) return { ok: false, error: 'seconds: above 0 and at most 900' };
      if (!s('channel')) return { ok: false, error: 'channel: the channel to record, by its name' };
      if (!valid(s('channel'))) return { ok: false, error: `channel: no channel named ${s('channel')}` };
      line = `record ${s('channel')} ${s('seconds')}`;
    }
    if (!this.socket) return { ok: false, error: 'no scanner socket is set (link-socket): orders have nowhere to go' };
    if (!this.answering) return { ok: false, error: "the scanner didn't answer: connect: no such file" };
    this.orders.push(line);
    if (this.failNext) {
      const error = this.failNext;
      this.failNext = null;
      return { ok: false, error };
    }
    // The scanner's own checks and reply (greybeard-ale control_socket.h, docs/gale-term.md Protocol).
    const windows = this.windowsNow().map((w) => w.map((c) => c.label));
    if (cmd === 'scanner_hold') {
      const w = Number(s('window'));
      if (w > windows.length) return { ok: false, error: `window ${w}: the plan has ${windows.length}` };
      const sec = s('seconds') ? Number(s('seconds')) : 600;
      this.hold = { window: w, left_s: sec };
      this.window = w;
      this.state = 'held';
      return { ok: true, order: 'hold', window: w, seconds: sec };
    }
    if (cmd === 'scanner_release') {
      this.hold = null;
      this.state = 'scan';
      return { ok: true, order: 'release' };
    }
    if (cmd === 'scanner_record') {
      const w = windows.findIndex((ch) => ch.includes(s('channel'))) + 1;
      if (w === 0) return { ok: false, error: `record: ${s('channel')} is not in plan ${this.planName()}` };
      this.hold = { window: w, left_s: Number(s('seconds')), record_label: s('channel'), record_channel: windows[w - 1].indexOf(s('channel')) + 1 };
      this.window = w;
      this.state = 'recording';
      return { ok: true, order: 'record', window: w, seconds: Number(s('seconds')) };
    }
    return { ok: false, error: `${cmd}: not an order` };
  }

  /**
   * scanner_trim {on}: the core forwards `trim on|off` to the scanner's control socket. Only the
   * channels of a service with a trim rule are trimmed; every other service's and net slots never.
   */
  private trim(on: string, service = ''): CoreReply {
    if (on !== 'Y' && on !== 'N') return { ok: false, error: 'on: Y to trim, N to scan every channel again' };
    if (!this.socket) return { ok: false, error: 'no scanner socket is set (link-socket): orders have nowhere to go' };
    if (!this.answering) return { ok: false, error: "the scanner didn't answer: connect: no such file" };
    if (!this.workedTables().some((t) => t.trim)) return { ok: false, error: 'trim: no service worked has a trim rule' };
    // `service`, else the one service worked with a trim rule (the core's docs/api.md, "The scanner through the station controller").
    if (service) {
      const t = tableOf(service);
      if (!t) return { ok: false, error: `no table for service \`${service}\`` };
      if (!t.trim || !this.worked.has(t.service)) return { ok: false, error: `trim: the ${service} service has no trim rule worked here` };
    } else if (this.workedTables().filter((t) => t.trim).length !== 1) return { ok: false, error: 'service: name the service to trim' };
    this.orders.push(on === 'Y' ? 'trim on' : 'trim off');
    if (this.failNext) {
      const error = this.failNext;
      this.failNext = null;
      return { ok: false, error };
    }
    this.trimActive = on === 'Y';
    this.window = 1;
    // The scanner's own reply, as the core passes it on: the windows it visits now and how many channels.
    return { ok: true, trim_active: this.trimActive, windows: this.windowsNow().length, channels: this.windowsNow().reduce((n, w) => n + w.length, 0) };
  }

  /**
   * `radio_table` (4477ef6): one row per row of the controller's radio table, as receivers_status gives
   * `radios` and its status fields; `radio` (one release) is made from the same rows: their names,
   * comma-separated, and one clause per radio.
   */
  private radioFields(h: StubRadio['health'], t: number): Record<string, unknown> {
    const rs = h.radio === LEGACY_RADIO ? this.radioTable?.() : undefined;
    if (!rs?.ok || !Array.isArray(rs.radios)) return { radio: { available: true, radio: h.radio.radio, why: h.radio.why } };
    const rows = rs.radios as Record<string, unknown>[];
    const { radios, status_at, status_age_s, status_ok, radios_why } = rs as Record<string, unknown>;
    const table = this.radioTableServed ? { radio_table: { radios, status_at, status_age_s, status_ok, ...(radios_why ? { radios_why } : {}) } } : {};
    const radio = rows.length
      ? { available: true, radio: rows.map((r) => String(r.radio)).join(', '), why: rows.map((r) => `${String(r.radio)}: ${String(r.role)}, ${String(r.state ?? 'no state')}${r.channel ? `, ${String(r.channel)}` : ''}`).join('; '), t: status_at ?? t }
      : { available: false, radio: '', why: String(radios_why ?? 'the station controller has not reported a radio') };
    return { ...table, radio };
  }

  /**
   * The second station profile (a radio head): only the recordings of the radio that records, no
   * scanner folder, no clock or scanner log. The core reports each missing part as `fitted: false`.
   */
  head(): void {
    // The unit's recorder still heads its streams `ft897`; the core names its radio and gives `radio_stream` under it (core 23c80d4).
    this.captures = this.captures.filter((c) => c.source === 'ft897d').map((c) => ({ ...c, source: 'draws857', stream: 'ft897:PRAC-NET', radio_stream: 'draws857:PRAC-NET' }));
    this.folders = [{ kind: 'radio', service: serviceOfChannel('PRAC-NET') || null, source: 'draws857', fallback: false, there: true }];
    this.socket = false;
    this.scannerFitted = false;
    this.clockFitted = false;
    this.health.wwvFixAge = null;
    this.health.gps = false;
    this.health.scanLog = false;
    this.health.engineConnected = false;
  }

  private healthReply(): CoreReply {
    const h = this.health;
    const t = this.now();
    const wwvOk = h.wwvFixAge !== null;
    return {
      ok: true,
      clock: this.clockFitted ? {
        set_by: wwvOk ? 'wwv' : h.gps ? 'gps' : 'none', fitted: true,
        wwv: wwvOk
          ? { fitted: true, fix: true, fixed_at: t - h.wwvFixAge!, age_s: h.wwvFixAge, stale: h.wwvFixAge! > 8 * 3600, offset_ms: 1.2, sigma_ms: 0.4, tcxo_ppm: 0.31, sync_running: false, last_fix: { t: t - h.wwvFixAge!, block: 6, count_err_ms: 0.12, count_hours: 2.5 } }
          : { fitted: true, fix: false, why: 'no clock.json', sync_running: false, last_fix: null },
        gps: h.gps
          ? { fitted: true, available: true, fresh: true, age_s: 1, fix: true, sats: 9, source: 'pps', host_minus_utc_ms: 0.021, uncertainty_ms: 0.001, pps_age_s: 0.4, device_connected: true }
          : { fitted: true, available: false, why: 'no gps status file' },
      } : { set_by: 'none', fitted: false, why: 'no clock source is fitted: no scanner hears WWV and no GPS is read', wwv: { fitted: false, why: 'no WWV receiver is fitted: no scanner hears WWV', fix: false, sync_running: false, last_fix: null }, gps: { fitted: false, why: 'no GPS is read: no GPS status file', available: false } },
      health: { available: true, state: h.healthState, age_s: 120, stale: false, problems: [...h.problems] },
      engine: { available: true, age_s: 2, stale: false, connected: h.engineConnected, last_frame_age_s: 1, overloads_total: 3, gap_visits: 1, local_visits: 0 },
      scanner_log: h.scanLog
        ? { available: true, state: 'running', age_s: 4, since: '2026-11-25 06:00:00', stopped: false, link: 'up', last_visit: 'engine', overloads: 3, restarts: 0 }
        : { available: false, why: 'no scanner log' },
      ...this.radioFields(h, t),
      ...(this.staleAfter ? { stale_after: { ...this.staleAfter } } : {}),
      ...(this.sendQueue ? { send_queue: { ...this.sendQueue } } : {}),
      ...(this.scanPlan ? { scan_plan: { ...this.scanPlan } } : {}),
      words_last_hour: { available: this.words, words: 42, gaps: 2, local: 0, partial: false },
      scanner: !this.scannerFitted ? { reachable: false, fitted: false, why: "no scanner is fitted: the station controller's radio table has no receiver that scans" } : this.socket ? { reachable: this.answering, state: this.state, engine: 'remote', clock: 'wwv', ...(this.answering ? {} : { why: 'connect: no such file' }) } : null,
      sources: { wwv_dir: 'wwv', gps: 'gps/status.json', health: 'health.json', engine_status: 'engine_status.json', scan_log: 'ale-scan.log', words: 'words', radio: this.radioTable ? "the station controller's status" : 'radio.json', send_queue: 'outbox', scan_plan: 'plans/scan.txt' },
      ...this.store(),
    };
  }
}
