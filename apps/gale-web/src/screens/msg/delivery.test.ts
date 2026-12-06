import { describe, expect, it } from 'vitest';
import { inStateText, type MsgRow } from './rows';

describe('delivery labels', () => {
  it.each<[Partial<MsgRow>, string]>([
    [{ state: 'FWDQ', delivery_state: 'forward_queued', delivered: false }, 'Queued for forwarding'],
    [{ state: 'HOPRCPT', delivery_state: 'next_hop_receipted', delivered: false }, 'Next hop receipted'],
    [{ state: 'READ', delivery_state: 'unconfirmed', delivered: false }, 'Read (READ) · Unconfirmed'],
    [{ state: 'NEW', delivery_state: 'unconfirmed', delivered: true }, 'Delivered'],
    [{ state: 'DELIV', delivered: false }, 'Unconfirmed'],
    [{ state: 'DELIV' }, 'Unconfirmed'],
  ])('renders %j as %s', (row, label) => {
    expect(inStateText({ id: 'test', ...row })).toBe(label);
  });
});
