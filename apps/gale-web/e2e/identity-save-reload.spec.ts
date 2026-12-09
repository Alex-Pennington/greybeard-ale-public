import { expect, test, type Page } from '@playwright/test';
import { openStub, yes } from './helpers';
import { expectEntry } from './sheet';

async function submit(page: Page, value: string) {
  const box = page.getByTestId('f-service-call');
  await box.fill(value);
  await box.press('Enter');
  await expectEntry(page.getByTestId('confirm-question'), 'act.type.set', { word: value });
  await page.keyboard.type(value);
  await page.keyboard.press('Enter');
  await yes(page);
  await expect(page.getByTestId('confirm')).toHaveCount(0);
}

test('identity keeps a newer edit when the startup save finishes', async ({ page }) => {
  await openStub(page, '&listen=1');
  await expect(page.getByTestId('f-service-call')).toBeVisible();
  await page.evaluate(() => {
    type Request = (req: { cmd: string }, timeout?: number) => Promise<unknown>;
    const stub = (window as unknown as { __galeStub: { request: Request } }).__galeStub;
    const request = stub.request.bind(stub);
    let release!: () => void;
    const pending = new Promise<void>((resolve) => { release = resolve; });
    stub.request = async (req, timeout) => {
      if (req.cmd === 'identity_set') await pending;
      return request(req, timeout);
    };
    document.addEventListener('release-identity-save', release, { once: true });
  });
  await submit(page, 'BENCHONE');
  const box = page.getByTestId('f-service-call');
  await box.fill('BENCHTWO');
  await page.evaluate(() => document.dispatchEvent(new Event('release-identity-save')));
  await expect(page.getByTestId('listen-only')).toHaveCount(0);
  await expect(box).toHaveValue('BENCHTWO');

  await submit(page, 'BENCHTWO');
  await expect(page.getByTestId('call-prompt')).toHaveCount(0);
});
