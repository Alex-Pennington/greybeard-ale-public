// Stage 3 kiosk polish (Application layer): every table column reads in full at 1280x720.
import { expect, test, type Page } from '@playwright/test';
import { expectFrame, openStub } from './helpers';

/** Cells cut by an ellipsis or by the wrapper's edge, for every table on the screen. */
async function cutCells(page: Page, screen: string): Promise<string[]> {
  return page.evaluate((id) => {
    const out: string[] = [];
    const root = document.querySelector(`[data-testid="${id}"]`)!;
    root.querySelectorAll('table').forEach((t, ti) => {
      const wrap = t.parentElement as HTMLElement;
      const wr = wrap.getBoundingClientRect();
      t.querySelectorAll('th, td').forEach((c) => {
        const el = c as HTMLElement;
        const r = el.getBoundingClientRect();
        if (el.scrollWidth > el.clientWidth + 1) out.push(`table ${ti}: "${el.textContent}" cut inside its cell`);
        if (r.right > wr.right + 1 && getComputedStyle(wrap).overflowX === 'hidden') out.push(`table ${ti}: "${el.textContent}" past the edge, no scroll`);
      });
    });
    return out;
  }, screen);
}

test('wide tables: OUTBOX, CAPTURES, SETTINGS and RADIO show every column in full at 1280 px', async ({ page }) => {
  await openStub(page, '&services=mars,amateur');
  await page.keyboard.press('F5');
  await expect(page.getByTestId('screen-id')).toHaveText('MSG-OUTBOX');
  expect(await cutCells(page, 'screen-MSG-OUTBOX')).toEqual([]);
  await expectFrame(page);
  await page.keyboard.press('F10');
  await page.keyboard.press('F8');
  for (const [k, id] of [['v', 'CAPTURES'], ['x', 'SETTINGS'], ['d', 'RADIO']]) {
    await page.keyboard.press(k);
    await expect(page.getByTestId('screen-id')).toHaveText(id);
    await expect(page.getByTestId(`screen-${id}`).locator('tbody tr').first()).toBeVisible();
    expect(await cutCells(page, `screen-${id}`)).toEqual([]);
    await expectFrame(page);
    await page.keyboard.press('q');
  }
});

test('COMPOSE: the Service, Template and Urgency selects are readable in every theme', async ({ page }) => {
  await openStub(page, '&services=mars,amateur');
  await page.keyboard.press('F2');
  await expect(page.getByTestId('screen-id')).toHaveText('MSG-COMPOSE');
  for (const theme of ['amber', 'green', 'day']) {
    await page.evaluate((t) => { document.documentElement.dataset.theme = t; }, theme);
    for (const id of ['f-service', 'f-template', 'f-prec']) {
      const sel = page.getByTestId(id);
      if (!(await sel.count())) continue;
      const [fg, bg] = await sel.evaluate((el) => {
        const cs = getComputedStyle(el);
        return [cs.color, cs.backgroundColor];
      });
      expect(fg, `${id} in ${theme}`).not.toBe(bg);
      expect(fg, `${id} in ${theme}`).toBe(await page.evaluate(() => getComputedStyle(document.body).color));
    }
  }
  expect(await page.getByTestId('f-prec').count()).toBe(1);
});
