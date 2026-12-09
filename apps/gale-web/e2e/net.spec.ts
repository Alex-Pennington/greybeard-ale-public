import { readFileSync } from 'node:fs';
import { expect, test, type Page } from '@playwright/test';
import { yes } from './helpers';
import { expectEntry, expectEntryLike, shows } from './sheet';
import { matchingReplies, recording } from '../tests/net-replay';
import type { CoreRequest } from '../src/core/types';

const pairs = recording(readFileSync(new URL('../tests/fixtures/core-fdf8b9b4db77/net.jsonl', import.meta.url), 'utf8'));

type Stage = 'empty' | 'open' | 'oneIn' | 'bothIn' | 'checkedOut' | 'closed' | 'scheduled';
const snapshots: Record<Stage, { list: number; status: number }> = {
  empty: { list: 0, status: 0 },
  open: { list: 1, status: 0 },
  oneIn: { list: 1, status: 1 },
  bothIn: { list: 2, status: 2 },
  checkedOut: { list: 2, status: 3 },
  closed: { list: 3, status: 4 },
  scheduled: { list: 4, status: 4 },
};

async function openNetScreen(page: Page, initial: Stage = 'empty') {
  let stage = initial;
  const calls: CoreRequest[] = [];
  const errors: string[] = [];
  await page.routeWebSocket('ws://127.0.0.1:4101/ws', (socket) => {
    socket.onMessage((message) => {
      const { rid, expect_store, ...request } = JSON.parse(String(message));
      // The screen-profile row is read by the app, not by this recording: the core has none to give (#166).
      if (request.cmd === 'settings_list') return void socket.send(JSON.stringify({ ok: false, error: 'not in this recording', rid }));
      calls.push(request);
      const { list, status } = snapshots[stage];
      const index = request.cmd === 'net_list' ? list : request.cmd === 'net_status' && request.net === 'NET-1' ? status : 0;
      const reply = matchingReplies(pairs, request)[index];
      if (!reply) {
        errors.push(`Unrecorded request: ${JSON.stringify(request)}`);
        return;
      }
      if (reply.ok) {
        switch (request.cmd) {
          case 'net_open': stage = 'open'; break;
          case 'net_checkin': stage = request.station === 'STA-C' ? 'oneIn' : 'bothIn'; break;
          case 'net_checkout': stage = 'checkedOut'; break;
          case 'net_close': stage = 'closed'; break;
          case 'sched_open': stage = 'scheduled'; break;
        }
      }
      socket.send(JSON.stringify({ ...reply, rid }));
    });
  });
  await page.goto('/');
  await expect(page.getByTestId('station')).toHaveText('NCS-A');
  await page.keyboard.press('z');
  await expect(page.getByTestId('screen-NET')).toBeVisible();
  return { calls, errors };
}

test('open by hand, check stations in and out, then close the net', async ({ page }) => {
  const replay = await openNetScreen(page);
  await expectEntry(page.getByTestId('net-list-empty'), 'net-list.empty');
  await page.keyboard.press('a');
  await page.getByTestId('f-name').fill('PRACTICE NET');
  await page.getByTestId('f-roster').fill('STA-B,STA-C,STA-D');
  await page.getByTestId('f-channel').fill('CH01');
  await page.getByTestId('f-ncs').fill('NCS-A');
  await page.getByTestId('f-note').fill('PRACTICE');
  await page.keyboard.press('Enter');
  await yes(page, { id: 'net-open.question', slots: { name: 'PRACTICE NET' } });
  await expectEntry(page.getByTestId('net-missing'), 'net-missing', { missing: 'STA-B, STA-C, STA-D' });

  await page.keyboard.press('i');
  await page.getByTestId('f-station').fill('STA-C');
  await page.getByTestId('f-traffic').fill('1');
  await page.getByTestId('f-remark').fill('READY');
  await page.keyboard.press('Enter');
  await yes(page, { id: 'net-checkin.question', slots: { station: 'STA-C' } });
  await expectEntry(page.getByTestId('net-missing'), 'net-missing', { missing: 'STA-B, STA-D' });

  await page.keyboard.press('i');
  await page.getByTestId('f-station').fill('STA-Z');
  await page.keyboard.press('Enter');
  await yes(page, { id: 'net-checkin.question', slots: { station: 'STA-Z' } });
  await expect(shows(page.getByTestId('net-checkins'), 'net-checkins-cell.off-roster')).toBeVisible();
  // Pinned core fdf8b9b4db77, tests/test_ops.cpp:163, checks via:"radio".
  // The recording has manual check-ins only.
  await expect(shows(page.getByTestId('net-checkins'), 'net-checkins-cell.radio')).toHaveCount(0);

  await page.keyboard.press('j');
  await page.keyboard.press('o');
  await yes(page, { id: 'net-checkout.question', slots: { station: 'STA-C' } });
  await expect(shows(page.getByTestId('net-checkins'), 'net-checkins-cell.out')).toBeVisible();
  await page.keyboard.press('x');
  await yes(page, { id: 'net-close.question', slots: { name: 'PRACTICE NET' } });
  await expectEntry(page.getByTestId('net-closed'), 'net-closed');
  expect(replay.calls.filter(({ cmd }) => cmd === 'net_checkin')).toHaveLength(2);
  expect(replay.errors).toEqual([]);
});

test('open a scheduled net with its channel and roster', async ({ page }) => {
  const replay = await openNetScreen(page, 'closed');
  await expectEntry(page.getByTestId('net-closed'), 'net-closed');
  await page.keyboard.press('s');
  await expect(page.getByText('SCHEDULED NET', { exact: true })).toBeVisible();
  await page.keyboard.press('ArrowDown');
  await page.keyboard.press('Enter');
  await yes(page, { id: 'net-open.question', slots: { name: 'SCHEDULED NET' } });
  await expectEntry(page.getByTestId('net-missing'), 'net-missing', { missing: 'STA-B, STA-C' });
  await expectEntryLike(page.getByTestId('net-channel'), 'net-channel', { channel: 'CH01' });
  expect(replay.calls).toContainEqual({ cmd: 'sched_open', name: 'SCHEDULED NET' });
  expect(replay.errors).toEqual([]);
});
