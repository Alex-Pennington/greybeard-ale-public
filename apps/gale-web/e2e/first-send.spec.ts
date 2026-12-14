import { expect, test } from '@playwright/test';
import { yes } from './helpers';

type StubCore = {
  receiptsBack: boolean;
  outbox: { to: string; core_state: string; body: string }[];
  calls: { cmd: string }[];
};

type BootWindow = Window & {
  __galeStub: { core: StubCore };
  audit: { keys: string[]; guide: boolean; station: boolean };
};

test('first send from boot MAIN takes fewer than ten keydowns without GUIDE', async ({ page }) => {
  test.setTimeout(60_000); // Allow for a cold dev server on a shared runner.
  await page.addInitScript(() => {
    const audit = { keys: [] as string[], guide: false, station: false };
    (window as unknown as BootWindow).audit = audit;
    window.addEventListener('keydown', e => audit.keys.push(e.key), true);
    new MutationObserver(() => {
      audit.guide ||= !!document.querySelector('[data-testid="screen-guide"]');
      audit.station ||= !!document.querySelector('[data-testid="layer"][data-text-id="layer.station"]');
    }).observe(document, { subtree: true, childList: true, attributes: true });
  });

  // Fresh browser on a provisioned station. No saved draft, profile override or navigation.
  await page.goto('/?stub=1');
  await expect(page.getByTestId('screen-MAIN')).toBeVisible({ timeout: 30_000 });
  await expect(page.getByTestId('layer')).toHaveAttribute('data-text-id', 'layer.operate');
  const prior = await page.evaluate(() => {
    const core = (window as unknown as BootWindow).__galeStub.core;
    // Enable the stub's automatic send result without seeding a prior practice send.
    core.receiptsBack = true;
    return core.outbox.length;
  });
  expect(prior).toBe(0);

  // A one-character station address, subject and report. Count even text and modifiers.
  await page.keyboard.press('F2');
  await expect(page.getByTestId('f-to_station')).toBeFocused();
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

  await expect.poll(() => page.evaluate(() => {
    const { outbox } = (window as unknown as BootWindow).__galeStub.core;
    return outbox.map(row => [row.to, row.core_state, row.body]);
  })).toEqual([['A', 'sent', expect.stringMatching(/SUBJ\/s\/\/\s+GENTEXT\/REMARKS\/5\/\//i)]]);
  const { audit, commands } = await page.evaluate(() => {
    const w = window as unknown as BootWindow;
    return { audit: w.audit, commands: w.__galeStub.core.calls.map(c => c.cmd) };
  });
  expect(commands.filter(c => c === 'compose_send')).toHaveLength(1);
  expect(commands.filter(c => c.startsWith('guide_'))).toEqual([]);
  expect(audit.guide).toBe(false);
  expect(audit.station).toBe(false);
  expect(audit.keys).toEqual(['F2', 'a', 'Tab', 's', 'Tab', '5', 'Control', 'Enter', 'y']);
  expect(audit.keys.length).toBeLessThan(10);
});
