// GUIDE (W4) in the App against the stub core: ? and F1 on every screen draw the core's page for
// that screen id (its `lines`, no guide text in gale-web), the message type's page on Compose,
// the seven-step walkthrough, every page by id, see-also links, the next step, and a page edit
// in the Station layer only. jsdom events are untrusted: an edit's question opens and is never
// answered here (acts.test.ts answers it).
import { t as expectedSheetText } from '../../sheet';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { App } from '../../App';
import { StubCore, StubTransport } from '../../core/stub';
import { SCREENS, coreScreenId } from '../../screens';
import type { FrameState } from '../../state/frame';
import { forgetRemembered } from '../msg/MsgList';
import { guideNotServed } from './Guide';
const nextStepText = (title: string, screen: string) => expectedSheetText('guide-next.label') + title
  + expectedSheetText('guide-next.screen', { screen }) + expectedSheetText('guide-next.n') + expectedSheetText('guide-next.goes');


afterEach(() => {
  cleanup();
  forgetRemembered();
});

function setup(initial: Partial<FrameState> = {}, core = new StubCore()) {
  const t = new StubTransport(core, 0);
  render(<App transport={t} initial={{ screen: 'MAIN', ...initial }} />);
  return { core, t };
}
const key = (k: string, extra: Partial<KeyboardEventInit> = {}) => fireEvent.keyDown(window, { key: k, ...extra });
const id = () => screen.getByTestId('screen-id').textContent;
const shown = () => screen.getByTestId('guide-page').getAttribute('data-page');
const text = () => screen.getByTestId('guide-page').textContent ?? '';

describe('? on every screen: the core\'s page for that screen id', () => {
  it('each screen asks guide_help with its own id (first start as FORM-SETUP)', () => {
    for (const s of SCREENS) expect(coreScreenId(s.id)).toBe(s.id);
    expect(coreScreenId('first-run')).toBe('FORM-SETUP');
  });
  it.each([['MSG-INBOX', 'operate'], ['MAIN', 'operate'], ['BBS-SETUP', 'station'], ['TRAINING', 'station']] as const)('%s: ? opens its page', async (sid, layer) => {
    const { core } = setup({ screen: sid, layer });
    await screen.findByTestId(`screen-${sid}`);
    key('?');
    expect(id()).toBe('guide');
    await waitFor(() => expect(shown()).toBe(sid));
    expect(core.calls.filter((c) => c.cmd === 'guide_help').at(-1)).toEqual({ cmd: 'guide_help', screen: sid });
  });
  it('every word of the page is the core\'s: change the page on the core and the screen follows', async () => {
    const core = new StubCore();
    const title = ((await core.handle({ cmd: 'guide_help', screen: 'MSG-INBOX' })).page as { title: string }).title;
    await core.handle({ cmd: 'guide_page_put', text: 'PAGE MSG-INBOX\nTITLE Practice heading QX7\nSCREENS MSG-INBOX\nBEGIN_TEXT\nPractice body ZK4.\nEND\n' });
    setup({ screen: 'MSG-INBOX' }, core);
    key('F1');
    await waitFor(() => expect(text()).toContain('Practice heading QX7'));
    expect(text()).toContain('Practice body ZK4.');
    expect(text()).not.toContain(title);
  });
  it('a screen with no page of its own: the core\'s MAIN page, and the screen says so', async () => {
    // The core has no RX-LOG page (its guide/ folder; DETAILS and SETTINGS have one since UI review Phase 7).
    setup({ screen: 'RX-LOG' });
    key('?');
    await waitFor(() => expect(shown()).toBe('MAIN'));
    expect(screen.getByTestId('guide-not-found').textContent).toBe(expectedSheetText('guide-not-found.screen', { core: 'RX-LOG', page: 'MAIN' }));
  });
  it('Esc goes back to the screen the guide came from', async () => {
    setup({ screen: 'MSG-OUTBOX' });
    key('?');
    await screen.findByTestId('guide-page');
    key('Escape');
    expect(id()).toBe('MSG-OUTBOX');
  });
  it('a core that serves no guide: one line, and nothing else', async () => {
    const core = new StubCore();
    const real = core.handle.bind(core);
    core.handle = (req) => (req.cmd.startsWith('guide_') ? { ok: false, error: 'unknown cmd' } : real(req));
    setup({ screen: 'MSG-INBOX' }, core);
    key('?');
    await waitFor(() => expect(screen.getByTestId('guide-error').textContent).toBe(guideNotServed()));
    expect(screen.queryByTestId('guide-page')).toBeNull();
  });
  it('in training the core puts its TRAINING line at the top of the page', async () => {
    const core = new StubCore();
    core.handle({ cmd: 'training', on: 'Y' });
    setup({ screen: 'MSG-INBOX' }, core);
    key('?');
    await waitFor(() => expect(text().split('\n')[0]).toBe('TRAINING: practice traffic only. Nothing here goes on the air.'));
  });
});

describe('pages per message type and per form', () => {
  it('on Compose, F1 adds the page for the message type being written', async () => {
    const { core } = setup({ screen: 'MSG-COMPOSE' });
    await screen.findByTestId('f-to_station');
    key('F1');
    await waitFor(() => expect(shown()).toBe('MSG-COMPOSE'));
    expect(core.calls.filter((c) => c.cmd === 'guide_help').at(-1)).toEqual({ cmd: 'guide_help', screen: 'MSG-COMPOSE', type: 'GENADMIN_SIMPLE' });
    fireEvent.click(screen.getByTestId('guide-topic-type'));
    await waitFor(() => expect(shown()).toBe('TYPE-GENADMIN_SIMPLE'));
  });
  it('All pages lists every page, form and message type by id; Enter opens one, Esc goes back to the list', async () => {
    setup();
    key('?');
    key('ArrowRight');
    key('ArrowRight');
    await screen.findByTestId('guide-contents');
    await screen.findByTestId('guide-entry-FORM-KEY_OPEN');
    expect(screen.getByTestId('guide-entry-TYPE-FREE_FORM')).toBeTruthy();
    expect(screen.getByTestId('guide-entry-MSG-INBOX')).toBeTruthy();
    key('End');
    key('Enter');
    await waitFor(() => expect(shown()).toBe('TYPE-FREE_FORM'));
    key('Escape');
    expect(id()).toBe('guide');
    expect(screen.getByTestId('guide-contents')).toBeTruthy();
    fireEvent.doubleClick(screen.getByTestId('guide-entry-FORM-SETUP'));
    await waitFor(() => expect(shown()).toBe('FORM-SETUP'));
  });
  it('a see-also page opens on its number', async () => {
    setup();
    key('?');
    await waitFor(() => expect(shown()).toBe('MAIN'));
    expect(screen.getByTestId('guide-see').textContent).toBe(expectedSheetText('guide-see') + ' '
      + ['START', 'TRAINING', 'EMCON'].map((id, index) => expectedSheetText('guide-see.chip', { n: index + 1, id })).join(''));
    key('3');
    await waitFor(() => expect(shown()).toBe('EMCON'));
    key('Escape');
    await waitFor(() => expect(shown()).toBe('MAIN'));
  });
});

describe('the first-start walkthrough and the next step (section 8)', () => {
  it('seven steps, each ticked from what the station holds; Enter opens a step\'s page', async () => {
    setup();
    key('?');
    key('ArrowRight');
    await screen.findByTestId('guide-steps');
    const rows = ['SETUP', 'CARD', 'KEYMASTER', 'CHANNELS', 'SCHEDULE', 'KEYS', 'FIRST'].map((s) => screen.getByTestId(`guide-step-${s}`).textContent);
    expect(rows[0]).toMatch(/^\[x\]1Give the box your call/);
    expect(rows[6]).toMatch(/^\[ \]7Send your first messageMSG-COMPOSE/);
    key('ArrowDown');
    key('Enter');
    await waitFor(() => expect(shown()).toBe('FORM-CARD_SAVE'));
  });
  it('every topic leads with the next step, and n goes there: a step with no screen here opens its page', async () => {
    setup({ screen: 'MSG-INBOX' });
    key('?');
    await waitFor(() => expect(screen.getByTestId('guide-next').textContent).toBe(nextStepText('Show your card to your keymaster', 'FORM-CARD_SAVE')));
    key('n');
    await waitFor(() => expect(shown()).toBe('FORM-CARD_SAVE'));
  });
  it('when the next step is the first message, n opens New message', async () => {
    const core = new StubCore();
    const real = core.handle.bind(core);
    core.handle = (req) => {
      const r = real(req);
      if (req.cmd === 'guide_start') Object.assign(r, { next: 'FIRST', next_title: 'Send your first message', next_screen: 'MSG-COMPOSE' });
      return r;
    };
    setup({ screen: 'MSG-INBOX' }, core);
    key('?');
    await waitFor(() => expect(screen.getByTestId('guide-next').textContent).toBe(nextStepText('Send your first message', 'MSG-COMPOSE')));
    key('n');
    expect(id()).toBe('MSG-COMPOSE');
  });
  it('from first start, F1 opens the walkthrough at SETUP, from the built-in pages', async () => {
    const core = new StubCore();
    core.setupNeeded = true;
    render(<App transport={new StubTransport(core, 0)} />);
    await screen.findByTestId('screen-first-run');
    key('F1');
    expect(id()).toBe('guide');
    await screen.findByTestId('guide-step-SETUP');
    expect(screen.getByTestId('guide-step-SETUP').textContent).toMatch(/^\[ \]/);
    expect(screen.getByTestId('guide-next').textContent).toBe(nextStepText('Give the box your call', 'FORM-SETUP'));
    fireEvent.click(screen.getByTestId('guide-topic-screen'));
    await waitFor(() => expect(shown()).toBe('FORM-SETUP'));
    expect(screen.queryByTestId('action-E')).toBeNull();
    key('Escape');
    expect(id()).toBe('first-run');
  });
});

describe('editing a page: the Station layer only, behind a question', () => {
  it('Operate has no edit key', async () => {
    setup({ screen: 'MSG-INBOX' });
    key('?');
    await waitFor(() => expect(shown()).toBe('MSG-INBOX'));
    expect(screen.queryByTestId('action-E')).toBeNull();
    expect(screen.queryByTestId('action-R')).toBeNull();
    key('E');
    expect(screen.queryByTestId('guide-editor')).toBeNull();
  });
  it('Station: E opens the page\'s text; Ctrl+Enter asks, and nothing is written before the yes', async () => {
    const { core } = setup({ screen: 'BBS-SETUP', layer: 'station' });
    key('?');
    await waitFor(() => expect(shown()).toBe('BBS-SETUP'));
    key('E');
    const box = await screen.findByTestId('guide-editor-text') as HTMLTextAreaElement;
    expect(box.value).toMatch(/^PAGE BBS-SETUP\nTITLE /);
    fireEvent.change(box, { target: { value: box.value.replace(/^TITLE .*$/m, 'TITLE Edited practice title') } });
    fireEvent.keyDown(box, { key: 'Enter', ctrlKey: true });
    const q = await screen.findByTestId('confirm');
    expect(q.textContent).toMatch(/Change guide page BBS-SETUP/);
    expect(q.textContent).toMatch(/Change it\?/);
    fireEvent.keyDown(q, { key: 'y' }); // untrusted: nothing
    expect(core.calls.filter((c) => c.cmd === 'guide_page_put')).toEqual([]);
  });
  it('a form page is made from its form: no edit key there', async () => {
    setup({ layer: 'station' });
    key('?');
    key('ArrowRight');
    key('ArrowRight');
    await screen.findByTestId('guide-entry-FORM-SETUP');
    fireEvent.doubleClick(screen.getByTestId('guide-entry-FORM-SETUP'));
    await waitFor(() => expect(shown()).toBe('FORM-SETUP'));
    expect(screen.queryByTestId('action-E')).toBeNull();
  });
});
