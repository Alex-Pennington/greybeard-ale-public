// UI review, Phase 7: KEYS (E5) and SETTINGS (E11, E12) as the new profile builds them, and as classic keeps them.
//  - KEYS: wording only (Task 3.2): the key in use is read from rally_status keys_now, and the stub names the same
//    key there as in keys_list, as the core does.
//  - SETTINGS: radio silence and ALE answers first; one table in the core's row order; `/` finds a row by its
//    label; "what this box runs with" sits on DETAILS (new) and stays on SETTINGS (classic).
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { App } from '../../App';
import { StubCore, StubTransport } from '../../core/stub';
import { CHANGING } from '../../core/calls';
import type { FrameState } from '../../state/frame';
import { forgetRemembered } from '../msg/MsgList';
import { forgetCallPrompt } from './Identity';
import { setProfile, t } from '../../sheet';
import { makeApi } from '../../core/api';

afterEach(() => {
  cleanup();
  forgetRemembered();
  forgetCallPrompt();
  setProfile(null);
});

/** A stub core that names the profile, as the core's screen-profile row does for the station. */
function coreOf(profile: 'new' | 'classic'): StubCore {
  const core = new StubCore();
  core.settings.op.op['screen-profile'] = `${profile}:en`;
  core.radio.now = () => Math.floor(Date.now() / 1000);
  core.radio.practice();
  core.radio.worked = new Set(['mars', 'amateur']);
  return core;
}
function setup(initial: Partial<FrameState> = {}, core = coreOf('new')) {
  render(<App transport={new StubTransport(core, 0)} initial={{ screen: 'MAIN', layer: 'station', ...initial }} />);
  return core;
}
const key = (k: string, extra: Partial<KeyboardEventInit> = {}) => fireEvent.keyDown(window, { key: k, ...extra });
const changes = (core: StubCore) => core.calls.filter((c) => (CHANGING as readonly string[]).includes(c.cmd));
const beside = t('keys.key-beside', { beside: 'PRACTICE-NET, not CNSA 2.0 compliant' });

describe('KEYS: which key is in use (E5)', () => {
  it('the stub answers one key in keys_now and keys_list, as the core does', async () => {
    const api = makeApi(new StubTransport(new StubCore(), 0));
    const now = (await api.rally_status()).keys_now as { indicator: string; net: string }[];
    const held = (await api.keys_list()).keys as { indicator: string; net: string }[];
    expect(now.map((k) => `${k.indicator} ${k.net}`)).toEqual(held.map((k) => `${k.indicator} ${k.net}`));
  });
  it.each(['new', 'classic'] as const)('profile %s: the key in use is named from keys_now, in the profile\'s words', async (p) => {
    setup({ screen: 'KEYS' }, coreOf(p));
    await waitFor(() => expect(screen.getByTestId('keys-now').textContent).toBe(t('keys-now', { keys: `PRAC1${beside}` })));
    expect(screen.getByTestId('keys-now').getAttribute('data-text-id')).toBe('keys-now');
    await waitFor(() => expect(screen.getByTestId('keys-tape').textContent).toContain(t('keys-tape', { held: `PRAC1${beside}` })));
    expect(screen.getByTestId('keys-rally').textContent).toContain(t('keys-rally', { station: 'AAM491', fingerprint: 'AB12 CD34 EF56 GH78', keys: 1, cards: '3' }));
  });
  it('new says "in use"; classic keeps "Keys now" and "Keys held"', async () => {
    setProfile('new');
    expect(t('keys-now', { keys: 'X' })).toMatch(/^In use now/);
    expect(t('keys-tape', { held: 'X' })).toMatch(/in use or not/);
    expect(t('keys-rally', { station: 'S', fingerprint: 'F', keys: 1, cards: 2 })).toContain('keys in use 1');
    setProfile('classic');
    expect(t('keys-now', { keys: 'X' })).toBe('Keys now: X.');
    expect(t('keys-tape', { held: 'X' })).toBe('Keys held: X.');
    expect(t('keys-rally', { station: 'S', fingerprint: 'F', keys: 1, cards: 2 })).toContain('keys now 1');
  });
});

const order = (...ids: string[]) => ids.map((i) => screen.getByTestId(i)).reduce((ok, el, n, all) => ok && (n === 0 || !!(all[n - 1].compareDocumentPosition(el) & Node.DOCUMENT_POSITION_FOLLOWING)), true);

describe('SETTINGS (E11, E12)', () => {
  it('new: radio silence and ALE answers come first, then the services, then the table; no box table here', async () => {
    const core = setup({ screen: 'SETTINGS' });
    await waitFor(() => expect(screen.getByTestId('settings-rows')).toBeTruthy());
    await waitFor(() => expect(screen.getByTestId('settings-services')).toBeTruthy());
    expect(order('settings-emcon', 'settings-services-title', 'settings-rows')).toBe(true);
    await waitFor(() => expect(screen.queryByTestId('settings-ale')).not.toBeNull());
    expect(order('settings-emcon', 'settings-ale', 'settings-services-title')).toBe(true);
    expect(screen.queryByTestId('settings-table')).toBeNull();
    expect(screen.queryByTestId('settings-fixed-title')).toBeNull();
    expect(changes(core)).toEqual([]);
  });
  it('classic: the services come first, the box table last, and there is no find', async () => {
    setup({ screen: 'SETTINGS' }, coreOf('classic'));
    await waitFor(() => expect(screen.getByTestId('settings-rows')).toBeTruthy());
    await waitFor(() => expect(screen.getByTestId('set-words')).toBeTruthy());
    expect(order('settings-services-title', 'settings-emcon', 'settings-rows', 'settings-table')).toBe(true);
    expect(screen.queryByTestId('settings-filter')).toBeNull();
    expect(screen.queryByTestId('action-/')).toBeNull();
  });
  it('new: / finds a row by its label, in the core\'s order, and clearing the box brings them all back', async () => {
    const core = setup({ screen: 'SETTINGS' });
    await waitFor(() => expect(screen.getByTestId('settings-rows')).toBeTruthy());
    const rowsNow = () => within(screen.getByTestId('settings-rows')).getAllByTestId(/^settings-rows-row-/).map((r) => r.textContent ?? '');
    const all = rowsNow();
    expect(all.length).toBeGreaterThan(5);
    expect(screen.getByTestId('action-/')).toBeTruthy();
    key('/');
    const box = screen.getByTestId('settings-filter') as HTMLInputElement;
    expect(document.activeElement).toBe(box);
    fireEvent.change(box, { target: { value: 'tries' } });
    expect(rowsNow()).toHaveLength(1);
    expect(rowsNow()[0]).toContain('Tries before a message fails');
    // Enter leaves the box; Down picks the one row; Enter opens its editor.
    fireEvent.keyDown(box, { key: 'Enter' });
    key('ArrowDown');
    key('Enter');
    await waitFor(() => expect((screen.getByTestId('f-setting') as HTMLInputElement).value).toBe('3'));
    expect(changes(core)).toEqual([]);
    key('Escape');
    fireEvent.change(box, { target: { value: 'no such setting zz' } });
    expect(screen.queryByTestId('settings-rows')).toBeNull();
    expect(screen.getByTestId('settings-find-none').getAttribute('data-text-id')).toBe('settings-find-none');
    fireEvent.change(box, { target: { value: '' } });
    expect(rowsNow()).toEqual(all);
  });
  it('new: the screen help no longer points below, and DETAILS says it holds the table', () => {
    expect(t('screen-SETTINGS.help')).not.toMatch(/Below/);
    expect(t('screen-SETTINGS.help')).toContain('/ finds');
    expect(t('screen-DETAILS.help')).toContain('what this box runs with');
    setProfile('classic');
    expect(t('screen-SETTINGS.help')).toContain('Below, what this box runs with.');
  });
  it('new: DETAILS draws the box table last, from its own reads; classic DETAILS has none', async () => {
    const core = setup({ screen: 'DETAILS' });
    await waitFor(() => expect(screen.getByTestId('set-words').textContent).toBe(t('set-words.label') + t('set.set')));
    expect(order('details-table', 'details-calls', 'settings-table', 'details-hint')).toBe(true);
    expect(changes(core)).toEqual([]);
    cleanup();
    setup({ screen: 'DETAILS' }, coreOf('classic'));
    await waitFor(() => expect(screen.getByTestId('details-table')).toBeTruthy());
    await new Promise((r) => setTimeout(r, 100));
    expect(screen.queryByTestId('settings-table')).toBeNull();
  });
});
