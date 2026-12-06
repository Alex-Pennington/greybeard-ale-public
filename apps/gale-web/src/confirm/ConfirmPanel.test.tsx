// The panel re-arms on every new question (review M12). jsdom keys are untrusted, so this
// test hands the panel a judge that treats them as trusted: what is tested is the arm time.
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ConfirmPanel, Question } from './ConfirmPanel';
import { judgeKey, type KeyLike } from './protected';
import type { OpenConfirm } from './controller';

afterEach(cleanup);

const trustedJudge = (ev: KeyLike, openedAt: number) => judgeKey({ ...ev, key: ev.key, isTrusted: true, timeStamp: performance.now() }, openedAt);
const q = (seq: number, title: string): OpenConfirm => ({ seq, lines: [], modem: null, training: false, prepareIds: [], written: [], writeText: '', preparedAt: 0, conn: 0, spec: { title, lines: [], question: '?', act: async () => ({ text: '' }) } });

describe('ConfirmPanel', () => {
  it('re-arms the 300 ms window when question 2 replaces question 1 (G16)', async () => {
    const onAnswer = vi.fn();
    const { rerender } = render(<Question confirm={q(1, 'one')} onAnswer={onAnswer} judge={trustedJudge} />);
    await act(() => new Promise((r) => setTimeout(r, 350)));
    rerender(<Question confirm={q(2, 'two')} onAnswer={onAnswer} judge={trustedJudge} />);
    fireEvent.keyDown(screen.getByTestId('confirm'), { key: 'y' });
    expect(onAnswer).not.toHaveBeenCalled();
    expect(screen.getByTestId('confirm-flash').textContent).toMatch(/before the question/);
    await act(() => new Promise((r) => setTimeout(r, 350)));
    fireEvent.keyDown(screen.getByTestId('confirm'), { key: 'y' });
    expect(onAnswer).toHaveBeenCalledWith('yes');
  });

  it('a y armed for the same question answers yes, and focus is on the panel', async () => {
    const onAnswer = vi.fn();
    render(<ConfirmPanel confirm={q(3, 'three')} onAnswer={onAnswer} judge={trustedJudge} />);
    expect(document.activeElement).toBe(screen.getByTestId('confirm'));
    await act(() => new Promise((r) => setTimeout(r, 350)));
    fireEvent.keyDown(screen.getByTestId('confirm'), { key: 'y' });
    expect(onAnswer).toHaveBeenCalledWith('yes');
  });

  it('takes focus back when it loses it (M15)', async () => {
    render(<ConfirmPanel confirm={q(4, 'four')} onAnswer={vi.fn()} />);
    (document.activeElement as HTMLElement).blur();
    await act(() => new Promise((r) => setTimeout(r, 10)));
    expect(document.activeElement).toBe(screen.getByTestId('confirm'));
  });
});

describe('Question: one panel per question (G16, G17)', () => {
  it("question 1's press-y flash never shows on question 2", () => {
    const { rerender } = render(<Question confirm={q(10, 'one')} onAnswer={vi.fn()} />);
    fireEvent.mouseDown(screen.getByTestId('confirm-yes'));
    expect(screen.getByTestId('confirm-flash').textContent).toMatch(/press y/);
    rerender(<Question confirm={q(11, 'two')} onAnswer={vi.fn()} />);
    expect(screen.getByTestId('confirm').textContent).toContain('two');
    expect(screen.getByTestId('confirm-flash').textContent).toBe('');
  });
  it('question 2 is a new panel, focused', () => {
    const { rerender } = render(<Question confirm={q(12, 'one')} onAnswer={vi.fn()} />);
    const first = screen.getByTestId('confirm');
    rerender(<Question confirm={q(13, 'two')} onAnswer={vi.fn()} />);
    expect(screen.getByTestId('confirm')).not.toBe(first);
    expect(document.activeElement).toBe(screen.getByTestId('confirm'));
  });
});
