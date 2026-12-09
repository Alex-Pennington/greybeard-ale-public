import { expect, test } from '@playwright/test';
import { openStub, yes } from './helpers';
import { expectEntryLike } from './sheet';

test('KEYS keeps new fingerprint input while the earlier acceptance finishes', async ({ page }) => {
  await openStub(page);
  await page.keyboard.press('F8');
  await page.keyboard.press('j');
  await page.getByTestId('keys-list-row-0').click();
  await page.keyboard.press('a');
  const field = page.getByTestId('f-fingerprint');
  await expect(field).toBeFocused();
  await page.keyboard.type('m2nx 7qpl 4trs 9wyz');
  await page.getByTestId('f-how').selectOption('in person');

  await page.evaluate(() => {
    type Request = (req: { cmd: string }, timeout?: number) => Promise<unknown>;
    const stub = (window as unknown as { __galeStub: { request: Request } }).__galeStub;
    const request = stub.request.bind(stub);
    let release!: () => void;
    const pending = new Promise<void>((resolve) => { release = resolve; });
    stub.request = async (req, timeout) => {
      if (req.cmd === 'keymaster_accept') await pending;
      return request(req, timeout);
    };
    document.addEventListener('release-card-save', release, { once: true });
  });

  await page.keyboard.press('Control+Enter');
  await yes(page);
  await field.focus();
  await page.keyboard.press('Control+A');
  await page.keyboard.type('7qpl');
  await page.evaluate(() => document.dispatchEvent(new Event('release-card-save')));
  await expectEntryLike(page.getByTestId('help-line'), 'keys-acts.accepted');
  await expect(field).toHaveValue('7QPL');
});
