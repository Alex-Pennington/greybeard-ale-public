// W2 walk against the stub core: MSG-SEARCH and MSG-ACTIVITY in the Station layer, by keyboard
// and by mouse. Both only read: no change-making call reaches the core.
import { expect, test, type Page } from '@playwright/test';
import { expectFrame, openStub, selected } from './helpers';
import { CHANGING } from '../src/core/calls';
import { expectEntry, expectEntryLike, pattern } from './sheet';

type Stub = { __galeStub: { core: { calls: Record<string, unknown>[]; emcon: boolean; partAsks: { request: string; state: string }[] } } };
/** Every change-making call the stub answered (calls.ts CHANGING). MSG-VIEW's mark-read on open (calls.ts UNASKED) is its own. */
const changing = (page: Page) => page.evaluate((list) => (window as unknown as Stub).__galeStub.core.calls
  .map((c) => String(c.cmd)).filter((c) => list.includes(c)), [...CHANGING] as string[]);

test('MSG-SEARCH by keyboard: F8, s, /, type, Enter; read one; Esc back keeps it', async ({ page }) => {
  await openStub(page);
  await page.keyboard.press('s');
  await expect(page.getByTestId('help-line')).toHaveText(pattern('note.station-only'));
  await page.keyboard.press('F8');
  await page.keyboard.press('F6');
  await expect(page.getByTestId('screen-id')).toHaveText('MSG-SEARCH');
  await expectFrame(page);
  await page.keyboard.press('/');
  await expect(page.getByTestId('s-sender')).toBeFocused();
  await page.keyboard.type('aam494');
  await page.keyboard.press('Enter');
  await expect(page.getByTestId('search-row-0')).toContainText('AAM494-2');
  await expectEntry(page.getByTestId('search-filter'), 'search-filter', { effective: 'SENDER CONTAINS AAM494 AND NOT DISCARDED', more: '' });
  await page.keyboard.press('Escape'); // leaves the field
  await expect(selected(page, 'search')).toHaveCount(0);
  await page.keyboard.press('ArrowDown');
  await page.keyboard.press('Enter');
  await expect(page.getByTestId('screen-id')).toHaveText('MSG-VIEW');
  await page.keyboard.press('Escape');
  await expect(page.getByTestId('search-row-0')).toBeVisible();
  await expect(selected(page, 'search')).toHaveAttribute('data-id', 'AAM494-2');
  expect(await changing(page)).toEqual([]);
});

test('MSG-SEARCH by mouse: a filter box, the Search button, a bad expression, a double click', async ({ page }) => {
  await openStub(page);
  await page.getByTestId('fkey-F8').click();
  await page.getByTestId('rail-MSG-SEARCH').click();
  await page.getByTestId('s-f-processed').click();
  await page.getByTestId('action-Ctrl+Enter').click();
  await expectEntry(page.getByTestId('search-empty'), 'search-nothing-found');
  await expectEntry(page.getByTestId('search-filter'), 'search-filter', { effective: '(PROCESSED)', more: '' });
  await page.getByTestId('s-f-processed').click();
  await page.getByTestId('s-expr').click();
  await page.keyboard.type('frm ~ X');
  await page.getByTestId('action-Ctrl+Enter').click();
  await expect(page.getByTestId('search-error')).toContainText('(at character 1)');
  await page.getByTestId('s-expr').fill('from ~ AAM495');
  await page.getByTestId('action-Ctrl+Enter').click();
  await page.getByTestId('search-row-0').dblclick();
  await expect(page.getByTestId('screen-id')).toHaveText('MSG-VIEW');
  await expect(page.getByRole('heading')).toContainText('AAM495-11');
});

test('MSG-ACTIVITY: tails live, tabs by key and by click, events of a search, c clears the view only', async ({ page }) => {
  await openStub(page);
  await page.keyboard.press('F8');
  await page.keyboard.press('a');
  await expect(page.getByTestId('activity-pane')).toContainText('received ROUTINE from AAM493');
  await expectEntryLike(page.getByTestId('activity-counters'), 'activity-counters', { received: 3 });
  await expectFrame(page);
  await page.evaluate(() => (window as unknown as { __galeStub: { core: { addLog(t: string, id: string, d: string): void } } }).__galeStub.core.addLog('5066 ARQ confirmed the link transfer', 'AAM492-9', 'in'));
  await expect(page.getByTestId('activity-pane')).toContainText('AAM492-9  5066 ARQ confirmed the link transfer', { timeout: 5000 });
  await page.keyboard.press('ArrowRight');
  await expect(page.getByTestId('activity-pane')).toContainText('core started (practice)');
  await page.getByTestId('atab-msg').click();
  await expectEntry(page.getByTestId('activity-pane'), 'activity-idle');
  await page.keyboard.press('/');
  await page.keyboard.type('AAM494');
  await page.keyboard.press('Enter');
  await expect(page.getByTestId('activity-pane')).toContainText('AAM494-2  tagged by the operator');
  await page.keyboard.press('c');
  await expectEntry(page.getByTestId('activity-pane'), 'activity-nothing');
  await expectEntry(page.getByTestId('help-line'), 'activity-cleared');
  expect(await changing(page)).toEqual([]);
});
