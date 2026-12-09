// What the station is fitted with (frame/fit.ts), from the core's words. Radio names here are fixtures.
import { t as expectedSheetText } from '../sheet';
import { describe, expect, it } from 'vitest';
import { keyingFit, keyingWords, notFitted, noScannerWhy, radioFacts, scannerFit, tunerFit } from './fit';
import { stripParts, radioState } from './radio-state';
import { roundS } from '../screens/radio/player';
import { storeRow } from '../screens/parity/Settings';
import { channelRows } from '../screens/channels/Channels';
import { txRadioLabel } from '../screens/rxlog/rx';
import { t } from '../sheet';

const two = {
  ok: true, radios: [
    { radio: 'tx1', roles: ['transmit', 'receive'], roles_from: 'radio table', role: 'transmit', transmit: true, receive: true, driver: 'cat-driver', ptt: 'gale-key', scans: false },
    { radio: 'scan1', roles: ['receive'], roles_from: 'radio table', role: 'receive', transmit: false, receive: true, driver: 'scanner-driver', ptt: null, scans: true },
    // A receive-only radio the controller drives by CAT names a driver and does not scan.
    { radio: 'rx2', roles: ['receive'], roles_from: 'radio table', role: 'receive', transmit: false, receive: true, driver: 'cat-driver', ptt: null, scans: false },
  ],
};
const head = { ok: true, radios: [{ radio: 'head1', roles: ['transmit', 'receive'], roles_from: 'radio table', role: 'transmit', transmit: true, receive: true, driver: 'unit-driver', ptt: 'unit-send', scans: false }] };

describe('fit: the radios from radios[]', () => {
  it("roles as the core sends them; a scanner is `scans: true`, not a receive-only row with a driver", () => {
    expect(radioFacts(two)!.map((f) => [f.radio, f.roles, f.transmit, f.receive, f.scans, f.ptt])).toEqual([
      ['tx1', ['transmit', 'receive'], true, true, false, 'gale-key'], ['scan1', ['receive'], false, true, true, ''], ['rx2', ['receive'], false, true, false, '']]);
    expect(radioFacts(head)![0]).toMatchObject({ role: 'transmit and receive', roles: ['transmit', 'receive'], transmit: true, receive: true, scans: false, ptt: 'unit-send' });
    // `role` says only whether it transmits; a core with no `roles` is read from it and from transmit/receive.
    expect(radioFacts({ ok: true, radios: [{ radio: 'old1', role: 'transmit', transmit: true }] })![0]).toMatchObject({ roles: ['transmit'], scans: false, scansSaid: false });
    expect(radioFacts({ ok: true, radios: [{ radio: 'st1', roles: ['transmit'], roles_from: 'status', roles_why: 'the radio table has no row of that name' }] })![0]).toMatchObject({ roles: ['transmit'], rolesFrom: 'status', rolesWhy: 'the radio table has no row of that name' });
    expect(radioFacts({ ok: true })).toBeNull();
    expect(radioFacts(null)).toBeNull();
  });
});

describe('fit: scanner', () => {
  it('fitted with a scanner-driven row, fitted while the core says nothing, not fitted on a table with none', () => {
    expect(scannerFit(two, null, null).fitted).toBe(true);
    expect(scannerFit(null, null, null).fitted).toBe(true);
    expect(scannerFit({ ok: true, radios: [] }, null, null).fitted).toBe(true);
    expect(scannerFit(head, null, null)).toEqual({ fitted: false, why: noScannerWhy() });
    // A core before `scans` says nothing: fitted, never hidden on silence.
    expect(scannerFit({ ok: true, radios: [{ radio: 'old1', role: 'transmit', transmit: true }] }, null, null).fitted).toBe(true);
    // A receive-only row that names a driver is not a scanner.
    expect(scannerFit({ ok: true, radios: [two.radios[2]] }, null, null)).toEqual({ fitted: false, why: noScannerWhy() });
  });
  it("status link {fitted: false, why} is the core's word too", () => {
    expect(scannerFit(two, null, null, { ok: true, link: { fitted: false, why: 'link says none' } })).toEqual({ fitted: false, why: 'link says none' });
    expect(scannerFit(two, null, null, { ok: true, link: { fitted: true } }).fitted).toBe(true);
  });
  it("the core's own fitted:false and its why win, from station_health or scanner_status", () => {
    expect(scannerFit(two, { ok: true, scanner: { fitted: false, why: 'the core says none' } }, null)).toEqual({ fitted: false, why: 'the core says none' });
    expect(scannerFit(null, null, { ok: true, fitted: false, why: 'none here' })).toEqual({ fitted: false, why: 'none here' });
    expect(notFitted({ fitted: true })).toBeNull();
    expect(notFitted({ fitted: false })).toBe(expectedSheetText('fit.not-fitted'));
  });
});

describe('fit: tuner', () => {
  it('a block in status or tuner_status is fitted; ok with no block, or fitted:false, is not; silence is fitted', () => {
    expect(tunerFit(null, null).fitted).toBe(true);
    expect(tunerFit({ ok: false, error: 'unknown cmd' }, null).fitted).toBe(true);
    expect(tunerFit({ ok: true, tuner: { present: true } }, null).fitted).toBe(true);
    expect(tunerFit({ ok: true, tuner: null }, null).fitted).toBe(false);
    expect(tunerFit({ ok: true, tuner: null, fitted: false, why: 'no tuner is fitted: x' }, null)).toEqual({ fitted: false, why: 'no tuner is fitted: x' });
    expect(tunerFit({ ok: true, tuner: null }, { ok: true, tuner: { present: true } }).fitted).toBe(true);
  });
});

describe('fit: how the station keys', () => {
  it('through gale-key unless the transmit row names another ptt or the core has no gale-key', () => {
    expect(keyingFit(two, null).viaGaleKey).toBe(true);
    expect(keyingFit(null, null).viaGaleKey).toBe(true);
    expect(keyingFit(null, { ok: true, keying: { gale_key: 'none' } }).viaGaleKey).toBe(false);
    // The controller answers and no gale-key is fitted (core 23c80d4): gale_key_fitted false, with the core's why.
    const none = keyingFit(null, { ok: true, keying: { controller: 'answering', gale_key: 'none', gale_key_fitted: false, fitted: false, gale_key_why: "no gale-key: the station controller keys this station's radios" } });
    expect(none.viaGaleKey).toBe(false);
    expect(keyingWords(none)).toBe(t('fit.keying-no-key-why', { why: "no gale-key: the station controller keys this station's radios" }));
    expect(keyingFit(null, { ok: true, keying: { controller: 'answering', gale_key: 'answering', gale_key_fitted: true, fitted: true } }).viaGaleKey).toBe(true);
    const k = keyingFit(head, null);
    expect(k).toEqual({ radio: 'head1', viaGaleKey: false, ptt: 'unit-send', why: '' });
    expect(keyingWords(k)).toBe(t('fit.keying-no-key-ptt', { who: 'head1', ptt: 'unit-send' }));
  });
});

describe('the status strip leaves out what is not fitted, and never draws it red', () => {
  const health = (clock: unknown, extra: object = {}) => ({ ok: true, clock, health: { available: true, state: 'ok', problems: [] }, scanner_log: { available: true, state: 'running', link: 'up', overloads: 0, restarts: 0 }, ...extra });
  const fitted = { set_by: 'wwv', wwv: { fix: true, age_s: 60, stale: false }, gps: { available: true, fresh: true, fix: true, sats: 8, source: 'pps' } };
  it('a fitted clock draws clock and GPS; fitted:false on the clock draws neither; on GPS alone only the GPS goes', () => {
    const st = (h: object, scanner = true) => stripParts(h as never, radioState(null, h as never), scanner).map((p) => p.key);
    expect(st(health(fitted))).toEqual(['clock', 'gps', 'health']);
    expect(st(health({ set_by: 'none', fitted: false, why: 'x' }))).toEqual(['health']);
    expect(st(health({ ...fitted, gps: { available: false, fitted: false } }))).toEqual(['clock', 'health']);
    const parts = stripParts(health({ set_by: 'none', fitted: false }) as never, radioState(null, null));
    expect(parts.some((p) => p.bad)).toBe(false);
  });
  it('with no scanner fitted the scanner log is not read into the strip', () => {
    const h = health(fitted, { health: undefined });
    expect(stripParts(h as never, radioState(null, h as never), true).map((p) => p.text).join('|')).toMatch(/scanner running/);
    expect(stripParts(h as never, radioState(null, h as never), false).map((p) => p.text).join('|')).not.toMatch(/scanner/);
  });
});

describe('the small fixes', () => {
  it('from_s rounds to milliseconds: no float tail, at most 16 characters', () => {
    expect(roundS(76.80000000000001)).toBe(76.8);
    expect(roundS(30 + 30 + 16.8)).toBe(76.8);
    expect(String(roundS(0.1 + 0.2))).toBe('0.3');
    expect(String(roundS(1 / 3)).length).toBeLessThanOrEqual(16);
  });
  it("the data store row says the core's why when it gives one, and never a path", () => {
    expect(storeRow(null).value).toBe(t('set.not-set'));
    expect(storeRow(null, { store_why: 'no data store is set on this station' }).value).toBe(t('set-store.not-set.why', { why: 'no data store is set on this station' }));
    expect(storeRow({ set: false, why: 'this station keeps its records on its own disk' }).value).toBe(t('set-store.not-set.why', { why: 'this station keeps its records on its own disk' }));
    expect(storeRow({ mounted: true }).value).toBe(expectedSheetText('set-store.mounted'));
    expect(storeRow({ mounted: false, why: 'drive missing' }).value).toBe(t('set-store.not-mounted.why', { why: 'drive missing' }));
    expect(storeRow(null, { store_why: 'unreadable at /srv/x/y' }).value).not.toMatch(/\/srv/);
  });
  it('a channel the table of record holds in two services is two rows with two keys', () => {
    const rows = channelRows({ ok: true, channels: [{ name: 'CH-A', service: 'svc1' }, { name: 'CH-A', service: 'svc2' }, { name: 'CH-B', service: 'svc1' }] });
    expect(rows.map((r) => r.service)).toEqual(['svc1', 'svc2', 'svc1']);
    expect(new Set(rows.map((r) => r.id)).size).toBe(3);
  });
  it("TUNER's label names the transmit radio from radios[], any name", () => {
    expect(txRadioLabel({ ok: true, radios: [{ radio: 'head1', transmit: true, channel: 'PRAC-NET:2', state: 'parked' }] })).toEqual({ radio: 'head1', label: 'PRAC-NET:2', state: 'parked' });
    expect(txRadioLabel({ ok: true, radios: [{ radio: 'scan1', transmit: false, channel: 'X' }] })).toBeNull();
  });
});
