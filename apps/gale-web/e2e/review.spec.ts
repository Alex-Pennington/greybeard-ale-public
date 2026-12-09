// The adversarial review's findings, each as a walk in a real browser.
import { expect, test, type Page } from '@playwright/test';
import { openStub, stubCalls } from './helpers';
import { expectEntry, expectHolds, expectNotHolds } from './sheet';

type Stub = { latencyMs: number; muteReplies: boolean; muteMs: number | null; muteCmds: string[]; setDown(d: boolean): void; core: { outbox: unknown[] } };
const stub = (page: Page, fn: (s: Stub) => void) => page.evaluate(`(${fn.toString()})(window.__galeStub)`);

async function openDev(page: Page) {
  await openStub(page, '&screen=DEV-CONFIRM');
  await expect(page.getByTestId('screen-DEV-CONFIRM')).toBeVisible();
}

test('B1 probe: T then X with a 1.5 s core: X is refused, T asks, y transmits once and marks nothing', async ({ page }) => {
  await openDev(page);
  await stub(page, (s) => { s.latencyMs = 1500; });
  await page.keyboard.press('T');
  await page.keyboard.press('X');
  await expectHolds(page.getByTestId('help-line'), 'confirm.one-at-a-time');
  // With a 1.5 s core the write, the wait for written and the prepare come first (gale-key).
  await expectEntry(page.getByTestId('confirm-title'), 'dev-confirm.tx-title', {}, { timeout: 30000 });
  await page.waitForTimeout(400);
  await expectEntry(page.getByTestId('confirm-title'), 'dev-confirm.tx-title');
  await page.keyboard.press('y');
  await expect(page.getByTestId('confirm')).toHaveCount(0);
  await expect.poll(() => stubCalls(page, 'retransmit'), { timeout: 8000 }).toBe(1);
  expect(await stubCalls(page, 'mark_all')).toBe(0);
});

test('B1: a question asked on one screen never opens on another', async ({ page }) => {
  await openDev(page);
  await stub(page, (s) => { s.latencyMs = 800; });
  await page.keyboard.press('T');
  await page.keyboard.press('Escape'); // leave while the core is asked
  await expect(page.getByTestId('screen-id')).toHaveText('MAIN');
  await expectHolds(page.getByTestId('help-line'), 'confirm.dropped', {}, { timeout: 5000 });
  await expect(page.getByTestId('confirm')).toHaveCount(0);
});

test('B2: F8, b, F8 closes BBS-SETUP; Esc and its keys cannot bring it back', async ({ page }) => {
  await openStub(page);
  await page.keyboard.press('F8');
  await page.keyboard.press('b');
  await expect(page.getByTestId('screen-id')).toHaveText('BBS-SETUP');
  await page.keyboard.press('F8');
  await expectEntry(page.getByTestId('layer'), 'layer.operate');
  await expect(page.getByTestId('screen-id')).toHaveText('MAIN');
  await page.keyboard.press('Escape');
  await expect(page.getByTestId('screen-id')).toHaveText('MAIN');
  await page.keyboard.press('b');
  await expect(page.getByTestId('screen-id')).toHaveText('MAIN');
  await page.mouse.click(700, 300, { button: 'right' });
  await expect(page.getByTestId('screen-id')).toHaveText('MAIN');
});

test('N1: a send whose reply is lost says unknown, and the core did queue it', async ({ page }) => {
  await openStub(page);
  await page.keyboard.press('F2');
  await page.keyboard.type('AAM492');
  await page.keyboard.press('Tab');
  await page.keyboard.type('NET CHECK-IN');
  await page.keyboard.press('Tab');
  await page.keyboard.type('ALL WELL HERE');
  // gale-key: the send is written before the question, so its lost reply comes before any y.
  await expect(page.getByTestId('shown-routing')).toBeVisible();
  await stub(page, (s) => { s.muteReplies = true; s.muteMs = 300; s.muteCmds = ['compose_send']; });
  await page.keyboard.press('Control+Enter');
  await expectHolds(page.getByTestId('help-line'), 'confirm.unknown-send');
  await expect(page.getByTestId('confirm')).toHaveCount(0);
  await expectNotHolds(page.getByTestId('help-line'), 'confirm.not-sent');
  expect(await stubCalls(page, 'compose_send')).toBe(1);
  await stub(page, (s) => { s.muteReplies = false; });
  await expectEntry(page.getByTestId('st-queued'), 'strip.waiting', { n: 1 });
});

test('N6 and N7: under a question the rail and counters are inert, and the text size still works', async ({ page }) => {
  await openDev(page);
  await page.keyboard.press('X');
  await expect(page.getByTestId('confirm')).toBeFocused();
  // The new profile has no rail on this screen (sheet layout rail-screens); where there is one it is inert.
  if (await page.getByTestId('rail').count()) await page.getByTestId('rail-MSG-INBOX').click({ force: true });
  await page.getByTestId('st-failed').click({ force: true });
  await page.getByTestId('fkey-F3').click({ force: true });
  await expect(page.getByTestId('screen-id')).toHaveText('DEV-CONFIRM');
  await expect(page.getByTestId('confirm')).toBeVisible();
  const fontPx = () => page.evaluate(() => parseFloat(getComputedStyle(document.documentElement).fontSize));
  const base = await fontPx();
  await page.keyboard.press('Control+=');
  expect(await fontPx()).toBeCloseTo(base * 1.1, 1);
  await page.keyboard.press('Control+0');
  expect(await fontPx()).toBeCloseTo(base, 1);
  await expect(page.getByTestId('confirm')).toBeVisible();
  expect(await stubCalls(page, 'mark_all')).toBe(0);
});

test('N10: a fresh box shows first start, and no key leaves it', async ({ page }) => {
  await page.goto('/?stub=1&fresh=1');
  await expect(page.getByTestId('screen-first-run')).toBeVisible();
  await expect(page.getByTestId('screen-id')).toHaveText('first-run');
  for (const k of ['c', 'F2', 'F3', 'F8', 'F10', 'Escape', 'm']) await page.keyboard.press(k);
  await expect(page.getByTestId('screen-id')).toHaveText('first-run');
  await expect(page.getByTestId('rail-MSG-COMPOSE')).toHaveCount(0);
  // W4: F1 opens the guide from first start (the walkthrough), and Esc is the only way out of it.
  await page.keyboard.press('F1');
  await expect(page.getByTestId('screen-id')).toHaveText('guide');
  for (const k of ['c', 'F2', 'F8', 'F10']) await page.keyboard.press(k);
  await expect(page.getByTestId('screen-id')).toHaveText('guide');
  await page.keyboard.press('Escape');
  await expect(page.getByTestId('screen-id')).toHaveText('first-run');
});

test('N5: the built app loads under its CSP, with its fonts, and reaches nothing else', async ({ page }) => {
  const violations: string[] = [];
  const requests: string[] = [];
  page.on('console', (m) => { if (/Content Security Policy|Refused to/i.test(m.text())) violations.push(m.text()); });
  page.on('request', (r) => requests.push(r.url()));
  await page.addInitScript(() => {
    document.addEventListener('securitypolicyviolation', (e) => {
      (window as unknown as { __csp: string[] }).__csp = [...((window as unknown as { __csp?: string[] }).__csp ?? []), `${e.violatedDirective} ${e.blockedURI}`];
    });
  });
  await page.goto('http://127.0.0.1:4173/');
  await expect(page.getByTestId('frame')).toBeVisible();
  await expect(page.getByTestId('screen-id')).toHaveText('MAIN');
  // No core in this test: the strip says so, and the frame stands.
  await expect(page.getByTestId('st-core')).toHaveAttribute('data-text-id', /^strip\.core-(down|connecting)$/);
  const csp = await page.locator('meta[http-equiv="Content-Security-Policy"]').getAttribute('content');
  expect(csp).toContain("connect-src ws://127.0.0.1:4101");
  expect(await page.evaluate(async () => {
    await document.fonts.ready;
    return document.fonts.check('16px "IBM Plex Mono"') && [...document.fonts].some((f) => f.family.includes('IBM Plex Mono') && f.status === 'loaded');
  })).toBe(true);
  expect(await page.evaluate(() => (window as unknown as { __csp?: string[] }).__csp ?? [])).toEqual([]);
  expect(violations).toEqual([]);
  for (const u of requests) expect(u, u).toMatch(/^(http:\/\/127\.0\.0\.1:4173\/|ws:\/\/127\.0\.0\.1:4101\/|data:)/);
  // The stub and the dev screen are not in the production build.
  expect(await page.evaluate(() => 'location' in window && !('__galeStub' in window))).toBe(true);
  await page.goto('http://127.0.0.1:4173/?stub=1&screen=DEV-CONFIRM');
  await expect(page.getByTestId('screen-id')).toHaveText('MAIN');
  expect(await page.evaluate(() => '__galeStub' in window)).toBe(false);
});

test('typing straight after F2, before the form has loaded, lands in To', async ({ page }) => {
  await openStub(page);
  await stub(page, (s) => { s.latencyMs = 600; });
  await page.keyboard.press('F2');
  await page.keyboard.type('AAM492');
  await expect(page.getByTestId('f-to_station')).toHaveValue('AAM492');
  await expect(page.getByTestId('shown-prec')).toBeVisible({ timeout: 5000 });
  await expect(page.getByTestId('f-to_station')).toBeFocused();
});

async function fillCompose(page: Page) {
  await page.keyboard.press('F2');
  await expect(page.getByTestId('f-to_station')).toBeFocused();
  await expect(page.getByTestId('shown-prec')).toBeVisible();
  await page.keyboard.type('AAM492');
  await page.keyboard.press('Tab');
  await page.keyboard.type('NET CHECK-IN');
  await page.keyboard.press('Tab');
  await page.keyboard.type('ALL WELL HERE');
}

test('Q5 probe: 0.8 s core, Ctrl+Enter, Esc Esc, y (leave the typed message, walk defect 19), F8: no question opens, and a y sends nothing', async ({ page }) => {
  await openStub(page);
  await fillCompose(page);
  await stub(page, (s) => { s.latencyMs = 800; });
  await page.keyboard.press('Control+Enter');
  await page.keyboard.press('Escape');
  await page.keyboard.press('Escape');
  await page.keyboard.press('y');
  await page.keyboard.press('F8');
  await expect(page.getByTestId('screen-id')).toHaveText('MAIN');
  await expectEntry(page.getByTestId('layer'), 'layer.station');
  await expectHolds(page.getByTestId('help-line'), 'confirm.dropped', {}, { timeout: 5000 });
  await page.waitForTimeout(1000);
  await expect(page.getByTestId('confirm')).toHaveCount(0);
  await page.keyboard.press('y');
  await page.waitForTimeout(500);
  expect(await stubCalls(page, 'compose_send')).toBe(0);
});

test('Q6 probe: leave Compose and open it again during the check: no question, nothing sent', async ({ page }) => {
  await openStub(page);
  await fillCompose(page);
  await stub(page, (s) => { s.latencyMs = 800; });
  await page.keyboard.press('Control+Enter');
  await page.keyboard.press('Escape');
  await page.keyboard.press('Escape');
  await page.keyboard.press('F2');
  await expect(page.getByTestId('screen-id')).toHaveText('MSG-COMPOSE');
  await page.waitForTimeout(2500);
  await expect(page.getByTestId('confirm')).toHaveCount(0);
  await page.keyboard.press('y');
  expect(await stubCalls(page, 'compose_send')).toBe(0);
});
