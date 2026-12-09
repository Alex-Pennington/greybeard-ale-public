import { expect, test } from '@playwright/test';
import { openStub, yes } from './helpers';

test('CHANNELS keeps a new edit when the previous save finishes', async ({ page }) => {
  await openStub(page);
  await page.keyboard.press('F8');
  await page.keyboard.press('x');
  await page.keyboard.press('c');
  const row = page.getByTestId(/^channels-row-/).filter({ hasText: 'PRAC-B' });
  await row.click();
  await page.keyboard.press('Enter');

  await page.evaluate(() => {
    const stub = (window as unknown as { __galeStub: { request: (req: { cmd: string }, timeout?: number) => Promise<unknown> } }).__galeStub;
    const request = stub.request.bind(stub);
    let release!: () => void;
    const pending = new Promise<void>((resolve) => { release = resolve; });
    stub.request = async (req, timeout) => {
      if (req.cmd === 'channel_put') await pending;
      return request(req, timeout);
    };
    document.addEventListener('release-channel-save', release, { once: true });
  });

  const label = page.getByTestId('f-label');
  await label.fill('first-label');
  await label.press('Enter');
  await yes(page);
  await expect(page.getByTestId('confirm')).toHaveCount(0);
  await label.fill('second-label');
  await page.evaluate(() => document.dispatchEvent(new Event('release-channel-save')));

  await expect(row).toContainText('FIRST-LABEL');
  await expect(label).toHaveValue('second-label');
  await label.press('Enter');
  await yes(page);
  await expect(row).toContainText('SECOND-LABEL');
  await expect(label).toHaveCount(0);
});
