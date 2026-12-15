// W4 GUIDE against the stub core, by keyboard and mouse: ? and F1 on every screen draw the
// core's page for that screen id; the walkthrough, every page by id, see-also links and the next
// step; a page edited and put back in the Station layer, each after a trusted keyboard y.
import { expect, test, type Page } from '@playwright/test';
import { expectFrame, openStub, yes, openByRail } from './helpers';
import { expectEntry, literal, words } from './sheet';

const shown = (page: Page) => page.getByTestId('guide-page');
const calls = (page: Page, cmd: string) => page.evaluate((c) => (window as unknown as { __galeStub: { core: { calls: { cmd: string }[] } } }).__galeStub.core.calls
  .filter((x) => x.cmd === c).map(({ cmd: _c, ...f }) => f), cmd);

test('? on every Operate screen, and F1 by mouse, open the core\'s page for that screen id', async ({ page }) => {
  await openStub(page);
  for (const [k, sid] of [['m', 'MSG-INBOX'], ['o', 'MSG-OUTBOX'], ['i', 'STATION']] as const) {
    await page.keyboard.press('q');
    await page.keyboard.press(k);
    await expect(page.getByTestId('screen-id')).toHaveText(sid);
    await page.keyboard.press('?');
    await expect(page.getByTestId('screen-id')).toHaveText('guide');
    await expectFrame(page);
    expect((await calls(page, 'guide_help')).at(-1)).toEqual({ screen: sid });
    await expect(shown(page)).toBeVisible();
    await page.keyboard.press('Escape');
    await expect(page.getByTestId('screen-id')).toHaveText(sid);
  }
  await openByRail(page, 'MSG-COMPOSE');
  await page.getByTestId('fkey-F1').click();
  await expect(shown(page)).toHaveAttribute('data-page', 'MSG-COMPOSE');
  await page.getByTestId('guide-topic-type').click();
  await expect(shown(page)).toHaveAttribute('data-page', 'TYPE-GENADMIN_SIMPLE');
});

test('the walkthrough, the contents and see-also, by keyboard and mouse; n goes to the next step', async ({ page }) => {
  await openStub(page);
  await page.keyboard.press('?');
  // The next step's title and screen are the guide's (the stub core's pages); the rest is the sheet's.
  await expect(page.getByTestId('guide-next')).toHaveText(`${words('guide-next.label')}Show your card to your keymaster${words('guide-next.screen', { screen: 'FORM-CARD_SAVE' })}${words('guide-next.n')}${words('guide-next.goes')}`.replace(/\s+/g, ' ').trim());
  await page.getByTestId('guide-topic-start').click();
  await expectEntry(page.getByTestId('guide-step-SETUP').getByTestId('guide-steps-cell-done'), 'guide-steps.done');
  await page.getByTestId('guide-step-KEYS').dblclick();
  await expect(shown(page)).toHaveAttribute('data-page', 'FORM-KEY_OPEN');
  await page.keyboard.press('Escape');
  await page.keyboard.press('ArrowRight');
  await expect(page.getByTestId('guide-contents')).toBeVisible();
  // The contents arrive from the core (guide_list): wait for them before picking one.
  await expect(page.locator('[data-testid^="guide-entry-"]').first()).toBeVisible();
  await page.keyboard.press('Home');
  await page.keyboard.press('Enter');
  await expect(page.getByTestId('guide-opened')).toBeVisible();
  await page.keyboard.press('Escape');
  await page.getByTestId('guide-topic-screen').click();
  await expect(shown(page)).toHaveAttribute('data-page', 'MAIN');
  // A see-also link the core's MAIN page carries (SEE START TRAINING EMCON) opens its page.
  await page.getByTestId('guide-see-EMCON').click();
  await expect(shown(page)).toHaveAttribute('data-page', 'EMCON');
  await page.keyboard.press('n');
  await expect(shown(page)).toHaveAttribute('data-page', 'FORM-CARD_SAVE');
});

test('Station layer: E edits a page, Ctrl+Enter asks, a keyboard y writes it; R puts it back after a y', async ({ page }) => {
  await openStub(page);
  await page.keyboard.press('?');
  await expect(shown(page)).toHaveAttribute('data-page', 'MAIN');
  await expect(page.getByTestId('action-E')).toHaveCount(0);
  await page.keyboard.press('Escape');
  await page.keyboard.press('F8');
  await page.keyboard.press('?');
  await expect(shown(page)).toHaveAttribute('data-page', 'MAIN');
  await page.keyboard.press('E');
  const box = page.getByTestId('guide-editor-text');
  await expect(box).toBeFocused();
  const text = await box.inputValue();
  const title = /^TITLE (.*)$/m.exec(text)![1];
  await box.fill(text.replace(/^TITLE .*$/m, 'TITLE Practice title, edited on this box'));
  await page.keyboard.press('Control+Enter');
  await yes(page, new RegExp(`${literal(words('guide-acts.put-title', { want: 'MAIN' }))}[^]*${literal(words('guide-acts.put-question'))}`));
  // "replaced" is the core's result word.
  await expectEntry(page.getByTestId('help-line'), 'guide-acts.put-done', { id: 'MAIN', result: 'replaced' });
  await expect(shown(page)).toContainText('Practice title, edited on this box');
  expect(await calls(page, 'guide_page_put')).toHaveLength(1);
  await page.getByTestId('action-R').click();
  await yes(page, new RegExp(`${literal(words('guide-acts.reset-title', { want: 'MAIN' }))}[^]*${literal(words('guide-acts.reset-question'))}`));
  await expectEntry(page.getByTestId('help-line'), 'guide-acts.reset-done', { want: 'MAIN' });
  await expect(shown(page)).toContainText(title);
  // Back as built: R has nothing to put back, and asks nothing.
  await page.keyboard.press('R');
  await expectEntry(page.getByTestId('help-line'), 'guide-acts.reset-built-in', { want: 'MAIN' });
});

test('F1 opens both field guides from this station and returns to the same page', async ({ page }) => {
  await openStub(page);
  await page.keyboard.press('F1');
  await expect(shown(page)).toHaveAttribute('data-page', 'MAIN');
  for (const [key, file] of [['f', 'NIFOG-2.02-2025-01.pdf'], ['a', 'AUXFOG-1.1.pdf']]) {
    const url = new URL('/references/' + file, page.url()).href;
    const response = page.waitForResponse(url);
    await page.keyboard.press(key);
    await expect(page.getByTestId('guide-document')).toHaveAttribute('src', '/references/' + file);
    const pdf = await response;
    expect(pdf.status()).toBe(200);
    expect(pdf.headers()['content-type']).toBe('application/pdf');
    await page.keyboard.press('Escape');
    await expect(shown(page)).toHaveAttribute('data-page', 'MAIN');
  }
});
