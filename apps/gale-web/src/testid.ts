// Typed testids for tests and the round-trip harness. The list is read from the components
// (testid.gen.ts, scripts/gen-testids.mjs), so a test can only name an id the app draws.
import { TESTID_PATTERNS, TESTIDS, type LiteralTestId } from './testid.gen';

export { TESTIDS, TESTID_PATTERNS, type LiteralTestId };

const LITERALS = new Set<string>(TESTIDS);
const PATTERNS = TESTID_PATTERNS.map((p) => new RegExp(`^${p.split('*').map((s) => s.replace(/[.+?^${}()|[\]\\-]/g, '\\$&')).join('.+')}$`));

/** Whether gale-web writes this testid: a literal one, or one of its templates. */
export function isTestId(id: string): boolean {
  return LITERALS.has(id) || PATTERNS.some((re) => re.test(id));
}

/**
 * A testid the harness may name. A literal is checked by the compiler; a built one (`screen-${id}`)
 * by isTestId when it runs, so a wrong id fails at once rather than as a wait on a station.
 */
export function tid(id: LiteralTestId): string;
export function tid(id: string): string;
export function tid(id: string): string {
  if (!isTestId(id)) throw new Error(`no such testid in gale-web: ${id}`);
  return id;
}
