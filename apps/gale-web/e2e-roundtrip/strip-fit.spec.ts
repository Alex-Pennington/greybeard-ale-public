// #9: the status strip at 1280 px holds every counter inside its own box. The strip has
// overflow: hidden (frame.module.css), so a counter past its right edge is cut off while the page
// itself never scrolls sideways: expectFrame's page check (e2e/helpers.ts) cannot see it. This
// measures the strip itself, on station A of T1's loopback pair (GALE_A_URL, served by its core),
// in the Operate and the Station layer.
import { expect, test, type Page } from '@playwright/test';
import { PlaywrightUI } from './station';
import { words } from './sheet';

const URL_A = process.env.GALE_A_URL || 'http://127.0.0.1:4101';

test.use({ screenshot: 'off', video: 'off', trace: 'off' });

interface Fit { width: number; scrollWidth: number; height: number; scrollHeight: number; counters: number; cut: string[] }

/** The strip's own size against its content, and every counter that is not wholly inside its box. */
const measure = (page: Page): Promise<Fit> => page.getByTestId('status-strip').evaluate((strip) => {
  const box = strip.getBoundingClientRect();
  const items = [...strip.querySelectorAll<HTMLElement>('[data-testid^="st-"]')];
  const cut = items.filter((c) => {
    const r = c.getBoundingClientRect();
    return r.left < box.left - 0.5 || r.right > box.right + 0.5 || r.top < box.top - 0.5 || r.bottom > box.bottom + 0.5;
  }).map((c) => c.dataset.testid ?? '?');
  return { width: strip.clientWidth, scrollWidth: strip.scrollWidth, height: strip.clientHeight,
    scrollHeight: strip.scrollHeight, counters: items.length, cut };
});

/** The strip once its counters have stopped arriving: the same count on two reads apart. */
async function settled(page: Page): Promise<Fit> {
  let last = await measure(page);
  for (let i = 0; i < 20; i++) {
    await page.waitForTimeout(250);
    const now = await measure(page);
    if (now.counters === last.counters) return now;
    last = now;
  }
  return last;
}

function expectFits(fit: Fit, where: string): void {
  expect(fit.counters, `${where}: counters drawn`).toBeGreaterThan(1);
  expect(fit.cut, `${where}: counters cut off by the strip (${fit.scrollWidth} px of content in ${fit.width} px)`).toEqual([]);
  expect(fit.scrollWidth, `${where}: the strip's content width against its own width`).toBeLessThanOrEqual(fit.width);
  expect(fit.scrollHeight, `${where}: the strip's content height against its own height`).toBeLessThanOrEqual(fit.height);
}

test('T1 frame: the status strip shows every counter whole at 1280 px (#9)', async ({ browser }) => {
  const ui = await PlaywrightUI.open(browser, URL_A);
  const page = ui.page;
  try {
    expect(page.viewportSize()?.width).toBe(1280);
    await expect(page.getByTestId('frame')).toBeVisible();
    await expect(page.getByTestId('st-core')).toHaveText(words('strip.core-up'));
    expectFits(await settled(page), 'Operate layer');
    await page.keyboard.press('F8');
    await expect(page.getByTestId('rail-SETTINGS')).toBeVisible();
    expectFits(await settled(page), 'Station layer');
  } finally {
    await page.context().close();
  }
});
