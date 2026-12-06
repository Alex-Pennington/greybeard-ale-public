import { execFileSync, spawn } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { setTimeout as wait } from 'node:timers/promises';
import { expect, test } from '@playwright/test';
import { PlaywrightUI, lineApi } from './station';
import { words } from './sheet';

test.use({ screenshot: 'off', video: 'off', trace: 'off' });

test('T1 names a sustained idle process and clears its notice after recovery', async ({ browser }) => {
  test.skip(process.env.GALE_T1_IDLE_CPU !== '1', 'requires the real controller and kiosk');
  test.setTimeout(60_000);
  const name = 'gale-idle-cpu-probe';
  const api = lineApi('local bench', Number(process.env.GALE_A_API));
  const ui = await PlaywrightUI.open(browser, process.env.GALE_A_URL!);
  const alert = ui.page.getByTestId('st-idle-cpu');
  const sampler = JSON.parse(process.env.GALE_IDLE_SAMPLE_COMMAND!) as string[];
  const output = process.env.GALE_IDLE_SAMPLE_OUTPUT!;
  const sample = async () => {
    await wait(1150);
    execFileSync(sampler[0], sampler.slice(1), { timeout: 4000 });
    return JSON.parse(readFileSync(output, 'utf8')).process as string | null;
  };

  await expect(ui.page.getByTestId('st-core')).toHaveText(words('strip.core-up'));
  expect(await sample()).toBeNull();
  expect(await sample()).toBeNull();
  await expect(alert).toHaveCount(0);

  const worker = spawn('timeout', ['20s', 'bash', '-c', 'exec -a "$1" yes', 'idle-probe', name],
    { stdio: 'ignore' });
  const stopped = new Promise<void>((resolve, reject) => {
    worker.once('close', () => resolve());
    worker.once('error', reject);
  });
  try {
    expect(await sample()).toBeNull();
    await expect.poll(sample, { timeout: 12_000 }).toBe(name);
    expect((await api.call('station_health')).idle_cpu).toMatchObject({ process: name });
    await expect(alert).toHaveText(words('strip.idle-cpu', { process: name }));
    await expect(alert).toBeInViewport();
  } finally {
    worker.kill('SIGTERM');
    await stopped;
  }
  // One mixed interval can still contain CPU from before the probe ended.
  await expect.poll(sample, { timeout: 12_000 }).toBeNull();
  const cleared = (await api.call('station_health')).idle_cpu;
  expect(cleared).toMatchObject({ sampled_at: expect.any(Number) });
  expect(cleared).not.toHaveProperty('process');
  await expect(alert).toHaveCount(0);
});
