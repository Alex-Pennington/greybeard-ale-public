// GUIDE's answer outlines (#167): in step order, numbered, only on the screen asked from, an unknown
// id skipped and logged, and cleared by clearMarks (Esc, App.tsx).
import { act, cleanup, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { HelpMarks, clearMarks, marksOf, marksWaiting, setMarks } from './help-marks';

beforeEach(() => {
  vi.spyOn(Element.prototype, 'getBoundingClientRect').mockReturnValue({ x: 10, y: 20, top: 20, left: 10, right: 110, bottom: 60, width: 100, height: 40, toJSON: () => ({}) } as DOMRect);
});
afterEach(() => {
  cleanup();
  clearMarks();
  vi.restoreAllMocks();
});

function page() {
  return render(
    <div>
      <h1 data-testid="main-title">Station</h1>
      <p data-testid="main-hint-operate">Hint</p>
      <HelpMarks screen="MAIN" />
    </div>,
  );
}

describe('marksOf', () => {
  it('takes the step as given, else the list position, and orders by step', () => {
    expect(marksOf([{ testid: 'c', step: 3 }, { testid: 'b', step: 2 }, { testid: 'a' }])).toEqual([{ testid: 'b', step: 2 }, { testid: 'c', step: 3 }, { testid: 'a', step: 3 }].sort((x, y) => x.step - y.step));
    expect(marksOf([{ testid: 'x' }, { testid: 'y' }])).toEqual([{ testid: 'x', step: 1 }, { testid: 'y', step: 2 }]);
  });
  it('ignores what is not a highlight, and a step that is not a whole number from 1', () => {
    expect(marksOf(undefined)).toEqual([]);
    expect(marksOf([{ testid: '' }, null, { step: 1 }, { testid: 'a', step: 0 }, { testid: 'b', step: 1.5 }])).toEqual([{ testid: 'a', step: 4 }, { testid: 'b', step: 5 }]);
  });
});

describe('HelpMarks', () => {
  it('draws nothing until marks are set for this screen', () => {
    page();
    expect(screen.queryByTestId('help-marks')).toBeNull();
    act(() => setMarks('MSG-INBOX', [{ testid: 'main-title', step: 1 }]));
    expect(screen.queryByTestId('help-marks')).toBeNull();
    // Marks for another screen than the one shown end at once.
    expect(marksWaiting('MAIN')).toBe(false);
    expect(marksWaiting('MSG-INBOX')).toBe(false);
  });
  it('outlines each named element with its step number, in step order, on the element\'s own box', () => {
    page();
    act(() => setMarks('MAIN', [{ testid: 'main-hint-operate', step: 2 }, { testid: 'main-title', step: 1 }]));
    const first = screen.getByTestId('help-outline-1');
    expect(first.getAttribute('data-target')).toBe('main-title');
    expect(screen.getByTestId('help-step-1').textContent).toBe('1');
    expect(screen.getByTestId('help-outline-2').getAttribute('data-target')).toBe('main-hint-operate');
    expect(screen.getByTestId('help-step-2').textContent).toBe('2');
    expect(first.style.top).toBe('17px');
    expect(first.style.width).toBe('106px');
    const order = Array.from(screen.getByTestId('help-marks').children).map((c) => c.getAttribute('data-target'));
    expect(order).toEqual(['main-title', 'main-hint-operate']);
  });
  it('skips an id the screen does not show, and logs it', () => {
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => undefined);
    page();
    act(() => setMarks('MAIN', [{ testid: 'no-such-element', step: 1 }, { testid: 'main-title', step: 2 }]));
    expect(screen.queryByTestId('help-outline-1')).toBeNull();
    expect(screen.getByTestId('help-outline-2').getAttribute('data-target')).toBe('main-title');
    expect(warn).toHaveBeenCalledTimes(1);
    expect(String(warn.mock.calls[0][0])).toContain('no-such-element');
  });
  it('clearMarks removes them, and says whether there were any', () => {
    page();
    act(() => setMarks('MAIN', [{ testid: 'main-title', step: 1 }]));
    expect(screen.getByTestId('help-outline-1')).toBeTruthy();
    let had = false;
    act(() => { had = clearMarks(); });
    expect(had).toBe(true);
    expect(screen.queryByTestId('help-marks')).toBeNull();
    expect(clearMarks()).toBe(false);
  });
  it('setting no marks clears', () => {
    page();
    act(() => setMarks('MAIN', [{ testid: 'main-title', step: 1 }]));
    act(() => setMarks('MAIN', []));
    expect(screen.queryByTestId('help-marks')).toBeNull();
  });
});
