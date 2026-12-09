// The send path on the station controller's STANAG 5066 SIS route (roadmap #18, D11 "lean SIS
// now"; the core's docs/api.md, "Keying: the core asks the station controller"; agent walk
// 2026-11-28, defect 1). A send through the y dialog is written, prepared and asked; only the
// keyboard y hands it down. Every other traffic act stays refused on that route. Every value is
// made up.
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { App } from '../App';
import { makeApi } from '../core/api';
import { StubCore, StubTransport } from '../core/stub';
import { Confirmer, KEY_PROBE_ID, type ConfirmSpec } from '../confirm/controller';
import { t } from '../sheet';
import { controllerKeys, CONTROLLER_ROUTE, controllerSendsOnly } from '../confirm/gate';
import type { LinkState } from '../core/types';
import { withYes } from '../core/yes';
import { askQslReceipt, askRelease, type Ask } from './msg/acts';
import { askRoutingOn } from './bbs/acts';
import { doHold } from './msg/direct';

afterEach(cleanup);

function rig(modem = CONTROLLER_ROUTE) {
  const core = new StubCore();
  core.modem = modem;
  const api = makeApi(new StubTransport(core, 0));
  const notes: string[] = [];
  const link: LinkState = 'up';
  let last: Promise<void> = Promise.resolve();
  const c = new Confirmer({ api, link: () => link, show: () => undefined, say: (x) => notes.push(x), where: () => 'here' });
  const ask: Ask = (s: ConfirmSpec) => {
    last = c.ask(s);
  };
  const ops = () => core.calls.filter((x) => (x.cmd.startsWith('key_') || x.cmd === 'standing_prepare') && x.prepare_id !== KEY_PROBE_ID).map((x) => x.cmd);
  const calls = (cmd: string) => core.calls.filter((x) => x.cmd === cmd);
  return { core, api, c, ask, asked: () => last, notes, ops, calls };
}
const noop = () => undefined;
const IN = { id: 'AAM493-7', from: 'AAM493', to: 'AAM491', service: 'mars' };
const flush = () => new Promise((r) => setTimeout(r, 0));

describe('a send on the controller route: written, prepared, then the y', () => {
  it('QSL receipt: written before the question, one prepare, the keying line says the y keys; the y hands it down', async () => {
    const r = rig();
    askQslReceipt(r.ask, r.api, IN, noop);
    await r.asked();
    const q = r.c.open!;
    expect(q).not.toBeNull();
    expect(q.modem).toBe(CONTROLLER_ROUTE);
    expect(q.lines).toContain(controllerKeys());
    const out = q.written[0];
    expect(r.core.outbox.find((m) => m.id === out)!.core_state).toBe('written');
    expect(r.ops()).toEqual(['key_prepare']);
    expect(q.lines).toContain(t('confirm.keys-line', { msg: out, service: IN.service.toUpperCase(), channel: r.core.sendChannel[IN.service] }));
    await r.c.yes(q);
    expect(r.ops()).toEqual(['key_prepare', 'key_confirm']);
    expect(r.notes.at(-1)).toContain(t('confirm.handed-to-controller', { what: out, note: '\u0000' }).split('\u0000')[0]);
  });
  it('n: the prepare is cancelled, nothing is handed down, and the message stays written', async () => {
    const r = rig();
    askQslReceipt(r.ask, r.api, IN, noop);
    await r.asked();
    const out = r.c.open!.written[0];
    r.c.no();
    await waitFor(() => expect(r.notes.at(-1)).toBe(
      [t('confirm.no-not-keyed'), t('confirm.undone-receipt', { id: out })].join('; '),
    ));
    expect(r.ops()).toEqual(['key_prepare', 'key_cancel']);
    expect(r.core.keyAsked).toEqual([]);
    expect(r.core.outbox.find((m) => m.id === out)!.core_state).toBe('cancelled');
  });
  it('the route changed to a near miss after the question: refused after the y, the prepare cancelled, never confirmed', async () => {
    const r = rig();
    askQslReceipt(r.ask, r.api, IN, noop);
    await r.asked();
    r.core.modem = CONTROLLER_ROUTE + ' ';
    await r.c.yes(r.c.open!);
    await flush();
    expect(r.ops()).toEqual(['key_prepare', 'key_cancel']);
    expect(r.notes.at(-1)).toContain(t('confirm.refused', {
      refused: t('ask.refused-not-sent'), why: t('gate.route-not-wav', { route: r.core.modem }),
    }));
  });
  it('a near-miss route is refused before the question, and nothing is written', async () => {
    const r = rig('greybeard-ale station controller over STANAG 5066 SIS');
    askQslReceipt(r.ask, r.api, IN, noop);
    await r.asked();
    expect(r.c.open).toBeNull();
    expect(r.calls('qsl')).toHaveLength(0);
    expect(r.notes.at(-1)).toBe(t('confirm.refused', {
      refused: t('ask.refused-not-sent'), why: t('gate.route-not-wav', { route: r.core.modem }),
    }));
  });
  it('OUTBOX: hold and release both work on it (a hold is never a trap)', async () => {
    const r = rig();
    r.core.writes = false; // it stays queued until the hold: the stub's write tick (stub.ts writeTick) would make it written
    const q = await withYes(() => r.api.compose_send({ template: 'GENADMIN_SIMPLE', service: 'mars', routing: 'AAM492', to: 'AAM492', subj: 'S', remarks: 'T' }));
    await doHold(r.api, { training: r.core.training }, { id: String(q.id) }, (t) => r.notes.push(t), noop);
    expect(r.core.outbox[0].core_state).toBe('held');
    r.core.writes = true; // the release is written again on the tick, and the controller waits for written
    askRelease(r.ask, r.api, { id: String(q.id), to: 'AAM492', service: 'mars' }, noop);
    await r.asked();
    expect(r.c.open).not.toBeNull();
    expect(r.ops()).toEqual(['key_prepare']);
  });
});

describe('every other traffic act stays refused on the controller route', () => {
  it('routing ON (a standing grant): asked on the controller route, prepared, nothing granted before the y', async () => {
    const r = rig();
    askRoutingOn(r.ask, r.api, noop);
    await r.asked();
    expect(r.c.open).not.toBeNull();
    expect(r.ops()).toEqual(['standing_prepare']);
  });
  it('a traffic act with no write (a tune, a setting): refused, and its act never runs', async () => {
    const r = rig();
    let ran = false;
    r.ask({ title: 'Tune', gate: 'traffic', lines: [], question: 'Tune?', refused: 'tune refused', act: async () => { ran = true; return { text: 'tuned' }; } });
    await r.asked();
    expect(r.c.open).toBeNull();
    expect(ran).toBe(false);
    expect(r.notes.at(-1)).toBe(t('confirm.refused', { refused: 'tune refused', why: controllerSendsOnly() }));
  });
});

describe('MSG-COMPOSE on the controller route (walk defect 1)', () => {
  it('Ctrl+Enter writes the message, opens the y question saying the y keys, and n leaves it written', async () => {
    const c = new StubCore();
    c.modem = CONTROLLER_ROUTE;
    render(<App transport={new StubTransport(c, 0)} initial={{ screen: 'MSG-COMPOSE' }} />);
    await screen.findByTestId('shown-routing');
    fireEvent.change(screen.getByTestId('f-to_station'), { target: { value: 'AAM491' } });
    fireEvent.change(screen.getByTestId('f-subject'), { target: { value: 'WALK TEST' } });
    fireEvent.change(screen.getByTestId('f-text'), { target: { value: 'ONE LINE' } });
    fireEvent.keyDown(screen.getByTestId('f-text'), { key: 'Enter', ctrlKey: true });
    const q = await screen.findByTestId('confirm');
    expect(q.textContent).toContain(controllerKeys());
    expect(q.textContent).not.toContain('queues no traffic');
    expect(c.calls.filter((x) => x.cmd === 'compose_send')).toHaveLength(1);
    expect(c.calls.filter((x) => x.cmd === 'key_prepare')).toHaveLength(1);
    expect(c.calls.filter((x) => x.cmd === 'key_confirm')).toHaveLength(0);
    fireEvent.keyDown(q, { key: 'n' });
    await waitFor(() => expect(screen.queryByTestId('confirm')).toBeNull());
    await waitFor(() => expect(c.calls.filter((x) => x.cmd === 'key_cancel' && x.prepare_id !== KEY_PROBE_ID)).toHaveLength(1));
    expect(c.calls.filter((x) => x.cmd === 'key_confirm')).toHaveLength(0);
    expect(c.outbox.at(-1)!.core_state).toBe('written');
  });
});
