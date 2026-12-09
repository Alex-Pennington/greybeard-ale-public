import { t } from '../sheet';
import { describe, expect, it, vi } from 'vitest';
import { readAgain, readAgainNote } from './read-again';

describe('g, Read again (#28 item 6)', () => {
  it('says it read again, or what it could not read', () => {
    expect(readAgainNote('the plan', [{ ok: true }])).toEqual({ text: t('read-again.ok', { what: 'the plan' }), error: false });
    expect(readAgainNote('the plan', [null])).toEqual({ text: t('read-again.ok', { what: 'the plan' }), error: false });
    expect(readAgainNote('the book', [{ ok: true }, { ok: false, error: 'core down' }])).toEqual({ text: t('read-again.bad', { what: 'the book', error: 'core down' }), error: true });
  });
  it('says it once the reads are back', async () => {
    const say = vi.fn();
    await readAgain(say, 'the steps', [Promise.resolve({ ok: true })]);
    expect(say).toHaveBeenCalledWith(t('read-again.ok', { what: 'the steps' }), false);
  });
});
