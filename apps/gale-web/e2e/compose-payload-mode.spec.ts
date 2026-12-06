import { expect, test } from '@playwright/test';
import { expectFrame, openStub } from './helpers';
import { expectEntry, words } from './sheet';

test('Compose shows service payload modes at 1280×720 and writes the selected mode', async ({ page }) => {
  await openStub(page, '&screen=MSG-COMPOSE');
  const recipient = await page.evaluate(() => {
    type BookRow = { kind: string; service: string; call: string };
    const stub = (window as unknown as { __galeStub: { core: { settings: { book: BookRow[] } } } }).__galeStub;
    return stub.core.settings.book.find((row) => row.kind === 'station' && row.service === 'mars' && row.call)?.call ?? '';
  });
  expect(recipient).not.toBe('');
  await page.getByTestId('f-to_station').fill(recipient);
  const mode = page.getByTestId('f-payload-mode');
  await expect(mode).toBeVisible();
  await expectEntry(page.getByTestId('compose-payload-mode-label'), 'compose-payload-mode-label');
  await expect(mode.locator('option')).toHaveText(['600S', '75S', '75L']);
  await mode.selectOption('75S');
  await page.getByTestId('f-subject').fill('MODE CHECK');
  await page.getByTestId('f-text').fill('SYNTHETIC PAYLOAD');
  await page.getByTestId('f-text').press('Control+Enter');
  await expect(page.locator('[data-testid="confirm-line"][data-text-id="compose-ask-payload-mode"]')).toHaveText(words('compose-ask-payload-mode', { mode: '75S' }));
  await expectFrame(page);
});
