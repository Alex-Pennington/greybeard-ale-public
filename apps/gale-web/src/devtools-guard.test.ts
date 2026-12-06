// The browser's DevTools shortcuts are dropped before any handler of gale-web's (keys.ts
// installDevtoolsGuard); gale-web's own keys go through untouched.
import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { installDevtoolsGuard, isBrowserDevtoolsKey } from './keys';

type K = { key: string; code?: string; ctrlKey?: boolean; shiftKey?: boolean; altKey?: boolean; metaKey?: boolean };

const DEVTOOLS: K[] = [];
for (const mod of [{ ctrlKey: true }, { metaKey: true }]) {
  for (const l of ['I', 'J', 'C', 'K', 'M']) DEVTOOLS.push({ key: l, code: `Key${l}`, shiftKey: true, ...mod });
  DEVTOOLS.push({ key: 'u', code: 'KeyU', ...mod });
}
// gale-web's own keys, the chords near the DevTools ones included.
const OWN: K[] = [
  { key: 'F12', code: 'F12' }, { key: 'F8', code: 'F8' }, { key: 'm', code: 'KeyM' }, { key: 'y', code: 'KeyY' },
  { key: 'Escape', code: 'Escape' }, { key: 'Enter', code: 'Enter', ctrlKey: true },
  { key: 'V', code: 'KeyV', ctrlKey: true, shiftKey: true }, { key: '=', code: 'Equal', ctrlKey: true },
  { key: 't', code: 'KeyT', altKey: true }, { key: 'p', code: 'KeyP', altKey: true },
  { key: 'I', code: 'KeyI', shiftKey: true }, { key: 'u', code: 'KeyU' }, { key: 'i', code: 'KeyI', ctrlKey: true, altKey: true, shiftKey: true },
];
const name = (k: K) => `${k.ctrlKey ? 'Ctrl+' : ''}${k.metaKey ? 'Meta+' : ''}${k.altKey ? 'Alt+' : ''}${k.shiftKey ? 'Shift+' : ''}${k.key}`;

describe('isBrowserDevtoolsKey', () => {
  it('names each DevTools shortcut', () => {
    for (const k of DEVTOOLS) expect(isBrowserDevtoolsKey(k), name(k)).toBe(true);
  });
  it('reads the physical key too, so a layout does not let one through', () => {
    expect(isBrowserDevtoolsKey({ key: 'Ш', code: 'KeyI', ctrlKey: true, shiftKey: true })).toBe(true);
  });
  it('leaves every key of gale-web alone', () => {
    for (const k of OWN) expect(isBrowserDevtoolsKey(k), name(k)).toBe(false);
  });
});

describe('installDevtoolsGuard', () => {
  let off: () => void;
  let seen: string[];
  const later = (e: KeyboardEvent) => seen.push(e.key);
  beforeEach(() => {
    seen = [];
    off = installDevtoolsGuard(window);
    window.addEventListener('keydown', later);
  });
  afterEach(() => {
    off();
    window.removeEventListener('keydown', later);
  });
  const press = (k: K) => {
    const e = new KeyboardEvent('keydown', { ...k, bubbles: true, cancelable: true });
    document.body.dispatchEvent(e);
    return e;
  };
  it('prevents the default of each DevTools shortcut, and no later handler sees it', () => {
    for (const k of DEVTOOLS) expect(press(k).defaultPrevented, name(k)).toBe(true);
    expect(seen).toEqual([]);
  });
  it("lets gale-web's own keys through, default and all", () => {
    for (const k of OWN) expect(press(k).defaultPrevented, name(k)).toBe(false);
    expect(seen).toEqual(OWN.map((k) => k.key));
  });
  it('is gone once removed', () => {
    off();
    expect(press(DEVTOOLS[0]).defaultPrevented).toBe(false);
    off = () => {};
  });
});
