import { cleanup, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { FrameContext, type FrameCtx } from '../state/context';
import { frameReducer, initialFrame } from '../state/frame';
import { HelpLine } from './parts';

// Task 1.3 step 1 (ui-review PLAN.md, E6): a result's detail is the core's text, shown as the help line's hover.
describe('the help line', () => {
  afterEach(() => cleanup());
  const draw = (state: FrameCtx['state']) => render(
    <FrameContext.Provider value={{ state } as FrameCtx}><HelpLine /></FrameContext.Provider>,
  );

  it('a note with a detail: the words, and the detail as the hover, marked core text', () => {
    draw(frameReducer(initialFrame, { type: 'note', text: 'Queued', detail: 'the core says so' }));
    const l = screen.getByTestId('help-line');
    expect(l.textContent).toBe('Queued');
    expect(l.getAttribute('title')).toBe('the core says so');
    expect(l.getAttribute('data-detail-id')).toBe('core');
  });

  it('a note with no detail: no hover', () => {
    draw(frameReducer(initialFrame, { type: 'note', text: 'Queued' }));
    const l = screen.getByTestId('help-line');
    expect(l.hasAttribute('title')).toBe(false);
    expect(l.hasAttribute('data-detail-id')).toBe(false);
  });
});
