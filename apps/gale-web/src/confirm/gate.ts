// The traffic gate (gale-term burst_route, tools/gale_term.py:3201 as built). A question
// that may queue traffic or switch an automatic sender on is offered only when the core's
// status names the pinned gale-tx burst route (or the loopback practice pair) and never in
// training. The route is asked again after the y, right before the call; a changed route
// refuses the act.
//
// The station controller's route (roadmap #18, D11 "lean SIS now"; docs/station-controller.md;
// the core's docs/api.md, "Keying: the core asks the station controller"): the core writes each
// message as its frame and, only after the operator's y (key_prepare, then key_confirm), hands it
// down unopened over STANAG 5066 SIS to the station controller, which builds the burst and has
// gale-key key it. sendRoute() takes that route for a send that goes through the y dialog (a
// ConfirmSpec with `write`), and for OUTBOX hold, whose release is such a send. Every other
// traffic act (a tune, a standing mode, a routing re-run, a setting) stays on burstRoute() and is
// refused on the controller route.

import type { Status } from '../core/types';
import { t } from '../sheet';

export const BURST_ROUTE = /^greybeard-ale \S+ \S+ via gale-tx$/;
/** The core's route name with `link = controller` (appliance-core src/greybeard_modem.cpp describe()), exactly. */
export const CONTROLLER_ROUTE = 'greybeard-ale station controller over STANAG 5066 SIS (frames to the outbox)';
// The words below are the sheet's, read at each use (trainingRefused() and the others), so the profile applies.
export const trainingRefused = (): string => t('gate.training-refused');

export type GateResult = { ok: true; modem: string } | { ok: false; why: string };

export function burstRoute(st: Status | null | undefined): GateResult {
  if (!st || !st.ok) return { ok: false, why: t('gate.status-unread', { error: st?.error ?? t('confirm.no-reply') }) };
  if (st.training === true) return { ok: false, why: trainingRefused() };
  const modem = String(st.modem ?? '');
  if (BURST_ROUTE.test(modem) || modem === 'loopback' || modem.startsWith('loopback ')) return { ok: true, modem };
  if (modem === CONTROLLER_ROUTE) return { ok: false, why: controllerSendsOnly() };
  return { ok: false, why: t('gate.route-not-wav', { route: modem || t('gate.route-not-named') }) };
}

/** On the controller route, a traffic act that is not a send through the y dialog. */
export const controllerSendsOnly = (): string => t('gate.controller-sends-only');

/**
 * The gate for a send that goes through the y dialog (write, then key_prepare, then key_confirm):
 * burstRoute's routes, and the station controller's SIS route. Never in training.
 */
export function sendRoute(st: Status | null | undefined): GateResult {
  const g = burstRoute(st);
  if (g.ok || !st || !st.ok || st.training === true) return g;
  const modem = String(st.modem ?? '');
  return modem === CONTROLLER_ROUTE ? { ok: true, modem } : g;
}

/** Is this the station controller's route? */
export const isControllerRoute = (modem: string | null | undefined): boolean => modem === CONTROLLER_ROUTE;

export const wavQueued = (): string => t('gate.wav-queued');
export const loopbackPractice = (): string => t('gate.loopback');
export const controllerKeys = (): string => t('gate.controller-keys');

/**
 * What a send's confirm says about keying, by the route the core reports. An operator is
 * never told something false about keying: while transmit is pinned to the gale-tx WAV route
 * the core queues audio and keys nothing (gale-term's "queued on the core's outbox as WAV;
 * not keyed"). The spec's "This will key the radio on <route>." is kept only for a route that
 * keys, and burstRoute() offers no such route today, so that line is unreachable. The station
 * controller's route keys after the y, and says so (controllerKeys()).
 */
export function keyingLine(modem: string): string {
  if (BURST_ROUTE.test(modem)) return t('gate.wav-queued');
  if (modem === CONTROLLER_ROUTE) return t('gate.controller-keys');
  if (modem === 'loopback' || modem.startsWith('loopback ')) return t('gate.loopback');
  return t('gate.will-key', { route: modem });
}
