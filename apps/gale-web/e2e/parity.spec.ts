// gale-term parity against the stub core, by keyboard and mouse in chromium: the state word, the
// start screen's panels, HELP (Shift+F1), DETAILS (n), SETTINGS (x), NO-DATA; Compose's template
// and precedence; a traffic form and a keymaster acceptance, each after a trusted keyboard y; and
// CAPTURES playback through the browser's own audio. No frequency appears anywhere, and nothing
// keys a transmitter: the stub's route is gale-tx WAV files.
import { expect, test, type Page } from '@playwright/test';
import { expectFrame, openStub, stubCalls, yes } from './helpers';
import { expectEntry, expectEntryLike, expectHolds, format, lead, pattern, upTo, words } from './sheet';

/** The SINAD reading as the signal strip and its title show it (radio/common.ts), score "?" or unknown. */
const compact = (reading: string, score: number | null) => format('radio-signal-compact', { reading, score: score ?? words('radio.score.unknown-short') });
const quality = (reading: string, score: number | null) => format('radio-signal-quality', { sinad: format('radio-sinad', { n: reading }), score: score ?? words('radio.score.unknown') });
/** The only service this station works, as Compose and FORMS show it. */
const onlyService = (why: string) => words('compose-service-only', { name: 'MARS', why });

type Stub = {
  __galeStub: {
    core: {
      calls: Record<string, unknown>[];
      outbox: { to: string; prec: string; body: string }[];
      forms: { ran: { action: string; fields: Record<string, string> }[]; cards: { station: string; keymaster: boolean }[] };
      radio: { storeMounted: boolean | null; txs: { end: number; signal_sinad_score: number }[] };
    };
  };
};
const core = <T>(page: Page, f: (c: Stub['__galeStub']['core']) => T) => page.evaluate(f as never) as Promise<T>;
const noDial = async (page: Page) => expect(await page.locator('body').innerText()).not.toMatch(/\b\d{3,5}\.\d{1,3}\b|[kM]Hz/i);
const help = (page: Page) => page.getByTestId('help-line');
const id = (page: Page) => page.getByTestId('screen-id');

test('the start screen: INCOMING, the call with SINAD and name, AMD in Received, the log line, CH SINAD SYNC, the strip', async ({ page }) => {
  await openStub(page);
  await expect(page.getByTestId('state-word')).toHaveAttribute('data-state', 'Incoming');
  await expect(page.getByTestId('state-word')).toHaveAttribute('data-text-id', 'state-word');
  await expectEntry(page.getByTestId('inc-call'), 'inc-call', { caller: 'AAM492', to: 'AAM491' });
  await expect(page.getByTestId('inc-detail')).toContainText(compact('16.0', 24));
  await expect(page.getByTestId('main-contacts')).toContainText(compact('16.0', 27));
  await expect(page.getByTestId('main-contacts')).toContainText(compact('14.1', null));
  await expect(page.getByTestId('inc-detail')).toContainText('Net Control');
  await expect(page.getByTestId('recv-AMD').first()).toContainText('AMD PRACTICE NET AT 1900Z');
  await expect(page.getByTestId('main-log')).toContainText(lead('main-log'));
  await expectEntry(page.getByTestId('sig-ch'), 'sig-ch.window', { name: 'PRAC-A', more: words('sig-ch.more', { n: 1 }), window: 1, windows: 3 });
  await expect(page.getByTestId('sig-sync')).toContainText(lead('sig-sync.wwv').trim());
  const sinad = page.getByTestId('sig-sinad');
  await expectEntry(sinad, 'sig-sinad', { quality: compact('16.0', 24) });
  await expect(sinad).toHaveAttribute('title', words('sig-sinad', { quality: quality('16.0', 24) }));
  const dbOnly = words('sig-sinad', { quality: format('radio-sinad', { n: '16.0' }) });
  await page.evaluate(() => document.fonts.ready.then(() => undefined));
  const widthDifference = await sinad.evaluate((el, dbText) => {
    const scoreText = el.textContent;
    const width = el.getBoundingClientRect().width;
    el.textContent = dbText;
    const previousWidth = el.getBoundingClientRect().width;
    el.textContent = scoreText;
    return width - previousWidth;
  }, dbOnly);
  expect(widthDifference).toBeLessThanOrEqual(0);
  await expectEntry(page.getByTestId('st-gps'), 'strip.gps-fix-sats', { sats: 9 });
  await expectEntry(page.getByTestId('st-health'), 'strip.health', { state: 'ok' });
  await expectFrame(page);
  await noDial(page);
});

test('MAIN shows an unavailable score in the same signal-strip slot', async ({ page }) => {
  await openStub(page);
  const sinad = page.getByTestId('sig-sinad');
  await expectEntry(sinad, 'sig-sinad', { quality: compact('16.0', 24) });
  await core(page, () => {
    const { txs } = (window as unknown as Stub).__galeStub.core.radio;
    [...txs].sort((a, b) => b.end - a.end)[0].signal_sinad_score = 31;
  });
  await expectEntry(sinad, 'sig-sinad', { quality: compact('16.0', null) });
  await expect(sinad).toHaveAttribute('title', words('sig-sinad', { quality: quality('16.0', null) }));
  await expect(page.getByTestId('inc-detail')).toContainText(compact('16.0', null));
  await expect(page.getByTestId('main-signal')).toBeInViewport({ ratio: 1 });
});

test('Shift+F1 from any screen; n opens DETAILS; the state word opens it too; x is SETTINGS under Station setup', async ({ page }) => {
  await openStub(page);
  await page.keyboard.press('m');
  await page.keyboard.press('Shift+F1');
  await expect(id(page)).toHaveText('HELP');
  await expectHolds(page.getByTestId('help-from'), 'screen-MSG-INBOX');
  await expect(page.getByTestId('help-states')).toContainText(upTo(words('radio.viewword.incoming'), ':'));
  await page.keyboard.press('Escape');
  await expect(id(page)).toHaveText('MSG-INBOX');
  await page.keyboard.press('q');
  await page.keyboard.press('n');
  await expect(id(page)).toHaveText('DETAILS');
  await expect(page.getByTestId('details-calls')).toContainText(`AAM492${words('details-calls-line.called', { called: 'AAM491' })}`);
  await expect(page.getByTestId('details-calls')).toContainText(quality('16.0', 24));
  await expect(page.getByTestId('details-calls')).toContainText(quality('14.1', null));
  await expect(page.getByTestId('details-lqa')).toContainText(quality('16.0', 27));
  await expect(page.getByTestId('details-lqa')).toContainText(quality('14.1', null));
  await page.keyboard.press('q');
  await page.getByTestId('state-word').click();
  await expect(id(page)).toHaveText('DETAILS');
  await page.keyboard.press('q');
  await page.keyboard.press('x');
  await expectEntry(help(page), 'note.station-only', { what: words('screen-SETTINGS') });
  await page.keyboard.press('F8');
  await page.keyboard.press('x');
  await expect(id(page)).toHaveText('SETTINGS');
  // The new profile keeps "what this box runs with" on DETAILS, not here.
  await expect(page.getByTestId('settings-table')).toHaveCount(0);
  await page.keyboard.press('Escape');
  await page.keyboard.press('n');
  await expect(id(page)).toHaveText('DETAILS');
  await expect(page.getByTestId('set-audio')).toHaveCount(0);
  await expectHolds(page.getByTestId('set-own_addresses'), 'others.kind-station');
  await expectHolds(page.getByTestId('set-send_queue'), 'set-send_queue.there');
  await expectFrame(page);
  await noDial(page);
});

test('NO DATA: the full-screen form from the start screen, then the band on every screen', async ({ page }) => {
  await openStub(page);
  await core(page, () => { (window as unknown as Stub).__galeStub.core.radio.storeMounted = false; });
  await expect(id(page)).toHaveText('NO-DATA', { timeout: 8000 });
  await expectHolds(page.getByTestId('nodata-why'), 'rstate.store-not-mounted');
  await page.keyboard.press('Enter');
  await page.keyboard.press('c');
  await expect(page.getByTestId('nodata-band')).toBeVisible();
  await expect(id(page)).toHaveText('MSG-COMPOSE');
});

test('Compose: Alt+P picks Priority, Alt+T another template; the send asks once and goes at that precedence', async ({ page }) => {
  await openStub(page);
  await page.keyboard.press('F2');
  await page.keyboard.type('AAM492');
  await page.keyboard.press('Tab');
  await page.keyboard.type('PICKED PRIORITY');
  await page.keyboard.press('Tab');
  await page.keyboard.type('Text of a priority message.');
  // The Urgency box is drawn from the form (compose_form): Alt+P has nothing to go to before it
  // answers. Wait for it, so the walk does not depend on the core answering faster than the typing.
  await expect(page.getByTestId('f-prec')).toBeVisible();
  await page.keyboard.press('Alt+p');
  await expect(page.getByTestId('f-prec')).toBeFocused();
  await page.getByTestId('f-prec').selectOption('P');
  const priority = words('shown-prec', { word: words('prec-P'), value: 'P' });
  await expectHolds(page.getByTestId('shown-prec'), 'shown-prec', { word: words('prec-P'), value: 'P' });
  // The send waits for the address book and the services list ("still loading" until they answer).
  await expect(page.getByTestId('shown')).toHaveAttribute('data-lists', 'read');
  await page.keyboard.press('Control+Enter');
  await expect(page.locator('[data-testid="confirm-line"][data-text-id="compose-ask-to-line"]')).toHaveText(pattern('compose-ask-to-line', { urgency: priority }));
  await yes(page);
  await expect(help(page)).toContainText(lead('compose-note-queued').trim());
  expect(await core(page, () => (window as unknown as Stub).__galeStub.core.outbox[0].prec)).toBe('P');
  await page.keyboard.press('F2');
  await page.keyboard.press('Alt+t');
  await expect(page.getByTestId('f-template')).toBeFocused();
  await page.getByTestId('f-template').selectOption('FREE_FORM');
  await expect.poll(() => core(page, () => (window as unknown as Stub).__galeStub.core.calls.filter((c) => c.cmd === 'compose_form').at(-1)?.template)).toBe('FREE_FORM');
});

test('FORMS: CARD_SEND asks with the traffic gate and queues after a trusted y; a click on Yes does nothing', async ({ page }) => {
  await openStub(page);
  await page.keyboard.press('F8');
  await page.keyboard.press('f');
  await expect(id(page)).toHaveText('FORMS');
  await page.getByTestId('forms-list-row-0').dblclick();
  await expect(id(page)).toHaveText('FORM-EDIT');
  await page.getByTestId('ff-to').selectOption('AAM493');
  // The form's service shows once the address book and the services list have answered.
  await expectEntry(page.getByTestId('form-service'), 'form-service', { text: words('compose-service-only', { name: 'MARS', why: words('form-edit.not-held', { dest: 'AAM493' }) }) });
  await page.keyboard.press('Control+Enter');
  const q = page.getByTestId('confirm');
  await expect(q.locator('[data-testid="confirm-line"][data-text-id="forms-gates.queues-line"]')).toHaveText(pattern('forms-gates.queues-line', { action: 'card_send' }));
  await expect(q.locator('[data-testid="confirm-line"][data-text-id="forms-gates.service-line"]')).toHaveText(words('forms-gates.service-line', { service: words('compose-service-only', { name: 'MARS', why: words('form-edit.not-held', { dest: 'AAM493' }) }) }));
  await page.waitForTimeout(400);
  await page.getByTestId('confirm-yes').click();
  await expectEntry(page.getByTestId('confirm-flash'), 'confirm.press-y');
  // gale-key: the built-in card form wrote its card before the question; the click keys nothing.
  expect(await core(page, () => (window as unknown as Stub).__galeStub.core.forms.ran.length)).toBe(1);
  expect(await stubCalls(page, 'key_confirm')).toBe(0);
  await yes(page, { id: 'forms-gates.queue-question' });
  await expect(help(page)).toHaveText(pattern('forms-gates.done', { form: 'CARD_SEND', action: 'card_send' }));
  await expectHolds(page.getByTestId('form-result'), 'form-result-title.done', { action: 'card_send' });
  expect(await core(page, () => (window as unknown as Stub).__galeStub.core.forms.ran)).toEqual([{ action: 'card_send', fields: { to: 'AAM493', service: 'mars' } }]);
  // The core's own page for the form.
  await page.keyboard.press('F1');
  await expect(page.getByTestId('guide-page')).toHaveAttribute('data-page', 'FORM-CARD_SEND');
});

test('KEYS: accept with the fingerprint typed as read, one question naming the one station', async ({ page }) => {
  await openStub(page);
  await page.keyboard.press('F8');
  await page.keyboard.press('j');
  await expect(id(page)).toHaveText('KEYS');
  await page.getByTestId('keys-list-row-0').click();
  await page.keyboard.press('a');
  await expect(page.getByTestId('f-fingerprint')).toBeFocused();
  await expect(page.getByTestId('f-fingerprint')).toHaveValue('');
  await page.keyboard.type('m2nx 7qpl 4trs 9wyz');
  await page.getByTestId('f-how').selectOption('in person');
  await page.keyboard.press('Control+Enter');
  await yes(page, { id: 'keys-acts.accept-question', slots: { station: 'AAM495' } });
  await expect(help(page)).toHaveText(pattern('keys-acts.accepted', { station: 'AAM495' }));
  expect(await core(page, () => (window as unknown as Stub).__galeStub.core.forms.cards.find((c) => c.station === 'AAM495')?.keymaster)).toBe(true);
});

test('CAPTURES: A plays the picked recording through the browser, S stops; no file name is ever on the page', async ({ page }) => {
  await openStub(page);
  await page.keyboard.press('F8');
  await page.keyboard.press('v');
  await expect(page.getByTestId('captures-list-row-1')).toBeVisible();
  await page.getByTestId('captures-list-row-1').click();
  await page.keyboard.press('A');
  await expectEntryLike(page.getByTestId('captures-playing'), 'captures-playing');
  await expect.poll(() => core(page, () => (window as unknown as Stub).__galeStub.core.calls.filter((c) => c.cmd === 'capture_audio').length)).toBeGreaterThan(0);
  await page.keyboard.press('t');
  await expect(page.getByTestId('captures-playing')).toHaveCount(0);
  expect(await page.content()).not.toMatch(/_PRACTICE|cap1|\.wav/);
  await noDial(page);
});

test('N10: a form changed on this box runs only after its ID is typed on the keyboard, Enter, then y', async ({ page }) => {
  await openStub(page);
  await page.keyboard.press('F8');
  await page.keyboard.press('f');
  await page.getByTestId('forms-list').getByText('WX_NET', { exact: true }).dblclick();
  await expect(page.getByTestId('form-gate')).toHaveAttribute('data-gate', 'unknown');
  await page.getByTestId('ff-name').fill('WX1');
  await expect(page.getByTestId('form-service')).toContainText(upTo(onlyService(''), ';'));
  await page.keyboard.press('Control+Enter');
  const q = page.getByTestId('confirm');
  await expect(q).toBeFocused();
  await expectEntry(page.getByTestId('confirm-typed'), 'confirm.typed-ask', { expect: 'WX_NET', typed: '' });
  await page.waitForTimeout(400);
  // A y before the ID is only a letter typed; a click on Yes does nothing.
  await page.keyboard.press('y');
  await page.getByTestId('confirm-yes').click();
  await expect(q).toBeVisible();
  for (let i = 0; i < 3; i++) await page.keyboard.press('Backspace');
  await page.keyboard.type('WX_NE');
  await page.keyboard.press('Enter');
  await expectEntry(page.getByTestId('confirm-flash'), 'confirm.not-exact');
  await page.keyboard.type('T');
  await page.keyboard.press('Enter');
  await expect(page.getByTestId('confirm-typed')).toHaveAttribute('data-done', 'true');
  expect(await core(page, () => (window as unknown as Stub).__galeStub.core.forms.ran.length)).toBe(0);
  await yes(page, { id: 'forms-gates.type-question', slots: { form: 'WX_NET' } });
  await expect(help(page)).toHaveText(pattern('forms-gates.done', { form: 'WX_NET', action: 'book_put' }));
  expect(await core(page, () => (window as unknown as Stub).__galeStub.core.forms.ran.at(-1)?.fields)).toEqual({ note: 'SET BY THE FORM', name: 'WX1', service: 'mars' });
});
