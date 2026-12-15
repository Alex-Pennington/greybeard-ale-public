// UI review Phase 7: the Frame rail (E1, choice A), the Title bar (E8, choice A) and MAIN (E2, E3, choice B), built in the
// new profile as data in its sheet. classic is today's: the rail on every screen, the code and the label as they were,
// the link line on MAIN's Call panel and the strip's link from status.link.
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { App } from '../App';
import { StubCore, StubTransport } from '../core/stub';
import { forgetRemembered } from '../screens/msg/MsgList';
import { screenDef } from '../screens';
import { MAIN_ALE_MS } from '../screens/Main';
import { callRows, newestCall } from '../screens/main/link';
import { aleView } from '../core/ale';
import { layoutOf, setProfile, t, keysOf } from '../sheet';
import { plainName, railShownOn, STRIP_LINK_MS } from './parts';
import { withBarEnd } from './bar-end';

afterEach(() => {
  cleanup();
  forgetRemembered();
  setProfile(null);
});

const wait = { timeout: Math.max(MAIN_ALE_MS, STRIP_LINK_MS) * 2 + 1000 };

function show(profile: 'new' | 'classic', screenId: string, core = new StubCore()) {
  setProfile(profile);
  core.settings.op.op['screen-profile'] = `${profile}:en`;
  return { core, ...render(<App transport={new StubTransport(core, 0)} initial={{ screen: screenId }} />) };
}
const key = (k: string) => fireEvent.keyDown(window, { key: k });

describe('Frame A: the rail on MAIN only (new)', () => {
  it('the sheet names MAIN as the one screen with a rail; classic names every screen', () => {
    setProfile('new');
    expect(railShownOn('MAIN')).toBe(true);
    expect(railShownOn('MSG-INBOX')).toBe(false);
    setProfile('classic');
    expect(railShownOn('MSG-INBOX')).toBe(true);
  });

  it('MAIN draws the rail; Received (INBOX) does not, and its bar ends in q Start, which goes to MAIN', async () => {
    show('new', 'MAIN');
    expect(screen.getByTestId('rail')).toBeTruthy();
    key('m');
    await screen.findByTestId('screen-MSG-INBOX');
    expect(screen.queryByTestId('rail')).toBeNull();
    expect(screen.queryByTestId('rail-MSG-COMPOSE')).toBeNull();
    const bar = screen.getByTestId('action-bar');
    const start = screen.getByTestId('action-q');
    expect(bar.lastElementChild).toBe(start);
    expect(start.textContent).toBe(`${keysOf('bar-end').main.key} ${keysOf('bar-end').main.label}`);
    fireEvent.click(start);
    expect(screen.getByTestId('screen-id').textContent).toBe('MAIN');
    expect(screen.getByTestId('rail')).toBeTruthy();
  });

  it('the q key goes to MAIN from a screen, as it did; no screen gets two q entries', async () => {
    show('new', 'MSG-INBOX');
    await screen.findByTestId('screen-MSG-INBOX');
    expect(screen.getAllByTestId('action-q')).toHaveLength(1);
    key('q');
    expect(screen.getByTestId('screen-id').textContent).toBe('MAIN');
  });

  it('classic keeps the rail on every screen and no q entry on a bar', async () => {
    show('classic', 'MSG-INBOX');
    await screen.findByTestId('screen-MSG-INBOX');
    expect(screen.getByTestId('rail')).toBeTruthy();
    expect(screen.queryByTestId('action-q')).toBeNull();
  });

  it('withBarEnd adds the entry once, off MAIN and off first start, and never over a screen\'s own key', () => {
    setProfile('new');
    const own = { key: 'a', label: 'A', help: 'a', run: () => undefined };
    const go = () => undefined;
    expect(withBarEnd([own], 'MAIN', false, go)).toEqual([own]);
    expect(withBarEnd([own], 'MSG-INBOX', true, go)).toEqual([own]);
    expect(withBarEnd([own], 'MSG-INBOX', false, go).map((a) => a.key)).toEqual(['a', 'q']);
    expect(withBarEnd([own, { ...own, key: 'q' }], 'MSG-INBOX', false, go).map((a) => a.key)).toEqual(['a', 'q']);
    setProfile('classic');
    expect(withBarEnd([own], 'MSG-INBOX', false, go)).toEqual([own]);
  });
});

describe('Title bar A: the code first and dim, then the plain name bright and bold (new)', () => {
  it('Received (INBOX) reads "MSG-INBOX" then "Received", the code dim and the name bold', async () => {
    show('new', 'MSG-INBOX');
    await screen.findByTestId('screen-MSG-INBOX');
    const id = screen.getByTestId('screen-id');
    const name = screen.getByTestId('screen-label');
    expect(id.textContent).toBe('MSG-INBOX');
    expect(name.textContent).toBe('Received');
    expect(name.textContent).not.toMatch(/\(/);
    expect(id.nextElementSibling).toBe(name);
    expect(id.className).toMatch(/screenIdQuiet/);
    expect(name.className).toMatch(/screenNameLead/);
    expect(layoutOf('title-bar')).toEqual(['screen-id', 'screen-name']);
  });

  it('the plain name is the label without its code in parentheses, as MAIN\'s bar writes it', () => {
    setProfile('new');
    for (const id of ['MAIN', 'MSG-INBOX', 'MSG-OUTBOX', 'SETTINGS']) {
      expect(plainName(screenDef(id).label)).toBe(screenDef(id).label.replace(/\s*\(.*\)$/, ''));
      expect(plainName(screenDef(id).label)).not.toMatch(/\(/);
    }
  });

  it('classic is today: the code bright, the label dim with its code in parentheses', async () => {
    show('classic', 'MSG-INBOX');
    await screen.findByTestId('screen-MSG-INBOX');
    expect(screen.getByTestId('screen-id').className).not.toMatch(/Quiet/);
    expect(screen.getByTestId('screen-label').textContent).toBe(screenDef('MSG-INBOX').label);
    expect(screen.getByTestId('screen-label').textContent).toMatch(/\(INBOX\)/);
  });
});

describe('MAIN B: the link on the strip only, from ale_calls (new)', () => {
  it('callRows: calling lines, else the newest call, else "Last call: none" with live links', () => {
    const base = { ok: true, ale: { radio: 'ft897d', service: 'amateur' } };
    const placed = { claim: 'C-1', to: 'STAB1', placed: '2099-12-31T14:59:58Z', service: 'amateur', channel: 'PRAC-A' };
    const rows = (r: Record<string, unknown>) => callRows(aleView({ ...base, ...r })).map((x) => [x.testid, x.text]);
    expect(rows({ calls: [], linked: [], answers: [] })).toEqual([['main-last-call', t('main-last-call.none')]]);
    expect(rows({ calls: [{ ...placed, state: 'calling' }], linked: [] })[0][0]).toBe('main-ale-calling');
    // The controller maps the short wire address to the station label in linked.to.
    const station = placed.to.repeat(2);
    const up = rows({ calls: [{ ...placed, state: 'linked', since: '2099-12-31T15:00:00Z' }], linked: [{ to: station, role: 'caller', service: 'amateur', channel: 'PRAC-A', since: '2099-12-31T15:00:00Z' }] });
    expect(up.map((r) => r[0])).toEqual(['main-ale-up', 'main-last-call']);
    expect(up[0][1].includes(station)).toBe(true);
    expect(up[1][1]).toBe(t('main-last-call', {
      peer: 'STAB1', role: t('main-ale-role.caller'), where: t('main-ale-where', { channel: 'PRAC-A', service: 'amateur' }), at: t('main-ale-end.at', { time: '14:59:58Z' }), why: '',
    }));
    const ended = rows({ calls: [{ ...placed, state: 'ended', why: 'released', at: '2099-12-31T15:02:10Z' }], linked: [] });
    expect(ended[0][1]).toBe(t('main-last-call', {
      peer: 'STAB1', role: t('main-ale-role.caller'), where: t('main-ale-where', { channel: 'PRAC-A', service: 'amateur' }), at: t('main-ale-end.at', { time: '15:02:10Z' }), why: t('main-ale-why', { why: 'released' }),
    }));
    expect(rows({ ok: false, error: 'unknown cmd' })).toEqual([['main-last-call', t('main-last-call.why', { why: 'unknown cmd' })]]);
    expect(rows({ ale: { radio: null, why: 'no ale-link is set' } })).toEqual([['main-last-call', t('main-last-call.no-control', { why: 'no ale-link is set' })]]);
  });

  it('newestCall takes the newest of the calls placed here and the calls answered, by time', () => {
    const v = aleView({ ok: true, ale: { radio: 'x' },
      calls: [{ claim: 'C', to: 'STAB1', placed: '2099-12-31T15:00:00Z', service: 's', channel: 'A', state: 'failed', why: 'no response', at: '2099-12-31T15:10:00Z' }],
      answers: [{ from: 'STAC1', service: 's', channel: 'B', result: 'released', why: '', at: '2099-12-31T15:20:00Z' }] });
    expect(newestCall(v)?.peer).toBe('STAC1');
  });

  it('a link up the controller reports is on the strip, though status.link says none; MAIN shows the link and the last call', async () => {
    const core = new StubCore();
    core.ale.answered = [{ to: 'STAC1', service: 'amateur', channel: 'PRAC-HFL-2', since: '2099-12-31T16:00:00Z' }];
    core.ale.answers = [{ from: 'STAC1', service: 'amateur', channel: 'PRAC-HFL-2', result: 'linked', why: '', at: '2099-12-31T16:00:00Z' }];
    // The stub's status.link names AAM492 as linked: the strip does not read it.
    expect(core.status().link?.stations).toEqual([{ state: 'linked', station: 'AAM492' }]);
    show('new', 'MAIN', core);
    await waitFor(() => expect(screen.getByTestId('st-link').textContent).toBe(t('strip.linked', { stations: 'STAC1' })), wait);
    expect(screen.getByTestId('main-ale-up')).toBeTruthy();
    expect(screen.queryByTestId('call-none')).toBeNull();
    expect(screen.getByTestId('main-last-call').textContent).toContain('STAC1');
    core.ale.answered = [];
    core.ale.answers.unshift({ from: 'STAC1', service: 'amateur', channel: 'PRAC-HFL-2', result: 'released', why: 'TWAS heard', at: '2099-12-31T16:01:30Z' });
    await waitFor(() => expect(screen.getByTestId('st-link').textContent).toBe(t('strip.no-link')), wait);
    expect(screen.queryByTestId('main-ale-up')).toBeNull();
    await waitFor(() => expect(screen.getByTestId('main-last-call').textContent).toContain('TWAS heard'), wait);
  });

  it('with no ALE call the Call panel says "Last call: none" and the strip "no link", whatever status.link says', async () => {
    show('new', 'MAIN');
    await waitFor(() => expect(screen.getByTestId('main-last-call').textContent).toBe(t('main-last-call.none')), wait);
    expect(screen.getByTestId('st-link').textContent).toBe(t('strip.no-link'));
  });

  it('classic keeps the strip on status.link: the controller link is not on it', async () => {
    const core = new StubCore();
    core.ale.answered = [{ to: 'STAC1', service: 'amateur', channel: 'PRAC-HFL-2', since: '2099-12-31T16:00:00Z' }];
    show('classic', 'MAIN', core);
    await waitFor(() => expect(screen.getByTestId('main-ale-up')).toBeTruthy(), wait);
    await waitFor(() => expect(screen.getByTestId('st-link').textContent).toBe(t('strip.linked', { stations: 'AAM492' })));
    expect(screen.queryByTestId('main-last-call')).toBeNull();
  });
});
