import { expect, test } from '@playwright/test';
import { writeFileSync } from 'node:fs';
import { API, line } from '../e2e-real/core';
import { yes } from './helpers';

const live = !!process.env.GALE_WEB_URL;
const body = /SUBJ\/s\/\/\s+GENTEXT\/REMARKS\/5\/\//i;

type StubCore = {
  receiptsBack: boolean;
  outbox: { to: string; core_state: string; body: string }[];
  calls: { cmd: string }[];
};

type BootWindow = Window & {
  __galeStub: { core: StubCore };
  audit: { keys: string[]; first: string; guide: boolean; station: boolean };
};

test('first send from boot MAIN takes fewer than ten keydowns without GUIDE', async ({ page }) => {
  test.setTimeout(live ? 120_000 : 60_000);
  const evidence = process.env.GALE_FIRST_SEND_EVIDENCE;
  if (live && !evidence) throw new Error('Run through the first-send-live station step');
  let cold = false;
  const record = async (confirmed = false) => {
    if (!evidence) return;
    // One length per captured keydown, including modifiers. Never export typed characters.
    const keydowns = await page.evaluate(() => (window as unknown as BootWindow).audit?.keys.map(k => k.length) ?? []);
    writeFileSync(evidence, JSON.stringify({ cold, keydowns, confirmed }));
  };

  // Bind the line API readback to this page's send, even with old identical outbox rows.
  let sends = 0;
  let id = '';
  if (live) page.on('websocket', socket => {
    let pending = '';
    socket.on('framesent', ({ payload }) => {
      const req = JSON.parse(String(payload));
      if (req.cmd === 'compose_send') {
        sends++;
        pending = String(req.rid);
      }
    });
    socket.on('framereceived', ({ payload }) => {
      const reply = JSON.parse(String(payload));
      if (pending && String(reply.rid) === pending && reply.ok === true && typeof reply.id === 'string') {
        id = reply.id;
        pending = '';
      }
    });
  });
  await page.addInitScript(() => {
    const audit = { keys: [] as string[], first: '', guide: false, station: false };
    (window as unknown as BootWindow).audit = audit;
    window.addEventListener('keydown', e => audit.keys.push(e.key), true);
    new MutationObserver(() => {
      audit.first ||= document.querySelector('[data-testid="screen-id"]')?.textContent ?? '';
      audit.guide ||= !!document.querySelector('[data-testid="screen-guide"]');
      audit.station ||= !!document.querySelector('[data-testid="layer"][data-text-id="layer.station"]');
    }).observe(document, { subtree: true, childList: true, attributes: true });
  });

  // Fresh browser on a provisioned station. No saved draft, profile override or navigation.
  await page.goto(live ? '/' : '/?stub=1');
  await record();
  await expect(page.getByTestId('frame')).toHaveAttribute('data-link', 'up', { timeout: 30_000 });
  await expect(page.getByTestId('screen-MAIN')).toBeVisible();
  await expect(page.getByTestId('layer')).toHaveAttribute('data-text-id', 'layer.operate');
  await expect(page.locator('[data-testid="training-band"], [data-testid="nodata-band"], [data-testid="confirm"]')).toHaveCount(0);
  const start = await page.evaluate(() => {
    const w = window as unknown as BootWindow;
    return { ...w.audit, stub: !!w.__galeStub };
  });
  expect(start).toEqual({ first: 'MAIN', guide: false, station: false, keys: [], stub: !live });
  cold = true;
  await record();
  if (!live) {
    const prior = await page.evaluate(() => {
      const core = (window as unknown as BootWindow).__galeStub.core;
      // Enable the stub's automatic send result without seeding a prior practice send.
      core.receiptsBack = true;
      return core.outbox.length;
    });
    expect(prior).toBe(0);
  }

  try {
    // A one-character station address, subject and report. Count even text and modifiers.
    await page.keyboard.press('F2');
    await expect(page.getByTestId('f-to_station')).toBeFocused();
    for (const field of ['f-to_station', 'f-subject', 'f-text']) {
      expect((await page.getByTestId(field).inputValue()).length).toBe(0);
    }
    await page.keyboard.press('a');
    await page.keyboard.press('Tab');
    await expect(page.getByTestId('f-subject')).toBeFocused();
    await page.keyboard.press('s');
    await page.keyboard.press('Tab');
    await expect(page.getByTestId('f-text')).toBeFocused();
    await page.keyboard.press('5');
    await expect(page.getByTestId('shown')).toHaveAttribute('data-lists', 'read');
    await expect(page.getByTestId('shown-routing')).toBeVisible();
    await page.keyboard.press('Control+Enter');
    await yes(page);
  } finally {
    await record();
  }

  if (live) {
    await expect.poll(async () => {
      if (!id || sends !== 1) return false;
      const r = await line(API, { cmd: 'get', id });
      const row = (r.messages as Record<string, string>[] | undefined)?.[0];
      // A fast ACK can advance the sent row before the first read (roundtrip.ts WENT_OUT).
      return r.ok === true && row?.id === id && row.direction === 'out' &&
        ['sent', 'delivered', 'acked', 'unacked'].includes(String(row.core_state ?? row.state).toLowerCase()) && body.test(row.body);
    }, { timeout: 60_000 }).toBe(true);
    expect(sends).toBe(1);
  } else {
    await expect.poll(() => page.evaluate(() => {
      const { outbox } = (window as unknown as BootWindow).__galeStub.core;
      return outbox.map(row => [row.to, row.core_state, row.body]);
    })).toEqual([['A', 'sent', expect.stringMatching(body)]]);
    const commands = await page.evaluate(() => (window as unknown as BootWindow).__galeStub.core.calls.map(c => c.cmd));
    expect(commands.filter(c => c === 'compose_send')).toHaveLength(1);
    expect(commands.filter(c => c.startsWith('guide_'))).toEqual([]);
  }
  const audit = await page.evaluate(() => (window as unknown as BootWindow).audit);
  expect(audit.guide).toBe(false);
  expect(audit.station).toBe(false);
  expect(audit.keys).toEqual(['F2', 'a', 'Tab', 's', 'Tab', '5', 'Control', 'Enter', 'y']);
  expect(audit.keys.length).toBeLessThan(10);
  await record(true);
});
