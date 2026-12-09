// Capture every screen in both layers with sheet entries represented by their tags and slots.
// The baseline checks which entries appear, their order, and their interpolated values.
//   GALE_SHEET_RENDER=write npx vitest run src/sheet-render.test.tsx
// Rewrite the baseline when the screen's entries or values change.
import { act, cleanup, render, screen } from '@testing-library/react';
import { readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { afterAll, afterEach, beforeAll, describe, expect, it, vi } from 'vitest';
import { App } from './App';
import { StubCore, StubTransport } from './core/stub';
import { SCREENS, type Layer } from './screens';
import { lang, PROFILES, profile as shown, type Profile, setProfile, sheet } from './sheet';

const baselineOf = (profile: Profile): string => join(__dirname, `sheet-render.tags.${profile}.json`);
const WRITE = process.env.GALE_SHEET_RENDER === 'write';

// The clock stands still at one instant, so every time, date and age on a screen is the same on each
// run and is compared as it is drawn: the formats are checked with the words. Timers still run.
beforeAll(() => { vi.useFakeTimers({ toFake: ['Date'], now: new Date('2026-12-05T12:00:00Z') }); });
afterAll(() => { vi.useRealTimers(); });
afterEach(() => { cleanup(); setProfile(null); });

/**
 * The operator's view of the frame, in document order: each run of text between two elements (React
 * may draw one run as several text nodes; the operator reads one), and each title, placeholder and
 * aria-label.
 */
function read(root: Element): string[] {
  const out: string[] = [];
  const walk = (el: Element) => {
    for (const a of ['title', 'placeholder', 'aria-label']) {
      const v = el.getAttribute(a);
      if (v) out.push(`@${a} ${v}`);
    }
    let run = '';
    const flush = () => { const t = run.replace(/\s+/g, ' ').trim(); if (t) out.push(t); run = ''; };
    for (const c of Array.from(el.childNodes)) {
      if (c.nodeType === 3) run += c.textContent ?? '';
      else if (c.nodeType === 1) { flush(); walk(c as Element); }
    }
    flush();
  };
  walk(root);
  return out;
}

const settle = () => act(async () => { for (let i = 0; i < 6; i++) await new Promise((r) => setTimeout(r, 15)); });

async function renderScreen(id: string, layer: Layer): Promise<string[]> {
  // The stub core's screen-profile row says what the test pinned, as the core's would for the station.
  const core = new StubCore();
  core.settings.op.op['screen-profile'] = `${shown()}:${lang()}`;
  render(<App transport={new StubTransport(core, 0)} initial={{ screen: id, layer }} />);
  await settle();
  const once = read(screen.getByTestId('frame'));
  await settle();
  const twice = read(screen.getByTestId('frame'));
  // A screen still loading would differ between two reads: the capture would not be repeatable.
  expect(twice).toEqual(once);
  cleanup();
  return twice;
}

function tagTemplate(tag: string, template: string): string {
  if (!template.trim()) return template;
  const slots = [...new Set(template.match(/\{\w+\}/g) ?? [])].sort();
  const values = slots.map((slot) => ` ${slot.slice(1, -1)}=${slot}`).join('');
  return template.replace(/\S[\s\S]*\S|\S/, () => `‹${tag}›${values}`);
}

function useTagTemplates(): () => void {
  const { text, keys } = sheet();
  const restore: (() => void)[] = [];
  for (const [tag, template] of Object.entries(text)) {
    text[tag] = tagTemplate(tag, template);
    restore.push(() => { text[tag] = template; });
  }
  for (const [table, actions] of Object.entries(keys)) {
    for (const [action, entry] of Object.entries(actions)) {
      for (const field of ['label', 'help'] as const) {
        const template = entry[field];
        if (template === undefined) continue;
        entry[field] = tagTemplate(`keys.${table}.${action}.${field}`, template);
        restore.push(() => { entry[field] = template; });
      }
    }
  }
  return () => restore.forEach((reset) => reset());
}

const CASES: { id: string; layer: Layer }[] = SCREENS.flatMap((s) => (['operate', 'station'] as Layer[]).map((layer) => ({ id: s.id, layer })));

async function renderAll(): Promise<Record<string, string[]>> {
  const reset = useTagTemplates();
  try {
    const out: Record<string, string[]> = {};
    for (const c of CASES) out[`${c.layer} ${c.id}`] = await renderScreen(c.id, c.layer);
    return out;
  } finally {
    reset();
  }
}

describe('screens render their expected sheet entries', () => {
  if (WRITE) {
    for (const profile of PROFILES) {
      it(`writes the baseline of profile ${profile}`, async () => {
        setProfile(profile);
        const all = await renderAll();
        writeFileSync(baselineOf(profile), `${JSON.stringify(all, null, 1)}\n`);
      }, 300_000);
    }
    return;
  }
  for (const profile of PROFILES) {
    const baseline = JSON.parse(readFileSync(baselineOf(profile), 'utf8')) as Record<string, string[]>;
    it(`profile ${profile}: the baseline holds every screen of both layers`, () => {
      expect(Object.keys(baseline).sort()).toEqual(CASES.map((c) => `${c.layer} ${c.id}`).sort());
    });
    it(`profile ${profile}: every screen renders its expected entries and values`, async () => {
      setProfile(profile);
      const all = await renderAll();
      const differ = Object.keys(baseline).filter((k) => JSON.stringify(all[k]) !== JSON.stringify(baseline[k]));
      for (const k of differ.slice(0, 3)) expect({ [k]: all[k] }).toEqual({ [k]: baseline[k] });
      expect(differ).toEqual([]);
    }, 300_000);
  }
});
