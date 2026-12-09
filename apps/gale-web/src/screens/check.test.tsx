// Alex, 2026-11-26: "unverified in this context is ambuguious and it takes up a lot of screen space".
// No list row anywhere says UNVERIFIED; a list shows ✓ or ✗ only when a content check exists, and
// the reason for no check lives in the detail view. The wording is check.ts's alone.
import { t as expectedSheetText } from '../sheet';
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { App } from '../App';
import { StubCore, StubTransport } from '../core/stub';
import type { FrameState } from '../state/frame';
import { forgetRemembered } from './msg/MsgList';
import { checkLegend, CHECK_MARK, CHECK_WORDS, checkDetail, noCheckLine, NO_CHECK_WHY, NO_HEADER, resultMark, resultWord } from './check';
import { noHeader } from './msg/rows';
import { burstWhy } from './rxlog/RxLog';
import { lineText, listWhy, type RxRow } from './rxlog/rx';

afterEach(() => {
  cleanup();
  forgetRemembered();
});

function setup(initial: Partial<FrameState>, core = new StubCore()) {
  render(<App transport={new StubTransport(core, 0)} initial={{ screen: 'MAIN', ...initial }} />);
  return core;
}
const rowsOf = (testid: string) => screen.queryAllByTestId(new RegExp(`^${testid}-row-\\d+$`));

describe('the wording map', () => {
  it('marks are one character; ✓ says its limit; no check names its reason', () => {
    expect(CHECK_MARK.whole).toHaveLength(1);
    expect(CHECK_MARK.wrong).toHaveLength(1);
    expect(resultMark('real')).toBe(expectedSheetText('check.mark-whole'));
    expect(resultMark('content wrong')).toBe(expectedSheetText('check.mark-wrong'));
    expect(resultMark('UNVERIFIED')).toBe('');
    expect(resultMark('no decode')).toBe('');
    for (const r of ['real', 'UNVERIFIED', 'content wrong']) expect(resultWord(r)).toBe(expectedSheetText('check.decoded'));
    expect(resultWord('no decode')).toBe('no decode');
    expect(checkDetail('real', '')).toBe(expectedSheetText('check.detail-whole', {
      mark: expectedSheetText('check.mark-whole'), words: CHECK_WORDS.whole, limit: CHECK_WORDS.wholeLimit,
    }));
    expect(checkDetail('content wrong', '')).toBe(expectedSheetText('check.mark-words', {
      mark: expectedSheetText('check.mark-wrong'), words: CHECK_WORDS.wrong,
    }));
    expect(checkDetail('UNVERIFIED', NO_CHECK_WHY.snr)).toBe(expectedSheetText('check.no-check-line', {
      prefix: CHECK_WORDS.none, why: NO_CHECK_WHY.snr,
    }));
    expect(noCheckLine('')).toBe(expectedSheetText('check.no-check-line', {
      prefix: CHECK_WORDS.none, why: NO_CHECK_WHY.none,
    }));
    expect(NO_CHECK_WHY.build).toBe(expectedSheetText('check.why-build'));
    expect(NO_CHECK_WHY.mode).toBe(expectedSheetText('check.why-mode'));
    expect(checkLegend()).toHaveLength(3);
    expect(checkLegend().join('\n')).not.toMatch(/unverified/i);
  });
  it('a list line never carries a no-check reason or the word; the burst view does carry the reason', () => {
    const r: RxRow = { id: 'x', t: '2026-11-23T01:01:00.000Z', stream: 'rsp2:scan:1', src: 'capture', event: 'decoded', waveform: '110A', mode: '600L', result: 'UNVERIFIED', why: '0 of 3 blocks whole' };
    expect(lineText(r)).not.toMatch(/unverified|blocks whole/i);
    expect(listWhy(r)).toBe('');
    expect(burstWhy({ src: 'live', event: 'checked', result: 'real', why: 'full decoded payload matches the confirmed local transmission' }))
      .toBe('full decoded payload matches the confirmed local transmission');
    expect(burstWhy(r)).toBe(expectedSheetText('check.no-check-line', { prefix: CHECK_WORDS.none, why: r.why ?? '' }));
    expect(listWhy({ ...r, result: 'no decode', why: 'no preamble lock' })).toBe('no preamble lock');
  });
});

describe('no list row says UNVERIFIED', () => {
  it('RX LOG, the in box, MAIN (Received, the receiver strip, the status strip) and CAPTURES', async () => {
    const core = new StubCore();
    core.practiceDecodes();
    setup({ layer: 'station', screen: 'RX-LOG' }, core);
    await waitFor(() => expect(rowsOf('rxlog-list').length).toBeGreaterThan(0));
    // The stub's log holds UNVERIFIED lines: they show as "decoded", no mark, no reason.
    expect(core.rx.lines.some((l) => l.line.result === 'UNVERIFIED')).toBe(true);
    for (const row of rowsOf('rxlog-list')) expect(row.textContent).not.toMatch(/unverified/i);
    expect(screen.getByTestId('screen-RX-LOG').textContent).not.toMatch(/unverified/i);
    const marks = within(screen.getByTestId('rxlog-list')).getAllByTestId('rxlog-mark').map((m) => m.textContent);
    expect(marks.every((m) => m === '' || m === '✓' || m === '✗')).toBe(true);
    expect(marks).toContain('✓');
    expect(marks).toContain('');
    expect(screen.getByTestId('status-strip').textContent).not.toMatch(/unverified/i);
    fireEvent.keyDown(window, { key: 'q' });
    await screen.findByTestId('main-received');
    await waitFor(() => expect(screen.getByTestId('main-received').textContent).toMatch(/110A.*no content check/));
    expect(document.body.textContent).not.toMatch(/unverified/i);
    cleanup();
    forgetRemembered();
    setup({ screen: 'MSG-INBOX' }, core);
    await waitFor(() => expect(rowsOf('inbox').length).toBeGreaterThan(0));
    for (const row of rowsOf('inbox')) expect(row.textContent).not.toMatch(/unverified/i);
    cleanup();
    setup({ layer: 'station', screen: 'CAPTURES' }, core);
    await waitFor(() => expect(rowsOf('captures-list').length).toBeGreaterThan(0));
    expect(screen.getByTestId('screen-CAPTURES').textContent).not.toMatch(/unverified/i);
  });
});

describe('a decode with no header: a dim mark in a list, never UNKNOWN; the detail says why', () => {
  it('the wording', () => {
    expect(NO_HEADER.mark).toBe('—');
    expect(NO_HEADER.detail).toBe(expectedSheetText('check.header-detail'));
    expect(noHeader({ unverified: true }, 'UNKNOWN')).toBe(true);
    expect(noHeader({ unverified: true }, 'AAM493')).toBe(false);
    expect(noHeader({ core_state: 'received' }, 'UNKNOWN')).toBe(false);
  });
  it('the in box, MSG-VIEW and MAIN\'s Received', async () => {
    const core = new StubCore();
    core.practiceDecodes();
    setup({ screen: 'MSG-INBOX' }, core);
    const row = await screen.findByTestId('inbox-row-0');
    expect(row.textContent).toMatch(/DEC-0a1b2c3d4e5f/);
    expect(row.textContent).not.toMatch(/UNKNOWN/);
    const marks = within(row).getAllByTestId('no-header');
    expect(marks.map((m) => m.textContent)).toEqual(['—', '—']);
    expect(marks[0].className).toMatch(/dim/);
    // A decode stays told apart in the list: a compact dim tag beside its id, with the waveform, channel label and size.
    expect(within(row).getByTestId('decode-tag').textContent).toBe(expectedSheetText('msg-list.decode-heard', { waveform: '110A', channel: 'PRAC-A', size: expectedSheetText('decode-size.other', { n: 50 }) }));
    expect(within(row).getByTestId('decode-tag').className).toMatch(/dim/);
    cleanup();
    forgetRemembered();
    setup({ screen: 'MSG-VIEW', msg: 'DEC-0a1b2c3d4e5f' }, core);
    await waitFor(() => expect(screen.getByTestId('view-from').textContent).toBe(expectedSheetText('view-party.no-header', { mark: expectedSheetText('check.header-mark'), detail: expectedSheetText('check.header-detail') })));
    expect(screen.getByTestId('view-to').textContent).toBe(expectedSheetText('view-party.no-header', { mark: expectedSheetText('check.header-mark'), detail: expectedSheetText('check.header-detail') }));
    expect(screen.getByTestId('screen-MSG-VIEW').textContent).not.toMatch(/UNKNOWN/);
    cleanup();
    forgetRemembered();
    setup({}, core);
    await waitFor(() => expect(screen.getByTestId('main-received').textContent).toMatch(/110A/));
    // The new profile's line names the decode, so it carries no sender mark and never UNKNOWN.
    expect(screen.getByTestId('main-received').textContent).not.toMatch(/UNKNOWN/);
  });
});
