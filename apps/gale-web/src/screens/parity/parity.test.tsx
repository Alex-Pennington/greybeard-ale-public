// gale-term parity, the main screen and frame (A1-A10) against the stub core: the header's state
// word, the start screen's panels, the status strip's radio parts, DETAILS, SETTINGS, HELP and
// NO-DATA. Every one of them only reads.
import { t as expectedSheetText, t } from '../../sheet';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { App } from '../../App';
import { StubCore, StubTransport } from '../../core/stub';
import { CHANGING } from '../../core/calls';
import type { FrameState } from '../../state/frame';
import { forgetRemembered } from '../msg/MsgList';
import { noDataWhy, radioState, stripParts } from '../../frame/radio-state';
import { contactRows, contactText, incomingPanel, logLineText, receivedRows, signalParts } from '../main/panels';
import { notServedByCore, setNoFile, settingRows } from './Settings';
import { stateLegend } from './Help';
import { agoText, heardText } from '../radio/common';

const holdWhy = () => t('rstate.holding-window', { window: 2 }) + t('rstate.hold-left', { s: 300 });
const clockStrip = () => t('strip.clock-wwv', { age: t('rstate.age-min', { n: 10 }) });
const channelStrip = () => t('sig-ch.window', { name: 'PRAC-A', more: t('sig-ch.more', { n: 1 }), window: 1, windows: 3 });
const sinadStrip = (quality: string) => t('sig-sinad', { quality });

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
const changes = (core: StubCore) => core.calls.filter((c) => (CHANGING as readonly string[]).includes(c.cmd));
const bodyText = () => document.body.textContent ?? '';

describe('the state word (gale_term.py:1385-1431)', () => {
  const ok = (r: Record<string, unknown>) => ({ ok: true, ...r });
  it('No data beats Incoming beats Hold beats Scanning beats No radio beats Idle', () => {
    const store = { store: { root: '/srv/x', mounted: false, why: 'the store drive is not mounted on /srv/x' } };
    expect(radioState(ok({ view: 'incoming', reachable: true, ...store }), null).word).toBe('No data');
    expect(radioState(ok({ view: 'incoming', reachable: true, incoming: { caller: 'AAM492', channel: 'PRAC-A' } }), null)).toMatchObject({ word: 'Incoming', why: t('rstate.call-from', { caller: 'AAM492', channel: 'PRAC-A' }) });
    expect(radioState(ok({ view: 'hold', reachable: true, scanner: { window: 2, hold: { window: 2, left_s: 300 } } }), null)).toMatchObject({ word: 'Hold', why: holdWhy() });
    expect(radioState(ok({ view: 'recording', reachable: true, scanner: { hold: { window: 1 } } }), null).word).toBe('Hold');
    expect(radioState(ok({ view: 'scanning', reachable: true }), null).word).toBe('Scanning');
    const noRadio = ok({ radio: { available: true, radio: 'no radio', why: 'no RSP2 on USB' }, scanner_log: { available: true, state: 'stopped' } });
    expect(radioState(ok({ view: 'no scanner', source: false }), noRadio)).toMatchObject({ word: 'No radio', why: 'no RSP2 on USB' });
    expect(radioState(ok({ view: 'no scanner', source: false, why: 'no scanner socket is set' }), ok({})).word).toBe('Idle');
  });
  it('the scanner log or the engine count as up without the socket, as gale-term reads them', () => {
    const none = { ok: true, view: 'no scanner', source: false };
    expect(radioState(none, { ok: true, scanner_log: { available: true, state: 'running' } })).toMatchObject({ word: 'Scanning', why: expectedSheetText('rstate.scanner-log-running') });
    expect(radioState(none, { ok: true, engine: { available: true, connected: true } })).toMatchObject({ word: 'Scanning', why: expectedSheetText('rstate.engine-connected') });
  });
  it('a core with no radio calls is Idle and says so; nothing read yet is no word', () => {
    const no = { ok: false, error: 'unknown cmd scanner_status' };
    expect(radioState(no, { ok: false, error: 'unknown cmd station_health' })).toMatchObject({ word: 'Idle', notServed: true });
    expect(radioState(null, null).word).toBeNull();
    expect(noDataWhy({ ok: true, store: { root: '/r', mounted: true } })).toBeNull();
    // Review B1: never the root, and the core's why only when it holds no path.
    expect(noDataWhy({ ok: true, store: { root: '/srv/s', mounted: false } })).toBe(expectedSheetText('rstate.store-not-mounted'));
    expect(noDataWhy({ ok: true, store: { root: '/srv/s', mounted: false, why: 'not mounted on /srv/s' } })).toBe(expectedSheetText('rstate.store-not-mounted'));
    expect(noDataWhy({ ok: true, store: { root: '/srv/s', mounted: false, writable: false } })).toBe(expectedSheetText('rstate.store-not-writable'));
    expect(noDataWhy({ ok: true, store: { root: '/srv/s', mounted: false, why: 'the drive is not there' } })).toBe('the drive is not there');
  });
  it('names sustained idle CPU load and clears the notice with the next health reply', () => {
    const h = { ok: true, idle_cpu: { process: 'bench-worker' } };
    const strip = (reply: typeof h) => stripParts(reply, radioState(null, reply));
    expect(strip(h)).toContainEqual({ key: 'idle-cpu', text: t('strip.idle-cpu', { process: 'bench-worker' }), bad: true });
    expect(strip({ ok: true, idle_cpu: { process: '' } }).some((p) => p.key === 'idle-cpu')).toBe(false);
  });
  it('the status strip parts: clock, WWV sync, GPS, health, overloads, lost-sample words', () => {
    const h = {
      ok: true,
      clock: { set_by: 'wwv', wwv: { age_s: 600, stale: false, sync_running: true, sync_min: 4 }, gps: { available: true, fresh: true, fix: true, sats: 9 } },
      health: { available: true, state: 'ok', problems: [] },
      scanner_log: { available: true, state: 'running', overloads: 3, restarts: 1 },
      words_last_hour: { available: true, gaps: 2 },
    };
    const parts = stripParts(h, radioState({ ok: true, view: 'scanning', reachable: true }, h));
    expect(parts.map((p) => p.text)).toEqual([
      clockStrip(), t('strip.wwv-sync', { min: 4 }), t('strip.gps-fix-sats', { sats: 9 }),
      t('strip.health', { state: 'ok' }), t('strip.overloads', { n: 4 }), t('strip.gaps', { n: 2 }),
    ]);
    const bad = stripParts({ ok: true, clock: { set_by: 'none', gps: { available: true, fresh: false, age_s: 120 } }, health: { available: false } }, radioState(null, null));
    expect(bad.map((p) => [p.text, p.bad])).toEqual([[expectedSheetText('strip.clock-not-set'), true], [t('strip.gps-stale', { age: t('rstate.age-min', { n: 2 }) }), true], [expectedSheetText('strip.health-no-data'), false]]);
  });
});

describe('the start screen panels (gale_term.py:1432-1446, 1641-1700, 1801-1822)', () => {
  it('Incoming names the caller, the SINAD and the favourite name; AMD is merged into Received', () => {
    const feed = {
      ok: true, own_address_file: true,
      transmissions: [
        { start: NOW - 24, end: NOW - 20, channel: 'PRAC-A', caller: 'AAM492', called: ['AAM491'], kind: 'call', sinad: 16, signal_sinad_score: 24, amd: [] },
        { start: NOW - 605, end: NOW - 600, channel: 'PRAC-A', caller: 'AAM492', called: ['AAM494'], kind: 'call', sinad: 15.3, amd: ['PRACTICE NET AT 1900Z'] },
      ],
      incoming: { caller: 'AAM492', called: ['AAM491'], channel: 'PRAC-A', end: NOW - 20 },
      last_word: { unix: NOW - 20, channel: 'PRAC-A', window: 1, sinad: 16 },
    };
    const heard = { ok: true, stations: [{ address: 'AAM492', name: 'Net Control', favourite: true }] };
    const rs = radioState({ ok: true, view: 'incoming', reachable: true }, null);
    const p = incomingPanel(rs, null, feed, heard, NOW);
    expect(p.title).toBe('Incoming');
    expect(p.rows[0].text).toBe(t('inc-call', { caller: 'AAM492', to: 'AAM491' }));
    expect(p.rows[1].text).toMatch(/PRAC-A, 16\.0\/24, 20 s ago  Net Control$/);
    const inbox = { ok: true, messages: [{ id: 'AAM493-7', from: 'AAM493', prec: 'R', type: 'GENADMIN', created_at: NOW - 300 }, { id: 'DEC-1', from: 'UNKNOWN', unverified: true, created_at: NOW - 900 }] };
    const rows = receivedRows(feed, inbox, NOW);
    expect(rows.map((r) => `${r.source} ${r.from} ${r.what}`)).toEqual(['MSG AAM493 R GENADMIN AAM493-7', 'AMD AAM492 PRACTICE NET AT 1900Z', 'MODEM UNKNOWN ' + t('main-received-nocheck', { id: 'DEC-1' })]);
    expect(logLineText({ ts: 1795600000, id: 'AAM491-3', text: 'queued  ROUTINE\nfor AAM492' })).toMatch(/^\d\d:\d\dZ AAM491-3 queued ROUTINE for AAM492$/);
  });
  it('Scanning shows the window by its channel names; No radio and Idle say why', () => {
    const sc = { ok: true, view: 'scanning', reachable: true, scanner: { state: 'scan', window: 2, windows: 3, channels: ['PRAC-C'] } };
    const p = incomingPanel(radioState(sc, null), sc, null, null, NOW);
    expect(p.title).toBe('Scanning');
    expect(p.rows.map((r) => r.text)).toEqual([expectedSheetText('inc-scanning'), 'window 2/3: PRAC-C']);
    const nr = { ok: true, radio: { radio: 'no radio', why: 'no RSP2 on USB' } };
    expect(incomingPanel(radioState({ ok: true, view: 'no scanner', source: false }, nr), null, null, null, NOW).rows[0].text).toBe('No radio - no RSP2 on USB');
  });
  it('Contacts (docs/gale-term.md "Contacts"): most recent first, last heard and best SINAD, favourites starred, an unheard favourite last', () => {
    const heard = {
      ok: true, source: 'word log',
      stations: [
        { address: 'AAM493', name: '', favourite: false, last_heard: NOW - 3600, best_sinad: 9.25, best_signal_sinad_score: 31 },
        { address: 'AAM499', name: 'Not yet', favourite: true, last_heard: null, best_sinad: null },
        { address: 'AAM492', name: 'Net Control', favourite: true, last_heard: NOW - 120, best_sinad: 16, best_signal_sinad_score: 27 },
        { name: 'no address' },
      ],
    };
    const rows = contactRows(heard);
    expect(rows.map((r) => `${r.favourite ? '*' : ' '}${r.address} ${contactText(r, NOW)} ${r.name}`.trim())).toEqual([
      `*AAM492 ${heardText(NOW - 120, NOW).text}  16.0/27 Net Control`,
      `AAM493 ${heardText(NOW - 3600, NOW).text}  9.3/?`,
      '*AAM499 -  -/? Not yet',
    ]);
    expect(contactRows({ ok: true, stations: [] })).toEqual([]);
    expect(contactRows(null)).toEqual([]);
  });
  it('the signal strip treats a false or missing validity flag and score 31 as unknown', () => {
    for (const score of [
      { signal_sinad_score: 24, signal_sinad_valid: false },
      { signal_sinad_score: 24 },
      { signal_sinad_score: 31, signal_sinad_valid: true },
    ]) {
      const feed = { ok: true, last_word: { sinad: 14.1, ...score } };
      expect(signalParts(null, feed, null)[1]).toMatchObject({ text: 'SINAD 14.1/?', title: 'SINAD 14.1 dB · 141B unknown' });
    }
  });
  it('the signal strip: CH by name, SINAD, SYNC', () => {
    const sc = { ok: true, scanner: { state: 'scan', window: 1, windows: 3, channels: ['PRAC-A', 'PRAC-B'] } };
    const feed = { ok: true, last_word: { sinad: 14.1, channel: 'PRAC-A', signal_sinad_score: 0, signal_sinad_valid: true } };
    const h = { ok: true, clock: { set_by: 'wwv', wwv: { age_s: 600, stale: false } } };
    expect(signalParts(sc, feed, h).map((x) => x.text)).toEqual([channelStrip(), sinadStrip('14.1/0'), t('sig-sync.wwv', { ago: agoText(600), stale: '' })]);
    expect(signalParts({ ok: true, scanner: { state: 'wwv' } }, null, { ok: true, clock: { set_by: 'none' } }).map((x) => x.text)).toEqual([expectedSheetText('sig-ch.wwv'), sinadStrip('-/?'), t('sig-sync.syncing', { min: '' })]);
    expect(signalParts(null, null, null).map((x) => x.text)).toEqual([t('sig-ch'), sinadStrip('-/?'), t('sig-sync')]);
  });
});

describe('the start screen and the frame, in the App', () => {
  it('MAIN: INCOMING in the title bar, the call with its SINAD and name, AMD in Received, the log line, the strip', async () => {
    const { core } = setup();
    core.addLog('practice log line for the start screen');
    await waitFor(() => expect(screen.getByTestId('state-word').textContent).toBe('* INCOMING'));
    await waitFor(() => expect(screen.getByTestId('inc-detail').textContent).toMatch(/PRAC-A, 16\.0\/24, \d+ s ago {2}Net Control$/));
    expect(screen.getByTestId('main-incoming').getAttribute('data-title')).toBe('Incoming');
    await waitFor(() => expect(screen.getAllByTestId('recv-AMD')[0].textContent).toMatch(/AAM492 AMD PRACTICE NET AT 1900Z/));
    await waitFor(() => expect(screen.getAllByTestId('recv-MSG').length).toBeGreaterThan(0));
    await waitFor(() => expect(screen.getByTestId('main-log').textContent).toMatch(/practice log line for the start screen/));
    expect(screen.getByTestId('sig-ch').textContent).toBe(channelStrip());
    await waitFor(() => expect(screen.getByTestId('sig-sinad').textContent).toBe(sinadStrip('16.0/24')));
    await waitFor(() => expect(screen.getByTestId('st-clock').textContent).toBe(clockStrip()));
    expect(screen.getByTestId('st-gps').textContent).toBe(expectedSheetText('strip.gps-fix-sats', { sats: '9' }));
    expect(screen.getByTestId('st-health').textContent).toBe(t('strip.health', { state: 'ok' }));
    expect(screen.getByTestId('st-overloads').textContent).toBe(expectedSheetText('strip.overloads', { n: '3' }));
    expect(screen.getByTestId('st-gaps').textContent).toBe(expectedSheetText('strip.gaps', { n: '2' }));
    expect(bodyText()).not.toMatch(/\b\d{3,5}\.\d{1,3}\b|[kM]Hz/);
    expect(changes(core)).toEqual([]);
  });
  it('MAIN: calls heard that were not to this station show in Contacts, with no AMD and no incoming call', async () => {
    const core = stub();
    core.radio.txs = core.radio.txs.filter((x) => !x.called.includes('AAM491')).map((x) => ({ ...x, amd: [] }));
    setup({}, core);
    await waitFor(() => expect(screen.getByTestId('main-incoming').getAttribute('data-title')).toBe('Scanning'));
    await waitFor(() => expect(screen.getAllByTestId('contact').length).toBeGreaterThan(0));
    expect(screen.getByTestId('main-contacts').textContent).toMatch(/AAM492 .*15\.3\/27/);
    expect(screen.queryAllByTestId('recv-AMD')).toEqual([]);
    expect(bodyText()).not.toMatch(/\b\d{3,5}\.\d{1,3}\b|[kM]Hz/);
    expect(changes(core)).toEqual([]);
  });
  it('MAIN: the Call panel sits under Contacts, inactive, no call in progress (#11), in both layers', async () => {
    for (const layer of ['operate', 'station'] as const) {
      const { core } = setup({ layer });
      await waitFor(() => expect(screen.getByTestId('main-call')).toBeTruthy());
      const contacts = screen.getByTestId('main-contacts');
      const call = screen.getByTestId('main-call');
      expect(contacts.nextElementSibling).toBe(call);
      expect(screen.getByTestId('call-inactive').textContent).toBe(expectedSheetText('call-inactive'));
      // The new profile says "Last call: none" where classic says "no call in progress" (the link is on the strip).
      await waitFor(() => expect(screen.getByTestId('main-last-call').textContent).toBe(expectedSheetText('main-last-call.none')));
      expect(changes(core)).toEqual([]);
      cleanup();
    }
  });
  it('the state word follows the scanner: Hold, Scanning, No radio, Idle', async () => {
    const core = stub();
    core.radio.txs = core.radio.txs.filter((x) => !x.called.includes('AAM491'));
    core.radio.state = 'held';
    core.radio.hold = { window: 2, left_s: 300 };
    setup({}, core);
    await waitFor(() => expect(screen.getByTestId('state-word').getAttribute('data-state')).toBe('Hold'));
    expect(screen.getByTestId('inc-scanning').textContent).toBe(t('inc-scanning.hold', { why: holdWhy() }));
    cleanup();
    const idle = stub();
    idle.radio.socket = false;
    idle.radio.health.scanLog = false;
    idle.radio.health.engineConnected = false;
    idle.radio.health.radio = { radio: 'no radio', why: 'no RSP2 on USB' };
    setup({}, idle);
    await waitFor(() => expect(screen.getByTestId('state-word').getAttribute('data-state')).toBe('No radio'));
    expect(screen.getByTestId('inc-noradio').textContent).toBe('No radio - no RSP2 on USB');
  });
  it('n opens DETAILS from the start screen in either layer, and a click on the state word does too', async () => {
    const { core } = setup();
    key('n');
    expect(id()).toBe('DETAILS');
    await waitFor(() => expect(screen.getByTestId('details-clock').textContent).toMatch(/set by WWV/));
    await waitFor(() => expect(screen.getByTestId('details-calls').textContent).toMatch(/AAM492 -> AAM491 PRAC-A 16\.0 dB/));
    await waitFor(() => expect(screen.getByTestId('details-lqa').textContent).toMatch(/\* AAM492 16\.0 dB/));
    expect(screen.queryByTestId('action-h')).toBeNull(); // Operate: the full screens are Station setup
    key('Escape');
    key('F8');
    key('n');
    key('h');
    expect(id()).toBe('HEALTH');
    key('q');
    await waitFor(() => expect(screen.getByTestId('state-word')).toBeTruthy());
    fireEvent.click(screen.getByTestId('state-word'));
    expect(id()).toBe('DETAILS');
    expect(changes(core)).toEqual([]);
  });
  it('DETAILS (new profile): what this box runs with is read only, each line the core does not serve says so', async () => {
    const { core } = setup({ layer: 'station' });
    key('n');
    expect(id()).toBe('DETAILS');
    await waitFor(() => expect(screen.getByTestId('set-words').textContent).toBe(t('set-words.label') + t('set.set')));
    // Review B1: no path, socket, plan file name or store root in the table.
    expect(screen.getByTestId('settings-table').textContent).not.toMatch(/\//);
    expect(screen.getByTestId('settings-table').textContent).not.toMatch(/words-2026|day\b|scan\.plan/);
    // 4477ef6: the Audio device row is gone (the core will not serve it); the rows the core serves are drawn.
    expect(screen.queryByTestId('set-audio')).toBeNull();
    expect(screen.getByTestId('set-own_addresses').textContent).toMatch(/Own addresses.*station AAM491/);
    expect(screen.getByTestId('set-own_addresses').getAttribute('data-served')).toBe('true');
    expect(screen.getByTestId('set-stale').textContent).toMatch(/Stale after.*clock 8 h 0 min, GPS 10 s, health 15 min, engine 60 s, scanner 2 min/);
    expect(screen.getByTestId('set-send_queue').textContent).toBe(t('set-send_queue.label') + t('set-send_queue.there'));
    expect(screen.getByTestId('set-plan_labels').textContent).toBe(t('set-plan_labels.label') + t('set-plan_labels.count', { n: 12 }));
    expect(screen.getByTestId('set-favourite_count').textContent).toMatch(/2 station\(s\)/);
    expect(screen.getByTestId('set-route').textContent).toMatch(/Send route/);
    expect(screen.getByTestId('screen-DETAILS').querySelectorAll('input, textarea, select')).toHaveLength(0);
    expect(changes(core)).toEqual([]);
  });
  it('settingRows: a source is set, not set or not served, never its path (review B1)', () => {
    const full = settingRows({
      status: { station: 'AAM491', modem: 'loopback', link: { source: 'ale-scan', socket: '/run/user/1000/ale-scan.sock', plan: 'day.plan' }, cap: { room: 3, per_hour: 12 } },
      feed: { ok: true, source: 'words-20261125.jsonl', own_address_file: true, store: { root: '/srv/store', mounted: true } },
      heard: { ok: true, source: 'lqa', favourites_file: true, stations: [] },
      health: { ok: true, sources: { wwv_dir: '/var/lib/gale/wwv', gps: '', health: 'health.json' } },
      captures: { ok: true, available: false, why: 'no folder /srv/store/captures' },
    });
    for (const r of full) expect(r.value, r.key).not.toMatch(/\/|ale-scan|day\.plan|words-2026|health\.json|srv/);
    const v = Object.fromEntries(full.map((r) => [r.key, r.value]));
    expect(v).toMatchObject({ control: t('set.set'), plan: t('set.set'), words: t('set.set'), wwv_dir: t('set.set'), gps: t('set.not-set'), health: t('set.set'), captures: t('set.not-set'), store: expectedSheetText('set-store.mounted'), own_address: t('set.set'), favourites: t('set.set'), lqa: t('set.set') });
    expect(v.audio).toBeUndefined();
    const rows = settingRows({ status: null, feed: null, heard: null, health: null, captures: null });
    expect(rows.filter((r) => !r.served).map((r) => r.key)).toEqual(expect.arrayContaining(['own_address', 'own_addresses', 'send_queue', 'stale', 'plan_labels', 'wwv_dir', 'plan', 'captures']));
  });
  it('settingRows (4477ef6): own addresses, stale after, send queue and scan plan labels are drawn from what the core serves, never a path', () => {
    const rows = settingRows({
      status: null, heard: null, captures: null,
      feed: { ok: true, own_addresses: [{ service: null, file: true, addresses: ['AAM491'] }, { service: 'alpha', file: true, addresses: ['AAM491', 'AAM492'] }, { service: 'beta', file: false, addresses: [] }] },
      health: { ok: true, stale_after: { clock_s: 28800, gps_s: 10, health_s: 900, engine_s: 60, scanner_s: 120 }, send_queue: { available: false, why: 'this station\'s link has no send queue folder' }, scan_plan: { available: true, labels: 7 }, sources: {} },
    });
    const v = Object.fromEntries(rows.map((r) => [r.key, r]));
    expect(v.own_addresses).toMatchObject({ value: 'station AAM491; alpha AAM491, AAM492; beta no file', served: true });
    expect(v.stale.value).toBe('clock 8 h 0 min, GPS 10 s, health 15 min, engine 60 s, scanner 2 min');
    expect(v.send_queue).toMatchObject({ value: t('radio.not-available', { why: "this station's link has no send queue folder" }), served: true });
    expect(v.plan_labels.value).toBe(t('set-plan_labels.count', { n: 7 }));
    expect(v.audio).toBeUndefined();
    // A core before 4477ef6 serves none of them, and each says so.
    const old = settingRows({ status: null, heard: null, captures: null, feed: { ok: true }, health: { ok: true, sources: {} } });
    for (const k of ['own_addresses', 'stale', 'send_queue', 'plan_labels']) expect(old.find((r) => r.key === k)).toMatchObject({ value: notServedByCore(), served: false });
  });
  it('MAIN\'s Scanning panel lists the own addresses the core serves (word_feed own_addresses)', async () => {
    const core = stub();
    core.radio.txs = core.radio.txs.filter((x) => !x.called.includes('AAM491'));
    setup({}, core);
    await waitFor(() => expect(screen.getByTestId('inc-own').textContent).toMatch(new RegExp(t('inc-own', { addresses: '\u0000' }).split('\u0000').map((part) => part.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('.*AAM491.*'))));
    expect(screen.getByTestId('inc-own').textContent).not.toMatch(/the addresses are not served/);
  });
  it('MAIN: a core that does not serve own_addresses keeps the older line', async () => {
    const core = stub();
    core.radio.ownAddressesServed = false;
    core.radio.txs = core.radio.txs.filter((x) => !x.called.includes('AAM491'));
    setup({}, core);
    await waitFor(() => expect(screen.getByTestId('inc-own').textContent).toBe(t('inc-own.set')));
  });
  it('settingRows: a source set with no file says so, as HEALTH does (walk defect 12)', () => {
    const rows = settingRows({
      status: null, feed: null, heard: null, captures: null,
      health: { ok: true, sources: { gps: 'gps/status.json', radio: 'radio.json', health: 'health.json' },
        clock: { gps: { available: false, why: 'no file' } }, radio: { available: false, why: 'no file' }, health: { available: true } },
    });
    const v = Object.fromEntries(rows.map((r) => [r.key, r.value]));
    expect(v).toMatchObject({ gps: setNoFile(), radio: setNoFile(), health: 'set' });
  });
  it('Shift+F1 opens HELP from any screen, with that screen\'s keys and the state legend', () => {
    setup({ layer: 'station', screen: 'RADIO' });
    key('F1', { shiftKey: true });
    expect(id()).toBe('HELP');
    expect(screen.getByTestId('help-from').textContent).toBe(t('help-from', { screen: t('screen-RADIO') }));
    expect(screen.getByTestId('help-own').textContent).toMatch(/hHold/);
    for (const [w] of stateLegend()) expect(screen.getByTestId('help-states').textContent).toContain(w.toUpperCase());
    expect(screen.getByTestId('help-frame').textContent).toMatch(/Shift\+F1/);
    key('Escape');
    expect(id()).toBe('RADIO');
    // In a field too.
    key('q');
    key('F8');
    key('c');
    expect(id()).toBe('MSG-COMPOSE');
    fireEvent.keyDown(screen.getByTestId('f-to_station'), { key: 'F1', shiftKey: true });
    expect(id()).toBe('HELP');
    expect(screen.getByTestId('help-own').textContent).toMatch(/Ctrl\+EnterSend/);
  });
  it('No data: the band on every screen, and the full-screen form opens from the start screen', async () => {
    const core = stub();
    core.radio.storeMounted = false;
    setup({}, core);
    await waitFor(() => expect(id()).toBe('NO-DATA'));
    // Review B1: the store root is never shown, nor a reason that holds a path.
    expect(screen.getByTestId('nodata-why').textContent).toBe(expectedSheetText('rstate.store-not-mounted'));
    expect(document.body.textContent).not.toMatch(/practice-store/);
    expect(screen.getByTestId('state-word').textContent).toBe(expectedSheetText('no-data-title'));
    key('Enter');
    expect(id()).toBe('MAIN');
    key('o');
    expect(id()).toBe('MSG-OUTBOX');
    expect(screen.getByTestId('nodata-band').textContent).toBe(t('band.no-data', { why: t('rstate.store-not-mounted') }));
    fireEvent.click(screen.getByTestId('nodata-band'));
    expect(id()).toBe('NO-DATA');
    // Not opened by itself from another screen: nothing typed there is lost.
    core.radio.storeMounted = true;
    await waitFor(() => expect(screen.queryByTestId('nodata-band')).toBeNull(), { timeout: 8000 });
  }, 15_000);
});
