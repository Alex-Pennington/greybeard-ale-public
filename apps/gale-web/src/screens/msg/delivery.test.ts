import { t } from '../../sheet';
import { describe, expect, it } from 'vitest';
import { inStateText, type MsgRow } from './rows';

describe('delivery labels', () => {
  it.each<[Partial<MsgRow>, () => string]>([
    [{ state: 'FWDQ', delivery_state: 'forward_queued', delivered: false }, () => t('delivery-forward_queued')],
    [{ state: 'HOPRCPT', delivery_state: 'next_hop_receipted', delivered: false }, () => t('delivery-next_hop_receipted')],
    [{ state: 'READ', delivery_state: 'unconfirmed', delivered: false }, () => t('in-state.delivery', {
      workflow: t('in-state', { word: t('in-state-READ'), state: 'READ' }),
      delivery: t('delivery-unconfirmed'),
    })],
    [{ state: 'NEW', delivery_state: 'unconfirmed', delivered: true }, () => t('delivery-delivered')],
    [{ state: 'DELIV', delivered: false }, () => t('delivery-unconfirmed')],
    [{ state: 'DELIV' }, () => t('delivery-unconfirmed')],
  ])('renders the expected delivery label for %j', (row, label) => {
    expect(inStateText({ id: 'test', ...row })).toBe(label());
  });
});
