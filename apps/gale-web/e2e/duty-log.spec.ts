import { readFileSync } from 'node:fs';
import { expect, test } from '@playwright/test';
import { yes } from './helpers';
import { expectEntry } from './sheet';
import type { CoreReply, CoreRequest } from '../src/core/types';

const fixture = new URL('../tests/fixtures/core-fdf8b9b4db77/duty-log.jsonl', import.meta.url);
const lines = readFileSync(fixture, 'utf8').trimEnd().split('\n').map((line) => JSON.parse(line));
const pairs = lines.flatMap((request, i) => i % 2 === 0
  ? [{ request: request as CoreRequest, reply: lines[i + 1] as CoreReply }] : []);

test('take duty, keep the station log, and leave a turnover', async ({ page }) => {
  let log = 0;
  let duty = 0;
  const unexpected: CoreRequest[] = [];
  await page.routeWebSocket('ws://127.0.0.1:4101/ws', (socket) => {
    socket.onMessage((message) => {
      const { rid, expect_store, ...request } = JSON.parse(String(message));
      // The screen-profile row is read by the app, not by this recording: the core has none to give (#166).
      if (request.cmd === 'settings_list') return void socket.send(JSON.stringify({ ok: false, error: 'not in this recording', rid }));
      const fields = Object.keys(request);
      const matches = pairs.filter(({ request: sample }) => Object.keys(sample).length === fields.length
        && fields.every((field) => request[field] === sample[field]));
      const index = request.cmd === 'duty_status' ? duty : request.cmd === 'station_log' ? log : 0;
      const reply = matches[index]?.reply;
      if (!reply) { unexpected.push(request); return; }
      if (reply.ok && ['duty_on', 'duty_off', 'log_add'].includes(request.cmd)) {
        log++;
        if (request.cmd !== 'log_add') duty++;
      }
      socket.send(JSON.stringify({ ...reply, rid }));
    });
  });
  await page.goto('/');
  await expect(page.getByTestId('station')).toHaveText('NCS-A');
  await page.keyboard.press('0');
  await expect(page.getByTestId('screen-DUTY')).toBeVisible({ timeout: 1500 });
  await expectEntry(page.getByTestId('duty-nobody'), 'duty-nobody');
  await expectEntry(page.getByTestId('duty-log-none'), 'duty-log-none');

  await page.keyboard.press('o');
  await page.getByTestId('duty-edit-operator').fill('OP-A');
  await page.getByTestId('duty-edit-note').fill('PRACTICE SHIFT');
  await page.getByTestId('action-Ctrl+Enter').click();
  await yes(page, { id: 'duty-on.question', slots: { operator: 'OP-A' } });
  await expectEntry(page.getByTestId('duty-on-duty'), 'duty-on-duty', { operator: 'OP-A' });
  await expect(page.getByText('OP-A on duty: PRACTICE SHIFT')).toBeVisible();

  for (const [kind, entry] of [['note', 'PRACTICE NOTE'], ['comspot', 'PRACTICE COMSPOT'], ['beadwindow', 'PRACTICE BEADWINDOW']]) {
    await page.keyboard.press('a');
    await page.getByTestId('duty-edit-kind').selectOption(kind);
    await page.getByTestId('duty-edit-note').fill(entry);
    await page.getByTestId('action-Ctrl+Enter').click();
    await yes(page, { id: 'duty-entry.question' });
    await expect(page.getByText(entry, { exact: true })).toBeVisible();
  }
  await page.keyboard.press('f');
  await page.getByTestId('duty-edit-note').fill('PRACTICE HANDOVER');
  await page.getByTestId('action-Ctrl+Enter').click();
  await yes(page, { id: 'duty-off.question', slots: { operator: 'OP-A' } });
  await expectEntry(page.getByTestId('duty-nobody'), 'duty-nobody');
  await expectEntry(page.getByTestId('duty-last-turnover'), 'duty-last-turnover', { turnover: 'PRACTICE HANDOVER' });
  await expect(page.getByText('PRACTICE HANDOVER', { exact: true })).toBeVisible();
  expect(unexpected).toEqual([]);
});
