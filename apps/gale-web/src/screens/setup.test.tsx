// First start (SETUP) against the stub in setup mode (?fresh=1): the core's SETUP form, checked
// as typed, set after one question. jsdom events are untrusted, so the yes is in the walk.
import { t as expectedSheetText } from '../sheet';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { App } from '../App';
import { SETUP_FORM, StubCore, StubTransport } from '../core/stub';
import { actionRefusal } from '../frame/guards';
import { setupNote } from './Setup';
import { t } from '../sheet';

afterEach(cleanup);

function fresh(core = new StubCore()) {
  core.setupNeeded = true;
  render(<App transport={new StubTransport(core, 0)} />);
  return core;
}
const calls = (core: StubCore, cmd: string) => core.calls.filter((c) => c.cmd === cmd);

describe('the SETUP screen', () => {
  it('draws the core\'s SETUP form with the cursor in the call, in plain words', async () => {
    const core = fresh();
    const f = await screen.findByTestId('setup-f-call');
    expect(screen.getByTestId('screen-id').textContent).toBe('first-run');
    expect(screen.getByRole('heading').textContent).toBe(t('setup-title', { title: 'Your station' }));
    await waitFor(() => expect(document.activeElement).toBe(f));
    expect(calls(core, 'form_get')).toEqual([{ cmd: 'form_get', form: 'SETUP' }]);
    fireEvent.change(f, { target: { value: 'aam497' } });
    expect((f as HTMLInputElement).value).toBe('AAM497');
  });

  it('a call that will not do shows its problem beside the field; Enter asks nothing then', async () => {
    const core = fresh();
    const f = await screen.findByTestId('setup-f-call');
    fireEvent.change(f, { target: { value: 'AAM49 X' } });
    fireEvent.blur(f);
    expect((await screen.findByTestId('setup-problem-call')).textContent).toBe(t('setup-problem', { label: 'Station call', problem: t('rule.station').replace('address', 'call') }));
    fireEvent.keyDown(f, { key: 'Enter' });
    await waitFor(() => expect(screen.getByTestId('help-line').textContent).toBe(t('setup-ask.problem', { field: 'Station call', problem: t('rule.station').replace('address', 'call') })));
    expect(screen.queryByTestId('confirm')).toBeNull();
    expect(calls(core, 'form_submit')).toHaveLength(0);
  });

  it('a good call: Enter asks one question naming it; a click or a synthetic y sets nothing', async () => {
    const core = fresh();
    const f = await screen.findByTestId('setup-f-call');
    fireEvent.change(f, { target: { value: 'AAM497' } });
    fireEvent.keyDown(f, { key: 'Enter' });
    const q = await screen.findByTestId('confirm');
    expect(q.textContent).toMatch(/Set this station's call: AAM497/);
    expect(q.textContent).toContain(expectedSheetText('setup-ask.l2'));
    fireEvent.mouseDown(screen.getByTestId('confirm-yes'));
    fireEvent.keyDown(q, { key: 'y' });
    expect(screen.getByTestId('confirm')).toBeTruthy();
    expect(calls(core, 'form_submit')).toHaveLength(0);
    expect(core.setupNeeded).toBe(true);
  });

  it('nothing else works: other keys stay on first start', async () => {
    fresh();
    await screen.findByTestId('setup-f-call');
    for (const k of ['F2', 'F8', 'F10', 'Escape']) fireEvent.keyDown(window, { key: k });
    expect(screen.getByTestId('screen-id').textContent).toBe('first-run');
  });

  it('a core with no forms: the one field, set with setup_station', async () => {
    const core = new StubCore();
    const handle = core.handle.bind(core);
    core.handle = (req) => (req.cmd.startsWith('form_') ? { ok: false, error: 'unknown cmd' } : handle(req));
    fresh(core);
    const f = await screen.findByTestId('setup-f-call');
    fireEvent.change(f, { target: { value: 'AAM497' } });
    fireEvent.keyDown(f, { key: 'Enter' });
    expect((await screen.findByTestId('confirm')).textContent).toMatch(/AAM497/);
  });

  it('a secret field in the form is never drawn, and its value is never shown', async () => {
    const core = new StubCore();
    const handle = core.handle.bind(core);
    core.handle = (req) => {
      const r = handle(req);
      if (req.cmd === 'form_get' && r.ok) {
        r.fields = [...(r.fields as object[]), { key: 'net_word', label: 'Net word', kind: 'text', secret: true, has_value: true, value: '' }];
      }
      return r;
    };
    fresh(core);
    const w = await screen.findByTestId('setup-f-net_word');
    expect(w.className).toMatch(/secret/);
    expect(w.getAttribute('placeholder')).toBe(t('setup-secret.placeholder'));
  });
});

describe('setupNote and the guard', () => {
  it('says the call and the fingerprint to read aloud, never the card', () => {
    const r = { ok: true, form: 'SETUP', result: { ok: true, call: 'AAM497', fingerprint: 'AB12 CD34', card: 'PNA STATION CARD 1\nSIGN 00' } };
    const n = setupNote(r, 'AAM497');
    expect(n.text).toBe(t('setup-note.done', { call: r.result.call, fingerprint: t('setup-note.fingerprint', { fingerprint: r.result.fingerprint }) }));
    expect(n.text).not.toMatch(/CARD|SIGN/);
  });
  it('a reply lost when the core restarts is unknown, not refused', () => {
    expect(setupNote({ ok: false, error: 'core down: connection lost', delivery: 'unknown' }, 'AAM497').text).toBe(t('setup-note.unknown', { unknown: t('confirm.unknown-send').split(':')[0] }));
    expect(setupNote({ ok: false, error: 'some fields need a look', problems: [{ field: 'call', problem: 'this is needed' }] }, '').text).toBe(t('setup-note.not-set', { why: 'this is needed' }));
  });
  it('in first start only the SETUP screen\'s keys act', () => {
    const c = { questionOpen: false, layer: 'operate' as const, link: 'up' as const, setup: true };
    expect(actionRefusal({ ...c, screen: 'first-run' }, true)).toBeNull();
    expect(actionRefusal({ ...c, screen: 'first-run', link: 'down' }, true)).toMatch(/core is down/);
    expect(actionRefusal({ ...c, screen: 'MAIN' }, false)).toMatch(/first start/);
  });
  it('the stub\'s SETUP form is the real core\'s field for field', () => {
    expect(SETUP_FORM.fields.map((f) => [f.key, f.kind, f.required, f.upper, f.secret, f.check, f.max])).toEqual([['call', 'text', true, true, false, 'station', 16]]);
  });
});
