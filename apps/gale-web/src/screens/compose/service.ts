// The service of a message, from the address typed (greybeard-ale roadmap #18, stage 1; the core's
// docs/api.md, "Services"). There is no station-wide transmit switch: a send carries its own
// service.
//  - A message takes the service of its destination's book entry (book_list: every entry carries
//    `service`; `world` is the same value for one release, and is read when `service` is missing).
//  - An address the book does not hold takes the service the operator picks at compose, from the
//    services the core lists (services_list). The kiosk shows that list and never edits it.
//  - One send is one service: addresses of two services are refused here, before any question.
// Pure functions: Compose.tsx reads the two lists and draws what these say.

import type { CoreReply } from '../../core/types';
import { bookKey } from '../../core/records';
import { t } from '../../sheet';

type O = Record<string, unknown>;
const rows = (v: unknown): O[] => (Array.isArray(v) ? (v as unknown[]).filter((x): x is O => !!x && typeof x === 'object') : []);

// The one service model (core/services.ts): the list, a service's row, and what may be sent in.
export { sendable, servicesOf, type ServiceRow } from '../../core/services';
import { sendable, serviceKey, type ServiceRow } from '../../core/services';

/** A book entry as an address: every name it answers to, and its service. */
export interface BookAddr {
  name: string;
  call: string;
  ri: string;
  ale: string;
  service: string;
}

/** book_list's entries as addresses; null when the book can't be read (never an empty book). */
export function bookAddrs(r: CoreReply | null): BookAddr[] | null {
  if (!r?.ok || !Array.isArray(r.entries)) return null;
  return rows(r.entries).map((o) => ({
    name: bookKey(o.name), call: bookKey(o.call), ri: bookKey(o.ri), ale: bookKey(o.ale),
    service: serviceKey(o.service) || serviceKey(o.world),
  }));
}

export type AddrService =
  /** Nothing typed yet. */
  | { kind: 'empty' }
  /** The book holds it: its entry's service. */
  | { kind: 'book'; service: string }
  /** The book holds none of it: the operator picks. */
  | { kind: 'unlisted' }
  /** The addresses are of more than one service: never sent as one message. */
  | { kind: 'mixed'; services: string[] };

/**
 * The service of what is typed in To: one name the book holds, or a list of addresses (spaces,
 * commas or ; between them, as the core splits them). An entry matches by its name, call, RI or
 * ALE address, as the core's book_get finds one.
 */
export function addressService(to: string, book: readonly BookAddr[]): AddrService {
  const whole = bookKey(to);
  if (!whole) return { kind: 'empty' };
  const of = (a: string) => book.filter((e) => e.service && [e.name, e.call, e.ri, e.ale].includes(a)).map((e) => e.service);
  let found = of(whole);
  if (!found.length) found = whole.split(/[\s,;]+/).filter(Boolean).flatMap(of);
  const services = [...new Set(found)].sort();
  if (!services.length) return { kind: 'unlisted' };
  return services.length === 1 ? { kind: 'book', service: services[0] } : { kind: 'mixed', services };
}

/**
 * How a send's service is settled, for the screens that send to stations they name (a form, a
 * resend, a routing rule): the address book's for an address it holds; else the operator's pick;
 * else the one service this station sends in. Never assumed: `none` when nothing says.
 */
export type ServiceChoice =
  | { kind: 'book' | 'pick' | 'only'; service: string }
  /** The addresses are of more than one service: never one send. */
  | { kind: 'mixed'; services: string[] }
  /** Nothing says. `canPick`: the core lists a service the operator could pick. */
  | { kind: 'none'; canPick: boolean };

export function serviceChoice(addresses: string, picked: string, book: readonly BookAddr[] | null, services: readonly ServiceRow[]): ServiceChoice {
  const addr = addressService(addresses, book ?? []);
  if (addr.kind === 'mixed') return { kind: 'mixed', services: addr.services };
  if (addr.kind === 'book') return { kind: 'book', service: addr.service };
  if (picked) return { kind: 'pick', service: picked };
  const can = sendable(services);
  return can.length === 1 ? { kind: 'only', service: can[0].service } : { kind: 'none', canPick: can.length > 0 };
}

/** A settled choice as the screens and their questions show it. `notHeld`: why the book did not say. */
export function choiceText(c: { kind: 'book' | 'pick' | 'only'; service: string }, services: readonly ServiceRow[], notHeld: string): string {
  const name = services.find((x) => x.service === c.service)?.name ?? c.service;
  return c.kind === 'book' ? t('compose-service-book', { name }) : c.kind === 'pick' ? t('compose-service-picked', { name, why: notHeld }) : t('compose-service-only', { name, why: notHeld });
}
