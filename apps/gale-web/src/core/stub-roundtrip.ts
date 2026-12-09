// The round-trip test on the stub (ROADMAP 4.1 rule 9; Alex, 2026-11-30): the two calls the kiosk's Run
// test entry makes, as asked of the core (Core asks, not in the core yet). roundtrip_status reads the
// harness's summaries (/var/lib/gale-roundtrip/{preflight,last}.{json,txt}) and the unit's state;
// roundtrip_start, after the operator's y, writes /run/gale-roundtrip/start and a root .path unit starts
// gale-roundtrip.service (phoenix_nest_mars #8). The run keys both radios into
// their dummy loads, so the start is refused in training, under EMCON, and while the dummy load is not
// confirmed; the run reads that confirmation itself and never asks for it.
import type { CoreReply } from './types';

export interface RoundtripHost {
  now(): number;
  training(): boolean;
  emcon(): boolean;
  dummyOk(): boolean;
}

interface Summary { run_id: string; tier: string; result: string; started: string; ended: string; first_failure: Record<string, unknown> | null; text: string }

/** The core's words on a station without gale-roundtrip.service (phoenix_nest_mars #8). */
export const RT_NO_UNIT = 'this station has no round-trip unit';
export const RT_NOT_CONFIRMED = 'the dummy load is not confirmed on this station: confirm it on STEPS (Dummy load confirmed, Enter) first';

const runId = (ms: number) => new Date(ms).toISOString().replace(/[-:]/g, '').replace(/\.\d+Z$/, 'Z');

export class StubRoundtrip {
  preflight: Summary | null = null;
  last: Summary | null = null;
  /** systemd's ActiveState for gale-roundtrip.service: activating while a Type=oneshot run goes, active as
   *  a unit of another type reports it; the core treats both as running (#40). Tests set active. */
  unit: 'inactive' | 'activating' | 'active' | 'failed' = 'inactive';
  /** The unit is installed here (Gangleri); false on Har (headProfile). */
  hasUnit = true;
  /** How long a run takes on the stub, in ms; tests set it. */
  runMs = 3000;
  /** How the next run ends (tests). */
  nextResult: 'pass' | 'fail' = 'pass';

  constructor(private readonly h: RoundtripHost) {}

  handle(cmd: string): CoreReply {
    if (cmd === 'roundtrip_status') {
      const one = (x: Summary | null, name: string) => (x ? { [name]: x } : { [name]: null, [`${name}_why`]: 'no run yet' });
      const unit = this.hasUnit ? { unit: this.unit } : { unit: null, unit_why: RT_NO_UNIT };
      return { ok: true, dir: '/var/lib/gale-roundtrip', ...unit, ...one(this.preflight, 'preflight'), ...one(this.last, 'last') };
    }
    if (!this.hasUnit) return { ok: false, error: RT_NO_UNIT };
    // roundtrip_start, held to the y by api.ts sendGate (TRAFFIC).
    if (this.h.training()) return { ok: false, error: 'training: the round-trip test keys the real radios and is not run in practice' };
    if (this.h.emcon()) return { ok: false, error: 'EMCON is on: nothing keys' };
    if (!this.h.dummyOk()) return { ok: false, error: RT_NOT_CONFIRMED };
    if (this.unit === 'activating' || this.unit === 'active') return { ok: false, error: 'a round-trip test is already running' };
    this.unit = 'activating';
    const started = this.h.now();
    setTimeout(() => this.finish(started), this.runMs);
    return { ok: true, unit: this.unit };
  }

  private finish(started: number): void {
    const ended = this.h.now();
    const pass = this.nextResult === 'pass';
    const ff = pass ? null : { phase: 'LEG1', walk: 'l1-send', step: 'poll 60 messages.0.state == sent', reason: 'messages.0.state = "failed": a final state', last_event: 'not keyed' };
    const head = `${pass ? 'PASS' : 'FAIL'} stage3-roundtrip.suite T3 run ${runId(ended)} (${Math.round((ended - started) / 1000)} s)`;
    const text = [head, ...(ff ? [`first failure: ${ff.phase} / ${ff.walk}: ${ff.step}`, `  reason: ${ff.reason}`] : []),
      'PASS PREFLIGHT (10 s)', 'PASS SETUP (13 s)', `${pass ? 'PASS' : 'FAIL'} LEG1 (51 s)`, ...(pass ? ['PASS LEG2 (50 s)'] : []), 'PASS RESTORE (12 s)'].join('\n') + '\n';
    this.last = { run_id: runId(ended), tier: 'T3', result: pass ? 'pass' : 'fail', started: runId(started), ended: runId(ended), first_failure: ff, text };
    this.unit = pass ? 'inactive' : 'failed';
  }
}
