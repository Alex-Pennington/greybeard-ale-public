// The protected confirm in a real browser.
//
// How the walk tells trusted from synthetic keys: page.keyboard.press() goes through the
// Chrome DevTools Protocol's Input.dispatchKeyEvent, which feeds the browser's own input
// pipeline, the same path a physical keyboard takes. The page sees event.isTrusted === true.
// page.dispatchEvent() and element.dispatchEvent(new KeyboardEvent(...)) inside the page are
// script-made events, and the browser marks them isTrusted === false. So keyboard.press stands
// in for the operator's hand, and dispatchEvent for anything a page script could forge. On the
// appliance no DevTools port is open (spec section 6 kiosk flags), so nothing but the keyboard
// can make a trusted key.
import { expect, test, type Page } from '@playwright/test';
import { openStub, stubCalls } from './helpers';
import { expectEntry, lead, pattern, words } from './sheet';

/** The confirm panel's line that shows entry `tag`. */
const line = (page: Page, tag: string) => page.locator(`[data-testid="confirm-line"][data-text-id="${tag}"]`);

async function openDev(page: Page) {
  await openStub(page, '&screen=DEV-CONFIRM');
  await expect(page.getByTestId('screen-DEV-CONFIRM')).toBeVisible();
}

async function ask(page: Page, key: 'X' | 'T') {
  await page.keyboard.press(key);
  await expect(page.getByTestId('confirm')).toBeFocused();
  await page.waitForTimeout(400); // past the 300 ms arm time
}

test('a click on Yes cannot confirm a protected act', async ({ page }) => {
  await openDev(page);
  await ask(page, 'X');
  await page.getByTestId('confirm-yes').click();
  await expectEntry(page.getByTestId('confirm-flash'), 'confirm.press-y');
  await expect(page.getByTestId('confirm')).toBeVisible();
  expect(await stubCalls(page, 'mark_all')).toBe(0);
});

test('a synthetic y (dispatchEvent, isTrusted false) cannot confirm', async ({ page }) => {
  await openDev(page);
  await ask(page, 'X');
  const trusted = await page.evaluate(() => {
    const panel = document.querySelector('[data-testid="confirm"]')!;
    const ev = new KeyboardEvent('keydown', { key: 'y', code: 'KeyY', bubbles: true, cancelable: true });
    panel.dispatchEvent(ev);
    window.dispatchEvent(new KeyboardEvent('keydown', { key: 'y', bubbles: true }));
    return ev.isTrusted;
  });
  expect(trusted).toBe(false);
  await page.getByTestId('confirm').dispatchEvent('keydown', { key: 'y' });
  await expectEntry(page.getByTestId('confirm-flash'), 'confirm.press-y');
  await expect(page.getByTestId('confirm')).toBeVisible();
  expect(await stubCalls(page, 'mark_all')).toBe(0);
});

test('a trusted keyboard y confirms, once', async ({ page }) => {
  await openDev(page);
  await ask(page, 'X');
  await page.evaluate(() => {
    window.addEventListener('keydown', (e) => {
      (window as unknown as { __trusted: boolean }).__trusted = e.isTrusted;
    }, { capture: true, once: true });
  });
  await page.keyboard.press('y');
  expect(await page.evaluate(() => (window as unknown as { __trusted: boolean }).__trusted)).toBe(true);
  await expect(page.getByTestId('confirm')).toHaveCount(0);
  await expectEntry(page.getByTestId('help-line'), 'dev-confirm.marked', { n: 3 });
  expect(await stubCalls(page, 'mark_all')).toBe(1);
});

test('Enter on the default does nothing; Esc and right click answer No', async ({ page }) => {
  await openDev(page);
  await ask(page, 'X');
  await page.keyboard.press('Enter');
  await expect(page.getByTestId('confirm')).toHaveCount(0);
  await ask(page, 'X');
  await page.keyboard.press('Escape');
  await expect(page.getByTestId('confirm')).toHaveCount(0);
  await expect(page.getByTestId('screen-id')).toHaveText('DEV-CONFIRM');
  await ask(page, 'X');
  await page.mouse.click(600, 300, { button: 'right' });
  await expect(page.getByTestId('confirm')).toHaveCount(0);
  await expect(page.getByTestId('screen-id')).toHaveText('DEV-CONFIRM');
  expect(await stubCalls(page, 'mark_all')).toBe(0);
});

test('a y typed ahead of the question is dropped', async ({ page }) => {
  await openDev(page);
  await page.keyboard.press('X');
  await page.keyboard.press('y'); // on its way before the panel is armed
  await expect(page.getByTestId('confirm')).toBeVisible();
  await page.waitForTimeout(400);
  expect(await stubCalls(page, 'mark_all')).toBe(0);
  await page.keyboard.press('y');
  await expect(page.getByTestId('confirm')).toHaveCount(0);
  // The act runs once the store is read again after the y (W4 review B1).
  await expect.poll(() => stubCalls(page, 'mark_all')).toBe(1);
});

test('a held y (autorepeat) does not confirm', async ({ page }) => {
  await openDev(page);
  await page.keyboard.press('X');
  await page.keyboard.down('y');
  await page.waitForTimeout(400);
  await page.keyboard.down('y'); // a second down without an up is an autorepeat
  await page.keyboard.up('y');
  await expect(page.getByTestId('confirm')).toBeVisible();
  expect(await stubCalls(page, 'mark_all')).toBe(0);
});

test('the route is asked again after the y: a changed route sends nothing', async ({ page }) => {
  await openDev(page);
  await ask(page, 'T');
  await expect(line(page, 'gate.wav-queued')).toHaveText(words('gate.wav-queued'));
  await expect(line(page, 'gate.will-key')).toHaveCount(0);
  await expect(page.getByTestId('confirm')).not.toContainText(lead('gate.will-key').trim());
  await page.evaluate(() => {
    (window as unknown as { __galeStub: { core: { modem: string } } }).__galeStub.core.modem = 'loopback';
  });
  await page.keyboard.press('y');
  await expect(page.getByTestId('help-line')).toHaveText(pattern('confirm.route-changed'));
  // gale-key: written before the question; the changed route keys nothing.
  expect(await stubCalls(page, 'retransmit')).toBe(1);
  expect(await stubCalls(page, 'key_confirm')).toBe(0);
});

test('a protected act is refused while the core is down', async ({ page }) => {
  await openDev(page);
  await page.evaluate(() => (window as unknown as { __galeStub: { setDown(d: boolean): void } }).__galeStub.setDown(true));
  await page.keyboard.press('X');
  await expect(page.getByTestId('confirm')).toHaveCount(0);
  await expectEntry(page.getByTestId('help-line'), 'refuse.down');
});

test('on loopback the confirm says practice, nothing on the air', async ({ page }) => {
  await openDev(page);
  await page.evaluate(() => {
    (window as unknown as { __galeStub: { core: { modem: string } } }).__galeStub.core.modem = 'loopback';
  });
  await ask(page, 'T');
  await expect(line(page, 'gate.loopback')).toHaveText(words('gate.loopback'));
  await expect(line(page, 'gate.will-key')).toHaveCount(0);
  await expect(line(page, 'gate.controller-keys')).toHaveCount(0);
});
