// #9: every screen greys while the core is down (the frame's CORE DOWN band says why). The
// screens that once drew at full strength: STATION, COMPOSE, SETUP, HELP, the guide, NO-DATA and
// DEV-CONFIRM.

import { t as expectedSheetText } from '../sheet';
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { App } from '../App';
import { SCREENS as DEFS } from '../screens';
import { StubCore, StubTransport } from '../core/stub';

afterEach(cleanup);

const SCREENS: [string, string][] = [
  ['STATION', 'screen-STATION'],
  ['MSG-COMPOSE', 'screen-MSG-COMPOSE'],
  ['first-run', 'screen-first-run'],
  ['HELP', 'screen-HELP'],
  ['NO-DATA', 'screen-NO-DATA'],
  ['DEV-CONFIRM', 'screen-DEV-CONFIRM'],
  ['SETTINGS', 'screen-SETTINGS'],
];

function show(initial: string) {
  const t = new StubTransport(new StubCore(), 0);
  render(<App transport={t} initial={{ screen: initial }} />);
  return t;
}

describe('a screen greys while the core is down', () => {
  for (const [id, testid] of SCREENS) {
    it(`${id}: full strength with the core up, grey while it is down, full again when it is back`, async () => {
      const t = show(id);
      const el = await screen.findByTestId(testid);
      expect(el.className).not.toMatch(/stale/);
      act(() => t.setDown(true));
      expect(screen.getByTestId(testid).className).toMatch(/stale/);
      act(() => t.setDown(false));
      expect(screen.getByTestId(testid).className).not.toMatch(/stale/);
    });
  }

  it('the guide greys too', async () => {
    const t = show('MAIN');
    await screen.findByTestId('screen-MAIN');
    fireEvent.keyDown(window, { key: '?' });
    const el = await screen.findByTestId('screen-guide');
    expect(el.className).not.toMatch(/stale/);
    act(() => t.setDown(true));
    expect(screen.getByTestId('screen-guide').className).toMatch(/stale/);
  });
});

describe('Services, on SETTINGS, greys with its screen while the core is down', () => {
  it('the services table sits inside the screen that takes the stale class', async () => {
    const t = show('SETTINGS');
    const el = await screen.findByTestId('screen-SETTINGS');
    const svc = await screen.findByTestId('settings-services');
    expect(el.contains(svc)).toBe(true);
    expect(el.className).not.toMatch(/stale/);
    act(() => t.setDown(true));
    expect(screen.getByTestId('screen-SETTINGS').className).toMatch(/stale/);
    expect(screen.getByTestId('screen-SETTINGS').contains(screen.getByTestId('settings-services'))).toBe(true);
  });
});

describe('stage 3 polish: help says what is true', () => {
  it('CHANNELS help names no frequency screen; RADIO help has no plan order', () => {
    const ch = DEFS.find((d) => d.id === 'CHANNELS')!.help;
    expect(ch).not.toMatch(/the one screen that shows frequencies/i);
    expect(ch).not.toMatch(/designators, frequencies/i);
    expect(DEFS.find((d) => d.id === 'RADIO')!.help).not.toMatch(/plan/i);
  });
});

describe('#9: CAPTURES help', () => {
  it('says playback is there, not that there is none', () => {
    const help = DEFS.find((d) => d.id === 'CAPTURES')!.help;
    expect(help).toContain(expectedSheetText('screen-CAPTURES.help'));
    expect(help).not.toMatch(/no playback/i);
  });
});
