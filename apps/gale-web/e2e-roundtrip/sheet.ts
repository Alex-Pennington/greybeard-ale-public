// The round trip reads the screen by tag (ui-review PLAN.md, Phase 0, Task 0.4): an element by its
// data-testid, and what it shows by the sheet entry it names (data-text-id) and that entry's slots.
// Where the harness must still read words (a question it waits for, a line joined from several
// entries), it takes them from the sheet here, never from a copy written into the harness.
//
// The stations' gale-web is a production build served by each core, and a production build draws
// the default profile until the core's screen-profile row names one (src/main.tsx). So the words are
// the default profile's: src/sheet.ts's t() with no profile set, as the screens' own
// sendQuestion(), receiptQuestion() and heardHead() (src/screens/msg/text.ts) read them.
import { t } from '../src/sheet';

type Slots = Record<string, string | number>;

/** The words of a sheet entry, its slots filled in, as the stations draw them. */
export const words = (tag: string, slots?: Slots): string => t(tag, slots);

const esc = (s: string): string => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');

/** A string as a pattern that matches it literally. */
export const literal = (s: string): string => esc(s);

/** An entry's words before its first {slot}. */
export const lead = (tag: string): string => {
  const w = words(tag);
  const i = w.indexOf('{');
  return i < 0 ? w : w.slice(0, i);
};

/**
 * The words of an entry as a pattern: a slot named in `slots` is its value (a RegExp keeps its
 * source), and any other {slot} matches any text.
 */
export function pattern(tag: string, slots: Record<string, string | number | RegExp> = {}): RegExp {
  return new RegExp(words(tag).split(/(\{\w+\})/).map((p) => {
    const m = /^\{(\w+)\}$/.exec(p);
    if (!m) return esc(p);
    const v = slots[m[1]];
    return v === undefined ? '[^]*?' : v instanceof RegExp ? v.source : esc(String(v));
  }).join(''));
}
