import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import './theme.css';
import { App } from './App';
import { connectCore } from './core/connect';
import { initialFrame } from './state/frame';
import { applyLook, applyScreenRow, SCREEN_PROFILE_KEY } from './sheet';
import { settingValue } from './core/scanner';
import { makeApi } from './core/api';
import type { Transport } from './core/types';

// The screens' profile and language are the core's screen-profile row (ui-review PLAN.md, Task 4.1; #166):
// read once before the first paint, and again by App. The row is never a URL parameter; the stub core's own
// row is set from its URL (core/connect.ts). A core that does not answer in time, or has no such row, leaves
// the defaults.
const ROW_WAIT_MS = 1000;

async function readScreenRow(transport: Transport): Promise<void> {
  if (transport.state !== 'up') {
    await new Promise<void>((done) => {
      const off = transport.onState((s) => { if (s === 'up') { off(); done(); } });
      setTimeout(() => { off(); done(); }, ROW_WAIT_MS);
    });
  }
  if (transport.state !== 'up') return;
  // A core that has not answered settings_list in ROW_WAIT_MS does not hold up the first paint: App reads the row
  // again, and a change then draws the frame afresh.
  // A box with no station call yet refuses settings_list (first start): the default stands.
  const r = await Promise.race([makeApi(transport).settings_list().catch(() => null), new Promise<null>((done) => setTimeout(() => done(null), ROW_WAIT_MS))]);
  if (!r || !r.ok) return;
  const v = settingValue(r, SCREEN_PROFILE_KEY);
  if (v !== undefined) applyScreenRow(v);
}

// The look before the first paint; App sets it again on every theme change.
applyLook(initialFrame.theme);

void connectCore().then(async (transport) => {
  // A language that must not ship (tests/test-lang) is added in a dev build only; a production build drops this.
  if (import.meta.env.DEV) await (await import('./test-lang')).registerTestLanguages();
  await readScreenRow(transport);
  applyLook(initialFrame.theme);
  // Dev only: ?screen=ID opens a screen at start (the walk uses DEV-CONFIRM).
  const screen = import.meta.env.DEV ? new URLSearchParams(window.location.search).get('screen') : null;
  createRoot(document.getElementById('root')!).render(
    <StrictMode>
      <App transport={transport} initial={screen ? { screen } : undefined} />
    </StrictMode>,
  );
});
