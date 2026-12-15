// The frame walk (spec sections 2, 3 and 8): every screen by key and by mouse, against the stub.
import { expect, test } from '@playwright/test';
import { expectFrame, openByRail, openStub } from './helpers';
import { layoutOf } from '../src/sheet';
import { expectEntry, expectHolds, key, literal, words } from './sheet';

const OPERATE = { m: 'MSG-INBOX', c: 'MSG-COMPOSE', o: 'MSG-OUTBOX' };
const STATION = { p: 'MSG-PENDING', s: 'MSG-SEARCH', a: 'MSG-ACTIVITY', r: 'MSG-REPORTS', b: 'BBS-SETUP', g: 'BBS-GUARD', u: 'BBS-ROUTES', e: 'RESENDS' };

test('starts in Operate on MAIN with the whole frame', async ({ page }) => {
  await openStub(page);
  await expect(page.getByTestId('screen-id')).toHaveText('MAIN');
  await expectEntry(page.getByTestId('layer'), 'layer.operate');
  await expect(page.getByTestId('clock')).toHaveText(/^\d\d:\d\d:\d\dZ$/);
  await expectFrame(page);
  // The Operate F-keys in order, each its key and its label from the sheet's fkeys table.
  const bar = ['guide', 'compose', 'inbox', 'outbox', 'layer-station', 'main', 'emcon', 'theme'].map((n) => key('fkeys', n)).map((k) => literal(`${k.key} ${k.label}`));
  await expect(page.getByTestId('fkey-bar')).toHaveText(new RegExp(bar.join('.*')));
  for (const f of ['F4', 'F6', 'F7', 'F9']) await expect(page.getByTestId(`fkey-${f}`)).toHaveCount(0);
});

test('keyboard: Operate letters, Station letters only after F8, Esc and q', async ({ page }) => {
  await openStub(page);
  for (const [k, id] of Object.entries(OPERATE)) {
    await page.keyboard.press('F10');
    await page.keyboard.press(k);
    await expect(page.getByTestId('screen-id')).toHaveText(id);
    await expectFrame(page);
    await page.keyboard.press('Escape');
    if (id === 'MSG-COMPOSE') await page.keyboard.press('Escape'); // first Esc leaves the field
    await expect(page.getByTestId('screen-id')).toHaveText('MAIN');
  }
  await page.keyboard.press('b');
  await expect(page.getByTestId('screen-id')).toHaveText('MAIN');
  await expectEntry(page.getByTestId('help-line'), 'note.station-only', { what: words('screen-BBS-SETUP') });
  await page.keyboard.press('F8');
  await expectEntry(page.getByTestId('layer'), 'layer.station');
  for (const [k, id] of Object.entries(STATION)) {
    await page.keyboard.press(k);
    await expect(page.getByTestId('screen-id')).toHaveText(id);
    await expectFrame(page);
    await page.keyboard.press('q');
    await expect(page.getByTestId('screen-id')).toHaveText('MAIN');
  }
});

test('keyboard: F-keys, the guide, themes and text size', async ({ page }) => {
  await openStub(page);
  await page.keyboard.press('F3');
  await expect(page.getByTestId('screen-id')).toHaveText('MSG-INBOX');
  await page.keyboard.press('F5');
  await expect(page.getByTestId('screen-id')).toHaveText('MSG-OUTBOX');
  await page.keyboard.press('F4');
  await expect(page.getByTestId('screen-id')).toHaveText('MSG-OUTBOX');
  await expectEntry(page.getByTestId('help-line'), 'note.station-only', { what: 'F4' });
  await page.keyboard.press('F8');
  await page.keyboard.press('F4');
  await expect(page.getByTestId('screen-id')).toHaveText('MSG-PENDING');
  for (const [f, id] of [['F6', 'MSG-SEARCH'], ['F7', 'MSG-ACTIVITY'], ['F9', 'BBS-ROUTES']]) {
    await page.keyboard.press(f);
    await expect(page.getByTestId('screen-id')).toHaveText(id);
  }
  await page.keyboard.press('F10');
  await page.keyboard.press('e');
  await page.keyboard.press('?');
  await expect(page.getByTestId('screen-id')).toHaveText('guide');
  await expectHolds(page.getByTestId('screen-guide'), 'screen-RESENDS');
  await page.keyboard.press('Escape');
  await expect(page.getByTestId('screen-id')).toHaveText('RESENDS');
  await page.keyboard.press('F1');
  await expect(page.getByTestId('screen-id')).toHaveText('guide');
  await page.keyboard.press('F10');
  await expect(page.getByTestId('screen-id')).toHaveText('MAIN');

  const theme = () => page.evaluate(() => document.documentElement.dataset.theme);
  expect(await theme()).toBe('amber');
  await page.keyboard.press('F12');
  expect(await theme()).toBe('green');
  await page.keyboard.press('F12');
  expect(await theme()).toBe('day');
  await page.keyboard.press('F12');
  expect(await theme()).toBe('amber');

  const fontPx = () => page.evaluate(() => parseFloat(getComputedStyle(document.documentElement).fontSize));
  const base = await fontPx();
  await page.keyboard.press('Control+=');
  expect(await fontPx()).toBeCloseTo(base * 1.1, 1);
  await page.keyboard.press('Control+-');
  await page.keyboard.press('Control+-');
  expect(await fontPx()).toBeCloseTo(base * 0.9, 1);
  await page.keyboard.press('Control+0');
  expect(await fontPx()).toBeCloseTo(base, 1);
  // The browser's own zoom never moved.
  expect(await page.evaluate(() => window.devicePixelRatio)).toBe(1);
});

test('mouse: rail, F-key bar, status counters, hover help and right click', async ({ page }) => {
  await openStub(page);
  await page.getByTestId('rail-MSG-INBOX').click();
  await expect(page.getByTestId('screen-id')).toHaveText('MSG-INBOX');
  // classic marks the current screen on the rail; the new profile draws the rail on MAIN only (sheet layout rail-screens).
  if (layoutOf('rail-screens').includes('*')) await expect(page.getByTestId('rail-MSG-INBOX')).toHaveAttribute('aria-current', 'page');
  else await expect(page.getByTestId('rail')).toHaveCount(0);
  await page.getByTestId('fkey-F5').click();
  await expect(page.getByTestId('screen-id')).toHaveText('MSG-OUTBOX');
  await page.mouse.click(700, 300, { button: 'right' });
  await expect(page.getByTestId('screen-id')).toHaveText('MSG-INBOX');
  await openByRail(page, 'MAIN');
  await page.getByTestId('st-failed').click();
  await expect(page.getByTestId('screen-id')).toHaveText('MSG-OUTBOX');
  await page.getByTestId('fkey-F8').hover();
  await expect(page.getByTestId('help-line')).toHaveText(key('fkeys', 'layer-station').help);
  await page.getByTestId('fkey-F8').click();
  await expectEntry(page.getByTestId('layer'), 'layer.station');
  for (const id of ['MSG-PENDING', 'MSG-SEARCH', 'MSG-ACTIVITY', 'MSG-REPORTS', 'BBS-SETUP', 'BBS-GUARD', 'BBS-ROUTES', 'RESENDS']) {
    await openByRail(page, id);
    await expect(page.getByTestId('screen-id')).toHaveText(id);
    await expectFrame(page);
  }
  await page.getByTestId('fkey-F10').click(); // W2: RESENDS is a real screen now; F10 is Start by mouse
  await expect(page.getByTestId('screen-id')).toHaveText('MAIN');
  await page.getByTestId('fkey-F12').click();
  expect(await page.evaluate(() => document.documentElement.dataset.theme)).toBe('green');
});

test('CORE DOWN: red on the strip, screen greyed, back when the core returns', async ({ page }) => {
  await openStub(page);
  await page.keyboard.press('m');
  await page.evaluate(() => (window as unknown as { __galeStub: { setDown(d: boolean): void } }).__galeStub.setDown(true));
  await expectEntry(page.getByTestId('st-core'), 'strip.core-down');
  await expect(page.getByTestId('st-core')).toHaveCSS('color', /rgb\(255, 74, 58\)/);
  await expect(page.getByTestId('station')).toHaveText('AAM491'); // last data kept
  // The counter can sit past the right edge at 1280 px; the band says it on screen, whole.
  const band = page.getByTestId('coredown-band');
  await expect(band).toBeVisible();
  await expectEntry(band, 'band.core-down');
  const box = (await band.boundingBox())!;
  const vp = page.viewportSize()!;
  expect(box.x).toBeGreaterThanOrEqual(0);
  expect(box.y).toBeGreaterThanOrEqual(0);
  expect(box.x + box.width).toBeLessThanOrEqual(vp.width);
  expect(box.y + box.height).toBeLessThanOrEqual(vp.height);
  expect(await band.evaluate((e) => e.scrollWidth <= e.clientWidth)).toBe(true); // wraps, never clips
  await expectFrame(page);
  await page.evaluate(() => (window as unknown as { __galeStub: { setDown(d: boolean): void } }).__galeStub.setDown(false));
  await expectEntry(page.getByTestId('st-core'), 'strip.core-up');
  await expect(band).toHaveCount(0);
});
