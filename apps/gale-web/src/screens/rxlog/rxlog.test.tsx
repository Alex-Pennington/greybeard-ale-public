// RX LOG, MAIN's receiver strip, RADIO's receiver rows and CAPTURES' source column (station design
// v0.2, phase 1, items 4 and 5) in the App against the stub core (core/stub-rx.ts: rx_log and
// receivers_status, core asks 18 and 19, not in the core yet). Nothing here changes anything.
import { screenDef } from '../../screens';
import { t as expectedSheetText } from '../../sheet';
import { act, cleanup, fireEvent, render, renderHook, screen, waitFor, within } from '@testing-library/react';
import { fmt, sheet, t as sheetText } from '../../sheet';
import { refStart } from '../../core/stub-rx';
import { agoText, dayTimeText, spanText } from '../radio/common';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { App } from '../../App';
import { StubCore, StubTransport } from '../../core/stub';
import { makeApi, MISSING_MS } from '../../core/api';
import { isoMs, MODE_WHY } from '../../core/stub-rx';
import { CHANGING, READ_ONLY, RX_READS } from '../../core/calls';
import type { FrameState } from '../../state/frame';
import { forgetRemembered } from '../msg/MsgList';
import { availability, burstCapture, freqNotShown, fullTime, modeText, newestPerHead, nextChoice, passes, qualityText, receiverRows, RESULTS, rxRow, rxRows, safeText, shortTime, streamChoices, toneOf, type RxRow } from './rx';
import { playbackNotYet, RXLOG_POLL_MS } from './RxLog';
import { nextWait, RX_BACKOFF_MS, useBackoffPolled } from './poll';
import { deduped, lineText } from './rx';
import { radiosView, utcSeconds } from '../radio/radios';
import type { CoreReply } from '../../core/types';
import { noChannelWhy } from '../tuner/direct';
import { tunerNoChannel } from '../tuner/common';

const rxLogUnavailable = () => sheetText('rxlog.avail.no-call', { call: 'rx_log', ask: 18 });

afterEach(() => {
  cleanup();
  forgetRemembered();
});

const NOW = Math.floor(Date.now() / 1000);
function stub(): StubCore {
  const c = new StubCore();
  c.radio.now = () => NOW;
  c.radio.practice();
  c.rx.now = () => NOW;
  c.rx.practice();
  return c;
}
function setup(initial: Partial<FrameState> = {}, core = stub(), latencyMs = 0) {
  const t = new StubTransport(core, latencyMs);
  render(<App transport={t} initial={{ screen: 'MAIN', ...initial }} />);
  return { core, t };
}
const key = (k: string, extra: Partial<KeyboardEventInit> = {}) => fireEvent.keyDown(window, { key: k, ...extra });
const id = () => screen.getByTestId('screen-id').textContent;
const help = () => screen.getByTestId('help-line').textContent;
const row = (n: number) => screen.getByTestId(`rxlog-list-row-${n}`);
const rowCount = () => screen.queryAllByTestId(/^rxlog-list-row-\d+$/).length;
const changes = (core: StubCore) => core.calls.filter((c) => (CHANGING as readonly string[]).includes(c.cmd));
const TAIL_WAIT = { timeout: RXLOG_POLL_MS * 3 };

describe('rx.ts: the words and the colours', () => {
  it('time dd-hhmmZ in the list, to the ms in the burst; mode 110A 600L; quality N dB', () => {
    expect(shortTime('2026-11-23T01:01:00.123Z')).toBe('23-0101Z');
    expect(shortTime('not a time')).toBe('-');
    expect(fullTime('2026-11-23T01:01:00.123Z')).toBe('2026-11-23 01:01:00.123Z');
    expect(modeText({ waveform: '110A', mode: '600L' })).toBe('110A 600L');
    expect(modeText({ waveform: '110D' })).toBe('110D');
    expect(modeText({})).toBe('-');
    expect(qualityText(17.25)).toBe(fmt('rxlog-quality', { n: 17.3 }));
    expect(qualityText(12)).toBe(fmt('rxlog-quality', { n: 12 }));
    expect(qualityText(undefined)).toBe('-');
  });
  it('the frozen result words, never PASS or FAIL', () => {
    expect([...RESULTS]).toEqual(['real', 'UNVERIFIED', 'content wrong', 'no decode', 'not checked']);
  });
  it('heard orange, real green, decoded with no check plain; failed, content wrong, no decode and lost red', () => {
    expect(toneOf({ event: 'heard' })).toBe('heard');
    expect(toneOf({ event: 'checked', result: 'real' })).toBe('real');
    expect(toneOf({ event: 'decoded', result: 'UNVERIFIED' })).toBe('decoded');
    expect(toneOf({ event: 'checked', result: 'content wrong' })).toBe('bad');
    expect(toneOf({ event: 'failed', result: 'no decode' })).toBe('bad');
    expect(toneOf({ event: 'failed' })).toBe('bad');
    expect(toneOf({ event: 'lost', result: 'not checked' })).toBe('bad');
    expect(toneOf({ event: 'cue', result: 'not checked' })).toBeNull();
    expect(toneOf({ event: 'follow' })).toBeNull();
  });
  it('no frequency is ever drawn, and no path', () => {
    for (const v of ['7.074 MHz', 'on 14100 kHz', '3596.000', '600Hz tone']) expect(safeText(v), v).toBe(freqNotShown());
    expect(safeText('lost sync in block 2')).toBe('lost sync in block 2');
    expect(safeText('no file at /srv/store/modem-rx')).toBe('no file at ' + sheetText('core.path-not-shown'));
  });
  it('a line without its time, stream or event is dropped; the rest is kept as sent', () => {
    expect(rxRow({ stream: 'rsp2:scan:1', event: 'heard' }, 'a')).toBeNull();
    expect(rxRow({ t: 'x', event: 'heard' }, 'a')).toBeNull();
    expect(rxRow({ t: '2026-11-23T01:01:00.000Z', stream: 'rsp2:scan:1', event: 'heard', extra: 1 }, 'a')).toMatchObject({ stream: 'rsp2:scan:1', event: 'heard', src: '' });
    expect(rxRows({ ok: true, lines: [{ t: 'x' }, null, { t: '2026-11-23T01:01:00.000Z', stream: 'ft897:N', event: 'cue' }] })).toHaveLength(1);
  });
  it('filters: a receiver takes all of its streams; the stream steps are all, each receiver, each stream', () => {
    const r = (stream: string, result?: string): RxRow => ({ id: stream, t: '2026-11-23T01:01:00.000Z', stream, src: 'live', event: 'checked', result });
    expect(passes(r('rsp2:scan:3', 'real'), 'rsp2', '')).toBe(true);
    expect(passes(r('rsp2:scan:3', 'real'), 'rsp2:scan', '')).toBe(true);
    expect(passes(r('rsp2:scan:3', 'real'), 'rsp2:sc', '')).toBe(false);
    expect(passes(r('ft897:NET', 'real'), 'rsp2', '')).toBe(false);
    expect(passes(r('ft897:NET', 'real'), '', 'UNVERIFIED')).toBe(false);
    expect(streamChoices([r('rsp2:scan:3'), r('ft897:NET'), r('rsp2:scan:3')])).toEqual(['', 'ft897', 'rsp2', 'ft897:NET', 'rsp2:scan:3']);
    // The heads come from the lines, never from a list here: any radio's stream head is a step.
    expect(streamChoices([r('draws857:park'), r('draws857:scan:1')])).toEqual(['', 'draws857', 'draws857:park', 'draws857:scan:1']);
    expect(nextChoice(['', 'a', 'b'], 'b')).toBe('');
    expect(nextChoice(['', 'a', 'b'], 'gone')).toBe('');
  });
  it('the newest line for each stream head the log names, whatever the radios are called', () => {
    const rows = rxRows({ ok: true, lines: [
      { t: '2026-11-23T01:00:00.000Z', stream: 'rsp2:scan:1', event: 'heard' },
      { t: '2026-11-23T01:05:00.000Z', stream: 'rsp2:scan:2', event: 'failed' },
      { t: '2026-11-23T00:59:00.000Z', stream: 'ft897:N', event: 'lost' },
    ] });
    const n = newestPerHead(rows);
    expect(n.rsp2?.event).toBe('failed');
    expect(n.ft897?.event).toBe('lost');
    expect(newestPerHead([])).toEqual({});
    expect(newestPerHead(rxRows({ ok: true, lines: [{ t: '2026-11-23T01:00:00.000Z', stream: 'draws:PRAC-NET', event: 'heard' }] })).draws?.event).toBe('heard');
  });
  it('a missing call, a missing file and a failed read each say "not available" and why', () => {
    expect(availability({ ok: false, error: 'unknown cmd rx_log' }, 'rx_log').why).toBe(rxLogUnavailable());
    expect(availability({ ok: true, available: false, why: 'no modem-rx folder' }, 'rx_log').why).toBe(sheetText('radio.not-available', { why: 'no modem-rx folder' }));
    expect(availability({ ok: false, error: 'core down: not connected' }, 'receivers_status').why).toBe(sheetText('radio.not-available', { why: 'core down: not connected' }));
    expect(availability({ ok: true, lines: [] }, 'rx_log').ok).toBe(true);
  });
  it('receiver rows (the older receivers[]): one for each receiver the reply names, from a list or an object, none expected', () => {
    expect(receiverRows({ ok: true, receivers: { ft897: { state: 'parked', label: 'PRAC-B:2', why: 'parked by the operator' } } }).map((r) => [r.radio, r.available, r.state, r.why]))
      .toEqual([['ft897', true, 'parked', 'parked by the operator']]);
    expect(receiverRows({ ok: true, receivers: [{ receiver: 'draws', available: false, why: 'no status yet' }] }).map((r) => [r.radio, r.available, r.why]))
      .toEqual([['draws', false, sheetText('radio.not-available', { why: 'no status yet' })]]);
    expect(receiverRows({ ok: true, receivers: [] })).toEqual([]);
    expect(receiverRows({ ok: false, error: 'unknown cmd receivers_status' })).toEqual([]);
    expect(receiverRows({ ok: true, receivers: [{ receiver: 'rsp2', state: 'scanning', label: '14.100 MHz', why: 'x' }] })[0].label).toBe(freqNotShown());
  });
  it('the calls are reads, listed in one place', () => {
    expect(Object.keys(RX_READS).sort()).toEqual(['receivers_status', 'rx_log']);
    for (const c of Object.keys(RX_READS)) expect(READ_ONLY as readonly string[], c).toContain(c);
  });
});

describe('RX LOG', () => {
  it('y opens it from the Station layer only, titled "Modem receive log (RX LOG)"', () => {
    setup();
    key('y');
    expect(id()).toBe('MAIN');
    expect(help()).toBe(sheetText('note.station-only', { what: screenDef('RX-LOG').label }));
    key('F8');
    key('y');
    expect(id()).toBe('RX-LOG');
    expect(screen.getByRole('heading', { level: 1 }).textContent).toBe(sheetText('rxlog-title'));
  });
  it('lists every stream newest first, with time, stream, event, waveform/mode, quality, result and why', async () => {
    const { core } = setup({ layer: 'station', screen: 'RX-LOG' });
    await waitFor(() => expect(rowCount()).toBe(11));
    const heads = within(screen.getByTestId('rxlog-list')).getAllByRole('columnheader').map((h) => h.textContent);
    expect(heads).toEqual([
      ...['time', 'stream', 'event', 'waveform-mode', 'quality', 'result'].map((tag) => sheetText(`rxlog-list.head.${tag}`)),
      '', sheetText('rxlog-list.head.why'),
    ]);
    const cells = (n: number) => within(row(n)).getAllByRole('cell').map((c) => c.textContent);
    expect(cells(0)).toEqual([shortTime(isoMs(NOW - 5)), 'rsp2:scan:1', 'failed', '110A 300L', '3.1 dB', 'no decode', '', 'preamble found; lost sync in block 2']);
    expect(cells(0)[0]).toMatch(/^\d{2}-\d{4}Z$/);
    expect(cells(2)).toEqual([expect.any(String), 'rsp2:scan:1', 'checked', '110A 600L', '17.2 dB', sheetText('check.decoded'), sheetText('check.mark-whole'), 'content check verified every byte']);
    expect(cells(10)).toEqual([expect.any(String), 'ft897d:PRAC-NET', 'cue', '-', '-', 'not checked', '', 'the scanner heard traffic on the net channel']);
    expect(screen.getByTestId('rxlog-count').textContent).toBe(sheetText('rxlog-count', { shown: "11", all: "11" }));
    expect(document.body.textContent).not.toMatch(/PASS|FAIL\b/);
    expect(changes(core)).toEqual([]);
  });
  it('colours each row by its event or result', async () => {
    setup({ layer: 'station', screen: 'RX-LOG' });
    await waitFor(() => expect(rowCount()).toBe(11));
    // A decode with no check takes the screen's own colour (no class); Alex 2026-11-26.
    const want = ['bad', '', 'real', '', 'heard', 'bad', 'bad', '', 'heard', 'plain', 'plain'];
    want.forEach((w, n) => (w ? expect(row(n).className, `row ${n}`).toMatch(new RegExp(`_${w}_|\\b${w}\\b`))
      : expect(row(n).className, `row ${n}`).not.toMatch(/real|bad|heard|plain|unverified/)));
  });
  it('s filters by stream (each receiver, then each stream), r by result, c clears both', async () => {
    setup({ layer: 'station', screen: 'RX-LOG' });
    await waitFor(() => expect(rowCount()).toBe(11));
    key('s');
    expect(screen.getByTestId('rxlog-stream').textContent).toBe(sheetText('rxlog-stream', { stream: 'ft897d' }));
    expect(rowCount()).toBe(6);
    key('s');
    expect(screen.getByTestId('rxlog-stream').textContent).toBe(sheetText('rxlog-stream', { stream: 'rsp2' }));
    expect(rowCount()).toBe(5);
    key('s');
    expect(screen.getByTestId('rxlog-stream').textContent).toBe(sheetText('rxlog-stream', { stream: 'ft897d:PRAC-NET' }));
    key('s');
    key('s');
    expect(screen.getByTestId('rxlog-stream').textContent).toBe(sheetText('rxlog-stream', { stream: sheetText('rxlog.stream-all') }));
    key('r');
    expect(screen.getByTestId('rxlog-result').textContent).toBe(sheetText('rxlog-result', {
      result: sheetText('check.mark-words', { mark: sheetText('check.mark-whole'), words: sheetText('check.words-whole') }),
    }));
    expect(rowCount()).toBe(1);
    key('r');
    expect(rowCount()).toBe(3);
    key('r');
    expect(screen.getByTestId('rxlog-result').textContent).toBe(sheetText('rxlog-result', {
      result: sheetText('check.mark-words', { mark: sheetText('check.mark-wrong'), words: sheetText('check.words-wrong') }),
    }));
    expect(within(row(0)).getAllByRole('cell')[1].textContent).toBe('ft897d:PRAC-NET');
    key('s');
    expect(rowCount()).toBe(1);
    key('s');
    expect(rowCount()).toBe(0);
    expect(screen.getByTestId('rxlog-list-empty').textContent).toBe(sheetText('rxlog-list.empty.filtered'));
    key('c');
    expect(rowCount()).toBe(11);
    expect(screen.getByTestId('rxlog-count').textContent).toBe(sheetText('rxlog-count', { shown: "11", all: "11" }));
  });
  it('tails the log by its cursor: a new line comes in at the top, and the pick stays on its line', async () => {
    const { core } = setup({ layer: 'station', screen: 'RX-LOG' });
    await waitFor(() => expect(rowCount()).toBe(11));
    key('ArrowDown');
    key('ArrowDown');
    expect(row(1).getAttribute('aria-selected')).toBe('true');
    act(() => {
      core.rx.emit({ t: isoMs(NOW), stream: 'rsp2:scan:2', src: 'capture', event: 'decoded', waveform: '110A', mode: '600L', quality_db: 15, result: 'UNVERIFIED', why: 'decoded' });
    });
    await waitFor(() => expect(rowCount()).toBe(12), TAIL_WAIT);
    expect(within(row(0)).getAllByRole('cell')[1].textContent).toBe('rsp2:scan:2');
    expect(row(2).getAttribute('aria-selected')).toBe('true');
    expect(within(row(2)).getAllByRole('cell')[3].textContent).toBe('110D WID3 L');
    const reads = core.calls.filter((c) => c.cmd === 'rx_log');
    expect(reads[0]).toEqual({ cmd: 'rx_log', limit: 200 });
    expect(reads.slice(1).every((c) => typeof c.since === 'string')).toBe(true);
  });
  it('a failed burst never switches the screen, never picks itself and never opens anything', async () => {
    const { core } = setup({ layer: 'station', screen: 'RX-LOG' });
    await waitFor(() => expect(rowCount()).toBe(11));
    act(() => {
      core.rx.emit({ t: isoMs(NOW), stream: 'ft897:PRAC-NET:2', src: 'recording', event: 'failed', waveform: '110A', mode: '600L', quality_db: 2, result: 'no decode', why: 'no preamble lock' });
    });
    await waitFor(() => expect(rowCount()).toBe(12), TAIL_WAIT);
    expect(id()).toBe('RX-LOG');
    expect(row(0).className).toMatch(/bad/);
    expect(row(0).getAttribute('aria-selected')).toBe('false');
    expect(screen.queryByTestId('rxlog-burst')).toBeNull();
    expect(screen.queryByTestId('confirm')).toBeNull();
  });
  it('a failed burst on the start screen: the strip shows it in red, and nothing else moves', async () => {
    const { core } = setup();
    await waitFor(() => expect(screen.getByTestId('main-rx-rsp2').textContent).toMatch(/failed/));
    act(() => {
      core.rx.emit({ t: isoMs(NOW), stream: 'ft897:PRAC-NET:2', src: 'recording', event: 'failed', result: 'no decode', why: 'no preamble lock' });
    });
    await waitFor(() => expect(screen.getByTestId('main-rx-ft897d').textContent).toMatch(/failed no decode - no preamble lock/), TAIL_WAIT);
    expect(screen.getByTestId('main-rx-ft897d').className).toMatch(/bad/);
    expect(id()).toBe('MAIN');
    expect(screen.queryByTestId('confirm')).toBeNull();
    expect(screen.queryByTestId('rxlog-burst')).toBeNull();
    expect(changes(core)).toEqual([]);
  });
  it('Enter opens the burst: its lines to the ms with why, the recording it came from, and playback', async () => {
    const { core } = setup({ layer: 'station', screen: 'RX-LOG' });
    await waitFor(() => expect(rowCount()).toBe(11));
    key('ArrowDown');
    key('ArrowDown');
    key('ArrowDown');
    key('Enter');
    await waitFor(() => expect(screen.getAllByTestId(/^rxlog-burst-line-\d+$/)).toHaveLength(3));
    const ref = refStart(NOW - 25) + '#110A.1';
    expect(screen.getByTestId('rxlog-burst-title').textContent).toBe(sheetText('rxlog-burst-title', { ref, stream: 'rsp2:scan:1' }));
    const line = (n: number) => within(screen.getByTestId(`rxlog-burst-line-${n}`)).getAllByRole('cell').map((c) => c.textContent);
    expect(line(0)).toEqual([fullTime(isoMs(NOW - 25 + 0.123)), 'heard', '-', '-', '-', '', 'capture opened on a data burst']);
    expect(line(0)[0]).toMatch(/^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\.123Z$/);
    expect(line(2)).toEqual([expect.any(String), 'checked', '110A 600L', '17.2 dB', sheetText('check.decoded'), sheetText('check.mark-whole'),
      sheetText('check.detail-whole', {
        mark: sheetText('check.mark-whole'), words: sheetText('check.words-whole'), limit: sheetText('check.words-whole-limit'),
      }) + '; content check verified every byte']);
    expect(screen.getByTestId('rxlog-burst-line-2').className).toMatch(/real/);
    expect(screen.getByTestId('rxlog-burst-detail').textContent).toContain([
      sheetText('rxlog-burst-detail.bytes', { n: 45 }),
      sheetText('rxlog-burst-detail.sha', { sha: 'fedcba9876543210' }),
      sheetText('rxlog-burst-detail.decoder', { decoder: 'm110a_rx@1a2b3c4' }),
      sheetText('rxlog-burst-detail.src', { src: 'capture' }),
    ].join(', '));
    await waitFor(() => expect(screen.getByTestId('rxlog-burst-capture').textContent).toBe(sheetText('rxlog-burst-capture', {
      who: 'rsp2',
      when: dayTimeText(NOW - 25),
      span: sheetText('rxlog-burst-capture.span', { span: spanText(30) }),
      channel: sheetText('rxlog-burst-capture.channel', { channel: 'PRAC-A' }),
      burst: sheetText('rxlog-burst-capture.burst-to', { start: fmt('rxlog-sec', { n: 8 }), end: fmt('rxlog-sec', { n: 9 }) }),
    })));
    expect(screen.getByTestId('rxlog-burst-play').textContent).toBe(sheetText('rxlog-burst-play'));
    expect(core.calls.find((c) => c.ref !== undefined)).toEqual({ cmd: 'rx_log', ref: expect.stringMatching(/#110A\.1$/) });
    // The recording's file name and id are never in the page.
    expect(document.body.innerHTML).not.toMatch(/_PRACTICE|cap1/);
    key('Escape');
    expect(screen.queryByTestId('rxlog-burst')).toBeNull();
    expect(id()).toBe('RX-LOG');
    expect(changes(core)).toEqual([]);
  });
  it('a line that names no burst opens alone, with nothing to play', async () => {
    const text = sheet().text;
    const tag = 'rxlog-burst-title.none';
    const before = text[tag];
    text[tag] = 'Reception from {stream}';
    try {
      setup({ layer: 'station', screen: 'RX-LOG' });
      await waitFor(() => expect(rowCount()).toBe(11));
      key('End');
      key('Enter');
      await screen.findByTestId('rxlog-burst');
      expect(screen.getByTestId('rxlog-burst-title').textContent).toBe(sheetText(tag, { stream: 'ft897d:PRAC-NET' }));
      expect(screen.getAllByTestId(/^rxlog-burst-line-\d+$/)).toHaveLength(1);
      expect(screen.getByTestId('rxlog-burst-capture').textContent).toBe(sheetText('rxlog-burst-capture.none'));
    } finally {
      text[tag] = before;
    }
  });
  it('playback not served yet: the burst says so, and A says so without asking for sound', async () => {
    const core = stub();
    core.radio.audio = false;
    core.rx.captures = core.rx.captures.map(({ id: _id, ...c }) => c);
    setup({ layer: 'station', screen: 'RX-LOG' }, core);
    await waitFor(() => expect(rowCount()).toBe(11));
    key('ArrowDown');
    key('Enter');
    await waitFor(() => expect(screen.getByTestId('rxlog-burst-play').textContent).toBe(playbackNotYet()));
    expect(core.calls.some((c) => c.cmd === 'captures_list')).toBe(false);
    key('A');
    expect(help()).toBe(playbackNotYet());
    expect(core.calls.some((c) => c.cmd === 'capture_audio')).toBe(false);
  });
  it('a core without rx_log, and a store without the files, each say "not available" and why', async () => {
    const core = stub();
    core.rx.served = false;
    setup({ layer: 'station', screen: 'RX-LOG' }, core);
    await waitFor(() => expect(screen.getByTestId('rxlog-absent').textContent).toBe(rxLogUnavailable()));
    expect(rowCount()).toBe(0);
    cleanup();
    const c2 = stub();
    c2.rx.files = false;
    setup({ layer: 'station', screen: 'RX-LOG' }, c2);
    await waitFor(() => expect(screen.getByTestId('rxlog-absent').textContent).toBe(sheetText('radio.not-available', { why: 'no modem-rx folder on the store yet' })));
  });
  async function closeQuestionThenMain() {
    await screen.findByTestId('radio-state');
    key('c');
    const f = await screen.findByTestId('f-radio');
    fireEvent.change(f, { target: { value: 'PRAC-D 60' } });
    fireEvent.keyDown(f, { key: 'Enter' });
    const q = await screen.findByTestId('confirm');
    fireEvent.keyDown(q, { key: 'Escape' });
    await waitFor(() => expect(screen.queryByTestId('confirm')).toBeNull());
    // Back to MAIN by the bar's q Start (a click, not a key), as an act that ends on MAIN would leave it.
    fireEvent.click(screen.getByTestId('action-q'));
    expect(id()).toBe('MAIN');
  }
  it('a double-tapped y just after a question closes does not open RX LOG; the next y does', async () => {
    setup({ layer: 'station', screen: 'RADIO' });
    await closeQuestionThenMain();
    key('y');
    expect(id()).toBe('MAIN');
    key('y');
    expect(id()).toBe('RX-LOG');
  });
  it('a y 500 ms after the question closed opens RX LOG at once', async () => {
    setup({ layer: 'station', screen: 'RADIO' });
    await closeQuestionThenMain();
    await new Promise((r) => setTimeout(r, 550));
    key('y');
    expect(id()).toBe('RX-LOG');
  });
  it('a deliberate key first (F3, q) ends the settle: a letter after it opens its screen at once', async () => {
    setup({ layer: 'station', screen: 'RADIO' });
    await closeQuestionThenMain();
    key('F3');
    key('q');
    key('y');
    expect(id()).toBe('RX-LOG');
  });
  it('F1 opens the guide: the core has no RX-LOG page, so it gives its MAIN page and says so', async () => {
    setup({ layer: 'station', screen: 'RX-LOG' });
    key('F1');
    await waitFor(() => expect(screen.getByTestId('guide-not-found').textContent).toBe(sheetText('guide-not-found.screen', { core: "RX-LOG", page: "MAIN" })));
  });
});

describe('MAIN: the receiver strip', () => {
  it('the newest line for each receiver, RSP2 and 897, coloured as RX LOG colours it', async () => {
    setup();
    await waitFor(() => expect(screen.getByTestId('main-rx-rsp2').textContent).toMatch(/^RSP2 \d{2}-\d{4}Z rsp2:scan:1 failed 110A 300L 3\.1 dB no decode - preamble found; lost sync in block 2$/));
    expect(screen.getByTestId('main-rx-ft897d').textContent).toMatch(/^FT897D \d{2}-\d{4}Z ft897d:PRAC-NET lost not checked - no traffic for 120 s: back to the arbiter$/);
    expect(screen.getByTestId('main-rx-rsp2').className).toMatch(/bad/);
  });
  it('on both layers; and "not available" with why on a core without rx_log', async () => {
    const core = stub();
    core.rx.served = false;
    setup({ layer: 'station' }, core);
    await waitFor(() => expect(screen.getByTestId('main-rx-none').textContent).toBe(sheetText('main-rx-none.unavailable', { why: rxLogUnavailable() })));
  });
  it('walk defect 17: a core without rx_log is not asked again on each return to MAIN or RX LOG', async () => {
    const core = stub();
    core.rx.served = false;
    setup({ layer: 'station' }, core);
    await waitFor(() => expect(screen.getByTestId('main-rx-none').textContent).toMatch(/not available/));
    await waitFor(() => expect(core.calls.filter((c) => c.cmd === 'rx_log').length).toBeGreaterThan(0));
    const asked = core.calls.filter((c) => c.cmd === 'rx_log').length;
    for (let i = 0; i < 3; i++) {
      key('y');
      await waitFor(() => expect(screen.getByTestId('rxlog-absent').textContent).toMatch(/not available: this core has no rx_log call yet/));
      key('Escape');
      await waitFor(() => expect(screen.getByTestId('main-rx-none').textContent).toMatch(/not available/));
    }
    expect(core.calls.filter((c) => c.cmd === 'rx_log').length).toBe(asked);
  });
  it('walk defect 17: the memory holds only for "unknown cmd"; a core that serves rx_log is asked each time, and one that gains it is read again', async () => {
    const core = stub();
    const api = makeApi(new StubTransport(core, 0));
    const n = () => core.calls.filter((c) => c.cmd === 'rx_log').length;
    for (let i = 0; i < 3; i++) expect((await api.rx_log({ limit: 1 })).ok).toBe(true);
    expect(n()).toBe(3);
    core.rx.served = false;
    expect((await api.rx_log({ limit: 1 })).ok).toBe(false);
    expect(n()).toBe(4);
    core.rx.served = true;
    expect((await api.rx_log({ limit: 1 })).ok).toBe(false); // remembered: not asked
    expect(n()).toBe(4);
    const later = Date.now() + MISSING_MS + 1;
    const spy = vi.spyOn(Date, 'now').mockReturnValue(later);
    try {
      expect((await api.rx_log({ limit: 1 })).ok).toBe(true);
      expect((await api.rx_log({ limit: 1 })).ok).toBe(true);
      expect(n()).toBe(6);
    } finally {
      spy.mockRestore();
    }
  });
  it('a receiver whose rx_log has no stream says no decoder writes receive lines for it', async () => {
    const core = stub();
    core.rx.lines = core.rx.lines.filter((l) => !l.line.stream.startsWith('ft897'));
    setup({}, core);
    await waitFor(() => expect(screen.getByTestId('main-rx-ft897d').textContent).toBe('FT897D ' + sheetText('main-rx-none.no-decoder')));
    expect(screen.getByTestId('main-rx-rsp2').textContent).toMatch(/^RSP2 \d{2}-\d{4}Z rsp2:scan:1/);
  });
  it('Har: radios by their own names, a log with no line yet: each says the core\'s why, by no name known here', async () => {
    const core = stub();
    core.rx.lines = [];
    core.rx.receivers = [];
    core.rx.radios = [
      { ...core.rx.radios[0], radio: 'draws857', channel: 'PRAC-A', state: 'parked' },
      { ...core.rx.radios[1], radio: 'rtl-two' },
    ];
    setup({}, core);
    await waitFor(() => expect(screen.getByTestId('main-rx-draws857').textContent).toBe('DRAWS857 no receive event has been written yet'));
    expect(screen.getByTestId('main-rx-rtl-two').textContent).toBe('RTL-TWO no receive event has been written yet');
    expect(screen.queryByTestId('main-rx-rsp2')).toBeNull();
    expect(screen.getByTestId('main-rx').textContent).not.toMatch(/rsp2|ft897/i);
  });
  it('a stream head no radio of the table names still gets its line, headed by the head', async () => {
    const core = stub();
    core.rx.radios = [core.rx.radios[0]];
    core.rx.receivers = [];
    setup({}, core);
    await waitFor(() => expect(screen.getByTestId('main-rx-rsp2').textContent).toMatch(/^RSP2 \d{2}-\d{4}Z rsp2:scan:1/));
    expect(screen.getByTestId('main-rx-ft897d').textContent).toMatch(/^FT897D \d{2}-\d{4}Z ft897:PRAC-NET/);
  });
  it('Gangleri 2026-11-29: a newest line over 6 h old is dim with its age, never red; a fresh one keeps its colour', async () => {
    const core = stub();
    core.rx.lines = core.rx.lines.filter((l) => !l.line.stream.startsWith('ft897'));
    core.rx.emit({ t: isoMs(NOW - 30 * 3600), stream: 'ft897:park', src: 'recording', event: 'failed', waveform: '110B-AppC', mode: '4800VL', result: 'no decode', why: 'not clean: signal_lost' });
    setup({}, core);
    await waitFor(() => expect(screen.getByTestId('main-rx-ft897d').textContent).toBe(
      'FT897D ' + sheetText('main-rx-old', { ago: agoText(30 * 3600).replace(/ ago$/, '') }) +
      shortTime(isoMs(NOW - 30 * 3600)) + ' ft897d:park failed 110B-AppC 4800VL no decode' +
      sheetText('main-rx-why', { why: 'not clean: signal_lost' }),
    ));
    expect(screen.getByTestId('main-rx-ft897d').className).not.toMatch(/bad/);
    act(() => {
      core.rx.emit({ t: isoMs(NOW - 60), stream: 'ft897:park', src: 'recording', event: 'failed', waveform: '110B-AppC', mode: '4800VL', result: 'no decode', why: 'not clean: signal_lost' });
    });
    await waitFor(() => expect(screen.getByTestId('main-rx-ft897d').textContent).toMatch(/^FT897D \d{2}-\d{4}Z ft897d:park failed/), TAIL_WAIT);
    expect(screen.getByTestId('main-rx-ft897d').className).toMatch(/bad/);
  });
});

describe('RADIO: the scanner part and the older receivers[] rows', () => {
  it('with radios[] and a scanner-driven row: the scanner part and its keys are drawn, and no receivers[] table', async () => {
    setup({ layer: 'station', screen: 'RADIO' });
    await waitFor(() => expect(screen.getByTestId('radio-view')).toBeTruthy());
    expect(screen.queryByTestId('radio-receivers')).toBeNull();
    expect(screen.queryByTestId('radio-no-scanner')).toBeNull();
    for (const k of ['h', 'H', 'r', 'c']) expect(screen.getByTestId(`action-${k}`)).toBeTruthy();
  });
  it('a core before radios[]: every receivers[] row it names is drawn, whatever its name, in words', async () => {
    const core = stub();
    core.rx.radiosServed = false;
    core.rx.receivers[0] = { ...core.rx.receivers[0], state: 'parked', why: 'parked by the operator' };
    setup({ layer: 'station', screen: 'RADIO' }, core);
    await waitFor(() => expect(screen.getByTestId('radio-receiver-rsp2-state').textContent).toBe(sheetText('rxlog.state.parked')));
    expect(screen.getByTestId('radio-receiver-rsp2-label').textContent).toBe('scan:1');
    expect(screen.getByTestId('radio-receiver-rsp2-why').textContent).toBe('parked by the operator');
    expect(screen.getByTestId('radio-receiver-ft897d').textContent).toMatch(/^FT897D/);
  });
  it('a core without receivers_status: RADIO says so and draws no receiver row', async () => {
    const core = stub();
    core.rx.served = false;
    setup({ layer: 'station', screen: 'RADIO' }, core);
    await waitFor(() => expect(screen.getByTestId('radio-radios-why').textContent).toBe(sheetText('radio.view.no-call')));
    expect(screen.queryByTestId('radio-receivers')).toBeNull();
  });
});

describe('RADIO: one row per radios[] entry (appliance-core receivers_status)', () => {
  const cell = (radio: string, f: string) => screen.getByTestId(`radio-radio-${radio}-${f}`).textContent;

  it('two radios, in the core order: channel, service, mode, state, since, claim, keyed', async () => {
    setup({ layer: 'station', screen: 'RADIO' });
    await waitFor(() => expect(cell('ft897d', 'channel')).toBe('PRAC-NET:2'));
    expect(cell('ft897d', 'service')).toBe('mars');
    expect(cell('ft897d', 'mode')).toBe('DIG');
    expect(cell('ft897d', 'state')).toBe(sheetText('radio.state.net'));
    expect(cell('ft897d', 'since')).toMatch(/ago$/);
    expect(cell('ft897d', 'claim')).toBe('none');
    expect(cell('ft897d', 'keyed')).toBe(sheetText('radio.keyed.no'));
    expect(cell('rsp2', 'channel')).toBe('-');
    expect(cell('rsp2', 'state')).toBe(sheetText('radio.state.parked'));
    const rows = within(screen.getByTestId('radio-radios')).getAllByTestId(/^radio-radio-[a-z0-9]+$/);
    expect(rows.map((r) => r.getAttribute('data-testid'))).toEqual(['radio-radio-ft897d', 'radio-radio-rsp2']);
    expect(screen.getByTestId('radio-radio-ft897d').textContent).toMatch(/^FT897D \(transmit and receive; keyed by gale-key\)/);
    expect(screen.getByTestId('radio-radio-rsp2').textContent).toMatch(/^RSP2 \(receive; scans\)/);
    expect(screen.queryByTestId('radio-radios-why')).toBeNull();
  });

  it('a third radio in the table gets a row; the order is the core\'s', async () => {
    const core = stub();
    core.rx.radios = [{ ...core.rx.radios[1], radio: 'zeta' }, core.rx.radios[0], { ...core.rx.radios[1], radio: 'alpha' }];
    setup({ layer: 'station', screen: 'RADIO' }, core);
    await waitFor(() => expect(screen.getByTestId('radio-radio-alpha')).toBeTruthy());
    const ids = within(screen.getByTestId('radio-radios')).getAllByTestId(/^radio-radio-[a-z0-9]+$/).map((r) => r.getAttribute('data-testid'));
    expect(ids).toEqual(['radio-radio-zeta', 'radio-radio-ft897d', 'radio-radio-alpha']);
  });

  it.each([
    ['a row with no radioMode at all', MODE_WHY.noMode],
    ['a row with no CAT', MODE_WHY.noCat],
    ['CAT-DESYNC', MODE_WHY.desync],
    ['a CAT row not tuned yet', MODE_WHY.notTuned],
    ['the CAT radio\'s row, either case', MODE_WHY.either],
  ])('a null mode shows its mode_why in words: %s', async (_n, why) => {
    const core = stub();
    core.rx.radios[0] = { ...core.rx.radios[0], mode: null, mode_why: why };
    setup({ layer: 'station', screen: 'RADIO' }, core);
    await waitFor(() => expect(cell('ft897d', 'mode')).toBe(why));
  });

  it('a null mode with no mode_why still says there is none', async () => {
    const core = stub();
    core.rx.radios[0] = { ...core.rx.radios[0], mode: null, mode_why: null };
    setup({ layer: 'station', screen: 'RADIO' }, core);
    await waitFor(() => expect(cell('ft897d', 'mode')).toBe(sheetText('radio.mode.none')));
  });

  it('a claim shows its owner, kind and priority, and keyed', async () => {
    const core = stub();
    core.rx.radios[0] = {
      ...core.rx.radios[0], state: 'claimed', keyed: true,
      claim: { claim: 'c1', owner: 'gale-key', service: 'mars', kind: 'transmit', priority: 7, since: isoMs(Date.now() / 1000 - 30).slice(0, 19) + 'Z', keyed: true },
    };
    setup({ layer: 'station', screen: 'RADIO' }, core);
    await waitFor(() => expect(cell('ft897d', 'state')).toBe(sheetText('radio.state.claimed')));
    expect(cell('ft897d', 'claim')).toMatch(/^gale-key, transmit, priority 7, mars, since \d+ s ago$/);
    expect(cell('ft897d', 'keyed')).toBe('KEYED');
  });

  it('status_ok false: the last rows stay, greyed, with the reason', async () => {
    const core = stub();
    core.rx.statusOk = false;
    core.rx.statusAgeS = 120;
    core.rx.radios[0] = { ...core.rx.radios[0], why: 'last status before the socket closed' };
    setup({ layer: 'station', screen: 'RADIO' }, core);
    await waitFor(() => expect(screen.getByTestId('radio-radios-why').textContent).toBe(sheetText('radio.rows.stale.age', { ago: agoText(120), why: sheetText('radio.view.not-answering') })));
    expect(screen.getByTestId('radio-radio-ft897d').getAttribute('data-stale')).toBe('true');
    expect(cell('ft897d', 'channel')).toBe('PRAC-NET:2');
    expect(cell('ft897d', 'why')).toBe('last status before the socket closed');
  });

  it('no radios: the core\'s radios_why is shown', async () => {
    const core = stub();
    core.rx.radios = [];
    setup({ layer: 'station', screen: 'RADIO' }, core);
    await waitFor(() => expect(screen.getByTestId('radio-radios-why').textContent).toBe('no controller-socket is set'));
    expect(screen.queryByTestId('radio-radio-ft897d')).toBeNull();
  });

  it('never shows a frequency', async () => {
    const core = stub();
    core.rx.radios[0] = { ...core.rx.radios[0], channel: '14.100 MHz', why: 'tuned to 7078 kHz' };
    setup({ layer: 'station', screen: 'RADIO' }, core);
    await waitFor(() => expect(cell('ft897d', 'channel')).toBe(freqNotShown()));
    expect(cell('ft897d', 'why')).toBe(freqNotShown());
  });
});

describe('radiosView and utcSeconds', () => {
  it('reads the controller\'s UTC text, and nothing else', () => {
    expect(utcSeconds('2026-11-29 12:00:00')).toBe(Date.UTC(2026, 10, 29, 12) / 1000);
    expect(utcSeconds('2026-11-29T12:00:00Z')).toBe(Date.UTC(2026, 10, 29, 12) / 1000);
    expect(utcSeconds('soon')).toBeNull();
    expect(utcSeconds(null)).toBeNull();
  });
  it('an older core (no radios) and a failed reply say why', () => {
    expect(radiosView({ ok: true, receivers: [] }).why).toContain(expectedSheetText('radio.view.no-radios'));
    expect(radiosView({ ok: false, error: 'unknown cmd receivers_status' }).why).toBe(sheetText('radio.view.no-call'));
    expect(radiosView(null).why).toBe(sheetText('radio.reading'));
  });
});

describe('TUNER r: the 897 label in place of tunerNoChannel()', () => {
  it('names the label when receivers_status gives one, else tunerNoChannel()', () => {
    expect(noChannelWhy({ radio: 'ft897d', label: 'PRAC-NET:2', state: 'net' })).toBe(sheetText('tuner.no-channel.label.state', { radio: 'ft897d', label: 'PRAC-NET:2', state: 'net' }));
    expect(noChannelWhy({ radio: '', label: 'PRAC-NET:2', state: 'net' })).toBe(sheetText('tuner.no-channel.label.state', { radio: sheetText('tuner.transmit-radio'), label: 'PRAC-NET:2', state: 'net' }));
    expect(noChannelWhy(null)).toBe(tunerNoChannel());
  });
});

describe('rx_log {ref}: the radio and where the burst is (appliance-core 4477ef6)', () => {
  it('burstCapture reads radio, burst_start_s and burst_end_s; a null or missing place is null', () => {
    const c = burstCapture({ ok: true, capture: { id: 'c0123456789abcdef', source: 'ft897', radio: 'ft897d', start: NOW - 7200, seconds: 3600, channel: 'PRAC-NET', burst_start_s: 512.5, burst_end_s: 530 } });
    expect(c).toMatchObject({ source: 'ft897', radio: 'ft897d', burstStartS: 512.5, burstEndS: 530 });
    expect(burstCapture({ ok: true, capture: { id: 'c0123456789abcdef', source: 'ft897', radio: null, start: NOW, burst_start_s: null, burst_end_s: null } }))
      .toMatchObject({ radio: '', burstStartS: null, burstEndS: null });
    expect(burstCapture({ ok: true, capture: { id: 'c0123456789abcdef', source: 'ft897', start: NOW } })).toMatchObject({ burstStartS: null });
  });
  it('the burst view shows the radio beside the stream head and the place of the burst', async () => {
    const core = stub();
    const api = makeApi(new StubTransport(core, 0));
    const ref = core.rx.lines.find((l) => l.line.stream === 'ft897:PRAC-NET' && l.line.ref)!.line.ref!;
    const r = await api.rx_log({ ref });
    expect(r.capture).toMatchObject({ id: 'cap4', source: 'ft897', radio: 'ft897d', burst_start_s: 48, burst_end_s: 51 });
  });
});

describe('CAPTURES: the source column', () => {
  it('says which receiver made each recording; "-" from a core that sends none', async () => {
    setup({ layer: 'station', screen: 'CAPTURES' });
    await screen.findByTestId('captures-list-row-3');
    const heads = within(screen.getByTestId('captures-list')).getAllByRole('columnheader').map((h) => h.textContent);
    expect(heads.slice(0, 2)).toEqual(['Started', 'Source']);
    const src = (n: number) => within(screen.getByTestId(`captures-list-row-${n}`)).getAllByRole('cell')[1].textContent;
    expect([0, 1, 2, 3].map(src)).toEqual(['rsp2', 'rsp2', 'rsp2', 'ft897d']);
    cleanup();
    const core = stub();
    core.radio.captures = core.radio.captures.map(({ source: _s, ...c }) => c);
    setup({ layer: 'station', screen: 'CAPTURES' }, core);
    await screen.findByTestId('captures-list-row-3');
    expect(within(screen.getByTestId('captures-list-row-3')).getAllByRole('cell')[1].textContent).toBe('-');
  });
});

describe('review fixes (v0.2 RX LOG)', () => {
  const settle = () => new Promise((r) => setTimeout(r, RXLOG_POLL_MS + 700));

  it('MAIN reads one line per receiver: 120 RSP2 lines after an 897 line still leave the 897 row its line', async () => {
    const core = stub();
    core.rx.emit({ t: isoMs(NOW - 1000), stream: 'ft897:PRAC-NET', src: 'recording', event: 'checked', result: 'real', why: 'the 897 line' });
    for (let i = 0; i < 120; i++) core.rx.emit({ t: isoMs(NOW - 900 + i), stream: 'rsp2:scan:1', src: 'capture', event: 'heard', why: `rsp2 line ${i}` });
    setup({}, core);
    await waitFor(() => expect(screen.getByTestId('main-rx-ft897d').textContent).toMatch(/checked decoded ✓ - the 897 line$/));
    expect(screen.getByTestId('main-rx-rsp2').textContent).toMatch(/- rsp2 line 119$/);
    const reads = core.calls.filter((c) => c.cmd === 'rx_log');
    // One whole read of the newest lines, then the one line of a radio it did not reach (filtered by the radio's name) (a busy receiver never hides another).
    expect(reads).toEqual(expect.arrayContaining([{ cmd: 'rx_log', limit: 100 }, { cmd: 'rx_log', stream: 'ft897d', limit: 1 }]));
    expect(reads.some((c) => c.stream === 'rsp2')).toBe(false);
  });

  it('back-off: after "unknown cmd" the next read waits RX_BACKOFF_MS; the normal rate returns with the first other reply', async () => {
    expect(RX_BACKOFF_MS).toBe(60_000);
    expect(nextWait({ ok: false, error: 'unknown cmd rx_log' }, 2000)).toBe(60_000);
    expect(nextWait({ ok: false, error: 'core down: not connected' }, 2000)).toBe(2000);
    expect(nextWait({ ok: true }, 2000)).toBe(2000);
    expect(nextWait(null, 2000)).toBe(2000);
    vi.useFakeTimers();
    try {
      let served = false;
      const read = vi.fn(async (): Promise<CoreReply> => (served ? { ok: true, lines: [] } : { ok: false, error: 'unknown cmd rx_log' }));
      renderHook(() => useBackoffPolled(read, 2000));
      await vi.advanceTimersByTimeAsync(0);
      expect(read).toHaveBeenCalledTimes(1);
      await vi.advanceTimersByTimeAsync(10_000);
      expect(read).toHaveBeenCalledTimes(1);
      served = true;
      await vi.advanceTimersByTimeAsync(50_000);
      expect(read).toHaveBeenCalledTimes(2);
      await vi.advanceTimersByTimeAsync(2000);
      expect(read).toHaveBeenCalledTimes(3);
      await vi.advanceTimersByTimeAsync(2000);
      expect(read).toHaveBeenCalledTimes(4);
    } finally {
      vi.useRealTimers();
    }
  });

  it('back-off on MAIN, RX LOG and RADIO: a core without the calls is asked once, not every 2 s', async () => {
    const core = stub();
    core.rx.served = false;
    setup({ layer: 'station' }, core);
    await waitFor(() => expect(screen.getByTestId('main-rx-none').textContent).toMatch(/not available/));
    await settle();
    expect(core.calls.filter((c) => c.cmd === 'rx_log')).toHaveLength(1);
    key('y');
    await waitFor(() => expect(screen.getByTestId('rxlog-absent').textContent).toMatch(/no rx_log call/));
    await settle();
    // Walk defect 17: the core said it has no rx_log, so opening RX LOG does not ask again.
    expect(core.calls.filter((c) => c.cmd === 'rx_log')).toHaveLength(1);
    key('q');
    key('d');
    await waitFor(() => expect(screen.getByTestId('radio-radios-why').textContent).toMatch(/no receivers_status call/));
    // MAIN's strip asked on each of its two mounts, RADIO once, and the frame once; none of them asks again over a further wait.
    const n = core.calls.filter((c) => c.cmd === 'receivers_status').length;
    expect(n).toBe(4);
    await settle();
    expect(core.calls.filter((c) => c.cmd === 'receivers_status')).toHaveLength(n);
  }, 20_000);

  it('an inclusive core cursor never doubles the boundary line: the count holds over a further poll', async () => {
    const core = stub();
    core.rx.inclusiveCursor = true;
    setup({ layer: 'station', screen: 'RX-LOG' }, core);
    await waitFor(() => expect(rowCount()).toBe(11));
    act(() => {
      core.rx.emit({ t: isoMs(NOW), stream: 'rsp2:scan:2', src: 'capture', event: 'heard', why: 'new' });
    });
    await waitFor(() => expect(rowCount()).toBe(12), TAIL_WAIT);
    await settle();
    expect(rowCount()).toBe(12);
    expect(core.calls.filter((c) => c.cmd === 'rx_log' && c.since !== undefined).length).toBeGreaterThanOrEqual(2);
  }, 20_000);

  it('deduped keeps one copy of a line read twice, and two lines that differ only in why', () => {
    const a: RxRow = { id: 'x', t: '2026-11-23T01:01:00.000Z', stream: 'rsp2:scan:1', src: 'capture', event: 'heard', why: 'one' };
    const rows = deduped([a, { ...a, id: 'y' }, { ...a, why: 'two' }]);
    expect(rows.map((r) => r.id)).toEqual(['2026-11-23T01:01:00.000Z rsp2:scan:1 heard', '2026-11-23T01:01:00.000Z rsp2:scan:1 heard (2)']);
  });

  it('the filter line, the event cells and lineText never draw a frequency', async () => {
    const r: RxRow = { id: 'x', t: '2026-11-23T01:01:00.000Z', stream: 'rsp2:7.074 MHz', src: 'live', event: '14100 kHz' };
    expect(lineText(r)).toBe(`23-0101Z ${freqNotShown()} ${freqNotShown()}`);
    const core = stub();
    core.rx.emit({ t: isoMs(NOW), stream: 'rsp2:7.074 MHz' as string, src: 'live', event: '14100 kHz' as never, why: 'x' });
    setup({ layer: 'station', screen: 'RX-LOG' }, core);
    await waitFor(() => expect(rowCount()).toBe(12));
    expect(within(row(0)).getAllByRole('cell').map((c) => c.textContent).slice(1, 3)).toEqual([freqNotShown(), freqNotShown()]);
    for (let i = 0; i < 4 && !/MHz|Stream: \(not/.test(screen.getByTestId('rxlog-stream').textContent ?? ''); i++) key('s');
    expect(screen.getByTestId('rxlog-stream').textContent).toBe(`Stream: ${freqNotShown()} (s)`);
    key('ArrowDown');
    key('Enter');
    await screen.findByTestId('rxlog-burst');
    expect(document.body.textContent).not.toMatch(/MHz|kHz|7\.074/);
  });

  it('a missing call says "not available" once on RX LOG', async () => {
    const core = stub();
    core.rx.served = false;
    setup({ layer: 'station', screen: 'RX-LOG' }, core);
    await waitFor(() => expect(screen.getByTestId('rxlog-absent').textContent).toMatch(/no rx_log call/));
    expect((screen.getByTestId('screen-RX-LOG').textContent ?? '').match(/not available/g)).toHaveLength(1);
  });

  it('g pressed while a read is in flight is queued, not dropped', async () => {
    const core = stub();
    setup({ layer: 'station', screen: 'RX-LOG' }, core, 150);
    await waitFor(() => expect(rowCount()).toBe(11));
    const whole = () => core.calls.filter((c) => c.cmd === 'rx_log' && c.since === undefined && c.ref === undefined).length;
    const before = whole();
    key('g');
    key('g');
    await waitFor(() => expect(whole()).toBe(before + 2), { timeout: 2000 });
  });

  it('the pick stays on its line across a "more" reply and the whole read after it', async () => {
    const core = stub();
    setup({ layer: 'station', screen: 'RX-LOG' }, core);
    await waitFor(() => expect(rowCount()).toBe(11));
    key('ArrowDown');
    key('ArrowDown');
    const picked = row(1).getAttribute('data-id');
    core.rx.moreNext = true;
    act(() => {
      core.rx.emit({ t: isoMs(NOW), stream: 'rsp2:scan:2', src: 'capture', event: 'heard', why: 'new' });
    });
    await waitFor(() => expect(rowCount()).toBe(12), TAIL_WAIT);
    await settle();
    const sel = screen.getAllByTestId(/^rxlog-list-row-\d+$/).find((r) => r.getAttribute('aria-selected') === 'true');
    expect(sel?.getAttribute('data-id')).toBe(picked);
    expect(core.calls.filter((c) => c.cmd === 'rx_log' && c.since === undefined).length).toBeGreaterThanOrEqual(2);
  }, 20_000);

  it('new rows never pull a hand-scrolled list back to the pick; moving the pick does', async () => {
    const spy = vi.fn();
    const had = Object.getOwnPropertyDescriptor(Element.prototype, 'scrollIntoView');
    Object.defineProperty(Element.prototype, 'scrollIntoView', { configurable: true, value: spy });
    try {
      const core = stub();
      setup({ layer: 'station', screen: 'RX-LOG' }, core);
      await waitFor(() => expect(rowCount()).toBe(11));
      key('ArrowDown');
      await waitFor(() => expect(spy).toHaveBeenCalled());
      const n = spy.mock.calls.length;
      act(() => {
        core.rx.emit({ t: isoMs(NOW), stream: 'rsp2:scan:2', src: 'capture', event: 'heard', why: 'new' });
      });
      await waitFor(() => expect(rowCount()).toBe(12), TAIL_WAIT);
      expect(spy.mock.calls.length).toBe(n);
      key('ArrowDown');
      await waitFor(() => expect(spy.mock.calls.length).toBe(n + 1));
    } finally {
      if (had) Object.defineProperty(Element.prototype, 'scrollIntoView', had);
      else delete (Element.prototype as unknown as { scrollIntoView?: unknown }).scrollIntoView;
    }
  });
});
