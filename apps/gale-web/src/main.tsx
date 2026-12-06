import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import './theme.css';
import { App } from './App';
import { connectCore } from './core/connect';
import { initialFrame } from './state/frame';
import { applyLook, isProfile, setProfile, stubProfile } from './sheet';

// The screens' profile: the stub's ?profile=classic|new in a dev build (src/sheet.ts), else the default
// until the core's screen-profile row names one (ui-review PLAN.md, Task 4.1). A dev server started
// with VITE_GALE_PROFILE=classic|new draws that profile when no ?profile= names one, so a whole
// Playwright suite runs on either profile without a change to its URLs.
if (import.meta.env.DEV) {
  const env: unknown = import.meta.env.VITE_GALE_PROFILE;
  setProfile(stubProfile(window.location.search) ?? (isProfile(env) ? env : null));
}
// The look before the first paint; App sets it again on every theme change.
applyLook(initialFrame.theme);

void connectCore().then((transport) => {
  // Dev only: ?screen=ID opens a screen at start (the walk uses DEV-CONFIRM).
  const screen = import.meta.env.DEV ? new URLSearchParams(window.location.search).get('screen') : null;
  createRoot(document.getElementById('root')!).render(
    <StrictMode>
      <App transport={transport} initial={screen ? { screen } : undefined} />
    </StrictMode>,
  );
});
