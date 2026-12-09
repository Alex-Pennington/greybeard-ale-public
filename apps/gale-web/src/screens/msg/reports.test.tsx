// MSG-REPORTS (W2) rendered against the stub core, by keys and mouse. A Station screen (spec
// section 8). It reads; COMTRAFICSUM opens a draft in MSG-COMPOSE and sends nothing; e writes the
// report shown to the export folder through report_export (appliance-core 80f5721), at once.
import { screenDef } from '../../screens';
import { t as expectedSheetText } from '../../sheet';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { App } from '../../App';
import { StubCore, StubTransport } from '../../core/stub';
import { CHANGING } from '../../core/calls';
import type { FrameState } from '../../state/frame';
import { forgetRemembered } from './MsgList';
import { comtrafsumNote, monthGrid, parseDay, shiftDay } from './Reports';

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
const help = () => screen.getByTestId('help-line').textContent;

describe('in the Station layer (spec section 8)', () => {
  it.each([['r', null, 'MSG-REPORTS']])('%s / %s: %s only after F8', (letter, fkey, id) => {
    setup();
    key(letter!);
    expect(screen.getByTestId('screen-id').textContent).toBe('MAIN');
    expect(help()).toBe(expectedSheetText('note.station-only', { what: screenDef(id).label }));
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

describe('MSG-REPORTS', () => {
  it('1 shows the station log for the days picked; 2 COMTRAFSTAT; nothing changes', async () => {
    const { core } = setup({ layer: 'station' });
    key('r');
    fireEvent.change(screen.getByTestId('r-from'), { target: { value: '2026-11-01' } });
    fireEvent.change(screen.getByTestId('r-to'), { target: { value: '2026-11-25' } });
    key('1');
    await screen.findByTestId('report-out');
    expect(calls(core, 'report')).toEqual([{ cmd: 'report', kind: 'station_log', from: '2026-11-01', to: '2026-11-25', lines_per_page: 60 }]);
    expect(screen.getByTestId('report-out').textContent).toMatch(/^STATION LOG AAM491 2026-11-01 TO 2026-11-25/);
    expect(screen.getByTestId('report-title').textContent).toBe(expectedSheetText('report-title', {
      title: expectedSheetText('report-station_log'), span: expectedSheetText('report-title.span', { from: '2026-11-01', to: '2026-11-25' }), pages: 1,
    }));
    key('2');
    await waitFor(() => expect(screen.getByTestId('report-out').textContent).toMatch(/^COMTRAFSTAT AAM491/));
    expect(changes(core)).toEqual([]);
  });

  it('pages are marked; fewer than 10 or more than 200 lines a page is refused before the core is asked', async () => {
    const { core } = setup({ layer: 'station', screen: 'MSG-REPORTS' });
    fireEvent.change(screen.getByTestId('r-per'), { target: { value: '9' } });
    key('1');
    expect(screen.getByTestId('report-error').textContent).toBe(expectedSheetText('reports-why.lines', { min: '10', max: '200' }));
    expect(calls(core, 'report')).toHaveLength(0);
    for (let i = 0; i < 12; i++) core.handle({ cmd: 'compose_send', template: 'GENADMIN_SIMPLE', service: 'mars', routing: 'AAM492', to: 'AAM492', subj: 'S', remarks: 'T' });
    fireEvent.change(screen.getByTestId('r-per'), { target: { value: '10' } });
    key('1');
    await waitFor(() => expect(screen.getByTestId('report-out').textContent).toMatch(/--- page 2 of 2 ---/));
  });

  it('a first day after the last day, or not a date, is refused before the core is asked', async () => {
    const { core } = setup({ layer: 'station', screen: 'MSG-REPORTS' });
    fireEvent.change(screen.getByTestId('r-from'), { target: { value: '2026-11-20' } });
    fireEvent.change(screen.getByTestId('r-to'), { target: { value: '2026-11-19' } });
    key('1');
    expect(help()).toBe(expectedSheetText('reports-say-problem', {
      label: expectedSheetText('report-station_log'), why: expectedSheetText('reports-why.order'),
    }));
    fireEvent.change(screen.getByTestId('r-to'), { target: { value: '2026-02-30' } });
    key('3');
    expect(screen.getByTestId('report-error').textContent).toBe(expectedSheetText('reports-why.last'));
    expect(calls(core, 'report')).toHaveLength(0);
  });

  it('walk defect 7: the screen says COMTRAFICSUM RECEIVED leaves out modem decodes', async () => {
    render(<App transport={new StubTransport(new StubCore(), 0)} initial={{ screen: 'MSG-REPORTS', layer: 'station' }} />);
    await waitFor(() => expect(screen.getByTestId('report-note').textContent).toBe(comtrafsumNote()));
    expect(comtrafsumNote()).not.toMatch(/unverified/i);
  });
  it('3 COMTRAFICSUM opens its draft in MSG-COMPOSE and sends nothing', async () => {
    const { core } = setup({ layer: 'station', screen: 'MSG-REPORTS' });
    fireEvent.change(screen.getByTestId('r-from'), { target: { value: '2026-11-01' } });
    fireEvent.change(screen.getByTestId('r-to'), { target: { value: '2026-11-25' } });
    key('3');
    await screen.findByTestId('f-text');
    expect(screen.getByTestId('screen-id').textContent).toBe('MSG-COMPOSE');
    expect((screen.getByTestId('f-subject') as HTMLInputElement).value).toBe('COMTRAFICSUM 2026-11-01 TO 2026-11-25');
    // The core's draft: the report without its heading line, which is the subject.
    expect((screen.getByTestId('f-text') as HTMLTextAreaElement).value).toMatch(/^RECEIVED {2}Z 0 .*\nSENT .*\nPENDING ACTION NOW 3\n$/s);
    expect(help()).toBe(expectedSheetText('reports-say-draft', { note: comtrafsumNote() }));
    expect(calls(core, 'compose_send')).toHaveLength(0);
    expect(changes(core)).toEqual([]);
  });

  it('e exports the report shown through report_export, with the store it was pressed against; with no report it says pick one first', async () => {
    const { core } = setup({ layer: 'station', screen: 'MSG-REPORTS' });
    key('e');
    expect(help()).toBe(expectedSheetText('reports-nothing-to-export'));
    expect(calls(core, 'report_export')).toEqual([]);
    key('2');
    await screen.findByTestId('report-out');
    key('e');
    await waitFor(() => expect(screen.getByTestId('help-line').getAttribute('data-text-id')).toBe('do-report-export.done'));
    expect(help()).toContain(expectedSheetText('do-report-export.in-folder', { folder: 'export' }));
    expect(help()).toMatch(/comtrafstat-\d{4}-\d{2}-\d{2}-\d{4}-\d{2}-\d{2}\.txt/);
    expect(calls(core, 'report_export')).toEqual([expect.objectContaining({ kind: 'comtrafstat' })]);
    expect(core.expected.map((e) => [e.cmd, e.expect_store])).toEqual([['report_export', 'real']]);
    expect(core.exported).toHaveLength(1);
    expect(changes(core).map((c) => c.cmd)).toEqual(['report_export']);
  });
  it('e: a refusal says not exported, in the core\'s words', async () => {
    const core = new StubCore();
    setup({ layer: 'station', screen: 'MSG-REPORTS' }, core);
    key('1');
    await screen.findByTestId('report-out');
    core.handle({ cmd: 'training', on: 'Y' }); // another client: the core now answers from the practice store
    key('e');
    await waitFor(() => expect(screen.getByTestId('help-line').getAttribute('data-text-id')).toBe('do-export.failed'));
    expect(core.exported).toEqual([]);
  });

  it('in a day field: Up a day earlier, Down a day later, PgUp and PgDn a month, the wheel a day per notch; a click on the grid picks a day', () => {
    setup({ layer: 'station', screen: 'MSG-REPORTS' });
    const from = screen.getByTestId('r-from') as HTMLInputElement;
    fireEvent.change(from, { target: { value: '2026-03-01' } });
    fireEvent.focus(from);
    fireEvent.keyDown(from, { key: 'ArrowUp' });
    expect(from.value).toBe('2026-02-28');
    fireEvent.keyDown(from, { key: 'ArrowDown' });
    fireEvent.keyDown(from, { key: 'ArrowDown' });
    expect(from.value).toBe('2026-03-02');
    fireEvent.keyDown(from, { key: 'PageUp' });
    expect(from.value).toBe('2026-02-02');
    fireEvent.wheel(from, { deltaY: -100 });
    fireEvent.wheel(from, { deltaY: -100 });
    expect(from.value).toBe('2026-01-31');
    fireEvent.wheel(from, { deltaY: 100 });
    expect(from.value).toBe('2026-02-01');
    fireEvent.click(screen.getByTestId('r-day-14'));
    expect(from.value).toBe('2026-02-14');
  });

  it('the day helpers', () => {
    expect(parseDay('2026-02-29')).toBeNull();
    expect(parseDay('2028-02-29')).not.toBeNull();
    expect(shiftDay('2026-01-31', 0, 1)).toBe('2026-02-28');
    expect(shiftDay('2026-12-31', 1)).toBe('2027-01-01');
    expect(monthGrid('2026-11-25')[0]).toEqual([0, 0, 0, 0, 0, 0, 1]); // 1 Nov 2026 is a Sunday
  });
});
