import { readFileSync } from 'node:fs';
import { expect, test } from '@playwright/test';
import type { CoreReply, CoreRequest } from '../src/core/types';
import { builtWords } from './sheet';

const fixture = new URL('../tests/fixtures/core-fdf8b9b4db77/report-monthly.jsonl', import.meta.url);
const lines = readFileSync(fixture, 'utf8').trimEnd().split('\n').map((line) => JSON.parse(line));
const pairs = lines.flatMap((request, i) => i % 2 === 0
  ? [{ request: request as CoreRequest, reply: lines[i + 1] as CoreReply }] : []);

test('read the current month, request another month, and show a core refusal', async ({ page }) => {
  const calls: CoreRequest[] = [];
  const unexpected: CoreRequest[] = [];
  await page.routeWebSocket('ws://127.0.0.1:4101/ws', (socket) => {
    socket.onMessage((message) => {
      const { rid, ...request } = JSON.parse(String(message)) as CoreRequest;
      // The screen-profile row is read by the app, not by this recording: the core has none to give (#166).
      if (request.cmd === 'settings_list') return void socket.send(JSON.stringify({ ok: false, error: 'not in this recording', rid }));
      calls.push(request);
      const fields = Object.keys(request);
      const match = pairs.find(({ request: sample }) => Object.keys(sample).length === fields.length
        && fields.every((field) => request[field] === sample[field]));
      if (!match) { unexpected.push(request); return; }
      socket.send(JSON.stringify({ ...match.reply, rid }));
    });
  });
  await page.goto('http://127.0.0.1:4173/');
  await expect(page.getByTestId('station')).toHaveText('NCS-A');
  await page.keyboard.press('1');
  const report = page.getByTestId('screen-MONTHLY');
  await expect(report).toBeVisible({ timeout: 1500 });

  const output = report.getByTestId('monthly-report-text');
  await expect(output).toContainText('MONTHLY STATION REPORT 2026-12');
  await expect(output).toContainText('COMSPOT 1, BEADWINDOW 0, LOG NOTES 0');

  // The built app (:4173) draws the default profile.
  await expect(report.getByTestId('monthly-month-label')).toHaveAttribute('data-text-id', 'monthly-month-label');
  await expect(report.getByTestId('monthly-month-label')).toContainText(builtWords('monthly-month-label'));
  const month = report.getByTestId('monthly-month');
  await month.fill('2026-11');
  await month.press('Enter');
  await expect(output).toContainText('MONTHLY STATION REPORT 2026-11');
  await expect(output).toContainText('COMSPOT 0, BEADWINDOW 0, LOG NOTES 0');

  await month.fill('2026-13');
  await month.press('Enter');
  // The core's refusal, drawn as the core sent it.
  await expect(report.getByTestId('monthly-error')).toHaveAttribute('data-text-id', 'core');
  await expect(report.getByTestId('monthly-error')).toContainText('month: YYYY-MM');
  await expect(output).toHaveCount(0);
  expect(calls.filter(({ cmd }) => cmd === 'report_monthly')).toEqual([
    { cmd: 'report_monthly' },
    { cmd: 'report_monthly', month: '2026-11' },
    { cmd: 'report_monthly', month: '2026-13' },
  ]);
  expect(unexpected).toEqual([]);
});
