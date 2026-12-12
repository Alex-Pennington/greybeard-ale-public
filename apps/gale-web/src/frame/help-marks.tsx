// The outlines GUIDE's answer asks for (#167, docs/design.md of greybeard-guide-agent, point 6): each
// element the answer names gets an outline with its step number, in step order, on the screen
// GUIDE was opened from. Esc clears them (App.tsx: clearMarks). An id the screen does not show is
// skipped and logged to the console. The outline is drawn over the page, on the element's own box,
// so it moves with the element and changes nothing in the screen under it.

import { useEffect, useState, useSyncExternalStore } from 'react';
import css from './frame.module.css';

export interface Mark {
  testid: string;
  step: number;
}

/** The marks to draw on the highlights of an answer: the step as given, else the list position; in step order. */
export function marksOf(highlights: unknown): Mark[] {
  if (!Array.isArray(highlights)) return [];
  const marks: Mark[] = [];
  highlights.forEach((h, i) => {
    const o = (h ?? {}) as Record<string, unknown>;
    const testid = typeof o.testid === 'string' ? o.testid : '';
    if (!testid) return;
    const step = typeof o.step === 'number' && Number.isInteger(o.step) && o.step >= 1 ? o.step : i + 1;
    marks.push({ testid, step });
  });
  return marks.sort((a, b) => a.step - b.step);
}

interface Held {
  screen: string;
  marks: Mark[];
}

let held: Held | null = null;
const listeners = new Set<() => void>();
const emit = () => listeners.forEach((l) => l());

/** Show these marks on `screen` (a gale-web screen id) once GUIDE returns to it. No marks clears. */
export function setMarks(screen: string, marks: Mark[]): void {
  held = marks.length ? { screen, marks: [...marks].sort((a, b) => a.step - b.step) } : null;
  emit();
}

/** Clear the marks. True when there were some showing. */
export function clearMarks(): boolean {
  const had = held !== null;
  held = null;
  if (had) emit();
  return had;
}

/** Marks wait for `screen` (it is the one they were asked from). */
export function marksWaiting(screen: string): boolean {
  return held !== null && held.screen === screen;
}

const subscribe = (l: () => void) => {
  listeners.add(l);
  return () => void listeners.delete(l);
};
const snapshot = () => held;

interface Box {
  step: number;
  testid: string;
  top: number;
  left: number;
  width: number;
  height: number;
}

const logged = new Set<string>();

function boxes(marks: Mark[]): Box[] {
  const out: Box[] = [];
  for (const m of marks) {
    const el = Array.from(document.querySelectorAll<HTMLElement>('[data-testid]')).find((x) => x.getAttribute('data-testid') === m.testid);
    const r = el?.getBoundingClientRect();
    // Not on the screen, or on it with no box (hidden): nothing to outline.
    if (!el || !r || (r.width === 0 && r.height === 0)) {
      if (!logged.has(m.testid)) {
        logged.add(m.testid);
        console.warn(`help: the answer names ${m.testid}, which this screen does not show; skipped`);
      }
      continue;
    }
    out.push({ step: m.step, testid: m.testid, top: r.top, left: r.left, width: r.width, height: r.height });
  }
  return out;
}

/** The outlines for `screen` (the gale-web screen now shown). Draws nothing while GUIDE or another screen is up. */
export function HelpMarks({ screen }: { screen: string }) {
  const h = useSyncExternalStore(subscribe, snapshot);
  const [drawn, setDrawn] = useState<Box[]>([]);
  const on = h !== null && h.screen === screen;

  // Leaving for a screen that is neither the one asked from nor GUIDE ends them.
  useEffect(() => {
    if (h && screen !== h.screen && screen !== 'guide') clearMarks();
  }, [h, screen]);

  useEffect(() => {
    if (!on || !h) {
      setDrawn([]);
      return;
    }
    logged.clear();
    const place = () => {
      const next = boxes(h.marks);
      setDrawn((old) => (old.length === next.length && old.every((o, i) => o.testid === next[i].testid && o.top === next[i].top && o.left === next[i].left
        && o.width === next[i].width && o.height === next[i].height) ? old : next));
    };
    place();
    // The screen reads its data after it shows, scrolls and resizes: follow the element.
    const t = setInterval(place, 250);
    window.addEventListener('resize', place);
    document.addEventListener('scroll', place, true);
    return () => {
      clearInterval(t);
      window.removeEventListener('resize', place);
      document.removeEventListener('scroll', place, true);
    };
  }, [on, h]);

  if (!on) return null;
  return (
    <div className={css.helpMarks} data-testid="help-marks" aria-hidden="true">
      {drawn.map((b) => (
        <div key={`${b.step}-${b.testid}`} className={css.helpOutline} data-testid={`help-outline-${b.step}`} data-target={b.testid}
          style={{ top: b.top - 3, left: b.left - 3, width: b.width + 6, height: b.height + 6 }}>
          <span className={css.helpStep} data-testid={`help-step-${b.step}`}>{b.step}</span>
        </div>
      ))}
    </div>
  );
}
