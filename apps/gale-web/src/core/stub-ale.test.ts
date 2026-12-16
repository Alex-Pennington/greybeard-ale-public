import { expect, it } from 'vitest';
import { StubAle } from './stub-ale';

it('checks collective addresses and carries the kind only for collective calls', () => {
  let now = 0;
  const service = 'practice';
  const stub = new StubAle({ service, now: () => now, conn: () => 1, training: () => false, emcon: () => false, sendChannel: () => service });
  const prepare = (to: unknown, extra = {}) => stub.handle('ale_call_prepare', k => k === 'service' ? service : '', { to, ...extra });
  for (const [kind, addresses] of Object.entries({
    individual: ['A', 'A'.repeat(15)], group: ['B,A', 'AAA1,AAA2,AAA3,AAA4,AAA5,AAA6'],
    allcall: ['@?@', '@A@', '@1@,@B@'], anycall: ['@@?', '@@1', '@AB', '@@A,@B2'],
  })) for (const to of addresses) {
    const fields = kind === 'individual' ? {} : { call: kind };
    const p = prepare(to);
    expect(p.confirm).toEqual({ kind: 'ale_call', to, service, channel: service, control: 'local', ...fields });
    now += 600;
    const result = stub.handle('ale_call_confirm', k => k === 'confirm' ? 'Y' : String(p.prepare_id));
    expect(result).toEqual({ ok: true, kind: 'ale_call', claim: result.claim, to, service, channel: service, granted: true, ...fields });
    expect(stub.sent.at(-1)).toEqual({ cmd: 'claim', owner: 'core', service, kind: 'operator', to, channel: service, ...(kind === 'individual' ? {} : { confirmed: true }), ...fields });
    if (kind === 'individual') continue;
    for (const extra of [{ follow_on: 'data' }, { lqa_poll: true }, { lqa_select: 'Y' }])
      expect(prepare(to, extra).ok).toBe(false);
    expect(prepare(to, { amd: 'QST' }).confirm).toMatchObject({ ...fields, amd: 'QST' });
  }
  for (const to of [null, ['A','B'], '', 'a', 'A'.repeat(16), 'A?', '@@@', '?@?', '@A?', '@?B', '@??',
    'A,', ',A', 'A,,B', 'A, B', 'A,A', '@A@,@A@', 'A,@A@', '@A@,@@A', '@?@,@A@', '@@?,@AB',
    'A,B,C,D,E,F', 'AAA1,AAA2,AAA3,AAA4,AAA5,AAA6,B']) expect(prepare(to).ok).toBe(false);
});
