// Station settings control (the design of 2026-11-26): SETTINGS from settings_list's rows,
// SCHEDULE, CHANNELS, BOOK, STATION and the key tape on KEYS, against the stub core, which answers in
// the core's shapes at phoenix_nest_mars 18d33ed (core/stub-settings.ts). Every value is made up.
// jsdom's key events are untrusted, so a question's y is not pressed here: the asks are run as the
// Confirmer would after one (check, then act), and the e2e walk presses the real y.
import { t as expectedSheetText } from '../../sheet';
import { withYes } from '../../core/yes';
import { t } from '../../sheet';
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { App } from '../../App';
import { makeApi } from '../../core/api';
import { StubCore, StubTransport } from '../../core/stub';
import { scrubReply } from '../../core/secrets';
import { CHANGING } from '../../core/calls';
import type { ConfirmSpec } from '../../confirm/controller';
import type { FrameState } from '../../state/frame';
import { SCREENS } from '../../screens';
import { forgetRemembered } from '../msg/MsgList';
import { askAleFollowOnReplies, askAleAnswers, aleAnswersOnLines, askEmcon, emconOffLines, emconOnLines, askBookPut, askChannelPut, askChannelsReload, askCipherInstall, askReset, askCipherRemove, askIdentitySet, askKeyImport, askKeyOpen, askKeyZeroize, askSchedPut, askServices, askSet, callsOf, type Entry } from './acts';
import { forgetCallPrompt } from './Identity';
import { keyingLines } from '../Station';
import { servicesOf } from '../../core/services';
import { availability, failText, hostWhy, rangeText, settingOf, settingsOf, valueProblem, valueText, type Setting } from './rows';
import { freqNotShown, safeText } from '../rxlog/rx';
import { askSubmit } from '../forms/gates';
import { slotOf, slotRows } from './Schedule';
import { entryOf, entryRows } from './Book';
import { channelOf, channelRows, recordText, sourceText } from '../channels/Channels';
import type { OpRow } from '../../core/stub-optable';

afterEach(() => {
  cleanup();
  forgetRemembered();
  forgetCallPrompt();
});

function setup(initial: Partial<FrameState> = {}, core = new StubCore()) {
  const t = new StubTransport(core, 0);
  render(<App transport={t} initial={{ screen: 'MAIN', layer: 'station', ...initial }} />);
  return { core, t };
}
const key = (k: string, extra: Partial<KeyboardEventInit> = {}) => fireEvent.keyDown(window, { key: k, ...extra });
const help = () => screen.getByTestId('help-line').textContent ?? '';
const amateurCallError = (value: string) => t('rule.not-rule', {
  what: t('act.ident.what', { name: 'Amateur' }), value, rule: t('rule.call'),
});
const body = () => document.body.textContent ?? '';
const changes = (core: StubCore) => core.calls.filter((c) => (CHANGING as readonly string[]).includes(c.cmd));

function asker() {
  const asked: ConfirmSpec[] = [];
  return { asked, ask: (s: ConfirmSpec) => void asked.push(s) };
}
async function yes(spec: ConfirmSpec) {
  if (spec.check) {
    const c = await spec.check();
    if (!c.ok) return { checked: c.text };
  }
  // As the Confirmer runs it: after a keyboard y (settings_set is held to the y, api.ts sendGate).
  return withYes(() => spec.act!());
}
const lines = (spec: ConfirmSpec) => (typeof spec.lines === 'function' ? spec.lines('greybeard-ale 110a 600S via gale-tx') : spec.lines);
const said = () => { const out: string[] = []; return { out, say: (t: string) => void out.push(t) }; };

/** The leaky stub's made-up frequencies (stub-settings.ts LEAK_ROWS, leak), as they would be drawn. */
const LEAK_FREQ = /1111111|1\.111|11\.1111|1111 ?kHz|1111\.111|11 MHz/;
/** The made-up frequencies in the stub (stub-settings.ts), in every form a screen could draw. */
const STUB_FREQ = /1111\.0|1111000|2222\.0|2222000|3333\.5|3333500|\d+\.\d{3} kHz/;

async function rowsOf(core: StubCore, group?: string): Promise<Setting[]> {
  return settingsOf(await makeApi(new StubTransport(core, 0)).settings_list(group ? { group } : {}));
}

describe('rows.ts: settings_list rows as gale-web reads them', () => {
  it('a class or gate it cannot read errs safe: locked, and confirm', () => {
    expect(settingOf({ key: 'x', class: 'Operator', gate: 'maybe' })).toMatchObject({ locked: true, gate: 'confirm' });
    expect(settingOf({ key: 'x', class: 'operator', gate: 'none' })).toMatchObject({ locked: false, gate: 'none' });
    expect(settingOf({ label: 'no key' })).toBeNull();
  });
  it('every core text goes through safeText: a path is not drawn', () => {
    const s = settingOf({ key: 'k', class: 'operator', gate: 'none', label: 'L', value: 'v', why: '/srv/x/y' })!;
    expect(s.why).not.toMatch(/\/srv/);
  });
  it('a row that names or carries a frequency is dropped, alone or joined with its unit (review blocker 1)', () => {
    const row = (o: Record<string, unknown>) => settingOf({ key: 'k', label: 'L', class: 'operator', gate: 'none', type: 'text', value: 'x', ...o });
    // Made-up values only.
    for (const o of [
      { key: 'dial_hz' }, { key: 'freq' }, { key: 'net_dial' }, { label: 'Calling 1.111 MHz' }, { label: 'Net freq' }, { unit: 'kHz', value: '1111' },
      { unit: 'MHz', value: '11' }, { value: '1111111' }, { value: '11.1111' }, { value: '1111.111' }, { value: '1111 kHz' },
      { type: 'choice', choices: ['1111 kHz', 'off'], value: 'off' }, { type: 'int', min: 1, max: 1111111 },
    ]) expect(row(o), JSON.stringify(o)).toBeNull();
    for (const o of [{ value: '72', unit: 'h' }, { value: '4100' }, { value: '1440', unit: 'min' }]) expect(row(o), JSON.stringify(o)).not.toBeNull();
  });
  it('safeText takes bare Hz and short MHz; valueText, rangeText and failText check the joined text', () => {
    for (const v of ['1111111', '1.111', '11.1111', '1111 kHz', '1.1 MHz', '1111.111']) expect(safeText(v), v).toBe(freqNotShown());
    for (const v of ['4100', '72 h', '17.2 dB', 'AAM491', '0100Z']) expect(safeText(v), v).toBe(v);
    expect(valueText({ value: '1111', unit: 'kHz' })).toBe(freqNotShown());
    const s = settingOf({ key: 'k', label: 'L', class: 'operator', gate: 'none', type: 'int', value: '5', unit: 'h' })!;
    expect(rangeText({ ...s, min: 1, max: 1111, unit: 'kHz' })).toBe(freqNotShown());
    expect(failText({ ok: false, error: 'the radio is on 1111.111 MHz' }, 'not set', 'set it')).toBe(`not set: ${freqNotShown()}`);
    expect(valueProblem(s, '1111111')).toBe(freqNotShown());
  });
  it('host plumbing is locked in gale-web whatever the core says; the least gates hold (review 2, 3)', () => {
    for (const key of ['store-root', 'store_root', 'link', 'link-socket', 'tx-cmd', 's5066-port', 'api-port', 'web-port', 's5066-peers', 'db-dir', 'keying-file']) {
      const s = settingOf({ key, label: 'X', class: 'operator', gate: 'none', type: 'text', value: 'v' })!;
      expect(s.locked, key).toBe(true);
      expect(valueProblem(s, 'w'), key).toBe(`locked: ${hostWhy()}`);
    }
    // The core's host-plumbing groups, whatever the key.
    for (const group of ['Paths', 'Ports', 'Link', 'Programs']) expect(settingOf({ key: 'anything', group, label: 'X', class: 'operator', gate: 'none' })!.locked, group).toBe(true);
    // Each service's host override (--SERVICE-own-address, --SERVICE-words) is host plumbing too.
    for (const key of ['alpha-own-address', 'bravo-words']) expect(settingOf({ key, label: 'X', class: 'operator', gate: 'none' })!.locked, key).toBe(true);
    for (const key of ['tx-mode', 'ptt-line', 'cat-ptt', 'station', 'expire-h', 'parts-hold-h', 'ptt_line', 'expire_h']) {
      expect(settingOf({ key, label: 'X', class: 'operator', gate: 'none' })!.gate, key).toBe('confirm');
      expect(settingOf({ key, label: 'X', class: 'operator', gate: 'traffic' })!.gate, key).toBe('traffic');
    }
    expect(settingOf({ key: 'max-attempts', label: 'X', class: 'operator', gate: 'none' })!.gate).toBe('none');
  });
  it('a core without the call: "not available" naming the ask; others say why', () => {
    expect(availability({ ok: false, error: 'unknown cmd settings_list' }, 'settings_list')).toEqual({ ok: false, why: t('settings.unavailable.no-call', { call: 'settings_list', ask: 34 }), missing: true });
    expect(availability({ ok: false, error: 'unknown cmd channels_list' }, 'channels_list').why).toBe(t('settings.unavailable.no-call', { call: 'channels_list', ask: 29 }));
    expect(availability({ ok: true, available: false, why: 'no store' }, 'sched_list').why).toBe(t('settings.unavailable', { why: 'no store' }));
  });
  it('valueProblem: range, choices, on/off, and a locked row is never sendable', () => {
    const int = settingOf({ key: 'e', type: 'int', min: 1, max: 720, unit: 'h', class: 'operator', gate: 'confirm' })!;
    expect(valueProblem(int, '0')).toBe('at least 1');
    expect(valueProblem(int, '721')).toBe('at most 720');
    expect(valueProblem(int, '4.5')).toBe(expectedSheetText('settings.range.int'));
    expect(valueProblem(int, '72')).toBeNull();
    const b = settingOf({ key: 'b', type: 'bool', class: 'operator', gate: 'none' })!;
    expect(b.choices).toEqual(['yes', 'no']);
    expect(valueProblem(b, 'on')).toBe('one of yes, no');
    expect(valueProblem(b, 'yes')).toBeNull();
    const a = settingOf({ key: 'service-calls', type: 'action', call: 'identity_set', class: 'operator', gate: 'none', label: 'Service calls' })!;
    expect(valueProblem(a, 'X')).toBe(t('settings.problem.action', { label: 'Service calls', call: 'identity_set' }));
    const l = settingOf({ key: 'c', type: 'text', class: 'locked', why: 'set once' })!;
    expect(valueProblem(l, 'X')).toBe('locked: set once');
  });
});

describe('acts.ts: each change by its gate', () => {
  it("gate none (max-attempts): one question, no typing, no confirm sent; the reply's restart_needed is said", async () => {
    const core = new StubCore();
    const api = makeApi(new StubTransport(core, 0));
    const s = (await rowsOf(core)).find((r) => r.key === 'max-attempts')!;
    expect(s).toMatchObject({ gate: 'none', applies: 'restart', source: 'default', def: '3', value: '3' });
    const { asked, ask } = asker();
    askSet(ask, api, s, '5', () => {}, () => {});
    expect(asked[0].gate).toBeUndefined();
    expect(asked[0].typed).toBeUndefined();
    expect(asked[0].notTraffic).toMatch(/queues nothing/);
    expect(lines(asked[0]).join('\n')).toMatch(/from the next start/);
    expect(await yes(asked[0])).toEqual({ text: `Tries before a message fails is 5; ${t('act.set.restart')}` });
    expect(core.calls.find((c) => c.cmd === 'settings_set')).toEqual({ cmd: 'settings_set', key: 'max-attempts', value: '5' });
    expect(core.settings.op.value('max-attempts')).toBe('5');
  });
  it('the retired rows: tx-world and world are not in the core, and a row the core still sends under either name is never drawn', async () => {
    const core = new StubCore();
    const api = makeApi(new StubTransport(core, 0));
    expect(await withYes(() => api.settings_set({ key: 'tx-world', value: 'mars', confirm: 'Y' }))).toMatchObject({ ok: false, error: 'key: no setting tx-world (settings_list)' });
    expect(await withYes(() => api.settings_set({ key: 'world', value: 'amateur', confirm: 'Y' }))).toMatchObject({ ok: false, error: 'key: no setting world (settings_list)' });
    expect((await rowsOf(core)).map((r) => r.key)).not.toContain('world');
    expect(settingsOf({ ok: true, settings: [{ key: 'world', class: 'operator', gate: 'confirm', value: 'both' }, { key: 'tx_world', class: 'operator', gate: 'none', value: 'mars' }, { key: 'tx-gap', class: 'operator', gate: 'none', value: '6' }] }).map((r) => r.key)).toEqual(['tx-gap']);
  });
  it('the services worked: one plain y (the row has no gate), set at once; the reply names what turned on and off and whether the controller was told', async () => {
    const core = new StubCore();
    const api = makeApi(new StubTransport(core, 0));
    const list = servicesOf(await api.services_list());
    const { asked, ask } = asker();
    const { out, say } = said();
    askServices(ask, api, list, new Set(['mars', 'amateur']), () => {}, say);
    expect(asked[0].typed).toBeUndefined();
    expect(asked[0].question).toBe(t('act.set.ask'));
    expect(lines(asked[0])).toEqual([
      t('act.svc.turned-on', { names: 'Amateur' }),
      t('act.svc.works', { names: 'MARS, Amateur' }),
    ]);
    expect(core.calls.filter((c) => c.cmd === 'settings_set')).toEqual([]);
    expect(await yes(asked[0])).toEqual({ text: [t('act.svc.worked', { names: 'MARS, Amateur' }), t('act.svc.on', { names: 'Amateur' }), t('act.svc.told')].join('; '), error: false });
    expect(core.calls.filter((c) => c.cmd === 'settings_set').at(-1)).toEqual({ cmd: 'settings_set', key: 'services', value: 'mars amateur' });
    askServices(ask, api, servicesOf(await api.services_list()), new Set(['amateur']), () => {}, say);
    expect(lines(asked[1])[0]).toBe(t('act.svc.turned-off', { names: 'MARS' }));
    // Nothing to set (the second question was not answered): said, nothing asked.
    askServices(ask, api, servicesOf(await api.services_list()), new Set(['mars', 'amateur']), () => {}, say);
    expect(asked).toHaveLength(2);
    expect(out.at(-1)).toBe(expectedSheetText('act.svc.as-picked'));
    // A table that keeps a service off: never picked on.
    const kept = list.map((x) => (x.service === 'amateur' ? { ...x, canTurnOn: false } : x));
    askServices(ask, api, kept, new Set(['mars', 'amateur']), () => {}, say);
    expect(out.at(-1)).toBe(t('act.svc.cant-on', { names: 'Amateur' }));
  });
  it("a gated change sent without confirm: the core's confirm_needed and warning are said, and nothing is set", async () => {
    const core = new StubCore();
    const api = makeApi(new StubTransport(core, 0));
    const s = (await rowsOf(core)).find((r) => r.key === 'cat-ptt')!;
    expect(s.gate).toBe('confirm');
    expect(s.warning).toMatch(/kill switch/);
    // As a careless gale-web would send it: the core still asks.
    const { asked, ask } = asker();
    askSet(ask, api, { ...s, gate: 'none' }, 'yes', () => {}, () => {});
    // The act alone: the question's own check would stop it first (the row's gate differs).
    expect(await yes(asked[0])).toEqual({ checked: t('act.set.gate-changed', { label: 'Key by CAT command' }) });
    expect(await withYes(() => asked[0].act!())).toEqual({ text: t('act.set.yes-first', { warning: "CAT keying goes over the CAT line: a kill switch on the PTT line won't stop it." }), error: true });
    expect(core.settings.op.value('cat-ptt')).toBe('no');
  });
  it('the least gates hold over the core: expire-h (gate none in the core) is typed and sent with confirm', async () => {
    const core = new StubCore();
    const api = makeApi(new StubTransport(core, 0));
    const s = (await rowsOf(core)).find((r) => r.key === 'expire-h')!;
    expect(s.gate).toBe('confirm');
    const { asked, ask } = asker();
    askSet(ask, api, s, '96', () => {}, () => {});
    expect(asked[0].typed).toBe('96');
    expect(await yes(asked[0])).toMatchObject({ text: expect.stringMatching(/^Expire after is 96 h/) });
  });
  it('a new station call: typed, confirmed; the new keys and fingerprint are said', async () => {
    const core = new StubCore();
    const api = makeApi(new StubTransport(core, 0));
    const s = (await rowsOf(core)).find((r) => r.key === 'station')!;
    expect(s).toMatchObject({ type: 'call', gate: 'confirm', value: 'AAM491', locked: false });
    const { asked, ask } = asker();
    askSet(ask, api, s, 'AAM498', () => {}, () => {});
    expect(asked[0].typed).toBe('AAM498');
    expect(lines(asked[0]).join('\n')).toMatch(/A new call starts its own message store/);
    expect(await yes(asked[0])).toEqual({ text: [
      t('act.set.is', { label: s.label, value: 'AAM498' }),
      t('act.set.restart'),
      t('act.set.keys-made', { fingerprint: 'PRAC NEWK EYSF INGR' }),
    ].join('; ') });
  });
  it('a value out of range is refused before any question', async () => {
    const core = new StubCore();
    const { asked, ask } = asker();
    const { out, say } = said();
    askSet(ask, makeApi(new StubTransport(core, 0)), (await rowsOf(core)).find((r) => r.key === 'expire-h')!, '9999', () => {}, say);
    expect(asked).toHaveLength(0);
    expect(out).toEqual([t('act.set.refused', { why: t('settings.problem.max', { max: 720 }) })]);
  });
  it('the check reads the row again: a row gone from the list since (locked by the core) stops it, and nothing is sent', async () => {
    const core = new StubCore();
    const api = makeApi(new StubTransport(core, 0));
    const s = (await rowsOf(core)).find((r) => r.key === 'tx-gap')!;
    const { asked, ask } = asker();
    askSet(ask, api, s, '9', () => {}, () => {});
    core.settings.op.lock('tx-gap');
    expect(await yes(asked[0])).toEqual({ checked: t('act.set.gone', { label: 'Quiet time before keying' }) });
    expect(core.calls.filter((c) => c.cmd === 'settings_set')).toHaveLength(0);
  });
  it('"Only host plumbing": locked rows show only with all Y, gale-web locks them too, and the core refuses them', async () => {
    const core = new StubCore();
    const api = makeApi(new StubTransport(core, 0));
    expect((await rowsOf(core)).filter((r) => r.locked)).toEqual([]);
    const all = settingsOf(await api.settings_list({ all: true }));
    const plumbing = all.filter((r) => ['Paths', 'Ports', 'Link', 'Programs'].includes(r.group));
    expect(plumbing.length).toBeGreaterThan(10);
    for (const r of plumbing) expect(r.locked, r.key).toBe(true);
    expect(core.calls.at(-1)).toMatchObject({ cmd: 'settings_list', all: 'Y' });
    expect((await withYes(() => api.settings_set({ key: 'store-root', value: 'X' }))).error).toBe('store-root is host plumbing: it is set in appliance.conf, not from the kiosk');
    expect((await withYes(() => api.settings_set({ key: 'service-calls', value: 'X' }))).error).toBe('service-calls is set with identity_set');
    expect((await withYes(() => api.settings_set({ key: 'not-a-key', value: '1' }))).error).toBe('key: no setting not-a-key (settings_list)');
  });
  it("the rows as the core has them: ptt-line, cat-ptt, services, engineering-readouts, and the action rows; tx-world and world have retired", async () => {
    const rows = await rowsOf(new StubCore());
    const by = (k: string) => rows.find((r) => r.key === k)!;
    expect(by('ptt-line')).toMatchObject({ group: 'Keying', choices: ['RTS', 'DTR'], gate: 'confirm', applies: 'now', value: '' });
    expect(by('ptt-line').help).toMatch(/S1001 in the SCU-17/);
    expect(by('cat-ptt')).toMatchObject({ group: 'Keying', type: 'bool', value: 'no', gate: 'confirm' });
    expect(by('services')).toMatchObject({ group: 'Services', type: 'list', gate: 'none', applies: 'now', value: 'mars', choices: ['mars', 'amateur'] });
    expect(rows.find((r) => r.key === 'tx-world')).toBeUndefined();
    expect(rows.find((r) => r.key === 'world')).toBeUndefined();
    expect(by('engineering-readouts')).toMatchObject({ group: 'Display', type: 'bool', value: 'no' });
    expect(by('service-calls')).toMatchObject({ type: 'action', call: 'identity_set', value: '' });
    expect(by('cipher')).toMatchObject({ type: 'action', call: 'cipher_install, cipher_remove' });
  });
  it("r: settings_reset drops the operator's value (by the row's gate); a value not the operator's has nothing to drop", async () => {
    const core = new StubCore();
    const api = makeApi(new StubTransport(core, 0));
    const { out, say } = said();
    const { asked, ask } = asker();
    askReset(ask, api, (await rowsOf(core)).find((r) => r.key === 'tx-gap')!, () => {}, say);
    expect(asked).toHaveLength(0);
    expect(out).toEqual([t('act.reset.no-value', { label: 'Quiet time before keying', source: 'default' })]);
    await withYes(() => api.settings_set({ key: 'tx-gap', value: '9' }));
    askReset(ask, api, (await rowsOf(core)).find((r) => r.key === 'tx-gap')!, () => {}, say);
    expect(asked[0].typed).toBeUndefined();
    expect(lines(asked[0])[0]).toBe(t('act.reset.drops', {
      label: 'Quiet time before keying', now: '9 s', stands: t('act.reset.stands-def', { def: '6 s' }),
    }));
    expect(await yes(asked[0])).toMatchObject({ text: [t('act.set.is-reset', { label: 'Quiet time before keying', value: '6 s' }), t('act.set.kept')].join('; ') });
    expect(core.calls.at(-1)).toEqual({ cmd: 'settings_reset', key: 'tx-gap' });
  });
  it('keying_settings: what gale-key sees, read only, no frequency', async () => {
    const core = new StubCore();
    const api = makeApi(new StubTransport(core, 0));
    const r = await api.keying_settings();
    expect(r).toMatchObject({ ok: true, file: 'keying.json', keying: { version: 1, ptt_line: null, cat_ptt: false, engineering_readouts: false, station: 'AAM491' } });
    expect(Object.keys(r.keying as object)).not.toContain('tx_world');
    expect(Object.keys(r.keying as object)).not.toContain('world');
    const ls = keyingLines(r);
    // No "Transmits in" line: a send carries its own service (roadmap #18).
    expect(ls).toEqual([
      { key: 'ptt_line', label: t('keying-label.ptt-line'), value: t('keying-value.ptt-unset') },
      { key: 'cat_ptt', label: t('keying-label.cat-ptt'), value: t('keying-yn.no') },
      { key: 'engineering_readouts', label: t('keying-label.readouts'), value: t('keying-yn.no') },
      { key: 'station', label: t('keying-label.station'), value: 'AAM491' },
      { key: 'updated_at', label: t('keying-label.written'), value: expect.any(String) },
    ]);
    // A core that still sends the retired world: never drawn.
    expect(keyingLines({ ok: true, keying: { world: 'both', ptt_line: 'RTS' } }).map((l) => l.key)).not.toContain('world');
    expect(ls.map((l) => l.key)).not.toContain('tx_world');
    expect(keyingLines({ ok: true, keying: { ptt_line: '1111111' } })[0].value).toBe(freqNotShown());
  });
  it("the record calls answer in the core's shapes (18d33ed): no class, no gale-rx file, and no frequency in any reply", async () => {
    const core = new StubCore();
    const api = makeApi(new StubTransport(core, 0));
    const sched = await api.sched_list();
    expect((sched.schedules as Record<string, unknown>[]).map((x) => Object.keys(x).sort())[0]).toEqual(
      ['auto_open', 'channel', 'days', 'end', 'exercise', 'minutes', 'name', 'ncs', 'net', 'note', 'roster', 'service', 'start', 'state', 'time']);
    const ch = await api.channels_list();
    // A plan row adds the table of record's mode, in_record and held; a row of the table the plan
    // does not hold adds loadable. No row has a frequency.
    const PLAN_KEYS = ['ant_rx', 'ant_tx', 'held', 'in_record', 'label', 'mode', 'name', 'service', 'source', 'use', 'world'];
    for (const c of ch.channels as Record<string, unknown>[]) {
      expect(Object.keys(c).sort()).toEqual(c.held ? PLAN_KEYS : [...PLAN_KEYS, 'loadable'].sort());
    }
    expect(Object.keys(ch.record as Record<string, unknown>).sort()).toEqual(['count', 'loaded_at', 'refused', 'state']);
    expect(JSON.stringify(ch)).not.toMatch(STUB_FREQ);
    const book = await api.book_list();
    expect(Object.keys((book.entries as Record<string, unknown>[])[0]).sort()).toEqual(['ale', 'call', 'kind', 'members', 'name', 'note', 'ri', 'service', 'source', 'world']);
    // The replies: sched_put gives the saved schedule; book_put, the removes: ok alone; channel_put: its label entry, no frequency, no mode (34bf6ef).
    const put = await api.sched_put({ name: 'x net', days: 'tue,thu', time: '1900', channel: 'prac-a' });
    expect(put).toMatchObject({ ok: true, schedules: [{ name: 'X NET', days: 'TUE,THU', minutes: 60, channel: 'PRAC-A' }] });
    expect(put.rx_file).toBeUndefined();
    // (store_mode is the stub's own mark on every reply, real or practice.)
    expect(await api.book_put({ name: 'x', call: 'AAM499', service: 'mars' })).toMatchObject({ ok: true });
    expect(await api.book_put({ name: 'x', call: 'AAM499' } as never)).toMatchObject({ ok: false, error: 'service: the service of the entry (a table name)' });
    expect(await api.book_remove('X')).toMatchObject({ ok: true });
    expect(await api.sched_remove('X NET')).toMatchObject({ ok: true });
    expect(await api.channel_put({ name: 'PRAC-X', ant_tx: 2 })).toMatchObject({ ok: false, error: 'channel PRAC-X: give its service; none is never read as any service' });
    expect(await api.channel_put({ name: 'PRAC-X', service: 'moon' })).toMatchObject({ ok: false, error: 'service: no table for service `moon`' });
    const cp = await api.channel_put({ name: 'PRAC-X', label: 'prac-hfn-x', ant_tx: 2, service: 'amateur' });
    expect(cp).toEqual({ ok: true, name: 'PRAC-X', result: 'added', use: '', ant_rx: 1, ant_tx: 2, service: 'amateur', world: 'amateur', label: 'PRAC-HFN-X', store_mode: expect.anything() });
    expect((await api.channels_list()).channels).toEqual(expect.arrayContaining([{ name: 'PRAC-X', label: 'PRAC-HFN-X', service: 'amateur', world: 'amateur', use: '', source: 'entered by hand', ant_rx: 1, ant_tx: 2, mode: null, in_record: false, held: true }]));
    // Left out, the label is kept; sent empty, it is cleared.
    expect(await api.channel_put({ name: 'PRAC-X', use: 'net' })).toMatchObject({ ok: true, result: 'replaced', label: 'PRAC-HFN-X', use: 'NET', service: 'amateur' });
    expect(await api.channel_put({ name: 'PRAC-X', label: '' })).toMatchObject({ ok: true, result: 'replaced', label: '' });
    expect(await api.channel_put({ name: 'PRAC-X', label: '' })).toMatchObject({ ok: true, result: 'same' });
    // An older client's frequency, unit and mode: ignored, never stored, and the reply says which.
    const old = await core.handle({ cmd: 'channel_put', name: 'PRAC-X', frequency: '5555', unit: 'khz', mode: 'USB' });
    expect(old).toMatchObject({ ok: true, result: 'same', ignored: ['frequency', 'unit', 'mode'], note: "frequency and mode are the station controller's: not stored" });
    expect(core.settings.channels.find((c) => c.name === 'PRAC-X')).toEqual({ name: 'PRAC-X', label: '', use: 'NET', source: 'entered by hand', ant_rx: 1, ant_tx: 2, service: 'amateur' });
    expect(await api.channel_remove('PRAC-X')).toMatchObject({ ok: true });
    // The core's refusals, in its words.
    expect((await api.channel_put({ name: 'PRAC-A', label: '7345.5' })).error).toBe(expectedSheetText('rule.label'));
    expect((await api.channel_put({ name: 'PRAC-A', ant_rx: 3 })).error).toBe('ant_rx: the tuner port, 1 or 2');
    expect((await api.sched_put({ name: 'Y', days: 'DAILY', time: '0100', channel: '7345.5' })).error).toBe("channel: the channel's designator (CH01, P1), never a frequency");
    expect((await api.sched_put({ name: 'Y', days: 'SOMEDAY', time: '0100' })).error).toBe(t('rule.day-bad', { tok: 'SOMEDAY' }));
    expect((await api.book_put({ name: 'Y', kind: 'collective', service: 'mars' })).error).toBe('members: a collective needs at least one');
    expect((await api.book_remove('NOBODY')).error).toBe('no such name in the book');
    expect((await api.channel_remove('NONE')).error).toBe('no such channel in the plan');
    expect((await api.sched_remove('NONE')).error).toBe('no schedule by that name');
  });
  it('SCHEDULE: a schedule in the core\'s fields; the channel a designator, never a frequency; no gale-rx file claimed', async () => {
    const core = new StubCore();
    const api = makeApi(new StubTransport(core, 0));
    const slot = slotOf({ name: 'practice two', days: 'mon,1sat', time: '0230', minutes: '45', channel: 'prac-a', ncs: 'prac-ncs', roster: 'prac-ncs, prac-two', exercise: 'yes', auto_open: 'by hand', note: 'drill' });
    expect(slot).toEqual({ name: 'PRACTICE TWO', days: 'MON,1SAT', time: '0230', minutes: 45, channel: 'PRAC-A', ncs: 'PRAC-NCS', roster: 'PRAC-NCS,PRAC-TWO', exercise: true, note: 'drill', auto_open: false });
    const { asked, ask } = asker();
    askSchedPut(ask, api, slot as Exclude<typeof slot, string>, true, () => {});
    expect(lines(asked[0]).join('\n')).not.toMatch(/gale-rx/);
    expect(await yes(asked[0])).toEqual({ text: t('act.sched.added', { name: 'PRACTICE TWO' }) });
    // The client sends booleans as Y and N, which the core's truthy() reads.
    expect(core.calls.at(-1)).toMatchObject({ cmd: 'sched_put', name: 'PRACTICE TWO', days: 'MON,1SAT', channel: 'PRAC-A', roster: 'PRAC-NCS,PRAC-TWO', exercise: 'Y', auto_open: 'N' });
    expect(slotRows(await api.sched_list()).find((r) => r.name === 'PRACTICE TWO')).toMatchObject({ days: 'MON,1SAT', roster: 'PRAC-NCS,PRAC-TWO', state: expect.stringMatching(/upcoming|due/) });
    expect(slotOf({ name: 'X', days: 'SOMEDAY', time: '0100' })).toBe(t('rule.day-bad', { tok: 'SOMEDAY' }));
    expect(slotOf({ name: 'X', days: 'DAILY', time: '0100', channel: '7345.5' })).toBe(t('sched-problem.channel'));
    expect(slotOf({ name: 'X', days: 'DAILY', time: '0100', note: 'up on 7345.5' })).toBe(t('sched-problem.note-freq'));
    expect(slotOf({ name: 'X', days: 'DAILY', time: '0100', minutes: '2000' })).toBe(t('sched-problem.minutes'));
  });
  it("BOOK: station and collective entries in the core's fields, each in a service the core lists; one moved between services is typed first", async () => {
    const core = new StubCore();
    const api = makeApi(new StubTransport(core, 0));
    const svc = servicesOf(await api.services_list());
    const name = (k: string) => svc.find((x) => x.service === k)?.name ?? k;
    expect(entryOf({ name: 'x', call: 'bad call!', service: 'mars' }, svc)).toBe(t('book-problem.call', { call: 'BAD CALL!' }));
    expect(entryOf({ name: 'x', kind: 'collective', service: 'mars' }, svc)).toBe(t('book-problem.members-none'));
    expect(entryOf({ name: 'x', call: 'AAM499', note: 'on 7345 kHz', service: 'mars' }, svc)).toBe(t('book-problem.note-freq'));
    const e = entryOf({ name: 'prac three', call: 'prac-3', ri: 'prac3', ale: 'prac3@', service: 'mars', note: '' }, svc) as Entry;
    expect(e).toEqual({ name: 'PRAC THREE', kind: 'station', call: 'PRAC-3', ri: 'PRAC3', ale: 'PRAC3@', members: '', note: '', service: 'mars' });
    const { asked, ask } = asker();
    askBookPut(ask, api, e, null, name, () => {});
    expect(asked[0].typed).toBeUndefined();
    // The question is worded from the entry's service (the core's docs/api.md, "Services": a message
    // takes the service of its destination's book entry, and another service is a crossing).
    expect(lines(asked[0])).toContain(t('act.book.service', { service: 'MARS', was: '' }));
    expect(await yes(asked[0])).toEqual({ text: t('act.book.added', { name: 'PRAC THREE' }) });
    expect(core.calls.at(-1)).toEqual({ cmd: 'book_put', name: 'PRAC THREE', kind: 'station', call: 'PRAC-3', ri: 'PRAC3', ale: 'PRAC3@', note: '', service: 'mars' });
    askBookPut(ask, api, { ...e, service: 'amateur' }, e, name, () => {});
    expect(asked[1].typed).toBe('PRAC THREE');
    expect(lines(asked[1])).toContain(t('act.book.service', { service: 'Amateur', was: t('act.book.was', { was: 'MARS' }) }));
    expect(lines(asked[1]).join('\n')).not.toMatch(/never sends/);
    await yes(asked[1]);
    expect(entryRows(await api.book_list()).find((r) => r.name === 'PRAC THREE')!.service).toBe('amateur');
    const all = entryOf({ name: 'prac group', kind: 'collective', members: 'practice ncs, prac three', service: 'mars' }, svc) as Entry;
    askBookPut(ask, api, all, null, name, () => {});
    await yes(asked[2]);
    expect(core.calls.at(-1)).toEqual({ cmd: 'book_put', name: 'PRAC GROUP', kind: 'collective', members: 'PRACTICE NCS;PRAC THREE', note: '', service: 'mars' });
    // A service gale-web can't read is none (worlds review should-fix 9): its edit needs a pick.
    expect(entryRows({ ok: true, entries: [{ name: 'Q', world: 'other' }] })[0].service).toBe('other');
    expect(entryRows({ ok: true, entries: [{ name: 'Q' }] })[0].service).toBe('');
    expect(entryOf({ name: 'Q', service: '' }, svc)).toBe(expectedSheetText('book-problem.service'));
    expect(entryOf({ name: 'Q', service: 'other' }, svc)).toBe(t('book-problem.service-table', { service: 'other' }));
  });
  it('CHANNELS: label, service, use and ports only; a new channel or a new transmit antenna typed first; no frequency or mode asked, sent or said', async () => {
    const core = new StubCore();
    const api = makeApi(new StubTransport(core, 0));
    const { asked, ask } = asker();
    const edit = (o: Record<string, unknown>) => ({ old: null, name: '', label: '', use: '', ant_rx: '1', ant_tx: '1', service: 'mars', ...o });
    const rows = channelRows(await api.channels_list());
    const names = rows.map((r) => r.name);
    const svc = servicesOf(await api.services_list());
    expect(rows[0]).toMatchObject({ name: 'PRAC-A', label: 'PRAC-NET-A' });
    expect(channelOf(edit({ name: 'PRAC-A' }), names, svc)).toBe(t('channels-problem.exists', { name: 'PRAC-A' }));
    expect(channelOf(edit({ name: '7345' }), names, svc)).toBe(t('rule.designator'));
    expect(channelOf(edit({ name: 'PRAC-D', service: '' }), names, svc)).toBe(expectedSheetText('channels-problem.service'));
    expect(channelOf(edit({ name: 'PRAC-D', service: 'moon' }), names, svc)).toBe(t('channels-problem.service-table', { service: 'moon' }));
    expect(channelOf(edit({ name: 'PRAC-D', label: '5555.5' }), names, svc)).toBe(t('rule.label'));
    expect(channelOf(edit({ name: 'PRAC-D', label: 'a b' }), names, svc)).toBe(t('rule.label'));
    const d = channelOf(edit({ name: 'prac-d', label: 'prac-hfn-d' }), names, svc);
    expect(d).toEqual({ name: 'PRAC-D', label: 'PRAC-HFN-D', use: '', ant_rx: 1, ant_tx: 1, service: 'mars' });
    const a = channelOf(edit({ old: rows[0], name: 'PRAC-A', label: 'PRAC-NET-A', use: 'NET', ant_rx: '2' }), names, svc);
    const b = channelOf(edit({ old: rows[1], name: 'PRAC-B', ant_tx: '1' }), names, svc);
    askChannelPut(ask, api, d as Exclude<typeof d, string>, null, () => {});
    askChannelPut(ask, api, a as Exclude<typeof a, string>, rows[0], () => {});
    askChannelPut(ask, api, b as Exclude<typeof b, string>, rows[1], () => {});
    // New: typed. A receive port: one y. A transmit antenna moved (PRAC-B was on 2): typed.
    expect(asked.map((q) => q.typed)).toEqual(['PRAC-D', undefined, 'PRAC-B']);
    expect(lines(asked[2]).join('\n')).toMatch(/transmit antenna 1 \(was 2\)/);
    const r0 = await yes(asked[0]);
    const r1 = await yes(asked[1]);
    const r2 = await yes(asked[2]);
    expect([r0, r1, r2]).toEqual([{ text: 'channel PRAC-D added' }, { text: 'channel PRAC-A saved' }, { text: 'channel PRAC-B saved' }]);
    for (const t of asked.flatMap((q) => [...lines(q), q.question, q.title])) expect(t).not.toMatch(/frequency (?!and mode are)|\bmode\b(?! are)|\d{4,}/i);
    expect(core.settings.channels.find((c) => c.name === 'PRAC-D')).toEqual({ name: 'PRAC-D', label: 'PRAC-HFN-D', use: '', source: 'entered by hand', ant_rx: 1, ant_tx: 1, service: 'mars' });
    // The plan's old column is carried over, never changed from here.
    expect(core.settings.channels.find((c) => c.name === 'PRAC-A')).toMatchObject({ hz: 1_111_000, label: 'PRAC-NET-A', ant_rx: 2 });
    // The request carries its service, never world, and never a frequency, unit or mode.
    const puts = core.calls.filter((x) => x.cmd === 'channel_put');
    expect(puts).toHaveLength(3);
    for (const c of puts) {
      expect(c).toMatchObject({ service: 'mars' });
      for (const k of ['world', 'frequency', 'unit', 'mode']) expect(Object.keys(c)).not.toContain(k);
    }
  });
  it("KEYS: the key tape in the core's docs/api.md shapes, each typed first; the tape's text never in a question or note", async () => {
    const core = new StubCore();
    const api = makeApi(new StubTransport(core, 0));
    const { asked, ask } = asker();
    const tape = 'TAPE PRACT\nKEY 00 SECRETKEYMATERIALQX7';
    askKeyImport(ask, api, tape, () => {});
    askKeyOpen(ask, api, { id: 'PRAC-SEALED-1' }, () => {});
    askKeyZeroize(ask, api, 'PRAC1', () => {});
    expect(asked.map((a) => a.typed)).toEqual(['LOAD', 'OPEN', 'PRAC1']);
    const r0 = await yes(asked[0]);
    // A tape with no COMPLIANCE line is not CNSA 2.0 compliant; the label is the core's words, beside the tape.
    const tapeReceipt = (tape: string, net: string, label: string) => t('act.keys.tape', {
      tape: t('act.keys.tape-named', { tape }),
      net: t('act.keys.for', { net }),
      label: t('act.keys.compliance', { label }),
      added: 1, already: 0, expired: 0,
    });
    expect(r0).toEqual({ text: t('act.keys.loaded', { tape: tapeReceipt('PRACT', 'PRACT-NET', 'not CNSA 2.0 compliant') }) });
    expect(core.calls.find((c) => c.cmd === 'key_import')).toMatchObject({ text: tape });
    for (const t of [...lines(asked[0]), asked[0].question, JSON.stringify(r0)]) expect(t).not.toMatch(/SECRETKEYMATERIAL/);
    // A sealed tape passed X25519: never compliant.
    expect(await yes(asked[1])).toEqual({ text: t('act.keys.opened', {
      tape: tapeReceipt('PRAC3', 'PRAC3-NET', 'not CNSA 2.0 compliant'),
      from: t('act.keys.opened-from-checked', { from: 'PRAC-KM' }),
    }) });
    expect(await yes(asked[2])).toEqual({ text: t('act.keys.zeroized', { which: 'PRAC1', wiped: t('act.keys.wiped', { n: 1 }) }) });
    expect(core.calls.find((c) => c.cmd === 'key_zeroize')).toMatchObject({ which: 'PRAC1' });
    // A plain tape loaded by hand whose COMPLIANCE line says so is CNSA 2.0 compliant.
    askKeyImport(ask, api, 'TAPE PRACC\n# COMPLIANCE:CNSA 2.0 COMPLIANT\nKEY 00 SECRETKEYMATERIALQX7', () => {});
    expect(await yes(asked[3])).toEqual({ text: t('act.keys.loaded', { tape: tapeReceipt('PRACC', 'PRACC-NET', 'CNSA 2.0 compliant') }) });
  });
  it('KEYS: the cipher module is installed and removed by the operator, each typed first (v1.9)', async () => {
    const core = new StubCore();
    const api = makeApi(new StubTransport(core, 0));
    const { asked, ask } = asker();
    askCipherInstall(ask, api, '/media/prac-module', () => {});
    askCipherRemove(ask, api, 'prac-cipher', () => {});
    expect(asked.map((a) => a.typed)).toEqual(['INSTALL', 'REMOVE']);
    expect(await yes(asked[0])).toEqual({ text: t('act.cipher.slot-line', { slot: t('act.cipher.slot', { name: 'prac-cipher', version: ' 2', builtin: '', usable: '' }) }) });
    expect(await yes(asked[1])).toEqual({ text: t('act.cipher.slot-line', { slot: t('act.cipher.slot', { name: 'pna-aes', version: ' 1', builtin: t('act.cipher.builtin'), usable: '' }) }) });
    expect(String((await api.cipher_install('/media/bad')).error)).toMatch(/slot check/);
  });
  it("identity: a service's own calls, typed again; empty is listen only where its table says so; a reload not sent is said", async () => {
    const core = new StubCore();
    const api = makeApi(new StubTransport(core, 0));
    expect(callsOf('n0call')).toEqual(['N0CALL']);
    expect(callsOf('A'.repeat(16), 'Amateur')).toBe(amateurCallError('A'.repeat(16)));
    expect(callsOf('', 'Amateur')).toBe(t('act.ident.type', { what: t('act.ident.what', { name: 'Amateur' }) }));
    const svc = { service: 'amateur', name: 'Amateur', listenOnlyWithoutCall: true };
    const { asked, ask } = asker();
    askIdentitySet(ask, api, svc, ['N0CALL', 'N0CALL@'], () => {});
    expect(asked[0].typed).toBe('N0CALL');
    expect(lines(asked[0])).toContain(t('act.ident.listen-only', { name: 'Amateur' }));
    expect(await yes(asked[0])).toEqual({ text: t('act.ident.set', { name: 'Amateur', got: 'N0CALL, N0CALL@', scanner: t('act.ident.scanner-has'), err: '' }), error: false });
    expect(core.calls.find((c) => c.cmd === 'identity_set')).toMatchObject({ service: 'amateur', addresses: 'N0CALL N0CALL@' });
    core.reloadIdentityOk = false;
    askIdentitySet(ask, api, svc, ['N0CALL'], () => {});
    expect(await yes(asked[1])).toEqual({ text: t('act.ident.set', {
      name: 'Amateur', got: 'N0CALL', err: '',
      scanner: t('act.ident.scanner-not-told', {
        note: t('act.note', { note: 'the scanner could not be told: it reads the file at its next start' }),
      }),
    }), error: true });
    expect(await api.identity_set('amateur', '')).toMatchObject({ ok: true, service: 'amateur', listen_only: true });
    expect(await api.identity_get('amateur')).toMatchObject({ ok: true, service: 'amateur', addresses: [], listen_only: true });
    expect(await api.identity_get()).toMatchObject({ ok: true, identities: [{ service: 'amateur' }] });
    // A service whose table names no identity file keys with the station's own address.
    expect(await api.identity_set('mars', 'AAM491')).toMatchObject({ ok: false, error: "the mars service keys without a call of its own: its calls are the station's own address" });
    expect(await api.identity_get('moon')).toMatchObject({ ok: false, error: 'no table for service `moon`' });
  });
  it('training: settings_set goes to the practice store, not the real one', async () => {
    const core = new StubCore();
    const api = makeApi(new StubTransport(core, 0));
    await api.training({ on: true });
    expect((await withYes(() => api.settings_set({ key: 'expire_h', value: '24' }))).ok).toBe(true);
    expect(core.practice!.settings.op.value('expire-h')).toBe('24');
    expect(core.settings.op.value('expire-h')).toBe('0');
  });
});

describe("CHANNELS: the table of record and its reload (stage 3; docs/station-controller.md, 'The view and the reload')", () => {
  it('the reload is one y, through the core; the plan then holds the table\'s rows, and its question names no frequency or mode', async () => {
    const core = new StubCore();
    const api = makeApi(new StubTransport(core, 0));
    const { asked, ask } = asker();
    let after = 0;
    askChannelsReload(ask, api, () => void after++);
    expect(asked).toHaveLength(1);
    expect(asked[0].typed).toBeUndefined();
    for (const t of [...lines(asked[0]), asked[0].question, asked[0].title]) expect(t).not.toMatch(/frequency|\bmode\b|\bdial\b|\d{4,}/i);
    expect(changes(core)).toEqual([]);
    const r = await yes(asked[0]);
    expect(r).toEqual({ text: [
      t('act.reload.counts', { added: 1, changed: 0, same: 0 }),
      t('act.reload.not-loadable', { names: 'Prac wide' }),
      t('act.reload.naming', { rows: 1 }),
    ].join('; ') });
    expect(after).toBe(1);
    expect(core.calls.filter((c) => c.cmd === 'channels_reload')).toEqual([expect.objectContaining({ cmd: 'channels_reload' })]);
    const rows = channelRows(await api.channels_list());
    expect(rows.find((x) => x.name === 'PRAC-R')).toMatchObject({ held: true, inRecord: true, mode: 'USB', source: 'table of record', use: 'NET', label: 'PRAC-R' });
    expect(sourceText(rows.find((x) => x.name === 'PRAC-R')!)).toBe('table of record');
    // Again: nothing changes.
    askChannelsReload(ask, api, () => {});
    expect(await yes(asked[1])).toEqual({ text: [
      t('act.reload.counts', { added: 0, changed: 0, same: 1 }),
      t('act.reload.not-loadable', { names: 'Prac wide' }),
      t('act.reload.naming', { rows: 1 }),
    ].join('; ') });
  });
  it('a row of the table keeps the table\'s service and is not removed; its label, use and ports are the core\'s to change', async () => {
    const core = new StubCore();
    const api = makeApi(new StubTransport(core, 0));
    await withYes(() => api.channels_reload());
    const svc = servicesOf(await api.services_list());
    const rows = channelRows(await api.channels_list());
    const r = rows.find((x) => x.name === 'PRAC-R')!;
    const other = svc.find((x) => x.service !== r.service)!.service;
    const edit = { old: r, name: 'PRAC-R', label: 'PRAC-HFN-R', use: 'NET', ant_rx: '1', ant_tx: '1', service: other };
    expect(channelOf(edit, rows.map((x) => x.name), svc)).toBe(expectedSheetText('channels-problem.service-record', { name: 'PRAC-R' }));
    expect(channelOf({ ...edit, service: r.service }, rows.map((x) => x.name), svc)).toMatchObject({ label: 'PRAC-HFN-R', service: r.service });
    // The core holds the same line.
    expect((await withYes(() => api.channel_put({ name: 'PRAC-R', service: other }))).error).toBe(`channel PRAC-R is a channel of the table of record, in service ${r.service}: the table gives its service`);
    expect((await withYes(() => api.channel_remove('PRAC-R'))).error).toBe('channel PRAC-R is a channel of the table of record: it leaves with the table');
    expect(await withYes(() => api.channel_put({ name: 'PRAC-R', label: 'prac-hfn-r' }))).toMatchObject({ ok: true, result: 'replaced' });
    const now = channelRows(await api.channels_list()).find((x) => x.name === 'PRAC-R')!;
    expect(sourceText(now)).toBe(expectedSheetText('channels-source.edited'));
    // A reload keeps a label the operator gave.
    expect(await withYes(() => api.channels_reload())).toMatchObject({ ok: true, replaced: 1 });
    expect(channelRows(await api.channels_list()).find((x) => x.name === 'PRAC-R')).toMatchObject({ label: 'PRAC-HFN-R', source: 'table of record' });
  });
  it("the controller's refusal comes back as the core's error; a controller not answering shows no table", async () => {
    const core = new StubCore();
    const api = makeApi(new StubTransport(core, 0));
    core.settings.recordBusy = true;
    const { asked, ask } = asker();
    askChannelsReload(ask, api, () => {});
    expect(await yes(asked[0])).toEqual({ text: t('confirm.refused', { refused: t('act.refused.reloaded'), why: 'the station controller: a claim is held or a send waits: reload when the radios are free' }), error: true });
    core.settings.controller = false;
    const ch = await api.channels_list();
    expect(recordText(ch)).toBe(t('channels-record.none', { why: "the station controller isn't answering: the table of record is not shown" }));
    expect(channelRows(ch).every((x) => x.held && !x.inRecord && x.mode === '')).toBe(true);
    expect(recordText({ ok: true })).toBe(expectedSheetText('channels-record.not-asked'));
  });
  it('on the screen: r asks, Del on a row of the table is refused, Enter on a row not yet loaded says r', async () => {
    const { core } = setup({ screen: 'CHANNELS' });
    await waitFor(() => expect(screen.getByTestId('channels-row-3').textContent).toMatch(/PRAC-R/));
    for (let i = 0; i < 4; i++) key('ArrowDown');
    key('Enter');
    expect(help()).toBe(t('channels-say.not-held', { name: 'PRAC-R' }));
    expect(screen.queryByTestId('channels-edit')).toBeNull();
    await act(async () => { await withYes(() => core.settings.handle({ cmd: 'channels_reload' }) as never); });
    key('g');
    await waitFor(() => expect(screen.getByTestId('channels-row-3').textContent).toMatch(/PRAC-R.*USB.*table of record$/));
    key('Delete');
    expect(help()).toBe(expectedSheetText('channels-say.record-remove', { name: 'PRAC-R' }));
    key('Enter');
    expect((screen.getByTestId('f-service') as HTMLSelectElement).disabled).toBe(true);
    key('Escape');
    key('r');
    await waitFor(() => expect(screen.getByTestId('confirm').textContent).toContain(expectedSheetText('act.reload.l1')));
    expect(body()).not.toMatch(STUB_FREQ);
  });
});

describe('no reply carries a frequency (core/secrets.ts scrubReply)', () => {
  const reply = { ok: true, channels: [{ name: 'A', frequency_hz: 1_111_000, freq_note: 'x', mode: 'USB' }, { name: 'B', frequency_hz: 4_444_000 }], dial_hz: 5 };
  it('takes every frequency key out of every reply, channels_list included', () => {
    for (const cmd of ['channels_list', 'channels_get_full', 'settings_list']) {
      const out = scrubReply(cmd, reply) as { channels: Record<string, unknown>[] } & Record<string, unknown>;
      expect(out.channels.map((c) => Object.keys(c)), cmd).toEqual([['name', 'mode'], ['name']]);
      expect(out.dial_hz, cmd).toBeUndefined();
    }
  });
  it("CHANNELS' rows have no frequency field to draw; the mode is the table of record's", () => {
    const rows = channelRows(scrubReply('channels_list', reply));
    expect(rows.map((r) => Object.keys(r).sort())[0]).toEqual(['ant_rx', 'ant_tx', 'held', 'id', 'inRecord', 'label', 'loadable', 'mode', 'name', 'service', 'source', 'use']);
    expect(rows[0].mode).toBe('USB');
  });
});

describe('the screens', () => {
  it('SETTINGS: the rows with class and gate; Enter on a row the core marks locked says why and sends nothing', async () => {
    const core = new StubCore();
    // A core that lists a locked row without all (the 18d33ed core shows them only with all Y).
    const handle = core.settings.op.handle.bind(core.settings.op);
    core.settings.op.handle = (req) => {
      const r = handle(req);
      if (req.cmd === 'settings_list' && r?.ok) (r.settings as Record<string, unknown>[]).push({ key: 'prac-locked', group: 'Traffic', label: 'Practice row', type: 'text', class: 'locked', gate: 'none', applies: 'now', value: 'v', help: 'set in appliance.conf on this box' });
      return r;
    };
    setup({ screen: 'SETTINGS' }, core);
    await waitFor(() => expect(screen.getByTestId('settings-rows').textContent).toContain('Practice row'));
    const text = screen.getByTestId('settings-rows').textContent ?? '';
    for (const w of ['Station call', 'PTT line', 'locked', 'operator', 'confirm', '0 to 720 h', 'RTS, DTR']) expect(text).toContain(w);
    for (const w of ['store-root', 'api-port', 'tx-cmd']) expect(text).not.toContain(w);
    const n = screen.queryAllByTestId(/^settings-rows-row-\d+$/).findIndex((e) => /Practice row/.test(e.textContent ?? ''));
    fireEvent.click(screen.getByTestId(`settings-rows-row-${n}`));
    key('Enter');
    expect(help()).toBe(t('settings.locked', { label: 'Practice row', why: 'set in appliance.conf on this box' }));
    expect(screen.queryByTestId('setting-edit')).toBeNull();
    expect(screen.queryByTestId('confirm')).toBeNull();
    expect(changes(core)).toHaveLength(0);
  });
  it('SETTINGS: Enter on an operator row opens its box with the value in it; Ctrl+Enter asks', async () => {
    const { core } = setup({ screen: 'SETTINGS' });
    await waitFor(() => expect(screen.getByTestId('settings-rows')).toBeTruthy());
    expect(core.calls.some((c) => c.cmd === 'settings_list')).toBe(true);
    const n = screen.queryAllByTestId(/^settings-rows-row-\d+$/).findIndex((e) => /Expire after/.test(e.textContent ?? ''));
    fireEvent.click(screen.getByTestId(`settings-rows-row-${n}`));
    key('Enter');
    const box = screen.getByTestId('f-setting') as HTMLInputElement;
    expect(box.value).toBe('0');
    fireEvent.change(box, { target: { value: '96' } });
    key('Enter', { ctrlKey: true });
    await waitFor(() => expect(screen.getByTestId('confirm').textContent).toMatch(/Expire after: 0 h becomes 96 h/));
    expect(screen.getByTestId('confirm-typed')).toBeTruthy();
    expect(changes(core)).toHaveLength(0);
  });
  it('SETTINGS on a core without the calls: "not available", and the box\'s own lines still show', async () => {
    const core = new StubCore();
    core.settings.served = false;
    setup({ screen: 'SETTINGS' }, core);
    await waitFor(() => expect(screen.getByTestId('settings-why').textContent).toBe(t('settings.unavailable.no-call', { call: 'settings_list', ask: 34 })));
    // The box's own lines moved to DETAILS in the new profile (ui7-keys-settings.test.tsx): none here.
    expect(screen.queryByTestId('settings-table')).toBeNull();
  });
  it('SETTINGS n, c and b open SCHEDULE, CHANNELS and BOOK', async () => {
    setup({ screen: 'SETTINGS' });
    for (const [k, idv] of [['n', 'SCHEDULE'], ['c', 'CHANNELS'], ['b', 'BOOK']]) {
      key(k);
      expect(screen.getByTestId('screen-id').textContent).toBe(idv);
      key('Escape');
      expect(screen.getByTestId('screen-id').textContent).toBe('SETTINGS');
    }
  });
  it('SCHEDULE: the list in the core\'s fields; Enter opens the picked net prefilled; Del asks', async () => {
    setup({ screen: 'SCHEDULE' });
    await waitFor(() => expect(screen.getByTestId('schedule-row-1').textContent).toMatch(/PRACTICE NET.*SUN,MON,TUE,WED,THU,FRI,SAT.*0100Z.*60.*PRAC-B.*PRAC-NCS.*PRAC-NCS,PRAC-TWO.*by itself/));
    expect(screen.getByTestId('schedule-row-0').textContent).toMatch(/PRACTICE DRILL.*SAT.*1400Z.*30.*yes.*by hand/);
    expect(body()).not.toMatch(/gale-rx/);
    key('ArrowDown');
    key('ArrowDown');
    key('Enter');
    expect((screen.getByTestId('f-name') as HTMLInputElement).value).toBe('PRACTICE NET');
    expect((screen.getByTestId('f-name') as HTMLInputElement).readOnly).toBe(true);
    expect((screen.getByTestId('f-time') as HTMLInputElement).value).toBe('0100');
    expect((screen.getByTestId('f-channel') as HTMLInputElement).value).toBe('PRAC-B');
    expect((screen.getByTestId('f-roster') as HTMLInputElement).value).toBe('PRAC-NCS,PRAC-TWO');
    key('Escape');
    key('Delete');
    await waitFor(() => expect(screen.getByTestId('confirm').textContent).toMatch(/Remove the net PRACTICE NET/));
  });
  it('BOOK: the entries in the core\'s fields; the add-heard row not in this core; Enter prefilled; t sends nothing', async () => {
    const { core } = setup({ screen: 'BOOK' });
    await waitFor(() => expect(screen.getByTestId('book-row-0').textContent).toMatch(/PRACTICE ALL.*collective.*PRACTICE NCS, PRACTICE TWO.*mars/));
    expect(screen.getByTestId('book-row-1').textContent).toMatch(/PRACTICE NCS.*station.*PRAC-NCS.*PRACNCS.*mars.*net control.*local/);
    await waitFor(() => expect(screen.getByTestId('book-auto').textContent).toContain(t('book-auto-unavailable', { why: t('book-auto.missing') })));
    key('ArrowDown');
    key('ArrowDown');
    key('Enter');
    expect((screen.getByTestId('f-call') as HTMLInputElement).value).toBe('PRAC-NCS');
    expect((screen.getByTestId('f-ri') as HTMLInputElement).value).toBe('PRACNCS');
    expect((screen.getByTestId('f-service') as HTMLSelectElement).value).toBe('mars');
    key('Escape');
    key('t');
    expect(help()).toMatch(/core ask 30/);
    expect(screen.queryByTestId('confirm')).toBeNull();
    expect(changes(core)).toHaveLength(0);
  });
  it("STATION: the call is operator (gate confirm), never \"set once\"; each worked service with an identity file shows its calls; no world", async () => {
    const core = new StubCore();
    core.radio.worked = new Set(['mars', 'amateur']);
    setup({ screen: 'STATION' }, core);
    await waitFor(() => expect(screen.getByTestId('station-rows').textContent).toMatch(/Station call.*AAM491.*operator, confirm/));
    expect(screen.getByTestId('station-rows').textContent).toMatch(/Service calls.*set with identity_set/);
    expect(screen.getByTestId('station-rows').textContent).not.toMatch(/World/);
    expect(screen.queryByTestId('keying-world')).toBeNull();
    expect(screen.queryByTestId('station-call-locked')).toBeNull();
    expect(body()).not.toMatch(/set once/);
    await waitFor(() => expect(screen.getByTestId('station-service-call').textContent).toBe('N0CALL'));
    expect(screen.getAllByTestId('station-service-call')).toHaveLength(1);
    expect(screen.getByTestId('station-service-call').getAttribute('data-service')).toBe('amateur');
    fireEvent.click(screen.getByTestId('station-rows-row-0'));
    key('Enter');
    expect((screen.getByTestId('f-setting') as HTMLInputElement).value).toBe('AAM491');
    fireEvent.change(screen.getByTestId('f-setting'), { target: { value: 'aam498' } });
    key('Enter', { ctrlKey: true });
    await waitFor(() => expect(screen.getByTestId('confirm').textContent).toMatch(/Station call: AAM491 becomes AAM498/));
    expect(screen.getByTestId('confirm-typed')).toBeTruthy();
  });
  it("STATION a: a service's call box; LISTEN ONLY and its identity file's error while there is none", async () => {
    const core = new StubCore();
    core.radio.worked = new Set(['mars', 'amateur']);
    core.radio.calls.amateur = [];
    core.radio.ownError.amateur = 'own_address.txt: line 1 is not a call';
    setup({ screen: 'STATION' }, core);
    await waitFor(() => expect(screen.getByTestId('station-service-call').textContent).toBe(expectedSheetText('station-service-call.listen-only')));
    expect(screen.getByTestId('own-error').textContent).toBe(t('own-error', { name: 'Amateur', error: 'own_address.txt: line 1 is not a call' }));
    key('a');
    const box = screen.getByTestId('f-service-call') as HTMLInputElement;
    expect(document.activeElement).toBe(box);
    fireEvent.change(box, { target: { value: 'n0call' } });
    fireEvent.keyDown(box, { key: 'Enter' });
    await waitFor(() => expect(screen.getByTestId('confirm').textContent).toMatch(/Amateur call becomes N0CALL/));
    expect(core.calls.filter((c) => c.cmd === 'identity_set')).toEqual([]);
  });
  it('STATION g says what it read (walk defect 14)', async () => {
    const core = new StubCore();
    core.radio.worked = new Set(['mars', 'amateur']);
    setup({ screen: 'STATION' }, core);
    await waitFor(() => expect(screen.getByTestId('station-service-call').textContent).toBe('N0CALL'));
    const before = core.calls.filter((c) => c.cmd === 'settings_list').length;
    key('g');
    await waitFor(() => expect(help()).toBe(expectedSheetText('station-read.ok')));
    expect(core.calls.filter((c) => c.cmd === 'settings_list').length).toBeGreaterThan(before);
  });
  it('STATION a with a call set: the box holds that call; Enter on it unchanged sets nothing (walk defect 13)', async () => {
    const core = new StubCore();
    core.radio.worked = new Set(['mars', 'amateur']);
    setup({ screen: 'STATION' }, core);
    await waitFor(() => expect(screen.getByTestId('station-service-call').textContent).toBe('N0CALL'));
    key('a');
    const box = screen.getByTestId('f-service-call') as HTMLInputElement;
    await waitFor(() => expect(box.value).toBe('N0CALL'));
    fireEvent.keyDown(box, { key: 'Enter' });
    expect(help()).toBe(t('call-prompt.already', { name: 'Amateur', call: 'N0CALL' }));
    expect(screen.queryByTestId('confirm')).toBeNull();
    expect(core.calls.filter((c) => c.cmd === 'identity_set')).toHaveLength(0);
  });
  it('SETTINGS: the services the core lists, each with its state; s picks, Space turns one off or on, Ctrl+Enter asks one question; nothing is sent before it', async () => {
    const core = new StubCore();
    setup({ screen: 'SETTINGS' }, core);
    const rows = () => screen.queryAllByTestId(/^services-rows-row-\d+$/);
    await waitFor(() => expect(rows()).toHaveLength(2));
    expect(rows().map((r) => r.getAttribute('data-id'))).toEqual(['mars', 'amateur']);
    expect(rows()[0].textContent).toMatch(/^MARSon/);
    expect(rows()[1].textContent).toMatch(/^Amateuroff/);
    // The core's `services` row opens the same pick, never the plain editor.
    expect(screen.getByTestId('settings-rows').textContent).toContain(core.settings.op.table.find((row) => row.key === 'services')!.label);
    key('s');
    await waitFor(() => expect(screen.getAllByTestId('service-pick').map((x) => x.textContent)).toEqual([expectedSheetText('service-pick.work'), expectedSheetText('service-pick.off')]));
    key('ArrowDown');
    key('ArrowDown');
    key(' ');
    expect(screen.getAllByTestId('service-pick').map((x) => x.textContent)).toEqual([expectedSheetText('service-pick.work'), expectedSheetText('service-pick.work')]);
    key('Enter', { ctrlKey: true });
    await waitFor(() => expect(screen.getByTestId('confirm').textContent).toContain(expectedSheetText('act.svc.turned-on', { names: 'Amateur' })));
    expect(screen.getByTestId('confirm').textContent).toContain(expectedSheetText('act.set.ask'));
    expect(core.calls.filter((c) => c.cmd === 'settings_set')).toHaveLength(0);
  });
  it('SETTINGS: a service whose table keeps it off is shown and can never be picked on', async () => {
    const core = new StubCore();
    const h = core.handle.bind(core);
    core.handle = (req) => {
      const r = h(req);
      if (req.cmd === 'services_list') r.services = (r.services as Record<string, unknown>[]).map((x) => (x.service === 'amateur' ? { ...x, can_turn_on: false, worked: false } : x));
      return r;
    };
    setup({ screen: 'SETTINGS' }, core);
    await waitFor(() => expect(screen.getByTestId('services-rows-row-1').textContent).toContain(expectedSheetText('service-state.table')));
    key('s');
    key('ArrowDown');
    key('ArrowDown');
    key(' ');
    expect(help()).toBe(t('settings.cant-turn-on', { name: 'Amateur' }));
    expect(screen.getAllByTestId('service-pick')[1].textContent).toBe('-');
  });
  it('SETTINGS: a host-plumbing row the core calls operator is locked in the kiosk, and nothing is sent (review 2)', async () => {
    const core = new StubCore();
    core.settings.op.table.push({ key: 'store_root', group: 'Station', label: 'Data store', type: 'text', class: 'operator', gate: 'none', applies: 'restart', def: 'set' } as OpRow);
    setup({ screen: 'SETTINGS' }, core);
    await waitFor(() => expect(screen.getByTestId('settings-rows').textContent).toContain(core.settings.op.table.find((row) => row.key === 'store_root')!.label));
    const n = screen.queryAllByTestId(/^settings-rows-row-\d+$/).findIndex((e) => /Data store/.test(e.textContent ?? ''));
    expect(screen.getByTestId(`settings-rows-row-${n}`).textContent).toMatch(/locked/);
    fireEvent.click(screen.getByTestId(`settings-rows-row-${n}`));
    key('Enter');
    expect(help()).toBe(t('settings.locked', { label: 'Data store', why: hostWhy() }));
    expect(screen.queryByTestId('setting-edit')).toBeNull();
    expect(core.calls.filter((c) => c.cmd === 'settings_set')).toHaveLength(0);
  });
  it('LISTEN ONLY never vanishes: a services list that cannot be read says "LISTEN ONLY? status unknown" (review 5)', async () => {
    const core = new StubCore();
    const h = core.handle.bind(core);
    core.handle = (req) => (req.cmd === 'services_list' ? { ok: false, error: 'no reply' } : h(req));
    setup({ screen: 'MAIN' }, core);
    await waitFor(() => expect(screen.getByTestId('listen-only').getAttribute('data-text-id')).toBe('listen-only.unknown-why'));
    expect(screen.queryByTestId('f-service-call')).toBeNull();
  });
  it('the call box takes the keys only at startup, never mid-session (review nit)', async () => {
    const core = new StubCore();
    core.radio.worked = new Set(['mars', 'amateur']);
    core.radio.calls.amateur = [];
    const now = Date.now();
    const spy = vi.spyOn(Date, 'now').mockReturnValue(now + 60_000);
    try {
      setup({ screen: 'MAIN' }, core);
      await waitFor(() => expect(screen.getByTestId('f-service-call')).toBeTruthy());
      await act(async () => { await new Promise((r) => setTimeout(r, 30)); });
      expect(document.activeElement).not.toBe(screen.getByTestId('f-service-call'));
    } finally {
      spy.mockRestore();
    }
  });
  it('CHANNELS: no frequency, unit or mode box; a label change is one y, a transmit antenna change typed first', async () => {
    const { core } = setup({ screen: 'CHANNELS' });
    await waitFor(() => expect(screen.getByTestId('channels-row-0')).toBeTruthy());
    key('ArrowDown');
    key('Enter');
    for (const id of ['f-frequency', 'f-unit', 'f-mode', 'f-world']) expect(screen.queryByTestId(id), id).toBeNull();
    expect(document.activeElement).toBe(screen.getByTestId('f-label'));
    fireEvent.change(screen.getByTestId('f-label'), { target: { value: '7345.5' } });
    key('Enter', { ctrlKey: true });
    expect(help()).toBe(t('channels-say.not-saved', { why: t('rule.label') }));
    fireEvent.change(screen.getByTestId('f-label'), { target: { value: 'prac-hfn-a' } });
    key('Enter', { ctrlKey: true });
    await waitFor(() => expect(screen.getByTestId('confirm').textContent).toContain(expectedSheetText('act.ask.save')));
    expect(screen.getByTestId('confirm').textContent).toMatch(/label PRAC-HFN-A/);
    expect(screen.getByTestId('confirm').textContent).not.toMatch(/Type PRAC-A/);
    expect(changes(core)).toHaveLength(0);
    key('Escape');
    await waitFor(() => expect(screen.queryByTestId('confirm')).toBeNull());
    fireEvent.change(screen.getByTestId('f-ant_tx'), { target: { value: '2' } });
    key('Enter', { ctrlKey: true });
    await waitFor(() => expect(screen.getByTestId('confirm').textContent).toContain(expectedSheetText('act.type.save', { word: 'PRAC-A' })));
    expect(screen.getByTestId('confirm').textContent).toMatch(/transmit antenna 2 \(was 1\)/);
    expect(changes(core)).toHaveLength(0);
  });
  it('FORMS CHANNEL (and key open, handout, restore) take the typed gate, as CHANNELS does', () => {
    const { asked, ask } = asker();
    const api = makeApi(new StubTransport(new StubCore(), 0));
    for (const [form, cmd] of [['CHANNEL', 'channel_put'], ['KEY_OPEN', 'key_open'], ['HANDOUT_LOAD', 'handout_import'], ['RESTORE', 'station_restore'], ['BOOK', 'book_put']]) {
      askSubmit(ask, api, { form, title: form, origin: 'built in', fields: [], values: {}, fixed: {}, actions: [{ cmd }], refuse: () => {}, after: () => {} });
    }
    expect(asked.map((a) => a.typed)).toEqual(['CHANNEL', 'KEY_OPEN', 'HANDOUT_LOAD', 'RESTORE', undefined]);
    expect(asked[0].question).toBe(expectedSheetText('forms-gates.type-question', { form: 'CHANNEL' }));
  });
  it('MAIN at startup: listen only shows LISTEN ONLY and asks for the call, its box taking the keys once', async () => {
    const core = new StubCore();
    core.radio.worked = new Set(['mars', 'amateur']);
    core.radio.calls.amateur = [];
    setup({ screen: 'MAIN' }, core);
    await waitFor(() => expect(screen.getByTestId('listen-only').getAttribute('data-text-id')).toBe('listen-only'));
    await waitFor(() => expect(document.activeElement).toBe(screen.getByTestId('f-service-call')));
    fireEvent.change(screen.getByTestId('f-service-call'), { target: { value: 'A'.repeat(17) } });
    fireEvent.keyDown(screen.getByTestId('f-service-call'), { key: 'Enter' });
    expect(help()).toBe(t('call-prompt.not-set', { why: amateurCallError('A'.repeat(17)) }));
    expect(screen.queryByTestId('confirm')).toBeNull();
    // A station with a call: no prompt, no LISTEN ONLY.
    cleanup();
    setup({ screen: 'MAIN' });
    await act(async () => { await new Promise((r) => setTimeout(r, 30)); });
    expect(screen.queryByTestId('call-prompt')).toBeNull();
    expect(body()).not.toMatch(/LISTEN ONLY/);
  });
  it("CHANNELS: the plan by designator and label and the table of record's rows with their mode and source, never a frequency; Enter prefills every box", async () => {
    setup({ screen: 'CHANNELS' });
    await waitFor(() => expect(screen.getByTestId('channels-row-0').textContent).toMatch(/PRAC-A.*PRAC-NET-A.*NET.*-.*1.*1.*entered by hand/));
    expect(screen.getByTestId('channels-row-2').textContent).toMatch(/PRAC-C.*SCAN.*2.*1.*frequency card/);
    expect(screen.getByTestId('channels-row-3').textContent).toMatch(/PRAC-R.*NET.*USB.*table of record, not loaded: r reloads/);
    expect(screen.getByTestId('channels-row-4').textContent).toMatch(/Prac wide.*LSB.*table of record, not loaded: not a designator the core takes/);
    expect(screen.getByTestId('channels-record').textContent).toBe(t('channels-record', {
      n: 2, read: t('channels-record.read', { at: '2026-11-29T15:00:00.000Z' }), refused: '',
    }));
    expect(body()).toMatch(/ServiceModeAnt RX/);
    expect(body()).not.toMatch(STUB_FREQ);
    key('ArrowDown');
    key('Enter');
    expect((screen.getByTestId('f-label') as HTMLInputElement).value).toBe('PRAC-NET-A');
    expect((screen.getByTestId('f-use') as HTMLInputElement).value).toBe('NET');
  });
  it('KEYS: the keys held, the cipher slot, and the key tape and cipher keys; the tape box never shows its text', async () => {
    setup({ screen: 'KEYS' });
    // Each key with the core's CNSA 2.0 label beside it: keys held (keys_list) and keys now (rally_status).
    await waitFor(() => expect(screen.getByTestId('keys-tape').textContent).toContain(t('keys-tape', { held: 'PRAC1' + t('keys.key-beside', { beside: 'PRACTICE-NET, not CNSA 2.0 compliant' }) })));
    await waitFor(() => expect(screen.getByTestId('keys-now').textContent).toBe(t('keys-now', {
      keys: 'PRAC1' + t('keys.key-beside', { beside: 'PRACTICE-NET, not CNSA 2.0 compliant' }),
    })));
    await waitFor(() => expect(screen.getByTestId('keys-cipher').textContent).toMatch(/Cipher slot: pna-aes \(built in\), version 1/));
    for (const k of ['L', 'O', 'Z', 'I', 'R']) expect(screen.getByTestId(`action-${k}`)).toBeTruthy();
    key('L');
    expect((screen.getByTestId('f-tape') as HTMLTextAreaElement).style.getPropertyValue('-webkit-text-security')).toBe('disc');
    key('Escape');
    key('R');
    expect(help()).toContain(expectedSheetText('keys.nothing-to-remove'));
  });
  it('no screen draws a frequency, CHANNELS included, against a core that leaks them: lists, editors, questions and refusals', async () => {
    const skip = new Set(['guide']);
    const leaky = () => {
      const c = new StubCore();
      c.settings.leak = true;
      return c;
    };
    // CHANNELS against the leaky core: its rows show, the leaked use does not, and no stub frequency.
    const { core } = setup({ screen: 'CHANNELS' }, leaky());
    await waitFor(() => expect(body()).toMatch(/PRAC-LEAK/));
    expect(body()).not.toMatch(STUB_FREQ);
    cleanup();
    const settle = () => act(async () => { await new Promise((r) => setTimeout(r, 30)); });
    const clean = (where: string) => {
      expect(body(), where).not.toMatch(LEAK_FREQ);
      expect(body(), where).not.toMatch(STUB_FREQ);
    };
    for (const s of SCREENS.filter((x) => !skip.has(x.id))) {
      const c = leaky();
      setup({ screen: s.id }, c);
      await settle();
      clean(s.id);
      cleanup();
    }
    // SETTINGS: every row's editor and its question; the leaked rows are not there to open.
    const c = leaky();
    setup({ screen: 'SETTINGS' }, c);
    await waitFor(() => expect(screen.getByTestId('settings-rows')).toBeTruthy());
    expect(screen.getByTestId('settings-rows').textContent).toContain('Plain row');
    const n = screen.queryAllByTestId(/^settings-rows-row-\d+$/).length;
    for (let i = 0; i < n; i++) {
      fireEvent.click(screen.getByTestId(`settings-rows-row-${i}`));
      key('Enter');
      clean(`SETTINGS row ${i} editor`);
      if (screen.queryByTestId('setting-edit')) {
        key('Enter', { ctrlKey: true });
        await settle();
        clean(`SETTINGS row ${i} question`);
        if (screen.queryByTestId('confirm')) fireEvent.keyDown(screen.getByTestId('confirm'), { key: 'n' });
        key('Escape');
      }
    }
    cleanup();
    // SCHEDULE and BOOK: the leaked record's editor and its removal question.
    for (const [sid, list] of [['SCHEDULE', 'schedule'], ['BOOK', 'book']] as const) {
      setup({ screen: sid }, leaky());
      await waitFor(() => expect(screen.queryAllByTestId(new RegExp(`^${list}-row-\\d+$`)).length).toBeGreaterThan(2));
      const rows = screen.queryAllByTestId(new RegExp(`^${list}-row-\\d+$`));
      fireEvent.click(rows[rows.length - 1]);
      key('Enter');
      clean(`${sid} editor`);
      key('Escape');
      key('Delete');
      await settle();
      clean(`${sid} question`);
      cleanup();
    }
    // A refusal that names a frequency: the line after the question never shows it.
    const c2 = leaky();
    const api = makeApi(new StubTransport(c2, 0));
    const plain = (await rowsOf(c2)).find((r) => r.key === 'leak-plain')!;
    const { asked, ask } = asker();
    askSet(ask, api, plain, 'b', () => {}, () => {});
    const out = await yes(asked[0]);
    expect(JSON.stringify(out)).not.toMatch(LEAK_FREQ);
    expect(out).toEqual({ text: t('settings.fail.error', { refused: t('act.refused.set'), err: freqNotShown() }), error: true });
    expect(core.calls.some((x) => x.cmd === 'channels_list')).toBe(true);
  });
});

describe('ALE follow-on replies in Settings', () => {
  it('requests its own standing grant and revokes it independently', async () => {
    const core = new StubCore();
    core.standing.add('ale');
    core.standing.add('ale_follow_on');
    const api = makeApi(new StubTransport(core, 0));
    const { asked, ask } = asker();
    askAleFollowOnReplies(ask, api, false, () => undefined);
    expect(asked[0].gate).toBe('traffic');
    expect(asked[0].service).toMatchObject({ items: { auto: 'ale_follow_on' }, standing: 'ALE follow-on replies' });
    expect(changes(core)).toHaveLength(0);
    askAleFollowOnReplies(ask, api, true, () => undefined);
    expect(await yes(asked[1])).toMatchObject({ text: 'ALE follow-on replies off' });
    expect(core.standing.has('ale_follow_on')).toBe(false);
    expect(core.standing.has('ale')).toBe(true);
  });
});

describe('SETTINGS a: ALE answers, the standing grant of ale (Alex, 2026-11-30)', () => {
  it('ON is a standing grant of ale under the traffic gate: the act changes nothing, the y grants it', async () => {
    const core = new StubCore();
    const api = makeApi(new StubTransport(core, 0));
    const { asked, ask } = asker();
    let after = 0;
    askAleAnswers(ask, api, false, () => void after++);
    const spec = asked[0];
    expect(spec.gate).toBe('traffic');
    expect(spec.service).toMatchObject({ items: { auto: 'ale' }, standing: t('act.ale.on.standing') });
    expect(spec.question).toBe(expectedSheetText('act.ale.on.ask'));
    expect(lines(spec)).toEqual(aleAnswersOnLines());
    expect(lines(spec).join(' ')).toContain(expectedSheetText('act.ale.on.l2'));
    const before = changes(core).length;
    expect(await yes(spec)).toEqual({ text: expectedSheetText('act.ale.on.done') });
    expect(changes(core).length).toBe(before);
    expect(after).toBe(1);
  });
  it('OFF is asked, and its act is standing_off {mode: ale}', async () => {
    const core = new StubCore();
    core.standing.add('ale');
    const api = makeApi(new StubTransport(core, 0));
    const { asked, ask } = asker();
    askAleAnswers(ask, api, true, () => undefined);
    const spec = asked[0];
    expect(spec.question).toBe(expectedSheetText('act.ale.off.ask'));
    expect(spec.gate).toBeUndefined();
    expect(core.calls.filter((c) => c.cmd === 'standing_off')).toHaveLength(0);
    expect(await yes(spec)).toEqual({ text: expectedSheetText('act.ale.off.done') });
    expect(core.calls.filter((c) => c.cmd === 'standing_off').map((c) => c.mode)).toEqual(['ale']);
    expect(core.standing.has('ale')).toBe(false);
  });
  it('the screen reads ALE answers from the steps row, never from status.keying.standing (a step grant is the controller\'s)', async () => {
    const core = new StubCore();
    core.radio.worked = new Set(['mars', 'amateur']);
    const h = core.handle.bind(core);
    let rowOk = false;
    core.handle = (req) => {
      const r = h(req);
      if (req.cmd === 'status' && r.keying && typeof r.keying === 'object') r.keying = { ...(r.keying as object), standing: rowOk ? [] : ['ale'] };
      if (req.cmd === 'steps' && r.steps && typeof r.steps === 'object') {
        r.steps = { ...(r.steps as object), ale_answer: { ok: rowOk, applies: true, why: rowOk ? '' : 'not granted', services: ['amateur'], granted: rowOk ? ['amateur'] : [] } };
      }
      return r;
    };
    setup({ screen: 'SETTINGS' }, core);
    await waitFor(() => expect(screen.getByTestId('settings-ale').querySelector('[data-text-id="settings-ale.off"]')).not.toBeNull());
    rowOk = true;
    key('g');
    await waitFor(() => expect(screen.getByTestId('settings-ale').querySelector('[data-text-id="settings-ale.on"]')).not.toBeNull(), { timeout: 8000 });
  });
  it('the screen says whether ALE answers are on, and a asks; nothing is sent before the y', async () => {
    const core = new StubCore();
    core.radio.worked = new Set(['mars', 'amateur']);
    setup({ screen: 'SETTINGS' }, core);
    await waitFor(() => expect(screen.getByTestId('settings-ale').querySelector('[data-text-id="settings-ale.off"]')).not.toBeNull());
    key('a');
    await waitFor(() => expect(screen.getByTestId('confirm').textContent).toContain(expectedSheetText('act.ale.on.ask')));
    expect(core.calls.filter((c) => c.cmd === 'standing_off' || c.cmd === 'key_confirm')).toHaveLength(0);
  });
});

describe('SETTINGS e: radio silence (EMCON), each way with its own y; on revokes every standing grant', () => {
  it('ON is asked, sends nothing before the y, and its act is emcon Y; the stub core then holds no standing mode', async () => {
    const core = new StubCore();
    for (const m of ['machine', 'auto_qsl', 'routing', 'ale']) core.standing.add(m);
    const api = makeApi(new StubTransport(core, 0));
    const { asked, ask } = asker();
    let after = 0;
    askEmcon(ask, api, false, () => void after++);
    const spec = asked[0];
    expect(spec.question).toBe(expectedSheetText('act.emcon.on.ask'));
    expect(spec.gate).toBeUndefined();
    expect(spec.notTraffic).toMatch(/keys nothing/);
    expect(lines(spec)).toEqual(emconOnLines());
    expect(core.calls.filter((c) => c.cmd === 'emcon')).toHaveLength(0);
    expect(await yes(spec)).toEqual({ text: expectedSheetText('act.emcon.on.done') });
    expect(core.calls.filter((c) => c.cmd === 'emcon').map((c) => c.on)).toEqual(['Y']);
    expect(core.emcon).toBe(true);
    expect([...core.standing]).toEqual([]);
    expect(after).toBe(1);
  });
  it('OFF is asked, its act is emcon N, and no standing grant comes back', async () => {
    const core = new StubCore();
    core.standing.add('routing');
    const api = makeApi(new StubTransport(core, 0));
    await api.emcon(true);
    const { asked, ask } = asker();
    askEmcon(ask, api, true, () => undefined);
    const spec = asked[0];
    expect(spec.question).toBe(expectedSheetText('act.emcon.off.ask'));
    expect(lines(spec)).toEqual(emconOffLines());
    expect(await yes(spec)).toEqual({ text: expectedSheetText('act.emcon.off.done') });
    expect(core.emcon).toBe(false);
    expect([...core.standing]).toEqual([]);
  });
  it('a refusal says so on the line', async () => {
    const core = new StubCore();
    const h = core.handle.bind(core);
    core.handle = (req) => (req.cmd === 'emcon' ? { ok: false, error: 'refused here' } : h(req));
    const api = makeApi(new StubTransport(core, 0));
    const { asked, ask } = asker();
    askEmcon(ask, api, false, () => undefined);
    expect(await yes(asked[0])).toEqual({ text: t('confirm.refused', { refused: t('act.emcon.on.refused'), why: 'refused here' }), error: true });
  });
  it('the screen says radio silence off, e asks, and nothing is sent before the y; the line follows status', async () => {
    const core = new StubCore();
    setup({ screen: 'SETTINGS' }, core);
    await waitFor(() => expect(screen.getByTestId('settings-emcon').querySelector('[data-text-id="settings-emcon.off"]')).not.toBeNull());
    key('e');
    await waitFor(() => expect(screen.getByTestId('confirm').textContent).toContain(expectedSheetText('act.emcon.on.ask')));
    expect(core.calls.filter((c) => c.cmd === 'emcon')).toHaveLength(0);
    key('Escape');
    core.emcon = true;
    await waitFor(() => expect(screen.getByTestId('settings-emcon').querySelector('[data-text-id="settings-emcon.on"]')).not.toBeNull(), { timeout: 8000 });
  });
});
