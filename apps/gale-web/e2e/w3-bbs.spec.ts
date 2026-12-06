// W3 walk against the stub core: BBS-SETUP, BBS-GUARD and BBS-ROUTES in the Station layer, by
// keyboard and by mouse. Every change is one question answered by a trusted keyboard y; a click
// on Yes or a script's y does nothing. Machine mode ON and routing ON are protected (the pinned
// route, never in training); purge and the re-run read their dry run first.
import { expect, test, type Page } from '@playwright/test';
import { expectFrame, openStub, selected, yes } from './helpers';
import { expectEntry, expectHolds, literal, pattern, words } from './sheet';

/** The stub core's pinned route, as it names it. */
const MODEM = 'greybeard-ale 110a 600S via gale-tx';
/** A result followed by gale-key's standing grant for `mode`. */
const granted = (result: string, mode: string) => `${result}; ${words('confirm.granted', { what: words('confirm.standing-grant-for', { mode }) })}`;
/** A refusal in training: the sheet's "not done" words, then the training reason (gate.training-refused up to its colon). */
const inTraining = (tag: string) => pattern(tag, { why: words('gate.training-refused').split(':')[0] });

type Core = {
  calls: Record<string, unknown>[];
  training: boolean;
  bbs: Record<string, unknown>;
  guard: string[];
  aliases: { ri: string; members: string[] }[];
  rules: Record<string, unknown>[];
  inbox: { processed: boolean; discarded: boolean }[];
};
type Stub = { __galeStub: { core: Core } };
const core = <T>(page: Page, f: (c: Core) => T) => page.evaluate(`(${f.toString()})(window.__galeStub.core)`) as Promise<T>;
const callsOf = (page: Page, cmd: string) => page.evaluate((c) => (window as unknown as Stub).__galeStub.core.calls.filter((x) => x.cmd === c).map(({ cmd: _c, ...f }) => f), cmd);
const help = (page: Page) => page.getByTestId('help-line');

test('BBS-SETUP: a change, then s saves only it after a trusted y; a click and a script y do nothing', async ({ page }) => {
  await openStub(page);
  await page.keyboard.press('F8');
  await page.keyboard.press('b');
  await expect(page.getByTestId('screen-id')).toHaveText('BBS-SETUP');
  await expectEntry(page.getByTestId('bbs-val-machine_mode'), 'bbs-value.off');
  await expectFrame(page);
  for (let i = 0; i < 3; i++) await page.keyboard.press('ArrowDown'); // accept
  await page.keyboard.press('Enter');
  await expectEntry(page.getByTestId('bbs-val-accept'), 'bbs-field.accept.calls_ris');
  await page.keyboard.press('s');
  const q = page.getByTestId('confirm');
  await expect(q).toContainText(words('bbs-acts.change-line', { label: words('bbs-field.accept'), value: words('bbs-field.accept.calls_ris') }).trim());
  await page.waitForTimeout(400);
  await page.getByTestId('confirm-yes').click();
  await expectHolds(q, 'confirm.press-y');
  await q.dispatchEvent('keydown', { key: 'y' });
  await expect(q).toBeVisible();
  expect(await callsOf(page, 'bbs_set')).toEqual([]);
  await page.keyboard.press('y');
  await expect(q).toHaveCount(0);
  await expectEntry(help(page), 'bbs-acts.save-done', { practice: '' });
  expect(await callsOf(page, 'bbs_set')).toEqual([{ accept: 'calls_ris' }]);
  await expect(page.getByTestId('bbs-changed')).toHaveCount(0);
});

test('BBS-SETUP by mouse: machine mode ON is protected; refused in training; on the pinned route a y turns it on', async ({ page }) => {
  await openStub(page);
  await page.getByTestId('fkey-F8').click();
  await page.getByTestId('rail-BBS-SETUP').click();
  await page.getByTestId('bbs-row-machine_mode').dblclick();
  await expectEntry(page.getByTestId('bbs-machine-on'), 'bbs-machine-on');
  await core(page, (c) => { c.training = true; });
  // W4: training flipped, so BBS-SETUP shows afresh from the store now in use: the change is made again.
  await expect(page.getByTestId('training')).toBeVisible();
  await expectEntry(page.getByTestId('bbs-val-machine_mode'), 'bbs-value.off');
  await page.getByTestId('bbs-row-machine_mode').dblclick();
  await page.getByTestId('action-s').click();
  await expect(help(page)).toContainText(new RegExp(`${literal(words('bbs-acts.mm-refused'))}: ${words('gate.training-refused').split(':')[0]}`));
  await expect(page.getByTestId('confirm')).toHaveCount(0);
  await core(page, (c) => { c.training = false; });
  await expect(page.getByTestId('training')).toHaveCount(0);
  await expectEntry(page.getByTestId('bbs-val-machine_mode'), 'bbs-value.off');
  await page.getByTestId('bbs-row-machine_mode').dblclick();
  await page.getByTestId('action-s').click();
  await yes(page, new RegExp([words('bbs-acts.mm-title'), words('bbs-acts.mm-route', { modem: MODEM }), words('bbs-acts.mm-question')].map(literal).join('[^]*')));
  await expect(help(page)).toHaveText(granted(words('bbs-acts.mm-done', { practice: '' }), 'machine'));
  expect(await callsOf(page, 'bbs_set')).toEqual([{ machine_mode: 'Y' }]);
  await expect(page.getByTestId('bbs-auto')).toContainText(pattern('bbs-auto', { auto: words('bbs-auto.on') }));
  // OFF: a double click (Enter) turns it off at once, with no question.
  await page.getByTestId('bbs-row-machine_mode').dblclick();
  await expectEntry(help(page), 'bbs-direct.machine-off', { practice: '' });
  await expect(page.getByTestId('confirm')).toHaveCount(0);
  await expectEntry(page.getByTestId('bbs-val-machine_mode'), 'bbs-value.off');
  expect(await callsOf(page, 'bbs_set')).toEqual([{ machine_mode: 'Y' }, { machine_mode: 'N' }]);
});

test('BBS-SETUP P: the dry run counts, the y purges; nothing old: nothing asked', async ({ page }) => {
  await openStub(page);
  await page.keyboard.press('F8');
  await page.keyboard.press('b');
  await expect(page.getByTestId('bbs-fields')).toBeVisible();
  await page.keyboard.press('P');
  await page.getByTestId('f-purge-days').press('Enter');
  await expectEntry(help(page), 'bbs-acts.purge-nothing', { kept: 'pending 3' });
  await core(page, (c) => { c.inbox[1].processed = true; });
  await page.keyboard.press('P');
  await page.getByTestId('f-purge-days').fill('60');
  await page.getByTestId('f-purge-days').press('Enter');
  await yes(page, pattern('bbs-acts.purge-delete', { count: 1, days: 60 }));
  await expectEntry(help(page), 'bbs-acts.purged', { purged: 1, from: '' });
  expect((await callsOf(page, 'purge')).map((c) => `${String(c.dry_run)}${String(c.days ?? '')}`)).toEqual(['Y30', 'Y60', 'Y60', 'N60']); // the box starts at purge_days
});

test('BBS-GUARD: add by keyboard, remove an alias by mouse; each after a y', async ({ page }) => {
  await openStub(page);
  await core(page, (c) => { c.aliases = [{ ri: 'AAM49X', members: ['AAM493', 'AAM494'] }]; });
  await page.keyboard.press('F8');
  await page.keyboard.press('g');
  await expect(page.getByTestId('guard-row-0')).toHaveAttribute('data-id', 'AAM491');
  await expectFrame(page);
  await page.keyboard.press('a');
  await page.getByTestId('f-guard').fill('aam493');
  await page.getByTestId('f-guard').press('Enter');
  await yes(page, { id: 'bbs-acts.guard-becomes', slots: { list: 'AAM491, AAM493' } });
  await expectEntry(help(page), 'bbs-acts.guard-done', { practice: '' });
  await expect(page.getByTestId('guard-row-1')).toHaveAttribute('data-id', 'AAM493');
  await page.getByTestId('alias-row-0').click();
  await page.getByTestId('action-Delete').click();
  await yes(page, words('bbs-acts.aliasdel-line', { ri: 'AAM49X' }).split('.')[0]);
  await expect(page.getByTestId('alias-empty')).toBeVisible();
  expect(await callsOf(page, 'guard_set')).toEqual([{ items: 'AAM491,AAM493' }]);
  expect(await callsOf(page, 'alias_del')).toEqual([{ ri: 'AAM49X' }]);
});

test('BBS-ROUTES: add a rule, move it, routing ON (protected), and the re-run (dry run, then traffic)', async ({ page }) => {
  await openStub(page);
  await page.keyboard.press('F8');
  await page.keyboard.press('F9');
  await expect(page.getByTestId('screen-id')).toHaveText('BBS-ROUTES');
  for (const [m, a] of [['AAM5*', 'AAM495'], ['AAM491', 'AAM493, AAM494']]) {
    await page.keyboard.press('a');
    await page.getByTestId('f-rule-match').fill(m);
    await page.getByTestId('f-rule-route').fill('PRACTICE');
    await page.getByTestId('f-rule-ale').fill(a);
    // The rule's service shows once the address book and the services list have answered.
    await expect(page.getByTestId('rule-service')).toHaveAttribute('data-text-id', 'rule-service');
    await expect(page.getByTestId('rule-service')).toContainText(pattern('compose-service-only', { name: 'MARS' }));
    await page.getByTestId('f-rule-ale').press('Enter');
    await yes(page, { id: 'bbs-acts.rule-ale' });
  }
  await expect(page.getByTestId('routes-row-1')).toContainText('AAM493, AAM494');
  // Each rule went with its service (the core refuses a rule without one), and the list names it.
  expect((await callsOf(page, 'route_set')).map((c) => c.service)).toEqual(['mars', 'mars']);
  await expect(page.getByTestId('routes-row-1')).toContainText('MARS');
  await page.getByTestId('routes-row-1').click();
  await page.keyboard.press('-');
  await expectEntry(help(page), 'bbs-direct.moved', { match: 'AAM491', dir: words('bbs-direct.dir-up'), practice: '' });
  await expect(page.getByTestId('confirm')).toHaveCount(0);
  await expect(page.getByTestId('routes-row-0')).toContainText('AAM491');
  await page.keyboard.press('u');
  await expectEntry(help(page), 'bbs-direct.moved-back', { match: 'AAM491', back: words('bbs-direct.dir-down'), practice: '' });
  await expect(page.getByTestId('routes-row-1')).toContainText('AAM491');
  await page.keyboard.press('-');
  await expect(page.getByTestId('routes-row-0')).toContainText('AAM491');
  await expect(selected(page, 'routes')).toContainText('AAM491');
  await page.keyboard.press('o');
  await yes(page, new RegExp(`${literal(words('bbs-acts.ron-title'))}[^]*${literal(MODEM)}`));
  await expectEntry(page.getByTestId('routes-routing'), 'bbs-value.on');
  // The y's act runs on (gale-key's grant, no sooner than 0.6 s after its prepare): one question at a time.
  await expect(help(page)).toHaveText(granted(words('bbs-acts.ron-done', { practice: '' }), 'routing'));
  await page.keyboard.press('R');
  await yes(page, { id: 'bbs-acts.rerun-match', slots: { count: 3 } });
  await expect(help(page)).toContainText(pattern('bbs-acts.rerun-done', { count: 3 }));
  expect((await callsOf(page, 'route_rerun')).map((c) => c.dry_run)).toEqual(['true', 'false']);
  // Routing OFF: at once, no question.
  await page.keyboard.press('o');
  await expectEntry(page.getByTestId('routes-routing'), 'bbs-value.off');
  await expect(page.getByTestId('confirm')).toHaveCount(0);
  expect(await callsOf(page, 'bbs_set')).toEqual([{ routing: 'Y' }, { routing: 'N' }]);
  expect((await callsOf(page, 'route_move')).map((c) => c.dir)).toEqual(['up', 'down', 'up']);
  // Nothing on this screen dials, links or tunes.
  const cmds = await page.evaluate(() => [...new Set((window as unknown as Stub).__galeStub.core.calls.map((c) => String(c.cmd)))].sort());
  // The frame reads the radio side on every screen (scanner_status, station_health,
  // receivers_status, tuner_status), and the start
  // screen reads the calls heard, the stations, the in box, the log and the RX log (v0.2), and the
  // amateur identity for the call prompt (identity_get), and the ALE link line (ale_calls,
  // MIL-STD-188-141B A.5.5.3.4): reads only.
  // gale-key's prepare, confirm and cancel around each question.
  // BBS-ROUTES reads the address book and the services list for a rule's service: reads only.
  for (const c of cmds) expect(c, c).toMatch(/^(status|setup_status|route_|bbs_|keys_list|book_list$|services_list$|scanner_status$|station_health$|receivers_status$|tuner_status$|word_feed$|heard_stations$|list$|log$|rx_log$|identity_get$|ale_calls$|settings_list$|key_prepare$|key_confirm$|key_cancel$|standing_prepare$)/);
});

test('BBS-ROUTES: routing ON and the re-run are refused in training, before any question', async ({ page }) => {
  await openStub(page);
  await core(page, (c) => {
    c.training = true;
    c.rules.push({ id: 9, match: 'AAM491', route: 'P', ale: ['AAM493'], key: '', sched: '', compress: false, mark_processed: true, service: 'mars' });
  });
  await page.keyboard.press('F8');
  await page.keyboard.press('u');
  await expect(page.getByTestId('routes-row-0')).toBeVisible();
  await page.keyboard.press('o');
  await expect(help(page)).toContainText(new RegExp(`${literal(words('bbs-acts.ron-refused'))}: ${words('gate.training-refused').split(':')[0]}`));
  await page.keyboard.press('R');
  await expect(help(page)).toContainText(inTraining('bbs-acts.not-rerun'));
  await expect(page.getByTestId('confirm')).toHaveCount(0);
  expect(await callsOf(page, 'bbs_set')).toEqual([]);
  expect((await callsOf(page, 'route_rerun')).map((c) => c.dry_run)).toEqual(['true']);
});
