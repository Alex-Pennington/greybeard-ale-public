// src/sheet.ts and the sheets it joins (ui-review PLAN.md, Phase 0, Task 0.2).
import { readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { afterEach, describe, expect, it } from 'vitest';
import { coreText, fill, fmt, joinSheet, keysOf, layoutOf, look, PROFILES, setProfile, SHEETS, stubProfile, t, textIdOf, tt } from './sheet';
import { fkeyBar, screenDef, SCREENS } from './screens';

const DIR = join(__dirname, '..', 'sheets');
afterEach(() => setProfile(null));

describe('the sheets', () => {
  it('each profile has the same group files, with the same key paths (the words may differ)', () => {
    const files = (p: string) => readdirSync(join(DIR, p)).sort();
    const paths = (v: unknown, at = ''): string[] => (v && typeof v === 'object' && !Array.isArray(v)
      ? Object.entries(v as Record<string, unknown>).flatMap(([k, x]) => paths(x, `${at}/${k}`)) : [at]);
    expect(files('new')).toEqual(files('classic'));
    for (const f of files('classic')) {
      const read = (p: string) => paths(JSON.parse(readFileSync(join(DIR, p, f), 'utf8'))).sort();
      expect(`${f}\n${read('new').join('\n')}`).toBe(`${f}\n${read('classic').join('\n')}`);
    }
  });
  it('every file is canonical JSON: sorted keys, two-space indent, one trailing newline', () => {
    const sorted = (v: unknown): unknown => (Array.isArray(v) ? v.map(sorted)
      : v && typeof v === 'object' ? Object.fromEntries(Object.keys(v).sort().map((k) => [k, sorted((v as Record<string, unknown>)[k])])) : v);
    for (const p of PROFILES) for (const f of readdirSync(join(DIR, p))) {
      const text = readFileSync(join(DIR, p, f), 'utf8');
      expect(`${p}/${f}\n${text}`).toBe(`${p}/${f}\n${JSON.stringify(sorted(JSON.parse(text)), null, 2)}\n`);
    }
  });
  it('a key written in two group files is refused', () => {
    expect(() => joinSheet('x', { a: { text: { k: '1' } }, b: { text: { k: '2' } } })).toThrow(/text\.k is in both a\.json and b\.json/);
    expect(() => joinSheet('x', { a: { words: {} } })).toThrow(/unknown section 'words'/);
  });
  it('fills named slots and leaves any other {word} alone', () => {
    expect(fill('{a} and {b} and {c}', { a: 1, b: 'x' })).toBe('1 and x and {c}');
  });
  it('reads text, formats, keys, layout and look by tag, and refuses a tag with no entry', () => {
    for (const p of PROFILES) {
      setProfile(p);
      expect(t('state-word', { word: 'IDLE' })).toBe('* IDLE');
      expect(fmt('clock', { hh: '01', mm: '02', ss: '03' })).toBe('01:02:03Z');
      expect(keysOf('screens')['MSG-INBOX']).toEqual({ fkey: 'F3', key: 'm' });
      expect(layoutOf('rail')[0]).toBe('MAIN');
      expect(look('day')['--bg']).toBe('#f4f1e8');
      expect(look('amber')['--font']).toBe("'IBM Plex Mono', monospace");
      expect(() => t('no-such-tag')).toThrow(/no text 'no-such-tag'/);
    }
  });
  it('the screens read their label, help, keys and rail from the sheet', () => {
    expect(screenDef('MSG-INBOX').label).toBe(SHEETS.classic.text['screen-MSG-INBOX']);
    expect(SCREENS.filter((s) => s.rail).map((s) => s.id)).toEqual(layoutOf('rail'));
    expect(fkeyBar('operate').map((f) => f.fkey)).toEqual(['F1', 'F2', 'F3', 'F5', 'F8', 'F10', 'F12']);
    expect(fkeyBar('station').find((f) => f.fkey === 'F8')?.label).toBe('Back to operate');
  });
  it("the stub's ?profile= names the screens' profile, beside the stub's own head", () => {
    expect(stubProfile('?stub=1&profile=classic')).toBe('classic');
    expect(stubProfile('?stub=1&profile=head,new')).toBe('new');
    expect(stubProfile('?stub=1&profile=head')).toBeNull();
    expect(stubProfile('?profile=classic')).toBeNull(); // outside the stub it does nothing
  });
});

describe('the text id (PLAN.md design point 4)', () => {
  it('tt() gives an element the words of one entry and data-text-id naming it', () => {
    expect(tt('strip.waiting', { n: 2 })).toEqual({ 'data-text-id': 'strip.waiting', children: t('strip.waiting', { n: 2 }) });
    expect(coreText('AS SENT')).toEqual({ 'data-text-id': 'core', children: 'AS SENT' });
    expect(() => tt('no-such-tag-here')).toThrow(/no text 'no-such-tag-here'/);
  });
  it('textIdOf() names the entry whose words are exactly the text, and no entry for anything else', () => {
    const w = t('strip.waiting', { n: 7 });
    expect(textIdOf(w)).toBe('strip.waiting');
    expect(textIdOf(`${w} and more`)).toBeUndefined(); // words joined from more than one place
    expect(textIdOf('NOT FROM THE SHEET 12345')).toBeUndefined(); // core text
    expect(textIdOf('')).toBeUndefined();
    expect(textIdOf(null)).toBeUndefined();
  });
  it.each(PROFILES)('textIdOf() names no entry when two entries drew the same words (%s)', (p) => {
    setProfile(p);
    const same = Object.entries(SHEETS[p].text).filter(([, v]) => !v.includes('{'));
    const seen = new Map<string, string>();
    const pair = same.map(([k, v]) => { const was = seen.get(v); seen.set(v, k); return was ? [was, k, v] : null; }).find(Boolean);
    expect(pair).toBeTruthy();
    const [a, b, v] = pair!;
    t(a); t(b);
    expect(textIdOf(v)).toBeUndefined();
  });
});
