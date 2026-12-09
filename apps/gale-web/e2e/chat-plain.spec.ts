import { readFileSync } from 'node:fs';
import { expect, test, type Page } from '@playwright/test';
import type { CoreReply, CoreRequest } from '../src/core/types';
import { expectEntry } from './sheet';

function capture(handoff: boolean) {
  const path = handoff ? 'chat-plain-handoff.jsonl' : 'chat-plain.jsonl';
  const lines = readFileSync(new URL(`../tests/fixtures/core-fdf8b9b4db77/${path}`, import.meta.url), 'utf8')
    .trimEnd().split('\n').map((line) => JSON.parse(line));
  return lines.flatMap((request, i) => i % 2 === 0
    ? [{ request: request as CoreRequest, reply: lines[i + 1] as CoreReply }] : []);
}

async function openChat(page: Page, handoff: boolean, plain = false, missingRead = false) {
  const pairs = capture(handoff);
  const calls: CoreRequest[] = [];
  const unexpected: CoreRequest[] = [];
  let wrote = false;
  await page.routeWebSocket('ws://127.0.0.1:4101/ws', (socket) => {
    socket.onMessage((message) => {
      const { rid, expect_store, ...request } = JSON.parse(String(message)) as CoreRequest;
      // The screen-profile row is read by the app, not by this recording: the core has none to give (#166).
      if (request.cmd === 'settings_list') return void socket.send(JSON.stringify({ ok: false, error: 'not in this recording', rid }));
      calls.push(request);
      // Stop at the existing y controller's hand-off. No prepare reply is fabricated.
      if (handoff && request.cmd === 'key_prepare') return;
      if (missingRead && request.cmd === 'link_format' && request.station === 'STA-B' && request.format === undefined) return;
      const fields = Object.keys(request);
      const matches = pairs.filter(({ request: sample }) => Object.keys(sample).length === fields.length
        && fields.every((field) => request[field] === sample[field]));
      const selectLast = (request.cmd === 'list' && request.limit === 100 && (!handoff || wrote))
        || (request.cmd === 'link_format' && plain);
      const match = selectLast ? matches.at(-1) : matches[0];
      if (!match || (request.cmd === 'send_chat' && expect_store !== 'real')) {
        unexpected.push(request);
        return;
      }
      if (request.cmd === 'send_chat' && match.reply.ok) wrote = true;
      socket.send(JSON.stringify({ ...match.reply, rid }));
    });
  });
  await page.goto('/');
  await expect(page.getByTestId('station')).toHaveText('NCS-A');
  await page.keyboard.press('2');
  const screen = page.getByTestId('screen-CHAT');
  await expect(screen).toBeVisible({ timeout: 1500 });
  return { screen, calls, unexpected, pairs };
}

test('reads received plain chat with a single initial read in development', async ({ page }) => {
  const r = await openChat(page, false);
  await expect(r.screen.getByText('PRACTICE REPLY', { exact: true })).toBeVisible();
  expect(r.calls.filter((request) => request.cmd === 'list' && request.limit === 100)).toEqual([{ cmd: 'list', limit: 100 }]);
  expect(r.calls.filter((request) => request.cmd === 'link_format')).toEqual([{ cmd: 'link_format' }]);
  expect(r.unexpected).toEqual([]);
});

test('refuses a non-plain peer without changing its link or queueing a chat', async ({ page }) => {
  const r = await openChat(page, true);
  await expectEntry(r.screen.getByTestId('chat-none'), 'chat-none');
  await r.screen.getByTestId('chat-to').fill('STA-B');
  await r.screen.getByTestId('chat-text').fill('PRACTICE HELLO');
  await page.getByTestId('action-Ctrl+Enter').click();
  await expectEntry(page.getByTestId('help-line'), 'chat-not-plain', { to: 'STA-B' });
  await expect(page.getByTestId('action-p')).toHaveCount(0);
  expect(r.calls.filter(({ cmd, format }) => cmd === 'link_format' && format !== undefined)).toEqual([]);
  expect(r.calls.some(({ cmd }) => cmd === 'send_chat')).toBe(false);
  expect(r.unexpected).toEqual([]);
});

test('reports an unreadable link as not set to plain', async ({ page }) => {
  const r = await openChat(page, true, true, true);
  await r.screen.getByTestId('chat-to').fill('STA-B');
  await expectEntry(r.screen.getByTestId('chat-plain-link'), 'chat-plain-link', { to: 'STA-B' });
  await r.screen.getByTestId('chat-text').fill('PRACTICE HELLO');
  await page.getByTestId('action-Ctrl+Enter').click();
  await expectEntry(page.getByTestId('help-line'), 'chat-not-plain', { to: 'STA-B' }, { timeout: 8000 });
  expect(r.calls.filter(({ cmd }) => cmd === 'link_format')).toEqual([
    { cmd: 'link_format' },
    { cmd: 'link_format', station: 'STA-B' },
  ]);
  expect(r.calls.some(({ cmd }) => cmd === 'send_chat')).toBe(false);
  expect(r.unexpected).toEqual([]);
});

test('hands one chat for an already-plain peer to the y controller in development', async ({ page }) => {
  const r = await openChat(page, true, true);
  await expectEntry(r.screen.getByTestId('chat-none'), 'chat-none');
  await r.screen.getByTestId('chat-to').fill('STA-B');
  await expectEntry(r.screen.getByTestId('chat-plain-link'), 'chat-plain-link', { to: 'STA-B' });
  await r.screen.getByTestId('chat-text').fill('PRACTICE HELLO');
  await page.getByTestId('action-Ctrl+Enter').click();
  const send = r.pairs.find(({ request }) => request.cmd === 'send_chat')!;
  await expect.poll(() => r.calls.filter(({ cmd }) => cmd === 'key_prepare')).toEqual([
    { cmd: 'key_prepare', msg_id: send.reply.id },
  ]);
  expect(r.calls.filter(({ cmd, format }) => cmd === 'link_format' && format !== undefined)).toEqual([]);
  expect(r.calls.filter(({ cmd }) => cmd === 'send_chat')).toEqual([send.request]);
  expect(r.calls.some(({ cmd }) => cmd === 'key_confirm')).toBe(false);
  expect(r.unexpected).toEqual([]);
});
