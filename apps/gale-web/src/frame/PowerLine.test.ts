import { expect, it } from 'vitest';
import { applyScreenRow } from '../sheet';
import { powerText } from './PowerLine';

it.each(['en', 'ste'])('shows UPS readings and the shutdown limit in %s', lang => {
  applyScreenRow('new:' + lang);
  expect(powerText({ state: 'no-ups' }, false)).toBeNull();
  expect(powerText({ state: 'no-ups' }, true)?.children).toBe('POWER: NO UPS');
  expect(powerText({ state: 'mains' }, false)?.children).toBe('POWER: MAINS');
  expect(powerText({ state: 'unknown' }, false)?.children).toBe('POWER: UNKNOWN');
  expect(powerText({ state: 'on-battery', charge_pct: 84, minutes_left: 23 }, false)?.children)
    .toBe('POWER: BATTERY 84 %, 23 MIN');
  expect(powerText({ state: 'shutting-down', shutdown_in_s: 100 }, false)?.children)
    .toBe('POWER: SHUTDOWN IN 1:40, NO NEW KEY');
});
