// Alex, 2026-11-26, at Gangleri's terminal: every frequency the station knows has a channel
// indicator, and frequencies show only in the CHANNELS editor. The walk of Gangleri's screens
// found two gale-web gaps behind that rule:
//  - MAIN's core log line (and ACTIVITY, and a message's events) drew the core's text as it came,
//    and the core logs a capture's file name, which carries the engine's <dial>kHz tag;
//  - CAPTURES listed the MELPe voice decodes written beside a recording (<capture>.m110a.melpe2400)
//    as recordings of their own with no channel, OPEN, "being written, or cut off".
// Dials below are made up (1111.0 kHz and the like), as in settings.test.tsx.
import { describe, expect, it } from 'vitest';
import { freqTokenNotShown, hideFreqs } from '../../core/paths';
import { logLineText } from './panels';
import { activityLine } from '../msg/Activity';
import { captureRows, derivedFrom } from '../radio/Captures';

const LEAK = /1111|2222|kHz/;

describe('no frequency in the core\'s own text', () => {
  it('hideFreqs takes out each word that holds a frequency and keeps the rest', () => {
    expect(hideFreqs('20261126T101010Z_1111.0kHz.modems.json lists no payload files'))
      .toBe(`${freqTokenNotShown()} lists no payload files`);
    expect(hideFreqs('tuned 2222.5 kHz then 1111000 Hz')).not.toMatch(LEAK);
    expect(hideFreqs('queued ROUTINE for AAM492 at 261200Z')).toBe('queued ROUTINE for AAM492 at 261200Z');
    expect(hideFreqs('')).toBe('');
    expect(hideFreqs('dial 1111.0kHz and 2222 MHz')).toBe(`dial ${freqTokenNotShown()} and ${freqTokenNotShown()}`);
  });
  it('hideFreqs keeps what only looks like a number (independent review, 2026-11-26)', () => {
    for (const t of ['20261126-0042', 'M-0000123456', 'serial 1234567', '4096 bytes', 'at 1795600000',
      'took 0.1234 s', '100.0%', 'SNR 3.141 dB', 'DEC-0a1b2c3d4e5f', 'AAM491-17']) expect(hideFreqs(t), t).toBe(t);
    expect(hideFreqs(undefined)).toBe('');
  });
  it('MAIN\'s core log line hides a capture file name', () => {
    const line = logLineText({ ts: 1795600000, id: '', text: '20261126T101010Z_1111.0kHz.modems.json lists no payload files' });
    expect(line).not.toMatch(LEAK);
    expect(line).toMatch(/lists no payload files$/);
  });
  it('ACTIVITY hides it too', () => {
    const line = activityLine({ seq: 1, ts: 1795600000, text: 'capture 20261126T101010Z_2222.0kHz closed' }, 'app');
    expect(line).not.toMatch(LEAK);
    expect(line).toMatch(/capture .* closed$/);
    const ids = activityLine({ seq: 2, ts: 1795600000, id: 'M-0000123456', text: 'queued 20261126-0042 serial 1234567, 4096 bytes, SNR 3.141 dB' }, 'msg');
    expect(ids).toMatch(/M-0000123456  queued 20261126-0042 serial 1234567, 4096 bytes, SNR 3\.141 dB$/);
  });
});

describe('CAPTURES: a voice decode beside a recording', () => {
  const parent = { name: '20261126T101010Z_1111.0kHz', start: 1795600000, seconds: 30, trigger: 'voice', channel: 'TVG', open: false };
  const derived = { name: '20261126T101010Z_1111.0kHz.m110a.melpe2400', size: 10, open: true };
  it('derivedFrom names the recording a decode was made from', () => {
    expect(derivedFrom('20261126T101010Z_1111.0kHz.m110a.melpe2400')).toBe('20261126T101010Z_1111.0kHz');
    expect(derivedFrom('20261126T101010Z_1111.0kHz.m110d.melpe600.wav')).toBe('20261126T101010Z_1111.0kHz');
    expect(derivedFrom('20261126T101010Z_1111.0kHz.m11.melpe1200')).toBe('20261126T101010Z_1111.0kHz');
    expect(derivedFrom('20261126T101010Z_1111.0kHz.m1.melpe2400.wav')).toBe('20261126T101010Z_1111.0kHz');
    expect(derivedFrom('20261126T101010Z_1111.0kHz.m19.melpe600.wav')).toBe('20261126T101010Z_1111.0kHz');
    expect(derivedFrom('20261126T101010Z_1111.0kHz')).toBeNull();
    expect(derivedFrom('20261126T101010Z_1111.0kHz.wav')).toBeNull();
    expect(derivedFrom(undefined)).toBeNull();
  });
  it('takes its recording\'s channel, is not OPEN, and says what it is', () => {
    const rows = captureRows({ captures: [derived, parent] });
    expect(rows[0].channel).toBe('TVG');
    expect(rows[0].open).toBe(false);
    expect(rows[0].decodeOf).toBe(true);
    expect(rows[1].decodeOf).toBeUndefined();
    expect(JSON.stringify(rows)).not.toMatch(LEAK);
  });
  it('a decode whose recording is not in the list keeps no channel, and is still not OPEN', () => {
    const rows = captureRows({ captures: [derived] });
    expect(rows[0].channel).toBeUndefined();
    expect(rows[0].open).toBe(false);
    expect(rows[0].decodeOf).toBe(true);
  });
  it('a channel the core gave a decode is kept', () => {
    const rows = captureRows({ captures: [{ ...derived, channel: 'M037' }, parent] });
    expect(rows[0].channel).toBe('M037');
  });
});
