// N8: gale-term's field_secret, mirrored.
import { describe, expect, it } from 'vitest';
import { fieldSecret, scrub } from './secrets';

describe('fieldSecret', () => {
  it('secret: true, a frequency or passphrase check, key or as=', () => {
    expect(fieldSecret({ key: 'a', secret: true })).toBe(true);
    expect(fieldSecret({ key: 'a', check: 'frequency' })).toBe(true);
    expect(fieldSecret({ key: 'a', check: 'Passphrase' })).toBe(true);
    expect(fieldSecret({ key: 'frequency' })).toBe(true);
    expect(fieldSecret({ key: 'passphrase' })).toBe(true);
    expect(fieldSecret({ key: 'a', as: 'frequency' })).toBe(true);
    expect(fieldSecret({ key: 'a', _as: 'passphrase' })).toBe(true);
    expect(fieldSecret({ key: 'a', _blind: true })).toBe(true);
  });
  it('again= of a secret field is secret; of an ordinary one is not', () => {
    const fields = [{ key: 'pass', check: 'passphrase' }, { key: 'pass2', again: 'pass' }, { key: 'name' }, { key: 'name2', again: 'name' }];
    expect(fieldSecret(fields[1], fields)).toBe(true);
    expect(fieldSecret(fields[3], fields)).toBe(false);
  });
  it('the label is never read: "Frequency note" with no flag is ordinary', () => {
    expect(fieldSecret({ key: 'note', label: 'Frequency note' } as never)).toBe(false);
    expect(fieldSecret({ key: 'a', secret: 'true' })).toBe(false);
  });
  it('an again= loop terminates', () => {
    const fields = [{ key: 'a', again: 'b' }, { key: 'b', again: 'a' }];
    expect(fieldSecret(fields[0], fields)).toBe(false);
  });
  it('scrub keeps the secret flag (it hides nothing itself) and drops hidden values', () => {
    expect(scrub({ fields: [{ key: 'x', secret: true, frequency: 'x', secret_value: 'x' }] })).toEqual({ fields: [{ key: 'x', secret: true }] });
    expect(scrub({ secret: 'text' })).toEqual({});
  });
  it('scrub drops every key a frequency could hide in: freq, hz, khz (the radio side, 80f5721)', () => {
    expect(scrub({ channel: 'NET-A', khz: 1, last_khz: 2, dial_hz: 3, Freq: 4, scanner: { channels_khz: [1], window: 2 } }))
      .toEqual({ channel: 'NET-A', scanner: { window: 2 } });
  });
  it("scrub keeps channel_put's frequency_changed only as a yes or no, never a value (18d33ed)", () => {
    expect(scrub({ ok: true, name: 'PRAC-A', frequency_changed: true })).toEqual({ ok: true, name: 'PRAC-A', frequency_changed: true });
    expect(scrub({ frequency_changed: 1111000 })).toEqual({});
    expect(scrub({ frequency_changed: '1111 kHz' })).toEqual({});
  });
});
