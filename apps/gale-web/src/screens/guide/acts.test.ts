// Guide acts (W4) on a real Confirmer and the stub core: a page edit and a put-back each ask one
// question, and change nothing before the yes. The core takes the page id from the text, so a
// text naming another page is refused in the check.
import { describe, expect, it } from 'vitest';
import { makeApi } from '../../core/api';
import { StubCore, StubTransport } from '../../core/stub';
import { Confirmer, type ConfirmSpec } from '../../confirm/controller';
import { askPagePut, askPageReset, madePage, textPageId, type Ask } from './acts';
import { t } from '../../sheet';

function rig(core = new StubCore()) {
  const api = makeApi(new StubTransport(core, 0));
  const notes: string[] = [];
  let last: Promise<void> = Promise.resolve();
  const c = new Confirmer({ api, link: () => 'up', show: () => undefined, say: (x) => notes.push(x), where: () => 'here' });
  const ask: Ask = (s: ConfirmSpec) => {
    last = c.ask(s);
  };
  const writes = () => core.calls.filter((x) => x.cmd === 'guide_page_put' || x.cmd === 'guide_page_reset');
  return { core, api, c, ask, asked: () => last, notes, writes };
}
const noop = () => undefined;
const source = async (api: ReturnType<typeof makeApi>, id: string) => String((await api.guide_page_get(id)).text);

describe('the page text', () => {
  it('names its page on the PAGE line; FORM- and TYPE- pages are made, not written', () => {
    expect(textPageId('; a note\nPAGE msg-inbox\nTITLE x\n')).toBe('MSG-INBOX');
    expect(textPageId('TITLE x\n')).toBe('');
    expect(madePage('FORM-SETUP')).toBe(true);
    expect(madePage('type-free_form')).toBe(true);
    expect(madePage('MSG-INBOX')).toBe(false);
  });
});

describe('Guide E: change a page', () => {
  it('asks once, shows the text, and writes it only after the yes', async () => {
    const r = rig();
    const text = (await source(r.api, 'MSG-INBOX')).replace(/^TITLE .*$/m, 'TITLE Practice title, changed on this box');
    askPagePut(r.ask, r.api, 'MSG-INBOX', text, noop);
    await r.asked();
    expect(r.c.open!.spec.question).toBe('Change it?');
    expect(r.c.open!.lines[0]).toMatch(/^Guide page MSG-INBOX gets the text you edited \(\d+ lines\)\. It is used at once on this box, in place of the built-in one/);
    expect(r.c.open!.lines[1]).toBe('  PAGE MSG-INBOX');
    expect(r.writes()).toEqual([]);
    await r.c.yes(r.c.open!);
    expect(r.writes()).toEqual([{ cmd: 'guide_page_put', text }]);
    expect(r.notes.at(-1)).toBe('page MSG-INBOX: replaced');
    expect(((await r.api.guide_help({ screen: 'MSG-INBOX' })).page as { lines: string[] }).lines).toContain('Practice title, changed on this box');
  });
  it('a text that names another page is refused before the question: the core would write that page', async () => {
    const r = rig();
    const text = (await source(r.api, 'MSG-INBOX')).replace('PAGE MSG-INBOX', 'PAGE MAIN');
    askPagePut(r.ask, r.api, 'MSG-INBOX', text, noop);
    await r.asked();
    expect(r.c.open).toBeNull();
    expect(r.notes.at(-1)).toBe('not changed: the text names page MAIN, not MSG-INBOX: the core would write MAIN. Put the PAGE line back to MSG-INBOX');
    askPagePut(r.ask, r.api, 'MSG-INBOX', 'TITLE no page line\n', noop);
    await r.asked();
    expect(r.notes.at(-1)).toBe('not changed: the text has no PAGE line naming MSG-INBOX');
    expect(r.writes()).toEqual([]);
  });
  it('a form or message-type page is never written', async () => {
    const r = rig();
    askPagePut(r.ask, r.api, 'FORM-SETUP', 'PAGE FORM-SETUP\nTITLE x\n', noop);
    await r.asked();
    expect(r.c.open).toBeNull();
    expect(r.notes.at(-1)).toMatch(/^not changed: FORM-SETUP is made from its form or message type/);
  });
  it('the core refuses a text it can\'t take, in its own words', async () => {
    const r = rig();
    const text = `${await source(r.api, 'MSG-INBOX')}QUACK\n`;
    askPagePut(r.ask, r.api, 'MSG-INBOX', text, noop);
    await r.asked();
    await r.c.yes(r.c.open!);
    expect(r.notes.at(-1)).toMatch(/^not changed: line \d+: unknown word QUACK$/);
  });
  it('in training the question says the change reaches outside training: guide pages are this box\'s own', async () => {
    const r = rig();
    await r.api.training({ on: true });
    askPagePut(r.ask, r.api, 'MSG-INBOX', await source(r.api, 'MSG-INBOX'), noop);
    await r.asked();
    expect(r.c.open!.lines[0]).toBe(t('guide-acts.training'));
  });
});

describe('Guide R: put a page back as built', () => {
  it('a built-in page has nothing to put back: nothing is asked', async () => {
    const r = rig();
    askPageReset(r.ask, r.api, 'MSG-INBOX', noop);
    await r.asked();
    expect(r.c.open).toBeNull();
    expect(r.notes.at(-1)).toBe('nothing to put back: page MSG-INBOX is the built-in one');
  });
  it('a page edited here: one question, then the built-in one is back', async () => {
    const r = rig();
    await r.api.guide_page_put((await source(r.api, 'MAIN')).replace(/^TITLE .*$/m, 'TITLE Edited here'));
    expect((await r.api.guide_page_get('MAIN')).origin).toBe('edited here');
    askPageReset(r.ask, r.api, 'MAIN', noop);
    await r.asked();
    expect(r.c.open!.lines).toEqual(['Guide page MAIN goes back to the built-in text: the one written on this box is dropped. A page with no built-in text is removed.']);
    r.c.no();
    expect((await r.api.guide_page_get('MAIN')).origin).toBe('edited here');
    askPageReset(r.ask, r.api, 'MAIN', noop);
    await r.asked();
    await r.c.yes(r.c.open!);
    expect(r.notes.at(-1)).toBe('page MAIN: put back as built');
    expect((await r.api.guide_page_get('MAIN')).origin).toBe('built in');
  });
});
