// The stub's guide pages are the core's own, copied to src/core/core-guide by
// scripts/core-guide.mjs (Alex, 2026-12-06: "Delete, stub reads core"). gale-web holds no guide
// page of its own: a screen the core has no page for gets found: false and the MAIN page, as the
// core's guide_help does.
import { execFileSync } from 'node:child_process';
import { describe, expect, it } from 'vitest';
import { CORE_PAGES, parsePage, StubGuide } from '../../core/stub-guide';

const ctx = { training: false, callSet: true, sentOwn: false };
const core = Object.keys(CORE_PAGES).map((p) => p.replace(/^.*\//, '').replace(/\.page$/, '')).sort();

describe('the core\'s own guide pages (src/core/core-guide, a copy of the core\'s guide/)', () => {
  it('the copy holds the core\'s pages, and the check script takes it', () => {
    for (const id of ['MAIN', 'START', 'MSG-INBOX', 'MSG-COMPOSE', 'RADIO', 'CAPTURES', 'GW-BOOK', 'GW-CHANNELS', 'GW-SCHEDULE', 'GW-STATION']) expect(core, id).toContain(id);
    execFileSync(process.execPath, ['scripts/core-guide.mjs', 'check'], { cwd: process.cwd(), stdio: 'pipe', env: { ...process.env, GALE_CORE_DIR: '' } });
  });
  it('each parses with the stub\'s parser, under its own file name', () => {
    for (const [path, text] of Object.entries(CORE_PAGES)) {
      const p = parsePage(text);
      expect('error' in p ? p.error : '', path).toBe('');
      if (!('error' in p)) expect(p.id, path).toBe(path.replace(/^.*\//, '').replace(/\.page$/, ''));
    }
  });
  it('the stub serves each one as built in, word for word, and no other page', () => {
    const g = new StubGuide();
    for (const id of core) {
      const r = g.handle({ cmd: 'guide_page_get', id }, ctx);
      expect(r.origin, id).toBe('built in');
      expect(r.text, id).toBe(CORE_PAGES[`./core-guide/${id}.page`]);
    }
    const listed = (g.handle({ cmd: 'guide_list' }, ctx).pages as { id: string }[]).map((p) => p.id).filter((id) => !/^(FORM|TYPE)-/.test(id));
    expect(listed).toEqual(core);
  });
  it('resolves the stage 8 pages and their related links', () => {
    const g = new StubGuide();
    for (const screen of ['CHAT', 'CISA-FOG', 'CONFIRM', 'DUTY', 'FIRST-RUN', 'FKEYS', 'FORM-EDIT', 'FORMS',
      'GUIDE', 'HELP', 'MONTHLY', 'MSG-LIST', 'NET', 'NO-DATA', 'RX-LOG']) {
      const id = screen === 'FORM-EDIT' ? 'GW-FORM-EDIT' : screen;
      const r = g.handle({ cmd: 'guide_help', screen }, ctx);
      expect(r.found, screen).toBe(true);
      const page = r.page as { id: string; see: string[] };
      expect(page.id, screen).toBe(id);
      for (const link of page.see) expect(g.handle({ cmd: 'guide_get', id: link }, ctx).found, link).toBe(true);
    }
  });
  it('SETTINGS, DETAILS and KEYS have a page of their own (UI review Phase 7)', () => {
    const g = new StubGuide();
    for (const screen of ['SETTINGS', 'DETAILS', 'KEYS']) {
      const r = g.handle({ cmd: 'guide_help', screen }, ctx);
      expect(r.found, screen).toBe(true);
      expect((r.page as { id: string }).id, screen).toBe(screen);
    }
  });
  it('a screen the core has no page for: found false, and the core\'s MAIN page', () => {
    const g = new StubGuide();
    for (const screen of ['UNKNOWN-SCREEN']) {
      const r = g.handle({ cmd: 'guide_help', screen }, ctx);
      expect(r.found, screen).toBe(false);
      expect(r.asked, screen).toBe(screen);
      expect((r.page as { id: string }).id, screen).toBe('MAIN');
    }
  });
});
