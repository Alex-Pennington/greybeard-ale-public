// Stage 3, "Both stations" (Application layer): every screen against two station profiles from the
// stub core. The default profile has a transmit radio and a scanner radio, a tuner, gale-key and a
// WWV and GPS clock. The head profile (`headProfile()`) has one radio that transmits and receives,
// keys itself, and no scanner, tuner, clock source or gale-key; the core says each part is not
// fitted. Nothing above the Data link may care which radio is fitted, so each assertion is on what
// the core said. Radio names here are the stub's fixtures.
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { App } from '../App';
import { StubCore, StubTransport } from '../core/stub';
import { makeApi } from '../core/api';
import type { FrameState } from '../state/frame';
import { forgetRemembered } from './msg/MsgList';
import { t } from '../sheet';

afterEach(() => {
  cleanup();
  forgetRemembered();
});

const NOW = Math.floor(Date.now() / 1000);
type Profile = 'default' | 'head';
function stub(profile: Profile): StubCore {
  const c = new StubCore();
  c.radio.now = () => NOW;
  c.radio.practice();
  c.rx.now = () => NOW;
  c.rx.practice();
  if (profile === 'head') c.headProfile();
  return c;
}
function setup(profile: Profile, initial: Partial<FrameState> = {}) {
  const core = stub(profile);
  render(<App transport={new StubTransport(core, 0)} initial={{ screen: 'MAIN', layer: 'station', ...initial }} />);
  return core;
}
const key = (k: string) => fireEvent.keyDown(window, { key: k });
const text = (id: string) => screen.getByTestId(id).textContent ?? '';

const noScannerReason = "no scanner is fitted: the station controller's radio table has no receiver that scans";

describe.each<Profile>(['default', 'head'])('RADIO, profile %s', (profile) => {
  it('draws one row per radios[] entry with the core\'s role, and the scanner part only with a scanner', async () => {
    setup(profile, { screen: 'RADIO' });
    if (profile === 'head') {
      await waitFor(() => expect(text('radio-radio-draws857-name')).toBe('DRAWS857 (transmit and receive; keyed by draws-send)'));
      expect(screen.getAllByTestId(/^radio-radio-[a-z0-9]+$/)).toHaveLength(1);
      expect(text('radio-no-scanner')).toBe(t('radio-no-scanner', { why: noScannerReason }));
      for (const k of ['h', 'H', 'r', 'c', 'T']) expect(screen.queryByTestId(`action-${k}`)).toBeNull();
      expect(screen.getByTestId('action-g')).toBeTruthy();
      for (const t of ['radio-view', 'radio-state', 'radio-receivers', 'radio-not-served', 'radio-error']) expect(screen.queryByTestId(t)).toBeNull();
    } else {
      await waitFor(() => expect(screen.getByTestId('radio-view')).toBeTruthy());
      expect(screen.getAllByTestId(/^radio-radio-[a-z0-9]+$/)).toHaveLength(2);
      expect(text('radio-radio-ft897d-name')).toBe('FT897D (transmit and receive; keyed by gale-key)');
      expect(text('radio-radio-rsp2-name')).toBe('RSP2 (receive; scans)');
      expect(screen.queryByTestId('radio-no-scanner')).toBeNull();
      for (const k of ['h', 'H', 'r', 'c']) expect(screen.getByTestId(`action-${k}`)).toBeTruthy();
    }
  });
});

describe.each<Profile>(['default', 'head'])('TUNER, profile %s', (profile) => {
  it('is on the rail only where a tuner is fitted; without one the screen says so and has no tuner key', async () => {
    setup(profile);
    await waitFor(() => expect(screen.getByTestId('rail-RADIO')).toBeTruthy());
    if (profile === 'head') {
      await waitFor(() => expect(screen.queryByTestId('rail-TUNER')).toBeNull());
      cleanup();
      setup(profile, { screen: 'TUNER' });
      await waitFor(() => expect(text('tuner-not-fitted')).toBe(t('tuner-not-fitted', { why: 'no tuner is fitted: no tuner socket is set' })));
      for (const k of ['r', 'b', '1', '2', 's', 't']) expect(screen.queryByTestId(`action-${k}`)).toBeNull();
      expect(screen.queryByTestId('tuner-body')).toBeNull();
    } else {
      await waitFor(() => expect(screen.getByTestId('rail-TUNER')).toBeTruthy());
    }
  });
});

describe.each<Profile>(['default', 'head'])('STATION and SETTINGS keying, profile %s', (profile) => {
  it('gale-key lines only where the station keys through gale-key; else how it keys, from the radio table', async () => {
    setup(profile, { screen: 'STATION' });
    if (profile === 'head') {
      await waitFor(() => expect(text('station-keying-words')).toBe(t('fit.keying-no-key-ptt', { who: 'draws857', ptt: 'draws-send' })));
      expect(screen.queryByTestId('station-keying')).toBeNull();
    } else {
      await waitFor(() => expect(screen.getByTestId('station-keying')).toBeTruthy());
      expect(screen.queryByTestId('station-keying-how')).toBeNull();
    }
  });
  it('SETTINGS has the PTT line and the CAT keying rows only with gale-key', async () => {
    setup(profile, { screen: 'SETTINGS' });
    await waitFor(() => expect(screen.getByTestId('settings-rows')).toBeTruthy());
    if (profile === 'head') {
      await waitFor(() => expect(screen.getByTestId('settings-keying')).toBeTruthy());
      expect(text('settings-rows')).not.toMatch(/PTT line|Key by CAT command/);
    } else {
      expect(text('settings-rows')).toMatch(/PTT line/);
      expect(text('settings-rows')).toContain('Key by CAT command');
      expect(screen.queryByTestId('settings-keying')).toBeNull();
    }
  });
});

describe.each<Profile>(['default', 'head'])('the status strip, profile %s', (profile) => {
  it('draws the scanner, clock, GPS and gale-key items only where they are fitted, and none is red when not', async () => {
    setup(profile);
    await waitFor(() => expect(screen.getByTestId('st-core')).toBeTruthy());
    await waitFor(() => expect(screen.getByTestId('st-health')).toBeTruthy());
    const ids = ['st-scanner', 'st-clock', 'st-gps', 'st-gale-key', 'st-tuner'];
    await waitFor(() => expect(ids.map((i) => screen.queryByTestId(i) !== null)).toEqual(profile === 'head' ? [false, false, false, false, false] : [true, true, true, true, true]));
    if (profile === 'head') expect(text('status-strip')).not.toMatch(/not fitted|NOT ANSWERING|clock not set/);
  });
});

describe.each<Profile>(['default', 'head'])('RX LOG, CAPTURES, MAIN, profile %s', (profile) => {
  it('RX LOG draws the streams the core\'s log names', async () => {
    setup(profile, { screen: 'RX-LOG' });
    await waitFor(() => expect(screen.getAllByTestId(/^rxlog-list-row-\d+$/).length).toBeGreaterThan(0));
    const rows = screen.getAllByTestId(/^rxlog-list-row-\d+$/).map((r) => r.textContent ?? '');
    if (profile === 'head') {
      // The recorder heads its streams `ft897`; the core names the radio and shows its own name on each line.
      expect(rows.every((r) => r.includes('draws857:PRAC-NET') && !r.includes('ft897'))).toBe(true);
      key('s');
      await waitFor(() => expect(text('screen-RX-LOG')).toMatch(/Stream: draws857/));
    } else {
      expect(rows.some((r) => r.includes('rsp2:scan:1'))).toBe(true);
      expect(rows.some((r) => r.includes('ft897d:PRAC-NET'))).toBe(true);
      expect(rows.some((r) => r.includes('ft897:PRAC-NET'))).toBe(false);
    }
  });
  it('CAPTURES names each recording\'s radio from the core', async () => {
    setup(profile, { screen: 'CAPTURES' });
    await waitFor(() => expect(screen.getAllByRole('row').length).toBeGreaterThan(1));
    const t = text('screen-CAPTURES');
    if (profile === 'head') {
      expect(t).toMatch(/draws857/);
      expect(t).not.toMatch(/rsp2|ft897d/);
    } else expect(t).toMatch(/rsp2/);
  });
  it('MAIN has one strip line per radio in the controller\'s table', async () => {
    setup(profile);
    const names = profile === 'head' ? ['draws857'] : ['ft897d', 'rsp2'];
    await waitFor(() => expect(names.every((n) => screen.queryByTestId(`main-rx-${n}`) !== null)).toBe(true));
    expect(screen.queryAllByTestId(/^main-rx-[a-z0-9]+$/).filter((e) => e.getAttribute('data-testid') !== 'main-rx-none')).toHaveLength(names.length);
  });
});

describe.each<Profile>(['default', 'head'])('HEALTH and DETAILS, profile %s', (profile) => {
  it('HEALTH has the clock, WWV, GPS, engine and scanner log rows only for the parts that are fitted', async () => {
    setup(profile, { screen: 'HEALTH' });
    await waitFor(() => expect(screen.getByTestId('health-check')).toBeTruthy());
    const rows = ['health-clock', 'health-wwv', 'health-gps', 'health-engine', 'health-scanlog', 'health-scanner'];
    if (profile === 'head') {
      await waitFor(() => expect(text('health-no-scanner-value')).toBe(noScannerReason));
      for (const r of rows) expect(screen.queryByTestId(r)).toBeNull();
      expect(text('health-table')).not.toMatch(/no data|no clock\.json|no gps status/i);
      expect(screen.getByTestId('health-radios')).toBeTruthy();
    } else {
      for (const r of rows) expect(screen.getByTestId(r)).toBeTruthy();
      expect(screen.queryByTestId('health-no-scanner')).toBeNull();
    }
  });
  it('DETAILS has the clock and GPS rows only where a clock source is fitted', async () => {
    setup(profile, { screen: 'DETAILS' });
    await waitFor(() => expect(screen.getByTestId('details-health')).toBeTruthy());
    await waitFor(() => expect(screen.queryByTestId('details-clock') !== null).toBe(profile !== 'head'));
    expect(screen.queryByTestId('details-gps') !== null).toBe(profile !== 'head');
  });
});

describe('CAPTURES playback sends a from_s the core accepts', () => {
  it('rounds to milliseconds in the api, so a float sum is never sent', async () => {
    const core = stub('head');
    const api = makeApi(new StubTransport(core, 0));
    await api.capture_audio({ id: 'cap4', from_s: 76.80000000000001, max_s: 30 });
    const sent = core.calls.filter((c) => c.cmd === 'capture_audio').at(-1) as unknown as { from_s: number };
    expect(String(sent.from_s)).toBe('76.8');
    expect(String(sent.from_s).length).toBeLessThanOrEqual(16);
  });
});

describe('core 23c80d4 shapes, both profiles', () => {
  it('receivers[] is one row per receiving radio keyed by radio, with its streams; receiver is kept one release', async () => {
    for (const [profile, want] of [['default', [['ft897d', ['ft897'], 'ft897'], ['rsp2', ['rsp2'], 'rsp2']]], ['head', [['draws857', ['ft897'], 'ft897']]]] as const) {
      const api = makeApi(new StubTransport(stub(profile), 0));
      const rs = await api.receivers_status();
      const rows = (rs.receivers as { radio: string; streams: string[]; receiver: string }[]).map((r) => [r.radio, r.streams, r.receiver]);
      expect(rows.sort()).toEqual([...want].sort());
    }
  });
  it('rx_log lines carry radio and radio_stream; a radio name filters them (Har: the unit recorder still heads ft897)', async () => {
    const api = makeApi(new StubTransport(stub('head'), 0));
    const all = await api.rx_log({});
    const lines = all.lines as { stream: string; radio: string | null; radio_stream: string | null }[];
    expect(lines.length).toBeGreaterThan(0);
    expect(lines.every((l) => l.stream.startsWith('ft897:') && l.radio === 'draws857' && l.radio_stream === l.stream.replace('ft897', 'draws857'))).toBe(true);
    expect(((await api.rx_log({ stream: 'draws857' })).lines as unknown[]).length).toBe(lines.length);
    expect(((await api.rx_log({ stream: 'draws857:PRAC-NET' })).lines as unknown[]).length).toBe(lines.length);
    expect(((await api.rx_log({ stream: 'rsp2' })).lines as unknown[]).length).toBe(0);
  });
  it('a log with no line yet reads available, with the core\'s why, and MAIN shows it', async () => {
    const core = stub('head');
    core.rx.lines = [];
    const rl = await makeApi(new StubTransport(core, 0)).rx_log({});
    expect(rl).toMatchObject({ ok: true, available: true, lines: [], why: 'no receive event has been written yet' });
    render(<App transport={new StubTransport(core, 0)} initial={{ screen: 'MAIN', layer: 'station' }} />);
    await waitFor(() => expect(text('main-rx-draws857')).toBe('DRAWS857 no receive event has been written yet'));
  });
  it('MAIN draws the Har unit\'s line under its radio, shown as the radio\'s stream', async () => {
    setup('head');
    await waitFor(() => expect(text('main-rx-draws857')).toMatch(/^DRAWS857 \d{2}-\d{4}Z draws857:PRAC-NET /));
    expect(screen.queryByTestId('main-rx-ft897')).toBeNull();
  });
  it('captures_list rows carry radio_stream', async () => {
    const rows = (await makeApi(new StubTransport(stub('head'), 0)).captures_list(20)).captures as { stream: string | null; radio_stream: string | null }[];
    expect(rows.map((r) => [r.stream, r.radio_stream])).toEqual([['ft897:PRAC-NET', 'draws857:PRAC-NET']]);
    const d = (await makeApi(new StubTransport(stub('default'), 0)).captures_list(20)).captures as { stream: string | null; radio_stream: string | null }[];
    expect(d.find((r) => r.stream === 'ft897:PRAC-NET')?.radio_stream).toBe('ft897d:PRAC-NET');
    expect(d.filter((r) => r.stream === null).every((r) => r.radio_stream === null)).toBe(true);
  });
  it('status: link, clock and keying say fitted, with the why; the data store says store_why when none is set', async () => {
    const head = (await makeApi(new StubTransport(stub('head'), 0)).status()) as unknown as Record<string, Record<string, unknown>>;
    expect(head.link).toMatchObject({ fitted: false });
    expect(String(head.link.why)).toMatch(/^no scanner is fitted/);
    expect(head.clock).toMatchObject({ fitted: false });
    expect(head.keying).toMatchObject({ controller: 'answering', gale_key: 'none', gale_key_fitted: false });
    const def = (await makeApi(new StubTransport(stub('default'), 0)).status()) as unknown as Record<string, Record<string, unknown>>;
    expect(def.link).toMatchObject({ fitted: true });
    expect(def.clock).toMatchObject({ fitted: true });
    expect(def.keying).toMatchObject({ gale_key: 'answering', gale_key_fitted: true, fitted: true });
    const h = await makeApi(new StubTransport(stub('default'), 0)).station_health();
    expect(h.store_why).toBe('no store-root is set: the core does not check that a data store is mounted');
    expect(h.store).toBeUndefined();
    expect((await makeApi(new StubTransport(stub('head'), 0)).station_health()).clock).toMatchObject({ fitted: false, wwv: { fitted: false }, gps: { fitted: false } });
  });
  it('DETAILS reads the data store from store_why when no store block is there (the new profile moved the table off SETTINGS)', async () => {
    setup('default', { screen: 'DETAILS' });
    await waitFor(() => expect(text('screen-DETAILS')).toMatch(/Data store/));
    await waitFor(() => expect(text('screen-DETAILS')).toMatch(/not set: no store-root is set/));
  });
});

describe('the stub profiles', () => {
  it('the head profile is one transmit-and-receive radio that keys itself, with no scanner, tuner or gale-key', async () => {
    const core = stub('head');
    const api = makeApi(new StubTransport(core, 0));
    const rs = await api.receivers_status();
    expect((rs.radios as unknown[]).length).toBe(1);
    expect(rs.radios).toMatchObject([{ radio: 'draws857', roles: ['transmit', 'receive'], role: 'transmit', ptt: 'draws-send', scans: false }]);
    expect(await api.tuner_status()).toMatchObject({ ok: true, tuner: null, fitted: false });
    const h = await api.station_health();
    expect(h).toMatchObject({ scanner: { fitted: false }, clock: { fitted: false } });
    const st = (await api.status()) as unknown as { keying: { gale_key: string }; tuner?: unknown };
    expect(st.keying).toMatchObject({ controller: 'answering', gale_key: 'none', gale_key_fitted: false, fitted: false });
    expect((st.keying as { gale_key_why?: string }).gale_key_why).toMatch(/^no gale-key/);
    expect(st).toMatchObject({ link: { fitted: false }, clock: { fitted: false } });
    expect(st.tuner).toBeUndefined();
  });
});
