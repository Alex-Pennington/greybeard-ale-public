// The stub core's help_ask (#167): the real core's shapes, a fixed answer that names one real element
// of the screen it was asked from, and a way for a test to make the runner not reachable or refuse.
import { describe, expect, it } from 'vitest';
import { StubCore } from './stub';

const screen = (elements: { testid: string; text: string }[]) => JSON.stringify({ id: 'MAIN', lines: ['a'], elements });

describe('stub help_ask', () => {
  it('answers with lines and one highlight: the screen\'s title element when it has one, else its first', async () => {
    const core = new StubCore();
    const r = await core.handle({ cmd: 'help_ask', question: 'What is this?', screen: screen([{ testid: 'x-hint', text: '' }, { testid: 'main-title', text: 'Station' }]) });
    expect(r).toMatchObject({ ok: true, version: '1', status: 'answered', highlights: [{ testid: 'main-title', step: 1 }] });
    expect((r.lines as string[]).length).toBeGreaterThan(0);
    expect(typeof r.question_id).toBe('string');
    const first = await core.handle({ cmd: 'help_ask', question: 'Again?', screen: screen([{ testid: 'x-hint', text: '' }]) });
    expect(first.highlights).toEqual([{ testid: 'x-hint', step: 1 }]);
  });
  it('a screen with no elements has nothing to highlight', async () => {
    const r = await new StubCore().handle({ cmd: 'help_ask', question: 'What?', screen: screen([]) });
    expect(r.status).toBe('answered');
    expect(r.highlights).toBeUndefined();
  });
  it.each(['not-reachable', 'refused'] as const)('%s comes with no lines and no highlights', async (status) => {
    const core = new StubCore();
    core.helpStatus = status;
    const r = await core.handle({ cmd: 'help_ask', question: 'Anyone?', screen: screen([{ testid: 'main-title', text: '' }]) });
    expect(r).toMatchObject({ ok: true, status, lines: [] });
    expect(r.highlights).toBeUndefined();
  });
  it('a call with no question, or a screen that is not the snapshot, is ok false', async () => {
    const core = new StubCore();
    expect((await core.handle({ cmd: 'help_ask', question: ' ', screen: screen([]) })).ok).toBe(false);
    expect((await core.handle({ cmd: 'help_ask', question: 'Q', screen: 'not json' })).ok).toBe(false);
    expect((await core.handle({ cmd: 'help_ask', question: 'Q', screen: '{"id":"MAIN"}' })).ok).toBe(false);
  });
  it('training does not move it to the practice station', async () => {
    const core = new StubCore();
    await core.handle({ cmd: 'training', on: 'Y' });
    const r = await core.handle({ cmd: 'help_ask', question: 'Q', screen: screen([{ testid: 'main-title', text: '' }]) });
    expect(r.status).toBe('answered');
  });
  it('every answered reply carries a thread; a thread sent back is kept, an unknown one starts a new one', async () => {
    const core = new StubCore();
    const el = screen([{ testid: 'main-title', text: '' }]);
    const a = await core.handle({ cmd: 'help_ask', question: 'One?', screen: el });
    expect(a.thread).toMatch(/^practice-thread-/);
    expect((await core.handle({ cmd: 'help_ask', question: 'Two?', screen: el, thread: a.thread })).thread).toBe(a.thread);
    expect((await core.handle({ cmd: 'help_ask', question: 'Three?', screen: el, thread: 'gone' })).thread).not.toBe('gone');
  });
  it('a question with "mode" gets three choices; a choice with its thread gets an answer that echoes the label and names a real element', async () => {
    const core = new StubCore();
    const el = screen([{ testid: 'main-title', text: '' }]);
    const a = await core.handle({ cmd: 'help_ask', question: 'how do I change modes', screen: el });
    expect(a.choices).toHaveLength(3);
    expect((a.choices as { n: number }[]).map((c) => c.n)).toEqual([1, 2, 3]);
    const label = (a.choices as { label: string }[])[1].label;
    const b = await core.handle({ cmd: 'help_ask', question: label, choice: 2, thread: a.thread, screen: el });
    expect(b).toMatchObject({ ok: true, status: 'answered', thread: a.thread, highlights: [{ testid: 'main-title', step: 1 }] });
    expect((b.lines as string[]).join(' ')).toContain(label);
    expect(b.choices).toBeUndefined();
  });
  it('a choice needs its thread and a number from 1 to 9', async () => {
    const core = new StubCore();
    const el = screen([]);
    expect((await core.handle({ cmd: 'help_ask', question: 'x', choice: 1, screen: el })).ok).toBe(false);
    expect((await core.handle({ cmd: 'help_ask', question: 'x', choice: 10, thread: 't', screen: el })).ok).toBe(false);
  });
});
