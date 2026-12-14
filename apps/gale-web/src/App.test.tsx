// The frame and the protected confirm, rendered. jsdom's events (fireEvent, dispatchEvent)
// are all untrusted, exactly like a page script's: here they prove what a click and a
// synthetic y cannot do. The trusted path is proven by judgeKey's tests and by the
// Playwright walk, whose keyboard.press comes from the browser's input pipeline.

import { t as expectedSheetText } from './sheet';
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { openMore } from './screens/compose/test-more';
import { App } from './App';
import { StubCore, StubTransport } from './core/stub';
import { setProfile, t as sheetT } from './sheet';

afterEach(() => { cleanup(); setProfile(null); });

function setup(initialScreen = 'MAIN', row?: string) {
  const core = new StubCore();
  if (row) core.settings.op.op['screen-profile'] = row;
  const t = new StubTransport(core, 0);
  render(<App transport={t} initial={{ screen: initialScreen }} />);
  return { core, t };
}

const calls = (core: StubCore, cmd: string) => core.calls.filter((c) => c.cmd === cmd).length;

describe('the frame', () => {
  it('F11 enters radio silence, revokes grants and asks before leaving', async () => {
    const { core } = setup();
    core.standing.add('machine');
    await waitFor(() => expect(screen.getByTestId('station').textContent).toBe('AAM491'));
    fireEvent.keyDown(window, { key: 'F11' });
    await waitFor(() => expect(screen.getByTestId('st-emcon').textContent).toBe(sheetT('strip.emcon-on')));
    expect(core.standing.size).toBe(0);
    fireEvent.click(screen.getByTestId('fkey-F11'));
    expect((await screen.findByTestId('confirm')).textContent).toContain(sheetT('act.emcon.off.ask'));
    expect(core.calls.filter((c) => c.cmd === 'emcon').map((c) => c.on)).toEqual(['Y']);
    expect(screen.getByTestId('screen-id').textContent).toBe('MAIN');
  });

  it('shows the controller cap as full even when core automatic traffic has room', async () => {
    class FullControllerCore extends StubCore {
      override status() {
        return { ...super.status(),
          cap: { per_hour: 12, used: 2, room: 10, resets_at: 0 },
          keying: { key_cap: { per_hour: 6, used: 6, room: 0, resets_at: 3660 } } };
      }
    }
    render(<App transport={new StubTransport(new FullControllerCore(), 0)} />);
    await waitFor(() => expect(screen.getByTestId('st-cap').textContent)
      .toBe(sheetT('strip.cap-full', { text: sheetT('strip.cap', { label: sheetT('strip.cap-label-controller'), room: 0, per_hour: 6 }), at: '01:01Z' })));
    expect(screen.getByTestId('st-cap').className).toMatch(/failed/);
  });

  it('shows every band on the start screen, with the station from status', async () => {
    setup();
    for (const id of ['title-bar', 'rail', 'action-bar', 'help-line', 'status-strip', 'fkey-bar']) expect(screen.getByTestId(id)).toBeTruthy();
    await waitFor(() => expect(screen.getByTestId('station').textContent).toBe('AAM491'));
    expect(screen.getByTestId('clock').textContent).toMatch(/^\d\d:\d\d:\d\dZ$/);
    expect(screen.getByTestId('st-core').textContent).toBe(sheetT('strip.core-up'));
  });

  it('Operate rail and F-key bar hide Station entries until F8', () => {
    setup();
    expect(screen.queryByTestId('rail-BBS-SETUP')).toBeNull();
    expect(screen.queryByTestId('fkey-F9')).toBeNull();
    fireEvent.keyDown(window, { key: 'F8' });
    expect(screen.getByTestId('rail-BBS-SETUP')).toBeTruthy();
    expect(screen.getByTestId('fkey-F9')).toBeTruthy();
    expect(screen.getByTestId('layer').textContent).toBe(sheetT('layer.station'));
  });

  it('shows CORE DOWN, greys the screen and refuses a protected act while down', async () => {
    const { core, t } = setup('DEV-CONFIRM');
    await screen.findByTestId('screen-DEV-CONFIRM');
    act(() => t.setDown(true));
    expect(screen.getByTestId('st-core').textContent).toBe(sheetT('strip.core-down'));
    fireEvent.keyDown(window, { key: 'X' });
    expect(screen.queryByTestId('confirm')).toBeNull();
    expect(screen.getByTestId('help-line').textContent).toMatch(/core is down/);
    expect(calls(core, 'mark_all')).toBe(0);
  });

  it('shows the CORE DOWN band above the title while the core is down, and drops it when it is back', async () => {
    const { t } = setup();
    await waitFor(() => expect(screen.getByTestId('station').textContent).toBe('AAM491'));
    expect(screen.queryByTestId('coredown-band')).toBeNull();
    expect(screen.getByTestId('screen-MAIN').className).not.toMatch(/stale/);
    act(() => t.setDown(true));
    const band = screen.getByTestId('coredown-band');
    expect(band.textContent).toBe(sheetT('band.core-down'));
    expect(band.getAttribute('role')).toBe('alert');
    expect(band.querySelector('button')).toBeNull(); // nothing on it closes it
    expect(screen.getByTestId('frame').firstElementChild).toBe(band); // above the title bar
    expect(screen.getByTestId('screen-MAIN').className).toMatch(/stale/);
    expect(screen.getByTestId('st-core').textContent).toBe(sheetT('strip.core-down')); // the counter stays
    fireEvent.keyDown(window, { key: 'Escape' });
    expect(screen.getByTestId('coredown-band')).toBeTruthy();
    act(() => t.setDown(false));
    expect(screen.queryByTestId('coredown-band')).toBeNull();
    expect(screen.getByTestId('screen-MAIN').className).not.toMatch(/stale/);
    expect(screen.getByTestId('st-core').textContent).toBe(sheetT('strip.core-up'));
  });
});

describe('the protected confirm', () => {
  async function openMarkAll(row?: string) {
    const s = setup('DEV-CONFIRM', row);
    await screen.findByTestId('screen-DEV-CONFIRM');
    fireEvent.keyDown(window, { key: 'X' });
    await screen.findByTestId('confirm');
    return s;
  }

  it('replaces the action bar and help line in place', async () => {
    await openMarkAll();
    expect(screen.queryByTestId('action-bar')).toBeNull();
    expect(screen.queryByTestId('help-line')).toBeNull();
    expect(screen.getByTestId('status-strip')).toBeTruthy();
    expect(screen.getByTestId('fkey-bar')).toBeTruthy();
  });

  it('a click on Yes does not confirm: it flashes press y', async () => {
    const { core } = await openMarkAll();
    fireEvent.mouseDown(screen.getByTestId('confirm-yes'));
    fireEvent.click(screen.getByTestId('confirm-yes'));
    expect(screen.getByTestId('confirm')).toBeTruthy();
    expect(screen.getByTestId('confirm-flash').textContent).toMatch(/press y on the keyboard/);
    expect(calls(core, 'mark_all')).toBe(0);
  });

  it('a synthetic y (isTrusted false) does not confirm, however long after it opened', async () => {
    const { core } = await openMarkAll();
    await new Promise((r) => setTimeout(r, 400));
    const panel = screen.getByTestId('confirm');
    const ev = new KeyboardEvent('keydown', { key: 'y', bubbles: true });
    expect(ev.isTrusted).toBe(false);
    panel.dispatchEvent(ev);
    fireEvent.keyDown(panel, { key: 'y' });
    fireEvent.keyDown(window, { key: 'y' });
    expect(screen.getByTestId('confirm')).toBeTruthy();
    expect(calls(core, 'mark_all')).toBe(0);
  });

  it('Enter answers No and does nothing; a click on No answers No', async () => {
    const { core } = await openMarkAll();
    fireEvent.keyDown(screen.getByTestId('confirm'), { key: 'Enter' });
    expect(screen.queryByTestId('confirm')).toBeNull();
    expect(screen.getByTestId('help-line').textContent).toMatch(/nothing was done/);
    fireEvent.keyDown(window, { key: 'X' });
    fireEvent.mouseDown(await screen.findByTestId('confirm-no'));
    expect(screen.queryByTestId('confirm')).toBeNull();
    expect(calls(core, 'mark_all')).toBe(0);
  });

  it('a traffic act is refused before the question on a route that is not pinned', async () => {
    const { core } = setup('DEV-CONFIRM');
    await screen.findByTestId('screen-DEV-CONFIRM');
    core.modem = 'STANAG 5066 node';
    fireEvent.keyDown(window, { key: 'T' });
    await waitFor(() => expect(screen.getByTestId('help-line').textContent).toContain(sheetT('gate.route-not-wav', { route: 'STANAG 5066 node' })));
    expect(screen.queryByTestId('confirm')).toBeNull();
    expect(calls(core, 'retransmit')).toBe(0);
  });

  it('a traffic act is refused before the question in training', async () => {
    // #12: the box is in training from its first reply. The frame learns training from a reply, and
    // flipping it mid-test made the test wait for the next 1 s status poll, which the findBy
    // timeout (1 s) lost to under load. Starting in training waits for the first read only.
    const core = new StubCore();
    core.training = true;
    render(<App transport={new StubTransport(core, 0)} initial={{ screen: 'DEV-CONFIRM' }} />);
    await screen.findByTestId('screen-DEV-CONFIRM');
    await screen.findByTestId('training');
    fireEvent.keyDown(window, { key: 'T' });
    await waitFor(() => expect(screen.getByTestId('help-line').textContent).toContain(sheetT('gate.training-refused')));
    expect(screen.queryByTestId('confirm')).toBeNull();
    expect(calls(core, 'retransmit')).toBe(0);
  });
});

describe('the compose shell (spec section 8)', () => {
  it('asks only To, Subject and Text (and a required field with no core default, which GENADMIN_SIMPLE has none of); shows the rest, filled in', async () => {
    setup('MSG-COMPOSE');
    await screen.findByTestId('shown-prec');
    const inputs = screen.getByTestId('screen-MSG-COMPOSE').querySelectorAll('input, textarea, select');
    // Typed: To, Subject and Text only; the one exception, a required field those three don't fill
    // and the core gives an empty default for (askedFields, COMSPOT's area), is not in this form. Picked (B, gale-term parity; the procedure, stage 3): the
    // template, the procedure and the precedence, below Text, so the send walk's Tabs are unchanged.
    expect([...inputs].map((i) => i.getAttribute('data-testid'))).toEqual(['f-to_station', 'f-subject', 'f-text', 'f-template', 'f-procedure', 'f-prec']);
    expect([...screen.getByTestId('screen-MSG-COMPOSE').querySelectorAll('input, textarea')].map((i) => i.getAttribute('data-testid'))).toEqual(['f-to_station', 'f-subject', 'f-text']);
    expect(screen.getByTestId('shown-prec').textContent).toMatch(/Routine \(PRECEDENCE R\)/);
    expect(screen.getByTestId('shown-class').textContent).toMatch(/Unclassified \(UNCLAS\)/);
    // The real form has no DTG field: the core stamps it when it is sent.
    expect(screen.getByTestId('shown-dtg').textContent).toContain(expectedSheetText('shown-dtg-value'));
    for (const k of ['serial', 'from']) expect(screen.getByTestId(`shown-${k}`)).toBeTruthy();
    // The new profile folds the rows the standards do not set (E15); classic draws them all.
    if (screen.queryByTestId('shown-more')) for (const k of ['route', 'service', 'key', 'info']) expect(screen.queryByTestId(`shown-${k}`)).toBeNull();
    await openMore();
    for (const k of ['route', 'service', 'key']) expect(screen.getByTestId(`shown-${k}`)).toBeTruthy();
    expect(document.activeElement?.getAttribute('data-testid')).toBe('f-to_station');
  });

  it('an incomplete message gets one plain line and its field, never the question', async () => {
    const { core } = setup('MSG-COMPOSE');
    await screen.findByTestId('shown-prec');
    fireEvent.keyDown(screen.getByTestId('f-to_station'), { key: 'Enter', ctrlKey: true });
    await waitFor(() => expect(screen.getByTestId('help-line').textContent).toContain(sheetT('compose-to-label') + ' is empty'));
    expect(screen.queryByTestId('confirm')).toBeNull();
    expect(calls(core, 'compose_send')).toBe(0);
  });
});

describe('under an open question (N6, N7, M14)', () => {
  async function openMarkAll(row?: string) {
    const s = setup('DEV-CONFIRM', row);
    await screen.findByTestId('screen-DEV-CONFIRM');
    fireEvent.keyDown(window, { key: 'X' });
    await screen.findByTestId('confirm');
    return s;
  }

  it('the rail, counters, F-keys and right click change nothing', async () => {
    // classic draws the rail on every screen; the new profile only on MAIN, where no question is open to ask this of.
    setProfile('classic');
    await openMarkAll('classic:en');
    fireEvent.click(screen.getByTestId('rail-MSG-INBOX'));
    fireEvent.click(screen.getByTestId('st-failed'));
    fireEvent.click(screen.getByTestId('fkey-F3'));
    expect(screen.getByTestId('screen-id').textContent).toBe('DEV-CONFIRM');
    expect(screen.getByTestId('rail').getAttribute('data-inert')).toBe('true');
    expect(screen.getByTestId('confirm')).toBeTruthy();
    fireEvent.contextMenu(document.body);
    expect(screen.queryByTestId('confirm')).toBeNull();
    expect(screen.getByTestId('screen-id').textContent).toBe('DEV-CONFIRM');
  });

  it('keys that reach the window with focus off the panel do nothing but Esc, and focus goes back', async () => {
    await openMarkAll();
    for (const key of ['q', 'm', 'F10', 'F8', '?', 'X']) fireEvent.keyDown(document.body, { key });
    expect(screen.getByTestId('screen-id').textContent).toBe('DEV-CONFIRM');
    expect(screen.getByTestId('layer').textContent).toBe('Operate');
    expect(document.activeElement).toBe(screen.getByTestId('confirm'));
    fireEvent.keyDown(document.body, { key: 'Escape' });
    expect(screen.queryByTestId('confirm')).toBeNull();
  });

  it('the text-size keys work under a question', async () => {
    await openMarkAll();
    fireEvent.keyDown(screen.getByTestId('confirm'), { key: '=', ctrlKey: true });
    expect(document.documentElement.style.getPropertyValue('--scale')).toBe('1.1');
    fireEvent.keyDown(screen.getByTestId('confirm'), { key: '0', ctrlKey: true });
    expect(document.documentElement.style.getPropertyValue('--scale')).toBe('1');
    expect(screen.getByTestId('confirm')).toBeTruthy();
  });
});

describe('B2: Station keys act only in the Station layer', () => {
  it("a Station screen's own keys do nothing in Operate", async () => {
    setup('BBS-SETUP'); // reachable only by a fault: the guard must hold anyway
    await screen.findByTestId('screen-BBS-SETUP');
    // W3: the real BBS-SETUP; its own keys (P opens the purge box, Esc goes back) do nothing here.
    await screen.findByTestId('action-P');
    fireEvent.keyDown(window, { key: 'P' });
    fireEvent.click(screen.getByTestId('action-P'));
    fireEvent.keyDown(window, { key: 'Escape' });
    expect(screen.queryByTestId('panel-purge')).toBeNull();
    expect(screen.getByTestId('screen-id').textContent).toBe('BBS-SETUP');
  });

  it('F8, b, F8 lands on MAIN in Operate, and Esc stays there', async () => {
    setup();
    fireEvent.keyDown(window, { key: 'F8' });
    fireEvent.keyDown(window, { key: 'b' });
    expect(screen.getByTestId('screen-id').textContent).toBe('BBS-SETUP');
    fireEvent.keyDown(window, { key: 'F8' });
    expect(screen.getByTestId('screen-id').textContent).toBe('MAIN');
    expect(screen.getByTestId('layer').textContent).toBe('Operate');
    fireEvent.keyDown(window, { key: 'Escape' });
    expect(screen.getByTestId('screen-id').textContent).toBe('MAIN');
  });
});

describe('N8: compose never draws a secret', () => {
  it('a secret default is shown as "set, not shown"', async () => {
    const core = new StubCore();
    const base = core.formFields.bind(core);
    core.formFields = () => [
      ...base(),
      { key: 'net_word', label: 'Net word', kind: 'text', required: false, default: 'XYZZY-ONE', hint: '', check: 'passphrase' },
      { key: 'net_flag', label: 'Net flag', kind: 'text', required: false, default: 'XYZZY-TWO', hint: '', secret: true },
    ] as ReturnType<StubCore['formFields']>;
    render(<App transport={new StubTransport(core, 0)} initial={{ screen: 'MSG-COMPOSE' }} />);
    await openMore();
    await screen.findByTestId('shown-net_word');
    expect(screen.getByTestId('shown-net_word').textContent).toContain(sheetT('shown-secret'));
    expect(screen.getByTestId('shown-net_flag').textContent).toContain(sheetT('shown-secret'));
    expect(document.body.textContent).not.toContain('XYZZY');
  });

  it('an unreadable template hides every typed field', async () => {
    const core = new StubCore();
    const handle = core.handle.bind(core);
    core.handle = (req) => (req.cmd === 'compose_form' ? { ok: false, error: 'template unreadable' } : handle(req));
    render(<App transport={new StubTransport(core, 0)} initial={{ screen: 'MSG-COMPOSE' }} />);
    await screen.findByTestId('blind-note');
    for (const id of ['f-to_station', 'f-subject', 'f-text']) expect(screen.getByTestId(id).className).toMatch(/secret/);
  });

  it('an ordinary template hides nothing', async () => {
    setup('MSG-COMPOSE');
    await screen.findByTestId('shown-prec');
    expect(screen.queryByTestId('blind-note')).toBeNull();
    for (const id of ['f-to_station', 'f-subject', 'f-text']) expect(screen.getByTestId(id).className).not.toMatch(/secret/);
  });
});

describe('N10: a fresh box shows first start only', () => {
  it('setup mode shows first-run, and no key leaves it until the call is set', async () => {
    const core = new StubCore();
    core.setupNeeded = true;
    const t = new StubTransport(core, 0);
    render(<App transport={t} />);
    await screen.findByTestId('screen-first-run');
    for (const key of ['c', 'm', 'F2', 'F8', 'F10', 'Escape']) fireEvent.keyDown(window, { key });
    expect(screen.getByTestId('screen-id').textContent).toBe('first-run');
    expect(screen.queryByTestId('rail-MSG-COMPOSE')).toBeNull();
    // W4: the guide opens from first start, and nothing else does: Esc comes back.
    fireEvent.keyDown(window, { key: 'F1' });
    expect(screen.getByTestId('screen-id').textContent).toBe('guide');
    for (const key of ['c', 'F2', 'F8', 'F10']) fireEvent.keyDown(window, { key });
    expect(screen.getByTestId('screen-id').textContent).toBe('guide');
    fireEvent.keyDown(window, { key: 'Escape' });
    expect(screen.getByTestId('screen-id').textContent).toBe('first-run');
    core.handle({ cmd: 'setup_station', call: 'AAM496' });
    await screen.findByTestId('screen-MAIN', {}, { timeout: 2500 });
    await waitFor(() => expect(screen.getByTestId('station').textContent).toBe('AAM496'));
  });
});

describe('B1 residue in the App (Q5, Q6) and S2', () => {
  async function composeAndSend(latencyMs: number) {
    const core = new StubCore();
    const t = new StubTransport(core, 0);
    render(<App transport={t} initial={{ screen: 'MSG-COMPOSE' }} />);
    await screen.findByTestId('shown-prec');
    fireEvent.change(screen.getByTestId('f-to_station'), { target: { value: 'AAM492' } });
    fireEvent.change(screen.getByTestId('f-subject'), { target: { value: 'NET CHECK-IN' } });
    fireEvent.change(screen.getByTestId('f-text'), { target: { value: 'ALL WELL HERE' } });
    // To gives the message its service, and COMPOSE fetches that service's form and checks the
    // typed message against it: settled first, so every check after this is the question's own.
    await waitFor(() => expect(core.calls.filter((x) => x.cmd === 'compose_form').at(-1)).toHaveProperty('service'));
    await waitFor(() => expect(calls(core, 'compose_check')).toBe(1));
    const checks = calls(core, 'compose_check');
    t.latencyMs = latencyMs;
    fireEvent.keyDown(screen.getByTestId('f-text'), { key: 'Enter', ctrlKey: true });
    return { core, t, checks };
  }

  it('Q5: Ctrl+Enter, Esc Esc, y (leave the typed message, walk defect 19) to MAIN, F8: the send question never opens', async () => {
    const { core } = await composeAndSend(150);
    fireEvent.keyDown(screen.getByTestId('f-text'), { key: 'Escape' });
    fireEvent.keyDown(window, { key: 'Escape' });
    fireEvent.keyDown(window, { key: 'y' });
    expect(screen.getByTestId('screen-id').textContent).toBe('MAIN');
    fireEvent.keyDown(window, { key: 'F8' });
    await waitFor(() => expect(screen.getByTestId('help-line').textContent).toMatch(/question dropped/), { timeout: 2000 });
    expect(screen.queryByTestId('confirm')).toBeNull();
    expect(calls(core, 'compose_send')).toBe(0);
  });

  it('Q6: leave Compose and open it again during the check: dropped', async () => {
    const { core } = await composeAndSend(150);
    fireEvent.keyDown(screen.getByTestId('f-text'), { key: 'Escape' });
    fireEvent.keyDown(window, { key: 'Escape' });
    fireEvent.keyDown(window, { key: 'F2' });
    expect(screen.getByTestId('screen-id').textContent).toBe('MSG-COMPOSE');
    await waitFor(() => expect(calls(core, 'status')).toBeGreaterThan(0));
    await new Promise((r) => setTimeout(r, 500));
    expect(screen.queryByTestId('confirm')).toBeNull();
    expect(calls(core, 'compose_send')).toBe(0);
  });

  it('a second Ctrl+Enter during the check is refused, not a second question', async () => {
    const { core, checks } = await composeAndSend(100);
    fireEvent.keyDown(screen.getByTestId('f-text'), { key: 'Enter', ctrlKey: true });
    expect(screen.getByTestId('help-line').textContent).toContain(expectedSheetText('confirm.one-at-a-time'));
    await screen.findByTestId('confirm', {}, { timeout: 2000 });
    expect(calls(core, 'compose_check')).toBe(checks + 1);
  });

  it('S2: setup mode turning on closes an open question', async () => {
    const { core } = await composeAndSend(0);
    await screen.findByTestId('confirm');
    core.setupNeeded = true;
    await screen.findByTestId('screen-first-run', {}, { timeout: 2500 });
    expect(screen.queryByTestId('confirm')).toBeNull();
    // Written before the question (gale-key); the question closing keys nothing.
    expect(calls(core, 'key_confirm')).toBe(0);
  });
});

describe('W1 real-core findings in the frame', () => {
  it('a link that comes up between the first render and the subscription is not lost', async () => {
    const inner = new StubTransport(new StubCore(), 0);
    let reads = 0;
    // The first read (the reducer's start state) says connecting; the socket then opens before
    // the App subscribes, so no event reaches it: the App must read the state again.
    const t = Object.create(inner, {
      state: { get: () => (reads++ === 0 ? 'connecting' : 'up') },
      onState: { value: () => () => undefined },
    }) as StubTransport;
    render(<App transport={t} />);
    await waitFor(() => expect(screen.getByTestId('st-core').textContent).toBe(sheetT('strip.core-up')));
  });
});

describe('review N7: a new showing of a screen is a fresh screen (Screen key={state.inst})', () => {
  it('F8 on MSG-INBOX (same id, new showing) mounts it again: it reads its list again and its panel state is new', async () => {
    const core = new StubCore();
    render(<App transport={new StubTransport(core, 0)} initial={{ screen: 'MSG-INBOX' }} />);
    await screen.findByTestId('inbox-row-0');
    await waitFor(() => expect(screen.getByTestId('station').textContent).toBe('AAM491'));
    await new Promise((r) => setTimeout(r, 50));
    const before = calls(core, 'list');
    const marker = screen.getByTestId('screen-MSG-INBOX');
    fireEvent.keyDown(window, { key: 'F8' });
    expect(screen.getByTestId('screen-id').textContent).toBe('MSG-INBOX');
    await waitFor(() => expect(calls(core, 'list')).toBe(before + 1));
    expect(screen.getByTestId('screen-MSG-INBOX')).not.toBe(marker); // a new element: mounted again
  });
});
