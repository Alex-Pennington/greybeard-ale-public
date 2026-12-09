import { readFileSync } from 'node:fs';
import { matchingReplies, recording } from '../tests/net-replay';
import { expect, test, type Page } from '@playwright/test';
import { openStub, yes } from './helpers';
import { expectEntry } from './sheet';

async function holdSave(page: Page, command: string) {
  await page.evaluate((cmd) => {
    type Request = (req: { cmd: string }, timeout?: number) => Promise<unknown>;
    const stub = (window as unknown as { __galeStub: { request: Request } }).__galeStub;
    const request = stub.request.bind(stub);
    let release!: () => void;
    const pending = new Promise<void>((resolve) => { release = resolve; });
    stub.request = async (req, timeout) => {
      if (req.cmd === cmd) await pending;
      return request(req, timeout);
    };
    document.addEventListener('release-save', release, { once: true });
  }, command);
  return () => page.evaluate(() => document.dispatchEvent(new Event('release-save')));
}

test('BBS-GUARD list refresh keeps a new guard draft', async ({ page }) => {
  await openStub(page);
  await page.keyboard.press('F8');
  await page.keyboard.press('g');
  await expect(page.getByTestId('guard-row-0')).toBeVisible();
  const release = await holdSave(page, 'guard_set');
  const field = page.getByTestId('f-guard');
  await page.keyboard.press('a');
  await field.fill('BENCH-ONE');
  await field.press('Enter');
  await yes(page);

  await page.keyboard.press('a');
  await field.fill('BENCH-TWO');
  await release();
  await expect(page.getByTestId(/^guard-row-/).filter({ hasText: 'BENCH-ONE' })).toBeVisible();
  await expect(field).toHaveValue('BENCH-TWO');
});

test('BBS-ROUTES list refresh keeps a new rule draft', async ({ page }) => {
  await openStub(page);
  await page.keyboard.press('F8');
  await page.keyboard.press('F9');
  await expect(page.getByTestId('screen-id')).toHaveText('BBS-ROUTES');
  const release = await holdSave(page, 'route_set');
  await page.keyboard.press('a');
  await page.getByTestId('f-rule-match').fill('BENCH-ONE');
  await page.getByTestId('f-rule-route').fill('PRACTICE');
  const ale = page.getByTestId('f-rule-ale');
  await ale.fill('PRAC-TWO');
  await expect(page.getByTestId('rule-service')).toContainText('MARS');
  await ale.press('Enter');
  await yes(page);

  await page.keyboard.press('a');
  const match = page.getByTestId('f-rule-match');
  await match.fill('BENCH-TWO');
  await release();
  await expect(page.getByTestId(/^routes-row-/).filter({ hasText: 'BENCH-ONE' })).toBeVisible();
  await expect(match).toHaveValue('BENCH-TWO');
});

test('SCHEDULE list refresh keeps the next edit', async ({ page }) => {
  await openStub(page);
  await page.keyboard.press('F8');
  await page.keyboard.press('x');
  await page.keyboard.press('n');
  const row = page.getByTestId(/^schedule-row-/).filter({ hasText: 'PRACTICE NET' });
  await row.click();
  await page.keyboard.press('Enter');
  const minutes = page.getByTestId('f-minutes');
  await minutes.fill('90');
  const release = await holdSave(page, 'sched_put');
  await minutes.press('Enter');
  await yes(page);

  await row.click();
  await page.keyboard.press('Enter');
  await minutes.fill('95');
  await release();
  await expect(row).toContainText('90');
  await expect(minutes).toHaveValue('95');
});

test('BOOK list refresh keeps a new entry draft', async ({ page }) => {
  await openStub(page, '&services=mars,amateur');
  await page.keyboard.press('F8');
  await page.keyboard.press('x');
  await page.keyboard.press('b');
  await expect(page.getByTestId(/^book-row-/).first()).toBeVisible();
  await page.keyboard.press('a');
  const name = page.getByTestId('f-name');
  await name.fill('BENCH ONE');
  const call = page.getByTestId('f-call');
  await call.fill('BENCH-ONE');
  await page.getByTestId('f-service').selectOption('mars');
  const release = await holdSave(page, 'book_put');
  await call.press('Enter');
  await yes(page);

  await page.keyboard.press('a');
  await name.fill('BENCH TWO');
  await release();
  await expect(page.getByTestId(/^book-row-/).filter({ hasText: 'BENCH ONE' })).toBeVisible();
  await expect(name).toHaveValue('BENCH TWO');
});

test('SETTINGS list refresh keeps the next edit', async ({ page }) => {
  await openStub(page);
  await page.keyboard.press('F8');
  await page.keyboard.press('x');
  const row = page.getByTestId(/^settings-rows-row-/).filter({ hasText: 'Tries before a message fails' });
  await row.click();
  await page.keyboard.press('Enter');
  const field = page.getByTestId('f-setting');
  await field.fill('5');
  const release = await holdSave(page, 'settings_set');
  await field.press('Control+Enter');
  await yes(page);

  await row.click();
  await page.keyboard.press('Enter');
  await field.fill('6');
  await release();
  await expect(row).toContainText('5');
  await expect(field).toHaveValue('6');
});

test('NET keeps the next check-in draft on refresh', async ({ page }) => {
  await openStub(page);
  await page.keyboard.press('z');
  await expect(page.getByTestId('net-list-empty')).toBeVisible();
  await page.keyboard.press('a');
  await page.getByTestId('f-name').fill('BENCH NET');
  await page.getByTestId('f-channel').fill('PRAC-A');
  await page.getByTestId('f-roster').fill('BENCH-ONE, BENCH-TWO');
  await page.getByTestId('f-name').press('Enter');
  await yes(page);
  await expect(page.getByTestId('net-missing')).toContainText('BENCH-ONE');

  const release = await holdSave(page, 'net_checkin');
  await page.keyboard.press('i');
  const station = page.getByTestId('f-station');
  await station.fill('BENCH-ONE');
  await station.press('Enter');
  await yes(page);

  await page.keyboard.press('i');
  await station.fill('BENCH-TWO');
  await release();
  await expectEntry(page.getByTestId('help-line'), 'net-checkin.done', { station: 'BENCH-ONE' });
  await expect(station).toHaveValue('BENCH-TWO');
  await station.press('Enter');
  await yes(page);
  const checkins = page.getByTestId('net-checkins');
  await expect(checkins).toContainText('BENCH-ONE');
  await expect(checkins).toContainText('BENCH-TWO');
});

test('DUTY keeps the next log draft on refresh', async ({ page }) => {
  const fixture = new URL('../tests/fixtures/core-fdf8b9b4db77/duty-log.jsonl', import.meta.url);
  const pairs = recording(readFileSync(fixture, 'utf8'));
  let log = 1;
  let release!: () => void;
  const pending = new Promise<void>((resolve) => { release = resolve; });
  await page.routeWebSocket('ws://127.0.0.1:4101/ws', (socket) => {
    socket.onMessage(async (message) => {
      const { rid, expect_store: _store, ...request } = JSON.parse(String(message));
      const index = request.cmd === 'station_log' ? log : request.cmd === 'duty_status' ? 1 : 0;
      const reply = matchingReplies(pairs, request)[index];
      if (!reply) {
        if (['duty_status', 'station_log', 'log_add'].includes(request.cmd)) {
          throw new Error(`Unrecorded duty request: ${request.cmd}`);
        }
        socket.send(JSON.stringify({ ok: false, error: 'Not in the duty recording', rid }));
        return;
      }
      if (request.cmd === 'log_add') {
        await pending;
        log++;
      }
      socket.send(JSON.stringify({ ...reply, rid }));
    });
  });
  await page.goto('/');
  await expect(page.getByTestId('station')).not.toBeEmpty();
  await page.keyboard.press('0');
  await expect(page.getByTestId('duty-on-duty')).toBeVisible();
  await page.keyboard.press('a');
  const note = page.getByTestId('duty-edit-note');
  await note.fill('PRACTICE NOTE');
  await page.getByTestId('action-Ctrl+Enter').click();
  await yes(page);

  await page.keyboard.press('a');
  await note.fill('Next draft');
  release();
  await expect(page.getByText('PRACTICE NOTE', { exact: true })).toBeVisible();
  await expect(note).toHaveValue('Next draft');
});
