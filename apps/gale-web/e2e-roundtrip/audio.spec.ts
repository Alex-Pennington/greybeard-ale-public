// T1's audio case on the controller stand (tests/rt_audio.py runs it, tools/agent_walk.py t1 calls it): station A's RADIO
// screen draws the sound card its controller read from the stand's /proc/asound and the card's two levels, and ] and [
// move the picked level by 5 at once, the card (the stand's amixer, GALE_FAKE_AMIXER_STATE) holding what the screen says.
// The result goes to $GALE_RT_OUT/audio.json, which rt_audio.py reads.
//   GALE_A_URL, GALE_A_API, GALE_A, GALE_RT_WAIT_MS, GALE_RT_OUT: as roundtrip.spec.ts reads them.
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { expect, test } from '@playwright/test';
import { capWait } from './roundtrip';
import { PlaywrightUI, railEntry, text, until } from './station';
import { words } from './sheet';

const env = (k: string, d = '') => process.env[k] || d;
const OUT = () => env('GALE_RT_OUT', join('test-results', 'roundtrip'));
const W = () => capWait(Number(env('GALE_RT_WAIT_MS')));

function save(name: string, r: unknown): void {
  mkdirSync(OUT(), { recursive: true });
  writeFileSync(join(OUT(), `${name}.json`), JSON.stringify(r, null, 2));
}

/** The card's levels as the stand's amixer holds them. */
const card = (): { Speaker: number; Mic: number } => JSON.parse(readFileSync(env('GALE_FAKE_AMIXER_STATE'), 'utf8'));
const percent = (cell: string | null) => Number(/(\d+)%/.exec(cell ?? '')?.[1] ?? NaN);

test('T1 audio: RADIO shows the sound card and its levels, and ] and [ move the picked level', async ({ browser }) => {
  test.skip(env('GALE_RT_CASE_STEP') !== 'audio', "the controller stand's audio case only (GALE_RT_CASE_STEP=audio)");
  const ui = await PlaywrightUI.open(browser, env('GALE_A_URL'));
  const t0 = Date.now();
  try {
    await expect(ui.page.getByTestId('station')).toHaveText(env('GALE_A'), { timeout: W() });
    await expect(ui.page.getByTestId('st-core')).toHaveText(words('strip.core-up'), { timeout: W() });
    await (await railEntry(ui.page, 'RADIO')).click();
    await until('screen RADIO', async () => (await text(ui, 'screen-id')) === 'RADIO', 10_000);
    await expect(ui.page.getByTestId('radio-audio-ft897d-card')).toHaveText('CODEC', { timeout: W() });
    const cap = () => text(ui, 'radio-audio-ft897d-capture');
    const before = percent(await cap());
    expect(before).toBe(card().Mic);
    expect(percent(await text(ui, 'radio-audio-ft897d-playback'))).toBe(card().Speaker);
    await expect(ui.page.getByTestId('radio-audio-rsp2-card')).toHaveText('-');
    await ui.key(']');
    await until('the receive level five higher on the screen', async () => percent(await cap()) === before + 5, W(), cap);
    expect(card().Mic).toBe(before + 5);
    await ui.key('[');
    await until('the receive level back on the screen', async () => percent(await cap()) === before, W(), cap);
    expect(card().Mic).toBe(before);
    save('audio', { ok: true, ms: Date.now() - t0, before });
  } catch (e) {
    save('audio', { ok: false, ms: Date.now() - t0, error: e instanceof Error ? e.message : String(e) });
    throw e;
  }
});
