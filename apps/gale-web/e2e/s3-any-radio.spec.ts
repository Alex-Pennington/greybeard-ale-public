// Stage 3, "Both stations" (Application layer): the kiosk against two station profiles from the stub
// core. The default has a transmit radio, a scanner radio, a tuner and gale-key. ?profile=head is one
// radio that transmits and receives, keys itself, and has no scanner, tuner, clock source or gale-key
// (the second station). Each is walked by keyboard; a word in a table cell never breaks mid-word.
import { expect, test, type Page } from '@playwright/test';
import { expectFrame, openStub } from './helpers';
import { expectEntryLike, expectHolds, literal, upTo, words } from './sheet';

/** A radio's row on RADIO: its name, then its role (the station controller's words) and what the sheet adds. */
const radioRow = (name: string, role: string, o: { scans?: boolean; ptt?: string }) =>
  `${name} (${role}${o.scans ? words('radio.row.scans') : ''}${o.ptt ? words('radio.row.keyed-by', { ptt: o.ptt }) : ''})`;
/** How the strip would say a part is missing or failing: none of it may show for a part not fitted. */
const notFittedWords = () => new RegExp([words('fit.not-fitted'), words('radio.scanner.not-answering'), words('strip.clock-not-set')].map(literal).join('|'));

/** Words of the non-last cells of every table on a screen that the browser has wrapped inside the word. */
async function brokenWords(page: Page, screen: string): Promise<string[]> {
  return page.evaluate((id) => {
    const out: string[] = [];
    const root = document.querySelector(`[data-testid="${id}"]`)!;
    root.querySelectorAll('tbody tr').forEach((tr) => {
      Array.from(tr.children).slice(0, -1).forEach((td) => {
        const walker = document.createTreeWalker(td, NodeFilter.SHOW_TEXT);
        for (let n = walker.nextNode(); n; n = walker.nextNode()) {
          const text = n.textContent ?? '';
          for (const m of text.matchAll(/[^\s\-/]+/g)) {
            const r = document.createRange();
            r.setStart(n, m.index ?? 0);
            r.setEnd(n, (m.index ?? 0) + m[0].length);
            if (r.getClientRects().length > 1) out.push(m[0]);
          }
        }
      });
    });
    return out;
  }, screen);
}

for (const [width, height] of [[1280, 720], [1920, 1080]]) {
  test(`head profile at ${width} px: RADIO shows the one radio with its role, no scanner part and no scanner keys, no word broken`, async ({ page }) => {
    await page.setViewportSize({ width, height });
    await openStub(page, '&profile=head');
    await page.keyboard.press('F8');
    await page.keyboard.press('d');
    await expect(page.getByTestId('screen-id')).toHaveText('RADIO');
    await expect(page.getByTestId('radio-radio-draws857-name')).toHaveText(radioRow('DRAWS857', 'transmit and receive', { ptt: 'draws-send' }));
    await expect(page.getByTestId('radio-no-scanner')).toContainText(upTo(words('fit.no-scanner'), ':'));
    for (const k of ['h', 'H', 'r', 'c']) await expect(page.getByTestId(`action-${k}`)).toHaveCount(0);
    await expect(page.getByTestId('radio-state')).toHaveCount(0);
    expect(await brokenWords(page, 'screen-RADIO')).toEqual([]);
    await expectFrame(page);
  });

  test(`default profile at ${width} px: RADIO has both rows and the scanner keys, no word broken`, async ({ page }) => {
    await page.setViewportSize({ width, height });
    await openStub(page);
    await page.keyboard.press('F8');
    await page.keyboard.press('d');
    await expect(page.getByTestId('radio-radio-ft897d-name')).toHaveText(radioRow('FT897D', 'transmit and receive', { ptt: 'gale-key' }));
    await expect(page.getByTestId('radio-radio-rsp2-name')).toHaveText(radioRow('RSP2', 'receive', { scans: true }));
    for (const k of ['h', 'H', 'r', 'c']) await expect(page.getByTestId(`action-${k}`)).toHaveCount(1);
    expect(await brokenWords(page, 'screen-RADIO')).toEqual([]);
    await expectFrame(page);
  });
}

test('head profile: TUNER is off the rail, the strip has no scanner, clock, gale-key or tuner item, and none of it is red', async ({ page }) => {
  await openStub(page, '&profile=head');
  await expect(page.getByTestId('st-health')).toBeVisible();
  await page.keyboard.press('F8');
  await expect(page.getByTestId('rail-RADIO')).toBeVisible();
  await expect(page.getByTestId('rail-TUNER')).toHaveCount(0);
  for (const id of ['st-scanner', 'st-clock', 'st-gps', 'st-gale-key', 'st-tuner']) await expect(page.getByTestId(id)).toHaveCount(0);
  expect(await page.getByTestId('status-strip').innerText()).not.toMatch(notFittedWords());
  // l still opens it from MAIN's key, and the screen says there is no tuner.
  await page.keyboard.press('F10');
  await page.keyboard.press('l');
  await expect(page.getByTestId('screen-id')).toHaveText('TUNER');
  await expect(page.getByTestId('tuner-not-fitted')).toContainText(upTo(words('fit.no-tuner'), ':'));
  for (const k of ['r', 'b', '1', '2', 's', 't']) await expect(page.getByTestId(`action-${k}`)).toHaveCount(0);
  await expectFrame(page);
});

test('head profile: STATION and SETTINGS say how the radio keys, with no PTT line or CAT row; the data store row is the core\'s', async ({ page }) => {
  await openStub(page, '&profile=head');
  await page.keyboard.press('F8');
  await page.keyboard.press('i');
  await expect(page.getByTestId('screen-id')).toHaveText('STATION');
  await expectEntryLike(page.getByTestId('station-keying-words'), 'fit.keying-no-key-ptt', { ptt: 'draws-send' });
  await expect(page.getByTestId('station-keying')).toHaveCount(0);
  await page.keyboard.press('q');
  await page.keyboard.press('x');
  await expect(page.getByTestId('screen-id')).toHaveText('SETTINGS');
  await expectEntryLike(page.getByTestId('settings-keying'), 'fit.keying-no-key-ptt', { ptt: 'draws-send' });
  await expect(page.getByTestId('settings-rows')).not.toContainText('Key by CAT command');
  await expect(page.getByTestId('settings-rows')).not.toContainText('PTT line');
  await expectFrame(page);
});

test('default profile: TUNER is on the rail and STATION shows what gale-key sees', async ({ page }) => {
  await openStub(page);
  await page.keyboard.press('F8');
  await expect(page.getByTestId('rail-TUNER')).toBeVisible();
  await expect(page.getByTestId('st-scanner')).toBeVisible();
  await expect(page.getByTestId('st-gale-key')).toBeVisible();
  await page.keyboard.press('i');
  await expectHolds(page.getByTestId('station-keying'), 'station-keying-title');
});

test('head profile: RX LOG and CAPTURES name the one radio', async ({ page }) => {
  await openStub(page, '&profile=head');
  await page.keyboard.press('F8');
  await page.keyboard.press('y');
  await expect(page.getByTestId('screen-id')).toHaveText('RX-LOG');
  await expect(page.getByTestId('rxlog-list-row-0')).toContainText('draws857:PRAC-NET');
  await page.keyboard.press('q');
  await page.keyboard.press('v');
  await expect(page.getByTestId('screen-id')).toHaveText('CAPTURES');
  await expect(page.getByTestId('screen-CAPTURES')).toContainText('draws857');
  await expectFrame(page);
});
