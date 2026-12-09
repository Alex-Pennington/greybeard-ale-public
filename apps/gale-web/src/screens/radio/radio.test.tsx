// The radio-side screens (RADIO, CALLS, HEARD, HEALTH, CAPTURES; appliance-core 80f5721) in the
// App against the stub core, by keys and mouse. RADIO's h, H and r act at once through inStore,
// with expect_store; c and p ask one question (jsdom events are untrusted, so the yes is proven
// by running the asked act here and in the Playwright walk). Nothing else changes anything.
import { screenDef } from '../../screens';
import { fmt, keyWords, sheet, t as expectedSheetText } from '../../sheet';
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { App } from '../../App';
import { StubCore, StubTransport } from '../../core/stub';
import { CORE_PAGES } from '../../core/stub-guide';
import { CHANGING } from '../../core/calls';
import { makeApi } from '../../core/api';
import type { ConfirmSpec } from '../../confirm/controller';
import type { FrameState } from '../../state/frame';
import { forgetRemembered } from '../msg/MsgList';
import { askRecord, parseRecord } from './acts';
import { parseHold } from './direct';
import { captureRows, nameTime, noSourceNote, sourceText } from './Captures';
import { agoText, channelText, storeLine } from './common';
import { clockLine } from './Health';
import { radioClockText } from './Radio';
import { txMatches, txRows } from './Calls';

const escapePattern = (value: string) => value.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
const slotPattern = (text: string, pattern: string) => new RegExp('^' +
  text.split('\u0000').map(escapePattern).join(pattern) + '$');
const secondsAgoPattern = escapePattern(fmt('radio-ago-s', { n: '\u0001' })).replace('\u0001', '\\d+');

afterEach(() => {
  cleanup();
  forgetRemembered();
});

const NOW = Math.floor(Date.now() / 1000);
function stub(): StubCore {
  const c = new StubCore();
  c.radio.now = () => NOW;
  c.radio.practice();
  return c;
}
function setup(initial: Partial<FrameState> = {}, core = stub()) {
  const t = new StubTransport(core, 0);
  render(<App transport={t} initial={{ screen: 'MAIN', ...initial }} />);
  return { core, t };
}
const key = (k: string, extra: Partial<KeyboardEventInit> = {}) => fireEvent.keyDown(window, { key: k, ...extra });
const id = () => screen.getByTestId('screen-id').textContent;
const help = () => screen.getByTestId('help-line').textContent;
const changes = (core: StubCore) => core.calls.filter((c) => (CHANGING as readonly string[]).includes(c.cmd));
const bodyText = () => document.body.textContent ?? '';

describe('keys and layers', () => {
  it('k, w, d, h and v open them from the Station layer only (spec section 8)', () => {
    setup();
    for (const [letter, sid] of [['k', 'CALLS'], ['w', 'HEARD'], ['d', 'RADIO'], ['h', 'HEALTH'], ['v', 'CAPTURES']]) {
      key('q');
      key(letter);
      expect(id()).toBe('MAIN');
      expect(help()).toBe(expectedSheetText('note.station-only', { what: screenDef(sid).label }));
      key('F8');
      key(letter);
      expect(id()).toBe(sid);
      key('F8');
    }
  });
  it('each has its rail entry, and F1 opens its own guide page', async () => {
    setup({ layer: 'station' });
    for (const sid of ['RADIO', 'CALLS', 'HEARD', 'HEALTH', 'CAPTURES']) {
      fireEvent.click(screen.getByTestId(`rail-${sid}`));
      expect(id()).toBe(sid);
      key('F1');
      // The core's own page for the screen (src/core/core-guide), by its title.
      const title = /^TITLE (.*)$/m.exec(CORE_PAGES[`./core-guide/${sid}.page`])![1];
      await waitFor(() => expect(screen.getByTestId('guide-page').textContent).toContain(title));
      key('Escape');
      expect(id()).toBe(sid);
      // The rail is on MAIN only: the bar's q Start goes back to it.
      fireEvent.click(screen.getByTestId('action-q'));
      expect(id()).toBe('MAIN');
    }
  });
});

describe('RADIO', () => {
  it('shows INCOMING, the plan, the window and its channels by name', async () => {
    setup({ layer: 'station', screen: 'RADIO' });
    await waitFor(() => expect(screen.getByTestId('radio-view').textContent).toBe(expectedSheetText('radio.viewword.incoming')));
    expect(screen.getByTestId('radio-incoming').textContent).toMatch(slotPattern(expectedSheetText('radio-incoming', { caller: 'AAM492', channel: 'PRAC-A', ago: '\u0000', clock: '\u0000' }), '.+'));
    expect(screen.getByTestId('radio-plan').textContent).toBe('day');
    expect(screen.getByTestId('radio-window').textContent).toBe(expectedSheetText('radio-window', { window: 1, windows: 3 }));
    expect(screen.getByTestId('radio-channels').textContent).toBe('PRAC-A, PRAC-B');
    expect(screen.getByTestId('radio-hold').textContent).toBe(expectedSheetText('radio-hold.none'));
  });
  it('h holds the window shown at once, with the store expected; r releases', async () => {
    const { core } = setup({ layer: 'station', screen: 'RADIO' });
    await screen.findByTestId('radio-state');
    key('h');
    await waitFor(() => expect(help()).toBe(expectedSheetText('radio.order.ok', { done: expectedSheetText('radio.hold.done', { window: 1, seconds: 600 }) })));
    expect(core.calls.find((c) => c.cmd === 'scanner_hold')).toMatchObject({ window: 1 });
    expect(core.expected.filter((e) => e.cmd === 'scanner_hold').map((e) => e.expect_store)).toEqual(['real']);
    await waitFor(() => expect(screen.getByTestId('radio-hold').textContent).toBe(expectedSheetText('radio-hold', { window: 1, left: 600 })));
    key('r');
    await waitFor(() => expect(help()).toBe(expectedSheetText('radio.order.ok', { done: expectedSheetText('radio.release.done') })));
    expect(core.radio.orders).toEqual(['hold 1', 'release']);
  });
  it('H takes a window and seconds typed; a bad one says why and sends nothing', async () => {
    const { core } = setup({ layer: 'station', screen: 'RADIO' });
    await screen.findByTestId('radio-state');
    key('H');
    const f = await screen.findByTestId('f-radio');
    fireEvent.change(f, { target: { value: '9' } });
    fireEvent.keyDown(f, { key: 'Enter' });
    expect(help()).toBe(expectedSheetText('radio.order.refused', { refused: expectedSheetText('radio.hold.refused'), why: expectedSheetText('radio.hold.why.plan', { n: 3 }) }));
    fireEvent.change(f, { target: { value: '2 300' } });
    fireEvent.keyDown(f, { key: 'Enter' });
    await waitFor(() => expect(core.radio.orders).toEqual(['hold 2 300']));
  });
  it('#28 item 5: one Esc in the hold box closes it, and no order is given; g says it read again', async () => {
    const { core } = setup({ layer: 'station', screen: 'RADIO' });
    await screen.findByTestId('radio-state');
    key('H');
    const f = await screen.findByTestId('f-radio');
    fireEvent.keyDown(f, { key: 'Escape' });
    await waitFor(() => expect(screen.queryByTestId('f-radio')).toBeNull());
    expect(id()).toBe('RADIO');
    expect(core.radio.orders).toEqual([]);
    key('g');
    await waitFor(() => expect(help()).toBe(expectedSheetText('read-again.ok', { what: expectedSheetText('radio.again.scanner') })));
  });
  it('c and p ask one question each; nothing is ordered before the yes', async () => {
    const { core } = setup({ layer: 'station', screen: 'RADIO' });
    await screen.findByTestId('radio-state');
    key('c');
    const f = await screen.findByTestId('f-radio');
    fireEvent.change(f, { target: { value: 'PRAC-D 120' } });
    fireEvent.keyDown(f, { key: 'Enter' });
    const q = await screen.findByTestId('confirm');
    expect(q.textContent).toContain(expectedSheetText('radio.record.title', { channel: 'PRAC-D', seconds: 120 }));
    expect(q.textContent).toContain(expectedSheetText('radio.record.line1', { channel: 'PRAC-D', plan: 'day', seconds: 120 }));
    expect(q.textContent).toContain(expectedSheetText('radio.record.question'));
    fireEvent.keyDown(q, { key: 'y' }); // untrusted: nothing
    expect(core.radio.orders).toEqual([]);
    expect(changes(core)).toEqual([]);
  });
  it('no scanner: the screen says so and keeps no orders but Esc', async () => {
    const core = stub();
    core.radio.socket = false;
    setup({ layer: 'station', screen: 'RADIO' }, core);
    await waitFor(() => expect(screen.getByTestId('radio-view').textContent).toBe(expectedSheetText('radio.viewword.no-scanner')));
    key('h');
    await waitFor(() => expect(help()).toBe(expectedSheetText('radio.hold.no-window')));
  });
  it('a scanner that stopped answering: the last reply stays, greyed, and says so', async () => {
    const core = stub();
    core.radio.answering = false;
    setup({ layer: 'station', screen: 'RADIO' }, core);
    await waitFor(() => expect(screen.getByTestId('radio-stale').textContent).toMatch(slotPattern(expectedSheetText('radio-stale.why', { ago: '\u0000', why: 'connect: no such file' }), secondsAgoPattern)));
    expect(screen.getByTestId('screen-RADIO').className).toMatch(/stale/);
  });
  it('an unmounted store drive is said on the screen', async () => {
    const core = stub();
    core.radio.storeMounted = false;
    setup({ layer: 'station', screen: 'RADIO' }, core);
    await waitFor(() => expect(screen.getByTestId('radio-store').textContent).toBe(expectedSheetText('radio.store.not-mounted.why', { why: 'the store drive is not mounted on ' + expectedSheetText('core.path-not-shown') })));
  });
  it('a core before 80f5721 (unknown cmd): it says the calls are not there', async () => {
    const core = stub();
    core.radio.handle = () => ({ ok: false, error: 'unknown cmd; use status' });
    setup({ layer: 'station', screen: 'RADIO' }, core);
    await screen.findByTestId('radio-not-served');
    expect(screen.queryByTestId('action-h')).toBeNull();
  });
});

describe('walk defect 16: CAPTURES Source', () => {
  it('says the core gives no source when no recording carries one, and not when one does', async () => {
    const core = stub();
    core.radio.captures = core.radio.captures.map(({ source: _s, ...c }) => c);
    setup({ layer: 'station', screen: 'CAPTURES' }, core);
    await waitFor(() => expect(screen.getByTestId('captures-no-source').textContent).toBe(noSourceNote()));
    cleanup();
    setup({ layer: 'station', screen: 'CAPTURES' });
    await waitFor(() => expect(screen.getByTestId('captures-list').textContent).toMatch(/rsp2/));
    expect(screen.queryByTestId('captures-no-source')).toBeNull();
  });
  it('4477ef6: two or more recordings folders: source is null with source_why, and the folders are listed', async () => {
    const core = stub();
    core.radio.twoFolders();
    setup({ layer: 'station', screen: 'CAPTURES' }, core);
    await waitFor(() => expect(screen.getByTestId('captures-no-source').textContent).toMatch(/^Source: two or more recordings folders exist/));
    expect(screen.getAllByTestId('captures-folder')).toHaveLength(3);
    expect(screen.getByTestId('captures-folders').textContent).not.toMatch(/\//);
  });
  it('4477ef6: any radio name shows as the core gives it, with the service and the stream', async () => {
    const core = stub();
    core.radio.captures = core.radio.captures.map((c) => ({ ...c, source: c.source === 'ft897d' ? 'draws857' : c.source }));
    setup({ layer: 'station', screen: 'CAPTURES' }, core);
    await waitFor(() => expect(screen.getByTestId('captures-list').textContent).toMatch(/draws857/));
    const text = screen.getByTestId('captures-list').textContent ?? '';
    expect(text).toMatch(/ft897:PRAC-NET/);
    expect(text).not.toMatch(/ft897d/);
    expect(screen.queryByTestId('captures-no-source')).toBeNull();
  });
  it('sourceText: any non-empty name; "-" for none', () => {
    expect(sourceText('ft897d')).toBe('ft897d');
    expect(sourceText('draws857')).toBe('draws857');
    expect(sourceText(null)).toBe('-');
    expect(sourceText('')).toBe('-');
  });
});

describe('walk defect 15: RADIO\'s clock age is HEALTH\'s', () => {
  it('takes the clock age from station_health, and names the scanner\'s block time apart', () => {
    const now = 2_000_000_000;
    const health = { ok: true, clock: { set_by: 'wwv', wwv: { fix: true, age_s: 27 * 60, stale: false } } };
    expect(radioClockText('wwv', now - 31 * 60, health, now)).toBe(expectedSheetText('radio.clock.with-block', { set: clockLine(health.clock), ago: agoText(31 * 60) }));
    expect(clockLine(health.clock)).toBe(expectedSheetText('radio.clock.set-wwv', { ago: agoText(27 * 60) }));
    expect(radioClockText('wwv', 0, null, now)).toBe(expectedSheetText('radio.clock.wwv-set'));
    expect(radioClockText('host', 0, health, now)).toBe(expectedSheetText('radio.clock.host'));
  });
});

describe('RADIO acts (the yes, run directly)', () => {
  const captured = (): { specs: ConfirmSpec[]; ask: (s: ConfirmSpec) => void } => {
    const specs: ConfirmSpec[] = [];
    return { specs, ask: (s) => specs.push(s) };
  };
  it('record: the check reads the plan; the act orders it', async () => {
    const core = stub();
    const api = makeApi(new StubTransport(core, 0));
    const { specs, ask } = captured();
    askRecord(ask, api, 'PRAC-D', 60, () => undefined);
    expect(await specs[0].check!()).toEqual({ ok: true });
    expect((specs[0].lines as () => string[])().join(' ')).toContain(expectedSheetText('radio.record.line1', { channel: 'PRAC-D', plan: 'day', seconds: 60 }));
    expect(await specs[0].act!()).toEqual({ text: expectedSheetText('radio.record.done', { channel: 'PRAC-D', seconds: 60, window: 3 }) });
    expect(core.radio.orders).toEqual(['record PRAC-D 60']);
  });
  it('no plan order: the scan plan comes from the service tables, and the core refuses scanner_plan', async () => {
    const core = stub();
    expect(core.handle({ cmd: 'scanner_plan', name: 'night' })).toMatchObject({ ok: false, error: 'the scan plan comes from the service tables' });
    expect(core.radio.orders).toEqual([]);
  });
  it('with no scanner, the check refuses before a question opens', async () => {
    const core = stub();
    core.radio.socket = false;
    const { specs, ask } = captured();
    askRecord(ask, makeApi(new StubTransport(core, 0)), 'PRAC-A', 10, () => undefined);
    expect(await specs[0].check!()).toMatchObject({ ok: false, text: expectedSheetText('radio.record.no-scanner', { refused: expectedSheetText('radio.record.refused'), why: 'no scanner socket is set (link-socket)' }) });
  });
  it('typed orders: a dial is never taken, only a name', () => {
    expect(parseRecord('PRAC-A 120')).toEqual({ ok: true, channel: 'PRAC-A', seconds: 120 });
    expect(parseRecord('1234.5 60')).toMatchObject({ ok: false, why: expect.stringMatching(/by its name/) });
    expect(parseRecord('PRAC-A 901').ok).toBe(false);
    expect(parseHold('2', 3)).toEqual({ ok: true, window: 2 });
    expect(parseHold('2 0', 3).ok).toBe(false);
  });
});

describe('CALLS', () => {
  it('shows INCOMING and every call newest first, by channel name', async () => {
    setup({ layer: 'station', screen: 'CALLS' });
    await waitFor(() => expect(screen.getByTestId('calls-incoming').textContent).toMatch(slotPattern(expectedSheetText('calls-incoming', { caller: 'AAM492', called: 'AAM491', channel: 'PRAC-A', quality: '\u0000', ago: '\u0000' }), '.+')));
    expect(screen.getByTestId('calls-list-row-0').textContent).toContain('PRAC-AAAM492AAM491' + expectedSheetText('calls.kind.call'));
    expect(screen.getByTestId('calls-list-row-1').textContent).toMatch(/PRACTICE NET AT 1900Z/);
    expect(screen.getAllByTestId(/^calls-list-row-/)).toHaveLength(5);
  });
  it('Enter shows the picked call in full; / filters by station; s opens HEARD', async () => {
    setup({ layer: 'station', screen: 'CALLS' });
    await screen.findByTestId('calls-list-row-0');
    key('ArrowDown'); // selects the first
    key('ArrowDown');
    key('ArrowDown');
    key('Enter');
    expect(screen.getByTestId('calls-detail-title').textContent).toBe(expectedSheetText('calls-detail-title', {
      kind: expectedSheetText('calls.kind.sounding'), caller: 'AAM493',
    }));
    key('/');
    fireEvent.change(screen.getByTestId('calls-filter'), { target: { value: 'aam494' } });
    expect(screen.getAllByTestId(/^calls-list-row-/)).toHaveLength(2);
    // #28 item 5: one Esc, in the box, closes it (the bar's Done); the filter stays and the keys work.
    expect(document.activeElement).toBe(screen.getByTestId('calls-filter'));
    fireEvent.keyDown(screen.getByTestId('calls-filter'), { key: 'Escape' });
    await waitFor(() => expect(screen.getByTestId('action-s')).toBeTruthy());
    expect(document.activeElement).not.toBe(screen.getByTestId('calls-filter'));
    expect(screen.getAllByTestId(/^calls-list-row-/)).toHaveLength(2);
    key('g');
    await waitFor(() => expect(help()).toBe(expectedSheetText('read-again.ok', { what: expectedSheetText('radio.again.calls') })));
    key('s');
    expect(id()).toBe('HEARD');
  });
  it('reads only', async () => {
    const { core } = setup({ layer: 'station', screen: 'CALLS' });
    await screen.findByTestId('calls-list-row-0');
    expect(changes(core)).toEqual([]);
  });
});

describe('HEARD', () => {
  it('lists stations most recent first, favourites starred with their name; one not heard last', async () => {
    setup({ layer: 'station', screen: 'HEARD' });
    await screen.findByTestId('heard-list-row-0');
    // Last heard in the profile's form (Task 1.12): the age in classic; in new the time, with the age as the hover.
    const asTime = sheet().formats['radio-heard-form'] === 'time';
    expect(screen.getByTestId('heard-list-row-0').textContent).toMatch(asTime ? /^\*AAM492Net Control\d{2}:\d{2}ZPRAC-A/ : /^\*AAM492Net Control\d+ s agoPRAC-A/);
    const lastHeard = screen.getByTestId('heard-list-row-0').querySelectorAll('td')[3];
    if (asTime) expect(lastHeard.getAttribute('title')).toMatch(/^\d+ s ago$/);
    else expect(lastHeard.hasAttribute('title')).toBe(false);
    expect(screen.getByTestId('heard-list-row-4').textContent).toContain('*AAM499Alternate NCS' + expectedSheetText('heard-list.never'));
    expect(screen.getByTestId('heard-source').textContent).toContain(expectedSheetText('heard-source.word-log'));
  });
  it('f shows the favourites only; Enter opens CALLS on the station; nothing edits the favourites', async () => {
    const { core } = setup({ layer: 'station', screen: 'HEARD' });
    await screen.findByTestId('heard-list-row-0');
    key('f');
    expect(screen.getAllByTestId(/^heard-list-row-/)).toHaveLength(2);
    key('ArrowDown');
    key('Enter');
    expect(id()).toBe('CALLS');
    await waitFor(() => expect((screen.getByTestId('calls-filter') as HTMLInputElement).value).toBe('AAM492'));
    expect(screen.getAllByTestId(/^calls-list-row-/)).toHaveLength(2);
    expect(changes(core)).toEqual([]);
  });
});

describe('HEALTH', () => {
  it('shows the clock, GPS, health check, engine, scanner log and radio', async () => {
    setup({ layer: 'station', screen: 'HEALTH' });
    await screen.findByTestId('health-table');
    expect(screen.getByTestId('health-clock').textContent).toContain(expectedSheetText('radio.clock.set-wwv', { ago: agoText(600) }));
    expect(screen.getByTestId('health-gps').textContent).toContain(expectedSheetText('radio.gps.line', { fix: expectedSheetText('radio.gps.fix'), sats: 9, source: 'pps', stale: '' }));
    expect(screen.getByTestId('health-check').textContent).toContain(expectedSheetText('radio.health.none'));
    expect(screen.getByTestId('health-engine').textContent).toContain(expectedSheetText('radio.engine.connected'));
    expect(screen.getByTestId('health-scanlog').textContent).toMatch(/RUNNING since/);
    // 4477ef6: one row per radio of the controller's table (radio_table.radios); the old `radio` row is not drawn beside it.
    expect(screen.queryByTestId('health-radio')).toBeNull();
    expect(screen.getByTestId('health-radios')).toBeTruthy();
    expect(screen.getByTestId('radio-radio-ft897d-channel').textContent).toBe('PRAC-NET:2');
    expect(screen.getByTestId('radio-radio-rsp2-mode').textContent).toMatch(/no mode is read/);
  });
  it('radio_table: a station of other radios (no rsp2, no ft897) draws its own rows, whatever their names', async () => {
    const core = stub();
    core.rx.radios = [{ ...core.rx.radios[0], radio: 'draws857', channel: 'PRAC-A', state: 'parked' }];
    setup({ layer: 'station', screen: 'HEALTH' }, core);
    await screen.findByTestId('health-radios');
    expect(screen.getByTestId('radio-radio-draws857-channel').textContent).toBe('PRAC-A');
    expect(screen.queryByTestId('radio-radio-rsp2-channel')).toBeNull();
    expect(screen.getByTestId('screen-HEALTH').textContent).not.toMatch(/rsp2|ft897/i);
  });
  it('radio_table: no row yet says why; a core without radio_table keeps the one-release radio row', async () => {
    const core = stub();
    core.rx.radios = [];
    core.rx.radiosWhy = 'no controller-socket is set';
    setup({ layer: 'station', screen: 'HEALTH' }, core);
    await waitFor(() => expect(screen.getByTestId('radio-radios-why').textContent).toMatch(/no controller-socket is set/));
    cleanup();
    const old = stub();
    old.radio.radioTableServed = false;
    setup({ layer: 'station', screen: 'HEALTH' }, old);
    await screen.findByTestId('health-table');
    expect(screen.queryByTestId('health-radios')).toBeNull();
    expect(screen.getByTestId('health-radio').textContent).toMatch(/ft897d, rsp2/);
  });
  it('a clock not set, a problem, an engine not connected are shown as faults', async () => {
    const core = stub();
    core.radio.health.wwvFixAge = null;
    core.radio.health.gps = false;
    core.radio.health.healthState = 'warn';
    core.radio.health.problems = ['disk 91% full'];
    core.radio.health.engineConnected = false;
    setup({ layer: 'station', screen: 'HEALTH' }, core);
    await screen.findByTestId('health-table');
    expect(screen.getByTestId('health-clock').textContent).toContain(expectedSheetText('radio.clock.not-set'));
    expect(screen.getByTestId('health-check').textContent).toContain(expectedSheetText('radio.health.problem', { problem: 'disk 91% full' }));
    expect(screen.getByTestId('health-engine').textContent).toContain(expectedSheetText('radio.engine.disconnected'));
    expect(clockLine({ set_by: 'wwv', wwv: { age_s: 9 * 3600, stale: true } })).toBe(expectedSheetText('radio.clock.set-wwv.stale', { ago: agoText(9 * 3600) }));
  });
});

describe('CAPTURES', () => {
  it('lists the recordings newest first, an open one as OPEN; the file name is never shown', async () => {
    const { core } = setup({ layer: 'station', screen: 'CAPTURES' });
    await screen.findByTestId('captures-list-row-0');
    expect(screen.getByTestId('captures-list-row-0').textContent).toContain(expectedSheetText('captures-list.open') + expectedSheetText('captures-list.why.open'));
    const capture = screen.getByTestId('captures-list-row-1').textContent;
    expect(capture).toContain('PRAC-A');
    expect(capture).toContain(expectedSheetText('captures-list.decoded.bursts', { n: 1 }));
    expect(bodyText()).not.toMatch(/PRACTICE/);
    // Playback is ruled in (2026-11-25): A plays and S stops; the opaque id is never drawn.
    expect(screen.getByTestId('action-A').textContent).toContain(keyWords('radio-CAPTURES', 'play').label);
    expect(screen.getByTestId('action-t').textContent).toContain(keyWords('radio-CAPTURES', 'stop').label);
    expect(bodyText()).not.toMatch(/cap\d/);
    expect(changes(core)).toEqual([]);
  });
  it('the name gives only its leading time stamp', () => {
    expect(nameTime('20261125T182647Z_ANYTHING')).toBe(Date.UTC(2026, 10, 25, 18, 26, 47) / 1000);
    expect(nameTime('garbage')).toBeNull();
    const rows = captureRows({ captures: [{ name: '20261125T182647Z_ANYTHING', size: 1, open: true }] });
    expect(rows[0]).not.toHaveProperty('name');
    expect(JSON.stringify(rows)).not.toMatch(/ANYTHING/);
  });
});

describe('the shared helpers', () => {
  it('ages, channels, the store line, the call filter', () => {
    expect(agoText(20)).toBe(fmt('radio-ago-s', { n: 20 }));
    expect(agoText(900)).toBe(fmt('radio-ago-min', { n: 15 }));
    expect(agoText(null)).toBe('-');
    expect(channelText('')).toBe('-');
    expect(storeLine({ ok: true, store: { mounted: true } })).toBeNull();
    expect(storeLine({ ok: true })).toBeNull();
    expect(storeLine({ ok: true, store: { mounted: false, why: 'x' } })).toBe(expectedSheetText('radio.store.not-mounted.why', { why: 'x' }));
    const rows = txRows({ transmissions: [{ caller: 'AAM492', called: ['AAM491'] }, { caller: 'AAM495', called: [] }] });
    expect(rows.filter((t) => txMatches(t, '491')).map((t) => t.caller)).toEqual(['AAM492']);
  });
});

describe('the status strip (80f5721 status)', () => {
  it('shows in, acked and no-receipt counts, the next net, and the scanner', async () => {
    const { core } = setup();
    await waitFor(() => expect(screen.getByTestId('st-counts').textContent).toBe([
      expectedSheetText('strip.counts-in', { n: 3 }),
      expectedSheetText('strip.counts-acked', { n: 0 }),
      expectedSheetText('strip.counts-no-ack', { n: 0 }),
    ].join(expectedSheetText('strip.counts-sep'))));
    expect(screen.getByTestId('st-net').textContent).toMatch(slotPattern(expectedSheetText('strip.net-next-at', { name: 'PRACTICE NET', at: '\u0000' }), '\\d{2}:\\d{2}Z'));
    expect(screen.getByTestId('st-scanner').textContent).toBe(expectedSheetText('strip.scanning'));
    act(() => {
      core.net = 'NET-7';
      core.practiceDecodes();
    });
    await waitFor(() => expect(screen.getByTestId('st-net').textContent).toBe(expectedSheetText('strip.net-open', { net: 'NET-7' })), { timeout: 3000 });
    await waitFor(() => expect(screen.getByTestId('st-counts').textContent).toBe([
      expectedSheetText('strip.counts-in', { n: 3 }),
      expectedSheetText('strip.counts-acked', { n: 0 }),
      expectedSheetText('strip.counts-no-ack', { n: 0 }),
    ].join(expectedSheetText('strip.counts-sep'))));
  });
});
