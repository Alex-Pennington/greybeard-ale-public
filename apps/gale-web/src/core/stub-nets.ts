// The stub core's nets (the core's docs/api.md, "Nets"; api/core-api.json NetSummary, NetDetail,
// NetCheckIn): net_list, net_open, net_checkin, net_checkout, net_close, net_status and net_callup,
// in the shapes the pinned core answers (tests/fixtures/core-fdf8b9b4db77/net.jsonl). Practice
// values only: nothing here keys or sends.
//
// net_open, net_status and net_close answer `net` as a one-element list of the net's row, as the
// core does. The call-up's message is answered and not queued: the stub's outbox does not hold it.

import type { CoreReply } from './types';

export interface NetCheckIn {
  station: string;
  at: number;
  out_at: number;
  via: string;
  traffic: number;
  remark: string;
  in_roster: boolean;
}

interface NetRecord {
  id: string;
  name: string;
  ncs: string;
  exercise: boolean;
  open: boolean;
  opened_at: number;
  closed_at: number;
  channel: string;
  sitting_end: number;
  service: string | null;
  world: string | null;
  roster: string[];
  note: string;
  checkins: NetCheckIn[];
}

/** What the stub core lends its nets: its clock, its call, the open net's fields, and the service a channel is in. */
export interface NetsHost {
  now(): number;
  station(): string;
  /** The open net the stub's status names (StubCore.net), and its channel and sitting's end. */
  openNet(): { id: string; channel: string; sitting_end: number };
  setOpenNet(id: string, channel: string): void;
  serviceOf(channel: string): string | null;
}

const words = (v: unknown): string[] => String(v ?? '').split(/[,\s]+/).map((x) => x.trim().toUpperCase()).filter(Boolean);

export class StubNets {
  private nets: NetRecord[] = [];
  private seq = 0;
  private callups = 0;

  constructor(private h: NetsHost) {}

  /** The net named, or the open net the stub's status names (a test may set StubCore.net alone). */
  private find(id: string): NetRecord | null {
    const n = this.nets.find((x) => x.id === id);
    if (n) return n;
    const o = this.h.openNet();
    if (!id || id !== o.id) return null;
    const svc = this.h.serviceOf(o.channel);
    const r: NetRecord = {
      id: o.id, name: 'PRACTICE NET', ncs: this.h.station(), exercise: false, open: true, opened_at: this.h.now(), closed_at: 0,
      channel: o.channel, sitting_end: o.sitting_end, service: svc, world: svc, roster: [], note: '', checkins: [],
    };
    this.nets.push(r);
    return r;
  }

  private checkedIn(n: NetRecord): NetCheckIn[] {
    return n.checkins.filter((c) => c.out_at === 0 || !n.open);
  }

  private summary(n: NetRecord): Record<string, unknown> {
    const o = this.h.openNet();
    const sittingEnd = n.id === o.id ? o.sitting_end : n.sitting_end;
    const inNow = new Set(this.checkedIn(n).map((c) => c.station));
    return {
      id: n.id, name: n.name, ncs: n.ncs, exercise: n.exercise, open: n.open, opened_at: n.opened_at, closed_at: n.closed_at,
      checked_in: n.checkins.length, channel: n.channel, sitting_end: sittingEnd, service: n.service, world: n.world,
      roster: [...n.roster], missing: n.roster.filter((x) => !inNow.has(x)),
    };
  }

  private detail(n: NetRecord): Record<string, unknown> {
    return { ...this.summary(n), note: n.note, checkins: n.checkins.map((c) => ({ ...c })) };
  }

  handle(cmd: string, req: Record<string, unknown>): CoreReply | null {
    const s = (k: string) => String(req[k] ?? '').trim();
    switch (cmd) {
      case 'net_list': {
        const limit = Number(req.limit ?? 20) || 20;
        return { ok: true, nets: [...this.nets].reverse().slice(0, limit).map((n) => this.summary(n)) };
      }
      case 'net_open': {
        if (!s('name')) return { ok: false, error: 'give the net a name (name)' };
        if (this.nets.some((n) => n.open)) return { ok: false, error: 'a net is already open: close it first' };
        const channel = s('channel');
        const svc = channel ? this.h.serviceOf(channel) : null;
        const n: NetRecord = {
          id: `NET-${++this.seq}`, name: s('name').toUpperCase(), ncs: (s('ncs') || this.h.station()).toUpperCase(),
          exercise: req.exercise === true || req.exercise === 'true', open: true, opened_at: this.h.now(), closed_at: 0,
          channel, sitting_end: 0, service: svc, world: svc, roster: words(req.roster), note: s('note'), checkins: [],
        };
        this.nets.push(n);
        this.h.setOpenNet(n.id, channel);
        return { ok: true, id: n.id, net: [this.summary(n)] };
      }
      case 'net_status': {
        const n = this.find(s('net'));
        return n ? { ok: true, net: [this.detail(n)] } : { ok: false, error: 'no such net' };
      }
      case 'net_checkin': case 'net_checkout': {
        const n = this.find(s('net'));
        if (!n) return { ok: false, error: 'no such net' };
        if (!n.open) return { ok: false, error: 'that net is closed' };
        const st = s('station').toUpperCase();
        if (!st) return { ok: false, error: 'give the station (station)' };
        const c = n.checkins.find((x) => x.station === st && x.out_at === 0);
        if (cmd === 'net_checkout') {
          if (!c) return { ok: false, error: `${st} is not checked in` };
          c.out_at = this.h.now();
          return { ok: true };
        }
        if (c) return { ok: false, error: `${st} is already checked in` };
        n.checkins.push({ station: st, at: this.h.now(), out_at: 0, via: 'manual', traffic: Number(req.traffic ?? 0) || 0,
          remark: s('remark'), in_roster: n.roster.includes(st) });
        return { ok: true };
      }
      case 'net_close': {
        const n = this.find(s('net'));
        if (!n) return { ok: false, error: 'no such net' };
        if (!n.open) return { ok: false, error: 'that net is closed' };
        const now = this.h.now();
        for (const c of n.checkins) if (c.out_at === 0) c.out_at = now;
        n.open = false;
        n.closed_at = now;
        if (this.h.openNet().id === n.id) this.h.setOpenNet('', '');
        return { ok: true, net: [this.detail(n)] };
      }
      case 'net_callup': {
        const n = this.find(s('net')) ?? this.nets.find((x) => x.open) ?? null;
        if (!n) return { ok: false, error: 'no open net to call up' };
        const designator = s('channel');
        if (designator && !/^[A-Z]{3}$/.test(designator)) return { ok: false, error: 'format line 1: channel must be 3 letters' };
        const missing = this.summary(n).missing as string[];
        const called = s('who') === 'missing' ? missing : n.roster;
        const nr = String(++this.callups).padStart(3, '0');
        const ncs = this.h.station();
        const message = [`VZCZC${designator}${nr}`, `${called.join(' ') || 'ALL'} DE ${ncs} NR ${nr}`, 'BT',
          `NET ${n.name} IS OPEN. NET CONTROL IS ${n.ncs}.`, ...(missing.length ? [`NOT YET CHECKED IN: ${missing.join(' ')}`] : []),
          'CHECK IN WITH NET CONTROL.', 'BT', 'NNNN'].join('\r\r\n');
        return { ok: true, id: `${ncs}-${this.callups}`, net: n.id, to_station: 'ALL', called, message };
      }
      default:
        return null;
    }
  }
}
