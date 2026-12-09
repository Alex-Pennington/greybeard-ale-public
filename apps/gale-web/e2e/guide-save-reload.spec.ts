import { expect, test } from '@playwright/test';
import { openStub, yes } from './helpers';
import { expectEntry } from './sheet';

test('GUIDE keeps an edit made while an earlier page save is pending', async ({ page }) => {
  await openStub(page);
  await page.keyboard.press('F8');
  await page.keyboard.press('?');
  await expect(page.getByTestId('guide-page')).toHaveAttribute('data-page', 'MAIN');
  await page.keyboard.press('E');
  const editor = page.getByTestId('guide-editor-text');
  await expect(editor).toBeFocused();
  const original = await editor.inputValue();

  await page.evaluate(() => {
    type Request = (req: { cmd: string }, timeout?: number) => Promise<unknown>;
    const stub = (window as unknown as { __galeStub: { request: Request } }).__galeStub;
    const request = stub.request.bind(stub);
    let release!: () => void;
    const pending = new Promise<void>((resolve) => { release = resolve; });
    stub.request = async (req, timeout) => {
      if (req.cmd === 'guide_page_put') await pending;
      return request(req, timeout);
    };
    document.addEventListener('release-guide-save', release, { once: true });
  });

  await editor.fill(original.replace(/^TITLE .*$/m, 'TITLE First guide edit'));
  await editor.press('Control+Enter');
  await yes(page);
  const newer = original.replace(/^TITLE .*$/m, 'TITLE Second guide edit');
  await editor.fill(newer);
  await page.evaluate(() => document.dispatchEvent(new Event('release-guide-save')));
  await expectEntry(page.getByTestId('help-line'), 'guide-acts.put-done', { id: 'MAIN', result: 'replaced' });
  await expect(editor).toHaveValue(newer);

  await editor.press('Control+Enter');
  await yes(page);
  await expect(editor).toHaveCount(0);
  await expect(page.getByTestId('guide-page')).toContainText('Second guide edit');
});
