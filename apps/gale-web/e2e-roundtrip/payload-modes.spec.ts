import { expect, test } from '@playwright/test';
import { CHECK_MARK } from '../src/screens/check';
import { COMPOSE_READY_EXPR, composeSend } from './roundtrip';
import { goTo, lineApi, railEntry, PlaywrightUI, text, until, type StationUI } from './station';
import { lead, literal, pattern, words } from './sheet';

/** A help line that says the send did not go: COMPOSE's "not sent", or the Confirmer's "not keyed" (confirm.not-keyed-moved). */
const NOT_KEYED = pattern('confirm.not-keyed-moved').source;
const NOT_SENT_OR_KEYED = new RegExp(`^${literal(lead('compose-say-not-sent'))}|${NOT_KEYED}`, 'i');
/** The id in COMPOSE's queued note (compose-note-queued's words before its {id}). */
const QUEUED = new RegExp(`${literal(lead('compose-note-queued'))}(\\S+)`);
/** The template the bench sends in. */
const TEMPLATE = 'PLAIN';
/** The caption COMPOSE draws once the core's form for a template is in (Compose.tsx: shown-caption, its title). */
const captionOf = (title: string) => `${words('shown-caption')}${words('shown-caption-title', { title })}`;

/**
 * Wait until COMPOSE shows the core's form for the template, as its own screen says it: the caption names that form's
 * title, and COMPOSE_READY_EXPR (the service line and both lists) reads ready. The caption keeps the last form's title
 * while a new template's form is fetched, so ready alone would pass on the default template's form (T1 runs
 * 20261208T051346Z, 064328Z, 074508Z: Ctrl+Enter before PLAIN's form, "the form is still loading"). A form the core
 * cannot give fails at once with COMPOSE's own words; one that never comes fails naming what the screen shows.
 */
async function formIn(ui: StationUI, title: string, W: number): Promise<void> {
  const want = captionOf(title);
  const seen = async () => ({ caption: await text(ui, 'shown-caption'), ready: await ui.evaluate<string>(COMPOSE_READY_EXPR),
    error: await text(ui, 'compose-error'), help: await text(ui, 'help-line') });
  await until(`COMPOSE has the core's ${TEMPLATE} form ("${want}")`, async () => {
    const error = await text(ui, 'compose-error');
    if (error) throw new Error(`COMPOSE can't read the ${TEMPLATE} form: ${error}`);
    return (await text(ui, 'shown-caption')) === want && (await ui.evaluate<string>(COMPOSE_READY_EXPR)) === 'ready';
  }, W, seen);
}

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
  expect(modes).toEqual(expect.arrayContaining(['75S', '75L', '4800S']));
  const added = await api.call('book_put', { name: recipient, call: recipient, kind: 'station', service });
  expect(added.ok).toBe(true);

  const ui = await PlaywrightUI.open(browser, url);
  const page = ui.page;
  page.setDefaultTimeout(20_000);
  await expect(page.getByTestId('st-core')).toHaveText(words('strip.core-up'));
  const form = await api.call('compose_form', { template: TEMPLATE, service });
  expect(form.ok).toBe(true);
  const title = String(form.title ?? TEMPLATE);
  for (const mode of modes.filter((m) => /^[0-9]/.test(m))) {
    await test.step(mode, async () => {
      await goTo(ui, 'MSG-COMPOSE');
      // The pick waits for the core's template list to offer it; then the form for it, before anything is typed.
      await page.getByTestId('f-template').selectOption(TEMPLATE);
      await formIn(ui, title, 30_000);
      await page.getByTestId('f-to_station').fill(recipient);
      const picker = page.getByTestId('f-payload-mode');
      await expect(picker.locator('option')).toHaveText(modes);
      await picker.selectOption(mode);
      await page.getByTestId('f-text').fill(`BENCH ${mode}`);
      await formIn(ui, title, 30_000);
      await composeSend(ui, 'local bench', 30_000, async () => {
        expect(await text(ui, 'confirm')).toContain(words('compose-ask-payload-mode', { mode }));
      });

      const queued = await until('the confirmed send is identified', async () => {
        const note = await text(ui, 'help-line') ?? '';
        if (NOT_SENT_OR_KEYED.test(note)) throw new Error('the bench send was refused');
        return note.match(QUEUED)?.[1];
      }, 10_000);
      await (await railEntry(page, 'RX-LOG')).click();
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
