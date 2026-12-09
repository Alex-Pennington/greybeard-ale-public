// Services (roadmap #18, stage 2) against the stub core, whose practice tables are data
// (src/core/stub-services.json), in a real browser with a real keyboard y: a message to an address
// of a service that is off is refused before any question (its service is its address's, from the
// address book); a plain message to an address of another service is asked with its service, the
// channel the controller chose and the station ID, and keyed on the y; each other service's log
// sits beside COMPOSE, read only, with its "old" mark; the services worked show on the status line;
// SETTINGS turns a service off and on, and its channels leave and rejoin the scan. When the radio
// moves between the question and the y, the y is asked again with the new channel. Made-up values.
import { expect, test, type Page } from '@playwright/test';
import { openStub, stubCalls, yes } from './helpers';
import { expectEntry, expectHolds, pattern, words } from './sheet';

/** COMPOSE's service row: its label and the service the address book gives the address. */
async function shownService(page: Page, name: string) {
  // The new profile folds this row under "N more, filled in" (E15); Alt+M opens it, once.
  await expect(page.getByTestId('shown-routing')).toBeVisible();
  if ((await page.getByTestId('shown-more').count()) > 0 && (await page.getByTestId('shown-service').count()) === 0) await page.keyboard.press('Alt+m');
  await expectEntry(page.getByTestId('shown-service-label'), 'shown-service-label');
  await expectEntry(page.getByTestId('shown-service-value'), 'compose-service-book', { name });
}
/** The confirm panel's line that shows entry `tag`. */
const line = (page: Page, tag: string) => page.locator(`[data-testid="confirm-line"][data-text-id="${tag}"]`);


async function compose(page: Page, to: string, subject: string, text: string) {
  await page.getByTestId('f-to_station').fill(to);
  await page.getByTestId('f-subject').fill(subject);
  await page.getByTestId('f-text').fill(text);
  await page.getByTestId('f-text').press('Control+Enter');
}

test('a message to an address of a service that is off is refused before any question; nothing is sent', async ({ page }) => {
  await openStub(page, '&services=amateur');
  await expect(page.getByTestId('st-services')).toHaveText('AMATEUR');
  await page.keyboard.press('c');
  await page.getByTestId('f-to_station').fill('PRAC-TWO');
  await shownService(page, 'MARS');
  await expect(page.getByTestId('shown-routing')).toBeVisible();
  await compose(page, 'PRAC-TWO', 'HELLO', 'PRACTICE');
  await expectHolds(page.getByTestId('help-line'), 'services.refuse-off', { what: words('compose-ask-what-message', { to: 'PRAC-TWO' }), name: 'MARS' });
  await expect(page.getByTestId('confirm')).toHaveCount(0);
  expect(await stubCalls(page, 'compose_send')).toBe(0);
});

test('a plain message to an amateur address: the y question names the service, the channel the controller chose and the station ID, and the y keys it', async ({ page }) => {
  await openStub(page, '&services=mars,amateur');
  // An amateur station in the address book (made up): its entry says which service it belongs to.
  await page.evaluate(() => {
    const book = (window as unknown as { __galeStub: { core: { settings: { book: Record<string, unknown>[] } } } }).__galeStub.core.settings.book;
    book.push({ name: 'PRACTICE HAM', kind: 'station', call: 'PRAC-HAM', ri: '', ale: '', members: [], note: '', source: 'local', service: 'amateur' });
  });
  await expect(page.getByTestId('st-services')).toHaveText('MARS + AMATEUR');
  await page.keyboard.press('c');
  await page.getByTestId('f-to_station').fill('PRAC-HAM');
  // The service comes from the address, with no station-wide switch; the form follows it.
  await shownService(page, 'Amateur');
  await expect(page.getByTestId('f-service')).toHaveCount(0);
  // No per-service gate on formats (ROADMAP 2026-11-29 22:28Z, core ee0b898): the amateur
  // service takes the usual template too, so the form stays on it. The member picks PLAIN (Alt+T).
  await expect(page.getByTestId('f-template')).toHaveValue('GENADMIN_SIMPLE');
  await page.keyboard.press('Alt+t');
  await expect(page.getByTestId('f-template')).toBeFocused();
  await page.getByTestId('f-template').selectOption('PLAIN');
  await expect(page.getByTestId('f-template')).toHaveValue('PLAIN');
  await expect(page.getByTestId('shown-to_station')).toBeVisible();
  await compose(page, 'PRAC-HAM', 'HELLO', 'PRACTICE');
  const q = page.getByTestId('confirm');
  await expect(line(page, 'confirm.keys-line')).toHaveText(pattern('confirm.keys-line', { service: 'AMATEUR', channel: 'PRAC-HFL-2' }));
  await expect(q).toContainText(pattern('confirm.station-id', { id: words('confirm.id-goes') }));
  await expect(q).not.toContainText(/transmit world|transmits|tx.world|kHz|MHz/i);
  await yes(page);
  await expect(page.getByTestId('help-line')).toHaveText(pattern('confirm.asked-of-gale-key'));
  const sent = await page.evaluate(() => (window as unknown as { __galeStub: { core: { calls: Record<string, unknown>[] } } }).__galeStub.core.calls.filter((c) => c.cmd === 'compose_send'));
  expect(sent).toHaveLength(1);
  expect(sent[0]).toMatchObject({ service: 'amateur', template: 'PLAIN', to_station: 'PRAC-HAM' });
  expect(await stubCalls(page, 'key_confirm')).toBe(1);
});

test('Compose keeps a queued send waiting through the turnaround gap and then asks for y', async ({ page }) => {
  await openStub(page);
  await page.evaluate(() => {
    const core = (window as unknown as { __galeStub: { core: { writeTickMs: number } } }).__galeStub.core;
    core.writeTickMs = 11_500;
  });
  await page.keyboard.press('c');
  await compose(page, 'PRAC-TWO', 'TURNAROUND', 'PRACTICE');
  await expect(page.getByTestId('help-line')).toHaveText(pattern('confirm.write-pending'));
  await expect(page.getByTestId('confirm')).toHaveCount(0);
  expect(await stubCalls(page, 'key_prepare')).toBe(0);
  await expectEntry(page.getByTestId('confirm-question'), 'send-question', {}, { timeout: 15_000 });
  expect(await stubCalls(page, 'key_confirm')).toBe(0);
  await yes(page);
  await expect(page.getByTestId('help-line')).toHaveText(pattern('confirm.asked-of-gale-key'));
  expect(await stubCalls(page, 'key_confirm')).toBe(1);
});

test('the radio moved since the question: the kiosk asks the y again by itself with the new channel, and only the second y keys', async ({ page }) => {
  type Core = { sendChannel: Record<string, string>; keyAsked: string[] };
  const stub = <T>(f: (c: Core) => T) => page.evaluate(f as never) as Promise<T>;
  await openStub(page);
  await page.keyboard.press('c');
  await page.getByTestId('f-to_station').fill('PRAC-TWO');
  await shownService(page, 'MARS');
  await expect(page.getByTestId('shown-routing')).toBeVisible();
  await compose(page, 'PRAC-TWO', 'HELLO', 'PRACTICE');
  const q = page.getByTestId('confirm');
  await expect(line(page, 'confirm.keys-line')).toHaveText(pattern('confirm.keys-line', { service: 'MARS', channel: 'PRAC-A' }));
  // The radio moves on its schedule while the question is open (the controller's channel for the service).
  await stub(() => { (window as unknown as { __galeStub: { core: Core } }).__galeStub.core.sendChannel.mars = 'PRAC-B'; });
  await expect(q).toBeFocused();
  await page.waitForTimeout(400);
  await page.keyboard.press('y');
  // Nothing was sent; the y is asked again, in place, showing the new channel.
  await expect(line(page, 'confirm.moved-line')).toHaveText(pattern('confirm.moved-line', { was: 'PRAC-A', now: 'PRAC-B' }));
  await expect(line(page, 'confirm.keys-line')).toHaveText(pattern('confirm.keys-line', { service: 'MARS', channel: 'PRAC-B' }));
  await expect(q).not.toContainText(/kHz|MHz/i);
  expect(await stub(() => (window as unknown as { __galeStub: { core: Core } }).__galeStub.core.keyAsked.length)).toBe(0);
  await yes(page, { id: 'send-question' });
  await expect(page.getByTestId('help-line')).toHaveText(pattern('confirm.asked-of-gale-key'));
  expect(await stub(() => (window as unknown as { __galeStub: { core: Core } }).__galeStub.core.keyAsked.length)).toBe(1);
  expect(await stubCalls(page, 'key_confirm')).toBe(2);
});

test("a station working two services shows the other service's log beside COMPOSE, read only, with the old mark", async ({ page }) => {
  await openStub(page, '&services=mars,amateur');
  await expect(page.getByTestId('st-services')).toHaveText('MARS + AMATEUR');
  await page.keyboard.press('c');
  const ham = page.locator('[data-testid="reference-log"][data-service="amateur"]');
  await expect(ham).toBeVisible();
  await expect(ham.getByTestId('reference-log-row')).toHaveCount(3);
  await expect(ham.getByTestId('reference-old')).toHaveCount(1);
  await expect(page.getByTestId('f-text')).toHaveValue('');
});

test('SETTINGS: the services listed; one turned off with one y leaves the scan and the strip, and turned on again it rejoins', async ({ page }) => {
  type Core = { radio: { worked: Set<string> }; calls: Record<string, unknown>[]; handle: (r: Record<string, unknown>) => Record<string, unknown> };
  const scan = () => page.evaluate(() => {
    const c = (window as unknown as { __galeStub: { core: Core } }).__galeStub.core;
    return (c.handle({ cmd: 'scanner_status' }).scanner as { services: string[] }).services;
  });
  await openStub(page, '&services=mars,amateur');
  await expect(page.getByTestId('st-services')).toHaveText('MARS + AMATEUR');
  expect(await scan()).toEqual(['mars', 'amateur']);
  await page.keyboard.press('F8');
  await page.keyboard.press('x');
  await expect(page.getByTestId('screen-id')).toHaveText('SETTINGS');
  await expect(page.getByTestId('services-rows-row-0')).toContainText('MARS');
  await expect(page.getByTestId('services-rows-row-1')).toContainText('Amateur');
  // Off: s, down to Amateur, Space, Ctrl+Enter, one y.
  await page.keyboard.press('s');
  await page.keyboard.press('ArrowDown');
  await page.keyboard.press('ArrowDown');
  await page.keyboard.press(' ');
  await expectEntry(page.getByTestId('services-rows-row-1').getByTestId('service-pick'), 'service-pick.off');
  await page.keyboard.press('Control+Enter');
  await expect(line(page, 'act.svc.turned-off')).toHaveText(words('act.svc.turned-off', { names: 'Amateur' }));
  // "Set it?" is the words of more than one entry, so the panel names none: the words are checked.
  await yes(page, words('act.set.ask'));
  await expect(page.getByTestId('help-line')).toContainText([words('act.svc.worked', { names: 'MARS' }), words('act.svc.off', { names: 'Amateur' }), words('act.svc.told')].join('; '));
  await expect(page.getByTestId('st-services')).toHaveText('MARS');
  // "off" is the words of more than one entry, so the cell names none: the words are checked.
  await expect(page.getByTestId('services-rows-row-1').getByTestId('service-state')).toHaveText(words('service-state.off'));
  expect(await scan()).toEqual(['mars']);
  // On again.
  await page.keyboard.press('s');
  await page.keyboard.press('ArrowDown');
  await page.keyboard.press('ArrowDown');
  await page.keyboard.press(' ');
  await page.keyboard.press('Control+Enter');
  await expect(line(page, 'act.svc.turned-on')).toHaveText(words('act.svc.turned-on', { names: 'Amateur' }));
  await yes(page, words('act.set.ask'));
  await expect(page.getByTestId('st-services')).toHaveText('MARS + AMATEUR');
  expect(await scan()).toEqual(['mars', 'amateur']);
  const sets = await page.evaluate(() => (window as unknown as { __galeStub: { core: Core } }).__galeStub.core.calls.filter((c) => c.cmd === 'settings_set'));
  expect(sets.map((c) => [c.key, c.value])).toEqual([['services', 'mars'], ['services', 'mars amateur']]);
});
