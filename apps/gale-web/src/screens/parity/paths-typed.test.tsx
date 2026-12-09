// The coordinator's two closing rulings: (1) no path the core sends reaches the page: a text holding
// one shows its sentence with each path replaced by "(path not shown)", on the radio screens and on
// FORMS, FORM-EDIT and KEYS; (2) N10's typed check: an unknown-origin form's question takes its ID,
// typed on the keyboard, then Enter, before a keyboard y counts.
import { t } from '../../sheet';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { App } from '../../App';
import { StubCore, StubTransport } from '../../core/stub';
import { makeApi } from '../../core/api';
import type { FrameState } from '../../state/frame';
import type { ConfirmSpec, OpenConfirm } from '../../confirm/controller';
import { ConfirmPanel } from '../../confirm/ConfirmPanel';
import { judgeTyping, notExact, typeIt } from '../../confirm/protected';
import { forgetRemembered } from '../msg/MsgList';
import { hidePaths, pathNotShown } from '../../core/paths';
import { askSubmit, type FormAction, type FormField } from '../forms/gates';
import { keyRows } from '../keys/acts';
import { resultLines } from '../forms/FormEdit';

afterEach(() => {
  cleanup();
  forgetRemembered();
});

function setup(initial: Partial<FrameState> = {}, core = new StubCore()) {
  const t = new StubTransport(core, 0);
  render(<App transport={t} initial={{ screen: 'MAIN', layer: 'station', ...initial }} />);
  return { core, t };
}
const body = () => document.body.textContent ?? '';

describe('no path the core sends reaches the page', () => {
  it('hidePaths keeps the sentence and replaces each path', () => {
    expect(hidePaths('no word log at /var/lib/gale/local/words.jsonl')).toBe(`no word log at ${pathNotShown()}`);
    expect(hidePaths('read /a/b and /c failed')).toBe(`read ${pathNotShown()} and ${pathNotShown()} failed`);
    expect(hidePaths('no scanner socket is set')).toBe('no scanner socket is set');
    expect(hidePaths(undefined)).toBe('');
  });
  it('"no word log at /…" on CALLS, HEARD, HEALTH, DETAILS and the start screen: the sentence, not the path', async () => {
    const core = new StubCore();
    core.radio.words = false;
    core.radio.lqa = false;
    setup({ screen: 'CALLS' }, core);
    await waitFor(() => expect(body()).toContain(`no word log at ${pathNotShown()}`));
    expect(body()).not.toMatch(/\/var\/lib|words\.jsonl/);
    for (const id of ['HEARD', 'HEALTH', 'DETAILS', 'MAIN', 'SETTINGS', 'CAPTURES', 'RADIO']) {
      // The rail is on MAIN only: go to MAIN by the bar's q Start, then to the screen by its rail entry.
      if (screen.queryByTestId('action-q')) fireEvent.click(screen.getByTestId('action-q'));
      if (id !== 'MAIN') fireEvent.click(screen.getByTestId(`rail-${id}`));
      await screen.findByTestId(`screen-${id}`);
      await new Promise((r) => setTimeout(r, 50));
      expect(body(), id).not.toMatch(/\/var\/lib|words\.jsonl/);
    }
    fireEvent.click(screen.getByTestId('action-q'));
    fireEvent.click(screen.getByTestId('rail-DETAILS'));
    await waitFor(() => expect(screen.getByTestId('details-calls').textContent).toContain(`no word log at ${pathNotShown()}`));
  });
  it('core errors on FORMS, FORM-EDIT and KEYS: paths replaced', async () => {
    const core = new StubCore();
    const handle = core.forms.handle.bind(core.forms);
    core.forms.handle = (req) => (['form_list', 'form_get', 'keymaster_list'].includes(req.cmd) ? { ok: false, error: `can't read /srv/db/AAM491.forms/${req.cmd}` } : handle(req));
    setup({ screen: 'FORMS' }, core);
    await waitFor(() => expect(body()).toContain(`the forms can't be read: can't read ${pathNotShown()}`));
    cleanup();
    setup({ screen: 'FORM-EDIT', form: 'BOOK' }, core);
    await waitFor(() => expect(body()).toContain(`the form can't be read: can't read ${pathNotShown()}`));
    cleanup();
    setup({ screen: 'KEYS' }, core);
    await waitFor(() => expect(body()).toContain(t('keys-error', { why: `can't read ${pathNotShown()}` })));
    expect(body()).not.toMatch(/\/srv\/db/);
    // A card's source and a result's path, too.
    expect(keyRows(null, { cards: [{ station: 'AAM493', fingerprint: 'X', checked: false, source: '/media/stick/CARD.TXT' }] })[0].note).toBe(t('keys.card-note', {
      checked: t('keys.not-checked'), keymaster: '', from: t('keys.from', { source: pathNotShown() }),
    }));
    expect(resultLines({ ok: true, result: { written: '/media/stick/CARD.TXT' } })).toEqual([t('form-edit.result-line', { k: 'written', v: pathNotShown() })]);
  });
});

describe('N10: the typed check of an unknown-origin form', () => {
  const key = (k: string, isTrusted = true, extra: Partial<KeyboardEvent> = {}) => ({ key: k, isTrusted, timeStamp: 10_000, ...extra });
  it('judgeTyping: trusted keys only; Enter only when exact; Esc is No', () => {
    expect(judgeTyping(key('w'), '', 'WX_NET')).toEqual({ kind: 'typing', buffer: 'W' });
    expect(judgeTyping(key('Backspace'), 'WX', 'WX_NET')).toEqual({ kind: 'typing', buffer: 'W' });
    expect(judgeTyping(key('Enter'), 'WX_NE', 'WX_NET')).toEqual({ kind: 'mismatch', buffer: 'WX_NE' });
    expect(judgeTyping(key('Enter'), 'WX_NET', 'WX_NET')).toEqual({ kind: 'done' });
    expect(judgeTyping(key('x', false), 'W', 'WX_NET')).toEqual({ kind: 'untrusted', buffer: 'W' });
    expect(judgeTyping(key('v', true, { ctrlKey: true }), 'W', 'WX_NET')).toEqual({ kind: 'ignore', buffer: 'W' });
    expect(judgeTyping(key('Escape'), 'W', 'WX_NET')).toEqual({ kind: 'no' });
  });
  it('askSubmit asks a changed form with its ID to type, on top of the traffic gate', async () => {
    const core = new StubCore();
    const api = makeApi(new StubTransport(core, 0));
    const got = await api.form_get({ form: 'WX_NET' });
    const asked: ConfirmSpec[] = [];
    askSubmit((s) => void asked.push(s), api, { form: 'WX_NET', title: 'Weather', origin: 'edited here', fields: got.fields as FormField[], values: { name: 'X' }, fixed: {}, actions: got.actions as FormAction[], service: 'mars', refuse: () => {}, after: () => {} });
    expect(asked[0]).toMatchObject({ gate: 'traffic', typed: 'WX_NET', question: t('forms-gates.type-question', { form: 'WX_NET' }) });
    const built: ConfirmSpec[] = [];
    askSubmit((s) => void built.push(s), api, { form: 'BOOK', title: 'Book', origin: 'built in', fields: [], values: {}, fixed: {}, actions: [{ cmd: 'book_put' }], refuse: () => {}, after: () => {} });
    expect(built[0].typed).toBeUndefined();
  });
  it('the panel: no y counts before the ID is typed and Enter pressed; a click or a synthetic key types nothing', () => {
    let answer: string | null = null;
    const spec: ConfirmSpec = { title: 't', lines: [], question: 'q', typed: 'WX_NET', act: async () => ({ text: '' }) };
    const c: OpenConfirm = { spec, lines: ['l'], modem: 'loopback', training: false, prepareIds: [], written: [], writeText: '', preparedAt: 0, conn: 0, seq: 1 };
    // jsdom's events are never trusted: these rules read a key whose code is 'trusted' as a
    // physical one (the real trusted path is the Playwright walk), and say yes to such a y.
    const asTrusted = (ev: KeyboardEvent) => ({ key: ev.key, isTrusted: ev.code === 'trusted', repeat: ev.repeat, ctrlKey: ev.ctrlKey, altKey: ev.altKey, metaKey: ev.metaKey, timeStamp: ev.timeStamp });
    render(<ConfirmPanel confirm={c} onAnswer={(v) => { answer = v; }}
      judge={(ev) => (ev.key === 'y' && (ev as KeyboardEvent).code === 'trusted' ? 'yes' : 'no')}
      judgeType={(ev, b, e) => judgeTyping(asTrusted(ev as KeyboardEvent), b, e)} />);
    const panel = screen.getByTestId('confirm');
    const trusted = (k: string) => fireEvent.keyDown(panel, { key: k, code: 'trusted' });
    trusted('y');
    expect(answer).toBeNull(); // a y before the ID is typed is typing, not yes
    fireEvent.keyDown(panel, { key: 'W' });
    expect(screen.getByTestId('confirm-flash').textContent).toBe(typeIt());
    fireEvent.mouseDown(screen.getByTestId('confirm-yes'));
    expect(answer).toBeNull();
    for (const k of ['Backspace', 'W', 'X', '_', 'N', 'E']) trusted(k);
    trusted('Enter');
    expect(screen.getByTestId('confirm-flash').textContent).toBe(notExact());
    trusted('T');
    trusted('Enter');
    expect(screen.getByTestId('confirm-typed').getAttribute('data-done')).toBe('true');
    trusted('y');
    expect(answer).toBe('yes');
  });
});
