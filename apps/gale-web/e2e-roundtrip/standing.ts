// Stage 5's station step, the sender's half (docs/test-procedure.md, "Choice 6: the station runs itself"), the same
// on every tier: T3 drives the sending kiosk through its relay (tools/standing_leg.py runs it from choice 6), and T1
// drives it through a stand-in relay on the reply-windows stand (tools/agent_walk.py t1).
//
// Before this runs, the runner has granted machine mode and auto-QSL on the far station's kiosk (BBS-SETUP, each with
// its own y) and set the sender's link format to the far station to plain, so the far core's auto-QSL answers it
// (core bbs.cpp: auto QSL for plain traffic received while machine mode is on and Acknowledge is auto QSL). From here
// nothing touches the far kiosk: the far station receives and receipts with no operator act.
//
// At the sender: MSG-COMPOSE to the far station's address, Ctrl+Enter, y (roundtrip.ts composeTo), then MSG-OUTBOX
// until its row shows the receipt (data-receipted). The far core's line API is read only, to confirm what came in and
// that the receipt it keyed is its own automatic one (an out row whose text is the QSL, keyed with no operator y).
import { mkdirSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { captureBoth, composeTo, wentOut, waitOut, type StepResult } from './roundtrip';
import { goTo, row, until, type Station } from './station';
import { rowState } from '../src/screens/msg/keys';

export const STANDING_STEPS = [
  "the sender composes to the far station and sends it (Ctrl+Enter, y)",
  "the sender's core has the message out",
  'the far core has it in, with no operator act there',
  "the far core keys its own QSL for it under its auto-QSL grant",
  "the sender's core has the receipt from the far station",
  "the sender's MSG-OUTBOX shows the message receipted",
] as const;

export interface StandingResult {
  ok: boolean;
  /** The sender's message id, and the far core's received row and QSL row (ids only). */
  id: string | null;
  received: string | null;
  qsl: string | null;
  /** From y on the send question to the sender's core holding the receipt, in ms; null when not reached. */
  receipt_ms: number | null;
  steps: StepResult[];
}

type Msg = Record<string, unknown> & { id: string; service?: string };
const rows = async (s: Station, dir: 'in' | 'out'): Promise<Msg[]> =>
  ((await s.api.call('list', { dir, include_processed: 'Y', limit: '200' })).messages as Msg[] | undefined) ?? [];
const body = async (s: Station, id: string): Promise<string> => {
  const g = await s.api.call('get', { id });
  return String(((g.messages as Record<string, unknown>[] | undefined)?.[0] ?? {}).body ?? '');
};

/** One send from a to b and its automatic receipt, each a StepResult; the walk stops at the first that fails. */
export async function standingCase(a: Station, b: Station, W: number, dir: string, service: string): Promise<StandingResult> {
  const steps: StepResult[] = [];
  const subject = `STANDING STEP ${Date.now() % 1_000_000}`;
  const r: StandingResult = { ok: false, id: null, received: null, qsl: null, receipt_ms: null, steps };
  const priorIn = new Set((await rows(b, 'in')).map((m) => m.id));
  const priorOut = new Set((await rows(b, 'out')).map((m) => m.id));
  let at = 0;
  const step = async (name: string, fn: () => Promise<string>): Promise<boolean> => {
    const t0 = Date.now();
    try {
      const note = await fn();
      steps.push({ name, ok: true, ms: Date.now() - t0, note });
      return true;
    } catch (e) {
      const captures = await captureBoth(a, b, join(dir, `standing-${a.name}`)).catch(() => []);
      steps.push({ name, ok: false, ms: Date.now() - t0, error: String(e instanceof Error ? e.message : e).slice(0, 500), captures });
      return false;
    }
  };
  r.ok = await step(STANDING_STEPS[0], async () => {
    const sent = await composeTo(a, b, subject, 'Station runs itself check', W);
    r.id = sent.id;
    at = Date.now();
    return `${sent.note}; queued as ${sent.id}`;
  })
    && await step(STANDING_STEPS[1], async () => {
      const m = await waitOut(a, r.id!, wentOut, `${a.name}: ${r.id} goes out`, W);
      return `${m.id} ${rowState(m)}`;
    })
    && await step(STANDING_STEPS[2], async () => {
      r.received = await until(`${b.name}: the core has the message in`, async () => {
        for (const m of await rows(b, 'in')) if (!priorIn.has(m.id) && (await body(b, m.id)).includes(subject)) return m.id;
        return null;
      }, W);
      return `received as ${r.received}`;
    })
    && await step(STANDING_STEPS[3], async () => {
      r.qsl = await until(`${b.name}: the core keys a QSL for it by itself`, async () => {
        for (const m of await rows(b, 'out')) {
          if (priorOut.has(m.id) || (service && m.service && m.service !== service)) continue;
          if (!/\bQSL\b/.test(await body(b, m.id))) continue;
          const st = rowState(m);
          if (['refused', 'failed', 'cancelled', 'held', 'expired'].includes(st)) throw new Error(`the QSL ${m.id} ended ${st}`);
          if (wentOut(m)) return m.id;
        }
        return null;
      }, W);
      const keying = (await b.api.call('status')).keying as { standing?: string[] } | undefined;
      const on = keying?.standing ?? [];
      if (!on.includes('auto_qsl') || !on.includes('machine'))
        throw new Error(`the far core's standing modes read ${on.join(', ') || 'none'}, not machine and auto_qsl`);
      return `the QSL went out as ${r.qsl}; the far core's standing modes: ${on.join(', ')}`;
    })
    && await step(STANDING_STEPS[4], async () => {
      await waitOut(a, r.id!, (m) => m.receipted === true, `${a.name}: the core has the receipt for ${r.id}`, W);
      r.receipt_ms = Date.now() - at;
      return `${r.receipt_ms} ms after y`;
    })
    && await step(STANDING_STEPS[5], async () => {
      await goTo(a.ui, 'MSG-OUTBOX');
      await until(`${a.name}: MSG-OUTBOX row ${r.id} shows the receipt`, async () => (await row(a.ui, 'MSG-OUTBOX', r.id!))?.receipted === 'true', W,
        () => row(a.ui, 'MSG-OUTBOX', r.id!));
      return `MSG-OUTBOX row ${r.id} reads receipted`;
    });
  return r;
}

export function saveStanding(outDir: string, name: string, r: StandingResult): void {
  mkdirSync(outDir, { recursive: true });
  writeFileSync(join(outDir, `${name}.json`), JSON.stringify(r, null, 2));
  console.log(`${r.ok ? 'PASS' : 'FAIL'} standing step: ${r.steps.map((s) => `${s.ok ? 'ok' : 'FAILED'} ${s.name}${s.error ? ` (${s.error})` : ''}`).join('; ')}`);
}
