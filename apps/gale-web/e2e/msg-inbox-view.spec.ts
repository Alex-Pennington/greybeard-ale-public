// W1 walk against the stub core: MSG-INBOX, MSG-VIEW and a reply through MSG-COMPOSE, by
// keyboard and by mouse. Every change is a question answered by a trusted keyboard y
// (page.keyboard.press), after the panel arms at 300 ms.
import { expect, test } from '@playwright/test';
import { expectFrame, openStub, selected, stubCalls, yes } from './helpers';
import { expectEntry, expectHolds, pattern, words } from './sheet';

/** A received message's state as the lists and MSG-VIEW show it: the state's word and its code. */
const inState = (code: string) => words('in-state', { word: words(`in-state-${code}`), state: code });
/** The same, with the delivery word (no receipt asked: Unconfirmed). */
const inStateUnconfirmed = (code: string) => words('in-state.delivery', { workflow: inState(code), delivery: words('delivery-unconfirmed') });
const processed = (id: string) => words('do-mark.done', { id, state: words('do-mark.state-processed') });

test('MSG-INBOX and MSG-VIEW by keyboard: read marks read, QSL, receipt, done', async ({ page }) => {
  await openStub(page);
  await page.keyboard.press('m');
  await expect(page.getByTestId('inbox-row-0')).toContainText(inState('NEW'));
  await expectFrame(page);
  await expect(selected(page, 'inbox')).toHaveCount(0); // B1: nothing selected until the operator selects
  await page.keyboard.press('Enter');
  await expectEntry(page.getByTestId('help-line'), 'msg.pick-first');
  await page.keyboard.press('ArrowDown');
  await page.keyboard.press('Enter');
  await expect(page.getByTestId('screen-id')).toHaveText('MSG-VIEW');
  await expectEntry(page.getByTestId('view-state'), 'in-state.delivery', { workflow: inState('READ'), delivery: words('delivery-unconfirmed') });
  await expect(page.getByTestId('confirm')).toHaveCount(0); // opening asks nothing
  await page.keyboard.press('ArrowRight');
  await expect(page.getByTestId('view-pane')).toHaveAttribute('data-tab', 'DECODED');
  await page.keyboard.press('k');
  await expect(page.getByTestId('confirm')).toHaveCount(0); // acts at once (calls.ts DIRECT)
  await expectEntry(page.getByTestId('help-line'), 'do-qsl.done', { id: 'AAM493-7' });
  await expect(page.getByTestId('view-state')).toHaveText(inStateUnconfirmed('QSL'));
  await page.keyboard.press('K');
  await yes(page, { id: 'gate.wav-queued' });
  await expectHolds(page.getByTestId('help-line'), 'ask-qsl.queued', { id: 'AAM493-7', out: 'AAM491-17' });
  await expectEntry(page.getByTestId('st-queued'), 'strip.waiting', { n: 1 });
  await page.keyboard.press('Escape');
  await expect(selected(page, 'inbox')).toHaveAttribute('data-id', 'AAM493-7');
  await page.keyboard.press('x');
  await expect(page.getByTestId('confirm')).toHaveCount(0); // acts at once (calls.ts DIRECT)
  await expectEntry(page.getByTestId('help-line'), 'do-mark.done', { id: 'AAM493-7', state: words('do-mark.state-processed') });
  await expect(page.locator('[data-id="AAM493-7"]')).toHaveCount(0);
  await expect(selected(page, 'inbox')).toHaveCount(0); // it left the list: nothing selected (B1)
  await page.keyboard.press('u');
  await expect(page.locator('[data-id="AAM493-7"]')).toContainText(inState('QSL')); // exactly as it was (N3)
  await page.keyboard.press('x');
  await expectEntry(page.getByTestId('help-line'), 'msg.pick-first');
  await page.keyboard.press('ArrowDown');
  await page.keyboard.press('x');
  await expect(page.locator('[data-id="AAM493-7"]')).toHaveCount(0);
  await page.keyboard.press('P');
  await expect(page.locator('[data-id="AAM493-7"]')).toContainText(inState('PROC'));
  expect(await stubCalls(page, 'mark')).toBe(4); // x, undo (new, reviewed), x
  expect(await stubCalls(page, 'qsl')).toBe(2);
});

test('MSG-INBOX and MSG-VIEW by mouse: rail, click, double click, tabs, right click back, a click never says yes', async ({ page }) => {
  await openStub(page);
  await page.getByTestId('rail-MSG-INBOX').click();
  await page.getByTestId('inbox-row-1').click();
  await expect(selected(page, 'inbox')).toHaveAttribute('data-id', 'AAM494-2');
  await page.getByTestId('inbox-row-1').hover();
  await expectEntry(page.getByTestId('help-line'), 'msg-list.row-help', { id: 'AAM494-2' });
  await page.getByTestId('inbox-row-2').dblclick();
  await expect(page.getByTestId('screen-id')).toHaveText('MSG-VIEW');
  await page.getByTestId('tab-PROPS').click();
  await expectHolds(page.getByTestId('view-pane'), 'view-prop-checksum');
  await page.getByTestId('action-K').click();
  await page.getByTestId('confirm-yes').click();
  await expectEntry(page.getByTestId('confirm-flash'), 'confirm.press-y');
  await page.getByTestId('confirm-no').click();
  await expect(page.getByTestId('confirm')).toHaveCount(0);
  // gale-key: the receipt was written before the question; No and the click key nothing.
  expect(await stubCalls(page, 'qsl')).toBe(1);
  expect(await stubCalls(page, 'key_confirm')).toBe(0);
  await page.getByTestId('action-x').click(); // direct: done at once, by mouse too
  await expectEntry(page.getByTestId('help-line'), 'do-mark.done', { id: 'AAM495-11', state: words('do-mark.state-processed') });
  await page.getByTestId('action-u').click();
  await expect(page.getByTestId('help-line')).toHaveAttribute('data-text-id', 'do-mark.back');
  await expect(page.getByTestId('help-line')).toHaveText(pattern('do-mark.back', { id: 'AAM495-11' }));
  expect(await stubCalls(page, 'mark')).toBe(3); // x, then undo: new, reviewed (it was read)
  await page.mouse.click(600, 300, { button: 'right' });
  await expect(page.getByTestId('screen-id')).toHaveText('MSG-INBOX');
  await page.getByTestId('toggle-P').click();
  await expect(page.getByTestId('toggle-P')).toHaveAttribute('aria-pressed', 'true');
});

test('MSG-VIEW: tag, corrected copy and send again, each in place, each one question', async ({ page }) => {
  await openStub(page);
  await page.keyboard.press('m');
  await expect(page.getByTestId('inbox-row-0')).toBeVisible();
  await page.keyboard.press('ArrowDown');
  await page.keyboard.press('Enter');
  await expect(page.getByTestId('view-head')).toBeVisible();
  await page.keyboard.press('t');
  await expect(page.getByTestId('f-tag')).toBeFocused();
  await page.keyboard.type('PRACTICE TAG');
  await page.keyboard.press('Enter');
  await expect(page.getByTestId('confirm')).toHaveCount(0); // acts at once (calls.ts DIRECT)
  await expect(page.getByTestId('view-tag')).toHaveText('PRACTICE TAG');
  await page.keyboard.press('E');
  await expect(page.getByTestId('f-correct')).toBeFocused();
  await page.keyboard.press('Control+End');
  await page.keyboard.type('\nPRACTICE FIX');
  await page.keyboard.press('Control+Enter');
  await expect(page.getByTestId('confirm')).toHaveCount(0); // acts at once (calls.ts DIRECT)
  await expectHolds(page.getByTestId('view-pane'), 'view-corrected-rule');
  await page.keyboard.press('T');
  await expect(page.getByTestId('f-tx-to')).toBeFocused();
  await expect(page.getByTestId('f-tx-to')).toHaveValue('AAM493');
  await page.getByTestId('f-tx-key').selectOption('PRACTICE-NET');
  await page.getByTestId('f-tx-to').focus();
  await page.keyboard.press('Control+Enter');
  await expect(page.locator('[data-testid="confirm-line"][data-text-id="ask-retransmit.values"]')).toHaveText(pattern('ask-retransmit.values', { key: 'PRACTICE-NET' }));
  await yes(page);
  await expectHolds(page.getByTestId('help-line'), 'ask-retransmit.queued', { out: 'AAM491-17', to: 'AAM493' });
  expect(await stubCalls(page, 'retransmit')).toBe(1);
  await expectFrame(page);
});

test('reply from MSG-INBOX: the core fills To and Subject (reply_draft), the cursor is in Text, Ctrl+Enter and y', async ({ page }) => {
  await openStub(page);
  await page.keyboard.press('m');
  await expect(page.getByTestId('inbox-row-1')).toBeVisible();
  await page.keyboard.press('ArrowDown');
  await page.keyboard.press('ArrowDown');
  await page.keyboard.press('r');
  await expectEntry(page.getByTestId('compose-title'), 'compose-title-reply', { replyTo: 'AAM494-2' });
  await expect(page.getByTestId('f-to_station')).toHaveValue('AAM494');
  await expect(page.getByTestId('f-subject')).toHaveValue('SUPPLY REPORT');
  await expect(page.getByTestId('f-text')).toBeFocused();
  await page.keyboard.type('THANK YOU');
  await page.keyboard.press('Control+Enter');
  await yes(page, { id: 'send-title.reply', slots: { replyTo: 'AAM494-2', subject: 'SUPPLY REPORT', to: 'AAM494' } });
  await expectHolds(page.getByTestId('help-line'), 'compose-note-queued', { id: 'AAM491-17', to: 'AAM494' });
});
