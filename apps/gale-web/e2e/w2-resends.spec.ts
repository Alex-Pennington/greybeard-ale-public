// W2 walk against the stub core: RESENDS in the Station layer, by keyboard and by mouse. Every
// change is a question answered by a trusted keyboard y; s and A are traffic.
import { expect, test, type Page } from '@playwright/test';
import { expectFrame, openStub, selected, stubCalls, yes } from './helpers';
import { expectEntry, expectHolds, literal, pattern, upTo, words } from './sheet';

/** The confirm panel's line that shows entry `tag`. */
const line = (page: Page, tag: string) => page.locator(`[data-testid="confirm-line"][data-text-id="${tag}"]`);
/** A resend's row as RESENDS words it: what (the core's kind and tag), the parts, the station. */
const rowWords = (what: string, parts: string, station: string) =>
  words('resends-acts.row', { what, word: words(parts.includes(' ') ? 'resends-acts.parts' : 'resends-acts.part'), parts, station });
/** A request's state in the list: the sheet's word for the core's state, and the state. */
const stateWords = (state: string) => words('resends.state-text', { word: words(`resends.state.${state}`), state });
const ROOM = () => words('resends-acts.room', { room: 12, per: 12 });

type Stub = { __galeStub: { core: { calls: Record<string, unknown>[]; emcon: boolean; partAsks: { request: string; state: string }[] } } };
const sent = (page: Page) => page.evaluate(() => (window as unknown as Stub).__galeStub.core.calls.filter((c) => c.cmd === 'parts_queue_send'));

test('RESENDS: s by keyboard with a trusted y sends one request; a click on Yes sends nothing', async ({ page }) => {
  await openStub(page, '&resends=1');
  await page.keyboard.press('F8');
  await page.keyboard.press('F11');
  await expect(page.getByTestId('resends-row-3')).toBeVisible();
  await expectEntry(page.getByTestId('resends-room'), 'resends-acts.room', { room: 12, per: 12 });
  await expectFrame(page);
  // Each row's service shows once the address book and the services list have answered.
  await expect(page.locator('[data-id="AAM492-41"]')).toContainText('MARS');
  await page.keyboard.press('s');
  await expectHolds(page.getByTestId('help-line'), 'resends.pick-request');
  await page.keyboard.press('ArrowDown');
  await page.keyboard.press('s');
  const q = page.getByTestId('confirm');
  await expectEntry(line(page, 'gate.wav-queued'), 'gate.wav-queued');
  await expectEntry(line(page, 'resends-acts.send-resend'), 'resends-acts.send-resend', { row: rowWords('tape PRAC1', '2 3', 'AAM492'), request: 'AAM492-41' });
  await expectEntry(line(page, 'resends-acts.send-service'), 'resends-acts.send-service', {
    service: words('compose-service-only', { name: 'MARS', why: words('resends.not-held', { station: 'AAM492' }) }) });
  await page.waitForTimeout(400);
  await page.getByTestId('confirm-yes').click();
  await expectHolds(q, 'confirm.press-y');
  await q.dispatchEvent('keydown', { key: 'y' }); // a script's y is not trusted
  await expect(q).toBeVisible();
  // gale-key: written before the question; the click and the script's y key nothing.
  expect(await sent(page)).toHaveLength(1);
  expect(await stubCalls(page, 'key_confirm')).toBe(0);
  await page.keyboard.press('y');
  await expect(q).toHaveCount(0);
  // The act is done, then gale-key was asked.
  await expect(page.getByTestId('help-line')).toContainText(words('resends-acts.result', { what: words('resends-acts.what-request', { request: 'AAM492-41' }), sends: 2, stations: 2 }));
  expect(await sent(page)).toEqual([{ cmd: 'parts_queue_send', request: 'AAM492-41', when: 'NOW', service: 'mars' }]);
  // Pooled: AAM493's request for the same part is answered too; the list says so.
  await expect(page.locator('[data-id="AAM493-12"]')).toContainText(stateWords('SENT'));
});

test('RESENDS: A names exactly which requests and the room; the y sends those by id and no other', async ({ page }) => {
  await openStub(page, '&resends=1');
  await page.keyboard.press('F8');
  await page.keyboard.press('e');
  await expect(page.getByTestId('resends-row-0')).toBeVisible();
  await expect(page.locator('[data-id="AAM492-41"]')).toContainText('MARS');
  await page.keyboard.press('A');
  await yes(page, new RegExp([
    literal(words('resends-acts.all-head-all', { sends: 2, named: upTo(words('resends-acts.all-named', { n: 2 }), '{list}') })), 'AAM492-41 ', 'AAM493-12 ',
    literal(words('resends-acts.all-room', { room: ROOM() })),
    literal(upTo(words('resends-acts.all-left'), '{list}')),
    literal(words('resends-acts.left-head', { request: 'AAM494-8', what: words('resends-acts.part-state', { part: 4, state: words('resends-acts.waits-for-you') }) })),
  ].join('[^]*')));
  await expect(page.getByTestId('help-line')).toContainText(`${words('resends-acts.all-done', { sent: 2, held: '' })}; ${words('resends-acts.all-answered', { n: 1 })}`);
  expect((await sent(page)).map((c) => c.request)).toEqual(['AAM492-41']);
  const states = await page.evaluate(() => (window as unknown as Stub).__galeStub.core.partAsks.map((a) => `${a.request}:${a.state}`));
  expect(states).toContain('AAM494-8:flagged');
});

test('RESENDS by mouse: d drops after a y; w and the net box hold s for the slot; EMCON refuses NOW', async ({ page }) => {
  await openStub(page, '&resends=1');
  await page.getByTestId('fkey-F8').click();
  await page.getByTestId('rail-RESENDS').click();
  await page.getByTestId('resends-row-2').click();
  await page.getByTestId('action-d').click();
  await yes(page, { id: 'resends-acts.drop-title', slots: { row: rowWords('tape PRAC1', '4', 'AAM494') } });
  await expect(page.locator('[data-id="AAM494-8"]')).toContainText(stateWords('DROPPED'));
  await expectEntry(page.getByTestId('help-line'), 'resends-acts.dropped', { n: 1, station: 'AAM494', request: 'AAM494-8' });
  expect(await stubCalls(page, 'parts_queue_drop')).toBe(1);
  await page.evaluate(() => { (window as unknown as Stub).__galeStub.core.emcon = true; });
  await expect(page.locator('[data-id="AAM492-41"]')).toContainText(stateWords('HELD-EMCON'));
  await expect(page.locator('[data-id="AAM492-41"]')).toContainText('MARS');
  await page.locator('[data-id="AAM492-41"]').click();
  await page.getByTestId('action-s').click();
  await expect(page.getByTestId('help-line')).toContainText(pattern('resends-acts.not-sent', { why: upTo(words('resends-acts.emcon-now'), ',') }));
  await expect(page.getByTestId('confirm')).toHaveCount(0);
  await page.getByTestId('action-w').click();
  await page.getByTestId('resends-net').fill('PRACTICE NET');
  await page.getByTestId('action-s').click();
  // The when words sit inside the room line (resends-acts.send-cap), so they are checked as words.
  await yes(page, words('resends-acts.when-net', { net: 'PRACTICE NET' }));
  await expect(page.getByTestId('help-line')).toContainText(`${words('resends-acts.result', { what: words('resends-acts.what-request', { request: 'AAM492-41' }), sends: 2, stations: 2 })}; ${words('resends-acts.result-held', { net: words('resends-acts.result-net', { net: 'PRACTICE NET' }) })}`);
  expect(await sent(page)).toEqual([{ cmd: 'parts_queue_send', request: 'AAM492-41', when: 'NET', net: 'PRACTICE NET', service: 'mars' }]);
  await expect(page.locator('[data-id="AAM492-41"]')).toContainText(stateWords('HELD-NET'));
  await page.locator('[data-id="AAM492-41"]').dblclick();
  await expect(page.getByTestId('screen-id')).toHaveText('MSG-VIEW');
});

test('RESENDS: off the pinned route and in training, s and A are refused before any question', async ({ page }) => {
  await openStub(page, '&resends=1');
  await page.keyboard.press('F8');
  await page.keyboard.press('e');
  await expect(page.getByTestId('resends-row-0')).toBeVisible();
  await page.keyboard.press('ArrowDown');
  await expect(selected(page, 'resends')).toHaveAttribute('data-id', 'AAM492-41');
  // The row's service shows once the address book and the services list have been read. Before
  // that, s and A say "still loading" and not the refusal this test expects.
  await expect(page.locator('[data-id="AAM492-41"]')).toContainText('MARS');
  await page.evaluate(() => { (window as unknown as { __galeStub: { core: { modem: string } } }).__galeStub.core.modem = 'STANAG 5066 node'; });
  await page.keyboard.press('s');
  await expect(page.getByTestId('help-line')).toContainText(pattern('resends-acts.not-sent', { why: upTo(words('gate.route-not-wav'), ' (') }));
  await page.evaluate(() => {
    const c = (window as unknown as { __galeStub: { core: { modem: string; training: boolean } } }).__galeStub.core;
    c.modem = 'loopback';
    c.training = true;
  });
  // W4: the frame learns training from the next reply (the screen shows afresh then).
  await expect(page.getByTestId('training')).toBeVisible();
  // The screen shows afresh and reads both lists again; wait for them before A, as before s.
  await expect(page.locator('[data-id="AAM492-41"]')).toContainText('MARS');
  await page.keyboard.press('A');
  await expect(page.getByTestId('help-line')).toContainText(pattern('resends-acts.not-sent', { why: upTo(words('gate.training-refused'), ':') }));
  await expect(page.getByTestId('confirm')).toHaveCount(0);
  expect(await sent(page)).toEqual([]);
});
