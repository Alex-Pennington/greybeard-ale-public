// W2 walk against the stub core: MSG-REPORTS in the Station layer, by keyboard, wheel and mouse.
// It only reads; COMTRAFICSUM opens a draft in MSG-COMPOSE and sends nothing.
import { expect, test, type Page } from '@playwright/test';
import { expectFrame, openStub, stubCalls } from './helpers';
import { CHANGING } from '../src/core/calls';
import { pattern } from './sheet';

type Stub = { __galeStub: { core: { calls: Record<string, unknown>[]; emcon: boolean; partAsks: { request: string; state: string }[] } } };
/** Every change-making call the stub answered (calls.ts CHANGING). MSG-VIEW's mark-read on open (calls.ts UNASKED) is its own. */
const changing = (page: Page) => page.evaluate((list) => (window as unknown as Stub).__galeStub.core.calls
  .map((c) => String(c.cmd)).filter((c) => list.includes(c)), [...CHANGING] as string[]);

test('MSG-REPORTS: days by keys, wheel and grid; 1 and 2 show; e exports the report shown (80f5721 report_export); 3 opens a draft and sends nothing', async ({ page }) => {
  await openStub(page);
  await page.keyboard.press('F8');
  await page.keyboard.press('r');
  await expectFrame(page);
  await page.getByTestId('r-from').fill('2026-11-10');
  await page.keyboard.press('ArrowUp');
  await expect(page.getByTestId('r-from')).toHaveValue('2026-11-09');
  await page.getByTestId('r-from').hover();
  await page.mouse.wheel(0, 120);
  await page.mouse.wheel(0, 120);
  await expect(page.getByTestId('r-from')).toHaveValue('2026-11-11');
  await page.getByTestId('r-day-3').click();
  await expect(page.getByTestId('r-from')).toHaveValue('2026-11-03');
  await page.getByTestId('r-to').fill('2026-11-25');
  await page.keyboard.press('Enter'); // leaves the field
  await page.keyboard.press('1');
  await expect(page.getByTestId('report-out')).toContainText('STATION LOG AAM491 2026-11-03 TO 2026-11-25');
  await page.getByTestId('action-2').click();
  await expect(page.getByTestId('report-out')).toContainText('COMTRAFSTAT AAM491');
  await expect(page.getByTestId('report-out')).toContainText('OUTGOING LINK STATUS');
  await page.keyboard.press('e');
  await expect(page.getByTestId('help-line')).toContainText(pattern('do-report-export.done', { file: 'comtrafstat-2026-11-03-2026-11-25.txt' }));
  await page.keyboard.press('3');
  await expect(page.getByTestId('screen-id')).toHaveText('MSG-COMPOSE');
  await expect(page.getByTestId('f-subject')).toHaveValue('COMTRAFICSUM 2026-11-03 TO 2026-11-25');
  await expect(page.getByTestId('f-text')).toHaveValue(/^RECEIVED {2}Z 0 .*PENDING ACTION NOW 3\n$/s);
  await expect(page.getByTestId('f-text')).toHaveValue(/LINK ACKNOWLEDGED 0 +FAILED OR EXPIRED 0/);
  await expect(page.getByTestId('help-line')).toContainText(pattern('reports-say-draft'));
  expect(await stubCalls(page, 'compose_send')).toBe(0);
  // The one change: the export, written to the export folder only.
  expect(await changing(page)).toEqual(['report_export']);
});
