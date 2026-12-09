// Station settings control (the design of 2026-11-26) against the stub core, which answers in the
// core's shapes at phoenix_nest_mars 18d33ed, at 1280x720: SETTINGS from settings_list's rows, a
// gate-none and a gate-confirm change with the real keyboard y, a row gale-web can't read refused,
// SCHEDULE edited prefilled, BOOK's entry in a service the core lists and its add-heard line (not
// in the core), STATION's call (the operator's, v1.9) and each service's own calls, CHANNELS by designator and label
// with the table of record's rows, modes and sources, no frequency anywhere, and its reload with the real y, the
// LISTEN ONLY prompt, and KEYS' masked tape box. Every value is
// made up. Screenshots go to $GALE_SHOTS (the worker's scratch dir), else test-results/shots.
import { expect, test, type Page } from '@playwright/test';
import { join } from 'node:path';
import { expectFrame, openStub, yes } from './helpers';
import { expectEntry, expectEntryLike, expectHolds, pattern, shows, upTo, words } from './sheet';

const SHOTS = process.env.GALE_SHOTS ?? join('test-results', 'shots');
const noDial = async (page: Page, where: string) => expect(await page.locator('body').innerText(), where).not.toMatch(/\b\d{3,5}\.\d{1,3}\b|[kM]Hz/i);
const help = (page: Page) => page.getByTestId('help-line');
type Stub = { __galeStub: { core: { settings: { op: { value: (k: string) => string; table: Record<string, unknown>[] } }; radio: { calls: Record<string, string[]>; worked: Set<string> } } } };
/** Row labels are the stub core's settings table (src/core/stub-optable.ts), as a core sends them. */
const STATION_CALL = 'Station call';
/** The confirm panel's line that shows entry `tag`. */
const line = (page: Page, tag: string) => page.locator(`[data-testid="confirm-line"][data-text-id="${tag}"]`);
const stubValue = (page: Page, k: string) => page.evaluate((key) => (window as unknown as Stub).__galeStub.core.settings.op.value(key), k);

async function pick(page: Page, list: string, text: string) {
  await page.locator(`[data-testid^="${list}-row-"]`, { hasText: text }).first().click();
}

test('SETTINGS: rows from the table; gate none and gate confirm set with y; a row gale-web cannot read says why', async ({ page }) => {
  await openStub(page);
  await page.keyboard.press('F8');
  await page.keyboard.press('x');
  await expect(page.getByTestId('screen-id')).toHaveText('SETTINGS');
  await expect(page.getByTestId('settings-rows')).toContainText(STATION_CALL);
  await expectFrame(page);
  await noDial(page, 'SETTINGS');
  await page.screenshot({ path: join(SHOTS, 'settings.png') });

  // v1.9: the call is the operator's (gate confirm); host plumbing is no row at all.
  await expect(page.getByTestId('settings-rows')).toContainText('PTT line');
  await expect(page.getByTestId('settings-rows')).not.toContainText('api-port');
  await expectEntry(shows(page.locator('[data-testid^="settings-rows-row-"]', { hasText: STATION_CALL }), 'setting-col.operator'), 'setting-col.operator', { gate: 'confirm' });
  // A row whose class gale-web can't read: shown locked; Enter says why, and nothing opens.
  await page.evaluate(() => (window as unknown as Stub).__galeStub.core.settings.op.table.push(
    { key: 'prac-odd', group: 'Traffic', label: 'Practice row', type: 'text', class: 'Operator', gate: 'none', applies: 'now', def: 'x' }));
  await page.keyboard.press('g');
  await expectEntry(shows(page.locator('[data-testid^="settings-rows-row-"]', { hasText: 'Practice row' }), 'setting-col.locked'), 'setting-col.locked');
  await pick(page, 'settings-rows', 'Practice row');
  await page.keyboard.press('Enter');
  await expectEntryLike(help(page), 'settings.locked', { label: 'Practice row' });
  await expect(page.getByTestId('confirm')).toHaveCount(0);

  // Gate none: one question, y.
  await pick(page, 'settings-rows', 'Tries before a message fails');
  await page.keyboard.press('Enter');
  await page.getByTestId('f-setting').fill('5');
  await page.keyboard.press('Control+Enter');
  await yes(page, words('act.set.ask'));
  await expectHolds(help(page), 'act.set.is', { label: 'Tries before a message fails', value: '5' });
  await expectHolds(help(page), 'act.set.restart');
  expect(await stubValue(page, 'max-attempts')).toBe('5');

  // Gate confirm (gale-web's least gate on expire-h): the value typed, Enter, then y.
  await pick(page, 'settings-rows', 'Expire after');
  await page.keyboard.press('Enter');
  await page.getByTestId('f-setting').fill('96');
  await page.keyboard.press('Enter');
  await expect(page.getByTestId('confirm-typed')).toBeVisible();
  await page.screenshot({ path: join(SHOTS, 'settings-confirm.png') });
  await page.keyboard.type('96');
  await page.keyboard.press('Enter');
  await expect(page.getByTestId('confirm-typed')).toHaveAttribute('data-done', 'true');
  await yes(page, { id: 'act.type.set', slots: { word: '96' } });
  await expectHolds(help(page), 'act.set.is', { label: 'Expire after', value: '96 h' });
  expect(await stubValue(page, 'expire-h')).toBe('96');
});

test('SCHEDULE, BOOK, STATION: prefilled edit saved; a book entry in a service the core lists, one moved between services typed first; the call the operator\'s; no frequency', async ({ page }) => {
  await openStub(page, '&services=mars,amateur');
  await page.keyboard.press('F8');
  await page.keyboard.press('x');
  await page.keyboard.press('n');
  await expect(page.getByTestId('screen-id')).toHaveText('SCHEDULE');
  await pick(page, 'schedule', 'PRACTICE NET');
  await page.keyboard.press('Enter');
  await expect(page.getByTestId('f-time')).toHaveValue('0100');
  await expect(page.getByTestId('f-channel')).toHaveValue('PRAC-B');
  await page.getByTestId('f-minutes').fill('90');
  await page.keyboard.press('Enter');
  await yes(page, { id: 'act.ask.change' });
  await expectHolds(help(page), 'act.sched.saved', { name: 'PRACTICE NET' });
  await expect(page.locator('[data-testid^="schedule-row-"]', { hasText: 'PRACTICE NET' })).toContainText('90');
  await expect(page.locator('body')).not.toContainText('gale-rx');
  await expectFrame(page);
  await noDial(page, 'SCHEDULE');
  await page.screenshot({ path: join(SHOTS, 'schedule.png') });

  await page.keyboard.press('Escape');
  await page.keyboard.press('b');
  await expect(page.getByTestId('screen-id')).toHaveText('BOOK');
  await expectEntry(page.getByTestId('book-auto-unavailable'), 'book-auto-unavailable', { why: words('book-auto.missing') });
  await page.keyboard.press('t');
  await expectHolds(help(page), 'book-auto.missing');
  await expect(page.getByTestId('confirm')).toHaveCount(0);
  // A new entry: its service picked from the services the core lists, one plain y.
  await page.keyboard.press('a');
  await page.getByTestId('f-name').fill('prac four');
  await page.getByTestId('f-call').fill('prac-4');
  await expect(page.getByTestId('f-service').locator('option')).toHaveText([words('book-field.service.pick'), 'MARS', 'Amateur']);
  await page.getByTestId('f-service').selectOption('mars');
  await page.getByTestId('f-call').press('Enter');
  await yes(page, { id: 'act.ask.add' });
  await expectHolds(help(page), 'act.book.added', { name: 'PRAC FOUR' });
  await expect(page.locator('[data-testid^="book-row-"]', { hasText: 'PRAC FOUR' })).toContainText('mars');
  // Moved to another service: its name typed on the question first.
  await pick(page, 'book', 'PRAC FOUR');
  await page.keyboard.press('Enter');
  await page.getByTestId('f-service').selectOption('amateur');
  await page.getByTestId('f-call').press('Enter');
  await expectEntry(page.getByTestId('confirm-question'), 'act.type.save', { word: 'PRAC FOUR' });
  await expect(line(page, 'act.book.service')).toHaveText(pattern('act.book.service', { service: 'Amateur', was: words('act.book.was', { was: 'MARS' }) }));
  await page.keyboard.type('PRAC FOUR');
  await page.keyboard.press('Enter');
  await yes(page);
  await expectHolds(help(page), 'act.book.saved', { name: 'PRAC FOUR' });
  await expect(page.locator('[data-testid^="book-row-"]', { hasText: 'PRAC FOUR' })).toContainText('amateur');
  await expectFrame(page);
  await noDial(page, 'BOOK');
  await page.screenshot({ path: join(SHOTS, 'book.png') });

  await page.keyboard.press('q');
  await page.keyboard.press('i');
  await expect(page.getByTestId('screen-id')).toHaveText('STATION');
  await expect(page.getByTestId('station-call-locked')).toHaveCount(0);
  // The core's settings row of that label (the stub's table), not a sheet word.
  await expect(page.getByTestId('station-rows')).toContainText('Service calls');
  await expect(page.getByTestId('station-rows')).not.toContainText('Worlds');
  await expect(page.getByTestId('station-service-call')).toHaveText('N0CALL');
  await expect(page.getByTestId('station-keying')).not.toContainText('Worlds');
  await expectFrame(page);
  await noDial(page, 'STATION');
  await page.screenshot({ path: join(SHOTS, 'station.png') });
});

test("CHANNELS: the plan by designator and label and the table of record's rows with mode and source, never a frequency; a label is one y, a transmit antenna typed first; r reloads the table with one y", async ({ page }) => {
  await openStub(page);
  await page.keyboard.press('F8');
  await page.keyboard.press('x');
  await page.keyboard.press('c');
  await expect(page.getByTestId('screen-id')).toHaveText('CHANNELS');
  await expect(page.getByTestId('channels-row-0')).toContainText('PRAC-A');
  await expect(page.getByTestId('channels-row-0')).toContainText('PRAC-NET-A');
  await expectFrame(page);
  await noDial(page, 'CHANNELS');
  expect(await page.locator('body').innerText()).not.toMatch(/Frequency/);
  // The table of record's rows: their mode and source, from the station controller through the core.
  await expectEntryLike(page.getByTestId('channels-record'), 'channels-record', { n: 2 });
  await expect(page.locator('[data-testid^="channels-row-"]', { hasText: 'PRAC-R' })).toContainText('USB');
  await expectEntry(shows(page.locator('[data-testid^="channels-row-"]', { hasText: 'PRAC-R' }), 'channels-source.not-loaded'), 'channels-source.not-loaded');
  await page.screenshot({ path: join(SHOTS, 'channels.png') });

  await pick(page, 'channels', 'PRAC-B');
  await page.keyboard.press('Enter');
  for (const id of ['f-frequency', 'f-unit', 'f-mode']) await expect(page.getByTestId(id)).toHaveCount(0);
  await expect(page.getByTestId('f-label')).toHaveValue('');
  await expect(page.getByTestId('f-use')).toHaveValue('SCAN');
  await expect(page.getByTestId('f-service')).toHaveValue('mars');
  await page.screenshot({ path: join(SHOTS, 'channels-edit.png') });
  // A label that looks like a frequency: not saved, and nothing asked.
  await page.getByTestId('f-label').fill('2223.5');
  await page.getByTestId('f-label').press('Enter');
  await expectEntryLike(help(page), 'channels-say.not-saved');
  await expect(page.getByTestId('confirm')).toHaveCount(0);
  // A label: one y.
  await page.getByTestId('f-label').fill('prac-hfn-b');
  await page.getByTestId('f-label').press('Enter');
  const q = page.getByTestId('confirm');
  await expect(line(page, 'act.chan.line')).toHaveText(pattern('act.chan.line', { label: 'PRAC-HFN-B' }));
  await expectEntry(page.getByTestId('confirm-question'), 'act.ask.save');
  await yes(page);
  await expectHolds(help(page), 'act.chan.result', { name: 'PRAC-B', what: words('act.chan.result.saved') });
  await expect(page.getByTestId('channels-edit')).toHaveCount(0);
  await expect(page.locator('[data-testid^="channels-row-"]', { hasText: 'PRAC-B' })).toContainText('PRAC-HFN-B');
  // The transmit antenna: the designator typed first.
  await pick(page, 'channels', 'PRAC-B');
  await page.keyboard.press('Enter');
  await page.getByTestId('f-ant_tx').selectOption('1');
  await page.getByTestId('f-label').press('Enter');
  await expect(line(page, 'act.chan.line')).toHaveText(pattern('act.chan.line', { tx: 1, was: words('act.chan.was', { was: 2 }) }));
  await expectEntry(page.getByTestId('confirm-question'), 'act.type.save', { word: 'PRAC-B' });
  await page.keyboard.type('PRAC-B');
  await page.keyboard.press('Enter');
  await yes(page);
  await expectHolds(help(page), 'act.chan.result', { name: 'PRAC-B', what: words('act.chan.result.saved') });
  await noDial(page, 'CHANNELS after a save');
  // Nothing sent carried a frequency, a unit or a mode.
  const puts = await page.evaluate(() => (window as unknown as { __galeStub: { core: { calls: Record<string, unknown>[] } } }).__galeStub.core.calls.filter((c) => c.cmd === 'channel_put'));
  expect(puts).toHaveLength(2);
  for (const c of puts) for (const k of ['frequency', 'unit', 'mode']) expect(Object.keys(c)).not.toContain(k);

  // r: the reload of the table of record, one y; PRAC-R is then in the plan, from the table.
  await page.keyboard.press('r');
  await expectEntry(line(page, 'act.reload.l1'), 'act.reload.l1');
  await expectEntry(page.getByTestId('confirm-question'), 'act.reload.ask');
  await yes(page);
  await expect(help(page)).toHaveText(new RegExp(`^${pattern('act.reload.counts', { added: 1, changed: 0, same: 0 }).source}`));
  await expect(page.locator('[data-testid^="channels-row-"]', { hasText: 'PRAC-R' })).toContainText(/table of record$/);
  await page.screenshot({ path: join(SHOTS, 'channels-reloaded.png') });
  await noDial(page, 'CHANNELS after the reload');

  // Back on SETTINGS, nothing of it shows.
  await page.keyboard.press('Escape');
  await expect(page.getByTestId('screen-id')).toHaveText('SETTINGS');
  await noDial(page, 'SETTINGS after CHANNELS');
});

test("LISTEN ONLY at startup: MAIN asks for the service's call, typed again on the question; then the prompt goes", async ({ page }) => {
  await openStub(page, '&listen=1');
  await expectHolds(page.getByTestId('listen-only'), 'listen-only.word');
  const box = page.getByTestId('f-service-call');
  await expect(box).toBeFocused();
  await expectFrame(page);
  await page.screenshot({ path: join(SHOTS, 'listen-only.png') });
  await page.keyboard.type('n0call');
  await page.keyboard.press('Enter');
  await expectEntry(page.getByTestId('confirm-question'), 'act.type.set', { word: 'N0CALL' });
  await page.keyboard.type('N0CALL');
  await page.keyboard.press('Enter');
  await yes(page);
  await expectHolds(help(page), 'act.ident.set', { name: 'Amateur', got: 'N0CALL', scanner: '', err: '' });
  expect(await page.evaluate(() => (window as unknown as Stub).__galeStub.core.radio.calls.amateur)).toEqual(['N0CALL']);
  await expect(page.getByTestId('call-prompt')).toHaveCount(0, { timeout: 15_000 });
  // MAIN's letters work again, once the question's settle window is past: the first MAIN letter
  // inside it is taken as a double-tapped y and swallowed (keys.ts QUESTION_SETTLE_MS). The calls
  // (the services list) is read again at once, so the prompt is gone before the window is.
  await page.waitForTimeout(600);
  await page.keyboard.press('m');
  await expect(page.getByTestId('screen-id')).toHaveText('MSG-INBOX');
});

/** The core's CNSA 2.0 label for a tape with no COMPLIANCE line, as it words it. */
const CNSA_NO = 'not CNSA 2.0 compliant';

test('KEYS: the pasted key tape is masked on screen and never in the question or the line after it', async ({ page }) => {
  await openStub(page);
  await page.keyboard.press('F8');
  await page.keyboard.press('j');
  await expect(page.getByTestId('screen-id')).toHaveText('KEYS');
  await page.keyboard.press('L');
  const box = page.getByTestId('f-tape');
  await expect(box).toBeFocused();
  await page.keyboard.type('TAPE PRACX');
  await page.keyboard.press('Enter');
  await page.keyboard.type('KEY 00 MADEUPKEYMATERIALQX7');
  expect(await box.evaluate((e) => getComputedStyle(e).getPropertyValue('-webkit-text-security'))).toBe('disc');
  await page.screenshot({ path: join(SHOTS, 'keys-tape-masked.png') });
  await page.keyboard.press('Control+Enter');
  const q = page.getByTestId('confirm');
  await expectEntry(page.getByTestId('confirm-question'), 'act.keys.load.type', { word: 'LOAD' });
  expect(await q.innerText()).not.toMatch(/MADEUPKEYMATERIAL/);
  await page.keyboard.type('LOAD');
  await page.keyboard.press('Enter');
  await yes(page);
  // The core's CNSA 2.0 label, as it words it, beside the tape and beside each key: a tape with
  // no COMPLIANCE line is not compliant.
  const tape = words('act.keys.tape', {
    tape: words('act.keys.tape-named', { tape: 'PRACX' }), net: words('act.keys.for', { net: 'PRACX-NET' }),
    label: words('act.keys.compliance', { label: CNSA_NO }), added: 1 });
  await expectHolds(help(page), 'act.keys.loaded', { tape: upTo(tape, '{already}').replace(/, $/, '') });
  await expect(page.getByTestId('keys-tape')).toContainText(`PRACX01${words('keys.key-beside', { beside: `PRACX-NET, ${CNSA_NO}` })}`);
  await expectEntry(page.getByTestId('keys-now'), 'keys-now', { keys: `PRAC1${words('keys.key-beside', { beside: `PRACTICE-NET, ${CNSA_NO}` })}` });
  expect(await page.locator('body').innerText()).not.toMatch(/MADEUPKEYMATERIAL/);
});
