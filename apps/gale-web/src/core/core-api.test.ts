// gale-web against the core's contract (src/core/core-api.json, a copy of appliance-core's
// api/core-api.json). T0: nothing here needs a core, a browser or a station.
//  - the generated types are not stale (scripts/core-api.mjs check);
//  - every call gale-web may make is a command the core answers (also a tsc error: api.ts);
//  - the read lists in calls.ts are the contract's, not a second copy;
//  - the stub's replies have the core's shape, for every reply the contract declares. A stub
//    field the core does not send is the drift that failed T3 run 5 (get's reception).
import { execFileSync } from 'node:child_process';
import { describe, expect, it } from 'vitest';
import { CORE_CALLS } from './api';
import { READ_ONLY, READ_ONLY_UNLESS } from './calls';
import { CONTRACT, CONTRACT_COMMANDS } from './core-api.gen';
import { conform, DECLARED_REPLIES } from './contract';
import { StubCore } from './stub';

describe('the core contract', () => {
  it('core-api.gen.ts is generated from core-api.json as it stands', () => {
    execFileSync(process.execPath, ['scripts/core-api.mjs', 'check'], { cwd: process.cwd(), stdio: 'pipe', env: { ...process.env, GALE_CORE_DIR: '' } });
  });

  it('every call gale-web may make is one the core answers', () => {
    const known = new Set<string>(CONTRACT_COMMANDS);
    expect(CORE_CALLS.filter((c) => !known.has(c))).toEqual([]);
  });

  it("calls.ts reads are the contract's reads, and its read-unless fields are the contract's change_when", () => {
    const reads = CORE_CALLS.filter((c) => CONTRACT[c].class === 'read' && !CONTRACT[c].change_when);
    expect(CORE_CALLS.filter((c) => (READ_ONLY as readonly string[]).includes(c)).sort()).toEqual([...reads].sort());
    const unless = Object.fromEntries(CORE_CALLS.filter((c) => CONTRACT[c].change_when).map((c) => [c, CONTRACT[c].change_when!.join(',')]));
    expect(READ_ONLY_UNLESS).toEqual(unless);
  });

  it('accepts status with or without usage and checks the per-source counts', () => {
    const status = new StubCore().handle({ cmd: 'status' });
    const source = { source: 'station', active: true, used: 2 };
    const usage = { used: 2, covers: ['station'], sources: [source] };
    expect(conform('status', status)).toEqual([]);
    expect(conform('status', { ...status, usage })).toEqual([]);
    expect(conform('status', { ...status, usage: { ...usage, sources: [{ ...source, used: '2' }] } }))
      .toContain('status.usage.sources[0].used: not a number');
    expect(conform('status', { ...status, cap: { room: 1 } }))
      .toContain('status.cap: a field the contract does not declare');
  });

  it('the checker refuses run 5: reception inside messages[0]', () => {
    const m = { id: 'X-1', direction: 'in', from: 'A', to: 'B', prec: 'R', precedence: 'ROUTINE', state: 'received', attempts: 0, sends: 0,
      service: 's', world: 's', created_at: 1, updated_at: 1, body: '', receipt_for: '' };
    expect(conform('get', { ok: true, store_mode: 'real', messages: [{ ...m, reception: { report: 'none' } }] })).toContain(
      'get.messages[0].reception: a field the contract does not declare');
    expect(conform('get', { ok: true, store_mode: 'real', messages: [m], reception: { report: 'none' } })).toEqual([]);
  });

  it("takes a capture's reception with no service: null, as the core writes it (choice 6, 2026-12-09)", () => {
    const m = { id: 'DEC-1', direction: 'in', from: 'UNKNOWN', to: 'UNKNOWN', prec: 'R', precedence: 'ROUTINE', state: 'unverified',
      attempts: 0, sends: 0, service: '', world: '', created_at: 1, updated_at: 1, body: '', receipt_for: '' };
    const reception = { report: 'capture', service: null, channel: null, radio: 'rsp2', waveform: '110A', mode: '600S', rate_bps: 600,
      interleave: 'S', quality_db: 14.4, start_utc: '2026-12-09T09:13:04.189Z', end_utc: '2026-12-09T09:13:11.689Z' };
    expect(conform('get', { ok: true, store_mode: 'real', messages: [m], reception })).toEqual([]);
    expect(conform('get', { ok: true, store_mode: 'real', messages: [m], reception: { ...reception, service: 7 } })
      .some((e) => e.startsWith('get.reception.service:'))).toBe(true);
  });

  it("the stub's replies have the core's shape, for every reply the contract declares", () => {
    const core = new StubCore();
    const seen = new Set<string>();
    const breaks: string[] = [];
    const ask = (req: Record<string, string>) => {
      const r = core.handle({ ...req } as never) as Record<string, unknown>;
      if (r.ok !== true) return r;
      seen.add(req.cmd);
      breaks.push(...conform(req.cmd, r).map((e) => `${e} (${JSON.stringify(req)})`));
      return r;
    };
    const inbox = ask({ cmd: 'list', dir: 'in' });
    const ins = (inbox.messages as { id: string; takes_receipt?: boolean }[]) ?? [];
    expect(ins.length).toBeGreaterThan(0);
    for (const m of ins.slice(0, 3)) ask({ cmd: 'get', id: m.id });
    ask({ cmd: 'list' });
    const out = ask({ cmd: 'list', dir: 'out' });
    for (const m of ((out.messages as { id: string }[]) ?? []).slice(0, 2)) ask({ cmd: 'get', id: m.id });
    ask({ cmd: 'queue' });
    const k = ins.find((m) => m.takes_receipt);
    if (k) ask({ cmd: 'qsl', id: k.id, send: 'Y', confirm: 'Y' });
    for (const cmd of ['status', 'services_list', 'roundtrip_status']) ask({ cmd });
    // The key replies, each with its CNSA 2.0 label: a plain tape loaded by hand, a sealed tape
    // opened, a handout, then the keys held and the keys now.
    ask({ cmd: 'key_import', text: 'TAPE PRAT\n# COMPLIANCE:CNSA 2.0 COMPLIANT' });
    ask({ cmd: 'key_open', id: 'PRAC-SEALED-1' });
    ask({ cmd: 'handout_import', text: 'PRACTICE HANDOUT' });
    for (const cmd of ['keys_list', 'rally_status']) ask({ cmd });
    // The receive reads, then a net walked as the pinned core's recording walks it (net.jsonl).
    for (const cmd of ['word_feed', 'heard_stations']) ask({ cmd });
    const opened = ask({ cmd: 'net_open', name: 'PRACTICE NET', channel: 'PRAC-A', roster: 'STA-B,STA-C,STA-D', note: 'PRACTICE' });
    const net = String(opened.id);
    ask({ cmd: 'net_list' });
    ask({ cmd: 'net_checkin', net, station: 'STA-C', traffic: '1', remark: 'READY' });
    ask({ cmd: 'net_status', net });
    ask({ cmd: 'net_callup', net, who: 'missing', channel: 'ABC', service: 'mars' });
    ask({ cmd: 'net_checkout', net, station: 'STA-C' });
    ask({ cmd: 'net_close', net });
    expect(breaks).toEqual([]);
    expect(DECLARED_REPLIES.filter((c) => !seen.has(c))).toEqual([]);
  });
});
