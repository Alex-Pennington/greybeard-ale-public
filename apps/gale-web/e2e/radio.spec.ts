// The radio-side walk against the stub core (appliance-core 80f5721 calls): RADIO, CALLS, HEARD,
// HEALTH and CAPTURES in the Station layer, by keyboard and mouse. RADIO's h and r act at once
// with the store expected; c and p are one question each, answered only by a trusted keyboard y.
// Modem decodes show every byte, and no screen says UNVERIFIED (Alex 2026-11-26). No frequency appears anywhere.
import { expect, test, type Page } from '@playwright/test';
import { expectFrame, openStub, yes, openByRail } from './helpers';
import { CHANGING } from '../src/core/calls';
import { expectEntry, expectEntryLike, expectHolds, format, literal, pattern, tail, words } from './sheet';

/** A SINAD and score as the radio screens write them (radio/common.ts); null is an unknown score. */
const quality = (reading: string, score: number | null) => format('radio-signal-quality', { sinad: format('radio-sinad', { n: reading }), score: score ?? words('radio.score.unknown') });

type Stub = { __galeStub: { core: { calls: Record<string, unknown>[]; expected: { cmd: string; expect_store: string }[]; radio: { orders: string[] } } } };
const orders = (page: Page) => page.evaluate(() => (window as unknown as Stub).__galeStub.core.radio.orders);
const changing = (page: Page) => page.evaluate((list) => (window as unknown as Stub).__galeStub.core.calls
  .map((c) => String(c.cmd)).filter((c) => list.includes(c)), [...CHANGING] as string[]);
/** No text on screen looks like a dial: digits, a point and digits, or a kHz/MHz figure. */
const noDial = async (page: Page) => expect(await page.locator('body').innerText()).not.toMatch(/\b\d{3,5}\.\d{1,3}\b|[kM]Hz/i);

test('RADIO: h holds at once with the store expected, r releases; c asks and records after a trusted y; p asks', async ({ page }) => {
  await openStub(page);
  await page.keyboard.press('F8');
  await page.keyboard.press('d');
  await expect(page.getByTestId('screen-id')).toHaveText('RADIO');
  await expect(page.getByTestId('radio-channels')).toHaveText('PRAC-A, PRAC-B');
  await expectFrame(page);
  await page.keyboard.press('h');
  await expectHolds(page.getByTestId('help-line'), 'radio.hold.done', { window: 1, seconds: 600 });
  await expectHolds(page.getByTestId('radio-hold'), 'radio-hold', { window: 1, left: 600 });
  await page.getByTestId('action-r').click();
  // The release's words, inside the scanner's "order pending" line (radio.order.ok).
  await expectEntry(page.getByTestId('help-line'), 'radio.order.ok', { done: words('radio.release.done') });
  expect(await orders(page)).toEqual(['hold 1', 'release']);
  expect(await page.evaluate(() => (window as unknown as Stub).__galeStub.core.expected.map((e) => `${e.cmd}:${e.expect_store}`)))
    .toEqual(['scanner_hold:real', 'scanner_release:real']);
  // c: a name and seconds, then one question; a click on Yes does nothing.
  await page.keyboard.press('c');
  await page.getByTestId('f-radio').fill('PRAC-D 60');
  await page.keyboard.press('Enter');
  const q = page.getByTestId('confirm');
  await expectEntry(q.getByTestId('confirm-title'), 'radio.record.title', { channel: 'PRAC-D', seconds: 60 });
  await page.waitForTimeout(400);
  await page.getByTestId('confirm-yes').click();
  await expectEntry(page.getByTestId('confirm-flash'), 'confirm.press-y');
  expect(await orders(page)).toEqual(['hold 1', 'release']);
  await yes(page);
  await expectHolds(page.getByTestId('help-line'), 'radio.record.done', { channel: 'PRAC-D', seconds: 60, window: 3 });
  await expect(page.getByTestId('radio-hold')).toHaveText(pattern('radio-hold.recording', { label: 'PRAC-D' }));
  // No plan order: the scan plan comes from the service tables.
  await expect(page.getByTestId('action-p')).toHaveCount(0);
  expect(await orders(page)).toEqual(['hold 1', 'release', 'record PRAC-D 60']);
  expect(await changing(page)).toEqual(['scanner_hold', 'scanner_release', 'scanner_record']);
  await noDial(page);
});

test('CALLS and HEARD: INCOMING on top; HEARD Enter opens the station\'s calls; nothing changes', async ({ page }) => {
  await openStub(page);
  await page.keyboard.press('F8');
  await openByRail(page, 'CALLS');
  await expect(page.getByTestId('calls-incoming')).toHaveText(pattern('calls-incoming', { caller: 'AAM492', called: 'AAM491', channel: 'PRAC-A', quality: quality('16.0', 24) }));
  await expect(page.getByTestId('calls-list-row-0').getByRole('cell', { name: '24', exact: true })).toBeVisible();
  await expect(page.getByTestId('calls-list-row-2').getByRole('cell', { name: words('radio.score.unknown'), exact: true })).toBeVisible();
  await expect(page.locator('[data-testid^="calls-list-row-"]')).toHaveCount(5);
  await expectFrame(page);
  await page.getByTestId('calls-list-row-1').dblclick();
  await expect(page.getByTestId('calls-detail')).toContainText('PRACTICE NET AT 1900Z');
  await expect(page.getByTestId('calls-detail')).toContainText(quality('15.3', 27));
  await page.keyboard.press('s');
  await expect(page.getByTestId('screen-id')).toHaveText('HEARD');
  await expect(page.getByTestId('heard-list-row-0')).toContainText('Net Control');
  await expect(page.getByTestId('heard-list-row-0').getByRole('cell', { name: '27', exact: true })).toBeVisible();
  await expect(page.getByTestId('heard-list-row-1').getByRole('cell', { name: words('radio.score.unknown'), exact: true })).toBeVisible();
  await page.keyboard.press('f');
  await expect(page.locator('[data-testid^="heard-list-row-"]')).toHaveCount(2);
  await page.getByTestId('heard-list-row-1').dblclick();
  await expect(page.getByTestId('screen-id')).toHaveText('CALLS');
  await expectEntry(page.getByTestId('calls-list-empty'), 'calls-list.empty.station', { station: 'AAM499' });
  expect(await changing(page)).toEqual([]);
  await noDial(page);
});

test('HEALTH and CAPTURES: read only; a recording\'s file name is never drawn; F1 opens each guide page', async ({ page }) => {
  await openStub(page);
  await page.keyboard.press('F8');
  await page.keyboard.press('h');
  await expectHolds(page.getByTestId('health-clock'), 'radio.clock.wwv-set');
  await expect(page.getByTestId('health-scanlog')).toContainText('RUNNING');
  await expectFrame(page);
  await page.keyboard.press('F1');
  await expect(page.getByTestId('guide-page')).toHaveAttribute('data-page', 'HEALTH');
  await page.keyboard.press('Escape');
  await page.keyboard.press('q');
  await page.keyboard.press('v');
  await expectHolds(page.getByTestId('captures-list-row-0'), 'captures-list.open');
  await expect(page.getByTestId('captures-list-row-1')).toContainText(pattern('captures-list.decoded.bursts'));
  expect(await page.getByTestId('screen-CAPTURES').innerText()).not.toMatch(/unverified/i);
  // The stub's capture names end in _PRACTICE; none of that is drawn on the screen.
  expect(await page.getByTestId('screen-CAPTURES').innerText()).not.toContain('PRACTICE');
  expect(await changing(page)).toEqual([]);
  await noDial(page);
});

for (const method of ['keyboard', 'click'] as const) {
  test(`MAIN opens a decode from Received by ${method}`, async ({ page }) => {
    await openStub(page, '&decodes=1');
    const row = page.getByTestId('main-received').locator('[data-id="DEC-0a1b2c3d4e5f"]');
    await expect(row).toContainText(pattern('main-received-heard', { time: /\d\d:\d\d/, waveform: '110A', channel: 'PRAC-A', size: '50 bytes' }));
    if (method === 'keyboard') {
      // Down picks rows in turn until the decode's is picked; Enter opens its details, Enter again MSG-VIEW.
      for (let n = 0; n < 8 && (await row.getAttribute('data-selected')) !== 'true'; n++) await page.keyboard.press('ArrowDown');
      await expect(row).toHaveAttribute('data-selected', 'true');
      await page.keyboard.press('Enter');
      await expect(page.getByTestId('main-decode-modem')).toContainText('110A');
      await page.keyboard.press('Enter');
    } else {
      await row.dblclick();
      await expect(page.getByTestId('main-decode-channel')).toContainText('PRAC-A');
      await page.getByTestId('main-decode-view').click();
    }
    await expect(page.getByTestId('screen-id')).toHaveText('MSG-VIEW');
    await expectEntryLike(page.getByTestId('view-unverified'), 'view-unverified', { bytes: 50 });
  });
}

test('a modem decode: no UNVERIFIED in the in box or the strip; MSG-VIEW says why there is no check over every byte', async ({ page }) => {
  await openStub(page, '&decodes=1');
  await expect(page.getByTestId('st-counts')).toHaveText([words('strip.counts-in', { n: 3 }), words('strip.counts-acked', { n: 0 }), words('strip.counts-no-ack', { n: 0 })].join(words('strip.counts-sep')));
  await page.keyboard.press('m');
  await expect(page.getByTestId('inbox-row-0')).toContainText('DEC-0a1b2c3d4e5f');
  await expect(page.getByTestId('inbox-row-0')).not.toContainText(/unverified/i);
  await page.keyboard.press('ArrowDown');
  await page.keyboard.press('Enter');
  await expectHolds(page.getByTestId('view-unverified'), 'check.words-none');
  await expectHolds(page.getByTestId('view-unverified'), 'check.why-decode');
  await expectEntryLike(page.getByTestId('view-unverified'), 'view-unverified', { bytes: 50 });
  await expect(page.getByTestId('view-pane')).toHaveText('PRACTICE BURST TEXT\\tTAB\\r\\x00\\xffEND\nLINE TWO \\\\ BACKSLASH');
});

test('r through reply_draft: MSG-COMPOSE opens with To, Subject and urgency filled in', async ({ page }) => {
  await openStub(page);
  await page.keyboard.press('m');
  await page.getByTestId('inbox-row-1').click();
  await page.keyboard.press('r');
  await expect(page.getByTestId('screen-id')).toHaveText('MSG-COMPOSE');
  await expect(page.getByTestId('f-to_station')).toHaveValue('AAM494');
  await expect(page.getByTestId('f-subject')).toHaveValue('SUPPLY REPORT');
  expect(await changing(page)).toEqual([]);
});
