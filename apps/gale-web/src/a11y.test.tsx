// Walk defect 18: the fields on SEARCH, REPORTS, the INBOX and OUTBOX find boxes and the STATION
// service-call box (and its service pick) carry an aria-label and a name of their own, so a reader that does not follow
// a wrapping <label> (tools/agent_walk.py's TEXT_JS reads aria-label, name, id, placeholder) still names them.
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { App } from './App';
import { StubCore, StubTransport } from './core/stub';
import { forgetRemembered } from './screens/msg/MsgList';

afterEach(() => {
  cleanup();
  forgetRemembered();
});

describe('walk defect 18: fields have accessible names', () => {
  it.each(['MSG-SEARCH', 'MSG-REPORTS', 'MSG-INBOX', 'MSG-OUTBOX', 'STATION'])('%s: every field has an aria-label and a name', async (id) => {
    const core = new StubCore();
    // Two services with calls of their own, so the call box shows its service pick too.
    core.radio.worked = new Set(['mars', 'amateur']);
    render(<App transport={new StubTransport(core, 0)} initial={{ screen: id, layer: 'station' }} />);
    await screen.findByTestId(`screen-${id}`);
    if (id === 'STATION') {
      await waitFor(() => expect(screen.getByTestId('station-service-call')).toBeTruthy());
      fireEvent.keyDown(window, { key: 'a' });
      await screen.findByTestId('f-service-call');
    }
    const fields = await waitFor(() => {
      const f = Array.from(document.querySelectorAll('main input, main textarea, main select, section input, section textarea, section select'));
      expect(f.length).toBeGreaterThan(0);
      return f;
    });
    for (const el of fields) {
      expect(el.getAttribute('aria-label')?.trim(), `${id} ${el.getAttribute('data-testid')}`).toBeTruthy();
      expect(el.getAttribute('name')?.trim(), `${id} ${el.getAttribute('data-testid')}`).toBeTruthy();
    }
  });
});
