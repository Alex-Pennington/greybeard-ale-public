// STEPS (stage 3 item 3; the core's docs/api.md, "Steps", core 6a92bde) against the
// stub core at 1280x720: each step walked with the real keyboard, its typed answer then a trusted
// y; a wrong answer refused at the panel; No cancels; on the head profile the controller makes the
// dummy-load step and each other row says why it does not apply. The bench key and the PTT line are
// the engineering kiosk's (Alex, 2026-12-04): no rows here; the stub's fields stand for them. The
// stub keys nothing: its steps are fields. No frequency is shown anywhere.
import { expect, test, type Page } from '@playwright/test';
import { join } from 'node:path';
import { expectFrame, openStub, yes } from './helpers';
import { after, expectHolds, lead, pattern, upTo, words } from './sheet';

/** A step's name as STEPS shows it (core/steps.ts stepNamed): its label, and where it is made when that is elsewhere. */
const label = (step: string) => words(`step.label.${step}`);
const engineering = (step: string) => words('step.named-engineering', { label: label(step), where: words('step.engineering') });
/** The NOT DONE head of a step's row: "NEXT: not done". */
const notDoneNext = () => words('steps-col.state-next', { state: words('step.state-not-done') });

const SHOTS = process.env.GALE_SHOTS ?? join('test-results', 'shots');
const noDial = async (page: Page, where: string) => expect(await page.locator('body').innerText(), where).not.toMatch(/\b\d{3,5}\.\d{1,3}\b|[kM]Hz|\b\d{6,10}\b/i);
const help = (page: Page) => page.getByTestId('help-line');
type Stub = { __galeStub: { core: { calls: { cmd: string; answer?: string }[]; steps: { dummyAt: number | null; bench: unknown; pttAt: number | null; onAirAt: number | null } } } };
const stepCalls = (page: Page) => page.evaluate(() => (window as unknown as Stub).__galeStub.core.calls.filter((c) => c.cmd.startsWith('step_')).map((c) => c.cmd));

async function openSteps(page: Page, extra = '') {
  await openStub(page, extra);
  await page.keyboard.press('F8');
  await page.keyboard.press('x');
  await expect(page.getByTestId('screen-id')).toHaveText('SETTINGS');
  await page.keyboard.press('p');
  await expect(page.getByTestId('screen-id')).toHaveText('STEPS');
}

/** The stub core's words for a step that does not apply on the radio head (src/core/stub-steps.ts). */
const NOT_ON_HEAD = 'not on the 857Draws unit';

const ROW: Record<string, string> = { 'DUMMY LOAD': 'dummy_load', BENCH: 'bench', 'IT KEYED': 'ptt_line', 'ON AIR': 'first_on_air' };
const row = (page: Page, name: string) => page.locator(`[data-testid^="steps-row-"][data-id="${ROW[name]}"]`);

async function pick(page: Page, name: string) {
  await row(page, name).click();
}

/** Make the picked step: Enter, the typed answer (when it has one) and Enter, then the trusted y. */
async function make(page: Page, row: string, typed: string | null, title: RegExp) {
  await pick(page, row);
  await page.keyboard.press('Enter');
  const q = page.getByTestId('confirm');
  await expect(q).toBeFocused();
  await expect(q).toContainText(title);
  if (typed !== null) {
    await expect(page.getByTestId('confirm-typed')).toContainText(pattern('confirm.typed-ask', { expect: typed, typed: '' }));
    await page.keyboard.type(typed);
    await page.keyboard.press('Enter');
    await expect(page.getByTestId('confirm-typed')).toHaveAttribute('data-done', 'true');
  }
  await yes(page);
}

test('STEPS: dummy load, then first on air after the engineering kiosk\'s bench and PTT line, each typed and the real y', async ({ page }) => {
  test.setTimeout(90_000);
  await openSteps(page);
  await expect(page.getByTestId('steps')).toContainText(notDoneNext());
  await expectHolds(page.getByTestId('steps-next'), 'steps-next.next', { step: label('dummy_load') });
  await expectFrame(page);
  await noDial(page, 'STEPS');
  await page.screenshot({ path: join(SHOTS, 'steps.png') });
  expect(await stepCalls(page)).toEqual([]); // opening the screen asks no step
  // Bench and the PTT line are not rows of this screen.
  await expect(row(page, 'BENCH')).toHaveCount(0);
  await expect(row(page, 'IT KEYED')).toHaveCount(0);
  await expect(page.locator('[data-testid^="steps-row-"]')).toHaveCount(3);

  // Out of order: the station controller's refusal, and no question.
  await pick(page, 'ON AIR');
  await page.keyboard.press('Enter');
  // The stub core's reason, after the sheet's "the station controller:" lead.
  await expect(help(page)).toContainText(words('step.controller-refused', { reason: 'the PTT method in use (rts) has not been confirmed' }));
  await expect(page.getByTestId('confirm')).toHaveCount(0);

  // A wrong answer is refused at the panel: no y counts until the exact text is typed.
  await pick(page, 'DUMMY LOAD');
  await page.keyboard.press('Enter');
  await expect(page.getByTestId('confirm')).toBeFocused();
  await expectHolds(page.getByTestId('confirm'), 'step.attest.dummy_load');
  await page.keyboard.type('DUMMY LAOD');
  await page.keyboard.press('Enter');
  await expect(page.getByTestId('confirm-typed')).toHaveAttribute('data-done', 'false');
  await page.waitForTimeout(400);
  await page.keyboard.press('Escape'); // No: step_cancel, nothing written
  await expect(page.getByTestId('confirm')).toHaveCount(0);
  // The refused first on-air prepare, the dummy load's, then its cancel (sent as the panel closes).
  await expect.poll(() => stepCalls(page)).toEqual(['step_prepare', 'step_prepare', 'step_cancel']);
  expect(await page.evaluate(() => (window as unknown as Stub).__galeStub.core.steps.dummyAt)).toBeNull();

  await make(page, 'DUMMY LOAD', 'DUMMY LOAD', /The radio's antenna output goes to a dummy load, now\./);
  await expect(help(page)).toContainText(`${words('step.done', { name: label('dummy_load') })}; ${lead('step.marker-written')}DUMMY_LOAD_CONFIRMED${upTo(after(words('step.marker-written'), '{name}'), '{written}')}`);
  await expectHolds(page.getByTestId('steps-next'), 'steps-next.next', { step: engineering('bench') });

  // The engineering kiosk's bench key and PTT line (scripts/test-menu.sh e12), as the stub's fields.
  await page.evaluate(() => {
    const st = (window as unknown as Stub).__galeStub.core.steps;
    st.bench = { at: Date.now(), result: 'keyed', service: 'mars', channel: 'PRAC-A' };
    st.pttAt = Date.now();
  });
  await page.keyboard.press('g');
  await expectHolds(page.getByTestId('steps-next'), 'steps-next.next', { step: label('first_on_air') });

  await make(page, 'ON AIR', 'ON AIR', /This keys the radio ON AIR on PRAC-A \(mars\)/);
  await expect(help(page)).toContainText(`ON_AIR_ENABLED${upTo(after(words('step.marker-written'), '{name}'), '{written}')}`);
  await expectHolds(page.getByTestId('steps-next'), 'steps-next.all-done');
  await noDial(page, 'STEPS, done');
  await page.screenshot({ path: join(SHOTS, 'steps-done.png') });
  const answers = await page.evaluate(() => (window as unknown as Stub).__galeStub.core.calls.filter((c) => c.cmd === 'step_confirm').map((c) => c.answer));
  expect(answers).toEqual(['DUMMY LOAD', 'ON AIR']);
});

test('STEPS on the head profile: the controller makes the dummy-load step; each other step says why it does not apply', async ({ page }) => {
  await openSteps(page, '&profile=head');
  await expect(page.getByTestId('steps-why')).toHaveCount(0);
  // A radio head keys itself through draws-send (no gale-key fitted). The controller makes the
  // dummy-load step in gale-key's place, and its interlock opens the unit's gate (#30); the other
  // rows say why they do not apply. v is not offered: no step that keys applies.
  await expect(page.getByTestId('steps-next')).toHaveCount(0);
  await expectHolds(page.getByTestId('steps-head'), 'steps-head');
  await expectHolds(page.getByTestId('steps-head'), 'steps-head.next', { step: label('dummy_load') });
  await expect(page.getByTestId('action-Enter')).toHaveCount(1);
  await expect(page.getByTestId('action-v')).toHaveCount(0);
  // The stub core's reason a step does not apply on the radio head.
  await expect(row(page, 'ON AIR')).toContainText(NOT_ON_HEAD);
  await expect(row(page, 'BENCH')).toHaveCount(0);
  await expect(row(page, 'IT KEYED')).toHaveCount(0);
  await row(page, 'ON AIR').dblclick();
  await expect(help(page)).toContainText(words('steps-say.no-apply', { label: label('first_on_air'), why: NOT_ON_HEAD }));
  await expect(page.getByTestId('confirm')).toHaveCount(0);
  // The dummy-load step is asked: its question opens on Enter, and No cancels it.
  await pick(page, 'DUMMY LOAD');
  await page.keyboard.press('Enter');
  await expect(page.getByTestId('confirm')).toBeFocused();
  await page.keyboard.press('Escape');
  await expect(page.getByTestId('confirm')).toHaveCount(0);
  await expectFrame(page);
  await noDial(page, 'STEPS, head');
  await page.screenshot({ path: join(SHOTS, 'steps-head.png') });
});
