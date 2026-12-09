// BBS-SETUP, BBS-GUARD and BBS-ROUTES (W3) rendered against the stub core, by keys and mouse.
// Station screens (spec section 8). jsdom events are untrusted, so a question opens here and is
// never answered: the yes is proven in acts.test.ts and the Playwright walk.
import { screenDef } from '../../screens';
import { t as expectedSheetText } from '../../sheet';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { t } from '../../sheet';
import { afterEach, describe, expect, it } from 'vitest';
import { App } from '../../App';
import { StubCore, StubTransport } from '../../core/stub';
import { CHANGING } from '../../core/calls';
import type { FrameState } from '../../state/frame';
import { forgetRemembered } from '../msg/MsgList';
import { t as sheetT } from '../../sheet';

afterEach(() => {
  cleanup();
  forgetRemembered();
});

function setup(initial: Partial<FrameState> = {}, core = new StubCore()) {
  const t = new StubTransport(core, 0);
  render(<App transport={t} initial={{ screen: 'MAIN', ...initial }} />);
  return { core, t };
}
/**
 * Change-making calls the core saw; a dry run of purge or route_rerun is a read (calls.ts
 * READ_WHEN_TRUE). gale-key's prepare and cancel come before and after every traffic question by
 * design and key nothing (calls.ts KEY_CHANGES); key_confirm, which keys, is counted.
 */
const changes = (core: StubCore) => core.calls.filter((c) => (CHANGING as readonly string[]).includes(c.cmd) &&
  c.cmd !== 'key_prepare' && c.cmd !== 'key_cancel' && c.cmd !== 'standing_prepare' &&
  !((c.cmd === 'purge' || c.cmd === 'route_rerun') && ['Y', 'true'].includes(String(c.dry_run))));
const key = (k: string, extra: Partial<KeyboardEventInit> = {}) => fireEvent.keyDown(window, { key: k, ...extra });
const help = () => screen.getByTestId('help-line').textContent;
const confirmText = () => screen.getByTestId('confirm').textContent ?? '';

describe('in the Station layer (spec section 8)', () => {
  it.each([['b', undefined, 'BBS-SETUP'], ['g', undefined, 'BBS-GUARD'], ['u', 'F9', 'BBS-ROUTES']])('%s / %s: %s only after F8', (letter, fkey, id) => {
    setup();
    key(letter!);
    expect(screen.getByTestId('screen-id').textContent).toBe('MAIN');
    expect(help()).toBe(sheetT('note.station-only', { what: screenDef(id).label }));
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
  it('the rail opens each in the Station layer', () => {
    setup({ layer: 'station' });
    for (const id of ['BBS-SETUP', 'BBS-GUARD', 'BBS-ROUTES']) {
      fireEvent.click(screen.getByTestId(`rail-${id}`));
      expect(screen.getByTestId('screen-id').textContent).toBe(id);
      // The rail is on MAIN only: the bar's q Start goes back to it.
      fireEvent.click(screen.getByTestId('action-q'));
    }
  });
});

describe('BBS-SETUP', () => {
  const open = (core = new StubCore()) => setup({ layer: 'station', screen: 'BBS-SETUP' }, core);

  it('shows the settings, nothing picked; Enter wants a field', async () => {
    const { core } = open();
    await screen.findByTestId('bbs-fields');
    expect(screen.getByTestId('bbs-val-machine_mode').textContent).toBe(sheetT('bbs-value.off'));
    expect(screen.getByTestId('bbs-val-machine_call').getAttribute('data-text-id')).toBe('bbs-field.machine_call.value');
    expect(screen.getByTestId('bbs-val-machine_call').textContent).toBe(sheetT('bbs-field.machine_call.value', { value: 'AAM491-CM' }));
    expect(screen.getByTestId('bbs-val-accept').textContent).toBe(sheetT('bbs-field.accept.calls'));
    expect(screen.getByTestId('bbs-auto').textContent).toMatch(/Automatic sends: machine mode is off/);
    key('Enter');
    expect(help()).toBe(sheetT('bbs-setup.pick-field'));
    expect(changes(core)).toEqual([]);
  });

  it('Enter changes on the screen only, marks it *; s asks for exactly the changed fields', async () => {
    const { core } = open();
    await screen.findByTestId('bbs-fields');
    key('ArrowDown'); // machine mode
    key('ArrowDown'); // machine call (fixed)
    key('Enter');
    expect(help()).toContain(sheetT('bbs-setup.fixed', { label: sheetT('bbs-field.machine_call') }));
    key('ArrowDown'); // accept
    key('Enter');
    expect(screen.getByTestId('bbs-val-accept').textContent).toBe(sheetT('bbs-field.accept.calls_ris'));
    expect(screen.getByTestId('bbs-row-accept').textContent).toContain('*');
    expect(screen.getByTestId('bbs-changed').textContent).toBe(sheetT('bbs-changed', { count: 1 }));
    expect(changes(core)).toEqual([]);
    key('s');
    await waitFor(() => expect(confirmText()).toContain(sheetT('bbs-acts.save-head')));
    expect(confirmText()).toContain(sheetT('bbs-acts.change-line', {
      label: sheetT('bbs-field.accept'), value: sheetT('bbs-field.accept.calls_ris'),
    }));
    expect(confirmText()).not.toMatch(/Machine mode ON/);
    fireEvent.mouseDown(screen.getByTestId('confirm-yes'));
    expect(changes(core)).toEqual([]);
  });

  it('a number opens a box in place; a bad one is refused there', async () => {
    open();
    await screen.findByTestId('bbs-fields');
    fireEvent.click(screen.getByTestId('bbs-row-purge_days'));
    key('Enter');
    const box = await screen.findByTestId('f-bbs-value');
    expect((box as HTMLInputElement).value).toBe('30');
    fireEvent.change(box, { target: { value: 'x' } });
    fireEvent.keyDown(box, { key: 'Enter' });
    expect(help()).toContain(sheetT('bbs-parse.digits', { label: sheetT('bbs-field.purge_days') }));
    fireEvent.change(box, { target: { value: '45' } });
    fireEvent.keyDown(box, { key: 'Enter' });
    expect(screen.queryByTestId('panel-bbs-edit')).toBeNull();
    expect(screen.getByTestId('bbs-val-purge_days').textContent).toBe('45');
  });

  it('machine mode ON shows what it means, and s asks the protected question with the route', async () => {
    const { core } = open();
    await screen.findByTestId('bbs-fields');
    fireEvent.doubleClick(screen.getByTestId('bbs-row-machine_mode'));
    expect(screen.getByTestId('bbs-val-machine_mode').textContent).toBe(sheetT('bbs-value.on'));
    expect(screen.getByTestId('bbs-machine-on').textContent).toBe(sheetT('bbs-machine-on'));
    key('s');
    await waitFor(() => expect(confirmText()).toContain(sheetT('bbs-acts.mm-title')));
    expect(confirmText()).toContain(sheetT('bbs-acts.mm-route', { modem: 'greybeard-ale 110a 600S via gale-tx' }));
    expect(confirmText()).toContain(sheetT('bbs-acts.mm-question'));
    fireEvent.keyDown(screen.getByTestId('confirm'), { key: 'y' }); // untrusted
    fireEvent.click(screen.getByTestId('confirm-yes'));
    expect(changes(core)).toEqual([]);
  });

  it('Enter on Machine mode while it is ON turns it OFF at once, with no question', async () => {
    const core = new StubCore();
    core.bbs.machine_mode = true;
    open(core);
    await waitFor(() => expect(screen.getByTestId('bbs-val-machine_mode').textContent).toBe(sheetT('bbs-value.on')));
    fireEvent.click(screen.getByTestId('bbs-row-machine_mode'));
    key('Enter');
    await waitFor(() => expect(help()).toContain(sheetT('bbs-direct.machine-off', { practice: '' })));
    await waitFor(() => expect(screen.getByTestId('bbs-val-machine_mode').textContent).toBe(sheetT('bbs-value.off')));
    expect(screen.queryByTestId('confirm')).toBeNull();
    expect(screen.queryByTestId('bbs-changed')).toBeNull();
    expect(core.calls.filter((c) => c.cmd === 'bbs_set').map(({ cmd: _c, ...f }) => f)).toEqual([{ machine_mode: 'N' }]);
  });

  it('machine mode ON in training: refused, nothing asked', async () => {
    const core = new StubCore();
    core.training = true;
    open(core);
    await screen.findByTestId('bbs-fields');
    fireEvent.doubleClick(screen.getByTestId('bbs-row-machine_mode'));
    key('s');
    await waitFor(() => expect(help()?.startsWith(`${sheetT('bbs-acts.mm-refused')}: ${sheetT('gate.training-refused').split(':')[0]}`)).toBe(true));
    expect(screen.queryByTestId('confirm')).toBeNull();
  });

  it('g drops what was changed here', async () => {
    open();
    await screen.findByTestId('bbs-fields');
    fireEvent.doubleClick(screen.getByTestId('bbs-row-zee_multi'));
    expect(screen.getByTestId('bbs-val-zee_multi').textContent).toBe(t('bbs-value.yes'));
    key('g');
    await waitFor(() => expect(screen.getByTestId('bbs-val-zee_multi').textContent).toBe(t('bbs-value.no')));
    expect(screen.queryByTestId('bbs-changed')).toBeNull();
  });

  it('bbs_get failing: nothing shown to change, and s saves nothing', async () => {
    const core = new StubCore();
    const t = new StubTransport(core, 0);
    t.muteReplies = true;
    t.muteCmds = ['bbs_get'];
    t.muteMs = 5;
    render(<App transport={t} initial={{ screen: 'BBS-SETUP', layer: 'station' }} />);
    await screen.findByTestId('bbs-error');
    expect(screen.queryByTestId('bbs-fields')).toBeNull();
    key('s');
    expect(help()).toContain(expectedSheetText('bbs-setup.not-saved'));
  });

  it('P opens the days box; Enter reads the dry run and asks', async () => {
    const core = new StubCore();
    core.inbox[1].processed = true;
    open(core);
    await screen.findByTestId('bbs-fields');
    key('P');
    const box = await screen.findByTestId('f-purge-days');
    expect((box as HTMLInputElement).value).toBe('30');
    fireEvent.keyDown(box, { key: 'Enter' });
    await waitFor(() => expect(confirmText()).toContain(sheetT('bbs-acts.purge-delete', { count: 1, days: 30, in: 1, out: 0 })));
    expect(core.calls.filter((c) => c.cmd === 'purge').map((c) => c.dry_run)).toEqual(['Y']);
    expect(changes(core)).toEqual([]);
  });
});

describe('BBS-GUARD', () => {
  const open = (core = new StubCore()) => setup({ layer: 'station', screen: 'BBS-GUARD' }, core);

  it('two panes; Tab moves; a, Enter and Del ask; nothing changes before the yes', async () => {
    const core = new StubCore();
    core.aliases = [{ ri: 'AAM49X', members: ['AAM493', 'AAM494'] }];
    open(core);
    await screen.findByTestId('guard-row-0');
    expect(screen.getByTestId('guard-row-0').getAttribute('data-id')).toBe('AAM491');
    expect(screen.getByTestId('alias-row-0').textContent).toMatch(/AAM49XAAM493, AAM494/);
    key('Delete');
    expect(help()).toBe(sheetT('bbs-guard.pick-one'));
    key('a');
    const box = await screen.findByTestId('f-guard');
    fireEvent.change(box, { target: { value: 'aam493' } });
    fireEvent.keyDown(box, { key: 'Enter' });
    await waitFor(() => expect(confirmText()).toContain(sheetT('bbs-acts.guard-becomes', { list: 'AAM491, AAM493' })));
    fireEvent.keyDown(screen.getByTestId('confirm'), { key: 'n' });
    key('Tab');
    expect(screen.getByTestId('alias-pane').getAttribute('data-active')).toBe('true');
    key('ArrowDown');
    key('Delete');
    await waitFor(() => expect(confirmText()).toContain(sheetT('bbs-acts.aliasdel-line', { ri: 'AAM49X' })));
    fireEvent.keyDown(screen.getByTestId('confirm'), { key: 'n' });
    key('Enter');
    const mem = await screen.findByTestId('f-alias-members');
    expect((mem as HTMLInputElement).value).toBe('AAM493;AAM494');
    fireEvent.change(mem, { target: { value: 'AAM493;AAM495' } });
    fireEvent.keyDown(mem, { key: 'Enter' });
    await waitFor(() => expect(confirmText()).toContain(sheetT('bbs-acts.alias-stands', { ri: 'AAM49X', members: 'AAM493, AAM495' })));
    expect(changes(core)).toEqual([]);
  });

  it('a -CM call is refused before any question', async () => {
    open();
    await screen.findByTestId('guard-row-0');
    key('a');
    const box = await screen.findByTestId('f-guard');
    fireEvent.change(box, { target: { value: 'AAM491-CM' } });
    fireEvent.keyDown(box, { key: 'Enter' });
    expect(help()).toMatch(/without -CM/);
    expect(screen.queryByTestId('confirm')).toBeNull();
  });

  it('by mouse: a click selects in its pane, a double click edits', async () => {
    open();
    await screen.findByTestId('guard-row-0');
    fireEvent.doubleClick(screen.getByTestId('guard-row-0'));
    expect(((await screen.findByTestId('f-guard')) as HTMLInputElement).value).toBe('AAM491');
  });
});

describe('BBS-ROUTES', () => {
  const open = (core = new StubCore()) => setup({ layer: 'station', screen: 'BBS-ROUTES' }, core);
  const withRules = () => {
    const core = new StubCore();
    core.rules = [
      { id: 1, match: 'AAM49*', route: 'PRACTICE', ale: ['AAM493', 'AAM494'], key: '', sched: '', compress: false, mark_processed: true, service: 'mars' },
      { id: 2, match: 'AAM5*', route: 'P2', ale: ['AAM495'], key: 'PRAC1', sched: '1200Z', compress: true, mark_processed: false, service: 'mars' },
    ];
    return core;
  };

  it('routing OFF, the rules in order, nothing selected', async () => {
    open(withRules());
    await screen.findByTestId('routes-row-1');
    expect(screen.getByTestId('routes-routing').textContent).toBe(sheetT('bbs-value.off'));
    expect(screen.getByTestId('routes-row-0').textContent).toMatch(new RegExp(`1AAM49\\*PRACTICEAAM493, AAM494-\\s*-${t('bbs-value.no')}${t('bbs-value.yes')}`));
    expect(screen.getByTestId('routes-row-1').textContent).toMatch(new RegExp(`2AAM5\\*P2AAM495PRAC11200Z${t('bbs-value.yes')}${t('bbs-value.no')}`));
    expect(screen.getByTestId('routes-why-not').textContent).toContain(sheetT('routes-why-not', { why: 'machine mode is off' }));
  });

  it('a adds through the panel: checked, then one question; nothing dials', async () => {
    const { core } = open();
    await screen.findByTestId('routes-empty');
    key('a');
    fireEvent.change(await screen.findByTestId('f-rule-match'), { target: { value: 'aam49*' } });
    fireEvent.change(screen.getByTestId('f-rule-route'), { target: { value: 'PRACTICE' } });
    fireEvent.keyDown(screen.getByTestId('f-rule-route'), { key: 'Enter' });
    expect(help()).toBe(sheetT('bbs-routes.not-saved', { why: sheetT('bbs-routes.need-ale') }));
    fireEvent.change(screen.getByTestId('f-rule-ale'), { target: { value: 'aam493, aam494' } });
    fireEvent.change(screen.getByTestId('f-rule-sched'), { target: { value: '2500Z' } });
    fireEvent.keyDown(screen.getByTestId('f-rule-ale'), { key: 'Enter' });
    expect(help()).toContain(expectedSheetText('bbs-routes.bad-sched'));
    fireEvent.change(screen.getByTestId('f-rule-sched'), { target: { value: '0930z' } });
    fireEvent.change(screen.getByTestId('f-rule-key'), { target: { value: 'PRAC1' } });
    fireEvent.keyDown(screen.getByTestId('f-rule-ale'), { key: 'Enter' });
    await waitFor(() => expect(confirmText()).toMatch(/New rule: AAM49\* to PRACTICE, calling AAM493, AAM494, key PRAC1, at 0930Z\./));
    expect(confirmText()).toContain(sheetT('bbs-acts.rule-ale'));
    // The rule's service (the core refuses a rule without one): here the one service the station works.
    expect(confirmText()).toContain(sheetT('bbs-acts.rule-service', { service: sheetT('compose-service-only', { name: 'MARS', why: sheetT('bbs-routes.not-held') }) }));
    expect(changes(core)).toEqual([]);
  });

  it("a rule's service: the address book's for an ALE address it holds, else the operator's pick; two services in one rule are refused; the list names each rule's", async () => {
    const core = withRules();
    core.rules[1].service = 'amateur';
    core.radio.worked = new Set(['mars', 'amateur']);
    core.settings.book.push({ name: 'PRACTICE HAM', kind: 'station', call: 'PRAC-HAM', ri: '', ale: 'PRACH', members: [], note: '', source: 'local', service: 'amateur' });
    open(core);
    await screen.findByTestId('routes-row-1');
    expect(screen.getByTestId('routes-row-0').textContent).toMatch(/MARS$/);
    expect(screen.getByTestId('routes-row-1').textContent).toMatch(/Amateur$/);
    key('a');
    fireEvent.change(await screen.findByTestId('f-rule-match'), { target: { value: 'PRAC*' } });
    fireEvent.change(screen.getByTestId('f-rule-route'), { target: { value: 'PRACTICE' } });
    // An ALE address the book holds: its entry's service, and no pick.
    fireEvent.change(screen.getByTestId('f-rule-ale'), { target: { value: 'prach' } });
    await waitFor(() => expect(screen.getByTestId('rule-service').textContent).toBe(sheetT('rule-service', { text: sheetT('compose-service-book', { name: 'Amateur' }) })));
    expect(screen.queryByTestId('f-rule-service')).toBeNull();
    // ALE addresses of two services: refused before any question.
    fireEvent.change(screen.getByTestId('f-rule-ale'), { target: { value: 'prach, prac2' } });
    fireEvent.keyDown(screen.getByTestId('f-rule-ale'), { key: 'Enter' });
    expect(help()).toBe(sheetT('bbs-routes.not-saved', { why: sheetT('bbs-routes.mixed', { services: 'amateur, mars' }) }));
    // None in the book: the operator picks, from the services the core lists.
    fireEvent.change(screen.getByTestId('f-rule-ale'), { target: { value: 'aam493' } });
    fireEvent.keyDown(screen.getByTestId('f-rule-ale'), { key: 'Enter' });
    expect(help()).toBe(sheetT('bbs-routes.not-saved', { why: sheetT('bbs-routes.none-pick', { notHeld: sheetT('bbs-routes.not-held') }) }));
    expect(screen.queryByTestId('confirm')).toBeNull();
    fireEvent.change(screen.getByTestId('f-rule-service'), { target: { value: 'amateur' } });
    fireEvent.keyDown(screen.getByTestId('f-rule-ale'), { key: 'Enter' });
    await waitFor(() => expect(confirmText()).toContain(sheetT('bbs-acts.rule-service', { service: sheetT('compose-service-picked', { name: 'Amateur', why: sheetT('bbs-routes.not-held') }) })));
    expect(changes(core)).toEqual([]);
  });

  it("Enter on a rule opens it with its own service, shown even when the station works one other service", async () => {
    const core = withRules();
    core.rules[1].service = 'amateur';
    open(core);
    await screen.findByTestId('routes-row-1');
    fireEvent.click(screen.getByTestId('routes-row-1'));
    key('Enter');
    await waitFor(() => expect((screen.getByTestId('f-rule-service') as HTMLSelectElement).value).toBe('amateur'));
    expect(screen.getByTestId('rule-service').textContent).toBe(sheetT('rule-service', { text: sheetT('compose-service-picked', { name: 'Amateur', why: sheetT('bbs-routes.not-held') }) }));
  });

  it('Enter before the address book and the services list answer says they are still loading: no question', async () => {
    const core = new StubCore();
    const t = new StubTransport(core, 0);
    t.muteReplies = true;
    t.muteCmds = ['book_list', 'services_list'];
    t.muteMs = 60_000;
    render(<App transport={t} initial={{ screen: 'BBS-ROUTES', layer: 'station' }} />);
    await screen.findByTestId('routes-empty');
    key('a');
    fireEvent.change(await screen.findByTestId('f-rule-match'), { target: { value: 'AAM49*' } });
    fireEvent.change(screen.getByTestId('f-rule-route'), { target: { value: 'PRACTICE' } });
    fireEvent.change(screen.getByTestId('f-rule-ale'), { target: { value: 'AAM493' } });
    expect(screen.getByTestId('rule-service').textContent).toBe(sheetT('rule-service', { text: sheetT('bbs-routes.service-reading') }));
    fireEvent.keyDown(screen.getByTestId('f-rule-ale'), { key: 'Enter' });
    expect(help()).toBe(sheetT('bbs-routes.loading'));
    expect(screen.queryByTestId('confirm')).toBeNull();
  });

  it('Enter edits the selected rule; Del asks; + and - move at once and u moves back; - on the first rule says so', async () => {
    const { core } = open(withRules());
    await screen.findByTestId('routes-row-1');
    key('ArrowDown');
    key('-');
    expect(help()).toBe(sheetT('bbs-routes.first-already'));
    key('+');
    await waitFor(() => expect(help()).toBe(sheetT('bbs-direct.moved', { match: 'AAM49*', dir: sheetT('bbs-direct.dir-down'), practice: '' })));
    expect(screen.queryByTestId('confirm')).toBeNull();
    await waitFor(() => expect(screen.getByTestId('routes-row-1').getAttribute('data-id')).toBe('1'));
    expect(core.rules.map((r) => r.id)).toEqual([2, 1]);
    key('u');
    await waitFor(() => expect(help()).toBe(sheetT('bbs-direct.moved-back', { match: 'AAM49*', back: sheetT('bbs-direct.dir-up'), practice: '' })));
    expect(core.rules.map((r) => r.id)).toEqual([1, 2]);
    key('u');
    expect(help()).toBe(sheetT('undo.nothing'));
    await waitFor(() => expect(screen.getByTestId('routes-row-0').getAttribute('data-id')).toBe('1'));
    fireEvent.click(screen.getByTestId('routes-row-0'));
    key('Delete');
    await waitFor(() => expect(confirmText()).toMatch(/Remove: AAM49\* to PRACTICE/));
    fireEvent.keyDown(screen.getByTestId('confirm'), { key: 'n' });
    key('Enter');
    expect(((await screen.findByTestId('f-rule-ale')) as HTMLInputElement).value).toBe('AAM493,AAM494');
    expect(core.calls.filter((c) => c.cmd === 'route_set' || c.cmd === 'route_del' || c.cmd === 'bbs_set')).toEqual([]);
  });

  it('o while routing is ON turns it OFF at once, with no question', async () => {
    const core = withRules();
    core.bbs.routing = true;
    open(core);
    await waitFor(() => expect(screen.getByTestId('routes-routing').textContent).toBe(sheetT('bbs-value.on')));
    key('o');
    await waitFor(() => expect(screen.getByTestId('routes-routing').textContent).toBe(sheetT('bbs-value.off')));
    expect(help()).toBe(sheetT('bbs-direct.routing-off', { practice: '' }));
    expect(screen.queryByTestId('confirm')).toBeNull();
    expect(core.calls.filter((c) => c.cmd === 'bbs_set').map(({ cmd: _c, ...f }) => f)).toEqual([{ routing: 'N' }]);
  });

  it('o: routing ON is the protected question; R reads the dry run and asks with the gate', async () => {
    const core = withRules();
    open(core);
    await screen.findByTestId('routes-row-1');
    key('o');
    await waitFor(() => expect(confirmText()).toContain(sheetT('bbs-acts.ron-title')));
    expect(confirmText()).toContain(sheetT('bbs-acts.mm-route', { modem: 'greybeard-ale 110a 600S via gale-tx' }));
    fireEvent.keyDown(screen.getByTestId('confirm'), { key: 'n' });
    core.rules.push({ id: 3, match: 'AAM491', route: 'P', ale: ['AAM493'], key: '', sched: '', compress: false, mark_processed: true, service: 'mars' });
    key('R');
    await waitFor(() => expect(confirmText()).toContain(sheetT('bbs-acts.rerun-match', { count: 3 })));
    expect(core.calls.filter((c) => c.cmd === 'route_rerun').map((c) => c.dry_run)).toEqual(['true']);
    expect(changes(core)).toEqual([]);
  });

  it('routing ON in training: refused before any question', async () => {
    const core = withRules();
    core.training = true;
    open(core);
    await screen.findByTestId('routes-row-1');
    key('o');
    await waitFor(() => expect(help()?.startsWith(`${sheetT('bbs-acts.ron-refused')}: ${sheetT('gate.training-refused').split(':')[0]}`)).toBe(true));
    expect(screen.queryByTestId('confirm')).toBeNull();
  });

  it('B opens the broadcast box and asks', async () => {
    open();
    await screen.findByTestId('routes-empty');
    key('B');
    const box = await screen.findByTestId('f-broadcast');
    fireEvent.change(box, { target: { value: 'aam49b' } });
    fireEvent.keyDown(box, { key: 'Enter' });
    await waitFor(() => expect(confirmText()).toContain(sheetT('bbs-acts.bc-becomes', { ri: 'AAM49B' })));
  });
});
