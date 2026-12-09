// Spec section 8 walk: a first-time member sends one message from power-on, using only the
// Operate layer, in under 10 keystrokes beyond typing the text, with no guide page opened.
//
// Counting. Every key goes through press(), which counts it. The member's words (To,
// Subject, Text) go through typeText(), which is not counted: that is "typing the text".
// Tab between fields, the send key and the confirm's y are keystrokes and are counted.
// The send is protected (it queues traffic for the air), so it takes a trusted keyboard y,
// and the y is one of the counted keys. The spec says "under 10", so the test fails at 10.
//
// The same walk also walks the MARSCOMAP review tasks (a to h, below the section 8 tests) and writes what it
// took: keys, screens and what was read on screen (task-walk.ts). Test 1 is task b, recorded as it runs.
import { expect, test, type Page } from '@playwright/test';
import { openStub, stubCalls } from './helpers';
import { TEST_LANG, after, expectEntry, langUnderTest, firstSentence, formatPattern, formatTail, lead, literal, pattern, pinnedQuery, pinProfile, PROFILES, spaced, term, upTo, words, wordsInDefaultLang } from './sheet';
import { STD, TaskWalk, walkFailed, writeRecord } from './task-walk';

// A task whose test failed is marked so, and the record then goes to test-results only (task-walk.ts).
test.afterEach(({}, info) => {
  walkFailed(info.status !== info.expectedStatus ? (info.error?.message ?? info.status ?? 'failed').split('\n')[0] : null);
});

const BUDGET = 9; // "under 10 keystrokes" (gale-web-screens.md v1.1, section 8)

// The walk runs once per profile (ui-review PLAN.md, Task 2.5): each profile's tests are pinned to it
// (pinProfile), so their words come from its sheet and the stub draws it (?profile=), and each profile
// writes its own record, walk-tasks.<profile>.{md,json}.
// And once in the test language (#166, tests/make_test_lang.py), on the new profile: the same walk in words that are
// not English, with a language that leaves some entries out. It writes no record in docs (the record is of the shipped
// profiles' English); the walk must pass in it, which proves a second language the core row names can be walked.
// And once in STE (#165), the first shipped second language, on the new profile: the same walk in Simplified Technical English.
const RUNS: { prof: (typeof PROFILES)[number]; lang: string | null }[] = [...PROFILES.map((prof) => ({ prof, lang: null })), { prof: 'new', lang: TEST_LANG }, { prof: 'new', lang: 'ste' }];
for (const { prof, lang } of RUNS) {
test.describe(lang ? `profile ${prof} in language ${lang}` : `profile ${prof}`, () => {
  test.beforeEach(() => pinProfile(prof, lang));
  test.afterAll(() => pinProfile(null));

  test('first-time member sends one message in the Operate layer, under 10 keystrokes', async ({ page }) => {
    const pressed: string[] = [];
    // Task b of the review record: the same keys, through the task walk, which presses them on this page.
    const w = new TaskWalk(page, 'b', '');
    const press = async (_p: Page, key: string) => {
      pressed.push(key);
      await w.press(key);
    };
    const typeText = (_p: Page, text: string, o?: Parameters<TaskWalk['type']>[1]) => w.type(text, o);

    // Record any guide page and any Station layer seen during the walk.
    await page.addInitScript(() => {
      const w = window as unknown as { __walk: { guide: boolean; station: boolean } };
      w.__walk = { guide: false, station: false };
      new MutationObserver(() => {
        if (document.querySelector('[data-testid="screen-guide"]')) w.__walk.guide = true;
        if (document.querySelector('[data-testid="layer"]')?.getAttribute('data-text-id') === 'layer.station') w.__walk.station = true;
      }).observe(document, { subtree: true, childList: true, characterData: true });
    });

    await openStub(page); // power-on of a box that has its call (AAM491): the start screen
    await expect(page.getByTestId('screen-first-run')).toHaveCount(0);
    await expectEntry(page.getByTestId('layer'), 'layer.operate');
    await w.begin();
    // MAIN's hint, as the sheet joins it: its first sentence says how to send.
    const hint = ['send', 'compose-key', 'or', 'compose-fkey', 'received'].map((k) => words(`main-hint-operate.${k}`)).join('');
    await w.read('screen-MAIN', firstSentence(hint));

    await press(page, 'F2');
    await expect(page.getByTestId('f-to_station')).toBeFocused();
    await typeText(page, 'AAM492', { note: 'To' });
    await press(page, 'Tab');
    await typeText(page, 'NET CHECK-IN', { note: 'Subject', standards: [STD.am6IGenadmin] });
    await press(page, 'Tab');
    await typeText(page, 'ALL WELL HERE', { note: 'Text', standards: [STD.am6IGenadmin] });
    // The form and the service first (compose_form, book_list, services_list): a send before they
    // come is "still loading", which a loaded host can hit. The service is shown, never asked.
    await expect(page.getByTestId('shown-routing')).toBeVisible();
    // The service, shown, never asked: the only one the station works (the service name is the core's). The new profile
    // folds that row under "N more, filled in" (E15); the send's question names the service, so the walk does not open it.
    const onlyService = upTo(words('compose-service-only', { name: 'MARS', why: '' }), ';');
    const folded = (await page.getByTestId('shown-more').count()) > 0;
    await expect(page.getByTestId('shown')).toHaveAttribute('data-lists', 'read');
    if (!folded) await expect(page.getByTestId('shown-service')).toContainText(onlyService);
    else await expect(page.getByTestId('shown-service')).toHaveCount(0);
    await expect(page.locator('[data-testid="f-prec"] option:checked')).toHaveText(new RegExp(literal(words('prec-R'))));
    await w.read('f-prec', words('prec-R'), { note: 'the urgency is filled in: routine unless changed', standards: [STD.am6JTable1, STD.acp127Prec] });
    await w.read('shown-dtg', new RegExp(term('shown-dtg-value')), { note: 'filled in by the core, never typed', standards: [STD.am6JTable1, STD.acp127Dtg] });
    if (!folded) await w.read('shown-service', onlyService);
    else await w.read('shown-more', new RegExp(literal(words('shown-more-label', { n: 8 }))), { note: 'the rows the standards do not set are folded: the send question names the service' });
    await press(page, 'Control+Enter');
    await expect(page.getByTestId('confirm').getByTestId('confirm-line').filter({ hasText: words('gate.wav-queued') })).toHaveAttribute('data-text-id', 'gate.wav-queued');
    await expect(page.getByTestId('confirm').locator('[data-text-id="gate.will-key"]')).toHaveCount(0);
    await expect(page.getByTestId('confirm')).not.toContainText(lead('gate.will-key').trim());
    await w.read('confirm', words('gate.wav-queued'), { standards: [STD.am6JPlaindress] });
    await expect(page.getByTestId('confirm')).toBeFocused();
    await page.waitForTimeout(400); // a member reads the question; the panel arms at 300 ms
    await press(page, 'y');

    // The result joins the queued note with gale-key's word on it: the note's id and addressee are its slots.
    const queued = upTo(words('compose-note-queued', { id: 'AAM491-17', to: 'AAM492' }), ':');
    await expect(page.getByTestId('help-line')).toContainText(queued);
    await expectEntry(page.getByTestId('st-queued'), 'strip.waiting', { n: 1 });
    expect(await stubCalls(page, 'compose_send')).toBe(1);
    await w.read('help-line', queued);
    await w.read('st-queued', words('strip.waiting', { n: 1 }));
    await w.end();
    w.note('The send is queued as audio for the outbox; the stub keys nothing. Whether it went is task c.');

    const walk = await page.evaluate(() => (window as unknown as { __walk: { guide: boolean; station: boolean } }).__walk);
    expect(walk.guide, 'no guide page opened').toBe(false);
    expect(walk.station, 'Operate layer only').toBe(false);
    expect(await stubCalls(page, 'guide_help')).toBe(0);
    expect(pressed).not.toContain('F8');
    console.log(`walk keystrokes beyond the text: ${pressed.length} (${pressed.join(', ')})`);
    expect(pressed.length).toBeLessThanOrEqual(BUDGET);
  });

  // Coordinator ruling on W1, point 8: a fresh box runs through SETUP, then sends one message.
  // SETUP's keys are counted on their own; the send keeps its own budget of under 10.
  test('a fresh box: SETUP, then one message sent in the Operate layer', async ({ page }) => {
    const setupKeys: string[] = [];
    const sendKeys: string[] = [];
    const press = async (into: string[], key: string) => {
      into.push(key);
      await page.keyboard.press(key);
    };
    await page.goto(`/?stub=1&fresh=1${pinnedQuery()}`);
    await expect(page.getByTestId('screen-first-run')).toBeVisible();
    await expect(page.getByTestId('setup-f-call')).toBeFocused();
    await page.keyboard.type('aam497');
    await expect(page.getByTestId('setup-f-call')).toHaveValue('AAM497');
    await press(setupKeys, 'Enter');
    // No call is set yet, so the core refuses settings_list and the screens draw the default language.
    await expect(page.getByTestId('confirm-title')).toHaveText(wordsInDefaultLang('setup-ask.title', { call: 'AAM497' }));
    await page.waitForTimeout(400);
    await press(setupKeys, 'y');
    // N6: the fingerprint stays on STATION until the member moves on.
    await expect(page.getByTestId('screen-STATION')).toBeVisible({ timeout: 5000 });
    await expect(page.getByTestId('station')).toHaveText('AAM497');
    await expect(page.getByTestId('station-fingerprint')).toHaveText('PRAC TICE FING ERPR');
    await page.waitForTimeout(1500); // it stays: nothing moves it on
    await expect(page.getByTestId('screen-STATION')).toBeVisible();
    await press(setupKeys, 'Enter');
    await expect(page.getByTestId('screen-MAIN')).toBeVisible();
    expect(await stubCalls(page, 'form_submit')).toBe(1);
    // With the call set the core answers settings_list: App reads the screen-profile row and draws the language.
    await expect(page.locator('html')).toHaveAttribute('lang', langUnderTest(), { timeout: 15_000 });

    await press(sendKeys, 'F2');
    await expect(page.getByTestId('f-to_station')).toBeFocused();
    await page.keyboard.type('AAM492');
    await press(sendKeys, 'Tab');
    await page.keyboard.type('NET CHECK-IN');
    await press(sendKeys, 'Tab');
    await page.keyboard.type('ALL WELL HERE');
    // The form first (compose_form): a send before it comes is "still loading", which a loaded host can hit.
    await expect(page.getByTestId('shown-routing')).toBeVisible();
    await expect(page.getByTestId('shown')).toHaveAttribute('data-lists', 'read');
    await press(sendKeys, 'Control+Enter');
    await expect(page.getByTestId('confirm').locator('[data-text-id="gate.wav-queued"]')).toHaveText(words('gate.wav-queued'));
    await page.waitForTimeout(400);
    await press(sendKeys, 'y');
    await expect(page.getByTestId('help-line')).toContainText(upTo(words('compose-note-queued', { id: 'AAM497-17', to: 'AAM492' }), ':'));
    console.log(`fresh walk: SETUP keystrokes beyond the call: ${setupKeys.length} (${setupKeys.join(', ')}); send keystrokes beyond the text: ${sendKeys.length} (${sendKeys.join(', ')})`);
    expect(sendKeys.length).toBeLessThanOrEqual(BUDGET);
    expect(await stubCalls(page, 'guide_help')).toBe(0);
  });

  // The MARSCOMAP review tasks (the review brief, Phase 1: "Extend the existing screen walk so it walks each
  // task above and records the steps taken"). Each starts at power-on on the stub, in the Operate layer, and
  // takes the shortest route by keys the screens offer; task b is test 1 above. The record goes to
  // docs/ui-review/walk-tasks.<profile>.json and .md (task-walk.ts writeRecord) after the last test. A task the screens
  // cannot finish is recorded "stopped" with where; the run fails only when a screen no longer shows what the
  // record says it showed.
  test.describe('review tasks: walked and recorded', () => {
    test.afterAll(() => {
      console.log(`task walk record: ${writeRecord(prof, lang)}`);
    });

    test('a. read a received message', async ({ page }) => {
      const w = new TaskWalk(page, 'a', '');
      await openStub(page);
      await w.begin();
      await w.read('main-received', new RegExp(literal(words('main-received-title')) + pattern('main-received-title.count', { n: /\d+/ }).source), { note: 'MAIN lists the newest received, one line each, with no key' });
      await w.press('m');
      await w.read('inbox-row-0', words('in-state', { word: words('in-state-NEW'), state: 'NEW' }));
      await w.press('ArrowDown', { note: 'nothing is selected until the member selects' });
      await w.read('inbox-row-0', 'AAM493-7');
      await w.press('Enter');
      await w.read('view-state', words('in-state', { word: words('in-state-READ'), state: 'READ' }), { note: 'opening it marks it read' });
      await w.read('view-pane', 'SUBJ/NET CHECK-IN//', { standards: [STD.am6IGenadmin, STD.am6JSchematic, STD.acp127Format] });
      await w.read('view-pane', 'GENTEXT/REMARKS/PRACTICE TEXT ONE//');
      await w.read('view-pane', 'NNNN', { standards: [STD.am6JTable1, STD.acp127Eom] });
      await w.end();
    });

    test('c. confirm a sent message arrived', async ({ page }) => {
      // ?receipts=1: one practice message already sent, whose receipt comes back from its addressee.
      const w = new TaskWalk(page, 'c', '&receipts=1');
      await openStub(page, '&receipts=1');
      await w.begin();
      await w.read('st-counts', words('strip.counts-receipted', { n: 1 }), { note: 'the status strip counts receipts back; it does not say for which message' });
      await w.press('o');
      await w.read('screen-MSG-OUTBOX', words('outbox-counts.receipted', { n: 1 }).trim());
      await expect(page.locator('[data-testid^="outbox-row-"]', { hasText: 'AAM491-17' })).toContainText(words('delivery-next_hop_receipted'));
      // The new profile's Arrived? keeps the three facts apart (frame ACK, delivery, station receipt); classic has
      // one Station receipt column and a line in MSG-VIEW's head (arrived.on, the sheet's switch).
      if (words('arrived.on')) {
        const by = words('receipt-by', { by: 'AAM492', when: '' }).trim();
        await w.readRow('outbox', 'AAM491-17', by, { standards: [STD.am6JAcp131, STD.acp131Qsl], note: 'Arrived? names the three marks apart: Frame ACK, Delivery, Station receipt (QSL); the last names the addressee' });
        await w.press('ArrowDown');
        await w.press('Enter');
        await w.read('view-arrived', by, { standards: [STD.am6JAcp131, STD.acp131Qsl] });
      } else {
        await w.readRow('outbox', 'AAM491-17', words('receipt-from', { by: 'AAM492' }), { standards: [STD.am6JAcp131, STD.acp131Qsl], note: 'the State column says "Next hop receipted"; the receipt column names the addressee' });
        await w.press('ArrowDown');
        await w.press('Enter');
        await w.read('screen-MSG-VIEW', words('receipt-from', { by: 'AAM492' }), { standards: [STD.am6JAcp131, STD.acp131Qsl] });
      }
      await w.end();
      w.note('Started from a message sent before the walk (?receipts=1), as an operator checks one sent earlier. The OUTBOX row answers it with one key (o); the last two keys open the message for the receipt\'s own row id.');
    });

    test('d. see whether the station is linked', async ({ page }) => {
      const w = new TaskWalk(page, 'd', '');
      await openStub(page);
      await w.begin();
      if (prof === 'new') {
        // MAIN B (PLAN.md Phase 7): the link is on the strip only, read from the station controller's ale_calls
        // (Task 3.1: status.link and ale_calls disagree; the UI shows ale_calls). The Call panel shows the last call.
        await expectEntry(page.getByTestId('st-link'), 'strip.no-link');
        await w.read('st-link', words('strip.no-link'), { note: 'status strip, from the station controller\'s ale_calls (parts.tsx st-link): the one place that answers "linked"', standards: [STD.s141bAck, STD.s141bEnd] });
        await w.read('main-last-call', words('main-last-call.none'), { note: 'MAIN\'s Call panel, from ale_calls (main/link.ts callRows)' });
        await w.read('main-call', words('main-call-stage'));
        await w.read('main-incoming', spaced(upTo(words('inc-call.answer'), ' (')));
        await w.end();
        w.note('Read with no key, on MAIN. One place answers: the status strip reads "no link" from ale_calls. The Call panel gives the last call ("Last call: none"), not the link. The stub\'s status.link names AAM492 linked, and the strip does not read it.');
        w.note('Seeing the link needs no link control. MAIN says where one is made: the Call panel points to the Station book, where l places a call and r ends it (main-call-stage), and the Incoming panel says Answer and Decline are not available, as the core has no command for them (inc-call.answer, and HELP\'s help-no-keying). So no step here is recorded "not available".');
        w.notDeterminable('Whether status.link and ale_calls disagree on a real core with a scanner running: T1 has no scanner (Task 3.1). The strip shows the station controller\'s view either way.');
        return;
      }
      await expectEntry(page.getByTestId('st-link'), 'strip.linked', { stations: 'AAM492' });
      await w.read('st-link', words('strip.linked', { stations: 'AAM492' }), { note: 'status strip, from the core\'s status.link (parts.tsx st-link)' });
      await w.read('main-ale', words('main-ale-none.lead'), { note: 'MAIN\'s Call panel, from ale_calls (main/link.ts)', standards: [STD.s141bAck, STD.s141bEnd] });
      await w.read('main-call', words('main-call-stage'));
      await w.read('main-incoming', spaced(upTo(words('inc-call.answer'), ' (')));
      await w.end();
      w.note('Read with no key, on MAIN. Two places answer and on the stub they disagree: the status strip reads "linked AAM492" and the Call panel reads "ALE link: none".');
      w.note('Seeing the link needs no link control. MAIN says where one is made: the Call panel points to the Station book, where l places a call and r ends it (main-call-stage), and the Incoming panel says Answer and Decline are not available, as the core has no command for them (inc-call.answer, and HELP\'s help-no-keying). So no step here is recorded "not available".');
      w.notDeterminable('Whether status.link and ale_calls disagree on a real core: on the stub they are separate fixtures. A real core\'s status and ale_calls during a link would answer it (the T1 ALE case reads both).');
    });

    test('e. turn radio silence (EMCON) on', async ({ page }) => {
      const w = new TaskWalk(page, 'e', '');
      await openStub(page);
      await w.begin();
      await expectEntry(page.getByTestId('st-emcon'), 'strip.emcon-off');
      await w.read('st-emcon', words('strip.emcon-off'));
      await w.press('F8', { note: 'SETTINGS is in the Station setup layer only' });
      await expectEntry(page.getByTestId('layer'), 'layer.station');
      await w.read('layer', words('layer.station'));
      await w.press('x');
      await w.read('settings-emcon', words('settings-emcon.before') + words('settings-emcon.off'));
      await w.press('e');
      await expectEntry(page.getByTestId('confirm-question'), 'act.emcon.on.ask');
      await w.read('confirm', words('act.emcon.on.ask'), { standards: [STD.acp167Emcon] });
      await expect(page.locator('[data-testid="confirm-line"][data-text-id="act.emcon.on.l2"]')).toHaveText(words('act.emcon.on.l2'));
      await w.read('confirm', upTo(words('act.emcon.on.l2'), ':'));
      await page.waitForTimeout(400); // the panel arms at 300 ms
      await w.press('y');
      await expectEntry(page.getByTestId('help-line'), 'act.emcon.on.done');
      await w.read('help-line', words('act.emcon.on.done'));
      await w.read('settings-emcon', words('settings-emcon.before') + words('settings-emcon.on'));
      await expectEntry(page.getByTestId('st-emcon'), 'strip.emcon-on');
      await w.read('st-emcon', words('strip.emcon-on'), { note: 'the status strip shows it on every screen' });
      await w.end();
    });

    test('f. find a station heard today', async ({ page }) => {
      const w = new TaskWalk(page, 'f', '');
      // Noon UTC today on the page's clock, so "today" (Task 1.12's HH:MMZ) never flips with the time
      // of day the walk runs at: the stub's stations were heard 15 min and 3 h before it.
      await page.clock.setFixedTime(new Date(`${new Date().toISOString().slice(0, 10)}T12:00:00Z`));
      await openStub(page);
      await w.begin();
      if (prof === 'new') {
        // Last heard as a time (Task 1.12): HH:MMZ today, DD HH:MMZ before; the age is the hover text.
        const today = formatPattern('radio-heard-today', { hh: /\d{2}/, mm: /\d{2}/ });
        await w.read('main-contacts', new RegExp(`AAM493 ${today.source}`), { note: 'MAIN\'s Contacts panel lists stations heard, with the time each was last heard, with no key' });
        await w.press('F8', { note: 'HEARD is in the Station setup layer only' });
        await w.press('w');
        await w.readRow('heard-list', 'AAM493', today);
        await w.readRow('heard-list', 'AAM495', today);
        await w.end();
        w.note('HEARD gives "Last heard" as a time: HH:MMZ for today (UTC), DD HH:MMZ before that, and the age as the hover text. A station heard today shows a time with no day.');
        return;
      }
      await w.read('main-contacts', new RegExp(`AAM493 ${formatPattern('radio-ago-min', { n: /\d+/ }).source}`), { note: 'MAIN\'s Contacts panel lists stations heard, with how long ago, with no key' });
      await w.press('F8', { note: 'HEARD is in the Station setup layer only' });
      await w.press('w');
      await w.readRow('heard-list', 'AAM493', new RegExp(literal(formatTail('radio-ago-min'))));
      await w.readRow('heard-list', 'AAM495', new RegExp(literal(formatTail('radio-ago-h'))));
      await w.end();
      w.note('No column says "today": HEARD gives "Last heard" as an age (N min ago, N h ago) and "Last day" as a count. The member works out "today" from the age.');
    });

    test('g. load or replace a key, and confirm on screen that it is the one in use', async ({ page }) => {
      const w = new TaskWalk(page, 'g', '');
      await openStub(page);
      await w.begin();
      await w.press('F8', { note: 'KEYS is in the Station setup layer only' });
      await w.press('j');
      await w.read('keys-now', `${lead('keys-now')}PRAC1`);
      await w.read('keys-tape', `${lead('keys-tape')}PRAC1`);
      await w.press('L');
      await expect(page.getByTestId('f-tape')).toBeFocused();
      // A made-up tape, pasted: the box masks it (settings.spec.ts KEYS).
      await w.type('TAPE PRACX\nKEY 00 MADEUPKEYMATERIALQX7', { note: 'the key tape, pasted into a masked box' });
      await w.press('Control+Enter');
      await expectEntry(page.getByTestId('confirm-typed'), 'confirm.typed-ask', { expect: 'LOAD', typed: '' });
      await w.read('confirm', words('act.keys.load.type', { word: 'LOAD' }));
      await w.type('LOAD');
      await w.press('Enter');
      await page.waitForTimeout(400); // the panel arms at 300 ms
      await w.press('y');
      // The core's summary of the load is the slot: "tape ... added" is the core's words.
      await w.read('help-line', words('act.keys.loaded', { tape: upTo(words('act.keys.tape', { tape: words('act.keys.tape-named', { tape: 'PRACX' }), net: words('act.keys.for', { net: 'PRACX-NET' }), label: words('act.keys.compliance', { label: 'not CNSA 2.0 compliant' }), added: 1, already: 0, expired: 0 }), ', ') }));
      await w.read('keys-tape', `PRACX01${words('keys.key-beside', { beside: 'PRACX-NET, not CNSA 2.0 compliant' })}`, { note: 'the loaded key is listed as held' });
      await expectEntry(page.getByTestId('keys-now'), 'keys-now', { keys: `PRAC1${words('keys.key-beside', { beside: 'PRACTICE-NET, not CNSA 2.0 compliant' })}` });
      await w.read('keys-now', words('keys-now', { keys: `PRAC1${words('keys.key-beside', { beside: 'PRACTICE-NET, not CNSA 2.0 compliant' })}` }), { note: 'the key in use is still the one that was in use before' });
      await w.stop('KEYS after the load: the loaded key PRACX01 shows under the keys held, and the keys in use still name PRAC1. KEYS offers no key that puts a held key into use.');
      w.note('Replace: KEYS offers Z (Zeroize: a key or a whole tape, its indicator typed again, then y). It was not walked: wiping the key in use is not a routine step, and the load above already stops short of confirming the key in use.');
      w.notDeterminable('Whether a real core lists a just-loaded key in "Keys now". The stub\'s rally_status answers a fixed keys_now (src/core/stub-forms.ts:280). The core lists its keyring\'s keys for sending (phoenix_nest_mars src/appliance-core/src/api_server.cpp, rally_status), which depends on the tape\'s dates. A load on a real core with a tape current today would answer it.');
    });

    test('h. change a setting, and confirm on screen that it was saved and when it takes effect', async ({ page }) => {
      const w = new TaskWalk(page, 'h', '');
      await openStub(page);
      await w.begin();
      await w.press('F8', { note: 'SETTINGS is in the Station setup layer only' });
      await w.press('x');
      // The new profile finds a row by its label with /; classic goes down the rows.
      if (prof === 'new') {
        await w.press('/', { note: 'Find: a box that shows only the settings whose label holds what is typed (E12)' });
        await w.type('Tries');
        await w.press('Enter', { note: 'leaves the box and keeps what was typed' });
      }
      await w.read('settings-rows', 'Tries before a message fails');
      await w.seekRow('settings-rows', 'Tries before a message fails');
      await w.readRow('settings-rows', 'Tries before a message fails', new RegExp(`fails\\s*3\\s*${literal(words('settings.range.between', { min: 1, max: 20 }))}`));
      await w.press('Enter');
      await expect(page.getByTestId('f-setting')).toBeFocused();
      await expect(page.getByTestId('f-setting')).toHaveValue('3');
      await w.press('Backspace', { note: 'the box opens holding the value now, with the cursor after it' });
      await w.type('5');
      await w.press('Control+Enter');
      await expectEntry(page.getByTestId('confirm-question'), 'act.set.ask');
      await w.read('confirm', words('act.set.ask'));
      await page.waitForTimeout(400); // the panel arms at 300 ms
      await w.press('y');
      // The result joins the setting's new value and when it takes effect ("; " between, acts.ts).
      await w.read('help-line', `${words('act.set.is', { label: 'Tries before a message fails', value: '5' })}; ${upTo(words('act.set.restart'), ':')}`, { note: 'saved, and when it takes effect: at the next start' });
      await w.readRow('settings-rows', 'Tries before a message fails', new RegExp(`fails\\s*5${literal(words('setting-col.next-start'))}`), { note: 'the row shows the new value and when it takes effect' });
      // The screen's own line on when settings take effect: the clause after its first colon.
      await w.read('screen-SETTINGS', upTo(after(words('settings-hint'), ': '), '.'), { note: 'the screen\'s own line on when settings take effect' });
      await w.end();
      // The new profile says it one way in both places (PLAN Task 1.10); classic keeps today's two wordings.
      if (!upTo(words('act.set.restart'), ':').includes(words('setting-col.next-start').trim().replace(/^\(|\)$/g, ''))) {
        w.note(`When it takes effect is said twice, in two wordings: the help line "${upTo(words('act.set.restart'), ':')}" (until the next message replaces it) and the row "${words('setting-col.next-start').trim()}".`);
      }
    });
  });
});
}
