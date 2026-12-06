// Which core gale-web talks to. A production build always uses the WebSocket at
// ws://127.0.0.1:4101/ws. In a dev build (vite dev, Vitest, the Playwright walk), ?stub=1
// selects the stub core; import.meta.env.DEV is false in `vite build`, so the stub branch
// and the stub module are dropped from dist/.

import { CORE_WS_URL, WsTransport } from './client';
import type { Transport } from './types';

export async function connectCore(search: string = window.location.search): Promise<Transport> {
  if (import.meta.env.DEV && new URLSearchParams(search).get('stub') === '1') {
    const { StubCore, StubTransport } = await import('./stub');
    const core = new StubCore();
    // ?fresh=1: a box with no call yet, in setup mode (first start).
    core.setupNeeded = new URLSearchParams(search).get('fresh') === '1';
    // ?resends=1: a practice resend queue (RESENDS, W2).
    if (new URLSearchParams(search).get('resends') === '1') core.practiceResends();
    // ?decodes=1: a practice modem decode in the in box, flagged UNVERIFIED (80f5721).
    if (new URLSearchParams(search).get('decodes') === '1') core.practiceDecodes();
    // ?receipts=1: a message sent has its receipt come back (the planned receipt-back fix), and one
    // practice message already sent waits for its receipt.
    if (new URLSearchParams(search).get('receipts') === '1') core.practiceReceipts();
    // ?refuse=SERVICE: gale-key refuses a key in that service at once (the walks' final-state poll).
    const refuse = new URLSearchParams(search).get('refuse');
    if (refuse) core.refuseService = refuse;
    // ?air=OWN&peer=PEER: this stub is one of two stations on the dev server's air (stub.ts startAir).
    const air = new URLSearchParams(search).get('air');
    if (air) core.startAir(air, new URLSearchParams(search).get('peer') ?? '');
    // ?dummy=1: the operator has confirmed the dummy load on this station's STEPS; it holds until cleared.
    if (new URLSearchParams(search).get('dummy') === '1') core.steps.dummyAt = Date.now();
    // ?held=1: a practice message held in the outbox, for release and requeue from held (#28).
    if (new URLSearchParams(search).get('held') === '1') core.practiceHeld();
    // ?listen=1: every service worked, and none with an identity file has its call yet, so each is
    // listen only (v1.9).
    if (new URLSearchParams(search).get('listen') === '1') {
      core.radio.worked = new Set(core.services().filter((x) => x.can_turn_on).map((x) => x.service));
      for (const k of Object.keys(core.radio.calls)) core.radio.calls[k] = [];
    }
    // ?services=a,b: the services the practice station works (default: its first).
    const sv = new URLSearchParams(search).get('services');
    if (sv) core.radio.worked = new Set(sv.split(',').filter(Boolean));
    // ?tuner=0: a core without the tuner calls (as 76390b1). ?tuner=sim: the walk forwards each
    // tuner call to the real simulator through window.__tunerForward (e2e/tuner-sim.ts).
    const tuner = new URLSearchParams(search).get('tuner');
    if (tuner === '0') core.tunerServed = false;
    const fwd = (window as unknown as { __tunerForward?: (req: unknown) => Promise<Record<string, unknown>> }).__tunerForward;
    if (tuner === 'sim' && fwd) core.tunerForward = async (req) => (await fwd(req)) as Awaited<ReturnType<NonNullable<typeof core.tunerForward>>>;
    // ?profile=head: the second station, one radio that transmits and receives, no scanner, tuner or gale-key.
    // The parameter is a comma list: classic or new in it selects the screens' profile (src/sheet.ts).
    if ((new URLSearchParams(search).get('profile') ?? '').split(',').includes('head')) core.headProfile();
    const t = new StubTransport(core);
    (window as unknown as { __galeStub?: unknown }).__galeStub = t;
    return t;
  }
  return new WsTransport(CORE_WS_URL);
}
