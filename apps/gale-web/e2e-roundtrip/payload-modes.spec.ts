import { expect, test } from '@playwright/test';
import { CHECK_MARK } from '../src/screens/check';
import { sendQuestion } from '../src/screens/msg/text';
import { goTo, lineApi, PlaywrightUI, text, until, yes } from './station';
import { lead, literal, words } from './sheet';

/** A help line that says the send did not go: COMPOSE's "not sent", or the Confirmer's "not keyed" or "nothing is prepared". */
const NOT_SENT = new RegExp(`^${literal(lead('compose-say-not-sent'))}|${literal(': not keyed:')}|${literal('nothing is prepared')}`, 'i');
const NOT_SENT_OR_KEYED = new RegExp(`^${literal(lead('compose-say-not-sent'))}|${literal(': not keyed:')}`, 'i');
/** The id in COMPOSE's queued note (compose-note-queued's words before its {id}). */
const QUEUED = new RegExp(`${literal(lead('compose-note-queued'))}(\\S+)`);

test.use({ screenshot: 'off', video: 'off', trace: 'off' });

test('T1 payload modes through the controller and its own live receiver', async ({ browser }) => {
  test.skip(process.env.GALE_T1_PAYLOAD_MODES !== '1', 'requires the local self-receive stand');
  test.setTimeout(240_000);
  const url = process.env.GALE_A_URL!;
  const service = process.env.GALE_RT_SERVICE!;
  const recipient = process.env.GALE_B_ADDR!;
  const api = lineApi('local bench', Number(process.env.GALE_A_API));
  const list = await api.call('services_list');
  const modes = (list.services as { service: string; payload_modes?: string[] }[])
    .find((row) => row.service === service)?.payload_modes ?? [];
  expect(modes).toEqual(expect.arrayContaining(['75S', '75L']));
  const added = await api.call('book_put', { name: recipient, call: recipient, kind: 'station', service });
  expect(added.ok).toBe(true);

  const ui = await PlaywrightUI.open(browser, url);
  const page = ui.page;
  page.setDefaultTimeout(20_000);
  await expect(page.getByTestId('st-core')).toHaveText(words('strip.core-up'));
  for (const mode of modes) {
    await test.step(mode, async () => {
      await goTo(ui, 'MSG-COMPOSE');
      await page.getByTestId('f-to_station').fill(recipient);
      const picker = page.getByTestId('f-payload-mode');
      await expect(picker.locator('option')).toHaveText(modes);
      await page.getByTestId('f-template').selectOption('PLAIN');
      await picker.selectOption(mode);
      const body = page.getByTestId('f-text');
      await body.fill(`BENCH ${mode}`);
      await body.press('Control+Enter');
      await until('the key question shows the selected payload mode', async () => {
        if ((await text(ui, 'confirm'))?.includes(words('compose-ask-payload-mode', { mode }))) return true;
        const note = await text(ui, 'help-line') ?? '';
        if (NOT_SENT.test(note)) throw new Error('the bench send could not be prepared');
        return false;
      }, 30_000);
      await yes(ui, sendQuestion());

      const queued = await until('the confirmed send is identified', async () => {
        const note = await text(ui, 'help-line') ?? '';
        if (NOT_SENT_OR_KEYED.test(note)) throw new Error('the bench send was refused');
        return note.match(QUEUED)?.[1];
      }, 10_000);
      const rxLog = page.getByTestId('rail-RX-LOG');
      if (!(await rxLog.isVisible())) await page.keyboard.press('F8');
      await rxLog.click();
      const marked = page.getByTestId('rxlog-list').getByRole('row').filter({ hasText: `110A ${mode}` })
        .filter({ has: page.getByTestId('rxlog-mark').getByText(CHECK_MARK.whole, { exact: true }) });
      await until('the live decode has a content mark', async () => {
        const out = await api.call('get', { id: queued });
        const row = (out.messages as { state?: string; last_error?: string }[] | undefined)?.[0];
        if (row?.state && ['failed', 'cancelled', 'held'].includes(row.state)) {
          throw new Error(`the bench send is ${row.state}: ${row.last_error ?? 'no reason'}`);
        }
        return await marked.count() > 0;
      }, 60_000);
    });
  }
});
