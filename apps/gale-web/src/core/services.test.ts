// The service model (core/services.ts): the station's services from the core's services_list,
// the refusal of a send by its service, LISTEN ONLY, automatic modes by table, and the status
// strip. Every service name here is made up (alpha, bravo, charlie): nothing in the kiosk knows a
// name, so a third service works as the first two do.
import { t as expectedSheetText } from '../sheet';
import { describe, expect, it } from 'vitest';
import {
  autoServices, itemService, sendService, serviceName, serviceRefusal, serviceStrip, servicesOf, standingLine, stationServices, worked,
  type StationServices,
} from './services';
import type { CoreReply } from './types';
import { t } from '../sheet';

const entry = (service: string, over: Record<string, unknown> = {}) => ({
  service, display_name: service.toUpperCase(), worked: true, can_turn_on: true, transmit: true, keys: true, listen_only: false,
  listen_only_without_call: false, identity: false, identity_found: false, addresses: [], own_error: null, station_id: false, id: null,
  formats: ['PLAIN'], encryption: false, acks: 'none', automatic_modes: [], waveforms: ['110a'], trim: null, park_channel: null,
  reference_old_s: 3600, names_private: false, ...over,
});
const list = (...e: Record<string, unknown>[]): CoreReply => ({ ok: true, services: e, worked: e.filter((x) => x.worked).map((x) => x.service) });
const three = (): StationServices => stationServices(list(
  entry('alpha', { automatic_modes: ['routing', 'machine'], names_private: true }),
  entry('bravo', { identity: true, addresses: ['N0CALL'], station_id: true, trim: 'auto_only' }),
  entry('charlie', { display_name: 'Charlie Net' }),
));

describe('stationServices: the services list, failing closed', () => {
  it('reads every column the screens use, never a frequency', () => {
    const [b] = servicesOf(list(entry('bravo', { identity: true, addresses: ['N0CALL'], own_error: 'line 2', reference_old_s: 259200, names_private: true, trim: 'auto_only', park_channel: 'PRAC-P' })));
    expect(b).toMatchObject({ service: 'bravo', name: 'BRAVO', worked: true, canTurnOn: true, keys: true, identity: true, addresses: ['N0CALL'], ownError: 'line 2', referenceOldS: 259200, namesPrivate: true, trim: 'auto_only', parkChannel: 'PRAC-P' });
  });
  it('unknown until read, on a refusal, or from a core with no services_list; every send is refused then', () => {
    expect(stationServices(null)).toMatchObject({ known: false, why: expectedSheetText('services.not-read') });
    expect(stationServices({ ok: false, error: 'unknown cmd services_list' })).toMatchObject({ known: false, why: expectedSheetText('services.no-call') });
    expect(stationServices({ ok: true })).toMatchObject({ known: false });
    expect(serviceRefusal(stationServices(null), { items: ['alpha'], what: 'x' })).toBe(t('services.refuse-unknown', { why: t('services.not-read') }));
    expect(serviceRefusal(stationServices(null), 'none')).toBe(t('services.refuse-unknown', { why: t('services.not-read') }));
  });
  it('a third service is listed, named and sent in as the first two are', () => {
    const s = three();
    expect(worked(s).map((x) => x.service)).toEqual(['alpha', 'bravo', 'charlie']);
    expect(serviceName(s, 'charlie')).toBe('Charlie Net');
    expect(serviceRefusal(s, { items: ['charlie'], what: 'this message' })).toBeNull();
    expect(sendService(s, { items: ['charlie'], what: 'x' })).toBe('charlie');
  });
});

describe('serviceRefusal: one send, one service, and only one the station works now', () => {
  it('items of two services are a crossing, named by display name', () => {
    expect(serviceRefusal(three(), { items: ['alpha', 'charlie'], what: 'this reply' })).toBe(t('services.refuse-crossing', { what: 'this reply', a: 'Charlie Net', b: 'ALPHA', note: t('services.no-crossing') }));
  });
  it('an item that names no service, or one with no table, is refused: never read as a default', () => {
    expect(serviceRefusal(three(), { items: [undefined], what: 'x' })).toBe(expectedSheetText('services.refuse-no-service', { what: 'x' }));
    expect(serviceRefusal(three(), { items: ['delta'], what: 'x' })).toBe(expectedSheetText('services.refuse-no-table', { what: 'x', service: 'delta' }));
    expect(serviceRefusal(three(), { items: ['both'], what: 'x' })).toBe(t('services.refuse-no-table', { what: 'x', service: 'both' }));
  });
  it('reads a record by its service, and `world` for one release', () => {
    expect(itemService({ service: ' Bravo ' })).toBe('bravo');
    expect(itemService({ world: 'alpha' })).toBe('alpha');
    expect(itemService({})).toBe('');
    expect(serviceRefusal(three(), { items: [{ id: 'M1', service: 'bravo' }], what: 'M1' })).toBeNull();
  });
  it('a service turned off is refused before the y, and SETTINGS is named; one its table keeps off is not offered on', () => {
    const s = stationServices(list(entry('alpha'), entry('bravo', { worked: false, keys: false }), entry('charlie', { worked: false, can_turn_on: false, keys: false })));
    expect(serviceRefusal(s, { items: ['bravo'], what: 'x' })).toBe(t('services.refuse-off', { what: 'x', name: 'BRAVO' }));
    expect(serviceRefusal(s, { items: ['charlie'], what: 'x' })).toBe(t('services.refuse-not-worked', { what: 'x', name: 'CHARLIE', note: t('services.no-crossing') }));
  });
  it('a receive-only service, a LISTEN ONLY one, and one the core says cannot key', () => {
    const s = stationServices(list(entry('alpha', { transmit: false, keys: false }), entry('bravo', { listen_only: true, keys: false }), entry('charlie', { keys: false })));
    expect(serviceRefusal(s, { items: ['alpha'], what: 'x' })).toBe(t('services.refuse-receive-only', { what: 'x', name: 'ALPHA' }));
    expect(serviceRefusal(s, { items: ['bravo'], what: 'x' })).toBe(t('services.listen-only', { name: 'BRAVO' }));
    expect(serviceRefusal(s, { items: ['charlie'], what: 'x' })).toBe(t('services.refuse-cannot-key', { what: 'x', name: 'CHARLIE' }));
  });
  it("an act that sends no item (a tune) is refused only when no service worked may key", () => {
    expect(serviceRefusal(three(), 'none')).toBeNull();
    expect(serviceRefusal(stationServices(list(entry('alpha', { listen_only: true }))), 'none')).toBe(t('services.listen-only', { name: 'ALPHA' }));
    expect(serviceRefusal(stationServices(list(entry('alpha', { worked: false }))), 'none')).toBe(expectedSheetText('services.refuse-none-worked'));
  });
  it('items as a function are read when judged', () => {
    let items: unknown[] = ['alpha'];
    const spec = { items: () => items, what: 'x' };
    expect(serviceRefusal(three(), spec)).toBeNull();
    items = ['alpha', 'bravo'];
    expect(serviceRefusal(three(), spec)).toBe(t('services.refuse-crossing', { what: 'x', a: 'BRAVO', b: 'ALPHA', note: t('services.no-crossing') }));
  });
});

describe('automatic senders, by the table\'s automatic_modes', () => {
  it('allowed where a worked service lists the mode, refused where none does; the standing line names the services', () => {
    const s = three();
    expect(autoServices(s, 'routing').map((x) => x.service)).toEqual(['alpha']);
    expect(serviceRefusal(s, { items: { auto: 'routing' }, what: 'routing' })).toBeNull();
    expect(sendService(s, { items: { auto: 'routing' }, what: 'routing' })).toBe('alpha');
    expect(serviceRefusal(s, { items: { auto: 'auto_qsl' }, what: 'auto-QSL' })).toBe(t('services.refuse-no-mode', { what: 'auto-QSL', mode: t('mode.auto_qsl') }));
    expect(standingLine('routing', ['ALPHA'])).toBe(expectedSheetText('services.standing-line', { names: 'ALPHA', mode: 'routing' }));
  });
});

describe('the status strip', () => {
  it('the services worked, LISTEN ONLY where it holds; nothing before the list is read', () => {
    expect(serviceStrip(three())).toEqual({ text: 'ALPHA + BRAVO + CHARLIE NET', bad: false });
    expect(serviceStrip(stationServices(list(entry('alpha'), entry('bravo', { listen_only: true }), entry('charlie', { worked: false }))))).toEqual({ text: 'ALPHA + ' + t('services.strip-listen-only', { name: 'BRAVO' }), bad: true });
    expect(serviceStrip(stationServices(list(entry('alpha', { worked: false }))))).toEqual({ text: expectedSheetText('services.none-worked'), bad: true });
    expect(serviceStrip(stationServices(null))).toBeNull();
  });
});
