// MSG-COMPOSE (W1): the member's three fields fill the real template's keys; problems show beside
// the field they belong to, in the member's words; a reply and a draft open it filled in.
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { App } from '../App';
import { t } from '../sheet';
import { StubCore, StubTransport } from '../core/stub';
import type { FrameState } from '../state/frame';
import { askedFields, buildRequest, issueText, memberMap, offeredProcedures, templateChoices, type FormField } from './Compose';
import { addressService, bookAddrs, servicesOf } from './compose/service';
import { t as sheetT } from '../sheet';

afterEach(cleanup);

const core = new StubCore();
const GENADMIN = core.formFields() as FormField[];
const FREE = core.freeFormFields() as FormField[];
const VALS = { to_station: 'AAM492', subject: 'NET CHECK-IN', text: 'ALL WELL HERE' };

describe('memberMap and buildRequest', () => {
  it('GENADMIN_SIMPLE as the real core gives it: To fills routing and to, Subject subj, Text remarks', () => {
    expect(memberMap(GENADMIN)).toEqual({ to: ['routing', 'to'], subject: 'subj', text: 'remarks' });
    const req = buildRequest('GENADMIN_SIMPLE', GENADMIN, VALS);
    expect(req).toMatchObject({ template: 'GENADMIN_SIMPLE', routing: 'AAM492', to: 'AAM492', subj: 'NET CHECK-IN', remarks: 'ALL WELL HERE', prec: 'R', originator: 'AAM491', to_station: '' });
  });

  it('FREE_FORM has no subject field: the subject leads the text (gale-term COMTRAFSUM lesson)', () => {
    expect(memberMap(FREE)).toEqual({ to: ['routing', 'to'], subject: null, text: 'text' });
    expect(buildRequest('FREE_FORM', FREE, VALS).text).toBe('NET CHECK-IN\nALL WELL HERE');
  });

  it('a template with only the over-the-air station fills that from To', () => {
    const f: FormField[] = [{ key: 'to_station', label: 'To', kind: 'call' }, { key: 'subject', label: 'Subject', kind: 'text' }, { key: 'text', label: 'Text', kind: 'lines' }];
    expect(memberMap(f)).toEqual({ to: ['to_station'], subject: 'subject', text: 'text' });
  });

  it('a draft precedence is used only where the template has one', () => {
    expect(buildRequest('GENADMIN_SIMPLE', GENADMIN, VALS, 'P').prec).toBe('P');
  });

  it("an issue about a field To fills is named in the member's words", () => {
    const map = memberMap(GENADMIN);
    expect(issueText({ field: 'routing', level: 'error', text: 'Addressees (heading line) is empty.', fix: 'The call signs.' }, GENADMIN, map))
      .toBe('To (call sign) is empty. The call signs.');
    expect(issueText({ field: 'wrap', level: 'error', text: 'Break lines is odd.', fix: 'Y or N.' }, GENADMIN, map)).toBe('Break lines is odd. Y or N.');
  });
});

function setup(initial: Partial<FrameState> = {}, c = new StubCore()) {
  render(<App transport={new StubTransport(c, 0)} initial={{ screen: 'MSG-COMPOSE', ...initial }} />);
  return c;
}

describe('MSG-COMPOSE on screen', () => {
  it('shows the addressee fields as filled from To, not asked; never a DTG or class field to type', async () => {
    setup();
    await screen.findByTestId('shown-routing');
    fireEvent.change(screen.getByTestId('f-to_station'), { target: { value: 'aam492' } });
    expect((screen.getByTestId('f-to_station') as HTMLInputElement).value).toBe('AAM492');
    expect(screen.getByTestId('shown-routing').textContent).toBe('Addressees (heading line)AAM492 (from To)');
    expect(screen.getByTestId('shown-to').textContent).toContain('AAM492 (from To)');
    expect(screen.getByTestId('shown-originator').textContent).toContain('AAM491');
    expect(screen.queryByTestId('shown-subj')).toBeNull();
    expect(screen.queryByTestId('shown-remarks')).toBeNull();
  });

  it('leaving a field checks it; a problem shows beside its field in plain words', async () => {
    const c = setup();
    await screen.findByTestId('shown-routing');
    fireEvent.change(screen.getByTestId('f-subject'), { target: { value: 'NET CHECK-IN' } });
    fireEvent.blur(screen.getByTestId('f-subject'));
    expect((await screen.findByTestId('issue-to_station')).textContent).toMatch(/^To \(call sign\) is empty\./);
    expect((await screen.findByTestId('issue-text')).textContent).toMatch(/^Text is empty\./);
    expect(screen.queryByTestId('issue-subject')).toBeNull();
    expect(c.calls.filter((x) => x.cmd === 'compose_check').at(-1)).toMatchObject({ routing: '', to: '', subj: 'NET CHECK-IN' });
  });

  it('a full message checked clean shows what goes out (PREVIEW)', async () => {
    setup();
    await screen.findByTestId('shown-routing');
    fireEvent.change(screen.getByTestId('f-to_station'), { target: { value: 'AAM492' } });
    fireEvent.change(screen.getByTestId('f-subject'), { target: { value: 'NET CHECK-IN' } });
    fireEvent.change(screen.getByTestId('f-text'), { target: { value: 'ALL WELL HERE' } });
    fireEvent.blur(screen.getByTestId('f-text'));
    expect((await screen.findByTestId('preview')).textContent).toContain('RR AAM492 DE AAM491');
  });

  it('Ctrl+Enter on a full message asks one traffic question naming the route; it is written first, and nothing is keyed before the y', async () => {
    const c = setup();
    await screen.findByTestId('shown-routing');
    fireEvent.change(screen.getByTestId('f-to_station'), { target: { value: 'AAM492' } });
    fireEvent.change(screen.getByTestId('f-subject'), { target: { value: 'NET CHECK-IN' } });
    fireEvent.change(screen.getByTestId('f-text'), { target: { value: 'ALL WELL HERE' } });
    fireEvent.keyDown(screen.getByTestId('f-text'), { key: 'Enter', ctrlKey: true });
    const q = await screen.findByTestId('confirm');
    expect(q.textContent).toContain("Queue on the station's outbox as audio (WAV); the radio is not keyed.");
    // The To line, by its entry's words in the profile in force, up to the form's slot.
    const toLine = t('compose-ask-to-line', { to: 'AAM492', urgency: 'Routine (PRECEDENCE R)', form: '\u0000', procedure: '' }).split('\u0000')[0];
    expect(q.textContent).toContain(toLine);
    // Written before the question (gale-key): nothing is keyed before the y.
    expect(c.calls.filter((x) => x.cmd === 'compose_send')).toHaveLength(1);
    expect(c.calls.filter((x) => x.cmd === 'key_confirm')).toHaveLength(0);
  });

  it('Ctrl+Enter before compose_form answers says the form is still loading: no question, no check, nothing sent', async () => {
    const c = new StubCore();
    const t = new StubTransport(c, 0);
    t.muteReplies = true;
    t.muteCmds = ['compose_form'];
    t.muteMs = 60_000;
    render(<App transport={t} initial={{ screen: 'MSG-COMPOSE' }} />);
    await waitFor(() => expect(c.calls.some((x) => x.cmd === 'compose_form')).toBe(true));
    fireEvent.change(screen.getByTestId('f-to_station'), { target: { value: 'AAM492' } });
    fireEvent.change(screen.getByTestId('f-subject'), { target: { value: 'NET CHECK-IN' } });
    fireEvent.change(screen.getByTestId('f-text'), { target: { value: 'ALL WELL HERE' } });
    fireEvent.keyDown(screen.getByTestId('f-text'), { key: 'Enter', ctrlKey: true });
    await waitFor(() => expect(screen.getByTestId('help-line').textContent).toBe('not sent: the form is still loading; nothing was sent. Press Ctrl+Enter again in a moment'));
    expect(screen.queryByTestId('confirm')).toBeNull();
    expect(c.calls.filter((x) => x.cmd === 'compose_send' || x.cmd === 'compose_check')).toEqual([]);
    expect(screen.queryByTestId('shown-routing')).toBeNull();
  });

  it('a draft (COMTRAFSUM, W2) opens on its template with its words', async () => {
    setup({ draft: { template: 'FREE_FORM', subject: 'COMTRAFSUM', text: 'PRACTICE SUMMARY', prec: 'P' } });
    await screen.findByTestId('shown-routing');
    expect((screen.getByTestId('f-subject') as HTMLInputElement).value).toBe('COMTRAFSUM');
    expect((screen.getByTestId('f-text') as HTMLTextAreaElement).value).toBe('PRACTICE SUMMARY');
    expect(screen.getByTestId('shown-prec').textContent).toContain('Priority (PRECEDENCE P)');
    expect(screen.getByTestId('shown').textContent).toContain('Free form');
  });

  it('walk defect 19: Esc with a message typed asks on the screen; n stays with it, y leaves; an untouched one leaves at once', async () => {
    const c = setup({ screen: 'MSG-COMPOSE' });
    await screen.findByTestId('shown-routing');
    fireEvent.change(screen.getByTestId('f-subject'), { target: { value: 'NET CHECK-IN' } });
    fireEvent.keyDown(screen.getByTestId('f-subject'), { key: 'Escape' });
    fireEvent.keyDown(window, { key: 'Escape' });
    expect(screen.getByTestId('compose-leave').textContent).toMatch(/Leave and drop what is typed\?Typed here: Subject\./);
    expect(screen.getByTestId('screen-id').textContent).toBe('MSG-COMPOSE');
    fireEvent.keyDown(window, { key: 'n' });
    expect(screen.queryByTestId('compose-leave')).toBeNull();
    expect((screen.getByTestId('f-subject') as HTMLInputElement).value).toBe('NET CHECK-IN');
    fireEvent.keyDown(window, { key: 'Escape' });
    fireEvent.keyDown(window, { key: 'Escape' });
    expect(screen.queryByTestId('compose-leave')).toBeNull();
    expect(screen.getByTestId('screen-id').textContent).toBe('MSG-COMPOSE');
    fireEvent.keyDown(window, { key: 'Escape' });
    fireEvent.keyDown(window, { key: 'y' });
    expect(screen.getByTestId('screen-id').textContent).toBe('MAIN');
    expect(c.calls.filter((x) => x.cmd === 'compose_send')).toHaveLength(0);
    cleanup();
    setup({ screen: 'MSG-COMPOSE' });
    await screen.findByTestId('shown-routing');
    fireEvent.keyDown(window, { key: 'Escape' });
    expect(screen.getByTestId('screen-id').textContent).toBe('MAIN');
  });

  it('F2 after a reply opens a new message, not the reply again', async () => {
    setup({ draft: { to: 'AAM494', replyTo: 'AAM494-2' }, screen: 'MSG-COMPOSE' });
    await screen.findByTestId('shown-routing');
    expect(screen.getByRole('heading').textContent).toBe('Reply to AAM494-2 (COMPOSE)');
    fireEvent.keyDown(screen.getByTestId('f-subject'), { key: 'Escape' });
    fireEvent.keyDown(window, { key: 'Escape' });
    fireEvent.keyDown(window, { key: 'F2' });
    await waitFor(() => expect(screen.getByRole('heading').textContent).toBe('New message (COMPOSE)'));
    expect((screen.getByTestId('f-to_station') as HTMLInputElement).value).toBe('');
  });
});

// Roadmap #18 stage 1, item 6 (the core's docs/api.md, "Services"): a message takes the service of
// its destination's book entry; an address the book does not hold takes the service the operator
// picks at compose; compose_send carries `service`. Every call and name here is made up.
describe('MSG-COMPOSE: the service comes from the address typed', () => {
  const HAM = { name: 'PRACTICE HAM', kind: 'station' as const, call: 'PRAC-HAM', ri: '', ale: 'PRACHAM', note: '', source: 'local', service: 'amateur' as const };
  const station = (world: 'mars' | 'amateur' | 'both') => {
    const c = new StubCore();
    c.radio.worked = new Set(world === 'both' ? ['mars', 'amateur'] : [world]);
    c.settings.book.push({ ...HAM, members: [] });
    return setup({}, c);
  };
  const type = (id: string, value: string) => fireEvent.change(screen.getByTestId(id), { target: { value } });
  const sendIt = () => fireEvent.keyDown(screen.getByTestId('f-text'), { key: 'Enter', ctrlKey: true });
  const sends = (c: StubCore) => c.calls.filter((x) => x.cmd === 'compose_send');

  it("addressService: the book entry's service by name, call, RI or ALE address; none held; two services", async () => {
    const c = new StubCore();
    c.settings.book.push({ ...HAM, members: [] });
    const book = bookAddrs(c.handle({ cmd: 'book_list' }))!;
    expect(addressService('', book)).toEqual({ kind: 'empty' });
    for (const to of ['PRAC-HAM', 'prac-ham', 'PRACHAM', 'PRACTICE HAM']) expect(addressService(to, book), to).toEqual({ kind: 'book', service: 'amateur' });
    expect(addressService('PRAC-TWO', book)).toEqual({ kind: 'book', service: 'mars' });
    expect(addressService('PRACNCS PRAC-TWO', book)).toEqual({ kind: 'book', service: 'mars' });
    expect(addressService('AAM492', book)).toEqual({ kind: 'unlisted' });
    expect(addressService('PRAC-TWO, PRAC-HAM', book)).toEqual({ kind: 'mixed', services: ['amateur', 'mars'] });
    // A book that can't be read is no book: null, never an empty one.
    expect(bookAddrs({ ok: false, error: 'unknown cmd book_list' })).toBeNull();
  });

  it('servicesOf: the services the core lists, by name, with what the table says of each', () => {
    const c = new StubCore();
    c.radio.worked = new Set(['mars', 'amateur']);
    expect(servicesOf(c.handle({ cmd: 'services_list' }))).toMatchObject([
      { service: 'mars', name: 'MARS', worked: true, transmit: true, keys: true, listenOnly: false, stationId: false, identity: false, namesPrivate: true, referenceOldS: 259200, trim: null },
      { service: 'amateur', name: 'Amateur', worked: true, transmit: true, keys: true, listenOnly: false, stationId: true, identity: true, addresses: ['N0CALL'], namesPrivate: false, trim: 'auto_only' },
    ]);
    // Turned off: still listed, worked false, and no send can key.
    c.radio.worked = new Set(['mars']);
    expect(servicesOf(c.handle({ cmd: 'services_list' }))[1]).toMatchObject({ service: 'amateur', worked: false, canTurnOn: true, keys: false });
    expect(servicesOf({ ok: false, error: 'unknown cmd services_list' })).toEqual([]);
  });

  it("an address the book holds takes its entry's service: shown, not asked, and sent as `service`; every form goes in it (core ee0b898)", async () => {
    const c = station('amateur');
    await screen.findByTestId('shown-service');
    type('f-to_station', 'PRAC-HAM');
    await waitFor(() => expect(screen.getByTestId('shown-service').textContent).toBe(sheetT('shown-service-label') + sheetT('compose-service-book', { name: 'Amateur' })));
    expect(screen.queryByTestId('f-service')).toBeNull();
    // Core ee0b898 (ROADMAP 2026-11-29 22:28Z): no table's format list gates a form, so the usual one
    // stays; the operator picks the plain one here.
    await waitFor(() => expect((screen.getByTestId('f-template') as HTMLSelectElement).value).toBe('GENADMIN_SIMPLE'));
    fireEvent.change(screen.getByTestId('f-template'), { target: { value: 'PLAIN' } });
    await waitFor(() => expect((screen.getByTestId('f-template') as HTMLSelectElement).value).toBe('PLAIN'));
    await screen.findByTestId('shown-to_station');
    type('f-subject', 'HELLO');
    type('f-text', 'PRACTICE TEXT');
    sendIt();
    await waitFor(() => expect(sends(c)).toHaveLength(1));
    expect(sends(c)[0]).toMatchObject({ template: 'PLAIN', service: 'amateur', to_station: 'PRAC-HAM', text: 'HELLO\nPRACTICE TEXT' });
  });

  it('a MARS address on a station that works both services: MARS, and the form stays', async () => {
    const c = station('both');
    await screen.findByTestId('shown-routing');
    type('f-to_station', 'PRAC-TWO');
    await waitFor(() => expect(screen.getByTestId('shown-service').textContent).toBe(sheetT('shown-service-label') + sheetT('compose-service-book', { name: 'MARS' })));
    type('f-subject', 'NET CHECK-IN');
    type('f-text', 'ALL WELL HERE');
    sendIt();
    await screen.findByTestId('confirm');
    expect(sends(c)).toHaveLength(1);
    expect(sends(c)[0]).toMatchObject({ template: 'GENADMIN_SIMPLE', service: 'mars', routing: 'PRAC-TWO' });
  });

  it('an address the book does not hold, with two services worked: the operator picks, and nothing is sent before the pick', async () => {
    const c = station('both');
    await screen.findByTestId('shown-routing');
    type('f-to_station', 'AAM492');
    type('f-subject', 'NET CHECK-IN');
    type('f-text', 'ALL WELL HERE');
    await waitFor(() => expect(screen.getByTestId('shown-service').textContent).toBe(sheetT('shown-service-label') + sheetT('compose-service-unknown', { why: sheetT('compose-not-held', { to: 'AAM492' }) })));
    const pick = (await screen.findByTestId('f-service')) as HTMLSelectElement;
    expect([...pick.options].map((o) => o.textContent)).toEqual(['pick the service', 'MARS', 'Amateur']);
    sendIt();
    await waitFor(() => expect(screen.getByTestId('help-line').textContent).toBe(sheetT('compose-say-pick-service', { why: sheetT('compose-not-held', { to: 'AAM492' }) })));
    expect(screen.queryByTestId('confirm')).toBeNull();
    expect(sends(c)).toEqual([]);
    fireEvent.change(pick, { target: { value: 'mars' } });
    expect(screen.getByTestId('shown-service').textContent).toBe(sheetT('shown-service-label') + sheetT('compose-service-picked', { name: 'MARS', why: sheetT('compose-not-held', { to: 'AAM492' }) }));
    sendIt();
    await screen.findByTestId('confirm');
    expect(sends(c)[0]).toMatchObject({ service: 'mars', routing: 'AAM492' });
  });

  it('Ctrl+Enter before the address book and the services list answer says they are still loading: no question, nothing sent, and never "can\'t be read"', async () => {
    const c = new StubCore();
    const t = new StubTransport(c, 0);
    t.muteReplies = true;
    t.muteCmds = ['book_list', 'services_list'];
    t.muteMs = 60_000;
    render(<App transport={t} initial={{ screen: 'MSG-COMPOSE' }} />);
    await screen.findByTestId('shown-routing');
    type('f-to_station', 'AAM492');
    type('f-subject', 'NET CHECK-IN');
    type('f-text', 'ALL WELL HERE');
    expect(screen.getByTestId('shown-service').textContent).toBe(sheetT('shown-service-label') + sheetT('compose-service-loading'));
    sendIt();
    await waitFor(() => expect(screen.getByTestId('help-line').textContent).toBe(sheetT('compose-say-lists-loading')));
    expect(screen.queryByTestId('confirm')).toBeNull();
    expect(sends(c)).toEqual([]);
  });

  it('a reply reads no service before the address book answers: its form never follows the answered message\'s service and back', async () => {
    // A reply to an amateur message whose address is a MARS station in the book. Before the fix the
    // draft's service was read while the book had not answered: the form went to PLAIN, then back
    // to the MARS form when the book came, and a send in between found "the form is still loading".
    const c = new StubCore();
    c.radio.worked = new Set(['mars', 'amateur']);
    const t = new StubTransport(c, 0);
    t.muteReplies = true;
    t.muteCmds = ['book_list'];
    t.muteMs = 60_000;
    render(<App transport={t} initial={{ screen: 'MSG-COMPOSE', draft: { to: 'PRAC-TWO', subject: 'RE', replyTo: 'HAM-1', service: 'amateur' } }} />);
    await screen.findByTestId('shown-routing');
    await waitFor(() => expect((screen.getByTestId('f-template') as HTMLSelectElement).options.length).toBeGreaterThan(1));
    await waitFor(() => expect(c.calls.some((x) => x.cmd === 'services_list')).toBe(true));
    await new Promise((r) => setTimeout(r, 50));
    expect(screen.getByTestId('shown-service').textContent).toBe(sheetT('shown-service-label') + sheetT('compose-service-loading'));
    expect((screen.getByTestId('f-template') as HTMLSelectElement).value).toBe('GENADMIN_SIMPLE');
    expect([...new Set(c.calls.filter((x) => x.cmd === 'compose_form').map((x) => x.template))]).toEqual(['GENADMIN_SIMPLE']);
  });

  it('a pick is for the address it was made for: another address in To is asked afresh', async () => {
    station('both');
    await screen.findByTestId('shown-routing');
    type('f-to_station', 'AAM492');
    fireEvent.change(await screen.findByTestId('f-service'), { target: { value: 'amateur' } });
    expect(screen.getByTestId('shown-service').textContent).toBe(sheetT('shown-service-label') + sheetT('compose-service-picked', { name: 'Amateur', why: sheetT('compose-not-held', { to: 'AAM492' }) }));
    type('f-to_station', 'AAM493');
    expect(screen.getByTestId('shown-service').textContent).toBe(sheetT('shown-service-label') + sheetT('compose-service-unknown', { why: sheetT('compose-not-held', { to: 'AAM493' }) }));
    expect((screen.getByTestId('f-service') as HTMLSelectElement).value).toBe('');
  });

  it('an address the book does not hold, with one service worked: that service, shown, with no pick asked', async () => {
    const c = station('mars');
    await screen.findByTestId('shown-routing');
    type('f-to_station', 'AAM492');
    await waitFor(() => expect(screen.getByTestId('shown-service').textContent).toBe(sheetT('shown-service-label') + sheetT('compose-service-only', { name: 'MARS', why: sheetT('compose-not-held', { to: 'AAM492' }) })));
    expect(screen.queryByTestId('f-service')).toBeNull();
    type('f-subject', 'NET CHECK-IN');
    type('f-text', 'ALL WELL HERE');
    sendIt();
    await screen.findByTestId('confirm');
    expect(sends(c)[0]).toMatchObject({ service: 'mars' });
  });

  it('addresses of two services are refused before any question: one send is one service', async () => {
    const c = station('both');
    await screen.findByTestId('shown-routing');
    type('f-to_station', 'PRAC-TWO PRAC-HAM');
    type('f-subject', 'S');
    type('f-text', 'T');
    await waitFor(() => expect(screen.getByTestId('shown-service').textContent).toMatch(/^Servicetwo services \(amateur, mars\)/));
    sendIt();
    await waitFor(() => expect(screen.getByTestId('help-line').textContent).toBe('not sent: To names stations of two services (amateur, mars): send each service its own message'));
    expect(screen.queryByTestId('confirm')).toBeNull();
    expect(sends(c)).toEqual([]);
  });
});

// Stage 3 (the core's docs/api.md, compose_templates and compose_form): COMPOSE picks the procedure
// from the template's list, less any the service's formats leave out; the template's usual one is
// where it starts, and a pick goes in compose_form, compose_check and compose_send as `procedure`.
describe('MSG-COMPOSE: the procedure', () => {
  const key = (k: string, extra: Partial<KeyboardEventInit> = {}) => fireEvent.keyDown(window, { key: k, ...extra });
  const type = (id: string, value: string) => fireEvent.change(screen.getByTestId(id), { target: { value } });
  const last = (c: StubCore, cmd: string) => c.calls.filter((x) => x.cmd === cmd).at(-1);
  const options = () => [...(screen.getByTestId('f-procedure') as HTMLSelectElement).options].map((o) => o.textContent);
  const procValue = () => (screen.getByTestId('f-procedure') as HTMLSelectElement).value;
  const free = templateChoices(new StubCore().handle({ cmd: 'compose_templates' })).find((t) => t.id === 'FREE_FORM')!;

  it("offeredProcedures: the template's list, less what the service's formats leave out; no list, its usual one", () => {
    expect(free).toMatchObject({ procedure: '16L_P2P_FULL', procedures: ['16L_P2P_FULL', 'ACP127_PLAINDRESS'] });
    expect(offeredProcedures(free, null)).toEqual(['16L_P2P_FULL', 'ACP127_PLAINDRESS']);
    expect(offeredProcedures(free, [])).toEqual(['16L_P2P_FULL', 'ACP127_PLAINDRESS']);
    expect(offeredProcedures(free, ['ACP127_PLAINDRESS', 'PLAIN'])).toEqual(['ACP127_PLAINDRESS']);
    expect(offeredProcedures({ ...free, procedures: undefined }, null)).toEqual(['16L_P2P_FULL']);
    expect(offeredProcedures(undefined, null)).toEqual([]);
  });

  it('Free form, by keys: Alt+T, Free form, Alt+R, ACP 127 plaindress; the form, the check and the send go in it', async () => {
    const c = setup();
    await screen.findByTestId('shown-routing');
    type('f-to_station', 'AAM492');
    type('f-subject', 'NET CHECK-IN');
    type('f-text', 'ALL WELL HERE');
    key('t', { altKey: true });
    expect(document.activeElement?.getAttribute('data-testid')).toBe('f-template');
    type('f-template', 'FREE_FORM');
    await waitFor(() => expect(last(c, 'compose_form')).toMatchObject({ template: 'FREE_FORM' }));
    await waitFor(() => expect(options()).toEqual(['16L station to station, full (16L_P2P_FULL), the usual one', 'ACP 127 plaindress (ACP127_PLAINDRESS)']));
    expect(procValue()).toBe('16L_P2P_FULL');
    key('r', { altKey: true });
    expect(document.activeElement?.getAttribute('data-testid')).toBe('f-procedure');
    type('f-procedure', 'ACP127_PLAINDRESS');
    expect(procValue()).toBe('ACP127_PLAINDRESS');
    await waitFor(() => expect(last(c, 'compose_form')).toMatchObject({ template: 'FREE_FORM', procedure: 'ACP127_PLAINDRESS' }));
    await waitFor(() => expect(last(c, 'compose_check')).toMatchObject({ template: 'FREE_FORM', procedure: 'ACP127_PLAINDRESS' }));
    expect((await screen.findByTestId('preview')).textContent).toContain('ZNR UUUUU');
    key('Enter', { ctrlKey: true });
    const q = await screen.findByTestId('confirm');
    expect(q.textContent).toContain('Procedure: ACP 127 plaindress (ACP127_PLAINDRESS)');
    expect(last(c, 'compose_send')).toMatchObject({ template: 'FREE_FORM', procedure: 'ACP127_PLAINDRESS', service: 'mars' });
    expect(c.handle({ ...last(c, 'compose_send')!, cmd: 'compose_check' })).toMatchObject({ ok: true, procedure: 'ACP127_PLAINDRESS' });
  });

  it("the default stays the template's usual one: no procedure is sent until one is picked, and a new template goes back to its own", async () => {
    const c = setup({ draft: { template: 'FREE_FORM' } });
    await screen.findByTestId('shown-routing');
    await waitFor(() => expect(options()).toHaveLength(2));
    expect(procValue()).toBe('16L_P2P_FULL');
    type('f-to_station', 'AAM492');
    type('f-text', 'ALL WELL HERE');
    fireEvent.blur(screen.getByTestId('f-text'));
    await waitFor(() => expect(last(c, 'compose_check')).toMatchObject({ template: 'FREE_FORM', text: 'ALL WELL HERE' }));
    expect(last(c, 'compose_check')).not.toHaveProperty('procedure');
    expect(c.calls.filter((x) => x.cmd === 'compose_form').every((x) => !('procedure' in x) || x.procedure === undefined)).toBe(true);
    type('f-procedure', 'ACP127_PLAINDRESS');
    await waitFor(() => expect(last(c, 'compose_form')).toMatchObject({ procedure: 'ACP127_PLAINDRESS' }));
    type('f-template', 'GENADMIN_SIMPLE');
    await waitFor(() => expect(last(c, 'compose_form')).toEqual({ cmd: 'compose_form', template: 'GENADMIN_SIMPLE' }));
    expect(options()).toEqual(['16L station to station, full (16L_P2P_FULL), the usual one']);
    // Picking the usual one again is no pick.
    type('f-template', 'FREE_FORM');
    await waitFor(() => expect(options()).toHaveLength(2));
    type('f-procedure', 'ACP127_PLAINDRESS');
    type('f-procedure', '16L_P2P_FULL');
    await waitFor(() => expect(last(c, 'compose_form')).toEqual({ cmd: 'compose_form', template: 'FREE_FORM' }));
  });

  it("only the procedures the service's formats allow; a pick the service leaves out goes back, and is never sent", async () => {
    const c = new StubCore();
    const base = c.services.bind(c);
    c.services = () => base().map((x) => (x.service === 'mars' ? { ...x, formats: ['16L_P2P_FULL'] } : x));
    setup({ draft: { template: 'FREE_FORM' } }, c);
    await screen.findByTestId('shown-routing');
    await waitFor(() => expect(options()).toHaveLength(2));
    // No service settled yet: the template's whole list, and the core's check is the guard.
    type('f-procedure', 'ACP127_PLAINDRESS');
    await waitFor(() => expect(last(c, 'compose_form')).toMatchObject({ procedure: 'ACP127_PLAINDRESS' }));
    type('f-to_station', 'PRAC-TWO');
    await waitFor(() => expect(screen.getByTestId('shown-service').textContent).toBe(sheetT('shown-service-label') + sheetT('compose-service-book', { name: 'MARS' })));
    await waitFor(() => expect(procValue()).toBe('16L_P2P_FULL'));
    expect(options()).toEqual(['16L station to station, full (16L_P2P_FULL), the usual one']);
    expect(screen.getByTestId('help-line').textContent).toBe('Procedure is now 16L station to station, full (16L_P2P_FULL): the MARS service does not take ACP 127 plaindress (ACP127_PLAINDRESS)');
    type('f-text', 'ALL WELL HERE');
    key('Enter', { ctrlKey: true });
    await screen.findByTestId('confirm');
    expect(c.calls.filter((x) => x.cmd === 'compose_send').map((x) => x.procedure)).toEqual([undefined]);
  });

  it('no procedure change while a question is open (N12)', async () => {
    setup({ draft: { template: 'FREE_FORM' } });
    await screen.findByTestId('shown-routing');
    type('f-to_station', 'AAM492');
    type('f-text', 'T');
    key('Enter', { ctrlKey: true });
    await screen.findByTestId('confirm');
    expect((screen.getByTestId('f-procedure') as HTMLSelectElement).disabled).toBe(true);
    type('f-procedure', 'ACP127_PLAINDRESS');
    expect(procValue()).toBe('16L_P2P_FULL');
  });

  it('the stub core refuses a procedure the template is not sent as, in the core\'s words', () => {
    const c = new StubCore();
    expect(c.handle({ cmd: 'compose_form', template: 'GENADMIN_SIMPLE', procedure: 'ACP127_PLAINDRESS' })).toMatchObject({ ok: false, error: "General admin message isn't sent as ACP 127 plaindress. Use one of: 16L_P2P_FULL." });
    expect(c.handle({ cmd: 'compose_form', template: 'FREE_FORM', procedure: 'NOPE' })).toMatchObject({ ok: false, error: 'There is no procedure called "NOPE".' });
    expect(c.handle({ cmd: 'compose_form', template: 'FREE_FORM', procedure: 'ACP127_PLAINDRESS' })).toMatchObject({ ok: true, procedure: 'ACP127_PLAINDRESS' });
  });
});

// Spec section 8's one exception: a required field To, Subject and Text don't fill, with an empty
// core default, is asked below Text by the core's label, hint and example (COMSPOT's area).
describe('MSG-COMPOSE: a required field with no default is asked', () => {
  const type = (id: string, value: string) => fireEvent.change(screen.getByTestId(id), { target: { value } });
  const sends = (c: StubCore) => c.calls.filter((x) => x.cmd === 'compose_send');
  const COMSPOT = new StubCore().comspotFields() as FormField[];

  it('askedFields: none on GENADMIN_SIMPLE, FREE_FORM or PLAIN; on COMSPOT the area alone', () => {
    const c = new StubCore();
    expect(askedFields(GENADMIN)).toEqual([]);
    expect(askedFields(FREE)).toEqual([]);
    expect(askedFields(c.plainFields() as FormField[])).toEqual([]);
    expect(askedFields(COMSPOT).map((f) => f.key)).toEqual(['area']);
    // A typed value goes in only for an asked field: a key the form doesn't list, or one not asked, is never taken.
    const req = buildRequest('COMSPOT', COMSPOT, VALS, undefined, {}, { area: 'PRACTICE AREA', country: 'XX', nope: 'X' });
    expect(req).toMatchObject({ area: 'PRACTICE AREA', country: 'US', remarks: 'NET CHECK-IN\nALL WELL HERE' });
    expect(req).not.toHaveProperty('nope');
  });

  it("COMSPOT asks its area below Text, by the core's label and hint; the send is refused until it is filled, then carries it", async () => {
    const c = setup({ draft: { template: 'COMSPOT' } });
    const area = (await screen.findByTestId('f-more-area')) as HTMLInputElement;
    const inputs = [...screen.getByTestId('screen-MSG-COMPOSE').querySelectorAll('input, textarea, select')].map((i) => i.getAttribute('data-testid'));
    expect(inputs).toEqual(['f-to_station', 'f-subject', 'f-text', 'f-more-area', 'f-template', 'f-procedure', 'f-prec']);
    expect(screen.getByLabelText('Area')).toBe(area);
    expect(area.value).toBe('');
    fireEvent.focus(area);
    expect(screen.getByTestId('help-line').textContent).toBe('Area: Where: your region or area. Example: PRACTICE AREA');
    // Every other field stays shown, filled in; the area is not in that table.
    expect(screen.queryByTestId('shown-area')).toBeNull();
    expect(screen.getByTestId('shown-country').textContent).toContain('US');
    type('f-to_station', 'AAM492');
    type('f-text', 'PRAC-A AT 1201Z');
    fireEvent.keyDown(screen.getByTestId('f-text'), { key: 'Enter', ctrlKey: true });
    await waitFor(() => expect(screen.getByTestId('help-line').textContent).toMatch(/^not sent: Area is empty\./));
    expect(document.activeElement).toBe(area);
    expect(screen.getByTestId('issue-more-area').textContent).toMatch(/^Area is empty\./);
    expect(sends(c)).toEqual([]);
    type('f-more-area', 'PRACTICE AREA');
    fireEvent.keyDown(screen.getByTestId('f-text'), { key: 'Enter', ctrlKey: true });
    await screen.findByTestId('confirm');
    expect(sends(c)).toHaveLength(1);
    expect(sends(c)[0]).toMatchObject({ template: 'COMSPOT', area: 'PRACTICE AREA', remarks: 'PRAC-A AT 1201Z', country: 'US' });
  });

  it('a form fetched again clears the last one\'s load error: a bad procedure blinds the form, a new template brings it back', async () => {
    setup({ draft: { template: 'GENADMIN_SIMPLE', procedure: 'ACP127_PLAINDRESS' } });
    expect((await screen.findByText(/The form can.t be read: General admin message isn't sent as ACP 127 plaindress/)).textContent).toBeTruthy();
    expect(screen.getByTestId('blind-note')).toBeTruthy();
    fireEvent.change(screen.getByTestId('f-template'), { target: { value: 'FREE_FORM' } });
    await screen.findByTestId('shown-routing');
    expect(screen.queryByText(/The form can.t be read/)).toBeNull();
    expect(screen.queryByTestId('blind-note')).toBeNull();
    expect((screen.getByTestId('f-text') as HTMLTextAreaElement).className).not.toMatch(/secret/);
  });
});
