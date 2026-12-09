// W3 review N6: BBS-SETUP's number ranges are the core's own (bbs.cpp:342-370 at 76390b1; see
// fields.ts), and the stub refuses exactly what the core refuses.
import { t } from '../../sheet';
import { describe, expect, it } from 'vitest';
import { StubCore } from '../../core/stub';
import { BBS_FIELDS, parseField } from './fields';

const field = (key: string) => BBS_FIELDS.find((f) => f.key === key)!;
const takes = (key: string, v: string) => parseField(field(key), v).ok;

/** key: [taken], [refused], from the core's bbs_set checks. */
const CORE: Record<string, [string[], string[]]> = {
  ack_delay_ms: [['0', '600000'], ['600001']],
  max_errors: [['0', '100'], ['101', '1000']],
  zee_max_bytes: [['0', '256', '8192'], ['1', '255', '8193']],
  data_rate_bps: [['50', '9600'], ['0', '49', '9601', '100000']],
  duty_s: [['5', '3600'], ['0', '4', '3601']],
  purge_days: [['1', '3650'], ['0', '3651']],
  auto_mark_days: [['0', '3650'], ['3651']],
  auto_per_hour: [['0', '120'], ['121', '1000']],
};

describe('W3 N6: BBS-SETUP takes exactly the core\'s ranges', () => {
  it('every number field is listed here, with the core\'s range', () => {
    expect(BBS_FIELDS.filter((f) => f.kind === 'num').map((f) => f.key).sort()).toEqual(Object.keys(CORE).sort());
  });
  for (const [key, [ok, no]] of Object.entries(CORE)) {
    it(`${key}: takes ${ok.join(', ')}; refuses ${no.join(', ')}`, () => {
      for (const v of ok) expect(takes(key, v), `${key}=${v}`).toBe(true);
      for (const v of no) expect(takes(key, v), `${key}=${v}`).toBe(false);
    });
    it(`${key}: the stub core agrees`, () => {
      for (const v of ok) expect(new StubCore().handle({ cmd: 'bbs_set', [key]: v }).ok, `${key}=${v}`).toBe(true);
      for (const v of no) expect(new StubCore().handle({ cmd: 'bbs_set', [key]: v }).ok, `${key}=${v}`).toBe(false);
    });
  }
  it('zee_max_bytes names 0 in its refusal', () => {
    expect(parseField(field('zee_max_bytes'), '100')).toEqual({ ok: false, why: t('bbs-parse.range-or-zero', { label: t('bbs-field.zee_max_bytes'), min: 256, max: 8192 }) });
    expect(parseField(field('max_errors'), '101')).toEqual({ ok: false, why: t('bbs-parse.range', { label: t('bbs-field.max_errors'), min: 0, max: 100 }) });
  });
});
