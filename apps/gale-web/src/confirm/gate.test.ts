import { describe, expect, it } from 'vitest';
import { burstRoute, controllerKeys, CONTROLLER_ROUTE, controllerSendsOnly, keyingLine, loopbackPractice, sendRoute, trainingRefused, wavQueued } from './gate';

describe('burstRoute: the pinned gale-tx WAV route or loopback, never in training', () => {
  it('takes the gale-tx burst route and loopback', () => {
    expect(burstRoute({ ok: true, modem: 'greybeard-ale 110A 600S via gale-tx' })).toEqual({ ok: true, modem: 'greybeard-ale 110A 600S via gale-tx' });
    expect(burstRoute({ ok: true, modem: 'loopback' }).ok).toBe(true);
    expect(burstRoute({ ok: true, modem: 'loopback AAM491,AAM492' }).ok).toBe(true);
  });
  it('refuses any other route, and none named', () => {
    expect(burstRoute({ ok: true, modem: 'STANAG 5066 node' }).ok).toBe(false);
    expect(burstRoute({ ok: true, modem: 'greybeard-ale 110A 600S via gale-tx extra' }).ok).toBe(false);
    expect(burstRoute({ ok: true }).ok).toBe(false);
  });
  it('refuses in training, whatever the route', () => {
    expect(burstRoute({ ok: true, training: true, modem: 'loopback' })).toEqual({ ok: false, why: trainingRefused() });
  });
  it('refuses when status cannot be read', () => {
    expect(burstRoute({ ok: false, error: 'core down' }).ok).toBe(false);
    expect(burstRoute(null).ok).toBe(false);
  });
});

describe('keyingLine: a confirm never says the radio is keyed on a route that does not key', () => {
  it('the pinned gale-tx route queues WAV and says the radio is not keyed', () => {
    expect(keyingLine('greybeard-ale 110A 600S via gale-tx')).toBe(wavQueued());
  });
  it('loopback says practice, nothing on the air', () => {
    expect(keyingLine('loopback')).toBe(loopbackPractice());
    expect(keyingLine('loopback AAM491,AAM492')).toBe(loopbackPractice());
  });
  it('"This will key the radio" is unreachable: every route burstRoute offers gets another line', () => {
    const routes = ['greybeard-ale 110A 600S via gale-tx', 'greybeard-ale 110A 2400S via gale-tx', 'loopback', 'loopback AAM491,AAM492',
      'STANAG 5066 node', 'appendix-a modem', '', 'greybeard-ale 110A 600S via gale-tx extra'];
    for (const modem of routes) {
      const g = burstRoute({ ok: true, modem });
      if (g.ok) expect(keyingLine(g.modem), modem).not.toMatch(/key the radio/);
      else expect(keyingLine(modem), modem).toMatch(/^This will key the radio on /);
    }
    expect(routes.some((m) => burstRoute({ ok: true, modem: m }).ok && /key the radio/.test(keyingLine(m)))).toBe(false);
  });
});

describe('only the exact loopback route counts (M18)', () => {
  it('lookalikes are refused', () => {
    for (const modem of ['loopbacks', 'xloopback', ' loopback', 'LOOPBACK', 'Loopback', 'loopback\tAAM491', 'loopback-pair']) {
      expect(burstRoute({ ok: true, modem }).ok, JSON.stringify(modem)).toBe(false);
    }
  });
  it('"loopback" and "loopback " with its pair are taken', () => {
    expect(burstRoute({ ok: true, modem: 'loopback' }).ok).toBe(true);
    expect(burstRoute({ ok: true, modem: 'loopback AAM491,AAM492' }).ok).toBe(true);
  });
});

describe("sendRoute: the station controller's SIS route, exactly, for a send through the y dialog (roadmap #18, D11)", () => {
  it("takes the core's controller route name, and everything burstRoute takes", () => {
    expect(sendRoute({ ok: true, modem: CONTROLLER_ROUTE })).toEqual({ ok: true, modem: CONTROLLER_ROUTE });
    expect(sendRoute({ ok: true, modem: 'greybeard-ale 110A 600S via gale-tx' }).ok).toBe(true);
    expect(sendRoute({ ok: true, modem: 'loopback' }).ok).toBe(true);
  });
  it('the name is the one the core gives (appliance-core greybeard_modem.cpp describe())', () => {
    expect(CONTROLLER_ROUTE).toBe('greybeard-ale station controller over STANAG 5066 SIS (frames to the outbox)');
  });
  it('a near miss is refused: never a substring, a prefix or another case', () => {
    for (const modem of [
      CONTROLLER_ROUTE + ' ', ' ' + CONTROLLER_ROUTE, CONTROLLER_ROUTE + 'x', CONTROLLER_ROUTE.slice(0, -1), CONTROLLER_ROUTE.toUpperCase(),
      'greybeard-ale station controller over STANAG 5066 SIS', 'station controller over STANAG 5066 SIS (frames to the outbox)',
      'greybeard-ale station controller over STANAG 5066 SIS (frames to the outbox) via gale-tx', 'STANAG 5066 node',
      CONTROLLER_ROUTE.replace(' SIS ', '  SIS '),
    ]) {
      expect(sendRoute({ ok: true, modem }).ok, JSON.stringify(modem)).toBe(false);
    }
  });
  it('never in training, and not when status cannot be read', () => {
    expect(sendRoute({ ok: true, training: true, modem: CONTROLLER_ROUTE })).toEqual({ ok: false, why: trainingRefused() });
    expect(sendRoute({ ok: false, error: 'core down' }).ok).toBe(false);
    expect(sendRoute(null).ok).toBe(false);
  });
  it('burstRoute, the gate of every other traffic act, still refuses it, and says why', () => {
    expect(burstRoute({ ok: true, modem: CONTROLLER_ROUTE })).toEqual({ ok: false, why: controllerSendsOnly() });
  });
  it("its keying line says the radio is keyed, and only after the y", () => {
    expect(keyingLine(CONTROLLER_ROUTE)).toBe(controllerKeys());
    expect(controllerKeys()).toMatch(/On your y/);
    expect(controllerKeys()).toMatch(/Nothing is keyed before the y\.$/);
  });
});
