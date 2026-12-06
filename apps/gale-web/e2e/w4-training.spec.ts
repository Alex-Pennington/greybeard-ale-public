// W4 TRAINING against the stub core: entered and left from the Station layer only, each after a
// trusted keyboard y; TRAINING in the title bar on every screen while it is on; every screen
// reads again from the practice store; nothing is sent in training; the practice started over.
import { expect, test, type Page } from '@playwright/test';
import { openStub, yes } from './helpers';
import { expectEntry, expectHolds, literal, pattern, words } from './sheet';

/** A question asked as its title, then any lines, then its question. */
const asked = (title: string, ask: string) => new RegExp(`${literal(words(title))}[^]*${literal(words(ask))}`);
const askedOnly = (ask: string) => new RegExp(literal(words(ask)));

const sent = (page: Page) => page.evaluate(() => (window as unknown as { __galeStub: { core: { calls: { cmd: string }[] } } }).__galeStub.core.calls
  .filter((x) => ['compose_send', 'retransmit', 'release', 'requeue', 'parts_queue_send', 'route_rerun', 'tuner_tune'].includes(x.cmd)).length);

test('training on from the Station layer, the practice store on every screen, nothing sent, then off', async ({ page }) => {
  await openStub(page);
  await page.keyboard.press('m');
  await expect(page.getByTestId('inbox-row-0')).toContainText('AAM493');
  // Only from the Station layer.
  await page.keyboard.press('q');
  await page.keyboard.press('t');
  await expect(page.getByTestId('help-line')).toHaveText(pattern('note.station-only'));
  await page.keyboard.press('F8');
  await page.keyboard.press('t');
  await expect(page.getByTestId('screen-id')).toHaveText('TRAINING');
  await expectEntry(page.getByTestId('training-on'), 'training-on.off');
  await page.keyboard.press('t');
  await yes(page, asked('training-ask.title-on', 'training-ask.on.ask'));
  await expectEntry(page.getByTestId('help-line'), 'training-ask.done-on', { n: 3 });
  await expectEntry(page.getByTestId('training'), 'training');
  await expectEntry(page.getByTestId('training-on'), 'training-on.on');
  // Every screen: the badge, and the practice store.
  await page.keyboard.press('F3');
  await expect(page.getByTestId('training')).toBeVisible();
  await expect(page.getByTestId('inbox-row-0')).toContainText('TRAIN-NCS');
  // Still in the Station layer: BBS-SETUP shows the badge too.
  await page.keyboard.press('q');
  await page.keyboard.press('b');
  await expect(page.getByTestId('screen-id')).toHaveText('BBS-SETUP');
  await expect(page.getByTestId('training')).toBeVisible();
  // Nothing is sent: a send is refused before any question.
  await page.keyboard.press('F2');
  await page.keyboard.type('AAM492');
  await page.keyboard.press('Tab');
  await page.keyboard.type('PRACTICE');
  await page.keyboard.press('Tab');
  await page.keyboard.type('PRACTICE TEXT');
  // The form first (compose_form): a send before it comes is "still loading", which a loaded host can hit.
  await expect(page.getByTestId('shown-routing')).toBeVisible();
  await page.keyboard.press('Control+Enter');
  await expectHolds(page.getByTestId('help-line'), 'gate.training-refused');
  await expect(page.getByTestId('confirm')).toHaveCount(0);
  expect(await sent(page)).toBe(0);
  // Start the practice over, then leave training.
  await page.keyboard.press('Escape');
  await page.keyboard.press('q');
  await expectEntry(page.getByTestId('layer'), 'layer.station');
  await page.keyboard.press('t');
  await expect(page.getByTestId('screen-id')).toHaveText('TRAINING');
  await page.keyboard.press('R');
  await yes(page, askedOnly('training-reload.ask'));
  await expectEntry(page.getByTestId('help-line'), 'training-reload.done', { n: 3, on: '' });
  await page.getByTestId('action-t').click();
  await yes(page, askedOnly('training-ask.off.ask'));
  await expectEntry(page.getByTestId('help-line'), 'training-ask.done-off');
  await expect(page.getByTestId('training')).toHaveCount(0);
  await page.keyboard.press('F3');
  await expect(page.getByTestId('inbox-row-0')).toContainText('AAM493');
  expect(await sent(page)).toBe(0);
});

// W4 review B1 on the stub: a question about the practice store, training turned off from outside
// (the stub core directly, as another client), then a trusted y: nothing changes in either store.
test('B1: a save asked in training, training off from outside, then y: neither store changes', async ({ page }) => {
  await openStub(page);
  await page.evaluate(() => (window as unknown as { __galeStub: { core: { handle: (r: object) => unknown } } }).__galeStub.core.handle({ cmd: 'training', on: 'Y' }));
  await page.keyboard.press('F8');
  await page.keyboard.press('b');
  await expect(page.getByTestId('training')).toBeVisible();
  await expect(page.getByTestId('bbs-val-purge_days')).toHaveText('30');
  await page.getByTestId('bbs-row-purge_days').click();
  await page.keyboard.press('Enter');
  await page.getByTestId('f-bbs-value').fill('33');
  await page.getByTestId('f-bbs-value').press('Enter');
  await page.keyboard.press('s');
  await expect(page.getByTestId('confirm')).toBeFocused();
  await page.waitForTimeout(350);
  await page.evaluate(() => (window as unknown as { __galeStub: { core: { handle: (r: object) => unknown } } }).__galeStub.core.handle({ cmd: 'training', on: 'N' }));
  await page.keyboard.press('y');
  await expect(page.getByTestId('help-line')).toHaveText(new RegExp(`^(${[
    words('confirm.training-flipped-off', { refused: words('bbs-acts.save-refused'), store: words('store.practice') }),
    words('confirm.closed-training-off')].map(literal).join('|')})$`));
  const days = await page.evaluate(() => {
    const c = (window as unknown as { __galeStub: { core: { bbs: { purge_days: number }; practice: { bbs: { purge_days: number } } } } }).__galeStub.core;
    return [c.bbs.purge_days, c.practice.bbs.purge_days];
  });
  expect(days).toEqual([30, 30]);
});

// The training act flips the store itself, mid-act: the frame must let that act finish and say
// what it did, never close it as a stale question (App.tsx: no cancel while an act runs).
test('the training act\'s own flip never closes it: no "question closed" while it runs', async ({ page }) => {
  await page.addInitScript(() => {
    const w = window as unknown as { __help: string[] };
    w.__help = [];
    new MutationObserver(() => {
      const t = document.querySelector('[data-testid="help-line"]')?.textContent ?? '';
      if (w.__help.at(-1) !== t) w.__help.push(t);
    }).observe(document, { subtree: true, childList: true, characterData: true });
  });
  await openStub(page);
  await page.keyboard.press('F8');
  await page.keyboard.press('t');
  await expectEntry(page.getByTestId('training-on'), 'training-on.off');
  await page.keyboard.press('t');
  await yes(page, askedOnly('training-ask.on.ask'));
  await expectEntry(page.getByTestId('help-line'), 'training-ask.done-on', { n: 3 });
  await page.getByTestId('action-t').click();
  await yes(page, askedOnly('training-ask.off.ask'));
  await expectEntry(page.getByTestId('help-line'), 'training-ask.done-off');
  const seen = await page.evaluate(() => (window as unknown as { __help: string[] }).__help);
  expect(seen.filter((t) => /question closed/.test(t))).toEqual([]);
});

// W4 re-check, the reviewer's DIRECT probe on the stub: a rule moved at once (-) in training, with
// training turned off from outside first. Both stores number rules from 1, so before the fix the
// key moved the station's own rule. Now either the frame has seen the flip (the screen shows
// afresh, nothing selected) or the key's store check refuses it; neither store's rules move.
test('W4 re-check: a rule moved at once in training, training off from outside first: neither store moves', async ({ page }) => {
  await openStub(page);
  type R = { id: number; match: string; route: string; ale: string[]; key: string; sched: string; compress: boolean; mark_processed: boolean; service: string };
  type C = { rules: R[]; practice: C | null; handle: (r: object) => unknown };
  await page.evaluate(() => {
    const c = (window as unknown as { __galeStub: { core: C } }).__galeStub.core;
    const rule = (id: number, match: string): R => ({ id, match, route: 'PRACTICE', ale: ['AAM492'], key: '', sched: '', compress: false, mark_processed: true, service: 'mars' });
    c.rules = [rule(1, 'AAM493'), rule(2, 'AAM494')];
    c.handle({ cmd: 'training', on: 'Y' });
    c.practice!.rules = [rule(1, 'AAM493'), rule(2, 'AAM494')];
  });
  await page.keyboard.press('F8');
  await page.keyboard.press('u');
  await expect(page.getByTestId('training')).toBeVisible();
  await page.getByTestId('routes-row-1').click();
  await page.evaluate(() => (window as unknown as { __galeStub: { core: C } }).__galeStub.core.handle({ cmd: 'training', on: 'N' }));
  await page.keyboard.press('-');
  await expect(page.getByTestId('help-line')).toHaveText(new RegExp(`^(${literal(words('bbs-direct.not-moved', { why: words('store.moved-off', { store: words('store.practice') }) }))}|${literal(words('bbs-routes.pick-rule'))})$`));
  const orders = await page.evaluate(() => {
    const c = (window as unknown as { __galeStub: { core: C } }).__galeStub.core;
    return [c.rules.map((r) => r.match), c.practice!.rules.map((r) => r.match)];
  });
  expect(orders).toEqual([['AAM493', 'AAM494'], ['AAM493', 'AAM494']]);
});
