import { expect, test } from '@playwright/test';
import { openStub, yes } from './helpers';
import { expectEntry } from './sheet';

test('COMPOSE retains a newer draft while sending the captured message', async ({ page }) => {
  await openStub(page);
  await page.keyboard.press('c');
  await page.getByTestId('f-to_station').fill('PRAC-TWO');
  await page.getByTestId('f-subject').fill('FIRST DRAFT');
  const body = page.getByTestId('f-text');
  await body.fill('Originally submitted');
  await page.evaluate(() => {
    type Request = (req: { cmd: string }, timeout?: number) => Promise<unknown>;
    const stub = (window as unknown as { __galeStub: { request: Request } }).__galeStub;
    const request = stub.request.bind(stub);
    stub.request = (req, timeout) => {
      if (req.cmd !== 'compose_send') return request(req, timeout);
      document.body.dataset.composeWritePending = 'true';
      return new Promise((resolve) => {
        document.addEventListener('release-compose-write', () => {
          resolve(request(req, timeout));
        }, { once: true });
      });
    };
  });

  await body.press('Control+Enter');
  await expect(page.locator('body')).toHaveAttribute('data-compose-write-pending', 'true');
  await expect(page.getByTestId('confirm')).toHaveCount(0);
  await body.fill('Edited during the write');
  await page.evaluate(() => document.dispatchEvent(new Event('release-compose-write')));
  await expectEntry(page.getByTestId('confirm-question'), 'send-question');
  await expect(body).toHaveValue('Edited during the write');
  await yes(page);
  await expect(body).toHaveValue('Edited during the write');

  const writes = await page.evaluate(() => {
    const stub = (window as unknown as { __galeStub: { core: { calls: Record<string, unknown>[] } } }).__galeStub;
    return stub.core.calls.filter((call) => call.cmd === 'compose_send')
      .map(({ subj, remarks }) => ({ subj, remarks }));
  });
  expect(writes).toEqual([{ subj: 'FIRST DRAFT', remarks: 'Originally submitted' }]);
});
