import { expect, test } from '@playwright/test';
import { expectFrame, openStub } from './helpers';
import { words } from './sheet';

test('Inbox, Pending, Search and View distinguish forwarding, station receipt and addressee delivery', async ({ page }) => {
  await openStub(page);
  await expectFrame(page);
  await expect(page.getByTestId('main-signal')).toBeInViewport({ ratio: 1 });

  await page.evaluate(() => {
    const { core } = (window as unknown as { __galeStub: { core: { inbox: Record<string, unknown>[] } } }).__galeStub;
    const [queued, nextHop, unconfirmed] = core.inbox;
    queued.delivery_state = 'forward_queued';
    nextHop.delivery_state = 'next_hop_receipted';
    unconfirmed.delivery_state = 'unconfirmed';
    core.inbox.push({ ...queued, id: 'TEST-DELIVERED', record: 999, delivery_state: 'unconfirmed', delivered: true });
  });

  const [forward, nextHop, unconfirmed, delivered] = ['forward_queued', 'next_hop_receipted', 'unconfirmed', 'delivered'].map((k) => words(`delivery-${k}`));
  const labels = [forward, nextHop, unconfirmed, delivered];
  await page.keyboard.press('m');
  const inbox = page.getByTestId('screen-MSG-INBOX');
  for (const label of labels) await expect(inbox.getByRole('cell', { name: label, exact: label !== unconfirmed })).toBeVisible();
  await inbox.getByRole('cell', { name: nextHop, exact: true }).dblclick();
  await expect(page.getByTestId('view-state')).toHaveText(nextHop);
  await page.keyboard.press('Escape');
  await page.getByTestId('toggle-D').click();
  await expect(inbox.getByRole('cell', { name: delivered, exact: true })).toHaveCount(0);
  for (const label of labels.slice(0, 3)) await expect(inbox.getByRole('cell', { name: label })).toBeVisible();

  await page.keyboard.press('F8');
  await page.getByTestId('fkey-F4').click();
  const pending = page.getByTestId('screen-MSG-PENDING');
  await expect(pending.getByRole('cell', { name: forward })).toBeVisible();
  await expect(pending.getByRole('cell', { name: nextHop })).toBeVisible();

  await page.getByTestId('fkey-F6').click();
  await page.getByTestId('s-f-delivered').check();
  await page.getByTestId('action-Ctrl+Enter').click();
  await expect(page.getByTestId('search-row-0')).toContainText('TEST-DELIVERED');
  await expect(page.getByTestId('search-row-1')).toHaveCount(0);
  await page.getByTestId('search-row-0').dblclick();
  await expect(page.getByTestId('view-state')).toHaveText(delivered);
});
