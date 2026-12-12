// GUIDE's Ask topic (#167) in the App against the stub core: the question goes with the snapshot of the
// screen GUIDE was opened from; the topic shows waiting, the answer's lines, or the sheet's words for
// not-reachable and refused; an answer's highlights are outlined on that screen when Esc goes back to
// it, and Esc there clears them.
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { App } from '../../App';
import { StubCore, StubTransport } from '../../core/stub';
import { clearMarks } from '../../frame/help-marks';
import { forgetScreen } from '../../frame/screen-snapshot';
import { t } from '../../sheet';
import { choicesOf } from './Guide';
import type { FrameState } from '../../state/frame';
import { forgetRemembered } from '../msg/MsgList';

beforeEach(() => {
  vi.spyOn(Element.prototype, 'getBoundingClientRect').mockReturnValue({ x: 10, y: 20, top: 20, left: 10, right: 110, bottom: 60, width: 100, height: 40, toJSON: () => ({}) } as DOMRect);
});
afterEach(() => {
  cleanup();
  clearMarks();
  forgetScreen();
  forgetRemembered();
  vi.restoreAllMocks();
});

function setup(initial: Partial<FrameState> = {}, core = new StubCore()) {
  const transport = new StubTransport(core, 0);
  render(<App transport={transport} initial={{ screen: 'MAIN', ...initial }} />);
  return { core, transport };
}
const key = (k: string) => fireEvent.keyDown(window, { key: k });
const id = () => screen.getByTestId('screen-id').textContent;

/** Open GUIDE from the screen shown, go to the Ask topic and send `q`. */
async function ask(q: string) {
  await screen.findByTestId('main-title');
  key('?');
  await screen.findByTestId('screen-guide');
  fireEvent.click(screen.getByTestId('guide-topic-ask'));
  const input = await screen.findByTestId('guide-ask-input');
  await waitFor(() => expect(document.activeElement).toBe(input));
  fireEvent.change(input, { target: { value: q } });
  fireEvent.keyDown(input, { key: 'Enter' });
}

describe('the Ask topic', () => {
  it('is the last topic, worded by the sheet, with the prompt and nothing asked yet', async () => {
    setup();
    await screen.findByTestId('main-title');
    key('?');
    await screen.findByTestId('screen-guide');
    const tab = screen.getByTestId('guide-topic-ask');
    expect(tab.textContent).toBe(t('guide-ask.topic'));
    expect(screen.getByTestId('guide-topic-contents').nextElementSibling).toBe(tab);
    fireEvent.click(tab);
    expect(screen.getByTestId('guide-ask-prompt').textContent).toBe(t('guide-ask.prompt'));
    expect(screen.queryByTestId('guide-ask-waiting')).toBeNull();
    expect(screen.queryByTestId('guide-reading')).toBeNull();
  });
  it('Right reaches it by keyboard from the contents topic', async () => {
    setup();
    await screen.findByTestId('main-title');
    key('?');
    await screen.findByTestId('screen-guide');
    for (let i = 0; i < 3; i++) key('ArrowRight');
    expect(screen.getByTestId('guide-topic-ask').getAttribute('aria-selected')).toBe('true');
  });
  it('sends the question with the snapshot of the screen it was opened from, shows waiting, then the answer\'s lines', async () => {
    const { core, transport } = setup();
    let release!: () => void;
    const held = new Promise<void>((r) => { release = r; });
    const request = transport.request.bind(transport);
    transport.request = async (req, timeout) => {
      if (req.cmd === 'help_ask') await held;
      return request(req, timeout);
    };
    await ask('Where do I start?');
    await screen.findByTestId('guide-ask-waiting');
    expect(screen.getByTestId('guide-ask-waiting').textContent).toBe(t('guide-ask.waiting'));
    release();
    const answer = await screen.findByTestId('guide-ask-answer');
    expect(answer.textContent).toContain('Practice answer for MAIN.');
    expect(screen.queryByTestId('guide-ask-waiting')).toBeNull();
    const sent = core.calls.filter((c) => c.cmd === 'help_ask');
    expect(sent).toHaveLength(1);
    expect(sent[0].question).toBe('Where do I start?');
    const snap = JSON.parse(String(sent[0].screen)) as { id: string; lines: string[]; elements: { testid: string; text: string }[] };
    expect(snap.id).toBe('MAIN');
    expect(snap.elements.map((e) => e.testid)).toContain('main-title');
    // Not GUIDE's own, and no text from an excluded family.
    expect(snap.elements.some((e) => e.testid.startsWith('guide-'))).toBe(false);
    expect(snap.elements.some((e) => e.testid.startsWith('main-call') && e.text !== '')).toBe(false);
    expect(screen.getByTestId('guide-ask-marks').textContent).toBe(t('guide-ask.marks', { n: 1 }));
  });
  it('an empty question sends nothing', async () => {
    const { core } = setup();
    await ask('   ');
    expect(core.calls.some((c) => c.cmd === 'help_ask')).toBe(false);
  });
  it.each([['not-reachable', 'guide-ask-not-reachable'], ['refused', 'guide-ask-refused']] as const)('%s shows the sheet line and no answer lines', async (status, tid) => {
    const core = new StubCore();
    core.helpStatus = status;
    setup({}, core);
    await ask('Anyone there?');
    const line = await screen.findByTestId(tid);
    expect(line.textContent).toBe(t(`guide-ask.${status}`));
    expect(screen.queryByTestId('guide-ask-answer')).toBeNull();
    expect(screen.queryByTestId('guide-ask-marks')).toBeNull();
  });
  it('a core that has no help_ask says the guide is not served; a core error is shown as it is', async () => {
    const core = new StubCore();
    const handle = core.handle.bind(core);
    core.handle = (req) => (req.cmd === 'help_ask' ? { ok: false, error: 'no help-unit set' } : handle(req));
    setup({}, core);
    await ask('Anything?');
    const err = await screen.findByTestId('guide-ask-error');
    expect(err.textContent).toBe(t('guide.failure', { why: 'no help-unit set' }));
  });
});

describe('the outlines an answer asks for', () => {
  it('Esc from GUIDE returns to the screen with the named element outlined and numbered; Esc clears it', async () => {
    setup();
    await ask('What is this screen?');
    await screen.findByTestId('guide-ask-answer');
    // The box lost focus when Enter sent the question, so this Esc is GUIDE's own.
    key('Escape');
    await waitFor(() => expect(id()).toBe('MAIN'));
    const outline = await screen.findByTestId('help-outline-1');
    expect(outline.getAttribute('data-target')).toBe('main-title');
    expect(screen.getByTestId('help-step-1').textContent).toBe('1');
    key('Escape');
    await waitFor(() => expect(screen.queryByTestId('help-marks')).toBeNull());
    // Still on MAIN: the first Esc only cleared the outlines.
    expect(id()).toBe('MAIN');
  });
  it('a question that is not answered leaves nothing outlined', async () => {
    const core = new StubCore();
    core.helpStatus = 'not-reachable';
    setup({}, core);
    await ask('Anyone there?');
    await screen.findByTestId('guide-ask-not-reachable');
    key('Escape');
    await waitFor(() => expect(id()).toBe('MAIN'));
    expect(screen.queryByTestId('help-marks')).toBeNull();
  });
  it('a highlight the screen does not show is skipped and logged', async () => {
    const core = new StubCore();
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => undefined);
    const handle = core.handle.bind(core);
    core.handle = (req) => {
      const r = handle(req);
      return req.cmd === 'help_ask' ? { ...r, highlights: [{ testid: 'not-on-this-screen', step: 1 }, { testid: 'main-title', step: 2 }] } : r;
    };
    setup({}, core);
    await ask('Where?');
    await screen.findByTestId('guide-ask-answer');
    key('Escape');
    await screen.findByTestId('help-outline-2');
    expect(screen.queryByTestId('help-outline-1')).toBeNull();
    expect(warn.mock.calls.some((c) => String(c[0]).includes('not-on-this-screen'))).toBe(true);
  });
  it('a new question clears the outlines of the old answer', async () => {
    setup();
    await ask('First?');
    await screen.findByTestId('guide-ask-answer');
    key('Escape');
    await screen.findByTestId('help-outline-1');
    key('?');
    await screen.findByTestId('screen-guide');
    fireEvent.click(screen.getByTestId('guide-topic-ask'));
    fireEvent.change(await screen.findByTestId('guide-ask-input'), { target: { value: 'Second?' } });
    fireEvent.keyDown(screen.getByTestId('guide-ask-input'), { key: 'Enter' });
    await screen.findByTestId('guide-ask-answer');
    expect(screen.queryByTestId('help-marks')).toBeNull();
  });
});

describe('the conversation (#167 follow-ups and choices)', () => {
  const sent = (core: StubCore) => core.calls.filter((c) => c.cmd === 'help_ask') as unknown as { question: string; thread?: string; choice?: number }[];
  const turns = () => screen.getAllByTestId('guide-ask-turn');

  it('keeps the thread: the next question goes with it, and the turns show in order, newest last', async () => {
    const { core } = setup();
    await ask('First?');
    await waitFor(() => expect(screen.getByTestId('guide-ask-answer')).toBeTruthy());
    key('Enter');
    const input = screen.getByTestId('guide-ask-input');
    await waitFor(() => expect(document.activeElement).toBe(input));
    fireEvent.change(input, { target: { value: 'Second?' } });
    fireEvent.keyDown(input, { key: 'Enter' });
    await waitFor(() => expect(screen.getAllByTestId('guide-ask-answer')).toHaveLength(2));
    const calls = sent(core);
    expect(calls[0].thread).toBeUndefined();
    expect(calls[1].thread).toMatch(/^practice-thread-/);
    expect(calls[1].choice).toBeUndefined();
    expect(turns().map((x) => x.querySelector('[data-testid="guide-ask-question"]')?.textContent)).toEqual([`${t('guide-ask.you')} First?`, `${t('guide-ask.you')} Second?`]);
    expect((input as HTMLInputElement).value).toBe('');
  });
  it('each turn is the question line, then "Help:" and the answer in its own part; a rule sits between turns (#167 layout)', async () => {
    setup();
    await ask('First?');
    await waitFor(() => expect(screen.getByTestId('guide-ask-answer')).toBeTruthy());
    key('Enter');
    const input = screen.getByTestId('guide-ask-input');
    await waitFor(() => expect(document.activeElement).toBe(input));
    fireEvent.change(input, { target: { value: 'Second?' } });
    fireEvent.keyDown(input, { key: 'Enter' });
    await waitFor(() => expect(screen.getAllByTestId('guide-ask-answer')).toHaveLength(2));
    expect(t('guide-ask.help')).toBe('Help:');
    for (const [i, turn] of turns().entries()) {
      const q = turn.querySelector('[data-testid="guide-ask-question"]') as HTMLElement;
      const a = turn.querySelector('[data-testid="guide-ask-turn-a"]') as HTMLElement;
      expect(q.querySelector('[data-testid="guide-ask-you"]')?.textContent).toBe(t('guide-ask.you'));
      expect(q.textContent).toBe(`${t('guide-ask.you')} ${i === 0 ? 'First?' : 'Second?'}`);
      expect(a.querySelector('[data-testid="guide-ask-help"]')?.textContent).toBe('Help:');
      expect(a.querySelector('[data-testid="guide-ask-answer"]')).toBeTruthy();
      // The question is before the answer, and apart from it.
      expect(q.contains(a)).toBe(false);
      expect(q.compareDocumentPosition(a) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
      expect(a.firstElementChild?.getAttribute('data-testid')).toBe('guide-ask-help');
    }
    // The look is in the CSS: accent and bold question, indented answer, a rule in the border colour between turns.
    const css = readFileSync(join(__dirname, '..', '..', 'frame', 'frame.module.css'), 'utf8');
    const rule = (sel: string) => (css.match(new RegExp(`${sel.replace(/[.+()]/g, '\\$&')}\\s*\\{([^}]*)\\}`)) ?? [])[1] ?? '';
    expect(rule('.askQuestion')).toMatch(/color:\s*var\(--bright\)/);
    expect(rule('.askQuestion')).toMatch(/font-weight:\s*700/);
    expect(rule('.askAnswer > :not(.askHelp)')).toMatch(/padding-left:\s*2ch/);
    expect(rule('.askTurn + .askTurn')).toMatch(/border-top:\s*1px solid var\(--line\)/);
  });

  it('Enter outside the box puts focus back in it', async () => {
    setup();
    await ask('First?');
    await screen.findByTestId('guide-ask-answer');
    const input = screen.getByTestId('guide-ask-input');
    expect(document.activeElement).not.toBe(input);
    key('Enter');
    await waitFor(() => expect(document.activeElement).toBe(input));
  });
  it('an unclear question shows numbered choices; a key sends that choice with the thread', async () => {
    const { core } = setup();
    await ask('how do I change modes');
    await screen.findByTestId('guide-ask-choices');
    expect([1, 2, 3].map((n) => screen.getByTestId(`guide-ask-choice-${n}`).textContent)).toEqual(['1  The radio mode', '2  The message mode', '3  The station mode']);
    key('2');
    await waitFor(() => expect(screen.getAllByTestId('guide-ask-answer')).toHaveLength(2));
    const second = sent(core)[1];
    expect(second).toMatchObject({ question: 'The message mode', choice: 2, thread: expect.stringMatching(/^practice-thread-/) });
    expect(screen.getAllByTestId('guide-ask-answer')[1].textContent).toContain('The message mode');
    // The answer after a choice has no choices of its own: the numbers are gone.
    expect(screen.queryByTestId('guide-ask-choices')).toBeNull();
    // And its highlight is the one that Esc shows on the screen.
    key('Escape');
    await screen.findByTestId('help-outline-1');
  });
  it('1 to 9 pick from an empty box too, but are typing in a box that has text', async () => {
    const { core } = setup();
    await ask('change mode');
    await screen.findByTestId('guide-ask-choices');
    const input = screen.getByTestId('guide-ask-input');
    key('Enter');
    await waitFor(() => expect(document.activeElement).toBe(input));
    fireEvent.change(input, { target: { value: 'x' } });
    const typing = fireEvent.keyDown(input, { key: '1' });
    expect(typing).toBe(true);
    expect(sent(core)).toHaveLength(1);
    fireEvent.change(input, { target: { value: '' } });
    fireEvent.keyDown(input, { key: '3' });
    await waitFor(() => expect(sent(core)).toHaveLength(2));
    expect(sent(core)[1]).toMatchObject({ question: 'The station mode', choice: 3 });
  });
  it('a number with no such choice does nothing', async () => {
    const { core } = setup();
    await ask('change mode');
    await screen.findByTestId('guide-ask-choices');
    key('7');
    expect(sent(core)).toHaveLength(1);
  });
  it('N starts a new conversation: the turns clear and the next question has no thread', async () => {
    const { core } = setup();
    await ask('change mode');
    await screen.findByTestId('guide-ask-choices');
    key('N');
    await waitFor(() => expect(screen.queryByTestId('guide-ask-turns')).toBeNull());
    expect(screen.queryByTestId('guide-ask-choices')).toBeNull();
    const input = screen.getByTestId('guide-ask-input');
    await waitFor(() => expect(document.activeElement).toBe(input));
    fireEvent.change(input, { target: { value: 'Again?' } });
    fireEvent.keyDown(input, { key: 'Enter' });
    await screen.findByTestId('guide-ask-answer');
    expect(sent(core)[1].thread).toBeUndefined();
    expect(turns()).toHaveLength(1);
  });
  it('an answer without a thread keeps the one held; a reply that comes after N is dropped', async () => {
    const core = new StubCore();
    const handle = core.handle.bind(core);
    let held: (() => void) | null = null;
    core.handle = (req) => {
      if (req.cmd !== 'help_ask' || req.question !== 'Slow?') return handle(req);
      return new Promise((resolve) => { held = () => resolve(handle(req)); }) as never;
    };
    setup({}, core);
    await ask('Slow?');
    await screen.findByTestId('guide-ask-waiting');
    key('N');
    await waitFor(() => expect(screen.queryByTestId('guide-ask-turns')).toBeNull());
    held!();
    await new Promise((r) => setTimeout(r, 30));
    expect(screen.queryByTestId('guide-ask-turns')).toBeNull();
  });
});

describe('choicesOf', () => {
  const ok = (choices: unknown) => ({ ok: true, status: 'answered', choices });
  it('keeps 1 to 9 choices in order from 1, with labels of at most 120 characters', () => {
    expect(choicesOf(ok([{ n: 1, label: 'a' }, { n: 2, label: 'b' }]))).toEqual([{ n: 1, label: 'a' }, { n: 2, label: 'b' }]);
    const ten = Array.from({ length: 10 }, (_, i) => ({ n: i + 1, label: `c${i}` }));
    expect(choicesOf(ok(ten))).toHaveLength(9);
  });
  it('ignores the first item that breaks the rules and all after it', () => {
    expect(choicesOf(ok([{ n: 1, label: 'a' }, { n: 3, label: 'c' }, { n: 2, label: 'b' }]))).toEqual([{ n: 1, label: 'a' }]);
    expect(choicesOf(ok([{ n: 2, label: 'b' }]))).toEqual([]);
    expect(choicesOf(ok([{ n: 1, label: 'a'.repeat(121) }]))).toEqual([]);
    expect(choicesOf(ok([{ n: 1, label: 'a'.repeat(120) }]))).toHaveLength(1);
    expect(choicesOf(ok([{ n: 1, label: '' }]))).toEqual([]);
    expect(choicesOf(ok([{ n: '1', label: 'a' }]))).toEqual([]);
    expect(choicesOf(ok('nope'))).toEqual([]);
  });
  it('gives none for a turn that is waiting, refused or an error', () => {
    expect(choicesOf('waiting')).toEqual([]);
    expect(choicesOf({ ok: true, status: 'refused', choices: [{ n: 1, label: 'a' }] })).toEqual([]);
    expect(choicesOf({ ok: false, choices: [{ n: 1, label: 'a' }] })).toEqual([]);
  });
});
