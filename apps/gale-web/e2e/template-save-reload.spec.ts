import { expect, test } from '@playwright/test';
import { openStub, yes } from './helpers';
import { expectEntryLike } from './sheet';

test('FORMS retains a template edited after confirmation', async ({ page }) => {
  await openStub(page);
  await page.keyboard.press('F8');
  await page.keyboard.press('f');
  const row = page.getByTestId('forms-list-row-0');
  await row.click();
  await page.keyboard.press('Shift+E');
  const editor = page.getByTestId('tpl-panel').getByTestId('f-template');
  await expect(editor).toBeVisible();
  const original = await editor.inputValue();

  await page.evaluate(() => {
    type Request = (req: { cmd: string }, timeout?: number) => Promise<unknown>;
    const stub = (window as unknown as { __galeStub: { request: Request } }).__galeStub;
    const request = stub.request.bind(stub);
    let release!: () => void;
    const pending = new Promise<void>((resolve) => { release = resolve; });
    stub.request = async (req, timeout) => {
      if (req.cmd === 'form_template_put') await pending;
      return request(req, timeout);
    };
    document.addEventListener('release-template-save', release, { once: true });
  });

  await editor.fill(original.replace(/^TITLE .*$/m, 'TITLE First edit'));
  await editor.press('Control+Enter');
  await yes(page);
  await expect(page.getByTestId('confirm')).toHaveCount(0);
  const newer = original.replace(/^TITLE .*$/m, 'TITLE Second edit');
  await editor.fill(newer);
  await page.evaluate(() => document.dispatchEvent(new Event('release-template-save')));
  await expectEntryLike(page.getByTestId('help-line'), 'forms-gates.put-done');
  await expect(editor).toHaveValue(newer);

  await editor.press('Control+Enter');
  await yes(page);
  await expect(editor).toHaveCount(0);
});
