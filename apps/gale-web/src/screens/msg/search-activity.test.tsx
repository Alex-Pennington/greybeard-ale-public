// MSG-SEARCH and MSG-ACTIVITY (W2) rendered against the stub core, by keys and mouse. Both are
// Station screens (spec section 8) and only read: no change-making call reaches the core.
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { App } from '../../App';
import { StubCore, StubTransport } from '../../core/stub';
import { CHANGING } from '../../core/calls';
import type { FrameState } from '../../state/frame';
import { forgetRemembered } from './MsgList';
import { activityLine } from './Activity';
import { searchRequest, EMPTY_SEARCH } from './Search';

afterEach(() => {
  cleanup();
  forgetRemembered();
});

function setup(initial: Partial<FrameState> = {}, core = new StubCore()) {
  const t = new StubTransport(core, 0);
  render(<App transport={t} initial={{ screen: 'MAIN', ...initial }} />);
  return { core, t };
}
const calls = (core: StubCore, cmd: string) => core.calls.filter((c) => c.cmd === cmd);
const changes = (core: StubCore) => core.calls.filter((c) => (CHANGING as readonly string[]).includes(c.cmd));
const key = (k: string, extra: Partial<KeyboardEventInit> = {}) => fireEvent.keyDown(window, { key: k, ...extra });
const selected = (list: string) => document.querySelector(`[data-testid^="${list}-row-"][aria-selected="true"]`)?.getAttribute('data-id') ?? undefined;
const help = () => screen.getByTestId('help-line').textContent;

describe('in the Station layer (spec section 8)', () => {
  it.each([['s', 'F6', 'MSG-SEARCH'], ['a', 'F7', 'MSG-ACTIVITY']])('%s / %s: %s only after F8', (letter, fkey, id) => {
    setup();
    key(letter!);
    expect(screen.getByTestId('screen-id').textContent).toBe('MAIN');
    expect(help()).toMatch(/under Station setup: press F8 first/);
    if (fkey) {
      key(fkey);
      expect(screen.getByTestId('screen-id').textContent).toBe('MAIN');
    }
    key('F8');
    key(letter!);
    expect(screen.getByTestId('screen-id').textContent).toBe(id);
    key('F8');
    expect(screen.getByTestId('screen-id').textContent).toBe('MAIN');
  });
});

describe('MSG-SEARCH', () => {
  it('Enter in a field asks the core; the results are the in-box rows, nothing selected; the line under them is the core\'s filter', async () => {
    const { core } = setup({ layer: 'station' });
    key('s');
    expect(document.activeElement).not.toBe(screen.getByTestId('s-sender'));
    key('/');
    expect(document.activeElement).toBe(screen.getByTestId('s-sender'));
    fireEvent.change(screen.getByTestId('s-sender'), { target: { value: 'aam49' } });
    fireEvent.click(screen.getByTestId('s-f-unprocessed'));
    fireEvent.keyDown(screen.getByTestId('s-sender'), { key: 'Enter' });
    await screen.findByTestId('search-row-2');
    expect(calls(core, 'search')).toEqual([{ cmd: 'search', sender: 'aam49', filters: 'unprocessed', limit: 200 }]);
    expect(screen.getByTestId('search-filter').textContent).toBe('filter: SENDER CONTAINS AAM49 AND (UNPROCESSED)');
    expect(selected('search')).toBeUndefined();
    expect(help()).toMatch(/^3 found/);
    const heads = [...document.querySelectorAll('[data-testid="search"] th')].map((x) => x.textContent);
    expect(heads).toEqual(['#', 'DTG', 'Urgency (PREC)', 'From', 'To', 'Message (MSG ID)', 'State']);
    expect(changes(core)).toEqual([]);
  });

  it('Enter reads the selected message; Esc back asks the same search again and keeps the selection', async () => {
    const { core } = setup({ layer: 'station' });
    key('s');
    fireEvent.change(screen.getByTestId('s-serial'), { target: { value: '0002' } });
    key('Enter', { ctrlKey: true });
    await screen.findByTestId('search-row-0');
    fireEvent.keyDown(screen.getByTestId('s-serial'), { key: 'Escape' });
    key('Enter');
    expect(help()).toMatch(/pick a message first/);
    key('ArrowDown');
    expect(selected('search')).toBe('AAM494-2');
    key('Enter');
    await screen.findByTestId('view-head');
    key('Escape');
    await screen.findByTestId('search-row-0');
    expect(calls(core, 'search')).toHaveLength(2);
    expect(calls(core, 'search')[1]).toEqual(calls(core, 'search')[0]);
    expect(selected('search')).toBe('AAM494-2');
  });

  it('a bad expression comes back in the core\'s words, beside the form and on the help line', async () => {
    setup({ layer: 'station', screen: 'MSG-SEARCH' });
    fireEvent.change(screen.getByTestId('s-expr'), { target: { value: 'frm ~ X' } });
    fireEvent.keyDown(screen.getByTestId('s-expr'), { key: 'Enter' });
    await screen.findByTestId('search-error');
    expect(screen.getByTestId('search-error').textContent).toMatch(/^filter: .*\(at character 1\)$/);
    expect(help()).toMatch(/^not searched: filter:/);
    expect(screen.getByTestId('search-empty').textContent).toBe('not searched');
  });

  it('a double click opens a result; n empties the form', async () => {
    setup({ layer: 'station', screen: 'MSG-SEARCH' });
    key('Enter', { ctrlKey: true });
    await screen.findByTestId('search-row-1');
    fireEvent.doubleClick(screen.getByTestId('search-row-1'));
    await screen.findByTestId('view-head');
    expect(screen.getByRole('heading').textContent).toContain('AAM494-2');
    key('Escape');
    await screen.findByTestId('search-row-1');
    fireEvent.change(screen.getByTestId('s-dtg'), { target: { value: '329%' } });
    fireEvent.keyDown(screen.getByTestId('s-dtg'), { key: 'Escape' });
    key('n');
    expect((screen.getByTestId('s-dtg') as HTMLInputElement).value).toBe('');
  });

  it('searchRequest sends only what was filled, the filters in the spec\'s order', () => {
    expect(searchRequest({ ...EMPTY_SEARCH, vals: { ...EMPTY_SEARCH.vals, types: ' SITREP ' }, filters: ['discarded', 'delivered'], expr: ' ' }))
      .toEqual({ sender: undefined, serial: undefined, dtg: undefined, recipient: undefined, types: 'SITREP', filters: 'delivered,discarded', expr: undefined, limit: 200 });
  });
});

describe('MSG-ACTIVITY', () => {
  it('IN/OUT, APP and EVENTS tail the log with after; Right, Left and a click move the tabs', async () => {
    const { core } = setup({ layer: 'station' });
    key('a');
    await waitFor(() => expect(screen.getByTestId('activity-pane').textContent).toMatch(/IN   -  AAM495-11  received ROUTINE from AAM495/));
    expect(screen.getByTestId('activity-counters').textContent).toMatch(/^Since the core started: received 3, done 0/);
    key('ArrowRight');
    await waitFor(() => expect(screen.getByTestId('activity-pane').textContent).toMatch(/core started \(practice\)/));
    expect(screen.getByTestId('activity-pane').textContent).not.toMatch(/AAM49/);
    key('ArrowRight');
    expect(screen.getByTestId('activity-pane').textContent).toBe('/ searches: the events of the messages that match');
    fireEvent.click(screen.getByTestId('atab-io'));
    expect(screen.getByTestId('activity-pane').getAttribute('data-stream')).toBe('io');
    key('ArrowLeft');
    expect(screen.getByTestId('activity-pane').getAttribute('data-stream')).toBe('msg');
    const io = calls(core, 'log').filter((c) => c.stream === 'io');
    expect(io[0]).toEqual({ cmd: 'log', stream: 'io', after: 0, limit: 200 });
    expect(changes(core)).toEqual([]);
  });

  it('a new line shows within a poll, asked after the last one seen', async () => {
    const { core } = setup({ layer: 'station', screen: 'MSG-ACTIVITY' });
    await waitFor(() => expect(screen.getByTestId('activity-pane').textContent).toMatch(/AAM493-7/));
    act(() => core.addLog('received FLASH from AAM492', 'AAM492-9', 'in'));
    await waitFor(() => expect(screen.getByTestId('activity-pane').textContent).toMatch(/AAM492-9  received FLASH from AAM492/), { timeout: 3000 });
    const io = calls(core, 'log').filter((c) => c.stream === 'io');
    expect(io.at(-1)!.after).toBe(6);
    expect((screen.getByTestId('activity-pane').textContent!.match(/AAM493-7/g) ?? [])).toHaveLength(1);
  });

  it('/ then Enter shows EVENTS for what was typed; c clears the view only', async () => {
    const { core } = setup({ layer: 'station', screen: 'MSG-ACTIVITY' });
    await waitFor(() => expect(screen.getByTestId('activity-pane').textContent).toMatch(/AAM493-7/));
    key('/');
    expect(document.activeElement).toBe(screen.getByTestId('activity-q'));
    fireEvent.change(screen.getByTestId('activity-q'), { target: { value: 'aam494' } });
    fireEvent.keyDown(screen.getByTestId('activity-q'), { key: 'Enter' });
    await waitFor(() => expect(screen.getByTestId('activity-pane').textContent).toMatch(/AAM494-2  tagged by the operator/));
    expect(screen.getByTestId('activity-pane').textContent).not.toMatch(/AAM495/);
    expect(calls(core, 'log').at(-1)).toMatchObject({ stream: 'msg', q: 'aam494', after: 0 });
    const before = core.calls.length;
    key('c');
    expect(screen.getByTestId('activity-pane').textContent).toBe('nothing yet');
    expect(help()).toBe("view cleared (the core's log is untouched)");
    expect(core.calls.slice(before).filter((c) => c.cmd !== 'status' && c.cmd !== 'log' && c.cmd !== 'activity_counters')).toEqual([]);
  });

  it('a line in words: time, direction and route on IN/OUT, the id, the text', () => {
    expect(activityLine({ seq: 1, ts: 1795579872, id: 'AAM491-17', text: 'queued  ROUTINE\nfor AAM492', dir: 'out', route: 'R' }, 'io'))
      .toBe('04:11:12Z  OUT  R  AAM491-17  queued ROUTINE for AAM492');
    expect(activityLine({ seq: 1, text: 'x' }, 'app')).toBe('--:--:--Z  x');
  });
});
