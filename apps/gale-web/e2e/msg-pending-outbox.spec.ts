// W1 walk against the stub core: MSG-OUTBOX and MSG-PENDING, by keyboard and by mouse. Every
// change is a question answered by a trusted keyboard y; release and requeue are traffic.
import { expect, test, type Page } from '@playwright/test';
import { expectFrame, openStub, stubCalls, yes } from './helpers';
import { expectEntry, expectHolds, literal, pattern, upTo, words } from './sheet';

/** An outbound message's state as the lists show it: the state's word and its code. */
const outState = (code: string) => words('out-state', { word: words(`out-state-${code}`), state: code.toUpperCase() });
/** Queued, or already written for gale-key: either is "waiting" here. */
const waitingOrWritten = () => new RegExp(`${literal(outState('written'))}|${literal(outState('queued'))}`);
const marked3 = { id: 'ask-mark-all.lines', slots: { n: 3, list: words('ask-mark-all.list-pending'), state: words('ask-mark-all.state-processed') } };
/** One of MSG-PENDING's counts: the entry that names it, and the number beside it. */
async function count(page: Page, which: 'needs-action' | 'format-errors', n: number) {
  const c = page.getByTestId(`pending-counts-${which}`);
  await expect(c).toHaveAttribute('data-text-id', `pending-counts-${which}`);
  await expect(c.locator('b')).toHaveText(String(n));
}

test('MSG-OUTBOX by keyboard and mouse: hold, release, cancel, requeue', async ({ page }) => {
  await openStub(page);
  await page.evaluate(() => {
    const s = (window as unknown as { __galeStub: { core: { handle: (r: Record<string, string>) => unknown; writes: boolean } } }).__galeStub;
    // It stays queued, so h may hold it: the core holds only queued traffic (#28 item 4).
    s.core.writes = false;
    s.core.handle({ cmd: 'compose_send', template: 'GENADMIN_SIMPLE', service: 'mars', routing: 'AAM492', to: 'AAM492', subj: 'S', remarks: 'T' });
  });
  await page.keyboard.press('o');
  await expect(page.getByTestId('outbox-row-0')).toContainText(outState('queued'));
  await expect(page.getByTestId('outbox-row-0')).toContainText('#1');
  await page.keyboard.press('h');
  await expectEntry(page.getByTestId('help-line'), 'msg.pick-first'); // B1
  await page.keyboard.press('ArrowDown');
  await page.keyboard.press('h');
  await expect(page.getByTestId('confirm')).toHaveCount(0); // acts at once (calls.ts DIRECT)
  await expect(page.getByTestId('outbox-row-0')).toContainText(outState('held'));
  // From here the core writes what it queues, as a station's does.
  await page.evaluate(() => {
    (window as unknown as { __galeStub: { core: { writes: boolean } } }).__galeStub.core.writes = true;
  });
  await page.keyboard.press('r');
  await yes(page, { id: 'gate.wav-queued' });
  // The y's act runs on to gale-key's confirm (no sooner than 0.6 s after its prepare): one question at a time.
  await expect(page.getByTestId('help-line')).toHaveText(pattern('confirm.asked-of-gale-key'));
  await expect(page.getByTestId('outbox-row-0')).toContainText(waitingOrWritten());
  await page.getByTestId('outbox-row-0').click();
  await page.getByTestId('action-x').click();
  await yes(page, { id: 'ask-cancel.title', slots: { id: 'AAM491-17' } });
  await expect(page.getByTestId('outbox-row-0')).toContainText(outState('cancelled'));
  await page.getByTestId('action-a').click();
  await yes(page, { id: 'ask-requeue.title', slots: { id: 'AAM491-17' } });
  await expect(page.getByTestId('outbox-row-0')).toContainText(waitingOrWritten());
  for (const c of ['hold', 'release', 'cancel', 'requeue']) expect(await stubCalls(page, c), c).toBe(1);
  await page.getByTestId('st-queued').click(); // the counter opens this screen: already here
  await page.getByTestId('outbox-row-0').dblclick();
  await expect(page.getByTestId('screen-id')).toHaveText('MSG-VIEW');
  await expect(page.getByTestId('action-k')).toHaveCount(0);
});

test('MSG-OUTBOX: release and requeue are refused off the pinned route and in training, before any question', async ({ page }) => {
  await openStub(page);
  await page.evaluate(() => {
    const s = (window as unknown as { __galeStub: { core: { handle: (r: Record<string, string>) => unknown; modem: string; writes: boolean } } }).__galeStub;
    s.core.writes = false;
    s.core.handle({ cmd: 'compose_send', template: 'GENADMIN_SIMPLE', service: 'mars', routing: 'AAM492', to: 'AAM492', subj: 'S', remarks: 'T' });
    s.core.modem = 'STANAG 5066 node';
  });
  await page.keyboard.press('o');
  await expect(page.getByTestId('outbox-row-0')).toBeVisible();
  await page.keyboard.press('ArrowDown');
  await page.keyboard.press('h');
  await expect(page.getByTestId('help-line')).toHaveText(pattern('do-hold.refused')); // N2
  // l and R are offered on a held message only (#28 item 4: the core releases a held one and
  // requeues no queued one).
  await expect(page.getByTestId('action-r')).toHaveCount(0);
  await expect(page.getByTestId('action-a')).toHaveCount(0);
  await page.evaluate(() => {
    const s = (window as unknown as { __galeStub: { core: { outbox: { core_state: string }[] } } }).__galeStub;
    s.core.outbox[0].core_state = 'held';
  });
  await expect(page.getByTestId('outbox-row-0')).toContainText(outState('held'));
  await expect(page.getByTestId('action-h')).toHaveCount(0);
  await page.keyboard.press('r');
  await expect(page.getByTestId('help-line')).toContainText(upTo(words('gate.route-not-wav', { route: '' }), ' ('));
  await page.evaluate(() => {
    const s = (window as unknown as { __galeStub: { core: { modem: string; training: boolean } } }).__galeStub;
    s.core.modem = 'loopback';
    s.core.training = true;
  });
  await page.keyboard.press('a');
  await expectHolds(page.getByTestId('help-line'), 'ask-requeue.refused');
  await expect(page.getByTestId('help-line')).toContainText(upTo(words('gate.training-refused'), ':'));
  await expect(page.getByTestId('confirm')).toHaveCount(0);
  expect(await stubCalls(page, 'release')).toBe(0);
  expect(await stubCalls(page, 'hold')).toBe(0);
  expect(await stubCalls(page, 'requeue')).toBe(0);
});

test('MSG-PENDING in the Station layer: mark all and discard all by keyboard; one by mouse', async ({ page }) => {
  await openStub(page);
  await page.keyboard.press('p');
  await expectEntry(page.getByTestId('help-line'), 'note.station-only', { what: words('screen-MSG-PENDING') });
  await page.keyboard.press('F8');
  await page.keyboard.press('p');
  await count(page, 'needs-action', 3);
  await expectFrame(page);
  await page.getByTestId('list-head-1').click();
  await page.getByTestId('errors-row-0').click();
  await page.getByTestId('action-d').click();
  await expect(page.getByTestId('confirm')).toHaveCount(0); // acts at once (calls.ts DIRECT)
  await count(page, 'format-errors', 0);
  await page.keyboard.press('Tab');
  await page.keyboard.press('X');
  await yes(page, marked3);
  await expectHolds(page.getByTestId('help-line'), 'ask-mark-all.done', { done: 3, state: words('ask-mark-all.state-processed') });
  await count(page, 'needs-action', 0);
  await page.keyboard.press('F8');
  await expect(page.getByTestId('screen-id')).toHaveText('MAIN');
  expect(await stubCalls(page, 'mark_all')).toBe(0); // the core's mark_all takes no ids (B1)
  expect(await stubCalls(page, 'mark')).toBe(4); // d, then exactly the 3 named
});

// B1 (W1 review), end to end with a trusted y: a Flash that arrives while a message is selected,
// or between the mark-all question and its y, is never acted on.
test('B1: arrivals never move the selection, and mark all marks only the ids it named', async ({ page }) => {
  const arrive = (n: number) => page.evaluate((k) => {
    const c = (window as unknown as { __galeStub: { core: { inbox: Record<string, unknown>[] } } }).__galeStub.core;
    c.inbox.unshift({ ...c.inbox[0], id: `AAM492-${k}`, from: 'AAM492', prec: 'Z', record: 10 + k, state: 'NEW', read: false, processed: false, discarded: false, qsl: [], events: [] });
  }, n);
  const processed = (id: string) => page.evaluate((i) =>
    (window as unknown as { __galeStub: { core: { inbox: { id: string; processed: boolean }[] } } }).__galeStub.core.inbox.find((m) => m.id === i)?.processed, id);
  await openStub(page);
  await page.keyboard.press('m');
  await expect(page.getByTestId('inbox-row-0')).toBeVisible();
  await page.keyboard.press('ArrowDown');
  await arrive(8);
  await expect(page.getByTestId('inbox-row-0')).toHaveAttribute('data-id', 'AAM492-8', { timeout: 5000 });
  await expect(page.locator('[data-testid^="inbox-row-"][aria-selected="true"]')).toHaveAttribute('data-id', 'AAM493-7');
  await page.keyboard.press('x');
  await expectEntry(page.getByTestId('help-line'), 'do-mark.done', { id: 'AAM493-7', state: words('do-mark.state-processed') });
  expect(await processed('AAM492-8')).toBe(false);

  await page.keyboard.press('q');
  await page.keyboard.press('F8');
  await page.keyboard.press('p');
  await expect(page.getByTestId('pending-row-0')).toBeVisible();
  await page.keyboard.press('X');
  await expect(page.locator('[data-testid="confirm-line"][data-text-id="ask-mark-all.ids"]')).toHaveText(words('ask-mark-all.ids', { ids: 'AAM492-8, AAM494-2, AAM495-11' }));
  await arrive(9);
  await yes(page, marked3);
  await expectHolds(page.getByTestId('help-line'), 'ask-mark-all.done', { done: 3, state: words('ask-mark-all.state-processed') });
  expect(await processed('AAM492-9')).toBe(false);
  await count(page, 'needs-action', 1);
});
