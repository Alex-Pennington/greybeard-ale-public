// GUIDE's Ask (#167) against the stub core, by keyboard: open GUIDE from a screen, ask, see the stub
// answer, go back, see the outline on the element the answer names, and clear it with Esc. And the
// not-reachable case, in the sheet's words.
import { expect, test, type Page } from '@playwright/test';
import { openStub } from './helpers';
import { expectEntry } from './sheet';

type Stub = { __galeStub: { core: { helpStatus: string; calls: { cmd: string; question?: string; screen?: string; thread?: string; choice?: number }[] } } };
const helpCalls = (page: Page) => page.evaluate(() => (window as unknown as Stub).__galeStub.core.calls.filter((c) => c.cmd === 'help_ask'));

async function askFromMain(page: Page, question: string) {
  await expect(page.getByTestId('screen-id')).toHaveText('MAIN');
  await page.keyboard.press('?');
  await expect(page.getByTestId('screen-id')).toHaveText('guide');
  // Ask is the last topic, so Left from the first one reaches it.
  await page.keyboard.press('ArrowLeft');
  await expect(page.getByTestId('guide-topic-ask')).toHaveAttribute('aria-selected', 'true');
  const input = page.getByTestId('guide-ask-input');
  await expect(input).toBeFocused();
  await page.keyboard.type(question);
  await page.keyboard.press('Enter');
}

test('Ask from MAIN: the stub answers, Esc shows the named element outlined with its step, Esc clears it', async ({ page }) => {
  await openStub(page);
  await askFromMain(page, 'What is on this screen?');
  const answer = page.getByTestId('guide-ask-answer');
  await expect(answer).toContainText('Practice answer for MAIN.');
  await expectEntry(page.getByTestId('guide-ask-marks'), 'guide-ask.marks', { n: 1 });
  // The turn is drawn apart (#167): the question's line in the accent, bold; "Help:" under it; the answer indented.
  await expectEntry(page.getByTestId('guide-ask-help'), 'guide-ask.help');
  const q = page.getByTestId('guide-ask-question');
  expect(await q.evaluate((e) => getComputedStyle(e).fontWeight)).toBe('700');
  const look = await page.evaluate(() => {
    const el = (id: string) => document.querySelector(`[data-testid="${id}"]`) as Element;
    return { q: getComputedStyle(el('guide-ask-question')).color, a: getComputedStyle(el('guide-ask-answer')).color, indent: getComputedStyle(el('guide-ask-answer')).paddingLeft };
  });
  expect(look.q).not.toBe(look.a);
  expect(parseFloat(look.indent)).toBeGreaterThan(0);

  const sent = await helpCalls(page);
  expect(sent).toHaveLength(1);
  const snap = JSON.parse(sent[0].screen ?? '{}') as { id: string; lines: string[]; elements: { testid: string }[] };
  expect(snap.id).toBe('MAIN');
  expect(snap.elements.some((e) => e.testid === 'main-title')).toBe(true);
  expect(snap.elements.some((e) => e.testid.startsWith('guide-'))).toBe(false);

  // Esc from GUIDE: back on MAIN, the outline on the element the answer names.
  await page.keyboard.press('Escape');
  await expect(page.getByTestId('screen-id')).toHaveText('MAIN');
  const outline = page.getByTestId('help-outline-1');
  await expect(outline).toBeVisible();
  await expect(outline).toHaveAttribute('data-target', 'main-title');
  await expect(page.getByTestId('help-step-1')).toHaveText('1');
  const target = await page.getByTestId('main-title').boundingBox();
  const drawn = await outline.boundingBox();
  expect(target && drawn).toBeTruthy();
  expect(Math.abs(drawn!.x - (target!.x - 3))).toBeLessThan(2);
  expect(Math.abs(drawn!.y - (target!.y - 3))).toBeLessThan(2);
  expect(Math.abs(drawn!.width - (target!.width + 6))).toBeLessThan(2);

  // The outline follows a theme change and stays; Esc clears it and stays on MAIN.
  await page.keyboard.press('F12');
  await expect(outline).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(page.getByTestId('help-marks')).toHaveCount(0);
  await expect(page.getByTestId('screen-id')).toHaveText('MAIN');
});

test('Ask when the runner is not reachable: the sheet line, no answer, nothing outlined', async ({ page }) => {
  await openStub(page);
  await page.evaluate(() => { (window as unknown as Stub).__galeStub.core.helpStatus = 'not-reachable'; });
  await askFromMain(page, 'Is anyone there?');
  await expectEntry(page.getByTestId('guide-ask-not-reachable'), 'guide-ask.not-reachable');
  await expect(page.getByTestId('guide-ask-answer')).toHaveCount(0);
  await page.keyboard.press('Escape');
  await expect(page.getByTestId('screen-id')).toHaveText('MAIN');
  await expect(page.getByTestId('help-marks')).toHaveCount(0);
});

test('T11 Ask keeps the conversation: an unclear question gets numbered choices, 2 picks one, N starts over', async ({ page }) => {
  await openStub(page);
  await askFromMain(page, 'how do I change modes');
  const choices = page.getByTestId('guide-ask-choices');
  await expect(choices).toBeVisible();
  await expect(page.getByTestId('guide-ask-choice-1')).toHaveText('1  The radio mode');
  await expect(page.getByTestId('guide-ask-choice-3')).toHaveText('3  The station mode');
  await expectEntry(page.getByTestId('guide-ask-pick'), 'guide-ask.pick');

  await page.keyboard.press('2');
  await expect(page.getByTestId('guide-ask-answer').last()).toContainText('The message mode');
  await expect(page.getByTestId('guide-ask-turn')).toHaveCount(2);
  await expect(choices).toHaveCount(0);
  const sent = await helpCalls(page);
  expect(sent[1]).toMatchObject({ question: 'The message mode', choice: 2 });
  expect(sent[1].thread).toBeTruthy();

  // Enter goes back to the box; a typed follow-up goes with the same thread.
  await page.keyboard.press('Enter');
  await expect(page.getByTestId('guide-ask-input')).toBeFocused();
  await page.keyboard.type('And then?');
  await page.keyboard.press('Enter');
  await expect(page.getByTestId('guide-ask-answer')).toHaveCount(3);
  expect((await helpCalls(page))[2].thread).toBe(sent[1].thread);

  // N: the turns clear and the next question has no thread.
  await page.keyboard.press('N');
  await expect(page.getByTestId('guide-ask-turn')).toHaveCount(0);
  await expect(page.getByTestId('guide-ask-input')).toBeFocused();
  // Esc inside the question leaves the box. Enter puts the cursor back.
  await page.keyboard.press('Escape');
  await expect(page.getByTestId('guide-ask-input')).not.toBeFocused();
  await expect(page.getByTestId('guide-topic-ask')).toHaveAttribute('aria-selected', 'true');
  await page.keyboard.press('Enter');
  await expect(page.getByTestId('guide-ask-input')).toBeFocused();
  await page.keyboard.type('What is on this screen?');
  await page.keyboard.press('Enter');
  await expect(page.getByTestId('guide-ask-answer')).toHaveCount(1);
  expect((await helpCalls(page))[3].thread).toBeUndefined();
  await expect(page.getByTestId('guide-ask-marks')).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(page.getByTestId('screen-id')).toHaveText('MAIN');
  await expect(page.getByTestId('help-outline-1')).toHaveAttribute('data-target', 'main-title');
  await expect(page.getByTestId('help-step-1')).toHaveText('1');
  await page.keyboard.press('Escape');
  await expect(page.getByTestId('help-marks')).toHaveCount(0);
  await expect(page.getByTestId('screen-id')).toHaveText('MAIN');
});
