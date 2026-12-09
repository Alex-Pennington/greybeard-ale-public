// RX LOG and MAIN's receiver strip (station design v0.2, phase 1, items 4 and 5) against the stub
// core at 1280x720: both are on screen, whole, with nothing scrolled sideways. RX LOG opens a
// burst with Enter and a failed burst arriving moves nothing. Every check reads text or layout; no
// screenshot is taken (Alex, 2026-11-29). No frequency appears anywhere.
import { expect, test, type Page } from '@playwright/test';
import { expectFrame, openStub } from './helpers';
import { expectEntry, expectHolds, format, formatPattern, literal, pattern, words } from './sheet';

const noDial = async (page: Page) => expect(await page.locator('body').innerText()).not.toMatch(/\b\d{3,5}\.\d{1,3}\b|[kM]Hz/i);
// A line's time and quality as the sheet's formats draw them (rx.ts shortTime, qualityText); the stream, event,
// waveform and result are the stub core's own values.
const time = formatPattern('rxlog-time-short', { dd: /\d{2}/, hh: /\d{2}/, mm: /\d{2}/ }).source;
const quality = (n: number): string => literal(format('rxlog-quality', { n }));
type Stub = { __galeStub: { core: { rx: { emit: (l: Record<string, unknown>) => void } } } };

test('MAIN: the newest line for each receiver is on screen at 1280x720', async ({ page }) => {
  await openStub(page);
  const rsp2 = page.getByTestId('main-rx-rsp2');
  const ft897 = page.getByTestId('main-rx-ft897d');
  await expect(rsp2).toContainText(new RegExp(`^RSP2 ${time} rsp2:scan:1 failed 110A 300L ${quality(3.1)} no decode`));
  await expect(ft897).toContainText(new RegExp(`^FT897D ${time} ft897d:PRAC-NET lost`));
  await expect(rsp2).toBeInViewport({ ratio: 1 });
  await expect(ft897).toBeInViewport({ ratio: 1 });
  await expectFrame(page);
  await noDial(page);
  await page.keyboard.press('F8');
  await expect(page.getByTestId('action-y')).toBeVisible();
  await expectEntry(page.getByTestId('layer'), 'layer.station');
  await expect(rsp2).toBeInViewport({ ratio: 1 });
  // #9: the Station layer's longer action bar leaves the Received panel and the signal strip whole.
  await expect(page.getByTestId('main-received')).toBeInViewport({ ratio: 1 });
  await expect(page.getByTestId('main-signal')).toBeInViewport({ ratio: 1 });
  // #9: every F-key of the Station layer is whole on the screen (F9 was clipped at the right edge).
  const fkeys = page.locator('[data-testid^="fkey-F"]');
  expect(await fkeys.count()).toBeGreaterThanOrEqual(9);
  await expect(page.getByTestId('fkey-F9')).toBeInViewport({ ratio: 1 });
  for (let i = 0; i < await fkeys.count(); i++) await expect(fkeys.nth(i)).toBeInViewport({ ratio: 1 });
});

test('RX LOG: y opens it; the list, filters, colours and a burst are on screen at 1280x720', async ({ page }) => {
  await openStub(page);
  await page.keyboard.press('F8');
  await page.keyboard.press('y');
  await expect(page.getByTestId('screen-id')).toHaveText('RX-LOG');
  await expectEntry(page.getByTestId('rxlog-title'), 'rxlog-title');
  const rows = page.locator('[data-testid^="rxlog-list-row-"]');
  await expect(rows).toHaveCount(11);
  await expect(page.getByTestId('rxlog-list')).toBeInViewport();
  await expect(page.getByTestId('rxlog-filters')).toBeInViewport({ ratio: 1 });
  await expect(page.getByTestId('rxlog-list-row-0')).toBeInViewport({ ratio: 1 });
  // The colours as drawn: a pass green, failed red, heard orange, and a decode with no check in the
  // screen's own colour. No row says UNVERIFIED (Alex 2026-11-26); the marks are ✓, ✗ or nothing.
  const colour = (n: number) => page.getByTestId(`rxlog-list-row-${n}`).evaluate((e) => getComputedStyle(e).color);
  const [bad, decoded, real, heard] = [await colour(0), await colour(1), await colour(2), await colour(4)];
  expect(new Set([bad, decoded, real, heard]).size).toBe(4);
  expect(await page.getByTestId('screen-RX-LOG').innerText()).not.toMatch(/unverified/i);
  await expect(page.getByTestId('rxlog-list-row-2').getByTestId('rxlog-mark')).toHaveText('✓');
  await expect(page.getByTestId('rxlog-list-row-1').getByTestId('rxlog-mark')).toHaveText('');
  await expectFrame(page);
  await noDial(page);

  // A failed burst arrives: the screen stays, nothing is picked and nothing opens.
  await page.evaluate(() => (window as unknown as Stub).__galeStub.core.rx.emit({
    t: new Date().toISOString(), stream: 'ft897:PRAC-NET:2', src: 'recording', event: 'failed', waveform: '110A', mode: '600L', quality_db: 2, result: 'no decode', why: 'no preamble lock',
  }));
  await expect(rows).toHaveCount(12);
  await expect(page.getByTestId('rxlog-list-row-0')).toContainText('no preamble lock');
  await expect(page.getByTestId('screen-id')).toHaveText('RX-LOG');
  await expect(page.locator('[data-testid^="rxlog-list-row-"][aria-selected="true"]')).toHaveCount(0);
  await expect(page.getByTestId('rxlog-burst')).toHaveCount(0);
  await expect(page.getByTestId('confirm')).toHaveCount(0);

  // r: real only; then the burst, by a double click.
  await page.keyboard.press('r');
  await expect(rows).toHaveCount(1);
  await expect(page.getByTestId('rxlog-list-row-0').getByTestId('rxlog-mark')).toHaveText('✓');
  await page.getByTestId('rxlog-list-row-0').dblclick();
  await expect(page.locator('[data-testid^="rxlog-burst-line-"]')).toHaveCount(3);
  await expect(page.getByTestId('rxlog-burst-line-0')).toContainText(/\d{2}:\d{2}:\d{2}\.123Z/);
  // The burst's recording (RxLog.tsx rxlog-burst-capture): the stub's radio, span, channel and burst, in the sheet's words.
  const capture = page.getByTestId('rxlog-burst-capture');
  await expect(capture).toHaveAttribute('data-text-id', 'rxlog-burst-capture');
  await expect(capture).toHaveText(new RegExp(`^${pattern('rxlog-burst-capture', {
    who: 'rsp2', span: words('rxlog-burst-capture.span', { span: format('radio-span-s', { n: 30 }) }),
    channel: words('rxlog-burst-capture.channel', { channel: 'PRAC-A' }),
    burst: words('rxlog-burst-capture.burst-to', { start: format('rxlog-sec', { n: 8 }), end: format('rxlog-sec', { n: 9 }) }),
  }).source}$`));
  await expectHolds(page.getByTestId('rxlog-burst-play'), 'rxlog-burst-play');
  await expect(page.getByTestId('rxlog-burst')).toBeInViewport();
  expect(await page.content()).not.toMatch(/_PRACTICE|cap1|\.wav/);
  await noDial(page);
  await page.keyboard.press('Escape');
  await expect(page.getByTestId('rxlog-burst')).toHaveCount(0);
});

test('RADIO and CAPTURES: the radios[] rows, the scanner part, and the source column', async ({ page }) => {
  await openStub(page);
  await page.keyboard.press('F8');
  await page.keyboard.press('d');
  await expect(page.getByTestId('radio-state')).toBeVisible();
  await expect(page.getByTestId('radio-receivers')).toHaveCount(0);
  await expect(page.getByTestId('radio-radio-ft897d-channel')).toHaveText('PRAC-NET:2');
  await expect(page.getByTestId('radio-radios')).toBeInViewport({ ratio: 1 });
  await expectFrame(page);
  await page.keyboard.press('q');
  await page.keyboard.press('v');
  await expect(page.getByTestId('captures-list-row-3')).toContainText('ft897');
  await expectFrame(page);
});
