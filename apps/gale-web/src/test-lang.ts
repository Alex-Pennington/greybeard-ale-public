// The test language (#166): a made-up language that proves the language mechanism and is never an operator's choice.
// Its files are tests/test-lang/<code>/<profile>/<group>.json, written by tools/make_test_lang.py from the English
// ones. A dev build and Vitest add it here (registerLanguage); a production build never imports this module, so the
// bundle holds English alone (a Vitest case checks dist/ for it).
import { registerLanguage } from './sheet';

const FILES = import.meta.glob('../tests/test-lang/*/*/*.json', { eager: true, import: 'default' }) as Record<string, unknown>;

/** The languages the files hold, as sheet.ts's registerLanguage takes them: { code: { profile: { group: file } } }. */
export function testLanguages(): Record<string, Record<string, Record<string, unknown>>> {
  const out: Record<string, Record<string, Record<string, unknown>>> = {};
  for (const [path, file] of Object.entries(FILES)) {
    const m = /\/test-lang\/([^/]+)\/([^/]+)\/([^/]+)\.json$/.exec(path);
    if (!m) continue;
    const [, code, profile, group] = m;
    ((out[code] ??= {})[profile] ??= {})[group] = file;
  }
  return out;
}

/** Add every test language to the sheet module. */
export function registerTestLanguages(): void {
  for (const [code, files] of Object.entries(testLanguages())) registerLanguage(code, files);
}
