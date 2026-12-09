import { expect, type Page } from '@playwright/test';
import { layoutOf } from '../src/sheet';
import { pinnedQuery, words } from './sheet';

/** Open gale-web on the stub core (dev server, ?stub=1). */
export async function openStub(page: Page, extra = ''): Promise<void> {
  await page.goto(`/?stub=1${extra}${extra.includes('profile=') ? '' : pinnedQuery()}`);
  await expect(page.getByTestId('frame')).toBeVisible();
  await expect(page.getByTestId('station')).toHaveText('AAM491');
}

/**
 * Open a screen by its rail entry. The new profile draws the rail on MAIN only (PLAN.md, Phase 7, Frame A), so from
 * another screen go to MAIN first (F10); classic draws the rail on every screen and is clicked where it stands.
 */
export async function openByRail(page: Page, id: string): Promise<void> {
  if ((await page.getByTestId('rail').count()) === 0) {
    await page.keyboard.press('F10');
    await expect(page.getByTestId('rail')).toBeVisible();
  }
  await page.getByTestId(`rail-${id}`).click();
}

/** Calls the stub core answered, by name. */
export async function stubCalls(page: Page, cmd: string): Promise<number> {
  return page.evaluate((c) => {
    const s = (window as unknown as { __galeStub: { core: { calls: { cmd: string }[] } } }).__galeStub;
    return s.core.calls.filter((x) => x.cmd === c).length;
  }, cmd);
}

export const BANDS = ['title-bar', 'rail', 'status-strip', 'fkey-bar'] as const;

export async function expectFrame(page: Page): Promise<void> {
  // The rail is on the screens the sheet's rail-screens names (MAIN only in the new profile; "*" is every screen).
  const rails = layoutOf('rail-screens');
  const screenName = (await page.getByTestId('screen-id').textContent()) ?? '';
  for (const b of BANDS) {
    if (b === 'rail' && !rails.includes('*') && !rails.includes(screenName)) await expect(page.getByTestId(b)).toHaveCount(0);
    else await expect(page.getByTestId(b)).toBeVisible();
  }
  // The action bar and help line, or the confirm panel in their place.
  const confirm = await page.getByTestId('confirm').count();
  if (!confirm) {
    await expect(page.getByTestId('action-bar')).toBeVisible();
    await expect(page.getByTestId('help-line')).toBeVisible();
  }
  // Nothing scrolls sideways.
  const sideways = await page.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth);
  expect(sideways).toBe(false);
}

/** A sheet entry and its slots: what a question shows, named by its tag (data-text-id). */
export interface Entry { id: string; slots?: Record<string, string | number> }

/**
 * Answer the open question with a trusted keyboard y, once the panel has armed (300 ms). With an
 * entry, the panel must show it first: an element of the panel names the entry (data-text-id) and
 * shows its words with those slots, in the profile under test. A string or pattern is matched
 * against the panel's text, for a question whose words are the core's.
 */
export async function yes(page: Page, shows?: Entry | RegExp | string): Promise<void> {
  const q = page.getByTestId('confirm');
  await expect(q).toBeFocused();
  if (shows && typeof shows === 'object' && !(shows instanceof RegExp)) {
    await expect(q.locator(`[data-text-id="${shows.id}"]`).first()).toHaveText(words(shows.id, shows.slots));
  } else if (shows) await expect(q).toContainText(shows);
  await page.waitForTimeout(400);
  await page.keyboard.press('y');
  await expect(q).toHaveCount(0);
}

/** The selected row of a W1 list. */
export const selected = (page: Page, list: string) => page.locator(`[data-testid^="${list}-row-"][aria-selected="true"]`);
