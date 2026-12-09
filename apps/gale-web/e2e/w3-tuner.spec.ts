// W3 walk: TUNER in the Station layer against the stub core, which forwards each tuner call, as
// it came, to the real simulator (tools/ldg_tuner.py serve --simulate, no port, nothing keys)
// through window.__tunerForward. By keyboard and by mouse. Relays act at once; s asks; t is a
// protected transmit, refused while TX is locked and in training; a click or a script's y never
// says yes.
import { expect, test, type Page } from '@playwright/test';
import { expectFrame, openStub, yes, openByRail } from './helpers';
import { TunerSim, type SimOptions } from './tuner-sim';
import { expectEntry, expectHolds, key, pattern, words } from './sheet';
import { TX_LOCKED_WHY } from '../src/core/stub-tuner';
import { layoutOf } from '../src/sheet';

/** The training refusal the tuner screen gives (tuner.training), up to its bracket. */
const TRAINING = () => words('tuner.training').split(' (')[0];

const sims = new Map<string, TunerSim>();
async function sim(o: SimOptions = {}): Promise<TunerSim> {
  const k = JSON.stringify(o);
  if (!sims.has(k)) sims.set(k, await new TunerSim(o).start());
  const s = sims.get(k)!;
  s.forwarded.length = 0;
  return s;
}
test.afterAll(async () => {
  for (const s of sims.values()) await s.close();
});

async function openTuner(page: Page, s: TunerSim): Promise<void> {
  await page.exposeFunction('__tunerForward', s.request);
  await openStub(page, '&tuner=sim');
  await page.keyboard.press('F8');
  await page.keyboard.press('l');
  await expect(page.getByTestId('screen-id')).toHaveText('TUNER');
  await expect(page.getByTestId('tuner-body')).toContainText(pattern('tuner.line.present', { port: 'ok', ver: '' }));
}
const help = (page: Page) => page.getByTestId('help-line');
const changes = (s: TunerSim) => s.forwarded.filter((r) => r.cmd !== 'tuner_status');

test('TUNER by keyboard on the simulator: relays at once, s after a y, t says at once it is blocked while TX is locked', async ({ page }) => {
  const s = await sim();
  await openTuner(page, s);
  await expectFrame(page);
  // The simulator's words for why it is not keyed, as it sends them.
  await expect(page.getByTestId('tuner-body')).toContainText(pattern('tuner.line.relays.allowed', { why: 'simulated: not keyed' }));
  await expect(page.getByTestId('tuner-body')).toContainText(words('tuner.blocks.tx-locked', { why: TX_LOCKED_WHY }));
  await expect(page.getByTestId('st-tuner')).toHaveText(words('strip.tuner-ready-locked'));
  await page.keyboard.press('2');
  await expectEntry(help(page), 'tuner.done', { what: words('tuner.what.antenna', { port: 2 }) });
  await page.keyboard.press('b');
  await expect(help(page)).toHaveText(words('tuner.done', { what: words('tuner.what.bypass') }));
  await expect(page.getByTestId('tuner-body')).toContainText(pattern('tuner.line.relays', { antenna: 2, bypass: words('tuner.yes') }));
  await page.keyboard.press('r');
  // v0.2: the stub's receivers_status names the transmit radio and its label, in place of TUNER_NO_CHANNEL.
  await expect(help(page)).toContainText(words('tuner.what-why', { what: words('tuner.what.recall'), why: words('tuner.no-channel.label.state', { radio: 'ft897d', label: 'PRAC-NET:2', state: 'net' }) }));
  await page.keyboard.press('s');
  await yes(page, { id: 'tuner.store.line3' });
  await expect(help(page)).toHaveText(words('tuner.store.done'));
  // Walk defect 8: t says at once that tuning is blocked; no m/f chooser opens.
  await page.keyboard.press('t');
  await expect(help(page)).toHaveText(words('tuner.tune.blocked', { why: words('tuner.blocks.tx-locked', { why: TX_LOCKED_WHY }) }));
  await expect(page.getByTestId('panel-tune')).toHaveCount(0);
  await expect(page.getByTestId('confirm')).toHaveCount(0);
  expect(changes(s)).toEqual([{ cmd: 'tuner_antenna', args: { port: 2 } }, { cmd: 'tuner_bypass' }, { cmd: 'tuner_store' }]);
});

test('TUNER by mouse, TX gate open in the simulator\'s configuration: the tune is protected; only the keyboard y sends confirm Y', async ({ page }) => {
  const s = await sim({ txUnlocked: true });
  await page.exposeFunction('__tunerForward', s.request);
  await openStub(page, '&tuner=sim');
  await page.getByTestId('fkey-F8').click();
  await openByRail(page, 'TUNER');
  await expect(page.getByTestId('tuner-body')).toContainText(words('tuner.line.not-blocked').trim());
  await page.getByTestId('action-t').click();
  await page.getByTestId('action-m').click();
  const q = page.getByTestId('confirm');
  await expectEntry(q.locator('[data-testid="confirm-line"][data-text-id="tuner.tune.line1"]'), 'tuner.tune.line1', { kind: words('tuner.kind.memory') });
  await page.waitForTimeout(400);
  await page.getByTestId('confirm-yes').click();
  await expectHolds(q, 'confirm.press-y');
  await q.dispatchEvent('keydown', { key: 'y' });
  await expect(q).toBeVisible();
  expect(changes(s)).toEqual([]);
  await page.keyboard.press('y');
  await expect(q).toHaveCount(0);
  await expect(help(page)).toHaveText(words('tuner.tune.ok', { kind: words('tuner.kind.memory') }));
  expect(changes(s)).toEqual([{ cmd: 'tuner_tune', args: { kind: 'memory', confirm: 'Y' } }]);
  await expect(page.getByTestId('tuner-body')).toContainText(pattern('tuner.line.tune', { kind: words('tuner.kind.memory'), result: words('tuner.tune.result.ok') }));
});

test('TUNER keyed in the simulator: the relays are refused by the tuner, as it says', async ({ page }) => {
  const s = await sim({ keyed: true });
  await openTuner(page, s);
  await expect(page.getByTestId('tuner-body')).toContainText(words('tuner.line.relays.keyed', { why: 'simulated: keyed' }).trim());
  await page.keyboard.press('1');
  // The tuner's own refusal, as it words it.
  await expect(help(page)).toHaveText(words('tuner.what-refused', { what: words('tuner.what.antenna', { port: 1 }), why: 'refused-keyed: simulated: keyed; ant1 refused' }));
});

test('TUNER in training: every changing key refused; nothing reaches the simulator', async ({ page }) => {
  const s = await sim();
  await openTuner(page, s);
  await page.evaluate(() => { (window as unknown as { __galeStub: { core: { training: boolean } } }).__galeStub.core.training = true; });
  await expect(page.getByTestId('tuner-body')).toContainText(words('tuner.line.relays.training').trim());
  for (const k of ['b', '1', '2', 'r']) {
    await page.keyboard.press(k);
    await expect(help(page)).toContainText(TRAINING());
  }
  await page.keyboard.press('s');
  await expect(help(page)).toContainText(words('tuner.store.training', { why: TRAINING() }));
  await page.keyboard.press('t');
  await expect(help(page)).toContainText(words('tuner.tune.training', { why: TRAINING() }));
  await expect(page.getByTestId('confirm')).toHaveCount(0);
  expect(changes(s)).toEqual([]);
});

test('TUNER on a core without the tuner calls: tuner not available from this core', async ({ page }) => {
  await openStub(page, '&tuner=0');
  await page.keyboard.press('F8');
  await page.keyboard.press('l');
  await expectEntry(page.getByTestId('tuner-not-served'), 'tuner.not-available');
  const bar = (name: string) => { const k = key('radio-TUNER', name); return `${k.show ?? k.key} ${k.label}`; };
  // The new profile ends every bar off MAIN with q Start (sheet layout bar-end).
  const end = layoutOf('bar-end').includes('main') ? `${key('bar-end', 'main').key} ${key('bar-end', 'main').label}` : '';
  await expect(page.getByTestId('action-bar')).toHaveText(bar('ask-again') + bar('back') + end);
});
