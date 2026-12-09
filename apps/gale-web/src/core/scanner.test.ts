// The scanner's status as gale-web reads it (core/scanner.ts): labels in place of frequencies, the
// held recording, the trim fields and the settings rows. Every value is made up.
import { t, t as expectedSheetText } from '../sheet';
import { describe, expect, it } from 'vitest';
import { keyingOf, recordLabel, settingValue, standingByServiceText, standingText, trimOf, trimOffered, windowLabels } from './scanner';
import type { CoreReply } from './types';

const status = (scanner: Record<string, unknown>): CoreReply => ({ ok: true, reachable: true, view: 'scanning', scanner });

describe('channels by label', () => {
  it('channel_labels, with a null named as the core names it (W<window>C<n>); never a kHz field', () => {
    const r = status({ window: 2, channel_count: 3, channel_labels: ['M037', null, 'PRAC-HFL-3'], channel_services: ['alpha', 'alpha', 'bravo'], channels_khz: [1, 2, 3] });
    expect(windowLabels(r)).toEqual(['M037', 'W2C2', 'PRAC-HFL-3']);
    expect(JSON.stringify(windowLabels(r))).not.toMatch(/\d{4}\.\d/);
  });
  it("the core's channels (names, W<w>C<n> for none) come first; a count is never drawn", () => {
    expect(windowLabels(status({ window: 1, channels: ['PRAC-A', 'W1C2'], channel_labels: ['PRAC-A', null], channel_count: 2 }))).toEqual(['PRAC-A', 'W1C2']);
    expect(windowLabels(status({ window: 1, channels: 2 }))).toEqual([]);
  });
  it('a label that looks like a frequency is not shown', () => {
    expect(windowLabels(status({ window: 1, channel_labels: ['5371.5 kHz'] }))).toEqual([expectedSheetText('rxlog.freq-not-shown')]);
  });
  it("the held recording by the core's record_label, else record_channel (1-based) in the window", () => {
    expect(recordLabel(status({ window: 1, channels: ['PRAC-A', 'PRAC-B'], hold: { window: 1, record_channel: 2, record_label: 'PRAC-B', record_khz: 9 } }))).toBe('PRAC-B');
    expect(recordLabel(status({ window: 1, channels: ['PRAC-A', 'PRAC-B'], hold: { window: 1, record_channel: 2 } }))).toBe('PRAC-B');
    expect(recordLabel(status({ window: 3, channels: [], hold: { window: 3, record_channel: 1 } }))).toBe('W3C1');
  });
});

describe('the 15 s trim fields', () => {
  it('offered on a long cycle with a trim to make and none on', () => {
    const t = trimOf(status({ cycle_s: 18, cycle_long: true, trim_available: true, trim_channels: ['PRAC-HFL-2'], trim_active: false }));
    expect(t).toEqual({ cycleS: 18, cycleLong: true, available: true, keeps: ['PRAC-HFL-2'], active: false });
    expect(trimOffered(t)).toBe(true);
    expect(trimOffered({ ...t, active: true })).toBe(false);
    expect(trimOffered({ ...t, cycleLong: false })).toBe(false);
  });
});

describe('settings rows and the keying state', () => {
  it('a row by - or _; none from a failed read', () => {
    expect(settingValue({ ok: true, rows: [{ key: 'engineering_readouts', value: 'yes' }] }, 'engineering-readouts')).toBe('yes');
    expect(settingValue({ ok: false }, 'engineering_readouts')).toBeUndefined();
  });
  it("the controller's state (`controller`, else `gale_key` for one release) and the standing grants", () => {
    expect(keyingOf({ keying: { controller: 'answering', standing: ['routing'], held: 1 } })).toEqual({ state: 'answering', why: '', standing: ['routing'], held: 1 });
    expect(keyingOf({ keying: { gale_key: 'busy', why: 'keying' } })?.state).toBe('busy');
    expect(standingText(keyingOf({ keying: { controller: 'answering', standing: ['routing', 'auto_qsl'] } }))).toBe([t('mode.routing'), t('mode.auto_qsl')].join(', '));
    expect(standingText(null)).toBe(t('keying.not-known'));
  });
  it('shows active grants by service when the controller reports them', () => {
    const keying = { controller: 'answering', standing: ['routing'] };
    expect(standingByServiceText(keyingOf({ keying }))).toBe(t('mode.routing'));
    expect(standingByServiceText(keyingOf({
      keying: { ...keying, grants: [{ service: 'alpha', mode: 'ale' }, { service: 'bravo', mode: 'routing' }] },
    }))).toBe([t('keying.grant', { mode: t('mode.ale'), service: 'alpha' }), t('keying.grant', { mode: t('mode.routing'), service: 'bravo' })].join(', '));
    expect(standingByServiceText(keyingOf({ keying: { ...keying, grants: [] } }))).toBe(t('keying.none'));
  });

});
